"""Temporal direction and measurements for sustained radio-play sounds."""
from __future__ import annotations

import re
from statistics import median


DIRECTIONS = {
    "rhythmic": "Separate contacts with natural spaces and slight variation. Establish the cadence immediately and carry it through the take.",
    "continuous": "Sustain the audible activity without unexplained dropouts. Let it end naturally.",
    "progressive": "Make the change in motion or distance audible. Establish the source early and complete the transition before the tail fade.",
    "composite": "Keep the component gestures distinct and in the stated order, each with its own attack.",
    "environmental": "Maintain a continuous diffuse texture with subtle variation and no conspicuous recurring events.",
}


def behavior(cue: dict) -> str:
    """Explicit direction wins. Infer older cues without changing their cache keys."""
    if "behavior" in cue:
        return cue["behavior"]
    if cue["kind"] == "ambience":
        return "environmental"
    gesture = cue.get("performance", {}).get("gesture", "")
    text = (gesture + " " + cue["prompt"]).lower()
    if re.search(r"\b(chairs?|furniture)\b", text) and re.search(r"\b(parcels?|packages?|papers?)\b", text):
        return "composite"
    # The main source takes precedence over secondary details like a ticking motor.
    for source in (gesture.lower(), cue["prompt"].lower()):
        if re.search(r"\b(engine|motor|train|car|taxicab|cab)\b", source):
            return "progressive"
        if re.search(r"\b(footsteps?|steps|heels?|walking|stairs|downstairs|pencil|typing|ticks?|whimpers?|yelps?|banknotes?)\b", source):
            return "rhythmic"
        if re.search(r"\b(breeze|wind|rain|surf|room tone|crowd murmur)\b", source):
            return "environmental"
    if re.search(r"\b(approach\w*|reced\w*|accelerat\w*|decelerat\w*)\b", text):
        return "progressive"
    return "continuous"


def _groups(windows, gap):
    groups = []
    for w in windows:
        if not groups or w.end - w.frames - groups[-1][-1].end > gap:
            groups.append([])
        groups[-1].append(w)
    return groups


def _start(group):
    return group[0].end - group[0].frames


def _length(group):
    return group[-1].end - _start(group)


def evaluate(cue, windows, lift, rate, target):
    """Measure the post-fade signal. A gap may separate contacts or break a sequence."""
    kind = behavior(cue)
    peak = max(w.level for w in windows)
    # A changing perspective and a diffuse bed have quieter edges than impacts.
    floor = peak - (20 if kind in ("progressive", "environmental") else 15)
    strong = [w for w in windows if w.level >= floor]
    gap = {"rhythmic": 0.8, "continuous": 0.15, "progressive": 0.3,
           "environmental": 0.5, "composite": 0.35}[kind]
    runs = _groups(strong, round(gap * rate))
    main = max(runs, key=_length)
    span = _length(main) / rate
    largest_gap = max((b.end - b.frames - a.end for a, b in zip(strong, strong[1:])), default=0)
    result = {"behavior": kind, "inferred": "behavior" not in cue,
              "span_seconds": round(_length(strong) / rate, 3),
              "sequence_seconds": round(span, 3), "largest_gap_seconds": round(largest_gap / rate, 3)}
    issues = []
    tolerance = min(0.15, target * 0.05)
    if kind == "composite":
        # A single waveform cannot establish which gesture the listener heard.
        issues.append("split distinct gestures across separate anchors")
        result["clusters"] = len(runs)
        result["needs_split"] = True
        return result, issues

    if kind == "rhythmic":
        # Merge brief double hits (e.g. heel and toe) before assessing cadence.
        contacts = _groups(main, round(0.15 * rate))
        intervals = [(_start(b) - _start(a)) / rate for a, b in zip(contacts, contacts[1:])]
        clear = [g for g in contacts if any(w.level + lift >= w.required - 0.001 for w in g)]
        result.update(contact_groups=len(contacts), clear_groups=len(clear),
                      median_interval_seconds=round(median(intervals), 3) if intervals else None)
        if len(contacts) < 2:
            issues.append("too few distinct contacts")
        overlap = [w.level + lift - w.speech_db for w in main if w.speech_db > -42]
        exposed = sum(w.frames for w in main if w.level + lift >= w.required - 0.001)
        faint = (overlap and median(overlap) < -18 and exposed * 4 < sum(w.frames for w in main))
        if (not clear or len(clear) * 4 < len(contacts) or faint
                or _start(clear[0]) - _start(main) > _length(main) / 2):
            result["masked"] = True
            issues.append("contacts masked or only clear late")
    elif kind == "progressive":
        thirds = [main[i * len(main) // 3:(i + 1) * len(main) // 3] for i in range(3)]
        if all(thirds):
            levels = [median(w.level for w in part) for part in thirds]
            result["level_change_db"] = round(levels[-1] - levels[0], 2)
            if max(levels) - min(levels) < 2:
                issues.append("check motion or stopping detail")
    elif kind == "environmental":
        # A bed can be much quieter than its occasional accents.
        present = sum(w.frames for w in windows if w.level + lift >= -60)
        result["coverage"] = round(present / windows[-1].end, 3)
        span = present / rate
        if result["coverage"] < 0.8:
            issues.append("check background continuity")
    else:
        result["coverage"] = round(sum(w.frames for w in strong) / windows[-1].end, 3)
    result["measured_seconds"] = round(span, 3)
    result["short"] = span + tolerance < target
    if result["short"]:
        issues.append(f"{kind} sequence shorter than preferred action")
    return result, issues
