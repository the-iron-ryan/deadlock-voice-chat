"""Published voices: fetching a release from Hugging Face, and publishing one.

    uv run dlv-download               every hero in config/heroes.yaml
    uv run dlv-download --hero haze   one hero (repeat for more)
    uv run dlv-upload                 publish what is in models/ (maintainers)

A voice is three files in models/<hero>/: the two halves of the fine-tuned
model, and delivery.json, which records how each of the hero's lines was
measured to be delivered (dataset.punctuate), so that a reference clip is
described to the model the way it was where the voice was tuned. No audio and
no line text is published: the clips come out of your own copy of the game
(`dlv-extract`).

A release is a git tag on the Hugging Face repository and is never changed
once published. RELEASE, which is `release` in config/release.yaml, names the
one this version of the code expects; how to publish a new one is said there.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import sys
from pathlib import Path
from typing import Literal, TypedDict

from huggingface_hub import CommitOperationAdd, HfApi, hf_hub_download
from huggingface_hub.errors import RepositoryNotFoundError, RevisionNotFoundError
from huggingface_hub.hf_api import RepoSibling

from . import config
from .dataset import dataset_dir
from .files import read_json, write_json
from .heroes import HEROES
from .paths import MODELS_DIR

SETTINGS = config.load("release")["weights"]
REPO: str = SETTINGS["repo"]
RELEASE: str = SETTINGS["release"]
# What a voice comes to when the release cannot be asked (no network).
VOICE_DOWNLOAD: int = SETTINGS["voice_download_bytes"]
LISTING_TIMEOUT_SECONDS: float = SETTINGS["listing_timeout_seconds"]

WEIGHTS: tuple[str, ...] = ("gpt.ckpt", "sovits.pth")
DELIVERY: str = "delivery.json"
FILES: tuple[str, ...] = (*WEIGHTS, DELIVERY)

# models/<hero>/release.json: which release the hero's files are, and what
# they looked like then. Written after a download or an upload. Files that no
# longer match it were trained here since, and a download leaves those alone.
MARKER_FILE: str = "release.json"

State = Literal["missing", "current", "behind", "own"]


class FileRecord(TypedDict):
    """One file of a voice as the marker remembers it."""

    sha256: str
    size: int
    mtime_ns: int


class Marker(TypedDict, total=False):
    """The contents of release.json; `fetching` is set while a download is under way."""

    repo: str
    release: str
    files: dict[str, FileRecord]
    fetching: bool


def no_repository(repo: str) -> SystemExit:
    """The error for a repository that is not there, or is private to someone else."""
    return SystemExit(f"Hugging Face has no repository {repo} that you can see.")


def listing(repo: str, revision: str) -> dict[str, RepoSibling]:
    """{path: file entry} for everything in `repo` at `revision` (a tag, or "main")."""
    try:
        info = HfApi().model_info(repo, revision=revision, files_metadata=True)
    except RevisionNotFoundError:
        raise SystemExit(f"{repo} has no release {revision} (yet).") from None
    except RepositoryNotFoundError:
        raise no_repository(repo) from None
    return {entry.rfilename: entry for entry in info.siblings}


@functools.cache
def file_hash(path: Path, size: int, modified: int, algorithm: str) -> str:
    """Hash a file; its size and date are taken only so that a changed file is hashed afresh."""
    # Git names a file by the SHA-1 of a short header and its contents.
    digest = hashlib.new(algorithm, b"blob %d\0" % size if algorithm == "sha1" else b"")
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def file_digest(path: Path, algorithm: str = "sha256") -> str:
    """The file's SHA-256, or with "sha1" the name git gives it."""
    stat = path.stat()
    return file_hash(path, stat.st_size, stat.st_mtime_ns, algorithm)


def is_published(path: Path, entry: RepoSibling) -> bool:
    """True if `path` holds exactly the file the repository lists as `entry`."""
    if not path.is_file() or path.stat().st_size != entry.size:
        return False
    if entry.lfs:  # large files are listed by SHA-256, small ones by git's own hash
        return file_digest(path) == entry.lfs.sha256
    return file_digest(path, "sha1") == entry.blob_id


def has_weights(folder: Path) -> bool:
    """Whether both halves of a model are in `folder`."""
    return all((folder / name).is_file() for name in WEIGHTS)


