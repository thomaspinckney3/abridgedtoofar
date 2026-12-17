"""Cross-chapter evidence, routing objections, and durable disputed decisions."""
import json

import pytest

from forage import fidelity_closure as fc, full_run as fr, repair_memory as rm
from forage.artifacts import Book, read_json
from forage.llm import LLMResponse
from forage.production_state import atomic_json
from tests.test_fidelity_closure import citation, edition, report
from tests.prompt_fixtures import chapter_context


def response(value):
    return LLMResponse(json.dumps(value), 'mock', 1, 1, 0, 'end_turn')


def context_for(request):
    return chapter_context(request)


@pytest.mark.parametrize('corrected', [False, True])
@pytest.mark.parametrize('blocking_only', [False, True])
def test_identity_repair_uses_bounded_correction_before_recording_a_fix(edition, corrected, blocking_only):
    book, drafts = edition
    before = drafts['001']
    calls = []

    def generate(**request):
        calls.append(request['stage'])
        context = context_for(request)
        assert not (book.work_dir / 'repairs/closure_001/001.json').exists()
        if len(calls) == 2:
            assert 'must change the current draft text' in request['prompt']
        after = before.replace('lost', 'took') if corrected and len(calls) == 2 else before
        return response({'adjudications': [{'id': 'F1', 'decision': 'confirmed',
            'reason': 'Restore the source action.', 'evidence': context['candidate_findings'][0]['evidence']}],
            'replacements': [{'old': before, 'new': after, 'finding_ids': ['F1']}]})

    if corrected:
        revised = fr.repair(book, '001', drafts, generate, 'final_review',
                            phase='closure_001', blocking_only=blocking_only)
        assert revised == before.replace('lost', 'took')
        memory = rm.memory(book.work_dir, '001', [('closure_001', 'final_review')], revised)
        assert memory['requirements'][0]['changes']
        assert memory['missing_requirements'] == []
    else:
        with pytest.raises(fr.ValidationFailure, match='must change'):
            fr.repair(book, '001', drafts, generate, 'final_review',
                      phase='closure_001', blocking_only=blocking_only)
        assert not (book.work_dir / 'repairs/closure_001/001.json').exists()
        assert not (book.work_dir / 'repairs/closure_001/001.md').exists()
    assert len(calls) == 2 and calls[1] == calls[0] + ':corrected'
    assert drafts['001'] == before


