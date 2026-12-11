"""2026-12-07 (S10-W03): a rule the owner approved as the plan's strategy — the plan page's list and the day's advice."""
import json
from datetime import UTC, date, datetime, time
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from quant_platform.application.investment_plan import InvestmentPlanError, parse_plan_form
from quant_platform.application.plan_decision import PlanDecisionService
from quant_platform.domain.entities import InvestmentPlan
from quant_platform.market_calendar import TradingCalendar
from quant_platform.research import approvals, plan_rules
from quant_platform.research.costs import BROKERS
from quant_platform.research.spec import BASELINES

TAIPEI = ZoneInfo("Asia/Taipei")
DAY = date(2026, 10, 5)                     # a Monday
A, B = "a" * 64, "b" * 64


def listed(*keys):
    return {"sessions": 60, "needed": 60, "start": "2026-09-01", "end": "2026-11-30", "benchmark": -0.1,
            "rows": [{"spec_hash": key, "name": f"規則{key[0]}", "tier": "T0", "excess": 0.05, "sold_excess": 0.03,
                      "reconciled": True} for key in keys]}


def orders_file(research, day=DAY, rules=None):
    folder = research / "forward" / "stocks" / "orders"
    folder.mkdir(parents=True, exist_ok=True)
    rules = rules if rules is not None else [
        {"rule_hash": A, "name": "規則a", "rank": 1, "cash": 0, "orders": [{"code": "2330", "name": "台積電", "side": "BUY"}],
         "holdings": [{"code": "2330", "name": "台積電", "shares": 100, "value": 60000},
                      {"code": "1101", "name": "台泥", "shares": 2000, "value": 40000}]}]
    (folder / f"{day.isoformat()}.json").write_text(json.dumps({"date": day.isoformat(), "rules": rules},
                                                               ensure_ascii=False), encoding="utf-8")


class Plans:
    def __init__(self, research, key):
        self.research = research
        self.plan = InvestmentPlan(3, datetime(2026, 9, 1, tzinfo=UTC), Decimal(10_000), 5, key, 0.3)

    def current(self):
        return self.plan

    def strategies(self):
        return {**BASELINES, **plan_rules.catalog(self.research)}


class Calendars:
    def calendar(self, market):
        return TradingCalendar("TW", [], covered_years=[2026])


def service(research, cash=100_000.0, holdings=(), key="rule:" + A):
    account = SimpleNamespace(overview=lambda include_shadow=True: SimpleNamespace(
        cash=cash, holdings=[SimpleNamespace(symbol=symbol, shares=shares) for symbol, shares in holdings],
        flows=[], trades=[]))
    return PlanDecisionService(Plans(research, key), account, None, Calendars(), research_dir=research)


def at(hour, minute=0, day=DAY):
    return datetime.combine(day, time(hour, minute), TAIPEI)


def test_the_plan_offers_the_approved_rules_and_drops_one_taken_back(tmp_path):
    assert plan_rules.catalog(tmp_path) == {}
    approvals.approve(tmp_path, A, listed(A, B), now=datetime(2026, 12, 1, 9, tzinfo=TAIPEI))
    approvals.approve(tmp_path, B, listed(A, B), now=datetime(2026, 12, 2, 9, tzinfo=TAIPEI))
    catalog = plan_rules.catalog(tmp_path)
    assert list(catalog) == ["rule:" + B, "rule:" + A]                      # the newest approval first
    assert catalog["rule:" + A].name == "你核准的規則：規則a" and catalog["rule:" + A].kind == "rule"
    assert "2026-12-01 核准" in catalog["rule:" + A].description and "13:50" in catalog["rule:" + A].description
    form = {"monthly_amount": "10000", "salary_day": "5", "strategy_key": "rule:" + A, "max_drawdown_tolerance": "30"}
    assert parse_plan_form(form, {**BASELINES, **catalog})["strategy_key"] == "rule:" + A
    approvals.revoke(tmp_path, A)
    assert list(plan_rules.catalog(tmp_path)) == ["rule:" + B]
    with pytest.raises(InvestmentPlanError):
        parse_plan_form(form, {**BASELINES, **plan_rules.catalog(tmp_path)})


