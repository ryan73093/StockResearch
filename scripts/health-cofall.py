"""Read the registered components only. No synthetic trades or portfolio returns."""
import hashlib
import json
import runpy
from pathlib import Path

import numpy as np

from quant_platform.research import daily, downside, progress, stock_forward
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog
from quant_platform.research.registry import TrialRegistry

styles = runpy.run_path(str(Path(__file__).with_name("health-styles.py")))
design = styles["design"]
ROOT = design["RESEARCH"]


def together(left, right, market):
    if left.shape != right.shape or right.shape != market.shape or not np.isfinite([left,right,market]).all():
        raise ValueError("月資料不一致")
    down = market < 0
    both = (left<0) & (right<0)
    if not down.any():
        raise ValueError("缺下跌月份")
    return dict(both=int(both.sum()), below=int(((left<market)&(right<market)).sum()),
                in_falls=int(both[down].sum()), falls=int(down.sum()),
                shared_loss=float(np.minimum(np.maximum(-left,0),np.maximum(-right,0)).mean()),
                worst_shared=float(np.maximum(0,-np.maximum(left,right)).max()))


def main():
    base = next(i["rule"] for i in stock_forward.StockForwardTracker(ROOT).tracked()
                if i["rule_hash"]==design["KEY"])
    rules = styles["batch"](daily.DailyRule.model_validate(base))
    records = design["current"](TrialRegistry(ROOT/"trials.jsonl"))
    paths, inputs, months, bench = {}, {}, None, None
    for rule in rules[:9]:
        r = records[rule.rule_hash]
        raw = (ROOT/"reports"/r.report_file).read_bytes()
        body = json.loads(raw)
        if body["rule_hash"] != r.spec_hash or body["engine"] != daily.ENGINE_VERSION:
            raise ValueError("報告與登錄不同")
        stamps, y, b = downside.returns(body["curve"])
        keep = np.array([m>=progress.MONTHS_FROM for m in stamps])
        dates = np.array(stamps)[keep].tolist()
        if months is not None and (dates!=months or not np.array_equal(bench,b[keep])):
            raise ValueError("月份或 0050 對照不同")
        months, bench = dates, b[keep]
        paths[r.spec_hash] = y[keep]
        inputs[r.spec_hash] = dict(trial=r.trial_id, name=rule.name, sha=hashlib.sha256(raw).hexdigest())
    pairs = []
    for combo in rules[9:]:
        a,b = [s.rule for s in combo.sleeves]
        same = (a.hold,a.min_hold)==(b.hold,b.min_hold)
        group = "hold" if a.factors==b.factors else ("source" if same else "both")
        ids = [inputs[r.rule_hash]["trial"] for r in (a,b)]
        pairs.append(dict(group=group, members=ids, key=combo.rule_hash,
                          **together(paths[a.rule_hash],paths[b.rule_hash],bench)))
    print("月份",len(months),"下跌",int((bench<0).sum()),flush=True)
    for name in ("hold","source","both"):
        rows = [r for r in pairs if r["group"]==name]
        print(name,len(rows),{k:float(np.median([r[k] for r in rows]))
                              for k in ("both","below","in_falls","shared_loss","worst_shared")},flush=True)
    preserve(ROOT/"adoption/v1","style-risk",dict(months=months,inputs=inputs,pairs=pairs))


if __name__ == "__main__":
    with JobLog(ROOT).start("持有與來源組合的共同虧損", "scripts/health-cofall.py"):
        main()
