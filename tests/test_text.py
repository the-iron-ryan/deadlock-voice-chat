"""Chat as typed -> the words to say:  uv run python -m unittest discover tests

The lines are of the kind typed in real matches: short, unpunctuated, full of
shorthand, slang, numbers and names.
"""
import unittest

from deadlock_voice import text
from deadlock_voice.text import ChatNormalizer, add_commas, has_words, number_words, ordinal_words, spell_numbers

GAME_WORDS = {"ult", "vindicta", "holliday", "parry", "haha", "ok", "lash", "haze", "shiv", "urn", "rejuv"}
NAMES = frozenset({"lash", "haze", "shiv"})


def spoken(text: str) -> str:
    return ChatNormalizer(GAME_WORDS)(text).text


class Numbers(unittest.TestCase):
    def test_numbers_are_said_as_a_player_would_say_them(self):
        for n, words in ((0, "zero"), (4, "four"), (13, "thirteen"), (40, "forty"), (79, "seventy nine"),
                         (100, "one hundred"), (679, "six hundred seventy nine"), (1000, "one thousand"),
                         (1500, "fifteen hundred"), (1250, "one thousand two hundred fifty"),
                         (6400, "sixty four hundred"), (20000, "twenty thousand"),
                         (100000, "one hundred thousand"), (2500000, "two million five hundred thousand")):
            self.assertEqual(number_words(n), words, n)
        for n, words in ((1, "first"), (2, "second"), (3, "third"), (4, "fourth"), (12, "twelfth"),
                         (20, "twentieth"), (21, "twenty first"), (100, "one hundredth")):
            self.assertEqual(ordinal_words(n), words, n)

    def test_digits_in_a_message_become_words(self):
        for typed, said in (
            ("4 mid", "four mid"),
            ("3 green", "three green"),
            ("679", "six hundred seventy nine"),
            ("why are we ulting me 5 times", "why are we ulting me five times"),
            ("1, 2, 3", "one, two, three"),
            ("1,2,3", "one, two, three"),          # a list, not one hundred twenty three
            ("1 2 3", "one, two, three"),          # a count, with a beat between
            ("on 3 2 1 go", "on three, two, one go"),
            ("2 1", "two one"),                    # two numbers are not a count
            ("0/7/2", "zero seven two"),           # a score is said straight through
            ("12,500 souls", "twelve thousand five hundred souls"),
            ("2nd walker", "second walker"),
            ("50%", "fifty percent"),
            ("5:30", "five thirty"),
            ("0/7/2", "zero seven two"),
            ("3.5k", "three point five k"),
            ("#1", "number one"),
            ("+1", "plus one"),
            ("007", "zero zero seven"),
        ):
            self.assertEqual(spell_numbers(typed), said, typed)

    def test_letters_written_onto_a_number_are_said_as_letters(self):
        self.assertEqual(spoken("up 20k"), "up twenty k")          # not "20okay"
        self.assertEqual(spoken("1v3"), "one v three")
        self.assertEqual(spoken("x2 dmg"), "x two damage")
        self.assertEqual(spoken("lvl20"), "level twenty")
        self.assertEqual(spoken("10s"), "ten seconds")

    def test_a_key_held_down_is_not_read_out_in_full(self):
        self.assertLess(len(spell_numbers("677777777777777777777").split()), 10)

    def test_a_long_ordinal_is_said_whole_or_loses_its_ending(self):
        self.assertEqual(spell_numbers("1000000000th"), "one billionth")
        self.assertEqual(spell_numbers("1234567890th"), "one billion two hundred thirty four million "
                         "five hundred sixty seven thousand eight hundred ninetieth")
        # Past what the number words reach, the number is said as a held key is and the ending goes.
        for typed in ("10000000000000th", "7777777777777st", "1" + "0" * 30 + "th"):
            said = spell_numbers(typed + " place")
            self.assertTrue(said.endswith(" place"), typed)
            self.assertLessEqual(set(said.split()[:-1]), text.NUMBER_WORDS, typed)

    def test_the_changes_are_reported(self):
        changes = ChatNormalizer(GAME_WORDS)("4 mid").changes
        self.assertEqual(changes, [("4", "four")])


class Words(unittest.TestCase):
    def test_shorthand_is_said_in_full(self):
        for typed, said in (("gg", "good game"), ("nw", "no worries"), ("mb", "my bad"), ("OK", "okay"),
                            ("did he dc or rage quit", "did he disconnect or rage quit"),
                            ("m8 that was gr8", "mate that was great")):
            self.assertEqual(spoken(typed), said, typed)

    def test_contractions_typed_without_the_apostrophe(self):
        for typed, said in (("theres no vindicta on the right", "there's no vindicta on the right"),
                            ("hes upset", "he's upset"), ("yall making calls", "y'all making calls"),
                            ("ill go mid", "I'll go mid")):
            self.assertEqual(spoken(typed), said, typed)

    def test_slang_and_names_are_left_as_typed(self):
        # Each of these used to come out as a different word: sums, chad, sage, brew, fatty, did.
        for typed in ("sus region", "fat chud", "sadge", "breh", "fetty", "didy region", "poggers",
                      "its me chumba wumba"):
            self.assertEqual(spoken(typed), typed)

    def test_game_words_keep_endings_the_game_never_says_them_with(self):
        for typed in ("ulting", "ulted", "ults", "parrying", "hollidays"):
            self.assertEqual(spoken(typed), typed)                 # not "quilting"

    def test_typos_in_long_words_and_swapped_letters_in_common_ones_are_fixed(self):
        for typed, said in (("skelletons", "skeletons"), ("chrimas", "christmas"), ("teh ult", "the ult"),
                            ("yuo", "you"), ("cookin", "cooking")):
            self.assertEqual(spoken(typed), said, typed)

    def test_clutter_is_not_spoken(self):
        self.assertEqual(spoken("finally got me :)"), "finally got me")
        self.assertEqual(spoken("he is ** bad"), "he is bad")
        self.assertEqual(spoken("ooF"), "oof")                    # a slip of the shift key
        for nothing in ("?", ":)", "<3", "..."):
            self.assertFalse(has_words(nothing), nothing)
        self.assertTrue(has_words("4 mid"))


