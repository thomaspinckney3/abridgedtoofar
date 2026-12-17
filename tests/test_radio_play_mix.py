"""Offline radio-play mix tests with sample-accurate cue timing."""
import base64
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess

import pytest
from typer.testing import CliRunner

from forage import dramatize, radio_play_audio, radio_play_mix
from forage.cli import app
from forage.llm import LLMResponse
from forage.production_state import atomic_json
from tests.test_dramatic_cues import action, effect
from tests.test_dramatize import chapter, sample_script
from tests.test_radio_play_audio import ClipProvider


class ToneProvider(ClipProvider):
    def __init__(self, ffmpeg):
        super().__init__()
        self.dialogue = self.tone(ffmpeg, 500, 3)
        self.effect = self.tone(ffmpeg, 1000, 0.5)

    @staticmethod
    def tone(ffmpeg, frequency, duration):
        return subprocess.check_output([
            ffmpeg, "-v", "error", "-f", "lavfi", "-i", f"sine={frequency}:duration={duration}",
            "-c:a", "libmp3lame", "-f", "mp3", "pipe:1",
        ])

    def post(self, url, body, params, *, accept):
        result, headers = super().post(url, body, params, accept=accept)
        if "inputs" not in body:
            return self.effect, headers
        response = json.loads(result)
        response["audio_base64"] = base64.b64encode(self.dialogue).decode()
        chars, starts, ends = [], [], []
        for i, turn in enumerate(body["inputs"]):
            chars.extend(turn["text"])
            count = len(turn["text"])
            starts.extend(i + j / (count * 2) for j in range(count))
            ends.extend(i + (j + 1) / (count * 2) for j in range(count))
        response["alignment"] = {"characters": chars, "character_start_times_seconds": starts,
                                 "character_end_times_seconds": ends}
        return json.dumps(response).encode(), headers


def test_provider_tail_padding_clamps_to_decoded_clip():
    frames = radio_play_mix._RATE
    turn = radio_play_mix.Turn(0, radio_play_mix.PCM(Path("clip.wav"), frames), {}, 0,
                               [{"end_time_seconds": 1.08}], {}, "")
    anchor = {"beat_id": "beat", "quote": None, "edge": "end"}
    assert radio_play_mix._anchor_frame(anchor, {}, {"beat": [turn]}) == frames
    turn.segments[0]["end_time_seconds"] = 2
    with pytest.raises(ValueError, match="exceeds the decoded clip"):
        radio_play_mix._anchor_frame(anchor, {}, {"beat": [turn]})


@pytest.mark.parametrize(("delivery", "kind", "seconds"), [
    ([], "question_reply", 0.4),
    (["quick reply"], "quick_reply", 0.15),
    (["after a long pause"], "dramatic_reply", 0.9),
    (["interrupting"], None, None),
])
def test_question_pacing_uses_the_reply_context(delivery, kind, seconds):
    first, second, _ = sample_script()["scenes"][0]["beats"]
    first.update(text="Do you agree?”", speaker="other")
    second["delivery"] = delivery
    expected = None if kind is None else (kind, seconds)
    assert radio_play_mix._speech_pacing(first, second, " ".join(delivery)) == expected
    first["text"] = "Do you—?"
    assert radio_play_mix._speech_pacing(first, second, " ".join(delivery)) is None


