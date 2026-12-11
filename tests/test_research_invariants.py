"""2026-10-20: the owner's decisions checked as code (research/invariants.py)."""
import json
from datetime import date
from pathlib import Path

from quant_platform.research import invariants
from quant_platform.research.daily import DailyRule


def test_an_account_whose_rule_differs_from_the_months_list_is_caught(tmp_path):
    graded = DailyRule(name="a", factors={"trend_200": 1.0})
    converted = DailyRule(name="a、月線上續抱", factors={"trend_200": 1.0}, hold="trend")
    folder = tmp_path / "forward" / "stocks"
    folder.mkdir(parents=True)
    accounts = [{"rule_hash": rule.rule_hash, "name": rule.name, "rule": rule.canonical(), "kind": "daily",
                 "since": "2026-09-01", "initial": 300_000, "monthly": 10_000} for rule in (graded, converted)]
    (folder / "tracked.json").write_text(json.dumps(accounts, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "rolling").mkdir()
    (tmp_path / "rolling" / "2026-08-31.json").write_text(json.dumps({"graded": [
        {"rule_hash": graded.rule_hash, "passed": True}]}), encoding="utf-8")
    checks = {item["name"]: item for item in invariants.run(tmp_path, date(2026, 10, 20))}
    same = checks["前向帳戶的規則和每月名單上評過分的一模一樣（平台不轉換任何設定）"]
    assert not same["ok"] and "a、月線上續抱" in same["detail"]
    assert checks["前向帳戶沒有 0050"]["ok"] and checks["前向帳戶從當月截止日隔天起算"]["ok"]
    assert checks["前向帳戶現金流是 30 萬＋每月 1 萬"]["ok"]
    accounts[0]["since"] = "2026-10-01"
    (folder / "tracked.json").write_text(json.dumps(accounts, ensure_ascii=False), encoding="utf-8")
    assert not {item["name"]: item for item in invariants.run(tmp_path, date(2026, 10, 20))}["前向帳戶從當月截止日隔天起算"]["ok"]
    tile = invariants.tile({"at": "2026-10-20T16:00:00", "checks": list(checks.values())})
    assert tile["badge"] == "badge--bad" and "不符" in tile["state"]


def test_an_account_paid_a_month_it_started_after_is_caught(tmp_path):
    from datetime import timedelta

    import pyarrow as pa
    import pyarrow.parquet as pq

    rule = DailyRule(name="LLM", factors={"llm_trader": 1.0})
    folder = tmp_path / "forward" / "stocks"
    folder.mkdir(parents=True)
    (folder / "tracked.json").write_text(json.dumps([{"rule_hash": rule.rule_hash, "name": rule.name, "kind": "daily",
                                                      "rule": rule.canonical(), "since": "2026-10-20",
                                                      "initial": 300_000, "monthly": 10_000}]), encoding="utf-8")
    calendar = [date(2026, 9, 1) + timedelta(days) for days in range(50)]
    (tmp_path / "history" / "daily").mkdir(parents=True)
    pq.write_table(pa.table({"date": calendar}), tmp_path / "history" / "daily" / "0050.parquet")
    name = "前向帳戶實際投入＝啟動 30 萬＋每月 5 日 1 萬（照交易日曆）"

    def paid(amount):
        (folder / "log.jsonl").write_text(json.dumps({"date": "2026-10-20", "rule_hash": rule.rule_hash,
                                                      "contributed": amount, "cash": amount, "value": amount,
                                                      "holdings": []}) + "\n", encoding="utf-8")
        return {item["name"]: item for item in invariants.run(tmp_path, date(2026, 10, 20))}[name]["ok"]

    assert not paid(310_000)                    # October's 1 萬 on the 20th: the 5th had passed
    assert paid(300_000)


def test_a_rule_graded_t0_before_the_first_possible_day_is_caught(tmp_path, monkeypatch):
    from quant_platform.research import daily
    from quant_platform.research.registry import TrialRegistry

    (tmp_path / "forward" / "stocks").mkdir(parents=True)
    (tmp_path / "forward" / "stocks" / "tracked.json").write_text("[]", encoding="utf-8")
    TrialRegistry(tmp_path / "trials.jsonl").register(kind="candidate", period="recent", spec_hash="h", spec_name="早到的",
                                                       input_hash="h", data_fingerprint="x", metrics={})
    name = "11/30 以前沒有規則被標成 T0"          # the 60th session from 9/1 (使用者 2026-10-23：叫你要浮動的)
    monkeypatch.setattr(daily, "tier", lambda metrics, forward=None: ("T0 候選", ""))
    assert {item["name"]: item for item in invariants.run(tmp_path, date(2026, 10, 21))}[name]["ok"]
    monkeypatch.setattr(daily, "tier", lambda metrics, forward=None: ("T0", ""))
    found = {item["name"]: item for item in invariants.run(tmp_path, date(2026, 10, 21))}[name]
    assert not found["ok"] and "1 個" in found["detail"]
    assert not {item["name"]: item for item in invariants.run(tmp_path, date(2026, 11, 27))}[name]["ok"]
    assert {item["name"]: item for item in invariants.run(tmp_path, date(2026, 11, 30))}[name]["ok"]


def test_the_latest_trade_audit_must_be_clean(tmp_path):
    (tmp_path / "forward" / "stocks").mkdir(parents=True)
    (tmp_path / "forward" / "stocks" / "tracked.json").write_text("[]", encoding="utf-8")
    folder = tmp_path / "audit"
    folder.mkdir()
    name = "最新的交易規則稽核 0 違規（8 天內）"

    def checked():
        return {item["name"]: item for item in invariants.run(tmp_path, date(2026, 10, 21))}[name]

    assert not checked()["ok"] and "沒有稽核紀錄" in checked()["detail"]
    (folder / "trade-audit-1.json").write_text(json.dumps({"rules": [{}], "orders": 10, "violation_counts":
                                                           {"turnover": 3}}), encoding="utf-8")
    assert not checked()["ok"]
    (folder / "trade-audit-2.json").write_text(json.dumps({"rules": [{}], "orders": 10, "violation_counts": {}}),
                                               encoding="utf-8")
    assert checked()["ok"]


def test_the_news_and_the_second_copy_are_checked(tmp_path, monkeypatch):
    """2026-10-22: the previous session's news on disk; the copy on the other disk done within two days."""
    import pandas as pd

    (tmp_path / "forward" / "stocks").mkdir(parents=True)
    (tmp_path / "forward" / "stocks" / "tracked.json").write_text("[]", encoding="utf-8")
    (tmp_path / "history" / "daily").mkdir(parents=True)
    pd.DataFrame({"date": [date(2026, 10, 20), date(2026, 10, 21), date(2026, 10, 22)], "close": [1.0, 1.0, 1.0]}).to_parquet(
        tmp_path / "history" / "daily" / "TAIEX.parquet", index=False)
    news = tmp_path / "history" / "raw" / "finmind" / "TaiwanStockNews"
    (news / "20261020").mkdir(parents=True)

    def checked(name):
        return {item["name"]: item for item in invariants.run(tmp_path, date(2026, 10, 22))}[name]

    assert not checked("新聞收到前一個交易日")["ok"]
    (news / "20261021").mkdir()
    assert checked("新聞收到前一個交易日")["ok"]
    copy = "研究資料第二份備份（另一顆硬碟，2 天內）"
    monkeypatch.delenv("RESEARCH_MIRROR_DIR", raising=False)        # 2026-10-24: no second disk set, no check
    assert copy not in {item["name"] for item in invariants.run(tmp_path, date(2026, 10, 22))}
    monkeypatch.setenv("RESEARCH_MIRROR_DIR", "E:/elsewhere")
    assert not checked(copy)["ok"]
    (tmp_path / "jobs").mkdir()
    (tmp_path / "jobs" / "1.json").write_text(json.dumps({"name": "研究資料第二份備份（另一顆硬碟）", "status": "done",
                                                         "started_at": "2026-10-22T03:30:00+08:00"}), encoding="utf-8")
    assert checked(copy)["ok"]
    assert not checked("本月的每月名單存在")["ok"]


def test_the_worker_skips_the_checks_on_a_closed_day(tmp_path, monkeypatch):
    """2026-10-23 (颱風休市): no news or forward records are due on a closed day, so nothing to check or notify."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from quant_platform.config import Settings
    from quant_platform.container import build_container
    from quant_platform.scheduler.runner import check_invariants

    container = build_container(Settings(database_url=f"sqlite:///{tmp_path / 'r.db'}"))
    container.market_calendar.add_manual_closure(date(2026, 10, 23), "颱風休市")
    ran = []
    monkeypatch.setattr(invariants, "run", lambda *args, **kwargs: ran.append(args) or [])
    monkeypatch.setattr(invariants, "save", lambda *args, **kwargs: None)
    zone = ZoneInfo("Asia/Taipei")
    assert check_invariants(container, datetime(2026, 10, 23, 16, 0, tzinfo=zone)) is None and not ran
    assert check_invariants(container, datetime(2026, 10, 22, 16, 0, tzinfo=zone)) == [] and len(ran) == 1


def test_a_window_the_project_opened_is_caught(tmp_path):
    """2026-10-23 (AGENTS.md：背景程式不開視窗): a console titled with the project's .venv, or any window of its own
    programs, fails the check; the owner's own windows do not."""
    root = tmp_path / "proj"
    research = root / "instance" / "research"
    (research / "forward" / "stocks").mkdir(parents=True)
    (research / "forward" / "stocks" / "tracked.json").write_text("[]", encoding="utf-8")
    name = "桌面沒有本專案開出的視窗"
    windows = [{"title": "Claude", "class": "Chrome_WidgetWin_1", "pid": 1, "path": r"C:\Apps\claude.exe"},
               {"title": "Windows PowerShell", "class": "ConsoleWindowClass", "pid": 2, "path": r"C:\Windows\System32\conhost.exe"}]

    def found():
        return {item["name"]: item for item in invariants.run(research, date(2026, 10, 23), windows=windows)}[name]
    assert found()["ok"] and found()["detail"] == "沒有"
    windows.append({"title": str(root / ".venv" / "Scripts" / "python.exe"), "class": "ConsoleWindowClass", "pid": 3,
                    "path": r"C:\Windows\System32\conhost.exe"})
    assert not found()["ok"] and "PID 3" in found()["detail"]
    windows[-1] = {"title": "", "class": "TkTopLevel", "pid": 4, "path": str(root / ".venv" / "Scripts" / "pythonw.exe")}
    assert not found()["ok"] and "PID 4" in found()["detail"]


def test_an_interrupted_or_dead_pipeline_is_caught(tmp_path):
    """2026-10-24 (10-23 03:27 a restart stopped half of the branch download unnoticed for 36 hours): a pipeline record
    "interrupted", or "running" without its process, fails the check; "done" and a live "running" do not."""
    import os

    (tmp_path / "forward" / "stocks").mkdir(parents=True)
    (tmp_path / "forward" / "stocks" / "tracked.json").write_text("[]", encoding="utf-8")
    folder = tmp_path / "pipelines"
    folder.mkdir()
    name = "研究流程沒有中斷了沒恢復的"

    def write(record_name, status, pid):                  # started now: a live PID is this test's own process
        from datetime import datetime
        from zoneinfo import ZoneInfo

        started = datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%dT%H:%M:%S")
        (folder / f"{record_name}.json").write_text(json.dumps({"name": record_name, "pid": pid, "status": status,
                                                                "started_at": started}), encoding="utf-8")

    def found():
        return {item["name"]: item for item in invariants.run(tmp_path, date(2026, 10, 24), windows=[])}[name]
    write("ok", "done", 0)
    write("alive", "running", os.getpid())
    assert found()["ok"], found()["detail"]
    write("fmdaily_a", "interrupted", 0)
    assert not found()["ok"] and "fmdaily_a（中斷" in found()["detail"]
    write("fmdaily_a", "done", 0)
    write("fmdaily_b", "running", 999999)
    assert not found()["ok"] and "fmdaily_b（程序已不在" in found()["detail"]


def test_placement_flags_the_user_folder_and_embedded_vectors(tmp_path):
    """2026-10-26 (使用者：不要再放在皮咪資料夾下；向量資料庫吃 DBQdrant)."""
    import json

    home = tmp_path / "home"
    root = home / "Project" / "StockResearch"
    research = root / "instance" / "research"
    (research / "knowledge").mkdir(parents=True)
    assert invariants.placement(root, research, str(home)) == ["專案還在使用者資料夾（" + str(root) + "）"]
    (research / "knowledge" / "vectors.json").write_text(json.dumps({"collection": "a", "server": False}), encoding="utf-8")
    assert len(invariants.placement(tmp_path / "Dev" / "StockResearch", research, str(home))) == 1
    (research / "knowledge" / "vectors.json").write_text(json.dumps({"collection": "b", "server": True}), encoding="utf-8")
    assert invariants.placement(tmp_path / "Dev" / "StockResearch", research, str(home)) == []


def test_a_rule_whose_latest_result_is_an_older_engine_is_listed(tmp_path):
    """2026-10-27: the pool showed #2189 as a T0 candidate from engine 1.2.0 while the October list (1.5.0) had it T3."""
    from quant_platform.research.daily import ENGINE_VERSION, stale_engine
    from quant_platform.research.registry import TrialRegistry

    (tmp_path / "reports").mkdir()
    registry = TrialRegistry(tmp_path / "trials.jsonl")
    for number, (engine, half) in enumerate((("daily-1.2.0", False), (ENGINE_VERSION, False), ("daily-1.1.0", True))):
        rule = DailyRule(name=f"規則{number}", factors={"trend_200": 1.0}, top=20 + number,
                         **({"core": 0.5} if half else {}))
        (tmp_path / "reports" / f"r{number}.json").write_text(json.dumps({"spec": rule.canonical()}), encoding="utf-8")
        registry.register(kind="candidate", period="recent", spec_hash=rule.rule_hash, spec_name=rule.name,
                          input_hash=f"i{number}", data_fingerprint="f", metrics={"engine": engine}, report_file=f"r{number}.json")
    assert [rule.name for rule in stale_engine(tmp_path)] == ["規則0"]               # the 0050 half is not a strategy
    from quant_platform.research.daily import stale_results

    assert stale_results(tmp_path) == 1          # 2026-11-04: round fourteen's guard waits for 規則0 only, never the half
    registry.register(kind="candidate", period="recent", spec_hash=stale_engine(tmp_path)[0].rule_hash, spec_name="規則0",
                      input_hash="i9", data_fingerprint="f", metrics={"engine": ENGINE_VERSION}, report_file="r0.json")
    assert stale_engine(tmp_path) == []


def test_the_trading_page_names_the_engine_and_is_on_the_project_list(tmp_path):
    """2026-10-28 (使用者：專案資訊有把所有的交易事項需知、開發需知、規則寫清楚嗎)."""
    from quant_platform.research.daily import ENGINE_VERSION

    assert "沒有 docs/trading_rules.md" in invariants.trading_page(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "trading_rules.md").write_text("現行引擎：**daily-0.0.1**", encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("x", encoding="utf-8")
    assert any("引擎版本" in item for item in invariants.trading_page(tmp_path))
    (tmp_path / "docs" / "trading_rules.md").write_text(f"現行引擎：**{ENGINE_VERSION}**", encoding="utf-8")
    assert invariants.trading_page(tmp_path) == []
    project = Path(__file__).resolve().parents[1]
    assert invariants.trading_page(project) == []                 # the repository's own page and list


def test_the_research_pages_are_opened_and_timed(monkeypatch):
    """2026-10-28 (使用者：研究的載入也太慢了吧；每一筆交易都要顯示買入的價格跟賣出的價格); 2026-11-21 (使用者：整個 UI 非常
    慢，點什麼都很慢): the windows the overview opens and the pool are opened and timed too - the check had timed three pages
    while those took 4-6 s and 40 s a click."""
    import io
    import urllib.parse
    import urllib.request

    family = urllib.parse.quote("多因子")
    bodies = {"/research": '<button data-family="多因子">', "/research/rules/h": '<span class="rule-no">#1</span>',
              "/research/forward/h": '<span class="rule-no">#1</span> 買進價',
              "/research/distribution?track=recent": "ok", f"/research/distribution?track=recent&family={family}": "ok",
              "/research/pool": "ok", "/research/pool?basis=dca": "ok"}
    opened_paths = []

    def opened(url, timeout=0):
        path = url.split("5000", 1)[1]
        opened_paths.append(path)
        return io.BytesIO(bodies[path].encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", opened)
    found = invariants.research_pages("http://127.0.0.1:5000", "h")
    assert found == ["前向頁沒有「賣出價」"]
    assert sorted(opened_paths) == sorted(bodies)                    # the windows and the pool, not only the three pages
    bodies["/research/forward/h"] += " 賣出價"
    assert invariants.research_pages("http://127.0.0.1:5000", "h") == []
    slow = invariants.research_pages("http://127.0.0.1:5000", "h", limit=-1.0)
    assert slow[0].startswith("研究總覽 ")
    assert [item.rsplit(" ", 2)[0] for item in slow] == ["研究總覽", "類別視窗", "分布視窗", "選手池", "選手池（定期定額）", "規則頁", "前向頁"]



def test_a_research_process_above_the_idle_priority_is_caught(tmp_path):
    """2026-10-29 (使用者：你他媽當我電腦資源很多是不是): research and worker at the idle class; the pages may be normal."""
    root = str(tmp_path.parent.parent)
    rows = [{"pid": 1, "priority": 4, "command": f"{root}\\.venv\\Scripts\\python.exe -m quant_platform.research forward"},
            {"pid": 2, "priority": 8, "command": f"{root}\\.venv\\Scripts\\quant-web.exe"},
            {"pid": 3, "priority": 8, "command": "C:\\Other\\UnrealBuildTool.exe"},
            {"pid": 4, "priority": 8, "command": "python.exe -m quant_platform.research scan-full --phase b"}]
    rows.append({"pid": 5, "priority": 8, "command": f"{root}\\.venv\\Scripts\\quant-worker.exe"})
    rows.append({"pid": 6, "priority": 8, "command": "python.exe -m quant_platform.research live-flow"})
    assert [item["pid"] for item in invariants.greedy(rows, tmp_path.parent.parent)] == [4]
    found = invariants.priority_check(rows, tmp_path.parent.parent)
    assert found["name"] == "本專案的研究程式都用最低優先權" and not found["ok"] and "PID 4" in found["detail"]
    assert invariants.priority_check([row for row in rows if row["pid"] != 4], tmp_path.parent.parent)["ok"]


def test_a_day_the_machine_ran_out_of_memory_is_caught(tmp_path):
    """2026-10-28: seven times; a forward, two boards, a training and the full search died."""
    name = "過去 24 小時記憶體沒有用完"
    events = [{"time": "10/28 21:28", "program": "python.exe", "pid": 32120, "gb": 36.0}]
    found = {item["name"]: item for item in invariants.run(tmp_path, date(2026, 10, 29), windows=[], memory=events)}[name]
    assert not found["ok"] and "PID 32120" in found["detail"] and "36.0 GB" in found["detail"]
    assert {item["name"]: item for item in invariants.run(tmp_path, date(2026, 10, 29), windows=[], memory=[])}[name]["ok"]


def test_the_project_is_found_by_its_full_path_not_a_dot(monkeypatch, tmp_path):
    """2026-10-30: the 16:00 check passed the project as "." (a relative research folder) — "." is in every title and
    command line, so it flagged 202 of the machine's processes (sihost.exe, svchost.exe, …) and a PowerShell window
    titled with powershell.exe. The folder is resolved; only the project's own programs count: not the assistant's
    shells or the Tunnel whose credentials sit in the folder."""
    project = tmp_path / "StockResearch"
    (project / "instance" / "research").mkdir(parents=True)
    monkeypatch.chdir(project)
    relative = Path("instance/research").parent.parent                 # Path(".")
    shell = r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe"
    windows = [{"pid": 9, "class": "ConsoleWindowClass", "title": shell, "path": shell}]
    assert invariants.own_windows(windows, relative) == []
    python = str(project / ".venv" / "Scripts" / "python.exe")
    windows.append({"pid": 10, "class": "ConsoleWindowClass", "title": python, "path": ""})
    assert [window["pid"] for window in invariants.own_windows(windows, relative)] == [10]
    rows = [{"pid": 1, "priority": 8, "command": r"C:\WINDOWS\system32\svchost.exe -k UnistackSvcGroup -s CDPUserSvc"},
            {"pid": 2, "priority": 8, "command": "sihost.exe"},
            {"pid": 3, "priority": 8, "command": f"claude.exe --add-dir {project}"},
            {"pid": 4, "priority": 8, "command": f"cloudflared.exe tunnel run --credentials-file {project / '.runtime' / 't.json'}"},
            {"pid": 5, "priority": 8, "command": f"{python} -m pytest tests/test_x.py"},
            {"pid": 6, "priority": 8, "command": f"{python} build/compare_replays.py out.json"},
            {"pid": 7, "priority": 8, "command": f"powershell -File {project / 'scripts' / 'research-pipeline.ps1'} -Name fullscan"},
            {"pid": 8, "priority": 8, "command": f"{python} -m quant_platform.dashboard.warm instance/research"}]
    assert [item["pid"] for item in invariants.greedy(rows, relative)] == [6, 7]


def test_the_paid_tables_must_cover_the_previous_session_while_the_plan_lasts(tmp_path):
    """2026-11-02: the paid tables stopped on 10-21 and nothing caught it for eight sessions."""
    import json as _json
    from datetime import date as _date

    import pandas as pd

    from quant_platform.research import invariants

    research = tmp_path / "research"
    (research / "history" / "daily").mkdir(parents=True)
    pd.DataFrame({"date": [_date(2026, 10, 29), _date(2026, 10, 30), _date(2026, 11, 2)], "close": 1.0}).to_parquet(
        research / "history" / "daily" / "TAIEX.parquet", index=False)
    plan = research / "history" / "raw" / "finmind" / "plan.json"
    plan.parent.mkdir(parents=True)
    plan.write_text(_json.dumps({"limit": 6000, "expires": "2026-11-21"}), encoding="utf-8")
    through = research / "history" / "paid" / "through.json"
    through.parent.mkdir(parents=True)
    tables = ["BranchSignals", "TaiwanStockBlockTrade", "TaiwanStockBrokerDailyConcentration",
              "TaiwanStockGovernmentBankBuySell", "TaiwanStockLoanCollateralBalance", "TaiwanStockMarginMaintenance"]
    through.write_text(_json.dumps({name: "2026-10-21" for name in tables}), encoding="utf-8")
    stale = invariants.paid_check(research, _date(2026, 11, 2))
    assert not stale["ok"] and "應涵蓋到 2026-10-30" in stale["detail"]
    through.write_text(_json.dumps({name: "2026-10-30" for name in tables}), encoding="utf-8")
    assert invariants.paid_check(research, _date(2026, 11, 2))["ok"]
    plan.write_text(_json.dumps({"limit": 6000, "expires": "2026-11-21"}), encoding="utf-8")
    ended = invariants.paid_check(research, _date(2026, 11, 23))             # past the plan's end: the data stopped
    assert not ended["ok"] and "2026-11-21 到期" in ended["detail"] and "停在 2026-10-30" in ended["detail"]
    plan.write_text(_json.dumps({"limit": 600, "expires": "2026-11-21"}), encoding="utf-8")     # what the free plan says
    assert not invariants.paid_check(research, _date(2026, 11, 27))["ok"]
    through.unlink()                                                          # never downloaded: nothing to check
    assert invariants.paid_check(research, _date(2026, 11, 27))["ok"]


def test_the_records_and_the_closes_must_reach_the_exchanges_latest_session(tmp_path):
    """2026-11-03: 11-02's closes and forward records were never written; the check passed on any record at all
    (最新紀錄 2026-10-30), and the session due came from the research data that had stopped too."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    import pandas as pd

    research = tmp_path / "research"
    (research / "forward" / "stocks").mkdir(parents=True)
    (research / "forward" / "stocks" / "tracked.json").write_text("[]", encoding="utf-8")
    (research / "forward" / "stocks" / "log.jsonl").write_text(json.dumps(
        {"rule_hash": "r", "since": "2026-10-01", "date": "2026-10-30", "cash": 0.0, "holdings": [], "value": 0.0,
         "benchmark_value": 0.0, "contributed": 310000.0, "trades_today": []}) + "\n", encoding="utf-8")
    (research / "history" / "daily").mkdir(parents=True)
    pd.DataFrame({"date": [date(2026, 10, 29), date(2026, 10, 30)], "close": 1.0}).to_parquet(
        research / "history" / "daily" / "TAIEX.parquet", index=False)
    zone = ZoneInfo("Asia/Taipei")

    def checked(now):
        found = {item["name"]: item for item in invariants.run(research, now.date(), windows=[], now=now)}
        return found["前向紀錄記到最近的交易日"], found["研究資料的收盤價更新到最近的交易日"]

    records, closes = checked(datetime(2026, 11, 2, 16, 0, tzinfo=zone))
    assert not records["ok"] and "應記到 2026-11-02" in records["detail"]
    assert not closes["ok"] and "最新 2026-10-30" in closes["detail"]
    records, closes = checked(datetime(2026, 11, 2, 10, 0, tzinfo=zone))     # before 15:45 the session before is due
    assert records["ok"] and closes["ok"], records["detail"]
    (tmp_path / "market_calendar").mkdir()                                  # the typhoon day, as the operator records it
    (tmp_path / "market_calendar" / "manual_closures.json").write_text(json.dumps(
        {"closures": [{"date": "2026-10-23", "name": "颱風休市"}]}), encoding="utf-8")
    assert invariants.due_session(research, date(2026, 10, 26), datetime(2026, 10, 26, 17, 0, tzinfo=zone)) == \
        date(2026, 10, 22)                                                   # 10/26 closed, 10/23 the typhoon


def test_a_flow_waiting_more_than_a_day_is_shown(tmp_path, monkeypatch):
    """2026-11-03: regate221 waited for 40 GB of memory from 10-30 09:18 and nothing said so for three and a half days."""
    import os
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from quant_platform.research import jobs

    monkeypatch.setattr(jobs, "_alive", lambda pid, started=None: pid == os.getpid())   # the waiting flow, alive
    (tmp_path / "jobs").mkdir()
    now = datetime.now(ZoneInfo("Asia/Taipei"))

    def wait(name, hours):
        began = (now - __import__("datetime").timedelta(hours=hours)).isoformat(timespec="seconds")
        (tmp_path / "jobs" / f"{name}-wait.json").write_text(json.dumps(
            {"id": f"{name}-wait", "command": f"research-pipeline.ps1 -Name {name}", "pid": os.getpid(),
             "status": "waiting", "started_at": began, "current": "等記憶體：這一步要約 40 GB 可用"}), encoding="utf-8")

    wait("short", 3)
    assert invariants.long_waits(tmp_path, now) == []
    wait("regate221", 90)
    assert ["regate221 等了 90 小時" in line for line in invariants.long_waits(tmp_path, now)] == [True]
    done = json.loads((tmp_path / "jobs" / "regate221-wait.json").read_text(encoding="utf-8"))
    (tmp_path / "jobs" / "regate221-wait.json").write_text(json.dumps({**done, "status": "done"}), encoding="utf-8")
    assert invariants.long_waits(tmp_path, now) == []


def test_the_news_and_paid_tables_are_due_once_their_runs_have_come(tmp_path):
    """2026-11-03: checked at 02:40, the news (collected at 14:40) and the paid tables (07:05) are due for the session
    before yesterday's run; at the 16:00 check, the session before today."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    research = tmp_path / "research"
    research.mkdir()
    zone = ZoneInfo("Asia/Taipei")
    night = datetime(2026, 11, 3, 2, 40, tzinfo=zone)
    assert invariants.collected_due(research, night.date(), night, (14, 45)) == date(2026, 10, 30)
    assert invariants.collected_due(research, night.date(), night, (7, 30)) == date(2026, 10, 30)
    four = datetime(2026, 11, 3, 16, 0, tzinfo=zone)
    assert invariants.collected_due(research, four.date(), four, (14, 45)) == date(2026, 11, 2)
    assert invariants.collected_due(research, four.date(), four, (7, 30)) == date(2026, 11, 2)
    monday = datetime(2026, 11, 9, 0, 40, tzinfo=zone)                # 2026-11-09: Friday's run collected Thursday's
    assert invariants.collected_due(research, monday.date(), monday, (14, 45)) == date(2026, 11, 5)


def test_the_documents_guard_is_a_daily_check(tmp_path):
    """2026-11-11 (使用者：D 要能確保後續文件開發後也要能維持文件的穩定): the documents' guard (docs_guard) is one of the
    16:00 checks — red on a broken copy, green on a good one, and part of every run."""
    import subprocess

    from quant_platform import docs_guard

    def write(name, text):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    write("AGENTS.md", "# 入口\n\n- 研究讀 `docs/rules/research.md`（D-001）。\n")
    write("docs/rules/research.md", "# 研究\n\n- 規則（D-001）。\n")
    write("docs/decisions.md", "# 決定\n\n## D-001 一律 100% 個股\n\n原文。\n")
    write("docs/development_handoff.md", "# 交接\n\n## 當前工作包\n\nD\n\n## 等使用者決定\n\n- 無\n\n## 下一步\n\n- B\n")
    write("docs/research/conclusions.md", "# 現行結論\n")
    write("docs/trading_rules.md", "<!-- 定義：T0 -->\n<!-- 定義：截止日 -->\n<!-- 定義：可以上線 -->\n")
    write("REQUIREMENTS.md", "# 需求\n")
    for name in docs_guard.LAGGING:
        write(name, "# doc\n")
    git = docs_guard._git()
    for args in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "docs"]):
        subprocess.run([git, *args], cwd=tmp_path, check=True, capture_output=True)
    found = invariants.docs_check(tmp_path)
    assert found["ok"], found["detail"]
    write("AGENTS.md", "# 入口\n\n" + "字" * 3000 + "（D-001）`docs/rules/research.md`\n")
    write("docs/development_handoff.md", "# 交接\n\n## 11/10 的重點\n")
    found = invariants.docs_check(tmp_path)
    assert not found["ok"] and "AGENTS.md 3,0" in found["detail"] and "交接檔" in found["detail"]
    assert found["name"] == "文件守門：字數上限、交接檔三欄、定義只一處、決定編號、提到的檔案、路線圖與架構沒落後"
    research = tmp_path / "instance" / "research"
    (research / "forward" / "stocks").mkdir(parents=True)
    names = [item["name"] for item in invariants.run(research, date(2026, 11, 11), windows=[], memory=[], processes=[])]
    assert found["name"] in names


def test_a_step_that_died_of_memory_in_the_last_day_is_red(tmp_path):
    """2026-11-12: Windows' out-of-memory event is written only when the whole machine runs out; seven steps died of
    MemoryError or CUDA out of memory on days the memory check was green."""
    import os
    import time

    name = "過去 24 小時沒有步驟因為記憶體不足而失敗"
    logs = tmp_path / "logs"
    logs.mkdir(parents=True)
    assert invariants.memory_errors(tmp_path) == []
    (logs / "regate221-20261103-1-train.err.log").write_text(
        "Traceback (most recent call last):" + chr(10) + "torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 2.00 GiB",
        encoding="utf-8")
    (logs / "fine-20261103-1-step.err.log").write_text("UserWarning: something harmless", encoding="utf-8")
    old = logs / "old-20261020-1-step.err.log"
    old.write_text("MemoryError", encoding="utf-8")
    os.utime(old, (time.time() - 3 * 86400,) * 2)
    assert invariants.memory_errors(tmp_path) == [{"log": "regate221-20261103-1-train.err.log", "what": "CUDA out of memory"}]
    found = {item["name"]: item for item in invariants.run(tmp_path, date(2026, 11, 12), windows=[], memory=[])}[name]
    assert not found["ok"] and "regate221-20261103-1-train.err.log（CUDA out of memory）" in found["detail"]
    (logs / "regate221-20261103-1-train.err.log").unlink()
    assert {item["name"]: item for item in invariants.run(tmp_path, date(2026, 11, 12), windows=[], memory=[])}[name]["ok"]


def test_a_red_check_says_how_many_days_it_has_been_red(tmp_path):
    """2026-11-12 (problem register P6; AGENTS.md 「16:00 沒過的項目當天處理」): each run replaced the last one's file, so
    nothing said a check had been red for a week — the forward audit's 69 accounts were red from 11-09 and read the
    same every day. Each run is kept (one line) and a red check says since when."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    zone = ZoneInfo("Asia/Taipei")
    red = {"name": "前向帳戶照規則交易", "source": "x", "ok": False, "detail": "69 個"}
    other = {"name": "判讀", "source": "x", "ok": False, "detail": "過期"}
    green = {"name": "備份", "source": "x", "ok": True, "detail": "有"}
    for day, checks in ((9, [red, green]), (10, [red, dict(other, ok=True), green]), (10, [red, green]),      # twice on the 10th
                        (11, [red, other, green]), (12, [red, other, green])):
        invariants.save(tmp_path, [dict(item) for item in checks], datetime(2026, 11, day, 16, 0, tzinfo=zone))
    payload = invariants.latest(tmp_path)
    found = {item["name"]: item for item in payload["checks"]}
    assert (found["前向帳戶照規則交易"]["red_days"], found["前向帳戶照規則交易"]["red_since"]) == (4, "2026-11-09")
    assert (found["判讀"]["red_days"], found["判讀"]["red_since"]) == (2, "2026-11-11")       # green on the 10th
    assert "red_days" not in found["備份"]
    assert len((tmp_path / "invariants-history.jsonl").read_text(encoding="utf-8").splitlines()) == 5
    assert "連續 4 天" in invariants.tile(payload)["detail"]
    # the first run ever (no history): red for one day
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    invariants.save(fresh, [dict(red)], datetime(2026, 11, 12, 16, 0, tzinfo=zone))
    assert invariants.latest(fresh)["checks"][0]["red_days"] == 1


def test_the_pools_end_is_the_months_cutoff(tmp_path, monkeypatch):
    """2026-11-12 (system review of 11-10, root cause 3): the end the pool's backtests run to (daily.RECENT_END) is a
    constant somebody moves by hand each month; left on last month's cutoff, the pool and the month's list are run on
    different periods and nothing says so."""
    from quant_platform.research import daily

    name = "選手池的回測終點是當月的截止日"
    monkeypatch.setattr(daily, "RECENT_END", date(2026, 9, 30))
    found = {item["name"]: item for item in invariants.run(tmp_path, date(2026, 11, 12), windows=[], memory=[])}[name]
    assert found["ok"] and found["detail"] == "2026-09-30"
    found = {item["name"]: item for item in invariants.run(tmp_path, date(2026, 12, 1), windows=[], memory=[])}[name]
    assert not found["ok"] and "回測終點 2026-09-30，當月截止日 2026-10-31" in found["detail"]


def test_the_weekly_watch_of_the_factors_and_models_has_run(tmp_path):
    """2026-11-13 (problem register P7): the decay watch (research/decay.py) ran within 8 days."""
    import json

    name = "因子與模型衰減監控 8 天內算過"
    found = {item["name"]: item for item in invariants.run(tmp_path, date(2026, 11, 13), windows=[], memory=[])}[name]
    assert not found["ok"] and "還沒算過" in found["detail"]
    folder = tmp_path / "decay"
    folder.mkdir()
    (folder / "decay-20261114-073000.json").write_text(json.dumps({"at": "2026-11-14T07:30:00+08:00", "factors": {
        "a": {"verdict": "變弱", "accounts": 3, "label": "a"}, "b": {"verdict": "正常", "accounts": 1, "label": "b"}}}),
        encoding="utf-8")
    found = {item["name"]: item for item in invariants.run(tmp_path, date(2026, 11, 22), windows=[], memory=[])}[name]
    assert found["ok"] and "2 個因子與模型，變弱或反過來了 1 個" in found["detail"]
    found = {item["name"]: item for item in invariants.run(tmp_path, date(2026, 11, 23), windows=[], memory=[])}[name]
    assert not found["ok"]


def test_branch_signals_before_the_year_a_stock_may_be_used_are_red():
    """2026-11-19: a stock covered in 2022 only because it became a top-300 stock in 2024 told the backtest its future."""
    assert invariants.early_branch_rows({"1101": 2022, "1103": 2024}, {"1101": 2022, "1103": 2024}) == []
    assert invariants.early_branch_rows({"1101": 2022, "1103": 2022, "1105": 2023}, {"1101": 2022, "1103": 2024}) == ["1103", "1105"]


def test_accounts_differing_only_before_the_statements_download_are_told_apart():
    """2026-11-20: a rule reading the statements whose recomputation differs only up to 11/13 cannot be checked (the
    numbers then were not kept); differences after it, or in a rule not reading them, still count."""
    rows = [{"differed": 3, "statements": True, "last": "2026-11-13", "first": {"day": "2026-10-01"}},
            {"differed": 9, "statements": True, "last": "2026-11-17", "first": {"day": "2026-10-01"}},   # the path after
            {"differed": 2, "statements": True, "last": "2026-11-18", "first": {"day": "2026-11-16"}},   # began after it
            {"differed": 1, "statements": False, "last": "2026-10-02", "first": {"day": "2026-10-02", "table": {"x": 1}}},
            {"differed": 0, "statements": True, "last": None, "first": None},
            {"differed": 2, "first": {"day": "2026-10-01"}}]                       # an audit from before 11/20
    found = {"rows": rows}
    assert invariants.audit_failures(found) == 3
    text = invariants._audit_split(found)
    assert "無法重算 2 個" in text and "13:50 表和收盤資料不同 1 個" in text and "原因不明 2 個" in text


def test_a_tree_models_features_are_a_rules_input_and_a_deep_models_are_not(tmp_path):
    """2026-11-20: a tree model scores from today's features, so the tables they read are its rules' input."""
    import json

    from quant_platform.research import daily, model

    root = tmp_path / "models"
    tree = root / model.MODELS["ml_gbm_k"]["version"]
    deep = root / model.MODELS["ml_deep2_top"]["version"]
    for folder, features in ((tree, ["eps_growth", "trend_200"]), (deep, ["eps_growth"])):
        folder.mkdir(parents=True)
        (folder / "meta.json").write_text(json.dumps({"features": features}), encoding="utf-8")
    (deep / "deep.npz").write_bytes(b"")
    history = tmp_path / "history"
    assert daily.model_feature_inputs(history, ["ml_gbm_k", "momentum_6"]) == ["eps_growth", "trend_200"]
    assert daily.model_feature_inputs(history, ["ml_deep2_top"]) == []
