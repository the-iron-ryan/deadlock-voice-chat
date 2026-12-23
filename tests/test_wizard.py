"""What both installers show and do, before either draws it:  uv run python -m unittest discover -s tests"""
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import psutil

import fakes
from deadlock_voice import gpu, logo, wizard
from deadlock_voice.heroes import HEROES
from deadlock_voice.install import STEPS

GB = 2**30


def alive(pid: int) -> bool:
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


class Voices(unittest.TestCase):
    def test_every_hero_has_a_row_and_sinclairs_two_voices_share_one(self):
        rows = wizard.hero_rows(fakes.facts())
        self.assertEqual(sorted(hero for row in rows for hero in row.heroes), sorted(HEROES))
        self.assertEqual(len(rows), len(HEROES) - 1)
        sinclair = next(row for row in rows if len(row.heroes) == 2)
        self.assertEqual(sinclair.size, 2 * 328_000_000)
        names = [row.name.removeprefix("The ").lower() for row in rows]
        self.assertEqual(names, sorted(names))  # The Doorman is under D

    def test_everything_is_ticked_the_first_time(self):
        found = fakes.facts()
        rows = wizard.hero_rows(found)
        ticked = wizard.ticked_at_first(found, rows)
        self.assertEqual(len(ticked), len(rows))
        self.assertIsNone(wizard.heroes_of(rows, ticked))  # "all", so heroes of a later version come along
        self.assertEqual(wizard.to_download(rows, ticked), len(HEROES) * 328_000_000)

    def test_later_what_was_chosen_and_what_is_installed_is_ticked(self):
        states = {**dict.fromkeys(HEROES, "missing"), "haze": "current", "atlas": "behind", "bebop": "own"}
        found = fakes.facts(states=states, saved_heroes=["haze", "viper"])
        rows = wizard.hero_rows(found)
        ticked = wizard.ticked_at_first(found, rows)
        self.assertEqual(ticked, {"haze", "atlas", "bebop", "viper"})
        by_key = {row.key: row for row in rows}
        self.assertEqual((by_key["haze"].size, by_key["bebop"].size), (0, 0))  # nothing to fetch for these
        self.assertGreater(by_key["atlas"].size, 0)  # an older release: fetched again
        self.assertEqual(wizard.to_download(rows, ticked), 2 * 328_000_000)  # Atlas and Vyper
        self.assertEqual(sorted(wizard.heroes_of(rows, {"haze", "viper"})), ["haze", "viper"])

    def test_unticking_an_installed_voice_is_said_to_delete_nothing(self):
        found = fakes.facts(states={**dict.fromkeys(HEROES, "missing"), "haze": "current"})
        rows = wizard.hero_rows(found)
        planned = wizard.summary(found, rows, {"atlas"}, wizard.Choices())
        self.assertIn("nothing is deleted", " ".join(how for _, how in planned.lines))


