"""What is done with each chat row the game reports:  uv run python -m unittest discover tests"""
import threading
import time
import unittest

from deadlock_voice.game import GameChat, hero_codenames


class Recorder:
    """Stands in for the synthesiser and the loudspeaker."""

    def __init__(self, seconds: float = 0.0):
        self.spoken, self.played, self.seconds = [], [], seconds
        self.done = threading.Event()

    def speak(self, hero: str, text: str) -> bytes:
        time.sleep(self.seconds)
        self.spoken.append((hero, text))
        return f"{hero}:{text}".encode()

    def play(self, wav: bytes) -> None:
        self.played.append(wav)
        self.done.set()


def chat(recorder: Recorder, **options) -> GameChat:
    return GameChat(recorder.speak, lambda: ["viper", "haze", "doorman"], play=recorder.play, **options)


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


if __name__ == "__main__":
    unittest.main()
