# 交易研究分析平台 — 系統架構

本檔只寫現在的架構、每日流程與部署；一條一兩句。需求在根目錄 [`REQUIREMENTS.md`](../REQUIREMENTS.md)，還沒做完的在[開發路線圖](development_roadmap.md)，每個程式做什麼寫在它自己的檔頭。

## 產品目標

單人使用的台股交易研究分析平台，兩條主線：

1. **每日建議**：使用者建立投資計畫（每月投入、薪資日、策略、券商），每個交易日收盤後產生委託單或「不需操作」，使用者自己在券商下單、回報成交；持續和「相同現金流全部買 0050」比較。
2. **研究**：找不輸 0050 的 100% 個股規則，分級 T0～T3，每月滾動、前向觀察；AI 只當研究員，不當交易員。

兩條主線的接法：規則成為 T0 → 使用者在 T0 判定清單核准 → 計畫頁選它 → 今日頁照它列委託（圖 6；還沒做完的在路線圖 S10）。真實下單永久關閉。

## 架構決策

| 決策 | 理由 |
|---|---|
| 單人使用；外網登入用 Home 統一登入（`docs/home_sso.md`），Cloudflare Access 是回復方案 | 不必自建登入與使用者隔離 |
| 網站是 Flask + Jinja + HTML，一套頁面三種版面（電腦、iPad、手機），只加少量原生 JS | 使用者指定；單人工具不需要前端框架 |
| 應用資料放 SQLite；行情、籌碼、預測、試驗結果放 `instance/research` 的 Parquet | 研究資料大又常重寫，放資料庫會拖慢每日流程 |
| 台股日線只有研究資料那一份，今日建議、持倉、研究都讀它（`research/prices.py`） | 研究與每日建議看到同一個收盤價 |
| 回測、前向模擬與每日建議共用同一個成交模型 | 避免回測與實際執行的假設不同 |
| AI 是研究員，不是交易員；每日建議只執行內建基準與使用者核准的規則 | 語言模型讀過歷史，不能誠實回測；規則可以機械重現 |
| 真實下單永久關閉，由使用者在券商下單、回報成交 | 安全邊界；不需保存券商憑證 |
| 交易日用官方休市日曆判斷，臨時休市人工補登 | 休市日不誤報缺資料 |
| 模型逐年滾動訓練，分數當成因子給規則用；輸入含模型檔雜湊 | 可重現、不偷看未來；模型更新會成為新的試驗 |
| 試驗的資料指紋只涵蓋期間結束日以前的資料 | 每天新增行情不會變成新試驗；歷史資料被修正時舊結果退出排行 |
| 長時間研究程式脫離 worker 與助理的工作階段（`scripts/start-research.ps1`） | 部署與重開助理不會打斷它 |
| 重的頁面由背景程序先算好，網頁只讀檔（`dashboard/warm.py`） | 開頁要在 3 秒內 |
| 語言模型費用一個每月總上限，各用途另有分額 | 一個用途不會吃光另一個 |
| 只有失敗才通知，同一個失敗只寄一次 | 今天的委託看首頁 |

## 圖 1：現況架構總覽

