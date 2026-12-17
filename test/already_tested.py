"""Tells CI whether a commit pushed to beta holds code a green check already tested: already_tested.py <sha> <check>

Exits with 0 when it does, so CI can skip the tests and still report the check, and with 1 when it doesn't or GitHub
can't tell. A PR merges into beta only once it is up to date and green, so the merge usually has the tree its head was
tested with; with the merge queue on, beta takes the very commit the queue tested. Retesting it only repeats a run.
Comparing trees, not trusting that rule, means a commit that differs in any way is tested."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
import plyline  # noqa: E402


def tree(sha, api):
    return api(f"git/commits/{sha}")["tree"]["sha"]


def green(sha, check, api):
    # A rerun lists another run of the check on the same commit; one success means that tree passed
    return any(run["conclusion"] == "success" for run in api(f"commits/{sha}/check-runs?check_name={check}")["check_runs"])


def tested_by(sha, check, api):
    """The commit whose green check covers the tree of sha, or None. The commit itself comes first: the merge queue
    tested it. Then the heads of the PRs that brought it, so squash and rebase merges count too."""
    if green(sha, check, api):
        return sha
    own = tree(sha, api)
    for pull in api(f"commits/{sha}/pulls"):
        head = pull["head"]["sha"]
        if tree(head, api) == own and green(head, check, api):
            return head
    return None


def main(args, api=plyline.api):
    if len(args) != 2:
        sys.exit(__doc__.splitlines()[0])
    sha, check = args
    try:
        covered = tested_by(sha, check, api)
    except plyline.CommandFailed as e:
        print(f"GitHub can't tell whether {sha} was tested ({e}); testing it", flush=True)
        return 1
    if covered is None:
        print(f"No green {check} covers the tree of {sha}; testing it", flush=True)
        return 1
    where = f"{sha} itself" if covered == sha else f"{covered}, which has the same tree as {sha}"
    print(f"{check} already passed on {where}; not testing it again", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