def test_chronology_objection_retargets_the_same_pipeline_without_editing_early_chapter(tmp_path):
    sources = {'001': 'In 1892 he distrusted the bankers. Even dead men allow themselves a few narrow prejudices.',
               '002': 'In 1893 he accepted the gold standard and the capitalist settlement.',
               '003': 'He traveled in 1895.', '004': 'He reflected in 1900.',
               '005': 'In 1905, as one of their earliest victims, he had learned submission and silence.'}
    bridge = 'He had accepted the capitalist settlement in 1893.'
    root = tmp_path / 'work/sample'
    (root / 'chapters').mkdir(parents=True)
    book = Book('sample', root / 'chapters/001.md', {'title': 'Chronology case'}, root)
    atomic_json(root / 'plan.json', {'segments': [
        {'id': sid, 'title': sid, 'diegetic_status': 'diegetic', 'target_word_count': 0 if sid == '002' else 20,
         'skipped': sid == '002'} for sid in sources]})
    (root / 'book_synopsis.md').write_text('He accepted the capitalist settlement.')
    drafts = {sid: text for sid, text in sources.items() if sid != '002'}
    for sid, text in sources.items():
        (root / f'chapters/{sid}.md').write_text(text)
        if sid in drafts:
            (root / f'two_pass/{sid}').mkdir(parents=True)
            (root / f'two_pass/{sid}/initial.md').write_text(text)
            atomic_json(root / f'preservation/{sid}.json', {'target_words': 20, 'dependencies': [],
                'verbatim': [{'id': 'ending', 'text': 'Even dead men allow themselves a few narrow prejudices.'}]
                if sid == '001' else []})
    for sid in drafts:
        context, _ = fr.review_context(book, sid, drafts)
        atomic_json(root / f'fidelity/final_review/{sid}.json', report(context))
        atomic_json(root / f'fidelity/final_review/{sid}.inputs.json', context)
    assert '005.revision' not in read_json(root / 'fidelity/final_review/001.inputs.json')['documents']
    calls, book_calls = [], []

    def generate(**request):
        stage = request['stage']
        calls.append(stage)
        if stage.startswith('critic:book'):
            book_calls.append(request['prompt'])
            current = request['prompt'].rsplit('# Abridgment\n', 1)[-1]
            target = '001' if len(book_calls) == 1 else '005'
            row = {'sentence': 1, 'status': 'planned_omission', 'omitted_segment_ids': ['002'],
                   'omission_source_evidence': [{'segment_id': '002', 'quote': sources['002']}],
                   'omission_assessment': 'breaks_continuity', 'note': 'The later submission needs its setup.',
                   'context_evidence': [{'chapter': '005', 'quote': sources['005']}],
                   'repair_targets': [{'chapter': target, 'quote': sources[target], 'repair': 'Explain the earlier acceptance.'}]}
            if len(book_calls) > 1:
                assert '1893 cannot be inserted into 1892' in request['prompt']
                assert '"suggested_targets": [{"chapter": "005"' in request['prompt']
            if bridge in current:
                row.update(omission_assessment='coherent', repair_targets=[], retained_evidence=[bridge],
                           resolution_reason='The later chapter now supplies the retrospective setup.')
            return response([row])
        context = context_for(request)
        sid = context['central_chapter']
        if stage.startswith('fidelity:'):
            return response(report(context))
        assert stage.startswith('fidelity_repair:')
        assert '002.source' in context['documents'] and '005.revision' in context['documents']
        evidence = [citation('002.source', sources['002']), citation(sid + '.revision', drafts[sid])]
        if sid == '001':
            return response({'adjudications': [{'id': 'B1', 'decision': 'uncertain',
                'reason': '1893 cannot be inserted into 1892 without distorting the protected ending.',
                'evidence': evidence, 'routing_feedback': {
                    'reason': 'Supply a retrospective gloss at the actual dependent passage.',
                    'context_documents': ['005.source', '005.revision'],
                    'suggested_targets': [{'chapter': '005', 'quote': sources['005'], 'repair': 'Restore the earlier acceptance here.'}]}}],
                'replacements': []})
        assert sid == '005'
        return response({'adjudications': [{'id': 'B1', 'decision': 'confirmed',
                        'reason': 'The later retrospective location preserves chronology.', 'evidence': evidence}],
                         'replacements': [{'old': drafts['005'], 'new': bridge + ' ' + drafts['005'], 'finding_ids': ['B1']}]})

    revised, label, history = fc.close_review(book, drafts, generate, 1, 'final_review', [], max_rounds=2)
    assert revised['001'] == drafts['001']
    assert revised['005'] == bridge + ' ' + drafts['005']
    assert {sid for sid in drafts if revised[sid] != drafts[sid]} == {'005'}
    progress = read_json(root / fc.PROGRESS)
    assert progress['stop_reason'] == 'resolved'
    assert [r['selected'] for r in progress['rounds']] == [['001'], ['005']]
    assert progress['rounds'][0]['changed'] == []
    assert len(book_calls) == 3
    assert len([c for c in calls if c.startswith('fidelity_repair:')]) == 2
    assert rm.memory(root, '001', history, revised['001'])['decisions'][0]['decision'] == 'uncertain'
    assert fc.blocked_chapters(book, revised, label, history) == {}


