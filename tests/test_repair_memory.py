"""Confirmed narrative fixes must survive later word-count repairs."""
import copy

import pytest

from forage import full_run, repair_memory as rm
from forage.production_state import atomic_json


def evidence(document, quote):
    return {'document': document, 'paragraph': 1, 'quote': quote}


def saved_repair(root, phase='initial_review', before='He returned.',
                 new='He promised to return. He returned.', decision='confirmed'):
    finding = {'id': 'F1', 'priority': 'must_fix', 'axis': 'causality_and_setup',
               'title': 'Restore the promise', 'claim': 'His return needs its setup.',
               'evidence': [evidence('001.revision', before)]}
    atomic_json(root / f'fidelity/{phase}/001.json', {'findings': [finding]})
    atomic_json(root / f'fidelity/{phase}/001.inputs.json', {
        'documents': {'001.revision': [{'paragraph': 1, 'text': before}]}})
    patches = [{'old': before, 'new': new, 'finding_ids': ['F1']}] if decision == 'confirmed' else []
    repair = {'adjudications': [{'id': 'F1', 'decision': decision,
               'reason': 'The source sets up this return.', 'evidence': finding['evidence']}],
              'replacements': patches, 'review_label': phase}
    atomic_json(root / f'repairs/{phase}/001.json', repair)
    after = new if patches else before
    (root / f'repairs/{phase}/001.md').write_text(after)
    return after


def test_later_optional_cut_cannot_undo_a_confirmed_fix(tmp_path):
    before = 'He returned. An optional description.'
    after = saved_repair(tmp_path, before=before,
                         new='He promised to return. ' + before)
    memory = rm.memory(tmp_path, '001', [('initial_review', 'initial_review')], after)
    # Use a narrow patch, as the real Gatsby/Eliza regressions did.
    with pytest.raises(ValueError, match='undoes confirmed'):
        full_run.apply_replacements(after, [{'old': 'He promised to return. ', 'new': ''}],
                                    {'target_words': 6, 'verbatim': []}, memory['requirements'])
    assert memory['decisions'][0]['id'] == 'initial_review:F1'
    assert memory['missing_requirements'] == []


def test_unrelated_cut_survives_the_guard(tmp_path):
    after = saved_repair(tmp_path) + '\n\nA long irrelevant description.'
    entry = rm.history(tmp_path, '001', [('initial_review', 'initial_review')], with_text=True)[0]
    guards = rm.requirements(entry)
    result = full_run.apply_replacements(after, [{'old': 'A long irrelevant description.', 'new': ''}],
                                         {'target_words': 7, 'verbatim': []}, guards)
    assert result == 'He promised to return. He returned.'


def test_confirmed_deletion_is_not_silently_reintroduced(tmp_path):
    before = 'She saw him. She knew his secret. He left.'
    after = saved_repair(tmp_path, before=before, new='She saw him. He left.')
    memory = rm.memory(tmp_path, '001', [('initial_review', 'initial_review')], after)
    with pytest.raises(ValueError, match='undoes confirmed'):
        full_run.apply_replacements(after, [{'old': 'She saw him.', 'new': 'She saw him. She knew his secret.'}],
                                    {'target_words': 6, 'verbatim': []}, memory['requirements'])


def test_empty_replacement_protects_removal_without_freezing_the_join():
    entry = {'pass': 'initial_review', 'before': 'She saw him. She knew his secret. He left.',
             'findings': [{'id': 'F1', 'claim': 'Do not reveal the secret yet.'}],
             'adjudications': [{'id': 'F1', 'decision': 'confirmed', 'reason': 'Premature revelation.'}],
             'replacements': [{'old': 'She knew his secret. ', 'new': '', 'finding_ids': ['F1']}]}
    guards = rm.requirements(entry)
    assert rm.missing_requirements('She saw him. He left.', guards) == []
    assert rm.missing_requirements('She saw him. He waved goodbye. He left.', guards) == []
    assert rm.missing_requirements(entry['before'], guards) == ['initial_review:R1']


def test_common_words_and_punctuation_remain_semantic_requirements():
    entry = {'pass': 'initial_review', 'before': 'He spoke. He called. She spoke.',
             'findings': [{'id': 'F1', 'claim': 'Attribute the call to her.'}],
             'adjudications': [{'id': 'F1', 'decision': 'confirmed', 'reason': 'She calls.'}],
             'replacements': [{'old': 'He called.', 'new': 'She called!', 'finding_ids': ['F1']}]}
    guard, = rm.requirements(entry)
    assert guard['checks'] == []  # Neither common pronoun can locate this repair.
    assert guard['changes']  # Still sent for independent semantic assessment.
    assert guard['patch'] == {'old': 'He called.', 'new': 'She called!'}
    assert rm.missing_requirements('He spoke. She called! He answered. She spoke.', [guard]) == []


