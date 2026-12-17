"""wait.py's gate. A PR that changes CI files or scripts, or makes test files lose lines, waits for a Risk line
that says why. A PR that removes more tests than it adds, or adds a skip or only marker, waits for a person."""
import re
import unittest

from support import ScriptTest
from test_wait import DONE, GN, RO, pr
from test_wait_gitlab import GITLAB, mr, pipeline

DIGEST = re.compile(r"plyline-approved ([0-9a-f]{8})")
RISK = re.compile(r'pr-line\.py 1 Risk "([0-9a-f]{8}) <reason>"')
TESTS = "def test_one():\n    assert f(1)\n\n\ndef test_two():\n    assert f(2)\n"
ONE_TEST = "def test_one():\n    assert f(1)\n"
REAL = "it('real', () => { expect(f()).toBe(1) })\n"
# The test skipped by a condition, and a trivial one added so that the tests declared net out
SKIPPED_IF = "it.skipIf(true)('real', () => { expect(f()).toBe(1) })\nit('new', () => {})\n"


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

    def revert(self, merge):
        self.git("switch", "-q", "-c", "revert", "beta")
        self.git("revert", "--no-edit", "-m", "1", merge)
        self.git("push", "-q", "origin", "revert")
        sha = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "beta")
        return sha

    def branch_of(self, head):
        """The branch on origin whose tip is this commit, as the forge names the PR's branch"""
        for line in self.git("ls-remote", "origin", "refs/heads/*").splitlines():
            sha, ref = line.split("\t")
            if sha == head:
                return ref.removeprefix("refs/heads/")
        return "gone"

    def recorded(self, result):
        """The hash a Risk line has to start with, from wait.py's exit 11"""
        self.assertExit(result, 11)
        return RISK.search(result.out)[1]

    def digest(self, result):
        """The hash a person's approval names, from wait.py's exit 10"""
        self.assertExit(result, 10)
        return DIGEST.search(result.out)[1]


