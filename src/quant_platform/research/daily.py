"""Daily-decision stock research on the recent market (roadmap S9-W02, owner's decision 2026-10-04).

The owner: a strategy can trade every trading day, not only on the monthly contribution day, and the
market of 2005 (7% price limits, call auctions, no day trading, no intraday odd lots) says little about
today. So rules here are chosen on 2015-06-01 (the ±10% limit) to 2026-09-30, are checked separately
from 2020-10-26 (continuous trading since 2020-03, intraday odd lots since 2020-10-26), and are judged
in the end by the monthly rolling forward observation (2026-10-17: each account from the day after the cutoff); data before 2015-06 is not used to choose rules.

The account is the owner's: NT$300,000 to start, NT$10,000 on the 5th of every month, everything
tradable. Every trading day after the close the rule ranks the eligible listed stocks by its factors
(price, trading and technical factors; one or several, percentile ranks added with weights, a negative
weight reverses a factor), sells a holding that fell out of its keep zone (top × keep) once it has
been held ``min_hold`` sessions (``hold="trend"``: at once unless it still closes above its 20-session
average), and buys the names that entered, at the close (the after-hours odd-lot
fill model, broker fees, 0.3% tax on stock sales). Existing positions are topped up only on
contribution days, and no order is smaller than ``min_trade``. ``core`` keeps that share of the
account in 0050. The benchmark is the same cash flow into 0050.
"""

from __future__ import annotations

import hashlib
import math
import json
import statistics
import warnings
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from quant_platform.research.actions import PAR, PAY_LAG, health_premium, whole_shares
from quant_platform.research.costs import (  # noqa: F401 - ODD_LOT_FEE_FROM is read through this module too
    ODD_LOT_FEE_FROM, ROUND_LOT_MINIMUM_FEE, CostModel, affordable_shares, fill_price,
)
from quant_platform.research.costs import order_fee as _order_fee
from quant_platform.research.history.dataset import read_series
from quant_platform.research.metrics import unit_values
from quant_platform.research.legacy_challenger import (
    BENCHMARK,
    LegacyData,
    RunResult,
    _month_starts,
    _tax_kind,
    _tick,
)
from quant_platform.research.registry import TrialRegistry
from quant_platform.research.stock_rules import FACTORS as PRICE_FACTORS
from quant_platform.research.stock_rules import (
    STANDARD_PLAN,
    UNIVERSES,
    WARMUP_YEARS,
    Panel,
    SeedPlan,
    _monthly_active,
    activity,
    curve,
    load_stock_data,
    stock_fingerprint,
)

RECENT_START = date(2015, 6, 1)      # daily price limit ±10%
REGIME_START = date(2020, 10, 26)    # continuous trading (2020-03-23) and intraday odd lots (2020-10-26)
# 2026-10-27 (使用者 10/26：2015 到 2020 和 2020 到現在交易的風氣差很多；短歷史賽道加重; 10/27：問我幹嘛): the gate's
# rolling windows are the ones starting inside the 2020-10-26 track — the first month start in it on
REGIME_WINDOWS = date(2020, 11, 1)
RECENT_END = date(2026, 10, 31)      # forward observation starts after this (2026-12-04: December's cutoff; was 9/30)
# 1.1.0 (2026-10-05): trailing stop and market filter (R7); the data version covers the chip data and
# only what the period covers (0050 and this year's ex-rights file are rewritten nightly).
# 1.2.0 (2026-10-06): inverse-volatility weights and the account's own trend filter (R7b).
# 1.3.0 (2026-10-13, 使用者：請符合市場交易規則): a stock closing at its limit-up price cannot be bought and one
# closing at its limit-down price cannot be sold (the queue on the locked side does not clear in the after-hours
# odd-lot auction); the limits are the exchange's — the reference price (the previous close, less the
# ex-rights adjustment) ± 10% (± 7% before 2015-06-01) rounded to the tick inward. When the market refuses an
# order (a locked limit or a session without a trade) the rule decides again at the next session — it ranks
# anew, as on a check day (使用者：被擋下隔天就要重新評估；漲停跌停買不到也賣不掉).
# 1.3.1 (2026-10-13; 使用者：沒賣掉的股票下市就是馬桶紙): a holding not sold before its stock is delisted is
# worth nothing — on the delisting date of the exchange's list (FinMind TaiwanStockDelisting) when the stock
# has not traded since, or IDLE_LIMIT sessions after its last trade when it never trades again and is not on
# the list; it leaves the list that day. A suspension that ends stays held and unsellable until the stock
# trades again. 1.3.0 kept a delisted stock forever as "cannot be sold", and with inverse-volatility weights
# its flat price (a volatility of about 0) drew almost the whole account onto an order that could never fill,
# so a few rules sat in cash for years: a volatility below VOL_FLOOR is now unknown (the median of the
# others). A refused order on a session without a trade is in the ledger.
# 1.4.0 (2026-10-13; 使用者：確實檢查所有交易都照台股的交易規則和機制): whole shares only — a cash dividend is
# cash on its payment date (less the health-insurance premium), a stock dividend whole new shares with the
# fraction lost (many companies keep a book-entry holder's fractions as the transfer fee), a cash capital
# increase is not subscribed (research/actions.py); a split or capital change outside the ex-rights tables
# gives whole shares, the fraction lost. The fee is charged per order part — the round lots (minimum NT$20)
# and the odd lot (the broker's odd-lot minimum, NT$20 before ODD_LOT_FEE_FROM). Execution (DailyRule
# ``execution``): "same" fills at the day's after-hours sessions (14:30; the fixed-price session is round lots
# at the close, the odd-lot auction one price near it), an order at most SAME_DAY_PARTICIPATION of the stock's
# turnover that day (both after-hours sessions together trade about 0.2–0.5% of the regular session); "next"
# — what the platform can do, its numbers coming after 15:14 — decides on the day's close and fills in the
# next session's closing auction (4–9% of the day's value), at most NEXT_DAY_PARTICIPATION. The rest is ordered
# again at the session after.
# 1.4.1 (2026-10-14 夜；使用者：到底還有哪些東西是用舊的方式？數值到底對不對？): the same rules as 1.4.0; every trained
# model retrained on the corrected data (the ex-dates on typhoon closures, 184 events, had been dropped — fake
# overnight falls in the adjusted prices the models learned from), dividend_ahead by the calendar, and every rule
# in the registry run again so no result on an older engine or an older model is left as the latest.
# 1.4.2 (2026-10-15): equal factor values share their average percentile and an equal score goes to the more
# liquid stock — both had gone by stock code (``_percentile``, ``FactorPanel.ranked``): where most stocks are
# equal (attention notices, EPS growth at its cap, exactly at the 52-week high) a later-listed code ranked higher.
# 1.4.3 (2026-10-16; 使用者：為什麼又有 20 天這種限制？好好 review 每一個機制): a rule holding by the trend sells a
# holding the session it is out of the keep zone and below its 20-session average, whatever the rule's decision days —
# a weekly rule kept such a holding until its next weekly decision (up to four more sessions); new buys still wait for
# the rule's decision days.
# 1.5.0 (2026-10-16; the mechanism audit; 使用者：好好 review 每一個機制，不要加交易所規則以外的限制):
#   * capital reductions, both exchanges (research/history/reductions.py): the shares exchanged at the official
#     ratio (whole shares) and the money back paid on the resume day — before, a reduction under 40% was a fake jump;
#   * on every decision day the idle cash (sales, dividends) tops up the picks below their target (``reinvest``);
#     before, only the contribution days did, while 0050's account reinvested every day;
#   * an order the market refused is tried again the next session alone — a refused sell sold if the rule still
#     would, a refused buy's place filled with the best the rule would buy — instead of the whole list decided again
#     (a suspended holding had turned a weekly rule into a daily one);
#   * the stop-loss, the learned exit and the market filter act every session (they had waited for decision days);
#   * a stock dividend's new shares are credited on the distribution day (PAY_LAG sessions when unknown), not the
#     ex-date; until then they count in the value but cannot be sold;
#   * the cooldown after a stop-out (``cooldown``) and whether eligibility also sells (``eligibility``) are rule
#     fields — they had been fixed in the engine;
#   * the 20-session average turnover counts a session without a trade as nothing traded (it had skipped them).
# 1.6.0 (2026-10-31, switched before the November roll; the pool runs again with it):
#   * the exchange's published daily price limits (limits_check.OFFICIAL_LIMITS: 16,091 stock-days from 2015-06
#     differ from the engine's reckoning) instead of the reckoned ones;
#   * eligibility "entry" keeps a holding in the day's ranking whatever its price, turnover and listing age
#     (ENTRY_RANKS_HELD; 使用者 2026-10-31：你帳面數字都一樣是怎樣 — it had been sold anyway in every rule without a
#     minimum hold);
#   * every run also records the money counted at each month end (RunResult.counted_months, the report's
#     counted_curve) — no decision changes.
# 1.6.1 (2026-11-02, 使用者：你抱的時間長最後賣出也是賺啊，調出個毛啊): no decision changes; a backtest is judged at
#   cut points the owner did not choose to sell at (each 1- and 3-year window's end, the cutoff), so at each of them
#   the account and 0050 are both sold that day, fees, tax and slippage paid (RunResult.sold_value) — a winner still
#   held counts at what selling it that day brings. 1.6.0 had counted only the gains already sold there (and 0050
#   whole), which dropped 3,051 of October's 3,541 passing rules from November's list, 527 of the 542 that hold
#   while above the 20-day line. The money counted (gains once sold, every loss) stays beside, and is what the forward
#   accounts' "today" is ranked by (使用者 2026-10-29).
ENGINE_VERSION = "daily-1.6.1"
# 2026-10-31 (使用者：你帳面數字都一樣是怎樣): eligibility "entry" is documented as "a holding no longer eligible is
# not sold", but the day's ranking left such a holding out, so it fell out of the keep zone and was sold anyway in
# every rule without a minimum hold (#7343 the same trades as #7024 to the yuan). From 1.6.0 a holding stays in the
# ranking whatever its price, turnover and listing age (its factors still need values); on with the 1.6.0 switch
ENTRY_RANKS_HELD = ENGINE_VERSION >= "daily-1.6.0"
SAME_DAY_PARTICIPATION = 0.001              # an order's share of the stock's turnover that session, at most
NEXT_DAY_PARTICIPATION = 0.005
# 2026-10-22 (開盤賣做不做得到): a fill in the opening auction ("open", the sells of "split"), at most this share of the
# day's value. The opening auction is about 3% of the day (median 2.8%), the closing one 4–9%, so the same cap is a
# bigger share of the opening auction (median 17.6%); the robustness check tightens it (OPEN_TIGHT), the engine keeps it.
OPEN_PARTICIPATION = NEXT_DAY_PARTICIPATION
PRICE_LIMIT_WIDENED = date(2015, 6, 1)
IDLE_LIMIT = 20             # sessions after the last trade: a stock that never trades again and is not listed
VOL_FLOOR = 1e-4            # a daily standard deviation below this is a price that did not move: unknown
RISK_FLOOR = 0.05           # weighting inverse_risk: a drop probability below this counts as this (no one pick dominates)
CLUSTERS = 15               # cluster_cap: groups of stocks that moved together, re-made every month
CLUSTER_WINDOW = 120        # cluster_cap: sessions of daily returns the grouping looks at
TREND_WINDOW = 20           # hold "trend": a holding outside the keep zone stays while above this average
# the holds that keep a holding by a state of its own price, looked at every session, without a minimum
STATE_HOLDS = ("trend", "structure")
STRUCTURE_FACTOR = "smc_structure"       # hold "structure" (2026-11-26): +1 bullish, -1 bearish, none before a break
SHADOW_WARMUP = 252         # sessions before the shadow account starts (the factors need a year)
STOP_COOLDOWN = 20          # sessions a stopped-out stock may not be bought again
ELIGIBILITY_BAND = 0.7      # eligibility "band": a holding is ineligible only under this share of the price and turnover lines
PERIOD = "recent"
TECHNICAL = {
    "ma_cross_20_60": "20 日均線高於 60 日均線的幅度（黃金交叉）",
    "rsi_14": "RSI（14 日）",
    "macd_hist": "MACD 柱狀體",
    "kd_k": "KD 的 K 值（9 日）",
    "bollinger_b": "布林通道位置 %B（20 日）",
    "breakout_55": "接近 55 日高點（突破）",
}
from quant_platform.research.chips import (
    ALERT_FACTORS,
    CHIP_FACTORS,
    CORPORATE_FACTORS,
    DEALER_FACTORS,
    DISCLOSURE_FACTORS,
    HOLDER_FACTORS,
    PAID_FACTORS,
    PLEDGE_FACTORS,
    ISSUANCE_FACTORS,
    EVENT_FACTORS,
    LENDING_FACTORS,
    SHORT_FACTORS,
    ChipStore,
)
from quant_platform.research.fundamentals import (
    BALANCE_FACTORS, CASH_FACTORS, EARNINGS_FACTORS, STATEMENT_FACTORS, CashStore, FundamentalStore,
)
from quant_platform.research.filings import ORDER_FACTORS, OrderStore          # 2026-12-11: contract liabilities

# 2026-10-06: five quarterly statement factors (research/fundamentals.py), dated by the filing deadline
# 2026-10-10 (Taiwan-quant review, reports/台股量化 開源專案與實證.md): three trend-quality measures over the
# 12 months before the last one (sessions -251..-21): how continuous the move was (Da, Gurun & Warachka
# 2014), the part earned inside the trading day (Taiwan: intraday momentum persists, overnight reverses),
# and the part not shared with the stock's industry (residual momentum, Blitz et al. 2011).
TREND_QUALITY = {
    "fip_12": "趨勢連續性（12 個月扣最近 1 個月：上漲日比例減下跌日比例，依方向）",
    "imom_12": "日內動能（12 個月扣最近 1 個月：開盤到收盤的累積報酬）",
    "resid_mom_12": "產業殘差動能（12 個月扣最近 1 個月：扣掉同產業平均後的累積報酬÷其標準差）",
}
QUALITY_WINDOW, QUALITY_SKIP = 231, 21
# 2026-10-13 (全面研究「之後再試」第 3 項): five new price-and-volume factors from the review — how often the
# stock set a 52-week high lately, where the close sits in its 60-session range, calmness after the market's
# share (idiosyncratic), price-volume correlation (low is better in A-share research) and the overnight part
# of the last year's move reversed (Taiwan: overnight momentum reverses). Not model features (a later model
# version would add them on purpose).
RAW_V2 = {
    "high_52w_count_60": "近 60 日創 52 週新高的次數",
    "range_position_60": "收盤在 60 日高低區間的位置",
    "low_ivol_60": "特質波動低（60 日，扣掉大盤）",
    "low_pv_corr_20": "量價相關低（20 日報酬與成交值變化的相關，反向）",
    "overnight_reversal_12": "隔夜反轉（12 個月扣最近 1 個月：開盤跳空的累積報酬，反向）",
}
# 2026-10-20 (使用者：持續優化每一個策略): the industry family, never tested — Taiwan's market moves by sectors
# (shipping 2021, AI servers 2023-24). Industry momentum (Moskowitz & Grinblatt 1999): the equal-weighted log return
# of the stock's industry over 6 months and over the last month (an industry's last month continues where a single
# stock's reverses); and the laggard within its industry (Hou 2007: an industry's news reaches some members later):
# the industry's last week minus the stock's own. Today's classification applied to history (as the industry cap
# and resid_mom_12 do); an unclassified stock, or an industry with fewer than INDUSTRY_LEAST stocks trading that day,
# has none. Not model features (a later model version would add them on purpose).
INDUSTRY_FACTORS = {
    "industry_mom_6": "產業動能（同產業股票過去 6 個月的平均報酬）",
    "industry_mom_1": "產業短期動能（同產業股票過去 1 個月的平均報酬）",
    "industry_laggard_5": "同產業落後補漲（同產業過去 1 週平均報酬減這檔自己的）",
}
INDUSTRY_WINDOWS = {"industry_mom_6": 126, "industry_mom_1": 21, "industry_laggard_5": 5}
INDUSTRY_LEAST = 5
# 2026-10-14 (使用者：因子裡面有考慮到時間的部分嗎？): the calendar and event-time family, never tested before —
# a stock's own same-calendar-month seasonality (Heston & Sadka 2008), the run-up to an announced ex-dividend date,
# and the investment trusts' quarter-end window dressing. Each uses only what was known at the session: earlier
# years, announcements made before it (the next session, as most come after the close), yesterday's chip data and
# the exchange's published calendar. Not model features.
TIME_FACTORS = {
    "season_month": "同月份季節性（這檔股票以前每年同一個月的平均報酬，至少 2 年）",
    "dividend_ahead": "即將除息（已公告、28 天內除息的現金股利殖利率）",
    "trust_quarter_end": "投信季底作帳（季底前 20 個交易日的投信買超；季初 10 個交易日反向）",
}
DIVIDEND_AHEAD = 28                         # calendar days before an announced ex-dividend date (about 20 sessions):
                                            # dates only, so the value does not depend on sessions after the day
QUARTER_RUN_UP, QUARTER_AFTER = 28, 14      # calendar days: about 20 sessions before a quarter's end, 10 after


def quarter_weights(sessions) -> np.ndarray:
    """trust_quarter_end's sign per session, from the calendar alone: +1 in the last QUARTER_RUN_UP days of March,
    June, September and December, -1 in the first QUARTER_AFTER days of the next month, 0 otherwise."""
    import calendar

    weights = np.zeros(len(sessions))
    for index, day in enumerate(sessions):
        if day.month in (3, 6, 9, 12):
            last = date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])
            if (last - day).days < QUARTER_RUN_UP:
                weights[index] = 1.0
        elif day.month in (1, 4, 7, 10) and day.day <= QUARTER_AFTER:
            weights[index] = -1.0
    return weights
FACTOR_LABELS = {**PRICE_FACTORS, **TECHNICAL, **CHIP_FACTORS, **STATEMENT_FACTORS, **EVENT_FACTORS, **TREND_QUALITY,
                 **RAW_V2, **TIME_FACTORS, **SHORT_FACTORS, **ALERT_FACTORS, **LENDING_FACTORS, **CORPORATE_FACTORS,
                 **ISSUANCE_FACTORS, **DEALER_FACTORS, **DISCLOSURE_FACTORS, **PLEDGE_FACTORS, **INDUSTRY_FACTORS,
                 **HOLDER_FACTORS, **PAID_FACTORS}
# R15 stage B (2026-10-06): scores from a model trained on the factors above (research/model.py).
MODEL_FACTORS = {"ml_gbm": "機器學習綜合分數（30 個因子、排名標籤、逐年滾動訓練）",
                 "ml_gbm_excess": "機器學習綜合分數（30 個因子、超額報酬標籤、逐年滾動訓練）",
                 "ml_gbm_statements": "機器學習綜合分數（35 個因子含財報、超額報酬標籤、逐年滾動訓練）",
                 "ml_gbm_60": "機器學習綜合分數（35 個因子含財報、之後 60 個交易日超額報酬標籤、逐年滾動訓練）",
                 "ml_gbm_quality": "機器學習綜合分數（36 個因子含財報與趨勢品質、不含月營收、超額報酬標籤、逐年滾動訓練）",
                 "ml_gbm_ens": "機器學習集成（多種子提升樹、前五分之一分類器、脊迴歸、60 日標籤，36 個因子、逐年滾動訓練）",
                 "ml_tech_ens": "技術模型（同樣的集成，只用 20 個價量技術因子、逐年滾動訓練）",
                 "ml_gbm_ext": "機器學習集成 G（同模型 F 的集成，特徵加上後來的借券、注意處置、借券費率、股利與現增、股本、自營商因子，不含月營收）",
                 "ml_gbm_h": "機器學習集成 H（模型 G 的集成，特徵再加上內部人申報賣股與庫藏股買回）",
                 "ml_gbm_i": "機器學習集成 I（模型 H 再加上集保股權分散的 4 個因子）",
                 "ml_deep2_holders": "深度學習第二版・前一成（特徵用模型 I 的，含集保股權分散）",
                 "ml_gbm_j": "機器學習集成 J（模型 I 再加上融資維持率、不限用途借貸、鉅額交易）",
                 "ml_gbm_k": "機器學習集成 K（全部付費資料：再加上八大行庫、券商集中度、當沖、融資成本）",
                 "ml_gbm_l": "機器學習集成 L（模型 K 的特徵，近年的訓練樣本加重：每 3 年權重減半）",
                 "ml_gbm_m": "機器學習集成 M（模型 K 的特徵，加上市場狀態：大盤趨勢、波動、上漲家數、報酬分散、融資維持率）",
                 "ml_gbm_o": "機器學習集成 O（模型 M 再加上季報盈餘驚喜、盈餘加速、盈餘連續成長）",
                 "ml_gbm_p": "機器學習集成 P（模型 O 再加上付費分點：跟著「買了會漲」的分點）",
                 "ml_gbm_q": "機器學習集成 Q（模型 K 的特徵，學扣掉跟大盤連動之後的報酬：不靠大盤漲）",
                 "ml_gbm_r": "機器學習集成 R（模型 Q 拿掉 FinMind 付費資料的 9 個特徵：不續約也能跑）",
                 "ml_gbm_s": "機器學習集成 S（模型 K 的做法，用上市加上櫃一起訓練、只替上市股打分數）",
                 "ml_gbm_u": "機器學習集成 U（模型 K 的特徵，學扣掉「大盤下跌日的連動」之後的報酬：跌的時候不跟著跌）",
                 "ml_gbm_x": "機器學習集成 X（模型 U 的學法，加上美國那一邊的 4 個特徵：費半連動、景氣過熱個數、VIX、2 年期殖利率變化）",
                 "ml_gbm_y": "機器學習集成 Y（模型 X 拿掉付費資料的 9 個特徵，加上帶方向的成交量與投信連買天數：不續約也能跑）",
                 "ml_gbm_y_base": "模型 Y 拿掉兩個新訊號（只拿來量，不做規則）",
                 "ml_gbm_z": "機器學習集成 Z（只用免費資料；學得最差的一半週數加倍學）",
                 "ml_gbm_v": "機器學習集成 V（模型 K 的特徵，加上美國那一邊的 12 個：費半連動、美股同業動能與差距、利率與美元敏感度，以及費半、VIX、殖利率、美元、景氣過熱六個大盤狀態）",
                 "ml_gbm_t": "機器學習集成 T（模型 K 的特徵，加上 11 月新量的 16 個因子：連動、偏態、處分效果、資產成長、現金流量表、存貨與應收）",
                 "ml_gbm_w": "機器學習集成 W（模型 K 的特徵，加上 SMC 的 9 個讀數：結構突破、空翻多、訂單塊與缺口回測、掃低回收、折價區、完整進場、日線與週線的結構）",
                 "ml_gbm_q_nolong": "模型 Q 拿掉長歷史的 5 個付費特徵（融資維持率、借貸、鉅額；只拿來量，不做規則）",
                 "ml_gbm_q_noshort": "模型 Q 拿掉短歷史的 4 個付費特徵（主力集中度、八大行庫、隔日沖；只拿來量，不做規則）",
                 "ml_gbm_q_nobranch": "模型 Q 只拿掉「隔日沖少」（分點資料涵蓋範圍偷看未來的那個特徵；只拿來量，不做規則）",
                 "ml_deep_direct": "深度學習直接強化學習（深度學習第二版的網路，直接學扣掉換股成本後的組合報酬）",
                 "ml_gbm_ext_monthly": "機器學習集成 G・每月重訓（同模型 G，每個月只用之前結束的標籤重新訓練）",
                 "ml_deep2_riskadj": "深度學習第二版・學以波動調整的前一成（不靠挑高波動股）",
                 "ml_deep2_monthly": "深度學習第二版・前一成，每月重新訓練（每個月只用之前結束的標籤，10 個種子）",
                 "ml_tech_deep": "技術分析機器人第三版（深度學習第二版・前一成，只看價量：60 日價量序列＋20 個技術因子＋大盤狀態）",
                 "ml_tech_deep_r": "技術分析機器人第四版（同第三版只看價量的深度學習，門檻改看 2021～2025）",
                 "ml_tech_resid": "技術分析機器人第七版（只看價量的深度學習，學深度學習第二版・前一成沒解釋到的超額）",
                 "ml_deep2_r": "深度學習第二版（Huber＋ListNet 損失，dl-2.0.0 原樣，門檻改看 2021～2025）",
                 "ml_deep2_wide_r": "深度學習第二版・前一成（訓練加上上櫃與小型股，dl-2.2.0 原樣，門檻改看 2021～2025）",
                 "ml_deep2_riskadj_r": "深度學習第二版・學以波動調整的前一成（dl-2.4.0 原樣，門檻改看 2021～2025）",
                 "ml_deep2_holders_r": "深度學習第二版・前一成（特徵用模型 I 的、含集保，dl-2.7.0 原樣，門檻改看 2021～2025）",
                 "ml_deep2_net": "深度學習第二版・前一成（學扣掉跟大盤連動之後的報酬：不靠大盤漲）",
                 "ml_deep2_netz": "深度學習第二版・前一成（學扣掉大盤連動、再除以個股自己波動的報酬：不靠大盤漲、也不靠波動大）",
                 "ml_deep3_r": "深度學習第三版（同一天的股票互相比較的注意力，dl-3.0.0 原樣，門檻改看 2021～2025）",
                 "ml_deep5": "深度學習第五版・大型 Transformer（寬 256、6 層、492 萬個參數；輸入與學法同第二版・前一成）",
                 "ml_deep5_wide": "深度學習第五版・大型 Transformer 加大（寬 384、8 層、1,457 萬個參數；輸入與學法同第二版・前一成）",
                 "ml_deep5_fine": "深度學習第五版之二・大型 Transformer 一輪看四次保留期（寬 256、6 層；和第五版同一個網路，只改什麼時候停）",
                 "ml_deep7": "深度學習第七版・每檔股票看得到當天整個市場（深度學習第二版加上一個跨股票的修正；上市加上櫃當背景）",
                 "ml_deep7_resid": "深度學習第七版之二・深度學習第二版固定不動，跨股票的修正只學剩下的",
                 "ml_deep2_again": "量測用：深度學習第二版同樣種子重跑一次（不給規則用）",
                 "ml_deep2_seeds": "量測用：深度學習第二版換 10 個種子（不給規則用）",
                 "ml_deep2_ic": "深度學習第二版・直接學每天的排序相關（網路與輸入同第二版・前一成，只換損失）",
                 "ml_deep2_scattered": "深度學習第二版・保留期分散在各年（同第二版・前一成，只換挑訓練輪數的日子）",
                 "ml_deep6": "深度學習第六版・先預訓練的大型 Transformer（寬 256、6 層；先用上市加上櫃的序列自己學，再學選股）",
                 "ml_deep": "深度學習（GRU 讀每檔最近 40 個交易日的報酬、成交值與 12 個因子名次，逐年滾動訓練）",
                 "ml_deep2": "深度學習第二版（GRU 讀 60 個交易日的價量與籌碼 z 分數＋當天因子快照與大盤狀態；標籤 20 日超額報酬，損失 Huber＋偏重前段的 ListNet；10 個種子）",
                 "ml_deep2_top": "深度學習第二版・前一成（同上，學「之後 20 日是否在當天前 10%」；10 個種子）",
                 "ml_deep3": "深度學習第三版（同第二版・前一成，加上同一天的股票互相比較的注意力層與大盤狀態閘門；10 個種子）",
                 "ml_deep2_wide": "深度學習第二版・前一成（訓練加上上櫃與小型股：所有正常交易的股票；打分仍只在合格上市股裡排）",
                 "dl_risk": "深度學習風險（未來 20 個交易日內跌 15% 以上的機率，越高越危險；當濾網用，不拿來選股）",
                 "dl_risk2": "深度學習風險第二版（20 日內跌超過自己平常波動 2 倍的機率；只在同樣波動與動能的股票之間比，當濾網用）"}
RISK_VETO_SHARE = 0.10      # risk_veto dl1: no new buy in the day's top tenth of drop risk
RISK_EXIT_SHARE = 0.05      # risk_veto dl1x: a holding in the top twentieth is sold that session
# 2026-10-10 (使用者：純技術分析的 RL 機器人): research/tech_rl.py — sees only price and volume.
TECH_FACTORS = {"rl_tech": "技術分析 RL 機器人：沒持有時想進場的機率（只看價格與成交量）",
                "rl_tech_weekly": "技術分析 RL 機器人（每週決策版）：沒持有時想進場的機率（只看價格與成交量）"}
TECH_FACTOR_VERSION = {"rl_tech": "tech-rl-1.0.0", "rl_tech_weekly": "tech-rl-1.1.0"}
TECH_EXITS = {"tech1": "rl_tech", "tech2": "rl_tech_weekly"}          # exit_model -> the robot's score
# 2026-10-11: every T0 candidate votes (research/consensus.py; members frozen per version)
CONSENSUS_FACTORS = {"t0_consensus": "T0 共識分數（25 個 T0 候選各自排名的百分位平均，一個策略一票）",
                     "dev_consensus": "開發期共識分數（180 個搜尋最後名單、只用 2015-06～2020-09 挑出，百分位平均）"}
# 2026-10-14 (使用者：因子裡面有考慮到時間的部分嗎？): which factors to use, decided by their realised record over the
# last year (research/factor_timing.py) — factor momentum. Built from the rule factors; not itself a model feature.
META_FACTORS = {"factor_momentum": "因子動能（最近一年已實現表現最好的 5 個因子的平均百分位，每天重選）",
                # the technical robot's second design (research/rl_timing.py) and its two yardsticks
                "rl_timing": "技術 RL 機器人 2.0（每 20 個交易日決定 20 個技術因子的權重，永遠滿倉）",
                "tech_equal": "20 個技術因子平均（機器人 2.0 的對照）",
                "tech_momentum": "技術因子動能（20 個技術因子中最近一年最強的 5 個；機器人 2.0 的對照）",
                "rl_all": "RL 機器人 2.1（每 20 個交易日決定全部因子與模型分數的權重，永遠滿倉）",
                "all_equal": "全部因子與模型分數平均（機器人 2.1 的對照）",
                "rl_blocks": "RL 機器人 3.0（每 20 個交易日決定 8 個強訊號區塊的權重，驗證沒贏平均就不押）",
                "block_equal": "8 個強訊號區塊平均（機器人 3.0 的對照）",
                "rl_worst": "反向 RL 機器人（同 3.0 的 8 個區塊，學著賠最多；趣味與檢查）",
                "rl_rolling": "RL 機器人 3.1（8 個槽位，每年只用那年以前的資料挑各槽位最強的因子，再由機器人決定權重）",
                "rolling_equal": "8 個逐年挑選的槽位平均（機器人 3.1 的對照）",
                "rl_rolling32": "RL 機器人 3.2（9 個槽位：3.1 的槽位、模型槽加入模型 G 與深度學習、再加跌市穩槽；每年只用那年以前的資料挑因子，機器人決定權重）",
                "rolling32_equal": "9 個逐年挑選的槽位平均（機器人 3.2 的對照）",
                "rl_rolling33": "RL 機器人 3.3（同 3.2；2018 以前沒有紀錄可學的年份用 9 個槽位平均，不空手）",
                "rl_rolling34": "RL 機器人 3.4（只決定三個角色的權重：深度學習進攻、趨勢因子、跌市穩防守）",
                "rolling34_equal": "三個角色平均（機器人 3.4 的對照）",
                "rolling33_equal": "9 個逐年挑選的槽位平均，2015-06 起（機器人 3.3 的對照）",
                "rl_rolling35": "RL 機器人 3.5（3.3 的槽位加上付費資料：集保籌碼、融資與借貸兩個槽位，模型槽加模型 I、J）",
                "rolling35_equal": "11 個逐年挑選的槽位平均，2015-06 起（機器人 3.5 的對照）",
                "rl_free": "RL 機器人 4.0 的每檔比重（每天自己決定買哪些、各多少、留多少現金；只受交易所規則限制）",
                "rl_free41": "RL 機器人 4.1 的每檔比重（同 4.0，訓練帳戶是 30 萬＋每月 1 萬、最低手續費、整股）",
                # 2026-10-20 (使用者：LLM 能不能做成交易 agent): the LLM trader's daily choice and its mechanical twin
                # (research/llm_trader.py), forward only
                "llm_trader": "LLM 交易員每天收盤後的選擇（從 #5163 三個子帳戶的前 20 名挑，隔天收盤成交）",
                "llm_control": "LLM 交易員的對照組（同樣的候選，固定規則：留下仍在候選的持股，依名次補滿）",
                # 2026-11-19 (使用者：做一個選股的 AI agent): the agent's daily choice and its twin
                # (research/llm_agent.py), forward only
                "llm_agent": "AI 選股代理人每天收盤後的選擇（自己查大盤、規則共識、因子、連動、新聞與自己的日誌，隔天收盤成交）",
                "llm_agent_control": "AI 選股代理人的對照組（過門檻規則共同挑得最多的股票，留下仍在其中的持股）"}
# 2026-10-20 (使用者：持續優化每一個策略; the factor correlations: the deep model's score ran −0.70 with low volatility
# and +0.63 with the predicted drop): a model's score ranked within its volatility tenth of the day — what it says beyond
# picking volatile stocks (factor neutralization). Not a model feature (not in FACTOR_LABELS).
NEUTRAL_FACTORS = {"ml_deep2_volneutral": "深度學習第二版前一成・同波動組內排名（去掉挑高波動的成分）"}
NEUTRAL_OF = {"ml_deep2_volneutral": "ml_deep2_top"}
# 2026-11-19 (docs/research/results.md「連動因子」): a stock's beta to the market over 250 sessions, and over the
# sessions the market fell — the rules that held up from 9/1 were the low-beta ones and no signal said so. Rule
# factors outside FACTOR_LABELS (as the earnings family): no model, robot or earlier search list changes.
BETA_FACTORS = {"low_beta_250": "對大盤連動低（250 日 beta，反向）",
                "low_down_beta_250": "大盤下跌日連動低（250 日內大盤下跌那些天的 beta，反向）"}
BETA_WINDOW, BETA_LEAST, DOWN_LEAST = 250, 200, 60
# 2026-10-28: EARNINGS_FACTORS (fundamentals.py) are rule factors but not in FACTOR_LABELS, whose list the models,
# the robots, factor momentum and the searches are built from
RULE_FACTORS = {**FACTOR_LABELS, **MODEL_FACTORS, **TECH_FACTORS, **CONSENSUS_FACTORS, **META_FACTORS, **NEUTRAL_FACTORS,
                **EARNINGS_FACTORS, **BETA_FACTORS, **BALANCE_FACTORS, **CASH_FACTORS, **ORDER_FACTORS}


# 2026-11-20 (使用者：繼續 其他方法研究; docs/research/results.md「新方法：處分效果、扣連動的殘差動能、流動性、配對、偏態」):
# five factors from the literature that none of the platform's measured. Rule factors outside FACTOR_LABELS (as the
# beta and earnings families): no model, robot or earlier search list changes.
BEHAVIOR_FACTORS = {
    "cgo_250": "資本利得懸置（處分效果，Grinblatt-Han 2005：收盤價比成交量加權的平均持有成本高多少）",
    "beta_resid_mom_12": "扣大盤連動的殘差動能（Blitz-Huij-Martens 2011：12 個月扣最近 1 個月，扣掉 beta×大盤後的累積報酬÷標準差）",
    "illiquidity_60": "流動性差（Amihud 2002：60 日平均每百萬元成交的漲跌幅）",
    "pair_gap_20": "落後配對股（Gatev-Goetzmann-Rouwenhorst 2006 配對交易的買方：比同產業走勢最像的那檔近 20 日落後多少）",
    "low_iskew_250": "特質偏態低（Boyer-Mitton-Vorkink 2010：250 日扣大盤後日報酬的偏態，反向）",
    # 2026-11-20: the strength analysis found it reversed in Taiwan (the top fifth -5.1% a year): the other way round
    "high_iskew_250": "特質偏態高（250 日扣大盤後日報酬的偏態；台灣 2015 年起偏態高的反而多賺，和美國文獻相反）",
    # 2026-11-20 (使用者：繼續，還有什麼): Taiwan's forced short covering before an ex-dividend date — the short sellers
    # must buy back before the book closes; a stock with many shorts and an announced ex-date close ahead
    "short_cover_ahead": "融券強制回補前（已公告除息、除息日在 7～28 天後：融券餘額÷近 20 日平均成交張數＝幾天的量才補得完，沒有的是 0）",
}
# 2026-11-21 (docs/research/results.md「投機的特徵反過來用」, written before the run): in the strength table of 11/20
# the bottom fifth of these was ahead of the average stock after 2020-10 (by 4.9 to 10.5 points a year), as the
# skewness was; each is its factor the other way round (the negation), so it ranks the stocks its factor avoids first
REVERSED_OF = {"high_vol_60": "low_volatility_60", "momentum_1m": "reversal_1", "momentum_1w": "reversal_5d",
               "industry_leader_5": "industry_laggard_5", "high_max_20": "low_max_return", "high_ivol_60": "low_ivol_60",
               "high_day_trade_20": "low_day_trade_20"}
REVERSED_FACTORS = {
    "high_vol_60": "波動大（60 日日報酬的標準差高；台灣 2015 年起波動最大的五分之一反而多賺）",
    "momentum_1m": "近 1 個月漲幅大（短線強勢；台灣近 1 個月漲最多的五分之一多賺，和美國的短期反轉相反）",
    "momentum_1w": "近 1 週漲幅大（短線強勢；漲跌幅限制下價格延遲反應、之後繼續走）",
    "industry_leader_5": "比同產業強（這檔近 1 週報酬減同產業平均）",
    "high_max_20": "近 1 個月最大單日漲幅高（飆股）",
    "high_ivol_60": "特質波動大（60 日扣大盤後的波動高）",
    "high_day_trade_20": "當沖比例高（20 日）",
}
# 2026-12-11 (使用者：再繼續尋找其他方向…國外論壇有沒有人在做; docs/research/results.md「上網找的新方向第一批」, written
# before the run): five readings found in the literature and practitioners' write-ups that none of the platform's
# measured. Rule factors outside FACTOR_LABELS: no model, robot or earlier search list changes.
FLOW_FACTORS = {
    "signed_volume_120": "帶方向的成交量（Yang-Chu-Ko-Lee 2018 持續過度反應：120 日內上漲日成交值減下跌日成交值，除以總成交值）",
    "hot_momentum_20": "週轉高的近月強勢（Medhat-Schmeling 2022：近 20 日報酬 ×（20 日週轉率在全市場的名次，最高 +1、最低 −1））",
    "trust_streak_10": "投信連續買超天數（到前一個交易日為止連續幾天買超，最多算 10 天）",
    "foreign_streak_10": "外資連續買超天數（到前一個交易日為止連續幾天買超，最多算 10 天）",
    "disposition_late": "處置後半段（已公告的處置期間過了一半、還沒到最後一天：第幾次處置，其餘是 0）",
}
STREAK_CAP = 10
SHORT_COVER_FROM, SHORT_COVER_TO = 28, 7       # calendar days before the ex-date: the window before the last covering day
CGO_WARMUP = 250             # sessions of a stock's own history before its reference price counts
PAIR_WINDOW, PAIR_LEAST, PAIR_GAP = 250, 200, 20


def buying_streak(net: np.ndarray, cap: int = STREAK_CAP) -> np.ndarray:
    """sessions × symbols: how many sessions in a row, ending at each row, the net buying was above zero (at most
    `cap`); NaN where the net buying is not known."""
    bought = np.where(np.isfinite(net), net > 0, False)
    streak = np.zeros(net.shape)
    for position in range(net.shape[0]):
        before = streak[position - 1] if position else 0.0
        streak[position] = np.where(bought[position], np.minimum(before + 1, cap), 0.0)
    return np.where(np.isfinite(net), streak, np.nan)


def reference_prices(prices: np.ndarray, share: np.ndarray, warmup: int = CGO_WARMUP) -> np.ndarray:
    """sessions × symbols: Grinblatt and Han's reference price before each session — RP(t) = V(t-1) P(t-1) +
    (1 - V(t-1)) RP(t-1), V the share of the company traded that session (0..1): what the holders paid on average,
    each day's buyers replacing that share of them. NaN until ``warmup`` sessions of the stock's prices."""
    reference = np.full(prices.shape, np.nan)
    current = np.full(prices.shape[1], np.nan)
    seen = np.zeros(prices.shape[1])
    for t in range(prices.shape[0]):
        reference[t] = np.where(seen >= warmup, current, np.nan)
        price = prices[t]
        known = np.isfinite(price)
        fresh = known & np.isnan(current)
        moved = known & ~fresh
        traded = np.clip(np.nan_to_num(share[t], nan=0.0), 0.0, 1.0)
        current = np.where(fresh, price, current)
        current = np.where(moved, traded * price + (1 - traded) * current, current)
        seen += known
    return reference


def pair_gaps(log_returns: np.ndarray, groups: dict[str, list[int]], month_starts: list[int],
              window: int = PAIR_WINDOW, least: int = PAIR_LEAST, gap: int = PAIR_GAP) -> np.ndarray:
    """sessions × symbols: how far each stock's last ``gap`` sessions trail its pair's, in units of that gap's usual
    size — the pair being, from each month's first session, the stock of its industry whose daily returns moved most
    like its own over the ``window`` sessions before (at least ``least`` of them both). NaN without a pair."""
    import pandas as pd

    sessions, symbols = log_returns.shape
    output = np.full((sessions, symbols), np.nan)
    summed = pd.DataFrame(log_returns).rolling(gap, min_periods=gap).sum().to_numpy()
    bounds = list(month_starts) + [sessions]
    for start, end in zip(bounds, bounds[1:]):
        if start < window:
            continue
        past = log_returns[start - window:start]
        for columns in groups.values():
            if len(columns) < 2:
                continue
            block = pd.DataFrame(past[:, columns])
            corr = block.corr(min_periods=least).to_numpy().copy()        # pandas may hand back a read-only view
            np.fill_diagonal(corr, np.nan)
            for place, column in enumerate(columns):
                row = corr[place]
                if not np.isfinite(row).any():
                    continue
                other = columns[int(np.nanargmax(row))]
                spread = past[:, column] - past[:, other]
                size = np.nanstd(spread) * np.sqrt(gap)
                if not np.isfinite(size) or size <= 0:
                    continue
                output[start:end, column] = (summed[start:end, column] - summed[start:end, other]) / size
    return -output


RULE_FACTORS.update(BEHAVIOR_FACTORS)          # 2026-11-20: rule factors too
# 2026-11-28 (docs/research/results.md「滾動共識名單」, written before the run; research/rolling_vote.py): how many of
# the month's 20 to-date-best rules hold the stock at the month's end — the voters chosen again every month
ROLLING_VOTE_FACTORS = {"rolling_consensus": "滾動共識票數（每月底照到當時為止累計最好重選 20 個規則，實際持有這檔股票的有幾個）"}
RULE_FACTORS.update(ROLLING_VOTE_FACTORS)
RULE_FACTORS.update(REVERSED_FACTORS)          # 2026-11-21
RULE_FACTORS.update(FLOW_FACTORS)              # 2026-12-11
from quant_platform.research.llm_factors import LLM_FACTORS  # noqa: E402 - 2026-12-13
RULE_FACTORS.update(LLM_FACTORS)               # 2026-12-13: written by a language model
from quant_platform.research.us_factors import US_FACTORS, US_FEATURES  # noqa: E402 - 2026-11-21: read from the US side

RULE_FACTORS.update(US_FACTORS)
from quant_platform.research.smc import SMC_FACTORS, SMC_V2  # noqa: E402 - 2026-11-22: the candles' highs and lows

RULE_FACTORS.update(SMC_FACTORS)
RULE_FACTORS.update(SMC_V2)                    # 2026-11-25: the structure as a state, the weekly structure


def rolling_beta(returns: pd.DataFrame, market: pd.Series, window: int = BETA_WINDOW, least: int = BETA_LEAST,
                 down_only: bool = False, down_least: int = DOWN_LEAST) -> pd.DataFrame:
    """sessions × symbols: each stock's beta to ``market`` over the ``window`` sessions to the session (both day
    returns; at least ``least`` of the stock's). ``down_only``: over the sessions of the window the market fell (at
    least ``down_least`` of them)."""
    market = pd.Series(np.asarray(market, dtype=float), index=returns.index)
    if down_only:
        fell = market < 0
        returns = returns.where(fell, axis=0)
        market = market.where(fell)
        least = down_least
    both = returns.notna() & market.notna().to_numpy()[:, None]
    stock = returns.where(both)
    index = pd.DataFrame(np.where(both, market.to_numpy()[:, None], np.nan), index=returns.index, columns=returns.columns)
    count = both.astype(float).rolling(window, min_periods=1).sum()
    mean_s = stock.rolling(window, min_periods=1).mean()
    mean_m = index.rolling(window, min_periods=1).mean()
    cross = (stock * index).rolling(window, min_periods=1).mean()
    square = (index ** 2).rolling(window, min_periods=1).mean()
    variance = square - mean_m ** 2
    beta = (cross - mean_s * mean_m) / variance.where(variance > 0)
    return beta.where(count >= least)
WINDOWS = {"1y": 12, "3y": 36}


class DailyRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=80)
    # factor -> weight; negative reverses. 2026-10-21: up to 5 — the second large scan searched sets of five and its
    # stage 2 stopped turning them into rules (19 hours of stage 1 kept, stage 2 run again)
    factors: dict[str, float] = Field(min_length=1, max_length=5)
    top: int = Field(default=20, ge=3, le=50)
    check: Literal["daily", "weekly", "monthly", "revenue"] = "daily"    # revenue: after the 10th (2026-10-10)
    # 2026-12-11 (docs/research/results.md「星期幾決策差多少」): a weekly rule decides on the week's first session from
    # this weekday on (0 Monday, the rule of every result so far; left out of the hash); none left that week, no decision
    check_day: int = Field(default=0, ge=0, le=4)
    keep: int = Field(default=3, ge=1, le=5)
    min_hold: int = Field(default=20, ge=0, le=250)                 # sessions
    core: float = Field(default=0.0, ge=0.0, le=0.9)                # share of the account in 0050
    min_trade: float = Field(default=1_000.0, ge=0)
    min_price: float = Field(default=10.0, ge=0)
    min_turnover: float = Field(default=20_000_000, ge=0)
    min_history: int = Field(default=252, ge=20, le=504)
    # At most this share of the picks from one industry (2026-10-04: a trend rule bunched into passive
    # components and fell 41% in a month); 0 = no limit. Left out of the hash at 0.
    industry_cap: float = Field(default=0.0, ge=0.0, le=1.0)
    # 2026-10-17 (docs/research_dl_exits_review.md R2): at most this share of the picks from one group of stocks that
    # moved together — each month the eligible stocks are split into CLUSTERS groups by their last 120 sessions'
    # return correlation (FactorPanel.cluster), on top of the industry cap; 0 = off, left out of the hash.
    cluster_cap: float = Field(default=0.0, ge=0.0, le=1.0)
    # R6 (2026-10-05): "all" ranks the TPEx stocks too. Left out of the hash when "twse".
    universe: Literal["twse", "all"] = "twse"
    # R7 (2026-10-05), risk controls, left out of the hash when off. stop_loss: sell a holding whose
    # adjusted close falls this far below its highest since it was bought, and do not buy it back for
    # STOP_COOLDOWN sessions. market_filter "taiex_200": no stocks while TAIEX closes below its
    # 200-session average (the 0050 core stays; contributions wait in cash). 2026-10-24 (research_method §7「空頭減碼
    # 檢驗」): "taiex_10m" / "taiex_12m" decide on each month's last session and keep it to the next — TAIEX below the
    # average of its last 10 month-end closes (Faber 2007), or below its close 12 month-ends before (Antonacci 2014).
    # "taiex_200s" (2026-10-24, 空頭減碼第二版): out only while TAIEX is below its 200-session average and that average is
    # lower than MARKET_SLOPE sessions before — a correction inside a rising trend does not sell everything.
    stop_loss: float = Field(default=0.0, ge=0.0, le=0.5)
    # 2026-11-27 (SMC 第五版, docs/research/results.md, written before the run): "taiex_smc" = no stocks while TAIEX's
    # own daily SMC structure is bearish (its last break was a close below a swing low)
    market_filter: Literal["none", "taiex_200", "taiex_10m", "taiex_12m", "taiex_200s", "taiex_smc"] = "none"
    # R7b (2026-10-06), risk controls that look at the holdings themselves, left out of the hash when
    # off. weighting "inverse_vol": each pick's target in proportion to 1 / its 60-session volatility
    # (the calmer, the more money) instead of equal amounts. account_filter "own_200": while this rule's
    # own stock account (the same rule with no core and no filter, the "shadow") is below its
    # 200-session average value, the stock part is held in 0050 instead; back above, the stocks return.
    # 2026-10-17 (docs/research_dl_exits_review.md R1): "inverse_risk" — in proportion to 1 / the deep risk model's
    # probability of a 15% fall within 20 sessions (dl_risk, floored at RISK_FLOOR): the riskier, the less money,
    # none left out (the veto, risk_veto, cut the winners).
    # 2026-11-20 (docs/research/results.md「不買連動最高的、依連動配置」): "inverse_beta" — in proportion to 1 / the
    # pick's 250-session beta to the market (low_beta_250, at least BETA_FLOOR): the more it moves with the market, the
    # less money.
    # 2026-11-20 (docs/research/results.md「依分數高低配錢」): "rank" — the best-ranked pick RANK_TILT times the last
    weighting: Literal["equal", "inverse_vol", "inverse_risk", "inverse_beta", "rank"] = "equal"
    account_filter: Literal["none", "own_200"] = "none"
    # 2026-10-07 (the owner: 降換手): rank on each factor's average over the last `smooth` sessions
    # instead of the day's value; 0 = the day's value. Left out of the hash when 0.
    smooth: int = Field(default=0, ge=0, le=60)
    # R15 C1b (2026-10-07): "q1" = the learned exit (research/exits.py) decides keep or sell for every
    # holding each session; a sold stock is not bought back for 20 sessions. Left out of the hash when "none".
    exit_model: Literal["none", "q1", "tech1", "tech2"] = "none"   # tech1/tech2 (2026-10-10): the technical robot sells
    # R15 D (2026-10-09): "v1" = a stock with a bad-news flag in force (research/news_events.py) is not newly
    # bought (holdings are kept); "v1-off" = the same rule computing nothing different, the forward control.
    # Left out of the hash when "none". News exists only from 2026-10-05: forward observation only.
    news_veto: Literal["none", "v1", "v1-off"] = "none"
    # 2026-10-09 (使用者：好的策略應該要能夠避免回撤、知道什麼時候要賣): "v1" = the stock part is scaled by
    # the rule's own recent volatility against its usual level, the rest held in cash (never 0050) —
    # momentum crashes come after its volatility has jumped (Barroso & Santa-Clara 2015; Daniel & Moskowitz
    # 2016). Left out of the hash when "none". See ``exposure_schedule``. "taiex_half" (2026-10-24, 空頭減碼第二版): half
    # the stock part while TAIEX closes below its 200-session average, the rest in cash (Moreira & Muir 2017: scale
    # the exposure instead of all or nothing). "taiex_staged" (2026-10-25, 空頭減碼第三版): half below the average,
    # nothing once TAIEX is also MARKET_BEAR below its highest close of the last MARKET_HIGH sessions.
    # "risk_half" (2026-10-25, 空頭防護第五版): half when the deep risk model's market-wide median drop probability is
    # in the top RISK_TOP of its last RISK_WINDOW sessions — the model, not the 200-session line, says when.
    # "taiex_vol" (2026-10-28, 空頭防護第七版): below the average, the share held is TAIEX's usual 20-session volatility over
    # its volatility now (Moreira & Muir 2017), at most 1, at least MARKET_HALF, rounded down to a quarter
    # "taiex_trend" (2026-10-28, 空頭防護第八版): below the average, half plus a quarter for each of TAIEX's 20- and
    # 60-session returns that is positive (Hurst, Ooi & Pedersen 2017: trend horizons combined)
    # "own_drawdown" (2026-10-28, 空頭防護第九版): the half guard, and at most 1 - the account's own fall from its high /
    # OWN_DRAWDOWN, rounded up to a quarter (Grossman & Zhou 1993: the share held shrinks with the room left above the
    # floor; the account is the rule with the half guard, replayed from SHADOW_WARMUP)
    # "own_trend" (2026-10-28, 空頭防護第十版): the half guard, times OWN_TREND_CUT while that same account is below where it
    # was OWN_TREND sessions before (Gupta & Kelly 2019, Ehsani & Linnainmaa 2022: a factor's own past year predicts it)
    # "own_excess" (2026-10-29, 空頭防護第十一版): the half guard, times OWN_TREND_CUT while that account is further behind
    # (or less ahead of) 0050 with the same money than OWN_TREND sessions before — the rule's excess, the factor's
    # return the literature means (第十版's own year was mostly the market's fall, which the half guard already cuts)
    # "us_hot_half" / "us_hot_quarter" (2026-11-22, 空頭防護第十四版): the half guard, and the US economy overheating
    # (market_signals.us_hot: HOT_COUNT of five readings high against their own history, as published before the
    # session) — "half": half also above the line while it overheats; "quarter": below the line, a quarter while it does
    vol_scale: Literal["none", "v1", "taiex_half", "taiex_staged", "risk_half", "taiex_vol", "taiex_trend",
                       "own_drawdown", "own_trend", "own_excess", "us_hot_half", "us_hot_quarter",
                       "smc_half", "taiex_half5", "taiex_half10", "us_hot_half5"] = "none"         # "smc_half" (2026-11-27): half while TAIEX's structure is bearish
    # 2026-10-09 (使用者：只在大型股裡挑，但不要照 0050 的比例買台積電): only the ``large_caps`` largest listed
    # stocks by market value (the previous close times shares issued, chips.py ``market_cap``) can be picked;
    # the picks still get equal amounts, so no stock is held at its market-value share. 0 = no limit, left
    # out of the hash.
    large_caps: int = Field(default=0, ge=0, le=300)
    # 2026-10-10: "v1" = no new buys of lottery-like stocks — the stocks in the top fifth by 60-session
    # idiosyncratic volatility (against TAIEX) or the top tenth by the largest one-day gain in 21
    # sessions; holdings are kept by the usual rules. Left out of the hash when "none".
    # 2026-10-22 (集保因子第三版): "h1" = no new buys of the fifth whose small holders' share rose the most in 4 weeks
    # (retail_down_4w lowest), "h2" = of the fifth whose holders grew the most (holders_down_4w lowest)
    # 2026-11-20 (docs/research/results.md「不買現金獲利最差的五分之一」): "c1"
    exclude: Literal["none", "v1", "h1", "h2", "m1", "hm", "t1", "e1", "he", "s1", "l1", "x1", "b1", "c1",
                     "k1", "k2", "k2x", "q1", "q1b", "q2"] = "none"
    # 2026-10-12 (全面研究「之後再試」第 1 項): "cost1" = a holding that leaves the keep zone is replaced only when
    # the replacement's expected next-20-session excess beats the holding's by more than a round trip (about
    # 0.99%: fee both ways, the sell tax, slippage both ways). The expectation is the rule's own score
    # percentile mapped to the average next-20-session excess over the eligible median, estimated on the
    # development period only (2015-06..2020-09; ``switch_mapping``). Left out of the hash when "none".
    switching: Literal["none", "cost1"] = "none"
    # 2026-10-13 (使用者：超過 20 天才賣是策略，不是限制；要看它在漲還是在跌，還在漲就留著): "trend" = a holding
    # that leaves the keep zone is kept while its adjusted close is above its 20-session average (月線) and it
    # is still eligible, and sold at that close once it is not — no fixed minimum holding (min_hold is 0).
    # Left out of the hash when "days" (the fixed min_hold).
    # 2026-11-26 (使用者：繼續; docs/research/results.md「SMC 第三版」, written before the run): "structure" = SMC's own
    # exit — a holding that leaves the keep zone is kept while its daily structure is bullish (the last break was a
    # close above a swing high) and sold the session it is not (a close below a swing low, smc.py); like "trend" it is
    # looked at every session and has no minimum. The engine's version is unchanged: no other rule's result moves.
    hold: Literal["days", "trend", "structure"] = "days"
    # 2026-10-13 (engine 1.4.0; 使用者：所有交易都要照台股的機制): "same" = decide on the close and fill in the
    # same day's after-hours sessions (14:30); "next" = fill in the next session's closing auction — the
    # platform's numbers come after 15:14, so this is what it can actually do. Left out of the hash when "same".
    # 2026-10-16 (使用者：除了盤後，盤前或盤中買會不會比較好？): "open" = decide on the close, fill in the next session's
    # opening auction at its open (09:00); a buy refused when the open is at limit-up, a sell when at limit-down.
    # 2026-10-22 (盤中成交時機研究: the strongest rules' sells fetched 0.46% more at the next open than the next close,
    # their buys paid 0.27% less at the close than the open): "split" sells in the next session's opening auction and
    # buys in its closing auction (both a session after the decision)
    execution: Literal["same", "next", "open", "split"] = "same"
    # 2026-10-16 (RL 4.0; 使用者：月線上續抱、每週決策是策略不是規則，不要給 RL 加一堆奇怪的限制): the account holds the
    # weights its one factor gives each stock (the rest in cash), rebalanced every session; top, keep, min_hold, check,
    # hold, the industry cap and the weighting do not apply — only the exchange's rules, the costs and the turnover cap.
    # Left out of the hash when False.
    free: bool = False
    # 2026-12-11 (docs/research/results.md「處置股後半段：有事件才持有」, written before the run): an event rule — only
    # a stock whose first factor is above zero that day can be picked or kept (a "top N" would fill the places with
    # stocks that have no event), each pick gets at most 1 / top of the stock part and the rest waits in cash. Left out
    # of the hash when False; no other rule's result moves, the engine's version is unchanged.
    event: bool = False
    # 2026-10-16 (engine 1.5.0; the audit: choices that had been fixed in the engine, now the rule's own) —
    # reinvest "decision": on every decision day the idle cash (sales, dividends) tops up the picks below their target,
    # the largest gap first; "contribution": only on contribution days (the engine before 1.5.0). Left out of the hash
    # when "decision".
    reinvest: Literal["decision", "contribution"] = "decision"
    # sessions a stock sold by the stop-loss or the learned exit may not be bought again (fixed at 20 before 1.5.0);
    # 1 = from the next session (never back the session it was sold). Left out of the hash when 20.
    cooldown: int = Field(default=20, ge=1, le=250)
    # eligibility "both": a holding no longer eligible (under NT$10, thin, out of the large caps, no factor value)
    # leaves like one out of the keep zone; "entry": eligibility decides only the buys, a holding is kept or sold by
    # the hold rule alone. Left out of the hash when "both". "band" (2026-10-27, research_method §7「選股條件的緩衝」): a
    # holding stays in the day's ranking while its price and turnover are at least ELIGIBILITY_BAND of the lines (and
    # it is within the largest large_caps / ELIGIBILITY_BAND), so it leaves by the keep zone and the hold rule like
    # any other; a new buy needs the full lines.
    eligibility: Literal["both", "entry", "band"] = "both"
    # 2026-10-16 (使用者：深度學習能不能用到交易裡輔助這些策略？): the deep-learning risk model (research/model_risk.py)
    # as an overlay — "dl1": no new buy among the day's top tenth by drop probability; "dl1x": also sell a holding
    # once it is in the top twentieth (every session). Left out of the hash when "none". "dl1m" (2026-10-25, 空頭防護
    # 第四版): "dl1x" only while TAIEX closes below its 200-session average — momentum's crashes come in bear markets
    # (Daniel & Moskowitz 2016); always on, the veto had cut the winners.
    risk_veto: Literal["none", "dl1", "dl1x", "r3", "meta1", "dl1m"] = "none"
    # 2026-10-18 (使用者：繼續研究有什麼更好的策略; the deep rule held 30% of the account in one stock and 48% in
    # shipping on 2021-06-30 — the industry cap counts stocks when bought, winners grow past it): on a decision day a
    # holding worth more than ``trim_above`` times its target is sold back to its target, the money topping up the
    # picks below theirs. 0 = off, left out of the hash.
    trim_above: float = Field(default=0.0, ge=0.0, le=10.0)
    # 2026-10-20 (使用者：前向都是賠錢；the rules' money is in the few winners held 60+ sessions, research_method §7): on a
    # decision day a holding leaving the keep zone is kept while it is up at least ``winner_hold`` since it was bought
    # (adjusted closes) and above its TREND_WINDOW-session average — the winners run, the others leave as before.
    # 0 = off, left out of the hash.
    winner_hold: float = Field(default=0.0, ge=0.0, le=5.0)
    # 2026-10-28 (空頭防護第六版, research_method §7; 使用者：最強的空頭的策略呢): while TAIEX closes below its 200-session
    # average, a decision day ranks by these defensive factors instead of ``factors`` — momentum crashes in the rebound
    # out of a bear market (Daniel & Moskowitz 2016) while low-volatility and quality stocks hold up in it (Frazzini &
    # Pedersen 2014; Asness, Frazzini & Pedersen 2019). Empty = off, left out of the hash.
    bear_factors: dict[str, float] = Field(default_factory=dict, max_length=5)

    @model_validator(mode="before")
    @classmethod
    def _trend_has_no_minimum(cls, data):
        if isinstance(data, dict) and data.get("hold") in STATE_HOLDS:
            data = {**data, "min_hold": 0}
        return data

    @field_validator("factors", "bear_factors")
    @classmethod
    def _known(cls, value: dict[str, float]) -> dict[str, float]:
        for name, weight in value.items():
            if name not in RULE_FACTORS:
                raise ValueError(f"未知因子：{name}")
            if not weight or abs(weight) > 3:
                raise ValueError("因子權重要在 -3～3 之間且不為 0")
        return value

    def canonical(self) -> dict[str, object]:
        data = self.model_dump(mode="json")
        if not data.get("industry_cap"):
            data.pop("industry_cap", None)
        if not data.get("cluster_cap"):
            data.pop("cluster_cap", None)
        if data.get("universe") == "twse":
            data.pop("universe", None)
        if not data.get("stop_loss"):
            data.pop("stop_loss", None)
        if data.get("market_filter") == "none":
            data.pop("market_filter", None)
        if data.get("weighting") == "equal":
            data.pop("weighting", None)
        if data.get("account_filter") == "none":
            data.pop("account_filter", None)
        if not data.get("check_day"):
            data.pop("check_day", None)
        if not data.get("smooth"):
            data.pop("smooth", None)
        if data.get("exit_model") == "none":
            data.pop("exit_model", None)
        if data.get("news_veto") == "none":
            data.pop("news_veto", None)
        if data.get("vol_scale") == "none":
            data.pop("vol_scale", None)
        if not data.get("large_caps"):
            data.pop("large_caps", None)
        if data.get("exclude") == "none":
            data.pop("exclude", None)
        if data.get("switching") == "none":
            data.pop("switching", None)
        if data.get("hold") == "days":
            data.pop("hold", None)
        if data.get("execution") == "same":
            data.pop("execution", None)
        if not data.get("free"):
            data.pop("free", None)
        if not data.get("event"):
            data.pop("event", None)
        if data.get("reinvest") == "decision":
            data.pop("reinvest", None)
        if data.get("cooldown") == STOP_COOLDOWN:
            data.pop("cooldown", None)
        if data.get("eligibility") == "both":
            data.pop("eligibility", None)
        if data.get("risk_veto") == "none":
            data.pop("risk_veto", None)
        if not data.get("trim_above"):
            data.pop("trim_above", None)
        if not data.get("winner_hold"):
            data.pop("winner_hold", None)
        if not data.get("bear_factors"):
            data.pop("bear_factors", None)
        return data

    @property
    def industry_limit(self) -> int | None:
        return max(1, int(self.industry_cap * self.top)) if self.industry_cap else None

    @property
    def cluster_limit(self) -> int | None:
        return max(1, int(self.cluster_cap * self.top)) if getattr(self, "cluster_cap", 0.0) else None

    @property
    def rule_hash(self) -> str:
        body = {key: value for key, value in self.canonical().items() if key != "name"}
        body["engine_family"] = "daily"
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()

    @property
    def label(self) -> str:
        parts = []
        for name, weight in self.factors.items():
            text = RULE_FACTORS[name]
            parts.append(("反向：" if weight < 0 else "") + text + (f"×{abs(weight):g}" if abs(weight) != 1 else ""))
        return "＋".join(parts)


# --- factor matrices ---------------------------------------------------------------------------
class FactorPanel:
    """Every factor for every stock and session (symbols × sessions), computed once with rolling
    windows on the dividend- and split-adjusted closes; ranking a day is then a column lookup."""

    def __init__(self, panel: Panel, industries: dict[str, str] | None = None, chips: ChipStore | None = None,
                 market: np.ndarray | None = None, models: Path | None = None) -> None:
        self.panel = panel
        notes = getattr(panel, "notes", None) or {}
        self.delisted = notes.get("delisted") or {}           # 1.3.1: an unsold delisted holding is worthless
        self.official_limits = notes.get("limits") or {}      # 1.4.0: the exchange's limits on ex-rights days
        self.models = models                                  # R15-B: the yearly model files (ml_gbm)
        self.industries = industries or {}
        self.chips = chips
        self.sessions, self.index, self.symbols = panel.sessions, panel.index, panel.symbols
        self.row = {symbol: row for row, symbol in enumerate(panel.symbols)}
        self.market = market                                  # TAIEX close per session (R7 market filter)
        self._market_average = (pd.Series(market).rolling(200).mean().to_numpy() if market is not None else None)
        self._prices = pd.DataFrame(panel.filled.T)
        self._cache: dict[str, np.ndarray] = {}
        # 1.5.0 (the audit): a session without a trade counts as nothing traded — the average had skipped those
        # sessions, so a stock trading one day in twenty could pass the NT$20 million turnover on that day alone
        turnover = pd.DataFrame(panel.turnover.T).fillna(0.0)
        self.turnover_20 = turnover.rolling(20, min_periods=1).mean().to_numpy().T
        self.turnover_120 = turnover.rolling(120, min_periods=1).mean().to_numpy().T
        self.age = np.arange(len(self.sessions))[None, :] - panel.first[:, None]

    def risky(self, position: int, share: float) -> set[str]:
        """2026-10-16: the stocks in the day's top ``share`` by the deep risk model's drop probability (none without
        the model)."""
        column = self.matrix("dl_risk")[:, position]
        known = np.isfinite(column)
        if not known.any():
            return set()
        cut = np.quantile(column[known], 1 - share)
        return {self.symbols[row] for row in np.flatnonzero(known & (column >= cut))}

    def meta_vetoed(self, position: int) -> set[str]:
        """2026-10-20: the deep model's candidates the meta-label model (research/meta_label.py) expects to lose to
        0050 at ``position`` (margin below 0); none without the model."""
        if "__meta1__" not in self._cache:
            from quant_platform.research.meta_label import VERSION as META_VERSION
            from quant_platform.research.meta_label import scores as meta_scores

            folder = Path(self.models) / META_VERSION if self.models is not None else Path("missing")
            self._cache["__meta1__"] = np.ascontiguousarray(meta_scores(self, folder).T)     # symbols × sessions
        column = self._cache["__meta1__"][:, position]
        return {self.symbols[row] for row in np.flatnonzero(np.isfinite(column) & (column < 0))}

    def risky_neutral(self, position: int) -> set[str]:
        """2026-10-17 (R3): the stocks in the top tenth of their group (volatility tenth × 6-month momentum fifth among
        the scored stocks) by the vol-neutral risk model (research/model_risk2.py); none without the model."""
        from quant_platform.research.model_risk2 import groups, top_of_groups

        column = self.matrix("dl_risk2")[:, position]
        known = np.isfinite(column)
        if not known.any():
            return set()
        group = groups(-self.matrix("low_volatility_60")[:, position], self.matrix("momentum_6")[:, position], known)
        return {self.symbols[row] for row in np.flatnonzero(top_of_groups(np.where(known, column, np.nan), group))}

    def news_vetoed(self, position: int) -> set[str]:
        """The stocks under a bad-news flag at ``position`` (R15 D); none without the chip store's history."""
        if "__news_veto__" not in self._cache:
            if self.chips is None:
                self._cache["__news_veto__"] = np.zeros((len(self.symbols), len(self.sessions)), dtype=bool)
            else:
                from quant_platform.research.news_events import veto_matrix

                self._cache["__news_veto__"] = veto_matrix(Path(self.chips._folder).parent, self.sessions, self.symbols)
        column = self._cache["__news_veto__"][:, position]
        return {self.symbols[row] for row in np.flatnonzero(column)}

    def matrix(self, factor: str) -> np.ndarray:
        if factor not in self._cache:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                frame = self._compute(factor)
            # computed as sessions × symbols; kept as symbols × sessions so a day is a column
            self._cache[factor] = np.ascontiguousarray(np.asarray(frame, dtype=np.float32).T)
        return self._cache[factor]

    def _compute(self, factor: str):
        if factor in REVERSED_OF:                     # 2026-11-21: its factor the other way round
            return -self.matrix(REVERSED_OF[factor]).T
        if factor in NEUTRAL_FACTORS:                 # 2026-10-20: the score's percentile within the volatility tenth
            return volatility_neutral(self.matrix(NEUTRAL_OF[factor]), -self.matrix("low_volatility_60")).T
        if factor in ("llm_agent", "llm_agent_control"):         # 2026-11-19: the stock-picking agent's stored choices
            from quant_platform.research.llm_agent import scores as agent_scores

            research = Path(self.models).parent if self.models is not None else Path("missing")
            return agent_scores(self, research, "llm" if factor == "llm_agent" else "control")
        if factor in ("llm_trader", "llm_control"):              # 2026-10-20: the LLM trader's stored choices
            from quant_platform.research.llm_trader import scores as llm_scores

            research = Path(self.models).parent if self.models is not None else Path("missing")
            return llm_scores(self, research, "llm" if factor == "llm_trader" else "control")
        if factor in META_FACTORS:
            from quant_platform.research.factor_timing import scores as timing_scores
            from quant_platform.research.rl_timing import ALL_VERSION, BLOCK_VERSION, VERSION as ROBOT_VERSION
            from quant_platform.research.rl_timing import factor_names
            from quant_platform.research.rl_timing import scores as robot_scores

            if factor == "factor_momentum":
                return timing_scores(self)                                             # sessions × symbols
            if factor in ("rl_free", "rl_free41"):                                    # 2026-10-16: RL 4.0, 4.1
                from quant_platform.research.rl_free import VERSION as FREE_VERSION
                from quant_platform.research.rl_free import VERSION_41
                from quant_platform.research.rl_free import weights as free_weights

                version = VERSION_41 if factor == "rl_free41" else FREE_VERSION
                return free_weights(self, Path(self.models) / version if self.models is not None else Path("missing"))
            if factor == "tech_momentum":
                return timing_scores(self, factor_names())
            from quant_platform.research.rl_timing import (
                ROLLING32_VERSION,
                ROLLING33_VERSION,
                ROLLING34_VERSION,
                ROLLING35_VERSION,
                ROLLING_VERSION,
                WORST_VERSION,
            )

            version = (ALL_VERSION if factor in ("rl_all", "all_equal") else
                       ROLLING32_VERSION if factor in ("rl_rolling32", "rolling32_equal") else
                       ROLLING33_VERSION if factor in ("rl_rolling33", "rolling33_equal") else
                       ROLLING34_VERSION if factor in ("rl_rolling34", "rolling34_equal") else
                       ROLLING35_VERSION if factor in ("rl_rolling35", "rolling35_equal") else
                       BLOCK_VERSION if factor in ("rl_blocks", "block_equal") else
                       WORST_VERSION if factor == "rl_worst" else
                       ROLLING_VERSION if factor in ("rl_rolling", "rolling_equal") else ROBOT_VERSION)
            folder = Path(self.models) / version if self.models is not None else Path("missing")
            return robot_scores(self, folder,
                                "equal" if factor in ("tech_equal", "all_equal", "block_equal", "rolling_equal",
                                                      "rolling32_equal", "rolling33_equal", "rolling34_equal",
                                                      "rolling35_equal")
                                else "robot",
                                version)
        if factor in ROLLING_VOTE_FACTORS:
            from quant_platform.research.rolling_vote import matrix as vote_matrix

            return vote_matrix(self, self.models)                                      # sessions × symbols
        if factor in CONSENSUS_FACTORS:
            from quant_platform.research.consensus import scores as consensus_scores

            return consensus_scores(self, factor)                                      # sessions × symbols
        if factor in TECH_FACTORS:
            if self.models is None:
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            from quant_platform.research.tech_rl import scores as tech_scores

            return tech_scores(self, Path(self.models) / TECH_FACTOR_VERSION[factor])   # sessions × symbols
        if factor in MODEL_FACTORS:
            if self.models is None:
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            from quant_platform.research.model import MODELS, scores

            return scores(self, Path(self.models) / MODELS[factor]["version"])      # sessions × symbols
        if factor in US_FACTORS or factor in US_FEATURES:          # 2026-11-21: the US files beside the chip files
            if self.chips is None:
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            from quant_platform.research.us_factors import matrix as us_matrix

            return us_matrix(self, Path(self.chips._folder).parent, factor)        # sessions × symbols
        if factor in SMC_FACTORS or factor in SMC_V2:              # 2026-11-22: swing points, order blocks, gaps
            if self.chips is None:
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            from quant_platform.research.smc import matrix as smc_matrix

            return smc_matrix(self, Path(self.chips._folder).parent, factor)       # sessions × symbols
        if factor in CASH_FACTORS:                                 # 2026-11-20: the cash flows' own table
            if self.chips is None:
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            store = getattr(self, "_cash", None)
            if store is None:
                store = self._cash = CashStore(Path(self.chips._folder).parent, self.sessions, self.symbols,
                                               until=getattr(self.chips, "until", None))
            if not store.available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return store.matrix(factor).T
        if factor in ORDER_FACTORS:                                # 2026-12-11: the companies' own filings
            if self.chips is None:
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            store = getattr(self, "_orders", None)
            if store is None:
                store = self._orders = OrderStore(Path(self.chips._folder).parent, self.sessions, self.symbols,
                                                  until=getattr(self.chips, "until", None))
            if not store.available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return store.matrix(factor).T
        if factor in STATEMENT_FACTORS or factor in EARNINGS_FACTORS or factor in BALANCE_FACTORS:
            # the statements sit next to the chip files: the store follows the chip store's history
            if self.chips is None:
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            # 2026-10-29 (S9-W39): one store per panel — each of the eight factors had built its own and computed the
            # whole statement table again from the same file (about 25 seconds each)
            store = getattr(self, "_statements", None)
            if store is None:
                store = self._statements = FundamentalStore(Path(self.chips._folder).parent, self.sessions,
                                                            self.symbols, until=getattr(self.chips, "until", None))
            if not store.available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return store.matrix(factor).T                           # back to sessions × symbols
        if factor in CHIP_FACTORS or factor in EVENT_FACTORS:
            if self.chips is None or not self.chips.available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return self.chips.matrix(factor).T                      # back to sessions × symbols
        if factor in TIME_FACTORS:
            return self._time_factor(factor)
        if factor in ALERT_FACTORS:
            if self.chips is None or not self.chips.alerts_available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return self.chips.alert_matrix(factor).T                               # back to sessions × symbols
        if factor in DEALER_FACTORS:                                                # 2026-10-16
            if self.chips is None or not self.chips.available() or not self.chips.dealer_available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return self.chips.matrix(factor).T                                     # back to sessions × symbols
        if factor in ISSUANCE_FACTORS:                                              # 2026-10-16
            if self.chips is None or not self.chips.available() or not self.chips.issuance_available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return self.chips.issuance_matrix().T                                  # back to sessions × symbols
        if factor in PAID_FACTORS:                                                  # 2026-10-21 (FinMind 付費)
            if self.chips is None or not self.chips.paid_available(factor):
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return self.chips.paid_matrix(factor).T                                # back to sessions × symbols
        if factor in HOLDER_FACTORS:                                                # 2026-10-21
            if self.chips is None or not self.chips.holder_available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return self.chips.holder_matrix(factor).T                              # back to sessions × symbols
        if factor in PLEDGE_FACTORS:                                                # 2026-10-20
            if self.chips is None or not self.chips.pledge_available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return self.chips.pledge_matrix(factor).T                              # back to sessions × symbols
        if factor in DISCLOSURE_FACTORS:                                            # 2026-10-19
            if self.chips is None or not self.chips.available() or not self.chips.disclosure_available(factor):
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return self.chips.disclosure_matrix(factor).T                          # back to sessions × symbols
        if factor in CORPORATE_FACTORS:                                             # 2026-10-15
            if self.chips is None or not self.chips.available() or not self.chips.corporate_available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return self.chips.corporate_matrix(factor).T                           # back to sessions × symbols
        if factor in LENDING_FACTORS:                                               # 2026-10-15
            if self.chips is None or not self.chips.available() or not self.chips.lending_available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return self.chips.lending_matrix(factor).T                             # back to sessions × symbols
        if factor in SHORT_FACTORS:
            if self.chips is None or not self.chips.available() or not self.chips.short_available():
                return np.full((len(self.sessions), len(self.symbols)), np.nan)
            return self.chips.short_matrix(factor, self.panel.turnover).T          # back to sessions × symbols
        p = self._prices
        if factor in ("low_volatility_60", "low_volatility_250", "low_max_return"):
            returns = p.pct_change(fill_method=None)
        if factor == "momentum_12_1":
            return (p.shift(21) / p.shift(252) - 1).to_numpy()
        if factor == "momentum_6":
            return (p / p.shift(126) - 1).to_numpy()
        if factor == "momentum_3":
            return (p / p.shift(63) - 1).to_numpy()
        if factor == "reversal_1":
            return (-(p / p.shift(21) - 1)).to_numpy()
        if factor == "reversal_5d":
            return (-(p / p.shift(5) - 1)).to_numpy()
        if factor == "low_volatility_60":
            return (-returns.rolling(60).std()).to_numpy()
        if factor == "low_volatility_250":
            return (-returns.rolling(250).std()).to_numpy()
        if factor == "low_max_return":
            return (-returns.rolling(21).max()).to_numpy()
        if factor == "high_52w":
            return (p / p.rolling(252).max()).to_numpy()
        if factor == "dividend_yield":
            paid = pd.DataFrame(self.panel.cash.T).rolling(252, min_periods=1).sum()
            return (paid / pd.DataFrame(self.panel.close.T)).to_numpy()
        if factor == "liquidity":
            return np.log(np.maximum(self.turnover_20.T, 1.0))
        if factor == "volume_surge":
            return (self.turnover_20 / np.maximum(self.turnover_120, 1.0)).T
        if factor == "trend_200":
            return (p / p.rolling(200).mean() - 1).to_numpy()
        if factor == "ma_cross_20_60":
            return (p.rolling(20).mean() / p.rolling(60).mean() - 1).to_numpy()
        if factor == "rsi_14":
            change = p.diff()
            gain = change.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
            loss = (-change.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
            return (100 - 100 / (1 + gain / loss)).to_numpy()
        if factor == "macd_hist":
            line = p.ewm(span=12, adjust=False).mean() - p.ewm(span=26, adjust=False).mean()
            return ((line - line.ewm(span=9, adjust=False).mean()) / p).to_numpy()
        if factor == "kd_k":
            low, high = p.rolling(9).min(), p.rolling(9).max()
            rsv = (p - low) / (high - low) * 100
            return rsv.ewm(alpha=1 / 3, adjust=False).mean().to_numpy()
        if factor == "bollinger_b":
            mean, deviation = p.rolling(20).mean(), p.rolling(20).std()
            return ((p - (mean - 2 * deviation)) / (4 * deviation)).to_numpy()
        if factor == "breakout_55":
            return (p / p.rolling(55).max()).to_numpy()
        if factor in TREND_QUALITY:
            return self._trend_quality(factor)
        if factor in RAW_V2:
            return self._raw_v2(factor)
        if factor in FLOW_FACTORS:              # 2026-12-11
            return self._flow_factor(factor)
        if factor in LLM_FACTORS:               # 2026-12-13
            from quant_platform.research.llm_factors import compute as llm_factor

            return llm_factor(self, factor)
        if factor in BEHAVIOR_FACTORS:          # 2026-11-20: the five from the literature
            return self._behavior(factor)
        if factor in BETA_FACTORS:              # 2026-11-19: low beta ranks high
            returns = p.pct_change(fill_method=None)
            market = (pd.Series(self.market).pct_change(fill_method=None) if self.market is not None
                      else returns.mean(axis=1))
            return (-rolling_beta(returns, market, down_only=factor == "low_down_beta_250")).to_numpy()
        if factor in INDUSTRY_FACTORS:
            return self._industry_factor(factor)
        raise ValueError(factor)

    def _industry_factor(self, factor: str) -> np.ndarray:
        """sessions × symbols; INDUSTRY_FACTORS, each from returns up to the session: the industry's average daily
        log return (its stocks trading that day; NaN below INDUSTRY_LEAST of them or unclassified), summed over the
        window; industry_laggard_5 subtracts the stock's own sum."""
        with np.errstate(divide="ignore", invalid="ignore"):
            logs = np.log(self._prices / self._prices.shift(1)).to_numpy()
        average = np.full_like(logs, np.nan)
        groups: dict[str, list[int]] = defaultdict(list)
        for column, symbol in enumerate(self.symbols):
            if self.industry(symbol) != "未分類":
                groups[self.industry(symbol)].append(column)
        for columns in groups.values():
            block = logs[:, columns]
            known = np.isfinite(block).sum(axis=1)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                mean = np.nanmean(block, axis=1)
            mean[known < INDUSTRY_LEAST] = np.nan
            average[:, columns] = mean[:, None]
        window = INDUSTRY_WINDOWS[factor]
        least = max(1, int(window * 0.8))
        total = pd.DataFrame(average).rolling(window, min_periods=least).sum()
        if factor != "industry_laggard_5":
            return total.to_numpy()
        own = pd.DataFrame(logs).rolling(window, min_periods=least).sum()
        return (total - own).to_numpy()

    def _time_factor(self, factor: str) -> np.ndarray:
        """sessions × symbols; TIME_FACTORS, each from what was known at the session."""
        import bisect

        sessions = list(self.sessions)
        traded = np.isfinite(self.panel.close.T)                       # sessions × symbols
        if factor == "season_month":
            months = pd.PeriodIndex(sessions, freq="M")
            ends = self._prices.groupby(np.asarray(months)).last()      # month × symbols, adjusted
            monthly = ends.pct_change(fill_method=None)
            calendar = np.array([period.month for period in ends.index])
            seasonal = pd.DataFrame(np.nan, index=monthly.index, columns=monthly.columns)
            for month in range(1, 13):
                rows = monthly[calendar == month]
                seasonal.loc[rows.index] = rows.expanding(min_periods=2).mean().shift(1).to_numpy()   # earlier years
            return seasonal.reindex(np.asarray(months)).to_numpy()
        if factor == "dividend_ahead":
            values = np.where(traded, 0.0, np.nan)
            plans = (getattr(self.panel, "notes", None) or {}).get("dividend_plans") or {}
            for symbol, items in plans.items():
                row = self.row.get(symbol)
                if row is None:
                    continue
                for announced, ex_day, cash in items:
                    known = bisect.bisect_right(sessions, announced)    # the session after the announcement
                    opens = bisect.bisect_left(sessions, ex_day - timedelta(days=DIVIDEND_AHEAD))
                    ex_at = bisect.bisect_left(sessions, ex_day)        # sessions before the ex-date only
                    for position in range(max(known, opens), ex_at):
                        close = self.panel.close[row, position]
                        if np.isfinite(close) and close > 0:
                            values[position, row] = cash / close
            return values
        # trust_quarter_end: yesterday's 20-session trust buying, + before a quarter's last session, - just after
        if self.chips is None or not self.chips.available():
            return np.full((len(sessions), len(self.symbols)), np.nan)
        trust = self.chips.matrix("trust_buy_20").T
        return trust * quarter_weights(sessions)[:, None]

    def _raw_v2(self, factor: str) -> np.ndarray:
        """sessions × symbols; RAW_V2, each from data up to the session."""
        p = self._prices
        if factor == "high_52w_count_60":
            at_high = (p >= p.rolling(252, min_periods=200).max()).astype(float).where(p.notna())
            return at_high.rolling(60, min_periods=40).sum().to_numpy()
        if factor == "range_position_60":
            low, high = p.rolling(60, min_periods=40).min(), p.rolling(60, min_periods=40).max()
            return ((p - low) / (high - low).where(high > low)).to_numpy()
        returns = p.pct_change(fill_method=None)
        if factor == "low_ivol_60":
            self.excluded(0)                                         # fills the idiosyncratic volatility cache
            return -self._cache["__ivol__"].T.astype(np.float64)
        if factor == "low_pv_corr_20":
            flow = pd.DataFrame(np.log(np.maximum(self.panel.turnover.T, 1.0))).diff()
            return (-returns.rolling(20, min_periods=15).corr(flow)).to_numpy()
        # overnight_reversal_12: minus the sum of ln(open / previous close) over sessions -251..-21, both
        # dividend-adjusted (an ex-rights open is not a gap)
        with np.errstate(divide="ignore", invalid="ignore"):
            adjusted_open = self.panel.open * (self.panel.adjusted / self.panel.close)
            previous = np.roll(self.panel.filled, 1, axis=1)
            previous[:, 0] = np.nan
            gaps = pd.DataFrame(np.log(adjusted_open / previous).T)
        moved = gaps.rolling(QUALITY_WINDOW, min_periods=QUALITY_WINDOW // 2).sum().shift(QUALITY_SKIP)
        return (-moved).to_numpy()

    def _behavior(self, factor: str) -> np.ndarray:
        """sessions × symbols; BEHAVIOR_FACTORS, each from data up to the session (the momentum one to 21 before)."""
        p = self._prices
        returns = p.pct_change(fill_method=None)
        market = (pd.Series(self.market).pct_change(fill_method=None) if self.market is not None
                  else returns.mean(axis=1))
        market = pd.Series(np.asarray(market, dtype=float), index=returns.index)
        if factor == "cgo_250":
            with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
                value = np.exp(self.matrix("market_cap").T)              # shares × the previous close, NT$
                share = self.panel.turnover.T / value
            reference = reference_prices(p.to_numpy(dtype=float), share)
            with np.errstate(divide="ignore", invalid="ignore"):
                return (p.to_numpy(dtype=float) - reference) / p.to_numpy(dtype=float)
        if factor == "short_cover_ahead":
            return self._short_cover_ahead()
        if factor == "illiquidity_60":
            traded = pd.DataFrame(self.panel.turnover.T) / 1e6
            return (returns.abs() / traded.where(traded > 0)).rolling(60, min_periods=40).mean().to_numpy()
        if factor == "pair_gap_20":
            groups: dict[str, list[int]] = defaultdict(list)
            for column, symbol in enumerate(self.symbols):
                groups[self.industry(symbol)].append(column)
            groups.pop("未分類", None)
            starts = [index for index, day in enumerate(self.sessions)
                      if index == 0 or day.month != self.sessions[index - 1].month]
            with np.errstate(divide="ignore", invalid="ignore"):
                logs = np.log1p(returns.to_numpy(dtype=float))
            return pair_gaps(logs, groups, starts)
        beta = rolling_beta(returns, market).shift(1)                 # as known before the session
        residual = returns - beta.mul(market, axis=0)
        if factor in ("low_iskew_250", "high_iskew_250"):
            skew = residual.rolling(250, min_periods=200).skew().to_numpy()
            return -skew if factor == "low_iskew_250" else skew
        # beta_resid_mom_12: the residuals over sessions -251..-21, summed over their spread (as resid_mom_12)
        total = residual.rolling(QUALITY_WINDOW, min_periods=QUALITY_WINDOW // 2).sum()
        spread = residual.rolling(QUALITY_WINDOW, min_periods=QUALITY_WINDOW // 2).std()
        return (total / spread.where(spread > 0)).shift(QUALITY_SKIP).to_numpy()

    def _flow_factor(self, factor: str) -> np.ndarray:
        """sessions × symbols; FLOW_FACTORS, each from data up to the session (the institutions' to the one before)."""
        p = self._prices
        if factor in ("signed_volume_120", "hot_momentum_20"):
            traded = pd.DataFrame(self.panel.turnover.T, index=p.index, columns=p.columns)
            if factor == "signed_volume_120":
                signed = np.sign(p.pct_change(fill_method=None)) * traded
                total = traded.rolling(120, min_periods=80).sum()
                return (signed.rolling(120, min_periods=80).sum() / total.where(total > 0)).to_numpy()
            with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
                value = np.exp(self.matrix("market_cap").T)              # shares × the previous close, NT$
            rate = (traded / value).rolling(20, min_periods=15).mean()
            place = rate.rank(axis=1, pct=True) * 2 - 1                  # the most traded +1, the least -1
            return ((p / p.shift(20) - 1) * place).to_numpy()
        if self.chips is None or not self.chips.available():
            return np.full((len(self.sessions), len(self.symbols)), np.nan)
        if factor == "disposition_late":
            return self.chips.disposition_late().T.astype(np.float64)
        field = "trust_net" if factor == "trust_streak_10" else "foreign_net"
        return buying_streak(self.chips._flow(field, 1).to_numpy(dtype=float))

    def _short_cover_ahead(self) -> np.ndarray:
        """sessions × symbols: from the session after a cash dividend is announced, while its ex-date is SHORT_COVER_TO
        to SHORT_COVER_FROM calendar days ahead, the short balance (as published the session before) over the last 20
        sessions' average lots traded (days to cover); 0 for a traded stock outside such a window; NaN without the
        margin table."""
        import bisect

        sessions = list(self.sessions)
        if self.chips is None or not self.chips.available():
            return np.full((len(sessions), len(self.symbols)), np.nan)
        with np.errstate(divide="ignore", invalid="ignore"):
            shares = pd.DataFrame(self.panel.turnover.T / self.panel.close.T / 1000)      # lots, as the balance
        volume = shares.rolling(20, min_periods=10).mean().to_numpy()
        short = self.chips._daily("TaiwanStockMarginPurchaseShortSale", "ShortSaleTodayBalance").to_numpy(dtype=float)
        traded = np.isfinite(self.panel.close.T)
        values = np.where(traded, 0.0, np.nan)
        plans = (getattr(self.panel, "notes", None) or {}).get("dividend_plans") or {}
        for symbol, items in plans.items():
            row = self.row.get(symbol)
            if row is None:
                continue
            for announced, ex_day, _cash in items:
                known = bisect.bisect_right(sessions, announced)
                opens = bisect.bisect_left(sessions, ex_day - timedelta(days=SHORT_COVER_FROM))
                closes = bisect.bisect_left(sessions, ex_day - timedelta(days=SHORT_COVER_TO))
                for position in range(max(known, opens), closes):
                    held, usual = short[position, row], volume[position, row]
                    if np.isfinite(held) and np.isfinite(usual) and usual > 0:
                        values[position, row] = held / usual
        return values

    def _trend_quality(self, factor: str) -> np.ndarray:
        """sessions × symbols; every value uses sessions -251..-21 only (TREND_QUALITY)."""
        p = self._prices
        returns = p.pct_change(fill_method=None)
        window, skip = QUALITY_WINDOW, QUALITY_SKIP
        if factor == "fip_12":
            up = (returns > 0).astype(float).where(returns.notna())
            down = (returns < 0).astype(float).where(returns.notna())
            balance = (up.rolling(window, min_periods=window // 2).mean()
                       - down.rolling(window, min_periods=window // 2).mean())
            direction = np.sign(p / p.shift(window) - 1)
            return (direction * balance).shift(skip).to_numpy()
        if factor == "imom_12":
            with np.errstate(divide="ignore", invalid="ignore"):
                intraday = pd.DataFrame(np.log(self.panel.close / self.panel.open).T)
            return intraday.rolling(window, min_periods=window // 2).sum().shift(skip).to_numpy()
        # resid_mom_12: the day's return minus its industry's equal-weighted average (TAIEX's, or every
        # stock's without it, when the industry has fewer than five stocks that day)
        values = returns.to_numpy()
        if self.market is not None:
            market = pd.Series(self.market).pct_change(fill_method=None).to_numpy()
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                market = np.nanmean(values, axis=1)
        residual = values - market[:, None]
        groups: dict[str, list[int]] = defaultdict(list)
        for column, symbol in enumerate(self.symbols):
            groups[self.industry(symbol)].append(column)
        for columns in groups.values():
            block = values[:, columns]
            known = np.isfinite(block).sum(axis=1)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                average = np.nanmean(block, axis=1)
            usable = known >= 5
            residual[np.ix_(usable, columns)] = block[usable] - average[usable, None]
        frame = pd.DataFrame(residual)
        total = frame.rolling(window, min_periods=window // 2).sum()
        spread = frame.rolling(window, min_periods=window // 2).std()
        return (total / spread.where(spread > 0)).shift(skip).to_numpy()

    def holder_vetoed(self, position: int, factor: str) -> set[str]:
        """exclude "h1"/"h2"/"m1" (2026-10-22): the stocks in the lowest HOLDER_VETO_SHARE of ``factor`` at ``position`` —
        the small holders' share or the holders' count rising most (chips dispersing), the margin buyers nearest a
        margin call; none without the data (a stock without margin buyers is never vetoed by "m1")."""
        values = self.matrix(factor)[:, position]
        known = np.flatnonzero(np.isfinite(values))
        if known.size < 50:
            return set()
        cut = np.quantile(values[known], HOLDER_VETO_SHARE)
        return {self.symbols[row] for row in known if values[row] <= cut}

    def hot_vetoed(self, position: int) -> set[str]:
        """exclude "q1"/"q1b" (2026-12-07; build/measure_hot_months.py: they trail the rest by 2.6 points in 0050's
        down months): the HOT_VETO_COUNT listed common stocks with the largest 20-session turnover at ``position``
        (the factor "liquidity"); one boolean matrix per panel."""
        if "__hot__" not in self._cache:
            values = np.array(self.matrix("liquidity"), dtype=float)
            common = np.array([_common_stock(symbol) for symbol in self.symbols], dtype=bool)
            known = np.isfinite(values) & common[:, None]
            filled = np.where(known, values, -np.inf)
            count = min(HOT_VETO_COUNT, filled.shape[0])
            top = np.argpartition(-filled, count - 1, axis=0)[:count]
            marked = np.zeros(filled.shape, dtype=bool)
            np.put_along_axis(marked, top, True, axis=0)
            self._cache["__hot__"] = marked & known
        return {self.symbols[row] for row in np.flatnonzero(self._cache["__hot__"][:, position])}

    def signal_vetoed(self, position: int, factor: str) -> set[str]:
        """exclude "k1"/"k2" (2026-11-25): the stocks with ``factor``'s signal in force at ``position`` — an event
        factor that has a value only for them (a sweep of a swing low in the last 10 sessions, a bearish structure)."""
        values = self.matrix(factor)[:, position]
        return {self.symbols[row] for row in np.flatnonzero(np.isfinite(values) & (values > 0))}

    def excluded(self, position: int) -> set[str]:
        """exclude "v1": the traded stocks in the top fifth by 60-session idiosyncratic volatility or the
        top tenth by their largest one-day gain in 21 sessions, at ``position``."""
        if "__ivol__" not in self._cache:
            returns = self._prices.pct_change(fill_method=None)
            if self.market is not None:
                market = pd.Series(self.market).pct_change(fill_method=None)
            else:
                market = returns.mean(axis=1)
            window, least = 60, 40
            mean_r = returns.rolling(window, min_periods=least).mean()
            mean_m = market.rolling(window, min_periods=least).mean()
            cross = returns.mul(market, axis=0).rolling(window, min_periods=least).mean()
            variance_m = (market ** 2).rolling(window, min_periods=least).mean() - mean_m ** 2
            variance_r = (returns ** 2).rolling(window, min_periods=least).mean() - mean_r ** 2
            covariance = cross - mean_r.mul(mean_m, axis=0)
            beta = covariance.div(variance_m.where(variance_m > 0), axis=0)
            residual = variance_r - (beta ** 2).mul(variance_m, axis=0)
            self._cache["__ivol__"] = np.ascontiguousarray(np.sqrt(residual.clip(lower=0)).to_numpy(dtype=np.float32).T)
            self._cache["__max21__"] = np.ascontiguousarray(returns.rolling(21).max().to_numpy(dtype=np.float32).T)
        base = np.isfinite(self.panel.close[:, position]) & (self.age[:, position] >= 60)
        output: set[str] = set()
        for key, share in (("__ivol__", 0.2), ("__max21__", 0.1)):
            column = self._cache[key][:, position]
            known = base & np.isfinite(column)
            if known.sum() < 10:
                continue
            threshold = np.quantile(column[known], 1 - share)
            output |= {self.symbols[row] for row in np.flatnonzero(known & (column >= threshold))}
        return output

    def industry(self, symbol: str) -> str:
        return self.industries.get(symbol.split(".")[0], "未分類")

    def cluster(self, symbol: str, position: int) -> int:
        """R2 (2026-10-17): the group of stocks that moved together, as known at the start of the session's month —
        the eligible stocks with at least 100 of the 120 sessions before the month's first session, split into
        CLUSTERS groups (average-linkage hierarchical clustering on 1 − the correlation of their daily returns).
        A stock not grouped gets a group of its own (−1 − its row)."""
        first = position
        while first > 0 and self.sessions[first - 1].month == self.sessions[position].month:
            first -= 1
        key = f"__cluster__{first}"
        if key not in self._cache:
            self._cache[key] = self._clusters(first)
        return self._cache[key].get(self.row[symbol], -1 - self.row[symbol])

    def _clusters(self, first: int) -> dict[int, int]:
        from scipy.cluster.hierarchy import fcluster, linkage
        from scipy.spatial.distance import squareform

        if first < CLUSTER_WINDOW + 1:
            return {}
        prices = self.panel.filled[:, first - CLUSTER_WINDOW - 1: first]
        with np.errstate(invalid="ignore", divide="ignore"):
            returns = prices[:, 1:] / prices[:, :-1] - 1
        fields = DailyRule.model_fields                      # the rules' default eligibility
        eligible = ((self.panel.close[:, first - 1] >= fields["min_price"].default)
                    & (self.turnover_20[:, first - 1] >= fields["min_turnover"].default)
                    & (np.isfinite(returns).sum(axis=1) >= 100))
        rows = np.flatnonzero(eligible)
        if rows.size <= CLUSTERS:
            return {}
        block = np.nan_to_num(returns[rows], nan=0.0)
        block = block - block.mean(axis=1, keepdims=True)
        scale = np.sqrt((block ** 2).sum(axis=1))
        keep = scale > 0
        rows, block, scale = rows[keep], block[keep], scale[keep]
        correlation = np.clip((block @ block.T) / np.outer(scale, scale), -1.0, 1.0)
        distance = 1.0 - correlation
        np.fill_diagonal(distance, 0.0)
        labels = fcluster(linkage(squareform(distance, checks=False), method="average"), CLUSTERS, criterion="maxclust")
        return {int(row): int(label) for row, label in zip(rows, labels, strict=True)}

    def price(self, symbol: str, position: int) -> float:
        """The adjusted close (dividends reinvested): its ratios between two days are the total return."""
        return float(self.panel.filled[self.row[symbol], position])

    def risk_on(self, position: int, kind: str = "taiex_200") -> bool:
        """TAIEX at or above its 200-session average (true until 200 sessions exist); "taiex_10m" / "taiex_12m" the
        month-end decisions (``monthly_risk``)."""
        if kind == "taiex_smc":                  # 2026-11-27: TAIEX's own daily structure is not bearish
            return bool(self.market_structure()[position] != -1)
        if self.market is None:
            raise ValueError("市場濾網需要加權指數序列（FactorPanel market）")
        if kind in ("taiex_10m", "taiex_12m"):
            return bool(self.monthly_risk(kind)[position])
        average = self._market_average[position]
        if kind == "taiex_200s":                 # out only below a falling average
            before = self._market_average[position - MARKET_SLOPE] if position >= MARKET_SLOPE else np.nan
            if not (np.isfinite(average) and np.isfinite(before)):
                return True
            return bool(self.market[position] >= average or average >= before)
        return bool(not np.isfinite(average) or self.market[position] >= average)

    def market_structure(self) -> np.ndarray:
        """Per session: TAIEX's own daily SMC structure (smc.structure on the index's bars: +1 after a close above a
        confirmed swing high, -1 after a close below a confirmed swing low, NaN before its first break). The bars come
        from the research folder's TAIEX file, or from ``market_bars`` (open, high, low, close) when a panel is given
        them."""
        if "__market_structure__" not in self._cache:
            bars = getattr(self, "market_bars", None)
            if bars is None:
                if self.chips is None:
                    raise ValueError("加權指數的結構需要研究資料夾（FactorPanel chips）或 market_bars")
                bars = market_bars(Path(self.chips._folder).parent, list(self.sessions))
            from quant_platform.research.smc import structure

            found = structure(*(np.asarray(column, dtype=float).reshape(-1, 1) for column in bars))
            self._cache["__market_structure__"] = found["smc_structure"][:, 0].astype(float)
        return self._cache["__market_structure__"]

    def monthly_risk(self, kind: str) -> np.ndarray:
        """Per session, the latest month-end decision at or before it (a month's last session decides on its close, the
        trades follow the next session like every decision): "taiex_10m" TAIEX at or above the average of its last 10
        month-end closes, "taiex_12m" at or above its close 12 month-ends before; true until those months exist. The
        data's last, unfinished month decides nothing."""
        cache = self.__dict__.setdefault("_monthly_risk", {})
        if kind not in cache:
            count = len(self.sessions)
            ends = [p for p in range(count - 1) if self.sessions[p + 1].month != self.sessions[p].month]
            closes = np.asarray([self.market[p] for p in ends], dtype=float)
            flags = np.ones(count, dtype=bool)
            for number, p in enumerate(ends):
                if kind == "taiex_10m":
                    window = closes[max(number - 9, 0):number + 1]
                    known = number >= 9 and np.isfinite(window).all()
                    on = not known or closes[number] >= window.mean()
                else:
                    known = number >= 12 and np.isfinite(closes[number]) and np.isfinite(closes[number - 12])
                    on = not known or closes[number] >= closes[number - 12]
                flags[p:ends[number + 1] if number + 1 < len(ends) else count] = on
            cache[kind] = flags
        return cache[kind]

    def eligible(self, rule: DailyRule, position: int, band: float = 1.0) -> np.ndarray:
        mask = ((self.panel.close[:, position] >= rule.min_price * band)
                & (self.turnover_20[:, position] >= rule.min_turnover * band)
                & (self.age[:, position] >= rule.min_history))
        if getattr(rule, "large_caps", 0):
            mask &= self.largest(math.ceil(rule.large_caps / band), position)
        return mask

    def largest(self, count: int, position: int) -> np.ndarray:
        """The ``count`` stocks with the largest market value at ``position`` (none without market values)."""
        values = self.matrix("market_cap")[:, position]
        known = np.isfinite(values)
        if known.sum() <= count:
            return known
        threshold = np.partition(values[known], -count)[-count]
        return known & (values >= threshold)

    def rising(self) -> np.ndarray:
        """symbols × sessions: the adjusted close above its TREND_WINDOW-session average (hold "trend")."""
        if "__rising__" not in self._cache:
            average = self._prices.rolling(TREND_WINDOW, min_periods=TREND_WINDOW).mean()
            self._cache["__rising__"] = np.ascontiguousarray((self._prices > average).to_numpy().T)
        return self._cache["__rising__"]

    def structure_up(self) -> np.ndarray:
        """symbols × sessions: the daily SMC structure is bullish (hold "structure", 2026-11-26) — the last break was
        a close above a swing high; a stock that never broke a swing point has no structure and is not kept by it."""
        if "__structure_up__" not in self._cache:
            self._cache["__structure_up__"] = np.ascontiguousarray(self.matrix(STRUCTURE_FACTOR) > 0)
        return self._cache["__structure_up__"]

    def gone(self) -> dict[str, int]:
        """symbol -> the session (position) on which an unsold holding of it becomes worthless (engine 1.3.1,
        ``write_off_position``); ``delisted`` (code -> delisting dates) is set by ``load``."""
        if "__gone__" not in self._cache:
            traded = np.isfinite(self.panel.close)
            steps = np.arange(traded.shape[1])
            delisted = getattr(self, "delisted", None) or {}
            output: dict[str, int] = {}
            for row, symbol in enumerate(self.symbols):
                days = steps[traded[row]]
                if not len(days):
                    continue
                at = write_off_position(self.sessions, int(days[-1]), delisted.get(symbol.split(".")[0], ()))
                if at is not None:
                    output[symbol] = at
            self._cache["__gone__"] = output
        return self._cache["__gone__"]

    def market_locks(self, at: str = "close") -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """symbols × sessions: traded (a close that day), closed locked at limit-up, closed locked at
        limit-down — the exchange's limits on the reference price (the previous traded close over the day's
        ex-rights unit factor) ± 10% (± 7% before 2015-06-01), rounded inward to the tick (engine 1.3.0).
        ``at="open"`` (2026-10-16): the same limits against the session's open (the opening auction)."""
        key = "__locks__" if at == "close" else "__locks_open__"
        if key in self._cache:
            return self._cache[key]
        close = self.panel.close
        traded = np.isfinite(close)
        up, down = self.price_limits()
        with np.errstate(invalid="ignore"):
            beyond = (close > up + 1e-6) | (close < down - 1e-6)   # 1.4.0: traded beyond them: no limit that day
            fill = close if at == "close" else np.where(np.isfinite(self.panel.open), self.panel.open, np.nan)
            traded = traded & np.isfinite(fill)
            locked_up = traded & np.isfinite(up) & (fill >= up - 1e-6) & ~beyond
            locked_down = traded & np.isfinite(down) & (fill <= down + 1e-6) & ~beyond
        self._cache[key] = (traded, locked_up, locked_down)
        return self._cache[key]

    def price_limits(self) -> tuple[np.ndarray, np.ndarray]:
        """symbols × sessions: the limit-up and limit-down prices market_locks judges by (2026-10-21: split out to be
        checked against the exchange's own, FinMind TaiwanStockPriceLimit — research/limits_check.py)."""
        if "__limits__" in self._cache:
            return self._cache["__limits__"]
        close = self.panel.close
        with np.errstate(divide="ignore", invalid="ignore"):
            growth = self.panel.adjusted / close
        previous_close = pd.DataFrame(close.T).ffill().shift(1).to_numpy().T
        previous_growth = pd.DataFrame(growth.T).ffill().shift(1).to_numpy().T
        with np.errstate(divide="ignore", invalid="ignore"):
            reference = previous_close / (growth / previous_growth)
        widened = np.array([day >= PRICE_LIMIT_WIDENED for day in self.sessions])[None, :]
        rate = np.where(widened, 0.10, 0.07)
        etf = np.array([symbol.split(".")[0].startswith("00") for symbol in self.symbols])[:, None]

        def tick(price: np.ndarray) -> np.ndarray:
            stock = np.select([price < 10, price < 50, price < 100, price < 500, price < 1_000],
                              [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)
            return np.where(etf, np.where(price < 50, 0.01, 0.05), stock)

        up_raw, down_raw = reference * (1 + rate), reference * (1 - rate)
        with np.errstate(invalid="ignore"):
            up = np.floor(up_raw / tick(np.nan_to_num(up_raw)) + 1e-9) * tick(np.nan_to_num(up_raw))
            down = np.ceil(down_raw / tick(np.nan_to_num(down_raw)) - 1e-9) * tick(np.nan_to_num(down_raw))
            for symbol, days in (getattr(self, "official_limits", None) or {}).items():
                row = self.row.get(symbol)
                if row is None:
                    continue
                for day, (low, high) in days.items():       # 1.4.0: an ex-rights day: the exchange's limits
                    position = self.index.get(day)
                    if position is not None:
                        down[row, position], up[row, position] = low, high
        self._cache["__limits__"] = (up, down)
        return up, down

    def smoothed(self, factor: str, sessions: int) -> np.ndarray:
        """The factor averaged over the last ``sessions`` sessions (symbols × sessions; days with no value
        are skipped, so a stock with fewer days averages what it has)."""
        if sessions <= 1:
            return self.matrix(factor)
        key = f"{factor}@{sessions}"
        if key not in self._cache:
            frame = pd.DataFrame(self.matrix(factor).T).rolling(sessions, min_periods=1).mean()
            self._cache[key] = np.ascontiguousarray(frame.to_numpy(dtype=np.float32).T)
        return self._cache[key]

    def ranked(self, rule: DailyRule, position: int, held=None) -> list[str]:
        mask = self.eligible(rule, position)
        eligibility = getattr(rule, "eligibility", "both")
        if held and (eligibility == "band" or (eligibility == "entry" and ENTRY_RANKS_HELD)):
            rows = [self.row[symbol] for symbol in held if symbol in self.row]
            if rows:
                kept = np.zeros_like(mask)
                kept[rows] = True
                if eligibility == "band":                     # holdings within the band stay ranked
                    mask = mask | (kept & self.eligible(rule, position, ELIGIBILITY_BAND))
                else:                                         # 1.6.0: "entry" — the lines decide the buys only
                    mask = mask | kept
        columns = {name: self.smoothed(name, getattr(rule, "smooth", 0))[:, position] for name in rule.factors}
        for values in columns.values():
            mask &= np.isfinite(values)
        if getattr(rule, "event", False):                     # 2026-12-11: no event, not ranked
            mask &= np.nan_to_num(next(iter(columns.values()))) > 0
        if not mask.any():
            return []
        if len(columns) == 1:
            name, weight = next(iter(rule.factors.items()))
            score = columns[name][mask] * (1 if weight > 0 else -1)
        else:
            score = np.zeros(int(mask.sum()))
            for name, weight in rule.factors.items():
                score += weight * _percentile(columns[name][mask])
        chosen = np.flatnonzero(mask)
        # 1.4.2 (2026-10-15): an equal score goes to the more liquid stock (20-session turnover), not the lower code
        order = np.lexsort((-self.turnover_20[chosen, position], -score))
        return [self.symbols[chosen[index]] for index in order]


def volatility_neutral(score: np.ndarray, volatility: np.ndarray, tenths: int = 10) -> np.ndarray:
    """symbols × sessions: each day, the stocks with a score and a volatility cut into ``tenths`` equal groups by
    volatility, the score's percentile within its group (0–1]; NaN for the others and for a day of fewer than 50."""
    output = np.full(score.shape, np.nan, dtype=np.float64)
    for column in range(score.shape[1]):
        known = np.isfinite(score[:, column]) & np.isfinite(volatility[:, column])
        rows = np.flatnonzero(known)
        if rows.size < 50:
            continue
        order = pd.Series(volatility[rows, column]).rank(method="first").to_numpy() - 1
        group = np.minimum((order * tenths // rows.size).astype(int), tenths - 1)
        output[rows, column] = pd.Series(score[rows, column]).groupby(group).rank(pct=True).to_numpy()
    return output


def _percentile(values: np.ndarray) -> np.ndarray:
    """0 (lowest) to 1 (highest). 1.4.2 (2026-10-15): equal values share their average rank — they were ranked by
    stock code, and for a factor where most stocks are equal (attention notices 83–93% at 0, EPS growth 16–23% at
    its cap, 8% exactly at the 52-week high) a later-listed code ranked higher for no reason."""
    if len(values) == 1:
        return np.ones(1)
    return (pd.Series(values).rank(method="average").to_numpy() - 1) / (len(values) - 1)


def check_days(sessions: list[date], check: str, from_weekday: int = 0) -> set[date]:
    if check == "daily":
        return set(sessions)
    if check == "weekly":
        seen, output = set(), set()
        for day in sessions:
            week = day.isocalendar()[:2]
            if week not in seen and day.weekday() >= from_weekday:
                seen.add(week)
                output.add(day)
        return output
    if check == "revenue":
        # 2026-10-10: once a month after every monthly revenue is public. The deadline is the 10th, moved to
        # the next session when it is not one; decide on the session after it.
        output: set[date] = set()
        by_month: dict[tuple[int, int], list[date]] = defaultdict(list)
        for day in sessions:
            if day.day >= 10:
                by_month[(day.year, day.month)].append(day)
        for days in by_month.values():
            if len(days) >= 2:
                output.add(sorted(days)[1])
        return output
    return {day for day, _amount in STANDARD_PLAN.schedule(sessions, sessions[0], sessions[-1])} if sessions else set()


ROUND_TRIP = 2 * 0.001425 + 0.003 + 2 * 0.002          # fee both ways, the sell tax, slippage both ways
DEVELOPMENT_END = date(2020, 9, 30)
SWITCH_KEEP = 16                                       # rules whose ``switch_mapping`` stays in memory


def switch_mapping(fp: FactorPanel, rule: DailyRule):
    """(percentiles symbols × sessions, gain(percentile) -> expected next-20-session excess) for ``cost1``: the
    rule's score as a percentile among the stocks it ranks, and the average next-20-session return above the
    eligible median of each tenth of that percentile, on the development period's weekly sessions only,
    made non-decreasing (a better rank never expects less)."""
    from quant_platform.research.consensus import member_percentiles

    # 2026-10-30 (S9-W39): kept by what the mapping is made of — the factors and their weights, the smoothing and the
    # stock filter (``member_percentiles``) — not by the rule: 1,594 forward accounts with this switch each ranked
    # every session since 2013 again (427 of the after-close's 755 CPU seconds), most of them variants with the same
    # factors (another holding style, a market filter)
    made_of = json.dumps([list(rule.factors.items()), getattr(rule, "smooth", 0), rule.min_price, rule.min_turnover,
                          rule.min_history, getattr(rule, "large_caps", 0)])
    key = f"__switch__{made_of}"
    if key in fp._cache:
        fp._cache[key] = fp._cache.pop(key)              # the most recently used last
        return fp._cache[key]
    # 2026-10-29: one rule's percentiles are symbols × sessions (15-30 MB); kept for every rule, a run over the 3,391
    # forward accounts grew to 35-40 GB and the machine ran out of memory seven times on 10-28 — the last SWITCH_KEEP
    # rules' are kept (a blend's sleeves use theirs side by side)
    # 2026-11-02: other entries are keyed by tuples (factor_timing's spreads); 1,714 rules of the 1.6.0 rebuild stopped here
    kept = [name for name in fp._cache if isinstance(name, str) and name.startswith("__switch__")]
    for stale in kept[:max(0, len(kept) - (SWITCH_KEEP - 1))]:
        del fp._cache[stale]
    percentiles = member_percentiles(fp, rule.model_copy(update={"switching": "none"}))
    prices = fp.panel.filled
    sums, counts = np.zeros(10), np.zeros(10)
    positions = [fp.index[day] for day in sorted(check_days([day for day in fp.sessions
                                                             if RECENT_START <= day <= DEVELOPMENT_END], "weekly"))]
    for position in positions:
        later = position + 20
        if later >= prices.shape[1] or fp.sessions[later] > DEVELOPMENT_END:
            continue
        with np.errstate(invalid="ignore", divide="ignore"):
            returns = prices[:, later] / prices[:, position] - 1
        column = percentiles[:, position]
        known = np.isfinite(column) & np.isfinite(returns)
        if known.sum() < 20:
            continue
        excess = returns[known] - np.median(returns[known])
        bins = np.minimum((column[known] * 10).astype(int), 9)
        np.add.at(sums, bins, excess)
        np.add.at(counts, bins, 1)
    if not counts.sum():                     # 2026-10-25: without these years every swap looked worthless
        raise ValueError("看成本才換股需要 2015-06～2020-09 的股價（載入的資料沒有這段）")
    means = np.maximum.accumulate(np.where(counts > 0, sums / np.maximum(counts, 1), 0.0))

    def gain(percentile: float) -> float:
        if not np.isfinite(percentile):
            return float(means[0])
        return float(means[min(int(percentile * 10), 9)])

    fp._cache[key] = (percentiles, gain)
    return fp._cache[key]


def daily_rankings(fp: FactorPanel, rule: DailyRule, start: date, end: date, fixed: dict | None = None,
                   trace: dict | None = None) -> dict[date, list[str]]:
    """The holdings the rule wants on each session it acts: on its decision days, keep a holding while it ranks
    within top × keep (or while the hold rule keeps it), fill up with the best others; on every session (engine
    1.5.0) the standing exits — the stop-loss, the learned exit, the market filter, the trend exit — and the orders the
    market refused, looked at again: a refused sell is sold if the rule still would, a place whose buy was refused is
    filled with the best stock the rule would buy that day; the other holdings are not touched until the next decision.
    2026-10-15 (research/decisions.py): ``fixed`` — the decisions already taken up to ``fixed["through"]`` are taken
    as they were made, only later sessions are ranked; ``trace`` receives the refused orders pending each session and
    (2026-10-19, 使用者：每一筆買賣要有原因) ``trace["why"]``: for each session decided here, why each stock came in or
    left — its place in the day's ranking, the keep zone, the hold rule, the stop-loss, the market filter.
    2026-10-29: without ``fixed`` or ``trace``, once per run where the run remembers (``remember``); each caller gets
    its own copy."""
    if fixed is None and trace is None and getattr(fp, "_memo", None) is not None:
        found = remember(fp, fp, ("rankings", _key(rule), start, end), lambda: _rankings(fp, rule, start, end))
        return {day: list(names) for day, names in found.items()}
    return _rankings(fp, rule, start, end, fixed, trace)


def _rankings(fp: FactorPanel, rule: DailyRule, start: date, end: date, fixed: dict | None = None,
              trace: dict | None = None) -> dict[date, list[str]]:
    sessions = [day for day in fp.sessions if start <= day <= end]
    checks = check_days(sessions, rule.check, getattr(rule, "check_day", 0))
    output: dict[date, list[str]] = {}
    current: list[str] = []
    bought: dict[str, int] = {}
    peak: dict[str, float] = {}           # R7: highest adjusted close since bought
    stopped: dict[str, int] = {}          # R7: session count of the last stop-out (or learned exit)
    buy_price: dict[str, float] = {}      # C1b: adjusted close on the buying session
    exit_agent = None
    switch = switch_mapping(fp, rule) if getattr(rule, "switching", "none") != "none" else None
    if getattr(rule, "exit_model", "none") != "none" and getattr(fp, "models", None) is not None:
        from quant_platform.research.exits import EXIT_VERSION, ExitAgent

        exit_agent = ExitAgent(fp, Path(fp.models) / EXIT_VERSION)
        if rule.exit_model in TECH_EXITS:
            from quant_platform.research.tech_rl import TechAgent

            factor = TECH_EXITS[rule.exit_model]
            exit_agent = TechAgent(fp, Path(fp.models) / TECH_FACTOR_VERSION[factor], factor)
    opening = getattr(rule, "execution", "same") == "open"
    locks = ((fp.market_locks("open") if opening else fp.market_locks()) if hasattr(fp, "market_locks") else None)
    # "split" (2026-10-22): a buy is refused by the close's limit-up, a sell by the open's limit-down
    sell_locks = (fp.market_locks("open") if getattr(rule, "execution", "same") == "split" and hasattr(fp, "market_locks")
                  else None)
    gone = fp.gone() if hasattr(fp, "gone") else {}
    lag = lag_of(rule)
    hold = getattr(rule, "hold", "days")
    cooldown = getattr(rule, "cooldown", STOP_COOLDOWN)
    entry_only = getattr(rule, "eligibility", "both") == "entry"
    banded = getattr(rule, "eligibility", "both") == "band"
    bear_rule = (rule.model_copy(update={"factors": dict(rule.bear_factors)}) if getattr(rule, "bear_factors", None)
                 else None)
    tracked =bool(rule.stop_loss) or exit_agent is not None
    risk_veto = getattr(rule, "risk_veto", "none")
    winners = float(getattr(rule, "winner_hold", 0.0) or 0.0)
    again: set[int] = set()               # decisions kept before 1.5.0 with again_after: decide in full that session
    pending_sells: set[str] = set()       # 1.5.0: sells the market refused, looked at again every session
    pending_slots = 0                     # 1.5.0: places whose buy the market refused, filled again every session
    through = fixed["through"] if fixed else None
    if fixed and fixed.get("pending"):
        pending_sells = set(fixed["pending"].get("sells") or ())
        pending_slots = int(fixed["pending"].get("slots") or 0)
    elif fixed and fixed.get("again_after"):
        following = next((count for count, day in enumerate(sessions) if day > through), None)
        if following is not None:
            again.add(following)
    pending_before: dict[date, dict] = {}

    def track(symbols: list[str], position: int) -> None:
        for symbol in symbols:
            price = fp.price(symbol, position)
            if np.isfinite(price):
                peak[symbol] = max(peak.get(symbol, price), price)

    def keeps(symbol: str, count: int, keep_zone: set, eligible: set, rising) -> bool:
        """The rule's hold: in the keep zone; else, while eligible (or always, eligibility "entry"), still rising
        (hold "trend"), its structure still bullish (hold "structure") or held less than min_hold sessions."""
        if symbol in keep_zone:
            return True
        if symbol not in eligible and not entry_only:
            return False
        if hold in STATE_HOLDS:
            row = fp.row.get(symbol)
            return row is not None and bool(rising[row])
        return count - bought.get(symbol, count) < rule.min_hold

    def fill(ranked: list[str], kept: list[str], places: int, position: int) -> list[str]:
        """Up to ``places`` new picks, best first: not held, not vetoed, within the industry cap."""
        if places <= 0:
            return []
        limit = rule.industry_limit
        counts: dict[str, int] = defaultdict(int)
        if limit:
            for symbol in kept:
                counts[fp.industry(symbol)] += 1
        group_limit = rule.cluster_limit                 # R2: the groups that moved together
        groups: dict[int, int] = defaultdict(int)
        if group_limit:
            for symbol in kept:
                groups[fp.cluster(symbol, position)] += 1
        vetoed = fp.news_vetoed(position) if getattr(rule, "news_veto", "none") == "v1" else set()
        if getattr(rule, "exclude", "none") == "v1":
            vetoed = vetoed | fp.excluded(position)       # no new buys; holdings keep their usual rules
        elif getattr(rule, "exclude", "none") in VETO_FACTORS:      # 2026-10-22: chips dispersing, no new buys
            for factor in VETO_FACTORS[rule.exclude]:
                vetoed = vetoed | fp.holder_vetoed(position, factor)
        elif getattr(rule, "exclude", "none") in SIGNAL_VETOES:     # 2026-11-25: an SMC signal in force, no new buys
            vetoed = vetoed | fp.signal_vetoed(position, SIGNAL_VETOES[rule.exclude])
        elif getattr(rule, "exclude", "none") in HOT_VETOES:        # 2026-12-07: the most-traded, no new buys
            if rule.exclude == "q1" or not fp.risk_on(position):     # "q1b": only below the 200-session average
                vetoed = vetoed | fp.hot_vetoed(position)
        elif getattr(rule, "exclude", "none") == HOT_ONLY:          # 2026-12-10: new buys only among the most-traded
            vetoed = vetoed | (set(fp.symbols) - fp.hot_vetoed(position))
        if exit_agent is not None and hasattr(exit_agent, "refuses"):
            vetoed = vetoed | exit_agent.refuses(position)  # tech1: the robot buys only what it wants
        if risk_veto == "meta1":              # 2026-10-20: the meta-label model expects it to lose to 0050
            vetoed = vetoed | fp.meta_vetoed(position)
        elif risk_veto == "r3":               # 2026-10-17: the vol-neutral model, the riskiest tenth of each group
            vetoed = vetoed | fp.risky_neutral(position)
        elif risk_veto == "dl1m" and fp.risk_on(position):
            pass                              # 2026-10-25: the bear-only veto rests above the 200-session average
        elif risk_veto != "none":
            vetoed = vetoed | fp.risky(position, RISK_VETO_SHARE)   # the deep risk model: not the riskiest tenth
        held, chosen = set(kept), []
        for symbol in ranked:
            if len(chosen) >= places:
                break
            if symbol in held or symbol in vetoed:
                continue
            if limit and counts[fp.industry(symbol)] >= limit:
                continue                          # this industry is full: the next best from another
            if group_limit and groups[fp.cluster(symbol, position)] >= group_limit:
                continue                          # R2: this group of stocks that move together is full
            if limit:
                counts[fp.industry(symbol)] += 1
            if group_limit:
                groups[fp.cluster(symbol, position)] += 1
            chosen.append(symbol)
        return chosen

    for count, day in enumerate(sessions):
        if count + lag >= len(sessions):
            break                             # 1.4.0 "next": decided on the last day, filled after the period
        position = fp.index[day]
        when = sessions[count + lag]          # the session the orders fill (the output's key)
        act = fp.index[when]
        if trace is not None and (pending_sells or pending_slots):
            pending_before[day] = {"sells": sorted(pending_sells), "slots": pending_slots}
        if through is not None and when <= through:    # 2026-10-15: a decision already taken stays as it was
            if when in fixed["days"]:
                previous, current = current, list(fixed["days"][when])
                if rule.stop_loss:            # 1.5.0: a holding that left below its stop was stopped out
                    for symbol in previous:
                        price = fp.price(symbol, position)
                        if (symbol not in current and symbol in peak and np.isfinite(price)
                                and price < peak[symbol] * (1 - rule.stop_loss)):
                            stopped[symbol] = count
                bought = {symbol: bought.get(symbol, count) for symbol in current}
                peak = {symbol: peak[symbol] for symbol in current if symbol in peak}
                if exit_agent is not None or winners:
                    buy_price = {symbol: buy_price.get(symbol, fp.price(symbol, position)) for symbol in current}
                output[when] = list(current)
            if tracked:
                track(current, position)      # 1.5.0: the highest close since bought, through the kept days too
            continue
        lost = [symbol for symbol in current if gone.get(symbol, len(fp.sessions)) <= position]
        if lost:                              # 1.3.1: delisted before it was sold — worthless, off the list
            current = [symbol for symbol in current if symbol not in lost]
            pending_sells -= set(lost)
        holding = list(current)
        refused_before = set(pending_sells)
        decide = day in checks or count in again
        if tracked and current:
            track(current, position)
        out: set[str] = set()                 # 1.5.0: the stop-loss, every session
        cause: dict[str, str] = {}            # 2026-10-19: why a holding was forced out
        if rule.stop_loss:
            for symbol in current:
                price = fp.price(symbol, position)
                if np.isfinite(price) and price < peak[symbol] * (1 - rule.stop_loss):
                    out.add(symbol)
                    stopped[symbol] = count
                    cause[symbol] = f"從買進後的最高價跌超過 {rule.stop_loss:.0%}（停損）"
        if current and (risk_veto == "dl1x" or (risk_veto == "dl1m" and not fp.risk_on(position))):
            # the deep risk model: the riskiest twentieth sold, every session (dl1m: below the 200-session average)
            risky_out = {symbol for symbol in current if symbol in fp.risky(position, RISK_EXIT_SHARE)}
            out |= risky_out
            cause.update({symbol: "深度風險模型：下跌機率最高的 5%" for symbol in risky_out})
        if current and getattr(rule, "exclude", "none") in SIGNAL_EXITS:
            # 2026-11-27 (SMC 第四版): the signal that bars a buy also sells a holding, every session
            marked = fp.signal_vetoed(position, SIGNAL_VETOES[rule.exclude])
            turned = {symbol for symbol in current if symbol in marked and symbol not in out}
            out |= turned
            cause.update({symbol: "日線結構轉空（收盤跌破波段低點），照 SMC 的時機賣出" for symbol in turned})
        risk_off = rule.market_filter != "none" and not fp.risk_on(position, rule.market_filter)
        if not decide:
            if not (current or pending_slots):
                continue
            standing = out or risk_off or lost or pending_sells or pending_slots
            if not standing and exit_agent is None and hold not in STATE_HOLDS:
                continue
        # 2026-10-28 (空頭防護第六版): below TAIEX's 200-session average the decision ranks by the defensive factors
        defensive = bear_rule is not None and not fp.risk_on(position)
        ranking_rule = bear_rule if defensive else rule
        ranked = (fp.ranked(ranking_rule, position, held=current) if banded or (entry_only and ENTRY_RANKS_HELD)
                  else fp.ranked(ranking_rule, position))
        if exit_agent is not None and current:
            left = [symbol for symbol in current if symbol not in out]
            held_for = {symbol: count - bought[symbol] for symbol in left}
            for symbol in exit_agent.sells(position, left, held_for, buy_price, peak, ranked):
                out.add(symbol)
                stopped[symbol] = count
                cause[symbol] = "出場模型判斷賣出"
        if stopped:
            barred = {symbol for symbol, at in stopped.items() if count - at < cooldown}
            ranked = [symbol for symbol in ranked if symbol not in barred]
        keep_zone, eligible = set(ranked[: rule.top * rule.keep]), set(ranked)
        rising = (fp.structure_up()[:, position] if hold == "structure"
                  else fp.rising()[:, position] if hold == "trend" or winners else None)
        above = fp.rising()[:, position] if winners and hold == "structure" else rising     # winner_hold: the average
        asked = 0
        if risk_off:                          # the market filter: no stocks (1.5.0: every session)
            wanted: list[str] = []
        elif decide:
            staying = [symbol for symbol in current if symbol not in out]
            kept = [symbol for symbol in staying if keeps(symbol, count, keep_zone, eligible, rising)]
            if switch is not None:            # cost1: keep a leaving holding unless swapping pays a round trip
                percentiles, gain = switch
                leaving = sorted((symbol for symbol in staying if symbol not in kept and symbol in eligible),
                                 key=lambda symbol: percentiles[fp.row[symbol], position])
                waiting = [symbol for symbol in ranked if symbol not in staying][: len(leaving)]
                for symbol, replacement in zip(leaving, waiting):
                    if (gain(percentiles[fp.row[replacement], position]) - gain(percentiles[fp.row[symbol], position])
                            <= ROUND_TRIP):
                        kept.append(symbol)
            if winners:                       # 2026-10-20: a winner up winner_hold and above its average runs on
                for symbol in staying:
                    row = fp.row.get(symbol)
                    if (symbol not in kept and symbol in eligible and row is not None and above[row]
                            and symbol in buy_price and buy_price[symbol] > 0
                            and fp.price(symbol, position) / buy_price[symbol] - 1 >= winners):
                        kept.append(symbol)
            wanted = kept + fill(ranked, kept, rule.top - len(kept), position)
        else:                                 # between decisions: the exits and the refused orders only
            wanted = [symbol for symbol in current if symbol not in out]
            if hold in STATE_HOLDS:           # 1.4.3: out of the zone and below its average: sold that session
                wanted = [symbol for symbol in wanted if keeps(symbol, count, keep_zone, eligible, rising)]
            elif pending_sells:               # a refused sell: sold if the rule still would
                wanted = [symbol for symbol in wanted
                          if symbol not in pending_sells or keeps(symbol, count, keep_zone, eligible, rising)]
            asked = min(pending_slots, max(0, rule.top - len(wanted)))
            chosen = fill(ranked, wanted, asked, position)
            asked -= len(chosen)              # places the rule could not fill today: tried again tomorrow
            wanted = wanted + chosen
        refused_buys, refused_sells = 0, set()
        if locks is not None:                 # 1.3.0: what the market lets the rule do at this close
            traded, locked_up, locked_down = locks
            final = []
            for symbol in wanted:
                row = fp.row.get(symbol)
                if symbol not in holding and row is not None and (not traded[row, act] or locked_up[row, act]):
                    refused_buys += 1          # not bought: limit-up or no trade today
                    continue
                final.append(symbol)
            sell_traded, sell_down = (sell_locks[0], sell_locks[2]) if sell_locks is not None else (traded, locked_down)
            for symbol in holding:
                row = fp.row.get(symbol)
                if symbol not in wanted and row is not None and (not sell_traded[row, act] or sell_down[row, act]):
                    refused_sells.add(symbol)  # not sold: limit-down or no trade today (a suspension too)
                    final.append(symbol)
            wanted = final
        pending_sells = refused_sells
        pending_slots = 0 if risk_off else refused_buys + asked
        if not decide and not lost and set(wanted) == set(holding):
            continue
        if trace is not None and set(wanted) != set(holding):
            places = {symbol: number for number, symbol in enumerate(ranked, start=1)}
            zone = rule.top * rule.keep

            def why_in(symbol: str) -> str:
                place = places.get(symbol)
                where = f"（當天第 {place} 名）" if place else ""
                bear = "；大盤在 200 日均線下，用防禦因子排名" if defensive else ""
                if decide:
                    return f"新進前 {rule.top} 名{where}{bear}"
                return f"補進前一天沒買到的位置{where}{bear}"

            def why_out(symbol: str) -> str:
                if symbol in cause:
                    return cause[symbol]
                if risk_off:
                    return "大盤跌破 200 日均線，全部出場（大盤濾網）"
                if symbol not in eligible and entry_only and hold == "structure":
                    return "買進的訊號已經過期，而且日線結構轉空（收盤跌破波段低點）"
                if symbol not in eligible:
                    if banded:
                        return "不再符合選股條件（股價或成交值低於門檻的七成，或沒有分數）"
                    return "不再符合選股條件（股價低於門檻、成交值不足或沒有分數）"
                place = places.get(symbol)
                text = f"跌出前 {zone} 名（當天第 {place} 名）"
                if defensive:
                    text = "大盤在 200 日均線下，改用防禦因子排名：" + text
                if hold == "trend":
                    text += "，而且跌破月線"
                elif hold == "structure":
                    text += "，而且日線結構轉空（收盤跌破波段低點）"
                elif rule.min_hold:
                    text += f"；這個策略設定買進後至少持有 {rule.min_hold} 個交易日，已滿"
                if switch is not None and decide:
                    text += "；換成排名更前的股票，扣掉一來一回的成本仍划算"
                if symbol in refused_before:
                    text = "前一天跌停或沒成交賣不掉，今天賣出：" + text
                return text
            notes = {symbol: why_in(symbol) for symbol in wanted if symbol not in holding}
            notes.update({symbol: why_out(symbol) for symbol in holding if symbol not in wanted})
            trace.setdefault("why", {})[when] = notes
        current = wanted
        bought = {symbol: bought.get(symbol, count) for symbol in current}
        if tracked:
            peak = {symbol: peak[symbol] if symbol in peak else fp.price(symbol, position) for symbol in current}
        if exit_agent is not None or winners:
            buy_price = {symbol: buy_price.get(symbol, fp.price(symbol, position)) for symbol in current}
        output[when] = list(current)
    if trace is not None:
        trace["pending"] = pending_before
        trace["pending_after"] = ({"sells": sorted(pending_sells), "slots": pending_slots}
                                  if pending_sells or pending_slots else None)
    return output


# --- simulation --------------------------------------------------------------------------------
def simulate_daily(data: LegacyData, rule: DailyRule | None, costs: CostModel, start: date, end: date,
                   ranks: dict[date, list[str]] | None = None, plan=None,
                   ledger: list[dict[str, object]] | None = None,
                   snapshots: dict | None = None, weights: dict[date, dict[str, float]] | None = None,
                   parked: set[date] | None = None, exposure: dict[date, float] | None = None,
                   targets: dict[date, dict[str, float]] | None = None, retry_topups: bool = False) -> RunResult:
    """``rule=None`` is the benchmark: the same cash flow into 0050 on the day it arrives. ``targets`` (2026-10-16,
    a free rule): each session's weight per stock, the rest cash — every holding sold, trimmed or bought to its
    weight, a trade placed only when its minimum fee is at most 2% of it. ``weights``:
    each pick's share of the stock part on its check day (equal when absent). ``parked``: days the stock
    part is held in 0050 (the stocks are sold and 0050 bought the same close; on the first day after,
    the 0050 above the core is sold and the picks bought). ``retry_topups`` (2026-11-13, a diagnostic — off in engine
    daily-1.6.1 until the owner decides): a top-up of a stock already held, refused at a locked limit-up close, is
    tried again the next session, as the trading rules say of a blocked order; without it the cash waits for the next
    decision or contribution day (docs/research/results.md「2026-11-13 空頭防護第一次在前向動作」)."""
    plan = plan or SeedPlan()
    sessions = [day for day in data.sessions if start <= day <= end]
    contributions = plan.schedule(sessions, start, end)
    by_day = dict(contributions)
    result = RunResult(rule.rule_hash[:12] if rule else "dca_0050", sessions, [], [], contributions)
    cash, units = 0.0, defaultdict(float)
    basis: dict[str, float] = defaultdict(float)   # 2026-10-30: what the shares held cost (fees in; as the forward page)
    picks: list[str] = []
    shares_of: dict[str, float] = {}
    was_parked = False
    applied = 1.0                                # share of the stock part invested (vol_scale; the rest is cash)
    minimum = max(rule.min_trade, 1.0) if rule else 1.0

    def price(symbol: str, day: date) -> float:
        series = data.closes.get(symbol, {})
        return series[day] if day in series else (data.last_close(symbol, day) or 0.0)

    blocked = False                              # an order the market refused today: try again tomorrow

    execution = getattr(rule, "execution", "same") if rule is not None else "same"
    opens = getattr(data, "opens", None) or {}

    def fill_base(symbol: str, day: date, side: str = "BUY") -> float | None:
        """The price an order fills around: the close, or the open for the opening auction (2026-10-16; "split",
        2026-10-22: the sells)."""
        if (execution == "open" or (execution == "split" and side == "SELL")) and symbol != BENCHMARK:
            value = opens.get(symbol, {}).get(day)
            return value if value and data.closes.get(symbol, {}).get(day) is not None else None
        return data.closes.get(symbol, {}).get(day)

    def refused(symbol: str, day: date, side: str) -> bool:
        """The market's rule: no trade on a session without a close, no buy at a locked limit-up close, no
        sell at a locked limit-down close (for the opening auction: the open)."""
        nonlocal blocked
        close = fill_base(symbol, day, side)
        locked = False
        if close is not None:
            low, high = price_limits(data, symbol, day)
            locked = (high is not None and side == "BUY" and close >= high - 1e-6) or \
                     (low is not None and side == "SELL" and close <= low + 1e-6)
        if close is None or locked:
            blocked = True
            if ledger is not None:
                reason = "沒有成交" if close is None else ("漲停買不到" if side == "BUY" else "跌停賣不掉")
                ledger.append({"day": day, "symbol": symbol, "side": "BLOCKED", "order": side, "reason": reason})
            return True
        return False

    def stuck(symbol: str, day: date) -> bool:
        """No trade today, or a close locked at limit-down."""
        close = data.closes.get(symbol, {}).get(day)
        if close is None:
            return True
        low = price_limits(data, symbol, day)[0]
        return low is not None and close <= low + 1e-6

    gone = write_off_days(data)
    free_goals = targets                         # (the rule branch below has a local ``targets`` of its own)
    last_goal: dict[str, float] = {}
    actions = getattr(data, "actions", None) or {}
    reductions = (getattr(data, "notes", None) or {}).get("reductions") or {}   # 1.5.0: shares exchanged, money back
    owed: list[tuple[date, float, str]] = []     # 1.4.0: (payment session, NT$, symbol) — dividends not yet paid
    coming: list[tuple[date, float, str, date]] = []   # 1.5.0: (distribution session, shares, symbol, ex-date)
    short: set[str] = set()                      # 1.4.0: bought less than wanted today (the turnover cap)
    calendar = data.sessions
    where = {session: number for number, session in enumerate(calendar)}

    def payment_session(ex_day: date, paid: date | None) -> date:
        import bisect

        if paid is not None:
            place = bisect.bisect_left(calendar, paid)
        else:
            place = where.get(ex_day, bisect.bisect_left(calendar, ex_day)) + PAY_LAG
        return calendar[place] if place < len(calendar) else date.max

    def order_fee(shares: float, fill: float, day: date) -> int:
        """The fee per order part: the round lots and the odd lot are two orders, each with its minimum."""
        return _order_fee(costs, shares, fill, day)

    most = participation(rule)
    topups: set[date] = set()                    # 1.5.0: the sessions whose idle cash tops up the picks
    if rule is not None and free_goals is None and getattr(rule, "reinvest", "decision") == "decision":
        lag = lag_of(rule)
        decided = check_days(sessions, rule.check, getattr(rule, "check_day", 0))
        topups = {sessions[number + lag] for number, session in enumerate(sessions)
                  if session in decided and number + lag < len(sessions)}

    def share_of(side: str) -> float:
        """``most``, or OPEN_PARTICIPATION for a fill in the opening auction."""
        return OPEN_PARTICIPATION if execution == "open" or (execution == "split" and side == "SELL") else most

    def capacity(symbol: str, day: date, fill: float, side: str = "BUY") -> float:
        """Whole shares the session can take: ``most`` of the stock's turnover that day."""
        turnover = data.traded_value.get(symbol, {}).get(day)
        return float("inf") if not turnover or symbol == BENCHMARK else math.floor(share_of(side) * turnover / fill)

    def cut(symbol: str, day: date, side: str) -> None:
        nonlocal blocked
        blocked = True
        if ledger is not None:
            ledger.append({"day": day, "symbol": symbol, "side": "BLOCKED", "order": side,
                           "reason": f"超過當天成交值 {share_of(side):.1%}，其餘下個交易日再{'買' if side == 'BUY' else '賣'}"})

    def buy(symbol: str, budget: float, day: date, why: str = "") -> None:
        """``why`` (2026-10-25, 使用者質疑「漲到目標比重兩倍賣回」): the reason written on the order."""
        nonlocal cash
        close = fill_base(symbol, day)
        if budget <= 0:
            return
        if refused(symbol, day, "BUY"):
            if retry_topups and units[symbol] > 0:     # a held stock's top-up: tried again tomorrow (``topping``)
                short.add(symbol)
            return
        fill = fill_price(close, "BUY", costs.slippage_bps, _tick(symbol))
        high = price_limits(data, symbol, day)[1]
        if high is not None:
            fill = min(fill, high)                 # 1.4.0: never above the day's limit-up price
        shares = affordable_shares(min(budget, cash), fill, costs)
        while shares > 0 and shares * fill + order_fee(shares, fill, day) > min(budget, cash) + 1e-9:
            shares -= 1
        room = capacity(symbol, day, fill, "BUY")
        if shares > room:
            shares = int(room)
            short.add(symbol)
            cut(symbol, day, "BUY")
        if shares > 0:
            fee = order_fee(shares, fill, day)
            cash -= shares * fill + fee
            units[symbol] += shares
            basis[symbol] += shares * fill + fee
            result.trades += 1
            result.fees += fee
            result.bought += shares * fill
            if ledger is not None:
                ledger.append({"day": day, "symbol": symbol, "side": "BUY", "shares": shares, "price": fill,
                               "fee": fee, "tax": 0, **({"why": why} if why else {})})

    def sell_all(symbol: str, day: date, amount: float | None = None, why: str = "") -> None:
        """Sell the whole holding, or whole shares worth about ``amount``; ``why`` is written on the order."""
        nonlocal cash
        close = fill_base(symbol, day, "SELL")
        if units[symbol] <= 0 or refused(symbol, day, "SELL"):
            return
        shares, fill = units[symbol], fill_price(close, "SELL", costs.slippage_bps, _tick(symbol))
        low = price_limits(data, symbol, day)[0]
        if low is not None:
            fill = max(fill, low)                  # 1.4.0: never below the day's limit-down price
        if amount is not None:
            shares = min(shares, float(math.floor(amount / fill)))
            if shares <= 0:
                return
        room = capacity(symbol, day, fill, "SELL")
        if shares > room:
            shares = float(room)
            cut(symbol, day, "SELL")
            if shares <= 0:
                return
        amount = shares * fill
        fee, tax = order_fee(shares, fill, day), costs.tax(amount, _tax_kind(symbol), "SELL")
        cash += amount - fee - tax
        basis[symbol] -= basis[symbol] * min(1.0, shares / units[symbol])
        units[symbol] -= shares
        if units[symbol] < 1e-9:
            units[symbol] = 0.0
            basis[symbol] = 0.0
        result.trades += 1
        result.fees += fee
        result.taxes += tax
        result.sold += amount
        if ledger is not None:
            ledger.append({"day": day, "symbol": symbol, "side": "SELL", "shares": shares, "price": fill,
                           "fee": fee, "tax": tax, **({"why": why} if why else {})})

    def counted_now(day: date, kept: float) -> tuple[float, float, float]:
        counted = sold_all = kept
        paper = 0.0
        for symbol, count in owned.items():
            amount = count * price(symbol, day) * (1 - costs.slippage_bps / 10_000)
            if amount <= 0:
                continue
            net = amount - costs.fee(amount) - costs.tax(amount, _tax_kind(symbol), "SELL")
            sold_all += net
            counted += min(basis.get(symbol, 0.0), net)
            paper += max(0.0, net - basis.get(symbol, 0.0))
        return counted, sold_all, paper

    month_ends = {day for day, after in zip(sessions, sessions[1:]) if after.month != day.month}
    for day in sessions:
        retry, blocked = blocked, False
        topping, short = short, set()
        if owed and owed[0][0] <= day:            # 1.4.0: dividends paid today
            owed.sort()
            while owed and owed[0][0] <= day:
                _when, amount, symbol = owed.pop(0)
                cash += amount
                if ledger is not None:
                    ledger.append({"day": day, "symbol": symbol, "side": "PAID", "amount": round(amount, 2)})
        if coming and min(coming)[0] <= day:      # 1.5.0: a stock dividend's shares arrive on the distribution day
            coming.sort()
            while coming and coming[0][0] <= day:
                _when, whole, symbol, declared = coming.pop(0)
                units[symbol] += whole
                if ledger is not None:                 # owned since the ex-date (its ADJUST); now they can be sold
                    ledger.append({"day": day, "symbol": symbol, "side": "CREDIT", "shares": whole, "declared": declared})
        for symbol in [held for held, count in units.items() if count > 0]:
            action = actions.get(symbol, {}).get(day) if actions else None
            count = units[symbol]
            if action is not None:                 # 1.4.0: an ex-rights / ex-dividend day, as a holder lives it
                if action.cash > 0:
                    gross = count * action.cash
                    premium = health_premium(gross, day)
                    owed.append((payment_session(day, action.paid), gross - premium, symbol))
                    if ledger is not None:
                        ledger.append({"day": day, "symbol": symbol, "side": "DIVIDEND", "cash": round(gross, 2),
                                       "premium": premium, "net": round(gross - premium, 2),
                                       "paid": payment_session(day, action.paid)})
                if action.shares > 0:
                    whole, _fraction = whole_shares(count, action.shares)   # the fraction: lost (the transfer fee)
                    if whole:                      # 1.5.0: owned from the ex-date, sellable from the distribution
                        credited = payment_session(day, action.paid)
                        owned_before = count + sum(item[1] for item in coming if item[2] == symbol)
                        coming.append((credited, float(whole), symbol, day))
                        if ledger is not None:
                            ledger.append({"day": day, "symbol": symbol, "side": "ADJUST", "kind": "stock_dividend",
                                           "factor": (owned_before + whole) / owned_before, "shares": whole,
                                           "credited": credited})
            elif symbol in reductions and day in reductions[symbol]:
                kept, refund = reductions[symbol][day]     # 1.5.0: a capital reduction, as the exchange set it
                after = float(math.floor(count * kept + 1e-9))
                units[symbol] = after
                if refund > 0:
                    cash += count * refund
                if ledger is not None:
                    ledger.append({"day": day, "symbol": symbol, "side": "ADJUST", "kind": "reduction",
                                   "factor": after / count, "shares": after - count})
                    if refund > 0:
                        ledger.append({"day": day, "symbol": symbol, "side": "REFUND",
                                       "cash": round(count * refund, 2)})
            else:
                factor = data.factors.get(symbol, {}).get(day, 1.0)
                if factor != 1.0:                  # a split or capital change: whole shares, the fraction lost
                    units[symbol] = float(math.floor(count * factor + 1e-9))
                    if ledger is not None:                 # "shares": the change, so ledgers of many accounts add up
                        ledger.append({"day": day, "symbol": symbol, "side": "ADJUST", "kind": "split",
                                       "factor": units[symbol] / count if count else factor,
                                       "shares": units[symbol] - count})
            if symbol in gone and gone[symbol] <= day:     # 1.3.1: delisted before it was sold: worthless
                if ledger is not None:
                    ledger.append({"day": day, "symbol": symbol, "side": "SELL", "shares": units[symbol],
                                   "price": 0.0, "fee": 0.0, "tax": 0.0, "reason": "下市，持股歸零"})
                units[symbol] = 0.0
                basis[symbol] = 0.0                # worthless: its cost is lost (not in the money counted)
        contribution = by_day.get(day, 0.0)
        cash += contribution
        if free_goals is not None:                 # 2026-10-16: the free rule's weights (RL 4.0)
            goal = free_goals.get(day)
            if goal is None and retry:
                goal = last_goal
            if goal is not None:
                last_goal = goal
                floor = 50 * order_fee(1, 100.0, day)          # a trade whose minimum fee is over 2% is not placed
                total = cash + sum(count * price(symbol, day) for symbol, count in units.items() if count > 0)
                for symbol in [held for held, count in units.items() if count > 0 and held not in goal]:
                    sell_all(symbol, day, why="機器人的目標權重沒有這檔")
                for symbol, weight in goal.items():
                    excess = units[symbol] * price(symbol, day) - total * weight
                    if units[symbol] > 0 and excess >= floor:
                        sell_all(symbol, day, excess, why="機器人調低這檔的目標權重，賣掉超出的部分")
                gaps = sorted(((total * weight - units[symbol] * price(symbol, day), symbol)
                               for symbol, weight in goal.items()), reverse=True)
                for gap, symbol in gaps:
                    amount = min(gap, cash)
                    if amount >= floor:
                        buy(symbol, amount, day, why="補到機器人的目標權重")
        elif rule is None:
            if cash > 0:
                buy(BENCHMARK, cash, day)
        else:
            park = parked is not None and day in parked
            today = [] if park else (ranks.get(day) if ranks else None)
            again = today is None and retry and not park       # yesterday's refused orders, same picks
            if again:
                today = list(picks)
            if today is not None:
                for symbol in [held for held, count in units.items() if count > 0 and held != BENCHMARK and held not in today]:
                    sell_all(symbol, day)
                picks = today
                if not park and not again:
                    shares_of = (weights or {}).get(day) or {}
            if was_parked and not park:            # back from 0050: keep only the core in it
                total = cash + sum(count * price(symbol, day) for symbol, count in units.items() if count > 0)
                excess = units[BENCHMARK] * price(BENCHMARK, day) - total * rule.core
                if excess >= minimum:
                    sell_all(BENCHMARK, day, excess, why="帳戶濾網解除，0050 只留核心比例")
            level = exposure.get(day, applied) if exposure is not None else 1.0
            moved = level != applied
            if today is not None or contribution or park != was_parked or moved or day in topups:
                total = cash + sum(count * price(symbol, day) for symbol, count in units.items() if count > 0)
                targets: dict[str, float] = {}
                if rule.core > 0 or park:
                    targets[BENCHMARK] = total * (1.0 if park else rule.core)
                for symbol in picks:
                    even = 1 / max(len(picks), rule.top) if getattr(rule, "event", False) else 1 / len(picks)
                    share = shares_of.get(symbol, even) if shares_of else even
                    targets[symbol] = targets.get(symbol, 0.0) + total * (1 - rule.core) * level * share
                if moved and level < applied:            # volatility up: trim every holding to its target
                    for symbol in picks:
                        excess = units[symbol] * price(symbol, day) - targets.get(symbol, 0.0)
                        if units[symbol] > 0 and excess >= minimum:
                            sell_all(symbol, day, excess,
                                     why=f"這個策略的減碼條件成立（{'大盤跌破 200 日均線' if getattr(rule, 'vol_scale', '') in ('taiex_half', 'taiex_staged', 'taiex_half5', 'taiex_half10') else '加權指數的日線結構轉空' if getattr(rule, 'vol_scale', '') == 'smc_half' else '波動或風險升高'}），個股部位降到 {level:.0%}")
                if rule.trim_above and today is not None and not park and not again:
                    for symbol in picks:                 # 2026-10-18: a winner grown past trim_above × its target
                        target, held_value = targets.get(symbol, 0.0), units[symbol] * price(symbol, day)
                        if target > 0 and held_value > rule.trim_above * target and not stuck(symbol, day):
                            sell_all(symbol, day, held_value - target,
                                     why=f"漲到目標比重的 {rule.trim_above:g} 倍以上（{held_value / target:.1f} 倍），這個策略設定賣回目標比重")
                orders = []
                for symbol, target in targets.items():
                    held_value = units[symbol] * price(symbol, day)
                    gap = target - held_value
                    # 1.5.0: a holding is topped up on contribution and decision days — not one at a locked
                    # limit-down close or without a trade (it is one the rule wanted sold and the market refused)
                    adding = (contribution or day in topups) and not stuck(symbol, day)
                    if gap > 0 and (held_value <= 0 or adding or (park and symbol == BENCHMARK)
                                    or (moved and level > applied) or symbol in topping):
                        why = ("" if held_value <= 0 else "減碼條件解除，買回目標比重" if moved and level > applied
                               else "前一天沒買到，再下一次" if symbol in topping else "")
                        orders.append((gap, symbol, why))
                applied = level
                for gap, symbol, why in sorted(orders, reverse=True):
                    amount = min(gap, cash)
                    if amount >= minimum:
                        buy(symbol, amount, day, why=why)
        if rule is not None:
            was_parked = parked is not None and day in parked
        receivable = sum(amount for _when, amount, _symbol in owed)       # declared, not yet paid: still owned
        owned = {symbol: count for symbol, count in units.items() if count > 0}
        for _when, whole, symbol, _declared in coming:                   # 1.5.0: new shares not yet credited
            owned[symbol] = owned.get(symbol, 0.0) + whole
        value = cash + receivable + sum(count * price(symbol, day) for symbol, count in owned.items())
        result.values.append(value)
        result.flows.append(contribution)
        if snapshots is not None:
            snapshots[day] = (cash + receivable, owned)
        if day in month_ends:                    # 2026-10-30: the money counted at each month's last session too,
            counted, sold_all, _paper = counted_now(day, cash + receivable)   # so a search that stops at a cutoff
            result.counted_months[f"{day:%Y-%m}"] = (counted, sold_all)        # reads the money counted there
    if sessions:                                 # 2026-10-30: both results at the last session (see RunResult)
        counted, sold_all, paper = counted_now(sessions[-1], cash + receivable)
        result.counted_value, result.sold_value, result.paper = counted, sold_all, paper
        result.counted_months[f"{sessions[-1]:%Y-%m}"] = (counted, sold_all)
    return result


VOL_WINDOW = 21          # sessions of the rule's own returns for its current volatility (about a month)
VOL_BASELINE = 750       # sessions whose median volatility is its usual level (about three years)
VOL_STEP = 0.25          # the invested share moves in quarters: fewer trades
VOL_BAND = 1.25          # fully invested until the volatility runs 25% above its usual level


def write_off_position(sessions: list[date], last: int, delisted) -> int | None:
    """Engine 1.3.1: the session (index into ``sessions``) on which an unsold holding becomes worthless for a
    stock whose last trade is ``sessions[last]`` — the first session on or after a delisting date (the
    exchange's list) later than that trade; else, when it never trades again, IDLE_LIMIT sessions after it;
    None while the data ends too soon to tell (it stays held at its last close, unsellable)."""
    import bisect

    after = [day for day in delisted if day > sessions[last]]
    if after:
        place = bisect.bisect_left(sessions, min(after))
        return place if place < len(sessions) else None
    return last + IDLE_LIMIT if last + IDLE_LIMIT < len(sessions) else None


def write_off_days(data: LegacyData) -> dict[str, date]:
    """symbol -> the session on which an unsold holding of it becomes worthless (``write_off_position`` on
    ``data``; the delisting dates in ``data.notes["delisted"]``)."""
    cached = data.__dict__.get("_write_off")
    if cached is not None:
        return cached
    index = {session: number for number, session in enumerate(data.sessions)}
    delisted = data.notes.get("delisted") or {}
    output: dict[str, date] = {}
    for symbol, series in data.closes.items():
        traded = [index[day] for day in series if day in index]
        if not traded:
            continue
        at = write_off_position(data.sessions, max(traded), delisted.get(symbol.split(".")[0], ()))
        if at is not None:
            output[symbol] = data.sessions[at]
    data.__dict__["_write_off"] = output
    return output


def participation(rule) -> float:
    """An order's share of the stock's turnover in the session it fills, at most (engine 1.4.0; the opening auction
    as the closing one, 2026-10-16)."""
    return NEXT_DAY_PARTICIPATION if getattr(rule, "execution", "same") in ("next", "open", "split") else SAME_DAY_PARTICIPATION


def _key(value) -> str:
    """Every setting of a rule or cost model, as text (a memo key)."""
    if hasattr(value, "model_dump"):
        return json.dumps(value.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return repr(value)


def remember(fp, data, key: tuple, compute):
    """2026-10-29 (S9-W39, 使用者：是你的程式太肥、架構太肥): the same computation repeated in one run — the board
    replays every account twice, a blend's sleeves are rules with accounts of their own, accounts that differ only in
    their 0050 share run the same shadow account from 2013 — done once. Only where the run turns it on (``fp._memo`` a
    dict: the board, the forward record, the after-close orders; a batch of rules computes each once and would only
    hold memory). ``key`` is everything the computation reads besides the run's own ``fp`` and ``data`` (the same
    objects: an entry is used only with the ``data`` it was computed on); the value is kept as computed and must not
    be changed by the caller."""
    memo = getattr(fp, "_memo", None)
    if memo is None:
        return compute()
    found = memo.get(key)
    if found is not None and found[0] is data:
        return found[1]
    value = compute()
    memo[key] = (data, value)
    return value


def lag_of(rule) -> int:
    """Sessions between the decision and the fill: 0 the same day's after-hours sessions, 1 the next session's
    closing auction ("next") or opening auction ("open")."""
    return 1 if getattr(rule, "execution", "same") in ("next", "open", "split") else 0


def actions_digest(data: LegacyData) -> str:
    """The corporate actions a run lives through (engine 1.4.0), up to RECENT_END."""
    cached = data.__dict__.get("_actions_digest")
    if cached is None:
        rows = sorted((symbol, day.isoformat(), round(action.cash, 6), round(action.shares, 6),
                       action.paid.isoformat() if action.paid else "", action.source)
                      for symbol, days in (getattr(data, "actions", None) or {}).items()
                      for day, action in days.items() if day <= RECENT_END)
        reductions = (getattr(data, "notes", None) or {}).get("reductions") or {}     # 1.5.0
        rows += sorted((symbol, day.isoformat(), round(kept, 8), round(refund, 6), "", "reduction")
                       for symbol, days in reductions.items()
                       for day, (kept, refund) in days.items() if day <= RECENT_END)
        cached = data.__dict__["_actions_digest"] = hashlib.sha256(json.dumps(rows).encode()).hexdigest()
    return cached


def delisting_dates(history: str | Path) -> dict[str, list[date]]:
    """code -> its delisting dates (``actions.delisting_dates``; ``load_stock_data`` puts them in the notes)."""
    from quant_platform.research.actions import delisting_dates as dates

    return dates(Path(history))


def price_limits(data: LegacyData, symbol: str, day: date) -> tuple[float | None, float | None]:
    """(limit-down, limit-up) of ``symbol`` on ``day``: the reference price — the previous session's close
    divided by the day's ex-rights unit factor — ± 10% (± 7% before 2015-06-01), rounded inward to the tick;
    (None, None) without a previous close."""
    import bisect

    from quant_platform.research.costs import _to_tick

    series = data.closes.get(symbol, {})
    official = ((data.notes or {}).get("limits") or {}).get(symbol, {}).get(day)
    if official:                              # 1.4.0: an ex-rights day: the exchange's own limits
        low, high = official
    else:
        cache = data.__dict__.setdefault("_limit_days", {})          # sorted session dates per symbol
        days = cache.get(symbol)
        if days is None or len(days) != len(series):
            days = cache[symbol] = sorted(series)
        place = bisect.bisect_left(days, day)
        if place == 0:
            return None, None
        previous = series[days[place - 1]]
        reference = previous / data.factors.get(symbol, {}).get(day, 1.0)
        rate = 0.10 if day >= PRICE_LIMIT_WIDENED else 0.07
        tick = _tick(symbol)
        low, high = _to_tick(reference * (1 - rate), True, tick), _to_tick(reference * (1 + rate), False, tick)
    close = series.get(day)
    if close is not None and (close > high + 1e-6 or close < low - 1e-6):
        return None, None                     # 1.4.0: it traded beyond them — no limit that day (e.g. after a
                                              # capital reduction), or the limits were not these
    return low, high


MARKET_SLOPE = 20                    # taiex_200s: the 200-session average against itself this many sessions before
MARKET_HALF = 0.5                    # vol_scale "taiex_half": the stock part held while TAIEX is below its average
OWN_DRAWDOWN = 0.30                  # vol_scale "own_drawdown" (第九版): no stocks once the account is 30% below its high —
                                     # 0050's deepest fall since 2020-10 (the gate's period; -29.5% for the owner's cash flow), fixed before the run
OWN_TREND = 250                      # vol_scale "own_trend" (第十版): the account against itself a year (250 sessions) before
OWN_TREND_CUT = 0.5                  # and the share kept while it is below it
MARKET_BEAR = 0.2                    # "taiex_staged": nothing held below the average and this far below the high
MARKET_HIGH = 250                    # the high: the highest close of this many sessions
RISK_WINDOW = 750                    # "risk_half": the market's predicted drop risk against this many sessions
RISK_TOP = 0.2                       # half while it is in this top share of them (known from 250 sessions)


MARKET_SCALES = ("taiex_half", "taiex_staged", "taiex_vol", "taiex_trend", "risk_half", "us_hot_half", "us_hot_quarter",
                 "smc_half", "taiex_half5", "taiex_half10", "us_hot_half5")
# 2026-12-07 (空頭防護第十七版): half only once TAIEX has closed below its average this many sessions in a row
MARKET_WAIT = {"taiex_half5": 5, "taiex_half10": 10}
US_HOT_SCALES = ("us_hot_half", "us_hot_quarter", "us_hot_half5")


def us_hot_counts(fp: FactorPanel) -> dict[date, int]:
    """Each session's count of high US readings as published before it (market_signals.us_hot), once per panel; a
    panel given ``us_hot_counts`` (a test, a replay with a fixed table) uses that."""
    given = getattr(fp, "us_hot_counts", None)
    if given is not None:
        return given
    from quant_platform.research.market_signals import us_hot

    if fp.chips is None:
        raise ValueError("美國景氣過熱的減碼需要研究資料夾（FactorPanel chips）")
    fp.us_hot_counts = us_hot(Path(fp.chips._folder).parent, list(fp.sessions))
    return fp.us_hot_counts


def us_hot_digest(history: str | Path, sessions: list[date], until: date) -> str:
    """What a run with a US_HOT_SCALES setting read: every session's count to ``until``."""
    from quant_platform.research.market_signals import us_hot

    counts = us_hot(history, [day for day in sessions if day <= until])
    return hashlib.sha256(json.dumps(sorted((day.isoformat(), count) for day, count in counts.items())).encode()).hexdigest()


def _market_exposure(fp: FactorPanel, rule: DailyRule) -> dict[date, float]:
    """exposure_schedule for the settings read from TAIEX or the deep risk model alone (MARKET_SCALES)."""
    if rule.vol_scale == "smc_half":              # 2026-11-27 (SMC 第五版): half while TAIEX's structure is bearish
        output = {day: 1.0 if fp.risk_on(position, "taiex_smc") else MARKET_HALF
                  for position, day in enumerate(fp.sessions)}
        if lag_of(rule):
            later = dict(zip(fp.sessions, fp.sessions[1:]))
            output = {later[day]: value for day, value in output.items() if day in later}
        return output
    if rule.vol_scale in MARKET_WAIT:             # 2026-12-07 (空頭防護第十七版; build/measure_false_breaks.py: the
        # 24 stays of 20 sessions or less since 2015-06 cost the half guard 26.5 points, the 5 longer ones saved 4.1):
        # half from the close that makes it MARKET_WAIT sessions in a row below the average, whole again at the
        # first close back at or above it
        wait, below, output = MARKET_WAIT[rule.vol_scale], 0, {}
        for position, day in enumerate(fp.sessions):
            below = 0 if fp.risk_on(position) else below + 1
            output[day] = MARKET_HALF if below >= wait else 1.0
        if lag_of(rule):
            later = dict(zip(fp.sessions, fp.sessions[1:]))
            output = {later[day]: value for day, value in output.items() if day in later}
        return output
    if rule.vol_scale in ("taiex_half", "taiex_staged"):   # 2026-10-24/25: by TAIEX against its average (and high)
        high = pd.Series(fp.market).rolling(MARKET_HIGH, min_periods=1).max().to_numpy()

        def level(position: int) -> float:
            if fp.risk_on(position):
                return 1.0
            deep = rule.vol_scale == "taiex_staged" and fp.market[position] <= high[position] * (1 - MARKET_BEAR)
            return 0.0 if deep else MARKET_HALF

        output = {day: level(position) for position, day in enumerate(fp.sessions)}
        if lag_of(rule):
            later = dict(zip(fp.sessions, fp.sessions[1:]))
            output = {later[day]: value for day, value in output.items() if day in later}
        return output
    if rule.vol_scale in US_HOT_SCALES:           # 2026-11-22 (空頭防護第十四版): the line and the US overheating
        from quant_platform.research.market_signals import HOT_COUNT

        counts = us_hot_counts(fp)
        if rule.vol_scale == "us_hot_half5":      # 2026-12-07 (空頭防護第十八版): the line part waits 5 sessions
            wait, below, output = MARKET_WAIT["taiex_half5"], 0, {}
            for position, day in enumerate(fp.sessions):
                below = 0 if fp.risk_on(position) else below + 1
                output[day] = MARKET_HALF if below >= wait or counts.get(day, 0) >= HOT_COUNT else 1.0
            if lag_of(rule):
                later = dict(zip(fp.sessions, fp.sessions[1:]))
                output = {later[day]: value for day, value in output.items() if day in later}
            return output

        def held(position: int) -> float:
            hot = counts.get(fp.sessions[position], 0) >= HOT_COUNT
            if rule.vol_scale == "us_hot_half":
                return 1.0 if fp.risk_on(position) and not hot else MARKET_HALF
            return 1.0 if fp.risk_on(position) else MARKET_HALF / 2 if hot else MARKET_HALF

        output = {day: held(position) for position, day in enumerate(fp.sessions)}
        if lag_of(rule):
            later = dict(zip(fp.sessions, fp.sessions[1:]))
            output = {later[day]: value for day, value in output.items() if day in later}
        return output
    if rule.vol_scale == "taiex_vol":             # 2026-10-28 (空頭防護第七版): how much below the line, by TAIEX's volatility
        moves = pd.Series(fp.market).pct_change(fill_method=None)
        now = moves.rolling(VOL_WINDOW).std()
        usual = now.rolling(VOL_BASELINE, min_periods=VOL_WINDOW * 6).median()

        def share(position: int) -> float:
            if fp.risk_on(position):
                return 1.0
            ratio = usual.iloc[position] / now.iloc[position] if now.iloc[position] > 0 else np.nan
            if not np.isfinite(ratio):
                return MARKET_HALF
            return max(MARKET_HALF, np.floor(min(1.0, ratio) * 4) / 4)

        output = {day: share(position) for position, day in enumerate(fp.sessions)}
        if lag_of(rule):
            later = dict(zip(fp.sessions, fp.sessions[1:]))
            output = {later[day]: value for day, value in output.items() if day in later}
        return output
    if rule.vol_scale == "taiex_trend":           # 2026-10-28 (空頭防護第八版): below the line, back in by the shorter trends
        market = np.asarray(fp.market, dtype=float)

        def share(position: int) -> float:
            if fp.risk_on(position):
                return 1.0
            rising = sum(position >= span and market[position - span] > 0 and market[position] > market[position - span]
                         for span in TREND_SPANS)
            return MARKET_HALF + (1 - MARKET_HALF) * rising / len(TREND_SPANS)

        output = {day: share(position) for position, day in enumerate(fp.sessions)}
        if lag_of(rule):
            later = dict(zip(fp.sessions, fp.sessions[1:]))
            output = {later[day]: value for day, value in output.items() if day in later}
        return output
    if rule.vol_scale == "risk_half":             # 2026-10-25: the deep risk model's market-wide reading decides
        risk = fp.matrix("dl_risk")
        with np.errstate(all="ignore"):
            median = pd.Series([float(np.nanmedian(column)) if np.isfinite(column).any() else np.nan for column in risk.T])
        bar = median.rolling(RISK_WINDOW, min_periods=250).quantile(1 - RISK_TOP)
        output = {day: MARKET_HALF if np.isfinite(now) and np.isfinite(top) and now > top else 1.0
                  for day, now, top in zip(fp.sessions, median.to_numpy(), bar.to_numpy(), strict=True)}
        if lag_of(rule):
            later = dict(zip(fp.sessions, fp.sessions[1:]))
            output = {later[day]: level for day, level in output.items() if day in later}
        return output
    raise ValueError(rule.vol_scale)


def exposure_schedule(data: LegacyData, fp: FactorPanel, rule: DailyRule, costs: CostModel) -> dict[date, float] | None:
    """vol_scale "v1": for every session, the share of the stock part to hold — 1.25 times the usual
    volatility of the rule's own stock account (the median of its 21-session volatility over the past 750
    sessions) divided by its 21-session volatility now, at most 1, rounded down to a quarter: fully invested
    in ordinary times, half at twice the usual volatility, a quarter at four times; the rest stays in cash.
    Known at the close it is used on (the account without scaling, replayed from SHADOW_WARMUP). None when off."""
    if getattr(rule, "vol_scale", "none") == "none":
        return None
    if rule.vol_scale in MARKET_SCALES:           # 2026-10-30 (S9-W39): these read only TAIEX (or the risk model) and
        # when the order is placed — the same for every account with the setting: computed once in a run that memoizes
        return remember(fp, data, ("market exposure", rule.vol_scale, lag_of(rule)), lambda: _market_exposure(fp, rule))
    if rule.vol_scale in ("own_drawdown", "own_trend", "own_excess"):   # 2026-10-28 (第九～十一版): the half guard and the account
        guarded = rule.model_copy(update={"vol_scale": "taiex_half"})
        half = exposure_schedule(data, fp, guarded, costs)
        shadow = guarded.model_copy(update={"core": 0.0, "account_filter": "none"})
        sessions = fp.sessions
        start, end = sessions[min(SHADOW_WARMUP, len(sessions) - 1)], sessions[-1]

        def replay() -> tuple:
            ranks = daily_rankings(fp, shadow, start, end)
            run = simulate_daily(data, shadow, costs, start, end, ranks, weights=daily_weights(fp, shadow, ranks),
                                 exposure=half)
            return tuple(run.days), tuple(unit_values(run.values, run.flows))
        # ``half`` reads only the shadow's vol_scale (taiex_half) and execution (lag_of): the shadow's settings, the
        # costs and the run's data are all the replay reads (2026-10-29: accounts differing in core share it)
        run_days, values = remember(fp, data, ("own shadow", _key(shadow), _key(costs), start, end), replay)
        units = pd.Series(values)
        if rule.vol_scale in ("own_trend", "own_excess"):   # 第十版: below where it was a year before → OWN_TREND_CUT
            if rule.vol_scale == "own_excess":                 # 第十一版: the account against 0050 with the same money
                bench_days, bench_units = remember(fp, data, ("0050 account", _key(costs), start, end), lambda: (
                    lambda bench: (tuple(bench.days), tuple(unit_values(bench.values, bench.flows))))(
                    simulate_daily(data, None, costs, start, end)))
                base = pd.Series(bench_units, index=bench_days).reindex(run_days).ffill()
                units = pd.Series(units.to_numpy() / base.to_numpy())
            year = (units / units.shift(OWN_TREND)).to_numpy()
            own = {day: OWN_TREND_CUT if np.isfinite(value) and value < 1 else 1.0
                   for day, value in zip(run_days, year, strict=True)}
        else:
            fall = (1 - units / units.cummax()).to_numpy()
            own = {day: float(np.clip(np.ceil(round((1 - value / OWN_DRAWDOWN) / VOL_STEP, 9)) * VOL_STEP, 0.0, 1.0))
                   if np.isfinite(value) else 1.0 for day, value in zip(run_days, fall, strict=True)}
        if lag_of(rule):                                      # known at the close, acted on at the next session
            later = dict(zip(run_days, run_days[1:]))
            own = {later[day]: level for day, level in own.items() if day in later}
        if rule.vol_scale in ("own_trend", "own_excess"):
            return {day: level * own.get(day, 1.0) for day, level in half.items()}
        return {day: min(level, own.get(day, 1.0)) for day, level in half.items()}
    shadow = rule.model_copy(update={"vol_scale": "none", "core": 0.0, "account_filter": "none"})
    sessions = fp.sessions
    start, end = sessions[min(SHADOW_WARMUP, len(sessions) - 1)], sessions[-1]

    def replay() -> tuple:
        ranks = daily_rankings(fp, shadow, start, end)
        run = simulate_daily(data, shadow, costs, start, end, ranks, weights=daily_weights(fp, shadow, ranks))
        return tuple(run.days), tuple(unit_values(run.values, run.flows))
    run_days, values = remember(fp, data, ("plain shadow", _key(shadow), _key(costs), start, end), replay)
    units = pd.Series(values)
    volatility = units.pct_change(fill_method=None).rolling(VOL_WINDOW).std()
    usual = volatility.rolling(VOL_BASELINE, min_periods=VOL_WINDOW * 6).median()
    output = {}
    for day, now, normal in zip(run_days, volatility.to_numpy(), usual.to_numpy(), strict=True):
        if not (np.isfinite(now) and np.isfinite(normal)) or now <= 0:
            output[day] = 1.0
            continue
        output[day] = float(np.floor(min(1.0, VOL_BAND * normal / now) / VOL_STEP) * VOL_STEP)
    if lag_of(rule):                                          # 1.4.0: acted on at the next session
        later = dict(zip(run_days, run_days[1:]))
        output = {later[day]: level for day, level in output.items() if day in later}
    return output


def daily_weights(fp: FactorPanel, rule: DailyRule, ranks: dict[date, list[str]]) -> dict[date, dict[str, float]] | None:
    """R7b: each pick's share of the stock part, in proportion to 1 / its 60-session volatility (a pick
    without one takes the median of the others); None for equal amounts."""
    if rule.weighting == "equal":
        return None
    if rule.weighting == "inverse_risk":
        return _risk_weights(fp, rule, ranks)
    if rule.weighting == "inverse_beta":
        return _beta_weights(fp, rule, ranks)
    if rule.weighting == "rank":
        return _rank_weights(fp, rule, ranks)
    volatility = -fp.matrix("low_volatility_60")             # stored negated: the daily standard deviation
    lag = lag_of(rule)
    output: dict[date, dict[str, float]] = {}
    for day, names in ranks.items():
        if not names:
            continue
        position = fp.index[day] - lag                        # 1.4.0: as known on the deciding session
        sigmas = np.array([volatility[fp.row[symbol], position] for symbol in names], dtype=float)
        valid = np.isfinite(sigmas) & (sigmas > VOL_FLOOR)    # 1.3.1: a flat price is not a calm stock
        sigmas = np.where(valid, sigmas, np.median(sigmas[valid]) if valid.any() else 1.0)
        inverse = 1 / sigmas
        output[day] = {symbol: float(share) for symbol, share in zip(names, inverse / inverse.sum(), strict=True)}
    return output


BETA_FLOOR = 0.3             # weighting inverse_beta: a beta below this counts as this (no one pick dominates)
RANK_TILT = 2.0              # weighting rank: the best-ranked pick's amount over the last one's


def _rank_weights(fp: FactorPanel, rule: DailyRule, ranks: dict[date, list[str]]) -> dict[date, dict[str, float]]:
    """2026-11-20 (docs/research/results.md「依分數高低配錢」), weighting "rank": the picks by their order in the
    deciding session's ranking (the defensive one below TAIEX's 200-session average when the rule has one) — the first
    RANK_TILT times the last, in a straight line between; a holding outside that day's ranking counts as the last."""
    lag = lag_of(rule)
    bear = (rule.model_copy(update={"factors": dict(rule.bear_factors)}) if getattr(rule, "bear_factors", None)
            else None)
    output: dict[date, dict[str, float]] = {}
    for day, names in ranks.items():
        if not names:
            continue
        position = fp.index[day] - lag
        ranking = bear if bear is not None and not fp.risk_on(position) else rule
        place = {symbol: order for order, symbol in enumerate(fp.ranked(ranking, position))}
        ordered = sorted(names, key=lambda symbol: (place.get(symbol, len(place)), names.index(symbol)))
        count = len(ordered)
        steps = np.linspace(RANK_TILT, 1.0, count) if count > 1 else np.ones(1)
        output[day] = {symbol: float(share) for symbol, share in zip(ordered, steps / steps.sum(), strict=True)}
    return output


def _beta_weights(fp: FactorPanel, rule: DailyRule, ranks: dict[date, list[str]]) -> dict[date, dict[str, float]]:
    """2026-11-20, weighting inverse_beta: each pick in proportion to 1 / its 250-session beta to the market as known on
    the deciding session (at least BETA_FLOOR; a pick without one takes the median of the others)."""
    beta = -fp.matrix("low_beta_250")                        # stored negated: low beta ranks high
    lag = lag_of(rule)
    output: dict[date, dict[str, float]] = {}
    for day, names in ranks.items():
        if not names:
            continue
        position = fp.index[day] - lag
        values = np.array([beta[fp.row[symbol], position] for symbol in names], dtype=float)
        valid = np.isfinite(values)
        values = np.where(valid, values, np.median(values[valid]) if valid.any() else 1.0)
        inverse = 1 / np.maximum(values, BETA_FLOOR)
        output[day] = {symbol: float(share) for symbol, share in zip(names, inverse / inverse.sum(), strict=True)}
    return output


def _risk_weights(fp: FactorPanel, rule: DailyRule, ranks: dict[date, list[str]]) -> dict[date, dict[str, float]]:
    """weighting inverse_risk: each pick in proportion to 1 / its drop probability as known on the deciding session
    (at least RISK_FLOOR; a pick without one takes the median of the others)."""
    risk = fp.matrix("dl_risk")
    lag = lag_of(rule)
    output: dict[date, dict[str, float]] = {}
    for day, names in ranks.items():
        if not names:
            continue
        position = fp.index[day] - lag
        chances = np.array([risk[fp.row[symbol], position] for symbol in names], dtype=float)
        valid = np.isfinite(chances)
        chances = np.where(valid, chances, np.median(chances[valid]) if valid.any() else 0.5)
        inverse = 1 / np.maximum(chances, RISK_FLOOR)
        output[day] = {symbol: float(share) for symbol, share in zip(names, inverse / inverse.sum(), strict=True)}
    return output


def account_parking(data: LegacyData, fp: FactorPanel, rule: DailyRule, costs: CostModel) -> set[date] | None:
    """R7b: the sessions on which the rule's own stock account (no core, no filter, from SHADOW_WARMUP
    sessions into the data) closes below its 200-session average unit value; None when the filter is off."""
    if rule.account_filter == "none":
        return None
    shadow = rule.model_copy(update={"account_filter": "none", "core": 0.0})
    sessions = fp.sessions
    start, end = sessions[min(SHADOW_WARMUP, len(sessions) - 1)], sessions[-1]

    def replay() -> tuple:
        ranks = daily_rankings(fp, shadow, start, end)
        run = simulate_daily(data, shadow, costs, start, end, ranks, weights=daily_weights(fp, shadow, ranks))
        return tuple(run.days), tuple(unit_values(run.values, run.flows))
    run_days, units = remember(fp, data, ("parking shadow", _key(shadow), _key(costs), start, end), replay)
    average = pd.Series(units).rolling(200).mean().to_numpy()
    below = {day for day, unit, mean in zip(run_days, units, average, strict=True) if np.isfinite(mean) and unit < mean}
    if lag_of(rule):                                          # 1.4.0: acted on at the next session
        later = dict(zip(run_days, run_days[1:]))
        below = {later[day] for day in below if day in later}
    return below


def _excess(run: RunResult, benchmark: RunResult) -> float:
    """Beating 0050, per NT$ put in, at a backtest's cut point (a window's end, the cutoff). 2026-11-02 (engine 1.6.1;
    使用者：你抱的時間長最後賣出也是賺啊): both sold that day, fees, tax and slippage paid (RunResult.sold_value) — the
    gate, the windows and the rankings read this. A run without it (an older result) keeps the value with the held
    stocks at their close (``_paper_excess``)."""
    if not run.contributed:
        return 0.0
    sold, benchmark_sold = getattr(run, "sold_value", None), getattr(benchmark, "sold_value", None)
    if sold is not None and benchmark_sold is not None:
        return (sold - benchmark_sold) / run.contributed
    return _paper_excess(run, benchmark)


def _counted_excess(run: RunResult, benchmark: RunResult) -> float | None:
    """2026-10-30 (使用者：我拿到的才叫賺，拿到的才叫賠): the money counted (a gain once sold, every loss) against 0050
    sold that day — shown beside, never judged in a backtest (1.6.1); None for an older result."""
    counted, sold = getattr(run, "counted_value", None), getattr(benchmark, "sold_value", None)
    if not run.contributed or counted is None or sold is None:
        return None
    return (counted - sold) / run.contributed


def _paper_excess(run: RunResult, benchmark: RunResult) -> float:
    """The same with the held stocks at their close (their paper gains in): shown beside, never judged."""
    return (run.final_value - benchmark.final_value) / run.contributed if run.contributed else 0.0


def window_stats(data: LegacyData, rule: DailyRule, costs: CostModel, ranks: dict[date, list[str]], months: int,
                 start: date, end: date, cache: dict, weights: dict | None = None,
                 parked: set[date] | None = None) -> dict[str, object]:
    return account_windows(
        data, lambda first, last: simulate_daily(data, rule, costs, first, last, ranks, weights=weights, parked=parked),
        costs, months, start, end, cache)


def window_summary(excesses: list[float]) -> dict[str, object]:
    if not excesses:
        return {"count": 0}
    return {"count": len(excesses), "win_ratio": round(sum(value > 0 for value in excesses) / len(excesses), 4),
            "median_excess": round(statistics.median(excesses), 6), "worst_excess": round(min(excesses), 6),
            "best_excess": round(max(excesses), 6)}


def account_windows(data: LegacyData, account, costs: CostModel, months: int, start: date, end: date,
                    cache: dict) -> dict[str, object]:
    """Rolling windows of ``months`` from every month start: ``account(first, last)`` (a fresh account of
    the owner's cash flow) against the same money in 0050. 2026-10-27: also ``since_2020``, the same summary of the
    windows starting from REGIME_WINDOWS (the gate's)."""
    pairs = []
    for first in _month_starts(data.sessions, start, end, months):
        total = first.year * 12 + first.month - 1 + months
        last = date(total // 12, total % 12 + 1, 1) - timedelta(days=1)
        run = account(first, last)
        if (first, last) not in cache:
            cache[(first, last)] = simulate_daily(data, None, costs, first, last)
        if run.contributed:
            pairs.append((first, _excess(run, cache[(first, last)]), _counted_excess(run, cache[(first, last)])))
    if not pairs:
        return {"count": 0, "since_2020": {"count": 0}}
    # 2026-11-02 (使用者 10/30：直接用兩種方式): the same windows on the money counted (gains once sold) beside — the
    # same runs, shown, never judged (1.6.1: the window's end is a cut point, both sold there)
    counted = [(first, value) for first, _value, value in pairs if value is not None]
    return {**window_summary([value for _first, value, _counted in pairs]),
            "since_2020": window_summary([value for first, value, _counted in pairs if first >= REGIME_WINDOWS]),
            **({"counted": window_summary([value for _first, value in counted]),
                "counted_since_2020": window_summary([value for first, value in counted if first >= REGIME_WINDOWS])}
               if counted else {})}


# 2026-10-21 (使用者：繼續做你本來就應該要做的短歷史賽道；2015 到現在其實也很久了，評估長資料跟短歷史的權重): a rule
# whose account starts after 2020-10-26 — a factor known only from 2021 (the brokers' concentration, the government
# banks): every factor of a rule must have a value for it to rank — is graded on the history it has. The study
# (research/window_weight.py, research_method §7): the last 60 months rank the rules' next year 98% as well as all of
# them (0.387 against 0.394), so a short history is usable; its excess is discounted by that ratio, there is no
# separate 2020-10 check (it all is after 2020-10) and it must win 60% of its 1-year windows instead of 50%.
SHORT_TRACK_FROM = REGIME_START
SHORT_RELIABILITY = 0.981
SHORT_ONE_YEAR = 0.6


def short_track(metrics: dict) -> bool:
    return str(metrics.get("start") or "") >= SHORT_TRACK_FROM.isoformat()


def regime_windows(metrics: dict) -> dict[str, dict]:
    """The gate's windows: those starting in the 2020-10-26 track (``since_2020`` of each); a result registered before
    they were kept falls back to its windows from 2015-06 until the backfill (``windows2020``) supplies them."""
    windows = metrics.get("windows") or {}
    return {key: ((windows.get(key) or {}).get("since_2020") or windows.get(key) or {}) for key in WINDOWS}


def gate(metrics: dict) -> list[str]:
    """2026-10-27 (使用者 10/26：2015 到 2020 和 2020 到現在交易的風氣差很多，不要再用 2015～2020 作為篩選；短歷史賽道
    加重; 10/27：問我幹嘛): pass = beats 0050 from 2020-10 (the account opened 2020-10-26), wins >= 60% of the 3-year
    windows starting in that track with a positive median and >= 50% of its 1-year windows, and the drawdown (the whole
    period: every crash counts) is no more than 5 points deeper than 0050's. 2015-06..2020-09 is no gate: it is
    reported (``full_period_excess``), not required. The short track (``short_track``, an account from after 2020-10):
    beats 0050 from its start after the discount, wins >= 60% of 1-year windows."""
    reasons = []
    short = short_track(metrics)
    if short:
        value = metrics.get("full_period_excess")
        value = value * SHORT_RELIABILITY if value is not None else None
        if value is None or value <= 0:
            reasons.append(f"{str(metrics['start'])[:7]} 起輸 0050（{(value or 0):+.0%}）")
        windows = metrics.get("windows") or {}
        three, one = windows.get("3y") or {}, windows.get("1y") or {}
    else:
        value = metrics.get("since_2020_excess")
        if value is None or value <= 0:
            reasons.append(f"2020-10 起輸 0050（{(value or 0):+.0%}）")
        found = regime_windows(metrics)
        three, one = found["3y"], found["1y"]
    label = "" if short else "2020-10 以後的 "
    if three.get("count") and ((three.get("win_ratio") or 0) < 0.6 or (three.get("median_excess") or 0) <= 0):
        reasons.append(f"{label}3 年視窗勝率 {(three.get('win_ratio') or 0):.0%}、中位 {(three.get('median_excess') or 0):+.1%}")
    least = SHORT_ONE_YEAR if short else 0.5
    if one.get("count") and (one.get("win_ratio") or 0) < least:
        reasons.append(f"{label}1 年視窗勝率 {(one.get('win_ratio') or 0):.0%} < {least:.0%}")
    strategy, benchmark = metrics.get("max_drawdown"), metrics.get("benchmark_max_drawdown")
    if strategy is not None and benchmark is not None and strategy < benchmark - 0.05:
        reasons.append(f"最大回撤 {strategy:.0%} 比 0050 {benchmark:.0%} 深超過 5 個百分點")
    return reasons


# 2026-10-18 (使用者：錢賺得多就可以；回撤上限放寬，但保留上限並標註高風險): a rule that passes every gate but the
# drawdown — no more than RISKY_DRAWDOWN deeper than 0050 instead of 5 points — is a T0 candidate marked 高風險
RISKY_DRAWDOWN = 0.15
TIERS = ("T0", "T0（高風險）", "T0 候選", "T0 候選（高風險）", "T1", "T2", "T3")
PASSING_TIERS = ("T0", "T0（高風險）", "T0 候選", "T0 候選（高風險）")
TIER_LABELS = {
    "T0": "T0：可採用（全部門檻＋前向觀察確認）",
    "T0（高風險）": "T0（高風險）：同 T0，但回撤比 0050 深 5～15 個百分點",
    "T0 候選": "T0 候選：全部門檻都過，等前向觀察",
    "T0 候選（高風險）": "T0 候選（高風險）：其他門檻都過，回撤比 0050 深 5～15 個百分點，等前向觀察",
    "T1": "T1：2020-10 起贏 0050、視窗也過，但回撤比 0050 深超過 15 個百分點",
    "T2": "T2：2020-10 起贏 0050，但 2020-10 以後的 3 年或 1 年視窗沒過",
    "T3": "T3：2020-10 起輸 0050",
}
FORWARD_SESSIONS = 60   # about three months of forward observation before a rule can be T0


def tier(metrics: dict, forward: dict | None = None) -> tuple[str, str]:
    """The pool's grade of a daily rule (owner 2026-10-04; 2026-10-27 on the 2020-10 track, ``gate``): T3 lost to
    0050 from 2020-10; T2 won from 2020-10 but failed its rolling windows; T1 passed them but fell more than 5 points
    deeper than 0050 (more volatile); T0 候選 passed every gate; T0 is a
    T0 候選 that, after at least 60 sessions of forward observation, is not behind 0050 and reconciles. 2026-10-18 (使用者):
    a rule whose only failed gate is the drawdown, within RISKY_DRAWDOWN of 0050's, is T0 候選（高風險） (T0（高風險）
    once forward observation confirms it); deeper than that, T1."""
    grade, why = _tier(metrics, forward)
    return grade, (f"短歷史賽道（{str(metrics.get('start'))[:7]} 起）：{why}" if short_track(metrics) else why)


def _tier(metrics: dict, forward: dict | None = None) -> tuple[str, str]:
    reasons = gate(metrics)
    short = short_track(metrics)
    if (metrics.get("full_period_excess" if short else "since_2020_excess") or 0) <= 0:
        return "T3", reasons[0] if reasons else "2020-10 起輸 0050"
    partial = [reason for reason in reasons if "視窗" in reason]
    if partial:
        return "T2", "；".join(partial)
    risky = False
    if reasons:
        strategy, benchmark = metrics.get("max_drawdown"), metrics.get("benchmark_max_drawdown")
        drawdown_only = all(reason.startswith("最大回撤") for reason in reasons)
        if not (drawdown_only and strategy is not None and benchmark is not None
                and strategy >= benchmark - RISKY_DRAWDOWN):
            return "T1", "；".join(reasons)
        risky = True
    mark = "（高風險）" if risky else ""
    note = f"；最大回撤 {metrics['max_drawdown']:.0%} 比 0050 {metrics['benchmark_max_drawdown']:.0%} 深" if risky else ""
    sessions = (forward or {}).get("sessions") or 0
    # 2026-11-14 (使用者：兩個都要評估 兩個都好當然最好, D-045): the chained record by both moneys — the money counted
    # (gains once sold, every loss) and both sides sold that day; T0 needs neither behind 0050
    counted = (forward or {}).get("excess") or 0
    sold = (forward or {}).get("sold_excess")
    sold = counted if sold is None else sold
    if sessions >= FORWARD_SESSIONS and not (forward or {}).get("problems"):
        if counted >= 0 and sold >= 0:
            return f"T0{mark}", f"串接前向 {sessions} 個交易日、兩種算法都不輸 0050{note}"
        if counted >= 0 or sold >= 0:
            only = "已拿到的錢" if counted >= 0 else "兩邊當天都賣掉"
            return f"T0 候選{mark}", f"串接前向 {sessions} 個交易日、只有「{only}」不輸 0050（T0 要兩種都不輸）{note}"
    return f"T0 候選{mark}", f"串接前向 {sessions}／{FORWARD_SESSIONS} 個交易日{note}"


def free_targets(fp: FactorPanel, rule: DailyRule) -> dict[date, dict[str, float]]:
    """A free rule's weights per session (its one factor's values). A session the factor gives values for but no
    positive one is all cash (an empty goal: everything sold) — 2026-10-16 audit, such days had been dropped and the
    old holdings kept; a session without any value is left out."""
    matrix = fp.matrix(next(iter(rule.factors)))
    output: dict[date, dict[str, float]] = {}
    for position, day in enumerate(fp.sessions):
        column = matrix[:, position]
        known = np.isfinite(column)
        if known.any():
            held = np.flatnonzero(known & (column > 0))
            output[day] = {fp.symbols[row]: float(column[row]) for row in held}
    return output


def evaluate(data: LegacyData, fp: FactorPanel, rule: DailyRule, costs: CostModel,
             benchmark_cache: dict | None = None, end: date | None = None,
             windows_from: date | None = None, retry_topups: bool = False) -> dict[str, object]:
    """The rule from 2015-06 to ``end`` (RECENT_END; 2026-10-16: any earlier day, the monthly rolling selection's
    cutoff — research/rolling.py)."""
    end = end or RECENT_END
    if rule.free:                              # 2026-10-16 (RL 4.0): the weights, every session
        targets = free_targets(fp, rule)
        first = min(targets) if targets else RECENT_START

        def free_account(start: date, end: date) -> RunResult:
            return simulate_daily(data, rule, costs, start, end, targets=targets)

        report = account_report(data, free_account, first, costs, benchmark_cache, end, windows_from)
        report["parked_sessions"] = 0
        return {"engine": ENGINE_VERSION, "spec": rule.canonical(), "rule_hash": rule.rule_hash, "label": rule.label,
                **report}
    ranks = daily_rankings(fp, rule, RECENT_START, end)
    weights, parked = daily_weights(fp, rule, ranks), account_parking(data, fp, rule, costs)
    first = next((day for day in sorted(ranks) if ranks[day]), RECENT_START)

    exposure = exposure_schedule(data, fp, rule, costs)

    def account(start: date, end: date) -> RunResult:
        return simulate_daily(data, rule, costs, start, end, ranks, weights=weights, parked=parked, exposure=exposure,
                              retry_topups=retry_topups)

    report = account_report(data, account, first, costs, benchmark_cache, end, windows_from)
    report["parked_sessions"] = len([day for day in parked or () if first <= day <= end])
    return {"engine": ENGINE_VERSION, "spec": rule.canonical(), "rule_hash": rule.rule_hash, "label": rule.label, **report}


def account_report(data: LegacyData, account, first: date, costs: CostModel,
                   benchmark_cache: dict | None = None, end: date | None = None,
                   windows_from: date | None = None) -> dict[str, object]:
    """What every account is judged by: ``account(start, end)`` runs the owner's cash flow from ``start``.
    From ``first`` and from 2020-10, the rolling windows, the monthly gaps, the activity and the curve,
    each against the same money in 0050 — up to ``end`` (RECENT_END). 2026-10-27: ``windows_from`` (the backfill of
    a result registered before the windows had their ``since_2020`` part) runs only the windows from that day."""
    end = end or RECENT_END
    cache = benchmark_cache if benchmark_cache is not None else {}
    run = account(first, end)
    benchmark = simulate_daily(data, None, costs, first, end)
    regime_run = account(REGIME_START, end)
    regime_benchmark = simulate_daily(data, None, costs, REGIME_START, end)
    yearly: dict[str, float] = {}
    active = _monthly_active(run, benchmark)
    for month, value in active.items():
        yearly[month[:4]] = yearly.get(month[:4], 0.0) + value
    return {
        "start": first.isoformat(), "end": end.isoformat(),
        "strategy": run.summary(), "benchmark": benchmark.summary(),
        "full_period_excess": round(_excess(run, benchmark), 6),
        "full_period_paper_excess": round(_paper_excess(run, benchmark), 6),
        **({"full_period_counted_excess": round(_counted_excess(run, benchmark), 6)}
           if _counted_excess(run, benchmark) is not None else {}),
        "since_2020": {"start": REGIME_START.isoformat(), "strategy": regime_run.summary(),
                       "benchmark": regime_benchmark.summary(), "excess": round(_excess(regime_run, regime_benchmark), 6),
                       "paper_excess": round(_paper_excess(regime_run, regime_benchmark), 6),
                       **({"counted_excess": round(_counted_excess(regime_run, regime_benchmark), 6)}
                          if _counted_excess(regime_run, regime_benchmark) is not None else {})},
        "windows": {key: account_windows(data, account, costs, months, max(first, windows_from or first), end,
                                         cache.setdefault(key, {}))
                    for key, months in WINDOWS.items()},
        "monthly_active_returns": active, "yearly": {year: round(value, 4) for year, value in sorted(yearly.items())},
        "activity": activity(run), "curve": curve(run, benchmark),
        **({"counted_curve": counted_curve(run, benchmark)} if run.counted_months else {}),
    }


def counted_curve(run, benchmark) -> dict[str, list[int]]:
    """2026-10-30 (使用者：我拿到的才叫賺，拿到的才叫賠): beside ``curve``, each month-end's money counted (a gain
    once sold, every loss) and 0050 sold that day — what a search that stops at a cutoff month compares."""
    return {month: [round(counted), round(benchmark.counted_months[month][1])]
            for month, (counted, _sold) in run.counted_months.items() if month in benchmark.counted_months}


INDUSTRY_FILE = Path("raw") / "finmind" / "TaiwanStockInfo.json"


def load_industries(history: str | Path) -> dict[str, str]:
    """Code → industry from FinMind's TaiwanStockInfo (today's classification, applied to history;
    industries rarely change). Codes it no longer lists (stocks delisted long ago) take the most common
    industry of listed codes with the same first two digits (TWSE codes group by industry)."""
    path = Path(history) / INDUSTRY_FILE
    if not path.is_file():
        return {}
    rows = json.loads(path.read_text(encoding="utf-8")).get("data") or []
    output: dict[str, str] = {}
    for row in sorted(rows, key=lambda item: str(item.get("date") or "")):     # the latest classification wins,
        code, group = str(row.get("stock_id") or ""), str(row.get("industry_category") or "")
        if not code or group in ("ETF", "Index", "大盤", "所有證券", ""):
            continue
        if group == "電子工業" and output.get(code) not in (None, "電子工業"):
            continue                                                            # but a specific one beats 電子工業
        output[code] = group
    by_prefix: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for code, group in output.items():
        by_prefix[code[:2]][group] += 1
    output["__prefix__"] = json.dumps({prefix: max(counts, key=counts.get) for prefix, counts in by_prefix.items()},
                                      ensure_ascii=False)
    return output


class Industries(dict):
    """The code → industry map with the two-digit fallback for codes it does not list."""

    def __init__(self, mapping: dict[str, str]) -> None:
        prefixes = json.loads(mapping.get("__prefix__", "{}")) if mapping else {}
        super().__init__({code: group for code, group in mapping.items() if code != "__prefix__"})
        self._prefixes = prefixes

    def get(self, code, default=None):
        if code in self:
            return self[code]
        return self._prefixes.get(str(code)[:2], default)


def market_closes(history: str | Path, sessions: list[date]) -> np.ndarray:
    """TAIEX's close on each session (carried over a missing day), for the market filter."""
    closes = {row["date"]: row["close"] for row in read_series(Path(history) / "daily" / "TAIEX.parquet") if row["close"]}
    return pd.Series([closes.get(day, np.nan) for day in sessions], dtype=float).ffill().to_numpy()


def market_bars(history: str | Path, sessions: list[date]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """TAIEX's open, high, low and close on each session (NaN on a session the file has no bar for), for the index's
    own structure (2026-11-27)."""
    rows = {row["date"]: row for row in read_series(Path(history) / "daily" / "TAIEX.parquet") if row["close"]}

    def column(name: str) -> np.ndarray:
        return np.array([float(rows[day][name] or np.nan) if day in rows else np.nan for day in sessions], dtype=float)

    return column("open"), column("high"), column("low"), column("close")


def market_bars_digest(history: str | Path, sessions: list[date], until: date) -> str:
    """What a run with a setting read from TAIEX's structure read: the index's bars to ``until``."""
    kept = [index for index, day in enumerate(sessions) if day <= until]
    bars = np.vstack([column[kept] for column in market_bars(history, sessions)])
    return hashlib.sha256(np.nan_to_num(bars, nan=-1.0).round(2).tobytes()).hexdigest()


def load(history: str | Path, universe: str = "twse") -> tuple[LegacyData, FactorPanel]:
    data = load_stock_data(history, RECENT_START.year - WARMUP_YEARS, RECENT_END.year, universe=universe)
    panel = Panel(data)
    from quant_platform.research.model import models_root

    fp = FactorPanel(panel, Industries(load_industries(history)),
                     ChipStore(history, panel.sessions, panel.symbols, panel.close),
                     market_closes(history, panel.sessions), models_root(history))
    return data, fp


def chips_digest(history: str | Path, until: date, universe: str = "twse") -> str:
    """The chip and fundamental data the period can see (published by ``until``) for the universe's
    codes: rebuilding the chip files with other codes or later days leaves it alone."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    base = Path(history)
    codes: set[str] = set()
    for exchange in UNIVERSES[universe]:
        for path in sorted((base / "stocks" / exchange).glob("*.parquet")):
            codes.update(pq.read_table(path, columns=["code"])["code"].unique().to_pylist())
    digest = hashlib.sha256()
    folder = base / "chips"
    for path in sorted(folder.glob("*.parquet")) if folder.is_dir() else []:
        table = pq.read_table(path)
        column = "available" if "available" in table.column_names else "date"
        table = table.filter(pc.and_(pc.less_equal(table[column], pa.scalar(until, pa.date32())),
                                     pc.is_in(table["code"], value_set=pa.array(sorted(codes)))))
        frame = table.sort_by([("date", "ascending"), ("code", "ascending")]).to_pandas()
        digest.update(path.name.encode())
        digest.update(pd.util.hash_pandas_object(frame, index=False).to_numpy().tobytes())
    return digest.hexdigest()


def fingerprint(history: str | Path, universe: str = "twse") -> str:
    stocks = stock_fingerprint(history, RECENT_START.year - WARMUP_YEARS, RECENT_END.year, until=RECENT_END,
                               universe=universe).removeprefix("stocks:")
    chips = chips_digest(history, RECENT_END, universe)
    return "daily:" + hashlib.sha256(f"{stocks}:{chips}".encode()).hexdigest()


def run_trial(rule: DailyRule, history: str | Path, registry: TrialRegistry, reports_dir: Path, costs: CostModel,
              data: LegacyData, fp: FactorPanel, data_fingerprint: str, benchmark_cache: dict | None = None,
              stamp: str | None = None) -> tuple[object, dict]:
    payload = {"rule": rule.canonical(), "period": PERIOD, "costs": costs.as_dict(), "data": data_fingerprint,
               "engine": ENGINE_VERSION, "plan": SEED_PLAN}
    payload.update(input_digests(history, rule_inputs(rule), rule.exit_model != "none"))
    veto, weighting = getattr(rule, "risk_veto", "none"), getattr(rule, "weighting", "equal")
    if veto != "none" or weighting == "inverse_risk" or getattr(rule, "vol_scale", "none") == "risk_half":
        from quant_platform.research.model import MODELS, digest, model_dir

        if veto in ("dl1", "dl1x", "dl1m") or weighting == "inverse_risk" or getattr(rule, "vol_scale", "none") == "risk_half":
            payload["dl_risk"] = digest(model_dir(history, MODELS["dl_risk"]["version"]), until=RECENT_END)
        if veto == "r3":
            payload["dl_risk2"] = digest(model_dir(history, MODELS["dl_risk2"]["version"]), until=RECENT_END)
        if veto == "meta1":                                      # 2026-10-20: the meta-label model it reads
            from quant_platform.research.meta_label import VERSION as META_VERSION
            from quant_platform.research.meta_label import digest as meta_digest
            from quant_platform.research.model import models_root

            payload["meta1"] = meta_digest(models_root(history) / META_VERSION, until=RECENT_END)
            payload["meta1_primary"] = digest(model_dir(history, MODELS["ml_deep2_top"]["version"]), until=RECENT_END)
    scales = {getattr(rule, "vol_scale", "none")} | {getattr(sleeve.rule, "vol_scale", "none")
                                                     for sleeve in getattr(rule, "sleeves", None) or ()}
    filters = {getattr(rule, "market_filter", "none")} | {getattr(sleeve.rule, "market_filter", "none")
                                                            for sleeve in getattr(rule, "sleeves", None) or ()}
    if "smc_half" in scales or "taiex_smc" in filters:            # 2026-11-27: the index's bars it read
        payload["taiex_bars"] = market_bars_digest(history, list(fp.sessions), RECENT_END)
    if scales & set(US_HOT_SCALES):                              # 2026-11-22: the US readings it read
        payload["us_hot"] = us_hot_digest(history, list(fp.sessions), RECENT_END)
    delisted = sorted((code, day.isoformat()) for code, days in (data.notes.get("delisted") or {}).items()
                      for day in days if day <= RECENT_END)
    payload["delisted"] = hashlib.sha256(json.dumps(delisted).encode()).hexdigest()   # 1.3.1: the list it read
    payload["actions"] = actions_digest(data)                                          # 1.4.0: dividends as paid
    return record_trial(registry, reports_dir, rule.rule_hash, rule.name, payload,
                        lambda: evaluate(data, fp, rule, costs, benchmark_cache), data_fingerprint, "daily", ENGINE_VERSION,
                        stamp)


SEED_PLAN = {"kind": "SeedPlan", "initial": SeedPlan().initial, "monthly_amount": SeedPlan().monthly_amount,
             "day_of_month": 5}


def rule_inputs(rule) -> list[str]:
    """The factors a rule reads: its own and (2026-10-22) the one its exclusion vetoes by — the holder brackets or
    the paid margin table are then part of its input."""
    names = list(rule.factors) + [name for name in getattr(rule, "bear_factors", {}) or {} if name not in rule.factors]
    for veto in VETO_FACTORS.get(getattr(rule, "exclude", "none"), ()):
        if veto not in names:
            names.append(veto)
    if getattr(rule, "exclude", "none") in (*HOT_VETOES, HOT_ONLY) and "liquidity" not in names:      # 2026-12-07
        names.append("liquidity")
    signal = SIGNAL_VETOES.get(getattr(rule, "exclude", "none"))     # 2026-11-25
    if signal and signal not in names:
        names.append(signal)
    if getattr(rule, "hold", "days") == "structure" and STRUCTURE_FACTOR not in names:      # 2026-11-26
        names.append(STRUCTURE_FACTOR)
    if getattr(rule, "weighting", "equal") == "inverse_beta" and "low_beta_250" not in names:   # 2026-11-20
        names.append("low_beta_250")
    return names


# 2026-10-26 (the leak check): the paid tables' factors that count a missing row as 0 — every code since then, not
# only the codes the table holds (chips.ChipStore._paid); a run reading them is a new input
ZERO_FILLED = ("block_volume_20", "block_premium_20", "govbank_net_20", "govbank_dip_buy_20")
ZERO_FILL_VERSION = "every-code-2026-10-26"
# 2026-10-26: what read the leaky block_volume_20 — model J learned from it, the robot 3.5 from model J
LEAK_20261026 = ("block_volume_20", "ml_gbm_j", "rl_rolling35", "rolling35_equal")
# 2026-11-19 (docs/research/results.md「分點資料的涵蓋範圍偷看了未來」): the two branch factors had a value only for the
# stocks among the top 300 by turnover in any year to 2026; the models with low_daytrade_5 among their features
LEAK_20261119 = ("low_daytrade_5", "branch_informed_20", "ml_gbm_k", "ml_gbm_l", "ml_gbm_m", "ml_gbm_o", "ml_gbm_p",
                 "ml_gbm_q")


def reads_any(spec: dict, names) -> bool:
    """Whether a rule or a blend (a report's spec) reads any of ``names`` — its factors, its exclusion's factors,
    its sleeves'."""
    from quant_platform.research.blend import BlendRule, parse_spec

    try:
        rule = parse_spec(spec)
    except (ValueError, TypeError):
        return False
    members = [sleeve.rule for sleeve in rule.sleeves] if isinstance(rule, BlendRule) else [rule]
    return any(name in names for member in members for name in rule_inputs(member))


def model_feature_inputs(history: str | Path, factor_names: list[str]) -> list[str]:
    """2026-11-20 (docs/research/results.md「選手池的結果重算不出來」): the features of the tree models a rule reads —
    a tree model scores every session again from the features as they are now (``model.scores``), so the statements
    downloaded again on 11/15 changed those rules' results while their input (the model files) stayed the same, and
    22 of 30 sampled results no longer reproduced. A deep model keeps the scores it was trained with: left out."""
    from quant_platform.research.model import MODELS, model_dir, trained_features

    found: list[str] = []
    for name in factor_names:
        if name not in MODELS:
            continue
        folder = model_dir(history, MODELS[name]["version"])
        if (folder / "deep.npz").is_file():
            continue
        try:
            found += [feature for feature in trained_features(folder, folder.name) if feature not in found]
        except (OSError, ValueError, KeyError):
            continue
    return found


# 2026-11-19 (27877a8): monthly revenue growth waits for every month it reads to be filed — the values of about three
# in a thousand stock-days changed, and so did the scores of the tree models that learned from them; nothing in a run's
# input said so (the reproduce check of 11/22: #30466, model B's rule registered 11/04, 0.99 of its money). A changed
# method is not a file: the results registered before it are listed as stale (``revenue_stale``) and run again; making
# the method an input now would run again the 2,255 results registered since, which already are what the engine gives.
REVENUE_FIXED = "2026-11-20"         # results registered before this day read the growth as it was computed before
REVENUE_FACTORS = ("revenue_yoy", "revenue_yoy_3m", "revenue_accel")


def revenue_stale(research: str | Path, history: str | Path) -> list:
    """The pool's results registered before REVENUE_FIXED whose rule reads the monthly revenue growth — itself, through
    a tree model's features, or under a composite factor."""
    from quant_platform.research import reproduce_check

    reads: dict[tuple, bool] = {}
    found = []
    for record, rule in reproduce_check.pool(Path(research)):
        if str(record.created_at)[:10] >= REVENUE_FIXED:
            continue
        members = [sleeve.rule for sleeve in rule.sleeves] if hasattr(rule, "sleeves") else [rule]
        names = list(dict.fromkeys(name for member in members for name in rule_inputs(member)))
        key = tuple(sorted(names))
        if key not in reads:
            everything = names + composite_inputs(names)
            everything += model_feature_inputs(history, everything)
            reads[key] = any(name in REVENUE_FACTORS for name in everything)
        if reads[key]:
            found.append(record)
    return found


def mark_stale(research: str | Path, records: list, reason: str) -> int:
    """List ``records``' inputs as no longer what the engine gives (windows_since_2020-stale.json, read by
    ``record_trial``): asked for again they are run, not looked up. Returns how many were added."""
    path = Path(research) / "windows_since_2020-stale.json"
    stale = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    known = {row["input_hash"] for row in stale}
    added = [{"input_hash": record.input_hash, "trial": record.trial_id, "reason": reason}
             for record in records if record.input_hash not in known]
    if added:
        partial = path.with_suffix(".partial")
        partial.write_text(json.dumps(stale + added, ensure_ascii=False, indent=1), encoding="utf-8")
        partial.replace(path)
    return len(added)


def composite_inputs(factor_names: list[str]) -> list[str]:
    """2026-11-22 (docs/research/results.md「選手池的結果重算不出來」第二次): the factors under the ones made of others
    — a robot's blocks or slots (rl_timing.factor_names), a consensus list's members' factors — and under those. The
    11/20 fix added a tree model's features to a rule's inputs but looked only at the rule's own factors: the block
    robots (EPS growth and model F among their blocks) and the consensus lists (25 members' factors and models) kept an
    input that named model files only, so the statements downloaded again on 11/15 changed their results under an
    unchanged hash (#29984, #30926, #32881 of the 11/22 sample)."""
    from quant_platform.research import rl_timing

    versions = {"rl_all": rl_timing.ALL_VERSION, "all_equal": rl_timing.ALL_VERSION,
                "rl_blocks": rl_timing.BLOCK_VERSION, "block_equal": rl_timing.BLOCK_VERSION,
                "rl_worst": rl_timing.WORST_VERSION,
                "rl_rolling": rl_timing.ROLLING_VERSION, "rolling_equal": rl_timing.ROLLING_VERSION,
                "rl_rolling32": rl_timing.ROLLING32_VERSION, "rolling32_equal": rl_timing.ROLLING32_VERSION,
                "rl_rolling33": rl_timing.ROLLING33_VERSION, "rolling33_equal": rl_timing.ROLLING33_VERSION,
                "rl_rolling34": rl_timing.ROLLING34_VERSION, "rolling34_equal": rl_timing.ROLLING34_VERSION,
                "rl_rolling35": rl_timing.ROLLING35_VERSION, "rolling35_equal": rl_timing.ROLLING35_VERSION}
    seen, found, pending = set(factor_names), [], list(factor_names)
    while pending:
        name = pending.pop(0)
        if name in versions:
            under = rl_timing.factor_names(versions[name])
        elif name in CONSENSUS_FACTORS:
            from quant_platform.research.consensus import members

            under = [inner for _trial, _name, rule in members(name) for inner in rule_inputs(rule)]
        else:
            continue
        for inner in under:
            if inner not in seen:
                seen.add(inner)
                found.append(inner)
                pending.append(inner)
    return found


def input_digests(history: str | Path, factor_names: list[str], uses_exit: bool) -> dict[str, object]:
    """The files besides prices a run reads, as part of its input: statements, the exit models, the
    trained factor models — and (2026-11-20) the tables the tree models' features read, (2026-11-22) the tables and
    models under the composite factors (``composite_inputs``)."""
    payload: dict[str, object] = {}
    reversed_of = [REVERSED_OF[name] for name in factor_names if name in REVERSED_OF]
    if reversed_of:                 # 2026-11-21: a reversed factor reads what its factor reads (no other rule changes)
        factor_names = list(dict.fromkeys([*factor_names, *reversed_of]))
    under = composite_inputs(factor_names)
    if under:                       # 2026-11-22: what a robot's blocks and a consensus list's members read
        payload["composite"] = sorted(under)
        factor_names = list(dict.fromkeys([*factor_names, *under]))
    features = model_feature_inputs(history, factor_names)
    if features:                    # the tables behind a model's features are this run's input too
        factor_names = list(dict.fromkeys([*factor_names, *features]))
    if "factor_momentum" in factor_names:      # 2026-10-28: it picks among every base factor, which reads their tables
        from quant_platform.research.factor_timing import base_factors

        payload["factor_momentum"] = base_factors()
        factor_names = list(dict.fromkeys([*factor_names, *payload["factor_momentum"]]))
    if any(name in ZERO_FILLED for name in factor_names):
        payload["paid_fill"] = ZERO_FILL_VERSION
    if any(name in US_FACTORS for name in factor_names):       # 2026-11-21: the US index's closes
        from quant_platform.research.us_factors import digest as us_digest

        payload["us"] = us_digest(history, RECENT_END)
    if any(name in CASH_FACTORS for name in factor_names):     # 2026-11-20: the cash table (with its statement items)
        from quant_platform.research.fundamentals import CASH_FILE
        from quant_platform.research.fundamentals import digest as statements_digest

        payload["cash"] = statements_digest(history, RECENT_END, CASH_FILE)
    if any(name in ORDER_FACTORS for name in factor_names):    # 2026-12-11: the filings' table
        from quant_platform.research.filings import ORDERS_FILE
        from quant_platform.research.fundamentals import digest as statements_digest

        payload["orders"] = statements_digest(history, RECENT_END, ORDERS_FILE)
    if any(name in STATEMENT_FACTORS or name in EARNINGS_FACTORS or name in BALANCE_FACTORS     # the statements too
           for name in factor_names):
        from quant_platform.research.fundamentals import digest as statements_digest

        payload["statements"] = statements_digest(history, RECENT_END)
    if any(name in PAID_FACTORS for name in factor_names):     # 2026-10-21: the paid tables it read
        from quant_platform.research.chips import PAID_SOURCES
        from quant_platform.research.history.paid import digest as paid_digest

        payload["paid"] = paid_digest(history, RECENT_END, sorted({PAID_SOURCES[name] for name in factor_names
                                                                    if name in PAID_FACTORS}))
    if any(name in HOLDER_FACTORS for name in factor_names):   # 2026-10-21: the holder brackets it read
        from quant_platform.research.history.tdcc import digest as holders_digest

        payload["holders"] = holders_digest(history, RECENT_END)
    if uses_exit:                                              # C1b: the exit models are part of the input
        from quant_platform.research.exits import digest as exits_digest
        from quant_platform.research.exits import exits_dir

        payload["exit"] = exits_digest(exits_dir(history))
    if any(name in ROLLING_VOTE_FACTORS for name in factor_names):   # 2026-11-28: the votes file
        from quant_platform.research.model import models_root as models_of   # (imported under another name below)
        from quant_platform.research.rolling_vote import digest as vote_digest

        payload["rolling_vote"] = vote_digest(models_of(history))
    if any(name in CONSENSUS_FACTORS for name in factor_names):  # 2026-10-11: the members and their models
        from quant_platform.research.consensus import digest as consensus_digest

        used = [name for name in factor_names if name in CONSENSUS_FACTORS]
        payload["consensus"] = (consensus_digest(history) if used == ["t0_consensus"]     # as first registered
                                else {name: consensus_digest(history, name) for name in used})
    if "factor_momentum" in factor_names and "statements" not in payload:   # its base factors read the statements
        from quant_platform.research.fundamentals import digest as statements_digest

        payload["statements"] = statements_digest(history, RECENT_END)
    if "rl_timing" in factor_names:                             # 2026-10-14: the robot 2.0's trained weights
        from quant_platform.research.model import models_root
        from quant_platform.research.rl_timing import VERSION as ROBOT_VERSION
        from quant_platform.research.rl_timing import digest as robot_digest

        payload["robot"] = robot_digest(models_root(history) / ROBOT_VERSION, until=RECENT_END)
    if any(name in ("rl_all", "all_equal") for name in factor_names):   # the robot 2.1, its factors and models
        from quant_platform.research.fundamentals import digest as statements_digest
        from quant_platform.research.model import MODELS, digest, model_dir, models_root
        from quant_platform.research.rl_timing import ALL_VERSION
        from quant_platform.research.rl_timing import digest as robot_digest

        payload.setdefault("statements", statements_digest(history, RECENT_END))
        payload["models_all"] = {name: digest(model_dir(history, MODELS[name]["version"]), until=RECENT_END) for name in MODEL_FACTORS}
        if "rl_all" in factor_names:
            payload["robot_all"] = robot_digest(models_root(history) / ALL_VERSION, until=RECENT_END)
    if "rl_free" in factor_names or "rl_free41" in factor_names:    # 2026-10-16: the robots 4.0 and 4.1's weights
        from quant_platform.research.model import models_root
        from quant_platform.research.rl_free import VERSION as FREE_VERSION
        from quant_platform.research.rl_free import VERSION_41
        from quant_platform.research.rl_free import digest as free_digest

        version = VERSION_41 if "rl_free41" in factor_names else FREE_VERSION
        payload["robot_free"] = free_digest(models_root(history) / version)
    if any(name in ("rl_blocks", "block_equal") for name in factor_names):   # 2026-10-16: the robot 3.0 and model F
        from quant_platform.research.model import MODELS, digest, model_dir, models_root
        from quant_platform.research.rl_timing import BLOCK_VERSION
        from quant_platform.research.rl_timing import digest as robot_digest

        payload["model_f"] = digest(model_dir(history, MODELS["ml_gbm_ens"]["version"]), until=RECENT_END)
        if "rl_blocks" in factor_names:
            payload["robot_blocks"] = robot_digest(models_root(history) / BLOCK_VERSION, until=RECENT_END)
    if "rl_worst" in factor_names:                               # 2026-10-16: the reverse robot, model F
        from quant_platform.research.model import MODELS, digest, model_dir, models_root
        from quant_platform.research.rl_timing import WORST_VERSION
        from quant_platform.research.rl_timing import digest as robot_digest

        payload["model_f"] = digest(model_dir(history, MODELS["ml_gbm_ens"]["version"]), until=RECENT_END)
        payload["robot_worst"] = robot_digest(models_root(history) / WORST_VERSION, until=RECENT_END)
    if any(name in ("rl_rolling", "rolling_equal") for name in factor_names):   # 2026-10-16: the robot 3.1, model F
        from quant_platform.research.model import MODELS, digest, model_dir, models_root
        from quant_platform.research.rl_timing import ROLLING_VERSION
        from quant_platform.research.rl_timing import digest as robot_digest

        payload["model_f"] = digest(model_dir(history, MODELS["ml_gbm_ens"]["version"]), until=RECENT_END)
        payload["robot_rolling"] = robot_digest(models_root(history) / ROLLING_VERSION, until=RECENT_END)    # the yardstick reads it too
    for pair, key in ((("rl_rolling32", "rolling32_equal"), "32"), (("rl_rolling33", "rolling33_equal"), "33"),
                      (("rl_rolling34", "rolling34_equal"), "34"), (("rl_rolling35", "rolling35_equal"), "35")):
        if any(name in pair for name in factor_names):           # 2026-10-20: the robots 3.2 and 3.3
            from quant_platform.research.model import MODELS, digest, model_dir, models_root
            from quant_platform.research.rl_timing import (
                ROLLING32_VERSION, ROLLING33_VERSION, ROLLING34_VERSION, ROLLING35_VERSION,
            )
            from quant_platform.research.rl_timing import digest as robot_digest

            for factor in ("ml_gbm_ens", "ml_gbm_ext", "ml_deep2_top") + (("ml_gbm_i", "ml_gbm_j") if key == "35" else ()):
                payload[f"model_{factor}"] = digest(model_dir(history, MODELS[factor]["version"]), until=RECENT_END)
            if key == "35":                                      # 2026-10-23: its paid slots read these tables
                from quant_platform.research.chips import PAID_SOURCES
                from quant_platform.research.history.paid import digest as paid_digest
                from quant_platform.research.history.tdcc import digest as holders_digest

                payload["holders"] = holders_digest(history, RECENT_END)
                payload["paid"] = paid_digest(history, RECENT_END, sorted({PAID_SOURCES["margin_safe"],
                                                                           PAID_SOURCES["low_pledge_loan_20"]}))
            payload[f"robot_rolling{key}"] = robot_digest(models_root(history) / {
                "32": ROLLING32_VERSION, "33": ROLLING33_VERSION, "34": ROLLING34_VERSION, "35": ROLLING35_VERSION}[key], until=RECENT_END)
    if any(name in TECH_FACTORS for name in factor_names):      # 2026-10-10: the technical robot's policies
        from quant_platform.research.tech_rl import digest as tech_digest
        from quant_platform.research.tech_rl import tech_dir

        used = [name for name in factor_names if name in TECH_FACTORS]
        payload["tech"] = (tech_digest(tech_dir(history)) if used == ["rl_tech"]       # as the 1.0.0 trials were registered
                           else {name: tech_digest(tech_dir(history, TECH_FACTOR_VERSION[name])) for name in used})
    if any(name in MODEL_FACTORS for name in factor_names):     # R15-B: the trained models are part of the input
        from quant_platform.research.model import MODELS, digest, model_dir

        used = [name for name in factor_names if name in MODEL_FACTORS]
        if used == ["ml_gbm"]:                   # the form the gbm-1.0.0 trials were registered with
            payload["model"] = {"version": MODELS["ml_gbm"]["version"],
                                "digest": digest(model_dir(history, MODELS["ml_gbm"]["version"]), until=RECENT_END)}
        else:
            payload["model"] = {name: {"version": MODELS[name]["version"],
                                       "digest": digest(model_dir(history, MODELS[name]["version"]), until=RECENT_END)} for name in used}
    return payload


def stale_inputs(research: Path) -> set[str]:
    """The input hashes of registered results the engine no longer reproduces (research/windows2020.py STALE)."""
    path = Path(research) / "windows_since_2020-stale.json"
    try:
        return {row["input_hash"] for row in json.loads(path.read_text(encoding="utf-8"))} if path.is_file() else set()
    except (OSError, ValueError, KeyError):
        return set()


def record_trial(registry: TrialRegistry, reports_dir: Path, spec_hash: str, spec_name: str, payload: dict,
                 build_report, data_fingerprint: str, family: str, engine: str,
                 stamp: str | None = None) -> tuple[object, dict]:
    """Register one run on the selection period: the same input (``payload``) is looked up, not rerun;
    otherwise ``build_report()`` runs it, the report is saved and the metrics registered with the gate."""
    input_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    existing = registry.find("candidate", PERIOD, input_hash)
    if existing is not None and input_hash in stale_inputs(reports_dir.parent):
        # 2026-10-28 (research_method §7「重現性」): the engine no longer reproduces that result (an input its hash left
        # out had changed), so it is not the answer — run again under a hash that says so
        payload = {**payload, "stale_rerun": input_hash}
        input_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
        existing = registry.find("candidate", PERIOD, input_hash)
    if existing is not None:
        return existing, json.loads((reports_dir / existing.report_file).read_text(encoding="utf-8"))
    plan = payload["plan"]
    report = build_report()
    report["data_fingerprint"] = data_fingerprint
    report["plan"] = plan
    if "model" in payload:
        report["model"] = payload["model"]
    stamp = stamp or datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_file = f"{PERIOD}-{family}-{spec_hash[:8]}-{stamp}.json"
    (reports_dir / report_file).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    metrics = report_metrics(report, engine, plan)
    record = registry.register(kind="candidate", period=PERIOD, spec_hash=spec_hash, spec_name=spec_name,
                               input_hash=input_hash, data_fingerprint=data_fingerprint, report_file=report_file,
                               metrics=metrics)
    return record, report


def report_metrics(report: dict, engine: str, plan: dict) -> dict[str, object]:
    """The registered metrics of a report, with the gate's reasons (2026-10-17: also for robustness checks)."""
    strategy, benchmark = report["strategy"], report["benchmark"]
    metrics = {
        "engine": engine, "start": report["start"], "end": report["end"], "plan": plan,
        "xirr": strategy["xirr"], "benchmark_xirr": benchmark["xirr"], "max_drawdown": strategy["max_drawdown"],
        "benchmark_max_drawdown": benchmark["max_drawdown"], "final_value": strategy["final_value"],
        "benchmark_final_value": benchmark["final_value"], "contributed": strategy["contributed"],
        "full_period_excess": report["full_period_excess"], "since_2020_excess": report["since_2020"]["excess"],
        "since_2020_final_value": report["since_2020"]["strategy"]["final_value"],
        "since_2020_benchmark_final_value": report["since_2020"]["benchmark"]["final_value"],
        # 2026-10-30 (使用者：直接用兩種方式，一個是未實現一個是已實現): both kept; 2026-11-02 (1.6.1): the excess above is
        # both sold at the cut point (sold_value), the money counted beside
        "counted_value": strategy.get("counted_value"), "benchmark_sold_value": benchmark.get("sold_value"),
        "sold_value": strategy.get("sold_value"),
        "since_2020_sold_value": report["since_2020"]["strategy"].get("sold_value"),
        "full_period_counted_excess": report.get("full_period_counted_excess"),
        "since_2020_counted_excess": report["since_2020"].get("counted_excess"),
        "paper": strategy.get("paper"),
        "since_2020_counted_value": report["since_2020"]["strategy"].get("counted_value"),
        "since_2020_benchmark_sold_value": report["since_2020"]["benchmark"].get("sold_value"),
        "full_period_paper_excess": report.get("full_period_paper_excess"),
        "since_2020_paper_excess": report["since_2020"].get("paper_excess"),
        "windows": report["windows"], "trades": strategy["trades"], "costs": strategy["fees"] + strategy["taxes"],
        "cost_share": report["activity"].get("cost_share"), "turnover": report["activity"].get("turnover"),
        "orders_per_month": report["activity"].get("orders_per_month"),
    }
    metrics["reasons"] = gate(metrics)
    return metrics


# --- batches -----------------------------------------------------------------------------------
OSCILLATORS = ("rsi_14", "kd_k", "bollinger_b")
FIRST_FACTORS = tuple(PRICE_FACTORS) + tuple(TECHNICAL)


def factor_batch() -> list[DailyRule]:
    """One rule per factor (and the oscillators reversed: buy the oversold), alone and with half the
    account kept in 0050: different factors, not parameter variants (the owner, 2026-10-04)."""
    # the 19 price, trading and technical factors this batch was run with (the chip factors have their own)
    singles: list[tuple[str, dict[str, float]]] = [(FACTOR_LABELS[name], {name: 1.0}) for name in FIRST_FACTORS]
    singles += [(f"反向：{FACTOR_LABELS[name]}（買超賣）", {name: -1.0}) for name in OSCILLATORS]
    rules = []
    for label, factors in singles:
        for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
            rules.append(DailyRule(name=f"每天 {label}：前 20 名{word}"[:80], factors=factors, core=core))
    return rules


def risk_batch() -> list[DailyRule]:
    """2026-10-04, the owner: add an industry cap to bring the drawdown into the gate. The two strongest
    trend factors and trend mixed with liquidity (large, actively traded stocks), each with at most 30%
    of the picks from one industry, alone and with half the account in 0050."""
    families = [
        ("站上 200 日均線的幅度", {"trend_200": 1.0}),
        ("接近 52 週高點", {"high_52w": 1.0}),
        ("站上 200 日均線＋成交值大", {"trend_200": 1.0, "liquidity": 1.0}),
    ]
    rules = []
    for label, factors in families:
        for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
            rules.append(DailyRule(name=f"每天 {label}：前 20 名、同產業最多 3 成{word}"[:80], factors=factors,
                                   core=core, industry_cap=0.3))
    # the 30% cap with half in 0050 missed the drawdown gate by a fraction of a point: a 20% cap
    for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
        rules.append(DailyRule(name=f"每天 站上 200 日均線的幅度：前 20 名、同產業最多 2 成{word}", factors={"trend_200": 1.0},
                               core=core, industry_cap=0.2))
    return rules


def chip_batch() -> list[DailyRule]:
    """R13 (2026-10-04): one rule per chip and fundamental factor, and the two whose opposite is the
    better-known story reversed (margin falling = retail leaving; small caps), alone and half in 0050."""
    singles: list[tuple[str, dict[str, float]]] = [(CHIP_FACTORS[name], {name: 1.0}) for name in CHIP_FACTORS]
    singles += [("反向：融資餘額減少（20 日）", {"margin_growth_20": -1.0}), ("反向：市值小（小型股）", {"market_cap": -1.0})]
    rules = []
    for label, factors in singles:
        for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
            rules.append(DailyRule(name=f"每天 {label}：前 20 名{word}"[:80], factors=factors, core=core))
    return rules


def combo_batch() -> list[DailyRule]:
    """2026-10-04: alone the chip and fundamental factors lose to 0050 (their daily changes churn the
    top 20), so they confirm the strongest trend factor instead: trend plus revenue growth, plus
    investment-trust buying, plus foreign buying; industry cap 30%, alone and half in 0050."""
    families = [
        ("站上 200 日均線＋月營收年增", {"trend_200": 1.0, "revenue_yoy": 1.0}),
        ("站上 200 日均線＋投信買超", {"trend_200": 1.0, "trust_buy_20": 1.0}),
        ("站上 200 日均線＋外資買超", {"trend_200": 1.0, "foreign_buy_20": 1.0}),
    ]
    rules = []
    for label, factors in families:
        for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
            rules.append(DailyRule(name=f"每天 {label}：前 20 名、同產業最多 3 成{word}"[:80], factors=factors,
                                   core=core, industry_cap=0.3))
    return rules


def tpex_batch() -> list[DailyRule]:
    """R6 (2026-10-05): the risk batch's three trend families (30% industry cap, alone and half in 0050)
    on listed plus TPEx stocks: the same rules on a wider universe, to see whether the TPEx small and
    mid caps add return or only volatility."""
    rules = []
    for rule in risk_batch()[:6]:
        # 2026-10-18: the strongest rules are no longer all named 每天 …; the mark goes in front then
        name = (rule.name.replace("每天 ", "每天（上市＋上櫃）", 1) if rule.name.startswith("每天 ")
                else "（上市＋上櫃）" + rule.name)[:80]
        rules.append(rule.model_copy(update={"name": name, "universe": "all"}))
    return rules


def overlay_batch() -> list[DailyRule]:
    """R7 (2026-10-05): two risk controls on the strongest rule so far (trend, top 20, 30% industry cap;
    its drawdown was 45%, and 39% with half in 0050): a 15% trailing stop, the TAIEX 200-day filter, and
    both; alone and half in 0050. New mechanisms with settings fixed in advance, not a parameter search."""
    variants = [("跌離買進後高點 15% 停損", {"stop_loss": 0.15}),
                ("加權指數跌破 200 日均線就空手", {"market_filter": "taiex_200"}),
                ("停損＋指數濾網", {"stop_loss": 0.15, "market_filter": "taiex_200"})]
    rules = []
    for label, extra in variants:
        for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
            rules.append(DailyRule(name=f"每天 站上 200 日均線：前 20 名、同產業最多 3 成、{label}{word}",
                                   factors={"trend_200": 1.0}, industry_cap=0.3, core=core, **extra))
    return rules


def holdings_batch() -> list[DailyRule]:
    """R7b (2026-10-06, the owner: 繼續研究): the deepest drawdowns of the trend rule were its own
    holdings crashing while TAIEX did not, so two controls that look at the holdings: weights by inverse
    volatility, and the account's own trend (stock part to 0050 while the rule's own account is below
    its 200-day average), and both; alone and half in 0050. Settings fixed in advance."""
    variants = [("依波動度配置", {"weighting": "inverse_vol"}),
                ("帳戶跌破自己的 200 日均線就換 0050", {"account_filter": "own_200"}),
                ("依波動度配置＋帳戶濾網", {"weighting": "inverse_vol", "account_filter": "own_200"})]
    rules = []
    for label, extra in variants:
        for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
            rules.append(DailyRule(name=f"每天 站上 200 日均線：前 20 名、同產業最多 3 成、{label}{word}",
                                   factors={"trend_200": 1.0}, industry_cap=0.3, core=core, **extra))
    return rules


def model_batch() -> list[DailyRule]:
    """R15 stage B (2026-10-06): hold the top 20 by the walk-forward model's score, with the 30% industry
    cap, alone and half in 0050, equal and inverse-volatility amounts (the one sizing that helped)."""
    rules = []
    for weighting, words in (("equal", ""), ("inverse_vol", "、依波動度配置")):
        for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
            rules.append(DailyRule(name=f"每天 機器學習綜合分數：前 20 名、同產業最多 3 成{words}{word}",
                                   factors={"ml_gbm": 1.0}, industry_cap=0.3, core=core, weighting=weighting))
    return rules


def model_excess_batch() -> list[DailyRule]:
    """R15 stage B, gbm-1.1.0 (2026-10-06): the excess-return model's top 20, industry cap 30%, alone and
    half in 0050 (equal amounts: inverse volatility changed little for the first model)."""
    return [DailyRule(name=f"每天 機器學習（超額報酬標籤）：前 20 名、同產業最多 3 成{word}",
                      factors={"ml_gbm_excess": 1.0}, industry_cap=0.3, core=core)
            for core, word in ((0.0, ""), (0.5, "、一半放 0050"))]


def statement_batch() -> list[DailyRule]:
    """2026-10-06: one rule per statement factor, alone and half in 0050 (like the chip factors), and the
    statement-aware model's top 20 (gbm-1.2.0), industry cap 30%, alone and half in 0050."""
    rules = []
    for name, label in STATEMENT_FACTORS.items():
        for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
            rules.append(DailyRule(name=f"每天 {label}：前 20 名{word}"[:80], factors={name: 1.0}, core=core))
    for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
        rules.append(DailyRule(name=f"每天 機器學習（含財報）：前 20 名、同產業最多 3 成{word}",
                               factors={"ml_gbm_statements": 1.0}, industry_cap=0.3, core=core))
    return rules


def turnover_batch() -> list[DailyRule]:
    """2026-10-07 (the owner: 都要): the T0 candidate trades about 37 times a month; two ways to trade less,
    fixed in advance — rank on the model score's 5-session average (still deciding daily), or decide once a
    week — each alone and half in 0050."""
    rules = []
    for label, extra in (("分數取近 5 日平均", {"smooth": 5}), ("每週決策", {"check": "weekly"})):
        for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
            rules.append(DailyRule(name=f"機器學習（含財報）：前 20 名、同產業最多 3 成、{label}{word}",
                                   factors={"ml_gbm_statements": 1.0}, industry_cap=0.3, core=core, **extra))
    return rules


def exits_batch() -> list[DailyRule]:
    """R15 C1b (2026-10-07): the best trend rule with the learned exit, alone and half in 0050."""
    from quant_platform.research.exits import base_rule as exit_base

    rules = []
    for core, word in ((0.0, ""), (0.5, "、一半放 0050")):
        rules.append(exit_base().model_copy(update={
            "name": f"每天 站上 200 日均線：前 20 名、同產業最多 3 成、依波動度配置、學習出場{word}",
            "core": core, "exit_model": "q1"}))
    return rules


def model_60_batch() -> list[DailyRule]:
    """2026-10-09: the 60-session model (gbm-1.3.0), weekly, top 20, at most 3 in 10 per industry, alone and
    half in 0050 — the same settings as the weekly 20-session model rule, so only the label differs."""
    return [DailyRule(name=f"機器學習（含財報、預測 60 日）：前 20 名、同產業最多 3 成、每週決策{word}",
                      factors={"ml_gbm_60": 1.0}, industry_cap=0.3, check="weekly", core=core)
            for core, word in ((0.0, ""), (0.5, "、一半放 0050"))]


def t0_hunt_batch() -> list:
    """2026-10-09: the revenue event factor and three more blends (research/blend.py ``t0_hunt_batch``)."""
    from quant_platform.research.blend import t0_hunt_batch as hunt

    return hunt()


def vol_scale_batch() -> list:
    """2026-10-09: the best 100%-stock rules scaled by their own volatility (research/blend.py ``vol_scale_batch``)."""
    from quant_platform.research.blend import vol_scale_batch as scaled_batch

    return scaled_batch()


def low_drawdown_batch() -> list:
    """2026-10-09: 100% stocks with a shallower drawdown (research/blend.py ``low_drawdown_batch``)."""
    from quant_platform.research.blend import low_drawdown_batch as lowdd

    return lowdd()


def large_cap_batch() -> list:
    """2026-10-09: picking among the 100 largest stocks only (research/blend.py ``large_cap_batch``)."""
    from quant_platform.research.blend import large_cap_batch as large

    return large()


def large_cap_second_batch() -> list:
    """2026-10-09: three more large-cap rules (research/blend.py ``large_cap_second_batch``)."""
    from quant_platform.research.blend import large_cap_second_batch as second

    return second()


def evidence_batch() -> list[DailyRule]:
    """2026-10-10, registered before any of the new factors' strength was looked at: the six ideas ranked
    by the Taiwan-quant review (reports/台股量化 開源專案與實證.md), all 100% stocks, top 20, at most 3 in 10
    from one industry. (1) the revenue calendar: trend plus 3-month revenue growth, deciding once a month
    after every revenue is public, on the T0 candidate's frame; (2) trend plus its continuity, equal
    amounts (run only if continuity is not just calmness: see the design check in research_method);
    (3) intraday momentum on the T0 candidate's frame; (4) industry-residual momentum, equal amounts;
    (5) the full-market trend rule refusing lottery-like stocks; (6) a four-factor score like FinLab's
    published one (revenue, 6-month momentum, ROE, calmness) on the revenue calendar — calibrating how much
    a public backtest shrinks on this engine."""
    large = {"industry_cap": 0.3, "large_caps": 100}
    return [
        DailyRule(name="大型股（市值前 100）站上 200 日均線＋近 3 個月營收年增：前 20 名、同產業最多 3 成、營收公布後換股、依波動度配置",
                  factors={"trend_200": 1.0, "revenue_yoy_3m": 1.0}, check="revenue", weighting="inverse_vol", **large),
        DailyRule(name="大型股（市值前 100）站上 200 日均線＋趨勢連續性：前 20 名、同產業最多 3 成、每檔等額",
                  factors={"trend_200": 1.0, "fip_12": 1.0}, **large),
        DailyRule(name="大型股（市值前 100）日內動能：前 20 名、同產業最多 3 成、依波動度配置",
                  factors={"imom_12": 1.0}, weighting="inverse_vol", **large),
        DailyRule(name="大型股（市值前 100）產業殘差動能：前 20 名、同產業最多 3 成、每檔等額",
                  factors={"resid_mom_12": 1.0}, **large),
        DailyRule(name="每天 站上 200 日均線：前 20 名、同產業最多 3 成、依波動度配置、不買樂透型股票",
                  factors={"trend_200": 1.0}, industry_cap=0.3, weighting="inverse_vol", exclude="v1"),
        DailyRule(name="四因子 近 3 個月營收年增＋6 個月動能＋ROE＋60 日低波動：前 20 名、同產業最多 3 成、營收公布後換股",
                  factors={"revenue_yoy_3m": 1.0, "momentum_6": 1.0, "roe_ttm": 1.0, "low_volatility_60": 1.0},
                  check="revenue", industry_cap=0.3),
    ]


def tech_bot_batch() -> list[DailyRule]:
    """2026-10-10 (使用者：純技術分析的 RL 機器人): the robot itself — it buys only stocks it wants, best first
    (top 20, at most 3 in 10 from one industry), and alone decides every sale (the engine's own keep zone and
    holding period are set wide so they never sell first) — and its score alone in an ordinary rule (the
    usual keep zone and 20-session holding, no robot sales), to see what its exits add."""
    return [
        DailyRule(name="技術分析 RL 機器人：只看價格與成交量，自己決定買賣（前 20 名、同產業最多 3 成）",
                  factors={"rl_tech": 1.0}, exit_model="tech1", keep=5, min_hold=250, industry_cap=0.3),
        DailyRule(name="技術分析 RL 機器人分數：前 20 名、同產業最多 3 成（一般保留與持有規則）",
                  factors={"rl_tech": 1.0}, industry_cap=0.3),
    ]


def t0_equal_batch() -> list:
    """2026-10-10 (RL 3.0's result: equal shares of the T0 candidates beat its own allocation): one account
    split equally among every 100%-stock daily T0 candidate at the time it runs, the shares set when money
    arrives (each sleeve runs its own rule with its share of the owner's cash flow)."""
    from pathlib import Path as _Path

    from quant_platform.research.blend import BlendRule, Sleeve
    from quant_platform.research.rl_strategies import t0_candidates

    specs = t0_candidates(_Path("instance") / "research")
    if len(specs) < 2:
        return []
    share = 1 / len(specs)
    sleeves = tuple(Sleeve(rule=DailyRule.model_validate(spec), share=share) for _trial, _name, spec in specs)
    return [BlendRule(name=f"組合：全部 T0 候選平均分配（{len(specs)} 個策略、100% 個股）", sleeves=sleeves)]


def tech_bot_weekly_batch() -> list[DailyRule]:
    """2026-10-10: the robot's second version (tech-rl-1.1.0, weekly decisions on the next five sessions),
    the same two rules as ``tech_bot_batch`` deciding weekly."""
    return [
        DailyRule(name="技術分析 RL 機器人（每週）：只看價格與成交量，自己決定買賣（前 20 名、同產業最多 3 成）",
                  factors={"rl_tech_weekly": 1.0}, exit_model="tech2", keep=5, min_hold=250, industry_cap=0.3,
                  check="weekly"),
        DailyRule(name="技術分析 RL 機器人分數（每週）：前 20 名、同產業最多 3 成（一般保留與持有規則）",
                  factors={"rl_tech_weekly": 1.0}, industry_cap=0.3, check="weekly"),
    ]


def consensus_batch() -> list[DailyRule]:
    """2026-10-11 (全面研究「立即採用」第 1 項): the T0 consensus list, its top 20 and — registered together,
    not chosen after — its top 40 as the structural counterpart. Weekly like most members."""
    common = {"check": "weekly", "keep": 3, "min_hold": 20, "industry_cap": 0.3}
    return [
        DailyRule(name="T0 共識清單（25 個 T0 候選投票）：前 20 名、同產業最多 3 成、每週決策",
                  factors={"t0_consensus": 1.0}, top=20, **common),
        DailyRule(name="T0 共識清單（25 個 T0 候選投票）：前 40 名、同產業最多 3 成、每週決策",
                  factors={"t0_consensus": 1.0}, top=40, **common),
    ]


def rolling_vote_batch() -> list[DailyRule]:
    """2026-11-28 (docs/research/results.md「滾動共識名單」, written before the run): the stocks most of the month's
    20 to-date-best rules hold — top 20 (judged) and top 40 (the structural counterpart), in ``consensus_batch``'s
    framework."""
    common = {"check": "weekly", "keep": 3, "min_hold": 20, "industry_cap": 0.3}
    return [
        DailyRule(name="滾動共識名單（每月重選 20 個規則投票、票數看實際持股）：前 20 名、同產業最多 3 成、每週決策",
                  factors={"rolling_consensus": 1.0}, top=20, **common),
        DailyRule(name="滾動共識名單（每月重選 20 個規則投票、票數看實際持股）：前 40 名、同產業最多 3 成、每週決策",
                  factors={"rolling_consensus": 1.0}, top=40, **common),
    ]


def rolling_vote_guard_batch() -> list[DailyRule]:
    """2026-11-28 (docs/research/results.md「滾動共識名單加大盤護欄」, written before the run): the rolling consensus
    top 20 sold at the open and bought at the close — as the T0 consensus list's rules the guards were measured on
    (#41643, #41644, #42610, #43939) — without a guard (the reference) and with each of the three guards."""
    common = {"factors": {"rolling_consensus": 1.0}, "top": 20, "check": "weekly", "keep": 3, "min_hold": 20,
              "industry_cap": 0.3, "execution": "split"}
    head = "滾動共識名單（每月重選 20 個規則投票）：前 20 名、同產業最多 3 成、每週決策＋開盤賣、收盤買"
    return [DailyRule(name=head, **common),
            DailyRule(name=head + "・加權指數跌破 200 日均線就減碼一半", vol_scale="taiex_half", **common),
            DailyRule(name=head + "・大盤跌破 200 日均線依大盤波動減碼（最多一半）", vol_scale="taiex_vol", **common),
            DailyRule(name=head + "・大盤跌破 200 日均線或美國景氣過熱就減碼一半", vol_scale="us_hot_half", **common)]


def dev_consensus_batch() -> list[DailyRule]:
    """2026-10-11: the clean test of the consensus method — the 180 development-period scan finalists voting,
    top 20 and top 40 registered together, weekly like ``consensus_batch``."""
    common = {"check": "weekly", "keep": 3, "min_hold": 20, "industry_cap": 0.3}
    return [
        DailyRule(name="開發期共識清單（180 個搜尋最後名單投票）：前 20 名、同產業最多 3 成、每週決策",
                  factors={"dev_consensus": 1.0}, top=20, **common),
        DailyRule(name="開發期共識清單（180 個搜尋最後名單投票）：前 40 名、同產業最多 3 成、每週決策",
                  factors={"dev_consensus": 1.0}, top=40, **common),
    ]


def model_f_batch() -> list[DailyRule]:
    """2026-10-12: gbm-2.0.0 as a rule — only if it passed its registered gate (research/model_ensemble.py)."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models")
    print(f"gbm-2.0.0 門檻（2016-2020 前 20 名多賺）：{check}", flush=True)
    if not check["passed"]:
        return []
    return [DailyRule(name="機器學習集成（模型 F）：前 20 名、同產業最多 3 成、每週決策", factors={"ml_gbm_ens": 1.0},
                      check="weekly", industry_cap=0.3)]


def deep_batch() -> list[DailyRule]:
    """2026-10-16: the deep model as a rule — only if its development years' top-20 gain is at least gbm-2.0.0's."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models", "dl-1.0.0", "gbm-2.0.0")
    print(f"dl-1.0.0 門檻（2016-2020 前 20 名多賺，對 gbm-2.0.0）：{check}", flush=True)
    if not check["passed"]:
        return []
    return [DailyRule(name="深度學習模型：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors={"ml_deep": 1.0},
                      check="weekly", industry_cap=0.3, hold="trend", min_hold=0),
            DailyRule(name="深度學習模型：前 20 名、同產業最多 3 成、每天決策、月線上續抱", factors={"ml_deep": 1.0},
                      check="daily", industry_cap=0.3, hold="trend", min_hold=0)]


def deep2_batch() -> list[DailyRule]:
    """2026-10-17 (使用者：深度學習繼續優化): each second-version deep model as a rule — only past its registered gate
    (research/model_deep2.py: 2016-2020 top-20 gain at least gbm-2.2.0's, four of five years at +0.6% or more)."""
    from quant_platform.research.model_deep2 import gate

    rules = []
    for factor, version, label in (("ml_deep2", "dl-2.0.0", "深度學習第二版"), ("ml_deep2_top", "dl-2.1.0", "深度學習第二版・前一成")):
        check = gate(Path("instance") / "research" / "models", version)
        print(f"{version} 門檻（2016-2020 前 20 名多賺不少於 gbm-2.2.0，且 5 年中至少 4 年 ≥ +0.6%）：{check}", flush=True)
        if check["passed"]:
            rules.append(DailyRule(name=f"{label}：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors={factor: 1.0},
                                   check="weekly", industry_cap=0.3, hold="trend", min_hold=0))
    return rules


def deep2_cost_batch() -> list[DailyRule]:
    """2026-10-17 (使用者：你覺得要分析什麼就分析; docs/research_dl_exits_review.md E1 and D2): dl-2.1.0 passed its
    model gate but its rule (#4912) paid 95% of the money put in as costs and lost to 0050 from 2020-10; model G's
    (#4629) paid 87%. Three registered rules, the same frame without the trend hold (a holding stays while in the
    top 60, and one leaving it is swapped only when the replacement's expected 20-session excess beats it by more
    than a round trip — ``switching="cost1"``): dl-2.1.0, model G, and the two models' ranks half and half.
    Registered gates (research_method §7, before the results): against its original rule, costs at least 30% lower,
    the end value from 2015-06 not below it, from 2020-10 at least 95% of it, the drawdown at most 2 points deeper;
    the blend also not below model G's on both periods. Only if dl-2.1.0 passed its gate."""
    from quant_platform.research.model_deep2 import gate

    if not gate(Path("instance") / "research" / "models", "dl-2.1.0")["passed"]:
        return []
    common = {"check": "weekly", "industry_cap": 0.3, "keep": 3, "min_hold": 0, "switching": "cost1"}
    frame = "前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股"
    return [DailyRule(name=f"深度學習第二版・前一成：{frame}", factors={"ml_deep2_top": 1.0}, **common),
            DailyRule(name=f"機器學習集成（模型 G）：{frame}", factors={"ml_gbm_ext": 1.0}, **common),
            DailyRule(name=f"深度學習第二版＋模型 G 各半：{frame}", factors={"ml_deep2_top": 0.5, "ml_gbm_ext": 0.5},
                      **common)]


def deep2_risk_batch() -> list[DailyRule]:
    """2026-10-17 (使用者：繼續分析; docs/research_dl_exits_review.md R1): the three cost-aware rules (#4913 dl-2.1.0,
    #4914 model G, #4915 the blend) ended far above 0050 but are T1 — drawdowns −56%, −42%, −45% against 0050's
    −34%. The same rules with each pick's money in proportion to 1 / its predicted drop probability (dl_risk,
    weighting="inverse_risk"). Registered gate (research_method §7, before the results): against its own rule, the
    drawdown at least 1 point shallower and the end values from 2015-06 and from 2020-10 at least 95% of it."""
    return [rule.model_copy(update={"name": rule.name + "、依預測下跌機率配置", "weighting": "inverse_risk"})
            for rule in deep2_cost_batch()]


def deep2_cluster_batch() -> list[DailyRule]:
    """2026-10-17 (使用者：繼續分析; docs/research_dl_exits_review.md R2): the three cost-aware rules (#4913–#4915), T1 on
    their drawdowns, with at most 3 in 10 of the picks from one group of stocks that moved together over the last 120
    sessions (15 groups, re-made monthly; cluster_cap 0.3, as the review set it), on top of the industry cap.
    Registered gate (research_method §7, before the results): against its own rule, the drawdown at least 3 points
    shallower and the end values from 2015-06 and from 2020-10 at least 90% of it."""
    return [rule.model_copy(update={"name": rule.name + "、同一群連動股最多 3 成", "cluster_cap": 0.3})
            for rule in deep2_cost_batch()]


def deep2_r3_batch() -> list[DailyRule]:
    """2026-10-17 (使用者：繼續分析; docs/research_dl_exits_review.md R3): the three cost-aware rules (#4913–#4915), T1
    on their drawdowns, buying no stock in the riskiest tenth of its volatility-and-momentum group by the vol-neutral
    risk model — only if that model passed its registered gate. Registered gate (research_method §7, before the
    results): at least 2 of the 3, against their own rule, the end values from 2015-06 and from 2020-10 at least 95%
    of it and the drawdown at least 2 points shallower."""
    from quant_platform.research.model_risk2 import gate

    check = gate(Path("instance") / "research" / "models")
    print(f"dl-risk-2.0.0 門檻（2016-2020 波動十分位內 AUC ≥ 0.55，被否決的 5 年中至少 4 年輸同組）：{check}", flush=True)
    if not check.get("passed"):
        return []
    return [rule.model_copy(update={"name": rule.name + "、不買同組最危險一成", "risk_veto": "r3"})
            for rule in deep2_cost_batch()]


def deep2_large_batch() -> list[DailyRule]:
    """2026-10-17 (使用者：繼續): the three cost-aware rules (#4913–#4915), T1 on drawdowns of −42% to −56%, ranking
    only the 100 largest listed stocks (large_caps, equal amounts — as 2026-10-09's large-cap rules, whose drawdowns
    were shallower and costs a third). Registered (research_method §7, before the results): judged by the pool's tiers;
    the question is whether any reaches T0 candidate (a drawdown at most 5 points deeper than 0050's)."""
    return [rule.model_copy(update={"name": rule.name.replace("前 20 名、", "市值前 100 大挑 20 名、"), "large_caps": 100})
            for rule in deep2_cost_batch()]


CORE_SHARE = 0.63          # core_satellite_batch: risk parity on 2015-06..2020-09 monthly volatility (fixed before)


def core_satellite_batch() -> list:
    """2026-10-17 (使用者：繼續): the deep rule's drawdown (#4916, −54%) is the stocks it holds, not a stock it picks;
    an account split between the T0 consensus with cost-aware switching (#4316, a T0 candidate, −36.6%) and the deep
    rule, each sleeve run on its own share of the money (research/blend.py), the shares set by risk parity on the
    development period's monthly volatility (0.63 / 0.37, fixed before the run). Registered (research_method §7):
    passes if it is a T0 candidate and ends above #4316 alone from 2015-06 and from 2020-10."""
    from quant_platform.research.blend import BlendRule, Sleeve

    core = DailyRule(name="T0 共識清單（25 個 T0 候選投票）：前 20 名、同產業最多 3 成、每週決策、看成本才換股",
                     factors={"t0_consensus": 1.0}, check="weekly", keep=3, min_hold=20, industry_cap=0.3,
                     switching="cost1")
    satellite = DailyRule(name="深度學習第二版・前一成：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股、依預測下跌機率配置",
                          factors={"ml_deep2_top": 1.0}, check="weekly", keep=3, min_hold=0, industry_cap=0.3,
                          weighting="inverse_risk", switching="cost1")
    return [BlendRule(name="組合：T0 共識清單（看成本換股）63%＋深度學習第二版（依下跌機率配置）37%",
                      sleeves=(Sleeve(rule=core, share=CORE_SHARE), Sleeve(rule=satellite, share=1 - CORE_SHARE)))]


# spread_batch: risk parity on 2015-07..2020-09 monthly volatility of each member's registered account (#4316 5.09%,
# #4916 8.58%, #4547 4.80% — the same calculation gives core_satellite_batch's 0.63/0.37), fixed before the run
SPREAD_THREE = (0.377, 0.223, 0.400)
SPREAD_TWO = (0.359, 0.641)


def spread_batch() -> list:
    """2026-10-18 (使用者：錢賺得多就可以；市場不好時不要比 0050 跌得多，多跌的備註高風險；繼續再研究): accounts whose
    sleeves fall at different times. The deep rule's worst stretch (#4916, 2021-06..2022-09, −47% at month ends while
    0050 −23%) is not the T0 consensus's (2018's second half) nor the calm scan rule's (#4547, at most 2.8 points
    behind 0050 in each 10% fall): the deep rule with the calm rule (against #4932, the deep rule with the consensus),
    and all three. Registered (research_method §7, before the results): each passes if it is a T0 候選 (high-risk or
    not), ends above #4932 (2,866 萬) from 2015-06 and from 2020-10, and its worst 10% fall of 0050 is closer to
    0050's than #4932's (5.2 points)."""
    from quant_platform.research.blend import BlendRule, Sleeve

    consensus = DailyRule(name="T0 共識清單（25 個 T0 候選投票）：前 20 名、同產業最多 3 成、每週決策、看成本才換股",
                          factors={"t0_consensus": 1.0}, check="weekly", keep=3, min_hold=20, industry_cap=0.3,
                          switching="cost1")
    deep = DailyRule(name="深度學習第二版・前一成：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股、依預測下跌機率配置",
                     factors={"ml_deep2_top": 1.0}, check="weekly", keep=3, min_hold=0, industry_cap=0.3,
                     weighting="inverse_risk", switching="cost1")
    calm = DailyRule(name="掃描：外資持股＋新高次數＋股利調升＋技術模型：前 20 名、同產業最多 3 成、依波動度配置、每週決策、月線上續抱",
                     factors={"foreign_holding": 1.0, "high_52w_count_60": 1.0, "dividend_raise": 1.0, "ml_tech_ens": 1.0},
                     check="weekly", keep=3, min_hold=0, industry_cap=0.3, weighting="inverse_vol", hold="trend")
    return [BlendRule(name="組合：深度學習第二版 36%＋跌市穩健的掃描規則 64%",
                      sleeves=(Sleeve(rule=deep, share=SPREAD_TWO[0]), Sleeve(rule=calm, share=SPREAD_TWO[1]))),
            BlendRule(name="組合：T0 共識清單 38%＋深度學習第二版 22%＋跌市穩健的掃描規則 40%",
                      sleeves=(Sleeve(rule=consensus, share=SPREAD_THREE[0]), Sleeve(rule=deep, share=SPREAD_THREE[1]),
                               Sleeve(rule=calm, share=SPREAD_THREE[2])))]


def deep2_timing_batch() -> list:
    """2026-10-18 (使用者：繼續研究有什麼更好的策略): the deep rule with the most money (#4916, 4,238 萬, T1 on a −53.7%
    drawdown) filled at the next session's closing and opening auctions, as the timing batch did for the eight strongest
    T0 candidates on 10-16 (before the deep rule existed): there a next-session fill lifted the T0 consensus from 1,812 to
    2,824 / 3,062 萬 and five of eight rules gained. Registered (research_method §7, before the results): each passes if
    it is a T0 候選 (high-risk or not) and ends above #4916 from 2015-06 and from 2020-10."""
    base = DailyRule(name="深度學習第二版・前一成：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股、依預測下跌機率配置",
                     factors={"ml_deep2_top": 1.0}, check="weekly", keep=3, min_hold=0, industry_cap=0.3,
                     weighting="inverse_risk", switching="cost1")
    return [_variant(base, "隔天收盤成交", execution="next"), _variant(base, "隔天開盤成交", execution="open")]


TRIM_RULES = (4916, 4913, 4316, 4589)    # trim_batch: the deep rules and the T0 consensus that held 48% in shipping


def trim_batch() -> list:
    """2026-10-18 (使用者：繼續研究有什麼更好的策略): on 2021-06-30 the deep rule #4916 held 48% of its account in shipping
    and 21% in steel, one stock (2609) 30% — the industry cap counts stocks when bought, and the winners grew; the T0
    consensus #4316 held 48% in shipping too. Each with trim_above 2: on a decision day a holding worth more than twice
    its target is sold back to it (the money tops up the picks below theirs). Registered (research_method §7, before
    the results): each passes if it is a T0 候選 (high-risk or not), ends at least 95% of its own rule from 2015-06 and
    from 2020-10, and its drawdown is at least 2 points shallower."""
    import json as _json

    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    rules = []
    for trial in TRIM_RULES:
        spec = _json.loads((research / "reports" / records[trial].report_file).read_text(encoding="utf-8"))["spec"]
        rules.append(_variant(DailyRule.model_validate(spec), "漲過目標 2 倍賣回", trim_above=2.0))
    return rules


def blend_roll_batch() -> list:
    """2026-10-22: the blend search with the development months up to the month's cutoff (blend_scan.rolling_batch)."""
    from quant_platform.research.blend_scan import rolling_batch

    return rolling_batch()


def blend_reach_batch() -> list:
    """2026-10-29: pairs and triples picked by how far they push the frontier out (blend_scan.reach_batch, 第十三輪)."""
    from quant_platform.research.blend_scan import reach_batch

    return reach_batch()


def blend_counted_reach_batch() -> list:
    """2026-10-30: 第十三輪 on the money counted at the cutoff, finalists that may share families (blend_scan
    .counted_reach_batch, 第十四輪)."""
    from quant_platform.research.blend_scan import counted_reach_batch

    pending = stale_results()
    if pending:                 # 2026-11-02: its first run (11/01) had a pool of 396 — the rest not rerun yet
        print(f"選手池還有 {pending} 個規則不是引擎 {ENGINE_VERSION} 的結果：重跑完才跑第十四輪", flush=True)
        return []
    return counted_reach_batch()


def stale_results(research=None) -> int:
    """The 100%-stock rules (blends too) whose latest result is not on the current engine — the ones rerun_all_batch
    reruns (stale_engine). 2026-11-04: it counted every rule, the 72 holding 0050 too, which are never run again —
    round fourteen would have waited for them forever."""
    return len(stale_engine(research))


def beta_blend_batch() -> list:
    """2026-11-19: attackers with the lowest-beta rules (blend_scan.beta_batch, 組合搜尋第十五輪)."""
    from quant_platform.research.blend_scan import beta_batch

    return beta_batch()


def bear13_blend_batch() -> list:
    """2026-10-29: 空頭防護第十二版 with equal parts in the blend's CVaR (blend_scan.bear13_batch, 第十三版)."""
    from quant_platform.research.blend_scan import bear13_batch

    return bear13_batch()


def bear_blend_batch() -> list:
    """2026-10-29: attackers with defenders, shares by the loss in 0050's falls (blend_scan.bear_batch, 空頭防護第十二版)."""
    from quant_platform.research.blend_scan import bear_batch

    return bear_batch()


def blend_size_batch() -> list:
    """2026-10-29: round eleven with each size counted and chosen apart (blend_scan.size_batch, 第十二輪)."""
    from quant_platform.research.blend_scan import size_batch

    return size_batch()


def blend_four_batch() -> list:
    """2026-10-28: round ten's search with a fourth member on the triples it keeps (blend_scan.four_batch, 第十一輪)."""
    from quant_platform.research.blend_scan import four_batch

    return four_batch()


def blend_frontier_batch() -> list:
    """2026-10-28: the blend search keeping only blends beyond the pool's frontier (blend_scan.frontier_batch, 第十輪)."""
    from quant_platform.research.blend_scan import frontier_batch

    return frontier_batch()


def blend_recent_batch() -> list:
    """2026-10-28: the blend search gated and ranked on 2020-10 onwards (blend_scan.recent_batch, 第九輪)."""
    from quant_platform.research.blend_scan import recent_batch

    return recent_batch()


def blend_guarded_batch() -> list:
    """2026-10-25: the blend search over the rules guarded by TAIEX's 200-session line (blend_scan.guarded_batch)."""
    from quant_platform.research.blend_scan import guarded_batch

    return guarded_batch()


def blend_consistent_batch() -> list:
    """2026-10-24: the blend search over the rules beating 0050 in every period up to the cutoff (blend_scan.consistent_batch)."""
    from quant_platform.research.blend_scan import consistent_batch

    return consistent_batch()


def blend_scan_batch() -> list:
    """2026-10-18: the search over two- and three-rule accounts (research/blend_scan.py), its finalists as blends."""
    from quant_platform.research.blend_scan import batch

    return batch()


def deep3_batch() -> list[DailyRule]:
    """2026-10-17 (D3): dl-3.0.0 in the frame of #4913 (cost-aware switching) and of #4916 (also money by predicted
    drop probability) — only past its registered gate against dl-2.1.0. Registered (research_method §7): each passes
    if it ends above its dl-2.1.0 twin from 2015-06 and from 2020-10."""
    from quant_platform.research.model_deep2 import gate

    check = gate(Path("instance") / "research" / "models", "dl-3.0.0")
    print(f"dl-3.0.0 門檻（2016-2020 前 20 名多賺比 dl-2.1.0 多 0.2 個百分點，且 5 年中至少 4 年較好）：{check}", flush=True)
    if not check.get("passed"):
        return []
    twins = [rule for rule in deep2_cost_batch() if rule.factors == {"ml_deep2_top": 1.0}]
    twins += [rule for rule in deep2_risk_batch() if rule.factors == {"ml_deep2_top": 1.0}]
    return [rule.model_copy(update={"name": rule.name.replace("深度學習第二版・前一成", "深度學習第三版"),
                                    "factors": {"ml_deep3": 1.0}}) for rule in twins]


def deep2_wide_batch() -> list[DailyRule]:
    """2026-10-18 (S9-W15): dl-2.2.0 in the frame of #4913 and of #4916 — only past its registered gate against
    dl-2.1.0. Registered (research_method §7): each passes if it ends above its dl-2.1.0 twin from 2015-06 and from
    2020-10."""
    from quant_platform.research.model_deep2 import gate

    check = gate(Path("instance") / "research" / "models", "dl-2.2.0")
    print(f"dl-2.2.0 門檻（2016-2020 前 20 名多賺比 dl-2.1.0 多 0.2 個百分點，且 5 年中至少 4 年較好）：{check}", flush=True)
    if not check.get("passed"):
        return []
    twins = [rule for rule in deep2_cost_batch() if rule.factors == {"ml_deep2_top": 1.0}]
    twins += [rule for rule in deep2_risk_batch() if rule.factors == {"ml_deep2_top": 1.0}]
    return [rule.model_copy(update={"name": rule.name.replace("深度學習第二版・前一成", "深度學習第二版・加上櫃訓練"),
                                    "factors": {"ml_deep2_wide": 1.0}}) for rule in twins]


def model_g_batch() -> list[DailyRule]:
    """2026-10-16: gbm-2.2.0 as a rule — only if its development years' top-20 gain is at least gbm-2.0.0's (the
    same registered gate as model F's against gbm-1.4.0)."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models", "gbm-2.2.0", "gbm-2.0.0")
    print(f"gbm-2.2.0 門檻（2016-2020 前 20 名多賺，對 gbm-2.0.0）：{check}", flush=True)
    if not check["passed"]:
        return []
    return [DailyRule(name="機器學習集成（模型 G）：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors={"ml_gbm_ext": 1.0},
                      check="weekly", industry_cap=0.3, hold="trend", min_hold=0)]


def deep2_neutral_batch() -> list[DailyRule]:
    """2026-10-20 (使用者：持續優化每一個策略): the deep rules #4916 (money by predicted drop) and #4913 with the deep
    score ranked within each volatility tenth (ml_deep2_volneutral). Registered (research_method §7, before the
    results): each passes if it is a T0 候選 (high-risk or not) and on the money-against-falls frontier — no passing
    rule both ends higher and falls less in 0050's falls."""
    common = {"check": "weekly", "keep": 3, "min_hold": 0, "industry_cap": 0.3, "switching": "cost1"}
    return [DailyRule(name="深度學習第二版・同波動組內排名：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股、依預測下跌機率配置",
                      factors={"ml_deep2_volneutral": 1.0}, weighting="inverse_risk", **common),
            DailyRule(name="深度學習第二版・同波動組內排名：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股",
                      factors={"ml_deep2_volneutral": 1.0}, **common)]


def three_families_batch() -> list[DailyRule]:
    """2026-10-20 (使用者：持續優化每一個策略; the factor correlations): the strongest score of three families that do not
    move together — the deep model (with the volatility family), the T0 consensus (price strength) and model G (the
    gradient boosting models) — a third each of the day's percentiles, in #4916's frame (cost-aware switching, money by
    predicted drop). Registered (research_method §7): passes if a T0 候選 (high-risk or not) on the money-against-falls
    frontier."""
    return [DailyRule(name="三家合併（深度學習＋T0 共識＋模型 G 各三分之一）：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股、依預測下跌機率配置",
                      factors={"ml_deep2_top": 1.0, "t0_consensus": 1.0, "ml_gbm_ext": 1.0}, check="weekly", keep=3,
                      min_hold=0, industry_cap=0.3, weighting="inverse_risk", switching="cost1")]


def cost_all_batch() -> list[DailyRule]:
    """2026-10-20 (使用者：持續優化每一個策略): cost-aware switching (switching cost1: a leaving holding is replaced only
    when the replacement's expected excess beats it by a round trip) on every passing single rule (T0 / T0 候選, high-risk
    or not; newest engine; no 0050) that does not switch that way yet — it turned the deep rule from T2 into the most
    money and the consensus up by a third, but made the next-day consensus worse. Registered (research_method §7): each
    judged by the pool's tiers; and over all of them, if the median end value rises and the median drawdown is not 2
    points deeper, new rules switch that way by default."""
    import json as _json

    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    latest = newest(TrialRegistry(research / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent"
                    and str((record.metrics or {}).get("engine", "")) == ENGINE_VERSION)
    rules = []
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        if tier(record.metrics or {})[0] not in PASSING_TIERS:
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            base = DailyRule.model_validate(spec)
        except (OSError, ValueError, KeyError):
            continue                                  # a blend
        if uses_0050(spec) or base.free or base.switching != "none" or base.universe != "twse":
            continue
        rules.append(_variant(base, "看成本才換股", switching="cost1"))
    return rules


def deep2_top10_batch() -> list[DailyRule]:
    """2026-10-20 (使用者：持續優化每一個策略; diagnosis, research_method §7): dl-2.1.0's top 10 beat its top 20 and 30
    in both periods (+2.24% / +1.67% / +1.44% over 20 sessions before 2020-10, +3.51% / +3.12% / +2.53% after) and in
    every spread of the day's scores — an RL choosing concentration would learn only "the top 10". #4941 (the deep rule
    trimmed at twice its target) holding 10. Registered: passes if a T0 候選 (high-risk or not) ending above #4941."""
    return [DailyRule(name="深度學習第二版・前一成：前 10 名、同產業最多 3 成、每週決策、前 30 名內續抱、看成本才換股、依預測下跌機率配置、漲過目標 2 倍賣回",
                      factors={"ml_deep2_top": 1.0}, top=10, check="weekly", keep=3, min_hold=0, industry_cap=0.3,
                      weighting="inverse_risk", switching="cost1", trim_above=2.0)]


def deep24_batch() -> list[DailyRule]:
    """2026-10-20: dl-2.4.0 (the top tenth of the volatility-adjusted excess) in #4916's and #4913's frames — only past
    its registered gate (dl-2.1.0's: the development years' top-20 gain at least model G's). Each passes if it is a T0
    候選 (high-risk or not) on the money-against-falls frontier (research_method §7)."""
    from quant_platform.research.model_deep2 import gate

    check = gate(Path("instance") / "research" / "models", "dl-2.4.0")
    print(f"dl-2.4.0 門檻（2016-2020 前 20 名多賺，對 gbm-2.2.0）：{check}", flush=True)
    if not check.get("passed"):
        return []
    common = {"check": "weekly", "keep": 3, "min_hold": 0, "industry_cap": 0.3, "switching": "cost1"}
    return [DailyRule(name="深度學習第二版・波動調整前一成：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股、依預測下跌機率配置",
                      factors={"ml_deep2_riskadj": 1.0}, weighting="inverse_risk", **common),
            DailyRule(name="深度學習第二版・波動調整前一成：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股",
                      factors={"ml_deep2_riskadj": 1.0}, **common)]


META_RULES = (4941, 4913)


WINNER_RULES = (4941, 4589, 4594, 4415)
WINNER_HOLD = 0.5


def winner_batch() -> list[DailyRule]:
    """2026-10-20 (使用者：前向都是賠錢；持續優化每一個策略): the frontier's single rules each with winner_hold 0.5 — a
    holding leaving the keep zone runs on while it is up 50% since bought and above its 20-session average. Registered
    (research_method §7): each passes if it is a T0 候選 (high-risk or not) ending above its own rule from 2015-06 and
    from 2020-10 with a drawdown at most 2 points deeper."""
    import json as _json

    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    rules = []
    for trial in WINNER_RULES:
        spec = _json.loads((research / "reports" / records[trial].report_file).read_text(encoding="utf-8"))["spec"]
        rules.append(_variant(DailyRule.model_validate(spec), "漲 50% 以上且在月線上的贏家續抱", winner_hold=WINNER_HOLD))
    return rules


def meta1_batch() -> list[DailyRule]:
    """2026-10-20 (使用者：前向都是賠錢；持續優化每一個策略): the meta-label veto (research/meta_label.py) on the deep rules
    #4941 and #4913 — only past the model's registered gate. Each passes if it is a T0 候選 (high-risk or not) and on
    the money-against-falls frontier, or ends at least 95% of its own rule with a drawdown 2 points shallower
    (research_method §7)."""
    import json as _json

    from quant_platform.research.meta_label import gate as meta_gate
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    check = meta_gate(research / "models")
    print(f"meta-1.0.0 門檻（2016-2020 被否決的比留下的少賺、留下的勝率較高）：{check}", flush=True)
    if not check.get("passed"):
        return []
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    rules = []
    for trial in META_RULES:
        spec = _json.loads((research / "reports" / records[trial].report_file).read_text(encoding="utf-8"))["spec"]
        rules.append(_variant(DailyRule.model_validate(spec), "後設標籤預測輸 0050 的不買", risk_veto="meta1"))
    return rules


HOLDING_STYLES = (("固定持有 20 天", {"hold": "days", "min_hold": 20}),
                  ("月線上續抱", {"hold": "trend", "min_hold": 0}),
                  ("不設最短持有", {"hold": "days", "min_hold": 0}))
HOLDING_TOP = 30
HOLDER_EXCLUDES = {"h1": "retail_down_4w", "h2": "holders_down_4w", "m1": "margin_safe"}
# 2026-10-22 (否決第三版): "hm" = the holders' and the margin veto together (a stock in either fifth is not bought)
VETO_FACTORS = {**{key: (value,) for key, value in HOLDER_EXCLUDES.items()}, "hm": ("holders_down_4w", "margin_safe"),
                # 否決第五版: the fifth furthest below the 200-session average; the fifth whose earnings fell the most
                "t1": ("trend_200",), "e1": ("eps_growth",),
                # 否決第六版: holders and earnings together; the most borrowed-and-sold; the dearest to borrow
                "he": ("holders_down_4w", "eps_growth"), "s1": ("low_sbl_short",), "l1": ("low_lending_fee_60",),
                # 2026-10-29 (技術分析機器人第六版): the fifth the price-and-volume robot (dl-2.5.1) ranks lowest
                "x1": ("ml_tech_deep_r",),
                # 2026-11-20: the fifth that moves most with the market (low_beta_250 is stored negated)
                "b1": ("low_beta_250",),
                # 2026-11-20: the fifth with the least operating cash flow for its assets (cash_profit's strength sits
                # in its bottom fifth: 5.5% a year between the fifths since 2020-10, the top fifth +0.6%)
                "c1": ("cash_profit",)}
HOLDER_VETO_SHARE = 0.2
# 2026-11-25 (docs/research/results.md「SMC 第二版」, written before the run): vetoes by a signal in force, not by a
# fifth — "k1" no new buy within 10 sessions of a sweep of a swing low (the first version measured it reversed in both
# periods), "k2" none while the daily structure is bearish (SMC trades along the structure)
SIGNAL_VETOES = {"k1": "smc_sweep_low_10", "k2": "smc_bearish", "k2x": "smc_bearish"}
# 2026-11-27 (使用者：別人用 SMC 就用得不錯; docs/research/results.md「SMC 第四版：當時機用」, written before the run):
# "k2x" = SMC as the timing of the rule's own picks — no new buy while the daily structure is bearish ("k2") and a
# holding sold the session its structure is (the rule picks the stock, SMC says when to be in it)
SIGNAL_EXITS = ("k2x",)

# 2026-10-21 (使用者付了 FinMind Sponsor：請繼續研究; research_method §7「FinMind 付費資料的因子與策略」, written before the
# strength results): the new data's factors that the strength analysis calls strong (or reversed: bet the other way),
# each alone, with each of the NEW_DATA_PARTNERS strongest earlier factors, with the deep model and with the two
# strongest partners together — and the partners alone in the same frame to compare with — every one weekly, the top 20,
# a 30% industry cap, in the three holding styles. A factor known only from 2021 is strong on the 2020-10 and 2024 columns
# alone (its rules go on the short track, short_track).
NEW_DATA_FACTORS = ("big_holder_pct", "big_holder_up_4w", "holders_down_4w", "retail_down_4w", "margin_safe",
                    "margin_in_profit", "low_pledge_loan_20", "block_premium_20", "block_volume_20", "broker_concentration_5")
NEW_DATA_SHORT = ("broker_concentration_5",)
NEW_DATA_PARTNERS = 6


def new_data_signs(report: dict) -> tuple[dict[str, float], list[str]]:
    """From a strength report: the new factors to use with their sign (+1 strong, -1 reversed) and the strongest earlier
    factors (verdict 強, by the 2015-06～2020-10 t)."""
    from quant_platform.research.factors import EDGE

    factors = report.get("factors") or {}
    signs: dict[str, float] = {}
    for name in NEW_DATA_FACTORS:
        item = factors.get(name) or {}
        if name in NEW_DATA_SHORT:
            tops = [((item.get("periods") or {}).get(key) or {}).get("top_excess_year") for key in ("regime", "since_2024")]
            if all(value is not None and value >= EDGE for value in tops):
                signs[name] = 1.0
            elif all(value is not None and value <= -EDGE for value in tops):
                signs[name] = -1.0
        elif item.get("verdict") == "強":
            signs[name] = 1.0
        elif item.get("verdict") == "反向":
            signs[name] = -1.0
    # 2026-10-22: the maintenance ratio is the price over the margin cost (stock value / a loan of 60% of the cost):
    # margin_in_profit ranks the stocks as margin_safe does (the same strength to four digits) — one of them only
    if "margin_safe" in signs:
        signs.pop("margin_in_profit", None)
    from quant_platform.research.categories import FAMILY_FACTORS
    from quant_platform.research.model import MONTHLY_REVENUE

    # 2026-10-21, before the run: the six were three monthly-revenue factors — the owner's rule (月營收是落後指標，不以它
    # 為中心) and genuinely different partners: no monthly revenue, at most one a family
    family = {name: key for key, names in FAMILY_FACTORS.items() for name in names}
    earlier = [(name, ((item.get("periods") or {}).get("before_regime") or {}).get("t") or 0)
               for name, item in factors.items() if name not in NEW_DATA_FACTORS and name not in MONTHLY_REVENUE
               and item.get("verdict") == "強"]
    partners, families = [], set()
    for name, _t in sorted(earlier, key=lambda pair: -pair[1]):
        if family.get(name, name) in families:
            continue
        families.add(family.get(name, name))
        partners.append(name)
        if len(partners) >= NEW_DATA_PARTNERS:
            break
    return signs, partners


# 2026-11-22 (使用者：SMC加到策略研究裡; docs/research/results.md「SMC（Smart Money Concepts）」, written before the run):
# every SMC factor alone and with the higher-timeframe trend SMC trades along (above the 200-session average), decided
# every day (the method is a daily one), the top 20, a 30% industry cap, in the three holding styles. A stock without
# a signal in force has no value and is not ranked, so eligibility is "entry": the signal decides the buys only, and
# the holding style decides the exit (20 sessions, above the 20-session average, or as soon as the signal lapses) —
# with the default a holding would be sold the day its signal lapsed in all three styles
SMC_WORDS = {"smc_break_up_20": "結構向上突破", "smc_choch_up_20": "結構由空翻多", "smc_ob_retest_10": "回測訂單塊",
             "smc_fvg_retest_10": "回測缺口 FVG", "smc_sweep_low_10": "掃低回收", "smc_discount": "多方結構折價區",
             "smc_setup_10": "完整進場"}


def smc_batch() -> list[DailyRule]:
    output = []
    for factor, words in SMC_WORDS.items():
        for told, factors in ((words, {factor: 1.0}), (f"{words}＋站上 200 日線", {factor: 1.0, "trend_200": 1.0})):
            for label, style in HOLDING_STYLES:
                output.append(DailyRule(name=f"SMC：{told}：前 20 名、同產業最多 3 成、每天決策｜持有：{label}",
                                        factors=factors, industry_cap=0.3, eligibility="entry", **style))
    return output


# 2026-11-25 (使用者：做第二版; docs/research/results.md「SMC 第二版」, written before the run). The first version's 42
# rules were all T3: an edge of 3 points a year over the average stock, 45 to 300 orders a month.
SMC2_STYLES = HOLDING_STYLES[:2]               # not "sold the day the signal lapses": worst in 13 of 14 frames
SMC2_WEEKLY = ("smc_w_break_up_8", "smc_break_up_w", "smc_fvg_retest_w")
SMC2_VETO_EVENTS = {"k1": "smc_sweep_low_10", "k2": "smc_bearish"}
SMC2_WORDS = {"smc_w_break_up_8": "週線結構向上突破", "smc_break_up_w": "結構向上突破且週線多方",
              "smc_fvg_retest_w": "回測缺口 FVG 且週線多方"}


def smc_event_verdicts(folder: str | Path | None = None) -> dict[str, str]:
    """Each event factor's verdict from the newest event study that has it (``factors --events``): 強 = the stocks
    with the event beat every eligible stock by ``factors.EDGE`` a year or more over the next 20 sessions in both
    2015-06～2020-10 and 2020-10 on; 反向 = behind by as much in both; 弱 otherwise."""
    from quant_platform.research.factors import EDGE, HORIZON

    folder = Path(folder) if folder else Path("instance") / "research" / "factors"
    verdicts: dict[str, str] = {}
    for path in sorted(folder.glob("events-*.json")):          # the newest last: it overrides
        try:
            report = _json_load(path)
        except (OSError, ValueError):
            continue
        for name, item in (report.get("factors") or {}).items():
            periods = item.get("periods") or {}
            years = [(periods.get(key) or {}).get("excess_20") for key in ("before_regime", "regime")]
            if any(value is None for value in years):
                continue
            years = [value * 252 / HORIZON for value in years]
            verdicts[name] = "強" if min(years) >= EDGE else "反向" if max(years) <= -EDGE else "弱"
    return verdicts


def smc2_batch() -> list[DailyRule]:
    """(c) the first version's frames decided once a week instead of every day, in the two holding styles that keep
    a pick at least as long as the signal; (d) the weekly-structure factors the event study calls 強, the same way."""
    verdicts = smc_event_verdicts()
    strong = [name for name in SMC2_WEEKLY if verdicts.get(name) == "強"]
    print(f"SMC 第二版：週線因子的事件研究 { {name: verdicts.get(name, '還沒量') for name in SMC2_WEEKLY} }，做規則的 {strong}",
          flush=True)
    output = []
    for factor, words in [*SMC_WORDS.items(), *((name, SMC2_WORDS[name]) for name in strong)]:
        for told, factors in ((words, {factor: 1.0}), (f"{words}＋站上 200 日線", {factor: 1.0, "trend_200": 1.0})):
            for label, style in SMC2_STYLES:
                output.append(DailyRule(name=f"SMC：{told}：前 20 名、同產業最多 3 成、每週決策｜持有：{label}",
                                        factors=factors, check="weekly", industry_cap=0.3, eligibility="entry", **style))
    return output


def smc_veto_batch() -> list[DailyRule]:
    """(b) the 44 BETA_GUARD rules with no new buy of a stock an SMC signal marks — only the signals whose event study
    says 反向 (the evidence comes before the veto)."""
    verdicts = smc_event_verdicts()
    wanted = [code for code, factor in SMC2_VETO_EVENTS.items() if verdicts.get(factor) == "反向"]
    print(f"SMC 否決：事件研究 { {factor: verdicts.get(factor, '還沒量') for factor in SMC2_VETO_EVENTS.values()} }，做的否決 {wanted}",
          flush=True)
    return _veto_rules([(trial, code) for code in wanted for group in BETA_GUARD.values() for trial in group])


def smc_veto_deep_batch() -> list[DailyRule]:
    """2026-11-25 (docs/research/results.md「SMC 第二版」第二步, written before the run): "k2" failed on the 44 (14 good)
    but 5 of its 8 deep-learning rules were better — a group seen afterwards, so tried on the 24 deep-learning rules
    it never touched (CASH_VETO_DEEP: the family's 24 richest outside BETA_GUARD's 8)."""
    return _veto_rules([(trial, "k2") for trial in CASH_VETO_DEEP])


# 2026-11-26 (使用者：繼續; docs/research/results.md「SMC 第三版：結構轉空才賣」, written before the run). The second
# version found why the turnover would not fall: a pick's signal lapses in 10 to 20 sessions, so every holding was
# replaced whatever the deciding frequency — the exit has to change. SMC's own exit: hold "structure".
SMC3_HOLD = "結構轉空才賣"
SMC3_CHECKS = (("daily", "每天決策"), ("weekly", "每週決策"))


def smc3_batch() -> list[DailyRule]:
    """(e) SMC's own rules with SMC's own exit: the first version's seven factors and the weekly factors the event
    study calls 強, alone and above the 200-session average, decided daily and weekly — bought on the signal, kept while
    the daily structure is bullish, sold the session it is not."""
    verdicts = smc_event_verdicts()
    strong = [name for name in SMC2_WEEKLY if verdicts.get(name) == "強"]
    print(f"SMC 第三版：做規則的週線因子 {strong}", flush=True)
    output = []
    for factor, words in [*SMC_WORDS.items(), *((name, SMC2_WORDS[name]) for name in strong)]:
        for told, factors in ((words, {factor: 1.0}), (f"{words}＋站上 200 日線", {factor: 1.0, "trend_200": 1.0})):
            for check, said in SMC3_CHECKS:
                output.append(DailyRule(name=f"SMC：{told}：前 20 名、同產業最多 3 成、{said}｜持有：{SMC3_HOLD}",
                                        factors=factors, check=check, industry_cap=0.3, eligibility="entry",
                                        hold="structure"))
    return output


def smc_exit_batch() -> list[DailyRule]:
    """(f) the 44 BETA_GUARD rules holding by the structure instead of their own style — everything else as it is."""
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    timing = {"same": "當天盤後成交", "next": "隔天收盤成交", "open": "隔天開盤成交", "split": "開盤賣、收盤買"}
    output = []
    for trial in (trial for group in BETA_GUARD.values() for trial in group):
        base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
        stem = _stem(records[trial].spec_name).split("：")[0]
        tail = (f"（#{trial} 的設定、前 {base.top} 名、{timing.get(base.canonical().get('execution', 'same'))}）"
                f"｜持有：{SMC3_HOLD}")
        if len(stem) + len(tail) > 80:
            stem = stem[:max(4, 79 - len(tail))] + "…"
        output.append(DailyRule.model_validate({**base.model_dump(), "name": stem + tail, "hold": "structure",
                                                "min_hold": 0}))
    return output


# 2026-11-27 (使用者：別人用 SMC 就用得不錯; docs/research/results.md「SMC 第四版：當時機用」, written before the run). The
# people who trade by SMC watch a few liquid names and time them; the three versions ranked every eligible stock.
SMC4_CAPS = (50, 150)
SMC4_TOP = 10


def smc4_batch() -> list[DailyRule]:
    """(h) the watchlist: SMC's entries among the largest stocks only, a few held, SMC's own exit."""
    verdicts = smc_event_verdicts()
    strong = [name for name in SMC2_WEEKLY if verdicts.get(name) == "強"]
    print(f"SMC 第四版：做規則的週線因子 {strong}", flush=True)
    return [DailyRule(name=f"SMC：{words}：市值前 {caps} 大裡前 {SMC4_TOP} 名、同產業最多 3 成、每天決策｜持有：{SMC3_HOLD}",
                      factors={factor: 1.0}, top=SMC4_TOP, large_caps=caps, industry_cap=0.3, eligibility="entry",
                      hold="structure")
            for factor, words in [*SMC_WORDS.items(), *((name, SMC2_WORDS[name]) for name in strong)]
            for caps in SMC4_CAPS]


def smc_timing_batch() -> list[DailyRule]:
    """(i) SMC as the timing of the rules' own picks ("k2x"): the 44 BETA_GUARD rules and the 24 deep-learning rules
    the veto "k2" was adopted on — everything else as it is."""
    return _veto_rules([(trial, "k2x") for group in BETA_GUARD.values() for trial in group]
                       + [(trial, "k2x") for trial in CASH_VETO_DEEP])


def smc_market_batch() -> list:
    """2026-11-27 (使用者：繼續; docs/research/results.md「SMC 第五版：加權指數自己的結構當大盤開關」, written before the
    run): the 44 BETA_GUARD rules with no stocks, or half, while TAIEX's own daily structure is bearish."""
    return _guarded(tuple(trial for group in BETA_GUARD.values() for trial in group),
                    [BEAR_GUARDS["taiex_smc"], BEAR_GUARDS["smc_half"]])


def new_data_batch() -> list[DailyRule]:
    from quant_platform.research.scan import SHORT

    folder = Path("instance") / "research" / "factors"
    reports = sorted(folder.glob("strength-*-recent.json"))
    if not reports:
        return []
    signs, partners = new_data_signs(_json_load(reports[-1]))
    print(f"強的新因子：{signs}；搭配的舊因子：{partners}", flush=True)
    sets: list[dict[str, float]] = [{partner: 1.0} for partner in partners] if signs else []
    for name, sign in signs.items():
        sets.append({name: sign})
        sets += [{name: sign, partner: 1.0} for partner in partners]
        sets.append({name: sign, "ml_deep2_top": 1.0})
        if len(partners) >= 2:
            sets.append({name: sign, partners[0]: 1.0, partners[1]: 1.0})
    output = []
    for factors in sets:
        words = "＋".join(("反向" if weight < 0 else "") + SHORT.get(name, FACTOR_LABELS.get(name, name).split("（")[0])
                         for name, weight in factors.items())
        for label, style in HOLDING_STYLES:
            name = f"新資料：{words}：前 20 名、同產業最多 3 成、每週決策"
            output.append(DailyRule(name=f"{name[: 79 - len(label) - 4]}｜持有：{label}", factors=factors, check="weekly",
                                    industry_cap=0.3, **style))
    return output


# 2026-10-22 (第二版; research_method §7「集保因子第二版」, written before the run): the first version put the holder
# factors in a plain frame — only the deep model with fewer holders passed (#6396: more money and a drawdown 10 points
# shallower than the deep model alone). Now each of the strongest deep rules' own frames (cost-aware switching, money
# by predicted drop, its fill time and holding) with fewer holders, or with the small holders leaving, added to its
# ranking at the same weight.
HOLDER_FRAME_RULES = (6090, 5983, 6093, 4941)
HOLDER_WORDS = (("holders_down_4w", "股東人數減少"), ("retail_down_4w", "散戶減少"))


def holders2_batch() -> list[DailyRule]:
    from quant_platform.research.holding import style_of
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    timing = {"same": "當天盤後", "next": "隔天收盤", "open": "隔天開盤"}
    output = []
    for trial in HOLDER_FRAME_RULES:
        base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
        spec = base.canonical()
        for factor, word in HOLDER_WORDS:
            # the frame named by its trial (the rule page shows every setting), the fill time and the holding style
            name = (f"深度學習前一成＋{word}（#{trial} 的設定、前 {base.top} 名、{timing.get(spec.get('execution', 'same'))}成交）"
                    f"｜持有：{style_of(spec) or '固定持有 20 天'}")
            output.append(DailyRule.model_validate({**base.model_dump(), "name": name,
                                                    "factors": {**base.factors, factor: 1.0}}))
    return output


# 2026-10-22 (第三版; research_method §7「集保因子第三版」, written before the run): the second version added the holder
# factors to the deep rules' ranking and cost them 60-80% of the money (a weak signal pushed the deep model's best
# picks out). Literature uses a weak signal as a filter: the deep ranking as it is, no new buys of the fifth whose
# small holders' share (h1) or holders' count (h2) rose the most in 4 weeks.
# 2026-10-22 (research_method §7「否決第二版」, written before the run): the third big scan found the new signals
# diluted inside equal-weight sets, while as a veto (holders3) they came close — so the new margin information as a
# veto ("m1": no new buys of the fifth nearest a margin call) on the ten single passing rules with the most money that
# have no veto, and the holders' veto ("h2") on the three of them without an h2 version yet
VETO2_RULES = (6490, 6090, 5983, 6491, 6492, 6091, 6509, 6501, 6093, 4941)
VETO2_H2 = (6492, 6509, 6501)
VETO_WORDS = {"h1": "不買散戶大增的五分之一", "h2": "不買股東大增的五分之一", "m1": "不買融資快斷頭的五分之一",
              "hm": "不買股東大增或融資快斷頭的五分之一", "t1": "不買離年線最遠的五分之一",
              "e1": "不買獲利衰退最多的五分之一", "he": "不買股東大增或獲利衰退最多的五分之一",
              "s1": "不買借券賣出最多的五分之一", "l1": "不買借券費率最高的五分之一",
              "x1": "不買技術機器人最不看好的五分之一", "b1": "不買連動最高的五分之一",
              "c1": "不買現金獲利最差的五分之一",
              "k1": "不買 10 天內掃低回收的（SMC）", "k2": "不買日線結構是空方的（SMC）",
              "k2x": "日線結構空方不買、持股轉空就賣（SMC）",
              "q1": "不買成交值前 150 大", "q1b": "大盤跌破 200 日均線時不買成交值前 150 大",
              "q2": "只買成交值前 150 大"}
# 2026-10-22 (research_method §7「否決第三版」, written before the run; the lists frozen at 14:4x from the passing single
# rules ranking the top 20 without a veto, by end value): the holders' veto on the 120 richest, both vetoes together on
# the 20 richest and on the three top-10 rules the margin veto moved onto the frontier
VETO3_H2 = (6491, 6492, 6509, 6501, 6093, 4941, 5050, 6493, 6504, 6510, 5085, 6485, 6600, 5122, 6516, 6505, 6503, 6512,
            6506, 6514, 4589, 6133, 5106, 6540, 5100, 6523, 6519, 6507, 6107, 6120, 5102, 6104, 5254, 6132, 6524, 6542,
            5128, 6117, 4587, 6513, 6532, 6105, 4944, 6100, 6115, 5117, 6145, 6110, 5110, 6142, 6099, 6521, 6488, 5230,
            6518, 6527, 6515, 6489, 5112, 5231, 6108, 6534, 6118, 4317, 6538, 6109, 4918, 6511, 5253, 6544, 5151, 6103,
            5121, 5152, 6522, 6562, 6508, 6520, 6130, 6114, 6529, 6526, 6119, 6131, 5051, 5095, 6116, 6112, 5148, 6550,
            5127, 5113, 6528, 6106, 4915, 6124, 5105, 6533, 6543, 6098, 6531, 5097, 5098, 6575, 6535, 5039, 6164, 6123,
            4943, 4924, 6494, 5108, 6135, 6196, 6551, 5023, 6136, 6578, 5078, 6143)
VETO3_HM = VETO3_H2[:20] + (6490, 6090, 5983)
# 2026-10-22 15:2x (research_method §7「否決第三版」的下一版, written before the run): the holders' veto on the other
# passing deep-learning rules ranking the top 20 without a veto (registered before veto3) — the family it helped
VETO4_H2 = (5107, 6125, 6111, 5123, 6197, 5042, 6554, 6440, 6530, 6177, 6219, 4990, 4919, 6176, 6152, 6396, 5038, 6541,
            6218, 6155, 4933, 5124, 6165, 5137, 6395, 6138, 6137, 6631, 6426)


# 2026-10-22 16:0x (research_method §7「否決第五版」, written before the run): two other families' worst fifths — the
# price furthest below its 200-session average, the earnings falling most — as vetoes on the 20 richest deep-learning
# top-20 rules (where the holders' veto worked)
VETO5_RULES = (6491, 6492, 6509, 6501, 6093, 4941, 5050, 6493, 5085, 6485, 6600, 6506, 6514, 6133, 6523, 6519, 6120,
               5254, 6132, 6117)


# 2026-10-22 18:3x (research_method §7「否決第六版」, written before the run): the holders' and the earnings veto together
# on the eight settings the earnings veto passed on; two lending signals' worst fifths on the 20 richest deep rules
VETO6_HE = (6491, 6509, 6600, 6514, 6133, 6523, 6132, 6117)


# 2026-11-18 (docs/research/results.md「防護：不買散戶大增的五分之一加到模型類的規則」, written before the run): in the
# fall of 9/1-11/18 the 21 pairs with this veto were each ahead of the same rule without it (+9.3 points, the middle
# one). On the richest rules since 2020-10 of four kinds that carry no veto of their own (on both monthly lists,
# doubles by money dropped; picked 11/18 by build/pick_h1.py): 12 trees, 12 deep, 6 robots, 6 consensus
GUARD_H1 = (31735, 33163, 30994, 30812, 31461, 31959, 29892, 33011, 30923, 32673, 30826, 30017,
            35450, 31328, 34949, 35099, 30906, 34835, 31336, 34238, 31147, 34400, 31557, 30909,
            29762, 30197, 29750, 30766, 30700, 29701,
            30714, 30717, 30012, 30941, 29889, 29937)


# 2026-11-20 (docs/research/results.md「不買連動最高的、依連動配置」, written before the run): singles passing on both
# monthly lists, no exclusion of their own, the richest 8 of each kind since 2020-10 (the technical robot has 4;
# picked 11/20 by build/pick_beta.py)
BETA_GUARD = {"深度學習": (35450, 31328, 34949, 35099, 34835, 31336, 34238, 31147),
              "機器學習": (31735, 33163, 30994, 30812, 31461, 31959, 29892, 33011),
              "多因子": (25391, 30849, 26342, 26164, 30897, 24829, 25631, 23749),
              "T0 共識清單": (30714, 30717, 30012, 30941, 29889, 29937, 30961, 30984),
              "RL 機器人": (29762, 30197, 29750, 30766, 30700, 29701, 35498, 29938),
              "技術分析機器人": (35449, 35454, 35453, 35388)}


def rank_weight_batch() -> list[DailyRule]:
    """2026-11-20 (docs/research/results.md「依分數高低配錢」, written before the run): the same 44 BETA_GUARD rules with
    their picks weighted by their place in the day's ranking (weighting "rank")."""
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    output = []
    for trial in (trial for group in BETA_GUARD.values() for trial in group):
        base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
        output.append(_variant(base, f"依分數高低配錢（#{trial} 的設定）", weighting="rank"))
    return output


FOCUS_TOP = 5            # one number fixed before the run; the fewest held before was 10
FOCUS_CAP = 0.4          # at most 2 of the 5 from one industry (0.3 would leave 1: five industries, not a focus)


def focus_batch() -> list[DailyRule]:
    """2026-12-04 (使用者：為什麼別人實際用經驗去做操作都有不錯的表現；docs/research/results.md「只抱 5 檔、抱久一點」, written
    before the run): the 44 BETA_GUARD rules each (a) holding FOCUS_TOP picks, and (b) holding them, deciding once a
    month and keeping a holding out of the keep zone while it is above its 20-session average. The 44 rules themselves
    come first: RECENT_END moved to 2026-10-31 the day this was written, and a twin is judged against its own rule over
    the same days. Twins that are the same rule (two of the 44 differing only in what a twin sets) run once."""
    seen, output = set(), []
    for _, base, twins in focus_pairs():
        for rule in (base, *twins):
            if rule.rule_hash not in seen:
                seen.add(rule.rule_hash)
                output.append(rule)
    return output


def focus_pairs() -> list[tuple[int, DailyRule, list[DailyRule]]]:
    """(the trial, its rule, its two twins) for each of the 44 BETA_GUARD rules."""
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    output = []
    for trial in (trial for group in BETA_GUARD.values() for trial in group):
        base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
        output.append((trial, base, focus_twins(base, trial)))
    return output


def focus_twins(base: DailyRule, trial: int) -> list[DailyRule]:
    """``base`` holding FOCUS_TOP picks, and that deciding monthly and holding above the 20-session average."""
    few = {"top": FOCUS_TOP, "industry_cap": FOCUS_CAP if base.industry_cap else 0.0}
    return [_variant(base, f"只抱 {FOCUS_TOP} 檔（#{trial} 的設定）", **few),
            _variant(base, f"只抱 {FOCUS_TOP} 檔、每月決定、月線上續抱（#{trial} 的設定）", **few, check="monthly",
                     hold="trend")]


FOCUS_HOLD = 120         # sessions: where the top 20's edge ends (results.md「訊號能看多遠」); one number, not swept


def focus_long_twins(base: DailyRule, trial: int) -> list[DailyRule]:
    """2026-12-04 (docs/research/results.md「更正：focus (b) 其實沒有抱久」, written before the run): ``base`` deciding once a
    month and holding at least FOCUS_HOLD sessions, with its own number of picks and with FOCUS_TOP. focus's (b) twin
    (monthly, kept above the 20-session average) kept a stock 3 sessions and a third of the account in cash."""
    long = {"check": "monthly", "hold": "days", "min_hold": FOCUS_HOLD}
    few = {"top": FOCUS_TOP, "industry_cap": FOCUS_CAP if base.industry_cap else 0.0}
    return [_variant(base, f"每月決定、至少抱 {FOCUS_HOLD} 天（#{trial} 的設定）", **long),
            _variant(base, f"只抱 {FOCUS_TOP} 檔、每月決定、至少抱 {FOCUS_HOLD} 天（#{trial} 的設定）", **long, **few)]


def focus_long_pairs() -> list[tuple[int, DailyRule, list[DailyRule]]]:
    return [(trial, base, focus_long_twins(base, trial)) for trial, base, _ in focus_pairs()]


def focus_long_batch() -> list[DailyRule]:
    """The long twins of the 44 BETA_GUARD rules, each rule once (focus ran the 44 themselves to 2026-10-31)."""
    seen, output = set(), []
    for _, _base, twins in focus_long_pairs():
        for rule in twins:
            if rule.rule_hash not in seen:
                seen.add(rule.rule_hash)
                output.append(rule)
    return output


def cash_veto_batch() -> list[DailyRule]:
    """2026-11-20 (docs/research/results.md「不買現金獲利最差的五分之一」, written before the run): the 44 BETA_GUARD
    rules with no new buy in the fifth with the least operating cash flow for their assets (exclude "c1")."""
    return _veto_rules([(trial, "c1") for group in BETA_GUARD.values() for trial in group])


# 2026-11-21 (docs/research/results.md「不買現金獲利最差的五分之一」第二步, written before the run): cashveto failed
# (13 of 44) but 6 of its 8 deep-learning rules were better — a group seen afterwards, so tried on deep-learning rules
# it never touched: build/pick_beta.py's criteria, the family's 24 richest since 2020-10 outside BETA_GUARD's 8
# (build/pick_dlveto.py)
CASH_VETO_DEEP = (34084, 34400, 31557, 35103, 34747, 35084, 35082, 34409, 29714, 34438, 32864, 37125,
                  32870, 34435, 30241, 36516, 35263, 31236, 35278, 35147, 35054, 34735, 36860, 36997)


def cash_veto_deep_batch() -> list[DailyRule]:
    return _veto_rules([(trial, "c1") for trial in CASH_VETO_DEEP])


CASH_VETO_LISTS = ("2026-08-31", "2026-09-30")       # the two months' lists cashveto2's rules were picked from


def cash_veto_rest_trials(research: str | Path | None = None) -> list[int]:
    """2026-11-22 (docs/research/results.md「不買現金獲利最差的五分之一」第三步, written before the run): the deep-learning
    single rules passing both of CASH_VETO_LISTS that the veto was never put on — cashveto2's criteria (no exclusion
    of their own, no beta factor, no market filter, not free), less BETA_GUARD's 8 and CASH_VETO_DEEP's 24. The two
    lists are closed months: the same rules whenever it is asked."""
    from quant_platform.research.categories import classify
    from quant_platform.research.registry import TrialRegistry

    research = Path(research) if research else Path("instance") / "research"
    lists = []
    for name in CASH_VETO_LISTS:
        path = research / "rolling" / f"{name}.json"
        if not path.is_file():
            return []
        lists.append({row["rule_hash"]: row for row in _json_load(path)["graded"]})
    records = {}
    for record in TrialRegistry(research / "trials.jsonl").records():
        if record.kind == "candidate" and record.period == "recent":
            records[record.spec_hash] = record
    done = set(BETA_GUARD["深度學習"]) | set(CASH_VETO_DEEP)
    found = []
    for key, row in lists[1].items():
        spec = row.get("spec") or {}
        if not row.get("passed") or not lists[0].get(key, {}).get("passed") or spec.get("kind") == "blend" or key not in records:
            continue
        if spec.get("exclude", "none") != "none" or spec.get("market_filter", "none") != "none" or spec.get("free"):
            continue
        if any(name in ("low_beta_250", "low_down_beta_250") for name in spec.get("factors") or {}):
            continue
        record = records[key]
        if record.trial_id in done or classify(spec)["family"] != "深度學習":
            continue
        if (research / "reports" / record.report_file).is_file():
            found.append(record.trial_id)
    return sorted(found)


def smc_veto_rest_batch() -> list[DailyRule]:
    """2026-12-07 (docs/research/results.md「結構否決第三步」, written before the run): the veto "k2" (no new buy while
    the stock's daily structure is bearish), adopted for the deep-learning class on CASH_VETO_DEEP's 24, on the class's
    other single rules on both lists — the same rules as ``cash_veto_rest_trials`` (cashveto3's)."""
    return _veto_rules([(trial, "k2") for trial in cash_veto_rest_trials()])


def cash_veto_rest_batch() -> list[DailyRule]:
    return _veto_rules([(trial, "c1") for trial in cash_veto_rest_trials()])


def beta_guard_batch() -> list[DailyRule]:
    """Each BETA_GUARD rule with no new buy in the market's highest-beta fifth (exclude "b1"), and each with its picks
    weighted by 1 / beta (weighting "inverse_beta")."""
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    trials = [trial for group in BETA_GUARD.values() for trial in group]
    output = _veto_rules([(trial, "b1") for trial in trials])
    for trial in trials:
        base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
        output.append(_variant(base, f"依連動配置（#{trial} 的設定）", weighting="inverse_beta"))
    return output


# 2026-11-20 (docs/research/results.md「選手池的結果重算不出來」): the pool's latest results registered before the
# statements were downloaded again (11/15-16) that read them, themselves or through a tree model's features — frozen in
# a file the first time (the parts' own new results would otherwise move the rest between parts), run again in parts
POOL_REFRESH_BEFORE = "2026-11-16"
POOL_REFRESH_FILE = Path("refresh") / "pool-statements-20261120.json"
POOL_REFRESH_PARTS = 4


def pool_refresh_rules(research: Path, history: Path) -> list[dict]:
    """The frozen list of specs (see POOL_REFRESH_FILE), written the first time."""
    from quant_platform.research import reproduce_check
    from quant_platform.research.blend import BlendRule
    from quant_platform.research.fundamentals import EARNINGS_FACTORS as EARNINGS

    path = research / POOL_REFRESH_FILE
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    statements = set(STATEMENT_FACTORS) | set(EARNINGS)
    found, models = [], {}
    for record, rule in reproduce_check.pool(research):
        if str(record.created_at)[:10] >= POOL_REFRESH_BEFORE:
            continue
        members = [sleeve.rule for sleeve in rule.sleeves] if hasattr(rule, "sleeves") else [rule]
        names = [name for member in members for name in rule_inputs(member)]
        key = tuple(sorted({name for name in names if name.startswith("ml_")}))
        if key not in models:
            models[key] = model_feature_inputs(history, list(key))
        if set(names) & statements or set(models[key]) & statements:
            found.append({"trial": record.trial_id, "rule_hash": record.spec_hash, "spec": rule.canonical(),
                          "blend": isinstance(rule, BlendRule)})
    found.sort(key=lambda item: item["rule_hash"])
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
    partial.replace(path)
    return found


def _pool_refresh_part(part: int) -> list:
    from quant_platform.research.blend import parse_spec

    research = Path("instance") / "research"
    items = pool_refresh_rules(research, research / "history")
    return [parse_spec(item["spec"]) for number, item in enumerate(items) if number % POOL_REFRESH_PARTS == part]


def pool_refresh_a() -> list:
    return _pool_refresh_part(0)


def pool_refresh_b() -> list:
    return _pool_refresh_part(1)


def pool_refresh_c() -> list:
    return _pool_refresh_part(2)


def pool_refresh_d() -> list:
    return _pool_refresh_part(3)


def guard_h1_batch() -> list[DailyRule]:
    return _veto_rules([(trial, "h1") for trial in GUARD_H1])


# 2026-11-19 (docs/research/results.md「模型 Q 換進現有的規則」, written before the run): model Q in place of the one
# tree model a rule reads — the eight richest since 2020-10 for each of models J, I, G and H (singles on both monthly
# lists, doubles by money dropped; picked 11/19 by build/pick_swapq.py)
SWAP_Q = {"ml_gbm_j": (31735, 34757, 34987, 34810, 34826, 33163, 32085, 32991),
          "ml_gbm_i": (31557, 32666, 32564, 31228, 31163, 32545, 33138, 32024),
          "ml_gbm_ext": (31236, 34070, 31466, 31804, 32820, 32568, 34073, 34701),
          "ml_gbm_h": (31336, 32870, 31189, 32556, 33011, 32320, 31693, 33199)}


def swap_q_batch() -> list[DailyRule]:
    import re

    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    output = []
    for old, trials in SWAP_Q.items():
        for trial in trials:
            base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
            factors = {("ml_gbm_q" if name == old else name): weight for name, weight in base.factors.items()}
            made = _variant(base, f"樹模型換成模型 Q（#{trial} 的設定）", factors=factors)
            stem, _plus, tail = made.name.rpartition("＋")         # the name says the model it now reads
            output.append(made.model_copy(update={"name": re.sub(r"模型 ?[JIGH](?![A-Za-z])", "模型Q", stem) + "＋" + tail}))
    return output


def veto6_batch() -> list[DailyRule]:
    return _veto_rules([(trial, "he") for trial in VETO6_HE] + [(trial, "s1") for trial in VETO5_RULES]
                       + [(trial, "l1") for trial in VETO5_RULES])


def veto5_batch() -> list[DailyRule]:
    return _veto_rules([(trial, "t1") for trial in VETO5_RULES] + [(trial, "e1") for trial in VETO5_RULES])


def veto4_batch() -> list[DailyRule]:
    return _veto_rules([(trial, "h2") for trial in VETO4_H2])


def veto3_batch() -> list[DailyRule]:
    return _veto_rules([(trial, "h2") for trial in VETO3_H2] + [(trial, "hm") for trial in VETO3_HM])


def veto2_batch() -> list[DailyRule]:
    from quant_platform.research.holding import style_of
    from quant_platform.research.registry import TrialRegistry

    return _veto_rules([(trial, "m1") for trial in VETO2_RULES] + [(trial, "h2") for trial in VETO2_H2])


def _veto_rules(pairs: list[tuple[int, str]]) -> list[DailyRule]:
    from quant_platform.research.holding import style_of
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    timing = {"same": "當天盤後成交", "next": "隔天收盤成交", "open": "隔天開盤成交", "split": "開盤賣、收盤買"}
    output = []
    for trial, exclude in pairs:
        base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
        spec = base.canonical()
        stem = _stem(records[trial].spec_name).split("：")[0]
        tail = (f"・{VETO_WORDS[exclude]}（#{trial} 的設定、前 {base.top} 名、{timing.get(spec.get('execution', 'same'))}）"
                f"｜持有：{style_of(spec) or '固定持有 20 天'}")
        if len(stem) + len(tail) > 80:                 # the setting's number says the rest
            stem = stem[:max(4, 79 - len(tail))] + "…"
        output.append(DailyRule.model_validate({**base.model_dump(), "name": stem + tail, "exclude": exclude}))
    return output


def holders3_batch() -> list[DailyRule]:
    from quant_platform.research.holding import style_of
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    timing = {"same": "當天盤後", "next": "隔天收盤", "open": "隔天開盤"}
    words = {"h1": "不買散戶大增的五分之一", "h2": "不買股東大增的五分之一"}
    output = []
    for trial in HOLDER_FRAME_RULES:
        base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
        spec = base.canonical()
        for exclude, word in words.items():
            name = (f"深度學習前一成・{word}（#{trial} 的設定、前 {base.top} 名、{timing.get(spec.get('execution', 'same'))}成交）"
                    f"｜持有：{style_of(spec) or '固定持有 20 天'}")
            output.append(DailyRule.model_validate({**base.model_dump(), "name": name, "exclude": exclude}))
    return output


def _json_load(path: Path) -> dict:
    import json as _json

    return _json.loads(path.read_text(encoding="utf-8"))


def _stem(name: str) -> str:
    """A rule's name without the holding style it states (research/holding.HOLD_WORDS)."""
    from quant_platform.research.holding import HOLD_WORDS

    stem = name.split("｜持有：")[0]
    for word in HOLD_WORDS:
        stem = stem.replace(word, "")
    return stem


def holding_key(spec: dict) -> str:
    """A rule's spec without its holding style or name: the strategy the holding styles are compared on."""
    import hashlib
    import json as _json

    data = {key: value for key, value in spec.items() if key not in ("name", "hold", "min_hold")}
    return hashlib.sha256(_json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def holding_batch() -> list:
    """2026-10-20 (使用者：20 天、月線上都沒看到；持有 20 天也是策略、月線上續抱也是策略): the 30 best passing single
    rules (newest engine, by end value), each in the three holding styles — a fixed 20 sessions, trend (kept while
    above its 20-session average), no minimum — so they are compared side by side (research/holding.py). A style
    already registered is not run again."""
    import json as _json

    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    latest = newest([record for record in TrialRegistry(research / "trials.jsonl").records()
                     if record.kind == "candidate" and record.period == "recent"
                     and str(record.metrics.get("engine", "")).startswith("daily-1.5")])
    best = sorted((record for record in latest.values() if tier(record.metrics)[0] in PASSING_TIERS),
                  key=lambda record: -(record.metrics.get("final_value") or 0))
    output, seen = [], set()
    for record in best:
        if len(seen) >= HOLDING_TOP:
            break
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            base = DailyRule.model_validate(spec)
        except (OSError, ValueError, KeyError):
            continue                                   # a blend or an older spec
        key = holding_key(base.canonical())
        if key in seen:
            continue
        seen.add(key)
        stem = _stem(base.name)
        if base.hold == "structure":                   # 2026-11-26: not one of the three styles compared
            continue
        own = ("trend" if base.hold == "trend" else "days", 0 if base.hold == "trend" else base.min_hold)
        for label, style in HOLDING_STYLES:
            if (style["hold"], style["min_hold"]) == own:
                continue                               # its own style: already registered
            output.append(DailyRule.model_validate({**base.model_dump(), **style,
                                                    "name": f"{stem[: 79 - len(label) - 4]}｜持有：{label}"}))
    return output


HOLDING_PER_FAMILY = 3
HOLDING_BLENDS = 5


def holding_families_batch() -> list:
    """2026-10-20 (使用者：不是叫你 ML、DL、RL、技術分析、LLM 都要加入評估嗎): the holding comparison for every family —
    the best HOLDING_PER_FAMILY single rules of each (newest engine, by end value, any tier: the RL robots and the
    technical robot have none passing) and the best HOLDING_BLENDS blends (the style applied to every sleeve), each in
    the holding styles it has not run yet. The LLM news rules have no history (news from 2026-10-05): their three
    styles are forward experiments (stock_forward.forward_only)."""
    import json as _json

    from quant_platform.research.blend import BlendRule, Sleeve, parse_spec
    from quant_platform.research.categories import classify, uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    latest = newest([record for record in TrialRegistry(research / "trials.jsonl").records()
                     if record.kind == "candidate" and record.period == "recent"
                     and str(record.metrics.get("engine", "")).startswith("daily-1.5")])
    ranked = sorted(latest.values(), key=lambda record: -(record.metrics.get("final_value") or 0))
    per_family: dict[str, int] = {}
    seen, output, blends = set(), [], 0
    for record in ranked:
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            rule = parse_spec(spec)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if uses_0050(spec):
            continue
        if isinstance(rule, BlendRule):
            if blends >= HOLDING_BLENDS or not tier(record.metrics)[0] in PASSING_TIERS:
                continue
            blends += 1
            for label, style in HOLDING_STYLES:
                sleeves = tuple(Sleeve(rule=DailyRule.model_validate(           # the sleeve's name says its style
                    {**sleeve.rule.model_dump(), **style,
                     "name": f"{_stem(sleeve.rule.name)[: 79 - len(label) - 4]}｜持有：{label}"}),
                    share=sleeve.share) for sleeve in rule.sleeves)
                if all(new.rule.canonical() == old.rule.canonical() for new, old in zip(sleeves, rule.sleeves, strict=True)):
                    continue
                output.append(BlendRule(name=f"{rule.name[: 79 - len(label) - 4]}｜持有：{label}", core=rule.core,
                                        sleeves=sleeves))
            continue
        if rule.free or rule.exit_model != "none":
            continue                                       # the free robots and learned exits hold by themselves
        family = classify(spec)["family"]
        if family == "反向（學著賠）" or per_family.get(family, 0) >= HOLDING_PER_FAMILY:   # a check, not a strategy
            continue
        key = holding_key(rule.canonical())
        if key in seen:
            continue
        seen.add(key)
        per_family[family] = per_family.get(family, 0) + 1
        stem = _stem(rule.name)
        if rule.hold == "structure":                       # 2026-11-26: not one of the three styles compared
            continue
        own = ("trend" if rule.hold == "trend" else "days", 0 if rule.hold == "trend" else rule.min_hold)
        for label, style in HOLDING_STYLES:
            if (style["hold"], style["min_hold"]) == own:
                continue
            output.append(DailyRule.model_validate({**rule.model_dump(), **style,
                                                    "name": f"{stem[: 79 - len(label) - 4]}｜持有：{label}"}))
    print(f"各家族：{per_family}；組合帳戶 {blends} 個", flush=True)
    return output


def holding_all_batch() -> list:
    """2026-10-20 (使用者：20 天、月線上都沒看到): every passing single rule (newest engine) in the holding styles it has
    not run yet, so every strategy on the pool has its three styles side by side (holding_batch did the 30 best,
    holding_families_batch 3 a family). The free robots and learned exits hold by themselves; rules with 0050 are not
    studied. Each new style is judged as any rule (pool tier); a T0 候選 goes to the month's list and forward accounts."""
    import json as _json

    from quant_platform.research.blend import BlendRule, parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.holding import style_of
    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    latest = newest([record for record in TrialRegistry(research / "trials.jsonl").records()
                     if record.kind == "candidate" and record.period == "recent"
                     and str(record.metrics.get("engine", "")).startswith(ENGINE_VERSION.split("+")[0])])
    styles: dict[str, set[str]] = {}
    bases: dict[str, DailyRule] = {}
    for record in sorted(latest.values(), key=lambda record: -(record.metrics.get("final_value") or 0)):
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            rule = parse_spec(spec)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(rule, BlendRule) or uses_0050(spec) or rule.free or rule.exit_model != "none":
            continue
        style = style_of(rule.canonical())
        if style is None:
            continue
        key = holding_key(rule.canonical())
        styles.setdefault(key, set()).add(style)
        if tier(record.metrics)[0] in PASSING_TIERS:
            bases.setdefault(key, rule)                     # the passing style with the highest end value
    output = []
    for key, rule in bases.items():
        for label, style in HOLDING_STYLES:
            if label in styles[key]:
                continue
            output.append(DailyRule.model_validate({**rule.model_dump(), **style,
                                                    "name": f"{_stem(rule.name)[: 79 - len(label) - 4]}｜持有：{label}"}))
    print(f"過門檻的策略 {len(bases)} 個；缺的持有方式 {len(output)} 個", flush=True)
    return output


HOLDING_REST_BEFORE = "2026-10-20T17:31:00"    # before the first run registered any


def holding_rest_batch() -> list:
    """2026-10-20 (使用者：持有 20 天、月線上續抱都是策略；沒看到 1 億個策略不要說有在研究): every other single rule (newest
    engine) run in one holding style only — the searches of 10/14～10/20 tried 月線上續抱 alone — in the other two, so
    every strategy has the three styles compared, passing or not (holding_all_batch did the passing ones). The free
    robots, learned exits, rules with 0050 and the 反向（學著賠）checks are left out. Each judged as any rule."""
    import json as _json

    from quant_platform.research.blend import BlendRule, parse_spec
    from quant_platform.research.categories import classify, uses_0050
    from quant_platform.research.holding import style_of
    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    latest = newest([record for record in TrialRegistry(research / "trials.jsonl").records()
                     if record.kind == "candidate" and record.period == "recent"
                     and record.created_at < HOLDING_REST_BEFORE          # the same list for both halves
                     and str(record.metrics.get("engine", "")).startswith(ENGINE_VERSION.split("+")[0])])
    found: dict[str, dict[str, DailyRule]] = {}
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            rule = parse_spec(spec)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(rule, BlendRule) or uses_0050(spec) or rule.free or rule.exit_model != "none":
            continue
        if classify(spec)["family"] == "反向（學著賠）":
            continue
        style = style_of(rule.canonical())
        if style is not None:
            found.setdefault(holding_key(rule.canonical()), {})[style] = rule
    output = []
    for styles in found.values():
        if len(styles) != 1:
            continue
        (own, rule), = styles.items()
        for label, style in HOLDING_STYLES:
            if label != own:
                output.append(DailyRule.model_validate({**rule.model_dump(), **style,
                                                        "name": f"{_stem(rule.name)[: 79 - len(label) - 4]}｜持有：{label}"}))
    print(f"只跑過一種持有方式的策略 {len(output) // 2} 個；補 {len(output)} 個", flush=True)
    return output


def top10_blend_batch() -> list:
    """2026-10-20: #5983 (the deep model's top 10 held 20 sessions, 5,256 萬, 10.4 points further than 0050 in its worst
    fall) sharing an account with the calm rule #5106, and with the consensus #4317 too — #5155 and #5163 with their
    deep sleeve replaced (blend_scan.TOP10_SPLITS). Registered (research_method §7): each passes if it is a T0 候選
    (high-risk or not) on the money-against-falls frontier."""
    from quant_platform.research.blend_scan import TOP10_SPLITS, role_blends

    return role_blends(splits=TOP10_SPLITS)


EXECUTIONS = (("當天盤後成交", "same"), ("隔天收盤成交", "next"), ("隔天開盤成交", "open"))
EXECUTION_WORDS = ("＋當天盤後成交", "＋隔天收盤成交", "＋隔天開盤成交")
EXECUTION_BEFORE = "2026-10-21T12:50:00"


def execution_key(spec: dict) -> str:
    """A rule's spec without its fill timing or name: the strategy the timings are compared on."""
    import hashlib
    import json as _json

    data = {key: value for key, value in spec.items() if key not in ("name", "execution")}
    return hashlib.sha256(_json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def execution_all_batch() -> list:
    """2026-10-21 (使用者：持續優化每一個策略；the robustness check found #5983 filled at the next session's close 6,697
    萬 against 5,256): the fill timing is the strategy's choice like its holding style — the same day's after-hours
    sessions, the next session's closing auction or its opening auction. 10/16 and 10/18 compared it for nine rules only
    (the consensus list gained, the deep model's top 20 lost). Every passing single rule (newest engine, 100% stocks; not
    the free robots or learned exits) in the timings it has not run, the list fixed by registration time. Judged as any
    rule; a T0 候選 goes to the month's list and forward accounts."""
    import json as _json

    from quant_platform.research.blend import BlendRule, parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    latest = newest([record for record in TrialRegistry(research / "trials.jsonl").records()
                     if record.kind == "candidate" and record.period == "recent"
                     and record.created_at < EXECUTION_BEFORE
                     and str(record.metrics.get("engine", "")).startswith(ENGINE_VERSION.split("+")[0])])
    timings: dict[str, set[str]] = {}
    bases: dict[str, DailyRule] = {}
    for record in sorted(latest.values(), key=lambda record: -(record.metrics.get("final_value") or 0)):
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            rule = parse_spec(spec)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(rule, BlendRule) or uses_0050(spec) or rule.free or rule.exit_model != "none":
            continue
        key = execution_key(rule.canonical())
        timings.setdefault(key, set()).add(rule.execution)
        if tier(record.metrics)[0] in PASSING_TIERS:
            bases.setdefault(key, rule)                     # the passing timing with the highest end value
    output = []
    for key, rule in bases.items():
        stem, _, held = rule.name.partition("｜持有：")       # the holding style stays whole at the end
        for word in EXECUTION_WORDS:
            stem = stem.replace(word, "")
        held = f"｜持有：{held}" if held else ""
        for label, execution in EXECUTIONS:
            if execution in timings[key]:
                continue
            name = f"{stem[: 80 - len(held) - len(label) - 1]}＋{label}{held}"
            output.append(DailyRule.model_validate({**rule.model_dump(), "execution": execution, "name": name}))
    print(f"過門檻的策略 {len(bases)} 個；缺的成交時點 {len(output)} 個", flush=True)
    return output


# 2026-10-22 (research_method §7「開盤賣、收盤買」: 7 of the 8 strongest single rules made more money with it): every
# passing single rule registered before SPLIT_BEFORE without a "split" version, with one — the list fixed by time
SPLIT_BEFORE = "2026-10-22T06:00:00"
SPLIT_LABEL = "開盤賣、收盤買"


def split_all_batch() -> list:
    import json as _json

    from quant_platform.research.blend import BlendRule, parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    latest = newest([record for record in TrialRegistry(research / "trials.jsonl").records()
                     if record.kind == "candidate" and record.period == "recent"
                     and record.created_at < SPLIT_BEFORE
                     and str(record.metrics.get("engine", "")).startswith(ENGINE_VERSION.split("+")[0])])
    timings: dict[str, set[str]] = {}
    bases: dict[str, DailyRule] = {}
    for record in sorted(latest.values(), key=lambda record: -(record.metrics.get("final_value") or 0)):
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            rule = parse_spec(spec)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(rule, BlendRule) or uses_0050(spec) or rule.free or rule.exit_model != "none":
            continue
        key = execution_key(rule.canonical())
        timings.setdefault(key, set()).add(rule.execution)
        if tier(record.metrics)[0] in PASSING_TIERS:
            bases.setdefault(key, rule)                     # the passing timing with the highest end value
    output = []
    for key, rule in bases.items():
        if "split" in timings[key]:
            continue
        stem, _, held = rule.name.partition("｜持有：")
        for word in EXECUTION_WORDS + ("、當天盤後成交", "、隔天收盤成交", "、隔天開盤成交"):
            stem = stem.replace(word, "")
        held = f"｜持有：{held}" if held else ""
        name = f"{stem[: 80 - len(held) - len(SPLIT_LABEL) - 1]}＋{SPLIT_LABEL}{held}"
        output.append(DailyRule.model_validate({**rule.model_dump(), "execution": "split", "name": name}))
    print(f"過門檻的策略 {len(bases)} 個；還沒有開盤賣、收盤買的 {len(output)} 個", flush=True)
    return output


def split_blends_all_batch() -> list:
    """2026-10-22 (research_method §7「開盤賣、收盤買」; written before the run): every passing blend (newest engine, no
    0050) registered before SPLIT_BEFORE with each sleeve that has a split version (a passing rule of the same settings
    filled "split") replaced by it, the shares as they were — the fill's effect alone. A blend none of whose sleeves
    has one is left out; a version already registered is skipped by the registry."""
    import json as _json

    from quant_platform.research.blend import BlendRule, Sleeve, parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    records = TrialRegistry(research / "trials.jsonl").records()
    latest = newest([record for record in records if record.kind == "candidate" and record.period == "recent"
                     and str(record.metrics.get("engine", "")).startswith(ENGINE_VERSION.split("+")[0])])
    splits: dict[str, DailyRule] = {}
    blends = []
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            rule = parse_spec(spec)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(rule, BlendRule):
            if (record.created_at < SPLIT_BEFORE and not uses_0050(spec) and not rule.core
                    and tier(record.metrics)[0] in PASSING_TIERS):
                blends.append((record.trial_id, rule))
        elif rule.execution == "split" and tier(record.metrics)[0] in PASSING_TIERS:
            splits[execution_key(rule.canonical())] = rule
    output = []
    for trial, blend in blends:
        sleeves, changed = [], 0
        for sleeve in blend.sleeves:
            twin = splits.get(execution_key(sleeve.rule.canonical()))
            if twin is not None and sleeve.rule.execution != "split":
                sleeves.append(Sleeve(rule=twin, share=sleeve.share))
                changed += 1
            else:
                sleeves.append(sleeve)
        if not changed:
            continue
        suffix = f"（#{trial} 開盤賣、收盤買）"
        output.append(BlendRule(name=blend.name[: 80 - len(suffix)] + suffix, sleeves=tuple(sleeves)))
    print(f"過門檻的組合 {len(blends)} 個；有子策略可換成開盤賣、收盤買的 {len(output)} 個", flush=True)
    return output


VETO_BLENDS_BEFORE = "2026-10-22T16:00:00"


def veto_key(spec: dict) -> str:
    """A rule's spec without its veto or name: the strategy a veto is compared on."""
    import hashlib
    import json as _json

    data = {key: value for key, value in spec.items() if key not in ("name", "exclude")}
    return hashlib.sha256(_json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def veto_blends_batch() -> list:
    """2026-10-22 (research_method §7「否決第三版」的組合; written before the run): every passing blend (newest engine, no
    0050) registered before VETO_BLENDS_BEFORE with each sleeve that has a passing holders'-veto version (the same
    settings with exclude "h2") replaced by it, the shares as they were — the veto's effect alone, like the split
    blends. A blend none of whose sleeves has one is left out; a version already registered is skipped."""
    import json as _json

    from quant_platform.research.blend import BlendRule, Sleeve, parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    records = TrialRegistry(research / "trials.jsonl").records()
    latest = newest([record for record in records if record.kind == "candidate" and record.period == "recent"
                     and record.created_at < VETO_BLENDS_BEFORE
                     and str(record.metrics.get("engine", "")).startswith(ENGINE_VERSION.split("+")[0])])
    from quant_platform.research import downside

    # 2026-10-22 15:0x, before it ran (veto3's first 82: the holders' veto helped 21, median −12%): only a twin that
    # passed the veto's own judgement against its plain rule — more money with a drawdown at most 2 points deeper, at
    # least 95% with one 2 points shallower, or on the frontier. Chosen on the same years: the blends read optimistic.
    frontier = {row["rule_hash"] for row in downside.table(research) if row.get("frontier")}
    twins: dict[str, DailyRule] = {}
    plain: dict[str, object] = {}
    vetoed: list[tuple[DailyRule, object]] = []
    blends = []
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            rule = parse_spec(spec)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(rule, BlendRule):
            if not uses_0050(spec) and not rule.core and tier(record.metrics)[0] in PASSING_TIERS:
                blends.append((record.trial_id, rule))
        elif rule.exclude == "h2" and tier(record.metrics)[0] in PASSING_TIERS:
            vetoed.append((rule, record))
        elif rule.exclude == "none":
            plain[veto_key(rule.canonical())] = record
    for rule, record in vetoed:
        origin = plain.get(veto_key(rule.canonical()))
        if origin is None:
            continue
        money = record.metrics["final_value"] / origin.metrics["final_value"] - 1
        deeper = (origin.metrics["max_drawdown"] - record.metrics["max_drawdown"]) * 100
        if (money > 0 and deeper <= 2) or (money >= -0.05 and deeper <= -2) or record.spec_hash in frontier:
            twins[veto_key(rule.canonical())] = rule
    output = []
    for trial, blend in blends:
        sleeves, changed = [], 0
        for sleeve in blend.sleeves:
            twin = twins.get(veto_key(sleeve.rule.canonical()))
            if twin is not None and sleeve.rule.exclude == "none":
                sleeves.append(Sleeve(rule=twin, share=sleeve.share))
                changed += 1
            else:
                sleeves.append(sleeve)
        if not changed:
            continue
        suffix = f"（#{trial} 不買股東大增）"
        output.append(BlendRule(name=blend.name[: 80 - len(suffix)] + suffix, sleeves=tuple(sleeves)))
    print(f"過門檻的組合 {len(blends)} 個；有子策略可換成股東否決版的 {len(output)} 個", flush=True)
    return output


def next10_blend_batch() -> list:
    """2026-10-21: #6086 and #6087 with #6090 (the same deep top 10 filled at the next close) in place of #5983
    (blend_scan.NEXT10_SPLITS). Registered (research_method §7): each passes if it is a T0 候選 (high-risk or not) on
    the money-against-falls frontier."""
    from quant_platform.research.blend_scan import NEXT10_SPLITS, role_blends

    return role_blends(splits=NEXT10_SPLITS)


def split_blend_batch() -> list:
    """2026-10-22 (research_method §7「開盤賣、收盤買」): #6365 and #6366 with their sleeves' split versions
    (blend_scan.SPLIT_BLENDS). Each passes if it is a T0 候選 (high-risk or not) on the money-against-falls frontier, or
    ends above its own blend with a drawdown at most 2 points deeper."""
    from quant_platform.research.blend_scan import SPLIT_BLENDS, role_blends

    return role_blends(splits=SPLIT_BLENDS)


def role_split_batch() -> list:
    """2026-10-20 (使用者：研究這些策略能否互相輔助——因子、策略、DL、RL、ML 各負責什麼): two accounts with one sleeve a
    role (research/blend_scan.ROLE_SPLITS). Registered (research_method §7): each passes if it is a T0 候選 (high-risk
    or not) on the money-against-falls frontier."""
    from quant_platform.research.blend_scan import role_blends

    return role_blends()


def model_g_monthly_batch() -> list[DailyRule]:
    """2026-10-20: gbm-2.4.0 (model G refitted every month) — only past its registered gate (the development years'
    top-20 gain at least gbm-2.2.0's) — in model G's cost-aware frame (#4914). Passes if it is a T0 候選 (high-risk or
    not) on the money-against-falls frontier or ending above #4914."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models", "gbm-2.4.0", "gbm-2.2.0")
    print(f"gbm-2.4.0 門檻（2016-2020 前 20 名多賺，對 gbm-2.2.0）：{check}", flush=True)
    if not check["passed"]:
        return []
    return [DailyRule(name="機器學習集成 G・每月重訓：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股",
                      factors={"ml_gbm_ext_monthly": 1.0}, check="weekly", keep=3, min_hold=0, industry_cap=0.3,
                      switching="cost1")]


def deep26_batch() -> list[DailyRule]:
    """2026-10-20: dl-2.6.0 (dl-2.1.0 refitted every month) — only past its registered gate (the development years'
    top-20 gain at least dl-2.1.0's, four of five years at +0.6% or more) — in #4941's and #4913's frames. Each passes
    if it is a T0 候選 (high-risk or not) on the money-against-falls frontier or ending above its yearly twin."""
    from quant_platform.research.model_deep2 import gate

    check = gate(Path("instance") / "research" / "models", "dl-2.6.0")
    print(f"dl-2.6.0 門檻（2016-2020 前 20 名多賺，對 dl-2.1.0）：{check}", flush=True)
    if not check.get("passed"):
        return []
    common = {"check": "weekly", "keep": 3, "min_hold": 0, "industry_cap": 0.3, "switching": "cost1"}
    return [DailyRule(name="深度學習第二版・前一成（每月重訓）：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股、依預測下跌機率配置＋漲過目標 2 倍賣回",
                      factors={"ml_deep2_monthly": 1.0}, weighting="inverse_risk", trim_above=2.0, **common),
            DailyRule(name="深度學習第二版・前一成（每月重訓）：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股",
                      factors={"ml_deep2_monthly": 1.0}, **common)]


def model_j_batch() -> list[DailyRule]:
    """2026-10-22 (FinMind 付費資料; research_method §7): gbm-2.6.0 (model J: model I with the paid tables' factors) —
    only if its development years' top-20 gain is at least gbm-2.5.0's — in model I's three frames."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models", "gbm-2.6.0", "gbm-2.5.0")
    print(f"gbm-2.6.0 門檻（2016-2020 前 20 名多賺，對 gbm-2.5.0）：{check}", flush=True)
    if not check["passed"]:
        return []
    return [DailyRule(name="機器學習集成（模型 J）：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股",
                      factors={"ml_gbm_j": 1.0}, check="weekly", keep=3, min_hold=0, industry_cap=0.3, switching="cost1"),
            DailyRule(name="機器學習集成（模型 J）：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors={"ml_gbm_j": 1.0},
                      check="weekly", industry_cap=0.3, hold="trend", min_hold=0),
            DailyRule(name="模型 J＋深度學習前一成：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股",
                      factors={"ml_gbm_j": 1.0, "ml_deep2_top": 1.0}, check="weekly", keep=3, min_hold=0, industry_cap=0.3,
                      switching="cost1")]


def model_k_batch() -> list[DailyRule]:
    """2026-10-26 (使用者：付費的資料你練了沒; research_method §7「模型 K」, written before the run): gbm-2.7.0 (model K:
    every paid table) — only if its development years' top-20 gain is at least gbm-2.6.0's — alone and with the deep
    model's top tenth, weekly, each in the three holding styles (使用者 2026-10-20: three holding styles compared)."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models", "gbm-2.7.0", "gbm-2.6.0")
    print(f"gbm-2.7.0 門檻（2016-2020 前 20 名多賺，對 gbm-2.6.0）：{check}", flush=True)
    if not check["passed"]:
        return []
    output = []
    for name, factors in (("機器學習集成（模型 K）", {"ml_gbm_k": 1.0}),
                          ("模型 K＋深度學習前一成", {"ml_gbm_k": 1.0, "ml_deep2_top": 1.0})):
        output += [DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、持有 20 天", factors=factors, check="weekly",
                             industry_cap=0.3),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors=factors, check="weekly",
                             industry_cap=0.3, hold="trend", min_hold=0),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、不設最短持有", factors=factors, check="weekly",
                             industry_cap=0.3, min_hold=0)]
    return output


RECENT_GATE_YEARS = (2021, 2022, 2023, 2024, 2025)


def deep_direct_batch() -> list[DailyRule]:
    """2026-10-28 (research_method §7「RL 第九版：直接強化學習」, written before the run): dl-4.0.0 — only past its gate
    (2021-2025 after cost against dl-2.1.0) — in the two frames of the deep model's best rules (#7339's top 10 kept
    within the top 30, and the top 20 kept within the top 60), weekly, cost-aware switching, the three holding styles."""
    from quant_platform.research.model_deep2 import gate

    check = gate(Path("instance") / "research" / "models", "dl-4.0.0")
    print(f"dl-4.0.0 門檻（2021-2025 扣成本後前 20 名，對 dl-2.1.0）：{check}", flush=True)
    if not check.get("passed"):
        return []
    output = []
    common = {"factors": {"ml_deep_direct": 1.0}, "check": "weekly", "keep": 3, "industry_cap": 0.3, "switching": "cost1"}
    for top in (10, 20):
        name = f"深度學習直接強化學習：前 {top} 名、同產業最多 3 成、每週決策、前 {top * 3} 名內續抱、看成本才換股"
        output += [DailyRule(name=f"{name}、持有 20 天", top=top, **common),
                   DailyRule(name=f"{name}、月線上續抱", top=top, hold="trend", min_hold=0, **common),
                   DailyRule(name=f"{name}、不設最短持有", top=top, min_hold=0, **common)]
    return output


def deep_net_batch(version: str = "dl-2.8.0", factor: str = "ml_deep2_net", told: str = "扣掉大盤連動") -> list[DailyRule]:
    """2026-11-18 (docs/research/results.md「深度學習：學扣掉大盤連動後的報酬」, written before the run): dl-2.8.0 - only
    if it passes its registered gate (model.down_gate against dl-2.1.0) - in the deep model's frame (the regated
    versions'), alone and with model Q, each in the three holding styles. dl-2.8.1 (``deep_netz_batch``) the same."""
    from quant_platform.research.model_deep2 import gate

    check = gate(Path("instance") / "research" / "models", version)
    print(f"{version} 門檻（2021-2025 前 20 名對加權指數：下跌區間比 dl-2.1.0 多 1 點、全部區間不少超過 0.5 點、5 年 4 年贏）：{check}",
          flush=True)
    if not check.get("passed"):
        return []
    output = []
    common = {"check": "weekly", "keep": 3, "industry_cap": 0.3, "switching": "cost1"}
    for name, factors in ((f"深度學習（{told}，{version}）", {factor: 1.0}),
                          (f"模型 Q＋深度學習（{told}，{version}）" if version != "dl-2.8.0"
                           else "模型 Q＋深度學習（都扣掉大盤連動）", {"ml_gbm_q": 1.0, factor: 1.0})):
        stem = f"{name}：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股"
        output += [DailyRule(name=f"{stem}、持有 20 天", factors=factors, **common),
                   DailyRule(name=f"{stem}、月線上續抱", factors=factors, hold="trend", min_hold=0, **common),
                   DailyRule(name=f"{stem}、不設最短持有", factors=factors, min_hold=0, **common)]
    return output


def deep_netz_batch() -> list[DailyRule]:
    """2026-11-18 (docs/research/results.md「深度學習：扣掉連動後再除以個股自己的波動」, written before the run)."""
    return deep_net_batch("dl-2.8.1", "ml_deep2_netz", "扣掉大盤連動、除以自己的波動")


# 2026-11-19 (docs/research/results.md「模型 Q 自己的規則：九個框架」, written before the run): model Q stands only in
# its own rule (#35585: alone, weekly, no minimum holding) - one setting changed at a time
MODEL_Q_FRAMES = (("前 10 名", {"top": 10}), ("前 40 名", {"top": 40}), ("每天決策", {"check": "daily"}),
                  ("看成本才換股", {"switching": "cost1"}), ("依波動度配置", {"weighting": "inverse_vol"}),
                  ("開盤賣、收盤買", {"execution": "split"}), ("隔天收盤成交", {"execution": "next"}),
                  ("隔天開盤成交", {"execution": "open"}), ("不買股東大增的五分之一", {"exclude": "h2"}))


def model_q_frames_batch() -> list[DailyRule]:
    base = {"factors": {"ml_gbm_q": 1.0}, "check": "weekly", "industry_cap": 0.3, "min_hold": 0}
    return [DailyRule.model_validate({**base, **change,
                                      "name": f"模型 Q 單獨（扣掉大盤連動）、同產業最多 3 成、不設最短持有：{word}"})
            for word, change in MODEL_Q_FRAMES]


def flow_batch() -> list[DailyRule]:
    """2026-12-11 (docs/research/results.md「上網找的新方向第一批」第二步, written before the run): the two readings the
    strength analysis called strong and the novelty gate let through — the signed volume and the trust's buying
    streak — alone, together and each beside the deep-learning ranking, in model R's three frames (15 rules)."""
    sets = (("帶方向的成交量", {"signed_volume_120": 1.0}), ("投信連買天數", {"trust_streak_10": 1.0}),
            ("帶方向的成交量＋投信連買天數", {"signed_volume_120": 1.0, "trust_streak_10": 1.0}),
            ("深度學習第二版＋帶方向的成交量", {"ml_deep2": 1.0, "signed_volume_120": 1.0}),
            ("深度學習第二版＋投信連買天數", {"ml_deep2": 1.0, "trust_streak_10": 1.0}))
    return [DailyRule.model_validate({"factors": factors, "check": "weekly", "industry_cap": 0.3, "min_hold": 0, **change,
                                      "name": f"{told}：前 20 名、每週換、同產業最多 3 成、不設最短持有{word}"})
            for told, factors in sets for word, change in MODEL_R_FRAMES]


def disposition_batch() -> list[DailyRule]:
    """2026-12-11 (docs/research/results.md「處置股後半段：有事件才持有」, written before the run): hold a stock from
    the middle of its disposition to its last session, nothing otherwise — 5 or 10 places, listed only or with the
    TPEx, three ways to fill (12 rules)."""
    fills = (("當天盤後", "same"), ("隔天收盤", "next"), ("隔天開盤賣、收盤買", "split"))
    return [DailyRule.model_validate({"factors": {"disposition_late": 1.0}, "event": True, "check": "daily", "keep": 1,
                                      "min_hold": 0, "top": top, "universe": universe, "execution": execution,
                                      "name": f"處置後半段才持有：最多 {top} 檔、{told}、{fill}成交"})
            for top in (5, 10) for told, universe in (("上市", "twse"), ("上市＋上櫃", "all")) for fill, execution in fills]


MODEL_R_FRAMES = (("", {}), ("：開盤賣、收盤買", {"execution": "split"}), ("：依波動度配置", {"weighting": "inverse_vol"}))


def model_s_batch() -> list[DailyRule]:
    """2026-11-20 (docs/research/results.md「模型 S：上市加上櫃一起訓練」, written before the run): gbm-2.14.0 alone
    in model R's three frames — only past its registered gate (model.down_gate against model K)."""
    from quant_platform.research.model import stored_down_gate

    check = stored_down_gate(Path("instance") / "research" / "models", "gbm-2.14.0")
    print(f"gbm-2.14.0 門檻（2021-2025 前 20 名對加權指數，對 gbm-2.7.0）：{check}", flush=True)
    if not check or not check.get("passed"):
        return []
    base = {"factors": {"ml_gbm_s": 1.0}, "check": "weekly", "industry_cap": 0.3, "min_hold": 0}
    return [DailyRule.model_validate({**base, **change,
                                      "name": f"模型 S 單獨（上市加上櫃一起訓練）、同產業最多 3 成、不設最短持有{word}"})
            for word, change in MODEL_R_FRAMES]


def model_z_batch() -> list[DailyRule]:
    """2026-12-11 (docs/research/results.md「模型 Z：學得差的那些週多學一點」, written before the run): gbm-2.21.0 alone in
    model R's three frames — only past its registered gate (model.down_gate against model K)."""
    from quant_platform.research.model import stored_down_gate

    check = stored_down_gate(Path("instance") / "research" / "models", "gbm-2.21.0")
    print(f"gbm-2.21.0 門檻（2021-2025 前 20 名對加權指數，對 gbm-2.7.0）：{check}", flush=True)
    if not check or not check.get("passed"):
        return []
    base = {"factors": {"ml_gbm_z": 1.0}, "check": "weekly", "industry_cap": 0.3, "min_hold": 0}
    return [DailyRule.model_validate({**base, **change,
                                      "name": f"模型 Z 單獨（學得最差的週加倍學）、同產業最多 3 成、不設最短持有{word}"})
            for word, change in MODEL_R_FRAMES]


def model_y_batch() -> list[DailyRule]:
    """2026-12-11 (docs/research/results.md「模型 Y：只用免費資料的接班版」, written before the run): gbm-2.20.0 alone in
    model R's three frames — past its gate (better than model K) or able to stand in for it (``model.stands_in``: not
    worse, with no paid table, which stopped on 11/20)."""
    from quant_platform.research.model import stands_in, stored_down_gate

    check = stored_down_gate(Path("instance") / "research" / "models", "gbm-2.20.0")
    print(f"gbm-2.20.0 門檻（2021-2025 前 20 名對加權指數，對 gbm-2.7.0）：{check}；可以接班：{stands_in(check)}", flush=True)
    if not check or not (check.get("passed") or stands_in(check)):
        return []
    base = {"factors": {"ml_gbm_y": 1.0}, "check": "weekly", "industry_cap": 0.3, "min_hold": 0}
    return [DailyRule.model_validate({**base, **change,
                                      "name": f"模型 Y 單獨（只用免費資料的接班版）、同產業最多 3 成、不設最短持有{word}"})
            for word, change in MODEL_R_FRAMES]


def model_x_batch() -> list[DailyRule]:
    """2026-11-26 (docs/research/results.md「模型 X：模型 U 加上四個美國特徵」, written before the run): gbm-2.19.0 alone
    in model R's three frames — only past its registered gate (model.down_gate against model K)."""
    from quant_platform.research.model import stored_down_gate

    check = stored_down_gate(Path("instance") / "research" / "models", "gbm-2.19.0")
    print(f"gbm-2.19.0 門檻（2021-2025 前 20 名對加權指數，對 gbm-2.7.0）：{check}", flush=True)
    if not check or not check.get("passed"):
        return []
    base = {"factors": {"ml_gbm_x": 1.0}, "check": "weekly", "industry_cap": 0.3, "min_hold": 0}
    return [DailyRule.model_validate({**base, **change,
                                      "name": f"模型 X 單獨（扣掉下跌日的連動，加四個美國特徵）、同產業最多 3 成、不設最短持有{word}"})
            for word, change in MODEL_R_FRAMES]


def model_u_batch() -> list[DailyRule]:
    """2026-11-21 (docs/research/results.md「模型 U：扣掉大盤下跌日的連動」, written before the run): gbm-2.16.0 alone
    in model R's three frames — only past its registered gate (model.down_gate against model K)."""
    from quant_platform.research.model import stored_down_gate

    check = stored_down_gate(Path("instance") / "research" / "models", "gbm-2.16.0")
    print(f"gbm-2.16.0 門檻（2021-2025 前 20 名對加權指數，對 gbm-2.7.0）：{check}", flush=True)
    if not check or not check.get("passed"):
        return []
    base = {"factors": {"ml_gbm_u": 1.0}, "check": "weekly", "industry_cap": 0.3, "min_hold": 0}
    return [DailyRule.model_validate({**base, **change,
                                      "name": f"模型 U 單獨（扣掉大盤下跌日的連動）、同產業最多 3 成、不設最短持有{word}"})
            for word, change in MODEL_R_FRAMES]


def model_v_batch() -> list[DailyRule]:
    """2026-11-22 (docs/research/results.md「模型 V：模型 K 加上美國那一邊的特徵」, written before the run): gbm-2.17.0
    alone in model R's three frames — only past its registered gate (model.down_gate against model K)."""
    from quant_platform.research.model import stored_down_gate

    check = stored_down_gate(Path("instance") / "research" / "models", "gbm-2.17.0")
    print(f"gbm-2.17.0 門檻（2021-2025 前 20 名對加權指數，對 gbm-2.7.0）：{check}", flush=True)
    if not check or not check.get("passed"):
        return []
    base = {"factors": {"ml_gbm_v": 1.0}, "check": "weekly", "industry_cap": 0.3, "min_hold": 0}
    return [DailyRule.model_validate({**base, **change,
                                      "name": f"模型 V 單獨（模型 K 加上美國那一邊的特徵）、同產業最多 3 成、不設最短持有{word}"})
            for word, change in MODEL_R_FRAMES]


def model_w_batch() -> list[DailyRule]:
    """2026-11-25 (docs/research/results.md「SMC 第二版」(a), written before the run): gbm-2.18.0 alone in model R's
    three frames — only past its registered gate (model.down_gate against model K)."""
    from quant_platform.research.model import stored_down_gate

    check = stored_down_gate(Path("instance") / "research" / "models", "gbm-2.18.0")
    print(f"gbm-2.18.0 門檻（2021-2025 前 20 名對加權指數，對 gbm-2.7.0）：{check}", flush=True)
    if not check or not check.get("passed"):
        return []
    base = {"factors": {"ml_gbm_w": 1.0}, "check": "weekly", "industry_cap": 0.3, "min_hold": 0}
    return [DailyRule.model_validate({**base, **change,
                                      "name": f"模型 W 單獨（模型 K 加上 SMC 的 9 個讀數）、同產業最多 3 成、不設最短持有{word}"})
            for word, change in MODEL_R_FRAMES]


def model_t_batch() -> list[DailyRule]:
    """2026-11-21 (docs/research/results.md「模型 T：模型 K 加上 11 月新量的因子」, written before the run): gbm-2.15.0
    alone in model R's three frames — only past its registered gate (model.down_gate against model K)."""
    from quant_platform.research.model import stored_down_gate

    check = stored_down_gate(Path("instance") / "research" / "models", "gbm-2.15.0")
    print(f"gbm-2.15.0 門檻（2021-2025 前 20 名對加權指數，對 gbm-2.7.0）：{check}", flush=True)
    if not check or not check.get("passed"):
        return []
    base = {"factors": {"ml_gbm_t": 1.0}, "check": "weekly", "industry_cap": 0.3, "min_hold": 0}
    return [DailyRule.model_validate({**base, **change,
                                      "name": f"模型 T 單獨（模型 K 加上 11 月新量的因子）、同產業最多 3 成、不設最短持有{word}"})
            for word, change in MODEL_R_FRAMES]


def model_r_batch() -> list[DailyRule]:
    """2026-11-19 (docs/research/results.md「模型 R」, written before the run): gbm-2.13.0 — model Q without the paid
    tables' features — in model Q's three frames that matter (#35585, #35686, #35685), whatever its gate says: the
    question is what the paid tables add, read frame by frame against model Q's."""
    from quant_platform.research.model import stored_down_gate

    check = stored_down_gate(Path("instance") / "research" / "models", "gbm-2.13.0")
    print(f"gbm-2.13.0 門檻（同模型 Q：2021-2025 前 20 名對加權指數，對 gbm-2.7.0）：{check}", flush=True)
    if not check:
        return []
    base = {"factors": {"ml_gbm_r": 1.0}, "check": "weekly", "industry_cap": 0.3, "min_hold": 0}
    return [DailyRule.model_validate({**base, **change,
                                      "name": f"模型 R 單獨（模型 Q 不讀付費資料）、同產業最多 3 成、不設最短持有{word}"})
            for word, change in MODEL_R_FRAMES]


def model_q_batch() -> list[DailyRule]:
    """2026-11-18 (docs/research/results.md「模型 Q」, written before the run): gbm-2.12.0 (model K's features, learning
    the return net of the stock's beta) - only if it passes its registered gate (model.down_gate) - alone and with the
    deep model's top tenth, weekly, each in the three holding styles."""
    from quant_platform.research.model import stored_down_gate

    check = stored_down_gate(Path("instance") / "research" / "models", "gbm-2.12.0")
    print(f"gbm-2.12.0 門檻（2021-2025 前 20 名對加權指數：下跌區間比 gbm-2.7.0 多 1 點、全部區間不少超過 0.5 點、5 年 4 年贏）：{check}",
          flush=True)
    if not check.get("passed"):
        return []
    output = []
    for name, factors in (("機器學習集成（模型 Q，扣掉大盤連動）", {"ml_gbm_q": 1.0}),
                          ("模型 Q＋深度學習前一成", {"ml_gbm_q": 1.0, "ml_deep2_top": 1.0})):
        output += [DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、持有 20 天", factors=factors, check="weekly",
                             industry_cap=0.3),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors=factors, check="weekly",
                             industry_cap=0.3, hold="trend", min_hold=0),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、不設最短持有", factors=factors, check="weekly",
                             industry_cap=0.3, min_hold=0)]
    return output


def model_p_batch() -> list[DailyRule]:
    """2026-10-30 (research_method §7「模型 P」, written before the run): gbm-2.11.0 (model O with the paid branch data's
    informed-buying signal) - only if its 2021-2025 top-20 gain is at least gbm-2.10.0's - alone and with the deep
    model's top tenth, weekly, each in the three holding styles."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models", "gbm-2.11.0", "gbm-2.10.0", RECENT_GATE_YEARS)
    print(f"gbm-2.11.0 門檻（2021-2025 前 20 名多賺，對 gbm-2.10.0）：{check}", flush=True)
    if not check["passed"]:
        return []
    output = []
    for name, factors in (("機器學習集成（模型 P，加付費分點）", {"ml_gbm_p": 1.0}),
                          ("模型 P＋深度學習前一成", {"ml_gbm_p": 1.0, "ml_deep2_top": 1.0})):
        output += [DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、持有 20 天", factors=factors, check="weekly",
                             industry_cap=0.3),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors=factors, check="weekly",
                             industry_cap=0.3, hold="trend", min_hold=0),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、不設最短持有", factors=factors, check="weekly",
                             industry_cap=0.3, min_hold=0)]
    return output


def model_o_batch() -> list[DailyRule]:
    """2026-10-28 (research_method §7「模型 O」, written before the run): gbm-2.10.0 (model M with the earnings-news
    family) - only if its 2021-2025 top-20 gain is at least gbm-2.9.0's - alone and with the deep model's top tenth,
    weekly, each in the three holding styles."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models", "gbm-2.10.0", "gbm-2.9.0", RECENT_GATE_YEARS)
    print(f"gbm-2.10.0 門檻（2021-2025 前 20 名多賺，對 gbm-2.9.0）：{check}", flush=True)
    if not check["passed"]:
        return []
    output = []
    for name, factors in (("機器學習集成（模型 O，加盈餘驚喜）", {"ml_gbm_o": 1.0}),
                          ("模型 O＋深度學習前一成", {"ml_gbm_o": 1.0, "ml_deep2_top": 1.0})):
        output += [DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、持有 20 天", factors=factors, check="weekly",
                             industry_cap=0.3),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors=factors, check="weekly",
                             industry_cap=0.3, hold="trend", min_hold=0),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、不設最短持有", factors=factors, check="weekly",
                             industry_cap=0.3, min_hold=0)]
    return output


def model_m_batch() -> list[DailyRule]:
    """2026-10-28 (research_method §7「模型 M」, written before the run): gbm-2.9.0 (model K with the market's state)
    - only if its 2021-2025 top-20 gain is at least gbm-2.7.0's - alone and with the deep model's top tenth, weekly,
    each in the three holding styles."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models", "gbm-2.9.0", "gbm-2.7.0", RECENT_GATE_YEARS)
    print(f"gbm-2.9.0 門檻（2021-2025 前 20 名多賺，對 gbm-2.7.0）：{check}", flush=True)
    if not check["passed"]:
        return []
    output = []
    for name, factors in (("機器學習集成（模型 M，加市場狀態）", {"ml_gbm_m": 1.0}),
                          ("模型 M＋深度學習前一成", {"ml_gbm_m": 1.0, "ml_deep2_top": 1.0})):
        output += [DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、持有 20 天", factors=factors, check="weekly",
                             industry_cap=0.3),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors=factors, check="weekly",
                             industry_cap=0.3, hold="trend", min_hold=0),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、不設最短持有", factors=factors, check="weekly",
                             industry_cap=0.3, min_hold=0)]
    return output


def model_l_batch() -> list[DailyRule]:
    """2026-10-28 (research_method §7「模型 L」, written before the run): gbm-2.8.0 (model K weighted toward recent weeks)
    — only if its 2021-2025 top-20 gain is at least gbm-2.7.0's — alone and with the deep model's top tenth, weekly,
    each in the three holding styles."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models", "gbm-2.8.0", "gbm-2.7.0", RECENT_GATE_YEARS)
    print(f"gbm-2.8.0 門檻（2021-2025 前 20 名多賺，對 gbm-2.7.0）：{check}", flush=True)
    if not check["passed"]:
        return []
    output = []
    for name, factors in (("機器學習集成（模型 L，近年加權）", {"ml_gbm_l": 1.0}),
                          ("模型 L＋深度學習前一成", {"ml_gbm_l": 1.0, "ml_deep2_top": 1.0})):
        output += [DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、持有 20 天", factors=factors, check="weekly",
                             industry_cap=0.3),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors=factors, check="weekly",
                             industry_cap=0.3, hold="trend", min_hold=0),
                   DailyRule(name=f"{name}：前 20 名、同產業最多 3 成、每週決策、不設最短持有", factors=factors, check="weekly",
                             industry_cap=0.3, min_hold=0)]
    return output


def j_deep_batch() -> list[DailyRule]:
    """2026-10-22 (research_method §7「模型 J＋深度學習放進最強的框架」): model J with the deep model's ranking (each half)
    in the four strongest deep rules' own frames (HOLDER_FRAME_RULES: money by predicted drop, their fill time, holding
    and top) — #6485 (the two in the plain cost-aware frame) had 3,246 萬 with a drawdown 12 points shallower than the
    deep model alone there."""
    from quant_platform.research.holding import style_of
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    timing = {"same": "當天盤後", "next": "隔天收盤", "open": "隔天開盤"}
    output = []
    for trial in HOLDER_FRAME_RULES:
        base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
        spec = base.canonical()
        name = (f"模型 J＋深度學習前一成（#{trial} 的設定、前 {base.top} 名、{timing.get(spec.get('execution', 'same'))}成交）"
                f"｜持有：{style_of(spec) or '固定持有 20 天'}")
        output.append(DailyRule.model_validate({**base.model_dump(), "name": name,
                                                "factors": {**base.factors, "ml_gbm_j": 1.0}}))
    return output


# 2026-10-22 (盤中成交時機研究; research_method §7「開盤賣、收盤買」, written before the run): the strongest single
# rules (the frontier's and the most money's) with execution "split" — the same rule otherwise; rules that differ only
# in their fill time become one.
SPLIT_RULES = (6090, 5983, 6093, 4941, 5050, 6485, 6483, 6139, 5271, 4415)


def split_batch() -> list[DailyRule]:
    from quant_platform.research.holding import style_of
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    output, seen = [], set()
    for trial in SPLIT_RULES:
        base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
        key = execution_key(base.canonical())
        if key in seen:
            continue
        seen.add(key)
        stem = base.name.split("｜持有：")[0]
        for word in ("＋隔天收盤成交", "＋隔天開盤成交", "＋當天盤後成交"):
            stem = stem.replace(word, "")
        suffix = f"＋開盤賣、收盤買（#{trial}）｜持有：{style_of(base.canonical()) or '固定持有 20 天'}"
        output.append(DailyRule.model_validate({**base.model_dump(), "execution": "split",
                                                "name": stem[: 80 - len(suffix)] + suffix}))
    return output


def deep27_batch() -> list[DailyRule]:
    """2026-10-22 (集保因子第五版; research_method §7): dl-2.7.0 (dl-2.1.0 with model I's features) — only past its
    registered gate against dl-2.1.0 — in the four strongest deep rules' own frames (HOLDER_FRAME_RULES)."""
    from quant_platform.research.holding import style_of
    from quant_platform.research.model_deep2 import gate
    from quant_platform.research.registry import TrialRegistry

    check = gate(Path("instance") / "research" / "models", "dl-2.7.0")
    print(f"dl-2.7.0 門檻（2016-2020 前 20 名多賺，對 dl-2.1.0）：{check}", flush=True)
    if not check.get("passed"):
        return []
    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    timing = {"same": "當天盤後", "next": "隔天收盤", "open": "隔天開盤"}
    output = []
    for trial in HOLDER_FRAME_RULES:
        base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
        spec = base.canonical()
        name = (f"深度學習（含集保特徵）前一成（#{trial} 的設定、前 {base.top} 名、{timing.get(spec.get('execution', 'same'))}成交）"
                f"｜持有：{style_of(spec) or '固定持有 20 天'}")
        factors = {("ml_deep2_holders" if factor == "ml_deep2_top" else factor): weight
                   for factor, weight in base.factors.items()}
        output.append(DailyRule.model_validate({**base.model_dump(), "name": name, "factors": factors}))
    return output


def tech_deep_batch() -> list[DailyRule]:
    """2026-10-20 (使用者：技術分析機器人有沒有在優化？): the technical robot's third version, dl-2.5.0 (dl-2.1.0 on prices
    and volumes only) — only past its registered gate (the development years' top-20 gain at least the technical
    ensemble gbm-2.1.0's, four of five years at +0.6% or more) — in #4913's and #4941's frames. Each passes if it is a
    T0 候選 (high-risk or not) with more money than #2090, the best purely technical one (research_method §7)."""
    from quant_platform.research.model_deep2 import gate

    check = gate(Path("instance") / "research" / "models", "dl-2.5.0")
    print(f"dl-2.5.0 門檻（2016-2020 前 20 名多賺，對 gbm-2.1.0）：{check}", flush=True)
    if not check.get("passed"):
        return []
    common = {"check": "weekly", "keep": 3, "min_hold": 0, "industry_cap": 0.3, "switching": "cost1"}
    return [DailyRule(name="技術分析機器人第三版（只看價量的深度學習）：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股",
                      factors={"ml_tech_deep": 1.0}, **common),
            DailyRule(name="技術分析機器人第三版（只看價量的深度學習）：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股、依預測下跌機率配置＋漲過目標 2 倍賣回",
                      factors={"ml_tech_deep": 1.0}, weighting="inverse_risk", trim_above=2.0, **common)]


def tech_deep4_batch() -> list[DailyRule]:
    """2026-10-28 (research_method §7「技術分析機器人第四版」, written before the run): dl-2.5.1 (dl-2.5.0 as it was)
    gated on 2021-2025 — its top-20 gain at least gbm-2.1.0's and four of five years at +0.6% or more — in the third
    version's frame, in the three holding styles."""
    from quant_platform.research.model_deep2 import gate

    check = gate(Path("instance") / "research" / "models", "dl-2.5.1")
    print(f"dl-2.5.1 門檻（2021-2025 前 20 名多賺，對 gbm-2.1.0）：{check}", flush=True)
    if not check.get("passed"):
        return []
    common = {"check": "weekly", "keep": 3, "industry_cap": 0.3, "switching": "cost1"}
    name = "技術分析機器人第四版（只看價量的深度學習）：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股"
    return [DailyRule(name=f"{name}、持有 20 天", factors={"ml_tech_deep_r": 1.0}, **common),
            DailyRule(name=f"{name}、月線上續抱", factors={"ml_tech_deep_r": 1.0}, hold="trend", min_hold=0, **common),
            DailyRule(name=f"{name}、不設最短持有", factors={"ml_tech_deep_r": 1.0}, min_hold=0, **common)]


# 2026-10-29: #7339's settings (the deep model's best frame) — the second-opinion rules change only the score
DEEP_TOP10_FRAME = {"top": 10, "check": "weekly", "keep": 3, "min_hold": 20, "industry_cap": 0.3, "weighting": "inverse_risk",
                    "switching": "cost1", "execution": "split", "eligibility": "entry", "trim_above": 2.0}
HOLD_STYLES = (("持有 20 天", {}), ("月線上續抱", {"hold": "trend", "min_hold": 0}), ("不設最短持有", {"min_hold": 0}))


def tech_second_batch() -> list[DailyRule]:
    """2026-10-29 (research_method §7「技術分析機器人第五版」, written before the run): #7339's frame scored by the deep
    model's top tenth (dl-2.1.0) and the price-and-volume robot (dl-2.5.1) half each (their ranks averaged), in the three
    holding styles; and the same frame on dl-2.1.0 alone in each style (the comparison; a registered one is found)."""
    stem = "前 10 名、同產業最多 3 成、每週決策、前 30 名內續抱、看成本才換股、選股條件只管買進"
    output = []
    for style, fields in HOLD_STYLES:
        output.append(DailyRule(name=f"深度學習第二版＋技術機器人第二意見：{stem}｜持有：{style}",
                                factors={"ml_deep2_top": 1.0, "ml_tech_deep_r": 1.0}, **{**DEEP_TOP10_FRAME, **fields}))
        output.append(DailyRule(name=f"深度學習第二版・前一成：{stem}｜持有：{style}", factors={"ml_deep2_top": 1.0},
                                **{**DEEP_TOP10_FRAME, **fields}))
    return output


def tech_veto_batch() -> list[DailyRule]:
    """2026-10-29 (research_method §7「技術分析機器人第六版」, written before the run): #7339's frame on dl-2.1.0 as it is,
    leaving out the fifth the price-and-volume robot (dl-2.5.1) ranks lowest (exclude "x1"), in the three holding styles;
    compared with the same frame without the veto (#7339 and the two registered on 10-29)."""
    stem = "前 10 名、同產業最多 3 成、每週、前 30 名內續抱、看成本才換股、只管買進"
    return [DailyRule(name=f"深度學習前一成・不買技術機器人最不看好的五分之一：{stem}｜持有：{style}",
                      factors={"ml_deep2_top": 1.0}, exclude="x1", **{**DEEP_TOP10_FRAME, **fields})
            for style, fields in HOLD_STYLES]


REGATED_FACTORS = {"dl-2.0.1": "ml_deep2_r", "dl-2.2.1": "ml_deep2_wide_r", "dl-2.4.1": "ml_deep2_riskadj_r",
                   "dl-2.7.1": "ml_deep2_holders_r", "dl-3.0.1": "ml_deep3_r"}


def deep_regate_batch() -> list[DailyRule]:
    """2026-10-28 (research_method §7「深度學習舊版本用 2021～2025 重判」, written before the run): each version the
    2016-2020 gate stopped, retrained as it was and gated on 2021-2025 by its own registered yardstick (the plain gate
    or D3's margin), in the deep model's frame (the technical robot's fourth version's), the three holding styles."""
    from quant_platform.research.model_deep2 import gate

    output = []
    common = {"check": "weekly", "keep": 3, "industry_cap": 0.3, "switching": "cost1"}
    for version, factor in REGATED_FACTORS.items():
        check = gate(Path("instance") / "research" / "models", version)
        print(f"{version} 門檻（2021-2025）：{check}", flush=True)
        if not check.get("passed"):
            continue
        name = f"{MODEL_FACTORS[factor].split('（')[0]}（{version}）：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股"
        output += [DailyRule(name=f"{name}、持有 20 天", factors={factor: 1.0}, **common),
                   DailyRule(name=f"{name}、月線上續抱", factors={factor: 1.0}, hold="trend", min_hold=0, **common),
                   DailyRule(name=f"{name}、不設最短持有", factors={factor: 1.0}, min_hold=0, **common)]
    return output


LARGE_FACTORS = {"dl-5.0.0": "ml_deep5", "dl-5.1.0": "ml_deep5_wide"}


PRETRAINED_FACTORS = {"dl-6.0.0": "ml_deep6"}
FINE_FACTORS = {"dl-5.2.0": "ml_deep5_fine"}


def deep_fine_batch() -> list[DailyRule]:
    """2026-11-27 (docs/research/results.md「深度學習第五版之二：一輪之內就停」, written before the run): the version
    past its gate, the same three rules as ``deep_large_batch``."""
    return deep_large_batch(FINE_FACTORS)


def deep_pre_batch() -> list[DailyRule]:
    """2026-11-27 (docs/research/results.md「深度學習第六版：先預訓練再學選股」, written before the run): the
    pretrained version past its gate, the same three rules as ``deep_large_batch``."""
    return deep_large_batch(PRETRAINED_FACTORS)


def deep_large_batch(factors: dict[str, str] | None = None) -> list[DailyRule]:
    """2026-11-26 (docs/research/results.md「深度學習第五版：大型 Transformer」, written before the run): each large
    version past its gate (gate_check_d3 against dl-2.1.0, 2021-2025) in the deep model's frame, the three holding
    styles — as ``deep_regate_batch``."""
    from quant_platform.research.model_deep2 import gate

    output = []
    common = {"check": "weekly", "keep": 3, "industry_cap": 0.3, "switching": "cost1"}
    for version, factor in (factors or LARGE_FACTORS).items():
        check = gate(Path("instance") / "research" / "models", version)
        print(f"{version} 門檻（2021-2025）：{check}", flush=True)
        if not check.get("passed"):
            continue
        name = f"{MODEL_FACTORS[factor].split('（')[0]}（{version}）：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股"
        output += [DailyRule(name=f"{name}、持有 20 天", factors={factor: 1.0}, **common),
                   DailyRule(name=f"{name}、月線上續抱", factors={factor: 1.0}, hold="trend", min_hold=0, **common),
                   DailyRule(name=f"{name}、不設最短持有", factors={factor: 1.0}, min_hold=0, **common)]
    return output


def model_h_batch() -> list[DailyRule]:
    """2026-10-20 (使用者：持續優化每一個策略): gbm-2.3.0 (model H: model G with the insiders' notices and the buyback
    programs) — only if its development years' top-20 gain is at least gbm-2.2.0's (registered, research_method §7) —
    in model G's two frames: the cost-aware switching one (#4914) and the trend-hold one."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models", "gbm-2.3.0", "gbm-2.2.0")
    print(f"gbm-2.3.0 門檻（2016-2020 前 20 名多賺，對 gbm-2.2.0）：{check}", flush=True)
    if not check["passed"]:
        return []
    return [DailyRule(name="機器學習集成（模型 H）：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股",
                      factors={"ml_gbm_h": 1.0}, check="weekly", keep=3, min_hold=0, industry_cap=0.3, switching="cost1"),
            DailyRule(name="機器學習集成（模型 H）：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors={"ml_gbm_h": 1.0},
                      check="weekly", industry_cap=0.3, hold="trend", min_hold=0)]


def model_i_batch() -> list[DailyRule]:
    """2026-10-22 (集保因子第四版; research_method §7): gbm-2.5.0 (model I: model H with the holder brackets) — only if
    its development years' top-20 gain is at least gbm-2.3.0's — in model H's two frames, and with the deep model's
    ranking (each half)."""
    from quant_platform.research.model_ensemble import gate

    check = gate(Path("instance") / "research" / "models", "gbm-2.5.0", "gbm-2.3.0")
    print(f"gbm-2.5.0 門檻（2016-2020 前 20 名多賺，對 gbm-2.3.0）：{check}", flush=True)
    if not check["passed"]:
        return []
    return [DailyRule(name="機器學習集成（模型 I）：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股",
                      factors={"ml_gbm_i": 1.0}, check="weekly", keep=3, min_hold=0, industry_cap=0.3, switching="cost1"),
            DailyRule(name="機器學習集成（模型 I）：前 20 名、同產業最多 3 成、每週決策、月線上續抱", factors={"ml_gbm_i": 1.0},
                      check="weekly", industry_cap=0.3, hold="trend", min_hold=0),
            DailyRule(name="模型 I＋深度學習前一成：前 20 名、同產業最多 3 成、每週決策、前 60 名內續抱、看成本才換股",
                      factors={"ml_gbm_i": 1.0, "ml_deep2_top": 1.0}, check="weekly", keep=3, min_hold=0, industry_cap=0.3,
                      switching="cost1")]


def cost_switch_batch() -> list[DailyRule]:
    """2026-10-12: cost-aware switching on the two consensus frames that passed — the T0 consensus top 20
    (#2272) and the development-period consensus top 40 (#2275); each is one new trial."""
    common = {"check": "weekly", "keep": 3, "min_hold": 20, "industry_cap": 0.3, "switching": "cost1"}
    return [
        DailyRule(name="T0 共識清單（25 個 T0 候選投票）：前 20 名、同產業最多 3 成、每週決策、看成本才換股",
                  factors={"t0_consensus": 1.0}, top=20, **common),
        DailyRule(name="開發期共識清單（180 個搜尋最後名單投票）：前 40 名、同產業最多 3 成、每週決策、看成本才換股",
                  factors={"dev_consensus": 1.0}, top=40, **common),
    ]


def tech_model_batch() -> list[DailyRule]:
    """2026-10-13 (技術分析機器人第二版，第一步): the technical ensemble's top 20, weekly — passes only if it
    also beats #2090 (52-week high + RSI + MACD, the best purely technical T0 candidate) on the same account."""
    return [DailyRule(name="技術模型（只用價量技術因子的集成）：前 20 名、同產業最多 3 成、每週決策",
                      factors={"ml_tech_ens": 1.0}, check="weekly", industry_cap=0.3)]


def min_hold_batch() -> list[DailyRule]:
    """2026-10-13 (使用者：為什麼限制 20 個交易日才賣？要執行賣出策略怎麼辦): the four best rules with no
    minimum holding — a holding is sold as soon as it leaves the keep zone (top 3 × N), as it already is the
    moment it stops being eligible. The 20 sessions were the new design's default, never compared."""
    from quant_platform.research.consensus_members import MEMBERS_V1

    specs = {trial: spec for trial, _name, spec in MEMBERS_V1}
    rules = [consensus_batch()[0], dev_consensus_batch()[1], DailyRule.model_validate(specs[2107]),
             DailyRule.model_validate(specs[2168])]
    return [rule.model_copy(update={"min_hold": 0, "name": (rule.name + "、不設最短持有")[:80]}) for rule in rules]


def rerun_batch() -> list:
    """2026-10-13: every 100%-stock rule rated T0 候選 or T1 today, run again by engine 1.3.0 (the market's price
    limits, a refused order decided again the next session) — the same rules, new trials of their input."""
    import json as _json
    from pathlib import Path as _Path

    from quant_platform.research.blend import parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry

    research = _Path("instance") / "research"
    latest = {}
    for record in TrialRegistry(research / "trials.jsonl").records():
        if record.kind == "candidate" and record.period == "recent" and                 not str(record.metrics.get("engine", "")).startswith(("daily-1.3", "daily-1.4")):
            latest[record.spec_hash] = record          # the tiers as rated before the market's rules: a fixed set
    rules = []
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        if tier(record.metrics)[0] not in ("T0 候選", "T0 候選（高風險）", "T1"):
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if uses_0050(spec):
            continue
        rule = parse_spec(spec)
        if getattr(rule, "kind", None) == "blend" and len(rule.sleeves) > 4:
            continue                           # the 17-way equal blend: 437 orders a month, not a strategy
        rules.append(rule)
    return rules


def rerun131_batch() -> list:
    """2026-10-13 evening: the same 64 rules on engine 1.3.1 (an unsold delisted holding is worthless), each
    three ways (使用者：超過 20 天才賣是策略，不是限制；還在漲就留著): the fixed 20-session
    minimum as chosen, no minimum, and hold "trend" (kept while above its 20-session average, sold once below)."""
    import json as _json
    from pathlib import Path as _Path

    from quant_platform.research.blend import parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry

    base = rerun_batch()
    known = {rule.rule_hash for rule in base}
    research = _Path("instance") / "research"
    scanned = {}                              # the new-factor scan's finalists, first run on 1.3.0 only
    for record in TrialRegistry(research / "trials.jsonl").records():
        if record.kind == "candidate" and record.period == "recent" and record.metrics.get("engine") == "daily-1.3.0"                 and record.spec_hash not in known and record.spec_hash not in scanned:
            try:
                spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            except (OSError, ValueError, KeyError):
                continue
            if not uses_0050(spec):
                scanned[record.spec_hash] = parse_spec(spec)
    output = []
    for rule in base + list(scanned.values()):
        output.append(rule)
        if getattr(rule, "kind", None) == "blend":
            continue
        if rule.min_hold and rule.rule_hash in known:
            output.append(rule.model_copy(update={"min_hold": 0, "name": (rule.name + "、不設最短持有")[:80]}))
        output.append(DailyRule.model_validate({**rule.model_dump(), "hold": "trend",
                                                "name": (rule.name + "、月線上續抱")[:80]}))
    unique: dict[str, object] = {}
    for rule in output:                      # a rule already without a minimum is in the set once
        unique.setdefault(rule.rule_hash, rule)
    return list(unique.values())


def rerun_models_batch() -> list:
    """2026-10-14 (使用者：上面的制度有沒有修正到所有策略，包含機器學習、RL): every rule with a trained model's score,
    the technical robot, the learned exit, or a blend of rules (the RL allocations among them) not already in
    ``rerun131_batch``, run again on engine 1.4.0 — whole shares, dividends as paid, the turnover cap."""
    import json as _json
    from pathlib import Path as _Path

    from quant_platform.research.blend import parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry

    research = _Path("instance") / "research"
    known = {rule.rule_hash for rule in rerun131_batch()}
    from quant_platform.research.registry import newest

    latest = newest(TrialRegistry(research / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent")
    learned = set(MODEL_FACTORS) | set(TECH_FACTORS)
    rules = []
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        if record.spec_hash in known:
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if uses_0050(spec):
            continue
        blend = spec.get("kind") == "blend" or "sleeves" in spec
        if not (blend or spec.get("exit_model", "none") != "none" or set(spec.get("factors") or {}) & learned):
            continue
        rule = parse_spec(spec)
        if blend and len(rule.sleeves) > 4:
            continue
        rules.append(rule)
    return rules


def factor_momentum_batch() -> list:
    """2026-10-14: one rule on factor momentum — the five factors with the best realised record of the last year,
    the top 20, at most 3 in 10 from one industry, decided weekly, holding by the trend. Nothing is tuned: the
    record's window, horizon and the five come from the literature (research/factor_timing.py)."""
    return [DailyRule(name="因子動能：最近一年最強的 5 個因子、前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"factor_momentum": 1.0}, top=20, check="weekly", industry_cap=0.3, hold="trend")]


def robot2_batch() -> list:
    """2026-10-14: the technical robot 2.0 and its two yardsticks, one rule each, otherwise the same: the top 20,
    at most 3 in 10 from one industry, decided weekly, holding by the trend."""
    common = {"top": 20, "check": "weekly", "industry_cap": 0.3, "hold": "trend"}
    return [DailyRule(name="技術 RL 機器人 2.0：20 個技術因子的權重由機器人決定、前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rl_timing": 1.0}, **common),
            DailyRule(name="20 個技術因子平均：前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"tech_equal": 1.0}, **common),
            DailyRule(name="技術因子動能：最近一年最強的 5 個技術因子、前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"tech_momentum": 1.0}, **common)]


def robot21_batch() -> list:
    """2026-10-14: the robot 2.1 over every factor and model score, and its yardstick (all of them alike); the same
    rule otherwise as robot2_batch."""
    common = {"top": 20, "check": "weekly", "industry_cap": 0.3, "hold": "trend"}
    return [DailyRule(name="RL 機器人 2.1：全部因子與模型分數的權重由機器人決定、前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rl_all": 1.0}, **common),
            DailyRule(name="全部因子與模型分數平均：前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"all_equal": 1.0}, **common)]


def robot30_batch() -> list:
    """2026-10-16: the robot 3.0 over the eight blocks and its yardstick (the eight alike); the same rule otherwise as
    robot2_batch."""
    common = {"top": 20, "check": "weekly", "industry_cap": 0.3, "hold": "trend"}
    return [DailyRule(name="RL 機器人 3.0：8 個強訊號區塊的權重由機器人決定、前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rl_blocks": 1.0}, **common),
            DailyRule(name="8 個強訊號區塊平均：前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"block_equal": 1.0}, **common)]


def robot32_batch() -> list:
    """2026-10-20 (使用者：RL 你還有沒有在優化？): the robot 3.2 (rl_timing.SLOTS_32) and its yardstick, the same rule
    otherwise as robot31_batch. Registered (research_method §7): it passes if it beats its yardstick in both periods and
    is a T0 候選 (high-risk or not)."""
    common = {"top": 20, "check": "weekly", "industry_cap": 0.3, "hold": "trend"}
    return [DailyRule(name="RL 機器人 3.2：逐年挑選的 9 個槽位（含深度學習與跌市穩）由機器人決定權重、前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rl_rolling32": 1.0}, **common),
            DailyRule(name="逐年挑選的 9 個槽位（含深度學習與跌市穩）平均：前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rolling32_equal": 1.0}, **common)]


def robot34_batch() -> list:
    """2026-10-20 (使用者：RL 負責什麼): the robot 3.4 deciding only the three roles' weights (rl_timing.SLOTS_34:
    attack, trend factors, defence) and its yardstick, the three alike; the same rule otherwise as robot32_batch.
    Registered (research_method §7): it passes if it beats its yardstick in both periods and is a T0 候選."""
    common = {"top": 20, "check": "weekly", "industry_cap": 0.3, "hold": "trend"}
    return [DailyRule(name="RL 機器人 3.4：攻守三角色（深度學習進攻、趨勢因子、跌市穩防守）的權重由機器人決定、前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rl_rolling34": 1.0}, **common),
            DailyRule(name="攻守三角色平均（深度學習進攻、趨勢因子、跌市穩防守）：前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rolling34_equal": 1.0}, **common)]


def robot33_batch() -> list:
    """2026-10-20: the robot 3.3 (3.2 with the years before its first test year held by the slots alike) and its
    yardstick; registered (research_method §7) as 3.2: beat the yardstick in both periods and be a T0 候選."""
    common = {"top": 20, "check": "weekly", "industry_cap": 0.3, "hold": "trend"}
    return [DailyRule(name="RL 機器人 3.3：9 個逐年槽位由機器人決定權重（沒有紀錄的年份用平均）、前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rl_rolling33": 1.0}, **common),
            DailyRule(name="9 個逐年槽位平均（2015-06 起）：前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rolling33_equal": 1.0}, **common)]


def robot35_batch() -> list:
    """2026-10-23 (使用者：策略類別有用新的付費資料做訓練嗎、有去做重新的優化嗎): the robot 3.5 (rl_timing.SLOTS_35: 3.3's
    slots with the holders and margin-and-loans slots and models I and J) and its yardstick, the same rule otherwise as
    robot33_batch. Registered (research_method §7「RL 機器人 3.5」): it passes if it beats its yardstick in both periods
    and is a T0 候選; the paid data helped if it also ends above 3.3's robot with a drawdown at most 2 points deeper."""
    common = {"top": 20, "check": "weekly", "industry_cap": 0.3, "hold": "trend"}
    return [DailyRule(name="RL 機器人 3.5：11 個逐年槽位（加集保籌碼、融資與借貸、模型 I／J）由機器人決定權重、前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rl_rolling35": 1.0}, **common),
            DailyRule(name="11 個逐年槽位平均（含集保籌碼、融資與借貸，2015-06 起）：前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rolling35_equal": 1.0}, **common)]


# 2026-10-24 (使用者：2020 年後交易方式不一樣；每個時期同樣的策略是否還適用 — research_method §7「深度學習一年一訓與每月重訓
#各半」, written before the run): the yearly deep model and the monthly one averaged (each scores the stock; the rule ranks
# the mean of their percentiles) in the frontier's three richest frames.
DEEP_BLEND_FRAMES = (6490, 6491, 6773)


def deep_monthly_half_batch() -> list[DailyRule]:
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    from quant_platform.research.holding import style_of

    output = []
    for trial in DEEP_BLEND_FRAMES:
        base = DailyRule.model_validate(_json_load(research / "reports" / records[trial].report_file)["spec"])
        veto = f"・{VETO_WORDS[base.exclude]}" if base.exclude in VETO_WORDS else ""
        name = (f"深度學習一年一訓＋每月重訓各半{veto}（#{trial} 的設定、前 {base.top} 名、開盤賣、收盤買）"
                f"｜持有：{style_of(base.canonical()) or '固定持有 20 天'}")
        output.append(DailyRule.model_validate({**base.model_dump(), "factors": {"ml_deep2_top": 0.5, "ml_deep2_monthly": 0.5},
                                                "name": name}))
    return output


def robot35_styles_batch() -> list:
    """2026-10-24 (AGENTS.md：研究新規則時三種持有方式都要比 — 3.5 had only 月線上續抱): the robot 3.5 and its yardstick in
    the three holding styles, sold at the next open and bought at the next close (the robots' best frame). Registered
    (research_method §7「RL 機器人 3.5」): a style passes if its robot beats the same style's yardstick in both periods and
    is a T0 候選."""
    output = []
    for base in robot35_batch():
        stem = base.name.split("、月線上續抱")[0]
        for style, update in HOLDING_STYLES:
            suffix = f"＋開盤賣、收盤買｜持有：{style}"
            output.append(DailyRule.model_validate({**base.model_dump(), **update, "execution": "split",
                                                    "name": stem[: 80 - len(suffix)] + suffix}))
    return output


# 2026-10-23 (使用者：策略類別有用新的付費資料做訓練嗎 — the dashboard: the trend family uses none, the robots almost
# none): the paid vetoes on the trend family's eight passing rules (fewer holders: h2; margin near a call: m1) and on
# the robot family's six richest passing rules (h2). Registered (research_method §7「付費資料否決補到趨勢與 RL」): each
# passes if it ends above its own rule with a drawdown at most 2 points deeper.
PAID_VETO_TREND = (6599, 6594, 6280, 6268, 4789, 4790, 6624, 5797)
PAID_VETO_ROBOTS = (6542, 6534, 6135, 6136, 5173, 6640)


BEAR_GUARDS = {
    "taiex_200": ("加權指數跌破 200 日均線就不持股", {"market_filter": "taiex_200"}),
    "taiex_200s": ("加權指數跌破下彎的 200 日均線才不持股", {"market_filter": "taiex_200s"}),
    "taiex_half": ("加權指數跌破 200 日均線就減碼一半", {"vol_scale": "taiex_half"}),
    # 2026-11-27 (SMC 第五版): the index's own SMC structure as the switch
    "taiex_smc": ("加權指數日線結構轉空就不持股（SMC）", {"market_filter": "taiex_smc"}),
    "smc_half": ("加權指數日線結構轉空就減碼一半（SMC）", {"vol_scale": "smc_half"}),
    # 2026-12-07 (空頭防護第十七版): the half guard that waits for the stay below the average to last
    "taiex_half5": ("加權指數連續 5 天收在 200 日均線下才減碼一半", {"vol_scale": "taiex_half5"}),
    "taiex_half10": ("加權指數連續 10 天收在 200 日均線下才減碼一半", {"vol_scale": "taiex_half10"}),
    # 2026-12-07 (空頭防護第十八版): waiting 5 sessions, or the US overheating
    "us_hot_half5": ("大盤連續 5 天收在 200 日均線下或美國景氣過熱才減碼一半", {"vol_scale": "us_hot_half5"}),
}


# The stress test's 20 strategies (stress-20261024-190336.json), fixed: the second half of the first run read
# stress.chosen after the first half's rules had joined the pool and got another list (19 missed, 2 doubled).
BEAR_GUARD_ORIGINS = (6490, 6090, 6773, 6774, 7024, 6784, 6903, 6491, 6979, 7091, 6885, 7047, 6896, 6890, 5054, 7144,
                      6139, 7102, 6599, 6642)


def bear_guard_batch() -> list:
    """2026-10-24 (research_method §7「空頭減碼第二版」, written before the run): the stress test's 20 strategies
    (BEAR_GUARD_ORIGINS), each with each of BEAR_GUARDS (a blend: every sleeve) — all 60 graded the usual way on
    2015-06 onwards; none is picked by its 2008 result. Settings registered already (under any name) are left out."""
    import json as _json

    from quant_platform.research.blend import parse_spec
    from quant_platform.research.holding import style_of
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = TrialRegistry(research / "trials.jsonl").records()
    by_trial = {record.trial_id: record for record in records}
    registered = {record.spec_hash for record in records}
    output = []
    for trial in BEAR_GUARD_ORIGINS:
        record = by_trial[trial]
        spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        item = {"trial": trial, "name": record.spec_name}
        for word, fields in BEAR_GUARDS.values():
            blend = spec.get("kind") == "blend"
            tail = f"・{word}（#{item['trial']}）" + ("" if blend else f"｜持有：{style_of(spec) or '固定持有 20 天'}")
            stem = str(spec.get("name") or item["name"]).split("｜")[0]
            name = stem[:max(4, 80 - len(tail) - 1)] + ("…" if len(stem) > 80 - len(tail) - 1 else "") + tail
            if blend:
                sleeves = [{**sleeve, "rule": {**sleeve["rule"], **fields}} for sleeve in spec["sleeves"]]
                rule = parse_spec({**spec, "sleeves": sleeves, "name": name})
            else:
                rule = DailyRule.model_validate({**spec, **fields, "name": name})
            if rule.rule_hash not in registered:
                output.append(rule)
    return output


# 2026-10-25 (research_method §7「空頭減碼第三版」, written before the run): each family's five richest passing
# 100%-stock rules outside BEAR_GUARD_ORIGINS on the 2015-06 track, fixed by number (picked 10/25 00:25)
BEAR_HALF_WIDE = (6759, 6760, 6665, 6365, 6741, 6786, 6783, 6775, 6498, 5983, 6504, 6510, 6505, 6512, 4589, 5122, 6516,
                  6503, 5106, 6540, 6542, 6897, 6534, 7128, 6847, 6575, 6535, 5052, 5237, 6553, 7120, 6594, 7121, 6280,
                  7122)
BEAR_STAGED = ("加權指數跌破 200 日均線減碼一半、比一年高點低 20% 就不持股", {"vol_scale": "taiex_staged"})


def _guarded(trials: tuple[int, ...], guards: list[tuple[str, dict]]) -> list:
    """The rules ``trials`` with each guard (a blend: every sleeve), named after the original; settings registered
    already (under any name) are left out."""
    import json as _json

    from quant_platform.research.blend import parse_spec
    from quant_platform.research.holding import style_of
    from quant_platform.research.registry import TrialRegistry

    research = Path("instance") / "research"
    records = TrialRegistry(research / "trials.jsonl").records()
    by_trial = {record.trial_id: record for record in records}
    registered = {record.spec_hash for record in records}
    output = []
    for trial in trials:
        record = by_trial[trial]
        spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        for word, fields in guards:
            blend = spec.get("kind") == "blend"
            tail = f"・{word}（#{trial}）" + ("" if blend else f"｜持有：{style_of(spec) or '固定持有 20 天'}")
            stem = str(spec.get("name") or record.spec_name).split("｜")[0]
            name = stem[:max(4, 80 - len(tail) - 1)] + ("…" if len(stem) > 80 - len(tail) - 1 else "") + tail
            if blend:
                sleeves = [{**sleeve, "rule": {**sleeve["rule"], **fields}} for sleeve in spec["sleeves"]]
                rule = parse_spec({**spec, "sleeves": sleeves, "name": name})
            else:
                rule = DailyRule.model_validate({**spec, **fields, "name": name})
            if rule.rule_hash not in registered:
                output.append(rule)
    return output


NO_HALF_TWINS = ("halftwins", "bearguard", "entryonly", "band")   # batches whose passing rules get no half twin (variants of fixed rules)


def half_twins(rules: list, registered: set[str]) -> list:
    """2026-10-25 (research_method §7「空頭減碼第三版」, its judgement met: 35 rules of seven families kept 78% of the
    money and 34 fell less in 0050's worst fall): a batch's passing rules again with the half guard (vol_scale
    "taiex_half"; a blend: every sleeve) — not a rule that keeps 0050, already scales its stocks or filters by the
    market, or whose settings are ``registered``."""
    from quant_platform.research.blend import parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.holding import style_of

    word, fields = BEAR_GUARDS["taiex_half"]
    output, seen = [], set(registered)
    for rule in rules:
        spec = rule.canonical()
        blend = spec.get("kind") == "blend"
        inner = [sleeve.get("rule") or {} for sleeve in spec.get("sleeves") or []] if blend else [spec]
        if uses_0050(spec) or any(item.get("vol_scale", "none") != "none" or item.get("market_filter", "none") != "none"
                                  for item in inner):
            continue
        tail = f"・{word}" + ("" if blend else f"｜持有：{style_of(spec) or '固定持有 20 天'}")
        stem = rule.name.split("｜")[0]
        name = stem[:max(4, 80 - len(tail) - 1)] + ("…" if len(stem) > 80 - len(tail) - 1 else "") + tail
        if blend:
            twin = parse_spec({**spec, "name": name,
                               "sleeves": [{**sleeve, "rule": {**sleeve["rule"], **fields}} for sleeve in spec["sleeves"]]})
        else:
            twin = DailyRule.model_validate({**spec, **fields, "name": name})
        if twin.rule_hash not in seen:
            seen.add(twin.rule_hash)
            output.append(twin)
    return output


BEAR_RISK = [("大盤跌破年線時不買也賣掉深度風險最高的股票", {"risk_veto": "dl1m"}),
             ("大盤跌破年線時減碼一半、並賣掉深度風險最高的股票", {"risk_veto": "dl1m", "vol_scale": "taiex_half"})]


BEAR_RISK_HALF = ("深度風險模型看全市場風險偏高時減碼一半", {"vol_scale": "risk_half"})


def bear_guard5_batch() -> list:
    """2026-10-25 (research_method §7「空頭防護第五版」, written before the run): the half guard timed by the deep risk
    model instead of TAIEX's 200-session line, on BEAR_GUARD_ORIGINS — graded the usual way."""
    return _guarded(BEAR_GUARD_ORIGINS, [BEAR_RISK_HALF])


def bear_guard4_batch() -> list:
    """2026-10-25 (research_method §7「空頭防護第四版」, written before the run): the deep risk model's veto only below
    the 200-session average, alone and with the half guard, on BEAR_GUARD_ORIGINS — graded the usual way."""
    return _guarded(BEAR_GUARD_ORIGINS, BEAR_RISK)


def grade_half_twins(rules: list, base, registry, reports_dir: Path, costs, data, fp, fingerprint: str, cache: dict,
                     stamp: str | None, label: str, job=None) -> list[dict[str, object]]:
    """2026-10-25: a search's passing ``rules`` (scan, scan-large) get their half-guard twins graded right after, as
    every `daily --name` batch does (half_twins); recorded as the search's source in the pool."""
    from quant_platform.research.pool import record_sources

    twins = half_twins(rules, {record.spec_hash for record in registry.records()})
    if twins:
        record_sources(Path(reports_dir).parent, twins, label)
    output = []
    for number, twin in enumerate(twins):
        if job:
            job.update(current=f"減碼一半版本（{number + 1}／{len(twins)}）：{twin.name}", force=True)
        record, report = run_trial(twin, base, registry, reports_dir, costs, data, fp, fingerprint, cache, stamp)
        output.append({"trial_id": record.trial_id, "name": twin.name, "tier": tier(record.metrics)[0],
                       "full_excess": report["full_period_excess"], "drawdown": report["strategy"]["max_drawdown"]})
    return output


ENTRY_ONLY = ("選股條件只管買進", {"eligibility": "entry"})


def entry_only_batch() -> list:
    """2026-10-26 (research_method §7「選股條件只管買進」, written before the run; found in the forward audit: 1,187 of the
    forced sales were stocks whose 20-session turnover hovered at the 20,000,000 line — bought one week, sold the next):
    the 55 fixed rules (BEAR_GUARD_ORIGINS, BEAR_HALF_WIDE) with eligibility "entry" — the price, turnover and history
    lines decide the buys only; a holding leaves by its rule's own exit. Graded the usual way."""
    return _guarded(BEAR_GUARD_ORIGINS + BEAR_HALF_WIDE, [ENTRY_ONLY])


BAND = ("選股條件緩衝七成", {"eligibility": "band"})


# 2026-10-28 (空頭防護第六版, research_method §7, written before the run): below TAIEX's 200-session average, rank by
# defensive factors — (1) quality and low volatility from the literature (low 60-session volatility, gross margin, low
# debt); (2) the factors of the platform's steadiest rule in falls (#4547: foreign holding, 52-week-high count,
# dividend raise, the technical model)
BEAR_DEFENSIVE = [("大盤跌破 200 日均線改選低波動、高毛利、低負債", {"bear_factors": {"low_volatility_60": 1.0, "gross_margin": 1.0,
                                                                         "low_debt": 1.0}}),
                  ("大盤跌破 200 日均線改選跌市穩的股票", {"bear_factors": {"foreign_holding": 1.0, "high_52w_count_60": 1.0,
                                                                     "dividend_raise": 1.0, "ml_tech_ens": 1.0}})]


BEAR_VOL = ("大盤跌破 200 日均線依大盤波動減碼（最多一半）", {"vol_scale": "taiex_vol"})


BEAR_TREND = ("大盤跌破 200 日均線減碼一半、1 個月與 3 個月趨勢轉正就回補", {"vol_scale": "taiex_trend"})
BEAR_DRAWDOWN = ("大盤跌破 200 日均線減碼一半＋帳戶離高點越遠持股越少（跌 30% 不持股）", {"vol_scale": "own_drawdown"})
BEAR_OWN_TREND = ("大盤跌破 200 日均線減碼一半＋規則自己比一年前賠錢再減一半", {"vol_scale": "own_trend"})
BEAR_OWN_EXCESS = ("大盤跌破 200 日均線減碼一半＋規則一年來輸 0050 再減一半", {"vol_scale": "own_excess"})
TREND_SPANS = (20, 60)          # sessions: TAIEX's 1- and 3-month trends (the 12-month one is the 200-session line)


def bear10_batch() -> list:
    """2026-10-28 (空頭防護第十版, written before the run): the 55 fixed rules with the half guard and half again while
    the rule's own half-guarded account is below where it was a year before (BEAR_OWN_TREND). Graded the usual way;
    compared with the half guard of the same rules."""
    return _guarded(BEAR_GUARD_ORIGINS + BEAR_HALF_WIDE, [BEAR_OWN_TREND])


BEAR_US_HOT = [("大盤跌破 200 日均線或美國景氣過熱就減碼一半", {"vol_scale": "us_hot_half"}),
               ("大盤跌破 200 日均線減碼一半、美國景氣又過熱再減一半", {"vol_scale": "us_hot_quarter"})]


def bear14_batch() -> list:
    """2026-11-22 (docs/research/results.md「空頭防護第十四版」, written before the run; the paper trial passed its 98%):
    the 55 fixed rules with the half guard and the US overheating condition, two ways (BEAR_US_HOT). Graded the usual
    way; compared with the half guard of the same rules."""
    return _guarded(BEAR_GUARD_ORIGINS + BEAR_HALF_WIDE, BEAR_US_HOT)


US_HOT_SAMPLE = 300


def us_hot_twin(spec: dict, trial: int):
    """The rule ``spec`` (one with the half guard) with the guard "us_hot_half" instead, nothing else changed."""
    from quant_platform.research.holding import style_of

    word = BEAR_US_HOT[0][0]
    tail = f"・{word}（#{trial}）｜持有：{style_of(spec) or '固定持有 20 天'}"
    stem = str(spec.get("name") or "").split("｜")[0].split("・加權指數跌破 200 日均線就減碼一半")[0]
    name = stem[:max(4, 80 - len(tail) - 1)] + ("…" if len(stem) > 80 - len(tail) - 1 else "") + tail
    return DailyRule.model_validate({**spec, **BEAR_US_HOT[0][1], "name": name})


def us_hot_sample(items: list[tuple[int, str, dict]], registered: set[str], count: int = US_HOT_SAMPLE) -> list:
    """``count`` of the (trial, rule hash, spec) drawn by the SHA-256 of the rule hash — a draw that reads no result
    and can be made again — each as its us_hot_half twin; a twin whose settings are registered is left out."""
    import hashlib

    drawn = sorted(items, key=lambda item: hashlib.sha256(item[1].encode()).hexdigest())[:count]
    output = []
    for trial, _hash, spec in drawn:
        twin = us_hot_twin(spec, trial)
        if twin.rule_hash not in registered:
            output.append(twin)
    return output


def us_hot_twins_sample() -> list:
    """2026-11-28 (docs/research/results.md「空頭防護第十五版」, written before the run): the US-overheating guard
    passed on 55 fixed rules (bear14); here on US_HOT_SAMPLE of the latest passing single rules that carry the half
    guard, each against its own original."""
    import json as _json

    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    records = TrialRegistry(research / "trials.jsonl").records()
    latest = newest(records, lambda record: record.kind == "candidate" and record.period == "recent")
    items = []
    for record in latest.values():
        if tier(record.metrics or {})[0] not in PASSING_TIERS:
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if spec.get("kind") != "blend" and spec.get("vol_scale") == "taiex_half":
            items.append((record.trial_id, record.spec_hash, spec))
    return us_hot_sample(items, set())


def wait_twin(spec: dict, trial: int, guard: str):
    """The rule ``spec`` (one with the half guard) with the waiting guard ``guard`` instead, nothing else changed."""
    from quant_platform.research.holding import style_of

    word, fields = BEAR_GUARDS[guard]
    tail = f"・{word}（#{trial}）｜持有：{style_of(spec) or '固定持有 20 天'}"
    stem = str(spec.get("name") or "").split("｜")[0].split("・加權指數跌破 200 日均線就減碼一半")[0]
    name = stem[:max(4, 80 - len(tail) - 1)] + ("…" if len(stem) > 80 - len(tail) - 1 else "") + tail
    return DailyRule.model_validate({**spec, **fields, "name": name})


def wait_twins_sample() -> list:
    """2026-12-07 (docs/research/results.md「空頭防護第十七版」, written before the run): US_HOT_SAMPLE of the latest
    passing single rules with the half guard whose result runs to RECENT_END, drawn as bear15's were (the SHA-256 of
    the rule hash: no result read), each with the guard waiting 5 and 10 sessions, against its own original."""
    import hashlib
    import json as _json

    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    latest = newest(TrialRegistry(research / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent")
    items = []
    for record in latest.values():
        if tier(record.metrics or {})[0] not in PASSING_TIERS or (record.metrics or {}).get("end") != RECENT_END.isoformat():
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if spec.get("kind") != "blend" and spec.get("vol_scale") == "taiex_half":
            items.append((record.trial_id, record.spec_hash, spec))
    drawn = sorted(items, key=lambda item: hashlib.sha256(item[1].encode()).hexdigest())[:US_HOT_SAMPLE]
    return [wait_twin(spec, trial, guard) for trial, _hash, spec in drawn for guard in MARKET_WAIT]


def us_hot_wait_twin(spec: dict, trial: int):
    """The rule ``spec`` (one with the guard "us_hot_half") with "us_hot_half5" instead, nothing else changed."""
    from quant_platform.research.holding import style_of

    word, fields = BEAR_GUARDS["us_hot_half5"]
    tail = f"・{word}（#{trial}）｜持有：{style_of(spec) or '固定持有 20 天'}"
    stem = str(spec.get("name") or "").split("｜")[0].split("・" + BEAR_US_HOT[0][0])[0]
    name = stem[:max(4, 80 - len(tail) - 1)] + ("…" if len(stem) > 80 - len(tail) - 1 else "") + tail
    return DailyRule.model_validate({**spec, **fields, "name": name})


def us_hot_wait_sample() -> list:
    """2026-12-07 (docs/research/results.md「空頭防護第十八版」, written before the run): US_HOT_SAMPLE of the latest
    passing single rules with the guard "us_hot_half" whose result runs to RECENT_END, drawn by the SHA-256 of the
    rule hash (no result read), each with the line part waiting 5 sessions, against its own original."""
    import hashlib
    import json as _json

    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    latest = newest(TrialRegistry(research / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent")
    items = []
    for record in latest.values():
        if tier(record.metrics or {})[0] not in PASSING_TIERS or (record.metrics or {}).get("end") != RECENT_END.isoformat():
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if spec.get("kind") != "blend" and spec.get("vol_scale") == "us_hot_half":
            items.append((record.trial_id, record.spec_hash, spec))
    drawn = sorted(items, key=lambda item: hashlib.sha256(item[1].encode()).hexdigest())[:US_HOT_SAMPLE]
    return [us_hot_wait_twin(spec, trial) for trial, _hash, spec in drawn]


NO_DEEP_FACTOR = "ml_deep2_top"
NO_DEEP_WORD = "拿掉深度學習前一成"


def no_deep_twin(spec: dict, trial: int):
    """The rule ``spec`` without the factor NO_DEEP_FACTOR (the other factors' weights as they are), nothing else
    changed; None when it has no other factor."""
    from quant_platform.research.holding import style_of

    rest = {name: weight for name, weight in (spec.get("factors") or {}).items() if name != NO_DEEP_FACTOR}
    if not rest or len(rest) == len(spec.get("factors") or {}):
        return None
    tail = f"・{NO_DEEP_WORD}（#{trial}）｜持有：{style_of(spec) or '固定持有 20 天'}"
    stem = str(spec.get("name") or "").split("｜")[0].replace("＋深度模型2前一成", "").replace("深度模型2前一成＋", "")
    name = stem[:max(4, 80 - len(tail) - 1)] + ("…" if len(stem) > 80 - len(tail) - 1 else "") + tail
    return DailyRule.model_validate({**spec, "factors": rest, "name": name})


def no_deep_sample() -> list:
    """2026-12-07 (docs/research/results.md「拿掉深度學習前一成」, written before the run): US_HOT_SAMPLE of the latest
    passing single rules that use NO_DEEP_FACTOR with other factors and whose result runs to RECENT_END, drawn by the
    SHA-256 of the rule hash (no result read), each without that factor, against its own original. A twin whose
    settings are already registered is left out (its result is there)."""
    import hashlib
    import json as _json

    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    records = TrialRegistry(research / "trials.jsonl").records()
    registered = {record.spec_hash for record in records}
    latest = newest(records, lambda record: record.kind == "candidate" and record.period == "recent")
    items = []
    for record in latest.values():
        if tier(record.metrics or {})[0] not in PASSING_TIERS or (record.metrics or {}).get("end") != RECENT_END.isoformat():
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        factors = spec.get("factors") or {}
        if spec.get("kind") == "blend" or NO_DEEP_FACTOR not in factors or len(factors) < 2:
            continue
        if spec.get("vol_scale") in (*MARKET_WAIT, "us_hot_half5"):     # 12/07's own waiting-guard twins: not drawn
            continue
        twin = no_deep_twin(spec, record.trial_id)
        if twin is not None and twin.rule_hash not in registered:
            items.append((record.spec_hash, twin))
    drawn = sorted(items, key=lambda item: hashlib.sha256(item[0].encode()).hexdigest())[:US_HOT_SAMPLE]
    return [twin for _hash, twin in drawn]


HOT_VETO_COUNT = 150          # exclude "q1" / "q1b": this many of the most-traded listed common stocks
HOT_VETOES = ("q1", "q1b")    # "q1b": only on the sessions TAIEX closes below its 200-session average
HOT_ONLY = "q2"               # 2026-12-10: the opposite — a new buy only among those stocks; a holding keeps its rules
# 2026-12-07 17:38: the batch was stopped for memory after 97 pairs. A restart has to run the same 300: the draw
# reads the register as it was when the batch first drew (16:09), so what was registered since — its own twins,
# nodeep's — does not move it (build/check_hotveto_draw.py: the 97 pairs done are its first 97, in order)
HOT_VETO_DRAWN = "2026-12-07T16:09:30"


def _common_stock(symbol: str) -> bool:
    """A listed common stock's code: four digits, not an ETF's (00…)."""
    code = str(symbol).split(".")[0]
    return len(code) == 4 and code.isdigit() and not code.startswith("00")


def hot_veto_twin(spec: dict, trial: int, veto: str):
    """The rule ``spec`` (one without a veto) with the veto ``veto``, nothing else changed."""
    from quant_platform.research.holding import style_of

    tail = f"・{VETO_WORDS[veto]}（#{trial}）｜持有：{style_of(spec) or '固定持有 20 天'}"
    stem = str(spec.get("name") or "").split("｜")[0]
    name = stem[:max(4, 80 - len(tail) - 1)] + ("…" if len(stem) > 80 - len(tail) - 1 else "") + tail
    return DailyRule.model_validate({**spec, "exclude": veto, "name": name})


def hot_veto_sample() -> list:
    """2026-12-07 (docs/research/results.md「不買成交值前 150 大」, written before the run): US_HOT_SAMPLE of the latest
    passing single rules without a veto whose result runs to RECENT_END, drawn by the SHA-256 of the rule hash (no
    result read), each with the veto "q1" and "q1b", against its own original. The waiting-guard twins of 12/07 are
    not drawn. The register is read as it was at HOT_VETO_DRAWN, so a restart draws the same pairs (the ones already
    registered are found again, not computed)."""
    import hashlib
    import json as _json

    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    records = [record for record in TrialRegistry(research / "trials.jsonl").records() if record.created_at < HOT_VETO_DRAWN]
    latest = newest(records, lambda record: record.kind == "candidate" and record.period == "recent")
    items = []
    for record in latest.values():
        if tier(record.metrics or {})[0] not in PASSING_TIERS or (record.metrics or {}).get("end") != RECENT_END.isoformat():
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if spec.get("kind") == "blend" or spec.get("exclude", "none") != "none":
            continue
        if spec.get("vol_scale") in (*MARKET_WAIT, "us_hot_half5"):
            continue
        items.append((record.spec_hash, [hot_veto_twin(spec, record.trial_id, veto) for veto in HOT_VETOES]))
    drawn = sorted(items, key=lambda item: hashlib.sha256(item[0].encode()).hexdigest())[:US_HOT_SAMPLE]
    return [twin for _hash, twins in drawn for twin in twins]


def hot_only_sample() -> list:
    """2026-12-10 (docs/research/results.md「新買的只從成交值前 150 大裡挑」, written before the run): the same draw
    as hot_veto_sample (the register as it was at HOT_VETO_DRAWN, so the same 300 originals), each with the veto
    HOT_ONLY, against its own original."""
    import hashlib
    import json as _json

    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    records = [record for record in TrialRegistry(research / "trials.jsonl").records() if record.created_at < HOT_VETO_DRAWN]
    latest = newest(records, lambda record: record.kind == "candidate" and record.period == "recent")
    items = []
    for record in latest.values():
        if tier(record.metrics or {})[0] not in PASSING_TIERS or (record.metrics or {}).get("end") != RECENT_END.isoformat():
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if spec.get("kind") == "blend" or spec.get("exclude", "none") != "none":
            continue
        if spec.get("vol_scale") in (*MARKET_WAIT, "us_hot_half5"):
            continue
        items.append((record.spec_hash, hot_veto_twin(spec, record.trial_id, HOT_ONLY)))
    drawn = sorted(items, key=lambda item: hashlib.sha256(item[0].encode()).hexdigest())[:US_HOT_SAMPLE]
    return [twin for _hash, twin in drawn]


SMOOTH_SESSIONS = 5           # smooth_twin: the option's one earlier use (10/07); not searched
SMOOTH_DRAWN = "2026-12-11T09:00:00"


def drawn_originals(before: str, skip: int, take: int, allowed) -> list[tuple[dict, int]]:
    """(spec, trial) of ``take`` passing single rules after the first ``skip``, in the SHA-256 order of their rule
    hashes (no result read): the latest results to RECENT_END in the register as it was at ``before``, so a restart
    draws the same ones; ``allowed(spec)`` says which settings belong to the question."""
    import hashlib
    import json as _json

    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    records = [record for record in TrialRegistry(research / "trials.jsonl").records() if record.created_at < before]
    latest = newest(records, lambda record: record.kind == "candidate" and record.period == "recent")
    found = []
    for record in latest.values():
        if tier(record.metrics or {})[0] not in PASSING_TIERS or (record.metrics or {}).get("end") != RECENT_END.isoformat():
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if spec.get("kind") != "blend" and allowed(spec):
            found.append((record.spec_hash, spec, record.trial_id))
    found.sort(key=lambda item: hashlib.sha256(item[0].encode()).hexdigest())
    return [(spec, trial) for _hash, spec, trial in found[skip:skip + take]]


def smooth_twin(spec: dict, trial: int):
    """The rule ``spec`` ranking on each factor's average over the last SMOOTH_SESSIONS sessions, nothing else changed."""
    from quant_platform.research.holding import style_of

    tail = f"・分數取近 {SMOOTH_SESSIONS} 日平均（#{trial}）｜持有：{style_of(spec) or '固定持有 20 天'}"
    stem = str(spec.get("name") or "").split("｜")[0]
    name = stem[:max(4, 80 - len(tail) - 1)] + ("…" if len(stem) > 80 - len(tail) - 1 else "") + tail
    return DailyRule.model_validate({**spec, "smooth": SMOOTH_SESSIONS, "name": name})


def smooth_sample() -> list:
    """2026-12-11 (docs/research/results.md「分數取近 5 日平均」, written before the run): US_HOT_SAMPLE passing single
    rules without a smoothing, a veto or a market-value limit — the ones after the 300 the batches of 12/07-12/10 used —
    each ranking on the five-session average, against its own original."""
    def allowed(spec: dict) -> bool:
        return (not spec.get("smooth") and spec.get("exclude", "none") == "none" and not spec.get("large_caps")
                and spec.get("vol_scale") not in (*MARKET_WAIT, "us_hot_half5"))

    return [smooth_twin(spec, trial) for spec, trial in drawn_originals(SMOOTH_DRAWN, US_HOT_SAMPLE, US_HOT_SAMPLE, allowed)]


FIVE_DAYS_DRAWN = "2026-12-11T12:00:00"


def five_days_batch() -> list:
    """2026-12-11 (docs/research/results.md「選手池每組訊號最好的每週規則改成分五份」, written before the run): of the
    passing weekly single rules, for each set of signals (factors and their weights) the one whose account from 2020-10
    to RECENT_END ended with the most money, as one account in five parts deciding on different weekdays
    (blend.five_days), the richest first. Not a rule reading paid tables that stopped."""
    from pathlib import Path as _Path

    from quant_platform.research.blend import five_days
    from quant_platform.research.pool import pool_view
    from quant_platform.research.registry import TrialRegistry

    def allowed(spec: dict) -> bool:
        return (spec.get("check") == "weekly" and not spec.get("check_day") and not spec.get("free") and not spec.get("core")
                and spec.get("universe", "twse") == "twse")

    research = _Path("instance") / "research"
    stopped = {row["spec_hash"] for row in pool_view(research)["daily"] if row.get("stale_data")}
    records = {record.trial_id: record for record in TrialRegistry(research / "trials.jsonl").records()}
    best: dict[tuple, tuple[float, int, dict]] = {}
    for spec, trial in drawn_originals(FIVE_DAYS_DRAWN, 0, len(records), allowed):
        metrics = records[trial].metrics or {}
        if records[trial].spec_hash in stopped:
            continue
        money = metrics.get("since_2020_sold_value") or metrics.get("since_2020_final_value") or 0.0
        key = tuple(sorted(spec["factors"].items()))
        if key not in best or (money, -trial) > best[key][:2]:
            best[key] = (money, -trial, spec)
    return [five_days(DailyRule.model_validate(spec), -number)
            for _money, number, spec in sorted(best.values(), key=lambda item: item[:2], reverse=True)]


LARGE_CAP_COUNT = 150         # large_cap_twin: the picks come from this many of the largest listed stocks


def large_cap_twin(spec: dict, trial: int):
    """The rule ``spec`` picking only among the LARGE_CAP_COUNT largest listed stocks by market value (``large_caps``:
    the picks still get equal amounts), nothing else changed."""
    from quant_platform.research.holding import style_of

    tail = f"・只在市值前 {LARGE_CAP_COUNT} 大裡挑（#{trial}）｜持有：{style_of(spec) or '固定持有 20 天'}"
    stem = str(spec.get("name") or "").split("｜")[0]
    name = stem[:max(4, 80 - len(tail) - 1)] + ("…" if len(stem) > 80 - len(tail) - 1 else "") + tail
    return DailyRule.model_validate({**spec, "large_caps": LARGE_CAP_COUNT, "name": name})


def large_cap_sample() -> list:
    """2026-12-07 (docs/research/results.md「只在市值前 150 大裡挑」, written before the run): drawn the way
    hot_veto_sample draws — the register as it was at HOT_VETO_DRAWN, the latest passing single rules without a veto
    whose result runs to RECENT_END, by the SHA-256 of the rule hash (no result read), US_HOT_SAMPLE of them — leaving
    out a rule already limited by market value; each with ``large_caps``, against its own original."""
    import hashlib
    import json as _json

    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    records = [record for record in TrialRegistry(research / "trials.jsonl").records() if record.created_at < HOT_VETO_DRAWN]
    latest = newest(records, lambda record: record.kind == "candidate" and record.period == "recent")
    items = []
    for record in latest.values():
        if tier(record.metrics or {})[0] not in PASSING_TIERS or (record.metrics or {}).get("end") != RECENT_END.isoformat():
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if spec.get("kind") == "blend" or spec.get("exclude", "none") != "none" or spec.get("large_caps"):
            continue
        if spec.get("vol_scale") in (*MARKET_WAIT, "us_hot_half5"):
            continue
        items.append((record.spec_hash, large_cap_twin(spec, record.trial_id)))
    drawn = sorted(items, key=lambda item: hashlib.sha256(item[0].encode()).hexdigest())[:US_HOT_SAMPLE]
    return [twin for _hash, twin in drawn]


def us_hot_twins_rest() -> list:
    """2026-12-04 (docs/research/results.md「空頭防護第十六版」, written before the run): the same twin for every other
    latest passing single rule with the half guard — the sample of bear15 passed; a twin whose settings are registered
    (bear14's, bear15's) is left out. Run after the pool is at RECENT_END, so each twin has its original's result over
    the same days."""
    import json as _json

    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    latest = newest(TrialRegistry(research / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent")
    items = []
    for record in latest.values():
        if tier(record.metrics or {})[0] not in PASSING_TIERS or (record.metrics or {}).get("end") != RECENT_END.isoformat():
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if spec.get("kind") != "blend" and spec.get("vol_scale") == "taiex_half":
            items.append((record.trial_id, record.spec_hash, spec))
    return us_hot_sample(items, set(latest), count=len(items))


def bear11_batch() -> list:
    """2026-10-29 (空頭防護第十一版, written before the run): the 55 fixed rules with the half guard and half again while
    the rule's own half-guarded account fell behind 0050 (the same money) over the last year (BEAR_OWN_EXCESS). Graded
    the usual way; compared with the half guard of the same rules."""
    return _guarded(BEAR_GUARD_ORIGINS + BEAR_HALF_WIDE, [BEAR_OWN_EXCESS])


def bear9_batch() -> list:
    """2026-10-28 (空頭防護第九版, written before the run): the 55 fixed rules with the half guard and the account's own
    drawdown control (BEAR_DRAWDOWN). Graded the usual way; compared with the half guard of the same rules."""
    return _guarded(BEAR_GUARD_ORIGINS + BEAR_HALF_WIDE, [BEAR_DRAWDOWN])


def bear8_batch() -> list:
    """2026-10-28 (空頭防護第八版, written before the run): the 55 fixed rules with the half cut below TAIEX's 200-session
    line taken back a quarter at a time as its 20- and 60-session returns turn positive (BEAR_TREND). Graded the usual
    way; compared with the half guard of the same rules."""
    return _guarded(BEAR_GUARD_ORIGINS + BEAR_HALF_WIDE, [BEAR_TREND])


MODEL_M_ALONE = (9408, 9410, 9411)    # model M alone, the three holding styles (T2: the 3-year windows)


def model_m_half_batch() -> list:
    """2026-10-28 (research_method §7「模型 M」next step, written before the run): model M alone with the half guard —
    its three rules missed T0 only on the 3-year windows since 2020-11, which the 2022 bear market sits in."""
    return _guarded(MODEL_M_ALONE, [BEAR_GUARDS["taiex_half"]])


def bear7_batch() -> list:
    """2026-10-28 (空頭防護第七版, written before the run): the 55 fixed rules with the volatility-scaled cut below
    TAIEX's 200-session line (BEAR_VOL). Graded the usual way; compared with the half guard of the same rules."""
    return _guarded(BEAR_GUARD_ORIGINS + BEAR_HALF_WIDE, [BEAR_VOL])


def bear6_batch() -> list:
    """2026-10-28 (空頭防護第六版; 使用者：最強的空頭的策略呢): the 55 fixed rules with each defensive ranking below
    TAIEX's 200-session line (BEAR_DEFENSIVE; a blend: every sleeve). Graded the usual way."""
    return _guarded(BEAR_GUARD_ORIGINS + BEAR_HALF_WIDE, BEAR_DEFENSIVE)


def band_batch() -> list:
    """2026-10-27 (research_method §7「選股條件的緩衝」, written before the run; the next version of ENTRY_ONLY, whose low-
    turnover holdings rode to the rule's exit and sometimes fell further): the same 55 rules with eligibility "band" —
    a holding is forced out only under 70% of the price and turnover lines, a buy needs the full lines (the buffer
    zones of index providers; Novy-Marx & Velikov 2016's buy/hold spread). Graded the usual way."""
    return _guarded(BEAR_GUARD_ORIGINS + BEAR_HALF_WIDE, [BAND])


def bear_guard3_batch() -> list:
    """2026-10-25 (research_method §7「空頭減碼第三版」, written before the run): the half guard on BEAR_HALF_WIDE, and
    the staged guard on BEAR_GUARD_ORIGINS — graded the usual way on 2015-06 onwards."""
    return _guarded(BEAR_HALF_WIDE, [BEAR_GUARDS["taiex_half"]]) + _guarded(BEAR_GUARD_ORIGINS, [BEAR_STAGED])


def paid_veto_batch() -> list[DailyRule]:
    return _veto_rules([(trial, "h2") for trial in PAID_VETO_TREND] + [(trial, "m1") for trial in PAID_VETO_TREND]
                       + [(trial, "h2") for trial in PAID_VETO_ROBOTS])


def robot31_batch() -> list:
    """2026-10-16: the robot 3.1 (each year's slot factors chosen before the year) and its yardstick; the same rule
    otherwise as robot30_batch."""
    common = {"top": 20, "check": "weekly", "industry_cap": 0.3, "hold": "trend"}
    return [DailyRule(name="RL 機器人 3.1：逐年挑選的 8 個槽位由機器人決定權重、前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rl_rolling": 1.0}, **common),
            DailyRule(name="逐年挑選的 8 個槽位平均：前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rolling_equal": 1.0}, **common)]


def strongest_rules(count: int = 8) -> list:
    """The ``count`` strongest 100%-stock T0 candidates by final value (each rule's newest-engine run), as rules."""
    import json as _json
    from pathlib import Path as _Path

    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = _Path("instance") / "research"
    latest = newest(TrialRegistry(research / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent"
                    and str((record.metrics or {}).get("engine", "")).startswith("daily-"))
    picked = []
    for record in latest.values():
        if tier(record.metrics or {})[0] != "T0 候選":
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            base = DailyRule.model_validate(spec)
        except (OSError, ValueError, KeyError):
            continue                                  # a blend or an older spec
        if uses_0050(spec) or base.free or getattr(base, "risk_veto", "none") != "none" or base.execution != "same":
            continue
        picked.append(((record.metrics or {}).get("final_value") or 0, base))
    return [base for _value, base in sorted(picked, key=lambda item: -item[0])[:count]]


# 2026-11-02 (research_method §7「結果完全相同的規則」; 使用者 10/31：你帳面數字都一樣是怎樣): settings that cannot
# change one trade of the rule they are put on, by their own definition — such a run registers a twin of the rule
# without them (421 rules of the pool were twins to the yuan)
BELOW_LINE_SCALES = ("taiex_half", "taiex_staged", "taiex_vol", "taiex_trend")


def inert_reason(rule) -> str | None:
    """Why a setting of ``rule`` can never act (None when every setting can): a winner kept above its 20-session
    average on a rule that already keeps every holding above it (hold "trend"); a cut below TAIEX's 200-session
    average on a rule that already holds nothing there (market_filter "taiex_200")."""
    if getattr(rule, "kind", None) == "blend":
        return None
    if getattr(rule, "winner_hold", 0) and getattr(rule, "hold", "days") == "trend":
        return "贏家續抱：月線上續抱的規則本來就留著月線上的持股"
    if getattr(rule, "market_filter", "none") == "taiex_200" and getattr(rule, "vol_scale", "none") in BELOW_LINE_SCALES:
        return "減碼只在加權指數跌破 200 日均線時作用，但這個規則那時已經不持股"
    return None


def drop_inert(rules: list) -> tuple[list, list]:
    """``rules`` without the ones whose setting cannot act, and those with the reason (printed, not run)."""
    idle = [(rule, inert_reason(rule)) for rule in rules if inert_reason(rule)]
    return [rule for rule in rules if not inert_reason(rule)], idle


def _variant(base, word: str, **update):
    name = f"{base.name[: 79 - len(word) - 1]}＋{word}"
    return DailyRule.model_validate({**base.model_dump(), "name": name, **update})


def risk_batch() -> list:
    """2026-10-16 (使用者：深度學習能不能輔助這些策略？): the eight strongest 100%-stock T0 candidates each with the deep
    risk overlay — "dl1" (no buy among the riskiest tenth) and "dl1x" (and sell a holding in the riskiest twentieth) —
    only past the risk model's registered gate (research/model_risk.py)."""
    from pathlib import Path as _Path

    from quant_platform.research.model_risk import gate as risk_gate

    check = risk_gate(_Path("instance") / "research" / "models")
    print(f"dl-risk-1.0.0 門檻（2016-2020 大跌 AUC 比波動對照高 0.02）：{check}", flush=True)
    if not check["passed"]:
        return []
    rules = []
    for base in strongest_rules(8):
        rules.append(_variant(base, "深度風險不買最高一成", risk_veto="dl1"))
        rules.append(_variant(base, "深度風險不買最高一成、持股進最高 5% 就賣", risk_veto="dl1x"))
    return rules


def timing_batch() -> list:
    """2026-10-16 (使用者：除了盤後，盤前或盤中買會不會比較好？要怎樣的購買時機): the eight strongest T0 candidates with
    the other two fills the daily data can test — the next session's closing auction and its opening auction
    (the rules themselves fill in the same day's after-hours sessions). Intraday timing needs intraday data."""
    rules = []
    for base in strongest_rules(8):
        rules.append(_variant(base, "隔天收盤成交", execution="next"))
        rules.append(_variant(base, "隔天開盤成交", execution="open"))
    return rules


def worst_batch() -> list:
    """2026-10-16 (使用者：訓練一個賠最多的模型，反著做的趣味): the same envelope as the robots' rules with the signal
    turned around — the reverse robot, model F's lowest, the eight blocks' lowest. Registered like any rule (T3 is the
    expected grade); they show how much the signals know about losers."""
    common = {"top": 20, "check": "weekly", "industry_cap": 0.3, "hold": "trend"}
    return [DailyRule(name="反向 RL 機器人（學著賠最多）：8 個區塊、前 20 名、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"rl_worst": 1.0}, **common),
            DailyRule(name="反向：模型 F 分數最低的 20 檔、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"ml_gbm_ens": -1.0}, **common),
            DailyRule(name="反向：8 個強訊號區塊平均最低的 20 檔、同產業最多 3 成、每週決策、月線上續抱",
                      factors={"block_equal": -1.0}, **common)]


def robot40_batch() -> list:
    """2026-10-16: the robot 4.0 — every session its own weights for every stock and for cash (a free rule: only
    the exchange's rules, the costs and the turnover cap apply)."""
    return [DailyRule(name="RL 機器人 4.0：每天自己決定買哪些、各多少、留多少現金（只受交易所規則限制）",
                      factors={"rl_free": 1.0}, free=True)]


def robot41_batch() -> list:
    """2026-10-16: the robot 4.1 — 4.0 trained in the owner's account (money, minimum fees, whole shares)."""
    return [DailyRule(name="RL 機器人 4.1：每天自己決定買哪些、各多少、留多少現金（訓練帳戶＝30 萬＋每月 1 萬、最低手續費、整股）",
                      factors={"rl_free41": 1.0}, free=True)]


def pool_sweep_batch() -> list:
    """2026-11-22 (docs/research/results.md「選手池的結果重算不出來」第二次): every rule of the pool (reproduce_check.pool:
    the latest result of each 100%-stock rule on this engine) asked for again. A rule whose inputs are what they were
    when it was registered is found, not run (``record_trial``); one whose input changed since — a model retrained,
    a table revised, an input declared only now — is run and its new result becomes the pool's. Run every Sunday
    before the reproduce check, which then finds only what no input declares."""
    from quant_platform.research import reproduce_check

    return [rule for _record, rule in reproduce_check.pool(Path("instance") / "research")]


def guard_origins_batch() -> list:
    """2026-11-22: the 55 fixed rules of the bear-guard trials and their half-guard versions, as registered — asked for
    again before bear14's pairs are read (a version run today against a half guard registered before an input changed
    compares two different inputs)."""
    from quant_platform.research.blend import parse_spec
    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    records = TrialRegistry(research / "trials.jsonl").records()
    by_trial = {record.trial_id: record for record in records}
    latest = {record.spec_hash: record for record in newest(
        records, lambda record: record.kind == "candidate" and record.period == "recent").values()}
    fields = BEAR_GUARDS["taiex_half"][1]
    output, seen = [], set()
    for trial in BEAR_GUARD_ORIGINS + BEAR_HALF_WIDE:
        spec = _json_load(research / "reports" / by_trial[trial].report_file)["spec"]
        if spec.get("kind") == "blend":
            half = parse_spec({**spec, "sleeves": [{**sleeve, "rule": {**sleeve["rule"], **fields}}
                                                   for sleeve in spec["sleeves"]]})
        else:
            half = DailyRule.model_validate({**spec, **fields})
        for rule in (parse_spec(spec), half):
            record = latest.get(rule.rule_hash)
            if record is None or rule.rule_hash in seen:
                continue
            seen.add(rule.rule_hash)
            output.append(parse_spec(_json_load(research / "reports" / record.report_file)["spec"]))   # its registered name
    return output


def rerun_all_batch() -> list:
    """2026-10-14 夜: every 100%-stock daily rule and blend whose latest result is in the registry, run again on engine
    1.4.1 (the retrained models) — none left on an older engine. Rules holding 0050 (NO_0050) and the 17-way blend
    are left out."""
    import json as _json
    from pathlib import Path as _Path

    from quant_platform.research.blend import parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry

    research = _Path("instance") / "research"
    from quant_platform.research.registry import newest

    latest = newest(TrialRegistry(research / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent")
    rules = []
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        if (record.metrics or {}).get("engine") == ENGINE_VERSION:
            continue                            # 2026-10-15: already on this engine (e.g. tonight's scan finalists)
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if uses_0050(spec):
            continue
        try:
            rule = parse_spec(spec)
        except ValueError:
            continue
        if getattr(rule, "kind", None) == "blend" and len(rule.sleeves) > 4:
            continue
        rules.append(rule)
    return rules


def rerun_half(part: int) -> list:
    """2026-10-28 (engine 1.6.0 on 10/31): rerun_all_batch split in two by the rule's hash (its last hex digit even or
    odd) — stable while the other half registers its results, unlike a split by position in the list."""
    return [rule for rule in rerun_all_batch() if int(rule.rule_hash[-1], 16) % 2 == part]


def behind_month(items: list[tuple[int, str, str]], end: str) -> list[int]:
    """Trials whose result ends on another day than ``end``, the passing tiers first, then by number.
    ``items``: (trial, the result's end, its tier)."""
    late = [(tier_name not in PASSING_TIERS, trial) for trial, ended, tier_name in items if ended != end]
    return [trial for _later, trial in sorted(late)]


def month_end_batch() -> list:
    """2026-12-04 (RECENT_END moved from 9/30 to 10/31, three days late): every 100%-stock rule and blend whose latest
    result ends before RECENT_END, run to it — the rules that pass first, so a stop leaves the ones the lists and the
    comparisons read done. New inputs (the fingerprints are cut at RECENT_END), so new trials; one already run to it is
    left out, so the batch can be started again. Rules holding 0050 and blends of more than four are left out, as
    ``rerun_all_batch`` does."""
    from quant_platform.research.blend import parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = Path("instance") / "research"
    latest = newest(TrialRegistry(research / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent")
    by_trial = {record.trial_id: record for record in latest.values()}
    items = []
    for record in by_trial.values():
        try:
            grade = tier(record.metrics)[0]
        except (KeyError, TypeError, ValueError):
            grade = ""
        items.append((record.trial_id, str((record.metrics or {}).get("end")), grade))
    rules = []
    for trial in behind_month(items, RECENT_END.isoformat()):
        try:
            spec = _json_load(research / "reports" / by_trial[trial].report_file)["spec"]
            if uses_0050(spec):
                continue
            rule = parse_spec(spec)
        except (OSError, ValueError, KeyError):
            continue
        if getattr(rule, "kind", None) == "blend" and len(rule.sleeves) > 4:
            continue
        rules.append(rule)
    return rules


def month_end_half(part: int) -> list:
    """``month_end_batch`` split in two by the rule's hash, as ``rerun_half``."""
    return [rule for rule in month_end_batch() if int(rule.rule_hash[-1], 16) % 2 == part]


def branchfix_batch() -> list:
    """2026-11-19: every latest 100%-stock rule and blend reading LEAK_20261119, run again once the branch signals are
    rebuilt with the coverage known at the time and models K, L, M, O, P and Q are retrained (new inputs: new trials)."""
    return _reading(LEAK_20261119)


def leakfix_batch() -> list:
    return _reading(LEAK_20261026)


def _reading(names) -> list:
    """2026-10-26 (the leak check: block_volume_20 knew whether a stock would ever have a block trade; model J
    learned from it, the robot 3.5 reads model J): every latest 100%-stock rule and blend reading them, run again
    with the fixed factor, model J and the robot 3.5 retrained (new inputs, so new trials)."""
    import json as _json
    from pathlib import Path as _Path

    from quant_platform.research.blend import parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = _Path("instance") / "research"
    latest = newest(TrialRegistry(research / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent")
    rules = []
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if uses_0050(spec) or not reads_any(spec, names):
            continue
        try:
            rules.append(parse_spec(spec))
        except ValueError:
            continue
    return rules


def all_half_twins() -> list:
    """2026-10-27: the half-guard twin (vol_scale "taiex_half") of every latest 100%-stock rule in a passing tier that
    has none — the twins began with the 10/25 batches and the daily batches left 高風險 out; 1,119 were missing."""
    import json as _json
    from pathlib import Path as _Path

    from quant_platform.research.blend import parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = _Path("instance") / "research"
    records = TrialRegistry(research / "trials.jsonl").records()
    latest = newest(records, lambda record: record.kind == "candidate" and record.period == "recent")
    rules = []
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        if tier(record.metrics or {})[0] not in PASSING_TIERS:
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            rule = parse_spec(spec)
        except (OSError, ValueError, KeyError):
            continue
        if not uses_0050(spec):
            rules.append(rule)
    return half_twins(rules, {record.spec_hash for record in records})


SURPRISE_SWAP = ("eps_growth", "eps_surprise", "盈餘成長換成盈餘驚喜")


def swap_factor(rule, old: str, new: str, word: str):
    """``rule`` (a daily rule or a blend: every sleeve) with factor ``old`` read as ``new`` at the same weight, named
    with ``word``; None when it does not read ``old``."""
    from quant_platform.research.blend import parse_spec
    from quant_platform.research.holding import style_of

    spec = rule.canonical()
    blend = spec.get("kind") == "blend"
    inner = [sleeve.get("rule") or {} for sleeve in spec.get("sleeves") or []] if blend else [spec]
    if not any(old in (item.get("factors") or {}) for item in inner):
        return None

    def swapped(item: dict) -> dict:
        return {**item, "factors": {(new if name == old else name): weight for name, weight in item["factors"].items()}}

    tail = f"・{word}" + ("" if blend else f"｜持有：{style_of(spec) or '固定持有 20 天'}")
    stem = rule.name.split("｜")[0]
    name = stem[:max(4, 80 - len(tail) - 1)] + ("…" if len(stem) > 80 - len(tail) - 1 else "") + tail
    if blend:
        return parse_spec({**spec, "name": name,
                           "sleeves": [{**sleeve, "rule": swapped(sleeve["rule"])} for sleeve in spec["sleeves"]]})
    return DailyRule.model_validate({**swapped(spec), "name": name})


def surprise_swaps(research=None) -> list:
    """2026-10-28 (research_method §7「季報盈餘驚喜家族」, written before the run): every latest passing 100%-stock rule
    reading eps_growth (a blend: each sleeve that reads it) again with eps_surprise in its place — the surprise ranks
    stocks much as eps_growth does (0.78; the novelty gate stopped it as a new signal) but predicted the next 20
    sessions better since 2020-10 (rank correlation 0.019, t 3.5, against 0.006, t 1.1)."""
    import json as _json
    from pathlib import Path as _Path

    from quant_platform.research.blend import parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = _Path(research) if research else _Path("instance") / "research"
    records = TrialRegistry(research / "trials.jsonl").records()
    latest = newest(records, lambda record: record.kind == "candidate" and record.period == "recent")
    seen, rules = {record.spec_hash for record in records}, []
    old, new, word = SURPRISE_SWAP
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        if tier(record.metrics or {})[0] not in PASSING_TIERS:
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            rule = parse_spec(spec)
        except (OSError, ValueError, KeyError):
            continue
        twin = None if uses_0050(spec) else swap_factor(rule, old, new, word)
        if twin is not None and twin.rule_hash not in seen:
            seen.add(twin.rule_hash)
            rules.append(twin)
    return rules


def swap_pairs(research, old: str, new: str) -> dict[str, object]:
    """Every latest result reading ``new`` whose rule with ``new`` read as ``old`` has a latest result too: the pairs'
    money (end, from 2020-10), drawdown and worst gap to 0050 in its falls, and the medians (research_method §7)."""
    import json as _json
    import statistics as _statistics
    from pathlib import Path as _Path

    from quant_platform.research import downside
    from quant_platform.research.blend import parse_spec
    from quant_platform.research.registry import TrialRegistry, newest

    research = _Path(research)
    latest = newest(TrialRegistry(research / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent")
    by_hash = {record.spec_hash: record for record in latest.values()}

    def report(record) -> dict:
        return _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))

    def gap(found: dict) -> float:
        return float(((downside.profile(found.get("curve") or {}) or {}).get("worst_fall") or {}).get("gap", 0.0))

    pairs = []
    for record in latest.values():
        try:
            found = report(record)
            rule = parse_spec(found["spec"])
        except (OSError, ValueError, KeyError):
            continue
        back = swap_factor(rule, new, old, "x")
        mate = by_hash.get(back.rule_hash) if back is not None else None
        if mate is None:
            continue
        mine, theirs = record.metrics, mate.metrics
        pairs.append({"trial": record.trial_id, "original": mate.trial_id, "name": record.spec_name,
                      "tier": tier(mine)[0], "original_tier": tier(theirs)[0],
                      "final": mine["final_value"] / theirs["final_value"],
                      "recent": (mine.get("since_2020_final_value") or 0) / (theirs.get("since_2020_final_value") or 1),
                      "drawdown": (mine["max_drawdown"] - theirs["max_drawdown"]) * 100,
                      "gap": (gap(found) - gap(report(mate))) * 100})
    if not pairs:
        return {"count": 0, "pairs": []}
    median = lambda key: round(_statistics.median(pair[key] for pair in pairs), 4)      # noqa: E731
    return {"count": len(pairs), "final": median("final"), "recent": median("recent"),
            "recent_more": sum(pair["recent"] > 1 for pair in pairs), "drawdown": median("drawdown"),
            "shallower": sum(pair["drawdown"] > 0 for pair in pairs), "gap": median("gap"),
            "fell_less": sum(pair["gap"] > 0 for pair in pairs),
            "passing": sum(pair["tier"] in PASSING_TIERS for pair in pairs),
            "original_passing": sum(pair["original_tier"] in PASSING_TIERS for pair in pairs),
            "pairs": sorted(pairs, key=lambda pair: -pair["recent"])}


def t2_half_twins() -> list:
    """2026-10-28 (research_method §7「T2 規則補減碼一半版本」, written before the run): the half-guard twin of every
    latest 100%-stock T2 rule (beating 0050 from 2020-10 but short on the windows or the drawdown) that has none —
    model M's three T2 rules gave one T0 candidate with it."""
    import json as _json
    from pathlib import Path as _Path

    from quant_platform.research.blend import parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = _Path("instance") / "research"
    records = TrialRegistry(research / "trials.jsonl").records()
    latest = newest(records, lambda record: record.kind == "candidate" and record.period == "recent")
    rules = []
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        if tier(record.metrics or {})[0] != "T2":
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
            rule = parse_spec(spec)
        except (OSError, ValueError, KeyError):
            continue
        if not uses_0050(spec):
            rules.append(rule)
    return half_twins(rules, {record.spec_hash for record in records})


def stale_engine(research=None) -> list:
    """2026-10-27: the latest result of every 100%-stock rule on an engine older than ENGINE_VERSION (the pool showed
    #2189 as a T0 candidate from engine 1.2.0, 1,735萬; the October list's 1.5.0 grading has it T3) — as rules."""
    import json as _json
    from pathlib import Path as _Path

    from quant_platform.research.blend import parse_spec
    from quant_platform.research.categories import uses_0050
    from quant_platform.research.registry import TrialRegistry, newest

    research = _Path(research) if research else _Path("instance") / "research"
    current = ENGINE_VERSION.split("+")[0]
    latest = newest(TrialRegistry(research / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent")
    rules = []
    for record in sorted(latest.values(), key=lambda record: record.trial_id):
        if str(record.metrics.get("engine") or "").split("+")[0] == current:
            continue
        try:
            spec = _json.loads((research / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        if not uses_0050(spec):
            rules.append(parse_spec(spec))
    return rules


def windows_stale_batch() -> list:
    """2026-10-27: the rules whose registered result the engine no longer reproduced when their 2020-10 windows were
    backfilled (research/windows2020.py) — run again in full."""
    from quant_platform.research.windows2020 import stale_rules

    return stale_rules(Path("instance") / "research")


def rerun140_batch() -> list:
    """2026-10-13 night: the same 211 rules on engine 1.4.0 (whole shares, dividends as paid, the turnover cap),
    filled the same day in the after-hours sessions. Not the next session (使用者 2026-10-14：要在 14:30 前算出
    建議，隔天成交是另一種價格、另一種策略，不是限制): the platform decides right after the close instead."""
    return rerun131_batch()


def blends_batch() -> list:
    """2026-10-09: accounts split across strategy families (research/blend.py)."""
    from quant_platform.research.blend import blend_batch

    return blend_batch()


BATCHES = {"factors": factor_batch, "risk": risk_batch, "chips": chip_batch, "combos": combo_batch,
           "tpex": tpex_batch, "overlays": overlay_batch, "holdings": holdings_batch, "model": model_batch,
           "model-excess": model_excess_batch, "statements": statement_batch, "turnover": turnover_batch,
           "exits": exits_batch, "blends": blends_batch, "model-60": model_60_batch,
           "t0hunt": t0_hunt_batch, "lowdd": low_drawdown_batch,
           "volscale": vol_scale_batch, "largecap": large_cap_batch,
           "largecap2": large_cap_second_batch, "evidence": evidence_batch,
           "techbot": tech_bot_batch, "t0equal": t0_equal_batch,
           "techbot2": tech_bot_weekly_batch, "consensus": consensus_batch,
           "devconsensus": dev_consensus_batch, "modelf": model_f_batch, "modelg": model_g_batch, "deep": deep_batch, "deep2": deep2_batch, "deep2cost": deep2_cost_batch, "deep2risk": deep2_risk_batch, "deep2cluster": deep2_cluster_batch, "deep2r3": deep2_r3_batch, "deep2large": deep2_large_batch, "coresat": core_satellite_batch, "spread": spread_batch, "deep2timing": deep2_timing_batch, "trim": trim_batch, "blendscan": blend_scan_batch, "blendroll": blend_roll_batch, "blendsteady": blend_consistent_batch, "blendguard": blend_guarded_batch, "blendrecent": blend_recent_batch, "blendfrontier": blend_frontier_batch, "blendfour": blend_four_batch, "blendsize": blend_size_batch, "bear12": bear_blend_batch, "bear13": bear13_blend_batch, "blendreach": blend_reach_batch, "blendreach14": blend_counted_reach_batch, "techsecond": tech_second_batch, "techveto": tech_veto_batch, "modelh": model_h_batch, "deep2neutral": deep2_neutral_batch, "deep24": deep24_batch, "deep2top10": deep2_top10_batch, "costall": cost_all_batch, "threefam": three_families_batch, "techdeep": tech_deep_batch, "techdeep4": tech_deep4_batch, "deepregate": deep_regate_batch, "deeplarge": deep_large_batch, "deeppre": deep_pre_batch, "deepfine": deep_fine_batch, "deep26": deep26_batch, "modelgm": model_g_monthly_batch, "rolesplit": role_split_batch, "holding": holding_batch, "holding2": holding_families_batch, "holding3": holding_all_batch, "exec_a": lambda: execution_all_batch()[0::2], "exec_b": lambda: execution_all_batch()[1::2], "top10blend": top10_blend_batch, "next10blend": next10_blend_batch, "holding4_a": lambda: holding_rest_batch()[0::2], "holding4_b": lambda: holding_rest_batch()[1::2],
           "holding2_a": lambda: holding_families_batch()[0::2], "holding2_b": lambda: holding_families_batch()[1::2], "robot34": robot34_batch, "robot35": robot35_batch, "robot35s": robot35_styles_batch, "deephalf": deep_monthly_half_batch, "paidveto": paid_veto_batch,
           "bearguard_a": lambda: bear_guard_batch()[0::2], "bearguard_b": lambda: bear_guard_batch()[1::2],
           "bearguard": bear_guard_batch, "bearguard3": bear_guard3_batch, "bear6": bear6_batch, "bear9": bear9_batch, "bear10": bear10_batch, "bear11": bear11_batch, "bear14": bear14_batch, "modelo": model_o_batch, "modelp": model_p_batch, "modelq": model_q_batch, "deepnet": deep_net_batch, "guardh1": guard_h1_batch, "swapq": swap_q_batch, "modelq2": model_q_frames_batch, "modelr": model_r_batch, "deepnetz": deep_netz_batch, "deepdirect": deep_direct_batch, "bear7": bear7_batch, "bear8": bear8_batch, "modelmhalf": model_m_half_batch, "entryonly": entry_only_batch, "band": band_batch, "bearguard4": bear_guard4_batch, "bearguard5": bear_guard5_batch, "meta1": meta1_batch, "winner": winner_batch, "deep3": deep3_batch, "deep2wide": deep2_wide_batch,
           "costswitch": cost_switch_batch, "techmodel": tech_model_batch,
           "minhold": min_hold_batch, "rerun13": rerun_batch, "rerun131": rerun131_batch,
           "rerun140": rerun140_batch, "rerun_models": rerun_models_batch, "factormom": factor_momentum_batch,
           "robot2": robot2_batch, "robot21": robot21_batch, "rerun_all": rerun_all_batch, "rerun_all_a": lambda: rerun_half(0), "rerun_all_b": lambda: rerun_half(1), "leakfix": leakfix_batch, "branchfix": branchfix_batch, "betablend": beta_blend_batch, "models": model_s_batch, "modelt": model_t_batch, "cashveto3": cash_veto_rest_batch, "smcveto3": smc_veto_rest_batch, "modelv": model_v_batch, "modelu": model_u_batch,"betaguard": beta_guard_batch, "rankweight": rank_weight_batch, "cashveto": cash_veto_batch, "cashveto2": cash_veto_deep_batch,"poolrefresh_a": pool_refresh_a, "poolrefresh_b": pool_refresh_b, "poolrefresh_c": pool_refresh_c, "poolrefresh_d": pool_refresh_d,
           # split by the twin's own hash, not its place: the other half registering first must not move a rule across
           "surpriseswap": surprise_swaps,
           "t2half_a": lambda: [rule for rule in t2_half_twins() if int(rule.rule_hash[-1], 16) % 2 == 0], "t2half_b": lambda: [rule for rule in t2_half_twins() if int(rule.rule_hash[-1], 16) % 2 == 1], "halftwins_a": lambda: [rule for rule in all_half_twins() if int(rule.rule_hash[-1], 16) % 2 == 0],
           "halftwins_b": lambda: [rule for rule in all_half_twins() if int(rule.rule_hash[-1], 16) % 2 == 1],
           "stale": stale_engine,
           "windows_stale": windows_stale_batch,
           "robot30": robot30_batch, "robot31": robot31_batch, "robot32": robot32_batch, "robot33": robot33_batch, "worst": worst_batch, "risk": risk_batch, "timing": timing_batch, "robot40": robot40_batch,
           "robot41": robot41_batch, "newdata": new_data_batch, "holders2": holders2_batch, "holders3": holders3_batch, "veto2": veto2_batch, "veto3_a": lambda: veto3_batch()[0::2],
           "veto3_b": lambda: veto3_batch()[1::2], "veto4": veto4_batch, "veto5": veto5_batch, "veto6": veto6_batch, "modeli": model_i_batch, "deep27": deep27_batch, "modelj": model_j_batch, "modelk": model_k_batch, "modell": model_l_batch, "modelm": model_m_batch, "jdeep": j_deep_batch, "split": split_batch, "split_a": lambda: split_all_batch()[0::2],
           "split_b": lambda: split_all_batch()[1::2], "splitblend": split_blend_batch,
           "splitblends": split_blends_all_batch, "splitblends_a": lambda: split_blends_all_batch()[0::2],
           "splitblends_b": lambda: split_blends_all_batch()[1::2],
           "vetoblends_a": lambda: veto_blends_batch()[0::2], "vetoblends_b": lambda: veto_blends_batch()[1::2]}
# 2026-11-22: the asked-again batches last - the pool's sources snapshot names a rule by the first batch holding it
BATCHES.update({"rerun_poolsweep": pool_sweep_batch, "rerun_guardorigins": guard_origins_batch})
BATCHES["smc"] = smc_batch                     # 2026-11-22
BATCHES["rollvote"] = rolling_vote_batch       # 2026-11-28
BATCHES["rollvote2"] = rolling_vote_guard_batch
BATCHES["bear15"] = us_hot_twins_sample           # 2026-11-28
BATCHES["bear17"] = wait_twins_sample             # 2026-12-07
BATCHES["bear18"] = us_hot_wait_sample
BATCHES["nodeep"] = no_deep_sample
BATCHES["hotveto"] = hot_veto_sample
BATCHES["largecap150"] = large_cap_sample
BATCHES["hotonly"] = hot_only_sample
BATCHES["smooth5"] = smooth_sample                # 2026-12-11
BATCHES["fivedays"] = five_days_batch
BATCHES["smc2"] = smc2_batch                   # 2026-11-25
BATCHES["smcveto"] = smc_veto_batch
BATCHES["smcveto2"] = smc_veto_deep_batch
BATCHES["smc3"] = smc3_batch                   # 2026-11-26
BATCHES["smcexit"] = smc_exit_batch
BATCHES["smc4"] = smc4_batch                   # 2026-11-27
BATCHES["smctiming"] = smc_timing_batch
BATCHES["smcmarket"] = smc_market_batch
BATCHES["modelw"] = model_w_batch
BATCHES["modelx"] = model_x_batch                 # 2026-11-26
BATCHES["modely"] = model_y_batch                 # 2026-12-11
BATCHES["modelz"] = model_z_batch
BATCHES["flowrules"] = flow_batch                 # 2026-12-11
BATCHES["disposition"] = disposition_batch        # 2026-12-11
BATCHES["bear16"] = us_hot_twins_rest                # 2026-12-04
BATCHES["month_end_a"] = lambda: month_end_half(0)   # 2026-12-04
BATCHES["month_end_b"] = lambda: month_end_half(1)
BATCHES["focus"] = focus_batch                    # 2026-12-04
BATCHES["focus2"] = focus_long_batch
