"""A whole-book-only continuity hold must reach the real bounded repair path."""
import json

import pytest

from forage import book_feedback as bf, fidelity_closure as fc, full_run as fr, repair_memory as rm
from forage.artifacts import Book, read_json
from forage.llm import LLMResponse
from forage.production_state import atomic_json, verify_inventory
from forage.publication import verify_revision
from tests.test_fidelity_closure import report
from tests.prompt_fixtures import chapter_context

# Source excerpts and the missing causal link from the live Uncle Tom finding.
WOUND = 'George fired,—the shot entered his side,—but, though wounded, he would not retreat.'
BED = 'Tom Loker was soon carefully deposited in a much cleaner and softer bed than he had ever been in the habit of occupying.'
NURSING = 'Tom Loker we left groaning and touzling in a most immaculately clean Quaker bed, under the motherly supervision of Aunt Dorcas.'
BRIDGE = 'George had wounded Loker, and the fugitives had brought him to the Quakers for care.'


@pytest.fixture
def edition(tmp_path):
    root = tmp_path / 'work/sample'
    source = tmp_path / 'books/sample/source.txt'
    source.parent.mkdir(parents=True)
    sources = {'001': 'Loker and Marks pursued the fugitives.', '002': WOUND + '\n\n' + BED,
               '003': NURSING + '\n\nHe had lain there three weeks, sick with a rheumatic fever.'}
    source.write_text('\n\n'.join(sources.values()))
    book = Book('sample', source, {'title': 'Uncle Tom excerpt'}, root)
    for folder in ('chapters', 'segments', 'preservation'):
        (root / folder).mkdir(parents=True)
    plan = {'segments': [{'id': sid, 'title': sid, 'diegetic_status': 'diegetic',
                          'target_word_count': 0 if sid == '002' else len(text.split()),
                          'skipped': sid == '002', 'signatures': []} for sid, text in sources.items()],
            '_meta': {'computed': {'target_word_count': 40}}, 'merged_groups': {}}
    atomic_json(root / 'plan.json', plan)
    for name in ('chapters.json', 'chapter_classifications.json', 'cuts.json'):
        atomic_json(root / name, {})
    (root / 'book_synopsis.md').write_text('George wounds Loker and the fugitives take him to Quaker care.')
    drafts = {sid: text for sid, text in sources.items() if sid != '002'}
    for sid, text in sources.items():
        (root / f'chapters/{sid}.md').write_text(text)
        if sid not in drafts:
            (root / f'segments/{sid}.md').write_text('')
            continue
        folder = root / f'two_pass/{sid}'
        folder.mkdir(parents=True)
        (folder / 'initial.md').write_text(text)
        atomic_json(root / f'preservation/{sid}.json', {
            'target_words': len(text.split()), 'verbatim': [], 'dependencies': []})
    for sid in drafts:
        context, _ = fr.review_context(book, sid, drafts)
        atomic_json(root / f'fidelity/final_review/{sid}.inputs.json', context)
        atomic_json(root / f'fidelity/final_review/{sid}.json', report(context))
    return book, drafts


def omission():
    return {'sentence': 1, 'status': 'planned_omission', 'omitted_segment_ids': ['002'],
            'omission_source_evidence': [{'segment_id': '002', 'quote': WOUND},
                                        {'segment_id': '002', 'quote': BED}],
            'omission_assessment': 'breaks_continuity', 'retained_evidence': [NURSING],
            'context_evidence': [{'chapter': '003', 'quote': NURSING}],
            'note': 'The nursing scene refers back to a wounding and rescue the reader never saw.',
            'repair_targets': [{'chapter': '003', 'quote': NURSING,
                                'repair': 'Bridge the omitted wounding and rescue before the nursing scene.'}]}


