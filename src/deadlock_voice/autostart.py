"""Start the voices with the game, and stop them when the game closes.

    uv run dlv-autostart install [--game-hero CODENAME] [--volume N] [--quality high|low|auto]
    uv run dlv-autostart remove
    uv run dlv-autostart status
    uv run dlv-autostart run ...     what the installed service runs

`install` sets up a watcher that starts when you log in: on Linux a systemd
service of your own user account, on Windows an entry in your account's list of
start-up programs (Task Manager shows it there). Neither needs administrator
rights. It only watches: every few seconds it looks for the
Deadlock process. While the game is running it keeps `dlv-chat` running, which
is what holds the voices on the video card and speaks the chat; once the game
has closed it stops it again, so nothing is held on the card while you are
not playing.

It does not start the voices while a voice is being trained or measured on
this machine: the two would fight over the video card and the training job
would be the one to lose.

The options given to `install` are remembered (data/addon/autostart.json), so
installing again after an update keeps them.
"""

from __future__ import annotations

import argparse
import os
import shlex
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from types import FrameType
from typing import Literal, TypedDict

import psutil

from . import config
from .addon import ADDON_DIR, PORT, game_is_running, set_volume, volume, volume_file
from .files import read_json, write_json
from .gpu import QUALITIES
from .paths import LOGS_DIR, PROJECT_ROOT
from .system import WINDOWS, background, command_lines, file_name, stop_tree

SETTINGS = config.load("addon")

UNIT = "deadlock-voice.service"
UNIT_PATH: Path = Path.home() / ".config" / "systemd" / "user" / UNIT
OPTIONS_FILE: Path = ADDON_DIR / "autostart.json"
LOG: Path = LOGS_DIR / "game_server.log"
WATCHER_LOG: Path = LOGS_DIR / "watcher.log"  # Windows; on Linux the journal has it

RUN_KEY: str = SETTINGS["windows"]["run_key"]
RUN_NAME: str = SETTINGS["windows"]["run_name"]

POLL: float = SETTINGS["watcher"]["poll_seconds"]
GRACE: float = SETTINGS["watcher"]["game_gone_seconds"]
RETRY: float = SETTINGS["watcher"]["retry_seconds"]
STOP_GRACE: float = SETTINGS["watcher"]["stop_grace_seconds"]
LOG_KEPT: int = SETTINGS["watcher"]["log_kept_bytes"]

# How the watcher itself is run, after the Python that runs it.
WATCHER_ARGUMENTS: tuple[str, ...] = ("-m", "deadlock_voice.autostart", "run")

# Programs that mean the video card is busy with training or measuring a voice.
# dlv-add-hero counts too: between two steps it holds no card memory for a
# moment, and the next step would then start beside the game.
TRAINING_PROGRAMS: frozenset[str] = frozenset({
    "s1_train.py", "s2_train.py", "dlv-train", "dlv-eval", "dlv-add-hero",
    "deadlock_voice.gsv", "deadlock_voice.evaluate", "deadlock_voice.add_hero"})


class Options(TypedDict, total=False):
    """What `install` was told and autostart.json remembers; a missing or None entry means it was not chosen."""

    game_hero: str | None
    quality: str | None  # "auto": what suits the card in use each time the voices start


def is_training(command: list[str]) -> bool:
    """True if this command line is one that trains or measures a voice (see `TRAINING_PROGRAMS`)."""
    return any(file_name(word).removesuffix(".exe") in TRAINING_PROGRAMS for word in command[:5])


def training_is_running() -> bool:
    """True if a voice is being trained or measured on this machine."""
    return any(is_training(command) for _, command in command_lines())


