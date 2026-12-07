"""Today's orders before the after-hours sessions close (2026-10-14; 使用者：要提供在 14:30 前就能算出建議的策略——
隔天成交是另一種價格、另一種策略，不是平台該留給你的限制).

The backtests decide on a session's close and fill in that session's after-hours sessions, which take orders
until 14:30: the fixed-price session (14:00–14:30, round lots only, at the close) and the odd-lot auction
(13:40–14:30, one price at 14:30). TWSE's all-market table (MI_INDEX ALLBUT0999) is out 19–31 minutes after the
13:30 close (13:49–14:01 measured, ``instance/close_availability.jsonl``) and holds every listed stock, 0050 and
TAIEX — everything a listed-stock rule reads that day (chips are the previous session's, statements and
revenue are older). ``prepare`` adds that table to the research data as one more session (the stock files
and index series are written after 15:14), runs every rule of the common-start board (COMMON_START, listed
stocks) to today with the engine the backtests use, and writes today's orders to
``forward/stocks/orders/<date>.json``: per rule, each order's round lots for the fixed-price session and its
odd lot for the odd-lot auction with a limit price, and the holdings after. Rules on TPEx stocks are left
out: TPEx's table is not out before 14:30.
"""

from __future__ import annotations

import json
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from quant_platform.research import files

TAIPEI = ZoneInfo("Asia/Taipei")
FOLDER = Path("forward") / "stocks" / "orders"
MIN_ROWS = 500                    # a table with fewer listed stocks is not today's full table yet
# 2026-10-29: the report was written whole after every rule — 3,607 rules made it 14 minutes of encoding and about
# 15 GB written; it is written after the first rule, then at most every SAVE_EVERY seconds, and at the end
SAVE_EVERY = 10.0
ALIVE = 600.0                     # a report not written for this long is a run that died
# 2026-10-29: the run died at 14:27 with 2,222 accounts done and none of today's decisions kept (they were written only
# at the end); the decisions so far are written every DECISIONS_EVERY seconds too
DECISIONS_EVERY = 120.0


def today_table(payload: object, day: date) -> tuple[list[dict], float | None, float | None]:
    """(the listed common stocks' rows, 0050's close, TAIEX's close) from TWSE's MI_INDEX payload."""
    from quant_platform.research.history.official import number
    from quant_platform.research.history.stocks import parse_twse_all_day

    rows = parse_twse_all_day(payload, day)
    benchmark = taiex = None
    if isinstance(payload, dict):
        for table in payload.get("tables") or []:
            fields = (table or {}).get("fields") or []
            for item in table.get("data") or []:
                if fields[:2] == ["證券代號", "證券名稱"] and str(item[0]).strip() == "0050" and len(item) > 8:
                    benchmark = number(item[8])
                if fields[:1] == ["指數"] and str(item[0]).strip() == "發行量加權股價指數":
                    taiex = number(item[1])
    return rows, benchmark, taiex


def revisions(research: Path, history: Path, day: date, codes=None) -> dict[str, dict] | None:
    """2026-10-27: the stocks whose close, volume or turnover in the day's data differ from the table the after-close
    orders read at 13:50 (``<day>.table.json``): {code: {"orders": {...}, "data": {...}}} — only ``codes`` when given;
    None when the table was not kept or the day's data is not in yet."""
    from quant_platform.research.history.stocks import read_year

    path = Path(research) / FOLDER / f"{day.isoformat()}.table.json"
    if not path.is_file():
        return None
    kept, _benchmark, _taiex = today_table(json.loads(path.read_text(encoding="utf-8")), day)
    data = {row["code"]: row for row in read_year(Path(history) / "stocks" / "twse" / f"{day.year}.parquet")
            if row["date"] == day}
    if not data:
        return None
    wanted = {str(code).split(".")[0] for code in codes} if codes is not None else None
    output = {}
    for row in kept:
        code = row["code"]
        if wanted is not None and code not in wanted:
            continue
        final = data.get(code)
        fields = ("close", "volume", "turnover")
        if final is None or any(float(row.get(name) or 0) != float(final.get(name) or 0) for name in fields):
            output[code] = {"orders": {name: row.get(name) for name in fields},
                            "data": {name: (final or {}).get(name) for name in fields}}
    for code in sorted((wanted or set()) - {row["code"] for row in kept}):
        output[code] = {"orders": None, "data": {name: (data.get(code) or {}).get(name) for name in ("close", "volume", "turnover")}}
    return output


