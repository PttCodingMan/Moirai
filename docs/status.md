# Status and tests

Part of the [Plyline](../README.md) docs.

Early. The `plyline` command is tested with real git: each test sets up a bare repo as the remote, or a repo with `plyline.remote` set to `.`, and runs the commands in clones and worktrees of it, nothing on the network. CI runs the tests on Ubuntu with Python 3.9 and git 2.31, the oldest versions supported, and on Windows with a recent git, split by `tests/shard.py` into shares that run in parallel, then installs the package and runs `plyline rules`. The flow has also run against a test repo on GitHub and on GitLab CE 18.5.

To try the flow with a few agents, use [`playground/`](../playground/).

```bash
python3 -m unittest discover -s tests        # tests of the plyline command; need git, don't touch the network
python3 -m unittest discover -s playground   # playground tests
```

To have `plyline wait` run both on each merge in this repo, with the tests of the `plyline` command split into four shares that run at once:

```bash
plyline init --check "seq 4 | xargs -P4 -I{} python3 tests/shard.py {} 4" --check "python3 -m unittest discover -s playground"
```
