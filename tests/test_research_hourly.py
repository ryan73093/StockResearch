"""The hourly bars of the SMC intraday version (docs/research/results.md「SMC 第六版」): read from the stored chart
answers, put on the daily file's prices, and the policies' higher-timeframe bias."""
import gzip
import json
from datetime import UTC, date, datetime
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from quant_platform.research import hourly, smc

TAIPEI = ZoneInfo("Asia/Taipei")


def stamp(day: date, label: str) -> int:
    hour, minute = map(int, label.split(":"))
    return int(datetime(day.year, day.month, day.day, hour, minute, tzinfo=TAIPEI).astimezone(UTC).timestamp())


def answer(rows: list[tuple[date, str, tuple]]) -> dict:
    quote = {name: [row[2][index] if row[2] else None for row in rows] for index, name in
             enumerate(("open", "high", "low", "close"))}
    return {"chart": {"result": [{"timestamp": [stamp(day, label) for day, label, _ in rows],
                                  "indicators": {"quote": [quote]}}], "error": None}}


def test_a_chart_answer_becomes_five_slots_a_session():
    day, later = date(2026, 12, 3), date(2026, 12, 4)
    found = hourly.parse(answer([(day, "09:00", (100, 102, 99, 101)), (day, "10:00", None),
                                 (day, "13:00", (101, 103, 100, 102)), (later, "09:00", (102, 104, 101, 103)),
                                 (later, "13:30", (105, 105, 105, 105))]))
    assert list(found) == [day, later]
    assert found[day][0].tolist() == [100, 102, 99, 101] and found[day][4].tolist() == [101, 103, 100, 102]
    assert np.isnan(found[day][1]).all()              # a slot the source left empty
    assert np.isnan(found[later][1:]).all()           # the running session's 13:30 line is not a slot
    assert hourly.parse({"chart": {"result": None, "error": {"code": "Not Found"}}}) == {}


def test_a_session_is_put_on_the_daily_prices_or_left_out():
    slots = np.full((4, 5, 4), np.nan)
    slots[0, 0], slots[0, 4] = (200, 204, 198, 202), (202, 206, 200, 204)      # the daily file is at half: a split
    slots[1, 1], slots[1, 2] = (50, 51, 49, 50), (50, 52, 50, 51)              # no trade in the first hour
    slots[2, 0] = (50, 60, 50, 55)                                             # disagrees with the daily high
    slots[3, 0] = (50, 51, 49, 50)                                             # the daily file has no bar
    daily = np.array([[100, 104, 99, 103.5], [50, 52, 48.5, 48.5], [50, 51, 49, 50], [np.nan] * 4])
    placed = hourly.on_daily(slots, daily)
    assert placed[0, 0].tolist() == [100, 102, 99, 101]
    assert placed[0, 4].tolist() == [101, 103.5, 100, 103.5]       # the last bar closes at the daily close
    assert np.isnan(placed[1, 0]).all() and placed[1, 1, 0] == 50
    assert placed[1, 2].tolist() == [50, 52, 48.5, 48.5]           # the closing auction below the hour's low
    assert np.isnan(placed[2]).all() and np.isnan(placed[3]).all()


def test_the_matrices_follow_the_sessions_and_symbols_asked(tmp_path):
    days = [date(2026, 12, 2), date(2026, 12, 3), date(2026, 12, 4)]
    target = hourly.path(tmp_path, "2330.TW")
    target.parent.mkdir(parents=True)
    rows = [(day, label, (100 + n, 101 + n, 99 + n, 100 + n)) for n, day in enumerate(days[1:]) for label in hourly.SLOTS]
    target.write_bytes(gzip.compress(json.dumps(answer(rows)).encode()))
    daily = tuple(np.array([[90.0, np.nan], [100.0, 10.0], [101.0, 10.0]]) + shift for shift in (0, 1, -1, 0))
    open_, high, low, close, kept = hourly.matrices(tmp_path, ["2330.TW", "1101.TW"], days, daily)
    assert open_.shape == (15, 2) and kept.tolist() == [[False, False], [True, False], [True, False]]
    assert np.isnan(open_[:5, 0]).all() and open_[5:10, 0].tolist() == [100.0] * 5
    assert close[14, 0] == 101.0 and np.isnan(close[:, 1]).all()
    assert hourly.path(tmp_path, "^TWII").name == "_TWII.json.gz"


def test_a_fetch_is_stored_once_and_a_refusal_ends_the_round(tmp_path):
    asked = []

    class Answer:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return self.body

    def opener(request, timeout):
        asked.append(request.full_url)
        if "9999" in request.full_url:
            raise HTTPError(request.full_url, 429, "Too Many Requests", None, None)
        return Answer(json.dumps(answer([(date(2026, 12, 4), "09:00", (1, 1, 1, 1))])).encode())

    assert hourly.fetch(tmp_path, "2330.TW", opener) is True
    assert hourly.fetch(tmp_path, "2330.TW", opener) is False and len(asked) == 1
    assert "interval=60m" in asked[0] and list(hourly.read(tmp_path, "2330.TW")) == [date(2026, 12, 4)]
    with pytest.raises(hourly.Refused):
        hourly.fetch(tmp_path, "9999.TW", opener)
    assert not hourly.path(tmp_path, "9999.TW").exists()


def test_the_bias_holds_the_structure_policy_and_only_gates_an_entry():
    structure = np.array([[1], [1], [1], [1], [np.nan]], dtype=float)
    setup = np.array([[np.nan], [1.0], [0.9], [1.0], [np.nan]])
    found = {"smc_structure": structure, "smc_setup_10": setup}
    bias = np.array([[True], [False], [True], [False], [True]])
    assert smc.timing_wants(found, "structure")[:, 0].tolist() == [True, True, True, True, False]
    assert smc.timing_wants(found, "structure", bias)[:, 0].tolist() == [True, False, True, False, False]
    assert smc.timing_wants(found, "setup")[:, 0].tolist() == [False, True, True, True, False]
    late = np.array([[True], [False], [False], [True], [True]])        # the first setup is not taken, the second is
    assert smc.timing_wants(found, "setup", late)[:, 0].tolist() == [False, False, False, True, False]
    assert set(smc.HOURLY_POLICIES) == {"structure", "structure_d", "block", "gap", "setup", "setup_d", "sweep"}
