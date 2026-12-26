"""Published voices: fetching a release from Hugging Face, and publishing one.

    uv run dlv-download               every hero in heroes.py
    uv run dlv-download --hero haze   one hero (repeat for more)
    uv run dlv-upload                 publish what is in models/ (maintainers)

A voice is three files in models/<hero>/: the two halves of the fine-tuned
model, and delivery.json, which records how each of the hero's lines was
measured to be delivered (dataset.punctuate), so that a reference clip is
described to the model the way it was where the voice was tuned. No audio and
no line text is published: the clips come out of your own copy of the game
(`dlv-extract`).

A release is a git tag on the Hugging Face repository and is never changed
once published. RELEASE names the one this version of the code expects. The
reference clips and pauses in heroes.py were tuned against those weights, so
the two move together: to publish new voices, raise RELEASE, run
`dlv-upload`, and commit the new RELEASE with the settings that go with it.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import sys
from pathlib import Path

from huggingface_hub import CommitOperationAdd, HfApi, hf_hub_download
from huggingface_hub.errors import RepositoryNotFoundError, RevisionNotFoundError

from .dataset import dataset_dir
from .heroes import HEROES
from .paths import MODELS_DIR

REPO = "the-iron-ryan/deadlock-voice-chat"
RELEASE = "v2"

WEIGHTS = ("gpt.ckpt", "sovits.pth")
DELIVERY = "delivery.json"
FILES = (*WEIGHTS, DELIVERY)

# models/<hero>/release.json: which release the hero's files are, and what
# they looked like then. Written after a download or an upload. Files that no
# longer match it were trained here since, and a download leaves those alone.
_MARKER = "release.json"


def _listing(repo: str, revision: str) -> dict:
    """{path: file entry} for everything in `repo` at `revision` (a tag, or "main")."""
    try:
        info = HfApi().model_info(repo, revision=revision, files_metadata=True)
    except RevisionNotFoundError:
        raise SystemExit(f"{repo} has no release {revision} (yet).") from None
    except RepositoryNotFoundError:
        raise SystemExit(f"Hugging Face has no repository {repo} that you can see.") from None
    return {entry.rfilename: entry for entry in info.siblings}


@functools.cache
def _hash(path: Path, size: int, modified: int, algorithm: str) -> str:
    # Git names a file by the SHA-1 of a short header and its contents.
    digest = hashlib.new(algorithm, b"blob %d\0" % size if algorithm == "sha1" else b"")
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _digest(path: Path, algorithm: str = "sha256") -> str:
    stat = path.stat()
    return _hash(path, stat.st_size, stat.st_mtime_ns, algorithm)


def _is_published(path: Path, entry) -> bool:
    """True if `path` holds exactly the file the repository lists as `entry`."""
    if not path.is_file() or path.stat().st_size != entry.size:
        return False
    if entry.lfs:  # large files are listed by SHA-256, small ones by git's own hash
        return _digest(path) == entry.lfs.sha256
    return _digest(path, "sha1") == entry.blob_id


def _marker(folder: Path) -> dict:
    path = folder / _MARKER
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _write_marker(folder: Path, repo: str, release: str) -> None:
    files = {}
    for name in FILES:
        stat = (folder / name).stat()
        files[name] = {"sha256": _digest(folder / name), "size": stat.st_size,
                       "mtime_ns": stat.st_mtime_ns}
    marker = {"repo": repo, "release": release, "files": files}
    if _marker(folder) != marker:
        (folder / _MARKER).write_text(json.dumps(marker, indent=1) + "\n", encoding="utf-8")


def _row(hero: str, text: str) -> None:
    print(f"  {HEROES[hero]['name']:14s} {text}")


def _untouched(folder: Path, marker: dict) -> bool:
    """True if the files in `folder` are still the ones `marker` was written for (by size and date)."""
    return all(
        (folder / name).is_file()
        and (folder / name).stat().st_size == was["size"]
        and (folder / name).stat().st_mtime_ns == was["mtime_ns"]
        for name, was in marker["files"].items()
    )


def behind(heroes: list[str], models_dir: Path = MODELS_DIR) -> list[str]:
    """Heroes whose downloaded voice is from a different release than RELEASE.

    Goes by release.json and the files' sizes and dates, so it is quick enough
    to run whenever the chat starts. Voices trained here are never listed.
    """
    return [hero for hero in heroes if state(hero, models_dir) == "behind"]


def state(hero: str, models_dir: Path = MODELS_DIR) -> str:
    """What is in models/<hero>/: "missing", "current" (this release, as downloaded),
    "behind" (an earlier release, as downloaded) or "own" (trained here, or changed since)."""
    folder = models_dir / hero
    if not all((folder / name).is_file() for name in WEIGHTS):
        return "missing"
    marker = _marker(folder)
    if marker.get("fetching"):  # a download that was broken off: to be finished
        return "behind"
    if not marker or marker["repo"] != REPO or not _untouched(folder, marker):
        return "own"
    return "current" if marker["release"] == RELEASE else "behind"


# What a voice comes to when the release cannot be asked (no network).
VOICE_DOWNLOAD = 330_000_000


def sizes(heroes: list[str], repo: str = REPO, release: str = RELEASE, timeout: float = 10.0) -> dict[str, int]:
    """Bytes to download for each hero's voice, as the release lists them; a round figure without a network."""
    try:
        info = HfApi().model_info(repo, revision=release, files_metadata=True, timeout=timeout)
        listed = {entry.rfilename: entry.size or 0 for entry in info.siblings}
    except Exception:  # no network, or Hugging Face is down: the installer still has to open
        return dict.fromkeys(heroes, VOICE_DOWNLOAD)
    return {hero: sum(listed.get(f"{hero}/{name}", 0) for name in FILES) or VOICE_DOWNLOAD for hero in heroes}


