#!/usr/bin/env python3
"""wait.py <PR number> [--wait-red]: marks the PR ready, turns on auto-merge, and waits until it is in $BASE and $BASE is green.
  Updates the branch when it falls behind, but only the PR at the front: $BASE takes one at a time,
  so updating them all would retest every PR that doesn't get in.
  --wait-red: while $BASE is red, wait for the fix instead of ending with 3 or 9
Exit codes: 0 ready to try  1 PR closed  2 PR red while $BASE is green  3 this PR turned $BASE red  4 timed out
            5 conflict  8 wait.py failed (GitHub unreachable, for example), so the PR's state is unknown
            9 red, but $BASE was red before this PR
"""
import json
import sys
import time
import traceback
from typing import NamedTuple

sys.dont_write_bytecode = True  # keeps __pycache__ out of the scripts/ folder in the user's repo
import moirai

USAGE = "usage: wait.py <PR number> [--wait-red]"
# A branch just updated takes a moment before its CI shows up; for this many seconds it counts as being tested
SETTLE = 120


class Exit(NamedTuple):
    code: int
    message: str


def first_red_check(check_runs):
    # GitHub counts a skipped required check as passing, so a red PR could merge
    return next((r["conclusion"] for r in check_runs if r["conclusion"] in ("failure", "timed_out", "skipped")), None)


def latest_result(runs):
    """The kind of the newest run with a result, and that run; ("none", None) without one"""
    return next(((kind, run) for run in runs if (kind := moirai.run_kind(run))), ("none", None))


def queue_turn(nodes, pr, now):
    """The PR whose branch is updated next, or None while a PR ahead is being tested.

    Another PR waits in the queue only with auto-merge on: one without it won't merge after its tests and would block
    everyone. Red and conflicting PRs wait for their own agents. This PR always counts; the caller reports its red or conflict.
    """
    queue = []
    for n in nodes:
        if n["number"] == pr or n["autoMergeRequest"] is None or n["isDraft"] or n["isCrossRepository"] \
                or n["mergeable"] == "CONFLICTING":
            continue
        commit = n["commits"]["nodes"][0]["commit"]
        ci = (commit["statusCheckRollup"] or {}).get("state") or ""
        if ci in ("FAILURE", "ERROR"):
            continue
        behind_by = ((n["headRef"] or {}).get("compare") or {}).get("aheadBy") or 0
        testing = ci == "PENDING" or now - moirai.parse_time(commit["committedDate"]) < SETTLE
        queue.append((n["number"], behind_by > 0, testing))
    if any(testing and not behind for _, behind, testing in queue):
        return None
    return min([number for number, behind, _ in queue if behind] + [pr])


QUEUE_QUERY = """
query($owner: String!, $repo: String!, $base: String!) {
  repository(owner: $owner, name: $repo) {
    pullRequests(states: OPEN, baseRefName: $base, first: 100) { nodes {
      number isDraft isCrossRepository mergeable
      autoMergeRequest { enabledAt }
      headRef { compare(headRef: $base) { aheadBy } }
      commits(last: 1) { nodes { commit { committedDate statusCheckRollup { state } } } }
    } }
  }
}"""


def open_prs(base):
    out = moirai.run("gh", "api", "graphql", "-F", "owner={owner}", "-F", "repo={repo}", "-f", f"base={base}",
                     "-f", f"query={QUEUE_QUERY}")
    return json.loads(out)["data"]["repository"]["pullRequests"]["nodes"]


