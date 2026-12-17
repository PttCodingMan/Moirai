import shutil
import subprocess
import threading
import time
import unittest

from support import BIN, ScriptTest, ago, load

wait = load("wait")

WAIT0 = {"WAIT_MIN": "0"}
DONE = {"merged": True, "state": "closed"}


def pr(**changes):
    """The PR wait.py waits on, as GitHub returns it: open, auto-merge on, not behind"""
    return {"state": "open", "merged": False, "draft": False, "auto_merge": {"merge_method": "merge"},
            "mergeable": True, "mergeable_state": "blocked", "merge_commit_sha": "m", "head": {"sha": "h", "ref": "b", "label": "o:b"},
            "body": "", "created_at": "2026-12-15T06:00:00Z", "merged_at": "2026-12-15T06:42:00Z", **changes}


NOAUTO = pr(auto_merge=None)
MERGED = pr(merged=True)

# beta runs: "new" contains the PR, "old" doesn't
RN = {"conclusion": "failure", "head_sha": "new", "id": 78}
GN = {"conclusion": "success", "head_sha": "new"}
IN = {"conclusion": None, "status": "in_progress", "head_sha": "new"}
RO = {"conclusion": "failure", "head_sha": "old77777", "id": 77}
GO = {"conclusion": "success", "head_sha": "old"}
IO = {"conclusion": None, "status": "in_progress", "head_sha": "old"}
CANCELLED = {"conclusion": "cancelled", "head_sha": "x"}


class BaseVerdictTest(unittest.TestCase):
    """What wait.py says once the PR is in beta, from beta's runs, newest first"""

    def verdict(self, *runs, wait_red=False, late=True):
        self.compared = []

        def contains(sha):
            self.compared.append(sha)
            return sha == "new"

        return wait.base_verdict(list(runs), contains, pr=1, base="beta", wait_red=wait_red, late=late)

    def assertVerdict(self, verdict, code, text):
        self.assertIsNotNone(verdict)
        self.assertEqual(verdict.code, code, verdict.message)
        self.assertIn(text, verdict.message)

    def test_a_red_run_with_the_pr_is_red_beta(self):
        self.assertVerdict(self.verdict(RN), 3, "beta is red (new); PR #1 can't be tried yet")

    def test_a_startup_failure_is_red(self):
        self.assertVerdict(self.verdict({"conclusion": "startup_failure", "head_sha": "new"}), 3, "beta is red")

    def test_a_run_with_a_conclusion_is_not_running(self):
        self.assertVerdict(self.verdict({"conclusion": "neutral", "head_sha": "new"}, RN), 3, "beta is red")

    def test_waits_while_a_newer_run_may_be_the_fix(self):
        self.assertIsNone(self.verdict(IN, RN))

    def test_waits_after_a_cancelled_run(self):
        self.assertIsNone(self.verdict({"conclusion": "cancelled", "head_sha": "new"}))

    def test_a_pr_that_triggered_no_ci_is_ready_after_the_grace_period(self):
        self.assertVerdict(self.verdict(GO, GO, GO), 0, "didn't trigger CI")

    def test_waits_for_ci_during_the_grace_period(self):
        self.assertIsNone(self.verdict(GO, late=False))

    def test_stops_comparing_at_the_first_run_without_the_pr(self):
        self.verdict(GO, GO, GO)
        self.assertEqual(self.compared, ["old"])

    def test_beta_red_before_the_merge_isnt_this_prs(self):
        self.assertVerdict(self.verdict(RN, RO), 9, "beta is red (old7777, run 77) and already was before PR #1 merged")

    def test_beta_green_before_the_merge_makes_it_this_prs(self):
        self.assertVerdict(self.verdict(RN, GO), 3, "beta is red")

    def test_skips_a_cancelled_run_before_the_merge(self):
        self.assertVerdict(self.verdict(RN, {"conclusion": "cancelled", "head_sha": "old"}, RO), 9, "already was")

    def test_waits_while_the_run_before_the_merge_is_running(self):
        self.assertIsNone(self.verdict(RN, IO, GO))

    def test_one_green_run_with_the_pr_is_enough(self):
        self.assertVerdict(self.verdict(RN, GN), 0, "PR #1 is ready to try in beta new")

    def test_waits_while_a_run_with_the_pr_is_running(self):
        self.assertIsNone(self.verdict(RN, IN))

    def test_wait_red_waits_for_beta_to_be_fixed(self):
        self.assertIsNone(self.verdict(RN, RO, wait_red=True))

    def test_wait_red_still_tells_when_this_pr_turned_beta_red(self):
        self.assertVerdict(self.verdict(RN, GO, wait_red=True), 3, "beta is red")

    def test_wait_red_ends_when_beta_is_fixed(self):
        self.assertVerdict(self.verdict(GN, RN, RO, wait_red=True), 0, "is ready to try")

    def test_a_docs_only_pr_merged_into_red_beta_isnt_to_blame(self):
        self.assertVerdict(self.verdict(RO), 9, "already was")


