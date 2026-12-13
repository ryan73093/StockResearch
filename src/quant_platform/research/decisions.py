"""Forward decisions kept as they were made (2026-10-15).

The forward record, the common-start board and the after-close orders each replay a rule from its start with
today's data. Data that arrives after a decision — the evening's revenue table, the next night's news flags, a
model retrained, a corrected report — then changed a decision already taken, and a recorded account jumped to
holdings it never traded into (10-15: 108 accounts failed the reconciliation). Here each replay's decisions — the
list the rule wants on every session it decides, after the market's limits, and the sessions it must decide again
— are written down for the days it has recorded; a later replay takes those days as they are and ranks only the
new ones (``daily.daily_rankings(fixed=...)``). The after-close orders write the day's decisions at 13:50, so the
15:30 record keeps what the orders said.

One file, ``forward/stocks/decisions.json``: ``{key: {"through": day, "days": {day: [symbols]}, "pending": {...}}}``
(``pending``, engine 1.5.0: the orders the market refused that are still to be tried — the sells and the number of
places to fill; entries written before 1.5.0 have ``again_after``: the next session decides again in full), the key
being the account (rule hash and start day, a blend's sleeve numbered after ``#``).

2026-11-17: the lists were kept and the sizes were not. Each replay computed again, with the day's data, how much of
the account every pick takes (``daily_weights``: 1 / volatility, or 1 / the risk model's drop chance — a score read
from the networks for every session after the kept ones), how much of it stays invested (``exposure_schedule``) and
the sessions it parks (``account_parking``). On 11-16 and 11-17 the replays sized 11-10, 11-11 and 11-16 differently
from the records of those days: 293 accounts held one to five shares more or fewer than the day before plus the
day's trades (the 16:00 check 「前向帳戶對帳 0 問題」). ``sizing`` keeps the three with the lists — an entry's
``sizing``: ``{"through": day, "weights": {day: {symbol: share}}, "exposure": {day: share}, "parked": [days]}`` —
and a later replay takes the days up to ``through`` as they are.
"""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path

from quant_platform.research import files


def key(rule_hash: str, start: date, sleeve: int | None = None) -> str:
    return f"{rule_hash}@{start.isoformat()}" + (f"#{sleeve}" if sleeve is not None else "")


class DecisionsUnreadable(RuntimeError):
    """The decisions file is there and could not be read (held by another process past the wait, or not JSON)."""


_SHARED: dict[str, tuple] = {}


