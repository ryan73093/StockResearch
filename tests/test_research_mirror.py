"""2026-10-19 (使用者：評估專案可能失敗的原因並排除): the second copy on another disk."""
import os
import sys
import zipfile
from datetime import datetime

import pytest

from quant_platform.research.mirror import BY_FOLDER, mirror, status


def build(instance):
    research = instance / "research"
    (research / "reports").mkdir(parents=True)
    (research / "scans" / "x").mkdir(parents=True)
    (research / "forward" / "stocks").mkdir(parents=True)
    (research / "trials.jsonl").write_text('{"trial_id": 1}\n', encoding="utf-8")
    (research / "reports" / "a.json").write_text("{}", encoding="utf-8")
    (research / "scans" / "x" / "big.npy").write_bytes(b"0" * 100)
    (research / "forward" / "stocks" / "log.jsonl").write_text("{}\n", encoding="utf-8")
    daily = instance / "backups" / "daily"
    daily.mkdir(parents=True)
    for day in range(1, 10):
        (daily / f"quant_platform-202610{day:02d}-030000.db").write_bytes(b"db")


def test_the_mirror_copies_what_cannot_be_rebuilt_and_only_what_changed(tmp_path):
    instance, target = tmp_path / "instance", tmp_path / "other-disk"
    build(instance)
    first = mirror(instance, target, datetime(2026, 10, 19, 3, 30))
    assert first["copied"] == 3 and (target / "research" / "trials.jsonl").is_file()
    assert not (target / "research" / "scans").exists()                     # the search caches are rebuilt, not copied
    assert first["database"] == "quant_platform-20261009-030000.db" and (target / "db" / first["database"]).is_file()
    with zipfile.ZipFile(target / "snapshots" / "20261019.zip") as bundle:
        assert set(bundle.namelist()) == {"trials.jsonl", "forward/stocks/log.jsonl"}
    again = mirror(instance, target, datetime(2026, 10, 20, 3, 30))
    assert again["copied"] == 0                                              # nothing changed, nothing copied
    (instance / "research" / "trials.jsonl").write_text('{"trial_id": 1}\n{"trial_id": 2}\n', encoding="utf-8")
    (instance / "research" / "reports" / "a.json").unlink()                 # lost here …
    third = mirror(instance, target, datetime(2026, 10, 21, 3, 30))
    assert third["copied"] == 1 and (target / "research" / "reports" / "a.json").is_file()   # … still there
    assert status(target)["copied"] == 1 and status("") is None


def test_old_databases_and_snapshots_are_pruned(tmp_path):
    instance, target = tmp_path / "instance", tmp_path / "other-disk"
    build(instance)
    daily = instance / "backups" / "daily"
    for day in range(10, 20):
        (daily / f"quant_platform-202610{day:02d}-030000.db").write_bytes(b"db")
        mirror(instance, target, datetime(2026, 10, day, 3, 30))
    assert len(list((target / "db").glob("*.db"))) == 7
    for day in range(1, 32):
        mirror(instance, target, datetime(2026, 12, day, 3, 30))
    assert len(list((target / "snapshots").glob("*.zip"))) == 30
    assert not list(target.rglob("*.partial")) and os.path.isfile(target / "mirror.json")


def test_what_is_only_kept_stays_on_the_other_disk_alone(tmp_path):
    """2026-12-06 (D-064): the older database backups and statistics leave this disk once the copy is the same."""
    instance, target = tmp_path / "instance", tmp_path / "other-disk"
    build(instance)
    daily, stats = instance / "backups" / "daily", instance / "research" / "stats"
    (target / "db").mkdir(parents=True)
    for path in daily.glob("*.db"):
        (target / "db" / path.name).write_bytes(path.read_bytes())
    (target / "db" / "quant_platform-20261005-030000.db").write_bytes(b"d?")       # a damaged copy: this one stays here
    stats.mkdir()
    for number in range(13):
        (stats / f"daily-recent-202612{number + 1:02d}-000000.json").write_text(str(number), encoding="utf-8")
    (stats / "development-20261001-000000.json").write_text("{}", encoding="utf-8")
    found = mirror(instance, target, datetime(2026, 12, 14, 3, 30))
    assert [path.name[15:23] for path in sorted(daily.glob("*.db"))] == ["20261001", "20261002", "20261005", "20261008", "20261009"]
    # 10/01 and 10/02 are older than the seven kept there: no copy, so they stay (the backup itself keeps seven here)
    assert sorted(path.name for path in stats.glob("*.json"))[0] == "daily-recent-20261204-000000.json"
    assert len(list(stats.glob("daily-recent-*.json"))) == 10 and (stats / "development-20261001-000000.json").is_file()
    assert len(list((target / "research" / "stats").glob("*.json"))) == 14 and found["retired"] == 4 + 3
    again = mirror(instance, target, datetime(2026, 12, 15, 3, 30))
    assert again["copied"] == 0 and again["retired"] == 0
    assert len(list((target / "research" / "stats").glob("*.json"))) == 14                  # still there


def test_a_branch_folder_is_looked_into_only_after_something_was_written(tmp_path):
    instance, target = tmp_path / "instance", tmp_path / "other-disk"
    build(instance)
    stock = instance / "research" / BY_FOLDER / "2330"
    stock.mkdir(parents=True)
    (stock / "2026-11-19.json.gz").write_bytes(b"a")
    os.utime(stock, (1_790_000_000, 1_790_000_000))
    assert mirror(instance, target, datetime(2026, 12, 14, 3, 30))["files"] == 4
    assert mirror(instance, target, datetime(2026, 12, 15, 3, 30))["files"] == 3              # nothing new: not looked into
    (stock / "2026-11-20.json.gz").write_bytes(b"b")
    later = (target / "research" / BY_FOLDER / "2330").stat().st_mtime + 60
    os.utime(stock, (later, later))
    third = mirror(instance, target, datetime(2026, 12, 16, 3, 30))
    assert third["copied"] == 1 and (target / "research" / BY_FOLDER / "2330" / "2026-11-20.json.gz").is_file()


@pytest.mark.skipif(sys.platform != "win32", reason="a junction is Windows'")
def test_a_folder_moved_to_the_other_disk_is_still_copied(tmp_path):
    import _winapi

    instance, target, moved = tmp_path / "instance", tmp_path / "other-disk", tmp_path / "data" / "gbm-1.0.0"
    build(instance)
    moved.mkdir(parents=True)
    (moved / "2026.pkl").write_bytes(b"model")
    (instance / "research" / "models").mkdir()
    _winapi.CreateJunction(str(moved), str(instance / "research" / "models" / "gbm-1.0.0"))
    assert mirror(instance, target, datetime(2026, 12, 14, 3, 30))["copied"] == 4
    assert (target / "research" / "models" / "gbm-1.0.0" / "2026.pkl").read_bytes() == b"model"
