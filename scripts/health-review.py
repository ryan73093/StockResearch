"""Review registered results without running another search or ranking on the test months."""
import hashlib
import json
import runpy
from pathlib import Path

import numpy as np

from quant_platform.research import daily, downside, progress
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog
from quant_platform.research.registry import TrialRegistry

design = runpy.run_path(str(Path(__file__).with_name("health-design.py")))
ROOT = design["RESEARCH"]


def sensitivity(curve):
    months, rule, bench = downside.returns(curve)
    if months != sorted(months):
        raise ValueError("月序不符")
    keep = np.array([m >= progress.MONTHS_FROM for m in months])
    r, b = rule[keep], bench[keep]
    if len(r) < 2:
        raise ValueError("月資料不足")
    best = int(np.argmax(r-b))
    other = np.arange(len(r)) != best
    return dict(best=np.array(months)[keep][best].item(), n=len(r),
                compound=float((1+r).prod()-(1+b).prod()),
                without_best=float((1+r[other]).prod()-(1+b[other]).prod()))


def main():
    records = design["current"](TrialRegistry(ROOT / "trials.jsonl"))
    rows = []
    for rule in design["candidates"]():
        r = records[rule.rule_hash]
        raw = (ROOT/"reports"/r.report_file).read_bytes()
        body = json.loads(raw)
        if body["rule_hash"] != rule.rule_hash or body["engine"] != r.metrics["engine"]:
            raise ValueError("登錄與原報告不符")
        months = progress.market_months(ROOT, r.report_file)
        row = dict(number=r.trial_id, key=r.spec_hash, name=rule.name, sha=hashlib.sha256(raw).hexdigest(),
                   tier=daily.tier(r.metrics)[0], months=months, end=r.metrics["end"], drawdown=r.metrics["max_drawdown"],
                   sold=r.metrics["since_2020_sold_value"], bench=r.metrics["since_2020_benchmark_sold_value"],
                   **sensitivity(body["curve"]))
        rows.append(row)
        if row["tier"] in daily.PASSING_TIERS:
            print(row, flush=True)
    print("已核對", len(rows), "種設計", flush=True)
    preserve(ROOT/"adoption/v1", "design-review", dict(rows=rows))


if __name__ == "__main__":
    with JobLog(ROOT).start("低連動及組合回測逐項核對", "scripts/health-review.py"):
        main()