def download(heroes: list[str], repo: str = REPO, release: str = RELEASE,
             models_dir: Path = MODELS_DIR, force: bool = False) -> None:
    """Bring each hero's models/<hero>/ to `release`, leaving voices trained here alone."""
    listed = _listing(repo, release)
    print(f"Release {release} of {repo}")
    present, replaced = [], []
    for hero in heroes:
        folder = models_dir / hero
        wanted = {name: listed.get(f"{hero}/{name}") for name in FILES}
        if None in wanted.values():
            _row(hero, "not in this release")
            continue
        stale = [name for name, entry in wanted.items() if not _is_published(folder / name, entry)]
        if stale:
            # Only an untouched earlier download may be replaced without asking.
            recorded = _marker(folder).get("files", {})
            own = [
                name for name in stale
                if (folder / name).is_file()
                and _digest(folder / name) != recorded.get(name, {}).get("sha256")
            ]
            if own and not force:
                _row(hero, f"kept: {', '.join(own)} did not come from a release (trained here?). "
                           f"--force replaces them")
                continue
            folder.mkdir(parents=True, exist_ok=True)
            began = {"repo": repo, "release": release, "files": {}} | _marker(folder) | {"fetching": True}
            (folder / _MARKER).write_text(json.dumps(began, indent=1) + "\n", encoding="utf-8")
            for name in stale:
                _fetch(repo, release, f"{hero}/{name}", models_dir, wanted[name])
            replaced.append(hero)
        _write_marker(folder, repo, release)
        present.append(hero)
        megabytes = sum(wanted[name].size for name in stale) / 1e6
        _row(hero, f"downloaded ({megabytes:.0f} MB)" if stale else "up to date")

    unextracted = [h for h in present if not (dataset_dir(h) / "manifest.jsonl").is_file()]
    if unextracted:
        print("\nThese still need their voice lines from your copy of the game:")
        for hero in unextracted:
            print(f"  uv run dlv-extract --hero {hero}")
    for hero in replaced:
        labels = dataset_dir(hero) / "labels.json"
        if labels.is_file():
            print(f"\n{HEROES[hero]['name']}: {labels} is from training here and is used in "
                  f"place of the downloaded {DELIVERY}. Delete it to use the release's labels.")


def _fetch(repo: str, release: str, path: str, models_dir: Path, entry) -> None:
    for again in (False, True):
        hf_hub_download(repo, path, revision=release, local_dir=models_dir, force_download=again)
        if _is_published(models_dir / path, entry):
            return
    raise SystemExit(f"{models_dir / path} is not the published file, even after downloading it again.")


