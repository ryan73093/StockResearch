"""2026-12-11: the searches' quick account trades as the engine does — nothing at a locked close, no more than the turnover
allows, no free rebalancing — and the GPU gives the plain account's numbers."""
from datetime import date, timedelta

import numpy as np
import pytest

from quant_platform.research import scan
from quant_platform.research.costs import BROKERS
from quant_platform.research.scan_traded import Accounts, Market, account, load_market

COSTS = BROKERS["cathay"].cost_model()


def arrays(seed=0, symbols=90, sessions=170, signals=5):
    rng = np.random.default_rng(seed)
    percentiles = rng.random((2, signals, symbols, sessions)).astype(np.float16)
    percentiles[:, :, :8, :30] = np.nan
    percentiles[1, :, 40:, :] = np.nan
    if signals > 2:
        percentiles[:, 2] = np.round(percentiles[:, 2] * 4) / 4      # many equal values: the tie-break matters
    days = [date(2016, 1, 4) + timedelta(days=index) for index in range(sessions)]
    return scan.Arrays(names=[f"s{index}" for index in range(signals)], percentiles=percentiles,
                       next_returns=rng.normal(0.0005, 0.02, (symbols, sessions)).astype(np.float32),
                       calm=rng.uniform(5, 50, (symbols, sessions)).astype(np.float32),
                       industry=rng.integers(0, 6, symbols).astype(np.int32),
                       weekly_days=np.array([day.weekday() == 0 for day in days]), bench=rng.normal(0.0004, 0.01, sessions),
                       days=days, rising=(rng.random((symbols, sessions)) > 0.5).astype(np.uint8),
                       liquidity=rng.integers(1, 6, (symbols, sessions)).astype(np.float32) * 1e7,
                       beta_calm=(1 / rng.uniform(0.3, 2.0, (symbols, sessions))).astype(np.float32))


def market(data, seed=1, locked=0.08, turnover=(5e6, 1e8)):
    rng = np.random.default_rng(seed)
    shape = data.next_returns.shape
    flows = np.array([10_000.0 if day.day == 5 else 0.0 for day in data.days])
    flows[0] += 300_000.0
    return Market(rng.random(shape) > locked, rng.random(shape) > locked, rng.uniform(*turnover, shape).astype(np.float32), flows)


def free(data, **changes):
    shape = data.next_returns.shape
    flows = np.zeros(shape[1])
    flows[0] = 300_000.0
    return Market(**{"can_buy": np.ones(shape, bool), "can_sell": np.ones(shape, bool),
                     "turnover": np.full(shape, np.inf, np.float32), "flows": flows, **changes})


@pytest.mark.parametrize("universe,check,weighting,hold", [
    ("all", "weekly", "equal", "days"), ("all", "daily", "equal", "free"), ("all", "weekly", "inverse_vol", "trend"),
    ("large", "daily", "inverse_beta", "days"), ("large", "weekly", "equal", "free"), ("all", "daily", "inverse_vol", "trend")])
def test_the_gpu_gives_the_plain_account(universe, check, weighting, hold):
    pytest.importorskip("torch")                                    # on the processor when the card is busy
    from quant_platform.research.scan_gpu import Device

    data = arrays()
    trade = market(data)
    items = [{"factors": factors, "universe": universe, "weighting": weighting, "check": check, "hold": hold}
             for factors in (["s0"], ["s2"], ["s1", "s2"], ["s2", "s3", "s4"], ["s0", "s1", "s3", "s4"])]
    checks = np.array([day.weekday() == 3 for day in data.days]) if check == "weekly" else None
    returns, entries, money = Accounts(Device(data), trade)(items, COSTS, checks, 0.2)
    for item, mine, count, end in zip(items, returns, entries, money, strict=True):
        expected, bought, final = account(data, trade, item, COSTS, checks, 0.2)
        assert np.allclose(mine, expected, atol=1e-7), item
        assert count == bought and end == pytest.approx(final, rel=1e-6)


def one(**changes):
    """Two signals' worth of certainty: stocks 0..19 are always the first twenty, 20..39 the next."""
    data = arrays(symbols=40, sessions=30, signals=1)
    data.percentiles[:] = np.linspace(1, 0.01, 40, dtype=np.float16)[None, None, :, None]
    data.industry[:] = np.arange(40) % 10
    data.next_returns[:] = 0.0
    for name, values in changes.items():
        setattr(data, name, values)
    return data, {"factors": ["s0"], "universe": "all", "weighting": "equal", "check": "weekly", "hold": "free"}


