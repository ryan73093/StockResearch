# 交易研究分析平台 — 系統架構

本檔描述現況的架構、每日流程與部署；還沒做完的工作包在[開發路線圖](development_roadmap.md)，需求在根目錄 [`REQUIREMENTS.md`](../REQUIREMENTS.md)，研究的結論與判定在 `docs/research/`。2026-12-10 以前的全文在 `docs/archive/system-architecture-2026-12-10.md`。

## 產品目標

單人使用的台股交易研究分析平台，兩條主線：

1. **每日建議**：使用者建立投資計畫（每月投入、薪資日、策略、券商），每個交易日收盤後產生委託單或「不需操作」，使用者自己在券商下單、回報成交；持續和「相同現金流全部買 0050」比較。
2. **研究**：找不輸 0050 的 100% 個股規則，分級 T0～T3，每月滾動、前向觀察；AI 只當研究員，不當交易員。

兩條主線的接法：規則成為 T0 → 使用者在 T0 判定清單核准 → 計畫頁選它 → 今日頁照它列委託（圖 7；還沒做完的在路線圖 S10）。真實下單永久關閉。

## 架構決策

| 編號 | 決策 | 理由 |
|---|---|---|
| D1 | 單人使用；外網登入用 Home 統一登入（`docs/home_sso.md`，程式在 `dashboard/pimi_sso/`）；Cloudflare Access 是舊模式與回復方案 | 不必維護自建 OAuth、使用者隔離與 CSRF；沿用 VectorDB 已驗證的做法 |
| D2 | 前端使用 Flask + Jinja + HTML，只加少量原生 JS（複製委託、倒數、右下角 AI 對話視窗） | 使用者指定；單人工具不需要前端框架 |
| D3 | 行情與應用資料留在 SQLite；模型預測、特徵快照、試驗逐日結果改存 Parquet 檔，資料庫只存摘要與檔案位置（台股行情 2026-10-06 起改為 D17） | 2026-09-30 量測：22.3 GiB 主檔中行情只佔 0.13 GiB，預測與特徵（含索引）約佔 18.8 GiB |
| D4 | AI 擔任研究員，不擔任交易員；決策引擎只執行內建基準與你核准的 T0 規則 | LLM 訓練資料含歷史行情與新聞，讓 LLM 直接判斷買賣無法誠實回測；規則可機械重現 |
| D5 | 回測、前向模擬與每日建議共用同一套盤後成交模型 | 避免回測與實際執行假設不同 |
| D6 | 真實下單永久關閉；系統產生委託單內容，由使用者在券商自行下單並回報成交 | 安全邊界；也不需保存券商憑證 |
| D7 | 主要評估指標是「相同現金流下相對定期定額」，勝率只作參考 | 勝率高但偶爾大虧的策略會輸給定期定額 |
| D8 | 發布使用本專案專屬 Cloudflare Tunnel，公開網址 `https://stockresearch.pimi-sunsun.com`，origin 只綁 `127.0.0.1:5000` | 與 VectorDB、AutoLayout、YtSummary 同一台主機，各專案 Tunnel 與程序互不影響 |
| D9 | 交易日以證交所官方開休市日期判斷，資料隨程式發布並每日更新快取；臨時休市人工補登 | 休市日不誤報缺資料；證交所 API 不可用時仍有離線資料 |
| D10 | 介面一套 HTML、三種版面：電腦完整側邊欄、iPad 圖示側欄、手機底部分頁；深色預設、可切換淺色（cookie，由伺服器直接輸出 `data-theme`，不閃爍） | 使用者會用電腦、iPad、手機開啟（2026-09-30）；不另做 App |
| D11 | 資料庫每天 03:00 以 SQLite backup API 單一步驟線上備份，轉獨立檔後 `quick_check`、記錄各表筆數，保留 7 份（D 槽 7 份、C 槽最近 2 份，D-064）；還原演練在暫存路徑核對筆數 | 0.6 GiB 複製約 3 秒，不需停機；WAL 模式下讀取快照不擋寫入 |
| D12 | 研究資料集（長歷史日線、公司行動、總報酬）與研究報告放在 `instance/research/`，以 Parquet／JSON 保存並附 SHA-256；回測引擎只讀這些檔案，不讀寫 SQLite，也不經過 worker。資料集的初次建立用命令列在背景執行；之後由 worker 每個交易日 15:15 只補抓當月與今年（`research_history_refresh`，初次建立前自動略過） | 研究可重現（資料指紋＋設定檔雜湊＋引擎版本 → 報告雜湊），且研究工作不會拖慢或干擾每日流程 |
| D13 | 試驗的資料指紋只涵蓋期間結束日以前的資料（`MarketData.fingerprint_until`，逐日串接雜湊），研究 CLI 一次載入全部目錄序列；排行與 PBO 只用目前資料版本的試驗，舊版保留並計入試驗次數 | 每日新增行情不會把同一設定變成「新試驗」灌水試驗次數；歷史資料被修正時舊結果自動退出排行，但多重檢定仍保守計數 |
| D14 | 成本以券商設定檔表示（`research/costs.py` 的 `BROKERS`：保守、國泰、台新），每天決策規則的研究一律用國泰（流程帶 `--broker cathay`），沒指定時用保守；計畫選定的券商用於今日建議、預設手續費與影子帳戶 | 研究用使用者實際券商的費率；實際操作的估算貼近使用者的券商 |
| D15 | 通知走 LINE Messaging API push（使用者自己的官方帳號），以 `notification_deliveries` 記錄並以鍵去重；請求帶 `X-Line-Retry-Key` | LINE Notify 已停止；單人使用不需 webhook；重試不會重複送達，排程可每 5 分鐘重跑 |
| D16 | AI 研究員是每週六 22:00 的提案者：模型輸出經 StrategySpec 驗證的設定檔，由現有引擎在開發期回測並登錄；模型只看得到 2015-06～2020-09 的結果，也不接觸下單與每日建議（2026-10-09 起改成每週六最多提 2 個每天決策的規則） | 研究可重現、每個提案都計入多重檢定；模型的錯誤只會產生被拒絕或失敗的試驗，不會影響資金 |
| D17 | 單一行情來源（2026-10-06，S9-W03）：台股日線只存研究資料的 Parquet（證交所、櫃買全市場日行情，含下市；當天收盤由官方 MI_INDEX 補上）；今日、持倉、計畫、模擬帳戶與研究都讀它（`research/prices.py`）；SQLite 不再寫台股日線 | 一種資料只存一處；研究與每日建議看到同一個收盤價 |
| D18 | 研究新設計（2026-10-04，S9-W02）：資料從 2015-06 起、門檻看 2020-10 以後、每個交易日都能決策、帳戶是啟動資金 30 萬＋每月 1 萬；分級 T0～T3；名單上的規則每月滾動前向觀察；T0 的定義在 `docs/trading_rules.md` §7 | 2005 年的市場制度（漲跌幅 7%、沒有盤中零股）和現在不同；只在月初決策不符合實際 |
| D19 | 長時間研究程式脫離 worker 與助理工作階段（2026-10-06）：`scripts\start-research.ps1` 以 WMI 建立程序，登錄在 `instance/research/jobs/`（網站「執行中的程式」）；助理啟動後就結束這一輪，不輪詢 | 2026-10-06 曾被桌面版更新與部署打斷；研究不佔 worker、部署不會中斷它 |
| D20 | 機器學習與強化學習只在研究層（2026-10-06）：逐年滾動訓練（只用該年以前的樣本）、模型版本記住訓練時的特徵、試驗輸入含模型檔雜湊；模型分數當成因子給規則用 | 可重現、不偷看未來；模型更新會成為新的試驗，不會悄悄改變舊結果 |
| D22 | LLM 費用一個總上限（使用者 2026-10-09）：所有模型呼叫每月合計 US$5，新聞評分、AI 研究員、LLM 交易員、AI 代理人、假設檢驗、知識庫各有分額，超過就停止呼叫；每次呼叫記錄 token 與費用 | 預算可控、不會一個用途吃光另一個 |
| D21 | 個股規則進每日建議要經過：T0 → 使用者核准 → 計畫選它 → 今日頁產生個股零股委託；沒核准的規則只出現在研究頁與前向觀察 | 研究結果還沒經過前向驗證與成交可行性檢查，不能直接變成交易建議 |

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
    TICKET --> LINE["LINE 通知"]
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
    W->>U: 13:45～14:25 每 5 分鐘檢查：投入日收盤後的 LINE 建議（有設定時）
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

