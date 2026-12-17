# Revision-Aware Production

Status: critiqued and revised for implementation, 2026-10-14.
Related: [requirements](PRD.md), [plan](PLAN.md),
[abridgment specification](../../spec/ABRIDGMENT_SPEC.md).

## Contract

Every reusable result needs matching authoritative inputs, relevant settings,
successful completion, and intact outputs. File existence alone is insufficient.
Provider completion reasons are normalized at the LLM boundary. The stage that
produces an artifact owns its validation; consumers must not infer success from
nonempty files or reconstruct missing provenance.

The flow is source/preparation → drafting/repair → assembly/criticism, followed
by optional audio and graphic branches. Alignment provides the prose review
view. Review happens asynchronously on a separate website; an explicit optional
checkpoint can stop before expensive downstream stages.
Resume preserves human-edited drafts, while source or generation-setting
changes invalidate the stages whose inputs changed.

## Ownership

- Existing stage modules own their generation and format validation. Shared
  completion checks prevent standalone/group drafting divergence.
- `audio_settings` owns narration defaults, metadata aliases, option precedence,
  and model/settings validation for both CLI and production. `audiobook` owns
  exact-text chapter recognition, bounded chunking, provider requests and audio
  integrity. `audio_timing` validates the timestamp response and distinct original/
  normalized alignments, with original alignment matching the submitted text.
  Narration opens with the title and author in a separate clip. Chapter bodies
  matched in sequence can identify unlabelled boundaries and support a spoken
  announcement with a pause in the combined MP3. Existing headings are read
  from the input. Chapter-based IDs isolate later
  chapters from changes in earlier chapter lengths. Bounded neighboring text
  stays within a chapter and is part of the actual request fingerprint; saved
  provider request IDs are diagnostic only. If neither saved bodies nor
  unique plan headings locate chapters, sequential chunks preserve the complete text.
- `dramatize` owns the standalone chapter-to-radio-play-script stage and its
  `dramatize_chapter` prompt. It consumes one current abridged segment plus its
  plan entry and optional shared cast, leaving prose and other chapters intact.
  JSON separates spoken beats from speaker identities, unspoken performance
  directions, structured sound cues and editorial uncertainties. Every beat binds to numbered input
  paragraphs; validation enforces complete ordered paragraph references, safe
  unique IDs, defined speakers and known-cast identities. Semantic fidelity
  remains an editorial judgment. Cues cite scene-local beats and optional unique
  phrases, plus source paragraphs and explicit/inferred basis. No absolute timing
  is fabricated before synthesis. Script preparation is separate from audio
  synthesis and from the current production runner's publication output types.
- `anthropic_batch` owns durable Message Batches submission, polling, result
  matching, explicit recovery/retry and grouping concurrently ready requests.
  `llm` shares one payload builder across streaming and batch transports; batch
  mode is operational configuration, not a content/replay identity input.
  `full_run.Journal` keeps its cost/call reservations and chooses the same batch
  transport when requested, using discounted token estimates. Its worker pool
  supplies ready requests; dependencies remain in the existing orchestration.
  A saved request plan/index precedes POST. Submission intent without a provider
  ID is ambiguous and cannot be automatically retried. Known IDs resume retrieval;
  complete results bind to exact request hashes via custom_id. Failed-result retry
  releases only failed index entries and increments a retry epoch, allowing the
  full journal to reserve a new attempt while retaining old billing evidence.
  Batch failures bypass model/streaming fallbacks. `.batches` is private runtime
  state excluded from publication inventories; recovery tools never generate.
  Prompt-cache lifetime is separate from durable result reuse: `llm` validates
  the default 5m or optional 1h setting, and the full runner freezes that setting
  on resume. Reservations use the selected write rate; actual billing uses the
  provider's TTL-specific usage breakdown. Batch submission does not keep a
  provider cache alive. Planning permits three bounded validation attempts for
  successive independent evidence errors; other JSON stages permit two, with
  every completed response journaled and reused on resume.
