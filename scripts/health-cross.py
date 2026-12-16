"""Read the same archived then live versions as chain_files; extract per-list monthly diagnostics."""
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import date, timedelta
from pathlib import Path

from quant_platform.market_calendar.store import MarketCalendarStore
from quant_platform.research import stock_forward as sf
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

ROOT = Path("instance/research")
DEST = ROOT / "adoption/v1"


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def latest():
    path = max((DEST / "evidence/month-paths").glob("*.json.gz"))
    return path.name, read(path)


def index(paths, wanted):
    refs = defaultdict(dict)
    for n, path in enumerate(paths):
        offset = 0
        with path.open("rb") as f:
            for line in f:
                since = sf._marked(line, sf._SINCE_MARK)
                if since in wanted:
                    key = sf._marked(line, sf._RULE_MARK)
                    if key in wanted[since]:
                        day = sf._marked(line, sf._DAY_MARK)
                        refs[since, key][day] = (n, offset)
                offset += len(line)
    return refs


def sessions(cal, start, end):
    days = []
    d = cal.next_trading_day(start, inclusive=True)
    while d <= end:
        days.append(str(d))
        d = cal.next_trading_day(d)
    return days


def rates(sold, flows):
    return [(sold[i]-flows[i]+flows[i-1])/sold[i-1]-1 for i in range(1, len(flows))]


def extract(days, holdout, stamps, split, costs):
    if not holdout or not holdout.get("from_records"):
        raise ValueError("沒有原帳簿月成績")
    if (stamps != [d["date"] for d in days] or holdout["sessions"] != len(stamps)
            or holdout["end"] != stamps[-1] or holdout["start"] != stamps[0]):
        raise ValueError("日期不齊")
    if any(round(days[-1][f]) != holdout[f] for f in ("value", "benchmark_value", "contributed")):
        raise ValueError("與月名單期末資產不同")
    counted = sf._counted_days({d["date"]: d for d in days}, costs)
    end = counted[stamps[-1]]
    kept = end["value"]-end["benchmark_value"]
    # rolling.with_money rounds sell_all, not kept + paper (different at half dollars).
    sold = sf.sell_all(days[-1], costs)["ahead"]
    if abs(sold-(end["sold_value"]-end["benchmark_value"])) > .01:
        raise ValueError("帳戶清算與串接清算不同")
    if holdout.get("money_date") and (holdout["money_date"] != stamps[-1] or
            round(kept) != holdout["ahead_kept"] or round(sold) != holdout["ahead_sold"]):
        raise ValueError("與月名單兩種錢不同")
    flows = [d["contributed"] for d in days]
    amounts = [counted[d]["sold_value"] for d in stamps]
    benchmarks = [counted[d]["benchmark_value"] for d in stamps]
    weights = [1-d["cash"]/d["value"] for d in days[:-1]]
    if min(weights) < -1e-5 or max(weights) > 1.00001 or min(amounts) <= 0:
        raise ValueError("部位或資產異常")
    last = days[split-1]
    holdings = {h["code"]:h["value"]/last["value"] for h in last["holdings"]}
    result = dict(returns=rates(amounts, flows), weights=weights, holdings=holdings,
                  late=sum(bool(d["late"]) for d in days), engine=sorted({d.get("daily_engine","?") for d in days}),
                  fingerprint=days[-1].get("data_fingerprint"), money=bool(holdout.get("money_date")),
                  profit=amounts[-1]-flows[-1], kept=kept, sold=sold)
    return result, (flows, benchmarks)


def main(job):
    calendar = MarketCalendarStore(ROOT.parent).calendar("TW")
    paths = [ROOT/"forward/stocks"/name for name in ("log-archive.jsonl","log.jsonl")]
    before = [(p.stat().st_size,p.stat().st_mtime_ns) for p in paths]
    wanted, cohorts = {}, {}
    for p in sorted((ROOT/"rolling").glob("????-??-??.json")):
        raw = p.read_bytes()
        data = json.loads(raw)
        start = date.fromisoformat(data["cutoff"])+timedelta(days=1)
        stamps = sessions(calendar, start, date.fromisoformat(data["data_through"]))
        if len({s[:7] for s in stamps}) != 2:
            continue
        wanted[str(start)] = {g["rule_hash"] for g in data["graded"] if g["passed"]}
        cohorts[str(start)] = dict(cutoff=p.stem, selected=data["selected_at"], engine=data["engine"],
                                   sha=hashlib.sha256(raw).hexdigest(), dates=stamps,
                                   split=sum(s[:7] == stamps[0][:7] for s in stamps),
                                   holdout={r["rule_hash"]:r for r in data["holdout"]}, rows={}, skipped={}, differences={})
    costs = sf.StockForwardTracker(ROOT)._costs
    job.update(total=sum(map(len,wanted.values())), current="建立封存與現行帳戶索引", force=True)
    offsets = index(paths, wanted)
    done = 0
    with ExitStack() as stack:
        files = [stack.enter_context(p.open("rb")) for p in paths]
        for since, cohort in cohorts.items():
            observations = cohort.pop("holdout")
            common = None
            for key in sorted(wanted[since]):
                done += 1
                if done % 400 == 0:
                    job.update(done=done, current=f"{since} 核對帳戶", force=True)
                days = []
                refs = offsets.get((since,key), {})
                for stamp in cohort["dates"]:
                    if stamp not in refs:
                        continue
                    n, pos = refs[stamp]
                    files[n].seek(pos)
                    d = json.loads(files[n].readline())
                    if (d["rule_hash"],d["since"],d["date"]) != (key,since,stamp):
                        raise RuntimeError("檔案變動")
                    days.append(d)
                try:
                    row, basis = extract(days, observations.get(key), cohort["dates"], cohort["split"], costs)
                    if common is not None and common != basis:
                        raise ValueError("基準或入金不同")
                    common = basis
                    cohort["rows"][key] = row
                except ValueError as exc:
                    cohort["skipped"][key] = str(exc)
                    if days and key in observations:
                        cohort["differences"][key] = dict(
                            trial=observations[key]["trial"], day=days[-1]["date"],
                            recorded=days[-1].get("recorded_at"), original=observations[key].get("from_records"),
                            amounts={f:[observations[key][f],days[-1][f]] for f in ("value","benchmark_value","contributed")})
            if common is not None:
                cohort["flows"], benchmarks = common
                cohort["bench"] = rates(benchmarks, cohort["flows"])
                cohort["benchmark_profit"] = benchmarks[-1]-cohort["flows"][-1]
            rows = list(cohort["rows"].values())
            print(since, "應有",len(wanted[since]),"核對",len(rows),Counter(cohort["skipped"].values()),
                  "版本",Counter(tuple(r["engine"]) for r in rows),"含補做",sum(r["late"]>0 for r in rows),flush=True)
    if before != [(p.stat().st_size,p.stat().st_mtime_ns) for p in paths]:
        raise RuntimeError("讀取期間帳戶有更新")
    if not any(m["rows"] for m in cohorts.values()):
        raise ValueError("沒有完整帳戶")
    preserve(DEST,"month-paths",dict(books=before, cohorts=cohorts))


if __name__ == "__main__":
    with JobLog(ROOT).start("月名單逐戶清算核對", "scripts/health-cross.py") as job:
        main(job)
