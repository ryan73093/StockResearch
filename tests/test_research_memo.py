"""2026-12-07 (網站背景更新每輪重讀前向紀錄): a result kept on disk until the files it was computed from change —
the chained forward record and the accounts' summary are not worked out again by the next process."""
import json
import os
from datetime import date

from quant_platform.research import memo, stock_forward
from quant_platform.research.stock_forward import StockForwardTracker


def test_a_value_is_computed_once_a_key_and_a_version_of_the_code(tmp_path, monkeypatch):
    calls = []

    def compute():
        calls.append(1)
        return {"n": len(calls)}

    assert memo.remembered(tmp_path, "x", ("a", 1), compute) == {"n": 1}
    assert memo.remembered(tmp_path, "x", ("a", 1), compute) == {"n": 1} and len(calls) == 1
    assert memo.remembered(tmp_path, "x", ("a", 2), compute) == {"n": 2}                  # another key
    assert memo.remembered(tmp_path, "y", ("a", 2), compute) == {"n": 3}                  # another name
    kept = memo.path_of(tmp_path, "x")
    assert kept.is_file() and kept.parent.name == memo.code() and not list(kept.parent.glob("*.partial"))
    kept.write_bytes(b"half a file")                                                      # a broken file: computed again
    assert memo.remembered(tmp_path, "x", ("a", 2), compute) == {"n": 4}
    assert memo.remembered(tmp_path, "x", ("a", 2), compute) == {"n": 4} and len(calls) == 4
    monkeypatch.setattr(memo, "_CODE", "anotherversion")                                  # another version of the code
    assert memo.remembered(tmp_path, "x", ("a", 2), compute) == {"n": 5}
    assert memo.path_of(tmp_path, "x").parent.name == "anotherversion" and kept.is_file()  # each keeps its own


def test_a_version_not_written_for_two_days_goes_and_a_value_that_cannot_be_written_is_still_returned(tmp_path, monkeypatch):
    memo.remembered(tmp_path, "x", 1, lambda: "old")
    old = memo.path_of(tmp_path, "x")
    stale = old.stat().st_mtime - memo.KEEP_OTHER_VERSIONS - 60
    os.utime(old, (stale, stale))
    monkeypatch.setattr(memo, "_CODE", "newversion")
    assert memo.remembered(tmp_path, "x", 1, lambda: "new") == "new"
    assert not old.parent.exists() and memo.path_of(tmp_path, "x").is_file()

    def refused(*_args, **_kwargs):
        raise PermissionError("held open")

    monkeypatch.setattr(memo.files, "replace", refused)
    assert memo.remembered(tmp_path, "z", 1, lambda: "value") == "value"


def test_the_signature_is_the_files_names_times_and_sizes(tmp_path):
    file = tmp_path / "forward" / "log.jsonl"
    file.parent.mkdir()
    file.write_bytes(b"a\n")
    first = memo.signature([file, tmp_path / "missing.json"], tmp_path)
    assert first[0][0] == "forward/log.jsonl" and first[0][2] == 2 and first[1] == ("missing.json",)
    assert memo.signature([file, tmp_path / "missing.json"], tmp_path) == first
    file.write_bytes(b"a\nb\n")
    assert memo.signature([file], tmp_path)[0] != first[0]
    # named under the research folder, however a process spells that folder; a file outside it by its own name
    assert memo.signature([file])[0][0] == "log.jsonl" and memo.signature([file], tmp_path / "other")[0][0] == "log.jsonl"


