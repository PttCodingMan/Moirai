"""deliver: what the integration branch brings since it forked from its target, for the person who sends it on.

One entry per commit on the integration branch's first-parent line: each plyline merge with what its record and the
merge commit say, and anything that came in without plyline wait, marked, because no check vouches for it.
"""
import re

from . import risk
from .errors import Stop
from .git import Git, GitError
from .settings import Settings

MERGE_SUBJECT = re.compile(r"Merge (\S+) into (\S+)$")
# Lines the merge commit carries from the task's record and the wait that made it
FIELDS = ("scope", "risk", "approved", "check")


def default_target(git: Git):
    """The remote's default branch: where an integration branch is usually delivered"""
    out = git.run("ls-remote", "--symref", git.remote, "HEAD", check=False).stdout
    found = re.search(r"^ref: refs/heads/(\S+)\tHEAD$", out, re.MULTILINE)
    return found[1] if found else None


def start_point(git: Git, base, base_sha, since, into):
    if since:
        found = git.run("rev-parse", "--verify", "-q", f"{since}^{{commit}}", check=False)
        if found.returncode:
            raise Stop(8, f"{since} isn't a commit this repo has")
        return found.stdout.strip(), since[:12]
    target = into or default_target(git)
    if target is None:
        raise Stop(8, f"can't tell which branch {base} is delivered to; pass --into <branch> or --since <commit>")
    target_ref = f"refs/heads/{target}"
    target_sha = git.remote_sha(target_ref)
    if target_sha is None:
        raise Stop(8, f"{target} doesn't exist on {git.remote}")
    git.fetch(target_ref)
    forked = git.run("merge-base", base_sha, target_sha, check=False)
    # git answers 1, and nothing else, when the two have no commit in common
    if forked.returncode == 1:
        raise Stop(8, f"{base} and {target} share no history, so {base} never forked from it; pass --since <commit>"
                      f" to list what {base} brings after that commit")
    if forked.returncode:
        raise GitError(f"git merge-base {base_sha} {target_sha} failed:\n{forked.stderr.strip()}")
    return forked.stdout.strip(), f"where it forked from {target}"


def fields(body):
    found = {}
    for line in body.splitlines():
        key, _, value = line.partition(": ")
        if key in FIELDS and value:
            found.setdefault(key, []).append(value)
    return found


def marks(git: Git, settings: Settings, commit):
    """The changes a person reads first, from the base before this commit to after it"""
    parent = f"{commit}^1"
    paths = list(settings.risk_paths) + risk.check_files(git, (parent, commit), settings.checks)
    return risk.describe(risk.hits(git, parent, commit, paths), risk.test_changes(git, parent, commit))


def entry(git: Git, settings: Settings, commit):
    subject, _, body = git.message(commit).partition("\n")
    hits = list(marks(git, settings, commit).values())
    flag = "  [risk]" if hits else ""
    merged = MERGE_SUBJECT.match(subject)
    lines = []
    if merged:
        title = next((line for line in body.splitlines() if line.strip()), merged[1])
        lines.append(f"{commit[:7]} {title} ({merged[1]}){flag}")
        found = fields(body)
        lines += [f"    scope: {scope}" for scope in found.get("scope", [])]
        # The digest told the agent which changes the reason covers; it tells the person nothing
        lines += [f"    Risk: {reason.partition(' ')[2]}" for reason in found.get("risk", [])]
        lines += [f"    approved: {approved}" for approved in found.get("approved", [])]
        lines += [f"    check: {check}" for check in found.get("check", [])]
    else:
        lines.append(f"{commit[:7]} [without plyline wait] {subject}{flag}")
    lines += [f"    {hit}" for hit in hits]
    return bool(merged), lines


def deliver(git: Git, settings: Settings, base, since=None, into=None):
    base_ref = f"refs/heads/{base}"
    base_sha = git.remote_sha(base_ref)
    if base_sha is None:
        raise Stop(8, f"{base} doesn't exist on {git.remote}")
    git.fetch(base_ref)
    start, described = start_point(git, base, base_sha, since, into)
    commits = git.out("rev-list", "--reverse", "--first-parent", f"{start}..{base_sha}").split()
    if not commits:
        print(f"{base} {base_sha[:7]} has nothing to deliver since {described}")
        return
    entries = [entry(git, settings, commit) for commit in commits]
    tasks = sum(merged for merged, _ in entries)
    around = len(entries) - tasks
    counts = [f"{tasks} task{'' if tasks == 1 else 's'}"]
    if around:
        counts.append(f"{around} commit{'' if around == 1 else 's'} without plyline wait")
    print(f"{base} {base_sha[:7]} since {described}: {', '.join(counts)}")
    for _, lines in entries:
        print("\n".join(f"  {line}" for line in lines))
