#!/usr/bin/env bash
# Tests the bin/ scripts with a fake gh and local git repos, without touching GitHub. Needs git, jq and python3.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir "$T/bin"; ln -s "$ROOT/test/fake-gh" "$T/bin/gh"
export PATH="$T/bin:$PATH" FAKE=$T EVERY=0 GRACE_MIN=0 GIT_CONFIG_GLOBAL=/dev/null
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
fail=0
state() { echo "$1" > "$T/state.json"; : > "$T/log"; }
check() { # description expected-exit-code text-in-output command...
  local name=$1 want=$2 text=$3 out code; shift 3
  out=$("$@" 2>&1); code=$?
  if [ "$code" = "$want" ] && grep -qF -- "$text" <<<"$out"; then echo "ok    $name"
  else echo "FAIL  ${name} (exit ${code}, expected ${want})"; echo "$out" | sed 's/^/      /'; fail=1; fi
}
logged() { if grep -qF -- "$2" "$T/log"; then echo "ok    $1"; else echo "FAIL  $1"; sed 's/^/      /' "$T/log"; fail=1; fi; }
notlogged() { if grep -qF -- "$2" "$T/log"; then echo "FAIL  $1"; sed 's/^/      /' "$T/log"; fail=1; else echo "ok    $1"; fi; }
ago() { jq -nr --argjson h "$1" 'now - $h * 3600 | todate'; }   # updated_at that many hours ago
called() { # description expected-count text-in-call
  local n; n=$(grep -cF -- "$3" "$T/log")
  if [ "$n" = "$2" ]; then echo "ok    $1"; else echo "FAIL  ${1} (called ${n} times, expected ${2})"; fail=1; fi
}

git init -q --bare -b main "$T/o.git"; git clone -q "$T/o.git" "$T/w" 2>/dev/null; cd "$T/w" || exit 1
git switch -q -c main 2>/dev/null; git commit -q --allow-empty -m base; git push -q origin main main:beta
git switch -q -c beta; for x in A B; do git commit -q --allow-empty -m "$x"; done; git push -q origin beta
A=$(git rev-parse beta~1)

here='"head":{"repo":{"full_name":"o/r"}},"base":{"repo":{"full_name":"o/r"}}'
fork='{"number":9,"draft":false,"title":"Outside","body":"","updated_at":"2026-12-15T06:00:00Z","head":{"repo":null},"base":{"repo":{"full_name":"o/r"}}}'
two='{'"$here"',"number":7,"draft":true,"title":"Search","body":"Scope: search\r\nStatus: writing tests\r\nx","updated_at":"'"$(ago 1)"'"},{'"$here"',"number":8,"draft":false,"title":"Login","body":null,"updated_at":"'"$(ago 2)"'"}'
state '{"pulls":[]}';        check "start: nobody is working" 0 "0 in progress" "$ROOT/bin/start.sh"
state "{\"pulls\":[$two]}";  check "start: lists the scope" 0 "[in progress] #7 Search | search |" "$ROOT/bin/start.sh"
check "start: lists the status" 0 "#7 Search | search | writing tests |" "$ROOT/bin/start.sh"
check "start: no scope or status written" 0 "#8 Login | no scope | no status |" "$ROOT/bin/start.sh"
quiet='{'"$here"',"number":10,"draft":true,"title":"Stopped","body":"","updated_at":"'"$(ago 3.05)"'"}'
almost='{'"$here"',"number":11,"draft":true,"title":"Almost stopped","body":"","updated_at":"'"$(ago 2.95)"'"}'
state "{\"pulls\":[$two,$quiet,$almost]}"
check "start: stalled PRs don't count as in progress" 0 "3 in progress" "$ROOT/bin/start.sh"
check "start: marks stalled PRs" 0 "[stalled 3h] #10 Stopped" "$ROOT/bin/start.sh"
check "start: under 3 hours isn't stalled" 0 "[in progress] #11 Almost stopped" "$ROOT/bin/start.sh"
check "start: the stall time is adjustable" 0 "4 in progress" env STALE_H=4 "$ROOT/bin/start.sh"
check "start: can start no matter how many PRs are open" 0 "Worktree: " "$ROOT/bin/start.sh" feat/x x x
state "{\"pulls\":[$two,$fork]}"; check "start: outside PRs don't count as in progress" 0 "2 in progress" "$ROOT/bin/start.sh"
check "start: marks outside PRs" 0 "[external] #9" "$ROOT/bin/start.sh"
echo x > f; git add f
check "start: starts work" 0 "Worktree: " "$ROOT/bin/start.sh" feat/y "New feature" "wiki"
check "start: leaves the current working directory alone" 0 "beta" git branch --show-current
check "start: uncommitted changes are kept" 0 "A  f" git status --porcelain
git rm -qf f
check "start: creates the branch in a new worktree" 0 "feat/y" git -C "$T/w-worktrees/feat-y" branch --show-current
logged "start: opens a draft PR" "pr create --draft --base beta --head feat/y"
logged "start: the PR body has the initial status" "Status: started"
check "start: the branch is pushed" 0 "feat/y" git ls-remote --heads origin feat/y

