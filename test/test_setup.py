import json
import unittest

from support import ScriptTest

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
        self.state(branches=["main", "beta"], checks=["success"], rulesets=["moirai-base: beta"])
        self.assertExit(self.script("setup"), 0, "moirai-base: beta already exists")
        self.assertLogged("POST /rulesets moirai-prod: main")
        self.assertNotLogged("POST /rulesets moirai-base")
        self.assertLogged("delete_branch_on_merge=true")

    def test_keeps_rulesets_an_older_version_named_after_the_role_alone(self):
        self.state(branches=["main", "beta"], checks=["success"], rulesets=["moirai-base", "moirai-prod"],
                   covers={"moirai-base": "beta", "moirai-prod": "main"})
        r = self.script("setup")
        self.assertExit(r, 0, "moirai-base already exists")
        self.assertIn("moirai-prod already exists", r.out)
        self.assertNotLogged("POST /rulesets")

    def test_protects_a_feature_branch_next_to_branches_set_up_before(self):
        # Once under the old names and once under the new ones
        for names in (["moirai-base", "moirai-prod"], ["moirai-base: beta", "moirai-prod: main"]):
            with self.subTest(names=names):
                self.state(branches=["main", "beta", "feat/search", "feat/search-beta"], checks=["success"], rulesets=names,
                           covers={"moirai-base": "beta", "moirai-prod": "main"})
                r = self.script("setup", env={"BASE": "feat/search-beta", "PROD": "feat/search"})
                self.assertExit(r, 0, "created moirai-base: feat/search-beta")
                self.assertNotIn("already exists", r.out)
                self.assertLogged("POST /rulesets moirai-base: feat/search-beta")
                self.assertLogged("POST /rulesets moirai-prod: feat/search")
                self.assertNotLogged("PUT")

    def test_base_only_protects_a_feature_branch_and_leaves_main_alone(self):
        self.state(branches=["main", "feat/search"], checks=["success"])
        r = self.script("setup", "--base-only", env={"BASE": "feat/search"})
        self.assertExit(r, 0, "created moirai-base: feat/search")
        self.assertLogged("POST /rulesets moirai-base: feat/search")
        self.assertNotLogged("moirai-prod")
        self.assertLogged("delete_branch_on_merge=true")

    def test_base_only_needs_no_prod_branch(self):
        self.state(branches=["feat/search"], checks=["success"])
        self.assertExit(self.script("setup", "--base-only", env={"BASE": "feat/search"}), 0,
                        "created moirai-base: feat/search")

    def test_base_only_dry_run_prints_only_the_base_ruleset(self):
        self.state(branches=["main", "feat/search"], checks=["success"])
        r = self.script("setup", "--dry-run", "--base-only", env={"BASE": "feat/search"})
        self.assertExit(r, 0, "--- moirai-base: feat/search")
        self.assertNotIn("moirai-prod", r.out)

    def test_dry_run_prints_the_rulesets_and_settings_and_changes_nothing(self):
        self.state(branches=["main", "beta"], checks=["success"])
        r = self.script("setup", "--dry-run")
        self.assertExit(r, 0, "allow_auto_merge=true delete_branch_on_merge=true")
        self.assertNotLogged("POST")
        self.assertNotLogged("PATCH")
        base = json.loads(r.out.split("--- moirai-base: beta\n")[1].split("--- moirai-prod: main\n")[0])
        prod = json.loads(r.out.split("--- moirai-prod: main\n")[1].split("--- repo settings\n")[0])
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
        base = json.loads(r.out.split("--- moirai-base: beta\n")[1].split("--- moirai-prod: main\n")[0])
        prod = json.loads(r.out.split("--- moirai-prod: main\n")[1].split("--- repo settings\n")[0])
        queue = next(rule["parameters"] for rule in base["rules"] if rule["type"] == "merge_queue")
        self.assertEqual(queue["merge_method"], "MERGE")
        self.assertNotIn("merge_queue", [rule["type"] for rule in prod["rules"]])

    def test_merge_queue_adds_the_queue_to_an_existing_base_ruleset(self):
        self.state(branches=["main", "beta"], checks=["success"], rulesets=["moirai-base: beta", "moirai-prod: main"])
        self.assertExit(self.script("setup", "--merge-queue"), 0, "updated moirai-base: beta: merge queue on")
        self.assertLogged("PUT /rulesets/1 moirai-base: beta")
        self.assertIn("merge_queue", self.saved_state()["ruleset_rules"]["moirai-base: beta"])
        self.assertNotLogged("/rulesets/2")

    def test_merge_queue_keeps_the_name_of_an_older_base_ruleset(self):
        self.state(branches=["main", "beta"], checks=["success"], rulesets=["moirai-base", "moirai-prod"],
                   covers={"moirai-base": "beta", "moirai-prod": "main"})
        self.assertExit(self.script("setup", "--merge-queue"), 0, "updated moirai-base: merge queue on")
        self.assertIn("merge_queue", self.saved_state()["ruleset_rules"]["moirai-base"])
        self.assertNotLogged("PUT /rulesets/2")

    def test_merge_queue_needs_a_repo_owned_by_an_organization(self):
        self.state(branches=["main", "beta"], checks=["success"], owner_type="User")
        self.assertExit(self.script("setup", "--merge-queue"), 1, "owned by an organization")
        self.assertNotLogged("POST")

    def test_rejects_an_unknown_option(self):
        self.state(branches=["main", "beta"], checks=["success"])
        self.assertExit(self.script("setup", "--merge-queu"), 1, "usage")
        self.assertNotLogged("POST")


if __name__ == "__main__":
    unittest.main()
