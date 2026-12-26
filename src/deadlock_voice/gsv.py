"""Driving GPT-SoVITS (installed by engine.py) without its web UI.

GPT-SoVITS lives in its own checkout and Python environment under tools/.
Everything here talks to it through subprocesses, so this project never
imports torch. The steps mirror what the upstream web UI runs when you click
through its "1A/1B/1C" dataset tabs and its two training buttons.
"""

from __future__ import annotations

import base64
import collections
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import httpx
import yaml

from . import gpu
from .dataset import dataset_dir, is_holdout, load_manifest
from .heroes import HEROES, gpt_share
from .paths import CONFIG_DIR, MODELS_DIR, PROJECT_ROOT, TOOLS_DIR
from .system import own_group, stop_tree, venv_python

GSV_DIR = TOOLS_DIR / "GPT-SoVITS"
GSV_PYTHON = venv_python(TOOLS_DIR / "gsv-venv")
# Upstream's own pronunciation overrides, and a copy from before ours were added.
HOT_DICT = "GPT_SoVITS/text/engdict-hot.rep"
PRISTINE_HOT_DICT = GSV_DIR / "GPT_SoVITS" / "text" / "engdict-hot.upstream.rep"

VERSION = "v2ProPlus"
# Half-precision convolutions segfaulted inside MIOpen when this was set up (torch
# 2.8, ROCm 6.4, RX 7900 XTX; not tried since), so everything with conv layers
# runs in fp32. The GPT half is a pure transformer and trains fine under 16-bit
# autocast. NVIDIA cards could do without this, but then a voice would not be
# the one that was measured.
CONV_HALF_PRECISION = False
# Paths below are relative to GSV_DIR, which every subprocess uses as its cwd.
_PRETRAINED = "GPT_SoVITS/pretrained_models"
_BERT = f"{_PRETRAINED}/chinese-roberta-wwm-ext-large"
_HUBERT = f"{_PRETRAINED}/chinese-hubert-base"
_SV = f"{_PRETRAINED}/sv/pretrained_eres2netv2w24s4ep4.ckpt"
_S2G = f"{_PRETRAINED}/v2Pro/s2Gv2ProPlus.pth"
_S2D = f"{_PRETRAINED}/v2Pro/s2Dv2ProPlus.pth"
_S1 = f"{_PRETRAINED}/s1v3.ckpt"
_S2_CONFIG = f"GPT_SoVITS/configs/s2{VERSION}.json"
_S1_CONFIG = "GPT_SoVITS/configs/s1longer-v2.yaml"
# The prosody half as the trainer left it; gpt.ckpt is made from it (blend_gpt).
_GPT_TRAINED = "gpt-trained.ckpt"


# The card that trains also draws the desktop. Two guards keep a job from
# starving it (see scripts/gsv_site/sitecustomize.py for what happened without):
# PyTorch in each subprocess may take at most this share of the card ...
VRAM_FRACTION = "0.75"
# ... and a job is stopped if the card as a whole, desktop and any game
# included, has less than this many bytes free.
VRAM_RESERVE = 2 * 2**30


