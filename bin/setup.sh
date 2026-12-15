#!/usr/bin/env bash
# setup.sh [--dry-run]：在目前的 repo 設定分支保護並開啟 auto-merge（每個 repo 做一次，需要管理者權限）
set -euo pipefail
BASE=${BASE:-beta}; PROD=${PROD:-main}; CHECK=${CHECK:-tests-passed}
DRY=; [ "${1:-}" != --dry-run ] || DRY=1

for b in "$BASE" "$PROD"; do
  gh api "repos/{owner}/{repo}/branches/$b" --jq .name >/dev/null 2>&1 || { echo "No $b branch; create it first"; exit 1; }
done
# 要求一個不存在的檢查，會讓所有 PR 永遠無法合併，所以先確認它真的跑過
# 只改文件的 commit 可能沒有跑 CI，所以往回看幾個
seen=0
for sha in $(gh api "repos/{owner}/{repo}/commits?sha=$BASE&per_page=10" --jq '.[].sha'); do
  seen=$(gh api "repos/{owner}/{repo}/commits/$sha/check-runs?check_name=$CHECK" --jq .total_count)
  [ "$seen" = 0 ] || break
done
[ "$seen" != 0 ] || { echo "No recent $BASE commit has the ${CHECK} check. Let CI run first, or set the name with CHECK="; exit 1; }

ruleset() { # 名稱 分支 合併前必須更新到最新 允許的合併方式
  cat <<JSON
{
  "name": "$1", "target": "branch", "enforcement": "active",
  "conditions": { "ref_name": { "include": ["refs/heads/$2"], "exclude": [] } },
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "pull_request", "parameters": {
        "required_approving_review_count": 0, "dismiss_stale_reviews_on_push": false,
        "require_code_owner_review": false, "require_last_push_approval": false,
        "required_review_thread_resolution": false, "allowed_merge_methods": $4 } },
    { "type": "required_status_checks", "parameters": {
        "strict_required_status_checks_policy": $3,
        "required_status_checks": [ { "context": "$CHECK", "integration_id": 15368 } ] } }
  ]
}
JSON
}

apply() {
  if [ -n "$DRY" ]; then echo "--- $1"; ruleset "$@"; return; fi
  if gh api "repos/{owner}/{repo}/rulesets" --jq '.[].name' | grep -qx "$1"; then
    echo "$1 already exists, skipped"
  else
    ruleset "$@" | gh api -X POST "repos/{owner}/{repo}/rulesets" --input - --jq '"created \(.name)"'
  fi
}

# ${BASE}：每個 PR 都要和最新的 $BASE 一起測過才能進
apply moirai-base "$BASE" true '["merge", "squash", "rebase"]'
# ${PROD}：不要求更新。它有 $BASE 沒有的 merge commit，要求更新會改掉你驗收過的 commit。
# 只准用 merge commit，squash 會讓兩條分支分岔，下次放行就衝突。
apply moirai-prod "$PROD" false '["merge"]'

# 放在 ruleset 之後：deletion 規則會擋下自動刪除，beta 和 main 才不會被刪
if [ -n "$DRY" ]; then
  echo "--- repo settings"; echo "allow_auto_merge=true delete_branch_on_merge=true"
else
  gh api -X PATCH "repos/{owner}/{repo}" -F allow_auto_merge=true -F delete_branch_on_merge=true \
    --jq '"auto-merge: \(.allow_auto_merge), delete branch on merge: \(.delete_branch_on_merge)"'
fi
