# Haze (`haze`)

Voice actor: not known (the wiki notes that the developers have denied the
popular guesses). Sources: deadlock.wiki pages *Haze*, *Haze/Lore* and
*Haze/Quotes*, the game's subtitle file, and measurement of her 1,872
subtitled recordings (87 minutes, the most of any hero here).

## Who she is

A sandman: an agent of the OSIC who walks into her targets' dreams.
"Dreamwalker", "Dreamstalker". She was trained by the OSIC, has dedicated
her life to it "because she loves her country", knows it is flawed and
holds that the ends justify the means. She has read the file on every other
hero, has orders to kill two of them, and warns the rest not to draw the
OSIC's attention. Off duty she plays chess and the cello, and is looking
after Rem, who calls her his mom. Nobody wants to fight her, because nobody
wants the OSIC angry.

## How she talks

- **Tone**: a professional giving a briefing. Level, controlled, exact;
  threats are statements of procedure ("Seven has been dealt with"). Dry
  humour, rarely. She softens only for Rem.
- **Accent**: none noted by the wiki.
- **Voice**: every recording has a smoky after-ring, part of how she sounds
  in the game: her longer lines take most of a second to die away. The
  model reproduces it (0.8 s against 0.9 s).
- **Pace**: measured, 12.5 letters per second, among the slowest. Her
  commas are real pauses (0.12 s) and a full stop is 0.58 s.
- **Range**: wider than the briefing manner suggests. Her exclamations
  average +1.04 and her loudest line is at +2.85; in combat she barks.

## Catch phrases and signature words

Counted against the rest of the cast: **"the OSIC"** (25 lines),
**"Marlowe"** (her superior), **"a sandman"**, **"training"** /
**"trained"**, **"target"**, **"a threat"**, **"...has been dealt with"**,
**"sleep"**, **"dreams"**, **"will die"**. The wiki's picks: "They won't
see me until it's too late." and "I dedicated my life to the OSIC, I won't
fail them."

Typing one of her recorded lines plays the recording.

Pronunciations fixed for her lines: `Sephren` (a character in Paige's
books, "SEF-rin"), `cretins`, `protegee`, `oughtta`, `martyring`, and
`fortu-` (a word she is cut off in). "OSIC" is said letter by letter and "ETS" likewise.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `haze_happy_09`: "This mission will be over soon." | The level voice of someone reporting. Best of the calm clips auditioned: her pace (12.1 letters per second against 12.5), a clear comma pause, no glitches. |
| `!` | `haze_kill_ghost_02`: "Geist and her shackled specter will be back." | Lands on her real exclamations (+1.07 against +1.04). |
| `!!` / ALL CAPS | `haze_killstreak_mid_02`: "I'll show you what power really looks like." | The best of twelve: a real shout (+1.85) that kept her voice better than the louder ones. |
| Pause between sentences | 0.24 s inserted | Gives 0.58 s between sentences, her own full stop. |
| Comma retries | 2 | A sentence with a comma is made three times over, all at once, and the first take with the most pauses is kept. Missed commas went from 4 of 28 to none. Three takes made together take about 40% longer than one. |

The audition's picks stood for all three levels.

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero haze`), against the same
measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.10 s | 0.08 s |
| Silence at a comma | 0.25 s | 0.12 s |
| Silence at a full stop | 0.58 s | 0.58 s |
| Commas that came out under 0.1 s | 0 of 28 | |
| Arousal of "." lines | -0.04 | -0.21 |
| Arousal of "!" lines | +1.07 | +1.04 |
| Arousal of "!!" / CAPS lines | +1.85 | +2.85 (her most forceful) |
| "!" more forceful than the same words with "." | 22 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.760 | 0.862 (Rat King scores 0.479 against her) |
| Words a speech recogniser got wrong | 6% | |

The only hero so far with every typed comma kept, the name list included.

## Not verified

Nobody has listened to this voice yet. Two things in the numbers to listen
for. Her plain lines come out livelier than her real ones (-0.04 against
-0.21), and in 2 of 24 pairs the "!" version was not the more forceful one:
her calm and raised settings are closer together at the bottom than they
should be. And similarity is 0.10 under her real clips at every level
(0.77, 0.76, 0.73 against 0.85, 0.87, 0.87), the same shortfall as the two
other heroes whose recordings carry an effect, Rem and Vindicta. One
training line of hers had "OSIC" labelled as a word instead of letters
(fixed for any retrain; not retrained for).
