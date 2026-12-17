"""Plan and checkpoint reusable ElevenLabs clips from a validated dramatic script."""
from __future__ import annotations

from collections.abc import Iterable
from contextlib import nullcontext
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil

from .artifacts import Book
from .assemble import _segment_heading
from .audio_timing import decode_audio_response, validate_alignment
from .audiobook import ElevenLabsClient, _narration_plan, _spoken_numbered_heading, narration_opening
from .dramatize import load_current_script, sound_prompt
from .production_state import _atomic_bytes, atomic_json, book_lock, confined_path, digest, sha256_file

MODEL = "eleven_v4"
SFX_MODEL = "eleven_text_to_sound_v3"
SFX_TEXT_LIMIT = 450
OUTPUT_FORMAT = "mp3_44100_128"
MAX_CHARS = 2000
MAX_VOICES = 10
MANIFEST_VERSION = 2
_DIALOGUE = "https://api.elevenlabs.io/v1/text-to-dialogue/with-timestamps"
_SFX = "https://api.elevenlabs.io/v1/sound-generation"
_ROOT = "radio_play/audio"
_SENTENCE_BREAK = re.compile(r"[.!?…][\u2019\u201d\"')]*(?=\s)")
_WORD_BREAK = re.compile(r"\s+")
_DELIVERY_TAGS = {"chuckling": "[chuckles]", "with a sigh": "[sighs]"}
_SECTION_HEADING = re.compile(
    r"^(chapter|part|book|section|volume)\s+(?:\d+|[IVXLCDM]+|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"(?=$|[\s.:–—-])", re.I,
)
_UNNUMBERED_HEADING = re.compile(r"^(?:prologue|epilogue|preface|foreword|afterword|introduction|conclusion)\b", re.I)


def _chapter_segment(segment: dict) -> bool:
    kind = segment.get("kind")
    if kind:
        return kind in ("chapter", "prose")
    heading = _segment_heading(segment)
    labeled = _SECTION_HEADING.match(heading)
    return not _UNNUMBERED_HEADING.match(heading) and (not labeled or labeled[1].casefold() == "chapter")


def radio_play_opening(book: Book, chapter_id: str) -> list[dict]:
    """Build the section announcement and the opening chapter's book credit."""
    plan = _narration_plan(book)
    chapter_number = 0
    for segment in plan["segments"]:
        chapter = _chapter_segment(segment)
        chapter_number += chapter
        if segment["id"] == chapter_id:
            break
    else:
        raise ValueError(f"chapter {chapter_id} is missing from the plan")

    heading = _segment_heading(segment)
    if chapter and not _SECTION_HEADING.match(heading):
        raw = str(segment.get("raw_heading") or "").strip().rstrip(".")
        bare_number = raw if raw.isdecimal() or _spoken_numbered_heading(raw) != raw else ""
        number = str(segment.get("number") or bare_number or chapter_number).strip()
        if bare_number:
            heading = str(segment.get("title") or "").strip()
        if heading.rstrip(".") == number:
            heading = ""
        heading = f"Chapter {number}. {heading}".rstrip()
    heading = _spoken_numbered_heading(heading) or str(segment.get("kind") or "Chapter")
    heading = re.sub(r"\bLtd\.?$", "Limited", heading, flags=re.I)
    if not heading.endswith((".", "?", "!")):
        heading += "."
    retained = [item for item in plan["segments"]
                if not item.get("skipped") and item.get("target_word_count") != 0]
    first = next((item for item in retained if _chapter_segment(item)), retained[0] if retained else None)
    title = narration_opening(book, plan) if segment is first else ""
    opening = [{"kind": "title", "text": title}] if title else []
    return [*opening, {"kind": "chapter", "text": heading}]


def _casting(path: Path) -> tuple[dict, dict]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or config.keys() - {"voices", "aliases"}:
        raise ValueError("casting must contain voices and optional aliases")
    voices, aliases = config.get("voices", {}), config.get("aliases", {})
    for key, table in (("voices", voices), ("aliases", aliases)):
        if not isinstance(table, dict) or any(
            not sid or not isinstance(value, str) or not value.strip() or value != value.strip()
            for sid, value in table.items()
        ):
            raise ValueError(f"casting {key} must map nonempty role IDs to nonempty strings")
    if set(aliases) & set(voices) or set(aliases.values()) & set(aliases):
        raise ValueError("casting aliases must point directly to roles without overlapping voice assignments")
    return voices, aliases


