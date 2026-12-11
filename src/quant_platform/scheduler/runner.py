from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from apscheduler.schedulers.base import BaseScheduler
    from apscheduler.schedulers.background import BackgroundScheduler
    from quant_platform.container import Container

logger = logging.getLogger(__name__)
INTERRUPTED = "服務停止時中斷（未完成）"


def booted_at() -> datetime | None:
    """When Windows last started; a run that began before it cannot still be running."""
    import ctypes
    import os

    if os.name != "nt":
        return None
    try:
        ticks = ctypes.windll.kernel32.GetTickCount64
        ticks.restype = ctypes.c_ulonglong
        return datetime.now(UTC) - timedelta(milliseconds=ticks())
    except (AttributeError, OSError):
        return None


def close_interrupted_runs(database_url: str, now: datetime | None = None) -> int:
    """scripts/stop-services.ps1 calls this once every service process has stopped: whatever is
    still "running" was interrupted (10/01 a stopped backtest kept showing "running")."""
    from quant_platform.database.engine import Database
    from quant_platform.database.repositories import SqlAlchemySchedulerJobRunRepository

    checked_at = now or datetime.now(UTC)
    repository = SqlAlchemySchedulerJobRunRepository(Database(database_url).session_factory)
    return repository.fail_stale_running(checked_at + timedelta(seconds=1), checked_at, error=INTERRUPTED)

_WEEKDAY_INDEX = {
    "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6,
}


def run_universe_backfill(container: "Container") -> object:
    """Backfill one throttled batch and immediately build its local features.

    Expensive cross-sectional model/backtest stages run once when the first
    configured seasoned-asset target is reached, instead of rerunning after every 20 names.
    """
    result = container.automation_service.run_exclusive_maintenance(
        lambda: container.universe_expansion_service.run_batch(
            batch_size=20, fetch_auxiliary=False
        )
    )
    if result is None:
        logger.info("Universe backfill skipped while a daily data workflow is active")
        return None
    if result.symbols and result.inserted_bars:
        container.feature_label_pipeline.run("TW", symbols=list(result.symbols))
        container.backtest_research_pipeline.run(
            "TW", symbols=list(result.symbols)
        )
    overview = container.universe_expansion_service.overview()
    if (
        result.attempted
        and overview.data_ready_assets >= overview.target_ready_assets
    ):
        container.model_research_pipeline.run("TW")
        container.factor_research_pipeline.run("TW")
        container.ensemble_research_pipeline.run("TW")
        container.portfolio_research_pipeline.run("TW")
        container.daily_decision_pipeline.run("TW")
    return result


def _parse_schedule(value: str) -> tuple[int, int]:
    try:
        hour_text, minute_text = value.split(":", 1)
        hour, minute = int(hour_text), int(minute_text)
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"Invalid schedule {value!r}; expected HH:MM") from exc
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        raise ValueError(f"Invalid schedule {value!r}; expected HH:MM")
    return hour, minute


def _is_scheduled_weekday(value: str, weekday: int) -> bool:
    """Support the APScheduler weekday forms persisted by AutomationService."""
    for part in value.lower().split(","):
        token = part.strip()
        if "-" in token:
            start, end = (item.strip() for item in token.split("-", 1))
            if start in _WEEKDAY_INDEX and end in _WEEKDAY_INDEX:
                left, right = _WEEKDAY_INDEX[start], _WEEKDAY_INDEX[end]
                allowed = (
                    range(left, right + 1)
                    if left <= right
                    else tuple(range(left, 7)) + tuple(range(0, right + 1))
                )
                if weekday in allowed:
                    return True
        elif token in _WEEKDAY_INDEX and weekday == _WEEKDAY_INDEX[token]:
            return True
    return False


def _exchange_closure(container: "Container", market: str, local_now: datetime) -> str | None:
    """Name of today's closure of the Taiwan exchange, else ``None``.

    2026-11-27: the US run is not skipped by this date: it is at 06:30 Taipei (Tuesday to Saturday) for the New York
    session that just ended, so Taipei's date is not the exchange's day. Its expected session rolls back over US
    holidays instead (market_calendar/nyse.py)."""
    if market.upper() != "TW":
        return None
    calendar = container.market_calendar.calendar(market)
    if not calendar.holiday_aware:
        return None
    closure = calendar.closure(local_now.date())
    return closure.name if closure is not None else None


