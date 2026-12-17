import time
import unittest

from support import BIN, MERGES_INTO_BETA, OPENED_WITH, ScriptTest, load, pull, run

start = load("start")
VERSION = load("plyline").VERSION

GREEN = run("success", "g0000001", 10, hours=3)
RED = run("failure", "r0000002", 52, hours=0.5)


def base_status(*runs):
    return start.base_status(list(runs), time.time())


def label(pr, stale_hours=3):
    return start.open_pr(pr, time.time(), stale_hours)


class BaseStatusTest(unittest.TestCase):
    def test_green_shows_the_commit(self):
        self.assertEqual(base_status(GREEN).text, "green (g000000)")

    def test_red_counts_hours_from_the_first_failure_after_the_last_green(self):
        status = base_status(RED, run("cancelled", "c0000001", 51, hours=1), run("timed_out", "r0000001", 50, hours=2.5), GREEN)
        self.assertEqual(status.text, "red for 2h (r000000, run 52)")
        self.assertEqual(status.red_hours, 2)

    def test_a_running_run_shows_the_result_before_it(self):
        self.assertEqual(base_status(run(None, "i0000001", 11, "in_progress"), GREEN).text,
                         "green (g000000), newer run in progress")

    def test_no_runs_means_no_result(self):
        self.assertEqual(base_status().text, "no CI result yet")

    def test_only_running_runs_mean_no_result_yet(self):
        self.assertEqual(base_status(run(None, "i0000001", 11, "in_progress")).text, "no CI result yet, run in progress")

    def test_the_last_green_commit_is_kept_while_red(self):
        self.assertEqual(base_status(RED, GREEN).green, "g0000001")


class NewerReleaseTest(unittest.TestCase):
    def test_a_higher_version_is_newer(self):
        self.assertTrue(start.is_newer("v0.10.0", "0.9.1"))

    def test_the_same_version_is_not_newer(self):
        self.assertFalse(start.is_newer("v1.2.3", "1.2.3"))

    def test_a_lower_version_is_not_newer(self):
        self.assertFalse(start.is_newer("v1.2.2", "1.2.3"))

    def test_a_tag_that_isnt_a_version_is_not_newer(self):
        self.assertFalse(start.is_newer("nightly", "1.2.3"))


class OpenPrTest(unittest.TestCase):
    def test_lists_scope_and_status(self):
        pr = pull(7, "Search", body="Scope: search\r\nStatus: writing tests\r\nx", hours=1)
        self.assertTrue(label(pr).text.startswith("[in progress] #7 Search | search | writing tests | "))

    def test_marks_missing_scope_and_status(self):
        pr = pull(8, "Login", draft=False, body=None, hours=2)
        self.assertTrue(label(pr).text.startswith("[ready] #8 Login | no scope | no status | "))

    def test_marks_a_pr_quiet_for_three_hours_as_stalled(self):
        self.assertTrue(label(pull(10, "Quiet", hours=3.05)).text.startswith("[stalled 3h] #10 Quiet"))

    def test_a_pr_quiet_for_less_than_three_hours_is_in_progress(self):
        self.assertTrue(label(pull(11, "Almost", hours=2.95)).text.startswith("[in progress] #11 Almost"))

    def test_marks_a_pr_from_a_fork_as_external(self):
        fork = {**pull(9, "Outside", draft=False), "head": {"repo": None}}
        self.assertTrue(label(fork).text.startswith("[external] #9"))


TWO = [pull(7, "Search", body="Scope: search\r\nStatus: writing tests\r\nx", hours=1),
       pull(8, "Login", draft=False, body=None, hours=2)]


