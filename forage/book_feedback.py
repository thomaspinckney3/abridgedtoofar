"""Whole-book feedback bound to a frozen edition and routed into chapter repair.

Routing makes critic claims candidates, never confirmed edits. The ordinary
adjudicator, text guards, history replay and independent critics own acceptance.
"""
from copy import deepcopy

from .artifacts import read_json
from .finding_policy import is_blocking
from .book_critic import (_split_synopsis_sentences, material_finding, run_book_critic,
                          validate_targets, validate_context, validate_duplicates)
from .production_state import atomic_json, confined_path, digest, inventory, sha256_file
from .resources import resource_path
from .target_revision import normalized, paragraphs

LATEST = 'book_feedback.json'


def fingerprint(book, drafts):
    return digest({'drafts': drafts, 'plan': read_json(book.work_dir / 'plan.json'),
                   'synopsis': (book.work_dir / 'book_synopsis.md').read_text(),
                   'sources': inventory(book.work_dir, sorted((book.work_dir / 'chapters').glob('*.md'))),
                   'prompt': sha256_file(resource_path('prompts/critic_book.md'))})


def chapter_findings(book, drafts, label):
    """Recover independent claims even when the previous router grouped them."""
    result = {}
    for sid in drafts:
        report = read_json(book.work_dir / 'fidelity' / label / f'{sid}.json')
        result[sid] = [claim for f in report['findings'] for claim in (
            f.get('related_findings', []) if f.get('origin') == 'whole_book' else [f])]
    return result


def repair_decisions(book, drafts, history):
    from .repair_memory import memory
    return [{'chapter': sid, **decision}
            for sid in drafts for decision in memory(book.work_dir, sid, history, drafts[sid])['decisions']
            if decision['finding'].get('origin') == 'whole_book' or decision.get('routing_feedback')]


def assess(book, drafts, generate, label, previous=None, *, history=(), review_label=None):
    path = book.work_dir / 'book_reviews' / f'{label}.json'
    decisions = repair_decisions(book, drafts, history)
    findings = {sid: [f for f in findings if is_blocking(f)]
                for sid, findings in chapter_findings(book, drafts, review_label).items()} if review_label else {}
    findings = {sid: findings for sid, findings in findings.items() if findings}
    report = run_book_critic(book, generate=generate, drafts=drafts, previous=previous, output=path,
                             repair_decisions=decisions, chapter_findings=findings)
    atomic_json(path.with_suffix('.inputs.json'), {'fingerprint': fingerprint(book, drafts),
                                                  'previous': previous, 'repair_decisions': decisions,
                                                  'chapter_findings': findings})
    atomic_json(book.work_dir / LATEST, {'fingerprint': fingerprint(book, drafts),
                                       'report': report, 'report_hash': digest(report)})
    return report


def current_report(book, drafts):
    path = book.work_dir / LATEST
    if not path.exists():
        return None
    value = read_json(path)
    if value['fingerprint'] != fingerprint(book, drafts):
        return None
    if value['report_hash'] != digest(value['report']):
        raise ValueError('Whole-book feedback changed since assessment')
    return value['report']


def _citation(document, quote, texts):
    matches = [i for i, text in enumerate(texts, 1) if normalized(quote) in normalized(text)]
    if not quote.strip() or len(matches) != 1:
        raise ValueError('Book finding evidence does not match a current paragraph')
    return {'document': document, 'paragraph': matches[0], 'quote': quote}


def _source_citations(document, quote, texts):
    """Split an exact multi-paragraph excerpt into valid paragraph citations."""
    normalized_texts = [normalized(t) for t in texts]
    quote = normalized(quote)
    start = ' '.join(normalized_texts).find(quote)
    if not quote or start < 0:
        raise ValueError('Book source evidence is absent from the supplied original')
    end, offset, result = start + len(quote), 0, []
    for number, text in enumerate(normalized_texts, 1):
        left, right = max(start - offset, 0), min(end - offset, len(text))
        if left < right:
            result.append({'document': document, 'paragraph': number, 'quote': text[left:right]})
        offset += len(text) + 1
    return result


