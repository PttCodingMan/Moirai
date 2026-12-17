import unittest

from support import MERGES_INTO_BETA, ScriptTest, ago, load

plyline = load("plyline")

GITLAB = {"FORGE": "gitlab"}


def pipeline(status, sha, pipeline_id=1, hours=0):
    """A pipeline as GitLab lists it, with its timestamp in GitLab's format"""
    return {"id": pipeline_id, "sha": sha, "status": status, "source": "push",
            "created_at": ago(hours).replace("Z", ".123Z"), "web_url": f"http://gl/p/{pipeline_id}"}


def mr(iid, title, *, draft=True, description="", hours=0.0, fork=False):
    """An open merge request as GitLab lists it"""
    return {"iid": iid, "title": f"Draft: {title}" if draft else title, "draft": draft, "description": description,
            "updated_at": ago(hours).replace("Z", ".456Z"), "source_project_id": 9 if fork else 1,
            "target_project_id": 1}


class ForgeTest(unittest.TestCase):
    def test_a_host_named_gitlab_is_gitlab(self):
        for url in ("git@gitlab.com:o/r.git", "https://gitlab.example.com/o/r.git",
                    "ssh://git@gitlab.corp:2222/o/r.git", "https://oauth2:t@gitlab.corp/o/r"):
            self.assertEqual(plyline.forge_of(url), "gitlab", url)

    def test_any_other_host_is_github(self):
        for url in ("git@github.com:o/r.git", "https://github.com/o/r.git", "https://ghe.corp/o/r.git"):
            self.assertEqual(plyline.forge_of(url), "github", url)

    def test_only_the_host_counts(self):
        self.assertEqual(plyline.forge_of("https://github.com/gitlab/gitlab.git"), "github")


class GitLabTimeAndRunTest(unittest.TestCase):
    def test_gitlab_timestamps_parse_like_githubs(self):
        github = plyline.parse_time("2026-12-15T06:00:00Z")
        self.assertEqual(plyline.parse_time("2026-12-15T06:00:00.000Z"), github)
        self.assertEqual(plyline.parse_time("2026-12-15T06:00:00.000+00:00"), github)
        self.assertEqual(plyline.parse_time("2026-12-15T14:00:00.000+08:00"), github)

    def test_a_fraction_of_any_length_parses_to_its_value(self):
        # Python before 3.11 reads only 3 or 6 digits, and a GitLab instance or a proxy may trim trailing zeros
        for fraction in ("", ".5", ".125", ".123456", ".123456789"):
            with self.subTest(fraction):
                # A datetime holds microseconds, so the ninth digit is as close as it gets
                self.assertAlmostEqual(plyline.parse_time(f"2026-12-15T06:00:00{fraction}Z"),
                                       1797314400 + float(fraction or 0), delta=1e-6)

    def test_pipeline_statuses_judge_like_workflow_runs(self):
        for status, kind in (("success", "green"), ("failed", "red"), ("running", "running"), ("pending", "running"),
                             ("created", "running"), ("preparing", "running"), ("waiting_for_resource", "running"),
                             ("scheduled", "running"), ("canceled", None), ("skipped", None), ("manual", None)):
            self.assertEqual(plyline.run_kind({"status": status}), kind, status)


class GitLabTest(ScriptTest):
    def assertOnlyGlab(self):
        """gh would act on the wrong forge, or not be installed at all"""
        self.assertEqual([line for line in self.log().splitlines() if not line.startswith("glab ")], [])


