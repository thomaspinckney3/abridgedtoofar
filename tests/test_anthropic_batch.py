"""Offline batch submission, recovery, cost and command contracts."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from forage import anthropic_batch as b, llm
from forage.cli import app
from forage.full_run import Journal
from forage.production_state import digest


def message(params):
    text = params['messages'][0]['content']
    if not isinstance(text, str):
        text = text[-1]['text']
    return {'id':'msg_test', 'type':'message', 'role':'assistant', 'model':params['model'],
            'content':[{'type':'text','text':'reply: ' + text}], 'stop_reason':'end_turn',
            'stop_sequence':None, 'usage':{'input_tokens':100,'output_tokens':10,
                'cache_read_input_tokens':20, 'cache_creation_input_tokens':40}}


class FakeClient:
    def __init__(self):
        self.created, self.retrieved, self.downloaded, self.counted = [], [], [], []
        self.jobs = {}
        self.processing_status = 'ended'
        self.create_error = self.retrieve_error = self.results_error = None
        self.kind = 'succeeded'
        self.api_key = 'offline-secret'
        self.messages = SimpleNamespace(batches=SimpleNamespace(create=self.create, retrieve=self.retrieve, results=self.results),
                                        count_tokens=self.count, stream=self.forbidden)

    def forbidden(self, **kwargs):
        pytest.fail('batch mode must never stream')

    def with_options(self, **kwargs):
        assert kwargs == {'max_retries':0}
        return self

    def count(self, **params):
        self.counted.append(params)
        return SimpleNamespace(input_tokens=100)

    def create(self, *, requests):
        self.created.append(deepcopy(requests))
        if self.create_error: raise self.create_error
        batch_id = 'msgbatch_' + str(len(self.created))
        self.jobs[batch_id] = deepcopy(requests)
        return SimpleNamespace(id=batch_id)

    def retrieve(self, batch_id):
        self.retrieved.append(batch_id)
        if self.retrieve_error: raise self.retrieve_error
        assert batch_id in self.jobs
        return SimpleNamespace(id=batch_id, processing_status=self.processing_status)

    def results(self, batch_id):
        self.downloaded.append(batch_id)
        for index, request in enumerate(reversed(self.jobs[batch_id])):
            if index and self.results_error: raise self.results_error
            kind = self.kind(request) if callable(self.kind) else self.kind
            result = {'type':kind}
            if kind == 'succeeded': result['message'] = message(request['params'])
            elif kind == 'errored': result['error'] = {'type':'invalid_request_error', 'message':'bad request'}
            value = {'custom_id':request['custom_id'],'result':result}
            yield SimpleNamespace(model_dump=lambda value=value, **kw: value)


def params(text='hello'):
    return llm.anthropic_params(prompt=text, model_id='claude-opus-5-5')


def transport(tmp_path, client, **kwargs):
    return b.BatchTransport(b.BatchStore(tmp_path, client, poll_seconds=.001, wait_seconds=.01), **kwargs)


def test_concurrent_requests_share_batch_and_match_unordered_results(tmp_path):
    client = FakeClient(); sender = transport(tmp_path, client, collect_seconds=.05)
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(sender.complete, params(text)) for text in ('one','two','three')]
        assert [f.result()['content'][0]['text'] for f in futures] == ['reply: one','reply: two','reply: three']
    assert len(client.created) == 1 and len(client.created[0]) == 3
    counts = (len(client.created),len(client.retrieved),len(client.downloaded))
    assert transport(tmp_path, client, collect_seconds=0).complete(params('two'))['model'] == 'claude-opus-5-5'
    assert counts == (len(client.created),len(client.retrieved),len(client.downloaded))
    assert 'offline-secret' not in ''.join(p.read_text() for p in tmp_path.rglob('*.json'))


def test_duplicate_concurrent_requests_are_charged_once(tmp_path):
    client = FakeClient(); sender = transport(tmp_path, client, collect_seconds=.05)
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(sender.complete, params()) for _ in range(3)]
        assert all(f.result()['content'] for f in futures)
    assert len(client.created) == 1 and len(client.created[0]) == 1


def test_lost_poll_resumes_existing_batch_even_in_new_transport(tmp_path):
    client = FakeClient(); client.retrieve_error = ConnectionError('lost poll')
    with pytest.raises(b.BatchError, match='resume'):
        transport(tmp_path, client).complete(params())
    client.retrieve_error = None
    assert transport(tmp_path, client).complete(params())['content']
    assert len(client.created) == 1 and client.retrieved == ['msgbatch_1','msgbatch_1']


def test_lost_results_download_is_retrieved_again_without_submission(tmp_path):
    client = FakeClient(); client.results_error = ConnectionError('partial JSONL')
    store = b.BatchStore(tmp_path, client)
    with pytest.raises(b.BatchError, match='retrieve'):
        store.complete_many([params('one'),params('two')])
    client.results_error = None
    assert len(store.complete_many([params('two'),params('one')])) == 2
    assert len(client.created) == 1 and len(client.downloaded) == 2


def test_lost_submit_response_is_not_retried_and_can_be_attached(tmp_path, monkeypatch):
    client = FakeClient(); sender = transport(tmp_path, client)
    write = b.atomic_json
    def lose_id(path, value):
        if value.get('status') == 'in_progress': raise OSError('lost checkpoint')
        write(path, value)
    monkeypatch.setattr(b, 'atomic_json', lose_id)
    with pytest.raises(b.BatchError, match='submission'):
        sender.complete(params())
    monkeypatch.setattr(b, 'atomic_json', write)
    job = sender.store.status()[0]
    assert job['status'] == 'submitting' and job['batch_id'] is None
    with pytest.raises(b.BatchError, match='unknown'):
        sender.complete(params())
    with pytest.raises(b.BatchError, match='ambiguous'):
        sender.store.retry_failed(job['id'])
    assert len(client.created) == 1
    sender.store.attach(job['id'], 'msgbatch_1')
    assert sender.complete(params())['content']
    assert len(client.created) == 1


@pytest.mark.parametrize('kind', ['errored','canceled','expired'])
def test_terminal_failures_require_explicit_retry_and_keep_successes(tmp_path, kind):
    client = FakeClient(); store = b.BatchStore(tmp_path, client)
    client.kind = lambda request: kind if request['params']['messages'][0]['content']=='bad' else 'succeeded'
    result = store.complete_many([params('good'),params('bad')])
    assert result[digest(params('bad'))]['type'] == kind
    sender = b.BatchTransport(store, collect_seconds=0)
    with pytest.raises(b.BatchError, match=kind): sender.complete(params('bad'))
    assert len(client.created) == 1
    job = store.status()[0]
    assert store.retry_failed(job['id']) == 1
    assert store.retry_epoch(params('bad')) == 1 and store.retry_epoch(params('good')) == 0
    assert store.retry_failed(job['id']) == 0
    client.kind = 'succeeded'
    assert sender.complete(params('good'))['content']
    assert sender.complete(params('bad'))['content']
    assert len(client.created) == 2 and len(client.created[1]) == 1
    assert len(store.status()) == 2  # Failed evidence retained.


def test_poll_timeout_preserves_provider_job(tmp_path):
    client = FakeClient(); client.processing_status = 'in_progress'
    sender = transport(tmp_path, client, collect_seconds=0)
    with pytest.raises(b.BatchError, match='still processing'): sender.complete(params())
    job = sender.store.status()[0]
    with pytest.raises(b.BatchError, match='pending'): sender.store.retry_failed(job['id'])
    client.processing_status = 'ended'
    assert sender.complete(params())['content'] and len(client.created) == 1


def test_explicit_http_rejection_can_be_retried(tmp_path):
    client = FakeClient(); error = RuntimeError('invalid request'); error.status_code = 400
    client.create_error = error
    sender = transport(tmp_path, client, collect_seconds=0)
    with pytest.raises(b.BatchError): sender.complete(params())
    job = sender.store.status()[0]
    assert job['status'] == 'rejected'
    with pytest.raises(b.BatchError, match='rejected'): sender.complete(params())
    assert len(client.created) == 1
    assert sender.store.retry_failed(job['id']) == 1
    client.create_error = None
    assert sender.complete(params())['content'] and len(client.created) == 2


def test_mismatched_or_missing_result_ids_never_accepted(tmp_path):
    client = FakeClient(); sender = transport(tmp_path, client, collect_seconds=0)
    results = client.results
    def wrong(batch_id):
        row = next(results(batch_id)).model_dump()
        row['custom_id'] = 'unrelated'
        yield SimpleNamespace(model_dump=lambda **kw: row)
    client.messages.batches.results = wrong
    with pytest.raises(b.BatchError, match='custom_id'): sender.complete(params())
    client.messages.batches.results = lambda _: iter([])
    with pytest.raises(b.BatchError, match='incomplete'): sender.complete(params())
    client.messages.batches.results = results
    assert sender.complete(params())['content'] and len(client.created) == 1


def test_changed_parameters_create_a_new_request(tmp_path):
    client = FakeClient(); sender = transport(tmp_path, client, collect_seconds=0)
    sender.complete(params())
    changed = params(); changed['max_tokens'] += 1
    sender.complete(changed)
    assert len(client.created) == 2


def test_llm_batch_routing_prompt_cache_and_usage(tmp_path, monkeypatch):
    import anthropic
    client = FakeClient()
    monkeypatch.setattr(anthropic, 'Anthropic', lambda **kw: client)
    monkeypatch.delenv('FORAGE_REPLAY', raising=False)
    with llm.batch_mode(True):
        reply = llm.complete(prompt='tail', cached_prompt='stable prefix', model='anthropic:claude-opus-5-5',
                             system='system', thinking='medium', max_tokens=8192, work_dir=tmp_path)
    submitted = client.created[0][0]['params']
    assert submitted['messages'][0]['content'][0]['cache_control'] == {'type':'ephemeral'}
    assert submitted['thinking'] == {'type':'adaptive'} and submitted['system'] == 'system'
    assert reply.text == 'reply: tail' and reply.transport == 'batch'
    assert (reply.input_tokens,reply.output_tokens,reply.cache_read_tokens,reply.cache_write_tokens) == (100,10,20,40)
    assert json.loads((tmp_path/'llm_calls.jsonl').read_text())['transport'] == 'batch'


def test_batch_mode_keeps_stream_default_and_openai_path(monkeypatch):
    monkeypatch.delenv('FORAGE_ANTHROPIC_BATCH', raising=False)
    monkeypatch.delenv('FORAGE_REPLAY', raising=False)
    response = llm.LLMResponse('ok','fixture',1,1,0,'stop')
    called=[]
    monkeypatch.setattr(llm,'_anthropic',lambda **kw: called.append('stream') or response)
    monkeypatch.setattr(llm,'_openai',lambda **kw: called.append('openai') or response)
    llm.complete(prompt='test',model='anthropic:test')
    with llm.batch_mode(True): llm.complete(prompt='test',model='openai:test')
    assert called == ['stream','openai'] and llm.batch_enabled() is False


def test_replay_hit_skips_batch_submission(tmp_path, monkeypatch):
    monkeypatch.setenv('FORAGE_REPLAY','1'); monkeypatch.setattr(llm,'REPLAY_DIR',tmp_path)
    monkeypatch.delenv('FORAGE_WORKSPACE',raising=False); monkeypatch.delenv('FORAGE_WORK_DIR',raising=False)
    key = llm.replay_key_for_request('anthropic:fixture',None,None,'test',4096,None)
    llm._replay_save(key,'anthropic:fixture',llm.LLMResponse('saved','anthropic:fixture',1,1,0,'end_turn'),'test')
    monkeypatch.setattr(llm,'_anthropic_batch',lambda **kw: pytest.fail('cache hit submitted a batch'))
    with llm.batch_mode(True): assert llm.complete(prompt='test',model='anthropic:fixture').text == 'saved'


def test_batch_transport_error_never_invokes_draft_fallback(monkeypatch, tmp_path):
    from forage import drafter
    calls=[]
    def fail(**kwargs):
        calls.append(kwargs); raise b.BatchError('pending batch')
    monkeypatch.setattr(drafter,'complete',fail)
    with pytest.raises(b.BatchError):
        drafter._complete_draft_with_exception_fallback(book=SimpleNamespace(work_dir=tmp_path),
            prompt='test',cached_prompt=None,model='anthropic:test',active_model='anthropic:test',system='test',
            max_tokens=4000,temperature=None,cache=False,thinking=None,stage='draft',fallback_stage='fallback')
    assert len(calls)==1


def test_full_runner_batch_costs_and_durable_resume(tmp_path):
    client=FakeClient(); client.retrieve_error=ConnectionError('lost poll')
    first=Journal(tmp_path,client=client,batch=True)
    with pytest.raises(b.BatchError): first(prompt='test')
    assert first.totals()['attempts']==1 and first.totals()['unsettled_reserve_usd'] > 0
    client.retrieve_error=None
    second=Journal(tmp_path,client=client,batch=True,max_usd=0,max_calls=0)
    response=second(prompt='test')
    expected=(100*4+10*20+40*5+20*.2)/1_000_000*.5
    assert second.totals()['cost_usd'] == pytest.approx(expected)
    assert response.transport=='batch' and second.totals()['attempts']==1
    assert len(client.created)==len(client.counted)==1
    assert 'service_tier' not in client.created[0][0]['params']


def test_full_runner_retry_is_a_new_bounded_attempt(tmp_path):
    client=FakeClient(); client.kind='expired'
    first=Journal(tmp_path,client=client,batch=True)
    with pytest.raises(b.BatchError): first(prompt='test')
    store=first.batch_transport.store
    store.retry_failed(store.status()[0]['id'])
    client.kind='succeeded'
    with pytest.raises(RuntimeError,match='bound'):
        Journal(tmp_path,client=client,batch=True,max_calls=1)(prompt='test')
    assert len(client.created)==1
    response=Journal(tmp_path,client=client,batch=True,max_calls=2)(prompt='test')
    assert response.text and len(client.created)==2
    assert first.totals()['attempts']==2 and first.totals()['unsettled_reserve_usd'] > 0


def test_full_runner_batches_ready_workers_and_enforces_reservations(tmp_path):
    client=FakeClient(); journal=Journal(tmp_path,client=client,batch=True,max_calls=2)
    journal.batch_transport.collect_seconds=.05
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(journal,prompt=text) for text in ('one','two')]
        assert all(f.result().text for f in futures)
    assert len(client.created)==1 and len(client.created[0])==2
    with pytest.raises(RuntimeError,match='bound'): journal(prompt='three')
    assert len(client.created)==1


def test_cli_options_and_context_reset(monkeypatch, tmp_path):
    from forage import production
    seen=[]
    monkeypatch.delenv('FORAGE_ANTHROPIC_BATCH',raising=False)
    monkeypatch.setattr('forage.cli.load_book',lambda *a,**kw: object())
    def plan(book, options):
        seen.append(llm.batch_enabled(options.get('batch')))
        return {'stages':{},'success':True,'anthropic_transport':'batch' if seen[-1] else 'stream'}
    monkeypatch.setattr(production,'plan_production',plan)
    runner=CliRunner()
    for args in (['--batch','run','fixture'],['run','fixture','--batch'],['run','fixture']):
        result=runner.invoke(app,args); assert result.exit_code==0, result.output
    assert seen==[True,True,False] and llm.batch_enabled() is False
    monkeypatch.setenv('FORAGE_ANTHROPIC_BATCH','1')
    assert runner.invoke(app,['run','fixture','--no-batch']).exit_code==0
    assert seen[-1] is False
    result=runner.invoke(app,['batch-status','--state-dir',str(tmp_path/'absent')])
    assert result.exit_code==0 and not (tmp_path/'absent').exists()


@pytest.mark.parametrize('value',['bad','true',''])
def test_invalid_batch_env_fails_clearly(monkeypatch,value):
    monkeypatch.setenv('FORAGE_ANTHROPIC_BATCH',value)
    with pytest.raises(ValueError,match='0 or 1'): llm.batch_enabled()


def test_batch_construction_failure_is_not_an_ordinary_fallback_error(monkeypatch):
    monkeypatch.delenv('FORAGE_REPLAY',raising=False)
    def bad(**kw): raise ValueError('invalid provider configuration')
    monkeypatch.setattr(llm,'_anthropic_batch',bad)
    with llm.batch_mode(True), pytest.raises(b.BatchError,match='no streaming fallback'):
        llm.complete(prompt='test',model='anthropic:fixture')


def test_batch_configuration_does_not_leak_after_validation_failure(tmp_path):
    with pytest.raises(ValueError):
        with llm.production_context({'DRAFT':'bad'},tmp_path,batch='bad'): pass
    assert llm._RUN_MODELS.get() is None and llm._RUN_REPLAY.get() is None


def test_production_persists_batch_mode_without_changing_content_settings(tmp_path, monkeypatch):
    from tests.test_production_runner import pipeline, run_ok
    from forage.production import resolve_options, _stage_settings, _reusable_options
    from forage.artifacts import Book
    for key in ('FORAGE_MODEL','FORAGE_ANTHROPIC_BATCH'):
        monkeypatch.delenv(key,raising=False)
    book=Book('test',tmp_path/'source.txt',{},tmp_path/'work/test')
    streaming=resolve_options(book,{'batch':False})
    batched=resolve_options(book,{'batch':True})
    assert _reusable_options(batched)['batch'] is True
    assert _stage_settings(streaming,'draft')==_stage_settings(batched,'draft')
    with pytest.raises(ValueError,match='boolean'): resolve_options(book,{'batch':'yes'})


def test_batch_state_cannot_enter_publication():
    from forage.publication import _allowed_output
    with pytest.raises(ValueError,match='private'):
        _allowed_output('.batches/jobs/012345.json')


def test_interrupt_wakes_full_run_workers_and_keeps_provider_job(tmp_path, monkeypatch):
    import threading
    from forage import full_run
    client=FakeClient(); client.processing_status='in_progress'
    polled=threading.Event()
    retrieve=client.retrieve
    def record_poll(batch_id):
        result=retrieve(batch_id); polled.set(); return result
    client.messages.batches.retrieve=record_poll
    journal=Journal(tmp_path,client=client,batch=True)
    def interrupt_when_waiting(futures):
        assert polled.wait(3), 'worker never started polling'
        raise KeyboardInterrupt()
    monkeypatch.setattr(full_run,'as_completed',interrupt_when_waiting)
    with pytest.raises(KeyboardInterrupt):
        full_run.parallel(['one','two'],lambda text: journal(prompt=text),2,on_interrupt=journal.interrupt)
    assert journal.batch_transport.store.stopped.is_set()
    assert len(client.created)==1
    client.processing_status='ended'
    recovered=Journal(tmp_path,client=client,batch=True)
    assert recovered(prompt='one').text and recovered(prompt='two').text
    assert len(client.created)==1 and recovered.totals()['attempts']==2


def test_cache_lifetime_is_explicit_and_validated(monkeypatch):
    monkeypatch.delenv('FORAGE_ANTHROPIC_CACHE_TTL',raising=False)
    assert llm.cache_control()=={'type':'ephemeral'}
    monkeypatch.setenv('FORAGE_ANTHROPIC_CACHE_TTL','1h')
    payload=llm.anthropic_params(prompt='tail',cached_prompt='shared',model_id='fixture')
    assert payload['messages'][0]['content'][0]['cache_control']=={'type':'ephemeral','ttl':'1h'}
    with pytest.raises(ValueError): llm.cache_lifetime('2h')


@pytest.mark.parametrize(('cache_args', 'expected'), [
    ({'cached_prompt': 'shared'}, [{'type': 'text', 'text': 'shared'}, {'type': 'text', 'text': 'tail'}]),
    ({'cache': True}, [{'type': 'text', 'text': 'tail'}]),
    ({}, 'tail'),
])
def test_cache_off_preserves_anthropic_batch_message(monkeypatch, tmp_path, cache_args, expected):
    monkeypatch.setenv('FORAGE_ANTHROPIC_CACHE_TTL', 'off')
    client = FakeClient()
    request = llm.anthropic_params(prompt='tail', model_id='fixture', **cache_args)
    transport(tmp_path, client, collect_seconds=0).complete(request)
    assert client.created[0][0]['params']['messages'] == [{'role': 'user', 'content': expected}]


def test_one_hour_batch_cost_and_pending_resume_policy(tmp_path):
    from forage.full_run import _usage_cost
    client=FakeClient(); client.retrieve_error=ConnectionError('pending')
    journal=Journal(tmp_path,client=client,batch=True,cache_ttl='1h')
    with pytest.raises(b.BatchError): journal(prompt='tail',cached_prompt='shared')
    assert client.created[0][0]['params']['messages'][0]['content'][0]['cache_control']['ttl']=='1h'
    reserve=(100*8+16000*20)/1_000_000*.5
    assert journal.totals()['unsettled_reserve_usd']==pytest.approx(reserve)
    with pytest.raises(ValueError,match='different cache TTL'):
        Journal(tmp_path,client=client,batch=True,cache_ttl='5m')(prompt='tail',cached_prompt='shared')
    client.retrieve_error=None
    Journal(tmp_path,client=client,batch=True,cache_ttl='1h')(prompt='tail',cached_prompt='shared')
    assert len(client.created)==1
    usage=message(params())['usage']
    assert journal.totals()['cost_usd']==pytest.approx((100*4+10*20+40*8+20*.2)/1_000_000*.5)
    usage['cache_creation']={'ephemeral_1h_input_tokens':10,'ephemeral_5m_input_tokens':30}
    assert _usage_cost(usage,batch=True,cache_ttl='1h')==pytest.approx((400+200+80+150+4)/1_000_000*.5)
