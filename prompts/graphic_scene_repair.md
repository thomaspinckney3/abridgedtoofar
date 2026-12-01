---
model: openai:gpt-5
max_tokens: 16000
system: You are a graphic novel adaptation writer repairing flagged scenes and return strict machine-readable JSON only.
---
A first-time-reader audit flagged scenes in this dialogue-first scene script.
Rewrite ONLY the flagged scenes so the flagged issues are resolved.

Book: {{ title }}
Author: {{ author }}

Rules, same as the original draft:

- Dialogue carries the story; you may invent lines but never events.
- Setup before payoff; every fact the reader needs must enter through a line
  or caption; every line does work in its speaker's voice.
- Keep most lines under 14 words and all under {{ max_line_words }}.
- Keep each scene's `scene_id`, `location`, and `present` list unless an
  issue forces a change; label `grounding` on every line.
- Do not rewrite scenes that were not flagged. You may resolve a
  `dangling_reference` by adding the missing setup INSIDE an earlier flagged
  scene only if that scene is in the flagged list; otherwise resolve it
  within the flagged scene itself.

Issues come from two auditors: a first-time-reader coherence judge
(dangling_reference, answer_before_question, unmotivated_turn,
unknown_speaker, repetition, stall) and a source-aware fidelity critic
(voice_error, knowledge_error, event_invention, contradiction,
narrated_exposition, redundant_caption, plot_omission). For fidelity issues,
the repair must respect the source: a signature phrase stays with its owner,
a character says nothing they cannot yet know, and a dramatized line needs a
real addressee and a conversational reason to be said.

Flagged scenes and their issues:
{{ issues_json }}

Full current script (for context; return only flagged scenes):
{{ script_json }}

Source chapter (ground truth for events and voices):
{{ chapter_text }}

Return strict JSON only:

{
  "scenes": [
    { ...full replacement scene objects, same shape as the script... }
  ]
}
