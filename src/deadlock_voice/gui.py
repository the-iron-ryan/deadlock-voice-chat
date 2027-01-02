"""The installer in a window: the same pages as the terminal wizard, for people who never open one.

`uv run dlv-install --gui` opens it, and so does DeadlockVoiceChatSetup.exe on
Windows once it has fetched the mod (launcher/setup.c). It is made with
tkinter, which comes with Python, so nothing more is downloaded for it. The
pages, what they offer and where each button leads come from wizard.py, whose
`Session` the terminal wizard (tui.py) holds as well, and the installation is
the plain installer run underneath: this file only draws.

    Welcome > Voices > Settings > Review > Installing > Done
"""

from __future__ import annotations

import argparse
import ctypes
import os
import queue
import threading
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import font, messagebox, ttk

from . import addon
from .install import STEPS
from .paths import IMAGES_DIR, LOGS_DIR
from .system import WINDOWS
from .wizard import (ADDON_TICK, DISK_SHORT, PAGE_NAMES, PAGES, PALETTE, PLAY_NOW, PROBLEMS_STOP, SOURCES,
                     START_TRAINING, STEP_MARKS, STOPPING, TIERS_LEAD, TITLE, VOICES_HELP, VOICES_LEAD, VOLUME_HELP,
                     Choices, Done, Event, Facts, Line, Now, Outcome, Page, RunnerFactory, Session, Step,
                     TrainingStarter, found, start_training, unknown_hero_choices)

# Where it is written down that the window could not be shown, since there may be no terminal to say it in.
WINDOW_LOG: Path = LOGS_DIR / "install-window.log"

# The signs the pages use, spelt in plain letters for a font that has none of them.
PLAIN_SIGNS: dict[str, str] = {"·": ".", "▶": ">", "✓": "ok", "✗": "x", "★": "*", "›": ">", "—": "-"}
# What is written on blue: the main button, a chosen line, the tick in a box.
ON_BLUE: str = "white"

# Sizes are in pixels of an unscaled screen (96 to the inch) and grow with the screen's scaling.
WINDOW_SIZE: tuple[int, int] = (880, 760)
SMALLEST_WINDOW: tuple[int, int] = (760, 560)
CHECKLIST_COLUMNS: int = 3
# How often the window looks at what the installation has reported, in milliseconds.
POLL_MS: int = 40

Font = tuple[str, int] | tuple[str, int, str]
Piece = str | tuple[str, str]  # text to write into a block, alone or with the tag that styles it


