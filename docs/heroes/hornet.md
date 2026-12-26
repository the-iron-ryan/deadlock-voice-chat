# Vindicta (`hornet`)

Voice actor: Eden Riegel. Sources: deadlock.wiki pages *Vindicta*,
*Vindicta/Lore* and *Vindicta/Quotes*, the game's subtitle file, and
measurement of her 1,505 subtitled recordings (43 minutes).

## Who she is

A ghost with a sniper rifle: a child hanged at Salem who came back two
hundred years later and hunts the bloodline of the judge who killed her,
John Hathorne. The wiki: "jaded and pragmatic with a single-minded drive for
revenge". Her one friend is Grey Talon, whom she calls Wesley.

## How she talks

- **Accent**: British (wiki), as a descendant of early English colonists.
- **Tone**: cold, dry, unimpressed; she does not banter, she dismisses ("shut up and swing your bat"). She is warm only about Wesley.
- **Voice**: a faint ghostly ring on every line, dying away in about a quarter of a second, which the model reproduces.
- **Pace**: quick and flat inside a sentence at 16.6 letters per second, with no pause at commas (0.06 s) and a long 0.74 s at a full stop.
- **Range**: her conversation rarely rises. Of her 69 lines at +1.5 or above, 50 are pings ("Let's take out Shiv!"), and nearly all of them last under two seconds.

## Catch phrases and signature words

Counted against the rest of the cast: **"Hathorne"**, **"Wesley"** (14
lines), **"revenge"**, **"crows"** ("Let's see how they deal with a murder
of crows"), **"they killed..."**, **"I won't let..."**, **"the world"**,
**"shut up"**. The wiki's picks: "I'll make the world a better place, one
body at a time." and "If they don't have an Achilles heel, I'll make one."

Pronunciations fixed for her lines: `naivety` (she says "naivete"),
`molemen`, `swordsman`, `pff`.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `hornet_select_05`: "I've been given my chance for revenge, and I won't squander it." | Best of twelve calm clips auditioned: her pace exactly (16.7 letters per second against 16.6) and a real pause at the comma. |
| `!` | `hornet_kill_magician_02` + `hornet_kill_familiar_02`, joined: "I have no time for your petty squabbles. The little night terror is dead." | As raised as her longer lines get. No other candidate outside her pings came out above +0.2. |
| `!!` / ALL CAPS | `hornet_ping_attack_deadpack` + `hornet_ping_use_ability4_09`, joined: "Let's take out the Test Pilot. Ready to take their heads off." | Her shouts are all pings, so two of the longer ones are joined. With the audition's own pick "!!" was no louder than "!" (+0.61 against +0.62); this gives +0.93. A louder join of three pings (+1.58 in the audition) sounded less like her (0.62 against 0.70) and was passed over. |
| Pause between sentences | 0.39 s inserted | Gives 0.75 s between sentences; her own full stop is 0.74 s. |
| Comma retries | 2 | Missed commas went from 10 to 5 of 28. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero hornet`), against the same
measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.06 s | 0.04 s |
| Silence at a comma | 0.33 s | 0.06 s |
| Silence at a full stop | 0.75 s | 0.74 s |
| Commas that came out under 0.1 s | 5 of 28 | |
| Arousal of "." lines | -0.66 | -0.49 |
| Arousal of "!" lines | +0.62 | +0.79 |
| Arousal of "!!" / CAPS lines | +0.93 | +2.32 (her most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.714 | 0.812 (Rat King scores 0.460 against her) |
| Words a speech recogniser got wrong | 4% | |

- Four of the five swallowed commas are in the list "Billy, Haze, Abrams,".
- She comes out quieter than she is at every level, with the three levels close together. That is her conversational self, which most of her lines are; the urgency of her pings is only partly there on "!!".
- By level, similarity is 0.73, 0.72 and 0.70, against 0.82, 0.78 and 0.75 for her real recordings.

## Not verified

Nobody has listened to this voice yet. Similarity is 0.10 under her real
clips, the same shortfall as Rem, the other hero whose recordings carry an
effect. These figures cannot say whether the British accent came through.
"!!" is a step, not a shout.
