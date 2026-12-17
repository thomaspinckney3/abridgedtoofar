"""Offline checks for independent sound direction, bed automation and timing."""
import hashlib
import json
from pathlib import Path
import shutil
import struct
import wave

import pytest

from forage import dramatize as d, radio_play_audio as audio, radio_play_mix as mix
from forage.llm import LLMResponse
from forage.production_state import atomic_json
from tests.test_dramatic_cues import effect, validate
from tests.test_dramatize import chapter, sample_script
from tests.test_radio_play_mix import ToneProvider


def anchor(number, edge="start"):
    return {"beat_id": f"beat_{number:04d}", "edge": edge, "quote": None}


def room(name="street"):
    return effect(id=name, kind="ambience", loop=True, start=anchor(1), end=anchor(3, "end"),
                  prompt="Distant cart wheels on cobbles.",
                  environment={"place": "London", "perspective": "through glass",
                               "duck_db": 9, "establish_seconds": 0.75})


def slam():
    return effect(prompt="Wooden door shutting.", start=anchor(3),
                  performance={"role": "punctuation", "emotion": "anger", "force": "violent",
                               "gesture": "Sharp impact and brief latch rattle.", "offset_seconds": -0.15})


def test_request_keys_separate_direction_from_fader_and_timing():
    event, bed = slam(), room()
    assert "latch rattle" in d.sound_prompt(event) and "anger" in d.sound_prompt(event)
    assert "through glass" in d.sound_prompt(bed)
    before = [d.sound_prompt(c) for c in (event, bed)]
    event["performance"]["offset_seconds"] = 0.2
    bed["environment"]["duck_db"] = 4
    assert before == [d.sound_prompt(c) for c in (event, bed)]
    event["performance"]["force"] = "gentle"
    assert before[0] != d.sound_prompt(event)


@pytest.mark.parametrize("cue", [
    effect(environment=room()["environment"]), dict(room(), performance=slam()["performance"]),
    dict(room(), environment=dict(room()["environment"], duck_db=-1)),
    dict(slam(), performance=dict(slam()["performance"], offset_seconds=float("nan"))),
    dict(slam(), performance=dict(slam()["performance"], force="unknown")),
    dict(room(), start=anchor(1, "end")),
])
def test_invalid_direction(cue):
    script = sample_script()
    script["scenes"][0]["sound_effects"] = [cue]
    with pytest.raises(ValueError):
        validate(script)


