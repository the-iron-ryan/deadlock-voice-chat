"""Starting and stopping a training run:  uv run python -m unittest discover -s tests"""
import contextlib
import io
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import psutil

from deadlock_voice import add_hero


def alive(pid: int) -> bool:
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


class Runs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.logs = Path(folder.name)
        for name, value in (("LOGS_DIR", self.logs), ("STATUS", self.logs / "status.txt")):
            patched = mock.patch.object(add_hero, name, value)
            patched.start()
            self.addCleanup(patched.stop)

    def stand_in(self):
        """A program that looks like a run to `runs()`, and has started a trainer of its own."""
        script = ("import subprocess, sys, time; child = subprocess.Popen([sys.executable, '-c', "
                  "'import time; time.sleep(60)']); print(child.pid, flush=True); time.sleep(60)")
        run = subprocess.Popen([sys.executable, "-c", script, "deadlock_voice.add_hero", "haze"],
                               stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (run.kill(), run.wait(), run.stdout.close()))
        trainer = int(run.stdout.readline())
        self.addCleanup(lambda: psutil.pid_exists(trainer) and psutil.Process(trainer).kill())
        return run, trainer

    def only(self, *processes):
        """Nothing else on this machine is looked at: a test must never stop someone's real training."""
        return mock.patch.object(add_hero, "command_lines", lambda: [
            (psutil.Process(process.pid), psutil.Process(process.pid).cmdline()) for process in processes])

    def test_a_run_is_found_and_the_one_asking_is_not(self):
        run, _ = self.stand_in()
        with self.only(run, psutil.Process()):
            self.assertEqual([found.pid for found in add_hero.runs()], [run.pid])

    def test_stop_ends_the_run_and_the_training_it_was_in(self):
        run, trainer = self.stand_in()
        with self.only(run), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(add_hero.stop(), 1)
        deadline = time.time() + 10
        while time.time() < deadline and (alive(run.pid) or alive(trainer)):
            time.sleep(0.05)
        self.assertFalse(alive(run.pid))
        self.assertFalse(alive(trainer))
        self.assertIn("STOP", (self.logs / "status.txt").read_text())
        with self.only():
            self.assertEqual(add_hero.stop(), 0)

    def test_a_background_run_is_a_program_of_its_own_with_its_output_kept(self):
        # Without a hero it ends at once, saying so: nothing is trained here.
        process = psutil.Process(add_hero.start([]))
        with contextlib.suppress(psutil.NoSuchProcess):
            process.wait(timeout=60)
        self.assertIn("name at least one hero", (self.logs / "add_hero.log").read_text())

    def test_the_command_starts_stops_and_wants_a_hero(self):
        def main(*arguments):
            printed = io.StringIO()
            with mock.patch.object(sys, "argv", ["dlv-add-hero", *arguments]), contextlib.redirect_stdout(printed), \
                    contextlib.redirect_stderr(printed):
                add_hero.main()
            return printed.getvalue()
        with mock.patch.object(add_hero, "start", mock.Mock(return_value=77)) as start:
            self.assertIn("Started (process 77)", main("haze", "atlas", "--background", "--gpt-only"))
            start.assert_called_once_with(["haze", "atlas"], "--gpt-only")
        with mock.patch.object(add_hero, "stop", lambda: 0):
            self.assertIn("Nothing was running", main("--stop"))
        with self.assertRaises(SystemExit):
            main()


if __name__ == "__main__":
    unittest.main()
