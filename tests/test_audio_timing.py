"""Timestamp provider contract, durable sidecars and portable publication."""
import base64
import hashlib
import json
from pathlib import Path

import pytest

from forage import audiobook
from forage.audio_timing import decode_speech_response
from tests.audio_fixtures import timing, response
from tests.test_audiobook_reuse import narration, manifest


def test_timestamp_request_decodes_original_and_normalized_alignment(monkeypatch):
    text = 'I paid $2.'
    body = json.loads(response(text))
    body['normalized_alignment'] = timing('I paid two dollars.')['alignment']
    requests = []
    class Response:
        headers = {'request-id': 'timed-request', 'character-cost': '10'}
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self): return json.dumps(body).encode()
    def urlopen(request, **kwargs):
        requests.append(request)
        return Response()
    monkeypatch.setattr(audiobook.urllib.request, 'urlopen', urlopen)
    audio, metadata = audiobook.ElevenLabsClient('fixture').text_to_speech(
        voice_id='voice/one', text=text, model_id='eleven_multilingual_v2', output_format='mp3_44100_128')
    assert '/voice%2Fone/with-timestamps?' in requests[0].full_url
    assert requests[0].get_header('Accept') == 'application/json'
    assert audio == b'complete audio' and metadata['request_id'] == 'timed-request'
    assert ''.join(metadata['timing']['alignment']['characters']) == text
    assert ''.join(metadata['timing']['normalized_alignment']['characters']) == 'I paid two dollars.'


@pytest.mark.parametrize('damage', ['null', 'missing', 'length', 'nan', 'negative', 'backwards',
                                    'end-before-start', 'text', 'bool', 'base64', 'empty-audio', 'normalized'])
def test_invalid_timestamp_responses_rejected(damage):
    body = json.loads(response('Hello.'))
    alignment = body['alignment']
    if damage == 'null': body['alignment'] = None
    elif damage == 'missing': del body['alignment']
    elif damage == 'length': alignment['character_end_times_seconds'].pop()
    elif damage == 'nan': alignment['character_start_times_seconds'][0] = float('nan')
    elif damage == 'negative': alignment['character_start_times_seconds'][0] = -1
    elif damage == 'backwards': alignment['character_end_times_seconds'][1] = 0
    elif damage == 'end-before-start': alignment['character_end_times_seconds'][-1] = 0.45
    elif damage == 'text': alignment['characters'][0] = 'J'
    elif damage == 'bool': alignment['character_start_times_seconds'][0] = False
    elif damage == 'base64': body['audio_base64'] = '!not-base64!'
    elif damage == 'empty-audio': body['audio_base64'] = ''
    elif damage == 'normalized': body['normalized_alignment'] = {'characters': []}
    with pytest.raises(ValueError, match='timestamp response'):
        decode_speech_response(json.dumps(body).encode(), 'Hello.')


@pytest.mark.parametrize('damage', ['missing', 'tampered', 'wrong-text', 'wrong-audio', 'wrong-request', 'bad-alignment'])
def test_resume_requires_intact_matching_timing(narration, damage):
    first = narration.run()
    entry = manifest(first)['chunks'][0]
    path = Path(entry['timing_path'])
    if damage == 'missing': path.unlink()
    elif damage == 'tampered': path.write_bytes(b'bad timing')
    else:
        document = json.loads(path.read_text())
        key = {'wrong-text':'text_sha256', 'wrong-audio':'audio_sha256', 'wrong-request':'request_sha256'}.get(damage)
        if key: document[key] = 'a' * 64
        else: document['alignment']['character_start_times_seconds'][0] = -1
        path.write_text(json.dumps(document))
        # A rehashed file still must be bound to this exact text/audio/request.
        saved = manifest(first)
        saved['chunks'][0].update(timing_size=path.stat().st_size, timing_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        first.manifest_path.write_text(json.dumps(saved))
    result = narration.run()
    assert result.generated_count == 1 and result.skipped_count == 0
    document = json.loads(path.read_text())
    assert document['time_base'] == 'clip'
    assert ''.join(document['alignment']['characters']) == narration.calls[-1]['text']


def test_failed_timing_replace_restores_audio_text_and_timing(narration, monkeypatch):
    result = narration.run()
    entry = manifest(result)['chunks'][0]
    paths = [Path(entry[k]) for k in ('audio_path','text_path','timing_path')]
    before = {p: p.read_bytes() for p in paths}
    replace = Path.replace
    def fail_timing(path, target):
        if path.name == '2.new': raise OSError('timing disk failure')
        return replace(path, target)
    monkeypatch.setattr(Path, 'replace', fail_timing)
    result = narration.run(overwrite=True)
    assert result.error_count == 1
    assert {p:p.read_bytes() for p in paths} == before


def test_missing_timing_from_provider_does_not_publish_audio(narration, monkeypatch):
    monkeypatch.setattr(audiobook.ElevenLabsClient, 'text_to_speech', lambda *a, **k: (b'audio', {}))
    result = narration.run()
    assert result.error_count == 1 and result.generated_count == 0
    assert not list((result.output_dir / 'audio').glob('*.mp3'))


from tests.test_publication import publication_input, _add_media
from forage import publication, review_package
from forage.media import target_revision, validate_media_manifest
from forage.production_state import inventory, sha256_file


def test_timing_in_snapshot_and_review_package(publication_input, tmp_path):
    book, options = publication_input
    target = _add_media(book, options, 'audio')
    path = book.work_dir / 'audio/001.timing.json'
    path.write_text(json.dumps(timing('An abridged book.')))
    target.update(timing_path='audio/001.timing.json', timing_sha256=sha256_file(path))
    target['revision'] = target_revision(target)
    with pytest.raises(ValueError, match='timing is absent'):
        publication.snapshot_revision(book, **options)
    options['outputs'] += inventory(book.work_dir, [target['timing_path']])
    result = publication.snapshot_revision(book, **options)
    root = Path(result['path'])
    assert (root / target['timing_path']).read_bytes() == path.read_bytes()
    packaged = tmp_path / 'packaged'; packaged.mkdir()
    review_package._stage_media(root, packaged, book.book_id)
    assert (packaged / target['timing_path']).read_bytes() == path.read_bytes()
    (packaged / target['timing_path']).write_text('tampered')
    with pytest.raises(ValueError, match='hash mismatch'):
        validate_media_manifest(options['media_index'], packaged)
