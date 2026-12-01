Distribute this dialogue-first scene script onto 12 pages.
Pages average 4 panels and may vary between
3 and 6 when the material
needs it — a dense exchange earns more, smaller panels; an establishing
moment earns fewer, larger ones. Never more than 6
panels on a page: spread a long scene across additional pages instead, taking
those pages from quieter scenes.

Book: The Great Gatsby
Author: F. Scott Fitzgerald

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
{
  "visual_period": "Early 1920s American Jazz Age, post-WWI New York and Midwest",
  "line_and_color": "Clean ink linework with muted Art Deco palette: dusky blues, warm sepia, cream, and faded gold accents",
  "lighting": "Soft window light and lamp glow indoors; overcast melancholy outdoors; selective warm highlights on the narrator; moonlit night with a single distant green pinpoint across water",
  "lettering": "Hand-drawn rectangular caption boxes in cream with charcoal type; sparing speech balloons reserved for staged exchanges",
  "recurring_motifs": [
    "reserved judgement gaze",
    "father's remembered voice",
    "distant seismograph-like ripples of light",
    "manuscript pages and writing desk",
    "weather-beaten bungalow at West Egg",
    "two eggs of land across a courtesy bay",
    "Georgian Colonial mansion at East Egg",
    "burning gardens and sundials on a running lawn",
    "white curtains billowing like flags",
    "two young women buoyed on an anchored couch",
    "candles snuffed on a rosy porch",
    "bruised knuckle",
    "ringing telephone interruption",
    "crimson room blooming with light",
    "magazine tossed on a side table",
    "cheerful square of doorway light",
    "headlamps on a dark drive",
    "red petrol-pumps in pools of light",
    "single green light across the bay",
    "silhouette of a man with outstretched arms"
  ]
}

Characters:
[
  {
    "name": "Nick Carraway",
    "visual_anchor": "Lean young man, neatly combed light-brown hair, attentive eyes",
    "costume": "Light summer suit, tie loosened, soft collar",
    "expression_range": "Pensive, quietly unsettled, then curious and arrested",
    "continuity_note": "Has arrived home at his West Egg bungalow; sits in the yard and then notices his neighbor on the next lawn"
  },
  {
    "name": "Nick's Father",
    "visual_anchor": "Older man with graying mustache, kind reserved eyes, resemblance to Nick",
    "costume": "Edwardian-cut dark suit, vest, watch chain",
    "expression_range": "Measured, gentle, withholding",
    "continuity_note": "Appears only in remembered flashback; not present in current timeline"
  },
  {
    "name": "Jay Gatsby",
    "visual_anchor": "Tall man in silhouette at fifty feet, face withheld, hands first in pockets then arms stretched toward the water",
    "costume": "Dark summer suit, pale shirt collar visible in moonlight",
    "expression_range": "Unseen face; posture conveys yearning and a faint tremor",
    "continuity_note": "First on-page appearance; identified only by leisurely bearing and the secure stance of his feet on his own lawn"
  },
  {
    "name": "Lost Stranger",
    "visual_anchor": "Younger man with rumpled jacket and a road-map, hat pushed back, helpless squint",
    "costume": "Plain summer suit, soft cap, scuffed shoes; clearly newer to the area than Nick",
    "expression_range": "Helpless, polite, faintly embarrassed",
    "continuity_note": "One-scene character introduced on the dusty West Egg road"
  },
  {
    "name": "Finnish Housekeeper",
    "visual_anchor": "Stout middle-aged woman, hair in a kerchief, broad hands",
    "costume": "Apron over a plain housedress",
    "expression_range": "Muttering, self-absorbed, kindly preoccupation",
    "continuity_note": "Background domestic presence in the bungalow"
  },
  {
    "name": "Tom Buchanan",
    "visual_anchor": "Sturdy straw-haired man, hard mouth, arrogant shining eyes",
    "costume": "Riding clothes: jodhpurs, glistening boots, thin coat",
    "expression_range": "Possessive approval, sudden suspicion, then easy corroboration",
    "continuity_note": "Stands shoulder-to-shoulder with Daisy in the doorway, then recedes in Nick's mind as a man depressed by a book"
  },
  {
    "name": "Daisy Buchanan",
    "visual_anchor": "Slender young woman with soft bobbed hair, luminous face",
    "costume": "White summer dress",
    "expression_range": "Bright teasing curiosity that 'opens up in a flower-like way'",
    "continuity_note": "Joins Tom at the door, calls Nick back from the drive to press him about a Western engagement"
  },
  {
    "name": "Jordan Baker",
    "visual_anchor": "Slender girl with erect cadet carriage, chin tipped up",
    "costume": "White summer dress",
    "expression_range": "Pleasingly contemptuous, languid, then polite stage-yawn farewell",
    "continuity_note": "Reading aloud from a magazine; rises, announces bedtime, and exits up the stairs"
  }
]

