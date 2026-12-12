# Mina (`vampirebat`)

Voice actor: Victoria Grace. Sources: deadlock.wiki pages *Mina*,
*Mina/Lore* and *Mina/Quotes*, the game's subtitle file, and measurement of
her 1,676 subtitled recordings (46 minutes).

## Who she is

Mina Ha: new money, Blackmore Academy, a fashion label of her own, and a
vampire for a few years, since her parents bought her immortality after her
arranged marriage to the Fairfax heir fell through. She found herself at
the bottom of vampire society and is in the ritual to become Viscount of
New York. The wiki: "judgemental", "antagonistic", "a reputation for being
unpleasant"; she calls her allies "the help", and the rest of the cast call
her a spoiled brat. She respects power and style (she idolises Lady Geist),
is terrified of Drifter, still holds a grudge against Infernus for carding
her at sixteen, and calls her bats "darlings".

## How she talks

- **Tone**: a rich girl who is bored of you. Dismissive, petty, withering
  about clothes; "Oh my God", "lame", "losers". Delighted with herself when
  winning, whiny when not.
- **Accent**: none noted by the wiki; young, American.
- **Pace**: very fast, 17.0 letters per second, level with Dynamo and
  Wraith. No pause at commas (0.08 s) and a short full stop, 0.44 s.
- **Range**: her exclamations run high (+0.99 on average), and she whines
  and shrieks more than she shouts.

## Catch phrases and signature words

Counted against the rest of the cast: **"losers"**, **"lame"**, **"I don't
get why people..."**, **"Oh my God"**, **"Viscount"**, **"vampire"**,
**"fashion"**, **"jacket"**, **"stupid"** (11 lines), **"sucks"**, **"I
hate..."**, **"old man"**, **"bye"**. Her ultimate is **"Nox Nostra"**. The
wiki's picks: "Summoning the Patrons never looked this good." and "Trust
me, the longer this goes on the worse it's going to get for you."

Typing one of her recorded lines plays the recording.

Pronunciations fixed for her lines: `Nox` (the front end spelled it out),
`Venery` (the vampires' hunt decree), `Eastside`, `photoshoot`, `hayseed`,
`unhand`, `bu-bye`, `eeh`, `urhg`, and her scream when Bebop hooks her,
subtitled `WhatHHAAh!`.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `vampirebat_ally_synth_pass_on_zipline_01`: "Stupid Arin with their stupid scarf and their stupid case and their stupid family" | Petty, bored and fast: her in one breath, with her favourite word four times. Also the best measured of the calm clips: her pace (17.6 letters per second against 17.0), a real comma pause, no glitches, and as good a voice match as any (0.78; her real clips score 0.78 against each other). |
| `!` | `vampirebat_ally_ghost_see_big_swap_01` + `vampirebat_desperation_power4_01`, joined: "Lady Geist is amazing. You missed your chance to kill me..." | Gushing, then gloating. The audition wanted her loudest pair here as well, which left "!!" no louder than "!" (+1.25 against +1.21) and ran through commas in exclaimed sentences. |
| `!!` / ALL CAPS | `vampirebat_desperation_power4_04` + `vampirebat_enemy_atlas_unkillable_03`, joined: "Die, die, DIE! Help me kill this stupid Detective." | Her loudest lines. |
| Pause between sentences | 0.23 s inserted | Gives 0.43 s between sentences; her own full stop is 0.44 s. |
| Comma retries | 2 | A sentence with a comma is made three times over, all at once, and the first take with the most pauses is kept. Missed commas went from 5 to 3 of 28. Three takes made together take about 40% longer than one. |

Her prosody half was trained twice. "Die, die, DIE!" had been labelled for
training as "Die, die, D, I, E": a capital word under four letters was
taken for an initialism. That is fixed (`dataset.speakable`), her clips
were re-aligned and relabelled, and the figures here are from the second
model.

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero vampirebat`), against the
same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.24 s | 0.08 s |
| Silence at a full stop | 0.43 s | 0.44 s |
| Commas that came out under 0.1 s | 3 of 28 | |
| Arousal of "." lines | -0.23 | -0.43 |
| Arousal of "!" lines | +0.76 | +0.99 |
| Arousal of "!!" / CAPS lines | +1.25 | +2.15 (her most forceful) |
| "!" more forceful than the same words with "." | 23 of 24 pairs | |
| Glitched takes | 1 of 84 | |
| Speaker similarity | 0.733 | 0.780 (Rat King scores 0.532 against her) |
| Words a speech recogniser got wrong | 13% | |

By level, similarity is 0.76 on plain lines, 0.68 on "!" and 0.67 on "!!";
her real recordings score 0.81, 0.75 and 0.69.

## Not verified

Nobody has listened to this voice yet, and her word error rate is the
highest of any hero. The recogniser heard "I hate you" as "piggy", "Listen,
crumbum, I ain't asking twice" as "Listen, crimp on my in-tasking twice",
"rats" as "vets", and a stray "Hah!" before one line. Some of that is the
recogniser struggling with speech this fast, and some is likely the model
slurring: she is the one to check for garbled words. "!" comes out under
her usual exclamation (+0.76 against +0.99).
