# Updating from older versions

Part of the [Plyline](../README.md) docs.

Plyline was called Moirai up to version 0.3.0, and before 0.1.0 its scripts were bash scripts (`scripts/*.sh`). To update from either:

1. Delete the old scripts from `scripts/`: `moirai.py`, `pr-line.py`, `promote.py`, `setup.py`, `start.py`, `wait.py`, `watch.py` and, from 0.3.0, `hotfix.py`; or, for the bash scripts, every `scripts/*.sh` that came with Moirai. Keep your own files there.
2. In your `AGENTS.md` or `CLAUDE.md`, change the heading `## Moirai flow` to `## Plyline flow`, leaving the rest of the line as it is.
3. Run the `curl` command from [Set up](setup.md#set-up) step 1. It installs Plyline into `plyline/` and replaces that section with the new rules, wrapped in the lines that later updates look for. The values you set under **Branches** stay.
4. Run `plyline/setup.py` once. It renames the rulesets Moirai made, `moirai-base: beta` and `moirai-prod: main` (or `moirai-base` and `moirai-prod` from Moirai's first versions), to `plyline-base: beta` and `plyline-prod: main`.

If you use the [watch workflow](watch.md), change `scripts/watch.py` or `scripts/watch.sh` in it to `plyline/watch.py`. `watch.py` takes over the issue Moirai opened, if one is open.

## Risky paths from 0.4.0 or earlier

Up to 0.4.0 the default risky paths were `.github/ plyline/ .gitlab-ci.yml`. Later releases also cover the test runner config files `conftest.py`, `pytest.ini`, `jest.config.*` and `vitest.config.*` (see [Settings](settings.md)). An update keeps the values under **Risky paths**, and replaces this old default with the new one only when the `update.py` that runs comes from a later release. So after you update from 0.4.0 or earlier, the line still reads `.github/ plyline/ .gitlab-ci.yml`: replace it with the new default from [`rules.md`](../rules.md), or leave it for your next update to change. If you set other paths there, they stay.
