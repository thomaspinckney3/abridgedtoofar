"""Dialogue diagnostics must identify a source-relative loss of narration."""
import json

import pytest

from forage.webapp.store import _dialogue_lint_diagnostics, _looks_like_unattributed_dialogue
from .conftest import BOOK_ID,SEGMENT_ID


@pytest.mark.parametrize('text', [
    '“No you don’t,” interposed Tom quickly. “Myrtle’ll be hurt.”',
    '“Come on,” she urged. “I’ll telephone my sister.”',
    '“Stop.” He raised his hand. “Enough.”',
    '"Come on," she urged. "I\'ll telephone my sister."',
    "‘Come on,’ she urged. ‘I’ll telephone my sister.’",
    '“A speech whose closing quotation mark is missing.',
])
def test_attribution_action_beats_and_uncertain_quotes_are_not_plain_dialogue(text):
    assert not _looks_like_unattributed_dialogue(text)


@pytest.mark.parametrize('text', [
    '“She’s said to be very beautiful.”',
    '"He said that you asked about it."',
    "'Don't say that.'",
    '‘Don’t say that.’',
])
def test_words_inside_speech_are_not_attribution(text):
    assert _looks_like_unattributed_dialogue(text)


def test_original_quote_only_dialogue_does_not_create_an_abridgment_defect():
    draft=['“Hello.”','“How are you?”','“Fine.”']
    assert not _dialogue_lint_diagnostics('sample','001',draft,dict(enumerate(draft)))
    source={0:'“Hello.”',1:'“He said you asked how I was.”',2:'“Fine.”'}
    assert not _dialogue_lint_diagnostics('sample','001',draft,source)


def test_real_loss_is_located_on_changed_paragraph_and_uses_display_numbers():
    draft=['“Hello.”','“How are you?”','“Fine.”']
    source={0:draft[0],1:'“How are you?” Tom raised his glass.',2:draft[2]}
    findings=_dialogue_lint_diagnostics('sample','001',draft,source)
    assert len(findings)==1
    assert findings[0]['draft_passage']==draft[1]
    assert findings[0]['source_has']==source[1]
    assert 'Abridged paragraphs 1-3' in findings[0]['reason']
    assert 'paragraph 2' in findings[0]['reason']
    assert findings[0]['severity']=='major'


def test_gatsby_unchanged_attributions_do_not_trigger_live_api_flag(client,artifact_tree):
    source=['“No you don’t,” interposed Tom quickly. “Myrtle’ll be hurt if you\n'
            'don’t come up to the apartment. Won’t you, Myrtle?”',
            '“Come on,” she urged. “I’ll telephone my sister Catherine. She’s said\n'
            'to be very beautiful by people who ought to know.”',
            '“Well, I’d like to, but—”']
    draft=[source[0].replace('\n',' '),'“Come on,” she urged. “I’ll telephone my sister Catherine.”',source[2]]
    alignment={'source_paragraphs':source,'draft_paragraphs':draft,
               'mapping':[{'draft_para':i,'source_paras':[i],'note':'verbatim' if i!=1 else 'compressed'}
                          for i in range(3)]}
    (artifact_tree/'work'/BOOK_ID/'alignments'/f'{SEGMENT_ID}.json').write_text(json.dumps(alignment))
    chapter=client.get(f'/api/books/{BOOK_ID}/chapters/{SEGMENT_ID}').json()
    assert chapter['blocks'][0]['draft']==draft[0]
    assert not [d for d in chapter['diagnostics'] if d['source']=='dialogue-lint']
