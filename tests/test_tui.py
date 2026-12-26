"""The terminal wizard, driven without a terminal:  uv run python -m unittest discover -s tests"""
import unittest
from unittest import mock

from rich.console import Console
from textual.pilot import Pilot
from textual.widgets import Button, Checkbox, Input, RadioButton, RadioSet, SelectionList, Static

import fakes
from deadlock_voice import gpu, wizard
from deadlock_voice.heroes import HEROES
from deadlock_voice.tui import Installer


def shown(app: Installer, name: str) -> str:
    """What a part of the screen says, as plain text on lines too long to wrap."""
    console = Console(width=400, color_system=None)
    with console.capture() as said:
        console.print(app.query_one(f"#{name}", Static).content)
    return said.getvalue() if hasattr(said, "getvalue") else said.get()


def chosen_voices(app: Installer) -> int:
    """The line of "voices kept loaded" that is switched on."""
    on = [line.voices for line, button in zip(app.session.menu, app.query_one("#tiers", RadioSet).query(RadioButton))
          if button.value]
    assert len(on) == 1, on
    return on[0]


async def forward(pilot: Pilot) -> None:
    """Press Continue (or Install), once the page has settled: the button moves when its label changes,
    and for a fifth of a second after a press it takes no other (Textual's guard against double clicks)."""
    await pilot.pause()
    for _ in range(100):
        if not pilot.app.query_one("#next", Button).has_class("-active"):
            break
        await pilot.pause(0.01)
    await pilot.click("#next")
    await pilot.pause()


