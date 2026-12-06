"""Append-only trial registry (S4-W01).

Every evaluation of a strategy spec is one trial, including failures, so
multiple-testing corrections can use the true number of attempts
(REQUIREMENTS §7). Records form a hash chain: each carries the previous
record's hash and its own hash over its content, so an edited or deleted
line breaks ``verify()``. Registering the same inputs again returns the
existing record instead of counting a new trial.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TAIPEI = ZoneInfo("Asia/Taipei")
GENESIS = "0" * 64


def _digest(payload: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


_PARSED: dict[str, object] = {}       # the last file parsed by ``TrialRegistry.records``
_PARSED_LOCK = threading.Lock()
_VERIFIED: dict[str, dict] = {}       # 2026-10-29: per file, the bytes already checked and where the chain stood
# 2026-10-27 (the gate moved to the 2020-10 track, research/daily.py gate): the windows starting in that track of a
# result registered before the windows kept them, run again by the engine and checked against the registered result
# (research/windows2020.py) — kept beside the registry, which stays as written (its chain is not touched)
SUPPLEMENT = "windows_since_2020.jsonl"


def whole_lines(path: Path) -> list[str]:
    """The file's lines that are written to their end. 2026-10-29: a record being appended right now has no line end
    yet and is read next time (as ``verify`` does) — every research flow appends while the board, the forward record and
    the pages read the registry, and half a line would stop the reader."""
    text = Path(path).read_text(encoding="utf-8")
    return [line for line in text[:text.rfind("\n") + 1].splitlines() if line.strip()]


def _appended(path: Path, offset: int, digest: bytes) -> tuple[list[str], int, bytes] | None:
    """(the whole lines after byte ``offset``, where they end, the digest of the bytes up to there); None when the
    bytes before ``offset`` are not the ones read last time (their digest) — the file was written anew, read it from
    the start. A line without its end yet is left for next time (as ``whole_lines``)."""
    raw = memoryview(Path(path).read_bytes())
    seen = hashlib.blake2b(raw[:offset], digest_size=16)
    if offset and seen.digest() != digest:
        return None
    new = bytes(raw[offset:])
    new = new[:new.rfind(b"\n") + 1]
    seen.update(new)
    lines = [line for line in new.decode("utf-8").replace("\r\n", "\n").split("\n") if line.strip()]
    return lines, offset + len(new), seen.digest()


def supplements(path: Path) -> dict[str, dict]:
    """input hash → the backfilled windows (``{"1y": summary, "3y": summary}``) of the registry at ``path``."""
    found = Path(path).with_name(SUPPLEMENT)
    output: dict[str, dict] = {}
    if found.is_file():
        for line in whole_lines(found):
            row = json.loads(line)
            output[row["input_hash"]] = row["windows"]
    return output


def _merged(row: dict, extra: dict[str, dict]) -> dict:
    windows = extra.get(row.get("input_hash"))
    metrics = row.get("metrics") or {}
    if not windows or not isinstance(metrics.get("windows"), dict):
        return row
    merged = {key: ({**value, "since_2020": windows[key]} if key in windows and isinstance(value, dict) else value)
              for key, value in metrics["windows"].items()}
    return {**row, "metrics": {**metrics, "windows": merged}}


@dataclass(frozen=True, slots=True)
class TrialRecord:
    trial_id: int
    kind: str
    period: str
    spec_hash: str
    spec_name: str
    input_hash: str
    data_fingerprint: str
    metrics: dict[str, object]
    report_file: str
    created_at: str
    prev_hash: str
    record_hash: str

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.kind, self.period, self.input_hash)


def current_basis(
    records: list[TrialRecord], period: str, kind: str = "candidate", fingerprint: str | None = None
) -> tuple[list[TrialRecord], list[TrialRecord]]:
    """Split one period's trials into those on the current data basis and older ones.

    All trials of a period see the same data (the whole catalog up to the
    period's end), so they share one fingerprint until the history is
    corrected or the catalog grows. The basis is ``fingerprint`` when given
    (computed from the dataset), else the newest trial's. Older trials stay in
    the registry; a rule that only ran on an older basis still counts as an
    attempt (``distinct_rules``), a rule re-run on a new basis counts once.
    """
    selected = [record for record in records if record.kind == kind and record.period == period]
    if not selected:
        return [], []
    # Stock-rule trials (research/stock_rules.py) have their own data family ("stocks:…"); they
    # count as attempts but never define the ETF basis the page and the statistics rank on.
    etf = [record for record in selected if not record.data_fingerprint.startswith("stocks:")]
    basis = fingerprint or (etf[-1].data_fingerprint if etf else selected[-1].data_fingerprint)
    return (
        [record for record in selected if record.data_fingerprint == basis],
        [record for record in selected if record.data_fingerprint != basis],
    )


def distinct_rules(records: list[TrialRecord]) -> int:
    """The number of attempts for the multiple-testing correction (owner's decision 2026-10-02):
    every different spec counts once, however many data bases or cost variants it ran on. A spec
    renamed or re-described has another hash and counts again (the conservative side)."""
    return len({record.spec_hash for record in records})


def _is_variant(record: TrialRecord) -> bool:
    return record.metrics.get("execution_lag") not in (None, 0) or record.metrics.get("cost_scale") not in (None, 1, 1.0)


def one_per_rule(records: list[TrialRecord]) -> list[TrialRecord]:
    """One record per spec: the main run (standard costs, no execution lag) before robustness
    variants, the earliest first. Only these carry a DSR and can become promotion candidates."""
    chosen: dict[str, TrialRecord] = {}
    for record in sorted(records, key=lambda item: (_is_variant(item), item.trial_id)):
        chosen.setdefault(record.spec_hash, record)
    return sorted(chosen.values(), key=lambda item: item.trial_id)


def engine_order(record) -> tuple[int, ...]:
    """The engine version of a record as numbers ("daily-1.5.0" → (1, 5, 0)); () when it has none."""
    import re

    engine = str((record.metrics or {}).get("engine") or "")
    return tuple(int(part) for part in re.findall(r"\d+", engine.split("-", 1)[-1])) if engine else ()


def newest(records, keep=None) -> dict[str, object]:
    """spec hash → its run on the newest engine, the latest of those (2026-10-16: a rerun on an older engine still
    running beside a newer one registers after it — the registry's order alone would show the older engine)."""
    output: dict[str, object] = {}
    for record in records:
        if keep is not None and not keep(record):
            continue
        old = output.get(record.spec_hash)
        if old is None or engine_order(record) >= engine_order(old):
            output[record.spec_hash] = record
    return output


class _locked:
    """A lock file next to the registry (created exclusively; one left over 10 minutes by a dead process is removed)."""

    def __init__(self, path: Path) -> None:
        self._lock = Path(str(path) + ".lock")

    def __enter__(self):
        import os
        import time

        self._lock.parent.mkdir(parents=True, exist_ok=True)
        while True:
            try:
                handle = os.open(self._lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(handle, str(os.getpid()).encode())
                os.close(handle)
                return self
            except (FileExistsError, PermissionError):   # Windows: a lock being deleted refuses with access denied
                try:
                    if time.time() - self._lock.stat().st_mtime > 600:
                        self._lock.unlink()
                        continue
                except OSError:
                    pass
                time.sleep(0.05)

    def __exit__(self, *_exc) -> None:
        try:
            self._lock.unlink()
        except OSError:
            pass


class TrialRegistry:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def records(self) -> list[TrialRecord]:
        """Every record; parsed once per version of the file (2026-10-17: a research page read the 5,000-line
        file 40 times — 6 s). A new list each call; the records themselves are shared, read them only."""
        if not self._path.is_file():
            return []
        stat = self._path.stat()
        extra_path = self._path.with_name(SUPPLEMENT)
        extra_stat = extra_path.stat() if extra_path.is_file() else None
        key = (str(self._path.resolve()), stat.st_mtime_ns, stat.st_size,
               extra_stat.st_mtime_ns if extra_stat else None, extra_stat.st_size if extra_stat else None)
        with _PARSED_LOCK:         # the kept list is extended in place: one reader at a time
            if _PARSED.get("key") != key:
                # 2026-12-07 (build/diag_registry.py): a batch reads the records before every trial and appends one after
                # it, so the whole file (138 MB, 56,429 records) was parsed again for every rule — 2.6 s each, and the
                # process grew 4-8 MB a read (monthend_a/b, 12/06: 8.6 -> 18 GB over 5,100 rules). The register only grows
                # at its end: when the bytes read last time are still there (their digest, 0.1 s), only what was
                # appended is parsed.
                grown = None
                if (_PARSED.get("key") and _PARSED["key"][0] == key[0] and _PARSED["key"][3:] == key[3:]
                        and stat.st_size > _PARSED.get("read", 0) > 0):     # the same size: written anew
                    grown = _appended(self._path, int(_PARSED["read"]), _PARSED["digest"])
                rows = [json.loads(line) for line in grown[0]] if grown else []
                # what was appended continues the chain of what is kept — else the file is another one: from its start
                if rows and (not _PARSED["records"]
                             or rows[0].get("prev_hash") != _PARSED["records"][-1].record_hash):
                    grown = None
                if grown is None:
                    extra = supplements(self._path)
                    lines, read, digest = _appended(self._path, 0, b"")
                    _PARSED.update(extra=extra, records=[TrialRecord(**_merged(json.loads(line), extra)) for line in lines])
                else:
                    _lines, read, digest = grown
                    extra = _PARSED["extra"]
                    _PARSED["records"].extend(TrialRecord(**_merged(row, extra)) for row in rows)
                _PARSED.update(key=key, read=read, digest=digest)
            return list(_PARSED["records"])

    def written(self) -> list[TrialRecord]:
        """Every record exactly as written (no backfilled windows) — what the chain covers."""
        if not self._path.is_file():
            return []
        return [TrialRecord(**json.loads(line)) for line in whole_lines(self._path)]

    def find(self, kind: str, period: str, input_hash: str) -> TrialRecord | None:
        return next(
            (record for record in self.records() if record.key == (kind, period, input_hash)), None
        )

    def register(
        self,
        *,
        kind: str,
        period: str,
        spec_hash: str,
        spec_name: str,
        input_hash: str,
        data_fingerprint: str,
        metrics: dict[str, object],
        report_file: str = "",
    ) -> TrialRecord:
        with _locked(self._path):           # 2026-10-16: pipelines run side by side; one writer at a time keeps the chain
            return self._register(kind=kind, period=period, spec_hash=spec_hash, spec_name=spec_name,
                                  input_hash=input_hash, data_fingerprint=data_fingerprint, metrics=metrics,
                                  report_file=report_file)

    def _register(self, *, kind, period, spec_hash, spec_name, input_hash, data_fingerprint, metrics,
                  report_file) -> TrialRecord:
        existing = self.find(kind, period, input_hash)
        if existing is not None:
            return existing
        records = self.records()
        body = {
            "trial_id": len(records) + 1,
            "kind": kind,
            "period": period,
            "spec_hash": spec_hash,
            "spec_name": spec_name,
            "input_hash": input_hash,
            "data_fingerprint": data_fingerprint,
            "metrics": metrics,
            "report_file": report_file,
            "created_at": datetime.now(TAIPEI).isoformat(timespec="seconds"),
            "prev_hash": records[-1].record_hash if records else GENESIS,
        }
        record = TrialRecord(**body, record_hash=_digest(body))
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({**body, "record_hash": record.record_hash}, ensure_ascii=False) + "\n")
        return record

    def count(self, kind: str | None = None, period: str | None = None) -> int:
        return sum(
            1 for record in self.records()
            if (kind is None or record.kind == kind) and (period is None or record.period == period)
        )

    def verify(self) -> list[str]:
        """Problems found in the chain; an empty list means intact. 2026-10-29: the research overview verified all 12,000
        records on every load (1.06 of its 1.5 seconds) — while the bytes already checked are unchanged (their digest),
        only the records appended since are checked, carrying on from the last one."""
        if not self._path.is_file():
            return []
        data = self._path.read_bytes()
        data = data[:data.rfind(b"\n") + 1]                 # a line being appended is checked next time
        name = str(self._path.resolve())
        kept = _VERIFIED.get(name)
        start, index, previous, problems = 0, 0, GENESIS, []
        if kept and len(data) >= kept["size"] and hashlib.sha256(data[:kept["size"]]).hexdigest() == kept["digest"]:
            start, index, previous, problems = kept["size"], kept["index"], kept["previous"], list(kept["problems"])
        for line in data[start:].decode("utf-8").splitlines():
            if not line.strip():
                continue
            index += 1
            record = TrialRecord(**json.loads(line))
            body = {field: getattr(record, field) for field in TrialRecord.__slots__ if field != "record_hash"}
            if record.trial_id != index:
                problems.append(f"第 {index} 筆的編號是 {record.trial_id}")
            if record.prev_hash != previous:
                problems.append(f"第 {index} 筆的前一筆雜湊不符（紀錄被刪除或重排）")
            if _digest(body) != record.record_hash:
                problems.append(f"第 {index} 筆內容與雜湊不符（紀錄被修改）")
            previous = record.record_hash
        _VERIFIED[name] = {"size": len(data), "digest": hashlib.sha256(data).hexdigest(), "index": index,
                           "previous": previous, "problems": list(problems)}
        return problems
