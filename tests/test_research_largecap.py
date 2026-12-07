"""2026-12-07 (docs/research/results.md「只在市值前 150 大裡挑」): a passing rule's twin that picks only among the 150
largest listed stocks, the batch and the flow."""
from pathlib import Path

from quant_platform.research import daily
from quant_platform.research.daily import DailyRule


def test_the_twin_only_adds_the_limit_and_says_so_in_its_name():
    plain = DailyRule(name="甲｜持有：固定持有 20 天", factors={"momentum_3": 1.0}, top=20)
    twin = daily.large_cap_twin(plain.canonical(), 9)
    assert daily.LARGE_CAP_COUNT == 150 and twin.large_caps == 150
    assert twin.name == "甲・只在市值前 150 大裡挑（#9）｜持有：固定持有 20 天"
    assert {**twin.canonical(), "name": "", "large_caps": 0} == {**plain.canonical(), "name": "", "large_caps": 0}
    assert twin.rule_hash != plain.rule_hash and plain.canonical().get("large_caps", 0) == 0
    long = DailyRule(name="很" * 65 + "｜持有：固定持有 20 天", factors={"momentum_3": 1.0})
    assert len(daily.large_cap_twin(long.canonical(), 12345).name) <= 80


def test_the_batch_and_the_flow_are_there():
    assert daily.BATCHES["largecap150"] is daily.large_cap_sample and daily.BATCHES["largecap"] is daily.large_cap_batch
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"largecap150"' in (root / name).read_text(encoding="utf-8-sig")
    flow = (root / "research-pipeline.ps1").read_text(encoding="utf-8-sig")
    assert '"daily", "--name", "largecap150", "--broker", "cathay", "--no-half"' in flow
