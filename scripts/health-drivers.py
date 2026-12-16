"""Reconcile sale proceeds and lagged market sensitivity without changing any holdings."""
import hashlib
import json
import runpy
from collections import Counter
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from quant_platform.research import daily, stock_forward
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog
from quant_platform.research.legacy_challenger import _tax_kind

risk = runpy.run_path(str(Path(__file__).with_name("health-risk.py")))
ROOT, DEST = risk["ROOT"], risk["DEST"]


def industry(raw, since):
    names = {}
    for r in sorted(json.loads(raw)["data"], key=lambda row:row["date"]):
        if r["date"] < since and r["type"] == "twse" and r["industry_category"]:
            names[r["stock_id"]] = r["industry_category"]
    return names


def marked(day, costs):
    net = Counter()
    for h in day["holdings"]:
        if h["units"] > 0 and h["close"] > 0:
            gross = h["units"] * h["close"] * (1-costs.slippage_bps/10000)
            net[h["code"]] += gross-costs.fee(gross)-costs.tax(gross,_tax_kind(h["code"]),"SELL")
    return net


def sector_change(before, after, trades, income, sectors, expected):
    net = after.copy()
    net.subtract(before)
    for t in trades:
        if t["side"] not in ("SELL","BUY"):
            raise ValueError("未知買賣方向")
        value = t["shares"]*t["price"]*(1 if t["side"]=="SELL" else -1)
        net[t["code"]] += value-t["fee"]-t["tax"]
    result = Counter()
    for code, amount in net.items():
        result[sectors.get(code,"未分類")] += amount
    # Only the combined distribution is available. Do not assign it to a guessed stock.
    result["股利及退還"] = income
    error = expected-sum(result.values())
    if not np.isfinite(error) or abs(error) > .021:
        raise ValueError("持股、收入及現金無法核對")
    result["尾差"] = error
    return dict(result)


def moves(days, costs, sectors):
    prev = Counter()
    last = last_b = deposit = 0
    parts, returns, bench, weights = [], [], [], []
    for j, d in enumerate(days):
        sold = stock_forward.sell_all(d, costs)
        flow = d["contributed"]-deposit
        now, market = sold["cash_back"], sold["bench_back"]
        current = marked(d, costs)
        parts.append(sector_change(prev,current,d["trades_today"],d.get("income_today",0),sectors,now-last-flow))
        if j:
            returns.append((now-flow)/last-1)
            bench.append((market-flow)/last_b-1)
            weights.append(1-days[j-1]["cash"]/days[j-1]["value"])
        prev, last, last_b, deposit = current, now, market, d["contributed"]
    return dict(parts=parts, returns=returns, bench=bench, weights=weights)


def market_effect(y, x, weights, size):
    # Estimate slope on the previous month only. The test month cannot change the hedge ratio.
    if size < 2 or len(x)-size < 2:
        raise ValueError("跨月樣本不足")
    b = x[:size]-np.mean(x[:size])
    if b@b < 1e-15:
        raise ValueError("基準沒有變化")
    beta = y[:,:size]@b/(b@b)
    test, market = y[:,size:], x[size:]
    def describe(data):
        pair = np.triu_indices(len(data),1)
        return dict(corr=risk["middle"](risk["correlation"](data)[pair]),
                    volatility=float(np.median(data.std(axis=1,ddof=1))))
    return dict(beta=float(np.median(beta)), original=describe(test),
                lagged=describe(test-weights[:,size:]*market),
                residual=describe(test-beta[:,None]*market))


def attribution(rows, indices):
    sums = Counter()
    leaders = Counter()
    for r in rows:
        account = Counter()
        for j in indices:
            account.update(r["parts"][j])
        sums.update(account)
        losses = {k:v for k,v in account.items() if k not in ("尾差","股利及退還") and v<0}
        if losses:
            leaders[min(losses,key=losses.get)] += 1
    return dict(average=sum(sums.values())/len(rows), sector={k:v/len(rows) for k,v in sums.items()},
                leaders=dict(leaders))


def main(job):
    source, books = risk["study"]["cohort"](ROOT)
    books.sort(key=lambda b:b[0]["number"])
    stamps = [d["date"] for d in books[0][2]]
    raw = (ROOT/"history"/daily.INDUSTRY_FILE).read_bytes()
    sectors = industry(raw, books[0][0]["since"])
    costs = stock_forward.StockForwardTracker(ROOT)._costs
    output = dict(source=source, dates=stamps, industry=hashlib.sha256(raw).hexdigest(), rows=[], missing={})
    rows = output["rows"]
    for i,(row,_,days) in enumerate(books):
        job.update(done=i,total=len(books),current=str(row["number"]))
        try:
            account = moves(days,costs,sectors)
        except ValueError as exc:
            output["missing"][row["rule"]] = str(exc)
            continue
        rows.append(dict(number=row["number"], key=row["rule"], sequence=row["sequence"], **account))
    print("帳戶核對",len(rows),Counter(output["missing"].values()),flush=True)
    if not rows:
        raise ValueError("沒有可用帳戶")
    split = sum(d[:7] == stamps[0][:7] for d in stamps)-1
    first = {}
    for r in rows:
        first.setdefault(r["sequence"],r)
    for name, part in (("all",rows),("unique",list(first.values()))):
        b = np.asarray([r["bench"] for r in part])
        if not np.allclose(b,b[0],atol=1e-7,rtol=0):
            raise ValueError("基準不同")
        effect = market_effect(np.array([r["returns"] for r in part]),b[0],
                               np.array([r["weights"] for r in part]),split)
        print(name,len(part),effect,flush=True)
        report = dict(effect=effect)
        for label, positions in [("full",list(range(len(stamps)))),("later",list(range(split+1,len(stamps)))),
                                 *[(d,[stamps.index(d)]) for d in ("2026-11-16","2026-11-17") if d in stamps]]:
            item = report[label] = attribution(part, positions)
            print(name,label,round(item["average"],2),sorted(item["sector"].items(), key=lambda x:x[1])[:4],
                  Counter(item["leaders"]).most_common(3),flush=True)
        output[name] = report
    preserve(DEST,"drivers",output)


if __name__ == "__main__":
    with threadpool_limits(limits=1), JobLog(ROOT).start("共同風險與產業損益核對","scripts/health-drivers.py") as job:
        main(job)
