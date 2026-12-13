"""Read-only study of execution constraints, except for the standard TWSE raw cache."""
import json
import pickle
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd

from quant_platform.dashboard import warm
from quant_platform.research import approvals, numbers, progress, stock_forward
from quant_platform.research.adoption import FIXED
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


def audit_all(root, tracker):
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
    for item, days in tracker._accounts([{"rule_hash": key} for key in keys]):
        key = item["rule_hash"]
        row = summary[key]
        if not days or days[-1]["date"] != listed["end"] or len(days) != row["sessions"]:
            raise ValueError(f"#{ids[key]} 的帳戶與名單不一致")
        trades, _ = stock_forward.explain_trades(days, {}, 0)
        sales = [t for t in trades if t["side"] == "SELL"]
        made = sum(t["shares"] * t["price"] - t["fee"] - t["tax"] - t["cost"] for t in sales)
        kept = stock_forward.kept_by_day(days, tracker._costs)[listed["end"]]
        gap = compare(days)[-1]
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
                         gap=gap, ahead=kept["ahead"], costs=row["costs"], late=row["late"]))
    preserve(root / "adoption" / "v1", "audit", rows)
    print(listed["end"], folder.name, dict(counts), flush=True)
    if counts["賣出不符"] or counts["計分不符"]:
        raise ValueError("當期帳戶有差異")


def main():
    root = Path("instance/research")
    tracker = stock_forward.StockForwardTracker(root)
    audit_all(root, tracker)
    tracked = {i["rule_hash"]: i for i in tracker.tracked()}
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
