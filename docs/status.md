# Status and tests

Part of the [Plyline](../README.md) docs.

Early. The `plyline` command is tested with real git: each test sets up a bare repo as the remote, or a repo with `plyline.remote` set to `.`, and runs the commands in clones and worktrees of it, nothing on the network. CI runs the tests on Ubuntu with Python 3.9, the oldest version supported, and on macOS and Windows, then installs the package and runs `plyline rules`. The flow has also run against a test repo on GitHub and on GitLab CE 18.5.

```bash
python3 -m unittest discover -s tests        # tests of the plyline command; need git, don't touch the network
```

## GitHub and GitLab flow

The scripts of the [GitHub and GitLab flow](forge.md) are tested with a fake `gh` and a local git repo. CI runs the tests on Ubuntu with Python 3.9, the oldest version supported, on Windows under Git Bash, and on macOS with the Python the Command Line Tools ship. The whole flow has also run on this repo: rulesets, PRs, automatic updates and merges, closing PRs, and promotion to `main`. The merge queue mode has run on a public test repo owned by an organization: queueing, failures and conflicts in the queue, and several PRs merged together. The checks on CI files, scripts and tests have run there too: a PR stopped with 11, then merged through the queue once its Risk line gave the reason, which `promote.py` showed under it; a PR that removed a test stopped with 10 after its Risk line; a PR approved with a comment merged; whole reverts went through on their own; and auto-merge went off when `wait.py` timed out on a PR into `main`, which has no queue.

The GitLab support is tested with a fake `glab` and against GitLab CE 18.5 in Docker; see [On GitLab](gitlab.md#how-it-is-tested).

Before each release, `test/release/check.py` runs the whole flow on a test repo on GitHub and on GitLab CE 18.5, from installing the previous release to a hotfix; see [Releasing the scripts](release.md).

To try the flow with a few agents, use [`playground/`](../playground/).

```bash
python3 -m unittest discover -s test         # script tests; need git, don't touch GitHub
python3 -m unittest discover -s playground   # playground tests
```
