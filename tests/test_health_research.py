import runpy
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
profit, bias, search = [runpy.run_path(str(SCRIPTS / f"health-{name}.py"))
                        for name in ("profit", "bias", "search")]


def test_separate_winners_and_losses_and_check_balance():
    profile = profit["profile"]
    r = profile({"a": 9, "b": 3, "c": -10}, 2)
    assert (r["top"], r["bottom"], r["without_best"], r["without_worst"]) == (.75, 1, -7, 12)
    assert profile({"a": -3}, -3)["top"] is None
    assert profile({}, 0)["bottom"] is None
    with pytest.raises(ValueError):
        profile({"a": -1}, 1)


def test_month_changes_use_cash_flows_and_both_liquidations():
    flows = [(date(2024, 12, 5), 100), (date(2025, 1, 6), 20)]
    def result(first, last):
        return SimpleNamespace(contributions=flows, sold_value=last,
                               counted_months={"2024-12": (0, first), "2025-01": (0, last)})
    bench = result(110, 125)
    account = result(119, 131)
    groups = profit["period_breakdown"](account, bench)
    assert groups["year"]["groups"] == {"2024": 9, "2025": -3}
    assert groups["market"]["groups"] == {"漲": 9, "跌": -3}
    assert groups["month"]["without_best"] == -3
    account.contributions = flows[:1]
    with pytest.raises(ValueError):
        profit["period_breakdown"](account, bench)


def test_sale_groups_net_across_same_industry_and_deposits(monkeypatch):
    trades = [dict(code=code, date=day, side=side, pnl=pnl) for code, day, side, pnl in [
        ("a", "2025-01-02", "BUY", None), ("a", "2025-01-02", "SELL", 10),
        ("b", "2025-01-03", "SELL", -8), ("c", "2025-01-03", "SELL", 3)]]
    monkeypatch.setattr(profit["stock_forward"], "explain_trades", lambda *args: (trades, {}))
    days = [dict(date="2025-01-02", contributed=100, benchmark_value=110),
            dict(date="2025-01-03", contributed=120, benchmark_value=125)]
    groups = profit["sale_breakdown"](days, {"a": "X", "b": "X"}, 5)
    assert groups["industry"]["groups"] == {"X": 2, "未分類": 3}
    assert groups["industry"]["top"] == .6
    assert groups["market"]["groups"] == {"漲": 10, "跌": -5}
    assert len(groups["trade"]["groups"]) == 3


def test_cash_includes_fees_distributions_and_end_sale():
    data = SimpleNamespace(last_close=lambda *args: 100)
    costs = SimpleNamespace(slippage_bps=100, fee=lambda amount: 1, tax=lambda *args: 2)
    events = [dict(symbol="a", side="BUY", price=85, shares=2, fee=1, tax=0),
              dict(symbol="a", side="SELL", price=90, shares=1, fee=1, tax=2),
              dict(symbol="a", side="REFUND", cash=4), dict(symbol="a", side="DIVIDEND", net=2)]
    assert profit["cash_by_symbol"](data, costs, events, {"a": 1}, None) == {"a": 18}


def test_block_samples_are_synchronous_reproducible_and_centered():
    run = bias["bootstrap"]
    x = np.arange(12, dtype=float)[:, None]
    r = run(x, 3, draws=200)[0]
    duplicated = run(np.repeat(x, 100, axis=1), 3, draws=200)
    for result in duplicated:
        for field in ("best", "null_median", "null95", "p"):
            assert result[field] == pytest.approx(r[field])
    assert run(np.ones((6, 2)), 3, draws=20)[0]["p"] == 1 / 21
    with pytest.raises(ValueError):
        run(np.array([[1], [np.nan]]), 2)


def test_ranking_never_splits_a_tie():
    rows = [dict(rank=x, value=2*x) for x in (1, 1, 2, 3, 4, 4)]
    result = search["contrast"](rows, "value")
    assert (result["top_n"], result["bottom_n"], result["difference"]) == (2, 2, 6)
    assert search["contrast"](rows[:1] * 10, "value") is None


