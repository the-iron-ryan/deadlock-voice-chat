"""The voice server while its voices start:  uv run python -m unittest discover tests"""
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from deadlock_voice import addon, server

STEPS = len(server.BOOT_STEPS)
ENGINE_LOG = "\n".join(f"... {says} ..." for says in server.BOOT_STEPS)  # a whole start-up


def share(steps: int) -> int:
    """The percentage shown once the engine is launched and has done `steps` of its own."""
    return 100 * (1 + steps) // (STEPS + 2)


class StepsSaid(unittest.TestCase):
    def test_each_step_is_counted_as_the_engine_says_it(self):
        counts = [server.steps_said(ENGINE_LOG[:end]) for end in range(len(ENGINE_LOG) + 1)]
        self.assertEqual(counts, sorted(counts))
        self.assertEqual(sorted(set(counts)), list(range(STEPS + 1)))

    def test_a_step_the_engine_never_says_does_not_hold_up_the_rest(self):
        self.assertEqual(server.steps_said(ENGINE_LOG.replace(server.BOOT_STEPS[2], "reworded")), STEPS)

    def test_the_width_says_the_level_and_fits_the_chat_panel(self):
        self.assertEqual([server.status_width(level) for level in (-5, 0, 40, 100, 250)], [16, 16, 136, 316, 316])
        self.assertLess(server.status_width(100), 350)


class FakeEngine:
    """Stands in for the engine: a card with room for `room` voices, which parks the others or does not."""

    def __init__(self, room, parks):
        self.held, self.room, self.can_park, self.used = [], room, parks, []

    def takes_another(self):
        return len(self.held) < self.room or self.can_park

    def use(self, hero):
        self.used.append(hero)
        if hero in self.held:
            return False
        self.held = (self.held + [hero])[-self.room:]
        return True


class MadeReady(unittest.TestCase):
    def ready(self, room, parks):
        engine = FakeEngine(room, parks)
        voice = mock.Mock(level_references=[])
        with mock.patch.object(server, "gsv", engine), mock.patch.object(server, "hero_voice", lambda hero: voice):
            server.make_ready(["haze", "viper", "ratking"], lambda: True)
        return engine

    def test_voices_the_card_has_no_room_for_are_left_for_when_they_speak(self):
        self.assertEqual(self.ready(room=2, parks=False).used, ["haze", "viper"])

    def test_where_voices_are_parked_in_memory_every_hero_is_made_ready(self):
        engine = self.ready(room=2, parks=True)
        self.assertEqual((engine.used, engine.held), (["haze", "viper", "ratking"], ["viper", "ratking"]))


class WhileStarting(unittest.TestCase):
    """The server's answers before and after the voices can speak; no engine is started."""

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(addon, "ADDON_DIR", self.folder))
        self.enterContext(mock.patch.object(server, "state", server.State()))
        self.gsv = self.enterContext(mock.patch.object(server, "gsv"))
        self.gsv.process = None
        self.gsv.log_file = self.folder / "gsv_server.log"
        self.gsv.log_file.write_text(ENGINE_LOG, encoding="utf-8")  # the last run's
        self.logged = self.enterContext(mock.patch.object(server, "log"))
        self.token = addon.token()
        self.client = TestClient(server.app)  # not entered: the lifespan, which starts the engine, is not run

    def engine_says(self, text: str) -> None:
        self.gsv.process = mock.Mock()
        self.gsv.log_file.write_text(text, encoding="utf-8")

    def status(self) -> int:
        reply = self.client.get("/game/status.png", params={"t": self.token})
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.headers["cache-control"], "no-store")
        width = struct.unpack(">I", reply.content[16:20])[0]
        return (width - server.STATUS_WIDTH_BASE) // server.STATUS_WIDTH_STEP

    def test_the_game_is_told_the_share_of_the_steps_that_are_done(self):
        self.assertEqual(self.status(), 0)  # not launched
        self.engine_says("")
        self.assertEqual(self.status(), share(0))
        self.engine_says(ENGINE_LOG[:ENGINE_LOG.index(server.BOOT_STEPS[4])])
        self.assertEqual(self.status(), share(4))
        self.engine_says(ENGINE_LOG)
        self.assertEqual(self.status(), share(STEPS))
        self.assertLess(share(STEPS), 100)
        server.state.ready = True
        self.assertEqual(self.status(), 100)

    def test_a_log_that_cannot_be_read_counts_no_steps(self):
        self.engine_says("")
        self.gsv.log_file.unlink()
        self.assertEqual(self.status(), share(0))

    def test_only_the_add_on_is_told(self):
        self.assertEqual(self.client.get("/game/status.png", params={"t": "another"}).status_code, 403)

    def test_chat_typed_before_the_voices_are_up_is_noted_and_not_spoken(self):
        self.engine_says("")
        reply = self.client.get("/game/chat.png", params={
            "t": self.token, "s": "1", "n": 1, "k": "text", "p": "Sam", "h": "HAZE", "c": "All", "m": "hello"})
        self.assertEqual(reply.status_code, 200)
        said = self.logged.call_args.args[0]
        self.assertIn("'hello'", said)
        self.assertIn(f"not spoken, the voices are still starting ({share(0)}%)", said)

    def test_the_roster_is_not_written_about(self):
        self.client.get("/game/chat.png", params={"t": self.token, "s": "1", "n": 1, "k": "roster", "m": "HAZE"})
        self.logged.assert_not_called()

    def test_the_test_page_is_asked_to_wait(self):
        with mock.patch.object(server, "available_heroes", return_value=["haze"]):
            reply = self.client.post("/api/speak", json={"hero": "haze", "text": "hello"})
        self.assertEqual(reply.status_code, 503)
        self.assertIn("still starting", reply.json()["detail"])


