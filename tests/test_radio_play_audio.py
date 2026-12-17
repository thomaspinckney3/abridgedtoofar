"""Radio play preparation through the normal stages with an offline provider."""
import base64
import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from forage import dramatize, radio_play_audio
from forage.cli import app
from forage.llm import LLMResponse, batch_enabled
from forage.production_state import atomic_json
from tests.test_dramatize import chapter, files, sample_script
from tests.test_dramatic_cues import effect


class ClipProvider:
    def __init__(self):
        self.requests = []
        self.fail_effect = False

    def post(self, url, body, params, *, accept):
        self.requests.append(body)
        clip = b"ID3 test audio"
        if "inputs" in body:
            segments = []
            offset = 0
            for index, turn in enumerate(body["inputs"]):
                end = offset + len(turn["text"])
                segments.append({"voice_id": turn["voice_id"], "dialogue_input_index": index,
                                 "character_start_index": offset, "character_end_index": end,
                                 "start_time_seconds": index, "end_time_seconds": index + 0.5})
                offset = end
            response = {"audio_base64": base64.b64encode(clip).decode(), "voice_segments": segments,
                        "alignment": None, "normalized_alignment": None}
            return json.dumps(response).encode(), {"request_id": "dialogue-fixture"}
        if self.fail_effect:
            raise RuntimeError("effect service unavailable")
        return clip, {"request_id": "effects-fixture"}


