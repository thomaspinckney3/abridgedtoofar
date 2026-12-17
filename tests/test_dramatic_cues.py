"""Structured scene cues and editorial migration, entirely offline."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from forage import dramatize as d
from forage.cli import app
from forage.llm import LLMResponse, batch_enabled
from forage.production_state import atomic_json, digest
from tests.test_dramatize import chapter, sample_script


def effect(**overrides):
    return {'id':'sfx_001','kind':'spot','prompt':'Wooden door opening. No voices or music.',
            'duration_seconds':1.5,'loop':False,'prompt_influence':0.3,
            'start':{'beat_id':'beat_0003','edge':'end','quote':'door'},'end':None,
            'mix':{'gain_db':-15,'fade_in_seconds':0.05,'fade_out_seconds':0.2},
            'source_paragraphs':[3],'basis':'explicit', **overrides}


def action(**overrides):
    fields = {
        'kind': 'action', 'prompt': 'A steady sequence of approaching footsteps.', 'duration_seconds': 4,
        'start': {'beat_id': 'beat_0001', 'edge': 'start', 'quote': None},
        'end': {'beat_id': 'beat_0002', 'edge': 'start', 'quote': None},
        'source_paragraphs': [1], 'min_playback_seconds': 3,
        'mix': {'gain_db': -8, 'fade_in_seconds': 0.05, 'fade_out_seconds': 0.5},
    }
    return effect(**(fields | overrides))


def validate(script):
    d.validate_script(script, '006', 3, [d.NARRATOR])


def test_sound_effect_and_ambience_are_valid_and_readable():
    script = sample_script()
    script['scenes'][0]['sound_effects'] = [effect(), effect(id='sfx_002',kind='ambience',loop=True,basis='inferred',
        start={'beat_id':'beat_0001','edge':'start','quote':None},
        end={'beat_id':'beat_0003','edge':'end','quote':None})]
    validate(script)
    text = d.render_script({'title':'Test','script':script})
    assert 'SFX sfx_001' in text and "beat_0003 end of 'door'" in text
    assert 'loop=True' in text and 'gain=-15dB' in text
    assert 'not measured timestamps' in text


@pytest.mark.parametrize("foreground", [True, False, "foreground"])
def test_effect_foreground_is_an_optional_boolean(foreground):
    script = sample_script()
    cue = effect()
    cue['mix']['foreground'] = foreground
    script['scenes'][0]['sound_effects'] = [cue]
    if type(foreground) is bool:
        validate(script)
        text = d.render_script({'title': 'Test', 'script': script})
        assert ('foreground spot' in text) is foreground
    else:
        with pytest.raises(ValueError, match='foreground'):
            validate(script)


@pytest.mark.parametrize('loop', [True, False])
def test_sustained_action_uses_a_time_window_and_preferred_playback(loop):
    script = sample_script()
    script['scenes'][0]['sound_effects'] = [action(loop=loop)]
    validate(script)
    text = d.render_script({'title': 'Test', 'script': script})
    assert 'action; beat_0001 start to beat_0002 start' in text
    assert 'preferred playback 3s' in text


@pytest.mark.parametrize('cue', [
    action(end=None),
    action(end={'beat_id': 'beat_0001', 'edge': 'start', 'quote': None}),
    action(mix={'gain_db': -8, 'fade_in_seconds': 0.05, 'fade_out_seconds': 0}),
    action(min_playback_seconds=0),
    effect(min_playback_seconds=3),
])
def test_invalid_action_contract_is_rejected(cue):
    script = sample_script()
    script['scenes'][0]['sound_effects'] = [cue]
    with pytest.raises(ValueError):
        validate(script)


@pytest.mark.parametrize('damage', ['unknown-beat','wrong-scene','absent-quote','ambiguous-quote','bad-edge',
    'duplicate-id','bad-ref','bad-basis','missing-field','loop-spot','end-spot','no-end-ambience',
    'backwards-ambience','short','long','nan','bool','gain','fades','influence','directions-empty',
    'direction-string','pause-no-duration','duration-non-pause'])
def test_bad_cues_rejected(damage):
    script = sample_script(); scene = script['scenes'][0]
    cue = effect(); scene['sound_effects'] = [cue]
    if damage in ('unknown-beat','wrong-scene'): cue['start']['beat_id'] = 'beat_9999'
    elif damage == 'absent-quote': cue['start']['quote'] = 'knock'
    elif damage == 'ambiguous-quote': cue['start']['quote'] = 'e'
    elif damage == 'bad-edge': cue['start']['edge'] = 'middle'
    elif damage == 'duplicate-id': cue['id'] = 'dir_001'
    elif damage == 'bad-ref': cue['source_paragraphs'] = [4]
    elif damage == 'bad-basis': cue['basis'] = 'invented'
    elif damage == 'missing-field': del cue['prompt']
    elif damage == 'loop-spot': cue['loop'] = True
    elif damage == 'end-spot': cue['end'] = deepcopy(cue['start'])
    elif damage == 'no-end-ambience': cue.update(kind='ambience',loop=True)
    elif damage == 'backwards-ambience': cue.update(kind='ambience',loop=True,end={'beat_id':'beat_0001','edge':'end','quote':None})
    elif damage in ('short','long','nan','bool'): cue['duration_seconds'] = {'short':0.4,'long':31,'nan':float('nan'),'bool':True}[damage]
    elif damage == 'gain': cue['mix']['gain_db'] = 6
    elif damage == 'fades': cue['mix'].update(fade_in_seconds=1,fade_out_seconds=1)
    elif damage == 'influence': cue['prompt_influence'] = 2
    elif damage == 'directions-empty': scene['directions'] = []
    elif damage == 'direction-string': scene['directions'] = ['Quietly']
    elif damage == 'pause-no-duration': scene['directions'][0]['kind'] = 'pause'
    elif damage == 'duration-non-pause': scene['directions'][0]['duration_seconds'] = 1
    with pytest.raises(ValueError): validate(script)


def test_revision_migrates_v1_preserves_provenance_and_reuses_without_model(chapter):
    book, calls, _ = chapter
    result = d.dramatize_chapter(book, '006', execute=True)
    path = Path(result['script_path'])
    old = json.loads(path.read_text())
    old['version'] = 1
    old['script']['scenes'][0]['directions'] = ['Keep the exchange quiet.']
    del old['script']['scenes'][0]['sound_effects']
    old['generated_script_sha256'] = digest(old['script'])
    old['request_sha256'] = 'a' * 64
    atomic_json(path, old)
    previous = path.read_bytes(); previous_hash = hashlib.sha256(previous).hexdigest()
    revised = sample_script(); revised['scenes'][0]['sound_effects'] = [effect()]
    artifact = d.revise_script(book, '006', revised, reason='Add structured production cues.', expected_sha256=previous_hash)
    for key in ('generated_at','generated_script_sha256','request_sha256','model','source'):
        assert artifact[key] == old[key]
    assert artifact['version'] == 2 and artifact['revision']['kind'] == 'editorial'
    assert (book.work_dir / f'radio_play/history/006/{previous_hash}.json').read_bytes() == previous
    assert d.dramatize_chapter(book, '006', execute=True)['status'] == 'reused_edited' and len(calls) == 1
    source = book.work_dir / 'segments/006.md'; source.write_text(source.read_text().replace('house','home'))
    with pytest.raises(ValueError, match='manual edits'): d.dramatize_chapter(book, '006', execute=True)
    with pytest.raises(ValueError, match='unchanged source'):
        d.revise_script(book, '006', revised, reason='Stale edit', expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def test_revision_refuses_concurrent_change(chapter):
    book, _, _ = chapter
    d.dramatize_chapter(book, '006', execute=True)
    with pytest.raises(ValueError, match='changed during editorial'):
        d.revise_script(book, '006', sample_script(), reason='Update', expected_sha256='b'*64)


def test_sound_stage_generates_only_cues_and_reuses_the_revision(chapter, monkeypatch):
    book, _, _ = chapter
    artifact_path = Path(d.dramatize_chapter(book, "006", execute=True)["script_path"])
    original = artifact_path.read_bytes()
    calls = []

    def generate(**call):
        calls.append(call)
        assert batch_enabled() and call["cache"] is False
        prompt = " ".join(call["prompt"].split())
        assert "make a dedicated sound pass" in prompt
        assert "Look for source-described sounds absent from the current plan" in prompt
        assert "nonverbal voices" in prompt
        assert "separate group audible across the cue's span" in prompt
        assert "A setting or mood alone is insufficient evidence for a bed." in prompt
        assert "Omit generic air, hiss" in prompt
        assert "quiet and even beneath speech and through pauses" in prompt
        assert '"foreground": true' in prompt
        assert '`action`' in prompt and 'min_playback_seconds' in prompt
        assert "Tommy approached the house." in prompt
        assert "Another chapter MUST NOT" not in prompt
        payload = {"chapter_id": "006", "scenes": [{"id": "scene_001", "sound_effects": [action()]}]}
        return LLMResponse(json.dumps(payload), "anthropic:fixture", 42, 30, 0, "end_turn")

    monkeypatch.setattr(d, "complete", generate)
    command = ["dramatize-sound", "story", "006", "--workspace", str(book.work_dir.parents[1])]
    runner = CliRunner()
    preview = runner.invoke(app, command)
    assert preview.exit_code == 0 and "planned" in preview.output
    assert not calls and artifact_path.read_bytes() == original

    applied = runner.invoke(app, command + ["--execute"])
    assert applied.exit_code == 0 and "generated" in applied.output
    artifact = d.load_current_script(book, "006")
    expected = sample_script()
    expected["scenes"][0]["sound_effects"] = [action()]
    assert artifact["script"] == expected
    assert artifact["model"] == "fixture-model"
    assert artifact["revision"]["sound_generation"]["model"] == "anthropic:fixture"
    archive = book.work_dir / "radio_play/history/006" / (hashlib.sha256(original).hexdigest() + ".json")
    assert archive.read_bytes() == original
    artifact_path.with_suffix(".txt").unlink()
    replay = runner.invoke(app, command + ["--execute"])
    assert replay.exit_code == 0 and "reused" in replay.output and len(calls) == 1
    assert "sfx_001" in artifact_path.with_suffix(".txt").read_text()


@pytest.mark.parametrize("response", [
    {"chapter_id": "006", "scenes": []},
    {"chapter_id": "006", "scenes": [{"id": "scene_001", "sound_effects": [], "beats": []}]},
    {"chapter_id": "006", "scenes": [{"id": "scene_001", "sound_effects": [effect(id="dir_001")]}]},
])
def test_invalid_sound_response_leaves_the_script_intact(chapter, response):
    book, _, _ = chapter
    path = Path(d.dramatize_chapter(book, "006", execute=True)["script_path"])
    previous = path.read_bytes(), path.with_suffix(".txt").read_bytes()

    def generate(**kwargs):
        return LLMResponse(json.dumps(response), "anthropic:fixture", 42, 30, 0, "end_turn")

    with pytest.raises(ValueError):
        d.refresh_sound_effects(book, "006", execute=True, generate=generate)
    assert (path.read_bytes(), path.with_suffix(".txt").read_bytes()) == previous
