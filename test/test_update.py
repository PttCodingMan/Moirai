"""update.py against fake releases in a local folder, the way it runs in a user's repo; nothing reaches GitHub."""
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

from support import BIN, ROOT, _remove_read_only, load

START, END = "<!-- plyline:start -->", "<!-- plyline:end -->"

RULES_1 = """## Plyline flow (one)

**Branches**

- Integration branch (`BASE`): `beta`
- Production branch (`PROD`): `main`

Run `plyline/start.py` first.
"""

# The next release moves the settings and adds one, so they can't be matched by their position
RULES_2 = """## Plyline flow (two)

**Branches**

- Production branch (`PROD`): `main`
- Integration branch (`BASE`): `beta`
- Paths to read first (`RISK_PATHS`): `.github/ plyline/`

Run `plyline/start.py` first, then work.
"""


class UpdateTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        handler = "onexc" if sys.version_info >= (3, 12) else "onerror"
        self.addCleanup(shutil.rmtree, self.dir, **{handler: _remove_read_only})
        self.releases = self.dir / "releases"
        self.releases.mkdir()
        self.repo = self.dir / "repo"
        self.repo.mkdir()
        self.env = {**os.environ,
                    "PLYLINE_LATEST_URL": (self.releases / "latest.json").as_uri(),
                    "PLYLINE_ARCHIVES_URL": self.releases.as_uri()}

    def scripts(self, version):
        """The files of a release's bin/"""
        return {"plyline.py": f'VERSION = "{version}"\n'.encode(), "start.py": f"# start {version}\n".encode(),
                "update.py": (BIN / "update.py").read_bytes(), "watch.py": f"# watch {version}\n".encode()}

    def release(self, version, rules, latest=False, scripts=None):
        """A tag's source archive as GitHub serves it, holding the real update.py"""
        top = f"Plyline-{version}"
        files = {
            **{f"bin/{name}": data for name, data in (scripts or self.scripts(version)).items()},
            "bin/__pycache__/plyline.cpython-39.pyc": b"cache",
            "rules.md": rules.encode(),
            "README.md": b"readme",
            "test/test_start.py": b"test",
        }
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            for name, data in files.items():
                info = tarfile.TarInfo(f"{top}/{name}")
                info.size = len(data)
                info.mode = 0o644
                tar.addfile(info, io.BytesIO(data))
        (self.releases / f"v{version}.tar.gz").write_bytes(buffer.getvalue())
        if latest:
            (self.releases / "latest.json").write_text(json.dumps({"tag_name": f"v{version}"}))

    def run_update(self, command, stdin=b""):
        r = subprocess.run(command, cwd=self.repo, env=self.env, input=stdin,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return r.returncode, r.stdout.decode("utf-8")

    def install(self, *args):
        """As curl ... | python3 - runs it: read from stdin in the repo's root"""
        return self.run_update([sys.executable, "-", *args], (BIN / "update.py").read_bytes())

    def update(self, *args):
        return self.run_update([sys.executable, str(self.repo / "plyline" / "update.py"), *args])

    def files(self):
        return {str(p.relative_to(self.repo)): p.read_bytes() for p in sorted(self.repo.rglob("*")) if p.is_file()}

    def text(self, name):
        return (self.repo / name).read_text("utf-8")

    def assertDone(self, result, text=""):
        self.assertEqual(result[0], 0, result[1])
        self.assertIn(text, result[1])

    def assertFailed(self, result, text=""):
        self.assertNotEqual(result[0], 0, result[1])
        self.assertIn(text, result[1])


class InstallTest(UpdateTest):
    def test_installs_the_latest_release_scripts_into_plyline(self):
        self.release("1.0.0", RULES_1)
        self.release("1.1.0", RULES_2, latest=True)
        result = self.install()
        self.assertDone(result, "plyline/setup.py --dry-run")
        self.assertIn("Added: plyline.py, start.py, update.py, watch.py\n", result[1])
        scripts = self.repo / "plyline"
        self.assertEqual(sorted(p.name for p in scripts.iterdir()), ["plyline.py", "start.py", "update.py", "watch.py"])
        self.assertEqual((scripts / "plyline.py").read_text(), 'VERSION = "1.1.0"\n')
        if os.name != "nt":
            self.assertTrue(all(os.access(p, os.X_OK) for p in scripts.iterdir()))

    def test_installs_the_folder_readme_without_making_it_executable(self):
        self.release("1.0.0", RULES_1, latest=True, scripts={**self.scripts("1.0.0"), "README.md": b"# plyline/\n"})
        self.assertDone(self.install())
        folder = self.repo / "plyline"
        self.assertEqual((folder / "README.md").read_bytes(), b"# plyline/\n")
        if os.name != "nt":
            self.assertFalse(os.access(folder / "README.md", os.X_OK))
            self.assertTrue(os.access(folder / "start.py", os.X_OK))

    def test_appends_the_rules_to_agents_md_keeping_what_it_held(self):
        self.release("1.0.0", RULES_1, latest=True)
        (self.repo / "AGENTS.md").write_text("# Ours\n\nKeep this.\n")
        self.assertDone(self.install())
        self.assertEqual(self.text("AGENTS.md"), f"# Ours\n\nKeep this.\n\n{START}\n{RULES_1}{END}\n")

    def test_appends_to_claude_md_when_there_is_no_agents_md(self):
        self.release("1.0.0", RULES_1, latest=True)
        (self.repo / "CLAUDE.md").write_text("# Ours")
        self.assertDone(self.install(), "CLAUDE.md")
        self.assertEqual(self.text("CLAUDE.md"), f"# Ours\n\n{START}\n{RULES_1}{END}\n")
        self.assertFalse((self.repo / "AGENTS.md").exists())

    def test_creates_agents_md_when_there_is_neither(self):
        self.release("1.0.0", RULES_1, latest=True)
        self.assertDone(self.install(), "AGENTS.md")
        self.assertEqual(self.text("AGENTS.md"), f"{START}\n{RULES_1}{END}\n")

    def symlink(self, link, target):
        try:
            (self.repo / link).symlink_to(target)
        except OSError:
            self.skipTest("this system can't make symlinks")

    def test_adds_the_rules_once_when_claude_md_links_to_agents_md(self):
        self.release("1.0.0", RULES_1, latest=True)
        (self.repo / "AGENTS.md").write_text("# Ours\n")
        self.symlink("CLAUDE.md", "AGENTS.md")
        self.assertDone(self.install())
        self.assertEqual(self.text("AGENTS.md").count(START), 1)
        self.assertTrue((self.repo / "CLAUDE.md").is_symlink())

    def test_writes_through_a_claude_md_symlink(self):
        self.release("1.0.0", RULES_1, latest=True)
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "agents.md").write_text("# Ours\n")
        # Windows doesn't follow a link whose target is written with /
        self.symlink("CLAUDE.md", Path("docs", "agents.md"))
        self.assertDone(self.install(), "CLAUDE.md")
        self.assertTrue((self.repo / "CLAUDE.md").is_symlink())
        self.assertFalse((self.repo / "AGENTS.md").exists())
        self.assertEqual(self.text("docs/agents.md"), f"# Ours\n\n{START}\n{RULES_1}{END}\n")

    def test_installs_the_version_asked_for(self):
        self.release("1.0.0", RULES_1)
        self.release("1.1.0", RULES_2, latest=True)
        self.assertDone(self.install("--version", "1.0.0"))
        self.assertEqual((self.repo / "plyline" / "plyline.py").read_text(), 'VERSION = "1.0.0"\n')
        self.assertIn("(one)", self.text("AGENTS.md"))

    def test_an_unknown_version_changes_nothing(self):
        self.release("1.0.0", RULES_1, latest=True)
        (self.repo / "AGENTS.md").write_text("# Ours\n")
        before = self.files()
        self.assertFailed(self.install("--version", "9.9.9"), "v9.9.9")
        self.assertEqual(self.files(), before)
        self.assertFalse((self.repo / "plyline").exists())

    def test_a_failed_download_changes_nothing(self):
        (self.repo / "AGENTS.md").write_text("# Ours\n")
        before = self.files()
        self.assertFailed(self.install(), "latest.json")
        self.assertEqual(self.files(), before)
        self.assertFalse((self.repo / "plyline").exists())

    def test_an_archive_without_rules_changes_nothing(self):
        self.release("1.0.0", RULES_1, latest=True)
        with tarfile.open(self.releases / "v1.0.0.tar.gz", "w:gz") as tar:
            data = b'VERSION = "1.0.0"\n'
            info = tarfile.TarInfo("Plyline-1.0.0/bin/plyline.py")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        self.assertFailed(self.install(), "rules.md")
        self.assertEqual(self.files(), {})

    def test_a_malformed_version_is_refused(self):
        self.assertFailed(self.install("--version", "latest"), "X.Y.Z")


