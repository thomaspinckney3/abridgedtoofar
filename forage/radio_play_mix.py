"""Render a prepared radio-play chapter on a sample-based dialogue and effects timeline."""
from __future__ import annotations

from array import array
from collections.abc import Sequence
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess
import tempfile
import wave

from .artifacts import Book
from .dramatize import _read_dramatic_source, load_current_script
from .production_state import atomic_json, book_lock, confined_path, digest, sha256_file
from .radio_play_audio import MANIFEST_VERSION, radio_play_opening
from .sound_behavior import evaluate
from .text_structure import paragraph_styles

_RATE = 44100
_CHANNELS = 2
_FRAME_BYTES = _CHANNELS * 2
_SCENE_GAP = 0.65
_SECTION_GAP = 1.5
_QUESTION_GAP = 0.4
_QUICK_REPLY_GAP = 0.15
_DRAMATIC_REPLY_GAP = 0.9
_NARRATION_RESUMES_GAP = 0.5
_QUESTION_END = re.compile(r"\?[?!]*$")
_CUT_OFF_END = re.compile(r"(?:—|--)[?!]*$")
_CUT_OFF = re.compile(r"\b(?:interrupted|cut off|cut short)\b", re.I)
_CUTS_IN = re.compile(r"\b(?:interrupts?|interrupting|cuts? in|cutting in|overlapping)\b", re.I)
_QUICK_REPLY = re.compile(r"\b(?:quick reply|immediate reply|without hesitation|without a pause)\b", re.I)
_DRAMATIC_REPLY = re.compile(r"\b(?:dramatic pause|after a (?:long )?(?:pause|silence)|after a long beat)\b", re.I)
_TAIL_PADDING = 0.12
_AMBIENCE_RMS_DBFS = -21.0
_AMBIENCE_PEAK_DBFS = -3.0
_SPOT_PEAK_DBFS = -6.0
_MAX_EFFECT_BOOST_DB = 30.0
_MAX_FOREGROUND_LIFT_DB = 6.0
_FOREGROUND_MARGIN_DB = 8.0
_GENTLE_EFFECT_GAIN_DB = -12.0
_FOREGROUND_FLOOR_DBFS = -42.0
_MAX_LEAD_IN_SECONDS = 1.8
_DEFAULT_ACTION_MIN_SECONDS = 3.0
_MAX_ACTION_HOLD_SECONDS = 2.0
_ANALYSIS_FRAMES = _RATE // 20
_TRANSIENT_RANGE_DB = 22.0
_TRANSIENT_CREST_DB = 8.0
_VERSION = 11


@dataclass(frozen=True)
class PCM:
    path: Path
    frames: int


@dataclass(frozen=True)
class Turn:
    scene_offset: int
    clip: PCM
    text: dict
    request_offset: int
    segments: list[dict]
    timing: dict
    submitted: str


@dataclass(frozen=True)
class EffectTrack:
    cue: dict
    source: PCM
    start: int
    end: int | None
    levels: dict
    start_delay: int = 0
    end_delay: int = 0

    def scheduled_span(self, pauses: dict[int, int], hold: int = 0, *,
                       action_holds: dict[int, int] | None = None) -> tuple[int, int]:
        start = _after_pauses(self.start, pauses) + self.start_delay
        if action_holds:
            # A hold completes the earlier action before the next beat's cues.
            start += action_holds.get(self.start, 0)
        offset = _offset(self.cue)
        start = max(0, start + round(offset * _RATE))
        if self.end is None:
            return start, start + self.source.frames
        end = _after_pauses(self.end, pauses) + self.end_delay + hold
        if action_holds and self.cue["kind"] == "ambience":
            end += action_holds.get(self.end, 0)
        return start, end

    def span(self, pauses: dict[int, int], hold: int = 0, *,
             action_holds: dict[int, int] | None = None) -> tuple[int, int]:
        start, end = self.scheduled_span(pauses, hold, action_holds=action_holds)
        if not self.cue["loop"]:
            end = min(end, start + self.source.frames)
        return start, end


@dataclass(frozen=True)
class SpeechPause:
    frame: int
    frames: int
    reason: str


@dataclass(frozen=True)
class CueWindow:
    end: int
    level: float
    peak: float
    required: float
    room_required: float
    speech_db: float
    frames: int


def _run(ffmpeg: str, *args: str | Path) -> None:
    completed = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)],
                               capture_output=True, text=True)
    if completed.returncode:
        raise RuntimeError(f"FFmpeg radio play render failed: {completed.stderr.strip()}")


def _asset(book: Book, item: dict) -> tuple[Path, dict]:
    audio = confined_path(book.work_dir, item["audio_path"])
    if item.get("request", {}).get("url") == "local:foley":
        if sha256_file(audio) != item["request"]["body"]["sha256"]:
            raise ValueError("a local recording changed; prepare the chapter audio again")
        return audio, {}
    metadata = confined_path(book.work_dir, item["metadata_path"])
    if sha256_file(audio) != item["audio_sha256"] or sha256_file(metadata) != item["metadata_sha256"]:
        raise ValueError("a prepared clip changed; prepare the chapter audio again")
    return audio, json.loads(metadata.read_text(encoding="utf-8"))


def _decode(ffmpeg: str, audio: Path, output: Path) -> PCM:
    _run(ffmpeg, "-i", audio, "-ar", str(_RATE), "-ac", str(_CHANNELS), "-c:a", "pcm_s16le", output)
    with wave.open(str(output)) as audio:
        frames = audio.getnframes()
    if frames == 0:
        raise ValueError(f"empty decoded clip: {output.name}")
    return PCM(output, frames)


def _load_dialogue(book: Book, ffmpeg: str, clips: list[dict], scratch: Path) -> tuple[list[PCM], dict]:
    pcm, indexed, scene_offset = [], {}, 0
    for clip in clips:
        audio, metadata = _asset(book, clip)
        decoded = _decode(ffmpeg, audio, scratch / f"dialogue-{len(pcm)}.wav")
        timing = metadata["timing"]
        inputs = clip["request"]["body"]["inputs"]
        submitted = "".join(item["text"] for item in inputs)
        segments_by_turn = {}
        for segment in timing["voice_segments"]:
            segments_by_turn.setdefault(segment["dialogue_input_index"], []).append(segment)
        request_offset = 0
        for idx, (turn, item) in enumerate(zip(clip["turns"], inputs, strict=True)):
            entry = Turn(scene_offset, decoded, turn, request_offset, segments_by_turn[idx], timing, submitted)
            indexed.setdefault(turn["beat_id"], []).append(entry)
            request_offset += len(item["text"])
        pcm.append(decoded)
        scene_offset += decoded.frames
    return pcm, indexed


def _turn_boundary(turn: Turn, edge: str) -> float:
    key = f"{edge}_time_seconds"
    select = min if edge == "start" else max
    return select(segment[key] for segment in turn.segments)


