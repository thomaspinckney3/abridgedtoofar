"""Meaningful typography checks stay local, conservative, and advisory."""
import json
from dataclasses import asdict
from pathlib import Path

import pytest

from forage.text_structure import analyze_structure, check_structure, paragraph_style


LEFT = 'The evening ended with a quiet farewell.'
RIGHT = 'By morning the traveller had reached home.'


@pytest.mark.parametrize('mark', ['* * *', '---', '________', '⁂', '❦'])
def test_equivalent_section_marks_and_legitimate_cuts(mark):
    source = f'{LEFT}\n\n{mark}\n\n{RIGHT}'
    report = check_structure(source, f'{LEFT}\n\n* * *\n\n{RIGHT}')
    assert report['features'][0]['status'] == 'present'
    assert not report['warnings']
    report = check_structure(source, f'{LEFT}\n\n{RIGHT}')
    assert report['advisory_only']
    assert [w['kind'] for w in report['warnings']] == ['section_break']
    assert not check_structure(source, LEFT)['warnings']
    assert check_structure(source, LEFT)['features'][0]['status'] == 'unassessed'


def test_distant_or_repeated_mark_does_not_hide_missing_boundary():
    source = f'{LEFT}\n\n---\n\n{RIGHT}'
    assert check_structure(source, f'---\n\n{LEFT}\n\n{RIGHT}')['warnings']
    draft = f'{LEFT}\n\n{RIGHT}\n\n{LEFT}\n\n{RIGHT}'
    assert not check_structure(source, draft)['warnings']  # ambiguous anchors


def test_inline_hymn_gap_is_not_a_scene_break():
    source = 'He sang the old familiar prayer\n* * * *\nThen slowly closed his weary eyes.'
    features = analyze_structure(source)['features']
    assert {f['kind'] for f in features} == {'lineated', 'omission'}
    assert paragraph_style(source) == 'lineated'
    assert not check_structure(source, source.replace('* * * *', '⋮'))['warnings']
    warnings = check_structure(source, source.replace('* * * *\n', ''))['warnings']
    assert [w['kind'] for w in warnings] == ['omission']


def test_marker_between_verse_stanzas_keeps_literal_form():
    from forage.text_structure import paragraph_styles
    stanza = 'The moon above the quiet sea\nWas shining on the shore\nThe waves returned again to me'
    assert paragraph_styles([stanza, '* * *', stanza]) == ['lineated'] * 3
    assert not any(f['kind'] == 'section_break' for f in analyze_structure(stanza + '\n\n* * *\n\n' + stanza)['features'])


def test_concealed_names_accept_equivalent_dashes_but_flag_expansion():
    source = 'They went to see Commodore J—— before the evening meal began.'
    assert not check_structure(source, source.replace('J——', 'J----'))['warnings']
    assert not check_structure(source, source.replace('J——', 'J⸺'))['warnings']
    assert check_structure(source, source.replace('J——', 'Jones'))['warnings'][0]['kind'] == 'concealed_name'
    assert not analyze_structure('You and I—why should we quarrel?')['features']
    assert not analyze_structure('“Good heavens, Rita----”')['features']


def test_note_reference_is_linked_and_not_confused_with_section_break():
    source = ('He looked up at the compass* before returning to his solitary vigil.\n\n'
              '*The cabin compass reveals the direction of the ship.')
    assert not check_structure(source, source)['warnings']
    assert {f['kind'] for f in analyze_structure(source)['features']} == {'note_reference'}
    draft = source.split('\n\n')[0]
    assert check_structure(source, draft)['warnings'][0]['kind'] == 'note_reference'
    assert check_structure(source, source.replace('compass*', 'compass'))['warnings']
    different_note = source.replace('The cabin compass reveals the direction of the ship.',
                                    'An entirely unrelated historical note occurs here.')
    assert check_structure(source, different_note)['warnings']
    assert not analyze_structure('*An italic paragraph ends with emphasis.*')['features']


def test_literal_box_cipher_and_lineated_text():
    box = ('***************\n* A notice of mourning for our beloved cat *\n***************')
    assert paragraph_style(box) == 'literal'
    assert {f['kind'] for f in analyze_structure(box)['features']} == {'visual'}
    assert paragraph_style('53‡‡†305))6*;4826)4‡.)4‡);80') == 'literal'
    poem = 'The moon above the quiet sea\n  Was shining on the shore\nThe waves returned again to me'
    assert paragraph_style(poem) == 'lineated'
    assert not check_structure(poem, poem)['warnings']
    assert check_structure(poem, ' '.join(poem.split()))['warnings'][0]['kind'] == 'lineated'
    assert paragraph_style('Ordinary prose, with *emphasis*, stays ordinary.') == 'prose'


def test_inventory_records_exact_source_locations():
    source = f'{LEFT}\n\n---\n\n{RIGHT}'
    f = analyze_structure(source)['features'][0]
    assert f['line'] == 3 and f['paragraph'] == 2
    assert source[f['start']:f['end']] == f['text'] == '---'