def order_lines(entry: dict, close: float, previous: float | None, names: dict[str, str]) -> dict[str, object]:
    """One engine order as the owner places it: the round lots in the fixed-price session at the close, the odd
    lot in the odd-lot auction with a limit (close ± 1% inside the day's limits, ``costs.order_limit``)."""
    from quant_platform.research.costs import order_limit
    from quant_platform.research.legacy_challenger import _tick

    symbol = str(entry["symbol"])
    code = symbol.split(".")[0]
    row: dict[str, object] = {"code": code, "name": names.get(code, ""), "close": close}
    if entry["side"] == "BLOCKED":
        row.update(side=entry.get("order"), refused=entry.get("reason"))
        return row
    shares = int(round(float(entry["shares"])))
    lots, odd = divmod(shares, 1000)
    side = entry["side"]
    row.update(side=side, shares=shares, model_price=entry["price"], fee=entry["fee"], tax=entry["tax"],
               amount=round(shares * float(entry["price"])))
    parts = []
    if lots:
        parts.append({"session": "盤後定價（14:00–14:30，以收盤價成交，整張）", "shares": lots * 1000, "price": close})
    if odd:
        parts.append({"session": "盤後零股（13:40–14:30 委託，14:30 撮合）", "shares": odd,
                      "limit": order_limit(close, side, previous, tick_size=_tick(symbol))})
    row["parts"] = parts
    return row


def warm(history: Path, research: Path, costs=None) -> dict[str, object] | None:
    """2026-11-12: before the table comes, every tracked rule ranked on the last session in the files — what the
    orders will need and is not kept any more is computed now, not against the 14:30 close.

    The model scores are kept by block under a key of everything they come from (model.block_key: the model file, the
    features' values, model.py itself). Whatever changes a key — model.py changed and deployed (11/12: the orders took
    18 minutes, 5 the days before; 11/02 the same), a model fitted again, a factor's values revised — the first run to
    need the scores computes them. This is that first run, in its own process at 12:40 (scheduler: warm_after_close).
    With the blocks kept it is the ranking of one session. It reads the data as ``prepare`` does without today's table
    and writes nothing of the day's: no table, no orders, no decision. None when nothing is tracked or the files are
    empty; a rule that fails is counted and the others go on."""
    from quant_platform.research import daily
    from quant_platform.research.blend import BlendRule
    from quant_platform.research.costs import broker_costs
    from quant_platform.research.daily import (
        RECENT_START, ChipStore, DailyRule, FactorPanel, Industries, account_parking, daily_weights, exposure_schedule,
        load_industries, market_closes,
    )
    from quant_platform.research.model import SCORE_CACHE, models_root
    from quant_platform.research.stock_forward import StockForwardTracker
    from quant_platform.research.stock_rules import WARMUP_YEARS, Panel, load_stock_data

    items = [item for item in StockForwardTracker(research).tracked()
             if not item.get("stopped") and item.get("kind") in ("daily", "blend")
             and (item.get("rule") or {}).get("universe", "twse") == "twse"]
    if not items:
        return None
    started = time.monotonic()
    root = models_root(history)

    def blocks() -> int:
        return sum(1 for _path in root.glob(f"*/{SCORE_CACHE}/*.npy")) if root.is_dir() else 0

    kept_before = blocks()
    costs = costs or broker_costs("cathay")
    data = load_stock_data(history, RECENT_START.year - WARMUP_YEARS, datetime.now(TAIPEI).year)
    panel = Panel(data)
    if not panel.sessions:
        return None
    last = panel.sessions[-1]
    fp = FactorPanel(panel, Industries(load_industries(history)), ChipStore(history, panel.sessions, panel.symbols, panel.close),
                     market_closes(history, panel.sessions), root)
    fp._memo = {}
    seen: set[str] = set()
    errors = 0
    for item in items:
        try:
            rules = ([sleeve.rule for sleeve in BlendRule.model_validate(item["rule"]).sleeves]
                     if item.get("kind") == "blend" else [DailyRule.model_validate(item["rule"])])
            for rule in rules:
                if rule.rule_hash in seen:
                    continue
                seen.add(rule.rule_hash)
                ranks = daily.daily_rankings(fp, rule, last, last)
                daily_weights(fp, rule, ranks)
                account_parking(data, fp, rule, costs)
                exposure_schedule(data, fp, rule, costs)
        except Exception:                          # the orders will say what is wrong with it; the others go on
            errors += 1
    return {"day": last.isoformat(), "rules": len(items), "ranked": len(seen), "errors": errors,
            "new_blocks": blocks() - kept_before, "seconds": round(time.monotonic() - started, 1)}


