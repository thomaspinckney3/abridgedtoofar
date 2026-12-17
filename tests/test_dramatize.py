"""Offline contract and recovery tests for chapter-level dramatic adaptation."""
from copy import deepcopy
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from forage import dramatize as d
from forage.artifacts import Book
from forage.cli import app
from forage.llm import LLMResponse
from forage.production_state import atomic_json, book_lock
from forage.source_fingerprint import source_fingerprint_for_stage


def sample_script():
    return {
        "chapter_id": "006",
        "speakers": [deepcopy(d.NARRATOR), {"id": "tommy", "name": "Tommy", "kind": "character",
                                          "description": "A cautious visitor.", "aliases": []}],
        "scenes": [{"id": "scene_001", "title": "At the door", "setting": "Outside a house.",
                    "directions": [{"id":"dir_001", "kind":"performance", "instruction":"Keep the exchange quiet.",
                                    "anchor":{"beat_id":"beat_0002", "edge":"start", "quote":None},
                                    "duration_seconds":None, "source_paragraphs":[2], "basis":"explicit"}],
                    "sound_effects": [], "beats": [
            {"id": "beat_0001", "speaker": "narrator", "text": "Tommy approached the house.",
             "delivery": [], "source_paragraphs": [1], "attribution": "narration", "attribution_note": ""},
            {"id": "beat_0002", "speaker": "tommy", "text": "Let me in.",
             "delivery": ["quietly"], "source_paragraphs": [2], "attribution": "explicit", "attribution_note": ""},
            {"id": "beat_0003", "speaker": "narrator", "text": "The door opened.",
             "delivery": [], "source_paragraphs": [3], "attribution": "narration", "attribution_note": ""},
        ]}], "review_notes": [],
    }


@pytest.fixture
def chapter(tmp_path, monkeypatch):
    for key in ("FORAGE_MODEL", "FORAGE_DRAMATIZE_MODEL"):
        monkeypatch.delenv(key, raising=False)
    source = tmp_path / "books/story/source.txt"
    source.parent.mkdir(parents=True)
    source.write_text("Original unabridged text MUST NOT enter this request.")
    book = Book("story", source, {"title": "A Story"}, tmp_path / "work/story")
    atomic_json(book.work_dir / "plan.json", {"segments": [
        {"id": "006", "title": "At the door", "target_word_count": 100},
        {"id": "007", "title": "Next chapter", "target_word_count": 100},
    ]})
    (book.work_dir / "segments").mkdir()
    (book.work_dir / "segments/006.md").write_text('Tommy approached the house.\n\n“Let me in,” said Tommy quietly.\n\nThe door opened.\n')
    (book.work_dir / "segments/007.md").write_text("Another chapter MUST NOT enter this request.")
    atomic_json(book.work_dir / "segments/006.checks.json", {"status": "drafted"})
    calls = []
    def generate(**kwargs):
        calls.append(kwargs)
        assert "Original unabridged text MUST NOT" not in kwargs["prompt"]
        assert "Another chapter MUST NOT" not in kwargs["prompt"]
        return LLMResponse(json.dumps(sample_script()), "fixture-model", 100, 100, 0, "stop")
    monkeypatch.setattr(d, "complete", generate)
    return book, calls, generate


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_preview_has_no_writes_or_model_calls(chapter):
    book, calls, _ = chapter
    before = files(book.work_dir)
    result = d.dramatize_chapter(book, "006")
    assert result["status"] == "planned" and result["source"]["paragraph_count"] == 3
    assert files(book.work_dir) == before and not calls


def test_generated_script_is_separate_traced_readable_and_reusable(chapter):
    book, calls, _ = chapter
    before = files(book.work_dir / "segments")
    result = d.dramatize_chapter(book, "006", execute=True)
    saved = json.loads(Path(result["script_path"]).read_text())
    assert saved["script"] == sample_script()
    assert saved["model"] == "fixture-model" and saved["source"]["path"] == "segments/006.md"
    assert saved["source"]["sha256"] == result["source"]["sha256"]
    rendered = Path(result["text_path"]).read_text()
    assert "Tommy — beat_0002 [source paragraphs 2]" in rendered
    assert "[Delivery: quietly]\nLet me in." in rendered
    assert "[Direction dir_001 (performance; beat_0002 start" in rendered
    assert "Keep the exchange quiet.]" in rendered
    assert d.dramatize_chapter(book, "006", execute=True)["status"] == "reused"
    assert len(calls) == 1 and files(book.work_dir / "segments") == before
    assert "Give each `ambience` cue a listening purpose" in calls[0]["prompt"]
    assert "Follow each consequential action into its immediate aftermath" in calls[0]["prompt"]
    assert not (book.work_dir / "radio_play/chapters/007.json").exists()


