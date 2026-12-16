"""Cohort diagnostics. All amounts are changes in liquidation cash, net of deposits."""
import gzip
import json
import runpy
from datetime import date
from pathlib import Path

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
from threadpoolctl import threadpool_limits

from quant_platform.market_calendar.store import MarketCalendarStore
from quant_platform.research import stock_forward
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

study = runpy.run_path(str(Path(__file__).with_name("health-study.py")))
ROOT, DEST = study["ROOT"], study["DEST"]


def changes(values, contributed):
    v, c = np.asarray(values), np.asarray(contributed)
    if v.shape != c.shape or not np.isfinite(v-c).all():
        raise ValueError("缺每日金額")
    return np.diff(v-c, axis=-1, prepend=0.0)


def correlation(values):
    x = values - values.mean(axis=1, keepdims=True)
    norm = np.linalg.norm(x, axis=1)
    y = x / np.where(norm > 1e-9, norm, 1)[:, None]
    result = np.clip(y @ y.T, -1, 1)
    result[norm <= 1e-9, :] = np.nan
    result[:, norm <= 1e-9] = np.nan
    return result


def cluster(shared, corr, threshold):
    # Complete linkage ensures every pair inside a group meets both lower bounds.
    if len(shared) < 2:
        return [1] * len(shared)
    distance = 1 - np.minimum(shared, np.nan_to_num(corr, nan=-1))
    np.fill_diagonal(distance, 0)
    tree = linkage(squareform(np.maximum(distance, 0), checks=False), method="complete")
    return fcluster(tree, 1-threshold, criterion="distance").tolist()


def overlap(books, positions):
    shared = np.zeros((len(books), len(books)))
    for j in positions:
        codes = sorted({h["code"] for _, _, days in books for h in days[j]["holdings"]})
        index = {code: i for i, code in enumerate(codes)}
        weights = np.zeros((len(books), len(index)))
        for i, (_, _, days) in enumerate(books):
            d = days[j]
            for h in d["holdings"]:
                weights[i, index[h["code"]]] += h["value"] / d["value"]
        shared += study["overlap"](weights)
    return np.clip(shared / len(positions), 0, 1)


def joint(changes):
    negative = (changes < -1e-7).astype(float)
    if not negative.shape[1]:
        return np.full((len(changes), len(changes)), np.nan)
    return negative @ negative.T / negative.shape[1]


def middle(x):
    finite = x[np.isfinite(x)]
    return float(np.median(finite)) if finite.size else None


def compare(signal, outcomes):
    edges = np.triu_indices(len(signal), 1)
    v = signal[edges]
    good = np.isfinite(v)
    if not good.any():
        return None
    lo, hi = np.quantile(v[good], [.25, .75])
    if lo >= hi:
        return None
    result = {}
    for label, select, limit in (("low", v <= lo, lo), ("high", v >= hi, hi)):
        result[label] = dict(n=int(select.sum()), boundary=float(limit))
        for name, data in outcomes.items():
            valid = data[edges][select]
            valid = valid[np.isfinite(valid)]
            result[label][name] = float(valid.mean()) if len(valid) else None
    return result


def period(days, amount, bench):
    active = amount - bench
    down = bench < -1e-7
    worst = int(np.argmin(bench))
    losses = (amount < -1e-7).sum(axis=0)
    return dict(days=len(days), down=int(down.sum()), worst=days[worst], benchmark=float(bench[worst]),
                lost=int(losses[worst]), lagged=int((active[:, worst] < -1e-7).sum()),
                median=float(np.median(amount[:, worst])), all_lost=int((losses == len(amount)).sum()),
                daily=[dict(day=k, bench=float(bench[j]), losses=int(losses[j]),
                            lagged=int((active[:, j] < -1e-7).sum())) for j, k in enumerate(days)])


def assess(books, cash, bench, days, prior, later, shared, historical):
    train, test = cash[:, prior], cash[:, later]
    corr = correlation(train - bench[prior])
    active = test - bench[later]
    outcomes = dict(lost=joint(test), lagged=joint(active), lost_on_down=joint(test[:, bench[later] < -1e-7]),
                    later_corr=correlation(active))
    edges = np.triu_indices(len(books), 1)
    groups = {}
    for t in (.6, .7, .8):
        labels = cluster(shared, corr, t)
        groups[str(t)] = dict(n=len(set(labels)), largest=max(labels.count(x) for x in set(labels)), labels=labels)
    result = dict(ids=[r["number"] for r, _, _ in books], n=len(books), groups=groups,
                  shared=middle(shared[edges]), corr=middle(corr[edges]), by_holdings=compare(shared, outcomes),
                  by_corr=compare(corr, outcomes), overall=period(days, cash, bench),
                  later=period([days[i] for i in later], test, bench[later]))
    if historical is not None:
        x = historical
        result["history"] = dict(months=x.shape[1], median_joint=middle(joint(x)[edges]),
                                 median_corr=middle(correlation(x)[edges]),
                                 all_lagged=int(np.all(x < -1e-7, axis=0).sum()),
                                 most_lagged=int((x < -1e-7).sum(axis=0).max()))
    return result


