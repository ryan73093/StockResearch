"""Read-only study of execution constraints, except for the standard TWSE raw cache."""
import hashlib
import json
import pickle
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import pandas as pd

from quant_platform.dashboard import warm
from quant_platform.research import approvals, model, model_deep2, numbers, progress, rolling, stock_forward
from quant_platform.research.adoption import FIXED
from quant_platform.research.costs import order_fee
from quant_platform.research.evidence import preserve
from quant_platform.research.execution import judge
from quant_platform.research.history.odd_lot import parse_odd_lot
from quant_platform.research.history.official import OfficialHistoryClient


def compare(days):
    # Closing marks only, not the score used for adoption. Previous exposure avoids using future weights.
    stock = matched = benchmark = 1.0
    before = None
    for d in days:
        previous = before or dict(value=d["contributed"], cash=d["contributed"],
                                  benchmark_value=d["contributed"], contributed=0)
        flow = d["contributed"] - previous["contributed"] if before else 0
        change = (d["benchmark_value"] - flow) / previous["benchmark_value"] - 1
        benchmark *= 1 + change
        stock *= (d["value"] - flow) / previous["value"]
        matched *= 1 + (1 - previous["cash"] / previous["value"]) * change
        before = d
    return [round(100 * v, 3) for v in (stock - 1, benchmark - 1, matched - 1, matched - benchmark, stock - matched)]


def execution_mode(item):
    rule = item["rule"]
    if item.get("kind") == "blend":
        modes = {s["rule"].get("execution", "same") for s in rule["sleeves"]}
        return modes.pop() if len(modes) == 1 else "mixed"
    return rule.get("execution", "same")


def price_gap(trade, day, mode, info, demand, costs):
    """Change only the odd part of the fill. No counterfactual reinvestment."""
    odd = round(trade["shares"]) % 1000
    price = trade["price"]
    side = trade["side"]
    row = dict(odd=odd, amount=round(odd * price, 2), net=None)
    if not odd:
        return dict(row, reason="整張")
    if mode != "same":
        return dict(row, reason="時段不同")
    if info is None:
        return dict(row, reason="行情不齊")
    outcome = info["outcome"]
    row.update(limit=info["limit"], auction=info["price"], volume=info["auction_shares"], demand=demand)
    if outcome != "filled":
        return dict(row, reason={"no_trade": "無成交", "not_filled": "超出限價", "at_limit": "剛好限價"}[outcome])
    if demand > info["auction_shares"]:
        return dict(row, reason="同向合計量不足")
    other = info["price"]
    gross = (other - price) * odd * (1 if side == "SELL" else -1)
    fee = order_fee(costs, odd, other, day) - order_fee(costs, odd, price, day)
    tax = costs.tax((trade["shares"] - odd) * price + odd * other, "stock", side) - costs.tax(
        trade["shares"] * price, "stock", side)
    row.update(reason="可比", gross=round(gross, 2), fee_change=fee, tax_change=tax,
               net=round(gross - fee - tax, 2))
    return row


def breakdown(sales, made):
    stocks, months = defaultdict(float), defaultdict(float)
    for sale in sales:
        stocks[sale["code"]] += sale["pnl"]
        months[sale["date"][:7]] += sale["pnl"]
    if any(abs(sum(group.values()) - made) > 0.01 for group in (stocks, months)):
        raise ValueError("賣出損益拆分加總不符")
    return dict(stocks=dict(stocks), months=dict(months))


def sequence(days):
    fields = ("code", "side", "shares", "price", "fee", "tax")
    ledger = [(d["date"], [tuple(t[k] for k in fields) for t in d["trades_today"]]) for d in days]
    return hashlib.sha256(json.dumps(ledger).encode()).hexdigest()


def missing_deep(root, factors, cutoff):
    missing = {}
    for factor in sorted(factors):
        spec = model.MODELS.get(factor)
        if not spec or spec["label"] != "deep2" or spec["version"] in model_deep2.MONTHLY:
            continue
        version = spec["version"]
        folder = root / "models" / version / "monthly"
        files = [f"{cutoff}-{seed}.pt" for seed in model_deep2.seeds_of(version)] + [f"{cutoff}.npz"]
        absent = [name for name in files if not (folder / name).is_file()]
        if absent:
            missing[version] = absent
    return missing