- `target_revision` owns the shared chapter-request layout for fixed-target
  drafting, revision, fidelity review and repair. It serializes book metadata,
  the preservation plan and numbered central source as a deterministic cached
  prefix. Current drafts, partner documents, measurements, findings and repair
  memory remain in the tail. Evidence paragraph labels and all stage instructions
  are retained; stage-specific role instructions follow the shared evidence under
  a common system instruction so cross-stage prefixes match. Stored review-input
  artifacts retain their complete context for the existing validators.
  `full_run.Journal` freezes layout selection in `request_layout.json` before
  requests start. Existing journals select the legacy layout, preserving saved
  response keys and pending batch identities; new journals use the shared layout.
  The legacy renderer is the same request path with prefix separation disabled,
  not a separate editorial pipeline. Preservation planning completes its first
  real unit before parallel fan-out; local replay never forces another paid call
  to warm an expired provider cache. The existing TTL, budgets and billing rules
  apply to both layouts.
- A production-state module owns content/settings fingerprints, atomic state
  writes, stage status, output verification, and a per-book run lock. It does
  not generate book content or decide prose quality.
- A runner owns dependency ordering and failure/checkpoint propagation. It
  calls existing stage APIs, records the actual provider/settings used, and
  keeps CLI plan inspection free of paid work.
- An integrated graphic module owns a stable storyboard/frame manifest,
  provider calls, resumable frame generation, deterministic lettering, and
  export. Existing experimental scripts stay usable; reusable helpers may be
  moved into the package with compatibility imports where appropriate.
- A publication/sync boundary owns immutable revision IDs, review/release
  manifests, configured transport, and import deduplication. It does not judge
  creative quality or turn a review upload into a public release.
- ArtifactStore owns read-only discovery of text and media review artifacts.
  ReviewStore owns comments and their revision anchors, including media target
  identifiers. No model SDK is required to serve packaged review data.
- The shared proofreading renderer owns source/draft comparison markup. Both
  the website and static proofread output keep abridged prose unmarked and put
  additions/deletions on the source view. Connected paragraph mappings are
  compared together so split or combined paragraphs do not create false cuts.
  Sentence anchors isolate local changes before word comparison. Identical
  reordered sentences are matched by occurrence; low-overlap rewrites remain
  plain with a per-source explanation. The readability heuristic measures shared
  wording, not semantic equivalence, and does not suppress clear cuts/additions.
  Fully unmapped source paragraphs are attached to the next retained source
  comparison (or the last at chapter end), after sentence matching, with each
  sentence marked as deleted. Each cut appears once, is explicitly marked
  `omitted`, and remains in the API's `unused` provenance list. Both renderers
  show these cuts openly; the web fallback lists only cuts absent from blocks.
  This is read-time presentation over existing alignment data; it never changes
  source/draft text, review anchors or immutable publication inventories.
- `forage.reading` owns completed reading editions and their attributed
  plain-text exports. It consumes the verified assembled publication, or an
  explicitly complete legacy assembly report and text. Alignment may locate
  chapter boundaries but never supplies or replaces reading prose. Missing or
  stale boundaries fall back to existing headings or a complete-book section.
  The separate `/read` client consumes only reading content, without editorial
  notes, source comparisons or authentication UI. Reading downloads pin both
  publication revision and edition identity; stale mutable editions return 409.
  CC BY 4.0 covers Abridged Too Far's original editorial contributions and
  reviewer contributions licensed under the contribution terms,
  without changing source rights or immutable pipeline files. Packaging carries
  complete legacy text and minimal completion evidence, excluding private paths.
- AccountStore owns users, salted password hashes and revocable session hashes
  in the same persistent database as ReviewStore, with separate tables. Admin
  account mutations recheck the actor inside the write transaction. Deleting an
  account cascades to sessions and retains review records. Session resolution
  reads current account permissions; login-supplied labels/roles are ignored.
- The editorial client applies complete login/logout responses directly through
  one session setter, also used by contribution-terms refreshes. A request version
  prevents older session reads from overwriting newer authentication changes.
  Returning tabs recheck server state without polling or storing credentials in
  browser storage. Background refresh preserves open contribution forms; review
  actions remain server-authorized. The account overview and password form are
  separate native dialogs.
- The public `/terms` page defines reading rights, the explicit CC BY 4.0
  contribution grant and acceptable use for site participation. Both clients
  link to it; all editorial submission paths share the same assent dialog and
  server dependency. AccountStore records the authenticated account ID, terms
  version and acceptance time independently of sessions. Existing accounts are
  not opted in; changed terms require renewed acceptance. Receipts survive
  account deletion, and the contribution license survives removal of content.
  Account administration, publication transport and public reading do not imply
  acceptance. AUP moderation never adds restrictions to licensed downstream reuse.
