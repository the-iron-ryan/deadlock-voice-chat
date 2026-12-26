"""When the voices are started and stopped with the game:  uv run python -m unittest discover tests"""
import unittest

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


if __name__ == "__main__":
    unittest.main()
