## Moirai flow (draft PR first, one merge at a time)

Several agents work on this repo at once. `beta` is the integration branch; `main` is what users get.

**Start**

- Run `scripts/start.sh` with no arguments. If an open PR covers the same feature, pick another task. Sharing a file is fine.
- Check your own open PRs and the latest `beta` run (`gh run list --branch beta --event push --limit 1`). A red PR of yours comes before new work. If `beta` is red and no open PR fixes it, fixing it is your next task.
- Work in your own worktree. Run `scripts/start.sh <branch> "<title>" "<scope>"` before writing code: it branches from `beta` and opens a draft PR. If it says the limit is reached, don't start.

**Work**

- Push often. If the scope changes, edit the `Scope:` line in the PR body.
- Every feature ships with tests, including one that walks through it as a user would. They are the only thing that tells other agents they broke it.
- If you stop, close the PR and say why.

**Merge**

- When done and tested, run `gh pr ready && gh pr merge --auto --merge`, then `scripts/wait.sh <PR>` in the background. Don't ask for confirmation.
- Act on its exit code:
  - 0: tell the person who gave you the task what to try and which `beta` version has it. Say it once per task, after its last PR.
  - 2 (PR is red): fix, push, wait again.
  - 3 (`beta` is red): rerun the failed jobs once. If they pass, the test is flaky: fix the test in its own PR. If they fail again, fix or revert through a PR.
  - 5 (conflict): merge `origin/beta`, resolve, rerun the tests, push, wait again.
  - 6 (still a draft): run `gh pr ready`, wait again.
  - 1 or 4: tell the person who gave you the task.
- To redo a reverted change, first revert the revert, then add the fix. Merging the old branch again does nothing.

**Never**

- Never push to `beta` or `main`.
- Never run `scripts/promote.sh`, and never open or merge a PR into `main`. A person does that after trying `beta`.