def history(source, books):
    for path in sorted((DEST / "evidence/profit-years").glob("*.json.gz"), reverse=True):
        data = json.loads(gzip.decompress(path.read_bytes()))
        if data["source"] != source:
            continue
        rows = {r["rule"]: r["month"]["groups"] for r in data["rows"] if not r.get("issue")}
        if set(rows) != {r["rule"] for r, _, _ in books}:
            raise ValueError("歷史月清算名單不同")
        months = sorted(next(iter(rows.values())))
        if any(sorted(row) != months for row in rows.values()):
            raise ValueError("歷史清算月份不同")
        return path.name, months, np.array([[rows[r["rule"]][m] for m in months] for r, _, _ in books])
    return None, [], None


def main(job):
    source, books = study["cohort"](ROOT)
    books.sort(key=lambda b: b[0]["number"])
    days = [d["date"] for d in books[0][2]]
    start = date.fromisoformat(books[0][0]["since"])
    cal = MarketCalendarStore(ROOT.parent).calendar("TW")
    expected = []
    d = cal.next_trading_day(start, inclusive=True)
    while d <= date.fromisoformat(days[-1]):
        expected.append(str(d))
        d = cal.next_trading_day(d)
    if days != expected:
        raise ValueError("交易日缺漏")
    prior = [i for i, d in enumerate(days) if d[:7] == days[0][:7]]
    later = list(range(len(prior), len(days)))
    if min(len(prior), len(later)) < 2:
        raise ValueError("跨月資料不足")
    costs = stock_forward.StockForwardTracker(ROOT)._costs
    cash, references, flows = [], [], []
    for row, _, records in books:
        sold = [stock_forward.sell_all(d, costs) for d in records]
        cash.append([s["cash_back"] for s in sold])
        references.append([s["bench_back"] for s in sold])
        flows.append([d["contributed"] for d in records])
    if not np.allclose(references, references[0], rtol=0, atol=.01) or not np.array_equal(
            flows, np.broadcast_to(flows[0], np.shape(flows))):
        raise ValueError("入金或基準不同")
    amount, bench = changes(cash, flows), changes(references[0], flows[0])
    job.update(current="比較前月持股和次月同跌", force=True)
    shared = overlap(books, prior)
    path, months, past = history(source, books)
    output = dict(source=source, dates=days, history=path, months=months, split=days[later[0]],
                  cash_changes=amount.tolist(), benchmark=bench.tolist(), shared=shared.tolist(),
                  keys=[r["rule"] for r, _, _ in books], sequences=[r["sequence"] for r, _, _ in books])
    # Exact trade duplicates need not imply identical holdings or money. Check before collapsing.
    first = {}
    for i, seq in enumerate(output["sequences"]):
        j = first.setdefault(seq, i)
        if not np.allclose(amount[i], amount[j], atol=.01, rtol=0) or not np.allclose(shared[i], shared[j], atol=1e-6):
            raise ValueError("同交易序列的金額或持股不同")
    for label, idx in (("all", list(range(len(books)))), ("unique", list(first.values()))):
        r = assess([books[i] for i in idx], amount[idx], bench, days, prior, later, shared[np.ix_(idx, idx)],
                   past[idx] if past is not None else None)
        output[label] = r
        print(label, r["n"], {k:(v["n"], v["largest"]) for k,v in r["groups"].items()}, r["shared"], r["corr"],
              {k:v for k,v in r["overall"].items() if k != "daily"}, r.get("history"), flush=True)
        print("次月", r["later"]["days"], r["later"]["down"], r["by_holdings"], r["by_corr"], flush=True)
    preserve(DEST, "common-risk", output)


if __name__ == "__main__":
    with threadpool_limits(limits=1), JobLog(ROOT).start("策略持股重疊和共同下跌", "scripts/health-risk.py") as job:
        main(job)
