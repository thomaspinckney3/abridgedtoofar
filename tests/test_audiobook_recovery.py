"""Offline regressions for interrupted, delayed and chapter-local narration."""
import http.client
import json
import urllib.error
from pathlib import Path

import pytest
from typer.testing import CliRunner

from forage import audiobook, cli, production
from forage.audio_settings import resolve_audio_settings
from .test_audiobook_reuse import narration, manifest, three_chunks


def test_interruption_resumes_completed_chunks(narration, monkeypatch):
    three_chunks(narration)
    synthesize = audiobook.ElevenLabsClient.text_to_speech
    attempts = 0

    def interrupt(self, **request):
        nonlocal attempts
        attempts += 1
        if attempts == 3:
            raise KeyboardInterrupt()
        return synthesize(self, **request)

    monkeypatch.setattr(audiobook.ElevenLabsClient, 'text_to_speech', interrupt)
    with pytest.raises(KeyboardInterrupt):
        narration.run(max_chars=1000)
    saved = json.loads((narration.book.work_dir / 'audiobook/audiobook_manifest.json').read_text())
    assert [c['status'] for c in saved['chunks']] == ['generated', 'generated', 'planned']
    assert saved['generated_count'] == 2 and saved['planned_count'] == 1
    monkeypatch.setattr(audiobook.ElevenLabsClient, 'text_to_speech', synthesize)
    result = narration.run(max_chars=1000)
    assert (result.generated_count, result.skipped_count) == (1, 2)
    assert len(narration.calls) == 3


def test_interrupt_during_repair_preserves_unprocessed_valid_tail(narration, monkeypatch):
    three_chunks(narration)
    narration.run(max_chars=1000)
    three_chunks(narration, first='D')
    synthesize = audiobook.ElevenLabsClient.text_to_speech

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt()

    monkeypatch.setattr(audiobook.ElevenLabsClient, 'text_to_speech', interrupt)
    with pytest.raises(KeyboardInterrupt):
        narration.run(max_chars=1000)
    monkeypatch.setattr(audiobook.ElevenLabsClient, 'text_to_speech', synthesize)
    result = narration.run(max_chars=1000)
    assert (result.generated_count, result.skipped_count) == (2, 1)


def test_interrupt_during_combination_keeps_all_chunk_progress(narration, monkeypatch):
    three_chunks(narration)

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt()

    monkeypatch.setattr(audiobook, 'combine_audio_chunks', interrupt)
    with pytest.raises(KeyboardInterrupt):
        narration.run(max_chars=1000, combine=True)
    monkeypatch.setattr(audiobook, 'combine_audio_chunks', narration.fake_combine)
    result = narration.run(max_chars=1000, combine=True)
    assert (result.generated_count, result.skipped_count) == (0, 3)
    assert result.published_audio_path and len(narration.calls) == 3


def test_checkpoint_failure_stops_further_synthesis(narration, monkeypatch):
    three_chunks(narration)
    write = audiobook._atomic_write_json
    writes = 0

    def fail_checkpoint(*args):
        nonlocal writes
        writes += 1
        if writes == 3:
            raise OSError('checkpoint disk failure')
        return write(*args)

    monkeypatch.setattr(audiobook, '_atomic_write_json', fail_checkpoint)
    with pytest.raises(OSError, match='checkpoint disk failure'):
        narration.run(max_chars=1000)
    assert len(narration.calls) == 2


def test_old_request_ids_never_reenter_requests_and_age_does_not_invalidate_audio(narration):
    three_chunks(narration)
    first = narration.run(max_chars=1000)
    saved = manifest(first)
    saved['generated_at'] = '2020-01-01T00:00:00'
    for entry in saved['chunks']:
        entry['request_id'] = 'expired-provider-id'
        entry['synthesized_at'] = 1
    first.manifest_path.write_text(json.dumps(saved))
    unchanged = narration.run(max_chars=1000)
    assert (unchanged.generated_count, unchanged.skipped_count) == (0, 3)
    three_chunks(narration, last='D')
    changed = narration.run(max_chars=1000)
    assert (changed.generated_count, changed.skipped_count) == (2, 1)
    assert all('previous_request_ids' not in c for c in narration.calls)
    assert narration.calls[-1]['previous_text'] == 'B' * 700


