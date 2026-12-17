"""Conservative, provider-free typography inventory and advisory checks.

These checks never rewrite prose or authorize repairs. A missing mark is only
reported when unique nearby source wording survives on both sides. Otherwise
the result is explicitly unassessed: a cut may have removed its purpose.
"""
from __future__ import annotations

import hashlib
import re


_RULE = re.compile(r"(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,}|[―—]{3,}|[⁂❦❧✦]")
_GAP = re.compile(r"(?:\.[ \t]*){3,}|[…⋮]+")
_NOTE = r"(?:\[\d{1,3}\]|\{\d{1,3}\}|[*†‡])"
_DEFINITION = re.compile(r"(?m)^[ \t]*(" + _NOTE + r")[ \t]*(?=\w)")
# Initials are recognizable without guessing whether a full name followed by
# a long dash is simply interrupted speech (e.g. "Good heavens, Rita----").
_CONCEALED = re.compile(r"\b[A-HJ-Z](?:—{2,}|-{2,}|⸺)(?![\w—-])")
_WORD = re.compile(r"\w+(?:['’]\w+)*")


def _paragraphs(text):
    return list(re.finditer(r"\S[\s\S]*?(?=\n[ \t]*\n|\Z)", text))


def paragraph_style(text: str) -> str:
    """Presentation hints, not an assertion of authorial intent."""
    if _RULE.fullmatch(text.strip()):
        return "section-break"
    lines = [line for line in text.splitlines() if line.strip()]
    # Keep literal borders and symbol-heavy clues out of Markdown interpretation.
    if any(re.match(r"\s*\*\s+\S.*\*\s*$", line) and _WORD.search(line) for line in lines):
        return "literal"
    compact = re.sub(r"\s", "", text)
    if len(compact) >= 16 and sum(c in '*†‡¶;()0123456789' for c in compact) / len(compact) > .65:
        return "literal"
    indents = {len(line) - len(line.lstrip()) for line in lines}
    if len(lines) >= 5 and len(indents) >= 4 and max(len(line.strip()) for line in lines) <= 48:
        return "literal"  # Possible shaped verse; retain it and request review.
    # Source prose is usually hard-wrapped near 70 columns. Short lineated
    # passages and inline omission lines need their line breaks retained.
    if any(_RULE.fullmatch(line.strip()) or _GAP.fullmatch(line.strip()) for line in lines):
        return "lineated"
    if len(lines) >= 3 and max(len(line.strip()) for line in lines) <= 48:
        return "lineated"
    return "prose"


def _words(text):
    return [(m.group().replace('’', "'").casefold(), m.start(), m.end())
            for m in _WORD.finditer(text)]


def paragraph_styles(paragraphs: list[str]) -> list[str]:
    styles = [paragraph_style(p) for p in paragraphs]
    # A symbol-only row within lineated material may elide verse. Keep its
    # literal form instead of asserting that it begins a new narrative scene.
    return ['lineated' if style == 'section-break' and any(
                styles[j] == 'lineated' for j in (i-1, i+1) if 0 <= j < len(styles))
            else style for i, style in enumerate(styles)]


def _anchors(text, start, end):
    before = _words(text[:start])[-8:]
    after = _words(text[end:])[:8]
    return {'before': ' '.join(w[0] for w in before),
            'after': ' '.join(w[0] for w in after)}


def _definitions(text):
    definitions = []
    for m in _DEFINITION.finditer(text):
        # An italic paragraph is not an asterisk footnote.
        line = text[m.end():].split('\n', 1)[0]
        if m.group(1) == '*' and '*' in line:
            continue
        end = re.search(r'\n[ \t]*\n', text[m.end():])
        body = text[m.end():m.end() + end.start()] if end else text[m.end():]
        definitions.append({'marker': m.group(1), 'start': m.start(1), 'body': body})
    return definitions


def analyze_structure(source: str) -> dict:
    """Retain source coordinates and uncertain roles outside the model prompt."""
    features = []
    paragraphs = _paragraphs(source)

    def add(kind, start, end, **extra):
        features.append(dict(kind=kind, start=start, end=end,
            line=source.count('\n', 0, start) + 1,
            paragraph=next((i for i, p in enumerate(paragraphs, 1)
                            if p.start() <= start < p.end()), 1),
            text=source[start:end], **_anchors(source, start, end), **extra))

    for p, style in zip(paragraphs, paragraph_styles([p.group() for p in paragraphs])):
        if style == 'section-break':
            add('section_break', p.start(), p.end())
        elif style in {'literal', 'lineated'}:
            # A border or a gap within verse is part of its enclosing block.
            kind = 'visual' if style == 'literal' else 'lineated'
            add(kind, p.start(), p.end())
            if style != 'literal':
                for m in re.finditer(r'(?m)^.*$', p.group()):
                    if _RULE.fullmatch(m.group().strip()) or _GAP.fullmatch(m.group().strip()):
                        add('omission', p.start() + m.start(), p.start() + m.end())
        elif _GAP.fullmatch(p.group().strip()):
            add('omission', p.start(), p.end())
    for m in _CONCEALED.finditer(source):
        add('concealed_name', m.start(), m.end())
    definitions = _definitions(source)
    definition_starts = {d['start'] for d in definitions}
    for m in re.finditer(_NOTE, source):
        if any(f['kind'] == 'visual' and f['start'] <= m.start() < f['end'] for f in features):
            continue
        if m.start() in definition_starts:
            continue
        matching = [d for d in definitions if d['marker'] == m.group()]
        if not matching or m.start() == 0 or source[m.start()-1].isspace():
            continue
        d = next((d for d in matching if d['start'] > m.start()), matching[-1])
        add('note_reference', m.start(), m.end(),
            definition_line=source.count('\n', 0, d['start']) + 1,
            definition_anchor=' '.join(w[0] for w in _words(d['body'])[:8]))
    features.sort(key=lambda f: (f['start'], f['end'], f['kind']))
    return {'version': 1, 'source_sha256': hashlib.sha256(source.encode()).hexdigest(),
            'features': features}


