"""2026-12-11 (D-046 第 3 項; build/compare_inputs.py): a forward decision judged on what the 13:50 orders read, not on
the day's final data.

The after-close orders keep the day's column of every factor they computed (``after_close.keep_inputs``, from 12/08).
Measured on 12/08-12/10: 88 of 118 inputs equal the ones computed later from the files to the last digit; the others are
the three read off the day's turnover and volume (the table has no after-hours trades yet) and the models that read
them — with the day's 13:50 table put back 117 of 118 are equal. ``AsRead`` is the factor panel with those days' columns
as they were read; ``decided_so`` takes a day's decision again on it, the decisions before it as they were kept."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np


class AsRead:
    """``fp`` with the columns of the days whose inputs were kept replaced by what was read. Everything else (prices,
    the market, industries) is ``fp``'s own; nothing is written into ``fp``."""

    def __init__(self, fp, inputs: dict[date, dict[str, dict[str, float]]]) -> None:
        self._fp = fp
        self._days = {day: values for day, values in inputs.items() if values and day in fp.index}
        # the judgements made from the day's columns are made again; the moving averages of the prices are not the day's
        self._cache = {name: value for name, value in fp._cache.items() if name == "__rising__"}
        self._memo = None
        self.turnover_20 = np.array(fp.turnover_20, copy=True)
        for day, values in self._days.items():
            if "liquidity" in values:                     # the factor is the logarithm of the 20-session turnover
                column = self._column(values["liquidity"])
                known = np.isfinite(column)
                self.turnover_20[known, fp.index[day]] = np.exp(column[known])

    @property
    def days(self) -> list[date]:
        return sorted(self._days)

    def _column(self, values: dict[str, float]) -> np.ndarray:
        return np.array([values.get(symbol, np.nan) for symbol in self._fp.symbols], dtype=float)

    def matrix(self, factor: str) -> np.ndarray:
        if factor not in self._cache:
            table = np.array(self._fp.matrix(factor), copy=True)
            listed = [symbol for symbol in self._fp.symbols]
            for day, values in self._days.items():
                kept = values.get(factor)
                if kept is None:
                    continue
                at = [row for row, symbol in enumerate(listed) if symbol in kept]
                table[at, self._fp.index[day]] = [kept[listed[row]] for row in at]
            self._cache[factor] = table
        return self._cache[factor]

    def __getattr__(self, name: str):
        """Only what this class does not have: the panel's methods run on this object, its data are the panel's."""
        if name.startswith("__") or name == "_fp":
            raise AttributeError(name)
        found = getattr(type(self._fp), name, None)
        if callable(found):
            return found.__get__(self, type(self))
        return getattr(self._fp, name)


def inputs_of(research: Path, first: date, last: date) -> dict[date, dict[str, dict[str, float]]]:
    """The inputs kept from ``first`` to ``last``, by day."""
    from quant_platform.research.after_close import FOLDER, kept_inputs

    found = {}
    for path in sorted((Path(research) / FOLDER).glob("*.inputs.npz")):
        try:
            day = date.fromisoformat(path.name.split(".")[0])
        except ValueError:
            continue
        if first <= day <= last:
            found[day] = kept_inputs(research, day)
    return found


BACK = 6           # sessions a run is started back from, when the run from the start already left the kept path


def decided_so(view: AsRead, rule, fixed: dict, start: date, day: date) -> bool:
    """Whether ``rule`` decides on ``day``, from what was read then, what the account kept.

    An order the market refused is looked at again the next session, and only the latest session's refused orders are
    kept with an account: they come out of running the sessions before. So the rule is run from the account's start,
    then from each of the last BACK sessions with the decisions before it taken as kept; a run counts when every
    session between is decided as it was kept and ``day`` is too."""
    from quant_platform.research.daily import daily_rankings

    earlier = sorted(when for when in fixed["days"] if when < day)
    for through in [None, *earlier[-BACK:]]:
        taken = {when: fixed["days"][when] for when in earlier if through is not None and when <= through}
        prefix = {"through": through, "days": taken, "pending": None, "again_after": False} if taken else None
        again = daily_rankings(view, rule, start, day, fixed=prefix)
        if all(set(again.get(when, [])) == set(fixed["days"][when])
               for when in (*(when for when in earlier if when not in taken), day)):
            return True
    return False


def judge(view: AsRead, parts: list[tuple[object, dict]], start: date, differing: set[date]) -> dict[str, list[str]]:
    """``parts`` (rule, its kept decisions) of one account, ``differing`` the days its decision is not the one ranked
    again from the final data: ``same`` the days decided the same on what was read, ``different`` the ones that are
    not, ``not_kept`` the days whose inputs were not kept (before 12/08)."""
    found: dict[str, list[str]] = {"same": [], "different": [], "not_kept": []}
    for day in sorted(differing):
        if day not in view._days:
            found["not_kept"].append(day.isoformat())
            continue
        agreed = all(decided_so(view, rule, fixed, start, day) for rule, fixed in parts if day in fixed["days"])
        found["same" if agreed else "different"].append(day.isoformat())
    return found
