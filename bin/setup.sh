#!/usr/bin/env bash
# setup.sh [--dry-run]: set up branch protection and enable auto-merge in the current repo (once per repo; needs admin rights)
set -euo pipefail
BASE=${BASE:-beta}; PROD=${PROD:-main}; CHECK=${CHECK:-tests-passed}
DRY=; [ "${1:-}" != --dry-run ] || DRY=1

for b in "$BASE" "$PROD"; do
  gh api "repos/{owner}/{repo}/branches/$b" --jq .name >/dev/null 2>&1 || { echo "No $b branch; create it first"; exit 1; }
done
# Requiring a check that doesn't exist would keep every PR from ever merging, so first confirm it has actually run
# Docs-only commits may not have run CI, so look back a few commits
seen=0
for sha in $(gh api "repos/{owner}/{repo}/commits?sha=$BASE&per_page=10" --jq '.[].sha'); do
  seen=$(gh api "repos/{owner}/{repo}/commits/$sha/check-runs?check_name=$CHECK" --jq .total_count)
  [ "$seen" = 0 ] || break
done
[ "$seen" != 0 ] || { echo "No recent $BASE commit has the ${CHECK} check. Let CI run first, or set the name with CHECK="; exit 1; }

ruleset() { # name branch must-be-up-to-date-before-merge allowed-merge-methods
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

# ${BASE}: every PR must be tested together with the latest $BASE before it gets in
apply moirai-base "$BASE" true '["merge", "squash", "rebase"]'
# ${PROD}: don't require updating. It has merge commits that $BASE lacks, so an update would change the commit you verified.
# Merge commits only: squash makes the two branches diverge, and the next promotion conflicts.
apply moirai-prod "$PROD" false '["merge"]'

# After the rulesets: their deletion rule blocks the automatic deletion, so beta and main don't get deleted
if [ -n "$DRY" ]; then
  echo "--- repo settings"; echo "allow_auto_merge=true delete_branch_on_merge=true"
else
  gh api -X PATCH "repos/{owner}/{repo}" -F allow_auto_merge=true -F delete_branch_on_merge=true \
    --jq '"auto-merge: \(.allow_auto_merge), delete branch on merge: \(.delete_branch_on_merge)"'
fi
