"""Start the voices with the game, and stop them when the game closes.

    uv run dlv-autostart install [--game-hero CODENAME] [--volume N] [--voices N]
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
import json
import os
import shlex
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from .addon import ADDON_DIR, PORT, game_is_running, set_volume, volume
from .paths import DATA_DIR, PROJECT_ROOT
from .system import WINDOWS, background, command_lines, file_name, stop_tree

UNIT = "deadlock-voice.service"
_UNIT_PATH = Path.home() / ".config" / "systemd" / "user" / UNIT
_SETTINGS = ADDON_DIR / "autostart.json"
LOG = DATA_DIR / "logs" / "game_server.log"
_WATCHER_LOG = DATA_DIR / "logs" / "watcher.log"  # Windows; on Linux the journal has it

# Windows: the programs started when this user logs in, and this one's name among them.
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_NAME = "DeadlockVoiceChat"

POLL = 3.0          # seconds between looks at the process list
GRACE = 20.0        # the game must be gone this long before the voices are stopped
RETRY = 60.0        # after the server stops by itself, wait this long before starting it again

# Programs that mean the video card is busy with training or measuring a voice.
# dlv-add-hero counts too: between two steps it holds no card memory for a
# moment, and the next step would then start beside the game.
_TRAINING = {"s1_train.py", "s2_train.py", "dlv-train", "dlv-eval", "dlv-add-hero",
             "deadlock_voice.gsv", "deadlock_voice.evaluate", "deadlock_voice.add_hero"}


def is_training(command: list[str]) -> bool:
    """True if this command line is one that trains or measures a voice (see `_TRAINING`)."""
    return any(file_name(word).removesuffix(".exe") in _TRAINING for word in command[:5])


def training_is_running() -> bool:
    """True if a voice is being trained or measured on this machine."""
    return any(is_training(command) for _, command in command_lines())


def port_in_use(port: int = PORT) -> bool:
    """True if something on this machine already answers on the voice server's port."""
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def decide(playing: bool, serving: bool, training: bool, gone_for: float, since_failure: float) -> str:
    """What the watcher should do now: "start", "stop" or "wait".

    `serving` is whether the server this watcher started is alive, `gone_for`
    how long the game has not been seen, `since_failure` how long ago the
    server last stopped by itself.
    """
    if playing and not serving:
        return "start" if not training and since_failure >= RETRY else "wait"
    if serving and not playing and gone_for >= GRACE:
        return "stop"
    return "wait"


def _is_windowless() -> bool:
    """True in the Python that opens no window, and has nowhere to print to."""
    return file_name(sys.executable) == "pythonw.exe"


def server_command(options: dict) -> list[str]:
    # Not pythonw.exe, which runs the watcher on Windows: a program without a
    # console gives every program it starts a new one, in a window over the game.
    # python.exe has one, hidden (system.background), that they all share.
    python = Path(sys.executable)
    command = [str(python.with_name("python.exe") if _is_windowless() else python), "-m", "deadlock_voice.server"]
    if options.get("game_hero"):
        command += ["--game-hero", options["game_hero"]]
    if options.get("voices") is not None:
        command += ["--voices", str(options["voices"])]
    return command


def run(options: dict) -> None:
    """Watch for the game for as long as this runs."""
    if _is_windowless():
        _WATCHER_LOG.parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = _WATCHER_LOG.open("w", encoding="utf-8", buffering=1)

    def say(text: str) -> None:
        print(f"{time.strftime('%H:%M:%S')} {text}", flush=True)

    server: subprocess.Popen | None = None
    last_seen = last_failure = float("-inf")
    said = None

    def leave(*_) -> None:
        if server is not None and server.poll() is None:
            say("Stopping the voices: the watcher is being stopped.")
            stop_tree(server, grace=25)  # it closes GPT-SoVITS and frees the card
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
        if action == "start" and port_in_use():
            action, note = "wait", "A voice server is already running on this machine: left to it."
        elif training:
            note = "Deadlock is running, but a voice is being trained here: the voices stay off."
        else:
            note = None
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
            stop_tree(server, grace=25)
            server = None
        time.sleep(POLL)


def _systemctl(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *args], check=check, capture_output=True, text=True)


def _saved() -> dict:
    return json.loads(_SETTINGS.read_text(encoding="utf-8")) if _SETTINGS.is_file() else {}


def unit_text(options: dict) -> str:
    # systemd splits a command at spaces and gives % and $ a meaning of their own.
    command = shlex.join([sys.executable, "-m", "deadlock_voice.autostart", "run", *server_command(options)[3:]])
    command = command.replace("%", "%%").replace("$", "$$")
    return f"""\
[Unit]
Description=Deadlock hero voices: the voice server, kept running while Deadlock is
Documentation={(PROJECT_ROOT / "docs/in-game.md").as_uri()}

[Service]
WorkingDirectory={str(PROJECT_ROOT).replace("%", "%%")}
ExecStart={command}
Environment=PYTHONUNBUFFERED=1
Restart=on-failure
RestartSec=15
TimeoutStopSec=40

[Install]
WantedBy=default.target
"""


def _has_systemd() -> bool:
    try:
        return subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True).returncode == 0
    except OSError:
        return False


