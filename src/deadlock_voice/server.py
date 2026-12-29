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
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypedDict

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from . import addon, config, gpu, weights
from .dataset import dataset_dir
from .game import GameChat, Row, Speaker, log
from .gsv import GsvServer
from .heroes import HEROES, sampling, speed
from .paths import PACKAGE_DIR
from .voice import HeroVoice

SETTINGS: dict[str, Any] = config.load("voice")["server"]

CHAT_PORT: int = config.load("voice")["chat_port"]
MAX_MESSAGE_CHARS: int = SETTINGS["max_message_chars"]
WARM_UP_TEXT: str = SETTINGS["warm_up_text"]
VOLUME_SAMPLE_TEXT: str = SETTINGS["volume_sample_text"]
VOLUME_SAMPLE_DELAY_SECONDS: float = SETTINGS["volume_sample_delay_seconds"]

# This machine only: /api/speak asks for no token, so it must not be reachable from outside.
HOST: str = "127.0.0.1"
PAGE: Path = PACKAGE_DIR / "web" / "index.html"

# How a loudness is written as a picture's width, which dlv_settings.vts reads back the same way.
VOLUME_WIDTH_BASE: int = 16
VOLUME_WIDTH_STEP: int = 4
VOLUME_PICTURE_HEIGHT: int = 4


@dataclass
class State:
    """What the running server holds besides the engine: the game's listener, its loudspeaker and the options."""

    game_chat: GameChat | None = None
    speaker: Speaker | None = None
    game_hero: str | None = None  # --game-hero: the voice for a player whose hero is not known
    refusal_said: bool = False  # whether a request with the wrong token has been written about
    volume_settled: threading.Timer | None = None  # plays the sample once the slider has come to rest
    volume_samples: dict[str, bytes] = field(default_factory=dict)  # the sample's wav, by hero


class HeroInfo(TypedDict):
    """One hero as the test page lists it."""

    id: str
    name: str
    fine_tuned: bool


class SpeakReply(TypedDict):
    """What the test page is told about a line it had spoken."""

    typed: str
    spoken: str
    changes: list[tuple[str, str]]  # each word that was read differently, and how
    source: str  # replay or tts
    clip_id: str
    clip_text: str
    seconds: float
    audio: str  # the wav, as a data: URL


gsv: GsvServer = GsvServer()
gsv_lock = threading.Lock()  # one GPU, one synthesis at a time
voices: dict[str, HeroVoice] = {}
voices_lock = threading.Lock()
state = State()


def png_chunk(kind: bytes, data: bytes) -> bytes:
    """Wrap `data` as one chunk of a PNG file, with its length and checksum."""
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def transparent_png(width: int, height: int = 1) -> bytes:
    """Make a transparent picture of that many pixels."""
    rows = (b"\0" + b"\0" * 4 * width) * height
    return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + png_chunk(b"IDAT", zlib.compress(rows)) + png_chunk(b"IEND", b""))


# What the game is given for its image request: one transparent pixel.
PIXEL: bytes = transparent_png(1)


def volume_width(volume: int) -> int:
    """Give the width of the picture that tells the game the loudness is `volume` (0 to 100).

    The add-on can ask this machine for a picture and nothing else, and all
    it can tell about the picture it gets is its size, so the size is the
    answer: 16 pixels for 0 and 4 more for each step.
    """
    return VOLUME_WIDTH_BASE + VOLUME_WIDTH_STEP * volume


def picture(data: bytes) -> Response:
    """Answer one of the game's image requests with a picture that is never cached."""
    return Response(data, media_type="image/png", headers={"Cache-Control": "no-store"})


def check_token(token: str) -> None:
    """Refuse, with a 403, a request that does not carry the add-on's token."""
    if not secrets.compare_digest(token.encode(), addon.token().encode()):
        if not state.refusal_said:
            # Said once: the game asks again every few seconds, and for every line of chat.
            state.refusal_said = True
            log("refused a request that carries another token than this install's add-on. If the game's chat "
                "is not spoken, the game is running another copy of the add-on: close Deadlock and run the "
                "installer again.")
        raise HTTPException(403, "This is for the game's add-on only")


def note_debug(line: str) -> None:
    """Add one line of a debug build's notes to the log beside the add-on."""
    with (addon.ADDON_DIR / "rows.log").open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def available_heroes() -> list[str]:
    """List the codenames of the heroes whose lines have been extracted."""
    return [h for h in HEROES if (dataset_dir(h) / "manifest.jsonl").is_file()]


