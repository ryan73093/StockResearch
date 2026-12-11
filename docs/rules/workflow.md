# 交付與文件

適用：工作包的開始與收尾、文件、測試、commit。指令與原因的細節搜尋 `docs/rules_detail.md`「交付與文件」。

## 工作包

- 一個工作包一個對話：先寫目標、範圍、測試與回復方式，再實作，做到驗收或具體的外部阻礙。
- 使用者問「有什麼問題、哪裡要改」：只讀不改，列清單與建議順序；說哪裡壞了、慢了、不對，或叫你修：直接修（D-061）。
- 開工前看 `git status`、相關測試與服務狀態；保留別人還沒 commit 的變更。
- 回合結束前做到 commit、push，或寫明卡在哪一步；要等就用有時限的等待（D-043）。
- 另開對話做的工作包，開它的對話追到它 commit、部署完；停住就當輪接手（D-043）。
- 狀態不手寫，跑 `python -m quant_platform.research status`；沒核對過的不說做完（D-034）。
- 需求以 `REQUIREMENTS.md` 和使用者最新明確的決定為準；不一樣時先列出差異，照最新的做、改掉舊條文。

## 每種資訊只寫一個地方

| 資訊 | 寫在 |
|---|---|
| 使用者的決定（原話、日期、事故） | `docs/decisions.md` |
| 現在要照做的規則（一條一句） | `AGENTS.md`、`docs/rules/` |
| 做法、路徑、量過的數字 | `docs/rules_detail.md` |
| 需求 | `REQUIREMENTS.md`（修改現行條文） |
| 交易規則；T0、截止日、可以上線的定義 | `docs/trading_rules.md` |
| 階段、工作包、日期表 | `docs/development_roadmap.md` |
| 架構與流程圖 | `docs/system_architecture.md` |
| 當前工作包、等使用者決定、下一步 | `docs/development_handoff.md` |
| 研究的現行結論、判定準則、結果紀錄 | `docs/research/conclusions.md`、`docs/research/criteria.md`、`docs/research/results.md` |
| 一個課題的完整研究報告（檔名帶日期，寫完不改，不是規則） | `docs/research/` |
| 每輪交付、證據、commit | `DEVELOPMENT_HISTORY.md`（最新在最上方） |

## 文件怎麼寫（D-065）

- 規則檔、交接檔、現行結論、需求、交易需知、架構：一條一兩句，只寫現在的；原話、日期、事故、改版經過不寫在裡面。
- 這些檔都有字數與單行上限（`src/quant_platform/docs_guard.py`）；超過就刪不是重點的，不調高上限。
- 內容變了就改那一句，不往上加；過期的（日期已過、做完、被取代）當輪拿掉。
- 交接檔只留還沒做的事，每項一兩行；做完的移到開發歷程。
- 決定做完或整個被取代時，在決定登記簿那一筆加一行「- 狀態：已退役（日期）：原因」，規則檔不再引用它。
- 停用的文件搬進 `docs/archive/`，檔頭寫「已停用」與現行的看哪裡；不留在 `docs/` 最上層。
- 同一段話不貼到第二份文件；要提就寫檔名。

## 收尾

- `DEVELOPMENT_HISTORY.md` 加一筆；交接檔拿掉做完的、換成下一步；更新路線圖狀態與受影響的需求、架構。
- 違反過規則的事件寫進開發歷程（D-015）。
- 跑相關測試與 `tests/test_docs_guard.py`；16:00 的需求檢查每天也跑同一套守門。
- 每個工作包至少一個 commit，作者 Ryan，commit 後直接 push，不改 Git 全域設定（D-041）。
- 工作區是幾個對話共用的：只 commit 自己的檔案，不動別人暫存的變更。

## 使用者的決定怎麼處理

- 新決定當輪加進 `docs/decisions.md`，在 `AGENTS.md` 或 `docs/rules/` 改一句並引用編號（D-015）。
- 能用程式核對的決定加進 `research/invariants.py`（D-015）。
- 不自行對決定開例外；能不能套到別處看原因：原因同樣成立才套（D-015、D-044、D-046）。
- 哪個做法正確、兩條規則衝突聽哪條：自己查證，照「哪個會讓後面的決策失準」定案並寫理由（D-044）。
- 只有要使用者花錢、動他的帳戶或電腦、要不要某個功能才問；一次問清楚、附建議（D-014、D-044）。
- 問的時候寫清楚是哪一天的哪件事、現在怎樣、選了會怎樣，不用編號當題目（D-044）。
- 給使用者的文字講他看得到的現象；工程說法不用，非用不可先解釋（D-010、D-061）。
- 做事途中查到毛病（慢、頁面壞、數字不對）直接修、測、上線再回報，不問「要不要修」（D-061）。

## 測試

- 只用 `scripts\run-tests.ps1` 跑：不帶參數跑全部，帶檔案路徑只跑那些，`-LimitMinutes` 改時限（D-043）。
- 不自己寫啟動檔、不在檔案最上層呼叫 `pytest.main`；會開程序的測試自己開、自己等，等待要有時限。
- `tests/conftest.py` 讓測試的資料庫不等寫入、不讀 `instance\research` 的真資料，這兩項不要拿掉（D-053）。
- Python 變更跑相關測試；階段結束跑全部測試並記錄通過數。

## Windows

- 主要 shell 是 Windows PowerShell 5.1；Git 在 `C:\Program Files\Git\cmd\git.exe`。
- 多行 commit 訊息寫進 UTF-8 無 BOM 的檔案，用 `git commit -F <檔案>`。
- 含 `>`、`<` 或引號的 `python -c` 會被 PowerShell 當成重導向；寫成腳本檔再執行。
