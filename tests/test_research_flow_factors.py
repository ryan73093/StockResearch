"""2026-12-11 (使用者：再繼續尋找其他方向): the five readings found on the web, by hand and from what was known."""
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from quant_platform.research import categories, daily, model, scan
from quant_platform.research.chips import ChipStore
from quant_platform.research.daily import FactorPanel
from quant_platform.research.legacy_challenger import LegacyData
from quant_platform.research.stock_rules import Panel


def weekdays(start, end):
    days, day = [], start
    while day <= end:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days


def test_the_buying_streak_counts_sessions_in_a_row_and_stops_at_the_cap():
    net = np.array([[np.nan, 5.0], [1.0, 2.0], [2.0, -1.0], [3.0, 0.0], [4.0, 7.0]])
    streak = daily.buying_streak(net, cap=3)
    assert np.isnan(streak[0, 0]) and streak[1:, 0].tolist() == [1.0, 2.0, 3.0, 3.0]      # not known, then capped at 3
    assert streak[:, 1].tolist() == [1.0, 2.0, 0.0, 0.0, 1.0]                              # a sale and a zero end it


def test_the_signed_volume_is_the_up_days_share_of_the_money_traded_and_causal():
    days = weekdays(date(2023, 1, 2), date(2023, 12, 29))
    rising = [20 * 1.002 ** n for n in range(len(days))]                                   # up every session
    mixed = [20 * (1.02 if n % 2 else 1.0) for n in range(len(days))]                      # up, down, up...
    closes = {"1101.TW": dict(zip(days, rising)), "1102.TW": dict(zip(days, mixed)), "0050.TW": {day: 100.0 for day in days}}

    def panel(series):
        return FactorPanel(Panel(LegacyData(sessions=days, closes=series, factors={}, predictions={},
                                            traded_value={s: {day: 5e7 for day in days} for s in series})))

    fp = panel(closes)
    values = fp.matrix("signed_volume_120")
    assert values[fp.row["1101.TW"], -1] == 1.0 and abs(values[fp.row["1102.TW"], -1]) < 0.02
    assert np.isnan(values[fp.row["1101.TW"], 60])                                          # under 80 sessions behind it
    later = {symbol: {**series, **{day: 1.0 for day in days[-10:]}} for symbol, series in closes.items()}
    at = len(days) - 11
    assert np.allclose(values[:, at], panel(later).matrix("signed_volume_120")[:, at], equal_nan=True)


def test_the_late_part_of_a_disposition_counts_from_its_middle_to_the_session_before_its_last(tmp_path):
    days = weekdays(date(2024, 1, 1), date(2024, 3, 29))
    (tmp_path / "chips").mkdir()
    pd.DataFrame([
        {"date": date(2024, 1, 2), "code": "9999", "start": date(2024, 1, 3), "end": date(2024, 1, 4), "order": 1},
        {"date": date(2024, 2, 5), "code": "1760", "start": date(2024, 2, 6), "end": date(2024, 2, 19), "order": 2},
    ]).to_parquet(tmp_path / "chips" / "AlertDisposition.parquet")
    chips = ChipStore(tmp_path, days, ["1760.TW", "1101.TW"], np.full((2, len(days)), 50.0))
    late = chips.disposition_late()
    at = {day: index for index, day in enumerate(days)}
    assert np.isnan(late[:, at[date(2024, 1, 2)]]).all() and late[0, at[date(2024, 1, 3)]] == 0   # the table's first day
    # ten sessions 2/6..2/19: the second five are 2/13..2/19, and the last one is left out
    assert late[0, at[date(2024, 2, 12)]] == 0 and late[0, at[date(2024, 2, 13)]] == 2
    assert late[0, at[date(2024, 2, 16)]] == 2 and late[0, at[date(2024, 2, 19)]] == 0
    assert np.nanmax(late[1]) == 0
    cut = ChipStore(tmp_path, days, ["1760.TW", "1101.TW"], np.full((2, len(days)), 50.0), until=date(2024, 2, 5))
    assert np.nanmax(cut.disposition_late()) == 0                                           # not announced yet
    short = ChipStore(tmp_path, days[:at[date(2024, 2, 14)] + 1], ["1760.TW", "1101.TW"], np.full((2, at[date(2024, 2, 14)] + 1), 50.0))
    assert np.array_equal(short.disposition_late(), late[:, :at[date(2024, 2, 14)] + 1], equal_nan=True)   # later sessions not there yet


def test_the_flow_factors_are_rule_factors_held_out_of_the_searches_until_judged():
    names = set(daily.FLOW_FACTORS)
    assert names == {"signed_volume_120", "hot_momentum_20", "trust_streak_10", "foreign_streak_10", "disposition_late"}
    assert names <= set(daily.RULE_FACTORS) and not names & set(daily.FACTOR_LABELS)
    assert names <= set(scan.LEFT_OUT) and names <= set(scan.SHORT) and not names & set(model.features())
    assert all(name in categories.FACTOR_FAMILY for name in names)
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"flowfactors"' in (root / name).read_text(encoding="utf-8-sig")


def test_the_rules_of_the_two_that_passed_are_fifteen_in_three_frames():
    rules = daily.BATCHES["flowrules"]()
    assert len(rules) == 15 and len({rule.name for rule in rules}) == 15
    assert all(set(rule.factors) <= {"signed_volume_120", "trust_streak_10", "ml_deep2"} and rule.min_hold == 0 for rule in rules)
    assert sum(rule.execution == "split" for rule in rules) == 5 and sum(rule.weighting == "inverse_vol" for rule in rules) == 5
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"flowrules"' in (root / name).read_text(encoding="utf-8-sig")
