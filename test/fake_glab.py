"""The fake glab behind fake_gh.py: answers from the same $FAKE/state.json and logs each call as "glab <method> <path>".

State keys: pipelines (the integration branch's push pipelines, newest first), mrs (the open merge requests)
and next_mr (the iid of the next merge request created, default 100).
"""
import re
import time


class Fail(Exception):
    """glab exiting with 1 and this message on stderr"""


def fake_glab(a, stdin, S, save, log):
    if a[0] != "api":
        log("glab", *a)
        return None
    path = a[1]
    method = a[a.index("-X") + 1] if "-X" in a else "GET"
    log("glab", method, path)
    if re.fullmatch(r"projects/:id/pipelines\?.*", path):
        return S["pipelines"]
    if re.fullmatch(r"projects/:id/merge_requests\?.*", path):
        return S["mrs"]
    fields = dict(a[i + 1].split("=", 1) for i, x in enumerate(a) if x in ("-f", "-F"))
    if path == "projects/:id/merge_requests" and method == "POST":
        return create_mr(S, save, fields)
    if m := re.fullmatch(r"projects/:id/merge_requests/(\d+)", path):
        found = next((mr for mr in S["mrs"] if mr["iid"] == int(m[1])), None)
        if found is None:
            raise Fail("glab: 404 Not Found")
        if method == "PUT":
            found.update(fields, updated_at=now())
            save()
        return found
    raise Fail(f"fake glab doesn't know {path}")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())


def create_mr(S, save, fields):
    """A merge request as GitLab creates it; like GitLab, the title alone makes it a draft"""
    iid = S.get("next_mr", 100)
    S["next_mr"] = iid + 1
    mr = {"iid": iid, "title": fields["title"], "description": fields.get("description", ""),
          "draft": fields["title"].startswith("Draft: "), "source_branch": fields["source_branch"],
          "target_branch": fields["target_branch"], "source_project_id": 1, "target_project_id": 1,
          "updated_at": now(), "web_url": f"http://gl/o/r/-/merge_requests/{iid}"}
    S["mrs"].append(mr)
    save()
    return mr