def _phrase_time(turn: Turn, phrase: str, source_offset: int, edge: str) -> float:
    field = f"character_{edge}_times_seconds"
    original = turn.timing["alignment"]
    if original is not None and "".join(original["characters"]) == turn.submitted:
        offset = source_offset - turn.text["start"] + turn.text.get("input_start", 0)
        return original[field][turn.request_offset + offset]

    # The provider may insert spaces between turns or strip delivery tags. Use
    # an exact phrase match inside this turn's time range in either alignment.
    begin, end = _turn_boundary(turn, "start"), _turn_boundary(turn, "end")
    for alignment in (original, turn.timing["normalized_alignment"]):
        if alignment is None:
            continue
        text = "".join(alignment["characters"])
        offset = text.find(phrase)
        matches = []
        while offset != -1:
            idx = offset if edge == "start" else offset + len(phrase) - 1
            if begin - 0.03 <= alignment[field][idx] <= end + 0.03:
                matches.append(alignment[field][idx])
            offset = text.find(phrase, offset + 1)
        if len(matches) == 1:
            return matches[0]
    raise ValueError(f"cannot verify dialogue timing for {phrase!r} in {turn.text['beat_id']}")


def _anchor_frame(anchor: dict, beats: dict, turns: dict) -> int:
    beat_id, edge, quote = anchor["beat_id"], anchor["edge"], anchor["quote"]
    candidates = turns[beat_id]
    if quote is None:
        turn = candidates[0] if edge == "start" else candidates[-1]
        seconds = _turn_boundary(turn, edge)
    else:
        text = beats[beat_id]
        begin = text.index(quote)
        end = begin + len(quote.rstrip())
        begin += len(quote) - len(quote.lstrip())
        offset = begin if edge == "start" else end - 1
        turn = next(item for item in candidates if item.text["start"] <= offset < item.text["end"])
        fragment = text[max(begin, turn.text["start"]):min(end, turn.text["end"])]
        seconds = _phrase_time(turn, fragment, offset, edge)
    frame = round(seconds * _RATE)
    # ElevenLabs v4 reports an 80 ms tail beyond decoded MP3 playback.
    if frame > turn.clip.frames + round(_TAIL_PADDING * _RATE):
        raise ValueError(f"provider timing for {beat_id} exceeds the decoded clip")
    return turn.scene_offset + min(frame, turn.clip.frames)


def _silence(output, frames: int) -> None:
    while frames:
        size = min(frames, _RATE)
        output.writeframesraw(bytes(size * _FRAME_BYTES))
        frames -= size


def _copy_frames(source, output, frames: int) -> None:
    while frames:
        size = min(frames, _RATE)
        output.writeframesraw(source.readframes(size))
        frames -= size


def _wave_writer(path: Path):
    output = wave.open(str(path), "wb")
    output.setparams((_CHANNELS, 2, _RATE, 0, "NONE", "not compressed"))
    return output


def _write_dialogue(clips: list[PCM], pauses: dict[int, int], path: Path) -> int:
    clip_offset = 0
    ordered = iter(sorted(pauses.items()))
    pause = next(ordered, None)
    with _wave_writer(path) as output:
        for clip in clips:
            with wave.open(str(clip.path)) as source:
                cursor = clip_offset
                clip_offset += clip.frames
                while pause is not None and pause[0] <= clip_offset:
                    point, frames = pause
                    _copy_frames(source, output, point - cursor)
                    _silence(output, frames)
                    cursor = point
                    pause = next(ordered, None)
                _copy_frames(source, output, clip_offset - cursor)
    if pause is not None:
        raise ValueError("scripted pause falls outside the dialogue")
    return clip_offset + sum(pauses.values())


def _after_pauses(frame: int, pauses: dict[int, int]) -> int:
    # A cue at the same anchor as a pause starts during that pause.
    return frame + sum(length for at, length in pauses.items() if at < frame)


def _effect_levels(source: PCM, cue: dict) -> dict:
    """Level effect inputs consistently before applying the script's faders."""
    energy = peak = count = 0
    with wave.open(str(source.path)) as audio:
        while chunk := audio.readframes(_RATE):
            samples = array("h", chunk)
            energy += sum(sample * sample for sample in samples)
            peak = max(peak, max(samples), -min(samples))
            count += len(samples)
    if not peak:
        raise ValueError(f"effect {cue['id']} contains no audio signal")
    peak_db = 20 * math.log10(peak / 32768)
    rms_db = 10 * math.log10(energy / (count * 32768**2))
    if cue["kind"] == "ambience":
        calibration = min(_AMBIENCE_RMS_DBFS - rms_db, _AMBIENCE_PEAK_DBFS - peak_db)
    else:
        calibration = _SPOT_PEAK_DBFS - peak_db
    scripted_gain = cue["mix"]["gain_db"]
    gain = min(calibration, _MAX_EFFECT_BOOST_DB) + scripted_gain
    return {"source_rms_dbfs": round(rms_db, 3), "source_peak_dbfs": round(peak_db, 3),
            "scripted_gain_db": scripted_gain, "applied_gain_db": round(gain, 3)}


def _fade_lengths(cue: dict, length: int) -> tuple[int, int]:
    fade_in, fade_out = (round(cue["mix"][f"fade_{name}_seconds"] * _RATE) for name in ("in", "out"))
    if fade_in + fade_out > length:
        fade_in = round(length * fade_in / (fade_in + fade_out))
        fade_out = length - fade_in
    return fade_in, fade_out


def _effect_filter(idx: int, source: PCM, cue: dict, start: int, stop: int, gain: float) -> str:
    length = stop - start
    fade_in, fade_out = _fade_lengths(cue, length)
    filters = [f"aloop=loop=-1:size={source.frames}"] if cue["loop"] else []
    filters.extend([f"atrim=end_sample={length}", f"volume={gain}dB"])
    if fade_in:
        filters.append(f"afade=t=in:ss=0:ns={fade_in}")
    if fade_out:
        filters.append(f"afade=t=out:ss={length - fade_out}:ns={fade_out}")
    filters.append(f"adelay={start}S:all=1")
    return f"[{idx}:a]{','.join(filters)}[fx{idx}]"


def _frame_power(samples: Sequence[float], frames: int) -> float:
    return sum(sample * sample for sample in samples) / (frames * _CHANNELS * 32768**2)


def _room_spans(tracks: list[EffectTrack], pauses: dict[int, int],
                action_holds: dict[int, int] | None = None) -> list[tuple[int, int, float]]:
    return [(*track.span(pauses, action_holds=action_holds),
             10**((track.levels["source_rms_dbfs"] + track.levels["applied_gain_db"]) / 10))
            for track in tracks if track.cue["kind"] == "ambience"]


def _quiet_spans(scene: dict, beats: dict, turns: dict, pauses: dict[int, int]) -> list[tuple[int, int]]:
    spans = []
    for direction in scene["directions"]:
        if direction.get("silence"):
            frame = _pause_frame(direction, beats, turns)
            start = _after_pauses(frame, pauses)
            spans.append((start, start + round(direction["duration_seconds"] * _RATE)))
    return spans


def _loop_accents(source: PCM) -> list[float]:
    """Identify isolated bright attacks that would repeat on every loop."""
    energies = []
    with wave.open(str(source.path)) as audio:
        while block := audio.readframes(_ANALYSIS_FRAMES):
            # Stereo first differences emphasize crockery, clicks and other
            # short foreground events even when low room rumble is strong.
            samples = array("h", block)
            power = sum((x - y) ** 2 for x, y in zip(samples, samples[2:])) / len(samples)
            energies.append(10 * math.log10(max(1, power)))
    baseline = median(energies)
    return [min(12.0, max(0.0, level - baseline - 7)) for level in energies]


