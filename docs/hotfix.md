# Hotfix

Part of the [GitHub and GitLab flow](forge.md) docs.

When `main` breaks while `beta` holds changes nobody has tried yet, promoting `beta` would bring those changes along with the fix. A hotfix goes into `main` on its own and comes back into `beta` afterwards. When `beta` has nothing untried, fix it the usual way and promote.

```bash
HOTFIX=1 plyline/start.py hotfix/crash "Fix the crash" "login crash"   # branched from main, draft PR into main
cd ../<repo>-worktrees/hotfix-crash

# ... code, test, push ...
plyline/hotfix.py 123     # lists the changes, asks, and merges after a y
plyline/wait.py 124       # the PR hotfix.py opened, which brings main into beta
```

`hotfix.py` asks before it merges, as `promote.py` does, and marks the files to read first in its list in the same way, and the rules have an agent show you the list and wait for your yes. It merges only the commit it listed. If the branch changes after the yes or the PR turns red, it turns auto-merge off and stops, and the next attempt needs another yes. Once the PR merges, it pushes `main` to a `sync/<commit>` branch and opens a PR from it into `beta`. If that PR never merges, `promote.py` lists the hotfix among the commits `main` has but the version lacks.

With an [`rc` branch](rc-branch.md), the hotfix goes into `rc`, the branch set as `PROD`, and reaches `main` with the next PR from `rc`.

| Exit code | Meaning | Next |
|---|---|---|
| 0 | In `main`; the PR into `beta` is open | Run `wait.py` on the PR it names |
| 1 | Not merged: no `y`, not a PR from `hotfix/` into `main`, closed, or changed after the `y` | Tell the person who gave you the task |
| 2 | PR is red | Fix, push, and run `hotfix.py` again; it asks again |
| 4 | Timed out | Tell the person who gave you the task |
| 8 | `hotfix.py` failed, for example GitHub unreachable | Run it again; if it's still 8, tell the person who gave you the task |
