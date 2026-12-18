# Moving from the scripts

Part of the [Plyline](../README.md) docs.

Up to version 0.5.0, Plyline was a set of scripts copied into a repo's `plyline/` folder. They ran the flow on pull requests, with GitHub or GitLab branch rules and auto-merge doing the merging and CI as the check. Version 1.0.0 replaced them with the `plyline` command, which needs only git.

A repo can keep the scripts it has: they don't depend on this repo and keep working. `plyline/start.py` will announce 1.0.0, but `plyline/update.py` refuses it, since it no longer has scripts to install. The docs of 0.5.0 are at [the v0.5.0 tag](https://github.com/plyline-flow/Plyline/tree/v0.5.0).

## Moving a repo over

The scripts' branch rules keep everyone off the integration branch, `plyline wait` included, so the two can't run on one branch. In the repo:

1. Let open Plyline PRs finish with `plyline/wait.py`, or close them.
2. Delete the rulesets `plyline-base: <base>` and `plyline-prod: <prod>` (Settings, Rules, Rulesets), or, from Moirai, `moirai-base` and `moirai-prod`. On GitLab, unprotect the branches `setup.py` protected, or allow pushes to the integration branch.
3. Undo the repo settings `setup.py` turned on, unless something else needs them: auto-merge, and "Automatically delete head branches". Turn the second off in any case: the deleted ruleset was what kept a pull request from the integration branch into `main` from deleting the integration branch when it merges. On GitLab, `setup.py` set "Merge commit with semi-linear history", "Pipelines must succeed" and "Enable 'Delete source branch' option by default"; turn the last one off for the same reason.
4. Protect `main` again if you want it protected, with a ruleset of your own that requires a pull request. Leave the integration branch without one: `plyline wait` pushes to it.
5. Delete the `plyline/` folder, the rules between `<!-- plyline:start -->` and `<!-- plyline:end -->` in `AGENTS.md` or `CLAUDE.md`, and the watch workflow if there is one. Keep the CI job: it can stay as a check on pull requests into `main`, or become a check for `plyline wait`, see [CI as a check](ci.md).
6. [Install](../README.md#install) the `plyline` command, run `plyline init --base <base> --check "<command>"` with the integration branch you used, and [tell your agents](../README.md#tell-your-agents).

`plyline wait` ends with a merge commit on the integration branch, as the scripts did, so `main` can keep receiving that branch the way it did.