def fine_tuned(hero: str) -> bool:
    """Whether the hero has trained weights of its own, and so a voice for the game."""
    return GsvServer.weights(hero)[2]


def hero_voice(hero: str) -> HeroVoice:
    """Give the hero's voice, which is built the first time it is asked for."""
    with voices_lock:
        if hero not in voices:
            def synthesise(text: str, reference_wav: Path, reference_text: str, seed: int,
                           takes: int, longest: float) -> list[bytes]:
                with gsv_lock:
                    gsv.use(hero)
                    return gsv.takes(text, reference_wav, reference_text, seed, takes, longest,
                                     speed=speed(hero), **sampling(hero))

            voices[hero] = HeroVoice(hero, synthesise, locate=gsv.letters)
        return voices[hero]


def make_ready(heroes: list[str], still_wanted: Callable[[], bool]) -> None:
    """Have the voices of the heroes in the match on the video card before any of them speaks.

    For each hero that means its weights, which the first message would
    otherwise wait a second for, and its three mood clips worked out. It is
    done one step at a time, so that a message that arrives meanwhile waits
    for one step at most, and it stops as soon as `still_wanted()` is false.
    Voices the card has no room for are left to be loaded when they speak.
    """
    started = time.monotonic()
    loaded: list[str] = []
    for hero in heroes:
        with gsv_lock:
            if not still_wanted():
                return
            if hero not in gsv.held and not gsv.has_room():
                continue
            if gsv.use(hero):
                loaded.append(hero)
        voice = hero_voice(hero)
        for clip in voice.level_references:
            with gsv_lock:
                if not still_wanted():
                    return
                gsv.use(hero)
                gsv.takes("Hi.", clip["wav"], clip["tts_text"], max_seconds=1.0, speed=speed(hero))
    if loaded:
        log(f"voices made ready in {time.monotonic() - started:.1f} s: "
            f"{', '.join(HEROES[h]['name'] for h in loaded)} ({len(gsv.held)} held)")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start the speech engine and the game's listener before the first request, and stop them at the end."""
    heroes = available_heroes()
    if not heroes:
        raise SystemExit("No extracted heroes - run `dlv-extract --hero ratking` first")
    behind = weights.behind(heroes)
    if behind:
        print(f"Voices from another release than this version expects ({weights.RELEASE}): "
              f"{', '.join(HEROES[h]['name'] for h in behind)}. Run `uv run dlv-download`.")
    print("Starting GPT-SoVITS ...")
    gsv.start(heroes[0])
    print("Warming up (first synthesis compiles GPU kernels) ...")
    hero_voice(heroes[0]).synthesise(WARM_UP_TEXT)
    speaker = state.speaker = Speaker(addon.volume())
    state.game_chat = GameChat(
        speak=lambda hero, text: hero_voice(hero).stream(text),
        voiced=lambda: [h for h in available_heroes() if fine_tuned(h)],
        fallback_hero=state.game_hero,
        speaker=speaker,
        pause=lambda hero: hero_voice(hero).sentence_pause,
        prepare=make_ready,
    )
    print("Ready.")
    try:
        yield
    finally:
        speaker.close()
        gsv.stop()


app = FastAPI(lifespan=lifespan)


class SpeakRequest(BaseModel):
    """A line for the test page: the hero's codename and what to say."""

    hero: str
    text: str


@app.get("/", response_class=HTMLResponse)
def page() -> str:
    """Serve the test chat page."""
    return PAGE.read_text(encoding="utf-8")


@app.get("/api/heroes", response_model=None)
def heroes() -> list[HeroInfo]:
    """List the heroes the test page can speak as."""
    return [{"id": h, "name": HEROES[h]["name"], "fine_tuned": fine_tuned(h)} for h in available_heroes()]


