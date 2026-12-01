"""Dialogue-first chapter adaptation: scene script, coherence judge, storyboard.

Usage:
  python -m scripts.graphic_scene_script draft \
      work/gatsby/graphic_novel/chapter_001_dialogue_forward_v1 \
      --book-id gatsby --chapter work/gatsby/chapters/001.md \
      --reference-storyboard .../storyboard.json --dry-run

  python -m scripts.graphic_scene_script judge <run_dir> --chapter ... [--max-rounds 2]
  python -m scripts.graphic_scene_script storyboard <run_dir> --reference-storyboard ...

The pipeline to date authored a complete telling in narrator captions and then
decorated it with source-quoted balloons; dialogue never carried the plot, and
when it tried, it was written panel-by-panel while conversations span panels.
This chain inverts that:

- draft: adapt the chapter as *conversations first*, at scene granularity.
  Free-adaptation license — the writer may invent lines (never events) — with
  a thin first-person narrator thread for transitions and signature voice.
- judge: a naive-reader coherence judge reads ONLY the rendered text stream,
  no source, and flags scenes a reader could not follow; flagged scenes are
  repaired against the source and re-judged, bounded rounds. Same
  generate/discriminate shape that fixed balloon tails.
- storyboard: distribute the judged script onto pages and panels in the
  storyboard schema the existing free chain (letter/slots/layout/art-prompts)
  already accepts. Validation is deterministic: every scripted line lands
  exactly once, in order, on a panel whose art stages its speaker.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

from forage.artifacts import load_book, write_json
from forage.prompts import load_prompt
from scripts.graphic_tail_judge import _parsed_call

LlmFn = Callable[..., str]

LINE_KINDS = {"speech", "thought"}
CAPTION_PURPOSES = {"transition", "voice"}
GROUNDINGS = {"quote", "converted", "dramatized", "invented"}
ISSUE_TYPES = {
    "dangling_reference",
    "answer_before_question",
    "unmotivated_turn",
    "unknown_speaker",
    "repetition",
    "stall",
}
# Findings only a source-aware critic can make. The naive-reader judge above
# verifies coherence; it cannot see a signature phrase in the wrong mouth or
# a speaker knowing what they cannot yet know.
FIDELITY_CLASSES = {
    "voice_error",
    "knowledge_error",
    "event_invention",
    "contradiction",
    "narrated_exposition",
    "redundant_caption",
    "plot_omission",
}
# The fitting chain's balloon budget is 95 characters; lines past ~18 words
# will be split or lossily compressed downstream, so the writer is capped
# here where the scene can still absorb the cut.
MAX_LINE_WORDS = 22


def _digest(rendered: str) -> str:
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()[:10]


def _default_llm(work_dir: Path) -> LlmFn:
    from forage.llm import complete

    def llm(
        prompt: str, *, system: str | None, max_tokens: int, stage: str, model: str
    ) -> str:
        return complete(
            prompt=prompt,
            model=model,
            system=system,
            max_tokens=max_tokens,
            work_dir=work_dir,
            stage=stage,
        ).text

    return llm


# ---------------------------------------------------------------- scene script


def validate_scene_script(script: dict[str, Any]) -> dict[str, Any]:
    scenes = script.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("scene script missing scenes array")
    seen_ids: set[int] = set()
    for scene in scenes:
        if not isinstance(scene, dict):
            raise ValueError("scene script contains non-object scene")
        scene_id = int(scene.get("scene_id") or 0)
        if scene_id in seen_ids or scene_id <= 0:
            raise ValueError(f"scene_id {scene_id} missing, duplicate, or invalid")
        seen_ids.add(scene_id)
        present = scene.get("present")
        if not isinstance(present, list) or not present:
            raise ValueError(f"scene {scene_id} missing present characters")
        exchange = scene.get("exchange")
        if not isinstance(exchange, list):
            raise ValueError(f"scene {scene_id} missing exchange array")
        for line in exchange:
            kind = str(line.get("kind") or "speech").strip().lower()
            if kind not in LINE_KINDS:
                raise ValueError(f"scene {scene_id} line kind {kind!r} invalid")
            line["kind"] = kind
            speaker = str(line.get("speaker") or "").strip()
            if not speaker:
                raise ValueError(f"scene {scene_id} has a line with no speaker")
            if speaker not in present:
                raise ValueError(
                    f"scene {scene_id}: {speaker!r} speaks but is not present"
                )
            words = len(str(line.get("text") or "").split())
            if not words:
                raise ValueError(f"scene {scene_id} has an empty line")
            if words > MAX_LINE_WORDS:
                raise ValueError(
                    f"scene {scene_id}: line over {MAX_LINE_WORDS} words: "
                    f"{str(line.get('text'))[:60]!r}"
                )
            grounding = str(line.get("grounding") or "").strip().lower()
            if grounding not in GROUNDINGS:
                raise ValueError(
                    f"scene {scene_id} line grounding {grounding!r} invalid"
                )
        for caption in scene.get("captions", []) or []:
            purpose = str(caption.get("purpose") or "").strip().lower()
            if purpose not in CAPTION_PURPOSES:
                raise ValueError(
                    f"scene {scene_id} caption purpose {purpose!r} invalid"
                )
            if len(str(caption.get("text") or "")) > 160:
                raise ValueError(f"scene {scene_id} caption over 160 characters")
    return script


def script_stats(script: dict[str, Any]) -> dict[str, Any]:
    lines = captions = line_words = caption_words = 0
    by_grounding: dict[str, int] = {}
    for scene in script.get("scenes", []):
        for line in scene.get("exchange", []):
            lines += 1
            line_words += len(str(line.get("text", "")).split())
            g = str(line.get("grounding") or "")
            by_grounding[g] = by_grounding.get(g, 0) + 1
        for caption in scene.get("captions", []) or []:
            captions += 1
            caption_words += len(str(caption.get("text", "")).split())
    return {
        "scenes": len(script.get("scenes", [])),
        "dialogue_lines": lines,
        "dialogue_words": line_words,
        "captions": captions,
        "caption_words": caption_words,
        "dialogue_share": round(
            line_words / max(line_words + caption_words, 1), 3
        ),
        "grounding": by_grounding,
    }


def render_stream(script: dict[str, Any]) -> str:
    """The chapter exactly as a reader meets it: captions and spoken lines in
    reading order, and nothing else. This is the judge's only input."""
    parts: list[str] = []
    for scene in script.get("scenes", []):
        parts.append(f"--- scene {scene.get('scene_id')} ---")
        for caption in scene.get("captions", []) or []:
            parts.append(f"[caption] {caption.get('text', '')}")
        for line in scene.get("exchange", []):
            tag = " (thought)" if line.get("kind") == "thought" else ""
            parts.append(f"{line.get('speaker')}{tag}: {line.get('text', '')}")
    return "\n".join(parts)


