"""A wait that ends before its check does: by Ctrl-C, a kill, or a kill nobody can catch"""
import os
import signal
import subprocess
import sys
import time
import unittest

from support import PYTHON, SRC, PlylineTest, git

NAP = 4


class InterruptTest(PlylineTest):
    def setUp(self):
        super().setUp()
        self.started = self.tmp / "check_started"
        self.check_done = self.tmp / "check_finished"
        self.child_done = self.tmp / "child_finished"
        # In a merge that has a NAP file, the check starts a child, and both leave a file behind once the nap is over.
        # The check's file says whether the gate still held this merge by then.
        script = self.tmp / "napping_check.py"
        child = f"import sys, time; time.sleep(float(sys.argv[1])); open({str(self.child_done)!r}, 'w').close()"
        script.write_text(
            "import os, subprocess, sys, time\n"
            "if os.path.exists('NAP'):\n"
            "    nap = open('NAP').read()\n"
            f"    child = subprocess.Popen([sys.executable, '-c', {child!r}, nap])\n"
            f"    open({str(self.started)!r}, 'w').close()\n"
            "    time.sleep(float(nap))\n"
            f"    open({str(self.check_done)!r}, 'w').write('' if os.path.exists('NAP') else 'the gate moved on')\n"
            "    child.wait()\n")
        git(self.main, "config", "--add", "plyline.check", f'"{PYTHON}" "{script}"')

    def wait_in_background(self, worktree, **popen):
        environ = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONDONTWRITEBYTECODE": "1"}
        log = open(self.tmp / "background-wait.log", "w")
        self.addCleanup(log.close)
        process = subprocess.Popen([PYTHON, "-m", "plyline", "wait"], cwd=worktree, env=environ, stdout=log,
                                   stderr=subprocess.STDOUT, **popen)
        self.addCleanup(process.kill)
        deadline = time.monotonic() + 60
        while not self.started.exists():
            self.assertIsNone(process.poll(), (self.tmp / "background-wait.log").read_text())
            self.assertLess(time.monotonic(), deadline, "the check never started")
            time.sleep(0.1)
        return process

    def assertCheckStopped(self, since):
        time.sleep(max(0.0, since + NAP + 2 - time.monotonic()))
        self.assertFalse(self.child_done.exists(), "the check's child kept running after wait ended")
        self.assertFalse(self.check_done.exists(), "the check kept running after wait ended")

    def test_a_killed_wait_stops_its_check_and_the_next_wait_has_the_gate_to_itself(self):
        napping = self.start("napping", {"feature_n.py": "def main(): pass\n", "NAP": str(NAP * 2)})
        after = self.start("after", {"feature_a.py": "def main(): pass\n"})
        wait = self.wait_in_background(napping)
        wait.kill()
        wait.wait()
        killed = time.monotonic()
        # The dead wait never gave the lock back, so this one takes it over after plyline.turn
        self.assertExit(self.plyline(after, "wait"), 0)
        time.sleep(max(0.0, killed + NAP * 2 + 2 - time.monotonic()))
        self.assertFalse(self.check_done.exists(), "the killed wait's check ran on in the gate")
        self.assertFalse(self.child_done.exists(), "the killed wait's check left its child running")

    @unittest.skipIf(sys.platform == "win32", "Windows has no SIGTERM to send: terminating a process there is a kill")
    def test_sigterm_stops_the_check_and_gives_the_lock_back_at_once(self):
        worktree = self.start("terminated", {"feature_t.py": "def main(): pass\n", "NAP": str(NAP)})
        wait = self.wait_in_background(worktree)
        wait.send_signal(signal.SIGTERM)
        wait.wait(timeout=30)
        ended = time.monotonic()
        self.assertEqual(self.refs("refs/plyline/lock/"), {})
        self.assertCheckStopped(ended)

    @unittest.skipIf(sys.platform == "win32", "Ctrl-C can't be sent to one process alone on Windows")
    def test_ctrl_c_stops_the_check_and_gives_the_lock_back_at_once(self):
        worktree = self.start("interrupted", {"feature_i.py": "def main(): pass\n", "NAP": str(NAP)})
        # A shell starts background jobs with Ctrl-C ignored, and the test runner may be one of them
        wait = self.wait_in_background(worktree, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        wait.send_signal(signal.SIGINT)
        wait.wait(timeout=30)
        ended = time.monotonic()
        self.assertEqual(self.refs("refs/plyline/lock/"), {})
        self.assertCheckStopped(ended)


class InterruptInOneRepoTest(InterruptTest):
    SELF = True
