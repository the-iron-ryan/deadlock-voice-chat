"""The installer's window, walked through in code:  uv run python -m unittest discover -s tests

The window is built and never shown, so nothing appears on the screen. Where
there is no screen at all (the Linux machines on GitHub), these are skipped.
"""
import time
import unittest
from unittest import mock

import fakes
from deadlock_voice import gpu, wizard
from deadlock_voice.heroes import HEROES

try:
    import tkinter
    from deadlock_voice import gui
except ImportError:  # a Python without the window toolkit
    tkinter = gui = None


def texts(widget: "tkinter.Misc") -> str:
    """Everything a page says, as one text."""
    said = []
    for child in widget.winfo_children():
        if isinstance(child, tkinter.Text):
            said.append(child.get("1.0", "end"))
        else:
            try:
                said.append(str(child.cget("text")))
            except tkinter.TclError:
                pass
        said.append(texts(child))
    return "\n".join(filter(None, said))


@unittest.skipIf(gui is None, "this Python has no tkinter")
class Window(unittest.TestCase):
    def window(self, found=None, args=None, starts=(True, "Training 3 voices has started.\nProgress: status.txt"),
               **runner):
        self.runners, self.trained = [], []

        def make(arguments, voices):
            self.runners.append(fakes.FakeRunner(arguments, voices, **runner))
            return self.runners[-1]

        def start(heroes):  # never the real one: a test must not train
            self.trained.append(list(heroes))
            return starts
        try:
            window = gui.Window(found or fakes.facts(), args, make_runner=make, start=start)
        except tkinter.TclError as error:
            self.skipTest(f"no screen to make a window on: {error}")

        def close():
            try:
                window.root.destroy()
            except tkinter.TclError:  # the test closed it itself
                pass
        self.addCleanup(close)
        return window

    def finished(self, window):
        deadline = time.time() + 10
        while window.session.page != "done" and time.time() < deadline:
            window.root.update()
            time.sleep(0.01)
        self.assertEqual(window.session.page, "done")

    def test_as_it_opens_everything_is_chosen(self):
        window = self.window()
        self.assertEqual(window.session.page, "welcome")
        self.assertIn("NVIDIA GeForce RTX 4070, 12 GB", texts(window.frames["welcome"]))
        window.go_next()
        self.assertEqual(len(window.session.ticked), len(HEROES) - 1)  # Sinclair's two voices are one box
        self.assertIn("14.8 GB to download", window.totals.cget("text"))
        window.go_next()
        self.assertEqual(window.voices.get(), 6)  # a 12 GB card
        said = texts(window.frames["settings"])
        self.assertIn("Recommended for your card: NVIDIA GeForce RTX 4070, 12 GB", said)
        self.assertIn(wizard.VOLUME_HELP, said)  # the volume can be changed in the game as well

    def test_the_same_pages_as_the_terminal_wizard(self):
        from deadlock_voice import tui
        self.assertIs(gui.PAGES, tui.PAGES)
        self.assertEqual(tuple(self.window().frames), tui.PAGES)

    def test_two_heroes_one_voice_and_no_addon_reach_the_installer(self):
        window = self.window()
        window.go_next()
        window.pick("none")
        self.assertIn("nothing to download", window.totals.cget("text"))
        window.ticks["haze"].set(True)
        window.ticks["atlas"].set(True)
        window.count_voices()
        self.assertIn("2 of 44 ticked", window.totals.cget("text"))
        window.go_next()
        window.voices.set(1)
        window.volume.set(70)
        window.go_next()
        self.assertEqual(window.session.page, "review")
        plan = texts(window.plan)
        for expected in ("download 2, 656 MB", "1, about 2.3 GB", "70%"):
            self.assertIn(expected, plan)
        self.assertEqual(window.next.cget("text"), "Install")
        window.addon.set(False)
        window.draw_plan()
        self.assertIn("not installed", texts(window.plan))
        window.go_next()
        self.finished(window)
        arguments = self.runners[0].arguments
        self.assertEqual(arguments[arguments.index("--voices") + 1], "1")
        self.assertEqual(sorted(arguments[at + 1] for at, word in enumerate(arguments) if word == "--hero"),
                         ["atlas", "haze"])
        self.assertEqual(arguments[arguments.index("--volume") + 1], "70")
        self.assertIn("--no-addon", arguments)
        self.assertEqual((window.session.code, window.session.began), (0, True))
        self.assertIn("Installed", window.headline.cget("text"))
        self.assertIn("Voices: 2 (Abrams, Haze)", window.result.get("1.0", "end"))
        self.assertEqual(window.bar.cget("value"), 100)

    def test_training_the_voices_here_is_warned_about_and_started_from_the_last_page(self):
        window = self.window()
        window.go_next()
        self.assertEqual(window.source.get(), "download")  # downloading, unless chosen
        self.assertEqual(window.lead.cget("text"), wizard.VOICES_LEAD)
        said = texts(window.frames["voices"])
        for _, label, hint in wizard.SOURCES:
            self.assertIn(label, said)
            self.assertIn(hint, said)
        window.source.set("train")
        window.count_voices()
        warning = window.lead.cget("text")
        for expected in ("Training all voices takes about a day", "16 GB of video memory or more is recommended"):
            self.assertIn(expected, warning)
        self.assertNotIn("This card", warning)
        self.assertEqual(window.notes["haze"].cget("text"), "to train")
        self.assertIn("45 to train", window.totals.cget("text"))
        window.pick("none")
        window.ticks["haze"].set(True)
        window.ticks["magician"].set(True)  # Sinclair: two voices
        window.count_voices()
        self.assertIn("3 to train", window.totals.cget("text"))
        window.go_next()
        window.go_next()
        plan = texts(window.plan)
        self.assertIn("none downloaded: 3 to train on this PC; you start it at the end", plan)
        self.assertIn("16 GB of video memory or more is recommended", plan)
        self.assertNotIn("about a day", plan)  # only said when every voice is to be trained
        self.assertFalse(window.train.winfo_manager())  # only at the end
        window.go_next()
        self.finished(window)
        self.assertIn("3 voices are still to be trained", window.result.get("1.0", "end"))
        self.assertNotIn("Start Deadlock", window.result.get("1.0", "end"))
        self.assertTrue(window.train.winfo_manager())
        self.assertEqual(window.train.cget("text"), wizard.START_TRAINING)
        self.assertEqual(self.trained, [])  # nothing trains unless the button is pressed
        window.train.invoke()
        self.assertEqual([sorted(heroes) for heroes in self.trained], [["haze", "magician", "magician_savannah"]])
        self.assertIn("Training 3 voices has started.", window.result.get("1.0", "end"))
        self.assertIn("training", window.headline.cget("text"))
        self.assertFalse(window.train.winfo_manager())  # once is enough
        arguments = self.runners[0].arguments
        self.assertIn("--train", arguments)
        self.assertNotIn("--download", arguments)

    def test_downloading_stays_the_default_and_offers_no_training(self):
        window = self.window()
        for _ in range(4):
            window.go_next()
        self.finished(window)
        self.assertIn("--download", self.runners[0].arguments)
        self.assertFalse(window.train.winfo_manager())
        self.assertIn("Start Deadlock", window.result.get("1.0", "end"))
        self.assertEqual(self.trained, [])

    def test_training_that_cannot_start_says_why_and_can_be_tried_again(self):
        window = self.window(fakes.facts(saved_train=True), starts=(False, "Deadlock is running. Close the game"))
        window.go_next()
        self.assertEqual(window.source.get(), "train")  # as chosen the time before
        self.assertIn("16 GB of video memory or more is recommended", window.lead.cget("text"))
        for _ in range(3):
            window.go_next()
        self.finished(window)
        window.train.invoke()
        self.assertIn("not started", window.headline.cget("text"))
        self.assertIn("Close the game", window.result.get("1.0", "end"))
        self.assertTrue(window.train.winfo_manager())
        self.assertEqual(len(self.trained), 1)

    def test_a_failed_installation_offers_no_training(self):
        window = self.window(fakes.facts(saved_train=True), fail=True)
        for _ in range(4):
            window.go_next()
        self.finished(window)
        self.assertFalse(window.train.winfo_manager())

    def test_the_recommended_line_is_passed_on_as_whatever_suits_the_card(self):
        window = self.window()
        for _ in range(4):
            window.go_next()
        self.finished(window)
        arguments = self.runners[0].arguments
        self.assertEqual(arguments[arguments.index("--voices") + 1], "0")

    def test_back_keeps_what_was_chosen(self):
        window = self.window()
        window.go_next()
        window.pick("none")
        window.ticks["haze"].set(True)
        window.go_next()
        window.go_back()
        self.assertEqual((window.session.page, window.session.ticked), ("voices", {"haze"}))
        window.pick("invert")
        self.assertEqual(len(window.session.ticked), len(HEROES) - 2)

    def test_a_problem_leaves_only_quit(self):
        window = self.window(fakes.facts(game_dir=None, problems=["Deadlock was not found. Install it through Steam."]))
        self.assertIn("Deadlock was not found", texts(window.frames["welcome"]))
        window.root.update()
        self.assertFalse(window.next.winfo_manager())  # no Continue
        window.quit()
        self.assertEqual(self.runners, [])

    def test_a_failure_names_the_step_and_says_to_run_it_again(self):
        window = self.window(fail=True)
        for _ in range(4):
            window.go_next()
        self.finished(window)
        self.assertIn('"Voices" did not finish', window.headline.cget("text"))
        self.assertIn("Run this again", window.result.get("1.0", "end"))
        self.assertEqual(window.session.code, 1)

    def test_stopping_in_the_middle(self):
        window = self.window(hold=True)
        for _ in range(4):
            window.go_next()
        deadline = time.time() + 5
        while window.session.step_states["Voices"] != "running" and time.time() < deadline:
            window.root.update()
            time.sleep(0.01)
        states = window.session.step_states
        self.assertEqual((window.session.page, states["Speech engine"], states["Voices"]),
                         ("progress", "done", "running"))
        self.assertEqual(window.leave.cget("text"), "Stop")
        with mock.patch.object(gui.messagebox, "askyesno", lambda *a, **k: True):
            window.quit()
        self.finished(window)
        self.assertTrue(self.runners[0].stopped)
        self.assertIn("Stopped during", window.headline.cget("text"))

    def test_a_laptop_card_is_offered_one_voice(self):
        card = gpu.Card("amd", "AMD Radeon RX 7700S", 8176 * 2**20, 0, chip="gfx1102")
        window = self.window(fakes.facts(card=card))
        self.assertEqual(window.voices.get(), 1)
        window.root.update()
        self.assertTrue(window.next.winfo_manager())  # it can go on

    def test_heroes_and_voices_named_on_the_command_line_are_set(self):
        asked = mock.Mock(hero=["haze"], voices=4, game_hero=None, volume=None, no_autostart=False, no_addon=False, gpu=None)
        window = self.window(args=asked)
        self.assertEqual(window.session.ticked, {"haze"})
        self.assertEqual([line.voices for line in window.session.menu], [1, 6, 12, 4])
        self.assertEqual(window.read().voices, 4)

    def test_signs_are_spelt_out_where_the_font_has_none(self):
        window = self.window()
        window.plain = True
        self.assertEqual(window.sign("✓  Installed ›"), "ok  Installed >")
        window.plain = False
        self.assertEqual(window.sign("✓"), "✓")


if __name__ == "__main__":
    unittest.main()