def keep_inputs(research: Path, day: date, fp) -> Path | None:
    """2026-12-07 (the forward audit on the 13:50 table: of 22 accounts differing on 12-04 only, 4 decided the same on
    the kept table, the 18 others all read model scores — and what the scores were at 13:50 was not kept): the day's
    column of every factor matrix these orders computed, the model scores among them, written beside the orders as
    ``<day>.inputs.npz`` (``symbols``, ``names``, ``values``: names × symbols, float32). About 2 MB a day."""
    import numpy as np

    position = fp.index.get(day)
    if position is None:
        return None
    names, columns = [], []
    for name, value in list(fp._cache.items()):
        if (isinstance(name, str) and not name.startswith("__") and isinstance(value, np.ndarray) and value.ndim == 2
                and value.shape[0] == len(fp.symbols) and position < value.shape[1]):
            names.append(name)
            columns.append(np.asarray(value[:, position], dtype=np.float32))
    if not names:
        return None
    folder = Path(research) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{day.isoformat()}.inputs.npz"
    partial = folder / f"{day.isoformat()}.inputs.partial.npz"
    np.savez_compressed(partial, symbols=np.array(list(fp.symbols)), names=np.array(names), values=np.vstack(columns))
    files.replace(partial, path, wait=30.0)
    return path


def kept_inputs(research: Path, day: date) -> dict[str, dict[str, float]] | None:
    """{factor: {symbol: value}} as the orders of ``day`` read them (``keep_inputs``); None when not kept."""
    import numpy as np

    path = Path(research) / FOLDER / f"{day.isoformat()}.inputs.npz"
    if not path.is_file():
        return None
    with np.load(path, allow_pickle=False) as kept:
        symbols, names, values = [str(item) for item in kept["symbols"]], [str(item) for item in kept["names"]], kept["values"]
        return {name: dict(zip(symbols, (float(value) for value in values[row]))) for row, name in enumerate(names)}