def run_scheduled_workflow(
    container: "Container", job_key: str, market: str, timezone: str,
    now: datetime | None = None,
) -> object | None:
    """Cron entry point: skip exchange holidays instead of re-running old data."""
    zone = ZoneInfo(timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    closure = _exchange_closure(container, market, local_now)
    if closure is not None:
        logger.info("Skipping %s: %s market closed (%s)", job_key, market, closure)
        return None
    result = container.automation_service.execute(job_key)
    if getattr(result, "status", None) == "failed":
        _notify_failure(container, f"workflow:{job_key}:{local_now.date()}", f"每日資料流程（{market}）", result.error)
    return result


def _notify_failure(container: "Container", key: str, what: str, error: str | None) -> None:
    from quant_platform.application.notifications import failure_text

    try:
        # 2026-11-12: LINE when it is on, else email when it is set (NotificationService.send_failure)
        service = container.notification_service
        (getattr(service, "send_failure", None) or service.send)(
            key, f"{what}失敗", failure_text(what, error, container.settings.public_url)
        )
    except Exception:  # a notification problem must not hide the original failure
        logger.exception("Failure notification %s could not be sent", key)


def failure_listener(container: "Container", scheduler):
    """2026-11-12 (problem register P6): what the scheduler calls when a job ends on an error — the failure written
    down (scheduler/failures.py: the status command, the 16:00 check and the Today page read it) and sent on whatever
    notification channel is set. The nightly model refit raised nine nights and only the worker's log knew."""
    from quant_platform.container import _instance_dir
    from quant_platform.scheduler import failures

    def listen(event) -> None:
        try:
            job = scheduler.get_job(event.job_id)
            name = getattr(job, "name", None) or event.job_id
            row = failures.record(_instance_dir(container.settings.database_url), event.job_id, name, event.exception)
            _notify_failure(container, f"job:{event.job_id}:{row['at'][:10]}", name, row["error"])
        except Exception:      # the listener must never take the scheduler down
            logger.exception("Could not write down the failure of %s", getattr(event, "job_id", "?"))

    return listen


def refresh_market_calendar(container: "Container") -> object | None:
    return container.market_calendar.refresh_if_due()


def refresh_ex_dividends(container: "Container") -> object | None:
    """S5-W03: the exchanges' ex-dividend previews, at most every 12 hours."""
    result = container.dividend_calendar.refresh_if_due()
    if result is not None:
        logger.info("Ex-dividend previews: %s", result)
    return result


def run_startup_catch_up(
    container: "Container", now: datetime | None = None
) -> tuple[str, ...]:
    """Run today's enabled workflows when the server missed their scheduled time.

    Success is looked up directly in the run table in UTC. A window of recent
    runs is not enough: one workflow writes several sub-job rows, which pushed
    the day's success out of view and re-ran the full workflow every 15 minutes.
    """
    overview = container.automation_service.overview()
    executed: list[str] = []
    for schedule in overview.schedules:
        if not schedule.enabled:
            continue
        zone = ZoneInfo(schedule.timezone)
        local_now = (now or datetime.now(zone)).astimezone(zone)
        if not _is_scheduled_weekday(schedule.weekdays, local_now.weekday()):
            continue
        if _exchange_closure(container, schedule.market, local_now) is not None:
            continue
        due_at = local_now.replace(
            hour=schedule.hour, minute=schedule.minute, second=0, microsecond=0
        )
        if local_now < due_at:
            continue
        already_succeeded = container.automation_service.succeeded_since(
            "daily_market_data", schedule.market, due_at
        )
        market_is_fresh = container.daily_market_data_pipeline.is_fresh(
            schedule.market, local_now
        )
        if already_succeeded and market_is_fresh:
            continue
        logger.warning(
            "Startup catch-up is running missed workflow %s (due %s)",
            schedule.job_key,
            due_at.isoformat(),
        )
        result = container.automation_service.execute(schedule.job_key)
        if result.status in {"succeeded", "skipped_locked"}:
            executed.append(schedule.job_key)
        elif result.status == "failed":  # the same key as the cron run: at most one message a day
            _notify_failure(
                container, f"workflow:{schedule.job_key}:{local_now.date()}",
                f"每日資料流程（{schedule.market}）", result.error,
            )
    return tuple(executed)


def configure_scheduler(scheduler: "BaseScheduler", container: "Container") -> int:
    from apscheduler.triggers.cron import CronTrigger

    schedules = container.automation_service.overview().schedules
    for schedule in schedules:
        if not schedule.enabled:
            continue
        scheduler.add_job(
            run_scheduled_workflow,
            args=[container, schedule.job_key, schedule.market, schedule.timezone],
            trigger=CronTrigger(
                day_of_week=schedule.weekdays, hour=schedule.hour, minute=schedule.minute,
                timezone=schedule.timezone,
            ),
            id=schedule.job_key,
            name=schedule.display_name,
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=3600,
        )
    return len(scheduler.get_jobs())


def archive_superseded_predictions(container: "Container") -> object | None:
    """Move superseded experiments' predictions to Parquet outside trading hours."""
    return container.automation_service.run_exclusive_maintenance(
        container.prediction_archive.apply
    )


def backup_database(container: "Container") -> object | None:
    """Nightly online backup; the job run and the manifest record the result."""
    if container.database_backup is None:
        logger.warning("Database backup skipped: the database is not a SQLite file")
        return None
    try:
        return container.database_backup.run()
    except Exception as exc:
        _notify_failure(container, f"backup:{datetime.now().date()}", "夜間資料庫備份", str(exc))
        raise


def notify_plan_advice(container: "Container", now: datetime | None = None) -> str | None:
    """Trading days 13:45–14:25 (REQUIREMENTS §11). Invest days: push the plan's
    orders once the close is in; at 14:15 warn once when the close is still
    missing or no share is affordable. Other days: one "no action" summary
    unless LINE_DAILY_SUMMARY=false."""
    from datetime import time as clock

    from quant_platform.application.notifications import idle_text, plan_advice_text, plan_problem_text

    service = container.notification_service
    if not service.enabled:
        return None
    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if not clock(13, 45) <= local_now.time() <= clock(14, 25):
        return None
    if _exchange_closure(container, "TW", local_now) is not None:
        return None
    decision = container.plan_decision_service.decide(local_now)
    today = local_now.date()
    public_url = container.settings.public_url
    if decision.invest_day != today:
        if decision.kind == "idle" and container.settings.line_daily_summary:
            return service.send(f"daily:{today}", "今日不需操作", idle_text(decision, today, public_url))
        return None
    missed = getattr(decision, "missed_day", None)
    if getattr(decision, "every_session", False):
        # 2026-12-11: a plan that follows an approved rule may have orders any session: a day without any is a quiet
        # day (the daily summary), not an invest day gone wrong — it was sent as 投入日提醒 after 14:15
        if decision.kind == "rebalance":
            return service.send(f"plan:{today}", "今天的委託", plan_advice_text(decision, public_url))
        if decision.kind == "idle":
            return (service.send(f"daily:{today}", "今日不需操作", idle_text(decision, today, public_url))
                    if container.settings.line_daily_summary else None)
        if decision.kind == "missing_data" and local_now.time() >= clock(14, 15):
            return service.send(f"plan-problem:{today}", "今天沒有委託可列", plan_problem_text(decision, public_url))
        return None
    if decision.kind in {"invest", "rebalance"}:
        if missed is not None:  # once per missed invest day, not every session until a buy is reported
            return service.send(f"plan-catch-up:{missed}", "補買提醒", plan_advice_text(decision, public_url))
        return service.send(f"plan:{today}", "今日投入建議", plan_advice_text(decision, public_url))
    if missed is None and decision.kind in {"missing_data", "idle"} and local_now.time() >= clock(14, 15):
        return service.send(f"plan-problem:{today}", "投入日提醒", plan_problem_text(decision, public_url))
    return None


def mirror_research(container: "Container") -> object | None:
    """2026-10-19 (使用者：評估專案可能失敗的原因並排除): the research folder and the newest database backup copied to
    another disk every night (research/mirror.py), after the 03:00 backup; skipped when no mirror is set."""
    from quant_platform.container import _instance_dir
    from quant_platform.research.jobs import JobLog
    from quant_platform.research.mirror import mirror

    target = container.settings.research_mirror_dir
    if not target:
        return None
    instance = _instance_dir(container.settings.database_url)
    try:
        with JobLog(instance / "research").start("研究資料第二份備份（另一顆硬碟）", "scheduler mirror_research") as job:
            result = mirror(instance, target)
            job.payload["summary"] = (f"{result['files']} 個檔案、新複製 {result['copied']} 個"
                                      f"（{result['copied_bytes'] / 1e6:,.0f} MB）、資料庫 {result['database']}")
        return result
    except Exception as exc:
        logger.exception("Research mirror failed")
        _notify_failure(container, f"mirror:{datetime.now().date()}", "研究資料第二份備份", str(exc))
        return None


def refresh_research_history(container: "Container", now: datetime | None = None) -> object | None:
    """Keep the long-history research dataset current (S3): after the close on
    trading days, re-request only the current month and year; everything else
    comes from the cache. Skips until the initial fetch has produced a manifest."""
    from quant_platform.container import _instance_dir
    from quant_platform.research.history.actions import build_actions
    from quant_platform.research.history.dataset import HistoryDataset
    from quant_platform.research.history.official import OfficialHistoryClient

    base = _instance_dir(container.settings.database_url) / "research" / "history"
    if not (base / "manifest.json").is_file():
        logger.info("Research history refresh skipped: run the initial fetch first")
        return None
    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if _exchange_closure(container, "TW", local_now) is not None:
        return None
    manifest = HistoryDataset(base, client=OfficialHistoryClient(base / "raw")).build()
    build_actions(base, OfficialHistoryClient(base / "raw"))
    logger.info("Research history refreshed: %s", manifest.get("requests"))
    try:        # 2026-11-25: the reductions table again before the 15:30 records (it was asked at 21:30 only, so a
        from quant_platform.research.history import reductions   # stock resuming today was recorded with its old shares)

        reductions.fetch(OfficialHistoryClient(base / "raw"), local_now.date(), local_now.year - 1)
    except Exception:  # the quotes below must still arrive
        logger.exception("Capital reductions table failed")
    if (base / "stocks" / "twse").is_dir():
        # R2: today's all-market quotes for the stock-rule forward simulation (15:30).
        try:
            from quant_platform.research.history.stocks import append_current_year

            appended = append_current_year(base, OfficialHistoryClient(base / "raw"), local_now.date())
            logger.info("Stock quotes appended: last day %s, %s rows today", appended.get("last_day"),
                        appended.get("today_rows"))
            if (base / "stocks" / "tpex").is_dir():   # R6: TPEx stocks too (official daily quotes)
                appended = append_current_year(base, OfficialHistoryClient(base / "raw"), local_now.date(), exchange="tpex")
                logger.info("TPEx quotes appended: last day %s, %s rows today", appended.get("last_day"),
                            appended.get("today_rows"))
        except Exception:  # the ETF refresh above stays done; the forward record waits for the quotes
            logger.exception("Stock quotes append failed")
    return manifest.get("requests")


def record_forward_simulation(container: "Container", now: datetime | None = None) -> object | None:
    """S5-W05: append today's state of every tracked strategy (after the 15:15 refresh)."""
    from quant_platform.container import _instance_dir
    from quant_platform.research.forward import ForwardTracker

    research = _instance_dir(container.settings.database_url) / "research"
    if not (research / "history" / "manifest.json").is_file():
        return None
    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if _exchange_closure(container, "TW", local_now) is not None:
        return None
    written = ForwardTracker(research).record(local_now.date())
    logger.info("Forward simulation recorded %s strategies", len(written))
    # 2026-10-29 (research/shared_steps.py): the record and the board are the research flows' last two steps for
    # today — written down as runs of them, so a flow that asked before they began shares them instead of recomputing
    import time as _time

    from quant_platform.research.shared_steps import record as shared_record

    today = local_now.date() == datetime.now(zone).date()      # not a catch-up for an earlier day
    if (research / "history" / "stocks" / "twse").is_dir():
        try:
            from quant_platform.research.stock_forward import StockForwardTracker

            began = _time.time()
            stocks = StockForwardTracker(research).record(local_now.date())
            logger.info("Stock-rule forward simulation recorded %s rules", len(stocks))
            written = written + stocks
            if today:
                shared_record(research, "forward", began)
        except Exception:
            logger.exception("Stock-rule forward simulation failed")
        try:                                       # 2026-12-11: the month's list with the moneys just recorded
            from quant_platform.research import rolling
            from quant_platform.research.stock_forward import StockForwardTracker

            logger.info("Month list restated: %s", rolling.restate(research, StockForwardTracker(research).summary()))
        except Exception:
            logger.exception("Month list: restating the moneys failed")
        try:                                       # 2026-10-27: what changed after the 13:50 table the orders read
            import json as _json

            from quant_platform.research.after_close import FOLDER, revisions

            changed = revisions(research, research / "history", local_now.date())
            if changed is not None:
                (research / FOLDER / f"{local_now.date().isoformat()}.revisions.json").write_text(
                    _json.dumps(changed, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
                logger.info("After-close table revised afterwards: %s codes", len(changed))
        except Exception:
            logger.exception("After-close table comparison failed")
        try:                                       # 2026-10-13: the common-start board (research/forward_board.py)
            from quant_platform.research.forward_board import build as build_board

            began = _time.time()
            board = build_board(research, research / "history", local_now.date())
            logger.info("Forward board: %s", (board or {}).get("counts") or board)
            if board and today:
                shared_record(research, "board", began)
        except Exception:
            logger.exception("Forward board failed")
    return len(written)


def latest_forward_day(research: Path) -> str | None:
    """The day of the forward log's last record (records are appended in date order) — read from the file's end, not
    its 200 MB."""
    path = research / "forward" / "stocks" / "log.jsonl"
    if not path.is_file():
        return None
    with path.open("rb") as handle:
        handle.seek(0, 2)
        size = handle.tell()
        handle.seek(max(0, size - 4_000_000))
        lines = handle.read().splitlines()
    for line in reversed(lines):
        try:
            return str(json.loads(line)["date"])
        except (ValueError, KeyError, TypeError):
            continue
    return None


def catch_up_close(container: "Container", now: datetime | None = None) -> dict[str, object] | None:
    """2026-11-03 (使用者：已經講幾次叫你要檢查、叫你要確認，就是不做): 11-02's 15:15 refresh wrote no closes and its 15:30
    records none (the research data stopped at 10-30; nothing noticed until the next night). At 07:55, 15:55 and 19:55:
    when the closes or the forward records stop short of the session due (the exchange's calendar,
    invariants.due_session), the two jobs run again for it."""
    from quant_platform.container import _instance_dir
    from quant_platform.research import invariants

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    research = _instance_dir(container.settings.database_url) / "research"
    if not (research / "history" / "manifest.json").is_file():
        return None
    due = invariants.due_session(research, local_now.date(), local_now)
    at = datetime.combine(due, datetime.min.time(), zone)
    found: dict[str, object] = {"due": due.isoformat()}
    closes = invariants._sessions(research)
    if not closes or closes[-1] < due:
        logger.warning("Closes stop at %s, %s is due: the 15:15 refresh again", closes[-1] if closes else None, due)
        found["refresh"] = refresh_research_history(container, now=at.replace(hour=15, minute=15))
        closes = invariants._sessions(research)
    latest = latest_forward_day(research)
    if closes and closes[-1] >= due and (latest is None or latest < due.isoformat()):
        logger.warning("Forward records stop at %s, %s is due: the 15:30 records again", latest, due)
        found["records"] = record_forward_simulation(container, now=at.replace(hour=15, minute=30))
    if len(found) > 1:
        found["closes"] = closes[-1].isoformat() if closes else None
        found["forward"] = latest_forward_day(research)
        logger.info("Close catch-up: %s", found)
    return found


def update_chips(container: "Container", now: datetime | None = None) -> object | None:
    """S9-W04 (2026-10-06): at 21:30 on trading days, the exchanges' daily chip reports for every session
    the chip files lack (up to the last 20), then the chip files rebuilt (FinMind history + the reports).
    2026-10-15: the short-selling reports too (borrowed shares sold, day trading) and this month's and year's
    attention and disposition announcements — rules using them are under forward observation."""
    from datetime import timedelta

    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    from quant_platform.container import _instance_dir
    from quant_platform.research.chips import build
    from quant_platform.research.history.chips_daily import fetch, fetch_revenue
    from quant_platform.research.history.official import OfficialHistoryClient
    from quant_platform.research.jobs import JobLog

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if _exchange_closure(container, "TW", local_now) is not None:
        return None
    research = _instance_dir(container.settings.database_url) / "research"
    base = research / "history"
    shareholding = base / "chips" / "TaiwanStockShareholding.parquet"
    if not shareholding.is_file():
        return None
    last = pc.max(pq.read_table(shareholding, columns=["date"])["date"]).as_py()
    for name in ("TaiwanDailyShortSaleBalances", "TaiwanStockDayTrading", "TaiwanStockSecuritiesLending"):  # oldest sets the gap
        path = base / "chips" / f"{name}.parquet"
        if path.is_file():
            last = min(last, pc.max(pq.read_table(path, columns=["date"])["date"]).as_py())
    calendar = container.market_calendar.calendar("TW")
    sessions, day = [], local_now.date()
    while day > last and len(sessions) < 20:
        if calendar.is_trading_day(day):
            sessions.append(day)
        day -= timedelta(days=1)
    with JobLog(research).start(f"每晚籌碼（官方日報，{len(sessions)} 個交易日）", "scheduler update_chips",
                                total=2) as job:
        job.update(done=0, current="證交所與櫃買日報", force=True)
        client = OfficialHistoryClient(base / "raw")
        fetched = fetch(base, client, sessions, local_now.date())
        try:
            fetched["revenue"] = fetch_revenue(base, client)        # the latest month's table (2 requests)
        except Exception:  # a failed revenue table must not stop the chips
            logger.exception("Monthly revenue table failed")
        if (base / "chips" / "AlertNotice.parquet").is_file():
            from quant_platform.research.history import alerts

            try:        # closed months and years are cached; this month and this year are asked again
                fetched["alerts"] = alerts.fetch(client, local_now.date())
                alerts.build(base)
            except Exception:  # nor a failed announcement list
                logger.exception("Attention and disposition lists failed")
        try:                    # 2026-10-16: tonight's ex-rights tables (dividends and cash capital increases)
            from quant_platform.research.history import dividends_daily

            fetched["dividends"] = dividends_daily.fetch(client, local_now.date())
        except Exception:  # nor the ex-rights tables
            logger.exception("Ex-rights tables failed")
        try:                    # 2026-10-16: TWSE capital reductions (this year's table; closed years cached)
            from quant_platform.research.history import reductions

            fetched["reductions"] = reductions.fetch(client, local_now.date(), local_now.year - 1)
        except Exception:  # nor the reductions table
            logger.exception("Capital reductions table failed")
        job.update(done=1, current="重建籌碼檔", force=True)
        written = build(base)
        job.update(done=2, force=True)
        job.payload["summary"] = f"{fetched['first']}～{fetched['last']}；請求 {fetched['requests']} 次"
    logger.info("Chips updated: %s; %s", fetched, written)
    return fetched


def start_statements_refresh(container: "Container", now: datetime | None = None, launch=None) -> object | None:
    """Every evening at 22:15: once per quarter, after its filing deadline, start the statements refresh
    in the background (scripts/start-research.ps1 -Name statements-refresh, outside the worker so a deploy
    does not stop it); a marker file under history/fundamentals keeps it to once a quarter."""
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir
    from quant_platform.research.fundamentals import due_quarter

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    research = _instance_dir(container.settings.database_url) / "research"
    folder = research / "history" / "fundamentals"
    if not (folder / "quarterly.parquet").is_file():
        return None
    due = due_quarter(local_now.date())
    marker = folder / f"refresh-{due.isoformat()}.started"
    if marker.is_file():
        return None
    marker.write_text(local_now.isoformat(timespec="seconds"), encoding="utf-8")
    # the worker runs the installed package: the project is the instance folder's parent
    script = FilePath(_instance_dir(container.settings.database_url)).parent / "scripts" / "start-research.ps1"
    if launch is not None:
        launch(due)
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                        "-Name", "statements-refresh"], check=False, timeout=120)
    logger.info("Statements refresh started for %s", due)
    return due


def start_rolling(container: "Container", now: datetime | None = None, launch=None) -> str | None:
    """2026-10-16 (使用者：每個月訓練到兩個月前、最近兩個月做前向測試): every evening at 22:30 — once per month's cutoff,
    the monthly rolling run (scripts/start-research.ps1 -Name rolling: select, retrain the models, the holdout); on
    trading days after it, the holdout refreshed through the day (-Name rolling-holdout). Marker files under
    research/rolling keep each to once."""
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir
    from quant_platform.research.rolling import cutoff_for

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    research = _instance_dir(container.settings.database_url) / "research"
    folder = research / "rolling"
    folder.mkdir(parents=True, exist_ok=True)
    cutoff = cutoff_for(local_now.date())
    monthly = folder / f"{cutoff.isoformat()}.started"
    if not monthly.is_file():
        name = "rolling"
        monthly.write_text(local_now.isoformat(timespec="seconds"), encoding="utf-8")
    else:
        done = folder / f"{cutoff.isoformat()}.json"
        daily = folder / f"holdout-{local_now.date().isoformat()}.started"
        # 2026-10-23 (颱風休市): a closed day has no new session to run the accounts through
        if local_now.weekday() >= 5 or daily.is_file() or not done.is_file() \
                or _exchange_closure(container, "TW", local_now) is not None:
            return None
        name = "rolling-holdout"
        daily.write_text(local_now.isoformat(timespec="seconds"), encoding="utf-8")
    script = FilePath(_instance_dir(container.settings.database_url)).parent / "scripts" / "start-research.ps1"
    if launch is not None:
        launch(name)
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Name", name],
                       check=False, timeout=120)
    logger.info("Rolling %s started (cutoff %s)", name, cutoff)
    return name


