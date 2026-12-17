"""Bounded chapter repair, dependency review, honest status and durable resume."""
import json

import pytest

from forage import full_run as fr, fidelity_closure as fc, repair_memory
from forage.artifacts import Book, read_json
from forage.llm import LLMResponse
from forage.production_state import atomic_json
from forage.publication import verify_revision
from tests.prompt_fixtures import chapter_context


def citation(document, text):
    return {'document': document, 'paragraph': 1, 'quote': text}


def finding(sid, current):
    return {'id': 'F1', 'priority': 'must_fix', 'axis': 'causality_and_setup',
            'impact': 'reader_confusion',
            'title': 'Keep the key', 'claim': 'She needs the key to open the door.',
            'evidence': [citation(sid + '.source', 'She took the key.'), citation(sid + '.revision', current)]}


def report(context, blocked=False):
    sid = context['central_chapter']
    current = context['documents'][sid + '.revision'][0]['text']
    result = {'chapter': sid, 'verdict': 'needs_repair' if blocked else 'no_material_findings',
            'coverage': [{'axis': axis} for axis in fr.AXES],
            'findings': [finding(sid, current)] if blocked else [],
            'dependencies': [{'index': i, 'evidence': []} for i, _ in enumerate(context['dependencies'])],
            'repair_checks': [{'id': g['id'], 'status': 'preserved', 'reason': 'The key is retained.',
                               'evidence': [citation(sid + '.revision', current)]}
                              for g in context['repair_memory']['requirements']]}
    evidence = [citation(sid + '.source', context['documents'][sid + '.source'][0]['text']),
                citation(sid + '.revision', current)]
    for field, previous in [('prior_finding_checks', context.get('prior_findings', [])),
                            ('history_checks', repair_memory.disputed_decisions(context['repair_memory']))]:
        result[field] = [{'id': f['id'], 'status': 'retained' if blocked else 'dismissed',
                          'reason': 'Checked the source setup and current action.',
                          'finding_ids': ['F1'] if blocked else [], 'evidence': evidence} for f in previous]
    if blocked:
        result['findings'][0]['history_ids'] = [d['id'] for d in repair_memory.disputed_decisions(context['repair_memory'])]
        result['findings'][0]['reopening_reason'] = 'The current evidence still contradicts the previous assessment.'
    return result


@pytest.fixture
def edition(tmp_path):
    source = tmp_path / 'books/sample/source.txt'
    source.parent.mkdir(parents=True)
    sources = {'001': 'She took the key. The door opened.',
               **{f'{i:03d}': f'Chapter {i} closes.' for i in range(2, 6)}}
    source.write_text('\n\n'.join(sources.values()))
    root = tmp_path / 'work/sample'
    for folder in ['chapters', 'segments', 'preservation']:
        (root / folder).mkdir(parents=True)
    book = Book('sample', source, {'title': 'Sample', 'author': 'An Author'}, root)
    plan = {'title': 'Sample', 'author': 'An Author', 'merged_groups': {},
            '_meta': {'computed': {'target_word_count': 20}},
            'segments': [{'id': sid, 'title': sid, 'diegetic_status': 'diegetic', 'signatures': [],
                          'target_word_count': len(text.split()), 'source_word_count': len(text.split())}
                         for sid, text in sources.items()]}
    atomic_json(root / 'plan.json', plan)
    for name in ['chapters.json', 'chapter_classifications.json', 'cuts.json']:
        atomic_json(root / name, {})
    (root / 'book_synopsis.md').write_text('She opened the door.')
    drafts = {**sources, '001': sources['001'].replace('took', 'lost')}
    for sid, text in sources.items():
        (root / f'chapters/{sid}.md').write_text(text)
        folder = root / 'two_pass' / sid
        folder.mkdir(parents=True)
        (folder / 'initial.md').write_text(drafts[sid])
        atomic_json(root / f'preservation/{sid}.json', {'target_words': len(text.split()), 'verbatim': [],
                    'dependencies': [{'other_evidence': 'She took the key.'}] if sid == '004' else []})
    for sid in sources:
        context, _ = fr.review_context(book, sid, drafts)
        atomic_json(root / f'fidelity/final_review/{sid}.inputs.json', context)
        atomic_json(root / f'fidelity/final_review/{sid}.json', report(context, blocked=sid == '001'))
    return book, drafts


