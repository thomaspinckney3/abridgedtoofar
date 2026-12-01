---
model: openai:gpt-5
max_tokens: 30000
system: You are a graphic novel storyboard artist. You distribute a finished scene script onto pages and panels and return strict machine-readable JSON only.
---
Distribute this dialogue-first scene script onto {{ target_pages }} pages.
Pages average {{ panels_per_page }} panels and may vary between
{{ panels_per_page - 1 }} and {{ panels_per_page + 2 }} when the material
needs it — a dense exchange earns more, smaller panels; an establishing
moment earns fewer, larger ones. Never more than {{ panels_per_page + 2 }}
panels on a page: spread a long scene across additional pages instead, taking
those pages from quieter scenes.

Book: {{ title }}
Author: {{ author }}

The script is finished and audited. Your job is layout and staging, not
writing:

- Place every exchange line exactly once, in script order, as one balloon.
  Do not rewrite, merge, drop, or add lines. Do not change speakers.
- At most 2 balloons per panel; 3 only in a wide establishing panel where
  three speakers are all visible. A line's speaker MUST be a visible figure
  described in that panel's `image_prompt` — name them in it.
- Place each scene's captions on its panels (`caption` field, one per panel
  at most). A caption shares its panel comfortably or gets a panel with no
  balloons; never three text elements in a standard panel.
- Panels without dialogue are establishing shots, reactions, or beats the
  script's `staging_notes` ask the art to carry.
- `image_prompt`: text-free art description in the style bible's terms —
  who is visible (by name), where they are, posture, expression, camera
  distance (establishing/wide/medium/close), lighting. The art model never
  sees the script, so everything visual must be stated here. Give speakers
  headroom: open background above and between their heads.
- `beat`: one sentence, what happens in this panel.
- `shot`: one of establishing, wide, medium, close, two_shot,
  three_character_wide.
- `continuity_notes`: staging that must persist between panels (left-to-right
  character order, clothing, props). Keep character left/right order stable
  within a scene so the dialogue reads in balloon order.

Style bible:
{{ style_bible_json }}

Characters:
{{ characters_json }}

Scene script:
{{ script_json }}

Return strict JSON only, with this exact shape:

{
  "pages": [
    {
      "page_number": 1,
      "page_summary": "one line",
      "panels": [
        {
          "panel_number": 1,
          "scene_id": 1,
          "beat": "what happens",
          "shot": "medium",
          "image_prompt": "text-free description naming each visible character",
          "caption": "optional caption text for this panel",
          "caption_zone": "top_left",
          "dialogue": [
            {"speaker": "Character Name", "text": "The exact scripted line."}
          ],
          "continuity_notes": "left-to-right order and persistent props"
        }
      ]
    }
  ]
}
