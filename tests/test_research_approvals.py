"""2026-12-06 (roadmap S10-W02): the owner's approval of a T0 rule — an append-only ledger, refused for anything that
is not T0 on the list right now; an approval is never taken back by the programme."""
from datetime import datetime

import pytest

from quant_platform.research import approvals, my_orders

A, B, C = "a" * 16, "b" * 16, "c" * 16


def _row(key, tier="T0", **more):
    return {"spec_hash": key, "name": "規則" + key[0], "tier": tier, "excess": 0.02, "sold_excess": 0.03, "beta": 0.5,
            "return": 0.05, "reconciled": True, "family": "多因子", "settings": "買：前 20 名", **more}


def _list(rows, sessions=63):
    return {"sessions": sessions, "needed": 60, "start": "2026-09-01", "end": "2026-12-04", "benchmark": -0.09, "rows": rows}


def test_only_a_t0_on_the_list_can_be_approved_and_the_ledger_keeps_what_was_shown(tmp_path):
    listed = _list([_row(A), _row(B, "T0 候選"), _row(C, reconciled=False)])
    for key, said in ((B, "不是 T0"), (C, "對帳有問題"), ("d" * 16, "不在判定清單上")):
        with pytest.raises(approvals.ApprovalError, match=said):
            approvals.approve(tmp_path, key, listed)
    with pytest.raises(approvals.ApprovalError, match="還沒滿 60 個"):
        approvals.approve(tmp_path, A, _list([_row(A)], sessions=59))
    with pytest.raises(approvals.ApprovalError, match="規則代號不對"):
        approvals.approve(tmp_path, "../x", listed)
    assert approvals.ledger(tmp_path) == [] and not (tmp_path / approvals.FILE).exists()

    event = approvals.approve(tmp_path, A, listed, " 先看一個月 ", now=datetime(2026, 12, 7, 20, 0))
    assert event["at"] == "2026-12-07T20:00:00" and event["note"] == "先看一個月"
    assert (event["excess"], event["sold_excess"], event["sessions"], event["benchmark"]) == (0.02, 0.03, 63, -0.09)
    assert event["settings"] == "買：前 20 名"                           # what the rule does, kept with the approval
    with pytest.raises(approvals.ApprovalError, match="已經核准過"):
        approvals.approve(tmp_path, A, listed)
    assert set(approvals.current(tmp_path)) == {A}


def test_an_approval_stays_when_the_rule_stops_being_t0_and_only_the_owner_takes_it_back(tmp_path):
    approvals.approve(tmp_path, A, _list([_row(A)]), now=datetime(2026, 12, 7, 20, 0))
    live = approvals.standing(tmp_path, _list([_row(A, excess=0.01)]))
    assert live[0]["live"] and live[0]["then"]["excess"] == 0.02 and live[0]["now"]["excess"] == 0.01
    gone = approvals.standing(tmp_path, _list([]))
    assert not gone[0]["live"] and "不在判定清單上" in gone[0]["why"] and set(approvals.current(tmp_path)) == {A}
    back = approvals.standing(tmp_path, _list([_row(A, "T0 候選")]))
    assert not back[0]["live"] and "不是 T0" in back[0]["why"]

    with pytest.raises(approvals.ApprovalError, match="沒有核准過"):
        approvals.revoke(tmp_path, B)
    approvals.revoke(tmp_path, A, "落後了", now=datetime(2026, 12, 20, 9, 0))
    assert approvals.current(tmp_path) == {} and approvals.standing(tmp_path, _list([_row(A)])) == []
    lines = (tmp_path / approvals.FILE).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and [row["action"] for row in approvals.ledger(tmp_path)] == ["approve", "revoke"]   # nothing rewritten
    approvals.approve(tmp_path, A, _list([_row(A)]))                     # and it can be approved again
    assert len(approvals.ledger(tmp_path)) == 3 and set(approvals.current(tmp_path)) == {A}


def test_my_orders_offers_the_approved_rules_first():
    entries = [{"rule_hash": key} for key in (A, B, C)]
    pool = [{"spec_hash": A, "name": "甲", "tier": "T0", "combined": 0.4}, {"spec_hash": B, "name": "乙", "tier": "T0", "combined": 0.9},
            {"spec_hash": C, "name": "丙", "tier": "T0", "combined": None}]
    assert [row["rule_hash"] for row in my_orders.choices(entries, pool)] == [B, A]
    offered = my_orders.choices(entries, pool, count=1, approved={A, C})
    assert [(row["rule_hash"], row["approved"]) for row in offered] == [(A, True), (C, True)]      # every approved one


def test_can_go_live_counts_only_the_approved_rules_that_are_t0_today(tmp_path):
    approvals.approve(tmp_path, A, _list([_row(A), _row(B)]))
    approvals.approve(tmp_path, B, _list([_row(A), _row(B)]))
    pool = [{"spec_hash": A, "tier": "T0"}, {"spec_hash": B, "tier": "T0 候選"}, {"spec_hash": C, "tier": "T0"}]
    assert approvals.live_count(tmp_path, pool) == 1 and approvals.live_count(tmp_path / "none", pool) == 0


def test_the_home_page_line_of_an_approved_rule_counts_todays_orders_for_the_owners_account():
    """2026-12-07 (S10-W03): each approved rule, the newest approval first, with the orders the owner's own cash and
    holdings need today; a rule that is no longer T0 keeps its line and says so."""
    from quant_platform.research import my_orders

    entries = [{"rule_hash": "a" * 16, "name": "甲", "orders": [], "cash": 1000,
                "holdings": [{"code": "2330", "name": "台積電", "shares": 10, "value": 10000},
                             {"code": "2317", "name": "鴻海", "shares": 100, "value": 20000}]}]
    pool = [{"spec_hash": "a" * 16, "name": "甲", "tier": "T0"}, {"spec_hash": "b" * 16, "name": "乙", "tier": "T0 候選"}]
    approved = {"a" * 16: {"at": "2026-12-01T09:00:00+08:00", "name": "甲"},
                "b" * 16: {"at": "2026-12-03T09:00:00+08:00", "name": "乙"}}
    rows = my_orders.approved_today(approved, entries, pool, 62_000.0, {"2330": 5})
    assert [row["rule_hash"][0] for row in rows] == ["b", "a"]                 # the newest approval first
    second, first = rows
    assert not second["live"] and not second["has_account"] and "沒有這個規則的前向帳戶" in second["reason"]
    assert first["live"] and first["ok"] and first["buys"] == 2 and first["sells"] == 0 and first["buy_amount"] > 0
    whole = my_orders.plan(entries[0], 62_000.0, {"2330": 5})
    assert first["buy_amount"] == whole["buy_amount"]                           # the same figures as the full page
    assert my_orders.approved_today({}, entries, pool, 62_000.0, {}) == []
