"""Runs a script from bin/ with gh and glab replaced by fakes: fake_gh.py <script> [args...]

The fake keeps its state in $FAKE/state.json and writes one line per gh call to $FAKE/log.
It replaces the function that spawns commands instead of sitting on PATH, because on Windows
Python can only start .exe files, and a fake gh.exe can't be built from a script.
"""
import json
import os
import re
import runpy
import subprocess
import sys
from pathlib import Path

import fake_glab

FAKE = Path(os.environ["FAKE"])


class Fail(Exception):
    """gh exiting with 1 and this message on stderr"""


def fake_gh(a, stdin, timeout=None):
    state_file = FAKE / "state.json"
    S = json.loads(state_file.read_text("utf-8"))

    def save():
        state_file.write_text(json.dumps(S, ensure_ascii=False), "utf-8")

    def opt(name):
        return a[a.index(name) + 1] if name in a else None

    def log(*words):
        with open(FAKE / "log", "a", encoding="utf-8") as f:
            f.write(" ".join(words) + "\n")

    if a[0] != "api":
        log(*a)
        if a[:2] == ["pr", "list"]:
            return S.get("prs", [])
        if a[:2] == ["pr", "create"]:
            return f"https://github.com/o/r/pull/{S.get('next_pr', 100)}\n"
        # merge_fails: "auto" fails only turning on auto-merge (the PR can already merge), "all" fails merging too
        if a[:2] == ["pr", "merge"] and (S.get("merge_fails") == "all" or (S.get("merge_fails") == "auto" and "--auto" in a)):
            raise Fail("GraphQL: Pull request is in clean status")
        if "pull" in S and a[:2] == ["pr", "ready"]:
            S["pull"]["draft"] = "--undo" in a
            save()
        if "pull" in S and a[:2] == ["pr", "merge"]:
            if "--disable-auto" in a:
                S["pull"]["auto_merge"] = None
            elif "merge_queue" in S.get("rules", []):
                # Auto-merge on a green PR into a branch with a merge queue puts it straight in the queue
                S.setdefault("mq", {}).update({"isInMergeQueue": True, "mergeQueueEntry": {"position": 1}})
            else:
                S["pull"].update({"auto_merge": {"merge_method": "merge"}} if "--auto" in a else {"merged": True, "state": "closed"})
            save()
        return None
    if a[1] == "graphql" and "isInMergeQueue" in opt("-f").split("=", 1)[1]:
        log("graphql merge queue state")
        out = {"isInMergeQueue": False, "mergeQueueEntry": None, "timelineItems": {"nodes": []}, **S.get("mq", {})}
        if S.get("mq_then"):  # the queue state at the next query
            S.setdefault("mq", {}).update(S["mq_then"].pop(0))
            save()
        return {"data": {"repository": {"pullRequest": out}}}
    if a[1] == "graphql":
        return {"data": {"repository": {"ref": {"target": {"committedDate": S.get("beta_moved", "2026-12-15T06:00:00Z")}},
                                        "pullRequests": {"nodes": S.get("queue", [])}}}}

    if "repos/plyline-flow/Plyline/releases/latest" in a:
        log("GET plyline release")
        # A reply slower than the caller's timeout never arrives; without a timeout it does, however late
        if S.get("release_delay_s", 0) > (timeout or float("inf")):
            raise subprocess.TimeoutExpired(a, timeout)
        if "release" not in S:
            raise Fail("gh: Not Found (HTTP 404)")
        return S["release"]
    path = next(x for x in a[1:] if x.startswith("repos/")).replace("repos/{owner}/{repo}", "")
    method = opt("-X") or "GET"
    body = stdin if "--input" in a else ""
    log(method, path, json.loads(body)["name"] if body else "", *[a[i + 1] for i, x in enumerate(a) if x in ("-f", "-F")])
    # rules_error: what GitHub answers every ruleset call with, such as the plan error of a private repo on GitHub Free
    if path.startswith("/rules") and S.get("rules_error"):
        raise Fail(S["rules_error"])
    if method != "GET":
        if "update-branch" in path:
            if S.get("update_conflict"):
                raise Fail("gh: merge conflict between base and head (HTTP 422)")
            if S.get("update_error"):
                raise Fail(S["update_error"])
            if opt("-f") and opt("-f") != f"expected_head_sha={S['pull']['head']['sha']}":
                raise Fail("gh: expected head sha didn’t match current head ref. (HTTP 422)")
            S["behind"] = 0
            S["checks"] = []  # a new head with no results yet
        out = json.loads(body) if body else {"allow_auto_merge": True, "delete_branch_on_merge": True}
        if body and "rules" not in out:  # a rename
            S["rulesets"][int(path.rsplit("/", 1)[1]) - 1] = out["name"]
        elif body:
            S.setdefault("ruleset_rules", {})[out["name"]] = [rule["type"] for rule in out["rules"]]
        if re.fullmatch(r"/pulls/\d+", path):
            S["pull"]["body"] = opt("-f").split("=", 1)[1]
            out = S["pull"]
    elif path.startswith("/rules/branches/"):
        out = [{"type": t} for t in S.get("rules", [])]
    elif m := re.match(r"/branches/(.+)", path):
        if m[1] not in S["branches"]:
            raise Fail("gh: Branch not found (HTTP 404)")
        out = {"name": m[1]}
    elif path.startswith("/commits?"):
        out = [{"sha": "docs-only"}, {"sha": "c1"}]
    elif path.startswith("/commits/docs-only/"):
        out = {"total_count": 0}
    elif "/check-runs" in path:
        out = {"total_count": len(S.get("checks", [])), "check_runs": [{"conclusion": c} for c in S.get("checks", [])]}
    elif path.startswith("/rulesets?"):
        out = [{"id": i, "name": n} for i, n in enumerate(S.get("rulesets", []), 1)]
    elif m := re.fullmatch(r"/rulesets/(\d+)", path):
        # covers: the branch of each ruleset whose name doesn't tell it
        name = S["rulesets"][int(m[1]) - 1]
        out = {"name": name, "conditions": {"ref_name": {"include": [f"refs/heads/{S['covers'][name]}"]}}}
    elif path == "":
        out = {"full_name": S.get("full_name", "o/r"), "owner": {"type": S.get("owner_type", "Organization")},
               "permissions": {"push": S.get("can_push", True)}}
    elif path.startswith("/pulls?"):
        out = S["pulls"]
    elif path.startswith("/issues?"):
        out = S.get("issues", [])
    elif re.fullmatch(r"/pulls/\d+", path) and "titles" in S:
        # titles: the title of each merged PR promote.py looks up; a PR missing from it doesn't exist. bodies: their bodies
        number = path.split("/")[-1]
        out = {"title": S["titles"][number], "body": S.get("bodies", {}).get(number)}
    elif re.fullmatch(r"/pulls/\d+/commits\?.*", path):
        out = S.get("commits", [])
    elif m := re.fullmatch(r"/issues/\d+/comments\?.*page=(\d+)", path):
        # comments: the PR's comments, all on the first page
        out = S.get("comments", []) if m[1] == "1" else []
    elif m := re.fullmatch(r"/collaborators/([^/]+)/permission", path):
        # permissions: each account's permission on the repo, read without one
        out = {"permission": S.get("permissions", {}).get(m[1], "read")}
    elif re.fullmatch(r"/issues/\d+/events\?.*", path):
        out = S.get("events", [])
    elif path.startswith("/pulls/"):
        out = dict(S["pull"])
        if S.get("then"):  # the state at the next query; "top" holds state outside the PR
            nxt = S["then"].pop(0)
            S.update(nxt.pop("top", {}))
            S["pull"].update(nxt)
            save()
    elif path.startswith("/compare/beta..."):
        out = {"behind_by": S.get("behind", 0),
               "files": S.get("files", {}).get(path.split("...", 1)[1], [{"filename": "f"}])}
    elif path.startswith("/compare/"):
        out = {"status": "ahead" if path.endswith("new") else "behind"}
    elif path.startswith("/actions/runs?head_sha="):
        out = {"workflow_runs": S.get("approval_runs", [])}
    elif "/runs?" in path and "event=merge_group" in path:
        out = {"workflow_runs": S.get("group_runs", [])}
    elif "/runs?" in path:
        out = {"workflow_runs": S["runs"]}
        if S.get("runs_then"):
            S["runs"] = S["runs_then"].pop(0)
            save()
    else:
        raise Fail(f"fake gh doesn't know {path}")
    if method != "GET":
        save()
    return None if "--silent" in a else out


