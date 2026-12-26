# Warden (`warden`)

Voice actor: Rick D. Wasserman, per the wiki. Sources: deadlock.wiki pages
*Warden*, *Warden/Lore* and *Warden/Quotes*, the game's subtitle file and hero
biography, and measurement of his 1,470 subtitled recordings (39 minutes).

## Who he is

The son of "a lineage of militant alchemists", "trained since birth to be a
supernatural killing machine with one purpose": stopping the Patrons. The wiki
describes him as disciplined, resolute and heroic, humourless (he never
smiles), and miserable underneath.

## How he talks

- **Tone**: stern and commanding. He speaks in rulings ("This isn't about good or evil. It's about survival.") and makes no jokes.
- **Accent**: none noted by the wiki.
- **Pace**: 15.8 letters per second, 0.06 s at a comma, 0.75 s at a full stop. Deliberate; his long lines are slower still.
- **Range**: usual exclamation +0.73, top tenth +1.80, most forceful line +2.82.

## Catch phrases and signature words

Words mostly his, counted against the whole cast (number of his lines in
brackets): **"flask"** (3). Examples: "I'll give my life for the Cause. but
first I'll take yours.", "The Patrons must be stopped. no matter the cost."

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `warden_kill_hornet_02`: "Your vengeance is justified Vindicta. but your time has long since passed." | A ruling, delivered gravely. The audition's clear first of twelve (0.12; the next scored 0.50). |
| `!` | `warden_enemy_ghost_ping_with_swap_01` + `warden_concerned_08`, joined: "Be careful, Geist can swap! This is slipping through our grasp!" | A call across a battlefield. The audition's first choice of seventeen (0.50). |
| `!!` / ALL CAPS | `warden_desperation_power4_03` + `warden_desperation_power4_04`, joined: "This isn't where I die! There's still fight left in me!" | Defiance, not excitement. The audition's first choice as a shout. Three joined shouts ("I'll never give up! Time to be a hero! We must be fearless!") were measured in full for this level, with these lines as "!", and came out quieter (+1.24 against +1.37). |
| Pause between sentences | 0.52 s inserted | Gives 0.75 s between sentences, his own full stop. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero warden --name auto`), against
the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 13.8 letters/s plain, 15.7 exclaimed | 15.8 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.22 s | 0.06 s |
| Silence at a full stop | 0.75 s | 0.75 s |
| Commas that came out under 0.1 s | 2 of 28 | |
| Arousal of "." lines | -0.18 | -0.27 |
| Arousal of "!" lines | +0.90 | +0.73 |
| Arousal of "!!" / CAPS lines | +1.14 | +2.82 (the most forceful) |
| "!" more forceful than the same words with "." | 22 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.738 | 0.794 (another hero scores 0.571) |
| Words a speech recogniser got wrong | 4% | 4% (of 291 words in 50 recordings) |

All three clips are the audition's, so the table is from the evaluation his
own job ran, with the pause between sentences then raised from 0.45 s to the
0.52 s it asked for. Plain chat is at the pace of his slower lines. The shout
is modest, and two of 24 exclaimed lines were no louder than their plain
twins.

## Not verified

Nobody has listened to this voice. The shout is the part to check: it is not
much above his raised voice, and no arrangement of his short shouts tried did
better. Whether plain chat sounds stern and humourless is for an ear to say.
