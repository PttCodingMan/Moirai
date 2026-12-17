#!/usr/bin/env python3
"""update.py                    update Plyline to its latest release: the scripts in this folder,
                               and the rules in AGENTS.md or CLAUDE.md in the current directory
update.py --version X.Y.Z      update to that release instead

Run it from the root of your repo. To install Plyline in a repo that doesn't have it yet, run this there:
  curl -fsSL https://raw.githubusercontent.com/plyline-flow/Plyline/main/bin/update.py | python3 -
"""
# A first install reads this script from stdin, with no other script next to it, so it imports none of them.
# It only changes files, without git, so the update goes through the flow like any other change.
import io
import json
import os
import re
import sys
import tarfile
import urllib.error
import urllib.request
from pathlib import Path

# Overridden only by the tests, which serve fake releases from a local folder
LATEST_URL = os.environ.get("PLYLINE_LATEST_URL") or "https://api.github.com/repos/plyline-flow/Plyline/releases/latest"
ARCHIVES_URL = os.environ.get("PLYLINE_ARCHIVES_URL") or "https://github.com/plyline-flow/Plyline/archive/refs/tags"
DOWNLOAD_TIMEOUT_S = 60

START, END = "<!-- plyline:start -->", "<!-- plyline:end -->"
RULES_FILES = ("AGENTS.md", "CLAUDE.md")
# The section the rules were pasted as before they had markers
UNMARKED = re.compile(r"^## Plyline flow.*$", re.M)
NEXT_SECTION = re.compile(r"^## ", re.M)
# A line under the rules that sets a value for a script's variable, such as "- Integration branch (`BASE`): `beta`"
SETTING = re.compile(r"^(- .*\(`([A-Z][A-Z0-9_]*)`\): )(.*)$", re.M)
INSTALLED_VERSION = re.compile(r'^VERSION = "([^"]*)"', re.M)


class Failed(Exception):
    pass


def download(url):
    try:
        with urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT_S) as response:
            return response.read()
    except (urllib.error.URLError, OSError) as e:
        raise Failed(f"can't download {url}: {e}")


def latest_tag():
    try:
        return json.loads(download(LATEST_URL))["tag_name"]
    except (ValueError, KeyError):
        raise Failed(f"{LATEST_URL} doesn't name a release")


def release_files(tag):
    """The files directly in the release's bin/ by name, and its rules.md, from the tag's source archive"""
    url = f"{ARCHIVES_URL}/{tag}.tar.gz"
    scripts, rules = {}, None
    try:
        with tarfile.open(fileobj=io.BytesIO(download(url)), mode="r:gz") as tar:
            for member in tar.getmembers():
                # Every path starts with one folder named after the repo and the version
                path = member.name.split("/")[1:]
                if not member.isfile():
                    continue
                if len(path) == 2 and path[0] == "bin":
                    scripts[path[1]] = tar.extractfile(member).read()
                elif path == ["rules.md"]:
                    rules = tar.extractfile(member).read().decode("utf-8").replace("\r\n", "\n")
    except tarfile.TarError as e:
        raise Failed(f"{url} isn't a readable archive: {e}")
    if not scripts or rules is None:
        raise Failed(f"{url} has no bin/ or no rules.md, so it isn't a Plyline release")
    return scripts, rules


def installed_version(folder):
    plyline = folder / "plyline.py"
    found = plyline.is_file() and INSTALLED_VERSION.search(plyline.read_text("utf-8"))
    return found[1] if found else None


def scripts_folder():
    # Read from stdin, as on a first install, this script has no folder of its own
    me = Path(globals().get("__file__", "-"))
    return me.resolve().parent if me.is_file() else Path("scripts")


def rules_file(root):
    """The file that holds the rules, or else the one to add them to"""
    present = [root / name for name in RULES_FILES if (root / name).exists()]
    holding = [path for path in present if holds_rules(read(path)[0])]
    return (holding or present or [root / RULES_FILES[0]])[0]


def read(path):
    """A text file's content with \n line ends, and the line end it uses"""
    if not path.exists():
        return "", "\n"
    text = path.read_bytes().decode("utf-8")
    return text.replace("\r\n", "\n"), "\r\n" if "\r\n" in text else "\n"


def holds_rules(text):
    return START in text or END in text or bool(UNMARKED.search(text))


def keep_settings(block, old):
    """The new rules block with the values the old rules set, matched by variable name"""
    values = {found[2]: found[3] for found in SETTING.finditer(old)}
    return SETTING.sub(lambda found: found[1] + values.get(found[2], found[3]), block)


def with_rules(text, rules):
    """The file's text with the release's rules in place of the old ones, or added at the end"""
    block = f"{START}\n{rules.rstrip()}\n{END}"
    if START in text or END in text:
        begin, end = text.find(START), text.find(END)
        if text.count(START) != 1 or text.count(END) != 1 or end < begin:
            raise Failed(f"the file needs exactly one {START} line followed by one {END} line")
        end += len(END)
        return text[:begin] + keep_settings(block, text[begin:end]) + text[end:]
    heading = UNMARKED.search(text)
    if heading:
        after = NEXT_SECTION.search(text, heading.end())
        stop = after.start() if after else len(text)
        rest = "\n" + text[stop:] if after else ""
        return text[:heading.start()] + keep_settings(block, text[heading.start():stop]) + "\n" + rest
    if not text:
        return block + "\n"
    return text + ("\n" if text.endswith("\n") else "\n\n") + block + "\n"


def replace(path, data, mode=None):
    # Written beside the file and moved over it, so a file is never left half written
    temporary = path.with_name(path.name + ".plyline-new")
    temporary.write_bytes(data)
    if mode is not None:
        os.chmod(temporary, mode)
    os.replace(temporary, path)


def shown(path):
    return os.path.relpath(path).replace(os.sep, "/")


def parse(args):
    if not args:
        return None
    if len(args) == 2 and args[0] == "--version" and re.fullmatch(r"v?\d+\.\d+\.\d+", args[1]):
        return args[1].lstrip("v")
    raise Failed("usage: update.py [--version X.Y.Z]")


def main(args):
    asked = parse(args)
    folder = scripts_folder()
    tag = f"v{asked}" if asked else latest_tag()
    version = tag.lstrip("v")
    current = installed_version(folder)
    if current == version:
        print(f"Plyline {version} is already in {shown(folder)}/; nothing changed")
        return 0
    scripts, rules = release_files(tag)
    target = rules_file(Path.cwd())
    text, line_end = read(target)
    new_text = with_rules(text, rules).replace("\n", line_end)

    # Everything is downloaded and checked before the first file changes
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in scripts.items():
        replace(folder / name, data, 0o755)
    replace(target.resolve(), new_text.encode("utf-8"))

    if current:
        print(f"Updated Plyline {current} -> {version}: {len(scripts)} files in {shown(folder)}/ "
              f"and the rules in {target.name}")
    else:
        print(f"Installed Plyline {version} in {shown(folder)}/ and its rules in {target.name}.")
        print(f"Next, check what the setup will do: {shown(folder)}/setup.py --dry-run")
    return 0


if __name__ == "__main__":
    # Read line by line by agents, often from a pipe; Windows would otherwise write its code page
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", newline="\n", line_buffering=True)
    try:
        sys.exit(main(sys.argv[1:]))
    except Failed as e:
        sys.exit(f"update.py: {e}; no file changed")
