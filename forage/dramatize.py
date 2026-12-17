"""Adapt one accepted abridged chapter into a separate, reusable radio-play script.

JSON is authoritative; the readable text export is derived and can be rebuilt
without a model call. Structural validation proves references and completeness
of the schema, not literary fidelity or the correctness of inferred speakers.
"""
from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re

from .align import _split_paragraphs
from .artifacts import Book
from .drafter import _extract_chapter_notes
from .json_parse import parse_llm_json
from .llm import complete, require_complete_response, resolve_model_for_stage
from .production_state import atomic_json, atomic_text, book_lock, confined_path, digest, now, sha256_file
from .prompts import load_prompt
from .sound_behavior import DIRECTIONS, behavior
from .source_fingerprint import source_fingerprint_for_stage

VERSION = 2
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}\Z")
_CHAPTER = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
NARRATOR = {"id": "narrator", "name": "Narrator", "kind": "narrator",
            "description": "Reads narration.", "aliases": []}


def _fields(value, required: set, optional: set, label: str) -> None:
    if not isinstance(value, dict) or not required <= value.keys() or value.keys() - required - optional:
        raise ValueError(f"{label} has missing or unsupported fields")


def _text(value, label: str, *, empty=False, limit=24000) -> str:
    if not isinstance(value, str) or (not empty and not value.strip()) or len(value) > limit:
        raise ValueError(f"{label} must be {'a' if not empty else 'an optionally empty'} string of at most {limit} characters")
    if any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise ValueError(f"{label} contains control characters")
    return value


def _strings(value, label: str, *, limit=1000) -> None:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list")
    for item in value:
        _text(item, label, limit=limit)


def _speakers(values) -> dict:
    if not isinstance(values, list) or not values:
        raise ValueError("speakers must be a nonempty list")
    result = {}
    for speaker in values:
        _fields(speaker, {"id", "name", "kind", "description", "aliases"}, set(), "speaker")
        sid = speaker["id"]
        if not isinstance(sid, str) or not _ID.fullmatch(sid) or sid in result:
            raise ValueError("speaker IDs must be safe, lowercase and unique")
        if speaker["kind"] not in ("narrator", "character", "unknown"):
            raise ValueError(f"invalid speaker kind: {sid}")
        if (sid == "narrator") != (speaker["kind"] == "narrator"):
            raise ValueError("only speaker 'narrator' may have kind narrator")
        _text(speaker["name"], "speaker name", limit=200)
        _text(speaker["description"], "speaker description", empty=True, limit=2000)
        _strings(speaker["aliases"], "speaker aliases", limit=200)
        result[sid] = speaker
    if "narrator" not in result:
        raise ValueError("speakers must include narrator")
    return result


def _references(value, count: int, label: str, *, consecutive=True) -> list[int]:
    if (not isinstance(value, list) or not value
            or any(type(n) is not int or not 1 <= n <= count for n in value)
            or value != sorted(set(value))
            or (consecutive and value != list(range(value[0], value[-1] + 1)))):
        order = "consecutive" if consecutive else "sorted, unique"
        raise ValueError(f"{label} must cite {order} source paragraphs from 1 to {count}")
    return value


def validate_script(script: dict, chapter_id: str, paragraph_count: int, known_cast: list[dict]) -> None:
    """Reject malformed/truncated coverage and unbound speakers; never repair it."""
    _fields(script, {"chapter_id", "speakers", "scenes", "review_notes"}, set(), "script")
    if script["chapter_id"] != chapter_id:
        raise ValueError("script chapter_id does not match the requested chapter")
    speakers = _speakers(script["speakers"])
    known = _speakers(known_cast)
    for sid, speaker in speakers.items():
        if sid in known and any(speaker[k] != known[sid][k] for k in ("name", "kind", "aliases")):
            raise ValueError(f"known cast identity changed: {sid}")
        for other_id, other in known.items():
            names = [other["name"], *other["aliases"]]
            if sid != other_id and speaker["name"].casefold() in {name.casefold() for name in names}:
                raise ValueError(f"known cast identity must use {other_id}")
    if not isinstance(script["scenes"], list) or not script["scenes"]:
        raise ValueError("script must have scenes")
    covered, used, scene_ids, beat_ids, cue_ids = set(), set(), set(), set(), set()
    previous = (1, 1)
    for scene in script["scenes"]:
        _fields(scene, {"id", "title", "setting", "directions", "sound_effects", "beats"}, set(), "scene")
        _unique_id(scene["id"], scene_ids, "scene")
        _text(scene["title"], "scene title", limit=300)
        _text(scene["setting"], "scene setting", empty=True, limit=2000)
        if not isinstance(scene["beats"], list) or not scene["beats"]:
            raise ValueError("every scene must have spoken beats")
        for beat in scene["beats"]:
            _validate_beat(beat, speakers, beat_ids)
            refs = _references(beat["source_paragraphs"], paragraph_count, "beat")
            if refs[0] < previous[0] or refs[-1] < previous[1]:
                raise ValueError("script beats must follow source paragraph order")
            previous = (refs[0], refs[-1])
            covered.update(refs)
            used.add(beat["speaker"])
        _validate_scene_cues(scene, cue_ids, paragraph_count)
    if covered != set(range(1, paragraph_count + 1)):
        raise ValueError("script must cover every source paragraph, including the ending")
    if set(speakers) - used - {"narrator"}:
        raise ValueError("script declares characters without spoken beats")
    if not isinstance(script["review_notes"], list):
        raise ValueError("review_notes must be a list")
    for note in script["review_notes"]:
        _fields(note, {"source_paragraphs", "note"}, set(), "review note")
        _references(note["source_paragraphs"], paragraph_count, "review note", consecutive=False)
        _text(note["note"], "review note", limit=4000)


def _unique_id(sid, seen: set, label: str) -> None:
    if not isinstance(sid, str) or not _ID.fullmatch(sid) or sid in seen:
        raise ValueError(f"{label} IDs must be safe, lowercase and unique")
    seen.add(sid)


def _number(value, label: str, low: float, high: float) -> None:
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{label} must be a finite number from {low} to {high}")


