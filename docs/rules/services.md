# 服務與部署

適用：啟停服務、部署、Cloudflare 外網、操作程序。細節搜尋 `docs/rules_detail.md`「服務與部署」。

## 主機上的其他專案

- 主機同時跑其他專案（VectorDB、AutoLayout、YtSummary、其他 `cloudflared`）；只操作核對過的本專案程序（D-024）。
- 操作前核對 PID、命令列（要有本專案 `.venv\Scripts\quant-*.exe` 的完整路徑）、port（5000、8000）；別的專案用同一個 `python.exe`，只看執行檔分不出來。
- 無法確認身分時先蒐集證據，不要停止程序。
- 動到共用的服務（DBQdrant、Home、cloudflared）前先看會不會影響其他專案（D-024）。
- AI API 平台（`C:\Dev\AiApiPlatform`）只改本專案自己的 `.env`，不改平台的設定或別名（D-052）。
- 平台沒在跑時照「沒有呼叫模型」記錄，不改連供應商（D-052）。
- 專案在 `C:\Dev\StockResearch`（D-024）。

## 啟停與部署

- 啟停一律用 `scripts\stop-services.ps1`、`scripts\start-services.ps1`，不直接結束程序。
- 部署程式變更一律用 `scripts\deploy.ps1`；不在服務執行中直接 `pip install`。
- 13:30–14:40 不部署；worker 有登錄的工作在跑時也不部署，先看研究頁「執行中的程式」（D-031）。
- 部署會安裝整個工作區，包含別的對話還沒 commit 的檔案：部署前看 `git status`，告訴正在改的對話。
- 部署後確認：`/research` 回 200、`instance\worker.stderr.log` 沒有新的錯誤、排程工作有照常跑。
- 更新或重開後第一次點頁面就要是讀好的資料，不是現算（D-061）。
- 監督程序 `scripts/run_local_services.ps1` 同時只允許一個。
- 不用 LINE 通知，也不請使用者設定；失敗通知只寄信箱，沒設定就寫在網站上（D-069）。

## 外網與驗收

- 外網經本專案專屬的 Cloudflare Tunnel，登入用 Home SSO，只允許擁有者；沒登入的請求被拒（D-005）。
- 每輪交付在本機 `http://127.0.0.1:5000` 用瀏覽器驗收，再跑 `scripts\check-public.ps1` 確認外網（D-042）。
- 不為了驗收請使用者登入；不代替使用者輸入 Google 帳號或密碼（D-042）。