def _turns(beat: dict, voice_id: str | None, max_chars: int):
    text = beat["text"]
    tags = " ".join(_DELIVERY_TAGS[d.casefold()] for d in beat["delivery"] if d.casefold() in _DELIVERY_TAGS)
    prefix = f"{tags} " if tags and len(tags) + 1 < max_chars else ""
    # Keep slices reversible so quote anchors can be translated to request text.
    start, stop = len(text) - len(text.lstrip()), len(text.rstrip())
    while start < stop:
        limit = max_chars - len(prefix)
        window = text[start:min(stop, start + limit)]
        length = len(window)
        if start + length < stop:
            sentences = list(_SENTENCE_BREAK.finditer(text[start:start + length + 1]))
            if sentences:
                length = sentences[-1].end()
            elif not text[start + length].isspace():
                words = list(_WORD_BREAK.finditer(window))
                if words:
                    length = words[-1].end()
        spoken = window[:length].rstrip()
        end = start + len(spoken)
        turn = {"beat_id": beat["id"], "start": start, "end": end}
        if prefix:
            turn["input_start"] = len(prefix)
        yield turn, {"text": prefix + spoken, "voice_id": voice_id}
        prefix = ""
        start += length
        while start < stop and text[start].isspace():
            start += 1


def _request(url: str, body: dict) -> dict:
    return {"url": url, "body": body, "params": {"output_format": OUTPUT_FORMAT}}


def _split_scene(scene: dict, cast: dict, max_chars: int):
    turns, inputs, chars, voices = [], [], 0, set()
    for beat in scene["beats"]:
        role = cast[beat["speaker"]]
        voice = ("voice", role["voice_id"]) if role["voice_id"] else ("role", role["role"])
        for turn, item in _turns(beat, role["voice_id"], max_chars):
            length = len(item["text"])
            if inputs and (chars + length > max_chars or len(voices | {voice}) > MAX_VOICES):
                yield _request(_DIALOGUE, {"model_id": MODEL, "inputs": inputs}), turns
                turns, inputs, chars, voices = [], [], 0, set()
            turns.append(turn)
            inputs.append(item)
            chars += length
            voices.add(voice)
    yield _request(_DIALOGUE, {"model_id": MODEL, "inputs": inputs}), turns


