"""Material reader impact cannot disappear through a lower priority label."""
from copy import deepcopy

import pytest

from forage import full_run as fr, fidelity_closure as fc, repair_memory
from forage.artifacts import read_json
from forage.production_state import atomic_json
from .test_fidelity_closure import edition, Provider, report


@pytest.mark.parametrize('priority', ['must_fix', 'should_improve', 'tradeoff'])
@pytest.mark.parametrize('impact', ['reader_confusion', 'meaning_change', 'uncertain'])
def test_material_impact_requires_repair_regardless_of_priority(edition, priority, impact):
    book, drafts = edition
    path = book.work_dir / 'fidelity/final_review/001.json'
    value = read_json(path)
    value['findings'][0].update(priority=priority, impact=impact)
    value['verdict'] = 'editorial_review'
    context, docs = fr.review_context(book, '001', drafts)
    validated = fr.validate_review(deepcopy(value), '001', docs, 0)
    assert validated['findings'][0]['priority'] == 'must_fix'
    assert validated['verdict'] == 'needs_repair'
    if priority != 'must_fix':
        assert validated['findings'][0]['reported_priority'] == priority
    # Selection and readiness also defend against an unnormalized saved report.
    atomic_json(path, value)
    assert fc.blocked_chapters(book, drafts, 'final_review', [])['001']['findings'] == ['F1']
    assert fr.final_checks(book, drafts, 'final_review')['001']['unresolved_must_fix']
    revised, label, history = fc.close_review(book, drafts, Provider(), 1, 'final_review', [])
    assert revised['001'] == 'She took the key. The door opened.'
    assert not fc.blocked_chapters(book, revised, label, history)


@pytest.mark.parametrize('impact', ['literary_loss', 'optional'])
def test_optional_restoration_is_not_an_automatic_closure_candidate(edition, impact):
    book, drafts = edition
    path = book.work_dir / 'fidelity/final_review/001.json'
    value = read_json(path)
    value['findings'][0].update(priority='should_improve', impact=impact, axis='voice_and_rhythm')
    atomic_json(path, value)
    provider = Provider()
    revised, label, history = fc.close_review(book, drafts, provider, 1, 'final_review', [])
    assert revised == drafts and not fc.blocked_chapters(book, revised, label, history)
    assert not any(s.startswith('fidelity_repair:') for s in provider.calls)


@pytest.mark.parametrize('axis', ['causality_and_setup', 'referents_and_scene', 'dialogue',
                                 'qualification_and_facts', 'viewpoint_and_revelation', 'interpretive_structure'])
def test_reader_findings_reach_adjudication_despite_literary_impact_label(edition, axis):
    book,drafts=edition
    path=book.work_dir/'fidelity/final_review/001.json'
    value=read_json(path)
    value['findings'][0].update(priority='should_improve',impact='literary_loss',axis=axis)
    atomic_json(path,value)
    provider=Provider()
    revised,label,history=fc.close_review(book,drafts,provider,1,'final_review',[])
    assert revised['001']=='She took the key. The door opened.'
    assert any(s.startswith('fidelity_repair:') for s in provider.calls)


def test_coherent_literary_tradeoff_does_not_force_restoration(edition):
    book,drafts=edition
    path=book.work_dir/'fidelity/final_review/001.json'
    value=read_json(path)
    value['findings'][0].update(priority='tradeoff',impact='literary_loss')
    atomic_json(path,value)
    provider=Provider()
    revised,_,_=fc.close_review(book,drafts,provider,1,'final_review',[])
    assert revised==drafts
    assert not any(s.startswith('fidelity_repair:') for s in provider.calls)


@pytest.mark.parametrize('impact', [None, 'small_problem'])
def test_new_reviews_require_valid_impact_even_for_must_fix(edition, impact):
    book, drafts = edition
    context, docs = fr.review_context(book, '001', drafts)
    value = report(context, blocked=True)
    value['findings'][0]['impact'] = impact
    with pytest.raises(ValueError, match='impact classification'):
        fr.validate_review(value, '001', docs, 0)


