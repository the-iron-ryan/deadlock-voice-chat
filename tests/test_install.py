"""What the installer decides before it installs:  uv run python -m unittest discover -s tests"""
import contextlib
import hashlib
import json
import io
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from deadlock_voice import install, weights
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
        before = {"heroes": ["haze"], "addon": True, "autostart": True, "train": False}
        with mock.patch.object(install, "saved_choices", lambda: before):
            self.assertEqual(install.chosen_heroes(None), ["haze"])  # as last time
            self.assertIsNone(install.chosen_heroes(["atlas", "all"]))
            self.assertEqual(install.chosen_heroes(["haze", "atlas"]), [h for h in HEROES if h in ("haze", "atlas")])


class BrokenOff(unittest.TestCase):
    """A download that stops halfway is finished by the next one, and nothing trained here is replaced for it."""

    RELEASED = {"gpt.ckpt": b"released gpt", "sovits.pth": b"released sovits", "delivery.json": b"{}"}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.models = Path(folder.name)
        self.hero = self.models / "haze"
        self.hero.mkdir()
        self.fetched = []
        self.fails_at = None  # the file at which the connection drops
        listed = {
            f"haze/{name}": types.SimpleNamespace(
                size=len(data), blob_id=None, lfs=types.SimpleNamespace(sha256=hashlib.sha256(data).hexdigest()))
            for name, data in self.RELEASED.items()
        }
        for name, fake in (("listing", lambda repo, release: listed), ("hf_hub_download", self.fetch),
                           ("dataset_dir", lambda hero: self.models / "no-dataset")):
            patched = mock.patch.object(weights, name, fake)
            patched.start()
            self.addCleanup(patched.stop)

    def fetch(self, repo, path, **_):
        if path == f"haze/{self.fails_at}":
            raise ConnectionError("the network went away")
        self.fetched.append(path.split("/")[1])
        (self.models / path).write_bytes(self.RELEASED[path.split("/")[1]])

    def download(self, fails_at=None, **options):
        self.fetched, self.fails_at = [], fails_at
        with contextlib.redirect_stdout(io.StringIO()) as said:
            if fails_at:
                with self.assertRaises(ConnectionError):
                    weights.download(["haze"], models_dir=self.models, **options)
            else:
                weights.download(["haze"], models_dir=self.models, **options)
        return said.getvalue()

    def state(self):
        return weights.state("haze", self.models)

    def earlier_release(self):
        for name in weights.FILES:
            (self.hero / name).write_bytes(b"an earlier " + name.encode())
        weights.write_marker(self.hero, weights.REPO, "v0")

    def trained_here(self):
        for name in weights.WEIGHTS:
            (self.hero / name).write_bytes(b"trained here " + name.encode())

    def test_a_download_that_was_broken_off_is_one_to_finish(self):
        self.trained_here()
        self.assertEqual(self.state(), "own")  # trained here: no marker
        (self.hero / "release.json").write_text(json.dumps(
            {"repo": weights.REPO, "release": weights.RELEASE, "files": {}, "fetching": True}))
        self.assertEqual(self.state(), "behind")
        self.assertEqual(weights.behind(["haze"], self.models), ["haze"])

    def test_the_next_download_finishes_it(self):
        self.earlier_release()
        self.download(fails_at="sovits.pth")
        self.assertEqual(self.fetched, ["gpt.ckpt"])
        self.assertEqual(self.state(), "behind")
        self.download()
        self.assertEqual(self.fetched, ["sovits.pth", "delivery.json"])
        self.assertEqual(self.state(), "current")
        self.assertNotIn("fetching", weights.read_marker(self.hero))

    def test_a_first_download_is_finished_too(self):
        self.download(fails_at="delivery.json")
        self.assertEqual(self.state(), "behind")
        self.download()
        self.assertEqual(self.fetched, ["delivery.json"])
        self.assertEqual(self.state(), "current")

    def test_a_forced_one_over_a_voice_trained_here_leaves_it_trained_here(self):
        self.trained_here()
        self.download(fails_at="sovits.pth", force=True)
        self.assertEqual(self.state(), "own")  # not "behind": a plain download would not finish it
        self.assertFalse((self.hero / "release.json").exists())
        self.assertIn("kept: sovits.pth", self.download())
        self.assertEqual(self.fetched, [])
        self.assertEqual((self.hero / "sovits.pth").read_bytes(), b"trained here sovits.pth")
        self.assertEqual(self.state(), "own")
        self.download(force=True)  # asked for again, it is finished
        self.assertEqual(self.state(), "current")

    def test_a_voice_trained_since_is_kept_and_no_longer_counted_as_behind(self):
        for before in (self.earlier_release, lambda: None):  # an update, and a first download
            with self.subTest(before=before):
                before()
                self.download(fails_at="sovits.pth")
                self.trained_here()
                self.assertIn("kept: gpt.ckpt, sovits.pth", self.download())
                self.assertEqual(self.fetched, [])
                self.assertEqual((self.hero / "gpt.ckpt").read_bytes(), b"trained here gpt.ckpt")
                self.assertEqual(self.state(), "own")
                self.assertNotIn("fetching", weights.read_marker(self.hero))
                self.assertIn("kept", self.download())  # and stays so
                self.assertEqual(self.state(), "own")
                for name in weights.FILES:
                    (self.hero / name).unlink(missing_ok=True)
                (self.hero / "release.json").unlink(missing_ok=True)

    def test_one_from_another_repository_is_not_behind(self):
        self.trained_here()
        (self.hero / "release.json").write_text(json.dumps(
            {"repo": "someone/else", "release": "v1", "files": {}, "fetching": True}))
        self.assertEqual(self.state(), "own")
        self.earlier_release()
        self.download(fails_at="sovits.pth", repo="someone/else")
        self.assertEqual(self.state(), "own")
        self.download(repo="someone/else")
        self.assertEqual(self.fetched, ["sovits.pth", "delivery.json"])

    def test_a_damaged_marker_is_not_taken_for_none(self):
        self.trained_here()
        (self.hero / "release.json").write_text("{not json")
        with self.assertRaises(ValueError):
            self.state()


