#!/usr/bin/env bash
# promote.sh <驗收過的 commit>：把 $BASE 上的這一版放進 ${PROD}。只給人執行，不給 agent。
set -euo pipefail
BASE=${BASE:-beta}; PROD=${PROD:-main}
git fetch -q origin "$PROD" "$BASE"
SHA=$(git rev-parse --verify "${1:?verified commit required}^{commit}")
git merge-base --is-ancestor "$SHA" "origin/$BASE" || { echo "$SHA is not on $BASE"; exit 1; }
if git merge-base --is-ancestor "$SHA" "origin/$PROD"; then echo "This version is already in $PROD"; exit 0; fi

echo "Changes going into $PROD:"
# 有設 RISK_PATHS 才逐筆查檔案；關閉 glob 展開，讓 git 自己比對 pathspec。
# 標題用 %s 傳進 printf，避免被當成格式字串。
for c in $(git log --first-parent --format=%H "origin/$PROD..$SHA"); do
  printf '  %s' "$(git log -1 --format='%h %s' "$c")"
  hit=
  if [ -n "${RISK_PATHS:-}" ]; then
    hit=$(set -f; git diff --name-only "$c^" "$c" -- $RISK_PATHS || true)
  fi
  if [ -n "$hit" ]; then
    printf '  [risk]\n'; sed 's/^/      /' <<<"$hit"
  else
    printf '\n'
  fi
done
read -rp "Promote? (y/N) " ok || true
[ "${ok:-}" = y ] || { echo "Not promoted"; exit 1; }

B=promote/${SHA:0:7}
git push -q origin "$SHA:refs/heads/$B"
if [ "$(gh pr list --head "$B" --base "$PROD" --state open --json number --jq length)" = 0 ]; then
  gh pr create --base "$PROD" --head "$B" --title "Promote $BASE ${SHA:0:7} to $PROD" --body "Verified on $BASE at $SHA."
fi
# 這個 commit 在 $BASE 已經測過，PR 常常一開就能合併，這時 GitHub 不讓開 auto-merge，改成直接合併。
# 直接合併一樣要過 ruleset，不會繞過檢查。
if gh pr merge "$B" --auto --merge --match-head-commit "$SHA" 2>/dev/null; then
  echo "Will merge into $PROD once CI passes"
else
  gh pr merge "$B" --merge --match-head-commit "$SHA"
  echo "Merged into $PROD"
fi
