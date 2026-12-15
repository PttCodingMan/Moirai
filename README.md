# Moirai

多個 agent 在同一個 repo 做不同題目時，怎麼整合、測試和放行的一套流程。

- agent 不用等人，也不用互相等。
- 每個改動都和已經進去的東西一起測過，才會進 `beta`。
- 進 `main` 的，是人驗收過的那一版。

靠的是 GitHub 本身的功能加上四支小腳本，不用架伺服器。

## 模型

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/model-dark.svg">
    <img src="docs/model-light.svg" width="512" alt="Moirai 流程：agent 先開 draft PR 再開發，完成後更新到最新 beta、通過 CI 自動合併，最後由人驗收並放行到 main">
  </picture>
</p>

名字來自希臘神話的命運三女神，三個階段各對應一位：

| 階段 | 神話 | 在這裡 |
|---|---|---|
| **Clotho** | 紡出每一條線 | 每個 agent 先開 draft PR 再開發。PR 就是名額，也是範圍說明 |
| **Lachesis** | 量每一條線 | PR 更新到最新的 `beta`，測過才自動合併，一次進一個 |
| **Atropos** | 剪斷，不能反悔 | 人試用選定的一版，通過才放進 `main` |

## 需要什麼

- [GitHub CLI](https://cli.github.com/)（`gh`），已登入
- 一條整合分支，預設叫 `beta`。還沒有的話：`git push origin main:beta`
- GitHub Actions 的 CI，要在這些時候執行：
  - PR 到 `beta` 和 `main`
  - push 到 `beta`
- 一個彙總結果的檢查，預設叫 `tests-passed`。所有測試通過它才通過，而且每個 PR 都要回報，只改文件的 PR 也一樣

> [!IMPORTANT]
> 分支保護用的是 GitHub ruleset。public repo 免費可用，**private repo 需要 GitHub Pro 以上**。沒有它，紅燈也能合併，整套流程就只剩約定。

## 安裝

1. 把 `bin/` 的腳本複製到你的 repo 的 `scripts/`。
2. 把 [`rules.md`](rules.md) 的內容貼進 repo 的 `CLAUDE.md` 或 `AGENTS.md`。
3. 在 repo 裡執行一次設定。先看它要做什麼，再真的套用：

   ```bash
   scripts/setup.sh --dry-run
   scripts/setup.sh
   ```

`setup.sh` 會保護 `beta` 和 `main`，並開啟 auto-merge。套用後**所有人**都不能直接 push 這兩條分支，包括你自己。

要復原，到 repo 的 Settings → Rules → Rulesets 刪掉 `moirai-base` 和 `moirai-prod`。

## 使用

### agent

```bash
scripts/start.sh                                     # 看誰正在做什麼
scripts/start.sh feat/search "搜尋頁改版" "search"     # 開工，建立 draft PR

# ……開發、測試、push……

gh pr ready && gh pr merge --auto --merge            # 完成，排隊合併
scripts/wait.sh 123                                  # 等到能試用為止
```

`wait.sh` 會在 PR 落後時自動更新分支，因為 auto-merge 不會做這件事。它用結束碼說明結果：

| 結束碼 | 意思 | 接下來 |
|---|---|---|
| 0 | 已進 `beta`，可以試用 | 通知派工的人 |
| 1 | PR 被關閉 | 通知派工的人 |
| 2 | PR 紅燈 | 修好，再等一次 |
| 3 | `beta` 紅燈 | 重跑失敗的 job，仍失敗就修或 revert |
| 4 | 逾時 | 通知派工的人 |
| 5 | 有衝突 | 合併 `origin/beta`、解決、重測 |
| 6 | 還是 draft | 執行 `gh pr ready` |

想在手機收到通知，可以接上 [ntfy](https://ntfy.sh/) 這類服務。知道主題名稱的人都看得到內容，名稱要夠隨機：

```bash
scripts/wait.sh 123 && curl -d "搜尋頁可以驗收了" ntfy.sh/<很長的隨機名稱>
```

### 人

試用 `beta` 的某一版，通過後放行那個 commit：

```bash
scripts/promote.sh <commit>
```

驗收期間新進 `beta` 的改動不會跟著進去。`beta` 是整包放行的，不能只挑其中幾項，所以有一項不過，就等它修好或 revert，再驗新的一版。

## 設定

用環境變數調整：

| 變數 | 預設 | 用途 |
|---|---|---|
| `BASE` | `beta` | 整合分支 |
| `PROD` | `main` | 正式分支 |
| `MAX` | `3` | 最多同時開著幾個 PR |
| `CHECK` | `tests-passed` | 必須通過的檢查 |
| `WORKFLOW` | `ci.yml` | `wait.sh` 看哪個 workflow 判斷 `beta` 的狀態 |
| `WAIT_MIN` | `90` | `wait.sh` 最多等幾分鐘 |

## 為什麼這樣設計

**先開 PR 再寫程式。** 開著的 PR 數量就是同時進行的工作數，標題和範圍就是誰在做什麼，不用另外維護名額或看板。

**`beta` 要求 PR 是最新的，`main` 不要求。** 兩個 PR 各自綠燈，合起來可能是壞的，所以進 `beta` 前要更新再測。`main` 有 `beta` 沒有的 merge commit，要求更新會改掉你驗收過的 commit。

**`beta` 到 `main` 只用 merge commit。** squash 會讓兩條分支分岔，下一次放行就會衝突。

**不自己做 merge queue。** GitHub 的 auto-merge 加上「必須是最新的」，效果就是一次進一個。代價是 `beta` 一前進，其他 PR 就要重測。

## 做不到的事

- **擋不住用你帳號的 agent 動 `main`。** GitHub 只看帳號。要真的擋住，得給 agent 獨立的帳號或 GitHub App。
- **抓不到沒有測試的問題。** 其他 agent 弄壞你的功能時，只有測試會發現，所以每個功能都要附測試。
- **名額不是嚴格的。** 兩個 agent 同時開工，可能超出一個。從 fork 來的外部 PR 會列出來，但不佔名額。
- **資料庫 migration 這類連號的檔案會搶號。** 這種題目一次只派一個。

## 狀態

剛開始。腳本用假的 `gh` 和本機 git repo 測過，查詢的部分也對真實的 public repo 試過。建立 ruleset、開 PR、自動合併和放行，**還沒有在真的 repo 上完整跑過**，也還沒在 macOS 內建的 bash 3.2 上試過。

```bash
test/run.sh      # 需要 git、jq、python3，不會連到 GitHub
```
