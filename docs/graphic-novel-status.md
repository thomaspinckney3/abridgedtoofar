# Graphic novel — working status

Running state across sessions: what is in flight, what is known broken, what to
pick up next. The durable reference — architecture, geometry rationale, cost
table — lives in **[graphic-novel.md](graphic-novel.md)** and should not be
duplicated here.

Keep this short. If an entry stops being true, delete it.

_Last updated: 2026-08-13_

## State of the tree

Branch `graphic-novel-balloon-placement`, on top of `3644fc8`. `main` has not
been fast-forwarded onto it.

Tests pass: 411 passed, 6 skipped (25 new in
`tests/test_graphic_tail_judge.py`).

**Latest verified output is `tail_judge/final/lettered_pages/`**, composed
from `storyboard.panel_art_v7.json` + `panel_art_v7/` +
`speaker_anchors_judged.json` (the judge loop's output; see the current
decision below). `lettered_pages_v15/` and earlier are superseded.

## Current decision: tails stay, verified by the judge loop

The 2026-08-13 decision to abandon automatic tails is superseded. The failure
was rediagnosed: asking a vision model to *emit* coordinates is the operation
it is bad at; asking it to *judge* a rendered tail or *choose among labelled
markers* is the operation it is good at. `scripts/graphic_tail_judge.py`
implements that closed loop and took the chapter from 7/12 to **10/12 tails
passing a strict judge**, with the two failures flagged as structural rather
than guessed at (details under finding 2). Verified output:
`tail_judge/final/lettered_pages/`, anchors `speaker_anchors_judged.json`.

Tail-less balloons remain the fallback for balloons the loop flags as
unresolvable, not the default.

## Open findings

### 1. Balloons land on characters' faces — cause found, fix validated

**Root cause: the image model cannot use percentage arithmetic.** The art prompt
already states every text box, body box and face box as exact percentages, plus
rules like "keep all faces and mouths inside their face boxes". The model
ignores the numbers while obeying ordinal instructions (left/right speaker
order, bodies low in frame) — so it was never a layout bug or a prompt-coverage
gap. Asking harder in the same form cannot work.

**Validated fix: phrase the same geometry ordinally.** Replace "reserve x 6%,
y 20%, w 38%, h 16%" with "leave the top third as calm, uncluttered background;
no faces, heads, hands or props may enter that band", and "face in x 20%, y 48%,
w 10%, h 10%" with "seen from roughly the waist up, head and face at mid-height".

Two runs, both scored on metrics fixed before generating (44 images, $0.22):

| group | A — numeric | B — ordinal | change |
|---|---|---|---|
| dialogue (all 6 panels, 2 reps) | 1.00 | **0.46** | −54% |
| top-caption (3 panels) | 0.84 | **0.34** | −60% |
| bottom-caption (3 panels) | 1.00 | **0.47** | −53% |

Reserved/panel edge energy; lower is emptier where the text goes. Quieter than
a mirrored control: **B 42/42, A 26/42**. In the first run every B sample beat
every A sample outright.

Visual check, reserved boxes drawn over the art:

- Dialogue: under A, **6/6 panels put a face inside a text box**, usually the
  whole face. Under B, 3/6 are completely clean and 3/6 have only the top of a
  head crossing a box.
- Caption panels (42 of 48 in the book): 6/6 clean bands under B, with
  compositions still full — the band instruction does not hollow out the art.

**Residual, and it is systematic:** where B fails, the head lands just across
the *lower* edge of the balloon band (6p3, 11p1, 11p2). The model treats the
band as approximate, so a band described exactly as large as the text needs
leaves no tolerance. Next attempt should describe a band slightly deeper than
the text actually occupies, and say heads must sit clearly below it with
visible separation. Detect-and-reflow (finding 2) remains the backstop for what
survives that.

Reproduce: `scratchpad/build_ab_prompts.py` (first run),
`scratchpad/build_broad_test.py` + `score_broad.py` (broad run).