def node(number, ahead, rollup, hours, *, enabled=0.0, parents=1, **changes):
    """An open PR in the update queue, as the GraphQL query returns it; its auto-merge went on `enabled` hours ago"""
    return {"number": number, "isDraft": False, "isCrossRepository": False, "mergeable": "MERGEABLE",
            "autoMergeRequest": {"enabledAt": ago(enabled)}, "headRef": {"compare": {"aheadBy": ahead}},
            "commits": {"nodes": [{"commit": {"committedDate": ago(hours), "parents": {"totalCount": parents},
                                              "statusCheckRollup": rollup}}]}, **changes}


PENDING = {"state": "PENDING"}


class QueueTurnTest(unittest.TestCase):
    """Whose branch PR #5 updates: a number, or None while a PR ahead is being tested"""

    def turn(self, *nodes, moved=5.0):
        return wait.queue_turn(wait.github_queue(list(nodes), ago(moved)), 5, time.time(), 30)

    def test_waits_while_a_pr_ahead_is_being_tested(self):
        self.assertIsNone(self.turn(node(7, 0, PENDING, 1)))

    def test_a_pr_just_updated_counts_as_tested_before_ci_shows_up(self):
        self.assertIsNone(self.turn(node(7, 0, None, 0)))

    def test_a_pr_whose_ci_hangs_loses_its_turn(self):
        self.assertEqual(self.turn(node(7, 0, PENDING, 4, enabled=4)), 5)

    def test_a_pr_that_keeps_pushing_loses_its_turn(self):
        self.assertEqual(self.turn(node(7, 0, PENDING, 0, enabled=4)), 5)

    def test_a_turn_starts_when_beta_moves(self):
        self.assertIsNone(self.turn(node(7, 0, PENDING, 4, enabled=4), moved=0.1))

    def test_a_turn_starts_when_the_branch_is_updated(self):
        # Otherwise every PR that waited long would be updated at once, and all but one retested for nothing
        self.assertIsNone(self.turn(node(7, 0, PENDING, 0.1, enabled=4, parents=2)))

    def test_a_tested_pr_that_didnt_merge_doesnt_hold_its_place(self):
        self.assertEqual(self.turn(node(7, 0, {"state": "SUCCESS"}, 1)), 5)

    def test_a_pr_without_auto_merge_doesnt_hold_its_place(self):
        self.assertEqual(self.turn(node(7, 0, PENDING, 1, autoMergeRequest=None)), 5)

    def test_a_lower_numbered_pr_behind_goes_first(self):
        self.assertEqual(self.turn(node(3, 2, None, 1)), 3)

    def test_a_higher_numbered_pr_behind_goes_after(self):
        self.assertEqual(self.turn(node(7, 2, None, 1)), 5)

    def test_prs_that_wont_merge_are_not_in_the_queue(self):
        for name, behind_pr in [("no auto-merge", node(3, 2, None, 1, autoMergeRequest=None)),
                                ("red", node(3, 2, {"state": "FAILURE"}, 1)),
                                ("conflict", node(3, 2, None, 1, mergeable="CONFLICTING")),
                                ("fork", node(3, 2, None, 1, isCrossRepository=True))]:
            with self.subTest(name):
                self.assertEqual(self.turn(behind_pr), 5)


class WaitTest(ScriptTest):
    """The fake PR's head, h or stale, and its branch b are at beta's tip: wait.py compares them in git"""

    def setUp(self):
        super().setUp()
        self.make_pr_repo("h", "stale", branches=["b"])


