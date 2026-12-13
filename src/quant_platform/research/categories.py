"""2026-10-09 (使用者：策略清單裡面我要看到分類): a rule's category and traits, read from its spec.

The category is what the rule bets on — the family of its factors: a trained model, a blend of accounts,
trends and momentum, reversals, calm stocks, cheap or high-yield stocks, chip flows, revenue and
statements, trading volume and size, or several of these at once. Traits are how it holds and trades:
the share kept in 0050, how often it decides, the weighting, the risk controls, the stock universe and
who proposed it. A factor with a negative weight bets the other way (a reversed oscillator buys the
oversold: a reversal).
"""

from __future__ import annotations

FAMILY_FACTORS = {
    "趨勢動能": ("trend_200", "momentum_12_1", "momentum_6", "momentum_3", "high_52w", "breakout_55",
                 "ma_cross_20_60", "macd_hist", "rsi_14", "kd_k", "bollinger_b", "fip_12", "imom_12", "resid_mom_12",
                 "high_52w_count_60", "range_position_60", "industry_mom_6", "industry_mom_1", "cgo_250", "beta_resid_mom_12",
                 "momentum_1m", "momentum_1w", "industry_leader_5", "signed_volume_120", "hot_momentum_20",
                 "llm_intraday_20", "llm_volume_high_250", "llm_gap_hold_20"),          # 2026-12-13
    "反轉": ("reversal_1", "reversal_5d", "overnight_reversal_12", "industry_laggard_5", "pair_gap_20", "llm_overnight_rev_20"),
    "低波動": ("low_volatility_60", "low_volatility_250", "low_max_return", "low_ivol_60", "low_beta_250", "low_down_beta_250",
              "low_iskew_250", "high_iskew_250", "high_vol_60", "high_max_20", "high_ivol_60", "llm_down_market_hold_60"),
    "價值殖利率": ("dividend_yield", "earnings_yield", "book_to_price"),
    "籌碼": ("foreign_holding", "foreign_holding_change", "foreign_buy_20", "trust_buy_20", "margin_growth_20",
             "short_margin_ratio", "dealer_buy_20", "dealer_hedge_20", "trust_quarter_end",
             # 2026-10-17: the lending and short-selling, day-trading and notice families
             "low_sbl_short", "sbl_cover_20", "low_day_trade_20", "low_lending_fee_60", "low_lending_20",
             "lending_fee_not_rising", "low_attention_20", "low_disposition_60", "short_cover_ahead", "high_day_trade_20",
             "trust_streak_10", "foreign_streak_10", "disposition_late",        # 2026-12-11
             "llm_inst_agree_20", "llm_inst_dip_buy_20", "llm_quiet_accum_60", "llm_retail_exit_20",
             "llm_foreign_accel_20",                                            # 2026-12-13
             # 2026-10-21: the depository's holder brackets and the paid FinMind tables
             "big_holder_pct", "big_holder_up_4w", "holders_down_4w", "retail_down_4w", "margin_safe", "margin_in_profit",
             "low_pledge_loan_20", "block_premium_20", "block_volume_20", "broker_concentration_5",
             "govbank_net_20", "govbank_dip_buy_20"),
    "公司事件": ("dividend_raise", "no_cash_issue", "low_issuance_250", "dividend_ahead",
                 "low_insider_sell_60", "buyback_60", "low_pledge", "pledge_heavy"),
    "營收財報": ("revenue_yoy", "revenue_yoy_3m", "revenue_accel", "roe_ttm", "gross_margin", "operating_margin_change", "eps_growth", "eps_surprise", "eps_accel", "eps_streak",
                 "low_debt", "low_asset_growth", "gp_assets", "low_accruals", "cash_profit",
                 "low_net_financing", "fscore", "low_inventory_build", "low_receivable_build", "orders_up"),
    "成交量規模": ("liquidity", "volume_surge", "market_cap", "low_pv_corr_20", "illiquidity_60",
                 "llm_turnover_steady_60", "llm_industry_flow_20"),
    "美股連動": ("us_sox_beta",),          # 2026-11-21
    # 2026-11-22 (使用者：SMC加到策略研究裡): Smart Money Concepts, read from the candles' highs and lows
    "價格行為 SMC": ("smc_break_up_20", "smc_choch_up_20", "smc_ob_retest_10", "smc_fvg_retest_10", "smc_sweep_low_10",
                    "smc_discount", "smc_setup_10", "smc_structure", "smc_bearish", "smc_w_structure",
                    "smc_w_break_up_8", "smc_break_up_w", "smc_fvg_retest_w"),
}
FACTOR_FAMILY = {factor: family for family, factors in FAMILY_FACTORS.items() for factor in factors}
OPPOSITE = {"趨勢動能": "反轉", "反轉": "趨勢動能"}
FAMILY_ORDER = ("T0 共識清單", "機器學習", "深度學習", "RL 機器人", "技術分析機器人", "組合帳戶", "趨勢動能", "反轉", "低波動",
                "價值殖利率", "籌碼", "公司事件", "營收財報", "成交量規模", "美股連動", "價格行為 SMC", "多因子", "反向（學著賠）", "其他")
