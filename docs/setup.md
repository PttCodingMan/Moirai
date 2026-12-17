# Requirements and setup

Part of the [Plyline](../README.md) docs.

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

  The second step keeps a PR that skipped `beta` out of `main`, unless it comes from a `hotfix/` branch (see [Hotfix](hotfix.md)); change the two names in it if your branches are called something else. Leave it out when you [run Plyline on a feature branch](feature-branch.md), where `main` keeps its own process. With an [`rc` branch before `main`](rc-branch.md), use the version shown there.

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

   It puts the files of the latest release's `bin/` in a folder of their own, `plyline/`, and adds [`rules.md`](../rules.md) at the end of your `AGENTS.md`, or of `CLAUDE.md` if you only have that one. With neither, it creates `AGENTS.md`. The rules sit between `<!-- plyline:start -->` and `<!-- plyline:end -->` lines, which is how an update finds them. It runs no git command, so commit the files yourself. If your branches aren't `beta` and `main`, change them under **Branches** in the rules.
2. Run the setup once in your repo. Check what it will do first, then apply it:

   ```bash
   plyline/setup.py --dry-run
   plyline/setup.py
   ```

`setup.py` protects `beta` and `main`, turns on auto-merge, and makes GitHub delete a PR's branch after it merges. After that **nobody** can push to those two branches directly, you included. Branch deletion is a repo-wide setting: any unprotected long-lived branch that gets merged as the head of a PR is deleted too.

To undo it, delete the rulesets `plyline-base: beta` and `plyline-prod: main` under Settings → Rules → Rulesets, and turn off "Automatically delete head branches" under Settings → General.

Optionally, have GitHub tell a person when `beta` stays red for over an hour with no fix PR, or a PR stalls; see [Watch workflow](watch.md).

## Update

To update, put the update through the flow like any other change: start a PR with `plyline/start.py`, run `plyline/update.py` from the root of its worktree, push, and run `plyline/wait.py`. `update.py` makes `plyline/` hold exactly the files of the latest release, or of the one you name with `--version 0.5.0`. It adds new files, replaces changed ones, deletes those the release no longer has, and lists what it added and deleted, so keep your own files out of `plyline/`. It also replaces the rules between the two lines with the release's `rules.md`. The rest of the file stays as it is, and so do the values you set under **Branches** and **Risky paths**, unless a value is an older release's default (see [Updating from older versions](upgrading.md#risky-paths-from-040-or-earlier)). Rulesets made by an older `setup.py` keep working, so there is no need to run it again. `start.py` run with no arguments checks the latest [release](https://github.com/plyline-flow/Plyline/releases) and prints a line such as `Plyline: 0.1.0 -> 0.2.0 available` with the update command when your copy is older. The check gives up after 5 seconds and says nothing when GitHub can't be reached. The version is `VERSION` in `bin/plyline.py`; when a commit that raises it reaches `main`, a workflow publishes it as a release.

If you copied Plyline into `scripts/` by hand, as releases up to 0.4.0 said to, run the `curl` command from step 1 in the worktree instead. It moves Plyline to `plyline/`, deleting from `scripts/` only the files of the release installed there. It also changes `scripts/watch.py` to `plyline/watch.py` in your workflows, lists any other line that still names a moved script for you to fix, and puts the "Plyline flow" section you pasted earlier between the two lines.

## Other setups

- [Merge queue](merge-queue.md): GitHub's merge queue takes PRs into `beta` in place of `wait.py`'s updates, several PRs at a time.
- [On a feature branch](feature-branch.md): Plyline runs inside one feature branch, and `main` keeps its own process.
- [With an rc branch before main](rc-branch.md): people make the last step into `main` themselves.
- [On GitLab](gitlab.md): what you need in place of `gh` and GitHub Actions, and where the scripts work differently.
- [Updating from Moirai or the bash scripts](upgrading.md).
