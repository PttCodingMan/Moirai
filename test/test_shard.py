"""shard.py: CI runs the tests in parallel shares, and every test must run in exactly one of them"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SHARD = Path(__file__).resolve().parent / "shard.py"

# Each test writes its name to the log, so the test can see which ones a share ran
TESTS = '''
import os
import unittest


class {name}(unittest.TestCase):
    def ran(self):
        with open(os.environ["SHARD_LOG"], "a") as log:
            log.write(self.id() + "\\n")
{methods}
'''


def method(name, passes):
    return f"\n    def {name}(self):\n        self.ran()\n        self.assertTrue({passes})\n"


class ShardTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.log = self.dir / "log"

    def write(self, file, name, methods):
        (self.dir / file).write_text(TESTS.format(name=name, methods="".join(methods)))

    def shard(self, *args):
        r = subprocess.run([sys.executable, str(SHARD), *args], env={**os.environ, "SHARD_LOG": str(self.log)},
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return r.returncode, r.stdout.decode("utf-8")

    def ran(self):
        text = self.log.read_text() if self.log.exists() else ""
        self.log.write_text("")
        return text.split()

    def test_the_shares_run_every_test_once_and_fail_only_where_a_test_fails(self):
        self.write("test_a.py", "A", [method(f"test_{i}", True) for i in range(5)])
        self.write("test_b.py", "B", [method("test_0", True), method("test_breaks", False), method("test_2", True)])
        everything = []
        codes = []
        for number in ("1", "2", "3"):
            code, out = self.shard(number, "3", str(self.dir))
            self.assertIn(f"share {number} of 3:", out)
            codes.append(code)
            everything += self.ran()
        self.assertEqual(len(everything), 8)
        self.assertEqual(len(set(everything)), 8)
        self.assertEqual(sorted(codes), [0, 0, 1])

    def test_the_shares_are_even(self):
        self.write("test_a.py", "A", [method(f"test_{i}", True) for i in range(9)])
        self.write("test_b.py", "B", [method(f"test_{i}", True) for i in range(1)])
        counts = []
        for number in ("1", "2", "3", "4"):
            code, out = self.shard(number, "4", str(self.dir))
            self.assertEqual(code, 0, out)
            counts.append(len(self.ran()))
        self.assertEqual(sorted(counts), [2, 2, 3, 3])

    def test_a_file_that_doesnt_import_still_fails_a_share(self):
        (self.dir / "test_broken.py").write_text("import no_such_module\n")
        codes = [self.shard(number, "2", str(self.dir))[0] for number in ("1", "2")]
        self.assertEqual(sorted(codes), [0, 1])

    def test_refuses_a_share_that_doesnt_exist(self):
        for args in (["0", "4"], ["5", "4"], ["x", "4"], ["1"], ["²", "4"]):
            code, out = self.shard(*args, str(self.dir))
            self.assertNotEqual(code, 0, args)
        self.assertEqual(self.ran(), [])


if __name__ == "__main__":
    unittest.main()
