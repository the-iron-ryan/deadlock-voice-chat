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
- **Pace**: the fastest talker so far. Measured: 15.4 letters per second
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

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `viper_match_start_fencer_viper_convo02_01`: "Well isn't this the beginning of a story book romance. A lady, down on her luck, meets a handsome prince." | Her usual register: teasing, flirting, working an angle. Six seconds with a full stop and two commas in it, so the model hears how she paces a sentence. |
| `!` | `viper_happy_02`: "Everything's comin' up V!" | Her own pleased-with-herself exclamation; lands almost exactly on the arousal of her real "!" lines. |
| `!!` / ALL CAPS | `viper_kill_werewolf_05` + `viper_near_miss_02`, joined: "That lady needs to get off my ass! Come back any time pal!" | Her shouts are too short to be a reference alone (GPT-SoVITS needs three seconds). Two joined raised the shout from +1.41 (best single clip) to about +1.6. |
| Pause between sentences | 0.10 s inserted | With the sentences' own edges this gives 0.31 s between words; her own full stop is 0.32 s. |
| Comma retries | 2 | A sentence whose commas come out without a pause is synthesised again, up to twice. Missed commas went from 6 to 4 of 28. It costs time: sentences with a comma were synthesised 2.0 times on average. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero viper`), against the same
measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.21 s | 0.08 s |
| Silence at a full stop | 0.31 s | 0.32 s |
| Commas that came out under 0.1 s | 4 of 28 | |
| Arousal of "." lines | -0.60 | -0.53 |
| Arousal of "!" lines | +0.92 | +0.98 |
| Arousal of "!!" / CAPS lines | +1.61 | +1.97 (her most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 1 of 84 | |
| Speaker similarity | 0.746 | 0.799 (Rat King scores 0.596 against her) |
| Words a speech recogniser got wrong | 11% | |

Her commas are deliberately longer than in the recordings. Left alone, the
model copied her habit of not pausing at them: 0.07 s, with 16 of 26 under a
tenth of a second, so typing a comma did nothing. Her transcripts were
relabelled so that a comma is only written where she pauses for at least
0.15 s, and the prosody half retrained. That left 6 of 28 swallowed; with
comma retries it is 4, all of them in the list "Billy, Haze, Abrams,".

## Not verified

Nobody has listened to this voice yet. The figures above say she pauses and
raises her voice when asked and is recognisably closer to Vyper than to
another hero; they do not say the Midwestern accent or the attitude came
through. The shout stops short of her loudest real lines (+1.61 against
+1.97).