def test_word_checks_do_not_match_parts_of_other_words():
    guard = {'id': 'R1', 'checks': [{'kind': 'present', 'text': 'not'}]}
    assert rm.missing_requirements('He tied a knot.', [guard]) == ['R1']
    assert rm.missing_requirements('He did not tie a knot.', [guard]) == []


@pytest.mark.parametrize('decision', ['rejected', 'uncertain'])
def test_disputed_decisions_are_carried_without_protecting_unmade_edits(tmp_path, decision):
    after = saved_repair(tmp_path, decision=decision)
    memory = rm.memory(tmp_path, '001', [('initial_review', 'initial_review')], after)
    assert memory['requirements'] == []
    assert memory['decisions'][0]['decision'] == decision
    assert memory['decisions'][0]['reason']


def test_history_detects_tampering_staleness_and_broken_lineage(tmp_path):
    after = saved_repair(tmp_path)
    phases = [('initial_review', 'initial_review')]
    with pytest.raises(ValueError, match='stale'):
        rm.memory(tmp_path, '001', phases, 'Human edited this.')
    (tmp_path / 'repairs/initial_review/001.md').write_text('Tampered output.')
    with pytest.raises(ValueError, match='reproduce'):
        rm.memory(tmp_path, '001', phases, after)
    (tmp_path / 'repairs/initial_review/001.md').write_text(after)
    second = saved_repair(tmp_path, 'repair_review', before='An unrelated edition.', new='Changed edition.')
    with pytest.raises(ValueError, match='continuous'):
        rm.memory(tmp_path, '001', phases + [('repair_review', 'repair_review')], second)
    # An interrupted replay must not consume a future phase on disk.
    assert rm.memory(tmp_path, '001', phases, after)['missing_requirements'] == []


def test_old_regression_remains_visible_for_targeted_restoration(tmp_path):
    after = saved_repair(tmp_path)
    phase = 'repair_review'
    saved_repair(tmp_path, phase, before=after, new='He returned.')
    # Model's historical optional cut, not another confirmed repair.
    atomic_json(tmp_path / f'repairs/{phase}/001.json', {
        'adjudications': [], 'replacements': [{'old': after, 'new': 'He returned.', 'finding_ids': []}]})
    memory = rm.memory(tmp_path, '001', [('initial_review', 'initial_review'), (phase, phase)], 'He returned.')
    assert memory['missing_requirements'] == ['initial_review:R1']


@pytest.mark.parametrize('change,match', [
    ({'replacements': []}, 'Every confirmed'),
    ({'adjudications': [{'id': 'F1', 'decision': 'rejected'}]}, 'confirmed findings'),
    ({'replacements': [{'finding_ids': ['unknown']}]}, 'confirmed findings'),
    ({'replacements': [{'guard_ids': ['unknown']}]}, 'existing repair'),
    ({'replacements': [{'old': 'a', 'new': 'a', 'finding_ids': ['F1']}]}, 'must change'),
])
def test_repairs_cannot_claim_unperformed_or_unjustified_fixes(change, match):
    value = {'adjudications': [{'id': 'F1', 'decision': 'confirmed'}],
             'replacements': [{'old': 'a', 'new': 'b', 'finding_ids': ['F1']}]}
    value.update(change)
    with pytest.raises(ValueError, match=match):
        rm.validate_patch_findings(value, [{'id': 'F1'}], [])


def test_another_real_edit_cannot_cover_an_unchanged_confirmed_finding():
    value = {'adjudications': [{'id': fid, 'decision': 'confirmed'} for fid in ['F1', 'F2']],
             'replacements': [{'old': 'a', 'new': 'a', 'finding_ids': ['F1']},
                              {'old': 'b', 'new': 'c', 'finding_ids': ['F2']}]}
    with pytest.raises(ValueError, match='must change'):
        rm.validate_patch_findings(value, [{'id': 'F1'}, {'id': 'F2'}], [], blocking_only=True)


@pytest.mark.parametrize('new', ['He returned!', '“He returned.”', ''])
def test_punctuation_and_deletion_repairs_are_actual_edits(new):
    entry = {'pass': 'repair', 'before': 'He returned.',
             'findings': [{'id': 'F1', 'claim': 'Restore the source presentation.'}],
             'adjudications': [{'id': 'F1', 'decision': 'confirmed', 'reason': 'Source evidence.'}],
             'replacements': [{'old': 'He returned.', 'new': new, 'finding_ids': ['F1']}]}
    rm.validate_patch_findings(entry, entry['findings'], [], blocking_only=True)
    assert rm.requirements(entry)[0]['patch']['new'] == new


