---
model: anthropic:claude-sonnet-5-5
max_tokens: 6144
system: |
  You revise the sound design of an existing radio play script. Use the
  supplied chapter and scenes as literary data. Return one complete JSON
  object containing only the revised sound effects.
---

{% if levels_only %}
Revise the mix levels of the existing cues using the numbered source paragraphs
and the scene setting. Decide how forceful and close each sound should be, and
whether it needs to register clearly under speech. Keep each cue's asset,
duration, anchors, fades and other settings fixed.

{{ sound_cue_instructions }}

Return one JSON object in this shape:

```json
{
  "chapter_id": "{{ chapter_id }}",
  "scenes": [{"id": "scene_id", "sound_effects": [{"id": "cue_id", "gain_db": -12, "foreground": true}]}]
}
```

Return every scene and cue ID once in the supplied order. A spot or action
must return a boolean for `foreground`. An ambience cue returns only `id`
and `gain_db`. A scene without effects has an empty list.
{% else %}
Review the supplied scenes against the numbered source paragraphs. Their scene
boundaries, beats, spoken text, cast and directions are fixed. Return scenes
in the supplied order.

If `action_targets` is nonempty, it maps cue IDs to binding minimum playback
times in seconds. For each supplied scene, return only the listed action cues
in their original order. Keep their IDs and choose an anchor span and a source
length that realize each target against the recorded dialogue. Use an earlier
source-supported anchor and a clean boundary hold when the current span is
too short. Give each target cue an explicit `min_playback_seconds` at least as
large as the requested time. For a new nonlooping asset, describe audible
activity throughout the needed span and request only the length needed to
cover it, including the fade. Preserve all other sound effects by omitting them
from your response.

If `action_targets` is empty, return a full replacement sound-effect list for
each supplied scene. Apply the following general review to the cues you return.
Look for source-described sounds absent from the current plan. Reassess what
each existing ambience cue adds and whether its ingredients belong throughout
the span. Drop a bed when the scene already conveys what it was meant to add.

Reclassify each existing cue using the source action and the current sound-design
rules. A cue originally scripted as a spot becomes an action when it represents
motion or activity that continues over time. Choose its end anchor where the
listener should stop hearing that activity. Review the resulting spot cues one
more time for ongoing actions that need a span and a fade.

Give each action an explicit `min_playback_seconds` that suits the pace and
duration of the activity. For cues without a binding target, use a shorter
target when the action really ends quickly or the next line changes what the
listener should hear.

When `recorded_dialogue` is present, its beat rows are
`[beat_id, start_seconds, end_seconds]` on the scene's recorded dialogue
timeline. Scripted pauses are `[position_seconds, duration_seconds]` on the
same timeline and include planned speech pacing. Use these measurements when
choosing anchors.
`recorded_action_checks` gives the current cues' scheduled window, playable
time, target, and source clip length. Address short playback by adjusting the
anchors within the supported action, using an allowed hold, or choosing a
source that lasts long enough. An earlier anchor should mark when the action
begins or becomes audible. A hold can add up to two seconds before a whole
beat starts or at the end of a scene, where speech will stay clear. End the
effect before speech moves on from the action. If a nonlooping asset must
cover the whole window, request enough audio for the measured span and fade.

Consider clip reuse after deciding the cue's role, timing, and mix. Preserve the
ID for a retained sound. Reassess each returned cue's fader and foreground
marking against the text, including cues that can reuse their existing asset.
Keep the prompt, asset duration, loop setting, and
prompt influence when the existing asset can serve the revised cue. Update the
generation settings when the activity requires a different performance or asset
length. Give new effects new IDs that are unique across the chapter and distinct
from the current direction IDs.

{{ sound_cue_instructions }}

Return exactly this JSON shape, with each input scene represented once:

```json
{
  "chapter_id": "{{ chapter_id }}",
  "scenes": [{"id": "scene_id", "sound_effects": []}]
}
```

Each entry in a nonempty `sound_effects` list has `id`, `kind`, `basis`,
`source_paragraphs`, `prompt`, `duration_seconds`, `prompt_influence`, `loop`,
`start`, `end`, and `mix` as specified above.
Every `action` also has `min_playback_seconds`. Use only these fields.
{% endif %}

## Input

{{ chapter_payload }}