def test_edit_invalidates_only_its_actual_text_neighbors(narration):
    narration.source.write_text('\n\n'.join(c * 700 for c in 'ABCDEF'))
    first = narration.run(max_chars=1000)
    old = manifest(first)
    narration.source.write_text('\n\n'.join(c * 700 for c in 'ABXDEF'))
    result = narration.run(max_chars=1000)
    assert (result.generated_count, result.skipped_count) == (3, 3)
    current = manifest(result)['chunks']
    assert [e['id'] for e in current if e['status'] == 'generated'] == ['0002', '0003', '0004']
    for index in [0, 4, 5]:
        assert current[index]['request_sha256'] == old['chunks'][index]['request_sha256']
        assert current[index]['audio_sha256'] == old['chunks'][index]['audio_sha256']


def test_chapter_growth_does_not_renumber_or_regenerate_later_chapters(narration):
    book = narration.book
    book.work_dir.mkdir(parents=True)
    (book.work_dir / 'plan.json').write_text(json.dumps({'segments': [
        {'id': '001', 'title': 'Chapter One'}, {'id': '002', 'title': 'Chapter Two'},
    ]}))
    def text(first):
        return 'Opening note.\n\nChapter One\n\n' + '\n\n'.join(c * 700 for c in first) + '\n\nChapter Two\n\n' + '\n\n'.join(c * 700 for c in 'CD')
    narration.source.write_text(text('AB'))
    first = narration.run(max_chars=1000)
    before = {c['id']: c for c in manifest(first)['chunks']}
    narration.source.write_text(text('ABEF'))
    after = narration.run(max_chars=1000)
    entries = manifest(after)['chunks']
    assert [e['id'] for e in entries if e['chapter_id'] == 'ch-002'] == ['ch-002-0001', 'ch-002-0002']
    assert all(e['status'] == 'skipped' and e['audio_sha256'] == before[e['id']]['audio_sha256']
               for e in entries if e['chapter_id'] in ('ch-002', 'opening'))
    actual = ' '.join(Path(e['text_path']).read_text().strip() for e in entries)
    assert ' '.join(actual.split()) == ' '.join(text('ABEF').split())
    first_chapter_two = next(c for c in narration.calls if c['text'].startswith('Chapter Two'))
    assert first_chapter_two['previous_text'] is None
    assert next(c for c in narration.calls if c['text'] == 'B' * 700)['next_text'] is None


@pytest.mark.parametrize('headings', [[], ['Unrecognized heading'], ['Shared heading', 'Shared heading'], ['One', 'Two']])
def test_unrecognized_or_ambiguous_chapters_preserve_complete_input(narration, headings):
    narration.book.work_dir.mkdir(parents=True)
    (narration.book.work_dir / 'plan.json').write_text(json.dumps({'segments': [
        {'id': str(i), 'title': title} for i, title in enumerate(headings)
    ]}))
    text = 'Opening.\n\nShared heading\n\nA passage.\n\nOne\n\nAnother passage.\n\nOne\n\nEnding.'
    narration.source.write_text(text)
    result = narration.run(dry_run=True)
    entries = manifest(result)['chunks']
    assert all(e['chapter_id'] is None for e in entries)
    assert ' '.join(text.split()) == ' '.join(' '.join(Path(e['text_path']).read_text() for e in entries).split())


def test_reused_audio_refreshes_chapter_display_metadata(narration):
    narration.book.work_dir.mkdir(parents=True)
    plan_path = narration.book.work_dir / 'plan.json'
    segment = {'id': '001', 'raw_heading': 'Chapter One', 'title': 'An Old Title'}
    plan_path.write_text(json.dumps({'segments': [segment]}))
    narration.source.write_text('Chapter One\n\nUnchanged narration.')
    narration.run()
    segment['title'] = 'A New Title'
    plan_path.write_text(json.dumps({'segments': [segment]}))
    result = narration.run()
    assert result.skipped_count == 1 and len(narration.calls) == 1
    assert manifest(result)['chunks'][0]['chapter_title'] == 'Chapter One - A New Title'