def _validate_action_targets(script: dict, targets: dict) -> None:
    if not isinstance(targets, dict):
        raise ValueError("action targets must map cue IDs to playback seconds")
    actions = {cue["id"] for scene in script["scenes"] for cue in scene["sound_effects"]
               if cue["kind"] == "action"}
    for cue_id, target in targets.items():
        if cue_id not in actions:
            raise ValueError(f"{cue_id} is not an action cue in chapter {script['chapter_id']}")
        _number(target, f"{cue_id} playback target", 0.5, 30)


def _anchor(value, beats: dict) -> tuple[int, int]:
    """Validate a cue against speech; return its ordinal character boundary."""
    _fields(value, {"beat_id", "edge", "quote"}, set(), "cue anchor")
    if not isinstance(value["beat_id"], str) or value["beat_id"] not in beats:
        raise ValueError("cue anchor must reference a beat in its scene")
    if value["edge"] not in ("start", "end"):
        raise ValueError("cue anchor edge must be start or end")
    text = beats[value["beat_id"]]["text"]
    quote = value["quote"]
    offset, length = 0, len(text)
    if quote is not None:
        _text(quote, "anchor quote")
        # Count overlapping occurrences too; ambiguous anchors are unsafe.
        offsets = [i for i in range(len(text)) if text.startswith(quote, i)]
        if len(offsets) != 1:
            raise ValueError("cue anchor quote must occur exactly once in its beat")
        offset, length = offsets[0], len(quote)
    return list(beats).index(value["beat_id"]), offset + (length if value["edge"] == "end" else 0)


def _validate_sound_direction(cue: dict) -> None:
    if "behavior" in cue:
        value = cue["behavior"]
        if (not isinstance(value, str) or value not in DIRECTIONS or cue["kind"] == "spot"
                or (cue["kind"] == "ambience" and value != "environmental")):
            raise ValueError("invalid sound behavior for cue kind")
    # Older scripts use only the common mix fields and remain playable.
    if "environment" in cue:
        if cue["kind"] != "ambience":
            raise ValueError("environment requires looping ambience")
        env = cue["environment"]
        _fields(env, {"place", "perspective", "duck_db", "establish_seconds"}, set(), "environment")
        for key in ("place", "perspective"):
            _text(env[key], key, limit=240)
        _number(env["duck_db"], "speech ducking", 0, 18)
        _number(env["establish_seconds"], "establishing time", 0, 4)
        if env["establish_seconds"] and (cue["start"]["quote"] is not None or cue["start"]["edge"] != "start"):
            raise ValueError("establish ambience only at a whole beat start")
    if "performance" in cue:
        if cue["kind"] == "ambience":
            raise ValueError("ambience cannot have an event performance")
        event = cue["performance"]
        _fields(event, {"role", "emotion", "force", "gesture", "offset_seconds"}, set(), "performance")
        if event["role"] not in ("incidental", "dramatic", "critical", "punctuation"):
            raise ValueError("invalid dramatic role")
        if event["force"] not in ("gentle", "ordinary", "forceful", "violent"):
            raise ValueError("invalid performance force")
        for key in ("emotion", "gesture"):
            _text(event[key], key, limit=240)
        _number(event["offset_seconds"], "event offset", -2, 2)


def sound_prompt(cue: dict) -> str:
    """Only acoustic decisions enter the asset cache key. Timing and faders never do."""
    prompt = cue["prompt"]
    if env := cue.get("environment"):
        prompt += f" Location: {env['place']}. Listening perspective: {env['perspective']}. Seamless, varied background."
    elif event := cue.get("performance"):
        prompt += f" Performance: {event['emotion']}, {event['force']} force. {event['gesture']}"
    if "behavior" in cue:
        prompt += " " + DIRECTIONS[cue["behavior"]]
    return prompt