class Wizard(unittest.IsolatedAsyncioTestCase):
    def app(self, found=None, args=None, starts=(True, "Training 3 voices has started.\nProgress: status.txt"),
            **runner):
        self.runners, self.trained = [], []

        def make(arguments, voices):
            self.runners.append(fakes.FakeRunner(arguments, voices, **runner))
            return self.runners[-1]

        def start(heroes):  # never the real one: a test must not train
            self.trained.append(list(heroes))
            return starts
        return Installer(found or fakes.facts(), args, make_runner=make, start=start)

    async def finished(self, pilot, app):
        for _ in range(200):
            await pilot.pause(0.02)
            if app.session.page == "done":
                return
        self.fail(f"still on the page {app.session.page!r}")

    async def test_as_it_opens_everything_is_chosen(self):
        app = self.app()
        async with app.run_test(size=(120, 40)) as pilot:
            self.assertEqual(app.session.page, "welcome")
            self.assertIn("NVIDIA GeForce RTX 4070, 12 GB", shown(app, "found"))
            self.assertFalse(app.query_one("#back", Button).display)
            await forward(pilot)
            self.assertEqual(app.session.page, "voices")
            heroes = app.query_one("#heroes", SelectionList)
            self.assertEqual(len(heroes.selected), len(HEROES) - 1)  # Sinclair's two voices are one line
            self.assertIn("14.8 GB to download", shown(app, "totals"))
            await forward(pilot)
            self.assertEqual(app.session.page, "settings")
            self.assertEqual(chosen_voices(app), 6)  # a 12 GB card
            buttons = list(app.query_one("#tiers", RadioSet).query(RadioButton))
            self.assertEqual([button.has_class("-selected") for button in buttons], [False, True, False])  # highlighted too
            await pilot.press("down", "enter")
            self.assertEqual(chosen_voices(app), 12)
            self.assertIn("NVIDIA GeForce RTX 4070", shown(app, "suits"))

    async def test_two_heroes_one_voice_and_no_addon_reach_the_installer(self):
        app = self.app()
        async with app.run_test(size=(120, 40)) as pilot:
            await forward(pilot)
            await pilot.click("#none")
            self.assertIn("nothing to download", shown(app, "totals"))
            heroes = app.query_one("#heroes", SelectionList)
            heroes.select("haze")
            heroes.select("atlas")
            await pilot.pause()
            self.assertIn("2 of 44 ticked", shown(app, "totals"))
            self.assertIn("656 MB to download", shown(app, "totals"))
            await forward(pilot)
            await pilot.click(app.query_one("#tiers", RadioSet).query(RadioButton).first())  # 1 voice
            await pilot.pause()
            self.assertEqual(chosen_voices(app), 1)  # and the one that was on is off
            app.query_one("#volume", Input).value = "70"
            await forward(pilot)
            self.assertEqual(app.session.page, "review")
            plan = shown(app, "plan")
            self.assertIn("download 2, 656 MB", plan)
            self.assertIn("1, about 2.3 GB", plan)
            self.assertIn("70%", plan)
            self.assertEqual(str(app.query_one("#next", Button).label), "Install")
            app.query_one("#addon", Checkbox).value = False
            await pilot.pause()
            self.assertIn("not installed", shown(app, "plan"))
            await forward(pilot)
            await self.finished(pilot, app)
            self.assertIn("Installed.", shown(app, "result"))
            self.assertIn("Voices: 2 (Abrams, Haze)", shown(app, "result"))
        arguments = self.runners[0].arguments
        self.assertEqual(arguments[arguments.index("--voices") + 1], "1")
        self.assertEqual(sorted(arguments[at + 1] for at, word in enumerate(arguments) if word == "--hero"),
                         ["atlas", "haze"])
        self.assertEqual(arguments[arguments.index("--volume") + 1], "70")
        self.assertIn("--no-addon", arguments)
        self.assertEqual(self.runners[0].progress.voices, 2)

    async def test_training_the_voices_here_is_warned_about_and_started_from_the_last_page(self):
        app = self.app()
        async with app.run_test(size=(120, 40)) as pilot:
            await forward(pilot)
            sources = list(app.query_one("#source", RadioSet).query(RadioButton))
            self.assertEqual([button.value for button in sources], [True, False])  # downloading, unless chosen
            self.assertIn("Tick the heroes", shown(app, "lead"))
            await pilot.click("#source-train")
            await pilot.pause()
            self.assertEqual([button.value for button in sources], [False, True])
            warning = shown(app, "lead")
            for expected in ("takes a long time", "about 34 hours for the 45 ticked", "large graphics card",
                             "16 GB of video memory or more", "This card has 12 GB"):
                self.assertIn(expected, warning)
            heroes = app.query_one("#heroes", SelectionList)
            self.assertIn("to train", str(heroes.get_option_at_index(0).prompt))
            self.assertIn("45 to train, about 34 hours", shown(app, "totals"))
            self.assertNotIn("download", shown(app, "totals"))
            await pilot.click("#none")
            heroes.select("haze")
            heroes.select("magician")  # Sinclair: two voices
            await pilot.pause()
            self.assertIn("3 to train, about 2 hours", shown(app, "totals"))
            self.assertIn("about 2 hours for the 3 ticked", shown(app, "lead"))  # the warning counts along
            await forward(pilot)
            await forward(pilot)
            plan = shown(app, "plan")
            self.assertIn("none downloaded: 3 to train on this PC, about 2 hours", plan)
            self.assertIn("16 GB of video memory or more", plan)
            self.assertFalse(app.query_one("#train", Button).display)  # only at the end
            await forward(pilot)
            await self.finished(pilot, app)
            self.assertIn("3 voices are still to be trained", shown(app, "result"))
            self.assertNotIn("Start Deadlock", shown(app, "result"))
            button = app.query_one("#train", Button)
            self.assertTrue(button.display)
            self.assertEqual(self.trained, [])  # nothing trains unless the button is pressed
            await pilot.click("#train")
            await pilot.pause()
            self.assertEqual([sorted(heroes) for heroes in self.trained], [["haze", "magician", "magician_savannah"]])
            self.assertIn("Training 3 voices has started.", shown(app, "result"))
            self.assertFalse(button.display)  # once is enough
        arguments = self.runners[0].arguments
        self.assertIn("--train", arguments)
        self.assertNotIn("--download", arguments)
        self.assertEqual(self.runners[0].progress.voices, 1)  # none is downloaded: nothing to count

    async def test_downloading_stays_the_default_and_offers_no_training(self):
        app = self.app()
        async with app.run_test(size=(100, 30)) as pilot:
            await forward(pilot)
            await pilot.press("t")  # the key: to training ...
            await pilot.pause()
            self.assertTrue(app.session.choices.train)
            await pilot.press("t")  # ... and back
            await pilot.pause()
            self.assertFalse(app.session.choices.train)
            self.assertIn("14.8 GB to download", shown(app, "totals"))
            self.assertIn("328 MB", str(app.query_one("#heroes", SelectionList).get_option_at_index(0).prompt))
            for _ in range(3):
                await forward(pilot)
            await self.finished(pilot, app)
            self.assertFalse(app.query_one("#train", Button).display)
            self.assertIn("Start Deadlock", shown(app, "result"))
        self.assertIn("--download", self.runners[0].arguments)
        self.assertEqual(self.trained, [])

    async def test_training_that_cannot_start_says_why_and_can_be_tried_again(self):
        app = self.app(fakes.facts(saved_train=True), starts=(False, "Deadlock is running. Close the game"))
        async with app.run_test(size=(120, 40)) as pilot:
            await forward(pilot)
            self.assertTrue(app.session.choices.train)  # as chosen the time before
            self.assertIn("takes a long time", shown(app, "lead"))
            for _ in range(3):
                await forward(pilot)
            await self.finished(pilot, app)
            await pilot.click("#train")
            await pilot.pause()
            self.assertIn("The training was not started", shown(app, "result"))
            self.assertIn("Close the game", shown(app, "result"))
            self.assertTrue(app.query_one("#train", Button).display)
            self.assertEqual(len(self.trained), 1)

    async def test_a_failed_installation_offers_no_training(self):
        app = self.app(fakes.facts(saved_train=True), fail=True)
        async with app.run_test(size=(120, 40)) as pilot:
            for _ in range(4):
                await forward(pilot)
            await self.finished(pilot, app)
            self.assertFalse(app.query_one("#train", Button).display)

    async def test_the_recommended_line_is_passed_on_as_whatever_suits_the_card(self):
        app = self.app()
        async with app.run_test(size=(100, 30)) as pilot:
            for _ in range(4):
                await forward(pilot)
            await self.finished(pilot, app)
        arguments = self.runners[0].arguments
        self.assertEqual(arguments[arguments.index("--voices") + 1], "0")
        self.assertEqual((app.session.code, app.session.began), (0, True))

    async def test_back_keeps_what_was_chosen(self):
        app = self.app()
        async with app.run_test(size=(100, 30)) as pilot:
            await forward(pilot)
            await pilot.press("n")
            app.query_one("#heroes", SelectionList).select("haze")
            await forward(pilot)
            await pilot.press("escape")
            self.assertEqual(app.session.page, "voices")
            self.assertEqual(app.query_one("#heroes", SelectionList).selected, ["haze"])
            await pilot.press("i")
            self.assertEqual(len(app.query_one("#heroes", SelectionList).selected), len(HEROES) - 2)
            await pilot.press("a")
            self.assertEqual(len(app.session.ticked), len(HEROES) - 1)

    async def test_a_problem_leaves_only_quit(self):
        found = fakes.facts(game_dir=None, problems=["Deadlock was not found. Install it through Steam."])
        app = self.app(found)
        async with app.run_test(size=(100, 30)) as pilot:
            self.assertIn("Deadlock was not found", shown(app, "trouble"))
            self.assertFalse(app.query_one("#next", Button).display)
            await pilot.click("#quit")
        self.assertFalse(app.session.began)
        self.assertEqual(self.runners, [])

    async def test_a_failure_names_the_step_and_says_to_run_it_again(self):
        app = self.app(fail=True)
        async with app.run_test(size=(100, 30)) as pilot:
            for _ in range(4):
                await forward(pilot)
            await self.finished(pilot, app)
            said = shown(app, "result")
            self.assertIn('"Voices" failed', said)
            self.assertIn("Run this again", said)
        self.assertEqual(app.session.code, 1)

    async def test_stopping_in_the_middle(self):
        app = self.app(hold=True)
        async with app.run_test(size=(100, 30)) as pilot:
            for _ in range(4):
                await forward(pilot)
            await pilot.pause(0.2)
            self.assertEqual(app.session.page, "progress")
            self.assertEqual(str(app.query_one("#quit", Button).label), "Stop")
            self.assertEqual(app.session.step_states["Speech engine"], "done")
            self.assertEqual(app.session.step_states["Voices"], "running")
            await pilot.press("ctrl+q")
            await pilot.pause(0.1)
            if app.session.page == "progress":  # it asks first
                await pilot.press("y")
            await self.finished(pilot, app)
            self.assertIn("Stopped", shown(app, "result"))
        self.assertTrue(self.runners[0].stopped)

    async def test_a_small_terminal_shows_the_name_in_letters(self):
        app = self.app()
        async with app.run_test(size=(80, 24)) as pilot:
            self.assertIn("DEADLOCK VOICE CHAT", shown(app, "logo"))
            for _ in range(3):
                await forward(pilot)
            self.assertEqual(app.session.page, "review")

    async def test_a_large_terminal_shows_the_logo(self):
        app = self.app()
        async with app.run_test(size=(120, 40)):
            self.assertIn("▀", shown(app, "logo"))

    async def test_the_volume_is_said_to_be_in_the_game_too(self):
        app = self.app()
        async with app.run_test(size=(120, 40)) as pilot:
            await forward(pilot)
            await forward(pilot)
            self.assertIn(wizard.VOLUME_HELP, [str(hint.content) for hint in app.query(".hint")])

    async def test_heroes_and_voices_named_on_the_command_line_are_set(self):
        asked = mock.Mock(hero=["haze"], voices=4, game_hero=None, volume=None, no_autostart=False, no_addon=False, gpu=None)
        app = self.app(args=asked)
        async with app.run_test(size=(120, 40)):
            self.assertEqual(app.session.ticked, {"haze"})
            self.assertEqual([line.voices for line in app.session.menu], [1, 6, 12, 4])
            self.assertEqual(app.session.choices.voices, 4)

    async def test_a_laptop_card_is_offered_one_voice(self):
        card = gpu.Card("amd", "AMD Radeon RX 7700S", 8176 * 2**20, 0, chip="gfx1102")
        app = self.app(fakes.facts(card=card))
        async with app.run_test(size=(120, 40)) as pilot:
            self.assertTrue(app.query_one("#next", Button).display)
            await forward(pilot)
            await forward(pilot)
            self.assertEqual(chosen_voices(app), 1)
            self.assertIn("AMD Radeon RX 7700S, 8 GB", shown(app, "suits"))
            await forward(pilot)
            self.assertEqual((app.session.page, app.session.choices.voices), ("review", 1))


if __name__ == "__main__":
    unittest.main()