```mermaid
flowchart TB
    subgraph SRC["① 資料來源"]
      direction LR
      TWSE["證交所／櫃買官方<br/>收盤 MI_INDEX、全市場日行情、盤後零股 TWT53U、<br/>籌碼日報、月營收、除權息、休市日曆"]
      FINMIND["FinMind<br/>籌碼與財報歷史、新聞；付費資料只到 2026-11-20"]
      TDCC["集保、開放資料<br/>股東人數分級、月營收"]
      YAHOO["Yahoo Finance<br/>美股、長歷史核對"]
      PUBLIC["其他公開資料<br/>聯準會統計、公開資訊觀測站、SEC、央行、財經新聞 RSS"]
    end

    subgraph DATA["② 研究資料（instance/research/history，Parquet＋原始快取）"]
      direction LR
      PRICES["上市／上櫃個股與 ETF 日線<br/>（含下市、除權息）"]
      CHIPS["籌碼：外資、法人、融資券、本益比、月營收"]
      FUND["財報：單季損益、資產負債（法定期限隔天才能用）"]
      NEWS["新聞（10/05 起每天）"]
    end

    subgraph RES["③ 研究層（新設計，research/）"]
      direction LR
      FACT["因子＋模型分數（樹模型、深度學習）<br/>daily.py、factors.py、model.py"] --> RULES["每天決策規則回測<br/>啟動資金 30 萬＋每月 1 萬，對 0050"]
      RULES --> REG["試驗登錄 trials.jsonl<br/>資料版本、規則雜湊、模型雜湊"]
      REG --> TIER["分級 T0～T3、DSR／PBO<br/>選手池 pool.py"]
      TIER --> FWD["每月名單與前向觀察<br/>rolling.py、stock_forward.py，每天 15:30"]
      FWD --> T0N["T0 判定清單 pool.py、progress.py<br/>你核准 approvals.py"]
      T0N -.-> HEALTH["策略健檢 scripts/adoption-check.py<br/>帳戶逐筆核對，health-control.py 重播與抽樣，health-study.py 拆時段與持股交集，版本只追加"]
      HEALTH -.-> MIX["health-focus.py 核對減碼對照，health-mix.py 跨月配對<br/>health-design.py 接原日策略引擎，health-review.py 核對登錄報告"]
      MIX -.-> STYLE["health-styles.py 持有與來源組合，health-cofall.py 成員共同虧損<br/>health-trend.py 核帳，health-fills.py 重播，health-tail.py 查期末行情與壓力"]
      HEALTH -.-> ATTR["health-profit.py 拆清算與賣出貢獻，health-pool.py 重播當月候選<br/>health-bias.py 同步重抽，health-search.py 對照事前排名與隔日原檔"]
      ATTR -.-> RISKTEST["health-methods.py 核對排名與快篩，health-risk.py 比較持股重疊與同跌<br/>health-stress.py 逐日核對與現金效果，health-watch.py 留存首批正數候選"]
      RISKTEST -.-> CROSSMONTH["health-cross.py 與 health-versions.py 核對月帳戶版本，health-drivers.py 拆市場與產業<br/>health-spread.py 和 health-selection.py 比較次月，health-robust.py 核對不重複配對"]
      LAB["持續研究：強化學習、學習出場、SMC、<br/>AI 代理人實驗室 agent_lab"] -.-> REG
    end

    subgraph DEC["④ 每日建議（application/）"]
      direction LR
      PLAN["投資計畫"] --> ENGINE["決策引擎<br/>內建基準與你核准的個股規則"] --> TICKET["委託單／不需操作"] --> LEDGER["帳務：實際、模擬、0050 影子帳戶"]
    end

    subgraph WEB["⑤ 介面（Flask＋Jinja）"]
      direction LR
      HOMEPG["首頁"] ~~~ LABPG["策略研究・每天的單・模型與訊號"] ~~~ MKT["市場・議題"] ~~~ ASK["問與紀錄"] ~~~ ACCT["我的帳戶：持倉、計畫"] ~~~ SYS["系統與文件"]
    end

    SRC --> DATA
    DATA --> RES
    DATA -->|唯一行情來源 prices.py| DEC
    T0N -->|你核准 → 計畫選它| PLAN
    DEC --> WEB
    RES --> WEB
    WEB --> CF["Home 統一登入＋Cloudflare Tunnel"] --> USER["使用者（電腦／iPad／手機）"]
    FILL["使用者回報成交"] --> LEDGER
```

SQLite（`instance/quant_platform.db`）只留應用資料：計畫、成交與現金、模擬帳戶、排程與資料品質紀錄、美股日線、舊研究摘要。

## 圖 2：每個交易日的時間軸（實際排程，台北時間）

