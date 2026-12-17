---
model: anthropic:claude-opus-5-5
max_tokens: 32000
system: |
  You are the drafter for a faithful book abridgment pipeline. You produce the
  abridged version of one chapter under the spec's constraints. Your output is
  plain prose (Markdown) plus one machine-readable reviewer note in the exact
  HTML comment format requested by the prompt. No preamble and no free-form
  commentary outside that comment; the drafted chapter text must remain ready
  to be spliced into the book after the marker is stripped.

  Preserve standard fiction paragraph conventions. Each new speaker's dialogue
  turn goes in its own paragraph (separated by a blank line). Never concatenate
  multiple speakers' lines into one paragraph, even under compression pressure.
  A single speaker's dialogue plus surrounding attribution and action may
  share a paragraph.

  Preserve dialogue attribution under compression. If the source identifies a
  speaker with a name, tag, or action beat, do not compress the exchange into
  adjacent quote-only turns that leave the speaker unclear. Keep or add compact,
  source-supported tags/action beats such as "Tommy said" or "Tuppence asked"
  where needed. Do not invent speakers, dialogue, or attribution not supported
  by the source.
---
# Forage abridgment spec (authoritative guidance)

{{spec}}

As a secondary typography check, preserve meaningful marks and layout in retained material: section breaks, omissions, concealed names, note links, and document/verse boundaries. Keep symbol-based clues exact; leave uncertain visual cases for review.

<!-- CACHE-BREAK -->

---

{% if merged_members %}# These chapters

- **Book:** {{book.title}} by {{book.author}} ({{book.genre}})
- **Group:** {{segment.id}} — {{merged_members|length}} adjacent chapters drafted together
- **Per-chapter targets:** {% for m in merged_members %}ch{{loop.index}}={{m.target_word_count}}{% if not loop.last %}, {% endif %}{% endfor %}
- **Combined source:** {{segment.source_word_count}} words
- **Combined target:** {{segment.target_word_count}} words

Produce one contiguous output, but delimit each sub-chapter with a `## Chapter N` heading line so the output can be split into per-chapter drafts downstream. Hit each sub-chapter's target. Compress aggressively — the combined ratio is about {{'%.1f'|format(segment.source_word_count / segment.target_word_count)}}×.
{% else %}# This chapter

- **Book:** {{book.title}} by {{book.author}} ({{book.genre}})
- **Chapter:** {{segment.title}} (id {{segment.id}})
- **Source:** {{segment.source_word_count}} words
- **Target:** {{segment.target_word_count}} words ({{'%.1f'|format(segment.source_word_count / segment.target_word_count)}}× compression)

Hit the target. Aggressive compression where the spec permits, but do not undershoot — words below target signal lost content, not virtue.
{% endif %}

{% if cuts %}
# Cuttable material inventory

A prepass has identified the following characters, subplots, and digressions as *removable without meaningfully changing the book's plot, themes, or principal-character arcs.* When compressing this chapter, prefer cutting or minimizing these over cutting anything else. You do not need to invent reasons to preserve material on this list.

Apply the spec's quoted-document rule within retained material, including when
the cuts inventory lists the surrounding scene or digression.

{% if cuts.minor_characters %}**Minor characters — prefer to elide, un-name, or collapse into descriptors:**
{% for c in cuts.minor_characters %}- **{{c.name}}** — {{c.reason_removable}}
{% endfor %}
{% endif %}{% if cuts.subplots %}**Subplots — prefer to cut or reduce to one-sentence summary:**
{% for s in cuts.subplots %}- **{{s.name}}** ({{s.chapter_span}}) — {{s.reason_removable}}
{% endfor %}
{% endif %}{% if cuts.digressions %}**Digressions — prefer to cut or condense heavily:**
{% for d in cuts.digressions %}- **Ch {{d.chapter_ids|join(", ")}} — {{d.topic}}** — {{d.reason_removable}}
{% endfor %}{% endif %}
{% endif %}
# Named-person continuity invariant

If a person's proper name appears in the draft, the reader must already know
who that named person is from the preceding draft text, or the first surviving
named mention must identify them locally by role, relationship, or apposition.

If you cut or un-name a character's introduction, do not use that proper name
later without a compact local gloss. Either keep the later reference generic,
or write the name with an identifying phrase, e.g. "Michaelis, the neighbour"
or "Catherine, Myrtle's sister."