def render_annotated_stream(script: dict[str, Any]) -> str:
    """The stream plus grounding labels and staging notes — the fidelity
    critic's view. Grounding tells it where to look hardest; staging notes
    let it check what the art is claimed to carry."""
    parts: list[str] = []
    for scene in script.get("scenes", []):
        parts.append(f"--- scene {scene.get('scene_id')} ---")
        for caption in scene.get("captions", []) or []:
            parts.append(
                f"[caption/{caption.get('purpose')}] {caption.get('text', '')}"
            )
        for line in scene.get("exchange", []):
            tag = " (thought)" if line.get("kind") == "thought" else ""
            parts.append(
                f"{line.get('speaker')}{tag} [{line.get('grounding')}]: "
                f"{line.get('text', '')}"
            )
        notes = str(scene.get("staging_notes") or "").strip()
        if notes:
            parts.append(f"[staging] {notes}")
    return "\n".join(parts)


def validate_fidelity_report(
    report: dict[str, Any], *, scene_ids: set[int]
) -> list[dict[str, Any]]:
    findings = report.get("findings")
    if not isinstance(findings, list):
        raise ValueError("fidelity critic missing findings array")
    cleaned: list[dict[str, Any]] = []
    for finding in findings:
        if not isinstance(finding, dict):
            raise ValueError("fidelity critic returned a non-object finding")
        if not bool(finding.get("valid")):
            continue
        cls = str(finding.get("class") or "").strip().lower()
        if cls not in FIDELITY_CLASSES:
            raise ValueError(f"fidelity critic class {cls!r} invalid")
        scene_id = int(finding.get("scene_id") or 0)
        if scene_id not in scene_ids:
            raise ValueError(f"fidelity critic finding for unknown scene {scene_id}")
        cleaned.append({
            "scene_id": scene_id,
            "class": cls,
            "passage": str(finding.get("passage") or "").strip(),
            "source_has": str(finding.get("source_has") or "").strip(),
            "gate_test_answer": str(finding.get("gate_test_answer") or "").strip(),
        })
    return cleaned