**Applied.** `forage/graphic/staging.py` turns boxes into bands and positions;
`scripts/prepare_graphic_panel_art_prompts.py` calls it instead of formatting
percentages. Across all 48 panels the staging section went from 672 percent
signs to zero, and from 799 to 393 characters. `BAND_MARGIN` (0.08) describes
the band deeper than the text needs, which is the intended fix for the residual
above. Covered by `tests/test_graphic_staging.py`, including a property test
that no digit reaches a staging section.

**`BAND_MARGIN` was tested and does not fix the residual.** Regenerating the
three failing panels through the margin (6 images, $0.03) left 6p3 and 11p1
still putting a head across the balloon box, with 11p2 borderline. Reserved-band
emptiness barely moved (0.50 to 0.47).

**Why, and it is structural rather than a tuning problem.** The panels that pass
(7p1, 10p4, 11p3) are seated or middle-distance groups, where heads sit low
naturally. Every panel that fails (6p3, 11p1, 11p2) is a close two-shot of
standing figures — and two standing figures framed from the waist up cannot have
their heads below 44% of a tall panel. The band and the shot are asking for
incompatible things, so the model honours the shot. Widening the band deepens
the conflict instead of resolving it.

The margin is kept because it costs nothing and gives the caption panels
tolerance, but it must not be read as a fix for close two-shots.

**So the prompt fix has a ceiling.** Captions solved (42 of 48 panels), dialogue
half-solved. The remainder needed the balloon to move, not the art.

### Bands split to opposite ends — the fix that closed it

There is no metadata signal for "close standing two-shot": `shot` is `medium`
for both a failing panel (6p3) and a passing one (7p1). So the fix is
structural rather than conditional.

A caption reading first used to push balloons beneath it, reserving one block
from the top of the panel down to ~0.36. That is the depth the model will not
clear. The two bands now go to opposite ends:

| | before | after |
|---|---|---|
| caption | 0.04–0.16 | 0.04–0.16 |
| balloons | 0.20–**0.36** | **0.80**–0.96 |
| top reservation | 0.36 deep | **0.20 deep** |
| staged faces | 0.48–0.58 | **0.31–0.41** |

The last row is the point: the model was measured putting heads at 0.28–0.42,
and the layout now stages them there instead of demanding a composition that
does not exist. Reading order survives — a caption that reads first is still
above balloons that read after it.

**Validated with art (6 images, $0.03): 3 of 3 previously-failing panels now
pass**, every face clear of every box, reserved/panel energy 0.38 (against 0.50
for the deep band and 0.47 for the margin attempt).

`scripts/apply_graphic_thumbnail_layout.py`, guarded by
`tests/test_graphic_band_split.py` — including that caption-last, caption-only
and balloon-only panels are left alone, and that a split line never reads
bottom-up.

**Letterboxing appeared, and was fixed.** On 2 of 3 validation panels the model
drew flat strips top and bottom and inset the scene between them rather than
continuing the room through the bands — full-bleed art became framed insets.
Adding "the reserved bands are part of the scene, not borders: continue the
room's own wall, floor, sky or shadow through them" to `staging.py` removed it:
retested at $0.03, **3 of 3 panels came back full-bleed with every face clear**.

**Follow-on defect, fixed: spike tails.** With the bands at opposite ends, a
balloon can sit a third of a panel from its speaker's mouth, and the tail was
drawn as a triangle spanning the whole distance — a white spike across the
artwork. Only visible on a composed page; every earlier check looked at bare
panel art. `_cap_tail_length` in `scripts/letter_graphic_novel_frames.py` caps
the tail at 16% of frame height while keeping its direction, which is what
comics do for a distant speaker. Covered in `tests/test_graphic_balloon_tails.py`.

### Full-chapter review of the regenerated pages (v6)

All 12 pages, 48 panels, read at full resolution. **The original bug is gone on
47 of 48 panels** — no balloon and no caption lands on a face, including page 11,
which held two of the three original failures. What the review turned up:

**1. Page 4 panel 4 — a caption still covers a face, and the cause is a gap in
the prompt, not the model.** `describe_staging` emits the head-placement rule
("every head must sit clearly below that band") only when the panel has staged
`figures`. Figures are staged on the 6 dialogue panels; **the other 42 get the
band sentence with nothing telling them where heads go.** It holds on 41 of them
and breaks on the one where the caption is itself a description of a standing
man's face, at a low angle, in a doorway — the art draws Tom's head at y
0.09–0.20 straight into a band reserved to 0.23.