def audit_all(root, tracker, tracked):
    """Only use one complete set of the local dashboard views. Recompute sales from the ledger."""
    versions = [p for p in (root / warm.FOLDER).iterdir() if (p / "adoption.pkl").is_file()]
    if not versions:
        raise ValueError("沒有第一版判定，先核對看板")
    folder = max(versions, key=lambda p: (p / "adoption.pkl").stat().st_mtime_ns)

    def read(name):
        with (folder / f"{name}.pkl").open("rb") as f:
            return pickle.load(f)

    summary = {x["rule_hash"]: x for x in read("forward") if not x.get("stopped")}
    listed = progress.t0_list(read("chained"), read("pool-seed")["daily"], summary, numbers.first_dates(root))
    keys = [x["spec_hash"] for x in listed["rows"] if approvals.is_t0(x)]
    if listed["end"] != read("adoption").get("end") or len(keys) != listed["t0"]:
        raise ValueError("日期或清單不齊，不能交叉比較")
    ids = numbers.numbers(root)
    counts = Counter()
    rows = []
    accounts = {}
    groups = defaultdict(list)
    cutoff = rolling.cutoff_for(date.fromisoformat(listed["end"]))
    missing = Counter()
    for item, days in tracker._accounts([{"rule_hash": key} for key in keys]):
        key = item["rule_hash"]
        row = summary[key]
        if (not days or days[-1]["date"] != listed["end"] or len(days) != row["sessions"]
                or days[-1]["data_fingerprint"] != row["fingerprint"]):
            raise ValueError(f"#{ids[key]} 的帳戶與名單不一致")
        trades, _ = stock_forward.explain_trades(days, {}, 0)
        sales = [t for t in trades if t["side"] == "SELL"]
        made = sum(t["shares"] * t["price"] - t["fee"] - t["tax"] - t["cost"] for t in sales)
        kept = stock_forward.kept_by_day(days, tracker._costs)[listed["end"]]
        gap = compare(days)[-1]
        accounts[key] = days
        digest = sequence(days)
        groups[digest].append(ids[key])
        absent = missing_deep(root, tracker.uses(tracked[key]), cutoff)
        missing.update(absent.keys())
        counts["缺月重訓深度模型"] += bool(absent)
        counts["帳戶"] += 1
        counts["賣出筆數"] += len(sales)
        counts["賣出不符"] += abs(made - row["realized"]) > 0.01
        counts["計分不符"] += abs(kept["gain"] - row["kept"]["gain"]) > 0.01
        counts["計分領先或相同"] += kept["ahead"] >= 0
        counts["費稅加倍仍不輸"] += kept["ahead"] >= row["costs"]
        counts["同曝險領先"] += gap > 0
        counts["同曝險領先且賣出賺錢"] += gap > 0 and made > 0
        rows.append(dict(number=ids[key], rule=key, date=listed["end"], since=row["since"],
                         fingerprint=row["fingerprint"], sales=len(sales), net=made, score=kept["gain"],
                         gap=gap, ahead=kept["ahead"], costs=row["costs"], late=row["late"],
                         breakdown=breakdown(sales, made), sequence=digest, missing_deep=absent, cutoff=str(cutoff)))
    print("交易序列", len(groups), "最大同組戶數", max(map(len, groups.values()), default=0),
          "缺月重訓深度模型分項", dict(missing), flush=True)
    print(listed["end"], folder.name, dict(counts), flush=True)
    if counts["賣出不符"] or counts["計分不符"]:
        raise ValueError("當期帳戶有差異")
    preserve(root / "adoption" / "v1", "audit", rows)
    return accounts


def audit_prices(root, accounts, tracked, costs, executions=None, source=None):
    history = root / "history"
    client = OfficialHistoryClient(history / "raw", retries=1)
    tables, frames = {}, {}
    ids = numbers.numbers(root)
    totals = Counter()
    reports = []
    for key, days in accounts.items():
        mode = execution_mode(tracked[key])
        modes = (executions or {}).get(key)
        if modes is not None and len(modes) != sum(len(d["trades_today"]) for d in days):
            raise ValueError("逐筆時段與帳戶長度不同")
        lines = []
        for d in days:
            day = date.fromisoformat(d["date"])
            trades = d["trades_today"]
            demand = Counter()
            timing = modes[len(lines):len(lines) + len(trades)] if modes is not None else [mode] * len(trades)
            for trade, at in zip(trades, timing, strict=True):
                if at == "same":
                    demand[trade["code"], trade["side"]] += round(trade["shares"]) % 1000
            for trade, at in zip(trades, timing, strict=True):
                code, side = trade["code"], trade["side"]
                info = None
                if at == "same" and round(trade["shares"]) % 1000:
                    if day not in tables:
                        tables[day] = {}
                        try:
                            answer = client.twse_odd_lot_day(day)
                            if isinstance(answer, dict) and answer.get("date") == day.strftime("%Y%m%d"):
                                tables[day] = parse_odd_lot(answer, None)
                        except (RuntimeError, OSError, ValueError) as exc:
                            print(day, "缺盤後行情", type(exc).__name__, flush=True)
                    if day.year not in frames:
                        frame = pd.read_parquet(history / "stocks" / "twse" / f"{day.year}.parquet",
                                                columns=["date", "code", "close"]).sort_values(["code", "date"])
                        frame["previous"] = frame.groupby("code").close.shift()
                        frames[day.year] = frame.set_index(["date", "code"])
                    frame = frames[day.year]
                    if code in tables[day] and (day, code) in frame.index:
                        quote = frame.loc[(day, code)]
                        if pd.notna(quote.previous) and pd.notna(quote.close):
                            info = judge(side, trade["shares"], float(quote.close), float(quote.previous), tables[day][code])
                result = price_gap(trade, day, at, info, demand[code, side], costs)
                lines.append(dict(date=d["date"], fingerprint=d["data_fingerprint"], execution=at, trade=trade, **result))
        counts = Counter(x["reason"] for x in lines)
        totals.update(counts)
        amounts = defaultdict(float)
        for x in lines:
            amounts[x["reason"]] += x["amount"]
        net = round(sum(x["net"] for x in lines if x["net"] is not None), 2) if counts["可比"] else None
        if len(lines) != days[-1]["trades_total"]:
            raise ValueError(f"#{ids[key]} 逐筆數量不符")
        reports.append(dict(number=ids[key], rule=key, end=days[-1]["date"], mode=mode, counts=counts, source=source,
                            amounts={k: round(v, 2) for k, v in amounts.items()}, net=net, lines=lines))
        if ids[key] in FIXED:
            print(ids[key], mode, dict(counts), "可比部分扣費稅價差", net, flush=True)
    preserve(root / "adoption" / "v1", "price-gap-replay" if executions else "price-gap", reports)
    print("全名單逐筆", len(reports), dict(totals), flush=True)


