"""wait.py's gate: a PR that changes CI files or scripts, or removes test lines, waits for a person before it merges"""
import re
import unittest

from support import ScriptTest
from test_wait import DONE, GN, RO, pr
from test_wait_gitlab import GITLAB, mr, pipeline

DIGEST = re.compile(r"plyline-approved ([0-9a-f]{8})")


class GateTest(ScriptTest):
    def setUp(self):
        super().setUp()
        self.make_repo()

    def change(self, branch, files, start="beta", message="change"):
        """Commits these files ({path: text, or None to delete}) on the branch, pushes it and returns the commit"""
        if branch not in self.git("branch", "--format=%(refname:short)").split():
            self.git("branch", branch, start)
        self.git("switch", "-q", branch)
        for path, text in files.items():
            if text is None:
                self.git("rm", "-q", path)
                continue
            (self.cwd / path).parent.mkdir(parents=True, exist_ok=True)
            (self.cwd / path).write_text(text)
            self.git("add", path)
        self.git("commit", "-q", "-m", message)
        self.git("push", "-q", "origin", branch)
        sha = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "beta")
        return sha

    def merge_beta(self, branch):
        self.git("switch", "-q", branch)
        self.git("merge", "-q", "--no-edit", "beta")
        self.git("push", "-q", "origin", branch)
        sha = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "beta")
        return sha

    def digest(self, result):
        self.assertExit(result, 10)
        return DIGEST.search(result.out)[1]


