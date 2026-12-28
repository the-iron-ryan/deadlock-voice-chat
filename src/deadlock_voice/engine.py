"""Install the speech engine, GPT-SoVITS, under tools/: the same on Linux and Windows.

    uv run dlv-setup [--gpu nvidia|amd|cpu]

    tools/GPT-SoVITS   upstream's code at a pinned commit, and its base models
    tools/gsv-venv     its Python 3.11 environment, with the PyTorch build for your card

Finished steps are skipped and downloads resume, so it can be run again at any
time. Neither conda nor git nor a compiler is needed. The pins and download
addresses are in config/engine.yaml.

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
from typing import Any

from . import config, gpu
from .gsv import GSV_DIR, GSV_PYTHON, HOT_DICT, PRETRAINED_DIR, PRISTINE_HOT_DICT, gsv_env
from .paths import ENGINE_VENV, SCRIPTS_DIR, TOOLS_DIR
from .system import WINDOWS, download, ensure_ffmpeg, uv

SETTINGS: dict[str, Any] = config.load("engine")
DOWNLOADS: dict[str, Any] = SETTINGS["downloads"]

GSV_COMMIT: str = SETTINGS["code"]["commit"]
GSV_ARCHIVE_URL: str = SETTINGS["code"]["archive_url"].format(commit=GSV_COMMIT)
# Holds the commit that was installed, once all of its files are in place.
COMMIT_MARK: Path = GSV_DIR / ".dlv-commit"

PYTHON_VERSION: str = SETTINGS["python"]["version"]
WINDOWS_RUNTIME: str = SETTINGS["python"]["windows_runtime"]
WINDOWS_11_BUILD: int = 22000  # its first build number

DROPPED_REQUIREMENTS: frozenset[str] = frozenset(config.words(SETTINGS["requirements"]["dropped"]))
ADDED_REQUIREMENTS: tuple[str, ...] = config.words(SETTINGS["requirements"]["added"])

BASE_MODELS_URL: str = DOWNLOADS["base_models_url"]
BASE_MODEL_FILES: tuple[str, ...] = tuple(DOWNLOADS["base_model_files"])
RECOGNISER_FILE: str = DOWNLOADS["recogniser_file"]
RECOGNISER_URL: str = DOWNLOADS["recogniser_url"] + RECOGNISER_FILE
MODEL_FILES: tuple[str, ...] = (*BASE_MODEL_FILES, RECOGNISER_FILE)
NLTK_URL: str = DOWNLOADS["nltk_url"]
NLTK_DIR: Path = ENGINE_VENV / "nltk_data"

# Upstream imports jieba_fast, a compiled speed-up of jieba for Chinese, when it
# starts, whatever the language. jieba itself has the same functions.
JIEBA_FAST_STAND_IN: dict[str, str] = {
    "__init__.py": "from jieba import *  # noqa: F401,F403\nfrom jieba import setLogLevel  # noqa: F401\n",
    "posseg.py": "from jieba.posseg import *  # noqa: F401,F403\n",
}


def requirements(upstream: str) -> list[str]:
    """List upstream's requirements.txt without what English does not need, and with what it forgets."""
    kept = []
    for line in upstream.splitlines():
        line = line.split("#", 1)[0].strip()
        name = re.match(r"[A-Za-z0-9_.-]+", line)
        if line and not line.startswith("-") and name and name.group().lower() not in DROPPED_REQUIREMENTS:
            kept.append(line)
    return [*dict.fromkeys(kept), *ADDED_REQUIREMENTS]


def choose_gpu(asked: str | None = None) -> tuple[str, gpu.Card | None]:
    """Choose the make of card to install for.

    Parameters
    ----------
    asked : str, optional
        The make the person named ("nvidia", "amd" or "cpu"), which comes
        before what is found.

    Returns
    -------
    tuple[str, gpu.Card | None]
        The make, and the card of that make if one was found.

    Raises
    ------
    SystemExit
        If no supported card was found and none was named, or the card, its
        driver or this version of Windows is too old for the make.
    """
    nvidia, amd = gpu.largest(gpu.nvidia_cards()), gpu.largest(gpu.amd_cards())
    found = gpu.largest([card for card in (nvidia, amd) if card])
    make = asked or (found.make if found else None)
    if make == "amd" and WINDOWS and sys.getwindowsversion().build < WINDOWS_11_BUILD:
        raise SystemExit("AMD cards need Windows 11: AMD's ROCm does not support Windows 10.")
    if make == "nvidia" and nvidia and (0, 0) < nvidia.capability < gpu.OLDEST_NVIDIA:
        raise SystemExit(f"{nvidia.name} is too old for the PyTorch this uses: "
                         "it needs a GTX 16, an RTX 20 or a newer card.")
    if make == "nvidia" and gpu.nvidia_driver_is_old():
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
    """Put upstream's files at the pinned commit in place; models and training runs in the folder stay."""
    if COMMIT_MARK.is_file() and COMMIT_MARK.read_text(encoding="ascii").strip() == GSV_COMMIT:
        return
    if (GSV_DIR / ".git").is_dir():  # an engine from before dlv-setup, which is a git checkout
        def git(*args: str) -> bytes:
            return subprocess.run(["git", "-C", str(GSV_DIR), *args], check=True, capture_output=True).stdout
        if git("rev-parse", "HEAD").decode().strip() == GSV_COMMIT:
            PRISTINE_HOT_DICT.write_bytes(git("show", f"HEAD:{HOT_DICT}"))
            COMMIT_MARK.write_text(GSV_COMMIT + "\n", encoding="ascii")
            return
    archive = download(GSV_ARCHIVE_URL, TOOLS_DIR / "gpt-sovits.zip", "GPT-SoVITS")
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
    COMMIT_MARK.write_text(GSV_COMMIT + "\n", encoding="ascii")


