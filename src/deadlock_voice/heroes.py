"""The heroes you can chat as, and what shapes each one's delivery.

Keyed by codename, the name the game files use (`sounds/vo/<codename>/`).

    name                 shown in the chat page
    default_reference    clip imitated for ordinary sentences
    forceful_reference   ... for "!"                 a raised voice
    shouted_reference    ... for "!!" or ALL CAPS    a full shout
                         (any of the three may be a list of clip ids, which
                         are played back to back as one reference: several
                         short shouts make one that is long enough to use)
    sentence_pause       seconds of silence inserted between sentences
    comma_retries        extra takes of a sentence that has commas, made
                         together with the first; the take with the most
                         pauses is kept. For heroes who run through commas,
                         where it measured better. Two extra takes add about
                         40% to the sentence's time.
    speed                how fast the speech is synthesised: 1.0 as the model
                         produces it, 0.88 a little slower, 1.14 a little
                         quicker (pauses stretch or shrink with it). For a
                         voice that comes out quicker or slower than the hero.
    temperature, top_k   how freely the prosody half picks each next sound:
                         1.0 and 15 unless set. Lower both for a voice whose
                         words come out slurred or swapped (0.8 and 10): it
                         then keeps to its likeliest reading of the text.
    gpt_epochs           how long the prosody half is trained (`dlv-train`;
                         default 15). More for a hero it fits poorly.
    gpt_share            how much of that training is kept, 0 to 1 (default 1,
                         all of it): the prosody half in models/<hero>/ is the
                         base model moved this share of the way to the trained
                         one. Lower for a voice that loses words on short chat
                         lines; too low and it stops delivering lines the
                         hero's way (`dlv-train --blend` remakes it, no card
                         needed; docs/research.md, section 12).
    train_slowest        the share of the hero's lines, slowest first, that the
                         prosody half is trained on (`dlv-train`; default all).
                         For a fast talker, whose model otherwise rushes.
    echo                 True for a voice recorded with an echo on every line
                         (Rem): sentence_pause is then counted from where the
                         last word ends, and the next sentence starts while
                         the echo is still dying away, as in the recordings
    laugh                a recorded laugh played when the message laughs
                         ("hahaha", "lol"); without one, laughs are synthesised
    effect_clips         pieces of clip ids that mark lines recorded with an
                         effect on the voice (an echo); never used as references
    game_name            the hero's name in the game, where `name` says more
                         than that (Sinclair is two people, so the chat page
                         lists "Sinclair (Henry)" and "Sinclair (Savannah)")
    other_speakers       codenames of the hero's other voices. In the game each
                         chat message from the hero is spoken whole by one of
                         them or by this one, picked at random; the chat page
                         lists each by itself.

Reference clips are chosen by measured arousal (data/dataset/<hero>/labels.json;
`dlv-eval --audition` tries the candidates) and then checked with `dlv-eval`.
Output comes out calmer than its reference, so each clip sits above the level
it is meant to produce. The number before each clip's text is its arousal:
0 is the hero's average, +1 one standard deviation more forceful.

`sentence_pause` is set so that the gap at a full stop matches the hero's own
(measured by `dlv-eval`, which prints the value to use). Synthesised
sentences are trimmed of their own leading and trailing quiet first, so this
is nearly the whole gap.

Anything left out here falls back to data/dataset/<hero>/references.json, the
picks `dlv-eval --audition --apply` saved after training.

docs/heroes/<codename>.md records who each hero is and why these were chosen.
"""

