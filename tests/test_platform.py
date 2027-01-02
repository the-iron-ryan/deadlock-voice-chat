"""What differs between systems and cards. Runs on Linux and Windows:  uv run python -m unittest discover tests"""
import http.server
import os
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
    cuda = 13000  # what driver 580 says

    def __init__(self, *cards):
        self.cards = cards

    def nvmlSystemGetCudaDriverVersion_v2(self):
        return self.cuda

    def nvmlDeviceGetCount(self):
        return len(self.cards)

    def nvmlDeviceGetHandleByIndex(self, index):
        return self.cards[index]

    def nvmlDeviceGetMemoryInfo(self, card):
        return types.SimpleNamespace(total=card[1] * GB, used=card[2] * GB)

    def nvmlDeviceGetName(self, card):
        return card[0]

    def nvmlDeviceGetCudaComputeCapability(self, card):
        return card[3]


# The lines that matter of what AMD's clinfo prints, for a PC with a card and built-in graphics.
CLINFO = """Number of platforms:                             1
  Platform Vendor:                               Advanced Micro Devices, Inc.
Number of devices:                               2
  Device Type:                                   CL_DEVICE_TYPE_GPU
  Vendor ID:                                     1002h
  Board name:                                    AMD Radeon RX 6700 XT
  Global memory size:                            12868124672
  Max memory allocation:                         10937905971
  Name:                                          gfx1031
  Vendor:                                        Advanced Micro Devices, Inc.
  Device Type:                                   CL_DEVICE_TYPE_GPU
  Board name:                                    AMD Radeon(TM) Graphics
  Global memory size:                            1625000000
  Name:                                          gfx1036
"""