def test_real_classic_markers_are_not_all_section_breaks():
    root = Path(__file__).resolve().parents[1]
    gatsby = (root / 'books/gatsby/gatsby.txt').read_text()
    assert sum(f['kind'] == 'section_break' for f in analyze_structure(gatsby)['features']) == 25
    tom = (root / 'books/uncle_toms_cabin/uncle_toms_cabin.txt').read_text()
    start, end = tom.index('“Recordare Jesu pie—'), tom.index('It was evident that the words he had been singing')
    assert any(f['kind'] == 'omission' for f in analyze_structure(tom[start:end])['features'])
    assert not any(f['kind'] == 'section_break' for f in analyze_structure(tom[start:end])['features'])


def test_validation_exposes_advisories_without_changing_draft_status(tmp_path):
    from forage.artifacts import Book, write_json
    from forage.validate import validate_book
    source = f'{LEFT}\n\n---\n\n{RIGHT}'
    path = tmp_path / 'source.txt'; path.write_text(source)
    work = tmp_path / 'work'; (work / 'chapters').mkdir(parents=True); (work / 'segments').mkdir()
    (work / 'chapters/001.md').write_text(source)
    (work / 'segments/001.md').write_text(f'{LEFT}\n\n{RIGHT}')
    book = Book(book_id='sample', source_path=path, metadata={}, work_dir=work)
    report = asdict(validate_book(book, {'segments': [{'id': '001'}]}))
    segment = report['per_segment'][0]
    assert segment['status'] == 'drafted'
    assert segment['structure']['warnings'][0]['kind'] == 'section_break'


def test_instruction_is_small_secondary_and_absent_from_planning():
    from forage.prompts import load_prompt
    names = ['draft_fixed_target', 'revise_fixed_target', 'draft_lean', 'draft_segment',
             'fidelity_repair', 'review_apply_segment', 'coherence_fix_pair']
    for name in names:
        prompt = load_prompt(name)
        text = (prompt.cached_template or '') + prompt.body_template
        note = next(p for p in text.split('\n\n') if p.startswith('As a secondary typography check'))
        assert len(note.split()) <= 40
        assert text.count('As a secondary typography check') == 1
    assert 'As a secondary typography check' not in load_prompt('preservation_plan').body_template


def test_epub_keeps_semantic_rules_verse_breaks_and_preformatted_clues():
    from forage.epub_reader import _split_epub_document
    html = b'<h1>Chapter I</h1><p>First scene.</p><hr/><p>Second scene.</p><p>First verse line<br/>Second verse line<br/>Last verse line</p><pre>   A\n B\n  C</pre>'
    body = _split_epub_document(html)[0]['body']
    assert 'First scene.\n\n* * *\n\nSecond scene.' in body
    assert 'First verse line\nSecond verse line\nLast verse line' in body
    assert '   A\n B\n  C' in body


def test_full_run_review_packages_one_advisory_without_creating_repair_findings(tmp_path):
    from forage.artifacts import Book, write_json
    from forage.pipeline_review import build_package
    source = f'{LEFT}\n\n---\n\n{RIGHT}'
    draft = f'{LEFT}\n\n{RIGHT}'
    root = tmp_path / 'work'; (root / 'segments').mkdir(parents=True)
    (root / 'segments/001.md').write_text(draft)
    paras = draft.split('\n\n')
    write_json(root / 'alignments/001.json', {'source_paragraphs': source.split('\n\n'), 'draft_paragraphs': paras})
    write_json(root / 'fidelity/final_review/001.inputs.json', {'documents': {
        '001.revision': [{'paragraph': i, 'text': p} for i, p in enumerate(paras, 1)]}})
    write_json(root / 'fidelity/final_review/001.json', {'findings': [], 'verdict': 'pass'})
    book = Book('sample', tmp_path / 'source.txt', {}, root)
    package = build_package(book, 'final_review', phases=[])
    assert package['typography_version'] == 1
    assert len(package['items']) == 1
    assert package['items'][0]['priority'] == 'review'
    assert 'section break' in package['items'][0]['body']
    assert json.loads((root / 'fidelity/final_review/001.json').read_text())['findings'] == []
    historical = build_package(book, 'final_review', phases=[], include_typography=False)
    assert 'typography_version' not in historical and historical['items'] == []


def test_proofread_renders_break_without_interpreting_literal_symbols():
    from forage.proofread import _render_chapter
    # The review alignment's text remains untouched; presentation alone changes.
    alignment = {'segment_id': '001', 'source_paragraphs': [LEFT, '---', RIGHT],
                 'draft_paragraphs': [LEFT, '---', RIGHT],
                 'mapping': [{'draft_para': i, 'source_paras': [i], 'note': 'verbatim'} for i in range(3)]}
    rendered = _render_chapter(alignment)
    assert '<hr class="text-section-break"' in rendered
