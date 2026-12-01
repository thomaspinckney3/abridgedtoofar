"""Judge-loop verification of balloon tails on composed pages.

Usage:
  python -m scripts.graphic_tail_judge \
      work/gatsby/graphic_novel/chapter_001_reassembled_pagewise_opus_v1 \
      --storyboard-json .../storyboard.panel_art_v7.json \
      --panel-dir .../panel_art_v7 \
      --anchors-json .../speaker_anchors_v7.json \
      --dry-run

Anchor detection asks a vision model to *emit* coordinates, which it does
badly: anchors land on waists and chests at high stated confidence. This stage
never asks for a coordinate. The model is used only as a discriminator, which
it is good at, in two roles:

- judge: look at a lettered panel and say what each balloon tail actually
  points at, and whether a reader would attribute the line to its speaker.
- marker pick: when a tail fails, choose among lettered markers drawn on the
  bare panel art the one sitting on the speaker's face. The chosen marker's
  coordinates are already known to us, so no number ever comes from the model.

The loop is: compose with current anchors, crop each dialogue panel from the
lettered page (so the judge sees exactly what ships), judge every tail, replace
the anchors of failing tails via marker pick, recompose, re-judge only what
failed. Balloons that still fail after the last round are reported as
unresolved rather than given a guessed tail.
"""

from __future__ import annotations

import argparse
import copy
import json
import string
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

from forage.artifacts import write_json
from forage.json_parse import parse_llm_json
from forage.prompts import load_prompt
from scripts.compose_graphic_panel_page import (
    _page_size,
    _panel_boxes,
    _panel_image_path,
    _text_items,
    compose_run,
)
from scripts.graphic_speaker_anchor import (
    _call_vision_model,
    _fit_panel_ratio_to_page_ratio,
    _image_size,
)

# A comic tail legitimately stops short of the face; landing just beside or
# below the head still reads as that speaker. A tail on a torso or hand does
# not, even when it is the right character's torso.
PASSING_LANDINGS = {"face", "near_head"}

VisionFn = Callable[..., str]
ComposeFn = Callable[[Path, Path], dict[str, Any]]

PanelKey = tuple[int, int]
BalloonKey = tuple[int, int, int]