class Cards(unittest.TestCase):
    def nvidia(self, *cards):
        return mock.patch.object(gpu, "load_nvml", lambda: FakeNvml(*cards) if cards else None)

    def test_the_largest_nvidia_card_is_used_and_named_to_pytorch(self):
        with self.nvidia(("Small", 4, 1, (7, 5)), ("Big", 16, 3, (8, 9))), mock.patch.object(gpu, "installed_for", lambda: "nvidia"):
            self.assertEqual((gpu.in_use().name, gpu.in_use().used), ("Big", 3 * GB))
            self.assertEqual(gpu.environment(), {"CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": "1"})

    def test_every_make_of_card_gets_the_same_pytorch(self):
        for make in ("nvidia", "amd", "cpu"):
            packages, index = gpu.torch_packages(make)
            self.assertIn(f"=={gpu.TORCH}+", packages[0])
            self.assertIn(f"torchaudio=={gpu.TORCHAUDIO}+", packages[1])
            self.assertTrue(index.startswith("https://"))

    def test_versions_are_read_from_the_settings_as_text_and_not_as_numbers(self):
        self.assertTrue(all(isinstance(value, str) for value in (gpu.TORCH, gpu.TORCHAUDIO, gpu.NVIDIA_DRIVER)))
        self.assertIsInstance(gpu.OLDEST_NVIDIA, tuple)  # it is compared with a card's own, which is a tuple
        self.assertIn(f"/{system.FFMPEG['version']}/ffmpeg-{system.FFMPEG['version']}-", system.FFMPEG_URL)
        self.assertEqual(len(system.FFMPEG_SHA256), 64)

    def test_an_nvidia_card_too_old_for_this_pytorch_is_told_so(self):
        with mock.patch.object(gpu, "amd_cards", lambda: []):
            with self.nvidia(("GTX 1660", 6, 0, (7, 5))):
                self.assertEqual(engine.choose_gpu()[0], "nvidia")
            with self.nvidia(("GTX 1080", 8, 0, (6, 1))), self.assertRaises(SystemExit) as stopped:
                engine.choose_gpu()
            self.assertIn("GTX 1080 is too old", str(stopped.exception))

    def test_an_nvidia_driver_too_old_for_this_pytorch_is_told_so(self):
        with self.nvidia(("RTX 3070", 8, 0, (8, 6))), mock.patch.object(gpu, "amd_cards", lambda: []):
            with mock.patch.object(FakeNvml, "cuda", 12090), self.assertRaises(SystemExit) as stopped:  # driver 575
                engine.choose_gpu()
            self.assertIn("580", str(stopped.exception))
            with mock.patch.object(FakeNvml, "cuda", 13020):
                self.assertEqual(engine.choose_gpu()[0], "nvidia")

    def test_an_engine_with_an_older_pytorch_is_not_up_to_date(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(gpu, "ENGINE_RECORD", Path(folder) / "engine.json"):
            self.assertFalse(gpu.torch_is_current())
            (Path(folder) / "engine.json").write_text('{"gpu": "amd"}')  # as written with 2.8
            self.assertFalse(gpu.torch_is_current())
            gpu.remember("amd")
            self.assertTrue(gpu.torch_is_current())
            self.assertEqual(gpu.installed_for(), "amd")
            (Path(folder) / "engine.json").write_text('{"gpu": "nvi')  # damaged: as if never written down
            self.assertFalse(gpu.torch_is_current())
            self.assertEqual(gpu.installed_for(), "amd")

    def test_an_amd_card_gets_the_part_for_its_chip(self):
        card = gpu.Card("amd", "RX 7900 XTX", 24 * GB, None, chip="gfx1100")
        self.assertTrue(gpu.torch_packages("amd", card)[0][0].startswith("torch[device-gfx1100]=="))
        self.assertTrue(gpu.torch_packages("amd")[0][0].startswith("torch[device-all]=="))

    def test_a_second_amd_card_gets_its_part_and_the_first_keeps_its_own(self):
        # A laptop's own card, used away from the big one at home: both then work.
        laptop = gpu.Card("amd", "RX 7700S", 8 * GB, None, chip="gfx1102")
        self.assertTrue(gpu.torch_packages("amd", laptop, {"gfx1100"})[0][0].startswith(
            "torch[device-gfx1100,device-gfx1102]=="))
        with tempfile.TemporaryDirectory() as folder:
            packages = Path(folder) / "lib" / "python3.11" / "site-packages"
            for name in ("amd_torch_device_gfx1100-2.15.0+rocm10.2.0.dist-info", "torch-2.15.0+rocm10.2.0.dist-info",
                         "amd_torch_device_gfx110x-2.15.0+rocm10.2.0.dist-info"):  # the last is shared by a family
                (packages / name).mkdir(parents=True)
            self.assertEqual(gpu.installed_chips(Path(folder)), {"gfx1100"})
            with mock.patch.object(gpu, "ENGINE_RECORD", Path(folder) / "engine.json"), \
                    mock.patch.object(gpu, "installed_for", lambda: "amd"):
                with mock.patch.object(gpu, "amd_cards", lambda: [laptop]):
                    self.assertEqual(gpu.missing_chip(), "gfx1102")
                    self.assertFalse(engine.is_installed())  # so the installer adds the part
                with mock.patch.object(gpu, "amd_cards", lambda: [gpu.Card("amd", "RX 7900 XTX", 24 * GB, None, chip="gfx1100")]):
                    self.assertEqual(gpu.missing_chip(), "")
                home = gpu.Card("amd", "RX 7900 XTX", 24 * GB, None, chip="gfx1100")
                with mock.patch.object(gpu, "amd_cards", lambda: [laptop, home]):
                    self.assertEqual(gpu.missing_chip(), "")  # both connected: the larger is used, and it has its part
                with mock.patch.object(gpu, "amd_cards", lambda: []):
                    self.assertEqual(gpu.missing_chip(), "")  # no card to be seen: nothing to say
            with mock.patch.object(gpu, "installed_for", lambda: "nvidia"):
                self.assertEqual(gpu.missing_chip(), "")

    def test_the_quality_goes_by_the_card_that_is_in_use_now(self):
        laptop = gpu.Card("amd", "RX 7700S", 8176 * 2**20, 0, chip="gfx1102")
        home = gpu.Card("amd", "RX 7900 XTX", 24560 * 2**20, 0, chip="gfx1100")
        with mock.patch.object(gpu, "installed_for", lambda: "amd"):
            for cards, quality in (([laptop], "low"), ([laptop, home], "high"), ([], "high")):
                with mock.patch.object(gpu, "amd_cards", lambda cards=cards: cards):
                    self.assertEqual(gpu.suited_quality(), quality)
        with mock.patch.object(gpu, "installed_for", lambda: "nvidia"), \
                mock.patch.object(gpu, "nvidia_cards", lambda: [gpu.Card("nvidia", "RTX 4070", 12282 * 2**20, 0)]):
            self.assertEqual(gpu.suited_quality(), "low")

    @unittest.skipIf(os.name == "nt", "ROCm's own variable is for Linux; on Windows the card is not chosen this way")
    def test_rocm_is_shown_the_real_card_of_a_laptop_and_not_its_built_in_graphics(self):
        real = gpu.Card("amd", "RX 7700S", 8 * GB, 0, index=1, chip="gfx1102", unique="GPU-0a3e855c00000000")
        built_in = gpu.Card("amd", "780M", GB // 2, 0, index=0, chip="gfx1103")
        with mock.patch.object(gpu, "installed_for", lambda: "amd"):
            with mock.patch.object(gpu, "amd_cards", lambda: [built_in, real]):
                self.assertEqual(gpu.environment(), {"CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": "0",
                                                     "ROCR_VISIBLE_DEVICES": "GPU-0a3e855c00000000"})
            numbered = gpu.Card("amd", "A card without a number of its own", 8 * GB, 0, index=1, chip="gfx1102")
            with mock.patch.object(gpu, "amd_cards", lambda: [built_in, numbered]):
                self.assertEqual(gpu.environment()["ROCR_VISIBLE_DEVICES"], "1")  # then by its place
            with mock.patch.object(gpu, "amd_cards", lambda: []):
                self.assertNotIn("ROCR_VISIBLE_DEVICES", gpu.environment())

    def test_amd_cards_on_windows_are_read_from_clinfo(self):
        cards = gpu.parse_clinfo(CLINFO)
        self.assertEqual([(c.name, c.chip, c.total, c.used) for c in cards],
                         [("AMD Radeon RX 6700 XT", "gfx1031", 12868124672, None),
                          ("AMD Radeon(TM) Graphics", "gfx1036", 13000000000 // 8, None)])
        self.assertEqual(gpu.largest(cards).chip, "gfx1031")
        self.assertEqual(gpu.parse_clinfo("Number of platforms: 0\n"), [])

    def test_an_nvidia_card_wins_over_built_in_amd_graphics(self):
        built_in = gpu.Card("amd", "built in", GB // 2, 0)
        with self.nvidia(("RTX 4070", 12, 0, (8, 9))), mock.patch.object(gpu, "amd_cards", lambda: [built_in]):
            self.assertEqual(engine.choose_gpu()[0], "nvidia")

    def test_no_card_is_an_explanation_not_a_guess(self):
        with self.nvidia(), mock.patch.object(gpu, "amd_cards", lambda: []):
            with self.assertRaises(SystemExit) as stopped:
                engine.choose_gpu()
            self.assertIn("No supported graphics card", str(stopped.exception))
            self.assertEqual(engine.choose_gpu("cpu"), ("cpu", None))

    def test_amd_on_windows_needs_windows_11(self):
        card = gpu.Card("amd", "RX 6800", 16 * GB, None, chip="gfx1030")
        with self.nvidia(), mock.patch.object(gpu, "amd_cards", lambda: [card]), mock.patch.object(engine, "WINDOWS", True):
            with mock.patch.object(sys, "getwindowsversion", lambda: mock.Mock(build=26200), create=True):
                self.assertEqual(engine.choose_gpu(), ("amd", card))
            with mock.patch.object(sys, "getwindowsversion", lambda: mock.Mock(build=19045), create=True):
                with self.assertRaises(SystemExit):
                    engine.choose_gpu()

    def test_amd_cards_are_read_from_the_drivers_files(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, total, used in (("card0", GB // 2, 5), ("card1", 24 * GB, 7)):
                device = Path(folder) / name / "device"
                device.mkdir(parents=True)
                (device / "mem_info_vram_total").write_text(f"{total}\n")
                (device / "mem_info_vram_used").write_text(f"{used}\n")
                (device / "drm" / f"renderD{128 + int(name[-1])}").mkdir(parents=True)
                node = Path(folder) / "nodes" / name[-1]
                node.mkdir(parents=True)
                (node / "properties").write_text(
                    f"simd_count 8\ngfx_target_version {110003 if name == 'card0' else 90010}\ndrm_render_minor {128 + int(name[-1])}\n"
                    f"unique_id {0 if name == 'card0' else 738174019118825472}\n")
            processor = Path(folder) / "nodes" / "2"  # the driver lists the processor too: it is no card
            processor.mkdir()
            (processor / "properties").write_text("simd_count 0\ngfx_target_version 0\ndrm_render_minor 0\nunique_id 0\n")
            cards = gpu.linux_amd_cards(Path(folder), Path(folder) / "nodes", Path(folder) / "no-list-of-names")
        self.assertEqual([card.chip for card in cards], ["gfx1103", "gfx90a"])
        self.assertEqual([(card.index, card.unique) for card in cards], [(0, ""), (1, "GPU-0a3e855c00000000")])
        card = gpu.largest(cards)
        self.assertEqual((card.total, card.used), (24 * GB, 7))


class Engine(unittest.TestCase):
    def test_packages_only_other_languages_need_are_left_out(self):
        wanted = engine.requirements("--no-binary=opencc\nnumpy<2.0\npyopenjtalk>=0.4.1\njieba_fast\njieba\nToJyutping \n"
                                     "python_mecab_ko; sys_platform != 'win32'\ntorchaudio\ngradio<5\n"
                                     'onnxruntime-gpu; platform_machine == "x86_64"\ntqdm\ntqdm\n')
        self.assertEqual(wanted, ["numpy<2.0", "jieba", "tqdm", *engine.ADDED_REQUIREMENTS])

    def torch_install(self, make: str) -> list[str]:
        """The command that installs PyTorch for `make`, with every other step of the install stood in for."""
        ran = []
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(engine, "GSV_PYTHON", Path(folder) / "python"), \
                mock.patch.object(engine, "GSV_DIR", Path(folder)), mock.patch.object(engine, "TOOLS_DIR", Path(folder)), \
                mock.patch.object(engine, "uv", lambda: "uv"), mock.patch.object(engine.gpu, "remember"), \
                mock.patch.object(engine.gpu, "installed_chips", lambda: frozenset()), \
                mock.patch.object(engine.subprocess, "run", side_effect=lambda command, **_: ran.append(command) or
                                  types.SimpleNamespace(stdout='[true, "."]')):
            (Path(folder) / "python").write_text("")
            (Path(folder) / "requirements.txt").write_text("numpy<2.0\n")
            engine.install_packages(make, None)
        return next(command for command in ran if any(word.startswith("torch") for word in command))

    def test_amds_pytorch_is_installed_with_pip_and_the_others_with_uv(self):
        # Newer versions of uv (0.14.0 does, 0.10.12 does not) refuse AMD's rocm-sdk-core for a command it names "amdclang++".
        self.assertEqual(self.torch_install("amd")[1:4], ["-m", "pip", "install"])
        self.assertEqual(self.torch_install("nvidia")[:3], ["uv", "pip", "install"])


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

            with mock.patch.multiple(add_hero, LOGS_DIR=Path(folder), MODELS_DIR=Path(folder) / "models", step=step,
                                     note=lambda text: ran.append(text), dataset_dir=lambda hero: Path(folder)):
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
