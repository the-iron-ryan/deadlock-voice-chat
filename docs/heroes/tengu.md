# Ivy (`tengu`)

Voice actor: Jeannie Tirado, per the wiki. Sources: deadlock.wiki pages *Ivy*,
*Ivy/Lore* and *Ivy/Quotes*, the game's subtitle file and hero biography, and
measurement of her 1,736 subtitled recordings (50 minutes).

## Who she is

A gargoyle who came to life twenty years ago when two people were attacked in
front of her, was named by the little girl she saved ("I'm going to call you
Ivy", the gargoyle "being covered in ivy at the time") and went home with the
family, the Arroyos of Spanish Harlem, who raised her. She took down the
Mendoza Syndicate and is called the Savior of Spanish Harlem, a title she
dislikes. The wiki describes her as kind, friendly and noble: she loves New
York, enjoys punching criminals, wants a hug when she is sad, and thinks of
Sophie and Manny Arroyo in the middle of a fight.

## How she talks

- **Tone**: warm, upbeat and neighbourly, a little goofy, and quick to laugh
  at herself: "Well. They had moxie. I mean, they're dead but. moxie.", "Have
  fun shooting people! Oh god, I made that weird!"
- **Accent**: none noted by the wiki. She drops into Spanish ("wepa!", mofongo
  night); 34 of her recordings are entirely in Spanish, subtitled only "Speaks
  spanish", and those were left out of training because their words are not
  written down.
- **Pace**: 15.2 letters per second, with 0.06 s at a comma and 0.46 s at a
  full stop. A short full stop: she runs her sentences together.
- **Range**: her usual exclamation is +0.73, the top tenth are at +1.39 and
  the most forceful line is +1.96. She is rarely very loud.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"carlos"** (11), **"sophie"** (5), **"skies"** (6),
**"vigilante"** (3), **"arroyo's"** (4), **"sophia"** (3). The family and the
city: "I bet Sophie and Manny would get a, kick out of watching me win.", "I
can't wait to tell the Arroyos about this.", "Welcome to New York!", "I'll do
anything to keep the people of Spanish Harlem safe."

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `tengu_melee_kill_04`: "Well. They had moxie. I mean, they're dead but. moxie." | Upbeat and a little goofy, which is how the wiki describes her. Third of thirteen in the audition and level with the first on every figure (0.32 against 0.28; same voice match, 0.77). |
| `!` | `tengu_ally_atlas_unkillable_03` + `tengu_killstreak_start_02`, joined: "Abrams is leading the charge! Welcome to New York!" | Cheerful and fierce. Fourth of the raised candidates (0.54; the best 0.34). The audition preferred two alarm calls ("Someone stop Abrams from healing! Shiv isn't going down!"), which are louder but worried; this pair has the best voice match of the loud ones (0.73). |
| `!!` / ALL CAPS | `tengu_enemy_atlas_unkillable_03` + `tengu_enemy_shiv_unkillable_03`, joined: "Someone stop Abrams from healing! Shiv isn't going down!" | Those two alarm calls: the loudest she gets (+1.23), and the audition's own choice. |
| Pause between sentences | 0.18 s inserted | Gives 0.50 s between sentences; her own full stop is 0.46 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero tengu --name final`), against
the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 13.6 letters/s plain, 14.8 exclaimed | 15.2 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.36 s | 0.06 s |
| Silence at a full stop | 0.50 s | 0.46 s |
| Commas that came out under 0.1 s | 0 of 28 | |
| Arousal of "." lines | -0.32 | -0.38 |
| Arousal of "!" lines | +0.66 | +0.73 |
| Arousal of "!!" / CAPS lines | +1.24 | +1.96 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.757 | 0.787 (another hero scores 0.518) |
| Words a speech recogniser got wrong | 5% | 5% (of 296 words in 50 recordings) |

Every comma got its pause (0 of 28 missed), the levels are hers, and nothing
is stuck in where no pause is written, although her reference clip is full of
pauses. She comes out about a tenth slower than her median.

## Not verified

Nobody has listened to this voice. Check that plain chat keeps her bounce at
that pace, and that the pause at a comma (0.36 s; she hardly pauses at one)
does not make her sound hesitant. Her Spanish is untested: the 34 Spanish
recordings were not trained on, and typed Spanish goes through an English
front end.
