#!/usr/bin/env bash
# wait.sh <PR 編號> [--wait-red]：把 PR 標成 ready、開 auto-merge，等到它進了 $BASE 而且 $BASE 綠燈才結束。
#   落後時會自動更新分支，但一次只更新排最前面的 PR：$BASE 一次只進一個，全部一起更新的話，沒進去的都白測一次
#   --wait-red：$BASE 紅燈時不以 3 或 9 結束，等它修好
# 結束碼：0 可以試用  1 PR 被關閉  2 PR 紅燈，$BASE 是綠的  3 這個 PR 讓 $BASE 變紅  4 逾時  5 有衝突
#         8 wait.sh 出錯（例如查不到 GitHub），不知道 PR 的狀態  9 紅燈，但 $BASE 在這個 PR 之前就紅了
set -euo pipefail
# 不攔下來的話，set -e 會用 1 結束，被誤認為「PR 被關閉」
trap 'echo "wait.sh failed; can'"'"'t tell the state of PR #${PR:-?}" >&2; exit 8' ERR
BASE=${BASE:-beta}; CHECK=${CHECK:-tests-passed}; WORKFLOW=${WORKFLOW:-ci.yml}
EVERY=${EVERY:-30}; WAIT_MIN=${WAIT_MIN:-90}; GRACE_MIN=${GRACE_MIN:-5}
usage() { echo "usage: wait.sh <PR number> [--wait-red]" >&2; exit 8; }
PR=${1:-}; [ -n "$PR" ] || usage
WAIT_RED=; case ${2:-} in "") ;; --wait-red) WAIT_RED=1 ;; *) usage ;; esac
P="repos/{owner}/{repo}"
# $BASE 最新一次有結果的 push run：green、red <sha7> <run id>、running 或 none；分類跟 start.sh 一致
base_ci() {
  gh api "$P/actions/workflows/$WORKFLOW/runs?branch=$BASE&event=push&per_page=10" --jq '
    first(.workflow_runs[] | (.conclusion // .status) as $r |
      if $r == "success" then "green"
      elif IN($r; "failure", "timed_out", "startup_failure") then "red \(.head_sha[0:7]) \(.id)"
      elif IN($r; "queued", "in_progress", "requested", "waiting", "pending") then "running"
      else empty end) // "none"'
}
# 剛更新的分支要過一下 CI 才會出現，這段時間（秒）內也當成正在測
SETTLE=120
# 輪到哪個 PR 更新分支：印出它的編號，前面有 PR 正在測就印空的。
# 別人的 PR 要開了 auto-merge 才算在排隊：沒開的測完也不會合併，讓它佔位置會卡住所有人。
# 紅燈和有衝突的也不算，它們要等自己的 agent 修。自己一定算，這兩種狀況前面的迴圈會另外報
queue_turn() {
  gh api graphql -F owner='{owner}' -F repo='{repo}' -f base="$BASE" -f query='
    query($owner: String!, $repo: String!, $base: String!) {
      repository(owner: $owner, name: $repo) {
        pullRequests(states: OPEN, baseRefName: $base, first: 100) { nodes {
          number isDraft isCrossRepository mergeable
          autoMergeRequest { enabledAt }
          headRef { compare(headRef: $base) { aheadBy } }
          commits(last: 1) { nodes { commit { committedDate statusCheckRollup { state } } } }
        } }
      }
    }' --jq '
    [.data.repository.pullRequests.nodes[]
      | select(.number != '"$PR"' and .autoMergeRequest != null and (.isDraft or .isCrossRepository | not) and .mergeable != "CONFLICTING")
      | .commits.nodes[0].commit as $c | ($c.statusCheckRollup.state // "") as $ci
      | select($ci | IN("FAILURE", "ERROR") | not)
      | {number, behind: (.headRef.compare.aheadBy > 0),
         testing: ($ci == "PENDING" or now - ($c.committedDate | fromdateiso8601) < '"$SETTLE"')}] as $queue |
    if any($queue[]; (.behind | not) and .testing) then ""
    else [$queue[] | select(.behind) | .number] + ['"$PR"'] | min end'
}
now() { date +%s; }
END=$(( $(now) + WAIT_MIN * 60 ))
tick() { [ "$(now)" -lt "$END" ] || { echo "Timed out: $1"; exit 4; }; sleep "$EVERY"; }

# gh 的結果先存進變數再讀：process substitution 裡的失敗不會觸發 ERR，會被當成空結果
while :; do
  why="PR #$PR is not merged yet"
  pull=$(gh api "$P/pulls/$PR" --jq '[.state, .merged, .draft, (.auto_merge != null),
    (.merge_commit_sha // "-"), .head.sha, .created_at, (.merged_at // "-")] | @tsv')
  IFS=$'\t' read -r state merged draft auto sha head created merged_at <<<"$pull"
  [ "$merged" = true ] && break
  [ "$state" = open ] || { echo "PR #$PR was closed without merging"; exit 1; }
  if [ "$draft" = true ]; then
    echo "PR #$PR is a draft; marking it ready"
    gh pr ready "$PR" >/dev/null
  fi
  # mergeable_state 不一定會說落後（可能只回 blocked），所以直接比對 commit
  behind=$(gh api "$P/compare/$BASE...$head" --jq .behind_by)
  if [ "$behind" != 0 ]; then
    why="PR #$PR is behind ${BASE}; waiting for its turn"
    turn=$(queue_turn)
    if [ "$turn" = "$PR" ]; then
      echo "PR #$PR is behind ${BASE}; updating and retesting"
      # 衝突只看 update-branch 的結果：mergeable_state 在 push 後會短暫停在舊的 dirty；
      # 沒落後的分支已經包含整個 $BASE，不可能衝突
      if ! err=$(gh api -X PUT "$P/pulls/$PR/update-branch" -f expected_head_sha="$head" --silent 2>&1); then
        case $err in
          *"merge conflict"*)
            # PR 剛好在這時合併，GitHub 也會回這個錯
            [ "$(gh api "$P/pulls/$PR" --jq .merged)" = true ] || { echo "PR #$PR conflicts with $BASE; resolve it first"; exit 5; } ;;
        esac
      fi
    elif [ -n "$turn" ]; then
      echo "PR #$turn is ahead of PR #$PR in the queue; updating it"
      # 它的 wait.sh 可能已經不在了，沒人幫它更新的話，排在後面的都會卡住
      gh api -X PUT "$P/pulls/$turn/update-branch" --silent >/dev/null 2>&1 || true
    fi
  else
    red=$(gh api "$P/commits/$head/check-runs?check_name=$CHECK" \
      --jq '[.check_runs[].conclusion | select(. == "failure" or . == "timed_out" or . == "skipped")] | .[0] // ""')
    case $red in
      "") ;;
      # 被略過的必要檢查，GitHub 會當成通過，紅燈的 PR 也能合併
      skipped) echo "PR #$PR: $CHECK was skipped, so nothing was tested. The CI summary job needs if: always() and must fail when any of its needs fails"; exit 2 ;;
      # 沒落後的 PR 包含 $BASE 的最新 commit，跟 $BASE 的 CI 測的是同一個基底，$BASE 也紅就不一定是這個 PR 的錯
      *) base=$(base_ci)
         case $base in
           running) why="PR #$PR is red; waiting for $BASE CI to tell whether $BASE is red too" ;;
           red*) read -r _ bsha brun <<<"$base"
             [ -n "$WAIT_RED" ] || { echo "PR #$PR is red, and so is $BASE ($bsha, run $brun); it may not be yours. To wait for the fix: wait.sh $PR --wait-red"; exit 9; }
             why="PR #$PR is red and so is $BASE ($bsha); $BASE isn't fixed yet" ;;
           *) echo "PR #$PR is red; fix it first"; exit 2 ;;
         esac ;;
    esac
    # 紅燈要先報再開 auto-merge：檢查被略過的紅燈 PR，一開 auto-merge 就會被 GitHub 合併
    if [ -z "$red" ] && [ "$auto" != true ]; then
      # 已經能合併的 PR，GitHub 不讓開 auto-merge，這時直接合併，鎖定剛確認過的 commit
      if gh pr merge "$PR" --auto --merge >/dev/null 2>&1; then
        echo "PR #$PR: auto-merge on"
      else
        gh pr merge "$PR" --merge --match-head-commit "$head" >/dev/null
        echo "PR #$PR: merged directly"
      fi
    fi
  fi
  tick "$why"
