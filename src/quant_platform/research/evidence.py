"""Publish complete new evidence files without replacing any previous edition."""
import gzip
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def publish(path: Path, data: bytes) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        temp.write_bytes(data)
        try:
            os.link(temp, path)
        except FileExistsError:
            return False
        return True
    finally:
        temp.unlink(missing_ok=True)


def preserve(folder: Path, kind: str, rows) -> None:
    if not rows:
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = folder / "evidence" / kind / f"{stamp}-{uuid4().hex}.json.gz"
    data = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    if not publish(target, gzip.compress(data, compresslevel=1)):
        raise FileExistsError(target)
