"""The fake glab behind fake_gh.py: answers from the same $FAKE/state.json and logs each call as "glab <method> <path>".

State keys: pipelines (the integration branch's push pipelines, newest first; pipelines_then: the list at each later
query) and mrs (the open merge requests, as a single merge request reads). wait.py's merge request is mr, with then:
its changes at each later read, "top" holding changes outside it. tip: the integration branch's latest commit, moved:
when it was made, behind: the commits that lack it. Commits on the integration branch whose sha starts with "new"
contain the merge commit. commits_by_sha: a commit as GitLab returns it, by sha. notes: each merge request's notes
by iid. commits: the merge request's commits. merge_refusals: GitLab's errors at the next merge calls. access: the
caller's access level.
"""
import re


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
        return None
    path = next(x for x in a[1:] if x.startswith("projects/"))
    method = a[a.index("-X") + 1] if "-X" in a else "GET"
    log("glab", method, path, *[a[i + 1] for i, x in enumerate(a) if x == "-f"])
    if path == "projects/:id":
        return {"permissions": {"project_access": {"access_level": S.get("access", 30)}, "group_access": None}}
    if re.fullmatch(r"projects/:id/pipelines\?.*", path):
        out = S["pipelines"]
        if S.get("pipelines_then"):
            S["pipelines"] = S["pipelines_then"].pop(0)
            save()
        return out
    if re.fullmatch(r"projects/:id/merge_requests\?.*", path):
        return S["mrs"]
    if m := re.fullmatch(r"projects/:id/merge_requests/(\d+)", path):
        mr = merge_request(S, m[1])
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
    if re.fullmatch(r"projects/:id/merge_requests/\d+/commits\?.*", path):
        return S.get("commits", [])
    if re.fullmatch(r"projects/:id/repository/branches/[^/]+", path):
        return {"commit": {"id": S.get("tip", "tip"), "committed_date": S.get("moved", "2026-12-15T06:00:00.000+00:00")}}
    if m := re.fullmatch(r"projects/:id/repository/commits/(\w+)", path):
        return S.get("commits_by_sha", {}).get(m[1], {"committed_date": "2026-12-15T06:00:00.000+00:00",
                                                       "parent_ids": ["p"]})
    if m := re.fullmatch(r"projects/:id/repository/merge_base\?refs\[\]=(\w+)&refs\[\]=(\w+)", path):
        sha, other = m[1], m[2]
        lacks = sha in S.get("behind", []) if other == S.get("tip", "tip") else not sha.startswith("new")
        return {"id": "older" if lacks else other}
    raise Fail(f"fake glab doesn't know {path}")