class Delivery(unittest.TestCase):
    def test_it_is_written_where_it_is_missing_damaged_or_different_and_left_alone_otherwise(self):
        from deadlock_voice import prosody
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "labels.json").write_text("{}")
            path = folder / "delivery.json"
            with mock.patch.object(weights, "dataset_dir", lambda hero: folder), \
                    mock.patch.object(prosody, "build_delivery", lambda hero: {"c1": {"marks": None}}):
                for before in (None, "{damaged", '{"c1": 1}'):
                    if before:
                        path.write_text(before)
                    weights.refresh_delivery("haze", folder)
                    self.assertEqual(json.loads(path.read_text()), {"c1": {"marks": None}})
                written = path.stat().st_mtime_ns
                weights.refresh_delivery("haze", folder)
                self.assertEqual(path.stat().st_mtime_ns, written)


class Remembered(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "addon" / "install.json"
        patched = mock.patch.object(install, "CHOICES_FILE", self.file)
        patched.start()
        self.addCleanup(patched.stop)

    def test_nothing_remembered_means_everything(self):
        self.assertEqual(install.saved_choices(), {"heroes": None, "addon": True, "autostart": True, "train": False})

    def test_choices_come_back(self):
        install.remember(["haze", "atlas"], with_addon=False)
        self.assertEqual(install.saved_choices(),
                         {"heroes": ["haze", "atlas"], "addon": False, "autostart": True, "train": False})
        install.remember(None, train=True)  # the voices are trained here: an update must not download them
        self.assertTrue(install.saved_choices()["train"])
        install.remember(None)  # all of them: a hero added by a later version is then fetched too
        self.assertIsNone(install.saved_choices()["heroes"])

    def test_a_hero_that_is_gone_is_dropped_and_a_broken_file_is_no_trouble(self):
        self.file.parent.mkdir(parents=True)
        self.file.write_text('{"heroes": ["haze", "no_such_hero"]}')
        self.assertEqual(install.saved_choices()["heroes"], ["haze"])
        self.file.write_text("not json")
        self.assertIsNone(install.saved_choices()["heroes"])
        self.file.write_text('{"heroes": ["haze"]}')  # as written before the add-on was remembered
        self.assertTrue(install.saved_choices()["addon"])
        self.assertFalse(install.saved_choices()["train"])  # and before training was offered: downloaded


class Main(unittest.TestCase):
    """`main` with every step replaced: which steps run, and with what."""

    UNVOICED = ("haze", "atlas")  # every other hero has a voice here

    def run_main(self, *arguments, installed=True, saved=None, engine_installed=True, agreed=False,
                 at_terminal=True):
        steps = mock.Mock()
        steps.engine_is_installed.return_value = engine_installed
        steps.start_training.return_value = (True, "Training 2 voices has started")
        steps.agreed.return_value = agreed
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        with contextlib.ExitStack() as stack:
            for target, name, new in (
                    (install, "CHOICES_FILE", Path(folder.name) / "install.json"),
                    (install, "was_installed", lambda: installed),
                    (install, "find_game_dir", lambda: Path("game")),
                    (install, "ensure_ffmpeg", steps.ffmpeg),
                    (install.engine, "is_installed", steps.engine_is_installed),
                    (install.engine, "setup", steps.engine_setup),
                    (install, "get_voices", steps.get_voices),
                    (install, "voiced_heroes", lambda: [hero for hero in HEROES if hero not in self.UNVOICED]),
                    (install, "start_training", steps.start_training),  # or a test would train for real
                    (install, "agreed", steps.agreed),
                    (install, "at_terminal", lambda: at_terminal),
                    (install, "get_lines", steps.get_lines),
                    (install, "put_in_game", steps.put_in_game),
                    (install.addon, "set_volume", steps.set_volume),
                    (install.autostart, "install", steps.autostart),
                    (install, "report", steps.report),
                    (install, "open_wizard", steps.wizard),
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
        self.assertEqual(saved, {"heroes": chosen, "addon": False, "autostart": True, "train": False})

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
        self.assertEqual(saved, {"heroes": ["haze"], "addon": False, "autostart": False, "train": False})

    def test_update_asks_nothing_and_opens_no_wizard_page(self):
        steps, _, _ = self.run_main("--update")
        self.assertTrue(steps.wizard.call_args.args[0].yes)
        steps.put_in_game.assert_called_once_with(Path("game"), True)

    def test_training_instead_downloads_nothing_and_gets_the_lines_to_train_from(self):
        steps, printed, saved = self.run_main("--yes", "--train")
        untrained = [hero for hero in HEROES if hero in self.UNVOICED]
        steps.get_voices.assert_not_called()
        steps.get_lines.assert_called_once_with(Path("game"), untrained)
        self.assertIn("Nothing is downloaded", printed)
        self.assertIn("To train: 2 voices, about 2 hours (Haze, Abrams)", printed)
        self.assertTrue(saved["train"])
        # --yes agrees to downloads and to the add-on, not to days of training: it is only said how.
        steps.start_training.assert_not_called()
        self.assertIn(f"uv run dlv-add-hero {' '.join(untrained)} --background", printed)
        self.assertIn(install.TRAIN_HINT, printed)  # which the wizard looks for, to leave it off its last page
        self.assertEqual([line[3:] for line in printed.splitlines() if line.startswith("== ")],
                         [*install.STEPS, install.REPORT])  # the same steps, for the wizard to follow

    def test_only_the_chosen_heroes_without_a_voice_are_trained(self):
        steps, printed, _ = self.run_main("--yes", "--train", "--hero", "haze", "--hero", "viper", "--start-training")
        steps.start_training.assert_called_once_with(["haze"])  # Vyper has a voice, which is never trained over
        self.assertIn("Training 2 voices has started", printed)
        steps, printed, _ = self.run_main("--yes", "--train", "--hero", "viper", "--start-training")
        steps.start_training.assert_not_called()
        self.assertIn("nothing to train", printed)

    def test_in_plain_text_the_training_is_asked_about_by_itself(self):
        steps, _, _ = self.run_main("--plain", "--train", agreed=True)
        self.assertIn("Start training 2 voices now (about 2 hours", steps.agreed.call_args.args[0])
        steps.start_training.assert_called_once()
        steps, printed, _ = self.run_main("--plain", "--train", agreed=False)
        steps.start_training.assert_not_called()
        self.assertIn("dlv-add-hero", printed)
        steps, printed, _ = self.run_main("--plain", "--train", agreed=True, at_terminal=False)  # nobody to ask
        steps.agreed.assert_not_called()
        steps.start_training.assert_not_called()
        self.assertIn("dlv-add-hero", printed)

    def test_an_update_downloads_nothing_where_the_voices_are_trained(self):
        steps, _, saved = self.run_main("--update", saved={"heroes": None, "train": True})
        steps.get_voices.assert_not_called()
        steps.start_training.assert_not_called()
        self.assertTrue(saved["train"])
        steps, _, saved = self.run_main("--yes", "--download", saved={"heroes": None, "train": True})  # back again
        steps.get_voices.assert_called_once_with(True, None)
        self.assertFalse(saved["train"])

    def test_starting_the_training_goes_with_training(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.run_main("--yes", "--start-training")

    def test_the_engine_is_set_up_only_when_something_of_it_is_missing(self):
        # Such as its part for the graphics card that is here now (engine.is_installed looks at that too).
        steps, printed, _ = self.run_main("--yes")
        steps.engine_setup.assert_not_called()
        self.assertIn("up to date", printed)
        steps, _, _ = self.run_main("--yes", engine_installed=False)
        steps.engine_setup.assert_called_once_with(None)


class Training(unittest.TestCase):
    """Starting the training, with the program that trains replaced."""

    def start(self, heroes, game=False, training=False, engine=True):
        started = mock.Mock(return_value=4242)
        with mock.patch.object(install.add_hero, "start", started), \
                mock.patch.object(install.add_hero, "runs", lambda: []), \
                mock.patch.object(install.autostart, "training_is_running", lambda: training), \
                mock.patch.object(install.addon, "game_is_running", lambda: game), \
                mock.patch.object(install, "GSV_PYTHON", mock.Mock(is_file=lambda: engine)):
            return started, *install.start_training(heroes)

    def test_how_long_it_takes_is_said_as_people_say_it(self):
        self.assertEqual(install.training_time(1), "about 45 minutes")
        self.assertEqual(install.training_time(2), "about 2 hours")
        self.assertEqual(install.training_time(45), "about 34 hours")

    def test_it_starts_as_a_job_of_its_own_and_says_how_to_follow_and_stop_it(self):
        started, began, said = self.start(["haze", "atlas"])
        started.assert_called_once_with(["haze", "atlas"])
        self.assertTrue(began)
        for expected in ("Training 2 voices has started", "about 2 hours", "status.txt", "run dlv-add-hero --stop",
                         "restart the PC", "Deadlock closed"):
            self.assertIn(expected, said)

    def test_not_beside_the_game_another_training_or_without_the_engine(self):
        for trouble, expected in (({"game": True}, "Close the game"), ({"training": True}, "one such job at a time"),
                                  ({"engine": False}, "speech engine is not installed")):
            started, began, said = self.start(["haze"], **trouble)
            started.assert_not_called()
            self.assertFalse(began)
            self.assertIn(expected, said)

    def test_nothing_to_train_starts_nothing(self):
        started, began, _ = self.start([])
        started.assert_not_called()
        self.assertFalse(began)

    def test_a_voice_that_is_here_is_never_trained_over(self):
        voiced = [hero for hero in HEROES if hero != "haze"]
        self.assertEqual(install.left_to_train(None, voiced), ["haze"])
        self.assertEqual(install.left_to_train(["viper", "haze"], voiced), ["haze"])
        self.assertEqual(install.left_to_train(["viper"], voiced), [])


class Wizard(unittest.TestCase):
    def arguments(self, **given):
        return mock.Mock(**{"gui": False, "yes": False, "plain": False, **given})

    def test_no_wizard_without_a_terminal_or_when_told_not_to(self):
        with mock.patch.object(sys, "stdin", io.StringIO()), mock.patch.object(sys, "stdout", io.StringIO()):
            self.assertIsNone(install.open_wizard(self.arguments()))
        self.assertIsNone(install.open_wizard(self.arguments(yes=True)))
        self.assertIsNone(install.open_wizard(self.arguments(plain=True)))

    def test_a_small_terminal_gets_the_plain_installer(self):
        terminal = mock.Mock(isatty=lambda: True, write=lambda text: None, flush=lambda: None)
        with mock.patch.object(sys, "stdin", terminal), mock.patch.object(sys, "stdout", terminal), \
                mock.patch.object(install.shutil, "get_terminal_size", lambda: (79, 30)):
            self.assertIsNone(install.open_wizard(self.arguments()))


if __name__ == "__main__":
    unittest.main()