def test_independent_revision_rejects_other_layer_and_preserves_speech(chapter):
    book, _, _ = chapter
    path = Path(d.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    script["scenes"][0]["sound_effects"] = [slam()]
    d.revise_script(book, "006", script, reason="Stage door", expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    returned = [slam()]

    def generate(**kwargs):
        assert "ONLY the replacement ambience" in kwargs["prompt"]
        response = {"chapter_id": "006", "scenes": [{"id": "scene_001", "sound_effects": returned}]}
        return LLMResponse(json.dumps(response), "fixture", 1, 1, 0, "end_turn")

    original = path.read_bytes()
    with pytest.raises(ValueError, match="only environment"):
        d.refresh_sound_effects(book, "006", layer="environment", execute=True, generate=generate)
    assert path.read_bytes() == original
    returned[:] = [room()]
    d.refresh_sound_effects(book, "006", layer="environment", execute=True, generate=generate)
    script["scenes"][0]["sound_effects"].append(room())
    assert d.load_current_script(book, "006")["script"] == script
    with pytest.raises(ValueError, match="separately"):
        d.refresh_sound_effects(book, "006", layer="events", levels_only=True)


def test_bed_recedes_under_speech_returns_in_pause_and_respects_silence(tmp_path):
    rate = mix._RATE
    source, voice, out = [tmp_path / name for name in ("room.wav", "voice.wav", "bed.wav")]
    signal = struct.pack("<hh", 4000, -4000) * rate
    with mix._wave_writer(source) as wav:
        wav.writeframes(signal)
    with mix._wave_writer(voice) as wav:
        wav.writeframes(bytes(len(signal)) + signal + bytes(len(signal)) * 2)
    cue = room()
    cue["mix"].update(fade_in_seconds=0, fade_out_seconds=0)
    track = mix.EffectTrack(cue, mix.PCM(source, rate), 0, 4 * rate, {"applied_gain_db": 0})
    powers = {}
    report = mix._render_environment(track, 0, 4 * rate, voice, out, [(0, 4 * rate)],
                                     [(3 * rate, 4 * rate)], powers)
    assert report["silence_seconds"] == 1
    assert powers[35] < powers[10] / 5
    assert powers[57] > 3 * powers[35]
    with wave.open(str(out)) as wav:
        wav.setpos(3 * rate)
        assert not any(wav.readframes(rate))
    assert mix._speech_competition(voice, voice) == [{"start_seconds": 1, "end_seconds": 2}]
    assert not mix._speech_competition(voice, out)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg needed")
def test_preview_preserves_master_and_places_directed_sounds(chapter):
    book, _, _ = chapter
    path = Path(d.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    scene = script["scenes"][0]
    scene["sound_effects"] = [room(), room("crowd"), slam()]
    scene["directions"].append({"id": "hush", "kind": "pause", "anchor": anchor(2),
                                "basis": "inferred", "instruction": "Hush", "source_paragraphs": [2],
                                "duration_seconds": 0.4, "silence": True})
    d.revise_script(book, "006", script, reason="Sound test", expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    provider = ToneProvider(shutil.which("ffmpeg"))
    audio.prepare_radio_play(book, "006", execute=True, client=provider)
    master = book.work_dir / "radio_play/audio/mixes/006.mp3"
    master.parent.mkdir()
    master.write_bytes(b"baseline")
    result = mix.mix_radio_play(book, "006", preview=True)
    assert master.read_bytes() == b"baseline" and Path(result["path"]).parent.name == "previews"
    scene, = result["scenes"]
    assert [pause["duration_seconds"] for pause in scene["pauses"]] == [0.75, 0.4]
    first, second, impact = scene["effects"]
    assert first["environment"]["silence_seconds"] == second["environment"]["silence_seconds"] == 0.4
    assert "audibility" not in first
    assert impact["start_seconds"] == pytest.approx(3.0)
    assert impact["anchor_speaker"] == "narrator"
    assert "weak impact contrast" in impact["audibility"]["issues"]
    assert 0 <= impact["audibility"]["above_target_seconds"] <= impact["audibility"]["active_seconds"]

    artifact = d.load_current_script(book, "006")
    feedback = d._preview_feedback(book, "006", artifact)
    reviewed = feedback[0]["cues"][-1]
    assert reviewed["active_seconds"] > 0
    assert reviewed["anchor_speaker"] == "narrator"
    assert reviewed["onset_relative_to_anchor_seconds"] == impact["onset_relative_to_anchor_seconds"]
    assert d.refresh_sound_effects(book, "006", from_preview=True, layer="events")["status"] == "planned"
    with pytest.raises(ValueError, match="stale preview"):
        d._preview_feedback(book, "006", {**artifact, "title": "Different"})
    Path(result["path"]).write_bytes(b"replaced")
    with pytest.raises(ValueError, match="stale preview"):
        d.refresh_sound_effects(book, "006", from_preview=True)


def test_events_revision_keeps_layers_and_rejects_wrong_scope(chapter):
    book, _, _ = chapter
    source = d._read_dramatic_source(book, "006")
    script = sample_script()
    script["scenes"][0]["sound_effects"] = [room()]
    response = {"chapter_id": "006", "scenes": [{"id": "scene_001", "sound_effects": [slam()]}]}
    edited = d._merge_sound_effects(source, script, response, {}, layer="events")
    assert edited["scenes"][0]["sound_effects"] == [room(), slam()]
    assert edited["scenes"][0]["beats"] == script["scenes"][0]["beats"]
    with pytest.raises(ValueError, match="layer must"):
        d.refresh_sound_effects(book, "006", layer="invalid")


def test_reaction_must_follow_impact_at_same_anchor():
    script = sample_script()
    impact = slam()
    gasp = effect(id="gasp", start=anchor(3), reaction={"after": impact["id"], "delay_seconds": 0.12})
    scene = script["scenes"][0]
    scene["sound_effects"] = [impact, gasp]
    validate(script)
    for cues in ([gasp, impact], [impact, dict(gasp, start=anchor(2))],
                 [impact, dict(gasp, reaction={"after": impact["id"], "delay_seconds": 0})]):
        scene["sound_effects"] = cues
        with pytest.raises(ValueError, match="reaction"):
            validate(script)


def test_trim_attack_and_detect_repeating_click(tmp_path):
    path = tmp_path / "click.wav"
    n = mix._ANALYSIS_FRAMES
    with mix._wave_writer(path) as writer:
        writer.writeframes(bytes(4 * n * 5) + struct.pack("<hh", 9000, 9000) + bytes(4 * (n - 1)))
    source = mix.PCM(path, n * 6)
    assert mix._loop_accents(source) == [0] * 5 + [12]
    trimmed, seconds = mix._trim_attack(source, tmp_path / "cut.wav")
    assert trimmed.frames == n + mix._RATE // 100
    assert seconds == pytest.approx(5 * n / mix._RATE - 0.01)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg needed")
def test_local_reaction_follows_clipped_impact(chapter):
    book, _, _ = chapter
    path = Path(d.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    provider = ToneProvider(shutil.which("ffmpeg"))
    key = hashlib.sha256(provider.effect).hexdigest()
    clip = book.work_dir / f"radio_play/audio/foley/{key}.mp3"
    clip.parent.mkdir(parents=True)
    clip.write_bytes(provider.effect)
    impact = dict(slam(), start=anchor(1), recording_sha256=key)
    gasp = effect(id="gasp", start=anchor(1), recording_sha256=key,
                  reaction={"after": impact["id"], "delay_seconds": 0.12})
    script["scenes"][0]["sound_effects"] = [impact, gasp]
    d.revise_script(book, "006", script, reason="Local test", expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    audio.prepare_radio_play(book, "006", execute=True, client=provider)
    first, second = mix.mix_radio_play(book, "006", preview=True)["scenes"][0]["effects"]
    assert first["start_seconds"] == 0
    assert second["start_seconds"] == pytest.approx(0.12)
    assert "offset clipped at scene start" not in second["audibility"]["issues"]
    clip.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed local recording"):
        audio.prepare_radio_play(book, "006", execute=True, client=object())


def test_waveform_finds_delayed_cutoff_and_reserves_one_reaction_gap(tmp_path):
    step = mix._RATE // 100
    path = tmp_path / "cutoff.wav"
    voice = struct.pack("<hh", 2500, -2500) * step
    silence = bytes(len(voice))
    with mix._wave_writer(path) as writer:
        writer.writeframes(voice * 110 + silence * 20 + voice * 25 + silence * 30 + voice * 40)
    pcm = mix.PCM(path, 225 * step)
    turns = {"beat_0003": [mix.Turn(0, pcm, {}, 0, [{"end_time_seconds": 1}], {}, "")]}
    beats = {"beat_0003": "Wait—"}
    hit = dict(slam(), start=anchor(3, "end"))
    hit["performance"]["offset_seconds"] = 0
    gasp = effect(id="gasp", start=hit["start"], duration_seconds=0.6,
                  reaction={"after": hit["id"], "delay_seconds": 0.12})
    scene = {"sound_effects": [hit, gasp], "directions": [], "beats": [{"id": "beat_0003"}]}
    point = mix._contacts(scene, beats, turns)[hit["id"]]
    assert point.frame == 156 * step
    pauses, pacing = mix._dialogue_pauses(scene, beats, turns, set())
    assert pauses == {point.frame: 43 * step}
    assert pacing["gasp"].reason == "linked_reaction"
    # A deliberate timing override wins over waveform placement.
    hit["performance"]["offset_seconds"] = 0.25
    assert not mix._contacts(scene, beats, turns)
    assert not mix._dialogue_pauses(scene, beats, turns, set())[0]


def test_move_pause_with_contact_without_splitting_reply(tmp_path):
    step = mix._RATE // 100
    path = tmp_path / "knock.wav"
    voice = struct.pack("<hh", 3100, 2800) * step
    with mix._wave_writer(path) as writer:
        writer.writeframes(voice * 40 + bytes(len(voice) * 54) + voice * 80)
    pcm = mix.PCM(path, 174 * step)
    turns = {"beat_0003": [mix.Turn(0, pcm, {}, 0, [{"end_time_seconds": 1}], {}, "")]}
    beats = {"beat_0003": "Was it—?"}
    knock = effect(start=anchor(3, "end"))
    knock["mix"]["sync_attack"] = True
    pause = {"kind": "pause", "anchor": knock["start"], "duration_seconds": 0.6}
    scene = {"sound_effects": [knock], "directions": [pause], "beats": [{"id": "beat_0003"}]}
    point = mix._contacts(scene, beats, turns)[knock["id"]]
    assert 40 * step < point.frame < 94 * step
    pauses, _ = mix._dialogue_pauses(scene, beats, turns, set())
    assert pauses == {point.frame: 60 * step}
    pause["offset_seconds"] = -0.1
    assert mix._dialogue_pauses(scene, beats, turns, set())[0] == {90 * step: 60 * step}


def test_contact_search_stays_local_and_does_not_assume_a_cutoff():
    step = mix._RATE // 100
    options = {"interrupted": False, "linked": False}
    for gaps in ([], [(5 * step, 50 * step)], [(110 * step, 130 * step), (155 * step, 180 * step)]):
        assert mix._contact_point(100 * step, gaps, "end", **options) is None
    gap = [(50 * step, 100 * step)]
    assert mix._contact_point(100 * step, gap, "start", **options).frame == 68 * step
    assert mix._contact_point(100 * step, gap, "end", **options).frame == 80 * step
