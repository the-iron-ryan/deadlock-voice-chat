# Paige (`bookworm`)

Voice actor: Jacqueline Emerson, per the wiki. Sources: deadlock.wiki pages
*Paige*, *Paige/Lore* and *Paige/Quotes*, the game's subtitle file and hero
biography, and measurement of her 1,546 subtitled recordings (44 minutes).

## Who she is

"The daughter of a rare book dealer, Paige grew up in a loving home that
prioritized kindness, magic, and storytelling" (the game's biography). Her
younger brother Bryce rebelled against all of it and was thrown out of the
house; she has not seen him since. She "grew to become a talented
bibliomancer, making a living as a storyteller reading at libraries across the
five boroughs". The wiki describes her as chipper, optimistic and kind,
nervous, a rambler, full of literary references; she says "butterscotch" where
others swear and sees herself as the heroine of the story.

## How she talks

- **Tone**: bright and breathless. She thinks out loud, corrects herself and
  gets carried away: "This is like my own, personal. adventure story.", "Don't
  you get it I'm the protagonist. I always win!" When she is loud it is
  delight or alarm, not anger.
- **Accent**: none noted by the wiki.
- **Pace**: 16.8 letters per second, with 0.10 s at a comma and 0.44 s at a
  full stop. Fast when she is enthusiastic, which is most of the time, with a
  short full stop.
- **Range**: her usual exclamation is +0.87, the top tenth are at +1.55 and
  the most forceful line is +2.34.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"lake"** (7), **"dragon"** (5), **"arthur"** (5),
**"knights"** (4), **"lancelot"** (3), **"heroes"** (3), **"arthurian"** (3).
Books and knights: "Sorry I'm a little late, had to finish the chapter I was
on!", "You just got knocked out by Arthur Pendragon!", "It's Saint Crispin's
Day baby!", "Butterscotch! They were right here!", "She has a cat, she can't
be evil!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `bookworm_upgrade_power3_04`: "It's not easy to land but, man is it satisfying when I do." | Bright and pleased with herself: the heroine enjoying her own story. Chosen from the wiki's description. The audition's first choice (0.44) measured as well but is a worried line ("He's going to be back and he'll be looking for retribution."); this one was fourth of fourteen (0.51) and matched her voice better (0.73 against 0.71). |
| `!` | `bookworm_melee_kill_04` + `bookworm_hunt_03`, joined: "You just got knocked out by Arthur Pendragon! Butterscotch! They were right here!" | Delight, then her own word for frustration ("Butterscotch!"). The audition's first choice of fifteen (0.25). |
| `!!` / ALL CAPS | `bookworm_use_power3_01` + `bookworm_use_power4_10` + `bookworm_use_power4_08`, joined: "I call on the lady of the lake! Fight for Avalon! I'll save the day!" | Her three battle cries back to back. The audition's first choice of fifteen (1.09). |
| Pause between sentences | 0.25 s inserted | Gives 0.44 s between sentences; her own full stop is 0.44 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero bookworm --name final`),
against the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 16.7 letters/s plain, 15.0 exclaimed | 16.8 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.26 s | 0.10 s |
| Silence at a full stop | 0.44 s | 0.44 s |
| Commas that came out under 0.1 s | 4 of 28 | |
| Arousal of "." lines | -0.29 | -0.45 |
| Arousal of "!" lines | +0.95 | +0.87 |
| Arousal of "!!" / CAPS lines | +1.62 | +2.34 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.739 | 0.794 (another hero scores 0.537) |
| Words a speech recogniser got wrong | 6% | 5% (of 352 words in 50 recordings) |

Plain chat sits at her own pace (16.7 letters a second against 16.8) and near
her own level, "!" and "!!" step up clearly (+0.95 and +1.62), there are no
glitched takes in 84, and a recogniser gets 6% of the words wrong against 5%
on her real recordings. Her commas come out longer than hers (0.26 s against
0.10 s).

## Not verified

Nobody has listened to this voice. Her brightness is the point of her and no
figure here measures it: the plain clip was chosen for it over one that scored
better. Voice match is 0.74 against a ceiling of 0.79.
