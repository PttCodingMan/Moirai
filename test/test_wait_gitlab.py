"""wait.py on GitLab: the same flow and exit codes as on GitHub, against the fake glab and a local git origin"""
import unittest

from support import ScriptTest, ago

GITLAB = {"FORGE": "gitlab"}
WAIT0 = {"WAIT_MIN": "0"}


def pipeline(status, sha="h", pipeline_id=1):
    """A pipeline as GitLab returns it"""
    return {"id": pipeline_id, "sha": sha, "status": status, "source": "push", "created_at": "2026-12-15T06:00:00.000Z",
            "web_url": f"http://gl/o/r/-/pipelines/{pipeline_id}"}


def mr(iid=1, **changes):
    """A merge request as GitLab returns it alone: open, ready, auto-merge on, its pipeline running"""
    sha = changes.get("sha", "h")
    return {"iid": iid, "state": "opened", "draft": False, "title": "Search", "description": "", "sha": sha,
            "source_branch": f"b{iid}", "target_branch": "beta", "merge_when_pipeline_succeeds": True, "head_pipeline": pipeline("running", sha),
            "has_conflicts": False, "merge_commit_sha": "m", "created_at": "2026-12-15T06:00:00.000Z",
            "merged_at": "2026-12-15T06:42:00.000Z", "updated_at": "2026-12-15T06:00:00.000Z",
            "source_project_id": 1, "target_project_id": 1, "user": {"can_merge": True}, **changes}


NOAUTO = mr(merge_when_pipeline_succeeds=False)
GREEN = mr(merge_when_pipeline_succeeds=False, head_pipeline=pipeline("success"))
MERGED = mr(state="merged", head_pipeline=pipeline("success"))

# beta's push pipelines: "new" contains the merge request, "old" doesn't
GN = pipeline("success", "new0000", 80)
RN = pipeline("failed", "new0000", 78)
GO = pipeline("success", "old0000", 76)
RO = pipeline("failed", "old7777", 77)
IO = pipeline("running", "old0000", 79)


def note(time, body, system=True):
    return {"system": system, "body": body, "created_at": f"2026-12-15T{time}:00.000Z"}


def commit(time, parents):
    """A commit of the merge request as GitLab lists it, committed on the day the test merge request opened"""
    return {"parent_ids": ["p"] * parents, "committed_date": f"2026-12-15T{time}:00.000+00:00"}


class GitLabWaitTest(ScriptTest):
    def setUp(self):
        super().setUp()
        # The fake merge request's heads h and u are branches at beta's tip: wait.py compares them with beta in git
        self.make_pr_repo("h", "u")

    def wait(self, *args, pr="1", env=None):
        return self.script("wait", pr, *args, env={**GITLAB, **(env or {})})

    def branch(self, name, start="beta~1", content=None):
        """Pushes a branch with one commit of its own from start; returns its sha"""
        self.git("switch", "-q", "-c", name, start)
        (self.cwd / f"{name}.txt").write_text(content or name)
        if content:
            (self.cwd / "shared.txt").write_text(content)
        self.git("add", ".")
        self.git("commit", "-q", "-m", name)
        self.git("push", "-q", "origin", name)
        sha = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "beta")
        return sha

    def remote_parents(self, branch):
        """The parents of the branch's latest commit on origin"""
        self.git("fetch", "-q", "origin", f"refs/heads/{branch}")
        return self.git("log", "-1", "--format=%P", "FETCH_HEAD").split()

    def assertOnlyGlab(self):
        self.assertEqual([line for line in self.log().splitlines() if not line.startswith("glab ")], [])


