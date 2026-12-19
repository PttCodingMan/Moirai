"""smoke.py <version> [--wait SECONDS]: after a release, installs plyline==<version> from PyPI and checks it.

The tag v<version> must hold that VERSION and have a GitHub release, a pre-release for a release candidate, and the
installed plyline must print that version and the tag's rules.md. Needs git, gh, uv and the network.
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from checks import INIT, RULES, ROOT, Tool, git, github_release_problem, numbers, show, version_in

# PyPI's index can lag behind an upload for a few minutes, and uv caches what it saw, so each try refreshes it
RETRY = 30


def install_from_pypi(tool, version, wait):
    """Retries until the install works or the wait is over; returns the exit code and output of the last try"""
    deadline = time.monotonic() + wait
    while True:
        code, out = tool.install("--refresh", f"plyline=={version}")
        if code == 0 or time.monotonic() + RETRY > deadline:
            return code, out
        print(f"plyline {version} isn't installable from PyPI yet; trying again in {RETRY} seconds", flush=True)
        time.sleep(RETRY)


def tagged_file(tag, path):
    """The file as the tag has it, or None when it has none"""
    found = subprocess.run(["git", "-C", str(ROOT), "show", f"{tag}:{path}"], text=True, encoding="utf-8",
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return found.stdout if found.returncode == 0 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version")
    parser.add_argument("--wait", type=int, default=600, help="how long to wait for PyPI, in seconds (600)")
    args = parser.parse_args()
    version, tag = args.version, f"v{args.version}"
    if numbers(version) is None:
        sys.exit(f"FAIL: {version} isn't X.Y.Z or X.Y.ZrcN")

    git("fetch", "-q", "--tags", "origin")
    if subprocess.run(["git", "-C", str(ROOT), "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                      stdout=subprocess.DEVNULL).returncode:
        sys.exit(f"FAIL: origin has no tag {tag}: the release workflow tags VERSION once it reaches main, and a"
                 " release candidate's tag is pushed by hand")

    problems = []
    init = tagged_file(tag, INIT)
    if init is None:
        problems.append(f"{tag} has no {INIT}: it isn't a release of the package")
    elif version_in(init) != version:
        problems.append(f"{tag} has VERSION {version_in(init)} in {INIT}")
    release = subprocess.run(["gh", "release", "view", tag, "--json", "isPrerelease"], cwd=ROOT, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if release.returncode:
        problems.append(f"GitHub has no release {tag}")
    else:
        problem = github_release_problem(version, json.loads(release.stdout)["isPrerelease"])
        if problem:
            problems.append(problem)

    folder = Path(tempfile.mkdtemp(prefix="plyline-smoke-"))
    tool = Tool(folder)
    code, out = install_from_pypi(tool, version, args.wait)
    if code:
        print(out, end="")
        problems.append(f"uv tool install plyline=={version} still fails after retrying for up to {args.wait} seconds: "
                        "see the pypi job of the release workflow")
    else:
        problems += tool.problems(version, show(tag, RULES))

    for problem in problems:
        print(f"FAIL: {problem}")
    if problems:
        print(f"Files in {folder}")
        return 1
    shutil.rmtree(folder)
    print(f"pass: plyline {version} from PyPI is {tag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
