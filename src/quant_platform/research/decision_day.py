"""2026-12-11 (docs/research/results.md「星期幾決策差多少」, written before the run; 使用者: 國外有沒有人在做): the weekly rules
decide on each week's first session and nobody had asked what another day would have given. Newfound Research (2013,
2019) and Zarattini & Pagani (2025) call the difference rebalance timing luck: 3.5 points a year between the best and
the worst schedule of a concentrated US momentum portfolio, and a comparison of two strategies on one schedule largely
compares luck.

``run``: weekly single rules of the longest chained record — the ones ahead of 0050 by both moneys first, the rest at
random from the others — each decided from Monday, Tuesday … Friday on (``DailyRule.check_day``), over the judged stretch
(2020-10-26 to the cutoff) and over the forward one (from 2026-09-01). Nothing is registered. ``judge``: the registered
judgement's numbers."""

from __future__ import annotations

import json
import random
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

TAIPEI = ZoneInfo("Asia/Taipei")
DAYS = (0, 1, 2, 3, 4)
SAMPLE = 600
AHEAD_MOST = 200                 # of the sample, at most this many that are ahead of 0050 by both moneys
FORWARD_START = date(2026, 9, 1)
LARGE = 0.10                     # the median rule's best day over its worst, as a share of its middle day's money
BETTER = 0.05                    # the rank correlation with the forward record gained by the five days' mean


def sample(research: Path, count: int = SAMPLE, seed: int = 20261211) -> list[tuple[str, object, dict]]:
    """(rule hash, rule, chained forward): weekly single listed-stock rules with the longest chained record whose data
    has not stopped; up to AHEAD_MOST ahead by both moneys, the rest at random from the others."""
    from quant_platform.research.daily import DailyRule
    from quant_platform.research.pool import pool_view
    from quant_platform.research.stock_forward import StockForwardTracker

    tracker = StockForwardTracker(research)
    chained = tracker.chained(datetime.now(TAIPEI).date())
    longest = max((value["sessions"] for value in chained.values()), default=0)
    stopped = {row["spec_hash"] for row in pool_view(research)["daily"] if row.get("stale_data")}
    ahead, others = [], []
    for item in tracker.tracked():
        key, spec, forward = item["rule_hash"], item.get("rule") or {}, chained.get(item["rule_hash"])
        if (item.get("kind") != "daily" or item.get("stopped") or spec.get("check") != "weekly" or spec.get("free")
                or spec.get("check_day") or spec.get("universe", "twse") != "twse" or key in stopped
                or not forward or forward["sessions"] != longest):
            continue
        both = forward["excess"] >= 0 and forward.get("sold_excess", forward["excess"]) >= 0
        (ahead if both else others).append((key, spec, forward))
    rng = random.Random(seed)
    ahead, others = (sorted(rows, key=lambda row: row[0]) for rows in (ahead, others))
    first = rng.sample(ahead, min(len(ahead), AHEAD_MOST))
    picked = first + rng.sample(others, min(len(others), count - len(first)))
    return [(key, DailyRule.model_validate(spec), forward) for key, spec, forward in sorted(picked, key=lambda row: row[0])]


def account(data, fp, rule, costs, start: date, end: date, bench) -> dict[str, float | None]:
    """The owner's cash flow from ``start`` to ``end`` in ``rule``, against ``bench`` (the same in 0050): the money with
    everything sold, and what is gained per NT$ put in by either way of counting."""
    from quant_platform.research.daily import (
        _counted_excess, _excess, account_parking, daily_rankings, daily_weights, exposure_schedule, simulate_daily,
    )

    ranks = daily_rankings(fp, rule, start, end)
    run = simulate_daily(data, rule, costs, start, end, ranks, weights=daily_weights(fp, rule, ranks),
                         parked=account_parking(data, fp, rule, costs), exposure=exposure_schedule(data, fp, rule, costs))
    sold = getattr(run, "sold_value", None)
    return {"money": float(sold if sold is not None else run.final_value), "excess": _excess(run, bench),
            "counted": _counted_excess(run, bench)}