def gsv_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for a GPT-SoVITS subprocess."""
    env = dict(os.environ)
    # Upstream scripts import `text`, `module`, ... as top-level packages.
    # gsv_site holds a sitecustomize.py that applies DLV_VRAM_FRACTION.
    env["PYTHONPATH"] = os.pathsep.join(
        [str(GSV_DIR), str(GSV_DIR / "GPT_SoVITS"), str(PROJECT_ROOT / "scripts" / "gsv_site")]
    )
    env.setdefault("DLV_VRAM_FRACTION", VRAM_FRACTION)
    # One GPU (gpu.py picks it) from the very start of each process. The upstream
    # scripts select it themselves, but only after start-up; the memory cap
    # touches the GPU before that, and a trainer that has already seen a
    # second device (a laptop's integrated graphics) tries to train on both.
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


def _card() -> str:
    """The number of the card in use, for the upstream scripts that choose one themselves."""
    return gsv_env()["CUDA_VISIBLE_DEVICES"]


def _vram() -> tuple[int, int] | None:
    """(bytes used, bytes total) on the card the voices run on, or None if its driver does not say."""
    card = gpu.in_use()
    return (card.used, card.total) if card and card.used is not None else None


def _run(script: str, *args: str, env: dict[str, str] | None = None) -> None:
    """Run a GPT-SoVITS script to completion, watching the card's memory while it runs."""
    if not GSV_PYTHON.is_file():
        raise SystemExit("GPT-SoVITS is not installed - run `uv run dlv-setup`")
    command = [str(GSV_PYTHON), "-s", script, *args]
    process = subprocess.Popen(command, cwd=GSV_DIR, env=gsv_env(env), **own_group())
    strikes = 0
    while True:
        try:
            code = process.wait(timeout=2)
            break
        except subprocess.TimeoutExpired:
            pass
        except BaseException:  # Ctrl+C here does not reach it, and it would train on
            stop_tree(process)
            raise
        vram = _vram()
        strikes = strikes + 1 if vram and vram[1] - vram[0] < VRAM_RESERVE else 0
        if strikes >= 2:  # two readings in a row: not a blip
            stop_tree(process)
            raise SystemExit(
                f"Stopped {Path(script).name}: video memory nearly full "
                f"({vram[0] / 2**30:.1f} of {vram[1] / 2**30:.0f} GiB in use). "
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
    else:  # installed by this project's earlier setup script, as a git checkout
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

    `text_only` redoes just the phoneme step, which is all that depends on the
    pronunciation overrides; the audio features take a few minutes.
    """
    exp_dir = GSV_DIR / "logs" / hero
    exp_dir.mkdir(parents=True, exist_ok=True)
    install_pronunciations()
    common = {
        "inp_text": str(write_train_list(hero)),
        "inp_wav_dir": "",  # the list holds absolute paths
        "exp_name": hero,
        "opt_dir": f"logs/{hero}",
        "i_part": "0",
        "all_parts": "1",
        "_CUDA_VISIBLE_DEVICES": _card(),
        "is_half": str(CONV_HALF_PRECISION),
        "version": VERSION,
    }

    print("== 1/4 phonemes")
    _run("GPT_SoVITS/prepare_datasets/1-get-text.py",
         env={**common, "bert_pretrained_dir": _BERT})
    # Upstream writes one file per GPU shard and the web UI merges them.
    (exp_dir / "2-name2text-0.txt").replace(exp_dir / "2-name2text.txt")
    if text_only:
        return exp_dir

    print("== 2/4 hubert features + 32 kHz audio")
    _run("GPT_SoVITS/prepare_datasets/2-get-hubert-wav32k.py",
         env={**common, "cnhubert_base_dir": _HUBERT, "sv_path": _SV})

    print("== 3/4 speaker embeddings")
    _run("GPT_SoVITS/prepare_datasets/2-get-sv.py", env={**common, "sv_path": _SV})

    print("== 4/4 semantic tokens")
    _run("GPT_SoVITS/prepare_datasets/3-get-semantic.py",
         env={**common, "pretrained_s2G": _S2G, "s2config_path": _S2_CONFIG})
    shard = exp_dir / "6-name2semantic-0.tsv"
    (exp_dir / "6-name2semantic.tsv").write_text(
        "item_name\tsemantic_audio\n" + shard.read_text(encoding="utf-8"), encoding="utf-8"
    )
    shard.unlink()
    return exp_dir


def train_sovits(hero: str, epochs: int = 8, batch_size: int = 8) -> Path:
    """Fine-tune the SoVITS half (timbre / acoustic model). Returns the final weights."""
    config = json.loads((GSV_DIR / _S2_CONFIG).read_text(encoding="utf-8"))
    config["train"].update(
        batch_size=batch_size,
        epochs=epochs,
        fp16_run=CONV_HALF_PRECISION,
        text_low_lr_rate=0.4,
        pretrained_s2G=_S2G,
        pretrained_s2D=_S2D,
        if_save_latest=True,
        if_save_every_weights=True,
        save_every_epoch=4 if epochs % 4 == 0 else epochs,  # the last epoch has to be one that is saved
        gpu_numbers=_card(),
        grad_ckpt=False,
        lora_rank="32",
    )
    config["model"]["version"] = VERSION
    config["data"]["exp_dir"] = config["s2_ckpt_dir"] = f"logs/{hero}"
    config["save_weight_dir"] = f"SoVITS_weights_{VERSION}"
    config["name"] = hero
    config["version"] = VERSION
    _fresh_dir(GSV_DIR / "logs" / hero / f"logs_s2_{VERSION}")
    (GSV_DIR / config["save_weight_dir"]).mkdir(exist_ok=True)
    config_path = GSV_DIR / "logs" / hero / "tmp_s2.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")

    _run("GPT_SoVITS/s2_train.py", "--config", str(config_path))
    return _latest(GSV_DIR / config["save_weight_dir"], f"{hero}_e{epochs}_s*.pth")


def _prosody_lines(hero: str) -> str:
    """The phoneme file, in the hero's log folder, that the GPT half trains from.

    Every training line, unless heroes.py gives the hero a `train_slowest`
    share. Then it is that share of their lines, slowest first, with the lines
    too short to have a pace: a fast talker's model otherwise rushes short
    sentences past even the hero's own speed. The SoVITS half always trains
    on everything.
    """
    share = HEROES.get(hero, {}).get("train_slowest")
    if not share or share >= 1:
        return "2-name2text.txt"
    from . import prosody

    keep = prosody.slower_lines(hero, share)
    folder = GSV_DIR / "logs" / hero
    lines = (folder / "2-name2text.txt").read_text(encoding="utf-8").splitlines()
    slower = [line for line in lines if line.split("\t", 1)[0].removesuffix(".wav") in keep]
    (folder / "2-name2text-slower.txt").write_text("\n".join(slower) + "\n", encoding="utf-8")
    print(f"GPT half: training on the slower {len(slower)} of {len(lines)} lines", flush=True)
    return "2-name2text-slower.txt"


def train_gpt(hero: str, epochs: int = 15, batch_size: int = 12) -> Path:
    """Fine-tune the GPT half (text -> semantic tokens: prosody, accent). Returns the final weights."""
    config = yaml.safe_load((GSV_DIR / _S1_CONFIG).read_text(encoding="utf-8"))
    weights_dir = f"GPT_weights_{VERSION}"
    config["train"].update(
        batch_size=batch_size,
        epochs=epochs,
        save_every_n_epoch=5 if epochs % 5 == 0 else epochs,
        if_save_every_weights=True,
        if_save_latest=True,
        if_dpo=False,
        half_weights_save_dir=weights_dir,
        exp_name=hero,
    )
    config["pretrained_s1"] = _S1
    config["train_semantic_path"] = f"logs/{hero}/6-name2semantic.tsv"
    config["train_phoneme_path"] = f"logs/{hero}/{_prosody_lines(hero)}"
    config["output_dir"] = f"logs/{hero}/logs_s1_{VERSION}"
    _fresh_dir(GSV_DIR / config["output_dir"])
    (GSV_DIR / weights_dir).mkdir(exist_ok=True)
    config_path = GSV_DIR / "logs" / hero / "tmp_s1.yaml"
    config_path.write_text(yaml.safe_dump(config, default_flow_style=False), encoding="utf-8")

    _run("GPT_SoVITS/s1_train.py", "--config_file", str(config_path),
         env={"_CUDA_VISIBLE_DEVICES": _card(), "hz": "25hz"})
    return _latest(GSV_DIR / weights_dir, f"{hero}-e{epochs}.ckpt")


def _fresh_dir(directory: Path) -> None:
    """Empty a trainer's checkpoint folder.

    Both upstream trainers resume from whatever checkpoint they find there.
    A retrain here means new labels or settings, so it must start from the
    pretrained base, not continue the previous run.
    """
    shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir(parents=True)


def _discard_checkpoints(hero: str, half: str) -> None:
    """Delete a finished trainer's resume checkpoints (2.8 GB a hero for both halves).

    They are only good for resuming, and a retrain never resumes (see
    `_fresh_dir`). The weights themselves are in models/<hero>/ by now, and
    each saved epoch stays in GPT-SoVITS's own weight folders.
    """
    shutil.rmtree(GSV_DIR / "logs" / hero / f"logs_{half}_{VERSION}", ignore_errors=True)


def _latest(directory: Path, pattern: str) -> Path:
    matches = sorted(directory.glob(pattern), key=lambda p: p.stat().st_mtime)
    if not matches:
        raise SystemExit(f"Training finished but no {pattern} in {directory}")
    return matches[-1]


def train(hero: str, sovits_epochs: int = 8, gpt_epochs: int = 15, batch_size: int = 8,
          gpt_batch_size: int = 12, gpt_only: bool = False) -> Path:
    """Label, prepare, fine-tune both halves, and collect the weights in models/<hero>/.

    `gpt_only` redoes the labels and the GPT half (text -> prosody, a few
    minutes) and keeps the trained SoVITS half: enough when only the
    transcripts' punctuation or pronunciations changed.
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
        sovits = train_sovits(hero, sovits_epochs, batch_size)
        # Kept at once: if the GPT half then fails, `--gpt-only` can finish
        # the job without repeating the long half.
        out.mkdir(parents=True, exist_ok=True)
        shutil.copy2(sovits, out / "sovits.pth")
        _discard_checkpoints(hero, "s2")
    gpt = _train_gpt_fitting(hero, gpt_epochs, gpt_batch_size)
    shutil.copy2(gpt, out / _GPT_TRAINED)
    _discard_checkpoints(hero, "s1")
    blend_gpt(hero)
    print(f"-> {out}")
    return out


def blend_gpt(hero: str, models_dir: Path = MODELS_DIR) -> Path:
    """Make models/<hero>/gpt.ckpt, the prosody half that is used, from the trained one.

    The trained weights are kept beside it as gpt-trained.ckpt. With the
    hero's `gpt_share` (heroes.py) below 1, gpt.ckpt is the base model moved
    that share of the way to them (scripts/gsv_blend.py); otherwise a copy.
    A hero whose gpt.ckpt is all there is (trained before this, or
    downloaded) has that taken as the trained weights.
    """
    out = models_dir / hero
    trained, used = out / _GPT_TRAINED, out / "gpt.ckpt"
    share = gpt_share(hero)
    source = trained if trained.is_file() else used
    if not source.is_file():
        raise SystemExit(f"{hero} has no trained prosody half yet - run dlv-train")
    if share == 1:
        if source is trained:
            shutil.copy2(trained, used)
        return used
    if not GSV_PYTHON.is_file():
        raise SystemExit("GPT-SoVITS is not installed - run `uv run dlv-setup`")
    making = used.with_suffix(".making")  # so a stop half-way leaves no broken gpt.ckpt
    blending = subprocess.run([str(GSV_PYTHON), "-s", str(PROJECT_ROOT / "scripts" / "gsv_blend.py"),
                               str(GSV_DIR / _S1), str(source), str(share), str(making)], env=gsv_env())
    if blending.returncode:  # the script has said why, e.g. the weights are a blend already
        making.unlink(missing_ok=True)
        raise SystemExit(blending.returncode)
    if source is used:
        used.rename(trained)
    making.replace(used)
    return used


def _train_gpt_fitting(hero: str, epochs: int, batch_size: int) -> Path:
    """train_gpt, halving the batch when it fails.

    The GPT half's memory grows with the square of the longest clips in a
    batch. A hero with 20-30 s speeches (The Doorman) does not fit at a batch
    size that is fine for everyone else.
    """
    while True:
        try:
            return train_gpt(hero, epochs, batch_size)
        except subprocess.CalledProcessError:
            if batch_size <= 3:
                raise
            batch_size //= 2
            print(f"GPT fine-tune failed; trying again at batch size {batch_size}", flush=True)


# What one more held voice takes on the card (measured: 0.77 GiB, see
# docs/in-game.md), and what is left free for the game and the desktop to grow
# into: a voice is not loaded into less room than both together. And if the
# card later fills to within VRAM_FLOOR all the same, voices are let go.
VOICE_BYTES = int(0.8 * 2**30)
VRAM_HEADROOM = int(1.5 * 2**30)
VRAM_FLOOR = int(0.75 * 2**30)


class GsvServer:
    """GPT-SoVITS's HTTP API with our additions (scripts/gsv_api.py), run as a child process.

    One process holds several heroes' weights on the video card at once, so
    that a change of speaker is a swap and not a second of reading from disk.
    `use()` picks who speaks. At most `max_voices` are held, fewer when the
    card is short of room: the voice used longest ago gives way.
    """

    def __init__(self, port: int = 9880, max_voices: int = 12):
        self._url = f"http://127.0.0.1:{port}"
        self._port = port
        self.max_voices = max(1, max_voices)
        self._process: subprocess.Popen | None = None
        self._hero: str | None = None
        # hero -> (gpt weights, sovits weights), used longest ago first
        self._held: collections.OrderedDict[str, tuple[str, str]] = collections.OrderedDict()
        self._http = httpx.Client(timeout=120)

    @staticmethod
    def weights(hero: str) -> tuple[str, str, bool]:
        """(gpt weights, sovits weights, fine-tuned?) - the base model if `hero` isn't trained."""
        gpt, sovits = MODELS_DIR / hero / "gpt.ckpt", MODELS_DIR / hero / "sovits.pth"
        if gpt.is_file() and sovits.is_file():
            return str(gpt), str(sovits), True
        return _S1, _S2G, False

    def start(self, hero: str, gpt: str | None = None, sovits: str | None = None) -> None:
        """Launch the server with `hero`'s weights, or explicit ones (absolute paths)."""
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
        config = PROJECT_ROOT / "data" / f"gsv_infer_{self._port}.yaml"  # per port: two servers can coexist
        config.parent.mkdir(exist_ok=True)
        config.write_text(yaml.safe_dump({"custom": {
            "version": VERSION,
            "device": gpu.device(),
            "is_half": CONV_HALF_PRECISION,
            "t2s_weights_path": gpt,
            "vits_weights_path": sovits,
            "bert_base_path": _BERT,
            "cnhuhbert_base_path": _HUBERT,
        }}), encoding="utf-8")
        log = (PROJECT_ROOT / "data" / f"gsv_server_{self._port}.log").open("w", encoding="utf-8")
        self._process = subprocess.Popen(
            [str(GSV_PYTHON), "-s", str(PROJECT_ROOT / "scripts" / "gsv_api.py"), "-a", "127.0.0.1",
             "-p", str(self._port), "-c", str(config)],
            cwd=GSV_DIR, env=gsv_env({"DLV_DEVICE": gpu.device()}), stdout=log, stderr=subprocess.STDOUT,
        )
        self._hero = hero
        self._held = collections.OrderedDict({hero: (gpt, sovits)})
        deadline = time.monotonic() + 180
        while True:
            if self._process.poll() is not None:
                raise RuntimeError(f"GPT-SoVITS exited on start-up, see {log.name}")
            try:
                self._http.get(self._url + "/docs", timeout=2)
                return
            except httpx.TransportError:
                if time.monotonic() > deadline:
                    raise RuntimeError(f"GPT-SoVITS did not come up, see {log.name}") from None
                time.sleep(0.5)

    @property
    def held(self) -> list[str]:
        """The heroes whose weights are on the card now, used longest ago first."""
        return list(self._held)

    def use(self, hero: str) -> bool:
        """Make `hero` the speaker. True if the weights had to be read from disk (about a second)."""
        self._make_room(hero)
        if hero == self._hero:
            return False
        gpt, sovits = self._held.get(hero) or self.weights(hero)[:2]
        answer = self._http.get(f"{self._url}/voice", params={"gpt": gpt, "sovits": sovits})
        if answer.status_code != 200 and len(self._held) > 1:
            # Most likely it did not fit. Everyone else off the card, and once more.
            for other in [h for h in self._held if h not in (hero, self._hero)]:
                self.drop(other)
            answer = self._http.get(f"{self._url}/voice", params={"gpt": gpt, "sovits": sovits})
        if answer.status_code != 200:
            raise RuntimeError(f"GPT-SoVITS could not load {hero}: {answer.text}")
        self._held[hero] = (gpt, sovits)
        self._held.move_to_end(hero)
        self._hero = hero
        while len(self._held) > self.max_voices:  # the last speaker could not give way until now
            self.drop(next(iter(self._held)))
        return bool(answer.json()["loaded"])

    def has_room(self) -> bool:
        """True if one more voice could be loaded without another giving way."""
        return len(self._held) < self.max_voices and self._free() >= VOICE_BYTES + VRAM_HEADROOM

    def _make_room(self, hero: str) -> None:
        """Before `hero` speaks: let go of the voices used longest ago, as far as needed.

        Needed when `hero` has to be loaded and there are `max_voices`
        already or the card has no room for one more, and whenever the card
        is all but full (the game has grown since the voices were loaded).
        """
        def crowded() -> bool:
            if hero in self._held:
                return self._free() < VRAM_FLOOR
            return len(self._held) >= self.max_voices or self._free() < VOICE_BYTES + VRAM_HEADROOM

        while len(self._held) > 1 and crowded():
            oldest = next((h for h in self._held if h not in (hero, self._hero)), None)
            if oldest is None:
                return
            self.drop(oldest)

    def _free(self) -> float:
        """Bytes of video memory free on the card; no limit if nobody can say."""
        vram = _vram()
        if vram is not None:
            return vram[1] - vram[0]
        try:  # AMD on Windows: PyTorch in the server may know
            return self.memory().get("free", float("inf"))
        except (httpx.HTTPError, ValueError):
            return float("inf")

    def drop(self, hero: str) -> None:
        """Take `hero`'s weights off the card (not the current speaker's)."""
        if hero == self._hero or hero not in self._held:
            return
        weights = self._held.pop(hero)
        if weights not in self._held.values():  # untrained heroes share the base model
            self._http.get(f"{self._url}/voice/drop", params={"gpt": weights[0], "sovits": weights[1]})

    def memory(self) -> dict:
        """What the server holds: `held` weights, and the bytes PyTorch has `allocated` and `reserved`."""
        return self._http.get(self._url + "/voices").json()

    def takes(self, text: str, reference_wav: Path, reference_text: str, seed: int = -1, takes: int = 1,
              max_seconds: float | None = None, temperature: float = 1.0, top_k: int = 15,
              speed: float = 1.0) -> list[bytes]:
        """Synthesise `text` in the voice and delivery of the reference clip, `takes` times over.

        Returns that many wavs. The takes are made together, in little more
        time than one; each is sampled on its own, so they differ as separate
        requests would. A take that runs past `max_seconds` is cut off there.

        `speed` under 1 slows the speech down without lowering its pitch (the
        acoustic model is asked for more frames per sound), pauses included.
        """
        response = self._http.post(self._url + "/takes", json={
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

    def letters(self, wavs: list[bytes], text: str) -> list[list[list[tuple[str, float, float]]]]:
        """Where in each of `wavs`, all speaking `text`, every letter is: (letter, start, end) in seconds, word by word."""
        response = self._http.post(self._url + "/letters", json={
            "text": text, "wavs": [base64.b64encode(wav).decode() for wav in wavs]})
        if response.status_code != 200:
            raise RuntimeError(f"the words could not be found in the sound: {response.text[:200]}")
        return [[[tuple(letter) for letter in word] for word in words] for words in response.json()["found"]]

    def stop(self) -> None:
        if self._process and self._process.poll() is None:
            stop_tree(self._process, grace=10)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Fine-tune GPT-SoVITS on an extracted hero.")
    parser.add_argument("--hero", default="ratking")
    parser.add_argument("--sovits-epochs", type=int, default=8)
    parser.add_argument("--gpt-epochs", type=int,
                        help="default: the hero's `gpt_epochs` in heroes.py, or 15")
    parser.add_argument("--batch-size", type=int, default=8,
                        help="clips per step for the SoVITS half. Video memory grows with it and "
                             "with clip length: 12 needs about 15 GiB on an hour of short lines "
                             "and overran a 24 GiB card on a hero with long ones")
    parser.add_argument("--gpt-batch-size", type=int, default=12,
                        help="clips per step for the GPT half, which needs far less memory")
    parser.add_argument("--gpt-only", action="store_true",
                        help="relabel and retrain only the GPT half (prosody); keeps the SoVITS half")
    parser.add_argument("--blend", action="store_true",
                        help="train nothing: remake the prosody half from the trained one at the "
                             "hero's `gpt_share` in heroes.py (seconds, no card needed)")
    args = parser.parse_args()
    if args.blend:
        print(f"-> {blend_gpt(args.hero)} ({gpt_share(args.hero):g} of the trained weights)")
        return
    gpt_epochs = args.gpt_epochs or HEROES.get(args.hero, {}).get("gpt_epochs", 15)
    train(args.hero, args.sovits_epochs, gpt_epochs, args.batch_size,
          args.gpt_batch_size, args.gpt_only)


if __name__ == "__main__":
    main()
