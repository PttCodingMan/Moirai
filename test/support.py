"""Shared test setup: runs the scripts in bin/ against a fake gh and a local git repo; nothing reaches GitHub."""
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin"
HARNESS = Path(__file__).resolve().parent / "fake_gh.py"

# Same-repo head and base, as GitHub reports them for a PR that isn't from a fork
# The last line of every PR and issue body the scripts open, before what it says about that PR or issue
OPENED_WITH = "Opened with [Plyline](https://github.com/plyline-flow/Plyline): "
MERGES_INTO_BETA = (OPENED_WITH + "this PR merges into beta by itself once its CI passes on top of the latest beta. "
                    "A person tries beta as a whole before it goes into main.")

HERE = {"head": {"repo": {"full_name": "o/r"}}, "base": {"repo": {"full_name": "o/r"}}}


def load(name):
    """Imports a script from bin/ as a module, so its functions can be tested directly"""
    if str(BIN) not in sys.path:
        sys.path.insert(0, str(BIN))
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), BIN / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ago(hours):
    """A GitHub timestamp the given number of hours ago"""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - hours * 3600))


def run(conclusion, sha, run_id=1, status="completed", hours=0):
    """A workflow run as GitHub lists it"""
    return {"conclusion": conclusion, "status": status, "head_sha": sha, "id": run_id, "created_at": ago(hours)}


def pull(number, title, *, draft=True, body="", hours=0.0, **extra):
    """An open PR as GitHub lists it"""
    return {**HERE, "number": number, "draft": draft, "title": title, "body": body, "updated_at": ago(hours), **extra}


def _remove_read_only(func, path, _):
    # git marks its object files read-only, and Windows won't delete read-only files
    os.chmod(path, stat.S_IWRITE)
    func(path)


class Result:
    def __init__(self, code, out):
        self.code = code
        self.out = out

    def __repr__(self):
        return f"exit {self.code}:\n{self.out}"


class ScriptTest(unittest.TestCase):
    """Each test gets its own fake gh state, log and working directory"""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        # onerror is deprecated from 3.12 on, and onexc doesn't exist before it
        handler = "onexc" if sys.version_info >= (3, 12) else "onerror"
        self.addCleanup(shutil.rmtree, self.dir, **{handler: _remove_read_only})
        self.cwd = self.dir
        gitconfig = self.dir / "gitconfig"
        gitconfig.write_text("")
        self.env = {
            **os.environ,
            "FAKE": str(self.dir),
            # Tests that need GitLab say so; most tests run in a directory without a git remote to tell the forge
            "FORGE": "github",
            "EVERY": "0",
            "GRACE_MIN": "0",
            "GIT_CONFIG_GLOBAL": str(gitconfig),
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t",
        }
        # The scripts must get UTF-8 right on their own, as they do on a user's machine
        for name in ("PYTHONUTF8", "PYTHONIOENCODING"):
            self.env.pop(name, None)

    def state(self, **state):
        (self.dir / "state.json").write_text(json.dumps(state, ensure_ascii=False), "utf-8")
        (self.dir / "log").write_text("", "utf-8")

    def saved_state(self):
        return json.loads((self.dir / "state.json").read_text("utf-8"))

    def script(self, name, *args, env=None, stdin=""):
        """Runs bin/<name>.py and returns its exit code and its stdout and stderr together"""
        r = subprocess.run(
            [sys.executable, str(HARNESS), str(BIN / f"{name}.py"), *args],
            cwd=self.cwd, env={**self.env, **(env or {})}, input=stdin.encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        return Result(r.returncode, r.stdout.decode("utf-8"))

    def spawn(self, name, *args, env=None):
        """Starts bin/<name>.py in the background with its output on a pipe; it is killed after the test"""
        proc = subprocess.Popen(
            [sys.executable, str(HARNESS), str(BIN / f"{name}.py"), *args],
            cwd=self.cwd, env={**self.env, **(env or {})}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        self.addCleanup(proc.wait)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.kill)
        return proc

    def git(self, *args, cwd=None, stdin=""):
        return subprocess.run(["git", *args], cwd=cwd or self.cwd, env=self.env, check=True, input=stdin.encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode("utf-8").strip()

    def make_repo(self):
        """A clone of a local origin with main and beta; beta is two commits ahead. Returns beta~1."""
        origin, self.cwd = self.dir / "o.git", self.dir / "w"
        self.git("init", "-q", "--bare", "-b", "main", str(origin), cwd=self.dir)
        self.git("clone", "-q", str(origin), str(self.cwd), cwd=self.dir)
        self.git("switch", "-q", "-c", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "base")
        self.git("push", "-q", "origin", "main", "main:beta")
        self.git("switch", "-q", "-c", "beta")
        for message in ("A", "B"):
            self.git("commit", "-q", "--allow-empty", "-m", message)
        self.git("push", "-q", "origin", "beta")
        return self.git("rev-parse", "beta~1")

    def make_pr_repo(self, *heads, branches=()):
        """make_repo, plus the heads the fake PRs name, such as h, as branches at beta's tip: wait.py compares a PR's
        head with beta in git, and git can't make a commit with such a sha. The PRs' branches are on origin at that tip
        too, as wait.py waits until a PR shows its branch's latest commit."""
        self.make_repo()
        for head in heads:
            self.git("branch", head, "beta")
        for branch in branches:
            self.git("push", "-q", "origin", f"beta:refs/heads/{branch}")

    def log(self):
        return (self.dir / "log").read_text("utf-8")

    def assertExit(self, result, code, text=""):
        self.assertEqual(result.code, code, result)
        self.assertIn(text, result.out)

    def assertLogged(self, text):
        self.assertIn(text, self.log())

    def assertNotLogged(self, text):
        self.assertNotIn(text, self.log())
