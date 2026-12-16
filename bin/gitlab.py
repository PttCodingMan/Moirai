"""GitLab's API for the Moirai scripts, through glab.

Replies come back with the field names of the GitHub replies the scripts read, and only those fields,
so the flow logic in the scripts is the same on both forges.
"""
import json
import re
import sys

import moirai

PROJECT = "projects/:id"  # glab fills in :id from the current repo's remote

# GitLab keeps a draft's marker in its title; GitHub's titles have none
DRAFT_PREFIX = re.compile(r"^\s*(?:\[draft\]|\(draft\)|draft:)\s*", re.IGNORECASE)


def api(path, *args, stdin=None):
    """Calls the GitLab REST API for the current project and returns the parsed JSON, or None for an empty reply"""
    result = moirai.execute("glab", "api", f"{PROJECT}/{path}", *args, stdin=stdin, quiet=True)
    if not result.ok:
        sys.stderr.write(result.err)
        raise moirai.CommandFailed(f"glab api {path} exited with {result.code}")
    return json.loads(result.out) if result.out.strip() else None


def as_run(pipeline):
    """A pipeline as a workflow run"""
    return {"id": pipeline["id"], "head_sha": pipeline["sha"], "status": pipeline["status"],
            "created_at": pipeline["created_at"], "html_url": pipeline["web_url"]}


def base_runs(base, count):
    """The latest push pipelines on the integration branch, newest first, as workflow runs"""
    # Merging a merge request pushes to its target branch, so its pipeline counts as a push one too
    return [as_run(p) for p in api(f"pipelines?ref={base}&source=push&per_page={count}")]


def as_pull(mr):
    """A merge request as a pull request; the project ids stand for the repos' names"""
    return {"number": mr["iid"], "title": DRAFT_PREFIX.sub("", mr["title"]), "body": mr["description"] or "",
            "draft": mr["draft"], "updated_at": mr["updated_at"],
            "head": {"repo": {"full_name": str(mr["source_project_id"])}},
            "base": {"repo": {"full_name": str(mr["target_project_id"])}}}


def open_pulls(base):
    """The open merge requests into the integration branch, as pull requests"""
    return [as_pull(mr) for mr in api(f"merge_requests?state=opened&target_branch={base}&per_page=100")]


def pull(number):
    """One merge request as a pull request"""
    return as_pull(api(f"merge_requests/{number}"))


def set_body(number, body):
    api(f"merge_requests/{number}", "-X", "PUT", "-f", f"description={body}")


def create_draft(source, target, title, body):
    """Opens a draft merge request and returns its URL"""
    # GitLab ignores the draft parameter: only the title's prefix makes a merge request a draft
    mr = api("merge_requests", "-X", "POST", "-f", f"source_branch={source}", "-f", f"target_branch={target}",
             "-f", f"title=Draft: {title}", "-f", f"description={body}",
             # The project's own setting only ticks the box in GitLab's web form; an MR made through the API keeps its
             # branch after the merge unless it asks for this
             "-F", "remove_source_branch=true")
    return mr["web_url"]