@app.post("/api/speak", response_model=None)
def speak(request: SpeakRequest) -> SpeakReply:
    """Speak a typed line in a hero's voice, and say how it was read along with the sound."""
    if request.hero not in available_heroes():
        raise HTTPException(404, f"Unknown hero '{request.hero}'")
    if not request.text.strip():
        raise HTTPException(400, "Empty message")
    try:
        said = hero_voice(request.hero).say(request.text[:MAX_MESSAGE_CHARS])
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
def game_chat(token: str = Query("", alias="t"), session: str = Query("", alias="s"),
              number: int = Query(0, alias="n"), kind: str = Query("", alias="k"),
              player: str = Query("", alias="p"), hero: str = Query("", alias="h"),
              channel: str = Query("", alias="c"), message: str = Query("", alias="m"),
              side: str = Query("", alias="o"), described: str = Query("", alias="d"),
              top_bar: str = Query("", alias="r")) -> Response:
    """Take one chat row, reported by the add-on as an image request (the only request it can make).

    On the wire each parameter is the single letter the add-on sends.

    Parameters
    ----------
    token : str
        `t`, the add-on's token.
    session, number : str, int
        `s` and `n`: which loading of the chat panel, and which row of it.
    kind : str
        `k`: text, ping or system. A row of kind `roster` is not chat: its
        message lists the heroes in the match.
    player, hero : str
        `p` and `h`: who wrote it, and their hero as the top bar names it.
    channel, message, side : str
        `c`, `m` and `o`: the channel, the words, and whose side (self, ally, enemy).
    described, top_bar : str
        `d` and `r`: a debug build's description of the row's panels and of the top bar's size.
    """
    check_token(token)
    if state.game_chat is not None:
        state.game_chat.receive(session, number, kind, player, hero, message[:MAX_MESSAGE_CHARS], channel, side)
    if described:
        note_debug(f"{kind}\ttop bar players: {top_bar}\t{described}")
    return picture(PIXEL)


def play_volume_sample() -> None:
    """Say a few words at the loudness just chosen, so that the slider can be set by ear."""
    level = addon.volume()
    log(f"chat voices set to {level}% in the game's settings")
    if state.speaker is None or level == 0:
        return
    try:
        hero = state.game_hero or next(h for h in available_heroes() if fine_tuned(h))
        if hero not in state.volume_samples:
            state.volume_samples[hero] = hero_voice(hero).say(VOLUME_SAMPLE_TEXT).audio
        state.speaker.play(state.volume_samples[hero])
    except (RuntimeError, StopIteration, OSError) as error:
        log(f"no sample of the new loudness: {error}")


@app.get("/game/volume.png")
def game_volume(token: str = Query("", alias="t"), volume: int | None = Query(None, alias="v"),
                described: str = Query("", alias="d")) -> Response:
    """Answer the settings slider, which asks the loudness or sets it with `v` (0 to 100).

    The answer is a picture whose width says what the loudness now is (see
    `volume_width`). `t` is the add-on's token, and `d` is a debug build's
    note on what it found in the menu.
    """
    check_token(token)
    if volume is not None and volume != addon.volume():
        level = addon.set_volume(volume)
        if state.speaker is not None:
            state.speaker.volume = level
        # The slider reports as it is dragged; the sample waits until it rests.
        if state.volume_settled is not None:
            state.volume_settled.cancel()
        state.volume_settled = threading.Timer(VOLUME_SAMPLE_DELAY_SECONDS, play_volume_sample)
        state.volume_settled.daemon = True
        state.volume_settled.start()
    if described:
        note_debug(f"settings\t{described}")
    return picture(transparent_png(volume_width(addon.volume()), VOLUME_PICTURE_HEIGHT))


@app.get("/game/recent", response_model=None)
def game_recent() -> list[Row]:
    """List the latest chat rows the game reported and what was done with each."""
    return list(state.game_chat.recent) if state.game_chat is not None else []


def main() -> None:
    """Run the server from the command line (`dlv-chat`)."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=CHAT_PORT)
    parser.add_argument("--game-hero", choices=list(HEROES), metavar="CODENAME",
                        help="in the game: the voice for a player whose hero is not known "
                             "(without this, such messages are not spoken)")
    parser.add_argument("--volume", type=int,
                        help="in the game: loudness, 0 to 100. Remembered, and the same setting as the "
                             "slider under Audio in the game's settings (default: as last set, or 50)")
    parser.add_argument("--voices", type=int, default=gsv.max_voices,
                        help="how many heroes' voices to keep on the video card at once, about 0.6 GiB "
                             "each (default %(default)s, a full match; fewer are kept if the card is short of room). "
                             "0: what suits the card in use, 1, 6 or 12 by its memory")
    args = parser.parse_args()
    state.game_hero = args.game_hero
    if args.volume is not None:
        addon.set_volume(args.volume)
    gsv.max_voices = args.voices if args.voices > 0 else gpu.suited_voices()
    uvicorn.run(app, host=HOST, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
