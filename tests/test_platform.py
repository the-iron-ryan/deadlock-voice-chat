"""What differs between systems and cards. Runs on Linux and Windows:  uv run python -m unittest discover tests"""
import http.server
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import psutil

from deadlock_voice import add_hero, autostart, engine, gpu, system
from deadlock_voice.paths import library_of

GB = 2**30


class Steam(unittest.TestCase):
    def test_the_library_that_lists_the_game_is_found_on_linux(self):
        vdf = '"0" { "path"  "/home/me/Steam"\n "apps" { "10"  "1" } }\n"1" { "path"  "/mnt/games"\n "apps" { "1422450"  "9" } }'
        self.assertEqual(library_of(vdf), Path("/mnt/games"))

    def test_windows_paths_lose_their_doubled_backslashes(self):
        vdf = r'"0" { "path"  "D:\\Steam Library" "apps" { "1422450"  "9" } }'
        self.assertEqual(str(library_of(vdf)), r"D:\Steam Library")

    def test_no_library_with_the_game(self):
        self.assertIsNone(library_of('"0" { "path"  "/x" "apps" { "10"  "1" } }'))


class FakeNvml:
    NVMLError = RuntimeError

    def __init__(self, *cards):
        self.cards = cards

    def nvmlDeviceGetCount(self):
        return len(self.cards)

    def nvmlDeviceGetHandleByIndex(self, index):
        return self.cards[index]

    def nvmlDeviceGetMemoryInfo(self, card):
        return types.SimpleNamespace(total=card[1] * GB, used=card[2] * GB)

    def nvmlDeviceGetName(self, card):
        return card[0]

    def nvmlDeviceGetCudaComputeCapability(self, card):
        return (card[3], 0)