- Human notes carry a stable account ID, separate from their display author.
  ReviewStore checks current account role and note ownership in the same write
  transaction for edits, deletion and revision decisions. Reviewers manage their
  own notes; administrators manage all. Legacy notes with unknown ownership are
  admin-managed, and recreated usernames do not inherit deleted accounts' notes.
  Shared pipeline findings retain their collaborative decision workflow.
- AuthConfig owns session duration/epoch and proxy configuration. Shared login
  tokens and legacy signed role cookies are unsupported. Bootstrap initializes
  only an empty user table and never overwrites account passwords. Production
  needs an existing account or explicit first-admin credentials. Publishing
  transport uses an ordinary administrator account through the session API.
- Request admission precedes JSON parsing: ordinary write bodies have declared
  and streamed byte limits, deadlines and bounded concurrency. Admin uploads
  retain separate streaming admission, byte limits and a read deadline; archive
  verification runs outside the ASGI event loop. Login username and address
  budgets are independent; a successful login resets only its own username.
  Public book reads have per-address/global budgets and a concurrency cap.
  All limiter maps are bounded and expire idle entries without whole-map scans.
- Web publication reads share a bounded revision verification cache. A validated
  inventory rejects absent assets before opening payload files. Cache hits
  require an unchanged complete filesystem fingerprint (including inode and
  change time); misses execute full content verification and reject concurrent
  changes. Upload/promotion invalidates cached verification. Pipeline/CLI and
  upload verification remain uncached, and file hashing uses bounded reads.
- Packaging owns generated deploy artifacts only. Resolved input/output
  overlap is rejected before any destructive operation. Existing content is
  replaced only after a complete staged package has been built.

## State and Failure Rules

Use explicit pending/running/complete/failed/waiting-review states with input
fingerprints and output hashes. Interrupted running records are retryable;
failed output is not reused. Do not skip upstream validation because a final
export exists. A preview must not overwrite real artifact provenance.

Audio manifests checkpoint all planned/reusable entries before synthesis and
each outcome immediately afterward, including untouched reusable entries during
a repair. Checkpoint failure stops further spending. Byte/sidecar verification
and staged replacement remain mandatory. Combination prerequisites are checked
before narration, and publication requires all current chunks. Manifest version 4
requires audio, text and character-timing sidecars as one recoverable replacement.
Timing binds to the exact audio/text/request hashes; reuse validates every binding.
Portable media indexes, inventories and review packages include timing files.
Timing remains clip-local; combined offsets require actual clip durations and any
subsequent edit map. Version 4 rejects untimed earlier provenance; it also participates
in the production audio-stage fingerprint. Local checkpoints cannot guarantee
exactly-once billing if a response is lost or an interruption precedes recording it.

Dramatic scripts have chapter-local source/request fingerprints covering the
actual rendered prompt, cast, model, token limit and stage implementation. The
free preview is read-only; execution holds the shared book lock. Complete,
validated JSON is the generation checkpoint; readable text is a derived export
that can be restored without a provider call. Valid manual script edits survive
reuse, while changed inputs require explicit replacement of edited scripts.
Schema v2 editorial revisions archive the previous JSON and retain generation
provenance; a separate revision record binds the accepted current request.
Upgrades require unchanged source and an expected previous artifact byte hash.
Generation rejects a concurrent input/script change before publication. Failed
or truncated responses preserve earlier output. No script completion record
claims that audio exists or that inferred speaker assignments are verified.

Manual draft edits are downstream inputs; they must trigger fresh assembly,
alignment, audio, and graphics without forcing an unchanged-source draft to be
overwritten. A source change does require a fresh draft. Relevant prompt and
model settings belong in request fingerprints.

Media review indexes use safe relative file paths and stable target ids plus
content revision hashes. Audio targets include finite nonnegative timestamps;
graphic targets identify the frame/panel. Missing targets become orphaned;
revision changes become stale. Media comments must never be accidentally
consumed as paragraph-edit instructions.

## Common Change Patterns

- New stage: implement and validate its outputs, declare dependencies and
  settings, register it with the runner, add CLI/docs and resume/failure tests.