class UpdateFromInstallTest(UpdateTest):
    def setUp(self):
        super().setUp()
        self.release("1.0.0", RULES_1, latest=True)
        (self.repo / "AGENTS.md").write_text("# Ours\n")
        self.assertDone(self.install())
        self.release("1.1.0", RULES_2, latest=True)

    def test_replaces_only_the_marked_rules(self):
        with (self.repo / "AGENTS.md").open("a") as f:
            f.write("\n## After\n\nAlso ours.\n")
        self.assertDone(self.update(), "1.0.0 -> 1.1.0")
        self.assertEqual(self.text("AGENTS.md"), f"# Ours\n\n{START}\n{RULES_2}{END}\n\n## After\n\nAlso ours.\n")

    def test_makes_plyline_hold_exactly_the_release_scripts(self):
        scripts = self.scripts("1.2.0")
        del scripts["watch.py"]
        self.release("1.2.0", RULES_2, latest=True, scripts={**scripts, "risk.py": b"# risk\n"})
        (self.repo / "plyline" / "mine.sh").write_text("not from the release")
        result = self.update()
        self.assertDone(result, "Added: risk.py\n")
        self.assertIn("Deleted: mine.sh, watch.py\n", result[1])
        folder = self.repo / "plyline"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["plyline.py", "risk.py", "start.py", "update.py"])
        self.assertEqual((folder / "start.py").read_text(), "# start 1.2.0\n")

    def test_changes_nothing_when_already_at_that_version(self):
        self.assertDone(self.update("--version", "1.0.0"), "already")
        before = self.files()
        self.assertDone(self.update("--version", "1.0.0"), "already")
        self.assertEqual(self.files(), before)

    def test_keeps_the_values_of_the_settings_by_their_name(self):
        agents = self.repo / "AGENTS.md"
        agents.write_text(self.text("AGENTS.md").replace("`beta`", "`develop`").replace("`main`", "`release`"))
        self.assertDone(self.update())
        rules = self.text("AGENTS.md")
        self.assertIn("- Production branch (`PROD`): `release`\n- Integration branch (`BASE`): `develop`\n", rules)
        self.assertIn("- Paths to read first (`RISK_PATHS`): `.github/ plyline/`\n", rules)
        self.assertIn("(two)", rules)

    def test_keeps_a_setting_the_last_release_added(self):
        self.assertDone(self.update())
        agents = self.repo / "AGENTS.md"
        agents.write_text(self.text("AGENTS.md").replace("`.github/ plyline/`", "`.github/ tools/`"))
        self.release("1.2.0", RULES_1.replace("first.", "first.\n\n- Paths to read first (`RISK_PATHS`): `x`"),
                     latest=True)
        self.assertDone(self.update())
        self.assertIn("- Paths to read first (`RISK_PATHS`): `.github/ tools/`", self.text("AGENTS.md"))

    def test_the_first_update_of_an_install_without_risky_paths_brings_the_release_default(self):
        # Releases up to 0.4.0 have no Risky paths line, so their installs take whatever default the release has
        self.release("1.2.0", RULES_2.replace("`.github/ plyline/`", "`.github/ plyline/ conftest.py`"), latest=True)
        self.assertDone(self.update(), "1.0.0 -> 1.2.0")
        self.assertIn("- Paths to read first (`RISK_PATHS`): `.github/ plyline/ conftest.py`\n", self.text("AGENTS.md"))

    def test_keeps_windows_line_endings(self):
        agents = self.repo / "AGENTS.md"
        agents.write_bytes(agents.read_bytes().replace(b"\n", b"\r\n"))
        self.assertDone(self.update())
        data = agents.read_bytes()
        self.assertIn(b"(two)\r\n", data)
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))

    def test_unpaired_markers_change_nothing(self):
        agents = self.repo / "AGENTS.md"
        agents.write_text(self.text("AGENTS.md").replace(END, ""))
        before = self.files()
        self.assertFailed(self.update(), END)
        self.assertEqual(self.files(), before)


