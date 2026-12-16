"""Audit #44937 against the matching frozen peer run, with the original recorded decisions."""
import hashlib
import runpy
from collections import Counter
from pathlib import Path
from statistics import median

import numpy as np

from quant_platform.research import daily, stock_forward as sf
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog


def script(name):
    return runpy.run_path(str(Path(__file__).with_name(f"health-{name}.py")))


drivers = script("drivers")
base = script("cross")
KEY = script("design")["KEY"]
ROOT, DEST = base["ROOT"], base["DEST"]


def stress(days, costs, pnl):
    trades = [t for d in days for t in d["trades_today"]]
    final = [h["units"]*h["close"]*(1-costs.slippage_bps/10000) for h in days[-1]["holdings"]]
    amount = sum(t["shares"]*t["price"] for t in trades) + sum(final)
    fees = sum(t["fee"] for t in trades) + sum(costs.fee(v) for v in final)
    return dict(turnover=amount, double_fee=pnl-fees,
                extra_bps={str(x): pnl-x*amount/10000 for x in (10, 30, 50)})


def reconcile(peer, days, sold):
    if (not days or peer["since"] != days[0]["since"] or peer["date"] != days[-1]["date"]
            or peer["fingerprint"] != days[-1]["data_fingerprint"]
            or abs(peer["actual"]-sold["cash_back"]) > .01
            or abs(peer["gap"]-peer["actual"]+median(peer["samples"])) > .011
            or peer["contributed"] != days[-1]["contributed"]):
        raise ValueError("同業對照版本或結算不符")


def risk(days, moves, sectors):
    hhi = []
    for d in days[:-1]:
        weights = Counter()
        for h in d["holdings"]:
            weights[sectors[h["code"]]] += h["value"]
        if sum(weights.values()) > 0:
            hhi.append(sum((v/sum(weights.values()))**2 for v in weights.values()))
    b, y = np.array(moves["bench"]), np.array(moves["returns"])
    b -= b.mean()
    curve = np.r_[1., (1+y).cumprod()]
    return dict(invested_days=len(hhi), hhi=float(np.mean(hhi)) if hhi else None,
                weight=float(np.mean(moves["weights"])), beta=float(y@b/(b@b)) if b@b > 1e-15 else None,
                drawdown=float((1-curve/np.maximum.accumulate(curve)).max()))


def audit(path, pool, tracker, item, peer):
    rule = daily.DailyRule.model_validate(item["rule"])
    if rule.rule_hash != peer["rule"] or pool["engine"] != daily.ENGINE_VERSION:
        raise ValueError("規則或引擎已變更")
    _, ledger = next(iter(tracker._accounts([item])))
    days = [d for d in ledger if d["date"] <= peer["date"]]
    costs = tracker._costs
    sold = sf.sell_all(days[-1], costs)
    reconcile(peer, days, sold)
    kept = sf.kept_by_day(days, costs)[peer["date"]]
    income = sum(d.get("income_today", 0) for d in days)
    sales = kept["gain"] - kept["held_loss"] - income
    raw = (ROOT / "history" / daily.INDUSTRY_FILE).read_bytes()
    sectors = drivers["industry"](raw, peer["since"])
    profile = script("profit")["sale_breakdown"](days, sectors, sales)
    parts = Counter()
    moves = drivers["moves"](days, costs, sectors)
    for day in moves["parts"]:
        parts.update(day)
    if abs(sum(parts.values())-sold["gain"]) > .01 or abs(kept["gain"]+kept["paper"]-sold["gain"]) > .01:
        raise ValueError("清算差額不符")
    samples = peer["samples"]
    report = dict(source=path.name, rule=rule.rule_hash, sector_sha=hashlib.sha256(raw).hexdigest(),
                  risk=risk(days, moves, sectors), number=peer["trial"],
                  start=peer["since"], end=peer["date"], days=len(days), late=sum(bool(d["late"]) for d in days),
                  top=rule.top, industry_cap=rule.industry_cap, sales=sales, income=income, kept=kept, sold=sold,
                  stress=stress(days, costs, sold["gain"]), sectors=dict(parts), draws=len(samples),
                  beat=sum(x < peer["actual"] for x in samples), gap=peer["gap"], retained=peer["missing"],
                  slots=peer["total"], fills=len(profile["trade"]["groups"]),
                  without_trade=profile["trade"]["without_best"], without_stock=profile["stock"]["without_best"])
    print(report, flush=True)
    return dict(report, profile=profile), [(d["date"], d["contributed"], d["benchmark_value"]) for d in days]


def main():
    path = max((DEST / "evidence/controls-pool").glob("*.json.gz"))
    pool = base["read"](path)
    tracker = sf.StockForwardTracker(ROOT)
    accounts = {i["rule_hash"]: i for i in tracker.tracked() if i["since"] == pool["start"]}
    original = daily.DailyRule.model_validate(accounts[KEY]["rule"])
    twin = original.model_copy(update={"vol_scale":"none"}).rule_hash
    peers = {p["rule"]: p for p in pool["rows"]}
    report, flows = audit(path, pool, tracker, accounts[KEY], peers[KEY])
    if twin in accounts and "gap" in peers.get(twin, {}):
        other, compare = audit(path, pool, tracker, accounts[twin], peers[twin])
        if flows != compare:
            raise ValueError("不減碼版日期、入金或基準不一致")
        report["no_guard"] = other
    preserve(DEST, "focus", report)


if __name__ == "__main__":
    with JobLog(ROOT).start("第 44937 號逐筆損益與同業對照", "scripts/health-focus.py"):
        main()
