# Kelvin (`kelvin`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *Kelvin*,
*Kelvin/Lore* and *Kelvin/Quotes*, the game's subtitle file and hero
biography, and measurement of his 1,935 subtitled recordings (65 minutes).

## Who he is

"A famed adventuring scientist" (the game's biography) who led an Arctic
expedition from which nobody came back, and was found frozen and revived
with no memory of it. The wiki describes him as confident and optimistic,
calling people "friends", somewhat vain, blunt and a little sanctimonious.

## How he talks

- **Tone**: hearty and warm, an explorer giving a talk; courteous even to people he has just killed ("Today we are enemies, but. hopefully tomorrow. we shall be allies.").
- **Accent**: the wiki: he "seems to have a Scandinavian accent".
- **Pace**: measured at 14.6 letters per second, with 0.06 s at a comma and 0.68 s at a full stop.
- **Range**: his usual exclamation is +0.86, the top tenth are at +1.65 and the most forceful line is +2.48.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"hurry"** (3), **"ettrick"** (4). "Friends" and courage:
"Don't worry friends. I'll do my best to slow them down." and "Flesh to,
iron!"

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `kelvin_kill_astro_03`: "We're all looking for answers Holliday. sadly, you won't be getting yours today." | Warm and kindly even to an enemy. Chosen from the wiki's description and also the audition's clear first of sixteen (0.19; the next scored 0.32), at his pace and as close to his voice as any (0.80). |
| `!` | `kelvin_angry_10` + `kelvin_hunt_02`, joined: "I, never give up! Come out and face me with courage!" | Hearty bravado. The audition's first choice of the raised candidates (0.31). |
| `!!` / ALL CAPS | `kelvin_use_unstoppable_01` + `kelvin_kill_anyhero_08`, joined: "They can't stop me! Admit it! You're outmatched!" | As loud as the audition's pick (+1.75 against +1.82, "For god's sake die! They can't stop me!") and closer to his voice (0.77 against 0.71), without the exasperation. |
| Pause between sentences | 0.43 s inserted | Gives 0.67 s between sentences; his own full stop is 0.68 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero kelvin --name final`), against
the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 13.4 letters/s plain, 13.4 exclaimed | 14.6 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.34 s | 0.06 s |
| Silence at a full stop | 0.67 s | 0.68 s |
| Commas that came out under 0.1 s | 4 of 28 | |
| Arousal of "." lines | -0.19 | -0.37 |
| Arousal of "!" lines | +0.96 | +0.86 |
| Arousal of "!!" / CAPS lines | +1.69 | +2.48 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.797 | 0.809 (another hero scores 0.666) |
| Words a speech recogniser got wrong | 6% | 7% (of 326 words in 50 recordings) |

The closest voice match of his batch. Being a little slower than his median
and a little livelier on plain lines was accepted as suiting an explorer
holding forth.

## Not verified

Nobody has listened to this voice. The accent is the thing to check: the wiki
hears Scandinavian in him, and nothing here measures an accent. It comes from
training on his lines and no setting can add it.