**Fixed and validated.** `describe_staging` now emits the head rule whenever a
band exists, phrased conditionally — "any head or face that appears" — since
many of the 42 are landscapes and interiors where "every head" would assert a
figure the panel does not contain. Panels with staged figures keep the stronger
"every head". 42 of 48 prompts changed; the 6 dialogue panels are untouched.
Regenerating page 4 panel 4 (1 image, $0.005) puts Tom's head at y 0.25–0.31,
clearly below the band, with the reserved strip carrying continuous sunlit wall
rather than a flat block. Covered by
`tests/test_graphic_staging.py::TestHeadPlacementReachesEveryPanel`.

**2. Page 12 panel 3 — the model painted two blank caption boxes into the art.**
Flat cream rectangles, one behind the real caption and one on the lawn. The
prompt already says "no caption boxes, no speech balloons" in its hard
constraints, so this is a compliance failure rather than a missing instruction —
the same family as the letterboxing, which the band wording fixed. 1 of 48.

**3. Reserved bands cleared by washing the art out** (page 9 panel 1, page 12
panel 4). Rather than a hard strip, the model fades the lawn or floor to a pale
wash through the band. The anti-letterbox sentence forbids strips and frames; it
does not forbid draining the scene. Softer than letterboxing and easy to miss.

**4. Tails no longer spike, but they now visibly aim at the wrong thing.** The
cap works. What it exposed is finding 2 below: the anchor is the staged
`thumbnail_layout` mouth point — the left/right template at y 0.373 — not the
art. On page 11 panel 3 the speakers stand in a doorway upper-right, and Daisy's
tail points straight up at **Nick**, who is not speaking. This was masked while
balloons sat near the top, close to their anchors; moving them to the bottom
made a wrong direction long and obvious.

**5. Long captions render in markedly smaller type** (3p4, 4p4, 10p4, 12p3) —
the fit chain shrinks to fit rather than splitting, and those boxes read as a
different, harder-to-read book from their neighbours.

Nothing here is a regression of the balloon fix; 1, 4 and 5 are pre-existing
weaknesses that the fix made visible or moved into view.

### The band approach was avoidance, not a fix — balloons now sit by the speaker

Splitting the bands to opposite ends kept balloons off faces by keeping them
away from everything: a strip along the bottom, every balloon in it, tails
reaching up across the art. Nothing covered a face because nothing was near one,
and the page stopped reading as comics — the dialogue looked like a row of
subtitles under the picture.

**`--balloon-placement near-speaker` already existed and had never once run.**
It places each balloon beside its speaker's detected head and routes it around
detected faces, but it was gated on `not using_slot`, and the layout stage gives
every balloon a slot. The good path was dead code. A slot now sets the balloon's
*size* only; the speaker sets its position.

Four things had to follow from that, all free:

- **Captions are registered before balloons are placed.** They are lettered
  last, so they were painting over balloons — page 11 panel 2 lost the first two
  lines of Tom's dialogue behind one.
- **Placement scores every candidate and takes the least obstructed**, weighting
  a face 12× a caption. First-fit fell back to its own starting guess when
  nothing was clear, choosing the worst spot rather than the best.
- **Balloons avoid each other**, which zone stacking used to guarantee for free.
- **The tail is part of the balloon's silhouette.** It was a separate polygon
  drawn over the balloon, so the balloon's own outline ran across the tail's
  base — a cone resting on a box. Base widened to ~1/8 of the balloon, seam
  painted out, and the text centred rather than flush-left.

Guarded by `tests/test_graphic_balloon_placement.py`.

### The art asks for headroom now, not a band — done

Reserving a strip for balloons made the model empty a third of the panel that
nothing then used, because balloons are lettered beside whichever speaker the art
drew. **Bands are a caption concept only.** A speech box now asks for the thing a
comic artist actually leaves: *"Give the figures headroom: leave open,
uncluttered background above and between the speakers' heads… the dialogue is
lettered into that space."*

