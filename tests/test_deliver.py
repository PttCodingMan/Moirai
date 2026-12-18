"""deliver: what the integration branch brings, for the person who sends it on to the target branch"""
import os
import re

from support import BASE, EMPTY_TREE, TESTS, PlylineTest, git, write

WORKFLOW = {".github/workflows/ci.yml": "on: push\n"}
DROP_THREE = TESTS.replace("    def test_three(self):\n        self.assertEqual(1, 1)\n\n", "")


class DeliverTest(PlylineTest):
    def merge(self, branch, files, title=None, reason=None):
        worktree = self.start(branch, files, title=title)
        if reason:
            stopped = self.plyline(worktree, "wait")
            self.assertExit(stopped, 11)
            digest = re.search(r'--risk "([0-9a-f]{8}) <reason>"', stopped.out)[1]
            self.assertExit(self.plyline(worktree, "status", "--risk", f"{digest} {reason}"), 0)
        self.assertExit(self.plyline(worktree, "wait"), 0)
        return worktree

    def outside(self, files, message):
        """A commit that reaches beta without plyline wait, as a direct push does"""
        if self.SELF:
            tree = self.tmp / "outside"
            git(self.main, "worktree", "add", "-q", str(tree), BASE)
        else:
            tree = self.tmp / "outside"
            git(self.tmp, "clone", "-q", "-b", BASE, str(self.remote), str(tree))
        git(tree, "config", "user.name", "someone")
        git(tree, "config", "user.email", "someone@example.invalid")
        write(tree, files, message)
        if not self.SELF:
            git(tree, "push", "-q", "origin", f"HEAD:{BASE}")
        else:
            git(self.main, "worktree", "remove", str(tree))

    def test_lists_each_merge_in_order_with_its_reason_and_marks_what_came_in_around_plyline(self):
        self.merge("feat/search", {"feature_search.py": "def main(): pass\n"}, title="Redo search")
        self.merge("ci-job", WORKFLOW, title="Run the new job", reason="the job runs the search tests")
        self.outside({"feature_hotfix.py": "def main(): pass\n"}, "quick fix straight onto beta")
        result = self.plyline(self.main, "deliver")
        self.assertExit(result, 0)
        out = result.out
        self.assertIn("2 tasks, 1 commit without plyline wait", out)
        self.assertLess(out.index("Redo search"), out.index("Run the new job"))
        self.assertLess(out.index("Run the new job"), out.index("quick fix straight onto beta"))
        self.assertIn("scope: scope of feat/search", out)
        ci = out[out.index("Run the new job"):out.index("quick fix")]
        self.assertIn("[risk]", ci)
        self.assertIn("Risk: the job runs the search tests", ci)
        self.assertNotRegex(ci, r"Risk: [0-9a-f]{8} ")
        self.assertIn(".github/workflows/ci.yml", ci)
        self.assertIn("check: ", ci)
        self.assertNotIn("[risk]", out[out.index("Redo search"):out.index("Run the new job")])
        self.assertIn("[without plyline wait]", next(l for l in out.splitlines() if "quick fix" in l))

    def test_since_limits_the_list(self):
        self.merge("first", {"feature_first.py": "def main(): pass\n"}, title="First task")
        since = git(self.store, "rev-parse", BASE)
        self.merge("second", {"feature_second.py": "def main(): pass\n"}, title="Second task")
        out = self.plyline(self.main, "deliver", "--since", since).out
        self.assertIn("Second task", out)
        self.assertNotIn("First task", out)

    def test_says_when_there_is_nothing_to_deliver(self):
        self.assertExit(self.plyline(self.main, "deliver"), 0, "nothing to deliver")

    def test_into_names_the_target_branch_and_an_unknown_one_is_explained(self):
        self.merge("only", {"feature_only.py": "def main(): pass\n"}, title="Only task")
        self.assertExit(self.plyline(self.main, "deliver", "--into", "main"), 0, "Only task")
        self.assertExit(self.plyline(self.main, "deliver", "--into", "nope"), 8, "nope")

    def test_a_target_that_shares_no_history_with_the_base_is_explained(self):
        unrelated = git(self.main, "commit-tree", EMPTY_TREE, "-m", "a history of its own")
        if self.SELF:
            git(self.main, "branch", "elsewhere", unrelated)
        else:
            git(self.main, "push", "-q", "origin", f"{unrelated}:refs/heads/elsewhere")
        result = self.plyline(self.main, "deliver", "--into", "elsewhere")
        self.assertExit(result, 8, "share no history")
        self.assertIn("--since <commit>", result.out)


if hasattr(os, "openpty"):
    class ApprovedDeliverTest(PlylineTest):
        """Lost tests a person approved show with the approval; Windows has no pseudo terminal to approve from"""

        def test_an_approved_lost_test_shows_the_approval_and_the_test(self):
            worktree = self.start("lost", {"test_lib.py": DROP_THREE}, title="Drop a duplicate test")
            stopped = self.plyline(worktree, "wait")
            digest = re.search(r'--risk "([0-9a-f]{8}) <reason>"', stopped.out)[1]
            self.plyline(worktree, "status", "--risk", f"{digest} test_three repeated test_two")
            self.assertExit(self.plyline(worktree, "wait"), 10)
            self.approve(self.main, "lost")
            self.assertExit(self.plyline(worktree, "wait"), 0)
            out = self.plyline(self.main, "deliver").out
            self.assertIn("Risk: test_three repeated test_two", out)
            self.assertRegex(out, r"approved: [0-9a-f]{8} \(1 test lost\) by \S+")
            self.assertIn("tests removed: test_three", out)


class DeliverInOneRepoTest(DeliverTest):
    SELF = True