FAMILY_NOTES = {
    "機器學習": "把 35 個因子交給逐年滾動訓練的模型打分數",
    "技術分析機器人": "只看價格與成交量的機器人：強化學習版自己決定買進和賣出；第三版是深度學習替股票排名",
    "深度學習": "深度學習模型（讀每檔最近 40 個交易日）打分數",
    "RL 機器人": "強化學習決定各訊號的權重，或每天自己決定每檔比重與現金（含它的對照組：同樣訊號平均）",
    "公司事件": "看股利調升、現金增資、股本膨脹、即將除息等公司事件",
    "美股連動": "看這檔股票跟美股（費城半導體）連動的程度",
    "價格行為 SMC": "Smart Money Concepts：從 K 棒的高低點看波段結構、訂單塊、缺口（FVG）與掃低回收",
    "反向（學著賠）": "把訊號反過來用、或學著賠最多（趣味與檢查，不是策略）",
    "T0 共識清單": "所有 T0 候選各自替股票排名，取平均成一張清單，帳戶只交易這一張",
    "組合帳戶": "帳戶分成幾份，各自照不同規則操作",
    "趨勢動能": "買正在漲、站上均線或接近高點的股票",
    "反轉": "買最近跌深或超賣的股票",
    "低波動": "買走勢平穩的股票",
    "價值殖利率": "買本益比、淨值比低或殖利率高的股票",
    "籌碼": "看外資、投信、融資券的動向",
    "營收財報": "看月營收成長與季財報",
    "成交量規模": "看成交值、量能放大或市值",
    "多因子": "同時用兩類以上的因子",
    "其他": "",
}


