"""Audition alternate performances against a verified chapter preview."""
from __future__ import annotations

from contextlib import nullcontext
from copy import deepcopy
import json
from pathlib import Path
import re
import shutil
import tempfile

from . import dramatize as drama, radio_play_audio as audio, radio_play_mix as mix
from .sound_behavior import behavior
from .production_state import _atomic_bytes, atomic_json, book_lock, confined_path, digest, sha256_file


def _action_direction(cue, temporal):
    kind = behavior(cue)
    if kind == "rhythmic":
        seconds = cue.get("min_playback_seconds", mix._DEFAULT_ACTION_MIN_SECONDS)
        # Use the performance's own cadence where it can be measured.
        interval = temporal.get("median_interval_seconds")
        if interval and temporal.get("contact_groups", 0) >= 3:
            count = max(3, round(seconds / interval))
            return f"About {count} separate contacts over {seconds:g} seconds, with audible space between them."
        return f"Several distinct contacts across {seconds:g} seconds, starting promptly."
    if kind == "progressive":
        seconds = cue.get("min_playback_seconds", mix._DEFAULT_ACTION_MIN_SECONDS)
        return f"Fit the entire movement into {seconds:g} seconds, including the final transition."
    if kind == "environmental":
        return "Keep the underlying texture audible between soft, irregular variations."
    return "Begin promptly, avoid dropouts, and release naturally at the end."


def _direct_action(take):
    take["behavior"] = behavior(take)
    # Older retries imposed a steady rhythm on every source.
    take["prompt"] = take["prompt"].removeprefix(
        "Continuous location Foley, clear even rhythm across the entire take. ")
    take["prompt"] = take["prompt"].removesuffix(
        " Start immediately. Maintain the physical activity across the recording with natural variations, even level and no isolated loud peaks.")


def _variants(cue, event, competing):
    """Keep blocking and perspective fixed. Direct the recording, not the fader."""
    if "recording_sha256" in cue:
        return []
    performance = cue.get("performance", {})
    role = performance.get("role")
    check = event.get("audibility", {})
    bed = cue["kind"] == "ambience"
    reaction = cue.get("reaction")
    span = event["end_seconds"] - event["start_seconds"]
    if bed:
        if span < 2 * cue["duration_seconds"] and not event["environment"]["issues"]:
            return []
        directions = ["Long, diffuse, internally varied surroundings. No isolated foreground sounds or rhythmic pulses."]
    elif reaction:
        directions = ["One immediate reflex, very close, sudden intake of breath and a tiny release.",
                      "A stifled involuntary reaction, catching briefly in the throat, then silence."]
    elif cue["kind"] == "action":
        if not (competing or check["issues"] or role == "critical"):
            return []
        temporal = event["temporal"]
        if temporal.get("needs_split"):
            return []  # Separate gestures need new script anchors, not another combined asset.
        if temporal.get("masked") and not temporal["short"] and not competing:
            return []  # Reposition this cue in the design pass before spending on a retake.
        directions = [_action_direction(cue, temporal)]
    elif role in ("punctuation", "critical") or competing or check["issues"]:
        directions = ["Crisp and decisive, direct onset with a short natural decay. Isolate the gesture.",
                      "Emphasize the physical weight and texture, fast attack, realistic resonance. No added events."]
    elif role == "dramatic" and performance.get("force") == "gentle":
        directions = ["Intimate close detail, very brief dry contacts with quiet between them, no sustained noise."]
    else:
        return []
    variants = []
    for index, direction in enumerate(directions):
        take = deepcopy(cue)
        take["prompt_influence"] = (0.65, 0.82)[index]
        if cue["kind"] == "action":
            _direct_action(take)
        if bed:
            take["behavior"] = "environmental"
            take["duration_seconds"] = 30
        elif reaction:
            # A sustained cry is a different event from the immediate reflex.
            text = cue["prompt"]
            if re.search(r"\b(wail|scream|shriek|cry|gasp|sob)\w*\b", text, re.I):
                voice = re.search(r"\b(woman|man|girl|boy|child|female|male)\b", text, re.I)
                who = voice[0] if voice else "person"
                take["prompt"] = f"One {who}, a single startled gasp of {performance.get('emotion', 'surprise')}. No words, scream, impact or music."
                if "performance" in take:
                    take["performance"].update(gesture=direction, force="ordinary")
                take["duration_seconds"] = (0.7, 0.9)[index]
                take["reaction"]["delay_seconds"] = (0.12, 0.16)[index]
                take["mix"].update(fade_in_seconds=0, fade_out_seconds=0.12)
        elif cue["kind"] == "action" and not cue["loop"]:
            minimum = max(cue.get("min_playback_seconds", 0.5), sum(take["mix"][k] for k in ("fade_in_seconds", "fade_out_seconds")))
            take["duration_seconds"] = min(30, max(minimum, round(span + 0.15, 2)))
        elif role == "dramatic" and performance.get("force") == "gentle":
            take["duration_seconds"] = min(cue["duration_seconds"], 0.85)
            take["mix"].update(fade_in_seconds=0, fade_out_seconds=0.1, sync_attack=True)
        if competing:
            take["mix"]["gain_db"] = max(-60, cue["mix"]["gain_db"] - 3)
        description = take["prompt"][:3700].rstrip()
        take["prompt"] = description + (" " if description.endswith((".", "!", "?")) else ". ") + direction
        variants.append(take)
    return variants


