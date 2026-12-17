<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
    <img src="docs/logo-light.svg" width="300" alt="Plyline logo: three threads spiral inward along a tilted disk and wind onto a ball of yarn at its center">
  </picture>
</p>

# Plyline

A collaboration flow for several AI agents developing in the same repo at once.

- **Agents don't block each other or wait for you.** Each agent opens its own PR, and once CI passes, the PR merges into `beta` by itself. Nobody waits for a review PR by PR. Only a PR that removes more tests than it adds, or skips some, waits for your approval first.
- **Everything meets on `beta`.** Every change is tested together with what's already there, so `beta` always holds all the agents' work combined.
- **You review once, not once per PR.** With eight features in flight, the usual way is eight PR reviews plus one more check after they are combined. Here you try and review one version of `beta`, already merged and passing CI, and promote that exact commit to `main`.

There is no service to install or deploy. Plyline uses GitHub's own branch rules and auto-merge, plus eight Python scripts and a rules file that live in your repo. Most of it also runs on GitLab; see [Supported platforms](#supported-platforms).

## Why

Two PRs can each be green and still break when combined. Without Plyline both merge, and every agent after that builds on a broken `main`. With Plyline the second PR is retested on top of the first before it merges:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/compare-dark.svg">
    <img src="docs/compare-light.svg" width="1000" alt="Without Plyline: PR A renames f to g, PR B still calls f, both are green and both merge into main; main breaks, every agent builds on it, and nobody owns the fix. With Plyline: A merges into beta, B falls behind, wait.py updates and retests it, it turns red, B's agent fixes it, and a person promotes a tried version of beta to main">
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
    <source media="(prefers-color-scheme: dark)" srcset="docs/reviews-dark.svg">
    <img src="docs/reviews-light.svg" width="1000" alt="Review rounds before a version reaches main, for 1 to 5 features developed at once. Without Plyline: 1, 3, 4, 5 and 6. With Plyline: 1 each time. With one feature at a time there is no difference">
  </picture>
</p>

With one feature at a time there is nothing to combine, so Plyline saves no review and you don't need it. Fewer rounds still leave the same amount of code to read; see [Limits](#limits).

## Model

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/model-dark.svg">
    <img src="docs/model-light.svg" width="1000" alt="Plyline flow: an agent opens a draft PR before writing code, on a branch from the latest green beta; when done, the waiting PRs are brought up to date with beta one at a time and each merges automatically once CI passes; if beta turns red after a merge, the agent opens a fix PR, reruns the failed jobs once and reverts if they fail again; a person tries it and promotes it to main">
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
| GitLab, Free tier or higher, on gitlab.com or your own instance | All but `watch.py` | Agents tell a person what `watch.py` would. Merge requests from forks don't work there yet. See [On GitLab](docs/gitlab.md) |

Other platforms, such as Azure DevOps and Bitbucket, aren't supported.

## Requirements

