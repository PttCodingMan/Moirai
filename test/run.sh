#!/usr/bin/env bash
# 用假的 gh 和本機 git repo 測 bin/ 的腳本，不會連到 GitHub。需要 git、jq、python3。
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir "$T/bin"; ln -s "$ROOT/test/fake-gh" "$T/bin/gh"
export PATH="$T/bin:$PATH" FAKE=$T EVERY=0 GRACE_MIN=0 GIT_CONFIG_GLOBAL=/dev/null
# Windows 上的 Python 預設用系統編碼讀寫，假的 gh 碰到中文會出錯
export PYTHONUTF8=1
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
fail=0
state() { echo "$1" > "$T/state.json"; : > "$T/log"; }
check() { # 說明 預期結束碼 輸出要有的字 指令...
  local name=$1 want=$2 text=$3 out code; shift 3
  out=$("$@" 2>&1); code=$?
  if [ "$code" = "$want" ] && grep -qF -- "$text" <<<"$out"; then echo "ok    $name"
  else echo "FAIL  ${name} (exit ${code}, expected ${want})"; echo "$out" | sed 's/^/      /'; fail=1; fi
}
logged() { if grep -qF -- "$2" "$T/log"; then echo "ok    $1"; else echo "FAIL  $1"; sed 's/^/      /' "$T/log"; fail=1; fi; }
notlogged() { if grep -qF -- "$2" "$T/log"; then echo "FAIL  $1"; sed 's/^/      /' "$T/log"; fail=1; else echo "ok    $1"; fi; }
ago() { jq -nr --argjson h "$1" 'now - $h * 3600 | todate'; }   # 幾小時前的 updated_at
called() { # 說明 預期次數 呼叫裡的字
  local n; n=$(grep -cF -- "$3" "$T/log")
  if [ "$n" = "$2" ]; then echo "ok    $1"; else echo "FAIL  ${1} (called ${n} times, expected ${2})"; fail=1; fi
}

git init -q --bare -b main "$T/o.git"; git clone -q "$T/o.git" "$T/w" 2>/dev/null; cd "$T/w" || exit 1
git switch -q -c main 2>/dev/null; git commit -q --allow-empty -m base; git push -q origin main main:beta
git switch -q -c beta; for x in A B; do git commit -q --allow-empty -m "$x"; done; git push -q origin beta
A=$(git rev-parse beta~1)

