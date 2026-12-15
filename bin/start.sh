#!/usr/bin/env bash
# start.sh                                  看誰正在做什麼
# start.sh <分支名> "<標題>" "<範圍>"       開工：建分支並開 draft PR
set -euo pipefail
BASE=${BASE:-beta}; MAX=${MAX:-3}

busy=$(gh api "repos/{owner}/{repo}/pulls?state=open&base=$BASE&per_page=100" --jq '.[] |
  "#\(.number) \(if .draft then "[進行中]" else "[等合併]" end) \(.title)｜\((.body // "") | capture("(?m)^Scope: (?<s>[^\r\n]*)").s // "沒寫範圍")｜\(.updated_at[0:16])Z"')
n=$(grep -c . <<<"$busy" || true)
echo "目前 $n 件（上限 $MAX）"; [ "$n" = 0 ] || echo "$busy"
[ $# -gt 0 ] || exit 0

branch=${1:?}; title=${2:?請寫標題}; scope=${3:?請寫範圍}
[ "$n" -lt "$MAX" ] || { echo "已達上限，先處理開著的 PR"; exit 1; }
git fetch -q origin "$BASE"
git switch -q -c "$branch" --no-track "origin/$BASE"
git commit -q --allow-empty -m "Start: $title"
git push -q -u origin "$branch"
gh pr create --draft --base "$BASE" --head "$branch" --title "$title" --body "Scope: $scope"
