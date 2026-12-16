from datetime import date
from pathlib import Path
import random
import runpy

import numpy as np
import pytest

from quant_platform.research import intraday

scripts = Path(__file__).parents[1] / "scripts"
study = runpy.run_path(str(scripts / "health-study.py"))
control = runpy.run_path(str(scripts / "health-control.py"))


def test_odd_open_boundary_and_missing_bar():
    before, after = date(2026, 12, 4), date(2026, 12, 7)
    with pytest.raises(ValueError):
        intraday.odd_open(date(2020, 10, 23))
    bar = dict(minute="09:00:00", open=101, high=102, low=99, close=100, volume=4)
    assert intraday.opening([bar], before) is None
    bars = [bar, dict(bar, minute="09:10:00", close=99)]
    assert intraday.opening(bars, before)["odd_first"] == 99
    assert intraday.opening(bars, after)["odd_first"] == 101
    slot = study["slot"]
    assert slot("split", "BUY", after) == "13:30"
    assert slot("split", "SELL", before) == "09:10"
    assert slot("open", "BUY", after) == "09:00"
    assert slot("same", "BUY", after) == "盤後"
    assert slot("mixed", "SELL", before) == "混合待拆"


def test_overlap_excludes_cash_and_deposits_and_handles_flat_excess():
    overlap = study["overlap"](np.array([[.2, .5], [.3, .1], [0., 0.]]))
    assert overlap[0, 1] == pytest.approx(.3)
    assert overlap[1, 1] == pytest.approx(.4)
    assert overlap[2, 2] == 0
    days = [dict(contributed=100, value=100, benchmark_value=100, holdings=[]),
            dict(contributed=120, value=110, benchmark_value=110, holdings=[])]
    result = study["pair_report"]([(dict(number=i, sequence="a"), {}, days) for i in (1, 2)])[0]
    assert result["identical"] and result["shared"] == 0
    assert result["corr"] is None
    assert result["down_days"] == result["both_lost"] == 1


def test_substitution_persists_no_duplicates_original_weights_and_unmatched():
    option = (1., "B", np.array([.1, .2, .3]))
    schedule = [(1, ["X"], {}, [("X", [option])]),
                (2, ["X", "Y"], {"X": .4, "Y": .6}, [("Y", [option])]),
                (3, [], {}, []), (4, ["Z"], {}, [("Z", [option])])]
    ranks, weights, missing, slots, delta = control["draw"](schedule, random.Random(1))
    assert ranks == {1: ["B"], 2: ["B", "Y"], 3: [], 4: ["B"]}
    assert weights == {2: {"B": .4, "Y": .6}}
    assert (missing, slots) == (1, 3)
    assert delta == pytest.approx([.2, .4, .6])


def test_no_substitute_collision_when_original_later_enters():
    option = (0., "B", np.zeros(3))
    schedule = [(1, ["A"], {}, [("A", [option])]), (2, ["A", "B"], {}, [("B", [])])]
    assert control["draw"](schedule, random.Random(1)) is None


def test_peer_pool_only_reads_the_previous_session():
    from types import SimpleNamespace

    peers = control["Peers"].__new__(control["Peers"])
    peers.pools = {}
    peers.strict = False
    peers.industry = {"A": "one", "B": "one", "C": "other", "D": "one"}
    rule = SimpleNamespace(min_price=1, min_turnover=10, min_history=60, large_caps=0)
    seen = []
    peers.fp = SimpleNamespace(index={"day": 71}, row={"A": 0}, symbols=list("ABCD"),
                               eligible=lambda r, pos: seen.append(pos) or np.ones(4, dtype=bool))
    peers.metrics = lambda pos: seen.append(pos) or np.array([[.1]*3, [.2]*3, [.1]*3, [np.nan]*3])
    assert [item[1] for item in peers.choices(rule, "day", "A")] == ["B"]
    assert seen == [70, 70]


def test_strict_peers_need_all_three_ranks_in_same_thirds():
    values = np.array([[1/3, .65, .91], [.34, .65, .91], [.2, .66, .91], [.2, .66, .6], [.2, .66, np.nan]])
    assert control["same_thirds"](values, values[0]).tolist() == [True, False, True, False, False]


def test_mixed_sleeve_uses_replay_and_counts_whole_lots_in_index(monkeypatch):
    t = dict(code="A", side="SELL", shares=5, price=40)
    days = [dict(date="2026-12-07", trades_today=[dict(t, shares=1000), t, t])]
    item = {"kind": "blend", "rule": {"sleeves": [{"rule": {}}, {"rule": {"execution": "split"}}]}}
    books = [(dict(number=1, rule="k"), item, days)]
    monkeypatch.setitem(study["timing"].__globals__, "proxy", lambda *args: None)
    assert [r["slot"] for r in study["timing"](books, {})] == ["混合待拆"] * 2
    assert [r["slot"] for r in study["timing"](books, {"k": ["same", "split", "same"]})] == ["09:00", "盤後"]


def test_frozen_permutation_handles_future_collisions_and_reentry():
    peers = [("A", np.zeros(3)), ("B", np.ones(3) / 10)]
    schedule = [(1, ["A"], {}, [("A", peers)]),
                (2, ["A", "B"], {"A": .6, "B": .4}, [("B", peers)]),
                (3, ["C"], {}, [("C", [])]),
                (4, ["A"], {}, [("A", peers)])]
    ranks, weights, missing, total, gaps = control["draw_pairs"](schedule, random.Random(1))
    assert ranks == {1: ["B"], 2: ["B", "A"], 3: ["C"], 4: ["B"]}
    assert weights[2] == {"A": .4, "B": .6}
    assert (missing, total) == (1, 4)
    assert gaps == pytest.approx([.3] * 3)


def test_frozen_groups_only_use_anchor_and_eligible_names():
    from types import SimpleNamespace

    obj = control["Peers"].__new__(control["Peers"])
    obj.anchor, obj.groups = 72, {}
    obj.industry = {"A": "one", "B": "one", "C": "other", "D": "one"}
    seen = []
    obj.fp = SimpleNamespace(symbols=list("ABCD"),
                             eligible=lambda r, pos: seen.append(pos) or np.array([True, True, True, False]))
    obj.metrics = lambda pos: seen.append(pos) or np.array([[.1]*3, [.2]*3, [.1]*3, [.1]*3])
    rule = SimpleNamespace(min_price=1, min_turnover=10, min_history=60, large_caps=0)
    assert [s for s, _ in obj.group(rule, "A")] == ["A", "B"]
    assert obj.group(rule, "D") == []
    assert seen == [72, 72]
