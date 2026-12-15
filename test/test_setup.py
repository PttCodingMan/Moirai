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


if __name__ == "__main__":
    unittest.main()
