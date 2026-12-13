"""Start the voices with the game, and stop them when the game closes.

    uv run dlv-autostart install [--game-hero CODENAME] [--volume N] [--voices N]
    uv run dlv-autostart remove
    uv run dlv-autostart status
    uv run dlv-autostart run ...     what the installed service runs

`install` sets up a service of your own user account (systemd, so Linux) that
starts when you log in. It only watches: every few seconds it looks for the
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

UNIT = "deadlock-voice.service"
_UNIT_PATH = Path.home() / ".config" / "systemd" / "user" / UNIT
_SETTINGS = ADDON_DIR / "autostart.json"
LOG = DATA_DIR / "logs" / "game_server.log"

POLL = 3.0          # seconds between looks at the process list
GRACE = 20.0        # the game must be gone this long before the voices are stopped
RETRY = 60.0        # after the server stops by itself, wait this long before starting it again

# Programs that mean the video card is busy with training or measuring a voice.
# The queue runner counts too: between two heroes it holds no card memory for a
# moment (or rests on purpose), and the next job would then start beside the game.
_TRAINING = ("s1_train.py", "s2_train.py", "dlv-train", "dlv-eval", "run_queue.sh", "add_hero.sh")


def training_is_running() -> bool:
    """True if a voice is being trained or measured here (see `_TRAINING`)."""
    for cmdline in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            words = cmdline.read_bytes().split(b"\0")[:4]
        except OSError:
            continue
        if any(word.decode("utf-8", "replace").rsplit("/", 1)[-1] in _TRAINING for word in words):
            return True
    return False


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


def server_command(options: dict) -> list[str]:
    command = [sys.executable, "-m", "deadlock_voice.server"]
    if options.get("game_hero"):
        command += ["--game-hero", options["game_hero"]]
    if options.get("voices") is not None:
        command += ["--voices", str(options["voices"])]
    return command


def _stop(server: subprocess.Popen) -> None:
    """Ask the server to finish (it then closes GPT-SoVITS and frees the card); insist after a while."""
    server.terminate()
    try:
        server.wait(timeout=25)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(server.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        server.wait()


def run(options: dict) -> None:
    """Watch for the game for as long as this runs."""
    def say(text: str) -> None:
        print(f"{time.strftime('%H:%M:%S')} {text}", flush=True)

    server: subprocess.Popen | None = None
    last_seen = last_failure = float("-inf")
    said = None

    def leave(*_) -> None:
        if server is not None and server.poll() is None:
            say("Stopping the voices: the watcher is being stopped.")
            _stop(server)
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
                                          stderr=subprocess.STDOUT, start_new_session=True,
                                          env={**os.environ, "PYTHONUNBUFFERED": "1"})
        elif action == "stop":
            say("Deadlock has closed: stopping the voices.")
            _stop(server)
            server = None
        time.sleep(POLL)


def _systemctl(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *args], check=check, capture_output=True, text=True)


def _saved() -> dict:
    return json.loads(_SETTINGS.read_text(encoding="utf-8")) if _SETTINGS.is_file() else {}


def unit_text(options: dict) -> str:
    arguments = shlex.join(server_command(options)[3:])
    return f"""\
[Unit]
Description=Deadlock hero voices: the voice server, kept running while Deadlock is
Documentation=file://{PROJECT_ROOT}/docs/in-game.md

[Service]
WorkingDirectory={PROJECT_ROOT}
ExecStart={sys.executable} -m deadlock_voice.autostart run {arguments}
Environment=PYTHONUNBUFFERED=1
Restart=on-failure
RestartSec=15
TimeoutStopSec=40

[Install]
WantedBy=default.target
"""


def install(options: dict) -> None:
    """Write the service, start it now and at every login. `options` override what was chosen before."""
    if not sys.platform.startswith("linux") or subprocess.run(
            ["systemctl", "--user", "show-environment"], capture_output=True).returncode != 0:
        raise SystemExit("Starting with the game needs systemd's user services (Linux).\n"
                         "Elsewhere, start `dlv-chat` yourself before the game.")
    chosen = {**_saved(), **{k: v for k, v in options.items() if v is not None}}
    if chosen.get("game_hero") == "none":  # back to: a player whose hero is not known is not spoken
        del chosen["game_hero"]
    # The loudness is not the service's to hold: the slider in the game's
    # settings changes it too, so it is kept in one place (addon.volume).
    earlier = chosen.pop("volume", None)  # chosen before this was so
    if earlier is not None and not (ADDON_DIR / "volume").is_file():
        set_volume(earlier)
    ADDON_DIR.mkdir(parents=True, exist_ok=True)
    _SETTINGS.write_text(json.dumps(chosen, indent=1) + "\n", encoding="utf-8")
    _UNIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    _UNIT_PATH.write_text(unit_text(chosen), encoding="utf-8")
    _systemctl("daemon-reload")
    _systemctl("enable", UNIT)
    _systemctl("restart", UNIT)  # also how new code and new voices are picked up
    print(f"Installed {_UNIT_PATH}")
    print("The voices now start when Deadlock starts and stop when it closes"
          + (f"; a player whose hero is not known speaks as {chosen['game_hero']}."
             if chosen.get("game_hero") else "; a player whose hero is not known is not spoken."))


def remove() -> None:
    if not _UNIT_PATH.is_file():
        print("Not installed.")
        return
    _systemctl("disable", "--now", UNIT, check=False)
    _UNIT_PATH.unlink()
    _systemctl("daemon-reload", check=False)
    print(f"Removed {_UNIT_PATH}; `dlv-chat` has to be started by hand again.")


def status() -> None:
    if not _UNIT_PATH.is_file():
        print("Starting with the game: not set up (`dlv-autostart install`)")
    else:
        enabled = _systemctl("is-enabled", UNIT, check=False).stdout.strip()
        active = _systemctl("is-active", UNIT, check=False).stdout.strip()
        options = _saved()
        print(f"Starting with the game: {'on' if active == 'active' else 'OFF (' + active + ')'}"
              f"{'' if enabled == 'enabled' else ', not started at login (' + enabled + ')'}"
              f"; voice for an unknown hero: {options.get('game_hero') or 'none'}"
              f", volume {volume()}")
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
    parser.add_argument("--voices", type=int, help="how many heroes' voices to keep on the video card")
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
        run(options)


if __name__ == "__main__":
    main()
