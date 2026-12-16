"""gitlab_project.py <name> <directory>: makes a new project on a GitLab to try the scripts on, and clones it.

The tests replace glab with a fake, so only a real GitLab shows that it answers as the fake does. This needs glab
logged in to $GITLAB_HOST (default http://localhost:8929) and a runner for the project's pipelines.
The project gets main and beta, and a pipeline that fails while a file named FAIL exists and takes 40 seconds while
one named SLOW does. The clone's origin carries the token, so git and glab work in it without further setup.
Run the scripts there with FORGE=gitlab when the host's name lacks "gitlab".
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

CI = """test:
  script:
    - test ! -f FAIL
    - if [ -f SLOW ]; then sleep 40; fi
"""
PIPELINE_WAIT_S = 300


def glab(*args, cwd=None):
    out = subprocess.run(["glab", "api", *args], cwd=cwd, env={**os.environ, "GLAB_CHECK_UPDATE": "false"},
                         check=True, stdout=subprocess.PIPE).stdout
    return json.loads(out)


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, stdout=subprocess.DEVNULL)


def main(args):
    if len(args) != 2:
        sys.exit("usage: gitlab_project.py <name> <directory>")
    name, directory = args[0], Path(args[1]).resolve()
    url = urlsplit(os.environ.setdefault("GITLAB_HOST", "http://localhost:8929"))
    token = subprocess.run(["glab", "config", "get", "token", "--host", url.netloc], check=True,
                           stdout=subprocess.PIPE, text=True).stdout.strip()
    project = glab("-X", "POST", "projects", "-f", f"name={name}")
    directory.mkdir(parents=True)
    git("init", "-q", "-b", "main", cwd=directory)
    (directory / ".gitlab-ci.yml").write_text(CI)
    git("add", ".", cwd=directory)
    git("commit", "-q", "-m", "CI", cwd=directory)
    git("remote", "add", "origin", f"{url.scheme}://oauth2:{token}@{url.netloc}/{project['path_with_namespace']}.git",
        cwd=directory)
    git("push", "-q", "origin", "main", "main:beta", cwd=directory)
    # setup.py looks for a pipeline on beta before it requires one for every merge
    end = time.time() + PIPELINE_WAIT_S
    while not any(p["status"] == "success" for p in glab("projects/:id/pipelines?ref=beta", cwd=directory)):
        if time.time() > end:
            sys.exit(f"no green pipeline on beta after {PIPELINE_WAIT_S}s; is a runner registered?")
        time.sleep(3)
    print(f"{project['web_url']} cloned to {directory}")


if __name__ == "__main__":
    main(sys.argv[1:])
