#!/usr/bin/env bash
# wait.sh <PR number>: mark the PR ready, enable auto-merge, and exit only once it is in $BASE and $BASE is green. Updates the branch automatically when it falls behind.
# Exit codes: 0 ready to try  1 PR closed  2 PR red  3 $BASE red  4 timed out  5 conflict
#             8 wait.sh failed (e.g. couldn't reach GitHub); the PR's state is unknown
set -euo pipefail
# Without this trap, set -e would exit with 1, which reads as "PR closed"
trap 'echo "wait.sh failed; can'"'"'t tell the state of PR #${PR:-?}" >&2; exit 8' ERR
BASE=${BASE:-beta}; CHECK=${CHECK:-tests-passed}; WORKFLOW=${WORKFLOW:-ci.yml}
EVERY=${EVERY:-30}; WAIT_MIN=${WAIT_MIN:-90}; GRACE_MIN=${GRACE_MIN:-5}
PR=${1:-}; [ -n "$PR" ] || { echo "usage: wait.sh <PR number>" >&2; exit 8; }
P="repos/{owner}/{repo}"
now() { date +%s; }
END=$(( $(now) + WAIT_MIN * 60 ))
tick() { [ "$(now)" -lt "$END" ] || { echo "Timed out: $1"; exit 4; }; sleep "$EVERY"; }

# Store gh output in a variable before reading it: a failure inside process substitution doesn't trigger ERR and looks like an empty result
while :; do
  pull=$(gh api "$P/pulls/$PR" --jq '[.state, .merged, .draft, (.auto_merge != null),
    (.merge_commit_sha // "-"), .head.sha] | @tsv')
  IFS=$'\t' read -r state merged draft auto sha head <<<"$pull"
  [ "$merged" = true ] && break
  [ "$state" = open ] || { echo "PR #$PR was closed without merging"; exit 1; }
  if [ "$draft" = true ]; then
    echo "PR #$PR is a draft; marking it ready"
    gh pr ready "$PR" >/dev/null
  fi
  # mergeable_state doesn't always say the branch is behind (it may only say blocked), so compare commits directly
  behind=$(gh api "$P/compare/$BASE...$head" --jq .behind_by)
  if [ "$behind" != 0 ]; then
    echo "PR #$PR is behind ${BASE}; updating and retesting"
    # Judge conflicts only by the update-branch result: right after a push, mergeable_state briefly keeps the stale dirty;
    # a branch that isn't behind already contains all of $BASE, so it can't conflict
    if ! err=$(gh api -X PUT "$P/pulls/$PR/update-branch" -f expected_head_sha="$head" --silent 2>&1); then
      case $err in
        *"merge conflict"*)
          # GitHub also returns this error when the PR merges at that very moment
          [ "$(gh api "$P/pulls/$PR" --jq .merged)" = true ] || { echo "PR #$PR conflicts with $BASE; resolve it first"; exit 5; } ;;
      esac
    fi
  else
    red=$(gh api "$P/commits/$head/check-runs?check_name=$CHECK" \
      --jq '[.check_runs[].conclusion | select(. == "failure" or . == "timed_out" or . == "skipped")] | .[0] // ""')
    case $red in
      "") ;;
      # GitHub treats a skipped required check as passed, so a red PR could merge too
      skipped) echo "PR #$PR: $CHECK was skipped, so nothing was tested. The CI summary job needs if: always() and must fail when any of its needs fails"; exit 2 ;;
      *) echo "PR #$PR is red; fix it first"; exit 2 ;;
    esac
    # Report red before enabling auto-merge: GitHub merges a red PR with a skipped check as soon as auto-merge is on
    if [ "$auto" != true ]; then
      # GitHub refuses auto-merge on a PR that can already merge; merge directly then, pinned to the commit just checked
      if gh pr merge "$PR" --auto --merge >/dev/null 2>&1; then
        echo "PR #$PR: auto-merge on"
      else
        gh pr merge "$PR" --merge --match-head-commit "$head" >/dev/null
        echo "PR #$PR: merged directly"
      fi
    fi
  fi
  tick "PR #$PR is not merged yet"
done

GRACE=$(( $(now) + GRACE_MIN * 60 ))
while :; do
  found=; running=
  runs=$(gh api "$P/actions/workflows/$WORKFLOW/runs?branch=$BASE&event=push&per_page=10" \
    --jq '.workflow_runs[] | [(.conclusion // .status), .head_sha] | @tsv')
  # A newer push may cancel older runs, so use the latest result among runs that include this PR
  while IFS=$'\t' read -r result run_sha; do
    [ -n "$run_sha" ] || break
    rel=$(gh api "$P/compare/$sha...$run_sha" --jq .status)
    # Runs come newest first and $BASE can't rewrite history: if this one doesn't include the PR, older ones don't either
    case $rel in ahead|identical) ;; *) break ;; esac
    found=1
    case $result in
      success) echo "PR #$PR is ready to try in $BASE ${run_sha:0:7}"; exit 0 ;;
      failure|timed_out|startup_failure)
        [ -z "$running" ] || break    # A newer version is still running and may be the fix; wait for its result
        echo "$BASE is red (${run_sha:0:7}); PR #$PR can't be tried yet"; exit 3 ;;
      queued|in_progress|requested|waiting|pending) running=1 ;;
      # cancelled, skipped, neutral and the like didn't test anything; look at the older run
    esac
  done <<<"$runs"
  if [ -z "$found" ] && [ "$(now)" -ge "$GRACE" ]; then
    echo "PR #$PR is in ${BASE}; it didn't trigger CI (a docs-only change, for example)"; exit 0
  fi
  tick "PR #$PR is merged; waiting for $BASE CI"
done