def _watchers() -> list:
    """The watchers running now (Windows, which keeps no account of them itself)."""
    return [process for process, command in command_lines()
            if "deadlock_voice.autostart" in command and "run" in command and process.pid != os.getpid()]


def login_command() -> list[str]:
    """What Windows runs at login: the watcher, with the Python that opens no window.

    It carries no options, because Windows takes no more than 260 characters
    here; the watcher reads them from autostart.json.
    """
    return [str(Path(sys.executable).with_name("pythonw.exe")), "-m", "deadlock_voice.autostart", "run"]


def _install_windows() -> str:
    import winreg

    command = login_command()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
        winreg.SetValueEx(key, _RUN_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(command))
    for old in _watchers():
        stop_tree(old)
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, **background())
    return f"{_RUN_NAME} in your start-up programs"


def _install_linux(chosen: dict) -> str:
    _UNIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    _UNIT_PATH.write_text(unit_text(chosen), encoding="utf-8")
    _systemctl("daemon-reload")
    _systemctl("enable", UNIT)
    _systemctl("restart", UNIT)  # also how new code and new voices are picked up
    return str(_UNIT_PATH)


def is_set_up() -> bool:
    """True if the watcher starts at login."""
    if not WINDOWS:
        return _UNIT_PATH.is_file()
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            return bool(winreg.QueryValueEx(key, _RUN_NAME)[0])
    except OSError:
        return False


def install(options: dict) -> None:
    """Have the watcher start at every login, and start it now. `options` override what was chosen before."""
    if not WINDOWS and not _has_systemd():
        raise SystemExit("Starting with the game needs systemd's user services on Linux.\n"
                         "Without them, start `dlv-chat` yourself before the game.")
    chosen = {**_saved(), **{k: v for k, v in options.items() if v is not None}}
    if chosen.get("game_hero") == "none":  # back to: a player whose hero is not known is not spoken
        del chosen["game_hero"]
    # The loudness is not the watcher's to hold: the slider in the game's
    # settings changes it too, so it is kept in one place (addon.volume).
    earlier = chosen.pop("volume", None)  # chosen before this was so
    if earlier is not None and not (ADDON_DIR / "volume").is_file():
        set_volume(earlier)
    ADDON_DIR.mkdir(parents=True, exist_ok=True)
    _SETTINGS.write_text(json.dumps(chosen, indent=1) + "\n", encoding="utf-8")
    print(f"Installed {_install_windows() if WINDOWS else _install_linux(chosen)}")
    print("The voices now start when Deadlock starts and stop when it closes"
          + (f"; a player whose hero is not known speaks as {chosen['game_hero']}."
             if chosen.get("game_hero") else "; a player whose hero is not known is not spoken."))


def remove() -> None:
    if not is_set_up():
        print("Not installed.")
        return
    if WINDOWS:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, _RUN_NAME)
        for watcher in _watchers():
            stop_tree(watcher)
    else:
        _systemctl("disable", "--now", UNIT, check=False)
        _UNIT_PATH.unlink()
        _systemctl("daemon-reload", check=False)
    print("Removed: `dlv-chat` has to be started by hand again.")


def _state() -> str:
    """How the watcher is doing, for `status`."""
    if WINDOWS:
        return "on" if _watchers() else "OFF until the next login (`dlv-autostart install` starts it now)"
    active = _systemctl("is-active", UNIT, check=False).stdout.strip()
    enabled = _systemctl("is-enabled", UNIT, check=False).stdout.strip()
    return ("on" if active == "active" else f"OFF ({active})") + (
        "" if enabled == "enabled" else f", not started at login ({enabled})")


def status() -> None:
    if not is_set_up():
        print("Starting with the game: not set up (`dlv-autostart install`)")
    else:
        print(f"Starting with the game: {_state()}"
              f"; voice for an unknown hero: {_saved().get('game_hero') or 'none'}, volume {volume()}")
    print(f"Deadlock: {'running' if game_is_running() else 'not running'}")
    print(f"Voice server: {'answering on port ' + str(PORT) if port_in_use() else 'not running'}")
    if training_is_running():
        print("A voice is being trained or measured: the voices are not started meanwhile")


def main() -> None:
    from .heroes import HEROES

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=["install", "remove", "status", "run"])
    parser.add_argument("--game-hero", choices=[*HEROES, "none"], metavar="CODENAME",
                        help="the voice for a player whose hero is not known, or `none` for "
                             "not speaking such messages (the default)")
    parser.add_argument("--volume", type=int,
                        help="loudness, 0 to 100: the same setting as the slider under Audio in the "
                             "game's settings (default: as last set, or 100)")
    parser.add_argument("--voices", type=int, help="how many heroes' voices to keep on the video card "
                                                   "(0: what suits the card in use, 1, 6 or 12 by its memory)")
    args = parser.parse_args()
    options = {"game_hero": args.game_hero, "voices": args.voices}
    if args.volume is not None and args.action in ("install", "run"):
        set_volume(args.volume)
    if args.action == "install":
        install(options)
    elif args.action == "remove":
        remove()
    elif args.action == "status":
        status()
    else:
        run({**_saved(), **{k: v for k, v in options.items() if v is not None}})


if __name__ == "__main__":
    main()