def _validate_scene_cues(scene: dict, ids: set, paragraph_count: int) -> None:
    beats = {b["id"]: b for b in scene["beats"]}
    covered = {n for b in beats.values() for n in b["source_paragraphs"]}
    impacts = {}
    for field in ("directions", "sound_effects"):
        if not isinstance(scene[field], list):
            raise ValueError(f"{field} must be a list")
        if field == "directions" and not scene[field]:
            raise ValueError("every scene needs a structured direction")
        for cue in scene[field]:
            shared = {"id", "kind", "source_paragraphs", "basis"}
            specific = ({"instruction", "anchor", "duration_seconds"} if field == "directions" else
                        {"prompt", "duration_seconds", "loop", "prompt_influence", "start", "end", "mix"})
            optional = ({"min_playback_seconds", "environment", "performance", "recording_sha256", "reaction", "behavior"}
                        if field == "sound_effects" else {"silence", "offset_seconds"})
            _fields(cue, shared | specific, optional, "scene cue")
            _unique_id(cue["id"], ids, "cue")
            refs = _references(cue["source_paragraphs"], paragraph_count, "cue", consecutive=False)
            if not set(refs) <= covered:
                raise ValueError("cue source paragraphs must belong to its scene")
            if cue["basis"] not in ("explicit", "inferred"):
                raise ValueError("cue basis must be explicit or inferred")
            if field == "directions":
                if cue["kind"] not in ("performance", "blocking", "transition", "pause"):
                    raise ValueError("invalid direction kind")
                _text(cue["instruction"], "direction instruction", limit=2000)
                _anchor(cue["anchor"], beats)
                if "offset_seconds" in cue:
                    if cue["kind"] != "pause":
                        raise ValueError("only a pause can have a splice offset")
                    _number(cue["offset_seconds"], "pause offset", -1, 1)
                if "silence" in cue and (cue["kind"] != "pause" or type(cue["silence"]) is not bool):
                    raise ValueError("silence is a boolean for pause directions")
                if cue["kind"] == "pause":
                    _number(cue["duration_seconds"], "pause duration", 0.1, 30)
                elif cue["duration_seconds"] is not None:
                    raise ValueError("only pause directions have duration_seconds")
            else:
                kind = cue["kind"]
                if kind not in ("spot", "action", "ambience") or type(cue["loop"]) is not bool:
                    raise ValueError("invalid sound effect kind/loop")
                _text(cue["prompt"], "sound prompt", limit=4000)
                _number(cue["duration_seconds"], "sound duration", 0.5,
                        60 if kind == "ambience" and "recording_sha256" in cue else 30)
                _number(cue["prompt_influence"], "prompt influence", 0, 1)
                start = _anchor(cue["start"], beats)
                if kind in ("action", "ambience"):
                    if _anchor(cue["end"], beats) <= start:
                        raise ValueError(f"{kind} needs an end after its start")
                    if kind == "ambience" and not cue["loop"]:
                        raise ValueError("ambience needs a loop")
                elif cue["loop"] or cue["end"] is not None:
                    raise ValueError("spot effects must not loop or have an end anchor")
                _validate_sound_direction(cue)
                if "recording_sha256" in cue:
                    key = cue["recording_sha256"]
                    if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{64}", key):
                        raise ValueError("local recording needs a SHA-256 digest")
                if "reaction" in cue:
                    reaction = cue["reaction"]
                    _fields(reaction, {"after", "delay_seconds"}, set(), "reaction")
                    _number(reaction["delay_seconds"], "reaction delay", 0.05, 1.5)
                    parent = reaction["after"]
                    if (kind != "spot" or not isinstance(parent, str) or parent not in impacts
                            or cue["start"] != impacts[parent]["start"]):
                        raise ValueError("reaction needs the same anchor as an earlier spot in this scene")
                    if ((isinstance(cue["mix"], dict) and cue["mix"].get("offset_seconds"))
                            or cue.get("performance", {}).get("offset_seconds")):
                        raise ValueError("use reaction delay instead of a second offset")
                elif kind == "spot":
                    impacts[cue["id"]] = cue
                if "min_playback_seconds" in cue:
                    if kind != "action":
                        raise ValueError("min_playback_seconds is available for action effects")
                    _number(cue["min_playback_seconds"], "preferred playback duration", 0.5, 30)
                _fields(cue["mix"], {"gain_db", "fade_in_seconds", "fade_out_seconds"}, {"foreground", "offset_seconds", "sync_attack"}, "sound mix")
                if "offset_seconds" in cue["mix"]:
                    if kind == "ambience" or "performance" in cue:
                        raise ValueError("use one event offset only")
                    _number(cue["mix"]["offset_seconds"], "mix offset", -2, 2)
                if "sync_attack" in cue["mix"] and (kind != "spot" or type(cue["mix"]["sync_attack"]) is not bool):
                    raise ValueError("sync_attack is a boolean for discrete spots")
                if "foreground" in cue["mix"] and (kind == "ambience" or type(cue["mix"]["foreground"]) is not bool):
                    raise ValueError("foreground is a boolean available for spot and action effects")
                _number(cue["mix"]["gain_db"], "gain", -60, 0)
                for key in ("fade_in_seconds", "fade_out_seconds"):
                    _number(cue["mix"][key], key, 0, cue["duration_seconds"])
                if sum(cue["mix"][k] for k in ("fade_in_seconds", "fade_out_seconds")) > cue["duration_seconds"]:
                    raise ValueError("sound fades exceed the effect duration")
                if kind == "action" and cue["mix"]["fade_out_seconds"] == 0:
                    raise ValueError("action effects need a fade-out")


def _validate_beat(beat: dict, speakers: dict, ids: set) -> None:
    _fields(beat, {"id", "speaker", "text", "delivery", "source_paragraphs",
                   "attribution", "attribution_note"}, {"dialogue_take"}, "beat")
    if "dialogue_take" in beat and (type(beat["dialogue_take"]) is not int or beat["dialogue_take"] < 1):
        raise ValueError("dialogue_take needs a positive take number")
    _unique_id(beat["id"], ids, "beat")
    if not isinstance(beat["speaker"], str) or beat["speaker"] not in speakers:
        raise ValueError("beat references an undeclared speaker")
    _text(beat["text"], "spoken text")
    _strings(beat["delivery"], "delivery directions")
    _text(beat["attribution_note"], "attribution note", empty=True, limit=2000)
    kind = speakers[beat["speaker"]]["kind"]
    allowed = ("narration",) if kind == "narrator" else ("uncertain",) if kind == "unknown" else ("explicit", "inferred", "uncertain")
    if beat["attribution"] not in allowed:
        raise ValueError("attribution does not match the speaker kind")
    if beat["attribution"] == "uncertain" and not beat["attribution_note"].strip():
        raise ValueError("uncertain attribution requires an explanation")


@dataclass
class DramaticSource:
    chapter_id: str
    title: str
    source: dict
    paragraphs: list[str]
    known_cast: list[dict]


@dataclass
class DramaticRequest(DramaticSource):
    call: dict
    fingerprint: str


def _read_dramatic_source(book: Book, chapter_id: str) -> DramaticSource:
    if not isinstance(chapter_id, str) or not _CHAPTER.fullmatch(chapter_id):
        raise ValueError("invalid chapter ID")
    plan = json.loads(confined_path(book.work_dir, "plan.json").read_text(encoding="utf-8"))
    segments = plan.get("segments") if isinstance(plan, dict) else None
    if not isinstance(segments, list) or any(not isinstance(s, dict) for s in segments):
        raise ValueError("invalid chapter plan")
    matches = [s for s in segments if s.get("id") == chapter_id]
    if len(matches) != 1:
        raise ValueError(f"chapter {chapter_id} is missing or duplicated in the plan")
    segment = matches[0]
    if segment.get("skipped") or segment.get("target_word_count") == 0:
        raise ValueError("cannot dramatize a cut chapter")
    source_rel = f"segments/{chapter_id}.md"
    source_path = confined_path(book.work_dir, source_rel)
    raw = source_path.read_bytes()
    text, _ = _extract_chapter_notes(raw.decode("utf-8"))
    if "<!--" in text:
        raise ValueError("remove unresolved internal comments from the abridged chapter first")
    paragraphs = _split_paragraphs(text)
    if not paragraphs:
        raise ValueError("abridged chapter is empty")
    checks = confined_path(book.work_dir, f"segments/{chapter_id}.checks.json")
    if checks.exists():
        status = json.loads(checks.read_text(encoding="utf-8"))
        if not isinstance(status, dict) or status.get("status") != "drafted":
            raise ValueError("abridged chapter lacks successful draft checks")
    elif segment.get("group_id"):
        raise ValueError("merged chapter requires successful draft checks")
    settings = book.metadata.get("radio_play", {})
    if not isinstance(settings, dict):
        raise ValueError("metadata.radio_play must be an object")
    cast = settings.get("cast", [])
    if not isinstance(cast, list):
        raise ValueError("metadata.radio_play.cast must be a list")
    if not any(isinstance(s, dict) and s.get("id") == "narrator" for s in cast):
        cast = [NARRATOR, *cast]
    _speakers(cast)
    title = str(segment.get("title") or f"Chapter {chapter_id}")
    source = {"path": source_rel, "sha256": hashlib.sha256(raw).hexdigest(), "paragraph_count": len(paragraphs)}
    return DramaticSource(chapter_id, title, source, paragraphs, cast)