class BeforeMergeTest(WaitTest):
    def test_marks_a_draft_ready_and_waits(self):
        self.state(pull=pr(draft=True), checks=[])
        self.assertExit(self.script("wait", "1", env=WAIT0), 4, "Timed out")
        self.assertLogged("pr ready 1")

    def test_a_pr_that_changes_nothing_stops_before_it_is_marked_ready(self):
        self.state(pull=pr(draft=True), files={"o:b": []}, checks=[])
        r = self.script("wait", "1", env=WAIT0)
        self.assertExit(r, 2, "PR #1 changes nothing yet")
        self.assertNotLogged("pr ready")

    def test_a_push_the_pr_doesnt_show_yet_still_counts_as_a_change(self):
        # GitHub shows a push on the PR only moments later; the PR still counts only the start commit
        self.state(pull=pr(draft=True, changed_files=0), checks=[])
        self.assertExit(self.script("wait", "1", env=WAIT0), 4, "Timed out")
        self.assertLogged("pr ready 1")

    def test_conflict(self):
        self.state(pull=pr(), behind=2, update_conflict=True, checks=[])
        self.assertExit(self.script("wait", "1"), 5, "conflicts with beta")

    def test_stops_when_it_may_not_update_a_fork_branch(self):
        self.state(pull=pr(), behind=2, checks=[],
                   update_error="gh: user doesn't have permission to update head repository (HTTP 403)")
        r = self.script("wait", "1", env=WAIT0)
        self.assertExit(r, 8, "user doesn't have permission to update head repository")
        self.assertIn("Allow edits by maintainers", r.out)

    def test_stops_when_updating_the_branch_fails(self):
        self.state(pull=pr(), behind=2, checks=[], update_error="gh: Validation Failed (HTTP 422)")
        self.assertExit(self.script("wait", "1", env=WAIT0), 8, "Validation Failed (HTTP 422)")

    def test_looks_again_when_the_head_moved_before_the_update(self):
        # The first read returns the head from before the latest push, as GitHub can for a few seconds
        self.state(pull=pr(head={"sha": "stale", "ref": "b"}), behind=2, checks=[], then=[{"head": {"sha": "h", "ref": "b"}}, {}, {}, DONE],
                   runs=[GN])
        r = self.script("wait", "1")
        self.assertExit(r, 0, "is ready to try")
        self.assertLogged("expected_head_sha=h")

    def test_an_old_conflict_state_isnt_trusted_when_not_behind(self):
        self.state(pull=pr(mergeable_state="dirty"), checks=[])
        self.assertExit(self.script("wait", "1", env=WAIT0), 4, "Timed out")

    def test_red_pr(self):
        self.state(pull=pr(), checks=["failure"], runs=[])
        self.assertExit(self.script("wait", "1"), 2, "is red")

    def test_a_skipped_summary_check_counts_as_red(self):
        self.state(pull=pr(), checks=["skipped"])
        self.assertExit(self.script("wait", "1"), 2, "if: always()")

    def test_turns_auto_merge_off_when_the_summary_check_was_skipped(self):
        self.state(pull=pr(), checks=["skipped"])
        self.assertExit(self.script("wait", "1"), 2, "if: always()")
        self.assertLogged("pr merge 1 --disable-auto")
        self.assertFalse(self.saved_state()["pull"]["merged"])

    def test_a_pr_merged_with_a_skipped_check_goes_on_as_merged(self):
        self.state(pull=pr(), checks=["skipped"], then=[DONE], runs=[RN, GO])
        result = self.script("wait", "1")
        self.assertExit(result, 3, "merged although tests-passed was skipped")
        self.assertIn("if: always()", result.out)

    def test_says_when_a_pr_merged_before_its_skipped_check_was_seen(self):
        self.state(pull=MERGED, checks=["skipped"], runs=[RN, GO])
        self.assertExit(self.script("wait", "1"), 3, "merged although tests-passed was skipped")

    def test_turns_auto_merge_on_and_waits(self):
        self.state(pull=NOAUTO, checks=[])
        self.assertExit(self.script("wait", "1", env=WAIT0), 4, "Timed out")
        self.assertLogged("pr merge 1 --auto --merge")

    def test_reports_red_before_turning_auto_merge_on(self):
        self.state(pull=NOAUTO, checks=["failure"], runs=[])
        self.assertExit(self.script("wait", "1"), 2, "is red")
        self.assertNotLogged("pr merge")

    def test_reports_a_skipped_check_before_turning_auto_merge_on(self):
        self.state(pull=NOAUTO, checks=["skipped"])
        self.assertExit(self.script("wait", "1"), 2, "if: always()")

    def test_reports_a_conflict_before_turning_auto_merge_on(self):
        self.state(pull=NOAUTO, behind=2, update_conflict=True, checks=[])
        self.assertExit(self.script("wait", "1"), 5, "conflicts with beta")

    def test_ignores_an_old_red_while_behind(self):
        self.state(pull=NOAUTO, behind=2, checks=["failure"], then=[{}, DONE], runs=[GN])
        self.assertExit(self.script("wait", "1"), 0, "is ready to try")
        self.assertLogged("pr merge 1 --auto --merge")

    def test_merges_directly_when_auto_merge_is_refused(self):
        self.state(pull=NOAUTO, checks=[], merge_fails="auto", runs=[GN])
        self.assertExit(self.script("wait", "1"), 0, "is ready to try")
        self.assertLogged("pr merge 1 --merge --match-head-commit h")

    def test_without_write_access_marks_ready_and_leaves_the_merge_to_a_maintainer(self):
        self.state(pull=pr(draft=True, auto_merge=None), checks=[], can_push=False)
        self.assertExit(self.script("wait", "1", env=WAIT0), 6, "a maintainer merges it")
        self.assertLogged("pr ready 1")
        self.assertNotLogged("pr merge")

    def test_without_write_access_a_merged_pr_is_judged_on_beta(self):
        self.state(pull=MERGED, runs=[GN], can_push=False)
        self.assertExit(self.script("wait", "1"), 0, "is ready to try")

    def test_reports_ci_waiting_for_approval_before_turning_auto_merge_on(self):
        self.state(pull=NOAUTO, checks=[], approval_runs=[{"id": 42, "html_url": "https://github.com/o/r/actions/runs/42"}])
        self.assertExit(self.script("wait", "1", env=WAIT0), 7, "run 42 (https://github.com/o/r/actions/runs/42)")
        self.assertNotLogged("pr merge")

    def test_fails_when_merging_directly_fails_too(self):
        self.state(pull=NOAUTO, checks=[], merge_fails="all")
        self.assertExit(self.script("wait", "1"), 8, "wait.py failed")

    def test_explains_that_the_plan_has_no_rulesets(self):
        self.state(pull=pr(), checks=[],
                   rules_error="gh: Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)")
        r = self.script("wait", "1")
        self.assertExit(r, 8, "private repos get them only on GitHub Pro or higher")
        self.assertNotIn("Traceback", r.out)

    def test_fails_when_the_pr_cant_be_read(self):
        self.state()
        self.assertExit(self.script("wait", "1"), 8, "wait.py failed")

    def test_needs_a_pr_number(self):
        self.assertExit(self.script("wait"), 8, "wait.py <PR number>")

    def test_rejects_a_pr_number_python_cant_read(self):
        self.assertExit(self.script("wait", "²"), 8, "usage")

    def test_rejects_unknown_arguments(self):
        self.assertExit(self.script("wait", "1", "--bogus"), 8, "usage")

    def test_closed_pr(self):
        self.state(pull=pr(state="closed"), checks=[])
        self.assertExit(self.script("wait", "1"), 1, "was closed")

    def test_times_out(self):
        self.state(pull=pr(), checks=[])
        self.assertExit(self.script("wait", "1", env=WAIT0), 4, "Timed out")

    def test_updates_a_branch_behind_and_waits_for_green(self):
        self.state(pull=pr(), behind=2, checks=["failure"], then=[{}, DONE], runs=[GN])
        self.assertExit(self.script("wait", "1"), 0, "is ready to try")
        self.assertLogged("PUT /pulls/1/update-branch")

    def test_an_old_conflict_state_isnt_trusted_when_the_update_works(self):
        self.state(pull=pr(mergeable_state="dirty"), behind=2, checks=[], then=[{}, DONE], runs=[GN])
        self.assertExit(self.script("wait", "1"), 0, "is ready to try")

    def test_a_conflict_error_from_a_pr_that_just_merged_isnt_a_conflict(self):
        self.state(pull=pr(), behind=2, update_conflict=True, checks=[], then=[DONE], runs=[GN])
        r = self.script("wait", "1")
        self.assertExit(r, 0, "is ready to try")
        self.assertNotIn("HTTP 422", r.out)

    def test_prints_each_line_as_it_happens(self):
        self.state(pull=pr(draft=True), checks=[])
        proc = self.spawn("wait", "1", env={"WAIT_MIN": "1", "EVERY": "1"})
        lines = []
        reader = threading.Thread(target=lambda: lines.append(proc.stdout.readline()), daemon=True)
        reader.start()
        reader.join(10)
        self.assertEqual(lines, [b"PR #1 is a draft; marking it ready\n"])

    def test_runs_from_its_shebang(self):
        # env execs the file the way a shell does; on Windows only Git Bash's env reads the shebang
        r = subprocess.run([shutil.which("env"), (BIN / "wait.py").as_posix()],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(r.returncode, 8, r.stdout)


class RedPrTest(WaitTest):
    """A red PR that is up to date with beta: whose red it is depends on beta"""

    def red(self, *runs, pull=None):
        self.state(pull=pull or pr(), checks=["failure"], runs=list(runs))

    def test_red_pr_on_green_beta_is_yours(self):
        self.red(GO)
        self.assertExit(self.script("wait", "1"), 2, "is red; fix it first")

    def test_red_pr_on_red_beta(self):
        self.red(RO)
        self.assertExit(self.script("wait", "1"), 9, "is red, and so is beta (old7777, run 77)")

    def test_red_beta_is_reported_before_turning_auto_merge_on(self):
        self.red(RO, pull=NOAUTO)
        self.assertExit(self.script("wait", "1"), 9, "so is beta")
        self.assertNotLogged("pr merge")

    def test_skips_cancelled_runs_when_judging_beta(self):
        self.red(CANCELLED, RO)
        self.assertExit(self.script("wait", "1"), 9, "so is beta")

    def test_waits_while_beta_is_running(self):
        self.red(IO, RO)
        self.assertExit(self.script("wait", "1", env=WAIT0), 4, "Timed out")

    def test_says_it_waits_for_beta_ci_to_judge_the_red(self):
        self.red(IO, GO)
        self.assertExit(self.script("wait", "1", env=WAIT0), 4, "whether beta is red too")

    def test_wait_red_waits_for_beta_to_be_fixed(self):
        self.red(RO, pull=NOAUTO)
        self.assertExit(self.script("wait", "1", "--wait-red", env=WAIT0), 4, "beta isn't fixed yet")
        self.assertNotLogged("pr merge")

    def test_wait_red_still_reports_a_red_of_your_own(self):
        self.red(GO)
        self.assertExit(self.script("wait", "1", "--wait-red"), 2, "is red; fix it first")

    def test_wait_red_updates_retests_and_merges_once_beta_is_fixed(self):
        self.state(pull=pr(), checks=["failure"], runs=[RO],
                   then=[{}, {"top": {"behind": 1}}, {"merged": True, "state": "closed", "top": {"runs": [GN, RO]}}])
        self.assertExit(self.script("wait", "1", "--wait-red"), 0, "is ready to try")
        self.assertLogged("PUT /pulls/1/update-branch")


class QueueTest(WaitTest):
    """PR #5 is behind; the queue holds the other open PRs"""

    def test_says_it_waits_for_its_turn(self):
        self.state(pull=pr(), behind=2, checks=[], queue=[node(7, 0, PENDING, 1)])
        self.assertExit(self.script("wait", "5", env=WAIT0), 4, "waiting for its turn")
        self.assertNotLogged("update-branch")

    def test_updates_the_pr_whose_turn_it_is(self):
        self.state(pull=pr(), behind=2, checks=[], queue=[node(3, 2, None, 1)])
        self.script("wait", "5", env=WAIT0)
        self.assertLogged("PUT /pulls/3/update-branch")
        self.assertNotLogged("PUT /pulls/5/update-branch")

    def test_updates_its_own_branch_on_its_turn(self):
        self.state(pull=pr(), behind=2, checks=[], queue=[node(7, 2, None, 1)])
        self.script("wait", "5", env=WAIT0)
        self.assertLogged("PUT /pulls/5/update-branch")


class AfterMergeTest(ScriptTest):
    def test_red_beta(self):
        self.state(pull=MERGED, runs=[RN])
        self.assertExit(self.script("wait", "1"), 3, "beta is red")

    def test_fails_when_beta_ci_cant_be_read(self):
        self.state(pull=MERGED)
        self.assertExit(self.script("wait", "1"), 8, "wait.py failed")

    def test_wait_red_waits_until_beta_is_fixed(self):
        self.state(pull=MERGED, runs=[RN, RO], runs_then=[[GN, RN, RO]])
        self.assertExit(self.script("wait", "1", "--wait-red"), 0, "is ready to try")

    def test_wait_red_reports_a_red_of_your_own_that_nobody_fixes(self):
        self.state(pull=MERGED, runs=[RN, GO], pulls=[{"body": "Scope: search\nStatus: beta red at abc"}])
        self.assertExit(self.script("wait", "1", "--wait-red"), 3, "beta is red")

    def test_wait_red_waits_while_a_pr_claims_the_fix(self):
        self.state(pull=MERGED, runs=[RN, GO], runs_then=[[RN, GO], [GN, RN, GO]],
                   pulls=[{"body": "Scope: beta red at abc after #1\nStatus: started"}])
        self.assertExit(self.script("wait", "1", "--wait-red"), 0, "is ready to try")

    def test_wait_red_gives_a_merged_fix_time_to_show_its_ci(self):
        self.state(pull=MERGED, runs=[RN, GO], runs_then=[[GN, RN, GO]], pulls=[])
        self.assertExit(self.script("wait", "1", "--wait-red", env={"GRACE_MIN": "5"}), 0, "is ready to try")

    def test_reports_the_time_from_ready_to_merged_and_the_updates(self):
        events = [{"event": "labeled", "created_at": "2026-12-15T06:05:00Z"},
                  {"event": "ready_for_review", "created_at": "2026-12-15T06:10:00Z"}]
        commits = [commit("06:01", 1), commit("06:20", 2), commit("06:30", 2)]
        self.state(pull=MERGED, events=events, commits=commits, runs=[GN])
        self.assertExit(self.script("wait", "1"), 0, "PR #1 merged 32m after it was ready; updates from beta: 2")

    def test_leaves_out_merge_commits_the_branch_had_before_its_pr(self):
        # A sync PR's branch starts with the production branch's merge commits
        commits = [commit("05:00", 2), commit("05:30", 2), commit("06:20", 2)]
        self.state(pull=MERGED, commits=commits, runs=[GN])
        self.assertExit(self.script("wait", "1"), 0, "updates from beta: 1")

    def test_counts_from_the_pr_opening_when_it_never_was_a_draft(self):
        self.state(pull=MERGED, runs=[GN])
        self.assertExit(self.script("wait", "1"), 0, "PR #1 merged 42m after it was ready; updates from beta: 0")


def commit(time, parents):
    """A commit of the PR as GitHub lists it, committed at that time on the day the test PR opened"""
    return {"parents": [{}] * parents, "commit": {"committer": {"date": f"2026-12-15T{time}:00Z"}}}


def removal(reason, removal_id="r1"):
    """The latest time the merge queue took the PR out, as the merge queue state query returns it"""
    return {"timelineItems": {"nodes": [{"id": removal_id, "reason": reason}]}}


GROUP_RUN = {"conclusion": "failure", "head_sha": "g", "id": 55, "head_branch": "gh-readonly-queue/beta/pr-1-abc"}


class MergeQueueTest(WaitTest):
    """beta behind GitHub's merge queue: the queue tests and merges, wait.py queues the PR and reads why it left"""

    def queue(self, **state):
        self.state(**{"rules": ["merge_queue"], "pull": NOAUTO, "checks": ["success"], **state})

    def test_queues_a_green_pr_without_updating_it(self):
        self.queue(behind=2, then=[{}, DONE], runs=[GN])
        self.assertExit(self.script("wait", "1"), 0, "is ready to try")
        self.assertLogged("pr merge 1 --auto --match-head-commit h")
        self.assertNotLogged("update-branch")
        self.assertNotLogged("compare/beta...")

    def test_waits_for_a_green_check_before_queueing(self):
        self.queue(checks=[])
        self.assertExit(self.script("wait", "1", env=WAIT0), 4, "Timed out")
        self.assertNotLogged("pr merge")

    def test_reports_ci_waiting_for_approval_before_queueing(self):
        self.queue(checks=[], approval_runs=[{"id": 42, "html_url": "https://github.com/o/r/actions/runs/42"}])
        self.assertExit(self.script("wait", "1", env=WAIT0), 7, "run 42")
        self.assertNotLogged("pr merge")

    def test_a_pr_in_the_queue_waits_for_its_turn(self):
        self.queue(mq={"isInMergeQueue": True, "mergeQueueEntry": {"position": 3}})
        self.assertExit(self.script("wait", "1", env=WAIT0), 4, "PR #1 is number 3 in the merge queue")
        self.assertNotLogged("pr merge")

    def test_a_skipped_check_is_never_queued(self):
        self.queue(checks=["skipped"])
        self.assertExit(self.script("wait", "1"), 2, "if: always()")
        self.assertNotLogged("pr merge 1 --auto")

    def test_a_red_pr_isnt_queued(self):
        self.queue(checks=["failure"], runs=[GO])
        self.assertExit(self.script("wait", "1"), 2, "is red")
        self.assertNotLogged("pr merge 1 --auto")

    def test_a_conflict_is_reported_before_queueing(self):
        self.queue(pull=pr(auto_merge=None, mergeable=False), update_conflict=True)
        self.assertExit(self.script("wait", "1"), 5, "conflicts with beta")
        self.assertNotLogged("pr merge 1 --auto")

    def test_waits_until_github_knows_whether_the_pr_conflicts(self):
        self.queue(pull=pr(auto_merge=None, mergeable=None))
        self.assertExit(self.script("wait", "1", env=WAIT0), 4, "Timed out")
        self.assertNotLogged("pr merge")

    def test_looks_again_when_an_old_conflict_state_turns_out_wrong(self):
        self.queue(pull=pr(auto_merge=None, mergeable=False))
        self.assertExit(self.script("wait", "1", env=WAIT0), 4, "Timed out")
        self.assertLogged("update-branch")
        self.assertNotLogged("pr merge")

    def test_a_pr_that_failed_in_the_queue_is_red(self):
        self.queue(mq_then=[removal("failed_checks")], runs=[GO], group_runs=[GROUP_RUN])
        self.assertExit(self.script("wait", "1"), 2, "failed in the merge queue (run 55)")

    def test_a_pr_that_failed_in_the_queue_on_a_red_beta_isnt_this_prs(self):
        self.queue(mq_then=[removal("failed_checks")], runs=[RO])
        self.assertExit(self.script("wait", "1"), 9, "wait.py 1 --wait-red")

    def test_wait_red_queues_the_pr_again_once_beta_is_fixed(self):
        self.queue(mq_then=[removal("failed_checks")], runs=[RO], runs_then=[[GO], [GN]], then=[{}, {}, DONE])
        self.assertExit(self.script("wait", "1", "--wait-red"), 0, "is ready to try")
        self.assertLogged("pr merge 1 --auto --match-head-commit h")

    def test_a_queue_that_got_no_check_points_at_merge_group(self):
        self.queue(mq_then=[removal("checks_timed_out")])
        self.assertExit(self.script("wait", "1"), 2, "merge_group")

    def test_a_conflict_in_the_queue(self):
        self.queue(mq_then=[removal("merge_conflict")])
        self.assertExit(self.script("wait", "1"), 5, "conflicts with beta or a PR ahead of it")

    def test_taken_out_by_hand(self):
        self.queue(mq_then=[removal("manual")])
        self.assertExit(self.script("wait", "1"), 1, "taken out of the merge queue by hand")

    def test_an_unknown_reason_fails(self):
        self.queue(mq_then=[removal("something_new")])
        self.assertExit(self.script("wait", "1"), 8, "(something_new)")

    def test_a_removal_before_this_run_is_history(self):
        self.queue(mq=removal("failed_checks", "r0"), then=[{}, DONE], runs=[GN])
        self.assertExit(self.script("wait", "1"), 0, "is ready to try")
        self.assertLogged("pr merge 1 --auto --match-head-commit h")


if __name__ == "__main__":
    unittest.main()
