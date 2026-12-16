"""Compare ranking rules on a common pool, and trace original scan finalists by trial ID."""
import gzip
import hashlib
import json
from collections import defaultdict
from datetime import date
from math import ceil, isfinite
from pathlib import Path
from statistics import median

from scipy.stats import rankdata

from quant_platform.market_calendar.store import MarketCalendarStore
from quant_platform.research import daily, stock_forward
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog
from quant_platform.research.registry import TrialRegistry

ROOT = Path("instance/research")
# The comparisons registered in December concern these batches, never the next rerun.
BATCH = {"five": "fivescan-1.0.0-20261211-165138", "retained": "scan-again-1.0.0-20261211-224142",
         "rejected": "scan-rejected-1.0.0-20261212-095511"}


def scores(m):
    w = m["windows"]
    return dict(excess=m["since_2020_excess"], win=w["1y"]["since_2020"]["win_ratio"],
                typical=w["3y"]["since_2020"]["median_excess"], worst=w["1y"]["since_2020"]["worst_excess"],
                drawdown=m["max_drawdown"])


def summarize(rows):
    if not rows:
        return dict(n=0)
    return dict(n=len(rows), both=sum(r["both"] for r in rows), rate=sum(r["both"] for r in rows)/len(rows),
                **{k: median(r[k] for r in rows) for k in ("kept", "sold", "lower", "per_dollar")})


def compare(rows):
    if not rows:
        return {}
    if any(not all(isfinite(v) for v in r["scores"].values()) for r in rows):
        raise ValueError("回測分數不完整")
    rank = {k: rankdata([r["scores"][k] for r in rows], method="average") / len(rows)
            for k in rows[0]["scores"]}
    rank["combined"] = sum(rank[k] for k in ("excess", "win", "typical", "worst")) / 4
    result = {"pool": summarize(rows)}
    for name, values in rank.items():
        cutoff = sorted(values, reverse=True)[ceil(len(rows)/10)-1]
        chosen = [r for r, v in zip(rows, values) if v >= cutoff]
        result[name] = dict(**summarize(chosen), keys=[r["key"] for r in chosen])
    return result


def accounts(month):
    data = {r["rule_hash"]: r for r in month["holdout"]}
    result = {}
    for g in month["graded"]:
        if not g["passed"]:
            continue
        key = g["rule_hash"]
        d = data.get(key)
        if not d or d["end"] != month["data_through"] or d.get("money_date") != d["end"]:
            continue
        if d.get("ahead_kept") is None or d.get("ahead_sold") is None or not d.get("from_records"):
            continue
        lower = min(d["ahead_kept"], d["ahead_sold"])
        result[key] = dict(key=key, kept=d["ahead_kept"], sold=d["ahead_sold"], lower=lower,
                           both=d["usable"], per_dollar=lower/d["contributed"], sessions=d["sessions"],
                           short=daily.short_track(g["metrics"]), start=d["start"], contributed=d["contributed"])
    if len({(x["start"], x["sessions"], x["contributed"]) for x in result.values()}) > 1:
        raise ValueError("同月帳戶期間或現金流不同")
    return result


def batches(root, registry):
    scans = root / "scans"
    hashes, missing = {}, []
    def load(name):
        path = scans / name / "summary.json"
        raw = path.read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)
    records = defaultdict(dict)
    def add(name, row):
        key = registry[row["trial_id"]]
        if row.get("rule_hash", key) != key:
            raise ValueError("快篩與登錄識別不符")
        records[name].setdefault(key, []).append((row["trial_id"], row["tier"]))
    for arm, name in BATCH.items():
        d = load(name)
        for row in d["results"]:
            for label in (row["arms"] if arm == "five" else [arm]):
                add(label, row)
        if arm == "five":
            for old in d["read"]["searches"]:
                if not (scans / old / "summary.json").exists():
                    missing.append(old)
                    continue
                for row in load(old)["results"]:
                    add("legacy", row)
    return dict(records), hashes, missing