def test_previously_recorded_identity_patch_remains_readable(tmp_path):
    # Generation validation must not change the reconstruction of immutable history.
    after = saved_repair(tmp_path, before='He returned.', new='He returned.')
    memory = rm.memory(tmp_path, '001', [('initial_review', 'initial_review')], after)
    assert memory['decisions'][0]['id'] == 'initial_review:F1'
    assert memory['requirements'][0]['checks'] == []
    assert memory['requirements'][0]['changes'] == []


def test_final_rounds_refuse_optional_cuts_but_allow_restoring_prior_fixes():
    value = {'adjudications': [], 'replacements': [{'old': 'a', 'new': 'b'}]}
    with pytest.raises(ValueError, match='unrelated optional'):
        rm.validate_patch_findings(value, [], [], blocking_only=True)
    value['replacements'][0]['guard_ids'] = ['initial_review:R1']
    rm.validate_patch_findings(value, [], [{'id': 'initial_review:R1'}], blocking_only=True)
    with pytest.raises(ValueError, match='existing repair requirements'):
        rm.validate_patch_findings(value, [], [{'id': 'initial_review:R1', 'superseded_by': {'pass': 'next'}}],
                                   blocking_only=True)


@pytest.mark.parametrize('patches', [None, {}, ['not a patch'], [None]])
def test_malformed_patch_lists_use_bounded_validation_recovery(patches):
    from forage.llm import LLMResponse
    calls = []
    def generate(**request):
        calls.append(request['stage'])
        import json
        return LLMResponse(json.dumps({'adjudications': [], 'replacements': patches}), 'mock', 1, 1, 0, 'end_turn')
    with pytest.raises(full_run.ValidationFailure, match='array of patch objects'):
        full_run.validated_json(generate, {'stage': 'repair', 'prompt': 'Repair findings'},
                                lambda value: rm.validate_patch_findings(value, [], [], blocking_only=True))
    assert calls == ['repair', 'repair:corrected']


def review_fixture():
    docs = {'001.source': ['Source promise.'], '001.revision': ['He returned.']}
    finding = {'id': 'F1', 'axis': 'causality_and_setup', 'priority': 'must_fix',
               'impact': 'reader_confusion',
               'history_ids': ['initial_review:F1'],
               'evidence': [evidence('001.source', 'Source promise.'), evidence('001.revision', 'He returned.')]}
    value = {'chapter': '001', 'coverage': [{'axis': a} for a in full_run.AXES],
             'verdict': 'needs_repair', 'dependencies': [], 'findings': [finding],
             'repair_checks': [{'id': 'initial_review:R1', 'status': 'regressed',
                               'reason': 'The promise was removed.', 'evidence': finding['evidence']}],
             'history_checks': [{'id': 'initial_review:F1', 'status': 'retained', 'finding_ids': ['F1'],
                                 'reason': 'The supporting sentence was cut.', 'evidence': finding['evidence']}]}
    memory = {'decisions': [{'id': 'initial_review:F1', 'decision': 'rejected'}],
              'requirements': [{'id': 'initial_review:R1'}]}
    return value, docs, memory


def test_reopening_rejected_finding_requires_an_explanation():
    value, docs, memory = review_fixture()
    with pytest.raises(ValueError, match='new evidence'):
        full_run.validate_review(value, '001', docs, 0, memory)
    value['findings'][0]['reopening_reason'] = 'The supporting sentence was cut since the decision.'
    assert full_run.validate_review(value, '001', docs, 0, memory) == value


@pytest.mark.parametrize('change,match', [
    ([], 'every earlier'),
    ([{'id': 'unknown'}], 'every earlier'),
    ([{'id': 'initial_review:R1', 'status': 'preserved', 'reason': 'Present.',
       'evidence': [evidence('001.source', 'Source promise.')]}], 'current central revision'),
    ([{'id': 'initial_review:R1', 'status': 'preserved', 'reason': 'Present.',
       'evidence': [evidence('001.revision', 'Invented quote.')]}], 'Evidence not found'),
])
def test_each_repair_gets_an_evidenced_current_assessment(change, match):
    value, docs, memory = review_fixture()
    value['findings'] = []
    value['repair_checks'] = copy.deepcopy(change)
    with pytest.raises(ValueError, match=match):
        full_run.validate_review(value, '001', docs, 0, memory)