here='"head":{"repo":{"full_name":"o/r"}},"base":{"repo":{"full_name":"o/r"}}'
fork='{"number":9,"draft":false,"title":"外部的","body":"","updated_at":"2026-12-15T06:00:00Z","head":{"repo":null},"base":{"repo":{"full_name":"o/r"}}}'
two='{'"$here"',"number":7,"draft":true,"title":"搜尋","body":"Scope: search\r\nStatus: 寫測試中\r\nx","updated_at":"'"$(ago 1)"'"},{'"$here"',"number":8,"draft":false,"title":"登入","body":null,"updated_at":"'"$(ago 2)"'"}'
run() { echo "{\"conclusion\":$1,\"status\":\"${4:-completed}\",\"head_sha\":\"$2\",\"id\":${3:-1},\"created_at\":\"$(ago "${5:-0}")\"}"; }
green=$(run '"success"' g0000001 10 '' 3)
state "{\"pulls\":[],\"runs\":[$green]}";  check "start：beta 綠燈" 0 "beta: green (g000000)" "$ROOT/bin/start.sh"
state "{\"pulls\":[],\"runs\":[$(run '"failure"' r0000002 52 '' 0.5),$(run '"cancelled"' c0000001 51 '' 1),$(run '"timed_out"' r0000001 50 '' 2.5),$green]}"
check "start：beta 紅燈與紅了多久" 0 "beta: red for 2h (r000000, run 52)" "$ROOT/bin/start.sh"
state "{\"pulls\":[],\"runs\":[$(run null i0000001 11 in_progress),$green]}"
check "start：beta 還在跑就看前一次結果" 0 "beta: green (g000000), newer run in progress" "$ROOT/bin/start.sh"
state '{"pulls":[],"runs":[]}'; check "start：beta 還沒有 CI 結果" 0 "beta: no CI result yet" "$ROOT/bin/start.sh"
state '{"pulls":[]}';        check "start：查不到 beta 的 CI 就停下" 1 "" "$ROOT/bin/start.sh"
state '{"pulls":[],"runs":[]}'; check "start：沒有人在做" 0 "0 in progress" "$ROOT/bin/start.sh"
state "{\"pulls\":[$two],\"runs\":[]}";  check "start：列出範圍" 0 "[in progress] #7 搜尋 | search |" "$ROOT/bin/start.sh"
check "start：列出狀態" 0 "#7 搜尋 | search | 寫測試中 |" "$ROOT/bin/start.sh"
check "start：沒寫範圍和狀態" 0 "#8 登入 | no scope | no status |" "$ROOT/bin/start.sh"
quiet='{'"$here"',"number":10,"draft":true,"title":"停了","body":"","updated_at":"'"$(ago 3.05)"'"}'
almost='{'"$here"',"number":11,"draft":true,"title":"快停了","body":"","updated_at":"'"$(ago 2.95)"'"}'
state "{\"pulls\":[$two,$quiet,$almost],\"runs\":[]}"
check "start：停滯的 PR 不算進行中" 0 "3 in progress" "$ROOT/bin/start.sh"
check "start：標出停滯的 PR" 0 "[stalled 3h] #10 停了" "$ROOT/bin/start.sh"
check "start：不到 3 小時不算停滯" 0 "[in progress] #11 快停了" "$ROOT/bin/start.sh"
check "start：可以調整停滯的時間" 0 "4 in progress" env STALE_H=4 "$ROOT/bin/start.sh"
check "start：開著的 PR 再多也能開工" 0 "Worktree: " "$ROOT/bin/start.sh" feat/x x x
state "{\"pulls\":[$two,$fork],\"runs\":[]}"; check "start：外部 PR 不算進行中" 0 "2 in progress" "$ROOT/bin/start.sh"
check "start：標出外部 PR" 0 "[external] #9" "$ROOT/bin/start.sh"
echo x > f; git add f
check "start：開工" 0 "Worktree: " "$ROOT/bin/start.sh" feat/y "新功能" "wiki"
check "start：不動目前的工作目錄" 0 "beta" git branch --show-current
check "start：未 commit 的改動還在" 0 "A  f" git status --porcelain
git rm -qf f
check "start：在新的 worktree 開分支" 0 "feat/y" git -C "$T/w-worktrees/feat-y" branch --show-current
logged "start：開的是 draft PR" "pr create --draft --base beta --head feat/y"
logged "start：PR 說明帶初始狀態" "Status: started"
check "start：分支已推上去" 0 "feat/y" git ls-remote --heads origin feat/y
tip=$(git rev-parse origin/beta)
check "start：beta 綠燈時從最新的 commit 開" 0 "$tip" git -C "$T/w-worktrees/feat-y" rev-parse HEAD~1
redrun=$(run '"failure"' r0000002 52 '' 0.5)
state "{\"pulls\":[],\"runs\":[$redrun,$(run '"success"' "$A" 10 '' 3)]}"
check "start：beta 紅燈時從最後一次綠燈開" 0 "branching from last green ${A:0:7}" "$ROOT/bin/start.sh" feat/g g g
check "start：起點是最後一次綠燈的 commit" 0 "$A" git -C "$T/w-worktrees/feat-g" rev-parse HEAD~1
check "start：FROM_TIP 從最新的 commit 開" 0 "Worktree: " env FROM_TIP=1 "$ROOT/bin/start.sh" feat/t t t
check "start：FROM_TIP 的起點" 0 "$tip" git -C "$T/w-worktrees/feat-t" rev-parse HEAD~1
state "{\"pulls\":[],\"runs\":[$redrun]}"
check "start：找不到綠燈就從最新的 commit 開" 0 "no green run found; branching from tip" "$ROOT/bin/start.sh" feat/n n n
check "start：找不到綠燈時的起點" 0 "$tip" git -C "$T/w-worktrees/feat-n" rev-parse HEAD~1