class BeforeMergeTest(GitLabWaitTest):
    def setUp(self):
        super().setUp()
        self.git("push", "-q", "origin", "beta:refs/heads/b1")

    def test_marks_a_draft_ready_and_waits(self):
        self.state(mr=mr(draft=True, title="Draft: Search"))
        self.assertExit(self.wait(env=WAIT0), 4, "Timed out")
        self.assertLogged("glab mr update 1 --ready")
        self.assertOnlyGlab()

    def test_a_merge_request_that_changes_nothing_stops_before_it_is_marked_ready(self):
        self.state(mr=mr(draft=True, title="Draft: Search", head_pipeline=pipeline("skipped")), diffs={"b1": []})
        self.assertExit(self.wait(env=WAIT0), 2, "PR #1 changes nothing yet")
        self.assertNotLogged("--ready")

    def test_waits_until_the_merge_request_shows_the_latest_push(self):
        # GitLab moves the merge request's sha only moments after a push; until then it is the start commit's
        self.git("branch", "start", "beta")
        self.git("switch", "-q", "-c", "work", "beta")
        self.git("commit", "-q", "--allow-empty", "-m", "work")
        pushed = self.git("rev-parse", "HEAD")
        self.git("push", "-q", "origin", "HEAD:b1")
        self.git("switch", "-q", "beta")
        draft = {"draft": True, "title": "Draft: Search"}
        self.state(mr=mr(sha="start", head_pipeline=pipeline("skipped", "start"), **draft),
                   diffs={"start": []}, pushed={"b1": pushed})
        self.assertExit(self.wait(env=WAIT0), 4, "PR #1: waiting for GitLab to show the latest push")
        self.assertNotLogged("--ready")
        self.state(mr=mr(sha=pushed, head_pipeline=pipeline("running", pushed), **draft))
        self.assertExit(self.wait(env=WAIT0), 4, "Timed out")
        self.assertLogged("glab mr update 1 --ready")

    def test_turns_auto_merge_on_once_up_to_date(self):
        self.state(mr=NOAUTO)
        r = self.wait(env=WAIT0)
        self.assertExit(r, 4, "Timed out")
        self.assertIn("PR #1: auto-merge on", r.out)
        # On until the wait ends: then it goes off, so a later push can't merge unchecked
        log = self.log()
        self.assertLess(log.index("glab PUT projects/:id/merge_requests/1/merge"),
                        log.index("glab POST projects/:id/merge_requests/1/cancel_merge_when_pipeline_succeeds"))

    def test_merges_at_once_when_the_pipeline_already_passed(self):
        self.state(mr=GREEN, pipelines=[GN])
        r = self.wait()
        self.assertExit(r, 0, "PR #1 is ready to try in beta new0000")
        self.assertIn("PR #1: merged directly", r.out)

    def test_looks_again_while_gitlab_still_checks_the_merge_request(self):
        self.state(mr=GREEN, merge_refusals=["405 Method Not Allowed (HTTP 405)"], pipelines=[GN])
        self.assertExit(self.wait(), 0, "is ready to try")
        self.assertEqual(self.log().count("glab PUT projects/:id/merge_requests/1/merge"), 2)

    def test_says_why_gitlab_wont_merge_when_it_times_out(self):
        self.state(mr=GREEN, merge_refusals=["405 Method Not Allowed (HTTP 405)"])
        self.assertExit(self.wait(env=WAIT0), 4, "GitLab can't merge it yet (glab: 405 Method Not Allowed (HTTP 405))")

    def test_waits_for_its_turn_while_behind(self):
        self.state(mr=NOAUTO, behind=["h"], moved=ago(0), mrs=[mr(7, sha="s7")])
        self.assertExit(self.wait(pr="1", env=WAIT0), 4, "waiting for its turn")
        self.assertNotLogged("merge_requests/1/merge")

    def test_red_pipeline_on_green_beta_is_yours(self):
        self.state(mr=mr(merge_when_pipeline_succeeds=False, head_pipeline=pipeline("failed")), pipelines=[GO])
        self.assertExit(self.wait(), 2, "PR #1 is red; fix it first")
        self.assertNotLogged("merge_requests/1/merge")

    def test_red_pipeline_on_red_beta(self):
        self.state(mr=mr(head_pipeline=pipeline("failed")), pipelines=[RO])
        self.assertExit(self.wait(), 9, "is red, and so is beta (old7777, run 77)")

    def test_wait_red_waits_for_beta_to_be_fixed(self):
        self.state(mr=mr(head_pipeline=pipeline("failed")), pipelines=[RO])
        self.assertExit(self.wait("--wait-red", env=WAIT0), 4, "beta isn't fixed yet")

    def test_waits_while_beta_ci_runs_to_judge_a_red(self):
        self.state(mr=mr(head_pipeline=pipeline("failed")), pipelines=[IO, GO])
        self.assertExit(self.wait(env=WAIT0), 4, "whether beta is red too")

    def test_an_old_pipeline_of_another_commit_doesnt_count(self):
        self.state(mr=mr(head_pipeline=pipeline("failed", "older")))
        self.assertExit(self.wait(env=WAIT0), 4, "Timed out")

    def test_a_skipped_pipeline_tested_nothing(self):
        self.state(mr=mr(head_pipeline=pipeline("skipped")))
        r = self.wait()
        self.assertExit(r, 2, "PR #1: its pipeline was skipped, so nothing was tested")
        self.assertLogged("glab POST projects/:id/merge_requests/1/cancel_merge_when_pipeline_succeeds")

    def test_a_merge_request_merged_with_a_skipped_pipeline_goes_on_as_merged(self):
        self.state(mr=mr(head_pipeline=pipeline("skipped")), then=[{"state": "merged"}], pipelines=[RN, GO])
        self.assertExit(self.wait(), 3, "merged although its pipeline was skipped")

    def test_a_pipeline_waiting_for_a_manual_job(self):
        self.state(mr=NOAUTO | {"head_pipeline": pipeline("manual", pipeline_id=5)})
        r = self.wait()
        self.assertExit(r, 7, "pipeline 5 (http://gl/o/r/-/pipelines/5)")
        self.assertNotLogged("merge_requests/1/merge")

    def test_closed(self):
        self.state(mr=mr(state="closed"))
        self.assertExit(self.wait(), 1, "PR #1 was closed without merging")

    def test_a_merge_request_being_merged_is_still_open(self):
        self.state(mr=mr(state="locked"))
        self.assertExit(self.wait(env=WAIT0), 4, "Timed out")

    def test_without_the_right_to_merge_leaves_the_merge_to_a_maintainer(self):
        self.state(mr=mr(draft=True, title="Draft: Search", merge_when_pipeline_succeeds=False,
                         user={"can_merge": False}))
        self.assertExit(self.wait(env=WAIT0), 6, "a maintainer merges it")
        self.assertLogged("glab mr update 1 --ready")
        self.assertNotLogged("merge_requests/1/merge")

    def test_an_admin_outside_the_project_may_merge(self):
        # GitLab lets an admin merge without any access level in the project
        self.state(mr=NOAUTO, access=0)
        self.assertExit(self.wait(env=WAIT0), 4, "PR #1: auto-merge on")

    def test_fails_when_gitlab_cant_be_read(self):
        self.state()
        self.assertExit(self.wait(), 8, "wait.py failed")

    def test_rejects_a_pr_number_python_cant_read(self):
        self.assertExit(self.wait(pr="²"), 8, "usage")

    def test_fails_when_gitlab_refuses_the_merge_for_another_reason(self):
        self.state(mr=NOAUTO, merge_refusals=["403 Forbidden (HTTP 403)"])
        self.assertExit(self.wait(), 8, "wait.py failed")