def _fit_description(text: str, limit: int) -> str:
    """Keep the source at the front and take direction at the end."""
    if len(text) <= limit:
        return text
    tail = min(120, limit // 3)
    head = text[:limit - tail - 3].rsplit(" ", 1)[0]
    return head + " … " + text[-tail:].split(" ", 1)[-1]


def _recording_prompt(cue: dict) -> str:
    """Fit the SFX endpoint's limit without changing accepted request keys."""
    full = sound_prompt(cue)
    if len(full) <= SFX_TEXT_LIMIT:
        return full
    # Drop repetitive boilerplate before trimming the acoustic description.
    context = ""
    if env := cue.get("environment"):
        context = f" Seamless loop. {_fit_description(env['place'], 45)}. {_fit_description(env['perspective'], 75)}."
    elif event := cue.get("performance"):
        context = (f" {_fit_description(event['emotion'], 30)}, {event['force']} force. "
                   f"{_fit_description(event['gesture'], 85)}")
    if cue.get("behavior"):
        context += f" {cue['behavior'].capitalize()}."
    return _fit_description(cue["prompt"], SFX_TEXT_LIMIT - len(context)) + context


def _effect_item(cue: dict) -> dict:
    if "recording_sha256" in cue:
        request = {"url": "local:foley", "body": {"sha256": cue["recording_sha256"]}, "params": {}}
    else:
        body = {key: cue[key] for key in ("duration_seconds", "loop", "prompt_influence")}
        body.update(model_id=SFX_MODEL, text=_recording_prompt(cue))
        request = _request(_SFX, body)
    return {"cue_id": cue["id"], "request": request}


def _plan(artifact: dict, voices: dict, aliases: dict, max_chars: int, *, opening: list[dict]) -> dict:
    chapter_id, script = artifact["chapter_id"], artifact["script"]
    used = {beat["speaker"] for scene in script["scenes"] for beat in scene["beats"]}
    if opening:
        used.add("narrator")
    cast = {}
    for speaker in script["speakers"]:
        sid = speaker["id"]
        if sid in used:
            key = f"{chapter_id}:{sid}" if speaker["kind"] == "unknown" else sid
            role = aliases.get(key, key)
            cast[sid] = {"name": speaker["name"], "role": role, "voice_id": voices.get(role)}
    introductions = []
    for item in opening:
        speech = {"beats": [{"id": item["kind"], "speaker": "narrator", "text": item["text"], "delivery": []}]}
        dialogue = [{"request": request, "turns": turns} for request, turns in _split_scene(speech, cast, max_chars)]
        introductions.append({**item, "dialogue": dialogue})
    scenes = []
    for scene in script["scenes"]:
        dialogue = [{"request": request, "turns": turns} for request, turns in _split_scene(scene, cast, max_chars)]
        retakes = {beat["id"]: beat["dialogue_take"] for beat in scene["beats"] if "dialogue_take" in beat}
        for clip in dialogue:
            take = max(retakes.get(turn["beat_id"], 0) for turn in clip["turns"])
            if take:
                clip["dialogue_take"] = take
        effects = [_effect_item(cue) for cue in scene["sound_effects"]]
        scenes.append({"id": scene["id"], "title": scene["title"], "dialogue": dialogue, "effects": effects})
    return {"version": MANIFEST_VERSION, "book_id": artifact["book_id"], "chapter_id": chapter_id,
            "script_sha256": digest(artifact), "cast": cast, "opening": introductions, "scenes": scenes}


def _dialogue_timing(response: dict, inputs: list[dict]) -> dict:
    alignment = response.get("alignment")
    normalized = response.get("normalized_alignment")
    for value in (alignment, normalized):
        if value is not None:
            validate_alignment(value)
    segments = response.get("voice_segments")
    if not isinstance(segments, list):
        raise ValueError("dialogue response is missing voice segments")
    covered, verified = set(), []
    for segment in segments:
        if not isinstance(segment, dict):
            raise ValueError("invalid dialogue voice segment")
        index = segment.get("dialogue_input_index")
        start, end = segment.get("start_time_seconds"), segment.get("end_time_seconds")
        first, last = segment.get("character_start_index"), segment.get("character_end_index")
        if (type(index) is not int or not 0 <= index < len(inputs)
                or segment.get("voice_id") != inputs[index]["voice_id"]
                or any(type(t) not in (int, float) or not math.isfinite(t) for t in (start, end))
                or not 0 <= start < end
                or type(first) is not int or type(last) is not int or not 0 <= first <= last):
            raise ValueError("invalid dialogue voice segment")
        covered.add(index)
        verified.append({"dialogue_input_index": index, "voice_id": segment["voice_id"],
                         "start_time_seconds": start, "end_time_seconds": end,
                         "character_start_index": first, "character_end_index": last})
    if covered != set(range(len(inputs))):
        raise ValueError("dialogue response lacks timing for one or more input turns")
    return {"voice_segments": verified, "alignment": alignment, "normalized_alignment": normalized}


def _is_mp3(audio: bytes) -> bool:
    return len(audio) >= 4 and (audio.startswith(b"ID3") or (audio[0] == 0xff and audio[1] & 0xe0 == 0xe0))


def _cached_audio(path: Path, audio_path: Path, request: dict) -> dict | None:
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
        audio = audio_path.read_bytes()
        if (info["version"] != 1 or info["request"] != request or not _is_mp3(audio)
                or digest(info["timing"]) != info["timing_sha256"]
                or hashlib.sha256(audio).hexdigest() != info["audio_sha256"]):
            return None
        if request["url"] == _DIALOGUE:
            _dialogue_timing(info["timing"], request["body"]["inputs"])
        return info
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _generate_clip(client: ElevenLabsClient, request: dict) -> tuple[bytes, dict]:
    dialogue = request["url"] == _DIALOGUE
    data, headers = client.post(**request, accept="application/json" if dialogue else "audio/mpeg")
    timing = None
    if dialogue:
        data, response = decode_audio_response(data)
        timing = _dialogue_timing(response, request["body"]["inputs"])
    if not _is_mp3(data):
        raise ValueError("ElevenLabs returned invalid MP3 data")
    return data, {"version": 1, "request": request, "timing": timing, "timing_sha256": digest(timing),
                  "audio_sha256": hashlib.sha256(data).hexdigest(),
                  "provider_request_id": headers.get("request_id"),
                  "character_cost": headers.get("character_cost")}


def _prepare_clips(book: Book, items: Iterable[dict], client: ElevenLabsClient | None, execute: bool) -> dict:
    counts = {"generated": 0, "reused": 0, "planned": 0, "uncast": 0}
    counted = set()
    for item in items:
        request = item["request"]
        if any(turn["voice_id"] is None for turn in request["body"].get("inputs", [])):
            counts["uncast"] += 1
            continue
        key = digest(request)
        if item.get("dialogue_take"):
            key = digest({"request": request, "take": item["dialogue_take"]})
        if request["url"] == "local:foley":
            fingerprint = request["body"]["sha256"]
            if not re.fullmatch("[0-9a-f]{64}", fingerprint):
                raise ValueError("invalid local recording digest")
            relative = f"{_ROOT}/foley/{fingerprint}.mp3"
            source = confined_path(book.work_dir, relative)
            if not source.is_file() or sha256_file(source) != fingerprint or not _is_mp3(source.read_bytes()):
                raise ValueError(f"missing or changed local recording for {item['cue_id']}")
            item.update(audio_path=relative, audio_sha256=fingerprint)
            if key not in counted:
                counts["reused"] += 1
                counted.add(key)
            continue
        relative_path = f"{_ROOT}/clips/{key}"
        info_path = confined_path(book.work_dir, f"{relative_path}.json")
        audio_path = confined_path(book.work_dir, f"{relative_path}.mp3")
        info = _cached_audio(info_path, audio_path, request)
        status = "reused" if info else "planned"
        if info is None and execute:
            if client is None:
                api_key = os.environ.get("ELEVENLABS_API_KEY")
                if not api_key:
                    raise ValueError("ELEVENLABS_API_KEY is required to generate missing clips")
                client = ElevenLabsClient(api_key)
            audio, info = _generate_clip(client, request)
            _atomic_bytes(audio_path, audio)
            atomic_json(info_path, info)
            status = "generated"
        if key not in counted:
            counts[status] += 1
            counted.add(key)
        if info:
            item.update(audio_path=f"{relative_path}.mp3", metadata_path=f"{relative_path}.json",
                        audio_sha256=info["audio_sha256"], metadata_sha256=sha256_file(info_path))
        else:
            for field in ("audio_path", "metadata_path", "audio_sha256", "metadata_sha256"):
                item.pop(field, None)
    return counts


def prepare_radio_play(book: Book, chapter_id: str, *, casting: Path | None = None,
                       max_chars: int = MAX_CHARS, execute: bool = False,
                       client: ElevenLabsClient | None = None, include_dialogue_timing: bool = False,
                       proposed_script: dict | None = None) -> dict:
    """Preview or prepare dialogue and effect clips. No final mix is written."""
    if type(max_chars) is not int or not 1 <= max_chars <= MAX_CHARS:
        raise ValueError(f"max_chars must be from 1 to {MAX_CHARS}")
    if execute and proposed_script is not None:
        raise ValueError("save a proposed script before generating its audio")
    with book_lock(book) if execute else nullcontext():
        artifact = load_current_script(book, chapter_id)
        if proposed_script is not None:
            artifact = {**artifact, "script": proposed_script}
        casting_path = casting or confined_path(book.work_dir, "radio_play/casting.json")
        cast = _casting(casting_path) if casting is not None or casting_path.exists() else ({}, {})
        opening = radio_play_opening(book, chapter_id)
        plan = _plan(artifact, *cast, max_chars, opening=opening)
        missing = sorted({role["role"] for role in plan["cast"].values() if role["voice_id"] is None})
        if execute and missing:
            raise ValueError(f"casting is missing voice IDs for {', '.join(missing)}")
        relative_path = f"{_ROOT}/chapters/{chapter_id}.json"
        path = confined_path(book.work_dir, relative_path)
        dialogue = (item for scene in [*plan["opening"], *plan["scenes"]] for item in scene["dialogue"])
        effects = [item for scene in plan["scenes"] for item in scene["effects"]]
        effect_counts = _prepare_clips(book, effects, None, False)
        actions = {cue["id"] for scene in artifact["script"]["scenes"]
                   for cue in scene["sound_effects"] if cue["kind"] == "action"}
        if execute and any(item["cue_id"] in actions and "audio_path" not in item for item in effects):
            if shutil.which("ffmpeg") is None:
                raise ValueError("FFmpeg is required to check action timing before effect synthesis")
        dialogue_counts = _prepare_clips(book, dialogue, client, execute)
        if actions or include_dialogue_timing:
            from .radio_play_mix import inspect_radio_play_timing
            timing = inspect_radio_play_timing(book, artifact["script"], plan, include_dialogue=include_dialogue_timing)
        else:
            timing = {"recorded_dialogue": [], "actions": []}
        if execute and effect_counts["planned"]:
            blocked = [check for check in timing["actions"] if check["blocks_generation"]]
            if blocked:
                summary = "; ".join(f"{check['cue_id']}: {check['reason']}" for check in blocked)
                raise ValueError(f"Action timing check failed before effect synthesis: {summary}")
            effect_counts = _prepare_clips(book, effects, client, True)
        counts = {name: count + effect_counts[name] for name, count in dialogue_counts.items()}
        if execute:
            if (digest(load_current_script(book, chapter_id)) != plan["script_sha256"]
                    or radio_play_opening(book, chapter_id) != opening):
                raise ValueError("dramatic script or opening changed while preparing audio")
            if _casting(casting_path) != cast:
                raise ValueError("casting changed while preparing audio")
            atomic_json(path, plan)
        return {**plan, "manifest_path": str(path), "counts": counts, "unassigned_roles": missing,
                "action_timing": timing["actions"], "recorded_dialogue": timing["recorded_dialogue"]}
