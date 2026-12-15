#!/usr/bin/env bash
# watch.sh    給排程的 GitHub Actions 跑：$BASE 紅燈超過一小時沒人修，或有 PR 停滯，就開一個 issue 找人
#             紅了多久、停滯與否都是 start.sh 判斷的，這裡只讀它的輸出，不重算
set -euo pipefail
BASE=${BASE:-beta}
here=$(cd "$(dirname "$0")" && pwd)
title="Moirai: $BASE needs a person"

out=$("$here/start.sh")
first=$(sed -n 1p <<<"$out")

# 每個狀況一行「記號<TAB>報告」；記號寫進 issue 內文，下次才知道哪些已經通知過
found=""
nl=$'\n'; tab=$'\t'
red_re="^$BASE: red for ([0-9]+)h"
if [[ $first =~ $red_re ]] && [ "${BASH_REMATCH[1]}" -ge 1 ]; then
  # 修紅燈的 PR 範圍以「$BASE red at 」開頭（rules.md 的規定），停滯的也算，因為它仍然是有人認領了。
  # start.sh 印的那一行用「 | 」隔開欄位，標題和狀態裡也可能有同樣的字，所以直接讀 PR 內文的 Scope 行
  fixing=$(gh api "repos/{owner}/{repo}/pulls?state=open&base=$BASE&per_page=100" --jq '
    [.[] | (.body // "") | split("\n")[] | select(startswith("Scope: '"$BASE"' red at "))] | length')
  if [ "$fixing" = 0 ]; then
    found="red${tab}${first}, and no open PR is fixing it"
  fi
fi
stalled_re='^\[stalled [0-9]+h\] #([0-9]+) '
while IFS= read -r line; do
  if [[ $line =~ $stalled_re ]]; then
    found="${found:+$found$nl}#${BASH_REMATCH[1]}${tab}${line}"
  fi
done <<<"$out"

# 只找 issue，不找 PR（兩者在這個 API 裡混在一起）；內文裡只取記號那一行
issues=$(gh api --paginate "repos/{owner}/{repo}/issues?state=open&per_page=100" --jq '
  .[] | select(has("pull_request") | not) | select(.title == "'"$title"'") |
  "\(.number)\t\((.body // "") | split("\n") | map(rtrimstr("\r") | select(startswith("<!-- moirai-watch: "))) | .[0] // "")"' | sort -n)
existing=$(sed -n 1p <<<"$issues")
num=${existing%%"$tab"*}
# 剛開的 issue 要過一下才會出現在列表裡，這段時間再跑一次就會多開一個；留最早的，其餘關掉
for dup in $(sed 1d <<<"$issues" | cut -f1); do
  gh issue close "$dup" --comment "Duplicate of #$num."
done
old=""
if [ -n "$existing" ]; then
  old=${existing#*"$tab"}; old=${old#"<!-- moirai-watch: "}; old=${old%" -->"}
fi

if [ -z "$found" ]; then
  if [ -z "$num" ]; then echo "Nothing to report"; exit 0; fi
  gh issue close "$num" --comment "All clear."
  exit 0
fi

keys=""; lines=""; fresh=""
while IFS="$tab" read -r key text; do
  keys="${keys:+$keys }$key"; lines="${lines:+$lines$nl}$text"
  case " $old " in *" $key "*) ;; *) fresh="${fresh:+$fresh$nl}$text" ;; esac
done <<<"$found"
body="$lines$nl$nl<!-- moirai-watch: $keys -->"

if [ -z "$num" ]; then
  gh issue create --title "$title" --body "$body"
else
  # 改內文不會通知任何人，只是讓小時數保持最新；有新的狀況才留言，人才會收到信
  gh issue edit "$num" --body "$body"
  [ -z "$fresh" ] || gh issue comment "$num" --body "$fresh"
fi
