# The Doorman (`doorman`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *The
Doorman*, *The Doorman/Lore* and *The Doorman/Quotes*, the game's subtitle
file, and measurement of his 1,824 subtitled recordings (74 minutes).

## Who he is

"A proper, polite, godlike Hero." A fledgling god who came to this plane for
a few weeks of slaughter, grew bored of it, and has since worked the door of
the Baroness Hotel in New York for at least fifty years because serving
humans has "a novel charm". He never drops the part: he is courteous to
people who are rude to him and loyal to his guests. He also knows things
about everyone, and anyone he sends to his pocket-dimension Baroness hears
them. On a killstreak the old sadism shows.

## How he talks

- **Tone**: formal, measured hotel English: "I assure you", "I look forward
  to it", "Enjoy your stay". Contempt arrives politely. The menace is in how
  calm he stays.
- **Accent**: none noted by the wiki; a precise, old-fashioned service
  register.
- **Pace**: unhurried, 13.5 letters per second, and his commas are real
  pauses: 0.14 s, the longest so far (Vyper and Deadman Danny talk straight
  through theirs). A full stop is 0.56 s.
- **Range**: he raises his voice rarely and briefly. His loudest lines are
  short commands and rebukes ("Don't stop fighting, Abrams!").

## Catch phrases and signature words

Counted against the rest of the cast: **"the Baroness"** (66 lines),
**"your stay"** / **"Enjoy your stay at the Baroness"**, **"guests"**,
**"hospitality"**, **"service"**, **"I assure you"**, **"I look forward
to..."**, **"merely"**, **"perhaps"**, **"lovely"**, **"wonderful"**,
**"unforgettable"**, **"please"**, and addressing people by title: **"Miss
Graves"**. The wiki's pick: "Hurting them is fine, but vexing them is even
better."

Typing one of his recorded lines plays the recording, for example
`That was rich.` or `Don't come back, Vyper.`

Words that needed a pronunciation fixed for his lines: `duvet`, `vivisected`,
`scrappier`, `tsk`.

## The laugh

Before a match, Vyper tells him: "Hey doorman, after the ritual, I want you
to know that I am going to rob The Baroness blind, but you seem alright so
I'm gonna let you go." His answer has no words. The subtitle reads `<scoff
that turns into uproarious laughter with sigh on the comedown>`: seven
seconds of it, followed by "That was rich."

That recording (`doorman_match_start_doorman_viper_convo01_02`) is played,
whole, whenever a message to be spoken as The Doorman laughs: `haha`,
`hahaha`, `ahahaha`, `bwahaha`, `mwahaha`, `hehehe`, `hohoho`, `lol`,
`lmao`, `lmfao`, `rofl`, `kek`, `xd` and their longer spellings. Words
around the laugh are spoken as usual (`hahaha you fool` laughs, then says
"you fool"). It plays once per message however many laughs are typed. A
lone `ha` or `heh` is treated as a word.

Checked on the trained model: `hahaha`, `HAHAHAHA` and `lol` each return the
original seven-second recording untouched; `hahaha you fool` returns the
laugh followed by synthesised speech; `That was rich, lmao` returns his
recorded "That was rich." followed by the laugh; `haha lol hehehe that is
three laughs` laughs once.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `doorman_kill_inferno_04`: "I hate that our employers are pitting us against each other, Infernus." | Courtesy to a man he has just killed, at his ordinary level and pace. Best of the calm clips auditioned, and it sounds like him (0.82; his real clips score 0.83 against each other). |
| `!` | `doorman_match_start_doorman_astro_convo01_05`: "The stay would be complementary, please, I insist." | Raised, but still the host. Lands on his real exclamations exactly (+0.77 against +0.76). |
| `!!` / ALL CAPS | `doorman_ally_atlas_unkillable_03` + `doorman_kill_lash_01`, joined: "Don't stop fighting, Abrams! You're too predictable, Lash." | His loudest lines are under three seconds, so two are joined. The audition had picked the "!" clip for this slot too; this pair is louder than it on the same sentences. |
| Pause between sentences | 0.33 s inserted | Gives 0.56 s between sentences, his own full stop. |
| Comma retries | 2 | A sentence with a comma is made three times over, all at once, and the first take with the most pauses is kept. Missed commas went from 6 to 4 of 28. Three takes made together take about 40% longer than one. |
| Laugh | `doorman_match_start_doorman_viper_convo01_02` | See above. |

One thing about his recordings is unlike anyone else's: the speeches of his
ultimate (94 clips, a quarter of his audio, up to 59 seconds long) are
recorded with an echo that rings for about a second. Everything else is dry.
Used as a reference, an echoing clip made the synthesiser garble up to
seven takes in ten, so those clips are never used as references
(`effect_clips` in `config/heroes.yaml`). They were part of the training data. The
synthesised speech was checked for an echo of its own and has none: it dies
away after a word as fast as his dry recordings do (0.07 s).

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero doorman`), against the same
measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.06 s | 0.08 s |
| Silence at a comma | 0.18 s | 0.14 s |
| Silence at a full stop | 0.56 s | 0.56 s |
| Commas that came out under 0.1 s | 4 of 28 | |
| Arousal of "." lines | -0.53 | -0.36 |
| Arousal of "!" lines | +0.77 | +0.76 |
| Arousal of "!!" / CAPS lines | +1.02 | +2.37 (his most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.779 | 0.825 (Rat King scores 0.589 against him) |
| Words a speech recogniser got wrong | 9% | |

By level, similarity is 0.80 on plain lines, 0.75 on "!" and 0.70 on "!!".
His real recordings fall the same way (0.85 calm, 0.77 forceful, 0.72
shouted), so the louder settings are about as far from his usual voice as
his own raised voice is.

## Not verified

Nobody has listened to this voice yet. Plain lines come out somewhat calmer
than his average (-0.53 against -0.36), which suits him but was not aimed
for. "!!" is a step above "!", not his real loudest. Two of twenty full
stops came out under 0.2 s. His GPT half was trained at batch 6 where the
others used 12, because his long speeches did not fit in memory; nothing
measured suggests it matters. The laugh was checked by what the code
returned (which clip, how long), not by ear.