class GitHubGateTest(GateTest):
    def wait(self, head, env=None, **state):
        """wait.py for a PR with this head; unless a later read (then) merges it, it would wait forever, so it doesn't"""
        self.state(**{"pull": pr(head={"sha": head}), "checks": [], "runs": [GN], **state})
        return self.script("wait", "1", env={**({} if "then" in state else {"WAIT_MIN": "0"}), **(env or {})})

    def test_stops_a_pr_that_changes_ci(self):
        head = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        r = self.wait(head)
        digest = self.digest(r)
        self.assertIn("  .github/workflows/ci.yml\n", r.out)
        self.assertIn(f'gh pr comment 1 --body "plyline-approved {digest}"', r.out)

    def test_turns_auto_merge_off_and_makes_the_pr_a_draft_again(self):
        head = self.change("feat", {"scripts/wait.py": "x\n"})
        self.assertExit(self.wait(head), 10)
        self.assertLogged("pr merge 1 --disable-auto")
        self.assertLogged("pr ready 1 --undo")
        self.assertEqual(self.saved_state()["pull"]["auto_merge"], None)
        self.assertTrue(self.saved_state()["pull"]["draft"])

    def test_stops_a_pr_that_removes_test_lines(self):
        self.change("beta", {"test/test_a.py": "assert f(1)\nassert f(2)\nassert f(3)\n"})
        head = self.change("feat", {"test/test_a.py": "assert f(1)\n"})
        self.assertExit(self.wait(head), 10, "  test/test_a.py (test lines removed: 2)\n")

    def test_stops_a_pr_that_deletes_a_test_file_main_has(self):
        self.change("main", {"test/test_a.py": "assert f(1)\n"})
        self.git("merge", "-q", "--no-edit", "main")
        self.git("push", "-q", "origin", "beta")
        head = self.change("feat", {"test/test_a.py": None})
        self.assertExit(self.wait(head), 10, "test/test_a.py (test lines removed: 1)")

    def test_lets_a_pr_with_new_code_and_tests_merge(self):
        head = self.change("feat", {"app.py": "x\n", "test/test_app.py": "assert app()\n"})
        self.assertExit(self.wait(head, then=[DONE]), 0, "is ready to try")

    def test_reads_the_risky_paths_from_risk_paths(self):
        head = self.change("feat", {"bin/wait.py": "x\n"})
        self.assertExit(self.wait(head, env={"RISK_PATHS": "bin/"}), 10, "  bin/wait.py\n")

    def test_leaves_a_draft_a_draft(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        self.assertExit(self.wait(head, pull=pr(head={"sha": head}, draft=True)), 10, "It is a draft and auto-merge is off")
        self.assertNotLogged("pr ready 1")

    def test_stops_before_marking_the_pr_ready_or_turning_auto_merge_on(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        self.state(pull=pr(head={"sha": head}, draft=True, auto_merge=None), checks=[])
        self.assertExit(self.script("wait", "1", env={"WAIT_MIN": "0"}), 10)
        self.assertNotLogged("pr ready 1\n")
        self.assertNotLogged("pr merge 1 --auto")

    def approve(self, digest, login="boss", permission="write"):
        return {"comments": [{"body": "Looks fine", "user": {"login": "agent"}},
                             {"body": f"plyline-approved {digest}\n", "user": {"login": login}}],
                "permissions": {login: permission}}

    def test_a_persons_approval_lets_it_merge(self):
        head = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        digest = self.digest(self.wait(head))
        r = self.wait(head, then=[DONE], **self.approve(digest))
        self.assertExit(r, 0, "is ready to try")
        self.assertIn(f"PR #1: a person approved its risky changes ({digest})", r.out)

    def test_an_approval_from_someone_who_cant_write_to_the_repo_doesnt_count(self):
        head = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        digest = self.digest(self.wait(head))
        self.assertExit(self.wait(head, **self.approve(digest, "stranger", "read")), 10)

    def test_an_approval_names_the_whole_comment(self):
        head = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        digest = self.digest(self.wait(head))
        state = self.approve(digest)
        state["comments"][1]["body"] = f"Don't post plyline-approved {digest} yet"
        self.assertExit(self.wait(head, **state), 10)

    def test_an_approval_still_counts_after_an_update_from_beta(self):
        before = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        digest = self.digest(self.wait(before))
        self.change("beta", {"other.py": "x\n"})
        after = self.merge_beta("feat")
        self.assertEqual(self.digest(self.wait(after)), digest)
        self.assertExit(self.wait(after, then=[DONE], **self.approve(digest)), 0, "is ready to try")

    def test_an_approval_still_counts_after_beta_changes_another_part_of_an_approved_file(self):
        self.change("beta", {".github/workflows/ci.yml": "on: push\n\n\n\njobs: {}\n"})
        before = self.change("feat", {".github/workflows/ci.yml": "on: pull_request\n\n\n\njobs: {}\n"})
        digest = self.digest(self.wait(before))
        self.change("beta", {".github/workflows/ci.yml": "on: push\n\n\n\njobs: {test: {}}\n"})
        after = self.merge_beta("feat")
        self.assertEqual(self.digest(self.wait(after)), digest)

    def test_a_change_to_an_approved_file_needs_a_new_approval(self):
        before = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        digest = self.digest(self.wait(before))
        after = self.change("feat", {".github/workflows/ci.yml": "on: pull_request\n"})
        self.assertNotEqual(self.digest(self.wait(after, **self.approve(digest))), digest)

    def test_another_risky_file_needs_a_new_approval(self):
        before = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        digest = self.digest(self.wait(before))
        after = self.change("feat", {"scripts/s.sh": "x\n"})
        self.assertNotEqual(self.digest(self.wait(after, **self.approve(digest))), digest)

    def test_checks_a_push_made_while_it_waits(self):
        safe = self.change("feat", {"app.py": "x\n"})
        risky = self.change("feat", {".github/workflows/ci.yml": "x\n"})
        self.state(pull=pr(head={"sha": safe}), checks=[], then=[{"head": {"sha": risky}}])
        self.assertExit(self.script("wait", "1", env={"WAIT_MIN": "1"}), 10, ".github/workflows/ci.yml")

    def test_lets_in_content_main_already_has(self):
        # Reverting a change that never reached main gives back main's content
        self.change("main", {".github/workflows/ci.yml": "on: push\n"})
        self.change("beta", {".github/workflows/ci.yml": "on: push\n"})
        self.change("beta", {".github/workflows/ci.yml": "on: [push, pull_request]\n"})
        head = self.change("revert", {".github/workflows/ci.yml": "on: push\n"})
        self.assertExit(self.wait(head, then=[DONE]), 0, "is ready to try")

    def test_lets_in_main_brought_into_beta_after_a_hotfix(self):
        self.change("main", {".github/workflows/ci.yml": "fixed\n"})
        self.assertExit(self.wait(self.git("rev-parse", "main"), then=[DONE]), 0, "is ready to try")

    def merge_pr(self, branch, files):
        """A PR with these changes, merged into beta with a merge commit as GitHub does; returns the merge commit"""
        self.change(branch, files)
        self.git("merge", "-q", "--no-ff", "-m", f"Merge pull request from {branch}", branch)
        self.git("push", "-q", "origin", "beta")
        return self.git("rev-parse", "HEAD")

    def promote(self, files):
        """These files in main, and main promoted into beta"""
        self.change("main", files)
        self.git("merge", "-q", "--no-edit", "main")
        self.git("push", "-q", "origin", "beta")

    def test_lets_in_a_sync_pr_whose_hotfix_edits_one_test_and_deletes_another(self):
        self.promote({"test/test_a.py": "assert f(1)\nassert f(2)\n", "test/test_b.py": "assert g(1)\n"})
        self.change("main", {"test/test_a.py": "assert f(1)\n", "test/test_b.py": None})
        self.git("push", "-q", "origin", "main:sync")
        self.assertExit(self.wait(self.git("rev-parse", "main"), then=[DONE]), 0, "is ready to try")
        self.change("beta", {"other.py": "x\n"})
        self.assertExit(self.wait(self.merge_beta("sync"), then=[DONE]), 0, "is ready to try")

    def test_stops_deleting_the_test_file_of_a_pr_whose_code_stays(self):
        self.merge_pr("feat", {"app.py": "x\n", "test/test_app.py": "assert app()\n"})
        head = self.change("drop", {"test/test_app.py": None})
        self.assertExit(self.wait(head), 10, "test/test_app.py (test lines removed: 1)")

    def test_stops_restoring_a_test_to_mains_version_while_beta_has_newer_assertions(self):
        self.promote({"app.py": "1\n", "test/test_app.py": "assert app() == 1\n"})
        self.merge_pr("feat", {"app.py": "2\n", "test/test_app.py": "assert app() == 1\nassert app.cache() == 2\n"})
        head = self.change("restore", {"test/test_app.py": "assert app() == 1\n"})
        self.assertExit(self.wait(head), 10, "test/test_app.py (test lines removed: 1)")

    def test_lets_in_a_full_revert_of_a_merge_that_never_reached_main(self):
        self.promote({"app.py": "1\n", "test/test_app.py": "assert app() == 1\n"})
        merge = self.merge_pr("feat", {"app.py": "2\n", "test/test_app.py": "assert app() == 2\nassert app.cache()\n",
                                       ".github/workflows/ci.yml": "on: push\n"})
        self.git("switch", "-q", "-c", "revert", "beta")
        self.git("revert", "--no-edit", "-m", "1", merge)
        self.git("push", "-q", "origin", "revert")
        self.assertExit(self.wait(self.git("rev-parse", "HEAD"), then=[DONE]), 0, "is ready to try")

    def test_stops_a_revert_when_a_later_pr_changed_one_of_its_files(self):
        self.promote({"app.py": "1\n2\n3\n4\n5\n6\n", "test/test_app.py": "assert app()\n"})
        merge = self.merge_pr("feat", {"app.py": "one\n2\n3\n4\n5\n6\n",
                                       "test/test_app.py": "assert app()\nassert app.one()\n"})
        self.merge_pr("later", {"app.py": "one\n2\n3\n4\n5\nsix\n"})
        self.git("switch", "-q", "-c", "revert", "beta")
        self.git("revert", "--no-edit", "-m", "1", merge)
        self.git("push", "-q", "origin", "revert")
        self.assertExit(self.wait(self.git("rev-parse", "HEAD")), 10, "test/test_app.py (test lines removed: 1)")

    def test_a_contributor_who_cant_write_to_the_repo_gets_6_first(self):
        head = self.change("feat", {".github/workflows/ci.yml": "x\n"})
        self.assertExit(self.wait(head, can_push=False), 6, "a maintainer merges it")
        self.assertNotLogged("--undo")

    def test_fetches_the_head_of_a_pr_from_a_fork(self):
        other = self.dir / "fork"
        self.git("clone", "-q", str(self.dir / "o.git"), str(other), cwd=self.dir)
        self.git("switch", "-q", "-c", "feat", "origin/beta", cwd=other)
        (other / ".gitlab-ci.yml").write_text("x\n")
        self.git("add", ".gitlab-ci.yml", cwd=other)
        self.git("commit", "-q", "-m", "change", cwd=other)
        self.git("push", "-q", "origin", "HEAD:refs/pull/1/head", cwd=other)
        self.assertExit(self.wait(self.git("rev-parse", "HEAD", cwd=other)), 10, ".gitlab-ci.yml")

    def test_fails_when_the_head_cant_be_fetched(self):
        self.assertExit(self.wait("0" * 40), 8, "wait.py failed")

    def test_fails_when_origin_cant_be_read(self):
        head = self.change("feat", {"app.py": "x\n"})
        self.git("remote", "set-url", "origin", str(self.dir / "gone.git"))
        self.assertExit(self.wait(head), 8, "Can't read beta and main from origin")

    def test_fails_in_a_shallow_clone(self):
        head = self.change("feat", {"app.py": "x\n"})
        shallow = self.dir / "shallow"
        self.git("clone", "-q", "--depth", "1", "--no-single-branch", (self.dir / "o.git").as_uri(), str(shallow),
                 cwd=self.dir)
        self.cwd = shallow
        self.assertExit(self.wait(head), 8, "shallow")

    def test_goes_on_as_merged_when_it_merged_before_auto_merge_was_off(self):
        head = self.change("feat", {".github/workflows/ci.yml": "x\n"})
        # The PR merges between wait.py's look and its turning auto-merge off
        r = self.wait(head, then=[DONE])
        self.assertExit(r, 0, "is ready to try")
        self.assertIn("PR #1 merged before auto-merge was off, with risky changes no person approved:\n"
                      "  .github/workflows/ci.yml\n", r.out)

    def test_stops_before_queueing_it_in_the_merge_queue(self):
        head = self.change("feat", {".github/workflows/ci.yml": "x\n"})
        self.state(rules=["merge_queue"], pull=pr(head={"sha": head}, auto_merge=None), checks=["success"])
        self.assertExit(self.script("wait", "1", env={"WAIT_MIN": "0"}), 10)
        self.assertNotLogged("pr merge 1 --auto")


class GitLabGateTest(GateTest):
    def wait(self, head, **state):
        merge_request = mr(sha=head, merge_when_pipeline_succeeds=False, head_pipeline=pipeline("running", head))
        self.state(**{"mr": merge_request, "mrs": [], "tip": self.git("rev-parse", "beta"), **state})
        return self.script("wait", "1", env={**GITLAB, "WAIT_MIN": "0"})

    def test_stops_a_merge_request_that_changes_ci(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        r = self.wait(head)
        digest = self.digest(r)
        self.assertIn("  .gitlab-ci.yml\n", r.out)
        self.assertIn(f'glab mr note 1 -m "plyline-approved {digest}"', r.out)
        self.assertLogged("glab POST projects/:id/merge_requests/1/cancel_merge_when_pipeline_succeeds")
        self.assertLogged("glab mr update 1 --draft")
        self.assertNotLogged("merge_requests/1/merge")

    def approve(self, digest, level):
        note = {"system": False, "body": f"plyline-approved {digest}", "author": {"id": 7},
                "created_at": "2026-12-15T06:10:00.000Z"}
        return {"notes": {"1": [note]}, "members": {"7": level}}

    def test_a_developers_approval_lets_it_merge(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        digest = self.digest(self.wait(head))
        self.assertExit(self.wait(head, **self.approve(digest, 30)), 4, "PR #1: auto-merge on")

    def test_a_reporters_approval_doesnt_count(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        digest = self.digest(self.wait(head))
        self.assertExit(self.wait(head, **self.approve(digest, 20)), 10)

    def test_an_approval_from_outside_the_project_doesnt_count(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        digest = self.digest(self.wait(head))
        self.assertExit(self.wait(head, notes=self.approve(digest, 30)["notes"]), 10)

    def test_fetches_the_head_from_the_merge_request_ref(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        self.git("push", "-q", "origin", f"{head}:refs/merge-requests/1/head", ":feat")
        self.git("branch", "-D", "feat")
        self.git("reflog", "expire", "--expire=now", "--all")
        self.git("gc", "-q", "--prune=now")
        self.assertExit(self.wait(head), 10, ".gitlab-ci.yml")



class AutoMergeOffTest(GateTest):
    """Auto-merge stays on only while wait.py watches the PR: after it ends, a push could merge unchecked"""

    def setUp(self):
        super().setUp()
        self.head = self.change("feat", {"app.py": "x\n"})

    def wait(self, **state):
        self.state(**{"pull": pr(head={"sha": self.head}), "checks": [], **state})
        return self.script("wait", "1", env={"WAIT_MIN": "0"})

    def test_turns_auto_merge_off_whenever_it_ends_before_the_merge(self):
        for name, code, state in [("red", 2, {"checks": ["failure"], "runs": [GN]}),
                                  ("timed out", 4, {}),
                                  ("conflict", 5, {"behind": 2, "update_conflict": True}),
                                  ("red beta", 9, {"checks": ["failure"], "runs": [RO]})]:
            with self.subTest(name):
                self.assertExit(self.wait(**state), code)
                self.assertLogged("pr merge 1 --disable-auto")
                self.assertIsNone(self.saved_state()["pull"]["auto_merge"])

    def test_leaves_a_pr_without_auto_merge_alone(self):
        self.assertExit(self.wait(pull=pr(head={"sha": self.head}, state="closed", auto_merge=None)), 1)
        self.assertNotLogged("--disable-auto")

    def test_goes_on_as_merged_when_it_merged_meanwhile(self):
        r = self.wait(then=[DONE], runs=[GN])
        self.assertExit(r, 0, "is ready to try")
        self.assertIn("PR #1 merged meanwhile; going on as for a merged PR", r.out)

    def test_turns_auto_merge_off_on_gitlab(self):
        merge_request = mr(sha=self.head, head_pipeline=pipeline("running", self.head))
        self.state(mr=merge_request, mrs=[], tip=self.git("rev-parse", "beta"))
        self.assertExit(self.script("wait", "1", env={**GITLAB, "WAIT_MIN": "0"}), 4)
        self.assertLogged("glab POST projects/:id/merge_requests/1/cancel_merge_when_pipeline_succeeds")
        self.assertFalse(self.saved_state()["mr"]["merge_when_pipeline_succeeds"])

if __name__ == "__main__":
    unittest.main()