class Menu(unittest.TestCase):
    def card(self, mib):
        return gpu.Card("nvidia", "A card", mib * 2**20, 0)

    def test_three_choices_and_the_cards_own_is_marked_and_preselected(self):
        for mib, voices in ((8176, 1), (12282, 6), (16376, 6), (24560, 12)):
            lines, start = wizard.voices_menu(fakes.facts(card=self.card(mib)))
            self.assertEqual([line.voices for line in lines], [1, 6, 12])
            self.assertEqual([line.voices for line in lines if line.recommended], [voices])
            self.assertEqual(start, voices)

    def test_a_laptops_small_card_gets_one_voice_and_is_not_refused(self):
        found = fakes.facts(card=gpu.Card("nvidia", "NVIDIA GeForce RTX 4050 Laptop GPU", 6141 * 2**20, 0))
        self.assertEqual(wizard.voices_menu(found)[1], 1)
        self.assertEqual(found.problems, [])
        self.assertTrue(any("6 GB" in note for note in found.notes))  # said, and no more than said

    def test_what_was_chosen_before_stays_chosen(self):
        lines, start = wizard.voices_menu(fakes.facts(saved={"voices": 12}))
        self.assertEqual((start, len(lines)), (12, 3))
        lines, start = wizard.voices_menu(fakes.facts(saved={"voices": 4}))
        self.assertEqual((start, lines[-1].voices, lines[-1].label), (4, 4, "Your setting: 4 voices"))

    def test_without_a_card_nothing_is_marked(self):
        lines, start = wizard.voices_menu(fakes.facts(card=None))
        self.assertEqual((start, [line for line in lines if line.recommended]), (12, []))

    def test_the_numbers_are_stated_plainly(self):
        said = " ".join(f"{line.label} {line.detail}" for line in wizard.voices_menu(fakes.facts())[0])
        said = f"{said} {wizard.VOICES_HELP} {wizard.RECOMMENDED}".lower()
        for word in ("estimate", "untested", "not tried", "24 gb", "measured"):
            self.assertNotIn(word, said)
        self.assertIn("about 6.3 GB", wizard.voices_menu(fakes.facts())[0][1].memory)

    def test_the_volume_is_said_to_be_in_the_game_too(self):
        self.assertIn(wizard.SLIDER, wizard.VOLUME_HELP)


class Review(unittest.TestCase):
    def test_a_first_install(self):
        found = fakes.facts()
        rows = wizard.hero_rows(found)
        planned = wizard.summary(found, rows, {"haze", "atlas"}, wizard.Choices(voices=6))
        lines = dict(planned.lines)
        self.assertEqual(lines["Voices"], "download 2, 656 MB")
        self.assertIn("about 10.0 GB", lines["Speech engine"])
        self.assertIn("6, about 6.3 GB", lines["Voices kept loaded"])
        self.assertEqual(lines["Add-on"], "put into the game's folder")
        self.assertFalse(planned.short)
        self.assertEqual(planned.disk, wizard.ENGINE_BYTES + 656_000_000 + 2 * wizard.LINES_BYTES)

    def test_a_disk_that_is_too_small_is_said(self):
        found = fakes.facts(free=int(5e9))
        rows = wizard.hero_rows(found)
        self.assertTrue(wizard.summary(found, rows, wizard.ticked_at_first(found, rows), wizard.Choices()).short)

    def test_an_engine_installed_with_another_card_only_gets_this_cards_part(self):
        card = gpu.Card("amd", "AMD Radeon RX 7700S", 8176 * 2**20, 0, chip="gfx1102")
        found = fakes.facts(card=card, engine_part="gfx1102", states=dict.fromkeys(HEROES, "current"))
        planned = wizard.summary(found, wizard.hero_rows(found), set(), wizard.Choices())
        self.assertIn("add the part for this graphics card", dict(planned.lines)["Speech engine"])
        self.assertEqual(planned.disk, wizard.ENGINE_PART_BYTES)
        self.assertTrue(any("RX 7700S" in note and "either card" in note for note in found.notes))
        self.assertIn("for another graphics card", dict(wizard.found(found))["Installed so far"])

    def test_no_card_is_said_without_terminal_commands(self):
        self.assertNotIn("uv run", wizard.NO_CARD)
        self.assertIn("laptop", wizard.NO_CARD)

    def test_the_plain_installer_is_told_everything(self):
        chosen = wizard.Choices(heroes=["haze", "atlas"], voices=6, game_hero="viper", volume=70, autostart=False,
                                addon=False, gpu="amd")
        self.assertEqual(wizard.command(chosen)[1:], [
            "-u", "-m", "deadlock_voice.install", "--yes", "--voices", "6", "--game-hero", "viper", "--download",
            "--hero", "haze", "--hero", "atlas", "--volume", "70", "--gpu", "amd", "--no-autostart", "--no-addon"])
        # Downloading is said too, or the installer would go by what was chosen the time before.
        self.assertEqual(wizard.command(wizard.Choices())[1:], [
            "-u", "-m", "deadlock_voice.install", "--yes", "--voices", "12", "--game-hero", "none", "--download",
            "--hero", "all"])
        trained = wizard.command(wizard.Choices(train=True))
        self.assertIn("--train", trained)
        self.assertNotIn("--download", trained)
        self.assertNotIn("--start-training", trained)  # that is the last page's button, pressed or not

    def test_the_recommended_line_follows_the_card_and_any_other_is_kept_as_chosen(self):
        # Passed on as 0: the voice server then asks which card is in use, each time it starts.
        laptop = fakes.facts(card=gpu.Card("amd", "AMD Radeon RX 7700S", 8176 * 2**20, 0, chip="gfx1102"))
        chosen = wizard.Choices.at_first(laptop)
        self.assertEqual((chosen.voices, chosen.suits), (1, 1))
        arguments = wizard.command(chosen)
        self.assertEqual(arguments[arguments.index("--voices") + 1], "0")
        chosen.voices = 6  # the user's own pick
        arguments = wizard.command(chosen)
        self.assertEqual(arguments[arguments.index("--voices") + 1], "6")
        # Chosen so last time: the menu starts on this card's line again.
        self.assertEqual(wizard.voices_menu(fakes.facts(saved={"voices": 0}))[1], 6)
        self.assertEqual(len(wizard.voices_menu(fakes.facts(saved={"voices": 0}))[0]), 3)
        self.assertIn("follows the graphics card", wizard.VOICES_HELP)

    def test_choices_start_from_last_time_and_the_command_line(self):
        found = fakes.facts(saved={"game_hero": "viper", "voices": 12}, saved_addon=False)
        chosen = wizard.Choices.at_first(found)
        self.assertEqual((chosen.voices, chosen.game_hero, chosen.addon, chosen.autostart), (12, "viper", False, True))
        asked = mock.Mock(voices=1, game_hero="none", volume=40, no_autostart=True, no_addon=False, gpu=None)
        chosen = wizard.Choices.at_first(fakes.facts(saved={"game_hero": "viper"}), asked)
        self.assertEqual((chosen.voices, chosen.game_hero, chosen.volume, chosen.autostart), (1, None, 40, False))


