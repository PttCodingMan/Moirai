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
| `plyline.riskPath` | `.github/ .gitlab-ci.yml` and test runner configs (`conftest.py`, `pytest.ini`, `jest.config.*`, `vitest.config.*`) | Git pathspecs whose changes need a reason; setting any replaces the defaults |
| `plyline.remote` | `origin` | Where the refs live; `.` keeps everything in this repo, for agents in worktrees of one clone |
| `plyline.turn` | `60` | Seconds a lock may go unrenewed before its holder counts as gone |
| `plyline.every` | `10` | Seconds between looks at a lock someone else holds |
| `plyline.stale` | `3h` | Idle time after which `list` marks a task stalled |
| `plyline.timeout` | `90m` | How long `wait` waits at most |

Durations take `s`, `m` or `h`. Set a value for every repo with `git config --global`.

Checks get `PLYLINE_BASE`, `PLYLINE_BRANCH`, `PLYLINE_BASE_SHA`, `PLYLINE_HEAD_SHA` and `PLYLINE_ROOT`, the agent's worktree. They run in a worktree kept for each integration branch, `<repo>-worktrees/_gate/<base>`, where files git ignores survive between merges, so installed dependencies and build caches are reused. Write checks that install dependencies only when they changed: the lock is held while they run.

With `plyline.remote` set to `.`, git won't move a branch that a worktree has checked out, so keep the integration branch checked out nowhere.

To have CI decide, make a check that pushes the merge to a branch your CI runs on and waits for the result, for example with `gh run watch --exit-status`. Push to a branch: pushes to `refs/plyline/` trigger nothing.

## Reasons and approvals

Before it waits for the lock, `plyline wait` looks at what the task itself changes, the same way the forge-based `wait.py` does:

- Changes to the risky paths, to repo files a check command names (such as `scripts/gate.sh` in `bash scripts/gate.sh`), and test files that lose lines need a reason. The agent writes it with `plyline status --risk "<digest> <reason>"`, where the digest covers exactly those changes; `wait` ends with 11 until it does. Files a script reads without the command naming them aren't found: add them to `plyline.riskPath`.
- A task that removes more tests than it adds, or adds a marker that skips tests or runs only some, needs a person's approval as well; `wait` ends with 10 until then. Run `plyline approve <branch>` at a terminal: it lists the tests lost and asks for a yes. It refuses to run without a terminal, which keeps an agent from approving its own task by accident, though not on purpose.
- The digests leave out what the task merges in from its base, so neither a reason nor an approval has to be given again after the base moves. A further change to those files needs both again.
- The merge commit records the reason, the approval and the checks that ran.

Reverts are checked like any other change; the forge-based exemption for a whole revert needs a production branch, which this flow doesn't have.

## Deliver

When the integration branch is ready to go on, `plyline deliver` lists what it brings since it forked from the remote's default branch: each merge with its title, scope, reason, approval and the checks that ran, marked `[risk]` with the files to read first. A commit that reached the branch without `plyline wait`, such as a direct push, shows as `[without plyline wait]`: no check vouches for it. `--into <branch>` compares with another branch, and `--since <commit>` starts the list after that commit.

Sending it on, such as opening a pull request into `main`, is up to your team's own process.

## Tell your agents

`plyline rules` prints the rules agents follow. Put one line in your global agent instructions, for example in `~/.claude/CLAUDE.md`: "In a repo where `git config plyline.check` is set, run `plyline rules` first and follow them." The rules then match the installed version.

## Commands

```bash
plyline list                                       # who is doing what; stalled tasks; who is merging
plyline start feat/search "Redo search" "search"   # register the task, open its worktree
plyline status "writing tests"                     # in the worktree
plyline wait                                       # in the worktree: merge once the checks pass
plyline drop                                       # in the worktree: give the task up
plyline status --risk "1a2b3c4d why"               # in the worktree: the reason wait asked for
plyline approve feat/search                        # a person, at a terminal: approve lost tests
plyline deliver                                    # what the integration branch brings, to send it on
```

`wait` ends with 0 merged, 2 a check failed, 4 timed out, 5 conflict, 8 plyline couldn't go on, 10 lost tests or new markers without a person's approval, or 11 risky changes without a reason.
