# Releasing

Part of the [Plyline](../README.md) docs.

A release is a version of `beta` sent into `main` with a higher `VERSION` in `src/plyline/__init__.py`. The release workflow then tags it `v<VERSION>`, publishes a GitHub release and uploads the package to PyPI, which is where users install it from. The upload uses PyPI's trusted publishing for `release.yml` in the `pypi` environment, so the repo holds no PyPI token.

## Before

When a person asks an agent to release, the agent runs `release/candidate.py` before and `release/smoke.py` after the release itself, and passes on what they printed.

1. `VERSION` is raised, without a `.dev` suffix: the workflow releases whatever `VERSION` reaches `main`. PyPI takes each version once, so a release that went out wrong can only be fixed by a higher one. If users have to do anything by hand to update, [Moving from the scripts](upgrading.md) or the release notes say what.
2. CI passed on the `beta` commit you send. `tests-passed` covers the tests on Ubuntu with Python 3.9 and on Windows, the playground's tests, and installing the package. A push to `beta` that changes only `docs/` or `playground/README.md` doesn't run CI; the pull request into `main` still runs it on that commit.
3. When the release changes how `plyline` talks to a remote (pushes, fetches, the refs under `refs/plyline/`), run the flow once against a real one, such as `plyline-flow/Plyline-e2e`: two tasks from two clones waiting at once, one of them conflicting, then `plyline list` and `plyline deliver`.
4. Run `python3 release/candidate.py` in a clone of the repo. It needs git, uv and the network. It checks `origin/beta`, or the commit you name: `VERSION` must be X.Y.Z, above the newest `v*` tag and not on PyPI yet. It then builds the sdist and the wheel from that commit with the builder `release.yml` uses, installs each with `uv tool install` into a throwaway folder, checks that `plyline --version` and `plyline rules` print the commit's version and `rules.md`, and runs the commit's tests against the installed wheel's `plyline`, which takes about five minutes. It ends with `pass`, or lists what failed and keeps its files to look at. The tests run against any installed `plyline` the same way when `PLYLINE_EXECUTABLE` holds its path.

## Sending it

Open a pull request from `beta` into `main` and merge it with a merge commit. A squash would make the two branches diverge, and the next release would conflict. `tests-passed` refuses a pull request into `main` with commits `beta` doesn't have.

## After

Once the release workflow has finished, run `python3 release/smoke.py <VERSION>`. It needs git, gh signed in to GitHub, uv and the network. It installs `plyline==<VERSION>` from PyPI as users do, into a throwaway folder, and retries for up to 10 minutes (`--wait` changes that) because PyPI can take a few minutes to serve a new upload. It checks that `--version` prints that version and `plyline rules` prints `rules.md` as the tag `v<VERSION>` has it, that the tag holds that `VERSION` and that GitHub has the release `v<VERSION>`.

If the upload to PyPI failed, rerun the release workflow: it skips the GitHub release and any file PyPI already has.