def prepare(history: Path, research: Path, day: date, payload: object, costs=None,
            now: datetime | None = None, min_rows: int = MIN_ROWS) -> dict[str, object] | None:
    """Today's orders of every board rule (see the module text); None while the table is not complete."""
    from quant_platform.research.blend import BlendAccount, BlendRule
    from quant_platform.research.costs import broker_costs
    from quant_platform.research.daily import (
        ENGINE_VERSION, RECENT_START, ChipStore, DailyRule, FactorPanel, Industries, load_industries, market_closes, simulate_daily,
    )
    from quant_platform.research.forward_board import common_start
    from quant_platform.research.model import models_root
    from quant_platform.research.stock_forward import StockForwardTracker, _names
    from quant_platform.research.stock_rules import WARMUP_YEARS, Panel, SeedPlan, load_stock_data

    rows, benchmark, taiex = today_table(payload, day)
    if len(rows) < min_rows or not benchmark or not taiex:
        return None
    # 2026-10-27 (forward audit: 7 accounts' 10/27 decisions differed from the ranking on the 15:16 data — 2348's
    # 20-session turnover crossed the 20M line only with the day's full turnover; the 13:50 table was overwritten by the
    # 15:16 fetch): the table these orders read is kept beside them, and ``revisions`` compares it with the day's data
    tables = research / FOLDER
    tables.mkdir(parents=True, exist_ok=True)
    (tables / f"{day.isoformat()}.table.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    started = (now or datetime.now(TAIPEI)).astimezone(TAIPEI)
    clock = time.monotonic()
    costs = costs or broker_costs("cathay")
    items = [item for item in StockForwardTracker(research).tracked()
             if not item.get("stopped") and item.get("kind") in ("daily", "blend")
             and (item.get("rule") or {}).get("universe", "twse") == "twse"]
    from quant_platform.research.forward_board import load as board_load

    ranks_now = {row["rule_hash"]: row.get("rank", 10**6) for row in (board_load(research) or {}).get("rows", [])}
    items.sort(key=lambda item: ranks_now.get(item["rule_hash"], 10**6))     # the board's best first
    if any("us_sox_beta" in json.dumps(item.get("rule") or {}) for item in items):
        # 2026-11-21: an account reading the US factor needs last night's index before its orders
        from quant_platform.research.us_factors import refresh as us_refresh

        us_refresh(history, day)
    if any('"vol_scale": "us_hot_' in json.dumps(item.get("rule") or {}) for item in items):
        # 2026-11-22: an account whose share held reads the US overheating count needs the latest publications
        from quant_platform.research.us_factors import refresh_hot

        refresh_hot(history)
    data = load_stock_data(history, RECENT_START.year - WARMUP_YEARS, day.year, extra=(day, rows, benchmark))
    panel = Panel(data)
    market = market_closes(history, panel.sessions).copy()
    if panel.sessions and panel.sessions[-1] == day:
        market[-1] = taiex                        # TAIEX's series is written after 15:14
    fp = FactorPanel(panel, Industries(load_industries(history)), ChipStore(history, panel.sessions, panel.symbols, panel.close),
                     market, models_root(history))
    fp._memo = {}               # 2026-10-29 (daily.remember): shadows and sleeves shared across the accounts
    names = {row["code"]: row["name"] for row in rows} | _names(history, day.year)
    plan = SeedPlan()
    # 2026-12-07 (12/01: 5 min 33 s, 12/07: 12 min 57 s, about the same accounts): where the time goes — reading
    # the data, each kind of account, writing the report — kept in the report (``seconds``, ``accounts``)
    spent = {"load": round(time.monotonic() - clock, 1), "blend": 0.0, "us_hot": 0.0, "guard": 0.0, "plain": 0.0,
             "save": 0.0}
    counted = {"blend": 0, "us_hot": 0, "guard": 0, "plain": 0}
    from quant_platform.research.decisions import DecisionStore
    from quant_platform.research.decisions import key as decision_key
    from quant_platform.research.decisions import rankings as kept_rankings
    from quant_platform.research.decisions import sizing as kept_sizing

    # 2026-10-15: the days already decided stay as they were; today's decisions are kept, so the 15:30 record and
    # the board hold what these orders say
    store = DecisionStore(research)
    output: list[dict] = []
    folder = research / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{day.isoformat()}.json"
    report = {"date": day.isoformat(), "common_start": common_start(day).isoformat(), "engine": ENGINE_VERSION,
              "table_rows": len(rows), "taiex": taiex, "benchmark_close": benchmark,
              "started_at": started.isoformat(timespec="seconds"), "total": len(items), "rules": output,
              "seconds": spent, "accounts": counted}

    saved = [0.0, time.monotonic()]          # the report, today's decisions

    def save(finished: bool) -> None:          # the page shows the first ones early
        if not finished and time.monotonic() - saved[1] >= DECISIONS_EVERY:
            store.save()
            saved[1] = time.monotonic()
        if not finished and len(output) > 1 and time.monotonic() - saved[0] < SAVE_EVERY:
            return
        report["done"] = len(output)
        report["finished_at"] = datetime.now(TAIPEI).isoformat(timespec="seconds") if finished else None
        partial = path.with_suffix(".partial")
        partial.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        try:                                   # 2026-10-29: a page or a check reading it (research/files.py)
            files.replace(partial, path, wait=300.0 if finished else 30.0)
        except PermissionError:
            if finished:
                raise
            return                             # held for half a minute: the next save writes it
        saved[0] = time.monotonic()

    for item in items:
        ledger: list = []
        snapshots: dict = {}
        # 2026-10-16 (audit): the forward account's own start, so the 15:30 record keeps what these orders say;
        # 2026-10-17: every account starts the day after the month's rolling cutoff (stock_forward.sync)
        start = date.fromisoformat(item["since"])
        scale = str((item.get("rule") or {}).get("vol_scale") or "none")
        sort = ("blend" if item.get("kind") == "blend" else "us_hot" if scale.startswith("us_hot_")
                else "plain" if scale == "none" else "guard")
        counted[sort] += 1
        began = time.monotonic()
        try:
            if item.get("kind") == "blend":
                rule = BlendRule.model_validate(item["rule"])
                BlendAccount(data, fp, rule, costs, start, day, store=store,
                             name=decision_key(item["rule_hash"], start), through=day).run(
                    start, day, plan, ledger=ledger, snapshots=snapshots)
            else:
                rule = DailyRule.model_validate(item["rule"])
                ranks = kept_rankings(fp, rule, start, day, store, decision_key(item["rule_hash"], start), day)
                # 2026-11-17: today's sizes written down with today's lists; the 15:30 record takes them
                weights, parked, exposure = kept_sizing(data, fp, rule, costs, ranks, start, store,
                                                        decision_key(item["rule_hash"], start), day)
                simulate_daily(data, rule, costs, start, day, ranks, plan, ledger=ledger, snapshots=snapshots,
                               weights=weights, parked=parked, exposure=exposure)
        except Exception as error:                # one bad rule does not stop the others
            spent[sort] = round(spent[sort] + time.monotonic() - began, 1)
            output.append({"rule_hash": item["rule_hash"], "name": item["name"], "error": str(error)[:200]})
            save(False)
            continue
        spent[sort] = round(spent[sort] + time.monotonic() - began, 1)
        orders = []
        for entry in ledger:
            if entry["day"] != day or entry["side"] not in ("BUY", "SELL", "BLOCKED"):
                continue
            series = data.closes.get(str(entry["symbol"]), {})
            earlier = [when for when in series if when < day]
            orders.append(order_lines(entry, series.get(day, 0.0), series[max(earlier)] if earlier else None, names))
        cash, units = snapshots.get(day, (0.0, {}))
        holdings = sorted(({"code": symbol.split(".")[0], "name": names.get(symbol.split(".")[0], ""), "shares": int(count),
                            "value": round(count * data.closes.get(symbol, {}).get(day, 0.0))}
                           for symbol, count in units.items() if count > 0), key=lambda row: -row["value"])
        output.append({"rule_hash": item["rule_hash"], "name": item["name"], "rank": ranks_now.get(item["rule_hash"]),
                       "orders": orders, "holdings": holdings, "cash": round(cash)})
        began = time.monotonic()
        save(False)
        spent["save"] = round(spent["save"] + time.monotonic() - began, 1)
    store.save()
    began = time.monotonic()
    try:                          # what these orders read, for a later audit; never fails the orders
        keep_inputs(research, day, fp)
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger(__name__).exception("the orders' inputs were not kept")
    spent["inputs"] = round(time.monotonic() - began, 1)
    save(True)
    return report


def wait_for_orders(research: Path, day: date, pause: float = 20.0, alive: float = ALIVE) -> bool:
    """2026-10-29: today's orders still being computed — wait until they are written. They keep today's decisions only at
    their end; a forward record or a board deciding today meanwhile (on the 15:16 data, which the 13:50 table did not
    have: the day's whole turnover) would record other decisions, and the orders' would then be written over them —
    records and decisions out of step. On 10-29 the orders of 3,607 accounts ran from 13:52 to after 14:30; the 15:30
    record does not wait on its own (the worker runs jobs side by side). A report not written for ``alive`` seconds is a
    run that died and is not waited for. True when it waited."""
    path = research / FOLDER / f"{day.isoformat()}.json"
    waited = False
    while True:
        try:
            age = time.time() - path.stat().st_mtime
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return waited
        if report.get("finished_at") or age > alive:
            return waited
        if not waited:
            print(f"等今天的盤後單算完（{report.get('done')}／{report.get('total')}）：它算完才寫下今天的決定", flush=True)
        waited = True
        time.sleep(pause)


def load(research: Path, day: date) -> dict[str, object] | None:
    path = research / FOLDER / f"{day.isoformat()}.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
