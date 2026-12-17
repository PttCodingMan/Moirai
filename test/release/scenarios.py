"""The scenarios of the release check: agents working on a repo with Plyline, against a real forge.

They run in order on one repo and build on each other, as a project's history does: the previous release is
installed and updated to the candidate first, and every later scenario runs the candidate's scripts.
Each scenario raises Failed when a script ends with another exit code or leaves the repo other than expected.
"""
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import install
from forges import Failed, poll

PR_URL = re.compile(r"/(?:pull|merge_requests)/(\d+)")
# Short polls and waits: the test repo's CI takes a minute, and a hung wait should fail the run, not stall it
SCRIPT_ENV = {"EVERY": "10", "WAIT_MIN": "20", "GRACE_MIN": "3"}
MERGE_WAIT_S = 900


def test_lib(function, stable=True):
    """The test repo's tests, calling the library's function by its current name"""
    text = f"""import unittest

from lib import {function}


class LibTest(unittest.TestCase):
    def test_returns_one(self):
        self.assertEqual({function}(), 1)
"""
    if stable:
        text += f"""
    def test_is_stable(self):
        self.assertEqual({function}(), {function}())
"""
    return text


APP = {"lib.py": "def f():\n    return 1\n", "test_lib.py": test_lib("f"), "shared.txt": "one\n"}


class Pr(NamedTuple):
    number: int
    branch: str
    worktree: Path


class Result(NamedTuple):
    code: int
    out: str


def expect(result, code, what):
    if result.code != code:
        raise Failed(f"{what}: expected exit {code}, got {result.code}:\n{result.out}")
    return result.out


def found(pattern, text, what):
    match = re.search(pattern, text, re.M)
    if not match:
        raise Failed(f"{what}: no match for {pattern!r} in:\n{text}")
    return match


class Flow:
    """The test repo's clone and the agents' worktrees next to it"""

    def __init__(self, forge, releases, root):
        self.forge = forge
        self.releases = releases
        self.clone = root / "repo"
        self.log = (root / "scripts.log").open("a")
        self.env = {**forge.env, **SCRIPT_ENV}
        self.scripts = Path("plyline")  # where the installed scripts are, in the clone and every worktree
        self.function = "f"  # the library function's name, which a scenario changes
        self.pulls = {}

    def git(self, *args, cwd=None):
        r = subprocess.run(["git", *args], cwd=cwd or self.clone, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE)
        if r.returncode != 0:
            raise Failed(f"git {' '.join(args)} exited with {r.returncode}: {r.stderr.strip()}")
        return r.stdout

    def command(self, name, args, cwd):
        cwd = cwd or self.clone
        return [sys.executable, str(cwd / self.scripts / name), *map(str, args)], cwd

    def note(self, command, result):
        self.log.write(f"$ {' '.join(command[1:])}\n{result.out}[exit {result.code}]\n\n")
        self.log.flush()

    def script(self, name, *args, cwd=None, stdin="", env=None):
        command, cwd = self.command(name, args, cwd)
        r = subprocess.run(command, cwd=cwd, input=stdin, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           env={**self.env, **(env or {})})
        result = Result(r.returncode, r.stdout)
        self.note(command, result)
        return result

    def background(self, name, *args, cwd=None):
        command, cwd = self.command(name, args, cwd)
        process = subprocess.Popen(command, cwd=cwd, text=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, env=self.env)
        process.shown = command
        return process

    def finish(self, process):
        out, _ = process.communicate(timeout=MERGE_WAIT_S)
        result = Result(process.returncode, out)
        self.note(process.shown, result)
        return result

    def start(self, branch, title, scope, env=None):
        out = expect(self.script("start.py", branch, title, scope, env=env), 0, f"start.py {branch}")
        number = int(found(PR_URL.pattern, out, "start.py's PR link")[1])
        pr = Pr(number, branch, Path(found(r"^Worktree: (.+)$", out, "start.py's worktree")[1]))
        self.pulls[number] = pr
        return pr

    def push(self, pr, files, message):
        """Writes the files, deleting those given None, and pushes them as one commit"""
        # wait.py may have updated the branch on the forge, as an agent pulls before changing code again
        self.git("pull", "-q", "--no-rebase", cwd=pr.worktree)
        for name, text in files.items():
            if text is None:
                (pr.worktree / name).unlink()
            else:
                (pr.worktree / name).write_text(text)
        self.git("add", "-A", cwd=pr.worktree)
        self.git("commit", "-q", "-m", message, cwd=pr.worktree)
        self.git("push", "-q", cwd=pr.worktree)

    def wait(self, pr, *flags):
        return self.script("wait.py", pr.number, *flags, cwd=pr.worktree)

    def contains(self, branch, sha):
        self.git("fetch", "-q", "origin")
        return subprocess.run(["git", "merge-base", "--is-ancestor", sha, f"origin/{branch}"],
                              cwd=self.clone).returncode == 0

    def tip(self, branch):
        self.git("fetch", "-q", "origin")
        return self.git("rev-parse", f"origin/{branch}").strip()

    def done(self, pr):
        """Removes the worktree of a merged PR, as rules.md has agents do"""
        self.git("worktree", "remove", "--force", str(pr.worktree))
        self.git("branch", "-D", pr.branch)

    def close(self, pr):
        self.git("worktree", "remove", "--force", str(pr.worktree))
        self.forge.close(pr.number, self.clone)
        self.git("branch", "-D", pr.branch)


