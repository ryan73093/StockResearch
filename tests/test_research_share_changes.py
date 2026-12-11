"""2026-12-11: 3714 cut its capital on 2026-11-16. Accounts of five parts held it in three of them: the ledger check
multiplied the whole holding by all three parts' factors and reported two right accounts as wrong, and a sale on that very
day counted only part of what the shares had cost."""
import pytest

from quant_platform.research.costs import broker_costs
from quant_platform.research.stock_forward import explain_trades, kept_by_day, reconcile, share_changes

FACTORS = (15 / 28, 14 / 26, 15 / 29)                # 28, 26 and 29 shares in three parts became 15, 14 and 15


def _row(day, units, close, cash, **more):
    holdings = [{"code": "3714", "name": "富采", "units": units, "close": close, "value": units * close}] if units else []
    return {"rule_hash": "r", "date": day, "cash": cash, "contributed": 10_000.0, "benchmark_value": 10_000.0,
            "holdings": holdings, "value": cash + units * close, "trades_today": [], "adjustments_today": [],
            "income_today": 0.0, **more}


def _trade(side, shares, price):
    return {"code": "3714", "name": "富采", "side": side, "shares": shares, "price": price, "fee": 0.0, "tax": 0.0}


def _days(changes, sold=()):
    trades = [_trade("SELL", shares, 90.0) for shares in sold]
    left = 44 - sum(sold)
    return [_row("2026-11-12", 0, 0.0, 10_000.0),
            _row("2026-11-13", 83, 50.0, 10_000 - 83 * 50.0, trades_today=[_trade("BUY", 83, 50.0)]),
            _row("2026-11-16", left, 90.0, 10_000 - 83 * 50.0 + 380.0 + sum(sold) * 90.0, trades_today=trades,
                 adjustments_today=changes, income_today=380.0)]


@pytest.mark.parametrize("sold", [(), (15, 14, 15), (15,)])
@pytest.mark.parametrize("shares", [True, False])
def test_each_part_of_an_account_changes_its_own_shares(sold, shares):
    changes = [{"code": "3714", "factor": factor, **({"shares": -gone} if shares else {})}
               for factor, gone in zip(FACTORS, (13, 12, 14), strict=True)]
    days = _days(changes, sold)
    assert reconcile(days) == {}
    found = share_changes(days)
    assert [(row["date"], row["name"], row["before"], row["after"]) for row in found] == [("2026-11-16", "富采", 83, 44)]


def test_a_wrong_number_of_shares_is_still_reported():
    known = [{"code": "3714", "factor": factor, "shares": -gone} for factor, gone in zip(FACTORS, (13, 12, 13), strict=True)]
    assert "3714 股數 44.0000，前一天加今天交易應為 45.0000" in reconcile(_days(known))["r"][0]
    unknown = [{"code": "3714", "factor": factor} for factor in (0.60, 0.62)]
    assert "3714 股數 44.0000" in reconcile(_days(unknown))["r"][0]


def test_a_sale_on_the_day_of_the_change_takes_the_whole_cost_of_what_it_sells():
    changes = [{"code": "3714", "factor": 44 / 83, "shares": -39}]
    trades, results = explain_trades(_days(changes, (44,)), {})
    sale = next(trade for trade in trades if trade["side"] == "SELL")
    assert sale["cost"] == pytest.approx(83 * 50.0) and sale["pnl"] == pytest.approx(44 * 90.0 - 83 * 50.0)
    half = _days(changes, (22,))
    sale = next(trade for trade in explain_trades(half, {})[0] if trade["side"] == "SELL")
    assert sale["cost"] == pytest.approx(83 * 50.0 / 2)
    counted = kept_by_day(half, broker_costs("cathay"))["2026-11-16"]
    assert counted["cash_back"] < half[-1]["cash"] + 22 * 90.0 and counted["held_loss"] <= 0