class Training(unittest.TestCase):
    """Training the voices here in place of downloading them: what the pages say about it."""

    def test_downloading_is_the_choice_unless_training_was_chosen(self):
        self.assertEqual([key for key, _, _ in wizard.SOURCES], ["download", "train"])
        self.assertIn("recommended", wizard.SOURCES[0][2])
        self.assertFalse(wizard.Choices.at_first(fakes.facts()).train)
        self.assertTrue(wizard.Choices.at_first(fakes.facts(saved_train=True)).train)
        asked = mock.Mock(voices=None, game_hero=None, volume=None, no_autostart=False, no_addon=False, gpu=None)
        asked.train = False  # --download, after training was chosen the time before
        self.assertFalse(wizard.Choices.at_first(fakes.facts(saved_train=True), asked).train)

    def test_the_warning_says_how_long_and_on_what_card(self):
        big = fakes.facts(card=gpu.Card("amd", "AMD Radeon RX 7900 XTX", 24560 * 2**20, 0))
        said = wizard.train_warning(big, 45)
        for expected in ("takes a long time", "45 minutes for each voice", "about 34 hours for the 45 ticked",
                         "large graphics card", "16 GB of video memory or more", "Deadlock closed",
                         "Nothing is downloaded"):
            self.assertIn(expected, said)
        self.assertNotIn("likely to stop", said)
        self.assertNotIn("likely to stop", wizard.train_warning(
            fakes.facts(card=gpu.Card("nvidia", "RTX 4080", 16376 * 2**20, 0)), 45))  # a 16 GB card, as it reports
        for small in (fakes.facts(), fakes.facts(card=gpu.Card("amd", "AMD Radeon RX 7700S", 8176 * 2**20, 0))):
            self.assertIn(f"This card has {small.card.total // 2**30 + 1} GB: training is likely to stop",
                          wizard.train_warning(small, 45))
        self.assertIn("about 45 minutes for a voice", wizard.train_warning(big, 1))

    def test_only_voices_that_are_not_here_are_left_to_train(self):
        states = dict.fromkeys(HEROES, "current") | {"haze": "missing", "magician": "own", "magician_savannah": "missing",
                                                     "atlas": "behind"}
        found = fakes.facts(states=states)
        rows = wizard.hero_rows(found)
        everything = {row.key for row in rows}
        self.assertEqual(sorted(wizard.to_train(found, rows, everything)), ["haze", "magician_savannah"])
        self.assertEqual(wizard.to_train(found, rows, everything - {"haze", "magician"}), [])
        notes = {row.key: wizard.row_note(row, train=True) for row in rows}
        self.assertEqual((notes["haze"], notes["atlas"], notes["viper"]), ("to train", "installed", "installed"))
        self.assertEqual(wizard.row_note(next(row for row in rows if row.key == "atlas")), "update, 328 MB")
        self.assertEqual(wizard.to_download(rows, everything, train=True), 0)

    def test_under_the_checklist_hours_stand_where_the_download_stood(self):
        found = fakes.facts()
        rows = wizard.hero_rows(found)
        self.assertIn("656 MB to download", wizard.voices_totals(found, rows, {"haze", "atlas"})[0])
        totals, kept = wizard.voices_totals(found, rows, {"haze", "magician"}, train=True)
        self.assertIn("2 of 44 ticked", totals)
        self.assertIn("3 to train, about 2 hours", totals)  # Sinclair has two voices
        self.assertEqual(kept, "")
        here = fakes.facts(states=dict.fromkeys(HEROES, "current"))
        totals, kept = wizard.voices_totals(here, wizard.hero_rows(here), {"haze"}, train=True)
        self.assertIn("nothing to train", totals)
        self.assertIn("nothing is deleted", kept)

    def test_the_review_counts_the_hours_and_the_disk_training_takes(self):
        found = fakes.facts()
        rows = wizard.hero_rows(found)
        planned = wizard.summary(found, rows, {"haze", "atlas"}, wizard.Choices(train=True))
        lines = dict(planned.lines)
        self.assertEqual(lines["Voices"], "none downloaded: 2 to train on this PC, about 2 hours; "
                                          "you start it at the end")
        self.assertIn("16 GB of video memory or more: this one has 12 GB", lines["Training"])
        self.assertEqual(planned.voices, 0)
        self.assertEqual(planned.disk, wizard.ENGINE_BYTES + 2 * (wizard.LINES_BYTES + wizard.TRAINED_BYTES)
                         + wizard.TRAINING_SPARE_BYTES)
        everything = wizard.summary(found, rows, {row.key for row in rows}, wizard.Choices(train=True))
        self.assertGreater(everything.disk, 100e9)  # all 45: far more than the 15 GB of downloading them
        self.assertNotIn("Training", dict(wizard.summary(found, rows, {"haze"}, wizard.Choices()).lines))
        here = fakes.facts(states=dict.fromkeys(HEROES, "current"), engine_installed=True)
        nothing = wizard.summary(here, wizard.hero_rows(here), {"haze"}, wizard.Choices(train=True))
        self.assertIn("none to train", dict(nothing.lines)["Voices"])
        self.assertEqual(nothing.disk, 0)

    def test_a_training_that_is_going_on_is_said_at_the_start(self):
        self.assertTrue(any("being trained on this PC right now" in note for note in fakes.facts(training=True).notes))
        self.assertFalse(any("being trained" in note for note in fakes.facts().notes))

    def test_the_last_page_offers_to_start_it(self):
        self.assertIn("45 voices are still to be trained on this PC, about 34 hours", wizard.training_offer(45))
        self.assertIn("1 voice is still to be trained", wizard.training_offer(1))
        self.assertIs(wizard.start_training, __import__("deadlock_voice.install").install.start_training)