def pip_install(*args: str) -> None:
    """Install packages into the engine's environment; `args` are those of `uv pip install`."""
    subprocess.run([uv(), "pip", "install", "--quiet", "--python", str(GSV_PYTHON), *args], check=True)


def install_with_pip(*args: str) -> None:
    """Install packages with pip itself, which the engine's environment is given first.

    AMD's PyTorch brings `rocm-sdk-core`, which names one of its commands
    "amdclang++". Newer versions of uv refuse a package with such a name, and
    pip installs it.
    """
    pip_install("pip")
    subprocess.run([str(GSV_PYTHON), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *args],
                   check=True)


def install_packages(make: str, card: gpu.Card | None) -> None:
    """Make the engine's Python environment, with the PyTorch build for the card and upstream's requirements."""
    if not GSV_PYTHON.is_file():
        subprocess.run([uv(), "venv", "--quiet", "--python", PYTHON_VERSION, str(ENGINE_VENV)], check=True)
    packages, index = gpu.torch_packages(make, card, gpu.installed_chips() if make == "amd" else frozenset())
    print(f"  {packages[0]}; a few GB the first time", flush=True)
    (install_with_pip if make == "amd" else pip_install)(*packages, "--index-url", index)
    print("  GPT-SoVITS's own requirements", flush=True)
    wanted = TOOLS_DIR / "gsv-requirements.txt"
    wanted.write_text("\n".join(requirements((GSV_DIR / "requirements.txt").read_text(encoding="utf-8"))) + "\n",
                      encoding="utf-8")
    pip_install("-r", str(wanted), *([WINDOWS_RUNTIME] if WINDOWS else []))
    where = subprocess.run(
        [str(GSV_PYTHON), "-c", "import importlib.util as u, sysconfig, json;"
         "print(json.dumps([bool(u.find_spec('jieba_fast')), sysconfig.get_paths()['purelib']]))"],
        check=True, capture_output=True, encoding="utf-8").stdout
    present, site_packages = json.loads(where)
    if not present:
        stand_in = Path(site_packages) / "jieba_fast"
        stand_in.mkdir()
        for name, text in JIEBA_FAST_STAND_IN.items():
            (stand_in / name).write_text(text, encoding="utf-8")
    gpu.remember(make)


def download_mark(name: str) -> Path:
    """Give the empty file that says the download of a base model file finished."""
    return GSV_DIR / PRETRAINED_DIR / (name + ".done")


def install_models() -> None:
    """Download the base models and the English word lists that are not here yet."""
    for name in MODEL_FILES:
        if not download_mark(name).is_file():
            download(RECOGNISER_URL if name == RECOGNISER_FILE else BASE_MODELS_URL + name,
                     GSV_DIR / PRETRAINED_DIR / name, name)
            download_mark(name).touch()
    if not NLTK_DIR.is_dir():
        archive = download(NLTK_URL, TOOLS_DIR / "nltk_data.zip", "English word lists")
        with zipfile.ZipFile(archive) as packed:
            packed.extractall(ENGINE_VENV)
        archive.unlink()


def is_installed() -> bool:
    """Tell whether every step here has been finished for the pinned versions, and for the card that is here."""
    return (GSV_PYTHON.is_file() and gpu.torch_is_current() and not gpu.missing_chip()
            and NLTK_DIR.is_dir()
            and all(download_mark(name).is_file() for name in MODEL_FILES)
            and (COMMIT_MARK.is_file() or (GSV_DIR / ".git").is_dir()))


def setup(asked: str | None = None) -> None:
    """Install the engine, skipping the steps that are finished; `asked` is the make of card, if one was named."""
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
    subprocess.run([str(GSV_PYTHON), "-s", str(SCRIPTS_DIR / "gpu_smoke.py")], check=True, env=gsv_env())


def main() -> None:
    """Run the `dlv-setup` command."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--gpu", choices=["nvidia", "amd", "cpu"],
                        help="the make of graphics card to install for (default: what is found)")
    setup(parser.parse_args().gpu)


if __name__ == "__main__":
    main()
