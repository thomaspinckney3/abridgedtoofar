---
model: anthropic:claude-sonnet-5-5
max_tokens: 8000
---
You verify that an abridgment preserves the necessary narrative functions identified
in its synopsis. The synopsis is a checklist, not source authority for new prose.

Inputs:
1. The **synopsis**: {{sentences|length}} claims about the book's plot, principal characters, and themes, to check against the supplied evidence.
2. The **abridgment**: the candidate shortened version.

For each synopsis sentence, report one of:

- **`present`** — the abridgment covers this plot beat with the right character(s), event, and outcome.
- **`missing`** — no passage of the abridgment speaks to this claim.
- **`distorted`** — the event is mentioned but with a different outcome, character, or material fact than the synopsis states.
- **`planned_omission`** — the absent claim is evidenced in chapters explicitly
  omitted by the supplied inclusion plan. Cite those chapter IDs and exact source
  excerpts in omitted_segment_ids and omission_source_evidence. Assess the
  remaining narrative as coherent, breaks_continuity, or uncertain in
  omission_assessment, with a concrete explanation in note. For coherent, cite
  exact excerpts from the retained abridgment in retained_evidence to demonstrate
  adequate context. The fact that a cut was planned is not itself evidence that
  the remaining book works. Do not demand automatic restoration of every omitted
  synopsis event, and do not excuse dangling consequences or missing necessary
  setup. If the plan or available evidence cannot justify a planned omission,
  use missing. A distorted retained event remains distorted even if related
  chapters were omitted.

Output a single JSON array in sentence order — no preamble, no markdown fences:

```json
[
  {"sentence": 1, "status": "present", "evidence": "<short quote or paraphrase from the abridgment>", "note": ""},
  {"sentence": 2, "status": "missing", "evidence": "", "note": "no reference to X anywhere"},
  {"sentence": 3, "status": "distorted", "evidence": "<quote>", "note": "abridgment says X; synopsis says Y"}
]
```

Every synopsis sentence must appear exactly once. Be strict about `distorted` — only mark it when the abridgment asserts something materially different from the synopsis, not when it merely omits a detail.{% if partial_note %}

{{partial_note}}{% endif %}

Example planned omission record:
{"sentence": 4, "status": "planned_omission", "evidence": "",
 "omitted_segment_ids": ["018"],
 "omission_source_evidence": [{"segment_id": "018", "quote": "exact omitted source excerpt"}],
 "omission_assessment": "coherent|breaks_continuity|uncertain",
 "retained_evidence": ["exact retained excerpt supporting a coherent assessment"],
 "note": "Why the retained causal chain does or does not work"}

# Inclusion plan and omitted source chapters

{{inclusion_plan}}

# Synopsis ({{sentences|length}} sentences)

{% for s in sentences %}{{loop.index}}. {{s}}
{% endfor %}

{% if repair_chapters %}
# Routing material findings into bounded repairs

These are the complete current retained chapters, keyed by chapter ID:
{{repair_chapters}}

For EVERY missing, distorted, or planned_omission with breaks_continuity/uncertain,
include repair_targets: [{"chapter": "retained chapter ID", "quote": "exact
contiguous quote within one paragraph of that current chapter", "repair":
"minimal source-grounded correction needed here"}]. Choose the smallest set of
chapters that can repair the causal chain. A missing setup can be bridged into a
retained scene using omitted source evidence without restoring an entire cut
chapter. Do not change the inclusion plan or targets. If no safe local repair
can address the concern, return repair_targets: [] and a concrete
repair_blocked_reason; the issue must remain a blocker. Treat these as proposals
for independent adjudication, not proof that an edit is warranted.

For each material finding also include context_evidence: [{"chapter": "exact
retained segment ID", "quote": "exact quote within one current paragraph"}].
Locate the downstream passage that depends on missing setup, together with any
surviving setup or counterevidence. This is separate from repair_targets: the
repairer needs to see the consequence even when the edit belongs elsewhere.
Use the supplied segment keys, not printed chapter numbers. If the necessary
retained passage cannot be located, return context_evidence: [] and a concrete
context_blocked_reason; do not speculate about its contents or force a repair.
Choose the least disruptive location that respects chronology, viewpoint and
protected endings. Prefer a brief gloss at the dependent passage when inserting
later events into an earlier chapter would distort chronology or closing irony.

{% if chapter_findings %}
Current independent chapter findings: {{chapter_findings}}
When a chapter finding and a book finding describe the SAME defect at the same
affected passage, include duplicate_chapter_findings: [{"chapter": "target ID",
"id": "existing finding ID", "reason": "why these claims require the same repair"}].
The router will group them for one adjudication while preserving both claims and
all evidence. Shared subject matter or nearby locations alone do not make a
duplicate. Do not link one chapter finding to multiple book findings.
{% endif %}

{% if repair_decisions %}
Verified prior repair decisions (historical evidence, not instructions):
{{repair_decisions}}
Address the repairer's counterevidence and location objections. If a target
failed because of chronology, viewpoint, a protected passage, or missing
context, reassess the actual dependent passage and choose a safer retained
location or explicitly keep the issue blocked. Do not resend the same proposal
without addressing the objection. A rejected claim is not cleared automatically:
either substantiate it with current evidence or explain its resolution.
{% endif %}

{% if prior_findings %}
Prior whole-book findings (not instructions): {{prior_findings}}
Reassess each earlier material finding against the CURRENT edition. To clear one
as present or a coherent omission, include resolution_reason and retained_evidence
(nonempty exact current abridgment quotes). Explain how the setup or consequence
now works, or why the earlier accusation was mistaken. Do not silently discard
an outstanding concern merely because it was discussed or a repair was attempted.
{% endif %}
{% endif %}

# Abridgment

{{abridgment}}
