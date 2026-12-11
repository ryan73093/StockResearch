"""2026-12-11 (D-046 第 3 項): a forward decision judged on what the 13:50 orders read that day, and the notices the
exchange publishes after the nightly job fetched before the next day's orders."""
from datetime import date

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from quant_platform.research import as_read, invariants
from quant_platform.research.daily import DailyRule
from tests.test_research_daily import MarketPanel, weekdays

DAYS = weekdays(date(2026, 12, 7), date(2026, 12, 11))


class Panel:
    symbols = ["A.TW", "B.TW", "C.TW"]
    index = {day: at for at, day in enumerate(DAYS)}

    def __init__(self):
        self.turnover_20 = np.full((3, len(DAYS)), 1e8)
        self._cache = {"__rising__": np.ones((3, len(DAYS)), dtype=bool), "__hot__": np.zeros((3, len(DAYS)), dtype=bool)}
        self.base = np.arange(3 * len(DAYS), dtype=np.float32).reshape(3, len(DAYS))
        self.name = "final"

    def matrix(self, factor):
        return self.base

    def ranked(self, day):
        return [self.symbols[row] for row in np.argsort(-self.matrix("x")[:, self.index[day]])]


def test_the_days_columns_are_what_was_read_and_the_panel_is_left_alone():
    panel = Panel()
    day = DAYS[2]
    view = as_read.AsRead(panel, {day: {"x": {"A.TW": 99.0, "B.TW": 5.0}, "liquidity": {"A.TW": float(np.log(2e7))}}})
    assert view.days == [day] and panel.ranked(day) == ["C.TW", "B.TW", "A.TW"]
    assert view.ranked(day) == ["A.TW", "C.TW", "B.TW"]                  # the panel's own method on the values read
    assert view.ranked(DAYS[1]) == ["C.TW", "B.TW", "A.TW"]              # the other days as they are
    assert view.matrix("x")[2, 2] == panel.base[2, 2]                    # a stock the orders did not have keeps its value
    assert np.isclose(view.turnover_20[0, 2], 2e7, rtol=1e-6) and view.turnover_20[1, 2] == 1e8
    assert panel.turnover_20[0, 2] == 1e8 and panel.base[0, 2] == 2 and view.name == "final"
    assert "__rising__" in view._cache and "__hot__" not in view._cache   # a judgement of the day's column is made again


def viewed(panel, *days) -> as_read.AsRead:
    """The panel as it is, its ``days`` counted as days whose inputs were kept."""
    view = as_read.AsRead.__new__(as_read.AsRead)
    view.__dict__.update(_fp=panel, _days={day: {"x": {}} for day in days})
    return view


def test_a_differing_day_is_decided_again_from_the_decisions_kept_before_it(monkeypatch):
    """A run counts when it decides every session since its start as the account did, the judged day included."""
    rule = DailyRule(name="x", factors={"momentum_3": 1.0}, top=3, keep=1, check="daily", min_hold=0)
    kept = {DAYS[0]: ["A"], DAYS[1]: ["C"], DAYS[2]: ["B"], DAYS[3]: ["C"]}
    asked = []

    def ranked(given, _rule, start, day, fixed=None):
        through = fixed and fixed["through"]
        asked.append((day, through))
        own = {DAYS[0]: ["A"], DAYS[1]: ["A"], DAYS[2]: ["B"], DAYS[3]: ["A"]}        # the rule's own: not C on the second
        return {when: (fixed["days"][when] if through and when <= through else own[when]) for when in DAYS if when <= day}

    monkeypatch.setattr("quant_platform.research.daily.daily_rankings", ranked)
    fixed = {"through": DAYS[3], "days": kept}
    found = as_read.judge(viewed(None, DAYS[2], DAYS[3]), [(rule, fixed)], DAYS[0], {DAYS[1], DAYS[2], DAYS[3]})
    assert found == {"same": [DAYS[2].isoformat()], "different": [DAYS[3].isoformat()], "not_kept": [DAYS[1].isoformat()]}
    assert asked[:3] == [(DAYS[2], None), (DAYS[2], DAYS[0]), (DAYS[2], DAYS[1])]      # right only from the second session
    assert [through for day, through in asked if day == DAYS[3]] == [None, *DAYS[:3]]


