"""2026-12-13 (使用者 12/11：業界還有沒有什麼新的技術): the twelve formulas a language model wrote, by hand and causal."""
from datetime import date, timedelta
from math import log
from pathlib import Path

import numpy as np
import pandas as pd

from quant_platform.research import categories, daily, model, scan
from quant_platform.research.chips import ChipStore
from quant_platform.research.daily import FactorPanel
from quant_platform.research.legacy_challenger import LegacyData
from quant_platform.research.llm_factors import CHIP_FACTORS, LLM_FACTORS
from quant_platform.research.stock_rules import Panel

DAYS = [day for day in (date(2023, 1, 2) + timedelta(days=n) for n in range(420)) if day.weekday() < 5]
SYMBOLS = ("1101.TW", "1102.TW", "1103.TW", "0050.TW")


def series():
    """1101 opens 2% above the close before and closes 1% above it (the gap is given back); 1102 opens 1.5% up and
    closes 0.5% above its open (the gap holds); 1103 does not move; 1101 trades twice as much in the last 20."""
    closes, opens, traded = {s: {} for s in SYMBOLS}, {s: {} for s in SYMBOLS}, {s: {} for s in SYMBOLS}
    last = {"1101.TW": 20.0, "1102.TW": 30.0, "1103.TW": 40.0, "0050.TW": 100.0}
    for n, day in enumerate(DAYS):
        steps = {"1101.TW": (1.02, 1.01), "1102.TW": (1.015, 1.015 * 1.005), "1103.TW": (1.0, 1.0),
                 "0050.TW": (1.0, 1.0)}
        for symbol, (gap, move) in steps.items():
            opens[symbol][day] = last[symbol] * gap if n else last[symbol]
            last[symbol] = last[symbol] * move if n else last[symbol]
            closes[symbol][day] = last[symbol]
            traded[symbol][day] = 4e7 if symbol == "1101.TW" and n >= len(DAYS) - 20 else 2e7
    return closes, opens, traded


def panel(closes, opens, traded, chips_root=None, market=None):
    data = LegacyData(sessions=DAYS[:len(next(iter(closes.values())))], closes=closes, factors={}, predictions={},
                      traded_value=traded, opens=opens)
    base = Panel(data)
    chips = ChipStore(chips_root, base.sessions, base.symbols, base.close) if chips_root else None
    return FactorPanel(base, {"1101": "水泥", "1102": "水泥", "1103": "水泥"}, chips, market)


def test_the_price_formulas_by_hand():
    closes, opens, traded = series()
    fp = panel(closes, opens, traded)
    row = fp.row
    assert abs(fp.matrix("llm_intraday_20")[row["1101.TW"], -1] - 20 * log(1.01 / 1.02)) < 1e-4
    assert abs(fp.matrix("llm_intraday_20")[row["1102.TW"], -1] - 20 * log(1.005)) < 1e-4
    assert abs(fp.matrix("llm_overnight_rev_20")[row["1101.TW"], -1] + 20 * log(1.02)) < 1e-4
    held = fp.matrix("llm_gap_hold_20")
    assert held[row["1101.TW"], -1] == 0 and held[row["1102.TW"], -1] == 20 and held[row["1103.TW"], -1] == 0
    flow = fp.matrix("llm_industry_flow_20")       # 1101's share of the industry's money: 2/4 lately, 1/3 + over 120
    near, far = 0.5, (100 * 2 + 20 * 4) / (100 * 6 + 20 * 8)
    assert abs(flow[row["1101.TW"], -1] - (near / far - 1)) < 1e-3 and flow[row["1103.TW"], -1] < 0
    steady = fp.matrix("llm_turnover_steady_60")
    assert steady[row["1103.TW"], -1] == 0 and steady[row["1101.TW"], -1] < 0      # constant money traded is steadiest


def test_holding_up_on_the_index_down_days_is_the_excess_on_those_days_only():
    closes, opens, traded = series()
    level, path = 100.0, []
    for n in range(len(DAYS)):
        level *= (0.99 if n % 2 else 1.0 / 0.99) if n else 1.0
        path.append(level)
    fp = panel(closes, opens, traded, market=np.array(path))
    hold = fp.matrix("llm_down_market_hold_60")
    # 1103 never moves: on a day the index falls 1% it is 1 point better
    assert abs(hold[fp.row["1103.TW"], -1] - 0.01) < 1e-6


def test_the_price_formulas_do_not_read_later_sessions():
    closes, opens, traded = series()
    fp = panel(closes, opens, traded)
    later = {symbol: {**values, **{day: 1.0 for day in DAYS[-15:]}} for symbol, values in closes.items()}
    moved = panel(later, opens, {s: {**v, **{day: 9e9 for day in DAYS[-15:]}} for s, v in traded.items()})
    at = len(DAYS) - 16
    for name in sorted(set(LLM_FACTORS) - set(CHIP_FACTORS) - {"llm_down_market_hold_60"}):
        assert np.allclose(fp.matrix(name)[:, at], moved.matrix(name)[:, at], equal_nan=True), name


