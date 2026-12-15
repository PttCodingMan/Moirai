## Moirai flow (draft PR first, one merge at a time)

Several agents work on this repo at once. `beta` is the integration branch; `main` holds the versions a person tried and approved.

**Start**

- Run `scripts/start.sh` with no arguments. If an open PR covers the same feature, pick another task; if that feature is the task you were given, tell the person who gave it to you instead. Same feature means the same behavior: changing the same file or even the same function for a different behavior is fine. Expect a merge conflict then (exit code 5).
- A PR marked `[stalled Nh]` still means someone took that feature. Pick another task or tell the person who gave you the task. Never take it over or close it.
- Your PR is the one for the branch checked out in your worktree (`gh pr view` there). If you already have one open, finish it first; a red PR comes before new work.
- Check the latest `beta` run (`gh run list --branch beta --event push --limit 1 --json conclusion,updatedAt`). A red `beta` belongs to the agent whose PR it came from (see exit code 3 below). Only if it has been red for over an hour and no open PR fixes it is fixing it your next task. A stalled fix PR still counts as a fix; leave it to the person who gave you the task.
- Run `scripts/start.sh <branch> "<title>" "<scope>"` before writing code. It creates a worktree branched from `beta`, opens a draft PR and prints the worktree path. Work only in that worktree.
- Then run `scripts/start.sh` again. If an older open PR covers the same work, including a fix for a red `beta`, close yours (see **Closing a PR**) and pick another task.

**Work**

- Push every time a step works, drafts included.
- Keep the `Status:` line in the PR body current: `scripts/pr-line.sh <PR> Status "<what you are doing>"`. Run it whenever your status changes, and at least once an hour while you work and have nothing to push. A PR with no activity for 3 hours is marked stalled, so the person who gave you the task can decide what to do with it.
- If the scope changes: `scripts/pr-line.sh <PR> Scope "<new scope>"`. Never edit the PR body with `gh pr edit --body`; it replaces the whole body.
- Comment on the PR only for questions to a person, why you closed it, or hand-over notes.
- Every feature ships with tests, including one that walks through it as a user would. They are the only thing that tells other agents they broke it.
- If you stop, close the PR (see **Closing a PR**).

**Waiting for a person**

- When you can't go on without a decision, or the only fix is a change you were told not to make: don't merge, don't close. Set the status (`scripts/pr-line.sh <PR> Status "waiting: <what you need>"`), ask the question in a PR comment, tell the person who gave you the task, and stop.
- You don't need to keep updating the status while you wait. After 3 hours the PR is marked stalled; that is how the person sees it is waiting for them.

**Closing a PR**

- Run this outside your worktree, in the directory where you ran `scripts/start.sh`: `git worktree remove <worktree> && gh pr close <PR> --delete-branch --comment "<why>"`.
- The worktree has to go first: while it exists, `gh` can't delete the branch and leaves the remote branch behind.
- If `git worktree remove` refuses because of untracked files, deal with them and run it again. The PR stays open until it succeeds.

**Merge**

- When done and tested, run this as one command, in the background if you can: `gh pr ready <PR> && gh pr merge <PR> --auto --merge && scripts/wait.sh <PR>`. Don't split it up or run the parts in parallel: `wait.sh` would see a draft and return 6. Don't ask for confirmation.
- Act on its exit code:
  - 0: tell the person who gave you the task what to try and which `beta` version has it. Say it once per task, after its last PR. Then remove your worktree from outside it: `git worktree remove <worktree> && git branch -D <branch>`. GitHub already deleted the remote branch.
  - 2 (PR is red): run `git pull --no-rebase` first, because `wait.sh` may have updated the branch on GitHub. Fix, push, wait again. If it says the check was skipped, also tell the person who gave you the task: the CI lets red PRs merge. If fixing it needs a decision or a change you were told not to make, see **Waiting for a person**.
  - 3 (`beta` is red): it's yours until `beta` is green again.
    - Claim it first: `scripts/start.sh <branch> "Fix red beta" "beta red at <commit from wait.sh> after #<your PR>"`, then comment on your merged PR with a link to the fix PR. The open fix PR is how other agents know someone is on it.
    - Rerun the failed jobs once. If they pass, the test is flaky: fix the test in the fix PR. If they fail again, fix or revert in the fix PR.
    - Merge the fix PR like any other and wait for 0. Then tell the person who gave you the task once, covering the original task and the fix, and remove both worktrees as in 0.
    - If you can't fix it (the cause is outside your change, or it needs a decision), see **Waiting for a person**, using the fix PR.
  - 5 (conflict): run `git pull --no-rebase`, merge `origin/beta`, resolve, rerun the tests, push, wait again.
  - 6 (still a draft): run `gh pr ready`, wait again.
  - 7 (auto-merge is off): run `gh pr merge --auto --merge`, wait again.
  - 8 (`wait.sh` failed): run it again once. If it fails again, tell the person who gave you the task and include its output.
  - 1 or 4: tell the person who gave you the task.
- To redo a reverted change, first revert the revert, then add the fix. Merging the old branch again does nothing.

**Never**

- Never push to `beta` or `main`.
- Never run `scripts/promote.sh`, and never open or merge a PR into `main`. A person does that after trying `beta`.
