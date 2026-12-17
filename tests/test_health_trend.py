from datetime import date
from pathlib import Path
from types import SimpleNamespace
import runpy

import numpy as np
import pytest

from quant_platform.research import daily
from quant_platform.research.costs import CostModel

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
fills, tail, styles = [runpy.run_path(str(SCRIPTS/f"health-{name}.py")) for name in ("fills","tail","styles")]


def base():
    return daily.DailyRule(name="八區塊", factors={"block_equal":1.}, top=5, check="weekly",
                           keep=3, min_hold=20, industry_cap=.4, vol_scale="taiex_half", execution="split",
                           cooldown=20, eligibility="entry")


def test_designs_isolate_holding_and_source_without_mixing_cash():
    rules = styles["batch"](base())
    keys = {r.rule_hash for r in rules[:9]}
    assert fills["trend"]["TARGET"] in keys
    assert len({r.rule_hash for r in rules}) == len(rules) == 45
    pairs = set()
    for r in rules[9:]:
        assert not r.core and all(s.share==.5 and not s.rule.core for s in r.sleeves)
        members = frozenset(s.rule.rule_hash for s in r.sleeves)
        assert len(members)==2 and members<=keys
        pairs.add(members)
    assert len(pairs)==36
    assert all("持有" in r.name for r in rules)


def test_compare_requires_both_stronger_cash_and_shallower_drawdown():
    def m(value, dd):
        return dict(since_2020_sold_value=value, max_drawdown=dd, end="2026-10-31",
                    since_2020_benchmark_sold_value=200)
    a, b = m(240,-.3), m(220,-.1)
    out = styles["compare"](a,b,m(245,-.2))
    assert out["cash"]==5 and out["drawdown"]==pytest.approx(-.1)
    with pytest.raises(ValueError):
        styles["compare"](a,b,dict(a,end="2026-09-30"))


def test_styles_reporting_separates_pairs_and_counts_remaining_cases():
    from collections import Counter
    rules = styles["batch"](base())
    metrics = dict(since_2020_sold_value=100, max_drawdown=-.25, end="2026-10-31",
                   since_2020_benchmark_sold_value=99, reasons=["測試"])
    saved = {r.rule_hash:SimpleNamespace(metrics=metrics,trial_id=i,report_file="test",spec_hash=r.rule_hash)
             for i,r in enumerate(rules)}
    records = styles["summarize"](rules,saved)
    assert Counter(r["group"] for r in records)==dict(single=9, hold=9, source=9, both=18)
    assert not any(r.get("improved") for r in records)


def test_delay_uses_sessions_and_drops_out_of_window_decisions():
    dates = [date(2026,12,d) for d in (11,14,15)]
    signals = {dates[0]:["A"], dates[-1]:[]}
    assert fills["shift"](signals,dates,0)==signals
    assert fills["shift"](signals,dates,1)=={dates[1]:["A"]}
    assert fills["shift"](signals,dates,2)=={dates[2]:["A"]}
    with pytest.raises(ValueError):
        fills["shift"](signals,dates,-1)


def test_dry_market_does_not_turn_zero_into_infinite_capacity():
    from quant_platform.research.legacy_challenger import LegacyData
    data = LegacyData([1,2], {}, {"A":{1:10000,2:0}}, {}, {})
    changed = fills["capacity_data"](data,["A","B"],[1,2],.1)
    assert data.traded_value["A"][1]==10000
    assert changed.traded_value["A"][1]==1000
    assert 0 < changed.traded_value["A"][2] < 1
    assert 0 < changed.traded_value["B"][1] < 1


def test_bootstrap_keeps_series_together_and_includes_first_day_loss():
    result = tail["sample"]([-.1,.1],[-.1,.1],2,40)
    assert result["loss"]==1 and result["behind"]==0
    assert result["dd95"]==pytest.approx(.1)
    assert result["gain05"]==pytest.approx(-.01)
    with pytest.raises(ValueError):
        tail["sample"]([.2],[],1)


def test_missing_quotes_excluded_only_from_liquid_proceeds():
    day = dict(date="2026-12-16", cash=50, contributed=200, benchmark_value=200,
               holdings=[dict(code="A",units=5,close=20,value=100),dict(code="B",units=5,close=10,value=50)])
    missing = tail["missing_positions"](day,{"A":"2026-12-09","B":"2026-12-16"})
    assert set(missing)=={"A"}
    costs = CostModel(fee_rate=0,minimum_fee=0,slippage_bps=0,
                      tax_rates=tuple((k,0.) for k,v in CostModel().tax_rates))
    r = tail["marks"](day,costs,missing)
    assert r["cash_excluding_missing"]==100
    assert r["missing_haircut"]["gain"]==pytest.approx(-10)
    assert r["one"]["gain"]==pytest.approx(-15)
    assert r["one"]["bench"]==pytest.approx(-20)
    assert r["concentrated"]["gain"]==pytest.approx(-33)
    assert day["holdings"][0]["close"]==20


def test_same_day_orders_compete_for_one_auction():
    d = date(2026,12,15)
    orders = [dict(code=c,date=str(d),shares=6) for c in ("A","A","B","C","D")]
    auctions = {d:{"A":dict(shares=10,price=20),"B":dict(shares=0,price=None),"C":dict(shares=7,price=15)}}
    rows = tail["delayed_odd"](orders,auctions)
    assert [r["state"] for r in rows]==["short","no_trade","within","missing"]
    assert rows[0]["shares"]==12


def test_cofall_uses_the_smaller_loss_of_two_in_the_same_month():
    together = runpy.run_path(str(SCRIPTS/"health-cofall.py"))["together"]
    a = np.array([-.2, .3, -.1])
    b = np.array([-.1, -.1, .1])
    market = np.array([-.05, .1, -.2])
    r = together(a,b,market)
    assert (r["both"],r["in_falls"],r["below"],r["falls"]) == (1,1,1,2)
    assert r["shared_loss"] == pytest.approx(.1/3)
    with pytest.raises(ValueError):
        together(a,b[:-1],market)


def test_baseline_rejects_even_when_cash_matches_but_trade_is_missing(monkeypatch):
    day = dict(date="2026-12-16",value=120,cash=120,holdings=[],contributed=100,benchmark_value=110,
               trades_today=[dict(code="A",side="SELL",shares=1,price=20,fee=0,tax=0)])
    run = SimpleNamespace(days=[day["date"]], values=[120])
    costs = CostModel(fee_rate=0,minimum_fee=0,slippage_bps=0)
    monkeypatch.setattr(fills["sf"],"kept_by_day",lambda days,c:{day["date"]:dict(gain=20)})
    sold = fills["sf"].sell_all(day,costs)
    out = dict(gain=20,kept=20,ahead=sold["ahead"])
    with pytest.raises(ValueError):
        fills["verify"]([day],run,[],out,costs)
    trade = dict(day=day["date"],symbol="A.TW",side="SELL",shares=1,price=20,fee=0,tax=0)
    fills["verify"]([day],run,[trade],out,costs)
