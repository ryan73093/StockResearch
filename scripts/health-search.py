"""Separate retrospective rolling diagnostics from first-edition next-session tests."""
import gzip
import hashlib
import json
from collections import Counter
from datetime import date, datetime, time
from itertools import groupby
from math import isclose
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

from scipy.stats import spearmanr

from quant_platform.market_calendar.store import MarketCalendarStore
from quant_platform.research import daily, stock_forward
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

ROOT = Path("instance/research")
DEST = ROOT / "adoption/v1"
TAIPEI = ZoneInfo("Asia/Taipei")


def contrast(rows, field):
    # Include all ties at each edge. No arbitrary split of identical backtests.
    ordered = sorted(rows, key=lambda r: -r["rank"])
    n = len(ordered) // 5
    if not n or ordered[n-1]["rank"] <= ordered[-n]["rank"]:
        return None
    top = [r[field] for r in ordered if r["rank"] >= ordered[n-1]["rank"]]
    low = [r[field] for r in ordered if r["rank"] <= ordered[-n]["rank"]]
    values = [r[field] for r in rows]
    rho = float(spearmanr([r["rank"] for r in rows], values).statistic) if len(set(values)) > 1 else None
    return dict(n=len(rows), rho=rho, top_n=len(top), bottom_n=len(low), top=median(top), bottom=median(low),
                difference=median(top)-median(low))


def group(rows):
    if not rows:
        return dict(n=0)
    return dict(n=len(rows), kept=median(r["kept"] for r in rows), sold=median(r["sold"] for r in rows),
                both=sum(r["both"] for r in rows))


def scale(rows):
    """Exact expectation of selecting the highest rank from k of N, without replacement."""
    n = len(rows)
    if not n:
        return []
    ordered = sorted(rows, key=lambda r: -r["rank"])
    groups = []
    for _, ties in groupby(ordered, key=lambda r: r["rank"]):
        tied = list(ties)
        groups.append((len(tied), {k: sum(r[k] for r in tied) / len(tied) for k in ("kept", "sold", "both")}))
    output = []
    for k in sorted({min(n, i) for i in (1, 10, 100, 1000, n)}):
        # P(best = j) = C(n-j, k-1) / C(n, k). Sum tied positions before averaging.
        p, remaining, total = k/n, n, 0
        expected = Counter()
        for size, rewards in groups:
            weight = 0
            for _ in range(size):
                weight += p
                remaining -= 1
                if remaining < k:
                    p = 0
                    break
                p *= (remaining - k + 1) / remaining
            total += weight
            for key, value in rewards.items():
                expected[key] += weight * value
            if not p:
                break
        if not isclose(total, 1.0):
            raise ValueError("抽樣機率加總不符")
        output.append(dict(pool=n, k=k, **expected))
    return output


def measure(grade, kept, sold):
    m = grade["metrics"]
    family = ("組合" if grade["spec"].get("kind") == "blend" else
              "掃描" if grade["name"].startswith("掃描") else "其他")
    return dict(key=grade["rule_hash"], rank=m["since_2020_excess"], tier=grade["tier"],
                margin=m["max_drawdown"] - m["benchmark_max_drawdown"] + daily.RISKY_DRAWDOWN,
                kept=kept, sold=sold, family=family, both=min(kept, sold) >= 0)


def retrospective(path, latest):
    raw = path.read_bytes()
    data = json.loads(raw)
    end = data["data_through"]
    observed = {r["rule_hash"]: r for r in data["holdout"]}
    excluded = Counter()
    rows, failed = [], []
    for grade in data["graded"]:
        if not grade.get("passed"):
            excluded[grade.get("tier", "無評級")] += 1
            if grade.get("tier") == "T1" and not daily.short_track(grade["metrics"]):
                failed.append(grade)
            continue
        if daily.short_track(grade["metrics"]):
            excluded["短歷史另列"] += 1
            continue
        account = observed.get(grade["rule_hash"])
        if not account or account.get("money_date") != end or account.get("end") != end or any(
                account.get(k) is None for k in ("ahead_kept", "ahead_sold")):
            excluded["缺同日兩種錢"] += 1
            continue
        # The saved decision uses unrounded money. Rounded amounts alone can misclassify a small loss.
        rows.append(dict(measure(grade, account["ahead_kept"], account["ahead_sold"]), both=account["usable"]))
    result = dict(cutoff=data["cutoff"], through=end, selected=data["selected_at"], engine=data["engine"],
                  sha=hashlib.sha256(raw).hexdigest(), excluded=dict(excluded), overall=group(rows),
                  kept=contrast(rows, "kept"), sold=contrast(rows, "sold"), rows=rows)
    result["scale"] = {"全部": scale(rows)}
    for family in sorted({r["family"] for r in rows}):
        result["scale"][family] = scale([r for r in rows if r["family"] == family])
    if latest and rows:
        tracker = stock_forward.StockForwardTracker(ROOT)
        outside = []
        since = {observed[r["key"]]["start"] for r in rows}
        for grade, days in tracker._accounts(failed):
            if not days or days[-1]["date"] != end or days[0]["date"] not in since:
                continue
            kept = stock_forward.kept_by_day(days, tracker._costs)[end]
            sold = stock_forward.sell_all(days[-1], tracker._costs)
            outside.append(measure(grade, kept["ahead"], sold["ahead"]))
        valid = [r for r in outside if r["margin"] < 0]
        inside = sorted((r for r in rows if r["margin"] >= 0), key=lambda r: r["margin"])
        n = min(len(valid), len(inside))
        # All T1 with valid data versus an equal number of the closest passers.
        result.update(t1=outside, boundary=dict(t1_total=len(failed), outside=group(sorted(
            valid, key=lambda r: -r["margin"])[:n]), inside=group(inside[:n])))
    return result