class Provider:
    def __init__(self, *, keep_hold=False, blocked=False, bad_evidence=False):
        self.calls, self.saved = [], {}
        self.keep_hold, self.blocked, self.bad_evidence = keep_hold, blocked, bad_evidence

    def __call__(self, **request):
        key = json.dumps(request, sort_keys=True, default=str)
        if key in self.saved:
            return self.saved[key]
        self.calls.append(request['stage'])
        stage = request['stage']
        if stage.startswith('critic:book'):
            row = omission()
            if self.blocked:
                row.update(repair_targets=[], repair_blocked_reason='Needs an inclusion-plan decision.')
            current = request['prompt'].rsplit('# Abridgment\n', 1)[-1]
            if BRIDGE in current and not self.keep_hold:
                row.update(omission_assessment='coherent', repair_targets=[], retained_evidence=[BRIDGE],
                           resolution_reason='The new bridge supplies the wounding and rescue before nursing.')
            value = [row]
        elif stage.startswith('fidelity_repair'):
            context = chapter_context(request)
            assert context['central_chapter'] == '003'
            assert context['candidate_findings'][0]['origin'] == 'whole_book'
            assert context['documents']['002.source'][0]['text'] == WOUND
            current = context['documents']['003.revision'][0]['text']
            evidence = [{'document': '002.source', 'paragraph': 1, 'quote': WOUND},
                        {'document': '003.revision', 'paragraph': 1, 'quote': current}]
            if self.bad_evidence:
                evidence = [context['candidate_findings'][0]['evidence'][1]]
            value = {'adjudications': [{'id': 'B1', 'decision': 'confirmed',
                                       'reason': 'Restore the omitted causal bridge.', 'evidence': evidence}],
                     'replacements': [{'old': current, 'new': BRIDGE + ' ' + current, 'finding_ids': ['B1']}]}
        elif stage.startswith('fidelity:'):
            context = chapter_context(request)
            if context['central_chapter'] == '003':
                assert '002.source' in context['documents']
            value = report(context)
        elif stage.startswith('align'):
            # Both retained source/draft documents keep their paragraph count.
            value = [{'draft_para': 0, 'source_paras': [0], 'note': 'Opening.'}]
            if stage.endswith(':003'):
                value.append({'draft_para': 1, 'source_paras': [1], 'note': 'Fever.'})
        else:
            pytest.fail('Unexpected provider stage: ' + stage)
        response = LLMResponse(json.dumps(value), 'mock', 1, 1, 0, 'end_turn')
        self.saved[key] = response
        return response


def test_whole_book_hold_is_repaired_when_all_chapter_reviews_are_clear(edition):
    book, drafts = edition
    assert fc.blocked_chapters(book, drafts, 'final_review', []) == {}
    plan = (book.work_dir / 'plan.json').read_bytes()
    provider = Provider()
    revised, label, history = fc.close_review(book, drafts, provider, 1, 'final_review', [], max_rounds=2)
    assert BRIDGE in revised['003'] and revised['001'] == drafts['001']
    assert (book.work_dir / 'plan.json').read_bytes() == plan
    assert (book.work_dir / 'segments/002.md').read_text() == ''
    assert provider.calls.count('fidelity_repair:sample:closure_001:003') == 1
    assert provider.calls.count('critic:book:sample') == 2
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'resolved'
    assert len(history) == 1
    memory = rm.memory(book.work_dir, '003', history, revised['003'])
    assert memory['decisions'][0]['finding']['origin'] == 'whole_book'
    with pytest.raises(ValueError, match='undoes confirmed'):
        rm.validate_preserved(drafts['003'], memory['requirements'])
    before_calls = list(provider.calls)
    result = fr.finish(book, revised, provider, 1, label, history=history)
    assert result['book_critic'] == 'ship' and result['repair_regressions'] == 0
    assert all(s.startswith('align:') for s in provider.calls[len(before_calls):])
    verify_revision(book, result['review_revision'])
    package = read_json(book.work_dir / 'pipeline_review.json')
    assert any(i['history'] and i['segment_id'] == '003' for i in package['items'])
    assert fr.run_book(book, lambda **kw: pytest.fail('Ordinary resume spent money'), 1) == result


def test_existing_saved_whole_book_hold_enters_continuation_without_redrafting(edition):
    book, drafts = edition
    provider = Provider()
    original = fr.finish(book, drafts, provider, 1, 'final_review')
    assert original['book_critic'] == 'hold' and original['unresolved_must_fix'] == 0
    result = fr.run_book(book, provider, 1, continue_review=True)
    assert result['continued_from'] == original['review_revision'] and result['book_critic'] == 'ship'
    assert all(not s.startswith(('target_revision', 'summarize')) for s in provider.calls)
    # The baseline of the next continuation also understands the carried source evidence.
    snapshot = book.work_dir / 'publications' / result['review_revision']
    final = {sid: (snapshot / f'segments/{sid}.md').read_text().strip() for sid in drafts}
    fc._baseline_history(book, snapshot, final, result['final_review_label'])