- Changed source/draft/settings: compare authoritative fingerprints, execute
  only affected stages, refresh review indexes and downstream provenance.
- New review target: update producer/index schema, ArtifactStore, comment
  validation/storage/export, client rendering, packaging, and security tests.
- Packaging changes: validate resolved boundaries first, stage complete
  artifacts, replace owned outputs, test failure preservation and overlays.

## Preparation and Publication Boundaries

`prepare_skips` mutates split chapter text and plan.json, and repair mutates
drafts. These cannot be independent immutable DAG outputs with hashes captured
before their consumers edit them. Preserve pristine prepared inputs, or group
each mutation family under one owner and record final hashes at its boundary.
Refresh `.orig` backups when source changes so old text cannot overwrite new
splits. Reapplying changed cuts must also remove previously injected kernels.

Generation-request provenance and accepted draft revision are separate facts.
An unchanged valid request may retain a human-edited draft; downstream work uses
the current prose hash. Missing provenance cannot prove a legacy draft came
from current source. An explicit adoption/validation policy must protect such
drafts without silently blessing them or overwriting them.

The runner validates all required drafts before assembly, because existing
standalone assembly deliberately writes partial work and published copies.
Stage adapters inspect returned failures/refusals as well as exceptions. A
critic's completed report and a creative-quality approval are different states.

Review publications identify immutable text/media revisions and exported
feedback preserves those anchors. Repeated remote imports merge stable comment
IDs and update changed records while preserving the review-apply ledger. The
normal loop is generate → publish review → asynchronous comments → import →
apply eligible feedback → regenerate → republish. It does not pause by default.
Public release is an explicit promotion of a complete selected revision, with
separate release history. Subsequent feedback remains permitted after release.
Transport is configurable and callable from CLI; offline tests replace remote
I/O. This task does not execute a deployment or schedule a live sync job.

## Pipeline findings and repair evidence

`repair_memory` owns evidence validation and replay of historical local patches.
Both generation and `pipeline_review` packaging use that verified history. Each
generation pass receives an explicit history prefix, so resuming an interrupted
run cannot accidentally consume artifacts from its later passes. Adjudications
retain stable pass/finding IDs, reasons and evidence; recurring findings cite
those IDs, and reopening a rejected finding requires a reason.

Confirmed patches create version-2 requirements from a normalized token diff of
their old/new strings. Only changed wording becomes a mechanical check: unique
additions must remain present, and uniquely removed wording must remain absent.
Unchanged locator text and surrounding quotes are excluded. No padding binds a
deletion to its surviving neighbors. Common/repeated fragments and punctuation
changes retain their historical patch and narrative obligation for semantic
review, without imposing a global occurrence count. A positive check needs one
surviving copy, so removing an accidental duplicate is permitted. These checks
do not prove speaker attribution or semantic fidelity; the critic assesses every
requirement against the current prose.

`repair_memory` also owns explicit supersession validation and requirement
evolution. An active requirement may be replaced only by a confirmed current
finding that references its earlier decision, an actual linked local patch and
exact current central source AND revision evidence. For mechanical requirements,
the linked patch must change previously satisfied guarded wording. The obsolete
requirement remains in memory with `superseded_by` provenance and its replacement
requirement IDs. Independent review must explicitly report `superseded`, with
current source/revision evidence, before that change clears a quality blocker;
`regressed`, `uncertain`, or a missing assessment continues to block readiness.
An active guard cannot be retired by the critic alone. Present/absent conflicts
are exposed in context rather than asking generation to satisfy both.

Existing raw history is re-derived under this policy without altering saved
prose, review snapshots, or historical package IDs. Only passes that actually
record a supersession add `guard_updates` to public history. Generation and
publication replay the same validation path, including supersession evidence.

`fidelity_closure` owns the bounded material-finding loop after the full runner's
two initial repair passes. Before selecting each round, `book_feedback` invokes
the whole-book critic against the complete frozen draft map. New-run and
completed-edition continuation use the same path; continuation supplies the
verified baseline's prior book report, and later rounds supply the preceding
assessment. Clearing a previous material finding requires exact current retained
evidence and an explicit resolution reason.

