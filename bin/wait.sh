#!/usr/bin/env bash
# wait.sh <PR 編號>：等到這個 PR 進了 $BASE 而且 $BASE 綠燈才結束。落後時會自動更新分支。
# 結束碼：0 可以試用  1 PR 被關閉  2 PR 紅燈  3 $BASE 紅燈  4 逾時  5 有衝突  6 還是 draft
set -euo pipefail
BASE=${BASE:-beta}; CHECK=${CHECK:-tests-passed}; WORKFLOW=${WORKFLOW:-ci.yml}
EVERY=${EVERY:-30}; WAIT_MIN=${WAIT_MIN:-90}; GRACE_MIN=${GRACE_MIN:-5}
PR=${1:?請給 PR 編號}; P="repos/{owner}/{repo}"
now() { date +%s; }
END=$(( $(now) + WAIT_MIN * 60 ))
tick() { [ "$(now)" -lt "$END" ] || { echo "逾時：$1"; exit 4; }; sleep "$EVERY"; }

while :; do
  IFS=$'\t' read -r state merged draft mstate sha head < <(gh api "$P/pulls/$PR" \
    --jq '[.state, .merged, .draft, (.mergeable_state // "unknown"), (.merge_commit_sha // "-"), .head.sha] | @tsv')
  [ "$merged" = true ] && break
  [ "$state" = open ] || { echo "PR #$PR 被關閉，沒有合併"; exit 1; }
  [ "$draft" = false ] || { echo "PR #$PR 還是 draft，先執行 gh pr ready"; exit 6; }
  [ "$mstate" != dirty ] || { echo "PR #$PR 和 $BASE 衝突，要先解決"; exit 5; }
  # mergeable_state 不一定會說落後（可能只回 blocked），所以直接比對 commit
  if [ "$(gh api "$P/compare/$BASE...$head" --jq .behind_by)" != 0 ]; then
    echo "PR #$PR 落後 ${BASE}，更新後重測"
    gh api -X PUT "$P/pulls/$PR/update-branch" -f expected_head_sha="$head" --silent || true
  else
    red=$(gh api "$P/commits/$head/check-runs?check_name=$CHECK" \
      --jq '[.check_runs[] | select(.conclusion == "failure" or .conclusion == "timed_out")] | length')
    [ "$red" = 0 ] || { echo "PR #$PR 紅燈，要先修"; exit 2; }
  fi
  tick "PR #$PR 還沒合併"
done

GRACE=$(( $(now) + GRACE_MIN * 60 ))
while :; do
  found=; running=
  # 較新的 push 可能取消舊的 run，所以看「包含這個 PR」的最新一次結果
  while IFS=$'\t' read -r result run_sha; do
    case $(gh api "$P/compare/$sha...$run_sha" --jq .status) in ahead|identical) ;; *) continue ;; esac
    found=1
    case $result in
      success) echo "PR #$PR 可以試用了，$BASE 版本 ${run_sha:0:7}"; exit 0 ;;
      cancelled) ;;
      failure|timed_out)
        [ -z "$running" ] || break    # 更新的一版還在跑，可能就是修復，等它的結果
        echo "$BASE 紅燈（${run_sha:0:7}），PR #$PR 還不能試用"; exit 3 ;;
      *) running=1 ;;
    esac
  done < <(gh api "$P/actions/workflows/$WORKFLOW/runs?branch=$BASE&event=push&per_page=10" \
    --jq '.workflow_runs[] | [(.conclusion // .status), .head_sha] | @tsv')
  if [ -z "$found" ] && [ "$(now)" -ge "$GRACE" ]; then
    echo "PR #$PR 已進 ${BASE}，這次沒有觸發 CI（例如只改文件）"; exit 0
  fi
  tick "PR #$PR 已合併，等 $BASE 的 CI"
done
