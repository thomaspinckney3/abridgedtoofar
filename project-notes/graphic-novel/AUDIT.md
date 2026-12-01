# Comic-style balloon tails Audit

## 2026-08-11

### Verdict

- Passes functional, structural, and forward-impact review. Speech tails are
  now narrow, tapered Bezier silhouettes rather than broad straight polygons;
  their detected anchors, attachment sides, length caps, placement, and reading
  order are unchanged. The full test suite passes, the chapter was rendered
  end to end as v15, and pages 6, 7, and 11 were inspected at full resolution.

### Findings

No blocking or follow-up findings.

### Completeness

- Truthful state: release-verified
- Acceptance criteria: all addressed — curved sides, narrow base, sharp tip,
  continuous balloon silhouette, and preserved speaker targeting
- Completion matrix: speech tails proven by geometry tests and chapter render;
  thought and hidden-tail branches remain on their existing separate paths
- Implementation approach steps: all done
- Done-when conditions: all met
- Files listed in brief: N/A — the request named behavior, not files
- Architectural intent: achieved — pixel rendering stays in the deterministic
  letterer and the three-level anchor contract is preserved
- Deferred items: none
- Placeholder audit: clean — the only `pass` is the intentional hidden-tail
  branch at `scripts/letter_graphic_novel_frames.py:756`

### Structural Assessment

- Architecture: clean — tail shape remains owned by the pixel letterer and
  follows the tail contract documented at `docs/graphic-novel.md:112`
- Abstraction: clean — `_speech_tail_curves` owns shape construction and reuses
  `_cubic_curve` for both contours (`scripts/letter_graphic_novel_frames.py:98`)
- Semantic families: unified — every speech-tail attachment side uses the same
  curve builder; thought balloons retain deliberately different semantics
- Patterns: consistent — private geometry helpers, typed pixel tuples, and
  focused regression tests match the neighboring tail code
- Integrity: clean — the root cause (half-width treated as full base width) is
  corrected at `scripts/letter_graphic_novel_frames.py:768`; no anchor or
  placement heuristic was weakened
- Scope: clean — implementation, regression coverage, architecture reference,
  and current project status only

### Forward Impact

- Clean. Shape is isolated from placement and anchor selection, so later work
  can tune contour control points or expose lettering styles without disturbing
  collision scoring or reading order.
- Small fix now: none

### Verification evidence

- `tests/test_graphic_balloon_tails.py:175` covers common tip, non-linear
  contours, and progressive taper.
- `.venv/bin/python -m pytest tests/test_graphic_balloon_tails.py tests/test_graphic_balloon_placement.py -q`
  — 37 passed.
- `.venv/bin/python -m pytest tests/ -q` — 386 passed, 6 skipped.
- `diff -u work/gatsby/graphic_novel/chapter_001_reassembled_pagewise_opus_v1/lettered_pages_v14/layout.json work/gatsby/graphic_novel/chapter_001_reassembled_pagewise_opus_v1/lettered_pages_v15/layout.json`
  — only generated, lettered, and debug artifact paths changed.
- `git diff --check` — clean.
- End-to-end compositor command used `storyboard.panel_art_v7.json`,
  `panel_art_v7/`, `speaker_anchors_v7.json`, and
  `--balloon-placement near-speaker`, writing `lettered_pages_v15/`.

## 2026-08-13 — Corrective audit

### Verdict

- The 2026-08-11 verdict is withdrawn. It verified tail contour geometry and
  stable layout, but incorrectly promoted those checks to successful speaker
  targeting. Full-page human review found that tails still do not reliably
  point to mouths. Automatic mouth-targeted tails are rejected as an approach.

### Findings

1. The prior acceptance criteria omitted the actual user-visible requirement.
   - evidence:
     - `project-notes/graphic-novel/AUDIT.md` (2026-08-11 section)
     - `docs/graphic-novel-status.md` (2026-08-13 current decision)
   - Tests showed that curves taper and terminate at the supplied coordinate;
     they did not show that the coordinate was the correct speaker's mouth.

2. Vision confidence was treated as ground truth without adequate visual proof.
   - evidence:
     - `speaker_anchors_v7.json`
     - `lettered_pages_v15/`
   - An anchor marked `visible` or `detection` can still select the wrong person
     or a non-mouth point. The metadata cannot certify semantic attribution.

### Completeness

- Truthful state: implemented-but-rejected
- Acceptance criteria: failed — tails do not reliably point to mouths
- Architectural intent: the implementation follows the intended mechanism,
  but that mechanism is not reliable enough for the product requirement
- Deferred items: tail-less balloons are proposed but not implemented

### Structural Assessment

- Architecture: the tail renderer is internally coherent, but the automatic
  anchor contract is invalid as a production dependency
- Integrity: prior audit was overconfident because it substituted geometry and
  metadata checks for visual semantic correctness
- Scope: automatic mouth-targeting work should stop unless explicitly reopened

### Forward Impact

- Pivot to tail-less balloons placed near speakers, preserving collision
  avoidance and reading order. Ambiguous attribution should trigger composition
  or dialogue revision rather than another guessed anchor.
