"""Shared by the Plyline scripts: the changes a person reads first, because an agent can turn its own PR green with them.

An agent's PR runs the CI files and tests the PR itself brings. promote.py and hotfix.py mark these changes in their
lists; wait.py stops a PR with them before it merges until a person approves it.
"""
import hashlib
import sys
from difflib import SequenceMatcher

import plyline

RISK_PATHS = ".github/ scripts/ .gitlab-ci.yml"
# Where the common languages and test runners keep tests
TEST_FILES = [f":(glob)**/{name}" for name in (
    "test/**", "tests/**", "__tests__/**", "test_*", "*_test.*", "*.test.*", "*.spec.*", "*Test.*", "*Tests.*")]
# git shows a changed line as removed and added again; an added line this close to a removed one is that change.
# A new import or another expected value scores above 0.9, an assertion turned into assertTrue(True) or pass below 0.6.
SIMILAR = 0.75
APPROVED = "plyline-approved"


def paths():
    return plyline.setting("RISK_PATHS", RISK_PATHS).split()


def changed_files(old, new, pathspecs):
    """The files changed from old to new under these pathspecs, each with the number of lines it removed"""
    # Without rename detection a moved test shows as removed, which is right: CI may not run it in its new place.
    # The root commit has no parent to compare with.
    # -z keeps names as they are; otherwise git quotes non-ASCII ones, and they no longer match as a pathspec
    out = plyline.execute("git", "diff", "--numstat", "-z", "--no-renames", old, new, "--", *pathspecs,
                         quiet=True).out
    files = [record.split("\t", 2) for record in out.split("\0") if record]
    return {path: 0 if removed == "-" else int(removed) for _, removed, path in files}


def removed_lines(old, new, path):
    """The lines removed from this file from old to new that no added line in the same hunk resembles"""
    diff = plyline.run("git", "diff", "-U0", "--no-renames", old, new, "--", f":(literal){path}")
    hunks = diff.split("\n@@")[1:]
    return sum(unmatched(hunk.splitlines()[1:]) for hunk in hunks)


def unmatched(hunk):
    added = [line[1:].strip() for line in hunk if line.startswith("+")]
    count = 0
    for line in (line[1:].strip() for line in hunk if line.startswith("-")):
        # Each added line stands for one changed line, so five removed assertions and one new one still count four
        match = next((a for a in added if SequenceMatcher(None, line, a).ratio() >= SIMILAR), None)
        if match is None:
            count += 1
        else:
            added.remove(match)
    return count


def hits(old, new, risk_paths):
    """The files to read first from old to new, each with the test lines it lost: files under the risky paths
    (0 lost unless it is also a test), and tests that lost lines"""
    found = dict.fromkeys(changed_files(old, new, risk_paths), 0)
    # Every feature adds tests, so only removed lines stand out
    for path, removed in changed_files(old, new, TEST_FILES).items():
        if removed and (lost := removed_lines(old, new, path)):
            found[path] = lost
    return found


def described(found):
    """The files from hits(), sorted, as the lists show them"""
    return [f"{path} (test lines removed: {found[path]})" if found[path] else path for path in sorted(found)]


def blob(commit, path):
    """The file's object id in the commit, or None when the commit doesn't have it"""
    found = plyline.execute("git", "rev-parse", "--verify", "-q", f"{commit}:{path}", quiet=True)
    return found.out.strip() if found.ok else None


def fail(message):
    print(message, file=sys.stderr)
    raise plyline.CommandFailed(message)


def fetch(head, head_ref, branches):
    """Fetches the branches' tips, and the head unless it is here already, without writing refs; returns the tips.

    Worktrees share their refs, and another script may be fetching at the same moment.
    """
    if plyline.run("git", "rev-parse", "--is-shallow-repository").strip() == "true":
        fail("This clone is shallow, so the PR's changes can't be compared with its base: run git fetch --unshallow")
    listed = plyline.execute("git", "ls-remote", "origin", *(f"refs/heads/{b}" for b in branches), quiet=True)
    tips = {ref.removeprefix("refs/heads/"): sha for sha, ref in (line.split("\t") for line in listed.out.splitlines())}
    if not listed.ok or set(tips) != set(branches):
        fail(f"Can't read {' and '.join(branches)} from origin: {listed.err.strip()}")
    refs = [f"refs/heads/{b}" for b in branches]
    if not plyline.execute("git", "cat-file", "-e", f"{head}^{{commit}}", quiet=True).ok:
        refs.append(head_ref)
    fetched = plyline.execute("git", "fetch", "-q", "--no-write-fetch-head", "--refmap=", "origin", *refs, quiet=True)
    if not fetched.ok:
        fail(f"Can't fetch the PR's head and its base: {fetched.err.strip()}")
    if not plyline.execute("git", "cat-file", "-e", f"{head}^{{commit}}", quiet=True).ok:
        fail(f"The PR's head {head} isn't on origin's {head_ref}")
    return tips


def pr_hits(head, head_ref, base, prod):
    """The risky changes of a PR's head, against $BASE as the PR changes it, that a person has to approve.

    A file the head has as $PROD has it isn't one: a person already let that content in. So a revert of a change that
    never reached $PROD isn't stopped, nor a PR that brings $PROD into $BASE after a hotfix.
    """
    tips = fetch(head, head_ref, [base, prod])
    old = plyline.run("git", "merge-base", tips[base], head).strip()
    found = hits(old, head, paths())
    return {path: lost for path, lost in found.items() if blob(head, path) != blob(tips[prod], path)}


def digest(head, found):
    """A short hash of the files' content at head, which a person's approval names.

    An update from $BASE leaves it as it is; a change to one of these files, or another file found, changes it.
    """
    content = "".join(f"{path}\0{blob(head, path) or 'deleted'}\0" for path in sorted(found))
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:8]
