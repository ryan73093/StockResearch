"""2026-12-07: the chained forward record read from the record files an account at a time (``chain_files``) is the
record ``chain`` gives over the files parsed whole — the 1.4 GB archive and the 561 MB log took 75 s and 11 GB whole."""
import json
from datetime import date

from quant_platform.research import stock_forward
from quant_platform.research.costs import broker_costs
from quant_platform.research.stock_forward import StockForwardTracker, chain, chain_files, chain_runs

TODAY = date(2026, 11, 10)
LISTS = {"2026-08-31": {"A", "B"}, "2026-09-30": {"A"}}        # October's list and November's


def rec(rule, since, day, cash, paid, bench, held=(), trades=()):
    holdings = [{"code": code, "name": "股", "units": units, "close": close, "value": units * close} for code, units, close in held]
    return {"date": day, "rule_hash": rule, "name": "測試「規則」", "since": since,
            "value": cash + sum(row["value"] for row in holdings), "cash": cash, "contributed": paid, "benchmark_value": bench,
            "holdings": holdings, "trades_today": [{"code": code, "name": "股", "side": side, "shares": shares, "price": price,
                                                    "fee": 20, "tax": 0} for code, side, shares, price in trades]}


def files(tmp_path, compact=False):
    folder = tmp_path / "forward" / "stocks"
    folder.mkdir(parents=True)
    archived = [
        rec("A", "2026-09-01", "2026-09-30", 1_000.0, 100_000.0, 100_000.0, [("2330", 100, 990.0)], [("2330", "BUY", 100, 989.8)]),
        rec("A", "2026-09-01", "2026-10-01", 1_000.0, 100_000.0, 101_000.0, [("2330", 100, 1_000.0)]),
        rec("A", "2026-09-01", "2026-10-02", 1_000.0, 100_000.0, 101_500.0, [("2330", 100, 1_050.0)]),
        rec("A", "2026-09-01", "2026-10-05", 105_000.0, 100_000.0, 102_000.0, (), [("2330", "SELL", 100, 1_040.0)]),   # replaced by the log's
        rec("C", "2026-09-01", "2026-10-01", 9.0, 9.0, 9.0),                                               # on no list
        rec("A", "2026-10-04", "2026-10-05", 5.0, 5.0, 5.0),                                               # an older design's account
    ]
    live = [
        rec("A", "2026-09-01", "2026-10-05", 108_000.0, 100_000.0, 102_000.0, (), [("2330", "SELL", 100, 1_070.0)]),
        rec("A", "2026-10-01", "2026-10-30", 2_000.0, 100_000.0, 100_000.0, [("2317", 500, 196.0)], [("2317", "BUY", 500, 195.9)]),
        rec("A", "2026-10-01", "2026-11-02", 12_000.0, 110_000.0, 111_000.0, [("2317", 500, 190.0)]),
        rec("A", "2026-10-01", "2026-11-03", 12_000.0, 110_000.0, 112_000.0, [("2317", 500, 205.0)]),
        rec("B", "2026-09-01", "2026-09-30", 100.0, 100.0, 100.0), rec("B", "2026-09-01", "2026-10-01", 150.0, 100.0, 100.0),
    ]
    (folder / "log-archive.jsonl").write_text("".join(json.dumps({**row, "archived_at": "x"}, ensure_ascii=False) + "\n"
                                                      for row in archived), encoding="utf-8")
    dump = (lambda row: json.dumps(row, ensure_ascii=False, separators=(",", ":"))) if compact else \
        (lambda row: json.dumps(row, ensure_ascii=False))
    (folder / "log.jsonl").write_text("".join(dump(row) + "\n" for row in live) + "\n", encoding="utf-8")   # a blank line too
    lists = tmp_path / "rolling"
    lists.mkdir()
    for cutoff, passed in LISTS.items():
        (lists / f"{cutoff}.json").write_text(json.dumps({"cutoff": cutoff, "graded": [{"rule_hash": key, "passed": True}
                                                                                      for key in sorted(passed)]}), encoding="utf-8")
    return folder, archived, live


def test_the_runs_are_the_latest_consecutive_months_on_the_lists():
    assert chain_runs(LISTS, TODAY) == {"A": ["2026-10", "2026-11"]}             # B left November's list: no run now
    assert chain_runs(LISTS, date(2026, 10, 20)) == {"A": ["2026-10"], "B": ["2026-10"]}


def test_read_an_account_at_a_time_the_record_is_the_one_of_the_files_parsed_whole(tmp_path):
    folder, archived, live = files(tmp_path)
    paths = [folder / "log-archive.jsonl", folder / "log.jsonl"]
    costs = broker_costs(stock_forward.BROKER)
    for today in (TODAY, date(2026, 10, 20)):
        whole = chain(archived + live, LISTS, today, costs)
        assert chain_files(paths, LISTS, today, costs) == whole and whole["A"]["sessions"] >= 3
        assert chain_files(paths, LISTS, today) == chain(archived + live, LISTS, today)          # the paper record too
    a = chain_files(paths, LISTS, TODAY, costs)["A"]
    assert [part["list"] for part in a["parts"]] == ["2026-10", "2026-11"] and a["sessions"] == 6
    # the log's 10/05 replaced the archive's (sold at another price): the other way round the month's return is another
    assert a["parts"][0]["return"] == round(108_000 / 100_000 - 1, 6)
    assert chain_files(paths[::-1], LISTS, TODAY, costs)["A"]["parts"][0] != a["parts"][0]
    # the archive not there yet (no account ever restarted): the log alone
    (folder / "log-archive.jsonl").unlink()
    assert chain_files(paths, LISTS, TODAY, costs) == chain(live, LISTS, TODAY, costs)


def test_the_tracker_reads_the_files_an_account_at_a_time_and_whole_when_a_line_is_written_another_way(tmp_path, monkeypatch):
    folder, archived, live = files(tmp_path)
    parsed = []
    real = stock_forward._lines
    monkeypatch.setattr(stock_forward, "_lines", lambda path: parsed.append(path.name) or real(path))
    stock_forward._CHAINED.clear()
    tracker = StockForwardTracker(tmp_path, experiments=False)
    whole = chain(archived + live, LISTS, TODAY, tracker._costs)
    assert tracker.chained(TODAY) == whole and parsed == []                    # no file parsed whole

    other = tmp_path / "other"
    other.mkdir()
    folder, archived, live = files(other, compact=True)                        # written without json.dumps's spaces
    assert chain_files([folder / "log-archive.jsonl", folder / "log.jsonl"], LISTS, TODAY, tracker._costs) is None
    stock_forward._CHAINED.clear()
    assert StockForwardTracker(other, experiments=False).chained(TODAY) == whole
    assert parsed == ["log-archive.jsonl", "log.jsonl"]                        # the whole files, as before