@pytest.mark.parametrize('limit', [0, 1])
def test_book_hold_cannot_be_cleared_by_chapter_review_or_round_exhaustion(edition, limit):
    book, drafts = edition
    provider = Provider(keep_hold=True)
    revised, label, history = fc.close_review(book, drafts, provider, 1, 'final_review', [], max_rounds=limit)
    progress = read_json(book.work_dir / fc.PROGRESS)
    assert progress['stop_reason'] == 'round_limit' and progress['book_verdict'] == 'hold'
    assert len(progress['rounds']) == limit
    assert fc.blocked_chapters(book, revised, label, history)['003']['findings'] == ['B1']
    assert bf.current_report(book, revised)['verdict'] == 'hold'


def test_no_safe_target_is_explicitly_blocked_without_any_edit(edition):
    book, drafts = edition
    provider = Provider(blocked=True)
    revised, _, _ = fc.close_review(book, drafts, provider, 1, 'final_review', [])
    assert revised == drafts and provider.calls == ['critic:book:sample']
    progress = read_json(book.work_dir / fc.PROGRESS)
    assert progress['stop_reason'] == 'book_review_blocked'
    assert progress['unroutable_book_findings'][0]['sentence'] == 1


def test_synopsis_alone_cannot_authorize_a_book_repair(edition):
    book, drafts = edition
    provider = Provider(bad_evidence=True)
    revised, _, _ = fc.close_review(book, drafts, provider, 1, 'final_review', [])
    assert revised == drafts
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'invalid_repair'
    assert len([s for s in provider.calls if s.startswith('fidelity_repair')]) == 2


@pytest.mark.parametrize('change', ['chapter', 'quote', 'reason', 'no_targets'])
def test_invalid_routing_uses_bounded_validation_without_installing_candidates(edition, change):
    book, drafts = edition
    row = omission()
    if change == 'chapter': row['repair_targets'][0]['chapter'] = '002'
    elif change == 'quote': row['repair_targets'][0]['quote'] = 'invented retained quotation'
    elif change == 'reason': row['repair_targets'][0]['repair'] = ''
    else: row['repair_targets'] = []
    calls = []
    def invalid(**request):
        calls.append(request['stage'])
        return LLMResponse(json.dumps([row]), 'mock', 1, 1, 0, 'end_turn')
    with pytest.raises(fr.ValidationFailure):
        fc.close_review(book, drafts, invalid, 1, 'final_review', [])
    assert len(calls) == 2
    assert not (book.work_dir / 'fidelity/closure_input_001').exists()


def test_old_whole_book_blocker_cannot_disappear_without_current_resolution_evidence(edition):
    book, drafts = edition
    previous = {'findings': [omission()]}
    def dismiss(**request):
        return LLMResponse('[{"sentence":1,"status":"present"}]', 'mock', 1, 1, 0, 'end_turn')
    with pytest.raises(fr.ValidationFailure, match='Clearing an earlier'):
        fc.close_review(book, drafts, dismiss, 1, 'final_review', [], previous_book_review=previous)


def test_final_book_review_interruption_reuses_paid_responses_and_does_not_install_text(edition):
    book, drafts = edition
    provider = Provider()
    def interrupted(**request):
        if request['stage'].startswith('critic:book') and BRIDGE in request['prompt'].rsplit('# Abridgment\n', 1)[-1]:
            raise fr.BudgetExceeded('Stop before final whole-book assessment')
        return provider(**request)
    with pytest.raises(fr.BudgetExceeded):
        fc.close_review(book, drafts, interrupted, 1, 'final_review', [])
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'book_review_incomplete'
    assert not (book.work_dir / 'segments/003.md').exists()
    count = len(provider.calls)
    revised, _, _ = fc.close_review(book, drafts, provider, 1, 'final_review', [])
    assert len(provider.calls) == count + 1 and BRIDGE in revised['003']