def chip_tables(root: Path) -> None:
    (root / "chips").mkdir(parents=True)
    rows, flows, margins = [], [], []
    for n, day in enumerate(DAYS):
        for code in ("1101", "1102", "1103", "1104"):          # 1104: chip rows long before it has a listed price
            rows.append({"date": day, "code": code, "ForeignInvestmentSharesRatio": {"1101": 0.01 * n ** 2 / 100,
                         "1102": 0.01 * n, "1103": 5.0, "1104": 1.0}[code], "NumberOfSharesIssued": 1e8})
            sign = {"1101": 1, "1102": -1, "1103": 1 if n % 2 else -1, "1104": 1}[code]
            flows.append({"date": day, "code": code, "foreign_net": 1000.0 * sign, "trust_net": 500.0 * sign})
            margins.append({"date": day, "code": code, "MarginPurchaseTodayBalance": {"1101": 1000.0 - n,
                            "1102": 1000.0 + n, "1103": 1000.0, "1104": 5000.0 - 10 * n}[code]})
    pd.DataFrame(rows).to_parquet(root / "chips" / "TaiwanStockShareholding.parquet")
    pd.DataFrame(flows).to_parquet(root / "chips" / "TaiwanStockInstitutionalInvestorsBuySell.parquet")
    pd.DataFrame(margins).to_parquet(root / "chips" / "TaiwanStockMarginPurchaseShortSale.parquet")


def test_the_chip_formulas_by_hand_and_from_the_session_before(tmp_path):
    chip_tables(tmp_path)
    closes, opens, traded = series()
    fp = panel(closes, opens, traded, chips_root=tmp_path)
    row = fp.row
    agree = fp.matrix("llm_inst_agree_20")
    assert agree[row["1101.TW"], -1] == 20 and agree[row["1102.TW"], -1] == -20 and agree[row["1103.TW"], -1] == 0
    accel = fp.matrix("llm_foreign_accel_20")      # a ratio growing as n squared accelerates; a straight line does not
    assert accel[row["1101.TW"], -1] > 0 and abs(accel[row["1102.TW"], -1]) < 1e-6
    quiet = fp.matrix("llm_quiet_accum_60")        # 1101: bought most but moved; 1103 bought nothing and moved nothing
    assert np.isfinite(quiet[row["1101.TW"], -1]) and quiet[row["1102.TW"], -1] < quiet[row["1101.TW"], -1]
    exit_ = fp.matrix("llm_retail_exit_20")        # 1101 rises while its margin balance shrinks: both ranks highest
    assert exit_[row["1101.TW"], -1] == np.nanmax(exit_[:, -1])
    dip = fp.matrix("llm_inst_dip_buy_20")         # no stock fell: nothing bought on a down day
    assert [dip[row[symbol], -1] for symbol in ("1101.TW", "1102.TW", "1103.TW")] == [0, 0, 0]
    cut = ChipStore(tmp_path, fp.sessions, fp.symbols, fp.panel.close, until=DAYS[-30])
    early = FactorPanel(fp.panel, fp.industries, cut, None)
    at = len(DAYS) - 30
    for name in CHIP_FACTORS:
        assert np.allclose(fp.matrix(name)[:, at], early.matrix(name)[:, at], equal_nan=True), name


def test_the_language_models_factors_are_rule_factors_held_out_of_the_searches_until_judged():
    names = set(LLM_FACTORS)
    assert len(names) == 12 and all(name.startswith("llm_") for name in names)
    assert names <= set(daily.RULE_FACTORS) and not names & set(daily.FACTOR_LABELS)
    assert names <= set(scan.LEFT_OUT) and names <= set(scan.SHORT) and not names & set(model.features())
    assert all(name in categories.FACTOR_FAMILY for name in names)
    assert all(text.startswith("語言模型提的") for text in LLM_FACTORS.values())
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"llmfactors"' in (root / name).read_text(encoding="utf-8-sig")


def test_a_stock_without_a_listed_price_yet_does_not_move_the_others_places(tmp_path):
    """The truncation check drops a stock with no price by the cut; its chip rows must not have counted before."""
    chip_tables(tmp_path)
    closes, opens, traded = series()
    late = {**closes, "1104.TW": {day: 50.0 for day in DAYS[-10:]}}
    with_it = panel(late, {**opens, "1104.TW": {day: 50.0 for day in DAYS[-10:]}},
                    {**traded, "1104.TW": {day: 2e7 for day in DAYS[-10:]}}, chips_root=tmp_path)
    without = panel(closes, opens, traded, chips_root=tmp_path)
    at = len(DAYS) - 30
    for name in ("llm_retail_exit_20", "llm_quiet_accum_60", "llm_volume_high_250"):
        for symbol in ("1101.TW", "1102.TW", "1103.TW"):
            a, b = with_it.matrix(name)[with_it.row[symbol], at], without.matrix(name)[without.row[symbol], at]
            assert (np.isnan(a) and np.isnan(b)) or abs(a - b) < 1e-9, (name, symbol)


def test_the_strength_analysis_measures_every_named_factor_or_refuses():
    import pytest

    from quant_platform.research.factors import known

    labels = {"a": "甲", "llm_gap_hold_20": "跳空守住"}
    assert known(["llm_gap_hold_20", "a"], labels) == ["llm_gap_hold_20", "a"]
    with pytest.raises(ValueError, match="llm_x"):
        known(["a", "llm_x"], labels)
    assert known(None, labels) == list(daily.FACTOR_LABELS)