def start_llm_trader(container: "Container", now: datetime | None = None, launch=None) -> str | None:
    """2026-10-20 (使用者：LLM 能不能做成交易 agent): on trading days at 15:35, once the day's prices are in, the LLM
    trader's decision in its own process (scripts/start-research.ps1 -Name llmtrader; research/llm_trader.py)."""
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if not container.market_calendar.calendar("TW").is_trading_day(local_now.date()):
        return None
    script = FilePath(_instance_dir(container.settings.database_url)).parent / "scripts" / "start-research.ps1"
    if launch is not None:
        launch("llmtrader")
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Name",
                        "llmtrader"], check=False, timeout=120)
    return "llmtrader"


def start_llm_agent(container: "Container", now: datetime | None = None, launch=None) -> str | None:
    """2026-11-19 (使用者：做一個選股的 AI agent): on trading days at 15:40, the stock-picking agent's decision in its
    own process (scripts/start-research.ps1 -Name llmagent; research/llm_agent.py)."""
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if not container.market_calendar.calendar("TW").is_trading_day(local_now.date()):
        return None
    script = FilePath(_instance_dir(container.settings.database_url)).parent / "scripts" / "start-research.ps1"
    if launch is not None:
        launch("llmagent")
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Name",
                        "llmagent"], check=False, timeout=120)
    return "llmagent"


def start_live_flow(container: "Container", now: datetime | None = None, launch=None) -> str | None:
    """2026-10-22 (使用者 2026-10-20：我也要這個——盤中資金流向): on trading days at 08:57, the session's snapshots in their
    own process until 13:30 (scripts/start-research.ps1 -Name liveflow; research/live_flow.py; it stops at once
    without a paid FinMind plan)."""
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if not container.market_calendar.calendar("TW").is_trading_day(local_now.date()):
        return None
    script = FilePath(_instance_dir(container.settings.database_url)).parent / "scripts" / "start-research.ps1"
    if launch is not None:
        launch("liveflow")
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Name",
                        "liveflow"], check=False, timeout=120)
    return "liveflow"


