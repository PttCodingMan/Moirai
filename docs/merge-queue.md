# Merge queue (optional)

Part of the [GitHub and GitLab flow](forge.md) docs.

GitHub's merge queue can take PRs into `beta` in place of `wait.py`'s updates. It tests each PR merged with `beta` and the PRs ahead of it, several PRs at a time, and merges the commit it tested. PRs no longer wait for each other to be updated and retested. GitHub offers it in public repos owned by an organization, and in private ones on GitHub Enterprise Cloud.

1. Make CI run on merge groups as well, with the same `tests-passed` check:

   ```yaml
   on:
     pull_request:
       branches: [beta, main]
     merge_group:
     push:
       branches: [beta]
   ```

2. Run `plyline/setup.py --merge-queue`. It adds the queue to the `plyline-base` ruleset, also on a repo you set up before. The queue merges with merge commits, up to 5 PRs at once.

`wait.py` notices the queue by itself. To stop using it, remove the merge queue rule from the `plyline-base` ruleset under Settings → Rules → Rulesets.

With the merge queue on, the queue keeps PRs up to date instead of `wait.py`, which puts the PR in the queue once `tests-passed` is green, and the queue tests and merges it. If GitHub says the PR can't merge, `wait.py` updates the branch to find out whether it really conflicts, so pull before changing code here too.
