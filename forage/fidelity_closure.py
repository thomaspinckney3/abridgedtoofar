"""Bounded, chapter-local closure of material fidelity findings.

Every round reads a frozen edition. Unchanged reviews are reusable only when
none of the revised documents they read has changed. Provider journals remain
responsible for paid-request reuse; this module records editorial progress.
"""
from __future__ import annotations

import shutil
import threading

from .artifacts import read_json
from .production_state import atomic_json, digest, inventory, verify_inventory, sha256_file
from . import book_feedback, repair_memory
from .finding_policy import is_blocking, needs_assessment

PROGRESS = 'fidelity_closure.json'


def chapter_blockers(book, sid, drafts, label, history):
    report = read_json(book.work_dir / 'fidelity' / label / f'{sid}.json')
    memory = repair_memory.memory(book.work_dir, sid, history, drafts[sid])
    return {
        'findings': [f['id'] for f in report['findings'] if is_blocking(f)],
        'unclassified_findings': [f['id'] for f in report['findings'] if needs_assessment(f)],
        'regressions': memory['missing_requirements'],
        'repair_checks': repair_memory.unresolved_checks(report, memory['requirements']),
    }


def blocked_chapters(book, drafts, label, history):
    return {sid: blockers for sid in drafts
            if any((blockers := chapter_blockers(book, sid, drafts, label, history)).values())}


def affected_reviews(book, ids, label, changed):
    affected = set(changed)
    for sid in ids:
        context = read_json(book.work_dir / 'fidelity' / label / f'{sid}.inputs.json')
        if any(f'{partner}.revision' in context['documents'] for partner in changed):
            affected.add(sid)
    return affected


def _copy_review(book, sid, old_label, new_label):
    destination = book.work_dir / 'fidelity' / new_label
    destination.mkdir(parents=True, exist_ok=True)
    for suffix in ('.json', '.inputs.json'):
        shutil.copy2(book.work_dir / 'fidelity' / old_label / (sid + suffix), destination / (sid + suffix))


def close_review(book, drafts, generate, workers, label, history, *, max_rounds=2, start_round=1,
                 previous_book_review=None):
    from .full_run import parallel, repair, review, BudgetExceeded, ValidationFailure

    if type(max_rounds) is not int or not 0 <= max_rounds <= 10:
        raise ValueError('max_review_rounds must be an integer from 0 to 10')
    history = list(history)
    progress = {'version': 1, 'max_rounds': max_rounds, 'base_review': label,
                'rounds': [], 'stop_reason': None, 'final_review': label}

    def save(reason=None):
        progress.update(stop_reason=reason, final_review=label,
                        repair_phases=history, draft_hashes={sid: digest(text) for sid, text in drafts.items()})
        atomic_json(book.work_dir / PROGRESS, progress)

    book_report = previous_book_review
    last_attempt = None
    # Old lower-priority reports cannot certify the absence of material defects.
    # Refresh them once with the existing critic, using a frozen draft and a new
    # label. Journals bound and replay these calls; historical reports stay intact.
    legacy = [sid for sid in drafts if any(needs_assessment(f) for f in
              read_json(book.work_dir / 'fidelity' / label / f'{sid}.json')['findings'])]
    if legacy:
        refreshed = f'closure_impact_{start_round:03d}'
        progress['impact_reassessment'] = {'chapters': legacy, 'label': refreshed}
        save('classifying_legacy_findings')
        try:
            parallel(legacy, lambda sid: review(book, sid, drafts, generate, refreshed, history=history,
                     prior_review_label=label),
                     workers, on_interrupt=getattr(generate, 'interrupt', None))
            for sid in drafts:
                if sid not in legacy:
                    _copy_review(book, sid, label, refreshed)
        except Exception:
            save('impact_review_incomplete')
            raise
        label = refreshed
    # Assess before selecting repairs, and after the last allowed round. The
    # final assessment can expose blockers but cannot spend another repair round.
    for number in range(start_round, start_round + max_rounds + 1):
        save('book_reviewing')
        try:
            book_report = book_feedback.assess(book, drafts, generate, f'closure_book_{number:03d}', book_report,
                                               history=history, review_label=label)
        except Exception:
            save('book_review_incomplete')
            raise
        label, unroutable = book_feedback.route(book, drafts, label, book_report,
                                               f'closure_input_{number:03d}', history)
        progress['book_verdict'] = book_report['verdict']
        progress['unroutable_book_findings'] = unroutable
        blockers = blocked_chapters(book, drafts, label, history)
        if not blockers:
            save('resolved' if book_report['verdict'] == 'ship' else 'book_review_blocked')
            return drafts, label, history
        # Rejections and context requests can make progress without changing
        # prose. Reconcile them once, then refuse an identical repair attempt.
        attempt = digest({sid: {
            'documents': read_json(book.work_dir / f'fidelity/{label}/{sid}.inputs.json')['documents'],
            'findings': sorted((f['axis'], f.get('claim', ''), f.get('minimal_repair', ''),
                               sorted(r.get('claim', '') for r in f.get('related_findings', [])),
                               sorted((e['document'], e['paragraph'], e['quote'])
                                                for e in f['evidence']))
                               for f in read_json(book.work_dir / f'fidelity/{label}/{sid}.json')['findings']
                               if is_blocking(f)),
            'regressions': blockers[sid]['regressions'], 'repair_checks': blockers[sid]['repair_checks']}
            for sid in blockers})
        if attempt == last_attempt:
            save('no_progress')
            return drafts, label, history
        if number == start_round + max_rounds:
            save('round_limit')
            return drafts, label, history
        last_attempt = attempt
        phase, next_label = f'closure_{number:03d}', f'closure_review_{number:03d}'
        before = dict(drafts)
        changes, failures = {}, {}
        lock = threading.Lock()
        round_record = {'phase': phase, 'input_review': label, 'selected': sorted(blockers),
                        'blockers': blockers, 'failures': failures}
        progress['rounds'].append(round_record)
        save('repairing')

        def repair_one(sid):
            try:
                result = repair(book, sid, before, generate, label, history=history,
                                phase=phase, blocking_only=True)
                with lock:
                    changes[sid] = result
            except (ValidationFailure, BudgetExceeded) as exc:
                with lock:
                    failures[sid] = {'type': type(exc).__name__, 'reason': str(exc)}

        parallel(sorted(blockers), repair_one, workers, on_interrupt=getattr(generate, 'interrupt', None))
        drafts = {**before, **changes}
        history.append((phase, label))
        changed = {sid for sid in changes if drafts[sid] != before[sid]}
        round_record['changed'] = sorted(changed)
        if any(f['type'] == 'BudgetExceeded' for f in failures.values()):
            save('budget_exhausted')
            raise BudgetExceeded('Review closure reached the run budget; validated repairs are checkpointed')
        if not changes:
            save('invalid_repair')
            return drafts, label, history
        # Reconcile new adjudications as well as all forward/reverse dependencies.
        affected = affected_reviews(book, drafts, label, changed) | set(changes)
        round_record['reviewed'] = sorted(affected)
        round_record['reused'] = sorted(set(drafts) - affected)
        save('reviewing')
        for sid in set(drafts) - affected:
            _copy_review(book, sid, label, next_label)
        try:
            parallel(sorted(affected), lambda sid: review(book, sid, drafts, generate, next_label,
                        history=history, prior_review_label=label), workers,
                     on_interrupt=getattr(generate, 'interrupt', None))
        except Exception:
            save('review_incomplete')
            raise
        label = next_label
        save()


