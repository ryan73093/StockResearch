"""Disjoint, stock-normalized matches and sensitivity of previously selected rules."""
import runpy
from pathlib import Path
import numpy as np
from threadpoolctl import threadpool_limits

from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

spread = runpy.run_path(str(Path(__file__).with_name("health-spread.py")))
base = spread["base"]
DEST = base["DEST"]


def disjoint(shared, seed):
    # Both methods drop the same last account in odd buckets. Ties follow the random order.
    order = np.random.default_rng(seed).permutation(len(shared))
    order = order[:2*(len(order)//2)]
    random = order.reshape(-1,2)
    low = []
    while len(order):
        anchor, rest = order[0], order[1:]
        i = shared[anchor,rest].argmin()
        low.append((anchor,rest[i]))
        order = np.delete(rest,i)
    return random, np.asarray(low,dtype=int).reshape(-1,2)


def compare(data, trials=20):
    start = data["split"]-1
    seen = set()
    rows = []
    for key,r in sorted(data["rows"].items()):
        path = tuple(r["returns"][:start])
        if path in seen:
            continue
        seen.add(path)
        if sum(r["holdings"].values())>1e-9:
            rows.append(r)
    weight = [np.mean(r["weights"][:start]) for r in rows]
    bench = np.array(data["bench"][start:])
    results = [[[],[]] for _ in range(trials)]
    for group_no,bucket in enumerate(np.array_split(np.argsort(weight,kind="stable"),5)):
        if len(bucket)<2:
            continue
        holdings = [rows[i]["holdings"] for i in bucket]
        codes = sorted(set().union(*holdings))
        matrix = np.array([[d.get(c,0.) for c in codes] for d in holdings])
        matrix /= matrix.sum(axis=1,keepdims=True)
        shared = spread["risk"]["study"]["overlap"](matrix)
        later = np.array([rows[i]["returns"][start:] for i in bucket])
        for n, methods in enumerate(results):
            for values, pairs in zip(methods,disjoint(shared,[spread["SEED"]+n,group_no])):
                left,right = pairs.T
                v = spread["evaluate"](later[left],later[right],bench)
                values.append(np.column_stack([v["drawdown"],v["gain"],v["both"],shared[left,right]]))
    if not results[0][0]:
        raise ValueError("沒有配對")
    runs = []
    for a,b in results:
        random,low = np.concatenate(a),np.concatenate(b)
        delta = (low-random).mean(axis=0)
        runs.append(dict(dd=float(delta[0]),gain=float(delta[1]),both=float(delta[2]),shared=float(delta[3])))
    return dict(unique=len(seen), invested=len(rows), pairs=len(low), runs=runs)


def leave_one(r,w,b):
    if len(r)<2 or not len(r)==len(w)==len(b):
        raise ValueError("不可逐日核對")
    actual = 1+np.array(r)
    matched = 1+np.array(w)*np.array(b)
    result = actual.prod()/actual-matched.prod()/matched
    return dict(minimum=float(result.min()),maximum=float(result.max()),nonpositive=int((result<=0).sum()),
                removed=int(result.argmin()))


def main(job):
    folder = DEST / "evidence"
    selected = max((folder/"exposure-selection").glob("*.json.gz"))
    report = base["read"](selected)
    data = base["read"](folder/"month-paths"/report["source"])
    output = dict(selection=selected.name, seed=spread["SEED"], months={}, sensitivity=[])
    for since, d in data["cohorts"].items():
        if not d["rows"]:
            continue
        job.update(current=since,force=True)
        r = output["months"][since] = compare(d)
        print(since,r["unique"],r["invested"],r["pairs"],flush=True)
        for field in ("dd","gain","both","shared"):
            x = [v[field] for v in r["runs"]]
            print(field, min(x),sum(x)/len(x),max(x), "負值次數",sum(i<0 for i in x),flush=True)
    watch = base["read"](folder/"positive-watch"/report["watch"])
    methods = base["read"](folder/"methods"/base["read"](folder/"stress"/watch["stress"])["methods"])
    d, = [m for m in data["cohorts"].values() if m["dates"][-1]==watch["start"]]
    for entry in report["checked"]:
        if not entry.get("keep"):
            continue
        key = entry["key"]
        row = d["rows"][key]
        detail = dict(number=entry["number"],key=key,days=methods["snapshots"]["days"],
                      original=methods["snapshots"]["changes"].get(key))
        for name,s in (("train",slice(None,d["split"]-1)),("later",slice(d["split"]-1,None))):
            v = detail[name] = leave_one(row["returns"][s],row["weights"][s],d["bench"][s])
            v["day"] = d["dates"][1:][s][v["removed"]]
        print(detail,flush=True)
        output["sensitivity"].append(detail)
    preserve(DEST,"disjoint",output)


if __name__ == "__main__":
    with threadpool_limits(limits=1), JobLog(base["ROOT"]).start("不重複配對與逐日敏感度","scripts/health-robust.py") as job:
        main(job)
