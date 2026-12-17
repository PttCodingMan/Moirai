import unittest

from support import OPENED_WITH, ScriptTest


class PromoteTest(ScriptTest):
    def setUp(self):
        super().setUp()
        self.verified = self.make_repo()
        self.branch = f"promote/{self.verified[:7]}"

    def promote(self, answer="y", commit=None):
        return self.script("promote", commit or self.verified, stdin=f"{answer}\n")

    def test_does_nothing_without_confirmation(self):
        self.state()
        self.assertExit(self.promote("n"), 1, "Not promoted")
        self.assertEqual(self.git("ls-remote", "origin", f"refs/heads/{self.branch}"), "")

    def test_without_input_only_lists_the_changes(self):
        self.state()
        result = self.script("promote", self.verified)
        self.assertExit(result, 1, "Not promoted")
        self.assertIn(" A\n", result.out)
        self.assertEqual(self.git("ls-remote", "origin", f"refs/heads/{self.branch}"), "")

    def merge_into_main(self, branch):
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", f"Merge {branch}", branch)
        self.git("push", "-q", "origin", "main")

    def test_lists_commits_that_reached_main_around_beta(self):
        self.git("switch", "-q", "-c", "rogue", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "rogue change")
        self.merge_into_main("rogue")
        self.state()
        out = self.promote("n").out
        self.assertIn("Already in main but not in this version", out)
        self.assertIn(" rogue change\n", out)

    def test_an_earlier_promotion_is_not_listed_as_missing(self):
        self.git("branch", "promoted", "beta~1")
        self.merge_into_main("promoted")
        self.state()
        self.assertNotIn("Already in main", self.promote("n", "beta").out)

    def test_refuses_a_commit_not_on_beta(self):
        self.git("switch", "-q", "-c", "elsewhere", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "elsewhere")
        self.state()
        self.assertExit(self.promote(commit=self.git("rev-parse", "HEAD")), 1, "is not on beta")

    def test_promotes_an_older_version_with_only_that_commit(self):
        self.state()
        self.assertExit(self.promote(), 0, "Will merge into main")
        self.assertIn(self.verified, self.git("ls-remote", "origin", f"refs/heads/{self.branch}"))
        self.assertLogged(f"pr create --base main --head {self.branch}")
        self.assertLogged(f"--body Verified on beta at {self.verified}.\n\n" + OPENED_WITH + "a person tried this commit on beta, where CI passed, and is promoting it to main.")
        self.assertLogged(f"--auto --merge --match-head-commit {self.verified}")

    def test_running_again_reuses_the_open_pr(self):
        self.state(prs=[{"number": 5}])
        self.assertExit(self.promote(), 0, "Will merge into main")
        self.assertNotLogged("pr create")
        self.assertLogged(f"--auto --merge --match-head-commit {self.verified}")

    def test_merges_directly_when_the_pr_can_merge_at_once(self):
        self.state(merge_fails="auto")
        self.assertExit(self.promote(), 0, "Merged into main")
        self.assertLogged(f"pr merge {self.branch} --merge --match-head-commit {self.verified}")

    def test_fails_when_it_cant_merge(self):
        self.state(merge_fails="all")
        self.assertExit(self.promote(), 1, "clean status")

    def test_a_version_already_in_main(self):
        self.state()
        self.assertExit(self.script("promote", "origin/main"), 0, "already in main")


GITLAB = {"FORGE": "gitlab"}


