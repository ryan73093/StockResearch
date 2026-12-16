"""Diagnostics from a single reconciled T0 cohort. No writes to forward accounts."""
import gzip
import hashlib
import json
import runpy
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.spatial.distance import cdist

from quant_platform.research import intraday, stock_forward
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

ROOT = Path("instance/research")
DEST = ROOT / "adoption/v1"


def cohort(root):
    folder = root / "adoption/v1/evidence/audit"
    source = max(folder.glob("*.json.gz"))
    rows = json.loads(gzip.decompress(source.read_bytes()))
    tracker = stock_forward.StockForwardTracker(root)
    live = {i["rule_hash"]: i for i in tracker.tracked() if not i.get("stopped")}
    items = [live[r["rule"]] for r in rows]
    books = []
    dates = None
    for row, (item, days) in zip(rows, tracker._accounts(items), strict=True):
        stamps = [d["date"] for d in days]
        ledger = [(d["date"], [(t["code"], t["side"], t["shares"], t["price"], t["fee"], t["tax"])
                               for t in d["trades_today"]]) for d in days]
        if (not days or stamps != sorted(set(stamps)) or (dates and dates != stamps)
                or row["date"] != stamps[-1] or row["since"] != days[0]["since"]
                or days[-1]["data_fingerprint"] != row["fingerprint"]
                or hashlib.sha256(json.dumps(ledger).encode()).hexdigest() != row["sequence"]):
            raise ValueError(f"#{row['number']} 帳戶或版本不同，請先重新核對全名單")
        dates = stamps
        books.append((row, item, days))
    if not books:
        raise ValueError("沒有可比較的帳戶")
    return source.name, books


def overlap(weights):
    # min(a,b) = (a+b-|a-b|)/2. No shared cash in the intersection.
    sums = weights.sum(axis=1)
    return (sums[:, None] + sums[None, :] - cdist(weights, weights, metric="cityblock")) / 2


def pair_report(books):
    count = len(books)
    n = len(books[0][2])
    ids = [row["number"] for row, _, _ in books]
    shared = np.zeros((count, count))
    returns = np.zeros((count, n))
    bench = np.zeros_like(returns)
    for k in range(n):
        codes = sorted({h["code"] for _, _, days in books for h in days[k]["holdings"]})
        index = {c: j for j, c in enumerate(codes)}
        weights = np.zeros((count, len(codes)))
        for i, (_, _, days) in enumerate(books):
            d = days[k]
            for h in d["holdings"]:
                weights[i, index[h["code"]]] += h["value"] / d["value"]
            prev = days[k - 1] if k else None
            flow = d["contributed"] - prev["contributed"] if k else 0
            for matrix, field in ((returns, "value"), (bench, "benchmark_value")):
                matrix[i, k] = (d[field] - flow) / (prev[field] if k else d["contributed"]) - 1
        shared += overlap(weights) / n
    if not np.allclose(bench, bench[0], atol=1e-7):
        raise ValueError("基準報酬不一致")
    down = bench[0] < 0
    losses = (returns[:, down] < 0).astype(float)
    co_loss = losses @ losses.T
    excess = returns - bench
    centered = excess - excess.mean(axis=1, keepdims=True)
    norms = np.linalg.norm(centered, axis=1)
    valid = norms > 1e-12
    normalized = centered / np.where(valid, norms, 1)[:, None]
    corr = normalized @ normalized.T
    pairs = []
    for i in range(count):
        for j in range(i):
            pairs.append(dict(a=ids[i], b=ids[j], shared=round(float(shared[i, j]), 6),
                              identical=books[i][0]["sequence"] == books[j][0]["sequence"],
                              corr=round(float(corr[i, j]), 6) if valid[i] and valid[j] else None,
                              both_lost=int(co_loss[i, j]), down_days=int(down.sum())))
    return pairs


def slot(mode, side, day):
    if mode == "same":
        return "盤後"
    if mode == "open" or (mode == "split" and side == "SELL"):
        return intraday.odd_open(day)
    if mode in ("split", "next"):
        return "13:30"
    return "混合待拆"


@lru_cache(maxsize=20000)
def proxy(code, day, when):
    path = intraday.path_for(ROOT / "history", code, day)
    if not path.is_file():
        return None
    bars = json.loads(gzip.decompress(path.read_bytes()))
    for bar in bars:
        if bar["minute"] == when + ":00":
            price = bar["open" if when == "09:00" else "close"]
            if price and float(price) > 0 and float(bar["volume"]) > 0:
                return float(price)
    return None


def replay_modes(source, books):
    """Only accept execution labels from the exact ledger checked by the control run."""
    for path in sorted((DEST / "evidence").glob("controls*/*.json.gz"), reverse=True):
        report = json.loads(gzip.decompress(path.read_bytes()))
        if report.get("source") != source:
            continue
        modes = {r["rule"]: r["executions"] for r in report["rows"] if "executions" in r}
        if modes:
            for row, _, days in books:
                if row["rule"] in modes and len(modes[row["rule"]]) != sum(len(d["trades_today"]) for d in days):
                    raise ValueError("逐筆成交時段不完整")
            return path.name, modes
    return None, {}


def timing(books, executions):
    result = []
    for row, item, days in books:
        rules = [s["rule"] for s in item["rule"]["sleeves"]] if item["kind"] == "blend" else [item["rule"]]
        modes = {r.get("execution", "same") for r in rules}
        mode = modes.pop() if len(modes) == 1 else "mixed"
        labels = executions.get(row["rule"])
        index = 0
        for d in days:
            day = date.fromisoformat(d["date"])
            for t in d["trades_today"]:
                at = labels[index] if labels is not None else mode
                index += 1
                odd = round(t["shares"]) % 1000
                if odd:
                    when = slot(at, t["side"], day)
                    price = proxy(t["code"], day, when) if ":" in when else None
                    result.append(dict(number=row["number"], date=d["date"], slot=when, code=t["code"],
                                       side=t["side"], shares=odd, simulated=t["price"], regular_proxy=price))
    return result


def main():
    source, books = cohort(ROOT)
    pairs = pair_report(books)
    control, executions = replay_modes(source, books)
    timing_rows = timing(books, executions)
    if executions:
        audit = runpy.run_path(str(Path(__file__).with_name("adoption-check.py")))
        audit["audit_prices"](ROOT, {r["rule"]: days for r, _, days in books},
                              {r["rule"]: item for r, item, _ in books},
                              stock_forward.StockForwardTracker(ROOT)._costs, executions, control)
    covered = Counter(r["slot"] for r in timing_rows if r["regular_proxy"] is not None)
    print(source, len(books), len(pairs), "零股時段", dict(Counter(r["slot"] for r in timing_rows)),
          "有同分鐘整股近似", dict(covered))
    nearest = {}
    for pair in pairs:
        if pair["identical"]:
            continue
        for number in (pair["a"], pair["b"]):
            if number not in nearest or nearest[number]["shared"] < pair["shared"]:
                nearest[number] = pair
    if nearest:
        print("排除完全相同交易後，最近鄰平均持股交集中位數", np.median([p["shared"] for p in nearest.values()]))
        for i in (12805, 8038, 9789):
            print(i, nearest.get(i))
    preserve(DEST, "overlap", dict(source=source, control=control, pairs=pairs, nearest=nearest, odd=timing_rows))


if __name__ == "__main__":
    with JobLog(ROOT).start("逐筆成交與持股重疊", "scripts/health-study.py", current="核對當期帳戶"):
        main()