body() { gh api "repos/{owner}/{repo}/pulls/1" --jq .body; }
body_is() { # description expected-whole-PR-body
  if [ "$(body)" = "$2" ]; then echo "ok    $1"; else echo "FAIL  $1"; body | sed 's/^/      /'; fail=1; fi
}
state '{"pull":{"number":1,"body":"Scope: search\r\nStatus: started\r\nx"}}'
check "pr-line: updates the status" 0 "writing tests" "$ROOT/bin/pr-line.sh" 1 Status "writing tests"
check "pr-line: replaces the old status" 0 "Status: writing tests" body
check "pr-line: keeps a single status line" 0 "1" bash -c "$(declare -f body); body | grep -c '^Status: '"
check "pr-line: scope unchanged" 0 "Scope: search" body
check "pr-line: other content unchanged" 0 "x" bash -c "$(declare -f body); body | tail -1"
check "pr-line: updates the scope" 0 "search, wiki" "$ROOT/bin/pr-line.sh" 1 Scope "search, wiki"
check "pr-line: updating the scope keeps the status" 0 "Status: writing tests" body
state '{"pull":{"number":1,"body":"Scope: search"}}'
"$ROOT/bin/pr-line.sh" 1 Status "waiting for a reply" >/dev/null
body_is "pr-line: appends the status when there is none" "$(printf 'Scope: search\nStatus: waiting for a reply')"
state '{"pull":{"number":1,"body":null}}'
"$ROOT/bin/pr-line.sh" 1 Status "$(printf 'a\nb')" >/dev/null
body_is "pr-line: an empty body gets a single line, newlines become spaces" "Status: a b"
check "pr-line: only Scope and Status can be changed" 1 "Scope or Status" "$ROOT/bin/pr-line.sh" 1 Foo x