class GitLabPromoteTest(ScriptTest):
    """On GitLab a merge needs main's tip in the merge request, as the merge method setup.py sets says"""

    def setUp(self):
        super().setUp()
        self.verified = self.make_repo()
        self.branch = f"promote/{self.verified[:7]}"

    def promote(self, answer="y", commit=None):
        return self.script("promote", commit or self.verified, env=GITLAB, stdin=f"{answer}\n")

    def pushed(self):
        return self.git("ls-remote", "origin", f"refs/heads/{self.branch}").split()[0]

    def promote_earlier(self):
        """main as promoting beta~1 leaves it, with a merge commit beta doesn't have; beta itself is to promote now"""
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "Merge branch 'promote/x' into 'main'", self.verified)
        self.git("push", "-q", "origin", "main")
        self.verified = self.git("rev-parse", "beta")
        self.branch = f"promote/{self.verified[:7]}"

    def test_promotes_the_commit_itself_when_main_is_part_of_it(self):
        self.state(mrs=[])
        self.assertExit(self.promote(), 0, "Will merge into main once CI passes")
        self.assertEqual(self.pushed(), self.verified)
        created = self.saved_state()["mrs"][0]
        self.assertEqual((created["source_branch"], created["target_branch"], created["draft"]), (self.branch, "main", False))
        self.assertEqual(created["title"], f"Promote beta {self.verified[:7]} to main")
        self.assertEqual(created["description"], f"Verified on beta at {self.verified}.\n\n" + OPENED_WITH + "a person tried this commit on beta, where CI passed, and is promoting it to main.")
        self.assertTrue(created["merge_when_pipeline_succeeds"])
        self.assertTrue(created["force_remove_source_branch"])

    def test_after_an_earlier_promotion_merges_main_into_the_commit_first(self):
        self.promote_earlier()
        self.state(mrs=[])
        self.assertExit(self.promote(), 0, "Will merge into main once CI passes")
        head = self.pushed()
        self.assertEqual(self.git("rev-parse", f"{head}^1", f"{head}^2").split(), [self.git("rev-parse", "main"), self.verified])
        self.assertEqual(self.git("rev-parse", f"{head}^{{tree}}"), self.git("rev-parse", f"{self.verified}^{{tree}}"))

    def test_running_again_reuses_the_merge_request_and_the_commit(self):
        self.promote_earlier()
        self.state(mrs=[])
        self.promote()
        first = self.pushed()
        self.assertExit(self.promote(), 0, "Will merge into main once CI passes")
        self.assertEqual(self.pushed(), first)
        self.assertEqual(len(self.saved_state()["mrs"]), 1)

    def test_merges_at_once_when_the_pipeline_already_passed(self):
        green = {"iid": 5, "title": "Promote", "state": "opened", "source_branch": self.branch, "target_branch": "main",
                 "sha": self.verified, "head_pipeline": {"status": "success"}, "merge_when_pipeline_succeeds": False,
                 "web_url": "http://gl/o/r/-/merge_requests/5"}
        self.state(mrs=[green])
        self.assertExit(self.promote(), 0, "Merged into main")
        self.assertNotLogged("POST projects/:id/merge_requests\n")

    def test_waits_while_gitlab_still_checks_the_new_merge_request(self):
        self.state(mrs=[], merge_refusals=["405 Method Not Allowed (HTTP 405)"] * 2)
        self.assertExit(self.promote(), 0, "Will merge into main once CI passes")

    def test_stops_when_gitlab_refuses_the_merge(self):
        self.state(mrs=[], merge_refusals=["422 Branch cannot be merged (HTTP 422)"])
        self.assertExit(self.promote(), 1, "422 Branch cannot be merged")

    def test_stops_when_the_commit_conflicts_with_main(self):
        for branch in ("main", "beta"):
            self.git("switch", "-q", branch)
            (self.cwd / "f").write_text(branch)
            self.git("add", "f")
            self.git("commit", "-q", "-m", f"f on {branch}")
            self.git("push", "-q", "origin", branch)
        self.state(mrs=[])
        self.assertExit(self.promote(commit="beta"), 1, "conflicts with main")
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/promote/*"), "")

    def test_lists_a_merged_merge_request_by_its_title(self):
        self.git("commit", "-q", "--allow-empty", "-m", "Merge branch 'feat-search' into 'beta'\n\nSearch\n\nSee merge request o/r!7")
        self.git("push", "-q", "origin", "beta")
        self.state(mrs=[{"iid": 7, "title": "Redo search"}])
        out = self.script("promote", "beta", env=GITLAB, stdin="n\n").out
        self.assertRegex(out, r"(?m)^  [0-9a-f]{7} #7 Redo search$")

    def test_shows_the_reason_on_record_under_a_risky_merge_request(self):
        (self.cwd / ".gitlab-ci.yml").write_text("x")
        self.git("add", ".gitlab-ci.yml")
        self.git("commit", "-q", "-m", "Merge branch 'feat-ci' into 'beta'\n\nSee merge request o/r!7")
        self.git("push", "-q", "origin", "beta")
        self.state(mrs=[{"iid": 7, "title": "Change CI", "description": "Scope: ci\nRisk: 1a2b3c4d the job needs a cache"}])
        lines = self.script("promote", "beta", env=GITLAB, stdin="n\n").out.splitlines()
        risky = next(i for i, line in enumerate(lines) if "#7 Change CI" in line)
        self.assertEqual(lines[risky + 1:risky + 3], ["      Risk: the job needs a cache", "      .gitlab-ci.yml"])

    def test_keeps_the_subject_when_the_merge_request_cant_be_read(self):
        self.git("commit", "-q", "--allow-empty", "-m", "Merge branch 'feat-search' into 'beta'\n\nSee merge request o/r!7")
        self.git("push", "-q", "origin", "beta")
        self.state(mrs=[])
        result = self.script("promote", "beta", env=GITLAB, stdin="n\n")
        self.assertExit(result, 1, "Not promoted")
        self.assertRegex(result.out, r"(?m)^  [0-9a-f]{7} Merge branch 'feat-search' into 'beta'$")


class RiskPathsTest(ScriptTest):
    def setUp(self):
        super().setUp()
        self.make_repo()
        for path, message in (("bin/s", "change a script"), ("docs/d", "change the docs"), ("bin/my file", "add a script")):
            (self.cwd / path).parent.mkdir(exist_ok=True)
            (self.cwd / path).write_text("x")
            self.git("add", path)
            self.git("commit", "-q", "-m", message)
        self.git("push", "-q", "origin", "beta")
        self.state()

    def listed(self, risk_paths=None):
        env = {} if risk_paths is None else {"RISK_PATHS": risk_paths}
        return self.script("promote", self.git("rev-parse", "HEAD"), env=env, stdin="n\n").out.splitlines()

    def test_marks_changes_that_touch_risky_paths_and_lists_their_files(self):
        lines = self.listed("bin/ *.sql")
        script = next(i for i, line in enumerate(lines) if "change a script" in line)
        self.assertTrue(lines[script].endswith("change a script  [risk]"))
        self.assertEqual(lines[script + 1], "      bin/s")

    def test_leaves_other_changes_unmarked(self):
        docs = next(line for line in self.listed("bin/ *.sql") if "change the docs" in line)
        self.assertNotIn("[risk]", docs)

    def commit(self, path, text):
        (self.cwd / path).parent.mkdir(parents=True, exist_ok=True)
        (self.cwd / path).write_text(text)
        self.git("add", path)
        self.git("commit", "-q", "-m", f"touch {path}")
        self.git("push", "-q", "origin", "beta")

    def test_marks_ci_and_script_changes_by_default(self):
        for path in (".github/workflows/ci.yml", "plyline/wait.py"):
            with self.subTest(path):
                self.commit(path, "x")
                self.assertIn(f"      {path}", self.listed())

    def test_marks_gitlab_ci_changes_by_default(self):
        self.commit(".gitlab-ci.yml", "x")
        self.assertIn("      .gitlab-ci.yml", self.listed())

    def test_marks_test_runner_config_changes_by_default(self):
        for path in ("conftest.py", "src/app/conftest.py", "pytest.ini", "jest.config.js", "web/vitest.config.ts"):
            with self.subTest(path):
                self.commit(path, "x")
                self.assertIn(f"      {path}", self.listed())

    def test_leaves_files_named_like_test_runner_config_unmarked(self):
        for path in ("src/myconftest.py", "conftest.py.orig", "docs/jest.config"):
            with self.subTest(path):
                self.commit(path, "x")
                self.assertFalse(any(path in line for line in self.listed() if line.startswith("      ")))

    def test_marks_tests_that_lost_lines_but_not_new_ones(self):
        for path in ("test/a.py", "pkg/tests/b.py", "test_c.py", "src/d.test.ts", "src/e_test.go"):
            with self.subTest(path):
                self.commit(path, "1\n2\n3\n")
                self.assertFalse(any(path in line for line in self.listed() if line.startswith("      ")))
                self.commit(path, "1\n")
                self.assertIn(f"      {path} (test lines removed: 2)", self.listed())

    def test_leaves_a_test_with_changed_lines_unmarked(self):
        self.commit("test/a.py", "from m import a, b\n\nassertEqual(a(1, 2), 3)\n")
        self.commit("test/a.py", "from m import a, b, c\n\nassertEqual(a(1, 2), 4)\n")
        self.assertFalse(any("test/a.py" in line for line in self.listed() if line.startswith("      ")))

    def test_counts_only_removed_lines_that_no_added_line_resembles(self):
        self.commit("test/a.py", "".join(f"assertEqual(f({n}), {n})\n" for n in range(1, 6)))
        self.commit("test/a.py", "assertEqual(f(1), 0)\n")
        self.assertIn("      test/a.py (test lines removed: 4)", self.listed())

    def test_marks_tests_with_non_ascii_names(self):
        self.commit("test/測試.py", "1\n2\n")
        self.commit("test/測試.py", "1\n")
        self.assertIn("      test/測試.py (test lines removed: 1)", self.listed())

    def test_marks_a_test_moved_to_another_file(self):
        self.commit("test/a.py", "assertEqual(f(1), 1)\nassertEqual(f(2), 2)\n")
        self.git("mv", "test/a.py", "test/b.py")
        self.git("commit", "-q", "-m", "move a test")
        self.git("push", "-q", "origin", "beta")
        self.assertIn("      test/a.py (test lines removed: 2)", self.listed())

    def test_marks_removed_tests_whatever_the_risky_paths(self):
        self.commit("test/a.py", "1\n2\n")
        self.git("rm", "-q", "test/a.py")
        self.git("commit", "-q", "-m", "drop a test")
        self.git("push", "-q", "origin", "beta")
        self.assertIn("      test/a.py (test lines removed: 2)", self.listed("*.sql"))

    def test_marks_nothing_without_risky_paths(self):
        out = "\n".join(self.listed())
        self.assertNotIn("[risk]", out)
        self.assertNotIn("bin/s", out)

    def test_lists_file_names_with_spaces_whole(self):
        self.assertIn("      bin/my file", self.listed("bin/"))


class PrTitlesTest(ScriptTest):
    def setUp(self):
        super().setUp()
        self.make_repo()

    def commit(self, message, path=None):
        if path:
            (self.cwd / path).parent.mkdir(parents=True, exist_ok=True)
            (self.cwd / path).write_text("x")
            self.git("add", path)
        self.git("commit", "-q", "--allow-empty", "-m", message)
        self.git("push", "-q", "origin", "beta")

    def listed(self):
        return self.script("promote", self.git("rev-parse", "HEAD"), stdin="n\n").out.splitlines()

    def test_lists_a_merged_pr_by_its_title(self):
        self.commit("Merge pull request #7 from o/feat-search", "plyline/s")
        self.state(titles={"7": "Redo search"})
        line = next(line for line in self.listed() if "#7" in line)
        self.assertRegex(line, r"^  [0-9a-f]{7} #7 Redo search  \[risk\]$")

    def test_keeps_other_subjects_as_they_are(self):
        self.commit("Redo search (#8)")
        self.state(titles={"8": "Redo search"})
        self.assertRegex("\n".join(self.listed()), r"(?m)^  [0-9a-f]{7} Redo search \(#8\)$")
        self.assertNotLogged("/pulls/8")

    def test_shows_the_reason_on_record_under_a_risky_pr(self):
        self.commit("Merge pull request #7 from o/feat-search", "plyline/s")
        self.state(titles={"7": "Redo search"}, bodies={"7": "Scope: search\nRisk: 1a2b3c4d the script reads the index"})
        lines = self.listed()
        risky = next(i for i, line in enumerate(lines) if "#7" in line)
        self.assertEqual(lines[risky + 1:risky + 3], ["      Risk: the script reads the index", "      plyline/s"])

    def test_shows_no_reason_for_a_pr_without_a_risk_line(self):
        self.commit("Merge pull request #7 from o/feat-search", "plyline/s")
        self.state(titles={"7": "Redo search"})
        lines = self.listed()
        risky = next(i for i, line in enumerate(lines) if "#7" in line)
        self.assertEqual(lines[risky + 1], "      plyline/s")

    def test_names_the_tests_a_change_removed(self):
        (self.cwd / "test").mkdir()
        for text in ("def test_one():\n    assert f(1)\n\n\ndef test_two():\n    assert f(2)\n",
                     "def test_one():\n    assert f(1)\n"):
            (self.cwd / "test/test_a.py").write_text(text)
            self.git("add", "test/test_a.py")
            self.commit("change the tests")
        self.state()
        self.assertIn("      test/test_a.py (test lines removed: 4; tests removed: test_two)", self.listed())

    def test_keeps_the_subject_when_the_title_cant_be_read(self):
        self.commit("Merge pull request #7 from o/feat-search")
        self.state()
        result = self.script("promote", self.git("rev-parse", "HEAD"), stdin="n\n")
        self.assertExit(result, 1, "Not promoted")
        self.assertRegex(result.out, r"(?m)^  [0-9a-f]{7} Merge pull request #7 from o/feat-search$")


if __name__ == "__main__":
    unittest.main()
