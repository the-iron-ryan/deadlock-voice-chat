# Hero notes

One page per hero the mod can speak as: who they are, how they talk, and what
was set up in the mod because of it.

| Hero | Codename | Page |
|---|---|---|
| Rat King | `ratking` | [research.md, section 7](../research.md) (the first hero; the method was worked out on him) |
| Vyper | `viper` | [viper.md](viper.md) |
| Drifter | `drifter` | [drifter.md](drifter.md) |
| Deadman Danny | `deadpack` | [deadpack.md](deadpack.md) |
| The Doorman | `doorman` | [doorman.md](doorman.md) |
| Venator | `priest` | [priest.md](priest.md) |
| Viscous | `viscous` | [viscous.md](viscous.md) |
| Rem | `familiar` | [familiar.md](familiar.md) |
| Lady Geist | `ghost` | [ghost.md](ghost.md) |
| Dynamo | `dynamo` | [dynamo.md](dynamo.md) |
| Vindicta | `hornet` | [hornet.md](hornet.md) |
| Haze | `haze` | [haze.md](haze.md) |
| Mina | `vampirebat` | [vampirebat.md](vampirebat.md) |
| Wraith | `wraith` | [wraith.md](wraith.md) |
| Lash | `lash` | [lash.md](lash.md) |
| Abrams | `atlas` | [atlas.md](atlas.md) |
| Grey Talon | `orion` | [orion.md](orion.md) |
| McGinnis | `forge` | [forge.md](forge.md) |
| Infernus | `inferno` | [inferno.md](inferno.md) |
| Kelvin | `kelvin` | [kelvin.md](kelvin.md) |
| Ivy | `tengu` | [tengu.md](tengu.md) |
| Pocket | `synth` | [synth.md](synth.md) |
| Holliday | `astro` | [astro.md](astro.md) |
| Paradox | `chrono` | [chrono.md](chrono.md) |
| Seven | `gigawatt` | [gigawatt.md](gigawatt.md) |
| Bebop | `bebop` | [bebop.md](bebop.md) |
| Mirage | `mirage` | [mirage.md](mirage.md) |
| Calico | `nano` | [nano.md](nano.md) |
| Shiv | `shiv` | [shiv.md](shiv.md) |
| Warden | `warden` | [warden.md](warden.md) |
| Mo & Krill | `krill` | [krill.md](krill.md) |
| Billy | `punkgoat` | [punkgoat.md](punkgoat.md) |
| Paige | `bookworm` | [bookworm.md](bookworm.md) |
| Victor | `frank` | [frank.md](frank.md) |
| Apollo | `fencer` | [fencer.md](fencer.md) |
| Celeste | `unicorn` | [unicorn.md](unicorn.md) |
| Graves | `necro` | [necro.md](necro.md) |
| Silver | `werewolf` | [werewolf.md](werewolf.md) |
| Solomon | `chessmaster` | [chessmaster.md](chessmaster.md) |
| Nurse Harrow | `nurse` | [nurse.md](nurse.md) |
| Violet | `artist` | [artist.md](artist.md) |
| Baba | `baba` | [baba.md](baba.md) |
| Sinclair (Henry) | `magician` | [magician.md](magician.md) |
| Sinclair (Savannah) | `magician_savannah` | [magician_savannah.md](magician_savannah.md) |
| Yamato | `yamato` | [yamato.md](yamato.md) |

## Where the information comes from

- **The Deadlock wiki** (<https://deadlock.wiki>): each hero's main page, its
  `/Lore` page (biography, personality, relationships) and its `/Quotes` page.
  Read on 2026-12-09 (the first fifteen heroes) and 2026-12-11 (the rest).
- **The game's own files**: every subtitled voice line (`dlv-extract`), and
  the hero biographies in `resource/localization/citadel_heroes/`.
- **Measurement of the recordings** (`prosody.py`): how long the hero pauses
  at commas and full stops, how fast they talk, and how forceful each line is.

"Signature words" in each page are counted, not guessed: words and phrases
the hero says several times that the rest of the cast rarely or never says
(pings left out, since every hero shares those).

## What a hero's character turns into

The model is trained on all of a hero's lines, so accent and vocabulary come
from the recordings themselves. What is chosen by hand, per hero:

- **Three reference clips** (`config/heroes.yaml`): the synthesiser imitates the
  delivery of a real clip, one for ordinary sentences, one for "!" and one
  for "!!" or ALL CAPS. The ordinary one is picked to sound like the hero's
  usual self as the wiki describes it, not merely to be average. Candidates
  are tried with `dlv-eval --audition` and the choice checked with `dlv-eval`.
- **The pause between sentences**, set to the hero's own measured pause at a
  full stop. A fast talker gets a short one.
- **Pronunciations** of names and invented words in their lines
  (`pronunciations.rep`), checked against the recordings.
- **Catch phrases**: a message that matches one of the hero's recorded lines
  plays the original recording, so these are heard exactly as in the game.

## Reading the numbers

Each page ends with a table from `dlv-eval`. "Arousal" is how forcefully a
line is delivered, relative to that hero: 0 is their average line, +1 is one
standard deviation more forceful (higher pitch, brighter voice). The target
for each row is the same figure measured on the hero's real recordings.

"Words a speech recogniser got wrong" has a second column for the pages
written from 2026-12-12 on: the same recogniser on fifty of the hero's real
recordings. It gets a fifth of Bebop's own words wrong (he is Cockney) and a
fiftieth of Pocket's, so the synthesised figure only means something beside
it.

No number here says the voice sounds right. They say the model pauses where
asked, raises its voice when asked, stays intelligible to a speech
recogniser, and is closer to the hero's real voice than another hero is.
