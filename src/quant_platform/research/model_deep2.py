"""The deep-learning model, second version (2026-10-17; 使用者：深度學習繼續優化; docs/research_dl_exits_review.md §2.6 D1).

dl-1.0.0 ranked the whole market a little (IC about 0.075) but its top 20 gained only +0.2% over the median in 20
sessions (gbm-2.0.0 +1.15%). The literature review found five design faults, each fixed here:

1. the label was the return's rank, learned with a squared error — rewarding "the middle in order", not the top. Here
   the label is the next 20 sessions' return above the day's median with the day's 1% tails clipped (as gbm-1.1.0),
   and two registered losses aim at the top: dl-2.0.0 a Huber point estimate (δ 5%) plus a ListNet term whose target
   puts most weight on the day's best (softmax of the excess over half the day's spread); dl-2.1.0 whether the stock
   ends in the day's top tenth (weighted cross-entropy, positives × 9);
2. the epoch was chosen by the held-out IC — here by the held-out top 20's gain over the median, the use it is for;
3. every input was a rank among the day's stocks, losing size and the market's level — here each sequence input is
   the day's z-score among the eligible stocks, clipped at ±5: the day's return above the median, the open-to-close
   move, the overnight gap, the close against its 20-, 60- and 200-session averages, turnover against its own
   60-session average, and five chip flows (foreign, trust and dealer buying, margin growth, lent-and-sold stock —
   the panel's, a session late as every chip factor). The network reads 60 sessions of them; the day's snapshot of
   every rule factor but monthly revenue (gbm-2.2.0's features, as ranks) and the market's state (TAIEX against its
   200-session average, its 20-session return, the day's share of rising stocks) join the GRU's output in the head;
4. weekly samples only — here every session is a sample (about five times as many);
5. three seeds — here ten, each seed's scores turned into ranks and averaged (the top of the list moves most with the
   seed).

Network: GRU (64 units, one layer) → with the snapshot and the market → MLP (64, 32; dropout 0.1).

Walk-forward as every model: year Y's networks learn only sessions whose 20-session label ended before Y's first
session; the last fifth of those sessions is held out, the 20 sessions before it left out of the training (purge);
the epoch is chosen on the held-out top-20 gain (at most 20 epochs, stopping after 4 without a better one).

Registered gate (written before the results, research_method §7): over 2016–2020 the average yearly top-20 gain
(weekly samples, the same ``model._top20`` as every model) at least gbm-2.2.0's, and at least four of the five
years at +0.6% or more (one round trip's cost). The development years are trained first; the other years only when
the gate is passed. Only then do rules use it (``daily.deep2_batch``).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from quant_platform.research import files  # 2026-10-29: files written whole while read

LOSSES = {"dl-2.0.0": "listnet", "dl-2.1.0": "top10", "dl-3.0.0": "top10", "dl-2.2.0": "top10", "dl-2.4.0": "top10",
          "dl-2.5.0": "top10", "dl-2.6.0": "top10", "dl-2.7.0": "top10"}
# 2026-10-20 (使用者：技術分析機器人有沒有在優化？): the technical robot's third version — dl-2.1.0 seeing prices and
# volumes only: the sequence without the chip columns and the snapshot of the robot's 20 technical factors
# (tech_rl.TECH_FEATURES) instead of model G's; judged against the technical ensemble gbm-2.1.0 (PLAIN_AGAINST)
TECHNICAL = {"dl-2.5.0"}
# 2026-10-20 (使用者：持續優化每一個策略): dl-2.1.0 refitted every month instead of every year — each month's ten networks
# learn from every label that ended before the month's first session and score that month (the forward accounts'
# models are retrained monthly too); judged against dl-2.1.0 itself
MONTHLY = {"dl-2.6.0"}
PLAIN_AGAINST = {"dl-2.5.0": "gbm-2.1.0", "dl-2.6.0": "dl-2.1.0", "dl-2.7.0": "dl-2.1.0"}
# 2026-10-22 (集保因子第五版; research_method §7): dl-2.1.0 whose snapshot is model I's features (gbm-2.5.0: model G's
# and the holder brackets) instead of model G's; judged against dl-2.1.0 itself (PLAIN_AGAINST)
SNAPSHOT_OF = {"dl-2.7.0": "gbm-2.5.0"}
# 2026-10-20 (使用者：持續優化每一個策略; the factor correlations: dl-2.1.0 ran −0.70 with low volatility): dl-2.1.0 learning
# the day's top tenth of the excess return divided by the stock's own 60-session volatility (known on the day) — a
# volatile stock no longer reaches the top tenth for being volatile; still judged (held-out choice, gate) on the excess
RISK_ADJUSTED = {"dl-2.4.0"}
# 2026-10-18 (roadmap S9-W15): dl-2.2.0 is dl-2.1.0 learning from every listed and TPEx stock that trades normally
# (WIDE_*), its features normalised among them; the epochs are still chosen, and the years judged, on the rules'
# eligible listed stocks only — as dl-2.1.0. Trained on the "all" panel (MODELS[...]["universe"]).
WIDE = {"dl-2.2.0"}
WIDE_PRICE, WIDE_TURNOVER, WIDE_AGE = 1.0, 1_000_000, 120
# 2026-10-17 (docs/research_dl_exits_review.md D3): dl-3.0.0 is dl-2.1.0 with the day's stocks looking at each other
# (four-head self-attention across the day's eligible stocks) and the market's state gating the sequence inputs
# (MASTER-style); its gate is against dl-2.1.0 (D3_AGAINST)
ARCHITECTURES = {"dl-3.0.0": "attention"}
HEADS = 4
WIDTH = 64
D3_AGAINST = "dl-2.1.0"                 # dl-3.0.0's and dl-2.2.0's yardstick (AGAINST_OF)
AGAINST_OF = {"dl-3.0.0": D3_AGAINST, "dl-2.2.0": D3_AGAINST}
D3_MARGIN = 0.002
D3_COUNT = 4
CHIPS = ("foreign_buy_20", "trust_buy_20", "dealer_buy_20", "margin_growth_20", "low_sbl_short")
SEQUENCE = ("excess_return", "intraday", "overnight", "ma_20", "ma_60", "ma_200", "turnover_60", *CHIPS)
MARKET = ("taiex_trend_200", "taiex_return_20", "rising_share")
SNAPSHOT_VERSION = "gbm-2.2.0"        # the snapshot: its features (every rule factor but monthly revenue)
AGAINST = "gbm-2.2.0"                 # the gate's yardstick
LENGTH = 60
HIDDEN = 64
HEAD = (64, 32)
DROPOUT = 0.1
EPOCHS = 20
PATIENCE = 4
SEEDS = tuple(range(10))
HELD_OUT = 0.2
DAYS_PER_BATCH = 8
LEARNING_RATE = 1e-3
WEIGHT_DECAY = 1e-5
HUBER = 0.05
TEMPERATURE = 0.5                     # the ListNet target: softmax(excess ÷ (0.5 × the day's spread))
TOP_SHARE = 0.1
CLIP = 5.0
GATE_YEARS = (2016, 2017, 2018, 2019, 2020)
# 2026-10-28 (使用者 10/26-27：2015～2020 不當門檻、短歷史加重，同類的地方直接照做; research_method §7「技術分析機器人
# 第四版」「深度學習舊版本用 2021～2025 重判」): every version the 2016-2020 gate stopped, again as a new version with
# all of the old one's settings (REGATED: new -> old), gated on 2021-2025 instead — trained first, the rest only past it
REGATED = {"dl-2.5.1": "dl-2.5.0", "dl-2.0.1": "dl-2.0.0", "dl-2.2.1": "dl-2.2.0", "dl-2.4.1": "dl-2.4.0",
           "dl-2.7.1": "dl-2.7.0", "dl-3.0.1": "dl-3.0.0"}
RECENT_GATED = set(REGATED)
RECENT_GATE_YEARS = (2021, 2022, 2023, 2024, 2025)
for _new, _old in REGATED.items():
    LOSSES[_new] = LOSSES[_old]
    for _group in (TECHNICAL, MONTHLY, RISK_ADJUSTED, WIDE):
        if _old in _group:
            _group.add(_new)
    for _table in (PLAIN_AGAINST, SNAPSHOT_OF, ARCHITECTURES, AGAINST_OF):
        if _old in _table:
            _table[_new] = _table[_old]


# 2026-10-28 (research_method §7「RL 第九版：直接強化學習」, written before the run): dl-4.0.0 is dl-2.1.0 learning the
# portfolio itself instead of a ranking — Moody & Saffell (2001) direct reinforcement (the trading objective after costs
# is the training signal), Zhang, Zohren & Roberts (2020) on portfolios, AlphaStock (Wang et al. 2019) on a
# cross-section: each day's weights are the softmax of the scores over the day's stocks; the loss is minus their
# 20-session excess over DIRECT_WEEKS, less DIRECT_COST for each unit of turnover against the same stocks' weights a week
# (model.STEP sessions) later, plus a penalty once the weights hold fewer than DIRECT_SPREAD stocks' worth (1 / Σw²).
# The epoch kept is the best held-out top 20 after the same cost; its gate (2021-2025) is against dl-2.1.0 after cost.
DIRECT_COST = 0.005                     # a full swap of the list, sold and bought (RL 第四、五版 the same)
DIRECT_WEEKS = 4                        # the label's 20 sessions are four weekly decisions
DIRECT_SPREAD = 20                      # the weights hold at least 20 stocks' worth (the rules hold 10 to 20)
DIRECT_AGAINST = "dl-2.1.0"
DIRECT_BETTER = 3                       # years of five better than dl-2.1.0 after cost
LOSSES["dl-4.0.0"] = "direct"
RECENT_GATED.add("dl-4.0.0")

# 2026-10-29 (research_method §7「技術分析機器人第七版」第二步, written before the run): dl-2.5.2 is the technical robot
# (dl-2.5.1) learning what dl-2.1.0 does not already say — each day's excess less its cross-sectional fit on dl-2.1.0's
# score rank (the residual: Friedman 2001's boosting, Numerai's neutralised targets), the top tenth of that as the label,
# the epoch chosen on it too; dl-2.1.0's score (walk-forward, known on the day) joins the snapshot. The yearly figures
# stay on the plain excess. Its gate (gate_check_residual): the weekly rank correlation with dl-2.1.0 below
# RESIDUAL_CORRELATION and, inside dl-2.1.0's top RESIDUAL_ZONE, its top half over its bottom half by GATE_FLOOR on
# average with GATE_COUNT of the five years above zero.
RESIDUAL_OF = {"dl-2.5.2": "ml_deep2_top"}
RESIDUAL_ZONE = 30
RESIDUAL_CORRELATION = 0.5
LOSSES["dl-2.5.2"] = "top10"
TECHNICAL.add("dl-2.5.2")
RECENT_GATED.add("dl-2.5.2")
PLAIN_AGAINST["dl-2.5.2"] = "dl-2.1.0"


# 2026-11-18 (docs/research/results.md「深度學習：學扣掉大盤連動後的報酬」, written before the run; model Q passed the
# same gate the same day): dl-2.1.0 as it is, the label the 20-session return net of the stock's beta to TAIEX
# (model.label_block "residual"); the epoch is chosen on what it learns, the years are reported on the plain excess, and
# its gate is model.down_gate against dl-2.1.0 (the stretches TAIEX fell), kept in meta["gate"]
# dl-2.8.1 (docs/research/results.md「深度學習：扣掉連動後再除以個股自己的波動」, written before the run): dl-2.8.0 did
# not pass - its top 20 kept dl-2.1.0's beta (1.06 against 1.07; score against beta +0.45): being in the day's top tenth
# of a return is likelier for a volatile stock whatever the market is taken off. The label in units of the stock's own
# volatility net of the market (model.label_block "residual_z"); the same gate
NET_OF_MARKET = {"dl-2.8.0": "dl-2.1.0", "dl-2.8.1": "dl-2.1.0"}
NET_LABELS = {"dl-2.8.1": "residual_z"}
for _new in NET_OF_MARKET:
    LOSSES[_new] = "top10"
RECENT_GATED.update(NET_OF_MARKET)


# 2026-11-26 (使用者：為什麼不再調模型；去建一個超大權重的模型，像 LLM 的那種; docs/research/results.md「深度學習第五版：
# 大型 Transformer」, written before the run): every version so far kept dl-2.1.0's network (a 64-unit GRU and a small
# head, a few tens of thousands of weights) — its size was never tried. dl-2.1.0's inputs, label, loss and walk-forward
# with a Transformer encoder instead (``Large``): each of the 60 sessions a token, the day's snapshot a token before
# them, the market's state added to every token. width × layers × heads; ``days`` a batch and ``seeds`` are what the
# 16 GB card and the days of training allow. Gate: gate_check_d3 against dl-2.1.0 on 2021-2025 (as dl-3.0.1, dl-2.2.1).
LARGE = {"dl-5.0.0": {"width": 256, "layers": 6, "heads": 8, "days": 2, "seeds": 4, "rate": 2e-4},
         "dl-5.1.0": {"width": 384, "layers": 8, "heads": 8, "days": 1, "seeds": 4, "rate": 1e-4}}
LARGE_DECAY = 0.01
LARGE_WARMUP = 300                      # steps over which the learning rate rises to its value
LARGE_CLIP = 1.0                        # the gradient's norm
# 2026-11-27 (docs/research/results.md「深度學習第六版：先預訓練再學選股」, written before the run): dl-5.0.0's network,
# its encoder first taught without labels on every stock of the panel that trades normally (listed and TPEx,
# ``wide_mask``) — ``span``-session stretches of the 60 sessions hidden (about ``mask`` of them) and rebuilt, and the
# next ``ahead`` sessions' average inputs forecast from the first token — on the sessions before the fold's first
# only; then fine-tuned as dl-5.0.0 with the encoder at ``encoder`` × the head's learning rate. A fold's encoder
# continues the fold before it (``more`` epochs over the sessions up to its own first), the earliest starts from
# nothing (``epochs``); kept in pretrain/<year>.pt.
PRETRAINED = {"dl-6.0.0": {"mask": 0.3, "span": 5, "ahead": 5, "epochs": 10, "more": 3, "rows": 1024, "rate": 3e-4}}
LARGE["dl-6.0.0"] = {"width": 256, "layers": 6, "heads": 8, "days": 2, "seeds": 4, "rate": 2e-4, "encoder": 0.25}
# 2026-11-27 (docs/research/results.md「深度學習第五版之二：一輪之內就停」, written before the run): dl-5.0.0's held-out
# curve was highest at its first epoch in 16 of 20 fits and fell from there — the best network is somewhere inside
# the first epoch, where nothing looked. dl-5.0.0 with the held-out days read ``checks`` times an epoch and stopped
# after ``patience`` readings without a better one; nothing else changed.
LARGE["dl-5.2.0"] = {"width": 256, "layers": 6, "heads": 8, "days": 2, "seeds": 4, "rate": 2e-4, "checks": 4,
                     "patience": 6}
PRETRAIN_DIR = "pretrain"
PRETRAIN_HUBER = 1.0
for _new, _size in LARGE.items():
    LOSSES[_new] = "top10"
    ARCHITECTURES[_new] = (f"large:{_size['width']}x{_size['layers']}x{_size['heads']}"
                           + (":pre" if _new in PRETRAINED else ""))
    AGAINST_OF[_new] = D3_AGAINST
RECENT_GATED.update(LARGE)
# 2026-11-28 (docs/research/results.md「深度學習第七版：每檔股票看得到當天整個市場」, written before the run): the four
# large versions all saw one stock's 60 sessions and all lost to dl-2.1.0. dl-7.0.0 is dl-2.1.0 itself — its network,
# inputs, label, loss, batches, seeds, learning rate and stopping, the same starting weights for a seed — plus a
# correction: every stock trading normally that day (listed and TPEx, ``wide_mask``, and the eligible ones) is a token
# (another GRU over its 60 sessions, scaled by the eligible stocks' mean and spread; the snapshot for the eligible
# ones, zero for the rest; a flag for eligible), the day's tokens go through a Transformer of width × layers × heads,
# and the eligible stocks' tokens give a value added to dl-2.1.0's score. That value's layer starts at zero. dl-3.0
# (one 64-wide attention layer among the eligible listed stocks) only tied twice; the context beyond the eligible
# stocks, the depth, and starting from dl-2.1.0 are what was not tried. Gate: gate_check_d3 against dl-2.1.0, 2021-2025.
CROSS = {"dl-7.0.0": {"width": 256, "layers": 4, "heads": 8}}
# 2026-11-28 (「深度學習第七版之二：dl-2.1.0 固定不動，新的一路只學剩下的」, written before the run): dl-7.0.0's
# correction grew to 1.6-1.9 times the own score's spread, mostly the same way, both parts moving together. Here the
# own part is the fold's and seed's trained dl-2.1.0 network (``frozen``), never updated; the held-out days are read
# once before training — the correction is zero, so that reading is dl-2.1.0 — and it counts among the readings the
# best is kept from: a seed whose correction never does better on the held-out days stays dl-2.1.0 as it is.
CROSS["dl-7.1.0"] = {"width": 256, "layers": 4, "heads": 8, "frozen": "dl-2.1.0"}
CROSS_RATE = 2e-4                       # the new part's learning rate (the large versions'); its decay LARGE_DECAY
for _new, _size in CROSS.items():
    LOSSES[_new] = "top10"
    ARCHITECTURES[_new] = (f"cross:{_size['width']}x{_size['layers']}x{_size['heads']}"
                           + (":frozen" if _size.get("frozen") else ""))
    AGAINST_OF[_new] = D3_AGAINST
RECENT_GATED.update(CROSS)


# 2026-11-28 (docs/research/results.md「深度學習：同一個 dl-2.1.0 換種子差多少」, written before the run): how much
# dl-2.1.0 differs from itself was never measured, while versions were stopped for losing a year by 0.14-0.42 points.
# dl-2.1.1 is dl-2.1.0 with the same seeds on today's data and code, dl-2.1.2 with ten other seeds; nothing else
# differs. A measurement: no rules read them (no factor label in daily.py), and all five years are run.
SEEDS_OF = {"dl-2.1.1": tuple(range(10)), "dl-2.1.2": tuple(range(10, 20))}
for _new in SEEDS_OF:
    LOSSES[_new] = LOSSES["dl-2.1.0"]
    AGAINST_OF[_new] = D3_AGAINST
RECENT_GATED.update(SEEDS_OF)

# 2026-12-13 (docs/research/results.md「深度學習的訓練方式：學每天的排序相關、保留期分散在各年」, written before the
# run; QuantBench 2025): dl-2.1.0 with one change each. dl-2.9.0 learns each day's correlation of its scores with the
# label's ranks (the IC) instead of the day's top tenth; dl-2.9.1 chooses its epoch on held-out stretches drawn across
# the years (``scattered``) instead of the last fifth. Retraining more often was dl-2.6.0 (monthly, no better).
LOSSES["dl-2.9.0"] = "ic"
LOSSES["dl-2.9.1"] = LOSSES["dl-2.1.0"]
SCATTERED = {"dl-2.9.1"}
SCATTER_BLOCK = 60                      # sessions in a held-out stretch; a fifth of the stretches, drawn by the year
for _new in ("dl-2.9.0", "dl-2.9.1"):
    AGAINST_OF[_new] = D3_AGAINST
RECENT_GATED.update(("dl-2.9.0", "dl-2.9.1"))
# the training stops once the gate's years not better than its yardstick leave fewer than D3_COUNT to be (使用者
# 11/28: a run its gate has already decided against is stopped at once)
STOP_EARLY = {"dl-2.9.0", "dl-2.9.1"}


def scattered(known: list[int], year: int, block: int = SCATTER_BLOCK,
              share: float = HELD_OUT) -> tuple[list[int], list[int]]:
    """dl-2.9.1: the held-out days, a ``share`` of the stretches of ``block`` sessions drawn by the fold's year (the same
    for every seed), and the training days — every other known day more than HORIZON sessions from a held-out one on
    either side (their labels would overlap)."""
    from quant_platform.research.model import HORIZON

    first = known[0]
    stretches = sorted({(column - first) // block for column in known})
    chosen = set(np.random.default_rng(year).choice(stretches, size=max(1, round(len(stretches) * share)),
                                                    replace=False).tolist())
    held = [column for column in known if (column - first) // block in chosen]
    marks = np.asarray(held)
    train = [column for column in known if (column - first) // block not in chosen
             and int(np.abs(marks - column).min()) > HORIZON]
    return held, train


def hopeless(meta: dict, against: dict, years: tuple[int, ...]) -> list[int]:
    """STOP_EARLY: the gate's years already fitted that are not better than the yardstick's, once so many that fewer
    than D3_COUNT can be better; else []. A year the yardstick lacks is not counted."""
    worse = []
    for year in years:
        if str(year) not in (meta.get("years") or {}):
            continue
        theirs = (((against.get("years") or {}).get(str(year))) or {}).get("top20_gain")
        mine = meta["years"][str(year)].get("top20_gain")
        if theirs is not None and (mine is None or mine <= theirs):
            worse.append(year)
    return worse if len(years) - len(worse) < D3_COUNT else []


def seeds_of(version: str) -> tuple[int, ...]:
    if version in SEEDS_OF:
        return SEEDS_OF[version]
    return tuple(range(LARGE[version]["seeds"])) if version in LARGE else SEEDS


def gate_years(version: str) -> tuple[int, ...]:
    return RECENT_GATE_YEARS if version in RECENT_GATED else GATE_YEARS


def _judge_with(fp, version: str, meta: dict, out: Path) -> dict[str, object]:
    """The version's gate: by the scores kept so far for the ones judged by the stretches TAIEX fell, else ``_judge``."""
    if version in NET_OF_MARKET:
        from quant_platform.research.model import down_gate

        return down_gate(fp, out, out.parent / NET_OF_MARKET[version], gate_years(version))
    return _judge(version, meta, out.parent)
