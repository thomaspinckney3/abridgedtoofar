"""Procedural Foley tests with no live generation."""
from array import array
import hashlib
import json
from pathlib import Path
import shutil

import pytest

from forage import dramatize as drama, radio_play_audio as audio, radio_play_mix as mix
from forage import radio_play_foley as f
from forage.production_state import atomic_json
from tests.test_dramatic_cues import action
from tests.test_dramatize import chapter, sample_script
from tests.test_radio_play_mix import ToneProvider


def schedule(prompt, length=3, **kwargs):
    cue = action(prompt=prompt, **kwargs)
    return f._schedule(cue, f._parts(cue), length)


def test_counts_rates_and_distance():
    hits = schedule("Four quick, small candle flames pinched out.")
    assert len(hits) == 4
    prompt = "Five measured leather-soled men's footsteps on stone pavement moving away."
    hits = schedule(prompt)
    assert hits == schedule(prompt)
    assert len(hits) == 5 and hits[0]["distance"] == 0 and hits[-1]["distance"] == 1
    assert len({h["speed"] for h in hits}) > 1
    assert len(schedule("Two men walk on gritty gravel at two steps per second.", 10)) in (20, 21)
    assert len(schedule("Two people walking, ten soft mixed shoe steps on wooden boards.", 6)) == 10
    assert schedule("Wooden footsteps approaching.")[0]["distance"] == 1
    assert f._parts(action(prompt="A woman's heels on wood.")) == ("heel",)


def test_handling_and_guardrails():
    hits = schedule("Banknotes pushed across the table, counted, handbag clasp snaps.", 7)
    assert [h["part"] for h in hits[:2]] == ["note", "slide"]
    assert hits[-1]["part"] == "clasp"
    assert all(0 <= a["at"] < b["at"] < 7 for a, b in zip(hits, hits[1:]))
    cue = action(prompt="Footsteps on stone pavement.")
    assert not f._parts(dict(cue, kind="ambience"))
    assert not f._parts(dict(cue, recording_sha256="a"*64))
    assert not f._parts(action(prompt="A puppy whimpers."))


def test_isolation():
    with pytest.raises(ValueError, match="Silent"):
        f._isolate(array("h", [0]*300), "wood")
    isolated = f._isolate(array("h", ([500]*240+[0]*6000)*3), "wood")
    assert len(isolated) == 3 and all(max(part) == 500 for part in isolated)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg needed")
def test_cached_audition_and_fixed_dialogue(chapter):
    book, _, _ = chapter
    path = Path(drama.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    script["scenes"][0]["sound_effects"] = [action(prompt="Four footsteps on wooden stairs.", min_playback_seconds=1)]
    drama.revise_script(book, "006", script, reason="Test Foley", expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    client = ToneProvider(shutil.which("ffmpeg"))
    before = audio.prepare_radio_play(book, "006", execute=True, client=client)
    mix.mix_radio_play(book, "006", preview=True)
    count = len(client.requests)
    assert f.sequence_foley(book, "006")["counts"]["planned"] == 1
    assert len(client.requests) == count
    run = f.sequence_foley(book, "006", execute=True, client=client)
    assert len(client.requests) == count + 1
    assert len(json.loads(Path(run["report"]).read_text())["takes"]["sfx_001"]) == 2
    after = audio.prepare_radio_play(book, "006")
    assert not after["counts"]["planned"]
    assert before["scenes"][0]["dialogue"] == after["scenes"][0]["dialogue"]
    assert f.sequence_foley(book, "006")["counts"]["planned"] == 0
