# Celeste (`unicorn`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *Celeste*,
*Celeste/Lore* and *Celeste/Quotes*, the game's subtitle file and hero
biography, and measurement of her 1,798 subtitled recordings (54 minutes).

## Who she is

"The Dazzling Celeste", a Coney Island sideshow star and, in secret, a real
unicorn who hides "in plain sight at a Coney Island Side Show where most folk
would assume her appearance was just part of an act" (the game's biography).
What gets her up in the morning is "the found family she's made at work":
Keruba the Mermaid, Blockhead Lenny, Chickenwing, Ted. One of them sold part
of their soul to cover a gambling debt, and she is in the ritual to get it
back. The wiki describes her as warm and showbiz, quick to compliment other
women, unhappy about hurting people, and protective of misfits.

## How she talks

- **Tone**: friendly carny patter, talking to you like one of the crew: "She
  was a cutie. Evil. But great hair.", "Tell ya what Wraith, forget the marker
  on Dutch, and I'll stop kicking your ass." On stage she sparkles.
- **Accent**: the wiki: she "seems to have a Brooklyn accent".
- **Pace**: 16.2 letters per second, with 0.06 s at a comma and 0.64 s at a
  full stop.
- **Range**: her usual exclamation is +0.98, the top tenth are at +1.74 and
  the most forceful line is +2.23. Her loudest lines are the names of her
  tricks, called out to a crowd ("Prismatic knives!", "Shine bright!").

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"light"** (14), **"sideshow"** (7), **"audience"** (4),
**"coney"** (6), **"sol"** (3), **"gary"** (3), **"nope"** (3), **"horn"**
(3). The show and her people: "I took this out of my routine after causing too
many concussions.", "I am not divine. but I am powerful.", "I can't be afraid
of who I am and what I can do.", "Oh you had this whole gothic masquerade
thing goin!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `unicorn_kill_ghost_01`: "She was a cutie. Evil. But great hair." | Warm showbiz patter, and a compliment even for an enemy. Chosen from the wiki's description, and joint first of nineteen in the audition as well (0.20). |
| `!` | `unicorn_match_start_unicorn_vampirebat_convo01_03`: "Oh you had this whole gothic masquerade thing goin!" | Delighted, not angry: she is admiring the costume. Chosen from the wiki's description, and the audition's first choice of seventeen as well (0.52). |
| `!!` / ALL CAPS | `unicorn_use_power4_17` + `unicorn_use_power4_13` + `unicorn_use_power4_28`, joined: "Conjuring light! Prismatic knives! Shine bright!" | Showtime: the cries of her act, back to back. Third of seventeen in the audition (1.13) and the most forceful of them (+2.05); the first choice (0.99) was two call-outs about other heroes, "Get back here Sheriff! They can't escape Yamato!". |
| Pause between sentences | 0.34 s inserted | Gives 0.64 s between sentences; her own full stop is 0.64 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero unicorn --name final`),
against the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 15.0 letters/s plain, 16.3 exclaimed | 16.2 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.25 s | 0.06 s |
| Silence at a full stop | 0.64 s | 0.64 s |
| Commas that came out under 0.1 s | 3 of 28 | |
| Arousal of "." lines | -0.53 | -0.54 |
| Arousal of "!" lines | +1.05 | +0.98 |
| Arousal of "!!" / CAPS lines | +2.15 | +2.23 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.724 | 0.811 (another hero scores 0.494) |
| Words a speech recogniser got wrong | 2% | 6% (of 328 words in 50 recordings) |

Plain chat is at her own level (-0.53 against -0.54) and within her pace (15.0
letters a second, between the slower quarter of her own lines at 14.6 and her
median of 16.2), "!" is at hers (+1.05 against +0.98), sentences are spaced
exactly as hers are (0.64 s), there are no glitched takes in 84, and a
recogniser gets 2% of the words wrong against 6% on her real recordings. With
her stage cries as the shout, "!!" went from +1.75 to +2.15, close to her most
forceful line.

## Not verified

Nobody has listened to this voice. The wiki says she "seems to have a Brooklyn
accent", and nothing here measures whether it came through. Voice match is
0.72 against a ceiling of 0.81. Her commas come out longer than hers (0.25 s
against 0.06 s).