class Provider:
    """Offline journal substitute: different requests cost once, replay is free."""
    def __init__(self, *, decision='confirmed', never_resolve=False):
        self.calls = []
        self.saved = {}
        self.decision = decision
        self.never_resolve = never_resolve

    def __call__(self, **request):
        key = json.dumps(request, sort_keys=True, default=str)
        if key in self.saved:
            return self.saved[key]
        self.calls.append(request['stage'])
        stage = request['stage']
        if stage.startswith(('fidelity:', 'fidelity_repair:')):
            context = chapter_context(request)
            sid = context['central_chapter']
            current = context['documents'][sid + '.revision'][0]['text']
            if stage.startswith('fidelity_repair:'):
                patches = []
                if self.decision == 'confirmed':
                    # A second new issue permits another real local edit, while
                    # leaving the first confirmed sentence intact.
                    old, new = ('She lost the key.', 'She took the key.') if 'lost' in current else (
                        'The door opened.', 'The door opened quietly.')
                    patches = [{'old': old, 'new': new, 'finding_ids': ['F1']}]
                value = {'adjudications': [{'id': f['id'], 'decision': self.decision,
                         'reason': 'Checked the original wording.', 'evidence': f['evidence']}
                         for f in context['candidate_findings']], 'replacements': patches}
            else:
                value = report(context, blocked=self.never_resolve and sid == '001')
                if context.get('prior_findings') and not self.never_resolve:
                    value = report(context, blocked=sid == '001' and 'lost the key' in current)
        elif stage.startswith('align'):
            value = [{'draft_para': 0, 'source_paras': [0], 'note': 'One paragraph.'}]
        elif stage.startswith('critic:book'):
            value = [{'sentence': 1, 'status': 'present', 'evidence': 'The door opened.'}]
        else:
            pytest.fail('Unexpected generation: ' + stage)
        response = LLMResponse(json.dumps(value), 'mock', 1, 1, 0, 'end_turn')
        self.saved[key] = response
        return response


def test_only_blockers_are_repaired_and_all_affected_reviews_are_refreshed(edition):
    book, drafts = edition
    provider = Provider()
    revised, label, history = fc.close_review(book, drafts, provider, 2, 'final_review', [])
    assert revised['001'] == 'She took the key. The door opened.'
    assert drafts['001'] == 'She lost the key. The door opened.'  # Frozen input.
    assert provider.calls[0] == 'critic:book:sample'
    assert provider.calls[1] == 'fidelity_repair:sample:closure_001:001'
    assert set(provider.calls[2:-1]) == {f'fidelity:sample:closure_review_001:{sid}' for sid in ['001', '002', '004']}
    assert provider.calls[-1] == 'critic:book:sample'
    assert label == 'closure_review_001'
    assert fc.blocked_chapters(book, revised, label, history) == {}
    for sid in ['003', '005']:
        for suffix in ['.json', '.inputs.json']:
            assert (book.work_dir / f'fidelity/{label}/{sid}{suffix}').read_bytes() == (
                book.work_dir / f'fidelity/final_review/{sid}{suffix}').read_bytes()
    progress = read_json(book.work_dir / fc.PROGRESS)
    assert progress['stop_reason'] == 'resolved'
    assert progress['rounds'][0]['reused'] == ['003', '005']


@pytest.mark.parametrize('limit', [0, 1, 2])
def test_round_limit_is_finite_and_unresolved_findings_remain(edition, limit):
    book, drafts = edition
    provider = Provider(never_resolve=True)
    revised, label, history = fc.close_review(book, drafts, provider, 1, 'final_review', [], max_rounds=limit)
    progress = read_json(book.work_dir / fc.PROGRESS)
    assert len(progress['rounds']) == limit
    assert progress['stop_reason'] == 'round_limit'
    assert list(fc.blocked_chapters(book, revised, label, history)) == ['001']
    assert sum(s.startswith('fidelity_repair:') for s in provider.calls) == limit