def _inputs(book, chapter_id):
    artifact = drama.load_current_script(book, chapter_id)
    drama._preview_feedback(book, chapter_id, artifact)
    root = book.work_dir / "radio_play/audio"
    preview = json.loads((root / f"previews/{chapter_id}.json").read_text())
    plan = json.loads((root / f"chapters/{chapter_id}.json").read_text())
    if preview.get("version") != mix._VERSION:
        raise ValueError("rerender radio-play-mix --preview before auditioning takes")
    return artifact, preview, plan


def _candidates(script, preview):
    result = {}
    for scene, rendered in zip(script["scenes"], preview["scenes"], strict=True):
        conflicts = {key for span in rendered["speech_competition"] for key in span["cue_ids"]}
        events = {e["cue_id"]: e for e in rendered["effects"]}
        for cue in scene["sound_effects"]:
            key = cue["id"]
            variants = _variants(cue, events[key], key in conflicts)
            if variants:
                result[key] = variants
    return result


def _extend_bed(book, original, alternate, cue, scratch, ffmpeg):
    """Crossfade the two textures at both joins, including the eventual loop seam."""
    first, _ = mix._asset(book, original)
    second, _ = mix._asset(book, alternate)
    path = scratch / f"{cue['id']}.mp3"
    # Move the seam to the middle of the new recording, away from either join.
    filters = ("[1:a]asplit[head][tail];[head]atrim=end=15[h];"
               "[tail]atrim=start=15,asetpts=PTS-STARTPTS[t];"
               "[t][0:a]acrossfade=d=1:c1=qsin:c2=qsin[pair];"
               "[pair][h]acrossfade=d=1:c1=qsin:c2=qsin")
    mix._run(ffmpeg, "-i", first, "-i", second, "-filter_complex", filters, "-b:a", "192k", path)
    key = sha256_file(path)
    target = confined_path(book.work_dir, f"radio_play/audio/foley/{key}.mp3")
    _atomic_bytes(target, path.read_bytes())
    cue.update(recording_sha256=key, duration_seconds=original["request"]["body"]["duration_seconds"] + 28)
    item = {"cue_id": cue["id"], "request": {"url": "local:foley", "body": {"sha256": key}, "params": {}}}
    audio._prepare_clips(book, [item], None, False)
    return item