## 圖 3：決策契約與識別碼鏈

下圖是目標設計，還沒做：現在的每日建議開頁時重算、不保存，也沒有決策、委託、成交的識別碼。現在存下來的是計畫版本、核准紀錄（`approvals.jsonl`）、每天的盤後單（`forward/stocks/orders/`）、你回報的成交與現金。

```mermaid
flowchart LR
    SNAP["資料快照<br/>snapshot_id + SHA-256"] --> CTX["決策輸入<br/>plan_version + holdings_asof"]
    CTX --> STRAT["策略版本<br/>spec_id + spec_hash"]
    STRAT --> DEC["決策<br/>decision_id：操作／不需操作／暫停"]
    DEC --> TIX["委託單<br/>ticket_id：標的、股數、限價、有效期限"]
    TIX --> FILL["成交回報<br/>fill_id：實際股數、價格、費稅"]
    FILL --> LED["帳務<br/>ledger_entry_id"]
    LED --> EVAL["績效對照<br/>相同現金流的定期定額影子帳戶"]
```

規則：同一組輸入重跑得到相同決策；建議金額不超過可用現金；未成交不計入持倉；過期委託單不可沿用；資料不齊時不列委託並說明原因，不把既有持倉解讀為必須賣出。

## 圖 4：研究流程（新設計，2026-10-04 起）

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

防護：資料從 2015-06 起、門檻看 2020-10 以後；每月滾動時只用截止日以前的資料挑規則與重訓模型，截止日之後的資料只拿來前向觀察；每個試驗（含失敗）都計入多重檢定；你沒核准、計畫沒選的規則只在研究頁出現，不會變成每日建議。舊設計的晉級流程（開發 → 驗證 → 最終驗證 → 前向 → 核准）只適用 ETF 規則，已停用，紀錄在研究頁「舊設計紀錄」。

## 圖 5：資料儲存分層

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

## 圖 6：部署拓撲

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

登入：外網的每個受保護請求都向 Home 統一登入確認工作階段與授權，確認不了就拒絕（`dashboard/pimi_sso/`，設定在 `.runtime/home-sso.json`，說明在 `docs/home_sso.md`）；直接連 127.0.0.1／localhost 的本機請求免登入。`dashboard/cloudflare_access.py` 的 Cloudflare Access JWT 驗證是舊模式，留作回復方案。Tunnel 的憑證在 `.runtime/cloudflared/`，由 `scripts/run_local_services.ps1` 監督；停止腳本只以本專案憑證路徑辨識 cloudflared 程序。

## 圖 7：研究規則接進每日建議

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

核准（`research/approvals.py`）、計畫選核准的規則（`research/plan_rules.py`）、今日頁列多檔委託與一鍵複製已上線；批次回報成交、每天對帳（實際持股 vs 規則應有持股）還沒做（路線圖 S10）。

## 模組現況

| 模組 | 現況 |
|---|---|
| 官方來源與研究資料（`research/history/`、`research/prices.py`） | 唯一行情來源；上市、上櫃、ETF、籌碼、月營收、財報、新聞自動更新 |
| 交易日曆、資料品質（`market_calendar/`、`research/quality.py`） | 在用；今日頁與系統頁讀研究資料的品質 |
| 排程、通知、啟停與部署腳本 | 在用；規則在 `docs/rules/services.md` |
| 研究（`research/daily.py`、`factors.py`、`model.py`、`pool.py`、`stock_forward.py` 等） | 主力；每個模組做什麼看「程式結構」一節 |
| 強化學習、學習出場、深度學習 | 持續研究，各版結果在 `docs/research/conclusions.md` |
| AI 代理人實驗室（`research/agent_lab`） | 前向觀察中（`docs/agent_lab.md`） |
| 決策引擎、投資計畫、帳務（`application/`） | 在用；個股規則的接法見圖 7 |
| 舊研究（ETF 策略工廠、舊晉級流程、舊版模型與回測） | 暫停或只讀（`REQUIREMENTS.md` §13）；使用者要求做的功能不刪（D-045） |

## 文件分層