@pytest.mark.parametrize('decision', ['rejected', 'uncertain'])
def test_no_progress_stops_without_hiding_disagreement(edition, decision):
    book, drafts = edition
    provider = Provider(decision=decision)
    revised, label, history = fc.close_review(book, drafts, provider, 1, 'final_review', [], max_rounds=10)
    assert revised == drafts and label == 'closure_review_001'
    assert len(provider.calls) == 4  # Adjudication is independently reconciled even without a patch.
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'no_progress'
    assert fc.blocked_chapters(book, revised, label, history)['001']['findings'] == ['F1']
    assert repair_memory.memory(book.work_dir, '001', history, revised['001'])['decisions'][0]['decision'] == decision


def test_invalid_repair_preserves_prose_and_stops_after_bounded_corrections(edition):
    book, drafts = edition
    calls = []
    def invalid(**request):
        if request['stage'].startswith('critic:book'):
            return Provider()(**request)
        calls.append(request['stage'])
        return LLMResponse('{}', 'mock', 1, 1, 0, 'end_turn')
    revised, label, history = fc.close_review(book, drafts, invalid, 1, 'final_review', [], max_rounds=10)
    assert revised == drafts and len(calls) == 2
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'invalid_repair'
    assert fc.blocked_chapters(book, revised, label, history)


def test_interrupted_dependency_review_reuses_saved_repairs_and_reviews(edition):
    book, drafts = edition
    provider = Provider()
    def interrupted(**request):
        if request['stage'].endswith('closure_review_001:004'):
            raise fr.BudgetExceeded('Test budget exhausted')
        return provider(**request)
    with pytest.raises(fr.BudgetExceeded):
        fc.close_review(book, drafts, interrupted, 1, 'final_review', [])
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'review_incomplete'
    paid = len(provider.calls)
    revised, label, history = fc.close_review(book, drafts, provider, 1, 'final_review', [])
    assert len(provider.calls) == paid + 2  # Interrupted chapter + final whole-book check.
    assert fc.blocked_chapters(book, revised, label, history) == {}


def test_budget_failure_in_repair_records_a_resumable_stop(edition):
    book, drafts = edition
    def exhausted(**request):
        if request['stage'].startswith('critic:book'):
            return Provider()(**request)
        raise fr.BudgetExceeded('No budget remains')
    with pytest.raises(fr.BudgetExceeded):
        fc.close_review(book, drafts, exhausted, 1, 'final_review', [])
    progress = read_json(book.work_dir / fc.PROGRESS)
    assert progress['stop_reason'] == 'budget_exhausted'
    assert progress['rounds'][0]['changed'] == []
    assert progress['rounds'][0]['failures']['001']['type'] == 'BudgetExceeded'


def test_finish_separates_editorial_readiness_from_snapshot_completion(edition):
    book, drafts = edition
    provider = Provider()
    result = fr.finish(book, drafts, provider, 1, 'final_review')
    assert result['execution_status'] == 'complete' and result['status'] == 'needs_review'
    assert result['quality_blockers'] == ['unresolved_must_fix']
    manifest = verify_revision(book, result['review_revision'])
    assert manifest['stage_summary']['status'] == 'complete'
    assert manifest['stage_summary']['quality']['status'] == 'needs_review'
    updated, label, history = fc.close_review(book, drafts, provider, 1, 'final_review', [])
    final = fr.finish(book, updated, provider, 1, label, history=history)
    assert final['status'] == 'complete' and final['quality_status'] == 'ready_for_editorial_review'
    assert final['review_status'] == 'awaiting_human_review'
    assert final['closure_stop_reason'] == 'resolved'
    assert verify_revision(book, result['review_revision']) == manifest


