# Victor (`frank`)

Voice actor: Jason Spisak, per the wiki. Sources: deadlock.wiki pages
*Victor*, *Victor/Lore* and *Victor/Quotes*, the game's subtitle file and hero
biography, and measurement of his 1,856 subtitled recordings (50 minutes).

## Who he is

A man made of other people, who "woke up on a mortuary table with no
knowledge of his creator" and is in constant pain from the lightning that
keeps him alive. The wiki describes him as brooding and full of existential
dread, but grounded and logical.

## How he talks

- **Tone**: low, weary and mournful, with a dry streak: "I'm a little busy dealing with existential dread right now." When he is loud it is pain, never cheer.
- **Accent**: none noted by the wiki. One of the deepest voices in the cast (median pitch 107 Hz).
- **Pace**: 16.1 letters per second, with 0.06 s at a comma and 0.60 s at a full stop.
- **Range**: his usual exclamation is +0.77, the top tenth are at +1.68 and the most forceful line is +2.43.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"stitches"** (3), **"ma'am"** (5), **"mass"** (3),
**"belonged"** (3). His subjects are pain and not dying: "I don't fear pain. I
weaponize it.", "I always come back. Always."

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `frank_last_one_standing_02`: "I'm the last one standing. no surprise there." | Weary and dry. Chosen from the wiki's description. Sixth of thirteen in the audition (0.80) with one of the best voice matches (0.81); the audition's first choice (0.64) made plain chat quicker than he speaks (17.1 letters a second against his 16.1). |
| `!` | `frank_killstreak_high_01` + `frank_use_power3_05`, joined: "Don't you get it. I can't die! I can control the pain!" | Pain turned outward, which is what his raised voice is. The audition's first choice of sixteen (0.70). |
| `!!` / ALL CAPS | `frank_use_power3_05` + `frank_enemy_krill_grabbed_03`, joined: "I can control the pain! Get this mole off me!" | Pain, then an outburst. The audition used the "!" clips again, which left "!!" no louder than "!" (+0.70 for both); this pair was its second choice of sixteen and produced +1.40. |
| Pause between sentences | 0.37 s inserted | Gives 0.60 s between sentences; his own full stop is 0.60 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero frank --name final`), against
the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 15.5 letters/s plain, 14.5 exclaimed | 16.1 letters/s |
| Silence where nothing is written | 0.06 s | 0.04 s |
| Silence at a comma | 0.13 s | 0.06 s |
| Silence at a full stop | 0.60 s | 0.60 s |
| Commas that came out under 0.1 s | 11 of 28 | |
| Arousal of "." lines | -0.81 | -0.23 |
| Arousal of "!" lines | +0.70 | +0.77 |
| Arousal of "!!" / CAPS lines | +1.52 | +2.43 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.740 | 0.814 (another hero scores 0.578) |
| Words a speech recogniser got wrong | 5% | 5% (of 331 words in 50 recordings) |

The plain pace of 15.5 letters a second lies between the slower quarter of
his own lines (14.4) and his median (16.1). With the shout clips changed, "!!"
went from +0.70 to +1.52.

## Not verified

- Nobody has listened to this voice.
- Plain chat comes out flatter than his usual line (-0.81 against -0.23): the plain clip was chosen for his weariness, and no figure here says whether that reads as weary or as lifeless.
- Voice match is 0.74 against a ceiling of 0.81.
