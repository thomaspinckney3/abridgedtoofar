"""Temporal direction and evaluation on deterministic 50 ms windows."""
import pytest

from forage import dramatize as d, radio_play_takes as takes
from forage.radio_play_mix import CueWindow
from forage.sound_behavior import behavior, evaluate
from tests.test_dramatic_cues import action, effect, validate
from tests.test_dramatize import sample_script


def measure(kind, levels, target=3, required=-40, voice=-60):
    windows = [CueWindow(i * 50, level, level, required, -42, voice, 50)
               for i, level in enumerate(levels, 1)]
    return evaluate(action(behavior=kind), windows, 0, 1000, target)


def test_cadence_is_not_duty_cycle_or_two_unrelated_hits():
    steps = [-20, -20] + [-90] * 8
    report, issues = measure("rhythmic", steps * 6 + [-20])
    assert not issues and report["contact_groups"] == 7
    assert report["median_interval_seconds"] == 0.5
    assert report["measured_seconds"] == 3.05
    spaced, _ = measure("rhythmic", [-20] + [-90] * 59 + [-20])
    assert spaced["short"] and spaced["largest_gap_seconds"] == 2.95
    steady, _ = measure("continuous", steps * 6 + [-20])
    assert steady["short"]
    _, issues = measure("rhythmic", [-20] * 60)
    assert "too few distinct contacts" in issues


def test_masking_and_shortness_are_independent():
    levels = ([-35, -35] + [-90] * 8) * 6 + [-20]
    report, issues = measure("rhythmic", levels, required=-28, voice=-15)
    assert report["masked"] and not report["short"]
    event = {"start_seconds": 0, "end_seconds": 3, "temporal": report, "audibility": {"issues": issues}}
    assert takes._variants(action(), event, False) == []


def test_motion_texture_and_composite():
    motion, issues = measure("progressive", [-17] * 20 + [-25] * 20 + [-35] * 20)
    assert not issues and motion["level_change_db"] == -18
    air, issues = measure("environmental", [-52] * 30 + [-17] + [-52] * 29)
    assert air["coverage"] == 1 and not issues
    gestures, issues = measure("composite", [-22] * 10 + [-90] * 40 + [-22] * 10)
    assert gestures["needs_split"] and gestures["clusters"] == 2
    assert "short" not in gestures and "split" in issues[0]


def test_new_direction_and_legacy_cache_compatibility():
    old = action(prompt="Quiet footsteps approaching on timber.")
    assert behavior(old) == "rhythmic"
    assert d.sound_prompt(old) == old["prompt"]
    assert behavior(action(prompt="Car engine stops with a cooling tick.")) == "progressive"
    explicit = dict(old, behavior="progressive")
    assert behavior(explicit) == "progressive"
    assert "distance" in d.sound_prompt(explicit)
    script = sample_script()
    script["scenes"][0]["sound_effects"] = [explicit]
    validate(script)
    for invalid in (dict(old, behavior=[]), dict(old, behavior="unknown"), effect(behavior="rhythmic"),
                    dict(old, kind="ambience", loop=True, behavior="continuous")):
        script["scenes"][0]["sound_effects"] = [invalid]
        with pytest.raises(ValueError, match="behavior"):
            validate(script)


def test_take_selection_and_retry_use_sequence_length():
    cue = action()
    temporal, _ = measure("rhythmic", ([-20] + [-90] * 9) * 6 + [-20])
    event = {"temporal": temporal, "action_timing": {"preferred_minimum_seconds": 3, "short_playback": False},
             "audibility": {"issues": [], "active_seconds": 0.35, "above_target_seconds": 0.35, "clearance_db": 1}}
    options = {cue["id"]: [{"cue": cue, "measurements": event, "score": 0}]}
    assert takes._score(cue, event, {"speech_competition": []}) == 10
    assert not takes._retry(options, {"scenes": []}, {})
    temporal["short"] = True
    retry = takes._retry(options, {"scenes": []}, {})[cue["id"]][0]
    assert retry["behavior"] == "rhythmic" and "6 separate contacts" in d.sound_prompt(retry)
