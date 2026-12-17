"""An intentional omission still needs evidence that the retained story works."""
import json

import pytest

from forage.artifacts import Book
from forage.book_critic import run_book_critic
from forage.llm import LLMResponse
from forage.production_state import atomic_json


@pytest.fixture
def book(tmp_path):
    (tmp_path / 'chapters').mkdir()
    (tmp_path / 'chapters/001.md').write_text('They reached safety by morning.')
    (tmp_path / 'chapters/002.md').write_text('They fought their pursuers in a rocky pass.')
    (tmp_path / 'abridgment.md').write_text('They escaped the pursuers and reached safety by morning.')
    (tmp_path / 'book_synopsis.md').write_text('They fought their pursuers in a rocky pass.')
    atomic_json(tmp_path / 'plan.json', {'segments': [
        {'id': '001', 'diegetic_status': 'diegetic', 'target_word_count': 10},
        {'id': '002', 'diegetic_status': 'diegetic', 'target_word_count': 0, 'skipped': True}]})
    return Book('sample', tmp_path / 'source.txt', {}, tmp_path)


def omission(assessment='coherent'):
    return {'sentence': 1, 'status': 'planned_omission', 'omitted_segment_ids': ['002'],
            'omission_source_evidence': [{'segment_id': '002', 'quote': 'fought their pursuers in a rocky pass'}],
            'omission_assessment': assessment,
            'retained_evidence': ['They escaped the pursuers and reached safety'],
            'note': 'The escape and destination remain explicit without the optional fight.'}


def generate_for(row, prompts=None):
    def generate(**request):
        if prompts is not None:
            prompts.append(request['prompt'])
        return LLMResponse(json.dumps([row]), 'mock', 1, 1, 0, 'end_turn')
    return generate


@pytest.mark.parametrize('assessment,verdict', [('coherent', 'ship'), ('breaks_continuity', 'hold'), ('uncertain', 'hold')])
def test_planned_omission_is_assessed_in_its_actual_source_context(book, assessment, verdict):
    prompts = []
    report = run_book_critic(book, generate=generate_for(omission(assessment), prompts))
    assert report['verdict'] == verdict
    assert 'They fought their pursuers in a rocky pass.' in prompts[0]
    assert '"included": false' in prompts[0]


@pytest.mark.parametrize('change', [
    {'omitted_segment_ids': ['001']},  # A retained chapter cannot be excused.
    {'omitted_segment_ids': ['999']},
    {'omission_source_evidence': [{'segment_id': '002', 'quote': 'invented source'}]},
    {'omission_source_evidence': []},
    {'retained_evidence': []},
    {'retained_evidence': ['invented escape']},
    {'omission_assessment': 'planned_so_ok'},
    {'note': ''},
])
def test_omission_cannot_be_excused_by_plan_alone_or_fabricated_evidence(book, change):
    row = {**omission(), **change}
    with pytest.raises(ValueError):
        run_book_critic(book, generate=generate_for(row))
    assert not (book.work_dir / 'book_critic.json').exists()


@pytest.mark.parametrize('status,verdict', [('present', 'ship'), ('missing', 'hold'), ('distorted', 'hold')])
def test_ordinary_critic_verdicts_still_work_without_an_inclusion_plan(book, status, verdict):
    (book.work_dir / 'plan.json').unlink()
    report = run_book_critic(book, generate=generate_for({'sentence': 1, 'status': status}))
    assert report['verdict'] == verdict


def test_no_plan_cannot_justify_an_omission(book):
    (book.work_dir / 'plan.json').unlink()
    with pytest.raises(ValueError, match='actual omitted'):
        run_book_critic(book, generate=generate_for(omission()))


def test_cache_audit_uses_the_actual_plan_aware_request(book, monkeypatch):
    from forage import cache_audit
    from forage.llm import replay_key_for_request, resolve_model_for_stage
    monkeypatch.setattr(cache_audit, 'replay_cache_path', lambda key: book.work_dir / 'absent-cache')
    sent = []
    def provider(**request):
        sent.append(request)
        return generate_for(omission())(**request)
    run_book_critic(book, generate=provider)
    request = sent[0]
    model, _ = resolve_model_for_stage(request['model'], request['stage'])
    expected = replay_key_for_request(model, None, None, request['prompt'], request['max_tokens'], None)
    assert cache_audit._book_critic_rows(book)[0].key == expected
    (book.work_dir / 'chapters/002.md').write_text('A different omitted scene.')
    assert cache_audit._book_critic_rows(book)[0].key != expected