class UpdateTest(GitLabWaitTest):
    """wait.py merges beta into a branch behind it with git, as GitLab itself only rebases"""

    def setUp(self):
        super().setUp()
        self.tip = self.git("rev-parse", "beta")

    def test_merges_beta_into_its_branch_without_touching_the_worktree(self):
        head = self.branch("b1")
        before = self.git("rev-parse", "HEAD")
        self.state(mr=mr(sha=head, merge_when_pipeline_succeeds=False), behind=[head], tip=self.tip, mrs=[])
        r = self.wait(env=WAIT0)
        self.assertIn("PR #1 is behind beta; updating and retesting", r.out)
        self.assertEqual(self.remote_parents("b1"), [head, self.tip])
        self.assertEqual(self.git("log", "-1", "--format=%s", "origin/b1"), "Merge branch 'beta' into b1")
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_leaves_the_refs_alone_that_worktrees_share(self):
        # Another wait.py in a worktree of the same repo may be fetching at that moment, and would fail on a locked ref
        head = self.branch("b1")
        self.git("update-ref", "-d", "refs/remotes/origin/beta")
        self.state(mr=mr(sha=head, merge_when_pipeline_succeeds=False), behind=[head], tip=self.tip, mrs=[])
        self.wait(env=WAIT0)
        self.assertEqual(self.remote_parents("b1"), [head, self.tip])
        self.assertEqual(self.git("for-each-ref", "refs/remotes/origin/beta"), "")

    def test_conflict(self):
        head = self.branch("b1", content="mine")
        self.branch("beta-change", start="beta", content="theirs")
        self.git("push", "-q", "origin", "beta-change:beta")
        self.state(mr=mr(sha=head), behind=[head], mrs=[])
        self.assertExit(self.wait(), 5, "PR #1 conflicts with beta; resolve it first")
        self.assertEqual(self.remote_parents("b1"), [self.git("rev-parse", "b1~1")])

    def test_waits_for_gitlab_to_show_a_branch_that_moved(self):
        head = self.branch("b1")
        self.state(mr=mr(sha=self.git("rev-parse", "b1~1")), behind=[self.git("rev-parse", "b1~1")], mrs=[])
        self.assertExit(self.wait(env=WAIT0), 4, "PR #1: waiting for GitLab to show the latest push")
        self.assertEqual(self.remote_parents("b1"), [self.git("rev-parse", "b1~1")])
        self.assertEqual(self.git("rev-parse", "origin/b1"), head)

    def test_looks_again_when_another_wait_updated_the_branch_first(self):
        # Every wait.py behind this one updates the merge request whose turn it is, so its own update may come second
        head = self.branch("b1")
        stale = self.git("rev-parse", "b1~1")
        self.state(mr=mr(sha=stale), behind=[stale], mrs=[], then=[{"sha": head}])
        self.assertExit(self.wait(env=WAIT0), 4, "Timed out")

    def test_a_merge_request_from_a_fork_isnt_updated_here(self):
        self.git("push", "-q", "origin", "h:refs/merge-requests/1/head")
        self.state(mr=mr(source_project_id=9), behind=["h"], mrs=[])
        self.assertExit(self.wait(), 8, "comes from a fork")

    def test_updates_the_merge_request_whose_turn_it_is(self):
        head3, head5 = self.branch("b3"), self.branch("b5")
        self.state(mr=mr(5, sha=head5), behind=[head3, head5], tip=self.tip, mrs=[mr(3, sha=head3)])
        r = self.wait(pr="5", env=WAIT0)
        self.assertExit(r, 4, "waiting for its turn")
        self.assertIn("PR #3 is ahead of PR #5 in the queue; updating it", r.out)
        self.assertEqual(self.remote_parents("b3"), [head3, self.tip])
        self.assertEqual(self.remote_parents("b5"), [self.git("rev-parse", "b5~1")])

    def test_updates_its_own_branch_before_a_later_merge_request(self):
        head5, head7 = self.branch("b5"), self.branch("b7")
        self.state(mr=mr(5, sha=head5), behind=[head5, head7], tip=self.tip, mrs=[mr(7, sha=head7)])
        self.wait(pr="5", env=WAIT0)
        self.assertEqual(self.remote_parents("b5"), [head5, self.tip])
        self.assertEqual(self.remote_parents("b7"), [self.git("rev-parse", "b7~1")])

    def test_waits_while_a_merge_request_ahead_is_tested(self):
        head5 = self.branch("b5")
        self.state(mr=mr(5, sha=head5), behind=[head5], tip=self.tip, moved=ago(0), mrs=[mr(7, sha="s7")])
        self.assertExit(self.wait(pr="5", env=WAIT0), 4, "waiting for its turn")
        self.assertEqual(self.remote_parents("b5"), [self.git("rev-parse", "b5~1")])

    def test_a_merge_request_that_waited_long_loses_its_turn(self):
        head5 = self.branch("b5")
        self.state(mr=mr(5, sha=head5), behind=[head5], tip=self.tip, moved=ago(4), mrs=[mr(7, sha="s7")])
        self.wait(pr="5", env=WAIT0)
        self.assertEqual(self.remote_parents("b5"), [head5, self.tip])

    def test_a_merge_request_marked_ready_just_now_starts_its_turn(self):
        head5 = self.branch("b5")
        ready = {"system": True, "body": "marked this merge request as **ready**", "created_at": ago(0)}
        self.state(mr=mr(5, sha=head5), behind=[head5], tip=self.tip, moved=ago(4), mrs=[mr(7, sha="s7")],
                   notes={"7": [ready]})
        self.assertExit(self.wait(pr="5", env=WAIT0), 4, "waiting for its turn")
        self.assertEqual(self.remote_parents("b5"), [self.git("rev-parse", "b5~1")])

    def test_merge_requests_that_wont_merge_are_not_in_the_queue(self):
        head3 = self.branch("b3")
        for name, other in [("draft", {"draft": True}),
                            ("red", {"head_pipeline": pipeline("failed", head3)}),
                            ("conflict", {"has_conflicts": True}),
                            ("fork", {"source_project_id": 9})]:
            with self.subTest(name):
                head5 = self.branch(f"b5-{name}")
                self.state(mr=mr(5, sha=head5, source_branch=f"b5-{name}"), behind=[head3, head5], tip=self.tip,
                           mrs=[mr(3, sha=head3) | other])
                self.wait(pr="5", env=WAIT0)
                self.assertEqual(self.remote_parents(f"b5-{name}"), [head5, self.tip])
                self.assertEqual(self.remote_parents("b3"), [self.git("rev-parse", "b3~1")])

    def test_walks_from_a_draft_behind_beta_to_ready_to_try(self):
        head = self.branch("b1")
        before = self.git("rev-parse", "HEAD")
        self.state(mr=mr(draft=True, title="Draft: Search", sha=head, merge_when_pipeline_succeeds=False,
                         head_pipeline=pipeline("success", head)),
                   behind=[head], tip=self.tip, mrs=[],
                   then=[{"sha": "pushed", "head_pipeline": pipeline("running", "pushed")}, {},
                         {"state": "merged"}],
                   notes={"1": [note("06:10", "marked this merge request as **ready**")]},
                   merge_commits=[commit("06:01", 1), commit("06:20", 2)],
                   pipelines=[GN])
        r = self.wait()
        self.assertExit(r, 0)
        self.assertEqual(r.out.splitlines(), [
            "PR #1 is a draft; marking it ready",
            "PR #1 is behind beta; updating and retesting",
            "PR #1: auto-merge on",
            "PR #1 merged 32m after it was ready; updates from beta: 1",
            "PR #1 is ready to try in beta new0000",
        ])
        self.assertEqual(self.remote_parents("b1"), [head, self.tip])
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertOnlyGlab()