def test_completed_edition_continues_without_planning_or_redrafting(edition):
    book, drafts = edition
    provider = Provider()
    original = fr.finish(book, drafts, provider, 1, 'final_review')
    count = len(provider.calls)
    result = fr.run_book(book, provider, 1, continue_review=True)
    assert result['status'] == 'complete'
    assert result['continued_from'] == original['review_revision']
    assert 'fidelity_repair:sample:closure_001:001' in provider.calls[count:]
    assert all(not c.startswith(('summarize', 'target_revision')) for c in provider.calls)
    count = len(provider.calls)
    assert fr.run_book(book, provider, 1) == result
    assert len(provider.calls) == count


def test_continuation_can_refresh_every_chapter_before_any_repairs(edition):
    book, drafts = edition
    provider = Provider()
    original = fr.finish(book, drafts, provider, 1, 'final_review')
    baseline = {p: p.read_bytes() for p in (book.work_dir / 'fidelity/final_review').iterdir()}
    count = len(provider.calls)
    result = fr.run_book(book, provider, 1, continue_review=True, refresh_reviews=True, max_review_rounds=1)
    calls = provider.calls[count:]
    assert calls[:len(drafts)] == [f'fidelity:sample:closure_refresh_001:{sid}' for sid in sorted(drafts)]
    assert calls[len(drafts)] == 'critic:book:sample'
    assert 'fidelity_repair:sample:closure_001:001' in calls
    assert result['status'] == 'complete' and result['continued_from'] == original['review_revision']
    assert not any(c.startswith(('summarize:', 'target_revision:')) for c in calls)
    assert all(p.read_bytes() == saved for p, saved in baseline.items())
    record = read_json(book.work_dir / 'review_continuation.json')
    assert record['refresh_reviews'] is True and record['status'] == 'complete'
    verify_revision(book, original['review_revision'])
    verify_revision(book, result['review_revision'])


def test_interrupted_refresh_replays_and_cannot_change_scope(edition):
    book, drafts = edition
    provider = Provider()
    original = fr.finish(book, drafts, provider, 1, 'final_review')
    def interrupted(**request):
        if request['stage'] == 'fidelity:sample:closure_refresh_001:004':
            raise fr.BudgetExceeded('Interrupted chapter refresh')
        return provider(**request)
    with pytest.raises(fr.BudgetExceeded, match='Interrupted chapter refresh'):
        fr.run_book(book, interrupted, 1, continue_review=True, refresh_reviews=True)
    assert read_json(book.work_dir / 'full_run_result.json') == original
    for sid, text in drafts.items():
        assert (book.work_dir / f'segments/{sid}.md').read_text().strip() == text
    with pytest.raises(ValueError, match='review refresh changed'):
        fr.run_book(book, lambda **kw: pytest.fail('Generated after scope change'), 1, continue_review=True)
    count = len(provider.calls)
    result = fr.run_book(book, provider, 1, continue_review=True, refresh_reviews=True)
    assert result['status'] == 'complete'
    refreshed = [s for s in provider.calls[count:] if ':closure_refresh_' in s]
    assert refreshed == ['fidelity:sample:closure_refresh_001:004']


def test_review_refresh_requires_explicit_continuation_before_generation(edition, tmp_path):
    book, _ = edition
    with pytest.raises(ValueError, match='requires continue_review'):
        fr.run_book(book, lambda **kw: pytest.fail('Unexpected generation'), 1, refresh_reviews=True)
    with pytest.raises(ValueError, match='requires continue_review'):
        fr.run(tmp_path, refresh_reviews=True)
    assert not (book.work_dir / 'review_continuation.json').exists()