**A second cause was squeezing the figures.** `figure_bottom` in
`apply_graphic_thumbnail_layout.py` was pulled up by any text box in the lower
half of the panel. Balloons were parked along the bottom, so every figure got
compressed into the top half — heads in the upper third, which is exactly where
the balloons now need to go. Only captions constrain the figures.

Measured effect: detected mouths moved from **y 0.28–0.42 to 0.36–0.67**, all 12
still found at 0.86–0.92 confidence, and the dead floor is gone.

**Only 6 of 48 prompts changed**, so regenerating cost **$0.03** rather than
$0.24 — the other 42 panels' prompts were byte-identical and their art was
reused. Re-running them would have returned different art, not better art.

Current output: **`lettered_pages_v14/`**, from `storyboard.layout_v6.json` →
`panel_art_jobs_v7.jsonl` → `panel_art_v7/` → `speaker_anchors_v7.json`.

### Balloons go sideways from the speaker, and still read in order

Near-speaker placement offset the balloon by `max(box_h, 0.22 × panel height)`
vertically but only `0.055 × min(w, h)` horizontally — roughly 4× more vertical
than horizontal — so balloons sat directly overhead and every tail dropped
straight down. Comics put the balloon out to the side at about head height.

- Vertical offsets are now fractions of the **balloon's own height** (0.2–1.05 ×
  `box_h`), so it straddles head height and the horizontal gap dominates.
- The scorer measured from the balloon's **bottom edge** to the mouth, which
  rewarded sitting above the speaker. Centre-to-centre now.
- `hgap` 0.055 → 0.08 so the tail is a readable stroke, not a nub.
- **"Beside" is enforced as a property, not a hope:** if the mouth falls inside
  the balloon's horizontal span the tail must leave the top or bottom edge, so
  that candidate is penalised. A balloon clamped against the panel edge lands
  in exactly that state while its *centre* still looks well offset — which is
  what a naive dx > dy check misses.

**Reading order had been coming free from the band** — balloons were stacked in
it top to bottom — and free placement threw it away: on page 11 panel 2 Tom's
reply landed above the line it answers. A balloon is now penalised for reading
before any balloon already placed (captions excluded: a caption reserved at the
bottom legitimately reads after them). That alone was not enough, because a
speaker standing higher in frame than the one they answer has **no position at
their own head height that reads second** — so candidates beside the speaker but
below every earlier balloon were added, giving the scorer a legal option.

Measured on the composed chapter: **tails sideways 12/12, vertical 0/12,
reading-order violations 0**. Guarded by `TestBalloonsSitBesideTheSpeaker` and
`TestReadingOrderSurvivesFreePlacement`.

### Rejected experiment: tails are curved contours, but still target incorrectly

The tail still did not look like comics even after its direction and attachment
were fixed. The renderer described its base as roughly an eighth of the balloon
edge, but used that number as a *half-width*: the visible base occupied 26% of a
horizontal edge or 36% of a vertical edge. A straight filled polygon over that
base read as a large white pennant.

Speech tails now use two independently sampled cubic Bezier contours that merge
with the open balloon outline and taper to one sharp point. The full base is
12–14% of the edge. The anchor, length cap, attach side, balloon placement, and
reading order are unchanged; the v14/v15 layout files differ only in their
artifact paths. Pages 6, 7, and 11 were inspected at full resolution. Covered
by `TestSpeechTailShape` and the existing end-to-end tail tests.

**This did not solve the user-visible defect.** Full-page review found that the
tails still do not point reliably to mouths. The geometry tests prove only the
shape and internal anchor calculations; they do not prove that a vision anchor
belongs to the correct visible mouth. This experiment must not be described as
a successful tail fix.

Watch for one drafting trap: the first wording asked for quiet *upper-left and
upper-right corners* while the same prompt stages the two speakers on the left
and right sides. Contradictory instructions; caught before spending.

### Where the chapter stands after v8

The chapter was regenerated ($0.44: 48 images at $0.24 plus 6 vision calls).
Across all 12 pages no balloon or caption landed on a face. At the time, the
tails were also reported as pointing at the speakers the art drew; later
full-page review disproved that claim. See the current decision above.

