"""What release/candidate.py and release/smoke.py share: versions, and running an installed plyline the way users do"""
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INIT = "src/plyline/__init__.py"
RULES = "src/plyline/rules.md"
VERSION_LINE = re.compile(r'^VERSION = "([^"]*)"', re.M)
RELEASE = re.compile(r"(\d+)\.(\d+)\.(\d+)")
PYPI = "https://pypi.org/pypi/plyline/{}/json"
REPO = "https://github.com/plyline-flow/Plyline"
# Where the README's links into the repo go: images to the raw file, docs and folders to their page
INTO_REPO = (f"{REPO}/blob/", f"{REPO}/tree/", "https://raw.githubusercontent.com/plyline-flow/Plyline/")
README_LINK = re.compile(r'\]\(([^)\s]+)|\b(?:src|srcset|href)="([^"\s]+)"')
SCHEME = re.compile(r"[a-z][a-z0-9+.-]*:", re.I)


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, text=True, encoding="utf-8",
                          stdout=subprocess.PIPE).stdout


def show(commit, path):
    """The file as the commit has it"""
    return git("show", f"{commit}:{path}")


def version_in(init):
    found = VERSION_LINE.search(init)
    if not found:
        raise ValueError(f"no VERSION line in {INIT}")
    return found[1]


def numbers(version):
    """(X, Y, Z) of a release version, or None for anything else"""
    found = RELEASE.fullmatch(version)
    return tuple(map(int, found.groups())) if found else None


def newest(tags):
    """The version of the newest v<X.Y.Z> tag, or None when there is none"""
    versions = [tag[1:] for tag in tags if tag.startswith("v") and numbers(tag[1:])]
    return max(versions, key=numbers, default=None)


def version_problem(version, tags, published):
    """Why VERSION can't be released, or None"""
    if not numbers(version):
        return f"VERSION {version!r} isn't X.Y.Z: a release has no .dev or other suffix"
    before = newest(tags)
    if before and numbers(version) <= numbers(before):
        return f"VERSION {version} isn't above v{before}, the newest release tag: raise it in {INIT}"
    if published:
        return f"plyline {version} is already on PyPI, which takes each version only once: raise VERSION in {INIT}"
    return None


def on_pypi(version):
    try:
        with urllib.request.urlopen(PYPI.format(version), timeout=60):
            return True
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise


def installed_problems(version, rules, version_output, rules_output):
    """What is wrong with what an installed plyline printed for --version and rules"""
    problems = []
    if version_output.strip() != f"plyline {version}":
        problems.append(f"--version printed {version_output.strip()!r}, not 'plyline {version}'")
    # rules prints rules.md with print(), which adds a newline
    if rules_output != rules + "\n":
        problems.append(f"plyline rules doesn't print {RULES} as the release has it")
    return problems


def readme_problems(description, version, files):
    """What would lead nowhere on the release's PyPI page: a relative link, or a link into the repo that isn't
    pinned to the release's tag or names a file or folder the release doesn't have"""
    tag = f"v{version}"
    problems = []
    for found in README_LINK.finditer(description):
        target = found[1] or found[2]
        if not SCHEME.match(target):
            problems.append(f"the PyPI description has a relative link, which leads nowhere there: {target}")
            continue
        prefix = next((prefix for prefix in INTO_REPO if target.startswith(prefix)), None)
        if prefix is None:
            continue
        ref, _, path = target[len(prefix):].partition("/")
        path = path.partition("#")[0].rstrip("/")
        if ref != tag:
            problems.append(f"the PyPI description links to {ref}, not to {tag}: {target}")
        elif path not in files:
            problems.append(f"the PyPI description links to {path}, which {tag} won't have: {target}")
    return problems


def failures(unittest_output):
    """The FAIL: and ERROR: lines unittest wrote, one per failed test"""
    return re.findall(r"^(?:FAIL|ERROR): .*$", unittest_output, re.M)


def clean_env(**extra):
    """The environment without PYTHONPATH, which would let the installed command import plyline from elsewhere"""
    environ = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    return {**environ, **extra}


class Tool:
    """A throwaway place for uv tool install, so the install touches nothing of the person's own tools"""

    def __init__(self, folder):
        self.env = clean_env(UV_TOOL_DIR=str(folder / "tools"), UV_TOOL_BIN_DIR=str(folder / "bin"))
        self.executable = folder / "bin" / ("plyline.exe" if os.name == "nt" else "plyline")

    def install(self, *args):
        """Runs uv tool install with the given arguments and returns its exit code and output"""
        result = subprocess.run(["uv", "tool", "install", *args], env=self.env, text=True, encoding="utf-8",
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.returncode, result.stdout

    def run(self, *args):
        result = subprocess.run([str(self.executable), *args], env=self.env, text=True, encoding="utf-8",
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.stdout

    def problems(self, version, rules):
        return installed_problems(version, rules, self.run("--version"), self.run("rules"))
