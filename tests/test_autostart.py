"""When the voices are started and stopped with the game:  uv run python -m unittest discover tests"""
import json
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest import mock

from deadlock_voice import autostart
from deadlock_voice.autostart import GRACE, RETRY, decide, server_command, unit_text

NEVER = float("inf")


class Decide(unittest.TestCase):
    def test_started_when_the_game_appears(self):
        self.assertEqual(decide(playing=True, serving=False, training=False, gone_for=0, since_failure=NEVER), "start")

    def test_left_running_while_the_game_runs(self):
        self.assertEqual(decide(playing=True, serving=True, training=False, gone_for=0, since_failure=NEVER), "wait")

    def test_not_started_while_a_voice_is_being_trained(self):
        self.assertEqual(decide(playing=True, serving=False, training=True, gone_for=0, since_failure=NEVER), "wait")

    def test_not_started_again_straight_after_it_failed(self):
        self.assertEqual(decide(playing=True, serving=False, training=False, gone_for=0, since_failure=RETRY - 1), "wait")
        self.assertEqual(decide(playing=True, serving=False, training=False, gone_for=0, since_failure=RETRY), "start")

    def test_stopped_only_once_the_game_has_been_gone_a_while(self):
        # Not at the first poll that misses the game: its process is replaced while it starts.
        self.assertEqual(decide(playing=False, serving=True, training=False, gone_for=GRACE - 1, since_failure=NEVER), "wait")
        self.assertEqual(decide(playing=False, serving=True, training=False, gone_for=GRACE, since_failure=NEVER), "stop")

    def test_nothing_to_do_without_the_game(self):
        self.assertEqual(decide(playing=False, serving=False, training=False, gone_for=NEVER, since_failure=NEVER), "wait")


class Service(unittest.TestCase):
    def test_options_reach_the_server_and_the_service(self):
        options = {"game_hero": "viper", "voices": 6}
        self.assertEqual(server_command(options)[3:], ["--game-hero", "viper", "--voices", "6"])
        unit = unit_text(options)
        self.assertIn("-m deadlock_voice.autostart run --game-hero viper --voices 6\n", unit)
        self.assertIn("WantedBy=default.target", unit)

    def test_loudness_is_not_the_services_to_pass_on(self):
        # It is changed from inside the game too, so it lives in one place (addon.volume).
        self.assertEqual(server_command({"volume": 80})[3:], [])

    def test_no_options_is_a_plain_watcher(self):
        self.assertEqual(server_command({})[3:], [])
        self.assertIn("-m deadlock_voice.autostart run\n", unit_text({}))

    def test_a_folder_with_a_space_in_its_name_is_one_program_to_systemd(self):
        with mock.patch.object(autostart.sys, "executable", "/home/me/Deadlock Mods/100%/.venv/bin/python"):
            unit = unit_text({})
        self.assertIn("ExecStart='/home/me/Deadlock Mods/100%%/.venv/bin/python' -m deadlock_voice.autostart run\n", unit)

    def test_a_dollar_in_the_programs_path_is_left_as_written(self):
        # systemd reads $ in the program's path as it stands, and only in the arguments as a variable.
        with mock.patch.object(autostart.sys, "executable", "/home/me/dol$lar/a b/100%/.venv/bin/python"):
            unit = unit_text({})
        self.assertIn("ExecStart='/home/me/dol$lar/a b/100%%/.venv/bin/python' -m deadlock_voice.autostart run\n", unit)

    def test_the_link_to_the_docs_survives_a_space_a_percent_and_a_dollar(self):
        # The link writes them as %20, %25 and %24, and systemd reads a single % as the start of a specifier.
        # A Linux path whatever system the test runs on: the unit is only ever written on Linux.
        with mock.patch.object(autostart, "PROJECT_ROOT", PurePosixPath("/home/me/a b/100%/dol$lar")):
            unit = unit_text({})
        self.assertIn("Documentation=file:///home/me/a%%20b/100%%25/dol%%24lar/docs/in-game.md\n", unit)
        self.assertIn("WorkingDirectory=/home/me/a b/100%%/dol$lar\n", unit)


class SavedOptions(unittest.TestCase):
    def saved(self, text: str | None) -> dict:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "autostart.json"
            if text is not None:
                file.write_text(text, encoding="utf-8")
            with mock.patch.object(autostart, "OPTIONS_FILE", file):
                return autostart.saved_options()

    def test_what_was_chosen_is_read_back(self):
        self.assertEqual(self.saved('{"game_hero": "viper", "voices": 6}'), {"game_hero": "viper", "voices": 6})

    def test_nothing_was_chosen_before_the_first_install(self):
        self.assertEqual(self.saved(None), {})

    def test_a_damaged_file_is_an_error_and_not_a_fresh_start(self):
        # Taking it for empty would drop the chosen hero at the next install without a word.
        with self.assertRaises(json.JSONDecodeError):
            self.saved('{"game_hero": "vi')


if __name__ == "__main__":
    unittest.main()