class Cards(unittest.TestCase):
    def nvidia(self, *cards):
        return mock.patch.object(gpu, "_nvml", lambda: FakeNvml(*cards) if cards else None)

    def test_the_largest_nvidia_card_is_used_and_named_to_pytorch(self):
        with self.nvidia(("Small", 4, 1, 7), ("Big", 16, 3, 9)), mock.patch.object(gpu, "installed_for", lambda: "nvidia"):
            self.assertEqual((gpu.in_use().name, gpu.in_use().used), ("Big", 3 * GB))
            self.assertEqual(gpu.environment(), {"CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": "1"})

    def test_an_rtx_50_gets_the_build_that_knows_it_and_older_cards_the_wider_one(self):
        with self.nvidia(("RTX 5080", 16, 0, 12)):
            self.assertTrue(gpu.torch_index("nvidia", gpu.nvidia_cards()[0]).endswith("/cu128"))
        with self.nvidia(("RTX 3060", 12, 0, 8)):
            self.assertTrue(gpu.torch_index("nvidia", gpu.nvidia_cards()[0]).endswith("/cu126"))

    def test_an_nvidia_card_wins_over_built_in_amd_graphics(self):
        built_in = gpu.Card("amd", "built in", GB // 2, 0)
        with self.nvidia(("RTX 4070", 12, 0, 8)), mock.patch.object(gpu, "amd_cards", lambda: [built_in]):
            self.assertEqual(engine.choose_gpu()[0], "nvidia")

    def test_no_card_is_an_explanation_not_a_guess(self):
        with self.nvidia(), mock.patch.object(gpu, "amd_cards", lambda: []):
            with self.assertRaises(SystemExit) as stopped:
                engine.choose_gpu()
            self.assertIn("No supported graphics card", str(stopped.exception))
            self.assertEqual(engine.choose_gpu("cpu"), ("cpu", None))

    def test_amd_on_windows_is_refused(self):
        with mock.patch.object(engine, "WINDOWS", True), self.assertRaises(SystemExit):
            engine.choose_gpu("amd")

    def test_amd_cards_are_read_from_the_drivers_files(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, total, used in (("card0", GB // 2, 5), ("card1", 24 * GB, 7)):
                device = Path(folder) / name / "device"
                device.mkdir(parents=True)
                (device / "mem_info_vram_total").write_text(f"{total}\n")
                (device / "mem_info_vram_used").write_text(f"{used}\n")
            card = gpu.largest(gpu.amd_cards(Path(folder)))
        self.assertEqual((card.total, card.used), (24 * GB, 7))


class Engine(unittest.TestCase):
    def test_packages_only_other_languages_need_are_left_out(self):
        wanted = engine.requirements("--no-binary=opencc\nnumpy<2.0\npyopenjtalk>=0.4.1\njieba_fast\njieba\nToJyutping \n"
                                     "python_mecab_ko; sys_platform != 'win32'\ntorchaudio\ngradio<5\n"
                                     'onnxruntime-gpu; platform_machine == "x86_64"\ntqdm\ntqdm\n')
        self.assertEqual(wanted, ["numpy<2.0", "jieba", "tqdm", *engine._ADDED])


class Programs(unittest.TestCase):
    def test_names_are_read_from_either_systems_paths(self):
        self.assertEqual(system.file_name(r"Z:\games\Deadlock\game\bin\win64\deadlock.exe"), "deadlock.exe")
        self.assertEqual(system.file_name("/usr/bin/Deadlock"), "deadlock")

    def test_this_python_is_among_the_running_programs(self):
        self.assertTrue(any("python" in name for name in system.running_programs()))

    def test_stopping_a_program_stops_what_it_started(self):
        sleeper = "import time; time.sleep(60)"
        parent = subprocess.Popen(
            [sys.executable, "-c", "import subprocess, sys, time\n"
             f"print(subprocess.Popen([sys.executable, '-c', '{sleeper}']).pid, flush=True)\ntime.sleep(60)"],
            stdout=subprocess.PIPE, encoding="utf-8", **system.background())
        child = int(parent.stdout.readline())
        self.assertTrue(psutil.pid_exists(child))
        system.stop_tree(parent, grace=5)
        parent.stdout.close()
        deadline = time.monotonic() + 5
        while psutil.pid_exists(child) and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertIsNotNone(parent.poll())
        self.assertFalse(psutil.pid_exists(child))

    def test_training_is_told_from_other_programs(self):
        for command in (["python", "-s", "GPT_SoVITS/s2_train.py"], [r"C:\x\.venv\Scripts\dlv-train.exe", "--hero", "a"],
                        ["python", "-u", "-m", "deadlock_voice.gsv", "--hero"], ["python", "/x/.venv/bin/dlv-add-hero", "a"]):
            self.assertTrue(autostart.is_training(command), command)
        for command in (["python", "-m", "deadlock_voice.server"], ["grep", "-r", "-n", "-i", "x", "dlv-train"]):
            self.assertFalse(autostart.is_training(command), command)

    def test_the_server_gets_a_console_to_share_when_the_watcher_has_none(self):
        for started_by, server in (("C:/mod/pythonw.exe", "python.exe"), ("/mod/bin/python3", "python3")):
            with mock.patch.object(sys, "executable", started_by):
                self.assertEqual(Path(autostart.server_command({})[0]).name, server)

    def test_the_login_command_fits_what_windows_takes(self):
        with mock.patch.object(sys, "executable", "C:/Users/someone with a long name/Documents/mods/deadlock-voice-chat/.venv/Scripts/python.exe"):
            self.assertLess(len(subprocess.list2cmdline(autostart.login_command())), 260)


class Download(unittest.TestCase):
    """A download that was cut short carries on where it stopped."""

    BODY = bytes(range(256)) * 40

    def setUp(self):
        test = self
        self.asked = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                test.asked.append(self.headers.get("Range"))
                start = int(self.headers["Range"][6:-1]) if self.headers.get("Range") else 0
                self.send_response(206 if start else 200)
                self.send_header("Content-Length", str(len(test.BODY) - start))
                self.end_headers()
                self.wfile.write(test.BODY[start:])

            def log_message(self, *_):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}/file"

    def test_whole_and_resumed(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "deeper" / "file"
            system.download(self.url, target)
            self.assertEqual(target.read_bytes(), self.BODY)
            target.unlink()
            target.with_name("file.part").write_bytes(self.BODY[:1000])
            system.download(self.url, target)
            self.assertEqual(target.read_bytes(), self.BODY)
            self.assertFalse(target.with_name("file.part").exists())
        self.assertEqual(self.asked, [None, "bytes=1000-"])


class AddHero(unittest.TestCase):
    def test_clips_chosen_by_hand_are_read_from_the_file(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(add_hero, "dataset_dir", lambda hero: Path(folder)):
            self.assertEqual(add_hero.also("x"), "")
            (Path(folder) / "also.txt").write_text("# loud ones\nclip_01\nclip_02+clip_03 clip_04\n\n", encoding="utf-8")
            self.assertEqual(add_hero.also("x"), "clip_01,clip_02+clip_03,clip_04")

    def steps(self, outcomes=(), writes=(), **options):
        """What `add` runs for a hero: `outcomes` are the steps that fail, `writes` those that leave a voice half behind."""
        ran = []
        with tempfile.TemporaryDirectory() as folder:
            voice = Path(folder) / "models" / "x"
            voice.mkdir(parents=True)

            def step(name, module, *args):
                ran.append(name + (" small" if "6" in args else ""))
                if name in writes:
                    (voice / "sovits.pth").write_text("new")
                if name not in outcomes:
                    (voice / "sovits.pth").write_text("new")
                    (voice / "gpt.ckpt").write_text("new")
                return name not in outcomes

            with mock.patch.multiple(add_hero, _LOGS=Path(folder), MODELS_DIR=Path(folder) / "models", _step=step,
                                     _note=lambda text: ran.append(text), dataset_dir=lambda hero: Path(folder)):
                add_hero.add("x", **options)
            self.assertTrue((Path(folder) / "done_x").exists())
        return ran

    def test_a_hero_is_trained_auditioned_and_measured(self):
        self.assertEqual(self.steps(), ["train_x", "audition_x", "eval_x"])
        self.assertEqual(self.steps(gpt_only=True), ["gpt_x", "audition_x", "eval_x"])

    def test_only_the_half_that_failed_is_trained_again(self):
        self.assertEqual(self.steps(["train_x"]), ["train_x", "train_x_retry small", "audition_x", "eval_x"])
        self.assertEqual(self.steps(["train_x"], ["train_x"]), ["train_x", "gpt_x small", "audition_x", "eval_x"])

    def test_without_a_voice_nothing_is_measured(self):
        self.assertEqual(self.steps(["train_x", "train_x_retry"]),
                         ["train_x", "train_x_retry small", "SKIP  x: no trained weights"])


if __name__ == "__main__":
    unittest.main()
