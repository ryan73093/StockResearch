"""2026-11-20 (使用者：繼續，還有什麼): the cash flow statement — year-to-date filings split into quarters, accruals and
cash profit, its own table and versions."""
import gzip
import json
from datetime import date

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from quant_platform.research import fundamentals
from quant_platform.research.fundamentals import (
    CASH_FACTORS, CASH_FILE, CASH_VERSIONS, FILE, build_cash, cash_factor_table, deadline, quarter_cash,
)

QUARTERS = [date(2024, 3, 31), date(2024, 6, 30), date(2024, 9, 30), date(2024, 12, 31), date(2025, 3, 31),
            date(2025, 6, 30)]
YEAR_TO_DATE = [10.0, 25.0, 45.0, 70.0, 20.0, 50.0]            # quarters of 10, 15, 20, 25, then 20, 30


def write_raw(history, code, values, item="CashFlowsFromOperatingActivities"):
    folder = history / "raw" / "finmind" / "TaiwanStockCashFlowsStatement"
    folder.mkdir(parents=True, exist_ok=True)
    rows = [{"date": quarter.isoformat(), "type": item, "value": value} for quarter, value in zip(QUARTERS, values)]
    (folder / f"{code}.json.gz").write_bytes(gzip.compress(json.dumps({"data": rows}).encode("utf-8")))


def write_statements(history, codes):
    rows = [{"code": code, "quarter": quarter, "available": deadline(quarter), "net_income": 12.0,
             "assets": 1000.0} for code in codes for quarter in QUARTERS]
    frame = pd.DataFrame(rows)
    path = history / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pandas(frame, preserve_index=False), path)


def test_the_year_to_date_filings_are_split_into_quarters(tmp_path):
    write_raw(tmp_path, "1101", YEAR_TO_DATE)
    write_raw(tmp_path, "1102", [10.0, 25.0, None, 70.0, 20.0, 50.0])          # September missing
    cash = quarter_cash(tmp_path / "raw" / "finmind")
    assert [cash[("1101", quarter)] for quarter in QUARTERS] == [10.0, 15.0, 20.0, 25.0, 20.0, 30.0]
    assert ("1102", QUARTERS[2]) not in cash and ("1102", QUARTERS[3]) not in cash     # no quarter before December
    assert cash[("1102", QUARTERS[1])] == 15.0


