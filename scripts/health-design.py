"""D-077. Register stock-only variants through the regular daily research runner."""
from argparse import Namespace

from quant_platform.research import daily, stock_forward
from quant_platform.research.__main__ import RESEARCH, TrialRegistry, _daily
from quant_platform.research.blend import BLEND_VERSION, BlendRule, Sleeve

KEY = "d1fec1833afcd42d52aca7e6b3b3743893488e9e03b849ebee394b03eb86ef76"


def designs(base):
    if base.rule_hash != KEY or base.core:
        raise ValueError("原始設定與 #44937 不符")
    for word, style in daily.HOLDING_STYLES:
        for guard, scale in (("大盤減半", "taiex_half"), ("不減碼", "none")):
            for cap in (.4, .2):
                suffix = f"前 {base.top} 名、同業最多 {int(base.top*cap)} 檔、{guard}｜持有：{word}"

                def make(label, factors):
                    return daily.DailyRule.model_validate({
                        **base.model_dump(), **style, "industry_cap": cap, "vol_scale": scale,
                        "name": f"{label}・{suffix}", "factors": factors,
                    })

                core = make("八區塊", base.factors)
                defensive = make("低連動與低下跌連動", {"low_beta_250": .5, "low_down_beta_250": .5})
                yield core
                yield defensive
                yield make("八區塊與低下跌連動", {"block_equal": .5, "low_down_beta_250": .5})
                # The cap applies inside each sleeve only. Account-level concentration is measured after trading.
                yield BlendRule(name=f"八區塊與低連動各半・各自{suffix}",
                                sleeves=tuple(Sleeve(rule=r, share=.5) for r in (core, defensive)))


def current(registry):
    engines = (daily.ENGINE_VERSION, f"{daily.ENGINE_VERSION}+{BLEND_VERSION}")
    return {r.spec_hash: r for r in registry.records()
            if r.kind == "candidate" and r.period == "recent" and r.metrics.get("engine") in engines}


def candidates():
    spec = next(i["rule"] for i in stock_forward.StockForwardTracker(RESEARCH).tracked()
                if i["rule_hash"] == KEY)
    return list(designs(daily.DailyRule.model_validate(spec)))


def main():
    registry = TrialRegistry(RESEARCH / "trials.jsonl")
    existing = {k:r.trial_id for k,r in current(registry).items()}
    batch = candidates()
    if len({r.rule_hash for r in batch}) != len(batch) or KEY not in existing:
        raise ValueError("設計重複或缺原始對照")
    todo = []
    for rule in batch:
        if rule.rule_hash in existing:
            print("沿用同引擎對照", existing[rule.rule_hash], rule.name, flush=True)
        else:
            todo.append(rule)
    print("總設計", len(batch), "新增", len(todo), flush=True)
    if not todo:
        return 0
    daily.BATCHES["healthdesign"] = lambda: todo
    try:
        return _daily(Namespace(name="healthdesign", no_half=True, broker="cathay",
                                base=RESEARCH / "history"), registry)
    finally:
        del daily.BATCHES["healthdesign"]


if __name__ == "__main__":
    raise SystemExit(main())