def build_dramatic_request(book: Book, chapter_id: str, *, model=None, max_tokens=None) -> DramaticRequest:
    """Build the chapter-to-script model request without writing or calling it."""
    chapter = _read_dramatic_source(book, chapter_id)
    settings = book.metadata.get("radio_play", {})
    prompt = load_prompt("dramatize_chapter")
    selected_model, _ = resolve_model_for_stage(model or settings.get("model") or prompt.config["model"], "dramatize")
    if not isinstance(selected_model, str) or not re.fullmatch(r"(?:anthropic|openai):[^\s:]+", selected_model):
        raise ValueError("dramatize model must be provider:model")
    tokens = max_tokens if max_tokens is not None else prompt.config["max_tokens"]
    if type(tokens) is not int or not 512 <= tokens <= 128000:
        raise ValueError("max_tokens must be an integer from 512 to 128000")
    payload = {"book_id": book.book_id, "book_title": book.metadata.get("title", book.book_id),
               "chapter_id": chapter_id, "chapter_title": chapter.title, "known_cast": chapter.known_cast,
               "paragraphs": [{"number": i, "text": p} for i, p in enumerate(chapter.paragraphs, 1)]}
    call = {"model": selected_model, "max_tokens": tokens, "system": prompt.system,
            "prompt": prompt.render(chapter_id=chapter_id, chapter_payload=json.dumps(payload, ensure_ascii=False),
                                    sound_cue_instructions=load_prompt("dramatize_sound_cues").render()),
            "stage": f"dramatize:{chapter_id}"}
    fingerprint = digest({"version": VERSION, "source": chapter.source, "request": call,
                          "implementation": source_fingerprint_for_stage("dramatize")["hash"]})
    return DramaticRequest(chapter_id, chapter.title, chapter.source, chapter.paragraphs,
                           chapter.known_cast, call, fingerprint)


def _previous(path: Path, book: Book, chapter: DramaticSource, force: bool, *,
              request_fingerprint: str | None = None) -> tuple[dict | None, bool]:
    if not path.exists() or force:
        return None, False
    try:
        artifact = json.loads(path.read_text(encoding="utf-8"))
        _fields(artifact, {"version", "kind", "book_id", "chapter_id", "title", "source",
                           "request_sha256", "model", "generated_at", "generated_script_sha256", "script"},
                {"revision"}, "script artifact")
        _text(artifact["title"], "chapter title", limit=1000)
        if (artifact["version"] != VERSION or artifact["kind"] != "dramatic_script"
                or artifact["book_id"] != book.book_id or artifact["chapter_id"] != chapter.chapter_id
                or not re.fullmatch(r"[a-f0-9]{64}", artifact["generated_script_sha256"])):
            raise ValueError("unsupported script provenance")
        revision = artifact.get("revision")
        if revision is not None:
            _fields(revision, {"kind", "revised_at", "reason", "previous_artifact_sha256", "accepted_request_sha256"},
                    {"sound_generation"}, "script revision")
            if revision["kind"] != "editorial" or any(not isinstance(revision[k], str) or not re.fullmatch(r"[a-f0-9]{64}", revision[k])
                    for k in ("previous_artifact_sha256", "accepted_request_sha256")):
                raise ValueError("invalid editorial revision provenance")
            _text(revision["reason"], "revision reason", limit=2000)
            _text(revision["revised_at"], "revision date", limit=100)
            if "sound_generation" in revision:
                sound = revision["sound_generation"]
                keys = {"inputs_sha256", "effects_sha256", "request_sha256"}
                _fields(sound, keys | {"model"}, {"action_targets"}, "sound revision provenance")
                if any(not isinstance(sound[k], str) or not re.fullmatch(r"[a-f0-9]{64}", sound[k]) for k in keys):
                    raise ValueError("invalid sound revision provenance")
                _text(sound["model"], "sound revision model", limit=300)
        edited = revision is not None or digest(artifact["script"]) != artifact["generated_script_sha256"]
        accepted_request = revision["accepted_request_sha256"] if revision else artifact["request_sha256"]
        if request_fingerprint is not None and accepted_request != request_fingerprint:
            if edited:
                raise ValueError("inputs changed and the script has manual edits")
            return None, False
        if artifact["source"] != chapter.source:
            raise ValueError("script source provenance does not match its request")
        validate_script(artifact["script"], chapter.chapter_id, len(chapter.paragraphs), chapter.known_cast)
        if revision and "action_targets" in revision.get("sound_generation", {}):
            _validate_action_targets(artifact["script"], revision["sound_generation"]["action_targets"])
        return artifact, edited
    except (ValueError, KeyError, TypeError) as error:
        action = "use --force to replace it" if request_fingerprint is not None else "refresh it with dramatize-revise"
        raise ValueError(f"existing script needs attention: {error}; {action}") from error


def load_current_script(book: Book, chapter_id: str) -> dict:
    """Read a validated script bound to the selected chapter's source bytes."""
    chapter = _read_dramatic_source(book, chapter_id)
    path = confined_path(book.work_dir, f"radio_play/chapters/{chapter_id}.json")
    artifact, _ = _previous(path, book, chapter, False)
    if artifact is None:
        raise ValueError(f"chapter {chapter_id} has no dramatic script")
    return artifact


