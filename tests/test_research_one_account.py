"""2026-12-11: the rules registered that day carried a setting the installed program did not know. At 13:50 3,357 of 8,346
accounts had no orders, at 15:30 none of 8,532 was recorded, and no check saw the first. One account's error stays its own,
the rules kept leave out the settings they do not use, and both are checked every day."""
import json
from datetime import date

import pytest
from test_stock_forward import RULE, at, build, track, weekdays

from quant_platform.research import invariants, knowledge, stock_forward
from quant_platform.research.after_close import FOLDER
from quant_platform.research.stock_forward import StockForwardTracker


def _with_an_unreadable_one(tmp_path):
    days = weekdays(date(2024, 1, 1), date(2026, 10, 9))
    build(tmp_path, days)
    track(tmp_path)
    path = tmp_path / "forward" / "stocks" / "tracked.json"
    good = json.loads(path.read_text(encoding="utf-8"))[0]
    bad = {**good, "rule_hash": "newer", "name": "新程式才有的設定", "rule": {**good["rule"], "not_yet_known": False}}
    path.write_text(json.dumps([bad, good], ensure_ascii=False), encoding="utf-8")
    return StockForwardTracker(tmp_path, min_quotes=1, experiments=False)


def test_one_unreadable_account_does_not_stop_the_others(tmp_path, caplog):
    tracker = _with_an_unreadable_one(tmp_path)
    written = tracker.record(date(2026, 10, 1), now=at(date(2026, 10, 1)))
    assert [record["rule_hash"] for record in written] == [RULE.rule_hash]
    assert [key for key, _why in tracker.failures] == ["newer"] and "not_yet_known" in tracker.failures[0][1]
    assert "1 of 2 accounts could not be recorded" in caplog.text
    live = tracker.tracked()
    found = invariants.unrecorded_accounts(live, tracker.records(), date(2026, 10, 1))
    assert not found["ok"] and "沒有紀錄的 1 個" in found["detail"] and "新程式才有的設定" in found["detail"]
    assert invariants.unrecorded_accounts(live[1:], tracker.records(), date(2026, 10, 1))["ok"]


def test_when_every_account_fails_the_run_stops_with_the_error(tmp_path, monkeypatch):
    tracker = _with_an_unreadable_one(tmp_path)
    monkeypatch.setattr(stock_forward, "ALL_FAIL", 1)
    with pytest.raises(ValueError, match="not_yet_known"):
        tracker.record(date(2026, 10, 1), now=at(date(2026, 10, 1)))


def test_the_after_close_orders_are_checked_to_the_last_account(tmp_path):
    day = date(2026, 12, 11)
    path = tmp_path / FOLDER / f"{day}.json"
    assert not invariants.after_close_orders(tmp_path, day)["ok"]
    path.parent.mkdir(parents=True)

    def judged(rules, finished):
        path.write_text(json.dumps({"total": len(rules), "rules": rules, "finished_at": finished}), encoding="utf-8")
        return invariants.after_close_orders(tmp_path, day)

    assert judged([{"rule_hash": "a"}], "2026-12-11T14:01:44+08:00")["ok"]
    failed = judged([{"rule_hash": "a"}, {"rule_hash": "b", "error": "1 validation error\nevent"}], "2026-12-11T14:01:44+08:00")
    assert not failed["ok"] and "失敗 1 個" in failed["detail"] and "validation error event" in failed["detail"]
    assert not judged([{"rule_hash": "a"}], "2026-12-11T14:25:00+08:00")["ok"] and not judged([{"rule_hash": "a"}], None)["ok"]


def test_a_rule_opened_from_the_months_list_keeps_only_the_settings_it_uses(tmp_path):
    from quant_platform.research.blend import five_days
    from quant_platform.research.daily import DailyRule
    from quant_platform.research.rolling import folder, opening

    rule = DailyRule(name="甲", factors={"momentum_3": 1.0}, check="weekly")
    rows = [{"trial": number, "name": item.name, "rule_hash": item.rule_hash, "spec": item.canonical(), "tier": "T0 候選", "passed": True}
            for number, item in enumerate((rule, five_days(rule)))]
    month = {"cutoff": "2026-08-31", "graded": rows}
    assert [item["rule"] for item in opening(month)] == [rule.canonical(), five_days(rule).canonical()]
    folder(tmp_path).mkdir(parents=True)
    (folder(tmp_path) / "2026-08-31.json").write_text(json.dumps(month, ensure_ascii=False), encoding="utf-8")
    tracker = StockForwardTracker(tmp_path, min_quotes=1, experiments=False)
    tracker.sync(date(2026, 10, 1))
    kept = {item["rule_hash"]: item["rule"] for item in tracker.tracked()}
    assert kept == {rule.rule_hash: rule.canonical(), five_days(rule).rule_hash: five_days(rule).canonical()}
    assert "event" not in json.dumps(kept)


def test_a_study_written_in_the_archived_documents_counts_as_written(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "research-pipeline.ps1").write_text(
        '    "oldflow" {\n        Invoke-Step "1" @("-m", "quant_platform.research", "daily", "--name", "x")\n    }\n', encoding="utf-8")
    research = tmp_path / "instance"
    (research / "pipelines").mkdir(parents=True)
    (research / "pipelines" / "oldflow.json").write_text(json.dumps(
        {"name": "oldflow", "status": "done", "finished_at": "2026-10-28T00:00:00"}), encoding="utf-8")
    assert knowledge.unrecorded(tmp_path, research) == ["oldflow"]
    (tmp_path / "docs" / "archive").mkdir(parents=True)
    (tmp_path / "docs" / "archive" / "research-criteria-2026-12-10.md").write_text("- `oldflow` 的結果", encoding="utf-8")
    assert knowledge.unrecorded(tmp_path, research) == []
