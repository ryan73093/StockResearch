"""Reproduce the current generation only. Do not change the weekly random audit or the trial registry."""
from datetime import date
from pathlib import Path

from quant_platform.research import numbers, reproduce_check
from quant_platform.research.adoption import FIXED
from quant_platform.research.blend import BlendRule, evaluate_blend
from quant_platform.research.costs import broker_costs
from quant_platform.research.daily import evaluate
from quant_platform.research.rolling import panel
from quant_platform.research.windows2020 import same


def main():
    root = Path("instance/research")
    ids = numbers.numbers(root)
    wanted = {*FIXED, 11940, 28806, 12455, 28695, 12457}
    rows = {ids[r.spec_hash]: (r, rule) for r, rule in reproduce_check.pool(root) if ids.get(r.spec_hash) in wanted}
    worker, cache = {"base": str(root / "history"), "panels": {}}, {}
    for n in sorted(wanted):
        if n not in rows:
            print(n, "缺現版報告", flush=True)
            continue
        record, rule = rows[n]
        data, fp = panel(worker, rule.universe)
        run = evaluate_blend if isinstance(rule, BlendRule) else evaluate
        report = run(data, fp, rule, broker_costs("cathay"), cache, end=date.fromisoformat(record.metrics["end"]))
        actual, expected = report["strategy"]["final_value"], record.metrics["final_value"]
        print(n, record.trial_id, record.metrics["end"], record.data_fingerprint, "登錄", expected,
              "重算", actual, "相符" if same(actual, expected) else "不符", flush=True)


if __name__ == "__main__":
    main()