@pytest.mark.parametrize('evidence', ['segments', 'alignments'])
def test_narration_includes_opening_headings_and_a_pause_for_headless_chapters(narration, monkeypatch, evidence):
    book = narration.book
    folder = book.work_dir / evidence
    folder.mkdir(parents=True)
    (book.work_dir / 'plan.json').write_text(json.dumps({
        'title': 'Plan title', 'author': 'A. Writer',
        'segments': [{'id': '001', 'title': 'Existing Heading'}, {'id': '002', 'number': 'II'}],
    }))
    book.metadata['title'] = 'Narrated title'
    for sid, text in [('001', 'The first passage.'), ('002', 'The second passage.')]:
        if evidence == 'segments':
            (folder / f'{sid}.md').write_text(text)
        else:
            (folder / f'{sid}.json').write_text(json.dumps({'draft_paragraphs': [text]}))
    narration.source.write_text('Existing Heading\n\nThe first passage.\n\nThe second passage.')
    pause_paths = []

    def combine(paths, output, *, pause_before, **settings):
        pause_paths.extend(p.name for p in paths if p in pause_before)
        return narration.fake_combine(paths, output, **settings)

    monkeypatch.setattr(audiobook, 'combine_audio_chunks', combine)
    first = narration.run(combine=True)
    assert first.combined_audio_path
    assert [call['text'] for call in narration.calls] == [
        'Narrated title.\n\nBy A. Writer.',
        'Existing Heading\n\nThe first passage.',
        'Chapter 2.\n\nThe second passage.',
    ]
    assert pause_paths == ['ch-002-0001.mp3']
    assert [e['pause_before'] for e in manifest(first)['chunks']] == [False, False, True]
    book.metadata['author'] = 'A different writer'
    second = narration.run(combine=True)
    assert (second.generated_count, second.skipped_count) == (1, 2)
    assert narration.calls[-1]['text'] == 'Narrated title.\n\nBy A different writer.'
    assert pause_paths == ['ch-002-0001.mp3', 'ch-002-0001.mp3']
    narration.source.write_text('Existing Heading\n\nThe first passage.\n\nA different second passage.')
    preview = narration.run(dry_run=True)
    assert len(narration.calls) == 4
    assert all(e['chapter_id'] != 'ch-002' and not e['pause_before'] for e in manifest(preview)['chunks'])
    assert 'A different second passage.' in Path(manifest(preview)['chunks'][-1]['text_path']).read_text()


def test_roman_numerals_are_spoken_as_numbers_only_in_chapter_headings(narration):
    narration.book.work_dir.mkdir(parents=True)
    (narration.book.work_dir / 'plan.json').write_text(json.dumps({'segments': [
        {'id': '001', 'raw_heading': 'I'},
        {'id': '002', 'raw_heading': 'Part IX — The Return'},
        {'id': '003', 'raw_heading': 'I Remember'},
    ]}))
    text = 'I\n\nI went back.\n\nPart IX — The Return\n\nI arrived.\n\nI Remember\n\nI stayed.'
    narration.source.write_text(text)
    result = narration.run()
    assert [call['text'] for call in narration.calls] == [
        'Chapter 1.\n\nI went back.',
        'Part 9 — The Return\n\nI arrived.',
        'I Remember\n\nI stayed.',
    ]
    assert [row['chapter_title'] for row in manifest(result)['chunks']] == [
        'I', 'Part IX — The Return', 'I Remember',
    ]
    assert narration.source.read_text() == text


def test_request_id_conditioned_manifest_requires_new_provenance(narration):
    first = narration.run()
    saved = manifest(first)
    saved['version'] = 2
    first.manifest_path.write_text(json.dumps(saved))
    result = narration.run()
    assert result.generated_count == 1 and result.skipped_count == 0


