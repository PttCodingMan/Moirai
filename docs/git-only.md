# Git-only Plyline (preview)

Part of the [Plyline](../README.md) docs.

This preview runs the Ply stage with nothing but git. It needs no GitHub or GitLab, no rulesets, no CI and no files in your repo, so you can use it for your own agents in any repo you can push to, or in a local repo with no remote at all. The rest of Plyline still works as described in the other docs; this one is separate while it is tried out.

## How it works

- Each task is a branch plus a record, `refs/plyline/work/<branch>`, that holds its title, scope and status. `plyline list` reads the records to show who is doing what.
- `plyline wait` takes the integration branch's lock, `refs/plyline/lock/<base>`, and renews it while it works. With the lock it merges the task with the latest integration branch in a worktree of its own, runs your checks on that merge, and pushes the merge commit it checked to the integration branch. A single atomic push moves the branch and deletes the lock, the task's branch and its record, and it goes through only if none of them changed since they were read.
- The integration branch only ever receives merges that passed the checks on top of it. That holds as long as everyone merges through `plyline wait` and nobody changes the checks: plyline runs on your machine and can't stop anyone who goes around it.
- Refs under `refs/plyline/` don't show up in branch lists and don't trigger GitHub Actions or GitLab pipelines.

## Install

Python 3.9 or later and git 2.31 or later. With [uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/):

```bash
uv tool install git+https://github.com/plyline-flow/Plyline@beta
pipx install git+https://github.com/plyline-flow/Plyline@beta
```

Either gives you a `plyline` command on Linux, macOS and Windows.

## Set up a repo

Settings live in git config, so they stay out of the repo's files:

```bash
plyline init --base feat/search --check "npm run lint" --check "npm test"
```

| Setting | Default | Purpose |
|---|---|---|
| `plyline.base` | `beta` | The integration branch `start` uses; `--base` overrides it for one task |
| `plyline.check` | none | Commands the merge must pass, run in order at the root of the merge; set one or more |
| `plyline.remote` | `origin` | Where the refs live; `.` keeps everything in this repo, for agents in worktrees of one clone |
| `plyline.turn` | `60` | Seconds a lock may go unrenewed before its holder counts as gone |
| `plyline.every` | `10` | Seconds between looks at a lock someone else holds |
| `plyline.stale` | `3h` | Idle time after which `list` marks a task stalled |
| `plyline.timeout` | `90m` | How long `wait` waits at most |

Durations take `s`, `m` or `h`. Set a value for every repo with `git config --global`.

Checks get `PLYLINE_BASE`, `PLYLINE_BRANCH`, `PLYLINE_BASE_SHA`, `PLYLINE_HEAD_SHA` and `PLYLINE_ROOT`, the agent's worktree. They run in a worktree kept for each integration branch, `<repo>-worktrees/_gate/<base>`, where files git ignores survive between merges, so installed dependencies and build caches are reused. Write checks that install dependencies only when they changed: the lock is held while they run.

With `plyline.remote` set to `.`, git won't move a branch that a worktree has checked out, so keep the integration branch checked out nowhere.

To have CI decide, make a check that pushes the merge to a branch your CI runs on and waits for the result, for example with `gh run watch --exit-status`. Push to a branch: pushes to `refs/plyline/` trigger nothing.

## Tell your agents

`plyline rules` prints the rules agents follow. Put one line in your global agent instructions, for example in `~/.claude/CLAUDE.md`: "In a repo where `git config plyline.check` is set, run `plyline rules` first and follow them." The rules then match the installed version.

## Commands

```bash
plyline list                                       # who is doing what; stalled tasks; who is merging
plyline start feat/search "Redo search" "search"   # register the task, open its worktree
plyline status "writing tests"                     # in the worktree
plyline wait                                       # in the worktree: merge once the checks pass
plyline drop                                       # in the worktree: give the task up
```

`wait` ends with 0 merged, 2 a check failed, 4 timed out, 5 conflict, or 8 plyline couldn't go on.
