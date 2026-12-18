# Contributions from forks

Part of the [GitHub and GitLab flow](forge.md) docs.

Someone without write access works from a clone of their fork, with the original repo as a second remote; `gh repo fork --clone` sets this up. `start.py` branches from the original repo's `beta`, pushes to the fork and opens the PR in the original repo. `wait.py` marks the PR ready and ends with 6, because only someone with write access can merge it.

A maintainer then runs `plyline/wait.py <PR>` for it. GitHub doesn't run CI on a first-time contributor's PR until someone approves the run, so `wait.py` ends with 7 and names it. Read the changes before approving, because the run executes the PR's code, then run `wait.py` again. It keeps the branch up to date like any other PR, as long as the contributor allows edits from maintainers, which is on by default. If they turned it off, GitHub refuses the update, and `wait.py` ends with 8 and says so: ask them to turn it back on, or to merge `beta` into their branch and push.

The contributor's `wait.py` ends with 6 before it checks CI files and tests, so a PR that needs a reason on record ends with 11 when the maintainer runs it. The maintainer reads those changes, writes the reason with the `pr-line.py` command it printed, which edits the PR body, and runs `wait.py` again.
