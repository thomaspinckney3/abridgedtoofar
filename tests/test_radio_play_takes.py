"""Offline auditions use generated test tones and never contact a provider."""
import hashlib
import json
from pathlib import Path
import shutil

import pytest

from forage import dramatize as d, radio_play_audio as audio, radio_play_mix as mix
from forage import radio_play_takes as takes
from forage.production_state import atomic_json
from tests.test_dramatize import chapter, sample_script
from tests.test_radio_play_mix import ToneProvider
from tests.test_sound_direction import slam, room, anchor, effect, validate


def test_reaction_direction_and_local_recording_guards():
    cue = effect(prompt="A woman's prolonged wail.", start=anchor(3),
                 reaction={"after": "impact", "delay_seconds": 0.4})
    options = takes._variants(cue, {"start_seconds": 1, "end_seconds": 3}, False)
    assert all("gasp" in c["prompt"] and c["duration_seconds"] < 1 for c in options)
    assert cue["reaction"]["delay_seconds"] == 0.4
    assert takes._variants(dict(cue, recording_sha256="a"*64), {}, True) == []
    script = sample_script()
    script["scenes"][0]["sound_effects"] = [dict(room(), duration_seconds=58, recording_sha256="a"*64)]
    validate(script)
    del script["scenes"][0]["sound_effects"][0]["recording_sha256"]
    with pytest.raises(ValueError, match="sound duration"):
        validate(script)


def test_competing_take_loses_and_ties_keep_original():
    cue = slam()
    scene = {"speech_competition": []}
    event = {"source_peak_dbfs": -1, "source_rms_dbfs": -20, "audibility": {
        "active_seconds": 0.2, "above_target_seconds": 0.2, "issues": [],
        "clearance_db": 1, "onset_seconds": 0}}
    clear = takes._score(cue, event, scene)
    scene["speech_competition"].append({"cue_ids": [cue["id"]], "start_seconds": 1, "end_seconds": 1.4})
    assert takes._score(cue, event, scene) < clear
    scores = {"hit": [{"score": clear}, {"score": clear+0.01}]}
    assert takes._choose(scores, {}) == {"hit": 0}
    assert takes._choose(scores, {"hit": 1}) == {"hit": 1}
    with pytest.raises(ValueError):
        takes._choose(scores, {"hit": -1})


def test_dialogue_trigger_requires_masked_critical_contact():
    cue = slam()
    cue["performance"]["offset_seconds"] = 0
    event = {"cue_id": cue["id"], "trimmed_lead_seconds": 0, "audibility": {
        "median_db_relative_to_speech": -20, "above_target_seconds": 0}}
    scene = {"sound_effects": [cue]}
    assert takes._blocked_beats(scene, {"effects": [event]}) == {"beat_0003"}
    event["sync_reason"] = "speech gap"
    assert not takes._blocked_beats(scene, {"effects": [event]})


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg needed")
def test_audition_dry_run_selection_cost_and_reuse(chapter):
    book, _, _ = chapter
    path = Path(d.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    script["scenes"][0]["sound_effects"] = [slam()]
    d.revise_script(book, "006", script, reason="Test takes", expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})

    class Provider(ToneProvider):
        def post(self, *args, **kwargs):
            raw, headers = super().post(*args, **kwargs)
            return raw, {**headers, "character_cost": "17"}

    provider = Provider(shutil.which("ffmpeg"))
    original = audio.prepare_radio_play(book, "006", execute=True, client=provider)
    mix.mix_radio_play(book, "006", preview=True)
    count = len(provider.requests)
    assert takes.audition_takes(book, "006", client=provider)["first_pass_requests"] == 2
    assert len(provider.requests) == count
    result = takes.audition_takes(book, "006", execute=True, client=provider, picks={"sfx_001": 2})
    assert result["credits"] == 34 and result["generated"] == 2
    options = json.loads(Path(result["report"]).read_text())["takes"]["sfx_001"]
    assert len({take["audio_path"] for take in options}) == 3
    assert takes.audition_takes(book, "006", execute=True, client=object())["status"] == "reused"
    current = audio.prepare_radio_play(book, "006")
    assert not current["counts"]["planned"]
    assert current["scenes"][0]["effects"] != original["scenes"][0]["effects"]
    assert current["scenes"][0]["dialogue"] == original["scenes"][0]["dialogue"]
    clip = dict(original["scenes"][0]["dialogue"][0], dialogue_take=1)
    assert audio._prepare_clips(book, [clip], provider, True)["generated"] == 1
    assert clip["audio_path"] != original["scenes"][0]["dialogue"][0]["audio_path"]
    assert audio._prepare_clips(book, [clip], None, False)["reused"] == 1


@pytest.mark.parametrize("recovered", [False, True])
def test_dialogue_retake_only_for_blocked_clip(monkeypatch, recovered):
    hit = slam()
    hit["performance"]["offset_seconds"] = 0
    event = {"cue_id": hit["id"], "trimmed_lead_seconds": 0,
             "audibility": {"median_db_relative_to_speech": -25, "above_target_seconds": 0}}
    scene = {"id": "scene", "sound_effects": [hit], "beats": [{"id": "beat_0003"}]}
    preview = {"scenes": [{"effects": [event], "speech_competition": []}]}
    clips = [{"turns": [{"beat_id": key}], "audio_path": "original"} for key in ["beat_0001", "beat_0003"]]
    plan = {"scenes": [{"dialogue": clips}]}

    def prepare(items):
        assert len(items) == 1 and items[0]["turns"] == [{"beat_id": "beat_0003"}]
        items[0]["audio_path"] = "alternate"

    def render(*args):
        alternative = dict(event, sync_reason="speech gap") if recovered else event
        return {"effects": [alternative], "speech_competition": []}

    monkeypatch.setattr(mix, "_mix_scene", render)
    decisions = takes._dialogue_retry(None, {"scenes": [scene]}, plan, preview, prepare, set())
    assert decisions[0]["accepted"] == recovered
    assert ("dialogue_take" in scene["beats"][0]) == recovered
    assert plan["scenes"][0]["dialogue"][0] == clips[0]
    assert plan["scenes"][0]["dialogue"][1]["audio_path"] == ("alternate" if recovered else "original")
