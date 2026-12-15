#!/usr/bin/env bash
# wait.sh <PR 編號>：等到這個 PR 進了 $BASE 而且 $BASE 綠燈才結束。落後時會自動更新分支。
# 結束碼：0 可以試用  1 PR 被關閉  2 PR 紅燈  3 $BASE 紅燈  4 逾時  5 有衝突  6 還是 draft
#         7 沒開 auto-merge  8 wait.sh 出錯（例如查不到 GitHub），不知道 PR 的狀態
set -euo pipefail
# 不攔下來的話，set -e 會用 1 結束，被誤認為「PR 被關閉」
trap 'echo "wait.sh 出錯，無法判斷 PR #${PR:-?} 的狀態" >&2; exit 8' ERR
BASE=${BASE:-beta}; CHECK=${CHECK:-tests-passed}; WORKFLOW=${WORKFLOW:-ci.yml}
EVERY=${EVERY:-30}; WAIT_MIN=${WAIT_MIN:-90}; GRACE_MIN=${GRACE_MIN:-5}
PR=${1:-}; [ -n "$PR" ] || { echo "用法：wait.sh <PR 編號>" >&2; exit 8; }
P="repos/{owner}/{repo}"
now() { date +%s; }
END=$(( $(now) + WAIT_MIN * 60 ))
tick() { [ "$(now)" -lt "$END" ] || { echo "逾時：$1"; exit 4; }; sleep "$EVERY"; }

# gh 的結果先存進變數再讀：process substitution 裡的失敗不會觸發 ERR，會被當成空結果
while :; do
  pull=$(gh api "$P/pulls/$PR" --jq '[.state, .merged, .draft, (.auto_merge != null),
    (.mergeable_state // "unknown"), (.merge_commit_sha // "-"), .head.sha] | @tsv')
  IFS=$'\t' read -r state merged draft auto mstate sha head <<<"$pull"
  [ "$merged" = true ] && break
  [ "$state" = open ] || { echo "PR #$PR 被關閉，沒有合併"; exit 1; }
  [ "$draft" = false ] || { echo "PR #$PR 還是 draft，先執行 gh pr ready"; exit 6; }
  [ "$mstate" != dirty ] || { echo "PR #$PR 和 $BASE 衝突，要先解決"; exit 5; }
  # mergeable_state 不一定會說落後（可能只回 blocked），所以直接比對 commit
  behind=$(gh api "$P/compare/$BASE...$head" --jq .behind_by)
  if [ "$behind" != 0 ]; then
    echo "PR #$PR 落後 ${BASE}，更新後重測"
    gh api -X PUT "$P/pulls/$PR/update-branch" -f expected_head_sha="$head" --silent || true
  else
    red=$(gh api "$P/commits/$head/check-runs?check_name=$CHECK" \
      --jq '[.check_runs[].conclusion | select(. == "failure" or . == "timed_out" or . == "skipped")] | .[0] // ""')
    case $red in
      "") ;;
      # 被略過的必要檢查，GitHub 會當成通過，紅燈的 PR 也能合併
      skipped) echo "PR #$PR 的 $CHECK 被略過，等於沒測。CI 的彙總 job 要加 if: always()，並在 needs 有失敗時失敗"; exit 2 ;;
      *) echo "PR #$PR 紅燈，要先修"; exit 2 ;;
    esac
    # 紅燈要先報：紅燈的 PR 照著提示開 auto-merge，檢查被略過時 GitHub 會直接合併
    [ "$auto" = true ] || { echo "PR #$PR 沒開 auto-merge，先執行 gh pr merge --auto --merge"; exit 7; }
  fi
  tick "PR #$PR 還沒合併"
done

GRACE=$(( $(now) + GRACE_MIN * 60 ))
while :; do
  found=; running=
  runs=$(gh api "$P/actions/workflows/$WORKFLOW/runs?branch=$BASE&event=push&per_page=10" \
    --jq '.workflow_runs[] | [(.conclusion // .status), .head_sha] | @tsv')
  # 較新的 push 可能取消舊的 run，所以看「包含這個 PR」的最新一次結果
  while IFS=$'\t' read -r result run_sha; do
    [ -n "$run_sha" ] || break
    rel=$(gh api "$P/compare/$sha...$run_sha" --jq .status)
    # run 由新到舊排，$BASE 又不能改寫歷史，這一個不含這個 PR，更舊的也不會含
    case $rel in ahead|identical) ;; *) break ;; esac
    found=1
    case $result in
      success) echo "PR #$PR 可以試用了，$BASE 版本 ${run_sha:0:7}"; exit 0 ;;
      failure|timed_out|startup_failure)
        [ -z "$running" ] || break    # 更新的一版還在跑，可能就是修復，等它的結果
        echo "$BASE 紅燈（${run_sha:0:7}），PR #$PR 還不能試用"; exit 3 ;;
      queued|in_progress|requested|waiting|pending) running=1 ;;
      # cancelled、skipped、neutral 這類沒有測出結果，看更舊的一次
    esac
  done <<<"$runs"
  if [ -z "$found" ] && [ "$(now)" -ge "$GRACE" ]; then
    echo "PR #$PR 已進 ${BASE}，這次沒有觸發 CI（例如只改文件）"; exit 0
  fi
  tick "PR #$PR 已合併，等 $BASE 的 CI"
done
