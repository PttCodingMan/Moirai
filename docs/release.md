# Releasing the scripts

Part of the [GitHub and GitLab flow](forge.md) docs.

A release is a version of `beta` promoted to `main` with a higher `VERSION` in `bin/plyline.py`. The release workflow publishes it, and `start.py` offers it to every repo that runs Plyline. CI tests the scripts against a fake `gh` and `glab` only, so before promoting a release, run the checks below on the commit you promote.

## Every release

1. CI passed on the commit. `tests-passed` covers Ubuntu with Python 3.9 and Windows under Git Bash. The `macos` workflow tests with the Python the Command Line Tools ship. It stays out of `tests-passed` because macOS runners can sit in a queue for minutes, so check its run on the commit too.
2. The release check passes on GitHub:

   ```bash
   python3 test/release/check.py github <commit>
   ```

3. The release check passes on GitLab. `gitlab_env.py` starts a GitLab for it and deletes it afterwards:

   ```bash
   python3 test/release/gitlab_env.py up      # about five minutes; prints the line below
   export FORGE=gitlab GITLAB_HOST=http://localhost:30929 GLAB_CONFIG_DIR=~/.cache/plyline-release/glab
   python3 test/release/check.py gitlab <commit>
   python3 test/release/gitlab_env.py down
   ```

4. If users have to do anything by hand to update to this release, [Updating from older versions](upgrading.md) says what.

`check.py` ends with 0 only when every scenario passes. It prints the folder of the run at the start; `scripts.log` there holds the output of every script it ran. The first failure stops the run and leaves the test repo as it is, for a look. The next run starts it over.

### The release check

`check.py` serves the commit as the latest release from a local folder, through `update.py`'s `PLYLINE_LATEST_URL` and `PLYLINE_ARCHIVES_URL`, so the commit needs no release yet. The release before it is the newest `v*` tag. Then it runs these scenarios in order on one test repo, the way agents would work there:

| Scenario | What has to happen |
|---|---|
| `version` | `VERSION` is above the latest release |
| `install_previous` | The previous release is installed as its users have it: with its `update.py`, or for releases before `update.py`, copied into `scripts/` with the rules pasted into `AGENTS.md`. After `beta`'s CI passed, its `setup.py --dry-run` and `setup.py` end with 0 and protect `beta` and `main` |
| `upgrade` | An agent opens a PR with the previous `start.py` and updates there, with `plyline/update.py` or, before it existed, the install command from [Set up](setup.md#set-up). `plyline/` then holds exactly the release's `bin/`, `scripts/` none of the old scripts, and `AGENTS.md` the project's own text and the release's rules with the previous settings. `wait.py` ends with 11, then with 0 once the Risk line is set. `setup.py` run again changes no protection |
| `merge` | `start.py` lists the PR with its scope and status; `wait.py` ends with 0 and `beta` holds the PR |
| `queue` | Two PRs wait at once; both end with 0, and one was updated from `beta` |
| `behind_red` | README's example: a PR renames a function and merges, and a PR that still calls it is updated and ends with 2 |
| `conflict` | Two PRs change the same line; the second ends with 5 |
| `red_beta` | A PR that breaks only `beta`'s CI ends with 3, and `start.py` shows `beta` red. A PR merged meanwhile ends with 9. A fix started with `FROM_TIP=1` ends with 0, and so does `wait.py --wait-red` on the PR merged meanwhile |
| `approval` | A PR that removes a test ends with 11, then with 10 once its Risk line is set, then with 0 once a person's approval comment is on it |
| `promote` | `promote.py` marks the update and the removed test in its list, with the update's reason, and `main` gets `beta`'s tip |
| `hotfix` | `hotfix.py` merges a hotfix into `main` after a `y`, and `wait.py` on the PR it opens brings `main` into `beta` |
| `promote_again` | A second promotion, onto the commits the first one and the hotfix left on `main` |

On GitHub the test repo is `plyline-flow/Plyline-e2e`, or the one `PLYLINE_E2E_REPO` names. You need admin rights on it. `check.py` creates it if it is missing, public, since rulesets in a private repo need a paid plan. Each run starts it over: it deletes the rulesets and every branch but `main` and `beta`, closes open PRs and issues, and force-pushes a new history to `main` and `beta`.

On GitLab each run makes a new project on the GitLab `gitlab_env.py` started: GitLab CE 18.5, the version the GitLab support was built against, and a shell runner with Python, in the Kubernetes namespace `plyline-release`. It needs `kubectl` with `$KUBECONFIG` pointing at a cluster whose NodePorts answer on localhost, such as k3s, and about 8 GiB of memory. `PLYLINE_GITLAB_NAMESPACE` and `PLYLINE_GITLAB_PORT` set another namespace and port.

## When the release changes these

`check.py` doesn't cover the optional setups. When the release changes one of them, try it by hand as its page describes:

| Changed | Try |
|---|---|
| The merge queue: `queue_step`, `after_removal` or `has_merge_queue` in `wait.py`, or `setup.py --merge-queue` | On `plyline-flow/Plyline-mq-test`: PRs queued, a failure and a conflict in the queue, several PRs merged together. See [Merge queue](merge-queue.md) |
| `watch.py` | The [watch workflow](watch.md) opens its issue for a `beta` red over an hour with no fix PR, and reports a stalled PR in it once |
| PRs from forks: `start.py` on a fork, `Waiter.branch`, the `can_push` paths in `wait.py` | A PR from a fork, with and without write access. See [Contributions from forks](forks.md) |
| The `rc` branch | A promotion into `rc` and a PR from `rc` to `main`. See [With an rc branch before main](rc-branch.md) |
| `setup.py --base-only` or the feature branch setup | The flow on a feature branch. See [On a feature branch](feature-branch.md) |

## After the release

Once the release workflow has published the release, install it as a new user does:

```bash
python3 test/release/smoke.py
```

It runs the install command from [GitHub and GitLab flow](forge.md#quick-start) in an empty folder and checks that the latest release, `VERSION` on `main` and the installed scripts name the same version, that `AGENTS.md` got the rules, and that `start.py` offers no newer release.
