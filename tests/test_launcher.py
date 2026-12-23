"""The Windows installer program's own parts, and the scripts:  uv run python -m unittest discover -s tests

The program itself is Windows-only, but the code it unpacks archives with is
plain C (launcher/unzip.h): it is built here with whatever C compiler the
machine has and compared with Python's zipfile.
"""
import importlib.util
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).parents[1]
LAUNCHER = ROOT / "launcher"


def compiler() -> list[str] | None:
    for name in ("cc", "gcc", "clang"):
        if shutil.which(name):
            return [name]
    if importlib.util.find_spec("ziglang"):  # as under `uv run --with ziglang`
        return [sys.executable, "-m", "ziglang", "cc"]
    return None


class Unzip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        command = compiler()
        if command is None:
            raise unittest.SkipTest("no C compiler here")
        cls.folder = tempfile.TemporaryDirectory()
        cls.program = Path(cls.folder.name) / ("unzip_test.exe" if os.name == "nt" else "unzip_test")
        built = subprocess.run([*command, "-O1", "-o", str(cls.program), str(LAUNCHER / "unzip_test.c")],
                               capture_output=True, text=True)
        if built.returncode:
            raise unittest.SkipTest(f"the C compiler here could not build it: {built.stderr[-300:]}")

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def path(self, name: str) -> Path:
        return Path(self.folder.name) / name

    def ours(self, archive: Path, strip: int = 0) -> tuple[int, list[str]]:
        ran = subprocess.run([str(self.program), str(archive), str(strip)], capture_output=True, encoding="utf-8")
        return ran.returncode, ran.stdout.splitlines()

    @staticmethod
    def theirs(archive: Path, strip: int = 0) -> list[str]:
        lines = []
        with zipfile.ZipFile(archive) as packed:
            for entry in packed.infolist():
                name = "/".join(entry.filename.split("/")[strip:])
                if entry.filename.endswith("/") or not name:
                    continue
                data = packed.read(entry)
                lines.append(f"{name} {len(data)} {zlib.crc32(data):08x}")
        return lines

    def test_archives_of_every_kind_come_out_as_python_reads_them(self):
        fill = random.Random(7)
        words = " ".join(fill.choice(["voice", "chat", "hero", "lock", "dead"]) for _ in range(60_000)).encode()
        for level in (0, 1, 6, 9):
            archive = self.path(f"made-{level}.zip")
            how = zipfile.ZIP_STORED if level == 0 else zipfile.ZIP_DEFLATED
            with zipfile.ZipFile(archive, "w", how, compresslevel=level or None) as packed:
                packed.comment = b"a comment at the end, as GitHub adds one"
                packed.writestr("top/", b"")
                packed.writestr("top/empty.txt", b"")
                packed.writestr("top/one.bin", b"x")
                packed.writestr("top/random.bin", fill.randbytes(200_000))  # does not compress: stored blocks
                packed.writestr("top/zeros.bin", bytes(700_000))  # compresses to almost nothing
                packed.writestr("top/text/deep/words.txt", words)
                packed.writestr("top/repeats.bin", b"ab" * 70_000 + bytes(range(256)) * 300)
                packed.writestr("top/sp ace/ünï.txt", "ø".encode())
            for strip in (0, 1):
                code, lines = self.ours(archive, strip)
                self.assertEqual((code, lines), (0, self.theirs(archive, strip)), f"level {level}, strip {strip}")

    def test_names_that_would_land_outside_the_folder_are_refused(self):
        for name in ("../evil.txt", "a/../../evil.txt", "/abs.txt", "c:/x.txt", "a\\b.txt", "a//b.txt"):
            archive = self.path("bad.zip")
            entry = zipfile.ZipInfo("x")
            entry.filename = name  # set afterwards: on Windows, ZipInfo() itself would tidy the name
            with zipfile.ZipFile(archive, "w") as packed:
                packed.writestr(entry, b"data")
            code, lines = self.ours(archive)
            self.assertEqual((code, lines[0].split(":")[0]), (1, "refused"), name)

    def test_damage_is_an_error_and_never_a_wrong_file(self):
        archive = self.path("whole.zip")
        fill = random.Random(3)
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as packed:
            packed.writestr("a.txt", b"The quick brown fox jumps over the lazy dog. " * 2000)
            packed.writestr("b.bin", fill.randbytes(50_000))
        right, whole = self.theirs(archive), archive.read_bytes()
        for _ in range(40):
            damaged = bytearray(whole)
            damaged[fill.randrange(len(damaged))] ^= 1 << fill.randrange(8)
            self.path("damaged.zip").write_bytes(damaged)
            code, lines = self.ours(self.path("damaged.zip"))
            self.assertIn(code, (0, 1))  # and no crash
            if code == 0:  # the changed bit was in a part nothing is read from, such as a date
                self.assertEqual([line.split(" ", 1)[1] for line in lines], [line.split(" ", 1)[1] for line in right])
        for cut in (0, 10, 100, len(whole) // 2):
            self.path("cut.zip").write_bytes(whole[:cut])
            self.assertEqual(self.ours(self.path("cut.zip"))[0], 1, f"cut at {cut}")


class Program(unittest.TestCase):
    source = (LAUNCHER / "setup.c").read_text(encoding="utf-8")

    def test_uv_is_named_with_its_checksum(self):
        version = re.search(r'#define UV_VERSION "([0-9.]+)"', self.source).group(1)
        self.assertRegex(re.search(r'#define UV_SHA256 "(\w+)"', self.source).group(1), r"^[0-9a-f]{64}$")
        self.assertIn('releases/download/" UV_VERSION "/uv-x86_64-pc-windows-msvc.zip"', self.source)
        self.assertGreaterEqual(tuple(map(int, version.split("."))), (0, 10))

    def test_it_agrees_with_the_python_side(self):
        from deadlock_voice import weights
        gui = (ROOT / "src" / "deadlock_voice" / "gui.py").read_text(encoding="utf-8")
        install = (ROOT / "src" / "deadlock_voice" / "install.py").read_text(encoding="utf-8")
        self.assertIn("run dlv-install --gui", self.source)  # what it starts
        self.assertIn('"--gui"', install)
        self.assertIn("DLV_SPLASH_EVENT", self.source)  # how the window says it is up
        self.assertIn("DLV_SPLASH_EVENT", gui)
        self.assertIn("tools\\\\uv\\\\uv.exe", self.source)  # where it puts uv
        self.assertIn(f'#define DLV_REPO "{weights.REPO}"', self.source)  # the code and the voices: one name

    def test_the_uv_it_fetched_is_found_when_no_other_is(self):
        # As for the watcher that Windows starts at login, which uv does not start.
        from unittest import mock

        from deadlock_voice import system
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(system, "TOOLS_DIR", Path(folder)), \
                mock.patch.object(system.shutil, "which", lambda name: None), \
                mock.patch.dict(os.environ, clear=False) as environment:
            environment.pop("UV", None)
            with self.assertRaises(SystemExit):
                system.uv()
            own = Path(folder) / "uv" / ("uv.exe" if os.name == "nt" else "uv")
            own.parent.mkdir()
            own.write_bytes(b"")
            self.assertEqual(system.uv(), str(own))

    def test_the_icon_and_manifest_are_there(self):
        self.assertEqual((LAUNCHER / "setup.ico").read_bytes()[:4], b"\x00\x00\x01\x00")
        self.assertIn("asInvoker", (LAUNCHER / "setup.manifest").read_text(encoding="utf-8"))  # never asks for admin
        resources = (LAUNCHER / "setup.rc").read_text(encoding="utf-8")
        self.assertIn('"setup.ico"', resources)
        self.assertIn('"setup.manifest"', resources)


class Scripts(unittest.TestCase):
    def test_windows_scripts_have_windows_line_ends_in_a_checkout(self):
        self.assertIn("*.bat text eol=crlf", (ROOT / ".gitattributes").read_text(encoding="utf-8"))
        for name in ("install.bat", "scripts/update.bat"):
            text = (ROOT / name).read_bytes()
            self.assertNotIn(b"\r\r", text, name)
            self.assertTrue(text.isascii(), name)

    def test_install_runs_the_installer_and_update_asks_nothing(self):
        self.assertIn('run dlv-install "$@"', (ROOT / "install.sh").read_text(encoding="utf-8"))
        self.assertIn("run dlv-install %*", (ROOT / "install.bat").read_text(encoding="ascii"))
        self.assertIn('install.sh" --update', (ROOT / "scripts" / "update.sh").read_text(encoding="utf-8"))
        self.assertIn("install.bat\" --update", (ROOT / "scripts" / "update.bat").read_text(encoding="ascii"))

    @unittest.skipIf(os.name == "nt" or not shutil.which("bash"), "needs bash")
    def test_shell_scripts_are_sound_and_can_be_run(self):
        for name in ("install.sh", "scripts/update.sh"):
            script = ROOT / name
            self.assertEqual(subprocess.run(["bash", "-n", str(script)]).returncode, 0, name)
            self.assertTrue(os.access(script, os.X_OK), name)

    def test_nothing_points_at_the_script_that_was_renamed(self):
        self.assertFalse((ROOT / "scripts" / "install.sh").exists())
        for file in [ROOT / "README.md", *ROOT.glob("docs/*.md"), *ROOT.glob("src/deadlock_voice/*.py"),
                     *ROOT.glob("scripts/*"), *ROOT.glob(".github/workflows/*.yml")]:
            if file.is_file() and file.suffix in (".md", ".py", ".sh", ".bat", ".yml"):
                self.assertNotIn("scripts/install.sh", file.read_text(encoding="utf-8"), file.name)


if __name__ == "__main__":
    unittest.main()