def _clip(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _dialogue_targets(data: dict[str, Any]) -> dict[PanelKey, list[dict[str, Any]]]:
    """Speech/thought items grouped by (page_number, panel_number)."""
    grouped: dict[PanelKey, list[dict[str, Any]]] = {}
    for page in data.get("pages", []) or []:
        if not isinstance(page, dict):
            continue
        page_no = int(page.get("page_number") or 0)
        for panel in page.get("panels", []) or []:
            if not isinstance(panel, dict):
                continue
            panel_no = int(panel.get("panel_number") or 0)
            for item in _text_items(panel):
                kind = str(item.get("kind") or "").strip().lower()
                if kind not in {"speech", "thought"}:
                    continue
                grouped.setdefault((page_no, panel_no), []).append({
                    "page_number": page_no,
                    "panel_number": panel_no,
                    "text_index": int(item.get("text_index") or 0),
                    "kind": kind,
                    "speaker": str(item.get("speaker") or "").strip(),
                    "text": str(item.get("text") or "").strip(),
                    "speaker_visual_hint": str(item.get("speaker_visual_hint") or "").strip(),
                    "speaker_region": str(
                        item.get("speaker_region") or item.get("speaker_side") or ""
                    ).strip(),
                })
    return grouped


def _panel_context(data: dict[str, Any]) -> dict[PanelKey, dict[str, str]]:
    """Scene context that lets the model bind names to drawn figures.

    The storyboard already says who is in the panel and how they are staged —
    continuity_notes records left-to-right order explicitly. Without this the
    judge has only a name, and identity binding is the weakest link.
    """
    context: dict[PanelKey, dict[str, str]] = {}
    for page in data.get("pages", []) or []:
        if not isinstance(page, dict):
            continue
        page_no = int(page.get("page_number") or 0)
        for panel in page.get("panels", []) or []:
            if not isinstance(panel, dict):
                continue
            panel_no = int(panel.get("panel_number") or 0)
            context[(page_no, panel_no)] = {
                "scene": str(panel.get("beat") or "").strip()[:400],
                "staging_notes": str(panel.get("continuity_notes") or "").strip()[:400],
            }
    return context


def _panel_box_map(data: dict[str, Any]) -> dict[PanelKey, Any]:
    boxes: dict[PanelKey, Any] = {}
    for page in data.get("pages", []) or []:
        if not isinstance(page, dict):
            continue
        page_no = int(page.get("page_number") or 0)
        width, height = _page_size(page)
        panels = [panel for panel in page.get("panels", []) if isinstance(panel, dict)]
        for panel, box in zip(panels, _panel_boxes(page, panels, width, height), strict=False):
            boxes[(page_no, int(panel.get("panel_number") or 0))] = box
    return boxes


def _panel_path_map(data: dict[str, Any], panel_dir: Path) -> dict[PanelKey, Path]:
    paths: dict[PanelKey, Path] = {}
    for page in data.get("pages", []) or []:
        if not isinstance(page, dict):
            continue
        page_no = int(page.get("page_number") or 0)
        for panel in page.get("panels", []) or []:
            if not isinstance(panel, dict):
                continue
            paths[(page_no, int(panel.get("panel_number") or 0))] = _panel_image_path(
                panel, panel_dir
            )
    return paths


def _crop_panel(lettered_path: Path, box: Any, out_path: Path, *, margin: int = 6) -> Path:
    from PIL import Image

    with Image.open(lettered_path) as page_image:
        width, height = page_image.size
        crop = page_image.crop((
            max(0, box.x1 - margin),
            max(0, box.y1 - margin),
            min(width, box.x2 + margin),
            min(height, box.y2 + margin),
        ))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        crop.convert("RGB").save(out_path)
    return out_path


def _judge_contract(
    page_no: int,
    panel_no: int,
    targets: list[dict[str, Any]],
    context: dict[str, str] | None = None,
) -> str:
    return json.dumps(
        {
            "page_number": page_no,
            "panel_number": panel_no,
            "scene": (context or {}).get("scene", ""),
            "staging_notes": (context or {}).get("staging_notes", ""),
            "balloons": [
                {
                    "text_index": target["text_index"],
                    "kind": target["kind"],
                    "text": target["text"],
                    "intended_speaker": target["speaker"],
                    "speaker_visual_hint": target["speaker_visual_hint"],
                    "speaker_region": target.get("speaker_region", ""),
                }
                for target in targets
            ],
        },
        indent=2,
        ensure_ascii=False,
    )


def _validate_judge_report(
    report: dict[str, Any],
    *,
    page_no: int,
    panel_no: int,
    targets: list[dict[str, Any]],
) -> dict[int, dict[str, Any]]:
    verdicts = report.get("verdicts")
    if not isinstance(verdicts, list):
        raise ValueError(f"tail judge page {page_no} panel {panel_no} missing verdicts array")
    expected = {target["text_index"] for target in targets}
    cleaned: dict[int, dict[str, Any]] = {}
    for verdict in verdicts:
        if not isinstance(verdict, dict):
            raise ValueError(f"tail judge page {page_no} panel {panel_no} has non-object verdict")
        text_index = int(verdict.get("text_index") or 0)
        if text_index not in expected:
            raise ValueError(
                f"tail judge page {page_no} panel {panel_no} verdict for unknown text_index {text_index}"
            )
        lands_on = str(verdict.get("lands_on") or "").strip().lower().replace("-", "_")
        if lands_on not in {"face", "near_head", "torso", "hand", "background", "object"}:
            raise ValueError(
                f"tail judge page {page_no} panel {panel_no} invalid lands_on {lands_on!r}"
            )
        cleaned[text_index] = {
            "text_index": text_index,
            "tail_visible": bool(verdict.get("tail_visible")),
            "tip_location": str(verdict.get("tip_location") or "").strip(),
            "lands_on": lands_on,
            "person_at_tip": str(verdict.get("person_at_tip") or "").strip(),
            "matches_intended_speaker": bool(verdict.get("matches_intended_speaker")),
            "attribution_reads_correctly": bool(verdict.get("attribution_reads_correctly")),
            "confidence": _clip(verdict.get("confidence") or 0.0),
            "evidence": str(verdict.get("evidence") or "").strip(),
        }
    missing = expected - set(cleaned)
    if missing:
        raise ValueError(
            f"tail judge page {page_no} panel {panel_no} missing verdicts for {sorted(missing)}"
        )
    return cleaned


def _verdict_passes(verdict: dict[str, Any]) -> bool:
    return (
        verdict["tail_visible"]
        and verdict["matches_intended_speaker"]
        and verdict["attribution_reads_correctly"]
        and verdict["lands_on"] in PASSING_LANDINGS
    )


def _source_ratio_of(anchor: dict[str, Any], *, source_size: tuple[int, int], panel_box: Any) -> dict[str, float]:
    """The anchor's position in bare-panel-art space, where markers are drawn."""
    ratio = anchor.get("source_image_point_ratio")
    if isinstance(ratio, dict) and ratio.get("x") is not None and ratio.get("y") is not None:
        return {"x": _clip(ratio["x"]), "y": _clip(ratio["y"])}
    page_ratio = anchor.get("tail_target_point_ratio") or anchor.get("mouth_point_ratio")
    if isinstance(page_ratio, dict) and page_ratio.get("x") is not None:
        return _page_ratio_to_source_ratio(
            source_size=source_size, panel_box=panel_box, ratio=page_ratio
        )
    return {"x": 0.5, "y": 0.4}


def _page_ratio_to_source_ratio(
    *,
    source_size: tuple[int, int],
    panel_box: Any,
    ratio: dict[str, Any],
) -> dict[str, float]:
    """Inverse of _fit_panel_ratio_to_page_ratio, for fit_mode=crop."""
    src_w, src_h = source_size
    scale = max(panel_box.width / max(src_w, 1), panel_box.height / max(src_h, 1))
    crop_left = (src_w * scale - panel_box.width) / 2
    crop_top = (src_h * scale - panel_box.height) / 2
    raw_x = (_clip(ratio["x"]) * panel_box.width + crop_left) / scale
    raw_y = (_clip(ratio["y"]) * panel_box.height + crop_top) / scale
    return {"x": _clip(raw_x / max(src_w, 1)), "y": _clip(raw_y / max(src_h, 1))}


def _ladder_candidates(
    source_ratio: dict[str, float],
    *,
    x_offsets: tuple[float, ...] = (-0.08, 0.0, 0.08),
    y_top: float = 0.06,
    y_step: float = 0.09,
) -> list[tuple[str, float, float]]:
    """Labelled candidate points climbing from the failed anchor toward the top.

    Detection misses run systematically low — waists and chests instead of
    faces — so the ladder extends from just above the panel top margin down to
    slightly below the failed anchor, never further down.
    """
    sx, sy = source_ratio["x"], source_ratio["y"]
    ys: list[float] = []
    y = y_top
    while y <= min(sy + 0.06, 0.95):
        ys.append(round(y, 4))
        y += y_step
    if not ys:
        ys = [sy]
    labels = iter(string.ascii_uppercase)
    candidates: list[tuple[str, float, float]] = []
    for row in ys:
        for dx in x_offsets:
            x = _clip(sx + dx)
            try:
                candidates.append((next(labels), round(x, 4), row))
            except StopIteration:
                return candidates
    return candidates


def _draw_markers(
    image_path: Path,
    candidates: list[tuple[str, float, float]],
    out_path: Path,
) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    image = Image.open(image_path).convert("RGBA")
    width, height = image.size
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    radius = max(6, width // 90)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", radius * 2)
    except Exception:
        font = ImageFont.load_default()
    for label, rx, ry in candidates:
        x = round(rx * width)
        y = round(ry * height)
        draw.ellipse(
            (x - radius, y - radius, x + radius, y + radius),
            fill=(255, 240, 0, 235),
            outline=(0, 0, 0, 255),
            width=max(2, radius // 3),
        )
        draw.text(
            (x + radius + 2, y - radius),
            label,
            fill=(255, 240, 0, 255),
            font=font,
            stroke_width=max(2, radius // 3),
            stroke_fill=(0, 0, 0, 255),
        )
    marked = Image.alpha_composite(image, overlay)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    marked.convert("RGB").save(out_path)
    return out_path


def _marker_contract(
    target: dict[str, Any],
    candidates: list[tuple[str, float, float]],
    context: dict[str, str] | None = None,
) -> str:
    return json.dumps(
        {
            "page_number": target["page_number"],
            "panel_number": target["panel_number"],
            "speaker": target["speaker"],
            "speaker_visual_hint": target["speaker_visual_hint"],
            "speaker_region": target.get("speaker_region", ""),
            "kind": target["kind"],
            "scene": (context or {}).get("scene", ""),
            "staging_notes": (context or {}).get("staging_notes", ""),
            "markers": [label for label, _, _ in candidates],
        },
        indent=2,
        ensure_ascii=False,
    )


def _validate_marker_report(
    report: dict[str, Any],
    *,
    candidates: list[tuple[str, float, float]],
) -> tuple[str, float] | None:
    marker = report.get("marker")
    if marker is None:
        return None
    label = str(marker).strip().upper()
    known = {candidate[0] for candidate in candidates}
    if label not in known:
        raise ValueError(f"marker pick chose unknown marker {label!r}")
    return label, _clip(report.get("confidence") or 0.0)


def _apply_marker_choice(
    anchor: dict[str, Any],
    *,
    label: str,
    confidence: float,
    candidates: list[tuple[str, float, float]],
    source_size: tuple[int, int],
    panel_box: Any,
) -> dict[str, Any]:
    chosen = next(c for c in candidates if c[0] == label)
    source_ratio = {"x": chosen[1], "y": chosen[2]}
    page_ratio = _fit_panel_ratio_to_page_ratio(
        source_size=source_size, panel_box=panel_box, ratio=source_ratio
    )
    updated = copy.deepcopy(anchor)
    updated["visible"] = True
    updated["confidence"] = confidence
    updated["source"] = "tail_judge_marker_pick"
    updated["source_image_point_ratio"] = source_ratio
    updated["source_image_point"] = {
        "x": round(source_ratio["x"] * source_size[0]),
        "y": round(source_ratio["y"] * source_size[1]),
    }
    for field in ("mouth_point_ratio", "tail_target_point_ratio"):
        updated[field] = dict(page_ratio)
    for field in ("mouth_point", "tail_target_point"):
        updated[field] = {
            "x": panel_box.x1 + round(panel_box.width * page_ratio["x"]),
            "y": panel_box.y1 + round(panel_box.height * page_ratio["y"]),
        }
    return updated


def _parsed_call(
    raw_path: Path,
    call: Callable[[], str],
    *,
    attempts: int = 2,
) -> dict[str, Any]:
    """Call the model with a raw-file cache and one retry on bad output.

    A reasoning model can burn its whole output budget thinking and return
    empty text; that must cost one retry, not the run. And a crashed or
    re-entered run must reuse responses already paid for: any raw file that
    parses is reused without a call.
    """
    if raw_path.exists():
        cached = raw_path.read_text(encoding="utf-8")
        if cached.strip():
            try:
                return parse_llm_json(cached)
            except ValueError:
                pass
    last_error: Exception = ValueError("model call never attempted")
    for _ in range(attempts):
        raw = call()
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(raw, encoding="utf-8")
        if not raw.strip():
            last_error = ValueError(f"empty model output for {raw_path.name}")
            continue
        try:
            return parse_llm_json(raw)
        except ValueError as error:
            last_error = error
    raise last_error


def _anchor_entry(
    anchors_data: dict[str, Any],
    key: BalloonKey,
) -> dict[str, Any] | None:
    page_no, panel_no, text_index = key
    for page in anchors_data.get("pages", []) or []:
        if int(page.get("page_number") or 0) != page_no:
            continue
        for anchor in page.get("anchors", []) or []:
            if (
                int(anchor.get("panel_number") or 0) == panel_no
                and int(anchor.get("text_index") or 0) == text_index
            ):
                return anchor
    return None


def _replace_anchor_entry(
    anchors_data: dict[str, Any],
    key: BalloonKey,
    updated: dict[str, Any],
) -> None:
    page_no, panel_no, text_index = key
    for page in anchors_data.get("pages", []) or []:
        if int(page.get("page_number") or 0) != page_no:
            continue
        anchors = page.get("anchors") or []
        for index, anchor in enumerate(anchors):
            if (
                int(anchor.get("panel_number") or 0) == panel_no
                and int(anchor.get("text_index") or 0) == text_index
            ):
                anchors[index] = updated
                return
        anchors.append(updated)
        page["anchors"] = anchors
        return
    anchors_data.setdefault("pages", []).append(
        {"page_number": page_no, "anchors": [updated]}
    )


def run_tail_judge(
    run_dir: Path,
    *,
    storyboard_path: Path,
    panel_dir: Path,
    anchors_path: Path,
    out_path: Path | None = None,
    work_dir: Path | None = None,
    model: str | None = None,
    max_output_tokens: int | None = None,
    max_rounds: int = 2,
    dry_run: bool = False,
    vision_fn: VisionFn | None = None,
    compose_fn: ComposeFn | None = None,
) -> dict[str, Any]:
    """Run the judge loop. Returns the report; writes anchors and report JSON.

    max_rounds counts corrective rounds: 0 judges once and only reports,
    1 allows one marker-pick repair pass, and so on.
    """
    out_path = out_path or run_dir / "speaker_anchors_judged.json"
    work_dir = work_dir or run_dir / "tail_judge"
    judge_prompt = load_prompt("graphic_tail_judge")
    marker_prompt = load_prompt("graphic_tail_marker_pick")
    model = model or judge_prompt.config.get("model", "openai:gpt-5")
    judge_tokens = (
        max_output_tokens
        if max_output_tokens is not None
        else int(judge_prompt.config.get("max_tokens", 3000))
    )
    marker_tokens = int(marker_prompt.config.get("max_tokens", 1500))

    data = json.loads(storyboard_path.read_text(encoding="utf-8"))
    anchors_data = json.loads(anchors_path.read_text(encoding="utf-8"))
    targets_by_panel = _dialogue_targets(data)
    panel_boxes = _panel_box_map(data)
    panel_paths = _panel_path_map(data, panel_dir)
    panel_context = _panel_context(data)

    if vision_fn is None:
        def vision_fn(rendered: str, image_path: Path, *, system: str | None, tokens: int) -> str:
            return _call_vision_model(
                rendered=rendered,
                image_path=image_path,
                model=model,
                system=system,
                max_output_tokens=tokens,
            )

    if compose_fn is None:
        def compose_fn(round_anchors_path: Path, round_dir: Path) -> dict[str, Any]:
            return compose_run(
                run_dir,
                storyboard_path=storyboard_path,
                panel_dir=panel_dir,
                generated_dir=round_dir / "generated_pages",
                lettered_dir=round_dir / "lettered_pages",
                debug_dir=round_dir / "debug_pages",
                anchors_path=round_anchors_path,
                balloon_placement="near-speaker",
            )

    pending: set[PanelKey] = set(targets_by_panel)
    verdict_log: dict[BalloonKey, dict[str, Any]] = {}
    rounds_report: list[dict[str, Any]] = []
    round_snapshots: list[dict[str, Any]] = []
    marker_errors: list[dict[str, str]] = []

    for round_no in range(max_rounds + 1):
        round_dir = work_dir / f"round_{round_no:02d}"
        prompt_dir = round_dir / "prompts"
        raw_dir = round_dir / "raw"
        prompt_dir.mkdir(parents=True, exist_ok=True)
        round_anchors_path = round_dir / "anchors.json"
        write_json(round_anchors_path, anchors_data)
        round_snapshots.append(copy.deepcopy(anchors_data))
        compose_fn(round_anchors_path, round_dir)

        round_verdicts: dict[BalloonKey, dict[str, Any]] = {}
        for key in sorted(pending):
            page_no, panel_no = key
            targets = targets_by_panel[key]
            lettered_path = round_dir / "lettered_pages" / f"page_{page_no:03d}.png"
            crop_path = _crop_panel(
                lettered_path,
                panel_boxes[key],
                round_dir / "crops" / f"page_{page_no:03d}_panel_{panel_no:03d}.png",
            )
            rendered = judge_prompt.render(
                judge_contract=_judge_contract(
                    page_no, panel_no, targets, panel_context.get(key)
                )
            )
            (prompt_dir / f"judge_p{page_no:03d}_p{panel_no:03d}.md").write_text(
                rendered, encoding="utf-8"
            )
            if dry_run:
                continue
            report_json = _parsed_call(
                raw_dir / f"judge_p{page_no:03d}_p{panel_no:03d}.txt",
                lambda: vision_fn(
                    rendered, crop_path, system=judge_prompt.system, tokens=judge_tokens
                ),
            )
            verdicts = _validate_judge_report(
                report_json, page_no=page_no, panel_no=panel_no, targets=targets
            )
            for text_index, verdict in verdicts.items():
                balloon_key = (page_no, panel_no, text_index)
                verdict["round"] = round_no
                verdict["passed"] = _verdict_passes(verdict)
                round_verdicts[balloon_key] = verdict
                verdict_log[balloon_key] = verdict

        rounds_report.append({
            "round": round_no,
            "judged_panels": sorted(pending),
            "verdicts": {
                f"{k[0]}.{k[1]}.{k[2]}": v for k, v in sorted(round_verdicts.items())
            },
        })
        if dry_run:
            break

        failing = {
            key for key, verdict in round_verdicts.items() if not verdict["passed"]
        }
        if not failing or round_no == max_rounds:
            break

        # Re-judging a panel in which nothing changed would spend a call on an
        # identical render. Only panels where at least one balloon actually
        # moved go back to the judge.
        repaired_panels: set[PanelKey] = set()
        for balloon_key in sorted(failing):
            page_no, panel_no, text_index = balloon_key
            panel_key = (page_no, panel_no)
            target = next(
                t for t in targets_by_panel[panel_key] if t["text_index"] == text_index
            )
            anchor = _anchor_entry(anchors_data, balloon_key) or {
                "panel_number": panel_no,
                "text_index": text_index,
                "kind": target["kind"],
                "speaker": target["speaker"],
                "text": target["text"],
            }
            source_size = _image_size(panel_paths[panel_key])
            box = panel_boxes[panel_key]
            candidates = _ladder_candidates(
                _source_ratio_of(anchor, source_size=source_size, panel_box=box)
            )
            marker_image = _draw_markers(
                panel_paths[panel_key],
                candidates,
                round_dir / "markers" / f"p{page_no:03d}_p{panel_no:03d}_t{text_index}.png",
            )
            rendered = marker_prompt.render(
                marker_contract=_marker_contract(
                    target, candidates, panel_context.get(panel_key)
                )
            )
            (prompt_dir / f"marker_p{page_no:03d}_p{panel_no:03d}_t{text_index}.md").write_text(
                rendered, encoding="utf-8"
            )
            try:
                choice = _validate_marker_report(
                    _parsed_call(
                        raw_dir / f"marker_p{page_no:03d}_p{panel_no:03d}_t{text_index}.txt",
                        lambda: vision_fn(
                            rendered,
                            marker_image,
                            system=marker_prompt.system,
                            tokens=marker_tokens,
                        ),
                    ),
                    candidates=candidates,
                )
            except ValueError as error:
                # A model that cannot answer must not kill a run with paid
                # verdicts already on disk. An unanswerable pick degrades to
                # a declined one: the balloon stays failing and is reported.
                marker_errors.append(
                    {"balloon": f"{page_no}.{panel_no}.{text_index}", "error": str(error)}
                )
                choice = None
            if choice is None:
                # The model says no marker sits on this speaker's face. Leave
                # the anchor alone; the balloon stays failing and is reported
                # as unresolved rather than pointed somewhere invented.
                continue
            label, confidence = choice
            _replace_anchor_entry(
                anchors_data,
                balloon_key,
                _apply_marker_choice(
                    anchor,
                    label=label,
                    confidence=confidence,
                    candidates=candidates,
                    source_size=source_size,
                    panel_box=box,
                ),
            )
            repaired_panels.add(panel_key)
        pending = repaired_panels
        if not pending:
            break

    # A repair can regress a neighbour: moving one balloon's anchor re-lays-out
    # the whole panel, and the first live run's round 2 turned a passing
    # doorway panel into two overlapping balloons. Ship each panel's
    # best-judged round, not its last attempt.
    selected_rounds: dict[str, int] = {}
    if not dry_run and rounds_report:
        verdict_log = {}
        for panel_key, targets in sorted(targets_by_panel.items()):
            page_no, panel_no = panel_key
            prefix = f"{page_no}.{panel_no}."
            best: tuple[int, int] | None = None
            for entry in rounds_report:
                verdicts = [
                    v for k, v in entry["verdicts"].items() if k.startswith(prefix)
                ]
                if not verdicts:
                    continue
                passes = sum(1 for v in verdicts if v["passed"])
                # Ties go to the later round, whose anchors sit higher up the
                # ladder even when the judge's category did not improve.
                if best is None or (passes, entry["round"]) >= best:
                    best = (passes, entry["round"])
            if best is None:
                continue
            round_no = best[1]
            selected_rounds[f"{page_no}.{panel_no}"] = round_no
            snapshot = round_snapshots[round_no]
            for target in targets:
                balloon_key = (page_no, panel_no, target["text_index"])
                chosen = _anchor_entry(snapshot, balloon_key)
                if chosen is not None:
                    _replace_anchor_entry(
                        anchors_data, balloon_key, copy.deepcopy(chosen)
                    )
                verdict = rounds_report[round_no]["verdicts"].get(
                    f"{page_no}.{panel_no}.{target['text_index']}"
                )
                if verdict is not None:
                    verdict_log[balloon_key] = verdict

    unresolved = sorted(
        f"{k[0]}.{k[1]}.{k[2]}" for k, v in verdict_log.items() if not v["passed"]
    )
    for key, verdict in verdict_log.items():
        anchor = _anchor_entry(anchors_data, key)
        if anchor is not None:
            anchor["tail_judge"] = {
                "passed": verdict["passed"],
                "round": verdict["round"],
                "lands_on": verdict["lands_on"],
                "person_at_tip": verdict["person_at_tip"],
            }
    report = {
        "run_dir": str(run_dir),
        "storyboard": str(storyboard_path),
        "anchors_in": str(anchors_path),
        "anchors_out": str(out_path),
        "model": model,
        "max_rounds": max_rounds,
        "dry_run": dry_run,
        "rounds": rounds_report,
        "selected_rounds": selected_rounds,
        "marker_errors": marker_errors,
        "unresolved": unresolved,
        "passed": sorted(
            f"{k[0]}.{k[1]}.{k[2]}" for k, v in verdict_log.items() if v["passed"]
        ),
    }
    if not dry_run:
        write_json(out_path, anchors_data)
        # The shipped anchors mix rounds, so no round directory shows what
        # they compose to. Render it once for review.
        compose_fn(out_path, work_dir / "final")
    write_json(work_dir / "tail_judge_report.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--storyboard-json", type=Path, required=True)
    parser.add_argument("--panel-dir", type=Path, required=True)
    parser.add_argument("--anchors-json", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--work-dir", type=Path)
    parser.add_argument("--model")
    parser.add_argument("--max-output-tokens", type=int)
    parser.add_argument("--max-rounds", type=int, default=2)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    report = run_tail_judge(
        args.run_dir,
        storyboard_path=args.storyboard_json,
        panel_dir=args.panel_dir,
        anchors_path=args.anchors_json,
        out_path=args.out,
        work_dir=args.work_dir,
        model=args.model,
        max_output_tokens=args.max_output_tokens,
        max_rounds=args.max_rounds,
        dry_run=args.dry_run,
    )
    print(json.dumps({"unresolved": report["unresolved"], "passed": report["passed"]}, indent=2))


if __name__ == "__main__":
    main()
