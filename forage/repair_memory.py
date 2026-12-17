"""Verified repair history and continuity constraints shared by generation/review.

History is replayed against its frozen input before it is trusted. Guards protect
the changes made by confirmed repairs, not unchanged patch locator text.
Source-backed supersessions remain in history for independent review.
"""
from __future__ import annotations

from copy import deepcopy
from difflib import SequenceMatcher
import re

from .artifacts import read_json
from .finding_policy import is_blocking
from .production_state import digest
from .review_anchors import paragraphs
from .target_revision import normalized


def validate_evidence(evidence):
    if not isinstance(evidence, list) or any(
        not isinstance(e, dict) or not isinstance(e.get('document'), str)
        or type(e.get('paragraph')) is not int or e['paragraph'] < 1
        or not isinstance(e.get('quote'), str) or not e['quote'].strip()
        for e in evidence
    ):
        raise ValueError('Invalid pipeline evidence')


def check_quotes(evidence, docs):
    validate_evidence(evidence)
    for citation in evidence:
        try:
            para = docs[citation['document']][citation['paragraph'] - 1]
        except (KeyError, IndexError) as exc:
            raise ValueError('Pipeline evidence references a missing paragraph') from exc
        if (para['paragraph'] != citation['paragraph'] or
                normalized(citation['quote']) not in normalized(para['text'])):
            raise ValueError('Pipeline evidence does not match its reviewed context')


def checked_review(root, label, sid):
    report = read_json(root / 'fidelity' / label / f'{sid}.json')
    context = read_json(root / 'fidelity' / label / f'{sid}.inputs.json')
    for finding in report['findings']:
        check_quotes(finding['evidence'], context['documents'])
    for check in report.get('repair_checks', []):
        check_quotes(check['evidence'], context['documents'])
    for check in report.get('prior_finding_checks', []) + report.get('history_checks', []):
        check_quotes(check['evidence'], context['documents'])
    return report, context


def replay(before, patches):
    spans = []
    for patch in patches:
        old, new = patch['old'], patch['new']
        if not isinstance(old, str) or not old or before.count(old) != 1 or not isinstance(new, str):
            raise ValueError('Repair history has an ambiguous patch')
        start = before.index(old)
        spans.append((start, start + len(old), new, patch))
    spans.sort(key=lambda span: span[0])
    if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        raise ValueError('Repair history has overlapping patches')
    after = before
    for start, end, new, _ in reversed(spans):
        after = after[:start] + new + after[end:]
    return after, spans


def phases(root):
    """Legacy order plus bounded closure rounds, sorted numerically."""
    result = [('initial_review', 'initial_review'), ('repair_review', 'repair_review'),
              ('blocking_closure', 'final_review')]
    for folder in sorted((root / 'repairs').glob('blocking_closure_*'),
                         key=lambda p: int(p.name.rsplit('_', 1)[1])):
        number = int(folder.name.rsplit('_', 1)[1])
        result.append((folder.name, 'release_review' if number == 2 else f'release_review_{number - 1}'))
    result.extend((p.name, p.name) for p in sorted((root / 'repairs').glob('closure_[0-9][0-9][0-9]')))
    return result


def _history(root, sid, selected_phases, *, with_text):
    result, guards = [], []
    previous_after = None
    for phase, review_label in selected_phases:
        path = root / 'repairs' / phase / f'{sid}.json'
        if not path.exists():
            continue
        repair = read_json(path)
        if not repair.get('adjudications') and not repair.get('replacements') and not repair.get('guard_updates'):
            continue
        report, inputs = checked_review(root, repair.get('review_label', review_label), sid)
        for adjudication in repair['adjudications']:
            check_quotes(adjudication['evidence'], inputs['documents'])
        before = '\n\n'.join(p['text'] for p in inputs['documents'][sid + '.revision'])
        after, _ = replay(before, repair['replacements'])
        if paragraphs(after) != paragraphs(path.with_suffix('.md').read_text()):
            raise ValueError('Repair history does not reproduce saved output')
        if with_text and previous_after is not None and paragraphs(before) != paragraphs(previous_after):
            raise ValueError('Repair history does not form a continuous draft lineage')
        previous_after = after
        entry = {'pass': phase, 'findings': report['findings'],
                 'adjudications': repair['adjudications'], 'replacements': repair['replacements'],
                 'remaining_concerns': repair.get('remaining_concerns', [])}
        # Do not change the shape (and immutable package IDs) of legacy entries.
        if repair.get('guard_updates'):
            entry['guard_updates'] = repair['guard_updates']
        guards = evolve_requirements(guards, {**entry, 'before': before}, sid, inputs['documents'])
        if with_text:
            entry.update(before=before, after=after)
        result.append(entry)
    return result, guards