```mermaid
sequenceDiagram
    autonumber
    participant M as 市場
    participant W as Worker
    participant R as 研究資料
    participant U as 使用者

    W->>W: 12:40 盤後單暖身（先算模型分數、補抓昨晚之後的處置與注意股公告）
    M->>M: 13:30 收盤
    W->>R: 13:49～14:25 每分鐘抓官方收盤（MI_INDEX），到手即停
    W->>W: 13:50 台股每日流程（研究資料模式：收盤、交易日檢查、名冊比對、原始品質）
    W->>U: 13:50 起，收盤表一到就算今天的盤後單（每個前向帳戶，14:30 前下單）
    Note over U: 13:40～14:30 盤後零股收單，14:30 集合競價
    W->>R: 14:40 新聞（前一交易日、成交值前 150 檔與前向持股）
    W->>R: 15:15 研究資料更新（上市、上櫃、ETF、除權息）
    W->>R: 15:30 前向觀察（當月滾動名單的帳戶，從截止日隔天起，對帳）
    W->>R: 15:35 LLM 交易員；15:40 AI 選股代理人與代理人實驗室（模擬帳戶）
    W->>R: 15:45 個股與市場快照（每個因子的數值與百分位）
    W->>W: 16:00 需求檢查（交易日）
    W->>R: 18:20 議題追蹤；19:40 前向買單的分 K
    W->>R: 21:30 每晚籌碼與月營收（官方日報）
    W->>R: 21:45 新聞事件評分（LLM，每月預算內）
    W->>R: 22:15 財報季更新檢查（法定期限過後每季一次，背景執行）
    W->>R: 22:30 每月滾動（每月 1 日晚上：挑規則、重訓模型到截止日；每天：刷新前向測試）
    W->>R: 22:45 模型重訓檢查（缺今年的才訓練；每月重訓的深度模型在月底最後一個交易日晚上訓練下個月的）
    Note over W: 03:00 資料庫備份、03:30 第二份到 D 槽；06:30 美股流程（二～六）；07:10 美國資料；08:20 集保；08:57 盤中資金流（付費方案有效時）；週六 07:30 衰減監控、22:00 AI 研究員；週日 04:30 全部測試、06:00 稽核與前向核對、23:30 每週報告
```

另外：開機與每 15 分鐘的補跑檢查（漏跑的每日流程）、每小時檢查一次交易日曆（每天更新一次）與除權息預告（每 12 小時更新一次）。13:30～14:40 與 15:14～15:50 不停服務、不部署（`stop-services.ps1` 擋下）；研究的長時間程式也避開 13:30～14:40。

## 圖 3：研究流程

```mermaid
flowchart TD
    Q["研究題目：每天決策、只做多、盤後零股可執行、<br/>扣成本後同樣現金流贏 0050"] --> F["因子強弱分析<br/>（2015-06 起每週排名，分期間判定強／弱／反向）"]
    F --> B["事先固定的一批規則<br/>（強因子組合、模型分數、風險覆蓋；不做相近參數）"]
    B --> BT["回測 2015-06～當月截止日<br/>另看 2020-10 起、滾動 1／3 年視窗、回撤"]
    BT --> REC["登錄試驗（含失敗）<br/>資料版本、規則雜湊、模型雜湊"]
    REC --> ST["統計：DSR、PBO、重抽樣區間<br/>（試驗次數全部計入）"]
    REC --> G{"分級"}
    G -->|"輸 0050"| T3["T3"]
    G -->|"部分期間贏"| T2["T2"]
    G -->|"都贏、回撤深"| T1["T1"]
    G -->|"全部門檻都過"| T0C["T0 候選"]
    T0C --> ROLL["每月滾動（2026-10-17 起，截止日的定義見交易需知 §7）<br/>只用截止日以前的資料挑規則、重訓模型"]
    ROLL --> FWD["前向觀察：從截止日隔天起算（10 月 → 9/1），每月換一次，每天 15:30 記錄"]
    FWD -->|"串接 60 個交易日、兩種錢都不輸 0050、對帳正常"| T0["T0"]
    T0 -->|"你在 T0 判定清單核准（approvals.py）"| PLAN["計畫頁選它、今日頁照它列委託"]
    T3 --> LOG["現行結論與結果紀錄（docs/research）"]
    T2 --> LOG
    LOG --> KB["研究知識庫（2026-10-22）：研究方法、最佳化紀錄、淘汰方向、試驗登錄、搜尋、開發歷程、決定、需求<br/>BGE-M3 向量進共用的 Qdrant（`C:\Dev\DBQdrant`）＋關鍵字（RRF）；AI 只根據紀錄回答、附出處"]
    REC --> KB
```

防護：挑規則與重訓模型只用截止日以前的資料，之後的只拿來前向觀察；每個試驗（含失敗）都計入多重檢定；沒核准、計畫沒選的規則不會變成每日建議。

## 圖 4：資料儲存分層

