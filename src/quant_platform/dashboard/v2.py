"""New single-user interface (S2-W03): 今日、持倉、計畫、研究、系統.

Each page answers one question and reuses existing services; the legacy
research pages stay reachable from 研究 until S8 retires them.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from quant_platform.application import host_memory
from quant_platform.application.close_availability import SOURCES as CLOSE_SOURCES
from quant_platform.application.actual_account import (
    FLOW_KINDS, ActualAccountError, compare_on, drawdown_alert, stress_scenarios,
)
from quant_platform.application.investment_plan import InvestmentPlanError, parse_plan_form, strategy_name
from quant_platform.application.plan_decision import clamped_date
from quant_platform.research.costs import BROKERS
from quant_platform.research.spec import BASELINES
from quant_platform.application.close_availability import recent_table
from quant_platform.config.settings import PAUSABLE_MODULES
from quant_platform.container import _instance_dir
from quant_platform.research.agent.researcher import agent_status
from quant_platform.research.forward import FORWARD_START, ForwardTracker
from quant_platform.research.forward_board import common_start as forward_common_start
from quant_platform.research.rolling import cutoff_for
from quant_platform.research.robustness import latest as robustness_latest
from quant_platform.research.downside import table as downside_table
from quant_platform.research.legacy_challenger import challenger_view
from quant_platform.research.legacy_challenger import latest_report as latest_challenger
from quant_platform.research.forward import STANDARD_PLAN as FORWARD_PLAN
from quant_platform.research.periods import ResearchGateError
from quant_platform.research.factors import latest as latest_factor_strength
from quant_platform.research.factors import columns as factor_columns
from quant_platform.research.factors import table as factor_table
from quant_platform.research.jobs import JobLog
from quant_platform.research.pool import _svg as value_chart
from quant_platform.research.pool import basis_counts, merge_same, pool_view, rule_detail, yearly_matrix
from quant_platform.research.progress import search_scale
from quant_platform.research.after_close import load as after_close_load
from quant_platform.research.forward_board import load as forward_board_load
from quant_platform.research.forward_board import load_recent as forward_recent_load
from quant_platform.research.hypothesis import items as hypothesis_items
from quant_platform.research.hypothesis import submit as hypothesis_submit
from quant_platform.research.stock_forward import StockForwardTracker
from quant_platform.research.promotion import PromotionPipeline, promotion_limits
from quant_platform.research.weekly import weekly_report
from quant_platform.research.summary import round_summary
from quant_platform.research.reports import latest_reports, latest_stats, report_rows, stock_rule_rows, trial_ranking

logger = logging.getLogger(__name__)
TAIPEI = ZoneInfo("Asia/Taipei")
WEEKDAYS = "一二三四五六日"
READER_COURSE = "https://reader.pimi-sunsun.com/#learn-finance"    # where the daily finance course went (D-063)
def _asset_version() -> str:
    """Follows the stylesheet's content, so a browser fetches the new one after every deploy that changes it
    (2026-10-09: a fixed "2.5.3" kept serving the cached sheet)."""
    try:
        return hashlib.sha256((Path(__file__).parent / "static" / "css" / "v2.css").read_bytes()).hexdigest()[:10]
    except OSError:
        return "2.5.3"


ASSET_VERSION = _asset_version()
THEME_COOKIE = "sr_theme"
THEMES = ("dark", "light")
DOCS = {
    "guide": ("使用教學", "docs/user-guide.md"),
    "roadmap": ("路線圖", "docs/development_roadmap.md"),
    # 2026-10-28 (使用者：專案資訊有把所有的交易事項需知、開發需知、規則寫清楚嗎): the trading rules' one place, and the
    # development rules (REQUIREMENTS §12 had listed AGENTS.md for this page; it was missing)
    "trading": ("交易需知", "docs/trading_rules.md"),
    "agents": ("開發規則（AGENTS.md）", "AGENTS.md"),
    "architecture": ("架構", "docs/system_architecture.md"),
    "requirements": ("需求", "REQUIREMENTS.md"),
    "handoff": ("目前工作（交接）", "docs/development_handoff.md"),
    "risks": ("專案風險與排除", "docs/project_risks.md"),
    "history": ("開發歷程", "DEVELOPMENT_HISTORY.md"),
    "line": ("LINE 設定", "docs/line-notifications.md"),
    # 2026-11-11 (D 工作包): the research method split into three; the key stays (links point to it), now the conclusions
    "research_method": ("研究：現行結論", "docs/research/conclusions.md"),
    "research_criteria": ("研究：判定準則", "docs/research/criteria.md"),
    "research_results": ("研究：結果紀錄", "docs/research/results.md"),
    "decisions": ("使用者決定登記簿", "docs/decisions.md"),
    "dl_review": ("文獻：深度學習與出場", "docs/research_dl_exits_review.md"),
    "ai_methods": ("AI 方法評估", "reports/AI 交易方法 實證與架構.md"),
    "taiwan_quant": ("台股量化做法", "reports/台股量化 開源專案與實證.md"),
    "ai_full": ("AI 與程式交易全面研究", "reports/AI 與程式交易可行方法全面研究.md"),
}
# 2026-10-17 (使用者：要在 sidebar 看到專案資訊——路線圖、專案紀錄、開發歷程): the project pages, in this order
PROJECT_DOCS = ("roadmap", "trading", "agents", "decisions", "handoff", "risks", "history", "research_method",
                "research_criteria", "research_results", "requirements",
                "architecture", "dl_review", "ai_methods", "taiwan_quant", "ai_full", "line", "guide")
JOB_LABELS = {
    "daily_market_data": "日線行情",
    "taiwan_research_data": "台股籌碼與基本面",
    "fred_macro_data": "總經資料",
    "feature_label_build": "特徵與標籤",
    "model_zoo_research": "模型研究",
    "regime_factor_research": "市場狀態與因子",
    "walk_forward_backtest": "樣本外回測",
    "strategy_ensemble": "策略整合",
    "portfolio_risk_research": "組合風險",
    "daily_decision_build": "每日決策",
    "tw_listing_reconciliation": "官方名冊比對",
    "tw_universe_expansion": "股票池擴充",
    "database_backup": "資料庫備份",
}
WEEKDAY_RULES = {
    "mon-fri": "週一至週五",
    "tue-sat": "週二至週六",
    "mon-sat": "週一至週六",
    "mon-sun": "每日",
    "*": "每日",
}
# Code-defined jobs (scheduler/runner.py); the daily workflows come from automation_schedules.
MAINTENANCE_JOBS = (
    (time(2, 30), "預測封存", "每日；舊實驗預測移到 Parquet"),
    (time(3, 0), "資料庫備份", "每日；最近 2 份在 C 槽，7 份在 D 槽"),
    (time(13, 30), "收盤資料時效實測", "交易日每分鐘到 14:45；記錄各來源公布時間"),
    (time(13, 45), "LINE 投入日建議", "投入日每 5 分鐘到 14:25，收盤到了就發一則；14:15 仍缺資料時提醒"),
    (time(13, 49), "官方收盤表", "交易日每分鐘到 14:25，抓到證交所全市場收盤就停（今日、持倉、計畫用）"),
    (time(14, 40), "新聞收集", "交易日；前一個交易日、成交值前 150 檔與前向觀察持股"),
    (time(15, 15), "研究資料補抓", "交易日；ETF 與指數、上市與上櫃個股當年行情、除權息"),
    (time(15, 30), "前向模擬紀錄", "交易日；追蹤中的策略當日狀態只追加不改寫"),
    (time(15, 45), "個股因子快照", "交易日；個股頁與市場總覽用"),
    (time(22, 15), "財報季更新", "每晚檢查；法定期限過後每季一次，背景重抓還沒有新一季的財報並重建財報表"),
    (time(22, 45), "機器學習模型年度重訓", "交易日檢查；前向觀察用到的模型缺今年的才訓練（一年一次）"),
    (time(21, 30), "每晚籌碼與基本面", "交易日；證交所與櫃買的外資持股、本益比、融資融券、三大法人日報與月營收彙總表"),
    (time(21, 45), "新聞事件評分（LLM）", "交易日；還沒評過的新聞標題整理成事件欄位，LLM 每月總預算 5 美元內"),
    (time(22, 0), "AI 研究員", "每週六；背景提出最多 2 個新規則並回測，只看 2015-06～2020-09 的結果"),
    (time(23, 30), "每週研究報告", "每週日；把本週研究報告存檔"),
)
BACKGROUND_JOBS = (
    "背景工作：每 15 分鐘檢查漏跑、每 10 分鐘補台股研究池資料、每小時檢查證交所休市日、"
    "每 12 小時更新證交所與櫃買除權除息預告。"
)
STATUS_BADGES = {
    "succeeded": ("成功", "badge--ok"),
    "partial": ("部分成功", "badge--warn"),
    "failed": ("失敗", "badge--bad"),
    "running": ("執行中", "badge--accent"),
}
QUALITY_BADGES = {
    "pass": ("通過", "badge--ok"),
    "warning": ("有警告", "badge--warn"),
    "blocked": ("阻擋", "badge--bad"),
}
TOOL_GROUPS = (
    {
        "title": "決策與交易", "badge": "", "badge_class": "", "paused": False,
        "tools": (
            ("/ai-trading", "盤後 AI（舊版）", "完整盤後清單、歷史重播與驗證"),
            ("/decisions", "每日決策明細", "逐檔分數、門檻與風險"),
            ("/paper-trading", "模擬交易", "手動委託、成交與帳務"),
            ("/odd-lot", "零股定期投入研究", "固定投入與趨勢過濾比較"),
        ),
    },
    {
        "title": "市場與個股", "badge": "", "badge_class": "", "paused": False,
        "tools": (
            ("/market", "市場總覽（新版）", "大盤與 200 日均線、市場寬度、產業、漲跌與成交值排行；舊版在 /market/legacy"),
            ("/stock", "個股（新版）", "K 線、每個因子的全市場排名、前向觀察持有；舊版單股研究在 /stocks"),
            ("/universe", "股票池", "新增、停用與排程標的"),
        ),
    },
    {
        "title": "模型與策略", "badge": "", "badge_class": "", "paused": False,
        "tools": (
            ("/strategies", "策略中心", "策略、模型與版本"),
            ("/models", "模型研究", "樣本外績效與 AutoML"),
            ("/backtests", "回測", "Walk-forward 與交易明細"),
            ("/factors", "因子研究", "IC、衰退與分狀態表現"),
            ("/ensembles", "策略整合", "動態權重與績效"),
            ("/portfolios", "組合與風險", "配置方法與壓力測試"),
            ("/explain", "模型解釋", "特徵重要性與單股貢獻"),
        ),
    },
    {
        "title": "資料", "badge": "", "badge_class": "", "paused": False,
        "tools": (
            ("/data-quality", "資料品質（舊版）", "舊資料庫行情的閘門與缺漏；新版在系統頁「資料品質」"),
            ("/data-pipeline", "資料建置進度", "補資料與特徵進度"),
            ("/taiwan-data", "台股研究資料", "法人、融資券、估值、財報"),
            ("/macro-data", "總經資料", "利率、通膨與殖利率"),
            ("/database", "資料庫檢視", "資料表筆數與範圍"),
            ("/automation", "排程設定", "時間、重試與通知"),
        ),
    },
    {
        "title": "暫停中的模組", "badge": "暫停開發", "badge_class": "badge--warn", "paused": True,
        "tools": (
            ("/holdings?paper=1#paper", "舊版 AI 模擬帳戶", "舊版盤後 AI 的模擬持股，2026-10-04 起暫停"),
            ("/rl-lab", "強化學習", "PPO／DQN 研究"),
            ("/shadow-trading", "影子交易", "代理假想委託"),
            ("/promotions", "晉級審查", "人工核准與券商沙盒"),
            ("/model-governance", "模型治理", "冠軍挑戰者與漂移"),
            ("/reports", "財經記憶與問答", "RAG 知識庫"),
            ("/news", "新聞情緒", "個股新聞與情緒"),
            ("/point-in-time-data", "盤中與衍生資料", "分鐘、期貨、選擇權"),
            ("/intraday-features", "盤中衍生特徵", "26 項特徵"),
            ("/corporate-events", "法說會事件", "重大訊息與簡報"),
            ("/google-trends", "Google 搜尋趨勢", "CSV 匯入"),
        ),
    },
)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _taipei_text(value: datetime | None, pattern: str = "%m/%d %H:%M") -> str:
    return _aware(value).astimezone(TAIPEI).strftime(pattern) if value else "尚無"


# 2026-10-07: the old design's tabs (ranking, promotion, AI researcher, legacy model) became one "舊設計紀錄".
RESEARCH_TABS = ("overview", "orders", "factors", "ml", "news", "forward", "hypothesis", "jobs", "legacy")
OLD_RESEARCH_TABS = {"rules": "ranking", "promotion": "promotion", "agent": "agent"}
BEST_TIERS = ("T0", "T0（高風險）", "T0 候選", "T0 候選（高風險）", "T1")
# 2026-10-23 (使用者：整個網頁在使用的速度很慢): the overview lists the BEST_ROWS richest (and the frontier), the pool
# POOL_ROWS rules a page — the pages were 5 MB (1,173 and 2,852 rows); the rest are one filter or link away
BEST_ROWS = 40
POOL_ROWS = 200
FORWARD_ROWS = 100
POOL_FILTERS = ("q", "family", "tier", "trait")


# 2026-10-28 (使用者：研究的載入也太慢了吧): the research pages' heavy views (the pool, the overview's dashboard, the
# frontier table, the forward accounts' summary, the status table) are served from what the background warm-up
# (app.start_research_warmup, every minute) last computed; their own caches are keyed on files the research writes all
# day (trials.jsonl, the forward log), so a visitor kept paying 12–70 s while a batch ran. A page computes a view itself
# only when the warm-up has none younger than READY_FOR.
_READY: dict[str, tuple[float, object]] = {}
READY_FOR = 15 * 60
INLINE_VIEW_LOG_SECONDS = 1.0          # a view the page had to make itself, slower than this, is written to the web log


def ready(name: str, research_dir: Path, compute):
    """The view as the warm-up process last wrote it (dashboard/warm.py; at most READY_FOR old, read again only when the
    file changes), else as this process last computed it, else computed now. The file is the one of this version of the
    code (warm.code_stamp), so a view written before this process started counts: that is what makes the first click
    after a deploy read instead of compute."""
    import pickle
    import time as clock
    from time import monotonic

    from quant_platform.dashboard.warm import path_of

    key = f"{name}|{Path(research_dir).resolve()}"
    found = _READY.get(key)
    path = path_of(research_dir, name)
    try:
        stamp = path.stat().st_mtime
    except OSError:
        stamp = None
    if stamp is not None and clock.time() - stamp < READY_FOR:
        if found is not None and len(found) > 2 and found[2] == stamp:
            return found[1]
        try:
            with open(path, "rb") as handle:
                value = pickle.load(handle)
            _READY[key] = (monotonic(), value, stamp)
            return value
        except (OSError, EOFError, pickle.UnpicklingError, AttributeError, ImportError):
            pass
    if found is not None and monotonic() - found[0] < READY_FOR:
        return found[1]
    started = monotonic()
    value = compute()
    _READY[key] = (monotonic(), value)
    # 2026-11-21 (使用者：整個 UI 非常慢): a view made inside the click (the warm-up had none of this version younger than
    # READY_FOR) was the 12–53 s page and left no trace
    if monotonic() - started > INLINE_VIEW_LOG_SECONDS:
        logger.warning("view %s made inside the page: %.1f s (no warm-up file of this version younger than %d min)",
                       name, monotonic() - started, READY_FOR // 60)
    return value


def warm(name: str, research_dir: Path, compute) -> None:
    """The warm-up's side: compute now (each view's own cache makes an unchanged one cheap) and keep it."""
    from time import monotonic

    _READY[f"{name}|{Path(research_dir).resolve()}"] = (monotonic(), compute())


def month_view(research_dir: Path) -> dict[str, object] | None:
    """2026-11-15 (D-046 第 9 項): the month's list for the pages — every row with the two moneys of its forward account
    as of now (``rolling.with_money``; the stored list has them from the nightly forward test, this reads today's)."""
    from quant_platform.research import rolling as rolling_test

    payload = rolling_test.latest(research_dir)
    if not payload:
        return rolling_test.pending(research_dir)
    try:
        accounts = ready("forward", research_dir, lambda: StockForwardTracker(research_dir).summary())
        rows = rolling_test.with_money(payload.get("holdout") or [], accounts, str(payload["cutoff"]))
        # the worse of the two moneys first: the order "usable" is decided by
        rows.sort(key=lambda row: -min(row.get("ahead_kept", -1e18), row.get("ahead_sold", -1e18)))
        payload = {**payload, "holdout": rows}
    except Exception:  # noqa: BLE001 — the list still shows without the moneys
        logger.exception("Month list: the forward accounts' moneys failed")
    return rolling_test.summary(payload)


def pool_for(research_dir: Path, basis: str) -> dict[str, object]:
    """The pool view the pages show: the seed's as the warm-up keeps it; another basis from it (research/pool.py
    ``pool_view_on``, 2026-11-21 — it was computed whole in the page, 40 s)."""
    seed = ready("pool:seed", research_dir, lambda: pool_view(research_dir, basis="seed"))
    if basis == "seed":
        return seed
    from quant_platform.research.pool import pool_view_on

    return ready(f"pool:{basis}", research_dir, lambda: pool_view_on(research_dir, basis, seed))


def _distribution_view(research_dir: Path) -> dict[str, object]:
    """2026-11-21: where every rule's end money falls (research/distribution.py), for the dashboard's big windows."""
    from quant_platform.research import distribution

    return distribution.view(research_dir, pool_view(research_dir, basis="seed")["daily"])


def _settings_view(research_dir: Path) -> dict[str, str]:
    """2026-11-22 (使用者 D-059：所有的策略，我都不知道你的參數到底是什麼): every daily rule's settings in one line (research/
    pool.py ``settings_line``: what it buys, when it sells, its stop, what it does in a falling market) for the lists. Made by
    the warm-up right after the pool view, which has read every rule's report (the specs are kept in that process): the
    lines of all 9,568 rules take 0.1 s, the pickle 1 MB."""
    from quant_platform.research import pool

    found: dict[str, str] = {}
    for row in pool_view(research_dir, basis="seed")["daily"]:
        spec = pool._spec_of(research_dir, row.get("report_file"))
        line = pool.settings_line(spec) if spec else ""
        if line:
            found[row["spec_hash"]] = line
    return found


def _approved_live(research_dir: Path, pool_rows: list[dict]) -> int:
    """T0 rules the owner approved (research/approvals.py); 0 when the ledger cannot be read."""
    from quant_platform.research import approvals

    try:
        return approvals.live_count(research_dir, pool_rows)
    except Exception:  # noqa: BLE001 — the card shows without the count
        logger.exception("The approvals ledger could not be read")
        return 0


def kept_countdown(research_dir: Path) -> dict[str, object] | None:
    """2026-11-22 (使用者 D-059): the wait for the first T0 that the home page's view (start_view) holds, for the other pages. None
    until the warm-up has made it — the first minute after a restart; the page leaves the block out rather than make it."""
    return (ready("start", research_dir, dict) or {}).get("countdown")


def start_view(research_dir: Path) -> dict[str, object]:
    """2026-11-15 (D-046 第 9 項；介面檢查 U1：打開首頁不知道這個平台在做什麼、走到哪一步): the home page's "從這裡開始" —
    the research's six steps, each with ONE number and the page it opens, and what changed today (data, forward records,
    the 16:00 checks, what is running). Every number is read from what the other pages show (the same functions), so
    the home page cannot say something else."""
    from quant_platform.research import status_report
    from quant_platform.research.pool import pool_view

    now = datetime.now(TAIPEI)
    state = status_report.collect(research_dir, now)
    board = ready("dashboard", research_dir, lambda: dashboard_data(research_dir)) or {}
    funnel = (board.get("funnel") or {})
    searched = (funnel.get("full") or {}).get("screened") or (funnel.get("total") or {}).get("candidates") or 0
    backtested = sum((((board.get("spread") or {}).get("full") or {}).get("counts") or {}).values())
    month = month_view(research_dir) or {}
    pool = ready("pool:seed", research_dir, lambda: pool_view(research_dir, basis="seed"))["daily"]
    chained = ready("chained", research_dir, lambda: StockForwardTracker(research_dir).chained(now.date()))
    from quant_platform.research.dashboard import chain_summary

    try:                          # the same count the overview's tile and panel show (dashboard.chain_summary)
        t0 = chain_summary(chained, {}) or {}
    except Exception:  # noqa: BLE001 — the step shows the days without the count
        logger.exception("Start page: the chained record's count failed")
        t0 = {}
    chain, money = state["chain"], month.get("money") or {}
    t0_rules = sum(1 for row in pool if str(row.get("tier") or "").startswith("T0") and "候選" not in str(row.get("tier")))
    first = date.fromisoformat(chain["first_t0"])
    # 2026-11-22 (使用者 D-059：距三十號，我又不知道要多久，只剩八天，沒有一個可以上線的): the wait for the first T0 in sessions and days
    from quant_platform.research.countdown import countdown, judged_count
    from quant_platform.research.invariants import _calendar
    from quant_platform.research.progress import PASSING

    wait = countdown(now.date(), first, date.fromisoformat(state["forward"]) if state.get("forward") else None, chain["sessions"],
                     chain["needed"], _calendar(research_dir).is_trading_day, not_behind_both=t0.get("not_behind_both"),
                     t0_rules=t0_rules, judged=judged_count(chained, pool, PASSING),
                     live=_approved_live(research_dir, pool))      # 2026-12-06 (S10-W02): T0 and approved by the owner

    def big(count: float) -> str:
        return f"{count / 1e8:,.2f} 億" if count >= 1e8 else (f"{count / 1e4:,.0f} 萬" if count >= 1e5 else f"{count:,.0f}")

    steps = [
        {"title": "搜尋", "number": big(searched), "unit": "個設定試過",
         "text": "程式大量試不同的選股設定（看哪些訊號、買幾檔、多久換一次），先用簡化的帳戶初篩。", "href": "/research/searches"},
        {"title": "完整回測、分級", "number": f"{backtested:,}", "unit": "個規則完整回測",
         "text": "初篩留下的，加上深度學習、機器學習、組合帳戶，用正式引擎從 2015-06 完整重跑（30 萬＋每月 5 日 1 萬），"
                 "和同樣的錢全部買 0050 比，分成 T3～T0 候選。",
         "href": "/research/pool"},
        {"title": "每月名單", "number": f"{month.get('passed') or 0:,}", "unit": "個過門檻",
         "text": f"每個月只用截止日（{month.get('cutoff') or '—'}）以前的資料重挑一次：{month.get('graded') or 0:,} 個裡過門檻的上名單。",
         "href": "/research/roles#rolling"},
        {"title": "前向帳戶", "number": (f"{money['both']:,}" if money else "—"),
         "figure": "month-both", "value": money.get("both", ""),
         "unit": (f"個不輸 0050（共 {money['rows']:,} 個）" if money else "還沒有紀錄"),
         "text": f"名單上每個規則開一個新帳戶，從截止日隔天（{month.get('holdout_start') or '—'}）起每天收盤照規則記帳，之後不能改。"
                 "「不輸」＝已拿到的錢、兩邊當天都賣掉，兩種算法都不輸。",
         "href": "/research/roles#rolling"},
        {"title": "串接 60 個交易日", "number": f"{chain['sessions']}／{chain['needed']}", "unit": "個交易日",
         "figure": "chain-both", "value": t0.get("not_behind_both", ""),
         "text": (f"連續留在每月名單上的月份串起來（{chain.get('start') or '—'} 起）。"
                  + (f"到目前兩種算法都不輸 0050 的有 {t0['not_behind_both']:,} 個。" if t0.get("not_behind_both") is not None else "")),
         "href": "/research#dashboard"},
        {"title": "T0 → 你核准 → 上線", "number": f"{t0_rules:,}", "unit": "個 T0",
         "text": ("串接滿 60 個交易日、兩種算法都不輸 0050 才是 T0；"
                  + (f"第一次判定在 {first.month}/{first.day} 收盤後，之後每天收盤後重算。" if wait["reached"]
                     else f"第一次可能在 {first.month}/{first.day} 收盤後。")
                  + "T0 要你核准才算可以上線（在研究 ›「T0 判定清單」核准）；核准後在計畫頁選它，首頁就每天照它列委託。平台永遠不會自己下單。"),
         "href": "/project/trading"},
    ]
    red = state["checks"].get("red") or []
    running = state["flows"].get("running") or []
    close_ok = state["close"] == state["due"]
    forward_ok = state["forward"] == state["due"]
    today = [
        {"label": "收盤資料", "value": state["close"][5:].replace("-", "/") if state["close"] else "還沒有",
         "ok": close_ok, "note": "到最新交易日" if close_ok else f"應該到 {state['due'][5:].replace('-', '/')}", "href": "/system#timing"},
        {"label": "前向紀錄", "value": state["forward"][5:].replace("-", "/") if state["forward"] else "還沒有",
         "ok": forward_ok, "note": "到最新交易日" if forward_ok else f"應該到 {state['due'][5:].replace('-', '/')}", "href": "/research#dashboard"},
        {"label": "16:00 自動檢查", "value": f"{len(red)} 項沒過" if red else "全部通過", "ok": not red,
         "note": f"{state['checks'].get('count') or 0} 項，{str(state['checks'].get('at') or '')[5:16].replace('-', '/').replace('T', ' ')}",
         "href": "/research/checks"},
        {"label": "在跑的研究程式", "value": f"{len(running)} 個", "ok": None,
         "note": "、".join(str(row.get("name") or "")[:18] for row in running[:2]) or "現在沒有", "href": "/research?tab=jobs"},
    ]
    return {"steps": steps, "today": today, "red": [{"name": item.get("name"), "detail": str(item.get("detail") or "")[:160],
                                                     "days": item.get("red_days")} for item in red],
            "due": state["due"], "at": now.isoformat(timespec="minutes"), "first_t0": chain["first_t0"], "countdown": wait}


ORDER_ROWS = 60


def orders_view(research_dir: Path, now: datetime, calendar, args) -> dict[str, object]:
    """2026-11-15 (D-046 第 9 項；介面檢查 O-1、O-2、O-3、E-7): 今天的盤後單 as the page shows it.

    - which day: today's report, else the last session's (a weekend or holiday, or before 13:50) — and it says which;
    - the state in words: 休市 / 還沒到 13:50 / 計算中 / 14:30 前下單 / 今天已截止;
    - which rules: by default the ones whose chained forward record is not behind 0050 by both moneys (the ones on the
      way to T0); ``n`` opens any rule by its number, ``show=all`` lists every account (ORDER_ROWS a page).
    """
    from quant_platform.research import my_orders
    from quant_platform.research.numbers import experiment_spec, label, spec_of, spec_of_run

    today = now.date()
    trading = calendar.is_trading_day(today)
    report = after_close_load(research_dir, today)
    day, stale = today, False
    if report is None:
        kept = [item for item in my_orders.days(research_dir) if item <= today]
        if kept:
            day, stale = kept[-1], True
            report = after_close_load(research_dir, day)
    clock = now.time()
    if not trading:
        state = {"badge": "今天休市", "tone": "", "text": f"今天不是交易日，沒有新的單；下一個交易日是 {calendar.next_trading_day(today):%m/%d}。"}
    elif (stale or report is None) and clock < time(13, 50):
        state = {"badge": "13:50 起計算", "tone": "", "text": "今天的單要等收盤後證交所的行情表（約 13:50～14:01）到了才算。"}
    elif stale or report is None:
        state = {"badge": "今天的還沒算出來", "tone": "badge--warn", "text": "今天的單還沒算出來：收盤表到手後約 2～4 分鐘會出現在這裡，重新整理看看。"}
    elif not report.get("finished_at"):
        state = {"badge": "計算中", "tone": "badge--warn", "text": ""}
    elif clock <= time(14, 30):
        state = {"badge": "14:30 前下單", "tone": "badge--accent", "text": ""}
    else:
        state = {"badge": "今天已截止（14:30）", "tone": "", "text": "盤後定價與盤後零股 14:30 收單，今天的單已經過了時間；下面是今天算出來的內容。"}
    if stale and report is not None:
        state["text"] += f"下面是上一個交易日（{day:%m/%d}）的單，只供對照。"
    rules = list((report or {}).get("rules") or [])
    chained = ready("chained", research_dir, lambda: StockForwardTracker(research_dir).chained(today)) or {}
    longest = max((row.get("sessions") or 0 for row in chained.values()), default=0)
    on_track = {key for key, row in chained.items() if row.get("sessions") == longest and row.get("excess", -1) >= 0
                and row.get("sold_excess", row.get("excess", -1)) >= 0}
    typed = (args.get("n") or "").strip().lstrip("#")
    wanted, missing = None, ""
    if typed:
        wanted = experiment_spec(typed) or (spec_of(research_dir, int(typed)) or spec_of_run(research_dir, int(typed))
                                            if typed.isdigit() else None)
        if wanted is None:
            missing = f"沒有編號 #{typed} 的策略。"
        elif not any(rule.get("rule_hash") == wanted for rule in rules):
            missing = f"{label(research_dir, wanted)} 不在這一天的盤後單裡（只有這個月名單上、只買上市股的規則會算）。"
    show = "one" if typed and wanted and not missing else ("all" if args.get("show") == "all" else "track")
    if show == "one":
        picked = [rule for rule in rules if rule.get("rule_hash") == wanted]
    elif show == "all":
        picked = rules
    else:
        picked = [rule for rule in rules if rule.get("rule_hash") in on_track]
    none_on_track = show == "track" and not picked
    if none_on_track:             # nothing on the way to T0 (or no chained record yet): every account, said so
        show, picked = "all", rules
    for rule in picked:
        row = chained.get(str(rule.get("rule_hash"))) or {}
        rule["chain"] = {"sessions": row.get("sessions"), "excess": row.get("excess"), "sold_excess": row.get("sold_excess")} if row else None
    if show == "track":           # the furthest ahead by the worse of the two moneys first
        picked.sort(key=lambda rule: -min((rule["chain"] or {}).get("excess") or -9, (rule["chain"] or {}).get("sold_excess") or -9))
    try:
        page = max(1, int(args.get("page") or 1))
    except ValueError:
        page = 1
    pages = max(1, -(-len(picked) // ORDER_ROWS))
    page = min(page, pages)
    return {"report": report, "day": day.isoformat(), "stale": stale, "state": state, "show": show, "typed": typed,
            "none_on_track": none_on_track,
            "missing": missing, "total": len(rules), "with_orders": sum(1 for rule in rules if rule.get("orders")),
            "on_track": sum(1 for rule in rules if rule.get("rule_hash") in on_track), "longest": longest,
            "matched": len(picked), "rules": picked[(page - 1) * ORDER_ROWS: page * ORDER_ROWS], "page": page, "pages": pages}


def roles_view(research_dir: Path) -> dict[str, object]:
    """The strategy roles page: each role's growth, the month's list, the division of labour, the holding styles."""
    from quant_platform.research import rolling as rolling_test
    from quant_platform.research.roles import summary

    rolling = month_view(research_dir)
    try:                          # 2026-10-20 (使用者：因子、DL、RL、ML 各負責什麼): the division of labour
        from quant_platform.research.division import diagnose

        division = diagnose(research_dir)
    except Exception:
        logger.exception("Division of labour failed")
        division = None
    try:                          # 2026-10-20 (使用者：20 天、月線上都沒看到): the holding styles side by side
        from quant_platform.research.holding import compare

        holding = compare(research_dir)
    except Exception:
        logger.exception("Holding comparison failed")
        holding = None
    return {"growth": summary(research_dir), "rolling": rolling, "division": division, "holding": holding}


def round_view_of(research_dir: Path) -> dict[str, object] | None:
    """The development round's summary: the whole registry parsed (2026-11-26: 1.9 s inside the overview's click, again
    after every trial the research wrote), so the warm-up keeps it. ``round_summary`` drops statistics of another data
    basis itself."""
    return round_summary(research_dir / "trials.jsonl", "development", latest_stats(research_dir / "stats", "development"))


def ready_views(research_dir: Path) -> dict[str, object]:
    """name -> how to compute it: what the warm-up keeps ready."""
    from quant_platform.research.pool import pool_view
    from quant_platform.research.status import overview as research_status

    return {"chained": lambda: StockForwardTracker(research_dir).chained(datetime.now(TAIPEI).date()),
            "pool:seed": lambda: pool_view(research_dir, basis="seed"),
            # 2026-12-07 (the 16:00 check, 3 minutes after a deploy: the pool on the other basis 4.6 s — it was
            # computed in that first click): kept ready too, from the seed view just kept
            "pool:dca": lambda: pool_for(research_dir, "dca"),
            "dashboard": lambda: dashboard_data(research_dir),
            "distribution": lambda: _distribution_view(research_dir),
            "settings": lambda: _settings_view(research_dir),       # after the pool view: its specs are still read
            "downside": lambda: downside_table(research_dir), "forward": lambda: StockForwardTracker(research_dir).summary(),
            "status": lambda: research_status(research_dir), "scale": lambda: search_scale(research_dir),
            "ranking": lambda: trial_ranking(research_dir / "trials.jsonl", "development"),
            "round": lambda: round_view_of(research_dir), "basis_counts": lambda: basis_counts(research_dir),
            "roles": lambda: roles_view(research_dir), "start": lambda: start_view(research_dir)}


_NOTES_OF: dict[str, object] = {}


def kept_notes(rows: list[dict] | None) -> dict[str, dict]:
    """rule hash → the falling-market mark (downside.notes' rule) from a downside table, worked out once per table."""
    from quant_platform.research.downside import RISK_GAP

    if _NOTES_OF.get("rows") is not rows:
        _NOTES_OF.update(rows=rows, notes={row["rule_hash"]: row["worst_fall"] for row in rows or []
                                          if row.get("worst_fall") and row["worst_fall"]["gap"] < -RISK_GAP})
    return _NOTES_OF["notes"]


def dashboard_data(research_dir: Path) -> dict[str, object]:
    """2026-10-23 (使用者：總覽就是一個完整的 dashboard): the overview dashboard (research/dashboard.py; kept until its
    files change, warmed in the background by dashboard.app)."""
    from quant_platform.research.dashboard import view as research_dashboard

    gates = {item["version"]: item["gate"] for item in ml_view(research_dir)["models"]}
    optimizations = research_optimizations(_project_root() / DOCS["research_results"][1])
    return research_dashboard(research_dir, forward_common_start(datetime.now(TAIPEI).date()).isoformat(),
                              optimizations, gates)


def pool_match(row: dict, picked: dict[str, str]) -> bool:
    """The pool page's filters: words in the name, the family, the grade (不採用 for a rule holding 0050), a trait."""
    category = row.get("category") or {}
    grade = "不採用" if row.get("uses_0050") else row.get("tier")
    return ((not picked.get("q") or picked["q"] in str(row.get("name") or ""))
            and (not picked.get("family") or category.get("family") == picked["family"])
            and (not picked.get("tier") or grade == picked["tier"])
            and (not picked.get("trait") or picked["trait"] in (category.get("traits") or [])))
CONCLUSIONS_HEADING = "目前結論（網站"


def decay_view(research_dir: Path) -> dict[str, object] | None:
    """The latest weekly watch of the factors and models (research/decay.py), its rows flagged first."""
    from quant_platform.research import decay

    report = decay.latest(research_dir)
    if not report:
        return None
    return {"at": report["at"], "ranked_through": report.get("ranked_through"), "recent_weeks": report.get("recent_weeks"),
            "rows": decay.rows(report), "flagged": len(decay.flagged(report))}


def news_view(research_dir: Path, settings) -> dict[str, object]:
    """R15 D (2026-10-09): the scored news, this month's LLM spend against the caps, and the veto pair."""
    from quant_platform.research import news_events
    from quant_platform.research.agent.daily_researcher import OPERATION as RESEARCHER_OPERATION
    from quant_platform.research.agent.llm import UsageLedger

    ledger = UsageLedger(research_dir / "agent" / "usage.jsonl")
    now = datetime.now(UTC)
    # 2026-11-15 (介面檢查 E-15：新聞事件第一次開 13～16 秒): the forward accounts as the warm-up keeps them, not recomputed
    pair = [row for row in ready("forward", research_dir, lambda: StockForwardTracker(research_dir).summary())
            if "新聞" in row["name"]]
    from html import unescape

    from quant_platform.research import market_news

    def clean(text: object) -> str:
        """2026-11-15 (介面檢查 N-1：摘要顯示 &#10;): a feed's text escaped twice — entities resolved, line breaks spaces"""
        return " ".join(unescape(unescape(str(text or ""))).split())

    headlines = [{**item, "title": clean(item.get("title")), "summary": clean(item.get("summary"))}
                 for item in market_news.latest(research_dir / "history", days=2)[:200]]
    scored = news_events.summary(research_dir / "history")
    seen, flags = set(), []
    for item in scored.get("flags") or []:          # N-2: one headline carried by two feeds (udn / UDN) is one flag
        key = (item.get("news_day"), item.get("stock_id"), clean(item.get("title")).casefold())
        if key not in seen:
            seen.add(key)
            flags.append({**item, "title": clean(item.get("title"))})
    scored = {**scored, "flags": flags}
    return {
        # 2026-10-20 (使用者：自動每日抓取財經新聞): the latest two days' headlines
        "headlines": headlines,
        "feeds": [label for label, _url in market_news.FEEDS.values()],
        **scored,
        "spend": {"total": ledger.month_spend(now), "total_cap": settings.llm_monthly_budget_usd,
                  "news": ledger.month_spend(now, (news_events.OPERATION,)), "news_cap": settings.news_events_monthly_budget_usd,
                  "researcher": ledger.month_spend(now, (RESEARCHER_OPERATION, "research_round", "connection_check")),
                  "researcher_cap": settings.research_agent_monthly_budget_usd},
        "enabled": settings.news_events_enabled, "pair": pair, "prompt_version": news_events.PROMPT_VERSION,
        "veto_sessions": news_events.VETO_SESSIONS,
    }


def research_conclusions(path: Path) -> list[str]:
    """The bullets under the research conclusions' "目前結論（網站…）" heading, as small HTML (bold and code);
    the document is the one place the conclusions are written."""
    from markupsafe import escape

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    output, inside = [], False
    for line in lines:
        if line.startswith("#"):
            if inside:
                break
            inside = CONCLUSIONS_HEADING in line
            continue
        if inside and line.startswith("- "):
            text = str(escape(line[2:].strip()))
            text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
            output.append(re.sub(r"`(.+?)`", r"<code>\1</code>", text))
    return output


OPTIMIZATIONS_HEADING = "最佳化紀錄（網站"


def research_optimizations(path: Path) -> list[dict[str, str]]:
    """2026-10-20 (使用者：持續優化每一個策略，要看得到結果): the rows of the research results' optimization log table,
    newest first as written there (the document is the one place it is kept)."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    output, inside = [], False
    for line in lines:
        if line.startswith("#"):
            if inside:
                break
            inside = OPTIMIZATIONS_HEADING in line
            continue
        if not inside or not line.startswith("|") or line.startswith("|---") or "做了什麼" in line:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 5:
            output.append(dict(zip(("date", "family", "what", "result", "verdict"), cells, strict=True)))
    # 2026-11-15 (介面檢查 R-7：第 4 列 10-30 排在 10-29 後面): newest first by its date; rows of a day keep their order
    output.sort(key=lambda row: row["date"][:10], reverse=True)
    return output


def later_notes(path: Path, after: str) -> list[dict[str, str]]:
    """2026-11-15 (介面檢查 R-7：最佳化紀錄最新一筆是 10/30，11 月沒有): the research results' sections dated after the
    log's newest row — measurements and diagnoses, not trials, so they have no row — by their headings, newest first."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    found = []
    for line in lines:
        match = re.match(r"^#{2,3}\s+(.*)$", line)
        day = re.search(r"(20\d\d-\d\d-\d\d)", match.group(1)) if match else None
        if day and day.group(1) > after and "移出的原文" not in match.group(1):
            title = re.sub(rf"（{day.group(1)}）", "", match.group(1))            # "…（2026-11-02）" → "…"
            title = re.sub(rf"（{day.group(1)}[，、]\s*", "（", title)             # "…（2026-11-02，重現性）" → "…（重現性）"
            found.append({"date": day.group(1), "title": title.replace(day.group(1), "").strip()})
    return sorted(found, key=lambda row: row["date"], reverse=True)


_MD_BOLD = re.compile(r"\*\*(.+?)\*\*")
_MD_CODE = re.compile(r"`([^`]+)`")


def inline_md(text: str | None):
    """2026-11-15 (介面檢查 R-7、E-10：頁面直接顯示 12 個 ** 和 164 個反引號): the two marks the research notes use, as
    bold and code; everything else escaped."""
    from markupsafe import Markup, escape

    safe = str(escape(text or ""))
    safe = _MD_BOLD.sub(r"<b>\1</b>", safe)
    safe = _MD_CODE.sub(r"<code>\1</code>", safe)
    return Markup(safe)


def ml_view(research_dir: Path) -> dict[str, object]:
    """2026-10-06: the walk-forward models' out-of-sample diagnostics and the RL overlay's report."""
    models, tech = [], []
    folder = research_dir / "models"
    # 2026-11-02: by version number — by name gbm-2.10.0 and gbm-2.11.0 came before gbm-2.2.0
    for path in sorted(folder.glob("*/meta.json"), key=lambda found: [(0, int(part)) if part.isdigit() else (1, part)
                                                                      for part in re.split(r"[.-]", found.parent.name)])             if folder.is_dir() else []:
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        years = meta.get("years") or {}
        if str(meta.get("version") or path.parent.name).startswith("tech-rl"):    # 2026-10-10: the technical robot
            tech.append({"version": meta.get("version"), "years": years, "features": meta.get("features") or [],
                         "seeds": meta.get("seeds") or [], "trained_at": (meta.get("trained_at") or "")[:16]})
            continue
        version = str(meta.get("version") or path.parent.name)
        if version.startswith(("exit-", "block-rl", "free-rl", "factor-rl", "worst-rl")):
            continue                      # 2026-10-17: the RL robots have their own page (/research/rl), not this table

        def average(key: str) -> float | None:
            values = [item.get(key) for item in years.values() if item.get(key) is not None]
            return sum(values) / len(values) if values else None

        models.append({"version": meta.get("version") or path.parent.name, "label": meta.get("label", "rank"),
                       "horizon": meta.get("horizon", 20), "loss": meta.get("loss"), "stopped": meta.get("stopped"),
                       "gate": _model_gate(folder, version, meta),
                       "features": len(meta.get("features") or []), "years": years, "ic": average("ic"),
                       "top20_gain": average("top20_gain"), "trained_at": (meta.get("trained_at") or "")[:16].replace("T", " "),
                       # 2026-10-17: the drop-risk model is judged by AUC, not IC (research/model_risk.py)
                       "auc": average("auc"), "auc_volatility": average("auc_volatility")})
    reports = []
    for path in sorted((research_dir / "rl").glob("*/report.json")) if (research_dir / "rl").is_dir() else []:
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        width, height = 720, 120
        if str(report.get("version", "")).startswith("rl-strategies"):     # 2026-10-10: RL 3.0
            report["kind"] = "strategies"
            reports.append(report)
            continue
        if report.get("mixes"):              # R15 C3: the mix across strategy families, one line per family
            mixes = report["mixes"]
            days = list(mixes)
            lines = []
            for index in range(len(report.get("families") or [])):
                lines.append(" ".join(f"{step * width / max(len(days) - 1, 1):.1f},{height - 6 - mixes[day][index] * (height - 12):.1f}"
                                      for step, day in enumerate(days)))
            report["kind"] = "sleeves"
            report["chart"] = {"lines": lines, "width": width, "height": height,
                               "first": days[0] if days else "", "last": days[-1] if days else ""}
            reports.append(report)
            continue
        shares = report.get("shares") or {}
        days = list(shares)
        points = " ".join(f"{index * width / max(len(days) - 1, 1):.1f},{height - 6 - shares[day] * (height - 12):.1f}"
                          for index, day in enumerate(days))
        report["chart"] = {"points": points, "width": width, "height": height,
                           "first": days[0] if days else "", "last": days[-1] if days else ""}
        reports.append(report)
    diagnostics = None                         # 2026-10-17: dl-2.1.0 against model G (stage 0, free)
    path = folder / "dl-2.1.0" / "diagnostics.json"
    if path.is_file():
        try:
            diagnostics = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            diagnostics = None
    return {"models": models, "rl": reports, "tech": tech, "diagnostics": diagnostics}


def _model_gate(folder: Path, version: str, meta: dict) -> dict[str, object] | None:
    """2026-10-17 (UI review): each model's registered gate and its outcome, for the model table (no printing)."""
    try:
        if meta.get("label") == "deep2":
            from quant_platform.research.model_deep2 import gate as deep2_gate

            check = deep2_gate(folder, version)
            # 2026-10-28: a version still training (its gate years not all in), dl-3.0's margin gate and dl-4.0's
            # after-cost gate have no plain top-20 pair — the formatting raised, the research pages' warm-up failed
            # every minute and each visit computed everything again (使用者：研究的載入也太慢了吧)
            mine, theirs = check.get("top20_gain", check.get("net_gain")), check.get("against_top20_gain",
                                                                                  check.get("against_net_gain"))
            if mine is None or theirs is None:
                return None
            years = (f"{check['years_above_floor']}／5 年 ≥ +0.6%" if "years_above_floor" in check
                     else f"{check.get('years_better')}／5 年較好")
            word = "扣成本後 " if "net_gain" in check else ""
            return {"passed": bool(check.get("passed")),
                    "text": f"{word}{mine:+.2%} 對 {check.get('against') or '模型 G'} {theirs:+.2%}，{years}"}
        if meta.get("label") == "deep_risk2":
            check = meta.get("gate") or {}
            if check.get("auc_within_volatility") is None:
                return None
            return {"passed": bool(check.get("passed")), "text": f"同波動組內 AUC {check['auc_within_volatility']:.3f}（要 0.55）；"
                    f"被否決的輸同組 {check.get('years_vetoed_lost')}／5 年"}
        if meta.get("label") == "deep_risk":
            from quant_platform.research.model_risk import gate as risk_gate

            check = risk_gate(folder)
            if check.get("auc") is None:
                return None
            return {"passed": check["passed"], "text": f"AUC {check['auc']:.3f} 對波動 {check['auc_volatility']:.3f}（要高 0.02）"}
        from quant_platform.research.model import DOWN_GATES
        from quant_platform.research.model_ensemble import GATES
        from quant_platform.research.model_ensemble import gate as top_gate

        if version in DOWN_GATES:              # 2026-11-18 (gbm-2.12.0): judged by the stretches TAIEX fell
            check = meta.get("down_gate") or {}
            if check.get("fallen") is None or check.get("against_fallen") is None:
                return None
            return {"passed": check["passed"],
                    "text": (f"大盤下跌的區間 {check['fallen']:+.2%} 對 {check['against']} {check['against_fallen']:+.2%}（要多 1 點）；"
                             f"全部區間 {check['top20_gain']:+.2%} 對 {check['against_top20_gain']:+.2%}（不少超過 0.5 點）；"
                             f"{len(check['years'])} 年裡 {check['years_ahead']} 年贏加權指數（要 4 年）")}
        if version in GATES:
            against, years = GATES[version]
            check = top_gate(folder, version, against, years)
            if check.get("top20_gain") is None or check.get("against_top20_gain") is None:
                return None
            span = f"（{years[0]}～{years[-1]}）" if tuple(years) != tuple(GATES["gbm-2.0.0"][1]) else ""
            return {"passed": check["passed"],
                    "text": f"{check['top20_gain']:+.2%} 對 {against} {check['against_top20_gain']:+.2%}{span}"}
    except (OSError, ValueError, KeyError, TypeError):      # one model's gate must not take the research pages down
        return None
    return None


def _basis_counts(research_dir: Path) -> dict[str, int]:
    """Rules with results per starting capital, as the warm-up keeps it (2026-11-26: counted inside the click it parsed
    the whole registry — 2.9 s of the overview's first click, again after every trial the research wrote)."""
    return ready("basis_counts", research_dir, lambda: basis_counts(research_dir))


def _default_basis(research_dir: Path) -> str:
    """The owner's account (starting capital plus monthly) once it has results, else the monthly view."""
    return "seed" if _basis_counts(research_dir).get("seed") else "dca"


def _project_root() -> Path:
    # Services run with the project root as working directory (scripts/run_local_services.ps1).
    return Path.cwd()


def _tone(badge: str) -> str:
    return badge.removeprefix("badge--") if badge else "none"


def next_contribution_day(calendar, today, salary_day: int):
    """First session on or after this month's salary day; next month's once it has passed."""
    target = clamped_date(today.year, today.month, salary_day)
    session = target if calendar.is_trading_day(target) else calendar.next_trading_day(target)
    if session < today:
        year, month = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        target = clamped_date(year, month, salary_day)
        session = target if calendar.is_trading_day(target) else calendar.next_trading_day(target)
    return session


def market_session(now: datetime, calendar) -> dict[str, str]:
    """Taiwan session phase shown in the navigation (after-hours odd lots: 13:40–14:30)."""
    local = now.astimezone(TAIPEI)
    day, clock = local.date(), local.time()
    if not calendar.is_trading_day(day):
        closure = calendar.closure(day)
        reason = closure.name if closure is not None and closure.source != "weekday" else "週末"
        return {
            "short": "休市",
            "label": f"休市（{reason}）",
            "detail": f"下一個交易日 {calendar.next_trading_day(day):%m/%d}",
            "tone": "closed",
        }
    if clock < time(9, 0):
        return {"short": "盤前", "label": "盤前", "detail": "09:00 開盤", "tone": "closed"}
    if clock < time(13, 30):
        return {"short": "盤中", "label": "盤中", "detail": "13:30 收盤後產生決策", "tone": "live"}
    if clock < time(13, 40):
        return {
            "short": "收盤", "label": "已收盤", "detail": "13:40 開始盤後零股委託", "tone": "soon",
        }
    if clock < time(14, 30):
        return {
            "short": "盤後零股", "label": "盤後零股進行中", "detail": "14:30 一次撮合", "tone": "live",
        }
    return {
        "short": "已收盤",
        "label": "今日已收盤",
        "detail": f"下一個交易日 {calendar.next_trading_day(day):%m/%d}",
        "tone": "closed",
    }


EXECUTION_TEXT = {
    "same": "收盤後決定、當天盤後成交：買進＝當天收盤 +0.2%、賣出＝當天收盤 −0.2%",
    "next": "收盤後決定、隔天收盤成交：買進＝隔天收盤 +0.2%、賣出＝隔天收盤 −0.2%",
    "open": "收盤後決定、隔天開盤成交：買進＝隔天開盤 +0.2%、賣出＝隔天開盤 −0.2%",
    "split": "收盤後決定，賣出在隔天開盤（開盤 −0.2%）、買進在隔天收盤（收盤 +0.2%）",
}


def window_or_page(html: str, title: str):
    """2026-10-31 (使用者：你到底有沒有親自使用過系統): the dashboard's windows (a family, the stress test, the eras, a
    distribution, the searches, the checks) are fragments the overview fetches; opened by themselves — a new tab, a
    shared link — they came without the site's styles (the charts drew as black stripes). A navigation (the browser
    asks for a document) gets them inside the site's page, with the way back to the overview."""
    if request.headers.get("Sec-Fetch-Dest") == "document" or request.args.get("page"):
        from markupsafe import Markup

        return render_template("v2/window_page.html", title=title, body=Markup(html), active_nav="research",
                               research_tab="overview")
    return html


def execution_text(spec: dict) -> str:
    """2026-10-28 (使用者：我怎麼驗證你買賣的正確性): how this strategy's fills are priced, beside its trades."""
    if spec.get("kind") == "blend":
        modes = {(sleeve.get("rule") or {}).get("execution", "same") for sleeve in spec.get("sleeves") or []}
        if len(modes) > 1:
            return "組合：各子策略照自己的方式成交（" + "；".join(EXECUTION_TEXT.get(mode, mode) for mode in sorted(modes)) + "）"
        mode = next(iter(modes), "same")
    else:
        mode = spec.get("execution", "same")
    return EXECUTION_TEXT.get(mode, mode)


def create_v2_blueprint(dependencies) -> Blueprint:
    blueprint = Blueprint("v2", __name__)

    def risk_note(rule_hash: str) -> dict | None:
        """2026-10-18: the falling-market mark of a rule (research/downside.py), for every page that lists rules.
        2026-11-20 (16:00 檢查：研究總覽 9.0 秒): from the downside table the warm-up keeps ready — read here, the table
        was built again from every passing rule's report whenever a trial was registered (5 s of the overview's 17)."""
        try:
            research_dir = _instance_dir(dependencies.settings.database_url) / "research"
            return kept_notes(ready("downside", research_dir, lambda: downside_table(research_dir))).get(rule_hash)
        except (OSError, ValueError, KeyError):
            return None

    blueprint.add_app_template_global(risk_note, "risk_note")

    def rule_no(rule_hash: str | None) -> str:
        """2026-10-28 (使用者：麻煩每個策略給個編號好嗎): "#7339" — a strategy's number (its first trial,
        research/numbers.py) in front of its name on every page; "" for an account with no rule behind it."""
        from quant_platform.research.numbers import label

        try:
            return label(_instance_dir(dependencies.settings.database_url) / "research", rule_hash)
        except OSError:
            return ""

    blueprint.add_app_template_global(rule_no, "rule_no")

    def rule_settings(rule_hash: str | None) -> str:
        """2026-11-22 (使用者 D-059：所有的策略，我都不知道你的參數到底是什麼): a rule's settings in one line, under its row on
        every list (templates/v2/_settings.html). "" for what has none — the old designs, an account that is no rule, the first
        minute after a restart before the warm-up has made them."""
        if not rule_hash:
            return ""
        try:
            return (ready("settings", _instance_dir(dependencies.settings.database_url) / "research", dict) or {}).get(rule_hash, "")
        except (OSError, ValueError):
            return ""

    blueprint.add_app_template_global(rule_settings, "rule_settings")

    def run_no(trial) -> dict[str, str]:
        """2026-11-15 (介面檢查 E-1): the rule a trial belongs to, for data that only carries a run's trial id (the
        latest run of a rule has a newer id than the rule's number): {"label": "#7958", "spec": hash} or {}."""
        from quant_platform.research.numbers import label, spec_of_run

        try:
            research = _instance_dir(dependencies.settings.database_url) / "research"
            spec = spec_of_run(research, int(trial))
            return {"label": label(research, spec), "spec": spec} if spec else {}
        except (OSError, TypeError, ValueError):
            return {}

    blueprint.add_app_template_global(run_no, "run_no")

    def rule_link(spec_hash: str | None = None, trial=None, text: str = ""):
        """"<a href=/research/rules/…>#7958 text</a>" from a rule's hash or any of its trials — the one way a page names a
        rule (D-019: the fixed number, and it opens). Plain text when the rule is not registered."""
        from markupsafe import Markup, escape

        found = {"spec": spec_hash, "label": rule_no(spec_hash)} if spec_hash else run_no(trial)
        words = " ".join(part for part in (found.get("label") or "", text) if part)
        if not found.get("spec") or not found.get("label"):
            # a trial the registry does not know keeps the number it was printed with
            return Markup(escape(" ".join(part for part in (f"#{trial}" if trial is not None and not found.get("label") else "", words) if part)))
        page = "research_forward" if str(found["label"]).startswith("#E") else "research_rule"
        key = "rule_hash" if page == "research_forward" else "spec_hash"
        return Markup('<a href="{}">{}</a>').format(url_for(f"v2.{page}", **{key: found["spec"]}), words)

    blueprint.add_app_template_global(rule_link, "rule_link")

    def rank_same(items, start: int = 1) -> list[dict]:
        """2026-11-15 (介面檢查 E-8): a ranked list with the rules whose result is the same to the dollar on one row —
        the first keeps its rank, the others are counted on it (``same``); ranks still count every rule."""
        output: list[dict] = []
        for index, item in enumerate(items or []):
            value = round(float(item.get("value") or 0))
            if output and output[-1]["_value"] == value and output[-1].get("family") == item.get("family"):
                output[-1]["same"].append(item)
                continue
            output.append({**item, "rank": start + index, "same": [], "_value": value})
        return output

    blueprint.add_app_template_filter(rank_same, "rank_same")

    from quant_platform.research.short_name import short as short_rule_name

    # 2026-11-15 (D-046 第 9 項): {{ row.name|short }} — a rule's short name in tables; its page has the full one
    blueprint.add_app_template_filter(short_rule_name, "short")
    blueprint.add_app_template_filter(inline_md, "md")

    def rule_family(spec: dict | None, source: str = "") -> str:
        """The strategy's family (research/categories.py), for the breadcrumb 研究總覽 › family › #number."""
        from quant_platform.research.categories import classify

        try:
            return str(classify(spec or {}, source).get("family") or "") if spec else ""
        except (KeyError, TypeError, ValueError):
            return ""

    @blueprint.context_processor
    def layout_context() -> dict[str, object]:
        theme = request.cookies.get(THEME_COOKIE)
        return {
            "theme": theme if theme in THEMES else "dark",
            "asset_version": ASSET_VERSION,
            "taipei": TAIPEI,
            "market_session": market_session(
                datetime.now(TAIPEI), dependencies.market_calendar.calendar("TW")
            ),
        }

    @blueprint.get("/menu")
    def menu():
        """2026-11-17 (D-047): every page, sorted by kind of research — the phone's 「全部」."""
        return render_template("v2/menu.html", active_nav="menu")

    @blueprint.app_errorhandler(404)
    def not_found(error):
        """2026-11-15 (介面檢查 E-14：打錯網址是英文的 404 Not Found，沒有導覽、回不去): the site's own page, in Chinese,
        with the navigation and the ways on; JSON and the old API keep the plain answer."""
        wants_page = request.accept_mimetypes.accept_html and not request.path.startswith(("/api/", "/static/"))
        if not wants_page or request.path.endswith(".json"):
            return error
        path = request.path
        kind = ("rule" if path.startswith(("/research/rules/", "/research/forward/", "/research/recent/")) else
                "issue" if path.startswith("/issues/") else "stock" if path.startswith("/stock/") else "page")
        return render_template("v2/not_found.html", active_nav="", kind=kind, path=path, **layout_context()), 404

    def names_for(symbols) -> dict[str, str]:
        wanted = set(symbols)
        return {
            asset.symbol: asset.company_abbreviation or ""
            for asset in dependencies.research_universe_service.list_all()
            if asset.symbol in wanted
        }

    def backup_tile(now: datetime) -> dict[str, str]:
        service = dependencies.database_backup
        if service is None:
            return {"label": "資料庫備份", "state": "未啟用", "badge": "", "detail": "非 SQLite 檔案"}
        status = service.status(now)
        if status.latest is None:
            return {
                "label": "資料庫備份",
                "state": "尚無備份",
                "badge": "badge--warn",
                "detail": f"每日 03:00 自動備份，保留 {status.keep} 份",
            }
        latest = status.latest
        return {
            "label": "資料庫備份",
            "state": "逾期" if status.overdue else "正常",
            "badge": "badge--warn" if status.overdue else "badge--ok",
            "detail": (
                f"最近 {_taipei_text(latest.created)}・{latest.size_bytes / 2**30:.1f} GiB・"
                f"共 {status.count} 份（上限 {status.keep}）"
            ),
        }

    def system_alerts(now: datetime) -> list[str]:
        """Problems worth one line on the Today page (S6-W05); the System page has the details."""
        alerts = []
        local = now.astimezone(TAIPEI)
        if dependencies.database_backup is not None and backup_tile(now)["state"] == "逾期":
            alerts.append("資料庫備份逾期")
        latest: dict[tuple[str, str], object] = {}
        for run in dependencies.automation_service.overview().recent_runs:  # newest first
            latest.setdefault((run.job_name, run.market), run)
        for (job, market), run in latest.items():
            started = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=UTC)
            if run.status.value == "failed" and started.astimezone(TAIPEI).date() == local.date():
                alerts.append(f"{JOB_LABELS.get(job, job)}（{market}）今天執行失敗")
        # 2026-11-12 (problem register P6): the worker's jobs that ended on an error in the last 24 hours
        from quant_platform.scheduler import failures as job_failures

        failed_jobs = job_failures.recent(_instance_dir(dependencies.settings.database_url), now=local)
        if failed_jobs:
            alerts.append(f"排程工作最近 24 小時失敗 {len(failed_jobs)} 個：" + "、".join(row["name"] for row in failed_jobs[:2]))
        # 2026-11-13 (problem register P7): a factor or model the forward accounts read that stopped working
        from quant_platform.research import decay

        weak = decay.flagged(decay.latest(_instance_dir(dependencies.settings.database_url) / "research"))
        if weak:
            alerts.append(f"因子或模型最近變弱 {len(weak)} 個（研究 › 因子強弱 › 最近還準不準）："
                          + "、".join(f"{row['label'][:14]}（{row['accounts']} 個帳戶）" for row in weak[:2]))
        calendar = dependencies.market_calendar.calendar("TW")
        if (
            calendar.is_trading_day(local.date()) and local.time() >= time(15, 0)
            and not dependencies.daily_market_data_pipeline.is_fresh("TW", now)
        ):
            alerts.append("台股行情還沒更新到今天")
        last = dependencies.notification_service.status()["last"]
        if last is not None and last.status != "sent":
            alerts.append("LINE 最近一則通知失敗")
        memory = host_memory.memory_alert(host_memory.read_host_memory())
        if memory:
            alerts.append(memory)
        return alerts[:3]

    def onboarding_steps(investment_plan) -> dict[str, object]:
        """The "開始使用" checklist on the Today page; it stays until a plan and a deposit exist."""
        account = dependencies.actual_account_service.overview(include_shadow=False)
        deposited = any(flow.kind == "deposit" for flow in account.flows)
        line_ready = dependencies.notification_service.status()["configured"]
        steps = [
            {"label": "建立投資計畫", "hint": "每月投入、薪資日、策略與券商", "href": "/plan",
             "done": investment_plan is not None},
            {"label": "記錄入金", "hint": "目前證券帳戶的現金（含已持有股票的成本）", "href": "/holdings",
             "done": deposited},
            {"label": "回報已持有的股票或 ETF", "hint": "沒有持股可略過", "href": "/holdings", "done": bool(account.trades),
             "optional": True},
            {"label": "設定 LINE 通知", "hint": "專案資訊 › LINE 設定", "href": "/project/line", "done": line_ready,
             "optional": True},
        ]
        return {
            "steps": steps,
            "show": investment_plan is None or not deposited,
            "done": sum(1 for step in steps if step["done"]),
        }

    def line_tile() -> dict[str, str]:
        status = dependencies.notification_service.status()
        if not status["configured"]:
            return {"label": "LINE 通知", "state": "未設定", "badge": "",
                    "detail": ".env 填入 LINE 的 token 與 user ID（步驟見專案資訊「LINE 設定」）"}
        if not status["enabled"]:
            return {"label": "LINE 通知", "state": "已關閉", "badge": "badge--warn", "detail": "LINE_ENABLED=false"}
        last = status["last"]
        if last is None:
            return {"label": "LINE 通知", "state": "已啟用", "badge": "badge--ok", "detail": "尚未傳送過；可按下方測試"}
        failed = last.status != "sent"
        return {
            "label": "LINE 通知",
            "state": "最近一則失敗" if failed else "已啟用",
            "badge": "badge--bad" if failed else "badge--ok",
            "detail": f"最近 {_taipei_text(last.attempted_at)}・{last.subject.split('｜', 1)[-1]}"
            + (f"：{last.error[:60]}" if failed and last.error else ""),
        }

    def dividend_tile(now: datetime) -> dict[str, str]:
        """The ex-dividend previews (S5-W03): fetched every 12 hours, late after a day and a half."""
        calendar = dependencies.dividend_calendar
        updated = calendar.updated_at()
        if updated is None:
            return {"label": "除息資料", "state": "尚未更新", "badge": "",
                    "detail": "worker 啟動後一小時內抓取證交所、櫃買除權除息預告"}
        late = now - _aware(updated) > timedelta(hours=36)
        return {
            "label": "除息資料",
            "state": "逾期" if late else "正常",
            "badge": "badge--warn" if late else "badge--ok",
            "detail": f"{len(calendar.events())} 筆・更新於 {_taipei_text(updated)}",
        }

    def research_tile() -> dict[str, str]:
        base = _instance_dir(dependencies.settings.database_url) / "research" / "history"
        manifest_path = base / "manifest.json"
        if not manifest_path.is_file():
            building = (base / "raw").is_dir()
            return {
                "label": "研究資料",
                "state": "建立中" if building else "尚未建立",
                "badge": "badge--accent" if building else "badge--warn",
                "detail": "官方長歷史日線下載中（背景執行）" if building else "執行 research.history fetch",
            }
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            series = manifest.get("series") or {}
            last = max((entry.get("quality") or {}).get("last") or "" for entry in series.values())
        except (OSError, ValueError):
            return {"label": "研究資料", "state": "讀取失敗", "badge": "badge--bad", "detail": "manifest.json"}
        return {
            "label": "研究資料",
            "state": "已建立",
            "badge": "badge--ok",
            "detail": f"{len(series)} 個序列・資料到 {last or '—'}",
        }

    def orders_blocked(research_dir: Path, day: date | None, closes: dict[str, float]) -> list[str]:
        """2026-12-11: why the orders of ``day`` must not be followed (research/quality.py ``blocking``), [] when sound."""
        from quant_platform.research.quality import blocking

        if day is None:
            return []
        previous = dependencies.market_calendar.calendar("TW").previous_trading_day(day, inclusive=False)
        return blocking(research_dir / "history", previous, closes)

    quality_cache: dict[str, object] = {}

    def research_quality(now: datetime) -> dict[str, object] | None:
        """S9-W05 (2026-10-06): the research store's quality (research/quality.py), kept two minutes."""
        from quant_platform.research.quality import check, ex_rights_events

        local = now.astimezone(TAIPEI)
        calendar = dependencies.market_calendar.calendar("TW")
        day = local.date()
        try:
            if calendar.is_trading_day(day) and local.time() >= time(15, 20):
                expected = day
            else:
                expected = calendar.previous_trading_day(day, inclusive=not calendar.is_trading_day(day))
            sessions = [day - timedelta(days=offset) for offset in range(20)
                        if calendar.is_trading_day(day - timedelta(days=offset))]
        except ValueError:
            return None
        cached = quality_cache.get("value")
        if cached and quality_cache.get("expected") == expected and \
                (datetime.now(UTC) - quality_cache["at"]).total_seconds() < 120:
            return cached
        research = _instance_dir(dependencies.settings.database_url) / "research"
        if not (research / "history" / "stocks" / "twse").is_dir():
            return None
        value = check(research / "history", research, expected, sessions,
                      ex_rights_events(research / "history", expected.year))
        quality_cache.update({"value": value, "expected": expected, "at": datetime.now(UTC)})
        return value

    def price_quality(now: datetime) -> dict[str, object]:
        """S9-W03 (2026-10-06): what Today's orders depend on — the research history's listed, TPEx and ETF
        prices and unexplained moves beyond the limit (the chips and news lags belong on the system page)."""
        quality = research_quality(now)
        if quality is None:
            return quality_status("TW")
        rows = [row for row in quality["rows"] if row["name"] in ("上市個股日行情", "上櫃個股日行情", "ETF 與指數日線")]
        unexplained = [move for move in quality["moves"] if not move["explained"]]
        if any(row["status"] == "bad" for row in rows):
            label, badge = "落後", "badge--bad"
        elif unexplained or any(row["status"] != "ok" for row in rows):
            label, badge = "有提醒", "badge--warn"
        else:
            label, badge = "正常", "badge--ok"
        return {"label": label, "badge": badge, "excluded": quality["gone"], "computed": quality["expected"]}

    def quality_status(market: str) -> dict[str, object]:
        view = dependencies.data_quality_service.latest_view(market)
        if view is None:
            return {"label": "尚無檢查", "badge": "", "excluded": 0, "computed": "尚無"}
        status = view.snapshot.status.value
        label, badge = QUALITY_BADGES.get(status, (status, ""))
        return {
            "label": label,
            "badge": badge,
            "excluded": sum(1 for item in view.issues if item.excludes_asset),
            "computed": _taipei_text(view.snapshot.computed_at),
            "blocking": view.snapshot.blocking_issue_count,
        }

    @blueprint.get("/")
    def today():
        now = datetime.now(TAIPEI)
        calendar = dependencies.market_calendar.calendar("TW")
        day = now.date()
        is_trading = calendar.is_trading_day(day)
        closure = calendar.closure(day)
        label = f"{day:%m/%d}（{WEEKDAYS[day.weekday()]}）"
        if not is_trading:
            reason = closure.name if closure is not None and closure.source != "weekday" else "週末"
            label += f" · 休市（{reason}），下一個交易日 {calendar.next_trading_day(day):%m/%d}"
        # The after-hours odd-lot window (13:40–14:30); the page counts down to its
        # opening, then to its close, then says it is over (S6-W01).
        deadline = datetime.combine(day, time(14, 30), TAIPEI).isoformat() if is_trading else None
        opening = datetime.combine(day, time(13, 40), TAIPEI).isoformat() if is_trading else None
        # S9-W05: with the legacy research paused, the legacy after-hours AI plan is no longer made and
        # the page does not show it (no stale picks).
        legacy = not dependencies.settings.is_paused("legacy_research")
        plan = dependencies.after_hours_ai_service.plan_for_page() if legacy else None
        if plan is None:
            kind, reasons = "idle", []
        elif plan.orders and plan.submission_allowed:
            kind = "trade"
        elif not plan.orders and plan.headline.startswith(("今日不交易", "今日休市")):
            kind = "idle"
        else:
            kind = "hold"
        if plan is not None and plan.orders:
            # Order reasons are "訊號：…；部位：…；風險：…；回看：…"; the page keeps the
            # signal and the risk, the full text stays on the legacy after-hours page.
            reasons = [
                f"{order.symbol.split('.')[0]} "
                + "；".join(
                    part for part in order.reason.split("；")
                    if part.startswith(("訊號", "風險"))
                )
                for order in plan.orders[:3]
            ]
        elif plan is not None:
            reasons = [
                f"{blocker}（{count} 檔）"
                for blocker, count in Counter(
                    item.blocker for item in plan.watchlist if item.blocker
                ).most_common(3)
            ]
        market_date = (dependencies.prices.latest_market_date() if dependencies.prices is not None
                       else dependencies.daily_market_data_pipeline.latest_market_date("TW"))
        quality = price_quality(datetime.now(UTC))
        investment_plan = dependencies.investment_plan_service.current()
        plan_card = None
        if investment_plan is not None:
            upcoming = next_contribution_day(calendar, day, investment_plan.salary_day)
            plan_card = {
                "version": investment_plan.version,
                "amount": investment_plan.monthly_amount,
                "salary_day": investment_plan.salary_day,
                "strategy": strategy_name(investment_plan, dependencies.investment_plan_service.strategies()),
                "next": upcoming,
                "is_today": upcoming == day,
                "drawdown": investment_plan.max_drawdown_tolerance,
            }
        decision = dependencies.plan_decision_service.decide(now)
        decision_tone = {
            "invest": "trade", "rebalance": "trade", "idle": "idle",
        }.get(decision.kind, "hold")
        dividends_due = 0  # "需要留意" points to the holdings page's dividend card (S5-W03)
        drawdown_note = None  # the plan's acceptable drawdown: remind, never sell
        if investment_plan is not None:
            books = dependencies.actual_account_service.overview(include_shadow=False, include_history=True)
            if books.trades:
                dividends_due = len(dependencies.dividend_calendar.account_view(books.flows, books.trades, day)["due"])
            drawdown_note = drawdown_alert(books, investment_plan.max_drawdown_tolerance)
        growth = rolling = start = None
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        # 2026-11-15 (介面檢查 T-6：首頁每次開頁都重讀角色與滾動結果，2.5～4.8 秒): the roles page's view and the start
        # view are kept ready by the warm-up (ready_views); the home page reads them
        try:                      # 2026-10-16: this month's rolling forward test (with the roles' growth, one view)
            kept_roles = ready("roles", research_dir, lambda: roles_view(research_dir))
            growth, rolling = kept_roles.get("growth"), kept_roles.get("rolling")
        except Exception:  # noqa: BLE001
            logger.exception("Strategy roles failed")
        try:                      # 2026-11-15: 從這裡開始 — the six steps and what changed today
            # 2026-11-17: only as the warm-up keeps it. Computed here it took the first visitor after a deploy 83 s
            # (it needs the whole overview); for that first minute the tab says the numbers are being put together
            start = ready("start", research_dir, lambda: None)
            if start is None:
                _READY.pop(f"start|{Path(research_dir).resolve()}", None)      # ask again next time, do not keep "none"
        except Exception:  # noqa: BLE001
            logger.exception("Start view failed")
        issues_head = None
        try:                      # 2026-10-27 (使用者：在首頁的部分做一個初步警示): the issues' lights
            from quant_platform.research import issues as issue_tracker

            issues_head = issue_tracker.headline(issue_tracker.read(_instance_dir(dependencies.settings.database_url) / "research"))
        except Exception:  # noqa: BLE001
            logger.exception("Issue lights failed")
        approved_rules, approved_day, approved_blocked = [], None, []
        try:                      # 2026-12-07 (S10-W03): the rules the owner approved, today's orders for the account
            from quant_platform.research import approvals, my_orders

            approved = approvals.current(research_dir)
            if approved:
                kept_days = my_orders.days(research_dir)
                approved_day = kept_days[-1] if kept_days else None
                report = after_close_load(research_dir, approved_day) if approved_day else None
                basis = _default_basis(research_dir)
                pool = ready(f"pool:{basis}", research_dir, lambda: None)     # only as kept: not computed in the page
                if pool is None:
                    _READY.pop(f"pool:{basis}|{Path(research_dir).resolve()}", None)
                cash, held, _recorded = my_orders.account(
                    dependencies.actual_account_service.overview(include_shadow=False))
                closes = my_orders.closes(research_dir, approved_day) if approved_day else ({}, {})
                approved_blocked = orders_blocked(research_dir, approved_day, closes[0])
                approved_rules = my_orders.approved_today(approved, (report or {}).get("rules") or [],
                                                          (pool or {}).get("daily") or [], cash, held, *closes)
        except Exception:  # noqa: BLE001 — the page shows without the block
            logger.exception("The approved rules' orders failed")
        return render_template(
            "v2/today.html",
            active_nav="today",
            approved_rules=approved_rules,
            approved_blocked=approved_blocked,
            approved_day=approved_day,
            approved_is_today=approved_day == day,
            issues_head=issues_head,
            start=start,
            growth=growth,
            rolling=rolling,
            dividends_due=dividends_due,
            drawdown_note=drawdown_note,
            onboarding=onboarding_steps(investment_plan),
            alerts=system_alerts(now),
            plan=plan,
            plan_card=plan_card,
            decision=decision,
            decision_tone=decision_tone,
            kind=kind,
            today={"label": label},
            deadline_iso=deadline,
            opening_iso=opening,
            reasons=reasons,
            totals={
                "amount": sum(order.estimated_amount for order in plan.orders) if plan else 0,
                "cost": sum(order.estimated_cost for order in plan.orders) if plan else 0,
            },
            names=names_for(
                ([order.symbol for order in plan.orders] + [item.symbol for item in plan.watchlist] if plan else [])
                + [f"{order.symbol}.{suffix}" for order in decision.orders for suffix in ("TW", "TWO")]
            ),
            status={
                "decision_time": _taipei_text(plan.decision_time) if plan else (f"{market_date:%m/%d} 收盤" if market_date else "尚無"),
                "market_date": f"{market_date:%m/%d}" if market_date else "尚無",
                "quality_label": quality["label"],
                "quality_badge": quality["badge"],
                "excluded": quality["excluded"],
            },
        )

    def render_holdings(error: str | None = None, form: dict | None = None, status: int = 200, on: str = ""):
        # 2026-11-21 (使用者：整個 UI 非常慢): the old AI's paper account is shown only on /holdings?paper=1 (介面檢查 H-1); it was
        # worked out for every visit (0.3 s, 20 price lookups) and thrown away
        overview = dependencies.paper_trading_service.overview() if request.args.get("paper") else None
        actual = dependencies.actual_account_service.overview()
        symbols = [item.position.symbol for item in overview.positions] if overview is not None else []
        symbols += [f"{item.symbol}.{suffix}" for item in actual.holdings for suffix in ("TW", "TWO")]
        names = names_for(symbols)
        investment_plan = dependencies.investment_plan_service.current()
        tolerance = investment_plan.max_drawdown_tolerance if investment_plan else None
        today = datetime.now(TAIPEI).date()
        dividends = dependencies.dividend_calendar.account_view(actual.flows, actual.trades, today)
        dividends["updated_text"] = _taipei_text(dividends["updated_at"])
        lookup = None
        if on.strip():  # "任一日期可查兩帳戶差異" (S5-W04)
            try:
                day = date.fromisoformat(on.strip())
                lookup = {"error": "請選今天以前的日期"} if day > today else compare_on(actual, day)
            except ValueError:
                lookup = {"error": "日期格式是 YYYY-MM-DD"}
        return render_template(
            "v2/holdings.html",
            active_nav="holdings",
            overview=overview,
            actual=actual,
            dividends=dividends,
            lookup=lookup,
            on=on.strip(),
            scenarios=stress_scenarios(actual, tolerance) if actual.holdings else [],
            tolerance=tolerance,
            names=names,
            code_names={symbol.split(".")[0]: name for symbol, name in names.items()},
            flow_kinds=FLOW_KINDS,
            brokers=list(BROKERS.values()),
            broker_names={key: profile.name for key, profile in BROKERS.items()},
            default_broker=dependencies.actual_account_service.default_broker(),
            error=error,
            form=form or {},
            today_iso=today.isoformat(),
        ), status

    @blueprint.get("/holdings")
    def holdings():
        # "回報成交" on the Today page links here with the advised order (REQUIREMENTS §4);
        # the fill form starts from it and the user corrects price, shares and fee.
        # "記錄股利" on the dividend card starts the cash form from the estimate (S5-W03).
        if request.args.get("kind") == "dividend":
            form = {key: request.args[key] for key in ("symbol", "amount", "note") if key in request.args}
            return render_holdings(form={**form, "kind": "dividend", "form": "cash"})
        prefill = {key: request.args[key] for key in ("symbol", "side", "shares", "price", "broker") if key in request.args}
        return render_holdings(form={**prefill, "form": "trade"} if prefill else None, on=request.args.get("on", ""))

    @blueprint.post("/holdings/cash")
    def holdings_cash():
        try:
            saved = dependencies.actual_account_service.record_cash_flow(dict(request.form))
        except ActualAccountError as exc:
            return render_holdings(str(exc), {**dict(request.form), "form": "cash"}, 400)
        flash(f"已記錄{FLOW_KINDS[saved.kind]} {saved.amount:,.0f} 元（{saved.day}）。", "success")
        return redirect(url_for("v2.holdings"))

    @blueprint.post("/holdings/trade")
    def holdings_trade():
        try:
            saved = dependencies.actual_account_service.record_trade(dict(request.form))
        except ActualAccountError as exc:
            return render_holdings(str(exc), {**dict(request.form), "form": "trade"}, 400)
        side = "買進" if saved.side == "BUY" else "賣出"
        flash(f"已記錄 {saved.day} {side} {saved.symbol} {saved.shares:,} 股（手續費 {saved.fee} 元、證交稅 {saved.tax} 元）。", "success")
        return redirect(url_for("v2.holdings"))

    @blueprint.post("/holdings/void")
    def holdings_void():
        try:
            done = dependencies.actual_account_service.void(
                str(request.form.get("kind", "")), int(request.form.get("id", "0")),
                str(request.form.get("reason", "")),
            )
        except (ActualAccountError, ValueError) as exc:
            return render_holdings(str(exc), {}, 400)
        flash("已作廢該筆紀錄。" if done else "找不到該筆紀錄或已作廢。", "success" if done else "error")
        return redirect(url_for("v2.holdings"))

    def plan_preview(current, values: dict, catalog: dict, research: dict) -> dict[str, object]:
        """What a new plan version changes (S6-W03), shown before it is saved."""
        changes = []

        def compare(label: str, before: str, after: str) -> None:
            if before != after:
                changes.append({"label": label, "before": before, "after": after})

        def name(key: str) -> str:
            return catalog[key].name if key in catalog else key

        compare("每月投入", f"{current.monthly_amount:,.0f} 元", f"{values['monthly_amount']:,.0f} 元")
        compare("薪資日", f"每月 {current.salary_day} 日", f"每月 {values['salary_day']} 日")
        compare("採用策略", name(current.strategy_key), name(values["strategy_key"]))
        compare("券商", BROKERS.get(current.broker, BROKERS["conservative"]).name, BROKERS[values["broker"]].name)
        compare("可承受回撤", f"{current.max_drawdown_tolerance:.0%}", f"{values['max_drawdown_tolerance']:.0%}")
        compare("預計投資年數", f"{current.horizon_years or '—'}", f"{values['horizon_years'] or '—'}")
        compare("目標", current.goal or "—", values["goal"] or "—")
        impacts = []
        calendar = dependencies.market_calendar.calendar("TW")
        today = datetime.now(TAIPEI).date()
        before = next_contribution_day(calendar, today, current.salary_day)
        after = next_contribution_day(calendar, today, values["salary_day"])
        if before != after:
            impacts.append(f"下次薪資入帳日 {before:%m/%d} → {after:%m/%d}（遇休市順延）")
        if values["monthly_amount"] != current.monthly_amount:
            impacts.append(
                f"每年投入 {current.monthly_amount * 12:,.0f} → {values['monthly_amount'] * 12:,.0f} 元"
            )
        if values["strategy_key"] != current.strategy_key:
            for key in (current.strategy_key, values["strategy_key"]):
                row = research.get(name(key))
                if row and row.get("xirr") is not None:
                    three = row.get("three_year") or {}
                    impacts.append(
                        f"{name(key)}：歷史全期間 XIRR {row['xirr']:.2%}、最大回撤 {row['drawdown']:.0%}"
                        + (f"、3 年勝過定期定額 {three['win_ratio']:.0%}" if three.get("win_ratio") is not None else "")
                    )
        if values["broker"] != current.broker:
            impacts.append(f"今日建議的手續費、成交回報的預設手續費與影子帳戶改用{BROKERS[values['broker']].name}的費率")
        return {"changes": changes, "impacts": impacts, "version": current.version + 1}

    @blueprint.route("/plan", methods=["GET", "POST"])
    def plan():
        service = dependencies.investment_plan_service
        error = None
        preview = None
        form = dict(request.form) if request.method == "POST" else {}
        action = form.pop("action", "save")
        current = service.current()
        catalog = service.strategies()
        reports_dir = _instance_dir(dependencies.settings.database_url) / "research" / "reports"
        research = {
            row["name"]: row
            for row in report_rows(latest_reports(reports_dir, limit=20, period="full", kind="baseline"))
        }
        if request.method == "POST":
            try:
                if action == "preview" and current is not None:
                    # Changes are shown first; the confirmation posts the same values with action=save.
                    preview = plan_preview(
                        current, parse_plan_form(form, catalog, service.required_tolerance()), catalog, research)
                else:
                    saved = service.save(form)
            except InvestmentPlanError as exc:
                error = str(exc)
                logger.info("Plan form rejected: %s", error)
            else:
                if preview is None:
                    flash(f"已儲存投資計畫第 {saved.version} 版。", "success")
                    return redirect(url_for("v2.plan"))
        defaults = {
            "monthly_amount": f"{current.monthly_amount:.0f}" if current else "10000",
            "salary_day": str(current.salary_day) if current else "5",
            "strategy_key": current.strategy_key if current else "benchmark_dca",
            "max_drawdown_tolerance": f"{current.max_drawdown_tolerance * 100:g}" if current else "30",
            "horizon_years": str(current.horizon_years or "") if current else "",
            "goal": current.goal if current else "",
            "note": "",
            "broker": current.broker if current else "conservative",
        }
        return render_template(
            "v2/plan.html",
            active_nav="plan",
            current=current,
            current_strategy=strategy_name(current, catalog) if current else None,
            history=service.history(),
            # Approved candidates (key "approved:…") follow the built-in baselines.
            strategies=[(key, spec.name, spec.description) for key, spec in catalog.items()],
            strategy_names={key: spec.name for key, spec in catalog.items()},
            brokers=list(BROKERS.values()),
            broker_names={key: profile.name for key, profile in BROKERS.items()},
            current_broker=BROKERS.get(current.broker) if current else None,
            values={**defaults, **form},
            error=error,
            preview=preview,
            research=research,
        ), (400 if error else 200)

    @blueprint.get("/research")
    def research():
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        tab = request.args.get("tab", "overview")
        if tab == "tools":                 # S9-W05: the legacy pages moved to the system page
            return redirect(url_for("v2.system") + "#legacy-tools")
        if tab in OLD_RESEARCH_TABS:
            return redirect(url_for("v2.research", tab="legacy") + "#" + OLD_RESEARCH_TABS[tab])
        if tab == "forward":
            # 2026-10-29 (使用者：先點策略看總共有哪些策略、哪個表現好，從表現好的策略點到前向觀察一個一個去看；你現在還在給
            # 我用前向觀察作為總表): no master table of forward accounts — the overview lists the strategies, each
            # strategy's page has its forward observation
            return redirect(url_for("v2.research"))
        tab = tab if tab in RESEARCH_TABS else "overview"
        reports_dir = research_dir / "reports"
        # 2026-11-26: the search-round numbers below are on the legacy tab only; every tab worked them out (the registry
        # parsed for them: 3 s of the overview's first click)
        old = tab == "legacy"
        # 2026-11-20: kept ready by the warm-up (7 s of a cold overview: the registry read and verified again)
        ranking = ready("ranking", research_dir, lambda: trial_ranking(research_dir / "trials.jsonl", "development")) if old else None
        stats = latest_stats(research_dir / "stats", "development") if old else None
        if stats and str(stats.get("basis") or "")[:12] != ranking.get("basis"):
            stats = None  # computed on another data basis than the ranked trials
        best_dsr = None
        if stats and stats.get("candidates"):
            best = max(stats["candidates"], key=lambda item: item["dsr"]["deflated_sharpe"] or 0)
            best_dsr = {"name": best["name"], "value": best["dsr"]["deflated_sharpe"], "trials": best["dsr"].get("trials")}
        forward_rows = ForwardTracker(research_dir).summary() if tab == "forward" else []
        round_view = ready("round", research_dir, lambda: round_view_of(research_dir)) if old else None
        jobs = JobLog(research_dir).jobs()
        basis = _default_basis(research_dir)
        overview = ready(f"pool:{basis}", research_dir, lambda: pool_view(research_dir, basis=basis)) if tab == "overview" else None
        best = [row for row in overview["daily"] if row["tier"] in BEST_TIERS and not row["uses_0050"]] if overview else []
        best_total = len(best)
        # 2026-10-30: variants with the very same results are one row (pool.merge_same)
        # 2026-11-14 (使用者：回測加前向綜合評估 但前向權重較重): by pool.combine's score, the backtest money after it
        best = merge_same(sorted(best, key=lambda row: (-(row.get("combined") or 0), -(row.get("final_value") or 0))), limit=BEST_ROWS)
        downside = ready("downside", research_dir, lambda: downside_table(research_dir)) if tab == "overview" else None
        if downside:
            downside_total = len(downside)
            richest = {row["rule_hash"] for row in sorted(downside, key=lambda row: -(row.get("final_value") or 0))[:BEST_ROWS]}
            downside_rows = [row for row in downside if row.get("frontier") or row["rule_hash"] in richest]
        else:
            downside_total, downside_rows = 0, downside
        status = dashboard = None
        if tab == "overview":     # 2026-10-23: the dashboard first; a failure shows the rest of the page
            try:
                dashboard = ready("dashboard", research_dir, lambda: dashboard_data(research_dir))
            except Exception:  # noqa: BLE001
                logger.exception("Research dashboard failed")
        if tab == "overview":     # 2026-10-22 (使用者：研究首頁建一個表讓我快速知道現在狀況): never breaks the page
            try:
                from quant_platform.research.status import overview as research_status

                status = ready("status", research_dir, lambda: research_status(research_dir))
            except Exception:  # noqa: BLE001
                logger.exception("Research status table failed")
        return render_template(
            "v2/research.html",
            active_nav="research",
            countdown=kept_countdown(research_dir),          # 2026-11-22 (D-059): how long until the first T0
            agent=agent_status(dependencies.settings, research_dir),
            promotion=PromotionPipeline(
                research_dir, FORWARD_PLAN, **promotion_limits(dependencies.investment_plan_service.current()),
            ).overview() if old else None,
            weekly=weekly_report(research_dir, datetime.now(TAIPEI).date()) if old else None,
            tool_groups=TOOL_GROUPS,
            forward_rows=forward_rows,
            forward_start=FORWARD_START,
            # 2026-10-17: the stock accounts start the day after the month's rolling cutoff
            rolling_cutoff=cutoff_for(datetime.now(TAIPEI).date()).isoformat(),
            rolling_start=forward_common_start(datetime.now(TAIPEI).date()).isoformat(),
            stock_forward=ready("forward", research_dir, lambda: StockForwardTracker(research_dir).summary()),
            # 2026-10-23 (使用者：網頁很慢): the forward tab lists the FORWARD_ROWS best of each table (1,200 rows each
            # made it 3.5 MB); ?all=1 shows every account
            forward_limit=None if request.args.get("all") else FORWARD_ROWS,
            forward_board=forward_board_load(research_dir) if tab == "forward" else None,
            after_close=after_close_load(research_dir, datetime.now(TAIPEI).date()) if tab == "orders" else None,
            orders=(orders_view(research_dir, datetime.now(TAIPEI), dependencies.market_calendar.calendar("TW"), request.args)
                    if tab == "orders" else None),
            hypotheses=hypothesis_items(research_dir) if tab == "hypothesis" else None,
            research_tab=tab, jobs=jobs, factor_report=latest_factor_strength(research_dir / "factors"), status=status,
            factor_rows=factor_table(latest_factor_strength(research_dir / "factors")) if tab == "factors" else [],
            # 2026-11-13 (problem register P7): the factors and models the forward accounts read, watched every week
            decay=decay_view(research_dir) if tab == "factors" else None,
            ml=ml_view(research_dir) if tab == "ml" else None,
            robustness=robustness_latest(research_dir) if tab == "overview" else None,
            downside=downside_rows, downside_total=downside_total, best_total=best_total,
            search_scale=ready("scale", research_dir, lambda: search_scale(research_dir)) if tab == "overview" else None, dashboard=dashboard,
            news=news_view(research_dir, dependencies.settings) if tab == "news" else None,
            factor_columns=factor_columns(latest_factor_strength(research_dir / "factors")),
            overview=overview,
            best=best,
            yearly=yearly_matrix(research_dir, best) if best else None,
            forward_map={row["rule_hash"]: row for row in overview["forward_stocks"]} if overview else {},
            conclusions=research_conclusions(_project_root() / DOCS["research_method"][1]) if tab == "overview" else [],
            optimizations=research_optimizations(_project_root() / DOCS["research_results"][1]) if tab == "overview" else [],
            current_engine=__import__("quant_platform.research.daily", fromlist=["ENGINE_VERSION"]).ENGINE_VERSION,
            later_notes=(later_notes(_project_root() / DOCS["research_results"][1],
                                     max((row["date"][:10] for row in research_optimizations(
                                         _project_root() / DOCS["research_results"][1])), default="9999"))
                         if tab == "overview" else []),
            round_view=round_view,
            legacy=challenger_view(latest_challenger(research_dir / "legacy")) if old else None,
            ranking=ranking,
            stock_rules=stock_rule_rows(research_dir / "trials.jsonl", "development")[:25] if old else [],  # the pool page has them all
            stats=stats,
            best_dsr=best_dsr,
            # Baselines run on the full period; candidates never may (periods.check_gate).
            baseline_rows=report_rows(latest_reports(reports_dir, limit=20, period="full", kind="baseline")) if old else [],
        )

    @blueprint.get("/research/pool")
    def research_pool():
        """Every rule ever tried and where it stands (研究選手池); /research/pool.json is the same data."""
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        basis = request.args.get("basis") or _default_basis(research_dir)
        basis = basis if basis in ("seed", "lump_sum", "dca") else "seed"
        view = pool_for(research_dir, basis)
        picked = {key: (request.args.get(key) or "").strip() for key in POOL_FILTERS}
        # 2026-10-31 (使用者：你到底有沒有親自使用過系統): variants with the same results to the yuan are one row here
        # too (merge_same), as on the overview — 421 rules in 192 groups were listed one by one
        matched = merge_same([row for row in view["daily"] if pool_match(row, picked)])
        shown = matched if request.args.get("all") else matched[:POOL_ROWS]
        return render_template("v2/research_pool.html", active_nav="research", pool=view, daily_rows=shown,
                               daily_matched=len(matched), picked=picked, pool_rows=POOL_ROWS,
                               distinct=len(merge_same(view["daily"])) if any(picked.values()) else len(matched),
                               research_tab="pool", jobs=JobLog(research_dir).jobs(), counts=_basis_counts(research_dir),
                               # 2026-11-15 (介面檢查 PL-1：8,233、8,161、8,159 三個「規則數」沒寫各算什麼)
                               rule_counts={"all": len(view["daily"]), "with_0050": sum(1 for row in view["daily"] if row.get("uses_0050")),
                                            "full_track": (ready("dashboard", research_dir, lambda: dashboard_data(research_dir)) or {}).get("rules"),
                                            # 2026-11-21: the month's list is parsed (0.25 s) for one number — read it from the
                                            # roles view the warm-up keeps
                                            "graded": ((ready("roles", research_dir, lambda: roles_view(research_dir)) or {})
                                                       .get("rolling") or {}).get("graded")},
                               generated=datetime.now(TAIPEI).strftime("%Y-%m-%d %H:%M"))

    @blueprint.get("/research/pool.json")
    def research_pool_json():
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        basis = request.args.get("basis") or _default_basis(research_dir)
        view = dict(pool_for(research_dir, basis if basis in ("seed", "lump_sum", "dca") else "seed"))
        view["generated_at"] = datetime.now(TAIPEI).isoformat(timespec="seconds")
        return jsonify(view)

    @blueprint.get("/research/progress")
    def research_progress():
        """2026-10-23 (使用者：研究進展看不懂你想表達什麼): replaced by the overview's dashboard."""
        return redirect(url_for("v2.research"))

    @blueprint.get("/research/family/<path:family>")
    def research_family(family: str):
        """2026-10-23 (使用者：點深度學習就跳出浮動視窗顯示它目前大致的訓練狀況): one family, the dashboard's window."""
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        data = ready("dashboard", research_dir, lambda: dashboard_data(research_dir))
        found = next((item for item in data["families"] if item["family"] == family), None)
        if found is None:
            abort(404)
        from quant_platform.research.dashboard import family_charts

        return window_or_page(render_template("v2/research_family.html", family=found, labels=data["eras"]["labels"],
                                              benchmark=data["benchmark"], recent_benchmark=data["recent_benchmark"],
                                              charts=family_charts(research_dir, found, data["eras"])), family)

    @blueprint.get("/research/stress")
    def research_stress():
        """2026-10-24 (使用者：2008 年的金融海嘯你撐得過嗎): the stress test's window (research/stress.py)."""
        from quant_platform.research.stress import latest, protect_view

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        return window_or_page(render_template("v2/research_stress.html", report=latest(research_dir),
                                              protect=protect_view(latest(research_dir, "protect")),
                                              guards=latest(research_dir, "guards")), "大空頭壓力測試（2007 起）")

    @blueprint.get("/research/eras")
    def research_eras():
        """2026-10-23 (使用者：哪些前期賺很大、到後面變得比較不賺): the dashboard's window of faded and risen rules."""
        from quant_platform.research.eras import analyze

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        # 2026-11-15 (介面檢查 E-15：這個視窗要等 46.7 秒): the overview's ready view already holds this analysis
        # (dashboard.py "eras" is eras.analyze); the window reads it instead of analysing every rule again
        era = (ready("dashboard", research_dir, lambda: dashboard_data(research_dir)) or {}).get("eras") or analyze(research_dir)
        return window_or_page(render_template("v2/research_eras.html", era=era), "各時期還適用嗎")

    @blueprint.get("/research/t0-list")
    def research_t0_list():
        """2026-11-19 (使用者：我現在根本不知道到底可不可以上線): the dashboard's window of the rules T0 would be judged
        on today (research/progress.py t0_list)."""
        from quant_platform.research.numbers import first_dates
        from quant_platform.research.pool import pool_view
        from quant_platform.research.progress import t0_list

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        chained = ready("chained", research_dir, lambda: StockForwardTracker(research_dir).chained(datetime.now(TAIPEI).date()))
        pool = ready("pool:seed", research_dir, lambda: pool_view(research_dir, basis="seed"))
        summary = {row["rule_hash"]: row for row in
                   ready("forward", research_dir, lambda: StockForwardTracker(research_dir).summary())
                   if not row.get("stopped")}
        from quant_platform.research import approvals

        listed = t0_list(chained, pool["daily"], summary, first_dates(research_dir), research_dir)
        return window_or_page(render_template(
            "v2/research_t0_list.html", t=listed, approved=approvals.standing(research_dir, listed),
            approved_now=set(approvals.current(research_dir))),
            "判定清單：現在兩種算法都不輸 0050 的規則")

    @blueprint.post("/research/t0-list/<spec_hash>/<action>")
    def research_t0_approval(spec_hash: str, action: str):
        """2026-12-06 (roadmap S10-W02): the owner approves a T0 rule, or takes the approval back
        (research/approvals.py; an append-only ledger). It places no order and does not change Today's advice."""
        from quant_platform.research import approvals
        from quant_platform.research.numbers import first_dates
        from quant_platform.research.pool import pool_view
        from quant_platform.research.progress import t0_list

        if action not in approvals.ACTIONS or not re.fullmatch(r"[0-9a-f]{8,64}", spec_hash):
            abort(404)
        target = url_for("v2.research_t0_list") + "?page=1"
        if request.form.get("confirm") != "yes":
            flash("請先勾選「我看過這個規則的數字」。", "error")
            return redirect(target)
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        note = str(request.form.get("note", ""))
        try:
            if action == "approve":
                # the same kept views the list page showed (made again when the data under them changed): computing
                # them here took 110 s on 2026-12-06, for a button
                chained = ready("chained", research_dir, lambda: StockForwardTracker(research_dir).chained(datetime.now(TAIPEI).date()))
                pool = ready("pool:seed", research_dir, lambda: pool_view(research_dir, basis="seed"))
                summary = {row["rule_hash"]: row for row in
                           ready("forward", research_dir, lambda: StockForwardTracker(research_dir).summary())
                           if not row.get("stopped")}
                listed = t0_list(chained, pool["daily"], summary, first_dates(research_dir), research_dir)
                event = approvals.approve(research_dir, spec_hash, listed, note)
            else:
                event = approvals.revoke(research_dir, spec_hash, note)
        except approvals.ApprovalError as exc:
            flash(str(exc), "error")
        else:
            flash(f"已{'核准' if action == 'approve' else '撤銷核准'}「{event.get('name')}」。"
                  + ("「你的單」頁會把它排在最前面；不會自動下單。" if action == "approve" else ""), "success")
        return redirect(target)

    @blueprint.get("/research/searches")
    def research_searches():
        """2026-10-26 (使用者：上億個策略訓練後的結果跟數據還有訓練狀況我完全沒有看到): the dashboard's window of every
        search round."""
        from quant_platform.research.checks import funnel
        from quant_platform.research.pool import pool_view

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        return window_or_page(render_template(
            "v2/research_searches.html",
            f=funnel(research_dir, ready("pool:seed", research_dir, lambda: pool_view(research_dir, basis="seed"))["daily"])),
            "大搜尋：每一輪")

    @blueprint.get("/issues")
    def issues_page():
        """2026-10-27 (使用者：左邊再加一個議題追蹤，針對現在市場上的議題進行追蹤 — AI 科技巨頭支出的風險、營收、景氣；
        台灣房市跟股市；盡可能用圖、表格讓人理解，什麼項目可以警示、什麼項目可以告警): research/issues.py."""
        from quant_platform.research import issues as issue_tracker
        from quant_platform.research.issue_notes import CANDIDATES

        # 2026-10-28 (使用者：每個議題弄成一個專案去追蹤；還有什麼議題值得追蹤，我是叫你列): the projects and the proposals
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        payload = issue_tracker.read(research_dir)
        topics = (payload or {}).get("topics") or []
        return render_template("v2/issues.html", active_nav="issues", payload=payload, groups=issue_tracker.GROUPS,
                               candidates=sorted(CANDIDATES, key=lambda item: item["priority"]),
                               notes={topic["key"]: issue_tracker.note(topic) for topic in topics if issue_tracker.note(topic)},
                               owners={item["id"]: topic for topic in topics for item in topic["indicators"]},
                               changes=issue_tracker.changes(research_dir))

    @blueprint.get("/issues/<key>")
    def issue_project_page(key: str):
        """2026-10-28 (使用者：每個議題弄成一個專案去追蹤，你現在全部混在一起我要怎麼看): one project's page."""
        from quant_platform.research import issues as issue_tracker

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        payload = issue_tracker.read(research_dir)
        topic = issue_tracker.project(payload, key)
        if topic is None:
            abort(404)
        return render_template("v2/issue_project.html", active_nav="issues", payload=payload, topic=topic,
                               note=issue_tracker.note(topic), charts=issue_tracker.charts(payload),
                               changes=issue_tracker.project_changes(research_dir, topic))

    @blueprint.get("/research/distribution")
    def research_distribution():
        """2026-10-26 (使用者：每個策略在 x 軸的哪一點，左邊右邊分別是哪個策略賺比較多錢): the dashboard's window of the end
        money's spread — every rule a point, and who sits on each side."""
        from quant_platform.research import distribution
        from quant_platform.research.pool import pool_view

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        key = request.args.get("track") if request.args.get("track") in (*distribution.TRACKS, "forward") else "recent"
        rows = ready("pool:seed", research_dir, lambda: pool_view(research_dir, basis="seed"))["daily"]
        if key == "forward":       # 2026-10-27 (使用者：獲益的那些分佈圖我也要看): the forward accounts, all sold
            from quant_platform.research.stock_forward import StockForwardTracker

            start = forward_common_start(datetime.now(TAIPEI).date()).isoformat()
            found = distribution.forward_view(rows, ready("forward", research_dir, lambda: StockForwardTracker(research_dir).summary()), start)
        else:
            # 2026-11-21 (使用者：整個 UI 非常慢；每個類別點開要 4～6 秒、點第二次還是): the view of every rule's end money is
            # kept ready by the warm-up like the pool it reads; computed here each click it took 4–6 s
            found = ready("distribution", research_dir, lambda: distribution.view(research_dir, rows))
        whole = found.get(key)
        # 2026-10-27 (使用者：深度學習、RL、多因子、趨勢動能這些類別的分佈在哪一個位置): one category on the same axis
        family = request.args.get("family") or ""
        track = distribution.focus(whole, family) if whole and family else whole
        svg = distribution.charts({key: track}, with_dots=True)[key] if track else ""
        return window_or_page(render_template("v2/research_distribution.html", key=key, track=track, whole=whole,
                                              family=family, svg=svg, tracks=distribution.TRACKS, sides=distribution.SIDES),
                              "每個策略最後有多少錢" + (f"：{family}" if family else ""))

    @blueprint.get("/research/checks")
    def research_checks():
        """2026-10-26 (使用者：你現在全部都是正確的嗎): the dashboard's window of every check, how it is done, its result."""
        from quant_platform.research.checks import correctness

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        return window_or_page(render_template("v2/research_checks.html", checks=correctness(research_dir)), "正確性核對")

    @blueprint.get("/research/rules/<spec_hash>")
    def research_rule(spec_hash: str):
        """One rule's every backtest run (periods, cash flows, yearly gaps, value chart) and forward record."""
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        detail = rule_detail(research_dir, spec_hash)
        if detail is None:
            abort(404)
        return render_template("v2/research_rule.html", active_nav="research", rule=detail, research_tab="pool",
                               family=rule_family(detail.get("spec"), detail.get("source") or ""),
                               jobs=JobLog(research_dir).jobs())

    @blueprint.get("/research/no")
    @blueprint.get("/research/no/<int:number>")
    def research_number(number: int | None = None):
        """2026-10-28: a strategy by its number (#7339 or 7339 typed in the box on every strategy page)."""
        from quant_platform.research.numbers import spec_of

        if number is None:
            from quant_platform.research.numbers import experiment_spec

            experiment = experiment_spec(request.args.get("n") or "")      # 2026-11-08: E1, E2, … have only a forward page
            if experiment:
                return redirect(url_for("v2.research_forward", rule_hash=experiment))
            typed = "".join(ch for ch in (request.args.get("n") or "") if ch.isdigit())
            if not typed:
                return redirect(url_for("v2.research_pool"))
            number = int(typed)
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        spec = spec_of(research_dir, number)
        if spec is None:
            # 2026-11-15 (介面檢查 E-1): the number of a later run of a rule opens that rule and says its fixed number
            from quant_platform.research.numbers import label, spec_of_run

            spec = spec_of_run(research_dir, number)
            if spec is not None:
                flash(f"#{number} 是這個策略後來某一次重跑的試驗編號；它的固定編號是 {label(research_dir, spec)}。", "info")
        if spec is None:
            flash(f"沒有編號 #{number} 的策略。請確認號碼，或在下面的選手池用名稱搜尋。", "error")
            return redirect(url_for("v2.research_pool"))
        return redirect(url_for("v2.research_rule", spec_hash=spec))

    @blueprint.get("/research/my-orders")
    def research_my_orders():
        """2026-11-14 (使用者：先做一個只能看的頁面「照這個規則，今天你的帳戶要買賣什麼」包括沒買到時隔天怎麼調整):
        read-only — a rule's forward account after today's close, brought to the owner's cash and holdings."""
        from quant_platform.research import my_orders

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        kept = my_orders.days(research_dir)
        day = kept[-1] if kept else None
        report = after_close_load(research_dir, day) if day else None
        entries = [entry for entry in (report or {}).get("rules") or [] if not entry.get("error")]
        basis = _default_basis(research_dir)
        pool = ready(f"pool:{basis}", research_dir, lambda: pool_view(research_dir, basis=basis)) if entries else None
        from quant_platform.research import approvals

        options = my_orders.choices(entries, (pool or {}).get("daily") or [], approved=set(approvals.current(research_dir)))
        wanted = request.args.get("rule", "").strip()
        by_hash = {str(entry["rule_hash"]): entry for entry in entries}
        chosen = by_hash.get(wanted) or (by_hash.get(options[0]["rule_hash"]) if options else None)
        cash, held, recorded = my_orders.account(dependencies.actual_account_service.overview(include_shadow=False))
        money = None
        if not recorded:                       # nothing recorded on the holdings page: an example from cash alone
            try:
                money = min(max(float(request.args.get("money", "300000").replace(",", "")), 10_000.0), 1e9)
            except ValueError:
                money = 300_000.0
            cash, held = money, {}
        result, blocked = None, []
        if chosen:
            today, before = my_orders.closes(research_dir, day)
            blocked = orders_blocked(research_dir, day, today)
            result = my_orders.plan(chosen, cash, held, today, before)
        return render_template("v2/research_my_orders.html", active_nav="research", research_tab="my-orders",
                               day=day, today=datetime.now(TAIPEI).date(), report=report, options=options,
                               chosen=chosen, result=result, blocked=blocked, recorded=recorded, money=money,
                               jobs=JobLog(research_dir).jobs())

    @blueprint.get("/research/agents")
    def research_agents():
        """2026-11-20 (使用者：專門研究透過 AI Agent 做股票投資的策略 AI; D-050): the agent lab — every design's decision
        of the day, the board, behaviour, replays and the memory probe, read from the lab's files (research/agent_lab)."""
        from quant_platform.research.agent_lab import view as lab_view

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        return render_template("v2/research_agents.html", active_nav="research", research_tab="agents",
                               jobs=JobLog(research_dir).jobs(), **lab_view.page(research_dir))

    @blueprint.get("/research/forward/<rule_hash>")
    def research_forward(rule_hash: str):
        """One forward-observed rule: holdings, every trade since it started, value against 0050."""
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        detail = StockForwardTracker(research_dir).detail(rule_hash)
        if detail is None:
            abort(404)
        chart = value_chart({row["date"]: [row["value"], row["benchmark"], row["contributed"]] for row in detail["series"]},
                            counted={row["date"]: row["counted"] for row in detail["series"] if "counted" in row},
                            zoom=True)
        from quant_platform.research.stock_forward import trade_chart

        # 2026-10-20: every sale, cumulated; 2026-10-29: ending on the result counted (gains once sold, every loss)
        trades_chart = trade_chart(detail["trades"], detail.get("results"), counted=detail.get("kept"))
        board = forward_board_load(research_dir) or {}         # 2026-10-17: the same rule on the common start line
        board_row = next((row for row in board.get("rows") or [] if row.get("rule_hash") == rule_hash), None)
        if board.get("common_start") != forward_common_start(datetime.now(TAIPEI).date()).isoformat():
            board_row = None                                    # 2026-10-17: last month's start line is not shown
        from quant_platform.research.daily import FORWARD_SESSIONS

        chained = ready("chained", research_dir, dict)      # the warm-up's; computed here it held the page over two minutes
        return render_template("v2/research_forward.html", active_nav="research", forward=detail, chart=chart,
                               trades_chart=trades_chart, board=board, board_row=board_row, research_tab="overview",
                               chain=(chained or {}).get(rule_hash), chain_needed=FORWARD_SESSIONS,
                               family=rule_family((detail["item"].get("rule") if detail["item"].get("kind") in ("daily", "blend")
                                                   else None)),
                               execution=execution_text(detail["item"].get("rule") or {}),
                               jobs=JobLog(research_dir).jobs())

    @blueprint.get("/research/roles")
    def research_roles():
        """2026-10-16 (使用者：策略是我的角色，我要知道每個角色成長了多少): every strategy role, its growth and metrics."""
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        # 2026-10-30 (使用者：UI、UX 優化了嗎；研究頁 5 秒內): computed at every visit it took 17.9 s — now from the
        # background warm-up like the other research views
        view = ready("roles", research_dir, lambda: roles_view(research_dir))
        return render_template("v2/research_roles.html", active_nav="research", research_tab="roles",
                               jobs=JobLog(research_dir).jobs(), **view)

    @blueprint.get("/research/knowledge")
    def research_knowledge():
        """2026-10-22 (使用者：我所有的失敗紀錄都要記起來，作為知識庫，讓後面的人可以用 AI 問他的決策、確認可不可行、
        回測狀況): research/knowledge.py — ask (the model answers from the records only), the failures, every record."""
        from quant_platform.research import knowledge

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        try:
            built = knowledge.ensure(_project_root(), research_dir)
        except Exception:
            logger.exception("Knowledge base build failed")
            built = knowledge.meta(research_dir)
        question = (request.args.get("q") or "").strip()[:500]
        kind, verdict = request.args.get("kind") or "", request.args.get("verdict") or ""
        client, ai = knowledge.ai_status(dependencies.settings, research_dir)
        # 2026-10-22 (使用者：向量資料庫可用 BGE-M3、Qdrant): the meaning's ranking fused with the keywords'
        meaning = knowledge.semantic(research_dir, question, _project_root()) if question else None
        answer = (knowledge.ask(research_dir, question, client, semantic_ids=meaning)
                  if question and request.args.get("ai") == "1" else None)
        results = (knowledge.search(research_dir, question, limit=40, kinds=(kind,) if kind else None,
                                    verdicts=(verdict,) if verdict else None, semantic_ids=meaning) if question else [])
        everything = knowledge.entries(research_dir)
        from quant_platform.research import knowledge_vectors

        vectors = knowledge_vectors.status(research_dir)
        return render_template(
            "v2/research_knowledge.html", active_nav="research", research_tab="knowledge", built=built,
            question=question, answer=answer, results=results, kind=kind, verdict=verdict, ai=ai,
            mode=("語意（BGE-M3，Qdrant）＋關鍵字" if meaning is not None else "關鍵字") if question else "",
            vectors=vectors,
            examples=knowledge.EXAMPLES, gist=knowledge.gist, failures=knowledge.failures(research_dir),
            failed_total=sum(1 for entry in everything if entry["verdict"] in knowledge.FAILED),
            failed_trials=sum(1 for entry in everything if entry["kind"] == "試驗" and entry["verdict"] == "失敗"),
            scan_candidates=knowledge.scan_total(research_dir), counts=knowledge.counts(research_dir),
            listing=knowledge.listed(research_dir, kind, verdict) if (kind or verdict) and not question else [],
            recent=knowledge.recent_questions(research_dir))

    @blueprint.get("/research/knowledge.json")
    def research_knowledge_json():
        """The same for other tools and agents: ?q= (and ai=1 for the model's answer)."""
        from quant_platform.research import knowledge

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        built = knowledge.ensure(_project_root(), research_dir)
        question = (request.args.get("q") or "").strip()[:500]
        limit = max(1, min(100, int(request.args.get("limit") or 20)))
        meaning = knowledge.semantic(research_dir, question, _project_root()) if question else None
        payload = {"built": built, "question": question, "semantic": meaning is not None,
                   "results": knowledge.search(research_dir, question, limit=limit, semantic_ids=meaning) if question else []}
        if question and request.args.get("ai") == "1":
            client, _ai = knowledge.ai_status(dependencies.settings, research_dir)
            payload["answer"] = knowledge.ask(research_dir, question, client, semantic_ids=meaning)
        return jsonify(payload)

    @blueprint.get("/research/knowledge/<entry_id>")
    def research_knowledge_entry(entry_id: str):
        from quant_platform.research import knowledge

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        knowledge.ensure(_project_root(), research_dir)
        entry = knowledge.find(research_dir, entry_id)
        if entry is None:
            abort(404)
        trials = [found for number in entry.get("trials") or [] if entry["kind"] != "試驗"
                  for found in [knowledge.find(research_dir, f"T-{number}")] if found]
        return render_template("v2/research_knowledge_entry.html", active_nav="research", research_tab="knowledge",
                               entry=entry, trials=trials, gist=knowledge.gist)

    @blueprint.get("/research/rl")
    def research_rl():
        """2026-10-16 (使用者：我要怎麼看到學習的狀況？): every RL robot's yearly learning record."""
        from quant_platform.research.model import models_root
        from quant_platform.research.rl_status import engine, labels, view

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        robots = view(models_root(research_dir / "history"))
        early = ml_view(research_dir)            # 2026-10-17: the early RL work, moved here from the model page
        shown = {robot.get("version") for robot in robots}
        early = {"tech": [robot for robot in early["tech"] if robot.get("version") not in shown], "rl": early["rl"]}
        return render_template("v2/research_rl.html", active_nav="research", research_tab="rl",
                               robots=robots, labels=labels(), early=early,
                               engine=engine(research_dir), jobs=JobLog(research_dir).jobs())

    @blueprint.get("/research/recent/<rule_hash>")
    def research_recent(rule_hash: str):
        """2026-10-13: the last three months of one strategy — every order, its holdings, value against 0050."""
        if not re.fullmatch(r"[0-9a-zA-Z_-]{8,80}", rule_hash):
            abort(404)
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        replay = forward_recent_load(research_dir, rule_hash)
        if replay is None or "curve" not in replay:
            abort(404)
        chart = value_chart({row["date"]: [row["value"], row["benchmark"], row["contributed"]] for row in replay["curve"]})
        by_day: dict[str, list] = {}
        for trade in replay["trades"]:
            by_day.setdefault(trade["date"], []).append(trade)
        return render_template("v2/research_recent.html", active_nav="research", recent=replay, chart=chart,
                               trade_days=sorted(by_day.items(), reverse=True), research_tab="overview",
                               jobs=JobLog(research_dir).jobs())

    @blueprint.get("/research/rules/<spec_hash>.json")
    def research_rule_json(spec_hash: str):
        detail = rule_detail(_instance_dir(dependencies.settings.database_url) / "research", spec_hash)
        if detail is None:
            abort(404)
        return jsonify(detail)

    def _stock_context(research_dir: Path) -> tuple[dict | None, dict[str, str]]:
        from quant_platform.research.snapshot import load as load_snapshot

        report = latest_factor_strength(research_dir / "factors")
        verdicts = {}
        if report and report.get("design") == "recent":
            verdicts = {row["factor"]: row["verdict"] for row in factor_table(report)}
        return load_snapshot(research_dir), verdicts

    @blueprint.get("/market")
    def market_overview():
        """S9-W05 (2026-10-06): TAIEX against its 200-day average, the market's breadth, industries and the
        day's movers, from the nightly snapshot."""
        from quant_platform.research.snapshot import load as load_snapshot
        from quant_platform.research.snapshot import market_view

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        return render_template("v2/market.html", active_nav="market", market=market_view(load_snapshot(research_dir)))

    @blueprint.get("/market/live")
    def market_live():
        """2026-10-22 (使用者 2026-10-20：我也要這個——盤中資金流向): the session's money by industry and stock, bought at
        the ask or sold at the bid, from FinMind's snapshots (research/live_flow.py; display only)."""
        from quant_platform.research import live_flow
        from quant_platform.research.snapshot import load as load_snapshot

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        page = live_flow.latest(research_dir)
        names = {code: item.get("name", "") for code, item in ((load_snapshot(research_dir) or {}).get("stocks") or {}).items()}
        if page:
            for row in page["stocks"] + page["industries"]:
                code = row.get("code") or row.get("leader")
                row["name"] = names.get(code or "", "")
            total = sum(entry["amount"] for entry in page["industries"])
            page["total"] = total
            page["net"] = sum(entry["net"] for entry in page["industries"])
            page["up"] = sum(entry["up"] for entry in page["industries"])
            page["down"] = sum(entry["down"] for entry in page["industries"])
            page["buyers"] = [row for row in page["stocks"] if row["net"] > 0][:30]
            page["sellers"] = sorted((row for row in page["stocks"] if row["net"] < 0), key=lambda row: row["net"])[:30]
        now = datetime.now(TAIPEI)
        ended = live_flow.plan_ended(research_dir, now.date())
        live = (ended is None and dependencies.market_calendar.calendar("TW").is_trading_day(now.date())
                and time(8, 59) <= now.time() <= time(13, 31))
        return render_template("v2/live.html", active_nav="market", page=page, live=live, ended=ended)

    @blueprint.get("/market/live.json")
    def market_live_json():
        from quant_platform.research import live_flow

        return jsonify(live_flow.latest(_instance_dir(dependencies.settings.database_url) / "research") or {})

    @blueprint.get("/stock")
    def stock_search():
        """S9-W05: find a stock by code or name (listed and TPEx)."""
        from quant_platform.research.snapshot import search

        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        query = (request.args.get("q") or "").strip()
        snapshot, _verdicts = _stock_context(research_dir)
        results = search(snapshot, query, limit=21) if query else []
        if results and (len(results) == 1 or results[0]["code"] == query.upper()):
            return redirect(url_for("v2.stock_page", code=results[0]["code"]))
        return render_template("v2/stock.html", active_nav="stock", page=None, query=query, results=results[:20],
                               more=len(results) > 20, snapshot_date=(snapshot or {}).get("date"))

    @blueprint.get("/stock/<code>")
    def stock_page(code: str):
        """S9-W05 (2026-10-05): one stock's daily candles, every factor's value and market rank on the
        latest session (the nightly snapshot), and which forward-observed rules hold it."""
        from quant_platform.research.snapshot import view as stock_view

        code = code.upper().removesuffix(".TWO").removesuffix(".TW")
        if not re.fullmatch(r"[0-9A-Z]{4,6}", code):
            abort(404)
        if code.startswith("00"):          # 2026-10-21 (稽核：/stock/0050 是 404): an ETF has no stock page — the market's
            return redirect("/market")
        research_dir = _instance_dir(dependencies.settings.database_url) / "research"
        snapshot, verdicts = _stock_context(research_dir)
        holders = []
        # 2026-11-21 (使用者：整個 UI 非常慢): the first stock page after each restart took 16 s — it worked out the forward
        # accounts' whole summary itself (213,000 record lines); the view the warm-up keeps is read like every other page does
        for row in ready("forward", research_dir, lambda: StockForwardTracker(research_dir).summary()):
            if row.get("stopped"):                  # 2026-10-15: a stopped account's last holdings are not holdings
                continue
            for item in row["holdings"]:
                if item.get("code") == code and row["value"]:
                    value = float(item.get("units") or 0) * float(item.get("close") or 0)
                    holders.append({"name": row["name"], "rule_hash": row["rule_hash"], "since": row["since"],
                                    "share": value / row["value"], "date": row["date"]})
        page = stock_view(research_dir / "history", research_dir, code, snapshot, holders, verdicts)
        if page is None:
            return render_template("v2/stock.html", active_nav="stock", page=None, query=code, results=[],
                                   snapshot_date=(snapshot or {}).get("date"), missing=True), 404
        return render_template("v2/stock.html", active_nav="stock", page=page, query="", results=[],
                               snapshot_date=(snapshot or {}).get("date"))

    @blueprint.get("/research/jobs.json")
    def research_jobs_json():
        return jsonify(JobLog(_instance_dir(dependencies.settings.database_url) / "research").jobs())

    @blueprint.post("/research/hypotheses")
    def research_hypothesis():
        """2026-10-13: the owner's idea, queued for the background check (research/hypothesis.py)."""
        target = url_for("v2.research", tab="hypothesis")
        try:
            item = hypothesis_submit(_instance_dir(dependencies.settings.database_url) / "research",
                                     str(request.form.get("text", "")))
        except ValueError as exc:
            flash(str(exc), "error")
        else:
            flash(f"已收到假設，幾分鐘內在背景檢驗（編號 {item['id']}）。", "success")
        return redirect(target)

    @blueprint.post("/research/promotions/<spec_hash>/<action>")
    def research_promotion(spec_hash: str, action: str):
        """The user's approval or revocation of a promoted candidate (S4-W06)."""
        if action not in {"approve", "revoke"} or not re.fullmatch(r"[0-9a-f]{64}", spec_hash):
            abort(404)
        target = url_for("v2.research") + "#promotion"
        if request.form.get("confirm") != "yes":
            flash("請先勾選「我已看過證據」。", "error")
            return redirect(target)
        pipeline = PromotionPipeline(
            _instance_dir(dependencies.settings.database_url) / "research", FORWARD_PLAN,
            **promotion_limits(dependencies.investment_plan_service.current()),
        )
        note = str(request.form.get("note", ""))
        try:
            event = pipeline.approve(spec_hash, note) if action == "approve" else pipeline.revoke(spec_hash, note)
        except ResearchGateError as exc:
            flash(str(exc), "error")
        else:
            flash(f"已{'核准' if action == 'approve' else '撤銷'}「{event.name}」。"
                  + ("計畫頁現在可以選用這個策略。" if action == "approve" else ""), "success")
        return redirect(target)

    @blueprint.get("/system")
    def system():
        health = dependencies.health_service.check()
        now = datetime.now(UTC)
        items = [{
            "label": "服務與資料庫",
            "state": "正常" if health.status == "healthy" else "異常",
            "badge": "badge--ok" if health.status == "healthy" else "badge--bad",
            "detail": f"資料庫 {health.database}",
        }]
        quality = research_quality(now)
        rows = {row["name"]: row for row in quality["rows"]} if quality else {}
        listed = rows.get("上市個股日行情") or {}
        items.append({                     # S9-W05: the research store is the price source (S9-W03)
            "label": "台股行情",
            "state": {"ok": "最新", "warn": "落後", "bad": "落後"}.get(listed.get("status"), "尚無資料"),
            "badge": "badge--ok" if listed.get("status") == "ok" else "badge--warn",
            "detail": f"研究資料最新收盤 {listed.get('last') or '—'}（應有 {quality['expected']}）" if quality else "尚無資料",
        })
        latest = dependencies.daily_market_data_pipeline.latest_market_date("US", now)
        fresh = dependencies.daily_market_data_pipeline.is_fresh("US", now)
        items.append({
            "label": "美股行情",
            "state": "最新" if fresh else "落後",
            "badge": "badge--ok" if fresh else "badge--warn",
            "detail": f"最新收盤 {latest:%Y-%m-%d}" if latest else "尚無資料",
        })
        if quality:
            unexplained = [move for move in quality["moves"] if not move["explained"]]
            items.append({
                "label": "台股資料品質",
                "state": {"ok": "正常", "warn": "有提醒", "bad": "有問題"}[quality["status"]],
                "badge": {"ok": "badge--ok", "warn": "badge--warn", "bad": "badge--bad"}[quality["status"]],
                "detail": f"{sum(row['status'] == 'ok' for row in quality['rows'])}／{len(quality['rows'])} 項最新；"
                          f"超過漲跌幅 {len(unexplained)} 檔",
            })
        calendar_status = dependencies.market_calendar.status(now.astimezone(TAIPEI).date())
        years = calendar_status["covered_years"]
        manual = len(calendar_status["manual_closures"])
        items.append({
            "label": "交易日曆",
            "state": "已收錄今年" if calendar_status["current_year_covered"] else "缺今年資料",
            "badge": "badge--ok" if calendar_status["current_year_covered"] else "badge--warn",
            "detail": f"{years[0]}–{years[-1]} 年；人工休市 {manual} 筆" if years else "尚無資料",
        })
        items.append(backup_tile(now))
        items.append(research_tile())
        items.append(dividend_tile(now))
        items.append(host_memory.memory_tile(host_memory.read_host_memory()))
        from quant_platform.application import test_runs     # 2026-10-20: the weekly test suite

        items.append(test_runs.tile(test_runs.latest(_project_root() / "instance" / "test_runs"), now))
        from quant_platform.research import invariants         # 2026-10-20: the owner's decisions checked daily

        items.append(invariants.tile(invariants.latest(_instance_dir(dependencies.settings.database_url) / "research")))
        items.append(line_tile())
        access_on = dependencies.settings.auth_mode == "cloudflare-access"
        items.append({
            "label": "外網發布",
            "state": "Home 統一登入" if access_on else "僅限本機",
            "badge": "badge--ok" if access_on else "",
            "detail": dependencies.settings.public_url or "stockresearch.pimi-sunsun.com（設定中）",
        })
        overview = dependencies.automation_service.overview()
        schedule = [
            {
                "at": time(item.hour, item.minute),
                "name": item.display_name,
                "rule": WEEKDAY_RULES.get(item.weekdays, item.weekdays)
                + ("；休市日略過" if item.market == "TW" else ""),
                "enabled": item.enabled,
            }
            for item in overview.schedules
        ] + [
            {"at": at, "name": name, "rule": rule, "enabled": True}
            for at, name, rule in MAINTENANCE_JOBS
        ] + [{
            "at": time(dependencies.settings.research_agent_hour, 0),
            "name": "AI 研究員",
            "rule": f"每晚；只用開發期，每月上限 US${dependencies.settings.research_agent_monthly_budget_usd:g}",
            "enabled": dependencies.settings.research_agent_enabled,
        }]
        schedule.sort(key=lambda item: item["at"])
        runs = []
        for run in overview.recent_runs[:12]:
            status_label, badge = STATUS_BADGES.get(run.status.value, (run.status.value, ""))
            runs.append({
                "started": _taipei_text(run.started_at),
                "job": JOB_LABELS.get(run.job_name, run.job_name),
                "market": run.market,
                "status": status_label,
                "badge": badge,
            })
        for item in items:
            item["tone"] = _tone(item["badge"])
        return render_template(
            "v2/system.html",
            active_nav="system",
            health_items=items,
            recent_runs=runs,
            schedule=schedule,
            background_jobs=BACKGROUND_JOBS,
            paused_modules=[
                label for name, label in PAUSABLE_MODULES.items()
                if dependencies.settings.is_paused(name)
            ],
            close_sources=CLOSE_SOURCES,
            close_rows=recent_table(dependencies.close_availability),
            quality=quality,
            tool_groups=TOOL_GROUPS,
            checked_at=_taipei_text(now),
            project_docs=[(key, DOCS[key][0]) for key in PROJECT_DOCS],
            line_enabled=dependencies.notification_service.enabled,
        )

    @blueprint.post("/system/line-test")
    def system_line_test():
        now = datetime.now(TAIPEI)
        status = dependencies.notification_service.send(
            f"test:{now:%Y%m%d%H%M%S}", "測試訊息",
            f"【交易研究分析平台】測試訊息 {now:%Y-%m-%d %H:%M}\n收到這則代表 LINE 通知設定可用。", once=False,
        )
        messages = {
            "sent": ("已傳送測試訊息，請查看 LINE。", "success"),
            "disabled": ("LINE 通知尚未設定或未啟用。", "error"),
            "failed": ("傳送失敗，原因見「LINE 通知」狀態。", "error"),
        }
        text, category = messages.get(status, (status, "error"))
        flash(text, category)
        return redirect(url_for("v2.system"))

    @blueprint.get("/project")
    @blueprint.get("/project/<key>")
    def project(key: str = PROJECT_DOCS[0]):
        """2026-10-17: the project's documents (roadmap, current work, history, method…), one per tab, read live."""
        if key not in PROJECT_DOCS:
            abort(404)
        return render_template("v2/project.html", active_nav="project", doc_key=key, doc_label=DOCS[key][0],
                               project_docs=[(name, DOCS[name][0]) for name in PROJECT_DOCS],
                               doc_paths={DOCS[name][1]: name for name in PROJECT_DOCS})

    @blueprint.get("/system/docs/<key>")
    def system_doc(key: str):
        if key not in DOCS:
            abort(404)
        relative = DOCS[key][1]
        path = _project_root() / relative
        if not path.is_file():
            abort(404)
        modified = datetime.fromtimestamp(path.stat().st_mtime, TAIPEI)
        return jsonify(
            path=relative,
            modified=f"{modified:%Y-%m-%d %H:%M}",
            markdown=path.read_text(encoding="utf-8"),
        )

    @blueprint.get("/help")
    def guide():
        """The user guide (docs/user-guide.md), reachable from every page's help button.
        (/guide stays the legacy research platform's guide until S8.)"""
        path = _project_root() / DOCS["guide"][1]
        if not path.is_file():
            abort(404)
        modified = datetime.fromtimestamp(path.stat().st_mtime, TAIPEI)
        return render_template(
            "v2/guide.html",
            active_nav="guide",
            markdown=path.read_text(encoding="utf-8"),
            modified=f"{modified:%Y-%m-%d}",
        )

    # 2026-12-01 (使用者：直接拿掉，學習平台在這裡; D-063): the daily finance course lives in the reader now
    # (reader.pimi-sunsun.com «財經課程»); an old /learn link opens it there.
    @blueprint.get("/learn")
    @blueprint.get("/learn/<int:day>")
    def learn_moved(day: int | None = None):
        return redirect(f"{READER_COURSE}/{day}" if day else READER_COURSE)

    return blueprint
