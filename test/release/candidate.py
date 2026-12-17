"""The version being released and the release before it, served from a local folder the way update.py reads releases.

update.py takes the release to install from GitHub; PLYLINE_LATEST_URL and PLYLINE_ARCHIVES_URL point it at this
folder instead, so a commit that is no release yet installs exactly as it will once it is one.
"""
import json
import re
import subprocess
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent.parent
VERSION = re.compile(r'^VERSION = "([^"]*)"', re.M)
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)")


class Release(NamedTuple):
    tag: str
    version: str
    commit: str


class Releases(NamedTuple):
    candidate: Release
    previous: Release
    folder: Path

    @property
    def env(self):
        """The variables that make update.py install from the folder"""
        return {"PLYLINE_LATEST_URL": (self.folder / "latest.json").as_uri(),
                "PLYLINE_ARCHIVES_URL": self.folder.as_uri()}

    def file(self, release, path):
        """The content of a file in the release, or None when it has none"""
        found = subprocess.run(["git", "-C", str(ROOT), "show", f"{release.commit}:{path}"], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL)
        return found.stdout if found.returncode == 0 else None

    def scripts(self, release):
        """The files directly in the release's bin/ by name"""
        names = git("ls-tree", "--name-only", f"{release.commit}:bin").split()
        return {name: self.file(release, f"bin/{name}") for name in names
                if git("cat-file", "-t", f"{release.commit}:bin/{name}").strip() == "blob"}


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, text=True, stdout=subprocess.PIPE).stdout


def version_at(commit):
    return VERSION.search(git("show", f"{commit}:bin/plyline.py"))[1]


def numbers(tag):
    return tuple(map(int, TAG.fullmatch(tag).groups()))


def latest_tag():
    """The newest release tag in this clone"""
    git("fetch", "-q", "--tags", "origin")
    tags = [tag for tag in git("tag", "--list", "v*").split() if TAG.fullmatch(tag)]
    return max(tags, key=numbers)


def archive(commit, path, top):
    """The commit's files as GitHub's source archive of a tag holds them"""
    data = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar.gz", f"--prefix={top}/", commit],
                          check=True, stdout=subprocess.PIPE).stdout
    path.write_bytes(data)


def prepare(commit, folder):
    """Serves the commit as the latest release, and the newest release tag as the one before it"""
    folder.mkdir(parents=True, exist_ok=True)
    sha = git("rev-parse", "--verify", f"{commit}^{{commit}}").strip()
    version = version_at(sha)
    previous_tag = latest_tag()
    previous = Release(previous_tag, previous_tag[1:], git("rev-parse", f"{previous_tag}^{{commit}}").strip())
    candidate = Release(f"v{version}", version, sha)
    # A candidate with the release's version, which the version check refuses, takes the release's place in the folder
    archive(previous.commit, folder / f"{previous.tag}.tar.gz", f"Plyline-{previous.version}")
    archive(candidate.commit, folder / f"{candidate.tag}.tar.gz", f"Plyline-{candidate.version}")
    (folder / "latest.json").write_text(json.dumps({"tag_name": candidate.tag}))
    return Releases(candidate, previous, folder)


def version_problem(releases):
    """Why the candidate's version can't be released, or None"""
    candidate, previous = releases.candidate, releases.previous
    if not TAG.fullmatch(candidate.tag):
        return f"VERSION {candidate.version} isn't X.Y.Z"
    if numbers(candidate.tag) <= numbers(previous.tag):
        return f"VERSION {candidate.version} isn't above the latest release {previous.version}: raise it in bin/plyline.py"
    return None