class Commas(unittest.TestCase):
    def test_a_comma_goes_where_a_speaker_would_pause(self):
        for typed, said in (
            ("hello its me", "hello, its me"),
            ("oh no he's back", "oh no, he's back"),
            ("hi guys what's up", "hi guys, what's up"),
            ("good game well played", "good game, well played"),
            ("yea what the hell", "yea, what the hell"),
            ("what the hell lash", "what the hell, lash"),
            ("nice try shiv", "nice try, shiv"),
            ("my bad i missed", "my bad, i missed"),
            ("you're not carrying anything man", "you're not carrying anything, man"),
            ("you can't do that lash", "you can't do that, lash"),
            ("lash stop feeding", "lash, stop feeding"),
            ("we lost but it was close", "we lost, but it was close"),
            ("you're not dead because your skeletons play for you",
             "you're not dead, because your skeletons play for you"),
            ("he saw you and just did nothing", "he saw you, and just did nothing"),
            ("push mid then take urn", "push mid, then take urn"),
            ("two top one mid", "two top, one mid"),
            ("three on green one on blue", "three on green, one on blue"),
        ):
            self.assertEqual(add_commas(typed, NAMES), said, typed)

    def test_no_comma_in_the_middle_of_a_phrase(self):
        for typed in (
            "its me the big rat man",          # "rat man", not "rat, man"
            "bro is cooked",                   # the subject, not a greeting
            "oh yeah",
            "nice one",
            "thanks for the heal",
            "good job on urn",
            "that was a good game",
            "i'm sorry",
            "what the hell is he doing",
            "kill haze",                       # spoken of, not spoken to
            "no vindicta on the right",
            "merry christmas and happy holidays",
            "and then we lost",
            "one two three",
            "why are we ulting me five times",
        ):
            self.assertEqual(add_commas(typed, NAMES), typed)

    def test_punctuation_that_is_there_is_kept(self):
        self.assertEqual(add_commas("shiv, nice try", NAMES), "shiv, nice try")
        self.assertEqual(add_commas("hello. its me", NAMES), "hello. its me")
        self.assertEqual(add_commas("gg! well played man", NAMES), "gg! well played, man")

    def test_the_whole_way_from_what_was_typed(self):
        for typed, said in (
            ("gg wp", "good game, well played"),
            ("ggs ez", "good games, easy"),
            ("yea wtf", "yea, what the hell"),
            ("4 mid 2 top", "four mid, two top"),
            ("sadge lol i wasnt ready for your ult", "sadge, ha ha ha, i wasn't ready for your ult"),
            ("ur not carrying anything man", "your not carrying anything, man"),
            # Not faces: a number, and words that begin with x.
            ("im at 83 hp", "I'm at eighty three hp"),
            ("need xp", "need xp"),
            ("nice xD", "nice, ha ha ha"),
            ("got me x)", "got me"),
            ("8/3 on urn", "eight three on urn"),
            ("XP lead", "XP lead"),
            ("lmao XD", "ha ha ha, ha ha ha"),
        ):
            self.assertEqual(spoken(typed), said, typed)

    def test_faces_with_a_nose_or_a_letter_mouth_are_still_dropped(self):
        for face in ("x-D", "X-P", "8-D", "8D", "xP", "x3", "8)", "x-p", "XD)", ":D", "=P"):
            self.assertFalse(has_words(face), face)
            self.assertEqual(spoken(f"nice {face} shot"), "nice shot", face)
        for words in ("83", "8/3", "xp", "xo", "XP", "xD", "XD"):
            self.assertTrue(has_words(words), words)

    def test_the_word_lists_are_read_as_words(self):
        # A bare no, yes or on in a YAML file is read as a boolean; these must stay words.
        self.assertLessEqual({"no", "yes"}, text.SECOND_OPENER)
        self.assertIn("on", text.CARRIES_ON)
        self.assertEqual(text.SHORTHAND["no1"], "no one")
        for name in ("SLANG", "ALWAYS_SHORTHAND", "CARRIES_ON", "NOT_BEFORE_PHRASE", "OPENERS", "SECOND_OPENER",
                     "ADDRESSED", "SUBJECT_NEXT", "TAGS", "NOUN_PHRASE", "CLAUSE_STARTS", "NOT_BEFORE_THEN",
                     "PLACES", "AFTER_NAME", "BEFORE_NAME"):
            self.assertTrue(all(isinstance(word, str) for word in getattr(text, name)), name)
        for table in (text.SHORTHAND, text.GLUED_UNITS):
            self.assertTrue(all(isinstance(k, str) and isinstance(v, str) for k, v in table.items()))
        # Every phrase the rules pause in front of is one they know as a phrase.
        self.assertLessEqual(text.SET_OFF_PHRASES, {*text.CLOSED_PHRASES, text.WHAT_THE_HELL})
        self.assertIn(tuple(text.SPOKEN_LAUGH.split()), text.CLOSED_PHRASES)

    def test_a_number_held_down_is_still_spoken(self):
        self.assertIn("place", spoken("10000000000000th place"))
        self.assertTrue(has_words("83"))
        self.assertFalse(has_words(":P"))


if __name__ == "__main__":
    unittest.main()
