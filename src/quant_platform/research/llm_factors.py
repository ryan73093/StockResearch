"""2026-12-13 (使用者 12/11：業界還有沒有什麼新的技術; docs/research/results.md「語言模型產生的因子」): factor formulas a
language model wrote, the way RD-Agent and AlphaAgent mine factors - a hypothesis in one sentence and a short formula
over the data the platform already holds (closes, opens, money traded, the institutions' net buying, margin balances,
foreign holdings, industries, the index). The model that wrote them (this project's assistant) has read the market's
history up to its training cutoff, so a backtest of these formulas is not evidence (D-049, D-066): they are screened
like any new factor and judged on the forward days after they were written only.

Rules for writing them, fixed before any was measured: windows only from 20, 60, 120, 250 sessions; no fitted
weights (a combination adds percentile ranks); every value from data known at the session's close (the institutions'
tables from the session before, as ``ChipStore._flow``).
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd

WRITTEN = "2026-12-13"
LLM_FACTORS = {
    "llm_intraday_20": "語言模型提的：近月盤中漲得多（20 日 ln(收盤÷開盤) 加總；法人多在盤中買，盤中的漲會延續）",
    "llm_overnight_rev_20": "語言模型提的：近月隔夜跳空少（20 日 ln(開盤÷前一天收盤) 加總取負；隔夜追價的跳空之後回吐）",
    "llm_inst_agree_20": "語言模型提的：外資投信同買（20 日裡兩者同一天都買超的天數，減同一天都賣超的天數）",
    "llm_inst_dip_buy_20": "語言模型提的：下跌日法人承接（20 日裡收跌那幾天外資加投信的買超股數÷20 日成交股數）",
    "llm_quiet_accum_60": "語言模型提的：安靜吸籌（60 日外資加投信買超佔發行股數的名次，減 60 日漲跌幅絕對值的名次）",
    "llm_retail_exit_20": "語言模型提的：漲而融資減（20 日漲幅的名次，加融資餘額 20 日減少的名次）",
    "llm_turnover_steady_60": "語言模型提的：成交穩定（60 日每天成交值取對數的標準差，取負；法人長抱的股票成交平穩）",
    "llm_industry_flow_20": "語言模型提的：同業資金移入（20 日成交值佔同產業的比重÷120 日的比重 −1）",
    "llm_foreign_accel_20": "語言模型提的：外資加碼加速（近 20 日外資持股比率的增加，減再前 20 日的增加）",
    "llm_volume_high_250": "語言模型提的：帶量接近一年高點（收盤÷250 日最高的名次，加 20 日÷120 日平均成交值的名次）",
    "llm_down_market_hold_60": "語言模型提的：大盤跌的日子撐得住（60 日裡加權指數收跌的那些天，股票報酬減指數報酬的平均）",
    "llm_gap_hold_20": "語言模型提的：跳空守住（20 日裡開盤比前一天收盤高 1% 以上、收盤又不低於開盤的天數）",
}
GAP = 0.01
CHIP_FACTORS = ("llm_inst_agree_20", "llm_inst_dip_buy_20", "llm_quiet_accum_60", "llm_retail_exit_20",
                "llm_foreign_accel_20")


def _rank(frame: pd.DataFrame) -> pd.DataFrame:
    """Percentile within each session (row) among the stocks that have a value."""
    return frame.rank(axis=1, pct=True)


def _rank_sum(first: pd.DataFrame, second: pd.DataFrame) -> pd.DataFrame:
    """The two percentiles added, each ranked among the stocks that have BOTH values that session (a stock with a
    margin balance but no listed price yet - one moving from the TPEx later - must not move the others' places)."""
    both = first.notna() & second.notna()
    return _rank(first.where(both)) + _rank(second.where(both))


def compute(fp, factor: str) -> np.ndarray:
    """sessions × symbols for one of LLM_FACTORS on a ``daily.FactorPanel``."""
    p = fp._prices                                                     # sessions × symbols, dividend-adjusted, filled
    count = (len(fp.sessions), len(fp.symbols))
    returns = p.pct_change(fill_method=None)
    traded = pd.DataFrame(fp.panel.turnover.T, index=p.index)          # NT$ traded each session
    if factor in ("llm_intraday_20", "llm_overnight_rev_20", "llm_gap_hold_20"):
        with np.errstate(divide="ignore", invalid="ignore"):
            opened = pd.DataFrame((fp.panel.open * (fp.panel.adjusted / fp.panel.close)).T, index=p.index)
            closed = pd.DataFrame(fp.panel.adjusted.T, index=p.index)
            previous = p.shift(1)
            if factor == "llm_intraday_20":
                return np.log(closed / opened).rolling(20, min_periods=15).sum().to_numpy()
            if factor == "llm_overnight_rev_20":
                return (-np.log(opened / previous)).rolling(20, min_periods=15).sum().to_numpy()
            held = ((opened / previous - 1 >= GAP) & (closed >= opened)).astype(float).where(opened.notna())
            return held.rolling(20, min_periods=15).sum().to_numpy()
    if factor == "llm_turnover_steady_60":
        logs = np.log(traded.where(traded > 0))
        return (-logs.rolling(60, min_periods=40).std()).to_numpy()
    if factor == "llm_industry_flow_20":
        recent, longer = traded.rolling(20, min_periods=15).mean(), traded.rolling(120, min_periods=80).mean()
        groups: dict[str, list[int]] = defaultdict(list)
        for column, symbol in enumerate(fp.symbols):
            groups[fp.industry(symbol)].append(column)
        groups.pop("未分類", None)
        out = np.full(count, np.nan)
        for columns in groups.values():
            if len(columns) < 3:
                continue
            near, far = recent.iloc[:, columns], longer.iloc[:, columns]
            with np.errstate(divide="ignore", invalid="ignore"):
                share = near.div(near.sum(axis=1), axis=0) / far.div(far.sum(axis=1), axis=0)
            out[:, columns] = (share - 1).to_numpy()
        return out
    if factor == "llm_volume_high_250":
        near_high = p / p.rolling(250, min_periods=200).max()
        surge = traded.rolling(20, min_periods=15).mean() / traded.rolling(120, min_periods=80).mean()
        return _rank_sum(near_high, surge.where(np.isfinite(surge))).to_numpy()
    if factor == "llm_down_market_hold_60":
        if fp.market is None:
            return np.full(count, np.nan)
        market = pd.Series(np.asarray(fp.market, dtype=float), index=p.index).pct_change(fill_method=None)
        excess = returns.sub(market, axis=0)
        excess = excess.where(np.broadcast_to((market < 0).to_numpy()[:, None], excess.shape))
        return excess.rolling(60, min_periods=15).mean().to_numpy()      # at least 15 down days of the 60
    if factor not in CHIP_FACTORS:
        raise ValueError(factor)
    if fp.chips is None or not fp.chips.available():
        return np.full(count, np.nan)
    chips = fp.chips
    if factor == "llm_foreign_accel_20":
        level = chips._daily("TaiwanStockShareholding", "ForeignInvestmentSharesRatio").to_numpy(dtype=float)
        level = pd.DataFrame(level, index=p.index)
        return ((level - level.shift(20)) - (level.shift(20) - level.shift(40))).to_numpy()
    if factor == "llm_retail_exit_20":
        balance = chips._daily("TaiwanStockMarginPurchaseShortSale", "MarginPurchaseTodayBalance").to_numpy(dtype=float)
        balance = pd.DataFrame(balance, index=p.index)
        growth = balance / balance.shift(20).where(balance.shift(20) > 0) - 1
        return _rank_sum(p / p.shift(20) - 1, -growth).to_numpy()
    foreign = pd.DataFrame(chips._flow("foreign_net", 1).to_numpy(dtype=float), index=p.index)   # the session before's
    trust = pd.DataFrame(chips._flow("trust_net", 1).to_numpy(dtype=float), index=p.index)
    if factor == "llm_inst_agree_20":
        both = ((foreign > 0) & (trust > 0)).astype(float) - ((foreign < 0) & (trust < 0)).astype(float)
        return both.where(foreign.notna() & trust.notna()).rolling(20, min_periods=20).sum().to_numpy()
    if factor == "llm_inst_dip_buy_20":
        with np.errstate(divide="ignore", invalid="ignore"):
            shares = traded / pd.DataFrame(fp.panel.close.T, index=p.index)            # shares traded each session
        fell = (returns.shift(1) < 0).astype(float).where(returns.shift(1).notna())   # the same session as the flows
        bought = ((foreign + trust) * fell).rolling(20, min_periods=20).sum()
        volume = shares.shift(1).rolling(20, min_periods=15).sum()
        return (bought / volume.where(volume > 0)).to_numpy()
    # llm_quiet_accum_60
    issued = chips._daily("TaiwanStockShareholding", "NumberOfSharesIssued").to_numpy(dtype=float)
    issued = pd.DataFrame(issued, index=p.index)
    flow = (foreign + trust).rolling(60, min_periods=60).sum() / issued.where(issued > 0)
    moved = (p / p.shift(60) - 1).abs()
    return (_rank_sum(flow, -moved) - 1).to_numpy()            # the flow's place minus the move's place
