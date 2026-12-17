"""Reconcile the seven surviving designs to the current rolling month, then replay the stored picks."""
import hashlib
import json
import runpy
from datetime import date
from pathlib import Path

from threadpoolctl import threadpool_limits

from quant_platform.research import daily, decisions, stock_forward as sf, stock_rules
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog


def script(name):
    return runpy.run_path(str(Path(__file__).with_name(f"health-{name}.py")))


focus, control = script("focus"), script("control")
ROOT, DEST = focus["ROOT"], focus["DEST"]
TARGET = "e557cd93381cd26ba86958aff90f85c8f56c8e3b4fcef96f738b53cc34627754"


def cohort():
    path = ROOT/"rolling"/f"{daily.RECENT_END}.json"
    raw = path.read_bytes()
    month = json.loads(raw)
    if month["engine"] != daily.ENGINE_VERSION:
        raise ValueError("引擎不同")
    source = max((DEST/"evidence/design-review").glob("*.json.gz"))
    chosen = {r["key"]:r["number"] for r in focus["base"]["read"](source)["rows"]
              if r["tier"] in daily.PASSING_TIERS}
    if chosen.get(TARGET) != 60361:
        raise ValueError("缺指定規則")
    graded = {g["rule_hash"] for g in month["graded"] if g["passed"]}
    observed = {h["rule_hash"]:h for h in month["holdout"] if h["rule_hash"] in chosen and h["rule_hash"] in graded}
    tracker = sf.StockForwardTracker(ROOT)
    accounts = [i for i in tracker.tracked() if not i.get("stopped") and i["rule_hash"] in observed]
    if {i["rule_hash"] for i in accounts} != set(observed) or len(accounts) != len(observed):
        raise ValueError("當期帳戶缺少或重複")
    books = []
    flows = None
    for item, days in tracker._accounts(accounts):
        key = item["rule_hash"]
        obs = observed[key]
        end = month["data_through"]
        if (not days or obs["money_date"] != end or days[-1]["date"] != end or len(days) != obs["sessions"]
                or days[0]["date"] != obs["start"] or daily.DailyRule.model_validate(item["rule"]).rule_hash != key):
            raise ValueError("原帳戶版本不一致")
        sold = sf.sell_all(days[-1], tracker._costs)
        kept = sf.kept_by_day(days, tracker._costs)[end]
        if round(sold["ahead"]) != obs["ahead_sold"] or round(kept["ahead"]) != obs["ahead_kept"]:
            raise ValueError("兩種錢與正式紀錄不符")
        check = [(d["date"],d["contributed"],d["benchmark_value"]) for d in days]
        if flows is not None and flows != check:
            raise ValueError("基準或入金不同")
        flows = check
        books.append((dict(rule=key, trial=chosen[key], since=item["since"], date=end,
                           fingerprint=days[-1]["data_fingerprint"]), item, days))
    if TARGET not in observed:
        raise ValueError("本月指定規則未入選，不沿用上月成績")
    return path, tracker, books, dict(source=source.name, sha=hashlib.sha256(raw).hexdigest(),
                                      engine=month["engine"], absent=sorted(chosen[k] for k in chosen.keys()-observed))


def inputs(books):
    start, = {date.fromisoformat(r["since"]) for r, _, _ in books}
    end, = {date.fromisoformat(r["date"]) for r, _, _ in books}
    data = stock_rules.load_stock_data(ROOT/"history", start.year-stock_rules.WARMUP_YEARS, end.year)
    if [str(d) for d in data.sessions if start <= d <= end] != [d["date"] for d in books[0][2]]:
        raise ValueError("與交易日不符")
    return start, end, data


def main(job):
    path, tracker, books, result = cohort()
    start, end, data = inputs(books)
    panel = stock_rules.Panel(data)
    store = decisions.DecisionStore(ROOT)
    result.update(seed=control["SEED"], draws=control["DRAWS"], rows={})
    for mode in ("pairs", "thirds", "near"):
        peers = control["Peers"](ROOT/"history", panel, start, strict=mode=="thirds", pairs=mode=="pairs")
        for i, book in enumerate(books):
            row, item, days = book
            number = str(row["trial"])
            job.update(current=f"{mode} #{number}", done=i+len(books)*("pairs","thirds","near").index(mode),
                       total=len(books)*3, force=True)
            stats = control["evaluate"](book, data, tracker._costs, store, peers)
            entry = result["rows"].setdefault(number, {})
            entry[mode] = stats
            if "gap" in stats and "audit" not in entry:
                entry["audit"], _ = focus["audit"](path, result, tracker, item, {**row, **stats})
            print(number, mode, stats.get("gap"), stats.get("missing"), stats.get("total"), stats.get("issue"), flush=True)
        del peers
    preserve(DEST, "trend-audit", result)


if __name__ == "__main__":
    with JobLog(ROOT).start("月線續抱逐筆與三種同業對照", "scripts/health-trend.py") as job, threadpool_limits(1):
        main(job)
