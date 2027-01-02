"""The installer as a full-screen wizard in the terminal.

`uv run dlv-install` opens it when it is run in a terminal (install.py). The
pages, what they offer and where each button leads come from wizard.py, whose
`Session` the window (gui.py) holds as well, and the installation itself is
the plain installer run underneath: this file only draws.

    Welcome > Voices > Settings > Review > Installing > Done
"""

from __future__ import annotations

import argparse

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
from .install import STEPS
from .paths import TEMPLATES_DIR
from .wizard import (ADDON_TICK, DISK_SHORT, LOG, LOG_HELP, LOUDNESS_HELP, PAGE_NAMES, PAGES, PALETTE, PLAY_NOW,
                     PROBLEMS_STOP, SLIDER, SOURCES, START_TRAINING, STEP_MARKS, STOPPING, TAIL_LINES, TIERS_LEAD, TITLE,
                     VOICES_HELP, VOLUME_HELP, Done, Event, Facts, HeroRow, Line, Now, Outcome, Page, RunnerFactory,
                     Session, Step, StepState, TrainingStarter, found, start_training, training_offer,
                     unknown_hero_choices)

THEME: Theme = Theme(name="deadlock", primary=PALETTE.blue, secondary=PALETTE.pale, accent=PALETTE.cream,
                     foreground=PALETTE.text, background=PALETTE.back, surface=PALETTE.panel, panel=PALETTE.card,
                     success=PALETTE.good, warning=PALETTE.warn, error=PALETTE.bad, dark=True)

# How the signs in front of a line are drawn, and each step's sign by how far the step is.
GOOD_SIGN: str = f"bold {PALETTE.good}"
WARN_SIGN: str = f"bold {PALETTE.warn}"
BAD_SIGN: str = f"bold {PALETTE.bad}"
STEP_STYLES: dict[StepState, str] = {"waiting": "dim", "running": f"bold {PALETTE.pale}", "done": PALETTE.good}

# On the last page these are followed by the next sentence at once, with no empty line between.
RUN_ON: tuple[str, ...] = (PLAY_NOW, LOUDNESS_HELP, LOG_HELP)


def two_columns(rows: list[tuple[str, str | Text]]) -> Table:
    """Lay out (what, value) rows as a table with a dim first column."""
    table = Table.grid(padding=(0, 3))
    table.add_column(style="dim", no_wrap=True)
    table.add_column()
    for what, value in rows:
        table.add_row(what, value)
    return table