def _records(tmp_path):
    folder = tmp_path / "forward" / "stocks"
    folder.mkdir(parents=True)
    (folder / "tracked.json").write_text(json.dumps([{"rule_hash": "A", "name": "測試", "kind": "blend", "rule": {},
                                                      "since": "2026-09-01"}], ensure_ascii=False), encoding="utf-8")

    def rec(day, value, bench):
        return {"rule_hash": "A", "name": "測試", "since": "2026-09-01", "date": day, "value": value, "contributed": 100.0,
                "benchmark_value": bench, "excess": value / bench - 1, "cash": value, "holdings": [], "trades_today": [],
                "adjustments_today": [], "income_today": 0.0, "trades_total": 0, "fees_total": 0, "taxes_total": 0}

    lines = [rec("2026-09-30", 100.0, 100.0), rec("2026-10-01", 110.0, 101.0)]
    (folder / "log.jsonl").write_text("".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")
    lists = tmp_path / "rolling"
    lists.mkdir()
    (lists / "2026-08-31.json").write_text(json.dumps({"cutoff": "2026-08-31", "graded": [{"rule_hash": "A", "passed": True}]}),
                                           encoding="utf-8")
    return folder, rec


def _another_process():
    """What a process started now knows: nothing kept in memory."""
    stock_forward._CHAINED.clear()
    stock_forward._SUMMARY.clear()
    stock_forward._PARSED_FILES.clear()


def test_the_chained_record_is_not_worked_out_again_by_the_next_process_until_the_records_change(tmp_path, monkeypatch):
    folder, rec = _records(tmp_path)
    today = date(2026, 10, 5)
    _another_process()
    first = StockForwardTracker(tmp_path, experiments=False).chained(today)
    assert first["A"]["sessions"] == 2 and memo.path_of(tmp_path, "chained").is_file()

    worked = []
    real = stock_forward.chain_files
    monkeypatch.setattr(stock_forward, "chain_files", lambda paths, *rest: worked.append([path.name for path in paths])
                        or real(paths, *rest))
    files = ["log-archive.jsonl", "log.jsonl"]
    _another_process()
    assert StockForwardTracker(tmp_path, experiments=False).chained(today) == first and worked == []   # nothing read
    _another_process()
    assert StockForwardTracker(tmp_path, experiments=False).chained(date(2026, 10, 6)) == first        # another day:
    assert worked == [files]                                                                          # worked out again
    with open(folder / "log.jsonl", "a", encoding="utf-8") as handle:                                  # a day recorded
        handle.write(json.dumps(rec("2026-10-02", 121.0, 102.01), ensure_ascii=False) + "\n")
    _another_process()
    assert StockForwardTracker(tmp_path, experiments=False).chained(date(2026, 10, 6))["A"]["sessions"] == 3
    (tmp_path / "rolling" / "2026-09-30.json").write_text(json.dumps({"cutoff": "2026-09-30", "graded": []}), encoding="utf-8")
    _another_process()
    StockForwardTracker(tmp_path, experiments=False).chained(date(2026, 10, 6))                        # a new monthly list
    assert worked == [files, files, files]


def test_the_summary_reads_the_records_once_and_the_final_validation_whenever_the_register_changes(tmp_path, monkeypatch):
    folder, rec = _records(tmp_path)
    _another_process()
    finals = {"A": {"passed": True, "trial_id": 7}}
    monkeypatch.setattr(stock_forward, "final_validation", lambda _base: dict(finals))
    first = StockForwardTracker(tmp_path, experiments=False).summary()
    assert first[0]["sessions"] == 2 and first[0]["final"] == {"passed": True, "trial_id": 7}
    assert list(first[0]).index("final") == list(first[0]).index("replay_mismatches") + 1               # where it always was

    parsed = []
    # Summary now reads the log through its per-account byte index.
    real = StockForwardTracker._accounts
    monkeypatch.setattr(StockForwardTracker, "_accounts",
                        lambda tracker, items: parsed.append(tracker.log_path.name) or real(tracker, items))
    _another_process()
    assert StockForwardTracker(tmp_path, experiments=False).summary() == first and parsed == []
    finals["A"] = {"passed": False, "trial_id": 8}                           # a batch wrote the register: the final
    (tmp_path / "trials.jsonl").write_text("{}\n", encoding="utf-8")         # validation is read again, the log is not
    again = StockForwardTracker(tmp_path, experiments=False).summary()
    assert again[0]["final"] == {"passed": False, "trial_id": 8} and parsed == []
    assert {key: value for key, value in again[0].items() if key != "final"} == \
        {key: value for key, value in first[0].items() if key != "final"}
    with open(folder / "log.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(rec("2026-10-02", 121.0, 102.01), ensure_ascii=False) + "\n")
    assert StockForwardTracker(tmp_path, experiments=False).summary()[0]["sessions"] == 3 and parsed == ["log.jsonl"]
    # one account's own row (a rule's page) reads the register itself, as before
    assert StockForwardTracker(tmp_path, experiments=False).summary_for("A")["final"] == {"passed": False, "trial_id": 8}


def test_the_months_accounts_day_by_day_are_read_from_the_log_once(tmp_path, monkeypatch):
    from quant_platform.research import progress

    folder, rec = _records(tmp_path)
    _another_process()
    first = progress.forward(tmp_path, "2026-09-01")
    assert [row["date"] for row in first["series"]] == ["2026-09-30", "2026-10-01"] and first["accounts"] == 1
    assert first["series"][1]["median_gain"] == 10.0                       # all cash: 110 less the 100 put in

    parsed = []
    real = stock_forward._lines
    monkeypatch.setattr(stock_forward, "_lines", lambda path: parsed.append(path.name) or real(path))
    _another_process()
    named = progress.forward(tmp_path, "2026-09-01", {"A": "測試"})          # another question of the same days
    assert parsed == [] and [row["A"] for row in named["series"]] == [0.0, 10.0]
    assert [{key: value for key, value in row.items() if key != "A"} for row in named["series"]] == first["series"]
    assert progress.forward(tmp_path, "2026-10-01")["series"] == [] and parsed == ["log.jsonl"]     # another month
    del parsed[:]
    with open(folder / "log.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(rec("2026-10-02", 121.0, 102.01), ensure_ascii=False) + "\n")
    assert len(progress.forward(tmp_path, "2026-09-01")["series"]) == 3 and parsed == ["log.jsonl"]
