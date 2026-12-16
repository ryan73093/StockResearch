"""Replay the full rolling cohort, streaming one ledger at a time."""
import gzip
import hashlib
import json
import runpy
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import median

from quant_platform.research import daily, decisions, stock_forward, stock_rules
from quant_platform.research.costs import broker_costs
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

control = runpy.run_path(str(Path(__file__).with_name("health-control.py")))
ROOT = control["ROOT"]
DEST = ROOT / "adoption/v1"


def reconcile(stats, ahead, expected, prior):
    if expected is None or round(ahead) != expected:
        raise ValueError("與月名單清算差額不同")
    comparison = stats if not prior or prior.get("liquidation") == "merged" else {**stats, **stats.get("split", {})}
    if prior and any(comparison.get(k) != prior.get(k) for k in ("actual", "samples", "missing", "total")):
        raise ValueError("與原對照不同")
    return dict(stats, ahead=ahead, repeated=bool(prior))


def summarize(rows):
    good = [r for r in rows if "gap" in r and not r.get("issue")]
    return dict(total=len(rows), valid=len(good), repeated=sum(r.get("repeated", False) for r in good),
                issues=dict(Counter(r["issue"] for r in rows if "issue" in r)),
                wins=sum(r["gap"] > 0 for r in good),
                gap=median(r["gap"] for r in good) if good else None,
                ahead=median(r["ahead"] for r in good) if good else None,
                profit=median(r["actual"] - r["contributed"] for r in good) if good else None)


def main(job):
    raw = (ROOT / "rolling" / f"{daily.RECENT_END}.json").read_bytes()
    month = json.loads(raw)
    end = date.fromisoformat(month["data_through"])
    if month["engine"] != daily.ENGINE_VERSION:
        raise ValueError("月名單引擎不符")
    grades = {g["rule_hash"]: g for g in month["graded"] if g["passed"]}
    observed = {x["rule_hash"]: x for x in month["holdout"] if x.get("money_date") == str(end)}
    tracker = stock_forward.StockForwardTracker(ROOT)
    live = {i["rule_hash"]: i for i in tracker.tracked() if not i.get("stopped") and i["rule_hash"] in grades}
    start, = {date.fromisoformat(i["since"]) for i in live.values()}
    previous = max((DEST / "evidence/controls-pairs").glob("*.json.gz"), default=None)
    prior = {}
    if previous:
        saved = json.loads(gzip.decompress(previous.read_bytes()))
        audit = DEST / "evidence/audit" / saved["source"]
        if (saved["engine"] == daily.ENGINE_VERSION and saved["seed"] == control["SEED"]
                and saved["draws"] == control["DRAWS"] and audit.is_file()
                and all(a["date"] == str(end) and a["since"] == str(start)
                        for a in json.loads(gzip.decompress(audit.read_bytes())))):
            prior = {r["rule"]: r for r in saved["rows"] if "gap" in r}
    history = ROOT / "history"
    store = decisions.DecisionStore(ROOT)
    costs = broker_costs("cathay")
    job.update(total=len(grades), current="載入當月上市個股", force=True)
    data = stock_rules.load_stock_data(history, start.year - stock_rules.WARMUP_YEARS, end.year)
    peers = control["Peers"](history, stock_rules.Panel(data), start, pairs=True)
    stamps = [str(d) for d in data.sessions if start <= d <= end]
    payload = dict(sha=hashlib.sha256(raw).hexdigest(), previous=previous.name if previous else None,
                   start=str(start), end=str(end), engine=month["engine"], anchor=str(data.sessions[peers.anchor]),
                   seed=control["SEED"], draws=control["DRAWS"], industry=peers.industry_sha, rows=[])
    results = payload["rows"]
    print(start, end, "全月候選", len(grades), "重疊", len(prior.keys() & live.keys()), flush=True)
    work = [live.get(key, dict(rule_hash=key)) for key in sorted(grades, key=lambda key: key not in prior)]
    for i, (item, days) in enumerate(tracker._accounts(work), 1):
        key = item["rule_hash"]
        g = grades[key]
        family = ("組合" if g["spec"].get("kind") == "blend" else
                  "掃描" if g["name"].startswith("掃描") else "其他")
        short = daily.short_track(g["metrics"])
        row = dict(rule=key, trial=g["trial"], family=family, short=short, since=str(start), date=str(end))
        try:
            if key not in live or not days or [d["date"] for d in days] != stamps or days[0]["since"] != str(start):
                raise ValueError("缺當月完整帳戶")
            if item.get("plan") != "seed" or item["rule"].get("universe", "twse") != "twse":
                raise ValueError("帳戶或股票池不符")
            stats = control["evaluate"]((row, item, days), data, costs, store, peers)
            sold = stock_forward.sell_all(days[-1], costs)
            if abs(sold["cash_back"] - stats["actual"]) > .01:
                raise ValueError("原帳戶清算額不同")
            before = prior.get(key)
            if before and before["contributed"] != days[-1]["contributed"]:
                before = None
            row.update(reconcile(stats, sold["ahead"], observed.get(key, {}).get("ahead_sold"), before))
            row["fingerprint"] = days[-1]["data_fingerprint"]
        except ValueError as exc:
            row["issue"] = str(exc)[:120]
        results.append(row)
        job.update(done=i, current=f"試驗 {g['trial']}，同業一對一")
        if i == 1 or i % 100 == 0 or i == len(prior):
            print(i, summarize(results), flush=True)
    for family in ("組合", "掃描", "其他", "短歷史"):
        subset = [r for r in results if ("短歷史" if r["short"] else r["family"]) == family]
        print(family, summarize(subset), flush=True)
    preserve(DEST, "controls-pool", payload)
    if not summarize(results)["valid"]:
        raise RuntimeError("無完整對照")


if __name__ == "__main__":
    with JobLog(ROOT).start("全月候選同業對照", "scripts/health-pool.py") as job:
        main(job)
