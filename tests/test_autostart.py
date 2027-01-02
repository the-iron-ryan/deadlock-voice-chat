"""When the voices are started and stopped with the game:  uv run python -m unittest discover tests"""
import json
import sys
import tempfile
import unittest
import uuid
from pathlib import Path, PurePosixPath
from unittest import mock

from deadlock_voice import autostart
from deadlock_voice.autostart import GRACE, RETRY, decide, keep_end, server_command, server_state, unit_text
from deadlock_voice.system import WINDOWS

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
        options = {"game_hero": "viper", "quality": "low"}
        self.assertEqual(server_command(options)[3:], ["--game-hero", "viper", "--quality", "low"])
        # "auto", and the number of voices an older install saved, are left to the server.
        self.assertEqual(server_command({"quality": "auto", "voices": 6})[3:], [])
        unit = unit_text(options)
        with mock.patch.object(sys, "argv", ["dlv-autostart", "status", "--voices", "0"]), \
                mock.patch.object(autostart, "status") as asked:  # an older install's start-up entry still runs
            autostart.main()
        asked.assert_called_once()
        self.assertIn("-m deadlock_voice.autostart run --game-hero viper --quality low\n", unit)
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

    def test_installing_again_replaces_the_voice_number_of_an_older_install(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "autostart.json"
            file.write_text('{"game_hero": "viper", "voices": 1}', encoding="utf-8")
            with mock.patch.object(autostart, "OPTIONS_FILE", file), mock.patch.object(autostart, "WINDOWS", False), \
                    mock.patch.object(autostart, "has_systemd", lambda: True), \
                    mock.patch.object(autostart, "volume_file", lambda: file), \
                    mock.patch.object(autostart, "install_linux", lambda chosen: "the unit") as _, \
                    mock.patch("builtins.print"):
                autostart.install({"game_hero": None, "quality": "low"})
                kept = autostart.saved_options()
        self.assertEqual(kept, {"game_hero": "viper", "quality": "low"})
        self.assertEqual(server_command(kept)[3:], ["--game-hero", "viper", "--quality", "low"])

    def test_what_was_chosen_is_read_back(self):
        self.assertEqual(self.saved('{"game_hero": "viper", "quality": "low"}'), {"game_hero": "viper", "quality": "low"})

    def test_nothing_was_chosen_before_the_first_install(self):
        self.assertEqual(self.saved(None), {})

    def test_a_damaged_file_is_an_error_and_not_a_fresh_start(self):
        # Taking it for empty would drop the chosen hero at the next install without a word.
        with self.assertRaises(json.JSONDecodeError):
            self.saved('{"game_hero": "vi')


if __name__ == "__main__":
    unittest.main()


class ServerState(unittest.TestCase):
    def test_a_server_that_answers_is_said_to(self):
        self.assertIn(str(autostart.PORT), server_state(serving=True, playing=True, watching=True))

    def test_no_server_while_the_game_is_closed_is_as_it_should_be(self):
        said = server_state(serving=False, playing=False, watching=True)
        self.assertIn("as Deadlock is not", said)
        self.assertIn("starts when Deadlock does", said)

    def test_no_server_yet_with_the_game_open_points_at_the_log(self):
        said = server_state(serving=False, playing=True, watching=True)
        self.assertIn("not answering yet", said)
        self.assertIn(str(autostart.LOG), said)

    def test_without_a_watcher_nothing_is_promised(self):
        for playing in (True, False):
            self.assertEqual(server_state(serving=False, playing=playing, watching=False), "not running")


class WatcherLog(unittest.TestCase):
    def test_a_short_log_is_left_as_it_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "watcher.log"
            log.write_bytes(b"one\ntwo\n")
            keep_end(log, kept=100)
            self.assertEqual(log.read_bytes(), b"one\ntwo\n")

    def test_a_long_log_keeps_its_last_whole_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "watcher.log"
            log.write_bytes(b"".join(b"line %03d\n" % n for n in range(100)))
            keep_end(log, kept=25)  # two lines and a half
            self.assertEqual(log.read_bytes(), b"line 098\nline 099\n")

    def test_no_log_yet_is_no_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            keep_end(Path(tmp) / "watcher.log")

    def test_the_watcher_adds_to_its_log_and_dates_each_line(self):
        # It is run as Windows runs it, without a window, as far as its first look for the game.
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "logs" / "watcher.log"
            log.parent.mkdir()
            log.write_text("2026-01-01 10:00:00 Deadlock has closed: stopping the voices.\n", encoding="utf-8")
            keep = (autostart.sys.stdout, autostart.sys.stderr)
            try:
                with mock.patch.object(autostart, "WATCHER_LOG", log), \
                        mock.patch.object(autostart, "is_windowless", return_value=True), \
                        mock.patch.object(autostart.signal, "signal"), \
                        mock.patch.object(autostart, "game_is_running", side_effect=KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        autostart.run({})
                    autostart.sys.stdout.close()
            finally:
                autostart.sys.stdout, autostart.sys.stderr = keep
            lines = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "2026-01-01 10:00:00 Deadlock has closed: stopping the voices.")
        self.assertRegex(lines[1], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d Watching for Deadlock\.$")


@unittest.skipUnless(WINDOWS, "the registry is Windows'")
class WindowsStartUp(unittest.TestCase):
    """Against the real registry, in a key of this test's own that is removed again."""

    def setUp(self):
        import winreg

        self.winreg = winreg
        self.root = rf"Software\DeadlockVoiceChatTest-{uuid.uuid4().hex}"
        self.run_key = self.root + r"\Run"
        patches = [mock.patch.object(autostart, "RUN_KEY", self.run_key),
                   mock.patch.object(autostart, "stop_watchers"),
                   mock.patch.object(autostart.subprocess, "Popen")]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.started = autostart.subprocess.Popen
        self.addCleanup(self.remove_keys)

    def remove_keys(self):
        for key in (self.run_key, self.root):
            try:
                self.winreg.DeleteKey(self.winreg.HKEY_CURRENT_USER, key)
            except OSError:
                pass

    def test_installing_enters_the_watcher_and_starts_it(self):
        self.assertFalse(autostart.is_set_up())
        autostart.install_windows()
        self.assertTrue(autostart.is_set_up())
        with self.winreg.OpenKey(self.winreg.HKEY_CURRENT_USER, self.run_key) as key:
            entered = self.winreg.QueryValueEx(key, autostart.RUN_NAME)[0]
        self.assertTrue(entered.endswith("pythonw.exe -m deadlock_voice.autostart run"), entered)
        self.assertLessEqual(len(entered), 260)  # Windows takes no more
        self.assertEqual(self.started.call_args.args[0], autostart.login_command())
        autostart.stop_watchers.assert_called_once()

    def test_removing_takes_the_entry_out(self):
        autostart.install_windows()
        with mock.patch("builtins.print"):
            autostart.remove()
        self.assertFalse(autostart.is_set_up())