body() { gh api "repos/{owner}/{repo}/pulls/1" --jq .body; }
body_is() { # 說明 預期的整段 PR 說明
  if [ "$(body)" = "$2" ]; then echo "ok    $1"; else echo "FAIL  $1"; body | sed 's/^/      /'; fail=1; fi
}
state '{"pull":{"number":1,"body":"Scope: search\r\nStatus: started\r\nx"}}'
check "pr-line：更新狀態" 0 "寫測試中" "$ROOT/bin/pr-line.sh" 1 Status "寫測試中"
check "pr-line：換掉舊的狀態" 0 "Status: 寫測試中" body
check "pr-line：只留一行狀態" 0 "1" bash -c "$(declare -f body); body | grep -c '^Status: '"
check "pr-line：範圍不變" 0 "Scope: search" body
check "pr-line：其他內容不變" 0 "x" bash -c "$(declare -f body); body | tail -1"
check "pr-line：更新範圍" 0 "search, wiki" "$ROOT/bin/pr-line.sh" 1 Scope "search, wiki"
check "pr-line：更新範圍時狀態不變" 0 "Status: 寫測試中" body
state '{"pull":{"number":1,"body":"Scope: search"}}'
"$ROOT/bin/pr-line.sh" 1 Status "等回覆" >/dev/null
body_is "pr-line：沒有狀態就加在最後" "$(printf 'Scope: search\nStatus: 等回覆')"
state '{"pull":{"number":1,"body":null}}'
"$ROOT/bin/pr-line.sh" 1 Status "$(printf 'a\nb')" >/dev/null
body_is "pr-line：空的說明只寫一行，換行變空格" "Status: a b"
check "pr-line：只能改 Scope 和 Status" 1 "Scope or Status" "$ROOT/bin/pr-line.sh" 1 Foo x

