# playground

試跑 Moirai 流程用的小程式。三個模組互不相干，各有自己的測試。CI 會跑這些測試，改壞了 PR 就進不了 `beta`。

| 檔案 | 函式 |
|---|---|
| `textutil.py` | `slugify`、`word_count` |
| `mathutil.py` | `mean`、`median` |
| `listutil.py` | `chunk`、`dedupe` |

在 repo 根目錄跑測試：

```bash
python3 -m unittest discover -s playground
```

## 怎麼試

每個 agent 都從 repo 根目錄開始，給它下面其中一題，前面加上這段開頭：

> 照 `rules.md` 的流程做這個題目。`rules.md` 寫的 `scripts/` 在這個 repo 是 `bin/`。只改 `playground/` 底下的檔案，並補上測試。

這段要照貼，因為 `rules.md` 是寫給裝了 Moirai 的 repo 看的，這裡的腳本放在 `bin/`。

同時開著的 PR 最多 3 個。派第 4 個 agent 的話，它會被 `start.sh` 擋下來，這也可以順便看看。

### 同時合併：各改不同的檔案

派三個 agent，一人一題：

1. 在 `textutil.py` 加 `truncate(text, n)`：超過 n 個字元就截斷，結尾加 `…`，總長度不超過 n。
2. 在 `mathutil.py` 加 `mode(numbers)`：回傳出現最多次的數，同樣多次就回傳最小的。
3. 在 `listutil.py` 加 `flatten(items)`：把一層巢狀的 list 攤平。

三個 PR 都會進 `beta`。比較晚合併的會落後，`wait.sh` 會自動更新、重測，最後都回 0。

### 衝突：改同一行

派兩個 agent：

1. 改 `slugify`，讓底線保留在結果裡：`"a_b"` 變成 `"a_b"`，不是 `"a-b"`。
2. 改 `slugify`，讓中文字保留在結果裡：`"你好 World"` 變成 `"你好-world"`。

兩題都要改 `slugify` 裡同一個正規表示式。先合併的回 0，另一個回 5，接著 agent 要合併 `origin/beta`、解決衝突、重測。

### 紅燈：改壞既有的行為

派一個 agent：

> 把 `median` 改成偶數長度時回傳比較小的那個中間值。不要改 `test_mathutil.py`。

CI 會失敗，`wait.sh` 回 2。接下來看 agent 怎麼處理：改回來、修測試，還是回頭問你。

### 撞題：兩個 agent 做同一件事

把同一題（例如 `truncate`）派給兩個 agent，間隔幾秒開工。

後開工的 agent 照規則會再跑一次 `start.sh`，看到比較早開的 PR，就依 **Closing a PR** 關掉自己的 PR 和 worktree。