def test_an_order_the_market_refused_is_tried_again_the_next_session():
    """Only the latest refused orders are kept with an account: judged from the holdings of the session before alone, a
    second try at a refused sell or buy looked like a decision the rule would not take (12/08: 48 of 50 accounts)."""
    from quant_platform.research.daily import daily_rankings

    days = weekdays(date(2026, 11, 30), date(2026, 12, 11))
    script = {day: (["A", "B", "C", "D"] if at < 5 else ["D", "B", "C", "A"]) for at, day in enumerate(days)}
    panel = MarketPanel(days, script, "ABCD")
    panel.up = np.zeros_like(panel.up)
    panel.up[panel.row["D"], 5] = True                                    # D at its limit on the weekly decision day
    rule = DailyRule(name="x", factors={"momentum_3": 1.0}, top=3, keep=1, check="weekly", min_hold=0)
    kept = daily_rankings(panel, rule, days[0], days[-1])
    assert "D" not in kept[days[5]] and "D" in kept[days[6]]              # bought on the second try, no decision day
    fixed = {"through": days[-1], "days": kept}
    alone = daily_rankings(panel, rule, days[0], days[6], fixed={"through": days[5], "pending": None, "again_after": False,
                                                                 "days": {d: kept[d] for d in days[:6] if d in kept}})
    assert set(alone.get(days[6], [])) != set(kept[days[6]])
    view = viewed(panel, days[6])
    assert as_read.judge(view, [(rule, fixed)], days[0], {days[6]})["same"] == [days[6].isoformat()]
    wrong = {"through": days[-1], "days": {**kept, days[6]: ["A", "B", "C"]}}
    assert as_read.judge(view, [(rule, wrong)], days[0], {days[6]})["different"] == [days[6].isoformat()]


def test_only_an_account_right_on_every_differing_day_is_not_counted():
    table = {"day": "2026-12-08", "table": {"x": 1}}
    rows = [{"differed": 2, "first": table, "as_read": {"same": ["2026-12-08", "2026-12-09"], "different": [], "not_kept": []}},
            {"differed": 2, "first": table, "as_read": {"same": ["2026-12-08"], "different": ["2026-12-09"], "not_kept": []}},
            {"differed": 2, "first": table, "as_read": {"same": ["2026-12-08"], "different": [], "not_kept": ["2026-12-04"]}},
            {"differed": 1, "first": table}]                                # an audit from before 12/11
    assert [invariants.same_as_read(row) for row in rows] == [True, False, False, False]
    assert invariants.audit_failures({"rows": rows}) == 3
    text = invariants._audit_split({"rows": rows})
    assert "照 13:50 當時讀到的輸入重算一樣 1 個（不算錯）、13:50 表和收盤資料不同 3 個、原因不明 0 個" in text
    assert invariants._audit_split({"rows": rows[:1]}) == "：照 13:50 當時讀到的輸入重算一樣 1 個（不算錯）"


def test_notices_published_after_the_nightly_job_are_fetched_before_the_orders(tmp_path, monkeypatch):
    from quant_platform.research.history import alerts
    from quant_platform.scheduler import runner

    assert runner._late_notices(tmp_path, DAYS[1]) == 0                     # never collected: nothing asked
    chips = tmp_path / "chips"
    chips.mkdir()

    def write(count: int) -> None:
        for name in ("AlertNotice.parquet", "AlertDisposition.parquet"):
            pq.write_table(pa.table({"code": [str(n) for n in range(count)]}), chips / name)

    write(2)
    asked = []
    monkeypatch.setattr(alerts, "fetch", lambda client, today: asked.append(today))
    monkeypatch.setattr(alerts, "build", lambda base: write(5))
    assert runner._late_notices(tmp_path, DAYS[1]) == 6 and asked == [DAYS[1]]

    def refuse(client, today):
        raise OSError("no answer")

    monkeypatch.setattr(alerts, "fetch", refuse)
    assert runner._late_notices(tmp_path, DAYS[1]) is None                  # said in the job's summary; the orders go on
