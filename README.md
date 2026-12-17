# Forage

A faithful book abridgment pipeline. Takes a full-length book as input and produces a shorter, readable version that preserves the author's voice, distinctive phrasing, and interpretive weight — not just plot.

The canonical design target lives in [`spec/ABRIDGMENT_SPEC.md`](spec/ABRIDGMENT_SPEC.md). The pipeline is a concrete implementation of that spec.

## What makes this different from "summarize it"

Most summarizers strip out everything except plot events. A faithful abridgment preserves:

- **Voice** — the narrator's register, rhetorical habits, ironic asides.
- **Signatures** — culturally famous passages, prosodically distinctive sentences, the interpretively load-bearing bits.
- **Stance** — first-person/third-person, reliable/unreliable, ironic distance.

A reader who loves the original should feel the abridgment is the same book, shorter — not a different book that happens to share the plot.

## Pipeline stages

```
split → classify → plan → summarize → cuts ──┐
                                              │
                      (cuts.json feeds into  ▼ drafter)

                   draft → coherence → coherence-fix → assemble → book-critique   ◄── default pipeline
                     │
                     ├──► proofread (post-hoc) ──► serve ──► review-apply  ◄── opt-in, recommended
                     ├──► audiobook (ElevenLabs TTS)                 ◄── opt-in, paid
                     └──► dramatize (one chapter → radio-play script) ◄── opt-in, paid

                   critique + iterate (draft → regen loop)    ◄── opt-in
                   coherence (adjacent-pair structural check) ◄── opt-in
                   validate (motif/style mechanical checks)   ◄── opt-in
```

Default pipeline is **draft + fresh coherence + coherence-fix + book-critique**: the Opus drafter with extended thinking handles referent-chain integrity during generation, the coherence-fix stage applies constrained adjacent-pair repairs from a current coherence report after drafting, and the book critic verifies synopsis preservation at the end. The iterate loop (signature critic + regen) and standalone post-hoc coherence critic are opt-in — empirically they whack-a-mole on voice-dense prose and have low recall on the worst compression-induced breaks (cross-chapter antecedent loss). The proofread tool + human review is the recommended quality surface.

Every stage has a CLI subcommand. All stages operate on files under `work/<book_id>/`, so they're inspectable and rerunnable.

### 1. `split` — deterministic chapter split

Zero-LLM. Reads the source and emits `chapters.json` + one `chapters/NNN.md` file per chapter. Two backends:

- **Regex splitter** (`forage/chapter_split.py`) — for plain-text Project Gutenberg sources. Finds CHAPTER/ROMAN/digit headings, strips TOC duplicates, filters <30-word fragments. Pluggable `toc_algorithm` config: default `keep_last` (dedupes repeated heading text, works for most books), alternative `block_run` (drops dense runs of heading matches — needed for multi-part books like Don Quixote whose Part I and Part II both carry "CHAPTER I." bodies). Per-book overrides go in `books/<id>/split_config.json`.
- **EPUB reader** (`forage/epub_reader.py`) — for structured EPUBs. Uses the spine and heading-aware section splitting to identify chapters. Good for clean EPUBs (self-pub + some Gutenberg variants).

Both emit the same `chapters.json` shape, so downstream stages don't care which ran.

### 2. `classify` — LLM chapter classifier

One Sonnet 5.5 call per book. Decides whether each splitter candidate is:

- `diegetic` — real narrative chapter, keep
- `extradiegetic` — editor's preface, translator's note, copyright page, illustrations list: cut
- `toc_fragment` — a leaked TOC entry (usually <100 words): cut
- `cut_for_review` — unclear, human review (rare)

Writes `work/<book>/chapter_classifications.json`. The lean planner reads this file to override the kind-based heuristic.

Auto-invoked by `plan` on first run; cached thereafter. Replaces the brittle word-count + filename heuristics we had before.

### 3. `plan` — deterministic lean plan

Zero-LLM itself; auto-invokes `classify` if `chapter_classifications.json` is missing. Builds `plan.json`:

- Book-level target from `forage/compression.py` — a log-scaled reading-time formula: 1 hour at 24k source words, 5 hours at 600k, 200 wpm.
- Per-chapter targets apportioned by chapter source share of total **diegetic** words. Rounded up to nearest 100.
- **Merge groups**: adjacent short chapters (per-chapter target < 1500w) get bundled into super-segments up to 2000w combined target. On books with many short chapters (Moby Dick, Bleak House) this lets GPT-5 find real compression instead of hitting its natural 1.2× floor on short inputs.
- Extradiegetic and toc_fragment entries marked `target_word_count=0`, cut at draft time.

### 4. `summarize` — ~30-sentence prose book synopsis

One (or a few) LLM calls per book. Produces a flowing-prose plot synopsis (~30 sentences, paragraph-structured) used as ground truth by the book-level critic and the cuts prepass. Earlier versions produced 15 sentence-per-line bullets; the prose format gives the downstream stages a more complete, naturalistic shape to hold to.

GPT-6 Astra generates the synopsis. Books within the existing 260k-token chunk budget use a single call to write `work/<book>/book_synopsis.md`. This budget was established with GPT-5 and remains conservative despite the newer model's larger context window.

For longer books, the summarizer does chunked chaining: split diegetic source at chapter boundaries into N roughly-equal chunks, produce a partial synopsis per chunk, merge into one ~30-sentence prose whole-book synopsis. N=2 for Moby Dick / Little Women / Education / Bleak House; N=3 for Don Quixote.

Runs once per book; cached. Independent of the drafting stage — can be generated before any chapter drafts exist.

### 5. `cuts` — removable-material inventory

One GPT-6 Astra call per book, or per source chunk for longer books. Using the ~30-sentence prose synopsis as the authoritative shape of the book, the prepass identifies three categories of material a careful abridger could remove without materially changing the reader's sense of plot, themes, or principal-character arcs:

- **minor_characters** — named figures whose removal wouldn't affect major arcs (party guests, one-scene hosts, background functionaries)
- **subplots** — self-contained or thematically parallel side narratives not structurally necessary
- **digressions** — essayistic, taxonomic, technical, or descriptive passages that don't advance plot

Each entry requires a one-sentence `reason_removable`. The prompt has an explicit "bias toward preservation" rule — a short, confident inventory is more useful than an inflated list.