def test_accruals_and_cash_profit_by_hand_and_financials_left_out(tmp_path):
    write_raw(tmp_path, "1101", YEAR_TO_DATE)
    write_raw(tmp_path, "2882", YEAR_TO_DATE)
    write_statements(tmp_path, ["1101", "2882"])
    info = {"data": [{"stock_id": "1101", "industry_category": "水泥工業"},
                     {"stock_id": "2882", "industry_category": "金融保險"}]}
    (tmp_path / "raw" / "finmind" / "TaiwanStockInfo.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    result = build_cash(tmp_path, date(2026, 11, 20))
    table = pq.read_table(tmp_path / CASH_FILE).to_pandas()
    assert result == {"rows": 6, "versions_added": 0} and set(table["code"]) == {"1101"}
    factors = cash_factor_table(table).reset_index(drop=True)
    assert np.isnan(factors.loc[2, "cash_profit"])                              # three quarters only
    assert factors.loc[3, "cash_profit"] == pytest.approx(70 / 1000)
    assert factors.loc[3, "low_accruals"] == pytest.approx(-(48 - 70) / 1000)
    assert factors.loc[5, "cash_profit"] == pytest.approx((20 + 25 + 20 + 30) / 1000)
    assert set(CASH_FACTORS) <= set(factors.columns)


def test_a_restated_quarter_is_a_new_version_and_reaches_only_forward(tmp_path):
    write_raw(tmp_path, "1101", YEAR_TO_DATE)
    write_statements(tmp_path, ["1101"])
    build_cash(tmp_path, date(2026, 11, 20))
    write_raw(tmp_path, "1101", [10.0, 25.0, 45.0, 70.0, 20.0, 80.0])          # June 2025 restated
    assert build_cash(tmp_path, date(2026, 11, 25))["versions_added"] == 1
    kept = pq.read_table(tmp_path / CASH_VERSIONS).to_pandas()
    assert len(kept) == 7 and str(kept["seen"].max())[:10] == "2026-11-25"
    store = fundamentals.CashStore(tmp_path, [date(2026, 11, 24), date(2026, 11, 25)], ["1101.TW"])
    values = store.matrix("cash_profit")[0]
    assert values[0] == pytest.approx(95 / 1000) and values[1] == pytest.approx(125 / 1000)


def test_cash_factors_are_rule_factors_with_their_own_input():
    from quant_platform.research import categories, daily, model, scan

    for name in CASH_FACTORS:
        assert name in daily.RULE_FACTORS and name not in daily.FACTOR_LABELS and name in scan.SHORT
        assert (name in scan.signals()) == (name in scan.JUDGED_IN) and categories.FACTOR_FAMILY[name] == "營收財報"
    assert scan.JUDGED_IN[0] == "low_inventory_build"          # 2026-11-21: 強 and new; the others weak
    assert not set(CASH_FACTORS) & set(model.features())
    digests = daily.input_digests(fundamentals.Path("nowhere"), ["cash_profit"], False)
    assert "cash" in digests and "statements" not in digests


def test_net_financing_and_a_column_kept_from_now_on(tmp_path):
    """2026-11-20 (外部融資淨額): the financing cash flow split as the operating one; a versions file written before
    the column existed takes the values as first seen, and no row counts as revised for it."""
    write_raw(tmp_path, "1101", YEAR_TO_DATE)
    write_statements(tmp_path, ["1101"])
    build_cash(tmp_path, date(2026, 11, 20))
    old = pq.read_table(tmp_path / CASH_VERSIONS).to_pandas().drop(columns=["financing_cash"])
    old.to_parquet(tmp_path / CASH_VERSIONS, index=False)                     # as written before 20:4x
    folder = tmp_path / "raw" / "finmind" / "TaiwanStockCashFlowsStatement"
    rows = [{"date": quarter.isoformat(), "type": item, "value": value} for quarter, ytd, financing in
            zip(QUARTERS, YEAR_TO_DATE, [5.0, -5.0, 15.0, 40.0, 0.0, 10.0], strict=True)
            for item, value in (("CashFlowsFromOperatingActivities", ytd),
                                ("CashFlowsProvidedFromFinancingActivities", financing))]
    (folder / "1101.json.gz").write_bytes(gzip.compress(json.dumps({"data": rows}).encode("utf-8")))
    assert build_cash(tmp_path, date(2026, 11, 21))["versions_added"] == 0
    kept = pq.read_table(tmp_path / CASH_VERSIONS).to_pandas()
    assert list(kept["financing_cash"]) == [5.0, -10.0, 20.0, 25.0, 0.0, 10.0]
    factors = cash_factor_table(kept.drop(columns=["seen"])).reset_index(drop=True)
    assert factors.loc[3, "low_net_financing"] == pytest.approx(-40 / 1000)
    assert factors.loc[5, "low_net_financing"] == pytest.approx(-(20 + 25 + 0 + 10) / 1000)


def test_the_fscore_by_hand():
    """2026-11-20 (Piotroski F 分數): nine signals on four quarters against the same four a year before."""
    quarters = [date(2023, 3, 31), date(2023, 6, 30), date(2023, 9, 30), date(2023, 12, 31), date(2024, 3, 31),
                date(2024, 6, 30), date(2024, 9, 30), date(2024, 12, 31)]
    rows = []
    for number, quarter in enumerate(quarters):
        later = number >= 4
        rows.append({"code": "1101", "quarter": quarter, "available": deadline(quarter),
                     "net_income": 12.0 if later else 10.0, "assets": 1000.0, "operating_cash": 15.0,
                     "financing_cash": 0.0, "liabilities": 380.0 if later else 400.0,
                     "gross_profit": 33.0 if later else 30.0, "revenue": 110.0 if later else 100.0,
                     "current_assets": 300.0, "current_liabilities": 200.0 if later else 150.0,
                     "ordinary_share": 100.0})
    table = cash_factor_table(pd.DataFrame(rows)).reset_index(drop=True)
    assert np.isnan(table.loc[6, "fscore"])                                   # no year before: 4 of 9 known
    # ROA > 0, cash > 0, ROA up, cash > income, leverage down, shares not up, turnover up: 7; the margin is flat
    # (132 / 440 against 120 / 400) and the current ratio fell (2.0 → 1.5): 7 of 9
    assert table.loc[7, "fscore"] == pytest.approx(7.0)


def test_no_new_buy_in_the_fifth_with_the_least_cash_profit():
    from quant_platform.research import daily

    assert daily.VETO_FACTORS["c1"] == ("cash_profit",) and "c1" in daily.VETO_WORDS
    rule = daily.DailyRule(name="t", factors={"momentum_3": 1.0}, exclude="c1")
    assert "cash_profit" in daily.rule_inputs(rule)
    assert "cash" in daily.input_digests(fundamentals.Path("nowhere"), daily.rule_inputs(rule), False)
    # 2026-11-21 (第二步): 24 deep-learning rules cashveto never touched, the same veto
    assert len(set(daily.CASH_VETO_DEEP)) == 24 and not set(daily.CASH_VETO_DEEP) & set(daily.BETA_GUARD["深度學習"])
    assert daily.BATCHES["cashveto2"] is daily.cash_veto_deep_batch


def test_inventory_and_receivables_piled_up(tmp_path):
    """2026-11-20 (存貨與應收帳款增加): the "(increase) decrease" lines, year-to-date, split and summed over four
    quarters ÷ assets — a firm whose inventory grew ranks low."""
    write_statements(tmp_path, ["1101"])
    folder = tmp_path / "raw" / "finmind" / "TaiwanStockCashFlowsStatement"
    folder.mkdir(parents=True, exist_ok=True)
    rows = [{"date": quarter.isoformat(), "type": item, "value": value} for quarter, ytd, stock in
            zip(QUARTERS, YEAR_TO_DATE, [-10.0, -30.0, -30.0, -20.0, -5.0, -5.0], strict=True)
            for item, value in (("CashFlowsFromOperatingActivities", ytd), ("InventoryIncrease", stock),
                                ("ReceivableIncrease", -stock))]
    (folder / "1101.json.gz").write_bytes(gzip.compress(json.dumps({"data": rows}).encode("utf-8")))
    build_cash(tmp_path, date(2026, 11, 20))
    table = pq.read_table(tmp_path / CASH_FILE).to_pandas()
    assert list(table["inventory_cash"]) == [-10.0, -20.0, 0.0, 10.0, -5.0, 0.0]
    factors = cash_factor_table(table).reset_index(drop=True)
    assert factors.loc[3, "low_inventory_build"] == pytest.approx(-20 / 1000)       # 20 more inventory in 2024
    assert factors.loc[5, "low_inventory_build"] == pytest.approx((0 + 10 - 5 + 0) / 1000)
    assert factors.loc[5, "low_receivable_build"] == pytest.approx(-(0 + 10 - 5 + 0) / 1000)

def test_the_veto_reaches_the_rest_of_the_deep_learning_rules_on_both_lists(tmp_path):
    """2026-11-22 (第三步, written before the run): single deep-learning rules passing both lists, with cashveto2's
    criteria, less the 32 already done; nothing without the lists."""
    import json

    from quant_platform.research import daily
    from quant_platform.research.registry import TrialRegistry

    assert daily.BATCHES["cashveto3"] is daily.cash_veto_rest_batch
    assert daily.cash_veto_rest_trials(tmp_path) == []
    registry = TrialRegistry(tmp_path / "trials.jsonl")
    (tmp_path / "reports").mkdir()
    (tmp_path / "rolling").mkdir()
    specs = {"plain": {"factors": {"ml_deep2_top": 1.0}},
             "vetoed": {"factors": {"ml_deep2_top": 1.0}, "exclude": "h2"},
             "beta": {"factors": {"ml_deep2_top": 1.0, "low_beta_250": 1.0}},
             "filtered": {"factors": {"ml_deep2_top": 1.0}, "market_filter": "taiex_200"},
             "other": {"factors": {"momentum_3": 1.0}},
             "september": {"factors": {"ml_deep2_top": 1.0}, "top": 10}}
    rows, trials = {}, {}
    for name, spec in specs.items():
        rule = daily.DailyRule.model_validate({"name": name, **spec})
        record = registry.register(kind="candidate", period="recent", spec_hash=rule.rule_hash, spec_name=name,
                                   input_hash=rule.rule_hash, data_fingerprint="d", metrics={},
                                   report_file=f"{name}.json")
        (tmp_path / "reports" / f"{name}.json").write_text(json.dumps({"spec": rule.canonical()}), encoding="utf-8")
        rows[name] = {"rule_hash": rule.rule_hash, "passed": True, "spec": rule.canonical()}
        trials[name] = record.trial_id
    (tmp_path / "rolling" / "2026-09-30.json").write_text(json.dumps({"graded": list(rows.values())}), encoding="utf-8")
    (tmp_path / "rolling" / "2026-08-31.json").write_text(
        json.dumps({"graded": [row for name, row in rows.items() if name != "september"]}), encoding="utf-8")
    assert daily.cash_veto_rest_trials(tmp_path) == [trials["plain"]]


def test_the_structure_veto_on_the_rest_of_the_deep_rules_is_a_batch_and_a_flow():
    """2026-12-07 (docs/research/results.md「結構否決第三步」)."""
    from pathlib import Path

    from quant_platform.research import daily

    assert daily.BATCHES["smcveto3"] is daily.smc_veto_rest_batch
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"smcveto3"' in (root / name).read_text(encoding="utf-8-sig")
