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
| GitLab, Free tier or higher, on gitlab.com or your own instance | All but `watch.py` | Agents tell a person what `watch.py` would. Merge requests from forks don't work there yet. See [On GitLab](#on-gitlab) |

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

  The second step keeps a PR that skipped `beta` out of `main`, unless it comes from a `hotfix/` branch (see [Hotfix](#hotfix)); change the two names in it if your branches are called something else. Leave it out when you [run Plyline on a feature branch](#on-a-feature-branch-optional), where `main` keeps its own process. With an [`rc` branch before `main`](#with-an-rc-branch-before-main-optional), use the version shown there.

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

Plyline was called Moirai up to version 0.3.0. To update from Moirai, delete `scripts/moirai.py`, copy the files in `bin/` and paste `rules.md` over the old "Moirai flow" section as above, then run `scripts/setup.py` once. It renames the rulesets Moirai made, `moirai-base: beta` and `moirai-prod: main` (or `moirai-base` and `moirai-prod` from Moirai's first versions), to the names above. If you use the watch workflow, `watch.py` takes over the issue Moirai opened, if one is open.

If your repo has the older bash scripts (`scripts/*.sh`), delete them, copy the new files from `bin/`, and paste `rules.md` again, because the commands now end in `.py`. If you use the watch workflow below, change `scripts/watch.sh` to `scripts/watch.py` in it.

Optionally, have GitHub tell a person when `beta` stays red for over an hour with no fix PR, or a PR stalls. Copy this workflow to `.github/workflows/watch.yml`:

```yaml
name: watch
on:
  schedule:
    - cron: "*/30 * * * *"
  workflow_dispatch:
permissions:
  actions: read
  contents: read
  issues: write
  pull-requests: read
jobs:
  watch:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: plyline/watch.py
        env:
          GH_TOKEN: ${{ github.token }}
```

Scheduled workflows run from the default branch, so the scripts must have reached `main` before this starts. The person gets the email by watching the repo (Watch → All Activity, or Custom → Issues), because the workflow opens an issue.

### Merge queue (optional)

GitHub's merge queue can take PRs into `beta` in place of `wait.py`'s updates. It tests each PR merged with `beta` and the PRs ahead of it, several PRs at a time, and merges the commit it tested. PRs no longer wait for each other to be updated and retested. GitHub offers it in public repos owned by an organization, and in private ones on GitHub Enterprise Cloud.

1. Make CI run on merge groups as well, with the same `tests-passed` check:

   ```yaml
   on:
     pull_request:
       branches: [beta, main]
     merge_group:
     push:
       branches: [beta]
   ```

2. Run `plyline/setup.py --merge-queue`. It adds the queue to the `plyline-base` ruleset, also on a repo you set up before. The queue merges with merge commits, up to 5 PRs at once.

`wait.py` notices the queue by itself. To stop using it, remove the merge queue rule from the `plyline-base` ruleset under Settings → Rules → Rulesets.

### On a feature branch (optional)

Plyline can also run inside one feature branch. Use this when several agents build parts of one feature and `main` keeps its own process: a team that approves every PR, or someone else's project that you send the feature to from your fork. The feature branch takes the place of `beta`: agents' PRs merge into it one at a time, and `main` stays as it is. When the feature is done, a person opens one ordinary PR from it to `main`, and that PR takes the place of the promotion.

1. Create `feat/search` from `main` and add one commit with what Plyline needs:
   - the scripts
   - the rules, added after what the project's `CLAUDE.md` or `AGENTS.md` already holds, with the integration branch under **Branches** changed to `feat/search`
   - the CI changes, if CI doesn't run yet on pull requests to `feat/search` and on pushes to it, or has no single check like `tests-passed` (see [Requirements](#requirements)). Projects that test a matrix of versions often have none.
   - settings that keep the project's own linters and formatters off the scripts, if they check the whole repo
2. Push it and let CI finish green on `feat/search`. If `main` is red already, fix it in the same commit only when the cause lies in CI, such as a runner that no longer offers some Python version. If the code or the test setup has to change, settle that with the people who own `main` first.
3. Set `BASE` wherever you or an agent runs the scripts, then run the setup with `--base-only`. It protects `feat/search` and leaves the rules of `main` alone:

   ```bash
   export BASE=feat/search
   plyline/setup.py --dry-run --base-only
   plyline/setup.py --base-only
   ```

Without a required check, `wait.py` finds nothing red and merges each PR untested, so make sure CI runs before agents start.

Each feature branch gets its own ruleset, so several features can run in one repo. Auto-merge and "Automatically delete head branches" are still settings of the whole repo, so tell your team before you run it.

To bring in changes from `main`, open a PR into `feat/search` from a branch that merged `origin/main`, and don't squash it, or the same conflicts come back later.

When every part has merged, create a branch from `feat/search`, revert the setup commit on it, and open the PR to `main` from that branch. After the PR merges, delete the `plyline-base: feat/search` ruleset first and then the branches, because the ruleset blocks deleting them.

To do this in a fork, you need admin rights there. A fork of a public repo is public, so its rulesets are free. GitHub turns Actions off in a new fork; turn them on in the fork's Actions tab. If your clone also has the original repo as a remote, run `gh repo set-default <you>/<fork>` before anything else. Otherwise `gh`, and the scripts with it, work on the original repo, and `start.py` opens agents' PRs there as described under [Contributions from forks](#contributions-from-forks). Pushing changes under `.github/workflows` needs SSH or a token with the `workflow` scope.

### With an rc branch before main (optional)

Use this when people should make the last step into `main` themselves. Agents' PRs go into `beta` as usual, and `promote.py` puts a version of `beta` that a person tried into `rc`, the release candidate. When `rc` is ready, a person opens an ordinary PR from `rc` to `main`. Plyline runs on `beta` and `rc`, and `main` keeps a process of your own.

1. Create `rc` from `main`: `git push origin main:rc`
2. In the rules, change the production branch under **Branches** to `rc`. Set `BASE` and `PROD` wherever you or an agent runs the scripts, and run the setup with both. It protects `beta` and `rc` and leaves `main` alone:

   ```bash
   export BASE=beta PROD=rc
   plyline/setup.py --dry-run
   plyline/setup.py
   ```

3. Make CI run on pull requests to `rc` as well, and use this step in `tests-passed` in place of the one that checks PRs into `main`. It refuses a PR into `rc` that isn't on `beta` and doesn't come from a `hotfix/` branch, and a PR into `main` that isn't on `rc`:

   ```yaml
      # A PR into rc must be a version of beta or a hotfix, and a PR into main a version of rc
      - if: github.event_name == 'pull_request' && (github.base_ref == 'rc' && !startsWith(github.head_ref, 'hotfix/') || github.base_ref == 'main')
        run: |
          from=$([ "$GITHUB_BASE_REF" = rc ] && echo beta || echo rc)
          extra=$(gh api "repos/$GITHUB_REPOSITORY/compare/$from...$HEAD" --jq .ahead_by)
          echo "Commits in this PR that are not on $from: $extra"
          test "$extra" = 0
        env:
          GH_TOKEN: ${{ github.token }}
          HEAD: ${{ github.event.pull_request.head.sha }}
   ```

4. Protect `main` with a ruleset of your own under Settings → Rules → Rulesets: block deletions and force pushes, require a pull request with merge commits as the only merge method, and require the `tests-passed` check. Require approvals too if someone other than the PR's author releases; GitHub doesn't let authors approve their own PRs.

To release, open a PR from `rc` to `main` and merge it with a merge commit. A squash makes the two branches diverge, and the next release conflicts. Keep `rc` after the merge; its ruleset stops GitHub from deleting it with the other merged branches.

An urgent fix goes through `beta` and `rc`, or as a [hotfix](#hotfix) into `rc`, because the CI step refuses a PR into `main` from anywhere else.

The watch workflow runs from `main`, the default branch, so a new version of the scripts reaches it only with the next release.

### On GitLab

`setup.py`, `start.py`, `pr-line.py`, `wait.py`, `promote.py` and `hotfix.py` also work on GitLab, Free tier included, on gitlab.com or your own instance. Merge requests from forks, the release check in `start.py` and GitLab's merge trains, which need Premium, aren't supported.

`watch.py` runs on GitHub only. Its scheduled job would need a token that can open issues, which a pipeline's job token can't, and gitlab.com Free has no project access tokens. On GitLab the agents tell the person who gave them the task when `start.py` shows a stalled PR or `beta` red for over an hour with no fix; `rules.md` says so. Nobody is told while no agent is running.

The scripts take a remote whose host name contains `gitlab` as GitLab. For any other host name, set `FORGE=gitlab`.

On GitLab you need, in place of `gh` and the CI described under [Requirements](#requirements):

- [GitLab CLI](https://gitlab.com/gitlab-org/cli) (`glab`), logged in to your GitLab
- git 2.38 or later, for `git merge-tree --write-tree`
- A pipeline on every push, to merge request branches and to `beta`. GitLab judges the whole pipeline, so no `tests-passed` job is needed, and `CHECK` and `WORKFLOW` don't apply. A job with `allow_failure: true` can fail without stopping a merge.
- A merge request pipeline for merge requests into `main`, with a job that refuses one that skipped `beta`. A push pipeline doesn't know where the merge request goes. Add this to `.gitlab-ci.yml`; your jobs without `rules` run in that pipeline too:

  ```yaml
  workflow:
    rules:
      - if: $CI_PIPELINE_SOURCE == "merge_request_event" && $CI_MERGE_REQUEST_TARGET_BRANCH_NAME == "main"
      - if: $CI_PIPELINE_SOURCE != "merge_request_event"

  # A merge request into main must be a version of beta, or a hotfix: main asks for no approval
  beta-only:
    rules:
      - if: $CI_PIPELINE_SOURCE == "merge_request_event" && $CI_MERGE_REQUEST_TARGET_BRANCH_NAME == "main" && $CI_MERGE_REQUEST_SOURCE_BRANCH_NAME !~ /^hotfix\//
    variables:
      GIT_DEPTH: "0"
    script:
      - git fetch -q origin +refs/heads/beta:refs/remotes/origin/beta +refs/heads/main:refs/remotes/origin/main
      - extra=$(git rev-list --no-merges HEAD --not origin/beta origin/main | wc -l)
      - echo "Commits in this merge request on neither beta nor main:" $extra
      - test "$extra" -eq 0
  ```

  The job counts only commits that aren't merges, because a merge request from `promote.py` holds a merge commit of its own (see below). If your pipeline already has `workflow: rules`, add the first rule to them. Change the branch names if yours are called something else.

`setup.py` protects `beta` and `main` so that nobody can push to them and Developers and Maintainers can merge into them. It sets the merge method to "Merge commit with semi-linear history", which keeps a merge request that is behind `beta` from merging, requires pipelines to succeed, doesn't let a skipped pipeline count, and deletes source branches after a merge. The merge method applies to the whole project, `main` included. If a branch is already protected with other access levels, as GitLab protects `main` in a new project, `setup.py` removes that protection and protects it again, because GitLab Free ignores changes to the levels of a protected branch.

Where GitLab works differently, the scripts do this:

- `start.py` opens the merge request as a draft by starting its title with `Draft: `, and asks GitLab to delete its branch when it merges.
- GitLab turns auto-merge off on a merge request that falls behind `beta`. So the merge requests waiting their turn are the ones that are ready, not red and not conflicting.
- GitLab can only rebase a branch to update it, which would rewrite what the agents pulled. `wait.py` merges `beta` into the branch with a merge commit and pushes it, without touching any worktree, so agents run `git pull --no-rebase` as on GitHub.
- `wait.py` ends with 6 when GitLab says you can't merge the merge request, and with 7 when its pipeline waits for a manual job.
- The merge method also keeps a merge request out of `main` while `main` has commits it lacks, and every promotion leaves a merge commit on `main` that `beta` doesn't have. So when `main` isn't part of the commit you promote, `promote.py` merges `main` into it first and opens the merge request with that merge commit. `main` ends up with the same files as on GitHub. While GitLab is still checking the new merge request, `promote.py` and `hotfix.py` try the merge again every `EVERY` seconds, for up to 5 minutes.
- The same rule refuses a hotfix while `main` has commits its branch lacks, such as a promotion made after the hotfix started. `hotfix.py` then ends with 1 and says GitLab can't merge it: merge `origin/main` into the branch, push, and show the list again.
- The scripts call merge request `!12` "PR #12".

[`rules.md`](rules.md) lists the `glab` commands agents use where it says `gh`.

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

Before it marks the PR ready, `wait.py` compares the PR with `beta`. A PR runs the CI files and tests it brings, so an agent could make its own PR green by changing them. `wait.py` checks two things, and on either one it turns auto-merge off, makes the PR a draft again and stops:

- A change under `RISK_PATHS`, or a test file that lost lines (the changes `promote.py` marks, see [People](#people)), needs a reason on record. `wait.py` ends with 11 and prints the files, the names of any tests removed, and a command such as `plyline/pr-line.py 123 Risk "1a2b3c4d <reason>"`. The agent writes why the PR needs these changes into that `Risk:` line of the PR body and runs `wait.py` again. Nobody has to answer, and `promote.py` shows the reason to the person who promotes the change.
- A PR that removes more tests than it adds, or adds a marker that skips tests or runs only some, such as `@pytest.mark.skip`, `it.only(` or `#[ignore]`, needs a person. After its Risk line, `wait.py` ends with 10 and prints the tests removed, the markers added, and the command a person runs to approve them. The approval is a PR comment `plyline-approved <hash>` from an account that can write to the repo, or on GitLab a note from a Developer or higher.

`wait.py` counts tests by the lines that declare them, at the start of a line, in Python (`def test…`), JavaScript and TypeScript (`it(`, `test(`, `it.each`), Go (`func Test…`), Java and Kotlin (`@Test`, `@ParameterizedTest`), Rust (`#[test]`, `#[tokio::test]`) and Ruby (`it `, `def test_`, `test "…" do`). It counts across the whole PR, so a test moved to another file nets out, a deleted test file loses all its tests, and a test commented out counts as removed. Test files in other languages, such as C#, PHP, Swift or C++, only go on record.

Each hash covers the PR's own changes to the files it names. An update from `beta` keeps it, even one that changes other lines of those files, and so do new tests in other files. Another change to those files, or another file found, needs a new Risk line or approval. Two kinds of change go through without either:

- Changes `main` made itself, as in the PR `hotfix.py` opens to bring a hotfix into `beta`. A file is left out when the head has it as `main` has it and `main` changed it since `beta` last took in `main`. A file that only happens to match `main` still counts, so deleting a test `main` never had, or taking a test back to `main`'s version while `beta` has newer tests, still stops.
- A revert of a PR that is in `beta` but not yet in `main`. A file is left out when such a PR changed it and the head has every file that PR changed as it was before the PR. So `git revert -m 1 <merge commit>` goes through, but deleting a PR's tests while its code stays doesn't.

`wait.py` looks again each time the head changes while it waits. Right after a push, GitHub and GitLab may still show the PR's previous commit; `wait.py` waits until the PR shows the commit its branch holds before it checks the PR or marks it ready.

Whenever `wait.py` ends before the PR merged, it turns auto-merge off, so a later push can't merge without going through it.

With the merge queue on, the queue keeps PRs up to date instead of `wait.py`, which puts the PR in the queue once `tests-passed` is green, and the queue tests and merges it. If GitHub says the PR can't merge, `wait.py` updates the branch to find out whether it really conflicts, so pull before changing code here too.

Once the PR merges, `wait.py` prints how long it took from ready to merged and how many times the branch was updated from `beta`. If those numbers keep growing, merging one PR at a time has become the bottleneck, and the merge queue above removes it. Its exit code tells you what happened:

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

### Contributions from forks

Someone without write access works from a clone of their fork, with the original repo as a second remote; `gh repo fork --clone` sets this up. `start.py` branches from the original repo's `beta`, pushes to the fork and opens the PR in the original repo. `wait.py` marks the PR ready and ends with 6, because only someone with write access can merge it.

A maintainer then runs `plyline/wait.py <PR>` for it. GitHub doesn't run CI on a first-time contributor's PR until someone approves the run, so `wait.py` ends with 7 and names it. Read the changes before approving, because the run executes the PR's code, then run `wait.py` again. It keeps the branch up to date like any other PR, as long as the contributor allows edits from maintainers, which is on by default. If they turned it off, GitHub refuses the update, and `wait.py` ends with 8 and says so: ask them to turn it back on, or to merge `beta` into their branch and push.

The contributor's `wait.py` ends with 6 before it checks CI files and tests, so a PR that needs a reason on record ends with 11 when the maintainer runs it. The maintainer reads those changes, writes the reason with the `pr-line.py` command it printed, which edits the PR body, and runs `wait.py` again.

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

```bash
HOTFIX=1 plyline/start.py hotfix/crash "Fix the crash" "login crash"   # branched from main, draft PR into main
cd ../<repo>-worktrees/hotfix-crash

# ... code, test, push ...
plyline/hotfix.py 123     # lists the changes, asks, and merges after a y
plyline/wait.py 124       # the PR hotfix.py opened, which brings main into beta
```

`hotfix.py` asks before it merges, as `promote.py` does, and marks the files to read first in its list in the same way, and the rules have an agent show you the list and wait for your yes. It merges only the commit it listed. If the branch changes after the yes or the PR turns red, it turns auto-merge off and stops, and the next attempt needs another yes. Once the PR merges, it pushes `main` to a `sync/<commit>` branch and opens a PR from it into `beta`. If that PR never merges, `promote.py` lists the hotfix among the commits `main` has but the version lacks.

With an [`rc` branch](#with-an-rc-branch-before-main-optional), the hotfix goes into `rc`, the branch set as `PROD`, and reaches `main` with the next PR from `rc`.

| Exit code | Meaning | Next |
|---|---|---|
| 0 | In `main`; the PR into `beta` is open | Run `wait.py` on the PR it names |
| 1 | Not merged: no `y`, not a PR from `hotfix/` into `main`, closed, or changed after the `y` | Tell the person who gave you the task |
| 2 | PR is red | Fix, push, and run `hotfix.py` again; it asks again |
| 4 | Timed out | Tell the person who gave you the task |
| 8 | `hotfix.py` failed, for example GitHub unreachable | Run it again; if it's still 8, tell the person who gave you the task |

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

**Open the PR before writing code.** The open PRs are the work in progress. Their titles, scopes and statuses show who is doing what, so there is no separate board to keep up.

**PRs and issues the scripts open say they come from Plyline.** Someone who has never heard of Plyline would otherwise find draft PRs that merge without a review. The last line of each body links here and says what happens to that PR or issue next, and `pr-line.py` keeps that line last.

**No limit on open PRs.** A person dispatches the agents and already decides how many run at once; a script blocking them again would only leave agents idle. More parallel work means longer merge queues, more conflicts and a bigger version to review at once, and the person dispatching weighs those costs.

**Quiet PRs are marked, not closed.** An agent can drop out halfway and never close its PR. When nothing has happened on a PR for 3 hours, not even a comment, `start.py` marks it stalled so the person sees it, and `watch.py` opens an issue about it. It isn't closed automatically: everyone shares one account, so a script can't tell whether the owner is gone or waiting for a reply. The status lives on the `Status:` line of the PR body and is changed with `pr-line.py`, because `gh pr edit --body` replaces the whole body.

**`beta` requires PRs to be up to date; `main` doesn't.** Two PRs can each be green and still break when combined, so a PR is updated and retested before it enters `beta`. `main` has merge commits that `beta` lacks, so requiring an update there would change the commit you approved.

**Only merge commits from `beta` to `main`.** A squash makes the two branches diverge, and the next promotion conflicts.

**GitHub's merge queue is optional; without it, `wait.py` only decides whose branch is updated next.** The queue tests several PRs at once, but GitHub offers it only to repos owned by an organization, so Plyline works without it. GitHub auto-merge plus "must be up to date" already lets one PR in at a time. If every waiting PR updated itself each time `beta` moved, all of them would retest and all but one would fall behind again. So the lowest-numbered waiting PR is updated, and the rest wait until it merges or turns red. A PR counts as waiting when it has auto-merge on, isn't red and has no conflict. Nothing stores the order: each `wait.py` works it out from the open PRs, and any of them can update the PR whose turn it is, so a PR whose agent dropped out doesn't hold up the others. The cost is that a PR further back learns late that it conflicts with one ahead of it.

**Most risky changes need a reason, and only lost tests need a person.** Nobody reviews the PRs into `beta` one by one, and each PR runs the CI files and tests it brings. Replayed on the past PRs of three repos, stopping every such PR for a person would have stopped 30 to 45 percent of them, nearly all fine, and approvals that frequent turn into a rubber stamp. So most go on record: the agent states its reason before the PR merges, and the person reads it at promotion next to the files. Only fewer tests or skipped tests, the plainest way to turn a PR green, wait for a person. Both hashes cover the PR's own changes, not a commit, so updates from `beta` don't ask again. The PR goes back to draft, which takes it out of the update queue on both forges, so it doesn't hold up the PRs behind it.

**Auto-merge stays on only while `wait.py` watches.** GitHub keeps auto-merge on when someone with write access pushes, even if it was turned on with `--match-head-commit` for an earlier commit, and merges the new head once its CI passes. So `wait.py` turns it off whenever it ends before the merge. A PR already in the merge queue stays there, since a push takes it out of the queue. A PR in the update queue then always has a `wait.py` watching it, and the updates `wait.py` makes to other PRs' branches add only `beta` to them.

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

The GitLab support is tested with a fake `glab`. `setup.py`, `start.py`, `pr-line.py` and `wait.py` have also run against GitLab CE 18.5 in Docker: protecting the branches, draft merge requests, several merge requests waiting at once with one updated after another merged, and red, conflicting, skipped and manual-job pipelines. So have `promote.py` and `hotfix.py`: two promotions in a row, the second one onto the merge commit the first left on `main`; a hotfix brought into `beta` and then promoted; a promotion while a hotfix was in `main` but not yet in `beta`; and the `beta-only` job refusing a merge request into `main` from another branch and letting one from `hotfix/` through. The approval check ran against GitLab CE 18.5 as well, before the Risk line came in: merge requests stopped, made drafts and taken off auto-merge, a Reporter's approval ignored and an Owner's accepted, the head fetched from the merge request's ref by a clone that lacked it, and auto-merge turned off when `wait.py` timed out. `python3 test/gitlab_project.py <name> <directory>` makes a project on a GitLab to try them on. Claude Code agents built and tested the GitLab support in parallel, through the Plyline flow on this repo.

To try the flow with a few agents, use [`playground/`](playground/).

```bash
python3 -m unittest discover -s test         # script tests; need git, don't touch GitHub
python3 -m unittest discover -s playground   # playground tests
```
