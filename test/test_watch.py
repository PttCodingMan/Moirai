import unittest

from support import OPENED_WITH, ScriptTest, pull, run

GREEN = run("success", "g0000001", 10, hours=3)
RED_RECENTLY = [run("failure", "r0000002", 52, hours=0.5), GREEN]
RED_2H = [run("failure", "r0000002", 52, hours=0.5), run("timed_out", "r0000001", 50, hours=2.5), GREEN]
QUIET = pull(10, "Quiet", hours=3.05)
FIX = pull(12, "Fix red beta", body="Scope: beta red at r000000 after #8\nStatus: started", hours=0.1)
TITLE = "Plyline: beta needs a person"


def issue(keys, number=20):
    """The watch issue that already notified about the given keys"""
    return {"number": number, "title": TITLE, "body": f"x\n\n<!-- plyline-watch: {keys} -->"}


class WatchTest(ScriptTest):
    def watch(self, pulls=(), runs=(GREEN,), issues=()):
        self.state(pulls=list(pulls), runs=list(runs), issues=list(issues))
        return self.script("watch")

    def test_beta_red_under_an_hour_is_not_reported(self):
        self.assertExit(self.watch(runs=RED_RECENTLY), 0, "Nothing to report")
        self.assertNotLogged("issue create")

    def test_beta_red_over_an_hour_with_nobody_fixing_it_opens_an_issue(self):
        self.watch(runs=RED_2H)
        self.assertLogged(f"issue create --title {TITLE}")
        self.assertLogged("beta: red for 2h (r000000, run 52), and no open PR is fixing it\n\n" + OPENED_WITH +
                          "it checks beta and its open PRs on a schedule and closes this issue once nothing needs a person.")

    def test_an_open_fix_pr_means_nobody_is_called(self):
        self.watch(pulls=[FIX], runs=RED_2H)
        self.assertNotLogged("issue create")

    def test_a_title_or_status_mentioning_red_beta_isnt_a_fix(self):
        not_fix = pull(13, "Search | beta red at home", body="Scope: search\nStatus: beta red at r000000, waiting", hours=0.1)
        self.watch(pulls=[not_fix], runs=RED_2H)
        self.assertLogged("issue create")

    def test_a_stalled_pr_opens_an_issue_listing_it(self):
        # Made here, not at import: by the time a slow runner gets to this test, 3 minutes may have passed
        self.watch(pulls=[QUIET, pull(11, "Almost", hours=2.95)])
        self.assertLogged("issue create")
        self.assertLogged("[stalled 3h] #10 Quiet")
        self.assertNotLogged("#11")

    def test_lists_a_non_ascii_title(self):
        self.watch(pulls=[pull(10, "停了", hours=3.05)])
        self.assertLogged("[stalled 3h] #10 停了")

    def test_a_reported_situation_is_not_reported_again(self):
        self.watch(pulls=[QUIET], issues=[{"number": 19, "title": "Another issue", "body": None}, issue("#10")])
        self.assertNotLogged("issue create")
        self.assertNotLogged("issue comment")

    def test_a_new_situation_is_commented_on_the_same_issue(self):
        self.watch(pulls=[QUIET], runs=RED_2H, issues=[issue("#10")])
        self.assertLogged("issue comment 20 --body beta: red for 2h")
        self.assertNotLogged("issue comment 20 --body [stalled")
        self.assertNotLogged("issue create")

    def test_a_situation_that_cleared_and_came_back_is_reported_again(self):
        self.watch(pulls=[QUIET], issues=[issue("red")])
        self.assertLogged("issue comment 20 --body [stalled 3h] #10")

    def test_takes_over_the_issue_moirai_opened(self):
        # Moirai is this project's former name
        old = {"number": 20, "title": "Moirai: beta needs a person", "body": "x\n\n<!-- moirai-watch: #10 -->"}
        self.watch(pulls=[QUIET], issues=[old])
        self.assertLogged(f"issue edit 20 --title {TITLE}")
        self.assertNotLogged("issue create")
        self.assertNotLogged("issue comment")

    def test_closes_the_issue_when_all_is_clear(self):
        self.watch(issues=[issue("red #10")])
        self.assertLogged("issue close 20")

    def test_closes_the_later_duplicates_and_keeps_the_earliest(self):
        self.watch(pulls=[QUIET], issues=[issue("#10", 21), issue("#10")])
        self.assertLogged("issue close 21 --comment Duplicate of #20.")
        self.assertNotLogged("issue close 20")
        self.assertLogged("issue edit 20")

    def test_closes_the_duplicates_too_when_all_is_clear(self):
        self.watch(issues=[issue("#10", 21), issue("#10")])
        self.assertLogged("issue close 21")
        self.assertLogged("issue close 20 --comment All clear.")


if __name__ == "__main__":
    unittest.main()