def _commit_revision(book: Book, path: Path, text_path: Path, raw: bytes, updated: dict, *, archive: bool) -> None:
    chapter_id = updated["chapter_id"]
    if archive:
        previous = hashlib.sha256(raw).hexdigest()
        history = confined_path(book.work_dir, f"radio_play/history/{chapter_id}/{previous}.json")
        atomic_text(history, raw.decode("utf-8"))
    if updated != json.loads(raw):
        atomic_json(path, updated)
    atomic_text(text_path, render_script(updated))


def revise_script(book: Book, chapter_id: str, script: dict, *, reason: str,
                  expected_sha256: str, source_sha256: str | None = None,
                  execute: bool = True, model=None, max_tokens=None) -> dict:
    """Save an explicitly authored revision without a model call.

    Preserve generation provenance and archive the complete previous artifact.
    The expected byte hash protects concurrent edits. A source refresh needs the
    exact new source hash as well as the revised script with its new references.
    """
    _text(reason, "revision reason", limit=2000)
    with book_lock(book) if execute else nullcontext():
        request = build_dramatic_request(book, chapter_id, model=model, max_tokens=max_tokens)
        if source_sha256 is not None and source_sha256 != request.source["sha256"]:
            raise ValueError("current chapter does not match the revision's source hash")
        path = confined_path(book.work_dir, f"radio_play/chapters/{chapter_id}.json")
        text_path = confined_path(book.work_dir, f"radio_play/chapters/{chapter_id}.txt")
        raw = path.read_bytes()
        artifact = json.loads(raw)
        if (not isinstance(artifact, dict) or artifact.get("version") not in (1, VERSION)
                or artifact.get("kind") != "dramatic_script"
                or artifact.get("book_id") != book.book_id or artifact.get("chapter_id") != chapter_id):
            raise ValueError("editorial revision requires supported script provenance")
        validate_script(script, chapter_id, len(request.paragraphs), request.known_cast)
        first_application = hashlib.sha256(raw).hexdigest() == expected_sha256
        if first_application:
            if source_sha256 is None and artifact.get("source") != request.source:
                raise ValueError("editorial revision requires unchanged source or an explicit new source hash")
            revision = {"kind": "editorial", "revised_at": now(), "reason": reason,
                        "previous_artifact_sha256": expected_sha256}
        else:
            revision = artifact.get("revision") or {}
            if (not isinstance(revision, dict) or revision.get("previous_artifact_sha256") != expected_sha256
                    or revision.get("reason") != reason or artifact.get("script") != script
                    or artifact.get("source") != request.source):
                raise ValueError("script changed during editorial revision")
        updated = {**artifact, "version": VERSION, "title": request.title,
                   "source": request.source, "script": script,
                   "revision": {**revision, "accepted_request_sha256": request.fingerprint}}
        if execute:
            current = build_dramatic_request(book, chapter_id, model=model, max_tokens=max_tokens)
            if current.fingerprint != request.fingerprint or path.read_bytes() != raw:
                raise ValueError("chapter or script changed during editorial revision")
            _commit_revision(book, path, text_path, raw, updated, archive=first_application)
        return updated


def apply_script_revision(book: Book, chapter_id: str, revision: dict, *, execute: bool = False) -> dict:
    _fields(revision, {"reason", "expected_sha256", "source_sha256", "script"}, set(), "editorial revision")
    for key in ("expected_sha256", "source_sha256"):
        if not isinstance(revision[key], str) or not re.fullmatch(r"[a-f0-9]{64}", revision[key]):
            raise ValueError(f"{key} must be a SHA-256 digest")
    return revise_script(book, chapter_id, execute=execute, **revision)


def _sound_level_scenes(script: dict) -> tuple[list[dict], list[dict]]:
    scenes, fixed = [], []
    for scene in script["scenes"]:
        cues = scene["sound_effects"]
        context = {key: scene[key] for key in ("id", "title", "setting")}
        scenes.append({**context, "sound_effects": cues})
        fixed_cues = [
            {**cue, "mix": {key: value for key, value in cue["mix"].items()
                           if key not in ("gain_db", "foreground")}}
            for cue in cues
        ]
        fixed.append({**context, "sound_effects": fixed_cues})
    return scenes, fixed


def _preview_feedback(book: Book, chapter_id: str, artifact: dict) -> list[dict]:
    """Only use measurements from a matching local render, never an earlier cast or script."""
    root = "radio_play/audio"
    report = confined_path(book.work_dir, f"{root}/previews/{chapter_id}.json")
    audio = confined_path(book.work_dir, f"{root}/previews/{chapter_id}.mp3")
    manifest = confined_path(book.work_dir, f"{root}/chapters/{chapter_id}.json")
    if not all(p.is_file() for p in (report, audio, manifest)):
        raise ValueError("run radio-play-mix --preview before using --from-preview")
    timeline = json.loads(report.read_text(encoding="utf-8"))
    if (timeline.get("script_sha256") != digest(artifact)
            or timeline.get("manifest_sha256") != sha256_file(manifest)
            or timeline.get("audio_sha256") != sha256_file(audio)):
        raise ValueError("stale preview: render the current chapter with radio-play-mix --preview")
    result = []
    for scene in timeline["scenes"]:
        cues = []
        for item in scene["effects"]:
            measurements = item.get("audibility", item.get("environment", {}))
            timing = {k: item[k] for k in ("start_seconds", "end_seconds", "anchor_speaker",
                      "onset_relative_to_anchor_seconds", "trimmed_lead_seconds",
                      "sync_reason", "sync_shift_seconds", "reaction", "temporal") if k in item}
            cues.append({"cue_id": item["cue_id"], **timing, **{k: measurements[k] for k in (
                "issues", "active_seconds", "above_target_seconds", "clearance_db", "gain_added_db",
                "median_db_relative_to_speech", "median_db_below_speech", "loop_cycles", "onset_seconds")
                if k in measurements}})
        result.append({"scene_id": scene["scene_id"], "cues": cues, "speech_competition": scene["speech_competition"]})
    return result