@pytest.mark.parametrize('cause', ['missing-ffmpeg', 'unsupported-format'])
def test_combine_preflight_prevents_spending_and_preserves_previous_outputs(narration, monkeypatch, cause):
    first = narration.run()
    files = {p: p.read_bytes() for p in first.output_dir.rglob('*') if p.is_file()}
    options = {'combine': True}
    if cause == 'missing-ffmpeg':
        monkeypatch.setattr(audiobook.shutil, 'which', lambda _: None)
    else:
        options['output_format'] = 'pcm_44100'
    with pytest.raises(audiobook.AudiobookError, match='ffmpeg|mp3'):
        narration.run(**options)
    assert len(narration.calls) == 1
    assert all(path.read_bytes() == contents for path, contents in files.items())


def test_dry_run_needs_neither_credentials_nor_ffmpeg(narration, monkeypatch):
    monkeypatch.delenv('ELEVENLABS_API_KEY')
    monkeypatch.setattr(audiobook.shutil, 'which', lambda _: None)
    result = narration.run(voice_id=None, combine=True, dry_run=True)
    assert result.planned_count == 1 and not narration.calls


@pytest.mark.parametrize('failure', [TimeoutError('read timed out'), ConnectionResetError('reset'),
                                    http.client.IncompleteRead(b'partial'), urllib.error.URLError('offline')])
def test_response_read_failures_are_retried(monkeypatch, failure):
    attempts, sleeps = [], []
    class Response:
        headers = {'request-id': 'fixture-id'}
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self):
            attempts.append(1)
            if len(attempts) < 3:
                raise failure
            from tests.audio_fixtures import response
            return response('hello')
    def open_request(request, **kwargs):
        body = json.loads(request.data)
        assert body['previous_text'] == 'Earlier passage'
        assert 'previous_request_ids' not in body
        return Response()
    monkeypatch.setattr(audiobook.urllib.request, 'urlopen', open_request)
    monkeypatch.setattr(audiobook.time, 'sleep', sleeps.append)
    audio, _ = audiobook.ElevenLabsClient('offline-fixture', retries=2).text_to_speech(
        voice_id='fixture', text='hello', model_id=audiobook.DEFAULT_MODEL,
        output_format=audiobook.DEFAULT_OUTPUT_FORMAT, previous_text='Earlier passage')
    assert audio == b'complete audio' and len(attempts) == 3 and sleeps == [0.5, 1.0]


def test_exhausted_timeout_is_reported_without_sleeping_after_final_attempt(monkeypatch):
    attempts, sleeps = [], []
    def timeout(*args, **kwargs):
        attempts.append(1)
        raise TimeoutError('read timed out')
    monkeypatch.setattr(audiobook.urllib.request, 'urlopen', timeout)
    monkeypatch.setattr(audiobook.time, 'sleep', sleeps.append)
    with pytest.raises(audiobook.AudiobookError, match='read timed out'):
        audiobook.ElevenLabsClient('offline-fixture', retries=1).text_to_speech(
            voice_id='fixture', text='hello', model_id=audiobook.DEFAULT_MODEL,
            output_format=audiobook.DEFAULT_OUTPUT_FORMAT)
    assert len(attempts) == 2 and sleeps == [0.5]


def test_same_metadata_resolves_identically_in_cli_and_production(narration, monkeypatch):
    narration.book.metadata['audiobook'] = {
        'voice_id': 'fixture', 'model': 'eleven_flash_v2_5', 'context_chars': 0,
        'voice_settings': {'stability': 0.4, 'use_speaker_boost': False},
        'seed': 0, 'language_code': 'en', 'enable_logging': False, 'combine': False,
        'apply_text_normalization': 'off',
    }
    monkeypatch.setattr(cli, 'load_book', lambda book_id: narration.book)
    result = CliRunner().invoke(cli.app, ['audiobook', 'fixture', '--dry-run'])
    assert result.exit_code == 0, result.output
    saved = json.loads((narration.book.work_dir / 'audiobook/preview/audiobook_manifest.json').read_text())
    settings = production.resolve_options(narration.book, {'outputs': ['audio']})['audio']
    assert {key: saved[key] for key in settings} == settings
    assert settings['context_chars'] == 0 and settings['model_id'] == 'eleven_flash_v2_5'
    assert settings['seed'] == 0 and settings['enable_logging'] is False and settings['combine'] is False


