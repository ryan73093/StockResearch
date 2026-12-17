"""Isolated counterfactuals on saved decisions. No edits to the tracker or the engine."""
import hashlib
import runpy
from dataclasses import replace
from datetime import date
from pathlib import Path

from quant_platform.research import daily, decisions, stock_forward as sf, stock_rules
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

trend = runpy.run_path(str(Path(__file__).with_name("health-trend.py")))
ROOT, DEST = trend["ROOT"], trend["DEST"]
# Delay in sessions, fraction of the normal turnover cap, scale of all contributions, extra bps.
CASES = {"base":(0,1,1,0), "lag1":(1,1,1,0), "lag2":(2,1,1,0), "thin":(0,.1,1,0),
         "dry":(0,.01,1,0), "size":(0,1,10,0), "slip":(0,1,1,30), "joint":(2,.01,10,30)}


def shift(mapping, sessions, lag):
    if lag < 0:
        raise ValueError("不可提前")
    return {sessions[i+lag]:mapping[d] for i,d in enumerate(sessions) if d in mapping and i+lag < len(sessions)}


def capacity_data(data, symbols, sessions, fraction):
    if not 0 < fraction <= 1:
        raise ValueError("容量比例錯誤")
    volume = data.traded_value.copy()
    for code in symbols:
        # The engine treats zero turnover as unbounded. With no usable volume, allow no whole share.
        available = volume.get(code, {})
        volume[code] = {d:max(1e-12, (available.get(d) or 0)*fraction) for d in sessions}
    return replace(data, traded_value=volume)


def run_case(data, rule, costs, plan, start, end, ranks, weights, exposure, benchmark):
    daily_log, snapshots = [], {}
    result = daily.simulate_daily(data, rule, costs, start, end, ranks, plan, ledger=daily_log,
                                  snapshots=snapshots, weights=weights or None, exposure=exposure or None)
    if result.contributions != benchmark.contributions:
        raise ValueError("基準現金流不同")
    trades = [t for t in daily_log if t["side"] in ("BUY","SELL")]
    cash, units = snapshots[end]
    sold = trend["control"]["merged_cash"](data, costs, end, [(cash,units)])
    unsafe = []
    for code,n in units.items():
        close = data.last_close(code,end) or 0
        limit = daily.participation(rule)*(data.traded_value.get(code,{}).get(end) or 0)
        if n > 0 and (not close or n*close > limit):
            unsafe.append(code)
    deposits = sum(v for d,v in result.contributions)
    # The archived forward account calculates benchmark proceeds from the rounded account value.
    bench = sf.sell_all(dict(cash=0, holdings=[], benchmark_value=round(benchmark.values[-1],2),
                             contributed=deposits), costs)["bench_back"]
    out = dict(gain=sold-deposits, kept=result.counted_value-deposits, ahead=sold-bench,
               benchmark=bench-deposits, engine_benchmark=benchmark.sold_value-deposits,
               contributed=deposits, trades=len(trades),
               blocked=sum(t["side"]=="BLOCKED" for t in daily_log), exit_over_capacity=unsafe)
    return out, result, trades


def verify(days, result, trades, out, costs):
    expected = [(d["date"],t["code"],t["side"],t["shares"],t["price"],t["fee"],t["tax"])
                for d in days for t in d["trades_today"]]
    actual = [(str(t["day"]), t["symbol"].split(".")[0], t["side"], round(t["shares"],6),
               t["price"],t["fee"],t["tax"]) for t in trades]
    sold = sf.sell_all(days[-1],costs)
    if (actual != expected or [str(d) for d in result.days] != [d["date"] for d in days]
            or any(abs(v-d["value"]) > .011 for v,d in zip(result.values,days,strict=True))
            or abs(sold["gain"]-out["gain"]) > .011 or abs(sold["ahead"]-out["ahead"]) > .021
            or abs(sf.kept_by_day(days,costs)[days[-1]["date"]]["gain"]-out["kept"]) > .021):
        raise ValueError(f"原始重播與帳本不一致：成交相符 {expected==actual}，清算 {sold}，"
                         f"計分 {sf.kept_by_day(days,costs)[days[-1]['date']]}，重播 {out}")


def main(job):
    _, tracker, books, payload = trend["cohort"]()
    start, end, data = trend["inputs"](books)
    store = decisions.DecisionStore(ROOT)
    sessions = [d for d in data.sessions if start <= d <= end]
    payload.update(cases=CASES, rows={}, start=str(start), end=str(end))
    for i,(row,item,days) in enumerate(books):
        rule = daily.DailyRule.model_validate(item["rule"])
        if item.get("plan") != "seed" or rule.core or rule.execution != "split":
            raise ValueError("預期開盤賣、收盤買的個股帳戶")
        job.update(current=f"試驗 {row['trial']}", done=i,total=len(books),force=True)
        key = decisions.key(row["rule"], start)
        fixed, sizing = store.fixed(key), store.sized(key)
        if (not fixed or not sizing or fixed["through"] < end or sizing["through"] < str(end)
                or sizing.get("parked")):
            raise ValueError("決策不完整")
        ranks = fixed["days"]
        weights, exposure = [{date.fromisoformat(k):v for k,v in sizing[name].items()}
                             for name in ("weights","exposure")]
        codes = {s for d in sessions for s in ranks.get(d, [])}
        digest = hashlib.sha256()
        for s in sorted(codes):
            for d in sessions:
                digest.update(str((s,d,data.traded_value.get(s,{}).get(d),data.closes.get(s,{}).get(d),
                                   data.opens.get(s,{}).get(d))).encode())
        markets = {1:data, **{v:capacity_data(data,codes,sessions,v) for v in (.1,.01)}}
        base = sf.plan_of(item,data.sessions)
        outcomes = {}
        for name,(lag,cap,scale,extra) in CASES.items():
            plan = stock_rules.SeedPlan(base.initial*scale,base.monthly_amount*scale,base.day_of_month,data.sessions)
            costs = replace(tracker._costs, slippage_bps=tracker._costs.slippage_bps+extra)
            benchmark = daily.simulate_daily(data,None,costs,start,end,plan=plan)
            delayed = [shift(v,sessions,lag) for v in (ranks,weights,exposure)]
            out, result, trades = run_case(markets[cap],rule,costs,plan,start,end,*delayed,benchmark)
            if name == "base":
                verify(days,result,trades,out,costs)
            out["expired"] = sum(d in ranks for d in sessions)-len(delayed[0])
            outcomes[name] = out
        timing = trend["control"]["study"]["timing"]([({**row,"number":row["trial"]},item,days)],{})
        payload["rows"][str(row["trial"])] = dict(**row, outcomes=outcomes, market_sha=digest.hexdigest(),
                                                   odd=timing, scale=base.as_dict())
        print(row["trial"], "零股",len(timing),"有一般分K",sum(t["regular_proxy"] is not None for t in timing),
              {k:round(v["gain"]) for k,v in outcomes.items()},flush=True)
    preserve(DEST,"trend-fills",payload)


if __name__ == "__main__":
    with JobLog(ROOT).start("留存決策延遲、成交容量與資金壓力", "scripts/health-fills.py") as job:
        main(job)