def _score(cue, event, scene):
    """Relative utility within a cue. This is not a semantic listening score."""
    risk = sum(p["end_seconds"] - p["start_seconds"] for p in scene["speech_competition"]
               if cue["id"] in p["cue_ids"])
    if cue["kind"] == "ambience":
        env = event["environment"]
        loss = 3 * len(env["issues"]) + env["loop_cycles"] + env["max_accent_cut_db"] / 4
        return round(-loss - 10 * risk, 3)
    a = event["audibility"]
    active = a["active_seconds"]
    score = 3 * a["above_target_seconds"] / max(active, 0.05) - 15 * risk
    score -= 2 * len(a["issues"]) + min(4, max(0, -a["clearance_db"]) / 6)
    if cue["kind"] == "action":
        target = event["action_timing"]["preferred_minimum_seconds"]
        temporal = event["temporal"]
        if not temporal.get("needs_split"):
            score += 5 * min(1, temporal["measured_seconds"] / target)
        if temporal["behavior"] == "rhythmic":
            score += 2 * temporal["clear_groups"] / temporal["contact_groups"]
        if event["action_timing"]["short_playback"]:
            score -= 10
    else:
        score -= 4 * a["onset_seconds"]
        if cue.get("reaction"):
            score -= 5 * max(0, active - 0.65) + 2 * max(0, cue["duration_seconds"] - 1)
        if cue.get("performance", {}).get("role") == "punctuation":
            score += min(2, (event["source_peak_dbfs"] - event["source_rms_dbfs"]) / 10)
        if cue.get("performance", {}).get("force") == "gentle":
            score -= max(0, active - 0.8)
    return round(score, 3)


def _audition(book, scene, assets, baseline, variants, prepared, scratch, breaks, ffmpeg):
    """Render competing takes together, so they hear the same dialogue and surroundings."""
    choices = {}
    originals = {item["cue_id"]: item for item in assets["effects"]}
    for cue in scene["sound_effects"]:
        key = cue["id"]
        if key not in variants:
            continue
        choices[key] = [(cue, originals[key])]
        for take, item in zip(variants[key], prepared[key], strict=True):
            if cue["kind"] == "ambience" and cue["duration_seconds"] >= 5:
                item = _extend_bed(book, originals[key], item, take, scratch, ffmpeg)
            choices[key].append((take, item))
    if not choices:
        return {}
    scores = {key: [] for key in choices}
    for index in range(max(map(len, choices.values()))):
        selected = {key: options[min(index, len(options)-1)] for key, options in choices.items()}
        result = baseline
        if index:
            cues = [selected[c["id"]][0] if c["id"] in selected else c for c in scene["sound_effects"]]
            clips = [selected[c["cue_id"]][1] if c["cue_id"] in selected else c for c in assets["effects"]]
            result = mix._mix_scene(book, ffmpeg, {**scene, "sound_effects": cues}, {**assets, "effects": clips},
                                    scratch / f"take-{index}", scratch / f"take-{index}.wav", breaks)
        for event in result["effects"]:
            key = event["cue_id"]
            if key in choices and index < len(choices[key]):
                cue, item = selected[key]
                competes = any(key in span["cue_ids"] for span in result["speech_competition"])
                scores[key].append({"cue": cue, "audio_path": item["audio_path"],
                                    "competes_with_speech": competes,
                                    "score": _score(cue, event, result), "measurements": event})
    return scores


def _render_choices(book, chapter_id, artifact, preview, plan, variants, prepared):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("FFmpeg is required for auditions")
    script = artifact["script"]
    breaks = mix._section_break_beats(script, drama._read_dramatic_source(book, chapter_id).paragraphs)
    results = {}
    for scene, assets, baseline in zip(script["scenes"], plan["scenes"], preview["scenes"], strict=True):
        with tempfile.TemporaryDirectory(prefix="forage-audition-") as folder:
            results.update(_audition(book, scene, assets, baseline, variants, prepared, Path(folder), breaks, ffmpeg))
    return results


