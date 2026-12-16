"""Freeze risk groups before the test month. Compare identical members under three matching methods."""
import hashlib
import runpy
from datetime import datetime
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from quant_platform.research import daily
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

robust = runpy.run_path(str(Path(__file__).with_name("health-robust.py")))
drivers = runpy.run_path(str(Path(__file__).with_name("health-drivers.py")))
base, spread = robust["base"], robust["spread"]
ROOT, DEST = base["ROOT"], base["DEST"]
METHODS = ("random", "industry", "joint")


def slope(y, x):
    b = x-x.mean()
    if b@b < 1e-15:
        raise ValueError("市場無變動")
    return y@b/(b@b)


def normalize(a):
    norm = np.linalg.norm(a, axis=1, keepdims=True)
    return np.divide(a, norm, where=norm > 1e-12, out=np.zeros_like(a))


def freeze(data, sectors):
    cut = data["split"]-1
    x = np.array(data["bench"][:cut])
    unique = {}
    for k, r in sorted(data["rows"].items()):
        unique.setdefault(tuple(r["returns"][:cut]), k)
    keys, allocations = [], []
    for k in unique.values():
        holdings = data["rows"][k]["holdings"]
        if sum(holdings.values()) <= 1e-9 or not all(c in sectors for c in holdings):
            continue
        group = {}
        for c, amount in holdings.items():
            name = sectors[c]
            group[name] = group.get(name, 0.) + amount
        allocations.append(group)
        keys.append(k)
    if len(keys) < 10:
        raise ValueError("沒有足夠完整分類")
    names = sorted(set().union(*allocations))
    w = np.array([[a.get(s, 0.) for s in names] for a in allocations], dtype=float)
    w /= w.sum(axis=1, keepdims=True)
    rows = [data["rows"][k] for k in keys]
    y = np.array([r["returns"][:cut] for r in rows])
    weight = np.array([np.mean(r["weights"][:cut]) for r in rows])
    beta = slope(y, x)
    residual = y-beta[:, None]*x
    order = np.argsort(weight, kind="stable")
    return dict(keys=keys, unique=len(unique), buckets=np.array_split(order, 5),
                industry=normalize(w), hhi=(w*w).sum(axis=1), beta=np.abs(beta),
                residual=normalize(residual-residual.mean(axis=1, keepdims=True)))


def paired(frozen, later, bench, trials, residual_only=False):
    methods_used = ("random", "residual") if residual_only else METHODS
    runs = [[[] for _ in methods_used] for _ in range(trials)]
    for g, bucket in enumerate(frozen["buckets"]):
        a, b = frozen["industry"][bucket], frozen["residual"][bucket]
        industry = a@a.T
        residual = .5*(1+b@b.T)
        joint = residual if residual_only else .5*(industry+residual)
        for n, methods in enumerate(runs):
            seed = [spread["SEED"]+n, g]
            random, mix = robust["disjoint"](joint, seed)
            matches = (random, mix) if residual_only else (random, robust["disjoint"](industry, seed)[1], mix)
            for out, pairs in zip(methods, matches):
                i, j = pairs.T
                result = spread["evaluate"](later[bucket[i]], later[bucket[j]], bench)
                out.append(np.column_stack([result["drawdown"], result["both"], result["gain"],
                                            result["gain"] > 0, industry[i,j], joint[i,j]]))
    fields = ("drawdown", "both", "gain", "positive", "similarity", "joint_score")
    records = []
    for run in runs:
        matrices = [np.concatenate(parts) for parts in run]
        if np.ptp([m[:,2].mean() for m in matrices]) > 1e-10:
            raise ValueError("成員報酬不一致")
        records.append({name: dict(zip(fields, m.mean(axis=0).tolist())) for name, m in zip(methods_used, matrices)})
    return dict(pairs=len(matrices[0]), runs=records)


