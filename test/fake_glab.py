"""The fake glab behind fake_gh.py: answers from the same $FAKE/state.json and logs each call as "glab <method> <path>".

State keys: pipelines (the integration branch's push pipelines, newest first; pipelines_then: the list at each later
query), mrs (the open merge requests, as a single merge request reads; a query by source_branch gets that branch's), next_mr (the iid of the next merge request
created, default 100), branches (names), commits (the integration branch's latest commit ids, newest first),
protected (the protected branches as GitLab lists them) and project (its merge settings).
wait.py's merge request is mr, with then: its changes at each later read, "top" holding changes outside it.
tip: the integration branch's latest commit, moved: when it was made, behind: the commits that lack it. Commits on
the integration branch whose sha starts with "new" contain the merge commit. commits_by_sha: a commit as GitLab
returns it, by sha. notes: each merge request's notes by iid. merge_commits: the merge request's commits.
merge_refusals: GitLab's errors at the next merge calls. access: the caller's access level.
members: the access level of each project member, by user id. diffs: what each ref or sha changes next to the
integration branch, one file unless set. pushed: branches whose latest commit the merge request doesn't show yet,
by name. The sha "pushed" stands for the source branch's latest commit on the test's origin when the merge request
is read.
"""
import json
import re
import subprocess
import time
from urllib.parse import unquote

LEVEL_NAMES = {0: "No one", 30: "Developers + Maintainers", 40: "Maintainers"}


class Fail(Exception):
    """glab exiting with 1 and this message on stderr"""


def merge_request(S, iid):
    if S.get("mr", {}).get("iid") == int(iid):
        return S["mr"]
    found = next((mr for mr in S.get("mrs", []) if mr["iid"] == int(iid)), None)
    if found is None:
        raise Fail("glab: 404 Not found (HTTP 404)")
    return found


def fake_glab(a, stdin, S, save, log):
    if a[0] != "api":
        log("glab", *a)
        if a[:2] == ["mr", "update"] and "--ready" in a:
            mr = merge_request(S, a[2])
            mr.update(draft=False, title=re.sub(r"^Draft: ", "", mr["title"]))
            save()
        if a[:2] == ["mr", "update"] and "--draft" in a:
            mr = merge_request(S, a[2])
            mr.update(draft=True, title=f"Draft: {mr['title']}")
            save()
        return None
    path = next(x for x in a[1:] if x.startswith("projects/"))
    method = a[a.index("-X") + 1] if "-X" in a else "GET"
    log("glab", method, path)
    fields = dict(a[i + 1].split("=", 1) for i, x in enumerate(a) if x in ("-f", "-F"))
    if re.fullmatch(r"projects/:id/pipelines\?.*", path):
        out = S["pipelines"]
        if S.get("pipelines_then"):
            S["pipelines"] = S["pipelines_then"].pop(0)
            save()
        return out
    if re.fullmatch(r"projects/:id/merge_requests\?.*", path):
        source = re.search(r"[?&]source_branch=([^&]+)", path)
        return [mr for mr in S["mrs"] if not source or mr.get("source_branch") == unquote(source[1])]
    if m := re.fullmatch(r"projects/:id/merge_requests/(\d+)", path):
        mr = merge_request(S, m[1])
        if method == "PUT":
            mr.update(fields, updated_at=now())
            save()
            return mr
        if mr.get("sha") == "pushed":
            # The source branch's latest commit on the test's origin, as GitLab shows it once it noticed the push
            mr["sha"] = pushed_sha(mr["source_branch"])
            if (mr.get("head_pipeline") or {}).get("sha") == "pushed":
                mr["head_pipeline"]["sha"] = mr["sha"]
            save()
        out = dict(mr)
        if mr is S.get("mr") and S.get("then"):
            nxt = S["then"].pop(0)
            S.update(nxt.pop("top", {}))
            S["mr"].update(nxt)
            save()
        return out
    if m := re.fullmatch(r"projects/:id/merge_requests/(\d+)/merge", path):
        if S.get("merge_refusals"):
            refusal = S["merge_refusals"].pop(0)
            save()
            raise Fail(f"glab: {refusal}")
        mr = merge_request(S, m[1])
        if fields["sha"] != mr["sha"]:
            raise Fail("glab: 409 SHA does not match HEAD of source branch (HTTP 409)")
        if (mr["head_pipeline"] or {}).get("status") == "success":
            mr.update(state="merged")
        else:
            mr.update(merge_when_pipeline_succeeds=True)
        save()
        return mr
    if m := re.fullmatch(r"projects/:id/merge_requests/(\d+)/cancel_merge_when_pipeline_succeeds", path):
        merge_request(S, m[1])["merge_when_pipeline_succeeds"] = False
        save()
        return merge_request(S, m[1])
    if m := re.fullmatch(r"projects/:id/merge_requests/(\d+)/notes\?.*", path):
        notes = S.get("notes", {}).get(m[1], [])
        return sorted(notes, key=lambda n: n["created_at"], reverse="sort=desc" in path)
    if m := re.fullmatch(r"projects/:id/members/all/(\d+)", path):
        if m[1] not in S.get("members", {}):
            raise Fail("glab: 404 Not found (HTTP 404)")
        return {"id": int(m[1]), "access_level": S["members"][m[1]]}
    if re.fullmatch(r"projects/:id/merge_requests/\d+/commits\?.*", path):
        return S.get("merge_commits", [])
    if m := re.fullmatch(r"projects/:id/repository/branches/([^/?]+)", path):
        if "branches" in S and unquote(m[1]) not in S["branches"]:
            raise Fail("404 Branch Not Found")
        return {"name": unquote(m[1]), "commit": {"id": branch_tip(S, unquote(m[1])),
                                                  "committed_date": S.get("moved", "2026-12-15T06:00:00.000+00:00")}}
    if m := re.fullmatch(r"projects/:id/repository/commits/(\w+)", path):
        return S.get("commits_by_sha", {}).get(m[1], {"committed_date": "2026-12-15T06:00:00.000+00:00",
                                                       "parent_ids": ["p"]})
    if m := re.fullmatch(r"projects/:id/repository/merge_base\?refs\[\]=(\w+)&refs\[\]=(\w+)", path):
        sha, other = m[1], m[2]
        lacks = sha in S.get("behind", []) if other == S.get("tip", "tip") else not sha.startswith("new")
        return {"id": "older" if lacks else other}
    if path == "projects/:id/merge_requests" and method == "POST":
        return create_mr(S, save, fields)
    if re.fullmatch(r"projects/:id/repository/compare\?.*", path):
        to = unquote(re.search(r"[?&]to=([^&]+)", path)[1])
        return {"diffs": S.get("diffs", {}).get(to, [{"new_path": "f"}])}
    if re.fullmatch(r"projects/:id/repository/commits\?.*", path):
        return [{"id": sha} for sha in S["commits"]]
    if re.fullmatch(r"projects/:id/protected_branches(\?.*)?", path) and method == "GET":
        return S["protected"]
    if path == "projects/:id/protected_branches" and method == "POST":
        return protect(S, save, json.loads(stdin))
    if (m := re.fullmatch(r"projects/:id/protected_branches/([^/?]+)", path)) and method == "DELETE":
        S["protected"] = [found for found in S["protected"] if found["name"] != unquote(m[1])]
        save()
        return None
    if path == "projects/:id/":
        if method == "PUT":
            S["project"].update(json.loads(stdin))
            save()
        return {**S.get("project", {}), "permissions": {"project_access": {"access_level": S.get("access", 30)},
                                                        "group_access": None}}
    raise Fail(f"fake glab doesn't know {path}")