def main():
    root = Path("instance/research")
    tracker = stock_forward.StockForwardTracker(root)
    tracked = {i["rule_hash"]: i for i in tracker.tracked()}
    accounts = audit_all(root, tracker, tracked)
    audit_prices(root, accounts, tracked, tracker._costs)
    history = root / "history"
    client = OfficialHistoryClient(history / "raw", retries=1)
    tables = {}
    blocked = False
    for number in FIXED:
        key = numbers.spec_of(root, number)
        days = tracker.records_of(key)
        if not days or key not in tracked:
            print(number, "不在本期帳戶", flush=True)
            continue
        mode = tracked[key]["rule"]["execution"]
        print(number, days[0]["date"], days[-1]["date"], days[-1]["data_fingerprint"], mode,
              "市值%、0050%、同曝險%、減碼差點、其餘差點", compare(days), flush=True)
        counts = Counter()
        capacity = Counter()
        for d in days:
            day = date.fromisoformat(d["date"])
            for t in d["trades_today"]:
                counts["全部"] += 1
                odd = round(t["shares"]) % 1000
                if not odd:
                    continue
                counts["有零股"] += 1
                if mode != "same":
                    counts["開收盤零股待另外核對"] += 1
                if day not in tables:
                    tables[day] = {}
                    if not blocked:
                        try:
                            answer = client.twse_odd_lot_day(day)
                            if isinstance(answer, dict) and answer.get("date") == day.strftime("%Y%m%d"):
                                tables[day] = parse_odd_lot(answer, None)
                        except (RuntimeError, OSError, ValueError) as exc:
                            print("交易所資料未取得", type(exc).__name__, flush=True)
                            blocked = True
                code = t["code"]
                if code not in tables[day]:
                    counts["缺當日該股行情"] += 1
                    continue
                if day.year not in tables:
                    frame = pd.read_parquet(history / "stocks" / "twse" / f"{day.year}.parquet",
                                            columns=["date", "code", "close"])
                    frame = frame.sort_values(["code", "date"])
                    frame["previous"] = frame.groupby("code").close.shift()
                    tables[day.year] = frame.set_index(["date", "code"])
                frame = tables[day.year]
                if (day, code) not in frame.index:
                    counts["缺收盤"] += 1
                    continue
                quote = frame.loc[(day, code)]
                if pd.isna(quote.previous):
                    counts["缺前收"] += 1
                    continue
                info = judge(t["side"], odd, quote.close, quote.previous, tables[day][code])
                labels = {"no_trade": "無成交", "at_limit": "剛好限價", "not_filled": "超出限價", "filled": "限價內"}
                counts[labels[info["outcome"]]] += 1
                if odd > info["auction_shares"]:
                    counts["委託超過成交量"] += 1
                for multiple in (1, 2, 5):
                    lots, remainder = divmod(round(t["shares"]) * multiple, 1000)
                    if lots:
                        capacity[f"{multiple}倍另有整張"] += 1
                    if remainder and info["outcome"] == "filled" and remainder <= info["auction_shares"]:
                        capacity[f"{multiple}倍零股在限價內且量足"] += 1
        print(number, "同日盤後對照", dict(counts), dict(capacity), flush=True)


if __name__ == "__main__":
    main()
