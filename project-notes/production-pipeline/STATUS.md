# Current Status

## Current Stage

[Fixed-target prompt caching implemented and verified offline — 2026-11-11]
New full-run journals and standalone fixed-target chapter generation now share
the book metadata, preservation plan and numbered central source as one cached
prefix across drafting, revision, fidelity review and repair. Current drafts,
neighboring documents, measurements, findings and repair history stay in the tail.
The common system instruction permits cross-stage reuse; each stage's original
editorial instructions remain verbatim in its task-specific tail.

Preservation planning completes the first required unit before parallel fan-out,
without an extra warm-up call. The existing 5m default and optional 1h TTL apply.
`calls/request_layout.json` freezes the layout, and each started request records
it for recovery. Existing journals retain legacy request identities and pending
batches; a missing marker can be reconstructed from recorded calls. Inconsistent
layout records fail before provider construction. The full-run manifest exposes
`chapter_cache`.

Verification: **524 offline tests passed**, including 22 new caching/recovery
cases, the existing editorial/reconciliation suites and installed-wheel checks.
The 35 TestClient deprecation warnings are pre-existing. A network-disabled
preflight checked **628 saved requests** from all four books: complete evidence
survives, legacy rendering matches the baseline, and all four stages share the
same prefix for the 48 chapters with full-run records. The remaining 57 chapters
have review/repair records. Evidence, task-only diffs and logs are under
`/mnt/data/tmp/forage-prompt-caching-20261111/`; see the appended audit.
No paid generation was performed. Live cache-hit rates, cost savings and model
behavior under the new layout remain unmeasured. The published review editions
below are unchanged.

[Three-book critic refresh inspected and published for review — 2026-11-11]
The approved Education, Secret Adversary and Uncle Tom run is complete and its
inspected snapshots are now on the human review website.
All **266 calls settled for $85.907914**, no pending reservations, within the
shared $200 / 600-call cap. All 96 chapters received fresh reviews carrying 175
prior findings and 1,174 historical adjudications. Each book completed the two
allowed repair rounds and stopped at `round_limit`.

| Book | Changed chapters | Must-fix flags before → after | Whole-book verdict | Words / target |
| --- | ---: | ---: | --- | --- |
| Education | 4 | 9 → 3 | ship (was hold) | 72,976 / 72,200 |
| Secret Adversary | 5 | 10 → 1 | ship | 41,165 / 40,600 |
| Uncle Tom | 6 | 6 → 1 | ship | 82,953 / 80,400 |

All 18 replacements in 15 chapters were read against source/context and the final
text diffs. No introduced material problem was found. Every final chapter exactly
reconstructs from the recorded patches. All 288 saved review reports, immutable
snapshots, installed outputs, repair histories and packages verify. Original
workspaces are unchanged. Final critics preserve 556 repair requirements and one
previously superseded requirement; no protected text is missing and no repair
regression or uncertain preservation check remains. Adversary's accepted website
edit, receipt ledger, public response history and checkpoint artifacts are intact.

The final critics accepted all 37 new repairer rejections: 36 dismissed findings
and one retained nonblocking tradeoff. Education's whole-book critic explicitly
accepted the repairer's objection to inserting the 1893 gold-standard material,
changing `hold` to `ship`. Its chapter-level version of that concern remains
unreconciled with the whole-book resolution. Two other Education flags concern
Boutwell's introduction and an older Herbert passage; Adversary retains a
geographic-context question; Uncle Tom retains a verified pre-existing heading
metadata gap. All books remain `needs_review` for flags and word targets.

One validation recovery was required. Adversary 018 exhausted the default two
attempts (truncation, then a wrong paragraph citation). An isolated implementation
copy exposed the existing three-attempt option for that initial review only;
all evidence checks, prompts, budget and literary-round limits remained intact.
Eleven offline tests passed; preflight replayed 32 saved responses and isolated
one new correction ($0.382990). Both original failed responses and the initial
execution failure remain recorded. The repository pipeline and original runner
were unchanged. Intermediate stale-context claims in Education were verified
against the actual prompts and corrected in the final review, although the
cross-chapter resolution gap remains.

Report: `work/_repair_runs/2026-11-10-three-book-critic-refresh/REPORT.md`.
Detailed comparisons, diffs, inspection notes and limitations are in that run's
`comparisons/`; recovery evidence is in `recovery/`. Exact new revisions appear
in the report and `comparison-summary.json`. No new website feedback was applied.
On the user's subsequent request, the three revisions were published on
2026-11-11 and verified by 12:35 UTC:

