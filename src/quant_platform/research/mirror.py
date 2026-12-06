"""2026-10-19 (使用者：評估這個專案可能會失敗的原因，給予排除): a second copy of what cannot be rebuilt, on another disk.

The nightly database backup (03:00, seven copies) sits on the same disk as the database, and nothing copied the
research folder at all: the trial registry and its reports (every trial ever run, the chain the statistics rest on),
the forward accounts' records, the monthly selections, the trained models, the long price history. A failing disk
would take all of it. Each night, to ``RESEARCH_MIRROR_DIR`` (another physical disk):

- research/: every file new or changed since the last run (by size and time) — never deleting there, so a file lost
  or damaged here is still there; the search caches (scans), logs, job records and pipeline records are left out
  (they are rebuilt or only describe runs);
- db/: the newest nightly database backup, seven kept;
- snapshots/<date>.zip: the registry, the forward records and the monthly selections as they were that night, 30 kept
  (a damaged registry copied over the mirror can be taken back from a day before).

2026-12-06 (D-064, 使用者：不影響性能的歷史資料搬到 D 槽): what is only kept, never read, stays on the other disk alone —
once the copy there is the same byte for byte, the database backups but the newest KEEP_DATABASES_HERE and the daily
rules' statistics but the newest KEEP_STATS_HERE (the pages read the newest only; 239 files, 1.15 GB that day) are
removed here. Nothing is removed when the copy failed or differs.
"""

from __future__ import annotations

import filecmp
import json
import os
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

SKIPPED = ("scans", "logs", "jobs", "pipelines")
SNAPSHOT = ("trials.jsonl", "forward", "rolling")
KEEP_DATABASES = 7
KEEP_SNAPSHOTS = 30
KEEP_DATABASES_HERE = 2
KEEP_STATS_HERE = 10
# 729,434 of the 932,759 files: a stock's folder is looked into only when something was written in it since it was
# copied (every writer replaces whole files, which changes the folder's time)
BY_FOLDER = Path("history") / "raw" / "finmind" / "branches"


def _changed(source: Path, target: Path) -> bool:
    if not target.is_file():
        return True
    here, there = source.stat(), target.stat()
    return here.st_size != there.st_size or int(here.st_mtime) > int(there.st_mtime)


def _files(research: Path, copies: Path):
    """Every file to look at: SKIPPED is not walked (the searches' folder is a junction to a hard disk), the junctions
    the moved folders left (scripts/move-to-d.ps1) are, and BY_FOLDER's unchanged folders are left out."""
    for folder, names, files in os.walk(research, followlinks=True):
        here = Path(folder)
        relative = here.relative_to(research)
        if relative == Path("."):
            names[:] = [name for name in names if name not in SKIPPED]
        if relative == BY_FOLDER:
            names[:] = [name for name in names if not _copied_whole(here / name, copies / relative / name)]
        for name in files:
            yield here / name


def _copied_whole(source: Path, target: Path) -> bool:
    return target.is_dir() and source.stat().st_mtime < target.stat().st_mtime


def _retire(paths: list[Path], keep: int, copies: Path) -> int:
    """Remove all but the newest ``keep`` of ``paths`` (oldest first) whose copy is the same byte for byte."""
    gone = 0
    for path in paths[:-keep]:
        copy = copies / path.name
        if copy.is_file() and filecmp.cmp(path, copy, shallow=False):
            path.unlink()
            gone += 1
    return gone


def mirror(instance: str | Path, target: str | Path, now: datetime | None = None) -> dict[str, object]:
    """Copy ``instance``/research (but SKIPPED) and the newest database backup to ``target``; a dated snapshot of the
    registry and the forward records. Returns what was copied."""
    instance, target = Path(instance), Path(target)
    now = now or datetime.now()
    research = instance / "research"
    copied = files = size = 0
    for source in _files(research, target / "research"):
        if source.suffix in (".partial", ".tmp") or not source.is_file():
            continue
        relative = source.relative_to(research)
        files += 1
        destination = target / "research" / relative
        if _changed(source, destination):
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            copied += 1
            size += source.stat().st_size
    databases = sorted((instance / "backups" / "daily").glob("*.db"))
    database = None
    if databases:
        newest = databases[-1]
        destination = target / "db" / newest.name
        if not destination.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(newest, destination)
        database = newest.name
        for old in sorted((target / "db").glob("*.db"))[:-KEEP_DATABASES]:
            old.unlink()
    retired = (_retire(databases, KEEP_DATABASES_HERE, target / "db")
               + _retire(sorted((research / "stats").glob("daily-recent-*.json")), KEEP_STATS_HERE,
                         target / "research" / "stats"))
    snapshots = target / "snapshots"
    snapshots.mkdir(parents=True, exist_ok=True)
    archive = snapshots / f"{now:%Y%m%d}.zip"
    partial = archive.with_suffix(".partial")
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in SNAPSHOT:
            path = research / name
            for item in ([path] if path.is_file() else sorted(path.rglob("*")) if path.is_dir() else []):
                if item.is_file():
                    bundle.write(item, item.relative_to(research).as_posix())
    os.replace(partial, archive)
    for old in sorted(snapshots.glob("*.zip"))[:-KEEP_SNAPSHOTS]:
        old.unlink()
    result = {"at": now.isoformat(timespec="seconds"), "target": str(target), "files": files, "copied": copied,
              "copied_bytes": size, "database": database, "snapshot": archive.name, "retired": retired}
    (target / "mirror.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def status(target: str | Path | None) -> dict[str, object] | None:
    """The last run's record (the system page), or None when there is no mirror."""
    if not target:
        return None
    path = Path(target) / "mirror.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"target": str(target), "at": None}
