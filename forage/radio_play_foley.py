"""Build repeatable action performances from isolated Foley recordings."""
from array import array
from contextlib import nullcontext
from copy import deepcopy
import hashlib
import math
import random
import re
import shutil
import subprocess
import sys

from . import radio_play_audio as audio, radio_play_mix as mix, radio_play_takes as takes
from .production_state import _atomic_bytes, atomic_json, book_lock, confined_path, digest, sha256_file

_RATE = 24000
_SOURCES = {
    "wood": "a leather shoe landing on a hollow wooden stair, solid short woody thud",
    "heel": "a light heel tapping on wooden floorboards",
    "stone": "a leather sole stepping on stone pavement, heel then toe",
    "wick": "a tiny sharp snap and brief hiss of a candle wick pinched out",
    "paper": "a small brown paper parcel being picked up, soft crinkling rustle",
    "note": "one crisp paper banknote flicked between fingers while counting money",
    "slide": "a stack of paper money sliding across a wooden desk",
    "clasp": "a small metal handbag clasp snapping shut",
    "chair": "wooden chair frames knocking lightly together",
    "settle": "wooden chair legs set down on a hard floor with a brief scrape",
}


def _parts(cue):
    if cue["kind"] != "action" or "recording_sha256" in cue:
        return ()
    text = cue["prompt"].lower()
    if re.search(r"\b(banknotes?|paper money)\b", text) and "count" in text:
        return (("slide",) if "push" in text or "slid" in text else ()) + ("note",) + (
            ("clasp",) if "clasp" in text else ())
    if "pencil" in text and "writ" in text:
        return ("pencil",)
    if "paper" in text and "parcels" in text:
        return ("paper",)
    if "chairs" in text and "knock" in text and "leg" in text:
        return ("chair", "settle")
    if "candle" in text and "pinch" in text and not re.search(r"\b(one|single) candle\b", text):
        return ("wick",)
    if re.search(r"\b(footsteps?|steps|walking|walk|running|heels)\b", text) and "flutter" not in text:
        if re.search(r"gravel|grit|crunch", text):
            return ("gravel",)
        if re.search(r"wood|boards", text):
            if "heel" in text:
                return ("heel", "wood") if re.search(r"two people|\bman['’]s", text) else ("heel",)
            return ("wood",)
        if re.search(r"stone|pavement", text):
            return ("stone",)
    if re.search(r"\b(car|taxi|automobile)\b", text) and "engine" in text:
        return ("motor",)
    return ()


def _source(part):
    single = part in ("slide", "clasp", "settle")
    count = "One isolated sound" if single else "Three slightly different examples, one per second, separated by silence"
    if part in ("gravel", "pencil"):
        prompt = {"gravel": "Quiet natural footsteps of a woman in leather shoes walking slowly along a fine sandy gravel footpath. Six separate soft close gritty footfalls, silence between each. No wind or birds.",
                  "pencil": "A sharp graphite pencil scribbles short words on a dry sheet of paper in several separate bursts of quick scratchy writing, with clear pauses to lift the pencil. Close desk detail."}[part]
        return audio._effect_item(dict(id=part, duration_seconds=5, loop=False, prompt_influence=.55, prompt=prompt))
    return audio._effect_item(dict(id=part, duration_seconds=1.2 if single else 3,
                                   loop=False, prompt_influence=0.65,
                                   prompt=f"{count}: {_SOURCES[part]}. Dry close Foley, clean quiet studio, no voices or music."))


def _decode(path):
    samples = array("h", subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(_RATE), "-f", "s16le", "-"]))
    if sys.byteorder != "little":
        samples.byteswap()
    return samples


def _isolate(samples, part):
    """Find separated attacks by energy, retaining the lead and the natural decay."""
    hop = _RATE // 100
    levels = [sum(v*v for v in samples[i:i+hop]) for i in range(0, len(samples), hop)]
    peak = max(levels, default=0)
    if not peak or len(samples) < 2:
        raise ValueError(f"Silent Foley source: {part}")
    active = [i for i, level in enumerate(levels) if level > peak * .008]
    if part in ("motor", "clasp", "slide", "settle"):
        return [samples[max(0, active[0]-2)*hop:(active[-1]+8)*hop]]
    if part == "pencil":
        # A continuous scribble can supply several short, independent strokes.
        return [samples[i*hop:(i+17)*hop] for i in active[::22]
                if (i+12)*hop < len(samples)] or [samples[:17*hop]]
    groups = []
    for i in active:
        if not groups or i - groups[-1][-1] > 12:
            groups.append([])
        groups[-1].append(i)
    groups.sort(key=lambda g: max(levels[i] for i in g), reverse=True)
    return [samples[max(0, g[0]-2)*hop:(g[-1]+6)*hop] for g in groups[:5]
            if max(levels[i] for i in g) >= peak * .04]


