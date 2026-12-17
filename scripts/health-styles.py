"""Predefined hold styles and stock sources, equal capital in each sleeve, one pooled liquidation."""
from argparse import Namespace
from itertools import combinations
import runpy
from pathlib import Path

from quant_platform.research import daily, stock_forward
from quant_platform.research.__main__ import RESEARCH, TrialRegistry, _daily
from quant_platform.research.blend import BlendRule, Sleeve
from quant_platform.research.evidence import preserve

design = runpy.run_path(str(Path(__file__).with_name("health-design.py")))
SOURCES = (("八區塊", {"block_equal":1.}), ("價格趨勢", {"trend_200":.5, "high_52w":.5}),
           ("低借券餘額", {"low_sbl_short":1.}))


def batch(base):
    if base.rule_hash != design["KEY"]:
        raise ValueError("原始帳戶條件不同")
    singles = []
    for source, factors in SOURCES:
        for label, style in daily.HOLDING_STYLES:
            singles.append(daily.DailyRule.model_validate({
                **base.model_dump(), **style, "factors":factors, "name":f"{source}・持有：{label}"}))
    mixes = [BlendRule(name=f"各半・{a.name}＋{b.name}", sleeves=(Sleeve(rule=a, share=.5), Sleeve(rule=b, share=.5)))
             for a,b in combinations(singles, 2)]
    rules = singles+mixes
    if len({r.rule_hash for r in rules}) != len(rules):
        raise ValueError("存在重複規則")
    return rules


def compare(a, b, combined):
    if len({(m["end"],m["since_2020_benchmark_sold_value"]) for m in (a,b,combined)}) != 1:
        raise ValueError("截止日或基準不同")
    return dict(cash=combined["since_2020_sold_value"]-max(m["since_2020_sold_value"] for m in (a,b)),
                drawdown=combined["max_drawdown"]-max(m["max_drawdown"] for m in (a,b)))


def summarize(rules, registered):
    rows = []
    for rule in rules:
        r = registered[rule.rule_hash]
        m = r.metrics
        row = dict(number=r.trial_id, key=r.spec_hash, report=r.report_file, name=rule.name,
                   tier=daily.tier(m)[0], sold=m["since_2020_sold_value"], bench=m["since_2020_benchmark_sold_value"],
                   dd=m["max_drawdown"], end=m["end"], group="single")
        if isinstance(rule, BlendRule):
            a,b = [s.rule for s in rule.sleeves]
            same_hold = (a.hold,a.min_hold) == (b.hold,b.min_hold)
            pair = [registered[x.rule_hash] for x in (a,b)]
            change = compare(pair[0].metrics,pair[1].metrics,m)
            row.update(group="hold" if a.factors==b.factors else ("source" if same_hold else "both"),
                       members=[p.trial_id for p in pair], change=change, improved=min(change.values())>0)
        rows.append(row)
    return rows


def main():
    spec = next(i["rule"] for i in stock_forward.StockForwardTracker(RESEARCH).tracked()
                if i["rule_hash"]==design["KEY"])
    rules = batch(daily.DailyRule.model_validate(spec))
    registry = TrialRegistry(RESEARCH / "trials.jsonl")
    existing = design["current"](registry)
    todo = [r for r in rules if r.rule_hash not in existing]
    print("總設計",len(rules),"新增",len(todo),flush=True)
    if todo:
        daily.BATCHES["healthstyles"] = lambda: todo
        try:
            failed = _daily(Namespace(name="healthstyles", no_half=True, broker="cathay",
                                      base=RESEARCH/"history"), registry)
        finally:
            del daily.BATCHES["healthstyles"]
        if failed:
            raise RuntimeError("未完成全部組合，請核對逐筆報告")
    rows = summarize(rules, design["current"](TrialRegistry(RESEARCH/"trials.jsonl")))
    print("同時優於兩成員的清算與回撤", [r["number"] for r in rows if r.get("improved")],flush=True)
    preserve(RESEARCH/"adoption/v1", "style-compare", dict(engine=daily.ENGINE_VERSION, rows=rows))


if __name__ == "__main__":
    main()
