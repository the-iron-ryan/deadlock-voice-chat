# Abrams (`atlas`)

Voice actor: Samoa Joe (the wrestler), per the wiki. Sources: deadlock.wiki
pages *Abrams*, *Abrams/Lore* and *Abrams/Quotes*, the game's subtitle file
and hero biography, and measurement of his 1,913 subtitled recordings (60
minutes).

## Who he is

A private detective, and an Ixian (Krill calls him "the blue guy"). The game's
own biography: "Hard hitting, hard headed, and hard drinking; Detective Abrams
has been a fixture on the New York investigating scene for years." He took
every case and solved them, until the day he found the Tome on his desk with a
note in onyx blood: "Don't let them have it". He has been carrying it, and
been hunted for it, ever since. The wiki describes him as stubborn, stoic and
a little pessimistic, but not unkind: he values honesty, likes the people who
deserve it ("You're a good kid Pocket. this ain't the life for you.") and
feels bad about hitting the ones who don't deserve it, though not bad enough
to stop.

## How he talks

- **Tone**: hard-boiled. Low, level and dry, with the punchline held back a
  beat: "I'm going to be holding onto a book for dear life. great." He
  complains more than he threatens.
- **Accent**: none noted by the wiki; a New Yorker by his lines. A deep voice
  (median pitch 110 Hz).
- **Pace**: 15.7 letters per second, with 0.08 s at a comma and 0.62 s at a
  full stop. Unhurried: he lets a full stop sit.
- **Range**: his usual exclamation is +0.83, the top tenth are at +1.73 and
  the most forceful line is +2.69. His loudest recordings are cheers for his
  team ("Thanks for the assist Ivy!", "Great black hole Professor!"), not
  threats.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"closed"** (3). His subject is the book ("I gotta figure out
to use this damn book before it gets me killed.") and refusing to die: "One
day I'm gonna die. but it ain't gonna be today!", "I'm too stubborn to die!",
"If they wanna kill me. they're gonna have to work for it."

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `atlas_upgrade_power4_07`: "I'm going to be holding onto a book for dear life. great." | The dry understatement with the beat before the punchline, which is the detective the wiki describes. Third of sixteen in the audition (0.34; the best scored 0.15). The two above it, "Cute trick Haze. it wasn't enough." and "Men like you deserve to rot in Lost Whisper.", are three seconds long and are taunts; this one is five seconds of him talking to himself. |
| `!` | `atlas_select_09`: "One day I'm gonna die. but it ain't gonna be today!" | Stubborn, not excited: a raised voice from a man who does not get excited. The audition's own first choice of eighteen. |
| `!!` / ALL CAPS | `atlas_use_power1_10` + `atlas_use_power4_07`, joined: "Nothing stops me! This is the end!" | The charge and the slam. His loudest clips are praise for team-mates, and a pair of those came out quiet (+0.61); the audition's pick opened with one ("Shiv's a tough bastard!"). This pair is as loud (+1.93 against +2.06 in the audition) and is him attacking. |
| Pause between sentences | 0.38 s inserted | Gives 0.64 s between sentences; his own full stop is 0.62 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero atlas --name final`), against
the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 15.0 letters/s plain, 15.4 exclaimed | 15.7 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.35 s | 0.08 s |
| Silence at a full stop | 0.64 s | 0.62 s |
| Commas that came out under 0.1 s | 5 of 28 | |
| Arousal of "." lines | +0.06 | -0.24 |
| Arousal of "!" lines | +1.34 | +0.83 |
| Arousal of "!!" / CAPS lines | +1.79 | +2.69 (the most forceful) |
| "!" more forceful than the same words with "." | 23 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.791 | 0.815 (another hero scores 0.584) |
| Words a speech recogniser got wrong | 5% | 5% (of 303 words in 50 recordings) |

Plain lines come out a little livelier than his recordings (+0.06 against
-0.24) and "!" well above his usual exclamation, so the levels are further
apart than he is. Pace is his own, a shade under.

## Not verified

Nobody has listened to this voice. The thing to check is whether plain chat
sounds as flat and tired as he should: it measures a little brighter than his
recordings. His job stopped after training the first time (a script was edited
under it), so his audition ran later than the others'; the weights are from
the one training run.
