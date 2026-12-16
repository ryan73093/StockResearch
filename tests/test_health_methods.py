import gzip
import json
from pathlib import Path
import runpy

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
risk, methods, stress = [runpy.run_path(str(SCRIPTS / f"health-{x}.py")) for x in ("risk", "methods", "stress")]


def test_window_scores_ignore_early_data():
    one = dict(win_ratio=.7, worst_excess=-.1)
    three = dict(median_excess=.2)
    windows = {"1y": {"win_ratio": .5, "since_2020": one}, "3y": {"since_2020": three}}
    assert methods["scores"](dict(since_2020_excess=2, windows=windows, max_drawdown=-.3)) == dict(
        excess=2, win=.7, typical=.2, worst=-.1, drawdown=-.3)


def test_same_pool_ties_and_no_post_cutoff_information_in_scores():
    rows = [dict(key=i, lower=-i, sold=i, kept=-i, both=i==0, per_dollar=-i/100,
                 scores=dict(excess=i, win=min(i, 7), typical=i, worst=i, drawdown=-i)) for i in range(10)]
    compare = methods["compare"]
    out = compare(rows)
    assert out["excess"]["keys"] == [9] and out["drawdown"]["keys"] == [0]
    assert out["win"]["keys"] == [7, 8, 9] and out["win"]["lower"] == -8
    assert out["pool"]["both"] == 1 and out["combined"]["keys"] == [9]
    rows[-1]["lower"] = -1000
    assert compare(rows)["combined"]["keys"] == [9]
    rows[-1]["scores"]["excess"] = np.nan
    with pytest.raises(ValueError):
        compare(rows)


def test_old_search_does_not_replace_missing_rules_with_new_ones():
    records = dict(a=[(1,"T0 候選")], b=[(2,"T0 候選（高風險）")], c=[(3,"T2")])
    current = dict(a=dict(sold=1, kept=-1, lower=-1, both=False, per_dollar=-.1), c={})
    r = methods["arm_result"](records, current, {"a": 4, "c": 100})
    assert r["passed"] == 2 and r["absent"] == ["b"] and r["added"] == ["c"]
    assert r["delta"] is None and r["available_delta"] == 4 and r["n"] == 1


def test_first_daily_file_cannot_be_overwritten_by_later_replay(tmp_path, monkeypatch):
    module = methods["stock_forward"]
    monkeypatch.setattr(module, "sell_all", lambda d, _: dict(ahead=d["v"]))
    folder = tmp_path / "forward/stocks/evidence/accounts"
    folder.mkdir(parents=True)
    for stamp, value in (("14T01", 2), ("14T02", 55), ("15T01", 9)):
        day = "2026-12-" + stamp[:2]
        rows = [dict(date=day, daily_engine="v", recorded_at=day, rule_hash=k, since="2026-11-01",
                     late=k=="late" and value==2, v=value) for k in ("ok","late")]
        (folder / f"202612{stamp}.json.gz").write_bytes(gzip.compress(json.dumps(rows).encode()))
    class Calendar:
        def is_trading_day(self, day):
            return True

        def sessions_after(self, a, b):
            return (b-a).days
    read = methods["first_files"]
    result = read(tmp_path, {"ok","late"}, "2026-12-15", "v", Calendar(), None)
    assert result["changes"] == {"ok": 7}
    assert not read(tmp_path, {"ok"}, "2026-12-16", "v", Calendar(), None)["changes"]


def test_joint_loss_counts_only_negative_days_and_nets_deposits():
    x = risk["changes"]([[90, 109, 111], [110, 128, 128]], [[100, 120, 120]] * 2)
    assert x.tolist() == [[-10, -1, 2], [10, -2, 0]]
    assert risk["joint"](x)[0,1] == pytest.approx(1/3)
    assert np.isnan(risk["joint"](x[:,:0])).all()
    assert risk["period"](["a","b","c"], x, np.array([-12,1,2]))["all_lost"] == 1


def test_complete_link_does_not_chain_distinct_endpoints_or_constant_series():
    x = np.array([[1,.95,.1],[.95,1,.9],[.1,.9,1]])
    labels = risk["cluster"](x, x, .7)
    assert labels[0] == labels[1] != labels[2]
    corr = risk["correlation"](np.array([[1,1,1], [1,2,3], [2,4,6]]))
    assert np.isnan(corr[0]).all() and corr[1,2] == pytest.approx(1)
    assert len(set(risk["cluster"](np.ones_like(x), corr, .7))) == 2


def test_overlap_counts_only_the_smaller_stock_weight():
    def book(a, b):
        return ({}, {}, [dict(value=100, holdings=[dict(code="a", value=a), dict(code="b", value=b)])])
    shared = risk["overlap"]([book(10,50),book(15,5)], [0])
    assert shared[0,1] == pytest.approx(.15)
    assert shared[0,0] == pytest.approx(.60)


def test_exposure_uses_previous_day_cash_and_removes_deposits():
    days = [dict(contributed=100, cash=50, value=100), dict(contributed=120, cash=0, value=115)]
    sold = [dict(bench_back=100,cash_back=100), dict(bench_back=110,cash_back=115)]
    result = stress["exposure"](days, sold)
    assert result["invested"] == .5 and result["matched"] == pytest.approx(0)
    assert result["full"] == pytest.approx(.05) and result["cash_effect"] == pytest.approx(.05)


def test_drop_one_session_and_all_tied_signals():
    x = np.array([[1., .9, .5],[.9, 1., .1],[.5,.1,1.]])
    loss = np.array([[-2,1,1],[-1,-1,1],[1,1,1]])
    summary = stress["leave_one"](x, loss)
    assert summary["gap"] == pytest.approx(1/3)
    assert summary["minimum"] == 0 and summary["maximum"] == .5
    assert stress["leave_one"](np.ones_like(x), loss) is None
    assert risk["compare"](np.ones_like(x), {"lost": x}) is None


def test_missing_signed_days_suppresses_method_median():
    result = stress["summarize"](["a","b"], {}, {"a":[1,2]})
    assert result["first_count"] == 1 and "first" not in result


def test_scripts_registered_in_start_and_stop_and_queue():
    for stem in ("risk", "methods", "stress", "watch"):
        name = "health" + stem
        for script in ("start-research.ps1", "research-pipeline.ps1", "stop-research.ps1"):
            assert name in (SCRIPTS / script).read_text(encoding="utf-8-sig")


def test_watch_keeps_missing_accounts_and_does_not_infer_t0():
    watch = runpy.run_path(str(SCRIPTS / "health-watch.py"))
    profits = dict(a=dict(net=1), b=dict(net=0), c=dict(net=2))
    assert watch["selected"](profits, dict(a={"both": True}, c={"both": False})) == ["a"]
    record = dict(date="2026-12-16", kept=dict(ahead=1), sell_all=dict(ahead=2), realized=1,
                  since="2026-11-01", fingerprint="x")
    args = (dict(a=record), dict(a=dict(sessions=33, excess=.1, sold_excess=.2)),
            dict(a=dict(tier="T0 候選")), set(), record["date"])
    result = watch["evaluate"](["a","c"], *args)
    assert not result[0]["t0"] and result[0]["both"] and "issue" in result[1]
    with pytest.raises(ValueError):
        watch["evaluate"](["a","c"], *args, expected=profits)
