#!/usr/bin/env bash
# pr-line.sh <PR 編號> <Scope|Status> "<內容>"：改寫 PR 說明裡的那一行，其他內容不動
# gh pr edit --body 會換掉整段說明，直接用很容易把另一行弄丟，所以統一用這支改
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
