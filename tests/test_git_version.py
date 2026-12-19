"""An old git ends every command that uses git with 8 and the version it needs, before anything is written"""
import os
import shutil
import sys
import unittest

from support import PlylineTest, git

# Says it is the version in FAKE_VERSION and hands everything else to the real git
SHIM = '''#!/bin/sh
if [ "$1" = "--version" ]; then echo "git version $FAKE_VERSION"; exit; fi
exec "{git}" "$@"
'''


@unittest.skipIf(sys.platform == "win32", "Windows starts only a git.exe, not a script in its place")
class GitVersionTest(PlylineTest):
    def setUp(self):
        super().setUp()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        shim = self.bin / "git"
        shim.write_text(SHIM.format(git=shutil.which("git")))
        shim.chmod(0o755)

    def with_git(self, version, *args):
        path = f"{self.bin}{os.pathsep}{os.environ['PATH']}"
        return self.plyline(self.main, *args, env={"PATH": path, "FAKE_VERSION": version})

    def test_init_with_an_old_git_writes_nothing(self):
        before = git(self.main, "config", "--local", "--list")
        result = self.with_git("2.30.9", "init", "--base", "other", "--rules")
        self.assertExit(result, 8, "plyline needs git 2.31 or later; this is git version 2.30.9")
        self.assertEqual(git(self.main, "config", "--local", "--list"), before)
        self.assertFalse((self.main / "AGENTS.md").exists())

    def test_start_with_an_old_git_registers_nothing(self):
        before = self.refs()
        self.assertExit(self.with_git("1.99.0", "start", "feat/x", "X", "x"), 8, "needs git 2.31 or later")
        self.assertEqual(self.refs(), before)

    def test_supported_versions_pass(self):
        for version in ("2.31.0", "2.39.5 (Apple Git-154)", "2.47.1.windows.1", "2.100.0", "3.0.0"):
            with self.subTest(version=version):
                self.assertExit(self.with_git(version, "list"), 0)

    def test_rules_needs_no_git(self):
        self.assertExit(self.with_git("2.30.9", "rules"), 0)


if __name__ == "__main__":
    unittest.main()