| 層 | 檔案 | 怎麼讀 |
|---|---|---|
| 0 | `AGENTS.md`（硬規則＋讀檔索引，一條一句） | 每個對話自動載入 |
| 1 | `docs/rules/` 依工作類型（交付、研究、研究流程、服務、介面、資料，各上限 4,000 字）；`docs/development_handoff.md`（三欄）；`docs/trading_rules.md`（交易規則與 T0、截止日、可以上線的唯一定義） | 做那類工作才讀 |
| 2 | `docs/rules_detail.md`（做法、路徑、數字）、`REQUIREMENTS.md`、`docs/decisions.md`、`docs/research/`（現行結論、判定準則、結果紀錄）、`DEVELOPMENT_HISTORY.md` | 不整份讀：搜尋或知識庫查詢 |

現在的狀態不寫在文件裡，由 `python -m quant_platform.research status` 印出。守門：`tests/test_docs_guard.py` 與每天 16:00 的需求檢查。

## 程式結構

新程式放在既有 `src/quant_platform/` 內，名稱在各工作包定案：

| 位置 | 內容 |
|---|---|
| `market_calendar/` | 官方交易日曆與臨時休市（已建立；CLI：`python -m quant_platform.market_calendar`） |
| `research/` | 研究地基（S3，已建立）：`history/`（官方長歷史抓取、快取、Parquet 資料集、除權息依表頭解析與參考價檢查、總報酬、Yahoo 交叉核對、盤後零股成交分布與各限價成交率、目錄宣告的分割、00631L 上市前的合成回填 `synthesize_backfill`；CLI `python -m quant_platform.research.history`）、`costs.py`（手續費、證交稅、盤後零股成交價、今日委託限價 `order_limit`、券商設定檔）、`cashflow.py`（投入計畫）、`spec.py`（策略設定檔 v1 與四個基準）、`market.py`（資料載入與期間資料指紋）、`engine.py`（現金流回測）、`compare.py`（對定期定額的滾動視窗比較）、`registry.py`（試驗登錄與資料版本）、`periods.py`（期間與最終驗證期關卡）、`statistics.py`、`significance.py`（DSR、PBO、bootstrap）、`batches.py`、`summary.py`、`forward.py`（前向模擬）、`metrics.py`、`reports.py`；CLI `python -m quant_platform.research baselines|trial|batch|trials|stats|schema|legacy`（`--broker`、`--cost-scale`、`--execution-lag`）。其他指令看 `--help` |
| `application/notifications.py` | LINE Messaging API push、去重與傳送紀錄、訊息內容（S5-W07；設定 `docs/line-notifications.md`） |
| `research/history/stocks.py` | 證交所每日全市場行情（含後來下市的公司）一天一檔快取，每年一個 Parquet（`history/stocks/twse/`）；CLI `python -m quant_platform.research.history stocks`；worker 15:15 研究資料更新後 `append_current_year` 補當年缺的日子（R2），上櫃也補（櫃買官方行情，查詢要帶 `type=EW`）。上櫃歷史（R6）：`history tpex` 把 FinMind `TaiwanStockPrice`（2000 起、含下市）整理成 `history/stocks/tpex/`；轉上市的股票只留轉上市前的日子 |
| `research/daily.py` | 新設計（S9-W02）：每天決策的規則（`DailyRule`）、因子矩陣（清單看程式 `RULE_FACTORS`：價格、成交、技術指標、籌碼、月營收、財報；另有模型分數 `ml_gbm*`）、排名與保留、帳戶模擬（啟動資金＋每月、核心 0050、每筆最低金額）、2015-06 起與 2020-10 起、滾動 1／3 年視窗、門檻、登錄（期間 `recent`）；`python -m quant_platform.research daily --name <批次>（清單看程式的 BATCHES）`。持股與換手（2026-10-06～07）：依波動度配置（`weighting`）、帳戶跌破 200 日均線換 0050（`account_filter`）、分數取近 N 日平均（`smooth`）、每週決策（`check`）、學習出場（`exit_model`），預設值都不進規則雜湊。股票池 `universe`（上市／上市＋上櫃，R6）；風險控制（R7）：產業上限、移動停損（`stop_loss`，停損後 20 個交易日不買回）、加權指數 200 日均線濾網（`market_filter`）。資料版本 `fingerprint`：期間內的上市（＋上櫃）行情、0050、除權息事件、該股票池代號的籌碼資料（只算到期間結束，夜間更新不會改變它） |
| `scripts/slim-legacy-tables.ps1`、`scripts/slim_legacy_tables.py` | 資料庫瘦身（S9-W06）：停服務、複製備份到 `instance/backups/pre-slim-<時間>/`、筆數與封存一致才清空 12 張舊研究結果表、VACUUM、一定重新啟動服務；紀錄在 `instance/research/logs/slim-<時間>.log`。回復：停服務後把備份（10 月的兩份在 `D:\StockResearch-data\old-db-backups`）複製回 `instance/` |
| `scripts/archive_legacy_tables.py` | 舊研究資料表只讀封存到 `instance/archive/legacy/*.parquet`，`manifest.json` 記錄筆數與雜湊（S9-W06） |
| `research/agent_lab/` | AI 代理人實驗室（S9-W40，D-050）：`variants`（十一個設計與各自的問題）、`desk`（十二個工具，全部用決定時間把關；`events` 公司事件 2026-11-20 加）、`runner`（對照組、單一代理人、三次投票、只否決、分析師團隊、評分者、持股經理；只追加的決定檔）、`environment`（當天以後的數字換掉重跑的檢查、腳本代理人、隨機代理人）、`evaluate`（用 `daily` 引擎算每個設計的帳戶與看板）、`probe`（模型記憶檢測）；CLI `python -m quant_platform.research.agent_lab`；架構與分期 `docs/agent_lab.md` |
| `research/news.py` | 新聞收集（R15/R16）：worker `news_collection` 交易日 14:40 收前一個交易日、成交值前 150 檔與前向觀察持股的新聞（FinMind，一檔一天一次），存 `history/raw/finmind/TaiwanStockNews/<日期>/<代號>.json.gz`；21:45 由 `news_events.py` 評分，給前向的新聞否決實驗與代理人讀 |
| `research/prices.py` | 單一行情來源（S9-W03）：`ResearchPrices`（ETF 日線、全市場上市股與上櫃股（`.TWO`）、當天 MI_INDEX 收盤）提供 `list_bars`／`latest_closes`／`latest_market_date`；`FallbackPrices` 研究資料優先、舊 SQLite 日線備援；`fetch_today_close` 由 worker `official_close_fetch`（交易日 13:49～14:25 每分鐘，到手即停）呼叫。`Bar` 另有 `open`、`volume`（研究資料的開盤與成交股數，當天的從 MI_INDEX），模擬帳戶 `PaperTradingService` 改用 `prices` 成交與估值（S9-W05）。`DailyMarketDataPipeline` 在舊版研究暫停時，台股改用 `research_prices`／`research_close`（`fetch_today_close`）：抓官方收盤進研究資料、檢查應有交易日、記錄 `daily_market_data`，`latest_market_date`／`is_fresh` 讀研究資料（S9-W03 完成，2026-10-06） |
| `research/snapshot.py` | 個股頁（S9-W05）：`build` 載入近 3 年上市＋上櫃行情與籌碼，算最新完整交易日（有行情的檔數達近 20 天最多的八成）每檔全部因子（約 80 個）的數值與全市場百分位，存 `research/snapshots/stocks-latest.json`（約 9 MB）；worker `stock_snapshot` 交易日 15:45、CLI `python -m quant_platform.research snapshot`；`load`（依檔案時間快取）、`search`、`stock_bars`（兩個市場的日線）、`view`、`candles`（K 線 SVG 幾何）。網頁 `/stock`、`/stock/<代號>`（`v2/stock.html`）。2026-10-06 加上市場段落（近 250 個交易日的加權指數與 200 日均線、站上 200 日均線比例、漲跌家數、52 週新高新低）與 `market_view`（網頁 `/market`，`v2/market.html`；舊版移到 `/market/legacy`） |
| `research/model.py` | 機器學習基準（R15 B 段）：`MODELS`（因子 → 版本與標籤：`ml_gbm` gbm-1.0.0 排名、`ml_gbm_excess` gbm-1.1.0 超額報酬、`ml_gbm_statements` gbm-1.2.0 含財報 35 個特徵；其餘版本看程式 `MODELS`，深度學習在 `model_deep.py`、`model_deep2.py`）、`train`（每年一個梯度提升模型，只用標籤在該年以前結束的樣本；meta 保留其他年份）、`train_year`（年度重訓，worker `model_retrain` 交易日 22:45 檢查）、`scores`（每個交易日用該年的模型）、`digest`；模型檔在 `research/models/<版本>/` |
| `research/exits.py` | 學習個股出場（R15 C1b，`exit-1.0.0`）：每檔持股每天預測「留著比換成規則的下一名」之後 20 個交易日多賺多少，少於一趟成本就賣、20 個交易日不買回；逐年滾動的梯度提升；`DailyRule.exit_model="q1"`；CLI `research exits`。未通過（`docs/research/results.md`）；第二版 `research/exits2.py` |
| `research/blend.py` | 組合帳戶（2026-10-09）：`BlendRule`（2～30 個每天決策規則各佔一份錢，不留 0050；各份不再平衡）、`BlendAccount`（各份照比例分到啟動資金與每月投入，逐日加總價值、交易與持股）、`evaluate_blend`／`run_blend_trial`（和單一規則同一套 `daily.account_report` 門檻、滾動視窗與登錄）、`parse_spec`；前向觀察 `kind: blend`；批次 `daily --name blends`、流程 `blends` |
| `research/categories.py` | 策略分類（2026-10-09）：`classify(spec)` 依因子分成機器學習、組合帳戶、趨勢動能、反轉、低波動、價值殖利率、籌碼、營收財報、成交量規模、多因子、深度學習、RL 機器人、技術分析機器人、公司事件、美股連動、價格行為 SMC、T0 共識清單，並列特性（0050 比例、決策頻率、配置、風控、股票池、提出者）；`summary` 每類的規則數、等級分布與最好的規則；選手池「策略分類」與篩選 |
| `research/news_events.py` | 新聞事件（R15 D，2026-10-09）：`headlines`（同一則只留一次、列出被歸到的股票）、`score_day`（50 則一次呼叫、固定欄位、存 `history/news_events/<日>.parquet`、不重評）、`run`、`veto_matrix`（利空且有數字或風險旗標：評分後下一個交易日起到新聞日後 10 個交易日）、`summary`；`DailyRule.news_veto`（`v1` 否決新買、`v1-off` 對照）；worker `news_events` 交易日 21:45、CLI `research news-events` |
| `research/agent/daily_researcher.py` | AI 研究員新設計（S9-W07，2026-10-09）：`DailyResearcher.build_prompt`（因子清單、2015-06～2020-10 因子強弱、已試規則 2015-06～2020-09 比 0050 的差距、自己的提案）、`validate`（允許的欄位與選項、近似規則拒絕）、`run_round`（事先登錄 → 回測登錄）、`proposals`、`ran_within`；worker `daily_researcher` 每週六 22:00 背景、CLI `research researcher`。`research/stock_forward.py` 的 `META_AI`／`decide_meta`／`meta_run`：前向帳戶「AI 研究員（整體）」 |
| `research/rl_sleeves.py` | 強化學習 C3（2026-10-09，`rl-sleeves-1.0.0`）：每天在機器學習每週、站上 200 日均線（依波動度）、0050 三個家族之間從 8 種固定比例挑一種；移動成本 0.5%、獎勵另扣 2%；PPO、逐年滾動、5 個種子；對照每個家族、固定比例與「訓練期最好的固定組合」；CLI `research rl-sleeves`、流程 `rl-sleeves`，報告 `research/rl/rl-sleeves-1.0.0/` |
| `research/execution.py` | 成交可行性（R4）：把 T0 候選與 T1 規則的每筆個股委託，和快取的盤後零股競價（TWT53U，每 10 個交易日一天）比：有沒有成交、限價收盤 ±1% 內能否成交、漲跌停、成交價離收盤、委託佔競價量；CLI `research execution`，報告 `research/execution/` |
| `research/rl.py` | 強化學習部位調整（R15 C1；版本 `rl-overlay-1.0.0`、`1.1.0`〔換部位在獎勵裡多扣 2%〕，兩版都未通過）：`build_overlay`（用研究引擎重播底層規則的個股帳戶與 0050，成每日報酬與 13 個狀態）、`step`（一個交易日的部位、成本、回撤懲罰）、`train_policy`（PPO，PyTorch）、`run_policy`（5 個種子的貪婪選擇平均）、`walk_forward`（逐年訓練與測試，報告存 `research/rl/<版本>/report.json`）；CLI `research rl`、`start-research.ps1 -Name rl` |
| `research/quality.py` | 研究資料品質（S9-W05）：`check` 檢查上市、上櫃、ETF 與指數、籌碼、新聞、個股快照是否到應有的交易日，最新一天超過漲跌幅且沒有除權息紀錄的股票、消失的檔數；系統頁的「台股行情」「台股資料品質」與「資料品質」卡片讀它（網頁行程內快取 2 分鐘） |
| `research/jobs.py` | 長時間研究程式的登錄（`instance/research/jobs/*.json`）：名稱、進度、預計完成、狀態；研究頁「執行中的程式」與 `/research/jobs.json`；背景執行用 `scripts/research-pipeline.ps1` |
| `research/factors.py` | 因子強弱分析：2015-06 起每週排名、看之後 20 個交易日；`python -m quant_platform.research factors --recent`，另有 `--events`（事件）、`--correlations`、`--novelty`（不帶參數是舊的每月版） |
| `research/history/finmind.py` | FinMind 免費等級的籌碼與基本面（外資持股、月營收、本益比、融資融券、三大法人），每檔一次、可續傳、避開平日 13:30–15:30；`python -m quant_platform.research.history finmind` |
| `research/history/chips_daily.py` | 每晚籌碼（S9-W04）：證交所與櫃買六種全市場日報（10/15 加借券賣出餘額、當沖）與證交所借券成交明細的網址、快取鍵（`raw/official_chips/<交易所>_<資料>/<年>/<日>.json`）、解析成籌碼檔欄位；`fetch`（經 `OfficialHistoryClient`，當天的複本收盤後再要一次）、`cached_rows`；`research/chips.py` `build` 在 FinMind 的資料後補上日報有、FinMind 沒有的（日期, 代號）；worker `chips_update` 交易日 21:30。月營收：`fetch_revenue`（證交所 t187ap05_L、櫃買 mopsfin_t187ap05_O，存 `raw/official_revenue/<交易所>/<月份>-<出表日期>.json`）、`cached_revenue_rows`（出表日期由早到晚） |
| `research/fundamentals.py` | 財報因子：`build` 把 FinMind 單季損益表與資產負債表整理成 `history/fundamentals/quarterly.parquet`（代號、季、可用日＝法定期限隔天、營收、毛利、營業利益、歸屬母公司淨利、EPS、資產、負債、權益；CLI `history fundamentals`）；`factor_table`（只用連續的季）；`FundamentalStore`（跟著籌碼檔的資料夾，`FactorPanel` 需要時才建）；`digest`；`due_quarter`（法定期限已過的最新一季）。季更新：worker `statements_refresh` 每晚 22:15 檢查，每季一次以 `start-research.ps1 -Name statements-refresh` 在背景重抓（`history finmind --refresh-quarter due`，只抓近期有成交、還沒有該季的檔）再 `history fundamentals`；標記檔 `history/fundamentals/refresh-<季>.started` |
| `dashboard/templates/v2/_research_tabs.html` | 研究頁最上面一列：同一類的頁面（讀 `_nav.html` 的 `nav_sections`，D-047）。`/research` 的分頁：總覽、`tab=orders`、`factors`、`ml`、`news`、`hypothesis`、`jobs`、`legacy`；沒有前向總表（D-021），`?tab=forward` 轉到總覽。總覽的「目前結論」讀 `docs/research/conclusions.md` |
| `research/stock_forward.py` | 個股規則前向模擬（R2；2026-10-09 加 `detail`：一個規則的每日資產、目前持股與比重、開始以來每一筆交易與除權息，網頁 `/research/forward/<雜湊>`）：`forward/stocks/tracked.json`（當月名單上的規則自動加入，從截止日隔天起算；離開名單就停，換月時舊紀錄移到 `log-archive.jsonl`）、worker 15:30 寫 `forward/stocks/log.jsonl`（持股、交易、除權息調整、0050 對照、重算檢查）、`reconcile` 對帳；CLI `python -m quant_platform.research forward [--date]` |
| `research/gpu.py` | GPU（2026-10-16）：`device()` 有 CUDA 就用 GPU（`QUANT_NO_GPU` 可關）；搜尋第一階段、RL 3.x 獎勵、深度學習共用 |
| `research/scan_gpu.py` | 搜尋第一階段的 GPU 版：`Device`（陣列搬上 GPU）、`accounts`（同組候選一起逐日走：排序、保留區、產業上限、配置、成本）、`screen_gpu`（輸出 `screen-g*.jsonl`／`.excess.npy`，格式同 CPU）；`scan.screen` 有 GPU 就用 |
| `research/history/reductions.py` | 減資（2026-10-16）：證交所 TWTAUU（每年一檔 `raw/twse_reductions/<年>.json`）與每筆明細 TWTAVUDetail（`raw/twse_reduction_details/<代號>_<日期>.json`，每千股換發股數、每股退還股款）、櫃買 bulletin/revivt（`raw/tpex_reductions/<年>.json`，明細在表內）；`events`（停止買賣前收盤、恢復買賣參考價：還原價的接續）、`exchanges`（換發比例、退還股款：引擎 1.5.0 換股與入帳）、`limits`（恢復買賣日的漲跌停）；`load_stock_data` 放進 `notes["reductions"]`；每晚 21:30 `update_chips` 更新今年與去年，`python -m quant_platform.research.history reductions` 全部重抓 |
| `research/history/us.py` | 美國那一邊的研究資料（2026-11-21）：`history us` 抓三種、都存原始檔在 `history/raw`——`yahoo_us/`（65 檔美股個股與指數的日線，2010 起，照台灣相關產業分組 `US_STOCKS`）、`fred/`（16 個不修正的市場序列：殖利率、利差、美元、原油、金融狀況；`DAILY` 記每個從日期到公布的天數）、`alfred/`（23 個會修正的統計——就業、通膨、景氣——2012 起每一次公布的版本；`known(vintages, day)` 是那一天為止公布過的樣子）。美股日期 D、公布日 V 都從日期之後的台股交易日才用。不用金鑰；聯準會的伺服器只回應函式庫自己的用戶端名稱 |
| `research/us_factors.py` | 讀美國資料的因子（2026-11-21）：`us_sox_beta`（這檔日報酬對前一晚費城半導體報酬的 120 日斜率，`rolling_slope`）；`digest`（費半收盤算進回測的輸入摘要 `us`）；`refresh`（13:50 排單前，有帳戶讀這個因子就補抓前一晚的費半，`after_close.prepare` 呼叫）。`market_signals.us_macro` 把統計與市場序列算成約 30 個讀數（流程 `usmacro`）。2026-11-22：`market_signals.us_hot`（五個讀數裡幾個在自己歷史的高檔，3 個以上＝美國景氣過熱）給減碼設定 `vol_scale` "us_hot_half"／"us_hot_quarter"（`daily._market_exposure`，空頭防護第十四版；讀它的帳戶排單前 `refresh_hot` 補抓）；`US_FEATURES`（美股同業動能與差距、利率與美元敏感度，`features` 一次算完）與 `US_MARKET`（六個美國大盤狀態，`market_reading`）是模型 V（gbm-2.17.0，`model.US_FEATURES_V`）的特徵，不是規則的因子。每天 07:10 排程 `us_daily`（`scheduler.runner.start_us_daily`）開流程 `usdaily` 跑 `history us` |
| `research/smc.py` | SMC（Smart Money Concepts）的因子（2026-11-22，D-057）：第一個讀行情檔最高、最低價的模組（`raw_high_low`、還原後的 K 棒 `bars`）；`swings`（前後各 5 根的波段高低點，確認後才用）、`structure`（結構突破、訂單塊與缺口的第一次回測、掃低回收、折價區、完整進場，共 7 個 `SMC_FACTORS`）；沒有訊號的股票沒有分數，量測時當 0（`measured`）。`daily.smc_batch` 的 42 個規則，流程 `smc`。第二版（2026-11-25，`SMC_V2`）：日線結構的狀態、週 K 棒的結構（`weekly_bars`、`weekly_structure`，每天只用到上週為止的週 K 棒）；`daily.SIGNAL_VETOES`（否決 k1、k2）、`daily.smc2_batch`、`daily.smc_veto_batch`、模型 W（gbm-2.18.0），流程 `smc2`。 |
| `research/decisions.py` | 已做過的決定固定（2026-10-15）：每個前向帳戶每天要持有的名單與還沒成交的被擋單（引擎 1.5.0：被擋的賣單、要補的位置數；之前是「隔天重新決定」標記）寫在 `forward/stocks/decisions.json`（鍵：規則雜湊@起始日，組合的子策略加 `#n`）；`rankings` 把記錄過的日子交給 `daily.daily_rankings(fixed=...)` 照原樣沿用，只排新的一天。前向紀錄、共同起跑排行榜、13:50 盤後單共用；`StockForwardTracker.freeze`、`rebase`（`forward/stocks/rebases.json`：已知原因的重算基準） |
| `research/stock_rules.py` | 個股因子規則（單一或混合因子、資格門檻、前 N 名等權、每月／每季、緩衝、一次投入）、兩階段大掃描、登錄為候選試驗（資料指紋 `stocks:…`）；CLI `python -m quant_platform.research stocks --period … --name first|second|sweep|high52 [--screen|--top N] [--lump-sum 300000]` |
| `research/knowledge.py` | 研究知識庫（2026-10-22，使用者：失敗紀錄都要記起來，讓後面的人用 AI 問）：`build`／`ensure`（研究三份文件、最佳化紀錄、淘汰方向、試驗登錄每個規則最新一次回測、大規模與組合搜尋、開發歷程、決定登記簿、需求 → `research/knowledge/entries.jsonl`，來源有變重建）、`search`（BM25 中文雙字＋英數，試驗編號精確命中；有向量時和語意排名 RRF 合併）、`ask`（取 12 筆給模型，只根據紀錄回答、附出處；`OPERATION="knowledge"` 自己的每月預算，同題快取）、`unrecorded`（做完的研究流程沒寫結果的，需求檢查用）；網頁 `/research/knowledge`、`/research/knowledge/<編號>`、`/research/knowledge.json`；CLI `research knowledge [--index] [--ask]` |
| `research/knowledge_vectors.py` | 知識庫向量（2026-10-22，使用者：可用 BGE-M3、Qdrant）：`BgeM3`（transformers 載入 BGE-M3，語意向量＝正規化 [CLS]、稀疏＝`sparse_linear.pt`；模型資料夾 `KNOWLEDGE_BGE_MODEL`、本專案 `models/bge-m3` 或 VectorDB 專案的 `models/bge-m3`，不下載）、這台電腦共用的 Qdrant（`C:\Dev\DBQdrant`，沒設定位址時才用內嵌的）、`index`（只編碼內容雜湊變了的紀錄、刪掉不存在的）、`query`（Qdrant 的 dense＋sparse RRF）；worker `knowledge_index` 每小時 45 分有新紀錄就背景跑流程 `knowledge`（CPU） |
| `research/pool.py` | 研究選手池：從試驗登錄、晉級帳本、AI 日誌與統計檔組出每個規則的狀態與原因；`/research/pool` 與 `/research/pool.json` |
| `docs/research_method.md` | 只剩一段說明：研究方法 2026-11-11 拆成 `docs/research/` 的現行結論、判定準則、結果紀錄 |
| `research/legacy_challenger.py` | 舊版機器學習模型的挑戰者評估（S5-W06 依據）：唯讀載入樣本外預測與 Yahoo 日線、官方除權息表換算持有單位、三種用法對 0050 定期定額與隨機（周轉相同）／最差對照、排序相關、依預測開始前規模縮小股票池的倖存者偏差檢查；CLI `python -m quant_platform.research legacy [--experiment N]`，報告存 `instance/research/legacy/challenger-*.json`，「舊設計紀錄」頁顯示最新一份 |
| `research/allocation.py` | 投入日的目標配置（固定權重、趨勢控制的防守配置、ETF 輪動與核心＋衛星）與說明文字；研究引擎與今日建議共用；即時行情的分割還原（`adjust_gaps`） |
| `application/host_memory.py` | 主機記憶體與外洩的核心程序物件（`GlobalMemoryStatusEx`、池標籤 `Proc`、程序數）；系統頁狀態與今日頁提示（Windows） |
| `scripts/check-public.ps1` | 不需登入的外網檢查：本專案 cloudflared 的 metrics `/ready` 有連線，且公開網址沒登入時被 Home 統一登入擋下；每輪部署後執行（`docs/rules/services.md`） |
| `scripts/close_interrupted_runs.py` | `stop-services.ps1` 停止全部服務後，把仍是「執行中」的紀錄標為中斷；worker 啟動時另關閉重開機前開始的紀錄 |
| `application/dividends.py` | 股利（S5-W03）：證交所 TWT48U 與櫃買 `tpex_exright_prepost` 除權除息預告（worker `ex_dividend_refresh` 每小時檢查、每 12 小時更新），快取 `instance/events/ex_dividends.json`；持倉頁即將除息與待記錄的股利 |
| `research/weekly.py` | 每週研究報告（S6-W04）：「舊設計紀錄」頁的本週即時版本；worker 週日 23:30 存 `instance/research/weekly/<年>-W<週>.json` |
| `research/promotion.py` | 晉級流程（S4-W06）：開發期／驗證期／最終驗證期關卡、成本加倍與晚一天執行、前向模擬 40 個交易日、使用者核准與撤銷；只追加的雜湊串鏈紀錄 `instance/research/promotions.jsonl`；`strategy_catalog()` 提供內建基準與舊設計核准的 ETF 規則；你核准的個股規則由 `research/plan_rules.py` 加進計畫頁 |
| `research/agent/` | AI 研究員（S4-W04）：`llm.py`（費用帳本與每月預算硬上限；2026-11-20 起是 `claude-haiku-5-5`（D-051），一律經過本機的 AI API 平台 `127.0.0.1:5010`（D-052）——`ClaudeClient` 用官方 SDK 送 Claude 格式、`model_client` 為每個呼叫模型的地方建立它、`base_url_for` 決定位址；OpenAI Responses API 的用戶端留著但不再建立）、`researcher.py`（提示、設定檔驗證與去重、開發期試驗、研究日誌、每晚上限與鎖）；CLI `python -m quant_platform.research agent [--dry-run|--check]`；舊的每晚研究員已停，`research_agent`（每晚 22:00）只剩舊設計的晉級檢查；現行的是每週六的 `daily_researcher` |
| `application/investment_plan.py`、`application/plan_decision.py`、`application/actual_account.py` | 投資計畫版本；今日建議與委託（內建基準，或你核准的規則）；實際帳戶與 0050 影子帳戶 |
| `dashboard/v2.py`、`dashboard/templates/v2/`、`static/css/v2.css` | 全部頁面的路由與樣板（導覽的分類在 `_nav.html`；專案資訊直接讀 docs 原始檔）；電腦／iPad／手機三種版面、深色預設（S2-W03 第二版）；使用教學 `/help`（讀 `docs/user-guide.md`，S6-W06） |
| `application/database_backup.py`、`scripts/database_backup.py` | 每日線上備份、狀態與還原演練（S2-W05）；保留份數 D 槽 7、C 槽 2（`research/mirror.py`） |
| `application/close_availability.py` | 收盤資料各來源公布時間量測（S1-W05，`instance/close_availability.jsonl`） |
| `dashboard/cloudflare_access.py` | Cloudflare Access JWT 驗證（舊模式與回復方案；現行登入在 `dashboard/pimi_sso/`）、擁有者允許清單、本機 loopback 例外、安全標頭（S2-W01） |
| `application/prediction_archive.py` | 預測保留政策與 Parquet 封存（S1-W03） |
| `application/listing_reconciliation.py` | 官方名冊比對與下市處理（S1-W02） |
| `docs_guard.py`、`tests/test_docs_guard.py` | 文件守門（S11-D，2026-11-11）：`AGENTS.md` 3,000 字、`docs/rules/*.md` 各 4,000 字、交接檔只有三欄、T0／截止日／可以上線只在交易需知 §7 定義、決定編號存在且都被引用、文件提到的檔案存在、路線圖與架構落後改程式的 commit 不超過 30 個；16:00 需求檢查也跑（`research/invariants.py` `docs_check`） |
| `research/status_report.py` | 狀態指令（S11-D）：`python -m quant_platform.research status` 印出研究資料與前向紀錄日期（對照交易所日曆應有的日期）、在跑與等待中的流程、16:00 紅燈、當月名單、串接前向天數；唯讀 |
| `research/shared_steps.py` | 流程結尾的全部重算（統計、名單、驗證期、前向、看板）同時只跑一個，排隊中的流程共用排隊後開始的那一次（2026-10-29） |
| `scheduler/child.py` | worker 的重工作（前向紀錄、盤後單與它 12:40 的暖身 `after_close.warm`、每週六 07:30 的衰減監控、模型重訓、個股快照、研究資料補抓）在子程序裡跑，跑完記憶體還給系統；盤後單先由 worker 用 `runner.after_close_due` 看這一分鐘有沒有事才開子程序；輸出在 `instance/worker-jobs.log`（2026-11-12，S11-B） |
| `research/decay.py` | 因子與模型衰減監控（2026-11-13，`docs/archive/problem_register_2026-11-11.md` P7）：前向帳戶讀的每個因子與模型，2015-06 起每週排名一次、和之後 20 個交易日比；最近 26 週和之前比，判定（事先寫）反過來了／變弱／正常／長期就弱。結果 `instance/research/decay/`；研究 › 因子強弱 › 最近還準不準、首頁提醒、16:00 檢查「8 天內算過」 |
| `research/retry_check.py` | 診斷（2026-11-13，不登錄）：漲停被擋下的加碼隔天再試（`simulate_daily(retry_topups=True)`，引擎預設關）會讓成績差多少；指令與流程 `retry-check`，結果 `instance/research/diagnostics/` |
| `research/my_orders.py` | 只能看的頁面「今天我的帳戶要買賣什麼」（2026-11-14，D-045；`/research/my-orders`）：規則前向帳戶收盤後的持股（13:50 的盤後單）當目標，把持倉頁記錄的現金與持股調成同樣比例（整數股、留 1.2% 現金），相減就是今天的單；不照抄昨天沒成交的單、收在漲跌停的列為做不到、差一點的不動。這一頁不下單、不核准；計畫選了核准的規則時，今日頁用同一套算法列委託。`pool.combine` 的綜合分數（前向七成、回測三成）決定預設的規則 |
| `research/approvals.py` | 你核准與撤銷 T0 規則；只追加的 `approvals.jsonl`，不是 T0 就拒絕（2026-12-06） |
| `research/plan_rules.py` | 核准的規則變成計畫頁的選項（`rule:<雜湊>`），今日頁照它列委託（2026-12-07） |
| `research/after_close.py` | 13:50 盤後單：`forward/stocks/orders/<日期>.json`，同時存當時讀的因子值 |
| `research/rolling.py` | 截止日、每月名單、重訓與前向測試；`rolling/<截止日>.json` |
| `research/forward_board.py` | 共同起跑排行榜（`board.json`） |
| `research/invariants.py` | 交易日 16:00 的需求檢查 |
| `research/trade_audit.py` | 逐筆交易稽核；週日 06:00 的流程 `audit` 也跑前向核對、防偷看檢查、重算抽樣 |
| `research/mirror.py` | 每晚 03:30 第二份備份到 D 槽 |
| `research/llm_trader.py`、`research/llm_agent.py` | LLM 交易員、第一版選股代理人（模擬帳戶） |
| `research/memo.py` | 前向摘要算好存檔，紀錄沒變就不重讀（2026-12-07） |
| `dashboard/chat.py` | 每頁右下角 AI 對話視窗的後端（D-058） |
| `scheduler/runner.py`、`scheduler/failures.py` | 全部排程；失敗記在 `instance/worker-failures.jsonl` |
| `research/chips.py` 的 `disposition_late`、`research/daily.py` 的 `DailyRule.event` | 有事件才持有的規則型態；例：處置股後半段（流程 `disposition`，2026-12-11） |
| `scripts/research-pipeline.ps1` 的 step-helpers | 步驟參數加引號（`Join-Arguments`）、結束碼怎麼處理（`Get-StepVerdict`：沒跑起來或有 traceback 就停，跑了沒做完流程最後標失敗）、記憶體預留（`Request-Memory`，`instance/research/memory/`）；測試用 PowerShell 實際執行這一段（2026-11-12，S11-B） |
| `research/files.py` | 寫檔時別的程序正在讀也能換上新檔（Windows 的取代重試；2026-10-29 盤後單因此中斷） |
| `dashboard/warm.py` | 研究頁重的畫面另開程序算好（`instance/research/cache/ready/<程式版本>/<畫面>.pkl`），網頁只讀檔（2026-10-28） |
| `research/numbers.py` | 每個策略的固定編號＝第一次登錄的試驗編號；實驗帳戶 E1、E2…（2026-10-28）；任何一次重跑的試驗號也找得回規則（`spec_of_run`，2026-11-15） |
| `research/short_name.py` | 規則的短名（表格用；完整名稱在規則頁），樣板 `{{ name\|short }}`（2026-11-15，D-046 第 9 項） |
| `dashboard/v2.py` 的 `start_view`、`month_view`、`orders_view` | 首頁「從這裡開始」（六步各一個數字、今天的狀態，背景預先算好）、每月名單加兩種錢、今天的盤後單的狀態與預設清單（2026-11-15） |
| `dashboard/templates/v2/_nav.html` 的 `nav_sections` | 全站導覽的唯一清單，依研究的類型分類（策略研究、每天的單、模型與訊號、市場、問與紀錄、我的帳戶、系統與文件）；側欄、手機底部列、`/menu`、頁內的同類頁列都讀它（2026-11-17，D-047） |
| `scripts/preview-site.py`、`scripts/ui-table-sweep.js` | 改介面用：5055 的原始碼預覽（只讀、不動服務）；量每張表有沒有超出卡片（2026-11-15） |
| `research/charts.py`、`research/distribution.py`、`research/progress.py`、`research/checks.py`、`research/eras.py` | 研究總覽儀表板：桌面與手機各一份的線圖與長條圖；最後的錢的分佈圖（每一類一列）；研究成長的時間線；大搜尋的漏斗與正確性核對；同一規則分時期比 0050 |
| `research/issues.py`、`research/issue_notes.py`、`research/history/issues_data.py` | 議題追蹤（導覽「市場」類，`/issues`）：每個議題一個專案（指標、警示線、告警線、來源）、手寫判讀（燈號變了 7 天內重寫）、公開資料下載（SEC、實價登錄等）；worker 每天 18:20 更新 |
| `research/windows2020.py` | 門檻改以 2020-10 以後為準：用回測引擎補算 2020-11 起的滾動視窗，和原結果期末金額一元不差才採用（2026-10-27） |
| `research/scan_full.py` | 全段大搜尋（2026-10-26）：2015-06 到截止日、含全部付費因子、顯示卡上第一階段、過初篩的完整回測 |
| `research/branches.py`、`research/govbank_events.py` | 付費資料的研究：值得跟的分點與隔日沖分點；八大行庫異常大買的事件研究 |
| `research/stress.py` | 大空頭壓力測試：2015-06 起挑的策略放到沒挑過的年份（2008 等）跑，只測試不挑選 |
| `research/rl_concentration.py`、`research/rl_switch.py`、`research/rl_execution.py` | RL 第四～六版：集中或分散、換股時機、成交執行 |
| `research/rl_select.py`、`research/rl_holdings.py` | RL 第十、十一版（2026-11-27）：把規則當動作，每月底挑 20 個規則；第十一版先用引擎的 `daily_rankings` 算出每個子規則每個月底要持有的名單（`rl/holdings/lists-*.jsonl`），再給機器人持股的 12 個特徵。離線、不用顯示卡；名單一個程序約佔 7.7 GB，流程只開 2 個 |
| `research/model_deep2.py` 的 `LARGE`、`PRETRAINED`、`Pretrainer` | 大型 Transformer（2026-11-26～27）：dl-5.0.0／5.1.0（492 萬、1,457 萬個參數）、dl-5.2.0（一輪看四次保留期）、dl-6.0.0（先不用標籤預訓練）；每輪歸還顯示卡記憶體（`_give_back`）、每折記尖峰（`gpu_gb`）；流程 `deeplarge`、`deeppre`、`deepfine` 共用一張顯示卡、依序跑 |
| `research/pool.py` 的 `data_stopped`、`stale_data` | 付費方案到期後，讀停更資料的規則不判 T0（2026-11-27，`docs/trading_rules.md` §7） |
| `dashboard/v2.py` 的 `learn_moved` | 每日財經課 2026-12-01 搬到每日知識閱讀器（D-063，原本 2026-11-30 做在這裡，D-062）：`/learn`、`/learn/<天>` 轉到閱讀器的「財經課程」，本平台不再有課程的程式與課文 |
| `research/forced_followup.py` | 前向帳戶每筆「不再符合選股條件」的賣出，之後 20／60 個交易日比留著的持股多賺或少賺 |
| `research/reproduce_check.py` | 每週日抽樣重算選手池的結果，核對重算得出來（2026-10-28 重現性漏洞之後） |
| `scripts/stop-research.ps1` | 停研究流程：只結束核對過的程序，紀錄標「stopped」與原因（2026-11-03） |
