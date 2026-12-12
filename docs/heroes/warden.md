# Warden (`warden`)

Voice actor: Rick D. Wasserman, per the wiki. Sources: deadlock.wiki pages
*Warden*, *Warden/Lore* and *Warden/Quotes*, the game's subtitle file and hero
biography, and measurement of his 1,470 subtitled recordings (39 minutes).

## Who he is

The son of "a lineage of militant alchemists" who had trained for generations
for a mystic apocalypse and, by the time the portal opened in Central Park,
had stopped believing in it. The game's biography: "Refusing to let the next
generation fall asleep on the job, Warden was trained since birth to be a
supernatural killing machine with one purpose": stopping the Patrons. The wiki
describes him as disciplined, resolute and heroic, humourless (he never
smiles), and miserable underneath.

## How he talks

- **Tone**: stern and commanding. He speaks in rulings: "This isn't about good
  or evil. It's about survival.", "Control the battlefield, and you control
  the war." No jokes.
- **Accent**: none noted by the wiki.
- **Pace**: 15.8 letters per second, with 0.06 s at a comma and 0.75 s at a
  full stop. Deliberate; his long lines are slower still.
- **Range**: his usual exclamation is +0.73, the top tenth are at +1.80 and
  the most forceful line is +2.82.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"flask"** (3). Duty, fear and death: "I'll give my life for
the Cause. but first I'll take yours.", "We must be fearless!", "I was forged
in fire!", "If I die. so be it!", "The Patrons must be stopped. no matter the
cost."

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `warden_kill_hornet_02`: "Your vengeance is justified Vindicta. but your time has long since passed." | A ruling, delivered gravely: the soldier the wiki describes. The audition's clear first of twelve (0.12; the next scored 0.50). |
| `!` | `warden_enemy_ghost_ping_with_swap_01` + `warden_concerned_08`, joined: "Be careful, Geist can swap! This is slipping through our grasp!" | A call across a battlefield. The audition's first choice of seventeen (0.50). |
| `!!` / ALL CAPS | `warden_desperation_power4_03` + `warden_desperation_power4_04`, joined: "This isn't where I die! There's still fight left in me!" | His Last Stand lines: defiance, not excitement. The audition's first choice as a shout. A war cry of three joined shouts ("I'll never give up! Time to be a hero! We must be fearless!") was measured in full for this level, with these lines as "!", and came out the quieter of the two (+1.24 against +1.37), so the audition's arrangement stands. |
| Pause between sentences | 0.52 s inserted | Gives 0.75 s between sentences; his own full stop is 0.75 s. |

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
0.52 s it asked for. Plain chat is at his slower lines' pace, exclaimed chat
at his median, and a recogniser does as well on him as on his real recordings.
His shout is modest (+1.14 against a top of +2.82), and two of 24 exclaimed
lines were no louder than their plain twins.

## Not verified

Nobody has listened to this voice. The shout is the part to check: it is not
much above his raised voice, and no arrangement of his short shouts tried here
did better. He is meant to sound stern and humourless; whether plain chat does
is for an ear to say.