def following(assessment, records, costs):
    # Rank is the order of the full original review, not the subset that stayed T0.
    original = assessment["reviewed"]
    if len(original) != assessment["count"] or len({r["key"] for r in original}) != len(original):
        raise ValueError("原名單不完整")
    results = []
    for i, entry in enumerate(original):
        a = entry["account"]
        d = records.get(entry["key"])
        if (not d or not a or d["date"] != assessment["next"] or a["date"] != assessment["end"]
                or d["since"] != a["since"] or d["late"] or d["recorded_at"][:10] != d["date"]
                or d["daily_engine"] != a["engine"]):
            continue
        after = stock_forward.sell_all(d, costs)
        results.append(dict(rank=-i, key=entry["key"], number=entry["number"],
                            delta=after["ahead"] - (a["liquidated"] - a["benchmark"])))
    return dict(listed=len(original), missing=len(original)-len(results), rows=results,
                summary=contrast(results, "delta") if len(results) == len(original) else None)


def prospective(root, calendar, costs):
    folder = root / "adoption/v1/assessments"
    snapshots = root / "forward/stocks/evidence/accounts"
    output = []
    for path in sorted(folder.glob("????-??-??.json")):
        raw = path.read_bytes()
        assessment = json.loads(raw)
        if not assessment.get("reviewed"):
            continue
        start = date.fromisoformat(assessment["end"])
        day = calendar.next_trading_day(start)
        if day.isoformat() != assessment["next"] or path.stem != start.isoformat():
            raise ValueError("日期與交易日曆不一致")
        stamp = datetime.fromtimestamp(path.stat().st_mtime, TAIPEI)
        item = dict(day=path.stem, next=str(day), saved=stamp.isoformat(), same_day=stamp.date() == start,
                    sha=hashlib.sha256(raw).hexdigest())
        output.append(item)
        if stamp >= datetime.combine(day, time(8, 30), TAIPEI):
            item["issue"] = "名單留存太晚"
            continue
        if day.month != start.month:
            item["issue"] = "跨月帳戶另核對"
            continue
        files = sorted(snapshots.glob(f"{day:%Y%m%d}T*.json.gz"))
        if not files:
            item["issue"] = "未取得隔日原檔"
            continue
        records = {}
        for file in files:
            for d in json.loads(gzip.decompress(file.read_bytes())):
                if d["date"] == str(day):
                    records.setdefault(d["rule_hash"], d)
        item.update(files=[f.name for f in files], **following(assessment, records, costs))
    return output


def main(job):
    calendar = MarketCalendarStore(ROOT.parent).calendar("TW")
    costs = stock_forward.StockForwardTracker(ROOT)._costs
    future = prospective(ROOT, calendar, costs)
    for row in future:
        print("原名單隔日", row["day"], row["next"], row.get("missing"), row.get("issue") or row.get("summary"), flush=True)
    paths = sorted((ROOT / "rolling").glob("????-??-??.json"))
    months = []
    for path in paths:
        job.update(current=path.stem, force=True)
        item = retrospective(path, path == paths[-1])
        print("回顧", {k:v for k,v in item.items() if k not in ("rows","t1","sha","scale")}, flush=True)
        print("抽樣規模", item["scale"]["全部"], flush=True)
        months.append(item)
    preserve(DEST, "selection", dict(forward=future, months=months))


if __name__ == "__main__":
    with JobLog(ROOT).start("回測排名和隔日表現", "scripts/health-search.py") as job:
        main(job)
