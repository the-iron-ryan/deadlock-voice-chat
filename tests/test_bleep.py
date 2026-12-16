"""The bleep over words the chat has starred out."""
import io
import math
import unittest
import wave
from array import array

from deadlock_voice import bleep
from deadlock_voice.text import ChatNormalizer, has_words

RATE = 32000


def shown(text: str) -> str:
    return bleep.shown(bleep.mark(text))


def wav_of(*parts: tuple[float, float, float]) -> bytes:
    """(seconds, pitch, loudness) after one another, as a wav."""
    samples = array("h")
    for seconds, pitch, loud in parts:
        samples.extend(int(loud * math.sin(2 * math.pi * pitch * i / RATE)) for i in range(int(seconds * RATE)))
    return bleep._wav(samples, RATE)


def samples_of(wav: bytes) -> array:
    with wave.open(io.BytesIO(wav), "rb") as w:
        return array("h", w.readframes(w.getnframes()))


def share(samples: array, pitch: float) -> float:
    """How much of the sound is this one pitch, 0 to 1."""
    if not any(samples):
        return 0.0
    a = sum(s * math.sin(2 * math.pi * pitch * i / RATE) for i, s in enumerate(samples))
    b = sum(s * math.cos(2 * math.pi * pitch * i / RATE) for i, s in enumerate(samples))
    return 2 * (a * a + b * b) / len(samples) / sum(s * s for s in samples)


class Guessing(unittest.TestCase):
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
        for word, (start, end) in bleep._COVERED.items():
            self.assertTrue(0 <= start < end < len(word), word)

    def test_other_stars_are_left_alone(self):
        for typed in ("*you're", "2*3", "gg", "**********************"):
            self.assertEqual(bleep.mark(typed), typed)
        self.assertEqual(bleep.mark("**help**"), "help")

    def test_swears_the_chat_shows_are_spoken_as_they_are(self):
        self.assertEqual(bleep.mark("fuck this ****"), f"fuck this {bleep.MIDDLE}shit")
        self.assertEqual(bleep.mark("fuck this shit"), "fuck this shit")


class Text(unittest.TestCase):
    def test_the_mark_comes_through_the_chat_rules(self):
        self.assertEqual(ChatNormalizer(set())("wtf **** this :)").text, f"what the hell {bleep.MIDDLE}fuck this")

    def test_a_message_of_stars_has_something_to_say(self):
        self.assertTrue(has_words("****"))
        self.assertFalse(has_words("**"))

    def test_leaving_the_word_out(self):
        self.assertEqual(bleep.without_marked(bleep.mark("what the **** are you doing")), "what the are you doing")
        self.assertEqual(bleep.without_marked(bleep.mark("****!")), "!")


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