def _retry(scores, preview, redirects):
    """Retake unresolved weak activity; audition a quieter original for masking."""
    risks = {key for scene in preview["scenes"] for span in scene["speech_competition"] for key in span["cue_ids"]}
    again = {}
    for key, options in scores.items():
        cue = deepcopy(options[0]["cue"])
        if key in risks and cue["kind"] != "ambience":
            quieter = deepcopy(cue)
            quieter["mix"].update(gain_db=max(-60, cue["mix"]["gain_db"] - 5), foreground=False)
            again[key] = [quieter]
        if key in redirects:
            cue["prompt"] = redirects[key]
            if "performance" in cue:
                cue["performance"]["gesture"] = redirects[key][:240]
        elif cue["kind"] == "action":
            best = max(options, key=lambda x: x["score"])
            m = best["measurements"]
            temporal = m["temporal"]
            if not temporal.get("short"):
                continue
            _direct_action(cue)
            cue["prompt"] = _action_direction(cue, temporal) + " " + cue["prompt"][:3600]
            cue["prompt_influence"] = 0.45
        else:
            continue
        again.setdefault(key, []).append(cue)
    return again


def _blocked_beats(scene, rendered):
    """Only retry important cut-ins where there is no gap and speech masks the attack."""
    events = {e["cue_id"]: e for e in rendered["effects"]}
    blocked = set()
    for cue in scene["sound_effects"]:
        event = events[cue["id"]]
        if (cue["kind"] != "spot" or cue.get("reaction") or mix._offset(cue)
                or cue.get("performance", {}).get("role") not in ("critical", "punctuation")
                or "trimmed_lead_seconds" not in event or "sync_reason" in event):
            continue
        a = event["audibility"]
        if a["median_db_relative_to_speech"] is not None and a["above_target_seconds"] == 0:
            blocked.add(cue["start"]["beat_id"])
    return blocked


def _dialogue_retry(book, script, plan, preview, prepare, breaks):
    """Re-record only the provider clips containing unresolved interruption points."""
    decisions = []
    for scene, assets, baseline in zip(script["scenes"], plan["scenes"], preview["scenes"], strict=True):
        blocked = _blocked_beats(scene, baseline)
        if not blocked:
            continue
        clips = deepcopy(assets["dialogue"])
        changed = []
        for clip in clips:
            targets = {turn["beat_id"] for turn in clip["turns"]} & blocked
            if targets:
                clip["dialogue_take"] = clip.get("dialogue_take", 0) + 1
                changed.append(clip)
        prepare(changed)
        with tempfile.TemporaryDirectory(prefix="forage-dialogue-") as folder:
            path = Path(folder)
            candidate = mix._mix_scene(book, shutil.which("ffmpeg"), scene, {**assets, "dialogue": clips},
                                       path / "clips", path / "scene.wav", breaks)
        accepted = (not _blocked_beats(scene, candidate)
                    and len(candidate["speech_competition"]) <= len(baseline["speech_competition"])
                    and not any(e.get("action_timing", {}).get("short_playback") for e in candidate["effects"]))
        decisions.append({"scene": scene["id"], "beats": sorted(blocked), "accepted": accepted,
                          "clips": [clip["audio_path"] for clip in changed]})
        if accepted:
            assets["dialogue"] = clips
            for beat in scene["beats"]:
                if beat["id"] in blocked:
                    beat["dialogue_take"] = next(c["dialogue_take"] for c in changed
                                                 if any(t["beat_id"] == beat["id"] for t in c["turns"]))
            baseline.update(candidate)
    return decisions


def _choose(scores, picks):
    selected = {}
    for key, options in scores.items():
        # Prefer the existing take when measured differences are marginal.
        winner = max(range(len(options)), key=lambda i: options[i]["score"])
        if options[winner]["score"] < options[0]["score"] + 0.3:
            winner = 0
        if key in picks:
            winner = picks[key]
            if not 0 <= winner < len(options):
                raise ValueError(f"unknown take for {key}")
        selected[key] = winner
    return selected


