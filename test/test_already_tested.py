"""already_tested.py: CI on beta skips the tests only for code a green tests-passed already covered"""
import unittest

import already_tested


class FakeGitHub:
    """Answers the REST paths already_tested.py reads; any other path fails, as an unknown endpoint would"""

    def __init__(self, trees, pulls=(), checks=None):
        self.trees = trees
        self.pulls = {sha: [{"head": {"sha": head}} for head in heads] for sha, heads in dict(pulls).items()}
        self.checks = checks or {}

    def __call__(self, path):
        if path.startswith("git/commits/") and path.split("/")[2] in self.trees:
            return {"tree": {"sha": self.trees[path.split("/")[2]]}}
        if path.endswith("/pulls"):
            return self.pulls.get(path.split("/")[1], [])
        if "/check-runs?check_name=tests-passed" in path:
            return {"check_runs": [{"conclusion": c} for c in self.checks.get(path.split("/")[1], [])]}
        raise already_tested.plyline.CommandFailed(f"no such path {path}")


def tested(github):
    return already_tested.tested_by("merge", "tests-passed", github)


class AlreadyTestedTest(unittest.TestCase):
    def test_a_merged_pr_head_with_the_same_tree_and_green_check_covers_the_commit(self):
        github = FakeGitHub({"merge": "t1", "head": "t1"}, {"merge": ["head"]}, {"head": ["success"]})
        self.assertEqual(tested(github), "head")

    def test_a_squash_merge_is_covered_through_its_pr_head(self):
        github = FakeGitHub({"merge": "t1", "other": "t9", "head": "t1"}, {"merge": ["other", "head"]},
                            {"other": ["success"], "head": ["success"]})
        self.assertEqual(tested(github), "head")

    def test_the_merge_queue_commit_itself_with_a_green_check_is_covered(self):
        github = FakeGitHub({"merge": "t1"}, checks={"merge": ["success"]})
        self.assertEqual(tested(github), "merge")

    def test_one_green_run_among_others_covers_the_commit(self):
        github = FakeGitHub({"merge": "t1", "head": "t1"}, {"merge": ["head"]}, {"head": ["failure", "success"]})
        self.assertEqual(tested(github), "head")

    def test_a_pr_head_with_another_tree_doesnt_cover_the_commit(self):
        github = FakeGitHub({"merge": "t1", "head": "t2"}, {"merge": ["head"]}, {"head": ["success"]})
        self.assertIsNone(tested(github))

    def test_a_check_that_isnt_green_doesnt_cover_the_commit(self):
        for conclusions in ([], ["failure"], [None], ["cancelled"], ["skipped"], ["neutral"]):
            github = FakeGitHub({"merge": "t1", "head": "t1"}, {"merge": ["head"]}, {"head": conclusions})
            self.assertIsNone(tested(github), conclusions)

    def test_a_commit_no_pr_merged_isnt_covered(self):
        github = FakeGitHub({"merge": "t1"})
        self.assertIsNone(tested(github))

    def test_main_exits_0_only_when_covered_and_1_when_not_or_github_fails(self):
        covered = FakeGitHub({"merge": "t1"}, checks={"merge": ["success"]})
        self.assertEqual(already_tested.main(["merge", "tests-passed"], covered), 0)
        self.assertEqual(already_tested.main(["merge", "tests-passed"], FakeGitHub({"merge": "t1"})), 1)
        self.assertEqual(already_tested.main(["merge", "tests-passed"], FakeGitHub({})), 1)

    def test_main_refuses_wrong_arguments(self):
        with self.assertRaises(SystemExit) as stop:
            already_tested.main(["merge"], FakeGitHub({}))
        self.assertNotEqual(stop.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
