# plyline/

This folder holds the scripts of [Plyline](https://github.com/plyline-flow/Plyline), a flow for several AI agents developing in the same repo at once. Each agent opens a draft PR first, and PRs merge into the integration branch one at a time once CI passes there.

Don't edit these files. `plyline/update.py` replaces the whole folder with the latest release, and deletes any file the release doesn't have. The rules for your agents are in `AGENTS.md`, or `CLAUDE.md`, between the `<!-- plyline:start -->` and `<!-- plyline:end -->` lines. Change only the values in those rules, such as the branch names; an update keeps them.

| Script | What it does |
|---|---|
| `start.py` | Shows the integration branch's CI and who is working on what, and starts a task: a worktree and a draft PR |
| `pr-line.py` | Changes the Scope, Status or Risk line of a PR's body |
| `wait.py` | Marks a PR ready, keeps it up to date and waits until it merges; its exit code tells the agent what to do next |
| `promote.py` | Lists what a tried version brings and, after a person's yes, puts it into the production branch |
| `hotfix.py` | Brings a fix into the production branch without the untried changes on the integration branch |
| `setup.py` | Protects the integration and production branches and turns on auto-merge |
| `watch.py` | Run on a schedule in GitHub Actions: opens an issue when the integration branch stays red or a PR stalls |
| `update.py` | Updates this folder and the rules to the latest release |
| `plyline.py`, `risk.py`, `gitlab.py` | Shared code the other scripts use |

To update: `plyline/update.py`, then commit the changes. See [Requirements and setup](https://github.com/plyline-flow/Plyline/blob/main/docs/setup.md) and [For agents](https://github.com/plyline-flow/Plyline/blob/main/docs/agents.md).
