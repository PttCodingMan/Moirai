"""smoke.py: after a release, installs Plyline into an empty folder with the command from docs/forge.md, as a new user
does, and checks that it got the release just published and that start.py doesn't offer a newer one."""
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
RELEASE = "repos/plyline-flow/Plyline/releases/latest"
MAIN_VERSION = "https://raw.githubusercontent.com/plyline-flow/Plyline/main/bin/plyline.py"
VERSION = re.compile(r'^VERSION = "([^"]*)"', re.M)


def install_command():
    """The install command as docs/forge.md gives it"""
    text = (ROOT / "docs" / "forge.md").read_text()
    return re.search(r"^\s*(curl -fsSL \S+/bin/update\.py \| python3 -)$", text, re.M)[1]


def main():
    problems = []
    latest = json.loads(subprocess.run(["gh", "api", RELEASE], check=True, stdout=subprocess.PIPE).stdout)["tag_name"]
    with urllib.request.urlopen(MAIN_VERSION, timeout=60) as response:
        on_main = VERSION.search(response.read().decode())[1]
    folder = Path(tempfile.mkdtemp(prefix="plyline-smoke-"))
    # Without pipefail a failed download would pass: python3 runs the empty script and exits with 0
    install = subprocess.run(["bash", "-o", "pipefail", "-c", install_command()], cwd=folder, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(install.stdout, end="")
    if install.returncode != 0:
        sys.exit(f"the install command exited with {install.returncode}")
    installed = VERSION.search((folder / "plyline" / "plyline.py").read_text())[1]
    print(f"latest release {latest}, VERSION on main {on_main}, installed {installed}")
    if not latest == f"v{on_main}" == f"v{installed}":
        problems.append("the latest release, main and the installed scripts don't name the same version")
    if not (folder / "AGENTS.md").read_text().count("<!-- plyline:start -->") == 1:
        problems.append("AGENTS.md didn't get the rules")
    notice = subprocess.run([sys.executable, "-c", "import start; print(start.newer_release())"],
                            cwd=folder / "plyline", text=True, stdout=subprocess.PIPE, check=True).stdout.strip()
    if notice != "None":
        problems.append(f"start.py offers a newer release: {notice}")
    for problem in problems:
        print(f"FAIL: {problem}")
    print("pass" if not problems else f"{len(problems)} failed; files in {folder}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
