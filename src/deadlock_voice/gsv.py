"""Driving GPT-SoVITS (installed by engine.py) without its web UI.

GPT-SoVITS lives in its own checkout and Python environment under tools/.
Everything here talks to it through subprocesses, so this project never
imports torch. The steps mirror what the upstream web UI runs when you click
through its "1A/1B/1C" dataset tabs and its two training buttons. The settings
are in config/engine.yaml.
"""

from __future__ import annotations

import argparse
import base64
import collections
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx
import yaml

from . import config, gpu
from .dataset import dataset_dir, is_holdout, load_manifest
from .files import write_json
from .heroes import HEROES
from .paths import CONFIG_DIR, DATA_DIR, ENGINE_DIR, ENGINE_VENV, MODELS_DIR, SCRIPTS_DIR
from .system import own_group, stop_tree, venv_python

SETTINGS: dict[str, Any] = config.load("engine")
MODEL: dict[str, Any] = SETTINGS["model"]
TRAINING: dict[str, Any] = SETTINGS["training"]
SERVER: dict[str, Any] = SETTINGS["server"]
GIB: int = 2**30

GSV_DIR: Path = ENGINE_DIR
GSV_PYTHON: Path = venv_python(ENGINE_VENV)

VERSION: str = MODEL["version"]
CONV_HALF_PRECISION: bool = MODEL["conv_half_precision"]
# Every path to the engine's own files is relative to GSV_DIR, where its processes run.
HOT_DICT: str = MODEL["hot_dict"]
# A copy of upstream's pronunciation overrides from before ours were added.
PRISTINE_HOT_DICT: Path = (GSV_DIR / HOT_DICT).with_suffix(".upstream.rep")
PRETRAINED_DIR: str = MODEL["pretrained_dir"]
BERT_DIR: str = f"{PRETRAINED_DIR}/{MODEL['bert']}"
HUBERT_DIR: str = f"{PRETRAINED_DIR}/{MODEL['hubert']}"
SPEAKER_VERIFIER: str = f"{PRETRAINED_DIR}/{MODEL['speaker_verifier']}"
SOVITS_BASE: str = f"{PRETRAINED_DIR}/{MODEL['sovits_generator']}"
SOVITS_DISCRIMINATOR: str = f"{PRETRAINED_DIR}/{MODEL['sovits_discriminator']}"
GPT_BASE: str = f"{PRETRAINED_DIR}/{MODEL['gpt']}"
SOVITS_CONFIG: str = f"GPT_SoVITS/configs/s2{VERSION}.json"
GPT_CONFIG: str = MODEL["gpt_config"]

VRAM_FRACTION: str = str(TRAINING["vram_fraction"])
VRAM_RESERVE: int = int(TRAINING["vram_reserve_gib"] * GIB)
VRAM_CHECK_SECONDS: float = TRAINING["vram_check_seconds"]
VRAM_STRIKES: int = TRAINING["vram_strikes"]

SOVITS_EPOCHS: int = TRAINING["sovits"]["epochs"]
SOVITS_BATCH_SIZE: int = TRAINING["sovits"]["batch_size"]
SOVITS_SAVE_EVERY_EPOCHS: int = TRAINING["sovits"]["save_every_epochs"]
SOVITS_TRAIN_SETTINGS: dict[str, Any] = TRAINING["sovits"]["settings"]
GPT_EPOCHS: int = TRAINING["gpt"]["epochs"]
GPT_BATCH_SIZE: int = TRAINING["gpt"]["batch_size"]
GPT_SMALLEST_BATCH_SIZE: int = TRAINING["gpt"]["smallest_batch_size"]
GPT_SAVE_EVERY_EPOCHS: int = TRAINING["gpt"]["save_every_epochs"]
GPT_TRAIN_SETTINGS: dict[str, Any] = TRAINING["gpt"]["settings"]

SERVER_PORT: int = SERVER["port"]
MAX_VOICES: int = SERVER["max_voices"]
REQUEST_TIMEOUT_SECONDS: float = SERVER["request_timeout_seconds"]
STARTUP_TIMEOUT_SECONDS: float = SERVER["startup_timeout_seconds"]
VOICE_BYTES: int = int(SERVER["voice_gib"] * GIB)
VRAM_HEADROOM: int = int(SERVER["vram_headroom_gib"] * GIB)
VRAM_FLOOR: int = int(SERVER["vram_floor_gib"] * GIB)
RAM_VOICES: int = SERVER["ram_voices"]
RAM_FLOOR_GIB: float = SERVER["ram_floor_gib"]
HALF_VOICES: bool = SERVER["half_voices"]
MAX_VOICES_WITHOUT_HALF: int = SERVER["max_voices_without_half"]

