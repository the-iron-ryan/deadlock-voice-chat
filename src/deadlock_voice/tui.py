"""The installer as a full-screen wizard in the terminal.

`uv run dlv-install` opens it when it is run in a terminal (install.py). The
pages and everything they offer come from wizard.py, which the window (gui.py)
shows as well, and the installation itself is the plain installer run
underneath: this file only draws.

    Welcome > Voices > Settings > Review > Installing > Done
"""

from __future__ import annotations

from typing import Callable

from rich.table import Table
from rich.text import Text
from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.theme import Theme
from textual.widgets import (Button, Checkbox, Collapsible, ContentSwitcher, Footer, Input, Label, ProgressBar,
                             RadioButton, RadioSet, RichLog, Select, SelectionList, Static, Switch)
from textual.widgets.selection_list import Selection

from . import addon, logo
from .heroes import HEROES
from .install import STEPS
from .wizard import (LOG, RECOMMENDED, SLIDER, SOURCES, START_TRAINING, TITLE, VOICES_HELP, VOICES_LEAD, VOLUME_HELP,
                     Choices, Done, Facts, Line, Now, Runner, Step, command, found, hero_rows, heroes_of, row_note,
                     start_training, summary, ticked_at_first, to_train, train_warning, training_offer, voices_menu,
                     voices_totals)

PAGES = ("welcome", "voices", "settings", "review", "progress", "done")
_NAMES = {"welcome": "Welcome", "voices": "Voices", "settings": "Settings", "review": "Review",
          "progress": "Installing", "done": "Done"}

# The logo's own colours.
CREAM, BLUE, PALE, NAVY, CARD = "#F0DEBF", "#2F6FB5", "#9BC2EE", "#173F73", "#333333"
THEME = Theme(name="deadlock", primary=BLUE, secondary=PALE, accent=CREAM, foreground="#E6E0D4",
              background="#1E1E1E", surface="#2A2A2A", panel=CARD, success="#8DBF6A", warning="#E3B04B",
              error="#E0655A", dark=True)

_MARK = {"waiting": ("·", "dim"), "running": ("▶", f"bold {PALE}"), "done": ("✓", "#8DBF6A"),
         "failed": ("✗", "bold #E0655A")}


