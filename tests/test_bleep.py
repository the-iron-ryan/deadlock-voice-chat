"""The bleep over words the chat has starred out."""
import gzip
import math
import tempfile
import unittest
from array import array
from pathlib import Path
from unittest import mock

from deadlock_voice import bleep, game, paths
from deadlock_voice.audio import read_wav, write_wav
from deadlock_voice.text import ChatNormalizer, has_words

RATE = 32000


def shown(text: str) -> str:
    """A typed message as the mod shows it once its starred words are guessed."""
    return bleep.shown(bleep.mark(text))


def wav_of(*parts: tuple[float, float, float]) -> bytes:
    """(seconds, pitch, loudness) after one another, as a wav."""
    samples = array("h")
    for seconds, pitch, loud in parts:
        samples.extend(int(loud * math.sin(2 * math.pi * pitch * i / RATE)) for i in range(int(seconds * RATE)))
    return write_wav(samples, RATE)


def samples_of(wav: bytes) -> array:
    """The samples of a 16-bit wav."""
    return read_wav(wav).samples


def share(samples: array, pitch: float) -> float:
    """How much of the sound is this one pitch, 0 to 1."""
    if not any(samples):
        return 0.0
    a = sum(s * math.sin(2 * math.pi * pitch * i / RATE) for i, s in enumerate(samples))
    b = sum(s * math.cos(2 * math.pi * pitch * i / RATE) for i, s in enumerate(samples))
    return 2 * (a * a + b * b) / len(samples) / sum(s * s for s in samples)


def starring(*patterns: str) -> mock._patch:
    """As if the chat starred out the words these patterns match, whatever Steam has on this computer."""
    return mock.patch.object(bleep, "hidden_swears", return_value=bleep.starred_among(patterns))


class Guessing(unittest.TestCase):
    """With a chat that stars out every swear."""

    def setUp(self):
        self.enterContext(starring(r"\w+"))

    def test_the_words_around_it_say_which_swear(self):
        for typed, said in {
            "what the **** are you doing": "what the f*ck are you doing",
            "you piece of ****": "you piece of sh*t",
            "holy **** nice shot": "holy sh*t nice shot",
            "**** you haze": "f*ck you haze",
            "******* noob team": "f***ing noob team",
            "son of a *****": "son of a b*tch",
            "get your *** to mid": "get your *ss to mid",
            "that's ********": "that's bullsh*t",
            "we're ******": "we're f*cked",
            "zero ***** given": "zero f*cks given",
            "what a *********** of a fight": "what a clusterf*ck of a fight",
        }.items():
            self.assertEqual(shown(typed), said)

    def test_letters_that_are_left_decide(self):
        for typed, said in {"f**k this": "f*ck this", "sh*t team": "sh*t team", "****ing idiot": "f***ing idiot",
                            "bull****": "bullsh*t", "mother****er": "motherf*cker"}.items():
            self.assertEqual(shown(typed), said)

    def test_where_it_may_be_a_slur_nothing_is_guessed(self):
        for typed in ("you ****", "a ***** like you", "you *******", "these ******", "n****r", "f****t", "f**", "n***a"):
            self.assertIn(bleep.WHOLE, bleep.mark(typed), typed)
            self.assertNotIn(bleep.MIDDLE, bleep.mark(typed), typed)

    def test_every_word_in_the_list_is_covered_somewhere_in_the_middle_or_front(self):
        for word, (start, end) in bleep.COVERED.items():
            self.assertTrue(0 <= start < end < len(word), word)

    def test_other_stars_are_left_alone(self):
        for typed in ("*you're", "2*3", "gg", "**********************"):
            self.assertEqual(bleep.mark(typed), typed)
        self.assertEqual(bleep.mark("**help**"), "help")

    def test_swears_the_chat_shows_are_spoken_as_they_are(self):
        self.assertEqual(bleep.mark("damn this ****"), f"damn this {bleep.MIDDLE}shit")
        self.assertEqual(bleep.mark("fuck this shit"), "fuck this shit")