def study(data, sectors, trials=20):
    f = freeze(data, sectors)
    cut = data["split"]-1
    rows = [data["rows"][k] for k in f["keys"]]
    bench = np.asarray(data["bench"][cut:])
    later = np.array([r["returns"][cut:] for r in rows])
    weights = np.array([r["weights"][cut:] for r in rows])
    gain = (1+later).prod(axis=1)-1
    relative = gain-((1+bench).prod()-1)
    matched = gain-((1+bench*weights).prod(axis=1)-1)
    test_beta = np.abs(slope(later, bench))
    low, diverse = np.zeros((2, len(rows)), dtype=bool)
    control = np.zeros(len(rows))
    for bucket in f["buckets"]:
        for mask, field in ((low, "beta"), (diverse, "hhi")):
            v = f[field][bucket]
            mask[bucket] = v < np.median(v)
        control[bucket] = np.median(gain[bucket])
    masks = dict(all=np.ones(len(rows), dtype=bool), low=low, diverse=diverse, joint=low & diverse)
    stats = {}
    for name, mask in masks.items():
        if not mask.any():
            stats[name] = dict(count=0)
            continue
        stats[name] = dict(count=int(mask.sum()), profitable=int((gain[mask]>0).sum()),
                           **{k: float(np.median(v[mask])) for k,v in
                              dict(gain=gain, relative=relative, matched=matched, group=gain-control,
                                   beta=f["beta"], hhi=f["hhi"], later_beta=test_beta).items()})
    selected = {f["keys"][i]: dict(gain=float(gain[i]), relative=float(relative[i]), matched=float(matched[i]),
                                   full_profit=rows[i]["profit"], full_kept_ahead=rows[i]["kept"],
                                   beta=float(f["beta"][i]), hhi=float(f["hhi"][i]), late=rows[i]["late"])
                for i in np.flatnonzero(low & diverse)}
    return dict(unique=f["unique"], stats=stats, selected=selected, **paired(f, later, bench, trials))


def snapshot_ready(d, saved):
    return saved.date().isoformat() < d["dates"][d["split"]-1]


def main(job):
    source, data = base["latest"]()
    path = ROOT/"history"/daily.INDUSTRY_FILE
    raw = path.read_bytes()
    saved = datetime.fromtimestamp(path.stat().st_mtime)
    months, fallback, skipped = {}, {}, {}
    for since, d in data["cohorts"].items():
        if not d["rows"]:
            continue
        job.update(current=since, force=True)
        cut = d["split"]-1
        codes = {s: "全部" for row in d["rows"].values() for s in row["holdings"]}
        f = freeze(d, codes)
        later = np.array([d["rows"][key]["returns"][cut:] for key in f["keys"]])
        fallback[since] = paired(f, later, np.array(d["bench"][cut:]), 20, residual_only=True)
        if not snapshot_ready(d, saved):
            skipped[since] = "決策時無完整分類檔"
            print(since, skipped[since], flush=True)
            continue
        r = months[since] = study(d, drivers["industry"](raw, d["dates"][cut]))
        print(since, d["dates"][-1], r["stats"], r["pairs"], flush=True)
    sets = [set(m["selected"]) for m in months.values()]
    repeat = sorted(set.intersection(*sets)) if sets else []
    for since, results in months.items():
        positive = [x for x in results["selected"].values() if x["gain"] > 0]
        print(since, "次月正報酬", len(positive), "且整戶清算賺錢", sum(x["full_profit"] > 0 for x in positive))
    print("有分類各批均入選", len(repeat), flush=True)
    preserve(DEST, "mix", dict(source=source, sector_sha=hashlib.sha256(raw).hexdigest(),
                               seed=spread["SEED"], months=months, repeat=repeat, saved=saved.isoformat(),
                               skipped=skipped, residual=fallback))


if __name__ == "__main__":
    with JobLog(ROOT).start("跨月低連動選股與互補配對", "scripts/health-mix.py") as job, threadpool_limits(1):
        main(job)