def test_requested_remote_context_reaches_next_review_before_any_new_patch(edition):
    book, drafts = edition
    context, _ = fr.review_context(book, '001', drafts)
    assert '005.revision' not in context['documents']
    def generate(**request):
        if request['stage'].startswith('critic:book'):
            return response([{'sentence': 1, 'status': 'present'}])
        context = context_for(request)
        if request['stage'].startswith('fidelity_repair:'):
            return response({'adjudications': [{'id': 'F1', 'decision': 'uncertain',
                'reason': 'Need the distant retained setup to decide.', 'evidence': context['candidate_findings'][0]['evidence'],
                'routing_feedback': {'reason': 'Inspect distant context.', 'context_documents': ['005.revision']}}],
                'replacements': []})
        assert '005.revision' in context['documents'] and '005.source' in context['documents']
        return response(report(context))
    revised, label, history = fc.close_review(book, drafts, generate, 1, 'final_review', [], max_rounds=1)
    assert revised == drafts
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'resolved'
    saved = read_json(book.work_dir / f'fidelity/{label}/001.json')
    assert saved['history_checks'][0]['status'] == 'dismissed'
    assert rm.memory(book.work_dir, '001', history, drafts['001'])['decisions'][0]['routing_feedback']


@pytest.mark.parametrize('document', ['999.source', '005.initial', '../secret.source', 'book.synopsis'])
def test_unknown_context_request_fails_bounded_validation_without_mutation(edition, document):
    book, drafts = edition
    calls = []
    def generate(**request):
        calls.append(request['stage'])
        context = context_for(request)
        return response({'adjudications': [{'id': 'F1', 'decision': 'uncertain', 'reason': 'Need context.',
            'evidence': context['candidate_findings'][0]['evidence'],
            'routing_feedback': {'reason': 'Need context.', 'context_documents': [document]}}], 'replacements': []})
    with pytest.raises(fr.ValidationFailure, match='unknown source or retained revision'):
        fr.repair(book, '001', drafts, generate, 'final_review', blocking_only=True)
    assert len(calls) == 2
    assert not (book.work_dir / 'repairs/final_review/001.md').exists()


def test_rejected_claim_cannot_be_laundered_through_a_new_finding_id(edition):
    book, drafts = edition
    original = read_json(book.work_dir / 'fidelity/final_review/001.json')['findings'][0]
    def reject(**request):
        return response({'adjudications': [{'id': 'F1', 'decision': 'rejected',
            'reason': 'Counterevidence preserves the setup.', 'evidence': original['evidence']}], 'replacements': []})
    fr.repair(book, '001', drafts, reject, 'final_review', phase='closure_001', blocking_only=True)
    context, documents = fr.review_context(book, '001', drafts, [('closure_001', 'final_review')])
    value = report(context)
    # Even explicitly marking the rejection dismissed cannot conceal the exact
    # same claim among new findings under a different ID.
    value['findings'] = [{**original, 'id': 'F9'}]
    with pytest.raises(ValueError, match='recurring claim'):
        fr.validate_review(value, '001', documents, 0, context['repair_memory'])
    value['findings'][0].update(history_ids=['closure_001:F1'], reopening_reason='New evidence in changed context.')
    value['history_checks'][0].update(status='retained', finding_ids=['F9'])
    assert fr.validate_review(value, '001', documents, 0, context['repair_memory'])['findings'][0]['id'] == 'F9'


@pytest.mark.parametrize('change, message', [
    ('missing', 'every rejected or uncertain'),
    ('duplicate', 'every rejected or uncertain'),
    ('invented', 'does not match'),
    ('source_only', 'current source and revision'),
    ('contradictory_links', 'must agree'),
])
def test_disposition_requires_complete_current_evidence_and_consistent_links(change, message):
    from tests.test_repair_memory import review_fixture
    value, docs, memory = review_fixture()
    value['findings'][0]['reopening_reason'] = 'The supporting passage was removed.'
    check = value['history_checks'][0]
    if change == 'missing': value['history_checks'] = []
    elif change == 'duplicate': value['history_checks'].append(dict(check))
    elif change == 'invented': check['evidence'] = [citation('001.source', 'Invented source text.')]
    elif change == 'source_only': check['evidence'] = [citation('001.source', docs['001.source'][0])]
    else: check.update(status='dismissed', finding_ids=[])
    with pytest.raises(ValueError, match=message):
        fr.validate_review(value, '001', docs, 0, memory)