GATE_FLOOR = 0.006
GATE_COUNT = 4


def _zscore(values: np.ndarray, eligible: np.ndarray, shown: np.ndarray | None = None) -> np.ndarray:
    """sessions × symbols: each session's z-score among its eligible stocks, clipped at ±CLIP, 0 where unknown.
    ``shown`` (CROSS): the stocks given a value — by the eligible stocks' mean and spread — instead of the eligible."""
    import warnings

    masked = np.where(eligible, values, np.nan).T
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mean = np.nanmean(masked, axis=1, keepdims=True)
        spread = np.nanstd(masked, axis=1, keepdims=True)
    if shown is not None:
        masked = np.where(shown, values, np.nan).T
    with np.errstate(invalid="ignore", divide="ignore"):
        z = (masked - mean) / np.where(spread > 0, spread, np.nan)
    return np.nan_to_num(np.clip(z, -CLIP, CLIP), nan=0.0)


def _average(prices: np.ndarray, sessions: int) -> np.ndarray:
    return pd.DataFrame(prices.T).rolling(sessions, min_periods=max(5, sessions // 2)).mean().to_numpy().T


def sequence_inputs(fp, eligible: np.ndarray, chips: bool = True, shown: np.ndarray | None = None) -> np.ndarray:
    """session × symbol × SEQUENCE (float16): the day's z-scores (see the module text); without the CHIPS columns
    when ``chips`` is false (TECHNICAL). ``shown`` (CROSS): the stocks given values (``_zscore``)."""
    import warnings

    panel = fp.panel
    prices = panel.filled
    with np.errstate(invalid="ignore", divide="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)                     # a session with no eligible stock
        move = np.full(prices.shape, np.nan)
        move[:, 1:] = prices[:, 1:] / prices[:, :-1] - 1
        median = np.nanmedian(np.where(eligible, move, np.nan), axis=0, keepdims=True)
        unit = panel.adjusted / panel.close                         # the adjustment of the day
        opens = panel.open * unit
        intraday = panel.adjusted / opens - 1
        overnight = np.full(prices.shape, np.nan)
        overnight[:, 1:] = opens[:, 1:] / prices[:, :-1] - 1
        averages = {sessions: np.log(prices / _average(prices, sessions)) for sessions in (20, 60, 200)}
        flow = np.log1p(np.nan_to_num(panel.turnover, nan=0.0))
        turnover = flow - pd.DataFrame(flow.T).rolling(60, min_periods=20).mean().to_numpy().T
    columns = [move - median, intraday, overnight, averages[20], averages[60], averages[200], turnover]
    columns += [fp.matrix(name) for name in CHIPS] if chips else []
    output = np.zeros((len(fp.sessions), len(fp.symbols), len(columns)), dtype=np.float16)
    for index, values in enumerate(columns):
        output[:, :, index] = _zscore(values, eligible, shown).astype(np.float16)
    return output


def snapshot_inputs(fp, eligible: np.ndarray, names: tuple[str, ...], positions=None) -> np.ndarray:
    """session × symbol × names (float16): each factor's rank among the day's eligible stocks, centred (0 unknown).
    ``positions``: only those sessions, the others left 0. 2026-10-29 (S9-W39): a kept model scores only the forward
    days, yet every session since 2013 was ranked (about 13 seconds a build, most of the build); each session is
    ranked on its own, so its row is the same either way."""
    output = np.zeros((len(fp.sessions), len(fp.symbols), len(names)), dtype=np.float16)
    rows = slice(None) if positions is None else np.unique(np.asarray(positions, dtype=int))
    for index, name in enumerate(names):
        ranks = pd.DataFrame(np.where(eligible[:, rows], fp.matrix(name)[:, rows], np.nan).T).rank(
            axis=1, pct=True).to_numpy()
        output[rows, :, index] = np.nan_to_num(ranks - 0.5, nan=0.0).astype(np.float16)
    return output


def market_inputs(fp, eligible: np.ndarray) -> np.ndarray:
    """session × MARKET (float32): TAIEX against its 200-session average, its 20-session return (zero without the
    index), the day's share of rising eligible stocks (centred); scaled to about ±1."""
    prices = fp.panel.filled
    output = np.zeros((len(fp.sessions), len(MARKET)), dtype=np.float32)
    market = getattr(fp, "market", None)
    if market is not None:
        index = pd.Series(np.asarray(market, dtype=float)).ffill()
        output[:, 0] = np.nan_to_num((index / index.rolling(200, min_periods=100).mean() - 1).to_numpy() * 5)
        output[:, 1] = np.nan_to_num((index / index.shift(20) - 1).to_numpy() * 5)
    with np.errstate(invalid="ignore", divide="ignore"):
        rising = np.full(prices.shape, np.nan)
        rising[:, 1:] = (prices[:, 1:] > prices[:, :-1]).astype(float)
        rising = np.where(eligible & np.isfinite(prices), rising, np.nan)
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            output[:, 2] = np.nan_to_num((np.nanmean(rising, axis=0) - 0.5) * 2)
    return output


def _network(sequence: int, snapshot: int, architecture: str = "gru"):
    import torch

    class Network(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.gru = torch.nn.GRU(sequence, HIDDEN, batch_first=True)
            layers, width = [], HIDDEN + snapshot + len(MARKET)
            for size in HEAD:
                layers += [torch.nn.Linear(width, size), torch.nn.ReLU(), torch.nn.Dropout(DROPOUT)]
                width = size
            self.head = torch.nn.Sequential(*layers, torch.nn.Linear(width, 1))

        def forward(self, steps, now, market, groups=None):
            _out, last = self.gru(steps)
            return self.head(torch.cat([last[-1], now, market], dim=1)).squeeze(-1)

    class Attention(torch.nn.Module):
        """D3: the market's state gates the sequence inputs; each stock's encoding then attends to the day's others."""

        def __init__(self) -> None:
            super().__init__()
            self.gate = torch.nn.Sequential(torch.nn.Linear(len(MARKET), sequence), torch.nn.Sigmoid())
            self.gru = torch.nn.GRU(sequence, HIDDEN, batch_first=True)
            self.encode = torch.nn.Sequential(torch.nn.Linear(HIDDEN + snapshot, WIDTH), torch.nn.ReLU())
            self.attention = torch.nn.MultiheadAttention(WIDTH, HEADS, dropout=DROPOUT, batch_first=True)
            self.norm = torch.nn.LayerNorm(WIDTH)
            self.head = torch.nn.Sequential(torch.nn.Linear(WIDTH + len(MARKET), HEAD[1]), torch.nn.ReLU(),
                                            torch.nn.Dropout(DROPOUT), torch.nn.Linear(HEAD[1], 1))

        def forward(self, steps, now, market, groups=None):
            _out, last = self.gru(steps * 2 * self.gate(market)[:, None, :])      # a gate of 0.5 leaves them
            encoded = self.encode(torch.cat([last[-1], now], dim=1))
            mixed = []
            for start, end in groups or [(0, len(encoded))]:                    # one day's stocks at a time
                day = encoded[start:end].unsqueeze(0)
                seen, _weights = self.attention(day, day, day, need_weights=False)
                mixed.append(self.norm(day + seen).squeeze(0))
            return self.head(torch.cat([torch.cat(mixed), market], dim=1)).squeeze(-1)

    class Large(torch.nn.Module):
        """2026-11-26 (LARGE): a Transformer encoder over the snapshot token and the 60 session tokens."""

        def __init__(self, width: int, layers: int, heads: int, pre: bool = False) -> None:
            super().__init__()
            if pre:                      # PRETRAINED: the hidden sessions' token, and the two outputs it learns with
                self.blank = torch.nn.Parameter(torch.zeros(width))
                self.rebuild = torch.nn.Linear(width, sequence)
                self.ahead = torch.nn.Linear(width, sequence)
            self.steps = torch.nn.Linear(sequence, width)
            self.now = torch.nn.Linear(snapshot, width)
            self.state = torch.nn.Linear(len(MARKET), width)
            self.place = torch.nn.Parameter(torch.zeros(LENGTH + 1, width))
            torch.nn.init.normal_(self.place, std=0.02)
            layer = torch.nn.TransformerEncoderLayer(width, heads, 4 * width, DROPOUT, activation="gelu",
                                                     batch_first=True, norm_first=True)
            self.encoder = torch.nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
            self.norm = torch.nn.LayerNorm(width)
            self.head = torch.nn.Sequential(torch.nn.Linear(2 * width + snapshot + len(MARKET), width), torch.nn.GELU(),
                                            torch.nn.Dropout(DROPOUT), torch.nn.Linear(width, 1))

        def encode(self, steps, now, market, hidden=None):
            """rows × (1 + LENGTH) × width; ``hidden`` (rows × LENGTH, bool): those sessions replaced by the blank."""
            half = steps.is_cuda                                   # half precision on the card (bfloat16: no scaler)
            with torch.autocast("cuda" if half else "cpu", dtype=torch.bfloat16, enabled=half):
                days = self.steps(steps)
                if hidden is not None:
                    days = torch.where(hidden[:, :, None], self.blank.to(days.dtype)[None, None, :], days)
                tokens = torch.cat([self.now(now)[:, None, :], days], dim=1)
                tokens = tokens + self.place[None, :, :] + self.state(market)[:, None, :]
                return self.norm(self.encoder(tokens))

        def forward(self, steps, now, market, groups=None):
            seen = self.encode(steps, now, market)
            found = torch.cat([seen[:, 0], seen[:, 1:].mean(dim=1)], dim=1)
            return self.head(torch.cat([found.float(), now, market], dim=1)).squeeze(-1)

        def restore(self, steps, now, market, hidden):
            """PRETRAINED: every session's inputs rebuilt (judged on the hidden ones), and the next sessions' forecast."""
            seen = self.encode(steps, now, market, hidden).float()
            return self.rebuild(seen[:, 1:]), self.ahead(seen[:, 0])

    class Cross(torch.nn.Module):
        """2026-11-28 (CROSS): dl-2.1.0's network (``gru``, ``head``: made first, so a seed starts them as dl-2.1.0's)
        and a correction from a Transformer over the day's tokens — every stock shown that day."""

        def __init__(self, width: int, layers: int, heads: int) -> None:
            super().__init__()
            self.gru = torch.nn.GRU(sequence, HIDDEN, batch_first=True)
            parts, size = [], HIDDEN + snapshot + len(MARKET)
            for units in HEAD:
                parts += [torch.nn.Linear(size, units), torch.nn.ReLU(), torch.nn.Dropout(DROPOUT)]
                size = units
            self.head = torch.nn.Sequential(*parts, torch.nn.Linear(size, 1))
            self.around = torch.nn.GRU(sequence, HIDDEN, batch_first=True)
            self.lift = torch.nn.Linear(HIDDEN + snapshot + len(MARKET) + 1, width)
            layer = torch.nn.TransformerEncoderLayer(width, heads, 4 * width, DROPOUT, activation="gelu",
                                                     batch_first=True, norm_first=True)
            self.encoder = torch.nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
            self.norm = torch.nn.LayerNorm(width)
            self.adjust = torch.nn.Linear(width, 1)
            torch.nn.init.zeros_(self.adjust.weight)               # it begins as dl-2.1.0
            torch.nn.init.zeros_(self.adjust.bias)
            self.frozen = False                                    # dl-7.1.0: the own part as trained, never updated

        def train(self, mode: bool = True):
            super().train(mode)
            if self.frozen:                                        # no dropout in it: it scores as dl-2.1.0 does
                self.gru.eval()
                self.head.eval()
            return self

        def own(self, steps, now, market):
            with torch.set_grad_enabled(not self.frozen):
                _out, last = self.gru(steps)
                return self.head(torch.cat([last[-1], now, market], dim=1)).squeeze(-1)

        def correction(self, around):
            steps, now, market, flag, days, where = around
            _out, last = self.around(steps)
            tokens = self.lift(torch.cat([last[-1], now, market, flag[:, None]], dim=1))
            half = tokens.is_cuda
            seen = []
            with torch.autocast("cuda" if half else "cpu", dtype=torch.bfloat16, enabled=half):
                for start, end in days:                               # one day's stocks see each other
                    seen.append(self.norm(self.encoder(tokens[start:end].unsqueeze(0))).squeeze(0))
            return self.adjust(torch.cat(seen).float()[where]).squeeze(-1)

        def forward(self, steps, now, market, around=None, groups=None):
            if around is None:
                raise ValueError("the cross network needs the day's other stocks (Inputs(around=...))")
            return self.own(steps, now, market) + self.correction(around)

    if architecture.startswith("cross:"):
        width, layers, heads = (int(part) for part in architecture.split(":")[1].split("x"))
        return Cross(width, layers, heads)
    if architecture.startswith("large:"):
        parts = architecture.split(":")
        width, layers, heads = (int(part) for part in parts[1].split("x"))
        return Large(width, layers, heads, pre=len(parts) > 2)
    return Attention() if architecture == "attention" else Network()


def _runs(sessions: np.ndarray) -> list[tuple[int, int]]:
    """The (start, end) of each run of one session in ``sessions`` (pairs come grouped by day)."""
    if not len(sessions):
        return []
    cuts = np.flatnonzero(np.diff(sessions)) + 1
    from itertools import pairwise

    return list(pairwise([0, *cuts.tolist(), len(sessions)]))


class Inputs:
    """The three input blocks on the device, and the batches of (session, symbol) pairs drawn from them."""

    def __init__(self, fp, eligible: np.ndarray, names: tuple[str, ...], chips: bool = True, positions=None,
                 around: np.ndarray | None = None) -> None:
        """``positions``: the sessions that will be scored (the snapshot of only those, ``snapshot_inputs``).
        ``around`` (CROSS; symbols × sessions): the stocks every day's batch also carries as context — their own
        sequence block (the eligible stocks' block is left as it is), and which of them are eligible."""
        import torch

        from quant_platform.research.gpu import device

        self.on = device()
        self.sequence = torch.from_numpy(sequence_inputs(fp, eligible, chips)).to(self.on)
        self.snapshot = torch.from_numpy(snapshot_inputs(fp, eligible, names, positions)).to(self.on)
        self.market = torch.from_numpy(market_inputs(fp, eligible)).to(self.on)
        self.shown = None
        if around is not None:
            self.shown = around | eligible
            self.context = torch.from_numpy(sequence_inputs(fp, eligible, chips, self.shown)).to(self.on)
            self.flag = torch.from_numpy(np.ascontiguousarray(eligible.T).astype(np.float32)).to(self.on)
            self._members: dict[int, np.ndarray] = {}

    def _block(self, sequence, sessions, symbols):
        import torch

        steps = sessions[:, None] + torch.arange(-LENGTH + 1, 1, device=self.on)[None, :]
        return sequence[steps, symbols[:, None], :].float()

    def batch(self, pairs: np.ndarray):
        import torch

        sessions = torch.as_tensor(pairs[:, 0], device=self.on)
        symbols = torch.as_tensor(pairs[:, 1], device=self.on)
        own = (self._block(self.sequence, sessions, symbols), self.snapshot[sessions, symbols, :].float(),
               self.market[sessions])
        if self.shown is None:
            return own
        every, where, days, at = [], [], [], 0                  # CROSS: each day's shown stocks, in symbol order
        for start, end in _runs(pairs[:, 0]):
            day = int(pairs[start, 0])
            if day not in self._members:
                self._members[day] = np.flatnonzero(self.shown[:, day])
            members = self._members[day]
            spots = np.searchsorted(members, pairs[start:end, 1])
            if spots.size and (spots.max() >= members.size or not np.array_equal(members[spots], pairs[start:end, 1])):
                raise ValueError(f"session {day}: a stock scored is not among the stocks shown")
            every.append(np.stack([np.full(members.size, day), members], axis=1))
            where.append(spots + at)
            days.append((at, at + members.size))
            at += members.size
        stacked = np.concatenate(every)
        all_sessions = torch.as_tensor(stacked[:, 0], device=self.on)
        all_symbols = torch.as_tensor(stacked[:, 1], device=self.on)
        return (*own, (self._block(self.context, all_sessions, all_symbols),
                       self.snapshot[all_sessions, all_symbols, :].float(), self.market[all_sessions],
                       self.flag[all_sessions, all_symbols], days,
                       torch.as_tensor(np.concatenate(where), device=self.on)))

    def score(self, network, pairs: np.ndarray, size: int = 16384) -> np.ndarray:
        """Scores in the pairs' order; the chunks hold whole days (a day's stocks attend to each other in D3)."""
        import torch

        output = []
        network.eval()
        runs = _runs(pairs[:, 0]) if len(pairs) else []
        with torch.no_grad():
            index = 0
            while index < len(runs):
                first = runs[index][0]
                last = index
                while last + 1 < len(runs) and runs[last + 1][1] - first <= size:
                    last += 1
                chunk = pairs[first: runs[last][1]]
                groups = [(start - first, end - first) for start, end in runs[index: last + 1]]
                output.append(network(*self.batch(chunk), groups=groups).float().cpu().numpy())
                index = last + 1
        network.train()
        return np.concatenate(output) if output else np.zeros(0, dtype=np.float32)


def _loss(kind: str, predicted, target, groups: list[tuple[int, int]], symbols: np.ndarray | None = None):
    """The registered losses: ``listnet`` Huber + ListNet per day (top-weighted), ``top10`` the day's top tenth,
    ``direct`` (dl-4.0.0) the portfolio's excess after turnover — the groups come in pairs, a day and the day a week
    later, and ``symbols`` (one per row) lines the two days' weights up."""
    import torch

    functional = torch.nn.functional
    if kind == "direct":
        index = torch.as_tensor(symbols, device=predicted.device)
        size = int(symbols.max()) + 1
        gains, spread, held = [], [], []
        for start, end in groups:
            weight = torch.softmax(predicted[start:end], 0)
            gains.append((weight * target[start:end]).sum())
            spread.append(torch.relu((weight * weight).sum() - 1 / DIRECT_SPREAD))
            held.append(torch.zeros(size, device=predicted.device, dtype=weight.dtype).index_add(0, index[start:end], weight))
        turnover = torch.stack([0.5 * (held[number + 1] - held[number]).abs().sum() for number in range(0, len(held) - 1, 2)])
        return 100 * (-(torch.stack(gains).mean() / DIRECT_WEEKS - DIRECT_COST * turnover.mean()) + torch.stack(spread).mean())
    if kind == "ic":                     # dl-2.9.0: minus the days' correlation with the label's ranks
        days = []
        for start, end in groups:
            guess, ranks = predicted[start:end], target[start:end].argsort().argsort().to(predicted.dtype)
            guess, ranks = guess - guess.mean(), ranks - ranks.mean()
            days.append((guess * ranks).sum() / torch.clamp(guess.norm() * ranks.norm(), min=1e-8))
        return -torch.stack(days).mean()
    if kind == "top10":
        positive = torch.zeros_like(target)
        for start, end in groups:
            day = target[start:end]
            positive[start:end] = (day >= torch.quantile(day, 1 - TOP_SHARE)).float()
        return functional.binary_cross_entropy_with_logits(
            predicted, positive, pos_weight=torch.tensor((1 - TOP_SHARE) / TOP_SHARE, device=predicted.device))
    point = functional.huber_loss(predicted, target, delta=HUBER)
    listwise = []
    for start, end in groups:
        day, guess = target[start:end], predicted[start:end]
        spread = torch.clamp(day.std(), min=1e-4)
        listwise.append(-(torch.softmax(day / (TEMPERATURE * spread), 0) * torch.log_softmax(guess, 0)).sum())
    return point + torch.stack(listwise).mean()


def _gain(scores: np.ndarray, gains: np.ndarray) -> float | None:
    """One day's top 20 (by the scores) against all the day's stocks, in 20-session excess (as ``model._top20``)."""
    if scores.size < 50:
        return None
    return float(gains[np.argsort(-scores)[:20]].mean() - gains.mean())


def _give_back(inputs: Inputs) -> None:
    """2026-11-27: dl-5.1.0's training held 11.5 GB of the card and 4.4 GB more in shared (system) memory by its
    fourth fold (Windows' GPU counters; the 30-step probe before the run had peaked at 5.4 GB), and that fold was
    past seven hours where the first took 39 minutes — work spilled off the card runs many times slower. A day's
    batch has a different number of stocks every step, so the blocks PyTorch keeps for reuse pile up in sizes that
    no longer fit. They are given back at each epoch's end; what the fold really needed is kept in the meta
    (``_peak``) so the next run says whether this was the cause."""
    import torch

    if inputs.on.type == "cuda":
        torch.cuda.empty_cache()


HELD_LIMIT_GB = 10.0                    # the card has 16.3 GB; the large networks' tensors peaked at 4.6-5.9 GB


def _keep_under(inputs: Inputs, limit: float = HELD_LIMIT_GB) -> bool:
    """2026-11-28: giving the cache back at an epoch's end (dl-6.0.0) and four times an epoch (dl-5.2.0) did not
    hold it: the folds used 4.6-5.9 GB in tensors while PyTorch held 14.7-22.8 GB, past the card, and dl-5.2.0's
    folds took 12, 22 and 40 minutes. The cache is now given back after any step that leaves more than ``limit``
    held, so it cannot grow past the card between two readings. True when it was given back."""
    import torch

    if inputs.on.type != "cuda" or torch.cuda.memory_reserved() <= limit * 2 ** 30:
        return False
    torch.cuda.empty_cache()
    return True


def _peak(inputs: Inputs) -> dict[str, float] | None:
    """The most of the card's memory PyTorch used (in tensors) and held (with its cache) since the last call, GB."""
    import torch

    if inputs.on.type != "cuda":
        return None
    found = {"used": round(torch.cuda.max_memory_allocated() / 2 ** 30, 2),
             "held": round(torch.cuda.max_memory_reserved() / 2 ** 30, 2)}
    torch.cuda.reset_peak_memory_stats()
    return found


def _fit(inputs: Inputs, kind: str, seed: int, train_days, held_days, rows, labels,
         architecture: str = "gru", judged: tuple | None = None, large: dict | None = None,
         start: dict | None = None) -> tuple[dict, list[float]]:
    """One seed: the network with the best held-out top-20 gain, and the curve. ``judged`` (rows, labels): the
    stocks and labels the held-out days are judged on, when not the ones learned from (dl-2.2.0). ``start``
    (PRETRAINED): the weights it begins from; its output layers (``head``) begin as new."""
    import torch

    from quant_platform.research.model import STEP

    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    learned = set(train_days)
    anchors = [day for day in train_days if day + STEP in learned] if kind == "direct" else None   # dl-4.0.0's pairs
    network = _network(inputs.sequence.shape[2], inputs.snapshot.shape[2], architecture).to(inputs.on)
    frozen = architecture.endswith(":frozen")
    if frozen:                           # dl-7.1.0: the own part is the trained network handed in, and stays so
        missing = network.load_state_dict(start, strict=False)
        if missing.unexpected_keys or any(key.startswith(("gru.", "head.")) for key in missing.missing_keys):
            raise ValueError("the frozen part's weights do not fit the network")
        network.frozen = True
        for name, value in network.named_parameters():
            if name.startswith(("gru.", "head.")):
                value.requires_grad_(False)
        network.train()
    elif start is not None:
        network.load_state_dict({key: value for key, value in start.items() if not key.startswith("head.")},
                                strict=False)
    rate = large["rate"] if large else LEARNING_RATE
    if large and start is not None and large.get("encoder"):       # the pretrained part moves more slowly
        named = list(network.named_parameters())
        parts = [{"params": [value for name, value in named if name.startswith("head.")], "lr": rate},
                 {"params": [value for name, value in named if not name.startswith("head.")],
                  "lr": rate * large["encoder"]}]
    else:
        parts = [{"params": list(network.parameters()), "lr": rate}]
    cross = architecture.startswith("cross:")
    added = []
    if cross:                            # dl-2.1.0's part as dl-2.1.0 learns; the new part as the large versions do
        named = list(network.named_parameters())
        added = [value for name, value in named if not name.startswith(("gru.", "head."))]
        parts = [{"params": [value for name, value in named if name.startswith(("gru.", "head."))], "lr": rate},
                 {"params": added, "lr": CROSS_RATE, "weight_decay": LARGE_DECAY}][1 if frozen else 0:]
    optimiser = torch.optim.AdamW(parts, lr=rate, weight_decay=LARGE_DECAY if large else WEIGHT_DECAY)
    for group in optimiser.param_groups:
        group["full"] = group["lr"]
    per_batch, stepped = (large["days"] if large else DAYS_PER_BATCH), 0
    held_rows, held_labels = judged or (rows, labels)
    held_pairs = np.concatenate([np.stack([np.full(held_rows[day].size, day), held_rows[day]], axis=1)
                                 for day in held_days])
    best, curve, waited = (-np.inf, None), [], 0
    checks, patience = (large or {}).get("checks", 1), (large or {}).get("patience", PATIENCE)

    def read() -> float:
        """The held-out days' top-20 gain with the network as it is now."""
        # 2026-11-28: the cross network carries every shown stock of a chunk's days — 16,384 rows (45 days) took
        # 9.3 GB in tensors and 20.6 GB held on the 16 GB card, 2,048 rows 1.8 and 4.4 (build/probe_cross2.py)
        predicted = inputs.score(network, held_pairs, 2048 if large or cross else 16384)
        gains, tops, at = [], {}, 0
        for day in held_days:
            count = held_rows[day].size
            value = _gain(predicted[at:at + count], held_labels[day][held_rows[day]])
            if kind == "direct" and value is not None:
                tops[day] = set(held_rows[day][np.argsort(-predicted[at:at + count])[:20]].tolist())
            at += count
            if value is not None:
                gains.append(value)
        held = float(np.mean(gains)) if gains else -np.inf
        turns = [1 - len(tops[day] & tops[day + STEP]) / 20 for day in tops if day + STEP in tops]
        if turns:                        # dl-4.0.0: the held-out top 20 after the same cost
            held -= DIRECT_COST * DIRECT_WEEKS * float(np.mean(turns))
        return held

    if frozen:                           # the reading before any step is dl-2.1.0 itself, and may be the one kept
        held = read()
        curve.append(round(held, 5))
        best = (held, {key: value.clone() for key, value in network.state_dict().items()})
    for _epoch in range(EPOCHS):
        if anchors is not None:          # half the anchors an epoch, each with its day a week later: as many days
            order = rng.permutation(len(anchors))[:len(anchors) // 2]
            half = DAYS_PER_BATCH // 2
            batches = [[day for index in order[start:start + half] for day in (anchors[index], anchors[index] + STEP)]
                       for start in range(0, len(order), half)]
        else:
            order = rng.permutation(len(train_days))
            batches = [[train_days[index] for index in order[start:start + per_batch]]
                       for start in range(0, len(order), per_batch)]
        marks = {round(len(batches) * part / checks) for part in range(1, checks + 1)}   # the last is the epoch's end
        for number, chosen in enumerate(batches, 1):
            groups, pairs, target, at = [], [], [], 0
            for day in chosen:
                count = rows[day].size
                groups.append((at, at + count))
                at += count
                pairs.append(np.stack([np.full(count, day), rows[day]], axis=1))
                target.append(labels[day][rows[day]])
            stacked = np.concatenate(pairs)
            loss = _loss(kind, network(*inputs.batch(stacked), groups=groups),
                         torch.from_numpy(np.concatenate(target).astype(np.float32)).to(inputs.on), groups, stacked[:, 1])
            optimiser.zero_grad()
            loss.backward()
            if large:
                stepped += 1
                for group in optimiser.param_groups:
                    group["lr"] = group["full"] * min(1.0, stepped / LARGE_WARMUP)
                torch.nn.utils.clip_grad_norm_(network.parameters(), LARGE_CLIP)
            if cross:
                torch.nn.utils.clip_grad_norm_(added, LARGE_CLIP)
            optimiser.step()
            # 2026-11-28: every version — dl-2.1.0's own folds used 4.7 GB in tensors and held 11.8 to 19.7 GB
            # (dl-2.1.1, dl-2.1.2), past the 16 GB card from the third fold on
            _keep_under(inputs)
            if number not in marks:
                continue
            held = read()
            curve.append(round(held, 5))
            if large:
                _give_back(inputs)
            if held > best[0]:
                best, waited = (held, {key: value.clone() for key, value in network.state_dict().items()}), 0
            else:
                waited += 1
                if waited >= patience:
                    break
        if waited >= patience:
            break
    return best[1], curve


def _rank_average(values: list[np.ndarray]) -> np.ndarray:
    return np.mean([pd.Series(value).rank(pct=True).to_numpy() for value in values], axis=0)


def gate_check(meta: dict, against: dict, years: tuple[int, ...] = GATE_YEARS) -> dict[str, object]:
    """The registered gate on two metas' yearly top-20 gains (see the module text); ``years`` (2026-10-28) the gate's."""
    mine = {year: (meta.get("years") or {}).get(str(year), {}).get("top20_gain") for year in years}
    theirs = [(against.get("years") or {}).get(str(year), {}).get("top20_gain") for year in years]
    known = [value for value in mine.values() if value is not None]
    theirs = [value for value in theirs if value is not None]
    average = float(np.mean(known)) if len(known) == len(years) else None
    yardstick = float(np.mean(theirs)) if theirs else None
    above = sum(1 for value in known if value >= GATE_FLOOR)
    return {"version": meta.get("version"), "against": against.get("version"), "years": list(years),
            "top20_gain": average, "against_top20_gain": yardstick, "years_above_floor": above,
            "floor": GATE_FLOOR, "passed": average is not None and yardstick is not None and average >= yardstick
            and above >= GATE_COUNT}


def wide_mask(fp) -> np.ndarray:
    """symbols × sessions: every stock of the panel that trades normally — dl-2.2.0 learns from these."""
    with np.errstate(invalid="ignore"):
        return (fp.panel.close >= WIDE_PRICE) & (fp.turnover_20 >= WIDE_TURNOVER) & (fp.age >= WIDE_AGE)


def _around(fp, meta: dict) -> np.ndarray | None:
    """The context a kept version's networks need when read (CROSS), by its meta."""
    return wide_mask(fp) if str(meta.get("architecture", "")).startswith("cross:") else None


def gate_check_d3(meta: dict, against: dict, years: tuple[int, ...] = GATE_YEARS) -> dict[str, object]:
    """D3's registered gate: over 2016–2020 (``years``) the average top-20 gain at least D3_MARGIN above dl-2.1.0's,
    and better than it in at least D3_COUNT of the five years."""
    mine = [(meta.get("years") or {}).get(str(year), {}).get("top20_gain") for year in years]
    theirs = [(against.get("years") or {}).get(str(year), {}).get("top20_gain") for year in years]
    complete = all(value is not None for value in mine + theirs)
    average = float(np.mean(mine)) if complete else None
    yardstick = float(np.mean(theirs)) if complete else None
    better = sum(1 for a, b in zip(mine, theirs, strict=True) if a is not None and b is not None and a > b)
    return {"version": meta.get("version"), "against": against.get("version"), "years": list(years),
            "top20_gain": average, "against_top20_gain": yardstick, "years_better": better, "margin": D3_MARGIN,
            "passed": complete and average >= yardstick + D3_MARGIN and better >= D3_COUNT}


def turnover_by_year(folder: Path, years) -> dict[int, float]:
    """dl-4.0.0's gate: each year's average share of the kept scores' top 20 replaced from one session to the session
    model.STEP later (weekly), from deep.npz."""
    from quant_platform.research.model import STEP

    path = Path(folder) / "deep.npz"
    if not path.is_file():
        return {}
    stored = np.load(path, allow_pickle=False)
    days, values = stored["days"].tolist(), stored["scores"]
    output = {}
    for year in years:
        tops = []
        for position in [index for index, day in enumerate(days) if day.startswith(str(year))][::STEP]:
            row = values[position].astype(np.float32)
            live = np.flatnonzero(np.isfinite(row))
            tops.append(set(live[np.argsort(-row[live])[:20]].tolist()) if live.size >= 50 else None)
        turns = [1 - len(first & second) / 20 for first, second in zip(tops, tops[1:]) if first and second]
        if turns:
            output[year] = float(np.mean(turns))
    return output


def gate_check_direct(meta: dict, against: dict, mine: dict, theirs: dict,
                      years: tuple[int, ...] = RECENT_GATE_YEARS) -> dict[str, object]:
    """dl-4.0.0's registered gate: each year's top-20 gain less DIRECT_COST × DIRECT_WEEKS × its weekly top-20 turnover
    (``mine``, ``theirs``: turnover_by_year); over ``years`` the average at least dl-2.1.0's, and better than it in at
    least DIRECT_BETTER of them."""
    def net(item: dict, turnover: dict) -> list[float | None]:
        gains = [(item.get("years") or {}).get(str(year), {}).get("top20_gain") for year in years]
        return [None if gain is None or year not in turnover else gain - DIRECT_COST * DIRECT_WEEKS * turnover[year]
                for gain, year in zip(gains, years, strict=True)]

    own, other = net(meta, mine), net(against, theirs)
    complete = all(value is not None for value in own + other)
    better = sum(1 for a, b in zip(own, other, strict=True) if a is not None and b is not None and a > b)
    return {"version": meta.get("version"), "against": against.get("version"), "years": list(years),
            "net_gain": float(np.mean(own)) if complete else None,
            "against_net_gain": float(np.mean(other)) if complete else None,
            "turnover": {str(year): round(mine[year], 4) for year in years if year in mine},
            "against_turnover": {str(year): round(theirs[year], 4) for year in years if year in theirs},
            "years_better": better, "passed": bool(complete and np.mean(own) >= np.mean(other) and better >= DIRECT_BETTER)}


def residual_labels(prior: np.ndarray, labels: dict, rows: dict) -> dict:
    """Each day's labels less their least-squares fit on ``prior``'s rank among the day's stocks (symbol × session);
    NaN for a stock without a prior score, a day with fewer than 50 all NaN."""
    output = {}
    for column, label in labels.items():
        value = np.full(label.shape, np.nan, dtype=np.float32)
        picked = rows[column]
        known = picked[np.isfinite(prior[picked, column]) & np.isfinite(label[picked])]
        if known.size >= 50:
            rank = pd.Series(prior[known, column]).rank(pct=True).to_numpy()
            slope, intercept = np.polyfit(rank, label[known].astype(float), 1)
            value[known] = label[known] - (intercept + slope * rank)
        output[column] = value
    return output


def residual_check(scores: dict, prior: np.ndarray, gains: dict, eligible: np.ndarray) -> dict[str, object]:
    """For the days in ``scores`` (column -> symbol scores): the rank correlation with ``prior`` each day, and inside
    ``prior``'s top RESIDUAL_ZONE the scores' top half over their bottom half in the day's ``gains``."""
    correlations, spreads = [], []
    half = RESIDUAL_ZONE // 2
    for column, values in scores.items():
        gain = gains[column]
        both = np.isfinite(values) & np.isfinite(prior[:, column]) & np.isfinite(gain) & eligible[:, column]
        if both.sum() < 50:
            continue
        mine = pd.Series(values[both]).rank(pct=True).to_numpy()
        theirs = pd.Series(prior[both, column]).rank(pct=True).to_numpy()
        correlations.append(float(np.corrcoef(mine, theirs)[0, 1]))
        zone = np.argsort(-theirs, kind="stable")[:RESIDUAL_ZONE]
        order = zone[np.argsort(-mine[zone], kind="stable")]
        spreads.append(float(gain[both][order[:half]].mean() - gain[both][order[half:]].mean()))
    return {"weeks": len(spreads), "correlations": [round(value, 3) for value in correlations],
            "zone_spread": round(float(np.mean(spreads)), 5) if spreads else None}


def gate_check_residual(meta: dict, years: tuple[int, ...]) -> dict[str, object]:
    """dl-2.5.2's registered gate (RESIDUAL_OF; the module's 2026-10-29 note)."""
    items = [((meta.get("years") or {}).get(str(year)) or {}).get("residual") or {} for year in years]
    spreads = [item.get("zone_spread") for item in items]
    weekly = [value for item in items for value in item.get("correlations") or []]
    average = float(np.mean(spreads)) if all(value is not None for value in spreads) else None
    correlation = float(np.median(weekly)) if weekly else None
    positive = sum(1 for value in spreads if value is not None and value > 0)
    return {"version": meta.get("version"), "against": "dl-2.1.0", "years": list(years), "zone": RESIDUAL_ZONE,
            "zone_spread": average, "years_positive": positive, "correlation": correlation,
            "correlation_below": RESIDUAL_CORRELATION, "floor": GATE_FLOOR,
            "passed": bool(average is not None and correlation is not None and correlation < RESIDUAL_CORRELATION
                           and average >= GATE_FLOOR and positive >= GATE_COUNT)}


def _judge(version: str, meta: dict, root: Path) -> dict[str, object]:
    """The version's registered gate on its meta (dl-3.0.0 against dl-2.1.0; dl-2.5.0 against gbm-2.1.0; dl-4.0.0
    against dl-2.1.0 after cost; dl-2.5.2 on its own rows; the others against gbm-2.2.0)."""
    if version in RESIDUAL_OF:
        return gate_check_residual(meta, gate_years(version))
    if LOSSES.get(version) == "direct":
        path = root / DIRECT_AGAINST / "meta.json"
        other = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        years = gate_years(version)
        return gate_check_direct(meta, other, turnover_by_year(root / version, years),
                                 turnover_by_year(root / DIRECT_AGAINST, years), years)
    against = AGAINST_OF.get(version) or PLAIN_AGAINST.get(version, AGAINST)
    path = root / against / "meta.json"
    other = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    years = gate_years(version)
    return gate_check_d3(meta, other, years) if version in AGAINST_OF else gate_check(meta, other, years)


def gate(models_root: str | Path, version: str) -> dict[str, object]:
    root = Path(models_root)
    if version in NET_OF_MARKET:             # judged when trained (it takes the scores and the prices), kept in the meta
        path = root / version / "meta.json"
        kept = json.loads(path.read_text(encoding="utf-8")).get("gate") if path.is_file() else None
        return kept or {"version": version, "passed": False, "reason": "not trained"}
    against = DIRECT_AGAINST if LOSSES.get(version) == "direct" else (AGAINST_OF.get(version)
                                                                      or PLAIN_AGAINST.get(version, AGAINST))
    paths = root / version / "meta.json", root / against / "meta.json"
    if not all(path.is_file() for path in paths):
        return {"version": version, "passed": False, "reason": "not trained"}
    return _judge(version, json.loads(paths[0].read_text(encoding="utf-8")), root)


class Pretrainer:
    """PRETRAINED: the version's encoder taught without labels, a fold at a time (the table's text)."""

    def __init__(self, fp, out: Path, version: str, names: tuple[str, ...]) -> None:
        self.settings, self.architecture, self.out, self.version = PRETRAINED[version], ARCHITECTURES[version], out, version
        self.known = wide_mask(fp)                               # symbols × sessions
        self.inputs = Inputs(fp, self.known, names)              # normalised among the stocks it learns from

    def pairs(self, first: int) -> np.ndarray:
        """(session, symbol) of every window whose forecast ends before ``first``."""
        last = first - self.settings["ahead"]
        found = np.argwhere(self.known.T[LENGTH:max(last, LENGTH)])
        found[:, 0] += LENGTH
        return found

    def fit(self, first: int, state: dict | None, epochs: int, note=None) -> tuple[dict, list[float]]:
        import torch

        settings, inputs = self.settings, self.inputs
        torch.manual_seed(0)
        rng = np.random.default_rng(0)
        network = _network(inputs.sequence.shape[2], inputs.snapshot.shape[2], self.architecture).to(inputs.on)
        if state is not None:
            network.load_state_dict(state)
        optimiser = torch.optim.AdamW(network.parameters(), lr=settings["rate"], weight_decay=LARGE_DECAY)
        pairs = self.pairs(first)
        spans = max(1, round(settings["mask"] * LENGTH / settings["span"]))
        within = torch.arange(settings["span"], device=inputs.on)
        after = torch.arange(1, settings["ahead"] + 1, device=inputs.on)
        functional, curve, stepped = torch.nn.functional, [], 0
        for epoch in range(epochs):
            order, total, count = rng.permutation(len(pairs)), 0.0, 0
            for at in range(0, len(order), settings["rows"]):
                chosen = pairs[order[at:at + settings["rows"]]]
                steps, now, market = inputs.batch(chosen)
                begins = torch.randint(0, LENGTH - settings["span"] + 1, (len(chosen), spans), device=inputs.on)
                hidden = torch.zeros((len(chosen), LENGTH), dtype=torch.bool, device=inputs.on)
                hidden.scatter_(1, (begins[:, :, None] + within[None, None, :]).flatten(1), True)
                sessions = torch.as_tensor(chosen[:, 0], device=inputs.on)
                symbols = torch.as_tensor(chosen[:, 1], device=inputs.on)
                coming = inputs.sequence[sessions[:, None] + after[None, :], symbols[:, None], :].float().mean(dim=1)
                rebuilt, forecast = network.restore(steps, now, market, hidden)
                loss = (functional.huber_loss(rebuilt[hidden], steps[hidden], delta=PRETRAIN_HUBER)
                        + functional.huber_loss(forecast, coming, delta=PRETRAIN_HUBER))
                optimiser.zero_grad()
                loss.backward()
                stepped += 1
                for group in optimiser.param_groups:
                    group["lr"] = settings["rate"] * min(1.0, stepped / LARGE_WARMUP)
                torch.nn.utils.clip_grad_norm_(network.parameters(), LARGE_CLIP)
                optimiser.step()
                total += float(loss.detach()) * len(chosen)
                count += len(chosen)
            curve.append(round(total / max(count, 1), 5))
            _give_back(inputs)
            if note:
                note(f"{self.version}：預訓練第 {epoch + 1}/{epochs} 輪（{len(pairs):,} 個視窗），損失 {curve[-1]:.4f}")
        return {key: value.detach().clone() for key, value in network.state_dict().items()}, curve

    def until(self, first: int, label: int, note=None, keep: Path | None = None) -> tuple[dict, list[float]]:
        """The encoder for a fold whose first session is ``first``: the kept one, else the fold before it continued,
        else from nothing. ``label``: the fold's year; ``keep``: where to write it when not pretrain/<label>.pt."""
        import torch

        folder = self.out / PRETRAIN_DIR
        path = keep or folder / f"{label}.pt"
        if path.is_file():
            return torch.load(path, weights_only=True, map_location=self.inputs.on), []
        before = sorted(int(item.stem) for item in folder.glob("*.pt") if item.stem.isdigit() and
                        (int(item.stem) < label or (keep is not None and int(item.stem) == label)))
        state = torch.load(folder / f"{before[-1]}.pt", weights_only=True, map_location=self.inputs.on) if before else None
        state, curve = self.fit(first, state, self.settings["more"] if before else self.settings["epochs"], note)
        path.parent.mkdir(parents=True, exist_ok=True)
        files.save_beside(path, lambda target: torch.save(state, target))
        return state, curve


def _prepare(fp, out: Path, version: str):
    """The inputs, labels and sample rows a version learns from (train, train_until)."""
    from quant_platform.research.model import HORIZON, eligibility, label_block, trained_features

    kind = LOSSES[version]
    architecture = ARCHITECTURES.get(version, "gru")
    eligible = eligibility(fp)
    if version in WIDE:          # judged and scored on the eligible listed stocks only, as dl-2.1.0 (not TPEx ".TWO")
        eligible = eligible & np.array([symbol.endswith(".TW") for symbol in fp.symbols])[:, None]
    learned = wide_mask(fp) if version in WIDE else eligible      # the stocks it learns from (and normalises among)
    if version in TECHNICAL:
        from quant_platform.research.tech_rl import TECH_FEATURES

        names = tuple(TECH_FEATURES) + ((RESIDUAL_OF[version],) if version in RESIDUAL_OF else ())
    else:
        snapshot = SNAPSHOT_OF.get(version, SNAPSHOT_VERSION)
        names = trained_features(out.parent / snapshot, snapshot)
    inputs = Inputs(fp, learned, names, chips=version not in TECHNICAL,
                    around=wide_mask(fp) if version in CROSS else None)
    start = LENGTH + 200
    columns = list(range(start, len(fp.sessions)))
    excess = label_block(fp, columns, eligible, "excess", HORIZON)                 # column × symbol, judged on
    labels = {column: excess[slot] for slot, column in enumerate(columns)}
    rows = {column: np.flatnonzero(np.isfinite(labels[column]) & eligible[:, column]) for column in columns}
    judged = None
    if version in RISK_ADJUSTED:
        deviation = -fp.matrix("low_volatility_60")                               # stored negated: the daily std
        judged = (rows, labels)
        labels = {column: np.where(deviation[:, column] > 0, labels[column] / np.where(deviation[:, column] > 0,
                                                                                    deviation[:, column], 1.0), np.nan)
                  for column in columns}
        rows = {column: np.flatnonzero(np.isfinite(labels[column]) & eligible[:, column]) for column in columns}
    if version in WIDE:
        wide = label_block(fp, columns, learned, "excess", HORIZON)
        judged = (rows, labels)
        labels = {column: wide[slot] for slot, column in enumerate(columns)}
        rows = {column: np.flatnonzero(np.isfinite(labels[column]) & learned[:, column]) for column in columns}
    if version in NET_OF_MARKET:
        net = label_block(fp, columns, eligible, NET_LABELS.get(version, "residual"), HORIZON)
        judged = (rows, labels)
        labels = {column: net[slot] for slot, column in enumerate(columns)}
        rows = {column: np.flatnonzero(np.isfinite(labels[column]) & eligible[:, column]) for column in columns}
    if version in RESIDUAL_OF:           # learns (and picks its epoch on) the residual; the years reported on the excess
        judged = (rows, labels)
        labels = residual_labels(fp.matrix(RESIDUAL_OF[version]), labels, rows)
        rows = {column: np.flatnonzero(np.isfinite(labels[column]) & eligible[:, column]) for column in columns}
    return kind, architecture, names, eligible, inputs, columns, labels, rows, judged


MONTHLY_DIR = "monthly"


def train_until(fp, out_dir: str | Path, version: str, cutoff, job=None) -> dict[str, object]:
    """2026-10-21 (使用者 2026-10-16：每月滾動，模型也要更新): the version's ten seeds refitted on every sample whose label
    ended by ``cutoff`` (the month's rolling cutoff), as the yearly fit does for a year; saved as
    monthly/<cutoff>-<seed>.pt, the sessions after the cutoff scored with them (monthly/<cutoff>.npz). ``scores``
    uses them for every session after the cutoff. The yearly networks and deep.npz stay as they are."""
    import torch

    from quant_platform.research.model import HORIZON

    torch.set_num_threads(4)
    out = Path(out_dir)
    target = out / MONTHLY_DIR
    target.mkdir(parents=True, exist_ok=True)
    kind, architecture, _names, eligible, inputs, columns, labels, rows, judged = _prepare(fp, out, version)
    first = next((index for index, day in enumerate(fp.sessions) if day > cutoff), len(fp.sessions))
    known = [column for column in columns if column + HORIZON < first and rows[column].size >= 50
             and (judged is None or judged[0][column].size >= 50)]
    cut = int(len(known) * (1 - HELD_OUT))
    held_days = known[cut:]
    train_days = [column for column in known[:cut] if column < held_days[0] - HORIZON]           # purged
    networks, curves = [], []
    begun = None
    if version in PRETRAINED:            # the year's encoder continued over the sessions up to the cutoff
        begun, _curve = Pretrainer(fp, out, version, _names).until(
            first, cutoff.year, keep=out / PRETRAIN_DIR / f"{cutoff.isoformat()}.pt")
    for seed in seeds_of(version):
        state, curve = _fit(inputs, kind, seed, train_days, held_days, rows, labels, architecture,
                            None if version in NET_OF_MARKET else judged, LARGE.get(version), begun)
        network = _network(inputs.sequence.shape[2], inputs.snapshot.shape[2], architecture).to(inputs.on)
        network.load_state_dict(state)
        networks.append(network)
        curves.append(curve)
        files.save_beside(target / f"{cutoff.isoformat()}-{seed}.pt", lambda path: torch.save(state, path))
        if job:
            job.update(current=f"{version}：重訓到 {cutoff}，第 {seed + 1}/{len(seeds_of(version))} 個種子，保留期前 20 名多 {max(curve):+.4f}",
                       force=True)
    kept = {}
    for column in range(first, len(fp.sessions)):
        live = np.flatnonzero(eligible[:, column])
        values = np.full(len(fp.symbols), np.nan, dtype=np.float32)
        if live.size:
            pairs = np.stack([np.full(live.size, column), live], axis=1)
            values[live] = _rank_average([inputs.score(network, pairs) for network in networks])
        kept[fp.sessions[column].isoformat()] = values
    days = sorted(kept)
    files.save_beside(target / f"{cutoff.isoformat()}.npz", lambda path: np.savez_compressed(
        path, days=np.array(days), symbols=np.array(fp.symbols),
        scores=np.stack([kept[day] for day in days]).astype(np.float16) if days else np.zeros((0, 0))))
    return {"version": version, "cutoff": cutoff.isoformat(), "train_days": len(train_days), "held_days": len(held_days),
            "label_until": fp.sessions[known[-1] + HORIZON].isoformat() if known else None,
            "held_best": [round(max(curve), 5) for curve in curves], "scored_days": len(days),
            "trained_at": datetime.now(UTC).isoformat(timespec="seconds")}


def train(fp, out_dir: str | Path, version: str, years: list[int] | None = None, job=None,
          only_months: list[int] | None = None, gate: bool = True) -> dict[str, object]:
    """Fit ten seeds per year, the development years first; the other years only past the gate (module text).
    2026-10-21 (使用者：每個月都要跑那麼久，我時間很多是不是): ``only_months`` refits only those months of a MONTHLY
    version (the new month, once), the year's other months kept as they were."""
    import torch

    from quant_platform.research.gpu import name as device_name
    from quant_platform.research.model import (
        FIRST_YEAR,
        HORIZON,
        _top20,
        eligibility,
        label_block,
        sample_columns,
        trained_features,
    )

    torch.set_num_threads(4)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    kind, architecture, names, eligible, inputs, columns, labels, rows, judged = _prepare(fp, out, version)
    weekly = set(sample_columns(len(fp.sessions)))
    pretrainer = Pretrainer(fp, out, version, names) if version in PRETRAINED else None
    report_labels = judged[1] if judged else labels
    ranks = {column: pd.Series(report_labels[column]).rank(pct=True).to_numpy() for column in columns}
    years = years or list(range(FIRST_YEAR, fp.sessions[-1].year + 1))
    gated = gate_years(version)
    order = [year for year in gated if year in years] + [year for year in years if year not in gated]
    meta_path = out / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    meta.update({"version": version, "label": "deep2", "loss": kind, "architecture": architecture,
                 "learned_from": "listed and TPEx, trading normally" if version in WIDE else "eligible listed",
                 "features": list(names),
                 "sequence": [name for name in SEQUENCE if version not in TECHNICAL or name not in CHIPS],
                 "market": list(MARKET), "length": LENGTH, "hidden": HIDDEN, "head": list(HEAD),
                 "seeds": list(seeds_of(version)), **({"large": LARGE[version]} if version in LARGE else {}),
                 **({"cross": {**CROSS[version], "rate": CROSS_RATE, "context": "listed and TPEx, trading normally"}}
                    if version in CROSS else {}),
                 **({"pretrained": PRETRAINED[version]} if version in PRETRAINED else {}),
                 "epochs": EPOCHS, "patience": PATIENCE, "held_out": HELD_OUT, "horizon": HORIZON,
                 "device": device_name()})
    meta.setdefault("years", {})
    stored = _load_scores(out, fp.symbols)
    if only_months and version in MONTHLY and stored:
        # 2026-11-17: the sessions after the last one kept are scored when read, by the networks on disk — the ones
        # the forward accounts decided those days with. A month's refit then replaced the networks (and, from 11-11,
        # fitted the month before again and wrote all its days over): on 11-11 October's new scores no longer gave
        # the lists 115 accounts had decided on 10-21～10-31 (the forward audit of 11-15: 原因不明 125). The scores
        # in use are kept first, with the networks that gave them, and saved before any network is replaced; a
        # month's refit never writes over a day kept.
        last_kept = max(stored)
        live = scores(fp, out)
        for position, day in enumerate(fp.sessions):
            if day.isoformat() > last_kept and position >= LENGTH and np.isfinite(live[position]).any():
                stored[day.isoformat()] = live[position]
        _save_scores(out, stored, fp.symbols)
    for number, year in enumerate(order):
        # 2026-10-24: gate=False — the stress test retrains a version that already passed its gate (research/stress.py)
        if gate and year not in gated and all(str(item) in meta["years"] for item in gated if item in years):
            check = _judge_with(fp, version, meta, out)
            meta["gate"] = check
            if not check["passed"]:
                meta["stopped"] = f"{gated[0]}～{gated[-1]} 沒過門檻，其他年度不訓練"
                break
        session_columns = [column for column, day in enumerate(fp.sessions) if day.year == year and column >= LENGTH]
        # the periods refitted: the year (one fit) or each month of it (MONTHLY); the last period's networks are kept
        months = sorted({fp.sessions[column].month for column in session_columns}) if version in MONTHLY else [None]
        if only_months and version in MONTHLY:
            # 2026-11-11: a month fitted before it ended (October on 10/20) kept no scores for its later sessions —
            # they are scored when read — and the year's report below asks for every weekly one: from 11/03 the
            # nightly November refit died on KeyError '2026-10-29', after writing the networks and before saving.
            # Such a month is fitted again (on the labels ended before it, as the first time) with the months asked
            unkept = {fp.sessions[column].month for column in session_columns
                      if fp.sessions[column].isoformat() not in stored and fp.sessions[column].month <= max(only_months)}
            months = [month for month in months if month in only_months or month in unkept]
            # 2026-11-17: a month asked for before its first session (the night before it: retrain_models) is fitted
            # on the labels ended by now, so that its first session is decided with its own networks
            months += [month for month in only_months if month not in months
                       and (year, month) > (fp.sessions[-1].year, fp.sessions[-1].month)]
        train_days, held_days, curves = [], [], []
        for month in months:
            period = [column for column in session_columns if month is None or fp.sessions[column].month == month]
            first = period[0] if period else len(fp.sessions) if month is not None else next(
                (index for index, day in enumerate(fp.sessions) if day.year >= year), len(fp.sessions))
            known = [column for column in columns if column + HORIZON < first and rows[column].size >= 50
                     and (judged is None or judged[0][column].size >= 50)]
            if len(known) < 120:
                continue
            if version in SCATTERED:
                held_days, train_days = scattered(known, year)
            else:
                cut = int(len(known) * (1 - HELD_OUT))
                held_days = known[cut:]
                train_days = [column for column in known[:cut] if column < held_days[0] - HORIZON]   # purged
            networks, curves, states = [], [], []
            begun = None
            if pretrainer:
                begun, taught = pretrainer.until(first, year, (lambda text: job.update(current=text, force=True)) if job else None)
                if taught:
                    meta.setdefault("pretrain_curves", {})[str(year)] = taught
            for seed in seeds_of(version):
                if CROSS.get(version, {}).get("frozen"):       # the fold's and seed's trained network of that version
                    begun = torch.load(out.parent / CROSS[version]["frozen"] / f"{year}-{seed}.pt", weights_only=True,
                                       map_location=inputs.on)
                state, curve = _fit(inputs, kind, seed, train_days, held_days, rows, labels, architecture,
                                    None if version in RESIDUAL_OF or version in NET_OF_MARKET else judged,
                                    LARGE.get(version), begun)
                network = _network(inputs.sequence.shape[2], inputs.snapshot.shape[2], architecture).to(inputs.on)
                network.load_state_dict(state)
                networks.append(network)
                curves.append(curve)
                states.append((seed, state))
                begun = None if CROSS.get(version, {}).get("frozen") else begun
                if job:
                    when = f"{year} 年" + (f" {month} 月" if month is not None else "")
                    job.update(current=f"{version}：{when}第 {seed + 1}/{len(seeds_of(version))} 個種子，保留期前 20 名多 {max(curve):+.4f}")
            # 2026-11-17: the networks are written once all seeds are fitted — written one by one, a run that
            # stopped half way left some of the old month's and some of the new, and every read scored with the mix
            for seed, state in states:
                files.save_beside(out / f"{year}-{seed}.pt", lambda path, state=state: torch.save(state, path))
            if version in MONTHLY and month is not None:
                meta["networks_for"] = f"{year}-{month:02d}"
            for column in period:
                if only_months and fp.sessions[column].isoformat() in stored:
                    continue                           # kept as it was used (above)
                live = np.flatnonzero(eligible[:, column])
                values = np.full(len(fp.symbols), np.nan, dtype=np.float32)
                if live.size:
                    pairs = np.stack([np.full(live.size, column), live], axis=1)
                    values[live] = _rank_average([inputs.score(network, pairs) for network in networks])
                stored[fp.sessions[column].isoformat()] = values
        if not train_days:
            continue
        ics, top20 = [], []
        # the report covers the months fitted so far: a month after the ones asked has no scores kept yet
        through = max(only_months) if only_months and version in MONTHLY else 12
        reported = [column for column in session_columns
                    if column in weekly and column in report_labels and fp.sessions[column].month <= through
                    and fp.sessions[column].isoformat() in stored]
        for column in reported:
            ic, gain = _top20(stored[fp.sessions[column].isoformat()], ranks[column], report_labels[column])
            if ic is not None:
                ics.append(ic)
            if gain is not None:
                top20.append(gain)
        meta["years"][str(year)] = {"train_days": len(train_days), "held_days": len(held_days), "weeks": len(top20),
                                    "ic": round(float(np.mean(ics)), 4) if ics else None,
                                    "top20_gain": round(float(np.mean(top20)), 5) if top20 else None,
                                    "held_curves": curves}
        if version in LARGE or version in CROSS or version in SEEDS_OF:
            meta["years"][str(year)]["gpu_gb"] = _peak(inputs)
            meta["years"][str(year)]["finished_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        if version in RESIDUAL_OF:
            meta["years"][str(year)]["residual"] = residual_check(
                {column: stored[fp.sessions[column].isoformat()] for column in reported}, fp.matrix(RESIDUAL_OF[version]),
                report_labels, eligible)
        _save_scores(out, stored, fp.symbols)
        meta["trained_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        files.write_text(meta_path, json.dumps(meta, ensure_ascii=False, indent=1))
        if job:
            item = meta["years"][str(year)]
            job.update(done=number + 1, total=len(order),
                       current=f"{year}：樣本外 IC {item['ic']}、前 20 名多 {item['top20_gain']}")
        if version in STOP_EARLY and year in gated:
            path = out.parent / AGAINST_OF[version] / "meta.json"
            worse = hopeless(meta, json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}, gated)
            if worse:
                meta["stopped"] = (f"{'、'.join(map(str, worse))} 沒有比 {AGAINST_OF[version]} 好，"
                                   f"{gated[0]}～{gated[-1]} 已經不可能有 {D3_COUNT} 年比較好，停在這裡")
                files.write_text(meta_path, json.dumps(meta, ensure_ascii=False, indent=1))
                break
    if all(str(year) in meta["years"] for year in gate_years(version)):      # 2026-10-29: its own gate's years
        meta["gate"] = _judge_with(fp, version, meta, out)
    files.write_text(meta_path, json.dumps(meta, ensure_ascii=False, indent=1))
    return meta


def _load_scores(folder: Path, symbols: list[str]) -> dict[str, np.ndarray]:
    """The kept scores by day, aligned to ``symbols`` (NaN for a symbol the file does not have)."""
    path = folder / "deep.npz"
    if not path.is_file():
        return {}
    stored = np.load(path, allow_pickle=False)
    where = {symbol: index for index, symbol in enumerate(stored["symbols"].tolist())}
    take = np.array([where.get(symbol, -1) for symbol in symbols])
    output = {}
    for day, values in zip(stored["days"].tolist(), stored["scores"]):
        row = np.full(len(symbols), np.nan, dtype=np.float32)
        row[take >= 0] = values[take[take >= 0]].astype(np.float32)
        output[day] = row
    return output


def _save_scores(folder: Path, kept: dict[str, np.ndarray], symbols: list[str]) -> None:
    days = sorted(kept)
    partial = folder / "deep.partial.npz"
    with open(partial, "wb") as handle:
        np.savez_compressed(handle, days=np.array(days), symbols=np.array(symbols),
                            scores=np.stack([kept[day] for day in days]).astype(np.float16) if days else np.zeros((0, 0)))
    files.replace(partial, folder / "deep.npz", wait=300.0)


def scores(fp, folder: str | Path) -> np.ndarray:
    """sessions × symbols from ``deep.npz``; the sessions after the last one kept (the forward days) scored by the
    latest year's ten networks, their ranks averaged."""
    folder = Path(folder)
    output = np.full((len(fp.sessions), len(fp.symbols)), np.nan, dtype=np.float32)
    kept = _load_scores(folder, fp.symbols)
    for day, values in kept.items():
        position = fp.index.get(date.fromisoformat(day))
        if position is not None:
            output[position] = values
    if not kept:
        return output
    last = max(kept)
    later = [position for position, day in enumerate(fp.sessions) if day.isoformat() > last and position >= LENGTH]
    saved = sorted(folder.glob("*-*.pt"))
    if later and saved:
        import torch

        from quant_platform.research.model import eligibility

        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        eligible = eligibility(fp)
        inputs = Inputs(fp, eligible, tuple(meta["features"]),
                        chips=len(meta.get("sequence") or SEQUENCE) == len(SEQUENCE), positions=later,
                        around=_around(fp, meta))
        year = max(int(path.stem.split("-")[0]) for path in saved)
        networks = []
        for path in [path for path in saved if path.stem.startswith(f"{year}-")]:
            network = _network(inputs.sequence.shape[2], inputs.snapshot.shape[2],
                               meta.get("architecture", "gru")).to(inputs.on)
            network.load_state_dict(torch.load(path, weights_only=True, map_location=inputs.on))
            networks.append(network)
        for position in later:
            live = np.flatnonzero(eligible[:, position])
            if live.size:
                pairs = np.stack([np.full(live.size, position), live], axis=1)
                output[position, live] = _rank_average([inputs.score(network, pairs) for network in networks])
    return _monthly(fp, folder, output)


def _monthly(fp, folder: Path, output: np.ndarray) -> np.ndarray:
    """2026-10-21: every session after a monthly cutoff takes that cutoff's scores (train_until); the latest cutoff
    before a session wins. A session after the scored ones is scored with that cutoff's networks."""
    target = folder / MONTHLY_DIR
    files = sorted(target.glob("*.npz")) if target.is_dir() else []
    if not files:
        return output
    for path in files:
        cutoff = date.fromisoformat(path.stem)
        stored = np.load(path, allow_pickle=False)
        where = {symbol: index for index, symbol in enumerate(stored["symbols"].tolist())}
        take = np.array([where.get(symbol, -1) for symbol in fp.symbols])
        for day, values in zip(stored["days"].tolist(), stored["scores"]):
            position = fp.index.get(date.fromisoformat(day))
            if position is None or fp.sessions[position] <= cutoff:
                continue
            row = np.full(len(fp.symbols), np.nan, dtype=np.float32)
            row[take >= 0] = values[take[take >= 0]].astype(np.float32)
            output[position] = row
    latest = date.fromisoformat(files[-1].stem)
    scored = set(np.load(files[-1], allow_pickle=False)["days"].tolist())
    missing = [position for position, day in enumerate(fp.sessions)
               if day > latest and day.isoformat() not in scored and position >= LENGTH]
    saved = sorted(target.glob(f"{latest.isoformat()}-*.pt"))
    if missing and saved:
        import torch

        from quant_platform.research.model import eligibility

        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        eligible = eligibility(fp)
        inputs = Inputs(fp, eligible, tuple(meta["features"]),
                        chips=len(meta.get("sequence") or SEQUENCE) == len(SEQUENCE), positions=missing,
                        around=_around(fp, meta))
        networks = []
        for path in saved:
            network = _network(inputs.sequence.shape[2], inputs.snapshot.shape[2],
                               meta.get("architecture", "gru")).to(inputs.on)
            network.load_state_dict(torch.load(path, weights_only=True, map_location=inputs.on))
            networks.append(network)
        for position in missing:
            live = np.flatnonzero(eligible[:, position])
            if live.size:
                pairs = np.stack([np.full(live.size, position), live], axis=1)
                output[position, live] = _rank_average([inputs.score(network, pairs) for network in networks])
    return output


def _top(scores: np.ndarray, count: int = 20) -> set[int]:
    known = np.flatnonzero(np.isfinite(scores))
    return set(known[np.argsort(-scores[known])[:count]].tolist()) if known.size >= count else set()


def diagnose(fp, models_root: str | Path, version: str = "dl-2.1.0", against: str = AGAINST) -> dict[str, object]:
    """Stage 0 of the review (§2.4; free, not a trial): per year, on the weekly samples — the two models' rank
    correlation, how many of their top 20 are the same, the top-20 gain of each and of the 50/50 rank blend, and
    the share of each model's top 20 replaced from one week to the next (what the rule's costs come from)."""
    from quant_platform.research.model import (
        HORIZON,
        _spearman,
        eligibility,
        label_block,
        sample_columns,
    )
    from quant_platform.research.model import scores as model_scores

    root = Path(models_root)
    mine, theirs = model_scores(fp, root / version), model_scores(fp, root / against)
    eligible = eligibility(fp)
    columns = sample_columns(len(fp.sessions))
    gains = label_block(fp, columns, eligible, "excess", HORIZON)
    years: dict[str, dict[str, list[float]]] = {}
    previous: dict[str, set[int]] = {}
    for slot, column in enumerate(columns):
        both = np.isfinite(mine[column]) & np.isfinite(theirs[column]) & eligible[:, column]
        if both.sum() < 50:
            continue
        a = np.where(both, mine[column], np.nan)
        b = np.where(both, theirs[column], np.nan)
        blend = (pd.Series(a).rank(pct=True) + pd.Series(b).rank(pct=True)).to_numpy() / 2
        item = years.setdefault(str(fp.sessions[column].year), {key: [] for key in (
            "correlation", "overlap", "gain_mine", "gain_theirs", "gain_blend", "turnover_mine", "turnover_theirs")})
        correlation = _spearman(a, b)
        if correlation is not None:
            item["correlation"].append(correlation)
        tops = {"mine": _top(a), "theirs": _top(b), "blend": _top(blend)}
        item["overlap"].append(len(tops["mine"] & tops["theirs"]) / 20)
        outcome = gains[slot]
        if np.isfinite(outcome[both]).sum() >= 50:
            known = both & np.isfinite(outcome)
            for name in ("mine", "theirs", "blend"):
                chosen = [row for row in tops[name] if np.isfinite(outcome[row])]
                if chosen:
                    item[f"gain_{name}"].append(float(outcome[chosen].mean() - outcome[known].mean()))
        for name in ("mine", "theirs"):
            if previous.get(name):
                item[f"turnover_{name}"].append(1 - len(tops[name] & previous[name]) / 20)
            previous[name] = tops[name]
    table = {year: {key: round(float(np.mean(values)), 4) if values else None for key, values in item.items()}
             for year, item in sorted(years.items())}
    summary = {key: round(float(np.mean([row[key] for year, row in table.items() if int(year) in GATE_YEARS
                                        and row[key] is not None])), 4)
               for key in ("correlation", "overlap", "gain_mine", "gain_theirs", "gain_blend", "turnover_mine",
                           "turnover_theirs")}
    result = {"version": version, "against": against, "development": summary, "years": table,
              "built_at": datetime.now(UTC).isoformat(timespec="seconds")}
    (root / version / "diagnostics.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def leak_check(history: Path, data, models_root: str | Path, version: str, days: list) -> dict[str, object]:
    """2026-10-17 (the cost-aware dl-2.1.0 rule grew to 3,659 萬 against 0050's 982 萬: check before believing it):
    for each day, the data cut at that day, the inputs built again from it, the networks of that day's year scoring
    the day's eligible stocks — compared stock by stock with the score kept from the full history (``deep.npz``).
    Any difference beyond the float16 the scores are kept in means the full-history score used something later."""
    import torch

    from quant_platform.research.leakcheck import truncated_panel
    from quant_platform.research.model import eligibility

    folder = Path(models_root) / version
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    results = {}
    for day in days:
        _cut, fp = truncated_panel(history, data, day)
        position = fp.index[day]
        kept = _load_scores(folder, fp.symbols).get(day.isoformat())
        eligible = eligibility(fp)
        inputs = Inputs(fp, eligible, tuple(meta["features"]), around=_around(fp, meta))
        networks = []
        for path in sorted(folder.glob(f"{day.year}-*.pt")):
            network = _network(inputs.sequence.shape[2], inputs.snapshot.shape[2],
                               meta.get("architecture", "gru")).to(inputs.on)
            network.load_state_dict(torch.load(path, weights_only=True, map_location=inputs.on))
            networks.append(network)
        live = np.flatnonzero(eligible[:, position])
        if kept is None or not networks or not live.size:
            results[day.isoformat()] = {"checked": 0, "differ": 0, "reason": "no kept score or no networks"}
            continue
        pairs = np.stack([np.full(live.size, position), live], axis=1)
        again = _rank_average([inputs.score(network, pairs) for network in networks])
        before = kept[live]
        known = np.isfinite(before)
        gap = np.abs(again[known] - before[known])
        results[day.isoformat()] = {"checked": int(known.sum()), "differ": int((gap > 2e-3).sum()),
                                    "largest_gap": round(float(gap.max()), 5) if gap.size else None,
                                    "not_kept": int((~known).sum())}
    report = {"version": version, "days": [day.isoformat() for day in days], "results": results,
              "leak": any(item["differ"] for item in results.values()),
              "built_at": datetime.now(UTC).isoformat(timespec="seconds")}
    (folder / "leakcheck.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report
