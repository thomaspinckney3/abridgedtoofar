"""Book-level critic: per-synopsis-sentence verification of the abridgment.

For each of the ~15 sentences in `work/<book>/book_synopsis.md`, checks
whether the assembled abridgment contains evidence of that plot claim.
Each sentence is classified `present | missing | distorted | planned_omission`.
Missing/distorted claims or unproven continuity after a planned omission hold
the book for review. A planned cut is never automatically excused.

Runs against `abridgment.md` when present; falls back to a concatenation
of `segments/NNN.md` with a [PARTIAL] marker so it can run mid-pipeline.
"""

from __future__ import annotations

import json
import re
from collections import Counter

from .artifacts import Book, read_json
from .llm import complete, require_complete_response
from .prompts import load_prompt
from .production_state import atomic_json, confined_path
from .target_revision import normalized, paragraphs

_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)
STATUSES = {'present', 'missing', 'distorted', 'planned_omission'}


def material_finding(row):
    return row['status'] in {'missing', 'distorted'} or (
        row['status'] == 'planned_omission' and row.get('omission_assessment') != 'coherent')


def validate_targets(row, drafts):
    """Route concerns only to retained prose; never silently change the plan."""
    targets = row.get('repair_targets')
    if not isinstance(targets, list):
        raise ValueError('Material book findings require repair_targets')
    if not targets and not str(row.get('repair_blocked_reason') or '').strip():
        raise ValueError('An unroutable book finding needs an explicit blocked reason')
    seen = set()
    for target in targets:
        if not isinstance(target, dict):
            raise ValueError('Invalid book repair target')
        sid, quote = target.get('chapter'), target.get('quote')
        if (not isinstance(sid, str) or sid not in drafts or sid in seen
                or not isinstance(quote, str) or not normalized(quote)
                or sum(normalized(quote) in normalized(p) for p in re.split(r'\n\s*\n', drafts[sid])) != 1
                or not isinstance(target.get('repair'), str) or not target['repair'].strip()):
            raise ValueError('Book repair target needs a retained chapter, exact paragraph quote and repair rationale')
        seen.add(sid)


def validate_context(row, drafts):
    """Locate the retained consequences, independently of the proposed edit site."""
    evidence = row.get('context_evidence')
    if not isinstance(evidence, list):
        raise ValueError('Material book findings require located context_evidence')
    if not evidence and (not isinstance(row.get('context_blocked_reason'), str)
                         or not row['context_blocked_reason'].strip()):
        raise ValueError('Missing retained context requires an explicit context_blocked_reason')
    for citation in evidence:
        if not isinstance(citation, dict):
            raise ValueError('Invalid retained context evidence')
        sid, quote = citation.get('chapter'), citation.get('quote')
        if (sid not in drafts or not isinstance(quote, str) or not normalized(quote)
                or sum(normalized(quote) in normalized(p) for p in re.split(r'\n\s*\n', drafts[sid])) != 1):
            raise ValueError('Context evidence needs a retained chapter ID and unambiguous exact paragraph quote')


def validate_duplicates(row, chapter_findings, drafts):
    seen = set()
    links = row.get('duplicate_chapter_findings', [])
    if not isinstance(links, list) or any(not isinstance(link, dict) for link in links):
        raise ValueError('Duplicate chapter finding links must be an array of objects')
    for link in links:
        key = (link.get('chapter'), link.get('id'))
        finding = next((f for f in chapter_findings.get(key[0], []) if f['id'] == key[1]), None)
        target = next((t for t in row['repair_targets'] if t['chapter'] == key[0]), None)
        if (not finding or not target or key in seen or not isinstance(link.get('reason'), str)
                or not link['reason'].strip()):
            raise ValueError('Duplicate book/chapter findings need a known target finding and rationale')
        target_paragraphs = [number for number, text in enumerate(paragraphs(drafts[key[0]]), 1)
                             if normalized(target['quote']) in normalized(text)]
        # Repeated wording in another paragraph is not the same location. Keep
        # both claims for independent assessment even when their locations match.
        if len(target_paragraphs) != 1 or not any(
                e['document'] == key[0] + '.revision' and e['paragraph'] == target_paragraphs[0] and (
                normalized(e['quote']) in normalized(target['quote']) or
                normalized(target['quote']) in normalized(e['quote'])) for e in finding['evidence']):
            raise ValueError('Duplicate findings must cite the same affected retained passage')
        seen.add(key)


def _parse_json_array(text: str) -> list:
    s = text.strip()
    m = _FENCE_RE.match(s)
    if m:
        s = m.group(1).strip()
    try:
        result = json.loads(s)
    except json.JSONDecodeError:
        try:
            from json_repair import loads as repair_loads
            result = repair_loads(s)
        except Exception:
            start, end = s.find("["), s.rfind("]")
            if start < 0 or end < 0:
                raise
            result = json.loads(s[start:end + 1])
    if not isinstance(result, list):
        raise ValueError(f"expected JSON array, got {type(result).__name__}")
    return result