class DecisionStore:
    def __init__(self, research: str | Path, shared: bool = False) -> None:
        """``shared``: for a page that only reads (a rule's forward page). The file is 66 MB; parsing it for every click
        took 0.6 s of a 0.9 s page (2026-11-21, 使用者：整個 UI 非常慢). The parse is kept while the file's stamp stays;
        this class never changes ``_data`` in place (kept entries are new dicts, ``_drop`` and ``_save`` read the file
        again themselves), so a store that writes does not use it."""
        self.path = Path(research) / "forward" / "stocks" / "decisions.json"
        self._kept: dict[str, dict] = {}
        self._loaded_at = time.time()            # 2026-10-22: what was dropped after this is not written back
        self._data = self._shared() if shared else self._read()

    def _shared(self) -> dict:
        try:
            stat = self.path.stat()
        except OSError:
            return self._read()
        stamp = (stat.st_mtime_ns, stat.st_size)
        held = _SHARED.get(str(self.path))
        if held is not None and held[0] == stamp:
            return held[1]
        data = self._read()
        _SHARED[str(self.path)] = (stamp, data)
        return data

    def _read(self, wait: float = 60.0) -> dict:
        """The file's accounts; none only when there is no file. 2026-11-12 (system review of 11-10, root cause 5): a
        read that failed was taken as an empty file in three places — the replay then decided the recorded days again
        with today's data, and ``_save`` and ``_drop`` wrote the file back without the other accounts. A file held by
        another process (a writer putting the new one in its place) is read again for up to ``wait`` seconds; one that
        still cannot be read, or is not JSON, stops the run (``DecisionsUnreadable``) and nothing is written over it."""
        deadline = time.monotonic() + wait
        while True:
            if not self.path.is_file():
                return {}
            try:
                return json.loads(self.path.read_text(encoding="utf-8"))
            except OSError as error:
                if time.monotonic() >= deadline:
                    raise DecisionsUnreadable(f"{self.path} 讀不到（{error}）；沒有寫入任何東西") from error
                time.sleep(0.05)
            except ValueError as error:
                raise DecisionsUnreadable(
                    f"{self.path} 不是完整的 JSON（{error}）；沒有寫入任何東西，請從備份或 decisions-archive.json 檢查") from error

    def fixed(self, name: str) -> dict | None:
        """The decisions kept for an account: through (last day), days (day -> symbols), again_after."""
        entry = self._kept.get(name) or self._data.get(name)
        if not entry:
            return None
        return {"through": date.fromisoformat(entry["through"]),
                "days": {date.fromisoformat(day): list(symbols) for day, symbols in entry["days"].items()},
                "pending": entry.get("pending"), "again_after": bool(entry.get("again_after"))}

    def why(self, name: str) -> dict[str, dict[str, str]]:
        """2026-10-19 (使用者：每一筆買賣要有原因): day (ISO) -> symbol -> why it came in or left, as decided."""
        entry = self._kept.get(name) or self._data.get(name) or {}
        return dict(entry.get("why") or {})

    def add_why(self, name: str, why: dict) -> None:
        """2026-10-19: reasons for days kept before reasons were written down (``explain_backfill``); a day that has
        its reason keeps it."""
        entry = self._kept.get(name) or self._data.get(name)
        if not entry:
            return
        reasons = dict(entry.get("why") or {})
        for day, notes in why.items():
            reasons.setdefault(day.isoformat() if isinstance(day, date) else str(day), dict(notes))
        self._kept[name] = {**entry, "why": reasons}

    def keep(self, name: str, ranks: dict[date, list[str]], pending: dict | None, through: date,
             why: dict | None = None) -> None:
        """Write down an account's decisions up to ``through`` (never moving an earlier ``through`` back); ``why``
        (day -> symbol -> reason) is added to what was kept, a day's reasons written once."""
        entry = self._kept.get(name) or self._data.get(name)
        if entry and date.fromisoformat(entry["through"]) > through:
            return
        reasons = dict((entry or {}).get("why") or {})
        for day, notes in (why or {}).items():
            stamp = day.isoformat() if isinstance(day, date) else str(day)
            if stamp <= through.isoformat() and stamp not in reasons:
                reasons[stamp] = dict(notes)
        self._kept[name] = {"through": through.isoformat(),
                            "days": {day.isoformat(): list(symbols) for day, symbols in sorted(ranks.items()) if day <= through},
                            "pending": pending or None, "why": reasons,
                            **({"sizing": entry["sizing"]} if entry and entry.get("sizing") else {})}

    def sized(self, name: str) -> dict | None:
        """The sizes kept for an account (module text, 2026-11-17), or None."""
        entry = self._kept.get(name) or self._data.get(name) or {}
        return entry.get("sizing") or None

    def keep_sizing(self, name: str, kept: dict) -> None:
        """Write the sizes down with the account's decisions (an account with no decisions kept has none to go with;
        never moving an earlier ``through`` back)."""
        entry = self._kept.get(name) or self._data.get(name)
        if not entry:
            return
        old = entry.get("sizing")
        if old and old["through"] > kept["through"]:
            return
        self._kept[name] = {**entry, "sizing": kept}

    def _locked(self):
        """2026-10-30: the file read, merged and written by one process at a time — two writers (the after-close orders
        and a research flow's forward step, both at 13:5x) each read the file, merged their own and wrote it back, the
        later one dropping what the earlier one had just written."""
        from quant_platform.research.shared_steps import exclusive

        return exclusive(self.path.with_name("decisions.json.lock"))

    def drop(self, names: set[str]) -> dict[str, dict]:
        """2026-10-21: take these accounts' decisions off the file (an account recorded again from its start with a
        retrained model); returns what was taken off, for the archive."""
        with self._locked():
            return self._drop(names)

    def _drop(self, names: set[str]) -> dict[str, dict]:
        current = self._read()
        taken = {name: current.pop(name) for name in list(current) if name in names}
        if taken:
            from quant_platform.research.evidence import preserve
            preserve(self.path.parent, "removed", taken)
            partial = self.path.with_suffix(".partial")
            partial.write_text(json.dumps(current, ensure_ascii=False), encoding="utf-8")
            files.replace(partial, self.path, wait=300.0)
            marks = self._dropped()
            marks.update({name: time.time() for name in names})
            tomb = self.path.with_name("decisions-dropped.json")
            files.write_text(tomb, json.dumps(marks, ensure_ascii=False))
        self._data = current
        self._kept = {name: entry for name, entry in self._kept.items() if name not in names}
        return taken

    def _dropped(self) -> dict[str, float]:
        """name -> when it was dropped (an account recorded again from its start)."""
        try:
            return json.loads(self.path.with_name("decisions-dropped.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def save(self) -> None:
        """Merge what this run kept into the file as it is now (another process may have written meanwhile)."""
        if not self._kept:
            return
        with self._locked():
            self._save()

    def _save(self) -> None:
        from quant_platform.research.evidence import preserve
        current = self._read()
        dropped = self._dropped()
        changes = {}
        for name, entry in self._kept.items():
            # 2026-10-22 (194 accounts out of step): decisions read before the account was dropped and started again
            # are the old ones — a process that read them earlier must not write them back over the new
            if dropped.get(name, 0.0) > self._loaded_at:
                continue
            old = current.get(name)
            if old and old["through"] > entry["through"]:
                continue
            if old != entry:
                changes[name] = {"before": old, "after": entry}
            current[name] = entry
        preserve(self.path.parent, "decisions", changes)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        partial = self.path.with_suffix(".partial")
        partial.write_text(json.dumps(current, ensure_ascii=False), encoding="utf-8")
        files.replace(partial, self.path, wait=300.0)      # 2026-10-29: a reader holding it (research/files.py)
        self._data, self._kept = current, {}


def rankings(fp, rule, start: date, end: date, store: DecisionStore | None = None, name: str | None = None,
             through: date | None = None) -> dict[date, list[str]]:
    """``daily_rankings`` taking the decisions kept under ``name`` as made, then keeping the new ones up to
    ``through``."""
    from quant_platform.research.daily import daily_rankings

    if store is None or name is None:
        return daily_rankings(fp, rule, start, end)
    trace: dict = {}
    ranks = daily_rankings(fp, rule, start, end, fixed=store.fixed(name), trace=trace)
    if through is not None:
        sessions = [day for day in fp.sessions if start <= day <= end]
        lag = 1 if getattr(rule, "execution", "same") in ("next", "open", "split") else 0
        resume = next((day for number, day in enumerate(sessions)            # the first session decided live
                       if number + lag < len(sessions) and sessions[number + lag] > through), None)
        pending = trace["pending"].get(resume) if resume is not None else trace["pending_after"]
        store.keep(name, ranks, pending, through, trace.get("why"))
    return ranks


def sizing(data, fp, rule, costs, ranks: dict[date, list[str]], start: date, store: DecisionStore | None = None,
           name: str | None = None, through: date | None = None) -> tuple[dict | None, set | None, dict | None]:
    """(weights, parked, exposure) for ``simulate_daily``: the days kept under ``name`` as they were sized, the later
    ones as the data says now — and, up to ``through``, kept (module text, 2026-11-17). Without a store: computed."""
    from quant_platform.research.daily import account_parking, daily_weights, exposure_schedule

    weights = daily_weights(fp, rule, ranks)
    parked = account_parking(data, fp, rule, costs)
    exposure = exposure_schedule(data, fp, rule, costs)
    if store is None or name is None:
        return weights, parked, exposure
    kept = store.sized(name)
    if kept:
        last = date.fromisoformat(kept["through"])
        if weights is not None:
            weights = dict(weights)                # the computed ones may be shared between accounts: never changed
            for stamp, shares in (kept.get("weights") or {}).items():
                day = date.fromisoformat(stamp)
                if day in ranks and set(shares) == set(ranks[day]):
                    weights[day] = dict(shares)
        if exposure is not None:
            exposure = {**exposure,
                        **{date.fromisoformat(stamp): share for stamp, share in (kept.get("exposure") or {}).items()}}
        if parked is not None:
            parked = ({day for day in parked if not start <= day <= last}
                      | {date.fromisoformat(stamp) for stamp in kept.get("parked") or []})
    if through is not None:
        store.keep_sizing(name, {
            "through": through.isoformat(),
            "weights": {day.isoformat(): {symbol: float(share) for symbol, share in shares.items()}
                        for day, shares in sorted((weights or {}).items()) if start <= day <= through},
            "exposure": {day.isoformat(): float(share) for day, share in sorted((exposure or {}).items())
                         if start <= day <= through},
            "parked": sorted(day.isoformat() for day in parked or () if start <= day <= through)})
    return weights, parked, exposure
