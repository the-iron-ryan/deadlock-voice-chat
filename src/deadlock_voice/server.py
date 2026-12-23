"""The local server: a test chat page, and the listener for chat from inside the game.

    uv run dlv-chat        then open http://127.0.0.1:8765

The page speaks what you type in the chosen hero's voice
(`POST /api/speak {"hero": "ratking", "text": "..."}`). With the add-on
installed (`dlv-addon`), the game reports each chat message to
`GET /game/chat.png`, and the message is spoken through this machine's
speakers in the voice of the hero whose player wrote it (game.py).
"""

from __future__ import annotations

import argparse
import base64
import secrets
import struct
import threading
import time
import zlib
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from . import addon, gpu, weights
from .dataset import dataset_dir
from .game import GameChat, Speaker
from .gsv import GsvServer
from .heroes import HEROES, sampling, speed
from .voice import HeroVoice

_PAGE = Path(__file__).parent / "web" / "index.html"

gsv = GsvServer()
_gsv_lock = threading.Lock()  # one GPU, one synthesis at a time
_voices: dict[str, HeroVoice] = {}
_voices_lock = threading.Lock()
_game: GameChat | None = None
_speaker: Speaker | None = None
_options = {"game_hero": None}
# Sentences of different lengths: the first of each rough size is slow.
_WARM_UP = "Ready. Warming up the voice, give me a second. This one is a little longer than the others, so that long sentences are quick too."


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _png(width: int, height: int = 1) -> bytes:
    """A transparent picture of that many pixels."""
    rows = (b"\0" + b"\0" * 4 * width) * height
    return (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + _png_chunk(b"IDAT", zlib.compress(rows)) + _png_chunk(b"IEND", b""))


# What the game is given for its image request: one transparent pixel.
_PIXEL = _png(1)


def volume_width(volume: int) -> int:
    """How wide the picture is that tells the game the loudness is `volume` (0 to 100).

    The add-on can ask this machine for a picture and nothing else, and all
    it can tell about the picture it gets is its size. So the size is the
    answer: 16 pixels for 0 and 4 more for each step (dlv_settings.vts reads
    it back the same way).
    """
    return 16 + 4 * volume


def _available_heroes() -> list[str]:
    return [h for h in HEROES if (dataset_dir(h) / "manifest.jsonl").is_file()]


def _voice(hero: str) -> HeroVoice:
    with _voices_lock:
        if hero not in _voices:
            def synthesise(text: str, reference_wav: Path, reference_text: str, seed: int,
                           takes: int, longest: float) -> list[bytes]:
                with _gsv_lock:
                    gsv.use(hero)
                    return gsv.takes(text, reference_wav, reference_text, seed, takes, longest,
                                     speed=speed(hero), **sampling(hero))

            _voices[hero] = HeroVoice(hero, synthesise, locate=gsv.letters)
        return _voices[hero]


