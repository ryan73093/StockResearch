# 規則的細節：做法、路徑、數字與原因

要照做的規則在 `AGENTS.md` 與 `docs/rules/`，以那邊為準。這份不用整份讀：要做某件事（還原資料庫、部署、搬資料、跑測試）時搜尋關鍵字，看那一段的指令、檔案位置、量過的數字與當初的事故。只留規則檔沒有的做法、數字與原因；只重複規則的句子 2026-12-11 拿掉了（D-065）。

## 交付與文件（`docs/rules/workflow.md`）

### 收尾

- 跑相關測試與 `tests/test_docs_guard.py`（檢查哪些事寫在 `src/quant_platform/docs_guard.py` 檔頭）；16:00 的需求檢查每天也跑同一套。
- 引擎改版時同一個 commit 改 `docs/trading_rules.md` 寫的版本，16:00 核對。
- 每個工作包至少一個 commit：`git -c user.name=Ryan -c user.email=ryan73093@gmail.com commit -F <訊息檔>`，不改 Git 全域設定；commit 後直接 push（D-041）。

### 測試

- 只用 `scripts\run-tests.ps1` 跑（D-043）：不帶參數跑全部，帶檔案路徑只跑那些；`-LimitMinutes` 改時限（預設 30 分鐘）。它用 `python -m pytest`、最低優先權、不開視窗、暫存放 D 槽（D-053；D 是硬碟，一次資料庫提交 280 毫秒、C 槽 2.6 毫秒，所以 `tests/conftest.py` 讓測試的資料庫不等寫入，別拿掉：49 個頁面測試曾因此跑 14 分鐘以上）、紀錄在 `build\test-runs\`；時限到會停掉自己啟動的程序並以結束碼 3 結束，一定會結束。顯示卡上有別的工作（已用 6 GB 以上）時自動改用處理器跑（11/27：測試和大型模型訓練搶卡、掃描測試卡住）。測試不讀 `instance\research` 的真資料（`conftest` 把資金池的「每個批次的規則」換成空的，11/21）。
- 不自己寫啟動檔、不在檔案最上層呼叫 `pytest.main`（11/11 的啟動檔讓每個測試開出的程序把整套測試再跑一次，永遠跑不完）；會開程序的測試自己開、自己等，等待要有時限。

### Windows

- 主要 shell 是 Windows PowerShell 5.1；Git 在 `C:\Program Files\Git\cmd\git.exe`，PATH 沒更新時用完整路徑。
- 多行 commit 訊息寫進 UTF-8 無 BOM 的暫存檔（5.1 的 `Set-Content -Encoding utf8` 會加 BOM），用 `git commit -F <檔案>`，不要把 here-string 當參數。

### 寫作風格

文件採直接的工程語氣：目標 → 做法 → 驗收 → 待確認事項。完成狀態以證據更新；限制寫成「適用範圍、前提、下一個工作包」。

## 研究（`docs/rules/research.md`）

### 範圍與帳戶

- 一律 100% 個股：不設計、排名或推薦含 0050 的策略（`research/categories.py` `uses_0050` 擋下）；不用市值比例或以台積電為主變相複製 0050，大型股規則要真的選股、每檔等額（D-003）。
- 新研究用 `research/daily.py` 的新設計：資料從 2015-06 起、門檻與排序看 2020-10 以後（2015 的市場和現在不同，D-046）、每天都能決策；不用 2005～2015 的資料挑規則；月營收是落後指標，不以它為中心（D-037、D-012）。AI 研究員每週六 22:00 最多提 2 個每天決策規則（`REQUIREMENTS.md` §8）。

### 門檻、成績與前向

- 門檻與分級看 2020-10 以後（2020-11 起的 3 年與 1 年視窗）；回撤看整段、不比 0050 深 5 點（高風險 15 點）；2015-06～2020-09 只列出來參考（`daily.gate`）。每月名單、選手池、大搜尋、附帶版本用同一套（D-023）。
- 成績只算拿到的錢（D-020）：前向的「今天」賺的只算已賣掉拿到的（含股利）、賠的不管賣了沒都算，帳面獲利另列標明不算，0050 用同樣的錢今天全部賣掉比（`stock_forward.kept`）；回測每次記兩種（`RunResult.counted_value`、`sold_value`、`paper`），視窗結束日與截止日策略和 0050 都當天全部賣掉、扣費稅與滑價後比（引擎 1.6.1 `daily._excess`），門檻、分級與排名看這個，已實現另列。
- 前向和回測同一個引擎、同樣從 2013 起的資料；每週 `forward-audit` 逐日對照，不一樣的當錯誤處理；16:00 核對最近一次（8 天內）沒有查不出原因的不一樣；財報 11/15 重新下載前的決定另外列（D-017、D-046）。
- 前向帳戶已經記錄的日子，名單、每檔的比重、減碼比例、停泊都照當時存的用（`research/decisions.py`），重播不拿後來的資料重算；模型換月重訓前先把用過的分數存下來，不改寫已存的日子（2026-11-17 的事故，開發歷程同日）。
- 持有方式是規則自己的設計（固定 N 天、月線上續抱、不設最短持有）；平台不轉換、不加限制，只有交易所的規則是限制。新規則三種持有方式都比，名稱寫出持有方式；賣出原因寫「這個策略設定買進後至少持有 N 個交易日，已滿」（D-009）。

### 方向與規模

- 研究方向不只從學術文獻來：交易圈常用的方法（SMC 等價格行為）與資料裡還沒讀過的欄位也盤點、列出來，排進研究的照同一套判定；SMC 在 `research/smc.py`（D-057）。
- AI 代理人的研究都在 `research/agent_lab`（架構與分期：`docs/agent_lab.md`）：新設計先在結果紀錄寫它回答的一個問題、和誰比、判定與預期；補做存在 replay、標明、不當證據；工具只讀決定時間以前知道的資料（`agent_lab leakcheck`）；帳戶的錢用平台引擎算（D-050）。
- 語言模型一律經過本機的 AI API 平台（`127.0.0.1:5010`，金鑰是平台給本專案的、放 `.env` 的 `ANTHROPIC_API_KEY`），不直接連供應商（D-052）；代理人的模型與思考強度寫在程式裡、一個設計的前向期間不換，換模型是新增設計並排跑，平台回的模型不對就不採用（D-056）；模型寫明 `claude-haiku-5-5`（`RESEARCH_AGENT_MODEL`），不用平台的別名，每月 5 美元總上限不變；換模型的前向實驗從第一次用新模型做出的決定重新起算（D-051）。要多花錢的提議（更貴的模型、提高上限、付費資料）先有研究與證據、寫進結果紀錄才提，代理人不換更強的模型（D-060）。
- 大搜尋第一階段用 2015-06 到當月截止日，門檻是 2020-10 以後贏 0050（短歷史加重），2015～2020 排序只佔四分之一；訊號含全部付費資料因子；「上億」只算真正不同的個股設定（組合帳戶另計）；過初篩的大量完整重跑；報告用現行引擎重算的數字（D-022）。
- 不拿少做當修正：設錯就改，受影響的前向帳戶從起算日重記並標「補做」與原因；名單上每個規則都判；大規模搜尋繼續（D-027）。

### 紀錄

- 研究知識庫（`research/knowledge.py`、網站「問與紀錄 › 知識庫」、`knowledge --ask`）自動從研究三份文件、試驗登錄、搜尋結果、開發歷程、決定登記簿與需求建立；16:00 核對每個做完的研究都寫了結果、知識庫收了每一個試驗（D-016）。

## 研究流程與機器資源（`docs/rules/pipelines.md`）

### 啟動與停止

- 長時間程式（抓資料、大掃描、批次回測）一律用 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start-research.ps1 -Name <流程>` 在背景啟動：以 WMI 建立程序、脫離助理的工作階段，用 `conhost --headless` 執行、不開任何視窗；步驟、開始結束時間與結束碼寫在 `instance\research\logs\<流程>-<時間>-pipeline.log`；登錄到 `instance/research/jobs/`（網站「問與紀錄 › 執行中的程式」顯示名稱、進度、預計完成時間）（D-032、D-013）。
- 被系統結束的步驟（關機、重開機、主控台關閉）標成「中斷」，服務下次啟動時自動重開；16:00 核對沒有中斷了沒恢復的流程（D-032）。
- 停流程只用 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop-research.ps1 -Name <流程> -Reason <原因>`：只結束核對過的程序，紀錄標「stopped」與原因；不用 Stop-Process。換引擎或做法以後，還在用舊做法跑的流程當輪就停（D-033）。
- 16:00 核對桌面沒有本專案開出的視窗（`invariants.own_windows`：本專案程式的視窗，或標題帶專案路徑、.venv、研究腳本的主控台）（D-013）。

### 排隊

- 要跑的就馬上跑。會等的只有：13:30–14:40 盤後單時段、顯示卡或記憶體不夠、C 槽不到 30 GB、已有兩個逐筆模擬、別的流程正在做同一個全部重算、要等前一步的資料；排隊用 `scripts/research-pipeline.ps1` 的 `Wait-While`，網站顯示「等待中」與原因（D-035）。
- 每個流程結尾的全部重算（統計、名單、驗證期、前向、看板）同時只跑一個；排隊中的流程共用排隊後才開始的那一次，不靠猜「資料有沒有變」跳過（`research/shared_steps.py`）；比較晚跑完的舊看板不蓋過新看板（D-025）。

### 資源

- 研究流程與每個研究步驟用最低優先權（Idle：`scripts/start-research.ps1` 建立時、`scripts/research-pipeline.ps1` 開頭設定，子程序繼承）。網站 web／api、worker（13:50 收盤表、盤後紀錄）與盤中的 `liveflow` 維持一般——被拖慢會記到錯的時間點。16:00 核對（`invariants.priority_check`）（D-025）。
- 能放顯示卡的計算（大規模搜尋、深度學習）用顯示卡版本，不在 CPU 上開；逐筆模擬的批次同時最多兩個程序（`Wait-ForSimulationSlot`）（D-036）。
- 記憶體（94.9 GB，11/18 起）：每個步驟開始前 `Wait-ForMemory`（深度學習訓練 24 GB 可用、加上櫃的 dl-2.2.x 40 GB、其他 16 GB；兩個深度學習訓練不同時跑；其他步驟只等剛開始 15 分鐘內的訓練——11/27 量過 dl-5.0.0 訓練穩定佔 19.5 GB、不再長）；重播大量帳戶或規則的程式不把每個規則的大陣列一直留在記憶體；16:00 核對過去 24 小時沒有用完（D-036）。
- 磁碟：每步候位前後檢查 C 槽，低於 30 GiB 每分鐘重查，候位後不足就釋放本流程預留再排；低於 16:00 的 50 GiB 標準記警告，餘量查 `instance/research/logs/*-pipeline.log`。

### 檢查

- 每一項需求檢查都拿「應該是什麼」比「實際是什麼」；日期從交易所日曆算（`invariants.due_session`），不從被檢查的資料自己算；新檢查先讓它在壞掉的狀況下不通過（測試）；16:00 沒過的項目當天處理（D-034）。

## 服務與部署（`docs/rules/services.md`）

### 主機上的其他專案

- 主機同時執行其他專案：VectorDB（5001 與其 Tunnel）、AutoLayout（4173）、YtSummary（8001）及其他 `cloudflared` 程序。只操作核對過的本專案程序；動到共用的服務（DBQdrant、Home、cloudflared）前先看會不會影響其他專案（D-024）。
- 操作本專案服務前核對：PID、命令列（要有本專案 `.venv\Scripts` 底下 `quant-web.exe`、`quant-api.exe` 或 `quant-worker.exe` 的完整路徑）、port（5000、8000）。聽 port 的是它開出的 `python.exe`，和 VectorDB（5001）是同一個執行檔，只看執行檔分不出來。無法確認身分時先蒐集證據，不要停止程序。
- 專案在 `C:\Dev\StockResearch`；16:00 核對（`invariants.placement`）（D-024）。

### 啟停與部署

- 啟停一律用腳本，不要直接結束程序：
  - `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop-services.ps1`：先以停止旗標請監督程序關閉服務，再以完整執行檔路徑核對並結束殘留程序樹，最後確認 5000／8000 已釋放。13:30–14:40（台北）預設拒絕執行；15:14–15:50（研究資料更新、前向紀錄、個股快照）與 worker 有登錄中的工作在跑時（例如 12:40 盤後單暖身、14:40 新聞、18:20 議題、19:40 分 K（可能跑 30 小時）、21:30 籌碼、21:45 新聞評分、22:45 重訓、週日 04:30 測試）也拒絕，`-DuringWorkerJob` 可略過（2026-10-06 曾在 14:41 部署而打斷新聞收集）。部署前先看研究頁「執行中的程式」。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start-services.ps1`：觸發 Windows 排程工作 `StockResearchLocalServices`（登入時也會自動執行），服務因此脫離終端機與 AI 工具工作階段；等待 web、api 健康檢查通過並列出 PID。
- 監督程序 `scripts/run_local_services.ps1` 同時只允許一個；PID 檔在 `.runtime\services\`，紀錄在 `instance\supervisor.log`，服務日誌為 UTF-8（`instance\*.stderr.log`）。
- 服務從 `.venv\Lib\site-packages` 執行已安裝的套件。部署程式變更一律用 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\deploy.ps1`（先問現在能不能停 → 舊網站照常服務時用新版程式算好頁面要用的資料，要幾分鐘 → 停止 → 清掉 `build\lib`（不清會把已移除的模組裝回去，12/07）→ `pip install .` → 匯入檢查 → 版本不同就重算 → 啟動；不用 editable 安裝）。不要在服務執行中直接 `pip install`：2026-09-30 曾因此把套件移除一半，服務反覆啟動失敗。
- 頁面資料按程式版本分資料夾（`instance\research\cache\ready\<版本>`，`dashboard/warm.py`），所以更新或重開後第一次點就是讀的，不是現算（11/26 以前首頁要等 30 秒，D-061）；網站紀錄出現 `made inside the page` 就是沒讀到。知識搜尋的模型在啟動 20 秒後背景載入；部署腳本啟動後自己做一次搜尋，模型讀進記憶體才算完成（11/27：剛更新完的第一次搜尋要等 24 秒）。

### 外網與驗收

- 發布到 Cloudflare：本專案專屬 Tunnel，網域 `pimi-sunsun.com`。外網登入用 Home SSO（`home.pimi-sunsun.com`，Google 登入、只允許擁有者；`dashboard/cloudflare_access.py`、`.runtime/home-sso.json`），沒登入的請求被拒；`AUTH_MODE=cloudflare-access` 時監督程序才會開 Tunnel（D-005）。
- 每輪交付在本機（`http://127.0.0.1:5000`）以瀏覽器驗收內容，再跑 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\check-public.ps1` 確認外網：本專案 Tunnel 已連線，公開網址由 Home SSO 把關、沒登入的資料請求被拒（Tunnel 轉送的就是這個本機來源）。記錄時間與證據（D-042）。

## 網頁介面（`docs/rules/ui.md`）

### 頁面結構

- 導覽依研究的類型分類，研究的每一頁直接列在自己的類別下面，不用一個「研究」統包：首頁；策略研究（研究總覽、選手池、策略角色）；每天的單；模型與訊號；市場（議題、市場總覽、盤中資金流、查個股）；問與紀錄；我的帳戶（上線以後：持倉、計畫）；系統與文件。清單只寫在 `v2/_nav.html` 的 `nav_sections`：側欄、手機底部列（首頁、研究、今天的單、選手池、全部）、`/menu`、頁內的同類頁列都讀它。新頁面先決定它是哪一類的研究。只合併真的重複的內容（同一份資料兩處各一份），不為了減少數量而併（D-047；議題的做法照 D-004）。
- 研究總覽是唯一的策略總表；前向觀察只在每個策略自己的頁面（研究導覽沒有「前向觀察」分頁，舊網址導回總覽）。任何新頁面都先問：使用者是不是從總覽點策略進來的（D-021）。
- 研究頁以策略為中心（D-019）：每個策略一個固定編號（第一次登錄的試驗編號，重跑不變；`research/numbers.py`），每一頁的規則名稱前面都有 #編號，`/research/no/<編號>` 直接開；規則頁共用一個標頭（研究總覽 › 類別 › #編號、輸入編號開啟、回測表現／前向觀察兩個分頁）；前向帳戶每一筆交易都列買進價、賣出價與當天開盤／收盤；研究頁先給背景每 5 分鐘算好的結果，不在開頁時重算。16:00 實際開研究總覽、規則頁、前向頁，量時間（超過 3 秒算沒過，D-055），核對編號與買進價／賣出價欄位。

- 首頁（今日）的第一個分頁是「從這裡開始」：一句話說這個平台做什麼、研究六步每步一個數字（點了開那一步的頁）、今天的狀態（資料、前向、16:00 紅燈、在跑的程式）、議題燈號；數字讀和其他頁同一個函式（`dashboard/v2.py` `start_view`）。今日、持倉、計畫在沒有可以上線的規則以前，頁首寫「上線以後才會用到」，空狀態連到研究（D-046 第 9 項）。
- 規則怎麼稱呼：固定編號加短名（`research/short_name.py`，樣板 `{{ name|short }}`），完整名稱放規則頁「規則內容」與滑鼠提示；頁面只印固定編號（`rule_link`），任何一次重跑的試驗號輸入編號框也開得到那個規則（D-019、D-046 第 9 項；11/14 儀表板印的 #34653 打不開）。
- 同一個問題全站一個數字：前向與「當月可用」兩種錢都列（已拿到的錢、兩邊當天都賣掉），「可用」與 T0 一樣要兩種都不輸；標明是哪一種錢、算到哪一天；和 0050 比一律寫「是 0050 的幾倍」或差幾元、幾個百分點。回答同一個問題的數字在樣板標 `data-figure`／`data-value`，16:00 核對首頁、研究總覽、策略角色寫的一樣（`invariants.same_figures`；D-046 第 9 項）。
- 表格在 1366 px 也放得進卡片：文字欄有最小寬度，長說明放在那一列下面一行（`tr.row-note`），不放成一欄；手機上超過 25 列的卡片清單一次顯示 20 列（11/14：前向「每一筆交易」一列 1,206 px 高）。圖有金額與日期刻度（`v2/_chart.html`），滑鼠或手指移上去看那一天的數字。
- AI 是每頁右下角的對話小視窗，後端做到哪一步即時寫在視窗裡，錯誤也寫在裡面（D-058）。策略出現的每個地方都寫得出具體參數（排名、持有幾檔、多久換、停損設多少、否決、成本），不只寫名字；首頁與總覽寫出現在有幾個 T0、有沒有核准的（D-059）。
- 學習的課程不放在這個平台：每日財經課 2026-12-01 搬到每日知識閱讀器（reader.pimi-sunsun.com 的「財經課程」），`/learn` 只轉過去；不要在這裡再加課程頁（D-063）。

### 研究總覽

- 滿版、以圖為主的儀表板：比較與趨勢一律畫成圖（線圖、長條圖，`research/charts.py`：桌面與手機各畫一份、滑鼠移上去看數字、線尾標名字）；表格只放在浮動視窗裡的清單；任何數字都寫出單位與意思（每年報酬 %、萬元、幾倍），不放沒說明的數字串；說明收進可展開的「怎麼算的」（D-018）。
- 每張「最後有多少錢」的分佈圖（回測兩個賽道、前向帳戶全部賣掉）在柱子下面每一類一列，畫出這一類的分佈、中位數與中間一半，點一列開這一類自己的分佈圖（`research/distribution.py`）；16:00 核對每一類都有一列（D-018）。

### 議題追蹤

- 議題只是提醒，不改策略、不下單；新議題照同一套（追蹤什麼、為什麼、警示線、告警線、來源）加進 `research/issues.py`（D-004）。
- 每個議題一個專案：`/issues` 是專案清單與候選議題，`/issues/<專案>` 各自一頁（要回答的問題、燈號、判讀、圖、門檻、燈號變化）；一個大議題拆成它真正的幾個問題，各自一個專案；專案選擇是 app 式的格子與切換列（D-004、D-019）。
- 每個專案都有手寫的判讀（`research/issue_notes.py`），燈號變了 7 天內重寫，16:00 核對；候選議題寫出為什麼值得追、追什麼、門檻與資料來源，給使用者挑（D-004）。

### 驗收

- 使用者說慢：先自己點遍全站（每個連結與彈窗各點兩次量秒數，`scripts/click-everything.py`），再 profile 找時間花在哪；別的程式、顯示卡、網路只在量到的數字指向它們時才說。中位數 0.3 秒內、第二次點都在 1 秒內、第一次都在 3 秒內；16:00 的檢查開研究總覽、分布與類別彈窗、選手池兩種資金、規則頁、前向頁，3 秒內（D-055）。改介面後跑一次。

- UI 變更實際開頁看桌面 1366 與 1920 px、手機 375 px，像使用者一樣實際點、逐頁讀（單位、相同的列、過期的文字），不是只讀頁面文字；量每張表有沒有超出卡片（`scripts/ui-table-sweep.js`）；看總覽的「正確性核對」。
- 改介面時用 `scripts/preview-site.py` 在 5055 開原始碼的預覽（另一個只讀的網頁程序，不動 5000 的服務、沒有排程、不開視窗），只開頁面、不送表單，做完關掉；驗收仍以部署後的 5000 為準。
- 頁面讀的資料多加欄位時，樣板要在沒有那個欄位時也能顯示（背景程序預先算好的資料、別的程序的快取可能是上一版寫的）；部署後打一次 `/research` 確認是 200（11/12 部署後 500 一分鐘）。

## 資料與資料庫（`docs/rules/data.md`）

### 資料放哪裡

- 應用資料（計畫、持倉、委託、成交、設定）留 SQLite；研究與決策用的台股日線（2026-10-07 起只在研究資料，SQLite 的 `market_bars` 台股日線停在 10/06、待封存）、籌碼、財報、預測、特徵快照、試驗逐日結果存 Parquet（`instance/research/history`）（D-006）。
- 研究知識庫的向量用這台電腦共用的 `C:\Dev\DBQdrant`（`.env` 的 `KNOWLEDGE_QDRANT_URL`、collection `stockresearch_knowledge_bge_m3_v1`），不放在專案裡（D-024）。
- 備份放專案自己的位置（`instance/backups`）；`D:\StockResearch-data`（大的研究資料、測試暫存、舊的資料庫備份 `old-db-backups`）和每晚第二份研究資料 `D:\StockResearch-backup` 在 D 槽，不用問（D-053、D-054、D-045）；其他磁碟、外部空間或雲端仍要先問使用者（D-026）。
- 大搜尋的結果 `instance\research\scans` 整個是連到 `D:\StockResearch-data\scans` 的連結（12/04，D-053）：程式的路徑不變，新的搜尋直接寫在 D 槽。刪這個資料夾底下的東西就是刪 D 槽的；要拿掉連結只刪連結本身，不用遞迴刪除（`build/scans_to_d.ps1` 的寫法）。
- 作廢的模型副本（`models` 底下 `*.leaky-*`、`*.superseded-*`，程式不讀）在 `D:\StockResearch-data\old-models`（12/06 從 C 槽搬過去，2.1 GB）；以後再留作廢副本直接放那裡。測試暫存不留在 C 槽：`run-tests.ps1` 放 D 槽、每週自動測試跑完刪掉自己的暫存（12/06 清掉 `build` 底下十月留下的 175 個測試暫存資料夾，6.1 GB）。
- 不常讀的歷史資料在 D 槽（D-064），放 `D:\StockResearch-data` 下同名的位置，原路徑留連結、程式不用改：
  - 模型（`models` 底下）：舊世代 `gbm-1.0.0`～`1.4.0`、`gbm-2.0.0`～`2.6.0`、`gbm-2.13.1`～`2.13.3`；沒有前向帳戶在用的 `gbm-2.8.0`、`gbm-2.13.0`～`2.21.0`、`dl-5.0.0`～`7.1.0`；很少帳戶在用的 `gbm-2.10.0`、`gbm-2.11.0`；`models_long`。
  - `predictions`、`instance\archive\legacy`；`history\raw\twse_stock_all` 的 2004～2024；`history\raw\finmind` 的 `branches`（73 萬個小檔）、`govbank`、`TaiwanStockKBar`、`TaiwanStockPrice`、`TaiwanStockPriceAdj`、`TaiwanStockPriceLimit`、`TaiwanStockLoanCollateralBalance`、`TaiwanStockMarginMaintenance`、`TaiwanStockBrokerDailyConcentration`。
  - 分點重建快取 `history\branches` 及 `history\raw\finmind` 的 `TaiwanStockHoldingSharesPer`、`TaiwanStockMarginPurchaseShortSale`、`TaiwanDailyShortSaleBalances`、`TaiwanStockInstitutionalInvestorsBuySell`、`TaiwanStockShareholding`。原路徑保留連結，每日訊號及正式帳戶仍在 C 槽。
  - 十月、十一月的一次性量測檔（原本在 `build`）在 `D:\StockResearch-data\build-old`，沒有留連結。
- 要再搬：先看檔案最後讀取時間和誰會讀。D 槽讀一個小檔 5～30 毫秒、閒置 20 分鐘會停轉，網頁與盤後流程會讀的不搬；D 槽和第二份備份是同一顆硬碟，不能重做的（試驗登錄、報告、前向紀錄、資料庫）留 C 槽。跑 `scripts/move-to-d.ps1 -Folders <instance 底下的路徑>`（複製、核對數量與位元組、建連結、抽樣比對內容，才刪 C 槽的；有程式開著的那次不換）；拿掉連結只刪連結本身。
- 前向帳戶在用的 11 個舊模型也在 D 槽（使用者要求）：12/06 量，不經記憶體快取全部讀一次 71 秒；12:40 的盤後單暖身會先讀過。盤後單變慢時先看這裡。
- 一次只跑一支會載入整份全市場資料的量測程式（12/04：同時三支加兩個重跑，系統分頁檔在 C 槽長到 57 GB、重開機才縮，研究流程每一步要的 30 GB 因此不夠）。
- 下載的原始檔（FinMind、證交所、櫃買、集保等）是 `instance/research/history/raw` 底下的 JSON.gz 一般檔案，不在資料庫裡。本機的 PostgreSQL（`C:\Dev\DBPostgreSQL`）本專案不用：`DATABASE_URL` 是 sqlite，程式有支援 PostgreSQL 的寫法但沒遷移過。
- C 槽是 NVMe SSD（快、快滿了），D 槽是硬碟 HDD（3.7 TB、較慢：11/21 量，一次資料庫提交 280 毫秒、C 槽 2.6 毫秒，常寫的 SQLite 留 C 槽）；資料庫、服務、程式碼的位置不變（D-053）。
- 美股交易日曆照紐約交易所的假日規則（`market_calendar/nyse.py`；原本只算週一到週五，11/27 感恩節隔天的美股資料工作因此失敗）；交易所臨時宣布的休市要加進裡面的 `ONE_OFF`。

### 資料庫安全

- 主資料庫 `instance/quant_platform.db`（不到 1 GiB，WAL 模式）。任何結構變更、大量刪除或 VACUUM 前：停止 worker 與 web → 確認無其他寫入者 → 建立完整備份並記錄路徑 → 執行 → 驗證 → 在開發歷程記錄回復方式。
- 每日備份 03:00 寫到 `instance/backups/daily/`，03:30 複製到 `D:\StockResearch-backup\db`（留 7 份）；兩邊逐位元組相同，C 槽才只留最近 2 份（`research/mirror.py`，D-064；D 槽那份沒成功時 C 槽留 7 份）。每日規則的統計檔同樣只留最近 10 份在 C 槽；一次性的舊備份（精簡、VACUUM 前留的）搬到 `D:\StockResearch-data\old-db-backups`（D-054），要還原從那裡複製回來。手動備份與演練：`.\.venv\Scripts\python.exe scripts\database_backup.py run|status|drill`。
- 還原正式檔：`stop-services.ps1` → 把 `instance\quant_platform.db`（及 `-wal`、`-shm`）移到 `instance\backups\` 並加上時間後綴（不刪除）→ 複製選定的備份檔為 `instance\quant_platform.db` → `start-services.ps1` → 系統頁確認行情日期與備份狀態 → 在開發歷程記錄。

### 測試資料

- 測試一律用暫存資料庫；`tests/conftest.py` 會讓開啟 `instance/quant_platform.db` 的測試直接失敗。模組不可在 import 時建立容器或連線資料庫。

