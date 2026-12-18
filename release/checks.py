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
