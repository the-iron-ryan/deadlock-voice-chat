# Holliday (`astro`)

Voice actor: Melanie Minichino, per the wiki. Sources: deadlock.wiki pages
*Holliday*, *Holliday/Lore* and *Holliday/Quotes*, the game's subtitle file
and hero biography, and measurement of her 1,893 subtitled recordings (58
minutes).

## Who she is

A small-town sheriff from Macomb, Illinois, and Doc Holliday's granddaughter.
The game's biography: "There are people who spent their whole lives dreaming
about moving to New York. Holliday isn't one of those people." She was content
in a job where she only used her gun for trick shooting at the county fair,
until the murders; she tracked the killer, a travelling folk musician the
papers called the Troubadour, and he "exploded into a murder of crows and flew
away". She has followed him to New York. The wiki describes her as emotionally
closed off: she dislikes small talk and big cities, has not slept properly
since, and takes the job seriously.

## How she talks

- **Tone**: dry and tired, a lawwoman who has stopped being surprised: "Great,
  now there's blood on my boots. Those were a gift.", "Wraith. I hate you as a
  person. but, love you as a teammate."
- **Accent**: none noted by the wiki; Midwestern by birth, with a sheriff's
  dropped g's ("Wranglin' 'em!").
- **Pace**: 15.6 letters per second, with 0.08 s at a comma and 0.64 s at a
  full stop.
- **Range**: her usual exclamation is +0.81, the top tenth are at +1.38 and
  the most forceful line is +1.76. She does not shout so much as call out.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"law"** (14), **"barrel"** (6), **"illinois"** (3),
**"drag"** (3), **"backup"** (3). The law and the Troubadour: "I'm not leaving
New York until I stop the Troubadour.", "Sheriff's not just a fancy title. I
know how to back it up.", "You're not above the law Shiv. You're just a shitty
biker.", "I got something for ya!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `astro_melee_kill_04`: "Great, now there's blood on my boots. Those were a gift." | Dry and tired, the sheriff the wiki describes. Picked from her lines for that, and then the audition's clear first of thirteen (0.10; the next scored 0.27), with the best voice match (0.80). |
| `!` | `astro_use_power4_08` + `astro_use_power2_01`, joined: "Take 'em out before they escape! Setting up a bounce pad!" | Two calls from a gunfight. The audition's first choice of sixteen (0.24); the pairs chosen for the character scored next (0.31 to 0.52) and one of them is the shout. |
| `!!` / ALL CAPS | `astro_angry_08` + `astro_use_power1_09` + `astro_use_power4_10`, joined: "That's it! I got something for ya! Shoot 'em before they escape!" | Her angriest line ("That's it!") and two gunfight calls. Chosen for the character and level first in the audition (0.93). Her loud lines are all under two seconds, so three are joined. |
| Pause between sentences | 0.39 s inserted | Gives 0.64 s between sentences; her own full stop is 0.64 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero astro --name auto`), against
the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 15.0 letters/s plain, 16.7 exclaimed | 15.6 letters/s |
| Silence where nothing is written | 0.06 s | 0.04 s |
| Silence at a comma | 0.30 s | 0.08 s |
| Silence at a full stop | 0.64 s | 0.64 s |
| Commas that came out under 0.1 s | 4 of 28 | |
| Arousal of "." lines | -0.58 | -0.50 |
| Arousal of "!" lines | +0.90 | +0.81 |
| Arousal of "!!" / CAPS lines | +1.19 | +1.76 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.772 | 0.800 (another hero scores 0.574) |
| Words a speech recogniser got wrong | 5% | 5% (of 319 words in 50 recordings) |

Close to her on everything: pace, pauses and all three levels. Exclaimed lines
are a little quicker than her median (16.7 against 15.6 letters a second),
inside her usual range. The table was measured with 0.34 s between sentences;
0.39 s is the value that measurement asked for, and the full-stop row allows
for it.

## Not verified

Nobody has listened to this voice. The shout is the part to check: it is
modest (+1.19; she never gets very loud) and made from three clips of about a
second and a half. Whether a Midwestern sheriff comes through is for an ear to
say; no accent is measured here.