def run_draft(
    run_dir: Path,
    *,
    book_id: str,
    chapter_path: Path,
    reference_storyboard: Path | None,
    target_pages: int = 12,
    panels_per_page: int = 4,
    model: str | None = None,
    dry_run: bool = False,
    llm_fn: LlmFn | None = None,
) -> Path:
    prompt = load_prompt("graphic_scene_script")
    model = model or prompt.config.get("model", "openai:gpt-5")
    book = load_book(book_id)
    reference: dict[str, Any] = {}
    if reference_storyboard is not None:
        ref = json.loads(reference_storyboard.read_text(encoding="utf-8"))
        reference = {
            "style_bible": ref.get("style_bible"),
            "characters": ref.get("characters"),
        }
    rendered = prompt.render(
        title=book.metadata.get("title", book_id),
        author=book.metadata.get("author", ""),
        chapter_text=chapter_path.read_text(encoding="utf-8"),
        reference_json=json.dumps(reference, indent=2, ensure_ascii=False),
        target_pages=target_pages,
        panels_per_page=panels_per_page,
        max_line_words=MAX_LINE_WORDS,
    )
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "scene_script_prompt.md").write_text(rendered, encoding="utf-8")
    out_path = run_dir / "scene_script.json"
    if dry_run:
        return out_path
    llm = llm_fn or _default_llm(run_dir)
    # The cache key carries the rendered prompt's hash: a raw response must
    # never be replayed against an input it was not written for.
    script = _parsed_call(
        run_dir / f"scene_script_raw_{_digest(rendered)}.txt",
        lambda: llm(
            rendered,
            system=prompt.system,
            max_tokens=int(prompt.config.get("max_tokens", 20000)),
            stage="scene_script",
            model=model,
        ),
    )
    validate_scene_script(script)
    script["stats"] = script_stats(script)
    write_json(out_path, script)
    return out_path


# ------------------------------------------------------------------ judge loop


def validate_judge_report(
    report: dict[str, Any], *, scene_ids: set[int]
) -> dict[str, Any]:
    verdicts = report.get("scenes")
    if not isinstance(verdicts, list):
        raise ValueError("coherence judge missing scenes array")
    seen: set[int] = set()
    for verdict in verdicts:
        scene_id = int(verdict.get("scene_id") or 0)
        if scene_id not in scene_ids:
            raise ValueError(f"coherence judge verdict for unknown scene {scene_id}")
        seen.add(scene_id)
        verdict["coherent"] = bool(verdict.get("coherent"))
        issues = verdict.get("issues") or []
        for issue in issues:
            issue_type = str(issue.get("type") or "").strip().lower()
            if issue_type not in ISSUE_TYPES:
                raise ValueError(
                    f"coherence judge issue type {issue_type!r} invalid"
                )
        if not verdict["coherent"] and not issues:
            raise ValueError(
                f"scene {scene_id} judged incoherent with no issues stated"
            )
    missing = scene_ids - seen
    if missing:
        raise ValueError(f"coherence judge missing verdicts for scenes {sorted(missing)}")
    return report


