"""2026-12-11: the settings the large searches kept, judged again by the account that trades as the engine does."""
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from quant_platform.research import scan, scan_again


def _search(root, name, rows):
    (root / name).mkdir(parents=True)
    (root / name / "screen-s000000.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _row(factors, check="weekly", hold="free", **more):
    return {"factors": factors, "universe": "all", "weighting": "equal", "check": check, "hold": hold, **more}


def test_every_setting_is_read_once_by_group(tmp_path):
    _search(tmp_path, "scan-large-1.0.0-20261020-105730", [_row(["a", "b"])])                          # ended in 2020
    _search(tmp_path, "scan-large-1.0.0-20261119-202557", [_row(["a", "b"]), _row(["b", "c"]), _row(["a", "x"]), _row(["a", "b"], "daily")])
    _search(tmp_path, "scan-large-1.0.0-20261121-040849", [_row(["b", "a"]), _row(["a", "c"])])
    settings, first = scan_again.stored(tmp_path, ["a", "b", "c"])
    assert settings == {("all", "equal", "daily", "free"): [(0, 1)], ("all", "equal", "weekly", "free"): [(0, 1), (0, 2), (1, 2)]}
    assert first == {"scan-large-1.0.0-20261119-202557": 3, "scan-large-1.0.0-20261121-040849": 1}
    items = scan_again.items_of(("all", "equal", "weekly", "free"), [(0, 2)], ["a", "b", "c"])
    assert items == [{**_row(["a", "c"]), "named_hold": True}] and scan_again.GROUP == ("universe", "weighting", "check", "hold")


class _Arrays:
    def __init__(self):
        day, self.days = date(2019, 1, 1), []
        while day <= date(2026, 10, 30):
            self.days += [day] if day.weekday() < 5 else []
            day += timedelta(days=1)
        self.bench = np.random.default_rng(0).normal(0.0005, 0.008, len(self.days))
        self.names = ["a", "b", "c", "d"]


def _walker(arrays, asked):
    """"a" earns a little more than 0050 every day, "b" less; "c" does on Monday's decisions alone."""
    edge = {"a": 0.0006, "b": -0.0006, "c": 0.0, "d": 0.0004}
    size = len(arrays.days) - 1

    def walk(items, check=None, share=1.0):
        asked.append((len(items), share))
        output = []
        for item in items:
            mine = sum(edge[name] for name in item["factors"])
            if item["factors"] == ["c"]:
                mine = 0.0006 if check is None else -0.0002
            wave = np.sin(np.arange(size) / (3 + 7 * len(item["factors"]) + ord(item["factors"][0]))) * 0.0002
            output.append(arrays.bench[:size] + mine + wave)
        return np.array(output)
    return walk


def test_the_gate_then_the_five_days_and_a_stopped_run_goes_on(tmp_path):
    arrays, asked = _Arrays(), []
    walk = _walker(arrays, asked)
    settings = {("all", "equal", "daily", "free"): [(0,), (1,)], ("all", "equal", "weekly", "free"): [(0,), (1,), (2,)]}
    rows = scan_again.first_stage(tmp_path, settings, arrays, walk)
    assert [(row["check"], row["factors"]) for row in rows] == [("daily", ["a"]), ("weekly", ["a"]), ("weekly", ["c"])]
    assert all(row["ratio"] > 1 and row["three"] >= 0.6 for row in rows)
    before = len(asked)
    assert scan_again.first_stage(tmp_path, settings, arrays, walk) == rows and len(asked) == before      # read, not walked
    excess = scan_again.written(tmp_path, rows)
    assert excess.shape == (3, len(arrays.days) - 1) and abs(float(excess[0].mean()) - 0.0006) < 1e-5 and rows[2]["at"] == ["first-00001.npy", 1]
    (tmp_path / "first-00001.jsonl").unlink()
    assert scan_again.first_stage(tmp_path, settings, arrays, walk) == rows and len(asked) == before + 1
    scored = scan_again.second_stage(tmp_path, rows, arrays, walk, [np.zeros(1)] * 5)
    found = {(row["check"], row["factors"][0]): row for row in scored}
    assert found[("daily", "a")]["score"] == found[("daily", "a")]["ratio"] and "split_passes" not in found[("daily", "a")]
    assert found[("weekly", "a")]["split_passes"] and not found[("weekly", "c")]["split_passes"]
    assert found[("weekly", "c")]["score"] < 1 < found[("weekly", "c")]["ratio"] and (2, 0.2) in asked
    assert found[("weekly", "a")]["at"][0] == "second-00000.npy"
    assert abs(float(scan_again.written(tmp_path, [found[("weekly", "c")]]).mean()) + 0.0002) < 1e-5               # the split one's
    assert len(scan_again.second_stage(tmp_path, rows, arrays, walk, [np.zeros(1)] * 5, weekly=1)) == 2


def test_the_choice_is_one_a_set_apart_from_each_other_and_from_the_pool():
    rng = np.random.default_rng(0)
    base = {name: rng.normal(0, 1, 800) for name in "abcd"}
    base["b"] = base["a"] + 0.2 * base["b"]                                            # moves as "a"
    rows = [{"factors": ["a"], "score": 3.0, "hold": "free"}, {"factors": ["a"], "score": 2.0, "hold": "days"},
            {"factors": ["b"], "score": 2.5}, {"factors": ["c"], "score": 1.5}, {"factors": ["d"], "score": 1.2},
            {"factors": ["e"], "score": 0.99}]                                         # behind 0050: not looked at

    def excess_of(part):
        return np.array([base[row["factors"][0]] for row in part])
    chosen, why = scan_again.choose(rows, excess_of, base["c"][None, :] * 2 + 0.1, 10, chunk=2)
    assert [(row["factors"], row["score"]) for row in chosen] == [(["a"], 3.0), (["d"], 1.2)]
    assert why == {"和已選的太像": 1, "和選手池過門檻的太像": 1}
    assert len(scan_again.choose(rows, excess_of, np.zeros((0, 800)), 1)[0]) == 1


def test_the_pools_passing_settings_are_the_ones_a_search_walks(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from quant_platform.research import daily, registry

    row = {"factors": ["liquidity", "momentum_6"], "universe": "large", "weighting": "inverse_vol", "check": "weekly", "hold": "trend",
           "named_hold": True}
    rule = scan.to_rule(row)
    (tmp_path / "reports").mkdir()
    end = {"end": daily.RECENT_END.isoformat()}
    records = []
    for number, (spec, hash_) in enumerate([(rule.canonical(), rule.rule_hash), ({**rule.canonical(), "top": 10}, "other")]):
        (tmp_path / "reports" / f"{number}.json").write_text(json.dumps({"spec": spec}), encoding="utf-8")
        records.append(SimpleNamespace(kind="candidate", period="recent", metrics=end, report_file=f"{number}.json", spec_hash=hash_))
    monkeypatch.setattr(registry, "TrialRegistry", lambda path: SimpleNamespace(records=lambda: records))
    monkeypatch.setattr(registry, "newest", lambda rows, keep: {item.spec_hash: item for item in rows if keep(item)})
    monkeypatch.setattr(daily, "tier", lambda metrics: ("T0 候選", ""))
    assert scan_again.passing_settings(tmp_path, ["liquidity", "momentum_6"]) == [row]
    assert scan_again.passing_settings(tmp_path, ["liquidity"]) == []
    by_rank = {**row, "weighting": "rank"}            # 12/12: the pool has rules weighted by rank; the accounts never walk them
    rule = scan.to_rule(by_rank)
    (tmp_path / "reports" / "2.json").write_text(json.dumps({"spec": rule.canonical()}), encoding="utf-8")
    records.append(SimpleNamespace(kind="candidate", period="recent", metrics=end, report_file="2.json", spec_hash=rule.rule_hash))
    assert scan_again.passing_settings(tmp_path, ["liquidity", "momentum_6"]) == [row]


def test_the_flow_is_there():
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"scanagain"' in (root / name).read_text(encoding="utf-8-sig")
    assert '"scan-again", "--broker", "cathay"' in (root / "research-pipeline.ps1").read_text(encoding="utf-8-sig")
    for name in ("research-pipeline.ps1", "start-research.ps1"):             # 2026-12-12
        assert '"scanrejected"' in (root / name).read_text(encoding="utf-8-sig")
    assert '"scan-again", "--rejected", "--broker", "cathay"' in (root / "research-pipeline.ps1").read_text(encoding="utf-8-sig")


def _space(root, name, names, sizes, required=(), holds=("free",), universes=("all",)):
    (root / name).mkdir(parents=True)
    (root / name / "progress.json").write_text(json.dumps({"names": names, "sizes": sizes, "required": list(required), "holds": list(holds),
                                                           "universes": list(universes), "weightings": ["equal"], "total": 0}), encoding="utf-8")


def test_the_thrown_away_settings_are_each_walked_once(tmp_path):
    from collections import Counter

    _space(tmp_path, "scan-large-1.0.0-20261020-105730", ["a", "b"], [2])                     # before 11/19: not read
    _space(tmp_path, "scan-large-1.0.0-20261119-202557", ["a", "b", "c", "x"], [2], required=["a"])
    _space(tmp_path, "scan-large-1.0.0-20261120-044659", ["a", "b", "c"], [2, 3])
    daily, weekly = ("all", "equal", "daily", "free"), ("all", "equal", "weekly", "free")
    kept, counts = {weekly: {(0, 1)}}, Counter()
    found = list(scan_again.rejected_blocks(tmp_path, ["a", "b", "c", "d"], kept, counts))
    # the first: a with b or c ("x" is gone), less a+b weekly that was kept; the second: b+c and a+b+c, the pairs with a were the first's
    assert found == [(daily, [(0, 1), (0, 2)]), (weekly, [(0, 2)]), (daily, [(1, 2)]), (weekly, [(1, 2)]), (daily, [(0, 1, 2)]),
                     (weekly, [(0, 1, 2)])]
    assert counts == {"scan-large-1.0.0-20261119-202557": 3, "scan-large-1.0.0-20261120-044659": 4}


def test_a_block_waits_out_the_after_close_orders_on_weekdays():
    from datetime import datetime

    asked, slept = iter([datetime(2026, 12, 14, 13, 30), datetime(2026, 12, 14, 14, 39), datetime(2026, 12, 14, 14, 40)]), []
    scan_again._wait_quiet(now=lambda: next(asked), sleep=slept.append)
    assert slept == [60, 60]
    scan_again._wait_quiet(now=lambda: datetime(2026, 12, 12, 13, 30), sleep=slept.append)          # a Saturday
    scan_again._wait_quiet(now=lambda: datetime(2026, 12, 14, 13, 19), sleep=slept.append)
    assert slept == [60, 60]
