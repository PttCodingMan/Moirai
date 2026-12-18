## Plyline: one merge at a time

Several agents work in this repo at once. Each task is a branch. `plyline wait` merges a task into its integration branch, one task at a time. It first merges the task with the latest integration branch and runs the checks on that merge, and the integration branch moves only if they pass. `plyline list` shows each task's integration branch after the `->`.

The person who set this up chose the checks. Plyline runs on your machine and can't stop you from going around it, so the person relies on you to follow these rules.

**Start**

- Run `plyline list`. If a task covers the same feature, pick another task. If that feature is the task you were given, tell the person who gave it to you. A task marked `[stalled ...]` is still taken: never take it over.
- If the person still has to confirm what to build, wait for their answer before you start. Other agents read your scope to see what you took.
- Run `plyline start <branch> "<title>" "<scope>"` before writing code, and work only in the worktree it prints.

**Work**

- Commit and push each time a step works.
- Run `plyline status "<what you are doing>"` when your status changes, and at least once an hour while you have nothing to push. A task idle for 3 hours shows as stalled.
- Every feature ships with tests, including one that walks through it as a user would. A failing test is the only way another agent learns it broke your feature.
- If you stop working on a task, run `plyline drop` in its worktree, then remove the worktree from outside it: `git worktree remove <worktree>`.

**Merge**

- When the task is done and tested, run `plyline wait` in its worktree, in the background if you can. It pushes what you committed, waits its turn, merges and checks. Act on its exit code:
  - 0: merged. Tell the person who gave you the task what to try. Then remove the worktree from outside it: `git worktree remove <worktree>`, and `git branch -D <branch>` if the branch is still there.
  - 2: a check failed on the merge; plyline printed the check, the end of its output and the path of the full log. If the failure comes from a task that merged before yours, first merge the integration branch into yours: `git pull --no-rebase origin <integration branch>`, or `git merge <integration branch>` when `git config plyline.remote` is `.`. Fix it, test, commit, push, and run `plyline wait` again.
  - 5: your branch conflicts with the integration branch. Merge it into yours as above, resolve, test, commit, push, and run `plyline wait` again.
  - 4: it timed out waiting for its turn. Tell the person who gave you the task.
  - 8: plyline couldn't go on, and the message says why. Fix what it names if it is yours to fix, such as commits on the remote branch your worktree lacks, then run `plyline wait` again. Otherwise run it once more, and if it ends with 8 again, tell the person who gave you the task and include the output.
- To change something after your task merged, start a new task.

**Never**

- Never push to the integration branch or merge into it other than through `plyline wait`.
- Never change the `plyline.*` settings, or the check commands they name, to get a task through.
- Never touch another task's branch, its record under `refs/plyline/`, or a lock.