class Installer(App[int]):
    """The wizard, which returns how the installation ended: 0 for done, anything else for failed, stopped or never begun.

    Parameters
    ----------
    facts : Facts
        What was found on this PC.
    args : argparse.Namespace | None
        The installer's command line, whose choices go on top of last time's.
    make_runner : RunnerFactory | None
        What makes the runner of the installation; a test passes one that only replays it.
    start : TrainingStarter
        What starts the training at the end.
    """

    TITLE = TITLE
    ENABLE_COMMAND_PALETTE = False
    CSS_PATH = TEMPLATES_DIR / "installer.tcss"
    BINDINGS = [
        Binding("ctrl+q", "leave", "Quit", priority=True),
        Binding("escape", "back", "Back"),
        Binding("a", "pick('all')", "All"),
        Binding("n", "pick('none')", "None"),
        Binding("i", "pick('invert')", "Invert"),
        Binding("t", "source", "Download or train"),
    ]

    def __init__(self, facts: Facts, args: argparse.Namespace | None = None,
                 make_runner: RunnerFactory | None = None, start: TrainingStarter = start_training) -> None:
        super().__init__()
        self.session = Session(facts, args, make_runner, start)

    # The pages.

    def compose(self) -> ComposeResult:
        """Lay out every page, the row of buttons under them and the line of pages above."""
        session = self.session
        yield Static(id="top")
        with ContentSwitcher(initial="welcome", id="pages"):
            with VerticalScroll(id="welcome"):
                yield Static(id="logo")
                yield Static(id="found")
                yield Static(id="trouble")
            with Vertical(id="voices"):
                # A RadioSet is made with its buttons, or it does not know which one is on.
                with RadioSet(id="source", compact=True):
                    for key, label, hint in SOURCES:
                        yield RadioButton(Text.assemble((label, "bold"), (f"  ({hint})", "dim")),
                                          value=(key == "train") == session.choices.train, id=f"source-{key}")
                yield Static(id="lead", classes="lead")
                yield SelectionList[str](id="heroes")
                with Horizontal(id="pick"):
                    yield Button("All", id="all")
                    yield Button("None", id="none")
                    yield Button("Invert", id="invert")
                    yield Static(id="totals")
            with VerticalScroll(id="settings"):
                yield Static(TIERS_LEAD, classes="lead")
                with RadioSet(id="tiers"):
                    for line in session.menu:
                        yield RadioButton(Text.assemble(
                            ("★ " if line.recommended else "  ", PALETTE.cream), (line.label.ljust(26), "bold"),
                            (line.cards.ljust(24), "dim"), (line.memory, "dim")),
                            value=line.quality == session.choices.quality)
                yield Static(id="suits")
                yield Static(VOICES_HELP, classes="dim")
                with Collapsible(title="More options", id="more"):
                    with Horizontal(classes="option"):
                        yield Label("A player whose hero is unknown")
                        yield Select(unknown_hero_choices(), allow_blank=False,
                                     value=session.choices.game_hero or "", id="unknown")
                    with Horizontal(classes="option"):
                        yield Label("Volume, 0 to 100")
                        yield Input(str(session.shown_volume), type="integer", max_length=3, id="volume")
                    yield Static(VOLUME_HELP, classes="hint")
                    with Horizontal(classes="option"):
                        yield Label("Start the voices with the game")
                        yield Switch(session.choices.autostart, disabled=not session.facts.can_autostart,
                                     id="autostart")
            with VerticalScroll(id="review"):
                yield Static(id="plan")
                yield Checkbox(ADDON_TICK, session.choices.addon, id="addon")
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
        """Fill in what does not change from page to page, and show the first page."""
        session = self.session
        self.register_theme(THEME)
        self.theme = "deadlock"
        self.query_one("#heroes", SelectionList).add_options(
            [Selection(self.row_prompt(row), row.key, row.key in session.ticked) for row in session.rows])
        self.source_changed()
        note = session.recommended_note
        self.query_one("#suits", Static).update(Text.assemble(("★ ", PALETTE.cream), note) if note else "")
        self.query_one("#found", Static).update(two_columns(found(session.facts)))
        self.query_one("#trouble", Static).update(self.trouble_text())
        self.draw_logo()
        self.show_page("welcome")

    def on_resize(self) -> None:
        """Draw the logo again in the size that now fits."""
        self.draw_logo()

    def draw_logo(self) -> None:
        """Draw the logo as large as the welcome page has room for, or the mod's name in letters."""
        facts = self.session.facts
        # What is left of the screen once the table under it and the bars around it have their lines.
        room = self.size.height - 9 - len(found(facts)) - 2 * len(facts.problems + facts.notes)
        picture = logo.drawn(self.size.width - 4, room)
        self.query_one("#logo", Static).update(
            picture if picture is not None else Text(TITLE.upper(), style=f"bold {PALETTE.cream}", justify="center"))

    def trouble_text(self) -> Text:
        """Give what stops the installation and what is only worth knowing, each under its sign."""
        facts, text = self.session.facts, Text()
        for problem in facts.problems:
            text.append("✗ ", BAD_SIGN).append(problem + "\n")
        for note in facts.notes:
            text.append("! ", WARN_SIGN).append(note + "\n")
        if facts.problems:
            text.append(f"\n{PROBLEMS_STOP}", "bold")
        return text

    # Moving about.

    def show_page(self, page: Page) -> None:
        """Turn to a page: the page itself, the line of pages above it and the buttons it has."""
        session = self.session
        session.page = page
        self.query_one("#pages", ContentSwitcher).current = page
        self.query_one("#top", Static).update(f"{TITLE}  ·  " + "  ›  ".join(
            f"[b]{PAGE_NAMES[name]}[/b]" if name == page else f"[dim]{PAGE_NAMES[name]}[/dim]" for name in PAGES))
        back, forward, leave = (self.query_one(f"#{name}", Button) for name in ("back", "next", "quit"))
        back.display = session.can_go_back
        leave.display = session.can_leave
        leave.label = session.leave_label
        forward.display = session.can_go_on
        forward.label = session.next_label
        self.query_one("#train", Button).display = session.offers_training
        if page == "voices":
            self.draw_totals()
            self.query_one("#heroes").focus()
        elif page == "settings":
            tiers = self.query_one("#tiers", RadioSet)
            if tiers.pressed_index >= 0:  # the highlight starts on the chosen line, not on the first
                tiers._selected = tiers.pressed_index
            tiers.focus()
        elif page == "review":
            self.draw_plan()
            forward.focus()
        elif forward.display:
            forward.focus()
        self.refresh_bindings()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Offer each key only on the pages where it does something."""
        if action in ("pick", "source"):
            return self.session.page == "voices"
        if action == "back":
            return self.session.can_go_back
        return True

    @on(Button.Pressed, "#next")
    def forward(self) -> None:
        """Go on: to the next page, into the installation, or out of the wizard."""
        session = self.session
        if session.page == "done":
            self.exit(session.exit_code)
        elif session.page == "review":
            self.begin_install()
        else:
            if session.page == "settings":
                self.read_settings()
            self.show_page(session.next_page)

    @on(Button.Pressed, "#back")
    def action_back(self) -> None:
        """Go back a page, where there is one to go back to."""
        session = self.session
        if session.can_go_back:
            if session.page == "settings":
                self.read_settings()
            self.show_page(session.previous_page)

    @on(Button.Pressed, "#quit")
    def action_leave(self) -> None:
        """Stop the installation if it is running, and leave the wizard if it is not."""
        session = self.session
        if session.page == "progress" and session.runner is not None:
            self.query_one("#now", Static).update(STOPPING)
            session.runner.stop()  # the Done that follows shows the last page
        else:
            self.exit(session.exit_code)

    # Voices.

    @on(Button.Pressed, "#all,#none,#invert")
    def pick_pressed(self, event: Button.Pressed) -> None:
        """Tick as the pressed button says, which is named as `action_pick` names them."""
        self.action_pick(event.button.id)

    def action_pick(self, which: str) -> None:
        """Tick every hero ("all"), none of them ("none"), or the ones that were not ticked ("invert")."""
        heroes = self.query_one("#heroes", SelectionList)
        {"all": heroes.select_all, "none": heroes.deselect_all, "invert": heroes.toggle_all}[which]()

    @on(SelectionList.SelectedChanged, "#heroes")
    def rows_ticked(self) -> None:
        """Take in what is ticked now."""
        self.session.ticked = set(self.query_one("#heroes", SelectionList).selected)
        self.draw_totals()

    def row_prompt(self, row: HeroRow) -> Text:
        """Give a line of the checklist: the hero's name, and in a column beside it what ticking it does."""
        wide = max(len(each.name) for each in self.session.rows) + 3
        return Text.assemble(row.name.ljust(wide), (self.session.row_note(row), "dim"))

    def action_source(self) -> None:
        """Switch to the other of the two: downloading the voices, or training them here."""
        self.query_one("#source-download" if self.session.choices.train else "#source-train", RadioButton).value = True

    @on(RadioSet.Changed, "#source")
    def source_changed(self, event: RadioSet.Changed | None = None) -> None:
        """Take in whether the voices are downloaded or trained, and write the checklist to suit."""
        session = self.session
        if event is not None:
            session.choices.train = event.pressed.id == "source-train"
        heroes = self.query_one("#heroes", SelectionList)
        for index, row in enumerate(session.rows):  # "to train" where it said how much to download
            heroes.replace_option_prompt_at_index(index, self.row_prompt(row))
        self.draw_totals()

    def draw_totals(self) -> None:
        """Write the line under the checklist and the text over it, both of which count what is ticked."""
        session = self.session
        ticked, kept = session.voices_totals()
        count, _, rest = ticked.partition("   ")
        text = Text.assemble((count, "bold"), f"   {rest}")
        if kept:
            text.append(f"   {kept}", PALETTE.warn)
        self.query_one("#totals", Static).update(text)
        lead = session.voices_lead
        self.query_one("#lead", Static).update(
            Text.assemble(("! ", WARN_SIGN), (lead, PALETTE.warn)) if session.choices.train else lead)

    # Settings.

    def read_settings(self) -> None:
        """Take in the settings page as it stands; a volume that is no number leaves the volume as it is."""
        session = self.session
        pressed = self.query_one("#tiers", RadioSet).pressed_index
        if pressed >= 0:
            session.choices.quality = session.menu[pressed].quality
        session.choices.game_hero = self.query_one("#unknown", Select).value or None
        typed = self.query_one("#volume", Input).value.strip()
        session.choose_volume(int(typed) if typed.lstrip("-").isdigit() else session.facts.volume)
        session.choices.autostart = self.query_one("#autostart", Switch).value

    # Review.

    @on(Checkbox.Changed, "#addon")
    def draw_plan(self) -> None:
        """Write what pressing Install does, with or without the add-on as its box is ticked."""
        self.session.choices.addon = self.query_one("#addon", Checkbox).value
        planned = self.session.plan()
        rows: list[tuple[str, str | Text]] = [
            (what, Text(how, style=BAD_SIGN if what == "Disk space" and planned.short else ""))
            for what, how in planned.lines]
        if planned.short:
            rows.append(("", Text(DISK_SHORT, style=PALETTE.bad)))
        self.query_one("#plan", Static).update(two_columns(rows))

    # Installing.

    def begin_install(self) -> None:
        """Start the installation, and follow it from a thread of its own."""
        self.session.begin()
        self.show_page("progress")
        self.draw_steps()
        self.run_worker(self.follow_runner, thread=True, exclusive=True, name="install")

    def follow_runner(self) -> None:
        """Hand each thing the installation reports over to the screen's own thread."""
        for event in self.session.runner.events():
            self.call_from_thread(self.happened, event)

    def happened(self, event: Event | Done) -> None:
        """Show one thing the installation reported: a step begun, a line, or its end."""
        log = self.query_one("#log", RichLog)
        if isinstance(event, Step):
            self.session.step_began(event)
            self.draw_steps()
            log.write(Text(f"\n{event.title}", style=f"bold {PALETTE.pale}"))
        elif isinstance(event, Line):
            log.write(Text(event.text))
            self.query_one("#now", Static).update("")
        elif isinstance(event, Now):
            self.query_one("#now", Static).update(event.text)
        elif isinstance(event, Done):
            self.ended(event.code)
            return
        self.query_one("#bar", ProgressBar).update(progress=100 * self.session.runner.progress.fraction)

    def draw_steps(self) -> None:
        """Write the list of steps, each with the sign of how far it is."""
        text = Text()
        for step in STEPS:
            state = self.session.step_states[step]
            text.append(f" {STEP_MARKS[state][0]}  ", STEP_STYLES[state])
            text.append(step + "\n", "" if state != "waiting" else "dim")
        self.query_one("#steps", Static).update(text[:-1])

    def ended(self, code: int) -> None:
        """Show the last page, which says how the installation ended."""
        outcome = self.session.ended(code)
        runner = self.session.runner
        if outcome.ok:
            headline = Text("✓ Installed.", GOOD_SIGN)
        elif runner.stopped:
            headline = Text.assemble(("✗ Stopped ", BAD_SIGN), (f"during \"{runner.failed_step}\".", "bold"))
        else:
            headline = Text.assemble(("✗ It did not finish: ", BAD_SIGN), (f"\"{runner.failed_step}\" failed.", "bold"))
        self.show_outcome(outcome, headline)
        if self.session.training:
            self.query_one("#train", Button).focus()

    @on(Button.Pressed, "#train")
    def train_pressed(self) -> None:
        """Start training the voices that were left to train, and say what came of it."""
        outcome = self.session.start_training()
        # Where it started, the first thing it said is the headline.
        self.show_outcome(outcome, None if outcome.ok else Text(f"✗ {outcome.headline}.", BAD_SIGN))

    def show_outcome(self, outcome: Outcome, headline: Text | None) -> None:
        """Write the last page and turn to it.

        Parameters
        ----------
        headline : Text | None
            What stands over the paragraphs; None where the first paragraph
            is itself the headline, and takes the sign of success.
        """
        text = Text()
        if headline is None:
            text.append("✓ ", GOOD_SIGN)
        else:
            text.append_text(headline).append("\n\n")
        for at, (words, emphasis) in enumerate(outcome.paragraphs):
            if emphasis == "warn":
                text.append("! ", WARN_SIGN)
            text.append(words, "bold" if emphasis == "warn" else emphasis)
            if at < len(outcome.paragraphs) - 1:
                text.append(("\n" if words else "") + ("" if words in RUN_ON else "\n"))
        self.query_one("#result", Static).update(text)
        self.show_page("done")


def run(args: argparse.Namespace) -> int:
    """Open the wizard, and say in the terminal it leaves behind how the installation went.

    Returns
    -------
    int
        How it ended, for the program to end the same way.
    """
    print("Looking at this PC ...", flush=True)
    app = Installer(Facts.gather(args.gpu), args)
    code = app.run()
    session = app.session
    if not session.began:
        print("Closed before installing: nothing was changed.")
        return 1
    runner = session.runner
    if session.code == 0:
        print("\n".join(runner.progress.report))
        if session.training_said:
            print(f"\nInstalled. {session.training_said}")
        elif session.training:
            print(f"\nInstalled. {training_offer(len(session.training))}")
        else:
            print(f"\nInstalled. Start Deadlock; the volume is under {SLIDER} in the game.")
    else:
        print("\n".join(list(runner.progress.last)[-TAIL_LINES:]))
        print(f"\n{'Stopped' if runner.stopped else 'It did not finish'}: \"{runner.failed_step}\". "
              f"The whole output is in {LOG}. Run it again to carry on.")
    return 1 if code is None else code
