# Releasing

Part of the [Plyline](../README.md) docs.

A release is a version of `beta` sent into `main` with a higher `VERSION` in `src/plyline/__init__.py`. The release workflow then tags it `v<VERSION>`, publishes a GitHub release and uploads the package to PyPI, which is where users install it from. The upload uses PyPI's trusted publishing for `release.yml` in the `pypi` environment, so the repo holds no PyPI token.

## Before

When a person asks an agent to release, the agent runs `release/candidate.py` before and `release/smoke.py` after the release itself, and passes on what they printed.

1. `VERSION` is raised, without a `.dev` suffix: the workflow releases whatever `VERSION` reaches `main`. PyPI takes each version once, so a release that went out wrong can only be fixed by a higher one. If users have to do anything by hand to update, [Moving from the scripts](upgrading.md) or the release notes say what.
2. CI passed on the `beta` commit you send. `tests-passed` covers the tests on Ubuntu with Python 3.9 and on Windows, the playground's tests, and installing the package. A push to `beta` that changes only `docs/` or `playground/README.md` doesn't run CI; the pull request into `main` still runs it on that commit.
3. When the release changes how `plyline` talks to a remote (pushes, fetches, the refs under `refs/plyline/`, the lock), run `release/remote.py` on GitHub and on GitLab. The tests run against a bare repo on disk, so this is the only check of what a real forge does: accept and list the refs under `refs/plyline/`, renew the lock under real latency, and refuse a push to a protected base. It runs nine scenarios from two clones: start, list and drop, two tasks waiting at once with a conflict, a red check, a risk reason, a lost test approved at a terminal, a check longer than `plyline.turn` with another task queued behind it, an unpushed and a stalled task, `plyline deliver`, and a base the forge protects. It prints PASS or FAIL with the time for each and ends with 0 only when all pass.

   It tests the `plyline` on `PATH`, or the executable `--plyline` names, such as the one `uv tool install` put in a throwaway `UV_TOOL_BIN_DIR`. Each run makes its own base and deliver target, named after the time it started, and touches no other branch. At the end it deletes every branch and ref it made and removes the protection it added, also when a scenario fails. It takes about five minutes on GitHub and two on GitLab, most of it in the slow check.

   On GitHub the repo is `plyline-flow/Plyline-e2e`, or the one `PLYLINE_E2E_GITHUB_REPO` names. `gh` has to be logged in with admin rights on it, to add and delete a ruleset, and git has to push to it over HTTPS, such as through `gh auth setup-git`:

   ```bash
   python3 release/remote.py github --plyline "$UV_TOOL_BIN_DIR/plyline"
   ```

   On GitLab, `gitlab_env.py` starts GitLab CE 18.5 in the Kubernetes namespace `plyline-release` and deletes the namespace afterwards. It needs `kubectl` with `$KUBECONFIG` pointing at a cluster whose NodePorts answer on localhost, such as k3s, and about 8 GiB of memory. `PLYLINE_GITLAB_NAMESPACE` and `PLYLINE_GITLAB_PORT` set another namespace and port. `up` keeps root's token in `~/.cache/plyline-release`, or the folder `PLYLINE_GITLAB_DIR` names, and `down` deletes it:

   ```bash
   python3 release/gitlab_env.py up      # a few minutes
   python3 release/remote.py gitlab --plyline "$UV_TOOL_BIN_DIR/plyline"
   python3 release/gitlab_env.py down
   ```

4. Run `python3 release/candidate.py` in a clone of the repo. It needs git, uv and the network. It checks `origin/beta`, or the commit you name: `VERSION` must be X.Y.Z, above the newest `v*` tag and not on PyPI yet. It then builds the sdist and the wheel from that commit with the builder `release.yml` uses, and checks the description PyPI will show: `setup.py` points the README's relative links at the files as the tag `v<VERSION>` will have them, and each must be pinned to that tag and name a file or folder the commit has. It installs each package with `uv tool install` into a throwaway folder, checks that `plyline --version` and `plyline rules` print the commit's version and `rules.md`, and runs the commit's tests against the installed wheel's `plyline`, which takes about five minutes. It ends with `pass`, or lists what failed and keeps its files to look at. The tests run against any installed `plyline` the same way when `PLYLINE_EXECUTABLE` holds its path.

## Sending it

Open a pull request from `beta` into `main` and merge it with a merge commit. A squash would make the two branches diverge, and the next release would conflict. `tests-passed` refuses a pull request into `main` with commits `beta` doesn't have.

## After

Once the release workflow has finished, run `python3 release/smoke.py <VERSION>`. It needs git, gh signed in to GitHub, uv and the network. It installs `plyline==<VERSION>` from PyPI as users do, into a throwaway folder, and retries for up to 10 minutes (`--wait` changes that) because PyPI can take a few minutes to serve a new upload. It checks that `--version` prints that version and `plyline rules` prints `rules.md` as the tag `v<VERSION>` has it, that the tag holds that `VERSION` and that GitHub has the release `v<VERSION>`.

If the upload to PyPI failed, rerun the release workflow: it skips the GitHub release and any file PyPI already has.