@pytest.mark.parametrize("change", ["text", "title", "model", "tokens", "cast", "prompt"])
def test_changed_inputs_regenerate_this_chapter(chapter, monkeypatch, change):
    book, calls, _ = chapter
    first = d.dramatize_chapter(book, "006", execute=True)
    options = {}
    if change == "text":
        path = book.work_dir / "segments/006.md"
        path.write_text(path.read_text().replace("house", "old house"))
    elif change == "title":
        path = book.work_dir / "plan.json"
        plan = json.loads(path.read_text()); plan["segments"][0]["title"] = "Another title"
        atomic_json(path, plan)
    elif change == "model": options["model"] = "openai:test-model"
    elif change == "tokens": options["max_tokens"] = 8000
    elif change == "cast":
        book.metadata["radio_play"] = {"cast": [sample_script()["speakers"][1]]}
    else:
        load = d.load_prompt
        def different(name):
            prompt = load(name); prompt.body_template += "\nA revised direction."
            return prompt
        monkeypatch.setattr(d, "load_prompt", different)
    second = d.dramatize_chapter(book, "006", execute=True, **options)
    assert second["status"] == "generated" and len(calls) == 2
    assert first["request_sha256"] != second["request_sha256"]


def test_editing_other_chapters_does_not_invalidate_script(chapter):
    book, calls, _ = chapter
    d.dramatize_chapter(book, "006", execute=True)
    (book.work_dir / "segments/007.md").write_text("Other revised prose.")
    plan = json.loads((book.work_dir / "plan.json").read_text())
    plan["segments"][1]["title"] = "Changed elsewhere"
    atomic_json(book.work_dir / "plan.json", plan)
    assert d.dramatize_chapter(book, "006", execute=True)["status"] == "reused"
    assert len(calls) == 1


def test_manual_script_edits_survive_and_require_force_if_inputs_change(chapter):
    book, calls, _ = chapter
    first = d.dramatize_chapter(book, "006", execute=True)
    path = Path(first["script_path"])
    artifact = json.loads(path.read_text())
    artifact["script"]["scenes"][0]["beats"][1]["delivery"] = ["with restrained urgency"]
    atomic_json(path, artifact)
    edited = path.read_bytes()
    result = d.dramatize_chapter(book, "006", execute=True)
    assert result["status"] == "reused_edited" and path.read_bytes() == edited and len(calls) == 1
    assert "restrained urgency" in Path(result["text_path"]).read_text()
    source = book.work_dir / "segments/006.md"
    source.write_text(source.read_text().replace("house", "old house"))
    with pytest.raises(ValueError, match="manual edits"):
        d.dramatize_chapter(book, "006", execute=True)
    assert path.read_bytes() == edited and len(calls) == 1
    assert d.dramatize_chapter(book, "006", execute=True, force=True)["status"] == "generated"


@pytest.mark.parametrize("failure", ["truncated", "refusal", "invalid-json", "missing-ending", "provider-error"])
def test_failed_generation_preserves_prior_scripts(chapter, monkeypatch, failure):
    book, _, _ = chapter
    d.dramatize_chapter(book, "006", execute=True)
    before = files(book.work_dir / "radio_play")
    def fail(**kwargs):
        script = sample_script()
        if failure == "provider-error": raise RuntimeError("provider unavailable")
        if failure == "missing-ending": script["scenes"][0]["beats"].pop()
        text = "not JSON" if failure == "invalid-json" else json.dumps(script)
        stop = "length" if failure == "truncated" else "refusal" if failure == "refusal" else "stop"
        return LLMResponse(text, "mock", 0, 0, 0, stop)
    monkeypatch.setattr(d, "complete", fail)
    with pytest.raises((ValueError, RuntimeError)):
        d.dramatize_chapter(book, "006", execute=True, force=True)
    assert files(book.work_dir / "radio_play") == before


