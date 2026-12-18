"""The decisions release/candidate.py and release/smoke.py make, without building, installing or the network"""
import sys
import unittest

from support import ROOT

# The release scripts live outside the package and outside tests/, so they aren't on the path on their own
sys.path.insert(0, str(ROOT / "release"))
import checks

TAGS = ["v0.1.0", "v0.4.0", "v0.5.0"]
RULES = "## Plyline\n\nOne merge at a time.\n"


class VersionTest(unittest.TestCase):
    def test_version_is_read_from_the_package_init(self):
        self.assertEqual(checks.version_in('"""Plyline"""\nVERSION = "0.6.0"\n'), "0.6.0")

    def test_init_without_a_version_line_is_an_error(self):
        with self.assertRaises(ValueError):
            checks.version_in("NAME = 'plyline'\n")

    def test_newest_tag_compares_numbers_and_ignores_tags_that_are_no_release(self):
        self.assertEqual(checks.newest(["v0.9.0", "v0.10.0", "v0.2.0", "v1.0.0-rc1", "vnext", "0.11.0"]), "0.10.0")

    def test_no_release_tag_means_no_newest(self):
        self.assertIsNone(checks.newest(["vnext"]))


class VersionProblemTest(unittest.TestCase):
    def test_a_higher_version_not_on_pypi_can_be_released(self):
        self.assertIsNone(checks.version_problem("0.6.0", TAGS, published=False))

    def test_a_higher_number_counts_as_a_number_not_as_text(self):
        self.assertIsNone(checks.version_problem("0.10.0", ["v0.9.0"], published=False))

    def test_the_first_release_needs_no_tag_before_it(self):
        self.assertIsNone(checks.version_problem("0.1.0", [], published=False))

    def test_a_dev_version_is_refused(self):
        self.assertIn("isn't X.Y.Z", checks.version_problem("0.6.0.dev1", TAGS, published=False))

    def test_a_version_of_another_form_is_refused(self):
        for version in ("0.6", "0.6.0rc1", "v0.6.0", "0.6.0 "):
            with self.subTest(version=version):
                self.assertIn("isn't X.Y.Z", checks.version_problem(version, TAGS, published=False))

    def test_the_newest_tags_version_is_refused(self):
        self.assertIn("isn't above v0.5.0", checks.version_problem("0.5.0", TAGS, published=False))

    def test_a_version_below_the_newest_tag_is_refused(self):
        self.assertIn("isn't above v0.5.0", checks.version_problem("0.4.9", TAGS, published=False))

    def test_a_version_already_on_pypi_is_refused(self):
        self.assertIn("already on PyPI", checks.version_problem("0.6.0", TAGS, published=True))


class InstalledProblemsTest(unittest.TestCase):
    def test_the_right_version_and_the_rules_as_print_writes_them_pass(self):
        self.assertEqual(checks.installed_problems("0.6.0", RULES, "plyline 0.6.0\n", RULES + "\n"), [])

    def test_another_version_is_a_problem(self):
        problems = checks.installed_problems("0.6.0", RULES, "plyline 0.5.0\n", RULES + "\n")
        self.assertEqual(len(problems), 1)
        self.assertIn("plyline 0.5.0", problems[0])

    def test_rules_that_differ_from_rules_md_are_a_problem(self):
        problems = checks.installed_problems("0.6.0", RULES, "plyline 0.6.0\n", "## Plyline\n")
        self.assertEqual(len(problems), 1)
        self.assertIn("rules.md", problems[0])


class FailuresTest(unittest.TestCase):
    def test_failed_and_errored_tests_are_listed_from_unittest_output(self):
        output = ("..F.E\n======\nFAIL: test_a (test_wait.WaitTest.test_a)\n------\nTraceback\n"
                  "ERROR: test_b (test_risk.RiskTest.test_b)\n------\nRan 5 tests\n\nFAILED (failures=1, errors=1)\n")
        self.assertEqual(checks.failures(output),
                         ["FAIL: test_a (test_wait.WaitTest.test_a)", "ERROR: test_b (test_risk.RiskTest.test_b)"])


if __name__ == "__main__":
    unittest.main()
