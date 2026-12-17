import unittest

from support import BIN, MERGES_INTO_BETA, ScriptTest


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

    def open_pr(self, head):
        self.state(pull=self.pull(head={"ref": "hotfix/crash", "sha": head}))

    MERGED = [{"merged": True, "state": "closed"}]

    def test_rejects_a_pr_number_python_cant_read(self):
        result = self.script("hotfix", "²")
        self.assertExit(result, 8, "usage")
        self.assertNotIn("Traceback", result.out)

    def test_does_nothing_without_a_yes(self):
        self.state(pull=self.pull(), checks=["success"])
        result = self.hotfix("n")
        self.assertExit(result, 1, "Not merged")
        self.assertIn("fix the crash", result.out)
        self.assertIn("app.py", result.out)
        self.assertNotLogged("pr merge")
        self.assertNotLogged("pr ready")

    def test_marks_risky_changes_in_the_list(self):
        self.git("switch", "-q", "hotfix/crash")
        (self.cwd / ".github").mkdir()
        (self.cwd / ".github/ci.yml").write_text("x")
        self.git("add", ".github/ci.yml")
        self.git("commit", "-q", "-m", "change CI")
        self.git("push", "-q", "origin", "hotfix/crash")
        self.open_pr(self.git("rev-parse", "HEAD"))
        result = self.hotfix("n")
        self.assertIn("\n  .github/ci.yml  [risk]\n", result.out)
        self.assertIn("\n  app.py\n", result.out)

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
        self.assertExit(result, 0, f"{BIN.as_posix()}/wait.py 100")
        self.assertLogged("pr ready 5")
        self.assertLogged(f"pr merge 5 --auto --merge --match-head-commit {self.head}")
        self.assertIn(self.main, self.git("ls-remote", "origin", f"refs/heads/{self.sync}"))
        self.assertLogged(f"pr create --base beta --head {self.sync}")
        self.assertLogged("Status: waiting to merge\n\n" + MERGES_INTO_BETA)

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
        self.assertExit(self.hotfix(""), 0, f"{BIN.as_posix()}/wait.py 100")
        self.assertNotLogged("pr merge")
        self.assertLogged(f"pr create --base beta --head {self.sync}")

    def test_reuses_an_open_pr_into_beta(self):
        self.state(pull=self.pull(merged=True, state="closed"), prs=[{"number": 101}])
        self.assertExit(self.hotfix(""), 0, f"{BIN.as_posix()}/wait.py 101")
        self.assertNotLogged("pr create")

    def test_fails_with_8_when_github_cant_be_read(self):
        self.state()
        self.assertExit(self.hotfix(), 8)


GITLAB = {"FORGE": "gitlab"}


def pipeline(status, sha):
    return {"id": 9, "sha": sha, "status": status, "source": "merge_request_event", "created_at": "2026-12-15T06:00:00.000Z",
            "web_url": "http://gl/o/r/-/pipelines/9"}