def port_in_use(port: int = PORT) -> bool:
    """True if something on this machine already answers on the voice server's port."""
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def decide(playing: bool, serving: bool, training: bool, gone_for: float,
           since_failure: float) -> Literal["start", "stop", "wait"]:
    """Say what the watcher should do now.

    Parameters
    ----------
    playing : bool
        Whether the game is running.
    serving : bool
        Whether the server this watcher started is alive.
    training : bool
        Whether a voice is being trained or measured on this machine.
    gone_for : float
        How many seconds the game has not been seen for.
    since_failure : float
        How many seconds ago the server last stopped by itself.
    """
    if playing and not serving:
        return "start" if not training and since_failure >= RETRY else "wait"
    if serving and not playing and gone_for >= GRACE:
        return "stop"
    return "wait"


def is_windowless() -> bool:
    """True in the Python that opens no window, and has nowhere to print to."""
    return file_name(sys.executable) == "pythonw.exe"


def server_command(options: Options) -> list[str]:
    """The command that starts the voice server with `options`: the Python, the module, then the options."""
    # Not pythonw.exe, which runs the watcher on Windows: a program without a
    # console gives every program it starts a new one, in a window over the game.
    # python.exe has one, hidden (system.background), that they all share.
    python = Path(sys.executable)
    command = [str(python.with_name("python.exe") if is_windowless() else python), "-m", "deadlock_voice.server"]
    if options.get("game_hero"):
        command += ["--game-hero", options["game_hero"]]
    if options.get("quality") in QUALITIES:
        command += ["--quality", options["quality"]]
    return command


def keep_end(log: Path, kept: int = LOG_KEPT) -> None:
    """Cut `log` down to its last `kept` bytes, from the start of a line, so that it can be added to for good."""
    try:
        if log.stat().st_size <= kept:
            return
        end = log.read_bytes()[-kept:]
        log.write_bytes(end[end.find(b"\n") + 1:])
    except OSError:
        pass  # not there yet, or held by another watcher: it is only a log


def run(options: Options) -> None:
    """Watch for the game for as long as this runs, keeping the voice server running while the game is."""
    if is_windowless():
        # Added to and not begun again: what it did the last time the game ran is what is asked about.
        WATCHER_LOG.parent.mkdir(parents=True, exist_ok=True)
        keep_end(WATCHER_LOG)
        sys.stdout = sys.stderr = WATCHER_LOG.open("a", encoding="utf-8", buffering=1)

    def say(text: str) -> None:
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}", flush=True)

    server: subprocess.Popen[bytes] | None = None
    last_seen = last_failure = float("-inf")
    said: str | None = None

    def leave(signal_number: int, frame: FrameType | None) -> None:
        if server is not None and server.poll() is None:
            say("Stopping the voices: the watcher is being stopped.")
            stop_tree(server, grace=STOP_GRACE)
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, leave)
    signal.signal(signal.SIGINT, leave)
    say("Watching for Deadlock.")
    while True:
        now = time.monotonic()
        playing = game_is_running()
        if playing:
            last_seen = now
        if server is not None and server.poll() is not None:
            say(f"The voice server stopped by itself (exit {server.returncode}); see {LOG}.")
            server, last_failure = None, now
        training = playing and server is None and training_is_running()
        action = decide(playing, server is not None, training, now - last_seen, now - last_failure)
        note: str | None = None
        if action == "start" and port_in_use():
            action, note = "wait", "A voice server is already running on this machine: left to it."
        elif training:
            note = "Deadlock is running, but a voice is being trained here: the voices stay off."
        if note and note != said:
            say(note)
        said = note
        if action == "start":
            LOG.parent.mkdir(parents=True, exist_ok=True)
            say(f"Deadlock is running: starting the voices (log: {LOG}).")
            with LOG.open("w", encoding="utf-8") as log:
                server = subprocess.Popen(server_command(options), cwd=PROJECT_ROOT, stdout=log,
                                          stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                                          env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1"},
                                          **background())
        elif action == "stop":
            say("Deadlock has closed: stopping the voices.")
            stop_tree(server, grace=STOP_GRACE)
            server = None
        time.sleep(POLL)


