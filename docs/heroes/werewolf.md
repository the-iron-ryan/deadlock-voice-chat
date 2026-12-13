# Silver (`werewolf`)

Voice actor: Erica Lindbeck, per the wiki. Sources: deadlock.wiki pages
*Silver*, *Silver/Lore* and *Silver/Quotes*, the game's subtitle file and hero
biography, and measurement of her 1,790 subtitled recordings (46 minutes).

## Who she is

A bounty hunter and a werewolf. The game's biography: "Lilah Silver is a mess.
She drinks too much, she smokes too much, and the less is said about her
personal life the better", but she has made a career of it, "and while she
would like to think that her successes are solely because she has incredible
intuition, the fact that she's a werewolf doesn't hurt". The wiki describes
her as snarky, tired and self-destructive, usually hung over: "New York's
misanthrope lycanthrope".

## How she talks

- **Tone**: a dry, weary drawl that undercuts itself: "This should be easy. It
  won't be. but I'm really good at lying to myself.", "I'm doing this for
  money, and. Well. Just money." Her temper snaps rather than builds.
- **Accent**: Southern, Appalachian: the wiki says the actress modelled it on
  her North Carolina childhood.
- **Pace**: 18.3 letters per second, with 0.06 s at a comma and 0.62 s at a
  full stop. One of the fastest talkers in the cast when she is not being
  sardonic; the sardonic lines are slower, with pauses.
- **Range**: her usual exclamation is +0.89, the top tenth are at +1.42 and
  the most forceful line is +1.80.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"abe"** (6), **"shouldn't've"** (4), **"rent"** (4),
**"whiskey"** (3). Money, drink and bad decisions: "Hey, I love bad life
choices as much as the next gal", "Only one of us is making a salary and it
sure as hell ain't me.", "You get kicked out of brunch one time and everyone
thinks they know you", "Get back here you coward!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `werewolf_upgrade_power1_10`: "I threw these at Vyper so many times she started carrying 'em around herself." | Dry and tired: a joke told flat. Chosen from the wiki's description. Second of fourteen in the audition (0.35) and one of the two closest to her own plain level (-0.50 against -0.55); the first (0.30) is a flatter line. |
| `!` | `werewolf_outnumbered_01` + `werewolf_desperation_power4_02`, joined: "Damn it there's too many of 'em! You're not giving me any choice!" | Her temper snapping. Fifth of eighteen in the audition (0.92); the first (0.68) came out as loud as the shout, which left nothing above it. |
| `!!` / ALL CAPS | `werewolf_enemy_astro_lassoed_01` + `werewolf_enemy_astro_bounce_escape_01`, joined: "Holliday put me down! Get back here you coward!" | The most forceful she produced of the eighteen tried (+1.35). The audition's choice measured +1.18 in the full check, level with its "!" (+1.14). |
| Pause between sentences | 0.41 s inserted | Gives 0.62 s between sentences; her own full stop is 0.62 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero werewolf --name final`),
against the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 17.5 letters/s plain, 17.9 exclaimed | 18.3 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.22 s | 0.06 s |
| Silence at a full stop | 0.62 s | 0.62 s |
| Commas that came out under 0.1 s | 7 of 28 | |
| Arousal of "." lines | -0.59 | -0.55 |
| Arousal of "!" lines | +0.64 | +0.89 |
| Arousal of "!!" / CAPS lines | +1.28 | +1.80 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.725 | 0.789 (another hero scores 0.587) |
| Words a speech recogniser got wrong | 6% | 6% (of 293 words in 50 recordings) |

With the 8% speed-up, plain and exclaimed chat are both at her pace (17.5 and
17.9 letters a second against a median of 18.3; before it, 15.1 and 15.9),
plain chat is at her own level (-0.59 against -0.55), sentences are spaced as
hers are (0.64 s against 0.62 s), there are no glitched takes in 84, and a
recogniser gets 6% of the words wrong, the same as on her real recordings. "!"
and "!!" are now clearly apart (+0.64 and +1.28); with the audition's picks
they were level.

## Not verified

Nobody has listened to this voice. The wiki describes a Southern accent, and
nothing here measures whether it came through. "!" comes out below her usual
exclamation (+0.64 against +0.89). Voice match is 0.73 against a ceiling of
0.79.
