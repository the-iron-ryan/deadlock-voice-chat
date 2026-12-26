# Vyper (`viper`)

Voice actor: Stephanie Kerbis. Sources: deadlock.wiki pages *Vyper*,
*Vyper/Lore* and *Vyper/Quotes*, the game's subtitle file, and measurement of
her 1,716 subtitled recordings (55 minutes).

## Who she is

A gorgon and a career petty criminal: "a slippery, venomous Hero with a
joyous inclination towards crime". She has been in and out of Riker's Island,
makes pruno, owes money to every loan shark in town and has been thrown out
of the Paradox Museum, the Baroness Hotel and Jezebel's. She calls herself a
"degenerate" with "real bad impulse control", flirts with anyone who is
buying (and is fixated on Lash), and would like to marry rich and bump the
husband off for the inheritance. Nobody trusts her except Rem.

## How she talks

- **Accent**: Midwestern, according to Mina in the game. Her actor says only
  that Vyper is "not from Wisconsin or New Jersey".
- **Tone**: casual, shameless, cheerful about terrible things; wisecracks and
  run-on sentences that correct themselves halfway ("I'm not saying that you
  need my help, I'm just saying, eh, no, I am saying that you need my help").
- **Pace**: fast. Measured: 15.4 letters per second
  (Rat King 12.1), 0.04 s between words, and only 0.32 s at a full stop
  where Rat King takes 0.59 s. Half her written commas are not pauses at all.
- **Range**: wide. Her loudest lines are short barks ("They took out Mina!",
  "That lady needs to get off my ass!"); almost nothing loud lasts three
  seconds.

## Catch phrases and signature words

She has no single catch phrase like "crumbum". What marks her lines, counted
against the rest of the cast: calling herself **"V"** ("All right V, don't
screw this up", "Everything's comin' up V!"), **"ya"** and **"ya know"**,
**"hey"**, **"baby"**, **"buddy"**, **"that guy"**, **"gotta"**,
**"you suck"**, **"bucks"**, and her haunts and debts: **pruno**, **the 7th
Moon**, **Mendoza**, **Jezebel's**, taking out a **marker**.

Typing one of her recorded lines plays the recording itself, for example
`Think I'll just stick to crime.` or `Everything's comin' up V!`.

Words that needed a pronunciation fixed for her lines: `whatcha`, `whydidja`,
`knifin`, `dyin`, `coulda`, `offa`, `judgy`, `breezey`, `loosey`, `Molenzo`,
`Tuscola`, `McG` (her name for McGinnis), `tck`, `sonofabitch`. "Vyper" and
"pruno" were already read correctly.

## What that became in the mod

| Setting | Value | Why |
|---|---|---|
| Ordinary sentences | `viper_unselect_02`: "Can't help ya, I gotta go hide from a loan shark. Some cops. And another loan shark." | Her deadpan, told like a joke: she stops for half a second and then a full second before the punchlines. Of the calm clips tried it gave the longest comma pauses and the highest speaker similarity. |
| `!` | `viper_happy_02`: "Everything's comin' up V!" | Her own pleased-with-herself exclamation; lands almost exactly on the arousal of her real "!" lines. |
| `!!` / ALL CAPS | `viper_kill_werewolf_05` + `viper_near_miss_02`, joined: "That lady needs to get off my ass! Come back any time pal!" | Her shouts are too short to be a reference alone (GPT-SoVITS needs three seconds). Two joined raised the shout from +1.41 (best single clip) to about +1.6. |
| Prosody half trained on | the slower half of her lines (`train_slowest` 0.5: 984 of 1,672) | See "Slowed down" below. |
| Speed | 0.85 | The same. This is the number to change if she is still too quick (lower) or now drags (higher). |
| Pause between sentences | 0.32 s inserted | Gives half a second at a full stop. Her own median is 0.32 s and her upper quartile 0.66 s. |
| Comma retries | 2 | A sentence with a comma is made three times over, all at once, and the first take with the most pauses is kept. Three takes made together take about 40% longer than one. |

## Slowed down (2026-12-11)

The first version matched her recordings on pauses and was approved by
measurement. Heard in the chat page it was "too quick", and the request was
for "more natural pauses, funny and sassy". The measurements agreed once pace
was measured, which until then it had not been:

- One-sentence chat lines came out at 18 to 19 letters a second. Her recordings
  have a median of 15.4, and 15.3 for lines of three or four words.
- Given her own held-out lines to say, the model took 9% less time than she
  does over the same words.
- The reference clip was not the cause: eleven different ones all gave 16 to
  21 letters a second. The untrained base model, with her timbre, said the
  same sentences at 14.5. The rush came from her fine-tuned prosody half and
  grew with training: 17.5, 18.4 and 19.3 after 5, 10 and 15 epochs.

What was tried, on plain one-sentence lines (two takes of each test line):

| Prosody half | Speed | Pace | Comma pause |
|---|---|---|---|
| As it was: all lines, 15 epochs | 1.0 | 19.3 | 0.19 s |
| The same | 0.85 | 16.2 | 0.24 s |
| Trained without her 916 ping callouts | 1.0 | 17.8 | 0.13 s |
| Trained on the slower half of her lines | 1.0 | 17.1 | 0.13 s |
| Trained on her slowest 30% | 1.0 | 17.9 | 0.22 s |
| Slower half, loan shark reference | 0.88 | 15.8 | 0.33 s |
| As it was, loan shark reference | 0.80 | 16.1 | 0.30 s |

Retraining on slower lines takes off about a tenth and no more, whichever
slow subset is used; the rest has to come from slowing the synthesis. The
slower-half model with a mild slow-down was chosen over the old model with a
heavy one: on the full evaluation it had the better speaker similarity and
fewer misheard words. A lower repetition penalty was also tried and changed
nothing that held up between runs.

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero viper`), against the same
measurements on her real recordings:

| | Now | Before | Real recordings |
|---|---|---|---|
| Pace, plain one-sentence lines (letters a second) | 14.9 | 18.0 | 15.4 |
| Pace, exclaimed one-sentence lines | 13.8 | 17.5 | |
| Silence at a comma | 0.28 s | 0.21 s | 0.08 s (0.30 s at the commas she does pause for) |
| Silence at a full stop | 0.52 s | 0.31 s | 0.32 s |
| Commas that came out under 0.1 s | 4 of 28 | 4 of 28 | |
| Arousal of "." lines | -0.38 | -0.60 | -0.53 |
| Arousal of "!" lines | +0.91 | +0.92 | +0.99 |
| Arousal of "!!" / CAPS lines | +1.66 | +1.61 | +1.97 (her most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | 24 of 24 | |
| Glitched takes | 0 of 84 | 1 of 84 | |
| Speaker similarity | 0.757 | 0.746 | 0.799 (Rat King scores 0.596 against her) |
| Words a speech recogniser got wrong | 7% | 11% | |

On a second test, 24 chat sentences with 59 commas between them (two takes
each, at speed 0.88), the old voice swallowed 12 commas and the new one 6, and
the pause at a comma went from 0.20 s to 0.28 s.

Her commas are deliberately longer than in the recordings. Left alone, the
first model copied her habit of not pausing at them: 0.07 s, with 16 of 26
under a tenth of a second, so typing a comma did nothing. Her transcripts
were relabelled so that a comma is only written where she pauses for at least
0.15 s.

One take of the 84 began with three seconds of a drawn-out "aaah" before the
words. Takes like that are now caught by their length and synthesised again
(see `make_sentence` in `voice.py`); the figures above were measured before that
was added.

## Not verified

The first version was listened to and found too quick. Nobody has listened to
this one. The figures say she is about a sixth slower, pauses longer and more often,
and is no less recognisably Vyper; they do not say she is funny or sassy, or
that slowing her down sounds natural. Before-and-after clips of the same
twelve lines are in `data/tmp/vyper_ab/`. The shout stops short of her loudest
real lines (+1.66 against +1.97).