@pytest.mark.parametrize("during", ["chapter", "script"])
def test_concurrent_edits_are_not_overwritten_or_marked_current(chapter, monkeypatch, during):
    book, calls, generate = chapter
    d.dramatize_chapter(book, "006", execute=True)
    output = book.work_dir / "radio_play/chapters/006.json"
    before = output.read_bytes()
    def editing(**kwargs):
        if during == "chapter":
            path = book.work_dir / "segments/006.md"
            path.write_text(path.read_text().replace("house", "old house"))
        else:
            artifact = json.loads(output.read_text())
            artifact["script"]["scenes"][0]["directions"] = ["User edit during generation."]
            atomic_json(output, artifact)
        return generate(**kwargs)
    monkeypatch.setattr(d, "complete", editing)
    with pytest.raises(ValueError, match="changed during generation"):
        d.dramatize_chapter(book, "006", execute=True, force=True)
    assert len(calls) == 2
    assert output.read_bytes() == before if during == "chapter" else "User edit" in output.read_text()


def test_export_failure_recovers_without_repeating_model_call(chapter, monkeypatch):
    book, calls, _ = chapter
    write = d.atomic_text
    def fail(*args): raise OSError("export unavailable")
    monkeypatch.setattr(d, "atomic_text", fail)
    with pytest.raises(OSError, match="export unavailable"):
        d.dramatize_chapter(book, "006", execute=True)
    monkeypatch.setattr(d, "atomic_text", write)
    result = d.dramatize_chapter(book, "006", execute=True)
    assert result["status"] == "reused" and Path(result["text_path"]).is_file() and len(calls) == 1


def test_execution_uses_book_lock(chapter):
    book, calls, _ = chapter
    with book_lock(book), pytest.raises(RuntimeError, match="already running"):
        d.dramatize_chapter(book, "006", execute=True)
    assert not calls


@pytest.mark.parametrize("bad_id", ["../006", "006/../../source", "", "x" * 65])
def test_unsafe_chapter_ids_rejected_before_provider(chapter, bad_id):
    book, calls, _ = chapter
    with pytest.raises(ValueError, match="chapter ID"):
        d.dramatize_chapter(book, bad_id, execute=True)
    assert not calls


def test_output_symlink_escape_rejected_before_provider(chapter, tmp_path):
    book, calls, _ = chapter
    outside = tmp_path / "outside"; outside.mkdir()
    (book.work_dir / "radio_play").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="escapes"):
        d.dramatize_chapter(book, "006", execute=True)
    assert not calls and not list(outside.iterdir())


@pytest.mark.parametrize("status", ["truncated", "error", "cut", "unknown"])
def test_incomplete_draft_not_adapted(chapter, status):
    book, calls, _ = chapter
    atomic_json(book.work_dir / "segments/006.checks.json", {"status": status})
    with pytest.raises(ValueError, match="successful draft"):
        d.dramatize_chapter(book, "006", execute=True)
    assert not calls


def test_internal_notes_do_not_enter_script_prompt(chapter):
    book, _, _ = chapter
    path = book.work_dir / "segments/006.md"
    path.write_text(path.read_text() + '\n<!-- FORAGE_CHAPTER_NOTES {"summary":"INTERNAL CRITIC CONTENT"} -->')
    request = d.build_dramatic_request(book, "006")
    assert "INTERNAL CRITIC CONTENT" not in request.call["prompt"]
    assert request.source["paragraph_count"] == 3


def test_uncertain_speakers_are_preserved_and_flagged(chapter):
    book, _, _ = chapter
    script = sample_script()
    script["speakers"][1].update(id="unknown_1", name="Unidentified voice", kind="unknown")
    script["scenes"][0]["beats"][1].update(speaker="unknown_1", attribution="uncertain", attribution_note="The chapter does not identify the voice.")
    script["review_notes"] = [{"source_paragraphs": [2], "note": "Review the unidentified voice."}]
    result = d.dramatize_chapter(book, "006", execute=True,
        generate=lambda **kwargs: LLMResponse(json.dumps(script), "mock", 0, 0, 0, "stop"))
    assert result["uncertain_beats"] == 1 and result["review_notes"] == 1
    assert "Attribution uncertain" in Path(result["text_path"]).read_text()


@pytest.mark.parametrize("defect", ["missing-paragraph", "range", "boolean-ref", "reordered", "unknown-speaker",
    "duplicate-beat", "duplicate-scene", "empty-text", "empty-scenes", "empty-beats", "direction-string",
    "wrong-chapter", "wrong-narrator", "unknown-kind", "unexplained-uncertainty", "extra-field", "invalid-note"])