# One letter of a spoken line: the letter, and where it starts and ends in seconds.
Letter = tuple[str, float, float]


def gsv_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Build the environment for a GPT-SoVITS subprocess, with `extra` set on top."""
    env = dict(os.environ)
    # Upstream scripts import `text`, `module`, ... as top-level packages.
    # gsv_site holds a sitecustomize.py that applies DLV_VRAM_FRACTION.
    env["PYTHONPATH"] = os.pathsep.join([str(GSV_DIR), str(GSV_DIR / "GPT_SoVITS"), str(SCRIPTS_DIR / "gsv_site")])
    env.setdefault("DLV_VRAM_FRACTION", VRAM_FRACTION)
    # One GPU (gpu.py picks it) from the very start of each process. Upstream
    # selects it only after start-up; the memory cap touches the GPU before
    # that, and a trainer that has seen a second device (a laptop's integrated
    # graphics) tries to train on both.
    for name, value in gpu.environment().items():
        env.setdefault(name, value)
    # Upstream opens text files without naming an encoding, which on Windows
    # would be read in the system's own code page.
    env["PYTHONUTF8"] = "1"
    # MIOpen (AMD's cuDNN) otherwise benchmarks conv algorithms for every new
    # input length, about 10 s per distinct utterance length.
    env["MIOPEN_FIND_MODE"] = "FAST"
    env.update(extra or {})
    return env


def card_number() -> str:
    """Give the number of the card in use, for the upstream scripts that choose one themselves."""
    return gsv_env()["CUDA_VISIBLE_DEVICES"]


def vram_use() -> tuple[int, int] | None:
    """Give (bytes used, bytes total) on the card the voices run on, or None if its driver does not say."""
    card = gpu.in_use()
    return (card.used, card.total) if card and card.used is not None else None


def logs_dir(hero: str) -> Path:
    """Give the folder in the engine's checkout that holds a hero's features and training runs."""
    return GSV_DIR / "logs" / hero


def run_script(script: str, *args: str, env: dict[str, str] | None = None) -> None:
    """Run a script in the engine's environment to completion, watching the card's memory while it runs.

    `script` is absolute or relative to the engine's folder, and `env` is set
    on top of `gsv_env()`.

    Raises
    ------
    SystemExit
        If the engine is not installed, or the job was stopped because the
        card's memory was nearly full.
    subprocess.CalledProcessError
        If the script failed.
    """
    if not GSV_PYTHON.is_file():
        raise SystemExit("GPT-SoVITS is not installed - run `uv run dlv-setup`")
    command = [str(GSV_PYTHON), "-s", script, *args]
    process = subprocess.Popen(command, cwd=GSV_DIR, env=gsv_env(env), **own_group())
    strikes = 0
    while True:
        try:
            code = process.wait(timeout=VRAM_CHECK_SECONDS)
            break
        except subprocess.TimeoutExpired:
            pass
        except BaseException:  # Ctrl+C here does not reach it, and it would train on
            stop_tree(process)
            raise
        vram = vram_use()
        strikes = strikes + 1 if vram and vram[1] - vram[0] < VRAM_RESERVE else 0
        if strikes >= VRAM_STRIKES:
            stop_tree(process)
            raise SystemExit(
                f"Stopped {Path(script).name}: video memory nearly full "
                f"({vram[0] / GIB:.1f} of {vram[1] / GIB:.0f} GiB in use). "
                "Close whatever else is using the card, or lower --batch-size."
            )
    if code != 0:
        raise subprocess.CalledProcessError(code, command)


def install_pronunciations() -> None:
    """Load our pronunciation overrides into GPT-SoVITS's English front end.

    Upstream reads `engdict-hot.rep` on every start and lets it override
    CMUdict. The file is rebuilt from upstream's own entries plus ours, so
    this is safe to call repeatedly.
    """
    if PRISTINE_HOT_DICT.is_file():
        upstream = PRISTINE_HOT_DICT.read_text(encoding="utf-8").splitlines()
    else:  # an engine from before dlv-setup, which is a git checkout
        upstream = subprocess.run(["git", "-C", str(GSV_DIR), "show", f"HEAD:{HOT_DICT}"],
                                  check=True, capture_output=True, encoding="utf-8").stdout.splitlines()
    ours = [
        line.strip()
        for line in (CONFIG_DIR / "pronunciations.rep").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    (GSV_DIR / HOT_DICT).write_text("\n".join(upstream + ours) + "\n", encoding="utf-8")


def write_train_list(hero: str) -> Path:
    """Write the `wav|speaker|lang|text` file GPT-SoVITS trains from.

    Left out: the holdout clips, and clips with a laugh or sigh in among the
    words, whose audio holds more than their transcript says.
    """
    path = dataset_dir(hero) / "train.list"
    lines = [
        f"{clip['wav']}|{hero}|en|{clip['tts_text'].replace('|', ' ')}"
        for clip in load_manifest(hero)
        if not is_holdout(clip["id"]) and not clip.get("sound")
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def prepare(hero: str, text_only: bool = False) -> Path:
    """Turn the train list into GPT-SoVITS features under tools/GPT-SoVITS/logs/<hero>.

    With `text_only`, just the phoneme step is redone, which is all that
    depends on the pronunciation overrides; the audio features take a few
    minutes. Returns the folder the features are in.
    """
    exp_dir = logs_dir(hero)
    exp_dir.mkdir(parents=True, exist_ok=True)
    install_pronunciations()
    common = {
        "inp_text": str(write_train_list(hero)),
        "inp_wav_dir": "",  # the list holds absolute paths
        "exp_name": hero,
        "opt_dir": f"logs/{hero}",
        "i_part": "0",
        "all_parts": "1",
        "_CUDA_VISIBLE_DEVICES": card_number(),
        "is_half": str(CONV_HALF_PRECISION),
        "version": VERSION,
    }

    print("== 1/4 phonemes")
    run_script("GPT_SoVITS/prepare_datasets/1-get-text.py", env={**common, "bert_pretrained_dir": BERT_DIR})
    # Upstream writes one file per GPU shard and the web UI merges them.
    (exp_dir / "2-name2text-0.txt").replace(exp_dir / "2-name2text.txt")
    if text_only:
        return exp_dir

    print("== 2/4 hubert features + 32 kHz audio")
    run_script("GPT_SoVITS/prepare_datasets/2-get-hubert-wav32k.py",
               env={**common, "cnhubert_base_dir": HUBERT_DIR, "sv_path": SPEAKER_VERIFIER})

    print("== 3/4 speaker embeddings")
    run_script("GPT_SoVITS/prepare_datasets/2-get-sv.py", env={**common, "sv_path": SPEAKER_VERIFIER})

    print("== 4/4 semantic tokens")
    run_script("GPT_SoVITS/prepare_datasets/3-get-semantic.py",
               env={**common, "pretrained_s2G": SOVITS_BASE, "s2config_path": SOVITS_CONFIG})
    shard = exp_dir / "6-name2semantic-0.tsv"
    (exp_dir / "6-name2semantic.tsv").write_text(
        "item_name\tsemantic_audio\n" + shard.read_text(encoding="utf-8"), encoding="utf-8"
    )
    shard.unlink()
    return exp_dir


def save_every(epochs: int, interval: int) -> int:
    """Give how often a trainer saves: every `interval` epochs, or only at the end.

    The last epoch has to be one that is saved, so the interval is used only
    when the number of epochs divides by it.
    """
    return interval if epochs % interval == 0 else epochs


def train_sovits(hero: str, epochs: int = SOVITS_EPOCHS, batch_size: int = SOVITS_BATCH_SIZE) -> Path:
    """Fine-tune the SoVITS half (timbre, the acoustic model) and return the final weights."""
    # Upstream's template is read with json, not files.read_json: a missing one must fail.
    settings = json.loads((GSV_DIR / SOVITS_CONFIG).read_text(encoding="utf-8"))
    settings["train"].update(
        SOVITS_TRAIN_SETTINGS,
        batch_size=batch_size,
        epochs=epochs,
        fp16_run=CONV_HALF_PRECISION,
        pretrained_s2G=SOVITS_BASE,
        pretrained_s2D=SOVITS_DISCRIMINATOR,
        save_every_epoch=save_every(epochs, SOVITS_SAVE_EVERY_EPOCHS),
        gpu_numbers=card_number(),
    )
    settings["model"]["version"] = VERSION
    settings["data"]["exp_dir"] = settings["s2_ckpt_dir"] = f"logs/{hero}"
    settings["save_weight_dir"] = weights_dir = f"SoVITS_weights_{VERSION}"
    settings["name"] = hero
    settings["version"] = VERSION
    fresh_dir(logs_dir(hero) / f"logs_s2_{VERSION}")
    (GSV_DIR / weights_dir).mkdir(exist_ok=True)
    settings_path = logs_dir(hero) / "tmp_s2.json"
    write_json(settings_path, settings)

    run_script("GPT_SoVITS/s2_train.py", "--config", str(settings_path))
    return latest_weights(GSV_DIR / weights_dir, f"{hero}_e{epochs}_s*.pth")


def prosody_lines(hero: str) -> str:
    """Name the phoneme file, in the hero's log folder, that the GPT half trains from.

    Every training line, unless the hero has a `train_slowest` share. Then it
    is that share of their lines, slowest first, with the lines too short to
    have a pace: a fast talker's model otherwise rushes short sentences past
    even the hero's own speed. The SoVITS half always trains on everything.
    """
    share = HEROES.get(hero, {}).get("train_slowest")
    if not share or share >= 1:
        return "2-name2text.txt"
    from . import prosody

    keep = prosody.slower_lines(hero, share)
    folder = logs_dir(hero)
    lines = (folder / "2-name2text.txt").read_text(encoding="utf-8").splitlines()
    slower = [line for line in lines if line.split("\t", 1)[0].removesuffix(".wav") in keep]
    (folder / "2-name2text-slower.txt").write_text("\n".join(slower) + "\n", encoding="utf-8")
    print(f"GPT half: training on the slower {len(slower)} of {len(lines)} lines", flush=True)
    return "2-name2text-slower.txt"


def train_gpt(hero: str, epochs: int = GPT_EPOCHS, batch_size: int = GPT_BATCH_SIZE) -> Path:
    """Fine-tune the GPT half (text to semantic tokens: prosody, accent) and return the final weights."""
    settings = yaml.safe_load((GSV_DIR / GPT_CONFIG).read_text(encoding="utf-8"))
    weights_dir = f"GPT_weights_{VERSION}"
    settings["train"].update(
        GPT_TRAIN_SETTINGS,
        batch_size=batch_size,
        epochs=epochs,
        save_every_n_epoch=save_every(epochs, GPT_SAVE_EVERY_EPOCHS),
        half_weights_save_dir=weights_dir,
        exp_name=hero,
    )
    settings["pretrained_s1"] = GPT_BASE
    settings["train_semantic_path"] = f"logs/{hero}/6-name2semantic.tsv"
    settings["train_phoneme_path"] = f"logs/{hero}/{prosody_lines(hero)}"
    settings["output_dir"] = f"logs/{hero}/logs_s1_{VERSION}"
    fresh_dir(GSV_DIR / settings["output_dir"])
    (GSV_DIR / weights_dir).mkdir(exist_ok=True)
    settings_path = logs_dir(hero) / "tmp_s1.yaml"
    settings_path.write_text(yaml.safe_dump(settings, default_flow_style=False), encoding="utf-8")

    run_script("GPT_SoVITS/s1_train.py", "--config_file", str(settings_path),
               env={"_CUDA_VISIBLE_DEVICES": card_number(), "hz": "25hz"})
    return latest_weights(GSV_DIR / weights_dir, f"{hero}-e{epochs}.ckpt")


def train_gpt_fitting(hero: str, epochs: int, batch_size: int) -> Path:
    """Run `train_gpt`, halving the batch when it fails.

    The GPT half's memory grows with the square of the longest clips in a
    batch. A hero with 20-30 s speeches (The Doorman) does not fit at a batch
    size that is fine for everyone else.
    """
    while True:
        try:
            return train_gpt(hero, epochs, batch_size)
        except subprocess.CalledProcessError:
            if batch_size <= GPT_SMALLEST_BATCH_SIZE:
                raise
            batch_size //= 2
            print(f"GPT fine-tune failed; trying again at batch size {batch_size}", flush=True)


def fresh_dir(directory: Path) -> None:
    """Empty a trainer's checkpoint folder.

    Both upstream trainers resume from whatever checkpoint they find there.
    A retrain here means new labels or settings, so it must start from the
    pretrained base, not continue the previous run.
    """
    shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir(parents=True)


def discard_checkpoints(hero: str, half: str) -> None:
    """Delete a finished trainer's resume checkpoints (2.8 GB a hero for both halves).

    They are only good for resuming, and a retrain never resumes (see
    `fresh_dir`). The weights themselves are in models/<hero>/ by now, and
    each saved epoch stays in GPT-SoVITS's own weight folders. `half` is
    upstream's name for it: "s2" for SoVITS, "s1" for GPT.
    """
    shutil.rmtree(logs_dir(hero) / f"logs_{half}_{VERSION}", ignore_errors=True)


def latest_weights(directory: Path, pattern: str) -> Path:
    """Give the newest file in `directory` that matches `pattern`, which a trainer has just written."""
    matches = sorted(directory.glob(pattern), key=lambda path: path.stat().st_mtime)
    if not matches:
        raise SystemExit(f"Training finished but no {pattern} in {directory}")
    return matches[-1]


def keep_weights(hero: str, trained: Path, name: str) -> Path:
    """Copy one half's trained weights to models/<hero>/<name>, where a voice is loaded from."""
    kept = MODELS_DIR / hero / name
    kept.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(trained, kept)
    return kept


