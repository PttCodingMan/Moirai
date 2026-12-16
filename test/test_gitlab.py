import unittest

from support import ScriptTest, ago, load

moirai = load("moirai")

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
            self.assertEqual(moirai.forge_of(url), "gitlab", url)

    def test_any_other_host_is_github(self):
        for url in ("git@github.com:o/r.git", "https://github.com/o/r.git", "https://ghe.corp/o/r.git"):
            self.assertEqual(moirai.forge_of(url), "github", url)

    def test_only_the_host_counts(self):
        self.assertEqual(moirai.forge_of("https://github.com/gitlab/gitlab.git"), "github")


class GitLabTimeAndRunTest(unittest.TestCase):
    def test_gitlab_timestamps_parse_like_githubs(self):
        github = moirai.parse_time("2026-12-15T06:00:00Z")
        self.assertEqual(moirai.parse_time("2026-12-15T06:00:00.000Z"), github)
        self.assertEqual(moirai.parse_time("2026-12-15T06:00:00.000+00:00"), github)
        self.assertEqual(moirai.parse_time("2026-12-15T14:00:00.000+08:00"), github)

    def test_pipeline_statuses_judge_like_workflow_runs(self):
        for status, kind in (("success", "green"), ("failed", "red"), ("running", "running"), ("pending", "running"),
                             ("created", "running"), ("preparing", "running"), ("waiting_for_resource", "running"),
                             ("scheduled", "running"), ("canceled", None), ("skipped", None), ("manual", None)):
            self.assertEqual(moirai.run_kind({"status": status}), kind, status)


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


class NotOnGitLabYetTest(GitLabTest):
    """Scripts without GitLab support stop before calling gh, which would act on the wrong forge or not exist"""

    def test_each_script_says_it_does_not_support_gitlab_yet(self):
        for name, args, code in (("wait", ["1"], 8), ("setup", [], 1), ("pr-line", ["1", "Status", "x"], 1),
                                 ("promote", ["abc"], 1), ("hotfix", ["1"], 8), ("watch", [], 1),
                                 ("start", ["b", "t", "s"], 1)):
            self.state(pipelines=[], mrs=[])
            r = self.script(name, *args, env=GITLAB)
            self.assertExit(r, code, f"{name}.py doesn't support GitLab yet")
            self.assertOnlyGlab()


if __name__ == "__main__":
    unittest.main()