Scene script:
{
  "scenes": [
    {
      "scene_id": 1,
      "location": "Father's office, Middle West",
      "time": "years earlier",
      "present": [
        "Nick Carraway",
        "Nick's Father"
      ],
      "goal": "Plant Nick’s rule of reserving judgments that shapes his voice",
      "staging_notes": "Muted parlor; Edwardian suit; watch chain; hard-boiled ancestor portrait on the wall; afternoon light on ledgers",
      "captions": [
        {
          "purpose": "voice",
          "text": "In my younger and more vulnerable years my father gave me advice."
        }
      ],
      "exchange": [
        {
          "speaker": "Nick's Father",
          "kind": "speech",
          "text": "Whenever you feel like criticizing anyone, remember not all had your advantages.",
          "purpose": "demand",
          "grounding": "quote",
          "source_note": "“Whenever you feel like criticizing anyone… remember that all the people… haven’t had the advantages that you’ve had.”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "All right. I’ll reserve my judgments.",
          "purpose": "decision",
          "grounding": "dramatized",
          "source_note": "“In consequence, I’m inclined to reserve all judgements…”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "It keeps hope alive, doesn’t it?",
          "purpose": "question",
          "grounding": "dramatized",
          "source_note": "“Reserving judgements is a matter of infinite hope.”"
        }
      ]
    },
    {
      "scene_id": 2,
      "location": "Carraway parlor, Middle West",
      "time": "spring 1922",
      "present": [
        "Nick Carraway",
        "Nick's Father"
      ],
      "goal": "Commit Nick to the East and the bond business",
      "staging_notes": "Packed trunk by the door; Yale pennant; train timetable; father’s checkbook half open",
      "captions": [
        {
          "purpose": "transition",
          "text": "Spring of ’22, I went East to learn bonds."
        }
      ],
      "exchange": [
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "I’m going East to learn the bond business.",
          "purpose": "decision",
          "grounding": "dramatized",
          "source_note": "“so I decided to go East and learn the bond business.”"
        },
        {
          "speaker": "Nick's Father",
          "kind": "speech",
          "text": "I’ll finance you for a year.",
          "purpose": "offer",
          "grounding": "dramatized",
          "source_note": "“Father agreed to finance me for a year…”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "Everyone I know is in bonds. It can support one more.",
          "purpose": "revelation",
          "grounding": "converted",
          "source_note": "“Everybody I knew was in the bond business… it could support one more single man.”"
        },
        {
          "speaker": "Nick's Father",
          "kind": "speech",
          "text": "Find rooms in the city. Practical first.",
          "purpose": "demand",
          "grounding": "dramatized",
          "source_note": "“The practical thing was to find rooms in the city…”"
        }
      ]
    },
    {
      "scene_id": 3,
      "location": "West Egg bungalow kitchen",
      "time": "a few weeks later, morning",
      "present": [
        "Nick Carraway",
        "Finnish Housekeeper"
      ],
      "goal": "Show Nick settled alone in a cheap bungalow with a housekeeper",
      "staging_notes": "Weather-beaten bungalow; electric stove; muttered Finnish proverbs; an old Dodge outside; a small dog slipping out the door",
      "captions": [
        {
          "purpose": "voice",
          "text": "A weather-beaten bungalow. Eighty a month."
        }
      ],
      "exchange": [
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "My housemate got ordered to Washington. So it’s just me.",
          "purpose": "revelation",
          "grounding": "dramatized",
          "source_note": "“the firm ordered him to Washington, and I went out to the country alone.”"
        },
        {
          "speaker": "Finnish Housekeeper",
          "kind": "speech",
          "text": "Hyvä on. Aamu tuo neuvon.",
          "purpose": "mutter",
          "grounding": "invented",
          "source_note": "“a Finnish woman… muttered Finnish wisdom to herself over the electric stove.”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "Thanks for breakfast. I’ll try to feel at home here.",
          "purpose": "promise",
          "grounding": "invented",
          "source_note": ""
        }
      ]
    },
    {
      "scene_id": 4,
      "location": "Dusty West Egg road",
      "time": "morning",
      "present": [
        "Nick Carraway",
        "Lost Stranger"
      ],
      "goal": "Make Nick a ‘guide’ in the new neighborhood",
      "staging_notes": "Gravel road; soft cap; road map; gulls over Long Island Sound; bungalow chimneys in haze",
      "captions": [],
      "exchange": [
        {
          "speaker": "Lost Stranger",
          "kind": "speech",
          "text": "How do you get to West Egg village?",
          "purpose": "question",
          "grounding": "quote",
          "source_note": "“How do you get to West Egg village?”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "Straight on, then left by the bay. You’ll see the pier.",
          "purpose": "offer",
          "grounding": "invented",
          "source_note": ""
        },
        {
          "speaker": "Lost Stranger",
          "kind": "speech",
          "text": "Thanks. I just got here.",
          "purpose": "revelation",
          "grounding": "dramatized",
          "source_note": "“some man, more recently arrived than I, stopped me on the road.”"
        }
      ]
    },
    {
      "scene_id": 5,
      "location": "Nick’s bungalow study, view of the bay",
      "time": "early summer afternoon",
      "present": [
        "Nick Carraway",
        "Finnish Housekeeper"
      ],
      "goal": "Set Nick’s summer intent and the Eggs’ geography; foreshadow Gatsby",
      "staging_notes": "Dozen red-and-gold financial volumes like new money; two Eggs across a courtesy bay; Gatsby’s vast lawn beyond Nick’s fence",
      "captions": [
        {
          "purpose": "voice",
          "text": "Life was beginning over again with the summer."
        },
        {
          "purpose": "voice",
          "text": "Across the courtesy bay the white palaces of fashionable East Egg glittered."
        }
      ],
      "exchange": [
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "I bought books on banking and securities. I’ll read them all.",
          "purpose": "promise",
          "grounding": "dramatized",
          "source_note": "“I bought a dozen volumes on banking and credit and investment securities…”"
        },
        {
          "speaker": "Finnish Housekeeper",
          "kind": "speech",
          "text": "West or East Egg?",
          "purpose": "question",
          "grounding": "invented",
          "source_note": ""
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "West Egg—the less fashionable one.",
          "purpose": "revelation",
          "grounding": "converted",
          "source_note": "“I lived at West Egg, the—well, the less fashionable of the two…”"
        },
        {
          "speaker": "Finnish Housekeeper",
          "kind": "speech",
          "text": "Curtains open or closed? Salt air comes in.",
          "purpose": "offer",
          "grounding": "invented",
          "source_note": ""
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "My neighbor’s place is colossal. A gentleman named Gatsby lives there.",
          "purpose": "revelation",
          "grounding": "dramatized",
          "source_note": "“It was Gatsby’s mansion… inhabited by a gentleman of that name.”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "I’m dining in East Egg. Daisy’s my cousin. Tom I knew at Yale.",
          "purpose": "revelation",
          "grounding": "converted",
          "source_note": "“Daisy was my second cousin… and I’d known Tom in college.”"
        }
      ]
    },
    {
      "scene_id": 6,
      "location": "Buchanan front porch, East Egg",
      "time": "windy evening",
      "present": [
        "Nick Carraway",
        "Tom Buchanan"
      ],
      "goal": "Introduce Tom’s dominance and the grandeur of the house",
      "staging_notes": "Cheerful red-and-white Georgian Colonial; running lawn over sundials and burning gardens; Tom in riding clothes, legs apart",
      "captions": [
        {
          "purpose": "transition",
          "text": "East Egg, a windy evening. The summer’s history begins."
        }
      ],
      "exchange": [
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "I’ve got a nice place here.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“I’ve got a nice place here,”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "It belonged to Demaine, the oil man.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“It belonged to Demaine, the oil man.”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "We’ll go inside.",
          "purpose": "demand",
          "grounding": "quote",
          "source_note": "“We’ll go inside.”"
        }
      ]
    },
    {
      "scene_id": 7,
      "location": "Rose-colored room with billowing curtains",
      "time": "moments later",
      "present": [
        "Nick Carraway",
        "Daisy Buchanan",
        "Jordan Baker"
      ],
      "goal": "Introduce Daisy’s voice and charm; hint of her child",
      "staging_notes": "French windows open; white curtains like flags; two young women buoyed on an anchored couch; wind dies when windows shut",
      "captions": [],
      "exchange": [
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "I’m p-paralysed with happiness.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“I’m p-paralysed with happiness.”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "Do they miss me?",
          "purpose": "question",
          "grounding": "quote",
          "source_note": "“Do they miss me?”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "The whole town is desolate. There’s a persistent wail all night.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“The whole town is desolate… there’s a persistent wail all night…”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "How gorgeous! Let’s go back, Tom. Tomorrow!",
          "purpose": "offer",
          "grounding": "quote",
          "source_note": "“How gorgeous! Let’s go back, Tom. Tomorrow!”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "You ought to see the baby.",
          "purpose": "offer",
          "grounding": "quote",
          "source_note": "“You ought to see the baby.”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "I’d like to.",
          "purpose": "promise",
          "grounding": "quote",
          "source_note": "“I’d like to.”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "She’s asleep. She’s three.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“She’s asleep. She’s three years old.”"
        }
      ]
    },
    {
      "scene_id": 8,
      "location": "Same room, pre-dinner",
      "time": "continuous",
      "present": [
        "Nick Carraway",
        "Tom Buchanan",
        "Jordan Baker",
        "Daisy Buchanan"
      ],
      "goal": "Establish Nick’s work; Tom’s dismissal; Jordan’s training; first mention of Gatsby",
      "staging_notes": "Cocktails arrive from pantry; Jordan rises with cadet carriage; Tom prowls restlessly",
      "captions": [],
      "exchange": [
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "What you doing, Nick?",
          "purpose": "question",
          "grounding": "quote",
          "source_note": "“What you doing, Nick?”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "I’m a bond man.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“I’m a bond man.”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "Who with?",
          "purpose": "question",
          "grounding": "quote",
          "source_note": "“Who with?”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "(He gives the firm's name.)",
          "purpose": "revelation",
          "grounding": "converted",
          "source_note": "“I told him.”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "Never heard of them.",
          "purpose": "refusal",
          "grounding": "quote",
          "source_note": "“Never heard of them,”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "You will, if you stay in the East.",
          "purpose": "promise",
          "grounding": "quote",
          "source_note": "“You will… You will if you stay in the East.”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "Oh, I’ll stay in the East. Don’t you worry.",
          "purpose": "decision",
          "grounding": "quote",
          "source_note": "“Oh, I’ll stay in the East, don’t you worry,”"
        },
        {
          "speaker": "Jordan Baker",
          "kind": "speech",
          "text": "Absolutely!",
          "purpose": "decision",
          "grounding": "quote",
          "source_note": "At this point Miss Baker said: “Absolutely!”"
        },
        {
          "speaker": "Jordan Baker",
          "kind": "speech",
          "text": "No, thanks. I’m absolutely in training.",
          "purpose": "refusal",
          "grounding": "quote",
          "source_note": "“No, thanks… I’m absolutely in training.”"
        },
        {
          "speaker": "Jordan Baker",
          "kind": "speech",
          "text": "You live in West Egg.",
          "purpose": "observation",
          "grounding": "quote",
          "source_note": "“You live in West Egg,”"
        },
        {
          "speaker": "Jordan Baker",
          "kind": "speech",
          "text": "I know somebody there.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“I know somebody there.”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "I don’t know a single—",
          "purpose": "refusal",
          "grounding": "quote",
          "source_note": "“I don’t know a single—”"
        },
        {
          "speaker": "Jordan Baker",
          "kind": "speech",
          "text": "You must know Gatsby.",
          "purpose": "demand",
          "grounding": "quote",
          "source_note": "“You must know Gatsby.”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "Gatsby? What Gatsby?",
          "purpose": "question",
          "grounding": "quote",
          "source_note": "“Gatsby?… What Gatsby?”"
        }
      ]
    },
    {
      "scene_id": 9,
      "location": "Rosy porch dining table",
      "time": "twilight",
      "present": [
        "Nick Carraway",
        "Daisy Buchanan",
        "Tom Buchanan"
      ],
      "goal": "Dinner turns from play to strain: bruise, ‘hulking,’ and Tom’s rant",
      "staging_notes": "Four candles flicker; Daisy snaps them out; bruised knuckle motif; dusk deepens beyond the veranda",
      "captions": [],
      "exchange": [
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "Why candles? In two weeks it’ll be the longest day.",
          "purpose": "question",
          "grounding": "quote",
          "source_note": "“Why candles?… In two weeks it’ll be the longest day in the year.”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "Do you always watch for the longest day and then miss it?",
          "purpose": "question",
          "grounding": "quote",
          "source_note": "“Do you always watch for the longest day… and then miss it?”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "Look! I hurt it.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“Look!… I hurt it.”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "You did it, Tom. You brute.",
          "purpose": "accusation",
          "grounding": "quote",
          "source_note": "“You did it, Tom… That’s what I get for marrying a brute…”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "I hate that word ‘hulking,’ even in kidding.",
          "purpose": "refusal",
          "grounding": "quote",
          "source_note": "“I hate that word ‘hulking,’ even in kidding.”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "Hulking.",
          "purpose": "threat",
          "grounding": "quote",
          "source_note": "“Hulking,” insisted Daisy."
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "You make me feel uncivilized, Daisy.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“You make me feel uncivilized, Daisy,”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "Civilization’s going to pieces. I’ve gotten to be a pessimist.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“Civilization’s going to pieces… I’ve gotten to be a terrible pessimist…”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "Have you read The Rise of the Coloured Empires?",
          "purpose": "question",
          "grounding": "quote",
          "source_note": "“Have you read The Rise of the Coloured Empires…?”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "Why, no.",
          "purpose": "refusal",
          "grounding": "quote",
          "source_note": "“Why, no,”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "It’s been proved. We’re Nordics. We produced science and art.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“It’s all scientific… we’re Nordics… we’ve produced all the things…”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "Tom’s getting very profound.",
          "purpose": "accusation",
          "grounding": "quote",
          "source_note": "“Tom’s getting very profound,”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "We’ve got to beat them down.",
          "purpose": "threat",
          "grounding": "quote",
          "source_note": "“We’ve got to beat them down,” whispered Daisy…"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "I’ll tell you a family secret. It’s about the butler’s nose.",
          "purpose": "offer",
          "grounding": "quote",
          "source_note": "“I’ll tell you a family secret… It’s about the butler’s nose.”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "That’s why I came over tonight.",
          "purpose": "promise",
          "grounding": "quote",
          "source_note": "“That’s why I came over tonight.”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "He polished for two hundred. It ruined his nose.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“silver service for two hundred people… began to affect his nose—”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "It couldn’t be helped!",
          "purpose": "defense",
          "grounding": "quote",
          "source_note": "“It couldn’t be helped!”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "I looked outdoors for a minute. It’s very romantic outdoors.",
          "purpose": "pivot",
          "grounding": "quote",
          "source_note": "“I looked outdoors for a minute, and it’s very romantic outdoors.”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "It’s romantic, isn’t it, Tom?",
          "purpose": "question",
          "grounding": "quote",
          "source_note": "“It’s romantic, isn’t it, Tom?”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "Very romantic.",
          "purpose": "assent",
          "grounding": "quote",
          "source_note": "“Very romantic,”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "If it’s light enough after dinner, I’ll take you to the stables.",
          "purpose": "offer",
          "grounding": "quote",
          "source_note": "“If it’s light enough after dinner, I want to take you down to the stables.”"
        }
      ]
    },
    {
      "scene_id": 10,
      "location": "Shadowed porch, just off the dining table",
      "time": "immediately after the phone interruption",
      "present": [
        "Nick Carraway",
        "Jordan Baker"
      ],
      "goal": "Reveal Tom’s New York affair",
      "staging_notes": "Deep porch gloom; Jordan leans forward to listen; subdued murmur from inside; a warning “Sh!”",
      "captions": [],
      "exchange": [
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "This Mr. Gatsby you spoke of is my neighbor—",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“This Mr. Gatsby you spoke of is my neighbour—”"
        },
        {
          "speaker": "Jordan Baker",
          "kind": "speech",
          "text": "Sh! I want to hear what happens.",
          "purpose": "demand",
          "grounding": "quote",
          "source_note": "“Sh!… I want to hear what happens.”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "Is something happening?",
          "purpose": "question",
          "grounding": "quote",
          "source_note": "“Is something happening?”"
        },
        {
          "speaker": "Jordan Baker",
          "kind": "speech",
          "text": "You don’t know? Tom’s got some woman in New York.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“You mean to say you don’t know?… Tom’s got some woman in New York.”"
        },
        {
          "speaker": "Jordan Baker",
          "kind": "speech",
          "text": "She might not telephone at dinner, don’t you think?",
          "purpose": "accusation",
          "grounding": "quote",
          "source_note": "“She might have the decency not to telephone him at dinner time.”"
        }
      ]
    },
    {
      "scene_id": 11,
      "location": "Library, crimson room",
      "time": "later that evening",
      "present": [
        "Nick Carraway",
        "Daisy Buchanan",
        "Jordan Baker"
      ],
      "goal": "Send Jordan to bed; Daisy plots to matchmake Nick and Jordan",
      "staging_notes": "Crimson room blooming with light; Jordan reading from the Saturday Evening Post; lamplight on Tom’s boots off-panel",
      "captions": [],
      "exchange": [
        {
          "speaker": "Jordan Baker",
          "kind": "speech",
          "text": "Ten o’clock. Time for this good girl to go to bed.",
          "purpose": "decision",
          "grounding": "quote",
          "source_note": "“Ten o’clock… Time for this good girl to go to bed.”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "Oh—you’re Jordan Baker.",
          "purpose": "revelation",
          "grounding": "quote",
          "source_note": "“Oh—you’re Jordan Baker.”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "Come over often, Nick. I’ll fling you two together.",
          "purpose": "promise",
          "grounding": "quote",
          "source_note": "“Come over often, Nick, and I’ll sort of—oh—fling you together.”"
        }
      ]
    },
    {
      "scene_id": 12,
      "location": "Front door, East Egg mansion",
      "time": "departure",
      "present": [
        "Nick Carraway",
        "Daisy Buchanan",
        "Tom Buchanan"
      ],
      "goal": "Confront the engagement rumor and close the visit",
      "staging_notes": "Daisy and Tom stand in a cheerful square of doorway light; night gathering beyond the drive",
      "captions": [],
      "exchange": [
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "Don’t believe everything you hear, Nick.",
          "purpose": "demand",
          "grounding": "quote",
          "source_note": "“Don’t believe everything you hear, Nick,”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "Wait! We heard you were engaged to a girl out West.",
          "purpose": "accusation",
          "grounding": "quote",
          "source_note": "“Wait!… We heard you were engaged to a girl out West.”"
        },
        {
          "speaker": "Tom Buchanan",
          "kind": "speech",
          "text": "We heard you were engaged.",
          "purpose": "accusation",
          "grounding": "quote",
          "source_note": "“We heard that you were engaged.”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "speech",
          "text": "It’s a libel. I’m too poor.",
          "purpose": "refusal",
          "grounding": "quote",
          "source_note": "“It’s a libel. I’m too poor.”"
        },
        {
          "speaker": "Daisy Buchanan",
          "kind": "speech",
          "text": "We heard it from three people, so it must be true.",
          "purpose": "accusation",
          "grounding": "quote",
          "source_note": "“We heard it from three people, so it must be true.”"
        }
      ]
    },
    {
      "scene_id": 13,
      "location": "Nick’s yard, West Egg shoreline",
      "time": "late night",
      "present": [
        "Nick Carraway",
        "Jay Gatsby"
      ],
      "goal": "Reveal Gatsby’s yearning and the green light across the bay",
      "staging_notes": "Headlamps on dark drive; frogs’ chorus; a cat’s silhouette; Gatsby a distant figure; he stretches his arms toward the black water; single green light far away",
      "captions": [
        {
          "purpose": "voice",
          "text": "I could distinguish nothing but a single green light, far across the water."
        }
      ],
      "exchange": [
        {
          "speaker": "Nick Carraway",
          "kind": "thought",
          "text": "My neighbor… Is that him?",
          "purpose": "question",
          "grounding": "dramatized",
          "source_note": "“Something… suggested that it was Mr. Gatsby himself.”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "thought",
          "text": "I could call to him.",
          "purpose": "intention",
          "grounding": "converted",
          "source_note": "“I decided to call to him…”"
        },
        {
          "speaker": "Nick Carraway",
          "kind": "thought",
          "text": "No. Let him be.",
          "purpose": "decision",
          "grounding": "dramatized",
          "source_note": "“But I didn’t call to him… he was content to be alone.”"
        }
      ]
    }
  ]
}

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