def run_judge(
    run_dir: Path,
    *,
    book_id: str,
    chapter_path: Path,
    script_path: Path | None = None,
    max_rounds: int = 2,
    model: str | None = None,
    dry_run: bool = False,
    llm_fn: LlmFn | None = None,
) -> dict[str, Any]:
    """Judge the script as a naive reader; repair flagged scenes; re-judge.

    max_rounds counts corrective rounds, as in the tail judge. The judged
    script is written to scene_script.judged.json even when scenes stay
    flagged — unresolved scenes are reported, not silently shipped.
    """
    judge_prompt = load_prompt("graphic_scene_coherence_judge")
    fidelity_prompt = load_prompt("graphic_script_fidelity_critic")
    repair_prompt = load_prompt("graphic_scene_repair")
    judge_model = model or judge_prompt.config.get("model", "openai:gpt-5")
    fidelity_model = model or fidelity_prompt.config.get(
        "model", "anthropic:claude-sonnet-4-6"
    )
    repair_model = model or repair_prompt.config.get("model", "openai:gpt-5")
    book = load_book(book_id)
    chapter_text = chapter_path.read_text(encoding="utf-8")
    script_path = script_path or run_dir / "scene_script.json"
    script = json.loads(script_path.read_text(encoding="utf-8"))
    scene_ids = {int(s["scene_id"]) for s in script["scenes"]}
    llm = llm_fn or _default_llm(run_dir)
    work_dir = run_dir / "coherence"
    rounds_report: list[dict[str, Any]] = []
    flagged: dict[int, list[dict[str, Any]]] = {}

    for round_no in range(max_rounds + 1):
        round_dir = work_dir / f"round_{round_no:02d}"
        round_dir.mkdir(parents=True, exist_ok=True)
        stream = render_stream(script)
        (round_dir / "stream.txt").write_text(stream, encoding="utf-8")
        rendered = judge_prompt.render(stream=stream)
        (round_dir / "judge_prompt.md").write_text(rendered, encoding="utf-8")
        fidelity_rendered = fidelity_prompt.render(
            chapter_text=chapter_text,
            annotated_stream=render_annotated_stream(script),
        )
        (round_dir / "fidelity_prompt.md").write_text(
            fidelity_rendered, encoding="utf-8"
        )
        if dry_run:
            return {"dry_run": True, "rounds": []}
        report = validate_judge_report(
            _parsed_call(
                round_dir / f"judge_raw_{_digest(rendered)}.txt",
                lambda: llm(
                    rendered,
                    system=judge_prompt.system,
                    max_tokens=int(judge_prompt.config.get("max_tokens", 8000)),
                    stage="scene_coherence_judge",
                    model=judge_model,
                ),
            ),
            scene_ids=scene_ids,
        )
        flagged = {
            int(v["scene_id"]): list(v.get("issues") or [])
            for v in report["scenes"]
            if not v["coherent"]
        }
        # The naive judge reads without the source; the fidelity critic reads
        # with it. A scene flagged by either goes to the same repair pass.
        fidelity_findings = validate_fidelity_report(
            _parsed_call(
                round_dir / f"fidelity_raw_{_digest(fidelity_rendered)}.txt",
                lambda: llm(
                    fidelity_rendered,
                    system=fidelity_prompt.system,
                    max_tokens=int(fidelity_prompt.config.get("max_tokens", 12000)),
                    stage="scene_fidelity_critic",
                    model=fidelity_model,
                ),
            ),
            scene_ids=scene_ids,
        )
        for finding in fidelity_findings:
            flagged.setdefault(finding["scene_id"], []).append({
                "type": finding["class"],
                "detail": (
                    f"{finding['passage']!r} — source: {finding['source_has']} "
                    f"({finding['gate_test_answer']})"
                ),
            })
        rounds_report.append({
            "round": round_no,
            "flagged": sorted(flagged),
            "fidelity_findings": fidelity_findings,
            "chapter_notes": report.get("chapter_notes", ""),
        })
        if not flagged or round_no == max_rounds:
            break

        repair_rendered = repair_prompt.render(
            title=book.metadata.get("title", book_id),
            author=book.metadata.get("author", ""),
            chapter_text=chapter_text,
            script_json=json.dumps(script, indent=2, ensure_ascii=False),
            issues_json=json.dumps(
                [
                    {"scene_id": scene_id, "issues": issues}
                    for scene_id, issues in sorted(flagged.items())
                ],
                indent=2,
                ensure_ascii=False,
            ),
            max_line_words=MAX_LINE_WORDS,
        )
        (round_dir / "repair_prompt.md").write_text(repair_rendered, encoding="utf-8")
        repaired = _parsed_call(
            round_dir / f"repair_raw_{_digest(repair_rendered)}.txt",
            lambda: llm(
                repair_rendered,
                system=repair_prompt.system,
                max_tokens=int(repair_prompt.config.get("max_tokens", 16000)),
                stage="scene_repair",
                model=repair_model,
            ),
        )
        replacements = {
            int(s["scene_id"]): s for s in repaired.get("scenes", [])
        }
        unexpected = set(replacements) - set(flagged)
        if unexpected:
            raise ValueError(
                f"repair rewrote unflagged scenes {sorted(unexpected)}"
            )
        script["scenes"] = [
            replacements.get(int(s["scene_id"]), s) for s in script["scenes"]
        ]
        validate_scene_script(script)

    script["stats"] = script_stats(script)
    write_json(run_dir / "scene_script.judged.json", script)
    result = {
        "rounds": rounds_report,
        "unresolved_scenes": sorted(flagged),
        "stats": script["stats"],
    }
    write_json(work_dir / "coherence_report.json", result)
    return result