def _sound_request(chapter: DramaticSource, script: dict, timing: dict, action_targets: dict[str, float], *,
                   levels_only=False, layer="all", feedback=None, model=None, max_tokens=None) -> tuple[dict, str]:
    prompt = load_prompt("dramatize_sound")
    sound_rules = load_prompt("dramatize_sound_cues").render(levels_only=levels_only)
    stage = f"dramatize_sound:{chapter.chapter_id}"
    selected_model, _ = resolve_model_for_stage(model or prompt.config["model"], stage)
    if not isinstance(selected_model, str) or not re.fullmatch(r"(?:anthropic|openai):[^\s:]+", selected_model):
        raise ValueError("sound design model must be provider:model")
    tokens = max_tokens if max_tokens is not None else prompt.config["max_tokens"]
    if type(tokens) is not int or not 512 <= tokens <= 128000:
        raise ValueError("max_tokens must be an integer from 512 to 128000")
    scenes = _sound_revision_scenes(script, action_targets)
    scene_ids = {scene["id"] for scene in scenes}
    paragraphs = {number for scene in scenes for beat in scene["beats"] for number in beat["source_paragraphs"]}
    payload = {"chapter_id": chapter.chapter_id, "chapter_title": chapter.title,
               "paragraphs": [{"number": n, "text": p} for n, p in enumerate(chapter.paragraphs, 1)
                              if not action_targets or n in paragraphs]}
    if feedback is not None:
        payload["mix_review"] = [s for s in feedback if s["scene_id"] in scene_ids]
    if levels_only:
        payload["scenes"], fixed_scenes = _sound_level_scenes(script)
    else:
        payload["layer"] = layer
        payload["action_targets"] = action_targets
        payload["recorded_dialogue"] = [scene for scene in timing["recorded_dialogue"] if scene["scene_id"] in scene_ids]
        payload["scenes"] = [{**scene, "beats": [
            {key: beat[key] for key in ("id", "speaker", "text", "delivery", "source_paragraphs")} for beat in scene["beats"]
        ]} for scene in scenes]
        fixed_scenes = [{k: v for k, v in scene.items() if k != "sound_effects"} for scene in payload["scenes"]]
    call = {"model": selected_model, "max_tokens": tokens, "system": prompt.system,
            "stage": stage, "cache": False, "thinking": "low"}
    # Ignore the revised fields when deciding whether an accepted revision can be reused.
    fixed = {**payload, "scenes": fixed_scenes, "levels_only": levels_only}
    inputs_sha = digest({"call": call, "template": prompt.body_template, "rules": sound_rules,
                         "source": chapter.source, "fixed": fixed, "cast": script["speakers"],
                         "implementation": source_fingerprint_for_stage("dramatize")["hash"]})
    if not levels_only:
        payload["recorded_action_checks"] = [
            {key: value for key, value in check.items() if key != "blocks_generation"}
            for check in timing["action_timing"] if check["scene_id"] in scene_ids and check["status"] != "pending"
        ]
    text = prompt.render(chapter_id=chapter.chapter_id, sound_cue_instructions=sound_rules,
                         chapter_payload=json.dumps(payload, ensure_ascii=False), levels_only=levels_only, layer=layer)
    return {**call, "prompt": text}, inputs_sha


def _sound_revision_scenes(script: dict, action_targets: dict[str, float]) -> list[dict]:
    scenes = script["scenes"]
    if not action_targets:
        return scenes
    return [scene for scene in scenes if any(cue["id"] in action_targets for cue in scene["sound_effects"])]


def _apply_effect_levels(cue: dict, levels: dict) -> dict:
    fields = {"id", "gain_db"}
    if cue["kind"] != "ambience":
        fields.add("foreground")
    _fields(levels, fields, set(), "sound level revision")
    return {**cue, "mix": {**cue["mix"], **{key: levels[key] for key in fields - {"id"}}}}


def _merge_sound_effects(chapter: DramaticSource, script: dict, response: dict,
                         action_targets: dict[str, float], *, levels_only=False, layer="all") -> dict:
    _fields(response, {"chapter_id", "scenes"}, set(), "sound design response")
    scenes = _sound_revision_scenes(script, action_targets)
    if (response["chapter_id"] != chapter.chapter_id or not isinstance(response["scenes"], list)
            or len(response["scenes"]) != len(scenes)):
        raise ValueError("sound design response must cover every scene supplied for revision")
    revisions = {}
    for scene, proposed in zip(scenes, response["scenes"], strict=True):
        _fields(proposed, {"id", "sound_effects"}, set(), "sound design scene")
        if proposed["id"] != scene["id"]:
            raise ValueError("sound design response must preserve scene order and IDs")
        effects = proposed["sound_effects"]
        if layer != "all":
            kinds = ("ambience",) if layer == "environment" else ("spot", "action")
            if not isinstance(effects, list) or any(not isinstance(c, dict) or c.get("kind") not in kinds for c in effects):
                raise ValueError(f"expected only {layer} cues")
            retained = [c for c in scene["sound_effects"] if c["kind"] not in kinds]
            effects = retained + effects
        if action_targets or levels_only:
            existing = scene["sound_effects"]
            expected = [cue["id"] for cue in existing if levels_only or cue["id"] in action_targets]
            if (not isinstance(effects, list) or any(not isinstance(cue, dict) for cue in effects)
                    or [cue.get("id") for cue in effects] != expected):
                raise ValueError("sound design response must preserve the selected cue IDs and order")
            if levels_only:
                effects = [_apply_effect_levels(cue, levels) for cue, levels in zip(existing, effects, strict=True)]
            else:
                updated = dict(zip(expected, effects, strict=True))
                effects = [updated.get(cue["id"], cue) for cue in existing]
        revisions[scene["id"]] = {**scene, "sound_effects": effects}
    revised = [revisions.get(scene["id"], scene) for scene in script["scenes"]]
    merged = {**script, "scenes": revised}
    validate_script(merged, chapter.chapter_id, len(chapter.paragraphs), chapter.known_cast)
    if levels_only:
        return merged
    for original, scene in zip(script["scenes"], revised, strict=True):
        recordings = {c["id"]: c.get("recording_sha256") for c in original["sound_effects"]}
        for cue in scene["sound_effects"]:
            if "recording_sha256" in cue and recordings.get(cue["id"]) != cue["recording_sha256"]:
                raise ValueError("sound revision cannot assign a local recording")
            if layer == "environment" and cue["kind"] != "ambience":
                continue
            if cue["id"] in action_targets:
                required = action_targets[cue["id"]]
                if cue["kind"] != "action" or cue.get("min_playback_seconds", 0) < required:
                    raise ValueError(f"{cue['id']} needs an action playback target of at least {required:g}s")
            elif action_targets:
                continue
            if cue["kind"] == "action" and "min_playback_seconds" not in cue:
                raise ValueError(f"{cue['id']} needs an explicit action playback target")
    return merged