def megabytes(size: int) -> str:
    """A size in bytes, as it is shown in a hero's row."""
    return f"{size / 1e6:.0f} MB"


def read_marker(folder: Path) -> Marker:
    """The folder's release.json, empty if there is none."""
    return read_json(folder / MARKER_FILE, {})


def write_marker(folder: Path, repo: str, release: str) -> None:
    """Record that the voice in `folder`, as it is now, is the one of `release`."""
    files: dict[str, FileRecord] = {}
    for name in FILES:
        stat = (folder / name).stat()
        files[name] = {"sha256": file_digest(folder / name), "size": stat.st_size,
                       "mtime_ns": stat.st_mtime_ns}
    marker: Marker = {"repo": repo, "release": release, "files": files}
    if read_marker(folder) != marker:
        write_json(folder / MARKER_FILE, marker)


def forget_fetching(folder: Path) -> None:
    """Take back the note of a broken-off download, so that the voice counts as trained here again."""
    marker = read_marker(folder)
    if "fetching" not in marker:
        return
    del marker["fetching"]
    if marker["files"]:
        write_json(folder / MARKER_FILE, marker)
    else:  # there was no marker before that download
        (folder / MARKER_FILE).unlink()


def row(hero: str, text: str) -> None:
    """Print one hero's line of a download or an upload, which the installer reads (wizard.py)."""
    print(f"  {HEROES[hero]['name']:14s} {text}")


def untouched(folder: Path, marker: Marker) -> bool:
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


def state(hero: str, models_dir: Path = MODELS_DIR) -> State:
    """What is in models/<hero>/.

    Returns
    -------
    State
        "missing", "current" (this release, as downloaded), "behind" (an
        earlier release, as downloaded) or "own" (trained here, or changed
        since).
    """
    folder = models_dir / hero
    if not has_weights(folder):
        return "missing"
    marker = read_marker(folder)
    if not marker or marker["repo"] != REPO:
        return "own"
    if marker.get("fetching"):  # a download that was broken off: to be finished
        return "behind"
    if not untouched(folder, marker):
        return "own"
    return "current" if marker["release"] == RELEASE else "behind"


def sizes(heroes: list[str], repo: str = REPO, release: str = RELEASE,
          timeout: float = LISTING_TIMEOUT_SECONDS) -> dict[str, int]:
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
    listed = listing(repo, release)
    print(f"Release {release} of {repo}")
    present: list[str] = []
    replaced: list[str] = []
    for hero in heroes:
        folder = models_dir / hero
        wanted = {name: listed.get(f"{hero}/{name}") for name in FILES}
        if None in wanted.values():
            row(hero, "not in this release")
            continue
        stale = [name for name, entry in wanted.items() if not is_published(folder / name, entry)]
        if stale:
            # Only an untouched earlier download may be replaced without asking.
            recorded = read_marker(folder).get("files", {})
            own = [
                name for name in stale
                if (folder / name).is_file()
                and file_digest(folder / name) != recorded.get(name, {}).get("sha256")
            ]
            if own:
                # Not a download that the next plain one could finish, so it is not marked as one.
                forget_fetching(folder)
                if not force:
                    row(hero, f"kept: {', '.join(own)} did not come from a release (trained here?). "
                              f"--force replaces them")
                    continue
            else:
                began: Marker = {"files": {}} | read_marker(folder) | {"repo": repo, "release": release,
                                                                       "fetching": True}
                write_json(folder / MARKER_FILE, began)
            for name in stale:
                fetch(repo, release, f"{hero}/{name}", models_dir, wanted[name])
            replaced.append(hero)
        write_marker(folder, repo, release)
        present.append(hero)
        row(hero, f"downloaded ({megabytes(sum(wanted[name].size for name in stale))})" if stale else "up to date")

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


def fetch(repo: str, release: str, path: str, models_dir: Path, entry: RepoSibling) -> None:
    """Download one file of a release, a second time from scratch if it does not arrive whole."""
    for again in (False, True):
        hf_hub_download(repo, path, revision=release, local_dir=models_dir, force_download=again)
        if is_published(models_dir / path, entry):
            return
    raise SystemExit(f"{models_dir / path} is not the published file, even after downloading it again.")


