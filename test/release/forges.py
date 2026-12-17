"""The test repo on each forge: what the release check can't do through the scripts themselves.

Each forge makes the repo with the same files and its own CI, and answers the few questions about it that the
scenarios ask. Everything else the scenarios do with git and the scripts, the same way on both forges.
"""
import json
import os
import subprocess
import time
from datetime import datetime
from urllib.parse import urlsplit

GREEN_WAIT_S = 600
POLL_S = 10

# The CI for GitHub, as docs/setup.md asks for it. FAIL_ON_BETA breaks only the runs on beta, never a PR's,
# so a PR can turn beta red after it merged green.
GITHUB_CI = """name: ci
on:
  pull_request:
    branches: [beta, main]
  push:
    branches: [beta]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: python3 -m unittest discover -v
      - if: github.event_name == 'push'
        run: test ! -f FAIL_ON_BETA

  tests-passed:
    if: always()
    needs: [test]
    runs-on: ubuntu-latest
    steps:
      - if: contains(needs.*.result, 'failure') || contains(needs.*.result, 'cancelled') || contains(needs.*.result, 'skipped')
        run: exit 1
      - if: github.event_name == 'pull_request' && github.base_ref == 'main' && !startsWith(github.head_ref, 'hotfix/')
        run: |
          extra=$(gh api "repos/$GITHUB_REPOSITORY/compare/beta...$HEAD" --jq .ahead_by)
          echo "Commits in this PR that are not on beta: $extra"
          test "$extra" = 0
        env:
          GH_TOKEN: ${{ github.token }}
          HEAD: ${{ github.event.pull_request.head.sha }}
"""

# The CI for GitLab, as docs/gitlab.md asks for it
GITLAB_CI = """workflow:
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event" && $CI_MERGE_REQUEST_TARGET_BRANCH_NAME == "main"
    - if: $CI_PIPELINE_SOURCE != "merge_request_event"

test:
  script:
    - python3 -m unittest discover -v
    - if [ "$CI_PIPELINE_SOURCE" = push ] && [ "$CI_COMMIT_BRANCH" = beta ]; then test ! -f FAIL_ON_BETA; fi

beta-only:
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event" && $CI_MERGE_REQUEST_TARGET_BRANCH_NAME == "main" && $CI_MERGE_REQUEST_SOURCE_BRANCH_NAME !~ /^hotfix\\//
  variables:
    GIT_DEPTH: "0"
  script:
    - git fetch -q origin +refs/heads/beta:refs/remotes/origin/beta +refs/heads/main:refs/remotes/origin/main
    - extra=$(git rev-list --no-merges HEAD --not origin/beta origin/main | wc -l)
    - echo "Commits in this merge request on neither beta nor main:" $extra
    - test "$extra" -eq 0
"""


class Failed(Exception):
    pass


