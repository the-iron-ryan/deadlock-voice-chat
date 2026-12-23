"""Install the speech engine, GPT-SoVITS, under tools/: the same on Linux and Windows.

    uv run dlv-setup [--gpu nvidia|amd|cpu]

    tools/GPT-SoVITS   upstream's code at a pinned commit, and its base models
    tools/gsv-venv     its Python 3.11 environment, with the PyTorch build for your card

Finished steps are skipped and downloads resume, so it can be run again at any
time. Neither conda nor git nor a compiler is needed.

Only English is spoken here. The packages upstream uses for Chinese, Japanese
and Korean alone are left out: several have to be compiled, which on Windows
would mean installing Visual Studio's build tools first.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from . import gpu
from .gsv import GSV_DIR, GSV_PYTHON, PRISTINE_HOT_DICT, HOT_DICT, gsv_env
from .paths import PROJECT_ROOT, TOOLS_DIR
from .system import WINDOWS, download, ensure_ffmpeg, uv

# The project moved here from RVC-Boss/GPT-SoVITS, which is now a fork.
_COMMIT = "6d51ffceafbf240145619af4c92408a6e54b7924"
_CODE = f"https://codeload.github.com/bilibili/GPT-SoVITS/zip/{_COMMIT}"
_CODE_MARK = GSV_DIR / ".dlv-commit"

_VENV = TOOLS_DIR / "gsv-venv"
_WINDOWS_11 = 22000  # its first build number
# PyTorch for Windows needs a newer Microsoft C++ runtime than many a PC has.
# The last release of this package for the engine's Python.
_WINDOWS_RUNTIME = "msvc-runtime==14.44.35112"

# Upstream requirements that are dropped or replaced by those below.
_LEFT_OUT = {
    # Chinese, Japanese and Korean only.
    "funasr", "g2pk2", "jieba_fast", "ko_pron", "modelscope", "opencc", "pyopenjtalk", "python_mecab_ko", "tojyutping",
    "gradio", "onnxruntime", "onnxruntime-gpu", "torchaudio",
}
# onnxruntime-gpu serves Chinese-only models; the CPU build satisfies the import.
# resampy is imported by the inference code but missing from requirements.txt.
# Upstream's bare "gradio<5" lets the resolver fall back to gradio 3 with an
# incompatible gradio-client, and gradio is imported even by headless scripts.
# faster-whisper is only used by scripts/gsv_eval.py.
_ADDED = ("onnxruntime", "soundfile", "resampy", "gradio>=4.44,<5", "faster-whisper")

_MODELS = "https://huggingface.co/lj1995/GPT-SoVITS/resolve/main/"
_MODEL_FILES = (
    "chinese-hubert-base/config.json",
    "chinese-hubert-base/preprocessor_config.json",
    "chinese-hubert-base/pytorch_model.bin",
    "chinese-roberta-wwm-ext-large/config.json",
    "chinese-roberta-wwm-ext-large/tokenizer.json",
    "chinese-roberta-wwm-ext-large/pytorch_model.bin",
    "s1v3.ckpt",
    "v2Pro/s2Gv2ProPlus.pth",
    "v2Pro/s2Dv2ProPlus.pth",
    "sv/pretrained_eres2netv2w24s4ep4.ckpt",
)
# Finds where in a spoken line a word is, for the bleeps (scripts/gsv_api.py).
_RECOGNISER = "wav2vec2_fairseq_base_ls960_asr_ls960.pth"
_RECOGNISER_URL = f"https://download.pytorch.org/torchaudio/models/{_RECOGNISER}"
_NLTK = "https://huggingface.co/XXXXRT/GPT-SoVITS-Pretrained/resolve/main/nltk_data.zip"

# Upstream imports jieba_fast, a compiled speed-up of jieba for Chinese, when it
# starts, whatever the language. jieba itself has the same functions.
_JIEBA_FAST = {
    "__init__.py": "from jieba import *  # noqa: F401,F403\nfrom jieba import setLogLevel  # noqa: F401\n",
    "posseg.py": "from jieba.posseg import *  # noqa: F401,F403\n",
}


def requirements(upstream: str) -> list[str]:
    """Upstream's requirements.txt without what English does not need, and with what it forgets."""
    kept = []
    for line in upstream.splitlines():
        line = line.split("#", 1)[0].strip()
        name = re.match(r"[A-Za-z0-9_.-]+", line)
        if line and not line.startswith("-") and name and name.group().lower() not in _LEFT_OUT:
            kept.append(line)
    return [*dict.fromkeys(kept), *_ADDED]


def choose_gpu(asked: str | None = None) -> tuple[str, gpu.Card | None]:
    """The make of card to install for, and the card if one was found."""
    nvidia, amd = gpu.largest(gpu.nvidia_cards()), gpu.largest(gpu.amd_cards())
    found = gpu.largest([card for card in (nvidia, amd) if card])
    if (asked or (found and found.make)) == "amd" and WINDOWS and sys.getwindowsversion().build < _WINDOWS_11:
        raise SystemExit("AMD cards need Windows 11: AMD's ROCm does not support Windows 10.")
    if (asked or (found and found.make)) == "nvidia" and nvidia and (0, 0) < nvidia.capability < gpu.OLDEST_NVIDIA:
        raise SystemExit(f"{nvidia.name} is too old for the PyTorch this uses: "
                         "it needs a GTX 16, an RTX 20 or a newer card.")
    if (asked or (found and found.make)) == "nvidia" and gpu.nvidia_driver_is_old():
        raise SystemExit(f"NVIDIA's driver is too old: this needs version {gpu.NVIDIA_DRIVER} or newer. "
                         "Update the driver, then run this again.")
    if asked:
        return asked, {"nvidia": nvidia, "amd": amd}.get(asked)
    if found:
        return found.make, found
    raise SystemExit(
        "No supported graphics card was found.\n"
        + ("This needs an NVIDIA card or an AMD card, with its maker's own driver installed.\n" if WINDOWS else
           "This needs an NVIDIA card with NVIDIA's driver, or an AMD card with the amdgpu driver.\n")
        + "If you have one, name it: `uv run dlv-setup --gpu nvidia`. "
          "`--gpu cpu` installs without a card, for trying things out: far too slow for a game.")