class Installer(App[int]):
    """Returns how the installation ended: 0 for done, anything else for failed, stopped or never begun."""

    TITLE = TITLE
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    Screen { layout: vertical; }
    #top { height: 1; background: $panel; color: $accent; padding: 0 2; text-style: bold; }
    #pages { height: 1fr; }
    #pages > * { padding: 1 2 0 2; height: 1fr; }
    #logo { width: 100%; height: auto; content-align: center middle; text-align: center; margin-bottom: 1; }
    #found { height: auto; margin: 0 2; }
    #trouble { height: auto; margin: 1 2 0 2; }
    .lead { height: auto; margin-bottom: 1; }
    #source { height: auto; margin-bottom: 1; }
    .dim { color: $text-muted; }
    #heroes { height: 1fr; border: round $primary; }
    #pick { height: 3; margin-top: 0; }
    #pick Button { margin-right: 1; min-width: 12; }
    #totals { height: 3; margin: 0 0 0 1; width: 1fr; content-align: left middle; }
    #tiers { height: auto; border: round $primary; width: 100%; }
    #suits { height: auto; margin: 0 0 1 1; }
    #more { margin-top: 1; height: auto; }
    .option { height: 3; }
    .option Label { width: 34; padding: 1 0 0 0; }
    .option Select { width: 36; }
    .option Input { width: 12; }
    .hint { color: $text-muted; height: auto; margin: 0 0 1 0; }
    #plan { height: auto; }
    #warning { height: auto; border: round $warning; padding: 0 1; margin-top: 1; color: $text-muted; }
    #steps { height: auto; }
    #bar { margin: 1 0 0 0; height: 1; width: 100%; }
    #bar Bar { width: 1fr; }
    #bar PercentageStatus { width: 6; }
    #heroes > .selection-list--button { color: $surface; background: $panel; }
    #heroes > .selection-list--button-highlighted { color: $primary; background: $panel; }
    #heroes > .selection-list--button-selected { color: $success; background: $panel; text-style: bold; }
    #heroes > .selection-list--button-selected-highlighted { color: $success; background: $panel; text-style: bold; }
    #now { height: 1; color: $text-muted; }
    #log { height: 1fr; border: round $panel; margin-top: 1; }
    #result { height: auto; }
    #nav { height: 3; padding: 0 2; align: right middle; dock: bottom; margin-bottom: 1; }
    #nav Button { margin-left: 2; min-width: 14; }
    """
    BINDINGS = [
        Binding("ctrl+q", "leave", "Quit", priority=True),
        Binding("escape", "back", "Back"),
        Binding("a", "pick('all')", "All"),
        Binding("n", "pick('none')", "None"),
        Binding("i", "pick('invert')", "Invert"),
        Binding("t", "source", "Download or train"),
    ]

    def __init__(self, facts: Facts, args=None, make_runner: Callable[[list[str], int], Runner] | None = None,
                 start: Callable[[list[str]], tuple[bool, str]] = start_training):
        super().__init__()
        self.facts = facts
        self.rows = hero_rows(facts)
        self.ticked = ticked_at_first(facts, self.rows)
        if args is not None and args.hero:  # asked for on the command line
            self.ticked = {row.key for row in self.rows if "all" in args.hero or set(row.heroes) & set(args.hero)}
        self.choices = Choices.at_first(facts, args)
        self.menu, _ = voices_menu(facts)
        if self.choices.voices not in [line.voices for line in self.menu]:  # --voices N, off the menu
            self.facts.saved = {**facts.saved, "voices": self.choices.voices}
            self.menu, _ = voices_menu(self.facts)
        self.make_runner = make_runner or (lambda arguments, voices: Runner(arguments, voices))
        self.runner: Runner | None = None
        self.page = "welcome"
        self.state = dict.fromkeys(STEPS, "waiting")
        self.began = False  # the installation was started, so something may have changed
        self.code: int | None = None
        self.start = start
        self.training: list[str] = []  # the voices left to train, once the rest is installed
        self.training_said = ""  # what starting the training came to, if it was started

    # ------------------------------------------------------------ the pages

    def compose(self) -> ComposeResult:
        yield Static(id="top")
        with ContentSwitcher(initial="welcome", id="pages"):
            with VerticalScroll(id="welcome"):
                yield Static(id="logo")
                yield Static(id="found")
                yield Static(id="trouble")
            with Vertical(id="voices"):
                with RadioSet(id="source", compact=True):  # with its buttons from the start, as below
                    for key, label, hint in SOURCES:
                        yield RadioButton(Text.assemble((label, "bold"), (f"  ({hint})", "dim")),
                                          value=(key == "train") == self.choices.train, id=f"source-{key}")
                yield Static(id="lead", classes="lead")
                yield SelectionList[str](id="heroes")
                with Horizontal(id="pick"):
                    yield Button("All", id="all")
                    yield Button("None", id="none")
                    yield Button("Invert", id="invert")
                    yield Static(id="totals")
            with VerticalScroll(id="settings"):
                yield Static("How many heroes' voices to keep loaded on your graphics card, "
                             "and the video memory they take", classes="lead")
                with RadioSet(id="tiers"):  # with its buttons from the start, or it does not know which is on
                    for line in self.menu:
                        yield RadioButton(Text.assemble(
                            ("★ " if line.recommended else "  ", CREAM), (line.label.ljust(26), "bold"),
                            (line.cards.ljust(24), "dim"), (line.memory, "dim")),
                            value=line.voices == self.choices.voices)
                yield Static(id="suits")
                yield Static(VOICES_HELP, classes="dim")
                with Collapsible(title="More options", id="more"):
                    with Horizontal(classes="option"):
                        yield Label("A player whose hero is unknown")
                        yield Select([("is not spoken", "")] + [(f"speaks as {entry['name']}", hero)
                                                               for hero, entry in sorted(
                                                                   HEROES.items(), key=lambda item: item[1]["name"])],
                                     allow_blank=False, value=self.choices.game_hero or "", id="unknown")
                    with Horizontal(classes="option"):
                        yield Label("Volume, 0 to 100")
                        yield Input(str(self.choices.volume if self.choices.volume is not None
                                        else self.facts.volume), type="integer", max_length=3, id="volume")
                    yield Static(VOLUME_HELP, classes="hint")
                    with Horizontal(classes="option"):
                        yield Label("Start the voices with the game")
                        yield Switch(self.choices.autostart, disabled=not self.facts.can_autostart, id="autostart")
            with VerticalScroll(id="review"):
                yield Static(id="plan")
                yield Checkbox("Put the add-on into the game's folder, so that the game's chat is spoken",
                               self.choices.addon, id="addon")
                yield Static(addon.WARNING, id="warning", markup=False)
            with Vertical(id="progress"):
                yield Static(id="steps")
                yield ProgressBar(total=100, show_eta=False, id="bar")
                yield Static(id="now", markup=False)
                yield RichLog(id="log", max_lines=3000, wrap=True, min_width=20)
            with VerticalScroll(id="done"):
                yield Static(id="result")
        with Horizontal(id="nav"):
            yield Button("Quit", id="quit")
            yield Button("Back", id="back")
            yield Button(START_TRAINING, variant="success", id="train")
            yield Button("Continue", variant="primary", id="next")
        yield Footer()

    def on_mount(self) -> None:
        self.register_theme(THEME)
        self.theme = "deadlock"
        self.query_one("#heroes", SelectionList).add_options(
            [Selection(self._row(row), row.key, row.key in self.ticked) for row in self.rows])
        self._source()
        card = self.facts.card
        self.query_one("#suits", Static).update(
            Text.assemble(("★ ", CREAM), f"{RECOMMENDED.capitalize()}: {found(self.facts)[1][1]}") if card
            and any(line.recommended for line in self.menu) else "")
        self.query_one("#found", Static).update(self._found())
        self.query_one("#trouble", Static).update(self._trouble())
        self._draw_logo()
        self._show("welcome")

    def on_resize(self) -> None:
        self._draw_logo()

    def _draw_logo(self) -> None:
        # What is left of the screen once the table under it and the bars around it have their lines.
        room = self.size.height - 9 - len(found(self.facts)) - 2 * len(self.facts.problems + self.facts.notes)
        picture = logo.drawn(self.size.width - 4, room)
        self.query_one("#logo", Static).update(
            picture if picture is not None else Text(TITLE.upper(), style=f"bold {CREAM}", justify="center"))

    def _found(self) -> Table:
        table = Table.grid(padding=(0, 3))
        table.add_column(style="dim", no_wrap=True)
        table.add_column()
        for what, value in found(self.facts):
            table.add_row(what, value)
        return table

    def _trouble(self) -> Text:
        text = Text()
        for problem in self.facts.problems:
            text.append("✗ ", "bold #E0655A").append(problem + "\n")
        for note in self.facts.notes:
            text.append("! ", "bold #E3B04B").append(note + "\n")
        if self.facts.problems:
            text.append("\nThe installation cannot go on until this is put right.", "bold")
        return text

    # ------------------------------------------------------- moving about

    def _show(self, page: str) -> None:
        self.page = page
        self.query_one("#pages", ContentSwitcher).current = page
        at = PAGES.index(page)
        self.query_one("#top", Static).update(
            f"{TITLE}  ·  " + "  ›  ".join(f"[b]{_NAMES[name]}[/b]" if name == page else f"[dim]{_NAMES[name]}[/dim]"
                                           for name in PAGES))
        back, forward, leave = (self.query_one(f"#{name}", Button) for name in ("back", "next", "quit"))
        back.display = page in ("voices", "settings", "review")
        leave.display = page != "done"
        leave.label = "Stop" if page == "progress" else "Quit"
        forward.display = page != "progress" and not (page == "welcome" and self.facts.problems)
        forward.label = {"review": "Install", "done": "Close"}.get(page, "Continue")
        self.query_one("#train", Button).display = page == "done" and bool(self.training) and not self.training_said
        if page == "voices":
            self._totals()
            self.query_one("#heroes").focus()
        elif page == "settings":
            tiers = self.query_one("#tiers", RadioSet)
            if tiers.pressed_index >= 0:  # the highlight starts on the chosen line, not on the first
                tiers._selected = tiers.pressed_index
            tiers.focus()
        elif page == "review":
            self._plan()
            forward.focus()
        elif forward.display:
            forward.focus()
        self.refresh_bindings()
        del at

    def check_action(self, action: str, parameters: tuple) -> bool | None:
        if action in ("pick", "source"):
            return self.page == "voices"
        if action == "back":
            return self.page in ("voices", "settings", "review")
        return True

    @on(Button.Pressed, "#next")
    def forward(self) -> None:
        if self.page == "done":
            self.exit(self.code if self.code is not None else 1)
        elif self.page == "review":
            self._install()
        else:
            if self.page == "settings":
                self._read_settings()
            self._show(PAGES[PAGES.index(self.page) + 1])

    @on(Button.Pressed, "#back")
    def action_back(self) -> None:
        if self.page in ("voices", "settings", "review"):
            if self.page == "settings":
                self._read_settings()
            self._show(PAGES[PAGES.index(self.page) - 1])

    @on(Button.Pressed, "#quit")
    def action_leave(self) -> None:
        if self.page == "progress" and self.runner is not None:
            self.query_one("#now", Static).update("Stopping ...")
            self.runner.stop()  # the Done that follows shows the last page
        else:
            self.exit(self.code if self.code is not None else 1)

    # -------------------------------------------------------------- voices

    @on(Button.Pressed, "#all")
    def _all(self) -> None:
        self.action_pick("all")

    @on(Button.Pressed, "#none")
    def _none(self) -> None:
        self.action_pick("none")

    @on(Button.Pressed, "#invert")
    def _invert(self) -> None:
        self.action_pick("invert")

    def action_pick(self, which: str) -> None:
        heroes = self.query_one("#heroes", SelectionList)
        {"all": heroes.select_all, "none": heroes.deselect_all, "invert": heroes.toggle_all}[which]()

    @on(SelectionList.SelectedChanged, "#heroes")
    def _ticked(self) -> None:
        self.ticked = set(self.query_one("#heroes", SelectionList).selected)
        self._totals()

    def _row(self, row) -> Text:
        wide = max(len(each.name) for each in self.rows) + 3
        return Text.assemble(row.name.ljust(wide), (row_note(row, self.choices.train), "dim"))

    def action_source(self) -> None:
        """Download the voices, or train them here: the other of the two."""
        self.query_one("#source-download" if self.choices.train else "#source-train", RadioButton).value = True

    @on(RadioSet.Changed, "#source")
    def _source(self, event: RadioSet.Changed | None = None) -> None:
        if event is not None:
            self.choices.train = event.pressed.id == "source-train"
        heroes = self.query_one("#heroes", SelectionList)
        for index, row in enumerate(self.rows):  # "to train" where it said how much to download
            heroes.replace_option_prompt_at_index(index, self._row(row))
        self._totals()

    def _totals(self) -> None:
        ticked, kept = voices_totals(self.facts, self.rows, self.ticked, self.choices.train)
        count, _, rest = ticked.partition("   ")
        text = Text.assemble((count, "bold"), f"   {rest}")
        if kept:
            text.append(f"   {kept}", "#E3B04B")
        self.query_one("#totals", Static).update(text)
        # The warning counts what is ticked, so it is written again with every tick.
        self.query_one("#lead", Static).update(
            Text.assemble(("! ", "bold #E3B04B"), (train_warning(
                self.facts, len(to_train(self.facts, self.rows, self.ticked))), "#E3B04B"))
            if self.choices.train else VOICES_LEAD)

    # ------------------------------------------------------------ settings

    def _read_settings(self) -> None:
        pressed = self.query_one("#tiers", RadioSet).pressed_index
        if pressed >= 0:
            self.choices.voices = self.menu[pressed].voices
        self.choices.game_hero = self.query_one("#unknown", Select).value or None
        typed = self.query_one("#volume", Input).value.strip()
        volume = max(0, min(100, int(typed))) if typed.lstrip("-").isdigit() else self.facts.volume
        self.choices.volume = volume if volume != self.facts.volume else None
        self.choices.autostart = self.query_one("#autostart", Switch).value

    # -------------------------------------------------------------- review

    @on(Checkbox.Changed, "#addon")
    def _plan(self) -> None:
        self.choices.addon = self.query_one("#addon", Checkbox).value
        self.choices.heroes = heroes_of(self.rows, self.ticked)
        planned = summary(self.facts, self.rows, self.ticked, self.choices)
        table = Table.grid(padding=(0, 3))
        table.add_column(style="dim", no_wrap=True)
        table.add_column()
        for what, how in planned.lines:
            table.add_row(what, Text(how, style="bold #E0655A" if what == "Disk space" and planned.short else ""))
        if planned.short:
            table.add_row("", Text("That is more than the disk has free: untick some voices, or make room first.",
                                   style="#E0655A"))
        self.query_one("#plan", Static).update(table)

    # ---------------------------------------------------------- installing

    def _install(self) -> None:
        self.began = True
        self.training = to_train(self.facts, self.rows, self.ticked) if self.choices.train else []
        self.runner = self.make_runner(command(self.choices), 0 if self.choices.train else sum(
            1 for row in self.rows if row.key in self.ticked and row.size))
        self._show("progress")
        self._steps()
        self.run_worker(self._follow, thread=True, exclusive=True, name="install")

    def _follow(self) -> None:
        for event in self.runner.events():
            self.call_from_thread(self._happened, event)

    def _happened(self, event) -> None:
        log = self.query_one("#log", RichLog)
        if isinstance(event, Step):
            for index, step in enumerate(STEPS):
                self.state[step] = "done" if index < event.index else "running" if index == event.index else "waiting"
            self._steps()
            log.write(Text(f"\n{event.title}", style=f"bold {PALE}"))
        elif isinstance(event, Line):
            log.write(Text(event.text))
            self.query_one("#now", Static).update("")
        elif isinstance(event, Now):
            self.query_one("#now", Static).update(event.text)
        elif isinstance(event, Done):
            self._ended(event.code)
            return
        self.query_one("#bar", ProgressBar).update(progress=100 * self.runner.progress.fraction)

    def _steps(self) -> None:
        text = Text()
        for step in STEPS:
            mark, style = _MARK[self.state[step]]
            text.append(f" {mark}  ", style).append(step + "\n", "" if self.state[step] != "waiting" else "dim")
        self.query_one("#steps", Static).update(text[:-1])

    def _ended(self, code: int) -> None:
        self.code = code
        runner, text = self.runner, Text()
        if code == 0:
            text.append("✓ Installed.\n\n", "bold #8DBF6A")
            for line in runner.progress.report:
                text.append(line + "\n")
            if self.training:
                text.append("\n! ", "bold #E3B04B").append(training_offer(len(self.training)) + "\n\n", "bold")
            else:
                text.append("\nStart Deadlock: typed chat is now spoken in the voice of the hero whose player "
                            "typed it.\n", "bold")
            text.append(f"How loud is set in the game, under {SLIDER}.\n")
            text.append("After a Deadlock update, or to change anything here, run this again.", "dim")
        else:
            self.training = []
            text.append("✗ Stopped " if runner.stopped else "✗ It did not finish: ", "bold #E0655A")
            text.append(f"during \"{runner.failed_step}\".\n\n" if runner.stopped
                        else f"\"{runner.failed_step}\" failed.\n\n", "bold")
            for line in list(runner.progress.last)[-14:]:
                text.append(line + "\n", "dim")
            text.append(f"\nEverything it printed is in {LOG}.\n")
            text.append("Run this again when the cause is dealt with: finished steps are skipped and "
                        "downloads carry on where they stopped.", "bold")
        self.query_one("#result", Static).update(text)
        self._show("done")
        if self.training:
            self.query_one("#train", Button).focus()

    @on(Button.Pressed, "#train")
    def _train(self) -> None:
        """Start training the voices that were left to train, and say what came of it."""
        started, said = self.start(self.training)
        text = Text()
        if started:
            self.training_said = said
            first, _, rest = said.partition("\n")
            text.append("✓ ", "bold #8DBF6A").append(first + "\n\n", "bold").append(rest)
        else:  # the game is running, say: the button stays, for when that is put right
            text.append("✗ The training was not started.\n\n", "bold #E0655A").append(said + "\n\n")
            text.append(training_offer(len(self.training)), "dim")
        self.query_one("#result", Static).update(text)
        self._show("done")


def run(args) -> int:
    """Open the wizard; returns how it ended, for the program to end the same way."""
    print("Looking at this PC ...", flush=True)
    facts = Facts.gather(args.gpu)
    app = Installer(facts, args)
    code = app.run()
    if not app.began:
        print("Closed before installing: nothing was changed.")
        return 1
    runner = app.runner
    if app.code == 0:
        print("\n".join(runner.progress.report))
        if app.training_said:
            print(f"\nInstalled. {app.training_said}")
        elif app.training:
            print(f"\nInstalled. {training_offer(len(app.training))}")
        else:
            print(f"\nInstalled. Start Deadlock; the volume is under {SLIDER} in the game.")
    else:
        print("\n".join(list(runner.progress.last)[-14:]))
        print(f"\n{'Stopped' if runner.stopped else 'It did not finish'}: \"{runner.failed_step}\". "
              f"The whole output is in {LOG}. Run it again to carry on.")
    return 1 if code is None else code
