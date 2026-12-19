"""The lock that lets one wait at a time merge into a base: waiting, heartbeats, dead holders, skewed clocks"""
import time
from pathlib import Path

from support import BASE, PYTHON, LockHolder, PlylineTest, git, identify, write

B = {"feature_b.py": "def main(): pass\n"}


class LockTest(PlylineTest):
    def test_a_lock_someone_keeps_renewing_makes_it_wait(self):
        worktree = self.start("waiting", B)
        git(self.main, "config", "plyline.timeout", "6")
        with LockHolder(self.store):
            result = self.plyline(worktree, "wait")
        self.assertExit(result, 4, "timed out")
        self.assertIn("refs/heads/waiting", self.refs())

    def test_a_holder_whose_clock_is_an_hour_behind_is_not_mistaken_for_dead(self):
        worktree = self.start("skewed", B)
        git(self.main, "config", "plyline.timeout", "6")
        past = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3600))
        with LockHolder(self.store, date=past):
            self.assertExit(self.plyline(worktree, "wait"), 4)

    def test_a_lock_nobody_renews_for_turn_seconds_is_taken_over(self):
        worktree = self.start("takeover", B)
        began = time.monotonic()
        with LockHolder(self.store, renew=False):
            result = self.plyline(worktree, "wait")
        self.assertExit(result, 0)
        self.assertGreaterEqual(time.monotonic() - began, 4)

    def test_checks_longer_than_turn_keep_the_lock_by_renewing_it(self):
        seeded = self.sha(f"refs/heads/{BASE}")
        trees = {n: self.start(n, {f"feature_{n}.py": "def main(): pass\n", "SLOW": "6"}) for n in ("x", "y")}
        results = self.concurrently({n: (lambda t=t: self.plyline(t, "wait")) for n, t in trees.items()})
        for result in results.values():
            self.assertExit(result, 0)
            self.assertNotIn("lost the lock", result.out)
        self.assertBaseSound(seeded, 2)

    def test_losing_the_lock_stops_the_check_and_its_children_then_tries_again(self):
        # The check starts a child that would leave a file behind after a while, unless it is stopped first
        marker = self.tmp / "child_finished"
        child = self.tmp / "child.py"
        child.write_text(f"import time\ntime.sleep(5)\nopen({str(marker)!r}, 'w').write('x')\n")
        slow = self.tmp / "slow_check.py"
        started = self.tmp / "check_started"
        slow.write_text("import os, subprocess, sys, time\n"
                        f"first = not os.path.exists({str(started)!r})\n"
                        f"open({str(started)!r}, 'w').write('x')\n"
                        f"p = subprocess.Popen([sys.executable, {str(child)!r}])\n"
                        "if first:\n    p.wait()\nelse:\n    p.kill()\n")
        git(self.main, "config", "--add", "plyline.check", f'"{PYTHON}" "{slow}"')
        worktree = self.start("robbed", B)

        def rob():
            while not started.exists():
                time.sleep(0.1)
            # Someone takes the lock over while the check runs, then lets it go dead
            with LockHolder(self.store, renew=False):
                time.sleep(1)

        results = self.concurrently({"wait": lambda: self.plyline(worktree, "wait"), "rob": rob})
        self.assertExit(results["wait"], 0, "lost the lock")
        time.sleep(5)
        self.assertFalse(marker.exists(), "the check's child kept running after the lock was lost")

    def test_each_base_has_its_own_lock(self):
        git(self.main, "branch", "feat/big", self.beta)
        if not self.SELF:
            git(self.main, "push", "-q", "origin", "feat/big")
        part = self.plyline(self.main, "start", "part", "Part", "part", "--base", "feat/big")
        worktree = Path(part.out.split("Worktree: ")[1].splitlines()[0])
        identify(worktree)
        write(worktree, B, "part")
        self.push(worktree)
        with LockHolder(self.store, base=BASE):
            self.assertExit(self.plyline(worktree, "wait"), 0)
        self.assertIn("feature_b.py", git(self.store, "ls-tree", "--name-only", "feat/big").split())


class LockWithRemoteTest(PlylineTest):
    """What only happens with a remote in between"""

    def test_a_remote_out_of_reach_for_a_moment_while_waiting_doesnt_end_the_wait(self):
        worktree = self.start("patient", B)
        away = self.tmp / "remote-away.git"

        def outage():
            time.sleep(1.5)
            self.remote.rename(away)
            time.sleep(2)
            away.rename(self.remote)

        with LockHolder(self.store, renew=False):
            results = self.concurrently({"wait": lambda: self.plyline(worktree, "wait"), "outage": outage})
        self.assertExit(results["wait"], 0)


class LockInOneRepoTest(LockTest):
    SELF = True
