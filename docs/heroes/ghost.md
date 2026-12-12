# Lady Geist (`ghost`)

Voice actor: Abigail Marlowe. Sources: deadlock.wiki pages *Lady Geist*,
*Lady Geist/Lore* and *Lady Geist/Quotes*, the game's subtitle file, and
measurement of her 1,823 subtitled recordings (56 minutes).

## Who she is

Lady Jeanne Geist, born in France in the early 1800s, with the surname of
her late German husband Johann. In a nursing home in the 1890s she made a
pact with the spirit Oathkeeper: youth, paid for with other people's lives.
She then warded him so that she chooses who dies, and he has promised to
make her suffer if he gets loose. The ward is failing. The wiki: she "holds
her public image in extremely high regard", is "elitist", contemptuous of
lower status and of new money, cultured, fashionable, and has "no moral
issues with murdering people" while not enjoying it. Ageing terrifies her.

## How she talks

- **Tone**: haughty, poised, cold. Old money addressing staff. Cutting
  rather than loud.
- **Accent**: an aristocratic, mid-Atlantic stage delivery; the wiki notes
  she is French by birth but not that she sounds it.
- **Pace**: brisk and clipped, 14.8 letters per second. She does not pause
  at commas (0.08 s; only 90 real comma pauses in her 967 lines outside
  pings) and holds a full stop for 0.72 s.
- **Range**: narrow, as the wiki says: cutting rather than loud. Her most
  forceful line of two seconds or more is at +1.4, where Venator's and
  Dynamo's go past +2.5.

## Catch phrases and signature words

Counted against the rest of the cast: **"darling"**, **"ugh"**,
**"Oathkeeper"**, **"my husband"** / **"Johann"**, **"they will suffer"**,
**"will die"**, **"fate"**, **"price"**, **"your concern"**, and a
preference for **"will"** and **"I will"** over contractions. The wiki's
pick: "The lives of the weak are meant to sustain the lives of the strong."

Typing one of her recorded lines plays the recording.

Pronunciations fixed for her lines: `haberdasher`, `alchemists`,
`misshapened`, `Airbone` (a subtitle typo for "Airborne"). "Geist" and
"Oathkeeper" were already read correctly.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `ghost_match_start_dynamo_ghost_convo01_05`: "Find dignity and a halfway decent tailor" | A put-down about clothes, delivered level: her in one line. Chosen for her commas. The first audition's pick ("Today Oathkeeper receives his payment in spades.") has no comma in it and the model ran through 12 of 28 typed ones; with this clip, in which she does pause, it was 7. A cold threat that sounded a little more like her was measured too and did worse (10 missed, one glitch). |
| `!` | `ghost_enemy_orion_see_missile_01` + `ghost_kill_fencer_05`, joined: "Look out for the damn owl! That brat tried to stab me!" | Irritation rather than rage, which is how she raises her voice. |
| `!!` / ALL CAPS | `ghost_kill_kelvin_05`: "Fighting for them after everything I've done for you..." | Her most forceful line that is long enough to use. The audition preferred a quieter pair, which left "!!" no louder than "!" (+0.85 against +0.86); this gives +1.20. |
| Pause between sentences | 0.48 s inserted | Gives 0.72 s between sentences, her own full stop. |
| Comma retries | 2 | A sentence with a comma is made three times over, all at once, and the first take with the most pauses is kept. Missed commas went from 7 to 4 of 28. Three takes made together take about 40% longer than one. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero ghost`), against the same
measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.23 s | 0.08 s |
| Silence at a full stop | 0.72 s | 0.72 s |
| Commas that came out under 0.1 s | 4 of 28 | |
| Arousal of "." lines | -0.29 | -0.39 |
| Arousal of "!" lines | +0.86 | +1.00 |
| Arousal of "!!" / CAPS lines | +1.20 | +1.95 (her most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.758 | 0.842 (Rat King scores 0.622 against her) |
| Words a speech recogniser got wrong | 2% | |

By level, similarity is 0.78 on plain lines, 0.75 on "!" and 0.66 on "!!";
her real recordings score 0.86 calm, 0.79 forceful and 0.69 shouted. Her
raised voice is as close to her as her own is. Her ordinary voice is the
part that falls short, by 0.08.

## Not verified

Nobody has listened to this voice yet. The ordinary-sentence clip was picked
for its comma, and it matches her voice less well than the clips without
one (0.77 against 0.83 in the audition), so plain lines are where to listen
first. Three of the four commas still missed are in the list "Billy, Haze,
Abrams,". Whether the aristocratic delivery came through is not something
these figures can say.