def history(root, sid, selected_phases, *, with_text=False):
    return _history(root, sid, selected_phases, with_text=with_text)[0]


def _occurrences(text, fragment):
    # A guard for "not" must not be satisfied by "knot". Normalize typography,
    # but retain case and internal punctuation, as for protected passages.
    return len(re.findall(r'(?<!\w)' + re.escape(fragment) + r'(?!\w)', normalized(text)))


def _changes(old, new):
    """Token edits with no unchanged locator or dangling quote at either edge."""
    old, new = normalized(old), normalized(new)
    tokens = [list(re.finditer(r"\w+(?:'\w+)*|[^\w\s]", text)) for text in (old, new)]

    def fragment(text, spans, start, end):
        # Punctuation-only edits still get semantic review via their raw patch.
        while start < end and not re.search(r'\w', spans[start][0]):
            start += 1
        while start < end and not re.search(r'\w', spans[end - 1][0]):
            end -= 1
        return text[spans[start].start():spans[end - 1].end()] if start < end else ''

    matcher = SequenceMatcher(None, [t[0] for t in tokens[0]], [t[0] for t in tokens[1]], autojunk=False)
    return [{'before': fragment(old, tokens[0], i, j), 'after': fragment(new, tokens[1], k, l)}
            for tag, i, j, k, l in matcher.get_opcodes() if tag != 'equal']


def requirements(entry):
    confirmed = {a['id']: a for a in entry['adjudications'] if a['decision'] == 'confirmed'}
    findings = {f['id']: f for f in entry['findings']}
    after, spans = replay(entry['before'], entry['replacements'])
    result = []
    for index, (_, _, new, patch) in enumerate(spans):
        ids = [fid for fid in patch.get('finding_ids', []) if fid in confirmed]
        if ids:
            changes, checks = _changes(patch['old'], new), []
            for change in changes:
                added, removed = change['after'], change['before']
                # Ambiguous/common fragments belong to the semantic review;
                # padding them would freeze unrelated prose all over again.
                if added and _occurrences(after, added) == 1:
                    checks.append({'kind': 'present', 'text': added})
                if removed and _occurrences(entry['before'], removed) == 1 and not _occurrences(after, removed):
                    checks.append({'kind': 'absent', 'text': removed})
            result.append({'id': f"{entry['pass']}:R{index + 1}", 'version': 2,
                           'checks': checks, 'changes': changes,
                           'patch': {'old': patch['old'], 'new': new},
                           'pass': entry['pass'], 'finding_ids': ids,
                           'requirements': [findings[fid].get('claim', findings[fid].get('title', fid)) for fid in ids],
                           'reasons': [confirmed[fid]['reason'] for fid in ids]})
    return result


def _satisfied(text, guard):
    return all(bool(_occurrences(text, c['text'])) == (c['kind'] == 'present') for c in guard['checks'])


def missing_requirements(text, guards):
    return [g['id'] for g in guards if not g.get('superseded_by') and not _satisfied(text, g)]


def conflicts(guards):
    """Expose incompatible historical checks instead of asking for both texts."""
    active = [g for g in guards if not g.get('superseded_by')]
    return [{'present': a['id'], 'absent': b['id'], 'text': removed['text']}
            for a in active for b in active if a['id'] != b['id']
            for added in a.get('checks', []) if added['kind'] == 'present'
            for removed in b.get('checks', []) if removed['kind'] == 'absent'
            if _occurrences(added['text'], removed['text'])]


def validate_guard_updates(updates):
    """Shared shape contract for generation, history replay and publication."""
    if not isinstance(updates, list):
        raise ValueError('Repair guard_updates must be an array')
    seen = set()
    for update in updates:
        if (not isinstance(update, dict) or not isinstance(update.get('id'), str)
                or update['id'] in seen or update.get('action') != 'supersede'
                or not isinstance(update.get('reason'), str) or not update['reason'].strip()
                or not isinstance(update.get('finding_ids'), list) or not update['finding_ids']
                or any(not isinstance(fid, str) for fid in update['finding_ids'])
                or len(set(update['finding_ids'])) != len(update['finding_ids'])):
            raise ValueError('Invalid repair guard supersession')
        validate_evidence(update.get('evidence'))
        seen.add(update['id'])


