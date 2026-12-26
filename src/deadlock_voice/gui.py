"""The installer in a window: the same pages as the terminal wizard, for people who never open one.

`uv run dlv-install --gui` opens it, and so does DeadlockVoiceChatSetup.exe on
Windows once it has fetched the mod (launcher/setup.c). It is made with
tkinter, which comes with Python, so nothing more is downloaded for it. The
pages and everything they offer come from wizard.py, which the terminal wizard
(tui.py) shows as well, and the installation is the plain installer run
underneath: this file only draws.

    Welcome > Voices > Settings > Review > Installing > Done
"""

from __future__ import annotations

import ctypes
import os
import queue
import threading
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import font, messagebox, ttk
from typing import Callable

from . import addon
from .heroes import HEROES
from .install import STEPS
from .paths import DATA_DIR, IMAGES_DIR
from .system import WINDOWS
from .wizard import (LOG, RECOMMENDED, SLIDER, SOURCES, START_TRAINING, TITLE, VOICES_HELP, VOICES_LEAD, VOLUME_HELP,
                     Choices, Done, Facts, Line, Now, Runner, Step, command, found, hero_rows, heroes_of, row_note,
                     start_training, summary, ticked_at_first, to_train, train_warning, training_offer, voices_menu,
                     voices_totals)

PAGES = ("welcome", "voices", "settings", "review", "progress", "done")
_NAMES = {"welcome": "Welcome", "voices": "Voices", "settings": "Settings", "review": "Review",
          "progress": "Installing", "done": "Done"}
_HERE = IMAGES_DIR

# The logo's own colours, and greys to go with its card.
BACK, PANEL, CARD, EDGE = "#1E1E1E", "#2A2A2A", "#333333", "#4A4A4A"
TEXT, DIM, CREAM, BLUE, PALE = "#E6E0D4", "#A39E93", "#F0DEBF", "#2F6FB5", "#9BC2EE"
GOOD, WARN, BAD = "#8DBF6A", "#E3B04B", "#E0655A"
_MARK = {"waiting": ("·", DIM), "running": ("▶", PALE), "done": ("✓", GOOD), "failed": ("✗", BAD)}
_PLAIN = {"·": ".", "▶": ">", "✓": "ok", "✗": "x", "★": "*", "›": ">", "—": "-"}  # where the font has no such signs
_COLUMNS = 3  # of the voices checklist