pr() { echo "{\"state\":\"open\",\"merged\":false,\"draft\":false,\"auto_merge\":{\"merge_method\":\"merge\"},\"mergeable_state\":\"blocked\",\"merge_commit_sha\":\"m\",\"head\":{\"sha\":\"h\"}${1:-}}"; }
done_='{"merged":true,"state":"closed"}'
state "{\"pull\":$(pr ',"draft":true'),\"checks\":[]}";           check "wait: waits on a draft too" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
logged "wait: marks the draft ready" "pr ready 1"
state "{\"pull\":$(pr),\"behind\":2,\"update_conflict\":true,\"checks\":[]}"; check "wait: conflict" 5 "conflicts with beta" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr ',"mergeable_state":"dirty"'),\"checks\":[]}"
check "wait: not behind, so a stale conflict state is ignored" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"checks\":[\"failure\"]}";               check "wait: PR is red" 2 "is red" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"checks\":[\"skipped\"]}";               check "wait: a skipped summary check counts as red" 2 "if: always()" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr ',"auto_merge":null'),\"checks\":[]}";      check "wait: waits without auto-merge too" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
logged "wait: enables auto-merge" "pr merge 1 --auto --merge"
noauto=$(pr ',"auto_merge":null')
state "{\"pull\":$noauto,\"checks\":[\"failure\"]}";              check "wait: reports red first even without auto-merge" 2 "is red" "$ROOT/bin/wait.sh" 1
notlogged "wait: no auto-merge on red" "pr merge"
state "{\"pull\":$noauto,\"checks\":[\"skipped\"]}";              check "wait: reports a skipped check first even without auto-merge" 2 "if: always()" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$noauto,\"behind\":2,\"update_conflict\":true,\"checks\":[]}"
check "wait: reports a conflict first even without auto-merge" 5 "conflicts with beta" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$noauto,\"behind\":2,\"checks\":[\"failure\"],\"then\":[{},$done_],\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait: ignores a stale red while behind" 0 "is ready to try" "$ROOT/bin/wait.sh" 1
logged "wait: enables auto-merge after updating" "pr merge 1 --auto --merge"
state "{\"pull\":$noauto,\"checks\":[],\"merge_fails\":\"auto\",\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait: merges directly when auto-merge is refused" 0 "is ready to try" "$ROOT/bin/wait.sh" 1
logged "wait: a direct merge is pinned to the tested commit" "pr merge 1 --merge --match-head-commit h"
state "{\"pull\":$noauto,\"checks\":[],\"merge_fails\":\"all\"}"
check "wait: fails when even a direct merge fails" 8 "wait.sh failed" "$ROOT/bin/wait.sh" 1
state '{}';                                                      check "wait: fails when the PR can't be fetched" 8 "wait.sh failed" "$ROOT/bin/wait.sh" 1
check "wait: no PR number given" 8 "wait.sh <PR number>" "$ROOT/bin/wait.sh"
state "{\"pull\":$(pr ',"state":"closed"'),\"checks\":[]}";       check "wait: PR closed" 1 "was closed" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"checks\":[]}";                          check "wait: times out" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"behind\":2,\"checks\":[\"failure\"],\"then\":[{},$done_],\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait: updates when behind, then waits for green" 0 "is ready to try" "$ROOT/bin/wait.sh" 1
logged "wait: calls update-branch" "PUT /pulls/1/update-branch"
state "{\"pull\":$(pr ',"mergeable_state":"dirty"'),\"behind\":2,\"checks\":[],\"then\":[{},$done_],\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait: behind but updated fine, so a stale conflict state is ignored" 0 "is ready to try" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"behind\":2,\"update_conflict\":true,\"checks\":[],\"then\":[$done_],\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait: a conflict error while the PR merges isn't a conflict" 0 "is ready to try" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"behind\":2,\"update_conflict\":true,\"checks\":[],\"then\":[$done_],\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait: doesn't print the update-branch error" 1 "" bash -c "'$ROOT/bin/wait.sh' 1 2>&1 | grep -q 'HTTP 422'"
m=$(pr ',"merged":true')
state "{\"pull\":$m,\"runs\":[{\"conclusion\":\"failure\",\"head_sha\":\"new\"}]}";  check "wait: beta is red" 3 "beta is red" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[{\"conclusion\":\"startup_failure\",\"head_sha\":\"new\"}]}"
check "wait: a beta CI startup failure counts as red" 3 "beta is red" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[{\"conclusion\":\"neutral\",\"head_sha\":\"new\"},{\"conclusion\":\"failure\",\"head_sha\":\"new\"}]}"
check "wait: a run with a conclusion isn't treated as running" 3 "beta is red" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m}";                                            check "wait: fails when beta CI can't be fetched" 8 "wait.sh failed" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[{\"conclusion\":null,\"status\":\"in_progress\",\"head_sha\":\"new\"},{\"conclusion\":\"failure\",\"head_sha\":\"new\"}]}"
check "wait: doesn't report red while a fix is still running" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[{\"conclusion\":\"cancelled\",\"head_sha\":\"new\"}]}"
check "wait: keeps waiting when the run is cancelled" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
old='{"conclusion":"success","head_sha":"old"}'
state "{\"pull\":$m,\"runs\":[$old,$old,$old]}";                   check "wait: docs-only change, no CI" 0 "didn't trigger CI" "$ROOT/bin/wait.sh" 1
called "wait: stops comparing at the first run without the PR" 1 "/compare/m..."

state '{}'
check "promote: no promotion without confirmation" 1 "Not promoted" bash -c "echo n | '$ROOT/bin/promote.sh' $A"
check "promote: not on beta" 1 "is not on beta" "$ROOT/bin/promote.sh" "$(git rev-parse origin/feat/y)"
check "promote: promotes an older version" 0 "Will merge into main" bash -c "echo y | '$ROOT/bin/promote.sh' $A"
check "promote: carries only that version" 0 "$A" git ls-remote origin "refs/heads/promote/${A:0:7}"
logged "promote: pins the commit" "--auto --merge --match-head-commit $A"
state '{"prs":[{"number":5}]}'
check "promote: rerun" 0 "Will merge into main" bash -c "echo y | '$ROOT/bin/promote.sh' $A"
notlogged "promote: doesn't reopen an existing PR" "pr create"
logged "promote: a rerun still sets auto-merge" "--auto --merge --match-head-commit $A"
state '{"merge_fails":"auto"}'
check "promote: PR is mergeable as soon as it opens" 0 "Merged into main" bash -c "echo y | '$ROOT/bin/promote.sh' $A"
logged "promote: merges directly, still pinned to the commit" "pr merge promote/${A:0:7} --merge --match-head-commit $A"
state '{"merge_fails":"all"}'
check "promote: fails when it can't merge" 1 "clean status" bash -c "echo y | '$ROOT/bin/promote.sh' $A"
check "promote: already in main" 0 "already in main" "$ROOT/bin/promote.sh" origin/main

state '{"branches":["main"],"checks":["success"]}';        check "setup: missing branch" 1 "No beta branch" "$ROOT/bin/setup.sh"
state '{"branches":["main","beta"],"checks":[]}';          check "setup: check doesn't exist" 1 "has the tests-passed check" "$ROOT/bin/setup.sh"
state '{"branches":["main","beta"],"checks":["success"],"rulesets":["moirai-base"]}'
check "setup: runs again" 0 "moirai-base already exists" "$ROOT/bin/setup.sh"
logged "setup: adds the missing one" "POST /rulesets moirai-prod"
logged "setup: enables deleting branches after merge" "delete_branch_on_merge=true"
state '{"branches":["main","beta"],"checks":["success"]}'
check "setup: dry-run lists the repo settings to change" 0 "delete_branch_on_merge=true" "$ROOT/bin/setup.sh" --dry-run
notlogged "setup: dry-run doesn't change repo settings" "PATCH"
[ "$fail" = 0 ] && echo "all passed"; exit "$fail"