def systemctl(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Run systemd's `systemctl --user` with `args`, keeping what it prints."""
    return subprocess.run(["systemctl", "--user", *args], check=check, capture_output=True, text=True)


def saved_options() -> Options:
    """The options remembered from the last `install`."""
    return read_json(OPTIONS_FILE, {})


def chosen_options(options: Options) -> Options:
    """The saved options with those given now, where one was given, in their place."""
    return {**saved_options(), **{k: v for k, v in options.items() if v is not None}}


def unit_text(options: Options) -> str:
    """The systemd unit that runs the watcher with `options`."""
    # systemd splits a command at spaces and gives % a meaning of its own on
    # every line. $ has one only in the arguments: in the program's path it is
    # taken as written, so doubling it there would name another file.
    program = shlex.quote(sys.executable)
    arguments = shlex.join([*WATCHER_ARGUMENTS, *server_command(options)[3:]]).replace("$", "$$")
    return config.template(UNIT).format(
        documentation=(PROJECT_ROOT / "docs/in-game.md").as_uri().replace("%", "%%"),
        working_directory=str(PROJECT_ROOT).replace("%", "%%"),
        command=f"{program} {arguments}".replace("%", "%%"),
    )


def has_systemd() -> bool:
    """True if systemd's services of the user's own account can be used here."""
    try:
        return systemctl("show-environment", check=False).returncode == 0
    except OSError:
        return False


def running_watchers() -> list[psutil.Process]:
    """The watchers running now, other than this one (for Windows, which keeps no account of them itself)."""
    return [process for process, command in command_lines()
            if "deadlock_voice.autostart" in command and "run" in command and process.pid != os.getpid()]


def stop_watchers() -> None:
    """Stop every watcher that is running now, and the voice server it started."""
    for watcher in running_watchers():
        stop_tree(watcher)


def login_command() -> list[str]:
    """What Windows runs at login: the watcher, with the Python that opens no window.

    It carries no options, because Windows takes no more than 260 characters
    here; the watcher reads them from autostart.json.
    """
    return [str(Path(sys.executable).with_name("pythonw.exe")), *WATCHER_ARGUMENTS]


def install_windows() -> str:
    """Enter the watcher among the user's start-up programs and start it now; returns what was installed."""
    import winreg

    command = login_command()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(command))
    stop_watchers()
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, **background())
    return f"{RUN_NAME} in your start-up programs"


def install_linux(chosen: Options) -> str:
    """Write the systemd unit, enable it and start it now; returns what was installed."""
    UNIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    UNIT_PATH.write_text(unit_text(chosen), encoding="utf-8")
    systemctl("daemon-reload")
    systemctl("enable", UNIT)
    systemctl("restart", UNIT)  # also how new code and new voices are picked up
    return str(UNIT_PATH)


def is_set_up() -> bool:
    """True if the watcher starts at login."""
    if not WINDOWS:
        return UNIT_PATH.is_file()
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return bool(winreg.QueryValueEx(key, RUN_NAME)[0])
    except OSError:
        return False


def install(options: Options) -> None:
    """Have the watcher start at every login, and start it now.

    Parameters
    ----------
    options : Options
        What to change of what was chosen before; a `game_hero` of "none"
        goes back to not speaking a player whose hero is not known.

    Raises
    ------
    SystemExit
        On a Linux without systemd's user services.
    """
    if not WINDOWS and not has_systemd():
        raise SystemExit("Starting with the game needs systemd's user services on Linux.\n"
                         "Without them, start `dlv-chat` yourself before the game.")
    chosen = chosen_options(options)
    if chosen.get("game_hero") == "none":
        del chosen["game_hero"]
    # The loudness is not the watcher's to hold: the slider in the game's
    # settings changes it too, so it is kept in one place (addon.volume). One
    # saved here before that was so is carried over.
    chosen.pop("voices", None)  # how many voices to keep, from before there were two qualities
    earlier = chosen.pop("volume", None)
    if earlier is not None and not volume_file().is_file():
        set_volume(earlier)
    write_json(OPTIONS_FILE, chosen)
    print(f"Installed {install_windows() if WINDOWS else install_linux(chosen)}")
    print("The voices now start when Deadlock starts and stop when it closes"
          + (f"; a player whose hero is not known speaks as {chosen['game_hero']}."
             if chosen.get("game_hero") else "; a player whose hero is not known is not spoken."))


