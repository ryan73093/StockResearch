"""2026-12-11 (docs/research/results.md「快篩的帳戶照引擎的成交走」, written before the run): the searches' first-stage
account traded as the engine trades.

``scan.account`` and ``scan_gpu.accounts`` put every holding back to its target weight at every close for nothing, buy
stocks locked at limit-up, sell ones locked at limit-down and fill any size. The 20 finalists of 2026-12-11 all beat
0050 by 6 to 23 points a year there; in the engine three lost to it. Here the account is the owner's: the starting money
and the monthly contribution; picks and holds as before; nothing trades at a locked close (tried again the next session);
an order takes at most ``daily.SAME_DAY_PARTICIPATION`` of the stock's turnover that session, the rest the next session;
a holding is never trimmed, only topped up with idle cash on decision and contribution days; no order under the minimum.

Left out, as the search's quick account always did: whole shares, the minimum fee, the dividends' waiting days and the
health premium on them. ``account`` is the plain one-candidate version, ``Accounts`` the same on the GPU."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

FILE = "market.npz"
MINIMUM_TRADE = 1_000.0          # DailyRule.min_trade
PLACES = 40                      # more than the picks plus what could not be sold
LATER_FIRST = 1e-12              # equal gaps: the engine buys the later symbol first (sorted(..., reverse=True))


@dataclass
class Market:
    can_buy: np.ndarray          # symbol × session: traded that day and not closed at limit-up
    can_sell: np.ndarray         # symbol × session: traded that day and not closed at limit-down
    turnover: np.ndarray         # symbol × session: the session's traded value (inf where none is recorded: no limit)
    flows: np.ndarray            # session: the money put in that day


def write_market(data, fp, days: list[date], folder: Path) -> Market:
    """The arrays' sessions as the engine's market (``FactorPanel.market_locks``), saved beside the arrays."""
    from quant_platform.research.stock_rules import SeedPlan

    columns = [fp.index[day] for day in days]
    traded, up, down = (matrix[:, columns] for matrix in fp.market_locks())
    turnover = np.full(traded.shape, np.inf, dtype=np.float32)
    for row, symbol in enumerate(fp.symbols):
        known = data.traded_value.get(symbol, {})
        for column, day in enumerate(days):
            if known.get(day):
                turnover[row, column] = known[day]
    flows = dict(SeedPlan().schedule(days, days[0], days[-1]))
    market = Market(traded & ~up, traded & ~down, turnover, np.array([flows.get(day, 0.0) for day in days]))
    np.savez_compressed(Path(folder) / FILE, **vars(market))
    return market


def load_market(folder: Path) -> Market | None:
    """None beside arrays written before 2026-12-11."""
    path = Path(folder) / FILE
    if not path.is_file():
        return None
    with np.load(path) as found:
        return Market(**{name: found[name] for name in ("can_buy", "can_sell", "turnover", "flows")})


def _settings(candidate: dict) -> tuple[bool, int]:
    from quant_platform.research.scan import MIN_HOLD

    return candidate.get("hold") == "trend", 0 if candidate.get("hold") == "free" else MIN_HOLD


def account(arrays, market: Market, candidate: dict, costs, checks: np.ndarray | None = None, share: float = 1.0
            ) -> tuple[np.ndarray, int, float]:
    """(daily returns after costs, buys of a new stock, the money at the end) of one candidate; ``checks``: the sessions
    it decides on (its own calendar); ``share``: the part of the owner's money in the account (a fifth for one of five)."""
    from quant_platform.research.daily import SAME_DAY_PARTICIPATION
    from quant_platform.research.scan import INDUSTRY_SHARE, KEEP, TOP, score_of, weights_of
    from quant_platform.research.scan_gpu import _costs

    score, by_weight = score_of(arrays, candidate), weights_of(arrays, candidate["weighting"])
    if checks is None:
        checks = arrays.weekly_days if candidate["check"] == "weekly" else np.ones(len(arrays.days), dtype=bool)
    trend, minimum = _settings(candidate)
    cost_in, cost_out = _costs(costs)
    limit = max(1, int(INDUSTRY_SHARE * TOP))
    pick: set[int] = set()
    stuck: set[int] = set()
    short: set[int] = set()
    bought: dict[int, int] = {}
    value: dict[int, float] = {}
    target: dict[int, float] = {}
    cash, pending, again, entries = 0.0, 0, False, 0
    returns = np.zeros(score.shape[1] - 1)
    for t in range(len(returns)):
        flow = float(market.flows[t]) * share
        cash += flow
        decide, changed = bool(checks[t]), False
        if decide or trend or pending or stuck:
            column = score[:, t]
            valid = np.flatnonzero(~np.isnan(column))
            if arrays.liquidity is None:
                order = valid[np.argsort(-column[valid], kind="stable")].tolist()
            else:
                order = valid[np.lexsort((-arrays.liquidity[valid, t], -column[valid]))].tolist()
            zone, ranked = set(order[: math.ceil(TOP * KEEP)]), set(order)

            def staying(row: int) -> bool:
                if row in zone:
                    return True
                return row in ranked and (bool(arrays.rising[row, t]) if trend else t - bought[row] < minimum)
            kept = {row for row in pick if staying(row) or not (decide or trend or row in stuck)}
            places = TOP - len(kept) if decide else min(pending, max(0, TOP - len(kept)))
            counts = Counter(int(arrays.industry[row]) for row in kept)
            new: list[int] = []
            for row in order:
                if len(new) >= places:
                    break
                if row in kept or counts[int(arrays.industry[row])] >= limit:
                    continue
                counts[int(arrays.industry[row])] += 1
                new.append(row)
            refused = {row for row in new if row not in pick and not market.can_buy[row, t]}
            wanted = (kept | set(new)) - refused
            stuck = {row for row in pick - wanted if not market.can_sell[row, t]}
            wanted |= stuck
            pending = len(refused) + (0 if decide else places - len(new))
            entries += len(wanted - pick)
            bought = {row: bought.get(row, t) if row in pick else t for row in wanted}
            changed = decide or wanted != pick
            pick = wanted
            if changed:
                raw = {row: float(by_weight[row, t]) if by_weight is not None else 1.0 for row in pick}
                target = {row: amount / sum(raw.values()) for row, amount in raw.items()}
        before = cash + sum(value.values())
        cut = False
        for row in [row for row in value if row not in pick and market.can_sell[row, t]]:
            amount = min(value[row], float(market.turnover[row, t]) * SAME_DAY_PARTICIPATION)
            cash += amount * (1 - cost_out)
            value[row] -= amount
            cut = cut or value[row] > 1e-6
            if value[row] <= 1e-6:
                del value[row]
        topup, opening = decide or flow > 0, changed or again or flow > 0
        total = cash + sum(value.values())
        orders = []
        for row in pick:
            gap = total * target.get(row, 0.0) - value.get(row, 0.0)
            if gap > 0 and market.can_buy[row, t] and row not in stuck and (
                    (topup or row in short) if row in value else opening):
                orders.append((gap * (1 + row * LATER_FIRST), gap, row))
        short = set()
        for _key, gap, row in sorted(orders, reverse=True):
            if min(gap, cash) < MINIMUM_TRADE:
                continue
            room = float(market.turnover[row, t]) * SAME_DAY_PARTICIPATION * (1 + cost_in)
            spend = min(gap, cash, room)
            if room < min(gap, cash):
                short.add(row)
            cash -= spend
            value[row] = value.get(row, 0.0) + spend / (1 + cost_in)
        again = cut or bool(short) or bool(stuck)
        value = {row: amount * (1 + float(arrays.next_returns[row, t])) for row, amount in value.items()}
        returns[t] = (cash + sum(value.values())) / before - 1
    return returns, entries, cash + sum(value.values()) + float(market.flows[len(returns)]) * share