def first_files(root, keys, end, engine, calendar, costs):
    folder = root / "forward/stocks/evidence/accounts"
    path_names, values = [], {}
    for path in sorted(folder.glob("????????T*.json.gz")):
        stamp = path.name[:8]
        if stamp > end.replace("-", "") or stamp < "20261214":
            continue
        day = date(int(stamp[:4]), int(stamp[4:6]), int(stamp[6:]))
        if not calendar.is_trading_day(day):
            continue
        for d in json.loads(gzip.decompress(path.read_bytes())):
            key = d["rule_hash"]
            if d["date"] != str(day) or key not in keys:
                continue
            records = values.setdefault(str(day), {})
            if key in records:
                continue
            valid = (not d["late"] and d["daily_engine"] == engine and d["recorded_at"][:10] == str(day))
            records[key] = (d["since"], stock_forward.sell_all(d, costs)["ahead"]) if valid else None
        path_names.append(path.name)
    days = sorted(values)
    change = {}
    if len(days) >= 2 and days[0] == "2026-12-14" and days[-1] == end and calendar.sessions_after(
            date.fromisoformat(days[0]), date.fromisoformat(end)) == len(days)-1:
        for key in keys:
            entries = [values[d].get(key) for d in days]
            if all(entries) and len({x[0] for x in entries}) == 1:
                change[key] = entries[-1][1]-entries[0][1]
    return dict(days=days, files=path_names, changes=change,
                levels={key:[values[d][key][1] for d in days] for key in change})


def arm_result(records, current, changes):
    original = {key for key, trials in records.items() if any(t.startswith("T0 候選") for _, t in trials)}
    ready = sorted(original & current.keys())
    delta = [changes[k] for k in ready if k in changes]
    return dict(finalists=len(records), passed=len(original), absent=sorted(original-current.keys()),
                available_delta=median(delta) if delta and len(delta) == len(ready) else None,
                added=sorted((records.keys() & current.keys())-original), observed=len(delta),
                delta=median(delta) if delta and len(delta) == len(original) else None,
                **summarize([current[k] for k in ready]))


def main(job):
    output = dict(months=[])
    for path in sorted((ROOT/"rolling").glob("????-??-??.json")):
        if path.stem > "2026-10-31":
            continue
        job.update(current=path.stem, force=True)
        raw = path.read_bytes()
        m = json.loads(raw)
        current = accounts(m)
        eligible = [dict(current[g["rule_hash"]], scores=scores(g["metrics"])) for g in m["graded"]
                    if g["rule_hash"] in current and not current[g["rule_hash"]]["short"]]
        result = compare(eligible)
        output["months"].append(dict(cutoff=m["cutoff"], saved=m["selected_at"], end=m["data_through"],
                                     sha=hashlib.sha256(raw).hexdigest(), engine=m["engine"], results=result))
        print(m["cutoff"], {k:(v["n"], v["lower"], v["both"], round(v["rate"], 5))
                            for k,v in result.items()}, flush=True)
    if not output["months"] or not current or m["cutoff"] != "2026-10-31":
        raise ValueError("沒有當月兩種錢")
    job.update(current="還原原始搜尋批次和帳戶", force=True)
    records = {r.trial_id:r.spec_hash for r in TrialRegistry(ROOT/"trials.jsonl").records()}
    groups, hashes, missing = batches(ROOT, records)
    keys = set().union(*groups.values())
    files = first_files(ROOT, keys | current.keys(), m["data_through"], m["engine"], MarketCalendarStore(ROOT.parent).calendar("TW"),
                        stock_forward.StockForwardTracker(ROOT)._costs)
    arms = {name: arm_result(r, current, files["changes"]) for name, r in groups.items()}
    output.update(arms=arms, batches=groups, sources=hashes, missing=missing, snapshots=files,
                  accounts=current, excluded={g["rule_hash"]: [g["tier"], g["reasons"]] for g in m["graded"]
                                              if g["rule_hash"] in keys and g["rule_hash"] not in current})
    print("缺批次", missing, "原始帳戶", files["days"], flush=True)
    for name, r in arms.items():
        print(name, {k:len(v) if isinstance(v, list) else v for k,v in r.items()}, flush=True)
    preserve(ROOT/"adoption/v1", "methods", output)


if __name__ == "__main__":
    with JobLog(ROOT).start("同池排名與原始快篩比較", "scripts/health-methods.py") as job:
        main(job)