class Window:
    """The wizard's window. `run()` shows it and returns how the installation ended."""

    def __init__(self, facts: Facts, args=None, make_runner: Callable[[list[str], int], Runner] | None = None,
                 start: Callable[[list[str]], tuple[bool, str]] = start_training):
        self.facts = facts
        self.start = start
        self.training: list[str] = []  # the voices left to train, once the rest is installed
        self.training_said = ""  # what starting the training came to, if it was started
        self.rows = hero_rows(facts)
        ticked = ticked_at_first(facts, self.rows)
        if args is not None and args.hero:  # asked for on the command line
            ticked = {row.key for row in self.rows if "all" in args.hero or set(row.heroes) & set(args.hero)}
        self.choices = Choices.at_first(facts, args)
        self.menu, _ = voices_menu(facts)
        if self.choices.voices not in [line.voices for line in self.menu]:  # --voices N, off the menu
            self.facts.saved = {**facts.saved, "voices": self.choices.voices}
            self.menu, _ = voices_menu(self.facts)
        self.make_runner = make_runner or (lambda arguments, voices: Runner(arguments, voices))
        self.runner: Runner | None = None
        self.events: queue.Queue = queue.Queue()
        self.page = "welcome"
        self.state = dict.fromkeys(STEPS, "waiting")
        self.began = False
        self.code: int | None = None

        if WINDOWS:  # or Windows stretches the window itself on a scaled screen, and blurs it
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except (AttributeError, OSError):
                pass
        self.root = root = tk.Tk(className="deadlock-voice-chat")
        root.withdraw()
        self.k = max(1.0, root.winfo_fpixels("1i") / 96)  # how far the screen is scaled up
        # Python as uv ships it for Linux has a Tk with one plain font and none of the signs used here.
        self.plain = root.tk.call("tk", "windowingsystem") == "x11" and len(font.families(root)) < 3
        if root.tk.call("tk", "windowingsystem") == "x11":
            root.attributes("-type", "dialog")  # a tiling desktop then leaves it its own size
        root.title(self.sign(f"{TITLE} — Install"))
        root.configure(background=BACK)
        self._pictures = {name: tk.PhotoImage(master=root, file=str(_HERE / (
            f"{name}@2x.png" if self.k >= 1.75 and name != "icon" else f"{name}.png")))
            for name in ("logo", "logo-small", "icon")}
        root.iconphoto(True, self._pictures["icon"])
        self._style()

        self.ticks = {row.key: tk.BooleanVar(root, row.key in ticked) for row in self.rows}
        self.voices = tk.IntVar(root, self.choices.voices)
        self.unknown = tk.StringVar(root)
        self.volume = tk.IntVar(root, self.choices.volume if self.choices.volume is not None else facts.volume)
        self.autostart = tk.BooleanVar(root, self.choices.autostart)
        self.addon = tk.BooleanVar(root, self.choices.addon)
        self.source = tk.StringVar(root, "train" if self.choices.train else "download")

        self.top = ttk.Frame(root, style="Card.TFrame")
        self.small_logo = ttk.Label(self.top, image=self._pictures["logo-small"], style="Card.TLabel")
        self.crumbs = ttk.Frame(self.top, style="Card.TFrame")
        self.crumbs.pack(side="right", padx=self.px(20), pady=self.px(10))
        self.crumb = {}
        for at, name in enumerate(PAGES):
            if at:
                ttk.Label(self.crumbs, text=self.sign("›"), style="CardDim.TLabel").pack(side="left", padx=self.px(8))
            self.crumb[name] = ttk.Label(self.crumbs, text=_NAMES[name], style="CardDim.TLabel")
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
        self.frames = {name: ttk.Frame(self.body) for name in PAGES}
        for name in PAGES:
            getattr(self, f"_build_{name}")(self.frames[name])

        width, height = self.px(880), min(self.px(760), root.winfo_screenheight() - self.px(90))
        root.geometry(f"{width}x{height}+{max(0, (root.winfo_screenwidth() - width) // 2)}"
                      f"+{max(0, (root.winfo_screenheight() - height) // 3)}")
        root.minsize(self.px(760), self.px(560))
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.bind("<Return>", lambda _: self.next.invoke() if self.next.winfo_ismapped() else None)
        self.show("welcome")

    def px(self, size: float) -> int:
        return int(size * self.k)

    def sign(self, text: str) -> str:
        """`text`, with its signs spelt in plain letters where the font cannot draw them."""
        if self.plain:
            for sign, spelt in _PLAIN.items():
                text = text.replace(sign, spelt)
        return text

    # ---------------------------------------------------------------- look

    def _style(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        family = "Segoe UI" if WINDOWS else "TkDefaultFont"
        self.font, self.bold = (family, 10), (family, 10, "bold")
        self.big, self.mono = (family, 15, "bold"), ("Consolas" if WINDOWS else "TkFixedFont", 9)
        style.configure(".", background=BACK, foreground=TEXT, font=self.font, bordercolor=EDGE, darkcolor=BACK,
                        lightcolor=BACK, troughcolor=PANEL, fieldbackground=PANEL, focuscolor=BLUE,
                        selectbackground=BLUE, selectforeground="white", insertcolor=TEXT)
        for name, back in (("TFrame", BACK), ("Card.TFrame", CARD), ("Panel.TFrame", PANEL)):
            style.configure(name, background=back)
        style.configure("TLabel", background=BACK, foreground=TEXT)
        for name, colour, back in (("Dim.TLabel", DIM, BACK), ("Card.TLabel", TEXT, CARD), ("Head.TLabel", CREAM, BACK),
                                   ("Star.TLabel", CREAM, BACK), ("Bad.TLabel", BAD, BACK), ("Warn.TLabel", WARN, BACK),
                                   ("Good.TLabel", GOOD, BACK), ("PanelDim.TLabel", DIM, PANEL),
                                   ("Panel.TLabel", TEXT, PANEL), ("CardDim.TLabel", DIM, CARD),
                                   ("CardHere.TLabel", CREAM, CARD)):
            style.configure(name, foreground=colour, background=back)
        style.configure("Head.TLabel", font=self.big)
        style.configure("CardHere.TLabel", font=self.bold)
        style.configure("TButton", background=CARD, foreground=TEXT, padding=(self.px(18), self.px(8)), borderwidth=1,
                        relief="flat")
        style.map("TButton", background=[("disabled", PANEL), ("active", EDGE)], foreground=[("disabled", DIM)])
        style.configure("Go.TButton", background=BLUE, foreground="white", font=self.bold)
        style.map("Go.TButton", background=[("disabled", PANEL), ("active", "#3D83CF")],
                  foreground=[("disabled", DIM)])
        self._boxes = self._tick_boxes(self.px(16))
        style.element_create("Dlv.tick", "image", self._boxes[0], ("selected", self._boxes[1]))
        style.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
            ("Dlv.tick", {"side": "left", "sticky": ""}),
            ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                ("Checkbutton.label", {"sticky": "nswe"})]})]})])
        for name in ("TCheckbutton", "TRadiobutton"):
            style.configure(name, background=BACK, foreground=TEXT, indicatorbackground=PANEL,
                            indicatorforeground="white", indicatorsize=self.px(14), padding=self.px(3),
                            upperbordercolor=EDGE, lowerbordercolor=EDGE)
            style.map(name, background=[("active", BACK)], foreground=[("disabled", DIM)],
                      indicatorbackground=[("selected", BLUE), ("active", CARD)])
            style.configure(f"Panel.{name}", background=PANEL)
            style.map(f"Panel.{name}", background=[("active", PANEL)])
        style.configure("Horizontal.TProgressbar", background=BLUE, troughcolor=PANEL, bordercolor=PANEL,
                        lightcolor=BLUE, darkcolor=BLUE, thickness=self.px(12))
        style.configure("TCombobox", fieldbackground=PANEL, background=CARD, foreground=TEXT, arrowcolor=TEXT,
                        selectbackground=PANEL, selectforeground=TEXT, padding=self.px(4))
        style.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)])
        style.configure("Horizontal.TScale", background=BACK, troughcolor=PANEL)
        style.configure("Vertical.TScrollbar", background=CARD, troughcolor=PANEL, arrowcolor=TEXT, bordercolor=PANEL)
        style.map("Vertical.TScrollbar", background=[("active", EDGE)])
        for option, value in (("background", PANEL), ("foreground", TEXT), ("selectBackground", BLUE),
                              ("selectForeground", "white")):
            self.root.option_add(f"*TCombobox*Listbox.{option}", value)

    def _tick_boxes(self, size: int) -> tuple[tk.PhotoImage, tk.PhotoImage]:
        """The checklist's box, empty and ticked: the theme's own draws a cross, which reads as "no"."""
        boxes = []
        for ticked in (False, True):
            box = tk.PhotoImage(master=self.root, width=size + self.px(6), height=size)  # room before the name
            box.put(BLUE if ticked else EDGE, to=(0, 0, size, size))
            box.put(BLUE if ticked else PANEL, to=(1, 1, size - 1, size - 1))
            if ticked:
                thick = max(2, round(size / 7))
                for (x0, y0), (x1, y1) in (((0.20, 0.50), (0.40, 0.70)), ((0.40, 0.70), (0.76, 0.26))):
                    steps = size * 2
                    for step in range(steps + 1):
                        x = round((x0 + (x1 - x0) * step / steps) * size)
                        y = round((y0 + (y1 - y0) * step / steps) * size)
                        box.put("white", to=(x, y, x + thick, y + thick))
            boxes.append(box)
        return boxes[0], boxes[1]

    def _text(self, parent, lines: int = 8, mono: bool = False) -> tk.Text:
        """A block of text that can be scrolled and copied from, and not typed in."""
        frame = ttk.Frame(parent)
        text = tk.Text(frame, height=lines, wrap="word", borderwidth=0, highlightthickness=1,
                       highlightbackground=EDGE, highlightcolor=EDGE, background=PANEL, foreground=TEXT,
                       font=self.mono if mono else self.font, padx=self.px(10), pady=self.px(8), state="disabled")
        bar = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        for name, colour in (("dim", DIM), ("good", GOOD), ("bad", BAD), ("warn", WARN), ("step", PALE)):
            text.tag_configure(name, foreground=colour)
        for name in ("bold", "good", "bad", "step"):
            text.tag_configure(name, font=(self.mono if mono else self.font)[:2] + ("bold",))
        text.frame = frame
        return text

    @staticmethod
    def _write(text: tk.Text, *pieces: str | tuple[str, str], clear: bool = False) -> None:
        text.configure(state="normal")
        if clear:
            text.delete("1.0", "end")
        for piece in pieces:
            text.insert("end", *((piece,) if isinstance(piece, str) else piece))
        text.configure(state="disabled")
        text.see("end" if not clear else "1.0")

    def _table(self, parent, rows: list[tuple[str, str]], bad: str = "") -> ttk.Frame:
        frame = ttk.Frame(parent)
        for at, (what, value) in enumerate(rows):
            ttk.Label(frame, text=what, style="Dim.TLabel").grid(row=at, column=0, sticky="nw", padx=(0, self.px(24)),
                                                                pady=self.px(2))
            ttk.Label(frame, text=value, wraplength=self.px(600), justify="left",
                      style="Bad.TLabel" if what == bad else "TLabel").grid(row=at, column=1, sticky="nw",
                                                                            pady=self.px(2))
        return frame

    # ------------------------------------------------------------ the pages

    def _build_welcome(self, page) -> None:
        ttk.Label(page, image=self._pictures["logo"]).pack(pady=(0, self.px(14)))
        self._table(page, found(self.facts)).pack(anchor="w", padx=self.px(8))
        for style, mark, texts in (("Bad.TLabel", "✗", self.facts.problems), ("Warn.TLabel", "!", self.facts.notes)):
            for text in texts:
                ttk.Label(page, text=self.sign(f"{mark}  {text}"), style=style, wraplength=self.px(800),
                          justify="left").pack(anchor="w", padx=self.px(8), pady=(self.px(10), 0))
        if self.facts.problems:
            ttk.Label(page, text="The installation cannot go on until this is put right.",
                      font=self.bold).pack(anchor="w", padx=self.px(8), pady=self.px(12))

    def _build_voices(self, page) -> None:
        ttk.Label(page, text="Voices", style="Head.TLabel").pack(anchor="w")
        sources = ttk.Frame(page)
        sources.pack(anchor="w", pady=(self.px(4), 0))
        for at, (key, label, hint) in enumerate(SOURCES):
            ttk.Radiobutton(sources, text=label, variable=self.source, value=key, command=self._count).grid(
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
        canvas = tk.Canvas(holder, background=PANEL, highlightthickness=1, highlightbackground=EDGE, borderwidth=0)
        bar = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas, style="Panel.TFrame")
        window = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        inner.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))
        tall = -(-len(self.rows) // _COLUMNS)
        self.notes = {}
        for at, row in enumerate(self.rows):  # down each column, so the names read in order
            cell = ttk.Frame(inner, style="Panel.TFrame")
            cell.grid(row=at % tall, column=at // tall, sticky="w", padx=(self.px(12), self.px(4)), pady=self.px(1))
            ttk.Checkbutton(cell, text=row.name, variable=self.ticks[row.key], style="Panel.TCheckbutton",
                            command=self._count).pack(side="left")
            self.notes[row.key] = ttk.Label(cell, text=row.note, style="PanelDim.TLabel")
            self.notes[row.key].pack(side="left", padx=(self.px(4), 0))
        for column in range(_COLUMNS):
            inner.columnconfigure(column, weight=1, uniform="heroes")

        def wheel(event) -> None:
            if self.page == "voices" and canvas.bbox("all")[3] > canvas.winfo_height():
                canvas.yview_scroll(-1 if (event.delta > 0 or event.num == 4) else 1, "units")
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind_all(sequence, wheel, add="+")

    def _build_settings(self, page) -> None:
        ttk.Label(page, text="Voices kept loaded", style="Head.TLabel").pack(anchor="w")
        ttk.Label(page, style="Dim.TLabel", text="How many heroes' voices to keep loaded on your graphics card, "
                                                 "and the video memory they take.").pack(
            anchor="w", pady=(self.px(2), self.px(10)))
        tiers = ttk.Frame(page)
        tiers.pack(anchor="w", fill="x")
        for at, line in enumerate(self.menu):
            ttk.Label(tiers, text=self.sign("★") if line.recommended else "", style="Star.TLabel", width=2).grid(
                row=at, column=0, sticky="w")
            ttk.Radiobutton(tiers, text=line.label, variable=self.voices, value=line.voices).grid(
                row=at, column=1, sticky="w", pady=self.px(2))
            ttk.Label(tiers, text=line.cards, style="Dim.TLabel").grid(row=at, column=2, sticky="w", padx=self.px(24))
            ttk.Label(tiers, text=f"{line.memory} of video memory", style="Dim.TLabel").grid(
                row=at, column=3, sticky="w")
        if self.facts.card and any(line.recommended for line in self.menu):
            ttk.Label(page, text=self.sign(f"★  {RECOMMENDED.capitalize()}: {found(self.facts)[1][1]}"),
                      style="Star.TLabel").pack(anchor="w", pady=(self.px(8), 0))
        ttk.Label(page, text=VOICES_HELP, style="Dim.TLabel", wraplength=self.px(820), justify="left").pack(
            anchor="w", pady=(self.px(10), self.px(22)))

        ttk.Label(page, text="More options", style="Head.TLabel").pack(anchor="w", pady=(0, self.px(8)))
        more = ttk.Frame(page)
        more.pack(anchor="w", fill="x")
        self._spoken = {"is not spoken": ""} | {f"speaks as {entry['name']}": hero for hero, entry in sorted(
            HEROES.items(), key=lambda item: item[1]["name"])}
        self.unknown.set(next(label for label, hero in self._spoken.items() if hero == (self.choices.game_hero or "")))
        ttk.Label(more, text="A player whose hero is unknown").grid(row=0, column=0, sticky="w", pady=self.px(6))
        ttk.Combobox(more, textvariable=self.unknown, values=list(self._spoken), state="readonly", width=32).grid(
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
                        state="normal" if self.facts.can_autostart else "disabled").grid(
            row=3, column=1, sticky="w", padx=self.px(21))

    def _build_review(self, page) -> None:
        ttk.Label(page, text="Review", style="Head.TLabel").pack(anchor="w", pady=(0, self.px(8)))
        self.plan = ttk.Frame(page)
        self.plan.pack(anchor="w", fill="x")
        ttk.Checkbutton(page, text="Put the add-on into the game's folder, so that the game's chat is spoken",
                        variable=self.addon, command=self._plan).pack(anchor="w", pady=(self.px(14), self.px(6)))
        warning = self._text(page, lines=11)
        self._write(warning, (addon.WARNING, "dim"), clear=True)
        warning.frame.pack(fill="both", expand=True)

    def _build_progress(self, page) -> None:
        ttk.Label(page, text="Installing", style="Head.TLabel").pack(anchor="w", pady=(0, self.px(8)))
        steps = ttk.Frame(page)
        steps.pack(anchor="w")
        self.marks = {}
        for at, step in enumerate(STEPS):
            mark = ttk.Label(steps, text=self.sign("·"), width=3, style="Dim.TLabel", font=self.bold)
            name = ttk.Label(steps, text=step, style="Dim.TLabel")
            mark.grid(row=at, column=0, sticky="w")
            name.grid(row=at, column=1, sticky="w", pady=self.px(1))
            self.marks[step] = (mark, name)
        self.bar = ttk.Progressbar(page, maximum=100, mode="determinate")
        self.bar.pack(fill="x", pady=(self.px(12), self.px(4)))
        self.now = ttk.Label(page, style="Dim.TLabel", font=self.mono)
        self.now.pack(anchor="w")
        self.log = self._text(page, lines=10, mono=True)
        self.log.frame.pack(fill="both", expand=True, pady=(self.px(6), 0))

    def _build_done(self, page) -> None:
        self.headline = ttk.Label(page, style="Head.TLabel")
        self.headline.pack(anchor="w", pady=(0, self.px(8)))
        self.result = self._text(page, lines=18)
        self.result.frame.pack(fill="both", expand=True)

    # ------------------------------------------------------- moving about

    def show(self, page: str) -> None:
        self.frames[self.page].pack_forget()
        self.page = page
        self.frames[page].pack(fill="both", expand=True)
        if page == "welcome":
            self.small_logo.pack_forget()
        else:
            self.small_logo.pack(side="left", padx=self.px(16), pady=self.px(8))
        for name, label in self.crumb.items():
            label.configure(style="CardHere.TLabel" if name == page else "CardDim.TLabel")
        if page in ("voices", "settings", "review"):
            self.back.pack(side="right", padx=self.px(10))
        else:
            self.back.pack_forget()
        self.leave.configure(text="Stop" if page == "progress" else "Quit")
        if page == "done":
            self.leave.pack_forget()
        if page == "progress" or (page == "welcome" and self.facts.problems):
            self.next.pack_forget()
        else:
            self.next.pack(side="right")
            self.next.configure(text={"review": "Install", "done": "Close"}.get(page, "Continue"))
        if page == "done" and self.training and not self.training_said:
            # To the left of Close, which stands where Install stood: a second click there must not start it.
            self.train.pack(side="right", padx=self.px(10), after=self.next)
        else:
            self.train.pack_forget()
        if page == "voices":
            self._count()
        elif page == "review":
            self._plan()

    def go_next(self) -> None:
        if self.page == "done":
            self.close()
        elif self.page == "review":
            self.install()
        else:
            self.show(PAGES[PAGES.index(self.page) + 1])

    def go_back(self) -> None:
        if self.page in ("voices", "settings", "review"):
            self.show(PAGES[PAGES.index(self.page) - 1])

    def quit(self) -> None:
        if self.page == "progress" and self.runner is not None:
            if messagebox.askyesno(TITLE, "Stop the installation?\n\nWhat is finished stays, and running the "
                                          "installer again carries on from there.", parent=self.root):
                self.now.configure(text="Stopping ...")
                self.runner.stop()  # the Done that follows shows the last page
        else:
            self.close()

    def close(self) -> None:
        self.root.destroy()

    # -------------------------------------------------- what the pages say

    @property
    def ticked(self) -> set[str]:
        return {key for key, tick in self.ticks.items() if tick.get()}

    def pick(self, which: str) -> None:
        for tick in self.ticks.values():
            tick.set({"all": True, "none": False}.get(which, not tick.get()))
        self._count()

    def _count(self) -> None:
        """The voices page as it stands: what is ticked, and whether it is downloaded or trained here."""
        ticked, train = self.ticked, self.source.get() == "train"
        totals, kept = voices_totals(self.facts, self.rows, ticked, train)
        self.totals.configure(text=totals.replace("   ", "      "))
        self.kept.configure(text=f"{kept}." if kept else "")
        for row in self.rows:  # "to train" where it said how much to download
            self.notes[row.key].configure(text=row_note(row, train))
        # The warning counts what is ticked, so it is written again with every tick.
        self.lead.configure(style="Warn.TLabel" if train else "Dim.TLabel", text=self.sign(
            f"!  {train_warning(self.facts, len(to_train(self.facts, self.rows, ticked)))}") if train else VOICES_LEAD)

    def read(self) -> Choices:
        """The pages as they stand, as choices."""
        chosen = self.choices
        chosen.voices = self.voices.get()
        chosen.game_hero = self._spoken[self.unknown.get()] or None
        chosen.volume = self.volume.get() if self.volume.get() != self.facts.volume else None
        chosen.autostart = self.autostart.get()
        chosen.addon = self.addon.get()
        chosen.train = self.source.get() == "train"
        chosen.heroes = heroes_of(self.rows, self.ticked)
        return chosen

    def _plan(self) -> None:
        planned = summary(self.facts, self.rows, self.ticked, self.read())
        for old in self.plan.winfo_children():
            old.destroy()
        self._table(self.plan, planned.lines, bad="Disk space" if planned.short else "").pack(anchor="w")
        if planned.short:
            ttk.Label(self.plan, style="Bad.TLabel", text="That is more than the disk has free: untick some "
                                                          "voices, or make room first.").pack(anchor="w")

    # ---------------------------------------------------------- installing

    def install(self) -> None:
        self.began = True
        chosen = self.read()
        self.training = to_train(self.facts, self.rows, self.ticked) if chosen.train else []
        self.runner = self.make_runner(command(chosen), 0 if chosen.train else sum(
            1 for row in self.rows if row.key in self.ticked and row.size))
        self.show("progress")
        threading.Thread(target=lambda: [self.events.put(event) for event in self.runner.events()],
                         daemon=True, name="install").start()
        self.root.after(40, self._poll)

    def _poll(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                if isinstance(event, Done):
                    self._ended(event.code)
                    return
                self._happened(event)
        except queue.Empty:
            self.root.after(40, self._poll)

    def _happened(self, event) -> None:
        if isinstance(event, Step):
            for index, step in enumerate(STEPS):
                self.state[step] = "done" if index < event.index else "running" if index == event.index else "waiting"
                (mark, name), (sign, colour) = self.marks[step], _MARK[self.state[step]]
                mark.configure(text=self.sign(sign), foreground=colour)
                name.configure(foreground=DIM if self.state[step] == "waiting" else TEXT)
            self._write(self.log, (f"\n{event.title}\n", "step"))
        elif isinstance(event, Line):
            self._write(self.log, event.text + "\n")
            self.now.configure(text="")
        elif isinstance(event, Now):
            self.now.configure(text=event.text[:110])
        self.bar.configure(value=100 * self.runner.progress.fraction)

    def _ended(self, code: int) -> None:
        self.code = code
        runner = self.runner
        if code == 0:
            self.headline.configure(text=self.sign("✓  Installed"), foreground=GOOD)
            self._write(self.result, "\n".join(runner.progress.report) + "\n\n",
                        (self.sign(f"!  {training_offer(len(self.training))}\n\n"), "warn") if self.training else
                        ("Start Deadlock: typed chat is now spoken in the voice of the hero whose player typed "
                         "it.\n", "bold"), f"How loud is set in the game, under {SLIDER}.\n\n",
                        ("After a Deadlock update, or to change anything here, run this again.", "dim"), clear=True)
        else:
            self.training = []
            self.headline.configure(foreground=BAD, text=self.sign(
                f"✗  Stopped during \"{runner.failed_step}\"" if runner.stopped
                else f"✗  \"{runner.failed_step}\" did not finish"))
            self._write(self.result, ("\n".join(list(runner.progress.last)[-14:]) + "\n\n", "dim"),
                        f"Everything it printed is in {LOG}.\n\n",
                        ("Run this again when the cause is dealt with: finished steps are skipped and downloads "
                         "carry on where they stopped.", "bold"), clear=True)
        self.show("done")

    def start_training(self) -> None:
        """Start training the voices that were left to train, and say what came of it."""
        started, said = self.start(self.training)
        if started:
            self.training_said = said
            first, _, rest = said.partition("\n")
            self.headline.configure(text=self.sign("✓  Installed, and training"), foreground=GOOD)
            self._write(self.result, (first + "\n\n", "bold"), rest, clear=True)
        else:  # the game is running, say: the button stays, for when that is put right
            self.headline.configure(text=self.sign("✗  The training was not started"), foreground=BAD)
            self._write(self.result, said + "\n\n", (training_offer(len(self.training)), "dim"), clear=True)
        self.show("done")

    # --------------------------------------------------------------- run

    def run(self) -> int:
        self.root.deiconify()
        self.root.after(200, _tell_launcher)
        self.root.mainloop()
        return self.code if self.code is not None else 1


def _tell_launcher() -> None:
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


def run(args) -> int:
    """Open the window; returns how it ended. There may be no terminal to print to, so trouble gets a box."""
    try:
        return Window(Facts.gather(args.gpu), args).run()
    except Exception:
        log = DATA_DIR / "logs" / "install-window.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(traceback.format_exc(), encoding="utf-8")
        try:
            messagebox.showerror(TITLE, f"The installer's window could not be shown.\n\nWhat went wrong is in\n{log}"
                                        "\n\nThe installer also runs in a terminal: install.bat on Windows, "
                                        "./install.sh on Linux.")
        except Exception:
            pass
        _tell_launcher()
        return 1
