import json
import unittest

from support import ScriptTest


class SetupTest(ScriptTest):
    def test_needs_both_branches(self):
        self.state(branches=["main"], checks=["success"])
        self.assertExit(self.script("setup"), 1, "No beta branch")

    def test_needs_the_check_to_have_run(self):
        self.state(branches=["main", "beta"], checks=[])
        self.assertExit(self.script("setup"), 1, "has the tests-passed check")

    def test_running_again_adds_only_what_is_missing(self):
        self.state(branches=["main", "beta"], checks=["success"], rulesets=["moirai-base"])
        self.assertExit(self.script("setup"), 0, "moirai-base already exists")
        self.assertLogged("POST /rulesets moirai-prod")
        self.assertNotLogged("POST /rulesets moirai-base")
        self.assertLogged("delete_branch_on_merge=true")

    def test_dry_run_prints_the_rulesets_and_settings_and_changes_nothing(self):
        self.state(branches=["main", "beta"], checks=["success"])
        r = self.script("setup", "--dry-run")
        self.assertExit(r, 0, "allow_auto_merge=true delete_branch_on_merge=true")
        self.assertNotLogged("POST")
        self.assertNotLogged("PATCH")
        base = json.loads(r.out.split("--- moirai-base\n")[1].split("--- moirai-prod\n")[0])
        prod = json.loads(r.out.split("--- moirai-prod\n")[1].split("--- repo settings\n")[0])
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
        base = json.loads(r.out.split("--- moirai-base\n")[1].split("--- moirai-prod\n")[0])
        prod = json.loads(r.out.split("--- moirai-prod\n")[1].split("--- repo settings\n")[0])
        queue = next(rule["parameters"] for rule in base["rules"] if rule["type"] == "merge_queue")
        self.assertEqual(queue["merge_method"], "MERGE")
        self.assertNotIn("merge_queue", [rule["type"] for rule in prod["rules"]])

    def test_merge_queue_adds_the_queue_to_an_existing_base_ruleset(self):
        self.state(branches=["main", "beta"], checks=["success"], rulesets=["moirai-base", "moirai-prod"])
        self.assertExit(self.script("setup", "--merge-queue"), 0, "updated moirai-base: merge queue on")
        self.assertLogged("PUT /rulesets/1 moirai-base")
        self.assertIn("merge_queue", self.saved_state()["ruleset_rules"]["moirai-base"])
        self.assertNotLogged("/rulesets/2")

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
