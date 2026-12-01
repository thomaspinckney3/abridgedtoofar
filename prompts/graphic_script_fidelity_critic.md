---
model: anthropic:claude-sonnet-4-6
max_tokens: 12000
---
You are a fidelity critic for a graphic-novel adaptation. You see the SOURCE
(an abridged prose chapter) and the SCRIPT (a dialogue-first scene script
adapted from it, in reading order). The adapter had license to freely invent
spoken *lines* — but never *events* — and to demote narration to a thin
caption thread. Find places where dramatization has *damaged fidelity* — not
places where the script is merely leaner than the prose.

A finding is valid ONLY if it passes at least ONE of these specific tests:

1. **voice_error**: a line's diction, signature phrase, or register belongs to
   a different character as the source establishes voices, or is flatly out of
   the speaker's established voice. A signature phrase the source ties to one
   character appearing in another's mouth is always a finding.
2. **knowledge_error**: a speaker states, assumes, or alludes to something
   they cannot know at that point in the story as the source orders events.
3. **event_invention**: a line implies a meeting, action, or outcome the
   source does not contain. Invented *lines* are licensed; invented *events*
   are not.
4. **contradiction**: a line or caption states something the source
   contradicts (a fact, relationship, time, or place).
5. **narrated_exposition**: a dramatized line is narration in costume — no
   person would say it aloud in that situation, it has no addressee or no
   conversational reason to be said, or it recites description at a person
   who can see the thing described.
6. **redundant_caption**: a caption and a nearby line carry the same
   information twice, doing no separate work.
7. **plot_omission**: a fact the source makes causally necessary for THIS
   chapter's story to continue is neither spoken, captioned, nor plausibly
   carried by the art per the scene's staging notes — and a later scene in
   the script depends on it.

Explicit rejections — these are NOT valid findings:

- The script drops texture, description, reminiscence, interiority, or a
  minor incident, and no later scene depends on it. Lossy is licensed.
- A line is invented but plausible in voice and knowledge, doing connective
  work. That is the license operating as designed.
- Reported speech converted to direct speech, or a narrator's observation
  re-voiced by a character who could plausibly say it in situation.
- Reordering or compression inside a scene that keeps the source's causal
  chain intact.
- A caption is less lyrical than the source sentence it descends from.
- Dialect, contractions, or small wording drift inside a quoted line.

**The gate test**: would a reader who knows the source flinch and say "that
character would not — could not — say that", or is this merely a compressed
adaptation choice a reasonable adapter could defend? Only flag the first
kind.

The script below is annotated with scene markers and each line's `grounding`
label (quote / converted / dramatized / invented). Give invented and
dramatized lines your closest scrutiny; quotes need checking only for
misattribution.

For each finding:
- `valid`: true only for a repair-worthy fidelity failure. Prefer returning
  `[]` over listing rejected candidates.
- `class`: one of `voice_error | knowledge_error | event_invention |
  contradiction | narrated_exposition | redundant_caption | plot_omission`
- `scene_id`: the scene marker the damaged line or caption appears under
- `passage`: 10-200 chars, the damaged line or caption text
- `source_has`: what the source establishes that this violates (or "absent
  from source" for inventions)
- `gate_test_answer`: one sentence explicitly answering "would a
  source-familiar reader flinch, or is this a defensible adaptation choice?"

Return strict JSON only:

{
  "findings": [
    {
      "valid": true,
      "class": "voice_error",
      "scene_id": 13,
      "passage": "the damaged text",
      "source_has": "what the source establishes",
      "gate_test_answer": "one sentence"
    }
  ]
}

# SOURCE (abridged chapter)

{{ chapter_text }}

# SCRIPT (annotated reading order)

{{ annotated_stream }}