class Following(unittest.TestCase):
    def test_the_steps_and_the_report_are_read_from_the_output(self):
        progress = wizard.Progress(voices=2)
        events = [event for at in range(0, len(fakes.BEGINNING), 37) for event in progress.feed(fakes.BEGINNING[at:at + 37])]
        self.assertEqual([event.title for event in events if isinstance(event, wizard.Step)], list(STEPS[:2]))
        self.assertEqual(progress.step, 1)
        self.assertAlmostEqual(progress.fraction, 2 / len(STEPS))  # both voices are there
        # A download's progress rewrites its line: it is shown, and only where it ends is kept in the log.
        self.assertTrue(any(isinstance(event, wizard.Now) and "41%" in event.text for event in events))
        self.assertEqual([event.text[:14] for event in events if isinstance(event, wizard.Line) and "gpt.ckpt" in event.text],
                         ["gpt.ckpt: 100%"])
        events = progress.feed(fakes.END) + progress.close()
        self.assertEqual(progress.step, len(STEPS))
        self.assertEqual(progress.report, ["Add-on: installed for game build 6913", "Voices: 2 (Abrams, Haze)"])
        self.assertEqual(progress.fraction, 1.0)

    def test_how_to_train_from_a_terminal_is_kept_off_the_last_page(self):
        # The page has a button for it, and the line names every hero.
        progress = wizard.Progress()
        progress.feed(b"== What is installed\nVoices: 0 ()\nNot trained yet, so not spoken: Haze\n"
                      b"To train them: run the installer again and start the training at its end, or\n"
                      b"  uv run dlv-add-hero haze --background\n")
        self.assertEqual(progress.report, ["Voices: 0 ()", "Not trained yet, so not spoken: Haze"])
        self.assertIn("  uv run dlv-add-hero haze --background", progress.last)  # still in the log

    def test_windows_line_ends_are_lines_too(self):
        # There, every line ends with \r\n: that \r is no rewriting of the line.
        def read(data: bytes, size: int) -> tuple[list, int, list[str]]:
            progress = wizard.Progress(voices=2)
            events = [event for at in range(0, len(data), size) for event in progress.feed(data[at:at + size])]
            return events + progress.close(), progress.step, progress.report
        whole = fakes.BEGINNING + fakes.END
        expected = read(whole, len(whole))
        self.assertEqual((expected[1], expected[2][-1]), (len(STEPS), "Voices: 2 (Abrams, Haze)"))
        for size in (1, 2, 7, 50, len(whole) * 2):  # wherever the pipe cuts it, between \r and \n too
            got = read(whole.replace(b"\n", b"\r\n"), size)
            self.assertEqual([e for e in got[0] if not isinstance(e, wizard.Now)],
                             [e for e in expected[0] if not isinstance(e, wizard.Now)], f"in pieces of {size}")
            self.assertEqual(got[1:], expected[1:])
            self.assertTrue(any(isinstance(e, wizard.Now) and "41%" in e.text for e in got[0]))

    def test_an_unfinished_progress_line_at_the_end_is_dropped(self):
        progress = wizard.Progress()
        self.assertEqual(progress.feed(b"== Voices\n\rgpt.ckpt:  41%\r"), [wizard.Step(1, "Voices")])
        self.assertEqual(progress.close(), [])

    def test_parts_of_a_step_move_the_bar(self):
        progress = wizard.Progress()
        progress.feed(b"== Speech engine\n== 3/4 Base models (about 1.8 GB)\n")
        self.assertAlmostEqual(progress.fraction, 0.5 / len(STEPS))
        progress.feed(b"== Voices\nup to date\n== Heroes' lines from the game\n[5/10] Haze\n")
        self.assertAlmostEqual(progress.fraction, (2 + 0.4) / len(STEPS))

    def test_letters_cut_in_two_by_the_pipe_come_out_whole(self):
        progress = wizard.Progress()
        data = "== Voices\n  Señor Ω   downloaded (328 MB)\n".encode("utf-8")
        events = [event for at in range(0, len(data), 1) for event in progress.feed(data[at:at + 1])]
        self.assertIn("  Señor Ω   downloaded (328 MB)", [e.text for e in events if isinstance(e, wizard.Line)])