class MoveFromScriptsTest(UpdateTest):
    """An install from before update.py, with the scripts in scripts/ next to the project's own"""

    def setUp(self):
        super().setUp()
        self.release("1.0.0", RULES_1)
        self.release("1.1.0", RULES_2, latest=True)
        scripts = self.repo / "scripts"
        scripts.mkdir()
        for name, data in self.scripts("1.0.0").items():
            (scripts / name).write_bytes(data)
        (scripts / "deploy.sh").write_text("ours")
        (self.repo / "AGENTS.md").write_text(f"# Ours\n\n{RULES_1.replace('plyline/', 'scripts/')}")
        workflows = self.repo / ".github" / "workflows"
        workflows.mkdir(parents=True)
        (workflows / "watch.yml").write_text("    steps:\n      - run: scripts/watch.py\n")
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "notes.md").write_text("Deploy with scripts/deploy.sh.\nThen run scripts/start.py\n")

    def test_moves_plyline_out_of_scripts_and_leaves_the_rest(self):
        self.assertDone(self.install())
        self.assertEqual(sorted(p.name for p in (self.repo / "scripts").iterdir()), ["deploy.sh"])
        self.assertEqual((self.repo / "plyline" / "plyline.py").read_text(), 'VERSION = "1.1.0"\n')
        self.assertIn(f"{START}\n{RULES_2}{END}", self.text("AGENTS.md"))

    def test_points_the_watch_workflow_at_plyline(self):
        self.assertDone(self.install())
        self.assertEqual(self.text(".github/workflows/watch.yml"), "    steps:\n      - run: plyline/watch.py\n")

    def test_lists_what_still_points_at_the_moved_scripts(self):
        result = self.install()
        self.assertDone(result, "docs/notes.md:2: Then run scripts/start.py\n")
        self.assertNotIn("deploy.sh", result[1])
        self.assertNotIn("AGENTS.md:", result[1])

    def test_an_installed_release_that_cant_be_found_changes_nothing(self):
        (self.repo / "scripts" / "plyline.py").write_text('VERSION = "0.9.0"\n')
        before = self.files()
        self.assertFailed(self.install(), "v0.9.0")
        self.assertEqual(self.files(), before)