def base_verdict(runs, contains, *, pr, base, wait_red, late):
    """How the wait ends once the PR is in $BASE, from $BASE's runs, newest first; None to keep waiting.

    contains(sha) tells whether that commit includes the PR. late: the grace period for CI to show up is over.
    """
    found = running = False
    green = red = before = before_run = None
    inside = True
    # A newer push may cancel an older run, or a later PR may turn $BASE red, so one green run with this PR is enough.
    # When the runs with this PR are only red, the last result before the merge tells whether this PR turned it red.
    for run in runs:
        if inside:
            if contains(run["head_sha"]):
                found = True
            else:
                # Runs come newest first and $BASE's history can't be rewritten:
                # if this one lacks the PR, the older ones do too, so stop comparing
                inside = False
        kind = moirai.run_kind(run)
        if kind is None:
            continue  # cancelled, skipped, neutral and the like tested nothing; look at the one before
        if not inside:
            before, before_run = kind, run
            break
        if kind == "green":
            green = run
            break
        if kind == "red":
            red = red or run
        if kind == "running":
            running = True
    if green:
        return Exit(0, f"PR #{pr} is ready to try in {base} {green['head_sha'][:7]}")
    # A run still going may be the fix, or may decide whose red it is: wait for it
    if not running and before != "running" and not wait_red:
        if before == "red" and (red or (not found and late)):
            return Exit(9, f"{base} is red ({before_run['head_sha'][:7]}, run {before_run['id']}) and already was before"
                           f" PR #{pr} merged; it isn't this PR's. To wait for the fix: wait.py {pr} --wait-red")
        if red:
            return Exit(3, f"{base} is red ({red['head_sha'][:7]}); PR #{pr} can't be tried yet")
    if not found and late and before not in ("red", "running"):
        return Exit(0, f"PR #{pr} is in {base}; it didn't trigger CI (a docs-only change, for example)")
    return None


