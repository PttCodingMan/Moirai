import unittest

from support import MERGES_INTO_BETA, ScriptTest, load

pr_line = load("pr-line")

BODY = "Scope: search\r\nStatus: started\r\nx"


class ReplaceLineTest(unittest.TestCase):
    def test_replaces_the_status_and_keeps_the_rest(self):
        self.assertEqual(pr_line.replace_line(BODY, "Status", "writing tests"), "Scope: search\r\nStatus: writing tests\nx")

    def test_replaces_the_scope_and_keeps_the_status(self):
        self.assertEqual(pr_line.replace_line(BODY, "Scope", "search, wiki"), "Scope: search, wiki\nStatus: started\r\nx")

    def test_adds_a_missing_line_at_the_end(self):
        self.assertEqual(pr_line.replace_line("Scope: search", "Status", "waiting"), "Scope: search\nStatus: waiting")

    def test_keeps_the_plyline_line_last_when_the_status_changes(self):
        body = "Scope: search\nStatus: started\n\n" + MERGES_INTO_BETA
        self.assertEqual(pr_line.replace_line(body, "Status", "writing tests"),
                         "Scope: search\nStatus: writing tests\n\n" + MERGES_INTO_BETA)

    def test_adds_a_missing_line_above_the_plyline_line(self):
        self.assertEqual(pr_line.replace_line("Scope: search\n\n" + MERGES_INTO_BETA, "Status", "waiting"),
                         "Scope: search\nStatus: waiting\n\n" + MERGES_INTO_BETA)

    def test_an_empty_body_gets_one_line_with_newlines_turned_into_spaces(self):
        self.assertEqual(pr_line.replace_line(None, "Status", "a\nb"), "Status: a b")


class PrLineTest(ScriptTest):
    def test_updates_the_pr_body(self):
        self.state(pull={"number": 1, "body": BODY})
        self.assertExit(self.script("pr-line", "1", "Status", "寫測試中"), 0, "PR #1 Status: 寫測試中")
        self.assertEqual(self.saved_state()["pull"]["body"], "Scope: search\r\nStatus: 寫測試中\nx")

    def test_only_scope_and_status_can_be_changed(self):
        self.state(pull={"number": 1, "body": BODY})
        self.assertExit(self.script("pr-line", "1", "Foo", "x"), 1, "Scope or Status")
        self.assertNotLogged("PATCH")

    def test_needs_a_pr_number(self):
        self.assertExit(self.script("pr-line"), 1, "PR number required")


if __name__ == "__main__":
    unittest.main()