# ------------------------------------------------------------------ storyboard


def validate_storyboard_against_script(
    storyboard: dict[str, Any],
    script: dict[str, Any],
    *,
    panels_per_page: int,
) -> list[str]:
    """Deterministic checks that the distribution kept the script intact.

    Returns human-readable violations; empty list means clean. Kept as data
    rather than exceptions so the caller can decide between failing and
    reporting — and so tests can assert on specific violations.
    """
    violations: list[str] = []
    scripted = [
        (str(line.get("speaker")), str(line.get("text", "")).strip())
        for scene in script.get("scenes", [])
        for line in scene.get("exchange", [])
    ]
    placed: list[tuple[str, str]] = []
    # Panel count is a target with tolerance, not an exact quota: real pages
    # breathe (a dense dinner scene earns more panels, an establishing page
    # fewer), and the downstream chain grids any count. The letterer's
    # capacity math is what makes a 9-panel page genuinely unworkable.
    lo = max(1, panels_per_page - 1)
    hi = panels_per_page + 2
    for page in storyboard.get("pages", []):
        page_no = int(page.get("page_number") or 0)
        panels = page.get("panels", [])
        if not lo <= len(panels) <= hi:
            violations.append(
                f"page {page_no}: {len(panels)} panels, outside {lo}-{hi}"
            )
        for panel in panels:
            panel_no = int(panel.get("panel_number") or 0)
            balloons = panel.get("dialogue", []) or []
            if len(balloons) > 3:
                violations.append(
                    f"page {page_no} panel {panel_no}: {len(balloons)} balloons"
                )
            prompt_text = str(panel.get("image_prompt") or "").lower()
            for balloon in balloons:
                speaker = str(balloon.get("speaker") or "")
                placed.append((speaker, str(balloon.get("text", "")).strip()))
                surname_free = speaker.split()[0].lower() if speaker else ""
                if surname_free and surname_free not in prompt_text:
                    violations.append(
                        f"page {page_no} panel {panel_no}: speaker {speaker!r} "
                        "not named in the panel's image_prompt"
                    )
            caption = str(panel.get("caption") or "")
            if len(caption) > 160:
                violations.append(
                    f"page {page_no} panel {panel_no}: caption over 160 chars"
                )
    if placed != scripted:
        placed_set = {text for _, text in placed}
        scripted_set = {text for _, text in scripted}
        for text in scripted_set - placed_set:
            violations.append(f"scripted line dropped: {text[:60]!r}")
        for text in placed_set - scripted_set:
            violations.append(f"unscripted line added: {text[:60]!r}")
        if placed_set == scripted_set:
            violations.append("dialogue placed out of script order")
    return violations