def _locate(anchor, tokens, *, before):
    """Match a unique four-word end of a nearby source anchor; never guess."""
    words = anchor.split()
    if len(words) < 4:
        return None
    # Prefer words nearest the mark, but tolerate a short adjoining deletion.
    starts = list(range(len(words) - 3))
    if before:
        starts.reverse()
    for start in starts:
        needle = words[start:start+4]
        matches = [i for i in range(len(tokens)-3)
                   if [t[0] for t in tokens[i:i+4]] == needle]
        if len(matches) == 1:
            i = matches[0]
            return tokens[i+3][2] if before else tokens[i][1]
    return None


def _canonical_mark(text):
    return re.sub(r'—{2,}|-{2,}|⸺', '⸺', text.strip())


def check_structure(source: str, draft: str) -> dict:
    """Return bounded-evidence advisories, not new acceptance gates."""
    inventory = analyze_structure(source)
    source_tokens, draft_tokens = _words(source), _words(draft)
    definitions = _definitions(draft)
    checks, warnings = [], []
    for feature in inventory['features']:
        kind, original = feature['kind'], feature['text']
        before = _locate(feature['before'], draft_tokens, before=True)
        after = _locate(feature['after'], draft_tokens, before=False)
        unique_source = all(_locate(feature[side], source_tokens, before=side == 'before') is not None
                            for side in ('before', 'after'))
        bounded = unique_source and before is not None and after is not None and before <= after
        window = draft[before:after] if bounded else ''
        status = 'unassessed'
        reason = ''
        if kind in {'visual', 'lineated'}:
            # The block itself can supply anchors when the surrounding prose is cut.
            tokens = _words(original)
            left = _locate(' '.join(t[0] for t in tokens[:8]), draft_tokens, before=False)
            right = _locate(' '.join(t[0] for t in tokens[-8:]), draft_tokens, before=True)
            if left is not None and right is not None and left < right:
                block = draft[left:right]
                if kind == 'lineated':
                    status = 'present' if '\n' in block else 'review'
                    reason = 'Retained lineated source may have been flattened into prose.'
                else:
                    status = 'review'
                    reason = 'Check the framing or exact symbols of this retained visual passage.'
            elif bounded and kind == 'visual' and window.strip():
                status = 'review'
                reason = 'Unusual visual passage: check its symbols and layout against the source.'
        elif bounded:
            if kind == 'section_break':
                present = any(paragraph_style(p.group()) == 'section-break' for p in _paragraphs(window))
                reason = 'A source section break is absent between retained wording; check the transition.'
            elif kind == 'omission':
                present = bool(re.search(r'\*\s*\*\s*\*|\.{3}|…|⋮', window))
                reason = 'A source omission or fragment marker is absent between retained wording.'
            elif kind == 'concealed_name':
                present = _canonical_mark(original) in _canonical_mark(window)
                reason = 'A deliberately obscured source name changed between retained wording.'
            else:
                matching = [d for d in definitions if d['marker'] == original]
                definition = next((d for d in matching if d['start'] > before),
                                  matching[-1] if matching else None)
                body = _words(definition['body']) if definition else []
                anchor = feature['definition_anchor']
                linked = (_locate(anchor, body, before=False) is not None if len(anchor.split()) >= 4
                          else bool(anchor) and anchor in ' '.join(w[0] for w in body))
                present = original in window and linked
                reason = 'Check the retained passage’s note reference and its corresponding note.'
            status = 'present' if present else 'review'
        check = {**feature, 'status': status}
        checks.append(check)
        if status == 'review':
            warnings.append({'kind': kind, 'source_paragraph': feature['paragraph'],
                             'source_line': feature['line'], 'message': reason})
    return {'version': 1, 'source_sha256': inventory['source_sha256'],
            'draft_sha256': hashlib.sha256(draft.encode()).hexdigest(),
            'advisory_only': True, 'features': checks, 'warnings': warnings}