def _read_abridgment(book: Book) -> tuple[str, bool]:
    """Return (text, is_partial). Prefers assemble's `abridgment.md`; falls
    back to concat of per-segment drafts with is_partial=True.
    """
    abr = book.work_dir / "abridgment.md"
    if abr.exists():
        return abr.read_text(), False
    seg_dir = book.work_dir / "segments"
    parts = []
    for p in sorted(seg_dir.glob("[0-9]*.md")):
        t = p.read_text().strip()
        if t:
            parts.append(t)
    return "\n\n".join(parts), True


def _split_synopsis_sentences(text: str) -> list[str]:
    """Parse the synopsis into individual sentences.

    Handles three formats the summarizer may produce:
      - multi-paragraph prose (current default): paragraph breaks + sentences
      - one sentence per line (legacy bullet-like format)
      - single paragraph of prose (single-call fallback)

    Heuristic: if most non-empty lines end with terminal punctuation AND are
    short (≤200 chars), treat each line as its own sentence (legacy format).
    Otherwise collapse to one string and split on sentence boundaries.
    Leading numeric prefixes like "1. " are stripped.
    """
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []
    # Legacy bullet detection: every line ends with terminal punct and is
    # short. Rare in practice with the new prose prompt, but we preserve the
    # path for old synopsis files.
    short_terminal = sum(1 for ln in lines
                         if len(ln) <= 200 and re.search(r"[.!?][\"\u201d]?$", ln))
    if len(lines) > 1 and short_terminal == len(lines):
        return [re.sub(r"^\d+\.\s*", "", ln) for ln in lines]
    # Prose format — collapse paragraph breaks and split on sentence
    # boundaries. The lookbehind for terminal punctuation + lookahead for a
    # capital / opening quote tolerates ". She" and '." The' without
    # over-splitting on abbreviations like "Dr. Smith".
    collapsed = " ".join(lines)
    sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z"\u201C])', collapsed)
    return [re.sub(r"^\d+\.\s*", "", s).strip() for s in sentences if s.strip()]


def _inclusion_context(book):
    path = book.work_dir / 'plan.json'
    if not path.exists():
        return [], {}
    catalog, omitted = [], {}
    for segment in read_json(path).get('segments', []):
        sid = str(segment['id'])
        included = (segment.get('diegetic_status') == 'diegetic' and not segment.get('skipped')
                    and segment.get('target_word_count', 0) > 0)
        entry = {key: segment.get(key) for key in ('id', 'number', 'title', 'raw_heading', 'notes')}
        entry['included'] = included
        if not included:
            source_path = confined_path(book.work_dir, f'chapters/{sid}.md')
            if source_path.exists():
                entry['source'] = source_path.read_text()
                omitted[sid] = entry['source']
        catalog.append(entry)
    return catalog, omitted


def _validate_omission(row, omitted, abridgment):
    ids = row.get('omitted_segment_ids')
    evidence = row.get('omission_source_evidence')
    if (not isinstance(ids, list) or not ids or any(not isinstance(sid, str) or sid not in omitted for sid in ids)
            or len(set(ids)) != len(ids) or not isinstance(evidence, list)
            or {e.get('segment_id') for e in evidence if isinstance(e, dict)} != set(ids)):
        raise ValueError('Planned omission must cite actual omitted chapters')
    for citation in evidence:
        quote = citation.get('quote') if isinstance(citation, dict) else None
        if not isinstance(quote, str) or not normalized(quote) or normalized(quote) not in normalized(omitted[citation['segment_id']]):
            raise ValueError('Planned omission evidence is absent from the omitted source')
    if row.get('omission_assessment') not in {'coherent', 'breaks_continuity', 'uncertain'} or not row.get('note'):
        raise ValueError('Planned omission needs an explicit continuity assessment')
    if row['omission_assessment'] == 'coherent':
        quotes = row.get('retained_evidence')
        if (not isinstance(quotes, list) or not quotes or any(
                not isinstance(q, str) or not normalized(q) or normalized(q) not in normalized(abridgment) for q in quotes)):
            raise ValueError('Accepting a planned omission requires evidence in the retained abridgment')


