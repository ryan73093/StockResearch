"""2026-12-07 (docs/research/results.md「不買成交值前 150 大」): the veto on the most-traded listed common stocks."""
from datetime import date
from pathlib import Path

import numpy as np

from quant_platform.research import categories, daily, pool
from quant_platform.research.daily import DailyRule
from tests.test_research_daily import MarketPanel, weekdays


def test_the_most_traded_common_stocks_are_marked_and_an_etf_or_an_unknown_one_is_not(monkeypatch):
    monkeypatch.setattr(daily, "HOT_VETO_COUNT", 2)

    class Panel:
        symbols = ["0050.TW", "1101.TW", "2330.TW", "2454.TW", "00878.TW", "9999.TW"]
        _cache: dict = {}

        def matrix(self, factor):
            assert factor == "liquidity"
            return np.array([[30.0, 30.0], [10.0, 21.0], [22.0, 22.0], [20.0, np.nan], [25.0, 25.0], [np.nan, np.nan]],
                            dtype=np.float32)

    panel = Panel()
    assert daily.FactorPanel.hot_vetoed(panel, 0) == {"2330.TW", "2454.TW"}      # the ETFs trade more: not stocks
    assert daily.FactorPanel.hot_vetoed(panel, 1) == {"2330.TW", "1101.TW"}      # 2454 has no value that day
    assert panel._cache["__hot__"].dtype == bool                                 # one matrix a panel, not a set a day


def test_the_veto_bars_a_new_buy_always_or_only_below_the_average():
    days = weekdays(date(2024, 1, 1), date(2024, 1, 12))
    script = {day: ["A", "B", "C", "D", "E", "F"] for day in days}

    class Hot(MarketPanel):
        above = True

        def hot_vetoed(self, position):
            return {"A"}

        def risk_on(self, position, kind="taiex_200"):
            return self.above

    def first_list(exclude: str, above: bool) -> list[str]:
        panel = Hot(days, script, "ABCDEF")
        panel.above = above
        rule = DailyRule(name="x", factors={"momentum_3": 1.0}, top=3, keep=1, check="weekly", exclude=exclude)
        return daily.daily_rankings(panel, rule, days[0], days[-1])[days[0]]

    assert first_list("none", True) == ["A", "B", "C"]
    assert first_list("q1", True) == ["B", "C", "D"] and first_list("q1", False) == ["B", "C", "D"]     # always
    assert first_list("q1b", True) == ["A", "B", "C"]                    # above the average: bought as usual
    assert first_list("q1b", False) == ["B", "C", "D"]                   # below it: barred


def test_the_veto_is_an_option_with_words_inputs_a_batch_and_a_flow():
    assert daily.HOT_VETOES == ("q1", "q1b") and daily.HOT_VETO_COUNT == 150
    for code in daily.HOT_VETOES:
        rule = DailyRule(name="x", factors={"momentum_3": 1.0}, exclude=code)
        assert rule.canonical()["exclude"] == code and daily.rule_inputs(rule) == ["momentum_3", "liquidity"]
        assert "成交值前 150 大" in daily.VETO_WORDS[code]
        assert any("成交值前 150 大" in trait for trait in categories.classify(rule.canonical())["traits"])
    assert "跌破 200 日均線" in daily.VETO_WORDS["q1b"] and pool is not None
    plain = DailyRule(name="甲｜持有：固定持有 20 天", factors={"momentum_3": 1.0})
    twin = daily.hot_veto_twin(plain.canonical(), 9, "q1b")
    assert twin.exclude == "q1b" and "（#9）" in twin.name and twin.name.startswith("甲・大盤跌破 200 日均線時不買成交值前 150 大")
    assert {**twin.canonical(), "name": "", "exclude": ""} == {**plain.canonical(), "name": "", "exclude": ""}
    assert daily.BATCHES["hotveto"] is daily.hot_veto_sample
    assert daily.HOT_VETO_DRAWN == "2026-12-07T16:09:30"      # a restart draws the pairs the first start drew
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"hotveto"' in (root / name).read_text(encoding="utf-8-sig")