class GitLabHotfixTest(HotfixTest):
    """The same flow on GitLab, where the PR is merge request !5 and its pipeline takes the place of the checks"""

    def mr(self, **changes):
        mr = {"iid": 5, "state": "opened", "draft": True, "title": "Draft: Fix the crash", "description": "",
              "sha": self.head, "source_branch": "hotfix/crash", "target_branch": "main",
              "merge_when_pipeline_succeeds": False, "head_pipeline": pipeline("running", self.head),
              "has_conflicts": False, "merge_commit_sha": None, "created_at": "2026-12-15T06:00:00.000Z",
              "merged_at": None, "updated_at": "2026-12-15T06:00:00.000Z", "source_project_id": 1,
              "target_project_id": 1, "user": {"can_merge": True}}
        return {**mr, **changes}

    def gitlab(self, mr, then=(), mrs=()):
        self.state(mr=mr, then=list(then), mrs=list(mrs))

    def open_pr(self, head):
        self.gitlab(self.mr(sha=head))

    def hotfix(self, answer="y", env=None):
        return self.script("hotfix", "5", stdin=f"{answer}\n", env={**GITLAB, **(env or {})})

    MERGED = [{"state": "merged"}]

    def test_does_nothing_without_a_yes(self):
        self.gitlab(self.mr())
        result = self.hotfix("n")
        self.assertExit(result, 1, "Not merged")
        self.assertIn("fix the crash", result.out)
        self.assertIn("app.py", result.out)
        self.assertNotLogged("merge_requests/5/merge")
        self.assertNotLogged("mr update")

    def test_refuses_a_pr_into_another_branch(self):
        self.gitlab(self.mr(target_branch="beta"))
        self.assertExit(self.hotfix(), 1, "not into main")
        self.assertNotLogged("merge_requests/5/merge")

    def test_refuses_a_branch_outside_hotfix(self):
        self.gitlab(self.mr(source_branch="feat/crash"))
        self.assertExit(self.hotfix(), 1, "hotfix/")
        self.assertNotLogged("merge_requests/5/merge")

    def test_merges_the_listed_commit_and_opens_a_pr_into_beta(self):
        self.gitlab(self.mr(), then=self.MERGED)
        result = self.hotfix()
        self.assertExit(result, 0, f"{BIN.as_posix()}/wait.py 100")
        self.assertLogged("glab mr update 5 --ready")
        self.assertLogged("glab PUT projects/:id/merge_requests/5/merge")
        self.assertIn(self.main, self.git("ls-remote", "origin", f"refs/heads/{self.sync}"))
        created = self.saved_state()["mrs"][0]
        self.assertEqual((created["source_branch"], created["target_branch"], created["draft"]), (self.sync, "beta", False))
        self.assertTrue(created["description"].endswith("Status: waiting to merge\n\n" + MERGES_INTO_BETA))

    def test_merges_directly_when_the_pr_can_merge_at_once(self):
        self.gitlab(self.mr(draft=False, head_pipeline=pipeline("success", self.head)), then=self.MERGED)
        self.assertExit(self.hotfix(), 0, "PR #5: merged directly")
        self.assertNotLogged("mr update")

    def test_stops_and_turns_auto_merge_off_when_the_pr_turns_red(self):
        for status in ("failed", "skipped"):
            with self.subTest(status):
                self.gitlab(self.mr(head_pipeline=pipeline(status, self.head)))
                self.assertExit(self.hotfix(), 2, "red")
                self.assertLogged("glab POST projects/:id/merge_requests/5/cancel_merge_when_pipeline_succeeds")

    def test_stops_when_the_branch_changes_after_the_yes(self):
        self.gitlab(self.mr(), then=[{"sha": "0" * 40}])
        self.assertExit(self.hotfix(), 1, "changed after the yes")

    def test_stops_when_the_branch_changes_while_it_waits(self):
        self.gitlab(self.mr(), then=[{}, {"sha": "0" * 40}])
        self.assertExit(self.hotfix(), 1, "changed after the yes")
        self.assertLogged("cancel_merge_when_pipeline_succeeds")

    def test_stops_when_gitlab_refuses_the_merge(self):
        self.state(mr=self.mr(), then=[], mrs=[], merge_refusals=["422 Branch cannot be merged (HTTP 422)"])
        self.assertExit(self.hotfix(), 1, "422 Branch cannot be merged")

    def test_stops_when_the_pr_is_closed(self):
        self.gitlab(self.mr(), then=[{"state": "closed"}])
        self.assertExit(self.hotfix(), 1, "closed")

    def test_times_out(self):
        self.gitlab(self.mr())
        self.assertExit(self.hotfix(env={"WAIT_MIN": "0"}), 4, "Timed out")

    def test_a_merged_hotfix_goes_straight_to_the_pr_into_beta(self):
        self.gitlab(self.mr(state="merged"))
        self.assertExit(self.hotfix(""), 0, f"{BIN.as_posix()}/wait.py 100")
        self.assertNotLogged("merge_requests/5/merge")

    def test_reuses_an_open_pr_into_beta(self):
        self.gitlab(self.mr(state="merged"), mrs=[{"iid": 101, "source_branch": self.sync, "target_branch": "beta"}])
        self.assertExit(self.hotfix(""), 0, f"{BIN.as_posix()}/wait.py 101")
        self.assertNotLogged("POST projects/:id/merge_requests\n")

    def test_fails_with_8_when_github_cant_be_read(self):
        self.state(mrs=[])
        self.assertExit(self.hotfix(), 8)


if __name__ == "__main__":
    unittest.main()
