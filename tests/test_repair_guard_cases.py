"""Offline regressions from the Gatsby / Uncle Tom guard conflicts."""
import copy
import json
from pathlib import Path

import pytest

from forage import fidelity_closure as fc, full_run as fr, pipeline_review as pr, repair_memory as rm
from forage.artifacts import Book, read_json
from forage.llm import LLMResponse
from forage.production_state import atomic_json
from forage.review_anchors import paragraphs
from tests.prompt_fixtures import chapter_context


CASES = {c['book'] + ':' + c['chapter']: c for c in json.loads(
    (Path(__file__).parent / 'fixtures/repair_guard_cases.json').read_text())['cases']}


def entry(case, which, before=None):
    selected = copy.deepcopy(case[which])
    return {'pass': 'initial_review' if which == 'first' else 'repair_review',
            'before': selected['patch']['old'] if before is None else before,
            'replacements': [selected['patch']], 'findings': selected['findings'],
            'adjudications': selected['adjudications']}


def successive(case):
    first = entry(case, 'first')
    after, _ = rm.replay(first['before'], first['replacements'])
    second = entry(case, 'second', after)
    final, _ = rm.replay(after, second['replacements'])
    return first, second, final.strip(), rm.requirements(first) + rm.requirements(second)


@pytest.mark.parametrize('chapter', ['007', '008', '012', '019'])
def test_source_backed_intervening_dialogue_preserves_actual_repairs(chapter):
    case = CASES['uncle_toms_cabin:' + chapter]
    first, second, expected, guards = successive(case)
    # The old full-replacement witness fails these legitimate subsequent edits.
    assert fr.tr.normalized(case['first']['patch']['new']) not in fr.tr.normalized(expected)
    actual = fr.apply_replacements(second['before'], second['replacements'],
                                   {'target_words': 30, 'verbatim': []}, rm.requirements(first))
    assert actual == expected
    assert rm.missing_requirements(actual, guards) == []
    assert rm.conflicts(guards) == []
    with pytest.raises(ValueError, match='undoes confirmed'):
        rm.validate_preserved(first['before'], guards)


@pytest.mark.parametrize('chapter', ['007', '008', '019'])
def test_accidental_duplicate_can_be_removed_without_losing_the_repair(chapter):
    case = CASES['uncle_toms_cabin:' + chapter]
    first, _, good, guards = successive(case)
    if chapter == '007':
        invented = '"Lor, I hearn him swarin\' at us." '
        duplicated = good.replace('"I\'m sure', invented + '"I\'m sure')
        patch = {'old': invented, 'new': ''}
    elif chapter == '008':
        duplicated = good.replace(first['before'], case['first']['patch']['new'])
        patch = {'old': case['first']['patch']['new'], 'new': first['before']}
    else:
        duplicate = ' “Mas’r allays been good to me.”'
        duplicated = good.replace('everybody.”', 'everybody.”' + duplicate)
        patch = {'old': duplicate, 'new': ''}
    assert duplicated != good
    assert fr.apply_replacements(duplicated, [patch], {'target_words': 30, 'verbatim': []}, guards) == good
    if chapter == '008':
        rebuke = case['second']['patch']['old']
        assert good.count(rebuke) == 1
        with pytest.raises(ValueError, match='undoes confirmed'):
            fr.apply_replacements(good, [{'old': rebuke, 'new': ''}],
                                  {'target_words': 30, 'verbatim': []}, guards)


@pytest.mark.parametrize('key', ['gatsby:005', 'uncle_toms_cabin:010'])
def test_original_refusal_and_sleep_setup_regressions_remain_blocked(key):
    first = entry(CASES[key], 'first')
    after = first['replacements'][0]['new']
    guards = rm.requirements(first)
    if key == 'gatsby:005':
        cut = 'Perhaps their refusal took the heart out of his plan to Found a Family—he went into an immediate decline. '
        old_context, new_context = 'Americans', 'The Americans'
    else:
        cut = after.split('\n\n')[-1]
        old_context, new_context = 'wildly,', 'urgently,'
    # Editing only the locator is fine; losing the restored setup is not.
    changed = fr.apply_replacements(after, [{'old': old_context, 'new': new_context}],
                                    {'target_words': 30, 'verbatim': []}, guards)
    with pytest.raises(ValueError, match='undoes confirmed'):
        fr.apply_replacements(changed, [{'old': cut, 'new': ''}],
                              {'target_words': 30, 'verbatim': []}, guards)


def citation(document, quote):
    return {'document': document, 'paragraph': 1, 'quote': quote}


