# Rem (`familiar`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *Rem*,
*Rem/Lore* and *Rem/Quotes*, the game's subtitle file, and measurement of his
1,654 subtitled recordings (68 minutes).

## Who he is

"A sleepy, helpful Hero": a child from a world of dreams, stranded in New
York with his Lil Helpers and his lucky pillow, who wants to go home, partly
so he can sleep some more. Nobody is sure what he is (a familiar, a figment,
a night terror). He is curious, blunt, can't read, doesn't know what
"sarcastic" means, tells people what they smell like, and hopes his team
will be his friends for life. Enemies feel bad about hurting him. His name
is from REM sleep.

## How he talks

- **Tone**: small, soft, drowsy and matter-of-fact. A child saying what he
  thinks. The wiki's pick is the whole character: "I don't know, you guys do
  it."
- **Voice**: a high child's voice; his "asleep" lines exist in the game
  files without subtitles and are not part of the training set. Every one
  of his recordings carries an echo that takes about a second to die away,
  as if he were speaking in a large empty room. It is part of how he sounds
  in the game, so it was left in.
- **Pace**: slow and even, 12.2 letters per second. Commas are not pauses
  (0.08 s) and a full stop is short, 0.44 s.

## Catch phrases and signature words

Counted against the rest of the cast: **"nap"** / **"naps"**, **"sleep"**,
**"pillow"**, **"bed"**, **"dreams"**, **"smells like"** ("He smells
like..."), **"I wanna play"**, **"buddies"**, **"friends"**, **"silly"**,
**"neat"**, **"scary"**, **"bye"**, **"I bet"**, **"I don't know"**.

Typing one of his recorded lines plays the recording.

Pronunciations fixed for his lines: `whoopsie`, `s'mores`, `quinceanera`,
`mmhmm`, `shh`, and the names he gets wrong on purpose (`McGiniginis`,
`Celestestes`). His Ixian greeting to Apollo, `Sirosi galah`, is spelled the
way he says it.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `familiar_kill_magician_02`: "My friend once told me that magicians are jerks because they lie for money." | A child reporting a fact, a little drowsy. Best of eleven calm clips auditioned: his pace exactly (12.0 letters per second), a real comma pause, no glitches. |
| `!` | `familiar_use_power1_01` + `familiar_use_power2_05`, joined: "Don't pick on me! I hug you!" | Lands on his real exclamations (+0.83 against +0.71) without a glitch. Several other candidates glitched three to six takes in ten. |
| `!!` / ALL CAPS | `familiar_kill_magician_04`: "Do the trick where you die again!" | The loudest result that never glitched, and the best voice match among the loud clips. |
| Pause between sentences | 0.18 s after the last word, over the echo | See below. |

### Joining sentences over an echo

Sentences are synthesised one at a time and joined. For every other hero
that means: trim the quiet off each, put a fixed silence between. Rem's
sentences do not end in quiet; they end in up to a second of echo, and how
much of it there is varies from 0.2 to 0.7 s. Joined the usual way, his
sentences stood 0.81 s apart where he leaves 0.44 s, because in his
recordings the next sentence starts while the last one is still ringing.

A fixed overlap fixed the average and broke the spread: 8 of 20 full stops
came out under 0.2 s. What works is to count the pause from where the
speech itself stops (the last moment within 20 dB of the sentence's peak)
and mix the next sentence in over the tail (`echo` in `config/heroes.yaml`,
`join_wavs` in `voice.py`). The synthesised voice has the echo too: it
dies away in 1.1 s, against 1.2 s in his recordings.

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero familiar`), against the
same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.10 s | 0.06 s |
| Silence at a comma | 0.30 s | 0.08 s |
| Silence at a full stop | 0.44 s | 0.44 s |
| Full stops that came out under 0.2 s | 0 of 20 | |
| Commas that came out under 0.1 s | 4 of 28 | |
| Arousal of "." lines | -0.44 | -0.33 |
| Arousal of "!" lines | +0.83 | +0.71 |
| Arousal of "!!" / CAPS lines | +1.57 | +2.23 (his most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.715 | 0.810 (Rat King scores 0.424 against him) |
| Words a speech recogniser got wrong | 10% | |

## Not verified

Nobody has listened to this voice yet, and of the heroes so far this is the
one whose numbers are least reassuring. Similarity is 0.10 under his real
clips (the others are 0.02 to 0.06 under), at every level: 0.73 plain, 0.68
on "!", 0.72 on "!!", where his real clips score 0.81, 0.81 and 0.78. The
recogniser gets one word in ten wrong ("urn" as "burn", "lane" as "lame",
"Stop" as "Stump"); a child's voice under an echo is hard for it, and may be
hard for the model too. He is still far closer to Rem than to anyone else
(another hero scores 0.42). Whether the echo sounds right where sentences
are joined needs an ear.
