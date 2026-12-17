"""Validated character alignment, in seconds relative to one generated clip.

Keep original and normalized text separate: expanded numbers need not have the
same character count. These times are not offsets into a concatenated book.
"""
from __future__ import annotations

import base64
import binascii
import json
import math


def validate_alignment(value, text: str | None = None) -> None:
    keys = {"characters", "character_start_times_seconds", "character_end_times_seconds"}
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError("missing or invalid character alignment")
    chars, starts, ends = (value[k] for k in ("characters", "character_start_times_seconds", "character_end_times_seconds"))
    if (not all(isinstance(v, list) for v in (chars, starts, ends)) or not chars
            or len(chars) != len(starts) or len(chars) != len(ends)
            or any(not isinstance(c, str) or len(c) != 1 for c in chars)):
        raise ValueError("alignment arrays must contain one timing per character")
    if text is not None and "".join(chars) != text:
        raise ValueError("original alignment does not match submitted text")
    if any(type(t) not in (int, float) or not math.isfinite(t) or t < 0 for t in starts + ends):
        raise ValueError("alignment times must be finite nonnegative seconds")
    if (any(s > e for s, e in zip(starts, ends))
            or starts != sorted(starts) or ends != sorted(ends)):
        raise ValueError("alignment times must be ordered")


def validate_timing(timing, text: str) -> None:
    if not isinstance(timing, dict) or set(timing) != {"alignment", "normalized_alignment"}:
        raise ValueError("missing speech timing data")
    validate_alignment(timing["alignment"], text)
    if timing["normalized_alignment"] is not None:
        validate_alignment(timing["normalized_alignment"])


def decode_audio_response(data: bytes) -> tuple[bytes, dict]:
    try:
        response = json.loads(data)
        if not isinstance(response, dict):
            raise ValueError("expected an object")
        audio = base64.b64decode(response["audio_base64"], validate=True)
        if not audio:
            raise ValueError("empty audio")
        return audio, response
    except (ValueError, KeyError, TypeError, binascii.Error) as error:
        raise ValueError(f"invalid ElevenLabs timestamp response: {error}") from error


def decode_speech_response(data: bytes, text: str) -> tuple[bytes, dict]:
    audio, response = decode_audio_response(data)
    timing = {key: response.get(key) for key in ("alignment", "normalized_alignment")}
    try:
        validate_timing(timing, text)
    except ValueError as error:
        raise ValueError(f"invalid ElevenLabs timestamp response: {error}") from error
    return audio, timing