# 2026-11-18 (使用者：之前那個上億筆的策略名稱是什麼、是多因子還是 T0 共識清單；我有點搞不清楚每一個類別是怎麼做的，要有
# summary 跟說明放在研究的主頁面): how each kind is made, in a sentence or two — the overview's「現在的狀況」
FAMILY_HOW = {
    "多因子": "不用模型。把兩類以上的因子（動能、籌碼、財報、成交量…）各自排名後加起來，買分數最高的 20 檔。大多是「大搜尋」找出來的"
              "：約 90 個訊號 1～5 個一組，一億多種組合先用快速試算篩，過的才做完整回測；規則名稱是「掃描：…」開頭。",
    "機器學習": "提升樹模型（模型 F、G、K、Q…）每年重新訓練，讀幾十個因子替每檔股票打分數，買分數最高的 20 檔。"
                "大搜尋的「掃描：…」規則只要用到模型的分數，也算在這一類。",
    "深度學習": "神經網路讀每檔股票最近 40 個交易日的價格、成交量與籌碼，學「之後 20 天會不會是漲最多的前一成」，買分數最高的。"
                "大搜尋的規則用到它的分數也算這一類。",
    "RL 機器人": "強化學習不直接選股：它決定各個訊號要放多少比重（逐年槽位），或每天的持股比例與現金；對照組是同樣的訊號平均放。",
    "技術分析機器人": "只看價格與成交量的機器人：強化學習版自己決定買進和賣出，第三、四版是只看價量的深度學習替股票排名。",
    "組合帳戶": "把帳戶分成 2～4 份，每一份照不同的規則操作。「組合搜尋」把選手池的規則兩個、三個配在一起，每一輪幾億到四十幾億種組合"
                "，先篩再做完整回測；規則名稱是「組合搜尋：…」開頭。",
    "T0 共識清單": "不是搜尋出來的：所有 T0 候選各自替股票排名，取平均成一張清單，帳戶只交易這一張（讓很多規則投票）。",
    "趨勢動能": "單一類因子：買正在漲、站上均線或接近高點的股票。",
    "反轉": "單一類因子：買最近跌深或超賣的股票。",
    "低波動": "單一類因子：買走勢平穩的股票。",
    "價值殖利率": "單一類因子：買本益比、淨值比低或殖利率高的股票。",
    "籌碼": "單一類因子：看外資、投信、融資券的動向。",
    "公司事件": "單一類因子：看股利調升、現金增資、即將除息等公司事件。",
    "營收財報": "單一類因子：看月營收成長與季財報。",
    "成交量規模": "單一類因子：看成交值、量能放大或市值。",
    "美股連動": "單一類因子：看這檔股票跟前一晚美股（費城半導體）連動的程度，買連動最高的 20 檔。",
    "價格行為 SMC": "交易圈的 Smart Money Concepts 寫成每天收盤後可以算的規則：收盤站上前一個波段高點算結構向上，"
                    "突破前最後一根黑 K 是訂單塊、三根 K 棒之間的空檔是缺口（FVG），回到這些位置、或盤中跌破波段低點又收回來時買。",
}


def _core(core: float) -> str:
    return "一半放 0050" if abs(core - 0.5) < 1e-9 else (f"{core:.0%} 放 0050" if core else "全部個股")


ROBOT_FACTORS = ("rl_blocks", "block_equal", "rl_rolling", "rolling_equal", "rl_rolling32", "rolling32_equal", "rl_rolling33", "rolling33_equal", "rl_rolling34", "rolling34_equal", "rl_rolling35", "rolling35_equal", "rl_all", "all_equal", "rl_free", "rl_free41",
                 "rl_timing", "tech_equal")


def _family(factor: str, weight: float) -> str:
    if factor == "rl_worst" or (weight < 0 and (factor.startswith("ml_") or factor in ROBOT_FACTORS)):
        return "反向（學著賠）"
    if factor in ("ml_tech_deep", "ml_tech_deep_r", "ml_tech_resid"):             # 2026-10-20: the technical robot's third version (and 4th)
        return "技術分析機器人"
    if factor.startswith("ml_deep"):
        return "深度學習"
    if factor in ROBOT_FACTORS:
        return "RL 機器人"
    if factor.startswith(("ml_gbm", "ml_tech")):
        return "機器學習"
    if factor.endswith("_consensus"):
        return "T0 共識清單"
    if factor.startswith("rl_tech"):
        return "技術分析機器人"
    family = FACTOR_FAMILY.get(factor, "其他")
    return OPPOSITE.get(family, family) if weight < 0 else family


