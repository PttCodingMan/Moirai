import unittest

from support import ScriptTest


class HotfixTest(ScriptTest):
    def setUp(self):
        super().setUp()
        self.make_repo()
        self.git("switch", "-q", "-c", "hotfix/crash", "origin/main")
        (self.cwd / "app.py").write_text("fixed")
        self.git("add", "app.py")
        self.git("commit", "-q", "-m", "fix the crash")
        self.git("push", "-q", "origin", "hotfix/crash")
        self.head = self.git("rev-parse", "HEAD")
        self.main = self.git("rev-parse", "origin/main")
        self.sync = f"sync/{self.main[:7]}"

    def pull(self, **changes):
        pr = {"number": 5, "state": "open", "merged": False, "draft": True, "auto_merge": None,
              "base": {"ref": "main"}, "head": {"ref": "hotfix/crash", "sha": self.head}}
        return {**pr, **changes}

    def hotfix(self, answer="y", env=None):
        return self.script("hotfix", "5", stdin=f"{answer}\n", env=env)

    MERGED = [{"merged": True, "state": "closed"}]

    def test_does_nothing_without_a_yes(self):
        self.state(pull=self.pull(), checks=["success"])
        result = self.hotfix("n")
        self.assertExit(result, 1, "Not merged")
        self.assertIn("fix the crash", result.out)
        self.assertIn("app.py", result.out)
        self.assertNotLogged("pr merge")
        self.assertNotLogged("pr ready")

    def test_refuses_a_pr_into_another_branch(self):
        self.state(pull=self.pull(base={"ref": "beta"}))
        self.assertExit(self.hotfix(), 1, "not into main")
        self.assertNotLogged("pr merge")

    def test_refuses_a_branch_outside_hotfix(self):
        self.state(pull=self.pull(head={"ref": "feat/crash", "sha": self.head}))
        self.assertExit(self.hotfix(), 1, "hotfix/")
        self.assertNotLogged("pr merge")

    def test_merges_the_listed_commit_and_opens_a_pr_into_beta(self):
        self.state(pull=self.pull(), checks=["success"], then=self.MERGED)
        result = self.hotfix()
        self.assertExit(result, 0, "scripts/wait.py 100")
        self.assertLogged("pr ready 5")
        self.assertLogged(f"pr merge 5 --auto --merge --match-head-commit {self.head}")
        self.assertIn(self.main, self.git("ls-remote", "origin", f"refs/heads/{self.sync}"))
        self.assertLogged(f"pr create --base beta --head {self.sync}")

    def test_merges_directly_when_the_pr_can_merge_at_once(self):
        self.state(pull=self.pull(), checks=["success"], merge_fails="auto", then=self.MERGED)
        self.assertExit(self.hotfix(), 0)
        self.assertLogged(f"pr merge 5 --merge --match-head-commit {self.head}")

    def test_stops_and_turns_auto_merge_off_when_the_pr_turns_red(self):
        self.state(pull=self.pull(), checks=["failure"])
        self.assertExit(self.hotfix(), 2, "red")
        self.assertLogged("pr merge 5 --disable-auto")

    def test_stops_when_the_branch_changes_after_the_yes(self):
        self.state(pull=self.pull(), checks=[], then=[{"head": {"ref": "hotfix/crash", "sha": "0" * 40}}])
        self.assertExit(self.hotfix(), 1, "changed")
        self.assertLogged("pr merge 5 --disable-auto")

    def test_stops_when_the_pr_is_closed(self):
        self.state(pull=self.pull(), checks=[], then=[{"state": "closed"}])
        self.assertExit(self.hotfix(), 1, "closed")

    def test_times_out(self):
        self.state(pull=self.pull(), checks=[])
        self.assertExit(self.hotfix(env={"WAIT_MIN": "0"}), 4, "Timed out")

    def test_a_merged_hotfix_goes_straight_to_the_pr_into_beta(self):
        self.state(pull=self.pull(merged=True, state="closed"))
        self.assertExit(self.hotfix(""), 0, "scripts/wait.py 100")
        self.assertNotLogged("pr merge")
        self.assertLogged(f"pr create --base beta --head {self.sync}")

    def test_reuses_an_open_pr_into_beta(self):
        self.state(pull=self.pull(merged=True, state="closed"), prs=[{"number": 101}])
        self.assertExit(self.hotfix(""), 0, "scripts/wait.py 101")
        self.assertNotLogged("pr create")

    def test_fails_with_8_when_github_cant_be_read(self):
        self.state()
        self.assertExit(self.hotfix(), 8)


if __name__ == "__main__":
    unittest.main()
