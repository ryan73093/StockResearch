"""Exposure diagnostics on existing recorded books, without replaying or changing any strategy."""
import gzip
import json
import runpy
from collections import Counter
from pathlib import Path
from statistics import median, mean

import numpy as np
from threadpoolctl import threadpool_limits

from quant_platform.research import stock_forward
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

risk = runpy.run_path(str(Path(__file__).with_name("health-risk.py")))
ROOT, DEST = risk["ROOT"], risk["DEST"]


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def leave_one(signal, values):
    # Each day gets one vote even when many strategies make the same trade.
    if values.shape[1] < 2:
        return None
    edge = np.triu_indices(len(signal), 1)
    ranking = signal[edge]
    if not np.isfinite(ranking).any():
        return None
    lo, hi = np.nanquantile(ranking, [.25, .75])
    if lo >= hi:
        return None
    loss = values < -1e-7
    joint = loss[edge[0]] & loss[edge[1]]
    diff = joint[ranking >= hi].mean(axis=0) - joint[ranking <= lo].mean(axis=0)
    leave = (diff.sum() - diff) / (len(diff)-1)
    return dict(gap=float(diff.mean()), minimum=float(min(leave)), maximum=float(max(leave)),
                daily=diff.tolist())


def sensitivity(data):
    a, b = np.array(data["cash_changes"]), np.array(data["benchmark"])
    ids = data["all"]["ids"]
    idx = [ids.index(i) for i in data["unique"]["ids"]]
    s = data["dates"].index(data["split"])
    train = a[idx, :s]
    later = a[idx, s:]
    c = risk["correlation"]
    mid = risk["middle"]
    edge = np.triu_indices(len(idx), 1)
    corr = c(train-b[:s])
    x = np.asarray(data["shared"])[np.ix_(idx, idx)]
    past = read(DEST / "evidence/profit-years" / data["history"])
    rows = [r["month"]["groups"] for r in past["rows"] if not r.get("issue")]
    return dict(absolute=mid(c(train)[edge]), relative=mid(corr[edge]),
                low_overlap_absolute=mid(c(train)[edge][x[edge] <= np.quantile(x[edge], .25)]),
                all_lagged=[m for m in data["months"] if all(r[m] < -1e-7 for r in rows)],
                shared_drop=leave_one(x, later[:, b[s:] < -1e-7]),
                common_lag=leave_one(corr, later-b[s:]))


def exposure(days, sold):
    # First close is the starting mark. Cash is flat. Match yesterday's stock fraction
    # on both up and down days. Contributions are removed before computing each return.
    full = matched = actual = 1.
    invested = []
    for i in range(1, len(days)):
        prev = days[i-1]
        w = 1 - prev["cash"]/prev["value"]
        invested.append(w)
        flow = days[i]["contributed"] - prev["contributed"]
        factor = (sold[i]["bench_back"] - flow) / sold[i-1]["bench_back"]
        full *= factor
        matched *= 1 + w*(factor-1)
        actual *= (sold[i]["cash_back"] - flow) / sold[i-1]["cash_back"]
    return dict(invested=mean(invested), full=actual-full, matched=actual-matched,
                cash_effect=matched-full)


def check(days, expected, costs, stamps):
    if [x["date"] for x in days] != stamps or len(days) != expected["sessions"]:
        raise ValueError("交易日不同")
    sold = [stock_forward.sell_all(d, costs) for d in days]
    kept = stock_forward.kept_by_day(days, costs)[days[-1]["date"]]
    if (round(kept["ahead"]) != expected["kept"] or round(sold[-1]["ahead"]) != expected["sold"]
            or days[-1]["contributed"] != expected["contributed"]):
        raise ValueError("月名單金額不同")
    trades, _ = stock_forward.explain_trades(days, {}, 0)
    realized = sum(t["pnl"] for t in trades if t["side"] == "SELL")
    return dict(**exposure(days, sold), net=realized, score=kept["gain"], profit=sold[-1]["gain"],
                bench=sold[-1]["bench_gain"], late=sum(bool(d["late"]) for d in days))


def summarize(keys, rows, levels):
    items = [rows[k] for k in keys if k in rows]
    changes = np.array([np.diff(levels[k]) for k in keys if k in levels])
    result = dict(total=len(keys), valid=len(items), first_count=len(changes))
    if items:
        result.update({field:median(r[field] for r in items) for field in items[0]})
        result.update(positive=sum(x["net"] > 0 for x in items),
                      matched_wins=sum(x["matched"] > 0 for x in items))
    if len(changes) == len(keys) and len(changes):
        result.update(first_daily=np.median(changes, axis=0).tolist(),
                      first=float(np.median(changes.sum(axis=1))))
    return result


def main(job):
    path = max((DEST/"evidence/common-risk").glob("*.json.gz"))
    methods = max((DEST/"evidence/methods").glob("*.json.gz"))
    data, study = read(path), read(methods)
    m = study["months"][-1]
    if m["end"] != data["dates"][-1]:
        raise ValueError("比較截止日不同")
    info = sensitivity(data)
    print("逐日敏感度", info, flush=True)
    tracker = stock_forward.StockForwardTracker(ROOT)
    selected = {key:r for key,r in study["accounts"].items() if not r["short"]}
    if len(selected) != m["results"]["pool"]["n"]:
        raise ValueError("候選總數不同")
    results, skipped = {}, {}
    for i, (item, days) in enumerate(tracker._accounts([dict(rule_hash=k) for k in selected]), 1):
        key = item["rule_hash"]
        try:
            results[key] = check(days, selected[key], tracker._costs, data["dates"])
        except ValueError as exc:
            skipped[key] = str(exc)
        if i % 500 == 0 or i == 1:
            job.update(current="逐戶扣入金與清算費用", done=i, total=len(selected), force=True)
            print(i, "缺漏", Counter(skipped.values()), flush=True)
    report = {}
    for name, r in m["results"].items():
        report[name] = summarize(r.get("keys", list(selected)), results, study["snapshots"]["levels"])
        print(name, report[name], flush=True)
    preserve(DEST, "stress", dict(source=path.name, methods=methods.name, sensitivity=info, rows=results,
                                  skipped=skipped, report=report))
    if not results:
        raise ValueError("沒有通過核對的帳戶")


if __name__ == "__main__":
    with threadpool_limits(limits=1), JobLog(ROOT).start("共同下跌逐日核對與現金效果", "scripts/health-stress.py") as job:
        main(job)