HEROES: dict[str, dict] = {
    "ratking": {
        "name": "Rat King",
        # -0.31: "Look on the bright side Talon. you lived long enough to be killed by a king."
        "default_reference": "ratking_kill_orion_01",
        # +1.18: "I'm throwin' these bad boys all night!"
        "forceful_reference": "ratking_use_power2_09",
        # +2.11: "I'm leading the charge baby!"
        "shouted_reference": "ratking_use_power4_15",
        "sentence_pause": 0.26,
    },
    "viper": {
        "name": "Vyper",
        # -0.33: "Can't help ya I gotta go hide from a loan shark. some cops. and another
        # loan shark." Her deadpan, with the pauses of someone telling a joke.
        "default_reference": "viper_unselect_02",
        # +1.17: "Everything's comin' up V!"
        "forceful_reference": "viper_happy_02",
        # +1.73: "That lady needs to get off my ass! Come back any time pal!"
        "shouted_reference": ["viper_kill_werewolf_05", "viper_near_miss_02"],
        # She is one of the fastest talkers here, and her model outran even
        # her: one-sentence chat lines at 19 letters a second, where her
        # recordings average 15. Asked for slower, with room to land a joke:
        # the prosody half is trained on the slower half of her lines, the
        # speech is slowed a little more, and a full stop gets half a second
        # (her own median is 0.32 s).
        "train_slowest": 0.5,
        "speed": 0.85,
        "sentence_pause": 0.32,
        "comma_retries": 2,
    },
    "drifter": {
        "name": "Drifter",
        # -0.10: "The satisfaction of a job well done."
        "default_reference": "drifter_match_start_werewolf_drifter_convo02_02",
        # +1.5: "Let's see what your insides look like! They took out the Chess player!"
        "forceful_reference": ["drifter_use_power2_03", "drifter_ally_chessmaster_killed_in_lane_01"],
        # +1.7: "I can't wait to rip their lungs out! I won't stop until they're dead!"
        "shouted_reference": ["drifter_upgrade_power1_01", "drifter_desperation_power3_04"],
        "sentence_pause": 0.52,
    },
    "deadpack": {
        "name": "Deadman Danny",
        # -0.20: "Combat isn't for you Violet consider an internship at Fairfax Industries."
        "default_reference": "deadpack_kill_artist_02",
        # +1.03: "At Fairfax Industries we redefine what's safe every day!"
        "forceful_reference": "deadpack_upgrade_power5_06",
        # +1.09: "You can hold the future of warfare in your very hands!"
        "shouted_reference": "deadpack_use_power6_05",
        "sentence_pause": 0.05,
    },
    "doorman": {
        "name": "The Doorman",
        # -0.24: "I hate that our employers are pitting us against each other Infernus."
        "default_reference": "doorman_kill_inferno_04",
        # +1.21: "The stay would be complementary, please, I insist!"
        "forceful_reference": "doorman_match_start_doorman_astro_convo01_05",
        # +1.55: "Don't stop fighting Abrams! You're too predictable Lash!"
        "shouted_reference": ["doorman_ally_atlas_unkillable_03", "doorman_kill_lash_01"],
        "sentence_pause": 0.33,
        "comma_retries": 2,
        # His answer to Vyper's plan to rob the Baroness: seven seconds of
        # "<scoff that turns into uproarious laughter with sigh on the comedown>".
        "laugh": "doorman_match_start_doorman_viper_convo01_02",
        # The speeches of his ultimate echo (a one-second tail; all other
        # lines are dry).
        "effect_clips": ["_power4_on_", "_power4_generic_"],
    },
    "priest": {
        "name": "Venator",
        # -0.31: "And so the gargoyle flies away like the craven huntress she is."
        "default_reference": "priest_enemy_tengu_flies_away_03",
        # +2.2: "Damn you Shiv die! I'll pray for Shelly Fisher Bebop!"
        "forceful_reference": ["priest_enemy_shiv_unkillable_02", "priest_kill_bebop_02"],
        # +2.5: "I fear nothing! I stopped the Time Thief!"
        "shouted_reference": ["priest_use_power2_03", "priest_kill_chrono_03"],
        "sentence_pause": 0.39,
        "comma_retries": 2,
    },
    "viscous": {
        "name": "Viscous",
        # -0.18: "Maybe later we could be friends Paige."
        "default_reference": "viscous_kill_bookworm_04",
        # +1.6: "They took out Krill! Someone help me!"
        "forceful_reference": ["viscous_ally_krill_killed_in_lane_01", "viscous_enemy_krill_grabbed_02"],
        # +1.8: "I stopped Geist! They stopped Shiv!"
        "shouted_reference": ["viscous_kill_ghost_03", "viscous_ally_shiv_killed_in_lane_01"],
        "sentence_pause": 0.31,
        "comma_retries": 2,
    },
    "familiar": {
        "name": "Rem",
        # -0.30: "My friend once told me, that magicians are jerks because they lie for money."
        "default_reference": "familiar_kill_magician_02",
        # +1.6: "Don't pick on me! I hug you!"
        "forceful_reference": ["familiar_use_power1_01", "familiar_use_power2_05"],
        # +0.93: "Do the trick where you die again!"
        "shouted_reference": "familiar_kill_magician_04",
        # Every line of his echoes for about a second.
        "echo": True,
        "sentence_pause": 0.18,
    },
    "ghost": {
        "name": "Lady Geist",
        # -0.54: "Find dignity, and a halfway decent tailor."
        "default_reference": "ghost_match_start_dynamo_ghost_convo01_05",
        # +0.98: "Look out for the damn owl! That brat tried to stab me!"
        "forceful_reference": ["ghost_enemy_orion_see_missile_01", "ghost_kill_fencer_05"],
        # +1.27: "Fighting for them. after everything I've done for you!"
        "shouted_reference": "ghost_kill_kelvin_05",
        "sentence_pause": 0.48,
        "comma_retries": 2,
    },
    "dynamo": {
        "name": "Dynamo",
        # -0.07: "Then close enough. The point is if I hold someone in a black hole are you ok
        # with shooting them?"
        "default_reference": "dynamo_match_start_dynamo_wraith_convo03_09",
        # +0.86: "I admire what the Baxter Society does but I can't let you stop me!"
        "forceful_reference": "dynamo_kill_shiv_03",
        # +0.11: "And now I've picked a fight with the O S I C. great."
        "shouted_reference": "dynamo_kill_haze_03",
        "sentence_pause": 0.34,
        "comma_retries": 2,
    },
    "hornet": {
        "name": "Vindicta",
        # -0.33: "I've been given my chance for revenge. and I won't squander it."
        "default_reference": "hornet_select_05",
        # +1.0: "I have no time for your petty squabbles! The little night terror is dead!"
        "forceful_reference": ["hornet_kill_magician_02", "hornet_kill_familiar_02"],
        # +1.6: "Let's take out the Test Pilot! Ready to take their heads off!" Her only
        # loud lines are pings, so that is what her shout is made of.
        "shouted_reference": ["hornet_ping_attack_deadpack", "hornet_ping_use_ability4_09"],
        "sentence_pause": 0.39,
        "comma_retries": 2,
    },
    "haze": {
        "name": "Haze",
        # -0.04: "This mission will be over soon."
        "default_reference": "haze_happy_09",
        # +1.45: "Geist and her shackled specter will be back!"
        "forceful_reference": "haze_kill_ghost_02",
        # +2.40: "I'll show you what power really looks like!"
        "shouted_reference": "haze_killstreak_mid_02",
        "sentence_pause": 0.24,
        "comma_retries": 2,
    },
    "vampirebat": {
        "name": "Mina",
        # -0.04: "Stupid Arin with their stupid scarf and their stupid case and their stupid family."
        "default_reference": "vampirebat_ally_synth_pass_on_zipline_01",
        # +1.0: "Lady Geist is amazing! You missed your chance to kill me!"
        "forceful_reference": ["vampirebat_ally_ghost_see_big_swap_01", "vampirebat_desperation_power4_01"],
        # +1.8: "Die, die, die! Help me kill this stupid Detective!"
        "shouted_reference": ["vampirebat_desperation_power4_04", "vampirebat_enemy_atlas_unkillable_03"],
        "sentence_pause": 0.23,
        "comma_retries": 2,
    },
    "wraith": {
        "name": "Wraith",
        # -0.13: "I think you're on the run and desperate and might need fifty bucks."
        "default_reference": "wraith_match_start_gigawatt_wraith_convo01_03",
        # +1.3: "All you did was make yourself a target! You just can't stop that guy!"
        "forceful_reference": ["wraith_enemy_bebop_kill_mid_laser_02", "wraith_ally_atlas_unkillable_01"],
        # +2.3: "Don't stop firing! This is absurd! Shoot the damn mole!"
        "shouted_reference": ["wraith_use_power3_08", "wraith_angry_09", "wraith_enemy_krill_grabbed_03"],
        "sentence_pause": 0.34,
        "comma_retries": 2,
    },
    "lash": {
        "name": "Lash",
        # -0.10: "The Lash had to make an exception to his don't punch old people rule."
        "default_reference": "lash_kill_orion_02",
        # +0.94: "Time. to make a grand entrance!"
        "forceful_reference": "lash_leave_base_03",
        # +1.6: "They're really about to hate me! I'll drain their life!"
        "shouted_reference": ["lash_use_curse_03", "lash_use_vampiric_burst_02"],
        "sentence_pause": 0.36,
        "comma_retries": 2,
    },
    "atlas": {
        "name": "Abrams",
        # +0.00: "I'm going to be holding onto a book for dear life. great." The
        # hard-boiled detective's dry understatement, with the beat before
        # the punchline. Third in the audition; the two above it are shorter
        # and say less about him.
        "default_reference": "atlas_upgrade_power4_07",
        # +0.65: "One day I'm gonna die. but it ain't gonna be today!" Stubborn,
        # not excited. The audition's own first choice.
        "forceful_reference": "atlas_select_09",
        # +1.95: "Nothing stops me! This is the end!" The charge and the slam.
        # His loudest recordings are cheers for his team ("Thanks for the
        # assist Ivy!"), which is not how a bruiser shouts at an enemy.
        "shouted_reference": ["atlas_use_power1_10", "atlas_use_power4_07"],
        "sentence_pause": 0.38,
    },
    "orion": {
        "name": "Grey Talon",
        # -0.35: "I will find their trail. and I will end them." The hunter:
        # low, grave, few words. The audition's first choice ("I've survived
        # certain death before. I can do it again.") came out livelier than
        # he is and a little quick.
        "default_reference": "orion_upgrade_power1_08",
        # +1.9: "Damn it Shiv. die! I'll fight 'till my dying breath!" Cold
        # fury, never excitement.
        "forceful_reference": ["orion_enemy_shiv_unkillable_03", "orion_angry_10"],
        # +1.8: "I can call on the spirits again! Victory is slipping through
        # my fingers!" The only pair that put "!!" clearly above "!".
        "shouted_reference": ["orion_use_ability_refresher_03", "orion_sad_03"],
        # His own full stop is 0.90 s, the longest of the cast.
        "sentence_pause": 0.70,
        "comma_retries": 2,
    },
    "gigawatt": {
        "name": "Seven",
        # +0.06: "Heavens no. I'm interested in becoming a god not playing one."
        # The megalomaniac at his most measured. The audition's first choice
        # ("This city suits me. and it will be mine.") is as much him, but a
        # recogniser lost half as many words again with it.
        "default_reference": "gigawatt_match_start_frank_gigawatt_convo01_03",
        # +2.29: "Their abilities will be, useless!" Imperious, and the only
        # clip that makes "!" louder than "." for him; the six others tried
        # left the two the same. Used for "!!" as well.
        "forceful_reference": "gigawatt_use_silencer_03",
        "shouted_reference": "gigawatt_use_silencer_03",
        # The hardest voice of the cast to get words out of. His prosody half
        # is trained twice as long as the others' and sampled more cautiously:
        # together they took a recogniser's errors from 23% of his words to
        # 10% (it gets 5% of his real recordings wrong).
        "gpt_epochs": 30,
        "temperature": 0.8,
        "top_k": 10,
        # That "!" clip makes short lines quick (16.8 letters a second; he
        # speaks at 13.3), so everything is slowed a little.
        "speed": 0.92,
        "sentence_pause": 0.35,
        "comma_retries": 2,
    },
    "bebop": {
        "name": "Bebop",
        # -0.17: "Mina. you weren't ready to face someone like me." Confident
        # and plain-spoken; the audition's first choice.
        "default_reference": "bebop_kill_vampirebat_05",
        # +2.4: "Come here! Hello hello hello! Doesn't get better than this!"
        # The hook, the Cockney greeting and his relish for a fight. His loud
        # lines are all under two seconds, so three are joined.
        "forceful_reference": ["bebop_hook_lands_01", "bebop_use_power1_04", "bebop_kill_anyhero_05"],
        # +2.5: "Doesn't get better than this! Time to get the best gear out
        # there!" No reference makes his shout louder than his raised voice:
        # fourteen were auditioned and three measured in full.
        "shouted_reference": ["bebop_kill_anyhero_05", "bebop_t4_shop_reminder_03"],
        # His model talks slowly: 12.5 letters a second on one-sentence
        # lines, under three quarters of his own. The one calm clip that
        # gave his pace ("Nothing like a good ol' fist fight...") lost whole
        # words ("Nice shot." heard as "Not sure."), so the speech is sped up
        # instead.
        "speed": 1.13,
        "sentence_pause": 0.32,
        "comma_retries": 2,
    },
    "forge": {
        "name": "McGinnis",
        # -0.19: "You guys want to keep throwing yourselves on the murder pile
        # that's your business." Wry, blunt, and as quick as she is.
        "default_reference": "forge_killstreak_high_01",
        # +1.3: "Hey we were just starting to have fun! Then let's have some
        # healthy arrogance!" Glee, which is what raises her voice.
        "forceful_reference": ["forge_near_miss_03", "forge_match_start_kelvin_forge_convo03_05"],
        # +1.8: "Don't let them out position us! Hey we were just starting to have fun!"
        "shouted_reference": ["forge_use_power3_05", "forge_near_miss_03"],
        "sentence_pause": 0.33,
        "comma_retries": 2,
    },
    "chrono": {
        "name": "Paradox",
        # -0.17: "For, such a brilliant mind, you made some stupid choices."
        # Smug and unhurried. The audition's first choice was her time joke
        # ("Time's wasting. Heh. That was a little time joke."), which has a
        # two-second silence in it and sounded least like her (0.68 to 0.80).
        "default_reference": "chrono_kill_dynamo_01",
        # +0.86: "Took out the egomaniac! You can't hide forever!" A taunt.
        "forceful_reference": ["chrono_kill_lash_03", "chrono_hunt_02"],
        # +2.0: "Surprise! Took out Haze! I took out Geist!" Delight in the
        # job. The audition's pick for both levels was an alarm call ("They
        # took the Rejuvenator we need to be smart!"), a little louder but
        # the same for "!" and "!!".
        "shouted_reference": ["chrono_desperation_power4_03", "chrono_kill_haze_04", "chrono_kill_ghost_01"],
        # Her model talks slowly whatever it imitates: 12.3 letters a second
        # on one-sentence lines, under three quarters of her own. Sped up to
        # her slower lines' pace.
        "speed": 1.14,
        "sentence_pause": 0.40,
    },
    "inferno": {
        "name": "Infernus",
        # -0.45: "Brother. if you don't take her to Jezebel's. I will take it as
        # a personal insult." The laid-back bartender talking up his bar. It
        # tied with the audition's first choice and, unlike it, keeps commas.
        "default_reference": "inferno_match_start_inferno_mirage_convo01_02",
        # +1.6: "I'll set a fire, like New York's never seen! No one escapes!"
        # Fired up but still cool.
        "forceful_reference": ["inferno_upgrade_power3_09", "inferno_use_phantom_strike_02"],
        # +2.1: "Turn them to ashes! You're not killing me!" The fire let
        # loose. The audition's pick was louder still, but it is a complaint
        # and a warning ("I need to get my shit together! Vindicta's taking
        # shots!") and sounded less like him (0.60 to 0.64).
        "shouted_reference": ["inferno_use_power4_06", "inferno_desperation_power2_03"],
        "sentence_pause": 0.60,
        "comma_retries": 2,
    },
    "kelvin": {
        "name": "Kelvin",
        # -0.03: "We're all looking for answers Holliday. sadly, you won't be
        # getting yours today." Warm and unhurried, kindly even to an enemy.
        "default_reference": "kelvin_kill_astro_03",
        # +1.5: "I, never give up! Come out and face me with courage!" Hearty bravado.
        "forceful_reference": ["kelvin_angry_10", "kelvin_hunt_02"],
        # +2.1: "They can't stop me! Admit it! You're outmatched!" As loud as
        # the audition's pick ("For god's sake die! They can't stop me!") and
        # closer to his voice (0.77 to 0.71), without the exasperation.
        "shouted_reference": ["kelvin_use_unstoppable_01", "kelvin_kill_anyhero_08"],
        "sentence_pause": 0.43,
    },
    "tengu": {
        "name": "Ivy",
        # -0.06: "Well. They had moxie. I mean, they're dead but. moxie."
        # Upbeat and a little goofy. Level with the audition's first choice
        # ("They can keep the money. we got what we came for.") on every
        # figure, and more like her.
        "default_reference": "tengu_melee_kill_04",
        # +1.3: "Abrams is leading the charge! Welcome to New York!" Cheerful
        # and fierce. The audition preferred two alarm calls ("Someone stop
        # Abrams from healing! Shiv isn't going down!"): louder, but worried.
        "forceful_reference": ["tengu_ally_atlas_unkillable_03", "tengu_killstreak_start_02"],
        # +1.4: those alarm calls, the loudest she gets.
        "shouted_reference": ["tengu_enemy_atlas_unkillable_03", "tengu_enemy_shiv_unkillable_03"],
        "sentence_pause": 0.18,
    },
    "synth": {
        "name": "Pocket",
        # -0.35: "We have the same goals it's a shame we couldn't work
        # together." Quiet and guarded. The audition's pick ("...you're just
        # another rich asshole.") is their cheeky side, and plain chat came
        # out livelier than Pocket is (-0.03 against -0.24).
        "default_reference": "synth_kill_punkgoat_05",
        # +0.34: "The government was never going to stop Fairfax Industries. but I can."
        "forceful_reference": "synth_kill_haze_01",
        # +2.2: "I wish it didn't have to be like this! I'm a Fairfax. I can
        # handle the pressure!" Strained, not boastful: they hate violence.
        "shouted_reference": ["synth_kill_trapper_04", "synth_last_one_standing_02"],
        # A fast talker (18.4 letters a second) whose model went faster still.
        "speed": 0.93,
        "sentence_pause": 0.58,
        "comma_retries": 2,
    },
    "astro": {
        "name": "Holliday",
        # -0.42: "Great, now there's blood on my boots. Those were a gift."
        # Dry and tired. Chosen from the wiki's description of her, and the
        # audition's clear first choice as well.
        "default_reference": "astro_melee_kill_04",
        # +1.1: "Take 'em out before they escape! Setting up a bounce pad!"
        "forceful_reference": ["astro_use_power4_08", "astro_use_power2_01"],
        # +1.9: "That's it! I got something for ya! Shoot 'em before they
        # escape!" Her angriest line and two calls from a gunfight. She does
        # not shout much: her loud lines are all under two seconds.
        "shouted_reference": ["astro_angry_08", "astro_use_power1_09", "astro_use_power4_10"],
        "sentence_pause": 0.39,
    },
    "mirage": {
        "name": "Mirage",
        # -0.51: "The Djinn won't rest until Paradox, is dismantled." Calm and
        # formal: the bodyguard speaking for his employer. Chosen from the
        # wiki's description and first in the audition too.
        "default_reference": "mirage_kill_chrono_03",
        # +1.4: "This. is our moment of triumph! Your abilities, are useless!"
        "forceful_reference": ["mirage_leave_base_05", "mirage_use_unstoppable_03"],
        # +2.1: "Don't let them escape! For the djinn! I will not, fail
        # Nashala!" The scream the rest of the cast teases him about: the
        # loudest of eighteen candidates. The audition preferred a quieter
        # triple that sounded a little more like him (0.64 to 0.58).
        "shouted_reference": ["mirage_use_power1_10", "mirage_desperation_power3_04", "mirage_use_power2_07"],
        "sentence_pause": 0.61,
    },
    "nano": {
        "name": "Calico",
        # -0.19: "I don't care if he tried to kill me, The Baroness is still
        # the best hotel in Manhattan." The snob: cool, brisk, unbothered.
        # Chosen from the wiki's description; first in the audition too.
        "default_reference": "nano_kill_doorman_02",
        # +1.5: "Damn it Mc Ginnis stop dying! Ignore her Ava. she's an
        # idiot!" Sharp contempt, composure kept.
        "forceful_reference": ["nano_ally_forge_killed_in_lane_01", "nano_match_start_werewolf_nano_convo02_07"],
        # +2.3: "Next time, just stay out of my way! Damn it Mc Ginnis stop dying!"
        "shouted_reference": ["nano_kill_chrono_04", "nano_ally_forge_killed_in_lane_01"],
        "sentence_pause": 0.23,
        "comma_retries": 2,
    },
    "shiv": {
        "name": "Shiv",
        # -0.28: "Don't worry Holliday, when this is over I'll kill The
        # Troubadour on your behalf." Cocky and easy. The audition's pick
        # ("The Baxter Society saved my life. and now I'm gonna save yours.")
        # is him in earnest, and plain chat came out as forceful as his "!".
        "default_reference": "shiv_kill_astro_03",
        # +1.8: "Time to tap into my baser instincts! Get out of here with
        # that trash!" The rage.
        "forceful_reference": ["shiv_upgrade_power4_08", "shiv_angry_03"],
        # +3.0: "Wait till you see me stab something! I'll show 'em the tricks
        # of the trade!" Bloodthirsty glee, and one of only two candidates of
        # sixteen that produced a real shout.
        "shouted_reference": ["shiv_match_start_ghost_shiv_convo03_04", "shiv_upgrade_power4_09"],
        "sentence_pause": 0.40,
        "comma_retries": 2,
    },
    "warden": {
        "name": "Warden",
        # -0.13: "Your vengeance is justified Vindicta. but your time has long
        # since passed." A ruling, delivered gravely. The audition's clear
        # first choice.
        "default_reference": "warden_kill_hornet_02",
        # +1.2: "Be careful, Geist can swap! This is slipping through our
        # grasp!" A call across a battlefield.
        "forceful_reference": ["warden_enemy_ghost_ping_with_swap_01", "warden_concerned_08"],
        # +1.0: "This isn't where I die! There's still fight left in me!" His
        # Last Stand lines. A three-shout war cry was tried for this level
        # with these as "!", and came out the quieter of the two.
        "shouted_reference": ["warden_desperation_power4_03", "warden_desperation_power4_04"],
        "sentence_pause": 0.52,
    },
    "krill": {
        "name": "Mo & Krill",
        # +0.01: "Sorry, but we're not cat people. Come to think of it we're
        # not even people." Krill: polite, quick, pleased with his own joke.
        # Chosen from the wiki's description; first in the audition too.
        "default_reference": "krill_kill_nano_06",
        # +1.4: "Who cares if it's not fair it works! Here's sand in your eye!"
        # Scrappy. The audition's pick was him offering his manuscript.
        "forceful_reference": ["krill_upgrade_power3_06", "krill_use_power3_02"],
        # +1.5: "New York belongs to, us! Were not dyin' today!"
        "shouted_reference": ["krill_killstreak_high_02", "krill_use_power1_10"],
        "sentence_pause": 0.33,
    },
    "punkgoat": {
        "name": "Billy",
        # -0.06: "Goat horns get zero respect in this city, it's all Ixian
        # this, ram horns that." Already irritated, mid-rant. Chosen from the
        # wiki's description, and the audition's clear first choice as well.
        "default_reference": "punkgoat_upgrade_power2_07",
        # +1.20: "You sucked in the arctic, you suck in the city, what are you
        # good at?" Angry.
        "forceful_reference": "punkgoat_kill_kelvin_05",
        # +1.4: "Put me down pig! I'm gonna get out of here and I'm gonna kick
        # your ass!" Furious. The audition used the "!" clip again, which
        # left "!!" no louder than "!".
        "shouted_reference": ["punkgoat_enemy_astro_lassoed_02", "punkgoat_enemy_astro_lassoed_03"],
        "sentence_pause": 0.22,
    },
    "bookworm": {
        "name": "Paige",
        # -0.28: "It's not easy to land, but man is it satisfying when I do."
        # Bright and pleased with herself. Chosen from the wiki's description:
        # the audition's first choice measured as well, but is a worried line
        # ("He's going to be back and he'll be looking for retribution.").
        "default_reference": "bookworm_upgrade_power3_04",
        # +1.29: "You just got knocked out by Arthur Pendragon!" joined to her
        # "Butterscotch!" line. Delighted, the heroine of her own story.
        "forceful_reference": ["bookworm_melee_kill_04", "bookworm_hunt_03"],
        # +2.06: "I call on the lady of the lake! Fight for Avalon! I'll save
        # the day!"
        "shouted_reference": ["bookworm_use_power3_01", "bookworm_use_power4_10", "bookworm_use_power4_08"],
        "sentence_pause": 0.25,
    },
    "frank": {
        "name": "Victor",
        # -0.28: "I'm the last one standing... no surprise there." Weary and
        # dry. Chosen from the wiki's description; the audition's first
        # choice ran quicker than he does.
        "default_reference": "frank_last_one_standing_02",
        # +1.39: "Don't you get it, I can't die!" and "I can control the
        # pain..." Pain turned outward, not cheer.
        "forceful_reference": ["frank_killstreak_high_01", "frank_use_power3_05"],
        # +1.62: "I can control the pain..." and "Get this mole off me!" The
        # audition used the "!" clips again, which left "!!" no louder.
        "shouted_reference": ["frank_use_power3_05", "frank_enemy_krill_grabbed_03"],
        "sentence_pause": 0.37,
    },
    "fencer": {
        "name": "Apollo",
        # -0.32: "I'm not some drunk pit fighter, Bebop, I'm a real talent."
        # Poised and haughty. Chosen from the wiki's description, and the
        # audition's first choice as well.
        "default_reference": "fencer_kill_bebop_03",
        # +1.18: "Face me if you dare!" and "Die with some dignity!" A
        # duellist's flourish: proud, not angry. The audition's first choice
        # was a warning about another hero ("Keep your distance from Yamato!").
        "forceful_reference": ["fencer_use_colossus_03", "fencer_near_miss_03"],
        # +1.50: "Release me at once!" and "Quit hiding, come out and face
        # me!" The audition used the "!" clips again, which left "!!" quieter
        # than "!".
        "shouted_reference": ["fencer_enemy_astro_lassoed_01", "fencer_hunt_02"],
        "sentence_pause": 0.33,
        # Plain chat came out at 14.3 letters a second, a shade under the
        # slower quarter of his own lines (14.4).
        "speed": 1.04,
    },
    "unicorn": {
        "name": "Celeste",
        # -0.62: "She was a cutie. Evil. But great hair." Warm showbiz
        # patter, and a compliment even for an enemy. Chosen from the wiki's
        # description, and the audition's first choice as well.
        "default_reference": "unicorn_kill_ghost_01",
        # +1.21: "Oh you had this whole gothic masquerade thing goin-"
        # Delighted, not angry.
        "forceful_reference": "unicorn_match_start_unicorn_vampirebat_convo01_03",
        # +2.23: "Conjuring light! Prismatic knives! Shine bright!" Showtime:
        # the cries of her act. The audition's first choice was two call-outs
        # about other heroes ("Get back here Sheriff!").
        "shouted_reference": ["unicorn_use_power4_17", "unicorn_use_power4_13", "unicorn_use_power4_28"],
        "sentence_pause": 0.34,
    },
    "necro": {
        "name": "Graves",
        # -0.73: "The people who worked at Pier 31 don't have kind things to
        # say about you." Deadpan, and speaking for the dead. The audition's
        # first choice; the blunter lines picked from the wiki's description
        # all ran a good deal quicker than she does.
        "default_reference": "necro_kill_inferno_04",
        # +1.22: "You can't run from me!" and "For God's sake Infernus, stop
        # trying to light me on fire!" Annoyed, not heroic.
        "forceful_reference": ["necro_desperation_power4_03", "necro_kill_inferno_02"],
        # +1.45: "You can't run from me! Shiv is still in this! I am the
        # Reaper's handmaiden!" The audition used these for "!" as well,
        # which left "!!" no louder than "!".
        "shouted_reference": ["necro_desperation_power4_03", "necro_ally_shiv_unkillable_01",
                              "necro_desperation_power4_05"],
        "sentence_pause": 0.36,
        # Plain chat came out at 18.7 letters a second, over her median of 18.3.
        "speed": 0.97,
    },
    "werewolf": {
        "name": "Silver",
        # -0.54: "I threw these at Vyper so many times she started carrying
        # 'em around herself." Dry and tired. Chosen from the wiki's
        # description; the audition's first choice was a flatter line and
        # no better for pace.
        "default_reference": "werewolf_upgrade_power1_10",
        # +0.84: "Damn it, there's too many of 'em!" and "You're not giving
        # me any choice!" Her temper snapping.
        "forceful_reference": ["werewolf_outnumbered_01", "werewolf_desperation_power4_02"],
        # +1.68: "Holliday, put me down!" and "Get back here you coward!" The
        # audition gave "!" and "!!" clips that came out equally loud.
        "shouted_reference": ["werewolf_enemy_astro_lassoed_01", "werewolf_enemy_astro_bounce_escape_01"],
        "sentence_pause": 0.41,
        # The model drawls more than she does: plain chat at 15.1 letters a
        # second and exclaimed at 15.9, against 16.1 for the slower quarter of
        # her own lines and a median of 18.3.
        "speed": 1.08,
    },
    "chessmaster": {
        "name": "Solomon",
        # -0.22: "The myth you sell to people is so much less interesting than
        # the man you truly are." Honest without cruelty, and unhurried.
        # Chosen from the wiki's description. The audition's first choice
        # ("Who knows what will happen. That's what makes life exciting.")
        # crammed short words together in 3 takes of 84; this one in none.
        "default_reference": "chessmaster_kill_lash_05",
        # +1.37: "First rule of the hustle: let them think they're winning."
        # Firm, never frantic.
        "forceful_reference": "chessmaster_desperation_power4_03",
        # +2.17: "I'm still in this", "God I love this city" and "I've
        # stopped the slasher." The audition used its "!" clip again, which
        # left "!!" no louder than "!".
        "shouted_reference": ["chessmaster_desperation_power1_04", "chessmaster_killstreak_start_05",
                              "chessmaster_kill_shiv_04"],
        "sentence_pause": 0.41,
    },
    "nurse": {
        "name": "Nurse Harrow",
        # -0.21: "I don't particularly care if you like me or not. I am
        # effective and I deliver results." Crisp and severe. Chosen from the
        # wiki's description, and the audition's first choice as well.
        "default_reference": "nurse_select_04",
        # +1.58: "Get out of my sight!", "You have no power here!" and "You
        # disgust me!" A governess's reprimand. The audition's choice by
        # measurement ("Perhaps an octopus. Kids love cephalopods.") left "!"
        # no more forceful than ".".
        "forceful_reference": ["nurse_use_power5_10", "nurse_desperation_power5_03", "nurse_kill_viper_02"],
        # +2.12: "Face death with courage!", "Get out of my sight!" and "You
        # have no power here!" Only these two sets came out clearly forceful.
        "shouted_reference": ["nurse_desperation_power6_01", "nurse_use_power5_10", "nurse_desperation_power5_03"],
        "sentence_pause": 0.43,
    },
    "artist": {
        "name": "Violet",
        # -0.26: "I'm an art major. I know how to deal with pretentious
        # assholes." Young, casual and dry. Chosen from the wiki's
        # description; the audition's first choice came out flatter and well
        # over her pace.
        "default_reference": "artist_kill_fencer_04",
        # +1.13: "Gotta finish this piece before I'm dead" and "She thought
        # she was being sneaky." Worked up about the art, and her commas stay
        # as short as her own.
        "forceful_reference": ["artist_desperation_power3_05", "artist_enemy_haze_kill_when_invisible_03"],
        # +2.14: "Paint fast, paint fast" and "I took out Lady Geist! Oh god I
        # took out Lady Geist". The audition used its "!" clips again.
        "shouted_reference": ["artist_desperation_power3_03", "artist_kill_ghost_04"],
        "sentence_pause": 0.50,
        # At full speed plain chat ran at 20.2 letters a second; her median
        # is 18.0.
        "speed": 0.93,
    },
    "baba": {
        "name": "Baba",
        # -0.13: "OK, so the government isn't completely useless after all."
        # A cranky New Yorker's grudging praise. Chosen from the wiki's
        # description, and the audition's first choice as well.
        "default_reference": "baba_ally_haze_interrupt_with_finesse_01",
        # +1.08: "I didn't think the Savior of Spanish Harlem would be such a
        # coward!" Scolding. The wiki pick and the audition's first choice.
        "forceful_reference": "baba_enemy_tengu_flies_away_02",
        # +2.06: "This isn't your jurisdiction Holliday" and "Help me kill
        # this crazy sonofabitch!" Likewise both.
        "shouted_reference": ["baba_enemy_astro_lassoed_02", "baba_enemy_shiv_unkillable_01"],
        "sentence_pause": 0.20,
        # "<fun loving cackle>": the wiki calls her "a cackling force".
        "laugh": "baba_use_power2_10",
    },
    # Sinclair is two people in one body, Henry and Savannah, and the game
    # swaps between them. Each has a voice; a chat message from Sinclair is
    # spoken whole in one of the two, picked at random (`other_speakers`).
    # Both are recorded almost wholly in pings, with under ten minutes each,
    # so most of their reference clips are two or more short lines joined.
    "magician": {
        "name": "Sinclair (Henry)",
        "game_name": "Sinclair",
        "other_speakers": ["magician_savannah"],
        # -0.39: "I'd say we'll do our best, but Savannah consistently gives
        # it 35%". Sardonic about Savannah. Chosen from the wiki's
        # description, and the audition's first choice as well.
        "default_reference": "magician_henry_select_09",
        # +0.72: "I AM HENRY THE MAGNIFICENT" and "Introducing the spectacular
        # Savannah". The showman. Likewise both.
        "forceful_reference": ["magician_henry_use_power4_07", "magician_henry_use_power2_03"],
        # +1.96: "Savannah!", "Stay together!", "Let's take out the enemy!"
        # and "Defend the base!" His long lines are all at one level, which
        # left "!!" no louder than "!"; his loudest lines are short ones.
        "shouted_reference": ["magician_henry_use_power2_10", "magician_henry_ping_stay_together",
                              "magician_henry_ping_attack_enemy", "magician_henry_ping_defend_base_01"],
        "sentence_pause": 0.33,
        # At full speed plain chat ran at 19.4 letters a second; his median
        # is 18.9.
        "speed": 0.97,
    },
    "magician_savannah": {
        "name": "Sinclair (Savannah)",
        # +0.20: "You're about to watch something you've never seen in your
        # life". The same patter, more gently. Chosen from the wiki's
        # description, and the audition's first choice as well.
        "default_reference": "magician_savannah_select_07",
        # +1.17: "Meet my lovely assistant" and "Introducing the magnificent
        # Henry". The audition's first choice.
        "forceful_reference": ["magician_savannah_use_power2_02", "magician_savannah_use_power2_03"],
        # +1.33: "Meet my lovely assistant" and "Time for some misdirection".
        # The audition used its "!" clips again.
        "shouted_reference": ["magician_savannah_use_power2_02", "magician_savannah_use_power1_08"],
        "sentence_pause": 0.40,
        # At full speed plain chat ran at 18.4 letters a second; her median
        # is 17.9.
        "speed": 0.97,
    },
    # 532 of Yamato's recordings are in Japanese and subtitled only "Speaks
    # Japanese"; they are left out. The 1,216 in English with her accent are
    # mostly short, so her reference clips are short lines joined.
    "yamato": {
        "name": "Yamato",
        # +0.03: "I will throw acid in your face." and "And yet you are still
        # stupid." Cold and curt. Chosen from the wiki's description, and the
        # audition's first choice as well.
        "default_reference": ["yamato_match_start_yamato_lash_convo03_04",
                              "yamato_match_start_yamato_punkgoat_convo01_03"],
        # +1.37: "Help me kill the Ixian!" and "Follow the Ixian to battle!"
        # An order. The audition's first choice.
        "forceful_reference": ["yamato_enemy_atlas_unkillable_02", "yamato_ally_atlas_big_stun_02"],
        # +2.65: "Shut up.", "Help me kill Shiv!" and "Help me kill the
        # Ixian!" The audition used its "!" clips again.
        "shouted_reference": ["yamato_kill_punkgoat_02", "yamato_enemy_shiv_unkillable_02",
                              "yamato_enemy_atlas_unkillable_02"],
        "sentence_pause": 0.30,
        # Her model talks slowly whatever clip it imitates: 13.0 letters a
        # second on plain lines, where three quarters of her own are over 14.7.
        "speed": 1.15,
    },
}


def speakers(hero: str) -> list[str]:
    """The voices a hero's chat messages may be spoken in: the hero's own, then its `other_speakers`."""
    return [hero, *HEROES.get(hero, {}).get("other_speakers", [])]


def speed(hero: str) -> float:
    """The hero's `speed` setting; 1.0 when it is not set."""
    return float(HEROES.get(hero, {}).get("speed", 1.0))


def gpt_share(hero: str) -> float:
    """The hero's `gpt_share`: how much of the trained prosody half is kept."""
    share = float(HEROES.get(hero, {}).get("gpt_share", 1.0))
    if not 0 <= share <= 1:
        raise ValueError(f"{hero}: gpt_share must be between 0 and 1, not {share}")
    return share


def sampling(hero: str) -> dict:
    """The hero's `temperature` and `top_k`, as keyword arguments for `GsvServer.takes`."""
    config = HEROES.get(hero, {})
    return {"temperature": float(config.get("temperature", 1.0)), "top_k": int(config.get("top_k", 15))}