**Letterboxing is a residual, not a regression.** It looked like the head rule
had caused it — page 7 panel 3 came back with a flat slate block above an inset
scene. Measured with the same detector over both runs, it is **2 of 48 panels
before the change and 3 of 48 after**: noise at this sample size, and the panel
that regressed most visibly (7p1) is a dialogue panel whose prompt did not
change at all. The model is simply inconsistent run to run on this. Worth
attacking through wording, not worth reading a single run as evidence.

Item 3 (bands cleared by washing the art out) did not recur; item 5 (shrunken
type on long captions) is unchanged and now the most visible cosmetic flaw.

**Do not trust reserved-band energy on its own from here.** That metric fell
from 0.50 to 0.38 when the model was letterboxing and rose to 0.60 once the
scene continued through the bands — so on this axis the *worse* page scored
better. It measures emptiness, which conflates "no faces" with "no art at all".
It is still useful for detecting a band the model ignored outright; it cannot
tell a clean band from a blank one. Always look at the page.

**Left alone deliberately:** `scripts/graphic_novel_experiment.py` has its own
duplicate numeric prompt builder around line 788. Nothing calls it — other
scripts import only unrelated helpers from that module — so it is dead for this
purpose, but it is a second copy that would reintroduce the bug if revived.

Supporting measurements on the original art, for reference:

Measured on `chapter_001_reassembled_pagewise_opus_v1`, `storyboard.layout_v4.json`:

- Planned overlap between text boxes and staged `face_box`es across all 48
  panels: **zero**. The layout does keep balloons off the faces it staged.
- But staged faces are a near-template: three variants across 12 figures, every
  face between **y 0.476 and 0.624** of the panel, derived from a `body_box`
  that is itself one of three fixed rectangles.
- The generated art puts heads much higher. On page 6 panel 3, Tom's face lands
  at roughly **y 0.09–0.23**, Nick's at **0.38–0.51** — against a staged band
  starting at 0.476.
- Balloons are planned into **y 0.20–0.36**, which is exactly where the art
  actually puts heads. The collision is structural, not incidental.

So the staged `face_box` is a guess that the art never agreed to honour, and
every downstream avoidance decision is made against that guess.

Three directions, roughly in order of cost:

1. Feed the staged figure boxes into the art prompt hard enough that the art
   complies (cheapest, but asks the image model for spatial obedience it has not
   so far shown).
2. Detect faces in the returned art and reflow balloons around what is actually
   there. `scripts/graphic_speaker_anchor.py` already does vision detection for
   mouths — the same pass could supply real face boxes. Costs a vision call per
   panel.
3. Reserve the top band unconditionally and place figures below it, so the plan
   stops depending on where the art puts heads.

### 2a. The judge loop — how the tail problem actually closed

`scripts/graphic_tail_judge.py` + `prompts/graphic_tail_judge.md` +
`prompts/graphic_tail_marker_pick.md`, guarded by
`tests/test_graphic_tail_judge.py`. The model never emits a coordinate:

1. Compose the chapter with current anchors, crop each dialogue panel from
   the **lettered** page — the judge sees exactly what ships.
2. Judge every tail: what does the tip land on (`face`/`near_head`/`torso`/
   `hand`/`background`/`object`), whose face, does attribution read at a
   skim. Pass = intended speaker + `face`/`near_head`.
3. For each failing balloon, draw a lettered ladder of candidate markers on
   the bare panel art (climbing up from the failed anchor — detection misses
   run low) and ask the model to pick the marker on the speaker's face. The
   chosen marker's coordinates are ours, not the model's.
4. Recompose with repaired anchors, re-judge only panels that changed, up to
   `--max-rounds`. Ship each panel's **best-judged round, not its last** —
   a repair can regress a neighbour by re-laying-out the panel (round 2
   turned 11p3 into two overlapping balloons; best-round selection reverted
   it). Balloons still failing are reported unresolved, never guessed.