def run_storyboard(
    run_dir: Path,
    *,
    book_id: str,
    reference_storyboard: Path,
    target_pages: int = 12,
    panels_per_page: int = 4,
    model: str | None = None,
    dry_run: bool = False,
    llm_fn: LlmFn | None = None,
) -> dict[str, Any]:
    prompt = load_prompt("graphic_scene_storyboard")
    model = model or prompt.config.get("model", "openai:gpt-5")
    book = load_book(book_id)
    script_path = run_dir / "scene_script.judged.json"
    if not script_path.exists():
        script_path = run_dir / "scene_script.json"
    script = json.loads(script_path.read_text(encoding="utf-8"))
    reference = json.loads(reference_storyboard.read_text(encoding="utf-8"))
    rendered = prompt.render(
        title=book.metadata.get("title", book_id),
        author=book.metadata.get("author", ""),
        script_json=json.dumps(
            {"scenes": script["scenes"]}, indent=2, ensure_ascii=False
        ),
        style_bible_json=json.dumps(
            reference.get("style_bible"), indent=2, ensure_ascii=False
        ),
        characters_json=json.dumps(
            reference.get("characters"), indent=2, ensure_ascii=False
        ),
        target_pages=target_pages,
        panels_per_page=panels_per_page,
    )
    (run_dir / "storyboard_prompt.md").write_text(rendered, encoding="utf-8")
    if dry_run:
        return {"dry_run": True}
    llm = llm_fn or _default_llm(run_dir)
    storyboard = _parsed_call(
        run_dir / f"storyboard_raw_{_digest(rendered)}.txt",
        lambda: llm(
            rendered,
            system=prompt.system,
            max_tokens=int(prompt.config.get("max_tokens", 30000)),
            stage="scene_storyboard",
            model=model,
        ),
    )
    storyboard.setdefault("title", book.metadata.get("title", book_id))
    storyboard.setdefault("style_bible", reference.get("style_bible"))
    storyboard.setdefault("characters", reference.get("characters"))
    violations = validate_storyboard_against_script(
        storyboard, script, panels_per_page=panels_per_page
    )
    write_json(run_dir / "storyboard.json", storyboard)
    report = {
        "storyboard": str(run_dir / "storyboard.json"),
        "violations": violations,
        "clean": not violations,
    }
    write_json(run_dir / "storyboard_report.json", report)
    return report


# ------------------------------------------------------------------------- cli


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    draft = sub.add_parser("draft")
    draft.add_argument("run_dir", type=Path)
    draft.add_argument("--book-id", required=True)
    draft.add_argument("--chapter", type=Path, required=True)
    draft.add_argument("--reference-storyboard", type=Path)
    draft.add_argument("--target-pages", type=int, default=12)
    draft.add_argument("--panels-per-page", type=int, default=4)
    draft.add_argument("--model")
    draft.add_argument("--dry-run", action="store_true")

    judge = sub.add_parser("judge")
    judge.add_argument("run_dir", type=Path)
    judge.add_argument("--book-id", required=True)
    judge.add_argument("--chapter", type=Path, required=True)
    judge.add_argument(
        "--script",
        type=Path,
        help="Input script (default scene_script.json). Pass "
        "scene_script.judged.json to continue repairing from a prior loop.",
    )
    judge.add_argument("--max-rounds", type=int, default=2)
    judge.add_argument("--model")
    judge.add_argument("--dry-run", action="store_true")

    storyboard = sub.add_parser("storyboard")
    storyboard.add_argument("run_dir", type=Path)
    storyboard.add_argument("--book-id", required=True)
    storyboard.add_argument("--reference-storyboard", type=Path, required=True)
    storyboard.add_argument("--target-pages", type=int, default=12)
    storyboard.add_argument("--panels-per-page", type=int, default=4)
    storyboard.add_argument("--model")
    storyboard.add_argument("--dry-run", action="store_true")

    args = parser.parse_args()
    if args.command == "draft":
        out = run_draft(
            args.run_dir,
            book_id=args.book_id,
            chapter_path=args.chapter,
            reference_storyboard=args.reference_storyboard,
            target_pages=args.target_pages,
            panels_per_page=args.panels_per_page,
            model=args.model,
            dry_run=args.dry_run,
        )
        print(out)
    elif args.command == "judge":
        result = run_judge(
            args.run_dir,
            book_id=args.book_id,
            chapter_path=args.chapter,
            script_path=args.script,
            max_rounds=args.max_rounds,
            model=args.model,
            dry_run=args.dry_run,
        )
        print(json.dumps(result, indent=2))
    else:
        result = run_storyboard(
            args.run_dir,
            book_id=args.book_id,
            reference_storyboard=args.reference_storyboard,
            target_pages=args.target_pages,
            panels_per_page=args.panels_per_page,
            model=args.model,
            dry_run=args.dry_run,
        )
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