def run(*args, cwd=None, env=None, stdin=None):
    r = subprocess.run(args, cwd=cwd, env=env, input=stdin, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode != 0:
        raise Failed(f"{' '.join(args[:4])} exited with {r.returncode}: {r.stderr.strip()}")
    return r.stdout


def poll(what, done, wait_s=GREEN_WAIT_S):
    """Waits until done() is true; done may raise Failed to stop early"""
    end = time.time() + wait_s
    while not done():
        if time.time() > end:
            raise Failed(f"timed out after {wait_s}s waiting for {what}")
        time.sleep(POLL_S)


class GitHub:
    NAME = "github"
    CI = {".github/workflows/ci.yml": GITHUB_CI}

    def __init__(self):
        self.repo = os.environ.get("PLYLINE_E2E_REPO") or "plyline-flow/Plyline-e2e"
        self.env = {**os.environ}

    def gh(self, *args, stdin=None):
        return run("gh", *args, env=self.env, stdin=stdin)

    def api(self, path, *args):
        out = self.gh("api", f"repos/{self.repo}{path}", *args)
        return json.loads(out) if out.strip() else None

    def remote(self):
        protocol = self.gh("config", "get", "git_protocol", "-h", "github.com").strip()
        return f"git@github.com:{self.repo}.git" if protocol == "ssh" else f"https://github.com/{self.repo}.git"

    def create(self):
        """Empties the test repo, or creates it, so the run starts as in a repo that never had Plyline"""
        if subprocess.run(["gh", "repo", "view", self.repo], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          env=self.env).returncode != 0:
            # Public, because a private repo needs a paid plan for the rulesets
            self.gh("repo", "create", self.repo, "--public", "--description", "Plyline's release check runs here")
            return
        for ruleset in self.api("/rulesets?per_page=100"):
            self.api(f"/rulesets/{ruleset['id']}", "-X", "DELETE")
        self.api("", "-X", "PATCH", "-F", "allow_auto_merge=false", "-F", "delete_branch_on_merge=false")
        for pull in self.api("/pulls?state=open&per_page=100"):
            self.api(f"/pulls/{pull['number']}", "-X", "PATCH", "-f", "state=closed")
        for issue in self.api("/issues?state=open&per_page=100"):
            self.api(f"/issues/{issue['number']}", "-X", "PATCH", "-f", "state=closed")
        for branch in self.api("/branches?per_page=100"):
            if branch["name"] not in ("main", "beta"):
                self.api(f"/git/refs/heads/{branch['name']}", "-X", "DELETE")

    def beta_green(self, sha):
        def done():
            for found in self.api(f"/actions/runs?branch=beta&event=push&head_sha={sha}")["workflow_runs"]:
                if found["conclusion"] == "success":
                    return True
                if found["conclusion"] in ("failure", "cancelled", "timed_out"):
                    raise Failed(f"CI on beta {sha[:7]} ended {found['conclusion']}: {found['html_url']}")
            return False
        poll(f"CI on beta {sha[:7]}", done)

    def protection(self):
        return sorted(ruleset["name"] for ruleset in self.api("/rulesets?per_page=100"))

    def close(self, pr, cwd):
        run("gh", "pr", "close", str(pr), "--delete-branch", cwd=cwd, env=self.env)


class GitLab:
    NAME = "gitlab"
    CI = {".gitlab-ci.yml": GITLAB_CI}

    def __init__(self):
        if not os.environ.get("GITLAB_HOST") or not os.environ.get("GLAB_CONFIG_DIR"):
            raise Failed("set GITLAB_HOST and GLAB_CONFIG_DIR as test/release/gitlab_env.py up prints them")
        self.host = os.environ["GITLAB_HOST"]
        # The scripts take a host without "gitlab" in its name for GitHub
        self.env = {**os.environ, "FORGE": "gitlab", "GLAB_CHECK_UPDATE": "false"}
        self.project = None

    def api(self, path, *args):
        out = run("glab", "api", f"projects/{self.project['id']}{path}", *args, env=self.env)
        return json.loads(out) if out.strip() else None

    def remote(self):
        url = urlsplit(self.host)
        token = run("glab", "config", "get", "token", "--host", url.netloc, env=self.env).strip()
        return f"{url.scheme}://oauth2:{token}@{url.netloc}/{self.project['path_with_namespace']}.git"

    def create(self):
        """A new project for each run: the whole GitLab goes away after the check"""
        name = "plyline-e2e-" + datetime.now().strftime("%Y%m%d-%H%M%S")
        self.project = json.loads(run("glab", "api", "-X", "POST", "projects", "-f", f"name={name}", env=self.env))

    def beta_green(self, sha):
        def done():
            for found in self.api(f"/pipelines?ref=beta&sha={sha}"):
                if found["status"] == "success":
                    return True
                if found["status"] in ("failed", "canceled"):
                    raise Failed(f"pipeline on beta {sha[:7]} ended {found['status']}: {found['web_url']}")
            return False
        poll(f"the pipeline on beta {sha[:7]}; is a runner registered?", done)

    def protection(self):
        return sorted(branch["name"] for branch in self.api("/protected_branches?per_page=100"))

    def close(self, pr, cwd):
        branch = self.api(f"/merge_requests/{pr}")["source_branch"]
        run("glab", "mr", "close", str(pr), cwd=cwd, env=self.env)
        run("git", "push", "-q", "origin", "--delete", branch, cwd=cwd)


FORGES = {"github": GitHub, "gitlab": GitLab}
