"""Shared materiality policy for review, repair selection, and completion.

Priority alone cannot make a concrete comprehension/meaning defect optional.
Legacy nonblocking findings require assessment under the explicit impact
contract; their prose is never classified using keyword guesses.
"""

IMPACTS = {'reader_confusion', 'meaning_change', 'literary_loss', 'optional', 'uncertain'}
MATERIAL_IMPACTS = {'reader_confusion', 'meaning_change', 'uncertain'}
READER_AXES = {'causality_and_setup', 'referents_and_scene', 'dialogue',
               'qualification_and_facts', 'viewpoint_and_revelation', 'interpretive_structure'}


def is_blocking(finding: dict) -> bool:
    # A critic can describe a missing premise accurately but still call it a
    # literary loss. Reader-facing should-improve findings must reach independent
    # adjudication; that label cannot veto their assessment. Coherent tradeoffs
    # and voice-only improvements remain optional.
    return (finding.get('priority') == 'must_fix' or finding.get('impact') in MATERIAL_IMPACTS
            or (finding.get('priority') == 'should_improve' and finding.get('axis') in READER_AXES))


def needs_assessment(finding: dict) -> bool:
    return finding.get('priority') != 'must_fix' and finding.get('impact') not in IMPACTS


def validate_impact(finding: dict) -> None:
    if finding.get('impact') not in IMPACTS:
        raise ValueError('Every finding requires an explicit reader impact classification')
    if is_blocking(finding) and finding['priority'] != 'must_fix':
        finding['reported_priority'] = finding['priority']
        finding['priority'] = 'must_fix'
