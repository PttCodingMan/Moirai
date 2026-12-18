# Watch workflow (optional, GitHub only)

Part of the [GitHub and GitLab flow](forge.md) docs.

Optionally, have GitHub tell a person when `beta` stays red for over an hour with no fix PR, or a PR stalls. Copy this workflow to `.github/workflows/watch.yml`:

```yaml
name: watch
on:
  schedule:
    - cron: "*/30 * * * *"
  workflow_dispatch:
permissions:
  actions: read
  contents: read
  issues: write
  pull-requests: read
jobs:
  watch:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: plyline/watch.py
        env:
          GH_TOKEN: ${{ github.token }}
```

Scheduled workflows run from the default branch, so the scripts must have reached `main` before this starts. The person gets the email by watching the repo (Watch → All Activity, or Custom → Issues), because the workflow opens an issue.