Missing/distorted claims and planned omissions with broken/uncertain continuity
must identify retained target chapters by exact paragraph quotes and local repair
rationales. An empty target list requires a visible blocked reason; it never
means acceptance or authorizes a plan change. `book_feedback` persists separate
candidate reports under `fidelity/closure_input_NNN/`, preserving the original
reviews. Each injected finding retains the whole-book finding, synopsis citation,
target quotation and omitted-source citations. Multi-paragraph source excerpts
are split into independently validated paragraph citations. Candidates are
adjudicated by the ordinary repair stage; confirmation requires original source
and current target evidence, not just a synopsis claim. Plans/targets remain
unchanged, and necessary bridges go only into retained chapters.

Material book findings also supply `context_evidence` as retained segment IDs and
exact paragraph quotations, independently of the proposed edit location. Routing
adds these documents (and their source partners) to the frozen repair context.
Missing context needs a visible `context_blocked_reason` and cannot trigger a
speculative repair. Printed chapter numbers are never used as segment keys.
The book critic receives verified previous adjudications, including chronology,
viewpoint or protected-ending objections, and reselects safe retained targets.
Uncertain adjudications can supply validated `routing_feedback`: requested source
or retained revision IDs and exact quoted `suggested_targets`. Requested context
and suggested target documents reach the next chapter review and repair; the
whole-book assessment sees the objections before selecting its next targets.

The book critic sees current material chapter findings and may explicitly link
duplicates at the same affected passage. The router groups those claims under a
single book candidate, retaining independent claims in `related_findings` and
all evidence. Unknown IDs, different affected passages, missing rationales or
assigning a claim to multiple groups fail validation. Independent concerns remain
separate; removing an injected candidate restores its independent claims unless
a subsequent chapter review has explicitly resolved them. No fuzzy textual
similarity test decides whether two editorial claims mean the same thing.
Location validation resolves the book target's unique paragraph in the frozen
draft and requires the chapter citation to name that same paragraph as well as
overlapping wording. Repeated quotations elsewhere cannot authorize grouping.

Fresh routing removes superseded injected candidates while preserving independent
chapter findings and their original verdict. The reserved `whole_book` origin
cannot be emitted by a chapter critic. Book candidate IDs retain `B<sentence>`
when available; collisions with chapter IDs receive the first unused numeric
suffix, starting at `_2`. Allocation is deterministic, and chapter IDs and their
history links are retained even when a chapter claim is grouped. New continuations
reserve labels from assessment-only rounds as well as actual repairs, so a prior final input report
cannot be overwritten by the next continuation. Interrupted continuations reuse
their recorded start label and provider responses.

An explicit `--refresh-reviews` continuation reassesses all retained chapters
before closure. It uses the same `full_run.review` stage and frozen baseline
drafts, carrying the baseline findings, dispositions and verified repair history.
The continuation record binds the refresh setting and a deterministic
`closure_refresh_NNN` label to its reserved start round. Interrupted refreshes
replay through the same provider journal; scope cannot change during resume.
Only after every refreshed report succeeds does the ordinary whole-book/repair
loop run. This option shares existing call, cost and repair-round limits and
does not repeat planning or initial drafting.

`finding_policy` defines materiality independently of the critic's priority.
Every new chapter finding must classify reader impact. Reader confusion,
meaning changes, and unresolved uncertainty about material impact are blocking
candidates; validation preserves a lower reported priority while promoting the
operational priority to `must_fix`. Selection and readiness use the same policy.
Independent source-backed adjudication remains necessary before any edit.
`should_improve` findings on reader-facing axes (setup, referents, dialogue,
facts, viewpoint and interpretive structure) also enter adjudication even if
classified as literary losses. A critic's suggestion that the reader can imagine
an offstage premise cannot veto review of an explicit source premise removed
from a retained response. Coherent literary `tradeoff` findings and voice-only
improvements remain nonblocking unless already `must_fix`, materially classified,
or needed to resolve a repair guard.