done

# 排隊花的時間和分支被更新的次數；這兩個數字變大，就是一次只進一個開始拖慢交付了
took=$(gh api "$P/issues/$PR/events?per_page=100" --jq '
  ([.[] | select(.event == "ready_for_review") | .created_at][0] // "'"$created"'") as $ready |
  (("'"$merged_at"'" | fromdateiso8601) - ($ready | fromdateiso8601)) / 60 | floor')
updates=$(gh api "$P/pulls/$PR/commits?per_page=100" --jq '[.[] | select(.parents | length > 1)] | length')
echo "PR #$PR merged ${took}m after it was ready; updates from ${BASE}: $updates"

GRACE=$(( $(now) + GRACE_MIN * 60 ))
while :; do
  found=; running=; green=; red=; before=; before_run=; inside=1
  runs=$(gh api "$P/actions/workflows/$WORKFLOW/runs?branch=$BASE&event=push&per_page=10" \
    --jq '.workflow_runs[] | [(.conclusion // .status), .head_sha, .id] | @tsv')
  # 較新的 push 可能取消舊的 run，也可能是後來的 PR 讓 $BASE 變紅，所以包含這個 PR 的 run 只要綠過一次就算可以試用。
  # 包含這個 PR 的 run 只有紅燈時，看它合併前最後一次的結果，分出是不是這個 PR 弄紅的
  while IFS=$'\t' read -r result run_sha run_id; do
    [ -n "$run_sha" ] || break
    if [ -n "$inside" ]; then
      rel=$(gh api "$P/compare/$sha...$run_sha" --jq .status)
      # run 由新到舊排，$BASE 又不能改寫歷史，這一個不含這個 PR，更舊的也不會含，不用再比對
      case $rel in ahead|identical) found=1 ;; *) inside= ;; esac
    fi
    case $result in
      success) r=green ;;
      failure|timed_out|startup_failure) r=red ;;
      queued|in_progress|requested|waiting|pending) r=running ;;
      *) continue ;;    # cancelled、skipped、neutral 這類沒有測出結果，看更舊的一次
    esac
    if [ -z "$inside" ]; then before=$r; before_run="${run_sha:0:7}, run $run_id"; break; fi
    case $r in
      green) green=$run_sha; break ;;
      red) [ -n "$red" ] || red=$run_sha ;;
      running) running=1 ;;
    esac
  done <<<"$runs"
  [ -z "$green" ] || { echo "PR #$PR is ready to try in $BASE ${green:0:7}"; exit 0; }
  late=; [ "$(now)" -lt "$GRACE" ] || late=1
  # 還有 run 在跑就等它的結果：可能是修復，也可能決定紅燈是誰的
  if [ -z "$running" ] && [ "$before" != running ] && [ -z "$WAIT_RED" ]; then
    if [ "$before" = red ] && { [ -n "$red" ] || { [ -z "$found" ] && [ -n "$late" ]; }; }; then
      echo "$BASE is red ($before_run) and already was before PR #$PR merged; it isn't this PR's. To wait for the fix: wait.sh $PR --wait-red"; exit 9
    fi
    [ -z "$red" ] || { echo "$BASE is red (${red:0:7}); PR #$PR can't be tried yet"; exit 3; }
  fi
  if [ -z "$found" ] && [ -n "$late" ] && [ "$before" != red ] && [ "$before" != running ]; then
    echo "PR #$PR is in ${BASE}; it didn't trigger CI (a docs-only change, for example)"; exit 0
  fi
  tick "PR #$PR is merged; waiting for $BASE CI"
done