def upload(heroes: list[str], repo: str = REPO, release: str = RELEASE,
           models_dir: Path = MODELS_DIR, message: str | None = None,
           dry_run: bool = False, assume_yes: bool = False) -> None:
    """Publish the voices in models/ as `release`: one commit of what changed, then the tag.

    Only gpt.ckpt, sovits.pth and delivery.json of the heroes in heroes.py are
    ever sent. Heroes without weights here stay as they are in the repository.
    """
    api = HfApi()
    try:
        tags = {tag.name for tag in api.list_repo_refs(repo).tags}
    except RepositoryNotFoundError:
        raise SystemExit(f"Hugging Face has no repository {repo} that you can see.") from None
    if release in tags:
        raise SystemExit(
            f"Release {release} of {repo} is already published, and a release is never changed.\n"
            f"Raise RELEASE in {Path(__file__).name} and upload again."
        )
    listed = _listing(repo, "main")

    print(f"Release {release} of {repo}")
    operations, changes, included = [], [], []
    for hero in heroes:
        folder = models_dir / hero
        if not all((folder / name).is_file() for name in WEIGHTS):
            _row(hero, "no weights here" + ("; stays as published" if f"{hero}/{WEIGHTS[0]}" in listed else ""))
            continue
        _refresh_delivery(hero, folder)
        changed = [
            name for name in FILES
            if f"{hero}/{name}" not in listed or not _is_published(folder / name, listed[f"{hero}/{name}"])
        ]
        megabytes = sum((folder / name).stat().st_size for name in changed) / 1e6
        operations += [CommitOperationAdd(path_in_repo=f"{hero}/{name}", path_or_fileobj=str(folder / name))
                       for name in changed]
        included.append(hero)
        if changed:
            changes.append((hero, changed, megabytes))
        _row(hero, f"{', '.join(changed)} ({megabytes:.0f} MB)" if changed else "as published")
    if not included:
        raise SystemExit("Nothing to publish: none of these heroes has weights in models/.")

    total = sum(megabytes for _, _, megabytes in changes)
    what = (f"Upload {len(operations)} files ({total / 1000:.2f} GB) for {len(changes)} heroes"
            if operations else "Nothing differs from what is published. Tag it")
    if dry_run:
        print(f"\nDry run. Without --dry-run this would: {what[0].lower()}{what[1:]}"
              f"{' and tag the result' if operations else ''} as {release}.")
        return
    if not assume_yes:
        if not sys.stdin.isatty():
            raise SystemExit("\nNot publishing without a yes: run this in a terminal, or pass --yes.")
        question = f"\n{what}{' and tag the result' if operations else ''} as {release}? [y/N] "
        if input(question).strip().lower() not in ("y", "yes"):
            raise SystemExit("Nothing uploaded.")

    title = f"Release {release}" + (f": {message}" if message else "")
    revision = "main"
    if operations:
        commit = api.create_commit(
            repo, operations, revision="main", commit_message=title,
            commit_description="\n".join(f"{hero}: {', '.join(names)}" for hero, names, _ in changes),
        )
        revision = commit.oid
    api.create_tag(repo, tag=release, revision=revision, tag_message=title)
    for hero in included:
        _write_marker(models_dir / hero, repo, release)
    print(f"\nPublished: https://huggingface.co/{repo}/tree/{release}")


def _refresh_delivery(hero: str, folder: Path) -> None:
    """Write models/<hero>/delivery.json from the labels the hero was trained on."""
    path = folder / DELIVERY
    if (dataset_dir(hero) / "labels.json").is_file():
        from . import prosody

        text = json.dumps(prosody.build_delivery(hero), indent=1) + "\n"
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
    elif not path.is_file():
        raise SystemExit(f"{hero}: has weights but neither labels.json nor {DELIVERY}; "
                         f"it was not trained here and did not come from a release.")


def _parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--hero", action="append", choices=list(HEROES), metavar="CODENAME",
                        help="a hero's codename, as in heroes.py; repeat for more (default: all)")
    parser.add_argument("--repo", default=REPO, help=f"Hugging Face repository (default: {REPO})")
    return parser


def download_main() -> None:
    parser = _parser("Download the published voices this version of the code was tuned for.")
    parser.add_argument("--release", default=RELEASE,
                        help=f"a release tag, or `main` for the newest upload (default: {RELEASE})")
    parser.add_argument("--force", action="store_true",
                        help="also replace voices that were trained here")
    args = parser.parse_args()
    download(args.hero or list(HEROES), args.repo, args.release, force=args.force)


def upload_main() -> None:
    parser = _parser(f"Publish the voices in models/ as release {RELEASE} (set in weights.py).")
    parser.add_argument("-m", "--message", help="what changed in this release, in a few words")
    parser.add_argument("--dry-run", action="store_true", help="show what would be uploaded and stop")
    parser.add_argument("--yes", action="store_true", help="do not ask before uploading")
    args = parser.parse_args()
    upload(args.hero or list(HEROES), args.repo, message=args.message,
           dry_run=args.dry_run, assume_yes=args.yes)
