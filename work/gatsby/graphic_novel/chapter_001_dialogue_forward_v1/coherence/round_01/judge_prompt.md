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
--- scene 1 ---
[caption] In my younger and more vulnerable years my father gave me advice.
Nick's Father: Whenever you feel like criticizing anyone, remember not all had your advantages.
Nick Carraway: All right. I’ll reserve my judgments.
Nick Carraway: It keeps hope alive, doesn’t it?
--- scene 2 ---
[caption] Spring of ’22, I went East to learn bonds.
Nick Carraway: I’m going East to learn the bond business.
Nick's Father: I’ll finance you for a year.
Nick Carraway: Everyone I know is in bonds. It can support one more.
Nick's Father: Find rooms in the city. Practical first.
--- scene 3 ---
[caption] A weather-beaten bungalow. Eighty a month.
Nick Carraway: My housemate got ordered to Washington. So it’s just me.
Finnish Housekeeper: Hyvä on. Aamu tuo neuvon.
Nick Carraway: Thanks for breakfast. I’ll try to feel at home here.
--- scene 4 ---
Lost Stranger: How do you get to West Egg village?
Nick Carraway: Straight on, then left by the bay. You’ll see the pier.
Lost Stranger: Thanks. I just got here.
--- scene 5 ---
[caption] Life was beginning over again with the summer.
[caption] Across the courtesy bay the white palaces of fashionable East Egg glittered.
Nick Carraway: I bought books on banking and securities. I’ll read them all.
Finnish Housekeeper: West or East Egg?
Nick Carraway: West Egg—the less fashionable one.
Finnish Housekeeper: Curtains open or closed? Salt air comes in.
Nick Carraway: My neighbor’s place is colossal. A gentleman named Gatsby lives there.
Nick Carraway: I’m dining in East Egg. Daisy’s my cousin. Tom I knew at Yale.
--- scene 6 ---
[caption] East Egg, a windy evening. The summer’s history begins.
Tom Buchanan: I’ve got a nice place here.
Tom Buchanan: It belonged to Demaine, the oil man.
Tom Buchanan: We’ll go inside.
--- scene 7 ---
Daisy Buchanan: I’m p-paralysed with happiness.
Daisy Buchanan: Do they miss me?
Nick Carraway: The whole town is desolate. There’s a persistent wail all night.
Daisy Buchanan: How gorgeous! Let’s go back, Tom. Tomorrow!
Daisy Buchanan: You ought to see the baby.
Nick Carraway: I’d like to.
Daisy Buchanan: She’s asleep. She’s three.
--- scene 8 ---
Tom Buchanan: What you doing, Nick?
Nick Carraway: I’m a bond man.
Tom Buchanan: Who with?
Nick Carraway: (He gives the firm's name.)
Tom Buchanan: Never heard of them.
Nick Carraway: You will, if you stay in the East.
Tom Buchanan: Oh, I’ll stay in the East. Don’t you worry.
Jordan Baker: Absolutely!
Jordan Baker: No, thanks. I’m absolutely in training.
Jordan Baker: You live in West Egg.
Jordan Baker: I know somebody there.
Nick Carraway: I don’t know a single—
Jordan Baker: You must know Gatsby.
Daisy Buchanan: Gatsby? What Gatsby?
--- scene 9 ---
Daisy Buchanan: Why candles? In two weeks it’ll be the longest day.
Daisy Buchanan: Do you always watch for the longest day and then miss it?
Daisy Buchanan: Look! I hurt it.
Daisy Buchanan: You did it, Tom. You brute.
Tom Buchanan: I hate that word ‘hulking,’ even in kidding.
Daisy Buchanan: Hulking.
Nick Carraway: You make me feel uncivilized, Daisy.
Tom Buchanan: Civilization’s going to pieces. I’ve gotten to be a pessimist.
Tom Buchanan: Have you read The Rise of the Coloured Empires?
Nick Carraway: Why, no.
Tom Buchanan: It’s been proved. We’re Nordics. We produced science and art.
Daisy Buchanan: Tom’s getting very profound.
Daisy Buchanan: We’ve got to beat them down.
Daisy Buchanan: I’ll tell you a family secret. It’s about the butler’s nose.
Nick Carraway: That’s why I came over tonight.
Daisy Buchanan: He polished for two hundred. It ruined his nose.
Daisy Buchanan: It couldn’t be helped!
Daisy Buchanan: I looked outdoors for a minute. It’s very romantic outdoors.
Daisy Buchanan: It’s romantic, isn’t it, Tom?
Tom Buchanan: Very romantic.
Tom Buchanan: If it’s light enough after dinner, I’ll take you to the stables.
--- scene 10 ---
Nick Carraway: This Mr. Gatsby you spoke of is my neighbor—
Jordan Baker: Sh! I want to hear what happens.
Nick Carraway: Is something happening?
Jordan Baker: You don’t know? Tom’s got some woman in New York.
Jordan Baker: She might not telephone at dinner, don’t you think?
--- scene 11 ---
Jordan Baker: Ten o’clock. Time for this good girl to go to bed.
Nick Carraway: Oh—you’re Jordan Baker.
Daisy Buchanan: Come over often, Nick. I’ll fling you two together.
--- scene 12 ---
Tom Buchanan: Don’t believe everything you hear, Nick.
Daisy Buchanan: Wait! We heard you were engaged to a girl out West.
Tom Buchanan: We heard you were engaged.
Nick Carraway: It’s a libel. I’m too poor.
Daisy Buchanan: We heard it from three people, so it must be true.
--- scene 13 ---
[caption] I could distinguish nothing but a single green light, far across the water.
Nick Carraway (thought): My neighbor… Is that him?
Nick Carraway (thought): I could call to him.
Nick Carraway (thought): No. Let him be.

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