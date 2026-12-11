"""2026-12-11 (docs/research/results.md「大搜尋的每週設定照五天平均重挑」): the split account's returns, the settings read from
the earlier searches, and the choice."""
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

from quant_platform.research import scan, scan_five
from quant_platform.research.costs import BROKERS


def test_the_split_account_is_the_mean_of_the_parts_values():
    walks = [np.array([[1.0, 0.0]]), np.array([[0.0, 1.0]])]                 # doubles at once, or a day later
    assert np.allclose(
        np.cumprod(1 + scan_five.five_part(walks), axis=-1), [[1.5, 2.0]])
    same = np.array([[0.01, -0.02, 0.03]])
    assert np.allclose(scan_five.five_part([same] * 5), same)


def _search(root, name, rows):
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "screen-s000000.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _row(factors, excess, check="weekly", hold="free", **more):
    return {"factors": factors, "universe": "all", "weighting": "equal", "check": check, "hold": hold, "excess": excess, **more}


def test_the_pool_is_each_weekly_setting_once_best_first(tmp_path):
    _search(tmp_path, "scan-large-1.0.0-20261020-105730", [_row(["a", "b"], 9.0)])               # ended in 2020: not read
    _search(tmp_path, "scan-large-1.0.0-20261119-202557",
            [_row(["a", "b"], 0.1), _row(["b", "c"], 0.3), _row(["a", "b"], 0.5, check="daily"), _row(["a", "x"], 0.9)])
    _search(tmp_path, "scan-large-1.0.0-20261121-040849", [_row(["b", "a"], 0.2), _row(["a", "b"], 0.05, hold="days")])
    rows, read = scan_five.pool_rows(tmp_path, ["a", "b", "c"], 2)
    assert [(row["factors"], row["hold"], row["monday"]) for row in rows] == [(["b", "c"], "free", 0.3), (["a", "b"], "free", 0.2)]
    assert read["different"] == 3 and read["walked"] == 2 and sum(read["searches"].values()) == 4
    assert all(row["named_hold"] and row["check"] == "weekly" and "excess" not in row for row in rows)


def _arrays(sessions=420, symbols=60, seed=1):
    rng = np.random.default_rng(seed)
    days = [day for day in (date(2021, 1, 4) + timedelta(days=index) for index in range(sessions * 2)) if day.weekday() < 5][:sessions]
    percentiles = rng.random((2, 3, symbols, sessions)).astype(np.float16)
    percentiles[0, 0] = ((np.arange(symbols) + 1) / symbols)[:, None]                              # "a" knows, and lasts
    return scan.Arrays(names=["a", "b", "c"], percentiles=percentiles,
                       next_returns=(0.02 * (percentiles[0, 0] - 0.6) + rng.normal(0, 0.01, (symbols, sessions))).astype(np.float32),
                       calm=np.ones((symbols, sessions), np.float32), industry=(np.arange(symbols) % 10).astype(np.int32),
                       weekly_days=np.array([day.weekday() == 0 for day in days]), bench=rng.normal(0.0, 0.004, sessions), days=days,
                       rising=np.ones((symbols, sessions), np.uint8), liquidity=np.ones((symbols, sessions), np.float32))


def test_each_setting_is_walked_on_the_five_weekdays_and_scored_as_one_account():
    data = _arrays()
    checks = scan_five.weekday_checks(data.days)
    assert np.array_equal(checks[0], data.weekly_days)
    assert [data.days[int(np.flatnonzero(check)[0])].weekday() for check in checks] == [0, 1, 2, 3, 4]
    asked = []

    def accounts(chunk, check):
        asked.append(int(np.flatnonzero(check)[0]))
        found = [scan.account(scan.score_of(data, row), check, data.industry, data.next_returns, None, 0.001, 0.004, False, None,
                              data.liquidity, 0) for row in chunk]
        return np.array([row for row, _entries in found]), np.array([entries for _row, entries in found])

    rows = [{**_row(["a"], 0), "monday": 0.1}, {**_row(["b"], 0), "monday": 0.9}]
    scored = scan_five.score(data, rows, accounts)
    kept, excess = scored["five"]
    assert asked == [0, 1, 2, 3, 4] and [row["factors"] for row in kept] == [["a"]]               # "b" knows nothing
    walks = [accounts(rows[:1], check)[0] for check in checks]
    assert np.allclose(excess[0], scan_five.five_part(walks)[0] - data.bench[:-1], atol=1e-3)
    years = (data.days[-1] - data.days[0]).days / 365.25
    assert kept[0]["excess"] == scan.metrics(scan_five.five_part(walks)[0], data.bench, years, 1)["excess"] and kept[0]["monday"] == 0.1
    monday, alone = scored["monday"]
    assert monday[0]["factors"] == ["a"] and np.allclose(alone[0], walks[0][0] - data.bench[:-1], atol=1e-3)
    assert monday[0]["excess"] != kept[0]["excess"]


def test_the_choice_keeps_one_setting_a_set_and_nothing_moving_alike():
    rng = np.random.default_rng(0)
    one, two = rng.normal(0, 1, 500), rng.normal(0, 1, 500)
    rows = [{"factors": ["a"], "excess": 0.3}, {"factors": ["a"], "excess": 0.4}, {"factors": ["b"], "excess": 0.35}, {"factors": ["c"], "excess": 0.1}]
    excess = np.array([two, one, one + 0.1 * two, two])
    assert scan_five.choose(rows, excess, 5) == [rows[1], rows[3]]                              # "b" moves as "a" does
    assert scan_five.choose(rows, excess, 1) == [rows[1]]


def test_the_gpu_walks_the_days_it_is_given():
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("no GPU")
    from quant_platform.research.scan_gpu import Device, accounts

    data, costs = _arrays(), BROKERS["cathay"].cost_model()
    item = _row(["a", "b"], 0)
    for check in scan_five.weekday_checks(data.days)[:2]:
        returns, entries = accounts(Device(data), [item], costs, check)
        data.weekly_days = check
        _metrics, (expected, count) = scan.evaluate(data, item, costs)
        assert np.allclose(returns[0], expected, atol=1e-7) and entries[0] == count


def test_the_flow_is_there():
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"fivescan"' in (root / name).read_text(encoding="utf-8-sig")
    assert '"scan-five", "--broker", "cathay"' in (root / "research-pipeline.ps1").read_text(encoding="utf-8-sig")