def test_revision_cli_pins_new_source_and_recovers_text_export(chapter, tmp_path):
    book, calls, _ = chapter
    artifact_path = Path(dramatize.dramatize_chapter(book, "006", execute=True)["script_path"])
    before = artifact_path.read_bytes()
    source = book.work_dir / "segments/006.md"
    source.write_text(source.read_text().replace("The door opened.", "The blue door opened."))
    script = sample_script()
    script["scenes"][0]["beats"][-1]["text"] = "The blue door opened."
    revision = {"reason": "Restore the description of the door.", "script": script,
                "expected_sha256": hashlib.sha256(before).hexdigest(), "source_sha256": "0" * 64}
    package = tmp_path / "revision.json"
    atomic_json(package, revision)
    command = ["dramatize-revise", "story", "006", str(package), "--workspace", str(tmp_path)]
    runner = CliRunner()
    assert runner.invoke(app, command + ["--execute"]).exit_code == 1
    assert artifact_path.read_bytes() == before
    revision["source_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    atomic_json(package, revision)
    assert runner.invoke(app, command).exit_code == 0
    assert artifact_path.read_bytes() == before
    assert runner.invoke(app, command + ["--execute"]).exit_code == 0
    archived = artifact_path.parents[1] / "history/006" / f"{revision['expected_sha256']}.json"
    assert archived.read_bytes() == before
    assert dramatize.load_current_script(book, "006")["script"] == script
    artifact_path.with_suffix(".txt").unlink()
    assert runner.invoke(app, command + ["--execute"]).exit_code == 0
    assert "The blue door opened." in artifact_path.with_suffix(".txt").read_text()
    assert len(calls) == 1


def test_scene_splitting_tracks_original_offsets_and_scopes_cast(chapter, monkeypatch):
    book, _, _ = chapter
    path = Path(dramatize.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    scene = script["scenes"][0]
    beat = scene["beats"][1]
    beat.update(text="  Please come in.  It is raining outside.", attribution="uncertain",
                attribution_note="An unseen speaker.")
    script["speakers"][1]["kind"] = "unknown"
    dramatize.revise_script(book, "006", script, reason="Record the unknown speaker.",
                            expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    casting = book.work_dir / "radio_play/casting.json"
    atomic_json(casting, {"voices": {"narrator": "voice-a", "visitor": "voice-b"},
                          "aliases": {"006:tommy": "visitor"}})
    before = files(book.work_dir)
    monkeypatch.setenv("FORAGE_DRAMATIZE_MODEL", "unavailable-generation-model")
    plan = radio_play_audio.prepare_radio_play(book, "006", max_chars=20)
    assert files(book.work_dir) == before
    assert plan["cast"]["tommy"] == {"name": "Tommy", "role": "visitor", "voice_id": "voice-b"}
    slices = []
    for clip in plan["scenes"][0]["dialogue"]:
        inputs = clip["request"]["body"]["inputs"]
        assert sum(len(turn["text"]) for turn in inputs) <= 20
        for turn, item in zip(clip["turns"], inputs, strict=True):
            if turn["beat_id"] == beat["id"]:
                slices.append(item["text"])
                assert item["text"] == beat["text"][turn["start"]:turn["end"]]
    assert slices == ["Please come in.", "It is raining", "outside."]
    artifact = {**dramatize.load_current_script(book, "006"), "chapter_id": "007"}
    later = radio_play_audio._plan(artifact, *radio_play_audio._casting(casting), 20, opening=[])
    assert later["cast"]["tommy"]["role"] == "007:tommy"
    assert later["cast"]["tommy"]["voice_id"] is None


def test_checkpoint_recovers_clips_and_remix_reuses_them(chapter, monkeypatch):
    book, _, _ = chapter
    path = Path(dramatize.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    script["scenes"][0]["sound_effects"] = [effect()]
    dramatize.revise_script(book, "006", script, reason="Add a door sound.",
                            expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    casting = book.work_dir / "radio_play/casting.json"
    provider = ClipProvider()
    with pytest.raises(ValueError, match="missing voice IDs"):
        radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    assert not provider.requests
    atomic_json(casting, {"voices": {"narrator": "voice-a", "tommy": "voice-b"}})
    provider.fail_effect = True
    with pytest.raises(RuntimeError, match="unavailable"):
        radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    preview = radio_play_audio.prepare_radio_play(book, "006")
    assert not Path(preview["manifest_path"]).exists()
    assert preview["counts"] == {"reused": 3, "planned": 1, "generated": 0, "uncast": 0}
    provider.fail_effect = False
    ready = radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    assert ready["counts"]["generated"] == 1 and len(provider.requests) == 5
    dialogue = ready["scenes"][0]["dialogue"][0]
    metadata = json.loads((book.work_dir / dialogue["metadata_path"]).read_text())
    assert len(metadata["timing"]["voice_segments"]) == 3
    assert metadata["timing"]["alignment"] is None
    script["scenes"][0]["sound_effects"][0]["mix"]["gain_db"] = -20
    dramatize.revise_script(book, "006", script, reason="Lower the effect level.",
                            expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    remix = radio_play_audio.prepare_radio_play(book, "006", execute=True)
    assert remix["counts"]["reused"] == 4
    assert remix["script_sha256"] != ready["script_sha256"]
    (book.work_dir / dialogue["audio_path"]).write_bytes(b"corrupt audio")
    recovered = radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    assert recovered["counts"]["generated"] == 1 and len(provider.requests) == 6
    atomic_json(casting, {"voices": {"narrator": "voice-a", "tommy": "voice-c"}})
    recast = radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    assert recast["counts"]["generated"] == 1 and recast["counts"]["reused"] == 3
    assert recast["scenes"][0]["effects"] == remix["scenes"][0]["effects"]
    book.metadata["author"] = "A. Writer"
    credited = radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    assert credited["counts"]["generated"] == 1 and credited["counts"]["reused"] == 3
    assert credited["scenes"] == recast["scenes"]
    assert credited["opening"][0]["text"] == "A Story.\n\nBy A. Writer."


def test_scene_splitting_limits_distinct_voices():
    cast = {str(i): {"role": str(i), "voice_id": str(i)} for i in range(11)}
    beats = [{"id": role, "speaker": role, "text": "Hello.", "delivery": []} for role in cast]
    batches = list(radio_play_audio._split_scene({"beats": beats}, cast, radio_play_audio.MAX_CHARS))
    assert [len(request["body"]["inputs"]) for request, _ in batches] == [10, 1]


def test_levels_only_revision_reuses_every_clip(chapter, monkeypatch):
    book, _, _ = chapter
    path = Path(dramatize.dramatize_chapter(book, "006", execute=True)["script_path"])
    script = sample_script()
    cue = effect()
    script["scenes"][0]["sound_effects"] = [cue]
    dramatize.revise_script(book, "006", script, reason="Add a test effect.",
                            expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    atomic_json(book.work_dir / "radio_play/casting.json", {"voices": {"narrator": "a", "tommy": "b"}})
    provider = ClipProvider()
    prepared = radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    response_cue = {"id": cue["id"], "gain_db": -8, "foreground": True, "duration_seconds": 4}
    calls = []

    def generate(**call):
        calls.append(call)
        assert batch_enabled() and call["cache"] is False
        assert "forcefully the text describes the action" in call["prompt"]
        assert "Follow each consequential action into its immediate aftermath" not in call["prompt"]
        assert "The door opened." in call["prompt"]
        response = {"chapter_id": "006", "scenes": [{"id": "scene_001", "sound_effects": [response_cue]}]}
        return LLMResponse(json.dumps(response), "anthropic:fixture", 42, 30, 0, "end_turn")

    monkeypatch.setattr(dramatize, "complete", generate)
    command = ["dramatize-sound", "story", "006", "--workspace", str(book.work_dir.parents[1]), "--levels-only"]
    runner = CliRunner()
    assert "planned" in runner.invoke(app, command).output and not calls
    before = path.read_bytes()
    result = runner.invoke(app, command + ["--execute"])
    assert result.exit_code == 1 and "sound level revision" in result.output
    assert path.read_bytes() == before

    response_cue.pop("duration_seconds")
    result = runner.invoke(app, command + ["--execute"])
    assert result.exit_code == 0 and "generated" in result.output
    cue["mix"].update(gain_db=-8, foreground=True)
    assert dramatize.load_current_script(book, "006")["script"] == script
    assert "reused" in runner.invoke(app, command + ["--execute"]).output and len(calls) == 2

    revised = radio_play_audio.prepare_radio_play(book, "006", execute=True, client=provider)
    assert revised["counts"] == {"generated": 0, "reused": 4, "planned": 0, "uncast": 0}
    assert revised["scenes"] == prepared["scenes"] and len(provider.requests) == 4


def test_opening_uses_source_number_and_preserves_named_sections(chapter):
    book, _, _ = chapter
    atomic_json(book.work_dir / "plan.json", {
        "author": "A. Writer", "segments": [
            {"id": "001", "title": "Prologue"},
            {"id": "002", "kind": "part", "raw_heading": "Part I—Arrival"},
            {"id": "003", "kind": "chapter", "raw_heading": "I", "title": "The Door"},
            {"id": "004", "kind": "chapter"},
            {"id": "005", "kind": "chapter", "number": "IX", "title": "Journey's End"},
        ],
    })
    opening = radio_play_audio.radio_play_opening
    assert opening(book, "001") == [{"kind": "chapter", "text": "Prologue."}]
    assert opening(book, "002") == [{"kind": "chapter", "text": "Part 1—Arrival."}]
    assert opening(book, "003") == [
        {"kind": "title", "text": "A Story.\n\nBy A. Writer."},
        {"kind": "chapter", "text": "Chapter 1. The Door."},
    ]
    assert opening(book, "004") == [{"kind": "chapter", "text": "Chapter 2."}]
    assert opening(book, "005") == [{"kind": "chapter", "text": "Chapter 9. Journey's End."}]


@pytest.mark.parametrize("kind", ["chapter", "part"])
def test_book_credit_uses_the_first_retained_chapter_or_section(chapter, kind):
    book, _, _ = chapter
    atomic_json(book.work_dir / "plan.json", {"segments": [
        {"id": "001", "kind": kind, "number": "I", "skipped": True},
        {"id": "002", "kind": kind, "number": "II", "target_word_count": 0},
        {"id": "003", "kind": kind, "raw_heading": f"{kind.title()} III"},
        {"id": "004", "kind": kind, "raw_heading": f"{kind.title()} IV"},
    ]})
    opening = radio_play_audio.radio_play_opening
    assert opening(book, "003") == [
        {"kind": "title", "text": "A Story."},
        {"kind": "chapter", "text": f"{kind.title()} 3."},
    ]
    assert opening(book, "004") == [{"kind": "chapter", "text": f"{kind.title()} 4."}]


def test_recording_prompt_preserves_short_requests_and_bounds_long_direction():
    cue = effect(prompt="x" * 450)
    assert radio_play_audio._recording_prompt(cue) == cue["prompt"]
    cue.update(prompt="Leather heels " + "on wood " * 70 + "stop abruptly.",
               behavior="rhythmic",
               performance={"emotion": "fear", "force": "gentle", "gesture": "Descending stairs."})
    text = radio_play_audio._effect_item(cue)["request"]["body"]["text"]
    assert len(text) <= 450
    assert text.startswith("Leather heels") and "stop abruptly." in text
    assert "fear" in text and "Descending stairs." in text and "Rhythmic" in text
    assert dramatize.sound_prompt(cue) != text


def test_long_ambience_keeps_place_and_perspective():
    cue = effect(prompt="Distant street " * 55, kind="ambience", behavior="environmental",
                 environment={"place": "Railway station", "perspective": "Beyond glass"})
    text = radio_play_audio._recording_prompt(cue)
    assert len(text) <= 450
    assert "Railway station" in text and "Beyond glass" in text and "Seamless loop" in text