def test_explicit_overrides_preserve_other_voice_settings(narration, monkeypatch):
    narration.book.metadata['audiobook'] = {'voice_id': 'metadata', 'voice_settings': {'stability': 0.4}, 'combine': False}
    monkeypatch.setattr(cli, 'load_book', lambda book_id: narration.book)
    monkeypatch.setenv('FORAGE_AUDIOBOOK_MAX_CHARS', 'invalid-but-overridden')
    result = CliRunner().invoke(cli.app, ['audiobook', 'fixture', '--dry-run', '--voice-id', 'override',
                                         '--speed', '1.1', '--no-speaker-boost', '--max-chars', '1000', '--no-stitch'])
    assert result.exit_code == 0, result.output
    saved = json.loads((narration.book.work_dir / 'audiobook/preview/audiobook_manifest.json').read_text())
    assert saved['voice_id'] == 'override' and saved['max_chars'] == 1000 and saved['stitch'] is False
    assert saved['voice_settings'] == {'stability': 0.4, 'speed': 1.1, 'use_speaker_boost': False}


@pytest.mark.parametrize('metadata', [
    {'model': 'one', 'model_id': 'two'}, {'context_chars': -1}, {'context_chars': True},
    {'max_chars': 0}, {'max_chars': '1000'}, {'seed': -1}, {'seed': True}, {'stitch': 'false'},
    {'voice_settings': []}, {'apply_text_normalization': 'invalid'},
    {'model_id': 'eleven_v3', 'max_chars': 9000}, {'model_id': 'eleven_v3', 'stitch': True},
])
def test_invalid_settings_rejected_before_provider_calls(metadata):
    with pytest.raises(ValueError):
        resolve_audio_settings({'audiobook': metadata})


def test_model_defaults_respect_provider_capabilities():
    settings = resolve_audio_settings({'audiobook': {'model_id': 'eleven_v3'}})
    assert settings['max_chars'] == 5000 and settings['stitch'] is False
    with pytest.raises(ValueError, match='disagree'):
        resolve_audio_settings({'audiobook': {'model_id': 'one', 'model': 'two'}})


def test_workspace_selects_the_intended_edition_without_modifying_original(narration, tmp_path):
    workspace = tmp_path / 'selected-edition'
    directory = workspace / 'books/fixture'
    directory.mkdir(parents=True)
    (directory / 'source.txt').write_text('Original source.')
    (directory / 'abridgment.txt').write_text('The current reviewed edition.')
    before = narration.source.read_bytes()
    result = CliRunner().invoke(cli.app, ['audiobook', 'fixture', '--workspace', str(workspace), '--dry-run'])
    assert result.exit_code == 0, result.output
    saved = json.loads((workspace / 'work/fixture/audiobook/preview/audiobook_manifest.json').read_text())
    assert saved['source_text_path'] == str(directory / 'abridgment.txt')
    assert Path(saved['chunks'][0]['text_path']).read_text() == 'The current reviewed edition.\n'
    assert narration.source.read_bytes() == before


def test_conflicting_copies_require_explicit_input(narration):
    narration.book.work_dir.mkdir(parents=True)
    work = narration.book.work_dir / 'abridgment.txt'
    work.write_text('Different work edition.')
    with pytest.raises(audiobook.AudiobookError, match='--input'):
        narration.run()
    assert not narration.calls
    result = narration.run(input_path=work)
    assert manifest(result)['source_text_path'] == str(work)
    assert narration.calls[0]['text'] == 'Different work edition.'
