# Design choices

Part of the [GitHub and GitLab flow](forge.md) docs.

**Open the PR before writing code.** The open PRs are the work in progress. Their titles, scopes and statuses show who is doing what, so there is no separate board to keep up.

**PRs and issues the scripts open say they come from Plyline.** Someone who has never heard of Plyline would otherwise find draft PRs that merge without a review. The last line of each body links here and says what happens to that PR or issue next, and `pr-line.py` keeps that line last.

**No limit on open PRs.** A person dispatches the agents and already decides how many run at once; a script blocking them again would only leave agents idle. More parallel work means longer merge queues, more conflicts and a bigger version to review at once, and the person dispatching weighs those costs.

**Quiet PRs are marked, not closed.** An agent can drop out halfway and never close its PR. When nothing has happened on a PR for 3 hours, not even a comment, `start.py` marks it stalled so the person sees it, and `watch.py` opens an issue about it. It isn't closed automatically: everyone shares one account, so a script can't tell whether the owner is gone or waiting for a reply. The status lives on the `Status:` line of the PR body and is changed with `pr-line.py`, because `gh pr edit --body` replaces the whole body.

**`beta` requires PRs to be up to date; `main` doesn't.** Two PRs can each be green and still break when combined, so a PR is updated and retested before it enters `beta`. `main` has merge commits that `beta` lacks, so requiring an update there would change the commit you approved.

**Only merge commits from `beta` to `main`.** A squash makes the two branches diverge, and the next promotion conflicts.

**GitHub's merge queue is optional; without it, `wait.py` only decides whose branch is updated next.** The queue tests several PRs at once, but GitHub offers it only to repos owned by an organization, so Plyline works without it. GitHub auto-merge plus "must be up to date" already lets one PR in at a time. If every waiting PR updated itself each time `beta` moved, all of them would retest and all but one would fall behind again. So the lowest-numbered waiting PR is updated, and the rest wait until it merges or turns red. A PR counts as waiting when it has auto-merge on, isn't red and has no conflict. Nothing stores the order: each `wait.py` works it out from the open PRs, and any of them can update the PR whose turn it is, so a PR whose agent dropped out doesn't hold up the others. The cost is that a PR further back learns late that it conflicts with one ahead of it.

**Most risky changes need a reason, and only lost tests need a person.** Nobody reviews the PRs into `beta` one by one, and each PR runs the CI files and tests it brings. Replayed on the past PRs of three repos, stopping every such PR for a person would have stopped 30 to 45 percent of them, nearly all fine, and approvals that frequent turn into a rubber stamp. So most go on record: the agent states its reason before the PR merges, and the person reads it at promotion next to the files. Only fewer tests or skipped tests, the plainest way to turn a PR green, wait for a person. Both hashes cover the PR's own changes, not a commit, so updates from `beta` don't ask again. The PR goes back to draft, which takes it out of the update queue on both forges, so it doesn't hold up the PRs behind it.

**Auto-merge stays on only while `wait.py` watches.** GitHub keeps auto-merge on when someone with write access pushes, even if it was turned on with `--match-head-commit` for an earlier commit, and merges the new head once its CI passes. So `wait.py` turns it off whenever it ends before the merge. A PR already in the merge queue stays there, since a push takes it out of the queue. A PR in the update queue then always has a `wait.py` watching it, and the updates `wait.py` makes to other PRs' branches add only `beta` to them.