def test_final_report_reuse_is_bound_to_current_prose_sources_and_plan(edition):
    book, drafts = edition
    bf.assess(book, drafts, Provider(), 'test')
    assert bf.current_report(book, drafts)['verdict'] == 'hold'
    assert bf.current_report(book, {**drafts, '003': BRIDGE + drafts['003']}) is None
    (book.work_dir / 'chapters/002.md').write_text('Changed omitted source.')
    assert bf.current_report(book, drafts) is None


@pytest.mark.parametrize('status', ['missing', 'distorted'])
def test_other_material_book_findings_also_enter_the_chapter_queue(edition, status):
    book, drafts = edition
    row = {k: v for k, v in omission().items() if not k.startswith(('omission_', 'omitted_'))}
    row['status'] = status
    def generate(**request):
        return LLMResponse(json.dumps([row]), 'mock', 1, 1, 0, 'end_turn')
    _, label, _ = fc.close_review(book, drafts, generate, 1, 'final_review', [], max_rounds=0)
    candidate = read_json(book.work_dir / f'fidelity/{label}/003.json')['findings'][0]
    assert candidate['origin'] == 'whole_book' and candidate['book_finding']['status'] == status


def test_coherent_planned_omission_does_not_force_restoration(edition):
    book, drafts = edition
    row = {**omission(), 'omission_assessment': 'coherent', 'repair_targets': []}
    calls = []
    def generate(**request):
        calls.append(request['stage'])
        return LLMResponse(json.dumps([row]), 'mock', 1, 1, 0, 'end_turn')
    revised, _, history = fc.close_review(book, drafts, generate, 1, 'final_review', [])
    assert revised == drafts and history == [] and calls == ['critic:book:sample']
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'resolved'


def test_multi_paragraph_omitted_quote_is_preserved_as_valid_citations(edition):
    book, drafts = edition
    row = omission()
    row['omission_source_evidence'] = [{'segment_id': '002', 'quote': WOUND + '\n\n' + BED}]
    label, _ = bf.route(book, drafts, 'final_review', {'findings': [row]}, 'routing', [])
    review, context = rm.checked_review(book.work_dir, label, '003')
    evidence = [e for e in review['findings'][0]['evidence'] if e['document'] == '002.source']
    assert [e['paragraph'] for e in evidence] == [1, 2]
    assert len(context['documents']['002.source']) == 2


def test_report_tampering_cannot_silently_change_finish_verdict(edition):
    book, drafts = edition
    bf.assess(book, drafts, Provider(), 'test')
    path = book.work_dir / bf.LATEST
    changed = read_json(path)
    changed['report']['verdict'] = 'ship'
    atomic_json(path, changed)
    with pytest.raises(ValueError, match='changed since assessment'):
        bf.current_report(book, drafts)


def test_independent_chapter_finding_cannot_impersonate_injected_book_feedback(edition):
    book, drafts = edition
    context, docs = fr.review_context(book, '003', drafts)
    value = report(context, blocked=True)
    value['findings'][0]['origin'] = 'whole_book'
    with pytest.raises(ValueError, match='reserved'):
        fr.validate_review(value, '003', docs, 0, context['repair_memory'])


@pytest.mark.parametrize('limit', [0, 1])
def test_exhausted_book_hold_can_continue_and_recover_without_overwriting_baseline(edition, monkeypatch, limit):
    book, drafts = edition
    provider = Provider(keep_hold=True)
    revised, label, history = fc.close_review(book, drafts, provider, 1, 'final_review', [], max_rounds=limit)
    original = fr.finish(book, revised, provider, 1, label, history=history)
    assert original['book_critic'] == 'hold' and label.startswith('closure_input_')
    baseline = {p: p.read_bytes() for p in (book.work_dir / 'fidelity' / label).iterdir()}
    provider = Provider()
    finish = fr.finish
    def interrupted(*args, **kwargs):
        raise OSError('Stopped after book routing, before final packaging')
    monkeypatch.setattr(fr, 'finish', interrupted)
    with pytest.raises(OSError, match='after book routing'):
        fr.run_book(book, provider, 1, continue_review=True, max_review_rounds=1)
    record = read_json(book.work_dir / 'review_continuation.json')
    assert verify_inventory(book.work_dir, record['inputs'])
    assert record['start_round'] > int(label.rsplit('_', 1)[1])
    assert all(p.read_bytes() == saved for p, saved in baseline.items())
    monkeypatch.setattr(fr, 'finish', finish)
    result = fr.run_book(book, provider, 1, continue_review=True, max_review_rounds=1)
    assert result['book_critic'] == 'ship' and result['unresolved_must_fix'] == 0
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'resolved'
    for revision in (original['review_revision'], result['review_revision']):
        verify_revision(book, revision)
    assert all(p.read_bytes() == saved for p, saved in baseline.items())


