"""Offline coverage of shared evidence, cache invalidation and durable resume."""
from copy import deepcopy
from dataclasses import asdict
import json
from types import SimpleNamespace

import pytest

from forage import full_run as fr, target_revision as tr, llm
from forage.production_state import atomic_json, digest
from tests.prompt_fixtures import chapter_context
from tests.test_anthropic_batch import FakeClient


@pytest.fixture
def contexts():
    source = '“Keep the key,” she said.\n\nShe opened the door.'
    book = {'title': 'The Key', 'author': 'A. Writer'}
    plan = {'id': '001', 'target_words': 10, 'verbatim': [], 'dependencies': [],
            'sections': [], 'essential': ['Retain the key.']}
    initial = dict(book=book, preservation_plan=plan, original_source=source)
    review = dict(book=book, preservation_plan=plan, central_chapter='001',
        documents={
            '001.source': [{'paragraph': n, 'text': p} for n, p in
                           enumerate(tr.paragraphs(source), 1)],
            '001.initial': [{'paragraph': 1, 'text': 'An initial draft.'}],
            '001.revision': [{'paragraph': 1, 'text': 'The current draft.'}],
            '002.source': [{'paragraph': 1, 'text': 'A neighboring source.'}],
        }, repair_memory={'decisions': [{'decision': 'rejected', 'reason': 'Evidence.'}]},
        prior_findings=[{'id': 'F1'}], prior_dispositions={'review_label': 'previous'})
    return initial, review


def build(name, context, **options):
    return tr.build_request(name, context, model=fr.MODEL, stage=name,
                            target_words=10, actual_words=12, difference_words=2, **options)


def test_all_four_stages_share_exact_provider_prefix_without_losing_evidence(contexts):
    initial, review = contexts
    unchanged = deepcopy((initial, review))
    revision = {**initial, 'measurements': {'words': 12},
                'first_draft_paragraphs': [{'id': 1, 'text': 'A current first draft.'}]}
    repair = {**review, 'candidate_findings': [{'id': 'F1'}], 'measurements': {'words': 12}}
    requests = [build(name, context) for name, context in (
        ('draft_fixed_target', initial), ('revise_fixed_target', revision),
        ('fidelity_review', review), ('fidelity_repair', repair))]
    assert (initial, review) == unchanged
    assert len({r['cached_prompt'] for r in requests}) == 1
    assert len({r['system'] for r in requests}) == 1
    assert chapter_context(requests[2]) == review
    assert chapter_context(requests[3]) == repair
    for name, request in zip(('draft_fixed_target', 'revise_fixed_target',
                              'fidelity_review', 'fidelity_repair'), requests):
        assert tr.load_prompt(name).system in request['prompt']
        assert 'Keep the key' not in request['prompt']
        assert 'Keep the key' in request['cached_prompt']
        assert 'rejected' not in request['cached_prompt']
        assert request['max_tokens'] == 32000 and request['thinking'] == 'medium'
        payload = fr._journal_payload(request, '1h')
        prefix, tail = payload['messages'][0]['content']
        assert prefix['cache_control'] == {'type': 'ephemeral', 'ttl': '1h'}
        assert prefix['text'] == request['cached_prompt'] and tail['text'] == request['prompt']
        assert 'cache_control' not in tail
    assert requests[0]['prompt'] != requests[1]['prompt']
    assert 'current first draft' in requests[1]['prompt']


@pytest.mark.parametrize('change', ['draft', 'neighbor', 'history', 'finding', 'disposition'])
def test_current_evidence_always_changes_tail_without_poisoning_shared_prefix(contexts, change):
    _, context = contexts
    before = build('fidelity_review', context)
    context = deepcopy(context)
    if change in ('draft', 'neighbor'):
        key = '001.revision' if change == 'draft' else '002.source'
        context['documents'][key][0]['text'] += ' New evidence.'
    elif change == 'history':
        context['repair_memory']['decisions'].append({'decision': 'confirmed'})
    elif change == 'finding':
        context['prior_findings'].append({'id': 'F2'})
    else:
        context['prior_dispositions']['review_label'] = 'current'
    after = build('fidelity_review', context)
    assert before['cached_prompt'] == after['cached_prompt']
    assert before['prompt'] != after['prompt']
    assert digest(before) != digest(after)
    assert chapter_context(after) == context


