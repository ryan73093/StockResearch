"""Separate a lower stock allocation from performance beyond a lagged allocation benchmark."""
import runpy
from pathlib import Path
from statistics import mean, median
from math import prod

from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

base = runpy.run_path(str(Path(__file__).with_name("health-cross.py")))
DEST = base["DEST"]


def measure(returns, weights, bench):
    if not returns or len(returns) != len(weights) or len(weights) != len(bench):
        raise ValueError("報酬與前日權重未對齊")
    actual = prod(1+x for x in returns)
    matched = prod(1+x*w for x,w in zip(bench,weights))
    return dict(invested=mean(weights), net=actual-1, matched=actual-matched,
                full=actual-prod(1+x for x in bench))


def summarize(rows):
    if not rows:
        return dict(n=0)
    return dict(n=len(rows), positive=sum(r["test"]["matched"]>0 for r in rows),
                full_positive=sum(r["test"]["full"]>0 for r in rows),
                **{k:median(r["test"][k] for r in rows) for k in ("matched","full","net","invested")},
                period_profit=median(r["profit"] for r in rows), period_kept=median(r["kept"] for r in rows))


def selection(data):
    start = data["split"]-1
    rows = {}
    for key,r in data["rows"].items():
        def segment(s):
            return measure(r["returns"][s],r["weights"][s],data["bench"][s])
        rows[key] = dict(train=segment(slice(None,start)), test=segment(slice(start,None)),
                         profit=r["profit"], kept=r["kept"], sold=r["sold"], late=r["late"])
    limits = {k:median(r[k]["invested"] for r in rows.values()) for k in ("train","test")}
    lower = [k for k,r in rows.items() if r["train"]["invested"] < limits["train"]]
    kept = [k for k in lower if rows[k]["train"]["matched"]>0]
    # All subsequent comparisons use the same selection including losses, reversals and exposure increases.
    names = {"all":list(rows),"lower":lower,"selected":kept}
    stats = {label:summarize([rows[k] for k in keys]) for label,keys in names.items()}
    return dict(rows=rows, limits=limits, stats=stats, selected=kept)


def watch_filter(report, original):
    ready = set(report["selected"])
    records = []
    for original_row in original:
        key = original_row["key"]
        r = report["rows"].get(key)
        entry = dict(key=key,number=original_row["number"])
        records.append(entry)
        if not r:
            entry["issue"] = "缺月帳戶"
            continue
        entry.update(train=key in ready, lower=r["test"]["invested"] < report["limits"]["test"],
                     ahead=r["test"]["matched"]>0, clean=not original_row["stale"] and not original_row["errors"],
                     money=min(r["kept"],r["sold"])>=0 and original_row["net"]>0, realized=original_row["net"])
        entry["keep"] = all(entry[x] for x in ("train","lower","ahead","clean","money"))
    return records


def main(job):
    source, data = base["latest"]()
    path = min((DEST/"evidence/positive-watch").glob("*.json.gz"))
    watch = base["read"](path)
    output = dict(source=source, watch=path.name, months={})
    for month,d in data["cohorts"].items():
        if not d["rows"]:
            continue
        job.update(current=month,force=True)
        r = output["months"][month] = selection(d)
        print(month,r["limits"],"基準淨利",d["benchmark_profit"],flush=True)
        for name,row in r["stats"].items():
            print(name,row,flush=True)
        if d["dates"][-1] == watch["start"]:
            records = output["checked"] = watch_filter(r,watch["rows"])
            print("首批",len(records),"缺",sum("issue" in x for x in records),
                  "前月符合",sum(bool(x.get("train")) for x in records),
                  "前後月符合",sum(bool(x.get("train") and x["lower"] and x["ahead"]) for x in records),
                  "未停更且正數", [x["number"] for x in records if x.get("keep")],flush=True)
    preserve(DEST,"exposure-selection",output)


if __name__ == "__main__":
    with JobLog(base["ROOT"]).start("低曝險與選股延續性","scripts/health-selection.py") as job:
        main(job)