def fake_glab_from_state(a, stdin):
    state_file = FAKE / "state.json"
    S = json.loads(state_file.read_text("utf-8"))

    def save():
        state_file.write_text(json.dumps(S, ensure_ascii=False), "utf-8")

    def log(*words):
        with open(FAKE / "log", "a", encoding="utf-8") as f:
            f.write(" ".join(words) + "\n")

    return fake_glab.fake_glab(a, stdin, S, save, log)


def main():
    script = Path(sys.argv[1]).resolve()
    sys.argv = [str(script), *sys.argv[2:]]
    sys.path.insert(0, str(script.parent))
    import plyline

    spawn = plyline._spawn

    def spawn_with_fake_gh(args, stdin, capture_stderr, timeout=None):
        if args[0] not in ("gh", "glab"):
            return spawn(args, stdin, capture_stderr, timeout)
        try:
            if args[0] == "gh":
                out = fake_gh(args[1:], stdin.decode("utf-8") if stdin else "", timeout)
            else:
                out = fake_glab_from_state(args[1:], stdin.decode("utf-8") if stdin else "")
        except (Fail, fake_glab.Fail, KeyError) as e:
            if not capture_stderr:
                sys.stderr.write(f"{e}\n")
                return 1, b"", b""
            return 1, b"", f"{e}\n".encode("utf-8")
        # A string is gh's plain output, such as the URL pr create prints; anything else is an API reply
        text = "" if out is None else out if isinstance(out, str) else json.dumps(out, ensure_ascii=False) + "\n"
        return 0, text.encode("utf-8"), b""

    plyline._spawn = spawn_with_fake_gh
    runpy.run_path(str(script), run_name="__main__")


main()