def upload(heroes: list[str], repo: str = REPO, release: str = RELEASE,
           models_dir: Path = MODELS_DIR, message: str | None = None,
           dry_run: bool = False, assume_yes: bool = False) -> None:
    """Publish the voices in models/ as `release`: one commit of what changed, then the tag.

    Only gpt.ckpt, sovits.pth and delivery.json of the heroes in config/heroes.yaml are
    ever sent. Heroes without weights here stay as they are in the repository.
    """
    api = HfApi()
    try:
        tags = {tag.name for tag in api.list_repo_refs(repo).tags}
    except RepositoryNotFoundError:
        raise no_repository(repo) from None
    if release in tags:
        raise SystemExit(
            f"Release {release} of {repo} is already published, and a release is never changed.\n"
            f"Raise `release` in config/release.yaml and upload again."
        )
    listed = listing(repo, "main")

    print(f"Release {release} of {repo}")
    operations: list[CommitOperationAdd] = []
    changes: list[tuple[str, list[str], int]] = []  # hero, the files that differ, their bytes
    included: list[str] = []
    for hero in heroes:
        folder = models_dir / hero
        if not has_weights(folder):
            row(hero, "no weights here" + ("; stays as published" if f"{hero}/{WEIGHTS[0]}" in listed else ""))
            continue
        refresh_delivery(hero, folder)
        changed = [
            name for name in FILES
            if f"{hero}/{name}" not in listed or not is_published(folder / name, listed[f"{hero}/{name}"])
        ]
        size = sum((folder / name).stat().st_size for name in changed)
        operations += [CommitOperationAdd(path_in_repo=f"{hero}/{name}", path_or_fileobj=str(folder / name))
                       for name in changed]
        included.append(hero)
        if changed:
            changes.append((hero, changed, size))
        row(hero, f"{', '.join(changed)} ({megabytes(size)})" if changed else "as published")
    if not included:
        raise SystemExit("Nothing to publish: none of these heroes has weights in models/.")

    total = sum(size for _, _, size in changes)
    what = (f"Upload {len(operations)} files ({total / 1e9:.2f} GB) for {len(changes)} heroes"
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
        write_marker(models_dir / hero, repo, release)
    print(f"\nPublished: https://huggingface.co/{repo}/tree/{release}")


def refresh_delivery(hero: str, folder: Path) -> None:
    """Write models/<hero>/delivery.json from the labels the hero was trained on.

    Raises
    ------
    SystemExit
        If there are neither labels to write it from nor a delivery.json from a release.
    """
    path = folder / DELIVERY
    if (dataset_dir(hero) / "labels.json").is_file():
        from . import prosody

        delivery = prosody.build_delivery(hero)
        # Left alone when nothing differs, so that its date stays; a damaged one is written anew.
        if read_json(path, strict=False) != delivery:
            write_json(path, delivery)
    elif not path.is_file():
        raise SystemExit(f"{hero}: has weights but neither labels.json nor {DELIVERY}; "
                         f"it was not trained here and did not come from a release.")


def base_parser(description: str) -> argparse.ArgumentParser:
    """The options `dlv-download` and `dlv-upload` share: which heroes, and the repository."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--hero", action="append", choices=list(HEROES), metavar="CODENAME",
                        help="a hero's codename, as in config/heroes.yaml; repeat for more (default: all)")
    parser.add_argument("--repo", default=REPO, help=f"Hugging Face repository (default: {REPO})")
    return parser


def download_main() -> None:
    """Run `dlv-download`."""
    parser = base_parser("Download the published voices this version of the code was tuned for.")
    parser.add_argument("--release", default=RELEASE,
                        help=f"a release tag, or `main` for the newest upload (default: {RELEASE})")
    parser.add_argument("--force", action="store_true",
                        help="also replace voices that were trained here")
    args = parser.parse_args()
    download(args.hero or list(HEROES), args.repo, args.release, force=args.force)


def upload_main() -> None:
    """Run `dlv-upload`."""
    parser = base_parser(f"Publish the voices in models/ as release {RELEASE} (set in config/release.yaml).")
    parser.add_argument("-m", "--message", help="what changed in this release, in a few words")
    parser.add_argument("--dry-run", action="store_true", help="show what would be uploaded and stop")
    parser.add_argument("--yes", action="store_true", help="do not ask before uploading")
    args = parser.parse_args()
    upload(args.hero or list(HEROES), args.repo, message=args.message,
           dry_run=args.dry_run, assume_yes=args.yes)
