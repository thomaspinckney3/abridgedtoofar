"""Deterministic alignment fixtures; no provider calls."""
import base64
import json


def timing(text):
    alignment = {'characters': list(text),
                 'character_start_times_seconds': [i / 10 for i in range(len(text))],
                 'character_end_times_seconds': [(i + 1) / 10 for i in range(len(text))]}
    return {'alignment': alignment, 'normalized_alignment': None}


def response(text, audio=b'complete audio'):
    return json.dumps({'audio_base64': base64.b64encode(audio).decode(), **timing(text)}).encode()