@pytest.mark.parametrize('edit', ['source', 'plan', 'draft', 'preservation', 'initial', 'active_preservation'])
def test_continuation_refuses_local_edits_before_generation(edition, edit):
    book, drafts = edition
    provider = Provider()
    fr.finish(book, drafts, provider, 1, 'final_review')
    path = {'source': book.source_path, 'plan': book.work_dir / 'plan.json',
            'draft': book.work_dir / 'segments/001.md',
            'initial': book.work_dir / 'two_pass/001/initial.md',
            'preservation': book.work_dir / 'preservation/001.json',
            'active_preservation': book.work_dir / 'preservation/001.json'}[edit]
    if edit == 'active_preservation':
        # Active continuation freezes preservation inputs as well as source.
        def stop(**request):
            raise fr.BudgetExceeded('pause')
        with pytest.raises(fr.BudgetExceeded):
            fr.run_book(book, stop, 1, continue_review=True)
    if edit.endswith('preservation'):
        changed = read_json(path)
        changed['target_words'] += 1
        atomic_json(path, changed)
    else:
        path.write_text(path.read_text() + '\nchanged')
    with pytest.raises((ValueError, json.JSONDecodeError)):
        fr.run_book(book, lambda **kw: pytest.fail('Paid generation after local edit'), 1, continue_review=True)


def test_continuation_rejects_rewritten_repair_history(edition):
    book, drafts = edition
    provider = Provider()
    updated, label, history = fc.close_review(book, drafts, provider, 1, 'final_review', [])
    fr.finish(book, updated, provider, 1, label, history=history)
    path = book.work_dir / 'repairs/closure_001/001.json'
    changed = read_json(path)
    changed['adjudications'][0]['reason'] = 'A locally rewritten decision.'
    atomic_json(path, changed)
    with pytest.raises(ValueError, match='Repair history changed'):
        fr.run_book(book, lambda **kw: pytest.fail('Generated from rewritten history'), 1, continue_review=True)


@pytest.mark.parametrize('refresh_reviews', [False, True])
def test_continuation_recovers_after_result_commit_before_record_commit(edition, monkeypatch, refresh_reviews):
    book, drafts = edition
    provider = Provider()
    fr.finish(book, drafts, provider, 1, 'final_review')
    original_write = fc.atomic_json
    def crash(path, data):
        if path.name == 'review_continuation.json' and data['status'] == 'complete':
            raise OSError('Simulated crash after final result')
        return original_write(path, data)
    monkeypatch.setattr(fc, 'atomic_json', crash)
    with pytest.raises(OSError, match='Simulated'):
        fr.run_book(book, provider, 1, continue_review=True, refresh_reviews=refresh_reviews)
    count = len(provider.calls)
    monkeypatch.setattr(fc, 'atomic_json', original_write)
    result = fr.run_book(book, provider, 1, continue_review=True, refresh_reviews=refresh_reviews)
    assert result['status'] == 'complete' and len(provider.calls) == count
    assert read_json(book.work_dir / 'review_continuation.json')['status'] == 'complete'


@pytest.mark.parametrize('refresh_reviews', [False, True])
def test_continuation_recovers_after_installing_text_but_before_snapshot(edition, monkeypatch, refresh_reviews):
    book, drafts = edition
    provider = Provider()
    original = fr.finish(book, drafts, provider, 1, 'final_review')
    original_checks = fr.final_checks
    def interrupted(*args, **kwargs):
        original_checks(*args, **kwargs)
        raise OSError('Interrupted after installing revised chapters')
    monkeypatch.setattr(fr, 'final_checks', interrupted)
    with pytest.raises(OSError, match='Interrupted'):
        fr.run_book(book, provider, 1, continue_review=True, refresh_reviews=refresh_reviews)
    assert (book.work_dir / 'segments/001.md').read_text().strip() != drafts['001']
    assert read_json(book.work_dir / 'full_run_result.json')['review_revision'] == original['review_revision']
    # A second interruption during replay resets round progress but must not
    # forget that the previous finish legitimately installed the repaired text.
    def interrupted_again(**request):
        raise OSError('Interrupted while replaying saved repairs')
    monkeypatch.setattr(fr, 'final_checks', original_checks)
    # Parallel refresh aggregates worker I/O errors; ordinary book review is sequential.
    error_type = RuntimeError if refresh_reviews else OSError
    with pytest.raises(error_type, match='Interrupted while replaying'):
        fr.run_book(book, interrupted_again, 1, continue_review=True, refresh_reviews=refresh_reviews)
    calls = list(provider.calls)
    result = fr.run_book(book, provider, 1, continue_review=True, refresh_reviews=refresh_reviews)
    assert result['status'] == 'complete'
    assert [s for s in provider.calls[len(calls):] if s.startswith('fidelity')] == []


