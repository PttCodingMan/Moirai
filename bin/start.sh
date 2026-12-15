#!/usr/bin/env bash
# start.sh                                see who is working on what
# start.sh <branch> "<title>" "<scope>"   start work: create a new worktree and branch, and open a draft PR
set -euo pipefail
BASE=${BASE:-beta}; STALE_H=${STALE_H:-3}

# PRs from forks are outside contributions: listed, but not counted as in progress.
# A PR idle for too long usually means its agent was interrupted. Mark it stalled and let whoever handed out the work decide; don't close it automatically, because everyone shares one account and there's no telling whether it is waiting for a reply
busy=$(gh api "repos/{owner}/{repo}/pulls?state=open&base=$BASE&per_page=100" --jq '
  def line($k): (.body // "") | split("\n") | map(select(startswith($k + ": ")) | .[($k | length) + 2:] | rtrimstr("\r")) | .[0];
  .[] | ((now - (.updated_at | fromdateiso8601)) / 3600) as $idle |
  (if .head.repo.full_name != .base.repo.full_name then "[external]"
   elif $idle >= '"$STALE_H"' then "[stalled \($idle | floor)h]"
   elif .draft then "[in progress]" else "[ready]" end) as $kind |
  "\($kind) #\(.number) \(.title) | \(line("Scope") // "no scope") | \(line("Status") // "no status") | \(.updated_at[0:16])Z"')
n=$(grep -cE '^\[(in progress|ready)\]' <<<"$busy" || true)
echo "${n} in progress"; [ -z "$busy" ] || echo "$busy"
[ $# -gt 0 ] || exit 0

branch=${1:?}; title=${2:?title required}; scope=${3:?scope required}
# Resolve the location from the main repo, so running this from another worktree puts it in the same place
main=$(cd "$(git rev-parse --path-format=absolute --git-common-dir)/.." && pwd)
wt="$main-worktrees/${branch//\//-}"
git fetch -q origin "$BASE"
git worktree add -q --no-track -b "$branch" "$wt" "origin/$BASE"
git -C "$wt" commit -q --allow-empty -m "Start: $title"
git -C "$wt" push -q -u origin "$branch"
gh pr create --draft --base "$BASE" --head "$branch" --title "$title" --body "Scope: $scope"$'\n'"Status: started"
echo "Worktree: $wt"
