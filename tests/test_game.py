"""What is done with each chat row the game reports:  uv run python -m unittest discover tests"""
import io
import json
import struct
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

from deadlock_voice import voice
from deadlock_voice.audio import read_wav, write_wav
from deadlock_voice.game import BETWEEN_MESSAGES_SECONDS, PACKET_BYTES, PLAY_RATE, GameChat, Speaker, hero_codenames
from deadlock_voice.heroes import HEROES


class Recorder:
    """Stands in for the synthesiser and the loudspeaker.

    A message is made in `pieces` pieces of `seconds` each, and each piece
    takes `playing` seconds to hand to the loudspeaker.
    """

    def __init__(self, seconds: float = 0.0, pieces: int = 1, playing: float = 0.0):
        self.spoken, self.played, self.gaps, self.made_at, self.played_at = [], [], [], [], []
        self.seconds, self.pieces, self.playing = seconds, pieces, playing
        self.started = False
        self.done = threading.Event()

    def speak(self, hero: str, text: str):
        self.spoken.append((hero, text))
        for n in range(self.pieces):
            time.sleep(self.seconds)
            self.made_at.append(time.monotonic())
            yield f"{hero}:{text}".encode() + (b" %d" % n if self.pieces > 1 else b"")

    def start(self) -> None:
        self.started = True

    def play(self, wav: bytes, gap: float = 0.0) -> float:
        self.played.append(wav)
        self.gaps.append(gap)
        starts = time.monotonic()
        self.played_at.append(starts)
        time.sleep(self.playing)
        self.done.set()
        return starts


def chat(recorder: Recorder, **options) -> GameChat:
    return GameChat(recorder.speak, lambda: ["viper", "haze", "doorman"], speaker=recorder, **options)


