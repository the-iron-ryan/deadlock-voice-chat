"""The terminal wizard, driven without a terminal:  uv run python -m unittest discover -s tests"""
import unittest
from unittest import mock

from rich.console import Console
from textual.widgets import Button, Checkbox, Input, RadioButton, RadioSet, SelectionList, Static

import fakes
from deadlock_voice import gpu, wizard
from deadlock_voice.heroes import HEROES
from deadlock_voice.tui import Installer


def shown(app, name: str) -> str:
    """What a part of the screen says, as plain text on lines too long to wrap."""
    console = Console(width=400, color_system=None)
    with console.capture() as said:
        console.print(app.query_one(f"#{name}", Static).content)
    return said.getvalue() if hasattr(said, "getvalue") else said.get()


def chosen_voices(app) -> int:
    """The line of "voices kept loaded" that is switched on."""
    on = [line.voices for line, button in zip(app.menu, app.query_one("#tiers", RadioSet).query(RadioButton))
          if button.value]
    assert len(on) == 1, on
    return on[0]


async def forward(pilot) -> None:
    """Press Continue (or Install), once the page has settled: the button moves when its label changes."""
    await pilot.pause()
    await pilot.click("#next")
    await pilot.pause()


class Wizard(unittest.IsolatedAsyncioTestCase):
    def app(self, found=None, args=None, **runner):
        self.runners = []

        def make(arguments, voices):
            self.runners.append(fakes.FakeRunner(arguments, voices, **runner))
            return self.runners[-1]
        return Installer(found or fakes.facts(), args, make_runner=make)

    async def finished(self, pilot, app):
        for _ in range(200):
            await pilot.pause(0.02)
            if app.page == "done":
                return
        self.fail(f"still on the page {app.page!r}")

    async def test_as_it_opens_everything_is_chosen(self):
        app = self.app()
        async with app.run_test(size=(120, 40)) as pilot:
            self.assertEqual(app.page, "welcome")
            self.assertIn("NVIDIA GeForce RTX 4070, 12 GB", shown(app, "found"))
            self.assertFalse(app.query_one("#back", Button).display)
            await forward(pilot)
            self.assertEqual(app.page, "voices")
            heroes = app.query_one("#heroes", SelectionList)
            self.assertEqual(len(heroes.selected), len(HEROES) - 1)  # Sinclair's two voices are one line
            self.assertIn("14.8 GB to download", shown(app, "totals"))
            await forward(pilot)
            self.assertEqual(app.page, "settings")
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
            self.assertEqual(app.page, "review")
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
        self.assertEqual(self.runners[0].progress._voices, 2)

    async def test_the_recommended_line_is_passed_on_as_whatever_suits_the_card(self):
        app = self.app()
        async with app.run_test(size=(100, 30)) as pilot:
            for _ in range(4):
                await forward(pilot)
            await self.finished(pilot, app)
        arguments = self.runners[0].arguments
        self.assertEqual(arguments[arguments.index("--voices") + 1], "0")
        self.assertEqual((app.code, app.began), (0, True))

    async def test_back_keeps_what_was_chosen(self):
        app = self.app()
        async with app.run_test(size=(100, 30)) as pilot:
            await forward(pilot)
            await pilot.press("n")
            app.query_one("#heroes", SelectionList).select("haze")
            await forward(pilot)
            await pilot.press("escape")
            self.assertEqual(app.page, "voices")
            self.assertEqual(app.query_one("#heroes", SelectionList).selected, ["haze"])
            await pilot.press("i")
            self.assertEqual(len(app.query_one("#heroes", SelectionList).selected), len(HEROES) - 2)
            await pilot.press("a")
            self.assertEqual(len(app.ticked), len(HEROES) - 1)

    async def test_a_problem_leaves_only_quit(self):
        found = fakes.facts(game_dir=None, problems=["Deadlock was not found. Install it through Steam."])
        app = self.app(found)
        async with app.run_test(size=(100, 30)) as pilot:
            self.assertIn("Deadlock was not found", shown(app, "trouble"))
            self.assertFalse(app.query_one("#next", Button).display)
            await pilot.click("#quit")
        self.assertFalse(app.began)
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
        self.assertEqual(app.code, 1)

    async def test_stopping_in_the_middle(self):
        app = self.app(hold=True)
        async with app.run_test(size=(100, 30)) as pilot:
            for _ in range(4):
                await forward(pilot)
            await pilot.pause(0.2)
            self.assertEqual(app.page, "progress")
            self.assertEqual(str(app.query_one("#quit", Button).label), "Stop")
            self.assertEqual(app.state["Speech engine"], "done")
            self.assertEqual(app.state["Voices"], "running")
            await pilot.press("ctrl+q")
            await pilot.pause(0.1)
            if app.page == "progress":  # it asks first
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
            self.assertEqual(app.page, "review")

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
            self.assertEqual(app.ticked, {"haze"})
            self.assertEqual([line.voices for line in app.menu], [1, 6, 12, 4])
            self.assertEqual(app.choices.voices, 4)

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
            self.assertEqual((app.page, app.choices.voices), ("review", 1))


if __name__ == "__main__":
    unittest.main()