On continuation, historical lower-priority findings without impact classifications
are reassessed against frozen drafts under a new `closure_impact_NNN` label.
Every follow-up critic, in fresh runs and continuations, must explicitly retain/link
or dismiss every prior finding with current source and revision evidence. Multiple
prior IDs may link one current finding. `history_checks` also accounts for every
rejected or uncertain adjudication, consistently linked through `history_ids`;
reopening a rejection requires a reason. Exact recurring claims cannot escape
those links by changing IDs. `prior_dispositions` carries the preceding critic's
checks into later assessments. These are evidence-backed decisions, not blanket
suppression: new evidence can reopen a claim and unresolved uncertainty stays
blocking. Old reports are unchanged; missing impact
assessments block readiness, and an interrupted assessment stays resumable under
the provider journal and existing cost/call limits. Repair rounds remain bounded.
Package reconstruction respects its recorded typography advisory version when
verifying a published baseline, so new presentation advisories cannot invalidate
older immutable history or weaken its identity comparison.

The loop repairs chapters with chapter/book must-fix candidates or repair
regressions/uncertainty, then re-reviews all consumers
of changed revision documents. This includes adjacent and reverse-dependency
chapters. Unaffected reviews are copied into the consolidated final pass. Final
repairs must cite a confirmed current finding or an earlier repair requirement;
nonmaterial lower-priority findings are included only when their historical
decision links address an unresolved requirement or guard conflict. Unrelated word-count cuts
are prohibited. Current repair contexts and independent reviews carry the source
documents referenced by whole-book repair history, including omitted chapters;
continuation reconstructs those documents from current, provenance-checked inputs.
Legacy history/package identity remains unchanged.
New replacement validation rejects identical old/new text before counting a
confirmed finding as repaired, using the existing bounded response-correction
path. Punctuation changes and deletions remain valid edits. Historical replay
retains its prior contract so existing snapshots, including recorded no-ops,
remain verifiable without migration.

`fidelity_closure.json` records selected,
changed, reviewed and reused chapters, failed validations, draft hashes and the
stop reason. Adjudications are independently reassessed even when no prose changed,
so rejections can be resolved and unsafe book targets can move. An identical
repair attempt (same candidate evidence, documents and outstanding repair checks)
stops as `no_progress`; invalid repairs remain visible. The default two additional rounds
and the run's existing cost/call caps remain independent limits. Chapter and
whole-book repairs share this single round budget. The whole-book critic
reassesses after the final allowed round; it can expose blockers but cannot
spend another repair round. `resolved` requires chapter clearance and a book
`ship`; an unrouteable book concern is `book_review_blocked`. Zero configured
rounds still assesses and reports whole-book concerns without editing prose.
Incomplete book assessment remains an explicit resumable failure.

Whole-book assessments and their preceding feedback are retained under
`book_reviews/`. `book_feedback.json` binds the latest result to draft, source,
plan, synopsis and prompt fingerprints plus the report hash. `finish` reuses
that report only for matching inputs and copies it into the final book critic
artifact. It cannot certify an old report after an edit, and does not issue a
duplicate final critique. The provider journal remains responsible for exact
response reuse across interruptions; no new provider cache was introduced.

Execution completion and editorial readiness are separate. Full-run results
and the run CLI report `needs_review` (exit 2) for material quality blockers.
An immutable snapshot still records its stages as execution-complete, retaining
the explicit quality blockers. Neither status grants release approval. A
book-critic hold, missing protected text and word-target misses remain visible
when the bounded loop cannot resolve them. The book critic
classifies planned omissions separately, checking exact evidence in actually
omitted chapters and retained prose before accepting their continuity.
The critic owns the shared status vocabulary and request builder; production
validation and cache auditing consume those same definitions. Production's
critic fingerprint includes the actual inclusion/source context.

Explicit `--continue-review` verifies a completed full-run edition and freezes
source, preparation, preservation and review/history inputs before further paid
work. It resumes from snapshot prose without planning or drafting. A continuation
records its baseline revision; completed snapshots carry `continued_from` so a
crash after committing the new result can finish bookkeeping without another
repair loop. The continuation separately records hashes of the final drafts
before installing them; resetting round progress during a retry cannot lose
that provenance. Saved responses handle intermediate retries. Unexpected local text
or input changes fail before generation. Once the edition enters human feedback
processing, that existing workflow owns further changes.

The full-run producer emits `pipeline_review.json` alongside its final snapshot.
The provider-free `prepare-review` command can add the same package to an older
completed run after verifying the prior inventory, current review context,
evidence and historical patch replay. It preserves text identity and all prior
snapshot files. Stable item IDs bind the item and reviewed chapter context.

