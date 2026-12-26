# Celeste (`unicorn`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *Celeste*,
*Celeste/Lore* and *Celeste/Quotes*, the game's subtitle file and hero
biography, and measurement of her 1,798 subtitled recordings (54 minutes).

## Who she is

"The Dazzling Celeste", a Coney Island sideshow star who is secretly a real
unicorn. The wiki describes her as warm and showbiz, quick to compliment other
women, unhappy about hurting people, and protective of her found family of
misfits.

## How she talks

- **Tone**: friendly carny patter, as if you were one of the crew ("She was a
  cutie. Evil. But great hair."). On stage she sparkles.
- **Accent**: the wiki says she "seems to have a Brooklyn accent".
- **Pace**: 16.2 letters per second, 0.06 s at a comma, 0.64 s at a full stop.
- **Range**: usual exclamation +0.98, top tenth +1.74, most forceful line
  +2.23. Her loudest lines are the names of her tricks, called to a crowd.

## Catch phrases and signature words

Words mostly hers, counted against the whole cast (number of her lines in
brackets): **"light"** (14), **"sideshow"** (7), **"coney"** (6),
**"audience"** (4), **"sol"** (3), **"gary"** (3), **"nope"** (3), **"horn"**
(3). Examples: "I took this out of my routine after causing too many
concussions.", "I am not divine. but I am powerful."

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `unicorn_kill_ghost_01`: "She was a cutie. Evil. But great hair." | Warm showbiz patter, matching the wiki's description. Joint first of nineteen in the audition (0.20). |
| `!` | `unicorn_match_start_unicorn_vampirebat_convo01_03`: "Oh you had this whole gothic masquerade thing goin!" | Delighted, not angry, matching the wiki's description. The audition's first choice of seventeen (0.52). |
| `!!` / ALL CAPS | `unicorn_use_power4_17` + `unicorn_use_power4_13` + `unicorn_use_power4_28`, joined: "Conjuring light! Prismatic knives! Shine bright!" | The cries of her act. Third of seventeen in the audition (1.13) and the most forceful of them (+2.05). The first choice (0.99) was two call-outs about other heroes, "Get back here Sheriff! They can't escape Yamato!". |
| Pause between sentences | 0.34 s inserted | Gives 0.64 s between sentences, her own full stop. |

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

The plain pace of 15.0 sits between the slower quarter of her own lines (14.6)
and her median (16.2). Using her stage cries as the shout raised "!!" from
+1.75 to +2.15.

## Not verified

Nobody has listened to this voice. Nothing here measures whether the Brooklyn
accent came through. Her commas come out longer than hers (0.25 s against
0.06 s).
