"""2026-12-11 (docs/research/results.md「分五份、錯開日子決策」): a weekly rule as one account in five parts deciding on
different weekdays — its identity, its family on the pages, its description, and the batch that picks the rules."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from quant_platform.research import daily
from quant_platform.research.blend import BlendRule, five_days, one_rule_of, parse_spec
from quant_platform.research.categories import classify
from quant_platform.research.daily import DailyRule
from quant_platform.research.pool import CHECK_WORDS, describe_daily, describe_rule

WEEKLY = DailyRule(name="甲｜持有：固定持有 20 天", factors={"momentum_3": 1.0}, top=20, check="weekly", vol_scale="taiex_half")


def test_five_equal_parts_differ_only_in_the_weekday():
    split = five_days(WEEKLY, 9)
    assert split.name == "甲・分五份、每天決策一份（#9）｜持有：固定持有 20 天"
    assert [sleeve.share for sleeve in split.sleeves] == [0.2] * 5
    assert [sleeve.rule.check_day for sleeve in split.sleeves] == [0, 1, 2, 3, 4]
    assert split.sleeves[0].rule.rule_hash == WEEKLY.rule_hash
    for sleeve in split.sleeves:
        assert {**sleeve.rule.canonical(), "check_day": 0} == {**WEEKLY.canonical(), "check_day": 0}
    assert parse_spec(json.loads(json.dumps(split.canonical()))).rule_hash == split.rule_hash
    assert len(five_days(WEEKLY.model_copy(update={"name": "很" * 80}), 12345).name) <= 80
    with pytest.raises(ValueError):
        five_days(DailyRule(name="乙", factors={"momentum_3": 1.0}))
    with pytest.raises(ValueError):
        five_days(WEEKLY.model_copy(update={"check_day": 2}))


def test_the_pages_call_it_its_rules_family_and_say_the_days():
    split = five_days(WEEKLY).canonical()
    assert one_rule_of(split)["factors"] == {"momentum_3": 1.0}
    single, shown = classify(WEEKLY.canonical()), classify(split)
    assert shown["family"] == single["family"] != "組合帳戶"
    assert "分五份、每天決策一份" in shown["traits"] and "每週決策" not in shown["traits"]
    lines = describe_rule(split)
    assert "一、二、三、四、五決策" in lines[0] and len(lines) == 1 + len(describe_daily(WEEKLY.canonical()))
    assert not any(CHECK_WORDS["weekly"] in line for line in lines)


def test_a_blend_of_different_rules_is_still_a_blend():
    other = DailyRule(name="乙", factors={"trend_200": 1.0}, check="weekly")
    mixed = BlendRule(name="組合", sleeves=({"rule": WEEKLY, "share": 0.5}, {"rule": other, "share": 0.5})).canonical()
    core = {**five_days(WEEKLY).canonical(), "core": 0.5}
    same = BlendRule(name="組合", sleeves=({"rule": WEEKLY, "share": 0.5}, {"rule": WEEKLY, "share": 0.5})).canonical()
    assert [one_rule_of(item) for item in (mixed, core, same, {"kind": "blend"})] == [None] * 4
    assert classify(mixed)["family"] == "組合帳戶" and "帳戶分成 2 份" in describe_rule(mixed)[0]


def test_the_batch_takes_each_signal_sets_richest_weekly_rule(monkeypatch):
    from quant_platform.research import pool, registry

    def spec(**fields):
        return DailyRule(**{"name": "r", "factors": {"momentum_3": 1.0}, "check": "weekly", **fields}).canonical()

    specs = {1: (spec(), 1.0), 2: (spec(top=10), 3.0), 3: (spec(factors={"trend_200": 1.0}), 5.0),
             4: (spec(factors={"revenue_yoy": 1.0}), 9.0)}
    records = [SimpleNamespace(trial_id=number, spec_hash=f"h{number}", metrics={"since_2020_sold_value": money})
               for number, (_spec, money) in specs.items()]
    asked = []

    def drawn(before, skip, take, allowed):
        asked.extend(allowed(item) for item in (spec(), spec(check="daily"), spec(check_day=1), spec(core=0.5), spec(universe="all")))
        return [(value, number) for number, (value, _money) in specs.items()]

    monkeypatch.setattr(daily, "drawn_originals", drawn)
    monkeypatch.setattr(pool, "pool_view", lambda _root: {"daily": [{"spec_hash": "h4", "stale_data": {"days": 9}}]})
    monkeypatch.setattr(registry, "TrialRegistry", lambda _path: SimpleNamespace(records=lambda: records))
    batch = daily.five_days_batch()
    assert [rule.name.split("（#")[1].split("）")[0] for rule in batch] == ["3", "2"]       # the richest first; 4's data stopped
    assert asked == [True, False, False, False, False]
    assert daily.BATCHES["fivedays"] is daily.five_days_batch


def test_the_flow_is_there():
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"fivedays"' in (root / name).read_text(encoding="utf-8-sig")
    flow = (root / "research-pipeline.ps1").read_text(encoding="utf-8-sig")
    assert '"daily", "--name", "fivedays", "--broker", "cathay", "--no-half"' in flow


def test_a_rules_page_says_whether_its_split_version_passes():
    """2026-12-11: the gate stays on the rule's own account; the page says what the split one gives."""
    from quant_platform.research.pool import split_version

    good = {"since_2020_excess": 1.0, "max_drawdown": -0.3, "benchmark_max_drawdown": -0.3}
    bad = {**good, "windows": {"3y": {"since_2020": {"count": 36, "win_ratio": 0.4, "median_excess": -0.1}}}}

    def record(trial, name, metrics, period="recent"):
        return SimpleNamespace(kind="candidate", period=period, trial_id=trial, spec_name=name, spec_hash=f"h{trial}", metrics=metrics)
    records = [record(7, "甲｜持有：固定持有 20 天", good), record(8, "甲・分五份、每天決策一份（#7）｜持有：固定持有 20 天", good),
               record(9, "甲・分五份、每天決策一份（#7）｜持有：固定持有 20 天", bad), record(10, "乙・分五份、每天決策一份（#77）", good),
               record(11, "丙・分五份、每天決策一份", good)]
    found = split_version(records, {7})
    assert found["trial_id"] == 9 and not found["passes"] and "3 年視窗勝率 40%" in found["reasons"][0]
    assert split_version(records[:2], {7, 5})["passes"] and split_version(records, {10}) is None