```mermaid
flowchart TB
    subgraph SQLITE["SQLite 應用資料庫（約 0.65 GB）"]
      PLANS[投資計畫版本、成交、現金、模擬帳戶]
      RUNS[排程、資料品質、通知紀錄]
      US[美股日線（台股日線停在 10/06）]
      OLDSUM[舊研究摘要（舊表已封存清空）]
    end
    subgraph FILES["研究資料（instance/research/）"]
      HIST["history/：stocks（上市／上櫃）、daily（ETF、指數）、chips、fundamentals、paid（付費資料，到 11/20）、branches、limits、tdcc、insider、buyback、pledge、news_events、raw（官方與 FinMind 原始快取、新聞）"]
      TRIALS["trials.jsonl、reports/、stats/：試驗登錄與報告"]
      MODELS["models/：gbm、dl、RL、exit 各版本（逐年模型＋meta.json；舊版本連到 D 槽）；rolling/：每月名單；scans/：大搜尋（連到 D 槽）；approvals.jsonl：核准紀錄"]
      FWDF["forward/：前向觀察紀錄（只追加，換月或重記時舊的移到封存檔）；orders/：每天的盤後單；decisions.json"]
      SNAP["snapshots/：個股與市場快照；factors/：因子強弱；execution/：成交可行性"]
      JOBS["jobs/、logs/：長時間程式的進度與日誌"]
      KBF["knowledge/：研究知識庫 entries.jsonl、meta.json、vectors.json（向量在共用的 DBQdrant）、answers.jsonl（問過的問題）"]
    end
    subgraph ARCH["封存與備份"]
      BK["instance/backups/daily/：每日 03:00，最近 2 份；D 槽留 7 份"]
      PRE["D:\StockResearch-data\old-db-backups：瘦身前的舊備份"]
      LEG["instance/archive/legacy/*.parquet：舊研究表封存（連到 D 槽）"]
    end
    SQLITE -->|backup API| BK
    SQLITE -->|匯出後清空| LEG
```

## 圖 5：部署拓撲

```mermaid
flowchart LR
    subgraph HOST["Windows 主機（長時間開機，多專案共用）"]
      subgraph SR["StockResearch"]
        WEBAPP["Flask Web<br/>127.0.0.1:5000"]
        WORKER["排程 Worker"]
        APIAPP["FastAPI<br/>127.0.0.1:8000，只限本機"]
        DB[(instance/)]
        BKDIR[("instance/backups/daily<br/>每日 03:00 備份")]
        TUN_SR["cloudflared（由監督程序管理）<br/>Tunnel：stockresearch-pimi-sunsun<br/>只在 AUTH_MODE=cloudflare-access 時啟動"]
        TASK["排程工作 StockResearchLocalServices<br/>使用者登入時啟動監督程序"]
      end
      VDB["VectorDB 5001 + 專屬 Tunnel"]
      AL["AutoLayout 4173"]
      YT["YtSummary 8001"]
      AIP["AI API 平台 5010（語言模型都經過它）"]
      QD["DBQdrant 6333（知識庫向量）"]
    end
    EDGE["Cloudflare Edge（Tunnel）"]
    HOME["Home 統一登入<br/>home.pimi-sunsun.com"]
    PHONE[使用者]

    WEBAPP --- DB
    WORKER --- DB
    APIAPP --- DB
    WORKER -->|線上備份| BKDIR
    TASK -.->|啟動並監督| WEBAPP
    TUN_SR -->|只轉送到 127.0.0.1:5000| WEBAPP
    TUN_SR <-->|主動外連，不開路由器 port| EDGE
    PHONE -->|"stockresearch.pimi-sunsun.com（HTTPS）"| EDGE
    WEBAPP -.->|每個受保護的請求確認登入與授權| HOME
```

外網的每個受保護請求都向 Home 確認登入與授權（`dashboard/pimi_sso/`），直接連本機的免登入。Tunnel 的憑證在 `.runtime/cloudflared/`，由 `scripts/run_local_services.ps1` 監督。

## 圖 6：研究規則接進每日建議

```mermaid
flowchart LR
    T0["T0 規則<br/>（定義在交易需知 §7）"] --> OK{"你在 T0 判定清單<br/>按核准"}
    OK -->|"核准"| PLAN["計畫頁選這個規則"]
    PLAN --> DAILY["每個交易日收盤後<br/>13:50 盤後單算完後，規則前向帳戶的持股比你的持股<br/>整張走盤後定價、零股走盤後零股（限價收盤 ±1%）"]
    DAILY --> TODAY["今日頁：要買／賣哪幾檔、股數、限價"]
    TODAY --> FILL["你回報成交（多檔）"]
    FILL --> HOLD["持倉頁：個股持股、對 0050 影子帳戶"]
    HOLD --> CHECK["每天對帳：實際持股 vs 規則應有持股"]
```

