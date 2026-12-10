"""Hourly bars for the SMC intraday version (docs/research/results.md「SMC 第六版」, 2026-12-07).

The platform's own one-minute bars (FinMind TaiwanStockKBar) are 10,300 scattered stock-days, the longest run of one
stock 38 sessions, and the source has refused every request since the paid plan ended: no structure can be read from
them. Yahoo's public chart route gives 60-minute bars of the last 730 sessions for every Taiwan symbol, free: five
bars a session (09:00, 10:00, 11:00, 12:00, 13:00 — the last one ends before the closing auction). One request a
symbol, kept as received under raw/yahoo/chart60m/; the window rolls, so what was fetched is the record.

``matrices`` puts them on the daily panel's own prices: each session's bars are scaled so that the first bar opens at
the daily file's adjusted open (dividends and splits come with it), the session's last bar closes at the daily close
(the closing auction), and a session whose bars then disagree with the daily high or low by more than ``TOLERANCE``
is left out (NaN: not traded, as far as the structure is concerned)."""
from __future__ import annotations

import gzip
import json
import time as clock
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import numpy as np

FOLDER = ("raw", "yahoo", "chart60m")
SLOTS = ("09:00", "10:00", "11:00", "12:00", "13:00")
TOLERANCE = 0.01
TAIPEI = ZoneInfo("Asia/Taipei")
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=60m&range=730d&events=div,splits"


class Refused(RuntimeError):
    """The source answers that it will not serve (rate limit or block): the fetch ends instead of trying on."""


def path(history: str | Path, symbol: str) -> Path:
    return Path(history).joinpath(*FOLDER) / f"{symbol.replace('^', '_')}.json.gz"


def fetch(history: str | Path, symbol: str, opener=urlopen) -> bool:
    """Store the symbol's chart answer once; False when it was already there. An answer without bars is stored too
    (the symbol has none; it is not asked again)."""
    target = path(history, symbol)
    if target.is_file():
        return False
    request = Request(URL.format(symbol=symbol), headers={"User-Agent": "Mozilla/5.0"})
    try:
        with opener(request, timeout=30) as response:
            body = response.read()
    except HTTPError as error:
        if error.code == 404:              # an unknown symbol: Yahoo's own answer says so
            body = error.read()
        elif error.code in (401, 403, 429):
            raise Refused(f"HTTP {error.code} for {symbol}") from error
        else:
            raise
    json.loads(body.decode("utf-8"))       # not an answer: not kept
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_bytes(gzip.compress(body))
    temporary.replace(target)
    return True


def parse(payload: dict) -> dict[date, np.ndarray]:
    """{session: slots × (open, high, low, close)} of one chart answer, NaN where a slot has no bar. A bar outside
    the five slots (the running session's 13:30 line) is not read."""
    results = (payload.get("chart") or {}).get("result") or []
    if not results:
        return {}
    result = results[0]
    stamps = result.get("timestamp") or []
    quotes = (result.get("indicators") or {}).get("quote") or [{}]
    quote = quotes[0]
    found: dict[date, np.ndarray] = {}
    columns = [quote.get(name) or [] for name in ("open", "high", "low", "close")]
    for index, stamp in enumerate(stamps):
        moment = datetime.fromtimestamp(stamp, UTC).astimezone(TAIPEI)
        label = moment.strftime("%H:%M")
        if label not in SLOTS:
            continue
        values = [column[index] if index < len(column) else None for column in columns]
        if any(value is None or not value > 0 for value in values):
            continue
        found.setdefault(moment.date(), np.full((len(SLOTS), 4), np.nan))[SLOTS.index(label)] = values
    return found


def read(history: str | Path, symbol: str) -> dict[date, np.ndarray]:
    target = path(history, symbol)
    if not target.is_file():
        return {}
    return parse(json.loads(gzip.decompress(target.read_bytes()).decode("utf-8")))


def on_daily(slots: np.ndarray, daily: np.ndarray, tolerance: float = TOLERANCE) -> np.ndarray:
    """sessions × slots × 4 on the daily file's prices (``daily``: sessions × (open, high, low, close), adjusted).
    NaN for a whole session when the daily file has no bar, the hourly source has none, or the two disagree."""
    out = np.full(slots.shape, np.nan)
    has = np.isfinite(slots[:, :, 3])
    with np.errstate(invalid="ignore", divide="ignore"):
        for row in range(slots.shape[0]):
            there = np.flatnonzero(has[row])
            if not len(there) or not np.all(np.isfinite(daily[row])) or not daily[row, 0] > 0:
                continue
            bars = slots[row] * (daily[row, 0] / slots[row, there[0], 0])
            last = there[-1]
            bars[last, 3] = daily[row, 3]
            bars[last, 1] = max(bars[last, 1], daily[row, 3])
            bars[last, 2] = min(bars[last, 2], daily[row, 3])
            high, low = np.nanmax(bars[:, 1]), np.nanmin(bars[:, 2])
            if abs(high / daily[row, 1] - 1) > tolerance or abs(low / daily[row, 2] - 1) > tolerance:
                continue
            out[row] = bars
    return out


def matrices(history: str | Path, symbols: list[str], sessions: list[date],
             daily: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]) -> tuple[np.ndarray, ...]:
    """(open, high, low, close, kept): bars × symbols with ``len(SLOTS)`` bars a session in ``sessions``' order, on
    the daily prices (``daily``: smc.bars' four matrices cut to ``sessions``); ``kept``: sessions × symbols, whether
    the session's hourly bars are used."""
    count = len(SLOTS)
    out = [np.full((len(sessions) * count, len(symbols)), np.nan) for _ in range(4)]
    kept = np.zeros((len(sessions), len(symbols)), dtype=bool)
    for column, symbol in enumerate(symbols):
        found = read(history, symbol)
        if not found:
            continue
        slots = np.full((len(sessions), count, 4), np.nan)
        for row, day in enumerate(sessions):
            if day in found:
                slots[row] = found[day]
        placed = on_daily(slots, np.column_stack([part[:, column] for part in daily]))
        kept[:, column] = np.isfinite(placed[:, :, 3]).any(axis=1)
        for index in range(4):
            out[index][:, column] = placed[:, :, index].reshape(-1)
    return (*out, kept)


def fetch_all(history: str | Path, symbols: list[str], pause: float = 1.0, log=print) -> dict[str, int]:
    """Every symbol not yet stored, one request each ``pause`` seconds apart; ends on a refusal."""
    done = {"stored": 0, "already": 0, "failed": 0}
    for number, symbol in enumerate(symbols):
        try:
            if fetch(history, symbol):
                done["stored"] += 1
                clock.sleep(pause)
            else:
                done["already"] += 1
        except Refused as error:
            log(f"stopped: {error}", flush=True)
            done["refused"] = 1
            break
        except Exception as error:  # noqa: BLE001 -- one symbol's trouble is counted, the rest go on
            done["failed"] += 1
            log(f"failed {symbol}: {error!r}"[:200], flush=True)
            clock.sleep(pause * 3)
        if number % 50 == 49:
            log(f"{number + 1} of {len(symbols)}: {done}", flush=True)
    return done
