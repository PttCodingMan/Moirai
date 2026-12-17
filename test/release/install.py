"""Installing the release before the candidate as its users have it, and checking what updating it leaves."""
import os
import re
import subprocess
import sys
from pathlib import Path

START, END = "<!-- plyline:start -->", "<!-- plyline:end -->"
SETTING = re.compile(r"^- .*\(`([A-Z][A-Z0-9_]*)`\): (.*)$", re.M)
# A project's own text in its AGENTS.md, which installing and updating must leave alone
OWN_TEXT = "# Plyline release check\n\nThis repo's own notes, above the rules.\n"


def install_previous(releases, repo):
    """Installs the previous release into repo the way its users did; returns the folder its scripts are in"""
    previous = releases.previous
    (repo / "AGENTS.md").write_text(OWN_TEXT)
    updater = releases.file(previous, "bin/update.py")
    if updater:
        # As the curl command in its docs: update.py read from stdin
        run_update(releases, repo, ["--version", previous.version], stdin=updater)
        return Path("plyline")
    # Releases before update.py were copied by hand into scripts/, with the rules pasted at the end of AGENTS.md
    folder = repo / "scripts"
    folder.mkdir()
    for name, data in releases.scripts(previous).items():
        (folder / name).write_bytes(data)
        os.chmod(folder / name, 0o755)
    rules = releases.file(previous, "rules.md").decode("utf-8")
    (repo / "AGENTS.md").write_text(f"{OWN_TEXT}\n{rules}")
    return Path("scripts")


def run_update(releases, repo, args, stdin=None, script=None):
    """Runs update.py in repo against the local releases: the installed one, or the given content from stdin"""
    command = [sys.executable, str(script)] if script else [sys.executable, "-"]
    r = subprocess.run([*command, *args], cwd=repo, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       env={**os.environ, **releases.env})
    if r.returncode != 0:
        raise AssertionError(f"update.py exited with {r.returncode}:\n{r.stdout.decode()}")
    return r.stdout.decode()


def upgrade(releases, repo):
    """Updates the previous release in repo to the candidate, as docs/upgrading.md and docs/setup.md say"""
    installed = repo / "plyline" / "update.py"
    if installed.is_file():
        return run_update(releases, repo, [], script=installed)
    return run_update(releases, repo, [], stdin=releases.file(releases.candidate, "bin/update.py"))


def settings(text):
    return dict(SETTING.findall(text))


def upgrade_problems(releases, repo, rules_before):
    """What the update left wrong in repo: the scripts, the old folder and the rules"""
    problems = []
    expected = releases.scripts(releases.candidate)
    folder = repo / "plyline"
    present = sorted(path.name for path in folder.iterdir() if path.is_file())
    if present != sorted(expected):
        problems.append(f"plyline/ holds {present}, the release {sorted(expected)}")
    problems += [f"plyline/{name} differs from the release's" for name in sorted(expected)
                 if (folder / name).is_file() and (folder / name).read_bytes() != expected[name]]
    problems += [f"plyline/{name} isn't executable" for name in sorted(expected)
                 if name.endswith(".py") and (folder / name).is_file() and not os.access(folder / name, os.X_OK)]
    old = releases.scripts(releases.previous)
    left = [name for name in sorted(old) if (repo / "scripts" / name).is_file()]
    if left:
        problems.append(f"scripts/ still holds the previous release's {left}")
    text = (repo / "AGENTS.md").read_text()
    if text.count(START) != 1 or text.count(END) != 1:
        problems.append(f"AGENTS.md doesn't hold the rules between one {START} and one {END}")
        return problems
    if not text.startswith(OWN_TEXT):
        problems.append("AGENTS.md lost the project's own text above the rules")
    block = text[text.index(START) + len(START):text.index(END)].strip()
    rules = releases.file(releases.candidate, "rules.md").decode("utf-8")
    kept = settings(rules_before)
    wanted = SETTING.sub(lambda found: found[0][:found.start(2) - found.start(0)] + kept.get(found[1], found[2]),
                         rules).strip()
    if block != wanted:
        problems.append("the rules in AGENTS.md aren't the release's with the previous settings")
    return problems