def _count(text, default):
    words = "zero one two three four five six seven eight nine ten eleven twelve".split()
    text = text.replace(",", "")
    match = re.search(r"\b(\d+|" + "|".join(words) +
                      r")\s+(?:(?:quick|small|soft|mixed|shoe|rapid|light|separate|measured|leather-soled|men's|candle)\s+)*"
                      r"(?:steps|treads|taps|footsteps|flames)\b(?! per)", text)
    if not match:
        return default
    value = match[1]
    return int(value) if value.isdigit() else words.index(value)


def _schedule(cue, parts, seconds):
    """Times are relative to the existing dialogue anchor, bounded by actual playback."""
    text = cue["prompt"].lower()
    perf = cue.get("performance", {})
    mood = perf.get("emotion", "").lower()
    rng = random.Random(digest(cue))
    walking = parts[0] in {"wood", "stone", "heel", "gravel"}
    away = bool(re.search(r"away|reced|retreat|further|farther", text))
    toward = bool(re.search(r"approach|closer|nearer|toward", text))
    rushed = mood in ("anger", "fear", "rage") or re.search(r"brisk|rapid|running|quick", text)
    careful = mood in ("sadness", "reluctance") or re.search(r"slow|hesitant|unhurried", text)
    hits = []

    def add(part, at, distance=0, gain=0, speed=1):
        hits.append(dict(part=part, at=round(at, 4), distance=round(distance, 3),
                         gain_db=round(gain, 2), speed=round(speed, 4)))

    if parts == ("motor",):
        add("motor", 0, 1 if away else -1 if toward else 0)
        return hits
    start, end = .025, seconds - min(seconds * .2, .18)
    if "note" in parts:
        if "slide" in parts:
            add("note", start)
            add("slide", seconds * .12)
            start = seconds * .26
        if "clasp" in parts:
            add("clasp", max(start, end - .22), gain=1)
            end -= min(seconds * .24, .75)
        part, interval = "note", .39
    elif "chair" in parts:
        for part, position in zip(("chair", "chair", "settle", "settle"), (0, .31, .62, .94)):
            add(part, start + position*(end-start), speed=rng.uniform(.91, 1.08))
        return hits
    else:
        part = parts[0]
        interval = {"pencil": .31, "paper": .38, "wick": .54}.get(
            part, .33 if rushed else .62 if careful else .49)
    if "two steps per second" in text:
        interval = .5
    count = round((end-start)/interval) + 1
    if walking or part == "wick":
        count = _count(text, count)
    count = max(2, min(count, int(seconds / .16)))
    paired = walking and (len(parts) > 1 or re.search(r"two (men|people)|side by side", text))
    split_pair = paired and ("mixed" in text or "steps per second" in text)
    for i in range(count):
        u = i / (count - 1)
        if 0 < u < 1:
            u += rng.uniform(-.11, .11)/(count-1)
        distance = u if away else 1-u if toward else 0
        at = start + u*(end-start)
        stress = (1 if mood in ("anger", "rage") else .45) * (-1)**i
        speed = (1.055 if rushed else .95 if careful else 1) * rng.uniform(.956, 1.044)
        add(parts[i % len(parts)] if split_pair else part, at, distance, stress+rng.uniform(-1, 1), speed)
        if paired and not split_pair:
            other = at + .12 + .055*math.sin(i*1.7)
            if other < seconds-.1:
                add(parts[-1], other, distance, -2, speed*.89)
    return sorted(hits, key=lambda h: h["at"])