def test_cleared_book_candidate_preserves_independent_findings_and_verdict(edition):
    book, drafts = edition
    context, _ = fr.review_context(book, '003', drafts)
    original = report(context, blocked=True)
    atomic_json(book.work_dir / 'fidelity/final_review/003.json', original)
    label, _ = bf.route(book, drafts, 'final_review', {'findings': [omission()]}, 'first', [])
    cleared, _ = bf.route(book, drafts, label, {'findings': [{'sentence': 1, 'status': 'present'}]}, 'second', [])
    assert read_json(book.work_dir / f'fidelity/{cleared}/003.json') == original
    assert len(read_json(book.work_dir / f'fidelity/{label}/003.json')['findings']) == 2


@pytest.mark.parametrize('context', [None, [], [{'chapter': '002', 'quote': WOUND}],
                                   [{'chapter': '003', 'quote': 'invented consequence'}]])
def test_material_book_claim_requires_located_retained_context(edition, context):
    book, drafts = edition
    row = {**omission(), 'context_evidence': context}
    def generate(**request):
        return LLMResponse(json.dumps([row]), 'mock', 1, 1, 0, 'end_turn')
    with pytest.raises(fr.ValidationFailure):
        fc.close_review(book, drafts, generate, 1, 'final_review', [])
    assert not (book.work_dir / 'fidelity/closure_input_001').exists()


def test_repeated_downstream_quote_cannot_silently_bind_the_wrong_paragraph(edition):
    from forage.book_critic import validate_context
    book, drafts = edition
    drafts['003'] += '\n\n' + NURSING
    with pytest.raises(ValueError, match='unambiguous'):
        validate_context(omission(), drafts)


def test_missing_downstream_context_stays_blocked_without_a_speculative_repair(edition):
    book, drafts = edition
    row = {**omission(), 'context_evidence': [], 'context_blocked_reason': 'Cannot locate the alleged consequence.'}
    calls = []
    def generate(**request):
        calls.append(request['stage'])
        return LLMResponse(json.dumps([row]), 'mock', 1, 1, 0, 'end_turn')
    revised, _, _ = fc.close_review(book, drafts, generate, 1, 'final_review', [])
    assert revised == drafts and calls == ['critic:book:sample']
    progress = read_json(book.work_dir / fc.PROGRESS)
    assert progress['stop_reason'] == 'book_review_blocked'
    assert progress['unroutable_book_findings'][0]['reason'] == row['context_blocked_reason']


def test_duplicate_book_and_chapter_claims_form_one_candidate_without_losing_evidence(edition):
    book, drafts = edition
    context, _ = fr.review_context(book, '003', drafts)
    original = report(context)
    evidence = [{'document': '003.source', 'paragraph': 1, 'quote': NURSING},
                {'document': '003.revision', 'paragraph': 1, 'quote': NURSING}]
    common = {'priority': 'must_fix', 'impact': 'reader_confusion', 'axis': 'causality_and_setup',
              'title': 'Missing rescue setup', 'claim': 'Nursing lacks its rescue premise.', 'evidence': evidence}
    original['findings'] = [{'id': 'F2', **common}, {'id': 'F3', **common, 'claim': 'A different independent concern.'}]
    original['verdict'] = 'needs_repair'
    atomic_json(book.work_dir / 'fidelity/final_review/003.json', original)
    row = {**omission(), 'duplicate_chapter_findings': [
        {'chapter': '003', 'id': 'F2', 'reason': 'Both concern the omitted rescue before nursing.'}]}
    label, _ = bf.route(book, drafts, 'final_review', {'findings': [row]}, 'merged', [])
    findings = read_json(book.work_dir / f'fidelity/{label}/003.json')['findings']
    assert [f['id'] for f in findings] == ['F3', 'B1']
    assert findings[1]['related_findings'] == [original['findings'][0]]
    assert all(e in findings[1]['evidence'] for e in evidence)
    # A book decision alone cannot erase the independent chapter critic's concern.
    cleared, _ = bf.route(book, drafts, label, {'findings': [{'sentence': 1, 'status': 'present'}]}, 'cleared', [])
    restored = read_json(book.work_dir / f'fidelity/{cleared}/003.json')
    assert sorted(restored.pop('findings'), key=lambda f: f['id']) == original['findings']
    assert restored == {k: v for k, v in original.items() if k != 'findings'}
    assert read_json(book.work_dir / 'fidelity/final_review/003.json') == original


