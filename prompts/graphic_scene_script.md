---
model: openai:gpt-5
max_tokens: 20000
system: You are a graphic novel adaptation writer. You turn prose chapters into dialogue-driven scene scripts and return strict machine-readable JSON only.
---
Adapt one prose chapter into a dialogue-first graphic novel scene script.

Book: {{ title }}
Author: {{ author }}
Downstream target: about {{ target_pages }} pages of {{ panels_per_page }} panels.
Aim for one scene per 1–2 pages: roughly 8–14 scenes.

This adaptation inverts the usual balance: **dialogue carries the story**.
Narration is demoted to a thin thread. In the finished book, most of the words
on the page must be spoken by characters, the way a real graphic novel reads.

License — free adaptation of *lines*, strict fidelity to *events*:

- You may freely invent spoken lines: convert reported speech to direct
  speech, dramatize facts the narrator states into lines a present character
  would plausibly say, and write connective lines with no traceable source
  sentence when the conversation needs them.
- You must not invent events, characters, meetings, or outcomes that the
  chapter does not contain, and you must not contradict anything it states.
- Every line must be in its speaker's established voice and consistent with
  their knowledge at that point in the story.
- Label every line's `grounding`: `quote` (verbatim or near-verbatim source
  quote), `converted` (reported/indirect speech made direct), `dramatized`
  (narrator's fact re-voiced by a character), or `invented` (connective line
  with no source sentence). Prefer quote over converted over dramatized over
  invented when the source offers the choice — invented lines are allowed,
  not preferred. For non-invented lines, cite the source phrase in
  `source_note`.

Narrator policy — thin voice thread:

- The narrator keeps a small budget of first-person captions: scene
  transitions (time, place) and a few signature lines of voice that the book
  is known by. Budget: at most {{ target_pages }} captions across the whole
  chapter, each under 160 characters.
- Everything else the narration used to carry must be either dramatized into
  dialogue, shown by the art (note it in `staging_notes`), or cut. Losing
  texture is acceptable; losing plot causality is not.
- Caption `purpose` is `transition` or `voice`.

What makes the dialogue *drive* the story — these are the rules that matter:

- Author each scene as one conversation with a shape: someone wants
  something, the exchange turns, the scene ends somewhere it did not start.
- Every line does work: a decision, demand, refusal, promise, threat,
  accusation, offer, revelation, or a question that forces an answer.
  Cut lines that only decorate mood the art will carry.
- Setup before payoff, always. A reader who knows nothing but what appears
  in this script, in order, must never meet an answer before its question or
  a reference before its referent.
- A fact the reader must have can only enter through a line or caption in
  this script — never assume the reader has read the novel.
- Keep most lines under 14 words and every line under {{ max_line_words }};
  break long thoughts into exchange turns instead.
- Two or three speakers per scene beat; a line's speaker must be listed in
  the scene's `present`.

Style and character reference (carry names and voices from here):
{{ reference_json }}

Chapter text:
{{ chapter_text }}

Return strict JSON only, with this exact shape:

{
  "scenes": [
    {
      "scene_id": 1,
      "location": "short setting",
      "time": "when, if it matters",
      "present": ["Character Name"],
      "goal": "what this scene must establish for the story to continue",
      "staging_notes": "what the ART should carry that the prose narrated",
      "captions": [
        {"purpose": "transition", "text": "short first-person caption"}
      ],
      "exchange": [
        {
          "speaker": "Character Name",
          "kind": "speech",
          "text": "The line.",
          "purpose": "demand",
          "grounding": "dramatized",
          "source_note": "the narration this re-voices, if any"
        }
      ]
    }
  ]
}
