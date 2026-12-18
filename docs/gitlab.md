# On GitLab

Part of the [GitHub and GitLab flow](forge.md) docs.

`setup.py`, `start.py`, `pr-line.py`, `wait.py`, `promote.py` and `hotfix.py` also work on GitLab, Free tier included, on gitlab.com or your own instance. Merge requests from forks, the release check in `start.py` and GitLab's merge trains, which need Premium, aren't supported.

`watch.py` runs on GitHub only. Its scheduled job would need a token that can open issues, which a pipeline's job token can't, and gitlab.com Free has no project access tokens. On GitLab the agents tell the person who gave them the task when `start.py` shows a stalled PR or `beta` red for over an hour with no fix; `rules.md` says so. Nobody is told while no agent is running.

The scripts take a remote whose host name contains `gitlab` as GitLab. For any other host name, set `FORGE=gitlab`.

On GitLab you need, in place of `gh` and the CI described under [Requirements](setup.md#requirements):

- [GitLab CLI](https://gitlab.com/gitlab-org/cli) (`glab`), logged in to your GitLab
- git 2.38 or later, for `git merge-tree --write-tree`
- A pipeline on every push, to merge request branches and to `beta`. GitLab judges the whole pipeline, so no `tests-passed` job is needed, and `CHECK` and `WORKFLOW` don't apply. A job with `allow_failure: true` can fail without stopping a merge.
- A merge request pipeline for merge requests into `main`, with a job that refuses one that skipped `beta`. A push pipeline doesn't know where the merge request goes. Add this to `.gitlab-ci.yml`; your jobs without `rules` run in that pipeline too:

  ```yaml
  workflow:
    rules:
      - if: $CI_PIPELINE_SOURCE == "merge_request_event" && $CI_MERGE_REQUEST_TARGET_BRANCH_NAME == "main"
      - if: $CI_PIPELINE_SOURCE != "merge_request_event"

  # A merge request into main must be a version of beta, or a hotfix: main asks for no approval
  beta-only:
    rules:
      - if: $CI_PIPELINE_SOURCE == "merge_request_event" && $CI_MERGE_REQUEST_TARGET_BRANCH_NAME == "main" && $CI_MERGE_REQUEST_SOURCE_BRANCH_NAME !~ /^hotfix\//
    variables:
      GIT_DEPTH: "0"
    script:
      - git fetch -q origin +refs/heads/beta:refs/remotes/origin/beta +refs/heads/main:refs/remotes/origin/main
      - extra=$(git rev-list --no-merges HEAD --not origin/beta origin/main | wc -l)
      - echo "Commits in this merge request on neither beta nor main:" $extra
      - test "$extra" -eq 0
  ```

  The job counts only commits that aren't merges, because a merge request from `promote.py` holds a merge commit of its own (see below). If your pipeline already has `workflow: rules`, add the first rule to them. Change the branch names if yours are called something else.

`setup.py` protects `beta` and `main` so that nobody can push to them and Developers and Maintainers can merge into them. It sets the merge method to "Merge commit with semi-linear history", which keeps a merge request that is behind `beta` from merging, requires pipelines to succeed, doesn't let a skipped pipeline count, and deletes source branches after a merge. The merge method applies to the whole project, `main` included. If a branch is already protected with other access levels, as GitLab protects `main` in a new project, `setup.py` removes that protection and protects it again, because GitLab Free ignores changes to the levels of a protected branch.

Where GitLab works differently, the scripts do this:

- `start.py` opens the merge request as a draft by starting its title with `Draft: `, and asks GitLab to delete its branch when it merges.
- GitLab turns auto-merge off on a merge request that falls behind `beta`. So the merge requests waiting their turn are the ones that are ready, not red and not conflicting.
- GitLab can only rebase a branch to update it, which would rewrite what the agents pulled. `wait.py` merges `beta` into the branch with a merge commit and pushes it, without touching any worktree, so agents run `git pull --no-rebase` as on GitHub.
- `wait.py` ends with 6 when GitLab says you can't merge the merge request, and with 7 when its pipeline waits for a manual job.
- The merge method also keeps a merge request out of `main` while `main` has commits it lacks, and every promotion leaves a merge commit on `main` that `beta` doesn't have. So when `main` isn't part of the commit you promote, `promote.py` merges `main` into it first and opens the merge request with that merge commit. `main` ends up with the same files as on GitHub. While GitLab is still checking the new merge request, `promote.py` and `hotfix.py` try the merge again every `EVERY` seconds, for up to 5 minutes.
- The same rule refuses a hotfix while `main` has commits its branch lacks, such as a promotion made after the hotfix started. `hotfix.py` then ends with 1 and says GitLab can't merge it: merge `origin/main` into the branch, push, and show the list again.
- The scripts call merge request `!12` "PR #12".

[`rules.md`](../rules.md) lists the `glab` commands agents use where it says `gh`.

## How it is tested

The GitLab support is tested with a fake `glab`. `setup.py`, `start.py`, `pr-line.py` and `wait.py` have also run against GitLab CE 18.5 in Docker: protecting the branches, draft merge requests, several merge requests waiting at once with one updated after another merged, and red, conflicting, skipped and manual-job pipelines. So have `promote.py` and `hotfix.py`: two promotions in a row, the second one onto the merge commit the first left on `main`; a hotfix brought into `beta` and then promoted; a promotion while a hotfix was in `main` but not yet in `beta`; and the `beta-only` job refusing a merge request into `main` from another branch and letting one from `hotfix/` through. The approval check ran against GitLab CE 18.5 as well, before the Risk line came in: merge requests stopped, made drafts and taken off auto-merge, a Reporter's approval ignored and an Owner's accepted, the head fetched from the merge request's ref by a clone that lacked it, and auto-merge turned off when `wait.py` timed out. `python3 test/gitlab_project.py <name> <directory>` makes a project on a GitLab to try them on. Claude Code agents built and tested the GitLab support in parallel, through the Plyline flow on this repo.
