# Writing a treatment that sounds like a director, not a machine

Agencies choose a director for a point of view. "Don't just give us back what we gave you… Tell us what you truly
believe." (Steph van Niekerk, ECD TBWA\Hunt Lascaris, on what wins a treatment.) A treatment that reads like a
template, or like generated copy, loses the job before anyone looks at the frames.

## The model: tell the film as it plays
Real treatments narrate the film in order, in the present tense, as if you're watching it beside the reader. From
Emil Nava's treatment for Eminem's "River":

> The film opens as we arrive on an empty chair in an interview style set up. The visual glitches showing the rawness
> of the old tape style. In the glitches we reveal Em, then it glitches as we reveal Ed. We cut between two interviews
> with Ed and Em straight to camera.

> I would love the chance to merge real interviews with fictional moments blurring the lines between reality and fiction.

What makes it work: "we" is the camera and the audience; "I" is the director wanting something; the verbs are
filmmaking verbs (open, arrive, cut, reveal, glitch, fade up); it's concrete enough to shoot; it's allowed to be loose
("Maybe a neighbor and close friend"). It's not polished copy, and it's better for it.

## Where the words come from
1. **The director's own telling first.** Ask them to tell the film start to end the way they'd tell a friend (round 1,
   `tell_it`; a voice note is perfect). Their sentences are the raw material. Keep their phrases, their rhythm, even
   their slightly odd word choices. You shape, cut and order; you don't replace.
2. **Their answers.** Each section is built from what they said (`answer_ids`).
3. **Your own lines only to join things up**, and anything new you invent is `suggested`.

## How each part reads
- **Hello / director's note** (opens the deck): a short letter. Why this script grabbed them, what they want to do
  with it, one thing they'll protect on the shoot. First person, warm, specific. 80-200 words. Sign it.
- **The idea**: one or two plain sentences someone would repeat in the meeting.
- **The film**: the story told in order, one passage per moment, 2-5 sentences each, present tense, "we open on…",
  "we cut to…", "I want…". Sound goes in the same passage ("the oud comes in as she drinks"), not as a separate field.
- **Look, camera, sound, edit**: say what we'll see and hear and why, in sentences. "I'll keep the camera inside the
  car the whole way, low and close, so when the doors open the fog feels huge." Never a list of adjectives.
- **Casting and places**: who and where, with one human detail each, and how you'll find them.
- **Making it** (production, versions): plain facts in plain sentences: days, crew size, kit, permits, the two real
  risks and what you'll do about them, how the cutdowns keep the idea.
- **A final word**: two or three sentences and a sign-off. Not a summary.

## Habits to avoid (`slop.py` flags them)
- Stock words: elevate, seamless, captivating, immersive, journey, tapestry, testament, vibrant, stunning, cinematic,
  epic, iconic, timeless, resonate, visceral, palpable, showcase, compelling, powerful, profound…
- Templates: "not just X but Y", "more than just", "in a world where", "a celebration of", "where X meets Y",
  "whether it's X or Y", "we will feel".
- Lists pretending to be sentences: "Low gold sun, warm skin, deep blue shadows." Write what happens: "The sun drops
  behind the water tank and everyone's skin goes gold."
- Three words with dots ("warm · quiet · proud"), em dashes, the rule of three in every paragraph, every sentence the
  same length or starting the same way, bullets inside prose.
- Arabic: «رحلة», «تجربة فريدة», «ينبض بالحياة», «ليس مجرد… بل», «أكثر من مجرد», «سيمفونية», «يأخذنا في».

## Before / after
- Before: "Low gold sun, warm skin, deep blue shadows. Textures we can feel."
  After: "We shoot the last forty minutes before maghrib. The plaster walls hold the heat and the light turns orange
  on everyone's face. I want you to see the sweat on the bottle."
- Before: "This film is not just about coffee, it's a celebration of togetherness."
  After: "It's the hour when the street comes back to life, and somebody always brings the coffee."

## Arabic
Clear Arabic that sounds like the director talking: short sentences, present tense, «نبدأ على…», «ننتقل إلى…»,
«أريد أن…». Keep their dialect where it carries feeling. Numbers the deck writes itself (lengths, days, timecodes,
page numbers) come out in Arabic-Indic digits; write yours the same way. Match the director's gender and set
`director_gender`.