Writes `work/<book>/cuts.json`. Consumed by:
- the drafter prompt (explicit "prefer cutting these" block)
- the signature critic prompt (authorized removals — don't flag their absence as voice_erasure)
- the coherence critic prompt (residual seams from authorized cuts are expected, not findings)
- the regen prompt in iterate (cuts override critic findings when they collide — the drafter may still restore *severable* non-cut voice tics that lived inside a cut scene)
- `forage prepare-skips` (see below)

The `skippable_chapters` field nominates chapters whose entire content can be elided. Each entry can carry a `kernel` (1-3 sentence paraphrase of any load-bearing material that must survive), a `relocate_to` segment id, and a `position` (`start`|`end`). `forage prepare-skips <book>` reads these fields, inserts the kernels into the target chapter sources (backing originals up as `<id>.md.orig`), and sets `target_word_count=0` on the skipped chapters. The drafter then reads the augmented sources and skips the zeroed chapters naturally — no drafter changes needed. `forage revert-skips <book>` reverses the operation.

Gatsby example output: 16 minor characters (Owl Eyes, Klipspringer, Catherine, etc.), 9 subplots (Pammy's cameo, Jordan's golf-cheat flashback, Michaelis's overnight vigil), 7 digressions (the Ch 4 guest-list "timetable," Wolfshiem's Metropole reminiscence, Nick's Midwestern homecoming reverie).

### 6. `draft` — Opus drafter (spec-as-prompt)

Default model: `anthropic:claude-opus-5-5` (routable via `FORAGE_DRAFT_MODEL`). The drafter preserves its `max` adaptive-thinking effort and 128k output-token budget on Opus. Opus 5.5 always uses adaptive thinking; its output budget includes both thinking and prose.

The drafter prompt (`prompts/draft_lean.md`) is the abridgment spec + chapter source + (if present) the cuts inventory. The model reads the spec and writes the chapter; no per-chapter signature enumeration, no tier scaffolding. Output goes to `work/<book>/segments/<NNN>.md`.

The system prompt instructs the drafter to preserve standard fiction paragraph conventions — each new speaker's dialogue turn goes in its own paragraph. (A post-hoc `forage.dialogue_split` tool also fixes older drafts that concatenated dialogue under compression pressure.)

**Merge-group initial drafting**: when `draft` is called for a segment that belongs to a merged group, it renders a multi-source prompt covering all group members, calls the LLM once, and splits the output (`## Chapter N` delimited) back into per-member `.md` files. Non-first members of a group are read from disk; no redundant LLM calls.

Token-limited responses from either provider are incomplete, including every member of a merged response. Empty or failed responses are not drafts. Assembly excludes these chapters and reports missing work. Group reuse requires recorded successful checks; rerunning the first member retries an incomplete group once, and later members retain that attempt's status.

**Fallback**: Anthropic drafting exceptions retry on GPT-6 Astra; OpenAI exceptions or `stop_reason=content_filter` retry on Sonnet 5.5. `FORAGE_DRAFT_FALLBACK_MODEL` overrides that choice. The [llm] log line shows the provider switch.

GPT-6 Astra is also available for drafting via `FORAGE_DRAFT_MODEL=openai:gpt-6-astra`. Earlier Gatsby tests compared Opus with GPT-5 and found more compression-induced dangling references in GPT-5 drafts; those results are historical and do not establish GPT-6 Astra's quality or cost.

### Optional Anthropic batch mode

Streaming remains the default. Add `--batch` to use Anthropic's
[Message Batches API](https://platform.claude.com/docs/en/build-with-claude/batch-processing),
which charges 50% of standard token prices. Results are asynchronous: most batches
finish within an hour, but processing can take up to 24 hours. Commands wait for
results before continuing dependent steps. `--batch` alone does not execute a
preview or authorize generation; existing `--execute`/`--apply` behavior remains.

```bash
# Free production preview; add --execute when ready to generate:
forage run secret_adversary --batch --workspace work/_full_runs/2026-10-20-opus55
# One dramatic script (preview unless --execute is also supplied):
forage dramatize secret_adversary 006 --batch --workspace work/_full_runs/2026-10-20-opus55
# Global option works with other commands:
forage --batch draft secret_adversary
# Or choose the mode in the environment:
export FORAGE_ANTHROPIC_BATCH=1
```

`--no-batch` explicitly overrides the environment. OpenAI, image and audio
requests keep their existing transports. Shared prompt caching and exact-response
replay still apply; a replay hit submits no batch. Changing this transport option
alone does not change semantic stage settings or invalidate reusable outputs.
Production saves the option for later feedback-sync runs.


For a full-book run, the existing independent workers can share batch submissions:

```bash
python -m forage.full_run run --output work/_full_runs/my-run \
  --batch --workers 4 --max-usd 200 --max-calls 600
```

Requests that become ready together are collected briefly, up to the active
worker count. The next request in a dependent chain is submitted only after its
input exists. Sequential commands submit individual requests through the Batch
API and also receive its discount; they do not make chapter stages parallel.
The full-run journal halves its standard token cost estimates and reservations
in batch mode. Resuming an existing job does not consume a new local attempt;
an explicit retry retains the failed attempt and reserves a new one. Estimates
remain conservative when prior billing is uncertain.

Batch job state is saved under `work/<book>/.batches/`; the full-book runner uses
`<run>/calls/.batches/`. Keep these directories with the workspace. They contain
private requests/results and are excluded from publication snapshots. Submission
IDs and complete results survive interruption. Rerun the same command with batch
mode enabled to resume; successful requests are reused even without
`FORAGE_REPLAY=1`. A batch error never silently falls back to streaming or another
model. `FORAGE_BATCH_POLL_SECONDS` defaults to 30; `FORAGE_BATCH_WAIT_SECONDS`
defaults to 90000 (25 hours). Both must be positive finite numbers. A local wait
limit or Ctrl-C leaves the remote job running for later retrieval.

New full-run journals share a chapter-evidence prefix across initial drafting,
revision, fidelity review and repair. The prefix contains book metadata, the
preservation plan and the numbered central source. Current drafts, neighboring
documents, measurements, findings and repair history remain in the request tail.
The four stages use a common system instruction and retain their individual
editorial instructions in that tail, so the prefix can match across stages.
This uses the existing provider cache in either streaming or batch mode.

The journal freezes this request layout in `calls/request_layout.json`, and the
full-run manifest reports `chapter_cache`. Existing journals with recorded calls
keep their legacy layout: resuming them preserves exact-response reuse and pending
batch request identities. A fresh journal enables the shared layout; it does not
reuse responses from a differently formatted request. Standalone fixed-target
chapter generation also uses the shared prefix.

Preservation planning completes its first required request before dispatching
the remaining units in parallel, allowing the common original-book prefix to
warm. It makes no additional warm-up call. A local saved-response hit does not
warm the provider cache, so a resumed run can still start cold.

The default prompt-cache lifetime is five minutes. Set
`FORAGE_ANTHROPIC_CACHE_TTL=1h` (or `--cache-ttl 1h` on the full-book runner) to
request one hour; `--cache-ttl 5m` explicitly selects the default. The timer runs
from a cache-writing/reading request's start, and generation consumes part of
that window. Batch submission and polling do not refresh it. Cache reuse is
best-effort across asynchronous requests. A longer TTL only helps when requests
would miss the shorter window but still reuse the prefix within the longer one.
It has a higher write price; no hits means extra cost. Batch pricing discounts
still apply independently. See Anthropic's
[prompt-cache guide](https://platform.claude.com/docs/en/build-with-claude/prompt-caching).
The full-run ledger uses the returned five-minute/one-hour write breakdown for
costs, or the requested TTL when that breakdown is unavailable. Spending
reservations cover the selected write price. Resume a run with its original TTL;
changing it on a reserved request is rejected to prevent an unintended new batch.
Set `FORAGE_ANTHROPIC_CACHE_TTL=off` to disable provider prompt caching, or use
`--batch --cache-ttl off` for a full run with batch pricing and provider prompt
caching disabled. Request content and exact-response reuse are preserved.

Read local state without credentials or network access:

```bash
forage batch-status --state-dir work/secret_adversary/.batches
```

A lost POST response can leave a saved submission intent without its provider ID.
The application refuses to submit it again automatically because it might have
already been accepted. Check Anthropic for that job, then explicitly attach its
provider ID using the local job ID printed by `batch-status`:

```bash
forage batch-attach LOCAL_JOB_ID msgbatch_PROVIDER_ID --state-dir work/secret_adversary/.batches
```

Result IDs are checked against the exact saved requests before use. If submission
was explicitly rejected, or individual results were errored, canceled or expired,
allow only those failures to be tried again with:

```bash
forage batch-retry LOCAL_JOB_ID --state-dir work/secret_adversary/.batches
```

This command submits nothing; the next explicit generation run makes a new
attempt. Successful results and old failure records are retained. Pending or
ambiguous jobs cannot be retried through this command. Anthropic retains batch
results for 29 days, so retrieve them before that window closes.

### `draft-two-pass` — measured revision at a fixed target

For a complete text run using this workflow, including source-aware editorial
review, local repairs, final review, alignment and an immutable review snapshot:

```bash
python -m forage.full_run prepare --output work/_full_runs/my-run \
  --books education secret_adversary
python -m forage.full_run run --output work/_full_runs/my-run \
  --workers 4 --max-usd 200 --max-calls 600
```

This Opus 5.5 runner retains the existing chapter targets and omission decisions.
It uses pristine source chapters, plans in small batches with whole-book context,
and saves everything in a separate workspace. `prepare` is free; `run` makes
paid calls. Exact saved responses are reused when the same run resumes.
Unknown billing after a lost response remains reserved and requires explicit
recovery; it is never silently retried. The cost bound uses Opus 5.5
rates (halved with `--batch`) and must be reviewed if pricing changes.
After adding credits following a provider credit-balance rejection, resume with
`--retry-credit-errors`. This preserves the failed attempts and their billing
reserves while reusing every completed response. In batch mode, also release
known failed requests with `batch-retry` before resuming; the credit flag clears
the journal's account-wide stop.

Each editorial pass reads a frozen set of chapter drafts, including actual
adjacent and dependency chapters. Repairs independently adjudicate critic
findings and carry earlier confirmed, rejected and uncertain decisions forward.
Confirmed repairs acquire guards for the wording actually added or removed;
unchanged locator text is not frozen. Later source-backed replies can be inserted
and accidental duplicates removed while retaining the repair. Ambiguous/common
fragments and punctuation changes rely on the independent semantic review.
Reviewers assess every repair's narrative function, including speaker attribution.
Genuine conflicts require an explicit `guard_updates` supersession tied to a
confirmed finding, a local patch and exact current source/revision evidence.
The old requirement stays in history, and a separate critic must approve its
replacement; an optional word-count cut cannot silently undo a confirmed fix.

After the two initial repair passes and final chapter review, the whole-book
critic assesses the frozen edition before up to two additional repair rounds.
Material whole-book findings (missing/distorted events and broken or uncertain
planned omissions) identify retained chapters through exact current quotations.
They enter the same independently adjudicated repair queue as chapter findings
and regressed repairs. Omitted source evidence accompanies the proposal, so a
necessary causal bridge can be restored without changing the inclusion plan.
Located downstream evidence accompanies the proposed repair even when it comes
from a distant chapter. Repairers can request missing chapter context or propose
a safer location; their objections feed the next whole-book assessment.
Explicitly linked duplicate book/chapter claims share one candidate while keeping
both claims and all evidence for independent adjudication.
Confirmation requires original-source and current-target evidence; a synopsis
claim alone cannot authorize an edit. An issue without a safe local target stays
explicitly blocked for a plan/editorial decision. A
finding that causes reader confusion or changes meaning is blocking even if
the critic reports a lower priority; uncertain material impact requires
adjudication. `should_improve` findings about setup, references, dialogue, facts,
viewpoint or argument structure also reach adjudication even when labeled as
literary losses. Coherent literary tradeoffs and voice-only improvements remain
nonblocking unless they address an unresolved earlier repair or guard conflict. Older reports
without impact classifications are reassessed once, accounting for every prior
finding with current evidence. These assessments use the existing call/spending
caps; they do not increase the repair-round limit. Each
round accounts for every previous finding and every rejected or uncertain repair
decision with current evidence. Duplicates can map to one current finding;
dismissals retain their reasons and evidence, and reopening a rejection requires
an explicit explanation. These dispositions carry into later reviews. Each
round re-reviews adjudicated chapters and any chapters whose reviews read changed
prose, including reverse dependencies. Other chapter reviews are reused.
`--max-review-rounds 0` disables these extra rounds; values through `10` are
allowed. A round without prose edits still reconciles adjudications and location
objections. An identical repair attempt, invalid repairs, the round limit or the spending limit
stop further attempts and leave the reason visible in `fidelity_closure.json`.
The whole-book critic runs again after each round, including the final allowed
round. Earlier blockers can clear only with current retained evidence and a
resolution reason. `resolved` requires both chapter and whole-book clearance.
Both kinds of repair share the same round and spending limits; zero rounds
still assesses and reports whole-book blockers. The final whole-book report is
bound to the exact drafts, source, synopsis, plan and prompt, and is reused when
packaging that edition. No additional final critique is needed for identical
inputs. Continuation includes the saved edition's outstanding whole-book feedback.

`full_run_result.json` separates `execution_status` from `quality_status`.
Unresolved must-fix findings, regressed or uncertain repairs, missing protected
text, word-target misses or a book-critic hold produce `status: needs_review`
and CLI exit code `2`. Successful execution can still create an immutable
review snapshot with those concerns. `ready_for_editorial_review` means the
automated checks passed; human review, publication and release remain separate.

A normal resume verifies and returns an existing completed edition without
generation. To explicitly continue its bounded review loop without repeating
planning or drafting:

```bash
python -m forage.full_run run --output work/_full_runs/my-run \
  --continue-review --max-review-rounds 2 --max-usd 200 --max-calls 600
```

This verifies the saved edition and its inputs before making paid requests.
Local edits must be reconciled first; editions already in the reviewer-feedback
workflow continue through that workflow. Interrupted continuations reuse saved
responses when resumed with the same flag and round limit. Spending limits
cover the entire run journal, including the original generation.

Add `--refresh-reviews` to reassess every retained chapter against the saved
edition before selecting repairs. This uses the current critic prompt, previous
findings and repair history, then enters the same whole-book assessment and
bounded repair loop. It requires `--continue-review` and does not repeat planning
or drafting. A refresh uses the existing spending/call caps; resume an interrupted
run with the same refresh setting and round limit.

```bash
forage draft-two-pass education --segment 007 --segment 027 \
  --output-dir work/education/two-pass-run-001
```

Uses the existing `plan.json` targets without a separate length allowance.
One whole-book call generates source-grounded preservation plans for the selected
chapters. Code validates exact passages and cross-chapter evidence, then assigns
section budgets that sum to each target.

Each chapter has two generation passes:

1. Draft from its original source and validated plan.
2. Count the prose and each paragraph mechanically, then pass those measurements
   and the required net change to the model. It evaluates possible cuts and
   returns a complete revision with a brief cut rationale and dependency check.

The revision is counted again. Both texts, the exact requests, source, plan,
review notes, paragraph references and measured word edits remain in the output
directory. Reviewer comments are excluded from word counts. Any remaining target
difference, missing protected text or reported infeasibility is marked
`needs_review`; meeting the mechanical checks does not establish editorial quality.
There is no automatic third pass.

The command saves review artifacts in a new directory and does not replace
accepted segments or publish a book. It uses one planning call plus two chapter
calls, with medium effort and a 32,000-token output limit by default.
Use repeated `--segment` options to select chapters, or omit them to select all
positive-target narrative chapters. `--model` selects the provider/model.
Planning currently supplies the full book in one request; the book and selected
chapters must fit the model context, and relocated chapter sources must first be
reconciled with the original source.

### 7. `critique` — adversarial signature critic

Prompt default: `anthropic:claude-opus-5-5`. The recommended `.env.example` sets `FORAGE_CRITIC_MODEL=anthropic:claude-sonnet-5-5`, which routes both signature and book critics to Sonnet 5.5.

Prompt: `prompts/critic_signature.md`. Hunts for voice-establishing prose, culturally famous passages, and interpretively load-bearing moments that are **absent, paraphrased, or flattened** in the draft. Emits a JSON findings list with severity (high/medium/low) and per-finding fields: `source_passage`, `draft_treatment`, `why_it_matters`, `suggested_fix`.

If `cuts.json` exists the prompt includes the authorized-removals block — the critic is instructed not to flag absences of material on that list as voice_erasure. Non-cut material off the list is still fair game.

### 8. `iterate` — draft → critique → regenerate loop

Runs the critic on a draft, computes a verdict from the findings (any high OR ≥3 mediums → regenerate), and hands the **high+medium findings only** to the drafter's regen prompt (low dropped). The regen block asks for a roughly budget-neutral revision: for every restored passage, tighten lower-priority material (connective sentences, repeated elaboration, scene-setting without argument load, tertiary-character screen-time) of equivalent length — don't just add.

The regen prompt also includes the cuts-override clause: if a critic finding asks the drafter to restore material that lives inside an authorized-cut scene, the drafter skips it. The critic *may* still surface useful complaints about severable material *adjacent* to a cut (a pivot sentence, a signature phrase not tied to the cut scene) — the drafter uses judgment.

Per-iteration snapshots preserved: `NNN.iter0.md`, `NNN.iter1.md`, …, `NNN.critic_signature.json`, `NNN.iter1.critic.json`, …

Default `--max-retries` is **1** (so the loop runs at most: critic → maybe redraft, no verification critic after the final redraft — that final critic was always discarded).

### 9. `assemble` — assembly with budget report

Zero-LLM. Concatenates drafted segments into `work/<book>/abridgment.md`, exports the final assembled book as UTF-8 plain text at `work/<book>/abridgment.txt`, publishes both `abridgment.md` and `abridgment.txt` under `books/<book>/`, and writes `work/<book>/assembly_report.json` with budget stats: book target, ceiling, total drafted, overage (words and %), over_target/over_ceiling flags, and segments drafted/cut/missing.

Always emits work artifacts and published copies when any drafted content exists. Budget adherence is reported, not gated — downstream stages (`book-critique`, `validate`) decide whether the produced abridgment is acceptable.

### 10. `coherence` — structural damage critic

One Sonnet call per adjacent chapter pair (~$0.02 each). Walks the drafted diegetic chapters pairwise and flags places where compression *structurally damaged* meaning — not places where the draft is merely less richly phrased than source.

Strict gate — only flags:
- Non-parseable sentences
- Dangling pronouns/demonstratives with no antecedent
- Broken logical pivots (cut side of a `but`/`yet`/`because`)
- Missing definitional glosses (the "observable in all sperm whales dying" case)
- Unattributed dialogue (reply without trigger question, speaker elided)
- Mid-scene jumps (chapter opens with "the waif-pole" etc. that prior draft didn't establish)

If `cuts.json` exists the prompt includes the authorized-removals block — residual seams left by authorized cuts (a dangling reference to a character who was cut, a stranded spatial reference to a removed scene) are expected and NOT findings. Only continuity breaks in material that should have survived get flagged.

Empirical numbers from the three books drafted with the cuts-aware pipeline: Dragon Maiden 0 findings / 15 pairs, Christie's *Secret Adversary* 12 findings / 28 pairs, Gatsby 11 findings / 8 pairs. Gatsby's higher hit rate reflects Fitzgerald's more allusive prose — some flagged items are genuine dialogue-turn drops, others are residues even the cuts-aware prompt doesn't fully suppress.

Writes `work/<book>/coherence_report.json`. Intended for human review when run directly — does NOT auto-feed regen. The full-pipeline driver regenerates this report immediately before coherence-fix so repairs never use stale findings, and can run an additional post-fix coherence review optionally.

### 11. `book-critique` — per-synopsis-sentence verification

One LLM call on Sonnet (~$0.05). For each sentence in `book_synopsis.md`, checks whether the assembled abridgment contains evidence of that plot claim. Each sentence is classified:

- `present` — the abridgment covers this plot beat (right character, right event, right outcome)
- `missing` — no passage of the abridgment speaks to this claim
- `distorted` — event is mentioned but with a different outcome or material fact

Verdict: `ship` if all sentences are present, `hold` otherwise. Reads `abridgment.md` when present; falls back to a concatenation of `segments/NNN.md` with a `[PARTIAL]` marker so it can run mid-pipeline.

Writes `work/<book>/book_critic.json`.

### 12. `rebudget` (optional) — book-level reallocation

Reallocates per-segment targets if the assembled total is wildly off book_target.

### 13. `validate` — mechanical sanity checks

Zero-LLM. Motif concordance, style distribution (sentence length, em-dash frequency, vocab richness), signature fuzzy-match coverage. Flags depleted motifs and style divergence from source.

Meaningful typography has a secondary, 33-word instruction in text drafting
and editing prompts. Local source inventories and validation check section
breaks, omission marks, concealed initials, note references, and lineated or
visual passages. Inventories stay outside model prompts; uncertain matches
remain unassessed. Findings are advisory only: they add no model calls, repair
rounds, or acceptance gates. `forage validate` shows them, and full-run review
packages group them into at most one typography review item per chapter.
EPUB import retains explicit rules and line breaks; reading and review views
render rules distinctly and preserve detected verse/literal layout. Exact
authorial intent and elaborate visual passages still require editorial review.

### 14. `proofread` — paragraph-level alignment viewer

One Sonnet call per chapter (~$0.15 each). For each chapter, aligns draft paragraphs back to their source paragraphs and classifies each as `verbatim`, `paraphrased`, `compressed`, or `unsupported`. Renders a self-contained HTML file at `work/<book>/proofread.html`:

- Color-coded blocks per classification
- Clean abridged paragraphs above their source comparisons
- Sentence-aware highlights on the source: red strikethrough for removals and green underline for additions, including readable compression and multiple source paragraphs
- Substantial rewrites stay plain with an explanatory label; nearby small edits and clear cuts still receive highlights. Identical sentences moved within a comparison stay plain and are labeled as reordered. These are wording comparisons, not judgments of equivalent meaning
- Source paragraphs shared by several abridged paragraphs are compared together so retained wording is not falsely marked as deleted; quote style and line wrapping alone are ignored
- Fully cut source paragraphs appear beside the next retained source passage (or after the last), with every sentence marked red as a deletion; split mappings show each cut once
- `unsupported` flags likely drift / fabrication / cross-chapter movement

Alignments cache to `work/<book>/alignments/NNN.json`. Re-running reuses mappings only when their embedded source and draft paragraphs match current files; changed inputs or corrupt caches regenerate. Failed regeneration reports an error and preserves the previous review view. The `--render-only` flag skips freshness checks and LLM calls and re-renders HTML from existing alignments.

Empirical: across Gatsby + Dragon Maiden + Secret Adversary, 0.2–1% of aligned paragraphs are marked `unsupported`, and after inspection most unsupported cases are chapter-title headings or drafter-added bridging sentences — zero genuine plot/character fabrications.

### 15. `serve` — editorial review web app

The separate reading room is at `/read`, with individual books at
`/read/<book-id>`. It offers the latest completed abridgments without source
comparisons, critic reports, review notes or a login requirement. Readers can
choose chapters, adjust text size, switch light/dark themes, and download the
entire abridgment as UTF-8 plain text. The review app links to it through
**Read books** and **Reading view**.

Reading prose comes from the completed assembled book, never from stitching
together review blocks. Immutable publications use their verified inventory;
older local editions need an assembly report with no missing segments and
`partial: false`. Repackage before deployment to include those legacy completed
texts. Incomplete editions remain available for review but are excluded from the
reader library. Matching alignments locate chapter boundaries without supplying
prose; stale alignments fall back to existing chapter headings or the complete
book. Downloads always contain the entire assembled text, including the ending.

Reader links and downloads pin the selected publication revision and an edition
fingerprint. If a mutable local edition changes, old download links ask the
reader to reopen the latest edition instead of silently serving different text.
Explicit `?channel=release` and `?revision=<revision>` selections remain supported;
reading never promotes or changes a publication pointer.

The reader and its plain-text downloads credit **Abridged Too Far** under
[Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/),
allowing commercial reuse of its original editorial contributions with
attribution. The notice explicitly excludes the underlying source text and
third-party material, preserves their existing rights, and imposes no new
restrictions on public-domain material. This follows
[Creative Commons' adaptation guidance](https://creativecommons.org/faq/).
The notice is added to the reading download; immutable pipeline text and source
books are not rewritten or relicensed. The software's license is unchanged.

`/terms` is a public Terms of Use page linked from both the reading room and
editorial review. It includes an acceptable use policy for site participation
and an explicit, nonexclusive CC BY 4.0 grant for new review contributions,
including commercial reuse. Reviewers keep their copyrights and request the
collective credit **Abridged Too Far contributors**, which the reading notice
and downloads include. The policy adds no restrictions on downstream CC reuse
and does not retroactively license existing reviews or third-party material.

Before submitting notes, edits or revision decisions, each account (including
admins) must explicitly accept the current contribution terms. The editor shows
an unchecked agreement with links to the full terms and license; cancellation
preserves the draft. The API enforces acceptance independently of the browser.
`GET /api/session` returns `contribution_terms`; an authenticated
`POST /api/account/contribution-terms` with `{"version":"2026-10-25","accepted":true}`
records acceptance for that account. Use the version returned by the session,
rather than hardcoding it in clients. Contribution writes return 428 until
accepted; reading, sign-in, deleting notes and account management remain
available. Publishing transport does not accept terms on anyone's behalf.

AccountStore retains account ID, terms version and first acceptance time in
`contribution_terms_acceptances`, including after account deletion, alongside
retained review history. No earlier accounts are automatically opted in. When
changing the contribution agreement, bump `CONTRIBUTION_TERMS_VERSION` and the
date in `terms.html` together; keep prior terms in version control. Old receipts
remain and the next contribution requires fresh acceptance.

Reader APIs: `GET /api/books/reading` lists public releases when hosted
publication is configured and completed editions in a local preview;
`GET /api/books/<book-id>/reading` returns clean reading content;
`GET /api/books/<book-id>/reading.txt` downloads the complete licensed edition.

Reading and editorial views share a restrained paper-and-green palette,
system-font typography and light/dark themes. Layouts adapt to phones, tablets
and desktops, with larger touch controls and a chapter selector on smaller
review screens. Secondary edition links remain under **Editions & downloads**.
The presentation uses local CSS and the existing JavaScript, without external
fonts, images, animation libraries or extra page requests.

Zero LLM cost. The same alignment data `proofread` renders statically, served as an interactive review app where a note can be attached to any paragraph and published as a machine-readable fix queue.

```bash
pip install -e '.[web]'      # fastapi + uvicorn
forage serve                 # http://127.0.0.1:8000
```

What it adds over `proofread.html`:

- **Book index** with a fidelity mix bar and unsupported/note counts per book.
- **Chapter view** — same verdict buckets, word diffs, and cut-material section, plus filters (unsupported / compressed / has-notes / full-text search) and keyboard navigation (`j` `k` move, `u` next unsupported, `c` comment, `[` `]` chapter, `/` search).
- **Marginalia** — notes sit in the right margin beside the paragraph they annotate. Select text inside a paragraph to quote it in the note.
- **Note fields** — severity (`blocker` … `praise`), kind (`fidelity`, `voice`, `continuity`, `clarity`, `style`, `typo`, `other`), status (`open` → `accepted` / `resolved` / `wontfix`), free-text body, reviewer name.
- **Comment locations** — the original paragraph index, text and anchor remain immutable. The UI uses a separately verified current location: a unique matching passage follows insertions, and review application records explicit destinations for corrected or split passages. Ambiguous or unmatched notes appear under “Notes awaiting a matching passage” with their original text, rather than beside whatever now occupies the old index. `stale` means the reviewed wording changed; it is independent of the open/accepted/resolved/wontfix status.
- **Revision review** — each published LLM response has **Accept revision** and **Reject with comment** controls. Acceptance closes the note; rejection requires feedback and queues it for the next revision pass. An accepted revision has **Reopen revision**, which returns it to review without requesting generation. Reviewers can update a rejection or accept it to cancel the pending request. The original note remains intact and **Review history** records decisions, comments, authors and the response reviewed. A new model response always needs its own acceptance, and an outdated page cannot decide a newer revision.
- **Suggested issues** — the chapter text comes first, with a jump button to compact suggestions below it. These are possible issues from automated review, labeled **Needs attention**, **Suggestion**, or **Optional**. Open a card to compare passages, **Dismiss suggestion**, or **Request change with comment**. You can read and annotate without deciding every suggestion.
- **Paragraph references** — visible source and abridged paragraph numbers start
  at 1, matching recorded critic citations. Source and abridged paragraphs have
  separate numbering. Evidence links locate a unique quoted passage in the
  selected chapter/edition, including fully cut source text; historical,
  missing or ambiguous passages are never linked by guessing their old number.
  Earlier-draft and other-chapter citations retain their recorded labels.
  Existing `?p=` links and comment anchors retain their zero-based indices;
  `?s=` addresses a source index. Following a citation clears hiding filters,
  opens cut material when needed, and focuses the destination.
- **Review history** — a collapsed panel holds changes already made, dismissed or outdated suggestions, detailed critic records and draft diagnostics. Completed repairs retain **Accept revision**, **Reject with comment**, and **Reopen revision**; dismissed suggestions can be reopened. Before/after passages and reasons remain available. Accepting a repair acknowledges the existing draft and does not dismiss other suggestions. Nothing is queued for generation until a reviewer requests a change.
- **External reruns** — the website records decisions and requests only. An operator runs `review-pull` / `review-sync --apply --republish` separately; there is no website control that starts the pipeline.
- **Regeneration safety** — feedback exports preserve the originally reviewed text. Application rechecks the target against the actual draft before calling a model and blocks notes without sufficient context. Each generated paragraph decision must identify its target paragraphs in the final draft; that mapping is committed with the draft and ledger, so restart recovery preserves both.
- **Deep links** — `/b/<book>?c=<chapter>&p=<paragraph>` opens on the paragraph in question.

**Export feedback** writes the queue to `work/<book>/editorial/edits.json`: comments grouped by chapter, each carrying the paragraph text it was written against and its staleness flag. That file is the overlay a fix stage consumes — the app never edits `segments/*.md` itself, so a review pass can't corrupt drafts. The same document is downloadable without writing to disk at `/api/books/<book>/edits.json`.

#### Access control

Accounts use a username and password. Reading remains public; registration is
admin-only. The **Users** button lets administrators list accounts, create a
reviewer or another administrator, and remove an account. Removal immediately
revokes its sessions while preserving its review notes and attribution. The last
administrator and your own account cannot be removed. Click your account name
to see your account details, then choose **Change password** or **Sign out**;
a password change ends other sessions. Signing in updates the header and review
controls immediately, without reloading the page. Returning to an open tab
refreshes its sign-in status without discarding an unfinished contribution.

| Level | Can |
| --- | --- |
| public | read books, chapters, alignments and notes; download feedback |
| reviewer | add notes; edit, restatus, delete and decide revisions for their own notes; review shared pipeline findings |
| admin | manage all human notes and accounts, review pipeline findings, export feedback, upload revisions and promote review/public release |

Usernames are case-insensitive (3–64 letters, numbers, `.`, `@`, `_`, `-`).
Passwords are 15–128 characters, including spaces and Unicode. Display names
come from the stored account, never a sign-in label. Passwords use salted scrypt
hashes with the [OWASP 32 MiB profile](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
(N=32768, r=8, p=3). Random 256-bit session cookies are `HttpOnly`, `SameSite=Lax`
and `Secure` over HTTPS; only their hashes are stored in SQLite. Every request
checks the current account and session. Logout invalidates copied cookies too.

The old shared `FORAGE_REVIEW_TOKEN` / `FORAGE_ADMIN_TOKEN` login and signed role
cookies are no longer accepted. Sign-in attempts have independent limits of
8 per normalized username and 30 per address per 15 minutes. Successful sign-ins
clear only that username's counter; they never clear the address budget or
another account's budget. Writes are limited to 60/minute per address. Password
hashing concurrency is bounded for the small server. Limiter maps have a hard
capacity and reject new keys until space expires when full. These limits are
per process, matching the deployment's single worker and single machine.

Human notes store the author's stable account ID. Display names do not grant
ownership, and recreating a deleted username does not recover its notes. Older
notes without an account ID remain admin-managed. Pipeline evidence remains
shared: reviewers can dismiss findings or request changes through its decision
controls; the evidence itself is retained.

Ordinary write bodies are capped at 64 KiB before JSON parsing, counting streamed
bytes as well as declared length, with a 15-second read deadline and 16 concurrent
requests. Admin publication uploads use their existing archive byte limit,
120-second read deadline and a separate single-upload slot. Public book API reads
allow 180/minute per address and 600/minute overall, with at most 8 active reads.
Rejected requests return 413 for size, 408 for timeout, 429 for rate, or 503 for
concurrency, with `Retry-After` on 429 and 503 responses.

Snapshot verification is cached for up to 32 revisions. Each read checks the
complete tree's identity, size, modification time and change time; changes trigger
full verification, and uploads/promotions invalidate the cache. Missing asset
paths are rejected from the validated inventory before payload files are opened.
File hashing streams data rather than loading a whole asset into memory.

Behind a proxy the limiter has to count the real client rather than the proxy, or the whole internet shares one bucket — so it reads `Fly-Client-IP` first, falling back to the **right-most** `X-Forwarded-For` entry. Right-most matters: proxies append, so the last entry is the one Fly wrote, while anything to its left was supplied by the caller and can be forged to buy a fresh bucket. Forwarded headers are only trusted when `FORAGE_TRUST_PROXY` says a proxy is genuinely in front. Cross-origin writes are refused outright, and every response carries CSP, `nosniff`, `X-Frame-Options: DENY`, and (over HTTPS) HSTS.

| Variable | Purpose |
| --- | --- |
| `FORAGE_BOOTSTRAP_ADMIN_USERNAME` | First administrator username; used only when no accounts exist |
| `FORAGE_BOOTSTRAP_ADMIN_PASSWORD` | Initial password; remove bootstrap variables after first startup |
| `FORAGE_SESSION_HOURS` | Session lifetime, default 720 (30 days) |
| `FORAGE_SESSION_EPOCH` | Bump this integer to sign every live session out at once |
| `FORAGE_ENV` | `production` enables the strict startup check |
| `FORAGE_TRUST_PROXY` | Honour `X-Forwarded-*`; defaults on when `FLY_APP_NAME` is set |
| `FORAGE_ALLOWED_HOSTS` | Comma-separated host allowlist (optional) |
| `FORAGE_WORK_DIR` | Artifact root, default `work/` |
| `FORAGE_BOOKS_DIR` | Book metadata root, default `books/` |
| `FORAGE_ARTIFACT_OVERLAY_DIR` | Optional per-book artifact override root, e.g. `/data/artifacts` |
| `FORAGE_BOOKS_OVERLAY_DIR` | Optional per-book metadata override root, e.g. `/data/books` |
| `FORAGE_REVIEW_DB` | SQLite accounts, sessions and comment queue, default `work/_review/review.db`; keep outside immutable snapshots |
| `FORAGE_HOSTED_ROOT` | Writable root for uploaded books, immutable revisions and independent review/release pointers |
| `FORAGE_EDITS_DIR` | Where publish writes, default `work/<book>/editorial/` |

For a local installation, create the first administrator with a hidden password
prompt (use the same `FORAGE_REVIEW_DB` as the server):

```bash
python -m forage.webapp.accounts create-admin admin
forage serve
```

For a container's first startup, supply both bootstrap variables as secrets.
Production refuses to start without an existing account or valid bootstrap
credentials. Bootstrap never overwrites an existing password. After initialization,
remove both bootstrap variables; accounts and sessions survive restarts in the
persistent database. No credentials are generated or printed by the server.

#### Deploying to Fly.io

`fly.toml` and the `Dockerfile` at the repo root are the whole deployment. Artifacts are baked into the image as a baseline, while the Fly volume holds the comment database, uploaded revisions and review/release pointers under `/data/hosted`, published review overlays, and optional per-book artifact overrides.

```bash
python scripts/package_review_artifacts.py        # deploy/artifacts — MB, not GB
fly launch --no-deploy                            # once; keep the generated app name
fly volumes create forage_review_data --size 1
fly secrets set FORAGE_BOOTSTRAP_ADMIN_USERNAME=admin \
  FORAGE_BOOTSTRAP_ADMIN_PASSWORD='a unique initial password of at least 15 characters'
fly deploy --ha=false
```

`scripts/package_review_artifacts.py` calls installed `forage.review_package` logic. It copies alignment JSON, a trimmed plan, metadata, existing review responses, verified current media references, and immutable publications referenced by review/release history. It excludes private drafts, replay caches, credentials and obsolete unreferenced media. Re-run it before an image deploy to refresh the baked baseline; media publications may be much larger than text-only bundles.

Custom package outputs must be separate from both input roots after resolving symlinks. Packaging validates the selected books, stages both output directories, and restores previous output if replacement raises an exception. The two directory replacements are not a crash-atomic transaction.

For a single revised book, publish the artifact overlay instead of rebuilding:

```bash
python scripts/publish_review_book.py secret_adversary --dry-run
python scripts/publish_review_book.py secret_adversary
```

That packages the same verified review artifacts and metadata, then uploads them to `/data/artifacts/<book>` and `/data/books/<book>`. A mounted book overrides the baked copy on the next request; deleting `/data/artifacts/<book>` falls back to the baked image.

The image installs `fastapi` and `uvicorn` but not the pipeline's model SDKs: the review app only reads JSON off disk and serves HTML. Build with `--build-arg INSTALL_MODE=full` when pipeline stages move behind the admin account and the container needs the full dependency set.

Deployment storage:

- **Stay at one machine.** `min_machines_running = 1` keeps one machine running; it does not cap the count. Check `fly status` before deployment and keep the app at one machine. Scaling to more machines or regions requires shared/replicated storage for both the comment database and uploaded publications; moving only SQLite to Postgres is insufficient.
- **Hosted publication uses persistent storage:** `FORAGE_HOSTED_ROOT=/data/hosted` enables `forage publish-review` and `forage publish-release`. Uploaded revisions, channel pointers and feedback projections survive restarts and deployments on the mounted volume.
- **Publishing writes to the volume**, not to the image: `FORAGE_EDITS_DIR=/data/edits`. Pull a published overlay back down with `fly ssh sftp get /data/edits/<book>/edits.json`, or skip publishing entirely and use `GET /api/books/<book>/edits.json`, which builds the same document on the fly and needs no writable disk.
- **Single-book content refreshes also write to the volume**: `FORAGE_ARTIFACT_OVERLAY_DIR=/data/artifacts` and `FORAGE_BOOKS_OVERLAY_DIR=/data/books`. Use `scripts/publish_review_book.py` after re-aligning a book; no app restart or redeploy is needed once those env vars are deployed.

After a successful first login, remove the bootstrap secrets with
`fly secrets unset FORAGE_BOOTSTRAP_ADMIN_USERNAME FORAGE_BOOTSTRAP_ADMIN_PASSWORD`.
Use the account menu for subsequent password changes. Bumping
`FORAGE_SESSION_EPOCH` invalidates every session. Before upgrading an existing
token-based deployment, back up the SQLite database, configure the initial admin,
and deploy; the migration adds account/session tables without modifying review
records. Remove the obsolete token and signing-key secrets after verifying login.

#### Checking it

`python scripts/check_review_app.py` is the end-to-end check — three layers, ~55 assertions, zero LLM cost:

- **units** — password checks, role separation, session tampering, epoch rotation, logout revocation and first-admin startup refusal
- **api** — anonymous reads, anonymous write refused, reviewer vs admin on publish, sign-in lockout (and that it's per-address, not global), cross-origin refusal, `Secure`/HSTS behind a forwarded HTTPS hop, security headers
- **browser** — real Chrome over the DevTools protocol through the whole review loop: routing, filters, keyboard nav, select-to-quote, add/resolve/delete a note, publish visible to admins only, deep links, mobile layout, no uncaught page errors

The browser layer skips itself when no Chrome is installed; the rest still runs.

`python -m pytest tests/test_account_ui.py` runs isolated account UI regressions
against a temporary database. It requires Node's `playwright` package (use
`NODE_PATH` for an existing installation) and Chromium, optionally selected with
`FORAGE_TEST_CHROME`. These checks cover failed/delayed session requests, tab
changes, account/password navigation and mobile layouts; they skip when Node or
Playwright is absent. They do not access the deployed app or call a model.

### 16. `review-apply` — human feedback incorporation

Plan-only by default, zero LLM cost unless `--apply` is passed. Reads the
published queue at `work/<book>/editorial/edits.json`, groups pending feedback
by chapter, and asks the LLM for the smallest source-supported revision that
addresses correct and relevant comments.

```bash
forage review-apply secret_adversary --segment 002     # plan only
forage review-apply secret_adversary --segment 002 --apply
```

The prompt requires a decision for every feedback item. The model may skip a
comment if it is wrong, stale, already resolved, irrelevant to that chapter, or
would require a broad rewrite, but it must record a concise reason. Applied and
skipped decisions are written to
`work/<book>/editorial/review_apply_ledger.json` with the comment fingerprint,
target chapter, draft-before hash, draft-after hash, timestamp, model, and token
counts. Each decision also carries a per-comment LLM response that the review
web app displays under the original note when the ledger is present in the
artifact tree. Future rounds ignore unchanged feedback already in the ledger;
editing an ordinary comment changes its fingerprint and makes it eligible again.
For a note with a published response, use **Reject with comment** to request
another pass. The follow-up has its own identity and is applied once against the
verified current passage. **Accept revision** and **Reopen revision** make no
model calls. The existing **Accept comment** action means the initial note is
accepted for action; it is separate from accepting the resulting revision.

Book-level comments are considered per target chapter. Without `--segment`, the
stage uses chapters that already have chapter or paragraph feedback rather than
fanning a global note out across the whole book.

### 17. `audiobook` — ElevenLabs narration

Paid API stage. Reads the assembled abridgment from the selected workspace. Use
`--workspace` to select an edition; the command prints the absolute input and
output paths. If both work and published copies exist but differ, select the
intended text with `--input`. A free dry run writes a separate preview beneath
`work/<book>/audiobook/preview/`, preserving generated audio and its provenance:

```bash
forage audiobook gatsby --dry-run
# Preview the current reviewed Secret Adversary edition:
forage audiobook secret_adversary --workspace work/_full_runs/2026-10-20-opus55 --dry-run
```

Generation requires `ELEVENLABS_API_KEY` and a per-book voice id in `books/<book>/metadata.json`:

```json
{
  "genre": "novel",
  "title": "The Great Gatsby",
  "author": "F. Scott Fitzgerald",
  "audiobook": {
    "voice_id": "<elevenlabs-voice-id>"
  }
}
```

Then run:

```bash
forage audiobook gatsby
```

Standalone narration and the production runner share settings resolution:
explicit flags override metadata, followed by environment/default values.
Use `audiobook.model_id`; the older `model` alias is also accepted, but conflicting
values are rejected. Explicit zero/false settings, including `context_chars: 0`,
are preserved. Voice overrides merge with the other metadata voice settings.
Known model character limits and stitching support are checked before synthesis.

Narration opens with the book title and author from book metadata or the plan.
It reads existing chapter headings as part of their chapters. Roman numerals in
spoken headings are rendered as numbers, so a bare “I” is announced as “Chapter 1.”
If saved chapter
text matches the narration input in order, a missing heading is announced as
“Chapter N.” The combined MP3 inserts a short pause before that announcement.
Long chapters split at paragraph or sentence boundaries within the character
limit. Stable IDs such as `ch-006-0001` keep edits in one chapter from renumbering
later chapters. The introduction has its own clip, and text before the first
chapter remains in `opening`. When chapter boundaries cannot be verified, the
stage preserves the supplied text in ordinary sequential chunks.

Outputs:

- `work/<book>/audiobook/chunks/<chunk-id>.txt` - text sent to each request
- `work/<book>/audiobook/audio/<chunk-id>.mp3` - per-chunk audio
- `work/<book>/audiobook/audio/<chunk-id>.timing.json` - original/normalized character timing in seconds relative to this clip
- `work/<book>/audiobook/audiobook_manifest.json` - chapter IDs, request/audio hashes, synthesis times, status, and paths
- `work/<book>/audiobook/audiobook.mp3` and `books/<book>/audiobook.mp3` when `ffmpeg` is available and `--combine` is enabled

The stage reuses a chunk only when its successful manifest entry matches the
complete synthesis request and verified audio, text and timing files. Changes to prose, voice,
model, format, seed, language, normalization, voice settings, or actual neighboring
context require fresh audio. Continuity uses bounded neighboring text within the
same chapter, with that exact context included in the request fingerprint. Saved
provider request IDs are diagnostic only: they cannot expire in a later request
or cause a regeneration chain. `--no-stitch` disables text context;
`--zero-retention` controls provider logging for accounts that support it.

Speech requests use ElevenLabs' [with-timestamps endpoint](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps).
Timing sidecars bind the original text, audio bytes and request by SHA-256.
Original character alignment must match the submitted text; normalized alignment
is saved separately because numbers and abbreviations may expand. Missing or
malformed alignment is an error, never silently accepted as timed audio.
Audio manifest v4 requires these files: older untimed chunks require fresh
synthesis when generation is explicitly run. A dry run never regenerates audio.
Portable media manifests, snapshots and review packages carry the timing files.
Times are clip-relative, not offsets in the combined book; deriving a combined
track requires measured clip durations and accounting for edits/inserted pauses.
The last spoken character's end is not treated as the audio file's duration.

Progress is atomically checkpointed before synthesis and after each chunk. An
interruption preserves completed chunks and untouched reusable chunks; a failed
checkpoint stops further calls. A crash after a provider accepts a request but
before local completion is recorded can still require repeating that request.
Transient connection/read failures retry within the configured retry limit.

Manifest version 3 introduces chapter IDs and text-only continuity. Older
manifests cannot establish equivalent request provenance and regenerate; valid
version 3 audio remains reusable regardless of age. Missing, empty, or modified
files regenerate, and `--overwrite` forces regeneration. Failed synthesis
preserves prior successful files without labeling them current. Use
`--limit N --no-combine` for a paid smoke test on the first N chunks.

With `--combine`, MP3 format support and ffmpeg availability are checked before
any synthesis call. Incomplete chunks, combination failures, and publication
failures return a nonzero exit status. Combination requires every current chunk
to be valid. `--no-combine` explicitly produces separate chunks without ffmpeg.
If file replacement and rollback both fail, the chunk error records a retained
recovery directory and the original backup path for manual restoration.

### 18. `dramatize` — chapter radio-play script

Adapts one existing abridged chapter into a separate dramatic script. Start with
a free preview of the selected edition:

```bash
forage dramatize secret_adversary 006 --workspace work/_full_runs/2026-10-20-opus55
# Paid generation when a current script is not already available:
forage dramatize secret_adversary 006 --workspace work/_full_runs/2026-10-20-opus55 --execute
```

The stage reads that chapter's `segments/006.md`, its plan entry and optional
cast metadata. It does not draft or process the other chapters. The prompt in
`prompts/dramatize_chapter.md` calls for a faithful, narrator-led radio play:
preserved dialogue and narrative content, source-supported scene changes,
speaker assignments, and concise performance directions. Speech tags can become
speaker/delivery metadata while meaningful action remains spoken narration.
Unidentified or concealed speakers stay separate to avoid inventing identities
or revealing a mystery prematurely. Narration-only chapters are supported.

Outputs under the selected workspace:

- `work/<book>/radio_play/chapters/006.json`: authoritative script, source hash,
  request provenance and actual generation model.
- `work/<book>/radio_play/chapters/006.txt`: readable script exported from the JSON.

The script contains a cast, scenes, and single-speaker beats. Each beat has
spoken `text`, separate unspoken `delivery` directions, one-based
`source_paragraphs`, and an attribution classification. Scene directions and
sound-effect cues and editorial review notes are also unspoken. Uncertain assignments require an
explanation and are counted in the CLI result. Every abridged paragraph must
be referenced in order, including the ending. Structural validation checks
coverage, IDs and references; an editor still needs to assess fidelity,
performance directions and inferred speakers. Paragraph numbers refer to the
input draft after embedded chapter-note metadata is removed.

Script schema v2 requires structured scene `directions` (performance, blocking,
transition or pause) and `sound_effects` (spot or ambience). Every cue has an ID,
source paragraph references and an `explicit` or `inferred` basis. Each scene has
at least one direction; effects can be empty. Production choices such as quiet
background ambience are distinguished from events explicitly in the prose.

Cues use a beat anchor such as
`{"beat_id":"beat_0076","edge":"end","quote":"Was it—?"}`. A null quote means
the whole beat; a quoted substring must occur exactly once in that beat. This
places the knock before Whittington's invitation to enter without guessing a
timecode. Anchors must belong to the cue's scene. Pauses specify inserted silence;
other directions have no duration. Sound cues have a generation prompt, asset
duration, loop setting, prompt influence, gain and fades. Spot effects have one
start anchor; looping ambience also has a later end anchor. The asset length
is distinct from its playback span. Durations use the documented
[ElevenLabs sound-effect range](https://elevenlabs.io/docs/api-reference/text-to-sound-effects/convert)
of 0.5–30 seconds. The script stage specifies effects; it does not generate or mix them.

The existing first two Secret Adversary scripts have been upgraded locally without
changing their spoken beats or cast. `revise_script()` supports deliberate
editorial schema upgrades with an expected file hash and unchanged source. It
archives the previous JSON under `radio_play/history/<chapter>/`, preserves the
original model/request/output provenance, and records the accepted current inputs
separately. These revisions are reported as `reused_edited`. Other v1 scripts
need a deliberate upgrade or `--force` regeneration; they are not silently rewritten.

Optional shared identities in `books/<book>/metadata.json` help keep character
IDs consistent across independently adapted chapters. These are cast identities,
not provider voice IDs; actual voice casting comes later:

```json
{
  "radio_play": {
    "cast": [
      {"id": "tommy", "name": "Tommy", "kind": "character", "description": "", "aliases": ["Tommy Beresford"]},
      {"id": "tuppence", "name": "Tuppence", "kind": "character", "description": "", "aliases": []}
    ]
  }
}
```

The narrator is supplied by default. The default model and response-token limit
live in the prompt; `--model`, `--max-tokens`, and `radio_play.model` can select
settings. Normal `FORAGE_DRAMATIZE_MODEL` / `FORAGE_MODEL` routing still applies,
and the preview displays the effective model. Source, cast, prompt, model,
settings and implementation identities determine reuse. Changing another chapter
does not invalidate this script. Preview mode makes no model calls or writes.

Edit the JSON's `script` object to correct a speaker, line or direction. Valid
manual edits are preserved on reuse, and `--execute` rebuilds the text export
without another model call. If inputs change after manual edits, the stage asks
for an explicit `--force` before replacing them. Invalid or incomplete model
responses leave earlier scripts intact. JSON is checkpointed before the derived
text export so export failures can recover without another generation.

This standalone stage prepares scripts in the selected workspace. To apply
an authored revision, pass a JSON file containing `reason`, `expected_sha256`
(the previous script artifact's byte hash), `source_sha256` (the current
segment's byte hash), and `script` (the revised structured script). The stage
validates the revised references and archives the previous artifact on execute.

```bash
forage dramatize-revise <book> <chapter> revision.json --workspace <workspace>
forage dramatize-revise <book> <chapter> revision.json --workspace <workspace> --execute
```

For a model-generated sound-only revision, use `dramatize-sound`. It reads the
current script and source, uses the shared sound-design prompt, and replaces only
the validated effects. It archives the prior script and records the model and
request fingerprints. The default transport is Anthropic Message Batches.
When the scene dialogue is cached, the sound-design prompt includes measured
beat timing and the playback checks for existing action cues. Use the same
`--casting` and `--max-chars` settings used to prepare the dialogue if they
differ from the defaults.
Preview is free. After generating the cue revision, run the audio preparation
and mixing stages to render the revised play. Use `dramatize-sound --force`
to plan another cue pass if a newly synthesized asset falls short in the mix.

```bash
forage dramatize-sound <book> <chapter> --workspace <workspace> --batch
forage dramatize-sound <book> <chapter> --workspace <workspace> --batch --execute
```

Use `--layer environment` for place-setting ambience or `--layer events` for
spots and sustained actions. Either pass receives the full scene and preserves
the other layer, speech, cast and directions. The default `--layer all` designs
both together. Run level-only and targeted revisions separately.

A new looping bed can describe a location and listening position. For example,
one layer of a tea shop could use this field alongside the normal cue fields.

```json
"environment": {"place":"London tea shop","perspective":"distant traffic through closed glass","duck_db":5,"establish_seconds":1.2}
```

Overlapping layers share one establishing pause at a whole beat start (0–4 s).
Their gains share headroom. Each bed eases down during speech by up to
`duck_db` (0–18 dB, default 4 for older recordings) and returns gradually in
gaps. Use overlapping fades for a change of perspective. A pause direction
with `"silence": true` fades the beds to silence for that pause. Individual
events can still ring out. Leave events clear of the pause for complete silence.

Spots and actions can carry an emotional performance. For example, a telephone
receiver could have this direction.

```json
"performance": {"role":"punctuation","emotion":"anger","force":"violent","gesture":"Sharp Bakelite impact followed by a short cradle rattle.","offset_seconds":-0.12}
```

Roles are `incidental`, `dramatic`, `critical` and `punctuation`. Force is
`gentle`, `ordinary`, `forceful` or `violent`. The start can anticipate or
follow the anchor by up to two seconds. The end remains anchored. A change
to emotion, force, gesture, place or perspective changes the synthesis request.
Timing, role and level changes reuse the same recording.

Use `--action-target <cue_id>=<seconds>` to revise a specific sustained effect
to a minimum playback time. The flag is repeatable. The stage measures the
proposed placement against recorded dialogue before saving it and preserves the
other cues. Preview the request first, then add `--execute` to run it.

Use `--levels-only` to revise the existing cues' gain and foreground settings
from the source text. It keeps their assets, anchors and fades, so audio
preparation can reuse the clips before remixing.

### 19. `radio-play-audio` — dialogue and sound-effect clips

This stage reads a validated script bound to the selected source edition. It
splits scenes at spoken beat boundaries where possible, uses sentence or word
boundaries for long beats, and keeps the original beat offsets in the plan.
ElevenLabs requests use Eleven v4 for dialogue and SFX v3 for sound effects.
Dialogue requests allow up to 2,000 characters and 10 voices.

The narrator reads the book title and author once before the first retained
chapter, or before the first retained section in a book without chapters.
Each chapter or named section opens with its own heading. Source numbering is
preserved, and unnumbered chapters use their order in the plan. The book credit
and chapter announcements are separate clips, so updating either can reuse
the scene audio.

Save a reusable casting file at `work/<book>/radio_play/casting.json`, or pass
`--casting <path>`. Named roles use their script IDs. Unknown roles use
`<chapter>:<speaker>` so unrelated labels in different chapters stay distinct.
An alias can connect a chapter-local role to a recurring voice while retaining
the original speaker label in the script.

```json
{
  "voices": {"narrator": "narrator_voice_id", "visitor": "visitor_voice_id"},
  "aliases": {"002:unknown_1": "visitor"}
}
```

```bash
forage radio-play-audio <book> <chapter> --workspace <workspace>
forage radio-play-audio <book> <chapter> --workspace <workspace> --execute
```

Preview lists the planned clips, missing voices, and action timing checks.
Execution prepares dialogue first and uses FFmpeg and its timestamps to check
action playback against each cue's target and available or requested clip
length. An action that needs a new clip and cannot meet its target blocks
effect synthesis. A clip that reaches the target and ends before the closing
anchor still receives a timing review flag.
The check includes scripted pauses and safe action holds. The mix can add
foreground lead-ins based on the rendered audio.
Execution uses `ELEVENLABS_API_KEY` for missing clips. It stores each completed MP3 and its
request metadata under `radio_play/audio/clips/`, then writes a chapter manifest
under `radio_play/audio/chapters/`. Identical requests reuse verified clips
across chapters and script revisions. A change to an effect's gain, fade or
placement preserves its source audio.

#### Direct sustained action

New action cues carry a `behavior` field. The recording prompt should describe
the audible details implied by adjacent lines, including the surface, weight,
pace, listening position and ending. Existing scripts infer behavior from the
gesture and prompt during analysis without changing the original clip request.

| Behavior | What the preview checks |
| --- | --- |
| `rhythmic` | Contact groups, median interval, masking and the longest sequence. Gaps up to 0.8 seconds can belong to a single sequence. |
| `continuous` | Sustained activity with gaps up to 0.15 seconds. |
| `progressive` | Quieter edges, changes in level across the movement and time for the ending. |
| `composite` | Distinct clusters. Use a sound-design pass to split separate gestures across anchors. |
| `environmental` | Texture coverage. Looping ambience also checks recurrence and bright transients. |

Use `temporal` in the preview JSON to interpret these estimates. The playback
window, active time and sequence length answer different questions. A duration
review allows up to 5% timing variation, capped at 150 ms. Contact groups are
an acoustic estimate. They cannot identify a specific action or prove that
a vehicle stopped. Use `dramatize-sound --layer events --from-preview` for
masked rhythms and composites. Listen before changing a deliberate quiet tail.

#### Audition alternate performances

After preparing audio and rendering a preview, run the take selector on
that same chapter. The first command checks the current script, manifest
and preview hashes and lists proposed work without calling ElevenLabs.

```bash
forage radio-play-takes <book> <chapter> --workspace <workspace>
forage radio-play-takes <book> <chapter> --workspace <workspace> --execute
```

Execution charges for missing recordings. The first-pass count excludes
conditional retries, directed pickups and dialogue. The selector renders
alternatives in the scene, compares them with the original and retries weak
actions. It tests quieter mixes for speech conflicts and crossfades long
backgrounds from two recordings. It keeps hand-edited Foley. A masked
critical interruption without a usable speech gap may trigger a new take
of the affected dialogue clip, including nearby turns in that clip. Use
`--no-dialogue` to keep all voice recordings fixed.

The winning direction becomes a versioned script revision. The chapter
manifest and preview are updated. Finished mixes are left in place.
Reports in `radio_play/audio/takes/<chapter>/` include the alternatives,
scores, selected indices, provider-reported credits and final speech
checks. Cached clips incur no new charge. Repeating the default command on
the same completed preview reuses the result.

Measurements cannot verify that a sound is recognizable or conveys the
right emotion. For a targeted pickup on a completed chapter, give a new
performance direction and optionally pick it by ear. For example, for
a cue with no speech conflict, take 0 keeps the current recording and
take 1 selects the directed replacement.

```bash
forage radio-play-takes <book> <chapter> --workspace <workspace> --execute \
  --redirect 'sfx_003=One short dry latch click, close and restrained.' --pick sfx_003=1
```

#### Optional procedural Foley pass

Run this after making a current chapter preview and choosing any alternate
takes. The first command lists eligible action cues, source sounds and the
number of missing ElevenLabs recordings without spending credits.

```bash
forage radio-play-foley <book> <chapter> --workspace <workspace>
forage radio-play-foley <book> <chapter> --workspace <workspace> --execute
```

Execution records missing gestures in the book's clip cache. The sequencer
recognizes supported English descriptions of footsteps, candle snuffs,
pencil strokes, parcels, banknotes and chairs. It varies contact timing,
pitch, gain and distance over the measured playback window. For vehicles
it auditions a retimed, distance-filtered version of the existing sound.
Dialogue, ambience and previously assigned local recordings are preserved.

The selector compares each performance with the original in the scene.
Accepted recordings become local Foley in a versioned script revision.
The command refreshes the preview and leaves finished mixes untouched.
Inspect `radio_play/audio/sequences/<chapter>/` for the source clips,
scheduled gestures, scores and selected indices (0 original, 1 sequenced).
Listen before publishing. The duration check measures the strongest sequence
and can miss quiet details, intentional pauses and implausible repetitions.

### 20. `radio-play-mix` — finished chapter audio

```bash
forage radio-play-mix <book> <chapter> --workspace <workspace>
```

For sharp spots, set `mix.sync_attack` to true to trim quiet pre-roll.
The mixer checks 10 ms windows of recorded dialogue near the anchor for
these contacts, punctuation and linked impacts. It can move an impact
and its matching pause together into a nearby gap. At a cut-off line
with a linked response it also looks for a delayed final syllable and
can reserve up to two seconds of space for the response. A nonzero event
offset keeps the editor’s placement. With no suitable gap the original
timestamp stands. Check `sync_shift_seconds` and `sync_reason` in preview
JSON and listen to the result. Energy alone cannot identify the speaker.
For an immediate reaction, give a second spot the same start anchor and
zero offset, then add `"reaction":{"after":"sfx_001","delay_seconds":0.12}`
to that cue. The first spot must precede it in the scene. The mixer trims
both starts and measures the delay from the scheduled impact. Check the
preview against the spoken line before using a timing correction. Use
`mix.offset_seconds` for legacy events without a performance offset.

To keep hand-edited Foley, put an MP3 under
`radio_play/audio/foley/<sha256>.mp3` in the book work directory and set
the cue’s `recording_sha256` to its lowercase SHA-256 digest. Preparation
checks the file and fails if it changed or disappeared. Remove the field
to return to synthesized sound.

To audition a local mix without replacing the finished MP3, add `--preview`.
The following commands render to `radio_play/audio/previews/` and plan an
environment revision using those measurements. Neither calls a paid provider.

```bash
forage radio-play-mix <book> <chapter> --workspace <workspace> --preview
forage dramatize-sound <book> <chapter> --workspace <workspace> --layer environment --from-preview
```

Use `--layer events` for the other pass. Add `--execute` to request a model
revision. Prepare the revised clips and render a new preview after changing
the script. Feedback requires a matching script, prepared manifest and MP3.

The JSON timeline reports activity and time above the role's audibility target
in 50 ms windows. It estimates onset relative to the speech anchor and flags
late or weak impacts for listening. Environmental checks cover repetition,
audibility and levels under speech. The combined effects track is checked
before limiting for stretches of at least 300 ms within 3 dB of speech or
louder. These flags identify passages to audition. They cannot establish
emotional fidelity or prove that a listener understood every word.

With FFmpeg on `PATH`, this stage verifies the prepared clips against the
selected script and opening, places the applicable announcements before the
first scene, and resolves scripted pauses and effects using dialogue
timestamps. It applies the cue levels, fades and ambience loops, then writes a
normalized MP3 and a timeline under `work/<book>/radio_play/audio/mixes/`.
Printed section breaks in the source get at least a 1.5-second pause, using
the spoken beats' source references to place it. Ordinary scene transitions
use a 0.65-second gap.
Within a scene, the mixer uses recorded turn boundaries to give ordinary
questions and replies at least 0.4 seconds of space. A quick reply targets
0.15 seconds, and a dramatic reply can use a longer scripted pause.
Interruptions and overlapping speech keep their timing. Narration that
resumes in a new source paragraph gets at least 0.5 seconds after dialogue.
The mixer calibrates effect sources before applying their scripted gain. It
levels ambience to a −21 dBFS RMS reference with peak headroom, and levels spot
and action effects by peak. An `action` cue fades out within its start and end
anchors. A short nonrepeating clip is flagged for review, and a loopable clip
can fill the scene's supported action window. An optional `min_playback_seconds`
lets the mixer use an existing pause or add up to two seconds at a clean beat
boundary to finish the action before speech resumes. The mix report flags an
action that still falls short of its preferred duration.

The mixer assesses spot and action effects using their active audio against the
dialogue and room tone at their actual anchors. The script sets each cue's
gain from the force of the described action and the listening perspective.
For `mix.foreground: true`, the mixer gives gentle cues an audibility
target and raises that target for stronger cues. It can add up to 6 dB
within the effect's peak headroom. If more space is needed
and the cue starts at a clean narrator-beat boundary, it can insert a lead-in
of up to 1.8 seconds. Cues without the marker use their scripted level and
timing. The timeline records scripted levels, automatic adjustments, and cues
still flagged for listening review.
To adjust a cue, revise the script, prepare the clips again, then rerun the mix.
The mixer runs locally, and the clip stage reuses unchanged provider requests.

## Legacy LLM stages (optional)

`prime` and `prepass` remain in the CLI for experimentation but are not used by the lean pipeline. They produce a richer plan (LLM-enumerated signatures per segment, web-search-grounded cultural famousness) but at real cost and without clear quality wins over the lean path.

## Setup

```bash
# 1. Clone & install
git clone https://github.com/thomaspinckney3/forage.git
cd forage
python3 -m venv .venv
.venv/bin/pip install -e .

# 2. Configure API keys
cp .env.example .env   # edit to add your keys
```

Required environment (in `.env`):

```dotenv
# Required for LLM-backed abridgment stages
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-proj-...

# Lean pipeline model routing (recommended defaults)
FORAGE_DRAFT_MODEL=anthropic:claude-opus-5-5
FORAGE_REGEN_MODEL=anthropic:claude-opus-5-5
FORAGE_CRITIC_MODEL=anthropic:claude-sonnet-5-5
FORAGE_SUMMARIZE_MODEL=openai:gpt-6-astra
FORAGE_CUTS_MODEL=openai:gpt-6-astra
FORAGE_COHERENCE_FIX_MODEL=anthropic:claude-sonnet-5-5

# Memoize every LLM response to work/.replay_cache/<hash>.json so reruns
# hit the cache instead of spending. The cache is committed to the repo so
# collaborators inherit the cached responses for the books already processed.
FORAGE_REPLAY=1

# Optional audiobook defaults
# ELEVENLABS_API_KEY=...
# FORAGE_AUDIOBOOK_MODEL=eleven_multilingual_v2
# FORAGE_AUDIOBOOK_OUTPUT_FORMAT=mp3_44100_128
# FORAGE_AUDIOBOOK_MAX_CHARS=9000
```

Per-stage overrides (`FORAGE_{STAGE}_MODEL`) beat the global `FORAGE_MODEL`, which beats whatever the caller passes. The CLI prints which model each call resolved to:

```
[llm] stage=draft:gatsby:001 model=anthropic:claude-opus-5-5
[llm] stage=critic:signature:gatsby:001 model=anthropic:claude-sonnet-5-5 (caller requested anthropic:claude-opus-5-5, overridden by FORAGE_CRITIC_MODEL)
```

## Adding a book

Drop the source under `books/<book_id>/`:

```
books/
  gatsby/
    gatsby.txt                    # Project Gutenberg .txt
    metadata.json                 # {"title": "...", "author": "...", "genre": "novel"}
  dragon_maiden/
    dragon_maiden.epub            # EPUB also supported
    metadata.json
  don_quixote/
    don_quixote.txt
    metadata.json
    split_config.json             # {"toc_algorithm": "block_run"} for multi-part
```

`load_book` auto-detects `.txt` and `.epub` sources.

## CLI usage

```bash
forage -h                           # help (also --help)
forage split <book>                 # chapter split, zero-LLM
forage classify <book>              # LLM classifier (auto-invoked by plan)
forage plan <book>                  # deterministic plan + merge groups
forage summarize <book>             # ~30-sentence prose synopsis (chunked if needed)
forage cuts <book>                  # removable-material prepass (needs synopsis)
forage show <book>                  # print current plan
forage draft <book>                 # draft all diegetic segments (uses cuts.json if present)
forage draft <book> --segment 001   # draft just one
forage critique <book> 001          # run signature critic on one chapter
forage iterate <book> 001           # draft → critic → regen loop (default 1 regen)
forage assemble <book>              # concat + budget report (no fail-loud gate)
forage coherence <book>             # structural damage critic (adjacent-chapter pairs)
forage book-critique <book>         # synopsis-grounded per-sentence verification
forage validate <book>              # motif + style + signature checks
forage proofread <book>             # paragraph-level alignment viewer → proofread.html
forage serve                        # editorial review web app (comments → edits.json)
forage review-apply <book>          # plan human-feedback repair pass (zero LLM cost)
forage review-apply <book> --apply  # apply feedback and update review_apply_ledger.json
forage audiobook <book> --dry-run   # split abridgment into ElevenLabs chunks
forage audiobook <book>             # generate using metadata audiobook.voice_id
forage dramatize <book> <chapter>    # free preview of a chapter radio-play adaptation
forage dramatize <book> <chapter> --execute  # generate a separate dramatic script
forage report [<book>]              # standard results row (all books if no arg)
```

### Resumable production and local revisions

`forage run BOOK` is the shared end-to-end workflow. It previews reuse, pending
work, stale outputs and failures without invoking any provider or adopting files.
Add `--execute` only when you intend to spend provider credits; a replay-cache
miss can still issue a paid request. Text is always required, and audio/graphic
outputs are optional:

```bash
forage run gatsby --workspace /srv/forage
forage run gatsby --workspace /srv/forage --execute
forage run gatsby --outputs text,audio,graphic --audio-voice-id VOICE --audio-chunks-only
forage run gatsby --outputs text,audio,graphic --audio-voice-id VOICE --audio-chunks-only --execute
forage release gatsby REVISION_SHA256 --workspace /srv/forage
```

The default executed run prepares chapters/classification/synopsis/cuts/plan,
drafts every included chapter, runs fresh coherence inspection and bounded
repair, assembles, performs book criticism and mechanical validation, aligns
prose for review, generates selected media, and prepares a local immutable
snapshot. `--iterate` adds signature criticism/regeneration; `--no-coherence-fix`
disables repair, and `--coherence` retains inspection in that mode. Pair targeting
uses repeated `--coherence-fix-pair 001-002`; it requires repair. `--max-retries`
bounds iteration/repair retries. A critic `hold` remains visible as an editorial
judgment; it does not claim a technical generation failure or automatic approval.

The optional `--checkpoint-before-media` stops before audio/art generation.
Resume with the printed `--continue-revision SHA256` plus the checkpoint flag;
acknowledgment applies only to that accepted text revision and becomes stale after
prose changes. It is disabled by default.

Review is asynchronous on a separate website. Local snapshots are ready for
review upload, and generation does not wait for human acknowledgment. The intended
hosted loop is publish review revision → periodically pull feedback → apply
eligible prose feedback → rerun affected outputs → republish. Existing
`review-apply` consumes the local feedback export and preserves its application
ledger. Use the hosted commands below to upload snapshots and review prose,
audio and panels. Local snapshot creation does not itself upload a book. `forage release` explicitly
promotes a verified local revision, independently of review-current. Later human
edits and local review revisions do not change that public-release selection;
promote a newer revision when ready. Neither command deploys a website.

State lives in `work/BOOK/production_state.json`. Exact input/settings/prompt/spec
hashes and output inventories govern reuse; a process lock excludes concurrent
runs and publication changes for the same book. Missing or corrupt outputs and
interrupted stages retry. A failed media branch preserves successful independent
branches and blocks a new snapshot. Existing successful prose edits become accepted
text revisions: their bytes are retained, assembly/criticism/alignment/selected
media refresh, and initial drafting/repair is not repeated merely because prose
changed. To explicitly rerun quality repair, change `--repair-epoch TOKEN`.
Changing source or generation settings archives superseded draft/check/group
files under `.production/draft_history/` before regeneration. A merged group is
one generation unit. Initial request/context hashes remain attached to their
original generation, so later prose edits do not recursively invalidate earlier
chapters. Cuts and plan edits are reconciled against pristine preparation data;
removed cuts remove their prior relocated kernels.

Completed full runs can use the same `review-sync --apply --republish` workflow.
The runner verifies their immutable publication, source chapters and original
plan before applying feedback, then preserves their targets, omissions and
accepted prose. New snapshots contain `full_run_inputs.json`; older full-run
workspaces also need their original `run.json` source inventory. Unchanged runs
reuse the existing revision without model calls. Changed prose refreshes the
common downstream stages; original fidelity findings remain historical evidence.
Automatic iteration/coherence repair is disabled for this refresh path: request
prose changes through review feedback, and start a new run for source/plan changes.
New full runs share the common text identity. Existing editions keep their IDs;
book-level notes on those editions are eligible when the verified snapshot's
plan and draft bytes still match locally.

Legacy drafts without runner provenance require `--adopt-existing --execute`.
Review them first: adoption verifies required nonempty prose and successful
checks against the prepared plan, records `user-adopted` provenance, and does not
pretend to know the original source/model. Missing or failed checks cannot be
adopted. Upstream preparation and downstream checks may still require generation.
Standalone stage commands continue to work; the runner detects their subsequent
changes through content inventories.

Audio uses ElevenLabs and the current work abridgment. Configure
`--audio-voice-id`, `--audio-model`, `--audio-format` and `--audio-max-chars`, or
metadata audiobook settings/environment defaults. Integrated review audio supports
MP3 (`mp3_22050_32` or `mp3_44100_32/64/96/128/192`). By default all chunks must
successfully combine via ffmpeg; combination failure fails the stage.
`--audio-chunks-only` explicitly produces a complete set of independently playable
chunks. Both entry points use the chapter boundaries, text context, settings and
per-chunk recovery described above. The runner never treats a partial chunk limit
as a complete audiobook.

Graphics adapt the full included chapter set unless `--graphic-chapters` selects
specific chapter IDs. The integrated layout is one lettered frame per page,
covering consecutive prose units throughout the selection, with a PDF and bounded
contact sheets. Storyboards use the configurable `--graphic-storyboard-model`;
images use OpenAI (`--graphic-provider openai`) with `--graphic-model`,
`--graphic-style`, `--graphic-size` and `--graphic-quality`. Frame density and
lettering use `--graphic-words-per-frame`, `--graphic-font-size` and
`--graphic-caption-height`. Edit captions or image prompts in
`work/BOOK/graphic/storyboard.json`; unchanged art is reused after caption/font
changes, and failed runs resume verified frames. Provider credentials are
`OPENAI_API_KEY` for art and the appropriate key for the storyboard text model.

`media_manifest.json` contains revision-bound audio chunk and graphic frame IDs
with confined relative paths and SHA-256 hashes. Audio timestamps are chunk-local;
unknown duration is null. `publications/REVISION/revision.json` inventories immutable
copies of selected text/review/media files. `review_current.json` and
`release_current.json` have separate atomic histories. Release promotion verifies
all snapshot bytes; failed promotion leaves the prior release intact. Historical
`books/BOOK/abridgment.*`/audio copies remain standalone compatibility deliverables,
not an implicit release promotion.

A workspace contains `books/` and writable `work/`. `--workspace` takes priority;
otherwise `FORAGE_WORKSPACE`, `FORAGE_BOOKS_DIR`/`FORAGE_WORK_DIR`, then the current
working directory provide defaults. Installed wheels carry the exact repository
prompt/spec resources and graphics/static assets, while artifacts and replay
cache stay in the workspace. `--model provider:id` and repeated
`--stage-model STAGE=provider:id` select text models; existing stage/global
environment model overrides keep their documented precedence. See `run --help`
for available settings. No paid generation or creative quality is certified by
the offline integration tests.

### Hosted review, feedback sync and public release

For older completed full runs, package the saved critic findings and repair
history without generation, then publish the returned revision:

```bash
forage prepare-review BOOK --workspace /srv/forage
forage publish-review BOOK REVISION --workspace /srv/forage
```

New full runs package this automatically. Preparation verifies saved evidence,
patch replay, current paragraph alignment, and the prior snapshot inventory;
prose and text identity remain unchanged. Republish is idempotent and retains
reviewer decisions. Subsequent feedback repairs carry the original review items
forward and publish a new response requiring its own review.

The review site runs separately from generation. Configure its writable
`FORAGE_HOSTED_ROOT`, persistent `FORAGE_REVIEW_DB`, and first-start
`FORAGE_BOOTSTRAP_ADMIN_USERNAME` / `FORAGE_BOOTSTRAP_ADMIN_PASSWORD`. Keep the database and exported
feedback outside the immutable `publications/` directories. The web-only image
serves uploads without model SDKs or Pillow. Existing baked artifacts and mounted
whole-book overlays remain supported; a current revision never falls back to an
older media target that it removed. Upload defaults are 128 MiB compressed,
512 MiB for the entire decompressed stream (including tar headers, extended
metadata and trailing data), and 10,000 files. For larger books configure positive
integer
`FORAGE_MAX_UPLOAD_BYTES`, `FORAGE_MAX_EXPANDED_BYTES` and
`FORAGE_MAX_UPLOAD_FILES` on the server; uploads remain bounded by those limits.

On the pipeline machine, set `FORAGE_REVIEW_URL` to the site's base URL and
`FORAGE_ADMIN_USERNAME` and `FORAGE_ADMIN_PASSWORD` to an administrator account
(or select variable names using `--username-env` and `--password-env`). Use a
dedicated publishing account so personal password changes do not interrupt
automation. The client signs in through the account session API. Credentials are read from the
environment and never written into revision manifests. Alternatively configure
`metadata.json` with `{"review": {"url": "https://review.example.org"}}`.
`--site` overrides configuration. Local transport uses `--local-root PATH` or
`FORAGE_REVIEW_LOCAL_ROOT`; choose exactly one transport.

```bash
# REVISION is the SHA-256 printed by a successful forage run --execute.
forage publish-review BOOK REVISION --workspace /srv/forage
forage review-pull BOOK --workspace /srv/forage
forage review-sync BOOK --workspace /srv/forage             # same free pull/plan
forage review-sync BOOK --workspace /srv/forage --apply --republish
forage publish-release BOOK REVISION --workspace /srv/forage
```

Publishing verifies the complete local inventory, uploads an immutable snapshot,
and advances only the selected hosted pointer after server verification.
`publish-review` never promotes a public release. `publish-release` is the
explicit public operation and reports confirmed hosted success; `release`
remains a separate local selection. A failed upload/promotion preserves the
previous current revision. Readers can use the public-release view/downloads
while reviewers work on a newer review revision. A book published directly as a
release can receive and export feedback immediately: unspecified current views
use review when present, otherwise release. Explicit channel/revision selections
remain strict, and this fallback never creates a review publication. Both histories
and old comment anchors survive later publication and release.

The review UI exposes prose, audio playback with chunk-local timestamp notes,
and graphic frame notes. Every new hosted comment names the revision actually
viewed. Notes retain original text/target anchors, author, timestamps and status;
changed targets appear stale and removed targets appear orphaned. Audio notes
with unknown duration accept finite nonnegative times without inventing a length.
Media comments remain available to editors but are not automatically translated
into prose edits.

Revision decisions are stored transactionally in the review database and are
included in feedback exports. Rejection queues feedback; generation continues
through `review-sync --apply --republish` (or an exported `review-apply` pass),
not inside the web server. Original anchors are retained while local ledger
bindings verify the current passage. A request is blocked if its reviewed
chapter changed before application. Production snapshots include a sanitized
`review_responses.json`, so the hosted site receives the new response even when
the model skips a request and leaves the prose unchanged. Review decisions do
not promote a public release.

`review-pull` makes no model calls. It reads the versioned full feedback feed at
`/api/books/BOOK/feedback`, atomically reconciles stable source/comment identities,
and preserves `editorial/review_apply_ledger.json`. Edits, resolved notes and
remote deletions update eligibility without deleting historical application
choices. The imported queue is separate from that ledger. Repeated identical
pulls do not duplicate notes or change their timestamps. Eligibility checks the
current local draft bytes; stale, orphaned, inactive, media and unanchored remote
notes never enter the paid prose pass.

An applied paragraph deletion remains reviewable while its recorded final
chapter still matches. Rejecting it can request restoration through the next
sync. A later chapter change requires a fresh review; decisions submitted from
a page showing a superseded pipeline finding return a conflict and preserve
the existing decision history.

`review-sync --apply` invokes the constrained review-apply stage for eligible
feedback and refreshes affected production outputs. The common production planner validates
all selected stages, settings and output bytes even when prose did not change.
A failed media run is retried; an acknowledged checkpoint alone cannot mark a
revision complete. Explicit output/settings overrides are validated and honored.
`--republish` uploads the resulting complete review revision. It requires
`--apply`; release remains a separate explicit action. Saved requested settings
retain selected outputs and narration/art options across failed runs as well as
successful ones. Override them with `--outputs` or a JSON object supplied through
`--production-options PATH`. Use repeated `--segment CHAPTER` to limit application
or choose chapters for book-level notes. Model routing environment overrides still
apply. A configured media checkpoint remains
in force after text edits and must be acknowledged using `forage run`. Existing
runs predating saved options may require explicit media settings. A failed apply
or regeneration never republishes partial work.

Before changing prose, review application saves a durable intent containing the
validated decision and expected before/after artifact hashes. Interrupted writes
resume without another model call, retaining prior ledger decisions. Apply, pull
and production recover this intent before treating feedback as stale or publishing
new output. A free production preview or direct snapshot refuses unresolved intent.
If someone edited the draft/checks/ledger in the meantime, recovery stops and
preserves those bytes plus `editorial/review_apply_pending.json` for reconciliation;
it does not overwrite the intervening edit.

For local transport, provide the full server feedback export with
`--feedback /path/to/feedback.json`, or place it at the transport's documented
`HOSTED_ROOT/BOOK/feedback.json` (the server updates this projection). A
`feedback_pending` marker blocks local pulls while that projection is unfinished
or failed; HTTP feedback still reads authoritative SQLite state. Repeat a
successful publication to refresh a failed projection. External cron can call these commands periodically; the CLI
does not install a scheduler. The same cycle continues after release:
collect feedback → pull/apply → publish review → explicitly publish a newer
release. Application decisions for unchanged feedback prevent reapplication.

### Standard results report

Every book's pipeline run produces artifacts (`plan.json`, `assembly_report.json`, `book_critic.json`) that `forage report` reads to render a uniform per-book row:

| Column | Meaning |
|---|---|
| `book` | book id |
| `chapters` | drafted / total diegetic chapters |
| `source → final` | raw word counts (source of truth vs assembled abridgment) |
| `compression (vs target)` | achieved ratio vs spec's target ratio — only shown for complete abridgments; partial books show `(partial)` because partial-draft ratios are meaningless |
| `over ceiling` | `under` / `+N%` past target × 1.2 |
| `book critic` | `ship` or `hold`, `<present>/<total>` synopsis sentences verified |

Zero LLM cost to run. Re-run any time to refresh from the on-disk artifacts.

## End-to-end example

```bash
forage split gatsby
forage summarize gatsby             # one-time, produces book_synopsis.md
forage cuts gatsby                  # one-time, produces cuts.json
forage plan gatsby                  # auto-runs classify on first call
for chapter in 001 002 003 ... ; do
  forage iterate gatsby $chapter    # drafts + critiques + regens (cuts-aware)
done
forage assemble gatsby              # produces abridgment.md + abridgment.txt
forage coherence gatsby             # structural damage critic (post-hoc)
forage book-critique gatsby         # verifies abridgment against synopsis
forage validate gatsby              # mechanical sanity checks
forage proofread gatsby             # paragraph-level alignment viewer
forage serve                        # review + comment on it in the browser
forage audiobook gatsby --dry-run   # inspect chunking before paid TTS
```

`scripts/full_pipeline.py` is a compatibility wrapper over the same runner:

```bash
.venv/bin/python -m scripts.full_pipeline gatsby              # free preview
.venv/bin/python -m scripts.full_pipeline gatsby --execute    # potentially paid
.venv/bin/python -m scripts.full_pipeline gatsby --iterate --coherence --execute
.venv/bin/python -m scripts.full_pipeline gatsby --skip-coherence-fix --execute
.venv/bin/python -m scripts.full_pipeline gatsby --coherence-fix-selected-pairs --coherence-fix-pair 001-002 --execute
```

`--resume-drafts` is accepted as a compatibility alias because verified resume is
always enabled. `--coherence-fix` explicitly selects the default repair behavior;
`--coherence-fix-all-findings` selects its default scope. Unsupported flags and
conflicting repair/pair selections fail before generation. Use `forage run` for
the full provider/media configuration surface.

## Directory structure

```
forage/
  forage/                          # core package
    artifacts.py                   # Book loader (txt/epub), artifact paths
    chapter_split.py               # regex splitter for .txt sources
    epub_reader.py                 # spine-based EPUB splitter
    compression.py                 # book-level target formula
    lean_plan.py                   # plan builder + merge-group assignment
    chapter_classifier.py          # LLM classifier (diegetic vs not)
    summarizer.py                  # ~30-sentence prose synopsis, chunked chaining
    drafter.py                     # drafter + merge-group draft + fallback
    cuts.py                        # removable-material prepass
    anthropic_batch.py             # durable Message Batches jobs and recovery
    audiobook.py                   # ElevenLabs TTS chunking + audio artifacts
    audio_timing.py                 # provider response/alignment validation
    audio_settings.py              # shared narration settings and validation
    dramatize.py                   # chapter radio-play adaptation + validation
    critics.py                     # signature critic
    coherence.py                   # structural coherence critic
    book_critic.py                 # synopsis-vs-abridgment verifier
    iterate.py                     # draft/critique/regen loop
    assemble.py                    # concatenation + budget report
    rebudget.py                    # book-level target reallocation
    validate.py                    # mechanical sanity checks
    align.py                       # per-chapter draft↔source paragraph alignment
    proofread.py                   # HTML renderer for alignments
    webapp/                        # editorial review app (forage serve)
      app.py                       # FastAPI routes: public read, reviewer write, admin publish
      store.py                     # read-only artifact view + SQLite comment queue
      auth.py                      # roles, session configuration, lockout, proxy awareness
      accounts.py                  # password hashes, user management and revocable sessions
      static/                      # single-page client (no build step)
    dialogue_split.py              # post-hoc dialogue paragraph splitter
    llm.py                         # provider-agnostic LLM client + routing
    prompts.py                     # prompt template loader
    json_parse.py                  # robust LLM-JSON parsing
    motif_ledger.py                # running motif state across segments
    cli.py                         # typer CLI
  prompts/                         # Jinja2 + YAML-frontmatter prompts
    draft_lean.md                  # spec-as-prompt drafter (lean, cuts-aware)
    critic_signature.md            # adversarial signature critic (cuts-aware)
    critic_coherence.md            # structural damage critic (cuts-aware)
    critic_book.md                 # synopsis-vs-abridgment verifier
    classify_chapters.md           # chapter classifier
    summarize_synopsis.md          # single-call / partial synopsis
    summarize_merge.md             # merge N partial synopses into one
    prepass_cuts.md                # removable-material prepass
    align.md                       # paragraph-level draft↔source alignment
    draft_segment.md               # legacy tier-based drafter
    prepass.md                     # legacy LLM plan builder
    prime.md                       # legacy example-signature seed
    reconsider_segment.md          # per-segment signature re-id
  scripts/
    full_pipeline.py               # single-book end-to-end runner
    lean_iterate_first_n.py        # multi-book sweep: first N chapters each
    check_review_app.py            # units + api + browser check for forage serve
    package_review_artifacts.py    # trim work/ to the deploy payload
    publish_review_book.py         # publish one book overlay to Fly without redeploy
  Dockerfile                       # review app image (artifacts baked in)
  fly.toml                         # Fly.io service, volume, health check
  spec/
    ABRIDGMENT_SPEC.md             # canonical design doc (also fed to drafter)
  books/                           # source inputs + published deliverables
    <book>/
      <book>.txt | <book>.epub     # source
      metadata.json                # {title, author, genre}
      split_config.json            # optional per-book splitter override
      abridgment.md                # (published) assembled abridgment
      abridgment.txt               # (published) UTF-8 plain-text abridgment
      audiobook.mp3                # (published) combined audiobook, when generated
      proofread.html               # (published) alignment viewer
  work/                            # generated output
    <book>/
      chapters.json                # structural manifest
      chapters/NNN.md              # split chapter sources
      chapter_classifications.json # LLM verdicts per candidate
      plan.json                    # lean plan with targets + merge groups
      book_synopsis.md             # ~30-sentence prose ground-truth synopsis
      cuts.json                    # removable-material inventory
      segments/
        NNN.md                     # final draft (latest iteration)
        NNN.iterK.md               # per-iteration snapshots
        NNN.critic_signature.json  # latest chapter critic findings
        NNN.iterK.critic.json      # per-iteration critic snapshots
        gNNN.md                    # merged-group raw output (before split)
      alignments/NNN.json          # per-chapter paragraph alignments (for proofread)
      abridgment.md                # assembled internal markdown-ish output
      abridgment.txt               # UTF-8 plain-text final output
      assembly_report.json         # budget stats, overage, segment tallies
      book_critic.json             # per-synopsis-sentence verdicts
      coherence_report.json        # structural coherence findings
      audiobook/
        chunks/<chunk-id>.txt      # chapter-based or sequential narration text
        audio/<chunk-id>.mp3       # per-request ElevenLabs audio
        audiobook_manifest.json    # chapter/request/audio/timing provenance and progress
        audiobook.mp3              # combined audio when ffmpeg is available
      radio_play/chapters/
        NNN.json                   # dramatic script, speakers, directions, provenance
        NNN.txt                    # readable script export (unspoken cues labelled)
      proofread.html               # self-contained alignment viewer
      editorial/edits.json         # published review queue (from forage serve)
      editorial/review_apply_ledger.json
                                   # applied/skipped human feedback ledger
      llm_calls.jsonl              # every LLM call this book issued
    .replay_cache/                 # memoized LLM responses — tracked in git so
                                   # collaborators get deterministic replay
  CLAUDE.md                        # project rules for Claude Code
  pyproject.toml
```

## Model-routing summary

Defaults verified on 2026-09-29 against the [Claude model catalog](https://platform.claude.com/docs/en/models/overview) and [OpenAI model guidance](https://developers.openai.com/api/docs/guides/latest-model). The upgrade preserves stage roles, prompts, chunk budgets, and API endpoints. The review-apply prompt omits `temperature`, which the new reasoning models do not support at non-default values. Sonnet 5.5 now uses adaptive thinking by default; output limits include thinking tokens. Quality, latency, and cost observations from earlier runs are not benchmarks of these models.

Existing `.env` overrides still take precedence and must be updated separately. Model changes produce new replay-cache keys; existing drafts, alignments, and cached stage artifacts are not regenerated by changing defaults.

| Stage | Env var | Default | Why |
|---|---|---|---|
| `draft` / `regen` | `FORAGE_DRAFT_MODEL`, `FORAGE_REGEN_MODEL` | `anthropic:claude-opus-5-5` | Drafting and revision with `max` adaptive-thinking effort |
| `draft` fallback | `FORAGE_DRAFT_FALLBACK_MODEL` | `openai:gpt-6-astra` from Anthropic; `anthropic:claude-sonnet-5-5` from OpenAI | Cross-provider retry on exceptions or OpenAI `content_filter` |
| `coherence` | `FORAGE_COHERENCE_MODEL` | `anthropic:claude-sonnet-5-5` | Adjacent-chapter continuity review |
| `coherence-fix` | `FORAGE_COHERENCE_FIX_MODEL` | `anthropic:claude-sonnet-5-5` | Constrained adjacent-pair repairs with Anthropic as the primary provider |
| `coherence-fix` fallback | `FORAGE_COHERENCE_FIX_FALLBACK_MODEL` | `openai:gpt-6-astra` | Automatic retry when Anthropic API calls fail during repair |
| `review-apply` | `FORAGE_REVIEW_APPLY_MODEL` | `anthropic:claude-sonnet-5-5` | Minimal source-backed incorporation of published human review feedback |
| `critic:signature` | `FORAGE_CRITIC_MODEL` | `anthropic:claude-opus-5-5`; example env selects Sonnet 5.5 | Signature and voice preservation review |
| `critic:book` | `FORAGE_CRITIC_MODEL` | `anthropic:claude-sonnet-5-5` | Synopsis preservation review |
| `classify` | `FORAGE_CLASSIFY_MODEL` | `anthropic:claude-sonnet-5-5` (prompt default) | Cheap content-aware classification |
| `summarize` | `FORAGE_SUMMARIZE_MODEL` | `openai:gpt-6-astra` | Long-context synopsis generation |
| `cuts` | `FORAGE_CUTS_MODEL` | `openai:gpt-6-astra` | Removable-material inventory |
| `align` (`proofread`) | `FORAGE_ALIGN_MODEL` | `anthropic:claude-sonnet-5-5` | Source/draft paragraph alignment |
| Legacy `prime` / `prepass` / `reconsider` | `FORAGE_PRIME_MODEL`, `FORAGE_PREPASS_MODEL`, `FORAGE_RECONSIDER_MODEL` | `anthropic:claude-opus-5-5` | Signature discovery and revision |

## Known limitations

- **Budget pressure is structural.** GPT-5 has a preferred compression ratio around 1.2–2× on short inputs. Merge groups alleviate this by giving the drafter bigger combined inputs (3× compression comes naturally). Long-input mode (e.g., whole-book single-shot) swings the other way — GPT-5 over-compresses into summarize-mode.
- **Per-book role classification is coarse.** The lean plan treats every diegetic chapter the same — no per-role (signature/narrative/digressive) compression differentiation. Uniform novels are fine; uneven ones (Moby Dick's narrative vs cetology chapters) don't get the spec-recommended role-specific ratios.
- **Regen whack-a-mole on voice-dense books.** When the regen drafter touches neighboring sentences to integrate a restored passage, it can paraphrase away other signature material — the critic flags those newly-flattened passages in the next round. Visible on Henry Adams's *Education* and similar voice-heavy books. The budget-neutral regen instruction helps but doesn't eliminate the pattern.
- **Content-filter fallback changes the drafter model mid-run.** Books that trip OpenAI's content filter (Moby Dick's Loomings, Uncle Tom's Cabin in places) fall back to Sonnet for that draft. Sonnet compresses differently than GPT-5, so merge groups that fallback can produce less aggressive compression than groups that stay on GPT-5.

## Design documents

- [`spec/ABRIDGMENT_SPEC.md`](spec/ABRIDGMENT_SPEC.md) — the canonical spec that the drafter reads as prompt context and that the pipeline implements.
- [`CLAUDE.md`](CLAUDE.md) — project rules for Claude Code assistants (the approval gate for live LLM calls, etc.).