def remove() -> None:
    """Stop the watcher and no longer start it at login."""
    if not is_set_up():
        print("Not installed.")
        return
    if WINDOWS:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, RUN_NAME)
        stop_watchers()
    else:
        systemctl("disable", "--now", UNIT, check=False)
        UNIT_PATH.unlink()
        systemctl("daemon-reload", check=False)
    print("Removed: `dlv-chat` has to be started by hand again.")


def watcher_state() -> str:
    """How the watcher is doing, for `status`."""
    if WINDOWS:
        return "on" if running_watchers() else "OFF until the next login (`dlv-autostart install` starts it now)"
    active = systemctl("is-active", UNIT, check=False).stdout.strip()
    enabled = systemctl("is-enabled", UNIT, check=False).stdout.strip()
    return ("on" if active == "active" else f"OFF ({active})") + (
        "" if enabled == "enabled" else f", not started at login ({enabled})")


def server_state(serving: bool, playing: bool, watching: bool) -> str:
    """How the voice server is doing, for `status`: a server that is not running is no fault while the game is closed.

    Parameters
    ----------
    serving : bool
        Whether something answers on the voice server's port.
    playing : bool
        Whether the game is running.
    watching : bool
        Whether a watcher is running, which starts the server with the game.
    """
    if serving:
        return f"answering on port {PORT}"
    if not watching:
        return "not running"
    if playing:
        return f"not answering yet: it takes about a minute from the game's start (log: {LOG})"
    return "not running, as Deadlock is not: it starts when Deadlock does, and is ready about a minute later"


def watching() -> bool:
    """True if a watcher is running now."""
    if WINDOWS:
        return bool(running_watchers())
    return systemctl("is-active", UNIT, check=False).stdout.strip() == "active"


def status() -> None:
    """Print whether the watcher is set up and running, and what it would find now."""
    if not is_set_up():
        print("Starting with the game: not set up (`dlv-autostart install`)")
    else:
        print(f"Starting with the game: {watcher_state()}"
              f"; voice for an unknown hero: {saved_options().get('game_hero') or 'none'}, volume {volume()}")
    playing = game_is_running()
    print(f"Deadlock: {'running' if playing else 'not running'}")
    print(f"Voice server: {server_state(port_in_use(), playing, is_set_up() and watching())}")
    if training_is_running():
        print("A voice is being trained or measured: the voices are not started meanwhile")


def main() -> None:
    """Run `dlv-autostart`: install, remove or report on the watcher, or be the watcher."""
    from .heroes import HEROES

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=["install", "remove", "status", "run"])
    parser.add_argument("--game-hero", choices=[*HEROES, "none"], metavar="CODENAME",
                        help="the voice for a player whose hero is not known, or `none` for "
                             "not speaking such messages (the default)")
    parser.add_argument("--volume", type=int,
                        help="loudness, 0 to 100: the same setting as the slider under Audio in the "
                             "game's settings (default: as last set, or 50)")
    parser.add_argument("--quality", choices=[*QUALITIES, "auto"],
                        help="high: the voices in full precision. low: in half precision, for less video memory. "
                             "auto: what suits the card in use (default: as last chosen, or auto)")
    # Taken and ignored: start-up entries and scripts written before there were two qualities have it.
    parser.add_argument("--voices", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    options: Options = {"game_hero": args.game_hero, "quality": args.quality}
    if args.volume is not None and args.action in ("install", "run"):
        set_volume(args.volume)
    if args.action == "install":
        install(options)
    elif args.action == "remove":
        remove()
    elif args.action == "status":
        status()
    else:
        run(chosen_options(options))


if __name__ == "__main__":
    main()
