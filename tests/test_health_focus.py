from datetime import datetime
from pathlib import Path
import runpy
from types import SimpleNamespace

import numpy as np
import pytest

scripts = Path(__file__).resolve().parents[1] / "scripts"
focus, mix, design = [runpy.run_path(str(scripts/f"health-{name}.py")) for name in ("focus", "mix", "design")]


def test_focus_checks_version_and_liquidation():
    days = [dict(since="a", date="b", data_fingerprint="c", contributed=100)]
    peer = dict(since="a", date="b", fingerprint="c", actual=110, contributed=100, samples=[80, 90], gap=25)
    focus["reconcile"](peer, days, dict(cash_back=110))
    for bad in (dict(gap=26), dict(date="a"), dict(fingerprint="d"), dict(actual=120)):
        with pytest.raises(ValueError):
            focus["reconcile"]({**peer, **bad}, days, dict(cash_back=110))


def test_cost_stress_includes_both_sides_and_terminal_exit():
    costs = SimpleNamespace(slippage_bps=0, fee=lambda amount: 2)
    days = [dict(trades_today=[dict(shares=10,price=10,fee=1),dict(shares=4,price=12,fee=1)],
                 holdings=[dict(units=6,close=12)])]
    r = focus["stress"](days, costs, 20)
    assert r["turnover"] == 220 and r["double_fee"] == 16
    assert r["extra_bps"]["50"] == pytest.approx(18.9)


def fixture():
    rng = np.random.default_rng(7)
    rows = {str(i): dict(returns=rng.normal(0,.02,8).tolist(), weights=[.4]*8, late=0, profit=10, kept=5,
                         holdings={"a":.02*i+.01, "b":.98-.02*i}) for i in range(32)}
    return dict(rows=rows, bench=rng.normal(0,.01,8).tolist(), split=6,
                dates=["2026-09-30"]*6 + ["2026-10-07"]*3)


def test_selection_uses_only_first_month_and_no_future_sector_file():
    d = fixture()
    assert not mix["snapshot_ready"](d, datetime(2026,10,6))
    assert mix["snapshot_ready"](d, datetime(2026,9,29))
    sectors = {"a":"A", "b":"B"}
    first = mix["freeze"](d, sectors)
    for row in d["rows"].values():
        row["returns"][5:] = [.1]*3
        row["weights"][5:] = [0]*3
    second = mix["freeze"](d, sectors)
    for field in ("keys","industry","residual","beta","hhi"):
        np.testing.assert_array_equal(first[field], second[field])
    assert first["hhi"][0] == pytest.approx((.01**2+.98**2)/.99**2)
    with pytest.raises(ValueError):
        mix["freeze"](d, {"a":"A"})


def test_pairing_preserves_members_and_gain():
    d = fixture()
    result = mix["study"](d, {"a":"A","b":"B"}, trials=3)
    assert result["pairs"] == 15
    for run in result["runs"]:
        assert set(run) == {"random","industry","joint"}
        assert run["random"]["gain"] == pytest.approx(run["joint"]["gain"])
        assert run["industry"]["gain"] == pytest.approx(run["joint"]["gain"])


def test_design_is_stock_only_and_has_all_holds():
    base = design["daily"].DailyRule(name="舊標題", factors={"block_equal":1.}, top=5, check="weekly",
        keep=3, min_hold=20, industry_cap=.4, vol_scale="taiex_half", execution="split",
        cooldown=20, eligibility="entry")
    rules = list(design["designs"](base))
    assert len({r.rule_hash for r in rules}) == len(rules) == 48
    assert rules[0].rule_hash == design["KEY"]
    assert all(not r.core and "舊標題" not in r.name and "持有：" in r.name for r in rules)
    assert {(r.hold,r.min_hold) for r in rules if not hasattr(r,"sleeves")} == {
        ("days",0), ("days",20), ("trend",0)}
    with pytest.raises(ValueError):
        list(design["designs"](base.model_copy(update={"top":10})))


def test_risk_uses_stock_only_concentration_and_lagged_holdings():
    days = [dict(holdings=[dict(code="a",value=10),dict(code="b",value=30)]),
            dict(holdings=[]),dict(holdings=[dict(code="future",value=1)])]
    moves = dict(bench=[.1,-.1], returns=[.05,-.05], weights=[.5,0])
    result = focus["risk"](days, moves, {"a":"x","b":"y"})
    assert result["beta"] == pytest.approx(.5)
    assert result["hhi"] == pytest.approx(.625)
    assert result["drawdown"] == pytest.approx(.05)


def test_review_removes_same_month_and_net_deposits():
    review = runpy.run_path(str(scripts/"health-review.py"))
    result = review["sensitivity"]({"2020-09":[100,100,100], "2020-10":[150,120,110],
                                    "2020-11":[145,142,120]})
    assert result["best"] == "2020-10" and result["without_best"] == pytest.approx(-.2)
    assert result["compound"] == pytest.approx(.05)


def test_current_engine_accepts_blends_and_rejects_stale():
    version = design["daily"].ENGINE_VERSION
    records = [SimpleNamespace(spec_hash=k,kind="candidate",period="recent",metrics={"engine":v})
               for k,v in enumerate([version, version+"+"+design["BLEND_VERSION"], "old"])]
    assert list(design["current"](SimpleNamespace(records=lambda:records))) == [0,1]
