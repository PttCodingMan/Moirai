"""check.py github|gitlab [<commit>]: the release check, on a real GitHub or GitLab, of a commit of this repo
(origin/beta by default). See docs/release.md.

It serves the commit as the next release from a local folder, installs the latest release into a test repo, updates
it to the commit and runs the scenarios in scenarios.py, one after another. The first failure stops the run and
leaves the repo as it is, for a look; the next run starts the repo over. On GitLab it needs the variables
gitlab_env.py up prints. The folder of the run, with every script's output in scripts.log, is printed at the start.
"""
import sys
import tempfile
import time
import traceback
from pathlib import Path

import candidate
import scenarios
from forges import FORGES, Failed


def main(args):
    if not 1 <= len(args) <= 2 or args[0] not in FORGES:
        sys.exit(__doc__.splitlines()[0])
    forge = FORGES[args[0]]()
    root = Path(tempfile.mkdtemp(prefix=f"plyline-release-{args[0]}-"))
    releases = candidate.prepare(args[1] if len(args) == 2 else "origin/beta", root / "releases")
    print(f"Checking {releases.candidate.commit[:7]} as {releases.candidate.version} on {forge.NAME}, "
          f"updated from {releases.previous.version}; output in {root}", flush=True)
    results = []
    problem = candidate.version_problem(releases)
    results.append(("version", "FAIL" if problem else "pass", problem or ""))
    flow = scenarios.Flow(forge, releases, root)
    failed = False
    for scenario in scenarios.SCENARIOS:
        if failed:
            results.append((scenario.__name__, "not run", ""))
            continue
        print(f"== {scenario.__name__}: {scenario.__doc__.splitlines()[0]}", flush=True)
        began = time.time()
        try:
            scenario(flow)
        except Failed as e:
            failed = True
            results.append((scenario.__name__, "FAIL", str(e)))
        except Exception:
            failed = True
            results.append((scenario.__name__, "FAIL", traceback.format_exc()))
        else:
            results.append((scenario.__name__, "pass", f"{(time.time() - began) / 60:.1f}m"))
    print()
    for name, outcome, detail in results:
        print(f"{outcome:8} {name}" + (f": {detail}" if detail and outcome != "FAIL" else ""))
    for name, outcome, detail in results:
        if outcome == "FAIL":
            print(f"\n{name}:\n{detail}")
    return 0 if all(outcome == "pass" for _, outcome, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
