"""Today's advice from the investor's plan (S5-W02, first version).

The plan names a strategy (a built-in baseline for now). On the strategy's
invest session this service turns the plan amount, the real account's cash
and holdings and the signal asset's closes into after-hours odd-lot orders
with the same sizing, allocation, fee and fill rules as the research engine
(research/engine.py, research/costs.py). On other sessions it says that no
action is needed and when the next invest session is. It never places
orders; the investor copies them to the broker.
"""

from __future__ import annotations

import math
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from quant_platform.research.allocation import adjust_gaps, describe_target, target_weights
from quant_platform.research.costs import BROKERS, ORDER_LIMIT, CostModel, affordable_shares, fill_price, order_limit
from quant_platform.research.spec import BASELINES, StrategySpec

TAIPEI = ZoneInfo("Asia/Taipei")
MARKET_CLOSE = time(13, 30)
SUFFIXES = ("TW", "TWO")


@dataclass(frozen=True, slots=True)
class PlanOrder:
    """``limit_price`` is what the investor enters (close ± 1%, so the order fills); ``amount``, fee
    and tax are estimated at the expected fill (close ± slippage, like the research engine);
    ``worst_case`` is the amount at the limit: the most a buy costs with its fee, or the least a
    sell brings after fee and tax."""

    symbol: str
    side: str
    shares: int
    limit_price: float
    reference_close: float
    amount: float
    fee: int
    tax: int
    expected_price: float = 0.0
    worst_case: float = 0.0
    name: str = ""       # 2026-12-07: a rule's order carries the stock's name and its session
    session: str = ""


@dataclass(frozen=True)
class PlanDecision:
    kind: str  # invest | rebalance | idle | wait_close | no_plan | missing_data
    headline: str
    plan_version: int | None
    strategy: str
    invest_day: date | None
    orders: list[PlanOrder] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    budget: float = 0.0
    data_time: str = ""
    missed_day: date | None = None  # the invest session this catch-up advice makes up for
    every_session: bool = False     # 2026-12-11: the plan follows a rule — any session may have orders, none is "the invest day"


def clamped_date(year: int, month: int, day: int) -> date:
    """``day`` in that month, or the month's last day when it is shorter (31 → 30/28)."""
    return date(year, month, min(day, monthrange(year, month)[1]))


def invest_session(spec: StrategySpec, salary_day: int, today: date, calendar) -> date:
    """This month's invest session for the spec, or next month's once passed."""
    day_of_month = salary_day if spec.contribution.invest_on == "contribution_day" else spec.contribution.day_of_month

    def session_for(year: int, month: int) -> date:
        target = clamped_date(year, month, day_of_month)
        return target if calendar.is_trading_day(target) else calendar.next_trading_day(target)

    session = session_for(today.year, today.month)
    if session < today:
        year, month = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        session = session_for(year, month)
    return session