@pytest.mark.parametrize('link', [
    {'chapter': '003', 'id': 'unknown', 'reason': 'Same issue'},
    {'chapter': '003', 'id': 'F1', 'reason': ''},
    {'chapter': '001', 'id': 'F1', 'reason': 'Different repair location'},
])
def test_invalid_duplicate_links_cannot_drop_an_independent_claim(edition, link):
    book, drafts = edition
    context, _ = fr.review_context(book, '003', drafts)
    atomic_json(book.work_dir / 'fidelity/final_review/003.json', report(context, blocked=True))
    row = {**omission(), 'duplicate_chapter_findings': [link]}
    with pytest.raises(ValueError, match='known target finding'):
        bf.route(book, drafts, 'final_review', {'findings': [row]}, 'bad', [])
    assert not (book.work_dir / 'fidelity/bad').exists()


def test_duplicate_label_cannot_merge_a_different_affected_passage(edition):
    book, drafts = edition
    context, _ = fr.review_context(book, '003', drafts)
    value = report(context, blocked=True)
    value['findings'][0]['evidence'] = [
        {'document': '003.revision', 'paragraph': 2, 'quote': 'He had lain there three weeks'}]
    atomic_json(book.work_dir / 'fidelity/final_review/003.json', value)
    row = {**omission(), 'duplicate_chapter_findings': [{'chapter': '003', 'id': 'F1', 'reason': 'Same subject'}]}
    with pytest.raises(ValueError, match='same affected retained passage'):
        bf.route(book, drafts, 'final_review', {'findings': [row]}, 'bad', [])
    assert not (book.work_dir / 'fidelity/bad').exists()


@pytest.mark.parametrize('paragraph', [1, 3])
@pytest.mark.parametrize('entrypoint', ['critic', 'router'])
def test_duplicate_quotes_must_refer_to_the_same_paragraph(edition, paragraph, entrypoint):
    book, drafts = edition
    drafts['003'] += '\n\nLater, he returned to a Quaker bed.'
    context, docs = fr.review_context(book, '003', drafts)
    review = report(context)
    review['findings'] = [{'id': 'F2', 'priority': 'must_fix', 'impact': 'reader_confusion',
        'axis': 'causality_and_setup', 'title': 'Missing setup', 'claim': 'This bed needs its setup.',
        'evidence': [{'document': '003.source', 'paragraph': 1, 'quote': NURSING},
                     {'document': '003.revision', 'paragraph': paragraph, 'quote': 'Quaker bed'}]}]
    fr.validate_review(review, '003', docs, 0, context['repair_memory'])
    atomic_json(book.work_dir / 'fidelity/final_review/003.json', review)
    atomic_json(book.work_dir / 'fidelity/final_review/003.inputs.json', context)
    row = {**omission(), 'duplicate_chapter_findings': [
        {'chapter': '003', 'id': 'F2', 'reason': 'The same rescue before nursing.'}]}
    calls = []

    def generate(**request):
        calls.append(request['stage'])
        return LLMResponse(json.dumps([row]), 'mock', 1, 1, 0, 'end_turn')

    def validate():
        if entrypoint == 'critic':
            return bf.assess(book, drafts, generate, 'duplicate_probe', review_label='final_review')
        return bf.route(book, drafts, 'final_review', {'findings': [row]}, 'duplicate_probe', [])

    if paragraph == 3:
        with pytest.raises(ValueError, match='same affected retained passage'):
            validate()
        assert not (book.work_dir / 'book_reviews/duplicate_probe.json').exists()
        assert not (book.work_dir / 'fidelity/duplicate_probe').exists()
        assert len(calls) == (2 if entrypoint == 'critic' else 0)
    else:
        validate()  # A short repeated quote remains valid when its paragraph matches.


