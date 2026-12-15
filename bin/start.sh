#!/usr/bin/env bash
# start.sh                                  看誰正在做什麼
# start.sh <分支名> "<標題>" "<範圍>"       開工：開新的 worktree 和分支，並開 draft PR
set -euo pipefail
BASE=${BASE:-beta}; MAX=${MAX:-3}; STALE_H=${STALE_H:-3}

# 從 fork 來的 PR 是外部貢獻，列出來但不佔名額。
# 太久沒動靜的 PR 多半是 agent 中斷了，標成停滯、讓出名額，但不關掉：大家共用帳號，分不出它是不是在等人回覆
busy=$(gh api "repos/{owner}/{repo}/pulls?state=open&base=$BASE&per_page=100" --jq '
  def line($k): (.body // "") | split("\n") | map(select(startswith($k + ": ")) | .[($k | length) + 2:] | rtrimstr("\r")) | .[0];
  .[] | ((now - (.updated_at | fromdateiso8601)) / 3600) as $idle |
  (if .head.repo.full_name != .base.repo.full_name then "[外部]"
   elif $idle >= '"$STALE_H"' then "[停滯 \($idle | floor) 小時]"
   elif .draft then "[進行中]" else "[等合併]" end) as $kind |
  "\($kind) #\(.number) \(.title)｜\(line("Scope") // "沒寫範圍")｜\(line("Status") // "沒寫狀態")｜\(.updated_at[0:16])Z"')
n=$(grep -cE '^\[(進行中|等合併)\]' <<<"$busy" || true)
echo "目前 ${n} 件（上限 ${MAX}）"; [ -z "$busy" ] || echo "$busy"
[ $# -gt 0 ] || exit 0

branch=${1:?}; title=${2:?請寫標題}; scope=${3:?請寫範圍}
[ "$n" -lt "$MAX" ] || { echo "已達上限，先處理開著的 PR"; exit 1; }
# 從主 repo 算位置，在別的 worktree 裡執行也會放在同一個地方
main=$(cd "$(git rev-parse --path-format=absolute --git-common-dir)/.." && pwd)
wt="$main-worktrees/${branch//\//-}"
git fetch -q origin "$BASE"
git worktree add -q --no-track -b "$branch" "$wt" "origin/$BASE"
git -C "$wt" commit -q --allow-empty -m "Start: $title"
git -C "$wt" push -q -u origin "$branch"
gh pr create --draft --base "$BASE" --head "$branch" --title "$title" --body "Scope: $scope"$'\n'"Status: started"
echo "工作目錄：$wt"