def test_pacing_counts_existing_gaps_and_keeps_the_next_effect_with_speech():
    scene, = sample_script()["scenes"]
    question, reply, narration = scene["beats"]
    question.update(text="Do you agree?", speaker="other")
    rate = radio_play_mix._RATE
    clip = radio_play_mix.PCM(Path("fixture.wav"), 3 * rate)
    intervals = [(0, 0.8), (0.9, 1.4), (1.4, 2.0)]
    turns = {beat["id"]: [radio_play_mix.Turn(0, clip, {}, 0,
             [{"start_time_seconds": start, "end_time_seconds": end}], {}, "")]
             for beat, (start, end) in zip(scene["beats"], intervals, strict=True)}
    beats = {beat["id"]: beat["text"] for beat in scene["beats"]}
    scene["directions"].append({
        "kind": "pause", "duration_seconds": 0.1,
        "anchor": {"beat_id": question["id"], "edge": "end", "quote": None},
    })
    pauses, pacing = radio_play_mix._dialogue_pauses(scene, beats, turns, set())
    assert pacing[reply["id"]].frames == round(0.2 * rate)
    assert pacing[narration["id"]].frames == round(0.5 * rate)

    cue = effect(start={"beat_id": narration["id"], "edge": "start", "quote": None})
    track = radio_play_mix._effect_track(cue, clip, beats, turns, pacing, {})
    assert track.span(pauses)[0] == round(2.2 * rate)

    scene["directions"][-1]["duration_seconds"] = 1.2
    _, pacing = radio_play_mix._dialogue_pauses(scene, beats, turns, set())
    assert reply["id"] not in pacing
    narration["source_paragraphs"] = reply["source_paragraphs"]
    _, pacing = radio_play_mix._dialogue_pauses(scene, beats, turns, set())
    assert not pacing


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required to render audio")
@pytest.mark.parametrize("separate_scene", [False, True])
def test_source_section_break_adds_a_longer_pause(chapter, separate_scene):
    book, _, _ = chapter
    source = book.work_dir / "segments/006.md"
    first, rest = source.read_text().split("\n\n", 1)
    source.write_text(first + "\n\n* * *\n\n" + rest)
    script = sample_script()
    scene, = script["scenes"]
    first_beat, second_beat, last_beat = scene["beats"]
    first_beat["source_paragraphs"] = [1, 2]
    second_beat["source_paragraphs"] = [3]
    last_beat["source_paragraphs"] = [4]
    direction, = scene["directions"]
    direction["source_paragraphs"] = [3]
    if separate_scene:
        before = {**scene, "beats": [first_beat], "directions": [
            {**direction, "id": "dir_first", "source_paragraphs": [1],
             "anchor": {"beat_id": first_beat["id"], "edge": "start", "quote": None}},
        ]}
        after = {**scene, "id": "scene_002", "beats": [second_beat, last_beat]}
        script["scenes"] = [before, after]

    def generate(**_):
        return LLMResponse(json.dumps(script), "anthropic:fixture", 10, 10, 0, "end_turn")

    dramatize.dramatize_chapter(book, "006", execute=True, generate=generate)
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    prepared = radio_play_audio.prepare_radio_play(
        book, "006", execute=True, client=ToneProvider(shutil.which("ffmpeg")), include_dialogue_timing=True,
    )
    result = radio_play_mix.mix_radio_play(book, "006")
    rendered = result["scenes"]
    assert rendered[0]["gap_before_seconds"] == 0.65
    if separate_scene:
        assert rendered[1]["gap_before_seconds"] == 1.5
        assert rendered[1]["start_seconds"] - (rendered[0]["start_seconds"]
                                               + rendered[0]["duration_seconds"]) == pytest.approx(1.5)
    else:
        assert prepared["recorded_dialogue"][0]["scripted_pauses"] == [[1.0, 1.5]]
        assert rendered[0]["pauses"] == [{"start_seconds": 1.0, "duration_seconds": 1.5, "automatic": False}]


@pytest.mark.parametrize(("kind", "reference", "target"), [
    ("ambience", "source_rms_dbfs", -21.0),
    ("spot", "source_peak_dbfs", -6.0),
    ("action", "source_peak_dbfs", -6.0),
])
def test_effect_levels_calibrate_different_input_volumes(tmp_path, kind, reference, target):
    for amplitude in (1024, 16384):
        path = tmp_path / f"effect-{amplitude}.wav"
        frames = 256
        with radio_play_mix._wave_writer(path) as audio:
            audio.writeframes(struct.pack("<hh", amplitude, -amplitude) * frames)
        source = radio_play_mix.PCM(path, frames)
        cue = {"id": "sfx_001", "kind": kind, "mix": {"gain_db": -8}}
        levels = radio_play_mix._effect_levels(source, cue)
        assert levels[reference] + levels["applied_gain_db"] == pytest.approx(target - 8, abs=0.001)


