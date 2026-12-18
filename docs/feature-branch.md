# On a feature branch (optional)

Part of the [GitHub and GitLab flow](forge.md) docs.

Plyline can also run inside one feature branch. Use this when several agents build parts of one feature and `main` keeps its own process: a team that approves every PR, or someone else's project that you send the feature to from your fork. The feature branch takes the place of `beta`: agents' PRs merge into it one at a time, and `main` stays as it is. When the feature is done, a person opens one ordinary PR from it to `main`, and that PR takes the place of the promotion.

1. Create `feat/search` from `main` and add one commit with what Plyline needs:
   - the scripts
   - the rules, added after what the project's `CLAUDE.md` or `AGENTS.md` already holds, with the integration branch under **Branches** changed to `feat/search`
   - the CI changes, if CI doesn't run yet on pull requests to `feat/search` and on pushes to it, or has no single check like `tests-passed` (see [Requirements](setup.md#requirements)). Projects that test a matrix of versions often have none.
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

To do this in a fork, you need admin rights there. A fork of a public repo is public, so its rulesets are free. GitHub turns Actions off in a new fork; turn them on in the fork's Actions tab. If your clone also has the original repo as a remote, run `gh repo set-default <you>/<fork>` before anything else. Otherwise `gh`, and the scripts with it, work on the original repo, and `start.py` opens agents' PRs there as described under [Contributions from forks](forks.md). Pushing changes under `.github/workflows` needs SSH or a token with the `workflow` scope.