def _make_ready(heroes: list[str], still_wanted) -> None:
    """Have the voices of the heroes in the match on the video card before any of them speaks.

    For each: its weights (a second to read from disk, which the first
    message would otherwise wait for), and its three mood clips worked out
    (a tenth of a second or two each). One step at a time, so that a
    message that arrives meanwhile waits for one step at most. Voices the
    card has no room for are left to be loaded when they speak.
    """
    started, loaded = time.monotonic(), []
    for hero in heroes:
        with _gsv_lock:
            if not still_wanted():
                return
            if hero not in gsv.held and not gsv.has_room():
                continue
            if gsv.use(hero):
                loaded.append(hero)
        voice = _voice(hero)
        for clip in voice.level_references:
            with _gsv_lock:
                if not still_wanted():
                    return
                gsv.use(hero)
                gsv.takes("Hi.", clip["wav"], clip["tts_text"], max_seconds=1.0, speed=speed(hero))
    if loaded:
        print(f"[game] voices made ready in {time.monotonic() - started:.1f} s: "
              f"{', '.join(HEROES[h]['name'] for h in loaded)} ({len(gsv.held)} held)", flush=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    heroes = _available_heroes()
    if not heroes:
        raise SystemExit("No extracted heroes - run `dlv-extract --hero ratking` first")
    behind = weights.behind(heroes)
    if behind:
        print(f"Voices from another release than this version expects ({weights.RELEASE}): "
              f"{', '.join(HEROES[h]['name'] for h in behind)}. Run `uv run dlv-download`.")
    print("Starting GPT-SoVITS ...")
    gsv.start(heroes[0])
    print("Warming up (first synthesis compiles GPU kernels) ...")
    _voice(heroes[0]).synthesise(_WARM_UP)
    global _game, _speaker
    speaker = _speaker = Speaker(addon.volume())
    _game = GameChat(
        speak=lambda hero, text: _voice(hero).stream(text),
        voiced=lambda: [h for h in _available_heroes() if GsvServer.weights(h)[2]],
        fallback_hero=_options["game_hero"],
        speaker=speaker,
        pause=lambda hero: _voice(hero).sentence_pause,
        prepare=_make_ready,
    )
    print("Ready.")
    try:
        yield
    finally:
        speaker.close()
        gsv.stop()


app = FastAPI(lifespan=lifespan)


class SpeakRequest(BaseModel):
    hero: str
    text: str


@app.get("/", response_class=HTMLResponse)
def page() -> str:
    return _PAGE.read_text(encoding="utf-8")


@app.get("/api/heroes")
def heroes() -> list[dict]:
    return [
        {"id": h, "name": HEROES[h]["name"], "fine_tuned": GsvServer.weights(h)[2]}
        for h in _available_heroes()
    ]


@app.post("/api/speak")
def speak(request: SpeakRequest) -> dict:
    if request.hero not in _available_heroes():
        raise HTTPException(404, f"Unknown hero '{request.hero}'")
    if not request.text.strip():
        raise HTTPException(400, "Empty message")
    try:
        said = _voice(request.hero).say(request.text[:300])
    except RuntimeError as error:
        raise HTTPException(502, str(error)) from error
    return {
        "typed": said.typed,
        "spoken": said.spoken,
        "changes": said.changes,
        "source": said.source,
        "clip_id": said.clip_id,
        "clip_text": said.clip_text,
        "seconds": round(said.seconds, 2),
        "audio": "data:audio/wav;base64," + base64.b64encode(said.audio).decode(),
    }


@app.get("/game/chat.png")
def game_chat(t: str = "", s: str = "", n: int = 0, k: str = "", p: str = "", h: str = "",
              c: str = "", m: str = "", o: str = "", d: str = "", r: str = "") -> Response:
    """One chat row, reported by the add-on as an image request (the only request it can make).

    t token, s and n which loading of the chat panel and which row of it,
    k kind (text, ping, system), p player, h hero as the top bar names it,
    c channel, m the message, o whose side (self, ally, enemy); d and r are a
    debug build's description of the row's panels and the top bar's size.
    A row of kind `roster` is not chat: its m lists the heroes in the match.
    """
    if not secrets.compare_digest(t.encode(), addon.token().encode()):
        raise HTTPException(403, "This is for the game's add-on only")
    if _game is not None:
        _game.receive(s, n, k, p, h, m[:300], c, o)
    if d:
        log = addon.ADDON_DIR / "rows.log"
        with log.open("a", encoding="utf-8") as f:
            f.write(f"{k}\ttop bar players: {r}\t{d}\n")
    return Response(_PIXEL, media_type="image/png", headers={"Cache-Control": "no-store"})


_volume_settled: threading.Timer | None = None
_volume_sample: dict[str, bytes] = {}


def _play_volume_sample() -> None:
    """Say a few words at the loudness just chosen, so that the slider can be set by ear."""
    level = addon.volume()
    print(f"[game] chat voices set to {level}% in the game's settings", flush=True)
    if _speaker is None or level == 0:
        return
    try:
        hero = _options["game_hero"] or next(h for h in _available_heroes() if GsvServer.weights(h)[2])
        if hero not in _volume_sample:
            _volume_sample[hero] = _voice(hero).say("Voice check.").audio
        _speaker.play(_volume_sample[hero])
    except (RuntimeError, StopIteration, OSError) as error:
        print(f"[game] no sample of the new loudness: {error}", flush=True)


@app.get("/game/volume.png")
def game_volume(t: str = "", v: int | None = None, d: str = "") -> Response:
    """The settings slider's line to this server: ask the loudness, or set it with v (0 to 100).

    The answer is a picture whose width says what the loudness now is
    (`volume_width`). d is a debug build's note on what it found in the menu.
    """
    global _volume_settled
    if not secrets.compare_digest(t.encode(), addon.token().encode()):
        raise HTTPException(403, "This is for the game's add-on only")
    if v is not None and v != addon.volume():
        level = addon.set_volume(v)
        if _speaker is not None:
            _speaker.volume = level
        # The slider reports as it is dragged; the sample waits until it rests.
        if _volume_settled is not None:
            _volume_settled.cancel()
        _volume_settled = threading.Timer(0.5, _play_volume_sample)
        _volume_settled.daemon = True
        _volume_settled.start()
    if d:
        with (addon.ADDON_DIR / "rows.log").open("a", encoding="utf-8") as f:
            f.write(f"settings\t{d}\n")
    return Response(_png(volume_width(addon.volume()), 4), media_type="image/png",
                    headers={"Cache-Control": "no-store"})


@app.get("/game/recent")
def game_recent() -> list[dict]:
    """The last fifty chat rows the game reported and what was done with each."""
    return list(_game.recent) if _game is not None else []


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--game-hero", choices=list(HEROES), metavar="CODENAME",
                        help="in the game: the voice for a player whose hero is not known "
                             "(without this, such messages are not spoken)")
    parser.add_argument("--volume", type=int,
                        help="in the game: loudness, 0 to 100. Remembered, and the same setting as the "
                             "slider under Audio in the game's settings (default: as last set, or 100)")
    parser.add_argument("--voices", type=int, default=gsv.max_voices,
                        help="how many heroes' voices to keep on the video card at once, about 0.6 GiB "
                             "each (default %(default)s, a full match; fewer are kept if the card is short of room). "
                             "0: what suits the card in use, 1, 6 or 12 by its memory")
    args = parser.parse_args()
    _options.update(game_hero=args.game_hero)
    if args.volume is not None:
        addon.set_volume(args.volume)
    gsv.max_voices = args.voices if args.voices > 0 else gpu.suited_voices()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