def run(history: Path, research: Path, costs, count: int = SAMPLE, job=None) -> dict[str, object]:
    from quant_platform.research.daily import RECENT_END, REGIME_START, load, simulate_daily

    data, fp = load(history)
    last = fp.sessions[-1]
    spans = {"judged": (REGIME_START, RECENT_END), "forward": (FORWARD_START, last)}
    bench = {name: simulate_daily(data, None, costs, start, end) for name, (start, end) in spans.items()}
    rules, rows = sample(research, count), []
    folder = research / "diagnostics"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"decision-day-{datetime.now(TAIPEI):%Y%m%d-%H%M%S}.json"
    for number, (key, rule, forward) in enumerate(rules):
        if job:
            job.update(done=number, total=len(rules), current=rule.name[:40], force=True)
        row = {"rule_hash": key, "name": rule.name, "chained_excess": forward["excess"],
               "chained_sold": forward.get("sold_excess"),
               "ahead": forward["excess"] >= 0 and forward.get("sold_excess", forward["excess"]) >= 0}
        for name, (start, end) in spans.items():
            row[name] = [account(data, fp, rule.model_copy(update={"check_day": day}), costs, start, end, bench[name])
                         for day in DAYS]
        rows.append(row)
        if number % 10 == 9 or number + 1 == len(rules):           # a run stopped half way keeps what it measured
            found = {"at": datetime.now(TAIPEI).isoformat(timespec="seconds"), "until": last.isoformat(),
                     "rules": len(rules), "done": len(rows), "rows": rows}
            path.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
    return {**found, "path": str(path)} if rows else {"rules": 0, "done": 0, "rows": []}


_LATEST: dict[str, object] = {}


def latest(research: str | Path) -> dict[str, dict[str, object]]:
    """The newest finished measurement by rule, for the T0 list: on how many of the five days the rule is not behind
    0050 by both moneys from FORWARD_START on (``days_ahead``), and what it gains over 0050 per NT$ put in since
    2020-10 deciding on Monday (``monday``) and on the five days' average (``mean``). {} before the first one."""
    paths = sorted((Path(research) / "diagnostics").glob("decision-day-*.json"))
    if not paths:
        return {}
    path = paths[-1]
    key = (str(path), path.stat().st_mtime_ns)
    if _LATEST.get("key") != key:
        try:
            found = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:                       # being written
            return dict(_LATEST.get("rows") or {})
        _LATEST["rows"] = {row["rule_hash"]: {
            "days_ahead": sum(_worse(cell) >= 0 for cell in row["forward"]), "days": len(row["forward"]),
            "monday": float(row["judged"][0]["excess"]), "mean": float(np.mean([cell["excess"] for cell in row["judged"]])),
            "at": str(found.get("at") or "")[:10], "until": found.get("until")} for row in found.get("rows") or []}
        _LATEST["key"] = key
    return dict(_LATEST["rows"])


def _ranked(values) -> np.ndarray:
    import pandas as pd

    return pd.Series(np.asarray(values, dtype=float)).rank().to_numpy()


def _worse(cell: dict) -> float:
    """The worse of the two moneys against 0050, as the T0 list counts it."""
    return min(cell["excess"], cell["counted"] if cell.get("counted") is not None else cell["excess"])


def judge(found: dict) -> dict[str, object]:
    rows = found["rows"]
    if len(rows) < 20:
        return {"rules": len(rows)}
    money = np.array([[cell["money"] for cell in row["judged"]] for row in rows])
    spread = (money.max(axis=1) - money.min(axis=1)) / np.median(money, axis=1)
    past = np.array([[cell["excess"] for cell in row["judged"]] for row in rows])
    later = np.array([[_worse(cell) for cell in row["forward"]] for row in rows])
    target = _ranked(later.mean(axis=1))

    def follows(values) -> float:
        return round(float(np.corrcoef(_ranked(values), target)[0, 1]), 3)

    one, five = follows(past[:, 0]), follows(past.mean(axis=1))
    ahead = np.array([bool(row["ahead"]) for row in rows])
    days_ahead = (later >= 0).sum(axis=1)
    return {"rules": len(rows), "ahead": int(ahead.sum()),
            "spread_median": round(float(np.median(spread)), 4), "spread_p90": round(float(np.quantile(spread, 0.9)), 4),
            "large": bool(np.median(spread) >= LARGE),
            "money_by_day": [round(float(np.median(money[:, day] / np.median(money, axis=1))), 4) for day in DAYS],
            "first_day_best": round(float((money.argmax(axis=1) == 0).mean()), 3),
            "one_day_follows": one, "five_days_follow": five, "adopt_mean": bool(five - one >= BETTER),
            "ahead_days_median": float(np.median(days_ahead[ahead])) if ahead.any() else None,
            "ahead_four_or_more": int((days_ahead[ahead] >= 4).sum()), "ahead_only_one": int((days_ahead[ahead] <= 1).sum()),
            "others_days_median": float(np.median(days_ahead[~ahead])) if (~ahead).any() else None}