def install_previous(flow):
    """The previous release, installed as its users have it, on a repo whose beta CI passed; then its setup"""
    flow.forge.create()
    clone = flow.clone
    clone.mkdir()
    flow.git("init", "-q", "-b", "main")
    for name, text in {**APP, **flow.forge.CI}.items():
        (clone / name).parent.mkdir(parents=True, exist_ok=True)
        (clone / name).write_text(text)
    flow.scripts = install.install_previous(flow.releases, clone)
    flow.git("add", "-A")
    flow.git("commit", "-q", "-m", f"Start the release check with Plyline {flow.releases.previous.version}")
    flow.git("remote", "add", "origin", flow.forge.remote())
    flow.git("push", "-q", "--force", "origin", "main", "main:beta")
    flow.forge.beta_green(flow.git("rev-parse", "HEAD").strip())
    expect(flow.script("setup.py", "--dry-run"), 0, "previous setup.py --dry-run")
    expect(flow.script("setup.py"), 0, "previous setup.py")
    flow.protection = flow.forge.protection()
    if len(flow.protection) != 2:
        raise Failed(f"the previous setup.py left the protection {flow.protection}, not one for beta and one for main")


def upgrade(flow):
    """An agent updates the previous release to the candidate in a PR: it gets in once its Risk line says why"""
    pr = flow.start("chore/update-plyline", "Update Plyline", "update Plyline to the release being checked")
    rules_before = (pr.worktree / "AGENTS.md").read_text()
    install.upgrade(flow.releases, pr.worktree)
    problems = install.upgrade_problems(flow.releases, pr.worktree, rules_before)
    if problems:
        raise Failed("the update left:\n  " + "\n  ".join(problems))
    flow.scripts = Path("plyline")
    flow.push(pr, {}, "Update Plyline")
    out = expect(flow.wait(pr), 11, "wait.py on the update, which changes plyline/")
    digest = found(r'Risk "(\S+) <reason>"', out, "the Risk command wait.py printed")[1]
    flow.upgrade_reason = "the update brings the release's scripts"
    expect(flow.script("pr-line.py", pr.number, "Risk", f"{digest} {flow.upgrade_reason}", cwd=pr.worktree), 0,
           "pr-line.py Risk")
    expect(flow.wait(pr), 0, "wait.py on the update with its Risk line")
    flow.done(pr)
    # The clone runs the scripts from now on, so it needs the update, which is on beta only
    flow.git("fetch", "-q", "origin")
    flow.git("checkout", "-q", "--detach", "origin/beta")
    expect(flow.script("setup.py", "--dry-run"), 0, "setup.py --dry-run on the protected repo")
    expect(flow.script("setup.py"), 0, "setup.py run again")
    if flow.forge.protection() != flow.protection:
        raise Failed(f"setup.py run again changed the protection from {flow.protection} to {flow.forge.protection()}")


