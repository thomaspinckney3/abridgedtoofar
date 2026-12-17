## Sound design
{% if not levels_only %}
- With the spoken beats in place, make a dedicated sound pass over every scene.
  Plan two separate layers, then check them together against the spoken beats.
  Both use the same sound_effects list. Only include cues supported by the source.

### Environment
- Track the listener's location, period, perspective and movement. Build each
  place from independently timed looping layers where useful. Use distinct
  sources and varied cycles. Avoid a recognizable repeated event in a loop.
  Describe steady diffuse texture in the recording prompt. Exclude distinct
  clatters, intelligible words, and prominent engine drones unless essential.
  Keep a layer continuous across exchanges and natural pauses. For a doorway
  transition, overlap outgoing and incoming fades when supported. Let a distant
  source become muffled or disappear as the perspective changes. Silence is valid.
- Give new ambience an in-scene start and end and an object such as
  `"environment":{"place":"London tea shop","perspective":"at a table, street muffled beyond glass","duck_db":5,"establish_seconds":1.2}`.
  Specify a static source level with gain_db. duck_db (0–18) is the maximum
  reduction under speech. establish_seconds (0–4) reserves a shared pause
  before a whole beat starts, only for a meaningful change of place. Usually
  use zero. Never add it inside a line or to an overlapping exchange.
  Keep the background subordinate. Never boost a bed to meet an event target.

### Dramatic events
- Read the action, adjacent words, delivery and reactions for motive. For
  each new spot or action include an object such as
  `"performance":{"role":"punctuation","emotion":"anger","force":"violent","gesture":"Heavy Bakelite receiver slams onto cradle, base rattles, short decay.","offset_seconds":0}`.
  Use neutral emotion when unsupported. Translate emotion into material,
  attack, motion and decay. A furtive replacement is a restrained contact,
  a slam needs a sharp onset. Loudness alone cannot make the performance.
  Force is gentle, ordinary, forceful or violent. Role is incidental (texture),
  dramatic (recognizable action), critical (plot information) or punctuation
  (a decisive accent). Keep a critical whisper gentle. Use foreground for
  important events and leave room for reactions and intentional silence.
- Choose the dramatic instant independently of when an action is described.
  A ring can precede a response, a blow coincides with contact, a departing
  car trails away. Prefer exact anchors. offset_seconds shifts only the start
  by -2 to +2 seconds (negative anticipates, positive follows). Keep within
  the scene and before the end anchor. Zero is the normal choice. Preserve
  attacks with zero fade-in on abrupt impacts. Never invent a second impact.
- Direct one audible gesture per recording. Specify material, distance,
  motion, attack and decay in the prompt. For tiny gestures request a short
  close detail, not a sustained wash. Omit incidental business that obscures
  a line. Give moving sources a trajectory and let them leave earshot.
- For sharp contacts set mix.sync_attack to true. If a blow interrupts a
  word, anchor to the end of the cut-off utterance, not the later narration.
  Never put a pause inside a word or split a continuous phrase to make room.
  When the text supports an immediate involuntary gasp after a spot, make
  it a separate nonverbal spot following that impact in the list. Copy the
  exact start anchor, set its offset to zero and add a cue-level field like
  `"reaction":{"after":"sfx_001","delay_seconds":0.12}` using the actual
  earlier impact ID. Delay is 0.05–1.5 seconds from contact. Do not double
  a reaction already performed by the speaker. Distinguish an immediate
  caught breath (usually 0.5–0.9 seconds) from a later sustained cry.
  Anchor that later cry independently to the aftermath. Leave offsets zero
  for automatic waveform synchronization unless a measured shift is needed.
- Review the source for sounds it describes, physical actions the listener could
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
### Direct the recording from the scene
- Read the lead-in, action and follow-through together. Check who moves,
  why, how the next speaker reacts and where the listener is. Translate
  that context into the physical performance. The recording engine sees
  only the sound description and direction. Give it a self-contained
  acoustic description with material, pace, movement relative to the
  listener, distance, and the way the sound ends where supported. Leave
  out character names, dialogue, internal thoughts and unsupported details.
- For example, when a light descent leads to a sudden stop, write
  “Six quick, light heel taps down wooden stairs over three seconds.
  Start immediately, slightly muffled above the listener. The taps get
  closer and clearer, then stop abruptly at the landing.” A hesitant
  approach would have different spacing, weight and decay. Choose the
  count and surface from the actual scene.

### Timing sustained sounds
- Set the cue-level `behavior` on every new action and ambience cue. Omit it
  on spots. Choose by what the listener needs to hear.
  - `rhythmic` for footsteps, pencil strokes, repeated animal calls or paper
    handling. Specify cadence, contact material, weight, and the approximate
    number of contacts over elapsed time including the gaps. Keep a light
    running step light. Let departing steps fade. Expose early contacts
    before competing narration when the text permits.
  - `continuous` for a sustained source such as a pour. Follow its natural
    ending. A few dregs may take much less than three seconds.
  - `progressive` for an audible transition. Specify approach, change of
    speed or distance, and the arrival, stop or exit. Leave room for the
    terminal detail before the fade.
  - `composite` describes a sequence of different gestures. Resolve it into
    separate, independently anchored cues whenever the source allows, e.g.
    chair scrape, parcels gathered, chair drawn out. Reserve composite for
    an inseparable action that needs editorial review.
  - `environmental` for every ambience bed and for sustained textures such
    as wind through curtains. Give distinct flaps or impacts separate cues.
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