def train(hero: str, sovits_epochs: int = SOVITS_EPOCHS, gpt_epochs: int = GPT_EPOCHS,
          batch_size: int = SOVITS_BATCH_SIZE, gpt_batch_size: int = GPT_BATCH_SIZE, gpt_only: bool = False) -> Path:
    """Label, prepare, fine-tune both halves, and collect the weights in models/<hero>/.

    Parameters
    ----------
    batch_size, gpt_batch_size : int
        Clips per step for the SoVITS half and for the GPT half.
    gpt_only : bool
        Redo the labels and the GPT half (text to prosody, a few minutes) and
        keep the trained SoVITS half: enough when only the transcripts'
        punctuation or pronunciations changed.

    Returns
    -------
    Path
        The hero's folder under models/, holding sovits.pth and gpt.ckpt.
    """
    # Relabel transcripts from how the clips are actually delivered, so that
    # punctuation is a dependable control (see prosody.py).
    from . import prosody

    if not (dataset_dir(hero) / "prosody.jsonl").is_file() or not gpt_only:
        prosody.measure(hero)
    prosody.build_labels(hero)
    out = MODELS_DIR / hero
    if gpt_only:
        if not (out / "sovits.pth").is_file():
            raise SystemExit(f"{hero} has no trained SoVITS half yet - train without --gpt-only")
        prepare(hero, text_only=True)
    else:
        prepare(hero)
        # Kept at once: if the GPT half then fails, `--gpt-only` can finish
        # the job without repeating the long half.
        keep_weights(hero, train_sovits(hero, sovits_epochs, batch_size), "sovits.pth")
        discard_checkpoints(hero, "s2")
    keep_weights(hero, train_gpt_fitting(hero, gpt_epochs, gpt_batch_size), "gpt.ckpt")
    discard_checkpoints(hero, "s1")
    print(f"-> {out}")
    return out


