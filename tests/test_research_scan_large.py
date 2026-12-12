"""2026-10-20: the streamed search (research/scan_large.py)."""
import json
from math import comb

import numpy as np

from quant_platform.research import scan, scan_large


def test_the_blocks_cover_every_candidate_once_in_a_fixed_order():
    names = [f"s{index}" for index in range(7)]
    made = [item for _number, block in scan_large.blocks(names, [2, 3], block=10) for item in block]
    assert len(made) == scan_large.total(names, [2, 3]) == (comb(7, 2) + comb(7, 3)) * 24
    keys = {(tuple(item["factors"]), item["universe"], item["weighting"], item["check"], item["hold"]) for item in made}
    assert len(keys) == len(made) and {item["hold"] for item in made} == {"days", "trend", "free"}
    for _number, block in scan_large.blocks(names, [2], block=10):          # a block shares one key (the GPU's group)
        assert len({(item["universe"], item["weighting"], item["check"], item["hold"]) for item in block}) == 1
    numbers = [number for number, _block in scan_large.blocks(names, [2, 3], block=10)]
    assert numbers == list(range(len(numbers)))


def test_the_stream_keeps_the_passing_samples_the_rest_and_goes_on_after_a_stop(monkeypatch, tmp_path):
    days = 260
    from datetime import date, timedelta

    arrays = type("A", (), {"days": [date(2016, 1, 1) + timedelta(days=i) for i in range(days)],
                            "bench": np.zeros(days - 1)})()
    monkeypatch.setattr(scan, "load_arrays", lambda folder: arrays)
    monkeypatch.setattr(scan_large, "SAMPLE_EVERY", 7)
    names = [f"s{index}" for index in range(5)]

    def accounts(chunk):                              # every candidate with s0 earns 0.1% a day, the others lose
        returns = np.array([[0.001 if "s0" in item["factors"] else -0.001] * (days - 1) for item in chunk])
        return returns, np.full(len(chunk), 10)
    calls = []

    def counted(chunk):
        calls.append(len(chunk))
        if len(calls) == 3:
            raise KeyboardInterrupt                   # a reboot in the middle
        return accounts(chunk)
    try:
        scan_large.screen_stream(tmp_path, names, [2], costs=None, out=tmp_path / "run", accounts=counted)
    except KeyboardInterrupt:
        pass
    stopped = json.loads((tmp_path / "run" / "progress.json").read_text(encoding="utf-8"))
    assert stopped["next_block"] == 2 and stopped["screened"] == sum(calls[:2])
    done = scan_large.screen_stream(tmp_path, names, [2], costs=None, out=tmp_path / "run", accounts=accounts)
    assert done["screened"] == scan_large.total(names, [2]) == comb(5, 2) * 24
    rows = [json.loads(line) for path in sorted((tmp_path / "run").glob("screen-s*.jsonl"))
            for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert rows and all("s0" in row["factors"] for row in rows) and done["passed"] == len(rows)
    samples = sum(len(np.load(path)) for path in (tmp_path / "run").glob("sample-*.excess.npy"))
    assert samples == len(range(0, done["screened"], 7))


def test_a_free_hold_is_named_and_has_no_minimum():
    rule = scan.to_rule({"factors": ["trend_200"], "universe": "all", "weighting": "equal", "check": "weekly",
                         "hold": "free"})
    assert rule.min_hold == 0 and rule.hold == "days" and "不設最短持有" in rule.name
    named = scan.to_rule({"factors": ["trend_200"], "universe": "all", "weighting": "equal", "check": "weekly",
                          "hold": "days", "named_hold": True})
    assert named.min_hold == scan.MIN_HOLD and "持有 20 天" in named.name


def test_a_round_on_one_universe_and_the_signals_passing_most_often(tmp_path):
    names = [f"s{index}" for index in range(7)]
    made = [item for _number, block in scan_large.blocks(names, [5], block=10, universes=("all",)) for item in block]
    assert len(made) == scan_large.total(names, [5], universes=("all",)) == comb(7, 5) * 12
    assert {item["universe"] for item in made} == {"all"}
    rows = [{"factors": ["a", "b"]}, {"factors": ["a", "c"]}, {"factors": ["a", "b", "d"]}]
    (tmp_path / "screen-s000000.jsonl").write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    assert scan_large.frequent(tmp_path, 2) == ["a", "b"]


def test_a_block_waits_for_the_gpu_memory_and_other_errors_still_stop(monkeypatch, capsys):
    import pytest

    monkeypatch.setattr(scan_large, "OOM_WAIT", 0)
    calls = []

    def busy(chunk):
        calls.append(chunk)
        if len(calls) < 3:
            raise RuntimeError("CUDA error: out of memory")
        return "returns", "entries"
    assert scan_large._with_room(busy, ["c"]) == ("returns", "entries") and len(calls) == 3
    assert capsys.readouterr().err.count("顯示卡記憶體不足") == 2      # 12/12: each wait leaves a line

    def broken(chunk):
        raise ValueError("shape mismatch")
    with pytest.raises(ValueError):
        scan_large._with_room(broken, ["c"])


def test_a_new_search_walks_the_account_that_trades_as_the_engine(monkeypatch, tmp_path):
    """2026-12-11: with the arrays' market a candidate is kept by the platform's gate; a search begun before goes on as
    it began."""
    from datetime import date, timedelta

    from quant_platform.research import scan_traded

    days = [day for day in (date(2019, 1, 1) + timedelta(days=index) for index in range(2860)) if day.weekday() < 5]
    arrays = type("A", (), {"days": days, "bench": np.full(len(days), 0.0004)})()
    monkeypatch.setattr(scan, "load_arrays", lambda folder: arrays)
    monkeypatch.setattr(scan_traded, "load_market", lambda folder: object())

    def accounts(chunk):                              # s0 earns more than 0050 all along, s1 only before 2020-10
        size = len(days) - 1
        early = np.array([0.003 if day < date(2020, 10, 26) else 0.0001 for day in days[:size]])
        return np.array([np.full(size, 0.0007) if "s0" in item["factors"] else early if "s1" in item["factors"]
                         else np.zeros(size) for item in chunk]), np.full(len(chunk), 10)
    done = scan_large.screen_stream(tmp_path, ["s0", "s1", "s2"], [1], costs=None, out=tmp_path / "new", accounts=accounts)
    rows = [json.loads(line) for path in sorted((tmp_path / "new").glob("screen-s*.jsonl"))
            for line in path.read_text(encoding="utf-8").splitlines()]
    assert done["account"] == "traded" and len(rows) == done["passed"] == 24
    assert all(row["factors"] == ["s0"] and row["ratio"] > 1 and row["excess"] > 0 for row in rows)
    old = tmp_path / "old"
    old.mkdir()
    (old / "progress.json").write_text(json.dumps({**done, "account": "quick", "screened": 0, "passed": 0, "next_block": 0}), encoding="utf-8")
    assert not scan_large.trades_as_the_engine(old) and scan_large.trades_as_the_engine(tmp_path / "none")
    done = scan_large.screen_stream(tmp_path, ["s0", "s1", "s2"], [1], costs=None, out=old, accounts=accounts)
    kept = [json.loads(line) for path in old.glob("screen-s*.jsonl") for line in path.read_text(encoding="utf-8").splitlines()]
    assert kept and done["account"] == "quick" and all("ratio" not in row for row in kept)      # judged as it began