class Running(unittest.TestCase):
    """wizard.Runner with a real child process: a script that prints what the installer would."""

    def runner(self, script):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows lets go of a folder late
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "logs" / "install.log"
        return wizard.Runner([sys.executable, "-u", "-c", script], voices=1, log=self.log, cwd=Path(folder.name))

    def test_an_installation_that_finishes(self):
        runner = self.runner("print('== Speech engine'); print('up to date'); print('== What is installed'); print('Voices: 1')")
        events = list(runner.events())
        self.assertEqual(events[-1], wizard.Done(0))
        self.assertEqual(runner.progress.report, ["Voices: 1"])
        self.assertIn("== Speech engine", self.log.read_text())  # all of it is kept for looking at later

    def test_a_step_that_fails_is_named(self):
        runner = self.runner("import sys; print('== Speech engine'); print('== Voices'); sys.exit('no network')")
        events = list(runner.events())
        self.assertEqual((events[-1], runner.failed_step), (wizard.Done(1), "Voices"))
        self.assertIn("no network", runner.progress.last)

    def test_stopping_ends_the_installer_and_what_it_started(self):
        # The child starts a grandchild, as the installer starts uv and uv starts Python.
        script = ("import subprocess, sys, time; child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']);"
                  "print('== Speech engine'); print('grandchild', child.pid, flush=True); time.sleep(60)")
        runner = self.runner(script)
        seen, ended = [], threading.Event()

        def follow():
            for event in runner.events():
                seen.append(event)
            ended.set()
        threading.Thread(target=follow, daemon=True).start()
        deadline = time.time() + 20
        while time.time() < deadline and not any(isinstance(e, wizard.Line) and e.text.startswith("grandchild") for e in seen):
            time.sleep(0.02)
        grandchild = int(next(e.text.split()[1] for e in seen if isinstance(e, wizard.Line) and e.text.startswith("grandchild")))
        began = time.time()
        runner.stop()
        self.assertTrue(ended.wait(20))
        self.assertLess(time.time() - began, 15)
        self.assertNotEqual(seen[-1], wizard.Done(0))
        self.assertTrue(runner.stopped)
        deadline = time.time() + 10
        while time.time() < deadline and alive(grandchild):
            time.sleep(0.05)
        self.assertFalse(alive(grandchild))

    def test_stopped_before_it_began_starts_nothing(self):
        runner = self.runner("print('should not run')")
        runner.stop()
        self.assertEqual(list(runner.events()), [wizard.Done(1)])
        self.assertEqual(runner.code, 1)


class Logo(unittest.TestCase):
    def test_the_terminal_logo_comes_in_two_sizes_and_fits_what_it_is_given(self):
        sizes = logo.sizes()
        self.assertEqual(len(sizes), 2)
        for columns, lines in sizes:
            drawn = logo.drawn(columns, lines)
            rows = drawn.plain.split("\n")
            self.assertEqual((len(rows), {len(row) for row in rows}), (lines, {columns}))
        (wide, tall), (narrow, short) = sizes
        self.assertEqual(len(logo.drawn(wide - 1, tall).plain.split("\n")), short)  # the smaller one
        self.assertIsNone(logo.drawn(narrow - 1, short))  # a title in letters is shown then
        self.assertIsNone(logo.drawn(wide, short - 1))

    def test_the_windows_pictures_are_there(self):
        folder = Path(logo.__file__).parent
        for name in ("logo.png", "logo@2x.png", "logo-small.png", "logo-small@2x.png", "icon.png"):
            self.assertEqual((folder / name).read_bytes()[:8], b"\x89PNG\r\n\x1a\n", name)


if __name__ == "__main__":
    unittest.main()