def _render_environment(track: EffectTrack, start: int, end: int, speech: Path, output: Path,
                        layers: list[tuple[int, int]], quiet: list[tuple[int, int]],
                        room: dict[int, float]) -> dict:
    """Print the bed independently so event checks hear the actual ducked, layered background."""
    length = end - start
    if length <= 0:
        raise ValueError(f"empty environment span for {track.cue['id']}")
    env = track.cue.get("environment", {})
    duck = env.get("duck_db", 4)
    fade_in, fade_out = _fade_lengths(track.cue, length)
    base = 10 ** (track.levels["applied_gain_db"] / 20)
    reduction = 0.0
    previous = None
    margins, levels = [], []
    voiced = muted = 0
    eligible = present = 0
    accents = _loop_accents(track.source) if length > track.source.frames else []
    attenuated = 0
    ramp = round(0.05 * _RATE)
    with wave.open(str(speech)) as voice, wave.open(str(track.source.path)) as source, _wave_writer(output) as bed:
        voice.setpos(min(start, voice.getnframes()))
        pos = start
        while pos < end:
            # Align all layers to a common clock. Split at hush and fade boundaries.
            stop = min(end, (pos // _ANALYSIS_FRAMES + 1) * _ANALYSIS_FRAMES)
            for boundary in (start + fade_in, end - fade_out):
                if pos < boundary < stop:
                    stop = boundary
            for left, right in quiet:
                for boundary in (left - ramp, left, right, right + ramp):
                    if pos < boundary < stop:
                        stop = boundary
            size = stop - pos
            speech_power = _frame_power(array("h", voice.readframes(size)), size)
            # Ease down over roughly 150 ms and recover slowly across conversational gaps.
            speaking = speech_power > 10 ** (-42 / 10)
            target = duck if speaking else 0
            tau = 0.06 if speaking else 0.55
            reduction += (target - reduction) * (1 - math.exp(-size / (_RATE * tau)))
            count = sum(a <= pos < b for a, b in layers)
            cut = 0.0
            if accents:
                center = ((pos - start) % track.source.frames) // _ANALYSIS_FRAMES
                # Look ahead one block so the gain has settled before contact.
                cut = max(accents[(center + i) % len(accents)] for i in (-1, 0, 1, 2))
                if cut:
                    attenuated += size
            scale = base * 10 ** (-(reduction + cut) / 20) / math.sqrt(count)

            def envelope(frame):
                factor = min(1, (frame - start) / fade_in if fade_in else 1,
                             (end - frame) / fade_out if fade_out else 1)
                for left, right in quiet:
                    factor = min(factor, max(0, left - frame, frame - right) / ramp)
                return factor

            first = previous if previous is not None else scale * envelope(pos)
            last = scale * envelope(stop)
            step = (last - first) / size
            samples = _effect_samples(source, size, True)
            data = array("h", (round(sample * (first + step * (i // _CHANNELS)))
                               for i, sample in enumerate(samples)))
            bed.writeframesraw(data.tobytes())
            power = _frame_power(data, size)
            index = pos // _ANALYSIS_FRAMES
            room[index] = room.get(index, 0.0) + power * size / _ANALYSIS_FRAMES
            if power:
                levels.append(10 * math.log10(power))
                if speaking:
                    margins.append(10 * math.log10(speech_power / power))
            if speaking:
                voiced += size
            if any(a <= pos < b for a, b in quiet):
                muted += size
            elif fade_in <= pos - start and pos + size <= end - fade_out:
                eligible += size
                if power >= 1e-6:
                    present += size
            previous = last
            pos = stop
    issues = []
    if eligible and present < eligible * 0.8:
        issues.append("check background continuity")
    if not levels or max(levels) < -60:
        issues.append("bed may be inaudible")
    if margins and median(margins) < 8:
        issues.append("bed competes with speech")
    if length > 3 * track.source.frames and track.source.frames < 5 * _RATE:
        issues.append("short loop may repeat noticeably")
    if accents and max(accents) >= 8:
        issues.append("prominent repeating attack attenuated; check loop")
    return {**env, "coverage": round(present / eligible, 3) if eligible else None,
            "accent_reduction_seconds": round(attenuated / _RATE, 3),
            "max_accent_cut_db": round(max(accents, default=0), 2), "duck_db": duck, "speech_seconds": round(voiced / _RATE, 3),
            "silence_seconds": round(muted / _RATE, 3), "loop_cycles": round(length / track.source.frames, 2),
            "median_db_below_speech": round(median(margins), 2) if margins else None,
            "status": "review" if issues else "ok", "issues": issues}


def _required_level(background_power: float, margin: float) -> float:
    background_db = 10 * math.log10(max(background_power, 1e-12))
    return max(_FOREGROUND_FLOOR_DBFS, background_db - margin)


def _effect_samples(source, frames: int, loop: bool) -> array:
    data = source.readframes(frames)
    size = frames * _FRAME_BYTES
    while loop and len(data) < size:
        source.rewind()
        data += source.readframes((size - len(data)) // _FRAME_BYTES)
    return array("h", data)


def _window_signal(samples: Sequence[float], frames: int, offset: int, length: int,
                   fade_in: int, fade_out: int) -> tuple[float, float]:
    # Match the linear fades used by FFmpeg. A transient can fall entirely
    # inside a fade even when the analysis window's midpoint is outside it.
    if offset < fade_in or offset + frames > length - fade_out:
        faded = []
        for index, sample in enumerate(samples):
            frame = offset + index // _CHANNELS
            gain = min(1.0, frame / fade_in if fade_in else 1.0,
                       (length - frame) / fade_out if fade_out else 1.0)
            faded.append(sample * gain)
        samples = faded
    return _frame_power(samples, frames), max(map(abs, samples), default=0)


def _effect_audibility(track: EffectTrack, speech: Path, start: int, stop: int,
                       beds: list[tuple[int, int, float]] | dict[int, float]) -> dict:
    """Estimate masking from the signal windows that carry the audible event."""
    length = stop - start
    fade_in, fade_out = _fade_lengths(track.cue, length)
    base_gain = track.levels["applied_gain_db"]
    mix = track.cue["mix"]
    performance = track.cue.get("performance", {})
    role = performance.get("role")
    foreground = mix.get("foreground", role in ("dramatic", "critical", "punctuation"))
    margin = _FOREGROUND_MARGIN_DB
    if foreground:
        # Let a quiet event register while giving stronger events a higher target.
        margin -= max(0.0, mix["gain_db"] - _GENTLE_EFFECT_GAIN_DB) / 2
    if role:
        margin = {"incidental": 16, "dramatic": 8, "critical": 5, "punctuation": 3}[role]
    windows = []
    with wave.open(str(track.source.path)) as fx, wave.open(str(speech)) as dialogue:
        dialogue.setpos(min(start, dialogue.getnframes()))
        for offset in range(0, length, _ANALYSIS_FRAMES):
            frames = min(_ANALYSIS_FRAMES, length - offset)
            middle = offset + frames / 2
            samples = _effect_samples(fx, frames, track.cue["loop"])
            power, amplitude = _window_signal(samples, frames, offset, length, fade_in, fade_out)
            level = 10 * math.log10(max(power, 1e-12)) + base_gain
            peak = 20 * math.log10(max(amplitude / 32768, 1e-6)) + base_gain
            room = (beds.get((start + middle) // _ANALYSIS_FRAMES, 0.0) if isinstance(beds, dict)
                    else sum(power for left, right, power in beds if left <= start + middle < right))
            voice = _frame_power(array("h", dialogue.readframes(frames)), frames)
            background = room + voice
            windows.append(CueWindow(offset + frames, level, peak,
                                     _required_level(background, margin), _required_level(room, margin),
                                     10 * math.log10(max(voice, 1e-12)), frames))
    strongest = max(window.level for window in windows)
    active = [window for window in windows if window.level >= strongest - 15]
    clearance = median(window.level - window.required for window in active)
    # A loud late transient can coexist with a masked onset. Include the lower
    # quartile of salient transient windows in the audibility check.
    highest_peak = max(window.peak for window in windows)
    attacks = sorted(window.level - window.required for window in windows
                     if window.peak >= highest_peak - _TRANSIENT_RANGE_DB
                     and window.peak - window.level >= _TRANSIENT_CREST_DB)
    if attacks:
        clearance = min(clearance, attacks[(len(attacks) - 1) // 4])

    lift, lead = 0.0, 0
    if foreground and clearance < 0:
        headroom = _SPOT_PEAK_DBFS - track.levels["source_peak_dbfs"] - base_gain
        lift = max(0.0, min(-clearance, headroom, _MAX_FOREGROUND_LIFT_DB))
        if clearance + lift < -0.001:
            limit = round((_MAX_LEAD_IN_SECONDS - 0.1) * _RATE)
            early = [window for window in active if window.end <= limit and window.level + lift >= window.room_required]
            if early:
                end = max(early, key=lambda window: window.level).end
                lead = max(round(0.35 * _RATE), end + round(0.1 * _RATE))
    # Check the resulting fader against the actual speech, independent of the
    # bed. Preserve brief impacts. Pull back sustained competition with speech.
    overlap = [w.level - w.speech_db for w in active if w.speech_db > -42]
    if role and len(overlap) >= 6:
        ceiling = {"incidental": -10, "dramatic": -4, "critical": -2, "punctuation": 0}[role]
        lift = min(lift, max(-6, ceiling - median(overlap)))
    audible = [w for w in active if w.level + lift >= w.required - 0.001]
    issues = []
    onset = (active[0].end - active[0].frames) / _RATE
    if role == "punctuation":
        if onset > 0.1:
            issues.append("late attack")
        if performance["force"] in ("forceful", "violent") and highest_peak - strongest < 6:
            issues.append("weak impact contrast")
    if len(overlap) >= 6 and median(overlap) + lift > 0:
        issues.append("sustained effect louder than speech")
    if not audible:
        issues.append("no active window reaches target")
    temporal = {}
    if track.cue["kind"] == "action":
        target = track.cue.get("min_playback_seconds", _DEFAULT_ACTION_MIN_SECONDS)
        temporal, warnings = evaluate(track.cue, windows, lift, _RATE, target)
        issues.extend(warnings)
    return {**({"temporal": temporal} if temporal else {}),
            "status": "clear" if clearance + lift >= -0.001 and not issues else "review",
            "issues": issues, "onset_seconds": round(onset, 3),
            "active_seconds": round(sum(w.frames for w in active) / _RATE, 3),
            "above_target_seconds": round(sum(w.frames for w in audible) / _RATE, 3),
            "median_db_relative_to_speech": round(median(overlap) + lift, 2) if overlap else None,
            "clearance_db": round(clearance + lift, 2), "gain_added_db": round(lift, 3),
            "background_margin_db": margin, "lead_in_frames": lead}


def _offset(cue: dict) -> float:
    return cue.get("performance", {}).get("offset_seconds", cue["mix"].get("offset_seconds", 0))


@dataclass(frozen=True)
class Contact:
    frame: int
    gap_end: int
    reason: str


def _speech_gaps(clip: PCM, center: int) -> list[tuple[int, int]]:
    """Search only the immediate neighborhood of a provider timestamp."""
    step = _RATE // 100
    left, right = max(0, center - 70 * step), min(clip.frames, center + 90 * step)
    gaps = []
    begin = None
    with wave.open(str(clip.path)) as audio:
        audio.setpos(left)
        for frame in range(left, right - step + 1, step):
            samples = array("h", audio.readframes(step))
            if _frame_power(samples, step) < 10 ** (-46 / 10):
                if begin is None:
                    begin = frame
            elif begin is not None:
                gaps.append((begin, frame))
                begin = None
        if begin is not None:
            gaps.append((begin, right))
    return [(a, b) for a, b in gaps if b - a >= 6 * step]


def _contact_point(frame: int, gaps: list[tuple[int, int]], edge: str, *,
                   interrupted: bool, linked: bool) -> Contact | None:
    """Keep the instant near its text anchor, never jump across a full line."""
    ms = _RATE / 1000
    if frame == 0:
        return None
    if edge == "start":
        # Let the contact precede the word that names it.
        options = [(a, b) for a, b in gaps if a + 40 * ms <= frame <= b + 80 * ms and b - a >= 120 * ms]
        if options:
            a, b = options[-1]
            return Contact(max(a + round(20 * ms), frame - round(320 * ms)), b, "before speech")
        return None

    if interrupted and linked:
        # A cut-off final syllable may survive beyond the reported turn end.
        # Require a short isolated burst bounded on both sides by quiet.
        for (left, onset), (stop, right) in zip(gaps, gaps[1:]):
            if (frame <= left <= frame + 180 * ms and onset <= frame + 370 * ms
                    and 90 * ms <= stop - onset <= 330 * ms and right - stop >= 140 * ms):
                return Contact(stop + round(10 * ms), right, "cut-off syllable")

    near = [(a, b) for a, b in gaps if a <= frame + 50 * ms and b >= frame - 120 * ms]
    if near:
        a, b = min(near, key=lambda span: max(0, span[0] - frame, frame - span[1]))
        # Leave room for the consonant that follows. Keep long gaps intact.
        point = max(a + round(20 * ms), frame - round((520 if interrupted else 200) * ms))
        return Contact(min(point, b - round(20 * ms)), b, "speech gap")
    return None


def _contacts(scene: dict, beats: dict, turns: dict) -> dict[str, Contact]:
    cues = scene["sound_effects"]
    parents = {c["reaction"]["after"] for c in cues if "reaction" in c}
    points = {}
    for cue in cues:
        if (cue["kind"] != "spot" or cue.get("reaction") or _offset(cue)
                or not (cue["mix"].get("sync_attack") or cue["id"] in parents
                        or cue.get("performance", {}).get("role") == "punctuation")):
            continue
        anchor = cue["start"]
        frame = _anchor_frame(anchor, beats, turns)
        candidates = turns[anchor["beat_id"]]
        turn = next(t for t in candidates if t.scene_offset <= frame <= t.scene_offset + t.clip.frames)
        gaps = [(a + turn.scene_offset, b + turn.scene_offset)
                for a, b in _speech_gaps(turn.clip, frame - turn.scene_offset)]
        text = anchor["quote"] or beats[anchor["beat_id"]]
        point = _contact_point(frame, gaps, anchor["edge"],
                               interrupted=bool(_CUT_OFF_END.search(text.rstrip())),
                               linked=cue["id"] in parents and anchor["quote"] is None)
        if point:
            points[cue["id"]] = point
    return points


def _trim_attack(source: PCM, output: Path) -> tuple[PCM, float]:
    """Align the first substantial contact, leaving 10 ms of natural attack."""
    with wave.open(str(source.path)) as audio:
        samples = array("h", audio.readframes(source.frames))
    peak = max(map(abs, samples), default=0)
    onset = next((i // _CHANNELS for i, value in enumerate(samples) if abs(value) >= peak * 0.08), 0)
    skip = max(0, onset - _RATE // 100)
    if not skip:
        return source, 0.0
    with _wave_writer(output) as target:
        target.writeframes(samples[skip * _CHANNELS:].tobytes())
    return PCM(output, source.frames - skip), skip / _RATE


def _effect_track(cue: dict, source: PCM, beats: dict, turns: dict, pacing: dict[str, SpeechPause],
                  levels: dict) -> EffectTrack:
    start = _anchor_frame(cue["start"], beats, turns)
    end = _anchor_frame(cue["end"], beats, turns) if cue["end"] is not None else None

    def delay(anchor: dict | None, frame: int | None) -> int:
        pause = pacing.get(anchor["beat_id"]) if anchor else None
        return pause.frames if pause and pause.frame == frame else 0

    return EffectTrack(cue, source, start, end, levels, delay(cue["start"], start), delay(cue["end"], end))


def _load_effects(book: Book, ffmpeg: str, cues: list[dict], prepared: dict, scratch: Path,
                  beats: dict, turns: dict, pacing: dict[str, SpeechPause], contacts: dict[str, Contact]) -> list[EffectTrack]:
    tracks = []
    prepared_effects = {item["cue_id"]: item for item in prepared["effects"]}
    for idx, cue in enumerate(cues, 1):
        audio, _ = _asset(book, prepared_effects[cue["id"]])
        source = _decode(ffmpeg, audio, scratch / f"effect-{idx}.wav")
        sync = (cue["mix"].get("sync_attack") or cue.get("reaction") or
                cue.get("performance", {}).get("role") == "punctuation" or
                any(c.get("reaction", {}).get("after") == cue["id"] for c in cues))
        trimmed = 0.0
        if cue["kind"] == "spot" and sync:
            source, trimmed = _trim_attack(source, scratch / f"attack-{idx}.wav")
        levels = _effect_levels(source, cue)
        if sync:
            levels["trimmed_lead_seconds"] = round(trimmed, 4)
        track = _effect_track(cue, source, beats, turns, pacing, levels)
        if point := contacts.get(cue["id"]):
            levels["sync_reason"] = point.reason
            levels["sync_shift_seconds"] = round((point.frame - track.start) / _RATE, 4)
            track = EffectTrack(cue, source, point.frame, None, levels)
        tracks.append(track)
    return tracks


def _lead_ins(tracks: list[EffectTrack], speech: Path, pauses: dict[int, int], scene: dict,
              beats: dict, turns: dict) -> dict[int, int]:
    lead_ins = {}
    ordered = scene["beats"]
    previous = {current["id"]: prior for prior, current in zip(ordered, ordered[1:])}
    following = {prior["id"]: current for prior, current in zip(ordered, ordered[1:])}
    narrators = {beat["id"] for beat in ordered if beat["speaker"] == "narrator"}
    beds = _room_spans(tracks, pauses)
    for track in tracks:
        cue, anchor = track.cue, track.cue["start"]
        performance = cue.get("performance", {})
        foreground = cue["mix"].get("foreground", performance.get("role") in ("dramatic", "critical", "punctuation"))
        if (not foreground or anchor["quote"] is not None or track.start in pauses or _offset(cue)
                or cue.get("reaction") or cue["mix"].get("sync_attack")
                or any(t.cue.get("reaction", {}).get("after") == cue["id"] for t in tracks)):
            continue
        if performance.get("role") == "punctuation":  # Keep an impact locked to the scripted instant.
            continue
        beat_id = anchor["beat_id"]
        if anchor["edge"] == "end":
            next_beat = following.get(beat_id)
            if next_beat is None:
                continue
            beat_id = next_beat["id"]
            boundary = {"beat_id": beat_id, "edge": "start", "quote": None}
            if _anchor_frame(boundary, beats, turns) < track.start:
                continue
        if beat_id not in narrators:
            continue
        preceding = previous.get(beat_id)
        if preceding:
            if _CUT_OFF_END.search(preceding["text"].rstrip()):
                continue  # A provider boundary can precede the last audible phoneme.
            end = _anchor_frame({"beat_id": preceding["id"], "edge": "end", "quote": None}, beats, turns)
            if end > track.start:
                continue
        start, stop = track.span(pauses)
        lead = _effect_audibility(track, speech, start, stop, beds)["lead_in_frames"] if stop > start else 0
        if lead:
            lead_ins[track.start] = max(lead, lead_ins.get(track.start, 0))
    return lead_ins


def _action_holds(tracks: list[EffectTrack], pauses: dict[int, int], scene: dict,
                  beats: dict, turns: dict) -> tuple[dict[int, int], dict[str, int]]:
    """Make only an explicitly requested hold at a boundary clear of speech."""
    holds, extensions = {}, {}
    ordered = scene["beats"]
    previous = {current["id"]: prior["id"] for prior, current in zip(ordered, ordered[1:])}
    requested = sorted((track for track in tracks if "min_playback_seconds" in track.cue), key=lambda track: track.end)
    for track in requested:
        anchor = track.cue["end"]
        end_beat = anchor["beat_id"]
        if anchor["quote"] is not None:
            continue
        if anchor["edge"] == "end":
            if end_beat != ordered[-1]["id"]:
                continue
        elif end_beat in previous:
            previous_end = {"beat_id": previous[end_beat], "edge": "end", "quote": None}
            if _anchor_frame(previous_end, beats, turns) > track.end:
                continue
        start, stop = track.span({**pauses, **holds}, action_holds=holds)
        minimum = round(track.cue["min_playback_seconds"] * _RATE)
        if not track.cue["loop"]:
            minimum = min(minimum, track.source.frames)
        needed = max(0, minimum - (stop - start))
        if needed:
            available = pauses.get(track.end, round(_MAX_ACTION_HOLD_SECONDS * _RATE)) - track.end_delay
            extension = min(needed, available)
            if track.end not in pauses and extension:
                holds[track.end] = max(extension, holds.get(track.end, 0))
            extensions[track.cue["id"]] = extension
    return holds, extensions


def _section_break_beats(script: dict, paragraphs: list[str]) -> set[str]:
    """Find the first whole spoken beat after an explicit source section break."""
    beats = [beat for scene in script["scenes"] for beat in scene["beats"]]
    opening_paragraph = beats[0]["source_paragraphs"][0]
    following = set()
    for number, style in enumerate(paragraph_styles(paragraphs), 1):
        if style != "section-break" or number <= opening_paragraph:
            continue
        beat_id = next((beat["id"] for beat in beats
                        if beat["source_paragraphs"][0] >= number and beat["source_paragraphs"][-1] > number), None)
        if beat_id is not None:
            following.add(beat_id)
    return following


def _pause_frame(direction: dict, beats: dict, turns: dict) -> int:
    frame = _anchor_frame(direction["anchor"], beats, turns)
    frame += round(direction.get("offset_seconds", 0) * _RATE)
    if frame < 0:
        raise ValueError("pause precedes the scene")
    return frame


def _scripted_pauses(scene: dict, beats: dict, turns: dict, section_breaks: set[str],
                     contacts: dict[str, Contact]) -> dict[int, int]:
    pauses = {}
    for direction in scene["directions"]:
        if direction["kind"] == "pause":
            frame = _pause_frame(direction, beats, turns)
            if not direction.get("offset_seconds") and not direction.get("silence"):
                for cue in scene["sound_effects"]:
                    if cue["start"] == direction["anchor"] and cue["id"] in contacts:
                        frame = contacts[cue["id"]].frame
                        break
            pauses[frame] = pauses.get(frame, 0) + round(direction["duration_seconds"] * _RATE)
    # Several layers can establish the same place. Reserve one shared gap,
    # never splicing into a preceding voice or stacking pauses.
    previous = {b["id"]: a["id"] for a, b in zip(scene["beats"], scene["beats"][1:])}
    for cue in scene["sound_effects"]:
        seconds = cue.get("environment", {}).get("establish_seconds", 0)
        if not seconds:
            continue
        frame = _anchor_frame(cue["start"], beats, turns)
        prior = previous.get(cue["start"]["beat_id"])
        if prior:
            boundary = {"beat_id": prior, "edge": "end", "quote": None}
            if _anchor_frame(boundary, beats, turns) > frame:
                raise ValueError(f"cannot establish {cue['id']} during overlapping speech")
        pauses[frame] = max(pauses.get(frame, 0), round(seconds * _RATE))
    # Leading section breaks are inserted between scenes by the chapter mixer.
    for beat in scene["beats"][1:]:
        if beat["id"] in section_breaks:
            anchor = {"beat_id": beat["id"], "edge": "start", "quote": None}
            frame = _anchor_frame(anchor, beats, turns)
            pauses[frame] = max(pauses.get(frame, 0), round(_SECTION_GAP * _RATE))
    return pauses


def _speech_pacing(previous: dict, following: dict, delivery: str) -> tuple[str, float] | None:
    if previous["speaker"] == "narrator" or previous["speaker"] == following["speaker"]:
        return None
    text = previous["text"].rstrip(" \n\t\"’”')]}").rstrip()
    prior_delivery = " ".join([*previous["delivery"], previous["attribution_note"]])
    if _CUT_OFF_END.search(text) or _CUT_OFF.search(prior_delivery) or _CUTS_IN.search(delivery):
        return None
    if following["speaker"] == "narrator":
        if following["source_paragraphs"][0] > previous["source_paragraphs"][-1]:
            return "narration_resume", _NARRATION_RESUMES_GAP
        return None
    if _QUESTION_END.search(text):
        if _QUICK_REPLY.search(delivery):
            return "quick_reply", _QUICK_REPLY_GAP
        if _DRAMATIC_REPLY.search(delivery):
            return "dramatic_reply", _DRAMATIC_REPLY_GAP
        return "question_reply", _QUESTION_GAP
    return None


def _dialogue_pauses(scene: dict, beats: dict, turns: dict, section_breaks: set[str],
                     contacts: dict[str, Contact] | None = None
                    ) -> tuple[dict[int, int], dict[str, SpeechPause]]:
    contacts = _contacts(scene, beats, turns) if contacts is None else contacts
    pauses = _scripted_pauses(scene, beats, turns, section_breaks, contacts)
    # Pause IDs and beat IDs are unique within the script. Only pauses keyed
    # by a beat can delay that beat's effects.
    pacing = {}
    # Reserve a bounded response before speech resumes at an interruption.
    responses = [c for c in scene["sound_effects"] if "reaction" in c]
    for cue in sorted(responses, key=lambda c: c["duration_seconds"] + c["reaction"]["delay_seconds"], reverse=True):
        reaction = cue["reaction"]
        if not (point := contacts.get(reaction["after"])):
            continue
        if point.reason != "cut-off syllable" or point.frame in pauses:
            continue
        needed = round((reaction["delay_seconds"] + cue["duration_seconds"]) * _RATE)
        extra = min(2 * _RATE, needed - (point.gap_end - point.frame))
        if extra > 0:
            pauses[point.frame] = extra
            pacing[cue["id"]] = SpeechPause(point.frame, extra, "linked_reaction")
    delivery_by_beat = {}
    for direction in scene["directions"]:
        anchor = direction["anchor"]
        if direction["kind"] in ("performance", "blocking") and anchor["edge"] == "start" and anchor["quote"] is None:
            delivery_by_beat.setdefault(anchor["beat_id"], []).append(direction["instruction"])
    for previous, following in zip(scene["beats"], scene["beats"][1:]):
        beat_id = following["id"]
        delivery = " ".join([*following["delivery"], following["attribution_note"], *delivery_by_beat.get(beat_id, [])])
        preferred = _speech_pacing(previous, following, delivery)
        if preferred is None:
            continue
        reason, seconds = preferred
        end = _anchor_frame({"beat_id": previous["id"], "edge": "end", "quote": None}, beats, turns)
        start = _anchor_frame({"beat_id": beat_id, "edge": "start", "quote": None}, beats, turns)
        if start < end:
            continue  # A recorded overlap has no clean splice at the next turn.
        gap = start - end + sum(length for frame, length in pauses.items() if end <= frame <= start)
        needed = round(seconds * _RATE) - gap
        if needed > 0:
            pauses[start] = pauses.get(start, 0) + needed
            pacing[beat_id] = SpeechPause(start, needed, reason)
    return pauses, pacing


def _action_timing(track: EffectTrack, pauses: dict[int, int], holds: dict[int, int], extension: int) -> dict:
    start, end = track.span(pauses, extension, action_holds=holds)
    _, scheduled_end = track.scheduled_span(pauses, extension, action_holds=holds)
    scheduled = (scheduled_end - start) / _RATE
    played = max(0, end - start) / _RATE
    minimum = track.cue.get("min_playback_seconds", _DEFAULT_ACTION_MIN_SECONDS)
    short_asset = played + 0.05 < scheduled
    short_playback = played + 0.05 < minimum
    return {"status": "review" if short_asset or short_playback else "ok",
            "start_seconds": start / _RATE, "end_seconds": max(start, end) / _RATE,
            "asset_seconds": track.source.frames / _RATE, "scheduled_seconds": max(0, scheduled),
            "playback_seconds": played, "preferred_minimum_seconds": minimum,
            "hold_seconds": extension / _RATE, "short_asset": short_asset, "short_playback": short_playback}


def inspect_radio_play_timing(book: Book, script: dict, plan: dict, *, include_dialogue: bool = False) -> dict:
    """Check sustained effects on recorded speech before synthesizing new sound assets."""
    recorded, checks = [], []
    ffmpeg = shutil.which("ffmpeg")
    source = _read_dramatic_source(book, script["chapter_id"])
    section_breaks = _section_break_beats(script, source.paragraphs)
    for scene, prepared in zip(script["scenes"], plan["scenes"], strict=True):
        actions = [cue for cue in scene["sound_effects"] if cue["kind"] == "action"]
        if not actions and not include_dialogue:
            continue
        assets = {item["cue_id"]: item for item in prepared["effects"]}
        scene_id = scene["id"]
        problem = None
        if any("audio_path" not in item for item in prepared["dialogue"]):
            problem = "recorded dialogue is pending"
        elif ffmpeg is None:
            problem = "FFmpeg is required to check recorded dialogue"
        if problem:
            checks.extend({"scene_id": scene_id, "cue_id": cue["id"], "status": "pending",
                           "reason": problem, "blocks_generation": "audio_path" not in assets[cue["id"]]}
                          for cue in actions)
            continue

        with tempfile.TemporaryDirectory(prefix="forage-timing-") as temporary:
            scratch = Path(temporary)
            _, turns = _load_dialogue(book, ffmpeg, prepared["dialogue"], scratch)
            beats = {beat["id"]: beat["text"] for beat in scene["beats"]}
            pauses, pacing = _dialogue_pauses(scene, beats, turns, section_breaks)
            if include_dialogue:
                beat_times = []
                for beat_id in beats:
                    anchor = {"beat_id": beat_id, "quote": None}
                    start = _anchor_frame({**anchor, "edge": "start"}, beats, turns)
                    end = _anchor_frame({**anchor, "edge": "end"}, beats, turns)
                    beat_times.append([beat_id, round(start / _RATE, 3), round(end / _RATE, 3)])
                recorded.append({
                    "scene_id": scene_id,
                    "beats": beat_times,
                    "scripted_pauses": [[round(frame / _RATE, 3), round(length / _RATE, 3)]
                                        for frame, length in sorted(pauses.items())],
                })
            tracks = []
            for cue in actions:
                item = assets[cue["id"]]
                cached = "audio_path" in item
                if cached:
                    audio, _ = _asset(book, item)
                    source = _decode(ffmpeg, audio, scratch / f"action-{len(tracks)}.wav")
                else:
                    seconds = item["request"]["body"]["duration_seconds"]
                    source = PCM(scratch, round(seconds * _RATE))
                try:
                    tracks.append(_effect_track(cue, source, beats, turns, pacing, {}))
                except ValueError as error:
                    checks.append({"scene_id": scene_id, "cue_id": cue["id"], "status": "review",
                                   "reason": str(error), "blocks_generation": not cached})

            holds, extensions = _action_holds(tracks, pauses, scene, beats, turns)
            pauses.update(holds)
            for track in tracks:
                cue_id = track.cue["id"]
                cached = "audio_path" in assets[cue_id]
                timing = _action_timing(track, pauses, holds, extensions.get(cue_id, 0))
                asset = "cached" if cached else "requested"
                reason = (f"{timing['playback_seconds']:.2f}s playable"
                          f" in a {timing['scheduled_seconds']:.2f}s window"
                          f" with a {timing['preferred_minimum_seconds']:.2f}s target"
                          f" and a {timing['asset_seconds']:.2f}s {asset} clip")
                checks.append({"scene_id": scene_id, "cue_id": cue_id, **timing, "reason": reason,
                               "asset_is_cached": cached, "blocks_generation": timing["short_playback"] and not cached})
    return {"recorded_dialogue": recorded, "actions": checks}


def _speech_competition(speech: Path, effects: Path) -> list[dict]:
    """Locate sustained masking risks in the combined effects bus before limiting."""
    spans = []
    with wave.open(str(speech)) as voice, wave.open(str(effects)) as bed:
        stop = min(voice.getnframes(), bed.getnframes())
        begin = None
        for frame in range(0, stop, _ANALYSIS_FRAMES):
            n = min(_ANALYSIS_FRAMES, stop - frame)
            sound = _frame_power(array("h", bed.readframes(n)), n)
            if sound < 10 ** (-45 / 10):
                voice.setpos(frame + n)
                masked = False
            else:
                spoken = _frame_power(array("h", voice.readframes(n)), n)
                masked = spoken > 10 ** (-42 / 10) and sound >= spoken * 10 ** (-3 / 10)
            if masked and begin is None:
                begin = frame
            if begin is not None and (not masked or frame + n == stop):
                end = frame + n if masked else frame
                if end - begin >= round(0.3 * _RATE):
                    spans.append({"start_seconds": begin / _RATE, "end_seconds": end / _RATE})
                begin = None
    return spans


def _mix_scene(book: Book, ffmpeg: str, scene: dict, prepared: dict, scratch: Path, output: Path,
               section_breaks: set[str]) -> dict:
    scratch.mkdir()
    dialogue, turns = _load_dialogue(book, ffmpeg, prepared["dialogue"], scratch)
    beats = {beat["id"]: beat["text"] for beat in scene["beats"]}
    contacts = _contacts(scene, beats, turns)
    pauses, pacing = _dialogue_pauses(scene, beats, turns, section_breaks, contacts)
    speech = scratch / "speech.wav"
    scene_length = _write_dialogue(dialogue, pauses, speech)
    effect_tracks = _load_effects(book, ffmpeg, scene["sound_effects"], prepared, scratch, beats, turns, pacing, contacts)
    lead_ins = _lead_ins(effect_tracks, speech, pauses, scene, beats, turns)
    pauses.update(lead_ins)
    holds, action_extensions = _action_holds(effect_tracks, pauses, scene, beats, turns)
    pauses.update(holds)
    if lead_ins or holds:
        scene_length = _write_dialogue(dialogue, pauses, speech)

    paths, filters, effects = [], [], []
    quiet = _quiet_spans(scene, beats, turns, pauses)
    layers = [t.span(pauses, action_holds=holds) for t in effect_tracks if t.cue["kind"] == "ambience"]
    beds, environments = {}, {}
    for idx, track in enumerate(effect_tracks, 1):
        if track.cue["kind"] == "ambience":
            start, end = track.span(pauses, action_holds=holds)
            path = scratch / f"bed-{idx}.wav"
            report = _render_environment(track, start, end, speech, path, layers, quiet, beds)
            environments[idx] = path, report
    for idx, track in enumerate(effect_tracks, 1):
        cue, source = track.cue, track.source
        extension = action_extensions.get(cue["id"], 0)
        start, end = track.span(pauses, extension, action_holds=holds)
        if reaction := cue.get("reaction"):
            # Follow the actual impact, including clipping at the scene boundary.
            parent = next(e for e in effects if e["cue_id"] == reaction["after"])
            start = round((parent["start_seconds"] + reaction["delay_seconds"]) * _RATE)
            end = start + source.frames
        if end <= start:
            raise ValueError(f"effect {cue['id']} resolves to an empty playback span")
        details = {"cue_id": cue["id"], "kind": cue["kind"], "start_seconds": start / _RATE,
                   "end_seconds": end / _RATE, **track.levels}
        if cue["kind"] == "ambience":
            bed, details["environment"] = environments[idx]
            details["temporal"] = {"behavior": "environmental", "inferred": "behavior" not in cue,
                                   "coverage": details["environment"]["coverage"],
                                   "loop_cycles": details["environment"]["loop_cycles"],
                                   "max_accent_cut_db": details["environment"]["max_accent_cut_db"]}
            paths.extend(["-i", bed])
            filters.append(f"[{idx}:a]adelay={start}S:all=1[fx{idx}]")
        else:
            audibility = _effect_audibility(track, speech, start, end, beds)
            audibility.pop("lead_in_frames")
            audibility["lead_in_seconds"] = lead_ins.get(track.start, 0) / _RATE
            details["audibility"] = audibility
            details["anchor"] = cue["start"]
            if reaction:
                details["reaction"] = reaction
            details["anchor_speaker"] = next(b["speaker"] for b in scene["beats"] if b["id"] == cue["start"]["beat_id"])
            anchor = _after_pauses(track.start, pauses) + track.start_delay + holds.get(track.start, 0)
            relative = (start - anchor) / _RATE + details.get("sync_shift_seconds", 0)
            if reaction:
                # The parent's gap may now contain a hold. Measure from its
                # original anchor, not from the delayed dialogue timeline.
                relative = (parent["onset_relative_to_anchor_seconds"] - parent["audibility"]["onset_seconds"]
                            + reaction["delay_seconds"])
            details["onset_relative_to_anchor_seconds"] = round(relative + audibility["onset_seconds"], 3)
            if "performance" in cue:
                details["performance"] = cue["performance"]
            if not reaction and start != anchor + round(_offset(cue) * _RATE):
                audibility["issues"].append("offset clipped at scene start")
                audibility["status"] = "review"
            details["applied_gain_db"] = round(details["applied_gain_db"] + audibility["gain_added_db"], 3)
            if cue["kind"] == "action":
                details["action_timing"] = _action_timing(track, pauses, holds, extension)
                details["temporal"] = audibility.pop("temporal")
            paths.extend(["-i", source.path])
            filters.append(_effect_filter(idx, source, cue, start, end, details["applied_gain_db"]))
        effects.append(details)
        scene_length = max(scene_length, end)

    competition = []
    if paths:
        bus = scratch / "effects.wav"
        tracks = "".join(f"[fx{idx}]" for idx in range(1, len(effects) + 1))
        filters.append(f"{tracks}amix=inputs={len(effects)}:normalize=0:dropout_transition=0,"
                       "asplit=2[bus][measure]")
        filters.append("[0:a][bus]amix=inputs=2:normalize=0:dropout_transition=0,"
                       "alimiter=limit=0.95:level=0:latency=1[mix]")
        _run(ffmpeg, "-i", speech, *paths, "-filter_complex", ";".join(filters), "-map", "[mix]",
             "-c:a", "pcm_s16le", output, "-map", "[measure]", "-c:a", "pcm_s16le", bus)
        competition = _speech_competition(speech, bus)
        for span in competition:
            span["cue_ids"] = [item["cue_id"] for item in effects
                               if item["start_seconds"] < span["end_seconds"]
                               and item["end_seconds"] > span["start_seconds"]]
    else:
        speech.replace(output)
    with wave.open(str(output)) as mixed:
        measured = mixed.getnframes()
    if abs(measured - scene_length) > round(0.05 * _RATE):
        raise ValueError(f"mix duration differs from cue timeline for {scene['title']}")
    reasons = {pause.frame: pause.reason for pause in pacing.values()}
    spans = [{"start_seconds": _after_pauses(frame, pauses) / _RATE, "duration_seconds": length / _RATE,
              "automatic": frame in lead_ins or frame in holds or frame in reasons,
              **({"speech_pacing": reasons[frame]} if frame in reasons else {})}
             for frame, length in sorted(pauses.items())]
    return {"scene_id": scene["id"], "title": scene["title"], "effects": effects, "pauses": spans,
            "speech_competition": competition, "duration_seconds": measured / _RATE}


def _render_opening(book: Book, ffmpeg: str, prepared: list[dict], scratch: Path) -> tuple[list[str], list[dict], float]:
    tracks, entries, start = [], [], 0.0
    for idx, item in enumerate(prepared):
        if idx:
            tracks.append("file 'gap.wav'\n")
            start += _SCENE_GAP
        frames = 0
        for chunk, clip in enumerate(item["dialogue"]):
            audio, _ = _asset(book, clip)
            pcm = _decode(ffmpeg, audio, scratch / f"intro-{idx}-{chunk}.wav")
            frames += pcm.frames
            tracks.append(f"file '{pcm.path.name}'\n")
        duration = frames / _RATE
        entries.append({"kind": item["kind"], "text": item["text"], "start_seconds": start,
                        "duration_seconds": duration})
        start += duration
    return tracks, entries, start


def mix_radio_play(book: Book, chapter_id: str, *, preview: bool = False) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise ValueError("ffmpeg is required to mix a radio play")
    with book_lock(book):
        artifact = load_current_script(book, chapter_id)
        script = artifact["script"]
        source = _read_dramatic_source(book, chapter_id)
        section_breaks = _section_break_beats(script, source.paragraphs)
        manifest_path = confined_path(book.work_dir, f"radio_play/audio/chapters/{chapter_id}.json")
        if not manifest_path.is_file():
            raise ValueError("prepare the chapter clips with radio-play-audio --execute first")
        manifest_bytes = manifest_path.read_bytes()
        prepared = json.loads(manifest_bytes)
        if prepared.get("version") != MANIFEST_VERSION:
            raise ValueError("prepare the new chapter opening with radio-play-audio --execute first")
        if (prepared.get("book_id") != book.book_id
                or prepared.get("chapter_id") != chapter_id or prepared.get("script_sha256") != digest(artifact)):
            raise ValueError("prepared clips are for a different script revision; prepare the audio again")
        opening = radio_play_opening(book, chapter_id)
        saved_opening = [{"kind": item["kind"], "text": item["text"]} for item in prepared["opening"]]
        if opening != saved_opening:
            raise ValueError("the title or chapter opening changed; prepare the chapter audio again")
        directory = "previews" if preview else "mixes"
        output = confined_path(book.work_dir, f"radio_play/audio/{directory}/{chapter_id}.mp3")
        timeline_path = output.with_suffix(".json")
        output.parent.mkdir(parents=True, exist_ok=True)
        scenes = []
        with tempfile.TemporaryDirectory(prefix=".mix-", dir=output.parent) as temporary:
            scratch = Path(temporary)
            for name, seconds in (("gap.wav", _SCENE_GAP), ("section-gap.wav", _SECTION_GAP)):
                with _wave_writer(scratch / name) as gap:
                    _silence(gap, round(seconds * _RATE))
            playlist, announcements, start = _render_opening(book, ffmpeg, prepared["opening"], scratch)
            for idx, (scene, assets) in enumerate(zip(script["scenes"], prepared["scenes"], strict=True)):
                if scene["id"] != assets["id"]:
                    raise ValueError("prepared clips do not match the script scenes")
                gap_seconds = 0.0
                if playlist:
                    section_start = scene["beats"][0]["id"] in section_breaks
                    gap_name, gap_seconds = ("section-gap.wav", _SECTION_GAP) if section_start else ("gap.wav", _SCENE_GAP)
                    playlist.append(f"file '{gap_name}'\n")
                    start += gap_seconds
                track = scratch / f"scene-{idx}.wav"
                details = _mix_scene(book, ffmpeg, scene, assets, scratch / f"clips-{idx}", track, section_breaks)
                scenes.append({**details, "start_seconds": start, "gap_before_seconds": gap_seconds})
                start += details["duration_seconds"]
                playlist.append(f"file '{track.name}'\n")
            concat = scratch / "playlist.txt"
            concat.write_text("".join(playlist), encoding="utf-8")
            staged = scratch / "mix.mp3"
            _run(ffmpeg, "-f", "concat", "-safe", "1", "-i", concat,
                 "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", str(_RATE), "-c:a", "libmp3lame",
                 "-b:a", "192k", "-metadata", f"title={artifact['title']}",
                 "-metadata", f"album={book.metadata.get('title', book.book_id)}",
                 "-metadata", f"artist={book.metadata.get('author', '')}", staged)
            if (manifest_path.read_bytes() != manifest_bytes
                    or digest(load_current_script(book, chapter_id)) != prepared["script_sha256"]
                    or radio_play_opening(book, chapter_id) != opening):
                raise ValueError("script, opening or clip manifest changed during mixing")
            timeline = {"version": _VERSION, "book_id": book.book_id, "chapter_id": chapter_id,
                        "script_sha256": prepared["script_sha256"], "manifest_sha256": sha256_file(manifest_path),
                        "opening": announcements, "scenes": scenes,
                        "duration_seconds": start, "audio_sha256": sha256_file(staged)}
            staged.replace(output)
            atomic_json(timeline_path, timeline)
    return {**timeline, "path": str(output), "timeline_path": str(timeline_path)}
