#!/usr/bin/env bash
# start.sh                                  看誰正在做什麼
# start.sh <分支名> "<標題>" "<範圍>"       開工：開新的 worktree 和分支，並開 draft PR
#                                           $BASE 紅燈時從最後一次綠燈開；修紅燈的 PR 要用 FROM_TIP=1 從最新的 commit 開
set -euo pipefail
BASE=${BASE:-beta}; STALE_H=${STALE_H:-3}; WORKFLOW=${WORKFLOW:-ci.yml}; FROM_TIP=${FROM_TIP:-}

# 結果的分類跟 wait.sh 一致；紅了多久從最後一次綠燈之後的第一次失敗算起，讓 agent 對照一小時的接手規則
ci=$(gh api "repos/{owner}/{repo}/actions/workflows/$WORKFLOW/runs?branch=$BASE&event=push&per_page=100" --jq '
  [.workflow_runs[] | (.conclusion // .status) as $r | {sha: .head_sha, id, t: .created_at, k:
    (if $r == "success" then "green"
     elif IN($r; "failure", "timed_out", "startup_failure") then "red"
     elif IN($r; "queued", "in_progress", "requested", "waiting", "pending") then "running"
     else empty end)}] |
  ([.[] | select(.k == "green")][0].sha // "") as $green |
  (map(.k != "running") | index(true)) as $i |
  if $i == null then ["none", "no CI result yet\(if length > 0 then ", run in progress" else "" end)", $green]
  else .[$i] as $last | (if $i > 0 then ", newer run in progress" else "" end) as $more |
    if $last.k == "green" then ["green", "green (\($last.sha[0:7]))\($more)", $green]
    else (.[$i:] | (map(.k == "green") | index(true)) as $g | (if $g then .[:$g] else . end)
          | map(select(.k == "red")) | last.t | fromdateiso8601) as $since |
      ["red", "red for \((now - $since) / 3600 | floor)h (\($last.sha[0:7]), run \($last.id))\($more)", $green]
    end
  end | @tsv')
IFS=$'\t' read -r ci_kind ci_line green <<<"$ci"
echo "$BASE: $ci_line"

# 從 fork 來的 PR 是外部貢獻，列出來但不算進行中。
# 太久沒動靜的 PR 多半是 agent 中斷了，標成停滯讓派工的人決定；不自動關掉，因為大家共用帳號，分不出它是不是在等人回覆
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
# 從主 repo 算位置，在別的 worktree 裡執行也會放在同一個地方
main=$(cd "$(git rev-parse --path-format=absolute --git-common-dir)/.." && pwd)
wt="$main-worktrees/${branch//\//-}"
from=origin/$BASE
# 紅燈的 commit 留在 $BASE 上，合併前 wait.sh 會把分支更新到最新的 $BASE，所以開發期間先避開它
if [ "$ci_kind" = red ] && [ -z "$FROM_TIP" ]; then
  if [ -n "$green" ]; then from=$green; echo "branching from last green ${green:0:7}"
  else echo "no green run found; branching from tip"; fi
fi
git fetch -q origin "$BASE"
git worktree add -q --no-track -b "$branch" "$wt" "$from"
git -C "$wt" commit -q --allow-empty -m "Start: $title"
git -C "$wt" push -q -u origin "$branch"
gh pr create --draft --base "$BASE" --head "$branch" --title "$title" --body "Scope: $scope"$'\n'"Status: started"
echo "Worktree: $wt"
