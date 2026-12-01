"""Dialogue-first authoring: the deterministic frame around the writer.

The writer has free-adaptation license, so almost nothing about the *content*
can be pinned. What can be pinned is the frame that past failures escaped
through: scripts that reference speakers who are not present, judge reports
that flag nothing while failing, repairs that quietly rewrite unflagged
scenes, and storyboards that drop or reorder scripted lines. Every check here
runs a fake LLM; no test spends money.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.graphic_scene_script import (
    render_annotated_stream,
    render_stream,
    run_judge,
    script_stats,
    validate_fidelity_report,
    validate_judge_report,
    validate_scene_script,
    validate_storyboard_against_script,
)


def _line(**overrides):
    line = {
        "speaker": "Tom Buchanan",
        "kind": "speech",
        "text": "Civilization is going to pieces.",
        "purpose": "declare",
        "grounding": "quote",
        "source_note": "direct quote",
    }
    line.update(overrides)
    return line


def _scene(**overrides):
    scene = {
        "scene_id": 1,
        "location": "Buchanan drawing room",
        "time": "evening",
        "present": ["Tom Buchanan", "Nick Carraway"],
        "goal": "establish Tom's bluster",
        "staging_notes": "opulent room, Tom looming",
        "captions": [{"purpose": "transition", "text": "That evening, East Egg."}],
        "exchange": [
            _line(),
            _line(
                speaker="Nick Carraway",
                text="Is that so?",
                purpose="probe",
                grounding="invented",
                source_note="",
            ),
        ],
    }
    scene.update(overrides)
    return scene


class TestScriptValidation:
    def test_a_clean_script_passes_and_counts_words(self):
        script = validate_scene_script({"scenes": [_scene()]})
        stats = script_stats(script)
        assert stats["dialogue_lines"] == 2
        assert stats["grounding"] == {"quote": 1, "invented": 1}
        assert 0 < stats["dialogue_share"] < 1

    def test_a_speaker_not_present_in_the_scene_is_rejected(self):
        scene = _scene(present=["Nick Carraway"])
        with pytest.raises(ValueError, match="not present"):
            validate_scene_script({"scenes": [scene]})

    def test_a_line_over_the_word_cap_is_rejected(self):
        scene = _scene()
        scene["exchange"][0]["text"] = " ".join(["word"] * 23)
        with pytest.raises(ValueError, match="over 22 words"):
            validate_scene_script({"scenes": [scene]})

    def test_an_unlabelled_grounding_is_rejected(self):
        scene = _scene()
        scene["exchange"][0]["grounding"] = "vibes"
        with pytest.raises(ValueError, match="grounding"):
            validate_scene_script({"scenes": [scene]})

    def test_duplicate_scene_ids_are_rejected(self):
        with pytest.raises(ValueError, match="duplicate"):
            validate_scene_script({"scenes": [_scene(), _scene()]})


class TestStream:
    def test_the_stream_is_reading_order_and_nothing_else(self):
        stream = render_stream({"scenes": [_scene()]})
        assert stream.index("[caption] That evening") < stream.index("Tom Buchanan:")
        assert "goal" not in stream
        assert "staging" not in stream
        assert "grounding" not in stream

    def test_thoughts_are_marked_for_the_judge(self):
        scene = _scene()
        scene["exchange"][1]["kind"] = "thought"
        assert "Nick Carraway (thought):" in render_stream({"scenes": [scene]})


class TestJudgeReportValidation:
    def test_incoherent_with_no_issues_is_rejected(self):
        # "Fails, no reason given" is exactly the unactionable verdict the
        # old pipeline shipped as vision confidence numbers.
        report = {"scenes": [{"scene_id": 1, "coherent": False, "issues": []}]}
        with pytest.raises(ValueError, match="no issues"):
            validate_judge_report(report, scene_ids={1})

    def test_a_verdict_for_an_unknown_scene_is_rejected(self):
        report = {"scenes": [{"scene_id": 9, "coherent": True, "issues": []}]}
        with pytest.raises(ValueError, match="unknown scene"):
            validate_judge_report(report, scene_ids={1})

    def test_a_missing_scene_verdict_is_rejected(self):
        report = {"scenes": [{"scene_id": 1, "coherent": True, "issues": []}]}
        with pytest.raises(ValueError, match="missing verdicts"):
            validate_judge_report(report, scene_ids={1, 2})

    def test_an_invented_issue_type_is_rejected(self):
        report = {
            "scenes": [
                {
                    "scene_id": 1,
                    "coherent": False,
                    "issues": [{"type": "bad_vibes", "detail": "no"}],
                }
            ]
        }
        with pytest.raises(ValueError, match="issue type"):
            validate_judge_report(report, scene_ids={1})


def _judge_raw(coherent_ids, flagged=()):
    scenes = [
        {"scene_id": sid, "coherent": True, "issues": []} for sid in coherent_ids
    ]
    for sid in flagged:
        scenes.append({
            "scene_id": sid,
            "coherent": False,
            "issues": [{"type": "stall", "detail": "scene does not advance"}],
        })
    return json.dumps({"scenes": scenes, "chapter_notes": "reads fine"})


class _Harness:
    def __init__(self, tmp_path: Path, script_scenes, vision_script):
        self.run_dir = tmp_path / "run"
        self.run_dir.mkdir(parents=True)
        (self.run_dir / "scene_script.json").write_text(
            json.dumps({"scenes": script_scenes}), encoding="utf-8"
        )
        self.chapter = tmp_path / "chapter.md"
        self.chapter.write_text("chapter text", encoding="utf-8")
        self.script = list(vision_script)
        self.calls: list[str] = []

    def llm(self, prompt: str, *, system, max_tokens, stage, model) -> str:
        self.calls.append(stage)
        return self.script.pop(0)

    def run(self, **kwargs):
        return run_judge(
            self.run_dir,
            book_id="gatsby",
            chapter_path=self.chapter,
            llm_fn=self.llm,
            **kwargs,
        )


FID_CLEAN = json.dumps({"findings": []})


def _fidelity_raw(scene_id=1, cls="voice_error"):
    return json.dumps({
        "findings": [
            {
                "valid": True,
                "class": cls,
                "scene_id": scene_id,
                "passage": "Good night, old sport—",
                "source_has": "'old sport' is Gatsby's signature phrase",
                "gate_test_answer": "a source-familiar reader would flinch",
            }
        ]
    })


class TestFidelityReportValidation:
    def test_invalid_findings_are_dropped_not_errors(self):
        report = json.loads(_fidelity_raw())
        report["findings"][0]["valid"] = False
        assert validate_fidelity_report(report, scene_ids={1}) == []

    def test_an_invented_class_is_rejected(self):
        report = json.loads(_fidelity_raw(cls="bad_vibes"))
        with pytest.raises(ValueError, match="class"):
            validate_fidelity_report(report, scene_ids={1})

    def test_a_finding_for_an_unknown_scene_is_rejected(self):
        report = json.loads(_fidelity_raw(scene_id=9))
        with pytest.raises(ValueError, match="unknown scene"):
            validate_fidelity_report(report, scene_ids={1})

    def test_the_annotated_stream_carries_grounding_and_staging(self):
        stream = render_annotated_stream({"scenes": [_scene()]})
        assert "[quote]:" in stream
        assert "[invented]:" in stream
        assert "[staging] opulent room" in stream


class TestJudgeLoop:
    def test_a_coherent_script_passes_in_one_round(self, tmp_path):
        harness = _Harness(tmp_path, [_scene()], [_judge_raw([1]), FID_CLEAN])
        result = harness.run()
        assert result["unresolved_scenes"] == []
        assert harness.calls == ["scene_coherence_judge", "scene_fidelity_critic"]
        assert (harness.run_dir / "scene_script.judged.json").exists()

    def test_a_flagged_scene_is_repaired_and_rejudged(self, tmp_path):
        repaired = dict(_scene())
        repaired["goal"] = "now it advances"
        harness = _Harness(
            tmp_path,
            [_scene()],
            [
                _judge_raw([], flagged=[1]),
                FID_CLEAN,
                json.dumps({"scenes": [repaired]}),
                _judge_raw([1]),
                FID_CLEAN,
            ],
        )
        result = harness.run()
        assert result["unresolved_scenes"] == []
        assert harness.calls == [
            "scene_coherence_judge",
            "scene_fidelity_critic",
            "scene_repair",
            "scene_coherence_judge",
            "scene_fidelity_critic",
        ]
        judged = json.loads(
            (harness.run_dir / "scene_script.judged.json").read_text()
        )
        assert judged["scenes"][0]["goal"] == "now it advances"

    def test_a_fidelity_finding_alone_triggers_repair(self, tmp_path):
        # The naive judge is happy — the scene is coherent — but the critic
        # sees Gatsby's signature phrase in Nick's mouth. That alone must
        # drive a repair round.
        repaired = dict(_scene())
        repaired["goal"] = "voice fixed"
        harness = _Harness(
            tmp_path,
            [_scene()],
            [
                _judge_raw([1]),
                _fidelity_raw(),
                json.dumps({"scenes": [repaired]}),
                _judge_raw([1]),
                FID_CLEAN,
            ],
        )
        result = harness.run()
        assert result["unresolved_scenes"] == []
        assert result["rounds"][0]["flagged"] == [1]
        assert result["rounds"][0]["fidelity_findings"][0]["class"] == "voice_error"
        judged = json.loads(
            (harness.run_dir / "scene_script.judged.json").read_text()
        )
        assert judged["scenes"][0]["goal"] == "voice fixed"

    def test_a_repair_that_rewrites_an_unflagged_scene_is_rejected(self, tmp_path):
        second = _scene(scene_id=2)
        sneaky = dict(second)
        sneaky["goal"] = "rewritten without permission"
        harness = _Harness(
            tmp_path,
            [_scene(), second],
            [
                _judge_raw([2], flagged=[1]),
                FID_CLEAN,
                json.dumps({"scenes": [dict(_scene()), sneaky]}),
            ],
        )
        with pytest.raises(ValueError, match="unflagged"):
            harness.run()

    def test_rounds_are_bounded_and_unresolved_is_reported(self, tmp_path):
        always_flagged = _judge_raw([], flagged=[1])
        repair = json.dumps({"scenes": [_scene()]})
        harness = _Harness(
            tmp_path,
            [_scene()],
            [
                always_flagged, FID_CLEAN, repair,
                always_flagged, FID_CLEAN, repair,
                always_flagged, FID_CLEAN,
            ],
        )
        result = harness.run(max_rounds=2)
        assert result["unresolved_scenes"] == [1]
        assert not harness.script


def _storyboard_for(script, *, panels_per_page=2):
    """A minimal storyboard that places the script correctly."""
    lines = [
        (line["speaker"], line["text"])
        for scene in script["scenes"]
        for line in scene["exchange"]
    ]
    panels = []
    for index, (speaker, text) in enumerate(lines):
        panels.append({
            "panel_number": index % panels_per_page + 1,
            "beat": "beat",
            "shot": "medium",
            "image_prompt": f"{speaker} standing in the drawing room, medium shot",
            "dialogue": [{"speaker": speaker, "text": text}],
        })
    pages = []
    for index in range(0, len(panels), panels_per_page):
        pages.append({
            "page_number": index // panels_per_page + 1,
            "panels": panels[index : index + panels_per_page],
        })
    return {"pages": pages}


class TestStoryboardIntegrity:
    def test_a_faithful_distribution_is_clean(self):
        script = {"scenes": [_scene()]}
        violations = validate_storyboard_against_script(
            _storyboard_for(script), script, panels_per_page=2
        )
        assert violations == []

    def test_a_dropped_line_is_reported(self):
        script = {"scenes": [_scene()]}
        storyboard = _storyboard_for(script)
        storyboard["pages"][0]["panels"][1]["dialogue"] = []
        violations = validate_storyboard_against_script(
            storyboard, script, panels_per_page=2
        )
        assert any("dropped" in v for v in violations)

    def test_an_invented_balloon_is_reported(self):
        script = {"scenes": [_scene()]}
        storyboard = _storyboard_for(script)
        storyboard["pages"][0]["panels"][0]["dialogue"].append(
            {"speaker": "Tom Buchanan", "text": "A line nobody wrote."}
        )
        violations = validate_storyboard_against_script(
            storyboard, script, panels_per_page=2
        )
        assert any("unscripted" in v for v in violations)

    def test_reordered_lines_are_reported(self):
        script = {"scenes": [_scene()]}
        storyboard = _storyboard_for(script)
        panel_a = storyboard["pages"][0]["panels"][0]
        panel_b = storyboard["pages"][0]["panels"][1]
        panel_a["dialogue"], panel_b["dialogue"] = (
            panel_b["dialogue"],
            panel_a["dialogue"],
        )
        # Speakers must stay visible in the swapped panels for this to test
        # order alone.
        panel_a["image_prompt"] += " with Nick Carraway"
        panel_b["image_prompt"] += " with Tom Buchanan"
        violations = validate_storyboard_against_script(
            storyboard, script, panels_per_page=2
        )
        assert any("out of script order" in v for v in violations)

    def test_a_speaker_invisible_in_their_panel_is_reported(self):
        script = {"scenes": [_scene()]}
        storyboard = _storyboard_for(script)
        storyboard["pages"][0]["panels"][0]["image_prompt"] = (
            "an empty drawing room at dusk"
        )
        violations = validate_storyboard_against_script(
            storyboard, script, panels_per_page=2
        )
        assert any("not named in the panel's image_prompt" in v for v in violations)

    def test_a_three_balloon_standard_panel_is_reported(self):
        script = {"scenes": [_scene()]}
        storyboard = _storyboard_for(script)
        panel = storyboard["pages"][0]["panels"][0]
        panel["dialogue"] = [
            {"speaker": "Tom Buchanan", "text": "One."},
            {"speaker": "Tom Buchanan", "text": "Two."},
            {"speaker": "Tom Buchanan", "text": "Three."},
            {"speaker": "Tom Buchanan", "text": "Four."},
        ]
        violations = validate_storyboard_against_script(
            storyboard, script, panels_per_page=2
        )
        assert any("balloons" in v for v in violations)