def test_a_stock_locked_at_limit_up_is_not_bought_until_it_opens():
    data, item = one()
    data.next_returns[0, :] = 0.05                                  # the first pick gains 5% a day
    closed = np.ones((40, 30), bool)
    closed[0, :] = False                                            # and is locked all along
    for start in (0, 3):
        closed[0, start] = False
    locked, _n, _m = account(data, free(data, can_buy=closed), item, COSTS)
    opened, _n, _m = account(data, free(data), item, COSTS)
    assert locked[1:].sum() < 1e-9 < opened[1:].sum()
    closed[0, 4:] = True                                            # opens on the fifth session: the next money buys it
    money = free(data).flows
    money[6] = 20_000.0
    later, _n, _m = account(data, free(data, can_buy=closed, flows=money), item, COSTS)
    assert later[5] < 1e-9 < later[7]


def test_a_stock_locked_at_limit_down_stays_until_it_can_be_sold():
    data, item = one()
    data.next_returns[0, 7:] = -0.05
    shut = np.ones((40, 30), bool)
    shut[0, 7:20] = False                                           # the next weekly decision is session 7
    data.percentiles[:, :, 0, 5:] = np.nan                          # no longer ranked: to be sold at that decision
    free_to, _n, _m = account(data, free(data), item, COSTS)
    stuck, _n, _m = account(data, free(data, can_sell=shut), item, COSTS)
    assert abs(free_to[10]) < 1e-9 and stuck[10] < -1e-3 and abs(stuck[21]) < 1e-9


def test_an_order_takes_a_thousandth_of_the_turnover_and_the_rest_the_next_day():
    data, item = one()
    thin = free(data, turnover=np.full((40, 30), 6e6, np.float32))          # 6,000 a day for a target of 15,000
    data.next_returns[:, :] = 0.01
    returns, _n, _m = account(data, thin, item, COSTS)
    assert returns[0] < returns[1] < returns[2] and returns[3] == pytest.approx(0.01, abs=1e-3)


def test_winners_run_and_new_money_goes_to_the_smallest():
    data, item = one()
    data.next_returns[0, :] = 0.10
    flat = free(data)
    _r, _n, money = account(data, flat, item, COSTS)
    cost_in = 1 - 300_000 / 300_000 / (1 + COSTS.fee_rate * COSTS.fee_discount + COSTS.slippage_bps / 10_000)
    grown = 15_000 * (1 - cost_in) * 1.10 ** 29 + 19 * 15_000 * (1 - cost_in)
    assert money == pytest.approx(grown, rel=5e-3)                  # nothing put back to a twentieth


def test_arrays_written_before_have_no_market(tmp_path):
    assert load_market(tmp_path) is None
    data = arrays()
    made = market(data)
    np.savez_compressed(tmp_path / "market.npz", **vars(made))
    assert np.array_equal(load_market(tmp_path).can_buy, made.can_buy)


def test_the_gate_is_read_from_the_daily_returns():
    from quant_platform.research.scan_traded import grown, owner_gate

    days, day = [], date(2015, 6, 1)
    while day <= date(2026, 10, 31):
        days += [day] if day.weekday() < 5 else []
        day += timedelta(days=1)
    size = len(days) - 1
    bench = np.full(len(days), 0.0005)
    steady, behind = np.full(size, 0.0008), np.full(size, 0.0003)
    lucky = np.full(size, 0.0004)                                              # one good month carries the whole money
    at = next(number for number, when in enumerate(days) if when >= date(2021, 1, 4))
    lucky[at:at + 20] = 0.03
    fell = steady.copy()
    fell[500:506] = -0.02                                                      # a fall before 2020-10 counts too
    crashed = steady.copy()
    crashed[500:512] = -0.03
    found = owner_gate(np.array([steady, behind, lucky, fell, crashed]), bench, days)
    assert found["passes"].tolist() == [True, False, False, True, False]
    assert found["calm"].tolist() == [True, False, False, False, False]
    assert found["ratio"][2] > 1 and found["three"][2] < 0.6
    money = grown(np.zeros((1, size)), 0, 25, days)
    assert money[0] == pytest.approx(300_000 + 2 * 10_000)                     # 6/5 and 7/6


def test_a_month_that_has_only_begun_is_no_window():
    from quant_platform.research.scan_traded import _months

    days, day = [], date(2025, 1, 1)
    while day <= date(2026, 11, 2):                                            # the arrays hold one session more
        days += [day] if day.weekday() < 5 else []
        day += timedelta(days=1)
    spans = _months(days, 12, date(2025, 1, 1))
    assert [(days[first], days[last]) for first, last in spans][0] == (date(2025, 1, 1), date(2025, 12, 31))
    assert len(spans) == 11 and days[spans[-1][1]] == date(2026, 10, 30)
    assert len(_months(days[:-1], 12, date(2025, 1, 1))) == 11