def merge(flow):
    """A PR shows in start.py's list with its status, and merges once its CI passes"""
    pr = flow.start("feat/merge", "Add a file", "merge: one PR on its own")
    expect(flow.script("pr-line.py", pr.number, "Status", "writing the file", cwd=pr.worktree), 0, "pr-line.py Status")
    out = expect(flow.script("start.py"), 0, "start.py")
    found(rf"^\[in progress\] #{pr.number} .*\| merge: one PR on its own \| writing the file \|", out, "start.py's list")
    flow.push(pr, {"merge.txt": "merged\n"}, "Add a file")
    head = flow.git("rev-parse", "HEAD", cwd=pr.worktree).strip()
    expect(flow.wait(pr), 0, "wait.py")
    if not flow.contains("beta", head):
        raise Failed(f"beta lacks the PR's head {head[:7]} after wait.py ended with 0")
    flow.done(pr)


def queue(flow):
    """Two PRs wait at once: one merges, the other is brought up to date with beta and merges after it"""
    first = flow.start("feat/queue-1", "Queue one", "queue: first of two")
    second = flow.start("feat/queue-2", "Queue two", "queue: second of two")
    flow.push(first, {"queue-1.txt": "one\n"}, "Queue one")
    flow.push(second, {"queue-2.txt": "two\n"}, "Queue two")
    waits = [flow.background("wait.py", pr.number, cwd=pr.worktree) for pr in (first, second)]
    results = [flow.finish(process) for process in waits]
    for pr, result in zip((first, second), results):
        expect(result, 0, f"wait.py on PR #{pr.number}, waiting with another")
    found(r"updates from beta: [1-9]", "".join(result.out for result in results), "an update in either wait")
    for pr in (first, second):
        flow.done(pr)


def behind_red(flow):
    """README's example: A renames f, B still calls it; both pass alone, and B turns red once updated after A"""
    rename = flow.start("feat/rename", "Rename f to g", "behind: rename the library function")
    caller = flow.start("feat/caller", "Call f", "behind: a new test that calls f")
    flow.push(rename, {"lib.py": "def g():\n    return 1\n", "test_lib.py": test_lib("g")}, "Rename f to g")
    flow.push(caller, {"test_caller.py": "import unittest\n\nfrom lib import f\n\n\nclass CallerTest(unittest.TestCase):\n"
                                         "    def test_calls_f(self):\n        self.assertEqual(f(), 1)\n"}, "Call f")
    expect(flow.wait(rename), 0, "wait.py on the rename")
    flow.function = "g"
    expect(flow.wait(caller), 2, "wait.py on the caller, red once updated with the rename")
    if not flow.contains(caller.branch, flow.tip("beta")):
        raise Failed("wait.py didn't bring the caller up to date with beta before it turned red")
    flow.done(rename)
    flow.close(caller)


def conflict(flow):
    """Two PRs change the same line: the second one ends with 5"""
    first = flow.start("feat/conflict-1", "Change the line", "conflict: first change of shared.txt")
    second = flow.start("feat/conflict-2", "Change the line too", "conflict: second change of shared.txt")
    flow.push(first, {"shared.txt": "first\n"}, "Change the line")
    flow.push(second, {"shared.txt": "second\n"}, "Change the line too")
    expect(flow.wait(first), 0, "wait.py on the first change")
    expect(flow.wait(second), 5, "wait.py on the conflicting change")
    flow.done(first)
    flow.close(second)


