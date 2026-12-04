"""2026-12-04 (使用者：為什麼別人實際用經驗去做操作都有不錯的表現): a rule holding five picks, and holding them long."""
from quant_platform.research import daily
from quant_platform.research.daily import DailyRule


def base(**extra):
    return DailyRule(name="每天 站上 200 日均線：前 20 名、同產業最多 3 成、每週決策", factors={"trend_200": 1.0},
                     check="weekly", industry_cap=0.3, **extra)


def test_five_picks_at_most_two_from_one_industry_and_nothing_else_moved():
    few, long = daily.focus_twins(base(min_hold=20), 123)
    assert few.top == 5 and few.industry_limit == 2                    # 0.3 of 5 would leave one per industry
    assert few.check == "weekly" and few.hold == "days" and few.min_hold == 20
    changed = {key for key, value in few.model_dump().items() if value != base(min_hold=20).model_dump()[key]}
    assert changed == {"name", "top", "industry_cap"}
    assert "只抱 5 檔（#123 的設定）" in few.name and len(few.name) <= 80


def test_the_long_twin_decides_monthly_and_holds_above_the_average_with_no_minimum():
    few, long = daily.focus_twins(base(min_hold=20), 123)
    assert long.top == 5 and long.check == "monthly" and long.hold == "trend" and long.min_hold == 0
    assert long.rule_hash != few.rule_hash != base(min_hold=20).rule_hash
    assert daily.inert_reason(few) is None and daily.inert_reason(long) is None


def test_a_rule_without_an_industry_cap_gets_none():
    rule = DailyRule(name="t", factors={"trend_200": 1.0})
    assert all(twin.industry_cap == 0.0 for twin in daily.focus_twins(rule, 1))


def test_the_long_twins_hold_120_sessions_decided_monthly_with_the_rules_own_picks_and_with_five():
    rule = base(hold="trend")                                          # a rule kept above its average: min_hold 0
    same, few = daily.focus_long_twins(rule, 7)
    assert (same.check, same.hold, same.min_hold, same.top, same.industry_cap) == ("monthly", "days", 120, 20, 0.3)
    assert (few.check, few.hold, few.min_hold, few.top, few.industry_limit) == ("monthly", "days", 120, 5, 2)
    assert "至少抱 120 天（#7 的設定）" in same.name and len(few.name) <= 80
    assert daily.BATCHES["focus2"] is daily.focus_long_batch


def test_the_long_batch_leaves_the_rules_themselves_out_and_runs_a_shared_twin_once(monkeypatch):
    one, other = base(min_hold=20), base(min_hold=0)                   # the long twins set min_hold: the same rules
    monkeypatch.setattr(daily, "focus_pairs", lambda: [(1, one, []), (2, other, [])])
    rules = daily.focus_long_batch()
    assert len({rule.rule_hash for rule in rules}) == len(rules) and one not in rules and other not in rules
    assert len(rules) == 2                # the name is not in the hash: both rules' twins are the same two


def test_the_batch_runs_each_rule_first_and_a_shared_twin_once(monkeypatch):
    one, other = base(min_hold=20), base(min_hold=0)                   # their long twins are the same rule
    monkeypatch.setattr(daily, "focus_pairs", lambda: [(1, one, daily.focus_twins(one, 1)),
                                                       (2, other, daily.focus_twins(other, 2))])
    rules = daily.focus_batch()
    assert rules[0] == one and other in rules
    assert len(rules) == 5 and len({rule.rule_hash for rule in rules}) == 5
    assert daily.BATCHES["focus"] is daily.focus_batch
