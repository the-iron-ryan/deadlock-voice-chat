# Sinclair (Henry) (`magician`)

Voice actor: not confirmed on the wiki. Sinclair is two people in one body;
this page is Henry, the voice the hero starts every match with. Savannah has
her own page (`magician_savannah`). Sources: deadlock.wiki pages *Sinclair*,
*Sinclair/Lore* and *Sinclair/Quotes*, the game's subtitle file and hero
biography, and measurement of his 517 subtitled recordings (10 minutes).

## Who he is

Two stage magicians, married and dead. The game's biography: Henry's parents
thought him "too young and impulsive to mess with real magic, and so they gave
him a deck of cards"; he met Savannah in high school, proposed at prom, and
they had "a blood mystic bind their souls for eternity". Then an on-stage
accident killed them both. "Henry claims Savannah was out of position.
Savannah says Henry didn't wait for his cue." Bound together, neither can move
on: "Now a bickering pair of ghosts", sharing one body and taking turns to
drive it. In the game the body speaks as one of them and swaps to the other
each time it dies. The wiki calls Henry ("Henry the Magnificent") the livelier
of the two.

## How he talks

- **Tone**: a showman's patter with a husband's grievances: "I'd say we'll do
  our best but Savannah consistently gives it thirty-five percent.", "Misery
  doesn't love company, company is misery.", "Please hold your applause!"
- **Accent**: none noted by the wiki.
- **Pace**: 18.9 letters per second, with 0.10 s at a comma and 0.52 s at a
  full stop. The fastest talker in the cast.
- **Range**: his usual exclamation is +0.72, the top tenth are at +1.32 and
  the most forceful line is +2.15. He has under ten minutes of recordings,
  nine tenths of them pings, and only two lines outside the pings longer than
  three seconds.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"savannah"** (15), **"magnificent"** (3), **"bolt"** (3). The
act and the marriage: "I am henry the magnificent!", "Introducing the
spectacular Savannah!", "Now for the grand finale.", "Us? I'll be doing ninety
percent of the work.", "Obviously. I married you."

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `magician_henry_select_09`: "I'd say we'll do our best but Savannah consistently gives it thirty-five percent." | Sardonic about Savannah. Chosen from the wiki's description, and the audition's first choice of six as well (0.24). |
| `!` | `magician_henry_use_power4_07` + `magician_henry_use_power2_03`, joined: "I am henry the magnificent! Introducing the spectacular Savannah!" | The showman announcing himself. Chosen from the wiki's description, and the audition's first choice of ten as well (0.47). It comes out at his own level in the full check (+0.69 against +0.72). |
| `!!` / ALL CAPS | `magician_henry_use_power2_10` + `magician_henry_ping_stay_together` + `magician_henry_ping_attack_enemy` + `magician_henry_ping_defend_base_01`, joined: "Savannah! Stay together! Let's take out the enemy! Defend the base!" | His long lines are all at one level: the audition's choice left "!!" level with "!" in the full check (+0.74 for both), and the best other set of long lines reached +0.93. His loudest recordings are under a second long, three of these four of them pings; joined, they give +1.56. The cost is voice match on shouted lines, 0.66 against 0.71 with the long lines (real clips 0.81). |
| Pause between sentences | 0.33 s inserted | Gives 0.53 s between sentences; his own full stop is 0.52 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero magician --name final`),
against the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 18.8 letters/s plain, 16.5 exclaimed | 18.9 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.26 s | 0.10 s |
| Silence at a full stop | 0.53 s | 0.52 s |
| Commas that came out under 0.1 s | 1 of 28 | |
| Arousal of "." lines | -0.53 | -0.54 |
| Arousal of "!" lines | +0.69 | +0.72 |
| Arousal of "!!" / CAPS lines | +1.56 | +2.15 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.743 | 0.807 (another hero scores 0.602) |
| Words a speech recogniser got wrong | 7% | 3% (of 288 words in 49 recordings) |

With the 3% slow-down plain chat is at his pace and at his level (18.8 letters
a second against a median of 18.9; -0.53 against -0.54). "!" is at his usual
exclamation (+0.69 against +0.72) and "!!" is well above it (+1.56). Sentences
are spaced as his are (0.53 s against 0.52 s), and there are no glitched takes
in 84. In a match, a chat message from Sinclair is spoken whole by Henry or by
Savannah, picked at random for each message; choosing "Sinclair (Henry)" in
the chat page always gives Henry.

## Not verified

Nobody has listened to this voice. It was trained on under ten minutes of
recordings, where most heroes have about fifty; nothing measured shows the
lack, which is not the same as it sounding right. A recogniser gets 7% of the
words wrong against 3% on his real recordings (one take of each of 21 lines,
so about four words more). Exclaimed lines are slower than his own (16.5
letters a second against 18.9), and commas are held longer (0.26 s against
0.10 s). The shout is built from pings and may not sound like the same man
raising his voice: shouted lines match his voice at 0.66 where plain lines
score 0.77. Voice match overall is 0.74 against 0.81; the real clips it is
compared with were also trained on, because none of his held-out clips is long
enough.