def start_knowledge_index(container: "Container", launch=None) -> str | None:
    """2026-10-22 (使用者：失敗紀錄都要記起來，作為知識庫; 向量資料庫可用 BGE-M3、Qdrant): every hour at :45, when a record
    changed since the vectors were made — the knowledge base rebuilt and only its new or changed entries encoded, on the
    CPU, in a background pipeline (scripts/start-research.ps1 -Name knowledge); nothing when nothing changed or one runs."""
    import json
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir
    from quant_platform.research import knowledge, knowledge_vectors

    research = _instance_dir(container.settings.database_url) / "research"
    root = FilePath(_instance_dir(container.settings.database_url)).parent
    if knowledge_vectors.model_path(root) is None or not knowledge_vectors.available():
        return None
    built = knowledge.ensure(root, research)
    vectors = knowledge_vectors.status(research)
    if vectors and str(vectors.get("at") or "") >= str(built.get("built_at") or ""):
        return None
    record = research / "pipelines" / "knowledge.json"
    try:
        if json.loads(record.read_text(encoding="utf-8")).get("status") == "running":
            return None
    except (OSError, ValueError):
        pass
    script = root / "scripts" / "start-research.ps1"
    if launch is not None:
        launch("knowledge")
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Name", "knowledge"],
                       check=False, timeout=120)
    return "knowledge"


def start_finmind_paid(container: "Container", now: datetime | None = None, launch=None, limit=None) -> str | None:
    """2026-10-21 (使用者：FinMind Sponsor 你要做什麼分析; 為什麼 API 次數使用是 0): every hour at :20, the plan of the
    FinMind token the project's .env has now (written to research/history/raw/finmind/plan.json for the system page);
    once it shows a paid plan (more than the free 600 an hour), the paid tables' download and the first analysis start
    once (scripts/start-research.ps1 -Name finmind-paid; the marker paid.started). The owner pays on FinMind's site and
    puts the token in .env; nothing here buys anything or handles the token beyond reading it."""
    import json
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir
    from quant_platform.research.history.finmind import env_token
    from quant_platform.research.history.finmind import plan as finmind_plan

    root = FilePath(_instance_dir(container.settings.database_url)).parent
    research = _instance_dir(container.settings.database_url) / "research"
    folder = research / "history" / "raw" / "finmind"
    marker = folder / "paid.started"
    token = env_token(root) or container.settings.finmind_token
    if not token:
        return None
    zone = ZoneInfo(container.settings.scheduler_timezone)
    moment = (now or datetime.now(zone)).isoformat(timespec="seconds")
    found = {"title": None, "limit": limit(token), "used": None, "expires": None} if limit is not None else finmind_plan(token)
    if not found:
        return None
    # 2026-10-22: the plan kept every hour (the research status table shows it), the download started once
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "plan.json").write_text(json.dumps({**found, "checked_at": moment}, ensure_ascii=False), encoding="utf-8")
    if marker.is_file() or not found["limit"] or found["limit"] <= 600:
        return None
    found = found["limit"]
    marker.write_text(f"{moment} 每小時上限 {found}", encoding="utf-8")
    script = FilePath(_instance_dir(container.settings.database_url)).parent / "scripts" / "start-research.ps1"
    if launch is not None:
        launch("finmind-paid")
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Name",
                        "finmind-paid"], check=False, timeout=120)
    logger.info("FinMind paid plan found (%s an hour): finmind-paid started", found)
    return "finmind-paid"


def start_paid_daily(container: "Container", now: datetime | None = None, launch=None) -> str | None:
    """2026-11-02 (the paid tables had stopped on 10-21/22 — downloaded once, nothing daily — and the forward accounts
    reading them decided on "no block trade, no branch buying" since): at 07:05 and 22:05 while the FinMind plan the
    hourly check found (plan.json) is paid and not past its end, the paid tables' missing days and the branch signals
    (scripts/start-research.ps1 -Name paiddaily); nothing while one runs. The evening run gets most of the day's
    tables, the morning one what FinMind put out late — both before the 13:50 orders read them."""
    import json
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    research = _instance_dir(container.settings.database_url) / "research"
    try:
        found = json.loads((research / "history" / "raw" / "finmind" / "plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not found.get("limit") or int(found["limit"]) <= 600 or str(found.get("expires") or "") < local_now.date().isoformat():
        return None
    try:
        if json.loads((research / "pipelines" / "paiddaily.json").read_text(encoding="utf-8")).get("status") == "running":
            return None
    except (OSError, ValueError):
        pass
    script = FilePath(_instance_dir(container.settings.database_url)).parent / "scripts" / "start-research.ps1"
    if launch is not None:
        launch("paiddaily")
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Name",
                        "paiddaily"], check=False, timeout=120)
    logger.info("Paid tables' daily download started")
    return "paiddaily"


def start_us_daily(container: "Container", now: datetime | None = None, launch=None) -> str | None:
    """2026-11-22 (使用者 11/21：美股個股、就業、通膨、利率數據都沒有；補了以後只有費半在排單前自動補): every day at 07:10
    the US stocks and indices, the market series and the statistics' new vintages (scripts/start-research.ps1 -Name
    usdaily; research/history/us.py, incremental, no key) - after the US close at 05:00 and before the 13:50 orders;
    nothing while one runs."""
    import json
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir

    research = _instance_dir(container.settings.database_url) / "research"
    try:
        if json.loads((research / "pipelines" / "usdaily.json").read_text(encoding="utf-8")).get("status") == "running":
            return None
    except (OSError, ValueError):
        pass
    script = FilePath(_instance_dir(container.settings.database_url)).parent / "scripts" / "start-research.ps1"
    if launch is not None:
        launch("usdaily")
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Name",
                        "usdaily"], check=False, timeout=120)
    logger.info("US data's daily download started")
    return "usdaily"


def start_trade_audit(container: "Container", now: datetime | None = None, launch=None) -> str | None:
    """2026-10-21 (使用者 2026-10-14：確實檢查每個時期都照當時的台股規則；稽核：10/17 之後沒再稽核、排程裡沒有): every
    Sunday 06:00, every rule the forward accounts and the month's list track, order by order (scripts/start-research.ps1
    -Name audit; research/trade_audit.py); the 16:00 check reads the latest."""
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir

    script = FilePath(_instance_dir(container.settings.database_url)).parent / "scripts" / "start-research.ps1"
    if launch is not None:
        launch("audit")
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Name",
                        "audit"], check=False, timeout=120)
    return "audit"


def retrain_models(container: "Container", now: datetime | None = None) -> object | None:
    """Every trading day at 22:45: a model that a forward-observed rule uses and that has no model for this
    year yet gets one (trained on everything before the year's first session). Once a year in practice."""
    from quant_platform.container import _instance_dir
    from quant_platform.research.daily import MODEL_FACTORS
    from quant_platform.research.jobs import JobLog
    from quant_platform.research.model import MODELS, model_dir, train_year
    from quant_platform.research.stock_forward import StockForwardTracker

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if _exchange_closure(container, "TW", local_now) is not None:
        return None
    research = _instance_dir(container.settings.database_url) / "research"
    base = research / "history"
    used = {name for item in StockForwardTracker(research).tracked() if item.get("kind") == "daily"
            for name in (item.get("rule") or {}).get("factors", {}) if name in MODEL_FACTORS}
    trained, failed = [], []
    import json

    from quant_platform.research.model_deep2 import MONTHLY as DEEP_MONTHLY

    for name in sorted(used):
        version = MODELS[name]["version"]
        folder = model_dir(base, version)
        months = None
        this_year = (folder / f"{local_now.year}.pkl").is_file() or any(folder.glob(f"{local_now.year}-*.pt"))
        if version in DEEP_MONTHLY and this_year:
            # 2026-10-21: a network refitted every month — the new month once (about 7 minutes), not the whole year
            # again every night (it was, 72 minutes, by the check below missing it)
            # 2026-11-17: the month fitted is the next session's — on a month's last session the next month's
            # networks are fitted that night (on the labels ended by then), so the month's first session is decided
            # with them. Fitted on the first session's night, as before, that session had been decided at 13:50 with
            # the month before's networks and was then scored again with the new ones.
            ahead = container.market_calendar.calendar("TW").next_trading_day(local_now.date())
            try:
                meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
                fitted = meta.get("trained_at") or ""
                when = datetime.fromisoformat(fitted).astimezone(zone) if fitted else None
            except (OSError, ValueError):
                meta, when = {}, None
            done = meta.get("networks_for") or (f"{when.year}-{when.month:02d}" if when is not None else "")
            if done >= f"{ahead.year}-{ahead.month:02d}":
                continue
            months, target_year = [ahead.month], ahead.year
        # 2026-10-21 (使用者：每個月都要重跑那麼久，我時間很多嗎): a deep model keeps <year>-<seed>.pt, not <year>.pkl —
        # the check missed it and dl-2.1.0 and dl-2.6.0 were retrained every trading night (about 80 minutes)
        elif this_year:
            continue
        year = target_year if months else local_now.year
        label = f"{year} 年" + (f" {months[0]} 月" if months else "")
        # 2026-11-11: one model's failure no longer stops the others (dl-2.6.0 failed nine nights; the models after it
        # in the order were never looked at); the first error is raised after the last model, so the run still fails
        try:
            with JobLog(research).start(f"重訓機器學習模型（{version}，{label}）", "scheduler retrain_models",
                                        total=1) as job:
                meta = train_year(base, version, year, job=job, **({"months": months} if months else {}))
                item = meta["years"].get(str(year), {})
                rows = item.get("train_rows") if item.get("train_rows") is not None else item.get("train_days")
                job.payload["summary"] = (f"{local_now.year} 年模型：訓練 {rows} "
                                          + ("筆" if item.get("train_rows") is not None else "個交易日"))
        except Exception as error:
            logger.exception("Retraining %s failed", version)
            failed.append((version, error))
            continue
        trained.append(version)
    if trained:
        logger.info("Models retrained for %s: %s", local_now.year, trained)
    if failed:
        raise failed[0][1]
    return trained