def test_duplicate_prior_findings_can_map_to_one_current_issue_without_losing_lineage(edition):
    book, drafts = edition
    context, docs = fr.review_context(book, '001', drafts)
    original = report(context, blocked=True)['findings'][0]
    context['prior_findings'] = [original, {**original, 'id': 'F2'}]
    value = report(context, blocked=True)
    checked = fr.validate_review(value, '001', docs, 0, context['repair_memory'], context['prior_findings'])
    assert len(checked['findings']) == 1
    assert [c['id'] for c in checked['prior_finding_checks']] == ['F1', 'F2']
    assert all(c['finding_ids'] == ['F1'] for c in checked['prior_finding_checks'])


def test_rejected_only_round_can_resolve_through_evidenced_independent_disposition(edition):
    book, drafts = edition
    def generate(**request):
        if request['stage'].startswith('critic:book'):
            return response([{'sentence': 1, 'status': 'present'}])
        context = context_for(request)
        if request['stage'].startswith('fidelity_repair:'):
            return response({'adjudications': [{'id': 'F1', 'decision': 'rejected',
                'reason': 'The current context makes the intended action clear.',
                'evidence': context['candidate_findings'][0]['evidence']}], 'replacements': []})
        return response(report(context))
    revised, label, history = fc.close_review(book, drafts, generate, 1, 'final_review', [], max_rounds=1)
    assert revised == drafts
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'resolved'
    saved = read_json(book.work_dir / f'fidelity/{label}/001.json')
    assert saved['findings'] == []
    assert saved['prior_finding_checks'][0]['status'] == 'dismissed'
    assert saved['history_checks'][0]['status'] == 'dismissed'
    assert len(history) == 1
    def later_review(**request):
        context = context_for(request)
        assert context['prior_dispositions']['review_label'] == label
        assert context['prior_dispositions']['history_checks'] == saved['history_checks']
        return response(report(context))
    fr.review(book, '001', revised, later_review, 'later_review', history=history, prior_review_label=label)


def test_fresh_full_run_uses_the_same_reconciliation_contract(edition, monkeypatch):
    book, drafts = edition
    for sid, text in drafts.items():
        (book.work_dir / f'two_pass/{sid}/draft.md').write_text(text)
    monkeypatch.setattr(fr, 'planning', lambda *args: None)
    monkeypatch.setattr(fr, 'two_pass', lambda *args: None)
    monkeypatch.setattr(fr, 'finish', lambda book, drafts, generate, workers, label, **kw: {'label': label, 'drafts': drafts})
    observed = []
    def generate(**request):
        stage = request['stage']
        if stage.startswith('summarize:'):
            return LLMResponse('She opened the door.', 'mock', 1, 1, 0, 'end_turn')
        if stage.startswith('critic:book'):
            return response([{'sentence': 1, 'status': 'present'}])
        context = context_for(request)
        sid = context['central_chapter']
        if stage.startswith('fidelity_repair:'):
            return response({'adjudications': [{'id': 'F1', 'decision': 'rejected',
                'reason': 'The wording is coherent in context.', 'evidence': context['candidate_findings'][0]['evidence']}],
                'replacements': []})
        if sid == '001':
            observed.append(stage)
            if ':initial_review:' in stage:
                assert 'prior_dispositions' not in context
                return response(report(context, blocked=True))
            assert context['repair_memory']['decisions'][0]['decision'] == 'rejected'
            if ':repair_review:' in stage:
                assert context['prior_findings'][0]['id'] == 'F1'
            else:
                assert context['prior_dispositions']['history_checks'][0]['status'] == 'dismissed'
        return response(report(context))
    result = fr.run_book(book, generate, 1, max_review_rounds=0)
    assert result['drafts'] == drafts
    assert observed == [f'fidelity:sample:{label}:001' for label in ('initial_review', 'repair_review', 'final_review')]