def red_beta(flow):
    """A PR turns beta red after it merged (3); another merging meanwhile isn't to blame (9) and waits for the fix"""
    breaking = flow.start("feat/break-beta", "Break beta", "red: a change that fails only on beta")
    bystander = flow.start("feat/bystander", "Add another file", "red: a change merged while beta is red")
    flow.push(breaking, {"FAIL_ON_BETA": "beta's CI fails while this file is here\n"}, "Break beta")
    flow.push(bystander, {"bystander.txt": "here\n"}, "Add another file")
    out = expect(flow.wait(breaking), 3, "wait.py on the PR that turns beta red")
    red = found(r"beta is red \(([0-9a-f]{7,})\)", out, "the red commit wait.py names")[1]
    out = expect(flow.script("start.py"), 0, "start.py while beta is red")
    found(r"^beta: red", out, "start.py's beta line")
    expect(flow.wait(bystander), 9, "wait.py on a PR merged into a red beta")
    waiting = flow.background("wait.py", bystander.number, "--wait-red", cwd=bystander.worktree)
    fix = flow.start("fix/red-beta", "Fix red beta", f"beta red at {red} after #{breaking.number}",
                     env={"FROM_TIP": "1"})
    flow.push(fix, {"FAIL_ON_BETA": None}, "Fix red beta")
    expect(flow.wait(fix), 0, "wait.py on the fix")
    expect(flow.finish(waiting), 0, "wait.py --wait-red on the PR merged into the red beta, once the fix is in")
    for pr in (breaking, bystander, fix):
        flow.done(pr)


def approval(flow):
    """A PR that removes a test needs its Risk line (11) and then a person's approval (10) before it merges"""
    pr = flow.start("test/drop-a-test", "Drop a test", "approval: remove test_is_stable")
    flow.push(pr, {"test_lib.py": test_lib(flow.function, stable=False)}, "Drop a test")
    out = expect(flow.wait(pr), 11, "wait.py on a PR whose test file lost lines")
    digest = found(r'Risk "(\S+) <reason>"', out, "the Risk command wait.py printed")[1]
    expect(flow.script("pr-line.py", pr.number, "Risk", f"{digest} the test checks nothing the other doesn't",
                       cwd=pr.worktree), 0, "pr-line.py Risk")
    out = expect(flow.wait(pr), 10, "wait.py on a PR that removes a test")
    approve = found(r"^  ((?:gh|glab) .*plyline-approved.*)$", out, "the approve command wait.py printed")[1]
    subprocess.run(shlex.split(approve), cwd=pr.worktree, env=flow.env, check=True, stdout=subprocess.DEVNULL)
    out = expect(flow.wait(pr), 0, "wait.py after the approval")
    found(r"a person approved its changes to tests", out, "wait.py's note of the approval")
    flow.done(pr)


def promote_tip(flow, what):
    sha = flow.tip("beta")
    out = expect(flow.script("promote.py", sha, stdin="y\n"), 0, what)
    poll(f"main to hold {sha[:7]}", lambda: flow.contains("main", sha), MERGE_WAIT_S)
    return out


def promote(flow):
    """promote.py lists the changes, marks the risky ones with their reasons, and puts beta's tip into main"""
    out = promote_tip(flow, "promote.py")
    found(r"Update Plyline  \[risk\]", out, "the update marked in promote.py's list")
    found(rf"^\s+Risk: {re.escape(flow.upgrade_reason)}$", out, "the update's reason in promote.py's list")
    found(r"tests removed: test_is_stable", out, "the removed test in promote.py's list")


def hotfix(flow):
    """A hotfix goes into main after a yes, and the PR hotfix.py opens brings it into beta"""
    pr = flow.start("hotfix/release-check", "Fix main", "hotfix: a fix for main alone", env={"HOTFIX": "1"})
    flow.push(pr, {"hotfix.txt": "fixed\n"}, "Fix main")
    out = expect(flow.script("hotfix.py", pr.number, cwd=pr.worktree, stdin="y\n"), 0, "hotfix.py")
    sync = int(found(r"^PR #(\d+) brings it into beta", out, "the PR hotfix.py opened into beta")[1])
    expect(flow.script("wait.py", sync, cwd=flow.clone), 0, "wait.py on the PR that brings main into beta")
    if not flow.contains("beta", flow.tip("main")):
        raise Failed("beta lacks main's tip after the hotfix came back")
    flow.done(pr)


def promote_again(flow):
    """A second promotion, onto what the first one and the hotfix left on main"""
    promote_tip(flow, "promote.py, a second time")


SCENARIOS = [install_previous, upgrade, merge, queue, behind_red, conflict, red_beta, approval, promote, hotfix,
             promote_again]