def conflict_case():
    case = CASES['uncle_toms_cabin:029']
    first, second, current, guards = successive(case)
    source = paragraphs(case['source'])
    evidence = [citation('029.source', source[0]), citation('029.revision', current)]
    finding = {'id': 'F1', 'priority': 'should_improve', 'axis': 'referents_and_scene',
               'title': 'Restore the return and its antecedent',
               'claim': 'The source returns both speakers to the parlor.', 'evidence': evidence,
               'history_ids': ['initial_review:F5', 'repair_review:F4']}
    # The antecedent now accompanies Ophelia's return, resolving why it was cut.
    restored = source[0] + '\n\n' + case['first']['patch']['new']
    repair = {'pass': 'closure_003', 'before': current, 'findings': [finding],
              'adjudications': [{'id': 'F1', 'decision': 'confirmed',
                                'reason': 'Restore the source movement together.', 'evidence': evidence}],
              'replacements': [{'old': current, 'new': restored, 'finding_ids': ['F1']}],
              'guard_updates': [{'id': 'repair_review:R1', 'action': 'supersede', 'finding_ids': ['F1'],
                                 'reason': 'The restored antecedent removes the reason to delete this return.',
                                 'evidence': evidence}]}
    docs = {'029.source': [{'paragraph': n, 'text': p} for n, p in enumerate(source, 1)],
            '029.revision': [{'paragraph': 1, 'text': current}]}
    return first, second, current, guards, repair, docs


def test_true_conflict_requires_explicit_evidenced_supersession():
    _, _, current, guards, repair, docs = conflict_case()
    original = copy.deepcopy(guards)
    assert rm.missing_requirements(current, guards) == ['initial_review:R1']
    assert rm.conflicts(guards) == [{'present': 'initial_review:R1', 'absent': 'repair_review:R1',
                                    'text': guards[1]['checks'][0]['text']}]
    after, _ = rm.replay(current, repair['replacements'])
    with pytest.raises(ValueError, match='undoes confirmed'):
        rm.validate_preserved(after, guards)
    revised = rm.evolve_requirements(guards, repair, '029', docs)
    rm.validate_preserved(after, revised)
    assert rm.conflicts(revised) == []
    assert guards == original
    assert revised[1]['superseded_by']['requirements'] == ['closure_003:R1']
    assert len(revised) == 3  # Superseded history is retained for the critic.


@pytest.mark.parametrize('mutation,match', [
    ('unknown', 'active earlier'), ('rejected', 'confirmed findings'),
    ('tradeoff', 'confirmed findings'), ('no_history', 'reconsider'),
    ('no_source', 'source and revision'), ('invented', 'does not match'),
    ('no_patch', 'actual linked'), ('unrelated', 'guarded wording'),
    ('duplicate', 'Invalid repair guard'), ('no_change', 'actual linked'),
    ('already_superseded', 'active earlier'),
])
def test_supersession_cannot_bypass_provenance_or_authorize_optional_cuts(mutation, match):
    _, _, _, guards, repair, docs = conflict_case()
    update = repair['guard_updates'][0]
    if mutation == 'unknown':
        update['id'] = 'unknown:R1'
    elif mutation == 'rejected':
        repair['adjudications'][0]['decision'] = 'rejected'
    elif mutation == 'tradeoff':
        repair['findings'][0]['priority'] = 'tradeoff'
    elif mutation == 'no_history':
        repair['findings'][0]['history_ids'] = []
    elif mutation == 'no_source':
        update['evidence'] = [update['evidence'][1]]
    elif mutation == 'invented':
        update['evidence'][0]['quote'] = 'Invented source evidence.'
    elif mutation == 'no_patch':
        repair['replacements'][0]['finding_ids'] = []
    elif mutation == 'unrelated':
        repair['replacements'][0]['new'] = repair['before'] + ' She knitted.'
    elif mutation == 'duplicate':
        repair['guard_updates'].append(copy.deepcopy(update))
    elif mutation == 'no_change':
        repair['replacements'][0]['new'] = repair['before']
    elif mutation == 'already_superseded':
        guards[1]['superseded_by'] = {'pass': 'old'}
    with pytest.raises(ValueError, match=match):
        rm.evolve_requirements(guards, repair, '029', docs)