def test_active_continuation_refuses_human_edit_after_interruption(edition):
    book, drafts = edition
    provider = Provider()
    fr.finish(book, drafts, provider, 1, 'final_review')
    def interrupted(**request):
        if request['stage'].startswith('critic:book'):
            raise OSError('Interrupted during finish')
        return provider(**request)
    with pytest.raises(OSError):
        fr.run_book(book, interrupted, 1, continue_review=True)
    chapter = book.work_dir / 'segments/001.md'
    chapter.write_text('A new human-written sentence.')
    with pytest.raises(ValueError, match='edited outside'):
        fr.run_book(book, lambda **kw: pytest.fail('Generated after human edit'), 1, continue_review=True)
    assert chapter.read_text() == 'A new human-written sentence.'


@pytest.mark.parametrize('field,value', [('book_critic', 'hold'), ('missing_protected', 1),
    ('unresolved_must_fix', 1), ('unclassified_findings', 1), ('repair_regressions', 1), ('uncertain_repairs', 1), ('words', 11)])
def test_readiness_never_hides_a_quality_blocker(field, value):
    quality = {'book_critic': 'ship', 'words': 10, 'target_words': 10, 'chapters': 1, 'exact_target_chapters': 1}
    result = fc.readiness({**quality, field: value})
    assert result['status'] == result['quality_status'] == 'needs_review'
    assert result['execution_status'] == 'complete'


def test_cli_has_distinct_needs_review_exit(monkeypatch, tmp_path):
    import sys
    monkeypatch.setattr(sys, 'argv', ['full_run', 'run', '--output', str(tmp_path)])
    monkeypatch.setattr(fr, 'run', lambda *args, **kwargs: {'status': 'needs_review'})
    with pytest.raises(SystemExit) as exc:
        fr.main()
    assert exc.value.code == 2


def test_cli_exposes_review_refresh_and_rejects_missing_continuation(monkeypatch, tmp_path):
    import sys
    calls = []
    monkeypatch.setattr(fr, 'run', lambda *args, **kwargs: calls.append(kwargs) or {'status': 'complete'})
    args = ['full_run', 'run', '--output', str(tmp_path), '--refresh-reviews']
    monkeypatch.setattr(sys, 'argv', args)
    with pytest.raises(SystemExit) as exc:
        fr.main()
    assert exc.value.code == 2 and calls == []
    monkeypatch.setattr(sys, 'argv', args + ['--continue-review'])
    fr.main()
    assert calls[0]['refresh_reviews'] is True and calls[0]['continue_review'] is True


@pytest.mark.parametrize('chapter_cache', [False, True])
def test_run_records_budget_exhaustion_as_incomplete_needing_review(tmp_path, monkeypatch, chapter_cache):
    atomic_json(tmp_path / 'run.json', {'books': ['sample']})
    monkeypatch.setattr(fr, 'Journal', lambda *a, **k: type('Journal', (), {
        'batch': False, 'cache_context': chapter_cache, 'totals': lambda self: {}})())
    monkeypatch.setattr(fr, 'load_book', lambda *a, **k: object())
    def exhausted(*args, **kwargs):
        raise fr.BudgetExceeded('Limit reached')
    monkeypatch.setattr(fr, 'run_book', exhausted)
    result = fr.run(tmp_path)
    assert result['status'] == 'needs_review' and not result['errors']
    assert result['results']['sample']['execution_status'] == 'budget_exhausted'
    assert result['chapter_cache'] is chapter_cache
