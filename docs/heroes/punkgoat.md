# Billy (`punkgoat`)

Voice actor: Ari Kappatos, per the wiki. Sources: deadlock.wiki pages *Billy*,
*Billy/Lore* and *Billy/Quotes*, the game's subtitle file and hero biography,
and measurement of his 1,794 subtitled recordings (52 minutes).

## Who he is

A punk with a goat's head. The game's biography in full: "Billy is a white hot
ball of rage, furious at the very notion of...something. Maybe it's the cops.
Maybe it's magic regulations. Maybe it's the service at the gyro place
downtown. (Not the good one. The other one.) Don't ask him how he got the goat
head." The wiki describes him as hostile and sceptical, a talker, a hater of
the rich and the police who nevertheless pays his taxes and helps people when
it comes to it.

## How he talks

- **Tone**: already irritated. He rants in long run-on sentences and ends on
  an insult: "You know what, you didn't unselect me. I unselected you. Piss
  off.", "Goat horns get zero respect in this city, it's all Ixian this, ram
  horns that." His calm is other heroes' raised voice.
- **Accent**: none noted by the wiki, which ties his look to the Sex Pistols;
  his lines read American ("bro", "y'all", "Long Island"), so none was
  assumed.
- **Pace**: 16.9 letters per second, with 0.08 s at a comma and 0.48 s at a
  full stop. Quick, with a short full stop: one sentence runs into the next.
- **Range**: his usual exclamation is +0.87, the top tenth are at +1.56 and
  the most forceful line is +2.47.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"bat"** (10), **"bro"** (6), **"bullshit"** (8), **"nothin"**
(7), **"horns"** (4), **"pig"** (5), **"map"** (3), **"stooge"** (4),
**"smash"** (4), **"assholes"** (5), **"chain"** (3), **"tells"** (3).
Authority, money and everybody else: "Alright pig, here's the deal.", "Mommy
and daddy ain't gonna save you Apollo!", "I ain't goin' anywhere baby. I am
New York!", "Coney's a joke. Your show's a joke. You're a joke!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `punkgoat_upgrade_power2_07`: "Goat horns get zero respect in this city, it's all Ixian this, ram horns that." | Already irritated, mid-rant, about something nobody else cares about. Chosen from the wiki's description and then the audition's clear first of seventeen (0.01, the best score any clip has had), with the best voice match (0.84). |
| `!` | `punkgoat_kill_kelvin_05`: "You sucked in the arctic, you suck in the city, what are you good at?" | Angry: a rant with a question on the end. The audition's first choice of nineteen (0.15). |
| `!!` / ALL CAPS | `punkgoat_enemy_astro_lassoed_02` + `punkgoat_enemy_astro_lassoed_03`, joined: "Put me down pig! I'm gonna get out of here and I'm gonna kick your ass!" | Furious. The loudest of nineteen candidates (+1.51). The audition's pick was the "!" clip again, and measured in full that left "!!" no louder than "!" (+1.03 against +0.99). |
| Pause between sentences | 0.22 s inserted | Gives 0.48 s between sentences; his own full stop is 0.48 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero punkgoat --name final`),
against the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 15.8 letters/s plain, 16.9 exclaimed | 16.9 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.28 s | 0.08 s |
| Silence at a full stop | 0.48 s | 0.48 s |
| Commas that came out under 0.1 s | 1 of 28 | |
| Arousal of "." lines | -0.36 | -0.34 |
| Arousal of "!" lines | +0.99 | +0.87 |
| Arousal of "!!" / CAPS lines | +1.60 | +2.47 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.800 | 0.820 (another hero scores 0.675) |
| Words a speech recogniser got wrong | 3% | 9% (of 386 words in 50 recordings) |

One of the closest matches of the new heroes: plain chat at his own level,
exclaimed chat exactly at his pace, all but one comma paused at, no glitched
takes, and a voice match of 0.80 against a ceiling of 0.82. A recogniser gets
fewer words wrong than on his real recordings. With the shout clip changed,
"!!" went from +1.03 to +1.60.

## Not verified

Nobody has listened to this voice. He is meant to sound annoyed even when he
is calm, and no figure here says whether he does: the plain clip was chosen
for it. The shout is two short lines joined and sounded least like him of the
three levels in the audition (0.65).