def _render(bank, hits, seconds):
    """Mix fractional-rate samples with distance-dependent attenuation and low pass."""
    output = array("f", [0]) * round(_RATE * seconds)
    indices = {}
    for hit in hits:
        part = hit["part"]
        index = indices.get(part, 0) % len(bank[part])
        indices[part] = index + 1
        hit["sample"] = index
        src = bank[part][index]
        motor = part == "motor"
        offset = round(hit["at"] * _RATE)
        rate = (len(src)-1)/len(output) if motor else hit["speed"]
        length = min(len(output)-offset, int((len(src)-1)/rate))
        if part == "gravel":
            length = min(length, int(.31*_RATE))
        gain = 10**(hit["gain_db"]/20) / max(1, max(map(abs, src)))
        low = 0
        for i in range(length):
            x = i * rate
            j = int(x)
            value = src[j] + (src[j+1]-src[j])*(x-j)
            d = hit["distance"]
            if motor:
                d = i/length if d > 0 else 1-i/length if d < 0 else 0
            low += (value-low) * (.96 - .74*d)
            ramp = min(1, i/48, (length-i)/min(600, max(1, length//4)))
            output[offset+i] += low * ramp * gain * 10**(-.5*d)
    peak = max(map(abs, output), default=0)
    if not peak:
        raise ValueError("Foley performance has no signal")
    pcm = array("h", (round(x*26000/peak) for x in output))
    if sys.byteorder != "little":
        pcm.byteswap()
    return subprocess.check_output(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(_RATE),
                                    "-ac", "1", "-i", "-", "-ar", "44100", "-b:a", "192k",
                                    "-f", "mp3", "-"], input=pcm.tobytes())


def _candidate(book, cue, event, bank, original):
    parts = _parts(cue)
    seconds = min(30, event["action_timing"]["playback_seconds"])
    if parts == ("motor",):
        bank = {"motor": _isolate(_decode(mix._asset(book, original)[0]), "motor")}
    hits = _schedule(cue, parts, seconds)
    raw = _render(bank, hits, seconds)
    key = hashlib.sha256(raw).hexdigest()
    path = confined_path(book.work_dir, f"radio_play/audio/foley/{key}.mp3")
    _atomic_bytes(path, raw)
    take = deepcopy(cue)
    take.update(recording_sha256=key, duration_seconds=seconds, loop=False)
    if parts not in (("motor",), ("paper",)):
        take["behavior"] = "rhythmic"
    take["mix"].update(fade_in_seconds=.015, fade_out_seconds=.07)
    if parts[0] in ("stone", "heel", "wood", "wick", "note", "slide"):
        take["mix"]["gain_db"] = min(0, cue["mix"]["gain_db"] + 2)
    item = audio._effect_item(take)
    audio._prepare_clips(book, [item], None, False)
    return take, item, hits


def sequence_foley(book, chapter_id, *, execute=False, client=None):
    """Audition supported gestures in context, retaining originals on a tie."""
    with book_lock(book) if execute else nullcontext():
        artifact, preview, plan = takes._inputs(book, chapter_id)
        expected = sha256_file(confined_path(book.work_dir, f"radio_play/chapters/{chapter_id}.json"))
        events = {e["cue_id"]: e for s in preview["scenes"] for e in s["effects"]}
        originals = {e["cue_id"]: e for s in plan["scenes"] for e in s["effects"]}
        cues = {c["id"]: c for s in artifact["script"]["scenes"] for c in s["sound_effects"]
                if _parts(c) and .5 <= events[c["id"]]["action_timing"]["playback_seconds"] <= 30}
        parts = sorted({part for c in cues.values() for part in _parts(c)} - {"motor"})
        sources = {part: _source(part) for part in parts}
        if execute and not shutil.which("ffmpeg"):
            raise ValueError("FFmpeg is required for Foley sequencing")
        counts = audio._prepare_clips(book, sources.values(), client, execute)
        result = dict(status="planned", cues=list(cues), sources=parts, counts=counts)
        if not execute or not cues:
            if execute:
                result["status"] = "unchanged"
            return result
        bank = {p: _isolate(_decode(mix._asset(book, item)[0]), p) for p, item in sources.items()}
        variants, prepared, schedules = {}, {}, {}
        for key, cue in cues.items():
            take, item, schedules[key] = _candidate(book, cue, events[key], bank, originals[key])
            variants[key], prepared[key] = [take], [item]
        scores = takes._render_choices(book, chapter_id, artifact, preview, plan, variants, prepared)
        if takes._inputs(book, chapter_id)[1]["manifest_sha256"] != preview["manifest_sha256"]:
            raise ValueError("Preview changed during Foley audition")
        selected = takes._choose(scores, {})
        for key, (_, option) in scores.items():
            metrics = option["measurements"]
            if (metrics["action_timing"]["short_playback"] or metrics["temporal"].get("masked")
                    or option["competes_with_speech"]):
                selected[key] = 0
        report = confined_path(book.work_dir, f"radio_play/audio/sequences/{chapter_id}/{expected}.json")
        result.update(status="selected", selected=selected, report=str(report))
        atomic_json(report, dict(**result, recordings=sources, schedules=schedules, takes=scores))
        takes._apply(book, chapter_id, artifact, plan, scores, selected, expected)
        manifest = sha256_file(confined_path(book.work_dir, f"radio_play/audio/chapters/{chapter_id}.json"))
    rendered = mix.mix_radio_play(book, chapter_id, preview=True)
    if rendered["manifest_sha256"] != manifest:
        raise ValueError("Manifest changed before rendering Foley")
    result.update(preview=rendered["path"], speech_competition=sum(len(s["speech_competition"]) for s in rendered["scenes"]))
    return result