class SteamsList(unittest.TestCase):
    """What stands behind the stars is one of the words Steam stars out."""

    def test_a_word_steam_leaves_standing_is_not_guessed(self):
        with starring(*bleep.STARRED_BY_DEFAULT):
            for typed, said in {
                "holy **** nice shot": "holy f*ck nice shot",  # not "shit": the chat would have shown it
                "what the **** are you doing": "what the f*ck are you doing",
                "**** man": "f*ck man",
                "******* noob team": "f***ing noob team",
            }.items():
                self.assertEqual(shown(typed), said)
            for typed in ("you piece of ****", "son of a *****", "get your *** to mid", "that's ********", "an *******"):
                self.assertIn(bleep.WHOLE, bleep.mark(typed), typed)
                self.assertNotIn(bleep.MIDDLE, bleep.mark(typed), typed)

    def test_stars_a_player_typed_stand_for_any_swear(self):
        with starring(*bleep.STARRED_BY_DEFAULT):
            self.assertEqual(shown("sh*t team"), "sh*t team")
            self.assertEqual(shown("bull**** call"), "bullsh*t call")

    def test_which_of_our_words_a_list_stars(self):
        starred = bleep.starred_among(["f+[uv]+[k]+(ed|er|ing?)?", r"\w*f+u+c+k+\w*", "c(o|aw)c?k", "(unclosed", "долбоеб"])
        self.assertLessEqual({"fuck", "fucking", "motherfucker", "clusterfuck", "cock"}, starred)
        self.assertFalse(starred & {"shit", "ass", "cocks", "bitch", "damn"})
        self.assertLessEqual({"fuck", "cunt", "cock", "cum", "fucking"}, bleep.starred_among(bleep.STARRED_BY_DEFAULT))
        self.assertFalse(bleep.starred_among(bleep.STARRED_BY_DEFAULT) & {"shit", "ass", "bitch", "dick", "damn"})

    def lists_in(self, root: Path) -> list[str]:
        with mock.patch.object(paths, "steam_roots", return_value=[root / "absent", root]):
            return [path.relative_to(root).as_posix() for path in paths.steam_filter_lists()]

    def test_the_list_is_found_where_steam_keeps_it(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertEqual(self.lists_in(root), [])
            (root / "resource").mkdir()
            (root / "resource/filter_profanity_english.txt.gz").write_bytes(gzip.compress(b"\xef\xbb\xbfc+u+n+t+\\w*\r\n"))
            (root / "resource/filter_banned_english.txt.gz").write_bytes(gzip.compress(b"x"))
            self.assertEqual(self.lists_in(root), ["resource/filter_profanity_english.txt.gz"])  # as installed
            with mock.patch.object(paths, "steam_roots", return_value=[root]):
                self.assertEqual(bleep.filter_patterns()[0], [r"c+u+n+t+\w*"])
            for where in ("resource", "ubuntu12_32/resource"):  # Windows, Linux
                (root / where).mkdir(parents=True, exist_ok=True)
                (root / where / "filter_profanity_english_cached.txt").write_bytes(
                    b"\xef\xbb\xbf\\w*f+u+c+k+\\w*\r\n\r\nkys\r\n")
                (root / where / "filter_profanity_english_cached_timestamp.txt").write_text("Wed, 11 Nov 2026")
                (root / where / "filter_banned_english_cached.txt").write_text("x")
            self.assertEqual(self.lists_in(root), ["resource/filter_profanity_english_cached.txt",
                                                   "ubuntu12_32/resource/filter_profanity_english_cached.txt"])
            with mock.patch.object(paths, "steam_roots", return_value=[root]):
                found, source = bleep.filter_patterns()
            self.assertEqual(found, [r"\w*f+u+c+k+\w*", "kys"])
            self.assertIn("filter_profanity_english_cached.txt", source)

    def test_without_steams_list_its_default_words_are_assumed(self):
        with mock.patch.object(paths, "steam_roots", return_value=[]):
            found, source = bleep.filter_patterns()
        self.assertEqual(found, list(bleep.STARRED_BY_DEFAULT))
        self.assertIn("not found", source)


class Text(unittest.TestCase):
    def test_the_mark_comes_through_the_chat_rules(self):
        self.assertEqual(ChatNormalizer(set())("wtf **** this :)").text, f"what the hell {bleep.MIDDLE}fuck this")

    def test_a_message_of_stars_has_something_to_say(self):
        self.assertTrue(has_words("****"))
        self.assertFalse(has_words("**"))

    def test_leaving_the_word_out(self):
        self.assertEqual(bleep.without_marked(bleep.mark("what the **** are you doing")), "what the are you doing")
        self.assertEqual(bleep.without_marked(bleep.mark("****!")), "!")


class Settings(unittest.TestCase):
    def test_the_values_tuned_by_ear_are_the_ones_in_the_settings_file(self):
        self.assertEqual((bleep.ALONE_RATE, bleep.ALONE_STRENGTH, bleep.MOST_PEAK), (32000, 3000.0, 32000.0))
        self.assertEqual((bleep.LOW_PASS_HZ, bleep.EDGE_REACH_SECONDS), (500, 0.02))

    def test_a_bleep_by_itself_is_at_the_rate_the_voices_are_played_at(self):
        alone = read_wav(bleep.tone())
        self.assertEqual((alone.rate, len(alone.samples)), (game.PLAY_RATE, int(bleep.TONE_SECONDS * RATE)))
        self.assertEqual(max(alone.samples), int(3000.0 * math.sqrt(2)))


class Covering(unittest.TestCase):
    """A made-up "fuck": a high hiss, a low vowel, a high hiss."""

    def setUp(self):
        self.wav = wav_of((0.2, 6000, 2000), (0.1, 200, 12000), (0.2, 6000, 2000))
        self.letters = [[("f", 0.10, 0.12), ("u", 0.24, 0.26), ("c", 0.31, 0.33), ("k", 0.36, 0.38)]]

    def test_the_vowel_is_gone_and_both_ends_are_heard(self):
        covered = bleep.cover([self.wav], bleep.MIDDLE + "fuck", [self.letters])
        samples = samples_of(covered)
        tone = int(bleep.TONE_SECONDS * RATE)
        start = int(0.19 * RATE)
        self.assertAlmostEqual(len(samples) / RATE, 0.4 + bleep.TONE_SECONDS, delta=0.03)
        self.assertGreater(share(samples[start + 1000: start + tone - 1000], bleep.TONE_HZ), 0.95)
        self.assertGreater(share(samples[1000:5000], 6000), 0.95)
        self.assertGreater(share(samples[-5000:-1000], 6000), 0.95)
        self.assertLess(share(samples, 200), 0.02)

    def test_the_take_with_the_clearest_ends_is_used(self):
        faint = wav_of((0.2, 6000, 2000), (0.1, 200, 12000), (0.2, 6000, 20))
        text = bleep.MIDDLE + "fuck"
        alone = bleep.cover([self.wav], text, [self.letters])
        for takes in ([faint, self.wav], [self.wav, faint]):
            self.assertEqual(bleep.cover(takes, text, [self.letters] * 2), alone)

    def test_an_unknown_word_is_covered_from_end_to_end(self):
        covered = bleep.cover([self.wav], bleep.WHOLE + "beep", [self.letters])
        self.assertGreater(share(samples_of(covered)[2000:14000], bleep.TONE_HZ), 0.9)

    def test_words_that_do_not_match_the_sound_are_refused(self):
        with self.assertRaises(ValueError):
            bleep.cover([self.wav], f"what the {bleep.MIDDLE}fuck", [self.letters])


if __name__ == "__main__":
    unittest.main()
