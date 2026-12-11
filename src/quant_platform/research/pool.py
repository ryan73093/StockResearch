"""The candidate pool: every rule ever tried, where it stands and why (研究選手池, 2026-10-03).

Built from the append-only records — the trial registry (ETF rules and stock rules), the
promotion ledger, the AI researcher's journal and the latest statistics — so the research page,
its JSON twin (for an assistant that answers questions from the website) and the weekly report
all describe the same state. Nothing here is written; the sources are.
"""

from __future__ import annotations

import functools

import json
from datetime import date
from pathlib import Path

from quant_platform.research.promotion import (
    STAGE_LABELS,
    TRACK_LABELS,
    PromotionLedger,
    drawdown_gate,
    window_gate,
)
from quant_platform.research.categories import FAMILY_ORDER, classify, uses_0050
from quant_platform.research.categories import summary as category_summary
from quant_platform.research.registry import TrialRegistry, current_basis, distinct_rules
from quant_platform.research.reports import latest_stats

BASES = {"seed": "SeedPlan", "lump_sum": "LumpSumPlan", "dca": "ContributionPlan"}
BASIS_LABELS = {
    "seed": "啟動資金 30 萬＋每月 5 日投入 1 萬，整個帳戶都能買賣、獲利再投入；對同樣的錢全部買 0050",
    "lump_sum": "一次投入 30 萬、之後不再投入；對同樣 30 萬放 0050",
    "dca": "每月 5 日投入 1 萬（沒有啟動資金）；對 0050 定期定額",
}
STATUS_ORDER = (
    "approved", "forward", "holdout_passed", "validation_passed", "holdout_failed", "validation_failed",
    "window_ok", "eliminated",
)
STATUS_LABELS = {
    "approved": "已核准", "forward": "前向模擬中", "holdout_passed": "最終驗證期通過", "validation_passed": "驗證期通過",
    "holdout_failed": "最終驗證期未通過", "validation_failed": "驗證期未通過",
    "window_ok": "開發期通過視窗、待驗證", "eliminated": "開發期淘汰",
}


def _window(metrics: dict, key: str) -> dict:
    return (metrics.get("windows") or {}).get(key) or {}


def _gate(metrics: dict) -> list[str]:
    return window_gate(metrics) + drawdown_gate(metrics)


def _activity(metrics: dict) -> dict[str, object]:
    """Fees and tax against the money put in (R3). Runs before 2026-10-03 lack ``contributed``; with
    the standard plan it is NT$10,000 for every month from the first contribution to the end."""
    contributed = metrics.get("contributed")
    plan = metrics.get("plan") or {}
    if contributed is None and metrics.get("start") and metrics.get("end") and plan.get("kind", "ContributionPlan") == "ContributionPlan":
        start, end = str(metrics["start"]), str(metrics["end"])
        months = (int(end[:4]) * 12 + int(end[5:7])) - (int(start[:4]) * 12 + int(start[5:7])) + 1
        contributed = months * float(plan.get("monthly_amount") or 10_000)
    costs = metrics.get("costs")
    share = metrics.get("cost_share")
    if share is None and costs is not None and contributed:
        share = round(costs / contributed, 6)
    return {"cost_share": share, "turnover": metrics.get("turnover"), "orders_per_month": metrics.get("orders_per_month")}


_SOURCES: dict[str, object] = {}


def _sources(research_dir: Path) -> dict[str, str]:
    """spec_hash → where the rule came from (批次名稱 or AI 研究員). 2026-10-17: rebuilt only when the trial registry
    or the AI researcher's journal changed (every batch is rebuilt to know its rules — seconds, and the batches that
    check a gate print it); the batches' printing is kept off the page server's log."""
    import contextlib
    import io

    marks = []
    for name in ("trials.jsonl", "journal.jsonl", SOURCES_LOG):
        path = Path(research_dir) / name
        marks.append((path.stat().st_mtime_ns, path.stat().st_size) if path.is_file() else None)
    key = (str(Path(research_dir).resolve()), tuple(marks))
    if _SOURCES.get("key") != key:
        with contextlib.redirect_stdout(io.StringIO()):
            _SOURCES.update(key=key, origin=_build_sources(Path(research_dir)))
    return dict(_SOURCES["origin"])


SOURCES_FILE = "pool_sources.json"      # every batch's rules, built once (_every_batch)
# 2026-10-23: the batches that search or load every price to name their rules — the blend search over 874 rules ran
# for many minutes, these four 10 s each, whenever a research folder had no snapshot yet (the page tests hung on it);
# their runs are written down in SOURCES_LOG as they start (record_sources) and the earlier ones are in the snapshot
SEARCH_BATCHES = ("blendscan", "blendroll", "blendsteady", "blendguard", "blendrecent", "blendfrontier", "blendfour", "blendsize", "next10blend", "rolesplit", "splitblend",
                  "top10blend",
                  # 2026-11-12: the four searches added since 10/29 were not here; a pool without its snapshot ran them
                  # on the real pool (tests/test_research_pool.py now finds every batch that runs a search)
                  "bear12", "bear13", "blendreach", "blendreach14",
                  # 2026-11-21: round fifteen (betablend, 11/20) was not here; the guard test above found it
                  "betablend")
SOURCES_LOG = "sources.jsonl"           # the rules each daily batch run went through, appended by the CLI


def record_sources(research_dir: Path, rules, label: str) -> None:
    """2026-10-21: a daily batch run writes down its rules' source as it starts (the pool reads it instead of
    rebuilding every batch — the blend search alone took 5 s, all batches 13.5 s after every registry change)."""
    lines = "".join(json.dumps({"spec_hash": rule.rule_hash, "source": label}, ensure_ascii=False) + "\n"
                    for rule in rules)
    if lines:
        with (Path(research_dir) / SOURCES_LOG).open("a", encoding="utf-8") as handle:
            handle.write(lines)


def _build_sources(research_dir: Path) -> dict[str, str]:
    """The snapshot of every batch's rules (built the first time, then kept), the batch runs since and the AI
    researcher's journal."""
    snapshot = research_dir / SOURCES_FILE
    if snapshot.is_file():
        origin = json.loads(snapshot.read_text(encoding="utf-8"))
    else:
        origin = _every_batch()
        partial = snapshot.with_suffix(".partial")
        partial.parent.mkdir(parents=True, exist_ok=True)       # 2026-10-21: a research folder not made yet
        partial.write_text(json.dumps(origin, ensure_ascii=False), encoding="utf-8")
        partial.replace(snapshot)
    log = research_dir / SOURCES_LOG
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            origin.setdefault(entry["spec_hash"], entry["source"])
    journal = research_dir / "journal.jsonl"
    if journal.is_file():
        for line in journal.read_text(encoding="utf-8").splitlines():
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            for item in entry.get("accepted") or []:
                if item.get("spec_hash"):
                    origin.setdefault(item["spec_hash"], f"AI 研究員 {entry.get('round_id', '')}")
    return origin


def _every_batch() -> dict[str, str]:
    """2026-10-28: built once a process (every batch rebuilt from the registry takes about a minute; the tests' fresh
    folders asked for it in every test) — a copy, since the callers add to it."""
    return dict(_every_batch_once())


@functools.lru_cache(maxsize=1)
def _every_batch_once() -> dict[str, str]:
    from quant_platform.research.batches import BATCHES
    from quant_platform.research.daily import BATCHES as DAILY_BATCHES
    from quant_platform.research.stock_rules import BATCHES as STOCK_BATCHES

    origin: dict[str, str] = {}
    for name, batch in DAILY_BATCHES.items():
        # 2026-11-22: a batch that asks again for registered rules (rerun_*: the pool's sweep is the whole pool) is no
        # rule's source — by name, not by its place in the table (a batch added after the sweep on 11/22 would have
        # had its rules named after the sweep)
        if name in SEARCH_BATCHES or name.startswith("rerun"):
            continue
        try:                                   # a batch built from the registry (t0equal) may not rebuild today
            rules = batch()
        except Exception:
            continue
        for rule in rules:
            origin.setdefault(rule.rule_hash, f"每天決策批次 {name}")
    for name, batch in STOCK_BATCHES.items():
        for rule in batch():
            origin.setdefault(rule.rule_hash, f"個股批次 {name}")
    for name, batch in BATCHES.items():
        for spec in batch():
            origin.setdefault(spec.spec_hash, f"規則批次 {name}")
    return origin


