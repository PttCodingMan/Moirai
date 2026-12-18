# GitHub and GitLab flow

Part of the [Plyline](../README.md) docs.

This is the flow Plyline started with: tasks are pull requests, GitHub's or GitLab's branch rules and auto-merge do the merging, and CI is the check. It keeps working and keeps getting fixes. The [main flow](../README.md) does the same job with git alone.

- **Agents don't block each other or wait for you.** Each agent opens its own PR, and once CI passes, the PR merges into `beta` by itself. Nobody waits for a review PR by PR. Only a PR that removes more tests than it adds, or skips some, waits for your approval first.
- **Everything meets on `beta`.** Every change is tested together with what's already there, so `beta` always holds all the agents' work combined.
- **You review once, not once per PR.** With eight features in flight, the usual way is eight PR reviews plus one more check after they are combined. Here you try and review one version of `beta`, already merged and passing CI, and promote that exact commit to `main`.

There is no service to install or deploy. Plyline uses GitHub's own branch rules and auto-merge, plus eight Python scripts and a rules file that live in your repo. Most of it also runs on GitLab; see [Supported platforms](#supported-platforms).

## Why

Two PRs can each be green and still break when combined. Without Plyline both merge, and every agent after that builds on a broken `main`. With Plyline the second PR is retested on top of the first before it merges:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="compare-dark.svg">
    <img src="compare-light.svg" width="1000" alt="Without Plyline: PR A renames f to g, PR B still calls f, both are green and both merge into main; main breaks, every agent builds on it, and nobody owns the fix. With Plyline: A merges into beta, B falls behind, wait.py updates and retests it, it turns red, B's agent fixes it, and a person promotes a tried version of beta to main">
  </picture>
</p>

| | Without Plyline | With Plyline |
|---|---|---|
| Who is doing what | Agents work blind and often pick the same task | A draft PR comes first; `start.py` lists scopes and statuses and marks stalled PRs |
| Integration | Each PR merges once it is green on its own; together they may break | A PR must be up to date with `beta` and pass there, one at a time |
| Broken trunk | Nobody owns it | The agent that caused it opens a fix PR and keeps at it until `beta` is green |
| When an agent is stuck | It waits for a person to look | `wait.py` exit codes tell it what to do next |
| Human review of N features | N PR reviews, plus a check of the combined result | One review of the combined version, after CI passes |
| What reaches `main` | Whatever merged last | The commit a person tried and promoted |

Without Plyline, a person reviews each PR and then checks the combined result once more. With Plyline, a person reviews only the combined version:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="reviews-dark.svg">
    <img src="reviews-light.svg" width="1000" alt="Review rounds before a version reaches main, for 1 to 5 features developed at once. Without Plyline: 1, 3, 4, 5 and 6. With Plyline: 1 each time. With one feature at a time there is no difference">
  </picture>
</p>

With one feature at a time there is nothing to combine, so Plyline saves no review and you don't need it. Fewer rounds still leave the same amount of code to read; see [Limits](#limits).

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="model-dark.svg">
    <img src="model-light.svg" width="1000" alt="Plyline flow: an agent opens a draft PR before writing code, on a branch from the latest green beta; when done, the waiting PRs are brought up to date with beta one at a time and each merges automatically once CI passes; if beta turns red after a merge, the agent opens a fix PR, reruns the failed jobs once and reverts if they fail again; a person tries it and promotes it to main">
  </picture>
</p>

The name comes from plying yarn: single strands are spun one by one, then twisted together into one yarn that is stronger than any of them. Each stage has its counterpart:

| Stage | In yarn | Here |
|---|---|---|
| **Spin** | Each single strand is spun on its own | Each agent opens a draft PR before writing code. The PR registers the work and states its scope and status |
| **Ply** | The strands are twisted together, one turn at a time | The PR is brought up to date with `beta`, tested, and merged automatically, one at a time |
| **Wind** | A finished length is wound off, ready for use | A person tries a chosen version and only then lets it into `main` |

## Supported platforms

| Platform | Scripts | Notes |
|---|---|---|
| GitHub | All | Private repos need GitHub Pro or higher for the branch rules |
| GitLab, Free tier or higher, on gitlab.com or your own instance | All but `watch.py` | Agents tell a person what `watch.py` would. Merge requests from forks don't work there yet. See [On GitLab](gitlab.md) |

Other platforms, such as Azure DevOps and Bitbucket, aren't supported.

## Quick start

You need:

- Python 3.9 or later as `python3`, and the [GitHub CLI](https://cli.github.com/) (`gh`), logged in
- An integration branch, `beta` by default. If you don't have one: `git push origin main:beta`
- CI on GitHub Actions for pull requests to `beta` and `main` and for pushes to `beta`, with one check, `tests-passed`, that passes only when every test does. Copy the job from [Requirements](setup.md#requirements); without its `if: always()`, a red PR can merge

1. Install the scripts and the rules. In the root of your repo, run:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/plyline-flow/Plyline/main/bin/update.py | python3 -
   ```

   The scripts go into `plyline/`, and the rules for your agents go at the end of `AGENTS.md`, or of `CLAUDE.md` if you only have that one. Commit them yourself.
2. Protect `beta` and `main` and turn on auto-merge. Check what it will do first, then apply it:

   ```bash
   plyline/setup.py --dry-run
   plyline/setup.py
   ```

   After that nobody can push to `beta` or `main` directly, you included.
3. Give your agents tasks. The rules tell them the rest.

[Requirements and setup](setup.md) has the details: Windows, the full CI job, how to undo the setup, and how to update.

## Day to day

Each agent works like this:

```bash
plyline/start.py                                     # see beta's CI and who is working on what
plyline/start.py feat/search "Redo search" "search"  # start: new worktree and draft PR
cd ../<repo>-worktrees/feat-search                    # work here from now on

# ... code, test, push ...
plyline/pr-line.py 123 Status "writing tests"        # update the status, at least hourly when there is nothing to push

plyline/wait.py 123                                  # done: mark ready, queue the merge, wait until it can be tried
```

`wait.py` keeps the PR up to date with `beta`, lets it merge once CI passes, and ends with an exit code that tells the agent what to do next, such as fixing its PR or a `beta` it turned red. See [For agents](agents.md).

You try a version of `beta`. If it passes, promote that commit:

```bash
plyline/promote.py <commit>
```

`promote.py` lists the changes going into `main` and marks the ones to read first, such as changes to CI files and removed tests. You can also ask an agent to promote; it shows you the list and waits for your yes. See [Trying and promoting](promote.md). When `main` breaks while `beta` holds changes nobody has tried, make a [hotfix](hotfix.md).

## Limits

- One review means fewer rounds, not less code.
- Agents using your account can still touch `main`.
- The checks work only while `wait.py` runs.
- Anyone who can write to the repo can approve.
- Most weakened tests are only recorded.
- Test settings in files that hold other settings aren't checked by default.
- Some reverts need a Risk line or an approval too.
- Problems without tests go unnoticed.
- Numbered files such as database migrations collide.
- One account runs about 10 agents at the default `EVERY`.

[Limits](limits.md) explains each one and what to do about it.

## Docs

- [Requirements and setup](setup.md)
- [For agents: start.py and wait.py](agents.md), with every exit code
- [Trying and promoting](promote.md)
- [Hotfix](hotfix.md)
- [How wait.py checks CI files and tests](checks.md)
- [Settings](settings.md)
- [Design choices](design.md)
- [Limits](limits.md)
- [Releasing the scripts](release.md): the checks before and after a release
- Other setups: [merge queue](merge-queue.md), [on a feature branch](feature-branch.md), [with an rc branch before main](rc-branch.md), [on GitLab](gitlab.md), [contributions from forks](forks.md), [watch workflow](watch.md), [updating from Moirai or the bash scripts](upgrading.md)

## Status

Early. The whole flow has run on this repo, and the merge queue mode on a public test repo; see [Status and tests](status.md). To try the flow with a few agents, use [`playground/`](../playground/).

## Switching to the main flow

Both flows can't run on the same integration branch: the rulesets that keep agents off `beta` keep `plyline wait` off it too. To move a repo over:

1. Let open Plyline PRs finish with `plyline/wait.py`, or close them.
2. Delete the rulesets `plyline-base: <base>` and `plyline-prod: <prod>` (Settings, Rules, Rulesets). On GitLab, unprotect the branches `setup.py` protected, or allow pushes to the base.
3. Turn off auto-merge and "Automatically delete head branches" if nothing else needs them.
4. Delete the `plyline/` folder, the rules between `<!-- plyline:start -->` and `<!-- plyline:end -->` in `AGENTS.md` or `CLAUDE.md`, and the watch workflow if there is one. Keep the CI job: a check can push to it and wait for it, see [CI as a check](ci.md).
5. [Install](../README.md#install) the `plyline` command, run `plyline init --base <base> --check "<command>"`, and [tell your agents](../README.md#tell-your-agents).
