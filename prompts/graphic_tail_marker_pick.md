---
model: openai:gpt-5
max_tokens: 4000
system: You pick labelled markers on graphic-novel art and return strict machine-readable JSON only.
---
Review one graphic-novel panel image. Bright yellow circular markers with
letter labels have been drawn on top of the artwork. The markers are a
temporary aid, not part of the art.

The contract names one character. Choose the single marker whose dot sits on
that character's face — ideally the lower face, around the mouth and chin. If
no marker sits on the face, choose the marker closest to the face. Choose a
marker on the correct character even if a marker sits more squarely on someone
else's face.

Use the speaker name, visual hint, `speaker_region`, `scene`, and
`staging_notes` to identify the character — staging notes often state the
left-to-right order of the figures explicitly. If the character is not visible
in the panel at all, or you cannot tell which figure they are, return null for
the marker rather than guessing.

You must not return coordinates — only a marker letter from the contract's
marker list, or null.

Marker contract:
{{ marker_contract }}

Return strict JSON only, with this exact shape:

{
  "speaker": string,
  "marker": string | null,
  "confidence": number,
  "evidence": string
}
