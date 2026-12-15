#!/usr/bin/env bash
# pr-line.sh <PR number> <Scope|Status> "<text>": rewrite that line of the PR body and leave the rest untouched
# gh pr edit --body replaces the whole body and easily drops the other line, so always edit through this script
set -euo pipefail
PR=${1:?PR number required}; key=${2:-}; value=${3:-}
case $key in Scope|Status) ;; *) echo "The second argument must be Scope or Status"; exit 1 ;; esac
P="repos/{owner}/{repo}/pulls/$PR"
line="$key: ${value//[$'\r\n']/ }"

body=$(gh api "$P" --jq '.body // ""')
new=; found=
if [ -n "$body" ]; then
  while IFS= read -r l; do
    case $l in "$key: "*) l=$line; found=1 ;; esac
    new+="$l"$'\n'
  done <<<"$body"
fi
[ -n "$found" ] || new+="$line"$'\n'
gh api -X PATCH "$P" -f body="${new%$'\n'}" --silent
echo "PR #$PR $line"