class Boot(unittest.TestCase):
    """Starting the voices beside the web server, with a stand-in for the engine."""

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(addon, "ADDON_DIR", self.folder))
        self.enterContext(mock.patch.object(server, "state", server.State()))
        self.gsv = self.enterContext(mock.patch.object(server, "gsv"))
        self.voice = self.enterContext(mock.patch.object(server, "hero_voice"))
        self.enterContext(mock.patch.object(server, "Speaker"))
        self.enterContext(mock.patch.object(server, "GameChat"))
        self.enterContext(mock.patch("builtins.print"))
        server.state.server = mock.Mock(should_exit=False)

    def test_once_the_voices_can_speak_it_is_ready(self):
        server.boot(["haze"])
        self.gsv.start.assert_called_once_with("haze")
        self.voice.return_value.synthesise.assert_called_once_with(server.WARM_UP_TEXT)
        self.assertTrue(server.state.ready)
        self.assertIsNotNone(server.state.game_chat)
        self.assertEqual(server.status_level(), 100)
        self.assertFalse(server.state.server.should_exit)

    def test_an_engine_that_cannot_start_ends_the_server(self):
        for failure in (SystemExit("GPT-SoVITS did not start"), RuntimeError("no card")):
            with self.subTest(failure=failure), mock.patch.object(server.traceback, "print_exc"):
                server.state.failed, server.state.server.should_exit = False, False
                self.gsv.start.side_effect = failure
                server.boot(["haze"])
                self.assertFalse(server.state.ready)
                self.assertTrue(server.state.failed)
                self.assertTrue(server.state.server.should_exit)

    def test_an_engine_stopped_under_it_by_a_closing_server_is_not_a_failure(self):
        server.state.stopping = True
        self.gsv.start.side_effect = RuntimeError("GPT-SoVITS exited on start-up")
        server.boot(["haze"])
        self.assertFalse(server.state.failed)

    def test_a_server_that_is_closing_meanwhile_stops_the_engine_it_just_started(self):
        server.state.stopping = True
        server.boot(["haze"])
        self.gsv.stop.assert_called_once()
        self.voice.assert_not_called()
        self.assertFalse(server.state.ready)


if __name__ == "__main__":
    unittest.main()


class Quality(unittest.TestCase):
    """The quality on the command line, or the card's own, decides the precision the voices are held in."""

    def half_voices(self, *arguments: str, suited: str = "high") -> bool:
        running = mock.Mock(started=True)
        with mock.patch("sys.argv", ["dlv-chat", *arguments]), mock.patch.object(server.uvicorn, "Server", lambda config: running), \
                mock.patch.object(server.gpu, "suited_quality", lambda: suited), \
                mock.patch.object(server.gsv, "half_voices", None), mock.patch.object(server.state, "failed", False):
            server.main()
            return server.gsv.half_voices

    def test_low_is_half_precision_and_high_is_full(self):
        self.assertTrue(self.half_voices("--quality", "low"))
        self.assertFalse(self.half_voices("--quality", "high", suited="low"))

    def test_unsaid_it_follows_the_card_in_use(self):
        self.assertTrue(self.half_voices(suited="low"))
        self.assertFalse(self.half_voices(suited="high"))
        self.assertTrue(self.half_voices("--voices", "1", suited="low"))  # an older start-up entry: the number is ignored