def readiness(quality):
    """Execution completion never suppresses a material quality blocker."""
    blockers = []
    for key in ('unresolved_must_fix', 'unclassified_findings', 'missing_protected',
                'repair_regressions', 'uncertain_repairs'):
        if quality.get(key):
            blockers.append(key)
    if quality.get('book_critic', 'hold') != 'ship':
        blockers.append('book_critic')
    if 'historical_fidelity' in quality:
        blockers.append('fidelity_review_outdated')
    if quality.get('words') != quality.get('target_words') or (
            quality.get('exact_target_chapters') != quality.get('chapters')):
        blockers.append('word_targets')
    return {'quality_status': 'needs_review' if blockers else 'ready_for_editorial_review',
            'quality_blockers': blockers,
            'status': 'needs_review' if blockers else 'complete', 'execution_status': 'complete'}


def _continuation_inputs(book, label, history, ids):
    paths = ['plan.json', 'book_synopsis.md', 'chapters.json', 'chapter_classifications.json', 'cuts.json']
    paths += [p.relative_to(book.work_dir).as_posix() for p in (book.work_dir / 'chapters').glob('*.md')]
    for sid in ids:
        paths += [f'preservation/{sid}.json', f'two_pass/{sid}/initial.md', f'fidelity/{label}/{sid}.json',
                  f'fidelity/{label}/{sid}.inputs.json']
        for phase, fallback in history:
            repair_path = book.work_dir / 'repairs' / phase / f'{sid}.json'
            if repair_path.exists():
                repair = read_json(repair_path)
                paths += [f'repairs/{phase}/{sid}.json', f'repairs/{phase}/{sid}.md']
                if repair.get('adjudications') or repair.get('replacements'):
                    reviewed = repair.get('review_label', fallback)
                    paths += [f'fidelity/{reviewed}/{sid}.json', f'fidelity/{reviewed}/{sid}.inputs.json']
    return inventory(book.work_dir, sorted(set(paths)))


