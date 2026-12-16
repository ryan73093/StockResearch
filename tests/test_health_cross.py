from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import runpy
import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
cross, drivers, spread, selection = [runpy.run_path(str(SCRIPTS / f"health-{name}.py"))
                                     for name in ("cross","drivers","spread","selection")]


def test_index_prefers_newest_version_without_mixing_accounts(tmp_path):
    a, b = tmp_path/"archive", tmp_path/"live"
    def record(since, day):
        return (json.dumps(dict(rule_hash="abc",since=since,date=day))+"\n").encode()
    a.write_bytes(record("A","1")+record("A","2")+record("B","2"))
    b.write_bytes(record("A","2"))
    refs = cross["index"]([a,b],{"A":{"abc"}})
    assert list(refs) == [("A","abc")]
    assert refs["A","abc"] == {"1":(0,0),"2":(1,0)}


def test_returns_keep_previous_close_across_deposit():
    assert cross["rates"]([100,110,141],[100,100,120]) == pytest.approx([.1,.1])


def test_half_dollar_uses_original_sell_all_rounding(monkeypatch):
    sf = cross["sf"]
    days = [dict(date=x, value=100, benchmark_value=100, contributed=100, cash=15,
                 holdings=[],late=False) for x in ("a","b")]
    held = dict(sessions=2,start="a",end="b",value=100,benchmark_value=100,contributed=100,
                money_date="b",ahead_kept=-4,ahead_sold=-2,from_records=True)
    monkeypatch.setattr(sf,"_counted_days",lambda records,costs:{
        d:dict(value=96,benchmark_value=100,sold_value=98.500000001) for d in records})
    monkeypatch.setattr(sf,"sell_all",lambda *a:dict(ahead=-1.500000001))
    r,_ = cross["extract"](days,held,["a","b"],1,None)
    assert r["sold"] == -1.500000001
    with pytest.raises(ValueError):
        cross["extract"](days,held,["a","c"],1,None)
    with pytest.raises(ValueError):
        cross["extract"](days,dict(held,ahead_sold=-1),["a","b"],1,None)


def test_sector_cash_matches_with_trade_tax_and_distribution():
    trades = [dict(code="a",side="SELL",shares=1,price=12,fee=1,tax=1),
              dict(code="b",side="BUY",shares=2,price=5,fee=1,tax=0)]
    args = (Counter(a=9),Counter(b=13),trades,3,dict(a="X",b="Y"))
    result = drivers["sector_change"](*args,6)
    assert result == {"X":1,"Y":2,"股利及退還":3,"尾差":0}
    with pytest.raises(ValueError):
        drivers["sector_change"](*args,7)


def test_industry_uses_only_information_before_start():
    raw = json.dumps(dict(data=[dict(date=d,type="twse",industry_category=s,stock_id="a")
                                for d,s in [("2026-11-01","new"),("2026-10-30","old")]]))
    assert drivers["industry"](raw,"2026-11-01") == {"a":"old"}


def test_slope_is_estimated_before_test_data():
    market = np.array([.01,-.01,.02,-.02])
    y = np.array([market*.5,market*.5])
    y[:,2:] *= 3
    r = drivers["market_effect"](y,market,np.ones_like(y),2)
    assert r["beta"] == pytest.approx(.5)
    assert r["residual"]["volatility"] == pytest.approx(np.std(market[2:],ddof=1))


def test_static_pair_is_not_daily_rebalanced():
    m = spread["evaluate"](np.array([[1.,-.5]]),np.array([[0.,0.]]),np.array([0.,0.]))
    assert m["gain"][0] == pytest.approx(0)
    assert m["drawdown"][0] == pytest.approx(1/3)


def test_pair_selection_does_not_see_later_returns():
    data = dict(split=4,bench=[0]*5,rows={})
    for i in range(20):
        data["rows"][str(i)] = dict(returns=[.01*i,-.01,.01,.1,.2],weights=[i/20]*5,holdings={str(i):.4})
    first = spread["freeze"](data)
    assert len(first[1]) == 20
    assert all(x["owner"] != x["low"] for x in first[1])
    for row in data["rows"].values():
        row["returns"][3:] = [-.21,.02]
        row["weights"][3:] = [1,1]
    assert spread["freeze"](data) == first


def test_matched_benchmark_retains_losers_and_exposure_changes():
    data = dict(split=3, bench=[-.1,.1,.1,-.1],rows={})
    for i in range(4):
        data["rows"][str(i)] = dict(returns=[0,.02,-.2,0],weights=[.1+i/10]*2+[1.,1.],
                                    profit=-20,kept=-5,sold=-4,late=3)
    r = selection["selection"](data)
    assert r["selected"] == ["0","1"]
    assert r["stats"]["selected"]["positive"] == 0
    assert r["stats"]["selected"]["invested"] == 1
    assert selection["measure"]([-.05,.05],[.5,.5],[-.1,.1])["matched"] == pytest.approx(0)


def test_missing_and_stale_never_join_watch():
    r = dict(selected=["a"],limits=dict(test=.5),
             rows=dict(a=dict(test=dict(invested=.4,matched=.2),kept=1,sold=2)))
    original = [dict(key=k,number=i,stale=True,errors=0,net=1) for i,k in enumerate("ab")]
    out = selection["watch_filter"](r,original)
    assert not out[0]["keep"] and "issue" in out[1]


def test_research_entries_registered():
    for stem in ("cross","selection","drivers","spread","robust","versions"):
        for script in ("start-research.ps1","research-pipeline.ps1","stop-research.ps1"):
            assert "health"+stem in (SCRIPTS / script).read_text(encoding="utf-8-sig")


def test_original_version_cannot_be_replaced_with_a_later_replay():
    available = runpy.run_path(str(SCRIPTS / "health-versions.py"))["available"]
    cutoff = datetime.fromisoformat("2026-10-30T20:35:11+00:00")
    record = dict(recorded_at="2026-10-31T04:35:10")
    assert available(record, cutoff)
    assert not available(dict(record, archived_at="2026-10-31T04:35:11+08:00"), cutoff)
    assert not available(dict(recorded_at="2026-10-31T04:35:12+08:00"), cutoff)


def test_disjoint_matching_changes_only_pairs_not_the_available_strategies():
    pair = runpy.run_path(str(SCRIPTS / "health-robust.py"))["disjoint"]
    matrix = np.ones((9,9))
    random, low = pair(matrix, 42)
    assert len(random) == len(low) == 4
    assert len(set(low.flatten())) == 8
    assert set(random.flatten()) == set(low.flatten())
    assert np.array_equal(random, low)


def test_day_removed_from_both_paths():
    leave = runpy.run_path(str(SCRIPTS / "health-robust.py"))["leave_one"]
    item = leave([.1,-.1],[.5,0],[.1,-.1])
    assert item["minimum"] == pytest.approx(-.1)
    assert item["maximum"] == pytest.approx(.05)
    assert item["removed"] == 0 and item["nonpositive"] == 1
