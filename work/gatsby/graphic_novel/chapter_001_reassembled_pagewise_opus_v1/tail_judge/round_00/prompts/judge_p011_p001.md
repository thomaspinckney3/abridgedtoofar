Review one lettered graphic-novel panel. It contains finished artwork plus
speech balloons and possibly caption boxes. Every speech balloon has (or should
have) a tail: a tapering pointer leaving the balloon. Thought bubbles trail
small circles instead.

You are the judge of whether each balloon's tail communicates the right
speaker. You are NOT asked for coordinates, and you must not return any.

For each balloon listed in the contract below:

1. Find the balloon by its exact text.
2. Follow its tail from the balloon to the tip. Describe in words where the
   tip ends (`tip_location`), e.g. "just left of the blond man's chin" or
   "on the seated woman's forearm".
3. Classify what the tip lands on or points into (`lands_on`):
   - `face` — on or immediately at a character's face or head
   - `near_head` — beside or just below a head, close enough that the tail
     clearly gestures at that person's face
   - `torso` — chest, shoulder, waist, back
   - `hand` — hand or arm
   - `background` — scenery, furniture, empty space not adjacent to any head
   - `object` — a prop or object
4. Name the person the tail most plausibly points to (`person_at_tip`), using
   the character names given in the contract when you can, otherwise a short
   description, or "none".
5. Compare with the intended speaker: `matches_intended_speaker`.
6. Judge the page as a reader: would someone skimming this panel attribute the
   line to the intended speaker without hesitation
   (`attribution_reads_correctly`)? A tail pointing at the wrong person, at a
   torso far from the head, or ambiguously between two characters fails this.

Use the contract's `scene`, `staging_notes`, `speaker_region`, and
`speaker_visual_hint` to work out which drawn figure each named character is —
staging notes often state the left-to-right order explicitly. Do not assume a
tail is correct just because it points at *someone*.

Be strict. A polished tail pointing at the wrong character is a failure. If
there is no visible tail, set `tail_visible` to false.

Judge contract:
{
  "page_number": 11,
  "panel_number": 1,
  "scene": "In the crimson library, Tom grumbles that Jordan's family oughtn't let her run around; Daisy parries that her family is one ancient aunt and that Nick will look after her on weekends out here, while the two of them share a charged silent look.",
  "staging_notes": "Tom and Daisy exchange the silent look noted in 250; Jordan is upstairs and off-panel.",
  "balloons": [
    {
      "text_index": 1,
      "kind": "speech",
      "text": "They oughtn't to let her run around the country this way.",
      "intended_speaker": "Tom Buchanan",
      "speaker_visual_hint": "",
      "speaker_region": "left"
    },
    {
      "text_index": 2,
      "kind": "speech",
      "text": "Her family is one aunt about a thousand years old. Besides, Nick's going to look after her.",
      "intended_speaker": "Daisy Buchanan",
      "speaker_visual_hint": "",
      "speaker_region": "right"
    }
  ]
}

Return strict JSON only, with this exact shape:

{
  "page_number": number,
  "panel_number": number,
  "verdicts": [
    {
      "text_index": number,
      "tail_visible": boolean,
      "tip_location": string,
      "lands_on": "face" | "near_head" | "torso" | "hand" | "background" | "object",
      "person_at_tip": string,
      "matches_intended_speaker": boolean,
      "attribution_reads_correctly": boolean,
      "confidence": number,
      "evidence": string
    }
  ]
}