def branch_tip(S, name):
    """A branch's latest commit: the merge request's sha for its source branch, unless pushed names a newer one"""
    if name in S.get("pushed", {}):
        return S["pushed"][name]
    if S.get("mr", {}).get("source_branch") == name:
        return S["mr"]["sha"]
    return S.get("tip", "tip")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())


def create_mr(S, save, fields):
    """A merge request as GitLab creates it; like GitLab, the title alone makes it a draft"""
    iid = S.get("next_mr", 100)
    S["next_mr"] = iid + 1
    mr = {"iid": iid, "title": fields["title"], "description": fields.get("description", ""),
          "draft": fields["title"].startswith("Draft: "), "source_branch": fields["source_branch"],
          "target_branch": fields["target_branch"], "source_project_id": 1, "target_project_id": 1,
          "force_remove_source_branch": fields.get("remove_source_branch") == "true",
          "updated_at": now(), "web_url": f"http://gl/o/r/-/merge_requests/{iid}", "state": "opened",
          "sha": pushed_sha(fields["source_branch"]), "head_pipeline": None, "merge_when_pipeline_succeeds": False}
    S["mrs"].append(mr)
    save()
    return mr


def pushed_sha(branch):
    """The branch's head on the test's local origin, which GitLab takes as the merge request's sha; None without one"""
    listed = subprocess.run(["git", "ls-remote", "origin", f"refs/heads/{branch}"], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL).stdout.decode("utf-8").split()
    return listed[0] if listed else None


def protect(S, save, given):
    if any(found["name"] == given["name"] for found in S["protected"]):
        raise Fail(f"Protected branch '{given['name']}' already exists")
    created = {"name": given["name"], "allow_force_push": given.get("allow_force_push", False)}
    for kind in ("push", "merge"):
        level = given.get(f"{kind}_access_level", 40)
        created[f"{kind}_access_levels"] = [{"access_level": level, "access_level_description": LEVEL_NAMES[level]}]
    S["protected"].append(created)
    save()
    return created