class GsvServer:
    """GPT-SoVITS's HTTP API with our additions (scripts/gsv_api.py), run as a child process.

    One process holds several heroes' weights on the video card at once, so
    that a change of speaker is a swap and not a second of reading from disk.
    `use()` picks who speaks. At most `max_voices` are held, fewer when the
    card is short of room: the voice used longest ago gives way. The server
    parks it in the computer's own memory if there is room (`parks`), from
    where it is back on the card in a fraction of the time.

    A second server, on another port, can run beside the first.
    """

    def __init__(self, port: int = SERVER_PORT, max_voices: int = MAX_VOICES, half_voices: bool = HALF_VOICES) -> None:
        self.url: str = f"http://127.0.0.1:{port}"
        self.port: int = port
        self.max_voices: int = max(1, max_voices)
        self.half_voices: bool = half_voices  # read when the server starts
        self.process: subprocess.Popen[bytes] | None = None
        self.speaker: str | None = None
        # hero -> (gpt weights, sovits weights), used longest ago first; `held` lists the heroes
        self.held_weights: collections.OrderedDict[str, tuple[str, str]] = collections.OrderedDict()
        self.http: httpx.Client = httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS)

    @property
    def log_file(self) -> Path:
        """Where the server's output goes."""
        return DATA_DIR / f"gsv_server_{self.port}.log"

    @staticmethod
    def weights(hero: str) -> tuple[str, str, bool]:
        """Give (gpt weights, sovits weights, fine-tuned?): the base model's if `hero` is not trained."""
        gpt, sovits = MODELS_DIR / hero / "gpt.ckpt", MODELS_DIR / hero / "sovits.pth"
        if gpt.is_file() and sovits.is_file():
            return str(gpt), str(sovits), True
        return GPT_BASE, SOVITS_BASE, False

    def start(self, hero: str, gpt: str | None = None, sovits: str | None = None) -> None:
        """Launch the server with `hero`'s weights, or explicit ones (absolute paths).

        Raises
        ------
        SystemExit
            If the engine was installed for another graphics card.
        FileNotFoundError
            If one of the weights is not there.
        RuntimeError
            If the server exits, or does not answer in time.
        """
        if gpu.missing_chip():
            raise SystemExit(f"The speech engine was installed for another graphics card and has no part for "
                             f"this one ({gpu.in_use().name}). Run ./install.sh (install.bat on Windows): "
                             "it adds the part and keeps the other.")
        install_pronunciations()
        if gpt is None or sovits is None:
            gpt, sovits, _ = self.weights(hero)
        for path in (gpt, sovits):
            # The engine runs in its own folder and quietly loads the base model
            # in place of a file it cannot find there, so a path relative to
            # anywhere else would be spoken with the wrong weights.
            if not (GSV_DIR / path).is_file():
                raise FileNotFoundError(f"no weights at {path} (give an absolute path)")
        settings = DATA_DIR / f"gsv_infer_{self.port}.yaml"  # per port: two servers can coexist
        settings.parent.mkdir(exist_ok=True)
        settings.write_text(yaml.safe_dump({"custom": {
            "version": VERSION,
            "device": gpu.device(),
            "is_half": CONV_HALF_PRECISION,
            "t2s_weights_path": gpt,
            "vits_weights_path": sovits,
            "bert_base_path": BERT_DIR,
            "cnhuhbert_base_path": HUBERT_DIR,  # upstream's own spelling
        }}), encoding="utf-8")
        log = self.log_file.open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            [str(GSV_PYTHON), "-s", str(SCRIPTS_DIR / "gsv_api.py"), "-a", "127.0.0.1",
             "-p", str(self.port), "-c", str(settings)],
            # Unbuffered: the voice server reads the log for how far the start is.
            cwd=GSV_DIR, env=gsv_env({
                "DLV_DEVICE": gpu.device(), "PYTHONUNBUFFERED": "1",
                # (What is set already wins, which is how a test turns parking off.)
                "DLV_RAM_VOICES": os.environ.get("DLV_RAM_VOICES", str(RAM_VOICES)),
                "DLV_RAM_FLOOR_GIB": os.environ.get("DLV_RAM_FLOOR_GIB", str(RAM_FLOOR_GIB)),
                "DLV_HALF_VOICES": os.environ.get("DLV_HALF_VOICES", str(int(self.half_voices))),
            }),
            stdout=log, stderr=subprocess.STDOUT,
        )
        self.speaker = hero
        self.held_weights = collections.OrderedDict({hero: (gpt, sovits)})
        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        while True:
            if self.process.poll() is not None:
                raise RuntimeError(f"GPT-SoVITS exited on start-up, see {log.name}")
            try:
                self.http.get(self.url + "/docs", timeout=2)
                self.keep_to_the_card()
                return
            except httpx.TransportError:
                if time.monotonic() > deadline:
                    raise RuntimeError(f"GPT-SoVITS did not come up, see {log.name}") from None
                time.sleep(0.5)

    def keep_to_the_card(self) -> None:
        """Hold fewer voices where half precision was asked for and the card cannot give what that saves."""
        if not self.half_voices:
            return
        if self.free_vram() == float("inf"):  # nothing to go by: one voice, which every card takes
            self.max_voices = 1
        elif not self.memory().get("half_voices"):
            self.max_voices = min(self.max_voices, MAX_VOICES_WITHOUT_HALF)

    @property
    def held(self) -> list[str]:
        """The heroes whose weights are on the card now, used longest ago first."""
        return list(self.held_weights)

    def use(self, hero: str) -> bool:
        """Make `hero` the speaker.

        Returns
        -------
        bool
            True if the weights had to be read from disk, which takes about a second.

        Raises
        ------
        RuntimeError
            If the weights could not be loaded, even with every other voice let go.
        """
        self.make_room(hero)
        if hero == self.speaker:
            return False
        gpt, sovits = self.held_weights.get(hero) or self.weights(hero)[:2]

        def load() -> httpx.Response:
            return self.http.get(f"{self.url}/voice", params={"gpt": gpt, "sovits": sovits})

        answer = load()
        if answer.status_code != 200 and len(self.held_weights) > 1:
            # Most likely it did not fit. Everyone else off the card, and once more.
            for other in [held for held in self.held_weights if held not in (hero, self.speaker)]:
                self.drop(other)
            answer = load()
        if answer.status_code != 200:
            raise RuntimeError(f"GPT-SoVITS could not load {hero}: {answer.text}")
        self.held_weights[hero] = (gpt, sovits)
        self.held_weights.move_to_end(hero)
        self.speaker = hero
        while len(self.held_weights) > self.max_voices:  # the last speaker could not give way until now
            self.drop(next(iter(self.held_weights)))
        return bool(answer.json()["loaded"])

    def has_room(self) -> bool:
        """Tell whether one more voice could be loaded without another giving way."""
        return len(self.held_weights) < self.max_voices and self.free_vram() >= VOICE_BYTES + VRAM_HEADROOM

    def parks(self) -> bool:
        """Tell whether a voice that left the card now would be parked in memory, not forgotten."""
        try:
            return bool(self.memory().get("parks"))
        except (httpx.HTTPError, ValueError):
            return False

    def takes_another(self) -> bool:
        """Tell whether a voice that is not held could be loaded without any voice being forgotten.

        Either there is room, or one held voice can be parked to make it. With
        only the speaker held, the new voice is on the card beside it for a moment.
        """
        if self.has_room():
            return True
        if not self.parks():
            return False
        if len(self.held_weights) > 1:
            return self.free_vram() >= VRAM_HEADROOM
        return self.free_vram() >= VOICE_BYTES + VRAM_FLOOR

    def make_room(self, hero: str) -> None:
        """Let go of the voices used longest ago, as far as needed, before `hero` speaks.

        Needed when `hero` has to be loaded and there is no room for one more
        (see `has_room`), and whenever the card is all but full: the game has
        grown since the voices were loaded.
        """
        def crowded() -> bool:
            return self.free_vram() < VRAM_FLOOR if hero in self.held_weights else not self.has_room()

        while len(self.held_weights) > 1 and crowded():
            oldest = next((held for held in self.held_weights if held not in (hero, self.speaker)), None)
            if oldest is None:
                return
            self.drop(oldest)

    def free_vram(self) -> float:
        """Give the bytes of video memory free on the card: no limit if nobody can say."""
        vram = vram_use()
        if vram is not None:
            return vram[1] - vram[0]
        try:  # AMD on Windows: PyTorch in the server may know
            return self.memory().get("free", float("inf"))
        except (httpx.HTTPError, ValueError):
            return float("inf")

    def drop(self, hero: str) -> None:
        """Take `hero`'s weights off the card, unless `hero` is the current speaker. The server may park them."""
        if hero == self.speaker or hero not in self.held_weights:
            return
        weights = self.held_weights.pop(hero)
        if weights not in self.held_weights.values():  # untrained heroes share the base model
            self.http.get(f"{self.url}/voice/drop", params={"gpt": weights[0], "sovits": weights[1]})

    def memory(self) -> dict[str, Any]:
        """Ask the server what it holds (`held`, `parked`), whether it `parks`, and PyTorch's bytes of video memory."""
        return self.http.get(self.url + "/voices").json()

    def takes(self, text: str, reference_wav: Path, reference_text: str, seed: int = -1, takes: int = 1,
              max_seconds: float | None = None, temperature: float = 1.0, top_k: int = 15,
              speed: float = 1.0) -> list[bytes]:
        """Synthesise `text` in the voice and delivery of the reference clip, `takes` times over.

        The takes are made together, in little more time than one; each is
        sampled on its own, so they differ as separate requests would.

        Parameters
        ----------
        reference_wav, reference_text : Path, str
            A clip of the hero, and what is said in it.
        seed : int
            The sampling seed; -1 for a new one each time.
        max_seconds : float, optional
            A take that runs past this is cut off there.
        temperature, top_k : float, int
            How freely the GPT half samples.
        speed : float
            Under 1 slows the speech down without lowering its pitch (the
            acoustic model is asked for more frames per sound), pauses included.

        Raises
        ------
        RuntimeError
            If the server refuses the request.
        """
        response = self.http.post(self.url + "/takes", json={
            "text": text,
            "text_lang": "en",
            "ref_audio_path": str(reference_wav),
            "prompt_text": reference_text,
            "prompt_lang": "en",
            "text_split_method": "cut0",  # chat lines are short; never split them
            "media_type": "wav",
            "seed": seed,
            "temperature": temperature,
            "top_k": top_k,
            "speed_factor": speed,
            # Upstream appends this much silence to every result (default
            # 0.3 s); pauses between sentences are added by the caller instead.
            "fragment_interval": 0.01,
            # Two faster ways through the GPT half that only NVIDIA cards have.
            # They sample in their own way, so a voice would not be the one
            # that was measured, and they hold a second copy of the model.
            "use_flash_attention": False,
            "use_cuda_graph": False,
            "takes": takes,
            "max_seconds": max_seconds,
        })
        if response.status_code != 200:
            raise RuntimeError(f"GPT-SoVITS refused the request: {response.text}")
        return [base64.b64decode(take) for take in response.json()["takes"]]

    def letters(self, wavs: list[bytes], text: str) -> list[list[list[Letter]]]:
        """Find where every letter is in each of `wavs`, all of which speak `text`.

        Returns
        -------
        list[list[list[Letter]]]
            For each wav, word by word, the letters of the word.

        Raises
        ------
        RuntimeError
            If the words could not be found in the sound.
        """
        response = self.http.post(self.url + "/letters", json={
            "text": text, "wavs": [base64.b64encode(wav).decode() for wav in wavs]})
        if response.status_code != 200:
            raise RuntimeError(f"the words could not be found in the sound: {response.text[:200]}")
        return [[[tuple(letter) for letter in word] for word in words] for words in response.json()["found"]]

    def stop(self) -> None:
        """Stop the server, if it is running."""
        if self.process and self.process.poll() is None:
            stop_tree(self.process, grace=10)