- [Education](https://forage-review.fly.dev/b/education)
- [The Secret Adversary](https://forage-review.fly.dev/b/secret_adversary)
- [Uncle Tom's Cabin](https://forage-review.fly.dev/b/uncle_toms_cabin)

All 96 hosted chapters and all three reading downloads match their snapshots.
Eleven existing human comments remain available with their original decisions;
887 prior comment records across nine historical revisions retain their content,
anchors and review history. All 317 current pipeline review items are available,
including the outstanding flags above. Release pointers and Gatsby are unchanged.
Publication made no paid model calls and the admin session was closed. Evidence
is retained in the run's `publication/` directory.

[Gatsby updated feedback loop verified and published for review — 2026-11-10]
The standard `--continue-review --refresh-reviews` run completed after one of
the two allowed repair rounds. **30 calls settled for $12.296318**, with no pending
reservations, within the approved $50 / 150-call cap. All nine chapters received
fresh critiques with their prior findings and verified repair history.

The three previous must-fix findings are resolved: chapters 002 and 009 were
repaired; chapter 008's proposal was rejected with evidence and that rejection
was explicitly accepted by the next critic. A reopened chapter 004 finding was
also repaired and independently cleared. Only chapters 002, 004 and 009 changed.
Final reports contain **zero must-fix findings**, zero missing protected passages,
zero repair regressions and zero uncertain repair checks. Both whole-book
assessments returned `ship`; closure stopped as `resolved` without a second round.

The local result remains `needs_review` solely for `word_targets`: 26,871 words
against 26,100 (+47 words from the baseline). Three optional should-improve
findings remain. New local revision:
`7b21dc314120909e9b89f287509866870fd201ecf5df787db69b5aabf1a350ba`.
Original revision `d5ff25df32d88a4194830ddb42d42237dcc9b93429dab2a01aa5fc835ecf2881`
and all 514 recorded source-workspace files are unchanged. Snapshot, installed
outputs, review package, full history lineage and implementation hashes verify.

Artifacts: `work/_repair_runs/2026-11-10-gatsby-critic-refresh/REPORT.md`,
`comparison.json`, `prose_changes.diff`, `run.json`, and the paid-call journal.
The audit records four successful bounded response corrections and live coverage
limits. The 452 passing offline tests remain the evidence for rare routing,
duplicate, collision and no-op cases not encountered in this run. No production
code changed during execution, and no website feedback was applied. On the user's
subsequent explicit request, revision `7b21dc314120909e9b89f287509866870fd201ecf5df787db69b5aabf1a350ba`
was published to https://forage-review.fly.dev/b/gatsby at 22:34 UTC. All nine hosted
chapters and the reading download match the new snapshot. Seven human notes and
86 existing comment records across the two prior hosted revisions retain their
content and review-decision history. All 40 current pipeline review items are
available. The release pointer is unchanged. Publication evidence is in the run's
`publication/` directory; publication made no paid model calls.

[Critic incorporation validation defects fixed — 2026-11-10]
All three findings from the independent code review are fixed. Duplicate grouping
now checks the target's actual paragraph against the chapter citation; identical
replacement text fails generation validation and uses bounded correction; routed
book finding IDs receive deterministic unused suffixes on collision while chapter
IDs and history links are retained. Historical repair replay is unchanged.

Verification: **446 offline tests passed**, including 16 new regression cases,
with 35 existing TestClient deprecation warnings. The four saved editions also
passed read-only source, snapshot, review-context and repair-history checks for
all 105 chapters. Logs, baseline verification and the task-only diff are under
`/mnt/data/tmp/forage-critic-fixes-20261110/`. [The audit](AUDIT.md) records the temporary
test-launcher correction needed for the spawned-process test. The fixes are
exposed and verified offline; no paid generation, publication or deployment was
performed, and no literary quality outcome is claimed from these tests.

[Shared repair evidence and disposition update — 2026-11-09]
The user approved updating the pipeline before another paid repair run. Fresh
full runs and completed-edition continuations now use the same expanded review
contract: located downstream context, whole-book target reconsideration after
repairer objections, explicit duplicate grouping with all claims/evidence kept,
and evidenced accounting for every previous finding and rejected/uncertain
adjudication. The next review also receives prior critic dispositions. Uncertain
repairers can request known source/revision documents or suggest an exact quoted
retained target. A no-edit round is independently reassessed before an identical
attempt stops; existing round, call and spending limits remain in force.

Offline regressions reproduce an Education-shaped chronology failure: the
1892 chapter remains untouched, the 1893 source and 1905 dependent passage reach
the repairer, its objection survives, and a standard second round repairs the
later chapter. Tests also cover duplicate preservation, missing/ambiguous
evidence, invalid context requests, explicit dismissals, recurring IDs, fresh-run
wiring, interruption recovery, and immutable publication compatibility.
Full verification passed **430 offline tests** (35 existing TestClient
deprecation warnings), recorded in
`/mnt/data/tmp/forage-pipeline-20261109/verified-tests.log`.
Read-only verification of the actual four published editions succeeded for all
105 chapters: source/preparation/review context and repair history still match
their immutable baselines. No migration or manual book edits are needed.

The implementation is exposed in the standard pipeline and verified offline;
model behavior on a new paid round remains unmeasured. No paid calls, book
regeneration or website publication were performed for this code update. The
published revisions and outstanding quality findings below still apply.

[Approved repairs completed and all four review editions published — 2026-11-09]
The requested two repair rounds per book are complete. All 505 paid requests are
settled: **$140.18248 total**, no pending charges or reservations, within the
approved $200 cap. Gatsby, Education and Uncle Tom used the shared full-run
continuation stages; Secret Adversary used the authorized one-off with its
accepted reviewer passage preserved. No manual prose corrections were applied.
Original workspaces are unchanged. Final editions differ in 64 of 105 chapters.

All four are live on the review channel at https://forage-review.fly.dev:

| Book | Review revision | Remaining must-fix flags | Whole-book verdict | Words / target |
| --- | --- | ---: | --- | ---: |
| Gatsby | `d5ff25df32d88a4194830ddb42d42237dcc9b93429dab2a01aa5fc835ecf2881` | 3 | ship | 26,824 / 26,100 |
| Education | `26afc5cafc721e629cd506c6b133ddc2f03ea2e4e27a546aa8e7e9fb06554cfb` | 9 | hold | 72,920 / 72,200 |
| Uncle Tom | `692b51e6c9cb9176ce5c6274ba28c9311a9be2355ac88bee6ca6185cd4fb99fc` | 6 | ship | 82,862 / 80,400 |
| Secret Adversary | `f5fe654be93314277ff2690636ebca3dcbff6ec7b03e694f0c9edb50edac62b5` | 10 | ship | 41,123 / 40,600 |

Every book stopped at its round limit and remains `needs_review`; execution
completion is not editorial approval. All four report zero missing protected
passages, repair regressions, uncertain repair checks or unclassified findings.
All rounds completed without invalid-repair failures. No further paid work is
running or authorized by this bounded request.

The publication follow-up initially stopped because its verification incorrectly
expected obsolete pipeline notes in the current edition's feedback list. Those
records were retained in SQLite and belong to older editions. The corrected
check verifies human feedback in the current view and all historical records
against the database backup. All 657 existing comments and five review decisions
are intact; 311 current pipeline review items were published. Exact text for all
105 hosted chapters and all four reading downloads matches the verified snapshots.
Existing release pointers are unchanged. Live Gatsby red-line/search/mobile and
dialogue-warning regression checks pass. Website code remains Fly v32.

Final result: `work/_repair_runs/2026-11-08-material-findings/verified_results.json`.
Completion: `completion_followup.json` beside it (`verified_and_published`).
Publication evidence: `/mnt/data/tmp/forage-clarity-20261108/publication/`.
Database backup: `/data/backups/repair-publication-20261108/review.db`.

[Secret Adversary reviewer-history checkpoint repaired; run resumed — 2026-11-09 UTC]
The one-off stopped before chapter 2 assessment because its accepted hospital
anecdote was absent from the older automated repair lineage. The one-off runner
now records that existing reviewer transition as a baseline checkpoint: the
review receipt's before/after hashes must match, its exact patch must reproduce
the complete current chapter, and every previous repair guard must survive.
No new critic finding or adjudication is fabricated and no chapter prose changes
during this bookkeeping step. The checkpoint is included in the final snapshot
and discovered by the normal history loader before new repair rounds.

Five offline one-off tests pass, including a real prior repair followed by a
reviewer edit, preserved old guards, replay, and rejection of unrecorded text.
On actual inputs, all 28 completed initial reviews reuse their exact saved
requests; only previously blocked chapter 2 needs its first assessment. The
runner resumed with the same approved $200 cap. Gatsby, Education and Uncle Tom
remain on unchanged standard stages. Existing batch requests were resumed;
recorded charges at restart were $41.230904 with $7.498535 reserved for outstanding
requests. Book completion and review publication are still pending. The completion
follow-up was restarted with the new runner PID, recorded in its process JSON.

[Automation constraint confirmed — 2026-11-08]
The user requires Gatsby, Education and Uncle Tom corrections to use the same
stages as fully automated abridgment, with no ad-hoc editorial work. All three
current jobs call `full_run.run_book(..., continue_review=True)`, whose verified
continuation invokes the same `fidelity_closure.close_review` and `full_run.finish`
used by a fresh full run. General fixes belong in shared code/prompts; do not
introduce manual prose edits, book-specific repair prompts, manually injected findings or
custom preservation overrides for these three books. The temporary launcher
coordinates copies, budget, concurrency and recovery; it does not adjudicate or
author their corrections. Secret Adversary retains its explicitly authorized
one-off handling to preserve the accepted reviewer edit. Verification evidence:
`work/_repair_runs/2026-11-08-material-findings/pipeline_path_verification.json`.

[Source-aware dialogue lint deployed — 2026-11-08]
Fly **v32** removes the false dialogue warning on Gatsby chapter 2, abridged
paragraph 40. The old verb list missed surviving “interposed Tom” / “she urged”
tags and counted “said” inside quoted speech as source attribution. The checker
now distinguishes quoted speech from narration, requires source-relative removal
of narration, anchors the flag on the changed paragraph, and describes an advisory
check with one-based paragraph numbers. Ambiguous quotation boundaries are skipped.
Tests: 117 passed, one environment-dependent skip. The exact deployment image
also passed the Gatsby regression and a genuine lost-action-beat control.

Local/live browser checks and all 154 public chapter text hashes passed; no
publication pointers or existing review records changed. Backup:
`/data/backups/dialogue-lint-20261108/review.db`. Release evidence:
`/mnt/data/tmp/forage-dialogue-release-20261108/`. Immutable image:
`registry.fly.io/forage-review@sha256:2496f665b045fe90e8886be7c1060f9054df1c5975c2d16d7e4035a7627a213a`.

[Review display deployed; approved four-book repair run in progress — 2026-11-08]
Fly **v31** is live at https://forage-review.fly.dev. Fully omitted source
paragraphs now appear inline with sentence deletion marks. Live Gatsby chapter 2
source paragraph 28 shows both train-car sentences in red immediately before
source paragraph 29. Source links, search, desktop/mobile rendering and the
clean reading view were verified. The image also includes the prepared typography
presentation for section breaks and lineated/literal text.

The deployment extends the previous v30 image with exactly eight display-related
files; unrelated pipeline/audio changes were not deployed. All six books and
154 chapters retain their source/draft text and publication pointers. All 657
comments, five revision decisions, three accounts, two terms receipts and 1,012
stored artifact files were preserved; database integrity is `ok`. Backup:
`/data/backups/redline-20261108/review.db`. Release evidence and screenshots:
`/mnt/data/tmp/forage-redline-release-20261108/`. Immutable image:
`registry.fly.io/forage-review@sha256:10f2573efec57325eb4aafc1e17f36617fbdd21d9813fb364446bbe3843c4e68`.

User requested critic-findings continuation for Education, Uncle Tom and Gatsby,
and a one-off for Secret Adversary. Verified isolated copies and a resumable
executor are prepared at `work/_repair_runs/2026-11-08-material-findings/` and
`/mnt/data/tmp/forage-clarity-20261108/run_updates.py`. The one-off starts from
Secret Adversary's current reviewer-edited edition, explicitly protects its
accepted hospital-anecdote passage, and carries reviewer response history forward.
Two offline executor tests passed. Estimate: $110–$180 additional, batch mode,
at most two repair rounds, shared $200/800-call cap. **User approved the $200 cap;
the run has started.** Approval is recorded in the run's `plan.json`; progress
and usage are in `execution.json`, `run.log` and the durable `calls/` journal.
Original workspaces are retained unchanged.

A detached completion follow-up is waiting for all four results at
`/mnt/data/tmp/forage-clarity-20261108/finish_when_ready.py`. It verifies the
finished snapshot inventories, chapter coverage, accepted reviewer passage,
original input inventories and shared budget, then backs up the review database,
publishes only the review channel, and verifies every hosted chapter, reading
download and review item while preserving existing feedback and release pointers.
Incomplete runs or failed checks stop with `needs_followup`; there are no extra
paid calls in this follow-up. Four offline completion tests passed. Its durable
status is `work/_repair_runs/2026-11-08-material-findings/completion_followup.json`;
measured results are in `verified_results.json` alongside it. Current runner and
follow-up PIDs are recorded in
`/mnt/data/tmp/forage-clarity-20261108/completion-followup-process.json`.

Live Gatsby reassessment exposed an additional routing bypass: source-supported
setup/dialogue gaps were labeled literary losses because readers might imagine
an offstage premise. Reader-facing `should_improve` findings now enter independent
adjudication regardless of that label. Coherent literary tradeoffs and voice-only
suggestions remain optional. Existing assessment responses are reused; the shared
$200 cap and two-round limit are unchanged. Focused policy/repair tests: 88 passed.

[Material review findings and inline paragraph deletions implemented locally — 2026-11-08]
New chapter findings classify reader impact independently of reported priority.
Reader confusion, meaning changes, and uncertain material impact enter the
existing independently adjudicated repair loop even when labeled `should_improve`
or `tradeoff`. Optional literary restorations remain nonblocking. Selection,
repair candidates, final checks and readiness share this policy. Legacy lower
priority findings are reassessed under a new label, with explicit evidence-backed
dispositions for every prior finding. Existing call/cost and repair-round caps
remain in force; missing classifications cannot produce a ready verdict.

Fully cut source paragraphs now appear in the neighboring source comparison,
with every sentence red-lined, in both the website renderer and static proofread
output. Cuts appear once even beside split mappings, retain their source numbers,
and remain searchable and directly linkable. The raw alignment and `unused`
provenance remain unchanged. Published review baseline verification now respects
the package's recorded typography version so new advisories do not invalidate
older editions.

Gatsby diagnosis: the separate-train-car passage is **source paragraph 28**
(`chapters/002.md:122`); source paragraph 29 describes the platform and taxi.
Paragraph 28 survives `two_pass/002/initial.md:55` but is absent from the shortening
revision and every later draft. The alignment correctly leaves it unused; the
old viewer hid it in the final cut-material disclosure. The updated renderer
shows its two deleted sentences before source paragraph 29, beside abridged
paragraph 27. The published snapshot and repair-history baseline both verified.
Evidence: `/mnt/data/tmp/forage-clarity-20261108/diagnosis.json` and `redline.png`.

Verification: **351 targeted tests passed**, including real Chromium checks of
deletion styling, visibility, search, source links and mobile rendering; syntax,
compile and diff checks passed. No paid model calls, book regeneration, publication
changes, hosted deployment, commits or pushes occurred. Exposed locally; model
classification quality on a fresh real run and hosted behavior are not yet verified.

[Lightweight typography support implemented locally — 2026-11-08]
Added a secondary **33-word** instruction to the seven text drafting/editing
prompts; no new planning fields, review axes, calls, or repair rounds. Source
inventories are recorded before drafting and kept outside the prompts. Local
validation identifies section breaks, omission marks, concealed initials,
linked notes, lineated material, and unusual visual blocks. Unique surviving
source wording supports missing-mark advisories; ambiguous/deleted contexts
remain explicitly unassessed. These advisories do not affect acceptance gates.

`forage validate` exposes the findings; full-run publication groups them into
at most one `review`-priority item per chapter. EPUB ingestion retains explicit
rules, line breaks, and preformatted text. Reading/review/proofreading views
render section rules distinctly and retain lineated/literal layout, including
conservative treatment of marks beside verse. Existing prose and paragraph
anchors stay unchanged. Elaborate visual passages remain editorial review cases.

Verification: **278 targeted tests passed**, JavaScript syntax and diff checks
passed. Read-only analysis of the four Opus editions yielded 11 advisories:
Gatsby 5 (likely missing section breaks), Uncle Tom 5 (note connections),
Education 1 (shaped Latin mock epitaph), Secret Adversary 0. These are review
candidates, not confirmed defects. Four current immutable snapshots verified.
Evidence: `/mnt/data/tmp/forage-typography-20261108/offline-probe.json`.
No paid calls, book edits, publication changes, or hosted deployment occurred.

[Review-feedback pattern analysis complete — 2026-11-02]
All 13 actionable Secret Adversary/Education requests were compared with source,
first draft, second pass, repair history, preservation plans and final critic
findings. The recurring failure is deletion of supporting relationships while
retaining the event, conclusion or distinctive wording: reference/attribution,
premise/consequence, qualification/viewpoint, thematic connection and contrast.
Supporting material was present in the first draft for **9/13** requests and
lost later; **2** of those losses occurred in repair passes. **7/13** correspond
to final critic findings already reported (6 `should_improve`, 1 `tradeoff`).
The issue includes severity/selection and checking cut consequences, not just
failure to detect omissions. The other four cases already lack the selected
supporting material in the first draft; the violence case also has an earlier
partial loss. These are selected early-chapter examples, not a measured overall
pipeline failure rate.

Recommended implementation: generalize existing evidence-backed dependencies to
same-chapter relations; require current-text evidence for their survival after
cuts; route independently confirmed reference/meaning breaks into bounded repair;
add explicit argument/theme obligations alongside event coverage; and use these
13 cases with coherent-cut controls and held-out passages for evaluation. Current
prompts already request most of this in prose, and blocking closure already
prohibits unrelated cuts, so repeating reminders or making every omission a
blocker would not address the identified gaps. No implementation or paid run
was performed. Per-case evidence, stage traces, matched findings, caveats and
recommendations: `feedback-analysis-2026-11-02.json` in this project directory.

[Secret Adversary and Education feedback pulled — 2026-11-02]
Latest hosted feedback was reconciled into the original
`work/_full_runs/2026-10-20-opus55/` workspace. Both hosted review revisions match
the local review pointers. Secret Adversary has **5 actionable requests**:
two new paragraph notes in segment 003 and three requested revisions to existing
pipeline findings in 006. Education has **8 actionable new notes**, across
segments 003 (1), 004 (2), 005 (3), 006 (1) and 008 (1). All 13 requests match
current local prose; none is blocked. Other records are inactive for automated
application (211 Secret Adversary; 240 Education). The import's large changed
record counts also include refreshed feedback metadata, not just new notes.

Each book's `editorial/feedback_import.json` and `editorial/imported_edits.json`
are current. Drafts, application ledgers, production state and review pointers
verify unchanged. No feedback was applied or republished and no paid call was
made. Backups, pull reports, pending plans and change records are in
`/mnt/data/tmp/forage-feedback-pull-20261102/`; `summary.json` records the result.

[Latest Uncle Tom and Gatsby editions published for feedback — 2026-11-01]
Both verified full-run editions are live in the hosted **review** channel:
- Uncle Tom: https://forage-review.fly.dev/b/uncle_toms_cabin — revision
  `5d9541033e946e3a211aa846936a36f41d784bea16fd7abe39d00b54ded456da`;
  all 39 chapters and 146 pipeline review items verified, including the repaired
  Loker bridge in 038.
- Gatsby: https://forage-review.fly.dev/b/gatsby — revision
  `81bdeef51e623230ac8f4e33917dce216f5bcbb1194fda6168a4eeac9c72ba44`;
  all 9 chapters and 45 pipeline review items verified.

Publication used the existing authenticated immutable-snapshot upload/promotion
workflow. All 48 hosted chapter texts match their local snapshot alignments;
both downloadable reading editions match the verified local exports byte for
byte. Feedback feeds and book pages respond successfully. The site is healthy
with six books. Release pointers remain unchanged; no app deployment, generation
or paid API call occurred. The publishing session was signed out after checks.
Publication confirmations, before/after pointers, feedback feeds, archives and
verification: `/mnt/data/tmp/forage-hosted-books-20261101/publication.json` and
adjacent evidence files. Existing word-target and editorial concerns remain
available for reviewer feedback.

[Whole-book Uncle Tom continuation completed; Loker setup repaired — 2026-11-01]
The approved continuation completed after **one** of two allowed rounds
(`closure_004`). The live whole-book critic routed both Loker findings (synopsis
13/14) into chapter **038**, citing omitted **018.source**. Independent
adjudication confirmed both and added a single 66-word bridge: the rocky stand,
George's shot, the Quaker's push, Marks's desertion, and the fugitives carrying
Loker to the farmhouse for care. No other chapter changed prose. Six chapter
reviews were refreshed and 33 reused. The chapter critic confirmed the bridge
against the source; the subsequent whole-book critic marked both findings
`present`, supplied resolution evidence, and returned **ship**. The loop stopped
`resolved` without spending the second round.

Actual additional cost: **$3.884522**, below the $5–10 estimate and $15 additional
cap. Cumulative cost: **$128.705113**, below the enforced $139.82 total cap.
Ten new responses in six batches, all settled and ended; 482 total responses,
zero unsettled reserve. The worker ran 19:07:52–19:20:20 UTC and exited 2 for
`needs_review`: execution completed, while **word_targets** remains the only
quality-blocker category. The book now has **82,481 / 80,400 words** (2,081 over;
5/39 chapter targets exact), zero must-fix findings, zero repair regressions,
zero unresolved semantic repair checks and 51 lower-priority suggestions.

Verification passed for the new and all three earlier Uncle Tom snapshots,
49 original input hashes, all 117 pinned runtime/resource files, 39 current
source/draft alignments and review contexts, and all 287 protected passages.
Gatsby's before/after inventory is unchanged. The licensed local reading export
was refreshed at `work/_full_runs/2026-10-31-batch-uncle_toms_cabin/reading-edition.txt`.
New review revision:
`5d9541033e946e3a211aa846936a36f41d784bea16fd7abe39d00b54ded456da`.
Pinned runtime: `implementation-review-003/`; command, execution, before-state,
verification and export evidence: `review-continuation-003/` in that workspace.
Repeatable operations scripts: `/mnt/data/tmp/forage-book-continuation-20261101/`.
The whole-book routing correction now has live-generation verification. No
hosted publication, deployment, extra repair round, commit or push occurred.

[Whole-book findings integrated into repair; offline verification complete — 2026-11-01]
The new closure path assesses the whole book before selecting each bounded round,
routes material findings to retained chapters with exact current evidence and
omitted source context, and rechecks the whole book after repairs. Prior book
blockers cannot silently disappear: clearing them needs current retained evidence
and an explanation. Chapter and book findings share the same round and spending
caps; unresolved or unrouteable book concerns prevent `resolved`. Confirmed
source-backed bridges use the existing repair guards, independent chapter
reviews, historical replay and publication path. The final matching book report
is reused during packaging. Regression coverage includes the Loker-style missing
setup with initially clear chapter reviews and continuation of an existing hold.
Fresh assessments replace prior injected candidates without deleting independent
chapter findings. Continuations reserve assessment-only round labels as well as
repair labels, preventing baseline input overwrite after a round-limit hold.

Verification: **396** broader regression tests passed, including recovery,
packaging and installed distribution. After the final origin-validation and
continuation edge-case corrections, **145** focused tests passed. Compilation,
CLI help and `git diff --check` pass. The real saved Uncle Tom findings 13/14,
with explicit offline test routing targets, both enter chapter **038**'s repair
queue with omitted **018.source** in context, despite zero chapter blockers.
This probe supplies routing targets to test the adapter; it does not claim a
live critic generated those targets or that the book prose is repaired.
Both editions pass continuation preflight, all five immutable snapshots verify,
and before/after inventories confirm all **5,050** workspace files unchanged.
Evidence: `/mnt/data/tmp/forage-whole-book-feedback-20261101/verification.json`,
`routed-loker-findings.json`, and the repeatable `verify_saved_books.py` there.
The correction passes functional, structural and forward-impact audit for the
code-change scope; state is **exposed**, not live-generation or release verified.
No paid calls or saved book edits were made. Loker continuity and the recorded
word-target misses remain in the saved edition until further editorial work.

[Second Uncle Tom continuation completed and verified — 2026-11-01]
The approved continuation used the corrected guards and resolved the remaining
chapter-level blockers after **one** round (`closure_003`), stopping before the
second allowed round. Four local repairs removed invented/duplicate dialogue
in 007, 008 and 019 and restored the source-backed parlor/deed transition in
029. An independent critic accepted the explicit supersession of
`repair_review:R2` in 029. All 39 chapters now have zero must-fix findings, zero
literal repair regressions and zero unresolved semantic repair checks; 50
lower-priority suggestions remain.

Additional cost: **$7.868552** for 24 new responses in 9 batches; total Uncle Tom
cost **$124.820591**. All 472 cumulative responses are settled, all new batches
ended and unsettled reserves are zero. The enforced $141.95 total cap stayed
below the approved $25 additional bound. The worker exited normally with code 2
for `needs_review`; execution is complete. No further rounds, hosted publication,
deployment, commit or push occurred. Gatsby was not regenerated.

**Remaining editorial blockers:** the whole-book critic still returns `hold`
because omitting segment 018 removes the confrontation and Loker's wound, while
the later Quaker nursing scene assumes that setup. The edition is 82,415 words
against the unchanged 80,400 target (2,015 over; 5/39 chapter targets exact).
The planned disguise omission remains coherent. These are the only two quality
blocker categories: `book_critic` and `word_targets`. The chapter loop does not
consume whole-book omission findings, so another unchanged `--continue-review`
alone is not a remedy for the remaining continuity problem; it needs an explicit
source-backed continuity repair or integration of that critic feedback.

Verification passed for the new and both previous immutable snapshots, all 49
original input hashes, all 116 pinned runtime/resource files, 39 current
source/draft alignments, all current review contexts and 287 protected passages.
Only 007, 008, 019 and 029 changed prose. The CC BY 4.0 reading export was refreshed
at `work/_full_runs/2026-10-31-batch-uncle_toms_cabin/reading-edition.txt`.
New review revision:
`b05038072f3f6aee56252e669a64c6501e5a0a7e069126765bd45985208e7b29`.
Pinned code: `implementation-review-002/`; execution, before-state backups,
verification and export evidence: `review-continuation-002/` within the same
run workspace. Repeatable operations scripts are in
`/mnt/data/tmp/forage-guard-continuation-20261101/`.

[Repair guard correction verified offline; audit complete — 2026-11-01]
The guard now derives checks from changed wording instead of freezing the whole
replacement and its unchanged locator context. Intervening source-backed dialogue,
changed neighboring prose and removal of accidental duplicate copies are allowed
when the actual confirmed repair survives. Common wording and punctuation-only
edits remain semantic review obligations. True contradictory requirements can be
explicitly superseded by a confirmed, source-evidenced local repair; the obsolete
requirement remains in history and needs an independent critic assessment.
Blocking closure can consider a lower-priority finding only when it explicitly
addresses an unresolved historical requirement. Original Gatsby refusal / Eliza
sleep-setup regressions remain blocked. Existing book drafts and snapshots have
not been regenerated or changed. The correction passes functional, structural
and forward-impact audit for this code-change scope; state is **exposed**, not
live-generation or release verified.

Verification: the interrupted session's broader suite passed 383 tests; the
final 84-test repair-memory/real-conflict/closure suite passed again on resume.
Compilation, CLI help and `git diff --check` pass. Both saved editions pass
continuation preflight; all four current/previous snapshots and 61 original
input hashes verify, and both regenerated-in-memory review packages match their
saved immutable packages. Before/after inventories confirm all 4,531 files in
the two run workspaces are unchanged. Real saved duplicate/invented dialogue in
Uncle Tom 007, 008 and 019 is removable in memory while preserving all 5/5/7
confirmed repairs respectively. Gatsby 005 and Uncle Tom 010's original
destructive passes still fail `initial_review:R5`. Uncle Tom 029's genuine
present/absent conflict remains visible and needs explicit evidenced
supersession; its end-to-end offline fixture passes the repair, independent
review and packaging path. No further paid calls, book edits, deployment,
commit or push were performed. Evidence and repeatable read-only probe:
`/mnt/data/tmp/forage-guard-resume-20261101/verification.json` and
`verify_saved_editions.py` in that directory. See the dated repair-guard
correction audit at the end of AUDIT.md. The editions retain the literary and
length concerns recorded below until another explicitly requested repair run.

[Approved batch continuations completed; live guard defect exposed — 2026-11-01]
Both editions completed the approved continuation using the updated pinned
pipeline, batch transport and the original $50/$150 total run caps. Gatsby
stopped after one round with material chapter blockers resolved; Uncle Tom's
Cabin reached the two-round limit. Both produced verified local review snapshots
and refreshed CC BY 4.0 plain-text reading exports. No hosted publication,
release, deployment, commit or push was performed.

| Book | Additional / total cost | Words / target | Final material findings |
|---|---:|---:|---|
| Gatsby | $5.183574 / $34.134370 | 26,699 / 26,100 | 0 must-fix; 0 repair regressions; book critic `ship` |
| Uncle Tom's Cabin | $24.127564 / $116.952039 | 82,397 / 80,400 | 3 must-fix; 2 literal guard failures; 4 unresolved semantic repair checks; book critic `hold` |

Additional cost: **$29.311138** for 117 new responses in 36 batches. All jobs
ended, both processes exited with the expected `needs_review` code 2, and
unsettled reserves are zero. All 61 original input hashes, 232 pinned code files,
48 current alignments and 359 protected passages verify. Earlier snapshots also
verify. Gatsby's only quality blocker is word targets; 24 lower-priority
suggestions remain. Uncle Tom retains 56 lower-priority suggestions. The brewer's
refusal premise in Gatsby 005 and Eliza's bed/slumber setup in Uncle Tom 010 are
restored and survive the new reviews.

**New pipeline defect:** `repair_memory.requirements` protects the entire
replacement, including unchanged neighboring wording. Later legitimate repairs
can change that context while preserving the actual fix. Requiring both exact
historical anchors prompted fabricated or duplicated dialogue in Uncle Tom
007, 008 and 019. Final review and second-round adjudication caught the defects,
but the same guards prevented removing them. Chapters 012 and 029 also have
conflicting historical anchors; their invalid proposed repairs were not installed.
These are actionable guard-design defects, beyond ordinary literary uncertainty.
Next correction should distinguish the actual repair from its anchoring context
and support evidence-backed supersession of obsolete requirements. No additional
repair rounds were run beyond the approved limit.

The updated book critic now explains Uncle Tom's hold: omitting segment 018
(chapter XVII) removes the confrontation and Loker's wound, but the later Quaker
nursing scene still assumes that setup. It separately accepts the omitted
disguise detail from segment 043 because the retained summary bridges that event.

Run evidence is under each existing workspace's `review-continuation-001/`:
`runner.json`, `run.log`, `implementation.json`, `before-*`, `verification.json`,
and `reading-edition.txt`; Uncle Tom additionally has `guard-conflicts.json`.
Pinned code is in `implementation-review-001/`. Workspace-level
`reading-edition.txt` and `verification.json` now refer to the new editions.
Review revisions: Gatsby
`81bdeef51e623230ac8f4e33917dce216f5bcbb1194fda6168a4eeac9c72ba44`;
Uncle Tom
`5cc006b28a3d91df2c4a566e743f3c7b1dbf377048bd1c9da1585280cd2135f9`.
See the dated live-continuation audit below the offline implementation audit.

[Repair history, bounded final repairs and explicit readiness exposed — 2026-11-01]
The full runner now carries verified confirmed/rejected/uncertain adjudications
forward. Confirmed patches establish conservative text guards; later edits must
preserve them, and independent reviews assess their narrative function against
current evidence. Shared history replay serves both generation and hosted review
packaging. Recurring findings can cite earlier decisions; reopening a rejected
finding requires an explanation. Unrelated budget cuts are prohibited in the
new final repair loop.

After the two initial passes, the default is up to two additional rounds on
chapters with material findings or repair regressions/uncertainty. Changed
chapters and reviews that consumed their prose are rechecked; other reviews are
reused. Zero progress, invalid output, round limits and spending limits remain
explicit. Results separate execution completion from `needs_review`; CLI exit
2 reports unresolved quality blockers without pretending that a finished
snapshot is editorially ready. The plan-aware book critic validates omitted
source evidence and retained continuity, rather than automatically treating
every planned cut as either acceptable or defective.

`--continue-review --max-review-rounds 2` resumes an unchanged completed edition
without planning/redrafting. It checks the snapshot, source, preparation, first
drafts, preservation plans, current review context and recorded repair history
before generation. Durable inputs and installed-draft hashes protect local edits
through interruptions; a committed result can finish bookkeeping without
another repair loop. Ordinary completed-run resume remains provider-free.

Verification: 346 regression tests passed, including actual full-run snapshot /
review-feedback round trips, batch transport and installed-wheel resources.
A subsequent malformed-patch validation check and affected suite passed 51
tests (four new cases). Logs: `/tmp/forage-fidelity-closure-tests.log` and
`/tmp/forage-fidelity-validation-tests.log`. `git diff --check`, compilation and
CLI help passed. Both saved book editions passed the new continuation preflight
read-only; replaying the exact Gatsby 005 and Uncle Tom 010 destructive passes
now fails the guard for `initial_review:R5`. No book prose, paid journals,
publication pointers or releases were changed. No paid regeneration, deployment,
commit or push was performed. State: exposed and verified offline, not live
generation/release verified. Literal guards can require human review for a safe
rephrasing; they do not replace semantic editorial judgment.

[Repair regressions verified — 2026-11-01]
Investigation of the remaining review flags found that the second repair pass
can undo confirmed fixes from the first pass while cutting for length. Gatsby
005 restores the brewer's refusal in `repairs/initial_review/005.json`, then
deletes it in `repairs/repair_review/005.json`. Uncle Tom 010 similarly restores
Eliza's bed/slumber transition and then deletes it. Both defects reappear in the
final review. `review_context` carries current prose and the preservation plan,
but no prior repair decisions; validation protects verbatim anchors rather than
the semantic fixes. The full runner ends after two repair cycles and one final
review, and marks execution complete regardless of unresolved quality findings.
These are verified workflow defects, not just unavoidable literary uncertainty.
No code or generated text has been changed by this investigation. See the
2026-11-01 completion-semantics/repair-regression entry in AUDIT.md.

[Gatsby and Uncle Tom's Cabin batch runs completed and verified — 2026-10-31]
Both authorized full text runs completed in isolated workspaces using Opus 5.5,
Message Batches and five-minute caching. All 431 requests have saved responses;
86 batches ended, both workers exited, and unsettled billing reserves are zero.
Total recorded cost at published rates: $121.775271, within the announced
$50/$150 book bounds. Five-minute cache pricing saved $1.203641 relative to
uncached batch pricing for the same input usage; batch rates applied independently.

| Book | Chapters | Words / target | API cost | Final chapter-review flags |
|---|---:|---:|---:|---|
| Gatsby | 9 | 26,652 / 26,100 | $28.950796 | 2 must-fix, 56 should-improve |
| Uncle Tom's Cabin | 39 | 82,112 / 80,400 | $92.824475 | 8 must-fix, 179 should-improve |

Both immutable snapshots verify; all 61 original input hashes are unchanged,
all 48 alignments are current, and all 72/287 protected passages are retained.
Original chapter omissions and targets were preserved; only 2/9 chapters in
Gatsby and 9/39 in Uncle Tom exactly meet their targets. Both editions remain
local review drafts awaiting human review. Gatsby's whole-book critic says
`ship`; Uncle Tom's says `hold` because the original plan omits chapter XVII
(segment 018), including the rocky-pass pursuit in the synopsis. That intentional
omission needs editorial assessment; the hold has not been overridden.

Workspaces: `work/_full_runs/2026-10-31-batch-gatsby/` and
`work/_full_runs/2026-10-31-batch-uncle_toms_cabin/`. Each contains `run.json`,
`runner.json`, `run.log`, durable batch/call journals, `verification.json`, and
`reading-edition.txt` with the existing scoped CC BY 4.0 attribution. Proofread
HTML, quality reports and immutable snapshots are under `work/<book>/`.
Review revisions: Gatsby `e8513b9ac37929cd5420ab4cc30cb0fad3f75006dd7311ab50d87aa29db38e2d`;
Uncle Tom `1501f97c9d4647bfa419ed888d99a143acebfa6f47e8ca33a7377717475d0867`.
No public release, deployment, commit or push was performed.

The optional one-hour TTL setting is implemented with higher write-rate
accounting and resume protection (50 focused tests passed). Default five-minute
behavior was retained after the user's cache-expiry question. The live Uncle Tom
planning group exposed two independent evidence errors; planning now permits
three total attempts, other JSON stages two. A new pinned recovery implementation
reused saved responses; 39 full-run/target-planner tests passed. Initial 8-worker
runs resumed with 9/39 workers to group independent chapters without duplicate
submissions. Initial code/runner records and recovery history are retained.
Evidence: `/tmp/forage-batch-cache-ttl-tests.log`,
`/tmp/forage-20261031-batch-preflight.json`,
`/tmp/verify-20261031-book-batches.py`, and each run's `verification.json`.

[optional Anthropic batch transport exposed locally — 2026-10-31]
`forage --batch <command>`, `forage run --batch`, `forage dramatize --batch`,
`python -m forage.full_run run --batch`, and `FORAGE_ANTHROPIC_BATCH=1` select
Message Batches; streaming remains the default and `--no-batch` overrides it.
Preview commands stay free. Full-run workers can share ready submissions, with
50%-rate token estimates/reservations; sequential stages retain dependency order.
Durable `.batches` state binds results to exact request hashes and reuses saved
jobs after interruption. Unknown POST outcomes never automatically resubmit;
`batch-status`, `batch-attach` and `batch-retry` provide explicit local recovery.
Only failed requests are released for retry, and full-run retries reserve new
attempts. No automatic streaming/model fallback on a batch error. Ctrl-C wakes
local pollers before executor shutdown; remote jobs remain resumable.
Broad regression suite: 392 passed. Final interrupt/recovery suite: 78 passed,
including one added test (393 distinct tests across these runs). Existing
Starlette timeout deprecation warnings only. Logs:
`/tmp/forage-batch-regressions.log` and `/tmp/forage-batch-interrupt-tests.log`.
Installed-wheel tests and all three CLI help surfaces passed. No live paid API
calls, commits, pushes or deployments were performed. Existing script/source
artifacts were left untouched; code-source fingerprints still apply normally.

[timestamp capture and structured production cues exposed locally — 2026-10-26]
New audiobook requests use ElevenLabs with-timestamps and save validated,
hash-bound per-clip timing JSON alongside audio/text. Reuse, rollback, production
inventories, immutable snapshots and review packaging include timing. Manifest
v4 means untimed older chunks need regeneration when explicitly executed.
Dramatic schema/prompt v2 adds scene directions and sound effects anchored to
beats/unique phrases, with source references, explicit/inferred basis, durations,
looping, levels and fades. First two Secret Adversary scripts upgraded editorially:
chapter I 6 directions/5 effects; chapter II 9 directions/8 effects. All 185 spoken
beats, cast, review notes and 32 source/draft files are unchanged. Original model
provenance and old JSON are preserved; both scripts reuse without provider calls.
Corrected the unsupported "home" destination in chapter I's setting only.
364 offline regression tests passed, including installed-wheel generation,
publication/packaging, malformed timing, recovery and cue validation. Evidence:
`/tmp/forage-timing-cues-regressions.log` and
`/tmp/forage-timing-cues-script-verification.json`.
No live audio/SFX generation, paid model calls or deployment occurred. Per-clip
alignment is implemented; multi-voice radio-play synthesis, effect rendering and
mixing, and a final combined-track time map are not part of this change.

[first two Secret Adversary dramatic scripts generated — 2026-10-26] Generated
chapters I and II (segments 002/003; segment 001 is the prologue) from the current
`2026-10-20-opus55` workspace using two authorized Opus 5.5 calls. Scripts are in
`work/_full_runs/2026-10-20-opus55/work/secret_adversary/radio_play/chapters/` as
JSON and readable TXT. Chapter I has 3 scenes / 93 spoken beats; chapter II has
3 scenes / 92 beats. All 83 + 79 input paragraphs are referenced in order, and
32 source/draft artifacts retain their hashes. Chapter I explicitly leaves its
closing speaker unidentified; chapter II keeps clerk Brown as a separate local
identity. Four editorial review notes accompany each script. The run exposed
an overly strict validation rule for notes citing nonadjacent passages; that
rule is fixed, with 58 dramatic-script tests passing. Chapter I was recovered
from its saved response with live calls disabled, avoiding a second paid call.
Estimated API cost: $0.528964 at current standard token rates. Verification is in
`/tmp/forage-dramatize-first-two-verification.json`. No audio or deployment was
performed. Script quality was inspected locally; no editorial approval is implied.

[chapter dramatic-script stage implemented locally — 2026-10-26] The new
`forage dramatize <book> <chapter>` command previews a single abridged chapter's
radio-play adaptation without writes or model calls; `--execute` generates
validated JSON and a readable text export. The dedicated prompt preserves
retained narrative content and separates character/narrator speech from
performance directions. Source paragraphs, cast identities and uncertain
attributions are explicit. Reuse is chapter-local, valid script edits survive,
and incomplete/invalid responses preserve earlier artifacts. 247 tests pass,
including installed-wheel generation with a mocked provider. A real free preview
selected the current Secret Adversary chapter 006 (1,001 words); no live model
call occurred. Logs: `/tmp/forage-dramatize-regressions.log` and
`/tmp/forage-dramatize-preview.log`. Exposed locally, uncommitted and undeployed.
This is script preparation via a standalone pipeline command; synthesis and
`forage run` radio-play publication integration are outside this change.

[audiobook audit fixes implemented and tested locally — 2026-10-26] Narration
now checkpoints every chunk, preserves reusable work during interrupted repairs,
and uses bounded neighboring text instead of expiring provider request IDs.
Unique plan headings define stable chapter-based chunks; longer chapters split
internally, and edits do not renumber later chapters. CLI and production share
validated settings, including explicit zero/false values. Combination checks
run before synthesis; transient response-read failures retry. Standalone
`--workspace` selects the intended edition and differing work/published copies
require explicit `--input`. All six AUDIO-20261025 findings are addressed.
313 offline regressions pass; a strengthened integrated chapter-reuse test also
passes. Actual CLI previews retain every word of the current Education edition
(28 chapters, 62 chunks) and Secret Adversary (29 chapters, 38 chunks). Evidence:
`/tmp/forage-audio-fix-tests.log` and
`/tmp/forage-audio-fix-20261026/verification.json`. Manifest version 3 deliberately
regenerates older request-ID-conditioned audio. No paid calls or audio generation
were made. These fixes are exposed locally, uncommitted and undeployed; Fly v30
remains the deployed web app. Full narration and listening quality are unverified.

[login state and account navigation deployed — 2026-10-25] Fly **v30** is
live at https://forage-review.fly.dev. Login/logout update the header directly;
returning tabs refresh sign-in status, and the username opens an account
overview with separate Change password and Sign out actions. Nine rebuilt-image
tests and live desktop/mobile checks pass, including a pre-deployment session,
blocked session GETs, no page reload, and shared-cookie tab changes. All 72 app
source files match the tested image. Five books, 115 chapters, 457 comments,
five review decisions, three accounts, one terms receipt and all 780 volume
artifact files are preserved. All five complete reader downloads match their
assemblies. Backup: `/data/backups/account-ui-20261025/review.db`; completed
snapshot: `vs_KA4ewADgkzQToD4lqnnZMN`. Evidence is in
`/tmp/forage-account-release-20261025/verification.json`. Release-verified;
working-tree changes remain uncommitted. Earlier security findings are unchanged.

[login state and account navigation fixed locally — 2026-10-25] Login/logout
now apply their complete response directly to the header and review controls;
failed follow-up reads can no longer leave a successful login labelled signed
out. Session refreshes share one setter, ignore superseded responses, and run
when returning to a tab, preserving unfinished contributions. The username
opens an account overview with separate password-change and sign-out actions.
58 account/auth/terms/ownership tests and ten isolated Chromium scenarios pass,
including mobile/light/dark layouts, failed/delayed requests and shared-cookie
tab changes. No production writes or model calls were made. This change is
uncommitted and not deployed; Fly v29 remains the latest deployed version.

[paragraph numbering and citation links deployed — 2026-10-25] Fly **v29** is
live. Source/abridged paragraph labels and changed-passage lists now start at
one. Critic quotations link to uniquely matched passages in the selected
edition; cut-source links open the disclosure. Chapter six's example now
clearly links source paragraph 34 to abridged paragraph 25. Missing/ambiguous
and historical references cannot guess a location. Existing paragraph URLs,
note anchors and stored evidence retain their indices. 63 review regressions,
nine container tests and local/live desktop/mobile browser checks pass. All 72
application files match the tested image. Five books, 115 chapters, 456 notes,
three revision decisions, three accounts, one terms receipt and all 780 volume
artifact hashes are preserved. Database integrity and health checks pass.
Backup `/data/backups/numbering-20261025/review.db` and completed snapshot
`vs_oZLPGZ7p1lmt83k7g8LZ3w` are recorded; evidence is in
`/tmp/forage-numbering-release-20261025/verification.json`. The numbering issue
is resolved; the two earlier security findings remain open. This update is
deployed from the working tree based on `345e8b3`, not yet committed/pushed.

[reading room, terms and visual polish deployed — 2026-10-25] Fly **v28** is
live at https://forage-review.fly.dev. `/read` offers all five completed books
and complete UTF-8 plain-text downloads with the scoped CC BY 4.0 notice;
`/terms` and explicit contribution assent are live. Desktop/mobile styling,
light/dark themes and mobile chapter navigation are verified. All 72 application
files match the tested image. Before/after captures preserve five books, 115
review chapters, 456 notes, publication pointers and existing downloads; three
accounts, one revision decision and all 780 volume artifact hashes are unchanged.
SQLite integrity and Fly health checks pass. All five reader downloads match the
selected assembled editions; 50 live browser layouts and existing admin login
pass. No contribution agreement was accepted or review data changed during checks.
Database backup `/data/backups/reading-20261025/review.db` and volume snapshot
`vs_1gYb2gGP09zsonjMKR1yxZL` are recorded. Detailed release evidence is in
`/tmp/forage-reading-release-20261025/verification.json` and the appended audit.
The two security audit findings remain open. Reader/terms changes are recorded
in `2d2e2d0` and visual polish in `eaea9db`; both match the deployed source.
Deployment used the tested working tree based on `76debce`.

[security audit completed — 2026-10-25] Two pre-existing findings remain open:
SEC-20261025-01 (conditional medium) allows IP-limit evasion when Docker is
reached directly because Uvicorn trusts forwarded headers even with the app's
trust flag disabled; no bypass through Fly's proxy was demonstrated.
SEC-20261025-02 (low) allows an already-admitted note POST to commit after its
account is removed; subsequent requests are rejected. Both were reproduced
locally and documented in the appended security audit. No critical/high issue
was found in scope. 300 security/regression tests, nine rebuilt-container tests
and stored-XSS browser checks passed. All 72 application files now match the
new tested image, including visual polish. The 19 pinned web packages have no
known PyPI advisories on this date. Only benign live GETs were made. Application
code was not changed by the audit; fixes, commit/push and deployment remain
outstanding. Fly v27 is still live, without `/read` or `/terms`.

[visual polish implemented locally — 2026-10-25] Reading, editorial and terms
pages share warm paper/green colors, serif headings, clearer cards and spacing.
Phone/tablet review navigation uses a labelled chapter selector and secondary
edition links use a native disclosure. Primary touch controls are larger;
forms use readable mobile font sizes and the mobile theme control is visible.
The 320px editorial card overflow is fixed. Theme preferences tolerate disabled
storage. No external assets, libraries or additional fetches; the visual pass
adds 5,121 raw bytes / 1,050 gzip bytes across its changed static files.
All 50 Chromium layouts (five pages × five widths × two themes), touch/admin/
keyboard checks, reading and contribution browser flows, and 61 focused tests
pass. Earlier reader/terms container verification predates this visual pass;
no image or live deployment is claimed for these newest styles. Work remains
uncommitted and undeployed; Fly v27 is unchanged.

[terms and contribution agreement implemented locally — 2026-10-25] `/terms`
is linked from the reading room and editorial review. It covers the scoped
CC BY 4.0 copyright license (including commercial use), an explicit grant for
new review contributions and acceptable use of the website. Reviewers retain
copyright; legacy content is not retroactively relicensed. All human review
write paths require recorded, versioned assent, including admins. The checkbox
starts unchecked; cancellation preserves drafts. The license remains separate
from participation rules. Acceptance receipts survive restart/account removal;
account recreation does not inherit them. Reading/download notices include
collective reviewer credit. 374 focused/regression tests and nine container
tests pass, with a further targeted container check of the public terms page
and exact acceptance receipt after restart. Browser verification covers terms,
the agreement and the reader. All 72 application files in the tested image
match source. These changes and the reading room remain uncommitted and
undeployed; Fly v27 is unchanged.

[reading room implemented locally — 2026-10-25] `/read` provides a separate
library and clean reader for completed abridgments, with chapter navigation,
text size/theme controls and complete UTF-8 plain-text downloads. Abridged Too
Far's original editorial contributions carry a CC BY 4.0 notice allowing
commercial reuse; source and third-party rights remain separate. The reader
uses authoritative assembled text, excludes incomplete editions and pins viewed
editions for downloads. Packaging includes completed legacy text and minimal
completion evidence. Five-book reconstruction, 260 review/security/packaging
regressions, 83 final focused tests, nine container tests and light/dark
desktop/mobile browser checks pass (test counts overlap). Changes are local,
uncommitted and undeployed; Fly v27 remains the live version.

[source comparison deployed — 2026-10-23] Fly **v27** is live at
https://forage-review.fly.dev. Abridged paragraphs stay plain; source comparisons
use red deletions and green additions, sentence-aware matching, labeled plain
substantial rewrites, and recognition of identical moved sentences. Shared
source paragraphs are compared together, and fully cut material stays marked.
All 214 review regressions and nine container tests passed. Live light/dark
desktop/mobile checks verified the presentation and existing admin login.
Five books, 115 chapters, 456 notes, three accounts and 780 stored artifact files
were preserved. The deployed implementation is recorded in commit `e529dbf`;
all 67 application files match the running image. Release evidence is in the 2026-10-23 source comparison
release section of `AUDIT.md` and `/tmp/forage-source-highlights-release-20261023/`.

[account authentication deployed — 2026-10-21] Fly v25 replaces shared-token
login with username/password accounts. Administrators use **Users** to create
reviewer/admin accounts and remove existing accounts. Removal revokes sessions
and preserves review notes. The last administrator and self-deletion are
protected; the account menu supports password changes and sign-out. Passwords
use salted scrypt hashes; revocable sessions are stored as hashes in SQLite.
Old token login and valid legacy signed cookies are rejected.

The initial `admin` account is ready; its credentials were saved in the private
operator handoff. A separate `pipeline` administrator account is configured in
the ignored local `.env` for publication. All three old token/signing-key secrets
and both one-time bootstrap secrets have been removed from Fly. Existing accounts
and sessions survive restart; bootstrap never resets an existing password.

Validation: 797 full-suite tests pass (8 container tests skipped in that run),
all 9 real-container tests pass, and the updated HTTP smoke checks pass. Isolated
desktop/mobile browser tests cover account creation/removal and password changes.
Live browser checks verify admin login, management controls, password form and
logout. All 65 source files match the tested image, all 780 stored artifact files
and 454 review records are unchanged, and all five books/115 chapters/downloads
match pre-deploy captures. Database integrity and legacy-login rejection pass.
Release-verified. Evidence: `/mnt/data/tmp/forage-accounts-20261021/`.

[review feedback incorporated — 2026-10-21] The user's approved pipeline pass
applied comment `8b74e1d2dee2` in The Secret Adversary chapter 002. Paragraph 8
now restores the source's Sister Greenbank/doctor/chart anecdote, providing the
setup for Tommy's hospital reference. Only that paragraph changed (+28 words).
The review edition is live at
`https://forage-review.fly.dev/b/secret_adversary?c=002`, revision
`4dd94ce6dd03ec0a930ec12484b8ba10b4a961b674864059a12a7cabb21bd793`.

The external `review-sync --apply --republish --segment 002` used the original
full-run workspace and configured Opus 5.5 models. Three paid calls applied the
note, reran the whole-book critic and refreshed chapter alignment; usage-based
cost estimate is $0.704138. All 47 synopsis checks pass and all 214 protected
passages remain intact. All 29 live chapters and complete downloads match the
verified snapshot. The 214 current comments retain their content and status;
the user's note is attached to the correction and awaits revision review. The
seven earlier comments deleted by the user were not restored. Other chapters,
books, release channels and the original immutable snapshot are preserved.
Read-only signed-in/public desktop/mobile browser checks pass. A fresh feedback
pull has zero actionable requests, and free production planning reuses every
stage. App release remains v23. Evidence:
`/mnt/data/tmp/forage-feedback-20261021/verification.json` and adjacent files.

[review layout deployed — 2026-10-21] Fly v23 puts chapter prose first.
Header jump buttons lead to compact Suggested issues and a collapsed Review
history panel below the text. Completed repairs, dismissed/outdated suggestions,
draft diagnostics and detailed critic records remain in history. Existing
decisions, evidence and request controls are preserved, with reader-facing labels.
Dismiss/reopen actions reveal the item's new location and retain keyboard focus.

Validation: 41 affected API/configuration tests and all 8 final-image container
tests pass. Isolated browser checks exercise dismiss/reopen/request and
accept/reopen/reject, reload persistence, feedback export, desktop/mobile and
public/reviewer access. Live read-only browser checks pass. All 115 chapters,
460 comments, downloads and publication pointers are unchanged; all 64 source
files match the tested code and 676 stored artifact hashes match the backup.
SQLite integrity and unchanged application tables are verified. Deployment is
release-verified, with no live decisions or paid generation. Evidence:
`/mnt/data/tmp/forage-review-layout-20261021/verification.json` and adjacent files.

[audit fixes deployed — 2026-10-20, 2026-10-21 UTC] All four findings from the
uncommitted workflow audit are corrected; these first shipped as Fly v22. Full-run
publications now provide verified provenance to the common feedback refresh
runner; new text identities are shared and older editions use byte-verified
compatibility. Verified paragraph deletions support decisions and restoration
requests. Superseded pipeline findings return HTTP 409 without changing history.
Preflight rejects invalid source/plan inputs, incomplete drafts and unsupported
refresh settings before feedback generation.

Validation: 789 suite tests passed (8 Docker tests skipped in that invocation),
then all 8 real-container tests passed. After strengthening draft preflight,
182 affected tests passed, including four additional cases; 33 regression cases
were added in total. Both actual full-run workspaces pass read-only refresh
planning with their existing revision IDs and no production-state writes.
On the user's subsequent deployment request, rebuilt and tested the final
image (all 8 container tests passed again), backed up SQLite and the volume,
and deployed v22 to the existing machine. Live health, all 115 chapters across
five books, complete downloads, publication pointers and all 460 review records
are verified unchanged. All 64 source files match locally; 676 stored artifact
hashes and every application database table match the backup. Signed-in browser
controls and authenticated validation pass. Secrets, environment and volume
are unchanged. Deployment is **release-verified**; paid editorial generation
remains covered by offline simulations only. No reviewer decisions, paid model
calls, Git commit or push. Evidence: `/mnt/data/tmp/forage-audit-deploy-20261021/`.

[published for editorial review — 2026-10-20] Both full text pipelines
finished under the user's full-cost approval using Opus 5.5 throughout.
Workspace: `work/_full_runs/2026-10-20-opus55/`; open `report.html` for the text,
source comparisons, measurements, and final findings.

- Adams: 28 included chapters, 72,449 words / 72,200 target; all 218 protected
  passages intact; zero final chapter-level must-fix candidates. The book critic
  retains a hold for three events in chapters intentionally excluded by the
  preserved plan (Grant, Chicago, gold standard). The scope assessment is saved.
- Christie: 29 chapters, 40,749 words / 40,600 target; all 214 protected passages
  intact; whole-book critic passes all 47 synopsis checks. Two final chapter-level
  candidates remain for editorial review: chapter 003's improvised-name setup and
  chapter 004's reply after the omitted reason for using an alias.

Both runs include preservation planning, counted two-pass drafting, two detailed
review/repair cycles, two focused closing passes, fresh checks of changed contexts,
assembly, book critic, validation, paragraph alignment, and verified immutable
local snapshots. 64 reviews with identical complete contexts were reused without
provider calls. Original inputs remain unchanged. Both new review editions are
now live at https://forage-review.fly.dev through `forage publish-review`.
All 57 hosted chapters and complete text downloads match the verified snapshots;
browser checks passed without JavaScript errors. Seven existing Christie comments
are preserved as stale, unplaced notes from the earlier edition. Public release
channels remain unchanged. Publication evidence is saved in
`work/_full_runs/2026-10-20-opus55/website-publication/`.

Release v21 adds the Pipeline review section to each chapter. The pipeline
published 240 Adams items and 213 Christie items: final findings (including both
remaining Christie must-fix candidates) and 57 chapter repair-history cards.
Reviewers can dismiss/reopen findings, request changes with a comment, and
accept/reject/reopen repairs. Evidence and historical before/after patches are
visible. Requests feed the existing external review pipeline; the website never
starts a rerun. New full runs package these items automatically; `prepare-review`
adds them to completed runs without generation or prose changes.

Verified all 57 live chapters, all 453 pending/current pipeline items, unchanged
complete text downloads, seven unchanged original comments, and signed-in
browser controls without submitting any live decisions. Preview browser exercised
the complete decision lifecycle. Validation: 760 suite tests and 8 real-container
tests pass; 25 final affected tests overlap the suite count. Evidence is saved in
`work/_full_runs/2026-10-20-opus55/pipeline-review-publication/`.

Final integrity audit passed (`verification.json`): 72 unchanged input hashes,
all 432 protected passages, every review context/evidence citation, exact patch
replay, current paragraph alignments, and both snapshot inventories. Completed-run
resume preserves the latest repaired snapshot without generation. 20 focused
runner tests pass.

Recorded token-cost estimate, including the tiny diagnostic: $281.992865.
28 interrupted requests lack final usage; $27.614790 remains conservatively
reserved, not asserted as an actual charge. No provider calls are running.

The unchanged `.env` credential worked after verified tiny and full-size probes.
Earlier provider low-credit errors did not establish an empty Console balance;
account balance was not accessible, and the cause remains unconfirmed. No funding
or credential change was needed for the successful resumed work. Provider prompt
cache reads were zero: only planning configured caching, with a five-minute TTL.
Persistent exact-response reuse survives restarts; provider prompt-cache efficiency
remains a future improvement.

[done] M1–M3 are complete and independently audited. The authorized Fly
deployment completed on 2026-10-19; the revised review layout is release v23. The existing single machine
and volume are healthy at https://forage-review.fly.dev, with persistent hosted
publication storage enabled.

Before the full-book run, The Secret Adversary chapter 002 was regenerated,
aligned and republished with all seven comments attached to verified passages;
six revisions were applied and the hostel note was skipped with an explanation.
The new full-book edition supersedes that draft. All seven original notes remain
open and visible under "Notes awaiting a matching passage", with stale/unplaced
attachments. Original anchors and previous decisions are preserved.

Reviewers now have Accept revision, Reject with comment, and Reopen revision.
Decisions retain their history and exact response identity. Rejection queues
feedback for the next pipeline pass; acceptance and reopening do not generate
text. All seven existing notes remain awaiting the user's review.

## Delivered

- Corrected the original five artifact safety, completion and freshness defects.
- Unified resumable text production with optional audio/graphic outputs,
  preserved human edits, verified revisions and independent release histories.
- Separately hosted review with prose/audio/panel comments, explicit publication,
  free feedback pull, durable apply/refresh/republish and continued public releases.
- Recovery for interrupted application and media generation; revision-bound
  feedback, bounded uploads, safe packaging and installed/web-only runtime paths.

## Validation

- Revision workflow: **721 full-suite tests passed**, followed by final focused
  checks (**114 review/lifecycle tests, 56 security/store tests, 34 final
  revision/anchor tests and 8 real Docker tests**). These counts overlap.
  The real HTTP/storage/pipeline integration uses simulated provider responses
  and covers accept → reopen → reject → regenerate → republish, including a
  skipped request that still needs a newly published model response.
- Release v20: all 133 chapter endpoints, unchanged prose/artifact checksums
  and original comment records, database migration, authenticated validation,
  and signed-in browser controls verified. Browser preview also exercised
  decisions across reloads, required rejection feedback and persistent history.
  No real reviewer decisions or paid model calls were made for this feature.
- Attachment follow-up: the full suite passed **706 tests** before the final
  display-location and package-permission refinements. Final affected suites:
  **120 review tests, 68 packaging tests and 8 real Docker tests passed**.
  Live release v18 passes all 133 chapter reads, exact regenerated-prose and
  comment-binding checks, original-text export checks and a browser inspection
  of all seven notes. Resolve → Reopen → edit follow-up was exercised in a
  browser preview and produces safely located pending feedback without an API call.
- The publisher now gives selected public artifacts readable file/directory
  permissions. This fixes owner-only atomic writes becoming unreadable after
  upload or when baked into a container running as the service account.
- Live release v16: HTTPS health, all five unchanged book summaries and 133
  chapter endpoints, all seven existing comments, and 62 unchanged volume
  artifact files verified. SQLite integrity, reviewer/admin sign-in, secure
  cookies, upload permissions, closed schema endpoints, anonymous-write
  rejection, and served HTML/JS/CSS all pass. Hosted storage is on `/data` and
  writable by the non-root server; an empty admin upload reaches archive
  validation without changing book content.
- The deployment rebuild has exactly the filesystem layers and runtime
  configuration of the previously tested Docker image. Existing Fly secret
  digests are unchanged. Fly health and DNS checks pass.
- Prior full implementation suite: **680 passed, 6 Docker skipped in 72.01s**.
- Deployment follow-up: **38 configuration/security tests and all 7 real Docker
  tests passed**. Upload, publication, feedback and restart persistence verified
  with the image defaults. Installed resources/web-only imports also pass.
- Final independent resolution: **165 focused tests passed**, original failure
  probes corrected; all M3 criteria and PROJECT AC1–AC12 pass.
- Installed wheel, real test-HTTP A→B→C lifecycle, web-only imports, CLI help,
  JavaScript syntax and diff checks passed. TestClient timeout warnings are
  test-harness deprecations, not failures.
- Evidence: AUDIT.md final resolution; commands/configuration: README.md and
  HANDOFF-M3.md. PLAN.md contains the completed contract matrix.

## Limits

Revision requests are consumed by the next `review-sync --apply --republish`
or exported review-apply pass. The website does not run a background generator.
Acceptance closes the review note; it does not promote a public release.

Two authorized Sonnet 5.5 calls regenerated and aligned chapter 002 using the
user-supplied Anthropic workspace. The response used a comment ID in one
feedback-key field; the saved response was recovered by correcting only that
metadata, with no extra provider call or prose changes. Six source-supported
changes were reviewed and published; other chapters were preserved. Full
upload/promotion/restart persistence was verified by the earlier real Docker
tests; live verification checked the mounted storage and authenticated receiver
without promoting a test publication. Fly CLI 0.4.118 is installed at
/home/tp/.fly/bin/flyctl; the app-scoped token is loaded from the ignored `.env`
only by the deployment helper, without displaying it or adding it to the image.

## Working State

Local commit authorized on 2026-10-15 for the complete working tree, including
pre-existing model updates and work/_model_comparisons fixtures. Chapter 002,
its alignment/decision ledger and assembled book text now include the requested
regeneration. No Git push or reset was performed. Fly deployment is complete;
deployment, attachment, regeneration and revision-workflow changes remain uncommitted.
Repository README.md, CLAUDE.md, pyproject.toml and requirements-web.txt were
followed. Existing .venv/build prerequisites used; no new dependencies in M3.
Implementation base: 3644fc8; delivery commit: 148c158. Deployment follow-up
changes are uncommitted. Prepared deploy/artifacts contains the same five book
IDs currently served by https://forage-review.fly.dev. Test image: forage-review:pytest
(image index sha256:407bee1c6913de663e8d1b8468293d1101befc7d4c8a290b1b24b4f86e848d17).

## Deployment Record

- App/release: `forage-review` v25, region `iad`, one machine `87e005f0262398`.
- Existing volume: `vol_re176w7xje1gj214`, mounted at `/data` (1 GiB).
- Deployed image index:
  `registry.fly.io/forage-review@sha256:46f3b456a35bce9717d59549226e249a9a8b1ff21de298ba5828db2669aa615e`.
- Running amd64 image manifest:
  `sha256:02ea60c0d07202531530debb888d0025ff17cf7fb5901547acf53df780654817`.
- Account migration backup: `/data/backups/accounts-20261021/review.db`, volume
  snapshot `vs_KA4ewADgkzQTZovyPVOQDKD`, created 2026-10-21T19:13:32Z.
- Before account migration (v23):
  `registry.fly.io/forage-review@sha256:407bee1c6913de663e8d1b8468293d1101befc7d4c8a290b1b24b4f86e848d17`.
  A rollback to that token-based image also requires restoring its retired
  authentication secrets from the private operation backup.
- Before review layout (v22):
  `registry.fly.io/forage-review@sha256:c139be967d8d5e89612876f96ce7540da1dcbf7233f2400f2d72fdda58e35a76`.
- Review-layout backup snapshot: `vs_25RDp5Yq2X7HbRAPkA9JJ06`, created
  2026-10-21T17:31:51Z, five-day retention. SQLite backup:
  `/data/backups/review-layout-20261021/review.db`, downloaded and integrity-checked
  at `/mnt/data/tmp/forage-review-layout-20261021/review-before.db`. Operation
  scripts, before/after captures and browser screenshots are in that directory.
- Before audit fixes (v21):
  `registry.fly.io/forage-review@sha256:ca2aa6ebd286be41675a2564635669884bd0f00a4de3b22259c328011057581d`.
- Audit-fix backup snapshot: `vs_vzAZpzYgLG7h3Bmjwl20q4Q`, created
  2026-10-21T00:44:35Z, five-day retention. SQLite backup:
  `/data/backups/audit-fixes-20261021/review.db`, downloaded and integrity-checked
  at `/mnt/data/tmp/forage-audit-deploy-20261021/review-before.db`. Commands,
  source checksums, before/after captures and browser screenshots are in the
  same local directory. Temporary registry/browser credentials were removed.
- Before revision workflow (v18):
  `registry.fly.io/forage-review@sha256:52a2d445d4b8cc6d83020fb0c6e85d3da5e7b03d44ba48cf1354d0a2ccc83162`.
- Before attachment fix (v16):
  `registry.fly.io/forage-review@sha256:7c4f27818b64efc57c88ba434cbaaaba59d72ce0710123e1d58591f11de3dc25`.
- Pre-deployment volume snapshot: `vs_kk9PokZpY0Bhg2V5qJXBO6`, created
  2026-10-19T19:37:25Z, five-day retention. SQLite backup:
  `/data/backups/review-pre-deploy-20261019.sqlite3`, also downloaded and
  integrity-checked at `/mnt/data/tmp/forage-fly-20261019/review-pre-deploy.sqlite3`.
- Local operation scripts and before/after JSON evidence:
  `/mnt/data/tmp/forage-fly-20261019/`. Temporary Docker registry credentials
  were removed after pushing. Deployment used the immutable image index with
  `--ha=false --update-only --strategy rolling`.
- Attachment/regeneration backup: `/data/backups/comment-fix-20261019/`
  contains SQLite, artifact archive and checksums; SQLite also downloaded to
  `/mnt/data/tmp/forage-comment-fix-20261019/review-before.db`. Operation scripts,
  raw/corrected response, chapter backups, live API evidence and browser
  screenshots are in `/mnt/data/tmp/forage-comment-fix-20261019/`.
- Revision-workflow backup: `/data/backups/revision-workflow-20261019/`.
  Local database copy, test logs, signed-in browser screenshots and deployment
  scripts: `/mnt/data/tmp/forage-revision-workflow-20261019/`. Temporary registry
  credentials and browser session files were removed after verification.


[Approved repair completion and review publication — 2026-11-09]
The four-book runner finished and its automatic follow-up verified all original input inventories, finished snapshots, chapter coverage and the protected Secret Adversary reviewer edit. The four review editions were published and checked against their immutable chapter text, reading downloads and pipeline review items; existing feedback and release pointers were preserved. Quality findings remain visible and are not equivalent to editorial approval. Measured results, cost and any unsettled charge reservations: `work/_repair_runs/2026-11-08-material-findings/verified_results.json`. Publication evidence: `/mnt/data/tmp/forage-clarity-20261108/publication/`.
