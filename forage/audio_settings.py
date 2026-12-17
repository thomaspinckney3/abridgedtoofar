"""Shared narration configuration for the standalone CLI and production runner."""
from __future__ import annotations

import json
import os

DEFAULT_MODEL = "eleven_multilingual_v2"
DEFAULT_OUTPUT_FORMAT = "mp3_44100_128"
DEFAULT_MAX_CHARS = 9000
DEFAULT_CONTEXT_CHARS = 1200

# Known provider limits; unknown/custom models use the configured chunk cap.
MODEL_LIMITS = {
    "eleven_multilingual_v2": 10000, "eleven_multilingual_v1": 10000,
    "eleven_v3": 5000, "eleven_v4": 10000,
    "eleven_flash_v2": 30000, "eleven_turbo_v2": 30000,
    "eleven_flash_v2_5": 40000, "eleven_turbo_v2_5": 40000,
}


def resolve_audio_settings(metadata: dict, overrides: dict | None = None) -> dict:
    """CLI overrides > metadata > environment defaults; None means unspecified."""
    audio = metadata.get("audiobook")
    if audio is None:
        audio = {}
    if not isinstance(audio, dict):
        raise ValueError("metadata field 'audiobook' must be an object")
    explicit = {k: v for k, v in (overrides or {}).items() if v is not None}
    if ("model_id" not in explicit and audio.get("model") is not None
            and audio.get("model_id") is not None and audio["model"] != audio["model_id"]):
        raise ValueError("audiobook.model and audiobook.model_id disagree; use model_id")

    def choose(key, default):
        if key in explicit:
            return explicit[key]
        return audio[key] if audio.get(key) is not None else default

    model = choose("model_id", audio.get("model") or os.environ.get("FORAGE_AUDIOBOOK_MODEL") or DEFAULT_MODEL)
    if not isinstance(model, str) or not model.strip():
        raise ValueError("audiobook.model_id must be a nonempty string")
    default_max = min(DEFAULT_MAX_CHARS, MODEL_LIMITS.get(model, DEFAULT_MAX_CHARS))
    if "max_chars" not in explicit and audio.get("max_chars") is None and os.environ.get("FORAGE_AUDIOBOOK_MAX_CHARS") is not None:
        try:
            default_max = int(os.environ["FORAGE_AUDIOBOOK_MAX_CHARS"])
        except ValueError:
            raise ValueError("FORAGE_AUDIOBOOK_MAX_CHARS must be an integer") from None
    voice_settings = {"use_speaker_boost": True}
    for values in (audio.get("voice_settings"), explicit.get("voice_settings")):
        if values is not None:
            if not isinstance(values, dict):
                raise ValueError("audiobook.voice_settings must be an object")
            voice_settings.update(values)
    settings = {
        "voice_id": choose("voice_id", None),
        "model_id": model,
        "output_format": choose("output_format", os.environ.get("FORAGE_AUDIOBOOK_OUTPUT_FORMAT") or DEFAULT_OUTPUT_FORMAT),
        "max_chars": choose("max_chars", default_max),
        "context_chars": choose("context_chars", DEFAULT_CONTEXT_CHARS),
        "voice_settings": voice_settings,
        "seed": choose("seed", None),
        "language_code": choose("language_code", None),
        "apply_text_normalization": choose("apply_text_normalization", "auto"),
        "enable_logging": choose("enable_logging", True),
        "stitch": choose("stitch", model != "eleven_v3"),
        "combine": choose("combine", True),
    }
    validate_audio_settings(settings)
    return settings


def validate_audio_settings(settings: dict) -> None:
    for key in ("model_id", "output_format"):
        if not isinstance(settings[key], str) or not settings[key].strip():
            raise ValueError(f"audiobook.{key} must be a nonempty string")
    for key in ("voice_id", "language_code"):
        value = settings.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f"audiobook.{key} must be a nonempty string")
    for key, minimum in (("max_chars", 1000), ("context_chars", 0)):
        value = settings[key]
        if type(value) is not int or value < minimum:
            raise ValueError(f"audiobook.{key} must be an integer >= {minimum}")
    cap = MODEL_LIMITS.get(settings["model_id"])
    if cap and settings["max_chars"] > cap:
        raise ValueError(f"{settings['model_id']} allows at most {cap} characters per request")
    for key in ("enable_logging", "stitch", "combine"):
        if type(settings[key]) is not bool:
            raise ValueError(f"audiobook.{key} must be true or false")
    if settings["model_id"] == "eleven_v3" and settings["stitch"]:
        raise ValueError("eleven_v3 does not support stitching; use --no-stitch")
    seed = settings.get("seed")
    if seed is not None and (type(seed) is not int or not 0 <= seed <= 4294967295):
        raise ValueError("audiobook.seed must be an integer from 0 to 4294967295")
    if settings["apply_text_normalization"] not in (None, "auto", "on", "off"):
        raise ValueError("text normalization must be auto, on or off")
    if settings.get("voice_settings") is not None and not isinstance(settings["voice_settings"], dict):
        raise ValueError("audiobook.voice_settings must be an object")
    try:
        json.dumps(settings.get("voice_settings"), allow_nan=False)
    except (ValueError, TypeError):
        raise ValueError("audiobook.voice_settings must contain finite JSON values") from None