def build_stock_snapshot(container: "Container", now: datetime | None = None) -> object | None:
    """S9-W05: at 15:45 on trading days, every stock's factors on the latest session for the stock page
    (after the 15:16 quotes and the 15:30 forward record)."""
    from quant_platform.container import _instance_dir
    from quant_platform.research.snapshot import build

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if _exchange_closure(container, "TW", local_now) is not None:
        return None
    research = _instance_dir(container.settings.database_url) / "research"
    if not (research / "history" / "stocks" / "twse").is_dir():
        return None
    result = build(research / "history", research, local_now.date())
    logger.info("Stock snapshot built: %s", result)
    return result


def fetch_official_close(container: "Container", now: datetime | None = None) -> object | None:
    """S9-W03: from 13:49 on trading days, fetch TWSE's all-market quotes for today (first seen 19–21
    minutes after the close) so Today's orders read today's close from the research price store."""
    from datetime import time as clock

    from quant_platform.container import _instance_dir
    from quant_platform.research.prices import fetch_today_close

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if not clock(13, 49) <= local_now.time() <= clock(14, 25):
        return None
    if _exchange_closure(container, "TW", local_now) is not None:
        return None
    base = _instance_dir(container.settings.database_url) / "research" / "history"
    if not (base / "manifest.json").is_file():
        return None
    from quant_platform.research.prices import ResearchPrices

    if len(ResearchPrices(base).today_quotes(local_now.date())) > 500:
        return None                                   # already have today's table: nothing to log
    count = fetch_today_close(base, local_now.date())
    if count:
        logger.info("Official close for %s: %s codes", local_now.date(), count)
    return count


def after_close_due(container: "Container", now: datetime | None = None) -> bool:
    """Whether the after-close orders have work to do this minute: 13:50–14:25 on a trading day, today's TWSE table in,
    and no run of today done or being written. 2026-11-12: apart from the job — the worker looks (cheap, every minute)
    and starts the job's child process only then (scheduler/child.py)."""
    from datetime import time as clock

    from quant_platform.container import _instance_dir
    from quant_platform.research import after_close

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if not clock(13, 50) <= local_now.time() <= clock(14, 25):
        return False
    if _exchange_closure(container, "TW", local_now) is not None:
        return False
    base = _instance_dir(container.settings.database_url) / "research" / "history"
    today = local_now.date()
    existing = after_close.load(base.parent, today)
    if existing is not None and (existing.get("finished_at") or
                                 local_now - datetime.fromisoformat(existing["started_at"]) < timedelta(minutes=10)):
        return False                                  # done, or being written (a run that died is started again)
    # the close job (every minute from 13:49) has not got the table yet
    return (base / "raw" / "twse_stock_all" / f"{today:%Y}" / f"{today:%Y%m%d}.json").is_file()


def measure_decay(container: "Container", now: datetime | None = None) -> object | None:
    """2026-11-13 (problem register P7): every Saturday at 07:30, are the factors and models the forward accounts read
    still working (research/decay.py)? Below the worker's priority: nothing waits for it."""
    from quant_platform.container import _instance_dir
    from quant_platform.research import decay
    from quant_platform.research.jobs import JobLog

    research = _instance_dir(container.settings.database_url) / "research"
    if not (research / "history" / "stocks" / "twse").is_dir():
        return None
    try:                                           # below the worker's own jobs; Windows only
        import ctypes

        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    except (AttributeError, OSError):
        pass
    with JobLog(research).start("因子與模型衰減監控（每週六 07:30：前向帳戶讀的每個因子與模型，最近半年還準不準）",
                                "scheduler measure_decay") as job:
        found = decay.measure(research / "history", research, now=now, job=job)
        flagged = decay.flagged(found)
        job.payload["summary"] = (f"{len(found['factors'])} 個因子與模型（排名到 {found['ranked_through']}）："
                                  + (f"變弱或反過來了 {len(flagged)} 個（" + "、".join(row["label"][:16] for row in flagged[:4])
                                     + ("…" if len(flagged) > 4 else "") + "）" if flagged else "沒有變弱的"))
        return {"factors": len(found["factors"]), "flagged": len(flagged)}


def _late_notices(base, today) -> int | None:
    """How many attention and disposition notices came out since the nightly job; None when the exchange did not answer
    (the lists stay as they were and the orders go on)."""
    from quant_platform.research.history import alerts
    from quant_platform.research.history.official import OfficialHistoryClient

    names = ("AlertNotice.parquet", "AlertDisposition.parquet")
    if not (base / "chips" / names[0]).is_file():
        return 0
    import pyarrow.parquet as pq

    def count() -> int:
        return sum(pq.read_metadata(base / "chips" / name).num_rows for name in names)

    before = count()
    try:
        alerts.fetch(OfficialHistoryClient(base / "raw"), today)
        alerts.build(base)
    except Exception:
        logger.exception("Attention and disposition lists failed before the orders")
        return None
    return count() - before


def warm_after_close(container: "Container", now: datetime | None = None) -> object | None:
    """2026-11-12: at 12:40 on trading days, the model scores the after-close orders will read made ready
    (research/after_close.warm) — after model.py was changed the orders of 11/12 computed every kept score again and
    took 18 minutes against the 14:30 close. Lower priority than the worker: it has until 13:50."""
    from quant_platform.container import _instance_dir
    from quant_platform.research import after_close
    from quant_platform.research.jobs import JobLog

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if _exchange_closure(container, "TW", local_now) is not None:
        return None
    research = _instance_dir(container.settings.database_url) / "research"
    if not (research / "history" / "stocks" / "twse").is_dir():
        return None
    try:                                           # below the worker's own jobs; Windows only
        import ctypes

        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    except (AttributeError, OSError):
        pass
    with JobLog(research).start("盤後單暖身（12:40：把盤後單要讀的模型分數先算好）", "scheduler warm_after_close") as job:
        # 2026-12-11: a disposition announced after the 21:30 job (12/07's three were) was missing from the next day's
        # orders while a backtest counts it — the two lists asked again before the orders read them
        late = _late_notices(research / "history", local_now.date())
        found = after_close.warm(research / "history", research)
        if found:
            job.payload["summary"] = (f"{found['rules']} 個帳戶、{found['ranked']} 個規則，新算 {found['new_blocks']} 個分數區塊，"
                                      f"{found['seconds']:.0f} 秒" + (f"，{found['errors']} 個出錯" if found["errors"] else "")
                                      + (f"；昨晚 21:30 之後才公告的處置與注意股 {late} 筆" if late else "")
                                      + ("；處置與注意股公告沒抓到" if late is None else ""))
        return found


def prepare_after_close_orders(container: "Container", now: datetime | None = None) -> object | None:
    """2026-10-14 (使用者：要在 14:30 前算出建議): once TWSE's table of today is in (13:49–14:01 measured), today's
    orders of every board rule for the after-hours sessions that close at 14:30 (research/after_close.py)."""
    import json as _json
    from datetime import time as clock

    from quant_platform.container import _instance_dir
    from quant_platform.research import after_close

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if not after_close_due(container, local_now):
        return None
    base = _instance_dir(container.settings.database_url) / "research" / "history"
    research = base.parent
    today = local_now.date()
    raw = base / "raw" / "twse_stock_all" / f"{today:%Y}" / f"{today:%Y%m%d}.json"
    payload = _json.loads(raw.read_text(encoding="utf-8"))
    report = after_close.prepare(base, research, today, payload.get("payload", payload), now=local_now)
    if report:
        logger.info("After-close orders for %s: %s rules, %s–%s", today, len(report["rules"]),
                    report["started_at"][11:19], report["finished_at"][11:19])
    return report and len(report["rules"])


def collect_news(container: "Container", now: datetime | None = None) -> object | None:
    """R15/R16 (2026-10-05): at 14:40 on trading days, the previous trading day's news of the most traded
    listed stocks and the forward holdings (FinMind, one request per stock); kept for the LLM analyst."""
    from datetime import timedelta

    from quant_platform.container import _instance_dir
    from quant_platform.research.jobs import JobLog
    from quant_platform.research.news import candidates, collect

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    if _exchange_closure(container, "TW", local_now) is not None or not container.settings.finmind_token:
        return None
    research = _instance_dir(container.settings.database_url) / "research"
    base = research / "history"
    if not (base / "stocks" / "twse").is_dir():
        return None
    calendar = container.market_calendar.calendar("TW")
    day = calendar.previous_trading_day(local_now.date() - timedelta(days=1))
    codes = candidates(base, research, day)
    with JobLog(research).start(f"收集新聞（{day}，{len(codes)} 檔）", "scheduler collect_news") as job:
        return collect(base, day, codes, container.settings.finmind_token, job=job)