class Waiter:
    def __init__(self, pr, wait_red):
        self.pr = pr
        self.wait_red = wait_red
        self.base = moirai.setting("BASE", "beta")
        self.check = moirai.setting("CHECK", "tests-passed")
        self.workflow = moirai.setting("WORKFLOW", "ci.yml")
        self.every = int(moirai.setting("EVERY", "30"))
        self.end = time.time() + int(moirai.setting("WAIT_MIN", "90")) * 60
        self.grace_min = int(moirai.setting("GRACE_MIN", "5"))

    def tick(self, why):
        if time.time() >= self.end:
            self.finish(Exit(4, f"Timed out: {why}"))
        time.sleep(self.every)

    @staticmethod
    def finish(verdict):
        print(verdict.message)
        raise SystemExit(verdict.code)

    def until_merged(self):
        """Waits for the merge and returns the merged pull"""
        pr = self.pr
        while True:
            why = f"PR #{pr} is not merged yet"
            pull = moirai.api(f"pulls/{pr}")
            if pull["merged"]:
                return pull
            if pull["state"] != "open":
                self.finish(Exit(1, f"PR #{pr} was closed without merging"))
            head = pull["head"]["sha"]
            if pull["draft"]:
                print(f"PR #{pr} is a draft; marking it ready")
                moirai.run("gh", "pr", "ready", str(pr))
            # mergeable_state doesn't always say behind (it may say only blocked), so compare the commits
            if moirai.api(f"compare/{self.base}...{head}")["behind_by"] != 0:
                why = f"PR #{pr} is behind {self.base}; waiting for its turn"
                turn = queue_turn(open_prs(self.base), pr, time.time())
                if turn == pr:
                    print(f"PR #{pr} is behind {self.base}; updating and retesting")
                    # A conflict shows only in update-branch's result: mergeable_state stays at an old dirty for a while
                    # after a push, and a branch not behind already contains all of $BASE, so it can't conflict
                    update = moirai.execute("gh", "api", "-X", "PUT", f"{moirai.REPO}pulls/{pr}/update-branch",
                                            "-f", f"expected_head_sha={head}", "--silent", quiet=True)
                    # GitHub gives the same error when the PR merges at that moment
                    if "merge conflict" in update.err and not moirai.api(f"pulls/{pr}")["merged"]:
                        self.finish(Exit(5, f"PR #{pr} conflicts with {self.base}; resolve it first"))
                elif turn is not None:
                    print(f"PR #{turn} is ahead of PR #{pr} in the queue; updating it")
                    # Its own wait.py may be gone; without an update, every PR behind it is stuck
                    moirai.execute("gh", "api", "-X", "PUT", f"{moirai.REPO}pulls/{turn}/update-branch", "--silent",
                                   quiet=True)
            else:
                checks = moirai.api(f"commits/{head}/check-runs?check_name={self.check}")["check_runs"]
                red = first_red_check(checks)
                if red == "skipped":
                    # Auto-merge turned on while CI ran merges the PR the moment the check is skipped: stop it, and
                    # if it is too late, go on as for any merged PR so its red $BASE gets an owner
                    if pull["auto_merge"] is not None:
                        moirai.execute("gh", "pr", "merge", str(pr), "--disable-auto", quiet=True)
                        pull = moirai.api(f"pulls/{pr}")
                        if pull["merged"]:
                            return pull
                    self.finish(Exit(2, f"PR #{pr}: {self.skipped_check()}"))
                if red:
                    # Not behind, the PR contains $BASE's latest commit and its CI tests the same base as $BASE's CI;
                    # when $BASE is red too, the red may not be this PR's
                    kind, run = latest_result(moirai.base_runs(self.base, self.workflow, 10))
                    if kind == "running":
                        why = f"PR #{pr} is red; waiting for {self.base} CI to tell whether {self.base} is red too"
                    elif kind == "red":
                        if not self.wait_red:
                            self.finish(Exit(9, f"PR #{pr} is red, and so is {self.base} ({run['head_sha'][:7]},"
                                                f" run {run['id']}); it may not be yours. To wait for the fix:"
                                                f" wait.py {pr} --wait-red"))
                        why = f"PR #{pr} is red and so is {self.base} ({run['head_sha'][:7]}); {self.base} isn't fixed yet"
                    else:
                        self.finish(Exit(2, f"PR #{pr} is red; fix it first"))
                # Report red before turning on auto-merge: a red PR whose check was skipped merges the moment it is on
                elif pull["auto_merge"] is None:
                    # GitHub refuses auto-merge for a PR that can already merge; merge the commit just checked instead
                    if moirai.execute("gh", "pr", "merge", str(pr), "--auto", "--merge", quiet=True).ok:
                        print(f"PR #{pr}: auto-merge on")
                    else:
                        moirai.run("gh", "pr", "merge", str(pr), "--merge", "--match-head-commit", head)
                        print(f"PR #{pr}: merged directly")
            self.tick(why)

    def skipped_check(self):
        return (f"{self.check} was skipped, so nothing was tested. The CI summary job needs if: always()"
                " and must fail when any of its needs fails")

    def report_merge(self, pull):
        # GitHub usually merges a PR whose check was skipped before the loop above sees the skip
        checks = moirai.api(f"commits/{pull['head']['sha']}/check-runs?check_name={self.check}")["check_runs"]
        if first_red_check(checks) == "skipped":
            print(f"PR #{self.pr} merged although {self.skipped_check()}")
        # The time spent queueing and the number of updates; when these grow, one-at-a-time merging slows delivery
        events = moirai.api(f"issues/{self.pr}/events?per_page=100")
        ready = next((e["created_at"] for e in events if e["event"] == "ready_for_review"), pull["created_at"])
        took = int((moirai.parse_time(pull["merged_at"]) - moirai.parse_time(ready)) // 60)
        commits = moirai.api(f"pulls/{self.pr}/commits?per_page=100")
        updates = sum(len(c["parents"]) > 1 for c in commits)
        print(f"PR #{self.pr} merged {took}m after it was ready; updates from {self.base}: {updates}")

    def until_base_judged(self, merge_commit):
        grace_end = time.time() + self.grace_min * 60

        def contains(sha):
            return moirai.api(f"compare/{merge_commit}...{sha}")["status"] in ("ahead", "identical")

        while True:
            runs = moirai.base_runs(self.base, self.workflow, 10)
            verdict = base_verdict(runs, contains, pr=self.pr, base=self.base, wait_red=self.wait_red,
                                   late=time.time() >= grace_end)
            if verdict:
                self.finish(verdict)
            self.tick(f"PR #{self.pr} is merged; waiting for {self.base} CI")

    def wait(self):
        """Ends the process with the exit code that tells the agent what to do next"""
        pull = self.until_merged()
        self.report_merge(pull)
        self.until_base_judged(pull["merge_commit_sha"])


def main(args):
    if not args or not args[0].isdigit() or args[1:] not in ([], ["--wait-red"]):
        print(USAGE, file=sys.stderr)
        return 8
    pr = int(args[0])
    try:
        Waiter(pr, wait_red=len(args) == 2).wait()
    except Exception as e:
        # Ending with Python's usual 1 would read as "PR closed"
        if not isinstance(e, moirai.CommandFailed):
            traceback.print_exc()
        print(f"wait.py failed; can't tell the state of PR #{pr}", file=sys.stderr)
        return 8


if __name__ == "__main__":
    moirai.setup_output()
    sys.exit(main(sys.argv[1:]))
