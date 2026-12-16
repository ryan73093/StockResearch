"""Reconcile net sale concentration and changes in post-cost liquidation wealth."""
import argparse
import hashlib
import json
import runpy
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from statistics import median

from quant_platform.research import blend, daily, stock_forward
from quant_platform.research.costs import broker_costs
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

study = runpy.run_path(str(Path(__file__).with_name("health-study.py")))
ROOT = study["ROOT"]


def profile(groups, expected, tolerance=.01):
    if abs(sum(groups.values()) - expected) > tolerance:
        raise ValueError("分組加總不符")
    positive = sum(max(0, v) for v in groups.values())
    loss = sum(max(0, -v) for v in groups.values())
    best = max(groups, key=groups.get) if positive else None
    worst = min(groups, key=groups.get) if loss else None
    return dict(best=best, worst=worst, positive=positive, loss=loss,
                top=groups[best] / positive if best else None,
                bottom=-groups[worst] / loss if worst else None,
                without_best=expected - groups.get(best, 0), without_worst=expected - groups.get(worst, 0),
                groups=dict(groups))


def sale_breakdown(days, industry, expected):
    market = {}
    for i, d in enumerate(days):
        earlier = days[i-1] if i else dict(benchmark_value=d["contributed"], contributed=d["contributed"])
        change = d["benchmark_value"] - earlier["benchmark_value"] - (d["contributed"] - earlier["contributed"])
        market[d["date"]] = "漲" if change > 0 else "跌" if change < 0 else "平"
    trades, _ = stock_forward.explain_trades(days, {}, 0)
    groups = defaultdict(Counter)
    for i, t in enumerate(trades):
        if t["side"] != "SELL":
            continue
        code, stamp = t["code"], t["date"]
        for category, key in dict(stock=code, industry=industry.get(code, "未分類"),
                                  trade=f"{stamp}/{code}/{i}", month=stamp[:7], market=market[stamp]).items():
            groups[category][key] += t["pnl"]
    return {k: profile(groups[k], expected) for k in ("trade", "stock", "industry", "month", "market")}


def period_breakdown(account, bench):
    if account.contributions != bench.contributions or account.counted_months.keys() != bench.counted_months.keys():
        raise ValueError("入金或月份不同")
    flows = Counter()
    for day, amount in bench.contributions:
        flows[day.isoformat()[:7]] += amount
    last = old_bench = 0
    years, months, markets = Counter(), Counter(), Counter()
    for month in sorted(account.counted_months):
        base = bench.counted_months[month][1]
        gap = account.counted_months[month][1] - base
        gain = base - old_bench - flows[month]
        years[month[:4]] += gap - last
        months[month] = gap - last
        markets["漲" if gain > 0 else "跌" if gain < 0 else "平"] += gap - last
        last, old_bench = gap, base
    total = account.sold_value - bench.sold_value
    return {k: profile(values, total) for k, values in dict(year=years, month=months, market=markets).items()}


def cash_by_symbol(data, costs, events, units, last):
    result = Counter()
    for t in events:
        side = t["side"]
        symbol = t["symbol"]
        if side in ("BUY", "SELL"):
            amount = t["shares"] * t["price"]
            result[symbol] += (amount if side == "SELL" else -amount) - t["fee"] - t["tax"]
        elif side == "DIVIDEND":
            result[symbol] += t["net"]
        elif side == "REFUND":
            result[symbol] += t["cash"]
    for symbol, count in units.items():
        amount = count * (data.last_close(symbol, last) or 0) * (1 - costs.slippage_bps / 10000)
        result[symbol] += amount - costs.fee(amount) - costs.tax(amount, "stock", "SELL")
    return result


