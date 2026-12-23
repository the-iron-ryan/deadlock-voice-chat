"""What the installer decides before it installs:  uv run python -m unittest discover -s tests"""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from deadlock_voice import install
from deadlock_voice.heroes import HEROES

MIB = 2**20


class Voices(unittest.TestCase):
    def test_voices_kept_loaded_go_by_the_cards_memory(self):
        # Cards as they report themselves: a little under the size on the box.
        for mib, voices in ((4096, 1), (6144, 1), (8176, 1), (8192, 1), (10240, 1), (11264, 1), (12282, 6),
                            (16376, 6), (20464, 12), (24560, 12), (32768, 12)):
            self.assertEqual(install.recommended_voices(mib * MIB), voices, f"{mib} MiB")

    def test_there_are_three_choices(self):
        self.assertEqual([voices for _, voices in install.VOICE_TIERS], [1, 6, 12])

    def test_memory_the_voices_take(self):
        self.assertAlmostEqual(install.voices_memory(1) / 2**30, 2.3, places=2)
        self.assertAlmostEqual(install.voices_memory(6) / 2**30, 6.3, places=2)
        self.assertAlmostEqual(install.voices_memory(12) / 2**30, 11.1, places=2)

    def test_only_chosen_heroes_are_fetched_and_nothing_else_is_touched(self):
        self.assertEqual(install.wanted_voices(["haze", "atlas"], voiced=["haze", "bebop"], behind=["bebop", "haze"]),
                         ["atlas", "haze"])  # Atlas is missing, Haze is from an older release, Bebop was not chosen
        self.assertEqual(install.wanted_voices(None, voiced=list(HEROES), behind=[]), [])
        self.assertEqual(install.wanted_voices(None, voiced=[], behind=[]), list(HEROES))

    def test_heroes_asked_for_on_the_command_line(self):
        with mock.patch.object(install, "saved_heroes", lambda: ["haze"]):
            self.assertEqual(install.chosen_heroes(None), ["haze"])  # as last time
            self.assertIsNone(install.chosen_heroes(["atlas", "all"]))
            self.assertEqual(install.chosen_heroes(["haze", "atlas"]), [h for h in HEROES if h in ("haze", "atlas")])


