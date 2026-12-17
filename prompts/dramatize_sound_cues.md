## Sound design
{% if not levels_only %}
- With the spoken beats in place, make a dedicated sound pass over every scene.
  Review the source for sounds it describes, physical actions the listener could
  plausibly hear, and changes in the acoustic setting.
- Cue each distinct sound that helps the listener follow an action, register an
  interruption, locate a transition, or feel a significant physical moment.
  An action can have both narration and an effect when the sound adds timing,
  emphasis, or texture. Use `spot` for a discrete event and `action` for an
  activity that continues across a stretch of the scene.
- Follow each consequential action into its immediate aftermath. Check the
  source for distinct sounds caused by the event, including nonverbal voices
  and indistinct group reactions. Cue each significant sound the listener
  would otherwise only hear described. Give the event and its reactions their
  own timing so the listener can follow the sequence. When an event cuts off
  a line, put the effect where the line is cut off.
- An `action` has start and end anchors tied to when the action is relevant.
  Let the listener hear the activity long enough to recognize it, generally
  at least three seconds when the narration supports that span. Fade out as
  the subject moves on. When the dialogue presents the result of an activity,
  end the sound at the start of that dialogue so the activity is heard first.
  A `min_playback_seconds` target can let the mixer add up to two seconds at
  a clean boundary before the next beat or at the end of a scene. When the
  action is brief or the next line should follow immediately, choose a shorter
  target that fits inside the action's anchored span.
- Give each `ambience` cue a listening purpose. Identify what makes the
  sound and what supports hearing it from the current listening position.
  A setting or mood alone is insufficient evidence for a bed. Let dialogue
  and timed cues carry a quiet setting. Omit generic air, hiss, or other
  background texture that only fills silence. Performed dialogue already
  supplies the sound of those characters speaking. Use background voices
  only when the source supports a separate group audible across the cue's span.
- Build looping ambience from subtle, seamless textures that can plausibly
  continue across the full anchored span. Give distinct events their own timed
  cues. Keep the bed quiet and even beneath speech and through pauses
  while its source remains audible. When entering a new place,
  use a distinct transition cue if the source supports one, then keep only
  sounds that remain audible in the new setting. Anchor changes to changes
  in place or listening perspective. Let the outgoing ambience meet the
  incoming sound or end at the natural cut.
- Before finalizing the scene, check for meaningful audible moments that still
  lack a cue. Let the scene determine how many effects it needs. A scene where
  sound adds nothing has an empty `sound_effects` list. Keep speech intelligible
  and preserve concealed identities.
- Each cue has a unique lowercase `id`, `source_paragraphs` from its scene, and
  `basis` of `explicit` for an event directly described or `inferred` for an
  acoustic choice supported by the setting or action. Durations, levels and
  fades are production choices even when the underlying event is explicit.
- An anchor has exactly `beat_id`, `edge` (`start` or `end`), and `quote` (null
  for the whole beat, otherwise an exact, unique substring of that beat's spoken
  text). All anchors reference beats in the same scene. Use quoted phrases when
  an effect belongs inside a line. Leave absolute timing to the mixer.
- Sound `prompt` describes audible material and uses the scene's period and
  acoustics where established. Describe the force, pace, and material of the
  action so the asset has the right attack and texture. For a brief impact,
  describe the contact and its audible decay so it is recognizable in the
  mix. Exclude music and intelligible extra speech.
  `duration_seconds` is the generated asset length, 0.5–30 seconds.
  `prompt_influence` is 0–1. A spot uses `loop: false`, a `start` anchor and
  `end: null`. An action uses a later `end` anchor. Generate a complete asset
  for a nonrepeating action, or use `loop: true` for a repeatable motion with
  natural variation. Ambience uses `loop: true` and a later `end` anchor where
  the listening perspective changes or the scene ends.
{% endif %}
- `mix.gain_db` is a number from -60 to 0.
  The mixer calibrates each asset before applying gain. Set the fader from
  how forcefully the text describes the action, the materials involved, and
  how close it is to the listener. As starting ranges, use -2 to -6 dB for
  forceful nearby effects, -7 to -11 dB for ordinary nearby effects, and
  -12 to -18 dB for gentle effects. Lower the gain for distance or obstruction.
  Compare cues at a similar distance so the listener can hear the difference
  between forceful and gentle actions. Start around -12 to -16 dB for sustained
  room tone.
- For a spot or action whose own sound should register clearly, add
  `"foreground": true` to its `mix`, including quiet sounds the listener needs
  to catch.
{% if not levels_only %}
- Set `mix.fade_in_seconds` and `mix.fade_out_seconds` to nonnegative
  values with a combined duration within the generated asset duration. Use
  zero fade-in when an abrupt sound needs its immediate attack.
  An action cue has a positive fade-out, typically 0.3–0.8 seconds.
  Keep cues and pauses out of spoken text.
- Give a foreground cue a precise phrase anchor when the sound must coincide
  with the words. When the source supports it, let a brief foreground sound
  register at a pause or beat boundary before speech describes it. Use the
  recorded timing when available to choose that moment. The mixer uses the
  actual audio at the anchor and can make room before narration when needed.
{% endif %}