def test_the_days_advice_is_the_rules_holdings_against_the_owners_account(tmp_path):
    approvals.approve(tmp_path, A, listed(A))
    orders_file(tmp_path)
    decision = service(tmp_path).decide(at(14))
    assert decision.kind == "rebalance" and decision.headline == "今天照規則賣 0 檔、買 2 檔"
    assert decision.strategy == "你核准的規則：規則a" and decision.plan_version == 3 and decision.invest_day == DAY
    # 100,000 less the 1.2% reserve, in the rule's proportions (60% / 40%): 98 shares at 600, 1,976 at 20 — the 1,000
    # as one lot at the close after hours, the 976 as an odd-lot order at the limit
    got = [(order.symbol, order.side, order.shares, order.limit_price, order.session) for order in decision.orders]
    assert got == [("2330", "BUY", 98, 606.0, "盤後零股"), ("1101", "BUY", 1000, 20.0, "盤後定價"),
                   ("1101", "BUY", 976, 20.2, "盤後零股")]
    first = decision.orders[0]
    assert first.name == "台積電" and first.reference_close == 600.0 and first.amount == 58_800
    assert first.worst_case == 98 * 606 + BROKERS["conservative"].cost_model().fee(98 * 606)   # the most it can cost
    assert sum(order.worst_case for order in decision.orders) <= 100_000                    # never more than the cash
    assert "持有 2 檔" in decision.reasons[0] and "100,000 元" in decision.reasons[0]
    assert decision.data_time == "10/05 13:50 盤後單"


def test_holding_what_the_rule_holds_means_nothing_to_do_and_a_sale_when_the_rule_left(tmp_path):
    approvals.approve(tmp_path, A, listed(A))
    orders_file(tmp_path)
    same = service(tmp_path, cash=1_200.0, holdings=[("2330.TW", 98), ("1101.TW", 1976)]).decide(at(14))
    assert same.kind == "idle" and same.headline == "今天不需操作：你的持股和規則一致" and same.orders == []
    orders_file(tmp_path, rules=[{"rule_hash": A, "name": "規則a", "rank": 1, "cash": 0,
                                  "orders": [{"code": "1101", "name": "台泥", "side": "SELL"}],
                                  "holdings": [{"code": "2330", "name": "台積電", "shares": 100, "value": 60000}]}])
    table = tmp_path / "forward" / "stocks" / "orders"
    out = service(tmp_path, cash=0.0, holdings=[("2330.TW", 98), ("1101.TW", 500)])
    # 1101 has no price in the rule's account any more and no kept table: it is said, not silently dropped
    decision = out.decide(at(14))
    assert table.is_dir() and any("1101" in reason and "沒有價格" in reason for reason in decision.reasons)


def test_before_the_orders_are_written_it_waits_and_says_so_when_they_never_come(tmp_path):
    approvals.approve(tmp_path, A, listed(A))
    early = service(tmp_path).decide(at(13, 35))
    assert early.kind == "wait_close" and "13:50" in early.headline and early.orders == []
    late = service(tmp_path).decide(at(14, 45))
    assert late.kind == "missing_data" and "沒有產生" in late.headline
    closed = service(tmp_path).decide(at(14, 0, date(2026, 10, 4)))                 # a Sunday
    assert closed.kind == "idle" and "休市" in closed.headline and closed.invest_day == DAY


def test_a_rule_without_a_forward_account_today_or_an_empty_account_is_said(tmp_path):
    approvals.approve(tmp_path, A, listed(A))
    orders_file(tmp_path, rules=[])
    missing = service(tmp_path).decide(at(14))
    assert missing.kind == "missing_data" and "沒有這個規則的前向帳戶" in missing.headline
    orders_file(tmp_path)
    empty = service(tmp_path, cash=0.0).decide(at(14))
    assert empty.kind == "missing_data" and "沒有現金也沒有持股" in empty.headline and "持倉" in empty.reasons[0]


def test_taking_the_approval_back_leaves_the_plan_saying_the_strategy_is_gone(tmp_path):
    approvals.approve(tmp_path, A, listed(A))
    orders_file(tmp_path)
    approvals.revoke(tmp_path, A)
    decision = service(tmp_path).decide(at(14))
    assert decision.kind == "missing_data" and "撤銷核准" in decision.headline and decision.orders == []


def test_the_plan_page_lists_an_approved_rule_and_the_home_page_follows_it(tmp_path):
    from quant_platform.config import Settings
    from quant_platform.container import build_container
    from quant_platform.dashboard.app import create_app

    settings = Settings(database_url=f"sqlite:///{tmp_path / 'v2.db'}", scheduler_in_web=False)
    client = create_app(build_container(settings)).test_client()
    assert "你核准的規則：" not in client.get("/plan").get_data(as_text=True)
    approvals.approve(tmp_path / "research", A, listed(A))
    page = client.get("/plan").get_data(as_text=True)
    assert f'value="rule:{A}"' in page and "你核准的規則：規則a" in page
    saved = client.post("/plan", data={"monthly_amount": "10000", "salary_day": "5", "strategy_key": "rule:" + A,
                                       "max_drawdown_tolerance": "30", "broker": "cathay"}, follow_redirects=True)
    assert "已儲存投資計畫第 1 版" in saved.get_data(as_text=True)
    home = client.get("/").get_data(as_text=True)
    assert "策略：你核准的規則：規則a" in home
    approvals.revoke(tmp_path / "research", A)
    assert "請到計畫頁改選" in client.get("/").get_data(as_text=True)


