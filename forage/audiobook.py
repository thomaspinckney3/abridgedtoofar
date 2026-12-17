"""ElevenLabs audiobook generation for assembled abridgments.

The stage reads the published or work-tree abridgment.txt, splits it into
bounded narration chunks, sends each chunk to ElevenLabs text-to-speech, and
writes resumable artifacts under work/<book>/audiobook/.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .artifacts import Book
from .audio_timing import decode_speech_response, validate_timing
from .assemble import _plain_text_export, _segment_heading, _strip_existing_leading_heading
from .audio_settings import (DEFAULT_MODEL, DEFAULT_OUTPUT_FORMAT, DEFAULT_MAX_CHARS,
                             DEFAULT_CONTEXT_CHARS, validate_audio_settings)
from .production_state import confined_path

ELEVENLABS_TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech"
MANIFEST_VERSION = 4
NARRATION_VERSION = 2
CHAPTER_PAUSE_SECONDS = 0.65
_ROMAN_NUMBER = re.compile(r"M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})", re.I)
_NUMBERED_HEADING = re.compile(r"^(?:chapter|part|book|section|volume)\s+(?P<number>[IVXLCDM]+)(?=$|[\s.:–—-])", re.I)


class AudiobookError(RuntimeError):
    """Raised when audiobook generation cannot proceed."""


@dataclass
class AudiobookChunk:
    id: str
    text: str
    text_path: Path
    audio_path: Path
    text_sha256: str
    chapter_id: str | None = None
    chapter_title: str | None = None
    pause_before: bool = False

    @property
    def timing_path(self) -> Path:
        return self.audio_path.with_suffix(".timing.json")

    @property
    def char_count(self) -> int:
        return len(self.text)


@dataclass
class AudiobookResult:
    book_id: str
    source_path: Path
    output_dir: Path
    manifest_path: Path
    chunk_count: int
    generated_count: int
    skipped_count: int
    planned_count: int
    error_count: int
    total_chars: int
    combined_audio_path: Path | None
    published_audio_path: Path | None
    combine_error: str | None = None


class ElevenLabsClient:
    def __init__(self, api_key: str, *, timeout: float = 120.0,
                 retries: int = 2) -> None:
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise AudiobookError("timeout must be a positive finite number")
        if type(retries) is not int or retries < 0:
            raise AudiobookError("retries must be a nonnegative integer")
        self.api_key = api_key
        self.timeout = timeout
        self.retries = retries

    def text_to_speech(
        self,
        *,
        voice_id: str,
        text: str,
        model_id: str,
        output_format: str,
        voice_settings: dict[str, Any] | None = None,
        previous_text: str | None = None,
        next_text: str | None = None,
        seed: int | None = None,
        language_code: str | None = None,
        apply_text_normalization: str | None = None,
        enable_logging: bool = True,
    ) -> tuple[bytes, dict[str, Any]]:
        body: dict[str, Any] = {
            "text": text,
            "model_id": model_id,
        }
        if voice_settings:
            body["voice_settings"] = voice_settings
        if previous_text:
            body["previous_text"] = previous_text
        if next_text:
            body["next_text"] = next_text
        if seed is not None:
            body["seed"] = seed
        if language_code:
            body["language_code"] = language_code
        if apply_text_normalization:
            body["apply_text_normalization"] = apply_text_normalization

        params = {
            "output_format": output_format,
            "enable_logging": "true" if enable_logging else "false",
        }
        voice_path = urllib.parse.quote(voice_id, safe="")
        url = f"{ELEVENLABS_TTS_URL}/{voice_path}/with-timestamps"
        data, headers = self.post(url, body, params, accept="application/json")
        try:
            audio, timing = decode_speech_response(data, text)
        except ValueError as error:
            raise AudiobookError(str(error)) from error
        return audio, {**headers, "timing": timing}

    def post(self, url: str, body: dict, params: dict, *, accept: str) -> tuple[bytes, dict]:
        req = urllib.request.Request(
            f"{url}?{urllib.parse.urlencode(params)}",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={
                "xi-api-key": self.api_key,
                "Content-Type": "application/json",
                "Accept": accept,
            },
        )

        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = resp.read()
                    headers = {
                        "request_id": (
                            resp.headers.get("request-id")
                            or resp.headers.get("x-request-id")
                        ),
                        "character_cost": resp.headers.get(
                            "character-cost"
                        ),
                    }
                    return data, headers
            except urllib.error.HTTPError as e:
                error_text = _decode_error_body(e)
                if e.code not in (429, 500, 502, 503, 504):
                    raise AudiobookError(
                        f"ElevenLabs HTTP {e.code}: {error_text}"
                    ) from e
                last_error = AudiobookError(
                    f"ElevenLabs HTTP {e.code}: {error_text}"
                )
                if attempt < self.retries:
                    _sleep_before_retry(e, attempt)
            except (urllib.error.URLError, TimeoutError, ConnectionError,
                    http.client.IncompleteRead, http.client.RemoteDisconnected) as e:
                last_error = e
                if attempt < self.retries:
                    _sleep_before_retry(None, attempt)
        raise AudiobookError(f"ElevenLabs request failed: {last_error}")


def generate_audiobook(
    book: Book,
    *,
    voice_id: str | None,
    input_path: Path | None = None,
    output_dir: Path | None = None,
    model_id: str = DEFAULT_MODEL,
    output_format: str = DEFAULT_OUTPUT_FORMAT,
    max_chars: int = DEFAULT_MAX_CHARS,
    context_chars: int = DEFAULT_CONTEXT_CHARS,
    voice_settings: dict[str, Any] | None = None,
    seed: int | None = None,
    language_code: str | None = None,
    apply_text_normalization: str | None = "auto",
    enable_logging: bool = True,
    stitch: bool = True,
    combine: bool = True,
    overwrite: bool = False,
    dry_run: bool = False,
    limit: int | None = None,
    timeout: float = 120.0,
    retries: int = 2,
) -> AudiobookResult:
    source_path = input_path or default_abridgment_path(book)
    if not source_path.is_file():
        raise AudiobookError(f"no abridgment text at {source_path}; assemble this workspace or pass --input")
    settings = dict(voice_id=voice_id, model_id=model_id, output_format=output_format,
                    max_chars=max_chars, context_chars=context_chars, voice_settings=voice_settings,
                    seed=seed, language_code=language_code, apply_text_normalization=apply_text_normalization,
                    enable_logging=enable_logging, stitch=stitch, combine=combine)
    try:
        validate_audio_settings(settings)
    except ValueError as error:
        raise AudiobookError(str(error)) from error
    if limit is not None and (type(limit) is not int or limit < 0):
        raise AudiobookError("--limit must be a nonnegative integer")
    api_key = os.environ.get("ELEVENLABS_API_KEY")
    client = ElevenLabsClient(api_key or "", timeout=timeout, retries=retries)
    if not dry_run:
        if not api_key or not voice_id:
            raise AudiobookError("ELEVENLABS_API_KEY and a voice_id are required unless --dry-run is set")
        if combine:
            error = _combine_prerequisite(output_format)
            if error:
                raise AudiobookError(error)

    output_dir = output_dir or (book.work_dir / "audiobook")
    # Preview state never changes the provenance of generated audio.
    artifact_dir = output_dir / "preview" if dry_run else output_dir
    manifest_path = artifact_dir / "audiobook_manifest.json"
    chunks_dir, audio_dir = artifact_dir / "chunks", output_dir / "audio"
    text = source_path.read_text(encoding="utf-8")
    chunks = _make_chunks(text, max_chars=max_chars, chunks_dir=chunks_dir,
                          audio_dir=audio_dir, output_format=output_format, book=book)
    if not chunks:
        raise AudiobookError("abridgment text contains no narration chunks")
    chunks_dir.mkdir(parents=True, exist_ok=True)
    if not dry_run:
        audio_dir.mkdir(parents=True, exist_ok=True)
    old_manifest = _load_manifest(output_dir / "audiobook_manifest.json")
    requests = [_chunk_request(chunks, i, settings) for i in range(len(chunks))]
    entries = [_planned_entry(chunk, request, settings) for chunk, request in zip(chunks, requests)]
    if not dry_run and not overwrite:
        for index, (chunk, entry) in enumerate(zip(chunks, entries)):
            old = _old_chunk_entry(old_manifest, chunk, entry["request_sha256"])
            if old:
                entries[index] = {**old, "status": "skipped", "text_path": str(chunk.text_path),
                                  "audio_path": str(chunk.audio_path), "timing_path": str(chunk.timing_path), "api_ms": None,
                                  "chapter_id": chunk.chapter_id, "chapter_title": chunk.chapter_title,
                                  "pause_before": chunk.pause_before}
    manifest = {
        "version": MANIFEST_VERSION, "book_id": book.book_id,
        "source_text_path": str(source_path.resolve()), "source_text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "output_dir": str(output_dir), "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "dry_run": dry_run, **settings, "stitching_mode": "neighbor_text",
        "chunk_count": len(chunks), "total_chars": sum(c.char_count for c in chunks),
        "combined_audio_path": None, "published_audio_path": None, "combine_error": None,
        "chunks": entries,
    }
    # Include verified untouched entries, not just the processed prefix, so an
    # interruption during a repair cannot lose unrelated successful work.
    _checkpoint(manifest_path, manifest)
    for index, (chunk, request, entry) in enumerate(zip(chunks, requests, entries)):
        if dry_run:
            _atomic_write(chunk.text_path, (chunk.text + "\n").encode("utf-8"))
            entry["text_path"] = str(chunk.text_path)
        elif entry["status"] == "skipped" or (limit is not None and index >= limit):
            continue
        else:
            _synthesize_chunk(client, chunk, request, entry)
        # Outside the provider exception handler: a failed checkpoint stops the
        # run rather than silently spending more credits without durable state.
        _checkpoint(manifest_path, manifest)

    if combine and not dry_run:
        _publish_combined(book, chunks, output_dir, manifest)
    _checkpoint(manifest_path, manifest)
    return AudiobookResult(
        book_id=book.book_id, source_path=source_path, output_dir=output_dir,
        manifest_path=manifest_path, chunk_count=len(chunks),
        generated_count=manifest["generated_count"], skipped_count=manifest["skipped_count"],
        planned_count=manifest["planned_count"], error_count=manifest["error_count"],
        total_chars=manifest["total_chars"],
        combined_audio_path=Path(manifest["combined_audio_path"]) if manifest["combined_audio_path"] else None,
        published_audio_path=Path(manifest["published_audio_path"]) if manifest["published_audio_path"] else None,
        combine_error=manifest["combine_error"],
    )


def _chunk_request(chunks: list[AudiobookChunk], index: int, settings: dict) -> dict:
    request = {key: settings[key] for key in (
        "voice_id", "model_id", "output_format", "voice_settings", "seed",
        "language_code", "apply_text_normalization", "enable_logging")}
    # Text context is bounded, reproducible and does not expire. Provider IDs
    # remain diagnostic metadata, never inputs to subsequent paid requests.
    request.update(text=chunks[index].text,
                   previous_text=_context_before(chunks, index, settings["context_chars"]) if settings["stitch"] else None,
                   next_text=_context_after(chunks, index, settings["context_chars"]) if settings["stitch"] else None)
    return request


def _planned_entry(chunk: AudiobookChunk, request: dict, settings: dict) -> dict:
    return {
        "id": chunk.id, "chapter_id": chunk.chapter_id, "chapter_title": chunk.chapter_title,
        "pause_before": chunk.pause_before,
        "text_path": None, "audio_path": None, "chars": chunk.char_count,
        "text_sha256": chunk.text_sha256,
        "request_sha256": _json_sha256({"version": MANIFEST_VERSION, "provider": ELEVENLABS_TTS_URL,
                                       "request": request, "stitch": settings["stitch"],
                                       "context_chars": settings["context_chars"] if settings["stitch"] else 0}),
        "audio_sha256": None, "audio_size": None, "status": "planned",
        "timing_path": None, "timing_sha256": None, "timing_size": None,
        "request_id": None, "character_cost": None, "api_ms": None, "error": None,
    }


def _checkpoint(path: Path, manifest: dict) -> None:
    for status in ("generated", "skipped", "planned", "error"):
        manifest[status + "_count"] = sum(e["status"] == status for e in manifest["chunks"])
    _atomic_write_json(path, manifest)


def _synthesize_chunk(client: ElevenLabsClient, chunk: AudiobookChunk, request: dict, entry: dict) -> None:
    start = time.monotonic()
    try:
        audio, headers = client.text_to_speech(**request)
        if not isinstance(audio, bytes) or not audio:
            raise AudiobookError("ElevenLabs returned empty or invalid audio")
        timing = headers.get("timing")
        validate_timing(timing, chunk.text)
        timing_doc = {"version": 1, "time_base": "clip", "chunk_id": chunk.id,
                      "text_sha256": chunk.text_sha256, "audio_sha256": hashlib.sha256(audio).hexdigest(),
                      "request_sha256": entry["request_sha256"], **timing}
        timing_bytes = (json.dumps(timing_doc, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
        _replace_chunk_output(chunk, audio, timing_bytes)
        entry.update(status="generated", request_id=headers.get("request_id"),
                     character_cost=headers.get("character_cost"),
                     synthesized_at=time.time(), api_ms=int((time.monotonic() - start) * 1000),
                     audio_sha256=hashlib.sha256(audio).hexdigest(), audio_size=len(audio),
                     text_path=str(chunk.text_path), audio_path=str(chunk.audio_path),
                     timing_path=str(chunk.timing_path), timing_size=len(timing_bytes),
                     timing_sha256=hashlib.sha256(timing_bytes).hexdigest())
    except Exception as error:
        entry.update(status="error", error=str(error))


def _publish_combined(book: Book, chunks: list[AudiobookChunk], output_dir: Path, manifest: dict) -> None:
    if manifest["error_count"] or manifest["planned_count"]:
        manifest["combine_error"] = (f"cannot combine incomplete narration: {manifest['error_count']} failed "
                                     f"and {manifest['planned_count']} planned chunks")
        return
    if not all(_verified_audio(chunk.audio_path, entry) and _verified_timing(chunk, entry) for chunk, entry in zip(chunks, manifest["chunks"])):
        manifest["combine_error"] = "chunk audio or timing changed before combination"
        return
    try:
        combined, error = combine_audio_chunks(
            [c.audio_path for c in chunks], output_dir / f"audiobook{_extension(manifest['output_format'])}",
            output_format=manifest["output_format"],
            pause_before={c.audio_path for c in chunks if c.pause_before})
        manifest["combine_error"] = error
        if combined:
            manifest["combined_audio_path"] = str(combined)
            destination = book.source_path.parent / combined.name
            try:
                _atomic_write(destination, combined.read_bytes())
                manifest["published_audio_path"] = str(destination)
            except OSError as error:
                manifest["combine_error"] = f"could not publish combined audio: {error}"
    except OSError as error:
        manifest["combine_error"] = f"could not combine audio: {error}"


def default_abridgment_path(book: Book) -> Path:
    current = book.work_dir / "abridgment.txt"
    published = book.source_path.parent / "abridgment.txt"
    if current.exists():
        if published.exists() and current.read_bytes() != published.read_bytes():
            raise AudiobookError("work and published abridgments differ; select the intended edition with --input")
        return current
    if published.exists():
        return published
    return current


def split_text_into_chunks(text: str, *, max_chars: int = DEFAULT_MAX_CHARS
                           ) -> list[str]:
    chunks: list[str] = []
    current = ""
    for unit in _split_units(text, max_chars=max_chars):
        sep = "\n\n" if current else ""
        candidate = f"{current}{sep}{unit}" if current else unit
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
        current = unit
    if current:
        chunks.append(current)
    return chunks


def _combine_prerequisite(output_format: str) -> str | None:
    if not output_format.startswith("mp3_"):
        return "automatic combine currently supports mp3 output only; select --no-combine for separate chunks"
    if not shutil.which("ffmpeg"):
        return "ffmpeg not found; install ffmpeg or select --no-combine before synthesis"
    return None


def combine_audio_chunks(
    audio_paths: list[Path],
    output_path: Path,
    *,
    output_format: str,
    pause_before: set[Path] | None = None,
) -> tuple[Path | None, str | None]:
    error = _combine_prerequisite(output_format)
    if error:
        return None, error
    ffmpeg = shutil.which("ffmpeg")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    # ffmpeg can leave a partial output on failure. Keep the previous complete
    # combined file until a nonempty replacement has been produced.
    with tempfile.TemporaryDirectory(prefix=".combine-", dir=output_path.parent) as temp:
        scratch = Path(temp)
        staged = scratch / output_path.name
        list_path = output_path.with_suffix(".concat.txt")
        base = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
        try:
            if pause_before and any(path in pause_before for path in audio_paths[1:]):
                match = re.fullmatch(r"mp3_(\d+)_(\d+)", output_format)
                if not match:
                    raise AudiobookError("chapter pauses require an MP3 sample rate and bitrate")
                rate, bitrate = match.groups()
                inputs = scratch / "inputs"
                inputs.mkdir()
                silence = inputs / "chapter-pause.mp3"
                subprocess.run(
                    [*base, "-f", "lavfi", "-i", f"anullsrc=r={rate}:cl=mono", "-t",
                     str(CHAPTER_PAUSE_SECONDS), "-b:a", f"{bitrate}k", str(silence)],
                    check=True, capture_output=True, text=True)
                paths = []
                for path in audio_paths:
                    if paths and path in pause_before:
                        paths.append(silence)
                    paths.append(path)
                audio_paths = paths
                list_path = scratch / list_path.name
            list_path.write_text(
                "".join(f"file '{_ffmpeg_path(p)}'\n" for p in audio_paths), encoding="utf-8")
            cmd = [*base, "-f", "concat", "-safe", "0", "-i", str(list_path), "-c", "copy", str(staged)]
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            if not staged.is_file() or not staged.stat().st_size:
                raise AudiobookError("ffmpeg returned no audio")
            staged.replace(output_path)
            return output_path, None
        except subprocess.CalledProcessError as e:
            msg = (e.stderr or e.stdout or str(e)).strip()
            return None, msg
        except (OSError, AudiobookError) as e:
            return None, str(e)


def _narration_plan(book: Book | None) -> dict:
    plan_path = book.work_dir / "plan.json" if book else None
    if not plan_path or not plan_path.exists():
        return {"segments": []}
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        if not isinstance(plan["segments"], list):
            raise ValueError("segments must be a list")
        for segment in plan["segments"]:
            sid = segment["id"]
            if not isinstance(sid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", sid):
                raise ValueError("invalid chapter ID")
        return plan
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        raise AudiobookError(f"invalid chapter plan at {plan_path}: {error}") from error


def narration_opening(book: Book, plan: dict) -> str:
    title = str(book.metadata.get("title") or "").strip() or str(plan.get("title") or "").strip()
    author = str(book.metadata.get("author") or "").strip() or str(plan.get("author") or "").strip()
    lines = [line for line in (title, f"By {author}" if author else "") if line]
    return "\n\n".join(line if line.endswith((".", "?", "!")) else f"{line}." for line in lines)


def _chapter_headings(segment: dict) -> set[str]:
    return {" ".join(value.split()) for value in (
        _segment_heading(segment), str(segment.get("raw_heading") or ""), str(segment.get("title") or "")
    ) if value.strip()}


def _chapter_units(text: str, book: Book | None, *, plan: dict | None = None
                   ) -> list[tuple[str | None, str | None, str]]:
    """Slice existing chapter headings without guessing from the prose."""
    plan = _narration_plan(book) if plan is None else plan
    headings = {}
    for segment in plan["segments"]:
        for heading in _chapter_headings(segment):
            headings.setdefault(heading, {})[segment["id"]] = _segment_heading(segment)
    boundaries, seen = [], set()
    cursor = 0
    for separator in [*re.finditer(r"\n[ \t]*\n+", text), None]:
        end = separator.start() if separator else len(text)
        candidates = headings.get(" ".join(text[cursor:end].split()), {})
        if candidates:
            if len(candidates) != 1:
                return [(None, None, text)]
            sid, title = next(iter(candidates.items()))
            if sid in seen:
                return [(None, None, text)]
            seen.add(sid)
            boundaries.append((cursor, "ch-" + sid, title))
        cursor = separator.end() if separator else len(text)
    if not boundaries:
        return [(None, None, text)]
    if text[:boundaries[0][0]].strip():
        boundaries.insert(0, (0, "opening", "Opening"))
    else:
        boundaries[0] = (0, *boundaries[0][1:])
    return [(sid, title, text[start:boundaries[i + 1][0] if i + 1 < len(boundaries) else len(text)])
            for i, (start, sid, title) in enumerate(boundaries)]


def _draft_body(book: Book, segment: dict) -> str | None:
    sid = segment["id"]
    path = confined_path(book.work_dir, f"segments/{sid}.md")
    if path.is_file():
        draft = path.read_text(encoding="utf-8")
        heading = _segment_heading(segment)
        return _plain_text_export(_strip_existing_leading_heading(draft, heading, segment) if heading else draft)
    alignment = confined_path(book.work_dir, f"alignments/{sid}.json")
    if alignment.is_file():
        data = json.loads(alignment.read_text(encoding="utf-8"))
        paragraphs = data.get("draft_paragraphs") if isinstance(data, dict) else None
        if isinstance(paragraphs, list) and all(isinstance(p, str) for p in paragraphs):
            return _plain_text_export("\n\n".join(paragraphs))
    return None


def _matched_chapter_units(text: str, book: Book, segments: list[dict]
                           ) -> list[tuple[str, str, str, bool]]:
    """Recover omitted headings only if saved chapter bodies cover the input in order."""
    if len({segment["id"] for segment in segments}) != len(segments):
        return []
    paragraphs = re.split(r"\n\s*\n", text.strip())
    normalized = [" ".join(p.split()) for p in paragraphs]
    cursor, units = 0, []
    for segment in segments:
        if segment.get("skipped") or (
            segment.get("diegetic_status") == "extradiegetic" and segment.get("target_word_count") == 0
        ):
            continue
        draft = _draft_body(book, segment)
        if draft is None:
            return []
        if not draft.strip():
            continue
        body = [" ".join(p.split()) for p in re.split(r"\n\s*\n", draft.strip())]
        end = cursor + len(body)
        has_heading = (cursor < len(paragraphs) and normalized[cursor] in _chapter_headings(segment)
                       and normalized[cursor + 1:end + 1] == body)
        if has_heading:
            end += 1
        elif normalized[cursor:end] != body:
            return []
        chapter_id = f"ch-{segment['id']}"
        title = _segment_heading(segment)
        excerpt = "\n\n".join(paragraphs[cursor:end])
        if has_heading:
            units.append((chapter_id, title, excerpt, False))
        else:
            number = str(segment.get("number") or "").strip() or str(len(units) + 1)
            label = f"Chapter {number}"
            units.append((chapter_id, title or label, f"{label}.\n\n{excerpt}", True))
        cursor = end
    return units if cursor == len(paragraphs) else []


def _spoken_numbered_heading(text: str) -> str:
    """Render Roman numerals in a known chapter heading for speech."""
    heading, *body = re.split(r"\n\s*\n", text.lstrip(), maxsplit=1)
    match = _NUMBERED_HEADING.match(heading)
    numeral = match["number"] if match else heading.strip().removesuffix(".")
    if not numeral or not _ROMAN_NUMBER.fullmatch(numeral):
        return text

    digits = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    values = [digits[letter] for letter in numeral.upper()]
    number = sum(-value if value < following else value
                 for value, following in zip(values, values[1:] + [0]))
    if match:
        spoken = f"{heading[:match.start('number')]}{number}{heading[match.end('number'):]}"
    else:
        spoken = f"Chapter {number}."
    return "\n\n".join([spoken, *body])


def _make_chunks(text: str, *, max_chars: int, chunks_dir: Path,
                 audio_dir: Path, output_format: str, book: Book | None = None) -> list[AudiobookChunk]:
    if not text.strip():
        return []
    extension = _extension(output_format)
    plan = _narration_plan(book)
    units = []
    if book and plan["segments"]:
        # Saved bodies serve as evidence for unlabelled boundaries. A custom
        # input that differs from them retains the ordinary heading-based split.
        try:
            units = _matched_chapter_units(text, book, plan["segments"])
        except (OSError, ValueError):
            pass
    if not units:
        units = [(*unit, False) for unit in _chapter_units(text, book, plan=plan)]
    opening = narration_opening(book, plan) if book else ""
    if opening:
        units.insert(0, ("intro", "Book introduction", opening, False))
    chunks: list[AudiobookChunk] = []
    for chapter_id, title, body, pause in units:
        if chapter_id and chapter_id.startswith("ch-"):
            body = _spoken_numbered_heading(body)
        for i, chunk_text in enumerate(split_text_into_chunks(body, max_chars=max_chars), 1):
            chunk_id = f"{chapter_id}-{i:04d}" if chapter_id else f"{i:04d}"
            chunks.append(AudiobookChunk(
                id=chunk_id, text=chunk_text,
                text_path=chunks_dir / f"{chunk_id}.txt",
                audio_path=audio_dir / f"{chunk_id}{extension}",
                text_sha256=hashlib.sha256(chunk_text.encode("utf-8")).hexdigest(),
                chapter_id=chapter_id, chapter_title=title, pause_before=pause and i == 1,
            ))
    return chunks


def _split_units(text: str, *, max_chars: int) -> list[str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []
    paragraphs = [
        re.sub(r"\n+", " ", part).strip()
        for part in re.split(r"\n\s*\n", normalized)
        if part.strip()
    ]
    units: list[str] = []
    for paragraph in paragraphs:
        if len(paragraph) <= max_chars:
            units.append(paragraph)
            continue
        units.extend(_split_long_paragraph(paragraph, max_chars=max_chars))
    return units


def _split_long_paragraph(text: str, *, max_chars: int) -> list[str]:
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+", text)
        if s.strip()
    ]
    units: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                units.append(current)
                current = ""
            units.extend(_split_words(sentence, max_chars=max_chars))
            continue
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                units.append(current)
            current = sentence
    if current:
        units.append(current)
    return units


def _split_words(text: str, *, max_chars: int) -> list[str]:
    units: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip() if current else word
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                units.append(current)
            if len(word) > max_chars:
                units.extend(
                    word[i:i + max_chars] for i in range(0, len(word), max_chars)
                )
                current = ""
            else:
                current = word
    if current:
        units.append(current)
    return units


def _context_before(chunks: list[AudiobookChunk], index: int,
                    context_chars: int) -> str | None:
    if index <= 0 or context_chars == 0 or chunks[index - 1].chapter_id != chunks[index].chapter_id:
        return None
    return chunks[index - 1].text[-context_chars:]


def _context_after(chunks: list[AudiobookChunk], index: int,
                   context_chars: int) -> str | None:
    if index >= len(chunks) - 1 or context_chars == 0 or chunks[index + 1].chapter_id != chunks[index].chapter_id:
        return None
    return chunks[index + 1].text[:context_chars]


def _old_chunk_entry(manifest: dict[str, Any] | None,
                     chunk: AudiobookChunk,
                     request_sha256: str) -> dict[str, Any]:
    if (not manifest or manifest.get("version") != MANIFEST_VERSION
            or manifest.get("dry_run") is not False):
        return {}
    items = manifest.get("chunks")
    if not isinstance(items, list):
        return {}
    for item in items:
        if (isinstance(item, dict)
                and item.get("id") == chunk.id
                and item.get("status") in ("generated", "skipped")
                and item.get("error") is None
                and item.get("text_sha256") == chunk.text_sha256
                and item.get("request_sha256") == request_sha256
                and _verified_audio(chunk.audio_path, item)
                and _verified_timing(chunk, item)):
            try:
                if chunk.text_path.read_text(encoding="utf-8") == chunk.text + "\n":
                    return item
            except (OSError, UnicodeError):
                pass
    return {}


def _verified_audio(path: Path, entry: dict[str, Any]) -> bool:
    try:
        audio = path.read_bytes()
    except OSError:
        return False
    return (bool(audio)
            and len(audio) == entry.get("audio_size")
            and hashlib.sha256(audio).hexdigest() == entry.get("audio_sha256"))


def _verified_timing(chunk: AudiobookChunk, entry: dict) -> bool:
    try:
        data = chunk.timing_path.read_bytes()
        if len(data) != entry.get("timing_size") or hashlib.sha256(data).hexdigest() != entry.get("timing_sha256"):
            return False
        document = json.loads(data)
        if (document["version"] != 1 or document["time_base"] != "clip" or document["chunk_id"] != chunk.id
                or document["text_sha256"] != chunk.text_sha256
                or document["audio_sha256"] != entry.get("audio_sha256")
                or document["request_sha256"] != entry.get("request_sha256")):
            return False
        validate_timing({k: document[k] for k in ("alignment", "normalized_alignment")}, chunk.text)
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _json_sha256(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".audiobook-",
                                     delete=False) as handle:
        staged = Path(handle.name)
        try:
            handle.write(data)
            handle.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def _atomic_write_json(path: Path, data: Any) -> None:
    _atomic_write(path, (json.dumps(data, indent=2, ensure_ascii=False) + "\n")
                  .encode("utf-8"))


def _replace_chunk_output(chunk: AudiobookChunk, audio: bytes, timing: bytes) -> None:
    """Stage audio, text and timing, restoring outputs if any replacement fails.

    The manifest is written only after success. A process interruption between
    replacements is detected by the next run's byte and sidecar checks.
    """
    temp_dir = Path(tempfile.mkdtemp(prefix=".chunk-", dir=chunk.audio_path.parent))
    retain_recovery = False
    try:
        replacements = [
            (chunk.audio_path, audio),
            (chunk.text_path, (chunk.text + "\n").encode("utf-8")),
            (chunk.timing_path, timing),
        ]
        backups: dict[Path, Path | None] = {}
        staged: dict[Path, Path] = {}
        for index, (path, content) in enumerate(replacements):
            staged[path] = temp_dir / f"{index}.new"
            staged[path].write_bytes(content)
            backup = temp_dir / f"{index}.old" if path.exists() else None
            if backup is not None:
                shutil.copyfile(path, backup)
            backups[path] = backup
        replaced: list[Path] = []
        try:
            for path, _ in replacements:
                staged[path].replace(path)
                replaced.append(path)
        except BaseException as error:
            rollback_errors = []
            for path in reversed(replaced):
                backup = backups[path]
                try:
                    if backup is None:
                        path.unlink(missing_ok=True)
                    else:
                        backup.replace(path)
                except OSError as rollback_error:
                    rollback_errors.append((path, backup, rollback_error))
            if rollback_errors:
                retain_recovery = True
                recovery = "; ".join(
                    f"restore {path} from {backup}" if backup else f"remove partial {path}"
                    for path, backup, _ in rollback_errors
                )
                raise AudiobookError(
                    f"chunk replacement rollback failed; recovery files retained in "
                    f"{temp_dir}: {recovery}"
                ) from error
            raise
    finally:
        if not retain_recovery:
            shutil.rmtree(temp_dir, ignore_errors=True)


def _load_manifest(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def _extension(output_format: str) -> str:
    if output_format.startswith("mp3_"):
        return ".mp3"
    if output_format.startswith("wav_"):
        return ".wav"
    if output_format.startswith("pcm_"):
        return ".pcm"
    if output_format.startswith("ulaw_"):
        return ".ulaw"
    return ".audio"


def _accept_header(output_format: str) -> str:
    if output_format.startswith("mp3_"):
        return "audio/mpeg"
    if output_format.startswith("wav_"):
        return "audio/wav"
    return "application/octet-stream"


def _decode_error_body(error: urllib.error.HTTPError) -> str:
    try:
        body = error.read().decode("utf-8", errors="replace")
    except Exception:
        body = ""
    return body.strip() or error.reason


def _sleep_before_retry(error: urllib.error.HTTPError | None,
                        attempt: int) -> None:
    retry_after = None
    if error is not None:
        retry_after = error.headers.get("retry-after")
    try:
        delay = float(retry_after) if retry_after else 0.5 * (2 ** attempt)
    except ValueError:
        delay = 0.5 * (2 ** attempt)
    time.sleep(min(delay, 10.0))


def _ffmpeg_path(path: Path) -> str:
    return str(path.resolve()).replace("'", "'\\''")