@pytest.mark.parametrize('grouped', [False, True])
def test_colliding_finding_ids_survive_routing_repair_and_reassessment(edition, grouped):
    book, drafts = edition
    context, docs = fr.review_context(book, '003', drafts)
    original = report(context)
    evidence = [{'document': '003.source', 'paragraph': 1, 'quote': NURSING},
                {'document': '003.revision', 'paragraph': 1, 'quote': NURSING}]
    original['findings'] = [{'id': fid, 'priority': 'must_fix', 'impact': 'reader_confusion',
        'axis': 'causality_and_setup', 'title': 'Check the rescue', 'claim': 'Nursing needs its setup.',
        'evidence': evidence} for fid in ['B1', 'B1_2']]
    fr.validate_review(original, '003', docs, 0, context['repair_memory'])
    atomic_json(book.work_dir / 'fidelity/final_review/003.json', original)
    row = omission()
    if grouped:
        row['duplicate_chapter_findings'] = [{'chapter': '003', 'id': 'B1', 'reason': 'Same omitted rescue.'}]

    # Re-routing saved input is deterministic; clearing the book candidate restores
    # the original IDs even if one was grouped into a colliding book finding.
    first, _ = bf.route(book, drafts, 'final_review', {'findings': [row]}, 'first', [])
    again, _ = bf.route(book, drafts, first, {'findings': [row]}, 'again', [])
    routed = read_json(book.work_dir / f'fidelity/{first}/003.json')
    assert read_json(book.work_dir / f'fidelity/{again}/003.json') == routed
    assert [f['id'] for f in routed['findings']] == (['B1_2', 'B1_3'] if grouped else ['B1', 'B1_2', 'B1_3'])
    cleared, _ = bf.route(book, drafts, first, {'findings': [{'sentence': 1, 'status': 'present'}]}, 'cleared', [])
    restored = read_json(book.work_dir / f'fidelity/{cleared}/003.json')
    assert sorted(restored['findings'], key=lambda f: f['id']) == original['findings']

    def generate(**request):
        stage = request['stage']
        if stage.startswith('critic:book'):
            current = request['prompt'].rsplit('# Abridgment\n', 1)[-1]
            assessed = dict(row)
            if BRIDGE in current:
                assessed.update(omission_assessment='coherent', repair_targets=[], retained_evidence=[BRIDGE],
                                resolution_reason='The repair restores the rescue before nursing.')
            value = [assessed]
        else:
            context = chapter_context(request)
            if stage.startswith('fidelity_repair:'):
                candidate = next(f for f in context['candidate_findings'] if f.get('origin') == 'whole_book')
                assert candidate['id'] == 'B1_3'
                value = {'adjudications': [{'id': f['id'],
                    'decision': 'confirmed' if f is candidate else 'rejected',
                    'reason': 'The source supports one rescue bridge.',
                    'evidence': evidence + [{'document': '002.source', 'paragraph': 1, 'quote': WOUND}]}
                    for f in context['candidate_findings']],
                    'replacements': [{'old': NURSING, 'new': BRIDGE + ' ' + NURSING, 'finding_ids': ['B1_3']}]}
            else:
                assert stage.startswith('fidelity:')
                value = report(context)
        return LLMResponse(json.dumps(value), 'mock', 1, 1, 0, 'end_turn')

    revised, label, history = fc.close_review(book, drafts, generate, 1, 'final_review', [], max_rounds=1)
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'resolved'
    assert fc.blocked_chapters(book, revised, label, history) == {}
    memory = rm.memory(book.work_dir, '003', history, revised['003'])
    decision = next(d for d in memory['decisions'] if d['finding'].get('origin') == 'whole_book')
    assert decision['id'] == 'closure_001:B1_3' and decision['decision'] == 'confirmed'
    assert memory['requirements'][0]['finding_ids'] == ['B1_3']
    assert read_json(book.work_dir / 'fidelity/final_review/003.json') == original