def review_value(sid, docs, guards, status='superseded'):
    return {'chapter': sid, 'verdict': 'no_material_findings',
            'coverage': [{'axis': a} for a in fr.AXES], 'findings': [], 'dependencies': [],
            'repair_checks': [{'id': g['id'], 'status': status if g.get('superseded_by') else 'preserved',
                               'reason': 'The complete source return now survives.',
                               'evidence': [citation(sid + '.source', docs[sid + '.source'][0]['text']),
                                            citation(sid + '.revision', docs[sid + '.revision'][0]['text'])]}
                              for g in guards]}


@pytest.mark.parametrize('status', ['superseded', 'uncertain', 'regressed'])
def test_independent_critic_must_explicitly_approve_supersession(status):
    _, _, current, guards, repair, docs = conflict_case()
    revised = rm.evolve_requirements(guards, repair, '029', docs)
    after, _ = rm.replay(current, repair['replacements'])
    docs['029.revision'] = [{'paragraph': n, 'text': p} for n, p in enumerate(paragraphs(after), 1)]
    value = review_value('029', docs, revised, status)
    fr.validate_review(value, '029', {k: [p['text'] for p in v] for k, v in docs.items()}, 0,
                       {'requirements': revised, 'decisions': []})
    assert rm.unresolved_checks(value, revised) == ([] if status == 'superseded' else ['repair_review:R1'])


def test_critic_cannot_retire_active_guards_or_skip_source_evidence():
    _, _, _, guards, repair, docs = conflict_case()
    revised = rm.evolve_requirements(guards, repair, '029', docs)
    value = review_value('029', docs, revised)
    plain = {k: [p['text'] for p in v] for k, v in docs.items()}
    memory = {'requirements': revised, 'decisions': []}
    value['repair_checks'][0]['status'] = 'superseded'
    with pytest.raises(ValueError, match='authorized guard supersession'):
        fr.validate_review(value, '029', plain, 0, memory)
    value['repair_checks'][0]['status'] = 'preserved'
    value['repair_checks'][1]['evidence'] = [value['repair_checks'][1]['evidence'][1]]
    with pytest.raises(ValueError, match='source evidence'):
        fr.validate_review(value, '029', plain, 0, memory)
    value['repair_checks'][1]['status'] = 'preserved'
    with pytest.raises(ValueError, match='explicitly assess'):
        fr.validate_review(value, '029', plain, 0, memory)
    value['repair_checks'].pop(1)
    assert rm.unresolved_checks(value, revised) == ['repair_review:R1']


@pytest.mark.parametrize('updates', [None, {}, ['invalid'], [{'action': 'supersede'}]])
def test_malformed_supersessions_use_bounded_validation_recovery(updates):
    _, _, _, guards, repair, docs = conflict_case()
    repair['guard_updates'] = updates
    calls = []

    def provider(**request):
        calls.append(request['stage'])
        return LLMResponse(json.dumps(repair), 'mock', 1, 1, 0, 'end_turn')

    with pytest.raises(fr.ValidationFailure):
        fr.validated_json(provider, {'stage': 'repair', 'prompt': 'Repair findings'},
                          lambda v: rm.evolve_requirements(guards, v, '029', docs))
    assert calls == ['repair', 'repair:corrected']


def save_entry(root, entry, source):
    entry = copy.deepcopy(entry)
    docs = {f'029.{key}': [{'paragraph': n, 'text': p} for n, p in enumerate(paragraphs(text), 1)]
            for key, text in [('source', source), ('revision', entry['before'])]}
    evidence = [citation('029.source', docs['029.source'][0]['text']),
                citation('029.revision', docs['029.revision'][0]['text'])]
    # Keep original patch/claim/reason, rebasing citations to this isolated excerpt.
    for item in entry['findings'] + entry['adjudications']:
        item['evidence'] = evidence
    phase = entry['pass']
    atomic_json(root / f'fidelity/{phase}/029.json', {'findings': entry['findings']})
    atomic_json(root / f'fidelity/{phase}/029.inputs.json', {'documents': docs})
    atomic_json(root / f'repairs/{phase}/029.json', {k: v for k, v in entry.items()
                                                 if k not in {'pass', 'before', 'findings'}})
    after, _ = rm.replay(entry['before'], entry['replacements'])
    (root / f'repairs/{phase}/029.md').write_text(after)