class ConvertTest(UpdateTest):
    def test_replaces_an_unmarked_plyline_section_keeping_its_settings(self):
        self.release("1.1.0", RULES_2, latest=True)
        old = RULES_1.replace("`beta`", "`develop`")
        (self.repo / "AGENTS.md").write_text(f"# Ours\n\n{old}\n## After\n\nAlso ours.\n")
        self.assertDone(self.install())
        expected = RULES_2.replace("`beta`", "`develop`")
        self.assertEqual(self.text("AGENTS.md"), f"# Ours\n\n{START}\n{expected}{END}\n\n## After\n\nAlso ours.\n")

    def test_replaces_an_unmarked_plyline_section_at_the_end(self):
        self.release("1.1.0", RULES_2, latest=True)
        (self.repo / "AGENTS.md").write_text(f"# Ours\n\n{RULES_1}")
        self.assertDone(self.install())
        self.assertEqual(self.text("AGENTS.md"), f"# Ours\n\n{START}\n{RULES_2}{END}\n")

    def test_updates_the_file_that_holds_the_rules(self):
        self.release("1.1.0", RULES_2, latest=True)
        (self.repo / "AGENTS.md").write_text("# Ours\n")
        (self.repo / "CLAUDE.md").write_text(f"# Also ours\n\n{RULES_1}")
        self.assertDone(self.install(), "CLAUDE.md")
        self.assertEqual(self.text("AGENTS.md"), "# Ours\n")
        self.assertIn(f"{START}\n{RULES_2}{END}", self.text("CLAUDE.md"))



class ShippedRulesTest(unittest.TestCase):
    def test_state_the_risky_paths_the_scripts_use_by_default(self):
        rules = (ROOT / "rules.md").read_text("utf-8")
        default = load("risk").RISK_PATHS
        self.assertIn(f"(`RISK_PATHS`): `{default}`\n", rules)
        self.assertIn(f"If the risky paths above aren't `{default}`,", rules)

if __name__ == "__main__":
    unittest.main()
