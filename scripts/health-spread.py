"""Pair pre-existing liquidation paths, with partners fixed before the evaluation month."""
import runpy
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

base = runpy.run_path(str(Path(__file__).with_name("health-cross.py")))
risk = runpy.run_path(str(Path(__file__).with_name("health-risk.py")))
SEED = 20261216


def freeze(data):
    # Use only the first month to remove duplicates, rank exposure and pick peers.
    cut = data["split"]-1
    first = {}
    for key, row in sorted(data["rows"].items()):
        first.setdefault(tuple(row["returns"][:cut]), key)
    keys = list(first.values())
    train = np.array([data["rows"][k]["returns"][:cut] for k in keys])
    active = train - np.array(data["bench"][:cut])
    weights = np.array([data["rows"][k]["weights"][:cut] for k in keys]).mean(axis=1)
    rng = np.random.default_rng(SEED)
    choices = []
    for bucket in np.array_split(np.argsort(weights, kind="stable"),5):
        if len(bucket) < 2:
            continue
        positions = [data["rows"][keys[i]]["holdings"] for i in bucket]
        columns = {s:j for j,s in enumerate(sorted(set().union(*positions)))}
        w = np.zeros((len(bucket),len(columns)))
        for i, held in enumerate(positions):
            for s,v in held.items():
                w[i,columns[s]] = v
        shared = risk["study"]["overlap"](w)
        corr = risk["correlation"](active[bucket])
        np.fill_diagonal(corr,np.nan)
        for i, owner in enumerate(bucket):
            peers = np.flatnonzero(np.isfinite(corr[i]))
            if not peers.size:
                continue
            # Random permutation resolves tied intersections without using the test month.
            peers = rng.permutation(peers)
            indexes = dict(random=peers[0], low=peers[corr[i,peers].argmin()],
                           high=peers[corr[i,peers].argmax()], holdings=peers[shared[i,peers].argmin()])
            choices.append(dict(owner=keys[owner], **{k:keys[bucket[j]] for k,j in indexes.items()}))
    return keys, choices


def evaluate(left, right, benchmark):
    # Both start at one unit. Do not rebalance each day or add cash flows again.
    a, b = np.cumprod(1+left,axis=1), np.cumprod(1+right,axis=1)
    wealth = (a+b)*.5
    curve = np.column_stack([np.ones(len(left)), wealth])
    daily = np.diff(curve,axis=1)/curve[:,:-1]
    return dict(drawdown=(1-curve/np.maximum.accumulate(curve,axis=1)).max(axis=1),
                vol=daily.std(axis=1,ddof=1), both=((left<0)&(right<0)).mean(axis=1),
                excess=wealth[:,-1]-np.prod(1+benchmark), gain=wealth[:,-1]-1)


def summarize(data):
    keys, pairs = freeze(data)
    if not pairs:
        raise ValueError("沒有可比夥伴")
    start = data["split"]-1
    def array(label):
        return np.array([data["rows"][pair[label]]["returns"][start:] for pair in pairs])
    bench = np.asarray(data["bench"][start:])
    left = array("owner")
    results = {}
    for label in ("owner","random","low","high","holdings"):
        results[label] = evaluate(left,array(label),bench)
    stats = {}
    for label, metrics in results.items():
        diff = metrics["drawdown"]-results["random"]["drawdown"]
        stats[label] = dict(**{k:float(np.median(v)) for k,v in metrics.items()},
                            mean_joint=float(metrics["both"].mean()), mean_dd_diff=float(diff.mean()),
                            reduced=int((diff < -1e-10).sum()), increased=int((diff > 1e-10).sum()))
    return dict(start=data["dates"][data["split"]], through=data["dates"][-1], unique=len(keys),
                count=len(pairs), stats=stats, pairs=pairs, bench=float(np.prod(1+bench)-1))


def main(job):
    source, data = base["latest"]()
    output = dict(source=source, seed=SEED, months={})
    for month, d in data["cohorts"].items():
        if not d["rows"]:
            continue
        job.update(current=month,force=True)
        r = output["months"][month] = summarize(d)
        print(month,r["unique"],r["count"],r["bench"],flush=True)
        for name,row in r["stats"].items():
            print(name,{k:round(v,6) for k,v in row.items()},flush=True)
    preserve(base["DEST"],"spread",output)


if __name__ == "__main__":
    with threadpool_limits(limits=1), JobLog(base["ROOT"]).start("跨月分散效果", "scripts/health-spread.py") as job:
        main(job)
