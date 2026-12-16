import json
import unittest

from support import ScriptTest
from test_gitlab import GITLAB, GitLabTest, pipeline

PLAN_ERROR = "gh: Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)"


class SetupTest(ScriptTest):
    def test_explains_that_the_plan_has_no_rulesets(self):
        self.state(branches=["main", "beta"], checks=["success"], rules_error=PLAN_ERROR)
        r = self.script("setup")
        self.assertExit(r, 1, PLAN_ERROR)
        self.assertIn("private repos get them only on GitHub Pro or higher", r.out)
        self.assertNotIn("Traceback", r.out)

    def test_adds_nothing_to_another_ruleset_error(self):
        self.state(branches=["main", "beta"], checks=["success"],
                   rules_error="gh: Must have admin rights to Repository. (HTTP 403)")
        r = self.script("setup")
        self.assertExit(r, 1, "Must have admin rights")
        self.assertNotIn("GitHub Pro", r.out)

    def test_needs_both_branches(self):
        self.state(branches=["main"], checks=["success"])
        self.assertExit(self.script("setup"), 1, "No beta branch")

    def test_needs_the_check_to_have_run(self):
        self.state(branches=["main", "beta"], checks=[])
        self.assertExit(self.script("setup"), 1, "has the tests-passed check")

    def test_running_again_adds_only_what_is_missing(self):
        self.state(branches=["main", "beta"], checks=["success"], rulesets=["plyline-base: beta"])
        self.assertExit(self.script("setup"), 0, "plyline-base: beta already exists")
        self.assertLogged("POST /rulesets plyline-prod: main")
        self.assertNotLogged("POST /rulesets plyline-base")
        self.assertLogged("delete_branch_on_merge=true")

    def test_renames_the_rulesets_moirai_made(self):
        # Moirai, this project's former name, named them after the branch, and before that after the role alone
        for names in (["moirai-base: beta", "moirai-prod: main"], ["moirai-base", "moirai-prod"]):
            with self.subTest(names=names):
                self.state(branches=["main", "beta"], checks=["success"], rulesets=names,
                           covers={"moirai-base": "beta", "moirai-prod": "main"})
                r = self.script("setup")
                self.assertExit(r, 0, f"renamed {names[0]} to plyline-base: beta")
                self.assertIn(f"renamed {names[1]} to plyline-prod: main", r.out)
                self.assertEqual(self.saved_state()["rulesets"], ["plyline-base: beta", "plyline-prod: main"])
                self.assertNotLogged("POST /rulesets")

    def test_protects_a_feature_branch_next_to_branches_set_up_before(self):
        # Once under Moirai's names, old and new, and once under Plyline's
        for names in (["moirai-base", "moirai-prod"], ["moirai-base: beta", "moirai-prod: main"],
                      ["plyline-base: beta", "plyline-prod: main"]):
            with self.subTest(names=names):
                self.state(branches=["main", "beta", "feat/search", "feat/search-beta"], checks=["success"], rulesets=names,
                           covers={"moirai-base": "beta", "moirai-prod": "main"})
                r = self.script("setup", env={"BASE": "feat/search-beta", "PROD": "feat/search"})
                self.assertExit(r, 0, "created plyline-base: feat/search-beta")
                self.assertNotIn("already exists", r.out)
                self.assertLogged("POST /rulesets plyline-base: feat/search-beta")
                self.assertLogged("POST /rulesets plyline-prod: feat/search")
                self.assertNotLogged("PUT")

    def test_base_only_protects_a_feature_branch_and_leaves_main_alone(self):
        self.state(branches=["main", "feat/search"], checks=["success"])
        r = self.script("setup", "--base-only", env={"BASE": "feat/search"})
        self.assertExit(r, 0, "created plyline-base: feat/search")
        self.assertLogged("POST /rulesets plyline-base: feat/search")
        self.assertNotLogged("plyline-prod")
        self.assertLogged("delete_branch_on_merge=true")

    def test_base_only_needs_no_prod_branch(self):
        self.state(branches=["feat/search"], checks=["success"])
        self.assertExit(self.script("setup", "--base-only", env={"BASE": "feat/search"}), 0,
                        "created plyline-base: feat/search")

    def test_base_only_dry_run_prints_only_the_base_ruleset(self):
        self.state(branches=["main", "feat/search"], checks=["success"])
        r = self.script("setup", "--dry-run", "--base-only", env={"BASE": "feat/search"})
        self.assertExit(r, 0, "--- plyline-base: feat/search")
        self.assertNotIn("plyline-prod", r.out)

    def test_dry_run_prints_the_rulesets_and_settings_and_changes_nothing(self):
        self.state(branches=["main", "beta"], checks=["success"])
        r = self.script("setup", "--dry-run")
        self.assertExit(r, 0, "allow_auto_merge=true delete_branch_on_merge=true")
        self.assertNotLogged("POST")
        self.assertNotLogged("PATCH")
        base = json.loads(r.out.split("--- plyline-base: beta\n")[1].split("--- plyline-prod: main\n")[0])
        prod = json.loads(r.out.split("--- plyline-prod: main\n")[1].split("--- repo settings\n")[0])
        self.assertEqual(base["conditions"]["ref_name"]["include"], ["refs/heads/beta"])
        self.assertEqual(prod["conditions"]["ref_name"]["include"], ["refs/heads/main"])
        base_rules = {rule["type"]: rule.get("parameters") for rule in base["rules"]}
        prod_rules = {rule["type"]: rule.get("parameters") for rule in prod["rules"]}
        self.assertTrue(base_rules["required_status_checks"]["strict_required_status_checks_policy"])
        self.assertFalse(prod_rules["required_status_checks"]["strict_required_status_checks_policy"])
        self.assertEqual(prod_rules["pull_request"]["allowed_merge_methods"], ["merge"])
        self.assertEqual(base_rules["required_status_checks"]["required_status_checks"][0]["context"], "tests-passed")

    def test_merge_queue_adds_a_queue_to_beta_only(self):
        self.state(branches=["main", "beta"], checks=["success"])
        r = self.script("setup", "--dry-run", "--merge-queue")
        self.assertExit(r, 0)
        base = json.loads(r.out.split("--- plyline-base: beta\n")[1].split("--- plyline-prod: main\n")[0])
        prod = json.loads(r.out.split("--- plyline-prod: main\n")[1].split("--- repo settings\n")[0])
        queue = next(rule["parameters"] for rule in base["rules"] if rule["type"] == "merge_queue")
        self.assertEqual(queue["merge_method"], "MERGE")
        self.assertNotIn("merge_queue", [rule["type"] for rule in prod["rules"]])

    def test_merge_queue_adds_the_queue_to_an_existing_base_ruleset(self):
        self.state(branches=["main", "beta"], checks=["success"], rulesets=["plyline-base: beta", "plyline-prod: main"])
        self.assertExit(self.script("setup", "--merge-queue"), 0, "updated plyline-base: beta: merge queue on")
        self.assertLogged("PUT /rulesets/1 plyline-base: beta")
        self.assertIn("merge_queue", self.saved_state()["ruleset_rules"]["plyline-base: beta"])
        self.assertNotLogged("/rulesets/2")

    def test_merge_queue_renames_the_base_ruleset_moirai_made_and_adds_the_queue(self):
        self.state(branches=["main", "beta"], checks=["success"], rulesets=["moirai-base", "moirai-prod"],
                   covers={"moirai-base": "beta", "moirai-prod": "main"})
        self.assertExit(self.script("setup", "--merge-queue"), 0, "updated plyline-base: beta: merge queue on")
        self.assertIn("merge_queue", self.saved_state()["ruleset_rules"]["plyline-base: beta"])
        self.assertNotIn("merge_queue", self.saved_state()["ruleset_rules"].get("plyline-prod: main", []))

    def test_merge_queue_needs_a_repo_owned_by_an_organization(self):
        self.state(branches=["main", "beta"], checks=["success"], owner_type="User")
        self.assertExit(self.script("setup", "--merge-queue"), 1, "owned by an organization")
        self.assertNotLogged("POST")

    def test_rejects_an_unknown_option(self):
        self.state(branches=["main", "beta"], checks=["success"])
        self.assertExit(self.script("setup", "--merge-queu"), 1, "usage")
        self.assertNotLogged("POST")


