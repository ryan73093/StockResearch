# 研究：判定準則

本檔寫研究怎麼比、怎麼判。現在成立的結論在 `docs/research/conclusions.md`；每個研究的判定與結果（只增）在 `docs/research/results.md`；T0、截止日、可以上線的定義只在 `docs/trading_rules.md` §7；要照做的規則在 `docs/rules/research.md`。2026-12-10 以前的全文（舊設計的關卡、10 月的資料盤點）在 `docs/archive/research-criteria-2026-12-10.md`。

## 1. 研究要回答的問題

同樣的現金流（啟動資金 30 萬、每月 5 日 1 萬，獲利再投入）、同樣的成本、同樣的盤後零股成交假設下，有沒有 100% 個股的規則能長期不輸「全部買 0050」？

- 規則事先寫成設定，不能指名個股；AI 是研究員，不是交易員；真實下單永久關閉。
- 0050 只當比較基準，不放進策略。
- 不要只差一點參數的相似策略：先找出哪些因子強、哪些弱，再組出彼此不同的策略。

## 2. 每一步是哪個程式

流程圖看[系統架構](../system_architecture.md)圖 4；這裡只列每一步的程式。

| 步驟 | 程式 |
|---|---|
| 抓資料、整理成研究資料 | `research/history/__main__.py` 與同資料夾的各來源 |
| 因子強弱、新穎性、事件研究 | `research/factors.py`；有沒有偷看用 `research/leakcheck.py` |
| 規則的設定與回測引擎 | `research/daily.py`（`DailyRule`、`simulate_daily`） |
| 機器學習與深度學習的分數 | `research/model.py`、`research/model_deep2.py` |
| 大搜尋 | `research/scan.py`、`research/scan_full.py` |
| 試驗登錄與多重檢定 | `research/registry.py`、`research/significance.py` |
| 每月滾動的名單 | `research/rolling.py` |
| 前向帳戶與串接紀錄 | `research/stock_forward.py` |
| 今天的盤後單 | `research/after_close.py` |
| 選手池、分級與排序 | `research/pool.py` |
| 核准 T0、接進計畫 | `research/approvals.py`、`research/plan_rules.py` |
| AI 研究員（每週最多 2 個規則） | `research/agent/daily_researcher.py` |

2026-10-04 以前的 ETF 規則與它的晉級流程（`research/spec.py`、`research/engine.py`、`research/promotion.py`、`research/forward.py`）已停用，程式留著、不拿來做新研究。

## 3. 資料

每種資料現在到哪一天看系統頁「資料品質」與 `python -m quant_platform.research status`；每批資料的時點規則在[需求 §6](../REQUIREMENTS.md)。

| 資料 | 來源 | 位置（`instance/research` 底下） |
|---|---|---|
| 上市、上櫃個股與 ETF 日線（含後來下市的） | 證交所、櫃買每日收盤行情 | `history/stocks`、`history/daily` |
| 除權息、分割、減資 | 證交所、櫃買 | `history/actions.json`、`history/raw` |
| 交易所的漲跌停價 | 證交所、櫃買 | `history/limits` |
| 盤後零股成交分布 | 證交所 | `history/odd_lot.json` |
| 籌碼、借券、注意與處置、月營收；集保；財報 | 證交所、櫃買、集保、開放資料 | `history/chips`；`history/tdcc`；`history/fundamentals` |
| FinMind 付費資料（分點、融資維持率等） | FinMind；方案 2026-11-21 到期，資料停在 11/20 | `history/paid`、`history/branches` |
| 美國市場與景氣資料 | 公開來源，每天早上更新 | 看系統頁「資料品質」 |
| 新聞 | 只能從開始收集那天起前向觀察，不能回測 | — |

資料規則：研究用資料只讀；會事後修訂的資料留版本、只追加；資料修正後重跑，舊紀錄保留。

## 4. 比較方式

