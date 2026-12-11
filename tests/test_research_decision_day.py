"""2026-12-11 (docs/research/results.md「星期幾決策差多少」): a weekly rule deciding from another weekday on, and the
judgement's numbers."""
from datetime import date
from pathlib import Path

import pytest

from quant_platform.research import daily, decision_day
from quant_platform.research.daily import DailyRule, check_days
from tests.test_research_daily import MarketPanel, weekdays


def test_the_first_session_from_that_weekday_on_and_none_when_the_week_has_none_left():
    days = [day for day in weekdays(date(2024, 1, 1), date(2024, 1, 19)) if day not in (date(2024, 1, 10), date(2024, 1, 18), date(2024, 1, 19))]
    assert check_days(days, "weekly") == {date(2024, 1, 1), date(2024, 1, 8), date(2024, 1, 15)}
    assert check_days(days, "weekly", 2) == {date(2024, 1, 3), date(2024, 1, 11), date(2024, 1, 17)}     # a closed Wednesday
    assert check_days(days, "weekly", 3) == {date(2024, 1, 4), date(2024, 1, 11)}                        # none left in the third
    for cut in range(1, len(days) + 1):                       # a day's answer does not depend on the sessions after it
        assert check_days(days[:cut], "weekly", 2) == {day for day in check_days(days, "weekly", 2) if day <= days[cut - 1]}
    assert check_days(days, "daily", 2) == set(days)


def test_the_option_is_outside_the_hash_at_monday_and_moves_the_decision():
    plain = DailyRule(name="x", factors={"momentum_3": 1.0}, top=3, keep=1, check="weekly", min_hold=0)
    moved = plain.model_copy(update={"check_day": 3})
    assert "check_day" not in plain.canonical() and moved.rule_hash != plain.rule_hash
    with pytest.raises(ValueError):
        DailyRule(name="x", factors={"momentum_3": 1.0}, check_day=5)
    days = weekdays(date(2024, 1, 1), date(2024, 1, 12))
    script = {day: (["A", "B", "C", "D"] if at < 7 else ["D", "B", "C", "A"]) for at, day in enumerate(days)}
    panel = MarketPanel(days, script, "ABCD")
    first, later = (daily.daily_rankings(panel, rule, days[0], days[-1]) for rule in (plain, moved))
    assert all("D" not in names for names in first.values())                     # D leads from Wednesday: not seen on Monday
    assert min(later) == days[3] and "D" in later[days[8]]                       # Thursday's decision takes it


def test_the_judgement_reads_the_spread_the_ranks_and_the_days_ahead():
    def row(number: int, ahead: bool) -> dict:
        lucky = [100.0 + number] + [80.0 + number] * 4 if number % 2 else [80.0 + number] * 5
        forward = [0.01 * number if day < (5 if ahead else 1) else -0.01 for day in range(5)]
        return {"ahead": ahead, "judged": [{"money": value, "excess": value / 100, "counted": None} for value in lucky],
                "forward": [{"money": 1.0, "excess": value, "counted": value - 0.001} for value in forward]}

    found = decision_day.judge({"rows": [row(number, number >= 20) for number in range(1, 41)]})
    assert found["rules"] == 40 and found["ahead"] == 21 and 0 < found["spread_median"] < 0.25
    assert found["five_days_follow"] > found["one_day_follows"] and found["ahead_days_median"] == 5.0
    assert found["ahead_four_or_more"] == 21 and found["others_days_median"] <= 1
    assert decision_day.judge({"rows": []}) == {"rules": 0}


def test_the_flow_and_the_command_are_there():
    root = Path(__file__).resolve().parents[1]
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"decisionday"' in (root / "scripts" / name).read_text(encoding="utf-8-sig")
    assert '"decision-day", "--sample", "600"' in (root / "scripts" / "research-pipeline.ps1").read_text(encoding="utf-8-sig")
    assert 'args.command == "decision-day"' in (root / "src/quant_platform/research/__main__.py").read_text(encoding="utf-8")
