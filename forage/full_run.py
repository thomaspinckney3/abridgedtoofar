"""Resumable fixed-target text production in an isolated, versioned workspace.

Uses the existing target planner, two-pass prompts, alignment, book critic,
validator, proofreader and immutable publication format. Existing target and
chapter-inclusion decisions are inputs; fresh preservation plans are generated.
Provider responses are journaled before parsing, so parser recovery never
silently repeats a paid request. Only local review snapshots are produced.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import threading
import time

from .artifacts import Book, load_book, read_json
from . import target_revision as tr
from . import repair_memory
from .llm import LLMResponse, require_complete_response, batch_enabled, cache_control, cache_lifetime
from .anthropic_batch import BatchStore, BatchTransport
from .production import required_segments
from .production_state import atomic_json, book_lock, digest, inventory, text_revision
from .prompts import load_prompt
from .finding_policy import is_blocking, needs_assessment, validate_impact

MODEL = "anthropic:claude-opus-5-5"
AXES = {
    "causality_and_setup", "referents_and_scene", "dialogue",
    "qualification_and_facts", "viewpoint_and_revelation", "voice_and_rhythm",
    "interpretive_structure", "planned_dependencies",
}


class BudgetExceeded(RuntimeError):
    """A spending/call limit stopped work before another provider request."""


class ValidationFailure(ValueError):
    """All bounded corrections returned invalid output; keep the previous prose."""


def stamp():
    return datetime.now(timezone.utc).isoformat()


def emit(event, **data):
    print(json.dumps({"at": stamp(), "event": event, **data}), flush=True)


def write(path, value):
    atomic_json(Path(path), value)


def texts(book):
    return {s["id"]: (book.work_dir / "chapters" / f"{s['id']}.md").read_text()
            for s in read_json(book.work_dir / "plan.json")["segments"]}


def response_metadata(response):
    """Retain provider routing/debug headers without credentials or cookies."""
    if response is None:
        return {}
    allowed = {"request-id", "anthropic-organization-id", "anthropic-workspace-id", "retry-after"}
    headers = {k.lower(): v for k, v in getattr(response, "headers", {}).items()
               if k.lower() in allowed or k.lower().startswith("anthropic-ratelimit-")}
    return {"http_status": getattr(response, "status_code", None), "headers": headers}


@contextmanager
def journal_lock(root):
    import fcntl
    with (root / ".ledger.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def _journal_payload(request, cache_ttl=None):
    prefix = request.get("cached_prompt")
    content = []
    if prefix:
        block = {"type": "text", "text": prefix}
        if cache_ttl != "off":
            block["cache_control"] = cache_control(cache_ttl)
        content.append(block)
    content.append({"type": "text", "text": request["prompt"]})
    payload = {
        "model": MODEL.split(":", 1)[1],
        "system": request.get("system") or "Return the requested complete output.",
        "messages": [{"role": "user", "content": content}],
        "max_tokens": request["max_tokens"],
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": request["thinking"]},
        "service_tier": "standard_only",
    }
    return payload


def _usage_cost(usage, *, batch=False, cache_ttl="5m"):
    writes = usage.get("cache_creation_input_tokens") or 0
    breakdown = usage.get("cache_creation") or {}
    hour = breakdown.get("ephemeral_1h_input_tokens") or 0
    short = breakdown.get("ephemeral_5m_input_tokens") or 0
    if hour + short != writes:
        # Older responses omit the TTL breakdown; use the actual request policy.
        hour, short = (writes, 0) if cache_ttl == "1h" else (0, writes)
    return (usage["input_tokens"] * 4 + usage["output_tokens"] * 20
            + short * 5 + hour * 8 + (usage.get("cache_read_input_tokens") or 0) * .2
            ) / 1_000_000 * (0.5 if batch else 1)


def _journal_cache_ttl(value=None):
    return "off" if value == "off" else cache_lifetime(value)


def _journal_cache_context(root, requested=None):
    """Freeze request layout without migrating already journaled requests."""
    if requested is not None and type(requested) is not bool:
        raise ValueError("Chapter caching must be a boolean")
    with journal_lock(root):
        layouts = [read_json(p).get("chapter_cache", False) for p in root.rglob("started.json")]
        if any(type(value) is not bool for value in layouts):
            raise ValueError("Inconsistent saved request layouts")
        recorded = set(layouts)
        if len(recorded) > 1:
            raise ValueError("Inconsistent saved request layouts")
        path = root / "request_layout.json"
        if path.exists():
            layout = read_json(path)
            if (not isinstance(layout, dict) or layout.get("version") != 1 or
                    type(layout.get("chapter_cache")) is not bool):
                raise ValueError("Invalid journal request layout")
            enabled = layout["chapter_cache"]
        else:
            enabled = next(iter(recorded)) if recorded else (True if requested is None else requested)
        if recorded and recorded != {enabled}:
            raise ValueError("Journal layout disagrees with saved requests")
        if requested is not None and requested != enabled:
            raise ValueError("Saved journal uses a different request layout")
        if not path.exists():
            write(path, {"version": 1, "chapter_cache": enabled})
        return enabled


class Journal:
    """Explicit bounded transport with persistent exact-response reuse."""

    def __init__(self, root: Path, *, max_usd=200, max_calls=500, client=None,
                 retry_credit_errors=False, batch=None, cache_ttl=None,
                 cache_context=None):
        self.cache_ttl = _journal_cache_ttl(cache_ttl)
        self.batch = batch_enabled(batch)
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        # Request layout changes content/replay identity. Freeze it before the
        # first call, and keep pre-existing journals on their original layout.
        self.cache_context = _journal_cache_context(root, cache_context)
        self.max_usd, self.max_calls = max_usd, max_calls
        self.retry_credit_errors = retry_credit_errors
        self.lock = threading.Lock()
        self.active = set()
        self.credit_marker = self.root / "credit_blocked.json"
        if retry_credit_errors:
            with journal_lock(self.root):
                self.credit_marker.unlink(missing_ok=True)
        if client is None:
            import anthropic
            workspace = os.environ.get("ANTHROPIC_WORKSPACE_ID")
            client = anthropic.Anthropic(
                max_retries=0,
                timeout=anthropic.Timeout(connect=30, read=600, write=120, pool=30),
                default_headers={"anthropic-workspace-id": workspace} if workspace else {},
            )
        self.client = client
        self.batch_transport = BatchTransport(BatchStore(root / ".batches", client)) if self.batch else None
        key = getattr(client, "api_key", None)
        self.identity = {
            "api_key_sha256_prefix": hashlib.sha256(key.encode()).hexdigest()[:12]
                if isinstance(key, str) else None,
            "requested_workspace": os.environ.get("ANTHROPIC_WORKSPACE_ID"),
            "endpoint_host": getattr(getattr(client, "base_url", None), "host", None),
        }

    def totals(self):
        starts = list(self.root.rglob("started.json"))
        cost = reserve = 0
        complete = 0
        for p in starts:
            result = p.parent / "response.json"
            if result.exists():
                cost += read_json(result)["cost_usd"]
                complete += 1
            else:
                # Unknown billing after network loss remains reserved.
                reserve += read_json(p)["maximum_cost_usd"]
        return {"attempts": len(starts), "responses": complete,
                "cost_usd": round(cost, 6), "unsettled_reserve_usd": round(reserve, 6)}

    def interrupt(self):
        if self.batch_transport is not None:
            self.batch_transport.store.stopped.set()

    def __call__(self, **request):
        request.pop("work_dir", None)
        request["model"] = MODEL
        request.setdefault("thinking", "medium")
        # Alignment and whole-book reports may need more output than old defaults.
        request["max_tokens"] = max(request.get("max_tokens", 16000), 16000)
        payload = _journal_payload(request, self.cache_ttl)
        batch_payload = {k: v for k, v in payload.items() if k != "service_tier"}
        retry_epoch = self.batch_transport.store.retry_epoch(batch_payload) if self.batch else 0
        key = digest(request)
        folder = self.root / key
        with self.lock:
            history = [folder] + sorted(folder.glob("attempt-*"))
            for previous in history:
                response_file = previous / "response.json"
                if response_file.exists():
                    return LLMResponse(**read_json(response_file)["completion"])
            latest = history[-1]
            saved_start = read_json(latest / "started.json") if (latest / "started.json").exists() else None
            if saved_start and saved_start.get("cache_ttl", "5m") != self.cache_ttl:
                raise ValueError("Saved request uses a different cache TTL; resume with its original setting")
            retry_batch = bool(saved_start and self.batch and saved_start.get("transport") == "batch"
                               and saved_start.get("batch_retry_epoch", 0) != retry_epoch)
            resume_batch = bool(saved_start and self.batch and saved_start.get("transport") == "batch" and not retry_batch)
            if resume_batch:
                folder = latest
            if key in self.active:
                raise RuntimeError(f"Request already attempted without a settled response: {key}")
            if (latest / "started.json").exists() and not resume_batch:
                error_path = latest / "error.json"
                error = read_json(error_path) if error_path.exists() else {}
                if (not retry_batch and (not self.retry_credit_errors or
                        "credit balance is too low" not in error.get("error", "").lower())):
                    raise RuntimeError(f"Request already attempted without a settled response: {key}")
                # An explicit credit/batch retry makes a NEW attempt. Keep
                # the previous attempt and its unknown billing reserve intact.
                folder = folder / f"attempt-{len(history) + 1:03d}"
            response_file = folder / "response.json"
            self.active.add(key)
        owned = False
        try:
            if self.credit_marker.exists():
                raise RuntimeError("Provider credit-error stop is active; queued request stopped locally")
            count_payload = {k: v for k, v in payload.items()
                             if k not in {"max_tokens", "output_config", "service_tier"}}
            if resume_batch:
                input_tokens = saved_start["input_tokens"]
                owned = True
            else:
                input_tokens = self.client.messages.count_tokens(**count_payload).input_tokens
                max_input_price = {"off": 4, "5m": 5, "1h": 8}[self.cache_ttl]
                maximum = (input_tokens * max_input_price + payload["max_tokens"] * 20) / 1_000_000 * (0.5 if self.batch else 1)
                with self.lock, journal_lock(self.root):
                    if self.credit_marker.exists():
                        raise RuntimeError("Provider credit-error stop is active; queued request stopped locally")
                    if (folder / "started.json").exists():
                        raise RuntimeError("Another worker already reserved this request")
                    totals = self.totals()
                    if totals["attempts"] >= self.max_calls or (
                        totals["cost_usd"] + totals["unsettled_reserve_usd"] + maximum > self.max_usd
                    ):
                        raise BudgetExceeded("Run cost/call bound reached")
                    folder.mkdir(parents=True, exist_ok=True)
                    write(folder / "request.json", request)
                    write(folder / "started.json", {
                        "at": stamp(), "stage": request.get("stage"), "input_tokens": input_tokens,
                        "maximum_cost_usd": maximum, "request_sha256": key,
                        "credential_identity": self.identity, "transport": "batch" if self.batch else "stream",
                        "batch_retry_epoch": retry_epoch, "cache_ttl": self.cache_ttl,
                        "chapter_cache": self.cache_context,
                    })
                    owned = True
            emit("call_start", stage=request.get("stage"), input_tokens=input_tokens)
            started = time.monotonic()
            if self.batch:
                from anthropic.types import Message
                # Standard/priority tier selection is a streaming setting.
                result = Message.model_validate(self.batch_transport.complete(batch_payload))
            else:
                with self.client.messages.stream(**payload) as stream:
                    write(folder / "transport.json", response_metadata(getattr(stream, "response", None)))
                    result = stream.get_final_message()
            usage = result.usage.model_dump(mode="json")
            cost = _usage_cost(usage, batch=self.batch, cache_ttl=self.cache_ttl)
            response = LLMResponse(
                text="".join(c.text for c in result.content if c.type == "text"),
                model="anthropic:" + result.model, input_tokens=usage["input_tokens"],
                output_tokens=usage["output_tokens"], duration_s=time.monotonic() - started,
                stop_reason=result.stop_reason,
                cache_read_tokens=usage.get("cache_read_input_tokens"),
                cache_write_tokens=usage.get("cache_creation_input_tokens"),
                transport="batch" if self.batch else "stream",
            )
            if response.model != MODEL:
                raise ValueError("Provider returned an unexpected model")
            write(response_file, {"id": result.id, "usage": usage, "cost_usd": cost,
                                  "at": stamp(), "completion": asdict(response)})
            emit("call_end", stage=request.get("stage"), cost_usd=round(cost, 5),
                 stop_reason=result.stop_reason)
            return response
        except Exception as exc:
            if "credit balance is too low" in str(exc).lower():
                write(self.credit_marker, {"at": stamp(), "error": str(exc)})
            if owned:
                write(folder / "error.json", {"type": type(exc).__name__, "error": str(exc),
                    "provider_response": response_metadata(getattr(exc, "response", None)),
                    "credential_identity": self.identity})
            raise
        finally:
            with self.lock:
                self.active.discard(key)


def prepare(source_root: Path, output: Path, book_ids: list[str]):
    if output.exists():
        manifest = read_json(output / "run.json")
        if manifest["books"] != book_ids:
            raise ValueError("Existing run has different books")
        for item in manifest["inputs"]:
            if hashlib.sha256((source_root / item["path"]).read_bytes()).hexdigest() != item["sha256"]:
                raise ValueError(f"Original input changed: {item['path']}")
        return manifest
    # Validate all selected sources before creating the destination.
    pending = []
    inputs = []
    for bid in book_ids:
        original = load_book(bid, workspace=source_root, create=False)
        plan = read_json(original.work_dir / "plan.json")
        full = tr.normalized(original.source_text)
        chapters = {}
        changed = []
        for s in plan["segments"]:
            p = original.work_dir / "chapters" / f"{s['id']}.md"
            if not p.exists():
                raise ValueError(f"Missing source {bid}/{s['id']}")
            source = p.read_text()
            if tr.normalized(source) not in full:
                p = p.with_suffix(".md.orig")
                if not p.exists() or tr.normalized(p.read_text()) not in full:
                    raise ValueError(f"No pristine source for {bid}/{s['id']}")
                source = p.read_text()
                changed.append(s["id"])
            chapters[s["id"]] = source
            inputs += inventory(source_root, [p])
        inputs += inventory(source_root, [original.source_path,
                         original.source_path.parent / "metadata.json",
                         original.work_dir / "plan.json"])
        pending.append((original, plan, chapters, changed))
    output.mkdir(parents=True)
    details = {}
    for original, plan, chapters, changed in pending:
        bid = original.book_id
        dst = output / "books" / bid
        dst.mkdir(parents=True)
        shutil.copy2(original.source_path, dst / original.source_path.name)
        write(dst / "metadata.json", original.metadata)
        work = output / "work" / bid
        (work / "chapters").mkdir(parents=True)
        (work / "segments").mkdir()
        for sid, text in chapters.items():
            (work / "chapters" / f"{sid}.md").write_text(text)
        for name in ("chapters.json", "chapter_classifications.json", "cuts.json"):
            p = original.work_dir / name
            if p.exists():
                shutil.copy2(p, work / name)
        write(work / "original_plan.json", plan)
        # Keep chapter order, targets and omissions; replace old signatures below.
        plan["_meta"]["computed"]["target_word_count"] = sum(
            s["target_word_count"] for s in required_segments(plan))
        write(work / "plan.json", plan)
        for s in plan["segments"]:
            if s not in required_segments(plan):
                (work / "segments" / f"{s['id']}.md").write_text("")
                write(work / "segments" / f"{s['id']}.checks.json", {"status": "cut"})
        details[bid] = {"chapters": len(required_segments(plan)),
                        "target_words": sum(s["target_word_count"] for s in required_segments(plan)),
                        "discarded_synthetic_source_prefixes": changed}
    manifest = {"version": 1, "created_at": stamp(), "books": book_ids, "model": MODEL,
                "inputs": inputs, "details": details, "status": "prepared",
                "scope": "Full retained text, original targets/omissions; new local review revisions"}
    write(output / "run.json", manifest)
    return manifest


def validated_json(generate, request, validate, *, attempts=2, parse=tr.parse_object):
    original = request["prompt"]
    for attempt in range(attempts):
        response = generate(**request)
        try:
            require_complete_response(response, request["stage"])
            value = parse(response.text)
            return validate(value)
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            if attempt + 1 == attempts:
                raise ValidationFailure(str(exc)) from exc
            request = {**request, "stage": request["stage"] + ":corrected",
                       "prompt": original + "\n\nThe previous response failed validation: "
                       + str(exc) + "\nReturn a complete corrected response. Previous response:\n"
                       + response.text}


def parallel(items, fn, workers, *, on_interrupt=None):
    errors = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fn, item): item for item in items}
        try:
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception as exc:
                    errors.append(exc)
                    emit("unit_failed", error=str(exc))
        except BaseException:
            # Wake batch pollers before executor shutdown waits for workers.
            if on_interrupt is not None:
                on_interrupt()
            for future in futures:
                future.cancel()
            raise
    if errors:
        bounded = all(isinstance(e, (BudgetExceeded, ValidationFailure)) for e in errors)
        error_type = (BudgetExceeded if any(isinstance(e, BudgetExceeded) for e in errors)
                      else ValidationFailure) if bounded else RuntimeError
        raise error_type("; ".join(str(e) for e in errors))


def validated_prose(generate, request, validate_notes=None):
    """One bounded recovery for incomplete prose or invalid editorial notes.

    The original request and failed completion remain in the journal. A larger
    output budget leaves room for prose after the provider's thinking tokens.
    No partial completion is ever installed as a chapter.
    """
    original = request["prompt"]
    for attempt in range(2):
        response = generate(**request)
        try:
            require_complete_response(response, request["stage"])
            prose, notes = tr.split_response(response.text)
            if validate_notes is not None:
                validate_notes(notes)
            return prose, notes
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            if attempt:
                raise
            request = {**request, "stage": request["stage"] + ":output_recovery",
                       "max_tokens": max(48000, request.get("max_tokens", 32000)),
                       "prompt": original + "\n\nThe previous attempt failed validation: "
                       + str(exc) + ". Return the COMPLETE chapter and valid final notes. "
                       "Code will measure the returned word count. Keep the original fixed target."}


def planning(book, generate, workers):
    production = read_json(book.work_dir / "plan.json")
    selected = [
        dict(id=s["id"], title=s.get("title"), number=s.get("number"),
             target_words=s["target_word_count"],
             source=(book.work_dir / "chapters" / f"{s['id']}.md").read_text())
        for s in required_segments(production)
    ]
    full_source = book.source_text
    included = [s["id"] for s in selected]
    catalog = [{k: s.get(k) for k in ("id", "title", "skipped", "target_word_count")}
               for s in production["segments"]]

    def batch(chapters):
        name = "-".join(c["id"] for c in chapters)
        dest = book.work_dir / "preservation" / f"{name}.json"
        request = tr.planning_request(book.metadata, full_source, chapters)
        # Keep the full-book context identical across batches for provider caching.
        request["prompt"] = request["prompt"].replace(
            json.dumps(full_source, ensure_ascii=False),
            json.dumps("Complete original book is in the preceding source block."), 1)
        request["cached_prompt"] = "AUTHORITATIVE COMPLETE ORIGINAL BOOK:\n" + full_source
        request["prompt"] += ("\nChapter inclusion plan:\n" + json.dumps(catalog, ensure_ascii=False)
            + "\nKeep original targets and omission decisions. Dependencies on omitted "
              "chapters require locally sufficient context, not automatic restoration. "
              "Protect necessary setup across the actual retained reading order.")
        request["stage"] += ":" + book.book_id + ":" + name

        def validate(value):
            # Correct paragraph labels only when the exact quote identifies one
            # unique paragraph. Never alter a quote to make invented evidence fit.
            for item in value.get("chapters", []):
                chapter = next(c for c in chapters if c["id"] == item["id"])
                paras = tr.paragraphs(chapter["source"])
                for anchor in item.get("verbatim", []):
                    matches = [i for i, p in enumerate(paras, 1)
                               if tr.normalized(anchor["text"]) in tr.normalized(p)]
                    if len(matches) == 1:
                        anchor["paragraph"] = matches[0]
            return tr.validate_plans(full_source, chapters, value)

        # A correction can expose a second independent evidence error in a
        # multi-chapter plan. Allow one more bounded correction; the journal
        # reuses every prior response when a run resumes.
        plans = validated_json(generate, request, validate, attempts=3)
        write(dest, plans)
        for p in plans:
            write(book.work_dir / "preservation" / f"{p['id']}.json", p)
        emit("plans_ready", book=book.book_id, chapters=[p["id"] for p in plans])

    batches = [selected[i:i + 4] for i in range(0, len(selected), 4)]
    if batches and getattr(generate, "cache_ttl", "5m") != "off":
        # The first real planning request establishes the shared book prefix.
        # No extra warm-up request or forced regeneration on replay is needed.
        batch(batches[0])
        batches = batches[1:]
    if batches:
        parallel(batches, batch, workers, on_interrupt=getattr(generate, "interrupt", None))
    for s in production["segments"]:
        if s["id"] in included:
            plan = read_json(book.work_dir / "preservation" / f"{s['id']}.json")
            s["signatures"] = [{"passage_hint": a["text"], "why": a["purpose"]}
                               for a in plan["verbatim"]]
    write(book.work_dir / "plan.json", production)


def two_pass(book, sid, generate):
    from .text_structure import analyze_structure, check_structure
    folder = book.work_dir / "two_pass" / sid
    folder.mkdir(parents=True, exist_ok=True)
    plan = read_json(book.work_dir / "preservation" / f"{sid}.json")
    source = (book.work_dir / "chapters" / f"{sid}.md").read_text()
    write(folder / "source_structure.json", analyze_structure(source))
    request = tr.build_request("draft_fixed_target",
        dict(book=book.metadata, preservation_plan=plan, original_source=source),
        model=MODEL, stage=f"target_revision:initial:{book.book_id}:{sid}",
        cache_context=getattr(generate, "cache_context", True))

    def prose_call(label, req, validate_notes=None):
        prose, notes = validated_prose(generate, req, validate_notes)
        (folder / f"{label}.md").write_text(prose + "\n")
        write(folder / f"{label}.notes.json", notes)
        write(folder / f"{label}.checks.json", {**tr.measure(prose, plan),
              "structure": check_structure(source, prose)})
        return prose, notes

    initial, _ = prose_call("initial", request)
    request, context = tr.revision_request(book.metadata, source, plan, initial,
        cache_context=getattr(generate, "cache_context", True))
    request["stage"] += ":" + book.book_id
    write(folder / "measured_feedback.json", context)
    revision, notes = prose_call("revision", request,
        lambda notes: tr._review(notes, len(context["first_draft_paragraphs"])))
    write(folder / "measured_changes.json", tr.measured_changes(initial, revision))
    (folder / "draft.md").write_text(revision + "\n")
    emit("draft_ready", book=book.book_id, chapter=sid, initial=tr.words(initial),
         revised=tr.words(revision), target=plan["target_words"])


def evidence_check(evidence, documents):
    if not isinstance(evidence, list):
        raise ValueError("Evidence must be a list")
    for e in evidence:
        doc, number, quote = e["document"], e["paragraph"], e["quote"]
        if doc not in documents or type(number) is not int or not 1 <= number <= len(documents[doc]):
            raise ValueError(f"Invalid evidence document/paragraph: {doc}/{number}")
        if not tr.normalized(quote) or tr.normalized(quote) not in tr.normalized(documents[doc][number - 1]):
            raise ValueError(f"Evidence not found in {doc}/{number}: {quote[:100]}")


def review_context(book, sid, drafts, history=(), *, evidence_documents=()):
    sources = texts(book)
    plan = read_json(book.work_dir / "preservation" / f"{sid}.json")
    order = [s["id"] for s in required_segments(read_json(book.work_dir / "plan.json"))]
    pos = order.index(sid)
    partners = set(order[max(0, pos - 1):pos + 2]) - {sid}
    memory = repair_memory.memory(book.work_dir, sid, history, drafts[sid])
    referenced = set(evidence_documents)
    for decision in memory['decisions']:
        referenced.update(decision.get('routing_feedback', {}).get('context_documents', []))
        referenced.update(t['chapter'] + '.revision' for t in
                          decision.get('routing_feedback', {}).get('suggested_targets', []))
        if decision['finding'].get('origin') != 'whole_book':
            continue
        referenced.update(e['document'] for e in decision['historical_evidence'])
        referenced.update(e['document'] for e in decision['finding'].get('evidence', []))
    partners.update(name.rsplit('.', 1)[0] for name in referenced if name.endswith(('.source', '.revision')))
    partners.discard(sid)
    dependencies = []
    for i, dep in enumerate(plan["dependencies"]):
        matches = [k for k, source in sources.items()
                   if k != sid and tr.normalized(dep["other_evidence"]) in tr.normalized(source)]
        partners.update(matches)
        dependencies.append({**dep, "index": i, "partner_ids": matches,
                             "omitted_partner_ids": [k for k in matches if k not in drafts]})
    documents = {sid + ".source": tr.paragraphs(sources[sid]),
                 sid + ".initial": tr.paragraphs((book.work_dir / "two_pass" / sid / "initial.md").read_text()),
                 sid + ".revision": tr.paragraphs(drafts[sid])}
    for partner in sorted(partners):
        documents[partner + ".source"] = tr.paragraphs(sources[partner])
        if partner in drafts:
            documents[partner + ".revision"] = tr.paragraphs(drafts[partner])
    if 'book.synopsis' in referenced:
        from .book_critic import _split_synopsis_sentences
        documents['book.synopsis'] = _split_synopsis_sentences((book.work_dir / 'book_synopsis.md').read_text())
    context = {
        "central_chapter": sid, "book": book.metadata, "preservation_plan": plan,
        "available_chapters": [{**{k: s.get(k) for k in ('id', 'number', 'title', 'raw_heading')},
                                'included': s['id'] in drafts}
                               for s in read_json(book.work_dir / 'plan.json')['segments']],
        "actual_reading_order": order,
        "previous_included_chapter": order[pos - 1] if pos else None,
        "next_included_chapter": order[pos + 1] if pos + 1 < len(order) else None,
        "dependencies": dependencies,
        "documents": {k: [{"paragraph": i, "text": p} for i, p in enumerate(v, 1)]
                      for k, v in documents.items()},
        "draft_version": "All supplied revisions are the same frozen pass from this new run.",
        "repair_memory": memory,
    }
    return context, documents


def validate_review(value, sid, documents, dependency_count, memory=None, prior_findings=()):
    if value["chapter"] != sid:
        raise ValueError("Wrong central chapter")
    if {c["axis"] for c in value["coverage"]} != AXES or len(value["coverage"]) != 8:
        raise ValueError("Review must cover all eight axes")
    if value["verdict"] not in {"needs_repair", "editorial_review", "no_material_findings"}:
        raise ValueError("Invalid review verdict")
    ids = set()
    for f in value["findings"]:
        if f.get('origin') == 'whole_book':
            raise ValueError('whole_book origin is reserved for validated book-critic routing')
        if f["id"] in ids or f["priority"] not in {"must_fix", "should_improve", "tradeoff"}:
            raise ValueError("Invalid finding ID or priority")
        ids.add(f["id"])
        if f["axis"] not in AXES:
            raise ValueError("Invalid finding axis")
        evidence_check(f["evidence"], documents)
        cited = {e["document"] for e in f["evidence"]}
        if not {sid + ".source", sid + ".revision"} <= cited:
            raise ValueError("Every finding needs central source and revision evidence")
        validate_impact(f)
        prior = {d['id']: d for d in (memory or {}).get('decisions', [])}
        refs = f.get('history_ids', [])
        if not isinstance(refs, list) or any(not isinstance(ref, str) or ref not in prior for ref in refs):
            raise ValueError('Finding references an unknown earlier adjudication')
        if any(prior[ref]['decision'] == 'rejected' for ref in refs) and not f.get('reopening_reason'):
            raise ValueError('Reopening a rejected finding requires new evidence or a changed context')
    if sorted(d["index"] for d in value["dependencies"]) != list(range(dependency_count)):
        raise ValueError("Review must assess every dependency once")
    for d in value["dependencies"]:
        evidence_check(d["evidence"], documents)
    if memory is not None:
        guards = {g['id']: g for g in memory['requirements']}
        checks = value.get('repair_checks', [])
        if not isinstance(checks, list) or sorted(c['id'] for c in checks) != sorted(guards):
            raise ValueError('Review must assess every earlier confirmed repair once')
        for check in checks:
            if check['status'] not in {'preserved', 'regressed', 'uncertain', 'superseded'} or not check.get('reason') or not check.get('evidence'):
                raise ValueError('Repair check requires a status, reason and current evidence')
            evidence_check(check['evidence'], documents)
            if sid + '.revision' not in {e['document'] for e in check['evidence']}:
                raise ValueError('Repair checks must cite the current central revision')
            retired = bool(guards[check['id']].get('superseded_by'))
            if (check['status'] == 'superseded' and not retired) or (retired and check['status'] == 'preserved'):
                raise ValueError('Review must explicitly assess an authorized guard supersession')
            if check['status'] == 'superseded' and sid + '.source' not in {e['document'] for e in check['evidence']}:
                raise ValueError('Supersession review requires current central source evidence')
    if any(is_blocking(f) for f in value['findings']):
        value['verdict'] = 'needs_repair'
    if prior_findings:
        checks = value.get('prior_finding_checks', [])
        if sorted(c['id'] for c in checks) != sorted(f['id'] for f in prior_findings):
            raise ValueError('Reassessment must account for every prior finding exactly once')
        for check in checks:
            if check.get('status') not in {'retained', 'dismissed'} or not check.get('reason'):
                raise ValueError('Prior finding checks require a status and reason')
            evidence_check(check.get('evidence', []), documents)
            if not {sid + '.source', sid + '.revision'} <= {e['document'] for e in check.get('evidence', [])}:
                raise ValueError('Prior finding checks require current source and revision evidence')
            refs = check.get('finding_ids', [])
            if not isinstance(refs, list) or any(ref not in ids for ref in refs) or (
                    bool(refs) != (check['status'] == 'retained')):
                raise ValueError('Retained prior findings must link to current findings; dismissed ones must not')
    if memory is not None:
        repair_memory.validate_history_checks(value, memory, sid, documents)
    return value


def review(book, sid, drafts, generate, label, *, history=(), evidence_documents=(), prior_findings=(),
           prior_review_label=None):
    previous = None
    if prior_review_label:
        previous = read_json(book.work_dir / f'fidelity/{prior_review_label}/{sid}.json')
        prior_findings = previous['findings']
        previous_inputs = read_json(book.work_dir / f'fidelity/{prior_review_label}/{sid}.inputs.json')
        evidence_documents = set(evidence_documents) | set(previous_inputs['documents'])
    context, documents = review_context(book, sid, drafts, history, evidence_documents=evidence_documents)
    if prior_findings:
        context['prior_findings'] = prior_findings
    if previous:
        context['prior_dispositions'] = {'review_label': prior_review_label,
            'prior_finding_checks': previous.get('prior_finding_checks', []),
            'history_checks': previous.get('history_checks', [])}
    request = tr.build_request("fidelity_review", context, model=MODEL,
                              stage=f"fidelity:{book.book_id}:{label}:{sid}", max_tokens=20000,
                              cache_context=getattr(generate, "cache_context", True))
    result = validated_json(generate, request, lambda v: validate_review(
        v, sid, documents, len(context["dependencies"]), context['repair_memory'], prior_findings))
    folder = book.work_dir / "fidelity" / label
    write(folder / f"{sid}.json", result)
    write(folder / f"{sid}.inputs.json", context)
    emit("review_ready", book=book.book_id, chapter=sid, pass_name=label,
         must_fix=sum(f["priority"] == "must_fix" for f in result["findings"]),
         should_improve=sum(f["priority"] == "should_improve" for f in result["findings"]))


def apply_replacements(text, replacements, plan, guards=()):
    locations = []
    for replacement in replacements:
        old, new = replacement["old"], replacement["new"]
        if not isinstance(old, str) or not old or not isinstance(new, str) or text.count(old) != 1:
            raise ValueError("Replacement must match unique nonempty current draft text")
        if tr.words(old) > max(150, tr.words(text) * .4):
            raise ValueError("Repair must be local, not a chapter rewrite")
        start = text.index(old)
        locations.append((start, start + len(old), new))
    locations.sort()
    if any(a[1] > b[0] for a, b in zip(locations, locations[1:])):
        raise ValueError("Overlapping replacements")
    for start, end, new in reversed(locations):
        text = text[:start] + new + text[end:]
    text = re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", text).strip()
    if not text or "<!--" in text:
        raise ValueError("Invalid repaired prose")
    if not all(a["present"] for a in tr.measure(text, plan)["protected"]):
        raise ValueError("Repair loses a protected passage")
    repair_memory.validate_preserved(text, guards)
    return text


def repair(book, sid, drafts, generate, label, *, history=(), phase=None, blocking_only=False):
    inputs = read_json(book.work_dir / 'fidelity' / label / f'{sid}.inputs.json')
    context, documents = review_context(book, sid, drafts, history, evidence_documents=inputs['documents'])
    plan = context["preservation_plan"]
    report = read_json(book.work_dir / "fidelity" / label / f"{sid}.json")
    candidates = repair_memory.repair_candidates(report, context['repair_memory'], blocking_only=blocking_only)
    text = drafts[sid]
    measurements = tr.measure(text, plan)
    target = plan["target_words"]
    phase = phase or label
    folder = book.work_dir / "repairs" / phase
    guards = context['repair_memory']['requirements']
    if (not candidates and (blocking_only or measurements["target_matched"])
            and not repair_memory.missing_requirements(text, guards)
            and all(a["present"] for a in measurements["protected"])):
        write(folder / f"{sid}.json", {"adjudications": [], "replacements": [],
                                      "remaining_concerns": [], "checks": measurements})
        (folder / f"{sid}.md").write_text(text + "\n")
        return text
    context["candidate_findings"] = candidates
    context["measurements"] = measurements
    context['repair_mode'] = 'blocking_only' if blocking_only else 'editorial'
    request = tr.build_request("fidelity_repair", context, model=MODEL,
        stage=f"fidelity_repair:{book.book_id}:{phase}:{sid}", max_tokens=16000,
        cache_context=getattr(generate, "cache_context", True),
        target_words=target, actual_words=tr.words(text), difference_words=tr.words(text) - target)

    def revised_text(value):
        revised = apply_replacements(text, value['replacements'], plan)
        revised_guards = repair_memory.evolve_requirements(guards,
            {**value, 'pass': phase, 'before': text, 'findings': candidates}, sid, context['documents'])
        repair_memory.validate_preserved(revised, revised_guards)
        return revised

    def validate(value):
        judgments = value["adjudications"]
        if sorted(a["id"] for a in judgments) != sorted(f["id"] for f in candidates):
            raise ValueError("Adjudicate every candidate exactly once")
        for a in judgments:
            if a["decision"] not in {"confirmed", "rejected", "uncertain"}:
                raise ValueError("Invalid adjudication")
            if not a.get("reason") or not a.get("evidence"):
                raise ValueError("Adjudication needs evidence and rationale")
            evidence_check(a["evidence"], documents)
            feedback = a.get('routing_feedback')
            if feedback is not None:
                from .book_critic import validate_targets
                if (a['decision'] != 'uncertain' or not isinstance(feedback, dict)
                        or not isinstance(feedback.get('reason'), str) or not feedback['reason'].strip()):
                    raise ValueError('Routing feedback requires an uncertain decision and a reason')
                requested = feedback.get('context_documents', [])
                available = {s['id'] + '.source' for s in context['available_chapters']} | {
                    key + '.revision' for key in drafts}
                if (not isinstance(requested, list) or any(not isinstance(d, str) or d not in available
                                                         for d in requested)):
                    raise ValueError('Routing feedback requests an unknown source or retained revision')
                validate_targets({'repair_targets': feedback.get('suggested_targets', []),
                                  'repair_blocked_reason': feedback['reason']}, drafts)
                if not requested and not feedback.get('suggested_targets'):
                    raise ValueError('Routing feedback must request context or suggest a repair location')
            finding = next(f for f in candidates if f['id'] == a['id'])
            if finding.get('origin') == 'whole_book' and a['decision'] == 'confirmed':
                cited = {e['document'] for e in a['evidence']}
                if sid + '.revision' not in cited or not any(d.endswith('.source') for d in cited):
                    raise ValueError('Confirming a book finding needs original source and current target evidence')
        repair_memory.validate_patch_findings(value, candidates, guards, blocking_only=blocking_only)
        revised_text(value)
        return value

    result = validated_json(generate, request, validate)
    revised = revised_text(result)
    result["review_label"] = label
    result["checks"] = tr.measure(revised, plan)
    result["measured_changes"] = tr.measured_changes(text, revised)
    result['prior_passes'] = [p for p, _ in history]
    result['input_hash'] = digest(text)
    result['output_hash'] = digest(revised)
    write(folder / f"{sid}.json", result)
    (folder / f"{sid}.md").write_text(revised + "\n")
    emit("repair_ready", book=book.book_id, chapter=sid, pass_name=label,
         words=tr.words(revised), target=target, replacements=len(result["replacements"]))
    return revised


def final_checks(book, drafts, label):
    checks = {}
    for sid, text in drafts.items():
        plan = read_json(book.work_dir / "preservation" / f"{sid}.json")
        report = read_json(book.work_dir / "fidelity" / label / f"{sid}.json")
        value = tr.measure(text, plan)
        value.update(status="drafted", model=MODEL, draft_words=tr.words(text),
                     segment_id=sid, review=report["verdict"],
                     unresolved_must_fix=[f for f in report["findings"] if is_blocking(f)],
                     unclassified_findings=[f for f in report['findings'] if needs_assessment(f)],
                     unresolved_should_improve=[f for f in report["findings"]
                                               if f["priority"] == "should_improve" and not is_blocking(f)])
        (book.work_dir / "segments" / f"{sid}.md").write_text(text + "\n")
        write(book.work_dir / "segments" / f"{sid}.checks.json", value)
        checks[sid] = value
    write(book.work_dir / "fixed_target_checks.json", checks)
    return checks


def finish(book, drafts, generate, workers, label, *, history=None, continued_from=None):
    from .align import align_chapter, _alignment_current, _split_paragraphs
    from .assemble import assemble_book
    from .book_critic import run_book_critic
    from .proofread import render_proofread_html
    from .publication import snapshot_revision, verify_revision
    from .validate import validate_book
    from .fidelity_closure import readiness, PROGRESS

    history = repair_memory.phases(book.work_dir) if history is None else list(history)
    checks = final_checks(book, drafts, label)
    plan = read_json(book.work_dir / "plan.json")
    assembled = assemble_book(book, plan)
    if assembled.segments_missing:
        raise ValueError("Assembly has missing chapters")
    # The legacy assembler's compatibility report must not imply a new allowance.
    report = read_json(book.work_dir / "assembly_report.json")
    for key in list(report):
        if "ceiling" in key or "overage" in key:
            report.pop(key)
    report["target_delta_words"] = sum(tr.words(t) for t in drafts.values()) - sum(
        s["target_word_count"] for s in required_segments(plan))
    report["length_policy"] = "One fixed target; every deviation is reported."
    write(book.work_dir / "assembly_report.json", report)
    from .book_feedback import current_report
    critic = current_report(book, drafts)
    if critic is None:
        critic = run_book_critic(book, generate=generate)
    else:
        write(book.work_dir / 'book_critic.json', critic)
    write(book.work_dir / "validation_report.json", asdict(validate_book(book, plan)))

    def align(sid):
        path = book.work_dir / "alignments" / f"{sid}.json"
        src = _split_paragraphs((book.work_dir / "chapters" / f"{sid}.md").read_text())
        draft = _split_paragraphs(drafts[sid])
        if not _alignment_current(path, src, draft):
            align_chapter(book, sid, generate=generate)
        if not _alignment_current(path, src, draft):
            raise ValueError(f"Invalid final alignment: {sid}")
        emit("alignment_ready", book=book.book_id, chapter=sid)

    parallel(list(drafts), align, workers, on_interrupt=getattr(generate, "interrupt", None))
    render_proofread_html(book)
    revision = text_revision(book)
    media = {"version": 1, "book_id": book.book_id, "text_revision": revision, "targets": []}
    write(book.work_dir / "media_manifest.json", media)
    quality = {
        "model": MODEL, "book_critic": critic["verdict"],
        "final_review_label": label,
        "chapters": len(checks),
        "exact_target_chapters": sum(c["target_matched"] for c in checks.values()),
        "missing_protected": sum(not a["present"] for c in checks.values() for a in c["protected"]),
        "unresolved_must_fix": sum(len(c["unresolved_must_fix"]) for c in checks.values()),
        "unclassified_findings": sum(len(c["unclassified_findings"]) for c in checks.values()),
        "unresolved_should_improve": sum(len(c["unresolved_should_improve"]) for c in checks.values()),
        "review_status": "awaiting_human_review",
        "target_words": sum(c["target_words"] for c in checks.values()),
        "words": sum(c["words"] for c in checks.values()),
    }
    memories = {sid: repair_memory.memory(book.work_dir, sid, history, drafts[sid]) for sid in drafts}
    quality['repair_regressions'] = sum(len(m['missing_requirements']) for m in memories.values())
    quality['uncertain_repairs'] = sum(len(repair_memory.unresolved_checks(
        read_json(book.work_dir / 'fidelity' / label / f'{sid}.json'), memories[sid]['requirements']))
        for sid in drafts)
    if (book.work_dir / PROGRESS).exists():
        quality['closure_stop_reason'] = read_json(book.work_dir / PROGRESS)['stop_reason']
    if continued_from is not None:
        quality['continued_from'] = continued_from
    quality.update(readiness(quality))
    write(book.work_dir / "production_quality.json", quality)
    from .pipeline_review import build_package, FILENAME
    write(book.work_dir / FILENAME, build_package(book, label, phases=history))
    from .production_origin import record_inputs, INPUTS
    record_inputs(book, plan)
    names = ["plan.json", "chapters.json", "chapter_classifications.json", "cuts.json",
             "book_synopsis.md", "abridgment.md", "abridgment.txt", "assembly_report.json",
             "book_critic.json", "validation_report.json", "proofread.html",
             "fixed_target_checks.json", "production_quality.json", "media_manifest.json", FILENAME, INPUTS]
    names += [f"{directory}/{sid}.{suffix}" for sid in drafts
              for directory, suffix in [("segments", "md"), ("segments", "checks.json"),
                                        ("alignments", "json")]]
    names += [p.relative_to(book.work_dir).as_posix()
              for p in (book.work_dir / "fidelity" / label).glob("*.json")
              if not p.name.endswith(".inputs.json")]
    if (book.work_dir / PROGRESS).exists():
        names.append(PROGRESS)
    snapshot = snapshot_revision(book, text_revision=revision, outputs=inventory(book.work_dir, names),
        media_index=media, stage_summary={
            "status": "complete", "selected_outputs": ["text"], "quality": quality,
            "stages": {s: {"status": "complete"} for s in
                       ["preservation_planning", "two_pass", "fidelity_review", "repairs",
                        "final_review", "assembly", "book_critic", "validation", "alignment"]}},
        lock_held=True)
    verify_revision(book, snapshot["revision"])
    result = {**quality, "review_revision": snapshot["revision"],
              "text_revision": revision}
    write(book.work_dir / "full_run_result.json", result)
    emit("book_complete", book=book.book_id, **result)
    return result


def run_book(book, generate, workers, *, max_review_rounds=2, continue_review=False, refresh_reviews=False):
    from .fidelity_closure import close_review, readiness, continue_review as continue_completed_review
    if type(max_review_rounds) is not int or not 0 <= max_review_rounds <= 10:
        raise ValueError('max_review_rounds must be an integer from 0 to 10')
    if refresh_reviews and not continue_review:
        raise ValueError('refresh_reviews requires continue_review')
    with book_lock(book):
        completed = book.work_dir / "full_run_result.json"
        if completed.exists():
            from .publication import verify_revision
            from .production_state import load_state
            result = read_json(completed)
            state = load_state(book)
            if continue_review:
                return continue_completed_review(book, result, state, generate, workers, max_review_rounds,
                                                 refresh_reviews=refresh_reviews)
            if state.get('full_run_origin') and state.get('review_revision'):
                manifest = verify_revision(book, state['review_revision'])
                quality = manifest['stage_summary']['quality']
                return {**quality, **readiness(quality),
                        'review_revision': manifest['revision'], 'text_revision': manifest['text_revision']}
            verify_revision(book, result["review_revision"])
            return {**result, **readiness(result)}
        if continue_review:
            raise ValueError('--continue-review requires an existing completed review snapshot')
        plan = read_json(book.work_dir / "plan.json")
        ids = [s["id"] for s in required_segments(plan)]
        # Fresh whole-source synopsis, used only as a check, never as source prose.
        prompt = load_prompt("summarize_synopsis")
        request = dict(prompt=prompt.render(n_sentences=30, note="", source=book.source_text),
                       model=MODEL, max_tokens=16000, stage=f"summarize:{book.book_id}")
        response = generate(**request)
        require_complete_response(response, "synopsis")
        (book.work_dir / "book_synopsis.md").write_text(response.text.strip() + "\n")
        planning(book, generate, workers)
        parallel(ids, lambda sid: two_pass(book, sid, generate), workers, on_interrupt=getattr(generate, "interrupt", None))
        drafts = {sid: (book.work_dir / "two_pass" / sid / "draft.md").read_text().strip() for sid in ids}
        # Freeze a complete pass before reviewing any neighbor or dependency.
        history = []
        previous_label = None
        for label in ("initial_review", "repair_review"):
            parallel(ids, lambda sid: review(book, sid, drafts, generate, label, history=history,
                prior_review_label=previous_label), workers, on_interrupt=getattr(generate, "interrupt", None))
            parallel(ids, lambda sid: repair(book, sid, drafts, generate, label, history=history), workers, on_interrupt=getattr(generate, "interrupt", None))
            drafts = {sid: (book.work_dir / "repairs" / label / f"{sid}.md").read_text().strip()
                      for sid in ids}
            history.append((label, label))
            previous_label = label
        parallel(ids, lambda sid: review(book, sid, drafts, generate, "final_review", history=history,
            prior_review_label=previous_label), workers,
            on_interrupt=getattr(generate, "interrupt", None))
        drafts, label, history = close_review(book, drafts, generate, workers, 'final_review', history,
                                             max_rounds=max_review_rounds)
        return finish(book, drafts, generate, workers, label, history=history)


def run(output, workers=4, max_usd=200, max_calls=600, retry_credit_errors=False, batch=None, cache_ttl=None,
        max_review_rounds=2, continue_review=False, refresh_reviews=False):
    if type(max_review_rounds) is not int or not 0 <= max_review_rounds <= 10:
        raise ValueError('max_review_rounds must be an integer from 0 to 10')
    if refresh_reviews and not continue_review:
        raise ValueError('refresh_reviews requires continue_review')
    manifest = read_json(output / "run.json")
    cache_ttl = _journal_cache_ttl(cache_ttl)
    if manifest.get("cache_ttl", cache_ttl) != cache_ttl:
        raise ValueError(f"This run uses cache TTL {manifest['cache_ttl']}; resume with that setting")
    generate = Journal(output / "calls", max_usd=max_usd, max_calls=max_calls,
                       retry_credit_errors=retry_credit_errors, batch=batch, cache_ttl=cache_ttl)
    manifest.update(status="running", started_at=manifest.get("started_at") or stamp(),
                    max_usd=max_usd, max_calls=max_calls, workers=workers,
                    anthropic_transport="batch" if generate.batch else "stream", cache_ttl=cache_ttl,
                    chapter_cache=generate.cache_context,
                    max_review_rounds=max_review_rounds, refresh_reviews=refresh_reviews)
    write(output / "run.json", manifest)
    results, errors = {}, {}
    for bid in manifest["books"]:
        try:
            results[bid] = run_book(load_book(bid, workspace=output), generate, workers,
                                    max_review_rounds=max_review_rounds, continue_review=continue_review,
                                    refresh_reviews=refresh_reviews)
        except (BudgetExceeded, ValidationFailure) as exc:
            results[bid] = {'status': 'needs_review', 'quality_status': 'needs_review',
                            'execution_status': 'budget_exhausted' if isinstance(exc, BudgetExceeded) else 'invalid_output',
                            'reason': str(exc)}
            emit('book_needs_review', book=bid, **results[bid])
        except Exception as exc:
            errors[bid] = {"type": type(exc).__name__, "error": str(exc)}
            emit("book_failed", book=bid, **errors[bid])
        manifest.update(results=results, errors=errors, usage=generate.totals())
        write(output / "run.json", manifest)
    status = 'failed' if errors else ('needs_review' if any(r['status'] == 'needs_review' for r in results.values()) else 'complete')
    manifest.update(status=status, finished_at=stamp(),
                    usage=generate.totals())
    write(output / "run.json", manifest)
    emit("run_finished", status=manifest["status"], usage=manifest["usage"])
    return manifest


def main():
    from dotenv import load_dotenv
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "run"])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--books", nargs="+", default=["education", "secret_adversary"])
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--batch", action=argparse.BooleanOptionalAction, default=None,
                        help="Use discounted Anthropic Message Batches; ready workers share submissions.")
    parser.add_argument("--cache-ttl", choices=["off", "5m", "1h"], default=None,
                        help="Provider prompt-cache policy. Use off to omit cache markers.")
    parser.add_argument("--max-usd", type=float, default=200)
    parser.add_argument("--max-calls", type=int, default=600)
    parser.add_argument('--max-review-rounds', type=int, default=2,
                        help='Additional targeted repair/review rounds after final review (0–10).')
    parser.add_argument('--continue-review', action='store_true',
                        help='Continue an unchanged completed review edition without redrafting other chapters.')
    parser.add_argument('--refresh-reviews', action='store_true',
                        help='With --continue-review, reassess every retained chapter before bounded repairs.')
    parser.add_argument("--retry-credit-errors", action="store_true",
                        help="After checking the account, retry saved provider credit-balance errors.")
    args = parser.parse_args()
    if args.refresh_reviews and (args.action != 'run' or not args.continue_review):
        parser.error('--refresh-reviews requires run --continue-review')
    if args.action == "prepare":
        print(json.dumps(prepare(args.workspace.resolve(), args.output.resolve(), args.books), indent=2))
    else:
        result = run(args.output.resolve(), args.workers, args.max_usd, args.max_calls,
                     args.retry_credit_errors, batch=args.batch, cache_ttl=args.cache_ttl,
                     max_review_rounds=args.max_review_rounds, continue_review=args.continue_review,
                     refresh_reviews=args.refresh_reviews)
        if result['status'] == 'needs_review':
            raise SystemExit(2)
        if result["status"] != "complete":
            raise SystemExit(1)


if __name__ == "__main__":
    main()