Hosted publication imports these chapter-scoped items idempotently into
ReviewStore. ArtifactStore supplies their immutable evidence and initial review
response. The ordinary revision-decision API owns dismissal/acceptance, reopening,
requests and decision history; no second decision store or generation API is
introduced. Historical views filter pipeline items by the selected snapshot.
Publication retries preserve decisions, and an unsuccessful pointer promotion
cannot expose a newer snapshot's items in an older view.

Pending/dismissed/accepted/reopened items do not request generation. Explicit
change requests use the existing complete feedback feed and externally invoked
review-sync pipeline. Later production snapshots retain the original evidence
and publish fresh review-apply responses requiring new acceptance. The website
never launches a pipeline rerun.

The chapter view starts with prose. Compact outstanding suggestions follow the
text and are reachable by a header jump button. Completed repairs, accepted or
outdated findings, detailed critic records and draft diagnostics live in a
collapsed Review history panel. This is a presentation split over the existing
items and decision API, not a separate queue or status schema. Moving an item
after dismissal/reopening retains focus and reveals its destination; history
disclosure persists during rerenders of the same chapter and resets on navigation.
Source citations use reader-facing source/earlier-draft/reviewed-draft labels.
Visible source and abridged paragraph numbers start at one, matching critic
records; persisted alignment indices, note anchors and `?p=` links remain
zero-based. The client indexes current source/draft text once per chapter load
and links citations only when their normalized quote identifies one paragraph
in the same chapter of the selected edition. Source repeats across aligned
blocks are deduplicated by source index. Missing/ambiguous quotes, earlier-draft
documents and other-chapter citations keep their recorded context without a
guessed destination. Links pin the edition, clear hiding filters and focus the
passage; `?s=` also opens cut source material when required.

## Full-run feedback refresh

`production_origin.FullRunOrigin` verifies a completed full-run publication and
its source provenance before the common production runner accepts its prose.
New full-run snapshots include source/metadata/chapter inventories; existing
workspaces use their original `run.json` source hashes and immutable alignments.
Preparation bytes and all source chapters must still match. The adapter records
the origin revision explicitly rather than claiming the standard drafting stages
produced this text. It never reruns planning, drafting or automatic coherence
repair during a feedback refresh. Source/plan changes require a new full run.

Preflight validates provenance, complete accepted drafts and requested settings
before feedback application. An unchanged publication is reused directly. After
feedback, the common runner owns assembly, criticism, validation, alignment,
optional media and snapshot publication, with its normal retry records. Only
changed chapters need new alignment. Unchanged text can reuse verified origin
outputs when publishing a skipped response. Quality records measure current
targets/protected passages and label the original fidelity review as historical.
Completed full-run resume returns the latest successful feedback snapshot.

`production_state.text_revision` owns the text identity for both producers and
feedback eligibility. Existing snapshot IDs remain immutable; legacy book notes
can match through verified plan and retained-draft hashes. Paragraph response
freshness is shared by hosted decisions and local apply: a removed target needs
its recorded final chapter hash, while present targets need verified passage
bindings. A finding missing from the selected package yields HTTP 409 before
decision storage, preserving its older-edition history.

## Missing Data and Forbidden Fallbacks

- Missing/corrupt provenance or output is not successful reuse; preview must
  never create a successful stage record or overwrite generated provenance.
- A source/settings change cannot be hidden by an existing draft/group file.
- A partial audio/graphic directory is not a complete selected output branch.
- A media target omitted from a newer whole-book overlay must not fall back to
  old baked media. Serve only validated manifest IDs and confined relative paths.
- A stale imported comment must not be silently rebound to current prose.
- Two sibling directory renames are not one atomic transaction. Packaging must
  stage, back up and roll back on failure, and describe crash limits truthfully.

## Critique Outcome

Ready for implementation; no new human approval gate. The concrete ownership,
failure and proof ambiguities above are resolved in this contract and the M1
brief. Source/API facts are in [IMPLEMENTATION-NOTES.md](IMPLEMENTATION-NOTES.md).
Remaining implementation choices: legacy draft adoption UI, publication
transport configuration, integrated graphic schema, and installed resource
layout. These are bounded engineering decisions, not reasons to defer the
authorized outcomes. Live provider quality and hosted deployment remain
explicitly outside offline proof.