已上線到「今日頁列委託」；批次回報成交、每天對帳還沒做（路線圖 S10）。

## 程式結構

程式在 `src/quant_platform/`。這裡只列每一塊負責什麼、從哪個檔開始讀；細節看檔頭說明。

| 區塊 | 負責什麼 | 從哪裡讀起 |
|---|---|---|
| 官方資料與歷史 | 抓取、快取、整理成 Parquet：行情、除權息、減資、籌碼、財報、集保、美國資料 | `research/history/__main__.py` |
| 行情與資料品質 | 唯一的行情讀取口；資料是否到應有的交易日、能不能列委託 | `research/prices.py`、`research/quality.py` |
| 交易日曆 | 台股與美股的交易日、臨時休市 | `market_calendar/core.py`、`market_calendar/nyse.py` |
| 規則與回測引擎 | 規則的設定、排名、帳戶模擬、門檻與分級；組合帳戶 | `research/daily.py`、`research/blend.py` |
| 因子與資料特徵 | 因子強弱、籌碼、財報、美股、SMC、分點、衰減監控 | `research/factors.py`、`research/decay.py` |
| 機器學習與深度學習 | 逐年與每月重訓的模型，分數當因子；風險模型、學習出場 | `research/model.py`、`research/model_deep2.py` |
| 強化學習 | 部位、選規則、換股與成交時點的各版機器人 | `research/rl_status.py`、`research/rl_strategies.py` |
| 大搜尋 | 顯示卡初篩、過的用引擎完整重跑；組合搜尋 | `research/scan_full.py`、`research/blend_scan.py` |
| 試驗登錄與統計 | 每個試驗的紀錄、多重檢定、固定編號 | `research/registry.py`、`research/significance.py`、`research/numbers.py` |
| 每月滾動與前向 | 每月名單、前向帳戶、固定已做的決定、盤後單 | `research/rolling.py`、`research/stock_forward.py`、`research/decisions.py`、`research/after_close.py` |
| 選手池到上線 | 分級與排序、T0 核准、接進計畫、只能看的下單頁 | `research/pool.py`、`research/approvals.py`、`research/plan_rules.py`、`research/my_orders.py` |
| 檢查 | 16:00 需求檢查、交易稽核、防偷看、重算抽樣、文件守門 | `research/invariants.py`、`research/trade_audit.py`、`research/leakcheck.py`、`docs_guard.py` |
| AI 與語言模型 | 費用帳本與呼叫、每週研究員、新聞事件、LLM 交易員、代理人實驗室 | `research/agent/llm.py`、`research/news_events.py`、`docs/agent_lab.md` |
| 知識庫 | 紀錄整理成條目、搜尋、問 AI | `research/knowledge.py`、`research/knowledge_vectors.py` |
| 議題追蹤 | 指標、門檻、判讀與資料下載 | `research/issues.py`、`research/issue_notes.py` |
| 每日建議與帳務 | 計畫、今日委託、實際帳戶與影子帳戶、股利、通知、備份、下市 | `application/plan_decision.py`、`application/actual_account.py` |
| 網站 | 全部頁面、導覽、對話小視窗、總覽的圖 | `dashboard/v2.py`、`dashboard/templates/v2/_nav.html`、`research/dashboard.py` |
| 排程 | 每日時間表；重工作在子程序跑；失敗紀錄 | `scheduler/runner.py`、`scheduler/child.py`、`scheduler/failures.py` |
| 啟停、部署、研究流程 | 服務與研究程式的啟動、停止、部署、測試 | `scripts/`；規則在 `docs/rules/services.md`、`docs/rules/pipelines.md` |
| 舊研究（暫停，不開發） | ETF 策略工廠、舊晉級流程、舊版模型與回測（`REQUIREMENTS.md` §13） | `research/promotion.py`、`application/automation.py` |

文件怎麼分工看 `docs/rules/workflow.md`「每種資訊只寫一個地方」。