- Python 3.9 or later as `python3`. macOS has it once the Command Line Tools are installed, and so do most Linux distributions and GitHub's runners. The scripts use only the standard library
- On Windows, run the scripts from Git Bash. Git Bash needs a `python3` command, and the Python from the Microsoft Store provides one; the python.org installer only provides `python` and `py`. In PowerShell, put `python` in front: `python plyline/wait.py 123`
- [GitHub CLI](https://cli.github.com/) (`gh`), logged in
- An integration branch, `beta` by default. If you don't have one: `git push origin main:beta`
- CI on GitHub Actions that runs on:
  - pull requests to `beta` and `main`
  - pushes to `beta`
- One check that sums up the result, `tests-passed` by default. It passes only when every test passes, and every PR must report it, including PRs that only change docs.

  The job needs `if: always()`. Without it, the job is skipped when a test job fails, GitHub counts a skipped required check as passing, and a red PR can merge. `wait.py` turns auto-merge off when it sees the skip, but GitHub may merge the PR first; `wait.py` then says so and goes on as for any merged PR:

  ```yaml
  tests-passed:
    if: always()
    needs: [test]          # list all your test jobs
    runs-on: ubuntu-latest
    steps:
      - if: contains(needs.*.result, 'failure') || contains(needs.*.result, 'cancelled') || contains(needs.*.result, 'skipped')
        run: exit 1
      # A PR into main must be a version of beta, or a hotfix: gh pr create without --base aims at main, and main asks for no approval
      - if: github.event_name == 'pull_request' && github.base_ref == 'main' && !startsWith(github.head_ref, 'hotfix/')
        run: |
          extra=$(gh api "repos/$GITHUB_REPOSITORY/compare/beta...$HEAD" --jq .ahead_by)
          echo "Commits in this PR that are not on beta: $extra"
          test "$extra" = 0
        env:
          GH_TOKEN: ${{ github.token }}
          HEAD: ${{ github.event.pull_request.head.sha }}
  ```

  The second step keeps a PR that skipped `beta` out of `main`, unless it comes from a `hotfix/` branch (see [Hotfix](#hotfix)); change the two names in it if your branches are called something else. Leave it out when you [run Plyline on a feature branch](docs/feature-branch.md), where `main` keeps its own process. With an [`rc` branch before `main`](docs/rc-branch.md), use the version shown there.

  Optionally, cancel a PR's running tests when a newer push to it makes them moot. Don't cancel runs on `beta`: `start.py` and `wait.py` judge `beta` by its runs, and a cancelled one tells them nothing about its commit. At the top level of the workflow:

  ```yaml
  concurrency:
    group: ${{ github.event_name == 'pull_request' && format('{0}-pr-{1}', github.workflow, github.event.pull_request.number) || github.run_id }}
    cancel-in-progress: ${{ github.event_name == 'pull_request' }}
  ```

> [!IMPORTANT]
> Branch protection uses GitHub rulesets. They are free for public repos; **private repos need GitHub Pro or higher**. Without them a red PR can still merge, and `setup.py` and `wait.py` stop with a message that says the plan is the cause.

## Set up

1. Install the scripts and the rules. In the root of your repo, run:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/plyline-flow/Plyline/main/bin/update.py | python3 -
   ```

   It puts the files of the latest release's `bin/` in a folder of their own, `plyline/`, and adds [`rules.md`](rules.md) at the end of your `AGENTS.md`, or of `CLAUDE.md` if you only have that one. With neither, it creates `AGENTS.md`. The rules sit between `<!-- plyline:start -->` and `<!-- plyline:end -->` lines, which is how an update finds them. It runs no git command, so commit the files yourself. If your branches aren't `beta` and `main`, change them under **Branches** in the rules.
2. Run the setup once in your repo. Check what it will do first, then apply it:

   ```bash
   plyline/setup.py --dry-run
   plyline/setup.py
   ```

`setup.py` protects `beta` and `main`, turns on auto-merge, and makes GitHub delete a PR's branch after it merges. After that **nobody** can push to those two branches directly, you included. Branch deletion is a repo-wide setting: any unprotected long-lived branch that gets merged as the head of a PR is deleted too.

To undo it, delete the rulesets `plyline-base: beta` and `plyline-prod: main` under Settings → Rules → Rulesets, and turn off "Automatically delete head branches" under Settings → General.

To update, put the update through the flow like any other change: start a PR with `plyline/start.py`, run `plyline/update.py` from the root of its worktree, push, and run `plyline/wait.py`. `update.py` makes `plyline/` hold exactly the files of the latest release, or of the one you name with `--version 0.5.0`. It adds new files, replaces changed ones, deletes those the release no longer has, and lists what it added and deleted, so keep your own files out of `plyline/`. It also replaces the rules between the two lines with the release's `rules.md`. The rest of the file stays as it is, and so do the values you set under **Branches**. Rulesets made by an older `setup.py` keep working, so there is no need to run it again. `start.py` run with no arguments checks the latest [release](https://github.com/plyline-flow/Plyline/releases) and prints a line such as `Plyline: 0.1.0 -> 0.2.0 available` with the update command when your copy is older. The check gives up after 5 seconds and says nothing when GitHub can't be reached. The version is `VERSION` in `bin/plyline.py`; when a commit that raises it reaches `main`, a workflow publishes it as a release.

If you copied Plyline into `scripts/` by hand, as releases up to 0.4.0 said to, run the `curl` command from step 1 in the worktree instead. It moves Plyline to `plyline/`, deleting from `scripts/` only the files of the release installed there. It also changes `scripts/watch.py` to `plyline/watch.py` in your workflows, lists any other line that still names a moved script for you to fix, and puts the "Plyline flow" section you pasted earlier between the two lines.

Optionally, have GitHub tell a person when `beta` stays red for over an hour with no fix PR, or a PR stalls; see [Watch workflow](docs/watch.md).

### Other setups

- [Merge queue](docs/merge-queue.md): GitHub's merge queue takes PRs into `beta` in place of `wait.py`'s updates, several PRs at a time.
- [On a feature branch](docs/feature-branch.md): Plyline runs inside one feature branch, and `main` keeps its own process.
- [With an rc branch before main](docs/rc-branch.md): people make the last step into `main` themselves.
- [On GitLab](docs/gitlab.md): what you need in place of `gh` and GitHub Actions, and where the scripts work differently.
- [Updating from Moirai or the bash scripts](docs/upgrading.md).

## Usage

### Agents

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

Before it marks the PR ready, `wait.py` checks what the PR does to CI files, scripts and tests, because a PR runs the CI files and tests it brings. A change under `RISK_PATHS`, or a test file that lost lines, needs a reason on the PR's `Risk:` line (exit code 11). A PR that removes more tests than it adds, or skips some, needs a person's approval (exit code 10). See [How wait.py checks CI files and tests](docs/checks.md).

Once the PR merges, `wait.py` prints how long it took from ready to merged and how many times the branch was updated from `beta`. If those numbers keep growing, merging one PR at a time has become the bottleneck, and the [merge queue](docs/merge-queue.md) removes it. Its exit code tells you what happened:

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

Someone without write access to the repo works from a fork; see [Contributions from forks](docs/forks.md).

### People

Try a version of `beta`. If it passes, promote that commit:

```bash
plyline/promote.py <commit>
```

You can also ask an agent to do it. The rules have it show you the list of changes first and wait for your yes, which counts for that one commit. This is a rule the agent follows, not a lock: `promote.py` can't tell who typed the `y`.

If `main` has commits that didn't come from `beta`, such as a PR opened straight into `main`, `promote.py` lists them above the changes. Nobody tried them together with this version. Bring them into `beta` with a PR and try that version instead, or go on if you know they are fine.

Changes that reach `beta` while you are trying it stay out. `beta` is promoted as a whole and you can't pick items out of it, so if one item fails, wait until it is fixed or reverted and try the newer version.

When an agent tells you its PR waits for your approval, read the tests it removes and the markers it adds, then post the comment `wait.py` printed, such as `gh pr comment 123 --body "plyline-approved 1a2b3c4d"` (on GitLab `glab mr note 123 -m "plyline-approved 1a2b3c4d"`), and have the agent run `wait.py` again.

`promote.py` lists each merged PR by its number and title, marks the changes to read first and lists the files under them, with the reason from the PR's `Risk:` line and the names of the tests it removed. These are changes under `.github/`, `plyline/` and `.gitlab-ci.yml`, tests that lost lines, and markers that skip tests or run only some: a PR is tested with the CI files and tests it brings, so an agent can turn its own PR green by changing them. New tests aren't marked, and a changed line, such as a new import or another expected value, doesn't count as lost. So a test rewritten into a similar test isn't marked.

To mark other paths, set `RISK_PATHS`, and put the same value in the rules under **Risky paths** so that `wait.py` asks for a reason on the same changes. Tests that lost lines are marked either way:

```bash
RISK_PATHS='.github/ bin/ *.sql' plyline/promote.py <commit>
```

```
Changes going into main:
  a1b2c3d #12 Change a script  [risk]
      Risk: the deploy step needs the new tag
      bin/s
  b2c3d4e #13 Redo the search  [risk]
      Risk: the old ranking tests covered the removed ranking
      test/test_search.py (test lines removed: 12; tests removed: test_rank_by_date)
  d4e5f6a #14 Change the docs
```

### Hotfix

When `main` breaks while `beta` holds changes nobody has tried yet, promoting `beta` would bring those changes along with the fix. A hotfix goes into `main` on its own and comes back into `beta` afterwards. When `beta` has nothing untried, fix it the usual way and promote.
See [Hotfix](docs/hotfix.md) for the commands and `hotfix.py`'s exit codes.

## Settings

Set with environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `BASE` | `beta` | Integration branch |
| `PROD` | `main` | Production branch |
| `STALE_H` | `3` | Hours without activity before a PR is marked stalled |
| `CHECK` | `tests-passed` | The required check |
| `WORKFLOW` | `ci.yml` | Workflow `start.py`, `wait.py` and `watch.py` read to judge `beta` |
| `FORGE` | from origin's host | `github` or `gitlab`. Set it to `gitlab` for a GitLab whose host name doesn't contain `gitlab` |
| `FROM_TIP` | unset | `1` makes `start.py` branch from the tip of `beta` even when it is red, for a fix PR |
| `HOTFIX` | unset | `1` makes `start.py` branch from `PROD` and open the draft PR into it, for a [hotfix](#hotfix) |
| `RISK_PATHS` | `.github/ plyline/ .gitlab-ci.yml` | Git pathspecs separated by spaces, such as `'.github/ bin/ *.sql'`. `wait.py` stops a PR that changes them until its `Risk:` line says why, and `promote.py` and `hotfix.py` mark those changes |
| `WAIT_MIN` | `90` | Minutes `wait.py` and `hotfix.py` wait at most |
| `EVERY` | `30` | Seconds between the checks of `wait.py` and `hotfix.py`, and between the merge tries of `promote.py` and `hotfix.py` on GitLab |
| `GRACE_MIN` | `5` | Minutes `wait.py` gives `beta`'s CI to start after a merge; with no run by then, the change counts as one that triggered no CI |
| `TURN_MIN` | `30` | Minutes a PR may keep the others waiting while it is tested. Set it above the time your CI takes |

## Design choices

Why Plyline works the way it does, from opening the PR before writing code to which checks wait for a person: see [Design choices](docs/design.md).

## Limits

- **One review means fewer rounds, not less code.** The combined diff is as long as the separate ones together. What you save is switching between PRs, waiting, and checking again after they are combined. If you read every line, promote more often to keep each version small, and start with the changes `promote.py` marks. If one feature fails, you review a newer version once it is fixed or reverted.
- **Agents using your account can still touch `main`.** GitHub only checks the account. The CI step that refuses PRs from outside `beta` stops mistakes, not an agent that changes the step in the same PR or names its branch `hotfix/`. To really block them, give agents their own account or a GitHub App with write access but not admin, and add a ruleset on `main` with "Restrict updates" that only you can bypass. Their own account alone isn't enough, because `main` asks for no approval.
- **The checks work only while `wait.py` runs.** It looks at a new head every `EVERY` seconds. On GitHub, a push merges unchecked if its CI passes before the next look; GitLab turns auto-merge off by itself when the branch moves. If `wait.py` is killed instead of ending, auto-merge stays on. A PR merged by hand skips the check altogether.
- **Anyone who can write to the repo can approve.** Agents that use your account can post the comment too; the rules forbid it, but nothing stops them. And an agent writes its own Risk line: the reason is only as honest as the agent.
- **Most weakened tests are only recorded.** A PR that adds as many tests as it removes, but deletes someone else's test or replaces one with a hollow one, needs only a Risk line; you see it at promotion, with the names and the reason. Weakened assertions and CI edits aren't blocked either. Rows of a parametrized test aren't counted, only the test that holds them, and test files in languages `wait.py` doesn't read only go on record.
- **Test settings outside `RISK_PATHS` aren't checked**, such as `conftest.py`, `package.json` or a `Makefile`. Add such files to `RISK_PATHS`.
- **Some reverts need a Risk line or an approval too.** A revert goes through on its own only when it takes back the whole PR and no later PR changed any of that PR's files. A partial revert, a revert after later PRs built on the same files, or one of a PR rebased onto `beta` instead of merged with a merge commit, is checked like any other PR.
- **Problems without tests go unnoticed.** When another agent breaks your feature, only a test catches it, so every feature ships with tests.
- **Numbered files such as database migrations collide.** Give such tasks to one agent at a time.
- **One account runs about 10 agents at the default `EVERY`.** GitHub allows each account 5,000 REST API calls an hour, and each `wait.py` makes 3 or 4 calls per check, about 480 an hour at 30 seconds. Past the limit GitHub refuses calls and `wait.py` stops with an error. For more agents on one account, set `EVERY` to about 4 seconds per agent, such as `80` for 20.

## Status

Early. The scripts are tested with a fake `gh` and a local git repo. CI runs the tests on Ubuntu with Python 3.9, the oldest version supported, and on Windows under Git Bash. The whole flow has also run on this repo: rulesets, PRs, automatic updates and merges, closing PRs, and promotion to `main`. The merge queue mode has run on a public test repo owned by an organization: queueing, failures and conflicts in the queue, and several PRs merged together. The checks on CI files, scripts and tests have run there too: a PR stopped with 11, then merged through the queue once its Risk line gave the reason, which `promote.py` showed under it; a PR that removed a test stopped with 10 after its Risk line; a PR approved with a comment merged; whole reverts went through on their own; and auto-merge went off when `wait.py` timed out on a PR into `main`, which has no queue.

The GitLab support is tested with a fake `glab` and against GitLab CE 18.5 in Docker; see [On GitLab](docs/gitlab.md#how-it-is-tested).

To try the flow with a few agents, use [`playground/`](playground/).

```bash
python3 -m unittest discover -s test         # script tests; need git, don't touch GitHub
python3 -m unittest discover -s playground   # playground tests
```