pr() { echo "{\"state\":\"open\",\"merged\":false,\"draft\":false,\"auto_merge\":{\"merge_method\":\"merge\"},\"mergeable_state\":\"blocked\",\"merge_commit_sha\":\"m\",\"head\":{\"sha\":\"h\"},\"created_at\":\"2026-12-15T06:00:00Z\",\"merged_at\":\"2026-12-15T06:42:00Z\"${1:-}}"; }
done_='{"merged":true,"state":"closed"}'
state "{\"pull\":$(pr ',"draft":true'),\"checks\":[]}";           check "wait：draft 照樣等" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
logged "wait：把 draft 標成 ready" "pr ready 1"
state "{\"pull\":$(pr),\"behind\":2,\"update_conflict\":true,\"checks\":[]}"; check "wait：有衝突" 5 "conflicts with beta" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr ',"mergeable_state":"dirty"'),\"checks\":[]}"
check "wait：沒落後就不信舊的衝突狀態" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"checks\":[\"failure\"],\"runs\":[]}";   check "wait：PR 紅燈" 2 "is red" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"checks\":[\"skipped\"]}";               check "wait：彙總檢查被略過算紅燈" 2 "if: always()" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr ',"auto_merge":null'),\"checks\":[]}";      check "wait：沒開 auto-merge 照樣等" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
logged "wait：幫忙開 auto-merge" "pr merge 1 --auto --merge"
noauto=$(pr ',"auto_merge":null')
state "{\"pull\":$noauto,\"checks\":[\"failure\"],\"runs\":[]}";  check "wait：沒開 auto-merge 也先報紅燈" 2 "is red" "$ROOT/bin/wait.sh" 1
notlogged "wait：紅燈不開 auto-merge" "pr merge"
state "{\"pull\":$noauto,\"checks\":[\"skipped\"]}";              check "wait：沒開 auto-merge 也先報檢查被略過" 2 "if: always()" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$noauto,\"behind\":2,\"update_conflict\":true,\"checks\":[]}"
check "wait：沒開 auto-merge 也先報衝突" 5 "conflicts with beta" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$noauto,\"behind\":2,\"checks\":[\"failure\"],\"then\":[{},$done_],\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait：落後時不看舊的紅燈" 0 "is ready to try" "$ROOT/bin/wait.sh" 1
logged "wait：更新後才開 auto-merge" "pr merge 1 --auto --merge"
state "{\"pull\":$noauto,\"checks\":[],\"merge_fails\":\"auto\",\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait：開 auto-merge 被拒就直接合併" 0 "is ready to try" "$ROOT/bin/wait.sh" 1
logged "wait：直接合併時鎖定測過的 commit" "pr merge 1 --merge --match-head-commit h"
state "{\"pull\":$noauto,\"checks\":[],\"merge_fails\":\"all\"}"
check "wait：連直接合併都失敗就報出錯" 8 "wait.sh failed" "$ROOT/bin/wait.sh" 1
state '{}';                                                      check "wait：查不到 PR 就報出錯" 8 "wait.sh failed" "$ROOT/bin/wait.sh" 1
check "wait：沒給 PR 編號" 8 "wait.sh <PR number>" "$ROOT/bin/wait.sh"
check "wait：不認得的參數" 8 "usage" "$ROOT/bin/wait.sh" 1 --bogus
# beta 的 run：new 包含這個 PR，old 不包含
Rn='{"conclusion":"failure","head_sha":"new","id":78}'; Gn='{"conclusion":"success","head_sha":"new"}'
Ro='{"conclusion":"failure","head_sha":"old77777","id":77}'; Go='{"conclusion":"success","head_sha":"old"}'
In='{"conclusion":null,"status":"in_progress","head_sha":"new"}'; Io='{"conclusion":null,"status":"in_progress","head_sha":"old"}'
redpr() { echo "{\"pull\":${2:-$(pr)},\"checks\":[\"failure\"],\"runs\":[$1]}"; }
state "$(redpr "$Go")";  check "wait：PR 紅燈、beta 綠燈算自己的" 2 "is red; fix it first" "$ROOT/bin/wait.sh" 1
state "$(redpr "$Ro")";  check "wait：PR 紅燈、beta 也紅" 9 "is red, and so is beta (old7777, run 77)" "$ROOT/bin/wait.sh" 1
state "$(redpr "$Ro" "$noauto")"; check "wait：beta 也紅時先報 9" 9 "so is beta" "$ROOT/bin/wait.sh" 1
notlogged "wait：beta 也紅時不開 auto-merge" "pr merge"
cancelled='{"conclusion":"cancelled","head_sha":"x"}'
state "$(redpr "$cancelled,$Ro")"
check "wait：判斷 beta 時略過被取消的 run" 9 "so is beta" "$ROOT/bin/wait.sh" 1
state "$(redpr "$Io,$Ro")"; check "wait：beta 還在跑就先等" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
state "$(redpr "$Io,$Go")"; check "wait：等 beta 跑完才判斷紅燈是誰的" 4 "whether beta is red too" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
state "$(redpr "$Ro" "$noauto")"
check "wait：--wait-red 等 beta 修好" 4 "beta isn't fixed yet" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1 --wait-red
notlogged "wait：--wait-red 等的時候不開 auto-merge" "pr merge"
state "$(redpr "$Go")";  check "wait：--wait-red 遇到自己的紅燈照樣報" 2 "is red; fix it first" "$ROOT/bin/wait.sh" 1 --wait-red
state "{\"pull\":$(pr),\"checks\":[\"failure\"],\"runs\":[$Ro],\"then\":[{},{\"top\":{\"behind\":1}},{\"merged\":true,\"state\":\"closed\",\"top\":{\"runs\":[$Gn,$Ro]}}]}"
check "wait：--wait-red 在 beta 修好後更新、重測、合併" 0 "is ready to try" "$ROOT/bin/wait.sh" 1 --wait-red
logged "wait：beta 修好後更新分支" "PUT /pulls/1/update-branch"
state "{\"pull\":$(pr ',"state":"closed"'),\"checks\":[]}";       check "wait：PR 被關閉" 1 "was closed" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"checks\":[]}";                          check "wait：逾時" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"behind\":2,\"checks\":[\"failure\"],\"then\":[{},$done_],\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait：落後會更新，再等到綠燈" 0 "is ready to try" "$ROOT/bin/wait.sh" 1
logged "wait：呼叫了更新分支" "PUT /pulls/1/update-branch"
state "{\"pull\":$(pr ',"mergeable_state":"dirty"'),\"behind\":2,\"checks\":[],\"then\":[{},$done_],\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait：落後但更新成功，就不信舊的衝突狀態" 0 "is ready to try" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"behind\":2,\"update_conflict\":true,\"checks\":[],\"then\":[$done_],\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait：剛好合併時的衝突錯誤不算衝突" 0 "is ready to try" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$(pr),\"behind\":2,\"update_conflict\":true,\"checks\":[],\"then\":[$done_],\"runs\":[{\"conclusion\":\"success\",\"head_sha\":\"new\"}]}"
check "wait：不印出更新分支的錯誤" 1 "" bash -c "'$ROOT/bin/wait.sh' 1 2>&1 | grep -q 'HTTP 422'"
m=$(pr ',"merged":true')
state "{\"pull\":$m,\"runs\":[{\"conclusion\":\"failure\",\"head_sha\":\"new\"}]}";  check "wait：beta 紅燈" 3 "beta is red" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[{\"conclusion\":\"startup_failure\",\"head_sha\":\"new\"}]}"
check "wait：beta 的 CI 啟動失敗算紅燈" 3 "beta is red" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[{\"conclusion\":\"neutral\",\"head_sha\":\"new\"},{\"conclusion\":\"failure\",\"head_sha\":\"new\"}]}"
check "wait：有結論的 run 不當成還在跑" 3 "beta is red" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m}";                                            check "wait：查不到 beta 的 CI 就報出錯" 8 "wait.sh failed" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[{\"conclusion\":null,\"status\":\"in_progress\",\"head_sha\":\"new\"},{\"conclusion\":\"failure\",\"head_sha\":\"new\"}]}"
check "wait：修復還在跑，先不報紅燈" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[{\"conclusion\":\"cancelled\",\"head_sha\":\"new\"}]}"
check "wait：run 被取消就繼續等" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
old='{"conclusion":"success","head_sha":"old"}'
state "{\"pull\":$m,\"runs\":[$old,$old,$old]}";                   check "wait：只改文件，沒有 CI" 0 "didn't trigger CI" "$ROOT/bin/wait.sh" 1
called "wait：遇到不含 PR 的 run 就不再往前比對" 1 "/compare/m..."
state "{\"pull\":$m,\"runs\":[$Rn,$Ro]}";  check "wait：合併前 beta 就紅了" 9 "already was before PR #1 merged" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[$Rn,$Go]}";  check "wait：合併前 beta 是綠的" 3 "beta is red" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[$Rn,{\"conclusion\":\"cancelled\",\"head_sha\":\"old\"},$Ro]}"
check "wait：合併前的 run 被取消就看更舊的" 9 "already was" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[$Rn,$Io,$Go]}"; check "wait：合併前的 run 還在跑就先等" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[$Rn,$Gn]}";  check "wait：包含 PR 的 run 綠過就能試用" 0 "is ready to try in beta new" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[$Rn,$In]}";  check "wait：包含 PR 的 run 還在跑就先等" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[$Rn,$Go]}"
check "wait：--wait-red 合併後也等 beta 修好" 4 "Timed out" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 1 --wait-red
state "{\"pull\":$m,\"runs\":[$Rn,$Ro],\"runs_then\":[[$Gn,$Rn,$Ro]]}"
check "wait：--wait-red 等到 beta 修好" 0 "is ready to try" "$ROOT/bin/wait.sh" 1 --wait-red
state "{\"pull\":$m,\"runs\":[$Ro]}";       check "wait：只改文件的 PR 合進紅燈的 beta" 9 "already was" "$ROOT/bin/wait.sh" 1
ready='"events":[{"event":"labeled","created_at":"2026-12-15T06:05:00Z"},{"event":"ready_for_review","created_at":"2026-12-15T06:10:00Z"}]'
state "{\"pull\":$m,$ready,\"commits\":[{\"parents\":[1]},{\"parents\":[1,2]},{\"parents\":[1,2]}],\"runs\":[$Gn]}"
check "wait：報出從 ready 到合併花了多久" 0 "PR #1 merged 32m after it was ready" "$ROOT/bin/wait.sh" 1
check "wait：報出分支被更新了幾次" 0 "updates from beta: 2" "$ROOT/bin/wait.sh" 1
state "{\"pull\":$m,\"runs\":[$Gn]}"
check "wait：沒當過 draft 就從開 PR 算起" 0 "PR #1 merged 42m after it was ready; updates from beta: 0" "$ROOT/bin/wait.sh" 1

# 排隊：這裡等的是 PR #5，佇列裡是其他開著的 PR
q() { # 編號 落後幾個 commit 檢查的狀態 head 是幾小時前的 [要蓋掉的欄位]
  echo "{\"number\":$1,\"isDraft\":false,\"isCrossRepository\":false,\"mergeable\":\"MERGEABLE\",\"autoMergeRequest\":{\"enabledAt\":\"x\"},\"headRef\":{\"compare\":{\"aheadBy\":$2}},\"commits\":{\"nodes\":[{\"commit\":{\"committedDate\":\"$(ago "$4")\",\"statusCheckRollup\":$3}}]}${5:-}}"
}
turn() { # 說明 佇列 預期被更新的 PR（空的代表誰都不更新）
  state "{\"pull\":$(pr),\"behind\":2,\"checks\":[],\"queue\":[$2]}"
  env WAIT_MIN=0 "$ROOT/bin/wait.sh" 5 >/dev/null 2>&1
  if [ -n "$3" ]; then logged "$1" "PUT /pulls/$3/update-branch"; else notlogged "$1" "update-branch"; fi
}
pending='{"state":"PENDING"}'
turn "wait：前面有 PR 正在測就不更新" "$(q 7 0 "$pending" 1)" ""
check "wait：等的時候說明在排隊" 4 "waiting for its turn" env WAIT_MIN=0 "$ROOT/bin/wait.sh" 5
turn "wait：前面的 PR 剛更新、CI 還沒出現也算正在測" "$(q 7 0 null 0)" ""
turn "wait：測完卻沒合併的 PR 不佔位置" "$(q 7 0 '{"state":"SUCCESS"}' 1)" 5
turn "wait：沒開 auto-merge 的 PR 不佔位置" "$(q 7 0 "$pending" 1 ',"autoMergeRequest":null')" 5
turn "wait：編號較小的 PR 也落後就先更新它" "$(q 3 2 null 1)" 3
notlogged "wait：輪到別人時不更新自己" "PUT /pulls/5/update-branch"
turn "wait：編號較大的 PR 落後不影響自己" "$(q 7 2 null 1)" 5
turn "wait：沒開 auto-merge 的 PR 不排隊" "$(q 3 2 null 1 ',"autoMergeRequest":null')" 5
turn "wait：紅燈的 PR 不排隊" "$(q 3 2 '{"state":"FAILURE"}' 1)" 5
turn "wait：有衝突的 PR 不排隊" "$(q 3 2 null 1 ',"mergeable":"CONFLICTING"')" 5
turn "wait：外部的 PR 不排隊" "$(q 3 2 null 1 ',"isCrossRepository":true')" 5

state '{}'
check "promote：沒確認就不放行" 1 "Not promoted" bash -c "echo n | '$ROOT/bin/promote.sh' $A"
check "promote：不在 beta 上" 1 "is not on beta" "$ROOT/bin/promote.sh" "$(git rev-parse origin/feat/y)"
check "promote：放行舊的一版" 0 "Will merge into main" bash -c "echo y | '$ROOT/bin/promote.sh' $A"
check "promote：只帶那一版" 0 "$A" git ls-remote origin "refs/heads/promote/${A:0:7}"
logged "promote：鎖定 commit" "--auto --merge --match-head-commit $A"
state '{"prs":[{"number":5}]}'
check "promote：重跑" 0 "Will merge into main" bash -c "echo y | '$ROOT/bin/promote.sh' $A"
notlogged "promote：已有 PR 就不重開" "pr create"
logged "promote：重跑仍設定 auto-merge" "--auto --merge --match-head-commit $A"
state '{"merge_fails":"auto"}'
check "promote：PR 一開就能合併" 0 "Merged into main" bash -c "echo y | '$ROOT/bin/promote.sh' $A"
logged "promote：改成直接合併，仍鎖定 commit" "pr merge promote/${A:0:7} --merge --match-head-commit $A"
state '{"merge_fails":"all"}'
check "promote：合併不了就報錯" 1 "clean status" bash -c "echo y | '$ROOT/bin/promote.sh' $A"
check "promote：已經在 main" 0 "already in main" "$ROOT/bin/promote.sh" origin/main
mkdir bin docs; echo x > bin/s; echo y > docs/d
git add bin/s; git commit -q -m "change a script"; git add docs/d; git commit -q -m "change the docs"; git push -q origin beta
R=$(git rev-parse HEAD); export ROOT R
listed() { echo n | RISK_PATHS=${1-} "$ROOT/bin/promote.sh" "$R"; }
check "promote：標出碰到高風險路徑的改動" 0 "change a script  [risk]" bash -c "$(declare -f listed); listed 'bin/ *.sql' | grep script"
check "promote：列出碰到的檔案" 1 "      bin/s" bash -c "$(declare -f listed); listed 'bin/ *.sql'"
check "promote：沒碰到的改動不標" 1 "" bash -c "$(declare -f listed); listed 'bin/ *.sql' | grep docs | grep -F '[risk]'"
check "promote：沒設定高風險路徑就都不標" 1 "" bash -c "$(declare -f listed); listed | grep -e '\[risk\]' -e bin/s"
echo z > "bin/my file"; git add bin; git commit -q -m "add a script"; git push -q origin beta; R=$(git rev-parse HEAD)
check "promote：檔名有空白也整行列出" 1 "      bin/my file" bash -c "$(declare -f listed); listed bin/"

# watch 讀 start.sh 的輸出；issue 的標題和內文裡的記號是它認同一個 issue 和通知過什麼的依據
red2h="$(run '"failure"' r0000002 52 '' 0.5),$(run '"timed_out"' r0000001 50 '' 2.5),$green"
fixpr='{'"$here"',"number":12,"draft":true,"title":"Fix red beta","body":"Scope: beta red at r000000 after #8\nStatus: started","updated_at":"'"$(ago 0.1)"'"}'
issue() { echo "{\"number\":20,\"title\":\"Moirai: beta needs a person\",\"body\":\"x\\n\\n<!-- moirai-watch: $1 -->\"}"; }
state "{\"pulls\":[],\"runs\":[$redrun,$green],\"issues\":[]}"
check "watch：beta 紅不到一小時不通知" 0 "Nothing to report" "$ROOT/bin/watch.sh"
notlogged "watch：沒事就不開 issue" "issue create"
state "{\"pulls\":[],\"runs\":[$red2h],\"issues\":[]}";       "$ROOT/bin/watch.sh" >/dev/null
logged "watch：beta 紅超過一小時沒人修就開 issue" "issue create --title Moirai: beta needs a person"
logged "watch：issue 寫出 beta 紅了多久" "beta: red for 2h (r000000, run 52), and no open PR is fixing it"
state "{\"pulls\":[$fixpr],\"runs\":[$red2h],\"issues\":[]}"; "$ROOT/bin/watch.sh" >/dev/null
notlogged "watch：已經有修復的 PR 就不通知" "issue create"
notfix='{'"$here"',"number":13,"draft":true,"title":"搜尋 | beta red at 首頁","body":"Scope: search\nStatus: beta red at r000000, waiting","updated_at":"'"$(ago 0.1)"'"}'
state "{\"pulls\":[$notfix],\"runs\":[$red2h],\"issues\":[]}"; "$ROOT/bin/watch.sh" >/dev/null
logged "watch：標題或狀態提到 beta red at 的 PR 不算修復" "issue create"
state "{\"pulls\":[$quiet,$almost],\"runs\":[$green],\"issues\":[]}"; "$ROOT/bin/watch.sh" >/dev/null
logged "watch：有停滯的 PR 就開 issue" "issue create"
logged "watch：issue 列出停滯的 PR" "[stalled 3h] #10 停了"
notlogged "watch：沒停滯的 PR 不列" "#11"
state "{\"pulls\":[$quiet],\"runs\":[$green],\"issues\":[{\"number\":19,\"title\":\"別的 issue\",\"body\":null},$(issue '#10')]}"; "$ROOT/bin/watch.sh" >/dev/null
notlogged "watch：通知過的狀況不再開 issue" "issue create"
notlogged "watch：通知過的狀況不再留言" "issue comment"
state "{\"pulls\":[$quiet],\"runs\":[$red2h],\"issues\":[$(issue '#10')]}"; "$ROOT/bin/watch.sh" >/dev/null
logged "watch：新出現的狀況留言在同一個 issue" "issue comment 20 --body beta: red for 2h"
notlogged "watch：留言只寫新出現的狀況" "issue comment 20 --body [stalled"
notlogged "watch：已經有 issue 就不另開" "issue create"
state "{\"pulls\":[$quiet],\"runs\":[$green],\"issues\":[$(issue 'red')]}"; "$ROOT/bin/watch.sh" >/dev/null
logged "watch：解除後再發生的狀況會再通知" "issue comment 20 --body [stalled 3h] #10"
state "{\"pulls\":[],\"runs\":[$green],\"issues\":[$(issue 'red #10')]}"; "$ROOT/bin/watch.sh" >/dev/null
logged "watch：狀況都解除就關掉 issue" "issue close 20"
twin=$(issue '#10' | sed 's/"number":20/"number":21/')
state "{\"pulls\":[$quiet],\"runs\":[$green],\"issues\":[$twin,$(issue '#10')]}"; "$ROOT/bin/watch.sh" >/dev/null
logged "watch：重複的 issue 關掉後開的" "issue close 21 --comment Duplicate of #20."
notlogged "watch：重複的 issue 留最早的" "issue close 20"
logged "watch：留下的 issue 照常更新" "issue edit 20"
state "{\"pulls\":[],\"runs\":[$green],\"issues\":[$twin,$(issue '#10')]}"; "$ROOT/bin/watch.sh" >/dev/null
logged "watch：狀況解除時重複的 issue 也關掉" "issue close 21"
logged "watch：狀況解除時最早的 issue 也關掉" "issue close 20 --comment All clear."

state '{"branches":["main"],"checks":["success"]}';        check "setup：缺分支" 1 "No beta branch" "$ROOT/bin/setup.sh"
state '{"branches":["main","beta"],"checks":[]}';          check "setup：檢查不存在" 1 "has the tests-passed check" "$ROOT/bin/setup.sh"
state '{"branches":["main","beta"],"checks":["success"],"rulesets":["moirai-base"]}'
check "setup：重複執行" 0 "moirai-base already exists" "$ROOT/bin/setup.sh"
logged "setup：補上缺的" "POST /rulesets moirai-prod"
logged "setup：開啟合併後自動刪除分支" "delete_branch_on_merge=true"
state '{"branches":["main","beta"],"checks":["success"]}'
check "setup：dry-run 列出要改的 repo 設定" 0 "delete_branch_on_merge=true" "$ROOT/bin/setup.sh" --dry-run
notlogged "setup：dry-run 不改 repo 設定" "PATCH"
[ "$fail" = 0 ] && echo "all passed"; exit "$fail"
