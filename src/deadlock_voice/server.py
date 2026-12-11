"""Local test chat: a web page that speaks what you type in the chosen hero's voice.

    uv run dlv-chat        then open http://127.0.0.1:8765

This is also the service boundary for a future in-game companion:
`POST /api/speak {"hero": "ratking", "text": "..."}`.
"""

from __future__ import annotations

import argparse
import base64
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from . import weights
from .dataset import dataset_dir
from .gsv import GsvServer
from .heroes import HEROES, speed
from .voice import HeroVoice

_PAGE = Path(__file__).parent / "web" / "index.html"

gsv = GsvServer()
_gsv_lock = threading.Lock()  # one GPU, one synthesis at a time
_voices: dict[str, HeroVoice] = {}


def _available_heroes() -> list[str]:
    return [h for h in HEROES if (dataset_dir(h) / "manifest.jsonl").is_file()]


def _voice(hero: str) -> HeroVoice:
    if hero not in _voices:
        def synthesise(text: str, reference_wav: Path, reference_text: str, seed: int) -> bytes:
            with _gsv_lock:
                gsv.use(hero)
                return gsv.tts(text, reference_wav, reference_text, seed, speed=speed(hero))

        _voices[hero] = HeroVoice(hero, synthesise)
    return _voices[hero]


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
    _voice(heroes[0]).say("Warming up the voice, give me a second.")
    print("Ready.")
    try:
        yield
    finally:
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