class ListTest(ScriptTest):
    def test_shows_beta_ci(self):
        self.state(pulls=[], runs=[GREEN])
        self.assertExit(self.script("start"), 0, "beta: green (g000000)")

    def test_nobody_working(self):
        self.state(pulls=[], runs=[])
        self.assertExit(self.script("start"), 0, "0 in progress")

    def test_stops_when_beta_ci_cant_be_read(self):
        self.state(pulls=[])
        self.assertExit(self.script("start"), 1)

    def test_stalled_prs_are_not_counted(self):
        self.state(pulls=[*TWO, pull(10, "Quiet", hours=3.05), pull(11, "Almost", hours=2.95)], runs=[])
        r = self.script("start")
        self.assertExit(r, 0, "3 in progress")
        self.assertIn("[stalled 3h] #10 Quiet", r.out)

    def test_stalled_hours_can_be_changed(self):
        self.state(pulls=[*TWO, pull(10, "Quiet", hours=3.05), pull(11, "Almost", hours=2.95)], runs=[])
        self.assertExit(self.script("start", env={"STALE_H": "4"}), 0, "4 in progress")

    def test_prs_from_forks_are_not_counted(self):
        self.state(pulls=[*TWO, {**pull(9, "Outside", draft=False), "head": {"repo": None}}], runs=[])
        r = self.script("start")
        self.assertExit(r, 0, "2 in progress")
        self.assertIn("[external] #9", r.out)

    def test_tells_when_a_newer_plyline_is_released(self):
        self.state(pulls=[], runs=[], release={"tag_name": "v99.0.0", "html_url": "https://example.com/v99"})
        self.assertExit(self.script("start"), 0, f"Plyline: {VERSION} -> 99.0.0 available, see https://example.com/v99")

    def test_tells_how_to_update_plyline(self):
        self.state(pulls=[], runs=[], release={"tag_name": "v99.0.0", "html_url": "https://example.com/v99"})
        self.assertExit(self.script("start"), 0,
                        f"available, see https://example.com/v99. To update: {BIN.as_posix()}/update.py\n")

    def test_says_nothing_when_plyline_is_up_to_date(self):
        self.state(pulls=[], runs=[], release={"tag_name": f"v{VERSION}", "html_url": "https://example.com/same"})
        r = self.script("start")
        self.assertExit(r, 0)
        self.assertNotIn("Plyline:", r.out)

    def test_says_nothing_when_the_latest_release_cant_be_read(self):
        self.state(pulls=[], runs=[])
        r = self.script("start")
        self.assertExit(r, 0)
        self.assertNotIn("Plyline:", r.out)
        self.assertNotIn("Not Found", r.out)

    def test_says_nothing_when_the_release_check_times_out(self):
        self.state(pulls=[], runs=[], release={"tag_name": "v99.0.0", "html_url": "https://example.com/v99"},
                   release_delay_s=60)
        r = self.script("start")
        self.assertExit(r, 0)
        self.assertNotIn("Plyline:", r.out)

    def test_checks_for_a_release_only_without_arguments(self):
        self.make_repo()
        self.state(pulls=[], runs=[GREEN], release={"tag_name": "v99.0.0", "html_url": "https://example.com/v99"})
        r = self.script("start", "feat/q", "q", "q")
        self.assertExit(r, 0, "Worktree: ")
        self.assertNotIn("Plyline:", r.out)

    def test_prints_non_ascii_titles_scopes_and_statuses(self):
        self.state(pulls=[pull(7, "搜尋", body="Scope: 搜尋頁\r\nStatus: 寫測試中", hours=1)], runs=[])
        self.assertExit(self.script("start"), 0, "[in progress] #7 搜尋 | 搜尋頁 | 寫測試中 | ")