def _candidates(book, drafts, report):
    sentences = _split_synopsis_sentences((book.work_dir / 'book_synopsis.md').read_text())
    omitted_ids = {s['id'] for s in read_json(book.work_dir / 'plan.json')['segments']} - set(drafts)
    routed, blocked = {}, []
    for row in report['findings']:
        if not material_finding(row):
            continue
        validate_targets(row, drafts)
        validate_context(row, drafts)
        if not row['context_evidence']:
            blocked.append({'sentence': row['sentence'], 'reason': row['context_blocked_reason']})
            continue
        if not row['repair_targets']:
            blocked.append({'sentence': row['sentence'], 'reason': row['repair_blocked_reason']})
        for target in row['repair_targets']:
            sid = target['chapter']
            evidence = [_citation(sid + '.revision', target['quote'], paragraphs(drafts[sid])),
                        {'document': 'book.synopsis', 'paragraph': row['sentence'],
                         'quote': sentences[row['sentence'] - 1]}]
            for citation in row['context_evidence']:
                partner = citation['chapter']
                evidence.append(_citation(partner + '.revision', citation['quote'], paragraphs(drafts[partner])))
            for citation in row.get('omission_source_evidence', []):
                source_id = citation['segment_id']
                if source_id not in omitted_ids:
                    raise ValueError('Book finding references an unknown omitted source')
                source = confined_path(book.work_dir, f'chapters/{source_id}.md').read_text()
                evidence.extend(_source_citations(source_id + '.source', citation['quote'], paragraphs(source)))
            routed.setdefault(sid, []).append({
                'id': f"B{row['sentence']}", 'origin': 'whole_book', 'book_finding': deepcopy(row),
                'priority': 'must_fix', 'impact': 'meaning_change', 'axis': 'causality_and_setup',
                'title': f"Whole-book continuity: synopsis {row['sentence']}",
                'claim': sentences[row['sentence'] - 1], 'reader_effect': row.get('note') or row['status'],
                'minimal_repair': target['repair'], 'evidence': evidence,
            })
    return routed, blocked


def route(book, drafts, label, report, destination, history):
    """Persist separate, auditable candidate reports without overwriting reviews."""
    from .full_run import review_context
    routed, blocked = _candidates(book, drafts, report)
    independent = chapter_findings(book, drafts, label)
    for row in report['findings']:
        if material_finding(row):
            validate_duplicates(row, independent, drafts)
    reviews = {sid: read_json(book.work_dir / 'fidelity' / label / f'{sid}.json') for sid in drafts}
    if not routed and not any(f.get('origin') == 'whole_book'
                              for review in reviews.values() for f in review['findings']):
        return label, blocked
    if destination == label:
        raise ValueError('Book routing must preserve its input review')
    for sid in drafts:
        review = reviews[sid]
        inputs = read_json(book.work_dir / 'fidelity' / label / f'{sid}.inputs.json')
        # Replace only previous injected proposals, never independent findings.
        review['verdict'] = review.pop('chapter_verdict', review['verdict'])
        review['findings'] = independent[sid]
        additions = routed.get(sid, [])
        occupied = {f['id'] for f in review['findings']}
        # Keep recorded chapter IDs and the usual book IDs. Only new injected
        # candidates are renamed on collision, deterministically for replay.
        for candidate in additions:
            base, suffix = candidate['id'], 2
            while candidate['id'] in occupied:
                candidate['id'] = f'{base}_{suffix}'
                suffix += 1
            occupied.add(candidate['id'])
        grouped = set()
        for candidate in additions:
            links = [link for link in candidate['book_finding'].get('duplicate_chapter_findings', [])
                     if link['chapter'] == sid]
            for link in links:
                if link['id'] in grouped:
                    raise ValueError('A chapter finding cannot be merged into multiple book candidates')
                related = next(f for f in review['findings'] if f['id'] == link['id'])
                candidate.setdefault('related_findings', []).append(deepcopy(related))
                candidate['evidence'].extend(e for e in related['evidence'] if e not in candidate['evidence'])
                grouped.add(link['id'])
        review['findings'] = [f for f in review['findings'] if f['id'] not in grouped] + additions
        if additions:
            review['chapter_verdict'] = review['verdict']
            review['verdict'] = 'needs_repair'
        documents = set(inputs['documents']) | {e['document'] for f in additions for e in f['evidence']}
        context, _ = review_context(book, sid, drafts, history, evidence_documents=documents)
        for candidate in additions:
            refs = {ref for f in candidate.get('related_findings', []) for ref in f.get('history_ids', [])}
            refs.update(d['id'] for d in context['repair_memory']['decisions']
                        if d['finding'].get('origin') == 'whole_book' and
                        d['finding']['book_finding']['sentence'] == candidate['book_finding']['sentence'])
            if refs:
                candidate['history_ids'] = sorted(refs)
        folder = book.work_dir / 'fidelity' / destination
        atomic_json(folder / f'{sid}.json', review)
        atomic_json(folder / f'{sid}.inputs.json', context)
    return destination, blocked
