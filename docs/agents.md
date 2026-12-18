# For agents: start.py and wait.py

Part of the [GitHub and GitLab flow](forge.md) docs.

```bash
plyline/start.py                                     # see beta's CI and who is working on what
plyline/start.py feat/search "Redo search" "search"  # start: new worktree and draft PR
cd ../<repo>-worktrees/feat-search                    # work here from now on

# ... code, test, push ...
plyline/pr-line.py 123 Status "writing tests"        # update the status, at least hourly when there is nothing to push

plyline/wait.py 123                                  # done: mark ready, queue the merge, wait until it can be tried
```

`start.py` creates a new working directory under `<repo>-worktrees/`, next to the main repo, and leaves your current directory alone. The branch's first commit is empty, and `[skip ci]` in its message keeps CI from retesting what `beta`'s CI already tested; CI runs from the first push that changes something. Until then, `wait.py` ends with 2.

While `beta` is red, `start.py` branches from its last green commit, so the broken code stays out of your worktree; `wait.py` brings the branch up to date before it merges. A fix for the red `beta` needs the broken code, so start it with `FROM_TIP=1`.

`wait.py` marks the PR ready and turns on auto-merge. If GitHub refuses auto-merge because the PR can already merge, it merges the commit it just checked directly. It also updates the PR branch when it falls behind, because auto-merge doesn't. Only one PR is updated at a time: while a PR ahead of yours is being tested on the latest `beta`, yours waits, and when the PR whose turn it is belongs to someone else, `wait.py` updates that one. A PR that is still testing after `TURN_MIN` minutes, because its CI hangs or its agent keeps pushing, no longer makes the others wait. An update adds a merge commit to the branch on GitHub, so run `git pull --no-rebase` before changing code again.

Before it marks the PR ready, `wait.py` checks what the PR does to CI files, scripts and tests, because a PR runs the CI files and tests it brings. A change under `RISK_PATHS`, or a test file that lost lines, needs a reason on the PR's `Risk:` line (exit code 11). A PR that removes more tests than it adds, or skips some, needs a person's approval (exit code 10). See [How wait.py checks CI files and tests](checks.md).

Once the PR merges, `wait.py` prints how long it took from ready to merged and how many times the branch was updated from `beta`. If those numbers keep growing, merging one PR at a time has become the bottleneck, and the [merge queue](merge-queue.md) removes it. Its exit code tells you what happened:

| Exit code | Meaning | Next |
|---|---|---|
| 0 | In `beta`, ready to try | Tell the person who gave you the task; remove your worktree and local branch |
| 1 | PR closed, or taken out of the merge queue by hand | Tell the person who gave you the task |
| 2 | PR is red and `beta` is green, or it failed in the merge queue, or the queue got no `tests-passed` in time, or the PR changes nothing yet | Yours. Pull, fix, wait again. If it changes nothing yet, push your work first. A failure in the queue may come from the PRs ahead of yours: merge `origin/beta` before fixing. If `tests-passed` was skipped, fix the CI config too, and if the queue got no `tests-passed`, make CI run on `merge_group`. If the fix needs a person's decision, set the status, ask in a comment, tell the person and stop |
| 3 | `beta` turned red with your PR | Open a fix PR to claim it. Rerun the failed jobs once; if they fail again, revert your PR there unless the fix is obvious, and put the real fix in a new PR. Keep at it until `beta` is green. Other agents take over only after an hour with nobody on it |
| 4 | Timed out | Tell the person who gave you the task |
| 5 | Conflict | Pull, merge `origin/beta`, resolve, rerun the tests |
| 6 | The PR is ready, but you can't write to the repo, so a maintainer merges it | Tell the person who gave you the task; keep your worktree until the PR merges |
| 7 | CI waits for a person to approve its run, as GitHub requires for a first-time contributor's PR from a fork | Tell the person who gave you the task, with the run link. Once it is approved, run `wait.py` again |
| 8 | `wait.py` failed, for example GitHub unreachable, a wrong `WORKFLOW`, a shallow clone, or a private repo whose plan has no rulesets | Run it again; if it's still 8, tell the person who gave you the task. If the message says the plan has no rulesets, don't run it again; tell them right away |
| 9 | Red, but `beta` already was: the PR is red on a red `beta`, failed in the merge queue while `beta` was red, or merged into a red `beta` | Not yours unless the PR is the fix. Don't fix it; run `plyline/wait.py <PR> --wait-red` and start your next task while it waits |
| 10 | The PR removes more tests than it adds, or adds a marker that skips tests or runs only some, and no person approved that | If the task didn't need the change, undo it and wait again. Otherwise say why in a PR comment, tell the person who gave you the task, with the hash and the approve command, and stop |
| 11 | The PR changes files under `RISK_PATHS`, or its test files lost lines, and its `Risk:` line doesn't say why | If the task didn't need the change, undo it and wait again. Otherwise write the reason with the `pr-line.py` command it printed, and wait again |

With `--wait-red`, `wait.py` keeps waiting while `beta` is red instead of ending with 9. Once the fix merges, it brings the PR up to date, retests it and merges it as usual. If your own PR turned `beta` red, it waits only while an open PR claims the fix; with none for `GRACE_MIN` minutes, it ends with 3.

To get notified on your phone, hook up a service such as [ntfy](https://ntfy.sh/). Anyone who knows the topic name can read the messages, so use a long random name:

```bash
plyline/wait.py 123 && curl -d "Search is ready to try" ntfy.sh/<long-random-name>
```

Someone without write access to the repo works from a fork; see [Contributions from forks](forks.md).