class Window:
    """The wizard's window, which `run()` shows.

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

    def __init__(self, facts: Facts, args: argparse.Namespace | None = None,
                 make_runner: RunnerFactory | None = None, start: TrainingStarter = start_training) -> None:
        self.session = session = Session(facts, args, make_runner, start)
        self.events: queue.Queue[Event | Done] = queue.Queue()

        if WINDOWS:  # or Windows stretches the window itself on a scaled screen, and blurs it
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except (AttributeError, OSError):
                pass
        self.root = root = tk.Tk(className="deadlock-voice-chat")
        root.withdraw()
        self.scale: float = max(1.0, root.winfo_fpixels("1i") / 96)  # how far the screen is scaled up
        on_x11 = root.tk.call("tk", "windowingsystem") == "x11"
        # Python as uv ships it for Linux has a Tk with one plain font and none of the signs used here.
        self.plain: bool = on_x11 and len(font.families(root)) < 3
        if on_x11:
            root.attributes("-type", "dialog")  # a tiling desktop then leaves it its own size
        root.title(self.sign(f"{TITLE} — Install"))
        root.configure(background=PALETTE.back)
        # Tk shows a picture only for as long as Python keeps hold of it.
        self.pictures: dict[str, tk.PhotoImage] = {name: tk.PhotoImage(master=root, file=str(IMAGES_DIR / (
            f"{name}@2x.png" if self.scale >= 1.75 and name != "icon" else f"{name}.png")))
            for name in ("logo", "logo-small", "icon")}
        root.iconphoto(True, self.pictures["icon"])
        self.apply_style()

        self.ticks: dict[str, tk.BooleanVar] = {row.key: tk.BooleanVar(root, row.key in session.ticked)
                                                for row in session.rows}
        self.quality = tk.StringVar(root, session.choices.quality)
        self.unknown = tk.StringVar(root)
        self.volume = tk.IntVar(root, session.shown_volume)
        self.autostart = tk.BooleanVar(root, session.choices.autostart)
        self.addon = tk.BooleanVar(root, session.choices.addon)
        self.source = tk.StringVar(root, "train" if session.choices.train else "download")

        self.top = ttk.Frame(root, style="Card.TFrame")
        self.small_logo = ttk.Label(self.top, image=self.pictures["logo-small"], style="Card.TLabel")
        self.crumbs = ttk.Frame(self.top, style="Card.TFrame")
        self.crumbs.pack(side="right", padx=self.px(20), pady=self.px(10))
        self.crumb: dict[Page, ttk.Label] = {}
        for at, name in enumerate(PAGES):
            if at:
                ttk.Label(self.crumbs, text=self.sign("›"), style="CardDim.TLabel").pack(side="left", padx=self.px(8))
            self.crumb[name] = ttk.Label(self.crumbs, text=PAGE_NAMES[name], style="CardDim.TLabel")
            self.crumb[name].pack(side="left")
        nav = ttk.Frame(root)
        nav.pack(side="bottom", fill="x", padx=self.px(20), pady=self.px(14))
        self.next = ttk.Button(nav, text="Continue", style="Go.TButton", command=self.go_next)
        self.next.pack(side="right")
        self.train = ttk.Button(nav, text=START_TRAINING, style="Go.TButton", command=self.start_training)
        self.back = ttk.Button(nav, text="Back", command=self.go_back)
        self.back.pack(side="right", padx=self.px(10))
        self.leave = ttk.Button(nav, text="Quit", command=self.quit)
        self.leave.pack(side="left")
        self.top.pack(side="top", fill="x")
        self.body = ttk.Frame(root)
        self.body.pack(side="top", fill="both", expand=True, padx=self.px(24), pady=(self.px(14), 0))
        self.frames: dict[Page, ttk.Frame] = {name: ttk.Frame(self.body) for name in PAGES}
        for name in PAGES:
            getattr(self, f"build_{name}")(self.frames[name])

        width, height = self.px(WINDOW_SIZE[0]), min(self.px(WINDOW_SIZE[1]), root.winfo_screenheight() - self.px(90))
        root.geometry(f"{width}x{height}+{max(0, (root.winfo_screenwidth() - width) // 2)}"
                      f"+{max(0, (root.winfo_screenheight() - height) // 3)}")
        root.minsize(self.px(SMALLEST_WINDOW[0]), self.px(SMALLEST_WINDOW[1]))
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.bind("<Return>", lambda _: self.next.invoke() if self.next.winfo_ismapped() else None)
        self.show("welcome")

    def px(self, size: float) -> int:
        """Give a size in pixels of this screen, scaled up as the screen is."""
        return int(size * self.scale)

    def sign(self, text: str) -> str:
        """Give `text` with its signs spelt in plain letters where the font cannot draw them."""
        if self.plain:
            for sign, spelt in PLAIN_SIGNS.items():
                text = text.replace(sign, spelt)
        return text

    # The look.

    def apply_style(self) -> None:
        """Give every kind of widget the palette's colours, and the checklist its own tick boxes."""
        style = ttk.Style(self.root)
        style.theme_use("clam")
        family = "Segoe UI" if WINDOWS else "TkDefaultFont"
        self.font: Font = (family, 10)
        self.bold: Font = (family, 10, "bold")
        self.big: Font = (family, 15, "bold")
        self.mono: Font = ("Consolas" if WINDOWS else "TkFixedFont", 9)
        back, panel, card, edge = PALETTE.back, PALETTE.panel, PALETTE.card, PALETTE.edge
        text, dim, cream, blue = PALETTE.text, PALETTE.dim, PALETTE.cream, PALETTE.blue
        style.configure(".", background=back, foreground=text, font=self.font, bordercolor=edge, darkcolor=back,
                        lightcolor=back, troughcolor=panel, fieldbackground=panel, focuscolor=blue,
                        selectbackground=blue, selectforeground=ON_BLUE, insertcolor=text)
        for name, behind in (("TFrame", back), ("Card.TFrame", card), ("Panel.TFrame", panel)):
            style.configure(name, background=behind)
        style.configure("TLabel", background=back, foreground=text)
        for name, colour, behind in (
                ("Dim.TLabel", dim, back), ("Card.TLabel", text, card), ("Head.TLabel", cream, back),
                ("Star.TLabel", cream, back), ("Bad.TLabel", PALETTE.bad, back), ("Warn.TLabel", PALETTE.warn, back),
                ("Good.TLabel", PALETTE.good, back), ("PanelDim.TLabel", dim, panel), ("Panel.TLabel", text, panel),
                ("CardDim.TLabel", dim, card), ("CardHere.TLabel", cream, card)):
            style.configure(name, foreground=colour, background=behind)
        style.configure("Head.TLabel", font=self.big)
        style.configure("CardHere.TLabel", font=self.bold)
        style.configure("TButton", background=card, foreground=text, padding=(self.px(18), self.px(8)), borderwidth=1,
                        relief="flat")
        style.map("TButton", background=[("disabled", panel), ("active", edge)], foreground=[("disabled", dim)])
        style.configure("Go.TButton", background=blue, foreground=ON_BLUE, font=self.bold)
        style.map("Go.TButton", background=[("disabled", panel), ("active", PALETTE.blue_active)],
                  foreground=[("disabled", dim)])
        self.tick_images = self.tick_boxes(self.px(16))
        style.element_create("Dlv.tick", "image", self.tick_images[0], ("selected", self.tick_images[1]))
        style.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
            ("Dlv.tick", {"side": "left", "sticky": ""}),
            ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                ("Checkbutton.label", {"sticky": "nswe"})]})]})])
        for name in ("TCheckbutton", "TRadiobutton"):
            style.configure(name, background=back, foreground=text, indicatorbackground=panel,
                            indicatorforeground=ON_BLUE, indicatorsize=self.px(14), padding=self.px(3),
                            upperbordercolor=edge, lowerbordercolor=edge)
            style.map(name, background=[("active", back)], foreground=[("disabled", dim)],
                      indicatorbackground=[("selected", blue), ("active", card)])
            style.configure(f"Panel.{name}", background=panel)
            style.map(f"Panel.{name}", background=[("active", panel)])
        style.configure("Horizontal.TProgressbar", background=blue, troughcolor=panel, bordercolor=panel,
                        lightcolor=blue, darkcolor=blue, thickness=self.px(12))
        style.configure("TCombobox", fieldbackground=panel, background=card, foreground=text, arrowcolor=text,
                        selectbackground=panel, selectforeground=text, padding=self.px(4))
        style.map("TCombobox", fieldbackground=[("readonly", panel)], foreground=[("readonly", text)])
        style.configure("Horizontal.TScale", background=back, troughcolor=panel)
        style.configure("Vertical.TScrollbar", background=card, troughcolor=panel, arrowcolor=text, bordercolor=panel)
        style.map("Vertical.TScrollbar", background=[("active", edge)])
        for option, value in (("background", panel), ("foreground", text), ("selectBackground", blue),
                              ("selectForeground", ON_BLUE)):
            self.root.option_add(f"*TCombobox*Listbox.{option}", value)

    def tick_boxes(self, size: int) -> tuple[tk.PhotoImage, tk.PhotoImage]:
        """Draw the checklist's box, empty and ticked: the theme's own draws a cross, which reads as "no"."""
        boxes = []
        for ticked in (False, True):
            box = tk.PhotoImage(master=self.root, width=size + self.px(6), height=size)  # room before the name
            box.put(PALETTE.blue if ticked else PALETTE.edge, to=(0, 0, size, size))
            box.put(PALETTE.blue if ticked else PALETTE.panel, to=(1, 1, size - 1, size - 1))
            if ticked:
                thick = max(2, round(size / 7))
                for (x0, y0), (x1, y1) in (((0.20, 0.50), (0.40, 0.70)), ((0.40, 0.70), (0.76, 0.26))):
                    steps = size * 2
                    for step in range(steps + 1):
                        x = round((x0 + (x1 - x0) * step / steps) * size)
                        y = round((y0 + (y1 - y0) * step / steps) * size)
                        box.put(ON_BLUE, to=(x, y, x + thick, y + thick))
            boxes.append(box)
        return boxes[0], boxes[1]

    def text_block(self, parent: tk.Misc, lines: int = 8, mono: bool = False) -> tk.Text:
        """Make a block of text that can be scrolled and copied from, and not typed in.

        Returns
        -------
        tk.Text
            The block; its `master` is the frame, with the scroll bar, that is to be packed.
        """
        frame = ttk.Frame(parent)
        letters = self.mono if mono else self.font
        text = tk.Text(frame, height=lines, wrap="word", borderwidth=0, highlightthickness=1,
                       highlightbackground=PALETTE.edge, highlightcolor=PALETTE.edge, background=PALETTE.panel,
                       foreground=PALETTE.text, font=letters, padx=self.px(10), pady=self.px(8), state="disabled")
        bar = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        for name, colour in (("dim", PALETTE.dim), ("good", PALETTE.good), ("bad", PALETTE.bad),
                             ("warn", PALETTE.warn), ("step", PALETTE.pale)):
            text.tag_configure(name, foreground=colour)
        for name in ("bold", "good", "bad", "step"):
            text.tag_configure(name, font=letters[:2] + ("bold",))
        return text

    @staticmethod
    def write(text: tk.Text, *pieces: Piece, clear: bool = False) -> None:
        """Add to a block of text, or with `clear` write it anew from its top."""
        text.configure(state="normal")
        if clear:
            text.delete("1.0", "end")
        for piece in pieces:
            text.insert("end", *((piece,) if isinstance(piece, str) else piece))
        text.configure(state="disabled")
        text.see("end" if not clear else "1.0")

    def table(self, parent: tk.Misc, rows: list[tuple[str, str]], bad: str = "") -> ttk.Frame:
        """Lay out (what, value) rows in two columns; the value of the row named `bad` is written as trouble."""
        frame = ttk.Frame(parent)
        for at, (what, value) in enumerate(rows):
            ttk.Label(frame, text=what, style="Dim.TLabel").grid(row=at, column=0, sticky="nw", padx=(0, self.px(24)),
                                                                pady=self.px(2))
            ttk.Label(frame, text=value, wraplength=self.px(600), justify="left",
                      style="Bad.TLabel" if what == bad else "TLabel").grid(row=at, column=1, sticky="nw",
                                                                            pady=self.px(2))
        return frame

    # The pages, each built once.

    def build_welcome(self, page: ttk.Frame) -> None:
        """Build the first page: the logo, what was found here, and what is in the way."""
        facts = self.session.facts
        ttk.Label(page, image=self.pictures["logo"]).pack(pady=(0, self.px(14)))
        self.table(page, found(facts)).pack(anchor="w", padx=self.px(8))
        for style, mark, texts in (("Bad.TLabel", "✗", facts.problems), ("Warn.TLabel", "!", facts.notes)):
            for text in texts:
                ttk.Label(page, text=self.sign(f"{mark}  {text}"), style=style, wraplength=self.px(800),
                          justify="left").pack(anchor="w", padx=self.px(8), pady=(self.px(10), 0))
        if facts.problems:
            ttk.Label(page, text=PROBLEMS_STOP, font=self.bold).pack(anchor="w", padx=self.px(8), pady=self.px(12))

    def build_voices(self, page: ttk.Frame) -> None:
        """Build the checklist of heroes, with the choice over it of downloading their voices or training them."""
        rows = self.session.rows
        ttk.Label(page, text="Voices", style="Head.TLabel").pack(anchor="w")
        sources = ttk.Frame(page)
        sources.pack(anchor="w", pady=(self.px(4), 0))
        for at, (key, label, hint) in enumerate(SOURCES):
            ttk.Radiobutton(sources, text=label, variable=self.source, value=key, command=self.count_voices).grid(
                row=at, column=0, sticky="w")
            ttk.Label(sources, text=hint, style="Dim.TLabel").grid(row=at, column=1, sticky="w", padx=self.px(12))
        self.lead = ttk.Label(page, wraplength=self.px(820), justify="left", style="Dim.TLabel", text=VOICES_LEAD)
        self.lead.pack(anchor="w", pady=(self.px(6), self.px(8)))
        below = ttk.Frame(page)
        below.pack(side="bottom", fill="x", pady=(self.px(8), 0))
        for label, which in (("All", "all"), ("None", "none"), ("Invert", "invert")):
            ttk.Button(below, text=label, command=lambda which=which: self.pick(which)).pack(
                side="left", padx=(0, self.px(8)))
        self.totals = ttk.Label(below)
        self.totals.pack(side="left", padx=self.px(10))
        self.kept = ttk.Label(page, style="Warn.TLabel")
        self.kept.pack(side="bottom", anchor="w", pady=(self.px(6), 0))

        holder = ttk.Frame(page, style="Panel.TFrame")
        holder.pack(fill="both", expand=True)
        canvas = tk.Canvas(holder, background=PALETTE.panel, highlightthickness=1, highlightbackground=PALETTE.edge,
                           borderwidth=0)
        bar = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas, style="Panel.TFrame")
        window = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        inner.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))
        tall = -(-len(rows) // CHECKLIST_COLUMNS)
        self.notes: dict[str, ttk.Label] = {}
        for at, row in enumerate(rows):  # down each column, so the names read in order
            cell = ttk.Frame(inner, style="Panel.TFrame")
            cell.grid(row=at % tall, column=at // tall, sticky="w", padx=(self.px(12), self.px(4)), pady=self.px(1))
            ttk.Checkbutton(cell, text=row.name, variable=self.ticks[row.key], style="Panel.TCheckbutton",
                            command=self.count_voices).pack(side="left")
            self.notes[row.key] = ttk.Label(cell, text=row.note, style="PanelDim.TLabel")
            self.notes[row.key].pack(side="left", padx=(self.px(4), 0))
        for column in range(CHECKLIST_COLUMNS):
            inner.columnconfigure(column, weight=1, uniform="heroes")

        def wheel(event: tk.Event) -> None:
            if self.session.page == "voices" and canvas.bbox("all")[3] > canvas.winfo_height():
                canvas.yview_scroll(-1 if (event.delta > 0 or event.num == 4) else 1, "units")
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind_all(sequence, wheel, add="+")

    def build_settings(self, page: ttk.Frame) -> None:
        """Build the menu of the quality the voices are held in, and the smaller options under it."""
        session = self.session
        ttk.Label(page, text="Voice quality", style="Head.TLabel").pack(anchor="w")
        ttk.Label(page, style="Dim.TLabel", text=f"{TIERS_LEAD}.").pack(anchor="w", pady=(self.px(2), self.px(10)))
        tiers = ttk.Frame(page)
        tiers.pack(anchor="w", fill="x")
        for at, line in enumerate(session.menu):
            ttk.Label(tiers, text=self.sign("★") if line.recommended else "", style="Star.TLabel", width=2).grid(
                row=at, column=0, sticky="w")
            ttk.Radiobutton(tiers, text=line.label, variable=self.quality, value=line.quality).grid(
                row=at, column=1, sticky="w", pady=self.px(2))
            ttk.Label(tiers, text=line.cards, style="Dim.TLabel").grid(row=at, column=2, sticky="w", padx=self.px(24))
            ttk.Label(tiers, text=f"{line.memory} of video memory", style="Dim.TLabel").grid(
                row=at, column=3, sticky="w")
        if session.recommended_note:
            ttk.Label(page, text=self.sign(f"★  {session.recommended_note}"), style="Star.TLabel").pack(
                anchor="w", pady=(self.px(8), 0))
        ttk.Label(page, text=VOICES_HELP, style="Dim.TLabel", wraplength=self.px(820), justify="left").pack(
            anchor="w", pady=(self.px(10), self.px(22)))

        ttk.Label(page, text="More options", style="Head.TLabel").pack(anchor="w", pady=(0, self.px(8)))
        more = ttk.Frame(page)
        more.pack(anchor="w", fill="x")
        self.spoken: dict[str, str] = dict(unknown_hero_choices())
        self.unknown.set(next(label for label, hero in self.spoken.items()
                              if hero == (session.choices.game_hero or "")))
        ttk.Label(more, text="A player whose hero is unknown").grid(row=0, column=0, sticky="w", pady=self.px(6))
        ttk.Combobox(more, textvariable=self.unknown, values=list(self.spoken), state="readonly", width=32).grid(
            row=0, column=1, sticky="w", padx=self.px(24))
        ttk.Label(more, text="Volume").grid(row=1, column=0, sticky="w", pady=self.px(6))
        loud = ttk.Frame(more)
        loud.grid(row=1, column=1, sticky="w", padx=self.px(24))
        shown = ttk.Label(loud, text=f"{self.volume.get()}%", width=5)
        ttk.Scale(loud, from_=0, to=100, variable=self.volume, length=self.px(240),
                  command=lambda value: (self.volume.set(round(float(value))),
                                         shown.configure(text=f"{self.volume.get()}%"))).pack(side="left")
        shown.pack(side="left", padx=self.px(10))
        ttk.Label(more, text=VOLUME_HELP, style="Dim.TLabel").grid(row=2, column=1, sticky="w", padx=self.px(24),
                                                                    pady=(0, self.px(8)))
        ttk.Label(more, text="Start the voices with the game").grid(row=3, column=0, sticky="w", pady=self.px(6))
        ttk.Checkbutton(more, variable=self.autostart,
                        state="normal" if session.facts.can_autostart else "disabled").grid(
            row=3, column=1, sticky="w", padx=self.px(21))

    def build_review(self, page: ttk.Frame) -> None:
        """Build the page that says what installing does, with the add-on's tick and its warning."""
        ttk.Label(page, text="Review", style="Head.TLabel").pack(anchor="w", pady=(0, self.px(8)))
        self.plan = ttk.Frame(page)
        self.plan.pack(anchor="w", fill="x")
        ttk.Checkbutton(page, text=ADDON_TICK, variable=self.addon, command=self.draw_plan).pack(
            anchor="w", pady=(self.px(14), self.px(6)))
        warning = self.text_block(page, lines=11)
        self.write(warning, (addon.WARNING, "dim"), clear=True)
        warning.master.pack(fill="both", expand=True)

    def build_progress(self, page: ttk.Frame) -> None:
        """Build the page shown while it installs: the steps, the bar, and the installer's output."""
        ttk.Label(page, text="Installing", style="Head.TLabel").pack(anchor="w", pady=(0, self.px(8)))
        steps = ttk.Frame(page)
        steps.pack(anchor="w")
        self.marks: dict[str, tuple[ttk.Label, ttk.Label]] = {}
        for at, step in enumerate(STEPS):
            mark = ttk.Label(steps, text=self.sign(STEP_MARKS["waiting"][0]), width=3, style="Dim.TLabel",
                             font=self.bold)
            name = ttk.Label(steps, text=step, style="Dim.TLabel")
            mark.grid(row=at, column=0, sticky="w")
            name.grid(row=at, column=1, sticky="w", pady=self.px(1))
            self.marks[step] = (mark, name)
        self.bar = ttk.Progressbar(page, maximum=100, mode="determinate")
        self.bar.pack(fill="x", pady=(self.px(12), self.px(4)))
        self.now = ttk.Label(page, style="Dim.TLabel", font=self.mono)
        self.now.pack(anchor="w")
        self.log = self.text_block(page, lines=10, mono=True)
        self.log.master.pack(fill="both", expand=True, pady=(self.px(6), 0))

    def build_done(self, page: ttk.Frame) -> None:
        """Build the last page: a headline, and room for what it has to say."""
        self.headline = ttk.Label(page, style="Head.TLabel")
        self.headline.pack(anchor="w", pady=(0, self.px(8)))
        self.result = self.text_block(page, lines=18)
        self.result.master.pack(fill="both", expand=True)

    # Moving about.

    def show(self, page: Page) -> None:
        """Turn to a page: the page itself, its place in the line of pages, and the buttons it has."""
        session = self.session
        self.frames[session.page].pack_forget()
        session.page = page
        self.frames[page].pack(fill="both", expand=True)
        if page == "welcome":
            self.small_logo.pack_forget()
        else:
            self.small_logo.pack(side="left", padx=self.px(16), pady=self.px(8))
        for name, label in self.crumb.items():
            label.configure(style="CardHere.TLabel" if name == page else "CardDim.TLabel")
        if session.can_go_back:
            self.back.pack(side="right", padx=self.px(10))
        else:
            self.back.pack_forget()
        self.leave.configure(text=session.leave_label)
        if not session.can_leave:
            self.leave.pack_forget()
        if session.can_go_on:
            self.next.pack(side="right")
            self.next.configure(text=session.next_label)
        else:
            self.next.pack_forget()
        if session.offers_training:
            # To the left of Close, which stands where Install stood: a second click there must not start it.
            self.train.pack(side="right", padx=self.px(10), after=self.next)
        else:
            self.train.pack_forget()
        if page == "voices":
            self.count_voices()
        elif page == "review":
            self.draw_plan()

    def go_next(self) -> None:
        """Go on: to the next page, into the installation, or out of the window."""
        if self.session.page == "done":
            self.close()
        elif self.session.page == "review":
            self.install()
        else:
            self.show(self.session.next_page)

    def go_back(self) -> None:
        """Go back a page, where there is one to go back to."""
        if self.session.can_go_back:
            self.show(self.session.previous_page)

    def quit(self) -> None:
        """Close the window, or while it installs ask whether to stop the installation."""
        runner = self.session.runner
        if self.session.page == "progress" and runner is not None:
            if messagebox.askyesno(TITLE, "Stop the installation?\n\nWhat is finished stays, and running the "
                                          "installer again carries on from there.", parent=self.root):
                self.now.configure(text=STOPPING)
                runner.stop()  # the Done that follows shows the last page
        else:
            self.close()

    def close(self) -> None:
        """Take the window away, which ends `run`."""
        self.root.destroy()

    # What the pages say.

    def pick(self, which: str) -> None:
        """Tick every hero ("all"), none of them ("none"), or the ones that were not ticked ("invert")."""
        for tick in self.ticks.values():
            tick.set({"all": True, "none": False}.get(which, not tick.get()))
        self.count_voices()

    def read(self) -> Choices:
        """Take the pages as they stand into the session: what is ticked, and every choice."""
        session, chosen = self.session, self.session.choices
        session.ticked = {key for key, tick in self.ticks.items() if tick.get()}
        chosen.quality = self.quality.get()
        chosen.game_hero = self.spoken[self.unknown.get()] or None
        session.choose_volume(self.volume.get())
        chosen.autostart = self.autostart.get()
        chosen.addon = self.addon.get()
        chosen.train = self.source.get() == "train"
        return chosen

    def count_voices(self) -> None:
        """Write the voices page as it stands: what is ticked, and whether it is downloaded or trained here."""
        session, train = self.session, self.read().train
        totals, kept = session.voices_totals()
        self.totals.configure(text=totals.replace("   ", "      "))
        self.kept.configure(text=f"{kept}." if kept else "")
        for row in session.rows:  # "to train" where it said how much to download
            self.notes[row.key].configure(text=session.row_note(row))
        lead = session.voices_lead  # the warning counts what is ticked, so it is written again with every tick
        self.lead.configure(style="Warn.TLabel" if train else "Dim.TLabel",
                            text=self.sign(f"!  {lead}") if train else lead)

    def draw_plan(self) -> None:
        """Write what pressing Install does, for the pages as they stand."""
        self.read()
        planned = self.session.plan()
        for old in self.plan.winfo_children():
            old.destroy()
        self.table(self.plan, planned.lines, bad="Disk space" if planned.short else "").pack(anchor="w")
        if planned.short:
            ttk.Label(self.plan, style="Bad.TLabel", text=DISK_SHORT).pack(anchor="w")

    # Installing.

    def install(self) -> None:
        """Start the installation, and follow it from a thread of its own."""
        self.read()
        runner = self.session.begin()
        self.show("progress")
        threading.Thread(target=lambda: [self.events.put(event) for event in runner.events()],
                         daemon=True, name="install").start()
        self.root.after(POLL_MS, self.poll)

    def poll(self) -> None:
        """Show what the installation has reported since the last look, and look again shortly unless it is over."""
        try:
            while True:
                event = self.events.get_nowait()
                if isinstance(event, Done):
                    self.ended(event.code)
                    return
                self.happened(event)
        except queue.Empty:
            self.root.after(POLL_MS, self.poll)

    def happened(self, event: Event) -> None:
        """Show one thing the installation reported: a step begun, a line, or a line still being rewritten."""
        if isinstance(event, Step):
            self.session.step_began(event)
            for step in STEPS:
                state = self.session.step_states[step]
                (mark, name), (sign, colour) = self.marks[step], STEP_MARKS[state]
                mark.configure(text=self.sign(sign), foreground=getattr(PALETTE, colour))
                name.configure(foreground=PALETTE.dim if state == "waiting" else PALETTE.text)
            self.write(self.log, (f"\n{event.title}\n", "step"))
        elif isinstance(event, Line):
            self.write(self.log, event.text + "\n")
            self.now.configure(text="")
        elif isinstance(event, Now):
            self.now.configure(text=event.text[:110])
        self.bar.configure(value=100 * self.session.runner.progress.fraction)

    def ended(self, code: int) -> None:
        """Show the last page, which says how the installation ended."""
        self.show_outcome(self.session.ended(code))

    def start_training(self) -> None:
        """Start training the voices that were left to train, and say what came of it."""
        self.show_outcome(self.session.start_training())

    def show_outcome(self, outcome: Outcome) -> None:
        """Write the last page, headline and paragraphs, and turn to it."""
        self.headline.configure(text=self.sign(f"{'✓' if outcome.ok else '✗'}  {outcome.headline}"),
                                foreground=PALETTE.good if outcome.ok else PALETTE.bad)
        pieces: list[Piece] = []
        for at, (words, emphasis) in enumerate(outcome.paragraphs):
            written = self.sign(f"!  {words}") if emphasis == "warn" else words
            if at < len(outcome.paragraphs) - 1:  # an empty line between, but for the sentence that carries on
                written += "\n" if words == PLAY_NOW else "\n\n"
            pieces.append((written, emphasis) if emphasis else written)
        self.write(self.result, *pieces, clear=True)
        self.show("done")

    def run(self) -> int:
        """Show the window until it is closed.

        Returns
        -------
        int
            How the installation ended, and 1 if it never ran to its end.
        """
        self.root.deiconify()
        self.root.after(200, tell_launcher)
        self.root.mainloop()
        return self.session.exit_code


def tell_launcher() -> None:
    """Let DeadlockVoiceChatSetup.exe know the window is up, so that it takes its own away."""
    name = os.environ.get("DLV_SPLASH_EVENT")
    if WINDOWS and name:
        try:
            kernel = ctypes.windll.kernel32
            handle = kernel.OpenEventW(0x0002, False, name)  # EVENT_MODIFY_STATE
            if handle:
                kernel.SetEvent(handle)
                kernel.CloseHandle(handle)
        except OSError:
            pass


def run(args: argparse.Namespace) -> int:
    """Open the window and give how it ended; there may be no terminal to print to, so trouble gets a box."""
    try:
        return Window(Facts.gather(args.gpu), args).run()
    except Exception:
        WINDOW_LOG.parent.mkdir(parents=True, exist_ok=True)
        WINDOW_LOG.write_text(traceback.format_exc(), encoding="utf-8")
        try:
            messagebox.showerror(TITLE, "The installer's window could not be shown.\n\nWhat went wrong is in\n"
                                        f"{WINDOW_LOG}\n\nThe installer also runs in a terminal: install.bat on "
                                        "Windows, ./install.sh on Linux.")
        except Exception:
            pass
        tell_launcher()
        return 1