class OpenTest(ScriptTest):
    def setUp(self):
        super().setUp()
        self.green_commit = self.make_repo()
        self.tip = self.git("rev-parse", "origin/beta")

    def worktree(self, branch):
        return self.dir / "w-worktrees" / branch

    def test_opens_a_worktree_branch_and_draft_pr(self):
        self.state(pulls=TWO, runs=[GREEN])
        (self.cwd / "f").write_text("x")
        self.git("add", "f")
        self.assertExit(self.script("start", "feat/y", "New feature", "wiki"), 0, "Worktree: ")
        self.assertEqual(self.git("branch", "--show-current"), "beta")
        self.assertEqual(self.git("status", "--porcelain"), "A  f")
        self.assertEqual(self.git("branch", "--show-current", cwd=self.worktree("feat-y")), "feat/y")
        self.assertEqual(self.git("rev-parse", "HEAD~1", cwd=self.worktree("feat-y")), self.tip)
        self.assertIn("feat/y", self.git("ls-remote", "--heads", "origin", "feat/y"))
        self.assertLogged("pr create --draft --base beta --head feat/y --title New feature --body Scope: wiki\nStatus: started\n\n" + MERGES_INTO_BETA)

    def test_starts_with_a_non_ascii_title(self):
        self.state(pulls=[], runs=[GREEN])
        self.assertExit(self.script("start", "feat/u", "新功能", "首頁"), 0, "Worktree: ")
        self.assertEqual(self.git("log", "-1", "--format=%s", cwd=self.worktree("feat-u")), "Start: 新功能")
        self.assertLogged("--title 新功能 --body Scope: 首頁")

    def test_the_start_commit_asks_ci_to_skip_it(self):
        self.state(pulls=[], runs=[GREEN])
        self.assertExit(self.script("start", "feat/s", "Search", "search"), 0, "Worktree: ")
        self.assertEqual(self.git("log", "-1", "--format=%s", cwd=self.worktree("feat-s")), "Start: Search")
        self.assertIn("[skip ci]", self.git("log", "-1", "--format=%b", cwd=self.worktree("feat-s")))

    def test_branches_from_the_last_green_commit_while_beta_is_red(self):
        self.state(pulls=[], runs=[RED, run("success", self.green_commit, 10, hours=3)])
        self.assertExit(self.script("start", "feat/g", "g", "g"), 0, f"branching from last green {self.green_commit[:7]}")
        self.assertEqual(self.git("rev-parse", "HEAD~1", cwd=self.worktree("feat-g")), self.green_commit)

    def test_from_tip_branches_from_the_tip_while_beta_is_red(self):
        self.state(pulls=[], runs=[RED, run("success", self.green_commit, 10, hours=3)])
        self.assertExit(self.script("start", "feat/t", "t", "t", env={"FROM_TIP": "1"}), 0, "Worktree: ")
        self.assertEqual(self.git("rev-parse", "HEAD~1", cwd=self.worktree("feat-t")), self.tip)

    def test_branches_from_the_tip_when_no_run_was_green(self):
        self.state(pulls=[], runs=[RED])
        self.assertExit(self.script("start", "feat/n", "n", "n"), 0, "no green run found; branching from tip")
        self.assertEqual(self.git("rev-parse", "HEAD~1", cwd=self.worktree("feat-n")), self.tip)

    def test_from_a_fork_branches_from_the_upstream_beta_and_opens_the_pr_there(self):
        upstream, fork = self.dir / "o" / "r.git", self.dir / "f" / "r.git"
        self.git("clone", "-q", "--bare", str(self.dir / "o.git"), str(fork), cwd=self.dir)
        self.git("init", "-q", "--bare", "-b", "main", str(upstream), cwd=self.dir)
        # Forward slashes even on Windows, as in the GitHub URLs the remotes have for real
        self.git("remote", "set-url", "origin", fork.as_posix())
        self.git("remote", "add", "upstream", upstream.as_posix())
        # The fork's beta stays where it was forked; upstream's has moved on
        self.git("commit", "-q", "--allow-empty", "-m", "C")
        self.git("push", "-q", "upstream", "beta")
        upstream_tip = self.git("rev-parse", "HEAD")
        self.state(full_name="o/r", pulls=[], runs=[GREEN])
        self.assertExit(self.script("start", "feat/x", "x", "x"), 0, "Worktree: ")
        self.assertEqual(self.git("rev-parse", "HEAD~1", cwd=self.worktree("feat-x")), upstream_tip)
        self.assertIn("feat/x", self.git("ls-remote", "--heads", "origin", "feat/x"))
        self.assertLogged("pr create --draft --base beta --head f:feat/x")

    def test_a_hotfix_branches_from_main_and_opens_the_pr_into_main(self):
        self.state(pulls=[], runs=[RED, run("success", self.green_commit, 10, hours=3)])
        self.assertExit(self.script("start", "hotfix/crash", "Fix the crash", "crash", env={"HOTFIX": "1"}), 0, "Worktree: ")
        self.assertEqual(self.git("rev-parse", "HEAD~1", cwd=self.worktree("hotfix-crash")), self.git("rev-parse", "origin/main"))
        self.assertLogged("pr create --draft --base main --head hotfix/crash --title Fix the crash")
        self.assertLogged("Status: started\n\n" + OPENED_WITH + "a hotfix for main. It merges once a person approves it, "
                          "and main is then brought back into beta.")

    def test_a_hotfix_needs_a_branch_under_hotfix(self):
        self.state(pulls=[], runs=[GREEN])
        self.assertExit(self.script("start", "feat/crash", "c", "c", env={"HOTFIX": "1"}), 1, "hotfix/")
        self.assertFalse(self.worktree("feat-crash").exists())
        self.assertEqual(self.git("ls-remote", "--heads", "origin", "feat/crash"), "")
        self.assertNotLogged("pr create")

    def test_needs_a_title_and_scope(self):
        self.state(pulls=[], runs=[GREEN])
        self.assertExit(self.script("start", "feat/m"), 1, "title required")
        self.assertExit(self.script("start", "feat/m", "m"), 1, "scope required")


if __name__ == "__main__":
    unittest.main()