def collect_market_news(container: "Container", now: datetime | None = None, get=None) -> object | None:
    """2026-10-20 (使用者：我也要你自動每日抓取財經新聞): the financial headlines from public RSS feeds, every day
    at 07:10, 12:10, 17:10 and 22:10 (a feed keeps only its latest items); research/market_news.py."""
    from quant_platform.container import _instance_dir
    from quant_platform.research import market_news
    from quant_platform.research.jobs import JobLog

    research = _instance_dir(container.settings.database_url) / "research"
    with JobLog(research).start("收集財經新聞（RSS：Yahoo 股市、中央社、經濟日報、鉅亨網）",
                                "scheduler collect_market_news") as job:
        found = market_news.collect(research / "history", now, **({"get": get} if get else {}))
        job.payload["summary"] = f"{found['feeds']} 個來源、新增 {found['added']} 則" + (
            f"、{found['failed']} 個來源失敗" if found["failed"] else "")
    if found["feeds"] == 0:
        _notify_failure(container, f"market-news:{datetime.now().date()}", "收集財經新聞", "；".join(found["errors"]))
    return found


def refresh_issues(container: "Container", now: datetime | None = None) -> object | None:
    """2026-10-27 (使用者：再加一個議題追蹤 — AI 科技巨頭支出的風險、台灣房市跟股市；首頁做初步警示): every day at 18:20, the
    public data the issues read (SEC filings, the central bank's tables, the real-price registrations, the margin loans)
    and the lights (research/issues.py)."""
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir
    from quant_platform.research import issues
    from quant_platform.research.history.finmind import env_token
    from quant_platform.research.jobs import JobLog

    root = FilePath(_instance_dir(container.settings.database_url)).parent
    research = _instance_dir(container.settings.database_url) / "research"
    with JobLog(research).start("議題追蹤：抓 SEC 財報、央行房貸、實價登錄、融資餘額，重算警示燈號",
                                "scheduler refresh_issues") as job:
        payload = issues.refresh(research, token=env_token(root) or container.settings.finmind_token)
        counts = payload["counts"]
        job.payload["summary"] = f"告警 {counts['alert']}、警示 {counts['watch']}、正常 {counts['ok']}、沒有資料 {counts['none']}"
    return counts


def fetch_forward_minutes(container: "Container", now: datetime | None = None) -> object | None:
    """2026-10-28 (S9-W37; research_method §7「RL 第七版」): trading days at 19:40, the minute bars of the last week's
    forward buys (research/intraday.py), the out-of-sample data for the 13:00-or-close buy."""
    from datetime import timedelta
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir
    from quant_platform.research import intraday
    from quant_platform.research.history.finmind import env_token
    from quant_platform.research.jobs import JobLog

    root = FilePath(_instance_dir(container.settings.database_url)).parent
    research = _instance_dir(container.settings.database_url) / "research"
    local = (now or datetime.now(ZoneInfo(container.settings.scheduler_timezone))).date()
    token = env_token(root) or container.settings.finmind_token
    if not token:
        return None
    with JobLog(research).start("前向買單的分 K（最近 7 天）", "scheduler fetch_forward_minutes") as job:
        found = intraday.fetch_forward(research / "history", research, token, local - timedelta(days=7), job)
        job.payload["summary"] = f"{found['days']} 天、{found['wanted']} 筆、新抓 {found['asked']}、失敗 {found['errors']}"
        if found.get("stopped"):
            job.payload["summary"] += f"；沒抓完就停：{found['stopped']}"
    if found.get("stopped"):
        # 2026-12-07: ended as a failure, so the failure register, the 16:00 check and the notification say it (it had
        # failed every request since the paid plan ended and only the job's own summary knew)
        raise RuntimeError(f"前向買單的分 K 沒抓完：{found['stopped']}")
    return found


def check_invariants(container: "Container", now: datetime | None = None) -> object | None:
    """2026-10-20 (使用者：專案需求跟 AGENTS.md 有沒有在看): the owner's decisions checked as code on trading days at 16:00,
    after the forward records (research/invariants.py); a failure is notified."""
    from quant_platform.container import _instance_dir
    from quant_platform.research import invariants

    instance = _instance_dir(container.settings.database_url)
    local = (now or datetime.now(ZoneInfo(container.settings.scheduler_timezone)))
    closure = _exchange_closure(container, "TW", local)
    if closure is not None:     # 2026-10-23 (颱風休市): no news or records are due on a closed day
        logger.info("Skipping invariant checks: TW market closed (%s)", closure)
        return None
    checks = invariants.run(instance / "research", local.date(), instance / "backups" / "daily",
                            site="http://127.0.0.1:5000", now=local)  # 2026-10-28: the research pages opened as the owner would
    invariants.save(instance / "research", checks, local)
    failed = [item for item in checks if not item["ok"]]
    if failed:
        _notify_failure(container, f"invariants:{local.date()}", "需求檢查",
                        "；".join(f"{item['name']}（{item['detail']}）" for item in failed[:4]))
    return checks


def run_test_suite(container: "Container", runner=None) -> object | None:
    """2026-10-20 (docs/project_risks.md item 9): the whole test suite every Sunday at 04:30, the result on the System
    page (application/test_runs.py); a failure is notified."""
    from quant_platform.application import test_runs
    from quant_platform.container import _instance_dir
    from quant_platform.research.jobs import JobLog

    instance = _instance_dir(container.settings.database_url)
    with JobLog(instance / "research").start("每週自動測試（全部測試）", "scheduler run_test_suite") as job:
        summary = test_runs.run(instance.parent, instance / "test_runs", **({"runner": runner} if runner else {}))
        job.payload["summary"] = (f"通過 {summary['passed']}、失敗 {summary['failed']}、略過 {summary['skipped']}"
                                  f"（{float(summary['seconds']) / 60:.0f} 分鐘）")
    if not summary["ok"]:
        names = "、".join(item["test"].split("::")[-1] for item in summary["failures"][:5]) or "；".join(summary["tail"])
        _notify_failure(container, f"tests:{datetime.now().date()}", "每週自動測試", names)
    return summary


def refresh_disclosures(container: "Container", today=None, modules=None) -> object | None:
    """2026-10-20: model H (in the month's list and the forward accounts) reads the insiders' notices, the buyback
    programs and the directors' pledges; each kept current on trading days at 07:40 — the notices' days not stored
    yet, this and last year's buybacks, the last two months' pledges — and rebuilt (research/history/insider.py,
    buyback.py, pledge.py)."""
    from quant_platform.container import _instance_dir
    from quant_platform.research.history import buyback, insider, pledge
    from quant_platform.research.jobs import JobLog

    insider, buyback, pledge = modules or (insider, buyback, pledge)
    research = _instance_dir(container.settings.database_url) / "research"
    base = research / "history"
    day = today or datetime.now(ZoneInfo(container.settings.scheduler_timezone)).date()
    with JobLog(research).start("補抓內部人申報、庫藏股、董監質押（模型 H 的特徵）",
                                "scheduler refresh_disclosures") as job:
        notices = insider.download(base, day)
        insider.build(base)
        programs = buyback.fetch(base, day)
        buyback.build(base)
        pledges = pledge.fetch(base, day)
        pledge.build(base)
        job.payload["summary"] = (f"內部人新 {notices['stored']} 天；庫藏股請求 {programs['asked']} 次；"
                                  f"質押請求 {pledges['asked']} 次")
    return {"insider": notices, "buyback": programs, "pledge": pledges}


def collect_tdcc_holding(container: "Container", get=None) -> object | None:
    """2026-10-20: the depository's weekly holder distribution (TDCC open data, only the latest week is free), stored
    each time a new week appears (research/history/tdcc.py); every day at 08:20."""
    from quant_platform.container import _instance_dir
    from quant_platform.research.history import tdcc
    from quant_platform.research.jobs import JobLog

    research = _instance_dir(container.settings.database_url) / "research"
    with JobLog(research).start("集保股權分散表（每週，開放資料只有最新一週，從現在起累積）",
                                "scheduler collect_tdcc_holding") as job:
        found = tdcc.fetch(research / "history", **({"get": get} if get else {}))
        if found["stored"]:
            built = tdcc.build(research / "history")
            job.payload["summary"] = f"新的一週 {found['date']}（{found['rows']:,} 列）；累積 {built['weeks']} 週"
        else:
            job.payload["summary"] = f"{found['date']} 已經存過" if found["date"] else "沒有資料"
    return found


def score_news_events(container: "Container", now: datetime | None = None, client=None) -> object | None:
    """R15 D (2026-10-09): at 21:45 on trading days, the collected headlines not scored yet turned into event
    fields by the model (research/news_events.py), inside the monthly LLM budget."""
    from quant_platform.container import _instance_dir
    from quant_platform.research import news_events
    from quant_platform.research.jobs import JobLog

    research = _instance_dir(container.settings.database_url) / "research"
    base = research / "history"
    if not news_events.pending_days(base):
        return None
    client = client or news_events.build_client(container.settings, research)
    if client is None:
        return None
    with JobLog(research).start("新聞事件評分（LLM，每月預算內）", "scheduler score_news_events") as job:
        outcome = news_events.run(client, base, job=job, now=now)
        job.payload["summary"] = (f"評了 {len(outcome['scored'])} 天、待評 {outcome['pending']} 天"
                                  + (f"；停止：{outcome['error']}" if outcome["error"] else ""))
    return outcome