class GitLabSurveyTest(GitLabTest):
    """start.py with no arguments on GitLab: the integration branch's pipelines and the open merge requests"""

    def test_shows_beta_green_from_its_push_pipelines(self):
        self.state(pipelines=[pipeline("running", "i0000002", 2), pipeline("success", "g0000001", 1)], mrs=[])
        r = self.script("start", env=GITLAB)
        self.assertExit(r, 0, "beta: green (g000000), newer run in progress\n0 in progress")
        self.assertLogged("glab GET projects/:id/pipelines?ref=beta&source=push&per_page=100")
        self.assertOnlyGlab()

    def test_counts_red_hours_from_the_first_failed_pipeline(self):
        self.state(pipelines=[pipeline("failed", "r0000002", 3, hours=0.5), pipeline("failed", "r0000001", 2, hours=2.5),
                              pipeline("success", "g0000001", 1, hours=3)], mrs=[])
        self.assertExit(self.script("start", env=GITLAB), 0, "beta: red for 2h (r000000, run 3)")

    def test_lists_open_merge_requests_with_their_scope_and_status(self):
        self.state(pipelines=[], mrs=[
            mr(4, "Add login", description="Scope: login form\nStatus: writing tests"),
            mr(5, "Fix typo", draft=False),
            mr(6, "Old work", hours=5.5),
            mr(7, "From a fork", fork=True),
        ])
        r = self.script("start", env=GITLAB)
        self.assertExit(r, 0, "2 in progress")
        self.assertIn("[in progress] #4 Add login | login form | writing tests | ", r.out)
        self.assertIn("[ready] #5 Fix typo | no scope | no status", r.out)
        self.assertIn("[stalled 5h] #6 Old work", r.out)
        self.assertIn("[external] #7 From a fork", r.out)
        self.assertLogged("glab GET projects/:id/merge_requests?state=opened&target_branch=beta&per_page=100")

    def test_a_gitlab_origin_needs_no_setting(self):
        self.make_repo()
        self.git("remote", "set-url", "origin", "git@gitlab.example.com:o/r.git")
        self.state(pipelines=[pipeline("success", "g0000001")], mrs=[])
        self.assertExit(self.script("start", env={"FORGE": ""}), 0, "beta: green (g000000)")
        self.assertOnlyGlab()

    def test_an_unknown_forge_setting_stops(self):
        self.state()
        self.assertExit(self.script("start", env={"FORGE": "bitbucket"}), 1, "FORGE must be github or gitlab")


