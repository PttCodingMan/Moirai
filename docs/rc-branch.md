# With an rc branch before main (optional)

Part of the [GitHub and GitLab flow](forge.md) docs.

Use this when people should make the last step into `main` themselves. Agents' PRs go into `beta` as usual, and `promote.py` puts a version of `beta` that a person tried into `rc`, the release candidate. When `rc` is ready, a person opens an ordinary PR from `rc` to `main`. Plyline runs on `beta` and `rc`, and `main` keeps a process of your own.

1. Create `rc` from `main`: `git push origin main:rc`
2. In the rules, change the production branch under **Branches** to `rc`. Set `BASE` and `PROD` wherever you or an agent runs the scripts, and run the setup with both. It protects `beta` and `rc` and leaves `main` alone:

   ```bash
   export BASE=beta PROD=rc
   plyline/setup.py --dry-run
   plyline/setup.py
   ```

3. Make CI run on pull requests to `rc` as well, and use this step in `tests-passed` in place of the one that checks PRs into `main`. It refuses a PR into `rc` that isn't on `beta` and doesn't come from a `hotfix/` branch, and a PR into `main` that isn't on `rc`:

   ```yaml
      # A PR into rc must be a version of beta or a hotfix, and a PR into main a version of rc
      - if: github.event_name == 'pull_request' && (github.base_ref == 'rc' && !startsWith(github.head_ref, 'hotfix/') || github.base_ref == 'main')
        run: |
          from=$([ "$GITHUB_BASE_REF" = rc ] && echo beta || echo rc)
          extra=$(gh api "repos/$GITHUB_REPOSITORY/compare/$from...$HEAD" --jq .ahead_by)
          echo "Commits in this PR that are not on $from: $extra"
          test "$extra" = 0
        env:
          GH_TOKEN: ${{ github.token }}
          HEAD: ${{ github.event.pull_request.head.sha }}
   ```

4. Protect `main` with a ruleset of your own under Settings → Rules → Rulesets: block deletions and force pushes, require a pull request with merge commits as the only merge method, and require the `tests-passed` check. Require approvals too if someone other than the PR's author releases; GitHub doesn't let authors approve their own PRs.

To release, open a PR from `rc` to `main` and merge it with a merge commit. A squash makes the two branches diverge, and the next release conflicts. Keep `rc` after the merge; its ruleset stops GitHub from deleting it with the other merged branches.

An urgent fix goes through `beta` and `rc`, or as a [hotfix](hotfix.md) into `rc`, because the CI step refuses a PR into `main` from anywhere else.

The watch workflow runs from `main`, the default branch, so a new version of the scripts reaches it only with the next release.