@pytest.mark.parametrize('change', ['source', 'plan', 'book'])
def test_authoritative_changes_invalidate_shared_evidence(contexts, change):
    _, context = contexts
    before = build('fidelity_review', context)
    context = deepcopy(context)
    if change == 'source':
        context['documents']['001.source'][0]['text'] += ' Changed source.'
    elif change == 'plan':
        context['preservation_plan']['target_words'] = 20
    else:
        context['book']['title'] = 'Another book'
    after = build('fidelity_review', context)
    assert before['cached_prompt'] != after['cached_prompt']


def test_validation_correction_reuses_prefix_and_keeps_new_feedback_in_tail(contexts):
    _, context = contexts
    request = build('fidelity_review', context)
    calls = []

    def generate(**candidate):
        calls.append(candidate)
        return llm.LLMResponse('invalid' if len(calls) == 1 else '{"valid": true}',
                               fr.MODEL, 1, 1, 0, 'end_turn')

    assert fr.validated_json(generate, request, lambda value: value) == {'valid': True}
    assert calls[0]['cached_prompt'] == calls[1]['cached_prompt']
    assert 'Previous response:\ninvalid' in calls[1]['prompt']
    assert calls[0]['stage'] != calls[1]['stage']


def test_legacy_request_matches_original_full_render(contexts):
    _, context = contexts
    request = build('fidelity_review', context, cache_context=False)
    template = tr.load_prompt('fidelity_review')
    assert request == dict(prompt=template.render(context=json.dumps(context, ensure_ascii=False)),
        system=template.system, model=fr.MODEL, thinking='medium',
        max_tokens=32000, stage='fidelity_review', cache=False)


def test_new_layout_is_durable_and_legacy_completed_response_is_reused(tmp_path, contexts):
    new = fr.Journal(tmp_path / 'new', client=object())
    assert new.cache_context is True
    assert fr.Journal(new.root, client=object()).cache_context is True
    with pytest.raises(ValueError, match='different request layout'):
        fr.Journal(new.root, client=object(), cache_context=False)
    with pytest.raises(ValueError, match='boolean'):
        fr.Journal(new.root, client=object(), cache_context=1)

    old_root = tmp_path / 'old'
    request = build('fidelity_review', contexts[1], cache_context=False)
    folder = old_root / digest(request)
    folder.mkdir(parents=True)
    atomic_json(folder / 'started.json', {'maximum_cost_usd': 1})
    atomic_json(folder / 'response.json', {'cost_usd': .2, 'completion': asdict(
        llm.LLMResponse('saved', fr.MODEL, 1, 1, 0, 'end_turn'))})
    old = fr.Journal(old_root, client=object())
    assert old.cache_context is False
    assert old(**build('fidelity_review', contexts[1], cache_context=old.cache_context)).text == 'saved'
    assert old.totals()['attempts'] == 1


@pytest.mark.parametrize('layout', [[], {'version': 9, 'chapter_cache': True},
                                  {'version': 1, 'chapter_cache': 'true'}])
def test_invalid_saved_layout_fails_before_provider_construction(tmp_path, monkeypatch, layout):
    import anthropic
    atomic_json(tmp_path / 'request_layout.json', layout)

    def forbidden(*args, **kwargs):
        pytest.fail('Invalid local state must fail before provider construction')

    monkeypatch.setattr(anthropic, 'Anthropic', forbidden)
    with pytest.raises(ValueError, match='Invalid journal request layout'):
        fr.Journal(tmp_path)


