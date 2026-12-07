"""2026-12-07 (docs/research/results.md「空頭防護第十七版」): the half guard that waits for TAIEX to stay below its
200-session average."""
from datetime import date
from pathlib import Path

import numpy as np

from quant_platform.research import categories, daily, pool
from quant_platform.research.daily import DailyRule, FactorPanel, Panel
from tests.test_research_daily import FREE, market, weekdays


def test_the_waiting_guard_halves_only_after_that_many_closes_in_a_row_below_the_average():
    days = weekdays(date(2023, 1, 2), date(2024, 6, 28))
    index = np.full(len(days), 100.0)
    index[250:253] = 90.0                     # three sessions below: a false break
    index[280:292] = 90.0                     # twelve sessions below
    data = market(days, {"1101.TW": {day: 10.0 for day in days}})
    fp = FactorPanel(Panel(data), market=index)

    def levels(scale: str) -> list[float]:
        rule = DailyRule(name="x", factors={"trend_200": 1.0}, vol_scale=scale)
        found = daily.exposure_schedule(data, fp, rule, FREE)
        return [found[day] for day in days]

    plain, five, ten = levels("taiex_half"), levels("taiex_half5"), levels("taiex_half10")
    half = daily.MARKET_HALF
    assert plain[250:253] == [half] * 3 and plain[280:292] == [half] * 12 and plain[253] == 1.0
    assert five[250:254] == [1.0] * 4                                   # the false break: nothing done
    assert five[280:284] == [1.0] * 4 and five[284:292] == [half] * 8 and five[292] == 1.0
    assert ten[280:289] == [1.0] * 9 and ten[289:292] == [half] * 3 and ten[292] == 1.0
    later = DailyRule(name="x", factors={"trend_200": 1.0}, vol_scale="taiex_half5", execution="next")
    moved = daily.exposure_schedule(data, fp, later, FREE)
    assert moved[days[284]] == 1.0 and moved[days[285]] == half       # filled a session later: so is the guard


def test_the_waiting_guards_are_options_with_words_a_batch_and_a_flow():
    assert daily.MARKET_WAIT == {"taiex_half5": 5, "taiex_half10": 10}
    assert all(name in daily.MARKET_SCALES and name in daily.BEAR_GUARDS for name in daily.MARKET_WAIT)
    assert "連續 5 個交易日" in pool.SCALE_WORDS["taiex_half5"] and "連續 10 個交易日" in pool.SCALE_WORDS["taiex_half10"]
    rule = DailyRule(name="x", factors={"trend_200": 1.0}, vol_scale="taiex_half5")
    assert rule.canonical()["vol_scale"] == "taiex_half5"
    assert "大盤跌破年線滿 5 天減碼一半" in categories.classify(rule.canonical())["traits"]
    plain = DailyRule(name="甲・加權指數跌破 200 日均線就減碼一半｜持有：固定持有 20 天", factors={"trend_200": 1.0},
                      vol_scale="taiex_half")
    twin = daily.wait_twin(plain.canonical(), 7, "taiex_half10")
    assert twin.vol_scale == "taiex_half10" and "連續 10 天" in twin.name and "（#7）" in twin.name
    assert {**twin.canonical(), "name": "", "vol_scale": ""} == {**plain.canonical(), "name": "", "vol_scale": ""}
    assert daily.BATCHES["bear17"] is daily.wait_twins_sample
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"bear17"' in (root / name).read_text(encoding="utf-8-sig")
