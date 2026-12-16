"""The fake glab behind fake_gh.py: answers from the same $FAKE/state.json and logs each call as "glab <method> <path>".

State keys: pipelines (the integration branch's push pipelines, newest first) and mrs (the open merge requests).
"""
import re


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
    raise Fail(f"fake glab doesn't know {path}")