@pytest.mark.parametrize('shared', [False, True])
@pytest.mark.parametrize('ttl', ['5m', 'off'])
def test_pending_batch_keeps_original_layout_and_never_resubmits(tmp_path, contexts, shared, ttl):
    from forage.anthropic_batch import BatchError
    client = FakeClient()
    client.retrieve_error = ConnectionError('pending')
    journal = fr.Journal(tmp_path, client=client, batch=True, cache_context=shared, cache_ttl=ttl)
    request = build('fidelity_review', contexts[1], cache_context=journal.cache_context)
    with pytest.raises(BatchError):
        journal(**request)
    content = client.created[0][0]['params']['messages'][0]['content']
    assert any('cache_control' in block for block in content) is (shared and ttl != 'off')
    with pytest.raises(ValueError, match='different cache TTL'):
        fr.Journal(tmp_path, client=client, batch=True,
                   cache_ttl='1h')(**request)
    # A lost layout marker must not change a recorded request's layout.
    (tmp_path / 'request_layout.json').unlink()
    if not shared:
        # Journals written before this feature have neither layout field.
        started = next(tmp_path.rglob('started.json'))
        saved = json.loads(started.read_text())
        saved.pop('chapter_cache')
        atomic_json(started, saved)
    client.retrieve_error = None
    resumed = fr.Journal(tmp_path, client=client, batch=True, cache_ttl=ttl)
    assert resumed.cache_context is shared
    result = resumed(**build('fidelity_review', contexts[1], cache_context=resumed.cache_context))
    assert result.text and len(client.created) == 1
    assert resumed.totals()['attempts'] == 1
    assert resumed.totals()['unsettled_reserve_usd'] == 0


def test_layout_file_cannot_override_recorded_paid_requests(tmp_path):
    atomic_json(tmp_path / 'request_layout.json', {'version': 1, 'chapter_cache': False})
    atomic_json(tmp_path / 'one/started.json', {'chapter_cache': True})
    with pytest.raises(ValueError, match='disagrees with saved requests'):
        fr.Journal(tmp_path, client=object())


@pytest.mark.parametrize('value', [0, {}])
def test_invalid_request_layout_does_not_collapse_into_legacy_mode(tmp_path, value):
    atomic_json(tmp_path / 'one/started.json', {'chapter_cache': False})
    atomic_json(tmp_path / 'two/started.json', {'chapter_cache': value})
    with pytest.raises(ValueError, match='Inconsistent saved request layouts'):
        fr.Journal(tmp_path, client=object())


@pytest.mark.parametrize('failure', [False, True])
def test_first_real_planning_request_finishes_before_parallel_dispatch(tmp_path, monkeypatch, failure):
    source = '\n\n'.join('Source ' + str(i) for i in range(9))
    book = SimpleNamespace(work_dir=tmp_path, book_id='sample', source_text=source, metadata={})
    (tmp_path / 'chapters').mkdir()
    segments = [{'id': f'{i:03}', 'title': 'Chapter', 'target_word_count': 10,
                 'diegetic_status': 'diegetic'} for i in range(9)]
    atomic_json(tmp_path / 'plan.json', {'segments': segments})
    for i, segment in enumerate(segments):
        (tmp_path / 'chapters' / (segment['id'] + '.md')).write_text('Source ' + str(i))
    calls = []

    def validated(generate, request, validate, **options):
        assert request['cached_prompt'].endswith(source)
        calls.append(request['stage'])
        if failure:
            raise fr.ValidationFailure('Invalid first plan')
        ids = request['stage'].split(':')[-1].split('-')
        return [{'id': sid, 'verbatim': []} for sid in ids]

    def dispatch(batches, fn, workers, **options):
        assert len(calls) == 1
        assert (tmp_path / 'preservation/000.json').exists()
        for batch in batches:
            fn(batch)

    monkeypatch.setattr(fr, 'validated_json', validated)
    monkeypatch.setattr(fr, 'parallel', dispatch)
    if failure:
        with pytest.raises(fr.ValidationFailure):
            fr.planning(book, object(), 4)
        assert len(calls) == 1
    else:
        fr.planning(book, object(), 4)
        assert len(calls) == 3  # Only the three required planning requests.