def critic_request(book, sentences, abridgment, is_partial, *, drafts=None, previous=None,
                   repair_decisions=(), chapter_findings=None):
    """The actual request is shared by generation and provider-free cache audit."""
    partial_note = (
        "**Note:** the abridgment is PARTIAL — some chapters may not "
        "yet be drafted. Missing material in the partial may reflect "
        "incompleteness rather than preservation failures; note this in "
        "the `note` field for any missing sentence whose content would "
        "plausibly appear in an undrafted chapter."
        if is_partial else "")

    prompt = load_prompt("critic_book")
    inclusion, omitted = _inclusion_context(book)
    rendered = prompt.render(
        sentences=sentences,
        partial_note=partial_note,
        abridgment=abridgment,
        inclusion_plan=json.dumps(inclusion, ensure_ascii=False),
        repair_chapters=json.dumps(drafts, ensure_ascii=False) if drafts is not None else '',
        prior_findings=json.dumps(previous.get('findings', []), ensure_ascii=False) if previous else '',
        repair_decisions=json.dumps(repair_decisions, ensure_ascii=False) if repair_decisions else '',
        chapter_findings=json.dumps(chapter_findings, ensure_ascii=False) if chapter_findings else '',
    )
    return dict(
        prompt=rendered,
        model=prompt.config.get("model", "anthropic:claude-sonnet-5-5"),
        max_tokens=prompt.config.get("max_tokens", 8000),
        cache=False,
        work_dir=book.work_dir,
        stage=f"critic:book:{book.book_id}",
    ), omitted


def run_book_critic(book: Book, *, generate=None, drafts=None, previous=None, output=None,
                    repair_decisions=(), chapter_findings=None) -> dict:
    synopsis_path = book.work_dir / "book_synopsis.md"
    if not synopsis_path.exists():
        raise FileNotFoundError(
            f"no book_synopsis.md — run `forage summarize {book.book_id}` first")
    sentences = _split_synopsis_sentences(synopsis_path.read_text())
    if not sentences:
        raise RuntimeError(f"no sentences parsed from {synopsis_path}")

    if drafts is None:
        abridgment, is_partial = _read_abridgment(book)
    else:
        from .assemble import _with_segment_heading
        plan = read_json(book.work_dir / 'plan.json')
        included = {s['id'] for s in plan['segments'] if s.get('diegetic_status') == 'diegetic'
                    and not s.get('skipped') and s.get('target_word_count', 0) > 0}
        if set(drafts) != included or any(not t.strip() for t in drafts.values()):
            raise ValueError('Book review must cover the complete retained edition')
        abridgment = '\n'.join(_with_segment_heading(s, drafts[s['id']])
                              for s in plan['segments'] if s['id'] in drafts)
        is_partial = False
    if not abridgment.strip():
        raise RuntimeError(
            f"no abridgment content — run `forage draft {book.book_id}` first")
    request, omitted = critic_request(book, sentences, abridgment, is_partial, drafts=drafts, previous=previous,
                                      repair_decisions=repair_decisions, chapter_findings=chapter_findings)

    def validate(verdicts):
        if (not isinstance(verdicts, list) or len(verdicts) != len(sentences)
            or any(not isinstance(v, dict) for v in verdicts)
            or [v.get("sentence") for v in verdicts] != list(range(1, len(sentences) + 1))
            or any(v.get("status") not in STATUSES for v in verdicts)):
            raise ValueError("book critic must return every synopsis sentence once with a valid status")
        grouped = set()
        for row in verdicts:
            if row['status'] == 'planned_omission':
                _validate_omission(row, omitted, abridgment)
            if drafts is not None and material_finding(row):
                validate_targets(row, drafts)
                validate_context(row, drafts)
                validate_duplicates(row, chapter_findings or {}, drafts)
                for link in row.get('duplicate_chapter_findings', []):
                    key = (link['chapter'], link['id'])
                    if key in grouped:
                        raise ValueError('A chapter finding cannot be merged into multiple book candidates')
                    grouped.add(key)
                if row['status'] != 'planned_omission' and row.get('omission_source_evidence'):
                    raise ValueError('Omitted-source evidence requires a planned_omission finding')
            if previous and any(p['sentence'] == row['sentence'] and material_finding(p)
                                for p in previous['findings']) and not material_finding(row):
                quotes = row.get('retained_evidence')
                if (not row.get('resolution_reason') or not isinstance(quotes, list) or not quotes
                        or any(not isinstance(q, str) or not normalized(q)
                               or normalized(q) not in normalized(abridgment) for q in quotes)):
                    raise ValueError('Clearing an earlier book blocker requires current evidence and a resolution reason')
        return verdicts

    if drafts is not None:
        from .full_run import validated_json
        verdicts = validated_json(generate or complete, request, validate, parse=_parse_json_array)
    else:
        resp = (generate or complete)(**request)
        require_complete_response(resp, "book critic")
        verdicts = validate(_parse_json_array(resp.text))
    counts = Counter(v.get("status", "?") for v in verdicts)
    verdict = ("ship"
               if counts.get("missing", 0) == 0 and counts.get("distorted", 0) == 0
               and all(v.get('omission_assessment') == 'coherent' for v in verdicts if v['status'] == 'planned_omission')
               else "hold")

    result = {
        "book_id": book.book_id,
        "verdict": verdict,
        "is_partial": is_partial,
        "synopsis_sentence_count": len(sentences),
        "counts": dict(counts),
        "findings": verdicts,
        "omission_policy": "Planned omissions require source evidence and an assessment of retained continuity.",
    }
    atomic_json(output or book.work_dir / 'book_critic.json', result)
    return result