class Decisions(unittest.TestCase):
    def test_a_typed_message_is_spoken_in_the_senders_hero_voice(self):
        r = Recorder()
        game = chat(r)
        self.assertEqual(game.receive("s", 1, "text", "Sam", "HAZE", "push mid"), "queued for Haze")
        self.assertTrue(r.done.wait(2))
        self.assertEqual(r.spoken, [("haze", "push mid")])
        self.assertEqual(r.played, [b"haze:push mid"])

    def test_ping_menu_lines_and_the_games_own_lines_are_never_spoken(self):
        r = Recorder()
        game = chat(r)
        self.assertIn("ping-menu", game.receive("s", 1, "ping", "Sam", "HAZE", "Headed to York"))
        self.assertIn("not a player", game.receive("s", 2, "system", "System", "", "Chat disabled"))
        time.sleep(0.1)
        self.assertEqual(r.spoken, [])

    def test_the_same_row_twice_is_spoken_once(self):
        r = Recorder()
        game = chat(r)
        game.receive("s", 1, "text", "Sam", "HAZE", "hello")
        self.assertIn("twice", game.receive("s", 1, "text", "Sam", "HAZE", "hello"))      # same row again
        self.assertIn("twice", game.receive("other", 1, "text", "Sam", "HAZE", "hello"))  # a second chat panel
        self.assertTrue(r.done.wait(2))
        time.sleep(0.1)
        self.assertEqual(len(r.spoken), 1)

    def test_names_as_the_game_writes_them(self):
        names = hero_codenames()
        for shown, codename in (("VYPER", "viper"), ("Lady Geist", "ghost"), ("THE DOORMAN", "doorman"),
                                ("Doorman", "doorman"), ("MO & KRILL", "krill"), ("Deadman Danny", "deadpack")):
            self.assertEqual(names.get("".join(c for c in shown.lower() if c.isalnum())), codename, shown)

    def test_the_games_own_list_of_names_is_read_as_it_always_was(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch("deadlock_voice.game.DATA_DIR", Path(folder)):
            terms = Path(folder) / "game_terms.json"
            self.assertEqual(hero_codenames()["vyper"], "viper")             # not extracted yet: the hero table alone
            terms.write_text(json.dumps({"heroes": {"newcomer": "The Newcomer"}}), encoding="utf-8")
            self.assertEqual(hero_codenames()["newcomer"], "newcomer")
            terms.write_text('{"heroes": {"newcomer": "The New', encoding="utf-8")
            self.assertRaises(json.JSONDecodeError, hero_codenames)           # a damaged file is not a missing one
            terms.write_text(json.dumps({"items": []}), encoding="utf-8")
            self.assertRaises(KeyError, hero_codenames)

    def test_unknown_hero_is_not_spoken_unless_a_fallback_is_set(self):
        r = Recorder()
        self.assertIn("hero unknown", chat(r).receive("s", 1, "text", "Sam", "", "hi"))
        game = chat(r, fallback_hero="viper")
        self.assertEqual(game.receive("s", 1, "text", "Sam", "", "hi"), "queued for Vyper")
        self.assertTrue(r.done.wait(2))
        self.assertEqual(r.spoken, [("viper", "hi")])

    def test_a_hero_without_a_voice_is_not_spoken(self):
        r = Recorder()
        self.assertIn("no voice", chat(r).receive("s", 1, "text", "Sam", "ABRAMS", "hi"))

    def test_a_pile_up_drops_the_oldest_and_stale_messages_are_not_spoken(self):
        r = Recorder(seconds=0.3)
        game = chat(r, stale_seconds=0.5)
        game.receive("s", 1, "text", "Sam", "HAZE", "line 1")
        time.sleep(0.05)                               # line 1 is now being spoken
        for n in range(2, 10):
            game.receive("s", n, "text", "Sam", "HAZE", f"line {n}")
        time.sleep(2.0)
        said = [text for _, text in r.spoken]
        self.assertEqual(said[0], "line 1")            # already being spoken when the rest arrived
        self.assertNotIn("line 2", said)               # gave way to newer ones
        self.assertLess(len(said), 4)                  # the rest went stale waiting


class Speed(unittest.TestCase):
    def test_a_message_is_played_piece_by_piece_as_each_is_made(self):
        r = Recorder(seconds=0.1, pieces=3)
        game = chat(r, pause=lambda hero: 0.11)
        game.receive("s", 1, "text", "Sam", "HAZE", "one. two. three.")
        time.sleep(0.6)
        self.assertEqual(r.played, [b"haze:one. two. three. 0", b"haze:one. two. three. 1", b"haze:one. two. three. 2"])
        self.assertLess(r.played_at[0], r.made_at[1])   # the first was playing before the second was made
        self.assertEqual(r.gaps, [BETWEEN_MESSAGES_SECONDS, 0.11, 0.11])   # the hero's own pause between sentences
        self.assertTrue(r.started)                      # the player was started when the game first spoke up

    def test_the_next_message_is_made_while_this_one_plays_and_no_further_ahead(self):
        r = Recorder(playing=0.3)
        game = chat(r)
        for n, text in enumerate(("first", "second", "third"), 1):
            game.receive("s", n, "text", "Sam", "HAZE", text)
        time.sleep(0.15)
        self.assertEqual([text for _, text in r.spoken], ["first", "second"])
        time.sleep(0.9)
        self.assertEqual(r.played, [b"haze:first", b"haze:second", b"haze:third"])

    def test_the_same_roster_reported_again_does_not_stop_the_voices_being_made_ready(self):
        wanted = []

        def prepare(heroes, still_wanted):
            time.sleep(0.2)  # as long as loading a voice takes
            wanted.append(still_wanted())

        game = chat(Recorder(), prepare=prepare)
        game.receive("s", 1, "roster", "", "", "HAZE|VYPER")
        time.sleep(0.05)
        game.receive("t", 1, "roster", "", "", "HAZE|VYPER")  # the chat panel's second copy
        time.sleep(0.4)
        self.assertEqual(wanted, [True])

    def test_a_roster_that_changes_and_changes_back_is_still_made_ready(self):
        calls = []

        def prepare(heroes, still_wanted):
            time.sleep(0.2)  # as long as loading a voice takes
            calls.append((list(heroes), still_wanted()))

        game = chat(Recorder(), prepare=prepare)
        game.receive("s", 1, "roster", "", "", "HAZE|VYPER")
        time.sleep(0.05)
        game.receive("s", 2, "roster", "", "", "HAZE")        # part of the top bar for a moment
        game.receive("s", 3, "roster", "", "", "HAZE|VYPER")  # and the whole of it again
        time.sleep(0.6)
        self.assertEqual(calls, [(["haze", "viper"], False), (["haze", "viper"], True)])

    def test_the_voices_of_the_heroes_in_the_match_are_made_ready_once(self):
        r, asked = Recorder(), []
        game = chat(r, prepare=lambda heroes, still_wanted: asked.append((heroes, still_wanted())))
        self.assertEqual(game.receive("s", 1, "roster", "", "", "HAZE|VYPER|ABRAMS"),
                         "in the match: Haze, Vyper (and 1 without a voice)")
        time.sleep(0.1)
        game.receive("s", 2, "roster", "", "", "HAZE|VYPER|ABRAMS")
        time.sleep(0.1)
        self.assertEqual(asked, [(["haze", "viper"], True)])
        game.receive("s", 3, "roster", "", "", "THE DOORMAN|VYPER")
        time.sleep(0.1)
        self.assertEqual(asked[1:], [(["doorman", "viper"], True)])
        self.assertEqual(r.spoken, [])                  # it is not chat


class TwoSpeakers(unittest.TestCase):
    """A hero who is two people (Sinclair): each message whole, in one of the two voices."""

    def setUp(self):
        patch = mock.patch.dict(HEROES, {
            "duo": {"name": "Duo (Hal)", "game_name": "Duo", "other_speakers": ["duo_sal"]},
            "duo_sal": {"name": "Duo (Sal)"},
        })
        patch.start()
        self.addCleanup(patch.stop)

    def chat(self, recorder: Recorder, voiced=("haze", "duo", "duo_sal"), **options) -> GameChat:
        return GameChat(recorder.speak, lambda: list(voiced), speaker=recorder, **options)

    def test_the_game_knows_the_hero_by_one_name(self):
        names = hero_codenames()
        self.assertEqual(names["duo"], "duo")
        self.assertEqual(names["duosal"], "duo_sal")       # its own codename still finds the second voice

    def test_each_message_is_spoken_whole_by_the_voice_that_was_picked(self):
        r, turns = Recorder(pieces=2), iter([0, 1, 1])
        game = self.chat(r, choose=lambda voices: voices[next(turns)])
        said = [game.receive("s", n, "text", "Sam", "DUO", text)
                for n, text in enumerate(("one. two.", "three. four.", "five. six."))]
        self.assertEqual(said, ["queued for Duo (Hal)", "queued for Duo (Sal)", "queued for Duo (Sal)"])
        deadline = time.monotonic() + 3
        while len(r.played) < 6 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(r.spoken, [("duo", "one. two."), ("duo_sal", "three. four."), ("duo_sal", "five. six.")])
        self.assertEqual(r.played, [b"duo:one. two. 0", b"duo:one. two. 1",
                                    b"duo_sal:three. four. 0", b"duo_sal:three. four. 1",
                                    b"duo_sal:five. six. 0", b"duo_sal:five. six. 1"])

    def test_left_to_chance_both_voices_come_up(self):
        game = self.chat(Recorder())
        said = {game.receive("s", n, "text", "Sam", "DUO", f"line {n}") for n in range(100)}
        self.assertEqual({d.split(" (an older")[0] for d in said}, {"queued for Duo (Hal)", "queued for Duo (Sal)"})

    def test_with_one_voice_trained_that_one_speaks_and_with_none_nobody(self):
        only_second = self.chat(Recorder(), voiced=("haze", "duo_sal"), choose=lambda voices: self.fail("no choice"))
        self.assertEqual(only_second.receive("s", 1, "text", "Sam", "DUO", "hi"), "queued for Duo (Sal)")
        self.assertIn("no voice", self.chat(Recorder(), voiced=("haze",)).receive("s", 1, "text", "Sam", "DUO", "hi"))

    def test_both_voices_are_made_ready_for_the_match(self):
        asked = []
        game = self.chat(Recorder(), prepare=lambda heroes, still_wanted: asked.append(heroes))
        self.assertEqual(game.receive("s", 1, "roster", "", "", "HAZE|DUO|ABRAMS"),
                         "in the match: Haze, Duo (Hal), Duo (Sal) (and 1 without a voice)")
        time.sleep(0.1)
        self.assertEqual(asked, [["haze", "duo", "duo_sal"]])


def wav_of(seconds: float, rate: int = PLAY_RATE, sample: int = 1) -> bytes:
    return write_wav(struct.pack("<h", sample) * int(seconds * rate), rate)


class Written(Speaker):
    """A Speaker that keeps what it would have handed to the player."""

    def __init__(self):
        super().__init__()
        self.written = []

    def start(self) -> None:
        pass

    def write(self, sound: bytes) -> None:
        self.written.append(sound)


class Loudspeaker(unittest.TestCase):
    def test_sound_goes_out_in_whole_packets_with_the_asked_gap_before_it(self):
        speaker = Written()
        began = time.monotonic()
        self.assertAlmostEqual(speaker.play(wav_of(0.5), gap=0.25) - began, 0.0, places=2)   # nothing playing: at once
        first = speaker.written[0]
        self.assertEqual(first[:4], b"\x01\x00\x01\x00")                              # no silence in front
        self.assertEqual(len(first) % PACKET_BYTES, 0)
        starts = speaker.play(wav_of(0.2), gap=0.3)
        self.assertAlmostEqual(starts - began, 0.5 + 0.3, places=2)                  # after the first, and the gap
        second = speaker.written[1]
        self.assertEqual(len(second) % PACKET_BYTES, 0)
        silence = (len(first) - int(0.5 * PLAY_RATE) * 2 + second.index(b"\x01")) / 2 / PLAY_RATE
        self.assertAlmostEqual(silence, 0.3, places=3)                               # padding counted in

    def test_a_gap_that_has_already_passed_is_not_added_again(self):
        speaker = Written()
        speaker.play(wav_of(0.05))
        time.sleep(0.4)                                   # the sentence after was slow to make
        speaker.play(wav_of(0.2), gap=0.3)
        self.assertEqual(speaker.written[1][:2], b"\x01\x00")

    def test_the_loudness_can_be_changed_between_one_sound_and_the_next(self):
        speaker = Written()
        heard = []
        for volume in (100, 50, 0):
            speaker.volume = volume
            speaker.play(wav_of(0.1, sample=-1000))
            heard.append(struct.unpack("<h", speaker.written[-1][:2])[0])
        self.assertEqual(heard, [-1000, -500, 0])
        self.assertEqual(len(speaker.written[1]), len(speaker.written[0]))   # quieter, not shorter

    def test_a_recording_at_another_rate_is_converted(self):
        speaker = Written()
        speaker.play(wav_of(0.5, rate=44100))
        self.assertAlmostEqual(len(speaker.written[0].rstrip(b"\x00")) / 2 / PLAY_RATE, 0.5, places=2)


def wav_as(width: int, channels: int, rate: int, frames: bytes) -> bytes:
    """A wav of any sample width, written with the wave module alone."""
    out = io.BytesIO()
    with wave.open(out, "wb") as opened:
        opened.setnchannels(channels)
        opened.setsampwidth(width)
        opened.setframerate(rate)
        opened.writeframes(frames)
    return out.getvalue()


class Sound(unittest.TestCase):
    """The wav helpers the voice is put together with (audio.py and voice.py)."""

    def test_a_wav_is_as_long_as_its_header_says_whatever_its_format(self):
        for width, channels in ((1, 1), (2, 1), (2, 2), (3, 2)):
            sound = read_wav(wav_as(width, channels, 8000, bytes(4000 * width * channels)))
            self.assertEqual((sound.rate, sound.channels, sound.width, sound.seconds), (8000, channels, width, 0.5))
        cut_short = wav_as(1, 1, 8000, bytes(4000))[:-1000]
        self.assertEqual(read_wav(cut_short).seconds, 0.5)   # the header's length, as before

    def test_a_wav_is_written_at_the_width_asked_for(self):
        for width in (1, 2, 3):
            frames = bytes(range(1, 7)) * 10
            self.assertEqual(write_wav(frames, 22050, 2, width), wav_as(width, 2, 22050, frames))
        self.assertEqual(write_wav(b"\x01\x02" * 5, 8000), wav_as(2, 1, 8000, b"\x01\x02" * 5))

    def test_wavs_that_are_not_16_bit_are_joined_end_to_end_in_their_own_format(self):
        first, second = b"\x90" * 6 * 100, b"\x70" * 6 * 50      # 24-bit stereo
        joined = voice.join_wavs([wav_as(3, 2, 1000, first), wav_as(3, 2, 1000, second)], 0.25)
        self.assertEqual(joined, wav_as(3, 2, 1000, first + bytes(250 * 6) + second))

    def test_16_bit_wavs_are_joined_with_the_pause_between_them(self):
        joined = voice.join_wavs([wav_of(0.1, 8000, 5), wav_of(0.2, 8000, -7)], 0.5)
        samples = read_wav(joined).samples
        self.assertEqual(samples.tolist(), [5] * 800 + [0] * 4000 + [-7] * 1600)


class References(unittest.TestCase):
    """A hero's references.json, written by `dlv-eval --audition --apply`."""

    def build(self, folder: str) -> None:
        with mock.patch("deadlock_voice.voice.dataset_dir", lambda hero: Path(folder)), \
             mock.patch("deadlock_voice.voice.load_manifest", side_effect=LookupError("read past the references")):
            voice.HeroVoice("haze", lambda *asked: [])

    def test_a_missing_file_is_no_references_and_a_damaged_one_is_an_error(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertRaises(LookupError, self.build, folder)             # none: on to the hero's clips
            (Path(folder) / "references.json").write_text('{"default_reference": "ha', encoding="utf-8")
            self.assertRaises(json.JSONDecodeError, self.build, folder)


if __name__ == "__main__":
    unittest.main()
