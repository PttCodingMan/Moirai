"""Runs one share of the tests, so CI can run the shares in parallel jobs: shard.py <share> <shares> [directory]

Starting processes is slow on Windows and every test starts dozens of git processes, so one Windows job takes
several times as long as the same tests on Linux. The tests are sorted by name and dealt out in turn, so each runs
in exactly one share and a new test file needs no change to CI."""
import sys
import unittest
from pathlib import Path


def flatten(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from flatten(test)
        else:
            yield test


def share(tests, number, count):
    """The tests share <number> of <count> runs, counted from 1"""
    return sorted(tests, key=lambda test: test.id())[number - 1::count]


def main():
    args = sys.argv[1:]
    if len(args) not in (2, 3) or not all(arg.isdecimal() for arg in args[:2]):
        sys.exit(__doc__.splitlines()[0])
    number, count = int(args[0]), int(args[1])
    if not 1 <= number <= count:
        sys.exit(f"share {number} of {count} doesn't exist")
    directory = Path(args[2]).resolve() if len(args) == 3 else Path(__file__).resolve().parent
    found = list(flatten(unittest.defaultTestLoader.discover(str(directory), top_level_dir=str(directory))))
    mine = share(found, number, count)
    print(f"share {number} of {count}: {len(mine)} of {len(found)} tests", flush=True)
    # unittest's own output names tests differently from one Python version to the next
    print("".join(f"  {test.id()}\n" for test in mine), end="", flush=True)
    result = unittest.TextTestRunner().run(unittest.TestSuite(mine))
    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