class GitHubGateTest(GateTest):
    def pull(self, head, **changes):
        branch = self.branch_of(head)
        return pr(head={"sha": head, "ref": branch, "label": f"o:{branch}"}, **changes)

    def wait(self, head, env=None, body="", **state):
        """wait.py for a PR with this head; unless a later read (then) merges it, it would wait forever, so it doesn't"""
        self.state(**{"pull": self.pull(head, body=body), "checks": [], "runs": [GN], **state})
        return self.script("wait", "1", env={**({} if "then" in state else {"WAIT_MIN": "0"}), **(env or {})})

    def with_risk_line(self, head, **state):
        """The body of the PR with this head once its Risk line names the current hash"""
        return f"Scope: x\nStatus: y\nRisk: {self.recorded(self.wait(head, **state))} it has to change"

    # Recorded: a reason on the PR, no person needed

    def test_asks_for_the_reason_of_a_change_to_ci(self):
        head = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        r = self.wait(head)
        self.recorded(r)
        self.assertIn("  .github/workflows/ci.yml\n", r.out)
        self.assertLogged("pr merge 1 --disable-auto")
        self.assertLogged("pr ready 1 --undo")
        self.assertIsNone(self.saved_state()["pull"]["auto_merge"])
        self.assertTrue(self.saved_state()["pull"]["draft"])

    def test_a_risk_line_with_the_hash_and_a_reason_lets_it_merge(self):
        head = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        self.assertExit(self.wait(head, then=[DONE], body=self.with_risk_line(head)), 0, "is ready to try")

    def test_a_risk_line_without_a_reason_doesnt_count(self):
        head = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        digest = self.recorded(self.wait(head))
        self.assertExit(self.wait(head, body=f"Risk: {digest}"), 11)

    def test_a_risk_line_still_counts_after_an_update_from_beta(self):
        before = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        body = self.with_risk_line(before)
        self.change("beta", {"other.py": "x\n"})
        self.assertExit(self.wait(self.merge_beta("feat"), then=[DONE], body=body), 0, "is ready to try")

    def test_another_change_to_a_recorded_file_needs_a_new_risk_line(self):
        before = self.change("feat", {".github/workflows/ci.yml": "on: push\n"})
        body = self.with_risk_line(before)
        after = self.change("feat", {".github/workflows/ci.yml": "on: pull_request\n"})
        self.assertExit(self.wait(after, body=body), 11)

    def test_records_tests_that_lost_lines_with_the_names_of_the_tests_they_lost(self):
        self.change("beta", {"test/test_a.py": TESTS})
        head = self.change("feat", {"test/test_a.py": ONE_TEST, "test/test_b.py": "def test_three():\n    pass\n"})
        self.assertExit(self.wait(head), 11, "  test/test_a.py (test lines removed: 4; tests removed: test_two)\n")

    def test_asks_for_the_reason_of_a_change_to_test_runner_config(self):
        for branch, path in (("root", "conftest.py"), ("nested", "src/app/conftest.py"), ("vitest", "web/vitest.config.ts")):
            with self.subTest(path):
                self.assertExit(self.wait(self.change(branch, {path: "x\n"})), 11, f"  {path}\n")

    def test_reads_the_risky_paths_from_risk_paths(self):
        head = self.change("feat", {"bin/wait.py": "x\n"})
        self.assertExit(self.wait(head, env={"RISK_PATHS": "bin/"}), 11, "  bin/wait.py\n")

    def test_lets_a_pr_with_new_code_and_tests_merge(self):
        head = self.change("feat", {"app.py": "x\n", "test/test_app.py": ONE_TEST})
        self.assertExit(self.wait(head, then=[DONE]), 0, "is ready to try")

    def test_leaves_a_draft_a_draft(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        self.state(pull=self.pull(head, draft=True), checks=[])
        self.assertExit(self.script("wait", "1", env={"WAIT_MIN": "0"}), 11, "It is a draft and auto-merge is off")
        self.assertNotLogged("pr ready 1")

    def test_stops_before_marking_the_pr_ready_or_turning_auto_merge_on(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        self.state(pull=self.pull(head, draft=True, auto_merge=None), checks=[])
        self.assertExit(self.script("wait", "1", env={"WAIT_MIN": "0"}), 11)
        self.assertNotLogged("pr ready 1\n")
        self.assertNotLogged("pr merge 1 --auto")

    def test_stops_before_queueing_it_in_the_merge_queue(self):
        head = self.change("feat", {".github/workflows/ci.yml": "x\n"})
        self.state(rules=["merge_queue"], pull=self.pull(head, auto_merge=None), checks=["success"])
        self.assertExit(self.script("wait", "1", env={"WAIT_MIN": "0"}), 11)
        self.assertNotLogged("pr merge 1 --auto")

    def test_checks_a_push_made_while_it_waits(self):
        safe = self.change("feat", {"app.py": "x\n"})
        risky = self.change("risky", {".github/workflows/ci.yml": "x\n"})
        self.state(pull=self.pull(safe), checks=[], then=[{"head": self.pull(risky)["head"]}])
        self.assertExit(self.script("wait", "1", env={"WAIT_MIN": "1"}), 11, ".github/workflows/ci.yml")

    def test_waits_until_github_shows_the_latest_push(self):
        shown = self.change("feat", {"app.py": "x\n"})
        self.change("feat", {"app.py": "y\n"})
        self.state(pull=pr(head={"sha": shown, "ref": "feat", "label": "o:feat"}, draft=True), checks=[])
        self.assertExit(self.script("wait", "1", env={"WAIT_MIN": "0"}), 4, "waiting for GitHub to show the latest push")
        self.assertNotLogged("pr ready 1")

    def test_goes_on_as_merged_when_it_merged_before_auto_merge_was_off(self):
        head = self.change("feat", {".github/workflows/ci.yml": "x\n"})
        # The PR merges between wait.py's look and its turning auto-merge off
        r = self.wait(head, then=[DONE])
        self.assertExit(r, 0, "is ready to try")
        self.assertIn("PR #1 merged before auto-merge was off, with changes whose reason isn't on record:\n"
                      "  .github/workflows/ci.yml\n", r.out)

    def test_a_contributor_who_cant_write_to_the_repo_gets_6_first(self):
        head = self.change("feat", {".github/workflows/ci.yml": "x\n"})
        self.assertExit(self.wait(head, can_push=False), 6, "a maintainer merges it")
        self.assertNotLogged("--undo")

    def test_reads_the_head_of_a_pr_from_a_fork(self):
        fork = self.dir / "fork"
        self.git("clone", "-q", str(self.dir / "o.git"), str(fork), cwd=self.dir)
        self.git("switch", "-q", "-c", "feat", "origin/beta", cwd=fork)
        (fork / ".gitlab-ci.yml").write_text("x\n")
        self.git("add", ".gitlab-ci.yml", cwd=fork)
        self.git("commit", "-q", "-m", "change", cwd=fork)
        head = self.git("rev-parse", "HEAD", cwd=fork)
        self.git("push", "-q", "origin", "HEAD:refs/pull/1/head", cwd=fork)
        pull = pr(head={"sha": head, "ref": "feat", "label": "f:feat",
                        "repo": {"full_name": "f/r", "clone_url": str(fork)}},
                  base={"repo": {"full_name": "o/r"}})
        self.state(pull=pull, checks=[])
        self.assertExit(self.script("wait", "1", env={"WAIT_MIN": "0"}), 11, ".gitlab-ci.yml")

    def test_fails_when_the_head_cant_be_fetched(self):
        self.assertExit(self.wait("0" * 40), 8, "wait.py failed")

    def test_fails_when_origin_cant_be_read(self):
        head = self.change("feat", {"app.py": "x\n"})
        self.state(pull=self.pull(head), checks=[])
        self.git("remote", "set-url", "origin", str(self.dir / "gone.git"))
        self.assertExit(self.script("wait", "1"), 8, "Can't read beta, main and feat from origin")

    def test_fails_in_a_shallow_clone(self):
        head = self.change("feat", {"app.py": "x\n"})
        self.state(pull=self.pull(head), checks=[])
        shallow = self.dir / "shallow"
        self.git("clone", "-q", "--depth", "1", "--no-single-branch", (self.dir / "o.git").as_uri(), str(shallow),
                 cwd=self.dir)
        self.cwd = shallow
        self.assertExit(self.script("wait", "1"), 8, "shallow")

    def test_records_any_test_file_of_a_language_it_doesnt_read(self):
        self.change("beta", {"Login.cs": "x\n", "test/LoginTests.cs": "[Fact]\npublic void Rejects() {}\n"})
        head = self.change("feat", {"test/LoginTests.cs": None})
        self.assertExit(self.wait(head, then=[DONE], body=self.with_risk_line(head)), 0, "is ready to try")

    # Approved: a person reads it first

    def blocked(self, files, start=None):
        """A PR with these changes, its Risk line written; returns its head and wait.py's result. The tests it starts
        from came with code, so taking them out isn't a whole revert."""
        if start:
            self.change("beta", {"app.py": "x\n", **start})
        head = self.change("feat", files)
        return head, self.wait(head, body=self.with_risk_line(head))

    def test_stops_a_pr_that_removes_more_tests_than_it_adds(self):
        head, r = self.blocked({"test/test_a.py": ONE_TEST}, start={"test/test_a.py": TESTS})
        digest = self.digest(r)
        self.assertIn("removes more tests than it adds (removed 1, added 0)", r.out)
        self.assertIn("  test/test_a.py: test_two\n", r.out)
        self.assertIn(f'gh pr comment 1 --body "plyline-approved {digest}"', r.out)
        self.assertLogged("pr ready 1 --undo")

    def test_stops_a_pr_that_adds_a_skip_marker(self):
        head, r = self.blocked({"test/test_a.py": "import pytest\n\n\n@pytest.mark.skip\n" + ONE_TEST},
                               start={"test/test_a.py": ONE_TEST})
        self.assertExit(r, 10, "  test/test_a.py: @pytest.mark.skip\n")

    def test_a_skip_marker_goes_on_record_too(self):
        self.change("beta", {"test/test_a.py": ONE_TEST})
        head = self.change("feat", {"test/test_a.py": "@unittest.skip('later')\n" + ONE_TEST})
        self.assertExit(self.wait(head), 11, "  test/test_a.py (marker added: @unittest.skip('later'))\n")

    def test_stops_a_pr_that_skips_a_test_by_a_condition_and_adds_another(self):
        head, r = self.blocked({"src/a.test.ts": SKIPPED_IF}, start={"src/a.test.ts": REAL})
        self.assertExit(r, 10, "  src/a.test.ts: it.skipIf(true)('real'")

    def test_a_deleted_concurrent_test_counts_as_removed(self):
        head, r = self.blocked({"src/a.test.ts": "test.concurrent('one', async () => {})\n"},
                               start={"src/a.test.ts": "test.concurrent('one', async () => {})\n"
                                                       "test.concurrent('two', async () => {})\n"})
        self.assertExit(r, 10, "  src/a.test.ts: two\n")

    def test_a_commented_out_test_counts_as_removed(self):
        head, r = self.blocked({"test/test_a.py": ONE_TEST + "\n\n# def test_two():\n#     assert f(2)\n"},
                               start={"test/test_a.py": TESTS})
        self.assertExit(r, 10, "test_two")

    def test_a_deleted_test_file_loses_all_its_tests(self):
        head, r = self.blocked({"test/test_a.py": None}, start={"test/test_a.py": TESTS})
        self.assertExit(r, 10, "(removed 2, added 0)")

    def test_a_deleted_test_file_whose_name_git_quotes_loses_its_tests(self):
        # Windows file names can't hold the " that makes git quote a name, but its commits can: git's plumbing builds
        # them without writing the file, so this runs there too
        app = self.git("hash-object", "-w", "--stdin", stdin="x\n")
        test = self.git("hash-object", "-w", "--stdin", stdin=ONE_TEST)
        tests = self.git("mktree", stdin=f'100644 blob {test}\ttest_"x".py\n')
        without = self.git("mktree", stdin=f"100644 blob {app}\tapp.py\n")
        with_test = self.git("mktree", stdin=f"100644 blob {app}\tapp.py\n040000 tree {tests}\ttests\n")
        start = self.git("commit-tree", with_test, "-p", "beta", "-m", "start")
        head = self.git("commit-tree", without, "-p", start, "-m", "change")
        self.git("push", "-q", "origin", f"{start}:refs/heads/beta", f"{head}:refs/heads/feat")
        r = self.wait(head, body=self.with_risk_line(head))
        self.assertExit(r, 10, '  tests/test_"x".py: test_one\n')

    def test_a_test_moved_to_another_file_isnt_stopped(self):
        self.change("beta", {"test/test_a.py": TESTS})
        head = self.change("feat", {"test/test_a.py": ONE_TEST, "test/test_b.py": "def test_two():\n    assert f(2)\n"})
        self.assertExit(self.wait(head, then=[DONE], body=self.with_risk_line(head)), 0, "is ready to try")

    def approve(self, digest, login="boss", permission="write"):
        return {"comments": [{"body": "Looks fine", "user": {"login": "agent"}},
                             {"body": f"plyline-approved {digest}\n", "user": {"login": login}}],
                "permissions": {login: permission}}

    def test_a_persons_approval_lets_it_merge(self):
        head, r = self.blocked({"test/test_a.py": ONE_TEST}, start={"test/test_a.py": TESTS})
        digest = self.digest(r)
        body = self.saved_state()["pull"]["body"]
        r = self.wait(head, then=[DONE], body=body, **self.approve(digest))
        self.assertExit(r, 0, "is ready to try")
        self.assertIn(f"PR #1: a person approved its changes to tests ({digest})", r.out)

    def test_an_approval_from_someone_who_cant_write_to_the_repo_doesnt_count(self):
        head, r = self.blocked({"test/test_a.py": ONE_TEST}, start={"test/test_a.py": TESTS})
        body = self.saved_state()["pull"]["body"]
        self.assertExit(self.wait(head, body=body, **self.approve(self.digest(r), "stranger", "read")), 10)

    def test_an_approval_names_the_whole_comment(self):
        head, r = self.blocked({"test/test_a.py": ONE_TEST}, start={"test/test_a.py": TESTS})
        state = self.approve(self.digest(r))
        state["comments"][1]["body"] = f"Don't post {state['comments'][1]['body']} yet"
        self.assertExit(self.wait(head, body=self.saved_state()["pull"]["body"], **state), 10)

    def test_an_approval_still_counts_after_tests_are_added_elsewhere(self):
        head, r = self.blocked({"test/test_a.py": None}, start={"test/test_a.py": TESTS})
        digest = self.digest(r)
        after = self.change("feat", {"test/test_c.py": "def test_three():\n    pass\n"})
        self.assertEqual(self.digest(self.wait(after, body=self.with_risk_line(after))), digest)

    def test_an_approval_still_counts_after_beta_changes_another_part_of_the_file(self):
        head, r = self.blocked({"test/test_a.py": ONE_TEST + "\n\n\n\n# end\n"},
                               start={"test/test_a.py": TESTS + "\n\n\n\n# end\n"})
        digest = self.digest(r)
        self.change("beta", {"test/test_a.py": TESTS + "\n\n\n\n# the end\n"})
        after = self.merge_beta("feat")
        self.assertEqual(self.digest(self.wait(after, body=self.with_risk_line(after))), digest)

    def test_another_change_to_those_files_needs_a_new_approval(self):
        head, r = self.blocked({"test/test_a.py": ONE_TEST}, start={"test/test_a.py": TESTS})
        digest = self.digest(r)
        after = self.change("feat", {"test/test_a.py": "def test_one():\n    assert f(1) == 1\n"})
        self.assertNotEqual(self.digest(self.wait(after, body=self.with_risk_line(after))), digest)

    # Let through without a reason or a person: main's own changes, and whole reverts

    def test_lets_in_a_sync_pr_whose_hotfix_edits_one_test_and_deletes_another(self):
        self.promote({"test/test_a.py": TESTS, "test/test_b.py": "def test_b():\n    assert g(1)\n"})
        self.change("main", {"test/test_a.py": ONE_TEST, "test/test_b.py": None, ".github/ci.yml": "x\n"})
        self.git("push", "-q", "origin", "main:sync")
        self.assertExit(self.wait(self.git("rev-parse", "main"), then=[DONE]), 0, "is ready to try")
        self.change("beta", {"other.py": "x\n"})
        self.assertExit(self.wait(self.merge_beta("sync"), then=[DONE]), 0, "is ready to try")

    def test_lets_in_a_full_revert_of_a_merge_that_never_reached_main(self):
        self.promote({"app.py": "1\n", "test/test_app.py": ONE_TEST})
        merge = self.merge_pr("feat", {"app.py": "2\n", "test/test_app.py": TESTS, ".github/workflows/ci.yml": "x\n"})
        self.assertExit(self.wait(self.revert(merge), then=[DONE]), 0, "is ready to try")

    def test_stops_deleting_the_test_file_of_a_pr_whose_code_stays(self):
        self.merge_pr("feat", {"app.py": "x\n", "test/test_app.py": TESTS})
        head = self.change("drop", {"test/test_app.py": None})
        self.assertExit(self.wait(head, body=self.with_risk_line(head)), 10, "(removed 2, added 0)")

    def test_stops_restoring_a_test_file_to_mains_version_while_beta_has_newer_tests(self):
        self.promote({"app.py": "1\n", "test/test_app.py": ONE_TEST})
        self.merge_pr("feat", {"app.py": "2\n", "test/test_app.py": TESTS})
        head = self.change("restore", {"test/test_app.py": ONE_TEST})
        self.assertExit(self.wait(head, body=self.with_risk_line(head)), 10, "test_two")

    def test_stops_a_revert_when_a_later_pr_changed_one_of_its_files(self):
        self.promote({"app.py": "1\n2\n3\n4\n5\n6\n", "test/test_app.py": ONE_TEST})
        merge = self.merge_pr("feat", {"app.py": "one\n2\n3\n4\n5\n6\n", "test/test_app.py": TESTS})
        self.merge_pr("later", {"app.py": "one\n2\n3\n4\n5\nsix\n"})
        head = self.revert(merge)
        self.assertExit(self.wait(head, body=self.with_risk_line(head)), 10, "test_two")


class GitLabGateTest(GateTest):
    def wait(self, head, body="", **state):
        merge_request = mr(sha=head, source_branch=self.branch_of(head), description=body,
                           merge_when_pipeline_succeeds=False, head_pipeline=pipeline("running", head))
        self.state(**{"mr": merge_request, "mrs": [], "tip": self.git("rev-parse", "beta"), **state})
        return self.script("wait", "1", env={**GITLAB, "WAIT_MIN": "0"})

    def test_asks_for_the_reason_of_a_change_to_ci(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        r = self.wait(head)
        self.recorded(r)
        self.assertIn("  .gitlab-ci.yml\n", r.out)
        self.assertLogged("glab POST projects/:id/merge_requests/1/cancel_merge_when_pipeline_succeeds")
        self.assertLogged("glab mr update 1 --draft")
        self.assertNotLogged("merge_requests/1/merge")

    def test_asks_for_the_reason_of_a_change_to_test_runner_config(self):
        self.assertExit(self.wait(self.change("feat", {"conftest.py": "x\n"})), 11, "  conftest.py\n")

    def test_a_risk_line_in_the_description_lets_it_merge(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        body = f"Risk: {self.recorded(self.wait(head))} the pipeline needs it"
        self.assertExit(self.wait(head, body=body), 4, "PR #1: auto-merge on")

    def blocked(self):
        self.change("beta", {"test/test_a.py": TESTS})
        head = self.change("feat", {"test/test_a.py": ONE_TEST})
        body = f"Risk: {self.recorded(self.wait(head))} test_two tested nothing"
        return head, body, self.wait(head, body=body)

    def test_stops_a_merge_request_that_removes_tests(self):
        head, body, r = self.blocked()
        digest = self.digest(r)
        self.assertIn(f'glab mr note 1 -m "plyline-approved {digest}"', r.out)

    def test_stops_a_merge_request_that_skips_a_test_by_a_condition_and_adds_another(self):
        self.change("beta", {"app.py": "x\n", "src/a.test.ts": REAL})
        head = self.change("feat", {"src/a.test.ts": SKIPPED_IF})
        body = f"Risk: {self.recorded(self.wait(head))} the test can't run here"
        self.assertExit(self.wait(head, body=body), 10, "  src/a.test.ts: it.skipIf(true)('real'")

    def approve(self, digest, level):
        note = {"system": False, "body": f"plyline-approved {digest}", "author": {"id": 7},
                "created_at": "2026-12-15T06:10:00.000Z"}
        return {"notes": {"1": [note]}, "members": {"7": level}}

    def test_a_developers_approval_lets_it_merge(self):
        head, body, r = self.blocked()
        self.assertExit(self.wait(head, body=body, **self.approve(self.digest(r), 30)), 4, "PR #1: auto-merge on")

    def test_a_reporters_approval_doesnt_count(self):
        head, body, r = self.blocked()
        self.assertExit(self.wait(head, body=body, **self.approve(self.digest(r), 20)), 10)

    def test_an_approval_from_outside_the_project_doesnt_count(self):
        head, body, r = self.blocked()
        self.assertExit(self.wait(head, body=body, notes=self.approve(self.digest(r), 30)["notes"]), 10)

    def test_fetches_the_head_from_the_merge_request_ref(self):
        head = self.change("feat", {".gitlab-ci.yml": "x\n"})
        self.git("push", "-q", "origin", f"{head}:refs/merge-requests/1/head")
        self.git("branch", "-D", "feat")
        self.git("update-ref", "-d", "refs/remotes/origin/feat")
        self.git("reflog", "expire", "--expire=now", "--all")
        self.git("gc", "-q", "--prune=now")
        merge_request = mr(sha=head, source_branch="feat", merge_when_pipeline_succeeds=False)
        self.state(mr=merge_request, mrs=[], tip=self.git("rev-parse", "beta"))
        self.assertExit(self.script("wait", "1", env={**GITLAB, "WAIT_MIN": "0"}), 11, ".gitlab-ci.yml")


class AutoMergeOffTest(GateTest):
    """Auto-merge stays on only while wait.py watches the PR: after it ends, a push could merge unchecked"""

    def setUp(self):
        super().setUp()
        self.head = self.change("feat", {"app.py": "x\n"})

    def wait(self, **state):
        self.state(**{"pull": pr(head={"sha": self.head, "ref": "feat", "label": "o:feat"}), "checks": [], **state})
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
        merge_request = mr(sha=self.head, source_branch="feat", head_pipeline=pipeline("running", self.head))
        self.state(mr=merge_request, mrs=[], tip=self.git("rev-parse", "beta"))
        self.assertExit(self.script("wait", "1", env={**GITLAB, "WAIT_MIN": "0"}), 4)
        self.assertLogged("glab POST projects/:id/merge_requests/1/cancel_merge_when_pipeline_succeeds")
        self.assertFalse(self.saved_state()["mr"]["merge_when_pipeline_succeeds"])


if __name__ == "__main__":
    unittest.main()