def test_foreground_gain_accounts_for_speech_and_room_tone(tmp_path):
    frames = 2 * radio_play_mix._ANALYSIS_FRAMES
    speech_path = tmp_path / "speech.wav"
    effect_path = tmp_path / "effect.wav"
    for path, value in ((speech_path, 0), (effect_path, 1024)):
        with radio_play_mix._wave_writer(path) as audio:
            audio.writeframes(struct.pack("<hhhh", value, value, -value, -value) * (frames // 2)
                              + struct.pack("<hh", value, value) * (frames % 2))
    cue = effect(mix={"gain_db": -28, "fade_in_seconds": 0, "fade_out_seconds": 0, "foreground": True})
    source = radio_play_mix.PCM(effect_path, frames)
    track = radio_play_mix.EffectTrack(cue, source, 0, None, radio_play_mix._effect_levels(source, cue))
    quiet = radio_play_mix._effect_audibility(track, speech_path, 0, frames, [])
    room = radio_play_mix._effect_audibility(track, speech_path, 0, frames, [(0, frames, 10**(-24 / 10))])
    assert quiet["status"] == "clear" and quiet["gain_added_db"] == 0
    assert room["status"] == "clear" and room["gain_added_db"] == pytest.approx(2, abs=0.01)
    assert room["lead_in_frames"] == 0


@pytest.mark.parametrize(("gentle_gain", "strong_gain", "speech_level", "separation"), [
    (-16, -4, 8192, 8),
    (-12.5, -9, 18400, 1.4),
])
def test_foreground_cues_stay_audible_at_distinct_levels(tmp_path, gentle_gain, strong_gain, speech_level, separation):
    frames = radio_play_mix._ANALYSIS_FRAMES
    speech_path = tmp_path / "speech.wav"
    effect_path = tmp_path / "effect.wav"
    for path, amplitude in ((speech_path, speech_level), (effect_path, 4096)):
        with radio_play_mix._wave_writer(path) as audio:
            audio.writeframes(struct.pack("<hh", amplitude, -amplitude) * frames)

    source = radio_play_mix.PCM(effect_path, frames)
    peaks = []
    for gain in (gentle_gain, strong_gain):
        cue = effect(mix={"gain_db": gain, "fade_in_seconds": 0, "fade_out_seconds": 0, "foreground": True})
        levels = radio_play_mix._effect_levels(source, cue)
        track = radio_play_mix.EffectTrack(cue, source, 0, None, levels)
        treatment = radio_play_mix._effect_audibility(track, speech_path, 0, frames, [])
        assert treatment["status"] == "clear"
        assert treatment["lead_in_frames"] == 0
        assert levels["scripted_gain_db"] == gain
        peaks.append(levels["source_peak_dbfs"] + levels["applied_gain_db"] + treatment["gain_added_db"])

    gentle_peak, strong_peak = peaks
    assert strong_peak - gentle_peak >= separation


def test_late_clear_clink_does_not_hide_masked_earlier_attacks(tmp_path):
    window = radio_play_mix._ANALYSIS_FRAMES
    speech_path = tmp_path / "speech.wav"
    effect_path = tmp_path / "effect.wav"
    with radio_play_mix._wave_writer(speech_path) as audio:
        audio.writeframes(struct.pack("<hh", 4096, 4096) * window * 10 + bytes(window * 2 * 4))
    attacks = {1: 3000, 4: 3000, 8: 3000, 10: 18000, 11: 18000}
    with radio_play_mix._wave_writer(effect_path) as audio:
        for index in range(12):
            attack = struct.pack("<hh", attacks.get(index, 0), attacks.get(index, 0)) * (window // 20)
            audio.writeframesraw(attack + bytes(window * 4 - len(attack)))
    cue = effect(mix={"gain_db": -8, "fade_in_seconds": 0, "fade_out_seconds": 0, "foreground": True})
    source = radio_play_mix.PCM(effect_path, 12 * window)
    track = radio_play_mix.EffectTrack(cue, source, 0, None, radio_play_mix._effect_levels(source, cue))
    treatment = radio_play_mix._effect_audibility(track, speech_path, 0, source.frames, [])
    assert treatment["status"] == "review"
    assert treatment["gain_added_db"] == 6
    assert treatment["lead_in_frames"] > window * 10


def test_short_fade_can_mask_an_attack_inside_one_analysis_window(tmp_path):
    frames = radio_play_mix._ANALYSIS_FRAMES
    attack_frames = round(0.001 * radio_play_mix._RATE)
    speech_path = tmp_path / "speech.wav"
    effect_path = tmp_path / "effect.wav"
    with radio_play_mix._wave_writer(speech_path) as audio:
        audio.writeframes(struct.pack("<hh", 2000, -2000) * frames)
    with radio_play_mix._wave_writer(effect_path) as audio:
        audio.writeframes(struct.pack("<hh", 12000, -12000) * attack_frames
                          + bytes((frames - attack_frames) * 4))
    cue = effect(mix={"gain_db": -3, "fade_in_seconds": 0, "fade_out_seconds": 0, "foreground": True})
    source = radio_play_mix.PCM(effect_path, frames)
    levels = radio_play_mix._effect_levels(source, cue)
    track = radio_play_mix.EffectTrack(cue, source, 0, None, levels)
    assert radio_play_mix._effect_audibility(track, speech_path, 0, frames, [])["status"] == "clear"

    cue["mix"]["fade_in_seconds"] = 0.01
    faded = radio_play_mix._effect_audibility(track, speech_path, 0, frames, [])
    assert faded["status"] == "review" and faded["clearance_db"] < -10


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required to render audio")
def test_mix_places_spot_in_scripted_pause_and_verifies_prepared_audio(chapter):
    book, _, _ = chapter
    path = Path(dramatize.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    scene = script["scenes"][0]
    anchor = {"beat_id": "beat_0003", "edge": "start", "quote": "door"}
    scene["directions"].append({"id": "dir_002", "kind": "pause", "duration_seconds": 0.6,
                                "anchor": anchor, "instruction": "Leave room for the knock.",
                                "source_paragraphs": [3], "basis": "inferred"})
    scene["sound_effects"] = [effect(duration_seconds=0.5, start=anchor)]
    dramatize.revise_script(book, "006", script, reason="Cue a knock during the pause.",
                            expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    ffmpeg = shutil.which("ffmpeg")
    provider = ToneProvider(ffmpeg)
    prepared = radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    result = radio_play_mix.mix_radio_play(book, "006")
    assert [opening["kind"] for opening in result["opening"]] == ["title", "chapter"]
    assert [opening["text"] for opening in result["opening"]] == ["A Story.", "Chapter 1. At the door."]
    mixed = result["scenes"][0]
    assert mixed["start_seconds"] == pytest.approx(2 * radio_play_mix._SCENE_GAP
        + sum(opening["duration_seconds"] for opening in result["opening"]))
    pause, spot = mixed["pauses"][0], mixed["effects"][0]
    assert pause["start_seconds"] == pytest.approx(2 + 4 / 32, abs=0.001)
    assert spot["start_seconds"] == pause["start_seconds"]
    assert spot["end_seconds"] < pause["start_seconds"] + pause["duration_seconds"]
    assert spot["source_peak_dbfs"] + spot["applied_gain_db"] == pytest.approx(-21.0, abs=0.001)
    assert mixed["duration_seconds"] == pytest.approx(3.6, abs=0.08)
    assert len(provider.requests) == 4
    mp3 = Path(result["path"])
    subprocess.run([ffmpeg, "-v", "error", "-i", mp3, "-f", "null", "-"], check=True)
    previous_hash = result["audio_sha256"]
    book.metadata["author"] = "A. Writer"
    with pytest.raises(ValueError, match="opening changed"):
        radio_play_mix.mix_radio_play(book, "006")
    del book.metadata["author"]
    (book.work_dir / prepared["scenes"][0]["dialogue"][0]["audio_path"]).write_bytes(b"altered")
    with pytest.raises(ValueError, match="prepared clip changed"):
        radio_play_mix.mix_radio_play(book, "006")
    assert hashlib.sha256(mp3.read_bytes()).hexdigest() == previous_hash


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required to render audio")
@pytest.mark.parametrize(("foreground", "edge", "quote", "lead_in"), [
    (True, "start", None, True), (True, "end", None, True),
    (True, "start", "door", False), (False, "start", None, False),
])
def test_mix_only_adds_lead_in_for_masked_foreground_at_narration_boundary(chapter, foreground, edge, quote, lead_in):
    book, _, _ = chapter
    path = Path(dramatize.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    beat_id = "beat_0003" if edge == "start" else "beat_0002"
    cue = effect(duration_seconds=0.5, start={"beat_id": beat_id, "edge": edge, "quote": quote},
                 source_paragraphs=[2] if edge == "end" else [3],
                 mix={"gain_db": -32, "fade_in_seconds": 0, "fade_out_seconds": 0, "foreground": foreground})
    script["scenes"][0]["sound_effects"] = [cue]
    dramatize.revise_script(book, "006", script, reason="Test an obscured effect.",
                            expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    prepared = radio_play_audio.prepare_radio_play(book, "006", execute=True, client=ToneProvider(shutil.which("ffmpeg")))
    result = radio_play_mix.mix_radio_play(book, "006")
    assert result["script_sha256"] == prepared["script_sha256"]
    scene = result["scenes"][0]
    spot = scene["effects"][0]
    details = spot["audibility"]
    if lead_in:
        pause, = scene["pauses"]
        assert pause["automatic"] and pause["start_seconds"] == spot["start_seconds"]
        assert 0.35 <= pause["duration_seconds"] == details["lead_in_seconds"] <= 1.8
        assert details["status"] == "clear"
    else:
        assert scene["pauses"] == [] and details["lead_in_seconds"] == 0
        assert details["status"] == "review"
        assert details["gain_added_db"] == (6 if foreground else 0)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required to render audio")
@pytest.mark.parametrize(("loop", "end_quote", "uses_hold"), [
    (True, None, True), (True, "me", False), (False, None, False),
])
def test_action_respects_next_line_and_available_audio(chapter, loop, end_quote, uses_hold):
    book, _, _ = chapter
    path = Path(dramatize.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    next_beat = {"beat_id": "beat_0002", "edge": "start", "quote": None}
    sound = action(loop=loop, end=next_beat)
    after = effect(id="sfx_after", duration_seconds=0.5, start=next_beat, source_paragraphs=[2])
    script["scenes"][0]["sound_effects"] = [sound, after]
    dramatize.revise_script(book, "006", script, reason="Test an action before the next line.",
                            expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    provider = ToneProvider(shutil.which("ffmpeg"))
    radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    if end_quote:
        sound["end"] = {**next_beat, "quote": end_quote}
        dramatize.revise_script(book, "006", script, reason="Shorten the existing cue to a phrase boundary.",
                                expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        reused = radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
        assert reused["counts"]["generated"] == 0
        assert reused["action_timing"][0]["status"] == "review"
        assert not reused["action_timing"][0]["blocks_generation"]
    scene = radio_play_mix.mix_radio_play(book, "006")["scenes"][0]
    rendered, following = scene["effects"]
    timing = rendered["action_timing"]
    if uses_hold:
        assert scene["pauses"] == [{"start_seconds": 1.0, "duration_seconds": 2.0, "automatic": True}]
        assert rendered["end_seconds"] == following["start_seconds"] == 3.0
        assert timing["status"] == "ok"
    else:
        assert scene["pauses"] == [] and timing["hold_seconds"] == 0
        assert following["start_seconds"] == 1.0
        assert timing["status"] == "review" and timing["short_playback"]
        assert timing["short_asset"] is not loop
        assert rendered["end_seconds"] < 1.5


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required to render audio")
def test_action_hold_at_scene_end_keeps_room_tone_under_the_action(chapter):
    book, _, _ = chapter
    path = Path(dramatize.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    final_beat = {"beat_id": "beat_0003", "edge": "start", "quote": None}
    scene_end = {**final_beat, "edge": "end"}
    sound = action(loop=True, start=final_beat, end=scene_end, source_paragraphs=[3], min_playback_seconds=2.5)
    ambience = effect(id="sfx_bed", kind="ambience", loop=True, basis="inferred",
                      start={"beat_id": "beat_0001", "edge": "start", "quote": None}, end=scene_end)
    script["scenes"][0]["sound_effects"] = [sound, ambience]
    dramatize.revise_script(book, "006", script, reason="Test an action at the scene transition.",
                            expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    provider = ToneProvider(shutil.which("ffmpeg"))
    radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    scene = radio_play_mix.mix_radio_play(book, "006")["scenes"][0]
    rendered, bed = scene["effects"]
    assert scene["pauses"] == [{"start_seconds": 2.5, "duration_seconds": 2.0, "automatic": True}]
    assert rendered["end_seconds"] == bed["end_seconds"] == 4.5
    assert rendered["action_timing"]["status"] == "ok"
    assert rendered["action_timing"]["playback_seconds"] == 2.5


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required to check recorded dialogue")
def test_short_new_action_is_blocked_and_measured_for_sound_revision(chapter):
    book, _, _ = chapter
    path = Path(dramatize.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    scene = script["scenes"][0]
    sound = action(end={"beat_id": "beat_0002", "edge": "start", "quote": "me"})
    scene["sound_effects"] = [effect(id="sfx_spot"), sound]
    dramatize.revise_script(book, "006", script, reason="Set up an action with a short measured span.",
                            expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    provider = ToneProvider(shutil.which("ffmpeg"))

    pending = radio_play_audio.prepare_radio_play(book, "006")
    assert pending["action_timing"][0]["status"] == "pending"
    with pytest.raises(ValueError, match="before effect synthesis.*sfx_001"):
        radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    assert provider.requests and all("inputs" in body for body in provider.requests)
    assert not Path(pending["manifest_path"]).exists()

    preview = radio_play_audio.prepare_radio_play(book, "006")
    check, = preview["action_timing"]
    assert check["blocks_generation"] and check["short_playback"] and not check["short_asset"]
    assert 1 < check["playback_seconds"] < 1.5
    assert check["asset_seconds"] == 4

    calls = []

    def generate(**call):
        calls.append(call)
        payload = json.loads(call["prompt"].partition("## Input\n\n")[2])
        measured, = payload["recorded_dialogue"]
        assert measured["beats"] == [["beat_0001", 0.0, 0.5], ["beat_0002", 1.0, 1.5], ["beat_0003", 2.0, 2.5]]
        assert payload["recorded_action_checks"][0]["playback_seconds"] == check["playback_seconds"]
        corrected = {**sound, "end": {"beat_id": "beat_0002", "edge": "start", "quote": None}}
        result = {"chapter_id": "006", "scenes": [{"id": scene["id"], "sound_effects": [corrected]}]}
        return LLMResponse(json.dumps(result), "anthropic:fixture", 42, 30, 0, "end_turn")

    refreshed = dramatize.refresh_sound_effects(book, "006", execute=True, generate=generate)
    assert refreshed["status"] == "generated" and refreshed["timed_scenes"] == 1
    assert dramatize.refresh_sound_effects(book, "006", execute=True, generate=generate)["status"] == "reused"
    assert dramatize.refresh_sound_effects(book, "006", force=True)["status"] == "planned"
    assert len(calls) == 1

    fixed = radio_play_audio.prepare_radio_play(book, "006")
    check, = fixed["action_timing"]
    assert not check["blocks_generation"] and check["hold_seconds"] == 2
    assert check["playback_seconds"] == 3


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required to check recorded dialogue")
def test_new_action_can_fill_its_target_within_a_longer_window(chapter):
    book, _, _ = chapter
    path = Path(dramatize.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    cue = action(end={"beat_id": "beat_0003", "edge": "end", "quote": None},
                 duration_seconds=2, min_playback_seconds=2)
    script["scenes"][0]["sound_effects"] = [cue]
    dramatize.revise_script(book, "006", script, reason="Place a brief action within a longer beat window.",
                            expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    provider = ToneProvider(shutil.which("ffmpeg"))
    provider.effect = provider.tone(shutil.which("ffmpeg"), 1000, 2)
    result = radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    assert sum("inputs" not in request for request in provider.requests) == 1
    check, = result["action_timing"]
    assert check["status"] == "review" and check["short_asset"] and not check["blocks_generation"]
    assert check["playback_seconds"] == 2 and check["scheduled_seconds"] == 2.5


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required to check recorded dialogue")
def test_targeted_sound_revision_checks_playback_and_preserves_other_cues(chapter, monkeypatch):
    book, _, _ = chapter
    path = Path(dramatize.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    scene = script["scenes"][0]
    end = {"beat_id": "beat_0002", "edge": "start", "quote": "me"}
    original = action(end=end, min_playback_seconds=0.8)
    retained = effect(id="sfx_keep")
    scene["sound_effects"] = [retained, original]
    dramatize.revise_script(book, "006", script, reason="Review a short action.",
                            expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    provider = ToneProvider(shutil.which("ffmpeg"))
    radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)

    cue = {**original, "duration_seconds": 3.5}
    calls = []

    def generate(**call):
        calls.append(call)
        payload = json.loads(call["prompt"].partition("## Input\n\n")[2])
        assert payload["action_targets"] == {"sfx_001": 3}
        result = {"chapter_id": "006", "scenes": [{"id": scene["id"], "sound_effects": [cue]}]}
        return LLMResponse(json.dumps(result), "anthropic:fixture", 42, 30, 0, "end_turn")

    monkeypatch.setattr(dramatize, "complete", generate)
    command = ["dramatize-sound", "story", "006", "--workspace", str(book.work_dir.parents[1]),
               "--action-target", "sfx_001=3"]
    runner = CliRunner()
    before = path.read_bytes()
    assert "requires at least 3 seconds" in runner.invoke(app, command).output
    assert not calls

    execute = command + ["--execute"]
    result = runner.invoke(app, execute)
    assert result.exit_code == 1 and "target of at least 3s" in result.output
    assert path.read_bytes() == before

    cue["min_playback_seconds"] = 3
    result = runner.invoke(app, execute)
    assert result.exit_code == 1 and "cannot meet the requested playback" in result.output
    assert path.read_bytes() == before

    cue["end"] = {**end, "quote": None}
    result = runner.invoke(app, execute)
    assert result.exit_code == 0, result.output
    updated = dramatize.load_current_script(book, "006")["script"]
    assert updated["scenes"][0]["sound_effects"] == [retained, cue]
    check, = radio_play_audio.prepare_radio_play(book, "006")["action_timing"]
    assert check["playback_seconds"] == 3
    assert "reused" in runner.invoke(app, execute).output and len(calls) == 3
