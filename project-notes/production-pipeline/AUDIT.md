# M1 — Artifact safety and completion audit

## 2026-10-14

### Verdict

M1 is exposed and substantially implemented, but does not yet pass all three
audit dimensions. Packaging, draft completion/status reuse, and alignment
freshness satisfy the scoped contract. Audio provenance and ordinary failure
preservation work, but rollback failure can delete the only recovery copy, and
the newly caught publication failure is invisible in the CLI's success result.
Resolve the two findings before marking M1 complete. This audit does not certify
M2/M3 or the full project: runner, graphics integration, media review, hosted
feedback synchronization, and explicit public release remain outstanding.

Read README.md, CLAUDE.md, pyproject.toml, BRIEF.md, PROJECT.md, PLAN.md,
ARCHITECTURE.md, STATUS.md, the historical review, changed production code, and
the four new test modules. Existing model-default edits were excluded from M1.
No live calls, existing book/work mutations, production fixes, or commits were
performed.

### Findings

1. **[P2] Failed audio rollback deletes the previous successful chunk's backup.**
   - Evidence: `forage/audiobook.py:638`, `forage/audiobook.py:658`,
     `forage/audiobook.py:664`.
   - `_replace_chunk_output` stages replacements and recovery copies inside a
     `TemporaryDirectory`. If the audio rename succeeds, the sidecar rename
     fails, and restoring `0.old` also raises, exiting the context unconditionally
     deletes the recovery directory. The old audio is then permanently gone,
     while new audio and the old sidecar remain. The error path therefore breaks
     BRIEF AC6's preservation requirement. Packaging handles the corresponding
     failure by retaining recovery backups; audio should do the same and report
     their location. Add an offline regression for publication-plus-rollback
     failure, beyond the existing successful-rollback case.
   - Command used: rollback probe below. Observed `audio_after_failure: b'new
     audio'`, `sidecar_after_failure: previous text`, `recovery_backups: []`.

2. **[P2] Audio publication failures now return successful CLI status without a visible error.**
   - Evidence: `forage/audiobook.py:350`, `forage/audiobook.py:353`,
     `forage/audiobook.py:392`, `forage/cli.py:803`, `forage/cli.py:868`.
   - The new publication exception handler preserves the old public file, but
     stores the failure only in the manifest's `combine_error`. It neither
     increments a failure count nor exposes the error on `AudiobookResult`.
     The existing CLI prints `errors 0` and exits 0. Before this handler, a
     publication `OSError` propagated as failure. A requested replacement can
     now fail while automation and the operator receive success. Expose actual
     combination/publication failures through the result and CLI, with a nonzero
     exit and visible cause; preserve the intentional separate-chunk behavior
     where applicable. This also gives M2 an explicit failure contract instead
     of requiring it to infer success from the generated chunk count.
   - Command used: CLI publication probe below. Observed `cli_exit_code: 0`,
     `manifest_error_count: 0`, a nonempty publication error in the manifest,
     and `failure_visible_in_cli: False`.

### Completeness

- Truthful state: **exposed**, not release-verified; findings remain.
- BRIEF AC1: passed. Resolved overlap/aliases, IDs and selected-input confinement,
  malformed input, copy/rename failures, rollback backup retention, empty
  discovery, default selection, normal deploy layout, and one-book archive are
  covered. Two renames are correctly documented as not crash-atomic.
- BRIEF AC2: passed. Shared `LLMResponse` completion properties cover
  `max_tokens`/`length`, single/group/fallback/replay/reduced-thinking paths,
  empty responses, cut/success behavior, and assembly rejection.
- BRIEF AC3: passed. Disk results consult recorded checks; corrupt/missing
  group provenance cannot certify completion. Successful groups reuse once;
  failed groups preserve failure and retry at the next first-member pass.
- BRIEF AC4: passed. Embedded paragraph comparisons handle legacy caches;
  invalid caches regenerate. Source/read/provider/invalid mapping/write errors
  are reported and preserve the previous alignment. Integration proves current
  `ArtifactStore.chapter_view` and stale old comments after regeneration.
- BRIEF AC5: passed. Versioned request hashes cover effective synthesis
  settings, provider/context/request IDs. Byte hashes, sizes, sidecars and prior
  successful status gate reuse; neighbor changes invalidate stitched chunks.
- BRIEF AC6: **incomplete**. Preview separation, limits, failed generation,
  successful rollback, verified combination and ordinary publication failure
  preserve prior bytes. Findings 1–2 cover unresolved rollback and observable
  failure behavior.
- BRIEF AC7: **incomplete proof for findings 1–2**. Existing new regressions
  pass, and the historical script is explicitly retired. New permanent cases
  must prove both remediations.
- Completion matrix: first three M1 rows have broad offline proof, with the
  audio failure exceptions above; all M2/M3 rows remain pending.
- Implementation approach: steps 1–4 complete; step 5 incomplete on rollback
  preservation and failure visibility; step 6 needs the additional regressions.
- Done-when conditions: focused tests and diff check pass; full suite gate is
  recorded below. `[done] M1` in STATUS is premature while these findings remain.
- Files listed in brief: relevant owners changed; publication/web consumers and
  shared artifact I/O properly reused without unnecessary edits. No missing
  planned production component for M1 beyond the findings.
- Architectural intent: correct ownership and provenance mechanisms, with the
  two failure-contract gaps above. No competing cache/index framework added.
- Deferred items: no M1 scope may be silently deferred. M2/M3 are separate
  planned milestones, not proof of completion of the user's full request.
- Placeholder audit: no newly introduced placeholder implementation found;
  inspected success/failure branches, including the silent failure in finding 2.

### Verification

- Independently ran `.venv/bin/python -m pytest -q
  tests/test_artifact_safety.py tests/test_draft_completion.py
  tests/test_alignment_freshness.py tests/test_audiobook_reuse.py`:
  **162 passed in 1.35s**, exit 0.
- Independently ran `git diff --check`: exit 0.
- Full M1 gate, reported in STATUS and by the parent implementation session:
  `.venv/bin/python -m pytest -q`: **272 passed, 6 Docker tests skipped in
  2.08s**, exit 0. Not redundantly rerun by this audit.
- Both additional probes below used temporary trees and mocked providers/file
  operations. They made no live calls and did not mutate repository artifacts.
- Docker execution, live generation quality, and hosted deployment remain
  unverified; no release verification is claimed for them.

### Structural assessment

- Architecture: ownership is appropriate. LLM completion is centralized;
  alignment uses authoritative embedded inputs; audio owns request/output
  provenance; packaging owns staged output replacement.
- Abstraction: no competing state database or duplicated pipeline introduced.
  Audio's replacement helper needs the same recovery principle already used by
  packaging, without requiring a broad filesystem abstraction.
- Semantic families: single/group/replay completion and generated/reused audio
  use shared predicates. Rollback retention currently diverges between package
  and audio outputs (finding 1).
- Patterns: existing module/result conventions retained. The expanded
  `generate_audiobook` remains a long function with request construction,
  generation, combination and publication concerns; M2 should consume an
  explicit result contract, and further orchestration should not accumulate in
  this function.
- Integrity: fail-closed provenance checks are sound; finding 2 is a newly
  swallowed publication failure at the public command boundary.
- Scope: M1 changes are focused. Pending model/default/comparison work was
  preserved and not attributed to this milestone.

### Forward impact

M2 can build on the new completion/freshness contracts once the two audio
findings are fixed. It must also inspect alignment's returned errors and validate
draft completeness before existing partial assembly, as ARCHITECTURE.md already
requires. These existing API semantics are not M1 omissions. Small fix now:
retain recoverable audio backups and expose requested publication failure on the
audio result before the runner relies on it.

### Remediation mapping

- M1: retain audio staging/backups if rollback cannot restore the previous
  output; raise an error naming the recovery path; test intact backup bytes.
- M1: expose actual publication/combination failure to the caller and CLI;
  test nonzero exit and visible cause on failed requested publication while old
  public bytes remain intact.
- M1 audit follow-up: rerun the affected audio/CLI tests and the milestone gate
  after changes, append the resolution audit, then update STATUS and PLAN.

### Reproduction commands

Rollback failure:

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from forage.audiobook import AudiobookChunk, _replace_chunk_output
with TemporaryDirectory(prefix='forage-m1-audit-') as temp:
    root = Path(temp)
    audio = root / 'audio' / '0001.mp3'
    sidecar = root / 'chunks' / '0001.txt'
    audio.parent.mkdir(); sidecar.parent.mkdir()
    audio.write_bytes(b'previous successful audio')
    sidecar.write_text('previous text\n')
    chunk = AudiobookChunk('0001', 'new text', sidecar, audio, 'unused')
    original_replace = Path.replace
    def fail_sidecar_and_restore(self, target):
        if self.name in {'1.new', '0.old'}:
            raise OSError('injected publication/rollback failure')
        return original_replace(self, target)
    try:
        with patch.object(Path, 'replace', fail_sidecar_and_restore):
            _replace_chunk_output(chunk, b'new audio')
    except OSError as error:
        print(type(error).__name__, str(error))
    print('audio_after_failure:', audio.read_bytes())
    print('sidecar_after_failure:', sidecar.read_text().strip())
    print('recovery_backups:', list(root.rglob('*.old')))
PY
```

Publication failure:

```bash
.venv/bin/python - <<'PY'
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from typer.testing import CliRunner
from forage import audiobook, cli
from forage.artifacts import Book
with TemporaryDirectory(prefix='forage-m1-cli-audit-') as temp:
    root = Path(temp)
    source = root / 'books' / 'sample' / 'source.txt'
    source.parent.mkdir(parents=True)
    source.write_text('Original book')
    (source.parent / 'abridgment.txt').write_text('New narration')
    public_audio = source.parent / 'audiobook.mp3'
    public_audio.write_bytes(b'old public audio')
    book = Book('sample', source, {}, root / 'work' / 'sample')
    def combine(paths, output_path, **kwargs):
        output_path.write_bytes(b'new combined audio')
        return output_path, None
    original_replace = Path.replace
    def fail_publication(self, target):
        if target == public_audio:
            raise OSError('injected publication failure')
        return original_replace(self, target)
    with patch.dict('os.environ', {'ELEVENLABS_API_KEY': 'offline'}), patch.object(cli, 'load_book', return_value=book), patch.object(audiobook.ElevenLabsClient, 'text_to_speech', return_value=(b'new audio', {})), patch.object(audiobook, 'combine_audio_chunks', side_effect=combine), patch.object(Path, 'replace', fail_publication):
        result = CliRunner().invoke(cli.app, ['audiobook', 'sample', '--voice-id', 'fixture'])
    manifest = json.loads((book.work_dir / 'audiobook' / 'audiobook_manifest.json').read_text())
    print('cli_exit_code:', result.exit_code)
    print('manifest_error_count:', manifest['error_count'])
    print('manifest_combine_error:', manifest['combine_error'])
    print('failure_visible_in_cli:', 'publication failure' in result.output)
PY
```

# M1 — Resolution audit

## 2026-10-14

### Verdict

**M1 passes functional, structural, and forward-impact review against its
bounded offline acceptance contract.** Both findings from the initial audit
above are resolved. This verdict covers M1 only. M2/M3, live-provider quality,
Docker execution, hosted deployment, and a public release are not certified.

### Findings and resolution evidence

1. **Original finding 1 resolved: failed audio rollback retains recovery bytes.**
   - `forage/audiobook.py:645` creates an explicitly managed staging directory;
     `forage/audiobook.py:677` retains it on restore failure and raises an
     `AudiobookError` identifying recovery paths; cleanup at
     `forage/audiobook.py:688` respects that decision.
   - Repeated the original simultaneous sidecar-publication/backup-restore
     failure injection, adapting the exception handler to the new
     `AudiobookError`. Independently asserted exactly one `0.old` backup,
     original audio bytes intact, old sidecar intact, and the backup's exact
     path included in the error. All assertions passed.
   - Permanent proof:
     `tests/test_audiobook_reuse.py:392` additionally restores the retained
     backup to demonstrate that the reported path is sufficient for recovery.

2. **Original finding 2 resolved: requested combined-output failure is explicit.**
   - `forage/audiobook.py:66` adds `AudiobookResult.combine_error`, populated at
     `forage/audiobook.py:411`; incomplete narration, combine errors and
     publication errors populate this field. `forage/cli.py:804` exits nonzero,
     and `forage/cli.py:873` displays the cause.
   - Reran the exact original CLI publication probe from the preceding audit.
     It now exits **1** and displays `combine_error` with the injected cause.
     The original probe's contiguous substring check prints `False` at the
     default 80-column width because Rich wraps `publication` and `failure`
     across lines; inspected the captured output and asserted both fragments
     and the error label are present. This is formatting, not a hidden failure.
   - `error_count` remains the number of failed synthesis chunks, correctly 0
     when synthesis succeeds and publication fails; the separate result field
     and nonzero CLI result now preserve both facts.
   - Permanent proof: `tests/test_audiobook_reuse.py:425` covers publication,
     returned/raised combination errors and limited incomplete output with
     visible causes, nonzero exits and preserved public bytes.
     `tests/test_audiobook_reuse.py:468` proves explicit `--no-combine` succeeds.

### Completeness

- Truthful state: **release-verified for the scoped M1 offline contract**;
  this is not certification of a hosted deployment or completion of the full
  production-pipeline project.
- BRIEF AC1–AC5: prior passing assessments remain valid; these components were
  not changed by the remediation.
- BRIEF AC6: passed after both audio failure-contract repairs.
- BRIEF AC7: passed. Six new permanent offline regression cases cover the
  remediations, the historical defect script remains retired, and the final
  full gate passes.
- Completion matrix: M1's three rows pass; all M2/M3 rows remain outstanding.
- Implementation steps and done-when conditions: all M1 items satisfied within
  the explicit offline scope. STATUS records the final gate and uncommitted
  working-tree state. No M1 deferral or placeholder remains.
- Files/architecture: repair remains in the owning audio result, output
  replacement helper and CLI, with matching tests and README/help updates.

### Verification

- Independently ran `.venv/bin/python -m pytest -q
  tests/test_audiobook_reuse.py`: **50 passed in 0.56s**, exit 0.
- Independently ran `git diff --check`: exit 0.
- Independently reran both original failure scenarios as described above, using
  temporary trees and mocked providers/file operations only.
- Final full gate from the implementation session and STATUS:
  `.venv/bin/python -m pytest -q`: **278 passed, 6 Docker tests skipped in
  7.04s**, exit 0. Not redundantly repeated by this focused resolution audit.
- No live requests, existing book/work mutations, production fixes, dependency
  installations, or commits were performed by this audit.

### Structural assessment

Architecture, abstraction, semantic families, integrity and scope pass for M1.
Audio and packaging now both retain recovery artifacts when rollback cannot
finish. The audio result exposes completion failure without redefining the
chunk-generation counters. Explicit separate-chunk operation remains valid;
requesting combined publication now requires that output to succeed, documented
in README and CLI help. No new placeholder or silent-success branch was found
in the repaired paths.

### Forward impact

M1 is ready for M2 consumption. The runner should inspect both `error_count`
and `combine_error`, and the existing structured alignment/draft failures, as
planned. No additional M1 remediation is required. The earlier advisory about
keeping new orchestration out of the already long audio function remains an
implementation guide for M2, not a blocking M1 defect.

# M2 — Unified production independent audit

## 2026-10-14

### Verdict

**FAIL pending three corrections.** M2 exposes the proposed production,
optional-output, installed-resource and local-publication contracts, with
substantial offline coverage. Three independently reproduced cases violate
generation/accepted-revision ownership or fail-closed quality handling. They
prevent certification across functional correctness, integrity and forward
impact. This is the complete M2 audit, not certification of a tested subset.
M3's hosted transport/media review and live provider quality remain outside M2.

### Findings

1. **[P1] Changing audiobook metadata regenerates text and replaces an accepted
   human revision.**
   - Evidence: `forage/production.py:252` hashes the entire `book.metadata`
     dictionary into the split identity; `forage/production.py:355` includes
     preparation identity in every draft generation identity;
     `forage/production.py:377` archives and removes those drafts for regeneration.
   - Reproduction B below completes a text run, accepts a manual prose edit,
     then changes only `metadata.audiobook.voice_id`. The next text-only run
     succeeds but draft calls increase from **2 to 4**, and the active human
     edit is replaced. Its archive survives, but the current accepted revision
     is silently superseded for an unrelated synthesis setting.
   - Scope input fingerprints to the metadata actually consumed by each stage.
     Narration settings should invalidate audio, leaving source preparation,
     accepted prose and unrelated outputs intact. Prove this using a metadata
     change, not only the corresponding explicit runner option.

2. **[P2] A changed generation-unit ID misclassifies previously generated
   member drafts as legacy and blocks ordinary regrouping.**
   - Evidence: `forage/production.py:348` groups segments by the current group
     ID; `forage/production.py:360` looks up only that unit; the legacy branch
     at `forage/production.py:367` ignores other records that already own the
     same member paths.
   - Reproduction A below changes two previously generated standalone segments
     to group `g001`. Execution fails at `drafting` with “legacy drafts lack
     provenance; use --adopt-existing”, despite successful generation records
     for both members. The existing group-model-change regression only changes
     inputs under an unchanged group ID and does not cover this transition.
   - Recognize prior ownership of member artifacts across regrouping, splitting
     and renamed units; archive and regenerate affected known units. Reserve
     legacy adoption for genuinely unowned existing files. Do not bless old
     output under the new grouping merely to get past the guard.

3. **[P2] A malformed/error signature-critic response becomes a successful
   iteration and allows a completed snapshot.**
   - Evidence: `forage/critics.py:88` validates termination but not the returned
     critic schema; `forage/critics.py:94` and `forage/critics.py:96` default
     missing verdict/findings to `pass` and `[]`. `forage/iterate.py:85` then
     derives a pass from that empty list, which the new adapter accepts at
     `forage/production.py:423`.
   - Reproduction C below uses the real signature critic/iteration path with
     only its provider boundary mocked to return
     `{"error":"cannot evaluate this chapter"}` and a normal stop reason.
     The run reports `success=true`, quality `complete`, both iterations
     `pass`, and produces a review revision.
   - Validate the required critic object/fields and returned errors before
     recording success or deriving editorial verdicts. A valid empty findings
     list may pass; an absent/invalid findings field or explicit technical
     error must fail quality and block assembly/media/snapshot. Add permanent
     malformed/error/refusal tests through the real iteration adapter.

### Reproduction evidence

Exact command run from `/mnt/data/forage`; all fixtures use temporary
workspaces and mock provider boundaries. The fixture also forbids unexpected
live Anthropic/OpenAI calls. These probes were run against the audited M2
implementation before remediation:

```bash
.venv/bin/python - <<'PY'
import importlib.util, json, tempfile
from pathlib import Path
import pytest
from forage import production as p
from forage.production_state import atomic_json
from forage.llm import LLMResponse
spec = importlib.util.spec_from_file_location('audit_fixture', 'tests/test_production_runner.py')
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)

# A: known singleton -> new group identity.
with tempfile.TemporaryDirectory() as d, pytest.MonkeyPatch.context() as mp:
    book, calls = t.pipeline.__wrapped__(Path(d), mp)
    t.run_ok(book)
    path = book.work_dir / 'plan.json'
    plan = json.loads(path.read_text())
    for segment in plan['segments']:
        segment['group_id'] = 'g001'
    plan['merged_groups'] = {'g001': {'member_ids': ['001', '002'],
        'combined_target_word_count': 100, 'combined_source_word_count': 1000}}
    atomic_json(path, plan)
    result = p.run_production(book)
    print('A', result['success'], result['failed_stage'], result['stages']['drafting'])

# B: narration-only metadata must preserve accepted prose.
with tempfile.TemporaryDirectory() as d, pytest.MonkeyPatch.context() as mp:
    book, calls = t.pipeline.__wrapped__(Path(d), mp)
    t.run_ok(book)
    path = book.work_dir / 'segments/001.md'
    path.write_text('Human accepted revision.\n')
    t.run_ok(book)
    before = calls.copy()
    book.metadata['audiobook'] = {'voice_id': 'a-different-narrator'}
    result = p.run_production(book)
    print('B', result['success'], before['draft'], calls['draft'],
          path.read_text() == 'Human accepted revision.\n')

# C: real critic/iterate code must reject provider JSON errors.
with tempfile.TemporaryDirectory() as d, pytest.MonkeyPatch.context() as mp:
    book, calls = t.pipeline.__wrapped__(Path(d), mp)
    mp.setattr('forage.critics.complete', lambda **kw: LLMResponse(
        '{"error":"cannot evaluate this chapter"}', 'mock', 1, 1, 0, 'stop'))
    result = p.run_production(book, {'iterate': True})
    quality = json.loads((book.work_dir / 'production_quality.json').read_text())
    print('C', result['success'], result['stages']['quality']['status'],
          [row['final_verdict'] for row in quality['iteration']],
          bool(result['review_revision']))
PY
```

Observed outcomes: A `False drafting` with the erroneous legacy-adoption
failure; B `True 2 4 False`; C `True complete ['pass', 'pass'] True`.

### Completeness

- **Truthful state: exposed; not release-verified.** All three findings require
  correction and acceptance proof before marking M2 complete. The prior
  `[done] M2` implementation status is not an independent acceptance result.
- BRIEF-M2 AC1: assessed free preview, explicit execution, output selection,
  models/workspace and stage reasons; implemented with read-only preview proof.
- AC2: stage-return validation, refusal/truncation handling, required draft
  gates, CLI nonzero status and visible book-critic holds are implemented;
  **missing malformed/error signature-critic handling (finding 3)**.
- AC3: atomic state, OS-released per-book lock, interrupted retry, verified
  inventories, unchanged reuse and independent optional branch preservation
  are implemented and covered by focused/full-gate tests.
- AC4: source/split/prompt/model bytes and mutable preparation are tracked;
  removed cuts restore pristine chapters and `.orig` cannot overwrite a new
  split. **Synthesis-only metadata incorrectly invalidates text (finding 1);
  changed group identities cannot resume normally (finding 2).**
- AC5: ordinary manual edits and `review_apply` check changes retain accepted
  prose without automatic repair, and refresh descendants. Changed generation
  archives drafts; explicit legacy adoption is exposed. **Accepted prose
  preservation is violated by finding 1; known regrouping is confused with
  legacy adoption by finding 2.**
- AC6: current work text is passed explicitly to audio; chunk totals/hashes,
  combined-output failures and required alignment success are validated.
  Chunk-only is explicit; no partial limit is exposed as complete production.
- AC7: real mockable storyboard/OpenAI image adapters, decoded image checks,
  full selected chapter coverage, per-frame resume, deterministic lettering,
  PDF/contact sheets and current-manifest membership are implemented. Model/
  style/size/density/lettering controls are exposed; installed graphics are
  exercised offline.
- AC8: explicit confined inventories, portable targets, immutable copied
  revisions, hash verification and separate atomic review/release histories
  are implemented. Later accepted revisions preserve historical snapshots;
  failed promotion leaves the release pointer intact. These are local APIs,
  as intended for M2.
- AC9: compatibility script is a thin shared-runner caller. Documented
  iterate/coherence/repair/pair/resume flags map to the shared implementation;
  unsupported arguments fail before execution. Standalone commands remain.
- AC10: source resources are copied by the build hook from their authoritative
  prompt/spec files; package paths are separate from workspace/replay writes.
  The recorded wheel test builds/installs without dependency resolution,
  runs outside checkout with `-I` and no `PYTHONPATH`, verifies the imported
  location/resources, free CLI plan and mocked graphics/PDF.
- AC11: the recorded M2 full gate passes, but it lacks regression cases for
  findings 1–3. README/help accurately describe asynchronous review, optional
  checkpoint, execution/cost boundary, adoption, resume and local promotion.
- Completion matrix: M2 runner/optional-media/distribution/local-publication
  portions are assessed above; **runner revision/failure cells remain failing**.
  M3 media comments, hosted sync, packaging/overlay integration and hosted
  release transport are explicitly scheduled in BRIEF-M3, not silently
  deferred M2 requirements.
- Approach/files: state, runner, media, graphic, publication and resource
  boundaries are implemented; relevant existing stage adapters, CLI,
  compatibility script, package setup, tests and documentation are updated.
  Done-when conditions are missing the three corrections and proof. No new
  requirement or judgment-call deferral is introduced by this audit.
- Placeholder audit: no production test-only dispatch, unconditional empty
  success or unimplemented M2 media adapter was found. Graphic cache parsing
  failures intentionally trigger validated regeneration. The signature critic
  defaults in finding 3 are a semantic silent-success defect.

### Verification

Independently ran the following focused positives after inspecting the owning
code and existing tests; **10 passed in 6.07s**, exit 0:

```bash
.venv/bin/python -m pytest -q tests/test_production_runner.py::test_full_text_resume_and_quality_hold tests/test_production_runner.py::test_manual_revision_preserves_draft_and_does_not_repair tests/test_production_runner.py::test_group_generation_bypasses_old_group_cache_after_model_change tests/test_production_runner.py::test_removed_cuts_restore_pristine_source tests/test_production_runner.py::test_review_apply_check_updates_preserve_accepted_prose tests/test_production_runner.py::test_both_real_media_branches_resume_after_edit tests/test_production_runner.py::test_optional_checkpoint_is_bound_to_accepted_text_revision tests/test_publication.py::test_release_is_explicit_and_independent_of_later_review tests/test_graphic_production.py::test_art_failure_retries_only_failed_and_later_frames tests/test_production_state.py::test_book_lock_is_process_safe_and_releases
```

Implementation gate evidence reviewed in STATUS/HANDOFF: `.venv/bin/python -m
pytest -q` reported **476 passed, 6 Docker skipped in 45.54s**, including the
installed-wheel test. CLI `--help`, `run --help`, `release --help`, legacy
script help and `git diff --check` were recorded passing. This audit did not
redundantly rerun that full gate. The three additional negative probes above
explain why a passing existing gate does not yet satisfy M2 acceptance.

No production edits, live requests, existing book/work mutations, dependency
installs, remote operations or commits were performed by this audit. Only this
append-only audit section was written in the repository.

### Structural Assessment

- Architecture/abstraction: stage execution, state/hash/lock, media schema,
  graphics and publication have the intended ownership; the compatibility CLI
  uses the shared runner. No second text pipeline or script-runtime import was
  found. Resource build copies preserve one authoritative source.
- Semantic families: singleton/group provenance needs prior artifact ownership
  across changed group IDs (finding 2), not a separate legacy path for already
  generated chapters. Stage fingerprints must distinguish text metadata from
  narration configuration (finding 1).
- Integrity: technical error responses must not become editorial approval
  through default field values (finding 3). Existing book-critic, alignment,
  media and immutable-snapshot error boundaries are materially stronger.
- Scope: changes serve the requested pipeline; pre-existing model-default
  edits were treated as preserved input, not attributed to M2 defects.

### Forward Impact and Remediation Mapping

M3 can consume the documented portable index and verified immutable snapshots,
but reliable feedback incorporation requires fixes 1 and 2 before its lifecycle
is certified. Otherwise a narration setting or revised cut/group plan can
replace accepted human text or stall a known book. Fix 3 prevents hosted review
from receiving a snapshot whose optional quality stage only appeared to run.

- M2 remediation: restrict metadata fingerprints to actual stage inputs;
  prove narration metadata preserves accepted prose and only refreshes audio.
- M2 remediation: resolve ownership across generation-unit changes; prove
  singleton→group, group→singleton and renamed/regrouped members archive and
  regenerate without legacy adoption.
- M2 remediation: validate signature-critic results at their owning boundary;
  prove malformed/error/refusal objects fail the real iteration path and block
  descendants while valid empty findings remain supported.
- Re-audit these corrections and their focused regressions; run the required
  owning gate after production changes, then append the resolution verdict.

# M2 — First remediation resolution audit

## 2026-10-14

### Verdict

**FAIL: one residual AC5 provenance defect remains.** All three original
negative scenarios now behave correctly, and 29 independently run remediation
tests pass. The new member-ownership approach also handles merge/split/rename
of known units. However, adding an unowned existing chapter to an already
recorded group bypasses the adoption requirement and replaces its prose. M2
cannot pass functional correctness/integrity and forward impact until that
remaining branch is corrected. This is an assessment of all original M2
criteria, retaining the first audit's unaffected coverage, not a subset pass.

### Findings

1. **[P1] An existing group record bypasses protection for a newly added,
   unowned member.**
   - Evidence at this audit: `forage/production.py:382` correctly identifies
     `unknown_existing`, but `forage/production.py:383` requires `not previous`
     to enter the adoption guard. The archive/regeneration path begins at
     `forage/production.py:393` when a prior record exists for the group ID.
   - Complete `g001` with chapters `001`/`002`, then add chapter `003` with
     human-authored prose and no provenance to that same group. A normal run
     reports success, regenerates all three drafts, and replaces the unowned
     chapter. Its old bytes are archived, but explicit adoption was required
     before replacing active legacy prose. The new regression for mixed
     provenance only uses a new group ID, so it does not exercise this branch.
   - Guard unknown existing members regardless of prior unit-ID records, before
     archiving or generation. Explicit adoption may accept the valid expanded
     unit as user-adopted; invalid member checks must still reject adoption.

Exact independently executed scenario, reduced to the residual probe:

```bash
.venv/bin/python - <<'PY'
import importlib.util, json, tempfile
from pathlib import Path
import pytest
from forage import production as p
from forage.production_state import atomic_json
spec = importlib.util.spec_from_file_location('audit_fixture', 'tests/test_production_runner.py')
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
with tempfile.TemporaryDirectory() as d, pytest.MonkeyPatch.context() as mp:
    book, calls = t.pipeline.__wrapped__(Path(d), mp)
    t.run_ok(book)
    t._set_group(book, 'g001')
    t.run_ok(book)
    plan_path = book.work_dir / 'plan.json'
    plan = json.loads(plan_path.read_text())
    plan['segments'].append({**plan['segments'][0], 'id': '003', 'title': 'Chapter 3'})
    plan['merged_groups']['g001']['member_ids'].append('003')
    plan['merged_groups']['g001']['combined_target_word_count'] += 50
    plan['merged_groups']['g001']['combined_source_word_count'] += 500
    (book.work_dir / 'chapters/003.md').write_text('The new chapter has its source. ' * 50)
    prose = book.work_dir / 'segments/003.md'
    prose.write_text('Unowned human-authored chapter.\n')
    atomic_json(prose.with_suffix('.checks.json'), {'status': 'drafted'})
    atomic_json(plan_path, plan)
    before = calls.copy()
    result = p.run_production(book)
    print(result['success'], result['failed_stage'], calls['draft'] - before['draft'],
          prose.read_text() == 'Unowned human-authored chapter.\n')
PY
```

Observed before the next correction: `True None 3 False`.

### Resolved original findings

- Original finding 1: **resolved**. `forage/production.py:252` no longer hashes
  the complete metadata object into split identity. The consumed fields are
  assigned to classifier, synopsis, cuts and plan at
  `forage/production.py:273`. Cross-checked against actual metadata reads in
  `chapter_classifier.py`, `summarizer.py`, `cuts.py`, `lean_plan.py`, and the
  draft/critic prompt paths; relevant genre, identity, preservation and plan
  settings remain dependencies. Audio/publication metadata is excluded from
  text generation. Original narrator-change probe now reports `True 2 2 True`:
  successful run, unchanged draft-call count, exact human bytes retained.
- Original finding 2: **original case resolved; adjacent AC5 case above open**.
  `forage/production.py:359` constructs prior member ownership and records
  members/previous units for regenerated drafts. The original singleton→group
  probe now succeeds; permanent tests also verify actual merged drafting,
  split and rename, archives, provider provenance and unchanged resume.
- Original finding 3: **resolved**. `forage/critics.py:33` validates identity,
  verdict, summary and required findings schema, including explicit error/
  refusal. `forage/critics.py:109` requires provider completion before this
  validation and writes successful artifacts only afterward. The validator
  matches `prompts/critic_signature.md`; no prompt-contract strengthening was
  invented for this fix. Original error-object probe now returns
  `success=False`, `failed_stage=quality`, quality `failed`, no review pointer.
  Valid empty findings pass, while valid findings can retain an editorial hold.

### Completeness and structural assessment

- Truthful state: **exposed, not release-verified** until the residual defect
  and its regression proof are resolved. No M2 acceptance item was descoped.
- AC1–AC3: prior assessment stands; error/refusal signature responses now
  satisfy the missing quality-failure contract. Preview, explicit execution,
  failures, locks, recovery and reuse remain covered.
- AC4: original invalidation/preparation coverage stands; synthesis-only
  metadata now leaves text and unselected/unaffected media intact.
- AC5: known group merge/split/rename and ordinary accepted revisions pass,
  but **expanded existing groups containing an unowned member still fail**
  the explicit-adoption contract.
- AC6–AC10: audio, complete graphics, local publication/release, compatibility
  wrapper and installed distribution retain the first audit's passing
  assessments; these boundaries were not changed by the remediation.
- AC11: the original gate is superseded by the recorded 505-test passing gate,
  including 29 remediation cases; the residual case lacks permanent coverage.
  README/help and HANDOFF describe the intended lifecycle accurately, except
  the member-protection assertion is not yet true for this one branch.
- Completion matrix/approach/files: all M2 components are implemented and
  assessed; the runner provenance cell and M2 done-when remain open. M3's
  explicitly separate hosted work remains unimplemented, as planned.
- Architecture/abstraction: fixes live with stage-input selection, draft
  ownership and critic schema validation. These are the correct owners.
- Semantic families/integrity: the remaining `not previous` special case
  splits the legacy protection rule by unit ID instead of artifact ownership.
  Correct it once at the shared guard. No additional placeholder, unrelated
  production edit or architectural shortcut was found in these corrections.
- Forward impact: preserve unknown active prose before M3 integrates imported
  reviews and changing plans. No new hosted/media interface change is needed.

### Verification and prerequisites

- Re-read final STATUS and HANDOFF-M2 and inspected all three corrections and
  adjacent tests. Initial onboarding remains applicable: README.md, CLAUDE.md
  and pyproject.toml were read in the original M2 audit; their repository/cost
  rules match this remediation. No Nova-specific build/test workflow applies.
- Verified installed prerequisites without changes: setuptools **68.1.2**,
  wheel **0.41.3**, pytest **9.1.1**, Pillow **12.3.0**.
- Independently reran the original three stimuli with temporary fixtures and
  mocked providers. All original outcomes now satisfy their intended contract;
  the residual probe above does not.
- `.venv/bin/python -m pytest -q tests/test_production_runner.py -k
  'generation_unit_members or regrouping_does_not or audio_metadata or
  publication_metadata or text_metadata or malformed_signature or
  valid_signature or truncated_signature'`: **25 passed, 59 deselected in
  13.55s**, exit 0.
- `.venv/bin/python -m pytest -q
  tests/test_production_runner.py::test_complete_shaped_signature_response_requires_provider_completion`:
  **4 passed in 1.10s**, exit 0. Covers `length`, `max_tokens`, `content_filter`
  and absent stop reason with otherwise complete-shaped critic JSON.
- `git diff --check`: exit 0. All audit tests finished in the foreground.
- Reviewed STATUS's owning gate: `.venv/bin/python -m pytest -q` => **505
  passed, 6 Docker skipped in 66.69s**, including installed-wheel proof. No
  redundant full-suite run was performed by this focused audit.
- Only this audit section was appended. No production edits, dependency
  installs, existing book/work mutations, live requests, remote actions or
  commits were performed.

### Remediation mapping

- M2: protect unknown members when extending an existing recorded group;
  prove no generation/archival before refusal, explicit valid adoption,
  invalid-check rejection and subsequent stable resume. Re-audit that guard
  and its focused regression before the final M2 pass.

# M2 — Final resolution audit

## 2026-10-14

### Verdict

**PASS for the complete M2 offline contract.** The remaining existing-group
adoption defect is resolved. All three original findings and the adjacent
provenance finding now pass functional, structural and forward-impact review.
This verdict inherits the complete AC1–AC11 assessment in the initial M2 audit
and the first resolution audit, with no outstanding M2 criterion or silent
deferral. It does not certify M3 hosted feedback/media review, Docker execution,
live-provider creative quality or a deployed public release.

### Findings and resolution evidence

No unresolved actionable M2 finding remains.

- The ownership guard at `forage/production.py:378` now runs for every unknown
  existing member, regardless of whether the current generation-unit ID has
  a prior record. It precedes both verified reuse at
  `forage/production.py:391` and archival at `forage/production.py:396`.
- Without explicit adoption, the expanded existing group fails at drafting
  before member mutation or generation. This preserves legacy prose rather
  than using the existing group record as authority over its new member.
- Explicit adoption at `forage/production.py:384` validates every required
  member. Valid adoption preserves bytes and records the whole unit as
  `user-adopted` with `generated=None`; it does not attribute old prose to a
  provider. Missing checks, truncated status and empty prose all fail before
  archival. This shared guard also covers new unit IDs and ordinary legacy
  adoption; known merge/split/rename regeneration still works.

### Independent verification

Re-ran the residual scenario from the preceding audit section with the same
temporary book, group `g001`, new chapter `003`, existing unowned prose and
`drafted` checks. Added snapshots/assertions for every file under `segments/`
and `.production/draft_history/`, all `draft_units` records and the review
pointer. The observed outcome is now:

```text
REFUSAL False drafting 0 True all draft/check/history/provenance/pointer bytes unchanged
ADOPTION user-adopted ['001', '002', '003'] no drafting; stable resume
```

After refusal, explicit adoption succeeded without drafting and preserved
chapter `003` verbatim. A following normal run made no further mocked provider
calls. The permanent regression also proves repeated refusal has no member
side effects and checks preservation of all group files after adoption.

Exact focused command independently run:

```bash
.venv/bin/python -m pytest -q tests/test_production_runner.py -k 'existing_group or generation_unit_members or regrouping_does_not or legacy_adoption'
```

Result: **9 passed, 79 deselected in 8.29s**, exit 0. This includes the four
new residual regression cases, known merge/split/rename, new-group mixed
ownership and ordinary legacy adoption. `git diff --check` also passed.
Foreground execution completed before this verdict.

Reviewed the final STATUS/LOG evidence: `.venv/bin/python -m pytest -q` =>
**509 passed, 6 Docker skipped in 64.27s**, exit 0, including isolated installed
wheel verification. That owning gate was not redundantly rerun. The preceding
independent audit already ran all 29 original remediation cases and the three
original negative probes successfully; this final change only moves/removes
the condition on the shared member-adoption guard.

### Completeness

- Truthful state: **release-verified within M2's explicitly offline scope**.
  Installed-package behavior and local revision/release artifacts are verified;
  this phrase is not certification of a hosted deployment or full-project
  completion.
- AC1: free plan inspection, explicit execution, selected outputs, options,
  workspace and stage explanations pass by the initial complete assessment.
- AC2: dependency/failure handling, required-draft gate, nonzero CLI failure,
  valid quality holds and malformed/error critic rejection pass.
- AC3: atomic records, process-safe lock, interrupted retry, intact-output
  verification, unchanged reuse and independent optional branches pass.
- AC4: actual content/settings invalidation and mutation-safe preparation
  pass; narration-only metadata no longer changes text provenance.
- AC5: accepted manual/review edits, archived regeneration, changed group
  identity, unknown legacy-member protection, deliberate adoption and stable
  resume now **all pass**, including an expanded existing group.
- AC6–AC7: current-text audio, complete chunk/combined validation, alignment
  completion, full selected graphics, provider adapters, per-frame resume,
  lettering and usable exports retain their passing assessments.
- AC8: portable validated indexes, immutable copied snapshots, independent
  review/release histories and verified explicit promotion pass.
- AC9–AC10: shared compatibility CLI, supported-option mapping, standalone
  stages, installed runtime/resources and workspace-local artifacts/cache pass.
- AC11: permanent regressions, final owning gate, installed-wheel proof,
  documentation/help and truthful offline limitations pass.
- Completion matrix: all M2 runner, optional-output, distribution and local
  publication/release cells are proven. M3 media review, hosted transport,
  packaging/overlay integration and continued hosted feedback remain the
  explicitly planned next milestone, not deferred M2 acceptance work.
- Approach, files, done-when: M2 steps and all three-dimensional audit
  conditions are met. No new M2 placeholder or unverified acceptance exception
  remains.

### Structural assessment and forward impact

Architecture and abstraction pass: member ownership is checked in the draft
owner before reuse/archive, with no added workflow or alternate generation
path. Semantic families are unified by the same legacy guard for existing and
new unit IDs. Integrity passes: no implicit provenance or provider generation
claim is manufactured, and failed adoption preserves active prose. Scope is
limited to the reported defect and its tests/documentation.

M2 is ready for M3 to consume its runner, accepted-text revisions, portable
media index and verified immutable-publication APIs. No interface rework or
additional M2 remediation is required by this audit.

The previously read README.md, CLAUDE.md and pyproject.toml onboarding and
verified build prerequisites remain applicable. No prerequisite installation,
production edit, existing book/work mutation, live request, remote operation or
commit was performed during this audit; only this section was appended.

# M3 — Hosted review and complete-project integration audit

## 2026-10-14

### Verdict

**FAIL: four confirmed correctness/integrity findings remain.** The operational
CLI, matching HTTP receiver, revision-aware media UI, import reconciliation,
local/installed packaging and full offline A→B→C lifecycle are implemented and
exposed. Independent negative probes found a false-success sync recovery path,
a release-only feedback failure, an archive expansion-limit gap and an
interrupted application that loses the durable decision history. These prevent
certifying the complete M3/project contract despite the passing owning suite.
This is a full criteria assessment, not a pass of a tested subset.

Read onboarding README.md, CLAUDE.md, pyproject.toml and requirements-web.txt;
PROJECT/PRD/ARCHITECTURE/PLAN/STATUS/BRIEF-M3/HANDOFF-M3 and prior M1/M2 resolution
audits. The main audit and two focused read-only child audits used only local
temporary books, real TestClient HTTP, mocked providers and injected failures.
No production code, dependencies, existing books/work, remote service or commit
was changed. Only this audit section was appended.

### Findings

1. **P1 — Sync can report success and republish obsolete output after a failed
   acknowledged media run; the same shortcut ignores explicit output/settings
   changes when prose is unchanged.**
   - `forage/review_sync.py:263` loads production state and a verified old
     pointer, but the refresh predicate at `:280` compares only text hashes.
     `forage/production.py:581`–`:584` stores the acknowledged current text hash
     before audio/graphic/snapshot completion. Thus `state.text_revision` is not
     evidence that the corresponding revision was completed.
   - After revision A, apply a prose comment, acknowledge its new media
     checkpoint, inject an audio failure, then retry sync. The retry returns
     `success=True`, `production={"status":"unchanged"}`, performs no new media
     work, and republishes A although the accepted current draft is newer and
     the audio stage is failed. This can repeatedly hide the failed generation.
   - Independently, a text-only complete book plus an empty feed and explicit
     `production_options={"outputs":["text","audio"],"audio_voice_id":"new-voice",
     "audio_combine":False}` returns the same unchanged success and republishes
     the old text-only revision. Saved outputs remain `["text"]`. The CLI
     exposes these as overrides at `forage/cli.py:1909`–`:1912`; supplied
     unsupported options can likewise evade runner validation on this path.
   - Remediation must derive refresh/completeness from the successful immutable
     snapshot plus actual stage/output/settings validity (or call the common
     free planner), preserving no-provider-call reuse for a genuinely unchanged
     run. A checkpoint acknowledgment cannot stand in for successful media.
     Test both checkpoint retry and explicit settings/output changes.

2. **P2 — A valid first public release cannot receive or export feedback unless
   a separate review pointer already exists.**
   - `forage/webapp/app.py:465` reads the submitted historical revision, but
     `:466` selects default review-current before using it at `:469`.
     `feedback` at `:405` also depends on default review-current;
     `ReviewTransport.fetch_feedback` uses that endpoint without a selector.
   - A first `publish-release` succeeds and `/chapters?channel=release` returns
     200 with usable revision/downloads. Posting a correctly anchored audio or
     prose comment returns 404 `no review publication for sample`.
     `/feedback` returns 404, while `/feedback?revision=RELEASE_SHA` returns 200.
     `review` remains absent, as required by separate channel semantics.
   - Honor an explicit viewed revision before requiring review-current; define
     the authoritative feed/current-view selection for a release-only book.
     Keep release/review pointers independent. Cover new and historical release
     comments, lifecycle mutations and HTTP/local feedback parity without
     manufacturing a review promotion.

3. **P2 — Archive expanded-size limits do not cover bytes consumed by tar
   metadata before regular members are yielded.**
   - `forage/hosted_publication.py:100` opens gzip tar directly; `:101` iterates
     parsed members, and `:107`–`:109` count only their declared regular-file
     sizes. Python tar parsing processes PAX/GNU extended metadata before that
     loop gets the corresponding member.
   - A small, otherwise valid snapshot with a 64 KiB PAX comment was accepted
     with `max_expanded_bytes=1219`: regular files totaled 1119 bytes, while the
     actual decompressed tar stream was 81920 bytes. No hashes, identities or
     pointers were forged; the accepted metadata simply bypassed the configured
     resource bound. The focused child also reproduced the same with 1 MiB
     metadata. This contradicts BRIEF criterion 8's expanded-resource limit.
   - Bound the actual decompressed stream, including headers and metadata,
     before handing unchecked expansion to tar parsing. Preserve separate
     compressed/file-count/member checks and reject over-limit input before
     installation/pointer changes. Add finite PAX/GNU metadata cases and ensure
     a normal snapshot still succeeds under a sufficient configured limit.

4. **P2 — Interrupted review application can later publish changed prose with
   no durable application decision or history.**
   - `forage/review_apply.py:294`–`:303` writes the new draft/checks before
     `_record_feedback_use` at `:308`; the ledger is written only at `:755`.
     The application and decision are not a recoverable transaction.
   - Inject `OSError` only for `write_json(default_ledger_path(book), ...)`.
     The first sync raises after changing prose. Restore writes and retry:
     original imported feedback is now stale, so no decision is applied or
     recovered; sync reports success and publishes the changed revision while
     the ledger still does not exist. Observed: draft_changed=True,
     ledger_exists=False, retry_success=True, counts={stale:1}, provider_calls=1,
     new_revision_published=True.
   - This ordering predates M3, but the new durable apply/retry contract depends
     on it. Persist a recoverable application intent/decision with expected
     before/after hashes before changing accepted prose, then finish or safely
     reconcile it on retry. Atomic ledger replacement alone does not close the
     gap between prose and decision writes. No unresolved application should
     silently become a publishable success; preserve existing ledger entries.

### Exact negative probes

Run each Python block using `.venv/bin/python - <<'PY'` from the repository root.
All fixtures create temporary roots and intercept provider boundaries. These
probes intentionally show the pre-remediation behavior; the assertions/output
must change after correction.

Finding 1, checkpoint recovery (run by the focused feedback audit):

```python
from tempfile import TemporaryDirectory
from pathlib import Path
from pytest import MonkeyPatch
from tests.test_production_runner import pipeline, _media_mocks
from tests.test_review_sync import comment, feed, FeedTransport, fake_apply_provider
from forage import production, review_sync
from forage.production_state import load_state
with TemporaryDirectory() as d, MonkeyPatch.context() as mp:
    book, calls = pipeline.__wrapped__(Path(d), mp)
    _media_mocks(mp, calls)
    opts = {"outputs":["audio"], "audio_voice_id":"fixture",
            "audio_combine":False, "checkpoint_before_media":True}
    waiting = production.run_production(book, opts)
    first = production.run_production(book, {**opts,
        "continue_revision":waiting["text_revision"]})
    transport = FeedTransport(feed(book, [comment(book, first["review_revision"])]),
                              root=Path(d)/"hosted")
    transport.publish(book, first["review_revision"])
    seen = []
    fake_apply_provider(book, mp, seen)
    review_sync.sync_feedback(book, transport, apply=True, republish=True)
    new_text = review_sync.current_text_revision(book)
    real_audio = production.generate_audiobook
    def fail_audio(*a, **kw):
        raise RuntimeError("offline simulated audio failure")
    mp.setattr(production, "generate_audiobook", fail_audio)
    failed = production.run_production(book, {**opts,"continue_revision":new_text})
    mp.setattr(production, "generate_audiobook", real_audio)
    before = calls.copy()
    retry = review_sync.sync_feedback(book, transport, apply=True, republish=True)
    assert failed["failed_stage"] == "audio"
    assert load_state(book)["text_revision"] == new_text
    assert retry["success"] and retry["production"] == {"status":"unchanged"}
    assert transport.published[-1][0] == first["review_revision"]
    assert calls == before
```

Finding 1, independent option-change probe:

```python
from tempfile import TemporaryDirectory
from pathlib import Path
from pytest import MonkeyPatch
from tests.test_production_runner import pipeline, run_ok
from tests.test_review_sync import FeedTransport, feed
from forage.review_sync import sync_feedback
from forage.production_state import load_state
with TemporaryDirectory() as d, MonkeyPatch.context() as mp:
    book, calls = pipeline.__wrapped__(Path(d), mp)
    first = run_ok(book)
    transport = FeedTransport(feed(book, []))
    result = sync_feedback(book, transport, apply=True, republish=True,
        production_options={"outputs":["text","audio"],
                            "audio_voice_id":"new-voice", "audio_combine":False})
    assert result["success"] and result["production"] == {"status":"unchanged"}
    assert load_state(book)["production_options"]["outputs"] == ["text"]
    assert transport.published[-1][0] == first["review_revision"]
```

Finding 2, independently repeated after the focused hosted audit:

```python
from tempfile import TemporaryDirectory
from pathlib import Path
from tests.test_web_media import hosted, publish, media_note
with TemporaryDirectory() as d:
    h = hosted.__wrapped__(Path(d))
    publish(h, channel="release")
    client, storage, _, _, revision, _ = h
    assert client.get("/api/books/sample/chapters?channel=release").status_code == 200
    response = media_note(h)
    assert response.status_code == 404
    assert response.json()["detail"] == "no review publication for sample"
    assert client.get("/api/books/sample/feedback").status_code == 404
    assert client.get(f"/api/books/sample/feedback?revision={revision}").status_code == 200
    assert storage.status("sample")["review"] is None
```

Finding 3, independent bounded metadata probe:

```python
import gzip, io, tarfile
from tempfile import TemporaryDirectory
from pathlib import Path
from tests.test_publication import publication_input
from forage.publication import snapshot_revision
from forage.hosted_publication import HostedPublications, archive_snapshot
with TemporaryDirectory() as d:
    root = Path(d)
    book, options = publication_input.__wrapped__(root)
    revision = snapshot_revision(book, **options)["revision"]
    original = archive_snapshot(book, revision)
    output = io.BytesIO()
    file_bytes = 0
    with tarfile.open(fileobj=io.BytesIO(original), mode="r:gz") as source, \
         tarfile.open(fileobj=output, mode="w:gz", format=tarfile.PAX_FORMAT) as target:
        for i, member in enumerate(source):
            body = source.extractfile(member).read()
            file_bytes += len(body)
            if i == 0:
                member.pax_headers["comment"] = "x" * 65536
            target.addfile(member, io.BytesIO(body))
    archive = output.getvalue()
    maximum = file_bytes + 100
    host = HostedPublications(root/"host", max_expanded_bytes=maximum)
    result = host.upload(book.book_id, archive)
    print(file_bytes, maximum, len(gzip.decompress(archive)), result["revision"] == revision)
    # Observed: 1119 1219 81920 True
```

Finding 4, independently repeated after the focused feedback audit:

```python
from tempfile import TemporaryDirectory
from pathlib import Path
from pytest import MonkeyPatch
from tests.test_production_runner import pipeline, run_ok
from tests.test_review_sync import comment, feed, FeedTransport, fake_apply_provider
from forage import review_apply, review_sync
with TemporaryDirectory() as d, MonkeyPatch.context() as mp:
    book, calls = pipeline.__wrapped__(Path(d), mp)
    first = run_ok(book)
    transport = FeedTransport(feed(book, [comment(book, first["review_revision"])]),
                              root=Path(d)/"host")
    seen = []
    fake_apply_provider(book, mp, seen)
    ledger = review_apply.default_ledger_path(book)
    draft = book.work_dir/"segments/001.md"
    before = draft.read_bytes()
    real = review_apply.write_json
    def fail_ledger(path, data):
        if path == ledger:
            raise OSError("offline ledger write interruption")
        return real(path, data)
    mp.setattr(review_apply, "write_json", fail_ledger)
    try:
        review_sync.sync_feedback(book, transport, apply=True, republish=True)
    except OSError:
        pass
    mp.setattr(review_apply, "write_json", real)
    retry = review_sync.sync_feedback(book, transport, apply=True, republish=True)
    assert draft.read_bytes() != before and not ledger.exists()
    assert retry["success"] and retry["pull"]["counts"] == {"stale":1}
    assert len(seen) == 1 and transport.published[-1][0] != first["review_revision"]
```

### Completeness against BRIEF-M3

| Criterion | Assessment and evidence |
|---|---|
| 1: Operational CLI/HTTP/local transport and explicit success/failure | **Fail pending finding 1**: all four commands are exposed; CLI local success/error and real HTTP round trip pass (`test_review_lifecycle.py:151`, `test_review_transport.py:28`), but sync false-success/retry and ignored overrides remain. Publication failures otherwise retain the old pointer. |
| 2: Matching receiver, first-book upload, immutable history/separate pointers | **Pass** for functional publication semantics; `test_hosted_publication.py:38` and `test_web_media.py:84` cover first upload/history/identity/failed promotion. Resource bounding is assessed separately under8. SQLite/import/ledger storage is outside snapshots. |
| 3: Release view/download and continued independent lifecycle | **Fail pending finding2**: A→B→C review-then-release, old bytes and downloads pass (`test_review_lifecycle.py:43`); first release without review cannot receive/pull feedback. |
| 4: Reachable media review/lifecycle and legacy prose compatibility | **Fail for release-only comments, finding2**; ordinary review routes pass audio/panel CRUD/export and original-author tests (`test_web_media.py:108`). Static UI actually creates audio/image controls, target composers and revision-preserving links; JS syntax passes. Browser unavailable limit is truthful. |
| 5: Original anchors, raced revision, stale/orphan, strict timestamps | **Pass** for implemented anchored paths: explicit historical revisions do not silently re-anchor; validation rejects missing/wrong target revision, boolean/nonfinite/negative/out-of-range time; unknown duration stays unknown (`test_web_media.py:132`–`:168`, `:277`). Release-only reachability is finding2, not an anchor-corruption issue. |
| 6: Stable full-feed identities, reconciliation/history and interrupted import | **Pass**: source-qualified IDs, durable site identity, status/deletion/history reconciliation, validate-before-write, atomic authoritative import and derived-cache failure recovery (`test_review_sync.py:46`–`:144`, old SQLite migration `test_web_media.py:207`). Ledger durability failure is criterion7/finding4. |
| 7: Free pull, eligible exactly-once durable apply, descendants, repeat/republish | **Fail pending findings1 and4**. Free pull, current-local-byte checks, stale/orphan/media/inactive exclusion, constrained complete-response apply and normal repeat idempotence pass (`test_review_sync.py:153`–`:310`), but checkpoint retry and application commit interruption are not durable. |
| 8: Auth/origin/session/path/archive/resource safety | **Fail pending finding3**. Admin/reviewer separation, existing origin/host/rate guards, MIME/range, verified confined inventories, malicious member types/names/duplicates/extras/hash identity and regular-size/count limits pass. Expanded metadata bytes escape the configured bound. |
| 9: Media packaging, whole-book overlays, M1 safety and installed boundaries | **Pass**. Exact current referenced media and text assets, staged revalidation, full immutable history, removed-overlay no-fallback and original resolved-overlap/rollback tests pass (`test_review_packaging.py`, `test_artifact_safety.py`, `test_web_media.py:238`). Runtime imports do not depend on `scripts`; script is compatibility entrypoint. |
| 10: Offline/full/installed/web-only proof and docs/help | **Pass for proof infrastructure/exposure**, not a substitute for fixing1–4. Owning gate629passed6Docker skipped; independent focused236pass below. Isolated wheel includes resources and operational local CLI (`test_distribution.py:10`). Web-only import/start/upload/media blocks SDK/Pillow/pipeline imports (`test_web_media.py:335`). README/help document current interfaces and limitations; settings claims require finding1 repair. |

### Project acceptance integration

- **AC1–AC4 pass**: prior independently resolved packaging/completion/alignment/
  audio proofs remain applicable; relocated package implementation still passes
  the complete original safety suite. No new bypass of those contracts found.
- **AC5/AC6 incomplete at integrated sync surface**: the common runner remains
  available and tested, but the sync shortcut bypasses its freshness/completion
  decisions (finding1); application durability also gates safe continued work.
- **AC7 pass**: prior full selected-content graphic adapter/storyboard/art/
  lettering/package/resume proof remains applicable; M3 does not add a parallel
  graphic generator. Actual creative quality remains outside offline proof.
- **AC8 incomplete** only for release-only reachability (finding2); normal media
  review/anchors/CRUD/export/staleness passed and is implemented rather than
  scaffolded.
- **AC9 pass** for packaging/overlay/path serving; uploaded expansion-resource
  integrity additionally fails BRIEF8 as finding3.
- **AC10 incomplete** until new negative regressions close the verified gaps;
  the required command/docs/test/distribution infrastructure is present.
- **AC11 incomplete**: normal async loop/idempotence passes, but failed checkpoint
  retry and application/decision recovery are findings1/4.
- **AC12 incomplete**: explicit separate release/history and ordinary continued
  release feedback pass, but a valid release-only publication cannot participate
  in the promised loop (finding2).

Truthful state: **exposed**, not yet release-verified even within offline scope.
All criteria, completion-matrix cells and approach steps are accounted for;
there is no silent scope deferral. Files named by the brief were implemented or
coherently moved into package-owned modules. No absent transport/receiver,
placeholder provider dispatch or fabricated remote confirmation was found.
The `pass` branches inspected are an exception class, stale-cache regeneration
and documented artifact discovery; none is an unimplemented public operation.
The four failures above are real error/edge paths, not stylistic objections.

### Verification

Independently completed in the main audit:

```text
.venv/bin/python -m pytest -q tests/test_review_lifecycle.py tests/test_review_packaging.py tests/test_artifact_safety.py
68 passed, 1 TestClient timeout deprecation warning in 2.46s

.venv/bin/python -m pytest -q tests/test_hosted_publication.py tests/test_review_transport.py tests/test_web_media.py tests/test_webapp_security.py tests/test_store_ids.py
129 passed, 1 TestClient timeout deprecation warning in 6.35s

node --check forage/webapp/static/app.js
exit0
.venv/bin/python -m forage.cli review-sync --help
exit0; explicit apply/republish, transport/workspace and output/settings overrides present

git diff --check
exit0
```

The focused feedback child independently completed
`.venv/bin/python -m pytest -q tests/test_review_sync.py`: **39passed in8.57s**.
Total distinct focused tests in this audit: **236passed**. All foreground test
sessions finished before verdict. The supplied owning full gate **629passed,
6Docker skipped in100.89s**, including isolated installed-wheel proof, was read
and not redundantly rerun. No browser executable/tool/Playwright/Selenium was
available; interactive visual behavior, live-provider quality, Docker execution
and deployed operation remain explicitly unverified, as the brief permits.

### Structural assessment

- **Architecture:** package-owned hosted storage/transport/sync and light web
  imports follow the intended ownership. Existing constrained apply and common
  production runner are reused. The sync freshness shortcut duplicates only
  part of the runner's state semantics and is the root of finding1; fix at that
  boundary rather than add special-case retry flags.
- **Abstraction/semantic families:** local and HTTP publication share validators
  and pointer semantics; prose/media schema, storage, API, UI and packaging were
  updated together. Default-current selection has an accidental assumption that
  review must precede release (finding2). Existing application writes need a
  shared recoverable commit boundary (finding4), not per-call compensations.
- **Integrity:** stable ID and authoritative-cache recovery are sound; no silent
  import schema fallback or media-to-prose conversion was found. Findings1/4
  silently report later success after incomplete work; finding3 leaves the
  configured resource bound incomplete.
- **Patterns/function scope:** the inherited application/store/controller files
  are large, but new behavior has named storage/transport/schema helpers and
  follows existing conventions. No size/style-only blocker is raised. Preserve
  this ownership when correcting the four findings.
- **Scope:** pre-existing model-default updates and comparison artifacts remain
  untouched. No unrelated formatter/refactor churn or live execution was added
  by the audit. All four repairs fit the already authorized lifecycle contract.

### Forward impact and remediation mapping

The new interfaces are usable and support the intended separately hosted,
asynchronous workflow. Shipping the current retry semantics would make periodic
sync unreliable exactly when provider/disk failures occur; public release as an
independent entry point also needs to work. No broad architectural rewrite is
needed, but durable accepted-prose/decision recovery must be solved explicitly.

- **Sync/completion owner:** finding1; compare valid completed revision/settings
  and stage evidence, retry failed descendants, honor explicit option changes,
  preserve unchanged no-provider-call behavior and media-checkpoint requirements.
- **Web selection/feedback owner:** finding2; release-only and exact historical
  revision comments, full feed/exports/CRUD/projection without implicit review
  promotion; keep normal review-current semantics and old overlays compatible.
- **Hosted archive owner:** finding3; enforce total decompression bound before
  metadata parsing, with sufficient normal-archive and finite metadata tests.
- **Review-apply owner:** finding4; recoverable transaction/journal for prose,
  checks and immutable decision identities; cover interruption at each boundary,
  preserve pre-existing ledger rows, avoid re-calling models on recoverable retry,
  and prevent publication while recovery is unresolved.
- **Milestone gate:** add precise regressions, run owning gates after changes,
  append a resolution audit and then update STATUS/PLAN/completion matrix. No
  user re-approval is needed for these already-authorized corrections.

# M3 — Complete-project resolution audit

## 2026-10-14

### Verdict

**PASS for the complete M3 and integrated project offline contract.** All four
findings from the preceding M3 audit are resolved. Independent repetitions of
the original scenarios and adjacent failure/lifecycle checks pass. This verdict
inherits the complete prior M1/M2 audits and M3 criterion-by-criterion assessment;
no project acceptance criterion remains silently deferred or uncertified within
the authorized offline scope. Live-provider quality, Docker execution,
interactive browser behavior and an actual deployment remain unverified.

The updated HANDOFF-M3/STATUS/LOG and changed implementations/tests were read.
The audit remained read-only except for this appended section. No paid request,
real book/work mutation, remote publication, dependency installation or commit
was performed. Main and focused child test sessions all completed before this
verdict.

### Findings and resolution evidence

No unresolved actionable finding remains.

1. **Sync completion and option changes — resolved.**
   - `forage/review_sync.py:266` prefers persisted requested settings when
     retrying failed work; `:278` validates options before paid application;
     `:288` asks the common free production planner to assess all dependencies,
     selected settings and output bytes. A checkpoint text hash is no longer
     used as proof that media/snapshot generation succeeded.
   - `forage/production.py:671` persists supported nonsecret requested options
     before execution; successful options remain separately recorded at `:675`.
     Continuation/adoption flags and provider credentials are not persisted.
     A failed attempt to add audio no longer silently reverts the next sync to
     the last successful text-only selection.
   - Independently reran the original checkpoint/audio-failure probe from the
     preceding audit, changing its assertions to require correct recovery.
     Observed: retry_success=True, new_revision=True, apply_calls=1,
     new_tts_calls=1. The accepted prose was not redrafted. A following complete
     sync/republish made zero additional provider calls and returned unchanged.
   - Permanent adjacent cases at `tests/test_review_sync.py:326`–`:410` cover
     original checkpoint failure, adding/removing audio and changing voice with
     no prose change, unknown options rejected before any apply call, and
     preserving/retrying newly requested settings after failure. All pass.
     Common planner inspection confirms failed/running/missing/corrupt output
     records cannot certify completion, while valid reuse is provider-free.

2. **Release-only feedback — resolved.**
   - `forage/webapp/store.py:439` centralizes selected-root resolution: an
     unspecified current view prefers review, then uses release only when
     review is absent. Explicit channel/revision selectors remain strict.
     `selected` pins the resulting root at `:453`; no pointer is fabricated.
     `forage/webapp/app.py:460` accepts the explicit viewed revision before
     making any default-current assumption.
   - The focused hosted audit repeated the original first-release-only probe:
     correctly anchored comments now succeed, default full feedback is usable,
     and HTTP/local projected feeds agree. Review remains absent and explicit
     `channel=review` remains 404. Public release downloads remain reachable.
   - New tests at `tests/test_web_media.py:109` cover all five scopes and
     edit/resolve/delete/export/projection; adjacent historical-release tests
     retain original revision anchors and mark them stale against later release
     content. Existing review-first A→B→C behavior remains valid.

3. **Expanded archive resource bound — resolved.**
   - `forage/hosted_publication.py:109` decompresses into owned staging with a
     hard byte cap before invoking tar parsing at `:115`. The count includes
     PAX/GNU metadata, headers, padding, trailing content and concatenated gzip
     streams. Oversized input raises before parsing/installing a snapshot.
     Existing unique-regular-member, inventory/hash, file-count and compressed
     limits remain; `:66` rejects nonpositive/noninteger limit configuration.
   - The focused hosted audit repeated the original finite 1 MiB PAX metadata
     scenario: it now rejects with the expanded-stream-limit error and preserves
     existing pointers. Exact-size ordinary archives pass; an insufficient
     bound rejects. Staging is removed on failure.
   - Permanent tests `tests/test_hosted_publication.py:178`–`:230` cover PAX/GNU
     metadata, header overhead, trailing/concatenated streams, exact limit,
     truncated gzip, invalid limits and permitted metadata under a sufficient
     cap. These tests are bounded local fixtures, not live resource probes.

4. **Durable review application — resolved.**
   - `forage/review_apply.py:329` prepares the prospective complete ledger and
     decisions before committing; `forage/review_recovery.py:122` atomically
     persists a durable intent before any snapshot/draft/checks/ledger changes.
     It records exact expected before/after hashes and prospective final bytes.
   - Recovery at `forage/review_recovery.py:181` validates every affected target
     before additional writes, performs atomic/fsynced replacements, verifies
     final bytes and then retires the intent. Prior ledger entries are retained.
     Any intervening draft/checks/ledger edit outside expected before/after bytes
     stops recovery and preserves both the edited file and pending intent.
   - The focused recovery audit repeated the original ledger-write failure
     without a pre-existing ledger, injecting the error at the new durable
     ledger write boundary. The first call leaves durable intent and does not
     publish. Retry restores exactly one decision for note-1, makes no second
     model call, retires intent and publishes the new complete revision.
   - `tests/test_review_recovery.py:56` parametrizes interruption around intent,
     before-image, draft, checks, ledger and finalization; `:95` covers conflicting
     human changes; `:115` proves standalone apply, free pull and direct
     production recover before eligibility/execution. Read-only plan/dry-run and
     new snapshot creation refuse unresolved intent (`production.py:635`,
     `publication.py:275`). In-flight human draft/ledger changes are rejected
     before committing the provider response (`test_review_recovery.py:143`).
   - Explicitly publishing an already verified immutable historical snapshot
     remains possible while working-copy recovery is pending. That operation
     cannot capture uncommitted prose and does not bypass the new-snapshot guard.

### Independent verification

Main audit:

```text
.venv/bin/python -m pytest -q tests/test_review_sync.py tests/test_review_lifecycle.py
47 passed, 1 TestClient timeout deprecation warning in 17.70s

Original checkpoint/audio-failure probe + unchanged repeated cycle
passed; new revision, one total apply call, no redraft, no calls on unchanged repeat

git diff --check
exit0
node --check forage/webapp/static/app.js
exit0
```

Focused recovery child:

```text
.venv/bin/python -m pytest -q tests/test_review_recovery.py
20 passed in 6.60s
Original no-prior-ledger interruption/retry probe
passed; exactly one recovered decision, no repeated model call
```

Focused hosted/web child:

```text
.venv/bin/python -m pytest -q tests/test_hosted_publication.py tests/test_web_media.py tests/test_review_transport.py
98 passed, 7 TestClient timeout warnings in 10.92s
Original release-only and finite PAX metadata probes
passed with corrected success/rejection semantics
```

Total distinct focused tests in this resolution audit: **165 passed**. The final
owning `.venv/bin/python -m pytest -q` gate reported **680 passed, 6 Docker skipped
in 72.01s**, including 51 added remediation cases, installed-wheel CLI/resources,
web-only imports and the real TestClient lifecycle. That full gate was reviewed
rather than redundantly rerun. TestClient timeout deprecation warnings are
harness-only. All installed/runtime, resource and legacy compatibility proof
from the original full assessment remains applicable.

### Completeness

Truthful state: **release-verified within the explicitly offline acceptance
contract**. This does not claim a deployed release or live creative-quality
certification.

All ten BRIEF-M3 criteria:

1. **Pass:** operational publish-review/publish-release/pull/sync interfaces,
   HTTP/local parity and nonzero failure retain prior proof; finding1 now closes
   false-success sync and unvalidated/ignored option paths.
2. **Pass:** matching first-book receiver, verified immutable snapshots,
   independent review/release pointers and persistent history remain proven.
3. **Pass:** release view/download and subsequent lifecycle retain prior proof;
   finding2 now includes first release without prior review publication.
4. **Pass:** reachable audio/panel UI and all comment lifecycle operations,
   legacy prose compatibility and provider-free hosting retain prior proof;
   release-only comment paths now also work. Browser limits remain explicit.
5. **Pass:** exact viewed/original anchors, concurrent pointer separation,
   stale/orphan handling, strict timestamps and media exclusion remain proven.
6. **Pass:** source-qualified stable identities, full-feed reconciliation,
   history retention, validate-before-write and authoritative atomic-import
   recovery remain proven; added recovery happens before eligibility projection.
7. **Pass:** free pull, explicit constrained apply, eligibility against actual
   local bytes, durable exactly-once decisions, failed-descendant recovery,
   no-redraft refresh and unchanged no-call behavior now all pass.
8. **Pass:** inherited auth/session/origin/host/rate, inventory/path/member/hash
   proofs remain; finding3 closes the expanded metadata/resource bound.
9. **Pass:** inherited current-only media packaging, baked/mounted overlays,
   removed-target no-fallback, M1 rollback safety and installed package ownership
   remain valid. Recovery's private intent is not a publication asset.
10. **Pass:** final full offline gate, independent focused proof, installed
    wheel/web-only operation, documentation and help are complete. JavaScript
    syntax passes; unavailable interactive browser proof is stated accurately.

All twelve PROJECT acceptance criteria:

- **AC1–AC4 pass:** independently resolved M1 safe packaging, completion,
  alignment freshness and narration provenance remain verified.
- **AC5–AC6 pass:** common runner/planner and sync now share full completion,
  freshness/settings and failure semantics; locks and recoverable application
  keep incomplete work from becoming new successful publications.
- **AC7 pass:** complete optional graphic generation/export/resume retains its
  independent M2 proof; no parallel generator or placeholder was introduced.
- **AC8–AC9 pass:** revision-aware media review, persistence/export/staleness,
  packaging/overlay/path serving now include independent release-only usage.
- **AC10 pass:** permanent original and remediation regressions, docs/help,
  installed artifacts and final gates cover the requested matrix.
- **AC11 pass:** separate hosted asynchronous publication/pull/apply/refresh/
  republish, stable imports and durable no-repeat decisions now include retry
  and interruption recovery, not only the normal A→B→C lifecycle.
- **AC12 pass:** explicit public promotion stays separate from review; both
  histories, old releases and continued release-bound feedback remain usable.

All completion-matrix cells, brief approach steps and done-when conditions are
satisfied in scope. No judgment-call deferral, inaccessible implementation,
fabricated provider success or unresolved placeholder remains. The unchanged
live-provider, Docker, browser and deployment limitations are explicit scope or
verified environment constraints, not hidden acceptance omissions.

### Structural assessment and forward impact

All three audit dimensions pass. Sync reuses the common production planner
rather than maintaining a partial competing freshness test. Requested versus
completed configuration is explicit. Default revision selection is centralized
without merging review and release state. Expanded-byte validation precedes tar
interpretation. Durable application has a small provider-free owning module,
shared consistently by all working-copy mutation/publication entry points, with
conflicts visible instead of silently overwriting human work.

The existing text/media/API/storage/UI/packaging semantic families remain
coherent, and no additional refactor or style-only blocker is warranted.
Corrections are within the four verified findings and preserve existing model
updates and comparison artifacts. Periodic external sync can now resume the
verified failure paths without losing application decisions or certifying an
obsolete working revision. No further remediation is required by this audit.


# Pipeline findings and repair-review UX audit

## 2026-10-20

### Verdict

Pass: functional, structural and forward-impact checks. Release-verified on Fly
v21. The approved scope is publication and reviewer decisions; actual reruns
remain external. No editorial approval is inferred from mechanical validation.

### Findings and evidence

1. Completed full-run reports previously had no actionable website projection.
   The producer now emits a verified immutable review package and supports
   provider-free enrichment of completed runs (`forage/pipeline_review.py:158`,
   `forage/pipeline_review.py:215`, `forage/full_run.py:661`). Saved evidence and
   patches are checked against their frozen inputs, and all preexisting snapshot
   files in both real books remained byte-identical.
2. Stable publication imports preserve reviewer-owned state
   (`forage/webapp/store.py:1026`, `forage/webapp/app.py:350`). Historical views
   filter pipeline items by the selected snapshot. Existing revision freshness,
   concurrency, authentication, required-feedback and decision-history rules
   govern the new cards. Direct edit/delete of immutable pipeline evidence is
   refused; dismissal is recorded through the decision API.
3. Pending/reopened review items do not trigger generation. Explicit requests
   travel through the existing feedback/apply path. Later production snapshots
   carry the original package and new responses (`forage/production.py:612`,
   `tests/test_pipeline_review.py:41`). Both finding and repair cycles were
   exercised through real HTTP/storage and simulated provider calls, including
   repeat publication, stale decisions, acceptance, reopening and republishing.
4. Browser inspection found empty-section null text and collapsing review cards.
   Both were corrected and verified in preview and the final deployed image.
   UI evidence and copy explicitly describe an external pipeline run
   (`forage/webapp/static/app.js:469`, `forage/webapp/static/app.js:726`).

Commands/evidence:
- `.venv/bin/pytest -q`: 760 passed, 8 skipped.
- `.venv/bin/pytest -q tests/test_pipeline_review.py tests/test_full_run.py`:
  25 passed, overlapping the suite; repeated after final producer refinements.
- `FORAGE_DOCKER_TESTS=1 DOCKER_HOST=unix:///run/user/1000/docker.sock .venv/bin/pytest -q tests/test_container.py`:
  8 passed on the final image.
- `node --check forage/webapp/static/app.js`; `git diff --check`: passed.
- `node /mnt/data/tmp/forage-pipeline-review-20261020/check-browser.cjs`:
  preview lifecycle, reload persistence, history, feedback export passed.
- `.venv/bin/python /mnt/data/tmp/forage-pipeline-review-20261020/verify-live.py`:
  all 57 chapters, 453 current/pending items, downloads, original seven comments,
  other books, release pointers and health passed.
- `.venv/bin/python /mnt/data/tmp/forage-pipeline-review-20261020/verify-live-browser.py`:
  live authenticated controls and evidence passed; all non-GET browser requests
  blocked and no live reviewer decisions submitted.

### Completeness

- Truthful state: release-verified.
- Accepted scope: all addressed. Final findings, repair history, decisions,
  externally consumed requests, reopening, pipeline publication and live UX.
- Findings remain separate from chapter repair acceptance. Optional critic
  findings and tradeoffs remain visible without being queued automatically.
- Original seven stale comments remain unchanged. No manual reanchoring, direct
  hosted content edits, provider generation or unresolved placeholder.
- All book text and source mappings remain unchanged; no public-release promotion.

### Structural assessment and forward impact

Ownership follows ARCHITECTURE.md: the pipeline owns immutable evidence;
ArtifactStore reads it; ReviewStore owns mutable decisions; publication owns
idempotent import; existing feedback/apply/snapshot stages close the loop.
No second decision engine, server-side generation endpoint, or model dependency
was added to hosting. Prepared package identity and original chapter context
survive subsequent repairs and distinguish newer model responses from accepted
older responses. No remaining remediation is required for the approved scope.


# Uncommitted full-run and review workflow audit

## 2026-10-20

### Verdict

Does not pass all three audit dimensions. Reviewed tracked changes against
`148c158` and the new full-run, fixed-target, review-anchor, revision-decision
and pipeline-review modules, prompts and tests. Four reproducible defects remain:
one P1 production/feedback integration failure and three P2 review correctness
failures. The site is deployed and readable, but that does not establish that
feedback can complete the round trip for the actual full-run editions. This
section supersedes the earlier blanket completion claim for that lifecycle;
prior audit entries are retained unchanged.

No production code or live data was changed. The only repository edit in this
audit is this appended section. Reproductions use temporary books, a temporary
SQLite database, in-process HTTP clients and mocked/forbidden provider calls.

### Findings

1. **P1 — Full-run publications cannot complete the documented feedback sync.**
   - Evidence: `forage/full_run.py:673`, `forage/full_run.py:681`,
     `forage/review_sync.py:318`, `forage/review_sync.py:327`,
     `forage/production.py:677`.
   - `finish()` writes an immutable publication and `full_run_result.json`, but
     does not produce state/provenance understood by the common production
     runner. Sync always consults that runner for refresh after applying
     feedback. It rejects these completed books with
     `legacy drafts lack provenance; inspect and pass --adopt-existing`.
     Even an empty-feed `--apply --republish` fails. With a valid chapter note,
     a mocked model response was applied and the local draft and ledger were
     updated before the same exception prevented republishing; the hosted
     review pointer remained on the earlier text.
   - This is not limited to synthetic data: both actual completed workspaces
     under `work/_full_runs/2026-10-20-opus55/work/` lack
     `production_state.json`. Read-only `plan_production()` returns
     `success=False` and the legacy-provenance reason for both books.
   - Required correction: integrate full-run provenance and downstream refresh
     with sync, preserving the fixed targets, omission decisions and accepted
     prose. Validate that the refresh path is supported before making a paid
     apply request. Blindly forcing legacy adoption would rerun a different
     preparation/quality pipeline and is not a verified correction.
   - Reproductions: `test_completed_full_run_can_sync_without_legacy_adoption`
     and `test_full_run_feedback_is_not_left_applied_but_unpublished` in the
     audit reproduction file listed below.

2. **P2 — Fresh book-level feedback on full-run editions is always stale.**
   - Evidence: `forage/full_run.py:645`, `forage/review_sync.py:102`,
     `forage/review_sync.py:131`, `forage/production.py:535`.
   - The new runner derives text identity from `{"plan": plan, "drafts":
     drafts}`. Feedback eligibility instead hashes the canonical production
     identity containing version, book ID, plan-file hash and draft inventory.
     These disagree even when every file is unchanged. Publishing a completed
     full-run fixture, creating a new book note and immediately pulling it
     produces `{'stale': 1}` instead of `{'eligible': 1}`. The note never reaches
     application. The two actual full-run snapshots likewise have text IDs
     different from `current_text_revision()`.
   - Required correction: share one text-identity contract across producers
     and feedback consumers, including a compatibility path for already
     published full-run revisions.
   - Reproduction: `test_new_book_comment_on_full_run_is_eligible`.

3. **P2 — A valid paragraph deletion cannot be accepted or rejected.**
   - Evidence: `prompts/review_apply_segment.md:75`,
     `forage/review_anchors.py:72`, `forage/webapp/store.py:1197`,
     `forage/webapp/app.py:589`.
   - The response contract explicitly permits `target_paragraphs: []` when the
     reviewed passage was removed. `make_binding()` records this correctly and
     `locate()` reports `attachment_status='removed'`. However, revision
     freshness requires a non-null current paragraph index. The resulting
     response is marked noncurrent even with an exact matching final chapter
     hash. Acceptance returns HTTP 409, and the UI hides revision decisions.
     Reloading cannot resolve this because the absence is intentional.
   - Required correction: validate removed-passage responses against their
     recorded final chapter identity and permit review of that verified
     deletion. Preserve the existing rejection of genuinely changed chapters.
   - Reproduction: `test_removed_passage_revision_can_be_accepted`.

4. **P2 — Decisions on superseded pipeline findings raise an unhandled error.**
   - Evidence: `forage/webapp/store.py:1164`, `forage/webapp/app.py:587`.
   - Publishing a replacement package leaves the old finding in the database
     for history but filters it out of the current edition's decorated notes.
     If an already-open browser submits a decision on that finding, the
     endpoint indexes `[0]` on the empty result before reaching its stale-page
     check. The reproduction raises `IndexError`, yielding a server error
     rather than the intended HTTP 409/reload response.
   - Required correction: handle an item absent from the selected publication
     before indexing the decorated result, retaining its history and returning
     a controlled conflict without recording a decision.
   - Reproduction: `test_replaced_pipeline_item_returns_conflict_instead_of_crash`.

### Verification and commands

- The unchanged repository test suite was run earlier in this session:
  `ANTHROPIC_API_KEY=offline-test OPENAI_API_KEY=offline-test ELEVENLABS_API_KEY=offline-test FORAGE_DOCKER_TESTS=0 .venv/bin/python -m pytest -q`
  returned **760 passed, 8 skipped, 12 warnings**. Docker execution was not
  repeated for this audit. JavaScript syntax and `git diff --check` passed.
- New offline audit probes:
  `PYTHONPATH=/mnt/data/forage ANTHROPIC_API_KEY=offline-test OPENAI_API_KEY=offline-test ELEVENLABS_API_KEY=offline-test FORAGE_DOCKER_TESTS=0 .venv/bin/python -m pytest -q /mnt/data/tmp/forage-audit-20261020/test_audit_regressions.py --tb=line -p no:cacheprovider`
  returned **5 failed**, each on the intended assertion/error above. Source:
  `/mnt/data/tmp/forage-audit-20261020/test_audit_regressions.py`; captured output:
  `/mnt/data/tmp/forage-audit-20261020/results.txt`.
- Existing lifecycle tests start from `run_ok()`/`run_production()` fixtures,
  while the full-run test ends at publication. They do not connect the actual
  new producer to feedback sync, explaining why findings 1 and 2 passed the
  existing suite. The deletion and replaced-item cases are also absent from
  those successful lifecycle tests.
- Earlier read-only checks in this session verified both current immutable
  snapshot inventories, 72 unchanged original inputs, Fly v21 health, current
  publication pointers and matching complete-text downloads. These support
  deployment/read integrity, not paid generation or the failing write cases.

### Completeness

The original PROJECT.md criteria are used as the contract baseline; subsequent
scope is recorded in README.md, ARCHITECTURE.md and LOG.md. This audit reviews
the uncommitted extension rather than re-certifying every unchanged subsystem.

- AC1 packaging safety: no new defect found; permission/build changes reviewed.
- AC2 completion/truncation: new provider paths use completion validation and
  retain failed responses; no additional finding from this review.
- AC3 alignment and staleness: alignment checks remain, but new book-level
  freshness violates the contract (finding 2).
- AC4 audio reuse: unchanged; no new live-media verification claimed.
- AC5 shared workflow/provenance: full-run/sync integration is missing (finding 1).
- AC6 failure/completion: the full-run CLI has a nonzero failure exit and book
  locks; feedback refresh still fails after application (finding 1).
- AC7 graphic execution: unchanged; outside new runtime verification.
- AC8 review compatibility: deletion decisions and superseded finding actions
  fail (findings 3 and 4); media behavior otherwise unchanged.
- AC9 packaging/serving: immutable text snapshots and serving verified earlier
  in this session; no new media-format changes.
- AC10 coverage/docs: existing tests pass, but five focused probes expose
  missing lifecycle coverage; documentation overstates that round trip.
- AC11 hosted feedback apply/refresh/republish: incomplete for full-run output
  and fresh book notes (findings 1 and 2).
- AC12 release separation: no changed-path conflation found; audit performed
  no promotion or live mutation.
- Additional fixed-target scope: measured drafts, protected text checks,
  bounded repairs and immutable artifacts are implemented and exposed.
- Additional revision/pipeline-review scope: publication and controls are
  deployed; the four cases above prevent full end-to-end certification.
- Truthful state: deployed/read paths are release-verified; the complete
  feedback lifecycle remains exposed with known defects.
- Deferred items: no user-authorized deferral resolves these findings.
- Placeholder audit: no stub was found; the main failure is incompatible
  complete implementations, not an unimplemented branch.

### Structural Assessment

- Architecture: the second producer bypasses the common runner's provenance
  contract while claiming compatibility with its sync consumer.
- Abstraction and semantic families: production state and text identity have
  diverged between full-run and standard production. The two contracts need
  shared ownership rather than special cases in each consumer.
- Patterns: snapshot validation, local locks, provider-free web imports and
  transactional decisions are used consistently in the reviewed paths.
- Integrity: deleted-passage identity and filtered historical rows are missing
  cases in otherwise deliberate stale-review validation.
- Scope: source, tests, docs, deployment and generated run data are mixed in
  the working tree. No production files were changed by this audit.

### Forward Impact and Remediation Mapping

- Fix findings 1 and 2 together at the producer/refresh boundary. Add permanent
  integration coverage starting with an actual `full_run.finish()` result,
  then publish, create both book and chapter feedback, apply and republish.
  Preserve existing publication identities and original editorial choices.
- Fix finding 3 in binding/freshness handling, with acceptance and rejection
  tests for verified removals plus rejection after a later chapter change.
- Fix finding 4 at the decision endpoint, with a test that replaces a package
  between page load and submission and verifies a controlled conflict.
- Existing published text remains intact. The immediate operational risk is
  attempting the advertised external feedback cycle on these editions before
  the producer/refresh integration is corrected.

# Full-run feedback and revision-decision correction audit

## 2026-10-20 (America/New_York)

### Verdict

The four findings in the preceding audit are resolved locally. Functional,
structural and forward-impact review passes for this correction scope. The
fixes are exposed through the existing CLI and HTTP endpoints and verified
offline/in containers, but are not release-verified: no deployment, live
editorial decision or paid model request was performed. Existing dirty work
and immutable published editions were preserved.

### Findings and resolution evidence

1. **Resolved P1: full-run feedback can refresh and republish.**
   `forage/production_origin.py:21` records source provenance for new runs;
   `forage/production_origin.py:60` verifies new and legacy origins.
   `forage/production.py:268` routes verified preparation through the common
   runner, preserving accepted drafts and original plan choices.
   `forage/production.py:701` checks provenance, complete drafts and options
   before the apply call at `forage/review_sync.py:315`.
   `tests/test_full_run_review.py:108`, `:121`, `:155`, `:169` and `:205`
   cover unchanged sync, actual finding request/apply/republish, skipped
   responses, failed-refresh retry without a second apply, and invalid inputs.
   Both real completed workspaces now plan successfully with their existing
   immutable review revisions and without creating production state.
2. **Resolved P2: fresh whole-book feedback no longer becomes falsely stale.**
   `forage/production_state.py:52` owns shared retained-text inputs and identity;
   `forage/full_run.py:645` uses that identity. The compatibility check at
   `forage/production_state.py:73` verifies immutable publication content and
   exact current plan/draft bytes rather than rewriting earlier IDs.
   `tests/test_full_run_review.py:187` covers current, edited and corrupt
   publication cases for both identity formats.
3. **Resolved P2: verified deletions support revision decisions and restoration.**
   `forage/review_anchors.py:106` validates removed targets against their final
   chapter hash. Shared consumers are `forage/webapp/store.py:1200`,
   `forage/review_sync.py:164` and `forage/review_apply.py:422`.
   `tests/test_revision_review.py:143` exercises accept/reopen/reject and
   feedback restoration; `:169` proves later chapter changes still reject
   stale requests and decisions.
4. **Resolved P2: stale pipeline pages return a controlled conflict.**
   `forage/webapp/app.py:587` checks the selected publication's visible items
   before indexing. `tests/test_pipeline_review.py:166` replaces a package,
   verifies HTTP 409 and unchanged stored history, and checks the historical
   edition still exposes its original decisions.

### Verification

- `.venv/bin/python -m pytest -q --tb=short` — **789 passed, 8 skipped**.
- `DOCKER_HOST=unix:///run/user/1000/docker.sock FORAGE_DOCKER_TESTS=1 ANTHROPIC_API_KEY=offline-test OPENAI_API_KEY=offline-test ELEVENLABS_API_KEY=offline-test .venv/bin/python -m pytest -q tests/test_container.py --tb=short`
  — **8 passed**, including real image startup, HTTP/storage persistence,
  non-root operation, artifact permissions and installed web dependencies.
- After adding incomplete-draft preflight cases and preserving the standard
  runner's segment-ID syntax in the shared identity helper:
  `ANTHROPIC_API_KEY=offline-test OPENAI_API_KEY=offline-test ELEVENLABS_API_KEY=offline-test .venv/bin/python -m pytest -q tests/test_full_run_review.py tests/test_review_sync.py tests/test_production_runner.py tests/test_production_state.py --tb=short`
  — **182 passed**. Counts overlap; four cases were added after the full suite.
  The full change adds 33 cases. Existing TestClient timeout deprecations are
  warnings, not failed checks.
- Read-only `load_book(..., workspace=Path('work/_full_runs/2026-10-20-opus55'),
  create=False)`, `validate_refresh_inputs(book)` and `plan_production(book)`
  succeed for education and secret_adversary. Plan/result/pointer inventories
  are unchanged and neither workspace gains `production_state.json`.
- `git diff --check` passes. New lifecycle tests forbid preparation/drafting
  and direct SDK calls, replacing only model transport for downstream work.

### Completeness

- Truthful state: **exposed locally**, not release-verified.
- Acceptance criteria: all four audit corrections addressed, including older
  deployed snapshot compatibility, retry and stale-state error paths.
- Completion matrix: producer → publish → feedback → apply → refresh →
  republish → decision/resume is proven with simulated provider responses;
  original snapshot bytes and independent release pointers remain intact.
- Architecture: common downstream production and review decision stores remain
  authoritative. No new workflow engine, legacy-adoption override, or fabricated
  drafting provenance was introduced.
- Placeholder audit: clean; unsupported automatic full-run repair fails
  explicitly before apply, while requested feedback uses the existing path.
- Deferred correction items: none. Deployment and paid editorial generation
  are outside this local bug-fix validation, not claimed as completed.

### Structural Assessment and Forward Impact

- Ownership and semantic families are unified: text identity is shared;
  original full-run verification lives in one adapter; hosted and local
  consumers share deletion freshness; common production owns downstream
  regeneration, retry and snapshot creation.
- Original planning/fidelity work remains distinct from current accepted-text
  measurements. Source or plan changes require a new full run; the refresh
  adapter never silently reclassifies, replans or repairs accepted prose.
- Existing generations, immutable snapshot IDs, editorial decisions, failure
  recovery and publication permissions remain intact. No dependencies added.
- Scope is limited to the four fixes, their preflight contract, regression
  coverage and related operator/architecture documentation. No unrelated
  formatting or existing generated-data changes were introduced.
- No further local remediation identified. Live v21 retains the previous code
  until a subsequent deployment; paid editorial quality is not certified by
  these offline tests.

# Audit-fix deployment verification

## 2026-10-20 (2026-10-21 UTC)

The user subsequently requested deployment. Fly release v22 is healthy and
verified on the existing machine and volume. The prior correction audit remains
the functional/structural proof; this section records release verification of
the application, without claiming a paid editorial generation run.

- Repackaged the existing five-book image payload, then ran
  `DOCKER_HOST=unix:///run/user/1000/docker.sock FORAGE_DOCKER_TESTS=1 ANTHROPIC_API_KEY=offline-test OPENAI_API_KEY=offline-test ELEVENLABS_API_KEY=offline-test .venv/bin/python -m pytest -q tests/test_container.py --tb=short`:
  **8 passed** on the final image.
- Backed up SQLite, verified its integrity remotely and locally, and created
  volume snapshot `vs_vzAZpzYgLG7h3Bmjwl20q4Q`. Existing application tables contain
  460 comments; no original records or decisions were altered.
- Deployed image index
  `sha256:c139be967d8d5e89612876f96ce7540da1dcbf7233f2400f2d72fdda58e35a76`
  through `deploy --app forage-review --image IMAGE --ha=false --update-only
  --strategy rolling --yes --wait-timeout 5m`. Fly confirms v22, one started
  machine, passing HTTP health, and valid DNS. Secrets, environment and volume
  identity are unchanged.
- All 64 deployed source-file hashes equal the local tested code. All 676
  stored artifact hashes and all application database table rows equal the
  backup. Public before/after JSON and download hashes match for five books,
  115 chapters, 460 notes, review/release pointers and decision histories.
- Signed-in browser checks cover both Christie must-fix finding cards, Adams
  repair controls, evidence and request dialogs with no JavaScript errors.
  A malformed authenticated decision returns HTTP 400 before mutation. The
  deployed binding helper accepts a verified deletion and rejects a changed
  chapter. Local integration tests cover full decision mutations and stale
  package conflicts; no live reviewer decision was submitted.
- Temporary registry credentials and browser cookies were deleted. No paid
  model calls, Git commit or push. The external pipeline remains operator-run.
- Evidence and reproducible scripts are under
  `/mnt/data/tmp/forage-audit-deploy-20261021/`; the compact result is
  `verification.json`. STATUS.md and LOG.md record v22 and rollback/backup
  identities. Deployment scope is **release-verified** with no new findings.

# Chapter-first review layout audit

## 2026-10-21

### Verdict

Functional, structural and forward-impact checks pass for the user-approved
layout change. The reviewer now reaches chapter prose before automated reports,
with compact Suggested issues and optional Review history. All decision behavior
and evidence remain available through the existing data/API contracts. Fly v23
is **release-verified**. No new findings or deferred acceptance criteria.

### Acceptance and evidence

- **Chapter text first:** `forage/webapp/static/app.js:452` adds header jump
  controls; `:472` places prose immediately after the chapter header. Book/chapter
  notes remain reachable, paragraph marginalia remain attached, and the chapter
  comment composer retains keyboard focus after relocation.
- **Compact Suggested issues:** `forage/webapp/static/app.js:486` derives the
  outstanding list from existing item kind, revision state and freshness.
  `:525` renders collapsed cards with plain priority labels, source comparison,
  the actual revision response and shared decision controls. Suggestions are
  explicitly presented as automated possibilities for reviewer judgment.
- **Optional history:** the same section owner groups completed repairs,
  dismissed/outdated suggestions, detailed critic records and draft diagnostics
  under a collapsed panel. All original evidence, before/after patches, reasons
  and decisions remain available. No publication or stored note is rewritten.
- **Decision continuity:** `forage/webapp/static/app.js:767` reveals a moved
  suggestion and retains focus after dismiss/reopen. Existing shared revision
  rendering and API calls own requests, acceptance and decision history.
  Same-chapter disclosure persists; navigation resets the history panel.
- **Reader-facing citations and mobile:** `forage/webapp/static/app.js:476`
  labels source/earlier-draft/reviewed-draft citations; CSS at
  `forage/webapp/static/app.css:12` and `:299` supplies section scroll offsets,
  history spacing and wrapping actions. Desktop and 390px layouts were inspected.

### Verification

- `node --check forage/webapp/static/app.js` and `git diff --check` pass.
- `ANTHROPIC_API_KEY=offline-test OPENAI_API_KEY=offline-test ELEVENLABS_API_KEY=offline-test .venv/bin/python -m pytest -q tests/test_pipeline_review.py tests/test_revision_review.py tests/test_deploy_config.py --tb=short`
  — **41 passed**; existing TestClient deprecation warnings only.
- `node /mnt/data/tmp/forage-review-layout-20261021/check-browser.cjs` — isolated
  browser passed chapter order, collapsed state, jump/focus behavior, source
  evidence, dismiss/reopen/request, accept/reopen/reject, required feedback,
  reload persistence, feedback export, chapter commenting and public/mobile
  access, with no JavaScript errors. Preview data was isolated from live data.
- `DOCKER_HOST=unix:///run/user/1000/docker.sock FORAGE_DOCKER_TESTS=1 ANTHROPIC_API_KEY=offline-test OPENAI_API_KEY=offline-test ELEVENLABS_API_KEY=offline-test .venv/bin/python -m pytest -q tests/test_container.py --tb=short`
  — **8 passed** on the final image.
- Release v23 uses image index
  `sha256:407bee1c6913de663e8d1b8468293d1101befc7d4c8a290b1b24b4f86e848d17`.
  Live health/smoke/DNS checks pass. Public before/after captures are equal for
  five books, 115 chapters, 460 comments, all downloads and channel pointers.
  All 64 source hashes match locally, 676 stored artifact hashes match the
  backup, and SQLite integrity plus all application table rows are unchanged.
  Authenticated read-only desktop/mobile browser checks pass; no live decisions
  were submitted. Machine, volume, environment and secret digests are unchanged.
- Fresh SQLite backup and volume snapshot `vs_25RDp5Yq2X7HbRAPkA9JJ06` exist.
  The first image upload timed out; retry succeeded before deployment. Temporary
  registry/browser credentials were removed. No paid generation or Git mutation.
- Durable evidence and scripts:
  `/mnt/data/tmp/forage-review-layout-20261021/verification.json` and neighboring
  files, including preview/live screenshots and browser verification logs.

### Structural assessment and forward impact

Presentation changes stay in the existing chapter renderer and stylesheet;
section grouping and card rendering have separate owners. Shared revision
controls retain the existing semantics and no second decision store, queue,
status schema, dependency or generation mechanism is introduced. Evidence is
preserved rather than regenerated or reinterpreted. Scope is the approved
reviewer layout and its operator/architecture documentation. Placeholder and
error-path inspection is clean; stale responses remain non-actionable. No
further remediation identified.


# Account Authentication Migration Audit

## 2026-10-21

### Verdict

Pass: functional, structural and forward-impact review. Username/password
accounts, administrator creation/removal, immediate revocation and removal of
the old shared-token path are implemented and release-verified on Fly v25.
No blocking findings remain. Review content and publication history are intact.

### Findings and evidence

1. Account identity and access control are authoritative in persistent storage.
   - `forage/webapp/accounts.py:47`: salted scrypt uses the documented 32 MiB
     profile, with bounded concurrent hashing and constant-time comparison.
   - `forage/webapp/accounts.py:137`: unique normalized usernames, bounded
     fields, role validation and admin-actor recheck in the write transaction.
   - `forage/webapp/accounts.py:167`: last-admin/self-removal protections and
     session cascade deletion. Review tables have no deletion cascade to users.
   - `forage/webapp/accounts.py:189`: authentication rechecks the original
     password hash before issuing a session, preventing deletion/reset races.
   - `forage/webapp/accounts.py:207`: every session lookup joins the live user;
     logout and password changes revoke database sessions.
   - Commands: `.venv/bin/python -m pytest -q tests/test_accounts.py`
     (26 passed); full suite includes these cases.
2. User-facing and publishing interfaces both use the new account path.
   - `forage/webapp/app.py:284`: admin-only list/create/remove routes.
   - `forage/webapp/app.py:311`: current-password verification and session
     rotation for password changes, with attempt limiting.
   - `forage/webapp/static/app.js:211`: account/password/sign-out dialog.
   - `forage/webapp/static/app.js:245`: admin Users UI, creation, explicit
     removal confirmation, self-removal disabled, errors and mobile behavior.
   - `forage/review_transport.py:86`, `forage/cli.py:1843`: publishing signs in
     with username/password; no token fallback or credential manifest fields.
   - Commands: `node /mnt/data/tmp/forage-accounts-20261021/check-browser.cjs`,
     `.venv/bin/python scripts/check_review_app.py --book gatsby --shots
     /mnt/data/tmp/forage-accounts-20261021/smoke-shots`.
     Both pass; the smoke script skipped its default Chrome lookup, while the
     dedicated browser test used installed Chromium and exercised all account
     actions. Node syntax and `git diff --check` pass.
3. Bootstrap, migration and deployment preserve existing data.
   - `forage/webapp/accounts.py:123`: only an empty account store is bootstrapped;
     restarts cannot overwrite a changed password. Production requires explicit
     initialization when empty. Old signed cookies fail the new session format.
   - Command: `.venv/bin/python -m pytest -q` — 797 passed, 8 Docker skipped.
   - Command: `DOCKER_HOST=unix:///run/user/1000/docker.sock FORAGE_DOCKER_TESTS=1
     .venv/bin/python -m pytest -q tests/test_container.py` — all 9 passed,
     including password/session persistence after removing bootstrap credentials.
   - Live v25: all 65 source hashes match the tested image; all 780 artifact
     files, 454 review records, five books, 115 chapter responses, downloads and
     publication pointers match the pre-deploy capture. SQLite integrity passes.
   - Live valid legacy signed cookie and shared token are rejected. Admin and
     dedicated publishing accounts authenticate after all legacy/bootstrap
     secrets are removed. Desktop/mobile live browser checks pass.
   - Evidence: `/mnt/data/tmp/forage-accounts-20261021/verification.json`,
     `live-auth.json`, `verify-remote.log`, `live-browser.log`, `public-after.json`.

### Completeness

- Truthful state: release-verified, Fly v25.
- Acceptance criteria: all addressed — password login, administrator create and
  remove users, and replacement of the token system.
- Completion matrix: admin/reviewer/public permissions, invalid credentials and
  fields, duplicates, concurrent bootstrap, revocation, expiration, epoch change,
  logout, password changes, persistence, publishing and migration are covered.
- Approach and done-when conditions: complete. No deferred required items.
- Architectural intent: AccountStore owns accounts/sessions beside the review
  store; the website remains provider-free. Existing review ownership is intact.
- Placeholder audit: clean; no legacy authentication fallback or hidden bypass.

### Structural Assessment

- Architecture and abstraction: clean. Password/session operations are owned by
  one store; API authorization, browser flows and publisher share that path.
- Semantic families: account changes and session invalidation remain unified.
- Integrity: transactions protect account mutation and identity races; public
  account payloads never include hashes. Existing review attribution survives
  deletion. No test-only branches or generated production credentials in code.
- Scope: requested account workflow, required publisher migration, tests,
  documentation and deployment. No prose generation or review decisions.

### Forward Impact

Clean for the existing single-machine deployment. Accounts and sessions persist
on the same SQLite volume as reviews. The separate publishing account lets the
owner change a personal password without interrupting automation. Scaling across
machines still requires shared storage, as before. Rollback to v23 requires
restoring its retired secrets from the private operation backup; the additive
account tables do not require reverting review data. No small fix remains.


# Web Application Security Audit

## 2026-10-22

### Verdict

Security gate: **FAIL**. Audit of committed application source at `90ecbd8`
confirmed four actionable issues: missing comment ownership enforcement,
unbounded JSON request bodies before access/rate checks, a login-throttling
bypass using a valid low-privilege account, and anonymous publication-validation
work amplification. These are verified local behaviors, not evidence that the
deployed service has been compromised. This audit changes no application code
and deploys no fixes. It supersedes the earlier clean security assessment for
the specific paths identified below.

The user explicitly confirmed the authorization policy during this audit:
reviewers may edit/delete only their own notes; administrators may manage all.
Reading published text and feedback remains intentionally public.

### Findings

1. **High / P1 — reviewers can overwrite or delete other users' notes.**
   - Evidence: `forage/webapp/app.py:590`, `forage/webapp/app.py:606`,
     `forage/webapp/app.py:584`, `forage/webapp/store.py:1070`,
     `forage/webapp/store.py:1093`, `forage/webapp/store.py:1115`.
   - PATCH and DELETE check only `require_write`, then operate on any supplied
     ordinary comment ID. Public comment feeds expose those IDs. There is no
     owner check. The stored `author` is a display-name string, not a user ID.
   - Reproduction: create a note as Alice, sign in as Bob, PATCH then DELETE
     Alice's note. Both return 200. The edited content still identifies Alice
     as its author. A separate reproduction uses an administrator's note:
     the reviewer can edit and delete it, retaining `Administrator` attribution.
   - Impact: unauthorized alteration, false attribution and permanent deletion
     of editorial notes; deletion also removes associated revision-review rows.
   - Remediation: store an immutable author user ID, enforce owner-or-admin in
     the mutation transaction, and apply that rule in the browser controls.
     Preserve existing author text for history. Legacy notes without a proven
     owner should be admin-managed; display-name matching is not an identity
     migration because names need not be unique. Keep pipeline-generated
     finding/decision permissions explicit rather than assigning a human owner
     by inference.
   - Evidence files: `collaborative-note-permissions.json` and
     `reviewer-modifies-admin-note.json` in the audit evidence directory below.

2. **High / P1 — unauthenticated JSON bodies can consume unbounded memory.**
   - Evidence: `forage/webapp/app.py:115`, `forage/webapp/app.py:254`,
     `forage/webapp/app.py:289`; compare the separate archive-stream limit at
     `forage/webapp/app.py:362`. `fly.toml` configures a single 512 MB machine.
   - Ordinary `Body(...)` routes have no byte limit. FastAPI consumes/parses
     their JSON before dependency authorization and before the login handler's
     limiter. The archive endpoint's explicit limit does not cover these routes.
   - Bounded local reproduction instrumented `Request.json`: an anonymous
     `/api/users` request consumed all 8,388,623 bytes before returning 401.
     After login lockout, `/api/session` still consumed the same body before
     returning 429. An unauthenticated malformed 2 MB body returned a JSON
     parse error (422), further confirming parsing precedes access checks.
   - Impact: a remote caller can force allocation/parsing of arbitrarily large
     bodies. Exhausting the deployed machine's memory is a reasoned risk from
     the unbounded path, not an intentionally induced live outage.
   - Remediation: enforce a small JSON byte limit in ASGI middleware before
     buffering/parsing, count actual streamed bytes for chunked requests, and
     reject oversized declared lengths early. Keep the authenticated publication
     upload route's separate size policy and bound concurrent uploads.
   - Evidence: `unbounded-json-body.json`, `json-before-auth.json`.

3. **Medium / P2 — one valid reviewer login resets the admin guessing budget.**
   - Evidence: `forage/webapp/app.py:257`, `forage/webapp/app.py:268`,
     `forage/webapp/auth.py:155`.
   - All usernames from an IP share one login bucket. Any successful login
     clears that entire bucket; no separate target-account throttle exists.
   - Control: eight wrong administrator passwords return 403; the ninth returns
     429. Bypass: alternate a wrong administrator password with a correct Alice
     password from the same client. Twenty wrong administrator attempts all
     return 403, with successful reviewer logins between them and no 429.
   - Prerequisite: an existing valid account/password, such as a compromised or
     malicious reviewer. This is a throttle bypass, not proof of recovering a
     strong administrator password or bypassing password verification itself.
   - Remediation: maintain separate IP-wide and normalized-username budgets.
     A successful login must not reset another account's failure history or
     clear the aggregate abuse budget. Avoid permanent account lockouts that
     allow an attacker to deny the owner access.
   - Evidence: `login-control.json`, `login-reset-bypass.json`.

4. **Medium / P2 — anonymous missing-asset requests repeatedly hash a full book.**
   - Evidence: `forage/webapp/app.py:503`, `forage/webapp/app.py:506`,
     `forage/webapp/store.py:444`, `forage/hosted_publication.py:180`,
     `forage/publication.py:205`, `forage/production_state.py:85`.
   - Asset lookup resolves and verifies the entire publication before checking
     whether the requested path is in its manifest. Verification walks every
     file and recomputes every output hash on every request. Public reads have
     no rate limit; response cache headers do not remove this server-side work.
   - Reproduction uses the existing Christie publication read-only in a local
     app with a temporary review DB. Two anonymous requests for `missing.txt`
     each return 404 after hashing 103 files / 4,649,215 bytes, taking about
     0.10 seconds each on the audit machine. The second request does not reuse
     verification. Larger media publications increase the work proportionally.
   - Remediation: cache validated immutable manifests with explicit invalidation
     on publication changes, reject absent assets before opening content, and
     enforce public-read request/concurrency budgets. Preserve integrity checks
     at upload/promotion and handle out-of-band file changes explicitly; do not
     simply remove snapshot validation.
   - Evidence: `public-missing-asset-amplification.json`.

Additional low-priority hardening: `forage/webapp/auth.py:147` does not enforce
the commented 4,096-key memory bound. It drops only expired keys, retaining all
active ones and scanning the whole map on every new allowed hit over the
threshold. A local test retains 5,000 active keys. Bound active-key cardinality
and cleanup work, ideally as part of finding 3's limiter redesign. Exploiting
this through Fly requires many genuine source IPs; the audit does not assert
that clients can forge Fly's injected address header.

### Verification and evidence

Evidence directory: `/tmp/forage-security-20261022/`. The audit test module
contains bounded reproductions against temporary accounts/databases and one
read-only local publication. No tests send attack requests to production.

Commands:

```bash
.venv/bin/python -m pytest -q /tmp/forage-security-20261022/test_security_audit.py tests/test_accounts.py tests/test_auth.py tests/test_webapp_security.py tests/test_hosted_publication.py tests/test_artifact_safety.py tests/test_web_media.py
.venv/bin/python -m pytest -q /tmp/forage-security-20261022/test_security_audit.py -k 'reviewer_can_change_admin_note or public_missing_asset'
.venv/bin/python /tmp/forage-security-20261022/check_external.py
```

The first run passed 210 checks, including six audit checks; the second passed
the two subsequently added checks. In total: **204 existing tests and eight
audit checks**. Passing the reproduction checks confirms vulnerable behavior;
it does not constitute a clean security verdict. Six existing TestClient
timeout-deprecation warnings were emitted.

Positive checks: salted scrypt hashes; opaque hashed sessions; logout, password
change and user deletion revocation; admin-only account management/publication;
legacy-token rejection; SQL parameterization; origin checks and secure cookie
attributes; archive traversal/link/duplicate/expanded-size protections; confined
asset paths; browser text-node rendering and restrictive script CSP. No verified
SQL injection, stored-script execution, path escape, or session forgery emerged
from the inspected paths and targeted tests.

Read-only GET of the live home page returned 200 with CSP, HSTS, `nosniff`,
`DENY` framing and same-origin referrer policy. OSV batch queries returned no
advisories for the 19 exact pins in `requirements-web.txt`. This covers that
Python dependency list, not an OS/container vulnerability scan or a guarantee
that undisclosed flaws do not exist. Primary references:
[OSV package-version query API](https://google.github.io/osv.dev/api/) and
[Fly request-header semantics](https://docs.fly.io/networking/request-headers).
Machine-readable results are in `live-headers.json` and
`dependency-advisories.json`.

### Completeness

- Scope covered: authentication/session lifecycle, role and object permissions,
  request processing, SQL/file/archive boundaries, browser rendering, proxy and
  deployment configuration, Python dependency advisories and live headers.
- Ownership acceptance criterion: **not met**, as confirmed by finding 1.
- Truthful state: vulnerabilities locally reproduced against committed source;
  existing deployment remains in place. Remediation is not implemented or
  release-verified. No live load testing, credential guessing or data mutation.
- Limits: no base-image/OS package scan, comprehensive third-party penetration
  test, or production exploit attempt. No paid pipeline/model calls occurred.
- Audit output only: application, tests in the repository, and deployment were
  unchanged. Reproduction scripts/results are outside the source tree.

### Structural Assessment

AccountStore correctly centralizes password/session handling, and the existing
publication boundary validates archive integrity. Missing object ownership
must be enforced by ReviewStore's mutation transaction, not just the UI.
Request-size admission needs a shared layer before framework JSON parsing.
Rate limiting currently conflates source-IP abuse with account authentication
success. Publication validation is sound but performed at excessive cost on
every public read. These boundaries prevent a clean structural verdict.

### Forward Impact and Remediation Mapping

1. Prioritize comment ownership and early request-size limits before inviting
   additional reviewers. Persist stable owner IDs and define a conservative
   migration for existing anonymous/legacy author strings.
2. Separate authentication budgets and bound limiter memory/cleanup work.
3. Add immutable-publication verification reuse and bounded read admission.
4. Turn the exploit reproductions into rejection/authorization regression tests,
   test owner/admin/other-user behavior and streaming lengths, then run the
   web/container checks and verify the fixes after deployment.

# Web Security Remediation Audit

## 2026-10-22

### Verdict

The four security findings above and the limiter-capacity observation are
addressed in the working tree. Functional, structural and forward-impact checks
pass for the local application and rebuilt production container. Live deployment
has not changed; these fixes are not yet committed, pushed or verified on Fly.
Scope is the user's instruction to fix the audit findings and their explicit
policy: reviewers manage only their own notes, administrators manage all.

### Findings and verification

1. **Object ownership enforced in the database transaction.**
   - `forage/webapp/store.py:956` migrates a nullable `author_user_id` without
     changing prior records or inferring ownership from mutable author labels.
   - `forage/webapp/app.py:604` assigns the session account ID, ignoring submitted
     identity. `forage/webapp/store.py:1105` checks the current account role and
     note owner inside the edit/delete/revision-decision write transaction.
     Admins can manage all human notes. Deleted/recreated users cannot inherit
     notes; legacy notes remain admin-managed. Pipeline evidence retains its
     existing shared decision workflow and cannot be edited or deleted.
   - `forage/webapp/static/app.js:769` applies the same policy to visible controls.
   - `tests/test_note_ownership.py:16` covers owner, other reviewer, admin,
     forged identity, legacy migration, recreated accounts, revoked actors and
     revision decisions. The pipeline suite verifies ordinary reviewers can
     still decide shared findings.

2. **Body admission precedes JSON parsing.**
   - `forage/webapp/limits.py:37` enforces a 64 KiB ordinary-write limit using
     declared length and actual streamed bytes, with a 15-second deadline and
     16 active writes. Oversize declared bodies are never read. Understated or
     missing lengths cannot bypass streamed limits; invalid/duplicate lengths
     are rejected. Admission slots are released after rejection/disconnect.
   - `forage/webapp/app.py:375` keeps uploads admin-gated, independently limited
     to one concurrent stream and the configured archive size, with a 120-second
     read deadline. Upload verification and cache invalidation run in the thread
     pool, preserving event-loop responsiveness.
   - `tests/test_request_limits.py:52` covers declared/streamed limits, parser
     exclusion, deadlines, disconnect cleanup and concurrency. The final three
     upload cases at lines 180, 192 and 208 verify no unauthenticated body read,
     the upload deadline, and health responsiveness on the same event loop.

3. **Independent authentication budgets and bounded limiter memory.**
   - `forage/webapp/app.py:76` creates independent normalized-username and
     source-IP budgets: 8 and 30 attempts respectively per 15 minutes.
     Success resets only its own username bucket. Password changes use a
     separate account budget. Successful reviewer logins cannot clear admin
     guessing attempts or the aggregate IP budget.
   - `forage/webapp/auth.py:116` caps active keys at 4096 and timestamps per key
     at the configured request limit. Ordered expiration removes idle buckets
     without repeated whole-map scans. New keys fail closed at capacity and
     become admissible as old keys expire; rejected hits do not extend expiry.
   - `tests/test_request_limits.py:150` reproduces the alternating-login attack
     and now observes 429 after the eighth admin guess. Related tests verify
     successful logins cannot reset the IP budget and 5000 distinct keys cannot
     grow a two-key test limiter. Account tests cover IP-change resistance.

4. **Public reads reuse verified revisions with bounded admission.**
   - `forage/publication.py:174` separates manifest identity validation from
     full payload verification; `verify_revision` still validates every file.
   - `forage/publication_cache.py:37` rejects absent asset paths before payload
     reads, serializes cold verification and holds at most 32 revisions. Cache
     hits require a matching complete tree fingerprint including device/inode,
     mode, size, mtime and ctime. Changed or concurrently modified snapshots
     fail verification, including same-size rewrites with restored mtime.
     Upload/promotion invalidates cached verification. Pipeline and upload
     verification remain uncached.
   - `forage/production_state.py:24` hashes files in bounded chunks. Web reads
     have 180/minute per-address and 600/minute aggregate budgets with 8 active
     requests; health checks remain independently available.
   - `tests/test_publication_cache.py:33` proves missing asset requests hash
     zero payload files, and unchanged repeated successful reads do not rehash.
     Additional cases cover corruption, added/deleted files, symlinks, invalid
     manifests, concurrent readers, eviction, explicit invalidation, defensive
     manifest copies and changes occurring during verification.

### Validation evidence

- `.venv/bin/python -m pytest -q`: **828 passed, 9 skipped**, 44 existing
  Starlette TestClient timeout deprecation warnings. Log:
  `/tmp/forage-security-fixes-full-tests.log`.
- `.venv/bin/python -m pytest -q tests/test_request_limits.py`: **19 passed**,
  including three upload checks added after full-suite collection. Log:
  `/tmp/forage-security-fixes-request-tests.log`. Their first attempt exposed a
  test cookie-jar conversion error, corrected before this successful rerun.
- After the final upload-threading change, affected media/cache checks passed;
  the complete request suite above passed after the harness correction.
- `DOCKER_HOST=unix:///run/user/1000/docker.sock FORAGE_DOCKER_TESTS=1
  .venv/bin/python -m pytest -q tests/test_container.py`: **9 passed** against
  the final rebuilt image. Log: `/tmp/forage-security-fixes-container-final.log`.
- `node /tmp/forage-security-browser.cjs`: **passed** against a temporary local
  server and synthetic accounts. Desktop/mobile controls enforce ownership,
  reviewers can resolve their own note, admins see other authors' controls,
  and no browser exceptions occurred. Log: `/tmp/forage-security-browser.log`.
  The temporary server was stopped after verification.
- `git diff --check`: passed. No model calls, source prose changes, production
  requests or live account/review mutations were made during remediation.

### Completeness and structure

- Truthful state: exposed and verified locally in application/browser/container;
  live release verification remains a deployment step, outside this code fix.
- Acceptance criteria: all four findings and limiter capacity addressed. No
  placeholder branches or silent permission/integrity bypasses remain in the
  changed paths. Tests cover both denial and authorized success.
- Architecture: ReviewStore owns transactional note authorization; account IDs
  remain separate from display labels. Request admission belongs before the
  framework parser. Publication content validation remains authoritative and
  the web cache reuses it rather than replacing it.
- Abstraction: existing account normalization, limiter, publication inventory,
  media validation, review decision and UI rendering paths are reused. Shared
  pipeline evidence is an explicit permission case, not inferred ownership.
- Forward impact: legacy notes have a conservative, documented admin-only
  policy. Admission budgets/cache are process-local, consistent with the
  configured single worker and single machine; scaling requires shared limits.
  README and architecture document the limits, permissions and cache lifecycle.
- Release status: working-tree changes only; no commit, push or deployment.

# Web Security Release Verification

## 2026-10-22

### Verdict

Release-verified on https://forage-review.fly.dev, Fly release **v26**. The user
explicitly requested commit, push and deployment after reviewing the fixes.
All four security fixes are committed and pushed to `origin/main`; upstream
had no divergence, and no rebase was needed. The existing single machine and
persistent volume were retained.

### Released changes

- `a501ce0`: stable account ownership and transactional note authorization.
- `aacc422`: bounded request resources and independent login budgets.
- `8da1592`: cached publication verification and streamed file hashes.
- `36fefcb`: ownership/resource-limit documentation and remediation evidence.
- Released image:
  `registry.fly.io/forage-review@sha256:f116d9ee11e07a0d8da454a1c5c0df8d2e1ce1f03ba17d446bb5cc10f478f3b5`.
- All 67 application source files in the tested image and live container match
  the committed working tree. Commit splitting preserved every pending file's
  bytes. The image passed the nine production-container tests recorded above.

### Live evidence

- Machine `87e005f0262398` is started and its HTTP service check is passing;
  `/healthz` reports five books. Volume `vol_re176w7xje1gj214` remains attached.
- SQLite integrity passes. Every pre-existing column/row in comments,
  revision_reviews, review_metadata and users matches the pre-deployment backup:
  456 notes, one revision decision and three accounts. The additive owner-ID
  migration applied; historical notes have NULL ownership and remain
  admin-managed. Browser verification created and revoked only its own session.
- All 780 recorded volume artifact files have unchanged hashes. Public captures
  before and after deployment match across five books, 115 chapters, 456 notes,
  publication pointers and downloadable files. Comparison ignores only the new
  nullable `author_user_id` field; prose and existing review data are unchanged.
- Real Chromium checks pass: existing admin credentials, secure/HttpOnly/Lax
  session cookie, three-account management display, logout, desktop/mobile
  layout and no browser exceptions. An anonymous 65,537-byte request receives
  413 with security headers; a missing immutable asset receives 404.
- Detailed scripts/logs/captures are in
  `/tmp/forage-security-release-20261022/`, including `verification.json`,
  `deploy.log`, `public-after-summary.json`, and `live-browser.log`.

### Recovery and scope

The consistent pre-deployment SQLite backup is
`/data/backups/security-20261022/review.db`, alongside an artifact hash manifest.
A Fly volume snapshot was requested before deployment. No book generation,
paid model calls, account edits, note edits or content republishing occurred.
Existing accounts/passwords and publication pointers remain intact. This
documentation append does not change the tested or deployed application image.

Snapshot `vs_4g38XgBpwN9skV72RPXPo0j` is confirmed created at
2026-10-22T23:14:11Z with five-day retention.

# Source Comparison Highlighting

## 2026-10-22

### Verdict

Exposed and verified locally. Abridged paragraphs remain plain text; additions
and deletions appear consistently in their source comparison. This change is
not yet committed or deployed. No blocking findings remain in the changed paths.

### Functional audit

- The previous renderer enabled a diff only for sufficiently similar,
  single-source verbatim/paraphrased blocks, then replaced the abridged text
  with that diff. The shared renderer now annotates the source regardless of
  classification, compression ratio or number of mapped source paragraphs.
- Deletions use red backgrounds and strikethrough; additions use green
  backgrounds and underlines. A legend explains both. Completely cut source
  paragraphs are marked as deletions; unmatched draft additions receive an
  explicitly labeled source comparison.
- Connected source/draft mappings are compared together. A source paragraph
  split between multiple draft paragraphs no longer falsely marks text retained
  in another draft paragraph as deleted. Paragraph boundaries and source IDs
  are retained, and shared comparisons state their abridged paragraph count.
- Original source text is preserved exactly when insertion markup is excluded.
  Matching ignores whitespace and quote-style differences while preserving
  original typography. Unrelated rewritten phrases receive coherent spans.
  All source and draft content is HTML-escaped before markup is added.
- Draft text and review anchors are unchanged. Browser selection returns the
  clean abridged passage, without removed source wording.

### Validation

- Final focused tests: **35 passed** in `tests/test_source_highlights.py` and
  `tests/test_alignment_freshness.py`, including source/draft reconstruction,
  retained phrases across source boundaries, shared mappings, HTML escaping,
  all classifications, API output and static report parity.
- Broader review regression run: **197 passed**, with 12 existing Starlette
  TestClient timeout warnings. This preceded the final word-matching refinement;
  the focused tests, corpus checks and browser checks were rerun afterward.
- Final real-corpus check: **57 chapters, 2,737 blocks, 2,721 comparison groups**.
  Every source paragraph reconstructed exactly; every compared draft
  reconstructed after whitespace/quote normalization. The sample took 1.077s,
  with a slowest chapter of 0.027s.
- Real Chromium checks passed for light/dark desktop/mobile layouts, plain
  abridged selection, compressed/rewritten/combined/split passages, unmatched
  additions, whole cuts, literal HTML content and static report parity. No
  horizontal overflow or browser exceptions were observed. Final screenshots
  were visually inspected.
- `node --check forage/webapp/static/app.js` and `git diff --check` passed.
  Local evidence is in `/tmp/forage-source-highlights-tests.log`,
  `/tmp/forage-highlights-regression.log`, `/tmp/forage-highlights-corpus.log`
  and `/tmp/forage-highlights-browser.log`.

### Structure and forward impact

- `forage.proofread.source_comparisons` owns comparison grouping and rendering
  for both the API and static report. The web client renders only server-escaped
  comparison markup and keeps its existing plain-text draft/comment path.
- Existing word-diff helpers remain available to their compatibility callers.
  README and architecture documentation describe the source-only presentation.
- This is a read-time presentation change. No paid model calls, pipeline reruns,
  book text edits, publication mutations or production requests were made.
  Existing exported static reports require regeneration to adopt the new view;
  the web app computes it from its existing alignment artifacts after deployment.

# Sentence-Aware Source Comparison Audit

## 2026-10-23

### Verdict

Functional, structural and forward-impact checks pass locally. The user asked
for sentence-aware matching and explicitly accepted leaving substantial
paraphrasing unhighlighted. This supersedes the earlier requirement to highlight
every rewrite. State: exposed and locally verified; not committed or deployed.

### Findings and evidence

1. Sentence boundaries and anchors reduce scattered word matches.
   `forage/proofread.py:251` preserves original characters while recognizing
   common titles, initials, decimals and dialogue attribution.
   `forage/proofread.py:289` anchors exact sentences, consumes reordered matches
   by occurrence, and then finds similar sentence anchors within changed runs.
   One-to-many sentence changes stay together to preserve split/merged wording.
2. Unreadable replacements intentionally remain plain, with an explanation.
   `forage/proofread.py:271` uses shared wording to assess readability, not
   semantic equivalence or editorial quality. Clear additions/deletions retain
   their marks; nearby small edits remain visible when a rewrite is suppressed.
   `forage/proofread.py:467` and `forage/webapp/static/app.js:719` expose the same
   per-source explanation in the static report and web app. Identical moved
   sentences stay plain and receive a sentence-order note.
3. Original source text, paragraph boundaries and HTML escaping are preserved.
   Source reconstruction passed for all 2,721 comparison groups in 57 existing
   chapters. Draft reconstruction also passed wherever the view is a complete
   inline comparison; labeled rewrites and reorderings intentionally do not
   provide that representation. Of 416 blocks labeled paraphrased, 16 contain
   at least one rewrite shown plain; 108 groups across all classifications do.
   The final sample ran in 0.951s, slowest chapter 0.036s.

### Validation

- Focused command: `.venv/bin/python -m pytest -q tests/test_source_highlights.py tests/test_alignment_freshness.py`
  — **50 passed**. Tests cover mixed rewrites/edits/cuts, repeated and moved
  sentences, splitting/merging, empty text, spacing, punctuation boundaries,
  HTML escaping, and API/static explanations. Earlier expectations requiring
  every rewrite to be highlighted were updated to the user's new requirement.
- Review regression command: `.venv/bin/python -m pytest -q tests/test_source_highlights.py tests/test_alignment_freshness.py tests/test_webapp_security.py tests/test_artifact_safety.py tests/test_web_media.py tests/test_review_anchors.py tests/test_revision_review.py tests/test_pipeline_review.py tests/test_note_ownership.py`
  — **214 passed**, 12 existing Starlette TestClient timeout warnings.
- `.venv/bin/python /tmp/forage-sentence-corpus.py` — all reconstruction checks
  above passed; results in `/tmp/forage-sentence-corpus.log`.
- `node /tmp/forage-sentence-browser.cjs` — light/dark desktop/mobile checks
  passed for plain drafts, selection, source colors, explained rewrites and
  moves, shared paragraphs, cuts, literal HTML, and static report parity.
  No browser exceptions or horizontal overflow. Screenshots visually inspected.
- `node --check forage/webapp/static/app.js` and `git diff --check` passed.
  Regression/browser logs: `/tmp/forage-sentence-regressions.log` and
  `/tmp/forage-sentence-browser.log`. The temporary preview server was stopped.

### Completeness, structure and forward impact

- All requested local behavior is exposed on both review surfaces. Abridged
  text remains clean and review anchors unchanged. No placeholder paths remain.
- Comparison policy remains in the shared proofreading renderer; the client
  only displays escaped markup and explanations. Sentence recognition, wording
  overlap and the low-level diff have separate responsibilities. README and
  architecture describe the updated policy.
- Sentence boundaries and lexical overlap are deliberately conservative
  presentation heuristics. They do not establish that a paraphrase preserves
  meaning, and only identical sentences are recognized as moves. The plain
  abridgment and original source remain available for that editorial judgment.
- No new dependencies, paid model calls, generation, publication changes,
  production requests or book/review/account mutations. Existing static exports
  need regeneration and the live application needs deployment to adopt this view.

# Source Comparison Release Verification

## 2026-10-23

### Verdict

Release-verified on https://forage-review.fly.dev, Fly **v27**, following the
user's explicit deployment request. Functional, structural and forward-impact
checks pass. The running image contains the tested source-only highlighting and
sentence-aware comparison changes, including explanations for plain rewrites.
Git changes remain uncommitted and unpushed; deployment used the working tree
based on `d1fbc82` with its application file hashes recorded.

### Release and validation evidence

- Immutable tested image:
  `registry.fly.io/forage-review@sha256:f3bc94e387d0d9e7c8262788c74b27458e281031b1b43a83ae62f05bfa7a77c2`.
  All 67 application files match between the working tree, tested image and
  running container. All 279 packaged artifact/metadata files are byte-identical
  before and after repackaging; this release does not refresh book content.
- `FORAGE_DOCKER_TESTS=1 DOCKER_HOST=unix:///run/user/1000/docker.sock .venv/bin/python -m pytest -q tests/test_container.py`
  — **nine passed** against the rebuilt image. The prior **214 review regression
  tests** and sentence-comparison corpus/browser checks cover the same code.
- Deployment used the verified image digest with `--ha=false --update-only
  --strategy rolling`. The existing machine `87e005f0262398` remains started
  in iad with its original volume `vol_re176w7xje1gj214` and a passing HTTP check.
  The single worker/machine topology, secrets and session epoch are unchanged.
- Before/after public captures match for all five books, 115 chapters, 456
  notes, publication pointers and downloads. Comparison excludes only changed
  presentation fields (`diff_html`, `source_addition_html`,
  `comparison_draft_paras`, `comparison_note`); prose and review data match.
- SQLite integrity passes. Every row/column in comments, review metadata,
  revision reviews and users matches the pre-deployment backup: 456 notes,
  one revision decision and three accounts. All 780 recorded volume artifact
  hashes match. Browser verification created and revoked only its own session.
- Real Chromium verification passes on live passages: red/green source marks,
  plain abridged text, displayed rewrite explanations, and exact original
  source reconstruction after excluding additions. Light/dark desktop/mobile
  layouts have no horizontal overflow or browser exceptions. Existing admin
  login, secure/HttpOnly/Lax session cookie, three accounts and logout pass.
  Live screenshots were visually inspected.
- Detailed scripts, captures, source hashes and verification results are in
  `/tmp/forage-source-highlights-release-20261023/`, including `verification.json`,
  `container-tests.log`, `deploy.log`, `public-after-summary.json`,
  `verify-remote.log`, and `live-browser.log`. `git diff --check` passes.

### Recovery and scope

The consistent SQLite backup is
`/data/backups/source-highlights-20261023/review.db`, alongside the volume
artifact hash manifest. Snapshot `vs_qz6PYzwp7L8hzVBG7BK9X1v` was confirmed
created at 2026-10-23T16:19:02Z with five-day retention. Existing prose,
publication selections, accounts/passwords and notes were preserved. No model
calls, generation, content republishing or account/note edits were performed.
The website computes comparisons at read time; existing exported static reports
retain their previously generated presentation until explicitly regenerated.

### Checkin verification — 2026-10-23

Following the user's commit-and-push request, fetched `origin` and confirmed
zero divergence between `main` and `origin/main`; no rebase was necessary.
Commit `e529dbf` records the source comparison implementation and its regression
tests. All 67 application file hashes still match the tested and deployed v27
image. Documentation is committed separately from implementation, preserving
the user's preference for related chunks. The earlier uncommitted status above
describes the deployment checkpoint, before this checkin. No application code
or production state changed during checkin, so the recorded 214 regression,
nine container, corpus and live browser checks remain applicable.

# Reading Room and Licensed Plain-Text Download Audit

## 2026-10-25

### Verdict

Functional, structural and forward-impact checks pass locally. State: exposed
and verified in browser and production container; not release-verified. The
requested separate reader and complete plain-text download are implemented.
The user chose commercial reuse and Abridged Too Far as the copyright/credit
name; CC BY 4.0 is applied to its original editorial contributions only.
No deployment, commit or push was requested for this change or performed.

### Functional evidence and completeness

- `/read` and `/read/<book-id>` use a separate shell, stylesheet and client
  (`forage/webapp/app.py:246`, `forage/webapp/static/reader.html:1`). The reader
  has a library, chapter navigation, adjustable type, light/dark themes,
  anonymous reading and a prominent complete-book download. It renders only
  text nodes and has no reviewer login, critic content, source comparisons,
  diagnostics or comments. Review pages link through Read books/Reading view.
- `forage/reading.py:24` requires verified immutable publication inventory or
  an explicit complete legacy assembly report with no missing segments. It
  reads the assembled text, including Markdown-to-text compatibility for old
  editions; it never stitches review fragments into a supposedly complete book.
  Incomplete or unproven assemblies are excluded from the reader library.
- `forage/reading.py:59` uses matching alignments solely to locate boundaries.
  Some real older alignments differ from their completed assembly. Such editions
  use existing chapter headings, or one complete-book section when boundaries
  cannot be established. Reader prose and downloads still retain the full
  assembled book. Malformed auxiliary alignment shapes cannot replace prose;
  malformed reading plans return a controlled unavailable response.
- `forage/webapp/app.py:348` pins publication revision and edition fingerprint
  into reading/download links. Mutable-edition changes return 409, with a
  latest-edition recovery link. Historical downloads stay on their selected
  immutable revision after the review pointer moves. Explicit release selection
  remains strict. Reading never promotes a publication pointer.
- `forage/reading.py:12` defines the shared attribution/CC BY 4.0 notice for the
  reader and plain-text download. It names the original author and Abridged Too
  Far, allows commercial reuse of editorial contributions with attribution,
  includes the license URL and change-notice requirement, and excludes source
  text/third-party rights without restricting public-domain material. This
  follows https://creativecommons.org/licenses/by/4.0/ and
  https://creativecommons.org/faq/ (adaptations and license scope).
- `forage/review_package.py:209` carries completed legacy text and only the
  completion fields needed by the reader; private assembly-report paths are
  omitted. Chapter-heading metadata is retained. Original pipeline files and
  immutable publications are not rewritten to add the notice; it accompanies
  the reader's downloadable edition. The software license is unchanged.
- The library uses completed current editions, including review editions. The
  user was asked about release-only selection; no release-only constraint was
  supplied, and this assumption was explicitly stated while implementing.
  Previously captured production state had no public release pointers.

### Validation

- Broad command: `.venv/bin/python -m pytest -q tests/test_reading.py tests/test_source_highlights.py tests/test_alignment_freshness.py tests/test_review_packaging.py tests/test_artifact_safety.py tests/test_webapp_security.py tests/test_publication_cache.py tests/test_request_limits.py tests/test_web_media.py tests/test_hosted_publication.py`
  — **260 passed**, six existing Starlette TestClient timeout warnings. This
  preceded the final controlled malformed-input responses; focused tests and
  the production-container suite ran afterward.
- Final focused command: `.venv/bin/python -m pytest -q tests/test_reading.py tests/test_review_packaging.py tests/test_artifact_safety.py`
  — **83 passed**. Coverage includes complete versus partial/missing assemblies,
  complete endings independent of mappings, licensed UTF-8 attachments,
  pinned revisions, stale-version rejection, corruption, confinement,
  Markdown-only legacy text, safe fallback boundaries and packaging privacy.
- `FORAGE_DOCKER_TESTS=1 DOCKER_HOST=unix:///run/user/1000/docker.sock .venv/bin/python -m pytest -q tests/test_container.py`
  — **nine passed**. The restarted hosted-publication test now verifies the
  anonymous reader, licensed text download and shipped reader JS/CSS. The final
  container matches all 71 application source files in the working tree.
- `.venv/bin/python /tmp/forage-reader-corpus.py` reconstructs all five packaged
  books from reading sections and verifies each complete assembled text is
  present in its download: **205,105 words**, all passed in 0.109s. Existing
  Dragon Maiden headings support five reading sections; other books expose
  28, nine, 29 and 33 sections respectively. This is navigation over existing
  text, not invented chapter content or silently omitted prose.
- `node /tmp/forage-reader-browser.cjs` passes for library/book routes, all nine
  Gatsby chapters, next/previous/back/reload, text size, themes, real plain-text
  downloads, scoped license links, anonymous access, stale/missing editions and
  review entry links. Light/dark desktop and 390px/320px layouts have no
  horizontal overflow or browser exceptions. Screenshots visually inspected.
- `node /tmp/forage-reader-xss.cjs` passes for literal HTML in title/prose,
  disabled browser storage and malformed URL handling. No script execution.
- Both JS files pass `node --check`; `git diff --check` passes. Logs are
  `/tmp/forage-reader-{regression,final-tests,container-tests,browser,xss,corpus}.log`;
  final image hashes are in `/tmp/forage-reader-image-hashes.json`. The temporary
  browser preview server was stopped after verification.

### Structure and forward impact

- Completed reading content/export policy belongs to `forage.reading`;
  ArtifactStore selects the edition, API endpoints reuse existing revision
  validation and read admission, and the separate client renders text only.
  The established plain-text conversion helper is reused. No new dependencies,
  model calls, paid generation, production requests or review/account mutations.
- The download adds attribution and license outside the preserved book body.
  Licensing is scoped explicitly rather than claiming ownership of the original
  author’s text or certainty about copyright in generated material.
- README and architecture document routes, completion policy, provenance,
  licensing scope and packaging. No placeholders or acceptance gaps remain in
  the local implementation. Publication/deployment remains a separate action;
  current live v27 is unchanged.

# Terms of Use and contribution consent audit

## 2026-10-25

### Verdict

Passes functional, structural and forward-impact review locally. The public
terms page and agreement are exposed in the tested application and container;
they are **not release-verified**. No commit, push or deployment was requested
for this extension. Live Fly v27 remains unchanged. This is an implementation
audit, not a claim of legal enforceability in every jurisdiction.

### Findings and evidence

1. Both website surfaces expose the same public Terms of Use, including the
   reading license, express copyright grant and acceptable use policy:
   `forage/webapp/static/reader.html:16`, `static/index.html:35`,
   `static/terms.html:19`, and `forage/webapp/app.py:258`. Static terms require no
   login or JavaScript and retain the app's CSP. CC BY 4.0 permits commercial
   reuse; contributors retain ownership and request collective attribution.
   Site participation rules add no restrictions to downstream CC rights.
   Source/public-domain/third-party material and pre-acceptance contributions
   are explicitly distinguished. The reading notice and download carry the
   reviewer credit (`forage/reading.py:154`). Official CC references consulted:
   https://creativecommons.org/licenses/by/4.0/legalcode and
   https://creativecommons.org/faq/.
2. New contributions cannot bypass assent by calling the API directly:
   `forage/webapp/app.py:172`, `:277`, `:623`, `:690`, `:728` share one dependency
   for notes of all scopes, edits and revision decisions. Existing identity,
   ownership, rate-limit and origin checks remain effective. Acceptance is a
   strict boolean for the current version and authenticated account; admin
   payloads cannot select another accepting user. Account administration,
   deletion and publication transport do not imply acceptance.
3. `forage/webapp/accounts.py:107` and `:131` implement an additive table and
   idempotent receipt (account ID, version, first acceptance timestamp).
   Existing accounts receive no automatic acceptance. Receipts persist across
   restart and account deletion; recreated usernames have fresh IDs. Old
   versions remain recorded but do not authorize writes under changed terms.
4. All client contribution paths use `contributionApi` and one explicit,
   initially unchecked agreement (`forage/webapp/static/app.js:75`, `:82`,
   `:131`, `:923`, `:990`, `:1047`, `:1083`, `:1183`, `:1226`). Terms open in a
   separate tab to preserve drafts. Cancelling, failed acceptance and stale
   terms are handled, including a nested note-edit dialog. The keyboard guard
   at `:1284` prevents Escape from discarding the underlying composer when an
   agreement dialog is open. No local-storage flag substitutes for server
   consent.

### Verification

- `.venv/bin/python -m pytest -q tests/test_terms.py tests/test_accounts.py tests/test_webapp_security.py tests/test_revision_review.py tests/test_reading.py`
  — **90 passed**, one existing Starlette deprecation warning.
- `.venv/bin/python -m pytest -q tests/test_web_media.py tests/test_request_limits.py tests/test_deploy_config.py tests/test_review_lifecycle.py tests/test_auth.py tests/test_review_transport.py tests/test_review_sync.py tests/test_review_packaging.py tests/test_artifact_safety.py tests/test_publication_cache.py tests/test_source_highlights.py tests/test_alignment_freshness.py tests/test_pipeline_review.py`
  — **284 passed**, 13 existing Starlette warnings. This covers existing note
  ownership, pipeline decisions, media feedback, transport and read safety.
- `FORAGE_DOCKER_TESTS=1 DOCKER_HOST=unix:///run/user/1000/docker.sock .venv/bin/python -m pytest -q tests/test_container.py`
  — **nine passed**. After extending the restart test with the terms page and
  exact acceptance receipt, the same command with
  `-k hosted_publication_and_feedback` passed (**one**, eight deselected).
  All **72 application files** in `forage-review:pytest` match local hashes.
- `node /tmp/forage-terms-browser.cjs` — passed public links from library,
  reader and editorial section; light/dark terms page down to 320px; unchecked
  assent; native validation; Escape preserving the draft; separate terms tab;
  failed receipt recovery; saved contributions; persistence on reload;
  stale-version retry; nested edit cancellation and successful resubmission.
  No browser exceptions. Mobile screenshots visually inspected.
- `node /tmp/forage-reader-browser.cjs` — reading regression passed, including
  complete licensed TXT download, navigation, theme/type controls, anonymous
  access and mobile layouts. Both JS syntax checks and `git diff --check` pass.
- Evidence: `/tmp/forage-terms-{focused,regression,container,container-restart,browser,reader-browser}.log`
  and `/tmp/forage-terms-image-hashes.json`. Browser work used only a temporary
  preview database, test accounts and local artifacts; no live account, review,
  book or paid model call was touched.

### Completeness, structure and forward impact

- All requested local acceptance criteria are addressed: terms links in both
  views, express CC grant with commercial use and acceptable use. Licensing
  does not claim an assignment or retrofit consent onto existing content.
- AccountStore owns assent persistence; route dependencies own enforcement;
  the editor shares one dialog/API helper. No new dependencies or duplicated
  contribution enforcement. Terms version and page date are checked together
  by tests and their update procedure is documented in README.
- Account and review migrations are additive; existing identity, publication
  and artifact contracts remain intact. No placeholders, silent permission
  failures or deferred implementation items. Deployment remains separate.
- A license-text change changes reading edition identity, as designed; stale
  pinned download URLs ask readers to reopen the current edition. Future
  contribution agreement changes must increment the version and retain prior
  text in version control. No structural remediation remains.

# Lightweight visual polish audit

## 2026-10-25

### Verdict

Passes functional, structural and forward-impact checks locally. The reader,
editorial index, chapter review and terms page have a coherent visual treatment
without adding dependencies or network fetches. Exposed in the local preview;
not release-verified. Fly v27 and the earlier container image remain unchanged.

### Findings and evidence

1. `forage/webapp/static/app.css:25` and `reader.css:3` align light/dark colors,
   type and borders. Library cards use restrained spine accents and consistent
   metadata alignment (`app.css:226`, `reader.css:56`). Reading controls and
   legal text receive clearer containers without altering book prose
   (`reader.css:69`, `:91`). Decorative numbering is hidden from accessibility
   names (`app.js:409`, `reader.js:82`). Editorial branding now uses Abridged
   Too Far; the source highlight colors and semantics remain intact.
2. The editorial index's fixed 19rem card minimum previously overflowed a
   320px viewport. The bounded grid minimum fixes this (`app.css:226`). The
   header wraps on phone/tablet widths, buttons have larger targets, inputs use
   readable mobile sizing, and forms/toasts fit their viewport (`app.css:729`).
   A labelled native chapter select replaces the narrow numeric link grid on
   smaller screens (`app.js:464`, `app.css:751`). It reuses the existing route
   builder, preserving edition selection and browser history. Desktop links
   remain available.
3. Secondary edition/media/download links use native details/summary, keeping
   every existing destination accessible (`app.js:204`). No menu framework,
   custom animation or additional state machine. Theme preference reads/writes
   now tolerate unavailable storage, matching the reader (`app.js:371`). The
   expensive header/backdrop blur was removed. Source text, API behavior,
   account permissions, contribution assent and persistence are unchanged.

### Verification

- `node /tmp/forage-polish-check.cjs` passed **50 layout combinations**: library,
  editorial index, reader, review chapter and terms at 320, 390, 768, 1024 and
  1440px, in light and dark themes. No horizontal overflow or external assets.
  Primary ink, muted text and accent tokens meet 4.5:1 contrast against paper
  and surface in both themes. This is a targeted contrast check, not a claim
  of a full accessibility certification.
- The same browser run verified touch chapter selection/back navigation,
  edition/media navigation, mobile theme switching, sign-in and admin controls
  through 320px, keyboard skip links, reduced-motion settings and disabled
  storage. No JavaScript errors. Chromium mobile emulation was used; physical
  devices and other browser engines were not tested. A final DOM check confirms
  decorative numbers have `aria-hidden="true"` in both indexes.
- `node /tmp/forage-reader-browser.cjs` and
  `node /tmp/forage-terms-browser.cjs` passed the existing reading/download and
  contribution agreement flows, including cancelled drafts and nested editing.
- `.venv/bin/python -m pytest -q tests/test_reading.py tests/test_terms.py tests/test_source_highlights.py`
  — **61 passed**. `node --check` on both clients and `git diff --check` pass.
- Static file comparison against `/tmp/forage-polish-before/` shows **5,121
  additional bytes uncompressed, 1,050 bytes gzip** across changed assets. No
  fonts, images, libraries or new requests were introduced. Local render
  measurements in `/tmp/forage-polish/metrics.json` are smoke evidence only,
  not production/network benchmarks. Desktop, mobile and dark screenshots in
  `/tmp/forage-polish/` were visually inspected.
- Logs: `/tmp/forage-polish-{check,reader,terms,tests}.log`. Only temporary test
  accounts/artifacts were used. No paid model calls or live mutations.

### Completeness, structure and forward impact

- Requested presentation improvements, simple/fast operation and mobile/desktop
  layouts are covered. No implementation items deferred or placeholders added.
- Styling stays in the existing stylesheets; small DOM changes reuse native
  controls and shared navigation. The reader remains separate and lightweight.
- Existing source/draft comparison, note ownership, terms and reading content
  contracts are preserved. The deployment image must be rebuilt for a future
  release; this audit does not reuse the older image's hashes for new assets.
- README and STATUS describe the result and its local-only release status.
  No unresolved findings requiring remediation.

# Web application security audit

## 2026-10-25

### Verdict and scope

**Two open findings: one conditional medium and one low.** No critical or high
issue was identified in this review. This is not an assertion that no other
vulnerability exists. Both findings predate the uncommitted reading, terms and
visual changes (confirmed against HEAD). No application code was changed by
this audit.

Audited the current working tree, including reader/downloads, contribution
assent, browser rendering, authentication/session lifecycle, note ownership,
publication upload/asset confinement and request admission. Rebuilt and tested
the production-style container locally. Live checks were six ordinary,
unauthenticated GETs only; no live login guesses, writes, exploit attempts,
load tests or account access. The reading/terms/style features remain local;
live `/read` and `/terms` still return 404 as expected for v27.

### Findings

1. **SEC-20261025-01 — Medium, conditional: direct Docker clients can forge
   their rate-limit identity even with application proxy trust disabled.**
   - Evidence: `Dockerfile:109` unconditionally starts Uvicorn with
     `--proxy-headers --forwarded-allow-ips '*'`. Uvicorn rewrites the ASGI
     client address before `forage/webapp/auth.py:96` reads it when
     `FORAGE_TRUST_PROXY=0`. Disabling the app flag therefore does not disable
     trust in caller-controlled `X-Forwarded-For` at the server layer.
   - Reproduced in the freshly built `forage-review:pytest` image with a
     temporary `/data` filesystem and `FORAGE_TRUST_PROXY=0`: 31 incorrect
     logins for distinct usernames from an unchanged address produced 30 × 403
     and then 429. Changing only the forwarded address per request produced
     31 × 403, bypassing the IP budget. The per-account attempt limit remains
     effective; this is rate-limit evasion, not an authentication bypass.
   - Exposure condition: the container is reachable directly, as in a local
     or self-hosted deployment. No bypass through the deployed Fly proxy was
     demonstrated. In the configured Fly path the app prioritizes Fly's
     platform-supplied client header; that distinction must be retained.
   - Remedy: make proxy trust consistent and opt-in at both layers. Disable
     Uvicorn proxy rewriting when running directly, or restrict it to known
     proxy peers. Do not assume the application flag cancels the hardcoded
     CLI wildcard. Add an integration regression for the direct-server path.
   - Reproduction: `.venv/bin/python /tmp/forage-security-docker-proxy.py`;
     results in `/tmp/forage-security-20261025-docker-proxy.json`. Independent
     ASGI reproduction is in `/tmp/forage-security-audit-20261025.py`.
   - Primary references: [Uvicorn proxy settings](https://uvicorn.dev/settings/#http)
     and [Fly request headers](https://docs.fly.io/networking/request-headers).

2. **SEC-20261025-02 — Low: account deletion does not stop an already admitted
   note creation before it commits.**
   - Evidence: `forage/webapp/app.py:623` checks the session and contribution
     agreement before preparing the note, but `forage/webapp/store.py:1096`
     inserts without rechecking the author account inside the transaction.
     In contrast, update/delete/revision decisions recheck the actor through
     `_require_owner` at `forage/webapp/store.py:1110`.
   - A deterministic local concurrency reproduction paused a legitimate note
     POST immediately before its insert, deleted the reviewer through the
     administrator API (204), and resumed the POST. It returned 201 and left a
     new note owned by the now-absent account. A subsequent POST returned 401.
     This affects requests already in flight at revocation, not new requests
     using a revoked session, and does not confer admin privileges.
   - Remedy: validate the authenticated author in the same serialized database
     transaction that creates a human note, analogous to existing edits and
     deletions. Cover account deletion between request admission and insert.
   - Reproduction: `.venv/bin/python /tmp/forage-security-audit-20261025.py`;
     `/tmp/forage-security-20261025-repros.json` records deletion 204, pending
     POST 201, persisted note, absent account and subsequent POST 401.

### Verification and positive results

- `.venv/bin/python -m pytest -q tests/test_auth.py tests/test_accounts.py tests/test_note_ownership.py tests/test_terms.py tests/test_webapp_security.py tests/test_request_limits.py tests/test_artifact_safety.py tests/test_store_ids.py tests/test_hosted_publication.py tests/test_publication_cache.py tests/test_reading.py tests/test_source_highlights.py`
  — **300 passed**, covering password/session handling, role separation,
  ownership, CSRF/origin rejection, consent, path safety, bounded uploads,
  immutable asset verification, read admission and escaped comparisons. The
  two additional reproductions above are gaps beyond these existing checks.
- `FORAGE_DOCKER_TESTS=1 DOCKER_HOST=unix:///run/user/1000/docker.sock .venv/bin/python -m pytest -q tests/test_container.py`
  — **nine passed**, including non-root operation, persistence, pinned packages
  and closed schema routes. All **72 application files** in the new image
  match the current source, including the visual pass. Image evidence:
  `/tmp/forage-security-20261025-image-hashes.json`.
- `.venv/bin/python /tmp/forage-security-browser-server.py` with
  `node /tmp/forage-security-browser.cjs` passed actual stored hostile strings
  in book titles/authors, chapter names, source and draft prose, review notes
  and account display names. They render as literal text. Generated diff HTML
  escapes them, and TXT exports use plain-text MIME, attachment disposition
  and `nosniff`. No injected elements, script execution or browser exceptions.
  The server used a temporary directory/database and was stopped afterward.
- Release-specific [PyPI advisory data](https://docs.pypi.org/api/json/#get-a-release)
  returned **no known vulnerabilities for all 19 pinned web packages** on this
  date, with no failed queries. Results are in
  `/tmp/forage-security-20261025-dependencies.json`. This excludes operating
  system packages and the separate pipeline's full dependency environment.
- A bounded pattern scan of 14,023 tracked/unignored text files found no
  provider-token/private-key candidates; no credential values were printed.
  This was not a complete git-history or entropy-based secret audit.
  `/tmp/forage-security-20261025-secret-scan.json` records the scope/results.
- Live GETs to health, root, anonymous session and account-list paths confirmed
  CSP, HSTS, nosniff and frame protections; session/account responses are
  no-store and account listing returns 401. `/read` and `/terms` are not yet
  deployed. No authenticated live cookie or account state was inspected.
  Evidence: `/tmp/forage-security-20261025-live.json`.
- Logs are `/tmp/forage-security-20261025-{tests,container,repros,docker-proxy,browser}.log`.
  All exploit reproductions used temporary local state. No production data or
  paid model services were touched.

### Completeness, structure and forward impact

The requested audit is complete; remediation is outstanding. Functional
security checks passed within their stated scope. Structural review found
inconsistent proxy trust across server/application layers and inconsistent
account revalidation at creation versus mutation. These should be addressed
before depending on direct-container rate limiting or strict immediate
revocation of pending writes. No new weakness was identified in the reader,
terms acceptance or presentation changes. No full host/OS penetration test,
physical-device testing or live authenticated exploitation is claimed.

### Remediation mapping

- SEC-20261025-01: align Docker/Uvicorn proxy trust with deployment mode and
  verify direct clients cannot choose their limiter key.
- SEC-20261025-02: recheck account identity atomically for human note creation
  and verify a pending POST cannot commit after account deletion.

# Reading room, terms and visual polish release verification

## 2026-10-25

### Verdict and deployed scope

Release-verified on https://forage-review.fly.dev, Fly **v28**, following the
user's deployment request. The separate public reader, complete plain-text
downloads, scoped CC BY 4.0 notice, Terms of Use, explicit contribution assent
and responsive visual updates are live. This deploy does not remediate
SEC-20261025-01 or SEC-20261025-02; both findings remain open.

### Release evidence

- Immutable tested image:
  `registry.fly.io/forage-review@sha256:ac605df60f6f49d761726c439ca8192132d2945378560470b222bbcee2607b63`.
  All 72 application files match the working tree, audited/tested image and
  running container. The prior 300 security/regression tests and nine rebuilt
  container tests cover this unchanged application code. No additional build
  or dependency resolution occurred during deployment.
- Deployment used the verified image digest with `--ha=false --update-only
  --strategy rolling`. Machine `87e005f0262398` remains started in iad with
  volume `vol_re176w7xje1gj214` and a passing HTTP health check. Configuration,
  secrets, session epoch and single-machine topology are unchanged.
- Before/after public captures match for five books, all 115 review chapters,
  456 notes, existing downloads and publication pointers. SQLite integrity
  passes; all existing comments, review metadata, revision reviews and users
  match the consistent backup. Three accounts, one revision decision and all
  780 volume artifact hashes are preserved. The additive contribution-assent
  table is present and no legacy acceptance was inferred.
- The live reader lists five books totaling 199,811 words in the selected
  production editions. All five UTF-8 plain-text downloads exactly match
  exports from their authoritative completed assemblies plus the license
  notice. Checks verify the edition/revision pins, CC BY 4.0 attribution,
  commercial-use wording, third-party-rights scope, attachment disposition,
  text/plain MIME type and nosniff header. `/read` and `/terms` return 200 with
  expected security headers. Production totals differ from the earlier local
  packaged-corpus totals because mounted/current publication editions take
  precedence; no prose or publication pointers were changed.
- Live Chromium checks pass for five page types across five widths
  (320, 390, 768, 1024 and 1440px) in light and dark themes: 50 layouts with no
  horizontal overflow or browser exceptions. Reading navigation/back, font
  size, complete download and mobile review chapter selection pass. Reading
  prose remains separate from review/source UI, and abridged review paragraphs
  remain plain. Desktop library and mobile reader screenshots were inspected.
- Existing admin login, three-account listing, Secure/HttpOnly/Lax session
  cookie and logout pass. The new agreement opens unchecked; cancellation
  preserves the unsaved draft. Browser verification explicitly blocked all
  writes other than its own login/logout and submitted no notes, account
  changes, acceptance receipts or publication changes.
- Scripts, captures, source hashes, screenshots and results are recorded in
  `/tmp/forage-reading-release-20261025/`, including `verification.json`,
  `reading-live.json`, `public-after-summary.json`, `verify-remote.log`,
  `live-browser.log` and `deploy.log`.

### Recovery and forward impact

Consistent SQLite backup: `/data/backups/reading-20261025/review.db`, alongside
the artifact hash manifest. Volume snapshot `vs_1gYb2gGP09zsonjMKR1yxZL` was
confirmed created at 2026-10-25T15:55:41Z with five-day retention. The previous
machine image is
`registry.fly.io/forage-review@sha256:0efa9b064ca9cb0fda29b071966432a5b29da8e66640e2c1aca0be3689d21f42`;
its identity is captured for rollback. The schema migration is additive.

No paid model calls, book regeneration, review decisions or content republishing
were performed. New human review contributions now require the explicit terms
agreement; existing contributions were not retroactively relicensed. Changes
remain uncommitted/unpushed, and the deployed source hashes identify the working
tree based on `76debce`. Security remediation remains separate outstanding work.

### Source control verification — 2026-10-25

Following the user's commit-and-push request, fetched origin and confirmed zero
divergence from `origin/main`; no rebase was needed. The issue tracker contained
no issues to associate with this user-requested work. The changes are grouped as:

- `2d2e2d0` — public reading editions, complete licensed plain-text downloads,
  contribution terms/assent, packaging, corresponding tests and documentation.
- `eaea9db` — responsive reading/review styling, touch controls, chapter
  selection, grouped edition links and resilient theme preferences.

The split reused the saved pre-styling source for the first commit without
altering the working files. All 72 committed application files match the source
hashes verified on Fly v28. The existing security/container/browser results
therefore cover the committed code; no code changed during checkin. Release and
security documentation is recorded separately. The two security findings remain
open, and this checkin does not change the live deployment or book content.

# Chapter-six critic reference investigation

## 2026-10-25

The user reported a confusing final critic suggestion citing paragraph 34.
The matching published finding is The Secret Adversary, chapter 006,
`pipeline_dcfdb9aa2143c6cdbbfa9482536e717599bb388c`, titled “Shared realisation
about Julius folded into Tommy's speech.” The investigation confirms a
presentation mismatch; the quoted evidence and published prose are intact.

### Finding — inconsistent paragraph numbering obscures the relevant passage

- Critic contexts number paragraphs from 1 (`forage/full_run.py:478`), and
  `renderEvidence` displays those recorded numbers (`static/app.js:638`).
  The main review page instead displays the zero-based alignment indices as
  `draft N` and `src N` (`static/app.js:780`). Evidence has no navigation link
  to the corresponding current passage.
- This finding cites **original source paragraph 34**, which is displayed as
  **src 33**, and **reviewed draft paragraph 25**, displayed as **draft 24**.
  Its second source citation, paragraph 36, is **src 35**, a fully cut passage.
  Draft 34 discusses Julius's family relationship to Jane and is unrelated.
- The substantive suggestion is optional: restoring the sentence about Tommy
  and Tuppence having the same thought would preserve their shared realization
  before taking a taxi to meet Julius. The critic records medium confidence,
  `tradeoff` priority and counterevidence that the essential action survives.
  It is not a confirmed continuity failure or an instruction to edit draft 34.

### Verification and forward impact

Fetched the live chapter and checked all five final findings / 17 citations
against the saved `release_review_2` input documents. Every citation matches
its recorded paragraph; all citations into the current source/draft match
the displayed zero-based index plus one. The entire live abridged chapter
matches the frozen reviewed draft, and every finding's current-text check
passes. No stale-text or wrong-chapter evidence was found in this scope.

Read-only live Chromium verification reproduces the labels, confirms the
quoted source is beneath draft 24, confirms draft 34 is unrelated, and finds
no evidence jump links or browser errors. Evidence and screenshots are in
`/tmp/forage-chapter-six-investigation-20261025/`, including `live-chapter.json`,
`citation-checks.json`, `browser-result.json` and `browser.log`.

Remediation should display consistent human paragraph numbers and provide
verified links to the current source/draft passage, retaining recorded
document/version labels for historical evidence. Internal alignment indices,
comment anchors and immutable evidence must not be renumbered. The interface
should retain the optional/uncertain nature of this finding. This investigation
does not certify the editorial judgment of the other suggestions. No code,
prose, reviewer decisions or live data were changed; the display issue remains
open. No paid model calls or pipeline reruns were made.

# Paragraph numbering and evidence navigation repair

## 2026-10-25 — implementation verification

Implemented the user's requested numbering correction and citation navigation.
All visible abridged/source paragraph labels, changed-paragraph lists and
multi-paragraph note locations now start at one. They explicitly distinguish
source from abridged text. Internal alignment indices, DOM paragraph IDs, note
anchors, stored critic evidence and existing `?p=` links remain unchanged.

Evidence links match the recorded quotation uniquely against the selected
chapter's current source/draft, normalizing whitespace and straight/curly
quotation marks. They do not infer a location from a potentially old paragraph
number. A per-chapter normalized index avoids repeatedly rebuilding the text
inventory; duplicate source displays are deduplicated by source index. Absent
or ambiguous same-chapter evidence says it has no unique passage match.
Earlier-draft and other-chapter records retain their labels without a jump.

Links preserve the selected publication revision, clear filters that could
hide the target and focus/scroll to the matching paragraph. Source links use
`?s=` with an unchanged zero-based index and open the cut-material disclosure
when needed. Keyboard paragraph navigation removes `s` when switching back to
an abridged target. The change introduces no backend/API or database migration,
external assets, library dependencies, model calls or content regeneration.

- **63 existing review regressions passed** across pipeline review, revision
  decisions, note ownership and source highlights. Six existing Starlette
  TestClient timeout deprecation warnings remain.
- **Nine real-container tests passed** against the rebuilt image in 23.18s.
- Local Chromium used captured production API responses to reproduce chapter
  six's actual finding. All three evidence links now reach source 34, cut
  source 36 and abridged 25; all visible numbers match the critic's convention.
  Filter recovery, focus, reload/back, keyboard navigation, pinned revision
  links and legacy `p=34` passed. A moved quote follows its unique new location;
  removed, duplicate, earlier-draft and other-chapter quotes cannot generate
  incorrect links. Ten light/dark layouts from 320–1440px have no overflow or
  browser exceptions. A focused-source desktop screenshot was inspected.
- `node --check` and `git diff --check` pass. Source, logs, browser scenarios
  and screenshots are in `/tmp/forage-numbering-release-20261025/`; review
  regression output is `/tmp/forage-numbering-tests.log`.

Functional, structural and forward-impact review found no remaining issue in
the numbering/navigation change. At this checkpoint it is implemented and
verified locally/in-container; live release verification follows separately.
The previously identified security findings remain open and are outside this
presentation change.

## 2026-10-25 — live release verification

Deployed the verified image as Fly **v29**:
`registry.fly.io/forage-review@sha256:c8178de9020b1e7ab325d3c2a28c9f25f2c5b482092902477a2e497165d16db1`.
All 72 application files match the tested source/image and running container.
Machine `87e005f0262398` and volume `vol_re176w7xje1gj214` are unchanged, with
one healthy worker/machine and no configuration or secret changes.

Live Chromium verifies the actual chapter-six finding in light/dark themes
and ten desktop/mobile layouts. Its three links reach source paragraph 34,
fully cut source paragraph 36 and abridged paragraph 25. Links retain edition
selection across reload, focus the destination, and preserve the original
`p=34` link's target (now visibly abridged paragraph 35). No browser errors,
horizontal overflow, prose highlighting regressions or verification writes.
Live desktop citation and mobile abridged-target screenshots were inspected.

Before/after public captures match for all five books, 115 chapters, 456 notes,
publication pointers and existing downloads. SQLite integrity is OK; all
comments, review metadata, three revision decisions, three accounts and the
one contribution-terms receipt match the fresh backup. All 780 volume artifact
hashes are unchanged. All five complete reader downloads still match their
selected assemblies and license notices (199,811 words across the editions).

The consistent database backup was made before deployment at
`/data/backups/numbering-20261025/review.db`. A private downloaded copy at
`/tmp/forage-numbering-release-20261025/review-before.db` also passes integrity
verification. Fly initially queued the requested volume snapshot; this static
display update proceeded with the verified backup and previous image ready.
Snapshot `vs_oZLPGZ7p1lmt83k7g8LZ3w` was subsequently confirmed created at
2026-10-25T19:53:31Z with five-day retention. The prior machine image for rollback
is `registry.fly.io/forage-review@sha256:f189e1637f55889978b96d465cdefe11fd8bf8125c990774b085b7e781e4323e`.

Release evidence is in `/tmp/forage-numbering-release-20261025/verification.json`
and adjacent deployment, storage/public comparisons, browser results and
screenshots. `git diff --check` passes. The paragraph-reference presentation
finding is resolved and release-verified. No prose, note ownership, review
decisions, stored indices or critic evidence changed. No model generation,
commit or push was performed; the working tree is based on `345e8b3`.

# Saved reviewer feedback verification

## 2026-10-25

The user asked to verify newly submitted comments and dismissed critic
feedback. Read-only live feedback captures across all five books and browser
checks confirm the following in The Secret Adversary, chapter 006:

- Carter's warning: a current change request retains “Agree with suggestion to
  retain a little more this section to provide continuity.”
- Government forms: a current change request retains “I agree”.
- Attribution of “When did you last see your cousin?”: a current change request
  retains “agreed”.
- Julius's hustling motive/energy: one recorded dismissal, shown in Review
  history and absent from Suggested issues.
- The shared realization about Julius: still pending, with no dismissal or
  change request recorded. This is an observed undecided item, not a failed
  write demonstrated by this check.

All three requests match the current chapter/revision and have intact decision
history. A read-only, in-memory projection through the actual feedback
eligibility/normalization/anchor code yields three unblocked chapter-six
requests, preserving the complete critic explanation plus the reviewer's
comment. The dismissed and undecided findings are inactive for repair. Two
earlier human notes in chapter 003 (telegraph form and Glassware Company
location) are also eligible/unblocked and remain attached exactly to visible
abridged paragraphs 13 and 14. A whole-book feedback pass therefore currently
has five eligible pending items; the prior chapter-two repair is accepted.

Live Chromium verifies all saved request text/statuses, dismissal placement,
pending state, chapter-three note placement, and persistence across reload on
desktop/mobile, without browser errors or any writes. A fresh feedback fetch
matches the capture made before verification. Publication pointers are unchanged.
No local feedback import, application of comments, model call, text regeneration,
review decision or production mutation was performed. Evidence is in
`/tmp/forage-feedback-check-20261025/`, including `current.json`, `recent.json`,
`pipeline-check.json`, `browser.log` and `feedback-after.json`. No defect was
found in saving, attachment, display or repair eligibility within this scope.


# Login state and account navigation Audit

## 2026-10-25

### Verdict

The local change passes functional, structural and forward-impact review for
correct sign-in status and clear account navigation. It is exposed and verified
locally, not release-verified. No deployment, commit, production account mutation
or paid model request was performed. Existing numbering/citation changes and
prior audit records are preserved.

### Findings

1. Resolved: successful login discarded its session payload, then depended on
   another GET whose failure was swallowed. Aborting only GET `/api/session`
   after initial page load reproduced header `Sign in to comment` while the
   server returned role `reviewer`. Login/logout now apply their complete
   mutation responses; contribution-terms refreshes use the same session setter.
   Evidence: `forage/webapp/static/app.js:245`, `:256`, `:263`, `:270`;
   `tests/account_ui.cjs:54`, `:189`.
2. Resolved: clicking the username previously opened password fields immediately.
   The account overview now shows identity/role and explicit Change password and
   Sign out actions. The password form is a separate native dialog.
   Evidence: `forage/webapp/static/app.js:351`, `:377`;
   `forage/webapp/static/app.css:785`; `tests/account_ui.cjs:201`.
3. Related stale-state cases are covered. Request versions reject late reads
   after login/logout; repeated submissions cannot overlap login requests.
   Focus/visibility/restored-page events refresh shared-cookie sessions. Failed
   background reads retain the last known state. A changed identity updates the
   header/state and refreshes the view unless a contribution form is open, in
   which case its text is preserved and a toast explains the sign-in change.
   Every write remains server-authorized. Evidence:
   `forage/webapp/static/app.js:288`; `tests/account_ui.cjs:80`, `:94`, `:109`,
   `:129`, `:150`, `:171`.

Commands used:

- `NODE_PATH=/mnt/data/playwright-cache/node/node_modules FORAGE_TEST_CHROME=/home/tp/.cache/ms-playwright/chromium-1187/chrome-linux/chrome .venv/bin/python -m pytest tests/test_account_ui.py -q`
  passed in 8.23 seconds. This runs ten Node/Playwright scenarios against a
  temporary artifact tree and SQLite database. Coverage includes no document
  reload, admin/reviewer controls, incorrect credentials/retry, initial/network
  failures, delayed reads, duplicate submit, tab changes, terms refresh, unsent
  notes, actual password change and subsequent login, Escape focus restoration,
  no page errors, and eight layouts (320/390/768/1440 pixels, light/dark).
- `.venv/bin/python -m pytest tests/test_accounts.py tests/test_auth.py tests/test_terms.py tests/test_note_ownership.py -q`
  passed: 58 tests in 38.77 seconds.
- `node --check forage/webapp/static/app.js`,
  `node --check tests/account_ui.cjs`, and `git diff --check` pass.

Desktop and 320px account-overview screenshots and a 320px password screenshot
were inspected at `/tmp/forage-account-ui-20261025/`. Password fields appear only
following their explicit action; labels, buttons and dialogs fit.

### Completeness

- Truthful state: exposed locally; not deployed or release-verified.
- Header consistency: addressed, including failed/delayed reads and returning
  tabs. The index also stops asking signed-in users to sign in.
- Account UX: addressed with separate overview and password dialog.
- Mobile/desktop, keyboard and success/failure checks: proven within the
  browser/API scope above. No schema, authorization or endpoint change.
- Placeholder audit: clean; no stub, guessed identity or unconditional success.

### Structural Assessment

One session setter owns header/state updates. Existing API/cookie and native
control patterns are retained. The request counter and mutation flag handle
separate async cases; no polling, browser-stored credential, runtime dependency
or backend pathway was added. Helpers remain small and connected to UI events.
The optional browser harness reuses isolated pytest fixtures; it skips explicitly
without Node/Playwright. README documents its invocation requirements.

### Forward Impact

No blocking finding within this scope. Server permissions remain authoritative.
A failed return-to-tab refresh retries on a later focus/visibility event; an
open contribution form is intentionally not redrawn by background refresh.
Deployment is outside this turn's request. The earlier two security findings
remain unchanged. No new product/runtime dependency or model call was added.


# Login state and account navigation deployment verification

## 2026-10-25

Fly **v30** deploys the previously audited login/account changes from the working
tree based on `345e8b3`. The running app passes health checks on the existing
single machine `87e005f0262398`, using volume `vol_re176w7xje1gj214`. The exact
tested image was pushed as `registry.fly.io/forage-review@sha256:d24f55ac30d3c02931d884f431972c98dc14e6c274b1a6f9742f7efdc2ba1031` and deployed with `--ha=false
--update-only --strategy rolling`. All 72 Python/JS/CSS/HTML application files
match source, the tested image and the running instance.

`DOCKER_HOST=unix:///run/user/1000/docker.sock FORAGE_DOCKER_TESTS=1 .venv/bin/python -m pytest tests/test_container.py -q`
passed all nine rebuilt-image tests in 22.15 seconds. The implementation's
58 API regressions and ten isolated browser scenarios passed before deployment.
Live Chromium checks then verified:

- The admin session established before deployment remains authenticated.
- Account identity, role controls and HttpOnly/Secure/SameSite cookie settings.
- Account overview has distinct password and sign-out actions and no password
  inputs; password inputs appear only after selecting their explicit action.
- Eight account layouts across 320/390/768/1440 pixels and light/dark themes,
  plus mobile password layout and cancellation.
- Login/logout update the header with GET `/api/session` deliberately blocked,
  without navigating/reloading the document; password input clears after login.
- Another open tab updates its sign-in state on return after login and logout.
- No uncaught browser errors or writes outside the session endpoints. No
  passwords, accounts, review content or contribution assent were changed.

All public before/after captures match: five books, 115 chapters, 457 comments,
publication selections and downloads. SQLite integrity is OK. The comments,
review metadata, five revision decisions, three users and one terms-acceptance
receipt exactly match the fresh backup; session records are excluded because
login/logout checks legitimately change them. All 780 volume artifact hashes
are unchanged. All five complete plain-text reader downloads match their
selected assemblies and copyright/license notices (199,811 total words).

A consistent SQLite backup was taken before deployment at
`/data/backups/account-ui-20261025/review.db`; its downloaded private copy at
`/tmp/forage-account-release-20261025/review-before.db` also passes integrity
verification. The volume snapshot was initially queued and is now confirmed
created: `vs_KA4ewADgkzQToD4lqnnZMN`, 2026-10-25T20:59:31Z, retention
5 days. The previous running image for rollback is
`registry.fly.io/forage-review@sha256:efd3934f8d1049c7ed663f8b66208805ec85f76cd82a5194b07131434c199784`.

Evidence is in `/tmp/forage-account-release-20261025/verification.json`, with
adjacent deployment logs, before/after data captures, browser script/results and
screenshots. The temporary browser session file was deleted after explicit
logout. `git diff --check` passes. The requested fixes are release-verified;
no model calls, commit or push were performed. Earlier security findings remain
unchanged by this frontend deployment.


# Audiobook generation pipeline examination

## 2026-10-25

### Verdict and scope

The audio implementation is exposed through the standalone `audiobook` command
and the optional `produce --outputs text,audio` branch, but is not ready to be
called reliable for long interrupted/incremental runs. Six offline probes expose
recovery, provider-contract, configuration, preflight and retry gaps beyond the
passing existing suite. No generation code was changed. No paid provider request,
production write, new audio, commit or deployment was performed for this audit.
No perceptual audio-quality claim is made.

The standalone command selects an assembled text, splits paragraphs/sentences
into bounded chunks (default 9,000 characters), and synthesizes sequentially with
ElevenLabs Multilingual v2 to MP3 44.1kHz/128kbps by default. It supplies adjacent
text and up to three previous request IDs for continuity. Successful cached
chunks need matching request/text hashes, audio byte hash/size and exact sidecar
text. Dry runs use a separate preview tree. Combination uses ffmpeg concat with
stream copy, stages replacement, and publishes a combined file beside the source.

The integrated branch explicitly consumes its workspace's current abridgment,
requires all chunks complete and (unless chunks-only is selected) successful
combination, builds confined portable media targets and snapshots verified files.
The website can serve per-chunk audio and accept timestamped editorial notes.
The public reading view currently exposes text/downloads, not an audiobook player.
Narration itself calls ElevenLabs, not Claude; the larger production runner may
execute other invalidated stages before it reaches audio.

### Findings

1. **AUDIO-20261025-01 — P1: interruption loses successful chunk provenance.**
   - Evidence: `forage/audiobook.py:233`, `:291`, `:309`, `:364`.
   - Audio/text pairs are persisted during the loop, but the sole manifest write
     occurs after the entire loop and combination/publication. KeyboardInterrupt,
     termination or a crash can leave paid output without reusable provenance.
   - Offline reproduction: interrupt the third request after two successful
     chunks. Two MP3s exist but no manifest; retry regenerates all three chunks
     and reuses zero. No old/corrupt data is falsely reused, but cost is repeated.
   - Remedy: checkpoint validated results after every successful chunk, preserve
     pending records and their settings, and test interruption before/during
     combination as well as synthesis.

2. **AUDIO-20261025-02 — P2: saved stitching IDs have no age check or fallback.**
   - Evidence: `forage/audiobook.py:234`, `:242`, `:278`, `:303`.
   - The next request uses IDs restored from cached chunks regardless of age and
     omits previous_text whenever IDs are supplied. There is no per-request
     creation timestamp; generated_at describes the latest manifest run, not
     necessarily when a reused clip was synthesized.
   - Offline reproduction: age a successful manifest to 2020, edit the last
     passage, rerun; the first regenerated request still sends the saved old
     ID and no previous-text fallback. The request was captured, not sent live.
   - ElevenLabs states that stitching IDs should be no older than two hours:
     https://elevenlabs.io/docs/eleven-api/guides/how-to/text-to-speech/request-stitching
     (checked 2026-10-25). That page also excludes eleven_v3 from stitching.
     Provider rejection/degraded continuity on an expired ID was not tested live.
   - Remedy: record actual request creation time and handle expired/unsupported
     stitching explicitly, without invalidating otherwise valid audio merely
     because transport context has expired.

3. **AUDIO-20261025-03 — P2: standalone/production configuration diverges.**
   - Evidence: `forage/cli.py:775`, `:792`; `forage/production.py:109`.
   - Standalone reads audiobook.model; production reads audiobook.model_id.
     Identical metadata selecting eleven_flash_v2_5 produces Flash in standalone
     but falls back to Multilingual v2 in production. Standalone also turns an
     explicitly configured context_chars=0 into 1200; production ignores the
     metadata context value. Default voice-settings payloads also differ.
   - Reproduced by invoking the actual CLI with synthesis captured and resolving
     production options for the same temporary Book. No provider was called.
   - Remedy: one validated settings resolver, consistent metadata keys and clear
     precedence, preserving explicit zero/false values.

4. **AUDIO-20261025-04 — P2: combined-output prerequisites fail after synthesis.**
   - Evidence: `forage/audiobook.py:286`, `:345`, `:446`.
   - ffmpeg/format support is checked only during combination. This environment
     has neither ffmpeg nor ffprobe on PATH. With a configured voice, a default
     combined run can spend all narration calls and only then discover it cannot
     deliver the requested file. Separate chunks remain recoverable.
   - Offline reproduction: three synthesis calls succeed before missing ffmpeg
     produces combine_error. Unsupported standalone combine formats have the same
     late-check structure. Existing nonzero exit behavior is correct.
   - Remedy: validate combination prerequisites before any paid request; retain
     explicit chunks-only mode as a supported output choice.

5. **AUDIO-20261025-05 — incremental-generation limitation: edits cascade.**
   - Evidence: `forage/audiobook.py:246`, `:249`, `:255`, `:303`, `:481`.
   - Whole-book chunks use sequential IDs rather than stable chapter boundaries.
     The complete request fingerprint includes neighboring text and prior
     provider request IDs. Changing a chunk can invalidate its predecessor,
     generate a new ID, and thereby invalidate all later chunks.
   - Offline reproduction: modify only chunk 3 of 6 without changing lengths;
     chunks 2 through 6 regenerate (five calls), and only chunk 1 is reused.
     This is conservative provenance behavior, not evidence of incorrect reuse.
   - Remedy: define stable chapter units and bounded stitching dependencies for
     chapter-local repair. Simply dropping context from hashes would falsely
     certify reused audio and is not an acceptable shortcut.

6. **AUDIO-20261025-06 — P2: response-body timeouts bypass retry handling.**
   - Evidence: `forage/audiobook.py:132`, `:144`, `:154`.
   - The client retries HTTP 429/selected 5xx and URLError but not TimeoutError
     from response.read(). Offline reproduction configured two retries, raised a
     body-read timeout, and observed exactly one attempt with TimeoutError
     escaping. generate_audiobook records that as a failed chunk.
   - Remedy: normalize transient read exceptions at the provider boundary;
     consider billing ambiguity before blindly retrying a completed synthesis.

### Current artifacts and operational prerequisites

- All five live `/api/books/<book>/media` responses currently have zero audio
  targets. No completed audiobook is published through the live media index.
- The checkout has seven historical chapter-test manifests from 2026-06-01,
  containing 14 audio files and one recorded failed request. None records a
  combined output or the current version-2 provenance. Those legacy samples are
  intentionally ineligible for current verified reuse; no migration was run.
- No voice is configured in the inspected base-book metadata or the two books
  in `work/_full_runs/2026-10-20-opus55/books`. Supply a chosen narrator explicitly
  or configure that workspace before a paid run. Provider account/quota access
  was not queried.
- Default root-workspace input is not the current deployed edition for Education
  or The Secret Adversary. Root defaults have 86,572 and 32,261 words respectively;
  their October full-run workspace copies have 72,612 and 40,927 words and exactly
  match the live raw abridgment.txt download hashes. Use the correct workspace or
  explicit input. The integrated runner already passes its current work text;
  the standalone command offers --input/--output-dir and environment workspace
  selection rather than a --workspace flag. Evidence:
  `forage/audiobook.py:415`; `forage/cli.py:760`; `forage/production.py:500`;
  `/tmp/forage-audio-audit-20261025/source-selection.json`.
- Audio targets have generic chunk names and duration_seconds=None. No chapter
  map, pronunciation-dictionary option, narrated-text verification or automatic
  listening-quality assessment is implemented in this producer. These are
  capabilities to consider, not newly reproduced correctness failures.

### Verification and completeness

`.venv/bin/python -m pytest tests/test_audiobook_reuse.py tests/test_production_runner.py tests/test_web_media.py tests/test_review_packaging.py -q`
passed **178 tests**, six existing TestClient deprecation warnings, in 48.81s.
These tests cover verified reuse, failure-safe replacements, preview isolation,
production/resume contracts, media review and packaging. They do not disprove the
new gaps above. All narration/model boundaries in executed tests were mocked.

`.venv/bin/python /tmp/forage-audio-audit-20261025/probes.py` reproduces the six
findings without network/model access and uses temporary files only. Captured
results and test output are in `probes.json` and `tests.log` alongside the script.
Official API contract was checked at:
https://elevenlabs.io/docs/api-reference/text-to-speech/convert
The endpoint, output format, three-ID cap and previous-text/ID precedence match
current documentation. Model-specific limits/capabilities are not validated by
the local client; switching model requires explicit appropriate chunk/settings
choices (https://elevenlabs.io/docs/overview/models).

### Structural assessment and forward impact

The producer owns chunk integrity and replacement safety; the runner and
publication boundary enforce completeness and confined verified assets. These
boundaries are sound. Configuration ownership is duplicated between CLI and
production, while the producer lacks durable per-chunk completion checkpoints
and an explicit provider-context lifetime. Correct these before relying on
full-book recovery or efficient chapter-local audio updates. Existing reliable
replacement safeguards and immutable publication contracts should remain intact.
The pipeline is implemented/exposed; full-book live generation, listening quality
and fixes for these findings remain unverified. This examination is complete;
implementation was not requested.

# Audiobook Recovery and Chapter Boundaries Audit

## 2026-10-26

### Verdict

The six AUDIO-20261025 findings are addressed locally. Functional, structural
and forward-impact review passes for the requested fixes, with 313 offline
regressions and real CLI dry runs against both current book editions. State is
**exposed**, not release-verified: no paid narration, listening test, deployment,
commit or push occurred. Earlier web UI changes in this working tree are preserved.

### Findings and remediation evidence

1. **AUDIO-20261025-01 resolved: interrupted progress is durable between chunks.**
   - `forage/audiobook.py:230`, `:247`, `:300` checkpoint all planned/reusable
     entries before synthesis and each subsequent result. Untouched valid tail
     entries survive an interrupted repair. Checkpoint failure stops later calls.
   - `tests/test_audiobook_recovery.py:15`, `:39`, `:56`, `:71` exercise interruption
     on the third call, interruption during repair/combination, and checkpoint I/O
     failure. Two completed requests are reused after the first interruption.
   - Existing byte/sidecar checks and rollback/recovery preservation still pass.

2. **AUDIO-20261025-02 resolved: saved provider IDs cannot expire in requests.**
   - `forage/audiobook.py:275`, `:287`, `:306` use bounded previous/next text,
     fingerprint the actual request, and retain synthesis time/provider IDs only
     as diagnostic metadata. The provider client no longer sends request IDs.
   - `tests/test_audiobook_recovery.py:89`, `:173` prove aged valid audio remains
     reusable and old version-2 conditioning cannot be misrepresented as current.
   - This deliberately replaces request-ID conditioning with text continuity;
     it does not silently remove a real request dependency from the hash.

3. **AUDIO-20261025-03 resolved: configuration has one owner.**
   - `forage/audio_settings.py:21`, `:71`, `forage/cli.py:768`, and
     `forage/production.py:110` share aliases, precedence, validation, voice-field
     merging, explicit zero/false handling and known model capabilities.
   - `tests/test_audiobook_recovery.py:244`, `:261`, `:279`, `:284` compare actual
     CLI manifests with production resolution and exercise invalid settings.
   - Defaults for eleven_v3 use its lower character cap and disable stitching;
     explicit incompatible settings fail before provider calls.

4. **AUDIO-20261025-04 resolved: combination preflight precedes spending.**
   - `forage/audiobook.py:212`, `:377` check MP3 combination support and ffmpeg
     availability before synthesis or replacement of prior output.
   - `tests/test_audiobook_recovery.py:183`, `:197` prove missing prerequisites
     preserve previous artifacts, issue zero additional requests, and do not
     prevent free previews. Explicit chunks-only remains supported.
   - ffmpeg is still absent locally. Its absence now produces an early actionable
     failure; it is not evidence that a complete audiobook has been generated.

5. **AUDIO-20261025-05 resolved: chapter-local IDs and bounded dependencies.**
   - `forage/audiobook.py:424`, `:472`, `:556`, `:563` recognize unique whole-paragraph
     plan headings in the supplied text, retain opening text, split long chapters
     within the limit, and constrain context to neighboring chunks in that chapter.
     Unknown/ambiguous headings preserve complete text with sequential chunks.
   - `tests/test_audiobook_recovery.py:107`, `:121`, `:146` show that editing chunk
     3 of 6 regenerates only 2/3/4, chapter growth leaves the next chapter's IDs and
     audio unchanged, and fallback chunking loses no text.
   - `forage/production.py:508`, `:632` expose chapter titles in review targets and
     include manifest version 3 in stage provenance. The integrated media test at
     `tests/test_production_runner.py:264` verifies chapter target IDs/titles and
     exactly one additional synthesis call after editing one short chapter.

6. **AUDIO-20261025-06 resolved: transient read errors use bounded retries.**
   - `forage/audiobook.py:72`, `:143` validate timeout/retry configuration and
     normalize connection, read-timeout and incomplete-response exceptions.
   - `tests/test_audiobook_recovery.py:206`, `:230` prove retries succeed or report
     an AudiobookError at exhaustion, without sleeping after the last attempt.
   - Provider acceptance followed by a lost response or a crash before local
     checkpointing can still duplicate billing on retry. No exactly-once billing
     or provider idempotency guarantee is claimed.

7. **Edition-selection operational gap addressed.**
   - `forage/cli.py:656`, `:776`, `forage/audiobook.py:347` expose `--workspace`,
     print the absolute selected input/output, and reject differing work/published
     copies unless `--input` selects one. This does not automatically discover the
     deployed edition; the caller selects its workspace.
   - `tests/test_audiobook_recovery.py:291`, `:306` verify selection without changing
     another edition and the explicit-input escape hatch for conflicting copies.

### Verification

Commands run with all test provider boundaries mocked:

```bash
.venv/bin/python -m pytest tests/test_audiobook_recovery.py tests/test_audiobook_reuse.py tests/test_production_runner.py tests/test_web_media.py tests/test_review_packaging.py tests/test_review_lifecycle.py tests/test_review_sync.py tests/test_review_recovery.py tests/test_full_run_review.py -q
.venv/bin/python -m pytest tests/test_production_runner.py::test_both_real_media_branches_resume_after_edit -q
```

The suite passed **313 tests in 108.72s**, with 37 existing Starlette TestClient
warnings. The strengthened integrated test passed again in 0.79s. Logs are
`/tmp/forage-audio-fix-tests.log` and
`/tmp/forage-audio-fix-chapter-integration.log`.

Free actual CLI previews:

```bash
.venv/bin/python -m forage.cli audiobook education --workspace work/_full_runs/2026-10-20-opus55 --dry-run --output-dir /tmp/forage-audio-fix-20261026/education
.venv/bin/python -m forage.cli audiobook secret_adversary --workspace work/_full_runs/2026-10-20-opus55 --dry-run --output-dir /tmp/forage-audio-fix-20261026/secret_adversary
```

Verified every preview sidecar against the selected input after whitespace
normalization, each chunk at most 9000 characters, every chapter recognized,
all chunks planned, zero generated audio and no audio output directory:

- Education: 28 chapters, 62 chunks, all 72,612 words preserved.
- Secret Adversary: 29 chapters, 38 chunks, all 40,927 words preserved.

Input hashes and results are recorded in
`/tmp/forage-audio-fix-20261026/verification.json`. Prior root editions and existing
narration files were not changed. No web release or live review data was changed.

### Completeness and structural assessment

- Acceptance: all six audit findings and the requested chapter alignment are
  addressed, with interruption/reuse/configuration/failure/integration evidence.
- Architecture: settings resolution belongs to `audio_settings`; narration
  recognition, provider calls, checkpoints and byte validation remain in the
  producer. Heading recognition reuses assembly's heading formatter. The runner
  consumes verified outputs and keeps its existing complete-publication contract.
- Abstraction: CLI/production configuration duplication is removed; request
  construction, checkpointing, synthesis and publication have focused helpers.
- Integrity: no context is excluded from actual request hashes, stale/partial
  outputs are not blessed, and plan headings never reconstruct or omit prose.
  Existing replacement rollback and preview isolation remain tested.
- Scope: earlier UI changes are untouched; README, architecture and status now
  describe these pipeline changes. This audit is appended without rewriting
  the earlier findings. There are no placeholders or deferred implementation items.

### Forward impact

Stable chapter IDs support inexpensive local revision without promising that all
edits affect only one chunk: repacking may change later chunks within that same
chapter. Manifest version 3 intentionally invalidates older conditioning
provenance once; subsequent unchanged version-3 results remain reusable regardless
of age. Text-based continuity still needs listening evaluation before making any
narration-quality claims. The user requested code fixes, not a paid generation or
release; those operations remain unperformed.

# Chapter Dramatic-Script Stage Audit

## 2026-10-26

### Verdict

The requested chapter adaptation stage and prompt are implemented and exposed
through `forage dramatize`. Functional and structural checks pass for converting
one existing abridged chapter into a separate radio-play script with speakers,
performance directions and source references. 247 offline tests pass, including
an installed-wheel check. No live generation, audio synthesis, deployment, commit
or push occurred. State is **exposed**, not release-verified; literary quality
and the correctness of model-inferred speakers remain unverified.

### Acceptance and evidence

1. **Independent chapter stage and dedicated prompt.**
   - `forage/dramatize.py:162`, `:247`; `forage/cli.py:654`;
     `prompts/dramatize_chapter.md:1`.
   - Reads exactly one `segments/<id>.md`, the corresponding plan entry and
     optional metadata cast. The provider receives no other chapters or original
     unabridged text. Existing prose and reading/publication artifacts are not
     rewritten. Free previews read without writing or calling providers.
   - `tests/test_dramatize.py:64`, `:72`, `:116`, `:294` exercise the actual request,
     CLI workspace selection, unchanged-source reuse and isolation from edits
     to other chapters.

2. **Structured dramatic output with separated instructions.**
   - `prompts/dramatize_chapter.md:14`, `:40`, `:61` specify faithful narrator-led
     adaptation, preserved retained content, supported performance directions,
     concealed/unknown identity handling and the exact output schema.
   - `forage/dramatize.py:82`, `:134`, `:288` validate/render declared speakers,
     scenes, single-speaker beats, separate delivery directions, attribution
     certainty, review notes and complete ordered paragraph references.
   - `tests/test_dramatize.py:240`, `:255`, `:278`, `:287` cover uncertainty,
     undeclared/mismatched speakers, invalid or missing references, duplicated
     IDs, reordered content and narrator/character turns within one paragraph.
   - Paragraph-reference coverage is a structural check, not proof that the model
     preserved every fact. The prompt constrains fidelity; semantic judgment is
     explicitly left for review rather than falsely certified by the validator.

3. **Reuse, human edits and failure recovery.**
   - `forage/dramatize.py:221`, `:247` bind scripts to source bytes, rendered prompt,
     cast, effective model/settings and implementation provenance. Valid manual
     script edits are preserved. If their inputs change, replacement requires
     the CLI's explicit `--force`; this is artifact protection, not an interactive
     agent approval requirement.
   - Complete provider termination and schema validation precede output writes.
     Input and script bytes are rechecked after generation, protecting against
     ordinary editor changes during a request. JSON is checkpointed before its
     derived readable export. A failed export recovers without a second call.
   - `tests/test_dramatize.py:90`, `:127`, `:147`, `:165`, `:186` prove input-based
     invalidation, manual edit preservation, truncated/refused/invalid/provider
     failures, concurrent-edit detection and export recovery. Successful tests
     use mocked LLM responses, not live providers.

4. **Workspace, completion and distribution boundaries.**
   - `forage/dramatize.py:162` uses confined paths and rejects missing/cut/empty or
     failed chapters before provider work. `:247` uses the shared book lock.
     Embedded chapter-note metadata is removed before constructing the request.
   - `forage/production_state.py:100` shares the existing durable atomic write
     implementation between JSON and the new text export; the prior JSON
     failure-preservation and lock tests still pass.
   - `forage/source_fingerprint.py:30` registers stage code and prompt resources.
     `tests/test_distribution.py` builds/installs a wheel outside the checkout,
     loads the packaged prompt and generates both artifacts with a fake provider.
   - Path traversal, output symlink escape, incomplete draft status and removal
     of internal reviewer notes are covered in `tests/test_dramatize.py:198`–`:231`.

### Verification

```bash
.venv/bin/python -m pytest tests/test_dramatize.py tests/test_production_state.py tests/test_distribution.py tests/test_production_runner.py tests/test_audiobook_recovery.py tests/test_audiobook_reuse.py -q
.venv/bin/python -m forage.cli dramatize secret_adversary 006 --workspace work/_full_runs/2026-10-20-opus55
```

**247 tests passed in 26.22s.** The real CLI preview selected the intended current
chapter (1,001 words), displayed the effective environment-selected
`anthropic:claude-opus-5-5` model and the script destinations, and issued no model
call or artifact write. The prompt default remains Sonnet; existing global or
stage-specific model routing is honored and the effective choice is fingerprinted.
Evidence: `/tmp/forage-dramatize-regressions.log` and
`/tmp/forage-dramatize-preview.log`. `git diff --check` passes.

### Completeness and structural assessment

- Requested stage, prompt, speaker annotations and performance directions: all
  implemented and exposed. The caller explicitly selects a single chapter.
- Architecture: adaptation/validation/rendering belong to `dramatize`; the CLI
  delegates; shared model routing, prompt loading, completion checks, source
  fingerprints, path confinement, lock and atomic writes are reused.
- Output ownership: authoritative JSON and derived text live under
  `radio_play/chapters/`; original abridgment, audiobook and web artifacts remain
  separate. Directions are stored outside spoken text. Speaker IDs are distinct
  from eventual voice-provider IDs.
- Documentation: README includes the command, schema meaning, cast configuration,
  reuse/manual-edit behavior and validation limits; architecture/status reflect
  standalone exposure. No new placeholders or deferred implementation items in
  the requested stage. Full radio-play synthesis and a new `forage run` publication
  type were not requested by this implementation step and are not claimed here.
- Existing uncommitted audiobook/UI work was preserved. No agent delegation,
  external messages or paid calls were used.

### Forward impact and limits

The structured script can feed a later casting/synthesis stage without putting
performance metadata into the reading edition. Book-wide supplied cast IDs can
be reused across chapters; unknown speaker IDs are intentionally chapter-local.
Automatic discovery/merging of a global cast is not claimed. Human editorial
review is still necessary before treating a generated script as production-ready.

Registering the stage changes `source_fingerprint.py`, which is part of the
existing common fingerprint set. Consequently a future full production plan may
report unrelated stage implementations as changed under its conservative rules;
that plan should be inspected before any full `run --execute`. The new standalone
command does not invoke those stages or regenerate other chapters. This existing
registry coupling is recorded rather than weakening provenance or adding a
cache-compatibility bypass in this change.

# First Two Secret Adversary Dramatic Scripts and Note-Reference Fix

## 2026-10-26

### Verdict and scope

The user requested running the new stage on the first two chapters, then
explicitly approved. “Hidden Adversary” was interpreted as the existing
*The Secret Adversary* and stated before execution. Inspection of the current
workspace plan established that segment 001 is the prologue: chapters I and II
are 002 (The Young Adventurers, Ltd.) and 003 (Mr. Whittington’s Offer).
Two live Opus 5.5 requests completed; both JSON scripts and readable TXT exports
are now saved and validate. No audio, full-book pipeline, publication, or web
operation was run.

### Observed defect and correction

The first response correctly attached an editorial note to paragraphs 17, 50
and 65. `forage/dramatize.py:74` incorrectly applied the consecutive-paragraph
rule for a spoken beat to an editorial note, although the prompt's review-note
contract only requires valid paragraph references. The validator therefore
rejected an otherwise valid completed response.

`_references` now distinguishes ordered unique editorial references from
consecutive spoken-beat references. Only review-note validation opts out of
consecutiveness. Range/type/uniqueness/order checks remain enforced for notes;
spoken beats still require consecutive references and complete ordered coverage.
`tests/test_dramatize.py` adds the observed nonadjacent-note case, confirms the
same references remain invalid for a spoken beat, and rejects duplicate,
reversed, boolean, out-of-range and empty note references. The dedicated suite
passes **58 tests in 0.74s** (`/tmp/forage-dramatize-reference-tests.log`).
The change is confined to this stage's schema validation; no prompt or model
request changed, and unrelated content-validation rules were not relaxed.

The first response was already stored in the exact-request replay cache.
Recovery reran the real stage with both live provider functions replaced by a
hard failure, guaranteeing it could not spend again. It saved validated JSON and
TXT from that cached response. The second chapter then generated normally.

### Execution and verification evidence

Paid commands:

```bash
FORAGE_REPLAY=1 .venv/bin/python -m forage.cli dramatize secret_adversary 002 --workspace work/_full_runs/2026-10-20-opus55 --execute
FORAGE_REPLAY=1 .venv/bin/python -m forage.cli dramatize secret_adversary 003 --workspace work/_full_runs/2026-10-20-opus55 --execute
```

Only two billable responses were needed; the local recovery is a replay.

| Chapter | Scenes | Spoken beats | Input paragraphs | Uncertain beats | Review notes |
| --- | ---: | ---: | ---: | ---: | ---: |
| I / 002 | 3 | 93 | 83 | 1 | 4 |
| II / 003 | 3 | 92 | 79 | 0 | 4 |

Output paths:
`work/_full_runs/2026-10-20-opus55/work/secret_adversary/radio_play/chapters/{002,003}.{json,txt}`.

`PYTHONPATH=. .venv/bin/python /tmp/verify-dramatize-first-two.py` verifies current
source/request identities, free reuse, all 162 input paragraphs referenced in
order, and unchanged SHA-256 hashes for all 32 captured draft/assembly files.
Results and output hashes are in
`/tmp/forage-dramatize-first-two-verification.json`. Runtime logs are
`/tmp/forage-dramatize-002-run.log` (initial validation failure) and
`/tmp/forage-dramatize-003-run.log`; first-chapter recovery result is in
`/tmp/forage-dramatize-002-result.json`.

Observed token usage: chapter I 6,410 input / 12,204 output; chapter II 5,961
input / 11,770 output. At the standard Opus 5.5 prices checked at
https://platform.claude.com/docs/en/about-claude/pricing ($4/million input and
$20/million output), the estimated total is **$0.528964**, excluding any
account-specific adjustments. Replay log entries are not counted as another
paid generation. This is a token-based estimate, not an invoice reconciliation.

### Content inspection and limits

Both readable scripts were inspected against the corresponding abridged chapters.
The opening Tommy/Tuppence exchange and their shared IDs are consistent. The
chapter-I ending retains the unknown male voice without prematurely assigning
an identity. Chapter II attributes dialogue to Tuppence, Whittington and the
clerk Brown, with Brown explicitly kept as a separate local identity. Source
speech tags become directions where appropriate; narrative action and both
chapter endings remain. Each script includes four editorial adaptation notes.

This demonstrates live generation for these two chapters and structural
validation, not independent editorial approval or a listening-quality test.
Attribution classified as inferred still warrants review. Chapter I's third-scene
setting says Tuppence is walking home, whereas the supplied passage only
establishes that she is walking through the park; that minor inferred destination
is unspoken metadata and should be reviewed before production. No generated
wording was silently edited during inspection. The existing conservative
implementation-fingerprint behavior is unchanged.

# Speech timestamps and structured dramatic cues Audit

## 2026-10-26

### Verdict

Passes functional, structural and forward-impact checks for the requested local
implementation. Existing narration now captures per-clip character timing, and
both the dramatic prompt/schema and the first two Secret Adversary scripts
contain structured scene directions and sound effects. This is exposed locally,
with offline provider verification; live audio generation and final mixing have
not been release-verified. No paid provider calls were made for this change.

### Findings

1. Timing is validated and bound to the exact output, including recovery paths.
   - Evidence: `forage/audio_timing.py:14`, `forage/audiobook.py:126`,
     `forage/audiobook.py:316`, `forage/audiobook.py:624`,
     `forage/audiobook.py:665`.
   - Timestamp JSON/base64, original-text matching, normalized-text separation,
     array lengths and finite ordered times are validated. Timing/audio/text are
     staged together; missing or corrupt timing prevents reuse. Replacement
     failure restores all prior files. Manifest v4 invalidates untimed older
     chunks only when a user actually runs generation; dry runs stay free.
2. Timing survives production and publication, not just direct CLI generation.
   - Evidence: `forage/production.py:503`, `forage/media.py:38`,
     `forage/publication.py:149`, `forage/review_package.py:119`.
   - The selected inventory must contain timing referenced by the media index;
     snapshots and review packages copy and hash-verify it. Clip time is not
     presented as combined-book time, and the final spoken timestamp is not
     used as a substitute for measured file duration.
3. Scene cues are structured, anchored and source-referenced.
   - Evidence: `forage/dramatize.py:85`, `forage/dramatize.py:142`,
     `forage/dramatize.py:163`, `forage/dramatize.py:404`,
     `prompts/dramatize_chapter.md`.
   - Every scene has a structured direction. Optional spot/ambience effects
     carry generation prompts, bounded duration/influence, gain/fades, loop and
     scene-local beat/unique-phrase anchors. Invalid and ambiguous references,
     backwards spans, duplicate cue IDs and invalid numbers are rejected.
     Explicit source events are distinguished from inferred production choices.
4. The two existing scripts were upgraded without new model calls or changes
   to speech/cast, and retain their original generation provenance.
   - Evidence: `forage/dramatize.py:297`, `forage/dramatize.py:332`;
     `work/_full_runs/2026-10-20-opus55/work/secret_adversary/radio_play/chapters/002.json`
     and `003.json`, with previous JSON under `radio_play/history/`.
   - Chapter I: 3 scenes, 93 beats, 6 directions, 5 effects. Chapter II: 3 scenes,
     92 beats, 9 directions, 8 effects. The unsupported "home" destination in
     chapter I's setting is removed. All spoken beats, cast, review notes and
     32 source/draft artifacts remain unchanged. The interrupting knock is
     anchored after "Was it—?"; Brown remains a separate local identity.
   - `revise_script` checks unchanged source and the expected artifact hash,
     archives the previous artifact and records current accepted inputs apart
     from original model provenance. Both scripts report `reused_edited` through
     the CLI. Changed inputs still protect editorial revisions from replacement.

### Validation

- `.venv/bin/pytest -q tests/test_audio_timing.py tests/test_dramatic_cues.py tests/test_dramatize.py tests/test_audiobook_reuse.py tests/test_audiobook_recovery.py tests/test_production_runner.py tests/test_publication.py tests/test_distribution.py tests/test_review_lifecycle.py`
  — 364 passed; one existing Starlette TestClient timeout deprecation warning.
  Log: `/tmp/forage-timing-cues-regressions.log`.
- `.venv/bin/python /tmp/add-secret-adversary-cues.py` — source hashes, unchanged
  speech/cast, full schema validation and free reuse with provider disabled.
  Evidence: `/tmp/forage-timing-cues-script-verification.json`.
- `.venv/bin/forage dramatize secret_adversary 002 --workspace work/_full_runs/2026-10-20-opus55`
  and the same command for `003` — both `reused_edited`, no writes or calls.
  Evidence: `/tmp/forage-timed-script-cli-preview.log`.
- `git diff --check` — clean.

### Completeness

- Truthful state: exposed locally; live provider behavior not release-verified.
- Acceptance criteria: requested timestamp capture, structured script directions
  and effects, updated prompt and both example scripts addressed.
- Completion matrix: provider contract/recovery/reuse/publication/packaging and
  script validation/editorial migration/installed distribution covered offline.
- No requested work deferred. Multi-voice synthesis, SFX generation/mixing and a
  combined-track edit/time map are separate capabilities, not claimed here.
- Placeholder audit: clean in the added execution paths; no silent timing
  fallback or fabricated seconds. Sound prompts are declarative script content.

### Structural Assessment

- Architecture: provider timing validation is separated from generation/storage;
  both CLI and production share the same audio implementation. Script cue
  validation/rendering stays with the existing dramatic-script owner.
- Abstraction and patterns: shared atomic file, lock, inventory and publication
  contracts extended. Revision provenance distinguishes generation from editing.
- Integrity: malformed data fails clearly; no changes to reading prose, dialogue,
  reviewer data or existing deployment. Existing unrelated changes preserved.
- Scope: includes the required portable asset consumers and documentation.

### Forward Impact

- Beat/phrase anchors can later resolve through measured dialogue alignment;
  looping asset duration stays distinct from playback span. A mixer must account
  for inserted pauses, actual decoded clip duration and any later audio edits.
- Existing unsynthesized scripts remain usable preparation artifacts. No provider
  quality or completed radio-play production is implied by the offline tests.

# Optional Anthropic Message Batches Audit

## 2026-10-31

### Verdict

Passes functional, structural and forward-impact review for the requested batch
option. Both Anthropic transports are covered, with streaming still default,
durable resume, explicit ambiguous-submission recovery, per-request failure
handling, cost reservations and CLI exposure. Exposed locally and tested offline;
no live batch submission or deployment was performed.

### Findings

1. Shared request semantics and explicit transport selection are preserved.
   - Evidence: `forage/llm.py:102`, `forage/llm.py:294`,
     `forage/llm.py:377`, `forage/cli.py:59`, `forage/cli.py:695`,
     `forage/cli.py:1744`, `forage/production.py:53`.
   - A global CLI flag/environment setting plus run/dramatize flags select batch.
     Explicit false overrides the environment, and context is reset between
     invocations. Preview semantics remain read-only. Production persists the
     option for review sync without adding it to semantic stage settings.
     Streaming and batch use the same prompt/cache/thinking payload builder;
     existing replay hits bypass the provider. OpenAI/image/audio transports
     remain independently configured.
2. Paid submission is guarded by durable local state and explicit recovery.
   - Evidence: `forage/anthropic_batch.py:82`, `forage/anthropic_batch.py:104`,
     `forage/anthropic_batch.py:134`, `forage/anthropic_batch.py:185`.
   - Atomic job/index records precede POST. SDK POST retries are disabled. A
     submission intent lacking a provider ID is ambiguous and is not resubmitted.
     Known jobs resume polling/download, and returned custom IDs must exactly
     match the saved request hashes, regardless of order. Complete raw results
     persist before application parsing. Missing/duplicate/unrelated results
     fail without triggering another generation. Explicit attach only accepts
     an ambiguous local job; result membership is still checked afterward.
3. Concurrent submissions and failed retries preserve the full-run cost guard.
   - Evidence: `forage/anthropic_batch.py:198`, `forage/anthropic_batch.py:224`,
     `forage/full_run.py:98`, `forage/full_run.py:149`.
   - Ready worker calls can share one submission; sequential callers send one
     request and wait, preserving dependencies. Exact duplicate payloads are
     deduplicated. Full-run token cost/reservation estimates are halved in batch
     mode. Resuming a reserved job adds no attempt. Explicit retry releases only
     failed requests and increments their retry epoch, requiring a fresh bounded
     journal attempt. Old uncertain billing reserves remain conservative.
4. Local interruption was identified during review and fixed before completion.
   - Evidence: `forage/anthropic_batch.py:40`, `forage/anthropic_batch.py:134`,
     `forage/full_run.py:145`, `forage/full_run.py:348`.
   - The original executor shutdown could wait hours on asynchronous workers
     after Ctrl-C. Parallel stages now signal local batch waiters before joining
     workers and cancel queued work. Accepted server batches remain recorded
     and resumable; existing in-flight HTTP requests remain bounded by their
     configured network timeout. The final regression interrupts actual worker
     polling and verifies both requests resume from the one existing batch.
5. Error handling, packaging and operations remain explicit.
   - Evidence: `forage/drafter.py:164`, `forage/coherence_fix.py:389`,
     `forage/publication.py:59`, `forage/cli.py:66`.
   - Batch errors bypass draft provider fallback and coherence retries. Private
     `.batches` state cannot enter publication inventories. Status is local and
     read-only; attach only retrieves provider metadata; retry only releases
     known failed local entries. None of those operations submits generation.

### Validation

- `.venv/bin/pytest -q tests/test_anthropic_batch.py tests/test_full_run.py tests/test_full_run_review.py tests/test_production_runner.py tests/test_production_state.py tests/test_draft_completion.py tests/test_dramatize.py tests/test_dramatic_cues.py tests/test_distribution.py tests/test_publication.py tests/test_review_lifecycle.py`
  — 392 passed; existing Starlette timeout deprecation warnings only.
  Log: `/tmp/forage-batch-regressions.log`.
- After the interrupt fix:
  `.venv/bin/pytest -q tests/test_anthropic_batch.py tests/test_full_run.py tests/test_full_run_review.py`
  — 78 passed, including the added interrupt regression. Log:
  `/tmp/forage-batch-interrupt-tests.log`. These runs cover 393 distinct tests.
- `.venv/bin/forage run --help`, `.venv/bin/forage dramatize --help`,
  `.venv/bin/python -m forage.full_run --help` — batch/no-batch options exposed.
- `.venv/bin/forage batch-status --state-dir /tmp/forage-batch-no-jobs-preview`
  — empty listing without creating the path or contacting a provider.
- `git diff --check` — clean.
- API contract checked against Anthropic's official batch processing guide and
  create endpoint; installed SDK 1.9.0 exposes create/retrieve/results and
  `with_options(max_retries=0)`. No live provider generation was used for proof.

### Completeness

- Truthful state: exposed locally; live-provider behavior not release-verified.
- Acceptance criteria: batch option implemented for shared and full-run clients,
  with CLI/environment control, discounted accounting, waiting/resume, explicit
  failed retry, and regression proof. No requested work deferred.
- Completion matrix: streaming default, batch routing, OpenAI isolation, replay,
  unordered/deduplicated results, interrupted submit/poll/download, terminal
  failures, explicit retries, budget boundaries, CLI and installed-wheel paths
  covered offline.
- Placeholder audit: clean; no simulated production provider path, fallback to
  full-price transport or automatic ambiguous POST replay.

### Structural Assessment

- Architecture: batch state/transport is shared; the existing orchestration owns
  dependencies, and the full-run journal continues to own spending limits.
- Abstraction: streaming/batch share payload construction; job persistence uses
  existing atomic JSON and digest helpers. Per-job lifecycle and worker grouping
  are separate from application response parsing and stage artifacts.
- Integrity: no source/script/reviewer edits or deployment side effects. Existing
  unrelated changes retained. Code-source fingerprints still change normally
  when the adapter implementation changes; no acceptance records were rewritten.
- Scope: runtime mode and related recovery/operational documentation only.

### Forward Impact

- Durable raw results can be re-parsed without another generation. Local request
  identity is independent of batching cohorts and provider result order.
- Sequential stage commands still wait per request; this option does not claim
  to parallelize their chapter loops. The full runner's worker count bounds
  simultaneously ready calls grouped together.
- Provider results must be retrieved within the documented retention window.
  Lost POST acknowledgments require account inspection/explicit attach; this is
  the deliberate boundary preventing accidental duplicate paid work.

# Prompt-cache lifetime and authorized book-run preparation Audit

## 2026-10-31

### Verdict

The explicit 5m/1h cache setting is implemented and verified offline. Existing
five-minute behavior remains default. Both requested books have been prepared
and their initial synopsis batch submissions accepted; production completion
and literary review remain pending.

### Findings

1. TTL and accounting agree. `forage/llm.py:377` owns cache lifetime validation
   and cache_control construction. `forage/full_run.py` applies the same policy
   to shared book prefixes, reserves the higher one-hour write rate when chosen,
   and `_usage_cost` uses the provider's TTL-specific write-token breakdown.
   Old responses without that breakdown use the actual request policy. Saved
   run/request TTL changes are rejected during resume to avoid a new submission
   against an existing spending reservation.
2. `.venv/bin/pytest -q tests/test_anthropic_batch.py tests/test_full_run.py`
   passed 50 tests, including default payload preservation, explicit one-hour
   requests, mixed-TTL usage accounting and pending-job resume protection.
   Log: `/tmp/forage-batch-cache-ttl-tests.log`. These checks made no paid calls.
3. The user's run instruction authorizes the Gatsby and Uncle Tom's Cabin
   executions. Before launch, scope, rough $100–$180 combined estimate and
   $50/$150 bounds were stated. Default five-minute caching was explicitly
   retained after discussing one-hour expiry costs. Full sources and pristine
   chapter backups were validated, with free provider input-token counts of
   103,928 and 375,035 respectively, inside the current model context window.
4. Each run has its own prepared workspace, immutable code copy and source hash
   inventory. Original inputs, existing target words and chapter omissions are
   preserved. `runner.json` records exact commands, process IDs and limits.
   `run.log` and durable job/call journals retain execution evidence. No public
   release or deployment was triggered.

### Completeness and Forward Impact

- TTL setting: exposed and tested; no default cache-cost increase.
- Requested full pipeline runs: started, still require completion and artifact
  verification. Do not describe accepted asynchronous submissions as completed
  books. Inspect both `run.json` files and verify immutable review revisions
  before recording success.
- Longer caching is an operational choice, not an assumed source of savings.
  Report observed cache-write/read usage when the runs finish.

# Bounded preservation-plan recovery Audit

## 2026-10-31

### Verdict

The planning stage now allows three total validation attempts instead of two.
Full-run and target-planner tests pass (39). This recovery is exposed and live
for the Uncle Tom run; full book completion remains pending.

### Findings and Structural Assessment

- The live four-chapter planning response contained two independent evidence
  errors: a missing source quotation, then a within-chapter quotation labeled
  as a cross-chapter dependency. Validation correctly rejected both. No evidence
  checks were weakened or source quotations rewritten.
- One additional bounded planning correction is allowed. Other JSON stages
  keep their previous two-attempt limit. A regression verifies replay of the
  first two saved responses, only one new correction, unchanged caller input
  and a distinct request identity with the latest error.
- Recovery uses a new pinned `implementation-recovery-001/` directory and keeps
  the initial implementation, source hashes, runner record and all provider
  responses. The $150/650-call bounds remain in force. Gatsby's live process
  still uses its original pinned implementation.

### Forward Impact and Completeness

The extra attempt handles successive independent validation failures without
an unbounded retry loop or a duplicate charge for completed requests. Literary
quality and both full pipeline outcomes still need verification after generation.

# Authorized Gatsby and Uncle Tom Batch Runs — Completion Audit

## 2026-10-31

### Verdict

Both requested full text pipeline executions completed and their immutable
review snapshots verified against every inventoried file. Live batch execution,
local interruption/resume and provider-result reuse are verified. The generated
editions await editorial review; this verdict does not certify them for release.

### Functional Evidence

- Gatsby: 85 settled responses in 22 ended batches, $28.950796 recorded cost,
  9 chapters, 26,652 prose words against 26,100 targeted, 72/72 protected passages
  present, and 9 valid alignments. Review revision:
  `e8513b9ac37929cd5420ab4cc30cb0fad3f75006dd7311ab50d87aa29db38e2d`.
- Uncle Tom: 346 settled responses in 64 ended batches, $92.824475 recorded cost,
  39 chapters, 82,112 prose words against 80,400 targeted, 287/287 protected
  passages present, and 39 valid alignments. Review revision:
  `1501f97c9d4647bfa419ed888d99a143acebfa6f47e8ca33a7377717475d0867`.
- Both runner processes exited. All 431 completions record batch transport;
  both journals have zero unsettled reserve. The $50/$150 and 180/650-call bounds
  were preserved. Total recorded cost: $121.775271 at published token prices.
- Across both runs, 3,685,251 cache-write tokens and 1,603,298 cache-read tokens
  produced $1.203641 of additional savings against uncached batch pricing for
  the same input usage. No one-hour cache premium was incurred. Concurrent cold
  planning requests still wrote duplicate prefixes; longer TTL alone cannot
  create a cache hit before the initial cache is available.
- All 61 original input hashes are unchanged. Completed reading exports use the
  verified snapshots and the existing attribution/scoped CC BY 4.0 exporter.
  Each workspace retains `verification.json`, `reading-edition.txt`, raw provider
  results, requests, pinned implementation manifests and operational history.

### Structural Assessment and Forward Impact

The pipeline kept validation strict while using bounded correction requests.
The only new recovery policy is a third planning attempt for successive evidence
errors; 39 focused full-run/target-planner tests passed. Five-minute/one-hour TTL
payloads, accounting and resume constraints passed the earlier 50-test suite.
Local worker increases reused existing remote jobs and stayed within the same
budget. Raw completions, initial code and pre-resume records remain available for
audit. Original book inputs, unrelated work and the deployed application were
not changed by these runs.

### Completeness and Editorial Limits

- The authorized full pipeline runs are complete as local review drafts. No
  public release, deployment, commit or push was performed.
- Gatsby retains 2 must-fix and 56 should-improve chapter-review suggestions;
  its whole-book critic returned `ship`. Uncle Tom retains 8 must-fix and 179
  should-improve suggestions; its whole-book critic returned `hold` for the
  omitted rocky-pass pursuit. The original plan explicitly skips chapter XVII
  (segment 018). That omission was preserved, and the hold remains visible.
- Actual prose exceeds each fixed target by approximately 2.1%; 2 Gatsby and
  9 Uncle Tom chapters exactly match their individual targets. No alternate
  tolerance was invented, and reported word counts/target deviations remain
  available for editorial decisions.
- The optional one-hour TTL has contract/test coverage, but these live runs
  deliberately exercised five-minute caching. Do not describe longer caching
  as an automatic saving or treat pipeline completion as editorial approval.

# Repair Regression and Completion Semantics Audit

## 2026-11-01

### Verdict

The previous runs completed their configured stages, but that does not establish
editorial readiness. Inspection now verifies that subsequent repair passes can
undo earlier confirmed fixes. The pipeline needs correction before interpreting
additional review/repair cycles as reliable progress toward a finished edition.

### Verified Findings

1. **Confirmed continuity repairs are not preserved across passes.** In the
   Gatsby run, `repairs/initial_review/005.json` confirms finding F2 and restores
   the sentence beginning "Perhaps their refusal took the heart". The second
   pass's `repairs/repair_review/005.json` deletes precisely that addition as an
   optional budget cut with no associated finding. The final text again lacks
   the premise, and `fidelity/final_review/005.json` flags it as must-fix.
   Uncle Tom 010 independently reproduces the same defect: the first repair
   restores Eliza's temporary bed and sleep; the second deletes that sentence
   as optional, leaving the subsequent waking unexplained. Final review inputs
   exactly match the final prose in both cases; these are not stale-report bugs.
2. **Prior adjudications are absent from later repair context.**
   `forage/full_run.py:508` supplies the preservation plan and source/current
   draft documents. `repair` adds only the current review's candidate findings.
   Earlier confirmed fixes and their reasons are not supplied as constraints.
   `apply_replacements` verifies edit anchors and protected literal passages,
   but does not guard these newly established continuity requirements.
3. **Execution completion is unconditional after a fixed number of passes.**
   `forage/full_run.py:773` performs two review/repair cycles, then a final review
   with no subsequent adjudication/repair stage. `finish` records must-fix counts,
   target misses and the whole-book verdict, but still emits status `complete`.
   Human-review status is retained separately. This permits a successful command
   exit alongside material defects and a whole-book `hold`.
4. **The whole-book hold requires separate adjudication.** The Uncle Tom synopsis
   check identifies the rocky-pass pursuit absent from the assembled text; the
   input cut plan explicitly omits chapter XVII / segment 018. The book critic
   receives the synopsis and abridgment, without the omission plan. Intentional
   omission alone does not prove the remaining narrative is coherent, but this
   hold should be assessed against that plan rather than blindly restoring every
   omitted synopsis event.

### Forward Impact and Remaining Work

Carry prior confirmed repair decisions into subsequent passes, validate that
their required narrative functions survive new cuts, and adjudicate recurring
or disputed findings using their history. Use a bounded final repair/review loop
on affected chapters, with explicit unresolved status when a budget or genuine
editorial judgment prevents resolution. Separate successful execution from
quality readiness in results and user-facing reporting. No implementation,
prose edits, paid calls or publication actions were made during this diagnosis.

# Repair History and Bounded Review Closure Audit

## 2026-11-01

### Verdict

The requested pipeline changes are exposed and verified offline. Functional,
structural and forward-impact checks pass for this implementation scope.
The two diagnosed destructive repair passes are now rejected by validation.
Outstanding editorial issues remain explicit instead of being erased by an
execution-complete status. Existing books were not regenerated or released.

### Findings and Evidence

1. **Confirmed fixes and disputed decisions now survive pass boundaries.**
   `forage/repair_memory.py:77` verifies historical evidence and patch replay;
   `forage/repair_memory.py:119` derives conservative guards from confirmed fixes;
   `forage/full_run.py:554` validates fresh semantic repair checks and reasons for
   reopening rejected findings. `forage/full_run.py:634` gives repair stages the
   verified memory and rejects unperformed or unjustified claimed fixes. Both
   exact saved destructive passes (Gatsby 005 and Uncle Tom 010) failed with
   `Repair undoes confirmed earlier repairs: initial_review:R5` in a read-only
   replay. The helper also replayed the histories of all 48 retained chapters.

2. **The final loop is bounded and selective.**
   `forage/fidelity_closure.py:50` repairs material blockers, prohibits unrelated
   optional cuts, re-reviews changed chapters and consumers of their revisions,
   and copies unaffected reviews into a consolidated pass. It records failures
   and stops on no progress or the configured limit. Tests at
   `tests/test_fidelity_closure.py:112` prove adjacent and reverse-dependency
   selection; `:132`, `:144`, `:155` and `:183` cover limits, disagreement,
   malformed results and exhausted budgets. Per-chapter failures retain the
   last valid prose; unfinished review stages do not produce a completed result.

3. **Readiness no longer follows automatically from execution completion.**
   `forage/fidelity_closure.py:119`, `forage/full_run.py:706` and
   `forage/full_run.py:850` expose quality blockers, execution status and exit 2.
   The immutable snapshot contract remains execution-complete, carrying the
   actual quality result without authorizing release. `production_origin`
   accepts an execution-complete edition needing human review, preserving the
   existing feedback workflow. Tests at `tests/test_fidelity_closure.py:195`
   exercise both blocked and ready results through real snapshot verification;
   the full-run feedback suite verifies upload, request, application and resume.

4. **Continuation preserves provenance across interrupted writes.**
   `forage/fidelity_closure.py:137`, `:154` and `:170` bind raw review/history,
   preservation and first-draft inputs to the verified edition before spending.
   Current prose must match the baseline or a draft that this continuation
   explicitly authorized for installation. Separate installed-draft hashes fix
   a double-interruption case where resetting progress could otherwise falsely
   report an external edit. The `continued_from` link recovers a crash after
   committing the new result but before final bookkeeping without another loop.
   Tests at `tests/test_fidelity_closure.py:228`, `:253`, `:266`, `:285` and `:309`
   prove mutation refusal and recovery. Both real book snapshots passed the new
   baseline preflight read-only.

5. **Planned omissions require evidence, and all consumers agree on the schema.**
   `forage/book_critic.py:98` supplies the real omission plan and source;
   `:118` validates omitted-source quotes and retained-context evidence;
   `:166` keeps uncertain or broken continuity on hold. Planned omissions are
   accepted only when assessed as coherent. `critic_request` is shared with
   cache audit; the standard production runner accepts the same status vocabulary
   and fingerprints omission/source context. Tests reject invented source,
   invented retained quotes, retained chapters claimed as omitted and plan-only
   excuses; integration tests exercise both ship and hold through production.

Commands and results:

```text
.venv/bin/pytest -q tests/test_fidelity_closure.py tests/test_repair_memory.py tests/test_book_critic.py tests/test_full_run.py tests/test_full_run_review.py tests/test_pipeline_review.py tests/test_production_runner.py tests/test_publication.py tests/test_review_packaging.py tests/test_anthropic_batch.py tests/test_target_revision.py tests/test_distribution.py
346 passed, 35 existing Starlette TestClient deprecation warnings

.venv/bin/pytest -q tests/test_repair_memory.py tests/test_fidelity_closure.py
51 passed after adding four malformed-patch recovery cases

.venv/bin/python -m forage.full_run --help
.venv/bin/python -m compileall -q forage
git diff --check
```

Logs: `/tmp/forage-fidelity-closure-tests.log` and
`/tmp/forage-fidelity-validation-tests.log`. No provider calls were made by
these tests. The installed-wheel test verifies both new modules, prompts and
stage fingerprints outside the checkout.

### Completeness

- Truthful state: **exposed**, verified offline; not live-generation or
  deployment/release verified.
- Acceptance: prior confirmed/rejected/uncertain decisions carried forward;
  regression checks; recurring-finding references and reopening reasons;
  bounded selective final repairs; explicit readiness; plan-aware omissions;
  safe completed-edition continuation all addressed.
- Completion matrix: new run and ordinary resume, explicit continuation,
  dependency refresh/reuse, no progress, invalid output, spend/round limits,
  repeated interruption, local edit rejection, snapshot/feedback integration,
  cache audit and installed distribution covered.
- Architectural intent: generation and hosted evidence share one verified
  repair history; existing provider journals, locks, snapshots and feedback
  ownership remain authoritative. No second provider cache or publication
  mechanism was introduced.
- Deferred implementation items: none. Actual paid regeneration and release
  are outside this code-update request.
- Placeholder audit: clean; failure paths retain explicit blockers or stop
  without certifying unfinished output.

### Structural Assessment

- Architecture: repair memory owns evidence/guard derivation; closure owns
  bounded orchestration and continuation; the book critic owns omission
  semantics. Full-run orchestration calls these components directly.
- Abstraction: historical patch replay and quote checking moved out of the
  packaging-only implementation into shared helpers. Generation/cache audit
  now share the same book-critic request builder and status vocabulary.
- Patterns and integrity: explicit history prefixes prevent consuming future
  pass files during replay. Validation failures use bounded correction; every
  confirmed finding needs an identified patch. Snapshot verification and local
  edit protection remain enforced before continuing.
- Scope: unrelated preexisting audio, batch, web and generated-artifact changes
  were preserved. Consumer edits follow the extended critic schema.

### Forward Impact

Conservative literal guards can reject a semantically safe rephrasing of an
earlier fix. This is an explicit human-review boundary, not automatic proof of
fidelity. Semantic checks and omission judgments still depend on the model and
subsequent editorial review. The final loop does not chase optional style edits
or blindly restore intentionally cut chapters, and a zero-blocker automated
result remains `ready_for_editorial_review`, never release approval.

# Live Gatsby and Uncle Tom Continuation Audit

## 2026-11-01

### Verdict

The explicitly approved batch continuations executed within the original
$50/$150 total run caps and the limit of two additional rounds. Durable request
reuse, validation, selective review, quality status and immutable snapshots
worked on live data. Gatsby resolved its material chapter findings. Uncle Tom
remains on hold and exposes a **high-priority repair-guard design defect**;
the pipeline must not be certified as producing ready prose from these results.
No public release or hosted deployment was performed.

### Findings

1. **Confirmed: full replacement guards overprotect unchanged context.**
   `forage/repair_memory.py:127` passes the entire `new` replacement span to
   `_witness`; `:138` requires that whole normalized string in every later draft.
   This can conflict with a later source-grounded repair that adds an intervening
   speech or restores context, even when the actual earlier repair is intact.
   Live evidence is in
   `work/_full_runs/2026-10-31-batch-uncle_toms_cabin/review-continuation-001/guard-conflicts.json`.
   In chapters 008, 019 and 012, the text added by the earlier repair already
   existed before continuation, but the whole-span guard was reported missing.
   Chapter 007 similarly already retained Andy's reply while a later fix had
   inserted Sam's source question between the old guard's endpoints.

2. **Confirmed: satisfying contradictory guards introduced material defects.**
   Uncle Tom's `repairs/closure_001/007.json` introduces the unattributed line
   "Lor, I hearn him swarin' at us." to satisfy initial R10 while preserving
   later R1. Chapter 008 adds a duplicate "_You_ laugh!" before the laughter,
   and chapter 019 duplicates Tom's concession before St. Clare's question.
   Final reports in `fidelity/closure_review_002/{007,008,019}.json` identify all
   three as must-fix. Their second-round adjudications explicitly verify the
   defects against source but decline deletion because it would violate the
   obsolete literal anchors. This is a guard-design failure, not simply a
   conservative refusal to accept stylistic rephrasing.

3. **The two conflicting restoration failures stayed visible.**
   `fidelity_closure.json` records validation failures for chapters 012 and 029
   in both rounds. Those proposals were withheld, preserving the prior prose.
   The final quality report records two missing literal requirements and four
   unresolved semantic checks; the latter include the three introduced dialogue
   defects and the parlor transition in 029. No third repair round was started.

4. **Plan-aware criticism distinguishes legitimate cuts from lost setup.**
   Uncle Tom's `book_critic.json` classifies synopsis sentences 13 and 14 as
   planned omissions that break continuity: segment 018 cuts the confrontation
   and Loker's injury, while the retained later Quaker nursing scene says
   "we left" him wounded without introducing that event. Sentence 44's omitted
   disguise detail from segment 043 is assessed coherent because the retained
   escape/travel summary supplies the necessary bridge. The overall verdict
   remains `hold`; the new plan input did not automatically excuse all omissions.

5. **Gatsby's material findings resolved; length remains explicit.**
   Final chapter review reports zero must-fix findings, zero repair regressions
   and zero unresolved repair checks. The whole-book critic marks all 34
   synopsis sentences present and returns `ship`. The 26,699-word edition is
   599 words above its unchanged 26,100 target, so it correctly reports
   `needs_review` with `quality_blockers: [word_targets]`. Twenty-four
   lower-priority suggestions remain for editorial review.

### Execution and Verification

| Book | New responses / batches | Added cost | Total run cost | Stop |
|---|---:|---:|---:|---|
| Gatsby | 15 / 7 | $5.183574 | $34.134370 | Resolved after round 1 |
| Uncle Tom's Cabin | 102 / 29 | $24.127564 | $116.952039 | Round 2 limit |

Additional spend was $29.311138; combined cumulative spend is $151.086409.
All 548 cumulative responses are settled and all 122 cumulative batches ended.
Both processes exited with code 2 for `needs_review`, while
`execution_status` is `complete`. No new planning or drafting requests occurred.
Only two Gatsby alignments and 21 Uncle Tom alignments needed regeneration.

Both new and previous immutable snapshots verify. All 61 original source/input
hashes and 232 pinned implementation files are unchanged; all final central and
partner review contexts match the installed edition. All 48 alignments are
current and all 72 Gatsby / 287 Uncle Tom protected passages remain. The two
originally diagnosed regressions (Gatsby 005 and Uncle Tom 010) are restored.
Licensed local reading exports were refreshed, with the previous versions saved
under each `review-continuation-001/before-reading-edition.txt`.

Commands:

```text
.venv/bin/python -m forage.full_run run --output work/_full_runs/2026-10-31-batch-gatsby --batch --cache-ttl 5m --continue-review --max-review-rounds 2 --workers 9 --max-usd 50 --max-calls 180
.venv/bin/python -m forage.full_run run --output work/_full_runs/2026-10-31-batch-uncle_toms_cabin --batch --cache-ttl 5m --continue-review --max-review-rounds 2 --workers 39 --max-usd 150 --max-calls 650
.venv/bin/python /tmp/monitor-20261101-review-continuations.py
.venv/bin/python /tmp/verify-20261101-review-continuations.py gatsby
.venv/bin/python /tmp/verify-20261101-review-continuations.py uncle_toms_cabin
```

The first two commands ran with absolute interpreter/output paths from each
workspace's `implementation-review-001/`; exact commands, timestamps, process
IDs and exit statuses are retained in `review-continuation-001/runner.json`.
Logs, implementation hashes, pre-run records and verification results are in
the same directory. No code was changed during these pinned runs.

### Completeness and Forward Impact

- Approved execution scope: complete; both bounded continuations, verification
  and local reading exports finished within the agreed caps.
- Editorial readiness: neither edition is released. Gatsby needs length/editorial
  review; Uncle Tom needs material correction and the Loker continuity decision.
- Pipeline assurance: live behavior is verified, with an unresolved high-priority
  defect in historical guard derivation. The earlier offline audit did not cover
  overlapping source-grounded repairs that supersede each other's context.
- Remediation: protect the actual restoration instead of the entire replacement
  context, and permit explicitly validated supersession when newer evidence
  corrects an earlier requirement. Add regression fixtures for these real
  conflicts, then remove the introduced dialogue defects and assess the remaining
  continuity repair. Keep the legitimate Gatsby/Eliza regression protection.

# Repair Guard Correction Audit

## 2026-11-01

### Verdict

**Pass for the requested guard correction: functional, structural and forward
impact checks are clean. State: exposed and verified offline.** The resumed
task finishes the user's instruction, "ok make the fix to the guards."
Changed-wording guards replace full-replacement anchors, and explicit evidenced
supersession resolves genuine historical conflicts without deleting their
review obligations. This is not a live-generation or release certification.
The saved editions retain their existing editorial findings and word counts.

### Findings

1. **Unchanged locator context no longer becomes a preservation requirement.**
   `forage/repair_memory.py:123` computes token changes; `:141` derives checks
   from unique additions/removals, with word boundaries and normalized
   typography. Common wording and punctuation-only changes remain semantic
   obligations. `tests/test_repair_guard_cases.py:36` covers actual source-backed
   dialogue insertions in Uncle Tom 007, 008, 012 and 019; `:51` proves accidental
   duplicates can be removed. `tests/test_repair_memory.py:63` covers deletion
   without freezing the new join, `:74` common/punctuation changes and `:86`
   partial-word false matches. The original Gatsby 005 and Eliza 010 destructive
   passes still fail their earlier repair guards (`tests/test_repair_guard_cases.py:76`).

2. **Genuine conflicts require a validated replacement and separate review.**
   `forage/repair_memory.py:175` exposes contradictory active checks; `:202`
   requires an active earlier ID, confirmed findings with historical references,
   exact current central source/revision evidence and an actual linked repair
   that changes guarded wording. Obsolete requirements retain their history and
   replacement IDs. `forage/full_run.py:554` enforces independent assessment;
   `forage/repair_memory.py:244` leaves absent, regressed or uncertain assessments
   blocking. Retired IDs cannot authorize restoration patches (`:295`).
   Tests at `tests/test_repair_guard_cases.py:121`, `:146`, `:186`, `:197` and
   `:218` cover conflict resolution, malformed input, invented evidence,
   unrelated/no-op patches, repeated retirement and critic disagreement.

3. **The behavior is integrated into actual repair, closure and publication.**
   `forage/full_run.py:639` derives/evolves guards before accepting replacements.
   `forage/repair_memory.py:253` admits a lower-priority finding in blocking mode
   only when it addresses an unresolved historical requirement.
   `forage/fidelity_closure.py:19` retains semantic blockers.
   `tests/test_repair_guard_cases.py:272` exercises the real closure orchestration
   with simulated provider responses, independently approves the chapter 029
   supersession, and builds the review package. No paid provider is used.
   `forage/repair_memory.py:80` preserves legacy public history shape and replays
   supersession evidence for both generation and packaging;
   `forage/pipeline_review.py:38` validates its public shape. The history and
   tampering test at `tests/test_repair_guard_cases.py:251` passes.

4. **Existing editions remain compatible and unchanged.**
   The read-only probe below validates both continuation baselines through
   `forage/fidelity_closure.py:154`, source provenance, all four current/previous
   immutable snapshots, 61 original input hashes and exact review-package
   equality. Before/after inventories match all 1,049 Gatsby and 3,482 Uncle Tom
   workspace files. In memory, reversing the real accidental dialogue additions
   in Uncle Tom 007/008/019 preserves all 5/5/7 confirmed repairs respectively.
   Gatsby has no missing literal guards. Uncle Tom's only remaining literal
   conflict is 029: `initial_review:R3` requires the parlor movement while
   `repair_review:R2` forbids it. That conflict stays visible; the new code does
   not rewrite historical decisions or automatically declare the prose ready.

### Verification

The broader suite completed in the interrupted session: **383 passed**, with
35 existing Starlette TestClient deprecation warnings. The final focused suite
was rerun on resume: **84 passed in 3.99s**. Counts overlap. No implementation
changes were needed during this resumed audit. Compilation, CLI help and diff
checks pass.

```text
.venv/bin/pytest -q tests/test_repair_memory.py tests/test_repair_guard_cases.py tests/test_fidelity_closure.py tests/test_full_run.py tests/test_full_run_review.py tests/test_pipeline_review.py tests/test_production_runner.py tests/test_publication.py tests/test_review_packaging.py tests/test_target_revision.py tests/test_distribution.py tests/test_anthropic_batch.py tests/test_book_critic.py
.venv/bin/python -m pytest -q tests/test_repair_guard_cases.py tests/test_repair_memory.py tests/test_fidelity_closure.py
.venv/bin/python /mnt/data/tmp/forage-guard-resume-20261101/verify_saved_editions.py
.venv/bin/python -m compileall -q forage
.venv/bin/python -m forage.full_run --help
git diff --check
```

Probe evidence is retained in
`/mnt/data/tmp/forage-guard-resume-20261101/verification.json` alongside its
repeatable script and CLI-help output. The probe writes only to that evidence
directory, never to either book workspace.

### Completeness

- Truthful state: **exposed**; offline integration and saved-edition compatibility
  verified. Paid generation and release were not part of the guard-fix request.
- Acceptance: actual changed wording protected; unchanged context editable;
  accidental duplicates removable; real historical conflicts supersedable with
  evidence; independent semantic review required; original Gatsby/Eliza
  regression protection retained. All addressed.
- Completion matrix: ordinary edits, duplicate removal, deletion, punctuation,
  common words, conflicting requirements, invalid proposals, critic rejection,
  bounded closure, historical replay, packaging, installed distribution and
  completed-edition continuation covered by the suites and real-data probes.
- Implementation/documentation: shared repair memory, full-run validation,
  closure selection, package validation, both fidelity prompts, README and
  ARCHITECTURE agree. No separate brief was introduced for this corrective
  request; its acceptance scope is the user instruction and preceding live audit.
- Architectural intent achieved; no deferred implementation items or placeholder
  branches in the correction. The books' outstanding editorial work is distinct
  from verifying this requested code correction.

### Structural Assessment

- Architecture/abstraction: guard derivation and evolution stay in shared
  `repair_memory`; the full runner handles generation, closure handles bounded
  rounds, and publication consumes the same verified history.
- Semantic families: new and legacy repairs share the same derivation. Existing
  history IDs/package content remain stable; only actual supersession records
  add public history fields. There are no book- or chapter-specific production
  branches.
- Patterns/integrity: invalid proposals enter bounded validation recovery or
  remain blockers; no silent success, bypass of protected passages, new provider
  cache or weakening of immutable snapshot checks was introduced.
- Scope: preexisting audio, batch, web and generated-artifact changes preserved.
  This resumed audit changed only the status/audit records and external probe
  evidence; no prose, paid journals, publication pointers or release changed.

### Forward Impact

Literal token checks cannot certify attribution or narrative function, and
common wording/punctuation deliberately require semantic assessment. The
independent critic and explicit blockers remain necessary. Paid generation must
still establish how reliably models use the revised prompts on the actual
remaining Uncle Tom findings; this audit does not claim those findings have
been repaired. The chapter 029 conflict and Loker continuity issue remain
editorial work, as do both books' target lengths. No additional code fix was
identified during this audit.

# Live Corrected-Guard Uncle Tom Continuation Audit

## 2026-11-01

### Verdict

**Approved execution completed and verified within budget.** The corrected
guards now have live-generation evidence: all targeted dialogue defects and the
parlor-transition conflict resolved after one round, with independent critic
acceptance. This establishes the correction's live behavior, not release
readiness. The book remains `needs_review` for the whole-book Loker continuity
gap and word targets; no hosted publication or deployment occurred.

### Findings

1. **Actual dialogue cleanup no longer conflicts with confirmed repairs.**
   `work/_full_runs/2026-10-31-batch-uncle_toms_cabin/work/uncle_toms_cabin/repairs/closure_003/007.json:1`
   removes the invented, unattributed opening line; `008.json:1` removes the
   premature duplicate rebuke; `019.json:1` removes Tom's duplicate concession.
   Each proposal explicitly distinguishes the checked repair from historical
   locator context. The corresponding `fidelity/closure_review_003/*.json:1`
   independently confirms preservation and records no must-fix findings.

2. **Evidenced supersession succeeds through live repair and review.**
   `repairs/closure_003/029.json:1` in the same book root restores St. Clare's
   return to the parlor and Ophelia's securing of the deed. Its `guard_updates`
   supersedes `repair_review:R2`, whose deletion requirement was justified only
   while the preceding movement was absent. The linked source/revision quotes
   and local patch validate; `fidelity/closure_review_003/029.json:1` explicitly
   assesses that requirement as `superseded`, with all other checks preserved.
   No fabricated or duplicate wording was needed to satisfy the guards.

3. **Bounded closure stops when chapter-level blockers are resolved.**
   `fidelity_closure.json:1` records `closure_003`, four changed chapters,
   17 refreshed reviews and 22 reused reviews. Chapter 028 receives the missing
   semantic assessments without a prose edit. Chapter 016's first response
   failed validation; one bounded corrected response passed. The loop ends
   `resolved` after one of the two allowed rounds. `full_run_result.json:1`
   records zero must-fix findings, zero literal regressions, zero unresolved
   semantic checks and 50 lower-priority suggestions. Reusable alignments and
   saved responses avoided new alignment charges for 007/008/019; only 029
   needed a new alignment response.

4. **The remaining whole-book and length blockers stay explicit.**
   `book_critic.json:1` retains the hold for synopsis items 13/14: segment 018's
   omitted confrontation/wounding leaves the later Quaker nursing scene without
   setup. Item 44's planned disguise omission is accepted as coherent.
   `full_run_result.json:1` records 82,415 words against 80,400 (2,015 over),
   five exact chapter targets and `quality_blockers: [book_critic, word_targets]`.
   `execution_status: complete` and CLI exit 2 correctly distinguish finished
   processing from editorial readiness. The whole-book critic runs after
   chapter closure (`forage/full_run.py:715`); its hold is not automatically
   routed back into chapter repairs. Another unchanged continuation alone
   would not address this remaining narrative gap.

### Execution and Verification

The user approved $10–20 estimated additional cost, a $25 additional cap and up
to two rounds in batch mode. Starting cost was $116.9520389; the enforced total
cap of $141.95 allowed at most $24.9979611 additional. The pinned worker ran
from 15:37:46 to 15:51:39 UTC and exited 2 as expected.

- Actual additional cost: **$7.868552**; cumulative Uncle Tom cost:
  **$124.820591**. Twenty-four new responses: four repairs, eighteen reviews
  including the correction, one book critique and one alignment, across nine
  ended batches. All 472 cumulative responses are settled; no unsettled reserve.
- New and both previous immutable snapshots verify; 49 original input hashes,
  116 pinned runtime/resource files, all 39 source/draft alignments, current
  central/partner review contexts and all 287 protected passages verify.
- Only chapters 007, 008, 019 and 029 changed prose. Original targets/omissions
  remain unchanged. The licensed plain-text export was refreshed from the new
  verified immutable snapshot, retaining the prior export in the operation backup.
- Review revision:
  `b05038072f3f6aee56252e669a64c6501e5a0a7e069126765bd45985208e7b29`.

Exact runtime command, executed from the workspace's `implementation-review-002/`:

```text
/mnt/data/forage/.venv/bin/python -u -m forage.full_run run --output /mnt/data/forage/work/_full_runs/2026-10-31-batch-uncle_toms_cabin --batch --cache-ttl 5m --continue-review --max-review-rounds 2 --workers 39 --max-usd 141.95 --max-calls 650
.venv/bin/python /mnt/data/tmp/forage-guard-continuation-20261101/verify_finished.py
git diff --check
```

Evidence: the workspace's `review-continuation-002/runner.json`, `run.log`,
`implementation.json`, `preflight.json`, `before-*`, `verification.json`,
`verification.log` and `reading-edition.txt`. Workspace-level `verification.json`
and `reading-edition.txt` now refer to this edition. Operations scripts remain
in `/mnt/data/tmp/forage-guard-continuation-20261101/`.

### Completeness, Structure and Forward Impact

The authorized bounded continuation, live guard verification, snapshot checks
and local reading export are complete. No implementation change, extra round,
Gatsby regeneration, hosted write, commit or push was needed. Existing history,
journals, spending reservations, snapshot verification and package generation
remain the authoritative paths. The next editorial work is the source-backed
Loker continuity bridge and length review; the zero chapter-blocker result does
not certify those concerns as resolved.

# Whole-Book Feedback Repair Integration Audit

## 2026-11-01

### Verdict

**Pass for the requested code correction: functional, structural and forward
impact checks are clean.** State is **exposed**, with offline integration and
saved-edition compatibility verified. This is not live-generation or release
verification. The saved Loker gap is still present; no paid call or book edit
was made. The earlier chapter-only stopping condition is replaced by a shared,
bounded repair loop that also consumes material whole-book findings.

### Findings

1. **Whole-book concerns now participate in repair selection.**
   `forage/fidelity_closure.py:50` assesses the complete frozen draft map before
   each round and after the last allowed round. `forage/book_critic.py:193`
   validates retained target chapters, exact paragraph quotes, local repair
   rationales and explicit blocked reasons. `forage/book_feedback.py:69` turns
   material findings into source-cited candidates; `:100` persists separate
   input reports. `tests/test_book_feedback.py:117` proves a book-only Loker-style
   hold reaches repair despite every initial chapter review being clear, then
   receives independent chapter and whole-book assessment and verified packaging.

2. **Source evidence and repair history remain authoritative.**
   `forage/full_run.py:520` carries omitted source documents through current
   contexts and whole-book repair history. `:653` uses the existing repair
   adjudication, replacement, preservation and history machinery; confirmation
   requires original source and current target evidence (`:700`). The synopsis
   alone cannot authorize restoration. `tests/test_book_feedback.py:180`, `:207`
   and `:265` cover unsupported confirmation, unproven clearance and exact
   multi-paragraph source evidence. Removing a confirmed bridge still fails
   the ordinary repair guard. No Loker-specific production branch exists.

3. **Bounds, incomplete assessments and explicit holds remain visible.**
   `forage/fidelity_closure.py:50` shares the existing round/cost limits between
   chapter and book candidates. Zero rounds still assesses but cannot edit.
   Missing/distorted claims and broken/uncertain omissions remain material;
   coherent omissions do not force restoration. Empty routing needs an explicit
   blocked reason, and `resolved` requires chapter clearance and book `ship`.
   `tests/test_book_feedback.py:159`, `:170`, `:190`, `:216`, `:242` and `:253`
   cover exhausted limits, no safe target, malformed routing, interrupted final
   critique, other material statuses and accepted omissions. Earlier blockers
   need current retained evidence and a resolution explanation to clear.

4. **Continuation preserves baseline evidence and replaces stale candidates.**
   Final inspection identified two related edge cases, now corrected:
   `forage/book_feedback.py:100` removes old injected candidates even when no new
   candidate exists, preserving independent findings and their original verdict;
   `forage/fidelity_closure.py:209` reserves assessment-only labels as well as
   repair rounds so a later continuation cannot overwrite its baseline inputs.
   `tests/test_book_feedback.py:297` proves continuation and crash recovery from
   both zero-round and one-round holds while preserving baseline reports and
   both snapshots. `:324` verifies independent findings survive candidate removal.
   `forage/full_run.py:576` reserves the adapter origin so chapter models cannot
   masquerade as injected findings (`tests/test_book_feedback.py:287`).

5. **Final report reuse is tied to the edition, with compatibility verified.**
   `forage/book_feedback.py:24` records each assessment and prior feedback;
   `:34` verifies draft/source/plan/synopsis/prompt fingerprints and report hash.
   `forage/full_run.py:762` reuses that matching report during packaging.
   `tests/test_book_feedback.py:232` and `:276` reject stale or altered reports.
   Provider journals remain the sole paid-response reuse mechanism. The new
   module is included in source fingerprints and installed-distribution coverage.

### Verification

Commands run from `/mnt/data/forage`:

```text
.venv/bin/python -m pytest -q tests/test_book_feedback.py tests/test_book_critic.py tests/test_fidelity_closure.py tests/test_repair_guard_cases.py tests/test_repair_memory.py tests/test_full_run.py tests/test_full_run_review.py tests/test_pipeline_review.py tests/test_production_runner.py tests/test_publication.py tests/test_review_packaging.py tests/test_target_revision.py tests/test_distribution.py tests/test_anthropic_batch.py
.venv/bin/python -m pytest -q tests/test_book_feedback.py tests/test_book_critic.py tests/test_fidelity_closure.py tests/test_repair_guard_cases.py tests/test_repair_memory.py tests/test_full_run.py
.venv/bin/python /mnt/data/tmp/forage-whole-book-feedback-20261101/verify_saved_books.py
.venv/bin/python -m compileall -q forage/book_critic.py forage/book_feedback.py forage/fidelity_closure.py forage/full_run.py
.venv/bin/python -m forage.full_run --help
git diff --check
```

The broader suite passed **396 tests** with 35 existing Starlette TestClient
deprecation warnings. After the final validation and continuation corrections,
the focused suite passed **145 tests**. Logs are
`/mnt/data/tmp/forage-book-feedback-regressions.log` and
`/mnt/data/tmp/forage-book-feedback-final-focused.log`.

The saved-book probe verifies both editions' continuation preflight and all five
current/prior immutable snapshots. Before/after inventories confirm all **5,050**
workspace files unchanged (1,049 Gatsby; 4,001 Uncle Tom). It copies actual saved
Uncle Tom findings 13/14 and supplies explicit offline routing targets from their
retained quotations. In a temporary book copy, both candidates select **038**
with omitted **018.source** in context, starting from zero chapter blockers.
This verifies adapter behavior with real saved evidence; it does not claim live
critic target selection or successful repair of the actual edition. Evidence
and repeatable probe are in
`/mnt/data/tmp/forage-whole-book-feedback-20261101/`.

### Completeness

- Truthful state: **exposed**; offline implementation and integration verified.
- Acceptance scope comes from the user's correction request and preceding
  whole-book omission diagnosis. The older M1 BRIEF.md is unrelated to this
  correction and is not presented as its acceptance contract.
- All requested code behavior is addressed: route book blockers with omitted
  source evidence, independently adjudicate, preserve confirmed repairs,
  reassess the book, respect existing limits, and carry holds across runs.
- Completion matrix covers new runs, completed-edition continuation, zero/finite
  limits, unrouteable concerns, malformed evidence, source/prose invalidation,
  interrupted review and packaging, historical replay and installed resources.
- README, ARCHITECTURE, STATUS, prompts and implementation agree. No deferred
  implementation item, placeholder, swallowed error or book-specific branch was
  found. Live prose generation is a separate spending action, not an offline
  acceptance claim.

### Structural Assessment

- Architecture: critic owns assessment validation; `book_feedback` owns edition
  binding and candidate routing; closure owns scheduling; existing repair memory
  and publication own acceptance and immutable history. Candidate construction
  and report persistence are separate helpers. The longer existing orchestration
  functions retain these explicit boundaries; validation remains locally scoped.
- Abstraction and semantic families: all material book statuses enter the same
  candidate/repair path. There is no duplicate repair engine or provider cache.
  Standalone book critique retains its existing non-routing interface.
- Patterns and integrity: atomic JSON, confined paths, exact source citations,
  bounded response validation, source fingerprints and snapshot verification are
  retained. Fresh routing cannot overwrite its input report. No inclusion-plan
  change or unsupported prose edit is automatically authorized.
- Scope: preexisting audio, batch, web and generated-artifact changes were
  preserved. This correction changes only the relevant pipeline, prompts,
  regression tests and documentation; neither saved edition was mutated.

### Forward Impact

Actual literary correctness remains model judgment. The independent repair and
critics must demonstrate a chronologically coherent bridge on a future paid
continuation; if no safe local bridge exists, the explicit book hold remains.
Whole-book assessment now occurs within the loop, so the existing total spending
cap also bounds those additional requests. No further code correction was
identified. The saved Loker continuity gap and existing length misses are still
editorial work; this audit does not certify those as repaired or release ready.

# Live Whole-Book Uncle Tom Continuation Audit

## 2026-11-01

### Verdict

**Approved execution completed and verified within budget.** The whole-book
routing correction now has live-generation evidence. Both Loker continuity
findings entered the ordinary repair path, received a source-backed bridge,
passed independent chapter review, and cleared in a fresh whole-book critique.
One of two allowed rounds was sufficient. This verifies the repair and pipeline
behavior; it does not certify release readiness. The remaining quality blocker
is word targets, and no hosted publication or deployment occurred.

### Findings

Paths below are relative to
`work/_full_runs/2026-10-31-batch-uncle_toms_cabin/work/uncle_toms_cabin/`.

1. **The live critic selects the missing Loker setup despite clear chapters.**
   `book_reviews/closure_book_004.json:1` retains the hold for synopsis 13/14,
   cites omitted segment 018 and selects chapter 038 through exact current
   quotations. `fidelity/closure_input_004/038.json:1` carries candidates B13/B14
   into the same repair queue as chapter findings, with source context retained
   in `038.inputs.json:1`. The run began with zero chapter must-fix findings.

2. **Independent adjudication produces one source-backed local bridge.**
   `repairs/closure_004/038.json:1` confirms B13 and B14 using current retained
   and omitted original evidence. Its single replacement adds 66 words at the
   chapter opening: the pursuit and rocky stand, George wounding Loker, the
   Quaker's push, Marks leaving him, and the fugitives carrying him to care.
   It uses “a Quaker” because Phineas was introduced in the omitted chapter.
   Original chapter inclusion, targets and protected passages are unchanged.

3. **Chapter and whole-book review independently accept the actual repair.**
   `fidelity/closure_review_004/038.json:1` confirms `closure_004:R1` as preserved
   and source-faithful, with no material findings. All six refreshed reviews
   (009, 012, 014, 037, 038, 039) have zero must-fix findings. The other 33 reviews
   were reused. `book_reviews/closure_book_005.json:1` then marks both synopsis
   findings `present` with exact retained evidence and explicit resolution
   explanations. The book verdict is `ship`; planned disguise omission 44
   remains coherent. `fidelity_closure.json:1` stops `resolved` after one round.

4. **Remaining editorial concerns and spending stay explicit.**
   `full_run_result.json:1` records 82,481 words against 80,400, five exact chapter
   targets, zero must-fix findings, zero repair regressions, zero uncertain
   repairs and 51 lower-priority suggestions. `quality_blockers` contains only
   `word_targets`. Execution is complete; CLI exit 2 reports `needs_review`.
   The 66-word bridge increases the existing overall overage to 2,081 words.
   No optional length-cutting pass or second repair round was run.

### Execution and Verification

The user approved the $5–10 additional estimate, a $15 additional cap, batch
mode and up to two repair rounds. Starting cost was $124.8205909. The enforced
$139.82 cumulative limit allowed at most $14.9994091 additional. The worker ran
from 19:07:52 to 19:20:20 UTC using the pinned `implementation-review-003/`.

- Actual added cost: **$3.884522**; cumulative cost: **$128.705113**. Ten new
  responses: two book critiques, one repair, six chapter reviews and one
  alignment, across six ended batches. All 482 cumulative responses settled;
  no unsettled reserve or provider error remains.
- New and all three earlier immutable Uncle Tom snapshots verify. All 49
  original input hashes, 117 pinned runtime/resource files, 39 alignments and
  current review contexts, and 287 protected passages verify.
- Only chapter 038 changed prose. Gatsby's full before/after file inventory
  verifies unchanged. Final report fingerprint matches the current edition.
- The CC BY 4.0 plain-text reading export was refreshed from the verified new
  snapshot, with the prior export preserved in the operation backup.
- New review revision:
  `5d9541033e946e3a211aa846936a36f41d784bea16fd7abe39d00b54ded456da`.

Exact paid command, executed from the pinned runtime:

```text
/mnt/data/forage/.venv/bin/python -u -m forage.full_run run --output /mnt/data/forage/work/_full_runs/2026-10-31-batch-uncle_toms_cabin --batch --cache-ttl 5m --continue-review --max-review-rounds 2 --workers 39 --max-usd 139.82 --max-calls 650
```

Operations scripts and read-only/final-export verification:

```text
.venv/bin/python /mnt/data/tmp/forage-book-continuation-20261101/run_continuation.py
.venv/bin/python /mnt/data/tmp/forage-book-continuation-20261101/monitor.py
.venv/bin/python /mnt/data/tmp/forage-book-continuation-20261101/verify_finished.py
git diff --check
```

The launch script refuses to create the operation a second time; do not rerun it
to inspect results. Evidence is in `review-continuation-003/`: `runner.json`,
`preflight.json`, `implementation.json`, `run.log`, `before-*`, `gatsby-before.json`,
`verification.json`, `verification.log` and `reading-edition.txt`. Workspace-level
verification/export files now refer to the new edition.

### Completeness, Structure and Forward Impact

The authorized bounded continuation, live feedback-loop verification, immutable
snapshot checks and local export are complete. No code change, extra round,
Gatsby regeneration, hosted write, deployment, commit or push was performed.
Existing source provenance, provider journals, spending reservations, repair
history and snapshot packaging remained the authoritative paths. Both Loker
findings are resolved in the saved prose; length review and lower-priority
editorial suggestions remain separate outstanding work.

# Uncle Tom and Gatsby Hosted Review Publication Audit

## 2026-11-01

### Verdict

**The requested review publication is complete and verified live.** Both latest
saved editions are available for feedback at https://forage-review.fly.dev.
This promotes the review channel only; it is not a public-release approval.
No generation, paid API call or website deployment occurred.

### Execution and Evidence

The user explicitly requested putting Uncle Tom and Gatsby on the review
website for feedback. `forage/review_transport.py:96` verified and uploaded each
immutable snapshot, then promoted the review pointer through the existing
authenticated API. `forage/hosted_publication.py:41` packaged only inventoried
snapshot outputs. The configured pipeline administrator credentials were loaded
from the ignored local environment; no credential was printed or placed in the
archives. The authenticated session was signed out after verification.

| Book | Hosted review revision | Verified chapters | Pipeline review items |
|---|---|---:|---:|
| Uncle Tom's Cabin | `5d9541033e946e3a211aa846936a36f41d784bea16fd7abe39d00b54ded456da` | 39 | 146 |
| The Great Gatsby | `81bdeef51e623230ac8f4e33917dce216f5bcbb1194fda6168a4eeac9c72ba44` | 9 | 45 |

Every hosted chapter reports the intended revision and its rendered draft
paragraphs exactly match the corresponding verified local alignment. Uncle Tom
038 includes the restored George/Loker wound and rescue bridge. Both complete
reading downloads match the local licensed exports byte for byte. All packaged
pipeline items appear in the hosted feedback views, and both feedback feeds and
book pages return successfully. Before/after publication records confirm release
pointers unchanged. `/healthz` reports healthy with six books, and `/api/books`
lists both editions with the expected chapter and review-item counts.

Command run from `/mnt/data/forage`:

```text
.venv/bin/python -u /mnt/data/tmp/forage-hosted-books-20261101/publish_books.py
git diff --check
```

The operation completed at 19:47:19 UTC. Evidence is retained in
`/mnt/data/tmp/forage-hosted-books-20261101/`: `publication.json`, `publish.log`,
the two verified archives, each book's before/after publication record,
publication confirmation, chapter index and feedback export. The script contains
the exact expected revision IDs and no secrets.

### Completeness, Structure and Forward Impact

Both requested books are published and their feedback surfaces are verified.
The existing upload/promotion path preserved independent review/release channels
and stored feedback; no direct volume replacement or application rebuild was
needed. Local prose, targets, immutable snapshots and model journals were not
changed. Their known word-target misses and lower-priority editorial suggestions
remain for review. No further publishing action is required for this request.


# Lightweight typography preservation Audit

## 2026-11-08

### Verdict

Pass for the requested local implementation: functional behavior, placement,
and forward impact were reviewed. The instruction remains secondary and is
33 words per applicable prompt. All substantive analysis is provider-free;
no new automatic repair gate or source-restoration policy was introduced.

### Findings and evidence

1. Source inventory and conservative checks are owned by
   `forage/text_structure.py:84` and `forage/text_structure.py:153`.
   Coordinates and source/draft hashes accompany explicit present/review/
   unassessed outcomes. Both-sided unique wording is required for missing-mark
   advisories. Tests cover legitimate cuts, ambiguous anchors, equivalent marks,
   verse elision, note links, concealment versus interrupted speech, and unusual
   symbol/layout blocks. Full names followed by a long interruption dash are
   deliberately excluded from the concealed-initial heuristic.
2. Inventories are saved before provider calls in `forage/full_run.py:487`,
   `forage/target_revision.py:265`, and `forage/drafter.py:468`, including merged
   drafts. The inventories are not inserted into prompts. Stage fingerprints
   include their owning code; validation refreshes when its implementation
   changes (`forage/production.py:597`).
3. Results are exposed via `forage/cli.py:1684`, the existing validation artifact,
   and one grouped `review`-priority item per chapter in
   `forage/pipeline_review.py:120`. They are never inserted into fidelity repair
   findings or used to change readiness. Request count and existing completion
   behavior remain covered by the full-run/production tests.
4. EPUB input previously discarded empty `<hr>` elements and explicit `<br>`
   boundaries. Preservation belongs at ingestion (`forage/epub_reader.py:117`),
   before draft generation. Display hints are derived without changing canonical
   prose or paragraph indexes (`forage/reading.py:156`,
   `forage/webapp/store.py:818`, `forage/proofread.py:437`). Literal blocks remain
   escaped text; no raw HTML from books is executed.
5. Offline probes of four completed editions produced 11 advisory candidates,
   not confirmed defects. All four current publication snapshots still verify.
   Evidence: `/mnt/data/tmp/forage-typography-20261108/offline-probe.json`.

Commands:
- `.venv/bin/pytest -q tests/test_text_structure.py tests/test_reading.py tests/test_source_highlights.py tests/test_draft_completion.py tests/test_target_revision.py tests/test_full_run.py tests/test_full_run_review.py tests/test_pipeline_review.py tests/test_production_runner.py` — **278 passed**; only existing Starlette TestClient deprecation warnings.
- `node --check forage/webapp/static/app.js`
- `node --check forage/webapp/static/reader.js`
- `git diff --check`

### Completeness

- Truthful state: exposed and verified locally; no hosted deployment requested
  or performed. Existing editions were not rerun or republished.
- Acceptance criteria: all addressed within the agreed lightweight scope:
  common mark/layout functions, source locations, advisory validation,
  normalized presentation, and unusual-visual review flags.
- Prompt budget: one 33-word secondary paragraph per text-writing/editing
  prompt; no inventory payload, new planning contract, or new critic axis.
- Advanced visual reconstruction and definitive authorial-intent attribution
  remain outside the agreed automatic handling; these are review cases.
- No paid calls, production artifact mutations, or commits were made.

### Structural Assessment

- Architecture and fix placement: source extraction, source analysis, validation,
  and rendering each own their relevant behavior; no downstream text rewriting.
- Semantic families: shared paragraph-style classification for reading/review/
  static proofread; advisory reports share the same source-analysis module.
- Integrity: heuristics are explicitly conservative and advisory, with
  unassessed outcomes rather than unsupported preservation claims. No exact
  wording is restored automatically. Raw source symbols and prose stay intact.
- Scope: preexisting dirty changes were preserved. This addition is confined
  to typography handling, its integration, prompts, tests, and documentation.

### Forward Impact

No new provider round trips, repair selection rules, or production gates.
Reports preserve enough provenance for a future stronger classifier without
committing the pipeline to a particular ornament or claiming complete visual
fidelity. Rare images/black pages and sophisticated typesetting still require
editorial treatment.

# Material finding selection and whole-paragraph red-line Audit

## 2026-11-08

### Verdict

Functional, structural and forward-impact checks pass for the local changes.
Reader-impact classification now prevents a lower priority label from bypassing
material repair selection, including when resuming older reports. Entirely
omitted source paragraphs appear openly with sentence deletion marks. State is
**exposed locally**, not release-verified; no real model generation or hosted
rollout was performed.

### Findings

1. Materiality/priority mismatch repaired at the shared policy and critic contract.
   - Evidence: `forage/finding_policy.py:11`, `forage/full_run.py:590`,
     `forage/full_run.py:620`, `forage/fidelity_closure.py:71`,
     `prompts/fidelity_review.md:94`.
   - Confusion, changed meaning and uncertain materiality are blocking candidates;
     every edit still requires independent confirmation. Optional literary losses
     remain nonblocking. Legacy findings require explicit current-evidence
     reassessment, preserve old reports, and cannot silently disappear.
   - Readiness reports unclassified findings; budget/interruption paths remain
     resumable and cannot declare success. Existing round limits still apply.
2. Gatsby chapter 2 source is intact; the shortening pass removed the train detail.
   - Evidence: `work/_full_runs/2026-10-31-batch-gatsby/work/gatsby/chapters/002.md:122`,
     `two_pass/002/initial.md:55`, `two_pass/002/revision.md:53` within that book.
   - Source paragraph 28 describes Myrtle in another train car; paragraph 29
     describes New York arrival and taxi choice. The latter maps correctly to
     abridged paragraph 27. The former became an unmapped cut, formerly visible
     only in the bottom disclosure. Current rendering places its two deleted
     sentences immediately before source paragraph 29.
   - Read-only proof, snapshot verification and baseline-history comparison:
     `/mnt/data/tmp/forage-clarity-20261108/diagnosis.json`.
3. Shared rendering owns complete-paragraph deletions without altering provenance.
   - Evidence: `forage/proofread.py:430`, `forage/webapp/static/app.js:708`,
     `tests/test_source_highlights.py:214`, `tests/source_redline_ui.cjs:6`.
   - Cuts are inserted after sentence matching beside the next retained source
     passage or final one. Each appears once, including split/moved mappings.
     Labels and raw text stay intact; HTML is escaped. API `unused` retains its
     meaning, while the UI avoids duplicating those paragraphs at chapter end.
4. Historical package compatibility preserved without relaxing history identity.
   - Evidence: `forage/pipeline_review.py:98`, `forage/fidelity_closure.py:200`,
     `tests/test_finding_policy.py:127`.
   - New packages record typography advisory version 1. Historical verification
     reconstructs the original format before comparing full package identity;
     tampered history still fails. The actual Gatsby published baseline verifies.

### Completeness

- Priority-selection bug: implemented, exercised through the repair provider
  boundary, final checks, readiness, round limits and legacy continuation.
- Chapter 2 diagnosis: source, first draft, shortening revision, repairs, final
  text and hosted alignment traced; no source corruption found.
- Dropped-paragraph red-line: website API/UI and standalone proofread share the
  implementation; browser checks prove visible red deletion styling, sentence
  coverage, search, direct source links and mobile visibility.
- Verification command:
  `NODE_PATH=/mnt/data/playwright-cache/node/node_modules FORAGE_TEST_CHROME=/mnt/data/playwright-cache/browsers/chromium-1187/chrome-linux/chrome .venv/bin/pytest -q tests/test_full_run.py tests/test_fidelity_closure.py tests/test_finding_policy.py tests/test_repair_memory.py tests/test_repair_guard_cases.py tests/test_book_feedback.py tests/test_full_run_review.py tests/test_pipeline_review.py tests/test_source_highlights.py tests/test_text_structure.py tests/test_reading.py tests/test_production_runner.py tests/test_account_ui.py`
- Result: **351 passed**; 35 existing TestClient timeout deprecation warnings.
- `git diff --check`, `node --check forage/webapp/static/app.js`,
  `node --check tests/source_redline_ui.cjs`, and targeted Python compilation pass.
- Screenshot: `/mnt/data/tmp/forage-clarity-20261108/redline.png`.
- Existing books and immutable snapshots are unchanged. No paid calls, commits,
  pushes or deployments. Fresh model semantics and hosted rollout remain unverified.

### Structural Assessment

- Fix placement: review materiality belongs to the critic contract and shared
  selection policy; visibility of cuts belongs to the shared comparison renderer.
- Abstraction: review validation, repair selection, guard supersession and
  completion use the same blocker predicate. Both display surfaces share one
  deletion-rendering implementation and existing deletion CSS.
- Integrity: no keyword-based severity guessing, automatic restoration, relaxed
  evidence requirements, or silent legacy downgrade. Earlier reports and raw
  alignment data are preserved. All new source markup is escaped.
- Scope: unrelated preexisting changes were preserved. Typography instructions
  remain a small secondary check; no added typography requirement or repair pass.

### Forward Impact

New fully classified reviews require no additional assessment calls. Continuing
legacy lower-priority reports requires one current review per affected chapter,
within existing journal/call/cost caps. This must be included in the next paid
run estimate. Tests verify routing and evidence contracts, not the quality of
an unperformed real model classification. Human review remains necessary.

# Review-display deployment Audit

## 2026-11-08

### Verdict

Release-verified on Fly **v31**. Inline whole-paragraph deletions and typography
presentation pass functional, structural and forward-impact checks. The user
explicitly requested the website update. No model generation was performed.

### Findings

1. The deployed image was built from the immutable v30 image with eight explicit
   display files overlaid: `forage/proofread.py`, `forage/text_structure.py`,
   `forage/reading.py`, `forage/webapp/store.py`, and review/reader JS/CSS.
   The production dependencies, app/auth code and baked artifact payload remain
   from the previous release. Unrelated dirty pipeline/audio code was excluded.
   - Evidence: `/mnt/data/tmp/forage-redline-release-20261108/source-hashes.json`
     and `context/Dockerfile` in the same directory.
   - Immutable deployed image:
     `registry.fly.io/forage-review@sha256:10f2573efec57325eb4aafc1e17f36617fbdd21d9813fb364446bbe3843c4e68`.
2. The exact image checked 105 chapter alignments and 2,143 cut paragraphs across
   the requested four editions using only installed production dependencies.
   Local-image and live Chromium checks proved Gatsby source paragraph 28 is
   visible once, has two red deletion sentences, precedes source paragraph 29,
   is searchable and directly linkable, and remains visible on mobile.
   The live reading view still shows clean prose.
   - Commands: `container-check.py` under the release image and
     `NODE_PATH=/mnt/data/playwright-cache/node/node_modules FORAGE_TEST_CHROME=/mnt/data/playwright-cache/browsers/chromium-1187/chrome-linux/chrome node /mnt/data/tmp/forage-redline-release-20261108/browser.cjs https://forage-review.fly.dev live`.
   - Evidence: `preview-browser.json`, `live-browser.json`, and screenshots in
     `/mnt/data/tmp/forage-redline-release-20261108/`.
3. Persistent review data and published prose survived deployment unchanged.
   - SQLite backup: `/data/backups/redline-20261108/review.db`.
   - Remote verification: eight deployed file hashes match, database integrity
     is `ok`, 1,012 artifact hashes match, all existing 657 comments, five review
     decisions, three users and two terms receipts remain intact.
   - Public API verification: six books, 154 chapters, all source/draft text and
     published revision pointers unchanged.
   - Evidence: `verify-remote.log`, `public-after-summary.json`, `status-after.json`
     in the release evidence directory. Single machine remains healthy.

### Completeness

Website update is complete and live. The separate paid repair request is prepared,
not executed: the user clarified normal continuation for Education, Uncle Tom and
Gatsby plus a one-off Secret Adversary run. Verified isolated inputs and the
executor are ready; its two offline tests cover repair, preservation of accepted
reviewer text, response-history packaging, replay without extra calls and rejection
of a missing accepted passage. The $110–$180 estimate/$200 cap is awaiting explicit
budget approval under CLAUDE.md. Website deployment required no additional approval.

### Structural Assessment

Presentation remains owned by the shared comparison renderer; API provenance and
immutable content are unchanged. Deployment is a bounded overlay on the existing
image rather than an accidental publication of unrelated workspace changes.
The one-off repair preserves the original Secret Adversary edition and imports its
reviewer history; it does not bypass the normal continuation guard on that edition.

### Forward Impact

No data migration or model SDK was added to the website image. The previous image
remains available for rollback, and both browser surfaces use the same source
structure module. Original book workspaces remain untouched during preparation.


## Dialogue lint source-relative correction — 2026-11-08

The reported Gatsby chapter 2 paragraph 40 warning was reproduced against the
live API. Surviving “interposed Tom” and “she urged” tags were outside the old
verb list, while a removed occurrence of “said” inside Myrtle's speech was
incorrectly counted as source narration. The warning was attached to unchanged
text and treated as a blocker.

Functional verification: quote-boundary parsing now recognizes any narration or
action beat outside speech, skips uncertain boundaries, and flags only a changed
paragraph within a run of three quote-only turns when its aligned source contains
narration. Unchanged source dialogue and quoted attribution words do not trigger
it. Genuine lost narration remains a major advisory, with one-based display
numbers and the changed paragraph as its anchor. Regression tests include the
exact reported passage, action beats, curly/straight quotes and contractions.
`tests/test_dialogue_lint.py tests/test_source_highlights.py tests/test_review_lifecycle.py
tests/test_artifact_safety.py`: 117 passed, one skipped in 6.52 seconds.

Structural/forward-impact assessment: this remains a conservative website
heuristic, not a model verdict or an instruction to rewrite source dialogue.
The checker is shared by chapter diagnostics and their counts. It changes no
book artifacts, immutable snapshots, human comments or editorial decisions.
Multi-paragraph/ambiguous quotations are deliberately skipped rather than guessed.

Deployment: Fly v32 overlays only `forage/webapp/store.py` on immutable v31.
The exact image verified 105 chapter alignments, the reported false positive,
a genuine lost-action-beat control and all 2,143 existing inline cut paragraphs.
Local/live Chromium desktop/mobile/source-link/search checks pass. Public API
hashes for all six books/154 chapters and publication pointers are unchanged.
Remote verification confirms the deployed source hash, 1,012 unchanged stored
artifacts, database integrity and preservation of all 657 comments, five revision
decisions, three users and two terms receipts. Backup is
`/data/backups/dialogue-lint-20261108/review.db`; evidence is in
`/mnt/data/tmp/forage-dialogue-release-20261108/`. Functional, structural and
forward-impact audit passes for this correction. The approved four-book paid
repair run remains separate and in progress under the shared $200 cap.


## Reader-facing suggestion routing — 2026-11-08

The approved run's fresh Gatsby assessment exposed a remaining defect: the
missing premise for “I told you I couldn't play” was labeled `should_improve` /
`literary_loss`, with an imagined offstage warning offered as counterevidence.
Impact classification alone still allowed a source-supported dialogue/setup gap
to bypass adjudication.

The shared policy now routes `should_improve` findings on setup, referents,
dialogue, factual qualification, viewpoint and interpretive structure to
independent adjudication regardless of their impact label. Original reported
priority is retained. Voice-only improvements and coherent literary tradeoffs
stay optional unless a material impact or repair guard independently applies.
The repair prompt explains this distinction and rejects an imagined offstage
premise as sufficient rebuttal to an explicit missing source premise.

Focused policy, closure, full-run, repair-memory and guard tests: 88 passed in
8.2 seconds (`/mnt/data/tmp/forage-clarity-20261108/reader-routing-tests.log`).
The returned Gatsby chapter 5 repair confirms the source-backed missing warning
and restores it with a compact attribution. Chapter 9 adjudication also rejects
an optional restoration, demonstrating that routing does not mandate every edit.
These are intermediate patch results; follow-up reviews and final snapshots are
still pending and are not certified by this audit entry.

Structural/forward-impact assessment: all consumers use `finding_policy`; no
keyword-based severity inference or separate completion loophole was introduced.
The assessment prompt was unchanged, allowing saved paid responses to be reused.
The repair prompt changed for subsequent requests. Two already submitted Gatsby
repair responses under the prior prompt are being settled for billing only;
they are not applied. All calls share the approved $200/800-call journal, and
repair rounds remain limited to two per book. Independent reserved initial
assessments were advanced from saved batch jobs without changing their payloads.
Functional and structural checks pass for the routing correction; final four-book
quality and publication verification remain in progress.


## Authorized run completion follow-up prepared — 2026-11-08

The batch provider remained in progress during an extended wait. The existing
approved executor continues running, and a detached free completion process now
waits for all four successful results. It verifies snapshot inventories, unchanged
original workspaces, chapter coverage, the accepted Secret Adversary passage and
budget accounting before backing up the review database and publishing the four
review editions. Publication checks cover exact hosted chapter text, reading
exports, review items, preservation of existing feedback and unchanged release
pointers. It issues no model calls and does not turn outstanding quality findings
into editorial approval.

Four offline tests passed for completion ordering, idempotent completed follow-up,
waiting for an active run, refusal of a partial/failed run, and refusal when cost
plus unsettled reservations exceeds the cap. Runtime status is recorded in
`work/_repair_runs/2026-11-08-material-findings/completion_followup.json` and
verification results in `verified_results.json`. Provider progress, completion and
publication remain pending at this entry; no final book outcome is claimed.


## Secret Adversary one-off history recovery — 2026-11-09 UTC

The running job exposed a one-off preparation defect: chapter 2's accepted
hospital-anecdote restoration changed the frozen edition after the last automated
repair. The strict history check correctly rejected that unrecorded transition
before generating a chapter assessment. The initial offline fixture had protected
an accepted passage but lacked a real prior repair chain; regression coverage now
includes that combination.

The one-off launcher now reconstructs only the existing reviewer transition from
its saved receipt. It verifies both full-chapter hashes, uniquely replays the
recorded before/after passage, checks that the complete resulting chapter equals
the verified snapshot, and preserves all previous repair guards. A discoverable
phase-zero checkpoint records the provenance and empty critic adjudications;
it neither invents a finding nor changes prose. Its files and receipt digest are
included in the final snapshot. The ordinary history validator is unchanged.

Five offline tests pass, covering the original one-off behavior plus real repair
lineage followed by a reviewer edit, guard preservation, idempotent replay,
rejection of unrecorded changes, and final snapshot packaging. Actual preflight
confirms all 28 completed initial assessment request hashes still match cached
responses; only previously blocked chapter 2 has no response yet. The actual
accepted text and all three earlier chapter-2 repair guards survive.

The approved executor resumed under the same shared $200 cap, reusing outstanding
provider batches. Gatsby, Education and Uncle Tom still use the unmodified
standard continuation path; no shared pipeline code or prompt changed during
this recovery. The free verification/publication follow-up was restarted against
the new runner process. Book results and publication remain pending. Evidence:
`/mnt/data/tmp/forage-clarity-20261108/reviewer-checkpoint-tests.log`,
`work/_repair_runs/2026-11-08-material-findings/editions/secret_adversary/work/secret_adversary/oneoff_history_bridge.json`,
and the run journal. Functional, structural and forward-impact checks pass for
the bookkeeping recovery; this does not certify the eventual literary outcomes.


## Approved four-book repair run and review publication completed — 2026-11-09

All four requested runs completed their two authorized repair rounds. The shared
journal contains 505 settled requests costing $140.18248, no outstanding charge
reservations, and no execution errors. Final snapshots retain all protected
passages and earlier repair requirements; uncertain repair checks and unclassified
findings are zero. No round recorded an invalid-repair failure. The original
workspaces remain unchanged, and Secret Adversary's accepted reviewer edit and
response history are preserved. Sixty-four of the 105 retained chapters changed.

This certifies bounded execution, not complete literary resolution: Gatsby has
3 remaining must-fix flags, Education 9, Uncle Tom 6, and Secret Adversary 10.
Education's whole-book critic remains on hold; the other three return ship.
Every book remains above its fixed word target and correctly reports needs_review.
No further model work was launched beyond the approved rounds.

The initial publication verifier failed after Education was promoted because it
expected obsolete automated notes in the current edition's feedback projection.
`decorate_comments` deliberately shows each edition's own immutable pipeline
items; the older notes and their decisions remained stored. Comparison against
`/data/backups/repair-publication-20261108/review.db` confirmed all 657 preexisting
comments and all five review decisions were intact. The verifier now checks that
human feedback remains visible with unchanged content/history, while a separate
remote database comparison verifies every historical record. Pre-publication
evidence is preserved across retries. Four focused verifier cases plus the
existing historical-pipeline-decision integration test passed (5 total).

Publication then completed for all four books. All 105 hosted chapter texts,
chapter inventories, publication revisions and reading-download bytes match the
verified local snapshots. All 311 current pipeline review items are available;
all 13 human comments on these books remain visible. Release pointers are
unchanged. Final database integrity is ok; all original comment, review, user and
terms records remain, with 968 total comments after the new automated notes.
Live Chromium checks confirm Gatsby's train-car deletion display, source order,
search, direct links, mobile view, clean reading view, and absence of the earlier
paragraph-40 false dialogue warning. No website code deployment was needed.

Functional, structural and forward-impact audit passes for the requested repair
execution and review publication, with the outstanding editorial findings above
explicitly retained. Evidence: `verified_results.json` and
`completion_followup.json` under `work/_repair_runs/2026-11-08-material-findings/`;
`publication/publication.json`, `publication-db-final.log`,
`publication-feedback-tests.log`, and `publication/live-browser.json` under
`/mnt/data/tmp/forage-clarity-20261108/`. No paid requests are still running.

# Shared repair evidence, grouping and disposition audit

## 2026-11-09

### Verdict

The code update passes functional, structural and forward-impact review for its
offline scope. It changes shared fresh-run and continuation stages, with no
book-specific branches or prose edits. The new contracts are exposed and tested;
their behavior with live models is not yet release-verified by a paid rerun.
The existing published books retain their quality holds and review revisions.

### Findings and evidence

No outstanding code defects were found in the scoped audit.

1. Downstream evidence is a separate validated input from edit location:
   `forage/book_critic.py:54`, `forage/book_feedback.py:99`. Unknown, missing or
   ambiguous retained citations cannot silently authorize repairs. Repairer
   objections enter the next book assessment through verified history at
   `forage/book_feedback.py:36`. The chronology regression at
   `tests/test_review_reconciliation.py:21` uses the real closure/provider
   boundary: round one leaves the early chapter unchanged; round two repairs
   the later dependent passage from omitted-source evidence.
2. Duplicate grouping is explicitly proposed, validates existing IDs and the
   affected passage, preserves all original claims/evidence, and leaves unrelated
   concerns separate: `forage/book_critic.py:71`, `forage/book_feedback.py:132`,
   `tests/test_book_feedback.py:370`. Grouped candidates retain earlier decision
   links for guard reconsideration. Clearing a book finding alone restores any
   independent chapter claim not subsequently resolved by a chapter review.
3. Every prior finding and disputed adjudication receives a current evidenced
   disposition. Renaming an exact recurring claim cannot bypass its earlier
   decision. Prior critic dispositions also accompany the next review:
   `forage/repair_memory.py:299`, `forage/full_run.py:644`,
   `tests/test_review_reconciliation.py:142`. Fresh full runs and continuations
   both invoke these contracts; historical snapshot formats remain readable.
4. No-edit rounds undergo independent reassessment rather than ending before
   rejections or routing objections can be reconciled. Identical attempts stop
   with visible blockers; new targets/context remain subject to existing round,
   call and spending caps: `forage/fidelity_closure.py:104`. Invalid repairs,
   source/protection guards, uncertain findings, whole-book holds and exact word
   target reporting are not relaxed.

### Completeness

- Truthful state: exposed and verified offline; live model outcomes unmeasured.
- All requested implementation criteria addressed: downstream evidence and
  target reconsideration, duplicate grouping, durable evidence-backed
  dispositions, shared stages and bounded stopping behavior.
- No manual corrections, one-off book logic, new paid calls or website edits.
- Existing snapshot compatibility was checked read-only using `verify_revision`
  and `fidelity_closure._baseline_history` on the final editions in
  `work/_repair_runs/2026-11-08-material-findings/editions`: Education 28 chapters,
  Gatsby 9, Uncle Tom 39 and Secret Adversary 29; all 105 passed.
- Placeholder/control-flow inspection found no silent success paths for missing
  context, unresolved material findings or failed validation.

### Structural assessment and forward impact

The critic owns evidence and duplicate-link contracts; routing owns document and
candidate assembly; repair memory owns historical decisions; closure owns bounded
iteration. The fix is at those existing boundaries, not in launchers or book
artifacts. Source fingerprints include repair-memory changes in the book-critic
group. No additional model stage or independent cache was introduced.

Only material chapter findings are added to the whole-book request for grouping;
optional literary observations do not enlarge that input. More explicit review
accounting and reassessment of no-edit rounds may increase per-round usage, but
cannot bypass existing budget limits. Human adjudication remains possible for
uncertain claims; neither duplicate grouping nor a prior rejection certifies
that the prose is correct.

### Verification

Command: `.venv/bin/python -m pytest -q --tb=short tests/test_review_reconciliation.py tests/test_book_critic.py tests/test_book_feedback.py tests/test_fidelity_closure.py tests/test_full_run.py tests/test_repair_memory.py tests/test_repair_guard_cases.py tests/test_finding_policy.py tests/test_pipeline_review.py tests/test_full_run_review.py tests/test_production_runner.py tests/test_publication.py tests/test_publication_cache.py tests/test_production_state.py`.
Result: **430 passed**, 35 existing TestClient deprecation warnings, 93.12 seconds.
Output: `/mnt/data/tmp/forage-pipeline-20261109/verified-tests.log`.
`git diff --check` is clean. Task-start source copies under the same temporary
directory isolated this audit from the workspace's substantial preexisting diff.

# Critic findings incorporation: independent code review

## 2026-11-10

### Verdict

Reviewed the current working-tree implementation of whole-book finding routing,
chapter adjudication, prior-finding reconciliation, repair history, and bounded
closure. The architecture is exposed and the focused regression suite passes,
but three reproduced correctness gaps prevent a clean functional/structural
audit. This review does not certify literary outcomes or live model behavior.
No production code, prompts, book artifacts, or published editions were changed.

### Findings

1. **[P2] Duplicate validation can merge findings from different paragraphs.**
   - Evidence: `forage/book_critic.py:85`, `forage/book_feedback.py:166`.
   - `validate_duplicates` checks the revision document and overlapping quotation
     strings, but ignores the chapter finding's paragraph number. A short excerpt
     can occur in two paragraphs even when the whole-book target's longer quote
     uniquely identifies just one. The whole-book assessment accepts the duplicate
     link, and routing removes the independent finding from the candidate list
     and places it under the other paragraph's candidate in `related_findings`.
     The claims/evidence remain stored, but unrelated repair sites now receive
     one adjudication instead of independent decisions.
   - Reproduction: a validated chapter finding cites paragraph 2's `The door
     opened.`; the book target uniquely identifies paragraph 1, `She lost the
     key. The door opened.`. The resulting candidate IDs are `['B1']` instead
     of separate `F2` and `B1`. Both distinct paragraph citations survive inside
     the grouped candidate, demonstrating the incorrect location match.
   - Owner/remedy: whole-book duplicate validation must resolve the target quote
     against the frozen draft and compare the actual paragraph location with
     the chapter finding's citation. Keep the explicit semantic duplicate judgment
     and preservation of all claims after that location check succeeds.

2. **[P2] Confirmed findings can be recorded as repaired without changing text.**
   - Evidence: `forage/repair_memory.py:339`, `forage/repair_memory.py:347`,
     `forage/full_run.py:759`, `forage/repair_memory.py:154`.
   - `validate_patch_findings` counts a finding as covered whenever a patch names
     its ID. It does not require the old and new strings to differ, and the
     normal replacement validator also accepts an exact no-op. A confirmed
     finding can therefore produce `repair_ready` and a saved repair requirement
     whose `checks` and `changes` are both empty. Independent review still runs,
     so this alone does not prove false readiness, but it records a nonexistent
     fix and consumes a bounded repair round instead of using the existing
     invalid-response correction path.
   - Reproduction: the normal `repair(..., blocking_only=True)` path accepts
     `old == new == 'She lost the key. The door opened.'`, records one replacement,
     and constructs `closure_001:R1` with no changed wording or checks.
   - Owner/remedy: the patch/finding contract should reject identity replacements
     and require every confirmed finding to be covered by an actual edit. Preserve
     support for meaningful punctuation changes; empty lexical guards alone are
     not evidence that a patch was a no-op.

3. **[P2] Accepted chapter finding IDs can abort whole-book routing.**
   - Evidence: `forage/full_run.py:587`, `forage/book_feedback.py:123`,
     `forage/book_feedback.py:153`, `forage/fidelity_closure.py:99`.
   - Chapter review validates ID uniqueness but reserves no namespace. A normal
     chapter finding with ID `B1` passes validation, including when a follow-up
     critic keeps a prior injected finding's ID while using an ordinary origin.
     The book router independently generates `B1` for synopsis sentence 1 and
     raises an uncaught collision error. This occurs after the book response
     passes validation, outside its bounded correction loop; replaying the same
     accepted responses repeats the failure.
   - Reproduction: validate and save a chapter finding named `B1`, then run
     `close_review(..., max_rounds=0)` with a valid material book finding for
     sentence 1. The run fails with `Whole-book finding ID collides with a
     chapter finding`, even though no repairs were requested.
   - Owner/remedy: define disjoint identities at the review/routing boundary,
     with explicit handling for already recorded IDs. Either reserve and enforce
     the router namespace during chapter validation or allocate routed IDs
     without collisions; do not rely on the prompt's example `F1` as enforcement.

### Verification

The existing `.venv` references the system Python, which is now 3.14 while its
packages were installed for 3.12. Created an isolated environment at
`/mnt/data/tmp/forage-critic-review-20261110/venv` and installed `.[web,dev]` there.
The test launcher disables dotenv loading and all socket connections. Every
provider response in the additional probes is mocked; no paid calls were made.

Focused suite command:

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-critic-review-20261110/run_offline.py -q --tb=short tests/test_review_reconciliation.py tests/test_book_critic.py tests/test_book_feedback.py tests/test_fidelity_closure.py tests/test_full_run.py tests/test_repair_memory.py tests/test_repair_guard_cases.py tests/test_finding_policy.py tests/test_pipeline_review.py tests/test_full_run_review.py
```

Result: **234 passed**, 35 TestClient deprecation warnings, 46.34 seconds.
Log: `/mnt/data/tmp/forage-critic-review-20261110/regressions.log`.

Additional probe command:

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-critic-review-20261110/run_offline.py -q -s --tb=short /mnt/data/tmp/forage-critic-review-20261110/test_critic_review_probes.py
```

Result: **3 failed**, each reproducing the intended correctness gap above.
Probe source and `probes.log` are retained in that temporary directory. Two
pytest cache-permission warnings are unrelated to the reproduced failures.

### Completeness

- Truthful state: exposed; reviewed and tested offline, not release-verified.
- Criteria were taken from the user's review request and the current architecture
  and status notes; this is not a new implementation milestone.
- Located downstream evidence, context requests, target reconsideration, prior
  finding/history checks, fresh-run wiring, continuations, interruption recovery,
  source/prose guards, bounded stopping, and review packaging were inspected.
- Existing tests cover those paths. Duplicate location isolation, actual edit
  coverage, and cross-producer ID compatibility have the gaps above.
- The prior 430-test result is historical; this review independently ran the
  234 tests most directly relevant to critic incorporation.
- No fixes or paid editorial evaluations were part of this review.

### Structural assessment and forward impact

The existing ownership split is appropriate: the critic validates evidence,
routing constructs candidates, repair memory validates patch lineage, and closure
controls iteration. Fresh runs and completed-edition continuations share closure.
The defects are at producer/consumer contracts, and should be fixed there rather
than in launchers, publication, or book-specific repair code. Incorrect grouping
and recorded no-op fixes weaken future adjudication context; ID collisions make
otherwise valid saved work unrecoverable by ordinary replay. The remediation
mapping is included with each finding. Historical snapshots should remain
readable when these generation-time contracts are strengthened.

# Critic incorporation defect fixes: implementation audit

## 2026-11-10

### Verdict

All three findings in the preceding review are resolved. Functional, structural
and forward-impact checks pass for the requested code changes. The fixes are
exposed and verified offline; this does not certify new model output or constitute
a deployed release. Changes are confined to three production modules, regression
coverage, and project documentation.

### Findings and resolution evidence

1. **Duplicate location isolation resolved.** `forage/book_critic.py:83` resolves
   the target quotation against the frozen draft and compares its unique paragraph
   number with the chapter citation before accepting overlapping wording. Both
   `run_book_critic` and `book_feedback.route` use the same validator.
   `tests/test_book_feedback.py:426` covers both entry points, rejecting repeated
   wording from another paragraph while accepting the same paragraph. Invalid
   model responses exhaust bounded correction without publishing a report.
2. **Unchanged repairs rejected.** `forage/repair_memory.py:347` rejects identity
   replacements before they count toward a confirmed finding's repair. Tests
   cover another valid edit in the same response, punctuation and deletion edits,
   and historical identity-patch reconstruction. At
   `tests/test_review_reconciliation.py:23`, both repair modes retry an invalid
   response, accept a subsequent real correction, and write no repair artifacts
   when correction also fails. Historical replay and requirement derivation are
   unchanged, preserving existing package identities.
3. **Finding ID collisions resolved.** `forage/book_feedback.py:153` allocates
   candidate IDs against the independent chapter IDs, adding the first unused
   numeric suffix only when needed. `tests/test_book_feedback.py:462` starts with
   accepted chapter IDs `B1` and `B1_2`; the router chooses `B1_3`. The test checks
   deterministic rerouting, restoration of grouped claims under original IDs,
   actual repair, historical decision/guard IDs, and independent reassessment.
   It covers both grouped and separate chapter findings. Existing noncolliding
   candidates retain their prior IDs; saved records require no migration.

### Verification

- Direct component suite: **88 passed** in 0.66 seconds.
- Final scoped integration suite: **446 passed** in 67.75 seconds, with 35
  existing TestClient deprecation warnings; this includes 16 new regression cases.
- Read-only compatibility: all four saved editions and 105 chapters passed
  `verify_revision`, current output inventories, `FullRunOrigin`, and
  `fidelity_closure._baseline_history`. No snapshots or source prose were edited.
- `git diff --check`: clean.

Final test command:

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-critic-review-20261110/run_offline.py -q --tb=short tests/test_review_reconciliation.py tests/test_book_critic.py tests/test_book_feedback.py tests/test_fidelity_closure.py tests/test_full_run.py tests/test_repair_memory.py tests/test_repair_guard_cases.py tests/test_finding_policy.py tests/test_pipeline_review.py tests/test_full_run_review.py tests/test_production_runner.py tests/test_publication.py tests/test_publication_cache.py tests/test_production_state.py
```

Baseline command:

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-critic-fixes-20261110/verify_baselines.py
```

Evidence: `targeted-tests.log`, `verified-tests.log`, `baselines.log`, and
`change.patch` under `/mnt/data/tmp/forage-critic-fixes-20261110/`. The launcher
disables dotenv and socket connections; no paid API calls were made. An earlier
expanded run passed 445 cases but failed the spawned-process lock test because
the temporary launcher lacked a `__main__` guard and re-entered pytest in the
worker. Its processes were stopped, the launcher corrected, and all 446 tests
rerun successfully. `launcher-failure.log` retains that evidence; no production
process-lock code or test expectations were changed to address it.

### Completeness

- Truthful state: exposed and verified offline, not release-verified.
- Acceptance criteria: all three reported bugs fixed at their owning boundaries,
  with negative cases, valid controls, bounded correction, and history compatibility.
- Both book assessment and routing validate location; both initial/editorial and
  blocking-only repairs reject no-ops; collision handling works through repair
  and reassessment, including duplicate grouping.
- No deferred findings, placeholder branches, silent acceptance, paid generation,
  publication, or deployment in this change.

### Structural assessment and forward impact

Evidence-location validation remains with the critic; candidate identity belongs
to routing; patch coverage belongs to repair memory. No launcher workaround,
book-specific branch, alternate pipeline, or new state format was introduced.
The replacement rule applies during generation without rewriting historical
records. Existing chapter IDs remain usable, including collisions already saved
on disk. The task-only diff was inspected separately from the substantial
preexisting changes. No further remediation is required for these three findings.

# Explicit critic refresh and Gatsby rerun preparation audit

## 2026-11-10

### Verdict

The user requested another Gatsby critic-and-repair run. The existing continuation
reused completed chapter reports; an explicit refresh option was needed to rerun
all chapter critics before selecting repairs. The shared implementation and free
preparation pass functional, structural and forward-impact checks. The feature is
exposed and verified offline. Paid execution awaits approval under CLAUDE.md.

### Findings and verification

No outstanding defects were found in the scoped implementation.

- `forage/full_run.py:899`, `forage/full_run.py:1015`: `refresh_reviews` is exposed
  through `run_book`, `run` and `--refresh-reviews`, and requires continuation
  before journal/provider construction. Ordinary resume behavior is unchanged.
- `forage/fidelity_closure.py:258`: the continuation binds refresh scope to its
  frozen inputs and reserved start round. Existing records without the field
  retain the default false behavior. Scope changes during resume fail validation.
- `forage/fidelity_closure.py:282`: all retained chapters use the existing
  `full_run.review` stage, baseline drafts/history and prior review label. The
  refresh finishes before the existing whole-book/repair loop starts. Labels and
  provider request keys are stable on interruption; source/planning/drafting are
  not repeated, and existing call/cost/round caps remain in force.
- Six additional test cases cover full chapter coverage/order, explicit opt-in,
  CLI propagation, refresh interruption, scope-change rejection, and recovery
  around text installation and final-result commit. The expanded I/O interruption
  test observes the existing parallel worker error aggregation for refresh mode;
  ordinary sequential continuation still propagates its original I/O exception.

Final test command:

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-critic-review-20261110/run_offline.py -q --tb=short tests/test_review_reconciliation.py tests/test_book_critic.py tests/test_book_feedback.py tests/test_fidelity_closure.py tests/test_full_run.py tests/test_repair_memory.py tests/test_repair_guard_cases.py tests/test_finding_policy.py tests/test_pipeline_review.py tests/test_full_run_review.py tests/test_production_runner.py tests/test_publication.py tests/test_publication_cache.py tests/test_production_state.py
```

Result: **452 passed**, 35 existing TestClient deprecation warnings, 60.59 seconds.
Log: `/mnt/data/tmp/forage-gatsby-refresh-20261110/verified-tests.log`.
`git diff --check` is clean. Tests disable dotenv and network connections.

### Prepared Gatsby run

The latest nine-chapter edition was verified using immutable snapshot inventories,
source provenance and baseline-history reconstruction, then copied to
`work/_repair_runs/2026-11-10-gatsby-critic-refresh/`. The original workspace's
514-file inventory remains unchanged. Its revision is
`d5ff25df32d88a4194830ddb42d42237dcc9b93429dab2a01aa5fc835ecf2881`.
The new `rerun_plan.json` records the exact standard CLI command, implementation
hashes, baseline input hashes, estimated $20–35 cost and proposed $50/150-call
limits. The original Gatsby repair requests cost $18.43979; the estimate includes
a fresh nine-chapter assessment and additional disposition accounting.

Free preflight runs the actual chapter-review request builder with an injected
capture function that exits before generation. All nine requests were built at
`closure_refresh_005`, retaining 23 prior findings and 139 adjudications. Evidence
is in the prepared workspace's `preflight.json`; the repeatable script is
`/mnt/data/tmp/forage-gatsby-refresh-20261110/preflight.py`. No provider client,
call journal or paid request was created. Proposed execution uses the standard
continuation with two repair rounds, four workers and Anthropic batch transport;
it produces a local review snapshot. No publication was requested or performed.

### Completeness and forward impact

- Code and free preparation are complete; paid execution is pending the requested
  cost approval. No literary outcome is claimed before that run completes.
- The refresh remains in the common continuation component and uses shared
  review, repair, evidence and publication contracts. There are no Gatsby-specific
  editorial rules, injected findings, manual prose changes or alternate pipelines.
- Historical snapshot formats and ordinary continuation are compatible. The new
  mutable continuation flag has an explicit legacy default and cannot be changed
  while a run is active. Documentation describes the additional spending scope.

# Approved Gatsby critic refresh and repair execution audit

## 2026-11-10

### Verdict

The approved controlled continuation passes functional, structural and
forward-impact checks for this experiment. The shared updated loop completed
with zero must-fix findings, preserved the complete verified repair history and
stopped as `resolved` after one repair round. This verifies live Gatsby behavior;
it does not certify the edition for release. Its remaining quality blocker is
`word_targets`, and no publication was performed.

### Findings and evidence

1. The user explicitly approved the stated approach and cost before execution.
   `work/_repair_runs/2026-11-10-gatsby-critic-refresh/rerun_plan.json` records that
   approval, command, baseline, implementation hashes and $50 / 150-call limits.
   The standard command ran from 21:51:40 to 22:26:22 UTC. All 30 paid requests
   settled for **$12.296318**; the final unsettled reservation is zero.
2. The shared refresh at `forage/fidelity_closure.py:284` built nine fresh chapter
   reviews from the frozen baseline, prior findings and verified history. Their
   reports account for all 23 prior findings and all 89 rejected/uncertain
   decisions. All 54 baseline repair requirements were marked preserved.
   The final whole-book review has all 34 synopsis claims present and verdict
   `ship`. No source planning or initial drafting was repeated.
3. The standard closure at `forage/fidelity_closure.py:99` selected chapters
   002, 004, 008 and 009. Chapter 002 restored Myrtle's attributed price question;
   chapter 004 restored one source narration paragraph; chapter 009 clarified
   “at the house.” Chapter 008's repairer rejected the speaker-confusion claim
   with source/current-text evidence. Its next critic explicitly dismissed the
   prior finding and `closure_005:F2`, recognizing no new evidence. This directly
   exercises the disposition contract in `forage/repair_memory.py:306`.
4. Dependency-aware reassessment at `forage/fidelity_closure.py:156` ran eight
   chapter critics and reused the unaffected chapter 006 report. All three new
   repairs were independently accepted. All 57 final repair requirements are
   preserved; no guard supersession, missing protected passage, repair regression
   or uncertain repair remains. The second allowed round was unnecessary.
5. Four invalid model responses were corrected within the existing two-attempt
   boundary at `forage/full_run.py:355`: chapter 004 and 008 initial history checks
   lacked required current source/revision evidence; chapter 007 hit its output
   limit in both review passes. Every correction succeeded. The original invalid
   outputs remain journaled, and none was accepted as a review. Chapter 007's
   repeated output-limit recovery is an observed latency/cost limitation, not a
   hidden success or a reason to change the running experiment.
6. Finalization at `forage/full_run.py:797` updated three source alignments and
   created immutable revision
   `7b21dc314120909e9b89f287509866870fd201ecf5df787db69b5aabf1a350ba`.
   The CLI correctly returned 2 with execution complete and quality `needs_review`
   solely for word targets: 26,871 / 26,100 words, +47 from baseline. Three optional
   should-improve findings remain. The original three must-fix findings are all
   resolved, two through repair and one through evidenced dismissal.

Full comparison and exact edits:
`work/_repair_runs/2026-11-10-gatsby-critic-refresh/REPORT.md`,
`comparison.json`, and `prose_changes.diff`.

Verification command (read-only, no model requests):

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-gatsby-refresh-20261110/compare_run.py
```

Results: both snapshots verify; installed outputs match the final snapshot;
the final review package and full repair-history lineage reconstruct exactly;
18 saved review reports validate (17 fresh reviews plus one reused report);
all three patches change text; all 514 original workspace inventory entries and
all nine recorded implementation files match pre-run hashes; caps are respected.
The log is `/mnt/data/tmp/forage-gatsby-refresh-20261110/comparison-verification.log`.
The comparison script's initial summary key was clarified to distinguish saved
report count from freshly generated critique count; it was rerun successfully.

### Completeness and structural assessment

- Truthful state: exposed and now verified by a completed live Gatsby experiment;
  public release remains outside this task.
- All approved execution/comparison steps are complete. No additional paid work
  was launched after the run, including after its expected quality exit code 2.
- Architecture, abstraction, patterns and integrity: clean. The normal shared
  continuation, critic, repairer, guards, review invalidation, alignment and
  snapshot components performed the work. No Gatsby-only prose rule, manual
  repair, inserted finding, changed prompt or altered implementation was used.
- Existing website feedback was held fixed as agreed. No pull/apply/publication
  commands ran; the source edition and current hosted review were untouched.
- The earlier 452 offline tests were not rerun because execution made no code
  changes. Snapshot/history verification and artifact inspection supplied the
  appropriate new evidence. `git diff --check` remains clean.

### Forward impact and coverage limits

The integrated behavior is verified for a continuation that confirms repairs,
reopens a historically disputed finding with a reason, dismisses an evidenced
repairer rejection, preserves prior repairs and converges. Both whole-book
assessments were clear; live whole-book routing, duplicate grouping, injected ID
collisions, identical replacements and guard supersessions were not encountered.
Their regression tests remain the relevant evidence. No additional implementation
remediation is required by this run. Future prompt/output-budget tuning can use
the four saved correction cases, especially the repeated chapter 007 truncation.

# Gatsby review publication verification

## 2026-11-10

The user explicitly requested publication after the completed experiment and
manual inspection of all three edits. The existing `ReviewTransport.publish`
(`forage/review_transport.py:96`) uploaded the verified immutable snapshot and
advanced only Gatsby's hosted review pointer at 22:34 UTC. No code deployment,
feedback application, release promotion or paid model call was performed.

Published revision: `7b21dc314120909e9b89f287509866870fd201ecf5df787db69b5aabf1a350ba`.
URL: https://forage-review.fly.dev/b/gatsby.

Verification passed for all nine hosted chapter texts, the chapter-index revision,
the complete reading download, the review page response and all 40 current
pipeline-review items. Before/after exports verify that all seven human notes
remain in the current view and all 86 existing comment records across the two
previous hosted editions retain content, authorship, status, anchors, timestamps
and revision-decision history. Historical revisions remain accessible; the
release pointer is byte-for-byte unchanged. The publisher session was signed out.

Evidence: `work/_repair_runs/2026-11-10-gatsby-critic-refresh/publication/`, including
`publication.json`, `published.json`, before/after pointers and feedback exports.
Command used:

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-gatsby-refresh-20261110/publish_review.py
```

The run's remaining word-target quality flag remains visible in its snapshot;
review publication does not imply editorial approval or public release. No
implementation changes were required, and no further publication work remains.

# Education, Secret Adversary and Uncle Tom refresh preparation audit

## 2026-11-10

The requested three-book continuation is prepared, with paid execution awaiting
approval for its new combined cost. No provider journal or paid request exists.
All 96 retained chapters match verified source/preparation/repair history and the
currently hosted baselines. The original edition workspaces remain unchanged.
Fresh request construction includes 175 prior findings and 1,174 adjudications.

The new isolated plan is
`work/_repair_runs/2026-11-10-three-book-critic-refresh/plan.json`.
It records exact source, baseline and implementation inventories, the execution
command, runner hash, two-round limit, estimated $100–180 combined cost and hard
$200 / 600-call cumulative journal limits. Shared-pipeline code is unchanged.

Education and Uncle Tom use `full_run.run_book(..., continue_review=True,
refresh_reviews=True)`. Secret Adversary retains its existing reviewer checkpoint
and protected passage. Its adapted reviewer-preserving orchestration uses the
same `full_run.review` with `prior_review_label`, `fidelity_closure.close_review`
and `full_run.finish`, then includes the verified public response history and
checkpoint artifacts in its final immutable snapshot. No reviewer flags are
removed to bypass the standard continuation guard, and no new reviewer decisions
or prose are fabricated. The receipt ledger is hashed and must remain unchanged.

The orchestration records frozen input/round bindings, permissible installed
chapter hashes and a committed result before updating local reviewer-workflow
state. A completed result returns without beginning another paid round. All three
books share one capped journal; the original workspaces are checked on completion.

Eight offline tests pass for the reviewer wrapper and execution boundary:
full refresh before repairs, actual repair with accepted passage/history retained,
no paid repetition on completion, changed ledger/guard/preservation inputs rejected
before generation, interrupted refresh replay with changed-scope rejection,
recovery after text installation and after result commit, and approval rejection
before provider construction. The first seven-test run had only a pytest-cache
permission warning; the final eight-test run disables that cache and passes.

Commands:

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-other-refresh-20261110/prepare.py
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-critic-review-20261110/run_offline.py -q --tb=short -p no:cacheprovider /mnt/data/tmp/forage-other-refresh-20261110/test_runner.py
```

The free preparation script is intentionally creation-only and refuses an existing
plan; verification artifacts and test logs are under
`/mnt/data/tmp/forage-other-refresh-20261110/`. Hosted baseline pointers are recorded
in `hosted-baselines.json`. The runtime command remains gated by a recorded
approval matching both exact caps, checked before journal/provider construction.

Functional, structural and forward-impact checks pass for preparation and the
orchestration adapter. Execution and literary outcomes are not yet verified for
these new rounds. The core pipeline's prior 452 offline tests and completed Gatsby
run remain relevant; no claim is made that the three-book paid work is complete.
No website feedback is applied and no publication is included in this plan.

# Three-book critic refresh execution and editorial inspection audit

## 2026-11-10

### Verdict

The authorized bounded run and its artifact verification are complete. Functional,
structural and forward-impact review pass for that execution scope, with the
assessment and routing limitations below retained as findings. All 266 requests
settled for $85.907914, below $200 and 600 calls; no reservation remains. Each book
used exactly two repair rounds. This is local execution verification, not
publication or a claim that all literary quality gates are clear.

Evidence root: `work/_repair_runs/2026-11-10-three-book-critic-refresh/`.
`REPORT.md` records results and exact snapshot revisions. Education changes four
chapters and ends with three must-fix flags; Adversary changes five and ends with
one; Uncle Tom changes six and ends with one. All whole-book verdicts are `ship`.
All three editions remain `needs_review` for flags and word targets.

### Findings

1. **One default validation sequence exhausted; recovery remained bounded.**
   `forage/full_run.py:355` limits normal response validation to two attempts,
   and `forage/full_run.py:644` uses that contract for chapter review. Adversary
   refresh 018 first hit its output limit, then cited paragraph 38 for a quote
   located at 39. The validator correctly stopped the original worker.
   `recovery/implementation.diff:8` exposes the existing attempt count in an
   isolated implementation copy; `recovery/implementation.diff:38` selects three
   attempts for that initial chapter only. It changes no evidence rules, prompts,
   literary-round limit or repository production code. The network-disabled
   preflight replayed 32 saved responses and identified one new correction,
   which passed for $0.382990. Both failed responses remain untouched.
   `execution.initial.json:1` retains the initial failure and
   `recovery/execution.json:1` retains the successful continuation. Eleven offline
   tests passed for finite recovery, exact replay, reviewer preservation,
   interruptions, input integrity and the approval boundary. An initial test
   collection failure from missing staged checkout metadata was fixed before
   those tests ran; this is recorded in `recovery/manifest.json:1`.

2. **Cross-chapter reconciliation remains incomplete in Education.**
   `comparisons/education-gold-standard-disposition.json:1` shows that the
   whole-book critic retargeted the proposed repair to segment 037, then accepted
   the repairer's evidenced rejection and changed `hold` to `ship`.
   `comparisons/education-stale-context-observation.json:1` proves that requested
   017/018/035 documents were in both actual paid prompts, despite the next
   chapter critic saying they were absent. Its final review corrects those
   literal claims, but 023 still retains the gold-standard uncertainty without
   the actual dependent passage in 037 or reconciliation with the whole-book
   dismissal. Document delivery works; semantic assessment and propagation of
   a cross-chapter resolution still need improvement. No mid-run prompt changes
   or fabricated dismissals were used to conceal this outcome.

3. **Remaining flags are explicit; they are not new prose regressions.**
   Education also retains the Boutwell introduction question and a new final-pass
   suggestion about an older Herbert repair in unchanged chapter 032. Adversary
   retains a geographic cue whose proposed repair belongs in 026 rather than
   the assessed 025. Uncle Tom flags heading metadata, and
   `comparisons/uncle-tom-heading-observation.json:1` confirms the descriptive
   chapter title was already absent from its baseline plan and assembled text.
   The repairer correctly avoided a body-text workaround for that metadata gap.
   These remain in the final review packages after the authorized round limit.

### Completeness

- All 96 retained chapters received fresh critiques with verified earlier
  findings and history. There were 177 distinct chapter assessments, 19 chapter
  response corrections, 45 repair calls, nine whole-book assessments plus one
  correction, and 15 alignment calls.
- All 18 replacements across 15 chapters were read against source and surrounding
  draft text, then against the final diffs. No introduced material problem was
  found. `comparisons/editorial-inspection.json:1` binds every replacement to an
  inspection note and reconstructs every final chapter from recorded patches.
- All 288 saved review reports across refresh/post-round labels, both snapshots
  for every book, installed outputs, full history lineage and review packages
  verify. Original workspaces and the approved repository implementation remain
  unchanged. `comparisons/verification.log:1` and `comparison-summary.json:1`
  record the results.
- Final critics assess 556 repair requirements as preserved and one earlier
  supersession as superseded. There are no missing protected passages, repair
  regressions, uncertain repair-preservation checks or unclassified findings.
- Of 37 new rejected adjudications, final critics dismiss 36 and retain one only
  as a nonblocking tradeoff. Seven uncertain adjudications, including repeated
  assessments, remain evidenced. These counts are in
  `comparisons/final-stats.json:1`.
- Adversary's accepted reviewer passage, protection, ledger, public responses and
  all seven carried checkpoint artifacts match their recorded hashes, including
  in the new immutable snapshot. No new website feedback was applied.
- No required work in the bounded run remains. Publication was outside this
  approval and was not performed. No commit, push or deployment was performed.

### Structural Assessment

The shared critics, repair adjudication, evidence validation, closure and
finalization remain the owners of their existing contracts. The recovery only
exposes an existing finite validation option in an isolated copy; it neither
rewrites provider evidence nor bypasses reviewer-origin checks. Original and
recovery workers share the same filesystem-locked capped journal. Their results
were joined only after both finished, preserving the original failure record.
No default retry policy was changed in the repository. Approved source files and
execution scripts are archived alongside the results. The final prose is exactly
the recorded patch output; there are no manual unjournaled repairs.

### Forward Impact

The run verifies practical uptake of repairer objections and context requests,
including independent reassessment after a no-edit round. It also supplies a
concrete future regression case for reconciling chapter-level findings with a
whole-book dismissal and distinguishing chapter numbers from segment IDs.
Heading repair belongs in plan/publishing metadata, not chapter prose. The five
remaining flags and word-target gates are preserved honestly for further work;
the current two-round authorization does not include another generation round.

Verification commands (all comparison/inspection commands make no provider calls):

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python work/_repair_runs/2026-11-10-three-book-critic-refresh/recovery/offline.py -q --tb=short -p no:cacheprovider work/_repair_runs/2026-11-10-three-book-critic-refresh/recovery/test_recovery.py work/_repair_runs/2026-11-10-three-book-critic-refresh/recovery/implementation/test_runner.py
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-other-refresh-20261110/merge_recovery.py
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-other-refresh-20261110/compare.py
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python work/_repair_runs/2026-11-10-three-book-critic-refresh/execution-scripts/verify_inspection.py
```


# Three-book human review publication audit

## 2026-11-11

### Verdict

The user's request to put the books on the website for human review is complete.
All three inspected immutable revisions are live through the existing publication
transport and verified against their local snapshots. Functional, structural and
forward-impact checks pass for this publication. The remaining literary flags
and word-target gates remain visible; publication does not clear them.

Evidence root: `work/_repair_runs/2026-11-10-three-book-critic-refresh/`.
The exact revisions are in `publication/publication.json:1` and `REPORT.md`.
The process exited successfully, completed at 12:35:10 UTC, and closed its admin
session. It made no paid model calls.

### Findings

No publication defects were found. Live verification produced these results:

| Book | Hosted chapters matched | Human comments preserved | Historical comment records preserved | Prior revisions checked | Current pipeline items present |
| --- | ---: | ---: | ---: | ---: | ---: |
| Education | 28 | 8 | 329 | 3 | 96 |
| Secret Adversary | 29 | 3 | 291 | 4 | 86 |
| Uncle Tom | 39 | 0 | 267 | 2 | 135 |

`execution-scripts/publish_review.py:33` verifies local completion, the inspected
diff hash, immutable snapshot and installed inventory before any upload. It saves
baseline pointers and feedback for every prior hosted revision. Its publication
call at line 81 uses `ReviewTransport.publish(..., channel='review')`.
At line 88 it verifies the selected review revision, unchanged release pointer
and retained history. At line 100 it checks every hosted paragraph against the
snapshot alignment, and at line 121 it checks the complete reading download byte
for byte. All three `/b/<book>` pages return successful HTML responses.

`execution-scripts/publication_feedback.py:2` compares stable IDs, content,
authorship, anchors, timestamps and complete revision-decision history. The
checks at `execution-scripts/publish_review.py:111` verify existing human comments
on the new revision, every prior comment on historical views, and every new
pipeline item on the current view. All 11 human comments and 887 historical
comment records passed. `publication/gatsby-before.json:1` equals
`publication/gatsby-after.json:1`; no Gatsby publication changed.

### Completeness

- Truthful state: release-verified for the requested hosted review surface.
  This describes live verification; no production release was promoted.
- All three requested books are available at the links in `REPORT.md`.
- All 96 chapters and three downloads match the inspected snapshots; all 317
  current pipeline items are present. Prior human feedback and decision history
  are retained. No outstanding publication work remains.
- No new reviewer feedback was applied, no additional prose generated, and no
  application deployment, commit or push was performed.
- Before/after exports, archives, per-chapter text hashes and confirmation records
  are retained under `publication/`. `publication/publish.log:1` records execution.

### Structural Assessment

Publication uses the existing immutable archive, transport and promotion APIs,
consistent with `project-notes/production-pipeline/ARCHITECTURE.md:78` and its
pipeline-item import contract at line 445. The run-local script only orchestrates
publication and checks the resulting hosted artifacts. It does not rewrite the
remote comment store or introduce another review-decision path. Repository
production code and the previously verified prose were not changed.

### Forward Impact

Human reviewers can continue with their existing notes and decisions intact.
The five remaining critic flags and word-target gates are still evidenced in the
published review packages. Prior snapshots remain accessible through history.
No new publication limitation or follow-up blocker was found.

Publication and live verification command (completed successfully; it mutates the
review pointers and should not be rerun merely to inspect the saved evidence):

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python work/_repair_runs/2026-11-10-three-book-critic-refresh/execution-scripts/publish_review.py
```


# Fixed-target prompt caching audit

## 2026-11-11

### Verdict

The authorized code update is implemented and verified offline. Functional,
structural and forward-impact checks pass for request construction, cost-policy
compatibility and durable resume. The feature is exposed through the normal
full-run and standalone fixed-target paths. Live provider cache hits, token
savings and editorial behavior have not been measured; no paid run was made.

### Findings

1. **Shared evidence reaches all four stages without losing current context.**
   `forage/target_revision.py:82` constructs a deterministic prefix containing
   book metadata, the preservation plan and numbered central source. At line 107,
   the shared request builder retains each stage's original role instructions
   verbatim in the tail under one common system instruction, allowing prefix
   reuse across drafting, revision, review and repair. Current drafts, partner
   documents, measurements, findings and repair history stay in the tail. Source
   paragraph labels and stored full review contexts remain available to the
   existing evidence validators. `tests/test_prompt_caching.py:39` checks the
   actual provider blocks and cross-stage identity; tests at lines 70 and 91
   distinguish mutable-tail changes from authoritative-prefix invalidation.

2. **Request layout is frozen to preserve paid-work recovery.**
   `forage/full_run.py:119` selects the shared layout for a new journal and the
   legacy layout for existing recorded requests. The legacy renderer is the same
   request builder with prefix separation disabled. `started.json` records the
   layout at `forage/full_run.py:274`; losing `request_layout.json` therefore
   cannot silently switch a new journal back to the legacy format. Contradictory
   or invalid records fail before constructing a provider client.
   `tests/test_prompt_caching.py:130` proves saved legacy-response reuse, and
   line 167 proves that interrupted batches of either layout resume without
   resubmission, including reconstruction of a missing layout marker. Existing
   retry, budget, cache-TTL and usage-accounting tests pass unchanged.

3. **Planning warms through an already required request.**
   `forage/full_run.py:507` completes the first real planning unit before
   dispatching the others. `tests/test_prompt_caching.py:208` verifies ordering,
   first-unit failure and unchanged request count. Replayed local responses do
   not warm provider caches, and no extra call is forced to compensate. The
   configured 5m/1h TTL continues to determine whether later calls can hit.

### Completeness

- All four requested stages use the existing cached-prefix transport. The
  full-run manifest reports the selected layout as `chapter_cache`.
- Final verification: **524 tests passed**, including 22 new caching/recovery
  cases, editorial repair and reconciliation, batch recovery, production,
  publication and installed-wheel behavior; 35 existing TestClient warnings.
- Network-disabled preflight verified **628 recorded requests**: 48 initial
  drafts, 67 revisions, 363 fidelity reviews and 150 repairs. Every source
  paragraph and all dynamic evidence are retained; legacy rendering exactly
  matches the pre-change builder. There are 105 distinct shared chapter
  prefixes, with all four stages represented for 48 chapters.
- Request text grew by approximately 0.44% in characters through explicit
  context instructions and numbered source formatting. This is a structural
  measurement, not a token or savings forecast.
- Earlier failures identified fixture adapters that read only the uncached
  tail, a missing diegetic marker in the new planning fixture, and a journal
  stub missing the new manifest property. Fixtures now consume both blocks and
  retain the original editorial assertions. One transient SQLite fixture-open
  failure did not recur in the complete run using a dedicated temporary root;
  no website/store code was changed.
- No paid model calls, book edits, website publication, commit or push occurred.
  Live savings evaluation is outside this code-only verification.

### Structural Assessment

Request partitioning belongs to the existing fixed-target request builder;
provider serialization and TTL billing remain in the existing adapters. Shared
system text makes cross-stage identity explicit rather than pretending different
system prompts can share a provider prefix. Journal recovery owns layout
persistence and validation; chapter workers consume its policy. Historical
journals retain their original content identities rather than remapping saved
responses onto newly formatted prompts. The existing validators, literary-round
limits and repair routing are unchanged. No new cache store or paid warm-up path
was introduced. Scope is limited to these owners, their fixtures and documentation.

### Forward Impact

New journals can use prompt caching with either streaming or batch transport.
Existing journals intentionally retain their legacy requests; a fresh journal is
needed to evaluate the new layout. Cache expiration and concurrent provider
processing still determine actual hits. The preserved instructions now occur in
a different message layout, so offline evidence checks do not establish identical
model judgments. The next authorized live run should inspect usage and editorial
outputs before treating the change as a measured cost/quality result.

Evidence root: `/mnt/data/tmp/forage-prompt-caching-20261111/`.
`verified-regressions.log:1` records the passing suite; `preflight.json:1` binds
all checked saved requests to their original hashes and new prefix identities.
`task.diff` isolates this task from pre-existing workspace changes.

Verification commands:

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-prompt-caching-20261111/offline.py -q --tb=short -p no:cacheprovider --basetemp /mnt/data/tmp/forage-prompt-caching-20261111/verification-tmp tests/test_prompt_caching.py tests/test_target_revision.py tests/test_anthropic_batch.py tests/test_review_reconciliation.py tests/test_book_critic.py tests/test_book_feedback.py tests/test_fidelity_closure.py tests/test_full_run.py tests/test_repair_memory.py tests/test_repair_guard_cases.py tests/test_finding_policy.py tests/test_pipeline_review.py tests/test_full_run_review.py tests/test_production_runner.py tests/test_publication.py tests/test_publication_cache.py tests/test_production_state.py tests/test_distribution.py
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-prompt-caching-20261111/preflight.py
```

# Reading library audiobook

## 2026-11-15

### Verdict

The Gatsby audiobook request is release-verified across functional, structural, and
forward-impact checks. The reading library links to the entire audiobook on the
same page as the prose, with playback and an MP3 download.

### Findings

1. `forage/webapp/app.py:385` derives the audio URL from the selected immutable
   revision and the integrated pipeline's full-book MP3 path. The test at
   `tests/test_reading.py:124` covers a clip-only edition, an edition with a
   complete audiobook, and both channel selections.
2. `forage/webapp/static/reader.js:59` renders the optional player and download.
   The library action at line 95 focuses the player. The chapter view at line
   143 refreshes separately so the player keeps its playback position.
3. A preview of the deployed image and the live site both passed playback,
   seeking, chapter navigation, mobile sizing, and text-only edition checks.
   Live comparisons matched the seven-book listing, Gatsby's text and audio
   target, and both publication pointers to their pre-deploy captures apart
   from the new audiobook URL in the reading API.

### Completeness

The reading-library action, reader player, and download link are available on the
live site. The Fly deployment updated the existing machine from its running
image and copied the three changed web files. All 64 focused offline tests
passed.

### Structural Assessment

The web route exposes a revision-scoped URL through the existing asset handler.
The browser uses native playback controls. The audio source stays tied to the
reader's selected edition, including while navigating chapters.

### Forward Impact

Future editions carrying the integrated pipeline's full-book MP3 appear in the
library with the same controls. Clip-only editions continue to appear for
reading.

Verification commands

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python -m pytest -q tests/test_reading.py tests/test_hosted_publication.py
node --check forage/webapp/static/reader.js
node /mnt/data/tmp/forage-reader-audiobook-20261115/check-reader.cjs https://forage-review.fly.dev
```

# Direct audiobook download on the library card

## 2026-11-15

The follow-up is release-verified. The reading library places **Download MP3**
directly after **Download .txt** for books with a complete audiobook.
`forage/webapp/static/reader.js:59` shares the MP3 link markup with the book
player. The library at line 101 uses the edition-specific URL it already
receives. Publishing changed only the live JavaScript asset.

In both preview and production, the browser downloaded the complete
160,718,702-byte Gatsby MP3 and matched its SHA-256 to the published asset.
The text download also started directly from the card. Browser checks covered
mobile width, desktop width, a text-only book, playback, seeking and chapter
navigation.

```sh
node --check forage/webapp/static/reader.js
node /mnt/data/tmp/forage-reader-audiobook-20261115/check-card-download.cjs https://forage-review.fly.dev
node /mnt/data/tmp/forage-reader-audiobook-20261115/check-reader.cjs https://forage-review.fly.dev
```

# Reader asset cache invalidation

## 2026-11-15

The reader cache correction is release-verified. The prior live HTML referenced
unversioned JavaScript and CSS with no explicit freshness policy on the assets.
`forage/webapp/app.py:252` inserts a content fingerprint in each asset URL on
both reader routes. The HTML still requests revalidation. Delivery uses the
existing static-file routes and same-origin content policy.

The browser preview first loaded the old script at its unversioned URL. A normal
reload then fetched the fingerprinted script and displayed the MP3 link. The
live URL fingerprints matched the served assets, and Chromium downloaded the
original complete MP3 from the Gatsby card. All 65 focused tests passed, including
the cache contract test in `tests/test_reading.py:69`.

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python -m pytest -q tests/test_reading.py tests/test_hosted_publication.py
node /mnt/data/tmp/forage-reader-audiobook-20261115/check-card-download.cjs https://forage-review.fly.dev
```

# Audiobook introductions and chapter announcements

## 2026-11-15

### Verdict

The standalone and integrated audiobook paths expose the new narration in
offline verification. They add a title and author introduction, retain
existing headings, and announce a chapter number where saved chapter bodies
verify an unlabelled boundary. The combined MP3 has a short pause before the
inserted heading.

### Findings

1. `forage/audiobook.py:482` resolves the introduction from metadata or the
   plan. The production fingerprint at `forage/production.py:639` accounts for
   changes to the introduction separately from synthesis request identity.
2. `forage/audiobook.py:543` checks saved draft or alignment bodies against all
   input paragraphs in order. Ambiguous evidence uses the existing heading
   and sequential splitting behavior. Tests at
   `tests/test_audiobook_recovery.py:174` verify both evidence sources, metadata
   precedence, preserved prose, and reuse when the author changes.
3. `forage/audiobook.py:410` inserts the pause during MP3 combination. FFmpeg
   measured 0.708 to 0.764 seconds of silence in three formats with synthetic
   clips. Dry runs confirmed both title and author for Gatsby and Heart of
   Darkness, announced Chapter II after removing its heading in each fixture,
   and matched all 82 existing chapter requests to their saved audio.

### Structural assessment

The shared audiobook stage owns the introduction, verified boundaries, and
combined pause. The introduction is a separate request, and the pause is a
local audio operation. Existing clip identities and timing checks govern reuse.

### Forward impact

The next audiobook run adds the introduction while reusing verified unchanged
chapter audio. Provider narration of the new text is covered by offline
request fixtures and dry runs.

### Verification

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python -m pytest -q tests/test_audiobook_reuse.py tests/test_audiobook_recovery.py tests/test_audio_timing.py tests/test_production_runner.py tests/test_reading.py tests/test_hosted_publication.py
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python /mnt/data/tmp/forage-audiobook-opening-20261115/verify.py
git diff --check
```

All 267 focused tests passed.

# Spoken Roman chapter numbers

## 2026-11-15

The Roman numeral change is verified against narration requests for both books.
`forage/audiobook.py` normalizes only the first paragraph of a recognized
chapter unit. A bare Roman numeral becomes a numbered chapter announcement.
A labelled heading retains its label and subtitle. The chapter display title
and the selected edition's prose retain their original forms.

The regression in `tests/test_audiobook_recovery.py` checks a bare numeral, a
labelled part, a title beginning with the pronoun I, and I in chapter prose.
The existing missing-heading test verifies that a Roman numeral from the
plan also becomes a numeric announcement. All 203 focused tests passed, and
dry runs produced numeric announcements for all nine Gatsby chapters and all
three Heart of Darkness parts.

The requested Gatsby sample used James and Eleven v4 on two clips containing
the opening credit and the first chapter heading and paragraph. The combined
MP3 decoded end to end in 12.196 seconds. Verification and the sample are in
`/mnt/data/tmp/forage-gatsby-heading-sample-20261115/`.

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python -m pytest -q tests/test_audiobook_reuse.py tests/test_audiobook_recovery.py tests/test_audio_timing.py tests/test_production_runner.py
git diff --check
```

# Reading navigation and revised audiobook headings

## 2026-11-15

The update is release-verified. The `/read` cards are whole-card title links
(`forage/webapp/static/reader.js:82`). The reading view starts with compact
text download and listening actions (line 118). The separate listening view
at line 65 renders native audio controls. Older audiobook fragment links
open the same player view.

The existing audiobook stage generated nine Gatsby chapter-opening clips
and four Heart of Darkness clips. It verified and reused 36 Gatsby clips,
including the approved title sample, and 35 Heart of Darkness clips. Both
combined MP3s decoded in full and matched their clip packet sequences. The
hosted files matched the local SHA-256 hashes. Both channels retain their
text revisions and previous publication history. The verified historical
feeds retain 56 Gatsby records and 20 Heart of Darkness records.

The update uses the existing reading payload and the revision-scoped asset
route. No unrelated image files were deployed. All 106 focused tests passed.
The preview and live browser checks covered title-only cards, click targets,
text downloads, player-only views, playback, seeking, chapter navigation,
browser back, and mobile layout.

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python -m pytest -q tests/test_reading.py tests/test_hosted_publication.py tests/test_audiobook_recovery.py
node /mnt/data/tmp/forage-audio-openings-and-reading-20261115/check-reader.cjs https://forage-review.fly.dev 'The Great Gatsby' 'Heart of Darkness'
git diff --check
```

# Release-only hosted reading library

## 2026-11-15

The catalog filter is release-verified. The hosted reading library selects the
public release channel for each entry and pins the resulting edition in its
links. The local preview still lists completed editions. The editorial routes
continue to use their prior edition selection.

The hosted catalog test in `tests/test_reading.py` verifies omission during
review, listing after release, and continued selection of the released edition
when a newer review exists. All 66 focused reader and publication tests passed.
The preview and live Chromium checks saw exactly Gatsby and Heart of Darkness
in the reading library. Live checks confirmed that the seven editorial
editions remain available and every publication pointer matched its pre-deploy
capture.

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python -m pytest -q tests/test_reading.py tests/test_hosted_publication.py
node /mnt/data/tmp/forage-reading-release-catalog-20261115/check-catalog.cjs https://forage-review.fly.dev
git diff --check
```

# ElevenLabs radio play generation audit

## 2026-11-15

### Verdict

The standalone script stage is exposed through `forage dramatize`. Both saved
Secret Adversary scripts validate against their original source snapshots. A
finished radio play remains at the design stage. The existing audio client
requests individual narrated clips, and its FFmpeg path concatenates them.
The proposed ElevenLabs approach can support the scripts with bounded dialogue
requests, verified cue alignment, a cast map and a mixer.

### Findings

1. **High — Select and verify the source edition before rendering.** Both saved
   scripts match the source bytes in the October workspace and pass schema
   validation with the current code. The default preview rejects both because
   the stored accepted request hashes differ from the current requests. The
   mismatch remains with the originally recorded model. The November review
   edition also changes both source chapters, including restored Tuppence
   dialogue in `002.md` and her exit from the office in `003.md`. A pilot can
   consume the explicitly selected October script and source snapshot. An
   edition based on the November text needs those passages reconciled or the
   scripts adapted again. Keep the existing force-replacement guard in the
   script stage. Evidence in `forage/dramatize.py:291`,
   `forage/dramatize.py:318`, `forage/dramatize.py:332` and the editions' two
   `work/secret_adversary/segments/` directories.
2. **High — Bound dialogue requests inside scenes.** The tea shop is 6,173
   spoken characters and the office is 4,911. The timestamped dialogue endpoint
   advises up to 2,000 characters per request for reliable generation and
   documents a maximum of 10 unique voice IDs. Packing complete beats under
   that guidance takes 11 requests for the six scenes before delivery tags.
   Count the submitted text including tags, preserve every beat's position in
   each request, and check all turns returned before accepting a clip. Use
   sentence boundaries for any turn that exceeds the request budget. Set
   `eleven_v4` explicitly because the dialogue endpoint defaults to v3.
   [ElevenLabs dialogue endpoint](https://elevenlabs.io/docs/api-reference/text-to-dialogue/convert-with-timestamps)
3. **High — Resolve cues on the final audio timeline.** The audiobook decoder
   drops `voice_segments` and expects populated original alignment matching one
   text string. The dialogue endpoint can return null character alignments and
   provides separate voice segments keyed by input index. Reuse the underlying
   alignment checks and retain that dialogue-specific turn mapping. A quote
   anchor with missing or mismatched timing needs verified alignment or an edit
   boundary before mixing. In Chapter II, the 0.6-second pause and 0.5-second
   knock share an anchor inside Whittington's line between “Was it—?” and “Oh,
   come in.” The knock belongs inside the pause. The mixer must account for
   inserted silence and measured decoded clip durations when resolving later
   cues. Evidence in `forage/audio_timing.py:23`, `forage/audio_timing.py:40`,
   `forage/audiobook.py:412` and Chapter II script lines 73–78 and 303.
   [ElevenLabs response schema](https://elevenlabs.io/docs/api-reference/text-to-dialogue/convert-with-timestamps#response)
4. **Medium — Make cast continuity explicit.** Narrator and Tuppence recur.
   The speaker tagged `unknown_1` at the close of Chapter I continues into the
   opening of Chapter II, where he identifies himself as Whittington. Map those
   two script roles to the same voice for this render while keeping the first
   chapter's public label anonymous. Scope other unknown identities by chapter.
   The clerk Brown remains a distinct role. Keep editorial notes out of speech
   and translate playable delivery into supported audio tags. Chapter I's
   chuckle and sigh rely on those directions. Evidence in
   `prompts/dramatize_chapter.md:69`, the Chapter I script at lines 7 and 388, and
   the Chapter II script at line 6.
   [ElevenLabs delivery tags](https://elevenlabs.io/docs/overview/capabilities/text-to-dialogue#emotional-deliveries-with-audio-tags)
5. **Medium — Checkpoint speech and effects independently.** Reuse the existing
   request and output verification pattern from `forage/audiobook.py:291` and
   `forage/audiobook.py:719`. Record the exact effective request, provider ID,
   audio hash and timing by clip or effect. That lets a mix adjustment reuse both
   sets of assets, and a replacement voice or effect issue only the affected
   requests. Scope clip/cue references by script revision, chapter and scene.
   Set `eleven_text_to_sound_v3` explicitly. The SFX endpoint defaults to v2 and
   ElevenLabs has scheduled v2 removal for 2027-03-01. Loop ambience to its
   resolved playback length, apply fades and verify dialogue remains clear.
   [ElevenLabs sound effects](https://elevenlabs.io/docs/overview/capabilities/sound-effects)

### Validation and completeness

- 199 focused tests passed across script generation and revisions, cue and
  timestamp validation, audiobook reuse and recovery, and installed distribution.
- Both saved scripts passed validation against the current cast and original
  source. The offline timing probe confirmed that the existing decoder drops
  `voice_segments` and rejects null original alignment.
- The current code exposes script preparation. The new dialogue and SFX calls,
  final timeline, rendered MP3 and listening quality remain unverified.

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python -m pytest -q tests/test_dramatize.py tests/test_dramatic_cues.py tests/test_audio_timing.py tests/test_audiobook_reuse.py tests/test_audiobook_recovery.py tests/test_distribution.py
for id in 002 003; do /mnt/data/tmp/forage-critic-review-20261110/venv/bin/python -m forage.cli dramatize secret_adversary "$id" --workspace work/_full_runs/2026-10-20-opus55; done
git diff --check
```

### Structural assessment and forward impact

Keep script authoring and its revision provenance with `dramatize`. A radio
play renderer can consume a pinned script, reuse audio validation and
checkpoints, and own the global timeline and mix. Use the Chapter II office
interrupt as the first integration test. Check that the knock fits inside the
pause and that the invitation and later cues remain aligned. A later pilot of
the tea-shop scene can test dialogue continuity across provider requests and a
looping ambience bed. The audit used local validation and official API
documentation. No live generation was performed.

# Script refresh and reusable radio play assets

## 2026-11-15

### Verdict

The requested script refresh and clip preparation are exposed through
`dramatize-revise` and `radio-play-audio`. Both commands work with book and
chapter IDs in any workspace. The two Secret Adversary scripts now bind to
their November reviewed source. Asset preparation was verified offline with
the provider boundary mocked.

### Findings and verification

1. `forage/dramatize.py:355` archives the previous script and pins editorial
   updates to both the previous artifact and current source hashes. The normal
   `dramatize` preview reports `reused_edited` for both refreshed chapters.
   Chapter I adds the Dover Street narration and two restored Tuppence lines.
   Chapter II restores her departure from the office. The previous cast and
   cue definitions compare equal, with source references remapped in Chapter I.
   The archived source script byte hashes match the revision records.
2. `forage/radio_play_audio.py:72` keeps scenes and beat order, reserves original
   text offsets for long-beat splits and bounds each request by text length and
   distinct voices. Audio preparation validates the source without resolving an
   LLM model or rebuilding the generation prompt. Chapter I previews six dialogue
   clips and five effects.
   Chapter II previews five dialogue clips and eight effects. Book-level casting
   keeps named roles stable and scopes unknown identities by chapter. The saved
   assignment connects the Chapter I stranger to Whittington while retaining
   the unidentified speaker label. The casting file leaves provider voices open.
3. `forage/radio_play_audio.py:177` keys each asset by the effective request and
   verifies the audio and timing before reuse. On an offline copy of the two
   refreshed chapters, the first run used 24 mocked generations. The rerun reused
   all 24. Changing Whittington's voice regenerated five dialogue clips, and
   reused all 13 sound effects. The focused tests also cover resuming after an
   interrupted run, corrupt audio recovery, and reuse after a gain edit.
4. The provider transport in `forage/audiobook.py:139` is shared. Dialogue timing
   is validated with its own per-turn voice segments and optional character
   alignment at `forage/radio_play_audio.py:112`. Final cue timing, delivery tag
   interpretation, mixing and finished MP3 export remain outside these stages.

### Completeness and forward impact

- State is exposed locally. Live provider response shapes and audio quality
  remain to be verified when voices are selected.
- Revision content entered as editorial input and was saved by the shared
  pipeline. Book-specific material lives in the scripts and casting input.
- A mixer can use the chapter manifest's source fingerprint, beat offsets and
  verified clip references to build a timeline. It can remap cues and adjust
  levels while reusing the dialogue and effect assets.

```sh
/mnt/data/tmp/forage-critic-review-20261110/venv/bin/python -m pytest -q tests/test_radio_play_audio.py tests/test_dramatize.py tests/test_dramatic_cues.py tests/test_audio_timing.py tests/test_audiobook_reuse.py tests/test_audiobook_recovery.py tests/test_distribution.py tests/test_production_runner.py tests/test_production_state.py tests/test_publication.py
git diff --check
```

All 390 focused tests passed.

The broader suite reported 1,342 passed, 11 skipped and two failures outside
radio play. `tests/test_artifact_safety.py:153` also fails at repository HEAD
for the `..` alignment ID. The web-only publication test at
`tests/test_web_media.py:436` fails because the existing `pipeline_review`
import reaches Jinja2 through `repair_memory` and `target_revision`. Importing
that chain directly with Jinja2 blocked reproduces the failure independently
of either new stage.

# The Secret Adversary Chapter I radio play

## 2026-11-15

### Verdict

The chapter is rendered and verified locally. The two reusable stages prepare
ElevenLabs clips and turn a chapter's checked assets into one MP3. They use the
refreshed Chapter I script from the November edition.

### Findings and verification

1. The casting file binds George to narration, Astro to Tommy, Amelia to
   Tuppence, and Daniel to the man identified in the script only as a stranger.
   The persistent role alias keeps Daniel available for Whittington later.
2. The live asset stage generated six Eleven v4 dialogue clips and five SFX v3
   clips. Every one of the 94 submitted turns appears in the provider timing,
   and all six original alignments equal their submitted text. The asset stage
   maps the scripted chuckle and sigh to delivery tags and records their offsets.
   Repeating the asset command reused all 11 files.
3. `forage/radio_play_mix.py:92` resolves phrase anchors from original character
   timing or a unique exact occurrence in a timed turn. Whole-beat anchors use
   speaker segment boundaries. Live responses had 80 ms of trailing timing past
   the decoded clip. The mixer clamps small tail offsets to the decoded boundary.
   A regression test also checks that a spot can start inside a scripted pause.
4. `forage/radio_play_mix.py:249` verifies the script revision and clip hashes
   before rendering and checks that the source and clip manifest are current
   before replacing the output. The chapter mix has three scenes, five resolved
   effects, and 515.7 seconds of decoded audio at 192 kb/s. FFmpeg decoded the
   MP3 end to end and measured −16.6 LUFS. The file hash matches its timeline.

### Completeness and forward impact

- The MP3 and its timeline live at `radio_play/audio/mixes/002.mp3` and
  `002.json` in the book's November workspace. The chapter is complete for
  local listening. The voice performance and mix balance are ready for human
  review. Free-form acting and blocking directions remain in the source script.
- Casting, provider preparation, and final mixing have separate inputs and
  artifacts. Re-mixing the same clips needs FFmpeg, with no provider requests.
- All 295 focused tests passed, including actual local MP3 decoding with a
  simulated provider and rejection of changed clip bytes.

```sh
forage radio-play-audio secret_adversary 002 --workspace work/_repair_runs/2026-11-10-three-book-critic-refresh/editions/secret_adversary --execute
forage radio-play-mix secret_adversary 002 --workspace work/_repair_runs/2026-11-10-three-book-critic-refresh/editions/secret_adversary
python -m pytest -q tests/test_radio_play_mix.py tests/test_radio_play_audio.py tests/test_dramatize.py tests/test_dramatic_cues.py tests/test_audio_timing.py tests/test_audiobook_reuse.py tests/test_audiobook_recovery.py tests/test_distribution.py tests/test_production_runner.py
git diff --check
```

# Radio play title and chapter openings

## 2026-11-15

The opening is verified in the refreshed Chapter I mix. `radio-play-audio`
uses the edition metadata and chapter plan to prepare separately reusable
title and chapter clips in the existing narrator voice. Explicit source
numbers win over plan order. Roman numbers are normalized for speech, and
named sections retain their labels. The mixer verifies the opening against
the current edition and places it before the scenes with a measured pause.

- Two live requests produced the title/author and chapter announcements.
  All six dialogue and five effect clips were reused. Both new responses
  contained original alignment matching their submitted text.
- The refreshed MP3 decodes end to end and matches its timeline hash. The first
  scene starts at 8.02 seconds, and the entire file lasts 523.72 seconds.
- 296 focused tests passed, including scene reuse after a credit change,
  Roman and missing chapter numbers, named sections, opening placement and
  refusal to replace a mix when the prepared opening is stale.
- `git diff --check` passed.

# Chapter I sound effects balance

## 2026-11-15

The previous mixer applied script attenuation directly to the generated effects.
The five cue stems then averaged about −69 to −74 dBFS before the final mix,
roughly 45–52 dB below dialogue. The source files all contained a signal.
`forage/radio_play_mix.py` now calibrates ambience RMS and isolated effect peaks
before applying the cue fader, caps the boost and records levels in the timeline.

Chapter I's production cues were revised through `dramatize-revise` to bring
up the effects and give the Dover Street and tea-shop ambience 0.85 seconds
before the first line. Speech, cast and sound-generation requests were preserved.
The clip stage reused all 13 files with its API key unset. The new mix has
ambience stems at −33 to −36 dBFS RMS and isolated effect peaks at −10 dBFS
before final mastering. Measurements of the finished ambience-only openings
were −28.2 dBFS at Dover Street and −31.6 dBFS at the tea shop. The 525.42-second
MP3 decodes end to end and matches its timeline hash.

95 focused tests passed, including level calibration at two source amplitudes
and the FFmpeg cue placement test. `git diff --check` passed.

# Dedicated radio-play sound pass and Chapter I revision

## 2026-11-15

The shared dramatization prompt now calls for a scene-by-scene sound pass and
deliberate spans for ambience. Chapter I was updated by applying that guidance
as an editorial cue pass through `dramatize-revise`. Its archived script confirms
that the spoken beats, cast, scene directions, and review notes are unchanged.

The audio stage generated four new ElevenLabs spot effects and reused all 13
previous clips. The new effects are stairs at 88.15 s, chairs and parcels at
106.53 s, pencil writing at 419.49 s, and the page tear at 468.05 s. Street,
tea-shop, and park ambience now lasts 8.93 s, 4.85 s, and 5.28 s respectively.
Each passage fits within its existing generated asset. The mix contains nine
resolved cues, lasts 526.14 s, decodes end to end, and matches its timeline hash.
95 focused tests and `git diff --check` passed.

# Continuous room tone for Chapter I

## 2026-11-15

The shared dramatization prompt now asks for quiet, steady room tone while an
acoustic setting continues and places transitions at changes of perspective or
location. Chapter I was revised through `dramatize-revise` with three longer,
diffuse ambience cues. The street tone ends at the stair transition, the tea
shop continues to the end of its scene, and the park tone continues from the
park's introduction through the closing line. The cue changes leave the other
script fields byte-equivalent at the decoded JSON level.

The standard audio stage generated three ambience clips and reused 14 assets.
The mix timeline places the beds at 0–81.01, 0–419.25, and 7.20–15.84 seconds
relative to their scenes. The mixer places them at −40 to −42 dBFS RMS before
mastering. The central 80 percent of one-second source-level windows span
1.1–2.3 dB. The 526.14-second MP3 decodes completely and matches its timeline
hash. 95 focused tests and `git diff --check` passed.

# Automated sound-only script revisions

## 2026-11-15

`dramatize-sound` generates sound cue revisions with the configured model.
The full script and sound-only stages share `prompts/dramatize_sound_cues.md`.
The new stage supplies the numbered source, fixed scene structure, and existing
cues for potential clip reuse. The model output can replace only each scene's
sound effects. Scope checks reject changes to scene identity or order, and the
full script validator checks cue references before the pipeline saves a revision.

The stage archives the previous artifact and records both its source script
provenance and the new sound-design model and request fingerprint. Repeating
the same generation restores the readable export from the recorded revision.
Offline tests cover the actual CLI preview and batch selection, successful cue
replacement, archive contents, replay, and rejected model responses. All 132
focused tests and `git diff --check` passed. The Chapter I preview reported
three scenes, nine existing cues, 38,765 input bytes and a 6,144-token output
limit when pinned to Claude Sonnet 5.5. No live model or audio call was made.

# Live sound-only generation for Chapter I

## 2026-11-15

One approved Claude Sonnet 5.5 batch used 15,924 input and 2,688 output tokens
with zero cached tokens, worth $0.029364 at the published batch rates. The
automated stage produced 12 cues across the three existing scenes. The archived
script confirms that the cast, spoken beats, directions, and review notes are
identical. All cue anchors resolve against the saved dialogue timing.

The audio preview found 17 reusable clips and three missing effects, totaling
7.3 seconds of requested audio. These are the Dover Street walk, the arrival
of the tea service, and a chair moving when Tuppence gets up. The estimate for
these requests is $0.0146 at the published ElevenLabs rate. The existing MP3
retains its previous hash. No ElevenLabs request was made.

# Book-independent foreground cue audibility

## 2026-11-15

The shared script prompt designates foreground spot effects and describes
phrase anchors for synchronization and narrator-beat anchors for optional
lead-ins. The script validator and readable export recognize the marker.
The mixer estimates masking from active audio windows and transients against
the dialogue and ambience at the actual time of the cue. Foreground gain
correction is capped at 6 dB and respects asset peak headroom. An automatic
lead-in is capped at 1.8 seconds and requires a whole narrator-beat start with
no overlapping preceding beat or existing scripted pause. Other timing stays
scripted. The render timeline identifies remaining masking for review.

253 focused tests passed. They cover gain correction under room tone, lead-ins
at safe anchors, phrase-anchored and unmarked cues, and a loud late transient
following masked early sounds. A temporary render with archived Chapter I
cues marked foreground added 1.40 and 1.10 seconds of space for the original
footsteps and tea tray. Both retained a review flag for residual masking.
The production MP3 hash remained unchanged and no billable API call was made.

`git diff --check` passed.

# Sustained action cues and room-tone reference

## 2026-11-15

The shared sound prompt and validator accept an `action` cue with a start,
an end, and a positive fade-out. It can use one complete sound or a naturally
repeatable asset. Playback follows the actual dialogue anchors. The optional
`min_playback_seconds` can use an existing pause or add at most two seconds
at a clean whole-beat boundary. It gives the action room before the next
beat and shifts any new cue at that boundary to the following dialogue.
Room tone can continue under the hold, including at the end of a scene.
Phrase-bounded effects end at their resolved phrase anchors. The mix timeline
flags short spans and sources that run out early.

The ambience RMS calibration reference is 3 dB higher with the existing
peak limit. All three cached Chapter I room-tone assets measured 3 dB higher
when evaluated offline. The production MP3 still matches its saved hash.
265 focused tests passed, including the sound-only stage generating an action,
the exact stop before the next line, a short nonrepeating asset, a phrase end,
and shared ambience at an end-of-scene hold. No billable API calls were made.

`git diff --check` passed.

# First live Chapter I action-cue attempt

## 2026-11-16

The approved Claude Sonnet 5.5 batch used 17,248 input and 2,706 output tokens,
worth $0.030778 at the published batch rates. It returned an identical script,
including the 12 existing cues and zero action cues. Their anchors resolved
against cached dialogue. The pipeline reused all 20 clips and rendered a verified
529.09-second MP3. All three room tones measured −35 dBFS before mastering,
3 dB higher than the preceding mix.

The shared sound-only revision prompt now asks the model to reclassify existing
cues before deciding which assets to reuse. It explicitly asks for a final pass
over retained spots. All 119 focused tests and `git diff --check` passed.
The revised prompt has a free Chapter I preview. Live validation of that prompt
requires a separate generation request.

# Radio-play action timing check audit

## 2026-11-16

### Verdict

The audio preparation CLI checks action timing against cached or newly prepared
dialogue before synthesizing effects. The sound-only revision CLI passes the
measured dialogue and cue diagnostics to the model. The changes passed 266
focused tests and a free preview of all three scenes in Chapter I of
*The Secret Adversary*.

### Findings

1. `forage/radio_play_mix.py:443` uses the mixer's anchors, scripted pauses, and
   action holds. It compares the resulting window with the target and the
   decoded or requested source length. In the Chapter I preview, the existing
   stairs cue plays for 0.88 seconds. The proposed writing clip is 3.50 seconds
   long, and the recorded dialogue leaves a 1.28-second window.
2. `forage/radio_play_audio.py:278` checks new action assets before any sound
   synthesis. Cached short cues remain available and receive a review flag.
   `tests/test_radio_play_mix.py:255` verifies that a blocked run retains
   dialogue for the next sound pass and makes zero effect requests.
3. `forage/dramatize.py:441` adds recorded timings to the sound-design request.
   The offline round trip resolved the short cue with a safe boundary hold.
   A repeated request reused the resulting cue revision. The Chapter I
   Sonnet 5.5 batch preview had 48,606 input bytes and a 6,144-token output
   limit.

Verification commands with the project virtual environment and FFmpeg on PATH

```bash
python -m pytest -q tests/test_radio_play_mix.py tests/test_dramatic_cues.py tests/test_dramatize.py tests/test_radio_play_audio.py tests/test_distribution.py tests/test_anthropic_batch.py tests/test_audiobook_reuse.py tests/test_audiobook_recovery.py tests/test_audio_timing.py
python -m forage.cli radio-play-audio secret_adversary 002 --workspace work/_repair_runs/2026-11-10-three-book-critic-refresh/editions/secret_adversary
FORAGE_DRAMATIZE_SOUND_MODEL=anthropic:claude-sonnet-5-5 python -m forage.cli dramatize-sound secret_adversary 002 --workspace work/_repair_runs/2026-11-10-three-book-critic-refresh/editions/secret_adversary --batch
git diff --check
```

### Completeness

The CLI stages are exposed and verified offline. The Chapter I script and
existing MP3 retain their recorded hashes. Live cue revision and subsequent
effect synthesis require approval.

### Structural assessment

The mixer and preflight share a sample-based timeline and report. The sound
revision owns anchor and target choices. The audio preparation stage owns
the gate on new effect requests.

### Forward impact

The check works from scene recordings and cue data across books. For new
assets it uses the requested length. The mix verifies actual decoded duration
and foreground audibility after synthesis.

# Targeted action playback audit

## 2026-11-16

### Verdict

The Chapter I stairs played for 0.88 seconds after a general sound pass
lowered the target. The sound stage now accepts a binding minimum for an
existing action cue. It validates the edited cue and checks the measured
playback against the current recordings before saving.

### Findings

1. `forage/dramatize.py:498` limits a targeted response to the named cues and
   merges them into the existing script. `tests/test_radio_play_mix.py:307`
   verifies rejection of a lower target and a valid target with an infeasible
   anchor. It also verifies an accepted cue, preservation of other cues, and
   reuse of the accepted revision.
2. A Chapter I preview at three seconds used 17,457 request bytes and a
   2,048-token output limit. An in-memory playback check confirmed a feasible
   source anchor with a 1.64-second scene-end hold and one 3.50-second
   requested asset. The chapter script and rendered MP3 retain their hashes.

### Completeness

The CLI is exposed and verified offline. The 267 focused tests and
`git diff --check` passed. Live verification requires the targeted model
batch and any new clip planned by its validated revision.

### Structural assessment

The sound stage owns cue revision and the binding target. The existing
audio preparation and mixer timing code evaluate the proposed playback.

# Chapter II radio-play render and action-duration gate

## 2026-11-16

The approved cue batch preserved all 92 spoken beats and retained eight
effects, three of which became sustained actions. Brown uses Christopher.
Audio preparation initially withheld SFX requests because the action clips
were shorter than their anchor windows even though they met their targets.
`forage/radio_play_mix.py:513` now gates new synthesis on falling short of the
playback target and continues to report shorter source clips for review.
`tests/test_radio_play_mix.py:307` covers a new asset that reaches its target
inside a longer window. The 268 focused tests and `git diff --check` passed.

The pipeline reused all seven available clips when it resumed and generated
the eight effects. The full 477.10-second MP3 decoded without errors and
matched its timeline hash. The writing, banknotes and cab play for 3, 4 and
3 seconds respectively. The mix report flags all eight effects for listening
review. The production estimate at published API rates is $0.62.

# Radio-play opening credits

## 2026-11-16

`forage/radio_play_audio.py:49` assigns the book credit to the first retained
chapter, or the first retained section if a book has no chapters. Each
section retains its heading. The 270 focused tests cover source numbering,
named sections, and skipped sections. Chapter II was rebuilt with 14 cached
clips and zero provider calls. The 473.09-second MP3 starts with “Chapter 2.
Mr. Whittington’s Offer.” It decoded successfully and matches its timeline
hash. Chapter I retains its verified title and author credit.

# Source-based sound-effect levels

## 2026-11-16

The shared prompt at `prompts/dramatize_sound_cues.md:48` ties the cue's
scripted gain to the force of the source action, material, and distance from
the listener. A gentle cue can still be marked foreground when its sound
matters to the scene. Sound-only revisions reconsider the faders while
allowing compatible clips to be reused.

`forage/radio_play_mix.py:307` uses the scripted gain when setting the
foreground audibility target. It preserves the existing lift limit and safe
lead-in rules. The mix timeline records the script gain separately from
calibration and automatic lift.
`tests/test_radio_play_mix.py:102` verifies that gentle and stronger cues both
clear the audibility check while retaining distinct levels under the same
dialogue. The 272 focused tests, free Chapter II preview, and
`git diff --check` passed.

# Sound-effect levels-only revision

## 2026-11-16

`forage/cli.py:768` exposes the levels-only sound-design mode.
`forage/dramatize.py:519` accepts a gain and a foreground decision for each
existing cue, with only a gain for ambience. The normal validator checks
the resulting script. The mode uses the shared level guidance and the
chapter's source text.

`tests/test_radio_play_audio.py:161` verifies that the stage rejects an
asset-duration change, accepts a fader revision, and reuses all clips
through the normal audio stage. The 273 focused tests and
`git diff --check` passed. The free Chapter II preview includes eight cues
and 14 reusable clips. It plans one batch with 16,139 input bytes and a
2,048-token output limit.

# Printed section breaks in radio-play mixes

## 2026-11-16

`forage/radio_play_mix.py:432` locates printed section markers through
the shared text-structure classifier and the script's source references.
The same rule supplies inter-scene gaps and pauses within a scene. Timing
preview and rendering use the same internal pause calculation.
`tests/test_radio_play_mix.py:65` verifies both placements through the
pipeline. The 293 focused tests and `git diff --check` passed.

Gatsby Chapter I was remixed after the approved recast generated three
dialogue clips and reused 26. The script digest matched the original mix.
The new MP3 decoded successfully and matched its timeline hash. The timeline
records 1.50-second gaps at both printed section breaks, at 119.54 and
974.43 seconds. Clay's first line starts at 515.89 seconds.

# Contextual speech pacing in radio-play mixes

## 2026-11-16

`forage/radio_play_mix.py:496` uses dialogue cues and recorded turn timing
to distinguish ordinary, quick and dramatic replies, interrupted turns,
and the return to narration in a new paragraph. Existing pauses count
toward the target. The shared timing code places effects with the associated
speech when an automatic pause falls on the same anchor.
`tests/test_radio_play_mix.py:69` and `tests/test_radio_play_mix.py:79`
verify context, existing silence, and cue alignment. The 298 focused tests
and `git diff --check` passed.

Gatsby Chapter I measured no gap after Tom's question or before narration
resumed. After the cached remix the same transitions measured 0.40 and
0.50 seconds. Jordan's interruption still has immediate timing. The mix
contains five question pauses and 19 narration-resumption pauses, with both
printed section breaks at 1.50 seconds. The 1165.52-second MP3 decoded
successfully and matches its manifest and timeline. No additional provider
calls were made.

# Source-grounded radio-play sound design audit

## 2026-11-16

The shared instructions in `prompts/dramatize_sound_cues.md:11` check the
audible aftermath of consequential actions, and the ambience instructions at
line 26 require a listening purpose and source support across the span.
`prompts/dramatize_sound.md:48` directs a full sound revision to inspect
omissions and reassess existing beds before clip reuse. The level-only pass
keeps its existing scope. The shared prompt is exposed in both normal
generation and revision, verified by `tests/test_dramatize.py:90`,
`tests/test_dramatic_cues.py:164`, and `tests/test_radio_play_audio.py:179`.

Gatsby Chapter II's cue plan contains an impact at 766.29 seconds. The
strongest portion of the source clip falls inside its 10 ms fade-in. The
source describes further reactions with no corresponding effects. The
ambience bed adds voices and repeating clinks across the apartment scene.
The prompt changes generalize these findings across books. The free
`dramatize-sound gatsby 002 --batch` preview covered seven scenes and
left the script and MP3 hashes intact. All 298 focused tests and
`git diff --check` passed. Live cue selection and the resulting mix remain
unverified pending authorization for the paid run.

## 2026-11-16 follow-up

The live Gatsby Chapter II revision replaced the crowd with a bed prompted
as soft air and distant traffic. Its first eight one-second RMS measurements
span only 1 dB. The mix brings this steady wash in at 392.43 seconds and
loops it through the apartment scene. The source locates the building
on a city street and describes a view from the room, which offers limited
support for audible traffic throughout the interior scene.

`prompts/dramatize_sound_cues.md:26` now asks what produces an audible
sound and what supports hearing it from the current perspective. It allows
dialogue and timed effects to carry a quiet setting and omits generic air
and hiss. The 133 dramatization and radio-play tests passed, including
`tests/test_dramatic_cues.py:167`. A Chapter II batch preview verified the
current script and MP3 hashes before and after. Another live sound revision
will show whether the model omits the bed under the new guidance.

# Radio-play audibility and boundary correction audit

## 2026-11-16

`forage/radio_play_mix.py:334` measures effect power and peak with the same
linear fade envelope used for rendering. This catches attacks that fall
inside a fade shorter than a measurement window. The pause logic at line
425 evaluates whole-beat end anchors before narration as well as whole-beat
start anchors. It preserves an existing pause and skips an overlapping or
phrase-level anchor. Final measurements use the speech timeline with the
added pauses and gain corrections. `forage/cli.py:872` reports each
remaining audibility deficit with its cue, scene and chapter timestamp.
The 300 focused tests and `git diff --check` passed.

The Gatsby Chapter II cached remix inserted a 0.50-second pause at the end
of Myrtle's line. The impact gained 4.18 dB of clearance against its target,
compared with an 8.18 dB deficit before the fix. The later reaction still
falls below its target within narration. The MP3 decoded cleanly and its
hash matched the timeline. Chapter I's production preview still requires
a cue revision for the car departure, which fits 3.04 seconds with the hold
and has a 3.50-second minimum in the current plan.
