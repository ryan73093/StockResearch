"""2026-12-07 (docs/research/results.md「拿掉深度學習前一成」): a rule without the deep model's top-decile factor."""
from pathlib import Path

from quant_platform.research import daily
from quant_platform.research.daily import DailyRule


def test_the_twin_drops_only_that_factor_and_says_so_in_its_name():
    plain = DailyRule(name="掃描：近 52 週高＋深度模型2前一成：前 20 名｜持有：固定持有 20 天",
                      factors={"high_52w": 1.0, "ml_deep2_top": 1.0, "rsi_14": 0.5}, vol_scale="taiex_half")
    twin = daily.no_deep_twin(plain.canonical(), 12)
    assert dict(twin.factors) == {"high_52w": 1.0, "rsi_14": 0.5}             # the other weights as they were
    assert "拿掉深度學習前一成（#12）" in twin.name and "深度模型2前一成" not in twin.name
    assert {**twin.canonical(), "name": "", "factors": {}} == {**plain.canonical(), "name": "", "factors": {}}
    assert twin.rule_hash != plain.rule_hash


def test_a_rule_with_nothing_else_or_without_the_factor_has_no_twin():
    alone = DailyRule(name="x", factors={"ml_deep2_top": 1.0})
    without = DailyRule(name="x", factors={"high_52w": 1.0})
    assert daily.no_deep_twin(alone.canonical(), 1) is None and daily.no_deep_twin(without.canonical(), 1) is None


def test_the_batch_and_the_flow_exist():
    assert daily.BATCHES["nodeep"] is daily.no_deep_sample
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"nodeep"' in (root / name).read_text(encoding="utf-8-sig")