def test_next_session_checks_all_original_accounts_including_dropouts(monkeypatch):
    monkeypatch.setattr(search["stock_forward"], "sell_all", lambda d, costs: {"ahead": d["gain"]})
    old = dict(date="2026-12-14", since="2026-11-01", engine="v1", liquidated=120, benchmark=80)
    reviewed = [dict(key=i, number=i, account=old) for i in range(5)]
    data = dict(reviewed=reviewed, count=5, end=old["date"], next="2026-12-15")
    records = {i: dict(date=data["next"], recorded_at="2026-12-15T14:00:00", since=old["since"],
                       late=False, daily_engine="v1", gain=50-i) for i in range(6)}
    following = search["following"]
    r = following(data, records, None)
    assert r["summary"]["top"] == 10 and r["summary"]["bottom"] == 6
    records[4]["late"] = True
    records[3]["since"] = "2026-11-02"
    del records[2]
    bad = following(data, records, None)
    assert bad["missing"] == 3 and bad["summary"] is None
    with pytest.raises(ValueError):
        following(dict(data, count=6), records, None)


def test_exact_rank_weights_and_tied_best():
    rows = [dict(rank=i, kept=i, sold=-i, both=False) for i in range(11)]
    random, ten, full = search["scale"](rows)
    assert random["kept"] == pytest.approx(5)
    # Out of eleven subsets of size ten, just one excludes the highest.
    assert ten["kept"] == pytest.approx(109 / 11)
    assert full["kept"] == 10
    rows[-2].update(rank=10, both=True)
    for result in search["scale"](rows)[1:]:
        assert result["kept"] == pytest.approx(9.5)
        assert result["both"] == pytest.approx(.5)
    assert search["scale"]([]) == []


def test_pool_rechecks_original_draws_and_isolates_failures():
    pool = runpy.run_path(str(SCRIPTS / "health-pool.py"))
    stats = dict(actual=103, contributed=100, samples=[99, 100], gap=3.5, missing=1, total=2)
    good = pool["reconcile"](stats, -10.25, -10, stats)
    result = pool["summarize"]([good, {"issue": "缺帳戶", "gap": 800}])
    assert result["total"] == 2 and result["valid"] == result["repeated"] == 1
    assert (result["profit"], result["ahead"], result["gap"]) == (3, -10.25, 3.5)
    with pytest.raises(ValueError):
        pool["reconcile"](stats, -10.25, -11, stats)
    with pytest.raises(ValueError):
        pool["reconcile"](stats, -10.25, -10, dict(stats, samples=[100, 99]))


def test_merge_same_symbol_before_liquidation_fees_and_check_old_draws():
    control = runpy.run_path(str(SCRIPTS / "health-control.py"))
    data = SimpleNamespace(last_close=lambda *args: 100)
    costs = SimpleNamespace(slippage_bps=0, fee=lambda amount: 1, tax=lambda *args: 0)
    books = [(20.0, {"2345.TW": 1}), (10.0, {"2345.TW": 2})]
    assert control["merged_cash"](data, costs, None, books) == 329
    pool = runpy.run_path(str(SCRIPTS / "health-pool.py"))
    prior = dict(actual=328, samples=[310, 315], total=3, missing=1)
    merged = dict(prior, actual=329, samples=[311, 316], split=prior, liquidation="merged")
    assert pool["reconcile"](merged, 1, 1, prior)["actual"] == 329
    assert pool["reconcile"](merged, 1, 1, merged)["repeated"]


def test_health_script_process_filters_require_the_project_and_parent():
    stop = (SCRIPTS / "stop-research.ps1").read_text(encoding="utf-8-sig")
    assert 'healthpool = "pool"' in stop and 'healthrecheck = "control"' in stop
    assert '$child.ExecutablePath -eq (Join-Path $root' in stop
    assert '$child.CreationDate -ge [datetime]$record.started_at' in stop
    assert '$child.CreationDate -le [datetime]$record.finished_at' in stop
    assert 'foreach ($child in $byParent[[int]$record.pid])' in stop
    assert '$child.CommandLine -match $stepPattern' in stop
    for name in ("healthprofit", "healthyears", "healthpool", "healthsearch", "healthbias", "healthrecheck"):
        for script in ("start-research.ps1", "research-pipeline.ps1"):
            assert f'"{name}"' in (SCRIPTS / script).read_text(encoding="utf-8-sig").splitlines()[0]
