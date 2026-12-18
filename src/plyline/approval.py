"""What a task needs before it merges: a reason for risky changes, a person's approval for lost tests"""
import sys
from typing import NamedTuple, Optional

from . import risk
from .errors import Stop
from .git import Git, Push
from .settings import Settings
from .tasks import WORK, Record

APPROVALS = "refs/plyline/approved/"


class Vetted(NamedTuple):
    head: str  # the commit vetted; a newer one is vetted again
    approval: Optional[str]  # the line the merge commit carries about a person's approval


def plural(count, word):
    return f"{count} {word}{'' if count == 1 else 's'}"


def summary(tests: risk.Tests):
    parts = []
    if tests.lost():
        parts.append(f"{plural(len(tests.lost()), 'test')} lost")
    if tests.markers:
        parts.append(f"{plural(len(tests.markers), 'marker')} added")
    return ", ".join(parts) or "tests changed"


def listing(tests: risk.Tests):
    lost = "".join(f"\n  {path}: {name}" for path, name in tests.lost())
    markers = "".join(f"\n  {path}: {line}" for path, line in tests.markers)
    return (f"\nTests removed:{lost}" if lost else "") + (f"\nMarkers added:{markers}" if markers else "")


def vet(git: Git, settings: Settings, branch, base_sha, head, record: Optional[Record], approved_sha):
    """Ends with 11 when risky changes have no reason with their digest, with 10 when lost tests or new markers have
    no approval of their digest; otherwise what the merge records about it"""
    review = risk.review(git, base_sha, head, settings.risk_paths, settings.checks)
    reason = record.fields.get("risk") if record else None
    if review.reason_digest and not risk.reason_given(reason, review.reason_digest):
        files = "".join(f"\n  {line}" for line in review.record.values())
        raise Stop(11, f"{branch} changes files whose reason goes on record before it merges:{files}\n"
                       f"Write why the task needs these changes, then run plyline wait again:\n"
                       f'  plyline status --risk "{review.reason_digest} <reason>"')
    if not review.approval_digest:
        return Vetted(head, None)
    wanted = f"{risk.APPROVED} {review.approval_digest}"
    if approved_sha is None or git.message(approved_sha).splitlines()[0] != wanted:
        why = []
        tests = review.tests
        if len(tests.removed) > len(tests.added):
            why.append(f"removes more tests than it adds (removed {len(tests.removed)}, added {len(tests.added)})")
        if tests.markers:
            why.append("adds markers that skip tests or run only some")
        raise Stop(10, f"{branch} {' and '.join(why)}, so a person approves it before it merges.{listing(tests)}\n"
                       f"A person reads these changes and approves them at a terminal with:\n"
                       f"  plyline approve {branch}\nThen run plyline wait again")
    who = git.out("log", "-1", "--format=%an", approved_sha)
    return Vetted(head, f"approved: {review.approval_digest} ({summary(review.tests)}) by {who}")


def approve(git: Git, settings: Settings, branch):
    """Run by a person: shows what the task loses and records their yes for exactly these changes"""
    if not sys.stdin.isatty():
        raise Stop(8, "plyline approve needs a person at a terminal: it asks them, and only them, to say yes")
    head_ref, work_ref, approval_ref = f"refs/heads/{branch}", f"{WORK}{branch}", f"{APPROVALS}{branch}"
    found = git.remote_refs(head_ref, work_ref, approval_ref)
    if work_ref not in found or head_ref not in found:
        raise Stop(1, f"no task is registered for {branch}")
    git.fetch(work_ref, head_ref)
    record = Record.parse(git.message(found[work_ref]))
    base = record.fields.get("base", settings.base)
    base_ref = f"refs/heads/{base}"
    base_sha = git.remote_sha(base_ref)
    git.fetch(base_ref)
    review = risk.review(git, base_sha, found[head_ref], settings.risk_paths, settings.checks)
    if not review.approval_digest:
        raise Stop(1, f"{branch} loses no tests and adds no markers, so there is nothing to approve")
    print(f"{branch}: {record.title}\n{summary(review.tests)}{listing(review.tests)}")
    answer = input(f"Approve these changes ({review.approval_digest}) for {branch}? [y/N] ")
    if answer.strip().lower() not in ("y", "yes"):
        raise Stop(1, "Not approved")
    old = found.get(approval_ref)
    lines = [f"{path}: {name}" for path, name in review.tests.lost() + review.tests.markers]
    note = git.note("\n".join([f"{risk.APPROVED} {review.approval_digest}", ""] + lines), parent=old)
    if git.push(f"{note}:{approval_ref}", leases=[(approval_ref, old)]) is not Push.OK:
        raise Stop(8, f"the approval of {branch} changed meanwhile, or {git.remote} can't be reached; try again")
    print(f"Approved {review.approval_digest}. If {branch} changes its tests again, it needs another approval.")
