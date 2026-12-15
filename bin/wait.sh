#!/usr/bin/env bash
# wait.sh <PR 編號>：把 PR 標成 ready、開 auto-merge，等到它進了 $BASE 而且 $BASE 綠燈才結束。落後時會自動更新分支。
# 結束碼：0 可以試用  1 PR 被關閉  2 PR 紅燈  3 $BASE 紅燈  4 逾時  5 有衝突
#         8 wait.sh 出錯（例如查不到 GitHub），不知道 PR 的狀態
set -euo pipefail
# 不攔下來的話，set -e 會用 1 結束，被誤認為「PR 被關閉」
trap 'echo "wait.sh failed; can'"'"'t tell the state of PR #${PR:-?}" >&2; exit 8' ERR
BASE=${BASE:-beta}; CHECK=${CHECK:-tests-passed}; WORKFLOW=${WORKFLOW:-ci.yml}
EVERY=${EVERY:-30}; WAIT_MIN=${WAIT_MIN:-90}; GRACE_MIN=${GRACE_MIN:-5}
PR=${1:-}; [ -n "$PR" ] || { echo "usage: wait.sh <PR number>" >&2; exit 8; }
P="repos/{owner}/{repo}"
now() { date +%s; }
END=$(( $(now) + WAIT_MIN * 60 ))
tick() { [ "$(now)" -lt "$END" ] || { echo "Timed out: $1"; exit 4; }; sleep "$EVERY"; }

# gh 的結果先存進變數再讀：process substitution 裡的失敗不會觸發 ERR，會被當成空結果
while :; do
  pull=$(gh api "$P/pulls/$PR" --jq '[.state, .merged, .draft, (.auto_merge != null),
    (.merge_commit_sha // "-"), .head.sha] | @tsv')
  IFS=$'\t' read -r state merged draft auto sha head <<<"$pull"
  [ "$merged" = true ] && break
  [ "$state" = open ] || { echo "PR #$PR was closed without merging"; exit 1; }
  if [ "$draft" = true ]; then
    echo "PR #$PR is a draft; marking it ready"
    gh pr ready "$PR" >/dev/null
  fi
  # mergeable_state 不一定會說落後（可能只回 blocked），所以直接比對 commit
  behind=$(gh api "$P/compare/$BASE...$head" --jq .behind_by)
  if [ "$behind" != 0 ]; then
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
  else
    red=$(gh api "$P/commits/$head/check-runs?check_name=$CHECK" \
      --jq '[.check_runs[].conclusion | select(. == "failure" or . == "timed_out" or . == "skipped")] | .[0] // ""')
    case $red in
      "") ;;
      # 被略過的必要檢查，GitHub 會當成通過，紅燈的 PR 也能合併
      skipped) echo "PR #$PR: $CHECK was skipped, so nothing was tested. The CI summary job needs if: always() and must fail when any of its needs fails"; exit 2 ;;
      *) echo "PR #$PR is red; fix it first"; exit 2 ;;
    esac
    # 紅燈要先報再開 auto-merge：檢查被略過的紅燈 PR，一開 auto-merge 就會被 GitHub 合併
    if [ "$auto" != true ]; then
      # 已經能合併的 PR，GitHub 不讓開 auto-merge，這時直接合併，鎖定剛確認過的 commit
      if gh pr merge "$PR" --auto --merge >/dev/null 2>&1; then
        echo "PR #$PR: auto-merge on"
      else
        gh pr merge "$PR" --merge --match-head-commit "$head" >/dev/null
        echo "PR #$PR: merged directly"
      fi
    fi
  fi
  tick "PR #$PR is not merged yet"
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
      success) echo "PR #$PR is ready to try in $BASE ${run_sha:0:7}"; exit 0 ;;
      failure|timed_out|startup_failure)
        [ -z "$running" ] || break    # 更新的一版還在跑，可能就是修復，等它的結果
        echo "$BASE is red (${run_sha:0:7}); PR #$PR can't be tried yet"; exit 3 ;;
      queued|in_progress|requested|waiting|pending) running=1 ;;
      # cancelled、skipped、neutral 這類沒有測出結果，看更舊的一次
    esac
  done <<<"$runs"
  if [ -z "$found" ] && [ "$(now)" -ge "$GRACE" ]; then
    echo "PR #$PR is in ${BASE}; it didn't trigger CI (a docs-only change, for example)"; exit 0
  fi
  tick "PR #$PR is merged; waiting for $BASE CI"
done