class PlanDecisionService:
    def __init__(self, plans, account, bars, calendar_store, costs: CostModel | None = None,
                 research_dir=None) -> None:
        self._research_dir = research_dir     # where the approved rules and the 13:50 orders are
        self._plans = plans
        self._account = account
        self._bars = bars
        self._calendar_store = calendar_store
        self._fixed_costs = costs  # otherwise the plan's broker profile

    def _closes(self, code: str, now: datetime) -> tuple[str | None, list[tuple[date, float]]]:
        for suffix in SUFFIXES:
            bars = self._bars.list_bars(f"{code}.{suffix}", as_of=now)
            if bars:
                return f"{code}.{suffix}", [
                    (bar.event_time.astimezone(TAIPEI).date(), float(bar.close)) for bar in bars
                ]
        return None, []

    def _rule_decision(self, plan, spec, now: datetime) -> PlanDecision:
        """2026-12-07 (S10-W03): the plan names a rule the owner approved (research/plan_rules.py). Every session after
        the 13:50 orders are written, the rule's forward account is the target and the owner's own account is brought
        to the same proportions (research/my_orders.plan — the same reading as the 照規則今天要買賣什麼 page)."""
        from quant_platform.research import plan_rules

        today = now.date()
        calendar = self._calendar_store.calendar("TW")
        base = {"plan_version": plan.version, "strategy": spec.name, "every_session": True}
        if not calendar.is_trading_day(today):
            return PlanDecision("idle", "今天休市，不需操作", invest_day=calendar.next_trading_day(today),
                                reasons=["這個規則每個交易日 13:50 的盤後單出來後才列委託。"], **base)
        broker = BROKERS.get(getattr(plan, "broker", "") or "conservative", BROKERS["conservative"])
        costs = self._fixed_costs or broker.cost_model()
        account = self._account.overview(include_shadow=False)
        held = {str(item.symbol).split(".")[0]: int(item.shares) for item in account.holdings if item.shares > 0}
        found = plan_rules.today(self._research_dir, spec.rule_hash, float(account.cash), held, today, costs,
                                 previous=calendar.previous_trading_day(today, inclusive=False))
        if found["state"] == "waiting":
            late = now.time() >= time(14, 30)
            return PlanDecision(
                "missing_data" if late else "wait_close",
                "今天的盤後單沒有產生，沒有委託可列" if late else "今天的委託在 13:50 盤後單算完後列出",
                invest_day=today, reasons=[
                    "這個規則每個交易日都可能買賣：13:50 用當天的價格算出規則的持股，再和你的持股比。",
                    "盤後零股 13:40～14:30 收單。"], **base)
        if found["state"] == "no_account":
            return PlanDecision("missing_data", "今天的盤後單裡沒有這個規則的前向帳戶，沒有委託可列", invest_day=today,
                                reasons=["規則不在這個月的名單上時不會有前向帳戶；到「判定清單」看它現在的狀態。"], **base)
        if found["state"] == "blocked":
            return PlanDecision("missing_data", "今天的資料有問題，先不列委託", invest_day=today, reasons=[
                *found["reasons"], "你現有的持股先不用動；資料補好以後重新整理，就會照規則列出來。"], **base)
        result = found["result"]
        if not result["ok"]:
            return PlanDecision("missing_data", f"{result.get('reason') or '算不出委託'}", invest_day=today,
                                reasons=["你的現金與持股以「持倉」頁記錄的為準；入金、成交要先記錄。"], **base)
        orders: list[PlanOrder] = []
        for row in result["sells"] + result["buys"]:
            for part in row["parts"]:
                shares, close = int(part["shares"]), float(row["close"])
                limit = float(part.get("limit") or part.get("price") or close)
                amount = shares * close
                fee, tax = costs.fee(amount), costs.tax(amount, "stock", row["side"])
                at_limit = shares * (max(limit, close) if row["side"] == "BUY" else limit)
                worst = at_limit + costs.fee(at_limit) if row["side"] == "BUY" else (
                    at_limit - costs.fee(at_limit) - costs.tax(at_limit, "stock", "SELL"))
                orders.append(PlanOrder(row["code"], row["side"], shares, limit, close, amount, fee, tax, close, worst,
                                        name=str(row.get("name") or ""),
                                        session="盤後定價" if "price" in part else "盤後零股"))
        reasons = [(f"規則的前向帳戶今天收盤後持有 {found['holdings']} 檔；你的帳戶 {result['total']:,} 元照同樣的比例換算"
                    "（留 1.2% 付限價與手續費），和你現在的持股差多少就是今天的委託。")]
        if result["waiting"]:
            reasons.append(f"{len(result['waiting'])} 檔今天收在漲停或跌停，盤後買不到或賣不掉，沒有列；明天照明天的狀況重算。")
        if any(row.get("cut") for row in result["buys"]):
            reasons.append("現金不夠買齊，買進的每一檔照同樣比例縮小。")
        if result["left"]:
            reasons.append(f"{len(result['left'])} 檔只差一點，不動（一筆最低手續費 20 元）。")
        if result["unknown"]:
            reasons.append(f"你持有的 {'、'.join(result['unknown'])} 今天沒有價格，沒有算進去。")
        reasons.append("每一檔的原因與應有持股在「研究 › 照規則今天要買賣什麼」。")
        sells, buys = len(result["sells"]), len(result["buys"])
        if not orders:
            return PlanDecision("idle", "今天不需操作：你的持股和規則一致", invest_day=today, reasons=reasons,
                                data_time=f"{today:%m/%d} 13:50 盤後單", **base)
        return PlanDecision("rebalance", f"今天照規則賣 {sells} 檔、買 {buys} 檔", invest_day=today, orders=orders,
                            reasons=reasons, budget=float(result["buy_amount"]),
                            data_time=f"{today:%m/%d} 13:50 盤後單", **base)

    def decide(self, now: datetime | None = None) -> PlanDecision:
        now = (now or datetime.now(TAIPEI)).astimezone(TAIPEI)
        today = now.date()
        plan = self._plans.current()
        if plan is None:
            return PlanDecision("no_plan", "還沒有投資計畫", None, "", None)
        strategies = self._plans.strategies() if hasattr(self._plans, "strategies") else BASELINES
        spec = strategies.get(plan.strategy_key)
        if spec is None:
            return PlanDecision(
                "missing_data", "計畫採用的策略已不可用（可能已撤銷核准），請到計畫頁改選",
                plan.version, plan.strategy_key, None,
            )
        if getattr(spec, "kind", "") == "rule":
            return self._rule_decision(plan, spec, now)
        calendar = self._calendar_store.calendar("TW")
        session = invest_session(spec, plan.salary_day, today, calendar)
        missed = self._missed_session(spec, plan.salary_day, today, calendar) if session != today else None
        base = dict(plan_version=plan.version, strategy=spec.name, invest_day=session if missed is None else today,
                    missed_day=missed)
        if session != today and missed is None:
            return PlanDecision(
                "idle", f"今天不需操作：下次投入日 {session:%m/%d}", reasons=[
                    f"「{spec.name}」只在投入日操作；每月投入 {plan.monthly_amount:,.0f} 元。"
                ], **base,
            )
        label = "今天是投入日" if missed is None else f"{missed:%m/%d} 投入日之後還沒有買進紀錄"
        if now.time() < MARKET_CLOSE:
            return PlanDecision(
                "wait_close", f"{label}：13:30 收盤後產生{'補買' if missed else ''}委託", reasons=[
                    "盤後零股 13:40 開始收單；委託以今日收盤價計算。"
                ], **base,
            )

        prices: dict[str, float] = {}
        previous: dict[str, float | None] = {}
        histories: dict[str, list[tuple[date, float]]] = {}
        for code in sorted(set(spec.assets) | {spec.signal} | spec.signals):
            symbol, history = self._closes(code, now)
            if not history or history[-1][0] != today:
                return PlanDecision(
                    "missing_data", f"{code} 今日收盤尚未取得，稍後重新整理", reasons=[
                        "盤後資料通常在 13:45 前後齊全。"
                    ], **base,
                )
            histories[code] = history
            prices[code] = history[-1][1]
            previous[code] = history[-2][1] if len(history) > 1 else None

        broker = BROKERS.get(getattr(plan, "broker", "") or "conservative", BROKERS["conservative"])
        costs = self._fixed_costs or broker.cost_model()
        account = self._account.overview(include_shadow=False)
        month_key = (today.year, today.month)
        deposited = any(
            flow.kind == "deposit" and (flow.day.year, flow.day.month) == month_key for flow in account.flows
        )
        new_money = float(plan.monthly_amount)
        cash = account.cash + (0.0 if deposited else new_money)
        reasons = [] if deposited else [f"本月入金尚未記錄，先以計畫金額 {new_money:,.0f} 元計算。"]
        if missed is not None:
            reasons.append(
                f"本月入金已記錄，但 {missed:%m/%d} 投入日之後沒有買進紀錄（可能沒成交或還沒下單），今天補買；"
                "如果其實已經買了，到持倉頁回報成交，這則就不會再出現。"
            )
        multiplier, why = self._multiplier(spec, histories[spec.signal])
        if why:
            reasons.append(why)
        if spec.sizing.type == "all_cash":
            budget = cash
        else:
            budget = min(cash, new_money * multiplier)
            cap = new_money * spec.sizing.max_reserve_months
            if cash - budget > cap:
                budget = cash - cap
                reasons.append(f"閒置現金超過 {spec.sizing.max_reserve_months:g} 個月上限，多投入超出部分。")

        holdings = {item.symbol: item for item in account.holdings}
        values = {code: (holdings[code].shares * prices[code] if code in holdings else 0.0) for code in spec.assets}
        orders: list[PlanOrder] = []
        kind = "invest"
        # The same targets as the research engine; split-adjusted closes like its signals.
        adjusted = {code: adjust_gaps([close for _, close in history]) for code, history in histories.items()}

        def trailing(code: str, sessions: int) -> list[float]:
            return adjusted.get(code, [])[-sessions:]

        weights = target_weights(spec, trailing)
        why_target = describe_target(spec, trailing)
        if why_target:
            reasons.append(why_target)
        invested = sum(values.values())
        if (len(weights) > 1 or sum(weights.values()) < 1 - 1e-9) and spec.allocation.rebalance == "band" and invested > 0:
            drift = max(abs(values[code] / invested - weights[code]) for code in weights)
            if drift > spec.allocation.band:
                kind = "rebalance"
                reasons.append(f"配置偏離目標 {drift:.1%}，超過 {spec.allocation.band:.0%} 區間，賣高買低。")
                target_total = invested + budget
                for code in sorted(weights):
                    excess = values[code] - weights[code] * target_total
                    if excess > 0 and code in holdings:
                        price = fill_price(prices[code], "SELL", costs.slippage_bps)
                        limit = order_limit(prices[code], "SELL", previous[code])
                        shares = min(holdings[code].shares, math.floor(excess / price))
                        if shares > 0:
                            amount = shares * price
                            fee = costs.fee(amount)
                            tax = costs.tax(amount, _tax_kind(code), "SELL")
                            lowest = shares * limit
                            least = lowest - costs.fee(lowest) - costs.tax(lowest, _tax_kind(code), "SELL")
                            orders.append(PlanOrder(code, "SELL", shares, limit, prices[code], amount, fee, tax,
                                                    price, least))
                            budget += least  # buy only with what the sale brings even at its limit
                            values[code] -= shares * prices[code]
        budget = max(0.0, budget)
        target_total = sum(values.values()) + budget
        gaps = {code: max(0.0, weights[code] * target_total - values[code]) for code in weights}
        gap_total = sum(gaps.values())
        remaining = budget
        for code in sorted(weights):
            allowance = budget * gaps[code] / gap_total if gap_total > 0 else budget * weights[code]
            allowance = min(allowance, remaining)
            price = fill_price(prices[code], "BUY", costs.slippage_bps)
            limit = order_limit(prices[code], "BUY", previous[code])
            shares = affordable_shares(allowance, limit, costs)  # still within the cash if it fills at the limit
            if shares > 0:
                amount = shares * price
                fee = costs.fee(amount)
                most = shares * limit + costs.fee(shares * limit)
                orders.append(PlanOrder(code, "BUY", shares, limit, prices[code], amount, fee, 0, price, most))
                remaining -= most
        fee_terms = "原價" if costs.fee_discount >= 1 else f"{costs.fee_discount * 10:g} 折"
        reasons.append(
            f"限價＝收盤{'加' if not any(order.side == 'SELL' for order in orders) else '加減'} {ORDER_LIMIT:.0%}"
            "（進位到升降單位、不超過漲跌停）：盤後零股 14:30 以單一價格撮合，所有成交都是同一個價格，"
            "限價只決定買不買得到。2020-10 起抽樣 144 天，0050 限價收盤加 0.2% 約 85% 成交、加 1% 約 99%；"
            f"股數依限價計算，以限價成交也不超過可用資金。預估金額以收盤加減 {costs.slippage_bps:g} bps 計。"
        )
        reasons.append(
            f"手續費以{broker.name}估算（{fee_terms}、每筆最低 {costs.minimum_fee} 元"
            f"{'；月退的退佣不計入' if '月退' in broker.rebate else ''}），實際以對帳單為準。"
        )
        if not orders:
            if missed is not None:  # nothing to catch up after all: back to the usual idle day
                return PlanDecision(
                    "idle", f"今天不需操作：下次投入日 {session:%m/%d}", reasons=reasons,
                    **{**base, "invest_day": session, "missed_day": None},
                )
            headline = ("今天是投入日：依規則保留現金、暫不買進" if not any(weights.values())
                        else "今天是投入日，但可用資金不足以買進 1 股")
            return PlanDecision(
                "idle", headline, reasons=reasons, budget=budget, data_time=f"{today:%m/%d} 收盤", **base,
            )
        headline = ("今天依計畫投入：" if missed is None else f"{missed:%m/%d} 投入日沒有買進紀錄，今天補買：") + "、".join(
            f"{'買進' if order.side == 'BUY' else '賣出'} {order.symbol} {order.shares:,} 股" for order in orders
        )
        return PlanDecision(
            kind, headline, orders=orders, reasons=reasons, budget=budget,
            data_time=f"{today:%m/%d} 收盤", **base,
        )

    def _missed_session(self, spec: StrategySpec, salary_day: int, today: date, calendar) -> date | None:
        """This month's invest session once it has passed with the month's deposit recorded but no
        buy since: the money still waits (the order did not fill, or was not placed), so the
        advice repeats on the following sessions of the month until a buy is reported."""
        missed = invest_session(spec, salary_day, today.replace(day=1), calendar)
        if not (missed < today and (missed.year, missed.month) == (today.year, today.month)):
            return None
        account = self._account.overview(include_shadow=False)
        deposited = any(
            flow.kind == "deposit" and (flow.day.year, flow.day.month) == (today.year, today.month)
            for flow in account.flows
        )
        bought = any(trade.side == "BUY" and trade.day >= missed for trade in account.trades)
        return missed if deposited and not bought and account.cash > 0 else None

    @staticmethod
    def _multiplier(spec: StrategySpec, history: list[tuple[date, float]]) -> tuple[float, str]:
        sizing = spec.sizing
        closes = adjust_gaps([close for _, close in history])  # a split is not a fall
        if sizing.type == "moving_average":
            window = closes[-sizing.ma_sessions:]
            if len(window) < sizing.ma_sessions:
                return 1.0, f"{spec.signal} 行情不足 {sizing.ma_sessions} 個交易日，先用 1 倍。"
            average = sum(window) / len(window)
            weak = window[-1] < average
            factor = sizing.weak_multiplier if weak else sizing.strong_multiplier
            return factor, (
                f"{spec.signal} 收盤 {window[-1]:,.2f} {'低於' if weak else '高於'} {sizing.ma_sessions} 日均線 "
                f"{average:,.2f}，投入當月新資金的 {factor:g} 倍。"
            )
        if sizing.type == "drawdown":
            window = closes[-252:]
            drawdown = window[-1] / max(window) - 1
            weak = drawdown <= -sizing.drawdown_threshold
            factor = sizing.weak_multiplier if weak else sizing.strong_multiplier
            return factor, (
                f"{spec.signal} 距一年高點 {drawdown:+.1%}（門檻 {-sizing.drawdown_threshold:.0%}），投入 {factor:g} 倍。"
            )
        return 1.0, ""


def _tax_kind(code: str) -> str:
    from quant_platform.application.actual_account import tax_kind

    return tax_kind(code)
