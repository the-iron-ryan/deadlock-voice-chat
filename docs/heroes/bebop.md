# Bebop (`bebop`)

Voice actor: JB Blanc, per the wiki. Sources: deadlock.wiki pages *Bebop*,
*Bebop/Lore* and *Bebop/Quotes*, the game's subtitle file and hero biography,
and measurement of his 1,511 subtitled recordings (46 minutes).

## Who he is

A scrap golem. The game's biography: "Forged by the hands of a widowed junk
yard attendant; Bebop was more than just some scrap golem laborer... he was
the son she couldn't have." They worked the iron yard by day and listened to
jazz at night. Now Miss Shelly is ill, and he pays for her medicine by pit
fighting, which she would not approve of. The wiki describes him as polite and
proper, as she raised him, with a big heart; he enjoys the fighting, most of
all hurting Lash, and calls humans "organics".

## How he talks

- **Tone**: courteous and cheerful, a working man's good manners, with real
  relish for a fight: "Nothing like a good ol' fist fight to get the
  proverbial blood pumping.", "After the ritual come over to say hi. I'll make
  biscuits."
- **Accent**: Cockney, per the wiki's trivia ("mate", "bloody", "Cheerio!").
- **Pace**: 16.4 letters per second, with 0.06 s at a comma and 0.62 s at a
  full stop.
- **Range**: his usual exclamation is +0.78, the top tenth are at +1.55 and
  the most forceful line is +2.56.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"mate"** (18), **"shelly"** (24), **"shelly's"** (7),
**"organics"** (4), **"organic"** (3), **"hyperbeam"** (3), **"laser"** (6),
**"bloody"** (4), **"yard"** (5), **"mates"** (3), **"hooks"** (3). Miss
Shelly, his mates and Lash: "Good. More time for me to work out new ways to
hurt Lash.", "Lash wishes he could be this good!", "Come on, meet my mates!",
"Hello hello hello!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `bebop_kill_vampirebat_05`: "Mina. you weren't ready to face someone like me." | Confident and plain-spoken. The audition's first choice of the calm candidates both times it ran (0.50), with the best voice match (0.80). The homelier lines picked from the wiki's description ("Made snickerdoodles this morning.", "I'll make biscuits.") scored worse or glitched. |
| `!` | `bebop_hook_lands_01` + `bebop_use_power1_04` + `bebop_kill_anyhero_05`, joined: "Come here! Hello hello hello! Doesn't get better than this!" | The hook, the Cockney greeting and his relish for a fight. Second of seven in a second audition of shouts built from his loudest lines (0.36 against 0.23), with the best voice match (0.77). All his loud lines are under two seconds, so three are joined. |
| `!!` / ALL CAPS | `bebop_kill_anyhero_05` + `bebop_t4_shop_reminder_03`, joined: "Doesn't get better than this! Time to get the best gear out there!" | No clip makes his shout louder than his raised voice. Some twenty were auditioned and three measured in full; this pair was the best of those, and it still comes out level with "!" (+0.82 against +0.90). A greeting triple that looked ideal ("Cheerio! Hello hello hello! Up ya go!") glitched in half its takes and stopped sounding like him (0.44). |
| Pause between sentences | 0.32 s inserted | Gives 0.60 s between sentences; his own full stop is 0.62 s. |
| Comma retries | 2 | A sentence with a comma is made 3 times over, all at once, and the take with the most pauses is kept. |
| Speed | 1.13 | His model talks slowly: 12.5 letters a second on one-sentence lines, slower than three quarters of his own. One calm clip did give his pace ("Nothing like a good ol' fist fight to get the proverbial blood pumping.") but lost whole words with it ("Nice shot." was heard as "Not sure."), so the speech is sped up instead; pauses shrink with it. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero bebop --name final`), against
the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 14.0 letters/s plain, 17.0 exclaimed | 16.4 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.24 s | 0.06 s |
| Silence at a full stop | 0.60 s | 0.62 s |
| Commas that came out under 0.1 s | 9 of 28 | |
| Arousal of "." lines | -0.51 | -0.26 |
| Arousal of "!" lines | +0.90 | +0.78 |
| Arousal of "!!" / CAPS lines | +0.82 | +2.56 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.770 | 0.815 (another hero scores 0.622) |
| Words a speech recogniser got wrong | 12% | 22% (of 314 words in 50 recordings) |

A recogniser gets 12% of his synthesised words wrong and 22% of his real ones:
it cannot follow his accent in either, so that row says little about him.
Plain chat is at the pace of his slower lines and exclaimed chat just over his
median. Plain lines come out calmer than his recordings (-0.51 against -0.26).

## Not verified

Nobody has listened to this voice. Three things to check. "!!" is no louder
than "!": the one clear shortfall, and no clip fixed it. The speed-up: nothing
measured went wrong with it, but it is a stretch of the model's own speech.
And whether plain chat still sounds cheerful, since it measures calmer than he
is. The Cockney accent comes from training on his lines; nothing here measures
it.
