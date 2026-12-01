"""The judge loop uses the vision model only as a discriminator.

Anchor detection asked the model to emit coordinates and got waists and chests
at 0.9 stated confidence. Here the model only ever answers discrimination
questions — "what does this tail land on", "which marker sits on the face" —
and every coordinate stays on our side of the call. These tests fake the model
and the compositor to pin the deterministic loop around it: verdict
validation, the candidate ladder, marker application, retry control, and the
refusal to invent an anchor when the model declines to pick one.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from scripts.graphic_tail_judge import (
    _apply_marker_choice,
    _draw_markers,
    _ladder_candidates,
    _page_ratio_to_source_ratio,
    _validate_judge_report,
    _validate_marker_report,
    _verdict_passes,
    run_tail_judge,
)
from scripts.graphic_speaker_anchor import _fit_panel_ratio_to_page_ratio
from scripts.letter_graphic_novel_pages import Box

PAGE_W, PAGE_H = 300, 400

STORYBOARD = {
    "pages": [
        {
            "page_number": 6,
            "page_size": {"width": PAGE_W, "height": PAGE_H},
            "panels": [
                {
                    "panel_number": 3,
                    "box": {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0},
                    "image": "panel.png",
                    "texts": [
                        {
                            "kind": "speech",
                            "speaker": "Tom Buchanan",
                            "text": "Never heard of them.",
                            "text_index": 1,
                        },
                    ],
                },
            ],
        },
    ],
}

ANCHORS = {
    "pages": [
        {
            "page_number": 6,
            "anchors": [
                {
                    "panel_number": 3,
                    "text_index": 1,
                    "kind": "speech",
                    "speaker": "Tom Buchanan",
                    "text": "Never heard of them.",
                    "visible": True,
                    "confidence": 0.9,
                    "mouth_point_ratio": {"x": 0.5, "y": 0.6},
                    "tail_target_point_ratio": {"x": 0.5, "y": 0.6},
                    "source_image_point_ratio": {"x": 0.5, "y": 0.6},
                },
            ],
        },
    ],
}


def _verdict(**overrides):
    verdict = {
        "text_index": 1,
        "tail_visible": True,
        "tip_location": "left of the blond man's chin",
        "lands_on": "face",
        "person_at_tip": "Tom Buchanan",
        "matches_intended_speaker": True,
        "attribution_reads_correctly": True,
        "confidence": 0.8,
        "evidence": "tail tip touches the jawline",
    }
    verdict.update(overrides)
    return verdict


def _judge_raw(**overrides) -> str:
    return json.dumps({"page_number": 6, "panel_number": 3, "verdicts": [_verdict(**overrides)]})


TARGETS = [
    {
        "page_number": 6,
        "panel_number": 3,
        "text_index": 1,
        "kind": "speech",
        "speaker": "Tom Buchanan",
        "text": "Never heard of them.",
        "speaker_visual_hint": "large blond man",
    },
]


class TestVerdictValidation:
    def test_a_clean_verdict_round_trips(self):
        verdicts = _validate_judge_report(
            json.loads(_judge_raw()), page_no=6, panel_no=3, targets=TARGETS
        )
        assert verdicts[1]["lands_on"] == "face"

    def test_a_missing_balloon_is_an_error_not_a_silent_pass(self):
        report = {"page_number": 6, "panel_number": 3, "verdicts": []}
        with pytest.raises(ValueError, match="missing verdicts"):
            _validate_judge_report(report, page_no=6, panel_no=3, targets=TARGETS)

    def test_an_invented_landing_category_is_rejected(self):
        report = json.loads(_judge_raw(lands_on="somewhere"))
        with pytest.raises(ValueError, match="lands_on"):
            _validate_judge_report(report, page_no=6, panel_no=3, targets=TARGETS)


class TestPassRules:
    def test_face_and_near_head_pass(self):
        for landing in ("face", "near_head"):
            verdict = _validate_judge_report(
                json.loads(_judge_raw(lands_on=landing)), page_no=6, panel_no=3, targets=TARGETS
            )[1]
            assert _verdict_passes(verdict)

    def test_the_right_persons_torso_still_fails(self):
        # This is the page 11 panel 2 failure: the tail reached Tom, but at
        # his waistcoat. Correct character, unreadable attribution.
        verdict = _validate_judge_report(
            json.loads(_judge_raw(lands_on="torso")), page_no=6, panel_no=3, targets=TARGETS
        )[1]
        assert not _verdict_passes(verdict)

    def test_the_wrong_person_fails_even_on_a_face(self):
        verdict = _validate_judge_report(
            json.loads(_judge_raw(matches_intended_speaker=False, person_at_tip="Nick")),
            page_no=6,
            panel_no=3,
            targets=TARGETS,
        )[1]
        assert not _verdict_passes(verdict)

    def test_a_reader_hesitation_fails_regardless_of_geometry(self):
        verdict = _validate_judge_report(
            json.loads(_judge_raw(attribution_reads_correctly=False)),
            page_no=6,
            panel_no=3,
            targets=TARGETS,
        )[1]
        assert not _verdict_passes(verdict)


class TestLadder:
    def test_the_ladder_climbs_from_the_failed_anchor_toward_the_top(self):
        # Detection misses run low — waists instead of faces — so candidates
        # must extend upward from the failed anchor, not below it.
        candidates = _ladder_candidates({"x": 0.5, "y": 0.45})
        ys = [y for _, _, y in candidates]
        assert min(ys) <= 0.1
        assert max(ys) <= 0.45 + 0.061

    def test_labels_are_unique_and_within_the_alphabet(self):
        candidates = _ladder_candidates({"x": 0.5, "y": 0.9})
        labels = [label for label, _, _ in candidates]
        assert len(labels) == len(set(labels))
        assert len(labels) <= 26

    def test_a_very_high_anchor_still_yields_candidates(self):
        assert _ladder_candidates({"x": 0.5, "y": 0.01})


class TestCoordinateMapping:
    def test_source_to_page_roundtrips_through_the_crop(self):
        source_size = (200, 300)
        panel_box = Box(10, 20, 110, 170)  # different aspect: crop is real
        source_ratio = {"x": 0.5, "y": 0.5}
        page_ratio = _fit_panel_ratio_to_page_ratio(
            source_size=source_size, panel_box=panel_box, ratio=source_ratio
        )
        back = _page_ratio_to_source_ratio(
            source_size=source_size, panel_box=panel_box, ratio=page_ratio
        )
        assert abs(back["x"] - 0.5) < 0.01
        assert abs(back["y"] - 0.5) < 0.01


class TestMarkerPick:
    CANDIDATES = [("A", 0.4, 0.2), ("B", 0.5, 0.3), ("C", 0.6, 0.4)]

    def test_a_known_marker_is_accepted(self):
        choice = _validate_marker_report(
            {"speaker": "Tom", "marker": "b", "confidence": 0.7},
            candidates=self.CANDIDATES,
        )
        assert choice == ("B", 0.7)

    def test_null_means_no_anchor_not_an_error(self):
        assert (
            _validate_marker_report(
                {"speaker": "Tom", "marker": None, "confidence": 0.2},
                candidates=self.CANDIDATES,
            )
            is None
        )

    def test_an_unknown_marker_is_rejected(self):
        with pytest.raises(ValueError, match="unknown marker"):
            _validate_marker_report(
                {"speaker": "Tom", "marker": "Z", "confidence": 0.7},
                candidates=self.CANDIDATES,
            )

    def test_applying_a_choice_moves_the_anchor_to_known_coordinates(self):
        updated = _apply_marker_choice(
            ANCHORS["pages"][0]["anchors"][0],
            label="A",
            confidence=0.7,
            candidates=self.CANDIDATES,
            source_size=(PAGE_W, PAGE_H),
            panel_box=Box(0, 0, PAGE_W, PAGE_H),
        )
        assert updated["source_image_point_ratio"] == {"x": 0.4, "y": 0.2}
        assert updated["source"] == "tail_judge_marker_pick"
        # Same aspect, so page ratio equals source ratio.
        assert abs(updated["tail_target_point_ratio"]["x"] - 0.4) < 0.01
        assert abs(updated["tail_target_point_ratio"]["y"] - 0.2) < 0.01

    def test_marker_overlay_renders(self, tmp_path):
        art = tmp_path / "panel.png"
        Image.new("RGB", (PAGE_W, PAGE_H), (90, 60, 50)).save(art)
        out = _draw_markers(art, self.CANDIDATES, tmp_path / "marked.png")
        with Image.open(out) as marked:
            assert marked.size == (PAGE_W, PAGE_H)


class _Harness:
    """Fake compositor and vision model with scripted answers."""

    def __init__(self, tmp_path: Path, vision_script: list[str]):
        self.run_dir = tmp_path / "run"
        self.panel_dir = self.run_dir / "panel_art"
        self.panel_dir.mkdir(parents=True)
        Image.new("RGB", (PAGE_W, PAGE_H), (90, 60, 50)).save(self.panel_dir / "panel.png")
        self.storyboard_path = self.run_dir / "storyboard.json"
        self.storyboard_path.write_text(json.dumps(STORYBOARD), encoding="utf-8")
        self.anchors_path = self.run_dir / "anchors_in.json"
        self.anchors_path.write_text(json.dumps(ANCHORS), encoding="utf-8")
        self.vision_script = list(vision_script)
        self.vision_calls: list[str] = []
        self.compose_calls: list[Path] = []

    def compose(self, anchors_path: Path, round_dir: Path) -> dict:
        self.compose_calls.append(anchors_path)
        lettered = round_dir / "lettered_pages"
        lettered.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (PAGE_W, PAGE_H), (200, 200, 200)).save(lettered / "page_006.png")
        return {}

    def vision(self, rendered: str, image_path: Path, *, system, tokens) -> str:
        self.vision_calls.append(rendered)
        return self.vision_script.pop(0)

    def run(self, **kwargs):
        return run_tail_judge(
            self.run_dir,
            storyboard_path=self.storyboard_path,
            panel_dir=self.panel_dir,
            anchors_path=self.anchors_path,
            vision_fn=self.vision,
            compose_fn=self.compose,
            **kwargs,
        )


MARKER_RAW = json.dumps(
    {"speaker": "Tom Buchanan", "marker": "B", "confidence": 0.75, "evidence": "on the chin"}
)


class TestLoopControl:
    def test_a_passing_tail_ends_the_loop_in_one_round(self, tmp_path):
        harness = _Harness(tmp_path, [_judge_raw()])
        report = harness.run()
        assert report["passed"] == ["6.3.1"]
        assert report["unresolved"] == []
        # One judged round plus the final review render.
        assert len(harness.compose_calls) == 2

    def test_a_failing_tail_is_repaired_via_marker_pick_and_rejudged(self, tmp_path):
        harness = _Harness(
            tmp_path,
            [_judge_raw(lands_on="torso"), MARKER_RAW, _judge_raw()],
        )
        report = harness.run()
        assert report["passed"] == ["6.3.1"]
        assert len(harness.compose_calls) == 3, "repair must recompose before re-judging"
        anchors_out = json.loads((harness.run_dir / "speaker_anchors_judged.json").read_text())
        anchor = anchors_out["pages"][0]["anchors"][0]
        assert anchor["source"] == "tail_judge_marker_pick"
        assert anchor["tail_judge"]["passed"] is True
        # Marker B of the ladder is a coordinate we chose, not one the model
        # emitted: it must differ from the failed anchor's position.
        assert anchor["source_image_point_ratio"] != {"x": 0.5, "y": 0.6}

    def test_a_declined_marker_leaves_the_anchor_alone_and_reports_unresolved(self, tmp_path):
        declined = json.dumps(
            {"speaker": "Tom Buchanan", "marker": None, "confidence": 0.2, "evidence": "hidden"}
        )
        # Two calls only: a declined pick must not trigger a re-judge of an
        # unchanged render.
        harness = _Harness(tmp_path, [_judge_raw(lands_on="torso"), declined])
        report = harness.run()
        assert report["unresolved"] == ["6.3.1"]
        anchors_out = json.loads((harness.run_dir / "speaker_anchors_judged.json").read_text())
        anchor = anchors_out["pages"][0]["anchors"][0]
        assert anchor["source_image_point_ratio"] == {"x": 0.5, "y": 0.6}
        assert anchor["tail_judge"]["passed"] is False

    def test_rounds_are_bounded(self, tmp_path):
        harness = _Harness(
            tmp_path,
            [
                _judge_raw(lands_on="torso"),
                MARKER_RAW,
                _judge_raw(lands_on="torso"),
                MARKER_RAW,
                _judge_raw(lands_on="torso"),
            ],
        )
        report = harness.run(max_rounds=2)
        assert report["unresolved"] == ["6.3.1"]
        assert len(report["rounds"]) == 3
        assert not harness.vision_script, "every scripted call should be consumed"

    def test_a_repair_that_regresses_a_neighbour_is_rolled_back(self, tmp_path):
        # Live run, round 2, page 11 panel 3: repairing one balloon's anchor
        # re-laid-out the panel and broke the other balloon, and the loop
        # shipped that last attempt. Each panel must ship its best round.
        two_balloons = json.loads(json.dumps(STORYBOARD))
        two_balloons["pages"][0]["panels"][0]["texts"].append(
            {
                "kind": "speech",
                "speaker": "Daisy Buchanan",
                "text": "That's right.",
                "text_index": 2,
            }
        )
        harness = _Harness(tmp_path, [])
        harness.storyboard_path.write_text(json.dumps(two_balloons), encoding="utf-8")
        anchors_in = json.loads(json.dumps(ANCHORS))
        anchors_in["pages"][0]["anchors"].append(
            {
                "panel_number": 3,
                "text_index": 2,
                "kind": "speech",
                "speaker": "Daisy Buchanan",
                "text": "That's right.",
                "visible": True,
                "confidence": 0.9,
                "mouth_point_ratio": {"x": 0.6, "y": 0.7},
                "tail_target_point_ratio": {"x": 0.6, "y": 0.7},
                "source_image_point_ratio": {"x": 0.6, "y": 0.7},
            }
        )
        harness.anchors_path.write_text(json.dumps(anchors_in), encoding="utf-8")

        def raw2(v1, v2):
            return json.dumps({
                "page_number": 6,
                "panel_number": 3,
                "verdicts": [_verdict(**v1), _verdict(text_index=2, **v2)],
            })

        harness.vision_script = [
            # Round 0: balloon 1 passes, balloon 2 lands on a torso.
            raw2({}, {"lands_on": "torso"}),
            json.dumps({"speaker": "Daisy Buchanan", "marker": "B", "confidence": 0.7}),
            # Round 1: the repair regressed balloon 1 and fixed nothing.
            raw2({"lands_on": "torso"}, {"lands_on": "torso"}),
        ]
        report = harness.run(max_rounds=1)
        assert report["selected_rounds"] == {"6.3": 0}
        assert report["passed"] == ["6.3.1"]
        assert report["unresolved"] == ["6.3.2"]
        anchors_out = json.loads((harness.run_dir / "speaker_anchors_judged.json").read_text())
        repaired = [
            a for a in anchors_out["pages"][0]["anchors"] if a["text_index"] == 2
        ][0]
        assert repaired["source_image_point_ratio"] == {"x": 0.6, "y": 0.7}, (
            "the shipped anchor must be round 0's, not the regressed repair"
        )
        assert repaired.get("source") != "tail_judge_marker_pick"

    def test_an_empty_response_costs_one_retry_not_the_run(self, tmp_path):
        # A reasoning model can burn its whole output budget thinking and
        # return empty text — this killed the first live run.
        harness = _Harness(tmp_path, ["", _judge_raw()])
        report = harness.run()
        assert report["passed"] == ["6.3.1"]
        assert len(harness.vision_calls) == 2

    def test_a_marker_that_stays_empty_degrades_to_declined(self, tmp_path):
        harness = _Harness(
            tmp_path,
            [_judge_raw(lands_on="torso"), "", ""],
        )
        report = harness.run()
        assert report["unresolved"] == ["6.3.1"]
        assert len(report["marker_errors"]) == 1
        assert "empty model output" in report["marker_errors"][0]["error"]
        assert not harness.vision_script, "the marker call should retry exactly once"

    def test_a_parsable_raw_file_is_reused_without_a_call(self, tmp_path):
        harness = _Harness(tmp_path, [])
        raw_dir = harness.run_dir / "tail_judge" / "round_00" / "raw"
        raw_dir.mkdir(parents=True)
        (raw_dir / "judge_p006_p003.txt").write_text(_judge_raw(), encoding="utf-8")
        report = harness.run()
        assert report["passed"] == ["6.3.1"]
        assert harness.vision_calls == []

    def test_dry_run_writes_prompts_but_never_calls_the_model(self, tmp_path):
        harness = _Harness(tmp_path, [])
        report = harness.run(dry_run=True)
        assert harness.vision_calls == []
        assert report["dry_run"] is True
        prompt_dir = harness.run_dir / "tail_judge" / "round_00" / "prompts"
        assert list(prompt_dir.glob("judge_*.md"))
        assert not (harness.run_dir / "speaker_anchors_judged.json").exists()
