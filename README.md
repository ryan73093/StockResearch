# 交易研究分析平台（StockResearch）

單人使用的台股研究平台：用同樣的現金流（30 萬＋每月 1 萬）找出不輸「全部買 0050」的個股策略，每個交易日 13:50 前給盤後零股的買賣建議。真實下單永久關閉，平台只做研究與建議。

## 文件

| 文件 | 用途 |
|---|---|
| [`AGENTS.md`](AGENTS.md) | AI 開發代理人的入口：硬規則與「做什麼讀哪份」 |
| [`docs/rules/`](docs/rules/) | 依工作類型分的規則（一條一句） |
| [`docs/decisions.md`](docs/decisions.md) | 使用者的每一個決定（原話、日期、原因） |
| [`REQUIREMENTS.md`](REQUIREMENTS.md) | 需求 |
| [`docs/trading_rules.md`](docs/trading_rules.md) | 交易規則；T0、截止日、可以上線的定義 |
| [`docs/development_handoff.md`](docs/development_handoff.md) | 現在在做什麼、等使用者決定什麼、下一步 |
| [`docs/development_roadmap.md`](docs/development_roadmap.md) | 階段、工作包、日期表 |
| [`docs/system_architecture.md`](docs/system_architecture.md) | 架構與流程圖 |
| [`docs/research/`](docs/research/) | 研究的現行結論、判定準則、結果紀錄 |
| [`docs/user-guide.md`](docs/user-guide.md) | 給使用者的操作說明 |
| [`DEVELOPMENT_HISTORY.md`](DEVELOPMENT_HISTORY.md) | 每輪交付與證據 |
| [`docs/archive/`](docs/archive/) | 停用的舊文件，不是現行規則 |

## 常用指令

在專案根目錄用 PowerShell 執行。

| 要做什麼 | 指令 |
|---|---|
| 看現在的狀態（資料日期、在跑的流程、紅燈） | `$env:PYTHONPATH="src"; python -m quant_platform.research status` |
| 更新網站的程式 | `scripts\deploy.ps1` |
| 啟動、停止服務 | `scripts\start-services.ps1`、`scripts\stop-services.ps1` |
| 啟動、停止研究流程 | `scripts\start-research.ps1 -Name <流程>`、`scripts\stop-research.ps1 -Name <流程> -Reason <原因>` |
| 跑測試 | `scriptsun-tests.ps1` |
| 確認外網 | `scripts\check-public.ps1` |

網站在本機 `http://127.0.0.1:5000`；外網經 Cloudflare Tunnel，用 Home 統一登入。資料庫是 SQLite（`instance/quant_platform.db`），研究資料是 Parquet（`instance/research`）。