def _apply(book, chapter_id, artifact, plan, scores, picks, expected):
    script = artifact["script"]
    selected = _choose(scores, picks)
    for scene, assets in zip(script["scenes"], plan["scenes"], strict=True):
        cues = scene["sound_effects"]
        for index, cue in enumerate(cues):
            key = cue["id"]
            if key in selected:
                cues[index] = scores[key][selected[key]]["cue"]
        assets["effects"] = [audio._effect_item(c) for c in cues]
        if audio._prepare_clips(book, assets["effects"], None, False)["planned"]:
            raise ValueError("selected recording is no longer cached")
    path = confined_path(book.work_dir, f"radio_play/chapters/{chapter_id}.json")
    if sha256_file(path) != expected:
        raise ValueError("script changed during audition")
    if json.loads(path.read_bytes())["script"] != script:
        updated = drama.revise_script(book, chapter_id, script, expected_sha256=expected,
                                      reason="Choose radio-play takes after in-scene auditions.", execute=False)
        plan["script_sha256"] = digest(updated)
        drama._commit_revision(book, path, path.with_suffix(".txt"), path.read_bytes(), updated, archive=True)
        atomic_json(confined_path(book.work_dir, f"radio_play/audio/chapters/{chapter_id}.json"), plan)
    return selected


def _protect_speech(book, chapter_id, rendered, output_hash):
    """Check the actual combination of winners, including cross-layer interactions."""
    if not any(s["speech_competition"] for s in rendered["scenes"]):
        return rendered, output_hash, []
    with book_lock(book):
        artifact, current, plan = _inputs(book, chapter_id)
        if current["manifest_sha256"] != output_hash:
            raise ValueError("manifest changed during final speech check")
        path = confined_path(book.work_dir, f"radio_play/chapters/{chapter_id}.json")
        adjustments = {}
        for scene, result in zip(artifact["script"]["scenes"], current["scenes"], strict=True):
            risks = {key for span in result["speech_competition"] for key in span["cue_ids"]}
            for cue in scene["sound_effects"]:
                if cue["id"] not in risks or "recording_sha256" in cue and cue["kind"] != "ambience":
                    continue
                revised = deepcopy(cue)
                if cue["kind"] == "ambience" and "environment" in cue:
                    env = revised["environment"]
                    env["duck_db"] = min(18, env["duck_db"] + 3)
                elif cue["kind"] == "action":
                    revised["mix"]["gain_db"] = max(-60, cue["mix"]["gain_db"] - 3)
                else:
                    continue
                adjustments[cue["id"]] = [{"cue": revised, "score": 0}]
        if not adjustments:
            return rendered, output_hash, []
        _apply(book, chapter_id, artifact, plan, adjustments, {}, sha256_file(path))
        output_hash = sha256_file(confined_path(book.work_dir, f"radio_play/audio/chapters/{chapter_id}.json"))
    return mix.mix_radio_play(book, chapter_id, preview=True), output_hash, list(adjustments)