def evolve_requirements(guards, entry, sid, documents):
    """Retain explicit, evidenced supersessions alongside newly confirmed fixes.

    Legacy regressions must remain loadable, so this checks supersession
    provenance but leaves final preservation enforcement to the repair caller.
    """
    updates = entry.get('guard_updates', [])
    validate_guard_updates(updates)
    result = deepcopy(guards)
    prior = {g['id']: g for g in result}
    added = requirements(entry)
    findings = {f['id']: f for f in entry['findings']}
    confirmed = {a['id'] for a in entry['adjudications'] if a['decision'] == 'confirmed'}
    for update in updates:
        guard = prior.get(update['id'])
        if guard is None or guard.get('superseded_by'):
            raise ValueError('Supersession must name an active earlier repair requirement')
        refs = {guard['pass'] + ':' + fid for fid in guard['finding_ids']}
        if any(fid not in confirmed or fid not in findings
               or not (is_blocking(findings[fid]) or findings[fid]['priority'] == 'should_improve')
               or not refs.intersection(findings[fid].get('history_ids', []))
               for fid in update['finding_ids']):
            raise ValueError('Supersession needs confirmed findings that explicitly reconsider the earlier repair')
        check_quotes(update['evidence'], documents)
        if not {sid + '.source', sid + '.revision'} <= {e['document'] for e in update['evidence']}:
            raise ValueError('Supersession needs current central source and revision evidence')
        linked = [p for p in entry['replacements'] if set(update['finding_ids']).intersection(p.get('finding_ids', []))]
        if not linked or any(not any(fid in p.get('finding_ids', []) and normalized(p['old']) != normalized(p['new']) for p in linked)
                             for fid in update['finding_ids']):
            raise ValueError('Supersession needs an actual linked repair patch')
        linked_after, _ = replay(entry['before'], linked)
        if guard.get('checks') and not any(
                _satisfied(entry['before'], {'checks': [c]}) and not _satisfied(linked_after, {'checks': [c]})
                for c in guard['checks']):
            raise ValueError('Supersession patch must change the earlier guarded wording')
        replacement_ids = [g['id'] for g in added if set(g['finding_ids']).intersection(update['finding_ids'])]
        guard['superseded_by'] = {'pass': entry['pass'], 'finding_ids': update['finding_ids'],
                                  'requirements': replacement_ids, 'reason': update['reason'],
                                  'evidence': update['evidence']}
    return result + added


def unresolved_checks(report, guards):
    """A supersession only clears a blocker after an explicit critic assessment."""
    retired = {g['id'] for g in guards if g.get('superseded_by')}
    checks = report.get('repair_checks', [])
    missing = {g['id'] for g in guards} - {c['id'] for c in checks}
    return sorted(missing | {c['id'] for c in checks
                            if c['status'] != ('superseded' if c['id'] in retired else 'preserved')})


def repair_candidates(report, memory, *, blocking_only=False):
    # A should_improve finding can still resolve a blocking guard conflict.
    # Admit only findings that explicitly refer to an unresolved prior decision.
    unresolved = set(memory['missing_requirements']) | set(unresolved_checks(report, memory['requirements']))
    for conflict in memory.get('conflicts', []):
        unresolved.update((conflict['present'], conflict['absent']))
    refs = {g['pass'] + ':' + fid for g in memory['requirements'] if g['id'] in unresolved
            for fid in g['finding_ids']}
    return [f for f in report['findings'] if is_blocking(f) or
            (f['priority'] == 'should_improve' and
             (not blocking_only or refs.intersection(f.get('history_ids', []))))]


def validate_preserved(text, guards):
    missing = missing_requirements(text, guards)
    if missing:
        raise ValueError('Repair undoes confirmed earlier repairs: ' + ', '.join(missing))