class AfterMergeTest(GitLabWaitTest):
    def test_reports_the_time_from_ready_to_merged_and_the_updates(self):
        notes = [note("06:05", "added 1 commit"), note("06:08", "marked this merge request as **ready**", system=False),
                 note("06:10", "marked this merge request as **ready**")]
        self.state(mr=MERGED, notes={"1": notes}, merge_commits=[commit("05:00", 2), commit("06:20", 2), commit("06:30", 2)],
                   pipelines=[GN])
        self.assertExit(self.wait(), 0, "PR #1 merged 32m after it was ready; updates from beta: 2")

    def test_counts_from_the_opening_when_it_never_was_a_draft(self):
        self.state(mr=MERGED, pipelines=[GN])
        self.assertExit(self.wait(), 0, "PR #1 merged 42m after it was ready; updates from beta: 0")

    def test_red_beta(self):
        self.state(mr=MERGED, pipelines=[RN, GO])
        self.assertExit(self.wait(), 3, "beta is red (new0000); PR #1 can't be tried yet")

    def test_beta_red_before_the_merge_isnt_this_ones(self):
        self.state(mr=MERGED, pipelines=[RN, RO])
        self.assertExit(self.wait(), 9, "beta is red (old7777, run 77) and already was before PR #1 merged")

    def test_wait_red_waits_until_beta_is_fixed(self):
        self.state(mr=MERGED, pipelines=[RN, RO], pipelines_then=[[GN, RN, RO]])
        self.assertExit(self.wait("--wait-red"), 0, "is ready to try")

    def test_wait_red_waits_while_a_merge_request_claims_the_fix(self):
        fix = mr(9, description="Scope: beta red at abc after #1\nStatus: started")
        self.state(mr=MERGED, pipelines=[RN, GO], pipelines_then=[[RN, GO], [GN, RN, GO]], mrs=[fix])
        self.assertExit(self.wait("--wait-red"), 0, "is ready to try")

    def test_wait_red_reports_a_red_of_its_own_that_nobody_fixes(self):
        self.state(mr=MERGED, pipelines=[RN, GO], mrs=[])
        self.assertExit(self.wait("--wait-red"), 3, "beta is red")

    def test_a_merge_that_started_no_pipeline_is_ready_after_the_grace_period(self):
        self.state(mr=MERGED, pipelines=[GO])
        self.assertExit(self.wait(), 0, "didn't trigger CI")


if __name__ == "__main__":
    unittest.main()