class Remembered(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "addon" / "install.json"
        patched = mock.patch.object(install, "_CHOICES", self.file)
        patched.start()
        self.addCleanup(patched.stop)

    def test_nothing_remembered_means_everything(self):
        self.assertEqual(install.saved_choices(), {"heroes": None, "addon": True, "autostart": True})

    def test_choices_come_back(self):
        install.remember(["haze", "atlas"], with_addon=False)
        self.assertEqual(install.saved_choices(), {"heroes": ["haze", "atlas"], "addon": False, "autostart": True})
        install.remember(None)  # all of them: a hero added by a later version is then fetched too
        self.assertIsNone(install.saved_heroes())

    def test_a_hero_that_is_gone_is_dropped_and_a_broken_file_is_no_trouble(self):
        self.file.parent.mkdir(parents=True)
        self.file.write_text('{"heroes": ["haze", "no_such_hero"]}')
        self.assertEqual(install.saved_heroes(), ["haze"])
        self.file.write_text("not json")
        self.assertIsNone(install.saved_heroes())
        self.file.write_text('{"heroes": ["haze"]}')  # as written before the add-on was remembered
        self.assertTrue(install.saved_choices()["addon"])


class Main(unittest.TestCase):
    """`main` with every step replaced: which steps run, and with what."""

    def run_main(self, *arguments, installed=True, saved=None, engine_installed=True):
        steps = mock.Mock()
        steps.engine_is_installed.return_value = engine_installed
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        with contextlib.ExitStack() as stack:
            for target, name, new in (
                    (install, "_CHOICES", Path(folder.name) / "install.json"),
                    (install, "was_installed", lambda: installed),
                    (install, "find_game_dir", lambda: Path("game")),
                    (install, "ensure_ffmpeg", steps.ffmpeg),
                    (install.engine, "is_installed", steps.engine_is_installed),
                    (install.engine, "setup", steps.engine_setup),
                    (install, "get_voices", steps.get_voices),
                    (install, "get_lines", steps.get_lines),
                    (install, "put_in_game", steps.put_in_game),
                    (install.addon, "set_volume", steps.set_volume),
                    (install.autostart, "install", steps.autostart),
                    (install, "report", steps.report),
                    (install, "_wizard", steps.wizard),
                    (sys, "argv", ["dlv-install", *arguments])):
                stack.enter_context(mock.patch.object(target, name, new))
            steps.wizard.return_value = None
            if saved is not None:
                install.remember(**saved)
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                install.main()
            return steps, printed.getvalue(), install.saved_choices()

    def test_the_steps_are_announced_as_the_wizard_follows_them(self):
        steps, printed, _ = self.run_main("--yes")
        self.assertEqual([line[3:] for line in printed.splitlines() if line.startswith("== ")],
                         [*install.STEPS, install.REPORT])
        steps.get_voices.assert_called_once_with(True, None)
        steps.put_in_game.assert_called_once()
        steps.autostart.assert_called_once_with({"game_hero": None, "voices": None})  # None: as saved

    def test_chosen_heroes_and_no_addon(self):
        steps, printed, saved = self.run_main("--yes", "--hero", "haze", "--hero", "atlas", "--no-addon", "--voices", "6")
        chosen = [hero for hero in HEROES if hero in ("haze", "atlas")]
        steps.get_voices.assert_called_once_with(True, chosen)
        steps.put_in_game.assert_not_called()
        self.assertIn("--no-addon", printed)
        steps.autostart.assert_called_once_with({"game_hero": None, "voices": 6})
        self.assertEqual(saved, {"heroes": chosen, "addon": False, "autostart": True})

    def test_update_refuses_where_nothing_was_installed(self):
        # It asks nothing, so it must never be the first to download 15 GB or to touch the game's folder.
        with self.assertRaises(SystemExit) as stopped:
            self.run_main("--update", installed=False)
        self.assertIn("install.sh", str(stopped.exception))

    def test_update_keeps_what_was_left_out(self):
        steps, _, saved = self.run_main("--update", saved={"heroes": ["haze"], "with_addon": False, "with_autostart": False})
        steps.get_voices.assert_called_once_with(True, ["haze"])
        steps.put_in_game.assert_not_called()
        steps.autostart.assert_not_called()
        self.assertEqual(saved, {"heroes": ["haze"], "addon": False, "autostart": False})

    def test_update_asks_nothing_and_opens_no_wizard_page(self):
        steps, _, _ = self.run_main("--update")
        self.assertTrue(steps.wizard.call_args.args[0].yes)
        steps.put_in_game.assert_called_once_with(Path("game"), True)

    def test_the_engine_is_set_up_only_when_something_of_it_is_missing(self):
        # Such as its part for the graphics card that is here now (engine.is_installed looks at that too).
        steps, printed, _ = self.run_main("--yes")
        steps.engine_setup.assert_not_called()
        self.assertIn("up to date", printed)
        steps, _, _ = self.run_main("--yes", engine_installed=False)
        steps.engine_setup.assert_called_once_with(None)


class Wizard(unittest.TestCase):
    def arguments(self, **given):
        return mock.Mock(**{"gui": False, "yes": False, "plain": False, **given})

    def test_no_wizard_without_a_terminal_or_when_told_not_to(self):
        with mock.patch.object(sys, "stdin", io.StringIO()), mock.patch.object(sys, "stdout", io.StringIO()):
            self.assertIsNone(install._wizard(self.arguments()))
        self.assertIsNone(install._wizard(self.arguments(yes=True)))
        self.assertIsNone(install._wizard(self.arguments(plain=True)))

    def test_a_small_terminal_gets_the_plain_installer(self):
        terminal = mock.Mock(isatty=lambda: True, write=lambda text: None, flush=lambda: None)
        with mock.patch.object(sys, "stdin", terminal), mock.patch.object(sys, "stdout", terminal), \
                mock.patch.object(install.shutil, "get_terminal_size", lambda: (79, 30)):
            self.assertIsNone(install._wizard(self.arguments()))


if __name__ == "__main__":
    unittest.main()