def refresh_sound_effects(book: Book, chapter_id: str, *, execute=False, model=None,
                          max_tokens=None, casting: Path | None = None, max_chars=None,
                          force=False, action_targets: dict[str, float] | None = None, levels_only=False,
                          layer="all", from_preview=False, generate=None) -> dict:
    """Refresh a chapter's sound cues with the model while preserving every spoken beat."""
    from .radio_play_audio import MAX_CHARS, prepare_radio_play

    action_targets = dict(action_targets or {})
    if layer not in ("all", "environment", "events"):
        raise ValueError("layer must be all, environment or events")
    if layer != "all" and (levels_only or action_targets):
        raise ValueError("choose a layer separately from --levels-only or --action-target")
    if levels_only and action_targets:
        raise ValueError("use either --levels-only or --action-target")
    audio_options = {"casting": casting, "max_chars": MAX_CHARS if max_chars is None else max_chars,
                     "include_dialogue_timing": True}
    with book_lock(book) if execute else nullcontext():
        chapter = _read_dramatic_source(book, chapter_id)
        path = confined_path(book.work_dir, f"radio_play/chapters/{chapter_id}.json")
        text_path = confined_path(book.work_dir, f"radio_play/chapters/{chapter_id}.txt")
        artifact, _ = _previous(path, book, chapter, False)
        if artifact is None:
            raise ValueError(f"chapter {chapter_id} has no dramatic script")
        raw = path.read_bytes()
        if json.loads(raw) != artifact:
            raise ValueError("dramatic script changed during sound-design preparation")
        script = artifact["script"]
        if action_targets:
            _validate_action_targets(script, action_targets)
        timing = ({"recorded_dialogue": [], "action_timing": []} if levels_only
                  else prepare_radio_play(book, chapter_id, **audio_options))
        if action_targets:
            measured = {scene["scene_id"] for scene in timing["recorded_dialogue"]}
            if any(scene["id"] not in measured for scene in _sound_revision_scenes(script, action_targets)):
                raise ValueError("recorded dialogue and FFmpeg are required to verify requested action playback")
        feedback = _preview_feedback(book, chapter_id, artifact) if from_preview else None
        request_options = {"layer": layer, "levels_only": levels_only, "model": model,
                           "max_tokens": max_tokens, "feedback": feedback}
        call, inputs_sha = _sound_request(chapter, script, timing, action_targets, **request_options)
        existing = [scene["sound_effects"] for scene in script["scenes"]]
        previous = (artifact.get("revision") or {}).get("sound_generation", {})
        failing_targets = any(check["cue_id"] in action_targets and check.get("short_playback") is not False
                              for check in timing["action_timing"])
        reused = (not force and previous.get("inputs_sha256") == inputs_sha
                  and previous.get("effects_sha256") == digest(existing) and not failing_targets)
        status = "no_effects" if levels_only and not any(existing) else "reused" if reused else "planned"
        result = {"status": status, "model": call["model"],
                  "max_tokens": call["max_tokens"], "input_bytes": len((call["system"] + call["prompt"]).encode()),
                  "scene_count": len(script["scenes"]), "effect_count": sum(map(len, existing)),
                  "timed_scenes": len(timing["recorded_dialogue"]),
                  "action_targets": action_targets,
                  "script_path": str(path)}
        if not execute or status == "no_effects":
            return result
        if reused:
            _commit_revision(book, path, text_path, raw, artifact, archive=False)
            return result
        response = (generate or complete)(**call, work_dir=book.work_dir)
        require_complete_response(response, "sound design")
        revised = _merge_sound_effects(chapter, script, parse_llm_json(response.text), action_targets,
                                       levels_only=levels_only, layer=layer)
        latest = build_dramatic_request(book, chapter_id)
        latest_timing = timing if levels_only else prepare_radio_play(book, chapter_id, **audio_options)
        if from_preview:
            request_options["feedback"] = _preview_feedback(book, chapter_id, artifact)
        _, latest_inputs = _sound_request(latest, script, latest_timing, action_targets, **request_options)
        if latest_inputs != inputs_sha or path.read_bytes() != raw or latest.known_cast != chapter.known_cast:
            raise ValueError("chapter, prompt, or script changed during sound generation")
        if action_targets:
            proposed = prepare_radio_play(book, chapter_id, proposed_script=revised, **audio_options)
            checks = {check["cue_id"]: check for check in proposed["action_timing"]}
            for cue_id in action_targets:
                check = checks[cue_id]
                if check.get("short_playback") is not False:
                    raise ValueError(f"{cue_id} cannot meet the requested playback: {check['reason']}")
        effects = [scene["sound_effects"] for scene in revised["scenes"]]
        reason = ("Revise only sound-effect levels." if levels_only
                  else f"Revise only the {layer} layer." if layer != "all"
                  else "Regenerate sound effects through the sound-design stage.")
        updated = {**artifact, "script": revised, "revision": {
            "kind": "editorial", "revised_at": now(), "reason": reason,
            "previous_artifact_sha256": hashlib.sha256(raw).hexdigest(), "accepted_request_sha256": latest.fingerprint,
            "sound_generation": {"inputs_sha256": inputs_sha, "effects_sha256": digest(effects),
                                 "request_sha256": digest(call), "model": response.model, "action_targets": action_targets}}}
        _commit_revision(book, path, text_path, raw, updated, archive=True)
        return {**result, "status": "generated", "effect_count": sum(map(len, effects))}