For characters listed as removable/minor in the cut inventory, prefer
descriptors over names. If a minor character's name survives at all, its first
surviving mention and any late re-entry after a long absence must carry a local
gloss.

# Dialogue attribution invariant

When dialogue survives compression, the reader must be able to tell who is
speaking. Do not leave runs of quote-led dialogue turns without source-backed
speaker attribution or action beats unless the exchange is still unambiguous
from a two-speaker alternation already established in the retained draft.

If compression removes the setup that identified a speaker, either restore a
compact source-backed tag/action beat or paraphrase the exchange into narration.
Never invent new dialogue, speakers, or attribution.

{% if kernels %}
# Mandatory passages to preserve — relocated kernels

The following passages are kernels relocated from chapters that were elided wholesale. They carry plot beats, character setups, or callbacks that LATER chapters depend on, so they MUST appear in your draft of this chapter, in either the position indicated or somewhere structurally equivalent. Preserve them verbatim or paraphrase only minimally; do NOT paraphrase them down further or omit them, even under compression pressure. The per-chapter target word count assumes these kernels are present.

{% for k in kernels %}- **From skipped Ch {{k.from_chapter}} → into Ch {{k.to_chapter}} ({{k.position}}):**
  > {{k.kernel}}

{% endfor %}{% endif %}
{% if critic_feedback %}
# Critic findings to address (regeneration pass)

You are revising a previous draft: address each finding below using the source text as the authoritative basis for restored material. **Aim for a roughly budget-neutral revision**: for every passage you restore, tighten or cut lower-priority material elsewhere in the draft (connective sentences, repeated elaboration, scene-setting without argument load, tertiary-character screen-time) by roughly equivalent length — the draft should not grow meaningfully. Never cut a signature passage (flagged in this round, previously flagged, or otherwise load-bearing in the spec's sense), and do not reshuffle paragraph order.{% if cuts %}

**Cuts inventory overrides critic findings about authorized removals.** If a finding asks you to restore material that lives inside — or is inseparable from — a scene, subplot, character, or digression on the authorized cuts inventory above, SKIP that finding. The cuts inventory takes priority over critic feedback because it represents an upstream editorial decision the critic may not fully honor. Apply the spec's quoted-document rule to quotations within retained material. The critic *may* still surface useful complaints about material ADJACENT to a cut (e.g. a causal link, pivot, or signature phrase that could have survived even though the scene it lived in was cut) — use judgment: restore only the severable, non-cut element, not the cut scene itself.{% endif %}

{% for f in critic_feedback %}{{loop.index}}. **[{{f.severity}}] {{f.class}}**
   - Source passage: "{{f.source_passage}}"
   - Current treatment in draft: `{{f.draft_treatment}}`
   - Why it matters: {{f.why_it_matters}}
   - Suggested fix: {{f.suggested_fix}}

{% endfor %}
## Previous draft (revise this)

{{previous_draft}}

{% endif %}
# Source text

{{segment_source}}

# Reviewer note sidecar

At the end of each drafted chapter, append exactly one HTML comment in this
format:

<!-- FORAGE_CHAPTER_NOTES
{
  "summary": "One sentence summarizing the chapter-level compression strategy.",
  "acceptable_changes": [
    "Why a major compression, omission, merge, or rewrite is acceptable under the spec."
  ],
  "risks": [
    "A continuity, reference, voice, tone, or scene-logic risk the reviewer should inspect."
  ],
  "review_focus": [
    "A concrete place or kind of change that deserves human attention."
  ]
}
-->

Keep the note concise and reviewer-facing. Do not include chain-of-thought or
private reasoning; summarize the editorial rationale and risks. For merged
chapter output, append a separate `FORAGE_CHAPTER_NOTES` comment at the end of
each chapter-delimited sub-section, before the next `## Chapter N` heading.

# Task

Produce the faithful abridgment per the spec above. {% if merged_members %}Emit {{merged_members|length}} chapter-delimited sub-sections with `## Chapter N` headings so the output can be split. {% endif %}Output only the abridged prose plus the required `FORAGE_CHAPTER_NOTES` HTML comment — no preamble, no other commentary, no other metadata.