def install_code() -> None:
    """Upstream's files at the pinned commit. Models and training runs already in the folder stay."""
    if _CODE_MARK.is_file() and _CODE_MARK.read_text(encoding="ascii").strip() == _COMMIT:
        return
    if (GSV_DIR / ".git").is_dir():  # put there by this project's earlier setup script
        def git(*args: str) -> bytes:
            return subprocess.run(["git", "-C", str(GSV_DIR), *args], check=True, capture_output=True).stdout
        if git("rev-parse", "HEAD").decode().strip() == _COMMIT:
            PRISTINE_HOT_DICT.write_bytes(git("show", f"HEAD:{HOT_DICT}"))
            _CODE_MARK.write_text(_COMMIT + "\n", encoding="ascii")
            return
    archive = download(_CODE, TOOLS_DIR / "gpt-sovits.zip", "GPT-SoVITS")
    with zipfile.ZipFile(archive) as packed:
        for member in packed.infolist():
            inside = member.filename.split("/", 1)[1]  # without the archive's own top folder
            if not inside or member.is_dir():
                continue
            target = (GSV_DIR / inside).resolve()
            if not target.is_relative_to(GSV_DIR.resolve()):
                raise SystemExit(f"Unexpected path in the GPT-SoVITS archive: {member.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(packed.read(member))
    archive.unlink()
    shutil.copyfile(GSV_DIR / HOT_DICT, PRISTINE_HOT_DICT)
    _CODE_MARK.write_text(_COMMIT + "\n", encoding="ascii")


def _pip(*args: str) -> None:
    subprocess.run([uv(), "pip", "install", "--quiet", "--python", str(GSV_PYTHON), *args], check=True)


def install_packages(make: str, card: gpu.Card | None) -> None:
    if not GSV_PYTHON.is_file():
        subprocess.run([uv(), "venv", "--quiet", "--python", "3.11", str(_VENV)], check=True)
    packages, index = gpu.torch_packages(make, card, gpu.installed_chips() if make == "amd" else frozenset())
    print(f"  {packages[0]}; a few GB the first time", flush=True)
    _pip(*packages, "--index-url", index)
    print("  GPT-SoVITS's own requirements", flush=True)
    wanted = TOOLS_DIR / "gsv-requirements.txt"
    wanted.write_text("\n".join(requirements((GSV_DIR / "requirements.txt").read_text(encoding="utf-8"))) + "\n",
                      encoding="utf-8")
    _pip("-r", str(wanted), *([_WINDOWS_RUNTIME] if WINDOWS else []))
    where = subprocess.run(
        [str(GSV_PYTHON), "-c", "import importlib.util as u, sysconfig, json;"
         "print(json.dumps([bool(u.find_spec('jieba_fast')), sysconfig.get_paths()['purelib']]))"],
        check=True, capture_output=True, encoding="utf-8").stdout
    present, packages = json.loads(where)
    if not present:
        stand_in = Path(packages) / "jieba_fast"
        stand_in.mkdir()
        for name, text in _JIEBA_FAST.items():
            (stand_in / name).write_text(text, encoding="utf-8")
    gpu.remember(make)


def install_models() -> None:
    folder = GSV_DIR / "GPT_SoVITS" / "pretrained_models"
    for name in (*_MODEL_FILES, _RECOGNISER):
        target, done = folder / name, folder / (name + ".done")
        if not done.is_file():
            download(_RECOGNISER_URL if name == _RECOGNISER else _MODELS + name, target, name)
            done.touch()
    if not (_VENV / "nltk_data").is_dir():
        archive = download(_NLTK, TOOLS_DIR / "nltk_data.zip", "English word lists")
        with zipfile.ZipFile(archive) as packed:
            packed.extractall(_VENV)
        archive.unlink()


def is_installed() -> bool:
    """True if every step here has been finished for the pinned versions, and for the card that is here."""
    models = GSV_DIR / "GPT_SoVITS" / "pretrained_models"
    return (GSV_PYTHON.is_file() and gpu.torch_is_current() and not gpu.missing_chip()
            and (_VENV / "nltk_data").is_dir()
            and all((models / (name + ".done")).is_file() for name in (*_MODEL_FILES, _RECOGNISER))
            and (_CODE_MARK.is_file() or (GSV_DIR / ".git").is_dir()))


def setup(asked: str | None = None) -> None:
    ensure_ffmpeg()
    make, card = choose_gpu(asked)
    print(f"Graphics card: {card.name}, {card.total / 2**30:.0f} GB" if card else f"Installing for {make}, as asked")
    TOOLS_DIR.mkdir(exist_ok=True)
    print("== 1/4 GPT-SoVITS")
    install_code()
    print("== 2/4 Python packages")
    install_packages(make, card)
    print("== 3/4 Base models (about 1.8 GB)")
    install_models()
    print("== 4/4 Check")
    subprocess.run([str(GSV_PYTHON), "-s", str(PROJECT_ROOT / "scripts" / "gpu_smoke.py")], check=True, env=gsv_env())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--gpu", choices=["nvidia", "amd", "cpu"],
                        help="the make of graphics card to install for (default: what is found)")
    setup(parser.parse_args().gpu)


if __name__ == "__main__":
    main()
