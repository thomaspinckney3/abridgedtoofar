"""Durable Anthropic Message Batches transport, shared by both pipeline runners.

A saved submission intent without a provider ID is deliberately not resubmitted:
POST may have succeeded before the connection or local checkpoint failed. Attach
that provider batch explicitly after checking the account. Retrieval is safe to
repeat. Concurrent callers can share a submission while dependent calls wait.
"""
from __future__ import annotations

from concurrent.futures import Future
from contextlib import contextmanager
import fcntl
import json
import math
import os
from pathlib import Path
import re
import threading
import time
import uuid

from .production_state import atomic_json, digest, now


class BatchError(RuntimeError):
    """Batch failure must never trigger an automatic streaming/model fallback."""


def positive_seconds(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, default))
    except ValueError as error:
        raise ValueError(f"{name} must be positive finite seconds") from error
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be positive finite seconds")
    return value


class BatchStore:
    def __init__(self, root: Path, client, *, poll_seconds=None, wait_seconds=None):
        self.root, self.client = Path(root), client
        self.stopped = threading.Event()
        self.poll_seconds = positive_seconds('FORAGE_BATCH_POLL_SECONDS', 30) if poll_seconds is None else poll_seconds
        self.wait_seconds = positive_seconds('FORAGE_BATCH_WAIT_SECONDS', 90000) if wait_seconds is None else wait_seconds
        for value in (self.poll_seconds, self.wait_seconds):
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError('batch polling/wait durations must be positive finite seconds')

    @contextmanager
    def locked(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with (self.root / '.lock').open('a') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    def _read(self, path: Path, default=None):
        if not path.exists() and default is not None:
            return default
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError) as error:
            raise BatchError(f'Cannot read batch state {path}; repair it before resuming') from error

    def _path(self, job_id: str) -> Path:
        if not isinstance(job_id, str) or not re.fullmatch('[a-f0-9]{32}', job_id):
            raise BatchError('Invalid local batch job ID')
        return self.root / 'jobs' / f'{job_id}.json'

    def _index(self) -> dict:
        value = self._read(self.root / 'index.json', {'version': 1, 'requests': {}, 'retry_epochs': {}})
        if (not isinstance(value, dict) or value.get('version') != 1
                or not isinstance(value.get('requests'), dict) or not isinstance(value.get('retry_epochs'), dict)):
            raise BatchError('Invalid batch index; repair state before resuming')
        return value

    def retry_epoch(self, params: dict) -> int:
        return self._index()['retry_epochs'].get(digest(params), 0)

    def _reserve(self, requests: dict[str, dict]) -> set[str]:
        """Persist the complete plan/index before any non-idempotent POST."""
        with self.locked():
            state = self._index()
            index = state['requests']
            pending = {key: params for key, params in requests.items() if key not in index}
            jobs = {index[key] for key in requests if key in index}
            if pending:
                job_id = uuid.uuid4().hex
                job = {'version': 1, 'id': job_id, 'created_at': now(), 'status': 'prepared',
                       'requests': pending, 'batch_id': None, 'results': None}
                atomic_json(self._path(job_id), job)
                index.update({key: job_id for key in pending})
                atomic_json(self.root / 'index.json', state)
                jobs.add(job_id)
            # Detect edited/misbound index records before submitting anything.
            for key, params in requests.items():
                job = self._read(self._path(index[key]))
                if job.get('version') != 1 or job.get('requests', {}).get(key) != params:
                    raise BatchError('Batch request/index provenance mismatch')
            return jobs

    def _submit(self, job_id: str) -> dict:
        with self.locked():
            if self.stopped.is_set():
                raise BatchError('Local batch wait interrupted; rerun to resume saved jobs')
            path = self._path(job_id)
            job = self._read(path)
            if job['status'] == 'prepared':
                job.update(status='submitting', submitted_at=now())
                atomic_json(path, job)
                try:
                    # No SDK POST retries: a lost response must not double-charge.
                    response = self.client.with_options(max_retries=0).messages.batches.create(
                        requests=[{'custom_id': key, 'params': params} for key, params in job['requests'].items()])
                    if not isinstance(response.id, str) or not response.id.startswith('msgbatch_'):
                        raise BatchError('Provider returned an invalid batch ID')
                    job.update(batch_id=response.id, status='in_progress')
                    atomic_json(path, job)
                    print(f'[batch] submitted {response.id}: {len(job["requests"])} requests; state={path}', flush=True)
                except Exception as error:
                    # Only an explicit rejection proves no job was accepted.
                    if getattr(error, 'status_code', None) in (400, 401, 403, 404, 413, 422, 429):
                        job.update(status='rejected', error=str(error))
                        atomic_json(path, job)
                    raise BatchError(f'Batch submission did not complete locally; inspect {path}: {error}') from error
            if job['status'] == 'submitting' and not job['batch_id']:
                raise BatchError(f'Batch submission outcome is unknown: {path}. Use batch-attach after checking Anthropic; no automatic resubmission.')
            if job['status'] == 'rejected':
                raise BatchError(f'Batch submission rejected: {job.get("error")}; use batch-retry for job {job_id}')
            return job

    def _collect(self, job_id: str) -> dict:
        job = self._submit(job_id)
        deadline = time.monotonic() + self.wait_seconds
        while job.get('results') is None:
            if self.stopped.is_set():
                raise BatchError('Local batch wait interrupted; rerun to resume saved jobs')
            try:
                status = self.client.messages.batches.retrieve(job['batch_id'])
                if status.processing_status == 'ended':
                    rows = self.client.messages.batches.results(job['batch_id'])
                    results = {}
                    try:
                        for row in rows:
                            value = row.model_dump(mode='json')
                            key = value.get('custom_id')
                            if key not in job['requests'] or key in results:
                                raise BatchError('Unexpected or duplicate custom_id in batch results')
                            result = value.get('result', {})
                            if result.get('type') not in {'succeeded', 'errored', 'canceled', 'expired'}:
                                raise BatchError('Unknown batch result type')
                            results[key] = result
                    finally:
                        if hasattr(rows, 'close'):
                            rows.close()
                    if set(results) != set(job['requests']):
                        raise BatchError('Batch results are incomplete; rerun to retrieve again')
                    with self.locked():
                        job = self._read(self._path(job_id))
                        job.update(status='ended', results=results, completed_at=now())
                        atomic_json(self._path(job_id), job)
                    break
                if status.processing_status not in ('in_progress', 'canceling'):
                    raise BatchError(f'Unknown batch status: {status.processing_status}')
            except Exception as error:
                raise BatchError(f'Cannot retrieve batch {job["batch_id"]}; rerun to resume this same job: {error}') from error
            if time.monotonic() >= deadline:
                raise BatchError(f'Batch {job["batch_id"]} is still processing; rerun to resume without resubmitting')
            self.stopped.wait(min(self.poll_seconds, max(0, deadline - time.monotonic())))
        return job['results']

    def complete_many(self, params: list[dict]) -> dict[str, dict]:
        requests = {digest(value): value for value in params}
        jobs = self._reserve(requests)
        # Submit every new job before waiting on existing work.
        for job_id in sorted(jobs):
            self._submit(job_id)
        result = {}
        for job_id in sorted(jobs):
            result.update(self._collect(job_id))
        return {key: result[key] for key in requests}

    def attach(self, job_id: str, batch_id: str) -> None:
        """Read-only provider check plus explicit recovery of an ambiguous POST."""
        if not re.fullmatch(r'msgbatch_[A-Za-z0-9_-]+', batch_id):
            raise ValueError('Invalid Anthropic batch ID')
        with self.locked():
            path = self._path(job_id)
            job = self._read(path)
            if job['status'] != 'submitting' or job['batch_id']:
                raise BatchError('Only an ambiguous submission without a batch ID can be attached')
            self.client.messages.batches.retrieve(batch_id)
            job.update(batch_id=batch_id, status='in_progress', attached_at=now())
            atomic_json(path, job)

    def retry_failed(self, job_id: str) -> int:
        """Release only known failed requests; retained success results still reuse."""
        with self.locked():
            job = self._read(self._path(job_id))
            if job['status'] == 'rejected':
                failed = set(job['requests'])
            elif job['status'] == 'ended' and job.get('results') is not None:
                failed = {key for key, result in job['results'].items() if result['type'] != 'succeeded'}
            else:
                raise BatchError('Cannot retry a pending or ambiguous batch; resume or attach it first')
            state = self._index()
            index = state['requests']
            removed = [key for key in failed if index.get(key) == job_id]
            for key in removed:
                del index[key]
                state['retry_epochs'][key] = state['retry_epochs'].get(key, 0) + 1
            atomic_json(self.root / 'index.json', state)
            return len(removed)

    def status(self) -> list[dict]:
        # Listing state is read-only and works without credentials.
        return [{key: job.get(key) for key in ('id', 'batch_id', 'status', 'created_at', 'error')}
                | {'requests': len(job['requests'])}
                for path in sorted((self.root / 'jobs').glob('*.json')) for job in [self._read(path)]]