class GitLabStartTest(GitLabTest):
    """start.py <branch> <title> <scope> on GitLab: a worktree and branch as on GitHub, and a draft merge request"""

    def setUp(self):
        super().setUp()
        self.green_commit = self.make_repo()
        self.tip = self.git("rev-parse", "origin/beta")

    def worktree(self, branch):
        return self.dir / "w-worktrees" / branch

    def test_opens_a_worktree_branch_and_draft_merge_request(self):
        self.state(pipelines=[pipeline("success", self.tip)], mrs=[])
        r = self.script("start", "feat/y", "New feature", "wiki", env=GITLAB)
        self.assertExit(r, 0, "http://gl/o/r/-/merge_requests/100\nWorktree: ")
        self.assertEqual(self.git("branch", "--show-current", cwd=self.worktree("feat-y")), "feat/y")
        self.assertEqual(self.git("rev-parse", "HEAD~1", cwd=self.worktree("feat-y")), self.tip)
        self.assertEqual(self.git("log", "-1", "--format=%s", cwd=self.worktree("feat-y")), "Start: New feature")
        self.assertIn("feat/y", self.git("ls-remote", "--heads", "origin", "feat/y"))
        self.assertLogged("glab POST projects/:id/merge_requests")
        [created] = self.saved_state()["mrs"]
        self.assertEqual((created["source_branch"], created["target_branch"], created["title"], created["description"]),
                         ("feat/y", "beta", "Draft: New feature", "Scope: wiki\nStatus: started\n\n" + MERGES_INTO_BETA))
        # rules.md expects the remote branch gone after the merge, as on GitHub
        self.assertTrue(created["force_remove_source_branch"])
        self.assertOnlyGlab()

    def test_branches_from_the_last_green_pipeline_while_beta_is_red(self):
        self.state(pipelines=[pipeline("failed", self.tip, 2), pipeline("success", self.green_commit, 1, hours=1)], mrs=[])
        r = self.script("start", "feat/g", "g", "g", env=GITLAB)
        self.assertExit(r, 0, f"branching from last green {self.green_commit[:7]}")
        self.assertEqual(self.git("rev-parse", "HEAD~1", cwd=self.worktree("feat-g")), self.green_commit)

    def test_from_tip_branches_from_the_tip_while_beta_is_red(self):
        self.state(pipelines=[pipeline("failed", self.tip, 2), pipeline("success", self.green_commit, 1, hours=1)], mrs=[])
        self.assertExit(self.script("start", "feat/t", "t", "t", env={**GITLAB, "FROM_TIP": "1"}), 0, "Worktree: ")
        self.assertEqual(self.git("rev-parse", "HEAD~1", cwd=self.worktree("feat-t")), self.tip)

    def test_a_hotfix_branches_from_main_with_its_draft_into_main(self):
        self.state(pipelines=[pipeline("failed", self.tip, 2)], mrs=[])
        r = self.script("start", "hotfix/crash", "c", "c", env={**GITLAB, "HOTFIX": "1"})
        self.assertExit(r, 0, "Worktree: ")
        self.assertEqual(self.git("rev-parse", "HEAD~1", cwd=self.worktree("hotfix-crash")), self.git("rev-parse", "origin/main"))
        created = self.saved_state()["mrs"][0]
        self.assertEqual((created["source_branch"], created["target_branch"], created["draft"]), ("hotfix/crash", "main", True))

    def test_a_fork_is_not_supported_yet(self):
        self.git("remote", "add", "upstream", "http://gitlab.example.com/other/r.git")
        self.state(pipelines=[], mrs=[])
        r = self.script("start", "feat/x", "x", "x", env=GITLAB)
        self.assertExit(r, 1, "merge requests from a fork")
        self.assertIn("upstream", r.out)
        self.assertFalse(self.worktree("feat-x").exists())
        self.assertEqual(self.git("ls-remote", "--heads", "origin", "feat/x"), "")
        self.assertNotLogged("POST")

    def test_another_remote_for_the_same_project_is_not_a_fork(self):
        self.git("remote", "add", "mirror", self.git("remote", "get-url", "origin"))
        self.state(pipelines=[], mrs=[])
        self.assertExit(self.script("start", "feat/m", "m", "m", env=GITLAB), 0, "Worktree: ")

    def test_a_user_starts_updates_the_status_and_sees_the_merge_request_in_progress(self):
        self.state(pipelines=[pipeline("success", self.tip)], mrs=[], next_mr=7)
        self.assertExit(self.script("start", "feat/s", "Search", "search page", env=GITLAB), 0,
                        "http://gl/o/r/-/merge_requests/7")
        self.assertExit(self.script("pr-line", "7", "Status", "寫測試中", env=GITLAB), 0, "PR #7 Status: 寫測試中")
        r = self.script("start", env=GITLAB)
        self.assertExit(r, 0, "1 in progress\n[in progress] #7 Search | search page | 寫測試中 | ")
        self.assertOnlyGlab()


class GitLabPrLineTest(GitLabTest):
    """pr-line.py on GitLab rewrites one line of the merge request's description"""

    def test_rewrites_the_line_and_keeps_the_rest(self):
        self.state(mrs=[mr(4, "Login", description="Scope: login\nStatus: started\nnotes")])
        self.assertExit(self.script("pr-line", "4", "Scope", "login, signup", env=GITLAB), 0,
                        "PR #4 Scope: login, signup")
        self.assertEqual(self.saved_state()["mrs"][0]["description"], "Scope: login, signup\nStatus: started\nnotes")
        self.assertLogged("glab PUT projects/:id/merge_requests/4")
        self.assertOnlyGlab()

    def test_adds_the_line_to_an_empty_description(self):
        self.state(mrs=[{**mr(4, "Login"), "description": None}])
        self.assertExit(self.script("pr-line", "4", "Status", "waiting", env=GITLAB), 0)
        self.assertEqual(self.saved_state()["mrs"][0]["description"], "Status: waiting")

    def test_a_missing_merge_request_stops(self):
        self.state(mrs=[])
        self.assertExit(self.script("pr-line", "4", "Status", "x", env=GITLAB), 1)
        self.assertNotLogged("PUT")


class WatchOnGitLabTest(GitLabTest):
    """watch.py stops before calling gh, which would act on the wrong forge or not exist"""

    def test_watch_leaves_calling_a_person_to_the_agents(self):
        self.state(pipelines=[], mrs=[])
        self.assertExit(self.script("watch", env=GITLAB), 1, "agents tell a person what start.py shows")
        self.assertOnlyGlab()


if __name__ == "__main__":
    unittest.main()