def dramatize_chapter(book: Book, chapter_id: str, *, execute=False, model=None,
                      max_tokens=None, force=False, generate=None) -> dict:
    """Plan or execute this one chapter; callers explicitly opt into paid work."""
    with book_lock(book) if execute else nullcontext():
        request = build_dramatic_request(book, chapter_id, model=model, max_tokens=max_tokens)
        output = confined_path(book.work_dir, f"radio_play/chapters/{chapter_id}.json")
        text_path = confined_path(book.work_dir, f"radio_play/chapters/{chapter_id}.txt")
        artifact, edited = _previous(output, book, request, force, request_fingerprint=request.fingerprint)
        result = {"chapter_id": chapter_id, "status": "reused_edited" if edited else "reused" if artifact else "planned",
                  "model": request.call["model"], "max_tokens": request.call["max_tokens"],
                  "source": request.source, "input_words": sum(len(p.split()) for p in request.paragraphs),
                  "script_path": str(output), "text_path": str(text_path), "execute": execute,
                  "request_sha256": request.fingerprint}
        if execute and artifact is None:
            previous_bytes = output.read_bytes() if output.exists() else None
            response = (generate or complete)(**request.call, work_dir=book.work_dir)
            require_complete_response(response, "dramatic script")
            script = parse_llm_json(response.text)
            validate_script(script, chapter_id, len(request.paragraphs), request.known_cast)
            # Editors need not hold the pipeline lock; don't certify changed
            # inputs or overwrite a script edited while the provider was running.
            current = build_dramatic_request(book, chapter_id, model=model, max_tokens=max_tokens)
            if current.fingerprint != request.fingerprint or (output.read_bytes() if output.exists() else None) != previous_bytes:
                raise ValueError("chapter, settings or script changed during generation; output was not replaced")
            artifact = {"version": VERSION, "kind": "dramatic_script", "book_id": book.book_id,
                        "chapter_id": chapter_id, "title": request.title, "source": request.source,
                        "request_sha256": request.fingerprint, "model": response.model,
                        "generated_at": now(), "generated_script_sha256": digest(script), "script": script}
            # Checkpoint the costly result first. A failed derived text export
            # can be retried from this JSON without another model call.
            atomic_json(output, artifact)
            result["status"] = "generated"
        if artifact:
            script = artifact["script"]
            result["uncertain_beats"] = sum(b["attribution"] == "uncertain" for s in script["scenes"] for b in s["beats"])
            result["review_notes"] = len(script["review_notes"])
            if execute:
                atomic_text(text_path, render_script(artifact))
        return result


def render_script(artifact: dict) -> str:
    """Readable export; labels explicitly distinguish speech from directions."""
    script = artifact["script"]
    names = {s["id"]: s["name"] for s in script["speakers"]}
    lines = [f"{artifact['title']} — RADIO PLAY", "", "CAST"]
    for speaker in script["speakers"]:
        lines.append(f"{speaker['name']} ({speaker['id']}): {speaker['description']}")
    lines += ["", "Directions, sound effects and review notes are unspoken.",
              "Cue anchors refer to spoken beats; seconds are production settings, not measured timestamps."]
    for scene in script["scenes"]:
        lines += ["", f"SCENE {scene['id']}: {scene['title']}"]
        if scene["setting"]:
            lines.append(f"[Setting: {scene['setting']}]")
        for cue in scene["directions"]:
            duration = f"; {cue['duration_seconds']}s" if cue["duration_seconds"] is not None else ""
            if cue.get("silence"):
                duration += "; silence ambience"
            lines.append(f"[Direction {cue['id']} ({cue['kind']}; {_render_anchor(cue['anchor'])}{duration}; "
                         f"{cue['basis']}; source {cue['source_paragraphs']}): {cue['instruction']}]")
        for cue in scene["sound_effects"]:
            end = f" to {_render_anchor(cue['end'])}" if cue["end"] else ""
            mix = cue["mix"]
            kind = f"foreground {cue['kind']}" if mix.get("foreground") else cue["kind"]
            minimum = f"; preferred playback {cue['min_playback_seconds']}s" if "min_playback_seconds" in cue else ""
            lines.append(f"[SFX {cue['id']} ({kind}; {_render_anchor(cue['start'])}{end}; "
                         f"{cue['duration_seconds']}s asset{minimum}; loop={cue['loop']}; gain={mix['gain_db']}dB; "
                         f"fades={mix['fade_in_seconds']}/{mix['fade_out_seconds']}s; "
                         f"prompt influence={cue['prompt_influence']}; {cue['basis']}; "
                         f"source {cue['source_paragraphs']}): {sound_prompt(cue)}]")
            if cue["kind"] != "spot":
                lines.append(f"[Behavior: {behavior(cue)}]")
            if reaction := cue.get("reaction"):
                lines.append(f"[React {reaction['delay_seconds']}s after {reaction['after']}]")
            if "offset_seconds" in mix:
                lines.append(f"[Mix offset {mix['offset_seconds']:+g}s]")
            if env := cue.get("environment"):
                lines.append(f"[Establish {env['establish_seconds']}s; duck {env['duck_db']}dB under speech]")
            if event := cue.get("performance"):
                lines.append(f"[{event['role']}; offset {event['offset_seconds']:+g}s]")
        for beat in scene["beats"]:
            refs = ", ".join(map(str, beat["source_paragraphs"]))
            lines += ["", f"{names[beat['speaker']]} — {beat['id']} [source paragraphs {refs}]"]
            lines.extend(f"[Delivery: {d}]" for d in beat["delivery"])
            if beat["attribution"] in ("inferred", "uncertain"):
                note = f": {beat['attribution_note']}" if beat['attribution_note'] else ""
                lines.append(f"[Attribution {beat['attribution']}{note}]")
            lines.append(beat["text"])
    if script["review_notes"]:
        lines += ["", "REVIEW NOTES (unspoken)"]
        for note in script["review_notes"]:
            refs = ", ".join(map(str, note["source_paragraphs"]))
            lines.append(f"[Source paragraphs {refs}: {note['note']}]")
    return "\n".join(lines) + "\n"


def _render_anchor(anchor: dict) -> str:
    quote = f" of {anchor['quote']!r}" if anchor["quote"] is not None else ""
    return f"{anchor['beat_id']} {anchor['edge']}{quote}"