def run_research_agent(container: "Container") -> object | None:
    """S4-W04: one night of the AI researcher (development period only)."""
    from quant_platform.container import _instance_dir
    from quant_platform.research.agent.researcher import build_agent
    from quant_platform.research.market import available_assets, load_market

    from quant_platform.research.forward import STANDARD_PLAN
    from quant_platform.research.promotion import PromotionPipeline, promotion_limits

    research = _instance_dir(container.settings.database_url) / "research"
    base = research / "history"
    if not (base / "manifest.json").is_file():
        return None
    market = load_market(available_assets(base), base)
    entries = []
    # S9-W07 (2026-10-09): the ETF-era researcher (2004-2016, ETF specs) no longer runs; the new-design one
    # runs once a week from start_daily_researcher. build_agent stays for the research page's status.
    _ = build_agent
    # S4-W06: candidates that pass every gate move on (validation, holdout once, forward).
    # The aggressive track's drawdown limit is the owner's current plan tolerance (none: closed).
    limits = promotion_limits(container.investment_plan_service.current())
    events = PromotionPipeline(research, STANDARD_PLAN, **limits).advance(market)
    if events:
        logger.info("Promotion: %s", [(event.name, event.stage, event.outcome) for event in events])
    return len(entries)


def start_daily_researcher(container: "Container", now: datetime | None = None, launch=None) -> object | None:
    """S9-W07 (2026-10-09): Saturdays at the researcher hour, one round of the new-design AI researcher in the
    background (scripts/start-research.ps1 -Name ai-researcher), when it is on."""
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir

    from quant_platform.research.agent.daily_researcher import ran_within

    if not container.settings.research_agent_enabled:
        return None
    if ran_within(_instance_dir(container.settings.database_url) / "research", 6, now):
        return None                                 # a round already ran this week (a manual one counts)
    script = FilePath(_instance_dir(container.settings.database_url)).parent / "scripts" / "start-research.ps1"
    if launch is not None:
        launch()
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                        "-Name", "ai-researcher"], check=False, timeout=120)
    logger.info("AI researcher round started")
    return True


def start_hypotheses(container: "Container", now: datetime | None = None, launch=None) -> object | None:
    """2026-10-13: every few minutes, when an owner's hypothesis is waiting and none is being checked, the
    check in the background (scripts/start-research.ps1 -Name hypotheses); not while the market closes or
    the research data and forward record update (13:25-14:45, 15:10-15:55)."""
    import subprocess
    from pathlib import Path as FilePath

    from quant_platform.container import _instance_dir
    from quant_platform.research import hypothesis

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    minute = local_now.hour * 60 + local_now.minute
    if local_now.weekday() < 5 and (13 * 60 + 25 <= minute <= 14 * 60 + 45 or 15 * 60 + 10 <= minute <= 15 * 60 + 55):
        return None
    research = _instance_dir(container.settings.database_url) / "research"
    waiting = hypothesis.pending(research)
    if not waiting or any(item.get("status") == "running" for item in hypothesis.items(research, 50)):
        return None
    script = FilePath(_instance_dir(container.settings.database_url)).parent / "scripts" / "start-research.ps1"
    if launch is not None:
        launch()
    elif script.is_file():
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                        "-Name", "hypotheses"], check=False, timeout=120)
    logger.info("Hypothesis check started for %s", len(waiting))
    return len(waiting)


def save_weekly_research_report(container: "Container", now: datetime | None = None) -> object | None:
    """S6-W04: keep a copy of the finished week's research report (Sunday 23:30)."""
    from quant_platform.container import _instance_dir
    from quant_platform.research.weekly import save_weekly_report

    zone = ZoneInfo(container.settings.scheduler_timezone)
    local_now = (now or datetime.now(zone)).astimezone(zone)
    return save_weekly_report(_instance_dir(container.settings.database_url) / "research", local_now.date())


def probe_close_availability(container: "Container") -> object:
    """S1-W05 measurement tick; the probe itself limits to 13:30–14:45 on trading days."""
    return container.close_availability.run()


