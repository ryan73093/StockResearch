"""2026-12-07 (網站背景更新每輪佔多少): a result kept on disk until what it was computed from changes.

The forward log is 561 MB and its archive 1.4 GB (12-07). The chained forward record and the accounts' summary parse
them, and every process that asks — the pages' warm-up round every five minutes, a status report, a batch's statistics
step — parsed them again, although the files change once a trading day: 75 s and several GB each time.

``remembered`` keeps one file per name and per version of the code (``cache/memo/<code>/<name>.pkl``) holding the value
and the key it was computed for. The key is the caller's: ``signature`` of the files read, the day, the costs. Another
key, another version of the code, a file that cannot be read: computed again and written. A value that cannot be
written is logged and still returned. The files are this project's own (pickle is not read from anywhere else).
"""

from __future__ import annotations

import logging
import os
import pickle
import shutil
import time
from pathlib import Path

from quant_platform.research import files

FOLDER = Path("cache") / "memo"
KEEP_OTHER_VERSIONS = 2 * 24 * 3600        # seconds a folder of another version of the code stays after its last write
_CODE: str | None = None
logger = logging.getLogger(__name__)


def code() -> str:
    """The running code's stamp (dashboard.warm.code_stamp: the package's Python files), worked out once a process."""
    global _CODE
    if _CODE is None:
        from quant_platform.dashboard.warm import code_stamp

        _CODE = code_stamp()
    return _CODE


def signature(paths, base: str | Path | None = None) -> tuple:
    """What a file's content is taken to be: its name (under ``base`` when given, so two processes naming the folder
    differently agree), its time and its size; a missing file is its name alone."""
    found = []
    for path in paths:
        path = Path(path)
        try:
            name = path.relative_to(base).as_posix() if base is not None else path.name
        except ValueError:
            name = path.name
        try:
            stat = path.stat()
        except OSError:
            found.append((name,))
            continue
        found.append((name, stat.st_mtime_ns, stat.st_size))
    return tuple(found)


def path_of(research: str | Path, name: str) -> Path:
    return Path(research) / FOLDER / code() / ("".join(ch if ch.isalnum() else "-" for ch in name) + ".pkl")


def remembered(research: str | Path, name: str, key, compute):
    """``compute()``, or the value kept for the same ``key`` by this version of the code."""
    path = path_of(research, name)
    try:
        with open(path, "rb") as handle:
            saved = pickle.load(handle)
        if isinstance(saved, dict) and saved.get("key") == key:
            return saved["value"]
    except FileNotFoundError:
        pass
    except Exception:                                   # a broken or half-written file: compute again
        logger.warning("memo %s could not be read; computed again", path, exc_info=True)
    value = compute()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(f"{path.name}.{os.getpid()}.partial")
        with open(partial, "wb") as handle:
            pickle.dump({"key": key, "value": value}, handle, protocol=pickle.HIGHEST_PROTOCOL)
        files.replace(partial, path, wait=10.0)
        _prune(path.parent)
    except Exception:                                   # the value is still the value
        logger.warning("memo %s could not be written", path, exc_info=True)
    return value


def _prune(current: Path) -> None:
    """Folders of other versions of the code not written to for two days go (the source tree and the installed site
    may be two versions at once; both keep theirs)."""
    for other in current.parent.iterdir():
        if not other.is_dir() or other == current:
            continue
        newest = max((item.stat().st_mtime for item in other.iterdir()), default=0.0)
        if time.time() - newest > KEEP_OTHER_VERSIONS:
            shutil.rmtree(other, ignore_errors=True)
