"""2026-12-04 the month change: the pool's results that end before daily.RECENT_END are the ones run again."""
from quant_platform.research import daily


def test_only_results_ending_on_another_day_are_run_again_and_the_passing_rules_come_first():
    passing = sorted(daily.PASSING_TIERS)[0]
    items = [(5, "2026-09-30", "T3"), (9, "2026-09-30", passing), (2, "2026-10-31", passing),
             (7, "2026-09-30", passing), (3, "2026-09-30", "T2"), (4, "None", "")]
    assert daily.behind_month(items, "2026-10-31") == [7, 9, 3, 4, 5]
    assert daily.behind_month(items, "2026-09-30") == [2, 4]            # nothing left once every result ends there
    assert daily.behind_month([], "2026-10-31") == []


def test_the_two_halves_are_registered_and_the_flows_exist():
    assert "month_end_a" in daily.BATCHES and "month_end_b" in daily.BATCHES
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        text = (root / name).read_text(encoding="utf-8-sig")
        assert '"monthend_a"' in text and '"monthend_b"' in text
