"""Runs wait.py's queries against the real GitHub, read-only. CI runs it; it needs gh logged in.
The other tests replace gh with a fake that accepts any query, so a query GitHub refuses would pass them.
"""
import time

from support import load

plyline, wait = load("plyline"), load("wait")


def main():
    nodes, base_moved = wait.open_prs("beta")
    print(f"beta last moved {base_moved}; open PRs: {[n['number'] for n in nodes]}")
    now = time.time()
    for n in nodes:
        # Most PRs have no auto-merge yet; pretend they do, so every field the order depends on is read
        n["autoMergeRequest"] = n["autoMergeRequest"] or {"enabledAt": None}
        started = wait.turn_started(n, n["commits"]["nodes"][0]["commit"], base_moved)
        print(f"#{n['number']}: turn started {(now - started) / 60:.0f}m ago")
    print(f"next to update: {wait.queue_turn(wait.github_queue(nodes, base_moved), 0, now, 30)}")

    # An open PR may not exist, so ask about the latest one in any state
    latest = plyline.api("pulls?state=all&per_page=1")[0]["number"]
    print(f"#{latest}: {wait.queue_state(latest)}; merge queue on beta: {wait.has_merge_queue('beta')}")


if __name__ == "__main__":
    main()
