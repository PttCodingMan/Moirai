# How wait.py checks CI files and tests

Part of the [GitHub and GitLab flow](forge.md) docs.

Before it marks the PR ready, `wait.py` compares the PR with `beta`. A PR runs the CI files and tests it brings, so an agent could make its own PR green by changing them. `wait.py` checks two things, and on either one it turns auto-merge off, makes the PR a draft again and stops:

- A change under `RISK_PATHS`, or a test file that lost lines (the changes `promote.py` marks, see [Trying and promoting](promote.md)), needs a reason on record. `wait.py` ends with 11 and prints the files, the names of any tests removed, and a command such as `plyline/pr-line.py 123 Risk "1a2b3c4d <reason>"`. The agent writes why the PR needs these changes into that `Risk:` line of the PR body and runs `wait.py` again. Nobody has to answer, and `promote.py` shows the reason to the person who promotes the change.
- A PR that removes more tests than it adds, or adds a marker that skips tests or runs only some, such as `@pytest.mark.skip`, `it.only(` or `#[ignore]`, needs a person. A call that skips from inside a test, such as `self.skipTest(`, `pytest.skip(` or `this.skip()`, counts too, wherever it stands in the line. After its Risk line, `wait.py` ends with 10 and prints the tests removed, the markers added, and the command a person runs to approve them. The approval is a PR comment `plyline-approved <hash>` from an account that can write to the repo, or on GitLab a note from a Developer or higher.

By default `RISK_PATHS` holds the CI files, `plyline/`, and the files that only configure a test runner: `conftest.py`, `pytest.ini`, `jest.config.*` and `vitest.config.*`, at any depth. One line in them, such as `collect_ignore_glob = ["tests/*"]` in a `conftest.py`, can make CI test nothing. `pyproject.toml`, `setup.cfg`, `tox.ini`, `package.json` and a `Makefile` can do the same, but they aren't in the default because every dependency bump would need a Risk line. Add the ones your tests read to `RISK_PATHS` (see [Settings](settings.md) and [Limits](limits.md)).

`wait.py` counts tests by the lines that declare them, at the start of a line, in Python (`def test…`), JavaScript and TypeScript (`it(`, `test(`, `it.each`, `test.concurrent`), Go (`func Test…`), Java and Kotlin (`@Test`, `@ParameterizedTest`), Rust (`#[test]`, `#[tokio::test]`) and Ruby (`it `, `def test_`, `test "…" do`). It counts across the whole PR, so a test moved to another file nets out, a deleted test file loses all its tests, and a test commented out counts as removed. Test files in other languages, such as C#, PHP, Swift or C++, only go on record.

Each hash covers the PR's own changes to the files it names. An update from `beta` keeps it, even one that changes other lines of those files, and so do new tests in other files. Another change to those files, or another file found, needs a new Risk line or approval. Two kinds of change go through without either:

- Changes `main` made itself, as in the PR `hotfix.py` opens to bring a hotfix into `beta`. A file is left out when the head has it as `main` has it and `main` changed it since `beta` last took in `main`. A file that only happens to match `main` still counts, so deleting a test `main` never had, or taking a test back to `main`'s version while `beta` has newer tests, still stops.
- A revert of a PR that is in `beta` but not yet in `main`. A file is left out when such a PR changed it and the head has every file that PR changed as it was before the PR. So `git revert -m 1 <merge commit>` goes through, but deleting a PR's tests while its code stays doesn't.

`wait.py` looks again each time the head changes while it waits. Right after a push, GitHub and GitLab may still show the PR's previous commit; `wait.py` waits until the PR shows the commit its branch holds before it checks the PR or marks it ready.

Whenever `wait.py` ends before the PR merged, it turns auto-merge off, so a later push can't merge without going through it.