def memory(root, sid, selected_phases, current):
    entries, guards = _history(root, sid, selected_phases, with_text=True)
    if entries and paragraphs(entries[-1]['after']) != paragraphs(current):
        raise ValueError(f'Repair history is stale for chapter {sid}')
    decisions = []
    for entry in entries:
        findings = {f['id']: f for f in entry['findings']}
        for decision in entry['adjudications']:
            decisions.append({'id': entry['pass'] + ':' + decision['id'], 'pass': entry['pass'],
                              'finding': findings[decision['id']], 'decision': decision['decision'],
                              'reason': decision['reason'], 'historical_evidence': decision['evidence']})
            if decision.get('routing_feedback'):
                decisions[-1]['routing_feedback'] = decision['routing_feedback']
    return {'decisions': decisions, 'requirements': guards,
            'missing_requirements': missing_requirements(current, guards),
            'conflicts': conflicts(guards),
            'history_digest': digest(entries)}


def disputed_decisions(memory):
    """Every disputed claim needs an explicit current disposition, not an ID guess."""
    return [d for d in memory.get('decisions', []) if d['decision'] in {'rejected', 'uncertain'}]


def validate_history_checks(value, memory, sid, documents):
    """Require current evidence when upholding or reopening earlier dispositions."""
    disputed = {d['id']: d for d in disputed_decisions(memory)}
    checks = value.get('history_checks', [])
    if not isinstance(checks, list) or sorted(c['id'] for c in checks) != sorted(disputed):
        raise ValueError('Review must account for every rejected or uncertain decision exactly once')
    findings = {f['id']: f for f in value['findings']}
    for check in checks:
        decision = disputed[check['id']]
        if check.get('status') not in {'dismissed', 'retained'} or not check.get('reason'):
            raise ValueError('History checks require a disposition and rationale')
        evidence = check.get('evidence', [])
        check_quotes(evidence, {k: [{'paragraph': i, 'text': p} for i, p in enumerate(v, 1)]
                                for k, v in documents.items()})
        if not {sid + '.source', sid + '.revision'} <= {e['document'] for e in evidence}:
            raise ValueError('History checks require current source and revision evidence')
        refs = check.get('finding_ids', [])
        if (not isinstance(refs, list) or any(ref not in findings for ref in refs)
                or bool(refs) != (check['status'] == 'retained')):
            raise ValueError('Retained history checks must link current findings; dismissed ones must not')
        linked = [f for f in value['findings'] if check['id'] in f.get('history_ids', [])]
        if {f['id'] for f in linked} != set(refs):
            raise ValueError('History checks and current finding history_ids must agree')
        if decision['decision'] == 'rejected' and any(not f.get('reopening_reason') for f in linked):
            raise ValueError('Reopening a rejected finding requires new evidence or a changed context')
        earlier = decision.get('finding', {})
        if earlier.get('claim') and any(f.get('axis') == earlier.get('axis') and
                normalized(f.get('claim', '')) == normalized(earlier['claim']) and f not in linked
                for f in value['findings']):
            raise ValueError('A recurring claim must link its earlier disposition even with a new finding ID')


def validate_patch_findings(value, candidates, guards, *, blocking_only=False):
    if not isinstance(value['replacements'], list) or any(
            not isinstance(patch, dict) for patch in value['replacements']):
        raise ValueError('Repair replacements must be an array of patch objects')
    decisions = {a['id']: a['decision'] for a in value['adjudications']}
    known = {f['id'] for f in candidates}
    known_guards = {g['id'] for g in guards if not g.get('superseded_by')}
    covered = set()
    for patch in value['replacements']:
        ids, guard_ids = patch.get('finding_ids', []), patch.get('guard_ids', [])
        if (not isinstance(ids, list) or not isinstance(guard_ids, list)
                or any(not isinstance(fid, str) or fid not in known or decisions.get(fid) != 'confirmed' for fid in ids)
                or any(not isinstance(gid, str) or gid not in known_guards for gid in guard_ids)):
            raise ValueError('Repair patch must reference confirmed findings or existing repair requirements')
        if blocking_only and not ids and not guard_ids:
            raise ValueError('Final repair rounds cannot introduce unrelated optional cuts')
        if patch['old'] == patch['new']:
            raise ValueError('Repair replacement must change the current draft text')
        covered.update(ids)
    if any(a['decision'] == 'confirmed' and a['id'] not in covered for a in value['adjudications']):
        raise ValueError('Every confirmed finding needs an explicit repair patch')