Run on the chapter (~22 vision calls, ≈$0.75): round 0 judged 7/12 passing,
and its verdicts **matched the human full-page review exactly, 12/12** —
including "no visible tail" on 6p3 and Tom's vest on 11p2. Marker repairs
fixed 6p3 (tail now beside Tom's cheek), 7p1 (Jordan's jawline), 10p4, and
11p2's Daisy balloon. Set-of-marks picks were correct every time they fired.

The two unresolved balloons are **structural, and the judge was right both
times**:

- **11.2.2** — Tom stands full-height, head at the top; his line answers
  Daisy's, and reading order forbids any balloon position at his head height.
  The anchor is now correct; the *layout* cannot satisfy both constraints.
- **11.3.2** — Tom is a small distant figure in a doorway; there is no room
  beside his head for a balloon, and the 16% tail cap cannot span the
  distance a real letterer would cover with a long thin tail.

Both need a composition/lettering decision (long-tail exception for distant
speakers, or reading-order-aware staging), not a better anchor.

Operational lessons: a reasoning model can burn its whole output budget
thinking and return empty text (marker prompt needed `max_tokens` 4000, and
the loop retries once, then degrades to "declined" instead of crashing); all
raw responses cache to disk, so a crashed or edited run replays without
re-spending.

### 2. Tail anchors aim at torsos, wrong people, or non-mouth points — resolved by the judge loop (see 2a); history below

The fallback anchor was the layout's staged `mouth_point`, a left/right template
at y 0.373. Tails therefore pointed wherever the template said, not where the
art drew the speaker: on page 11 panel 3 Daisy's tail pointed at **Nick**.

An attempted fix ran the anchor stage that already existed.
`scripts/graphic_speaker_anchor.py` claims to detect mouths, and
`compose_graphic_panel_page` already accepts `--anchors-json`; the chapter had
simply been lettered without it. It skips panels with no speech, so this chapter
cost 6 vision calls. All 12 anchors came back `visible` at confidence 0.83–0.90,
and every balloon in `lettered_pages_v8/layout.json` now reads
`anchor_source: detection`.

Those confidence values and metadata labels were false reassurance: visual
review still shows tails missing mouths and sometimes attributing dialogue to
the wrong visible person. The detector's semantic identification is not reliable
enough for this job. Automatic mouth targeting is therefore abandoned rather
than queued for another tuning pass.

**One rendering bug surfaced once tails used detected anchors.** `_attach_side`
chose the balloon edge by testing x before y, so a target mostly *above* a
balloon but slightly to one side attached sideways: on page 7 panel 1 the tail
was 141px tall and 18px wide, a sliver reading as a stray dark line rather than
a wedge. The edge is now chosen by whichever axis the target is furthest beyond.
This geometry fix does not make the detected target semantically trustworthy.

### 3. The placeholder-art harness cannot catch finding 1

`scripts/graphic_placeholder_art.py` renders each panel by painting that panel's
own `body_box` and `face_box` into a flat image. That is exactly the assumption
under test, so the harness is self-consistent by construction: placeholder faces
are always where the layout staged them, and a balloon that would cover a real
face never covers a placeholder one.

It remains useful for what it was built for — it is how the tail bug in finding
2 was found. But it cannot answer "does the art get covered", and reading a
clean placeholder run as evidence of that would be wrong.

## Dialogue-forward re-authoring (new thread, 2026-08-13)

The chapter is being re-authored so **dialogue carries the story** instead of
narrator captions (old ratio: 1630 caption words vs 105 dialogue words — 6%
dialogue). Root cause of the old incoherent dialogue: the storyboard stage
authored a complete telling in captions, then `graphic_dialogue_draft`
decorated it with source quotes only, panel by panel, under a no-invention
rule — dialogue never had to carry the plot and conversations were written at
the wrong granularity.

New chain in `scripts/graphic_scene_script.py` (draft → naive-reader
coherence judge with bounded repair → storyboard distribution), prompts
`graphic_scene_script/_coherence_judge/_repair/_storyboard.md`, tests in
`tests/test_graphic_scene_script.py`. User decisions: free adaptation of
*lines* (never events), full re-storyboard of ch1, thin first-person narrator
thread. Storyboard integrity is checked deterministically: every scripted
line placed exactly once, in order, speaker named in the panel's
image_prompt, balloon caps respected.