def audition_takes(book, chapter_id, *, execute=False, client=None, redirects=None, picks=None,
                   dialogue=True):
    """One pass over a verified preview, with a targeted follow-up for unresolved cues."""
    redirects, picks = redirects or {}, picks or {}
    with book_lock(book) if execute else nullcontext():
        artifact, preview, plan = _inputs(book, chapter_id)
        script = artifact["script"]
        original = digest(artifact)
        expected = sha256_file(confined_path(book.work_dir, f"radio_play/chapters/{chapter_id}.json"))
        root = confined_path(book.work_dir, f"radio_play/audio/takes/{chapter_id}")
        latest = root / "latest.json"
        last = json.loads(latest.read_text()) if latest.exists() else {}
        current = (last.get("output_manifest") == preview["manifest_sha256"]
                   and last.get("mix_version") == preview["version"])
        if current and not redirects and not picks:
            if last["dialogue"] == dialogue:
                return {"status": "reused", "report": last["report"], "generated": 0, "credits": 0}
        # A new direction on a completed preview is a targeted pickup. Do
        # not regenerate already accepted performances in unrelated scenes.
        pickup = current and bool(redirects)
        variants = {} if pickup else _candidates(script, preview)
        cues = {c["id"]: c for s in script["scenes"] for c in s["sound_effects"]}
        for key, prompt in redirects.items():
            if key not in cues or "recording_sha256" in cues[key] or cues[key]["kind"] == "ambience":
                raise ValueError(f"direction needs a synthesized event cue: {key}")
            drama._text(prompt, "take direction", limit=3500)
            variants.setdefault(key, [])
        if any(type(i) is not int or i < 0 for i in picks.values()):
            raise ValueError("take indices must be nonnegative integers")
        if set(picks) - variants.keys():
            raise ValueError("take selection needs a cue in this audition")
        blocked = [beat for scene, rendered in zip(script["scenes"], preview["scenes"], strict=True)
                   for beat in sorted(_blocked_beats(scene, rendered))] if dialogue and not pickup else []
        prepared = {key: [audio._effect_item(v) for v in values] for key, values in variants.items()}
        items = [i for group in prepared.values() for i in group]
        counts = audio._prepare_clips(book, items, None, False)
        review = {event["cue_id"]: event["temporal"] for scene in preview["scenes"]
                  for event in scene["effects"] if event.get("temporal", {}).get("needs_split")
                  or event.get("temporal", {}).get("masked")}
        result = {"status": "planned", "cues": list(variants), "blocked_beats": blocked,
                  "design_review": review,
                  "first_pass_requests": counts["planned"], "redirects": list(redirects)}
        if not execute:
            return result
        if not shutil.which("ffmpeg"):
            raise ValueError("FFmpeg is required for auditions")
        run = root / digest([original, preview["manifest_sha256"], dialogue, redirects, picks])
        report = run / "report.json"
        ledger = run / "requests.json"
        costs = json.loads(ledger.read_text()) if ledger.exists() else {}
        result.update(generated=0, credits=0, unknown_cost=0, report=str(report))

        def prepare(batch):
            for item in batch:
                counts = audio._prepare_clips(book, [item], client, True)
                if counts["generated"]:
                    _, info = mix._asset(book, item)
                    value = info.get("character_cost")
                    cost = int(value) if str(value).isdigit() else None
                    costs[item["audio_path"]] = cost
                    atomic_json(ledger, costs)
                    result["generated"] += 1
                    result["credits"] += cost or 0
                    result["unknown_cost"] += int(cost is None)

        decisions = []
        if blocked:
            breaks = mix._section_break_beats(script, drama._read_dramatic_source(book, chapter_id).paragraphs)
            decisions = _dialogue_retry(book, script, plan, preview, prepare, breaks)
        prepare(items)
        scores = _render_choices(book, chapter_id, artifact, preview, plan, variants, prepared)
        retry = _retry(scores, preview, redirects)
        if retry:
            batch = {k: [audio._effect_item(v) for v in values] for k, values in retry.items()}
            prepare([i for group in batch.values() for i in group])
            extra = _render_choices(book, chapter_id, artifact, preview, plan, retry, batch)
            for key, options in extra.items():
                scores[key].extend(options[1:])
        if _inputs(book, chapter_id)[1]["manifest_sha256"] != preview["manifest_sha256"]:
            raise ValueError("preview changed during audition")
        selected = _choose(scores, picks)
        result.update(status="selected", selected=selected, dialogue_decisions=decisions)
        atomic_json(report, {**result, "input_script": original, "takes": scores, "requests": costs})
        _apply(book, chapter_id, artifact, plan, scores, picks, expected)
        output_hash = sha256_file(confined_path(book.work_dir, f"radio_play/audio/chapters/{chapter_id}.json"))
    rendered = mix.mix_radio_play(book, chapter_id, preview=True)
    rendered, output_hash, result["speech_adjustments"] = _protect_speech(book, chapter_id, rendered, output_hash)
    if rendered["manifest_sha256"] != output_hash:
        raise ValueError("manifest changed before rendering selected takes")
    result.update(preview=rendered["path"], speech_competition=sum(len(s["speech_competition"]) for s in rendered["scenes"]))
    atomic_json(report, {**result, "input_script": original, "takes": scores, "requests": costs})
    atomic_json(latest, {"output_manifest": output_hash, "mix_version": rendered["version"], "dialogue": dialogue, "report": str(report)})
    return result