# --- 2026-12-11: broken data stop the day's orders (需求 §3), and say why ---------------------------------------------
def store(research, days, codes=1000, broken=0, chips=None):
    """A listed-stock store: every code at 10 on each day; ``broken`` codes at 20 on the last one."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    folder = research / "history" / "stocks" / "twse"
    folder.mkdir(parents=True, exist_ok=True)
    rows = [(day, f"{1000 + code}", 20.0 if day == days[-1] and code < broken else 10.0) for day in days for code in range(codes)]
    pq.write_table(pa.table({"date": [row[0] for row in rows], "code": [row[1] for row in rows],
                             "close": [row[2] for row in rows]}), folder / "2026.parquet")
    if chips:
        (research / "history" / "chips").mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.table({"date": [chips]}), research / "history" / "chips" / "TaiwanStockShareholding.parquet")


SESSIONS = [date(2026, 9, day) for day in (21, 22, 23, 24, 28, 29, 30)] + [date(2026, 10, 1), date(2026, 10, 2)]


def test_broken_data_stop_the_days_orders_and_say_why(tmp_path):
    approvals.approve(tmp_path, A, listed(A))
    orders_file(tmp_path)
    store(tmp_path, SESSIONS, chips=date(2026, 10, 1))
    assert service(tmp_path).decide(at(14)).kind == "rebalance"                      # sound: the orders as before
    store(tmp_path, SESSIONS[:-1])                                                   # Friday's closes never came
    late = service(tmp_path, holdings=[("2330.TW", 98)]).decide(at(14))
    assert late.kind == "missing_data" and late.orders == [] and late.headline == "今天的資料有問題，先不列委託"
    assert "只到 2026-10-01" in late.reasons[0] and "持股先不用動" in late.reasons[-1]


def test_what_counts_as_broken(tmp_path):
    from quant_platform.research.quality import blocking

    history, previous = tmp_path / "history", SESSIONS[-1]
    assert blocking(history, previous) == []                                         # no store: not judged here
    store(tmp_path, SESSIONS, broken=19)                                             # a wild day is not a broken one
    assert blocking(history, previous) == []
    store(tmp_path, SESSIONS, broken=20)
    assert "20 檔一天漲跌超過 10%" in blocking(history, previous)[0]
    store(tmp_path, SESSIONS)
    table = {f"{1000 + code}": 10.0 for code in range(1000)}
    assert blocking(history, previous, table) == []
    assert "只有 900 檔" in blocking(history, previous, dict(list(table.items())[:900]))[0]
    assert "漲跌超過 10%" in blocking(history, previous, {**table, **{f"{1000 + code}": 5.0 for code in range(25)}})[0]
    store(tmp_path, SESSIONS, chips=SESSIONS[3])                                     # five sessions behind: allowed
    assert blocking(history, previous) == []
    store(tmp_path, SESSIONS, chips=SESSIONS[2])
    assert "落後 6 個交易日" in blocking(history, previous)[0]


# --- 2026-12-11: LINE — a rule's quiet day is not an invest day gone wrong -----------------------------------------------
def test_line_calls_a_rules_quiet_day_a_quiet_day(tmp_path):
    from quant_platform.config import Settings
    from quant_platform.scheduler.runner import notify_plan_advice

    def told(decision, now, summary=True):
        sent = []
        line = SimpleNamespace(enabled=True, send=lambda key, title, text, once=True: sent.append((key, title, text)) or "sent")
        notify_plan_advice(SimpleNamespace(
            settings=Settings(line_daily_summary=summary), notification_service=line,
            plan_decision_service=SimpleNamespace(decide=lambda moment: decision),
            market_calendar=SimpleNamespace(calendar=lambda market: SimpleNamespace(holiday_aware=True, closure=lambda day: None))),
            now)
        return sent

    approvals.approve(tmp_path, A, listed(A))
    orders_file(tmp_path)
    same = service(tmp_path, cash=1_200.0, holdings=[("2330.TW", 98), ("1101.TW", 1976)]).decide(at(14, 16))
    (key, title, text), = told(same, at(14, 16))
    assert key == "daily:2026-10-05" and title == "今日不需操作" and "投入日" not in text and "下一個交易日 13:50" in text
    assert told(same, at(14, 16), summary=False) == []
    (key, _title, text), = told(service(tmp_path).decide(at(14)), at(14))
    assert key == "plan:2026-10-05" and "照規則的委託" in text and "投入日" not in text
    store(tmp_path, SESSIONS[:-1])
    broken = service(tmp_path).decide(at(14, 16))
    assert told(broken, at(14, 5)) == []                                             # it may still come right
    (key, title, text), = told(broken, at(14, 16))
    assert key == "plan-problem:2026-10-05" and "投入日" not in title + text and "先不列委託" in text