def classify(spec: dict, source: str = "") -> dict[str, object]:
    """{"family", "families" (each family used), "detail" (for a multi-factor rule), "traits"}."""
    traits: list[str] = []
    if spec.get("kind") == "blend":
        from quant_platform.research.blend import FIVE_DAYS_WORD, one_rule_of

        one = one_rule_of(spec)
        if one:                                  # 2026-12-11: one weekly rule in five parts is still that rule's family
            same = classify(one, source)
            return {**same, "traits": [FIVE_DAYS_WORD if word == "每週決策" else word for word in same["traits"]]}
        parts = [classify(sleeve.get("rule") or {}) for sleeve in spec.get("sleeves") or []]
        families = [item["family"] for item in parts]
        traits.append(_core(float(spec.get("core") or 0)))
        traits.append("組合：" + "＋".join(dict.fromkeys(families)))
        output = {"family": "組合帳戶", "families": list(dict.fromkeys(families)), "detail": "＋".join(families),
                  "traits": traits}
    else:
        factors = spec.get("factors")
        if factors is None and spec.get("factor"):           # an older monthly stock rule
            factors = {spec["factor"]: 1.0, **(spec.get("extra") or {})}
        factors = factors or {}
        families = list(dict.fromkeys(_family(name, float(weight)) for name, weight in factors.items()))
        if "反向（學著賠）" in families:
            family = "反向（學著賠）"
        elif "RL 機器人" in families:
            family = "RL 機器人"
        elif "技術分析機器人" in families:
            family = "技術分析機器人"
        elif "深度學習" in families:
            family = "深度學習"
        elif "機器學習" in families:
            family = "機器學習"
        elif len(families) > 1:
            family = "多因子"
        else:
            family = families[0] if families else "其他"
        traits.append(_core(float(spec.get("core") or 0)))
        check = spec.get("check") or spec.get("rebalance")
        traits.append({"weekly": "每週決策", "monthly": "每月決策", "quarterly": "每季決策",
                       "revenue": "營收公布後每月決策"}.get(str(check), "每天決策"))
        if spec.get("weighting") == "inverse_vol":
            traits.append("依波動度配置")
        elif spec.get("weighting") == "inverse_beta":         # 2026-11-20
            traits.append("依連動配置")
        elif spec.get("weighting") == "rank":                 # 2026-11-20
            traits.append("依分數高低配錢")
        if spec.get("industry_cap"):
            traits.append("產業上限")
        # 2026-10-20 (使用者：持有 20 天是策略、月線上續抱也是策略): every rule shows its own holding style
        if spec.get("hold") == "trend":
            traits.append("持有：月線上續抱")
        elif spec.get("hold") == "structure":                 # 2026-11-26
            traits.append("持有：結構轉空才賣")
        elif spec.get("min_hold", 20) in (None, 20) and not spec.get("free"):
            traits.append("持有：買進後至少 20 個交易日")
        elif spec.get("min_hold"):
            traits.append(f"持有：買進後至少 {spec['min_hold']} 個交易日")
        else:
            traits.append("持有：不設最短持有")
        if spec.get("universe") == "all":
            traits.append("上市＋上櫃")
        if spec.get("event"):                                 # 2026-12-11
            traits.append("有事件才持有（沒事件的錢留現金）")
        if spec.get("switching") not in (None, "none"):
            traits.append("看成本才換股")
        if spec.get("winner_hold"):
            traits.append("贏家續抱")
        if spec.get("exclude") not in (None, "none"):           # 2026-10-22: h1/h2/m1 are not lottery stocks
            traits.append({"v1": "不買樂透型股票", "h1": "不新買散戶大增的股票", "h2": "不新買股東大增的股票",
                           "m1": "不新買融資快斷頭的股票", "hm": "不新買股東大增或融資快斷頭的股票",
                           "t1": "不新買離年線最遠的股票", "e1": "不新買獲利衰退最多的股票",
                           "he": "不新買股東大增或獲利衰退最多的股票", "s1": "不新買借券賣出最多的股票",
                           "l1": "不新買借券費率最高的股票",
                           "x1": "不新買技術機器人最不看好的股票",
                           "k1": "不新買 10 天內掃低回收的股票", "k2": "不新買日線結構是空方的股票",
                           "k2x": "日線結構空方不買、持股轉空就賣", "q1": "不新買成交值前 150 大", "q1b": "跌破年線時不新買成交值前 150 大", "q2": "新買的只從成交值前 150 大裡挑"}.get(spec["exclude"], "有排除條件"))
        if spec.get("large_caps"):               # equal amounts unless weighted by calmness (its own trait)
            equal = spec.get("weighting", "equal") == "equal"
            traits.append(f"只挑市值前 {spec['large_caps']} 大" + ("、每檔等額" if equal else ""))
        if spec.get("stop_loss"):
            traits.append("停損")
        if spec.get("market_filter") not in (None, "none"):
            traits.append({"taiex_10m": "大盤 10 個月均線濾網", "taiex_12m": "大盤一年動能濾網",
                           "taiex_200s": "大盤均線下彎濾網",
                           "taiex_smc": "大盤結構轉空就不持股"}.get(spec["market_filter"], "大盤濾網"))
        if spec.get("account_filter") not in (None, "none"):
            traits.append("帳戶濾網")
        if spec.get("smooth"):
            traits.append("分數平均")
        if spec.get("exit_model") not in (None, "none"):
            traits.append("學習出場")
        if spec.get("vol_scale") not in (None, "none"):
            traits.append({"taiex_half": "大盤跌破年線減碼一半", "taiex_staged": "大盤跌破年線減碼一半、大跌全出",
                           "smc_half": "大盤結構轉空減碼一半", "taiex_half5": "大盤跌破年線滿 5 天減碼一半",
                           "taiex_half10": "大盤跌破年線滿 10 天減碼一半", "us_hot_half5": "大盤跌破年線滿 5 天或美國過熱減碼一半"}
                          .get(spec["vol_scale"], "波動大時減碼"))
        if spec.get("news_veto") == "v1":
            traits.append("新聞否決")
        elif spec.get("news_veto") == "v1-off":
            traits.append("新聞否決對照")
        output = {"family": family, "families": families,
                  "detail": "＋".join(families) if family == "多因子" else "", "traits": traits}
    if source.startswith("AI 研究員"):
        output["traits"] = [*output["traits"], "AI 研究員提出"]
    return output