def test_supersession_survives_history_replay_and_publication_validation(tmp_path):
    first, second, current, _, repair, docs = conflict_case()
    source = CASES['uncle_toms_cabin:029']['source']
    phases = [(e['pass'], e['pass']) for e in (first, second, repair)]
    for e in (first, second, repair):
        save_entry(tmp_path, e, source)
    after, _ = rm.replay(current, repair['replacements'])
    memory = rm.memory(tmp_path, '029', phases, after)
    assert memory['missing_requirements'] == [] and memory['conflicts'] == []
    public = rm.history(tmp_path, '029', phases)
    assert 'guard_updates' not in public[0] and 'guard_updates' not in public[1]
    assert public[2]['guard_updates'] == repair['guard_updates']
    pr._validate_history(public)
    path = tmp_path / 'repairs/closure_003/029.json'
    bad = read_json(path)
    bad['guard_updates'][0]['evidence'][0]['quote'] = 'Forged source text.'
    atomic_json(path, bad)
    with pytest.raises(ValueError, match='does not match'):
        rm.history(tmp_path, '029', phases)


def test_blocking_closure_resolves_a_real_guard_conflict_through_the_provider_boundary(tmp_path):
    first, second, current, _, repair, _ = conflict_case()
    root = tmp_path / 'work/sample'
    source = CASES['uncle_toms_cabin:029']['source']
    for e in (first, second):
        save_entry(root, e, source)
    history = [(e['pass'], e['pass']) for e in (first, second)]
    for folder in ('chapters', 'two_pass/029', 'segments'):
        (root / folder).mkdir(parents=True, exist_ok=True)
    (root / 'chapters/029.md').write_text(source)
    (root / 'book_synopsis.md').write_text('Ophelia returns to the parlor.')
    (root / 'two_pass/029/initial.md').write_text(first['before'])
    book = Book('sample', root / 'chapters/029.md', {'title': 'Sample'}, root)
    atomic_json(root / 'plan.json', {'segments': [{'id': '029', 'diegetic_status': 'diegetic',
                                                'target_word_count': 30}]})
    atomic_json(root / 'preservation/029.json', {'target_words': 30, 'verbatim': [], 'dependencies': []})
    drafts = {'029': current}
    context, _ = fr.review_context(book, '029', drafts, history)
    report = review_value('029', context['documents'], context['repair_memory']['requirements'])
    report['repair_checks'][0]['status'] = 'regressed'
    report['findings'] = repair['findings'] + [{**repair['findings'][0], 'id': 'F2', 'history_ids': []}]
    for finding in report['findings']:
        finding['impact'] = 'literary_loss'  # This test selects by guard conflict, not reader impact.
        finding['axis'] = 'voice_and_rhythm'
    atomic_json(root / 'fidelity/final_review/029.json', report)
    atomic_json(root / 'fidelity/final_review/029.inputs.json', context)
    calls = []

    def provider(**request):
        calls.append(request['stage'])
        if request['stage'].startswith('critic:book'):
            return LLMResponse(json.dumps([{'sentence': 1, 'status': 'present'}]),
                               'mock', 1, 1, 0, 'end_turn')
        context = chapter_context(request)
        if request['stage'].startswith('fidelity_repair:'):
            assert [f['id'] for f in context['candidate_findings']] == ['F1']
            assert context['repair_mode'] == 'blocking_only'
            assert context['repair_memory']['conflicts']
            value = {k: v for k, v in repair.items() if k not in {'pass', 'before', 'findings'}}
        else:
            value = review_value('029', context['documents'], context['repair_memory']['requirements'])
            value['prior_finding_checks'] = [{'id': f['id'], 'status': 'dismissed', 'finding_ids': [],
                'reason': 'The duplicate is removed and the source exchange restored.',
                'evidence': [{'document': doc, 'paragraph': 1, 'quote': context['documents'][doc][0]['text']}
                             for doc in ('029.source', '029.revision')]} for f in context['prior_findings']]
        return LLMResponse(json.dumps(value), 'mock', 1, 1, 0, 'end_turn')

    revised, label, phases = fc.close_review(book, drafts, provider, 1, 'final_review', history,
                                            max_rounds=1, start_round=3)
    assert calls == ['critic:book:sample', 'fidelity_repair:sample:closure_003:029',
                     'fidelity:sample:closure_review_003:029', 'critic:book:sample']
    assert fc.blocked_chapters(book, revised, label, phases) == {}
    assert read_json(root / fc.PROGRESS)['stop_reason'] == 'resolved'
    (root / 'segments/029.md').write_text(revised['029'])
    atomic_json(root / 'alignments/029.json', {'draft_paragraphs': paragraphs(revised['029']),
                                            'source_paragraphs': paragraphs(source)})
    package = pr.build_package(book, label, phases=phases)
    assert package['items'][0]['history'][-1]['guard_updates'] == repair['guard_updates']