def test_invalid_scripts_are_rejected(defect):
    script = sample_script(); scene = script["scenes"][0]; beats = scene["beats"]
    if defect == "missing-paragraph": beats.pop()
    elif defect == "range": beats[0]["source_paragraphs"] = [0]
    elif defect == "boolean-ref": beats[0]["source_paragraphs"] = [True]
    elif defect == "reordered": beats.reverse()
    elif defect == "unknown-speaker": beats[0]["speaker"] = "absent"
    elif defect == "duplicate-beat": beats[1]["id"] = beats[0]["id"]
    elif defect == "duplicate-scene": script["scenes"].append(deepcopy(scene))
    elif defect == "empty-text": beats[0]["text"] = " "
    elif defect == "empty-scenes": script["scenes"] = []
    elif defect == "empty-beats": scene["beats"] = []
    elif defect == "direction-string": beats[0]["delivery"] = "quietly"
    elif defect == "wrong-chapter": script["chapter_id"] = "007"
    elif defect == "wrong-narrator": script["speakers"][0]["kind"] = "character"
    elif defect == "unknown-kind": script["speakers"][1]["kind"] = "voice"
    elif defect == "unexplained-uncertainty": beats[1]["attribution"] = "uncertain"
    elif defect == "extra-field": beats[0]["voice_id"] = "invented-api-id"
    elif defect == "invalid-note": script["review_notes"] = [{"source_paragraphs": [99], "note": "bad"}]
    with pytest.raises(ValueError):
        d.validate_script(script, "006", 3, [d.NARRATOR])


def test_known_cast_identity_cannot_drift():
    script = sample_script()
    known = deepcopy(script["speakers"])
    script["speakers"][1]["id"] = "another_tommy"
    script["scenes"][0]["beats"][1]["speaker"] = "another_tommy"
    with pytest.raises(ValueError, match="must use tommy"):
        d.validate_script(script, "006", 3, known)


def test_speaker_change_within_one_source_paragraph_is_allowed():
    script = sample_script()
    for beat in script["scenes"][0]["beats"]:
        beat["source_paragraphs"] = [1]
    script["scenes"][0]["directions"][0]["source_paragraphs"] = [1]
    d.validate_script(script, "006", 1, [d.NARRATOR])


def test_review_note_can_reference_separate_passages_without_weakening_beat_order():
    script = sample_script()
    script["review_notes"] = [{"source_paragraphs": [1, 3], "note": "Related narration at the opening and ending."}]
    d.validate_script(script, "006", 3, [d.NARRATOR])
    script["scenes"][0]["beats"][0]["source_paragraphs"] = [1, 3]
    with pytest.raises(ValueError, match="consecutive"):
        d.validate_script(script, "006", 3, [d.NARRATOR])


@pytest.mark.parametrize("refs", [[3, 1], [1, 1], [True], [0], [4], []])
def test_review_note_still_requires_valid_unique_ordered_references(refs):
    script = sample_script()
    script["review_notes"] = [{"source_paragraphs": refs, "note": "Invalid references."}]
    with pytest.raises(ValueError, match="review note"):
        d.validate_script(script, "006", 3, [d.NARRATOR])


def test_cli_workspace_preview_and_execution(chapter):
    book, calls, _ = chapter
    workspace = book.work_dir.parent.parent
    command = ["dramatize", "story", "006", "--workspace", str(workspace)]
    preview = CliRunner().invoke(app, command)
    assert preview.exit_code == 0, preview.output
    assert "Preview only" in preview.output and not calls
    assert not (book.work_dir / "radio_play").exists()
    generated = CliRunner().invoke(app, command + ["--execute"])
    assert generated.exit_code == 0, generated.output
    assert "generated" in generated.output and len(calls) == 1
    invalid = CliRunner().invoke(app, ["dramatize", "story", "008", "--workspace", str(workspace), "--execute"])
    assert invalid.exit_code == 1 and "missing" in invalid.output
    assert len(calls) == 1


def test_model_routing_and_fingerprint_include_stage_resources(chapter, monkeypatch):
    book, _, _ = chapter
    monkeypatch.setenv("FORAGE_DRAMATIZE_MODEL", "openai:stage-override")
    assert d.build_dramatic_request(book, "006").call["model"] == "openai:stage-override"
    fingerprint = source_fingerprint_for_stage("dramatize:006")
    assert all(not item["missing"] for item in fingerprint["files"])
    assert any(item["path"] == "prompts/dramatize_chapter.md" for item in fingerprint["files"])