def history(data, fp, item, costs, bench, industry):
    rule = blend.parse_spec(item["rule"])
    start, end = daily.REGIME_START, daily.RECENT_END
    if isinstance(rule, blend.BlendRule):
        if rule.core:
            raise ValueError("含基準配置")
        parts = blend.BlendAccount(data, fp, rule, costs, daily.RECENT_START, end).parts
        parts = [(s.rule, blend.scaled(stock_forward.SeedPlan(), s.share), ranks, w, p, e)
                 for s, ranks, w, p, e in parts]
    else:
        if rule.free:
            raise ValueError("自由權重需獨立重播")
        ranks = daily.daily_rankings(fp, rule, daily.RECENT_START, end)
        parts = [(rule, None, ranks, daily.daily_weights(fp, rule, ranks), daily.account_parking(data, fp, rule, costs),
                  daily.exposure_schedule(data, fp, rule, costs))]
    runs, stocks, sectors = [], Counter(), Counter()
    tolerance = .01
    for part, plan, ranks, weights, parked, exposure in parts:
        if part.universe != "twse" or part.core or parked:
            raise ValueError("非上市純個股")
        ledger, snapshots = [], {}
        run = daily.simulate_daily(data, part, costs, start, end, ranks, plan, ledger=ledger, snapshots=snapshots,
                                   weights=weights, parked=parked, exposure=exposure)
        runs.append(run)
        tolerance += .0051 * sum(t["side"] in ("DIVIDEND", "REFUND") for t in ledger)
        stocks.update(cash_by_symbol(data, costs, ledger, snapshots[run.days[-1]][1], run.days[-1]))
    account = blend.combine("concentration", runs)
    groups = period_breakdown(account, bench)
    for symbol, amount in stocks.items():
        sectors[industry.get(symbol.split(".")[0], "未分類")] += amount
    profit = account.sold_value - account.contributed
    gap = account.sold_value - bench.sold_value
    return dict(profit=profit, gap=gap, excess=gap/account.contributed,
                stock=profile(stocks, profit, tolerance), industry=profile(sectors, profit, tolerance), **groups)


def main(years, job):
    source, books = study["cohort"](ROOT)
    folder = ROOT / "history"
    industry = daily.load_industries(folder)
    payload = dict(source=source, industry_sha=hashlib.sha256((folder / daily.INDUSTRY_FILE).read_bytes()).hexdigest(),
                   engine=daily.ENGINE_VERSION, rows=[])
    if years:
        path = ROOT / "rolling" / f"{daily.RECENT_END}.json"
        raw = path.read_bytes()
        graded = {x["rule_hash"]: x for x in json.loads(raw)["graded"] if x.get("passed")}
        payload.update(start=str(daily.REGIME_START), end=str(daily.RECENT_END), grades=hashlib.sha256(raw).hexdigest())
        job.update(total=len(books), current="載入歷史資料", force=True)
        data, fp = daily.load(folder)
        fp._memo = {}
        costs = broker_costs("cathay")
        bench = daily.simulate_daily(data, None, costs, daily.REGIME_START, daily.RECENT_END)
        print("基準清算、投入", bench.sold_value, bench.contributed, flush=True)
    for i, (row, item, days) in enumerate(books, 1):
        key, number = row["rule"], row["number"]
        entry = dict(rule=key, number=number, sequence=row["sequence"])
        if years:
            try:
                result = history(data, fp, item, costs, bench, industry)
                expected = graded[key]["metrics"]["since_2020_excess"]
                entry.update(expected=expected, observed=result["excess"])
                if abs(expected - result["excess"]) > .000001:
                    entry["issue"] = "月名單超額不同"
                else:
                    entry.update(result)
            except (ValueError, KeyError) as exc:
                entry["issue"] = str(exc)[:150]
            if i == 1 or i % 20 == 0 or "issue" in entry:
                print(i, number, entry.get("issue", "相符"), flush=True)
        else:
            entry.update(net=row["net"], ahead=row["ahead"], **sale_breakdown(days, industry, row["net"]))
        payload["rows"].append(entry)
        job.update(done=i, total=len(books), current=f"#{number}")
    valid = [r for r in payload["rows"] if not r.get("issue")]
    print("核對", len(valid), "缺漏", Counter(x["issue"] for x in payload["rows"] if "issue" in x))
    for k in (("year", "month", "stock", "industry") if years else ("stock", "trade", "industry", "month")):
        ratios = [x[k]["top"] for x in valid if x[k]["top"] is not None]
        losses = [x[k]["bottom"] for x in valid if x[k]["bottom"] is not None]
        print(k, "有正貢獻", len(ratios), "最大正占比中位數", median(ratios) if ratios else None,
              "最大負占比中位數", median(losses) if losses else None,
              "扣最佳後仍正", sum(r[k]["without_best"] > 0 for r in valid),
              "扣最差後為正", sum(r[k]["without_worst"] > 0 for r in valid))
    preserve(study["DEST"], "profit-years" if years else "profit-sale", payload)
    if not valid:
        raise ValueError("無可核對帳戶")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", action="store_true")
    years = parser.parse_args().years
    with JobLog(ROOT).start("獲利集中度" + ("歷史清算" if years else "本期賣出"),
                            "scripts/health-profit.py" + (" --years" if years else "")) as job:
        main(years, job)
