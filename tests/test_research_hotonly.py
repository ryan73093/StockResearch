"""2026-12-10 (docs/research/results.md「新買的只從成交值前 150 大裡挑」): a new buy only among the most-traded listed
common stocks — the opposite of the veto "q1"."""
from datetime import date
from pathlib import Path

from quant_platform.research import categories, daily
from quant_platform.research.daily import DailyRule
from tests.test_research_daily import MarketPanel, weekdays


def test_a_new_buy_comes_only_from_the_most_traded():
    days = weekdays(date(2024, 1, 1), date(2024, 1, 12))
    script = {day: ["A", "B", "C", "D", "E", "F"] for day in days}

    class Hot(MarketPanel):
        def hot_vetoed(self, position):
            return {"B", "D", "E", "F"}

    def first_list(exclude: str) -> list[str]:
        rule = DailyRule(name="x", factors={"momentum_3": 1.0}, top=3, keep=1, check="weekly", exclude=exclude)
        return daily.daily_rankings(Hot(days, script, "ABCDEF"), rule, days[0], days[-1])[days[0]]

    assert first_list("none") == ["A", "B", "C"]
    assert first_list("q2") == ["B", "D", "E"]          # A and C are not among the most-traded: not bought
    assert first_list("q1") == ["A", "C"]               # the veto of 12/07 is the other side, unchanged


def test_the_twin_the_words_the_batch_and_the_flow():
    assert daily.HOT_ONLY == "q2" and daily.HOT_VETOES == ("q1", "q1b")
    plain = DailyRule(name="甲｜持有：固定持有 20 天", factors={"momentum_3": 1.0}, top=20)
    twin = daily.hot_veto_twin(plain.canonical(), 9, daily.HOT_ONLY)
    assert twin.exclude == "q2" and twin.name == "甲・只買成交值前 150 大（#9）｜持有：固定持有 20 天"
    assert {**twin.canonical(), "name": "", "exclude": "none"} == {**plain.canonical(), "name": "", "exclude": "none"}
    assert daily.rule_inputs(DailyRule(name="x", factors={"momentum_3": 1.0}, exclude="q2")) == ["momentum_3", "liquidity"]
    assert any("只從成交值前 150 大裡挑" in trait for trait in categories.classify(twin.canonical())["traits"])
    assert daily.BATCHES["hotonly"] is daily.hot_only_sample and daily.BATCHES["hotveto"] is daily.hot_veto_sample
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"hotonly"' in (root / name).read_text(encoding="utf-8-sig")
    flow = (root / "research-pipeline.ps1").read_text(encoding="utf-8-sig")
    assert '"daily", "--name", "hotonly", "--broker", "cathay", "--no-half"' in flow