NO_0050 = "使用者 2026-10-09：0050 是自己另外持有的部位，策略一律 100% 個股；含 0050 的規則只留紀錄、不採用"


def uses_0050(spec: dict) -> bool:
    """A rule that keeps part of the account in 0050 (a core share, a blend's 0050 part) or moves into it (the
    account filter): not a strategy the owner can use (NO_0050)."""
    if spec.get("kind") == "blend":
        return bool(spec.get("core")) or any(uses_0050(sleeve.get("rule") or {}) for sleeve in spec.get("sleeves") or [])
    return bool(spec.get("core")) or spec.get("account_filter") not in (None, "none")


def best_of(rows: list[dict[str, object]]) -> dict[str, object] | None:
    """2026-10-23 (待辦：選手池與角色頁同一個「每類最好」): a family's best — the richest rule that passes the gates (T0,
    T0 候選 and their high-risk grades; 使用者 2026-10-18：錢賺得多就可以), else the richest; rows carry ``tier`` and
    ``final_value``. The pool, the roles page and the progress page all pick with it."""
    from quant_platform.research.daily import PASSING_TIERS

    ranked = [row for row in rows if row.get("final_value")]
    if not ranked:
        return None
    return max(ranked, key=lambda row: (row.get("tier") in PASSING_TIERS, float(row["final_value"])))


def summary(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Per category, in a fixed order: how many rules, how many in each tier, and the best one."""
    from quant_platform.research.daily import TIERS

    output = []
    for family in FAMILY_ORDER:
        mine = [row for row in rows if (row.get("category") or {}).get("family") == family]
        if not mine:
            continue
        best = best_of(mine) or mine[0]
        output.append({"family": family, "note": FAMILY_NOTES.get(family, ""), "count": len(mine),
                       "tiers": {tier: sum(1 for row in mine if row["tier"] == tier) for tier in TIERS},
                       "best": best})
    return output