def main() -> None:
    """Run the `dlv-train` command."""
    parser = argparse.ArgumentParser(description="Fine-tune GPT-SoVITS on an extracted hero.")
    parser.add_argument("--hero", default="ratking")
    parser.add_argument("--sovits-epochs", type=int, default=SOVITS_EPOCHS)
    parser.add_argument("--gpt-epochs", type=int,
                        help=f"default: the hero's `gpt_epochs` in config/heroes.yaml, or {GPT_EPOCHS}")
    parser.add_argument("--batch-size", type=int, default=SOVITS_BATCH_SIZE,
                        help="clips per step for the SoVITS half. Video memory grows with it and "
                             "with clip length: 12 needs about 15 GiB on an hour of short lines "
                             "and overran a 24 GiB card on a hero with long ones")
    parser.add_argument("--gpt-batch-size", type=int, default=GPT_BATCH_SIZE,
                        help="clips per step for the GPT half, which needs far less memory")
    parser.add_argument("--gpt-only", action="store_true",
                        help="relabel and retrain only the GPT half (prosody); keeps the SoVITS half")
    args = parser.parse_args()
    gpt_epochs = args.gpt_epochs or HEROES.get(args.hero, {}).get("gpt_epochs", GPT_EPOCHS)
    train(args.hero, args.sovits_epochs, gpt_epochs, args.batch_size, args.gpt_batch_size, args.gpt_only)


if __name__ == "__main__":
    main()
