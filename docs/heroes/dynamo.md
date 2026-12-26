# Dynamo (`dynamo`)

Voice actor: John Patrick Lowrie (the Sniper in Team Fortress 2). Sources:
deadlock.wiki pages *Dynamo*, *Dynamo/Lore* and *Dynamo/Quotes*, the game's
subtitle file, and measurement of his 1,833 subtitled recordings (49
minutes).

## Who he is

Professor Dynamo teaches occult metaphysics and has been a dying star in a
containment suit since an accident vaporised his body. The wiki calls him
"inquisitive and optimistic": apologetic when he hurts people, with a temper
he does not like to show.

## How he talks

- **Tone**: warm and avuncular, a lecturer who likes his students, with mild exclamations ("Whew!"). He apologises to people he has just beaten.
- **Voice**: an older man's voice with a light electronic treatment.
- **Pace**: the fastest talker of the heroes trained before him, 17.3 letters per second, with nothing at a comma (0.06 s) and a 0.56 s full stop.
- **Range**: wide. His exclamations average +1.09, the highest of the heroes trained before him; the top tenth of them reach +2.07 and his loudest line is at +2.79.

## Catch phrases and signature words

Counted against the rest of the cast: **"Marla"**, **"my students"**, **"my
colleagues"**, **"my body"** / **"my condition"**, **"fascinating"**,
**"indeed"**, **"whew"**, **"black hole"**, **"stay close to me"**, **"that
could have gone..."**, **"I hope"**, and **"I am"** rather than "I'm". The
wiki's pick: "One black hole can make all the difference."

Pronunciations fixed for his lines: `translocating`, `translocation`,
`metaphysicist`, `scintillating`, `satiate`, `pinochle`, `lycanthropy`,
`unkillable`, `Arin` (said like "Aaron"), `slork`, `OSIC` (letter by
letter).

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `dynamo_match_start_dynamo_wraith_convo03_09`: "Then close enough. The point is if I hold someone in a black hole are you ok with shooting them." | The professor explaining. Best of nine calm clips auditioned: his level, a real comma pause, no glitches. |
| `!` | `dynamo_kill_shiv_03`: "I admire what the Baxter Society does but I can't let you stop me..." | Forceful and apologetic in the same breath. Best of twelve, and it keeps a pause at commas (0.25 s). |
| `!!` / ALL CAPS | `dynamo_kill_haze_03`: "And now I've picked a fight with the OSIC... great." | The loudest result, and no loud clip matched his voice better. Its own measured arousal is low (+0.11) but what it produces is not (+1.79). |
| Pause between sentences | 0.34 s inserted | Gives 0.56 s between sentences, his own full stop. |
| Comma retries | 2 | A sentence with a comma is made three times over, all at once, and the first take with the most pauses is kept. Missed commas went from 14 to 7 of 28. Three takes made together take about 40% longer than one. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero dynamo`), against the same
measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.22 s | 0.06 s |
| Silence at a full stop | 0.56 s | 0.56 s |
| Commas that came out under 0.1 s | 7 of 28 | |
| Arousal of "." lines | -0.17 | -0.29 |
| Arousal of "!" lines | +1.47 | +1.09 |
| Arousal of "!!" / CAPS lines | +1.79 | +2.79 (his most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.722 | 0.787 (Rat King scores 0.583 against him) |
| Words a speech recogniser got wrong | 8% | |

- **Commas**: six of the seven still missing are in the list "Billy, Haze, Abrams,", which he says as one word. In ordinary sentences one comma in sixteen is missed.
- **Similarity by level**: the same at every level (0.72, 0.71, 0.71), where his real recordings go 0.80 calm, 0.76 forceful, 0.74 shouted.

## Not verified

- Nobody has listened to this voice yet.
- "!" comes out hotter than his usual exclamation (+1.47 against +1.09), so a single exclamation mark may sound more worked up than intended.
- Whether the electronic treatment on his voice survived is for an ear to judge.