def _best_records(records: list, period: str, plan_kind: str = "ContributionPlan") -> dict[str, object]:
    """One record per rule for the period and cash flow (monthly or lump sum): the newest that has
    rolling windows, else the newest. Lump-sum runs before engine 1.2.0 had monthly windows: skipped."""
    chosen: dict[str, object] = {}
    for record in records:
        if record.kind != "candidate" or record.period != period:
            continue
        if (record.metrics.get("plan") or {}).get("kind", "ContributionPlan") != plan_kind:
            continue
        if plan_kind == "LumpSumPlan" and str(record.metrics.get("engine") or "") < "stocks-1.2.0":
            continue
        current = chosen.get(record.spec_hash)
        has_windows = bool(_window(record.metrics, "3y").get("count"))
        if current is None or has_windows >= bool(_window(current.metrics, "3y").get("count")):
            chosen[record.spec_hash] = record
    return chosen


def merge_same(rows: list[dict], limit: int | None = None) -> list[dict]:
    """2026-10-30 (使用者 10/29：結果完全一樣的變體，像 #6890、#7166、#7187): rules whose results are the same to the
    yuan — the money, the 2020-10 money and the drawdown (a market filter that never fired, a veto that never vetoed) —
    are one row: the first registered stands for them, ``same`` lists the others (their numbers and names). The rows
    keep the order their first member has in ``rows``; ``limit`` makes only the first so many (2026-11-26: the overview
    copied thousands of rows to show 40, 0.4 s on every visit)."""
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        key = (round(row.get("final_value") or 0), round(row.get("since_2020_final_value") or 0),
               round((row.get("max_drawdown") or 0) * 10_000), row.get("tier"))
        groups.setdefault(key, []).append(row)              # a dict keeps the order the groups first appeared in
    output = []
    for members in list(groups.values())[:limit]:
        members = sorted(members, key=lambda row: row.get("trial_id") or 0)
        output.append({**members[0], "same": [{"spec_hash": row["spec_hash"], "trial_id": row.get("trial_id"),
                                               "name": row.get("name")} for row in members[1:]]})
    return output


def rule_rows(research_dir: str | Path, basis: str = "seed") -> list[dict[str, object]]:
    base = Path(research_dir)
    kind = BASES[basis]
    registry = TrialRegistry(base / "trials.jsonl")
    records = registry.records()
    ledger = PromotionLedger(base / "promotions.jsonl")
    origin = _sources(base)
    dsr = {}
    for family in ("development", "stocks-development"):
        stats = latest_stats(base / "stats", family) or {}
        dsr.update({item["trial_id"]: item["dsr"]["deflated_sharpe"] for item in stats.get("candidates") or []})
    from quant_platform.research.stock_forward import StockForwardTracker

    forward_since = {item["rule_hash"]: item["since"] for item in StockForwardTracker(base).tracked()}
    etf_current, _older = current_basis(records, "development")
    etf_basis = {record.spec_hash for record in etf_current}
    development = _best_records(records, "development", kind)
    validation = _best_records(records, "validation", kind)
    holdout = _best_records(records, "holdout", kind)
    rows = []
    for spec_hash, dev in development.items():
        stock = dev.data_fingerprint.startswith("stocks:")
        if not stock and spec_hash not in etf_basis:
            continue  # ETF rules whose result is from a superseded data basis and never re-run
        dev_gate = _gate(dev.metrics)
        val = validation.get(spec_hash)
        val_gate = _gate(val.metrics) if val else None
        hold = holdout.get(spec_hash)
        hold_gate = _gate(hold.metrics) if hold else None
        stage, outcome = ledger.state(spec_hash)
        if stage == "approved":
            status = "approved"
        elif stage == "forward":
            status = "forward"
        elif dev_gate:
            status = "eliminated"          # a later-period run of an eliminated rule stays an illustration
        elif hold is not None:
            status = "holdout_passed" if not hold_gate else "holdout_failed"
        elif val is not None:
            status = "validation_passed" if not val_gate else "validation_failed"
        else:
            status = "window_ok"
        three, five = _window(dev.metrics, "3y"), _window(dev.metrics, "5y")
        rows.append({
            "spec_hash": spec_hash, "name": dev.spec_name, "family": "個股規則" if stock else "ETF 規則",
            "source": origin.get(spec_hash, "其他"), "status": status, "status_label": STATUS_LABELS[status],
            "track": TRACK_LABELS.get(ledger.track(spec_hash), "一般") if stage else None,
            "stage_label": STAGE_LABELS.get(stage, stage) if stage else None, "outcome": outcome,
            "forward_since": forward_since.get(spec_hash),
            "development": {
                "trial_id": dev.trial_id, "xirr": dev.metrics.get("xirr"), "benchmark_xirr": dev.metrics.get("benchmark_xirr"),
                "final_value": dev.metrics.get("final_value"), "benchmark_final_value": dev.metrics.get("benchmark_final_value"),
                "max_drawdown": dev.metrics.get("max_drawdown"),
                "benchmark_max_drawdown": dev.metrics.get("benchmark_max_drawdown"),
                "excess": dev.metrics.get("full_period_excess"),
                "win_3y": three.get("win_ratio"), "median_3y": three.get("median_excess"), "worst_3y": three.get("worst_excess"),
                "win_5y": five.get("win_ratio"), "median_5y": five.get("median_excess"),
                "costs": dev.metrics.get("costs"), "trades": dev.metrics.get("trades"),
                **_activity(dev.metrics),
                "dsr": dsr.get(dev.trial_id), "reasons": dev_gate, "report": dev.report_file,
            },
            "validation": None if val is None else {
                "trial_id": val.trial_id, "xirr": val.metrics.get("xirr"), "benchmark_xirr": val.metrics.get("benchmark_xirr"),
                "final_value": val.metrics.get("final_value"), "benchmark_final_value": val.metrics.get("benchmark_final_value"),
                "max_drawdown": val.metrics.get("max_drawdown"), "excess": val.metrics.get("full_period_excess"),
                "win_3y": _window(val.metrics, "3y").get("win_ratio"),
                "median_3y": _window(val.metrics, "3y").get("median_excess"),
                "worst_3y": _window(val.metrics, "3y").get("worst_excess"),
                **_activity(val.metrics),
                "reasons": val_gate, "report": val.report_file,
            },
            "holdout": None if hold is None else {
                "trial_id": hold.trial_id, "xirr": hold.metrics.get("xirr"), "excess": hold.metrics.get("full_period_excess"),
                "benchmark_xirr": hold.metrics.get("benchmark_xirr"), "final_value": hold.metrics.get("final_value"),
                "benchmark_final_value": hold.metrics.get("benchmark_final_value"),
                "win_3y": _window(hold.metrics, "3y").get("win_ratio"), "reasons": hold_gate, "report": hold.report_file,
            },
        })
    rows.sort(key=lambda row: (STATUS_ORDER.index(row["status"]), -(row["development"]["median_3y"] or -9)))
    return rows


PERIOD_LABELS = {"recent": "近期 2015-06 起・每天決策", "development": "開發期", "validation": "驗證期",
                 "holdout": "最終驗證期", "full": "全期間"}
PERIOD_ORDER = ("recent", "development", "validation", "holdout", "full")


_SPECS: dict[str, dict] = {}


def _spec_of(base: Path, report_file: str | None) -> dict:
    """A trial's rule spec from its report (reports never change once written, so kept after the first read)."""
    if not report_file:
        return {}
    if report_file not in _SPECS:
        try:
            _SPECS[report_file] = json.loads((base / "reports" / report_file).read_text(encoding="utf-8")).get("spec") or {}
        except (OSError, ValueError):
            return {}
    return _SPECS[report_file]


STOPPED_KINDS = ("paid", "govbank", "branches")    # dashboard.source_groups' kinds only FinMind's paid plan gives