- 基準：同樣的現金流全部買 0050；滾動視窗也一樣，每個起點放 30 萬、之後每月 1 萬。
- 超額＝（規則期末資產 − 基準期末資產）÷ 投入金額。
- 門檻看 2020-10 起的帳戶與 2020-11 以後每個月開始的 3 年、1 年視窗（勝率＝超額大於 0 的視窗比例，另看中位與最差）；2015-06 起只列出來參考。
- 視窗結束日與截止日，策略和 0050 都當天全部賣掉、扣完費稅與滑價後比；已實現另列。
- 最大回撤以單位淨值算（排除新資金的影響）。
- 費用、稅、滑價、成交方式、漲跌停、選股資格：[交易需知](trading_rules.md)。

## 5. 規則怎麼寫、怎麼試

- 規則用 `research/daily.py` 的設定寫：每個交易日收盤後把合格股票依訊號排名、決定買賣；每個設定的意思在[交易需知](trading_rules.md) §6。
- 因子強弱分析（`research/factors.py`）：每週排名一次、看之後 20 個交易日，分期間報告；這是描述，不登錄為試驗。
- 每個規則都記錄交易量：費稅佔投入、每年周轉率、每月下單筆數。
- 大搜尋分兩階段：第一階段快篩（門檻是 2020-10 以後贏 0050），過初篩的用現行引擎完整重跑；報告用重跑的數字。
- 每個不同的規則都登錄為一次試驗，計入多重檢定；同一規則在新資料版本重跑只算一次。
- 新規則三種持有方式都比；過門檻、本身沒有大盤濾網或減碼的規則自動補評「加權指數跌破 200 日均線減碼一半」的版本，兩個版本都是試驗。
- 判定在跑之前寫進結果紀錄；不論成敗都寫結果。

## 6. 關卡

正式條文在[需求 §7](../REQUIREMENTS.md)，分級與 T0 的定義在[交易需知](trading_rules.md) §7。

```mermaid
flowchart TD
  A[登錄為候選試驗<br/>每個不同設定都計入多重檢定] --> B{2020-10 起<br/>贏同樣現金流買 0050}
  B -- 否 --> T3[T3]
  B -- 是 --> C{2020-11 以後<br/>3 年視窗勝率 ≥ 60% 且中位 > 0<br/>1 年視窗勝率 ≥ 50%}
  C -- 否 --> T2[T2]
  C -- 是 --> D{最大回撤比 0050 深幾點}
  D -- 超過 15 點 --> T1[T1]
  D -- 5～15 點 --> R[T0 候選（高風險）]
  D -- 5 點以內 --> G[T0 候選]
  R --> M[每月名單：截止日以前的資料重評]
  G --> M
  T1 --> M
  M --> F[前向帳戶從截止日隔天起<br/>每天用真實行情記錄]
  F --> K{串接滾動前向紀錄<br/>滿 60 個交易日<br/>兩種錢都不輸 0050、對帳正常}
  K -- 是 --> T0[T0：使用者核准後<br/>才可接進今日建議]
```

- 每個不同的規則都登錄為一次試驗；報告揭露試驗過的不同設定數。
- 回測的期間都已經被大量規則看過，最後的考驗是每月滾動的前向。
- 每月名單怎麼挑、T0 怎麼判（回測加前向的綜合分數、兩種錢）照交易需知 §7，不在這裡另寫。

## 7. 紀錄在哪裡

- 研究知識庫：網站「研究 › 知識庫」（`/research/knowledge`），指令 `python -m quant_platform.research knowledge --ask "問題"`；AI 只根據紀錄回答、每句附出處。
- 每一個試過的規則與它的狀態：網站「研究 › 研究選手池」（`/research/pool`，機器可讀版 `/research/pool.json`）。
- 試驗登錄：`instance/research/trials.jsonl`（只追加、雜湊串鏈）。
- 報告與統計：`instance/research/reports`、`instance/research/stats`。
- 前向紀錄：`instance/research/forward`。
- 執行中的程式：`instance/research/jobs`（網站「執行中的程式」），輸出在 `instance/research/logs`。
- 流程名稱寫在它的結果旁邊（結果紀錄裡用反引號）；找某個流程的結果就搜尋流程名稱。
