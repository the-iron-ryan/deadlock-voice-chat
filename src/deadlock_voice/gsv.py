"""Driving GPT-SoVITS (installed by scripts/setup_gptsovits.sh) without its web UI.

GPT-SoVITS lives in its own checkout and Python environment under tools/.
Everything here talks to it through subprocesses, so this project never
imports torch. The steps mirror what the upstream web UI runs when you click
through its "1A/1B/1C" dataset tabs and its two training buttons.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

import httpx
import yaml

from .dataset import dataset_dir, is_holdout, load_manifest
from .heroes import HEROES
from .paths import MODELS_DIR, PROJECT_ROOT, TOOLS_DIR

GSV_DIR = TOOLS_DIR / "GPT-SoVITS"
GSV_PYTHON = TOOLS_DIR / "gsv-venv" / "bin" / "python"

VERSION = "v2ProPlus"
# Half-precision convolutions segfault inside MIOpen on this stack (torch 2.8,
# ROCm 6.4, RX 7900 XTX), so everything with conv layers runs in fp32. The GPT
# half is a pure transformer and trains fine under 16-bit autocast.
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
    # One GPU, the first, from the very start of each process. The upstream
    # scripts select it themselves, but only after start-up; the memory cap
    # touches the GPU before that, and a trainer that has already seen a
    # second device (a laptop's integrated graphics) tries to train on both.
    env.setdefault("CUDA_VISIBLE_DEVICES", "0")
    # MIOpen (AMD's cuDNN) otherwise benchmarks conv algorithms for every new
    # input length, about 10 s per distinct utterance length.
    env["MIOPEN_FIND_MODE"] = "FAST"
    env.update(extra or {})
    return env


def _vram() -> tuple[int, int] | None:
    """(bytes used, bytes total) on the largest video card, or None if the driver does not say."""
    cards = []
    for total in Path("/sys/class/drm").glob("card*/device/mem_info_vram_total"):
        try:
            cards.append((int(total.read_text()), int(total.with_name("mem_info_vram_used").read_text())))
        except (OSError, ValueError):
            pass
    if not cards:
        return None
    total, used = max(cards)
    return used, total


def _run(script: str, *args: str, env: dict[str, str] | None = None) -> None:
    """Run a GPT-SoVITS script to completion, watching the card's memory while it runs."""
    if not GSV_PYTHON.is_file():
        raise SystemExit("GPT-SoVITS is not installed - run scripts/setup_gptsovits.sh")
    command = [str(GSV_PYTHON), "-s", script, *args]
    # Its own process group, so a stop reaches the workers it spawns too.
    process = subprocess.Popen(command, cwd=GSV_DIR, env=gsv_env(env), start_new_session=True)
    strikes = 0
    while True:
        try:
            code = process.wait(timeout=2)
            break
        except subprocess.TimeoutExpired:
            pass
        vram = _vram()
        strikes = strikes + 1 if vram and vram[1] - vram[0] < VRAM_RESERVE else 0
        if strikes >= 2:  # two readings in a row: not a blip
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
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
    hot_dict = "GPT_SoVITS/text/engdict-hot.rep"
    upstream = subprocess.run(
        ["git", "-C", str(GSV_DIR), "show", f"HEAD:{hot_dict}"],
        check=True, capture_output=True, text=True,
    ).stdout.splitlines()
    ours = [
        line.strip()
        for line in (Path(__file__).parent / "pronunciations.rep").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    (GSV_DIR / hot_dict).write_text("\n".join(upstream + ours) + "\n", encoding="utf-8")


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
        "_CUDA_VISIBLE_DEVICES": "0",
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
    config = json.loads((GSV_DIR / _S2_CONFIG).read_text())
    config["train"].update(
        batch_size=batch_size,
        epochs=epochs,
        fp16_run=CONV_HALF_PRECISION,
        text_low_lr_rate=0.4,
        pretrained_s2G=_S2G,
        pretrained_s2D=_S2D,
        if_save_latest=True,
        if_save_every_weights=True,
        save_every_epoch=4,
        gpu_numbers="0",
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
    config_path.write_text(json.dumps(config))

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
    config = yaml.safe_load((GSV_DIR / _S1_CONFIG).read_text())
    weights_dir = f"GPT_weights_{VERSION}"
    config["train"].update(
        batch_size=batch_size,
        epochs=epochs,
        save_every_n_epoch=5,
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
    config_path.write_text(yaml.safe_dump(config, default_flow_style=False))

    _run("GPT_SoVITS/s1_train.py", "--config_file", str(config_path),
         env={"_CUDA_VISIBLE_DEVICES": "0", "hz": "25hz"})
    return _latest(GSV_DIR / weights_dir, f"{hero}-e{epochs}.ckpt")


def _fresh_dir(directory: Path) -> None:
    """Empty a trainer's checkpoint folder.

    Both upstream trainers resume from whatever checkpoint they find there.
    A retrain here means new labels or settings, so it must start from the
    pretrained base, not continue the previous run.
    """
    shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir(parents=True)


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
    gpt = _train_gpt_fitting(hero, gpt_epochs, gpt_batch_size)
    shutil.copy2(gpt, out / "gpt.ckpt")
    print(f"-> {out}")
    return out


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


class GsvServer:
    """GPT-SoVITS's own HTTP API (`api_v2.py`) run as a child process.

    One process holds one hero's weights at a time; `use()` swaps them.
    """

    def __init__(self, port: int = 9880):
        self._url = f"http://127.0.0.1:{port}"
        self._port = port
        self._process: subprocess.Popen | None = None
        self._hero: str | None = None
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
        install_pronunciations()
        if gpt is None or sovits is None:
            gpt, sovits, _ = self.weights(hero)
        config = PROJECT_ROOT / "data" / f"gsv_infer_{self._port}.yaml"  # per port: two servers can coexist
        config.parent.mkdir(exist_ok=True)
        config.write_text(yaml.safe_dump({"custom": {
            "version": VERSION,
            "device": "cuda",
            "is_half": CONV_HALF_PRECISION,
            "t2s_weights_path": gpt,
            "vits_weights_path": sovits,
            "bert_base_path": _BERT,
            "cnhuhbert_base_path": _HUBERT,
        }}))
        log = (PROJECT_ROOT / "data" / f"gsv_server_{self._port}.log").open("w")
        self._process = subprocess.Popen(
            [str(GSV_PYTHON), "-s", "api_v2.py", "-a", "127.0.0.1",
             "-p", str(self._port), "-c", str(config)],
            cwd=GSV_DIR, env=gsv_env(), stdout=log, stderr=subprocess.STDOUT,
        )
        self._hero = hero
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

    def use(self, hero: str) -> None:
        if hero == self._hero:
            return
        gpt, sovits, _ = self.weights(hero)
        for endpoint, path in (("set_gpt_weights", gpt), ("set_sovits_weights", sovits)):
            self._http.get(f"{self._url}/{endpoint}", params={"weights_path": path}).raise_for_status()
        self._hero = hero

    def tts(self, text: str, reference_wav: Path, reference_text: str, seed: int = -1,
            temperature: float = 1.0, top_k: int = 15, speed: float = 1.0) -> bytes:
        """Synthesise `text` in the voice and delivery of the reference clip; returns wav bytes.

        `speed` under 1 slows the speech down without lowering its pitch (the
        acoustic model is asked for more frames per sound), pauses included.
        """
        response = self._http.post(self._url + "/tts", json={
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
            "use_flash_attention": False,  # CUDA-only
        })
        if response.status_code != 200:
            raise RuntimeError(f"GPT-SoVITS refused the request: {response.text}")
        return response.content

    def stop(self) -> None:
        if self._process and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Fine-tune GPT-SoVITS on an extracted hero.")
    parser.add_argument("--hero", default="ratking")
    parser.add_argument("--sovits-epochs", type=int, default=8)
    parser.add_argument("--gpt-epochs", type=int, default=15)
    parser.add_argument("--batch-size", type=int, default=8,
                        help="clips per step for the SoVITS half. Video memory grows with it and "
                             "with clip length: 12 needs about 15 GiB on an hour of short lines "
                             "and overran a 24 GiB card on a hero with long ones")
    parser.add_argument("--gpt-batch-size", type=int, default=12,
                        help="clips per step for the GPT half, which needs far less memory")
    parser.add_argument("--gpt-only", action="store_true",
                        help="relabel and retrain only the GPT half (prosody); keeps the SoVITS half")
    args = parser.parse_args()
    train(args.hero, args.sovits_epochs, args.gpt_epochs, args.batch_size,
          args.gpt_batch_size, args.gpt_only)


if __name__ == "__main__":
    main()