def data_stopped(research_dir: str | Path, today: date | None = None) -> str | None:
    """The last day the paid tables cover when the FinMind plan has ended (None while it runs, or was never used) —
    the same reading as ``invariants.paid_check``. 集保 (holders) is not among them: read from the public data since
    2026-10-20."""
    history = Path(research_dir) / "history"
    try:
        covered = json.loads((history / "paid" / "through.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        plan = json.loads((history / "raw" / "finmind" / "plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        plan = {}
    running = plan.get("limit") and int(plan["limit"]) > 600 and str(plan.get("expires") or "") >= (today or date.today()).isoformat()
    return None if running or not covered else max(covered.values())


def stale_data(research_dir: str | Path, spec: dict, stopped: str | None) -> dict[str, object] | None:
    """2026-11-27 (docs/finmind_renewal_2026-11-13.md「這些帳戶 11/21 以後的前向紀錄不能拿來判 T0」; the plan ended
    11/21 and nothing excluded them): what a rule reads — itself, its veto, its sleeves, its models through their
    features (``dashboard.sources``) — of the tables that stopped, and the day they stop. From the session after, the
    rule decides on old values and is no longer the rule that was registered."""
    if not stopped or not spec:
        return None
    from quant_platform.research.dashboard import source_groups, sources

    kinds = sources(spec, Path(research_dir) / "models")[0] & set(STOPPED_KINDS)
    if not kinds:
        return None
    labels = {key: label for key, label, _paid, _group in source_groups()}
    return {"kinds": sorted(kinds), "labels": [labels[key] for key in STOPPED_KINDS if key in kinds], "through": stopped}


def daily_rows(research_dir: str | Path) -> list[dict[str, object]]:
    """The new design (S9-W02): every daily-decision rule's latest run on 2015-06..2026-09 with the
    owner's account, passed rules first."""
    from quant_platform.research.daily import TIER_LABELS, TIERS, tier
    from quant_platform.research.daily import gate as daily_gate
    from quant_platform.research.stock_forward import StockForwardTracker

    base = Path(research_dir)
    from quant_platform.research.registry import newest

    latest = newest(TrialRegistry(base / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent")
    origin = _sources(base) if latest else {}
    tracker = StockForwardTracker(base)
    since = {item["rule_hash"]: item["since"] for item in tracker.tracked()}
    forward = {row["rule_hash"]: row for row in tracker.summary()} if latest else {}
    # 2026-10-19 (使用者選「串接滾動前向紀錄」): a rule's grade counts the sessions it earned on the monthly lists,
    # chained (stock_forward.chain); the current account's reconciliation problems still count
    chained = tracker.chained(date.today()) if latest else {}
    judged = {key: {**value, "problems": (forward.get(key) or {}).get("problems") or []} for key, value in chained.items()}
    rows = []
    stopped = data_stopped(base) if latest else None
    for spec_hash, record in latest.items():
        metrics = record.metrics
        reasons = daily_gate(metrics)
        one, three = _window(metrics, "1y"), _window(metrics, "3y")
        grade, why = tier(metrics, judged.get(spec_hash))
        stale = stale_data(base, _spec_of(base, record.report_file), stopped)
        if stale and grade.startswith("T0") and "候選" not in grade:       # the record after the stop is not this rule's
            grade = grade.replace("T0", "T0 候選", 1)
            why = f"讀的付費資料停在 {stale['through']}，之後的前向紀錄是照舊資料決定的，不能拿來判 T0（原本：{why}）"
        rows.append({
            "tier": grade, "tier_label": TIER_LABELS[grade], "tier_reason": why,
            "spec_hash": spec_hash, "name": record.spec_name, "source": origin.get(spec_hash, "其他"),
            "trial_id": record.trial_id, "passed": not reasons, "reasons": reasons,
            # 2026-10-30 (使用者：我拿到的才叫賺；直接用兩種方式): the money every ranking and "best" reads is the money
            # counted (a gain once sold, every loss) against 0050 sold; the value with the held stocks' paper gains is
            # kept beside it. A result from before (no counted value) keeps its paper figure until it is run again
            "counted": metrics.get("counted_value") is not None,
            "final_value": metrics.get("counted_value") if metrics.get("counted_value") is not None else metrics.get("final_value"),
            "benchmark_final_value": (metrics.get("benchmark_sold_value") if metrics.get("counted_value") is not None
                                      else metrics.get("benchmark_final_value")),
            "paper_value": metrics.get("final_value"), "paper_gain": metrics.get("paper"),
            "excess": metrics.get("full_period_excess"), "since_2020_excess": metrics.get("since_2020_excess"),
            "since_2020_final_value": (metrics.get("since_2020_counted_value") if metrics.get("since_2020_counted_value")
                                       is not None else metrics.get("since_2020_final_value")),
            "since_2020_benchmark_final_value": (metrics.get("since_2020_benchmark_sold_value")
                                                 if metrics.get("since_2020_counted_value") is not None
                                                 else metrics.get("since_2020_benchmark_final_value")),
            "since_2020_paper_value": metrics.get("since_2020_final_value"),
            "win_1y": one.get("win_ratio"), "win_3y": three.get("win_ratio"), "median_3y": three.get("median_excess"),
            "max_drawdown": metrics.get("max_drawdown"), "benchmark_max_drawdown": metrics.get("benchmark_max_drawdown"),
            "xirr": metrics.get("xirr"), "benchmark_xirr": metrics.get("benchmark_xirr"),
            "cost_share": metrics.get("cost_share"), "orders_per_month": metrics.get("orders_per_month"),
            "contributed": metrics.get("contributed"), "costs": metrics.get("costs"),
            "forward_since": since.get(spec_hash), "report_file": record.report_file, "start": metrics.get("start"),
            "category": classify(_spec_of(base, record.report_file), origin.get(spec_hash, "")),
            "uses_0050": uses_0050(_spec_of(base, record.report_file)),
            "stale_data": stale,
        })
    # 2026-10-09: rules that hold 0050 are listed last and never count as candidates (categories.NO_0050)
    rows.sort(key=lambda row: (row["uses_0050"], TIERS.index(row["tier"]), -(row["excess"] if row["excess"] is not None else -9)))
    combine(rows, chained)
    return rows


FORWARD_WEIGHT = 0.7   # 2026-11-14 (使用者：回測加前向綜合評估 但前向權重較重, D-045); 0.7 is the assistant's number


def _places(values: dict[str, float]) -> dict[str, float]:
    """Each key's place among the values, 0 (lowest) to 1 (highest); equal values share the average place."""
    if len(values) < 2:
        return {key: 1.0 for key in values}
    ordered = sorted(values, key=lambda key: values[key])
    out, start = {}, 0
    while start < len(ordered):
        end = start
        while end + 1 < len(ordered) and values[ordered[end + 1]] == values[ordered[start]]:
            end += 1
        for key in ordered[start:end + 1]:
            out[key] = (start + end) / 2 / (len(ordered) - 1)
        start = end + 1
    return out


def combine(rows: list[dict], chained: dict[str, dict], weight: float = FORWARD_WEIGHT) -> list[dict]:
    """The score the "best rules" are ordered by (使用者 2026-11-14: 回測加前向綜合評估 但前向權重較重): among the
    passing 100%-stock rules and T1 (the overview's "best" tiers), ``weight`` × the place of the chained forward record + (1 − weight) × the place of the
    backtest from 2020-10 against 0050. The forward record is read by both moneys and the worse one counts (T0 needs
    both, D-045). A rule with no chained record yet has only its backtest part, so it comes after the ones that have."""
    from quant_platform.research.daily import PASSING_TIERS

    mine = [row for row in rows if row["tier"] in (*PASSING_TIERS, "T1") and not row["uses_0050"]]
    back = _places({row["spec_hash"]: row["since_2020_excess"] for row in mine if row.get("since_2020_excess") is not None})
    worse = {}
    for row in mine:
        record = chained.get(row["spec_hash"])
        if record and record.get("sessions"):
            counted = record.get("excess") or 0
            sold = record.get("sold_excess")
            worse[row["spec_hash"]] = min(counted, counted if sold is None else sold)
            row["chain"] = {"sessions": record["sessions"], "excess": counted, "sold_excess": counted if sold is None else sold}
    front = _places(worse)
    for row in mine:
        key = row["spec_hash"]
        row["combined"] = round(weight * front.get(key, 0.0) + (1 - weight) * back.get(key, 0.0), 6)
        row["combined_parts"] = {"forward": front.get(key), "backtest": back.get(key)}
    return rows


def ai_researcher_view(research_dir: str | Path, daily_rules: list[dict[str, object]]) -> dict[str, object]:
    """The AI researcher as a strategy (2026-10-09): its rules in the pool, the trials it used, what its
    forward account holds and when it next decides."""
    from quant_platform.research.agent.daily_researcher import proposals
    from quant_platform.research.stock_forward import META_AI, StockForwardTracker

    base = Path(research_dir)
    mine = {item["spec_hash"] for item in proposals(base)}
    rules = [row for row in daily_rules if row["spec_hash"] in mine]
    tracker = StockForwardTracker(base)
    decisions = tracker.meta_decisions()
    forward = next((row for row in tracker.summary() if row["rule_hash"] == META_AI["rule_hash"]), None)
    return {"rules": rules, "trials": len(mine), "decision": decisions[-1] if decisions else None,
            "forward": forward, "meta_hash": META_AI["rule_hash"]}


def plan_label(plan: dict) -> str:
    kind = plan.get("kind", "ContributionPlan")
    if kind == "SeedPlan":
        return f"啟動資金 {plan.get('initial', 0) / 10_000:,.0f} 萬＋每月 {plan.get('monthly_amount', 0):,.0f} 元"
    if kind == "LumpSumPlan":
        return f"一次投入 {plan.get('monthly_amount', 0) / 10_000:,.0f} 萬"
    return f"每月 {plan.get('monthly_amount', 10_000) or 10_000:,.0f} 元"


def basis_counts(research_dir: str | Path) -> dict[str, int]:
    """Rules with a development run per basis (the pool shows a basis only when it has results)."""
    records = TrialRegistry(Path(research_dir) / "trials.jsonl").records()
    output = {}
    for basis, kind in BASES.items():
        output[basis] = len(_best_records(records, "development", kind))
    return output


CHECK_WORDS = {"daily": "每個交易日收盤後決策", "weekly": "每週第一個交易日決策", "monthly": "每月 5 日決策（遇休市順延）",
               "revenue": "每月 10 日營收公布後決策"}
EXECUTION_WORDS = {"same": "收盤後決定、當天盤後成交（收盤價 ±0.2%）", "next": "收盤後決定、隔天收盤成交",
                   "open": "收盤後決定、隔天開盤成交", "split": "收盤後決定：賣出在隔天開盤、買進在隔天收盤"}
WEIGHT_WORDS = {"equal": "每檔金額相同", "inverse_vol": "波動小的多買（依 60 日波動度的倒數分配）",
                "inverse_risk": "依預估風險的倒數分配"}
SCALE_WORDS = {"v1": "自己的帳戶波動變大就減碼（最多減到四分之一）", "taiex_half": "加權指數跌破 200 日均線就減碼一半",
               "taiex_staged": "加權指數跌破 200 日均線減碼一半、離高點跌 20% 以上就不持股",
               "risk_half": "深度風險模型看壞大盤時減碼一半", "taiex_vol": "加權指數跌破 200 日均線時依大盤波動減碼（最多一半）",
               "taiex_trend": "加權指數跌破 200 日均線減碼一半、1 個月與 3 個月趨勢轉正就回補",
               "own_drawdown": "減碼一半之外，自己的帳戶離高點每跌 7.5% 再少四分之一",
               "own_trend": "減碼一半之外，自己的帳戶低於一年前時再減一半",
               "own_excess": "減碼一半之外，自己的帳戶一年來輸 0050 時再減一半",
               "us_hot_half": "加權指數跌破 200 日均線或美國景氣過熱（五個讀數三個在高檔）就減碼一半",
               "us_hot_quarter": "加權指數跌破 200 日均線減碼一半、美國景氣又過熱時只留四分之一",
               "smc_half": "加權指數的日線結構轉空（收盤跌破波段低點）就減碼一半，再站上波段高點才回補",
               "taiex_half5": "加權指數連續 5 個交易日收在 200 日均線下才減碼一半，收回均線上就回補",
               "taiex_half10": "加權指數連續 10 個交易日收在 200 日均線下才減碼一半，收回均線上就回補",
               "us_hot_half5": "加權指數連續 5 個交易日收在 200 日均線下、或美國景氣過熱（五個讀數三個在高檔）才減碼一半"}
FILTER_WORDS = {"taiex_200": "加權指數跌破 200 日均線就不持股", "taiex_200s": "加權指數跌破下彎的 200 日均線就不持股",
                "taiex_10m": "加權指數月底低於 10 個月均線就不持股", "taiex_12m": "加權指數月底低於 12 個月前就不持股",
                "taiex_smc": "加權指數的日線結構轉空（收盤跌破波段低點）就不持股，再站上波段高點才買回"}
RISK_VETO_WORDS = {"dl1": "不買深度風險模型看下跌機率最高的一成", "dl1x": "不買下跌機率最高的一成、持股進到最高的 5% 就賣",
                   "r3": "不買同波動群裡風險最高的一成", "meta1": "不買後設模型預期會輸 0050 的",
                   "dl1m": "大盤在 200 日均線下時賣出下跌機率最高的 5%"}


def describe_daily(spec: dict) -> list[str]:
    """2026-10-31 (使用者：你到底有沒有親自使用過系統): an every-day-decision rule (research/daily.py DailyRule) in plain
    words — what it ranks by, which stocks it may buy, when it decides, how it holds, sells and fills, and every extra
    setting it has; the rule page showed only its name."""
    from quant_platform.research.daily import FACTOR_LABELS, MODEL_FACTORS, VETO_WORDS
    from quant_platform.research.scan import SHORT

    def label(name: str) -> str:
        if name in MODEL_FACTORS:                       # 模型C：機器學習綜合分數（35 個因子含財報…）
            return f"{SHORT.get(name, name)}：{MODEL_FACTORS[name].replace('同上，', '')}"
        return str(FACTOR_LABELS.get(name, SHORT.get(name, name)))

    factors = spec.get("factors") or {}
    weighted = len({abs(weight) for weight in factors.values()}) > 1     # equal weights say nothing
    named = [label(name) + (f"（權重 {abs(weight):g}）" if weighted else "")
             + ("（反向：越低越好）" if weight < 0 else "") for name, weight in factors.items()]
    top, keep = int(spec.get("top", 20)), int(spec.get("keep", 3))
    lines = ["排名依據：" + "＋".join(named) + ("（每個因子在當天合格股票裡的百分位相加）" if len(factors) > 1 else "")]
    if spec.get("smooth"):
        lines.append(f"分數用近 {spec['smooth']} 個交易日的平均，減少每天跳動")
    pool_words = "上市＋上櫃股票" if spec.get("universe") == "all" else "上市股票"
    if spec.get("large_caps"):
        pool_words += f"裡市值前 {spec['large_caps']} 大"
    lines.append(f"可以買的股票：{pool_words}，收盤 ≥ {spec.get('min_price', 10):g} 元、近 20 日平均成交值 ≥ "
                 f"{spec.get('min_turnover', 2e7) / 1e4:,.0f} 萬元、上市滿 {spec.get('min_history', 252)} 個交易日")
    eligibility = spec.get("eligibility", "both")
    if eligibility == "entry":
        lines.append("選股條件只管買進：已經持有的股票不符合條件也不因此賣出（引擎 1.6.0 起；之前沒設最短持有的規則照樣會賣）")
    elif eligibility == "band":
        lines.append("選股條件有緩衝：持有的股票股價或成交值低於門檻的七成才因此賣出")
    lines.append(f"{CHECK_WORDS.get(spec.get('check', 'daily'), spec.get('check'))}：持有前 {top} 名，"
                 + (f"已持有的跌出前 {top * keep} 名才賣" if keep > 1 else "跌出前 {top} 名就賣"))
    if spec.get("hold") == "trend":
        lines.append("持有方式：跌出保留名次後，股價還在月線（20 日均線）上就續抱")
    elif spec.get("hold") == "structure":
        lines.append("持有方式：跌出保留名次後，日線結構還是多方就續抱，結構轉空（收盤跌破最近確認的波段低點）當天賣")
    elif spec.get("min_hold", 20):
        lines.append(f"持有方式：這個策略設定買進後至少持有 {spec.get('min_hold', 20)} 個交易日")
    else:
        lines.append("持有方式：不設最短持有，跌出保留名次就賣")
    lines.append("每檔金額：" + WEIGHT_WORDS.get(spec.get("weighting", "equal"), spec.get("weighting")))
    if spec.get("industry_cap"):
        lines.append(f"同一產業最多佔 {spec['industry_cap']:.0%} 的檔數")
    if spec.get("cluster_cap"):
        lines.append(f"走勢相近的一群最多佔 {spec['cluster_cap']:.0%} 的檔數")
    if spec.get("switching") == "cost1":
        lines.append("看成本才換股：要賣的持股，只有換成排名更前的股票扣掉一來一回的成本仍划算才換")
    if spec.get("exclude", "none") != "none":
        lines.append("否決：" + VETO_WORDS.get(spec["exclude"], "不買樂透型股票（波動最高、近月單日漲最多）" if spec["exclude"] == "v1" else spec["exclude"]))
    if spec.get("risk_veto", "none") != "none":
        lines.append("風險否決：" + RISK_VETO_WORDS.get(spec["risk_veto"], spec["risk_veto"]))
    if spec.get("news_veto", "none") == "v1":
        lines.append("新聞否決：當天有重大負面新聞的股票不買")
    if spec.get("stop_loss"):
        lines.append(f"停損：從買進後的最高價跌超過 {spec['stop_loss']:.0%} 就賣，賣出後 {spec.get('cooldown', 20)} 個交易日內不再買回")
    if spec.get("winner_hold"):
        lines.append(f"贏家續抱：漲超過 {spec['winner_hold']:.0%} 而且在月線上的持股，跌出保留名次也不賣")
    if spec.get("trim_above"):
        lines.append(f"單一持股漲到目標金額的 {spec['trim_above']:g} 倍以上就賣掉多的部分")
    if spec.get("market_filter", "none") != "none":
        lines.append("大盤濾網：" + FILTER_WORDS.get(spec["market_filter"], spec["market_filter"]))
    if spec.get("vol_scale", "none") != "none":
        lines.append("減碼：" + SCALE_WORDS.get(spec["vol_scale"], spec["vol_scale"]))
    if spec.get("account_filter", "none") == "own_200":
        lines.append("自己的帳戶跌破 200 日均線就換成 0050（舊設計）")
    if spec.get("bear_factors"):
        lines.append("大盤在 200 日均線下時改用：" + "＋".join(label(name) for name in spec["bear_factors"]) + " 排名")
    if spec.get("exit_model", "none") != "none":
        lines.append("出場：由學過的出場模型決定什麼時候賣（" + spec["exit_model"] + "）")
    lines.append("成交：" + EXECUTION_WORDS.get(spec.get("execution", "same"), spec.get("execution")))
    lines.append("帳戶：啟動資金 30 萬、每月 5 日投入 1 萬，" + ("錢進來先放著、決策日才買" if spec.get("reinvest", "decision") == "decision"
                                                       else "錢一進來就照目前比重買"))
    return lines


def describe_rule(spec: dict) -> list[str]:
    """A stock rule in plain words (ETF specs: their name and assets)."""
    from quant_platform.research.stock_rules import FACTORS

    if spec.get("kind") == "blend":                     # 2026-10-09: one account across strategy families
        from quant_platform.research.blend import one_rule_of

        one = one_rule_of(spec)
        if one:                                         # 2026-12-11 (blend.five_days): one rule on different weekdays
            weekdays = "、".join("一二三四五"[: len(spec["sleeves"])])
            return [f"帳戶分成 {len(spec['sleeves'])} 等份，每份照同一個規則操作，分別在每週{weekdays}決策（遇休市順延）；各份之間不再平衡",
                    *(line.replace(CHECK_WORDS["weekly"], "每份每週決策一次") for line in describe_daily(one))]
        lines = [f"帳戶分成 {len(spec['sleeves']) + (1 if spec.get('core') else 0)} 份，每份各自照自己的規則操作，"
                 "啟動資金與每月投入都照比例分；各份之間不再平衡"]
        from quant_platform.research.holding import named

        lines += [f"{sleeve['share']:.0%}：{named(sleeve['rule'])}" for sleeve in spec["sleeves"]]
        if spec.get("core"):
            lines.append(f"{spec['core']:.0%}：0050（錢進來就買，不賣）")
        return lines
    if "factors" in spec:                               # 2026-10-31: the new design's rules had only their name here
        return describe_daily(spec)
    if "factor" not in spec:
        return [str(spec.get("description") or spec.get("name") or "")]
    factors = [FACTORS.get(spec["factor"], spec["factor"])] + [
        f"{FACTORS.get(name, name)}（權重 {weight:g}）" for name, weight in (spec.get("extra") or {}).items()]
    lines = [
        "依「" + "＋".join(factors) + "」把合格的上市股票排名" + ("（多個因子時用百分位相加）" if spec.get("extra") else ""),
        f"持有前 {spec.get('top', 20)} 名，每檔金額相同；每{'月' if spec.get('rebalance', 'monthly') == 'monthly' else '季'} 5 日檢查換股",
    ]
    if (spec.get("buffer") or 1) > 1:
        lines.append(f"已持有的股票跌出前 {spec['top'] * spec['buffer']} 名才賣")
    if spec.get("min_hold"):
        lines.append(f"新買的股票至少放 {spec['min_hold']} 個月（不再合格仍會賣）")
    if spec.get("band"):
        lines.append(f"某檔比目標金額少 {spec['band']:.0%} 以上才加碼")
    if spec.get("min_trade"):
        lines.append(f"每筆至少 {spec['min_trade']:,.0f} 元")
    lines.append(f"合格：收盤 ≥ {spec.get('min_price', 10):g} 元、近 20 日日均成交值 ≥ {spec.get('min_turnover', 2e7) / 1e4:,.0f} 萬、"
                 f"上市滿 {spec.get('min_history', 252)} 個交易日")
    return lines


def _settings_rows(spec: dict) -> list[dict[str, str]]:
    """One every-day-decision rule's settings, every question answered — a setting the rule does not use says so
    (2026-11-22, 使用者：停損設多少？買的時候到底是用什麼樣的策略？具體上的參數是什麼？完全沒有)."""
    from quant_platform.research.costs import broker_costs
    from quant_platform.research.daily import FACTOR_LABELS, MODEL_FACTORS, RULE_FACTORS, VETO_WORDS
    from quant_platform.research.scan import SHORT

    def label(name: str) -> str:
        if name in MODEL_FACTORS:
            return f"{SHORT.get(name, name)}（{MODEL_FACTORS[name].replace('同上，', '')}）"
        return str(FACTOR_LABELS.get(name) or RULE_FACTORS.get(name) or SHORT.get(name, name))

    factors = spec.get("factors") or {}
    total = sum(abs(weight) for weight in factors.values()) or 1.0
    ranked = "；".join(f"{label(name)}{'（反向：越低越好）' if weight < 0 else ''} 佔 {abs(weight) / total:.0%}"
                      for name, weight in factors.items())
    top, keep = int(spec.get("top", 20)), int(spec.get("keep", 3))
    rows = [("買什麼（排名依據）", ranked or "—",
             "每個交易日把合格的股票各自排出百分位，照比重加起來，分數最高的排前面" if len(factors) > 1 else "合格的股票照這個分數由高到低排"),
            ("買幾檔", f"分數前 {top} 名", "還沒持有、排進前幾名的才買"),
            ("什麼時候決定", str(CHECK_WORDS.get(spec.get("check", "daily"), spec.get("check"))), "只在這些日子換股，其他日子不動"),
            ("怎麼成交", str(EXECUTION_WORDS.get(spec.get("execution", "same"), spec.get("execution"))), "")]
    weighting = spec.get("weighting", "equal")
    rows.append(("每檔買多少", {**WEIGHT_WORDS, "inverse_beta": "跟大盤連動低的多買（依連動的倒數分配）",
                             "rank": "排名越前面買越多"}.get(weighting, str(weighting)), f"{top} 檔合起來是帳戶的股票部位"))
    leave = f"跌出前 {top * keep} 名" if keep > 1 else f"跌出前 {top} 名"
    if spec.get("hold") == "trend":
        sell = f"{leave}，而且股價跌破月線（20 日均線）才賣；還在月線上就續抱"
    elif spec.get("hold") == "structure":
        sell = (f"{leave}（或買進的訊號過期），而且日線結構轉空才賣：收盤跌破最近確認的波段低點（前後各 5 根 K 棒的最低點）"
                "；結構還是多方就續抱，不設最短持有")
    elif spec.get("min_hold", 20):
        sell = f"{leave}，而且買進滿 {spec.get('min_hold', 20)} 個交易日才賣（沒滿不賣）"
    else:
        sell = f"{leave}就賣（不設最短持有）"
    if spec.get("exit_model", "none") != "none":
        sell += f"；另外由出場模型決定提早賣（{spec['exit_model']}）"
    rows.append(("什麼時候賣", sell, "賣出看的是排名，不是賺賠幾成"))
    rows.append(("停損", (f"從買進後的最高價跌超過 {spec['stop_loss']:.0%} 就賣，賣出後 {spec.get('cooldown', 20)} 個交易日內不買回"
                        if spec.get("stop_loss") else "沒有設停損"),
                 "" if spec.get("stop_loss") else "單一持股跌多少都不會因此賣出，只照上一列的條件賣"))
    profit = []
    if spec.get("winner_hold"):
        profit.append(f"漲超過 {spec['winner_hold']:.0%} 而且在月線上的持股，跌出名次也續抱")
    if spec.get("trim_above"):
        profit.append(f"單一持股漲到目標金額的 {spec['trim_above']:g} 倍以上，賣掉多出來的部分")
    rows.append(("停利", "；".join(profit) or "沒有設停利", "" if profit else "賺多少都不會因此賣出"))
    market = []
    if spec.get("market_filter", "none") != "none":
        market.append(str(FILTER_WORDS.get(spec["market_filter"], spec["market_filter"])))
    if spec.get("vol_scale", "none") != "none":
        market.append(str(SCALE_WORDS.get(spec["vol_scale"], spec["vol_scale"])))
    if spec.get("account_filter", "none") == "own_200":
        market.append("自己的帳戶跌破 200 日均線就換成 0050（舊設計）")
    if spec.get("bear_factors"):
        market.append("加權指數在 200 日均線下時改用「" + "＋".join(label(name) for name in spec["bear_factors"]) + "」排名")
    rows.append(("大盤不好時", "；".join(market) or "沒有設：大盤下跌時照常滿倉", "減碼空出來的錢放現金，不買別的"))
    vetoes = []
    if spec.get("exclude", "none") != "none":
        vetoes.append(str(VETO_WORDS.get(spec["exclude"], "不買樂透型股票（波動最高、近月單日漲最多）" if spec["exclude"] == "v1" else spec["exclude"])))
    if spec.get("risk_veto", "none") != "none":
        vetoes.append(str(RISK_VETO_WORDS.get(spec["risk_veto"], spec["risk_veto"])))
    if spec.get("news_veto", "none") == "v1":
        vetoes.append("當天有重大負面新聞的股票不買")
    rows.append(("不買的股票（否決）", "；".join(vetoes) or "沒有", "只擋新買進，已經持有的照賣出條件"))
    spread = []
    if spec.get("industry_cap"):
        spread.append(f"同一產業最多佔 {spec['industry_cap']:.0%} 的檔數")
    if spec.get("cluster_cap"):
        spread.append(f"走勢相近的一群最多佔 {spec['cluster_cap']:.0%} 的檔數")
    rows.append(("分散", "；".join(spread) or "沒有上限", ""))
    universe = "上市＋上櫃股票" if spec.get("universe") == "all" else "上市股票"
    if spec.get("large_caps"):
        universe += f"裡市值前 {spec['large_caps']} 大"
    rows.append(("可以買的股票", f"{universe}；收盤 ≥ {spec.get('min_price', 10):g} 元；近 20 日平均成交值 ≥ "
                 f"{spec.get('min_turnover', 2e7) / 1e4:,.0f} 萬元；上市滿 {spec.get('min_history', 252)} 個交易日",
                 {"entry": "這些條件只管買進，持有後不符合也不因此賣", "band": "持有的股票低於門檻的七成才因此賣"}.get(
                     spec.get("eligibility", "both"), "持有的股票不再符合也會賣")))
    if spec.get("switching") == "cost1":
        rows.append(("換股", "要賣的持股，只有換成排名更前的股票扣掉一來一回的成本仍划算才換", ""))
    if spec.get("smooth"):
        rows.append(("分數平滑", f"分數用近 {spec['smooth']} 個交易日的平均", "減少每天跳動"))
    costs = broker_costs("cathay")
    rows.append(("交易成本（回測與前向都扣）", f"手續費 {costs.fee_rate * costs.fee_discount:.4%}（每筆最低 {costs.minimum_fee} 元）、"
                 f"賣出證交稅 {dict(costs.tax_rates)['stock']:.1%}、滑價 {costs.slippage_bps / 100:.2f}%", "國泰的費率"))
    rows.append(("資金", "啟動 30 萬元、每月 5 日再投入 1 萬元；" + ("錢進來先放著，決策日才買" if spec.get("reinvest", "decision") == "decision"
                                                     else "錢一進來就照目前比重買"), "零股下單；比較基準是同樣的錢全部買 0050"))
    return [{"item": item, "value": value, "note": note} for item, value, note in rows]


def settings_sections(spec: dict) -> list[dict[str, object]]:
    """The settings tables of a rule's page: one table for a rule, one for each part of a blend. [] for the old
    designs (the page keeps their sentences)."""
    if spec.get("kind") == "blend":
        sections = [{"title": f"第 {number} 份：帳戶的 {sleeve['share']:.0%}", "rows": _settings_rows(sleeve["rule"])}
                    for number, sleeve in enumerate(spec.get("sleeves") or [], start=1)]
        if spec.get("core"):
            sections.append({"title": f"另外 {spec['core']:.0%} 買 0050", "rows": [
                {"item": "怎麼做", "value": "錢進來就買 0050，不賣", "note": ""}]})
        return sections
    return [{"title": "", "rows": _settings_rows(spec)}] if "factors" in spec else []


def settings_line(spec: dict) -> str:
    """A rule's settings in one line for the lists: what it buys, when it sells, its stop, what it does in a falling
    market. A blend: its parts' shares and what each buys."""
    from quant_platform.research.scan import SHORT

    def short(rule: dict) -> str:
        # 2026-11-22: a factor without a short name (the robots, the consensus lists) by its label before the bracket,
        # never by its code
        from quant_platform.research.daily import RULE_FACTORS

        return "＋".join(str(SHORT.get(name) or str(RULE_FACTORS.get(name, name)).split("（")[0].split("：")[0].strip() or name)
                        for name in rule.get("factors") or {})

    if spec.get("kind") == "blend":
        return "組合：" + "；".join(f"{sleeve['share']:.0%} 買 {short(sleeve['rule'])}" for sleeve in spec.get("sleeves") or []) + (
            f"；{spec['core']:.0%} 買 0050" if spec.get("core") else "") + "（各份的參數見規則頁）"
    if "factors" not in spec:
        return ""
    rows = {row["item"]: row["value"] for row in _settings_rows(spec)}
    checks = {"daily": "每天", "weekly": "每週", "monthly": "每月", "revenue": "每月營收後"}
    return (f"買：{short(spec)} 分數前 {int(spec.get('top', 20))} 名（{checks.get(spec.get('check', 'daily'), spec.get('check'))}決定）"
            f"｜賣：{rows['什麼時候賣']}｜停損：{rows['停損']}｜大盤不好時：{rows['大盤不好時']}"
            + ("" if rows["不買的股票（否決）"] == "沒有" else f"｜否決：{rows['不買的股票（否決）']}"))


def _svg(curve: dict[str, list[float]], width: int = 640, height: int = 220,
         counted: dict[str, float] | None = None, zoom: bool = False) -> dict[str, object] | None:
    """The money chart: the rule (its value, gains on paper in), 0050 with the same money and the money put in;
    ``counted`` (2026-10-30, 使用者：直接用兩種方式，一個是未實現一個是已實現): each point's money counted (a gain once
    sold, every loss), drawn when every point has it. ``zoom`` (2026-10-30, a forward account of two months: from 0 its
    lines sat in the top tenth, the gaps unseen): the height spans the lowest to the highest value only, the two
    written as "floor" and "peak" for the axis."""
    if not curve or len(curve) < 2:
        return None
    months = list(curve)
    drawn = [values[column] for values in curve.values() for column in range(3)]
    if counted and all(month in counted for month in months):
        drawn += [counted[month] for month in months]
    else:
        counted = None
    peak = max(drawn) or 1.0
    floor = min(drawn) if zoom else 0.0
    if zoom:                                              # a little room above and below the lines
        room = max((peak - floor) * 0.06, peak * 0.002)
        floor, peak = max(0.0, floor - room), peak + room
    span = (peak - floor) or 1.0
    x = {month: index * width / (len(months) - 1) for index, month in enumerate(months)}

    def y(value: float) -> str:
        return f"{height - (value - floor) / span * (height - 10):.1f}"

    def points(column: int) -> str:
        return " ".join(f"{x[month]:.1f},{y(curve[month][column])}" for month in months)

    output = {"rule": points(0), "benchmark": points(1), "put_in": points(2), "width": width, "height": height,
              "first": months[0], "last": months[-1], "peak": peak, "floor": floor}
    if counted:
        output["counted"] = " ".join(f"{x[month]:.1f},{y(counted[month])}" for month in months)
        output["counted_last"], output["value_last"] = counted[months[-1]], curve[months[-1]][0]
    return output


FLOW_WEIGHT = 0.8   # the month's contribution arrives on the 5th: invested for most of the month


def yearly_returns(curve: dict[str, list[float]]) -> dict[str, dict[str, float]]:
    """Calendar-year returns of the rule and of 0050 from the report's month-end curve [rule, 0050,
    contributed so far] (使用者 2026-10-09：每一年的績效). Each month's return nets out that month's
    contribution (Modified Dietz, the contribution weighted 0.8); the first month treats the money put in
    as there from the start; the months compound within the year. ``months`` counts the year's months."""
    output: dict[str, dict[str, float]] = {}
    previous: list[float] | None = None
    for month in sorted(curve):
        values = curve[month]
        flow = values[2] - (previous[2] if previous else 0.0)
        item = output.setdefault(month[:4], {"strategy": 1.0, "benchmark": 1.0, "months": 0})
        for column, key in ((0, "strategy"), (1, "benchmark")):
            start = previous[column] if previous else 0.0
            base = start + FLOW_WEIGHT * flow if previous else flow
            change = (values[column] - start - flow) / base if base > 0 else 0.0
            item[key] *= 1 + change
        item["months"] += 1
        previous = values
    return {year: {"strategy": round(item["strategy"] - 1, 4), "benchmark": round(item["benchmark"] - 1, 4),
                   "months": item["months"]} for year, item in output.items()}


def yearly_matrix(research_dir: str | Path, rows: list[dict[str, object]]) -> dict[str, object]:
    """Yearly returns of the given new-design rules (the overview's T0／T1 list) and of 0050."""
    base = Path(research_dir)
    table, years, benchmark = [], set(), {}
    for row in rows:
        try:
            report = json.loads((base / "reports" / str(row.get("report_file"))).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        returns = yearly_returns(report.get("curve") or {})
        if not returns:
            continue
        years.update(returns)
        if not benchmark:
            benchmark = {year: item["benchmark"] for year, item in returns.items()}
        table.append({"name": row["name"], "spec_hash": row["spec_hash"], "tier": row["tier"], "years": returns})
    ordered = sorted(years)
    months = {year: max((item["years"].get(year, {}).get("months", 0) for item in table), default=0) for year in ordered}
    return {"years": ordered, "months": months, "rows": table, "benchmark": benchmark}


_SIGNIFICANCE: dict[str, object] = {}


def significance_of(research_dir: str | Path, trial_ids: list[int]) -> dict[str, object] | None:
    """2026-11-12 (problem register P2「多重檢定分數放回策略頁」): a rule's deflated Sharpe from the latest statistics
    of the daily rules (``stats --family daily``, the weekly step) — the chance its result is more than the best of
    that many tries would give by luck — with the count of tries, the same with the searches' independent settings
    counted, the best of all the rules, how many pass the gate, and the batch's PBO. ``score`` is None when none of the
    rule's runs is in the statistics (run again since). None when there are no statistics. The file (12 MB) is read
    once per version."""
    from quant_platform.research.promotion import DSR_GATE

    folder = Path(research_dir) / "stats"
    files = sorted(folder.glob("daily-recent-*.json")) if folder.is_dir() else []
    if not files:
        return None
    path = files[-1]
    key = (str(path.resolve()), path.stat().st_mtime_ns)
    if _SIGNIFICANCE.get("key") != key:
        try:
            stats = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        rows = {}
        for item in stats.get("candidates") or []:
            effective = item.get("dsr_effective") or {}
            rows[item["trial_id"]] = (item["dsr"].get("deflated_sharpe"), item["dsr"].get("trials"),
                                      effective.get("deflated_sharpe"), effective.get("trials"))
        scores = [row[0] or 0.0 for row in rows.values()]
        stamp = path.stem.split("-")[-2]
        _SIGNIFICANCE.update(key=key, rows=rows, family={
            "best": max(scores, default=None), "passing": sum(score >= DSR_GATE for score in scores),
            "rules": len(rows), "gate": DSR_GATE, "pbo": (stats.get("pbo") or {}).get("pbo"),
            "trials": stats.get("trials"), "at": f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}"})
    rows, family = _SIGNIFICANCE["rows"], _SIGNIFICANCE["family"]
    found = next((rows[trial] for trial in sorted(trial_ids, reverse=True) if trial in rows), None)
    if found is None:
        return {**family, "score": None, "effective": None, "effective_trials": None}
    return {**family, "score": found[0], "trials": found[1] or family["trials"], "effective": found[2],
            "effective_trials": found[3]}


def split_version(records, trials: set[int]) -> dict[str, object] | None:
    """2026-12-11 (docs/research/results.md「每週規則的門檻要不要看分五份的版本」: the gate stays, the page says it): the
    newest result of the rule of one of ``trials`` as five parts deciding on different weekdays (``blend.five_days``), and
    what it fails; None when it was not run."""
    import re

    from quant_platform.research.blend import FIVE_DAYS_WORD
    from quant_platform.research.daily import PASSING_TIERS, gate, tier

    named = re.compile(re.escape(FIVE_DAYS_WORD) + r"（#(\d+)）")
    found = [record for record in records if record.kind == "candidate" and record.period == "recent"
             and (match := named.search(record.spec_name)) and int(match.group(1)) in trials]
    if not found:
        return None
    record = max(found, key=lambda item: item.trial_id)
    return {"spec_hash": record.spec_hash, "trial_id": record.trial_id, "passes": tier(record.metrics)[0] in PASSING_TIERS,
            "reasons": gate(record.metrics)}


def rule_detail(research_dir: str | Path, spec_hash: str) -> dict[str, object] | None:
    """Every backtest run of one rule (all periods and cash flows), with its report: what the website's
    rule page shows (使用者 2026-10-04：模擬回測的記錄要看得到)."""
    from quant_platform.research.stock_forward import StockForwardTracker, final_validation

    base = Path(research_dir)
    registered = TrialRegistry(base / "trials.jsonl").records()
    records = [record for record in registered if record.spec_hash == spec_hash and record.kind == "candidate"]
    if not records:
        return None
    spec: dict = {}
    runs = []
    for record in records:
        report: dict = {}
        if record.report_file:
            try:
                report = json.loads((base / "reports" / record.report_file).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                report = {}
        spec = spec or report.get("spec") or {}
        metrics = record.metrics
        strategy, benchmark = report.get("strategy") or {}, report.get("benchmark") or {}
        yearly: dict[str, float] = {}
        for month, value in (report.get("monthly_active_returns") or {}).items():
            yearly[month[:4]] = yearly.get(month[:4], 0.0) + value
        has_windows = bool(_window(metrics, "3y").get("count"))
        if record.period == "recent":
            from quant_platform.research.daily import gate as daily_gate

            reasons = daily_gate(metrics)
        else:
            reasons = _gate(metrics) if has_windows else None
        runs.append({
            "trial_id": record.trial_id, "created_at": str(record.created_at)[:16].replace("T", " "),
            "period": record.period, "period_label": PERIOD_LABELS.get(record.period, record.period),
            "plan": plan_label(metrics.get("plan") or {}), "engine": metrics.get("engine"),
            "start": metrics.get("start") or report.get("start"), "end": metrics.get("end") or report.get("end"),
            "final_value": metrics.get("final_value") or strategy.get("final_value"),
            "benchmark_final_value": metrics.get("benchmark_final_value") or benchmark.get("final_value"),
            # 2026-11-15 (介面檢查 S-2：期末是含帳面但沒標；同一個期末配不同的「比 0050」): the money counted (a gain once
            # sold, every loss) and 0050 sold that day, when this run's engine wrote them (1.6.0 on); the page shows
            # which money each row is and the multiple of 0050 on that same money
            "counted_value": metrics.get("counted_value"), "benchmark_sold_value": metrics.get("benchmark_sold_value"),
            "contributed": metrics.get("contributed") or strategy.get("contributed"),
            "xirr": metrics.get("xirr"), "benchmark_xirr": metrics.get("benchmark_xirr"),
            "max_drawdown": metrics.get("max_drawdown"), "benchmark_max_drawdown": metrics.get("benchmark_max_drawdown"),
            "excess": metrics.get("full_period_excess"), "three": _window(metrics, "3y"), "five": _window(metrics, "5y"),
            "trades": metrics.get("trades"), "costs": metrics.get("costs"), **_activity(metrics),
            "reasons": reasons, "screen": not has_windows and record.period != "recent",
            "one": _window(metrics, "1y"), "since_2020_excess": metrics.get("since_2020_excess"),
            "yearly": {year: round(value, 4) for year, value in sorted(yearly.items())},
            "returns": yearly_returns(report.get("curve") or {}),
            "chart": _svg(report.get("curve") or {}, counted={month: row[0] for month, row in
                                                              (report.get("counted_curve") or {}).items()}),
            "report_file": record.report_file,
        })
    # 2026-10-17 (使用者：每個頁面都要合邏輯): within a period the newest engine's run first, the newest first — the
    # one the pool and the grades use ("current"); older engines' runs follow for the record
    from quant_platform.research.registry import engine_order

    order = {record.trial_id: engine_order(record) for record in records}
    runs.sort(key=lambda run: run["created_at"], reverse=True)
    runs.sort(key=lambda run: (PERIOD_ORDER.index(run["period"]) if run["period"] in PERIOD_ORDER else 9,
                               tuple(-part for part in order.get(run["trial_id"], ()))))
    seen_periods: dict[str, str] = {}
    for run in runs:
        run["current"] = run["period"] not in seen_periods
        # 2026-11-15 (S-2：daily-1.6.1 一列寫「目前採用」、一列寫「舊引擎」): an earlier run on the engine in use is not
        # an old engine's run
        run["same_engine"] = not run["current"] and seen_periods.get(run["period"]) == str(run.get("engine"))
        seen_periods.setdefault(run["period"], str(run.get("engine")))
    forward = StockForwardTracker(base).summary_for(spec_hash)       # 2026-10-28: its own records only (it took ~14 s)
    return {"spec_hash": spec_hash, "name": records[-1].spec_name, "spec": spec, "description": describe_rule(spec),
            "settings": settings_sections(spec),              # 2026-11-22: every setting, the unused ones said so
            # 2026-10-14: the daily-decision rules ("daily:" data) are stock rules too (the page said ETF 規則)
            "family": "個股規則" if records[-1].data_fingerprint.startswith(("stocks:", "daily:")) else "ETF 規則",
            "source": _sources(base).get(spec_hash, "其他"), "runs": runs, "forward": forward,
            "significance": significance_of(base, [record.trial_id for record in records]),
            "split": split_version(registered, {record.trial_id for record in records}),
            "final": final_validation(base).get(spec_hash)}


def ai_rounds(research_dir: str | Path) -> list[dict[str, object]]:
    journal = Path(research_dir) / "journal.jsonl"
    if not journal.is_file():
        return []
    rounds = []
    for line in journal.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        rounds.append({
            "round_id": entry.get("round_id"), "at": str(entry.get("at") or entry.get("started_at") or "")[:16],
            "status": entry.get("status"), "hypothesis": entry.get("hypothesis"), "analysis": entry.get("analysis"),
            "accepted": [item.get("name") for item in entry.get("accepted") or []],
            "rejected": [f"{item.get('name')}：{item.get('reason')}" for item in entry.get("rejected") or []],
            "cost_usd": (entry.get("budget") or {}).get("spent_usd"),
        })
    return list(reversed(rounds))


SHARE_VIEWS = False                # 2026-10-30: the warm-up (one read-only round) computes the pool once for its views
_VIEWS: dict[tuple, dict] = {}


def pool_view(research_dir: str | Path, top: int = 20, basis: str = "seed") -> dict[str, object]:
    """What the pool page shows: counts, the lists an owner asks about, and every rule, on one basis
    (lump sum, the owner's strategy account since 2026-10-04, or the monthly plan). With SHARE_VIEWS (the pages'
    warm-up: one round, read only) the same round's views share one computation — the overview's dashboard computed
    the pool again right after the pool view (about 25 s each round, every five minutes)."""
    key = (str(Path(research_dir).resolve()), top, basis)
    if SHARE_VIEWS and key in _VIEWS:
        return _VIEWS[key]
    found = _pool_view(research_dir, top, basis)
    if SHARE_VIEWS:
        _VIEWS[key] = found
    return found


def _basis_part(rows: list[dict], top: int) -> dict[str, object]:
    """What the pool view takes from the old design's rows on one basis (the rules and what is counted from them)."""
    counts = {status: sum(1 for row in rows if row["status"] == status) for status in STATUS_ORDER}
    families = {family: sum(1 for row in rows if row["family"] == family) for family in ("ETF 規則", "個股規則")}
    ranked = [row for row in rows if row["development"]["win_3y"] is not None]
    high_win = sorted(ranked, key=lambda row: (-row["development"]["win_3y"], -(row["development"]["median_3y"] or 0)))[:top]
    both = [row for row in rows if row["validation"] and not row["development"]["reasons"] and not row["validation"]["reasons"]]
    return {"rules": rows, "counts": counts, "families": families, "total": len(rows), "high_win": high_win,
            "both_periods": both}


def pool_view_on(research_dir: str | Path, basis: str, seed_view: dict[str, object], top: int = 20) -> dict[str, object]:
    """2026-11-21 (使用者：整個 UI 非常慢; the pool's other bases took 40 s a click): the pool view on another basis from the
    seed view. Only the old design's rows depend on the basis; the new design's rows, the forward accounts' summary and
    the AI researcher are the same on every basis, and computing them again (the chained forward record over 190 MB)
    was the 40 s."""
    return {**seed_view, **_basis_part(rule_rows(research_dir, basis), top), "basis": basis,
            "basis_label": BASIS_LABELS[basis], "bases": BASIS_LABELS}


def _pool_view(research_dir: str | Path, top: int = 20, basis: str = "seed") -> dict[str, object]:
    from quant_platform.research.daily import TIERS

    rows = rule_rows(research_dir, basis)
    daily_rules = daily_rows(research_dir)
    part = _basis_part(rows, top)
    from quant_platform.research.stock_forward import StockForwardTracker

    stats = latest_stats(Path(research_dir) / "stats", "development") or {}
    stock_stats = latest_stats(Path(research_dir) / "stats", "stocks-development") or {}
    attempts = distinct_rules([record for record in TrialRegistry(Path(research_dir) / "trials.jsonl").records()
                               if record.kind == "candidate" and record.period == "development"])
    best_dsr = max((item["dsr"]["deflated_sharpe"] or 0, item["name"])
                   for item in (stats.get("candidates") or []) + (stock_stats.get("candidates") or [])
                   or [{"dsr": {"deflated_sharpe": 0}, "name": ""}])
    return {
        **part,
        "attempts": attempts, "best_dsr": best_dsr, "pbo": (stats.get("pbo") or {}).get("pbo"),
        "stock_pbo": (stock_stats.get("pbo") or {}).get("pbo"),
        "ai_rounds": ai_rounds(research_dir),
        "forward_stocks": StockForwardTracker(research_dir).summary(),
        "daily": daily_rules, "daily_passed": sum(1 for row in daily_rules if row["passed"] and not row["uses_0050"]),
        "categories": category_summary([row for row in daily_rules if not row["uses_0050"]]),
        "excluded_0050": sum(1 for row in daily_rules if row["uses_0050"]),
        "ai_researcher": ai_researcher_view(research_dir, daily_rules),
        "category_order": [family for family in FAMILY_ORDER if any(row["category"]["family"] == family for row in daily_rules)],
        "traits": sorted({trait for row in daily_rules for trait in row["category"]["traits"]}),
        "daily_tiers": {grade: sum(1 for row in daily_rules if row["tier"] == grade and not row["uses_0050"])
                        for grade in TIERS},
        "status_labels": STATUS_LABELS, "basis": basis, "basis_label": BASIS_LABELS[basis], "bases": BASIS_LABELS,
    }