First live run (~$0.55): **dialogue share 0.911** (522 dialogue words / 51
caption words, 73 lines: 52 quote, 15 dramatized, 2 converted, 4 invented),
13 scenes, judge clean in round 0, storyboard distribution clean — 48 panels,
43 with dialogue. Run dir `chapter_001_dialogue_forward_v1/`.

**A source-aware fidelity critic now runs beside the naive judge** — modeled
on the abridgment pipeline's `critic_coherence.md` (strict finding tests,
explicit rejections, gate test) and reading the abridged chapter as SOURCE,
on Sonnet while the writer is gpt-5. Classes: voice_error, knowledge_error,
event_invention, contradiction, narrated_exposition, redundant_caption,
plot_omission. `prompts/graphic_script_fidelity_critic.md`; both judges feed
one repair pass.

First dual-judge run (~$0.60): the critic caught all three issues human
review had found (Nick saying "old sport", the housekeeper declaiming
narration, plus) **and three more that review missed** — Nick reciting
shared backstory at Tom, "This Mr. Gatsby I mentioned" contradicting that
Jordan introduced him, and Daisy's compressed quote leaving Tom's "hulking"
objection dangling. Repairs are good: the housekeeper now mutters actual
Finnish to herself per the source, the palaces line became Nick's caption,
scene 13 closes on thought balloons.

**Operational findings:** (1) the critic under-recalls per pass — each round
surfaced different real findings, so one clean pass is not clean; plan a
loop-until-dry or accept residual. (2) Judge-round and storyboard caches are
now keyed by prompt digest, so the loop can resume from a repaired script
without replaying stale responses. (3) Panel-count validation is a 3–6
tolerance around the 4/page target — the distributor legitimately gives a
dense dinner scene more panels; 9 on one page is still flagged.

Open: scene 9's "hulking" dangling reference (flagged at max-rounds, one
repair round needed) and re-distribution of the storyboard (page 8 has 9
panels).

## Next threads

Ordered by the current decision, cheapest first:

- **Decide the two flagged balloons (11.2.2, 11.3.2).** Options, free to
  cheap: render them tail-less (fallback already supported via
  `tail_style: none`); allow a long-tail exception for distant speakers
  (lift the 16% cap when the judge approves the anchor); or revise the
  panel's composition. The judge loop can re-verify any of these.
- **Fold the judge loop into the default driver** so future chapters letter
  with verification (~$0.13/dialogue panel measured). The old blind
  `graphic_speaker_anchor` pass stays as the seed for round 0.
- **Add "do not drain or fade the scene" to the anti-letterbox wording**, and
  fold blank caption boxes into it explicitly. Letterboxing sits at ~2–3 of 48
  panels and is the last art-side defect.
- **Split long captions across boxes instead of shrinking the type**, so the
  handful of dense panels read like the rest of the book.

- **Fold the slots stage into layout.** Layout runs immediately after slots in
  every driver and overwrites its slot boxes, `lettering_constraints`,
  `panel_archetype` and `speaker_region`. Only its report survives. Called out
  in `graphic-novel.md` as the obvious next simplification.
- **Stale model ids.** Several prompts still pin `model: openai:gpt-5`, no
  longer a listed model. They work today; they should move to a current id.
- **Finish the `scripts/` → `forage/graphic/` migration.** Done: `letter`,
  `layout`, `art`, `summarize`. Still direct script invocations: the LLM
  authoring stages, compose, QA, packaging.

## Re-orienting quickly

```bash
.venv/bin/python -m pytest tests/ -q          # 318 pass, <1s
git status --short                            # scope of uncommitted work
ls -lat work/gatsby/graphic_novel/            # newest run dir
```

The active run is `work/gatsby/graphic_novel/chapter_001_reassembled_pagewise_opus_v1`.
`debug_pages/` holds lettered pages with anchor markers drawn — read those, not
`generated_pages/`, which is art before lettering.

Reminder from `CLAUDE.md`: any stage that issues a live LLM or image call needs
explicit human approval first, including under `FORAGE_REPLAY=1`.
