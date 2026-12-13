# Nurse Harrow (`nurse`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *Nurse
Harrow*, *Nurse Harrow/Lore* and *Nurse Harrow/Quotes*, the game's subtitle
file and hero biography, and measurement of her 1,757 subtitled recordings (51
minutes).

## Who she is

"A respected pillar at the Marble Hill Possession Ward", who "has dedicated
her life to combating the horrors of supernatural possession. A blend of care,
severity, and detached pragmatism; Harrow has been called a saint by some of
her patients, and a cruel governess by others. Both are probably true." (the
game's biography). She keeps her patients' pain in her medical bag. The wiki
describes a Victorian governess: stern, direct and brutally honest, with no
jokes, no small talk and a terrible bedside manner, who cares underneath.

## How she talks

- **Tone**: crisp, severe and clinical: "I don't particularly care if you like
  me or not. I am effective and I deliver results.", "Follow my instructions
  and survive. or ignore them and die. It's your choice." Raised, it is a
  reprimand.
- **Accent**: Received Pronunciation British, per the wiki.
- **Pace**: 15.3 letters per second, with 0.10 s at a comma and 0.68 s at a
  full stop. Measured: she pronounces a sentence like a diagnosis.
- **Range**: her usual exclamation is +0.92, the top tenth are at +1.87 and
  the most forceful line is +2.49.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"leeches"** (8), **"medicine"** (9), **"patients"** (5),
**"resisting"** (4), **"rounds"** (3), **"humors"** (3), **"consequences"**
(5), **"insolent"** (3), **"treatment"** (4), **"agony"** (3), **"william"**
(4), **"methods"** (4). Treatment and control: "I am. proficient, in the
application of leeches.", "You don't get to play God Seven. that's my job.",
"And once again. death obeys me.", "You disgust me!", "Face death with
courage!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `nurse_select_04`: "I don't particularly care if you like me or not. I am effective and I deliver results." | Crisp and severe: she says what she thinks of your opinion of her. Chosen from the wiki's description, and the audition's first choice of thirteen as well (0.03), with a voice match of 0.82. |
| `!` | `nurse_use_power5_10` + `nurse_desperation_power5_03` + `nurse_kill_viper_02`, joined: "Get out of my sight! You have no power here! You disgust me!" | A governess's reprimand. The audition's choice by measurement ("Perhaps an octopus. Kids love cephalopods.") left "!" no more forceful than "." in the full check (-0.07). Of the seventeen sets tried only two came out clearly forceful (+0.89 and +0.93; the next reached +0.19), and this is the one that scolds. |
| `!!` / ALL CAPS | `nurse_desperation_power6_01` + `nurse_use_power5_10` + `nurse_desperation_power5_03`, joined: "Face death with courage! Get out of my sight! You have no power here!" | The other of the two sets that came out forceful, and the stronger (+1.16 in the audition). |
| Pause between sentences | 0.43 s inserted | Gives 0.67 s between sentences; her own full stop is 0.68 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero nurse --name final`), against
the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 13.6 letters/s plain, 14.1 exclaimed | 15.3 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.24 s | 0.10 s |
| Silence at a full stop | 0.67 s | 0.68 s |
| Commas that came out under 0.1 s | 3 of 28 | |
| Arousal of "." lines | -0.32 | -0.39 |
| Arousal of "!" lines | +0.48 | +0.92 |
| Arousal of "!!" / CAPS lines | +0.74 | +2.49 (the most forceful) |
| "!" more forceful than the same words with "." | 22 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.724 | 0.800 (another hero scores 0.590) |
| Words a speech recogniser got wrong | 4% | 5% (of 354 words in 50 recordings) |

Plain chat is at her own level (-0.32 against -0.39) and inside her range of
pace (13.6 letters a second; a quarter of her lines are slower than 13.5 and
her median is 15.3). Full stops are spaced as hers are (0.67 s against 0.68
s), there are no glitched takes in 84, and a recogniser gets 4% of the words
wrong against 5% on her real recordings. With the reprimand clips "!" is more
forceful than "." in 22 of 24 pairs (+0.48) and "!!" is above that (+0.74);
with the audition's picks "!" was no more forceful than "." (-0.07).

## Not verified

Nobody has listened to this voice. The wiki describes a Received Pronunciation
accent, and nothing here measures whether it came through. Her raised levels
are modest: "!" comes out at +0.48 against her usual +0.92, and "!!" at +0.74
where her most forceful line is +2.49. Commas are held longer than hers (0.24
s against 0.10 s). Voice match is 0.72 against a ceiling of 0.80; it was 0.78
with the audition's calmer clips.
