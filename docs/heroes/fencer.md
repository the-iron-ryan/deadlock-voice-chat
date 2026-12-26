# Apollo (`fencer`)

Voice actor: Chester Rushing, per the wiki. Sources: deadlock.wiki pages
*Apollo*, *Apollo/Lore* and *Apollo/Quotes*, the game's subtitle file and hero
biography, and measurement of his 1,740 subtitled recordings (50 minutes).

## Who he is

The Dauphin, heir of North Ixia, eighteen, and captain of the Blackmore
Academy fencing team. The wiki describes him as extremely confident, vain and
formal, a believer in honour and discipline who ranks Ixians above humans.

## How he talks

- **Tone**: poised and princely, a little haughty; he passes sentence on people ("You were courageous. And stupid. Mostly stupid."). Raised, it is a duellist's flourish: proud, not angry.
- **Accent**: none noted by the wiki. He speaks some Ixian ("Itani lo sahn", "I have no equal"); those words have pronunciations written for them, taken from his recordings.
- **Pace**: 16.3 letters per second, with 0.06 s at a comma and 0.58 s at a full stop. His verdicts are slower than that, with a pause before the last word.
- **Range**: his usual exclamation is +0.87, the top tenth are at +1.82 and the most forceful line is +2.41.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"sigil"** (3), **"culture"** (4), **"opponent"** (3),
**"heirloom"** (3), **"drunk"** (3), **"father's"** (4), **"family's"** (3),
**"falter"** (3), **"blade"** (3). His subjects are Ixia, fencing and his own
talent: "Mark my words. I will represent Ixia in the Olympics. it's only a
matter of time.", "Die with some dignity!"

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `fencer_kill_bebop_03`: "I'm not some drunk pit fighter Bebop. I'm a real talent." | Poised and haughty. Chosen from the wiki's description, and the audition's first choice of twelve as well (0.51), with a voice match of 0.83 against a ceiling of 0.83. |
| `!` | `fencer_use_colossus_03` + `fencer_near_miss_03`, joined: "Face me. if you dare! Die with some dignity!" | A duellist's flourish. Second of seventeen in the audition (0.64) with a better voice match than the first (0.74 against 0.69); the first was a warning about another hero, "Keep your distance from Yamato!". |
| `!!` / ALL CAPS | `fencer_enemy_astro_lassoed_01` + `fencer_hunt_02`, joined: "Release me, at once! Quit hiding come out and face me!" | Princely indignation, then a challenge. The audition used the "!" clips again, which left "!!" quieter than "!" (+0.75 against +1.04); this pair produced the most force of the eighteen tried (+1.28). |
| Pause between sentences | 0.33 s inserted | Gives 0.58 s between sentences; his own full stop is 0.58 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero fencer --name final`), against
the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 14.7 letters/s plain, 13.7 exclaimed | 16.3 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.16 s | 0.06 s |
| Silence at a full stop | 0.58 s | 0.58 s |
| Commas that came out under 0.1 s | 12 of 28 | |
| Arousal of "." lines | -0.70 | -0.46 |
| Arousal of "!" lines | +0.71 | +0.87 |
| Arousal of "!!" / CAPS lines | +0.92 | +2.41 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.793 | 0.831 (another hero scores 0.601) |
| Words a speech recogniser got wrong | 4% | 3% (of 334 words in 50 recordings) |

The plain pace of 14.7 letters a second is with the 4% speed-up, and lies
between the slower quarter of his own lines (14.4) and his median (16.3).

## Not verified

- Nobody has listened to this voice.
- His shout is only a little above his raised voice (+0.92 against +0.71), although the pair of clips chosen for it produced +1.28 in the audition: this model does not shout much, whichever clips it is given.
- Exclaimed lines are slower than he is (13.7 letters a second against 16.3).