def _baseline_history(book, snapshot, drafts, label):
    """Bind mutable generation inputs to the already verified review edition."""
    from .full_run import review_context
    from .pipeline_review import build_package, FILENAME

    history = repair_memory.phases(book.work_dir)
    published = read_json(snapshot / FILENAME)
    if build_package(book, label, phases=history,
                     include_typography=published.get('typography_version') == 1) != published:
        raise ValueError('Repair history changed since the published review edition')
    for sid in drafts:
        recorded = read_json(book.work_dir / f'fidelity/{label}/{sid}.inputs.json')
        current, _ = review_context(book, sid, drafts, history, evidence_documents=recorded['documents'])
        if any(recorded[key] != current[key] for key in ('preservation_plan', 'documents')):
            raise ValueError(f'Chapter {sid} review inputs changed since the completed edition')
    return history


def continue_review(book, result, state, generate, workers, max_rounds, *, refresh_reviews=False):
    """Resume a verified edition without replaying planning or initial drafting."""
    from .full_run import finish, parallel, review
    from .publication import verify_revision
    from .production_origin import FullRunOrigin

    if state.get('full_run_origin'):
        raise ValueError('This edition has entered reviewer-feedback processing; continue through that workflow')
    record_path = book.work_dir / 'review_continuation.json'
    record = read_json(record_path) if record_path.exists() else {}
    manifest = verify_revision(book, result['review_revision'])
    snapshot = book.work_dir / 'publications' / result['review_revision']
    ids = [p['path'].split('/')[1][:-3] for p in manifest['outputs']
           if p['path'].startswith('segments/') and p['path'].endswith('.md')]
    drafts = {sid: (snapshot / 'segments' / f'{sid}.md').read_text().strip() for sid in ids}
    if record.get('status') != 'running':
        FullRunOrigin(book, result['review_revision'])  # Source and preparation provenance.
        if not verify_inventory(book.work_dir, manifest['outputs']):
            raise ValueError('Review edition changed locally; reconcile edits before continuing automated repairs')
        history = _baseline_history(book, snapshot, drafts, result['final_review_label'])
        # The final book assessment can create input reports without spending a
        # repair round. Reserve those labels too, so a later continuation never
        # overwrites its baseline or an earlier assessment.
        used_rounds = [int(p.rsplit('_', 1)[1]) for p, _ in history if p.startswith('closure_')]
        used_rounds += [int(p.stem.rsplit('_', 1)[1]) for p in (book.work_dir / 'book_reviews').glob('closure_book_*.json')
                        if p.stem.rsplit('_', 1)[1].isdigit()]
        start = 1 + max(used_rounds or [0])
        record = {'version': 1, 'status': 'running', 'baseline_revision': result['review_revision'],
                  'review_label': result['final_review_label'], 'history': history,
                  'start_round': start, 'max_rounds': max_rounds,
                  'refresh_reviews': refresh_reviews,
                  'source_hash': sha256_file(book.source_path), 'metadata_hash': digest(book.metadata),
                  'inputs': _continuation_inputs(book, result['final_review_label'], history, ids)}
        atomic_json(record_path, record)
    if (record['max_rounds'] != max_rounds or record.get('refresh_reviews', False) != refresh_reviews
            or record['source_hash'] != sha256_file(book.source_path)
            or record['metadata_hash'] != digest(book.metadata)
            or not verify_inventory(book.work_dir, record['inputs'])):
        raise ValueError('Continuation inputs, round limit or review refresh changed; restore the recorded edition before resuming')
    if record['baseline_revision'] != result['review_revision']:
        # finish commits the result before this small bookkeeping update. A
        # crash between those writes must not start another paid repair loop.
        if (manifest['stage_summary']['quality'].get('continued_from') != record['baseline_revision']
                or not verify_inventory(book.work_dir, manifest['outputs'])):
            raise ValueError('Continuation result does not match the recorded baseline')
        record.update(status='complete', result_revision=result['review_revision'])
        atomic_json(record_path, record)
        return {**result, **readiness(result)}
    # Keep the allowed installed edition in the continuation record: replaying
    # a round rewrites progress from its baseline before reaching finish again.
    installed = record.get('final_draft_hashes', {})
    for sid, text in drafts.items():
        current = (book.work_dir / 'segments' / f'{sid}.md').read_text().strip()
        if digest(current) not in {digest(text), installed.get(sid)}:
            raise ValueError(f'Chapter {sid} was edited outside this continuation; preserve and reconcile the edit')
    label = record['review_label']
    if refresh_reviews:
        label = f"closure_refresh_{record['start_round']:03d}"
        parallel(sorted(drafts), lambda sid: review(book, sid, drafts, generate, label,
                    history=record['history'], prior_review_label=record['review_label']), workers,
                 on_interrupt=getattr(generate, 'interrupt', None))
    drafts, label, history = close_review(book, drafts, generate, workers, label,
                                         record['history'], max_rounds=max_rounds, start_round=record['start_round'],
                                         previous_book_review=read_json(snapshot / 'book_critic.json'))
    record['final_draft_hashes'] = {sid: digest(text) for sid, text in drafts.items()}
    atomic_json(record_path, record)
    updated = finish(book, drafts, generate, workers, label, history=history,
                     continued_from=record['baseline_revision'])
    record.update(status='complete', result_revision=updated['review_revision'])
    atomic_json(record_path, record)
    return updated