class BatchTransport:
    """Collect concurrently ready calls briefly; never batch dependent requests."""
    def __init__(self, store: BatchStore, *, collect_seconds=0.25):
        self.store, self.collect_seconds = store, collect_seconds
        self.lock = threading.Lock()
        self.pending = []
        self.collecting = False

    def complete(self, params: dict) -> dict:
        future = Future()
        with self.lock:
            self.pending.append((params, future))
            leader = not self.collecting
            self.collecting = True
        if leader:
            waiting = []
            try:
                time.sleep(self.collect_seconds)
                with self.lock:
                    waiting, self.pending = self.pending, []
                    self.collecting = False
                results = self.store.complete_many([request for request, _ in waiting])
                for request, waiter in waiting:
                    result = results[digest(request)]
                    if result['type'] == 'succeeded':
                        waiter.set_result(result['message'])
                    else:
                        waiter.set_exception(BatchError(f'Anthropic batch request {result["type"]}: {result.get("error", "")}. Inspect batch-status; batch-retry explicitly allows another attempt.'))
            except BaseException as error:
                # Release all waiters even on interruption; server jobs stay saved.
                with self.lock:
                    if not waiting:
                        waiting, self.pending = self.pending, []
                        self.collecting = False
                for _, waiter in waiting:
                    if not waiter.done():
                        waiter.set_exception(error if isinstance(error, BatchError) else BatchError(f'Batch interrupted; resume saved state: {error}'))
                if not isinstance(error, Exception):
                    raise
        return future.result()
