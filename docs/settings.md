# Settings

Part of the [GitHub and GitLab flow](forge.md) docs.

Set with environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `BASE` | `beta` | Integration branch |
| `PROD` | `main` | Production branch |
| `STALE_H` | `3` | Hours without activity before a PR is marked stalled |
| `CHECK` | `tests-passed` | The required check |
| `WORKFLOW` | `ci.yml` | Workflow `start.py`, `wait.py` and `watch.py` read to judge `beta` |
| `FORGE` | from origin's host | `github` or `gitlab`. Set it to `gitlab` for a GitLab whose host name doesn't contain `gitlab` |
| `FROM_TIP` | unset | `1` makes `start.py` branch from the tip of `beta` even when it is red, for a fix PR |
| `HOTFIX` | unset | `1` makes `start.py` branch from `PROD` and open the draft PR into it, for a [hotfix](hotfix.md) |
| `RISK_PATHS` | `.github/ plyline/ .gitlab-ci.yml :(glob)**/conftest.py :(glob)**/pytest.ini :(glob)**/jest.config.* :(glob)**/vitest.config.*` | Git pathspecs separated by spaces, such as `'.github/ bin/ *.sql'`; `:(glob)**/<name>` matches a file name at any depth. `wait.py` stops a PR that changes them until its `Risk:` line says why, and `promote.py` and `hotfix.py` mark those changes |
| `WAIT_MIN` | `90` | Minutes `wait.py` and `hotfix.py` wait at most |
| `EVERY` | `30` | Seconds between the checks of `wait.py` and `hotfix.py`, and between the merge tries of `promote.py` and `hotfix.py` on GitLab |
| `GRACE_MIN` | `5` | Minutes `wait.py` gives `beta`'s CI to start after a merge; with no run by then, the change counts as one that triggered no CI |
| `TURN_MIN` | `30` | Minutes a PR may keep the others waiting while it is tested. Set it above the time your CI takes |
