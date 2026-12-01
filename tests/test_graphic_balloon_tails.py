"""A balloon tail has to point at the speaker, and out of the balloon.

Both failed on real pages. Rendering Gatsby chapter 1 pages 6/7/11, six of
twelve balloons drew their tail *inside* themselves — the attach-side chain
had no case for an anchor the balloon had grown over, so it drew the triangle
from the bottom edge upward, striking the outline through the last two lines of
text. Every one of the six was four lines or taller.

The anchor was wrong to begin with. With no vision detection the letterer fell
back to `ANCHOR_Y["mouth"]`, a fixed 0.34 of the panel, while the layout stage
had staged those faces at 0.54 and written a `mouth_point` for each. Aiming at
the staged mouth both points the tail at the character the art was directed to
draw and keeps it clear of the balloon, because the layout stages figures out
of the text boxes.
"""

from __future__ import annotations

import math

from PIL import Image

from scripts.compose_graphic_panel_page import _staged_mouth_ratio
from scripts.letter_graphic_novel_frames import (
    _anchor_outside_balloon,
    _attach_side,
    _draw_speech_balloon,
    _speech_tail_curves,
)
from scripts.letter_graphic_novel_pages import Box

# A balloon at 100,100 measuring 200x160.
BOX = {"x": 100, "y": 100, "w": 200, "h": 160}


def _project(px: int, py: int, min_length: int = 20) -> tuple[int, int]:
    return _anchor_outside_balloon(
        (px, py), BOX["x"], BOX["y"], BOX["w"], BOX["h"], min_length
    )


def test_an_anchor_the_balloon_swallowed_is_pushed_out_the_nearest_edge() -> None:
    """The regression. Low in the balloon means the speaker is below it."""
    assert _project(200, 240) == (200, 280)  # nearest edge is the bottom, 100+160


def test_an_anchor_high_in_the_balloon_leaves_through_the_top() -> None:
    assert _project(200, 110) == (200, 80)


def test_an_anchor_near_a_side_leaves_through_that_side() -> None:
    assert _project(110, 180) == (80, 180)
    assert _project(295, 180) == (320, 180)


def test_an_anchor_already_outside_is_left_alone() -> None:
    """The common case must not move — this only rescues the swallowed one."""
    for point in ((200, 400), (50, 180), (400, 180), (200, 20)):
        assert _project(*point) == point


def test_the_projected_anchor_clears_the_balloon_by_the_minimum_length() -> None:
    x, y = _project(200, 240, min_length=35)
    assert y == BOX["y"] + BOX["h"] + 35
    assert not (BOX["y"] <= y <= BOX["y"] + BOX["h"])


def test_a_tall_balloon_draws_its_tail_outside_itself() -> None:
    """End to end through the real renderer: a balloon with enough text to grow
    over its own anchor still puts the tail point outside the box."""
    image = Image.new("RGBA", (1536, 2048), (255, 255, 255, 255))
    frame = Box(23, 31, 756, 1008)
    item = {
        "kind": "speech",
        "speaker": "Daisy Buchanan",
        "text": "Her family is one aunt about a thousand years old. "
                "Besides, Nick's going to look after her.",
        "slot_box_ratio": {"x": 0.42, "y": 0.2, "w": 0.36, "h": 0.22},
        # 0.34 was the old fixed fallback, and it lands inside this balloon.
        "anchor_x_ratio": 0.74,
        "anchor_y_ratio": 0.34,
    }

    layout = _draw_speech_balloon(image, frame, item, stack_index=0, stack_count=1)

    box, tail = layout["box"], layout["tail_point"]
    inside = (
        box["x1"] <= tail["x"] <= box["x2"] and box["y1"] <= tail["y"] <= box["y2"]
    )
    assert not inside, "the tail must not point back into the balloon's own text"


PANEL = {
    "thumbnail_layout": {
        "figures": [
            {"character": "Tom Buchanan", "mouth_point": {"x": 0.252, "y": 0.5409}},
            {"character": "Daisy Buchanan", "mouth_point": {"x": 0.74, "y": 0.5409}},
        ]
    }
}


def test_the_staged_mouth_is_found_by_full_name() -> None:
    assert _staged_mouth_ratio(PANEL, "Daisy Buchanan") == {"x": 0.74, "y": 0.5409}


def test_a_surname_less_speaker_still_matches_its_figure() -> None:
    """Pages carry both 'Daisy' and 'Daisy Buchanan' for the same character."""
    assert _staged_mouth_ratio(PANEL, "Daisy") == {"x": 0.74, "y": 0.5409}


def test_a_full_match_beats_a_first_name_match() -> None:
    panel = {
        "thumbnail_layout": {
            "figures": [
                {"character": "Daisy Fay", "mouth_point": {"x": 0.2, "y": 0.5}},
                {"character": "Daisy Buchanan", "mouth_point": {"x": 0.8, "y": 0.5}},
            ]
        }
    }

    assert _staged_mouth_ratio(panel, "Daisy Buchanan") == {"x": 0.8, "y": 0.5}


