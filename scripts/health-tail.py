"""Paired path stress and terminal inventory checks, separate from adoption scores."""
import hashlib
import runpy
from collections import Counter
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from quant_platform.research import execution, stock_forward as sf
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

trend = runpy.run_path(str(Path(__file__).with_name("health-trend.py")))
ROOT, DEST = trend["ROOT"], trend["DEST"]
SEED = 20261217


def sample(returns, benchmark, block, draws=10000):
    """Sample both liquidation series on identical indices. No repeated deposits."""
    n = len(returns)
    if len(benchmark)!=n or not 0 < block <= n:
        raise ValueError("區塊長度或對照日期不符")
    starts = np.random.default_rng(SEED).integers(0, n-block+1, (draws, (n+block-1)//block))
    index = (starts[:,:,None]+np.arange(block)).reshape(draws,-1)[:,:n]
    paths = np.cumprod(1+np.asarray(returns)[index],axis=1)
    base = np.prod(1+np.asarray(benchmark)[index],axis=1)
    peaks = np.maximum.accumulate(np.maximum(1.,paths),axis=1)
    dd = (1-paths/peaks).max(axis=1)
    return dict(n=n, draws=draws, block=block, loss=float(np.mean(paths[:,-1]<1)),
                behind=float(np.mean(paths[:,-1]<base)), dd95=float(np.quantile(dd,.95)),
                gain05=float(np.quantile(paths[:,-1]-1,.05)))


def marks(day, costs, missing):
    """Keep the whole portfolio marked, but separately show proceeds excluding unavailable inventory."""
    def changed(factor, concentrated=1., unavailable=1.):
        adjusted = [dict(h, close=h["close"]*factor*(unavailable if h["code"] in missing else 1.)*
                         (concentrated if h["code"] == largest else 1.)) for h in day["holdings"]]
        result = sf.sell_all(dict(day,holdings=adjusted,benchmark_value=day["benchmark_value"]*factor),costs)
        return dict(gain=result["gain"], bench=result["bench_gain"], ahead=result["ahead"])
    largest = max(day["holdings"],key=lambda h:h["value"],default={}).get("code")
    available = [h for h in day["holdings"] if h["code"] not in missing]
    liquid = sf.sell_all(dict(day,holdings=available),costs)["cash_back"]
    return dict(largest=largest, cash_excluding_missing=liquid, missing_haircut=changed(1.,unavailable=.9),
                one=changed(.9), three=changed(.9**3), concentrated=changed(.9,concentrated=.8))


def delayed_odd(orders, auctions):
    by_date = Counter()
    for order in orders:
        by_date[order["date"],order["code"]] += order["shares"]
    rows = []
    for (stamp, code), shares in sorted(by_date.items()):
        d = date.fromisoformat(stamp)
        auction = auctions.get(d,{}).get(code)
        volume = (auction or {}).get("shares")
        state = ("missing" if not auction else "no_trade" if not volume or not auction["price"]
                 else "short" if shares>volume else "within")
        rows.append(dict(date=stamp,code=code,shares=shares,volume=volume,state=state,
                         price=auction.get("price") if auction else None))
    return rows


def prices(start, end):
    frames, files = [], {}
    for market in ("twse","tpex"):
        for year in range(int(start[:4]), int(end[:4])+1):
            p = ROOT/f"history/stocks/{market}/{year}.parquet"
            files[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
            f = pd.read_parquet(p,columns=["date","code","close","turnover"])
            f["date"] = f["date"].astype(str)
            frames.append(f[(f.date<=end)&(f.close>0)&(f.turnover>0)])
    latest = pd.concat(frames).groupby("code").date.max().to_dict()
    return latest, files


def missing_positions(day, latest):
    return {h["code"]:dict(last=latest.get(h["code"]), value=h["value"],units=h["units"])
            for h in day["holdings"] if h["units"]>0 and latest.get(h["code"])!=day["date"]}


def official(end, latest, costs):
    source, books = trend["control"]["study"]["cohort"](ROOT)
    out = {}
    for row, item, days in books:
        if days[-1]["date"] != end:
            raise ValueError("正式判定與壓力樣本日期不同")
        missing = missing_positions(days[-1],latest)
        if missing:
            out[str(row["number"])] = dict(missing=missing, marks=marks(days[-1], costs, missing))
    return dict(source=source, count=len(books), affected=out)


def main(job):
    _, tracker, books, result = trend["cohort"]()
    source = max((DEST/"evidence/trend-fills").glob("*.json.gz"))
    fills = trend["focus"]["base"]["read"](source)
    if fills["sha"] != result["sha"]:
        raise ValueError("成交對照版本不同")
    latest, files = prices(fills["start"],fills["end"])
    auctions = execution.load_auctions(ROOT/"history", date.fromisoformat(fills["start"]))
    result.update(rows={}, seed=SEED, files=files, fills=source.name)
    for row,item,days in books:
        number = str(row["trial"])
        job.update(current=number,force=True)
        record = fills["rows"][number]
        if record["fingerprint"] != row["fingerprint"] or record["rule"] != row["rule"]:
            raise ValueError("帳戶版本不同")
        missing = missing_positions(days[-1],latest)
        moves = trend["focus"]["drivers"]["moves"](days,tracker._costs,{})
        paired = [sample(moves["returns"],moves["bench"],b) for b in (1,5)]
        odd = delayed_odd(record["odd"],auctions)
        result["rows"][number] = dict(missing=missing, stress=marks(days[-1],tracker._costs,missing),
                                      sample=paired, odd=odd, rule=row["rule"])
        print(number,missing,Counter(r["state"] for r in odd),paired[-1],flush=True)
    job.update(current="檢查正式名單期末行情",force=True)
    result["official"] = official(fills["end"],latest,tracker._costs)
    print("正式帳戶",result["official"]["count"],"缺當日行情",len(result["official"]["affected"]),flush=True)
    preserve(DEST,"trend-tail",result)


if __name__ == "__main__":
    with JobLog(ROOT).start("同期重抽、尾部下跌與期末現金檢查","scripts/health-tail.py") as job, threadpool_limits(1):
        main(job)
