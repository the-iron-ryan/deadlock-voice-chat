# McGinnis (`forge`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages
*McGinnis*, *McGinnis/Lore* and *McGinnis/Quotes*, the game's subtitle file
and hero biography, and measurement of her 1,528 subtitled recordings (39
minutes).

## Who she is

Maggie McGinnis, a kid genius turned head of military research and development
at Fairfax Industries. The game's biography: at 4 she was building
architectural marvels out of Lincoln Logs, at 15 "she designed a machine that
refined the souls of the dead", and now she "spends her time in the machine
shop, not in a lab": "to her science is magic you can touch." The wiki
describes her as cool-headed and confident, a "notorious misanthrope" who is
blunt, hates formality and the corporate side of her job, likes beer, and has
an ego other heroes compare to Lash's.

## How she talks

- **Tone**: matter-of-fact and wry. She says the unkind thing plainly and
  moves on: "You guys want to keep throwing yourselves on the murder pile
  that's your business.", "God vampires are such a pain in the ass.", "Great.
  Everyone's dead. Awesome."
- **Accent**: none noted by the wiki.
- **Pace**: 18.4 letters per second, with 0.06 s at a comma and 0.52 s at a
  full stop. One of the fastest talkers in the cast, and she runs through
  commas.
- **Range**: her usual exclamation is +0.68, the top tenth are at +1.44 and
  the most forceful line is +2.11. She is rarely loud: only a handful of her
  lines outside the pings are above +0.5, and the loud ones are two seconds
  long.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"spectral"** (3), **"complex"** (5), **"kevin"** (4),
**"lab"** (3), **"walls"** (3), **"industrial"** (3), **"complain"** (3). She
talks about her turrets ("If you don't hate my turrets yet you're gonna real
soon."), gets Kelvin's name wrong ("Took out Kevin. Kelvin. His name's
Kelvin.") and tells Paradox to "stop stealing my shit".

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `forge_killstreak_high_01`: "You guys want to keep throwing yourselves on the murder pile that's your business." | Her in one line: blunt, unimpressed, quick. The audition's first choice of twelve, and the closest to her voice (0.81). Pairs of shorter wry lines chosen from the wiki's description scored next (0.35, 0.42) and no better. |
| `!` | `forge_near_miss_03` + `forge_match_start_kelvin_forge_convo03_05`, joined: "Hey we were just starting to have fun! Then let's have some healthy arrogance!" | Glee, which is what raises her voice. Chosen for the character and also the audition's clear first (0.16; the next scored 0.51). |
| `!!` / ALL CAPS | `forge_use_power3_05` + `forge_near_miss_03`, joined: "Don't let them out position us! Hey we were just starting to have fun!" | Her loudest line that is not a ping, with the same gleeful one. The loudest of the candidates (+1.30). |
| Pause between sentences | 0.33 s inserted | Gives 0.53 s between sentences; her own full stop is 0.52 s. |
| Comma retries | 2 | A sentence with a comma is made 3 times over, all at once, and the take with the most pauses is kept. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero forge --name final`), against
the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 18.3 letters/s plain, 20.5 exclaimed | 18.4 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.30 s | 0.06 s |
| Silence at a full stop | 0.53 s | 0.52 s |
| Commas that came out under 0.1 s | 2 of 28 | |
| Arousal of "." lines | -0.31 | -0.30 |
| Arousal of "!" lines | +0.83 | +0.68 |
| Arousal of "!!" / CAPS lines | +1.36 | +2.11 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.773 | 0.790 (another hero scores 0.594) |
| Words a speech recogniser got wrong | 6% | 4% (of 298 words in 50 recordings) |

The closest match of the new heroes on plain lines: pace, both pauses and the
level of "." are all hers. Exclaimed lines run 11% quicker than her median
(20.5 letters a second), as the two-second clips they imitate do.

## Not verified

Nobody has listened to this voice. Check whether "!" lines sound rushed: they
are the one figure that is off, and she already talks fast. Her shout is
modest (+1.36 against a top of +2.11) because she has almost no shouted lines
to imitate.