def test_an_unstaged_speaker_has_no_mouth() -> None:
    assert _staged_mouth_ratio(PANEL, "Jordan Baker") is None
    assert _staged_mouth_ratio(PANEL, "") is None
    assert _staged_mouth_ratio({}, "Tom Buchanan") is None


def test_a_figure_without_a_mouth_point_is_skipped() -> None:
    panel = {"thumbnail_layout": {"figures": [{"character": "Tom Buchanan"}]}}

    assert _staged_mouth_ratio(panel, "Tom Buchanan") is None


class TestTailLengthCap:
    """A tail points at a speaker; it does not have to reach one.

    Once caption and balloon bands moved to opposite ends of a panel, a balloon
    could sit a third of a panel from its speaker's mouth. Drawn as a triangle
    over that distance it renders as a white spike across the artwork — visible
    only on a composed page, which is how it was found.
    """

    def test_long_tail_is_shortened_but_keeps_direction(self):
        from scripts.letter_graphic_novel_frames import _cap_tail_length

        attach = (100, 800)
        far = (100, 200)  # 600px straight up
        capped = _cap_tail_length(attach, far, max_length=150)

        assert capped[0] == 100, "direction must be preserved"
        assert capped[1] == 650, "tail should stop at the cap"

    def test_diagonal_direction_is_preserved(self):
        from scripts.letter_graphic_novel_frames import _cap_tail_length

        capped = _cap_tail_length((0, 0), (300, 400), max_length=50)
        # 3-4-5 triangle: the capped point stays on the same ray.
        assert capped == (30, 40)

    def test_short_tail_is_left_alone(self):
        from scripts.letter_graphic_novel_frames import _cap_tail_length

        near = (120, 60)
        assert _cap_tail_length((100, 100), near, max_length=500) == near

    def test_zero_length_does_not_divide_by_zero(self):
        from scripts.letter_graphic_novel_frames import _cap_tail_length

        assert _cap_tail_length((100, 100), (100, 100), max_length=50) == (100, 100)


class TestSpeechTailShape:
    """Speech tails taper on curved sides instead of drawing a rigid triangle."""

    def test_both_contours_join_the_balloon_to_one_sharp_tip(self):
        curve_a, curve_b = _speech_tail_curves((80, 100), (120, 100), (165, 230))

        assert curve_a[0] == (80, 100)
        assert curve_b[0] == (120, 100)
        assert curve_a[-1] == curve_b[-1] == (165, 230)

    def test_the_sides_are_curves_not_the_edges_of_a_triangle(self):
        start = (80, 100)
        tip = (165, 230)
        curve_a, _ = _speech_tail_curves(start, (120, 100), tip)

        # A point lies on the old straight triangle edge when this cross product
        # is zero. At least one sampled point must bow away from that edge.
        dx, dy = tip[0] - start[0], tip[1] - start[1]
        assert any(
            dx * (point[1] - start[1]) - dy * (point[0] - start[0]) != 0
            for point in curve_a[1:-1]
        )

    def test_the_tail_narrows_toward_the_tip(self):
        curve_a, curve_b = _speech_tail_curves((80, 100), (120, 100), (165, 230))

        widths = []
        for fraction in (0.25, 0.50, 0.75):
            a = curve_a[round((len(curve_a) - 1) * fraction)]
            b = curve_b[round((len(curve_b) - 1) * fraction)]
            widths.append(math.dist(a, b))
        assert widths[0] > widths[1] > widths[2]


class TestAttachSide:
    """Which edge the tail leaves from must follow the dominant axis.

    The old chain tested x before y, so any speaker even slightly outside the
    balloon's horizontal span attached sideways regardless of how far above or
    below they were. On page 7 panel 1 that produced a tail 141px tall and 18px
    wide — a sliver reading as a stray dark line across the art rather than a
    wedge pointing at Daisy.
    """

    def _side(self, px, py):
        return _attach_side((px, py), BOX["x"], BOX["y"], BOX["w"], BOX["h"])

    def test_mostly_above_and_slightly_left_leaves_through_the_top(self):
        # The regression: 141 above, 18 left.
        assert self._side(BOX["x"] - 18, BOX["y"] - 141) == "top"

    def test_mostly_left_and_slightly_above_leaves_through_the_left(self):
        assert self._side(BOX["x"] - 141, BOX["y"] - 18) == "left"

    def test_directly_above_leaves_through_the_top(self):
        assert self._side(200, 20) == "top"

    def test_directly_below_leaves_through_the_bottom(self):
        assert self._side(200, 400) == "bottom"

    def test_directly_left_and_right_are_unchanged(self):
        assert self._side(20, 180) == "left"
        assert self._side(400, 180) == "right"

    def test_a_diagonal_speaker_picks_the_further_axis(self):
        # 200 beyond the right edge, 60 below: horizontal dominates.
        assert self._side(BOX["x"] + BOX["w"] + 200, BOX["y"] + BOX["h"] + 60) == "right"
