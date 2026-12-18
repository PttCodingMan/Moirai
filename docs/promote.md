# Trying and promoting

Part of the [GitHub and GitLab flow](forge.md) docs.

Try a version of `beta`. If it passes, promote that commit:

```bash
plyline/promote.py <commit>
```

You can also ask an agent to do it. The rules have it show you the list of changes first and wait for your yes, which counts for that one commit. This is a rule the agent follows, not a lock: `promote.py` can't tell who typed the `y`.

If `main` has commits that didn't come from `beta`, such as a PR opened straight into `main`, `promote.py` lists them above the changes. Nobody tried them together with this version. Bring them into `beta` with a PR and try that version instead, or go on if you know they are fine.

Changes that reach `beta` while you are trying it stay out. `beta` is promoted as a whole and you can't pick items out of it, so if one item fails, wait until it is fixed or reverted and try the newer version.

When an agent tells you its PR waits for your approval, read the tests it removes and the markers it adds, then post the comment `wait.py` printed, such as `gh pr comment 123 --body "plyline-approved 1a2b3c4d"` (on GitLab `glab mr note 123 -m "plyline-approved 1a2b3c4d"`), and have the agent run `wait.py` again.

`promote.py` lists each merged PR by its number and title, marks the changes to read first and lists the files under them, with the reason from the PR's `Risk:` line and the names of the tests it removed. These are changes under `.github/`, `plyline/` and `.gitlab-ci.yml`, changes to the test runner config files `conftest.py`, `pytest.ini`, `jest.config.*` and `vitest.config.*`, tests that lost lines, and markers that skip tests or run only some: a PR is tested with the CI files and tests it brings, so an agent can turn its own PR green by changing them. New tests aren't marked, and a changed line, such as a new import or another expected value, doesn't count as lost. So a test rewritten into a similar test isn't marked.

To mark other paths, set `RISK_PATHS`, and put the same value in the rules under **Risky paths** so that `wait.py` asks for a reason on the same changes. Tests that lost lines are marked either way:

```bash
RISK_PATHS='.github/ bin/ *.sql' plyline/promote.py <commit>
```

```
Changes going into main:
  a1b2c3d #12 Change a script  [risk]
      Risk: the deploy step needs the new tag
      bin/s
  b2c3d4e #13 Redo the search  [risk]
      Risk: the old ranking tests covered the removed ranking
      test/test_search.py (test lines removed: 12; tests removed: test_rank_by_date)
  d4e5f6a #14 Change the docs
```
