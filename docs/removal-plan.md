# Removal plan: from the forge-based flow to git only

A working plan for when the git-only package (`src/plyline`, see [Git-only Plyline](git-only.md)) replaces the forge-based scripts in `bin/`: what goes, what gets rewritten, in which pull requests and order, and how each step is checked. The last step deletes this file.

Nothing here starts until a person has tried the git-only package and says to go ahead.

## What stays

- `src/plyline/` and `tests/`, with the `test-core` CI job on Linux, macOS and Windows.
- `pyproject.toml`; install with `uv tool install git+https://github.com/plyline-flow/Plyline` or pipx.
- The ideas behind the flow: one merge at a time onto an integration branch, checks on the merge result, reasons for risky changes, a person's approval for lost tests. These move into the rewritten docs.
- The logo SVGs.

## What goes

| Path | Why it goes |
|---|---|
| `bin/` (all eleven scripts and `README.md`) | Replaced by `src/plyline`. `risk.py`'s checks were ported to `src/plyline/risk.py` |
| `test/` (fakes, tests, `already_tested.py`, `shard.py`, `live_queries.py`, `gitlab_project.py`, `release/`) | They test `bin/` against fake and real forges; `tests/` covers the package with real git |
| `rules.md` at the root | The rules ship with the package as `src/plyline/rules.md` and print with `plyline rules` |
| `.github/workflows/macos.yml`; in `ci.yml`, the `changes`, `test` and `test-windows` jobs | They run the old tests. `tests-passed` keeps only `test-core` |
| `docs/setup.md`, `settings.md` | Rulesets, `setup.py` and environment variables; git config replaces them |
| `docs/merge-queue.md`, `forks.md`, `gitlab.md`, `watch.md` | Forge features the git-only flow doesn't use |
| `docs/promote.md`, `hotfix.md`, `rc-branch.md` | The Wind stage; sending the integration branch on is the team's own process now |
| `docs/feature-branch.md` | Any branch can be the base now (`plyline init --base`, `plyline start --base`) |
| `docs/checks.md`, `status.md`, `agents.md` | Written about `wait.py` and the forges; their content is rewritten below |
| `docs/compare-*.svg`, `model-*.svg`, `reviews-*.svg` | They show PRs, CI and promotion; redrawn below |

## What gets rewritten

- **README.md**: the git-only flow as the only flow. Spin and Ply, with delivery left to the team. Install, quick start, commands and exit codes, limits. What `docs/git-only.md` says today moves here and into the docs below, and `git-only.md` goes.
- **docs/design.md**: keeps the choices that still hold (no limit on tasks, quiet tasks marked rather than closed, most risky changes need a reason and only lost tests need a person, digests cover the task's own changes) and adds the git-only ones (refs as the shared state, leases and atomic pushes, the lock and its heartbeat, the monotonic clock, the gate worktree, one read of the remote per look).
- **docs/limits.md**: the trust model first (plyline runs on the agent's machine and can't stop anyone who goes around it; `deliver` marks commits that did), then the checks running on one machine, one merge at a time, and what the risk checks don't see.
- **docs/agents.md**: the commands and every exit code of `wait`, matching `rules.md`.
- **docs/ci.md** (new): making a check that pushes the merge to a branch and waits for GitHub Actions or GitLab CI, with one example script for each. They are examples to copy, not part of the package, and nothing tests them after this step.
- **docs/upgrading.md**: replaced by moving a repo from the forge-based flow, see below.
- **docs/release.md**: releasing the package: raise `VERSION` in `src/plyline/__init__.py`, promote to `main`, and the release workflow tags it. The pre-release check becomes the full `tests/` suite plus one install from the tag with uv.
- **Diagrams**: `model-*.svg` from the lower half of the comparison drawn while planning this (Spin, Ply with the vetting before the lock, delivery outside Plyline); `compare-*.svg` without promotion; `reviews-*.svg` checked against the new wording or dropped.
- **`.github/workflows/release.yml`**: reads the version from `src/plyline/__init__.py` instead of `bin/plyline.py`.
- **The organization profile** (`plyline-flow/.github`, `profile/README.md`): the same summary as the new README.

## Moving a repo off the forge-based flow

This goes into `docs/upgrading.md`, for repos that ran the scripts in `plyline/`:

1. Let open Plyline PRs finish with the old `plyline/wait.py`, or close them.
2. Delete the rulesets `plyline-base: <base>` and `plyline-prod: <prod>` (Settings, Rules, Rulesets). With them in place nobody can push to the base, `plyline wait` included. On GitLab, unprotect the branches `setup.py` protected, or allow pushes to the base.
3. Turn off auto-merge and "Automatically delete head branches" if nothing else needs them.
4. Delete the `plyline/` folder, the rules between `<!-- plyline:start -->` and `<!-- plyline:end -->` in `AGENTS.md` or `CLAUDE.md`, and the watch workflow if there is one. Keep the CI job: it can become a check, see `docs/ci.md`.
5. Install the package, run `plyline init --base <base> --check "<command>"`, and add the line about `plyline rules` to the agents' instructions.

Old releases stay on GitHub, so a repo that isn't ready can stay on one: `curl -fsSL https://raw.githubusercontent.com/plyline-flow/Plyline/v0.5.0/bin/update.py | python3 - --version 0.5.0`.

## Order

Each step is one PR into `beta`, made with the flow that is current at that point.

1. **Decide the open questions below.**
2. **Docs PR.** Everything under "What gets rewritten" except `release.yml`, plus deleting the docs and diagrams listed under "What goes". The old scripts still exist and still work, so `beta` stays usable. Checked by: no link in the repo pointing at a deleted file (`grep -rn` over `*.md` for each removed name), the rules in `README.md` and `docs/agents.md` matching `src/plyline/rules.md`, and the diagrams viewed in light and dark.
3. **Code PR.** Delete `bin/`, `test/`, the root `rules.md`, `macos.yml` and the old jobs in `ci.yml`; change `release.yml`. This PR still goes through `bin/start.py` and `bin/wait.py`, since they exist until it merges. Checked by: `tests-passed` green with only `test-core`, `python -m pip install .` and `plyline rules` on CI, and no file left that imports from `bin/`.
4. **Switch this repo over.** Right after the code PR merges: delete this repo's rulesets, set `plyline.base beta` and `plyline.check "python3 -m unittest discover -s tests"`, and update the agents' instructions that tell them to use `bin/start.py`. From here on, work on Plyline goes through `plyline start` and `plyline wait`.
5. **Release PR.** Raise `VERSION` to `1.0.0`, delete this file, then promote `beta` to `main`. Checked by: the release workflow tagging `v1.0.0`, and `uv tool install git+https://github.com/plyline-flow/Plyline@v1.0.0` working in a clean directory.

## Open questions

- **This repo's own branch protection.** Step 4 drops the rulesets on `plyline-flow/Plyline`, so `main` and `beta` are protected only by convention, as in every repo the git-only flow runs in. The alternative is to keep a ruleset on `main` alone, which `plyline wait` never pushes to.
- **`playground/`.** It gives agents something small to change when trying the flow. Keep it with a check that runs its tests, or delete it.
- **The test repos** `plyline-flow/Plyline-e2e` and `plyline-flow/Plyline-mq-test`: archive or delete them once nothing uses them.
- **PyPI.** Publish `plyline` 1.0.0 there, so `uv tool install plyline` works, or keep installing from git.
- **Live checks on real forges.** The git-only package has been run against GitHub and a GitLab CE once per pull request so far. Keep a script for that in the release check, or drop it as planned.