LEVEL_NAMES = {0: "No one", 30: "Developers + Maintainers", 40: "Maintainers"}
SEMI_LINEAR = {"merge_method": "rebase_merge", "only_allow_merge_if_pipeline_succeeds": True,
               "allow_merge_on_skipped_pipeline": False, "remove_source_branch_after_merge": True}
# A new GitLab project: plain merge commits, and merges whatever its pipeline did
NEW_PROJECT = {"merge_method": "merge", "only_allow_merge_if_pipeline_succeeds": False,
               "allow_merge_on_skipped_pipeline": None, "remove_source_branch_after_merge": True}


def protection(name, push=0, merge=30, force=False):
    """A protected branch as GitLab replies with it; the defaults are what setup.py sets"""
    return {"name": name, "allow_force_push": force,
            "push_access_levels": [{"access_level": push, "access_level_description": LEVEL_NAMES[push]}],
            "merge_access_levels": [{"access_level": merge, "access_level_description": LEVEL_NAMES[merge]}]}


class GitLabSetupTest(GitLabTest):
    def gitlab_state(self, branches=("main", "beta"), protected=(), project=NEW_PROJECT, **state):
        defaults = {"commits": ["c0000002", "c0000001"], "pipelines": [pipeline("success", "c0000001")]}
        self.state(branches=list(branches), protected=list(protected), project=dict(project), **{**defaults, **state})

    def assertProtected(self, *names):
        self.assertEqual(sorted(found["name"] for found in self.saved_state()["protected"]), sorted(names))
        for found in self.saved_state()["protected"]:
            self.assertEqual(found, protection(found["name"]))

    def test_protects_both_branches_and_turns_on_semi_linear_merges(self):
        self.gitlab_state()
        r = self.script("setup", env=GITLAB)
        self.assertExit(r, 0, "protected beta: push No one; merge Developers + Maintainers; force push off")
        self.assertIn("protected main: push No one; merge Developers + Maintainers; force push off", r.out)
        self.assertIn("project settings updated: merge_method=rebase_merge only_allow_merge_if_pipeline_succeeds=true"
                      " allow_merge_on_skipped_pipeline=false remove_source_branch_after_merge=true", r.out)
        self.assertProtected("beta", "main")
        self.assertEqual(self.saved_state()["project"], SEMI_LINEAR)
        self.assertOnlyGlab()

    def test_running_again_changes_nothing(self):
        self.gitlab_state(protected=[protection("beta"), protection("main")], project=SEMI_LINEAR)
        r = self.script("setup", env=GITLAB)
        self.assertExit(r, 0, "beta already protected, skipped")
        self.assertIn("main already protected, skipped", r.out)
        self.assertIn("project settings already right, skipped", r.out)
        for method in ("POST", "PUT", "DELETE"):
            self.assertNotLogged(f"glab {method}")

    def test_replaces_a_protection_with_other_access_levels_and_says_so(self):
        # Every new GitLab project protects its default branch this way
        self.gitlab_state(protected=[protection("beta"), protection("main", push=40, merge=40)], project=SEMI_LINEAR)
        r = self.script("setup", env=GITLAB)
        self.assertExit(r, 0, "main was protected with push Maintainers; merge Maintainers; force push off, replaced:"
                              " push No one; merge Developers + Maintainers; force push off")
        self.assertIn("beta already protected, skipped", r.out)
        self.assertLogged("glab DELETE projects/:id/protected_branches/main")
        self.assertNotLogged("protected_branches/beta")
        self.assertProtected("beta", "main")

    def test_replaces_a_protection_that_allows_force_push(self):
        self.gitlab_state(protected=[protection("beta", force=True), protection("main")], project=SEMI_LINEAR)
        self.assertExit(self.script("setup", env=GITLAB), 0, "beta was protected with push No one;"
                                                             " merge Developers + Maintainers; force push on, replaced")
        self.assertProtected("beta", "main")

    def test_fixes_a_wrong_project_setting(self):
        self.gitlab_state(protected=[protection("beta"), protection("main")],
                          project={**SEMI_LINEAR, "allow_merge_on_skipped_pipeline": True})
        self.assertExit(self.script("setup", env=GITLAB), 0, "project settings updated")
        self.assertEqual(self.saved_state()["project"], SEMI_LINEAR)

    def test_needs_both_branches(self):
        self.gitlab_state(branches=["main"])
        self.assertExit(self.script("setup", env=GITLAB), 1, "No beta branch; create it first")
        self.assertNotLogged("glab POST")

    def test_needs_a_pipeline_on_a_recent_beta_commit(self):
        # A pipeline that ran on beta long ago doesn't show the CI still runs
        self.gitlab_state(pipelines=[pipeline("success", "old00001")])
        r = self.script("setup", env=GITLAB)
        self.assertExit(r, 1, "No recent beta commit has a pipeline")
        self.assertIn("Let CI run first", r.out)
        self.assertNotLogged("glab POST")
        self.assertNotLogged("glab PUT")

    def test_a_skipped_pipeline_does_not_show_the_ci_runs(self):
        # GitLab records one for a push with ci.skip, whatever the CI would have done
        self.gitlab_state(pipelines=[pipeline("skipped", "c0000002")])
        self.assertExit(self.script("setup", env=GITLAB), 1, "No recent beta commit has a pipeline")

    def test_a_failed_pipeline_still_shows_the_ci_runs(self):
        self.gitlab_state(pipelines=[pipeline("failed", "c0000002")])
        self.assertExit(self.script("setup", env=GITLAB), 0, "protected beta")

    def test_dry_run_prints_the_protections_and_settings_and_changes_nothing(self):
        self.gitlab_state()
        r = self.script("setup", "--dry-run", env=GITLAB)
        self.assertExit(r, 0)
        base = json.loads(r.out.split("--- protected branch beta\n")[1].split("--- protected branch main\n")[0])
        prod = json.loads(r.out.split("--- protected branch main\n")[1].split("--- project settings\n")[0])
        settings = json.loads(r.out.split("--- project settings\n")[1])
        expected = {"push_access_level": 0, "merge_access_level": 30, "allow_force_push": False}
        self.assertEqual(base, {"name": "beta", **expected})
        self.assertEqual(prod, {"name": "main", **expected})
        self.assertEqual(settings, SEMI_LINEAR)
        for method in ("POST", "PUT", "DELETE"):
            self.assertNotLogged(f"glab {method}")

    def test_base_only_protects_a_feature_branch_and_leaves_main_alone(self):
        main = protection("main", push=40, merge=40)
        self.gitlab_state(branches=["main", "feat/search"], protected=[main])
        r = self.script("setup", "--base-only", env={**GITLAB, "BASE": "feat/search"})
        self.assertExit(r, 0, "protected feat/search")
        self.assertLogged("glab GET projects/:id/repository/branches/feat%2Fsearch")
        self.assertNotLogged("glab DELETE")
        self.assertIn(main, self.saved_state()["protected"])
        self.assertEqual(self.saved_state()["project"], SEMI_LINEAR)

    def test_merge_queue_needs_gitlab_premium(self):
        self.gitlab_state()
        r = self.script("setup", "--merge-queue", env=GITLAB)
        self.assertExit(r, 1, "Merge trains need GitLab Premium, and Plyline supports GitLab Free")
        self.assertEqual(self.log(), "")


if __name__ == "__main__":
    unittest.main()