def legacy_report(book):
    path = book.work_dir / 'fidelity/final_review/001.json'
    value = read_json(path)
    value['findings'][0].update(priority='should_improve')
    del value['findings'][0]['impact']
    atomic_json(path, value)
    return path


def test_legacy_lower_priority_findings_are_reassessed_before_closure(edition):
    book, drafts = edition
    path = legacy_report(book)
    before = path.read_bytes()
    assert fc.blocked_chapters(book, drafts, 'final_review', [])['001']['unclassified_findings'] == ['F1']
    provider = Provider()
    revised, label, history = fc.close_review(book, drafts, provider, 1, 'final_review', [])
    assert provider.calls[0] == 'fidelity:sample:closure_impact_001:001'
    assert path.read_bytes() == before
    assert revised['001'] == 'She took the key. The door opened.'
    assert not fc.blocked_chapters(book, revised, label, history)
    refreshed = read_json(book.work_dir / 'fidelity/closure_impact_001/001.json')
    assert refreshed['prior_finding_checks'][0]['status'] == 'retained'
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'resolved'


def test_failed_legacy_assessment_is_resumable_and_cannot_declare_success(edition):
    book, drafts = edition
    path = legacy_report(book)
    before = path.read_bytes()
    def stop(**request):
        raise fr.BudgetExceeded('No budget remains')
    with pytest.raises(fr.BudgetExceeded):
        fc.close_review(book, drafts, stop, 1, 'final_review', [])
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'impact_review_incomplete'
    assert path.read_bytes() == before
    provider = Provider()
    revised, label, history = fc.close_review(book, drafts, provider, 1, 'final_review', [], max_rounds=0)
    assert revised == drafts and fc.blocked_chapters(book, revised, label, history)
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'round_limit'
    assert not any(s.startswith('fidelity_repair:') for s in provider.calls)


def test_legacy_reassessment_cannot_silently_drop_or_dismiss_without_evidence(edition):
    book, drafts = edition
    context, docs = fr.review_context(book, '001', drafts)
    old = report(context, blocked=True)['findings']
    value = report(context)
    with pytest.raises(ValueError, match='every prior finding'):
        fr.validate_review(value, '001', docs, 0, prior_findings=old)
    value['prior_finding_checks'] = [{'id': 'F1', 'status': 'dismissed', 'reason': 'Optional.',
                                     'finding_ids': [], 'evidence': []}]
    with pytest.raises(ValueError, match='source and revision evidence'):
        fr.validate_review(value, '001', docs, 0, prior_findings=old)
    value['prior_finding_checks'][0]['evidence'] = old[0]['evidence']
    assert fr.validate_review(value, '001', docs, 0, prior_findings=old) == value


def test_material_candidate_still_requires_independent_confirmation(edition):
    book, drafts = edition
    path = book.work_dir / 'fidelity/final_review/001.json'
    value = read_json(path)
    value['findings'][0].update(priority='tradeoff', impact='uncertain')
    atomic_json(path, value)
    revised, label, history = fc.close_review(book, drafts, Provider(decision='rejected'), 1, 'final_review', [])
    assert revised == drafts
    memory = repair_memory.memory(book.work_dir, '001', history, revised['001'])
    assert memory['decisions'][0]['decision'] == 'rejected'
    assert read_json(book.work_dir / fc.PROGRESS)['stop_reason'] == 'no_progress'


def test_historical_package_stays_verifiable_after_new_advisories(edition, tmp_path):
    from forage.pipeline_review import build_package, FILENAME
    book, drafts = edition
    fr.finish(book, drafts, Provider(), 1, 'final_review')
    snapshot = tmp_path / 'legacy'; snapshot.mkdir()
    legacy = build_package(book, 'final_review', phases=[], include_typography=False)
    assert 'typography_version' not in legacy
    atomic_json(snapshot / FILENAME, legacy)
    assert fc._baseline_history(book, snapshot, drafts, 'final_review') == repair_memory.phases(book.work_dir)
    legacy['items'][0]['body'] = 'Tampered history.'
    atomic_json(snapshot / FILENAME, legacy)
    with pytest.raises(ValueError, match='Repair history changed'):
        fc._baseline_history(book, snapshot, drafts, 'final_review')
