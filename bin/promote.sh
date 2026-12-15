#!/usr/bin/env bash
# promote.sh <verified commit>: move this version on $BASE into ${PROD}. For people only, not agents.
set -euo pipefail
BASE=${BASE:-beta}; PROD=${PROD:-main}
git fetch -q origin "$PROD" "$BASE"
SHA=$(git rev-parse --verify "${1:?verified commit required}^{commit}")
git merge-base --is-ancestor "$SHA" "origin/$BASE" || { echo "$SHA is not on $BASE"; exit 1; }
if git merge-base --is-ancestor "$SHA" "origin/$PROD"; then echo "This version is already in $PROD"; exit 0; fi

echo "Changes going into $PROD:"
git log --first-parent --format='  %h %s' "origin/$PROD..$SHA"
read -rp "Promote? (y/N) " ok || true
[ "${ok:-}" = y ] || { echo "Not promoted"; exit 1; }

B=promote/${SHA:0:7}
git push -q origin "$SHA:refs/heads/$B"
if [ "$(gh pr list --head "$B" --base "$PROD" --state open --json number --jq length)" = 0 ]; then
  gh pr create --base "$PROD" --head "$B" --title "Promote $BASE ${SHA:0:7} to $PROD" --body "Verified on $BASE at $SHA."
fi
# This commit was already tested on $BASE, so the PR is often mergeable as soon as it opens. GitHub then refuses auto-merge, so merge directly.
# A direct merge still has to pass the ruleset; it doesn't bypass any check.
if gh pr merge "$B" --auto --merge --match-head-commit "$SHA" 2>/dev/null; then
  echo "Will merge into $PROD once CI passes"
else
  gh pr merge "$B" --merge --match-head-commit "$SHA"
  echo "Merged into $PROD"
fi
