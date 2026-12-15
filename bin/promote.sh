#!/usr/bin/env bash
# promote.sh <驗收過的 commit>：把 $BASE 上的這一版放進 ${PROD}。只給人執行，不給 agent。
set -euo pipefail
BASE=${BASE:-beta}; PROD=${PROD:-main}
git fetch -q origin "$PROD" "$BASE"
SHA=$(git rev-parse --verify "${1:?請給驗收過的 commit}^{commit}")
git merge-base --is-ancestor "$SHA" "origin/$BASE" || { echo "$SHA 不在 $BASE 上"; exit 1; }
if git merge-base --is-ancestor "$SHA" "origin/$PROD"; then echo "這一版已經在 $PROD"; exit 0; fi

echo "會放進 $PROD 的改動："
git log --first-parent --format='  %h %s' "origin/$PROD..$SHA"
read -rp "確定放行？(y/N) " ok || true
[ "${ok:-}" = y ] || { echo "沒有放行"; exit 1; }

B=promote/${SHA:0:7}
git push -q origin "$SHA:refs/heads/$B"
if [ "$(gh pr list --head "$B" --base "$PROD" --state open --json number --jq length)" = 0 ]; then
  gh pr create --base "$PROD" --head "$B" --title "Promote $BASE ${SHA:0:7} to $PROD" --body "Verified on $BASE at $SHA."
fi
gh pr merge "$B" --auto --merge --match-head-commit "$SHA"
echo "CI 通過後會自動進 $PROD"