class Accounts:
    """``account`` for thousands of candidates at once on the GPU (``scan_gpu.Device``'s arrays, the stocks that are ever
    ranked in a universe)."""

    def __init__(self, gpu, market: Market) -> None:
        self.gpu, self.market, self._views = gpu, market, {}

    def _view(self, slot: int) -> dict[str, object]:
        """The tensors of one universe's stocks, sliced once."""
        if slot in self._views:
            return self._views[slot]
        gpu = self.gpu
        torch = gpu.torch
        ranked = (~torch.isnan(gpu.percentiles[:, slot])).any(0).any(0)
        rows = ranked.nonzero().squeeze(1)
        place = torch.full((gpu.symbols,), -1, dtype=torch.long, device=gpu.where)
        place[rows] = torch.arange(len(rows), device=gpu.where)
        order = place[gpu.by_turnover]
        chosen = rows.cpu().numpy()

        def moved(values: np.ndarray):
            return torch.from_numpy(np.ascontiguousarray(values[chosen].T)).to(gpu.where)
        self._views[slot] = {
            "percentiles": gpu.percentiles[:, slot][:, :, rows], "next_returns": gpu.next_returns[:, rows].double(),
            "calm": gpu.calm[:, rows].double(), "industry": gpu.industry[rows], "row": rows,
            "beta_calm": gpu.beta_calm[:, rows].double() if gpu.beta_calm is not None else None,
            "rising": gpu.rising[:, rows] if gpu.rising is not None else None,
            "by_turnover": order[order >= 0].reshape(gpu.sessions, len(rows)),
            "can_buy": moved(self.market.can_buy), "can_sell": moved(self.market.can_sell),
            "turnover": moved(self.market.turnover.astype(np.float64)), "symbols": len(rows)}
        return self._views[slot]

    def __call__(self, items: list[dict], costs, checks: np.ndarray | None = None, share: float = 1.0
                 ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(candidate × session returns, entries, the money at the end) for candidates that share the universe, the
        decision days, the weighting and the hold."""
        from quant_platform.research.daily import SAME_DAY_PARTICIPATION
        from quant_platform.research.scan import INDUSTRY_SHARE, KEEP, TOP
        from quant_platform.research.scan_gpu import HEAD, _costs

        gpu, first = self.gpu, items[0]
        torch, where = gpu.torch, gpu.where
        view = self._view(0 if first["universe"] == "all" else 1)
        if checks is None:
            checks = gpu.arrays.weekly_days if first["check"] == "weekly" else np.ones(gpu.sessions, dtype=bool)
        by_weight = {"inverse_vol": view["calm"], "inverse_beta": view["beta_calm"]}.get(first["weighting"])
        if first["weighting"] not in ("equal", "inverse_vol", "inverse_beta"):
            raise ValueError(f"快篩的帳戶不走這種配置：{first['weighting']}")
        if by_weight is None and first["weighting"] != "equal":
            raise ValueError("這次掃描的陣列沒有連動資料（2026-11-20 以前寫的），不能評估依連動配置")
        trend, minimum = _settings(first)
        cost_in, cost_out = _costs(costs)
        names, count, symbols = gpu.arrays.names, len(items), view["symbols"]
        width = max(len(item["factors"]) for item in items)
        signal = torch.full((count, width), -1, dtype=torch.long, device=where)
        for row, item in enumerate(items):
            signal[row, : len(item["factors"])] = torch.tensor([names.index(name) for name in item["factors"]])
        limit, keep_places = max(1, int(INDUSTRY_SHARE * TOP)), min(symbols, math.ceil(TOP * KEEP))
        industry, later = view["industry"], 1 + view["row"].double() * LATER_FIRST

        def grid(kind):
            return torch.zeros((count, symbols), dtype=kind, device=where)
        pick, stuck, short = grid(torch.bool), grid(torch.bool), grid(torch.bool)
        value, target = grid(torch.float64), grid(torch.float64)
        bought = torch.full((count, symbols), -1, dtype=torch.int32, device=where)
        cash = torch.zeros(count, dtype=torch.float64, device=where)
        pending = torch.zeros(count, dtype=torch.long, device=where)
        entries = torch.zeros(count, dtype=torch.long, device=where)
        again = torch.zeros(count, dtype=torch.bool, device=where)
        returns = torch.zeros((count, gpu.sessions - 1), dtype=torch.float64, device=where)

        def fill(order, valid, kept, counts, cutoff):
            group = industry[order]
            fresh = valid.gather(1, order) & ~kept.gather(1, order)
            hot = torch.nn.functional.one_hot(group, gpu.industries).to(torch.int16) * fresh[..., None]
            ahead = hot.cumsum(1, dtype=torch.int16).gather(2, group[..., None]).squeeze(2) - fresh.short()
            taken = fresh & (ahead < limit - counts.gather(1, group))
            return fresh, taken & (taken.long().cumsum(1) <= cutoff)

        def choose(t: int, rows, decide: bool) -> None:
            """The picks of the candidates ``rows`` at session ``t``: on a decision day, or between two the trend
            holdings let go, the refused sells and the places a refused buy left open."""
            today = view["percentiles"][t]
            which = signal[rows]
            score = today[which[:, 0]]
            for column in range(1, width):
                used = which[:, column] >= 0
                score = torch.where(used[:, None], score + today[which[:, column].clamp(min=0)], score)
            valid, base = ~torch.isnan(score), view["by_turnover"][t]
            key = torch.where(valid, -score, torch.inf)[:, base]
            order = base[torch.sort(key, dim=1, stable=True).indices]
            held, caught, since = pick[rows], stuck[rows], bought[rows]
            zone = valid & torch.zeros_like(held).scatter_(1, order[:, :keep_places], True)
            staying = zone | (valid & (view["rising"][t][None, :] if trend else (t - since < minimum) & (since >= 0)))
            kept = held & staying if decide or trend else held & (~caught | staying)
            places = (TOP - kept.sum(1)).clamp(min=0)
            if not decide:
                places = torch.minimum(pending[rows], places)
            counts = torch.zeros((len(kept), gpu.industries), dtype=torch.long, device=where)
            counts.scatter_add_(1, industry.expand(len(kept), -1), kept.long())
            head, cutoff = order[:, :HEAD], places[:, None]
            fresh, taken = fill(head, valid, kept, counts, cutoff)
            new = torch.zeros_like(held).scatter_(1, head, taken)
            less = (taken.sum(1) < places) & ((valid & ~kept).sum(1) > fresh.sum(1))
            if bool(less.any()):
                some = less.nonzero().squeeze(1)
                _fresh, whole = fill(order[some], valid[some], kept[some], counts[some], cutoff[some])
                new[some] = torch.zeros_like(held[some]).scatter_(1, order[some], whole)
            refused = new & ~held & ~view["can_buy"][t][None, :]
            wanted = (kept | new) & ~refused
            caught = held & ~wanted & ~view["can_sell"][t][None, :]
            wanted = wanted | caught
            moved = (wanted != held).any(1) | decide
            pending[rows] = refused.sum(1) + (0 if decide else places - new.sum(1))
            entries[rows] += (wanted & ~held).sum(1)
            bought[rows] = torch.where(wanted, torch.where(held, since, t), -1).int()
            raw = wanted * by_weight[t][None, :] if by_weight is not None else wanted.double()
            total = raw.sum(1, keepdim=True)
            target[rows] = torch.where(moved[:, None], raw / torch.where(total > 0, total, 1.0), target[rows])
            pick[rows], stuck[rows], changed[rows] = wanted, caught, moved

        everyone = torch.arange(count, device=where)
        for t in range(gpu.sessions - 1):
            flow, decide = float(self.market.flows[t]) * share, bool(checks[t])
            cash += flow
            changed = torch.zeros(count, dtype=torch.bool, device=where)
            if decide or trend:
                choose(t, everyone, decide)
            else:
                waiting = ((pending > 0) | stuck.any(1)).nonzero().squeeze(1)
                if len(waiting):
                    choose(t, waiting, False)
            before = cash + value.sum(1)
            room = view["turnover"][t][None, :] * SAME_DAY_PARTICIPATION
            leaving = (value > 0) & ~pick & view["can_sell"][t][None, :]
            sold = torch.where(leaving, torch.minimum(value, room), 0.0)
            cash += sold.sum(1) * (1 - cost_out)
            value -= sold
            rest = leaving & (value > 1e-6)
            value = torch.where(leaving & ~rest, 0.0, value)
            again = again | changed | (flow > 0)
            total = cash + value.sum(1)
            gap = total[:, None] * target - value
            adding = short if not (decide or flow > 0) else torch.ones_like(short)
            open_to = pick & view["can_buy"][t][None, :] & ~stuck & torch.where(value > 0, adding, again[:, None])
            want = torch.where(open_to & (gap > 0), gap, 0.0)
            places = torch.topk(want * later, min(PLACES, symbols), dim=1).indices
            most = want.gather(1, places)
            capped = torch.minimum(most, room.expand(count, -1).gather(1, places) * (1 + cost_in))
            left = (cash[:, None] - (capped.cumsum(1) - capped)).clamp(min=0)
            asked = torch.minimum(most, left)
            spend = torch.where(asked >= MINIMUM_TRADE, torch.minimum(capped, left), 0.0)
            value.scatter_add_(1, places, spend / (1 + cost_in))
            cash -= spend.sum(1)
            short = torch.zeros_like(short).scatter_(1, places, (asked >= MINIMUM_TRADE) & (spend < asked))
            again = rest.any(1) | short.any(1) | stuck.any(1)
            value *= 1 + view["next_returns"][t][None, :]
            returns[:, t] = (cash + value.sum(1)) / before - 1
        money = cash + value.sum(1) + float(self.market.flows[gpu.sessions - 1]) * share
        return returns.cpu().numpy(), entries.cpu().numpy(), money.cpu().numpy()


def _months(days: list[date], months: int, first: date) -> list[tuple[int, int]]:
    """(first session, last session) of each whole window of ``months`` starting a month from ``first`` on."""
    spans, year, month = [], first.year, first.month
    while True:
        total = year * 12 + month - 1 + months
        start, stop = date(year, month, 1), date(total // 12, total % 12 + 1, 1)
        if (stop - days[-1]).days > 5:                         # the window's last month is not whole
            return spans
        inside = [number for number, day in enumerate(days) if start <= day < stop]
        if inside and (days[inside[0]] - start).days < 15:
            spans.append((inside[0], inside[-1]))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def grown(returns: np.ndarray, first: int, last: int, days: list[date], initial: float = 300_000.0,
          monthly: float = 10_000.0) -> np.ndarray:
    """What the owner's cash flow from session ``first`` to ``last`` ends as, at each row's daily returns
    (``returns[:, t]``: from session t to the next)."""
    value = np.full(len(returns), initial)
    month = None
    for t in range(first, last + 1):
        if days[t].day >= 5 and (days[t].year, days[t].month) != month:
            value, month = value + monthly, (days[t].year, days[t].month)
        if t < last:
            value = value * (1 + returns[:, t])
    return value


def owner_gate(returns: np.ndarray, bench: np.ndarray, days: list[date]) -> dict[str, np.ndarray]:
    """The platform's gate (``daily.gate``) read from each row's daily returns: the money from 2020-10 over 0050's, the
    share won of the 3-year and 1-year windows from then, the drawdown of the whole period beside 0050's; ``passes``
    (the deeper drawdown of 高風險 allowed) and ``calm`` (within five points)."""
    from quant_platform.research.daily import REGIME_START, REGIME_WINDOWS, RISKY_DRAWDOWN

    returns = np.asarray(returns, dtype=np.float64)
    base = np.asarray(bench[: returns.shape[1]], dtype=np.float64)[None, :]
    both = np.concatenate([returns, base])
    start = next(number for number, day in enumerate(days) if day >= REGIME_START)
    end = min(len(days) - 1, returns.shape[1])
    money = grown(both, start, end, days)
    won = {}
    for word, months in (("three", 36), ("one", 12)):
        ahead = []
        for first, last in _months(days, months, REGIME_WINDOWS):
            found = grown(both, first, min(last, end), days)
            ahead.append(found[:-1] > found[-1])
        won[word] = np.mean(ahead, axis=0) if ahead else np.ones(len(returns))
    curve = np.cumprod(1 + both, axis=1)
    fall = (curve / np.maximum.accumulate(np.maximum(curve, 1.0), axis=1) - 1).min(axis=1)
    ratio, gap = money[:-1] / money[-1], fall[:-1] - fall[-1]
    ok = (ratio > 1) & (won["three"] >= 0.6) & (won["one"] >= 0.5)
    return {"ratio": ratio, "three": won["three"], "one": won["one"], "fall": fall[:-1], "gap": gap,
            "passes": ok & (gap >= -RISKY_DRAWDOWN), "calm": ok & (gap >= -0.05)}