def _add_maintenance_jobs(scheduler: "BaseScheduler", container: "Container") -> None:
    # 2026-11-12: the heavy jobs run in a child process, their memory back to the system at the end (scheduler/child.py)
    from quant_platform.scheduler.child import in_child

    """Nightly prediction archive (02:30) and database backup (03:00), the
    close-availability probe (trading days 13:30–14:45, S1-W05), plus the
    TWSE calendar refresh shortly after start and then at most once per day.

    The archive needs the same exclusive database lock as the daily workflows;
    the backup reads one consistent snapshot and needs no lock.
    """
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.interval import IntervalTrigger

    timezone = container.settings.scheduler_timezone
    scheduler.add_job(
        archive_superseded_predictions,
        args=[container],
        trigger=CronTrigger(hour=2, minute=30, timezone=timezone),
        id="prediction_archive",
        name="封存舊實驗預測到 Parquet（每日 02:30）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )
    scheduler.add_job(
        backup_database,
        args=[container],
        trigger=CronTrigger(hour=3, minute=0, timezone=timezone),
        id="database_backup",
        name="資料庫線上備份（每日 03:00，保留 7 份）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=2 * 60 * 60,
    )
    scheduler.add_job(
        mirror_research,
        args=[container],
        trigger=CronTrigger(hour=3, minute=30, timezone=timezone),
        id="research_mirror",
        name="研究資料與資料庫第二份備份到另一顆硬碟（每日 03:30）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 60 * 60,
    )
    scheduler.add_job(
        in_child(refresh_research_history),
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=15, minute=15, timezone=timezone),
        id="research_history_refresh",
        name="研究用長歷史資料補抓當月（交易日 15:15）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )
    scheduler.add_job(
        fetch_official_close,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour="13-14", minute="*", timezone=timezone),
        id="official_close_fetch",
        name="官方收盤（證交所全市場，交易日 13:49～14:25 每分鐘，到手即停）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=50,
    )
    scheduler.add_job(
        in_child(warm_after_close),
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=12, minute=40, timezone=timezone),
        id="after_close_warm",
        name="盤後單暖身（交易日 12:40：把盤後單要讀的模型分數先算好，另開程序）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=1800,
    )
    scheduler.add_job(
        in_child(prepare_after_close_orders, when=after_close_due),
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour="13-14", minute="*", timezone=timezone),
        id="after_close_orders",
        name="今天的盤後單（交易日 13:50～14:25，證交所收盤表到手就算，14:30 前下單）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=50,
    )
    scheduler.add_job(
        fetch_forward_minutes,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=19, minute=40, timezone=timezone),
        id="forward_minutes",
        name="前向買單的分 K（交易日 19:40：最近 7 天前向帳戶買進的股票，RL 成交時點的樣本外資料）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        refresh_issues,
        args=[container],
        trigger=CronTrigger(hour=18, minute=20, timezone=timezone),
        id="issues_refresh",
        name="議題追蹤（每天 18:20：SEC 財報、央行房貸、實價登錄、融資餘額，重算警示燈號）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        collect_market_news,
        args=[container],
        trigger=CronTrigger(hour="7,12,17,22", minute=10, timezone=timezone),
        id="market_news_collection",
        name="收集財經新聞（每天 07:10、12:10、17:10、22:10，RSS）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3 * 3600,
    )
    scheduler.add_job(
        refresh_disclosures,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=7, minute=40, timezone=timezone),
        id="disclosure_refresh",
        name="補抓內部人申報、庫藏股、董監質押（交易日 07:40，模型 H 的特徵）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        start_trade_audit,
        args=[container],
        trigger=CronTrigger(day_of_week="sun", hour=6, minute=0, timezone=timezone),
        id="trade_audit",
        name="交易規則稽核（每週日 06:00：每個規則逐筆檢查漲跌停、整股零股、成交量、費稅；接著用回測引擎核對每個前向帳戶的決策）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=12 * 3600,
    )
    scheduler.add_job(
        start_llm_agent,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=15, minute=40, timezone=timezone),
        id="llm_agent",
        name="AI 選股代理人（交易日 15:40 收盤資料進來後決定，隔天收盤成交；前向實驗）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=2 * 3600,
    )
    scheduler.add_job(
        start_llm_trader,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=15, minute=35, timezone=timezone),
        id="llm_trader",
        name="LLM 交易員（交易日 15:35 收盤資料進來後決定，隔天收盤成交；前向實驗）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=2 * 3600,
    )
    scheduler.add_job(
        start_live_flow,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=8, minute=57, timezone=timezone),
        id="live_flow",
        name="盤中資金流（交易日 08:57 啟動，每 15 秒全市場快照到 13:30；只顯示）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3 * 3600,
    )
    scheduler.add_job(
        start_finmind_paid,
        args=[container],
        trigger=CronTrigger(minute=20, timezone=timezone),
        id="finmind_paid",
        name="FinMind 付費方案偵測（每小時 20 分讀 .env 的金鑰；付款後自動下載付費資料並做第一輪分析，只一次）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=2 * 3600,
    )
    scheduler.add_job(
        start_paid_daily,
        args=[container],
        trigger=CronTrigger(hour="7,22", minute=5, timezone=timezone),
        id="paid_daily",
        name="付費資料每天補到最新（07:05、22:05，方案有效期間：八大行庫、融資維持率、借券擔保、鉅額交易、主力集中度、分點）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3 * 3600,
    )
    scheduler.add_job(
        start_us_daily,
        args=[container],
        trigger=CronTrigger(hour=7, minute=10, timezone=timezone),
        id="us_daily",
        name="美國資料每天補到最新（07:10：美股個股與指數 65 檔、殖利率與利差等市場序列、就業／通膨／景氣統計的新公布版本）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=5 * 3600,
    )
    scheduler.add_job(
        start_knowledge_index,
        args=[container],
        trigger=CronTrigger(minute=45, timezone=timezone),
        id="knowledge_index",
        name="研究知識庫（每小時 45 分：紀錄有變就重建，新的紀錄編成 BGE-M3 向量進 Qdrant）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )
    scheduler.add_job(
        catch_up_close,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour="7,15,19", minute=55, timezone=timezone),
        id="close_catch_up",
        name="收盤資料與前向紀錄沒跟上就補做（交易日 07:55、15:55、19:55 檢查）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )
    scheduler.add_job(
        check_invariants,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=16, minute=0, timezone=timezone),
        id="invariant_checks",
        name="需求檢查（交易日 16:00，前向紀錄之後；對照需求與 AGENTS.md）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        run_test_suite,
        args=[container],
        trigger=CronTrigger(day_of_week="sun", hour=4, minute=30, timezone=timezone),
        id="weekly_test_suite",
        name="每週自動測試（週日 04:30，結果在系統頁）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=12 * 3600,
    )
    scheduler.add_job(
        collect_tdcc_holding,
        args=[container],
        trigger=CronTrigger(hour=8, minute=20, timezone=timezone),
        id="tdcc_holding_collection",
        name="集保股權分散表（每天 08:20 檢查，有新的一週才存）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        collect_news,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=14, minute=40, timezone=timezone),
        id="news_collection",
        name="收集新聞（交易日 14:40，前一個交易日、成交值前 150 檔與前向觀察持股）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3 * 3600,
    )
    scheduler.add_job(
        in_child(record_forward_simulation),
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=15, minute=30, timezone=timezone),
        id="forward_simulation",
        name="前向模擬紀錄（交易日 15:30）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3 * 3600,
    )
    scheduler.add_job(
        start_statements_refresh,
        args=[container],
        trigger=CronTrigger(hour=22, minute=15, timezone=timezone),
        id="statements_refresh",
        name="財報季更新（每晚 22:15 檢查，法定期限過後每季一次，背景啟動）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        start_rolling,
        args=[container],
        trigger=CronTrigger(hour=22, minute=30, timezone=timezone),
        id="rolling_forward",
        name="每月滾動前向測試（每晚 22:30：每個截止日一次挑策略與重訓；之後每個交易日更新前向測試，背景啟動）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        in_child(measure_decay),
        args=[container],
        trigger=CronTrigger(day_of_week="sat", hour=7, minute=30, timezone=timezone),
        id="decay_watch",
        name="因子與模型衰減監控（每週六 07:30，另開程序）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=12 * 3600,
    )
    scheduler.add_job(
        in_child(retrain_models),
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=22, minute=45, timezone=timezone),
        id="model_retrain",
        name="機器學習模型年度重訓（交易日 22:45 檢查，新的一年才訓練）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        update_chips,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=21, minute=30, timezone=timezone),
        id="chips_update",
        name="每晚籌碼與基本面（交易日 21:30，證交所與櫃買日報）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        score_news_events,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=21, minute=45, timezone=timezone),
        id="news_events",
        name="新聞事件評分（交易日 21:45，LLM，每月預算內）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        in_child(build_stock_snapshot),
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour=15, minute=45, timezone=timezone),
        id="stock_snapshot",
        name="個股因子快照（交易日 15:45，個股頁用）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3 * 3600,
    )
    scheduler.add_job(
        probe_close_availability,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour="13-14", minute="*", timezone=timezone),
        id="close_availability_probe",
        name="收盤資料時效實測（交易日 13:30–14:45 每分鐘）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=30,
    )
    scheduler.add_job(
        save_weekly_research_report,
        args=[container],
        trigger=CronTrigger(day_of_week="sun", hour=23, minute=30, timezone=timezone),
        id="weekly_research_report",
        name="每週研究報告存檔（週日 23:30）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        run_research_agent,
        args=[container],
        trigger=CronTrigger(hour=container.settings.research_agent_hour, minute=0, timezone=timezone),
        id="research_agent",
        name=f"舊設計晉級檢查（每晚 {container.settings.research_agent_hour}:00）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )
    scheduler.add_job(
        start_hypotheses,
        args=[container],
        trigger=IntervalTrigger(minutes=5, timezone=timezone),
        id="hypotheses",
        name="假設檢驗（有等待中的假設時，每 5 分鐘啟動一次背景檢驗）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    scheduler.add_job(
        start_daily_researcher,
        args=[container],
        trigger=CronTrigger(day_of_week="sat", hour=container.settings.research_agent_hour, minute=0, timezone=timezone),
        id="daily_researcher",
        name=f"AI 研究員（每週六 {container.settings.research_agent_hour}:00，背景執行，每月預算內）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )
    scheduler.add_job(
        notify_plan_advice,
        args=[container],
        trigger=CronTrigger(day_of_week="mon-fri", hour="13-14", minute="*/5", timezone=timezone),
        id="line_plan_advice",
        name="LINE 投入日建議（投入日 13:45–14:25 每 5 分鐘，每天最多一則）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=120,
    )
    scheduler.add_job(
        refresh_market_calendar,
        args=[container],
        trigger=IntervalTrigger(
            hours=1,
            start_date=datetime.now(ZoneInfo(timezone)) + timedelta(seconds=20),
            timezone=timezone,
        ),
        id="market_calendar_refresh",
        name="證交所開休市日期更新（每日一次）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    scheduler.add_job(
        refresh_ex_dividends,
        args=[container],
        trigger=IntervalTrigger(
            hours=1,
            start_date=datetime.now(ZoneInfo(timezone)) + timedelta(seconds=45),
            timezone=timezone,
        ),
        id="ex_dividend_refresh",
        name="證交所、櫃買除權除息預告更新（每 12 小時）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )


def start_background_scheduler(container: "Container") -> "BackgroundScheduler | None":
    if not container.settings.scheduler_enabled:
        logger.info("Background scheduler disabled by configuration")
        return None

    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.date import DateTrigger
    from apscheduler.triggers.interval import IntervalTrigger

    timezone = container.settings.scheduler_timezone
    scheduler = BackgroundScheduler(timezone=timezone)
    job_count = configure_scheduler(scheduler, container)
    _add_maintenance_jobs(scheduler, container)
    scheduler.add_job(
        run_startup_catch_up,
        args=[container],
        trigger=DateTrigger(
            run_date=datetime.now(ZoneInfo(timezone)) + timedelta(seconds=15),
            timezone=timezone,
        ),
        id="startup_data_catch_up",
        name="啟動後補跑今日漏失資料",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        run_startup_catch_up,
        args=[container],
        trigger=IntervalTrigger(
            minutes=15,
            start_date=datetime.now(ZoneInfo(timezone)) + timedelta(seconds=30),
            timezone=timezone,
        ),
        id="daily_data_freshness_guard",
        name="盤後資料漏跑自動補抓",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    scheduler.add_job(
        run_universe_backfill,
        args=[container],
        trigger=IntervalTrigger(
            minutes=10,
            start_date=datetime.now(ZoneInfo(timezone)) + timedelta(minutes=2),
            timezone=timezone,
        ),
        id="tw_universe_continuous_backfill",
        name="台股研究池持續補資料（每批 20 檔）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    scheduler.start()
    logger.info(
        "Scheduler started with %s persisted jobs (%s)", job_count, timezone,
    )
    return scheduler


def run_scheduler_worker(container: "Container | None" = None) -> None:
    from apscheduler.triggers.date import DateTrigger
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.interval import IntervalTrigger
    from quant_platform.container import build_container

    dependencies = container or build_container()
    if not dependencies.settings.scheduler_enabled:
        logger.warning("Scheduler worker stopped because SCHEDULER_ENABLED=false")
        return
    dependencies.automation_service.recover_stale_runs(booted_at=booted_at())
    scheduler = BlockingScheduler(timezone=dependencies.settings.scheduler_timezone)
    from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED

    from quant_platform.research.gpu import release as release_gpu

    scheduler.add_listener(lambda _event: release_gpu(), EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)  # 2026-11-08: gpu.release
    scheduler.add_listener(failure_listener(dependencies, scheduler), EVENT_JOB_ERROR)       # 2026-11-12
    job_count = configure_scheduler(scheduler, dependencies)
    _add_maintenance_jobs(scheduler, dependencies)
    timezone = dependencies.settings.scheduler_timezone
    scheduler.add_job(
        run_startup_catch_up,
        args=[dependencies],
        trigger=DateTrigger(
            run_date=datetime.now(ZoneInfo(timezone)) + timedelta(seconds=15),
            timezone=timezone,
        ),
        id="startup_data_catch_up",
        name="啟動後補跑今日漏失資料",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        run_startup_catch_up,
        args=[dependencies],
        trigger=IntervalTrigger(
            minutes=15,
            start_date=datetime.now(ZoneInfo(timezone)) + timedelta(seconds=30),
            timezone=timezone,
        ),
        id="daily_data_freshness_guard",
        name="盤後資料漏跑自動補抓",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    scheduler.add_job(
        run_universe_backfill,
        args=[dependencies],
        trigger=IntervalTrigger(
            minutes=10,
            start_date=datetime.now(ZoneInfo(timezone)) + timedelta(minutes=2),
            timezone=timezone,
        ),
        id="tw_universe_continuous_backfill",
        name="台股研究池持續補資料（每批 20 檔）",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    logger.info(
        "Dedicated scheduler worker starting with %s persisted jobs and maintenance; lock backend=%s",
        job_count, dependencies.automation_service.overview().lock_backend,
    )
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler worker stopped")


def main() -> None:
    # Worker logs go to instance/worker.stderr.log (scripts/run_local_services.ps1);
    # without a handler only warnings reached it and the file stayed empty.
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("apscheduler").setLevel(logging.WARNING)  # "Running job …" every minute at 13–14
    run_scheduler_worker()


if __name__ == "__main__":
    main()
