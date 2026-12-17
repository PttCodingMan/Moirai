# Updating from older versions

Part of the [Plyline](../README.md) docs.

Plyline was called Moirai up to version 0.3.0. To update from Moirai, delete `scripts/moirai.py`, copy the files in `bin/` and paste `rules.md` over the old "Moirai flow" section as [Set up](../README.md#set-up) describes, then run `scripts/setup.py` once. It renames the rulesets Moirai made, `moirai-base: beta` and `moirai-prod: main` (or `moirai-base` and `moirai-prod` from Moirai's first versions), to `plyline-base: beta` and `plyline-prod: main`. If you use the watch workflow, `watch.py` takes over the issue Moirai opened, if one is open.

If your repo has the older bash scripts (`scripts/*.sh`), delete them, copy the new files from `bin/`, and paste `rules.md` again, because the commands now end in `.py`. If you use the [watch workflow](watch.md), change `scripts/watch.sh` to `scripts/watch.py` in it.
