---
model: openai:gpt-5
max_tokens: 8000
system: You audit graphic-novel scripts as a first-time reader and return strict machine-readable JSON only.
---
Below is the complete text a reader of a graphic novel chapter will encounter,
in reading order: captions and spoken lines, nothing else. You have NOT read
the source novel, and you must not use any outside knowledge of it. Judge only
what is on the page.

For each scene, decide whether a first-time reader can follow it:

- Who is speaking to whom, and are the people involved ever identified?
- Does each line make sense as a response to what came before it?
- Is anything referred to (a person, place, event, promise, rumor) that the
  reader has not been given yet?
- Does the scene advance the story — does the reader know or expect
  something new at the end of it — or does it stall?

Issue types:

- `dangling_reference` — mentions something the reader has not been given
- `answer_before_question` — a reply arrives before what it responds to
- `unmotivated_turn` — a line or reaction nothing on the page explains
- `unknown_speaker` — reader cannot tell who a speaker is or their relation
- `repetition` — restates what the reader already has, doing no new work
- `stall` — scene ends without changing what the reader knows or expects

Be strict about causality and forgiving about texture: mood, small talk that
characterizes, and period flavor are fine as long as the chain of
who-wants-what stays followable. A scene fails only when a first-time reader
would be confused or the story stops moving.

Script stream:
{{ stream }}

Return strict JSON only, with this exact shape:

{
  "scenes": [
    {
      "scene_id": 1,
      "coherent": true,
      "issues": [
        {"type": "dangling_reference", "detail": "what is unclear and where"}
      ]
    }
  ],
  "chapter_notes": "one short paragraph: does the chapter as a whole read as a story"
}
