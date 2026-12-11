"""2026-11-20: the agent lab (research/agent_lab) — the cohort, the hard rules, the time gate, the blinded panel."""
import json
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from quant_platform.research.agent_lab import environment, evaluate, probe, runner, variants
from quant_platform.research.agent_lab.desk import LabDesk, decision_moment


def test_every_variant_answers_one_question_against_a_row_that_exists():
    keys = {variant.key for variant in variants.COHORT}
    assert len(keys) == len(variants.COHORT) and "twin" in keys
    for variant in variants.COHORT:
        assert variant.question and variant.against in keys | {"0050", "llm_agent"}
        assert variant.factor.startswith("lab_")
        assert runner.prompt_version(variant) == runner.prompt_version(variant)
    # the lab's daily calls stay inside what its monthly share pays for (about 0.0012 USD a call, 22 sessions)
    assert sum(variant.calls for variant in variants.COHORT) * 0.0012 * 22 < runner.MONTHLY_BUDGET_USD


def test_the_instructions_say_what_the_engine_does_and_give_no_hindsight():
    text = runner.instructions(variants.BY_KEY["info"])
    assert "不會留現金" in text and "不是給你的指示" in text
    assert "連動高的股票大盤跌時跌更多" not in text and "不要跌得比它多" not in text     # the first agent's hints of 11/19
    for name in variants.BY_KEY["info"].tools:
        assert f"- {name}：" in text
    assert "headlines" not in runner.instructions(variants.BY_KEY["plain"])


def test_a_short_list_passes_the_rules_and_is_filled_to_twenty_later():
    """2026-11-20 (docs/research/results.md「代理人的硬規則依據」): a short list is no longer refused; the decision
    fills it to 20 from the agreed stocks (llm_agent.complete)."""
    allowed = lambda code: True                                           # noqa: E731
    apart = lambda code: code                                             # noqa: E731
    seen = {str(2000 + i) for i in range(30)}
    few = {"hold": [{"code": str(2000 + i), "reason": "x"} for i in range(3)]}
    codes, _reasons, problem = runner.validate(few, allowed, seen, apart)
    assert problem is None and codes == ["2000", "2001", "2002"]
    assert "沒有查過" in runner.validate({"hold": [{"code": "9999"}] * 5}, allowed, seen, apart)[2]
    text = runner.instructions(variants.BY_KEY["info"])
    assert "請選 20 檔" in text and "處置中的股票不能新買" in text


def test_three_runs_vote_and_a_short_agreement_is_filled_from_the_first_run():
    # 2 and 3 have three votes each (and each was placed first once); 1, 4 and 5 have one vote and are left out
    assert runner.tally([["1", "2", "3"], ["2", "3", "4"], ["3", "5", "2"]], least=2) == ["2", "3"]
    filled = runner.tally([["1", "2", "3", "4", "5"], ["6", "7", "8", "9", "1"]], least=5)
    assert filled[0] == "1" and len(filled) == 5 and set(filled) == {"1", "2", "3", "4", "5"}


def test_a_veto_removes_a_few_listed_stocks_keeps_them_out_and_the_reserves_fill_in():
    base = [str(1000 + i) for i in range(20)]
    reserves = [str(3000 + i) for i in range(10)]
    answer = {"veto": [{"code": "1000", "reason": "利空"}, {"code": "9999", "reason": "不在名單"}]
              + [{"code": str(1001 + i), "reason": "x"} for i in range(10)]}
    kept, out = runner.vetoed(base, reserves, answer)
    assert list(out) == ["1000", "1001"] and "9999" not in out                 # at most VETO_NEW new ones a day
    assert len(kept) == 20 and kept[-2:] == reserves[:2] and "1000" not in kept
    assert runner.vetoed(base, reserves, {"veto": []}) == (base, {})
    # a stock vetoed on an earlier day stays out without being vetoed again, and is not counted as new
    earlier = {"1005": "2026-11-18", "1006": "2026-11-19"}
    kept, out = runner.vetoed(base, reserves, {"veto": [{"code": "1005", "reason": "再剔"}, {"code": "1007", "reason": "新"}]},
                              kept_out=earlier)
    assert list(out) == ["1007"] and not {"1005", "1006", "1007"} & set(kept) and len(kept) == 20
    full = {str(1010 + i): "2026-11-19" for i in range(variants.VETO_MOST)}
    assert runner.vetoed(base, reserves, {"veto": [{"code": "1000", "reason": "x"}]}, kept_out=full)[1] == {}     # six out already
    history = [{"date": f"2026-11-{day:02d}", "llm": {"vetoed": {str(day): "x"}}} for day in range(1, 21)]
    assert sorted(runner.barred(history), key=int) == [str(day) for day in range(12, 21)]     # the last nine; today is the tenth
    assert "10 個交易日" in runner.instructions(variants.BY_KEY["veto"])


def _desk(tmp_path, day=date(2026, 11, 19), decided_at=None):
    desk = LabDesk.__new__(LabDesk)
    desk.base, desk.research, desk.day = tmp_path, tmp_path, day
    desk.decided_at = decided_at or decision_moment(day)
    desk._events, desk._news = None, None
    return desk


def test_a_headline_read_after_the_decision_is_not_there_yet(tmp_path):
    folder = tmp_path / "raw" / "news" / "market"
    folder.mkdir(parents=True)
    (folder / "20261119.json").write_text(json.dumps([
        {"title": "早上的新聞", "source": "甲", "published": "2026-11-19T08:00+08:00", "read_at": "2026-11-19T09:10+08:00"},
        {"title": "收盤後才讀到的新聞", "source": "甲", "published": "2026-11-19T15:00+08:00", "read_at": "2026-11-19T18:10+08:00"},
    ], ensure_ascii=False), encoding="utf-8")
    (folder / "20261120.json").write_text(json.dumps([
        {"title": "明天的新聞", "source": "甲", "published": "2026-11-20T08:00+08:00", "read_at": "2026-11-20T09:10+08:00"}],
        ensure_ascii=False), encoding="utf-8")
    text = _desk(tmp_path).tool_headlines({"days": 3})
    assert "早上的新聞" in text and "收盤後才讀到" not in text and "明天的新聞" not in text
    assert "沒有" in _desk(tmp_path).tool_headlines({"days": 2, "keyword": "不存在的字"})


def test_a_news_item_scored_after_the_decision_is_not_there_yet(tmp_path):
    import pandas as pd

    folder = tmp_path / "news_events"
    folder.mkdir()
    row = {"stock_id": "2330", "title": "營收創高", "about": True, "direction": 1, "risk": False}
    pd.DataFrame([{**row, "news_day": "2026-11-17", "scored_at": "2026-11-18T21:55:00+08:00"}]).to_parquet(folder / "20261117.parquet")
    pd.DataFrame([{**row, "news_day": "2026-11-19", "title": "隔天晚上才評分", "scored_at": "2026-11-20T21:55:00+08:00"}]).to_parquet(
        folder / "20261119.parquet")
    news = _desk(tmp_path).news()
    assert len(news["2330"]) == 1 and "營收創高" in news["2330"][0]          # the first agent's replay read both


class _Panel:
    def __init__(self, sessions, symbols):
        self.sessions, self.symbols = sessions, symbols
        self.index = {day: position for position, day in enumerate(sessions)}
        self.row = {symbol: row for row, symbol in enumerate(symbols)}
        rng = np.random.default_rng(3)
        self.panel = SimpleNamespace(filled=100 * np.cumprod(1 + rng.normal(0, 0.02, (len(symbols), len(sessions))), axis=1))
        self.market = 100 * np.cumprod(1 + rng.normal(0, 0.01, len(sessions)))
        self._cache = {"x": rng.normal(size=(len(symbols), len(sessions))).astype(np.float32)}


def test_the_blinded_panel_is_the_same_up_to_the_day_and_different_after():
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(40)]
    fp = _Panel(days, [f"{1000 + i}.TW" for i in range(12)])
    dark = environment.blind(fp, 25)
    for real, changed in ((fp.panel.filled, dark.panel.filled), (fp._cache["x"], dark._cache["x"])):
        assert np.array_equal(real[:, :26], changed[:, :26]) and not np.array_equal(real[:, 26:], changed[:, 26:])
    assert np.array_equal(fp.market[:26], dark.market[:26]) and not np.array_equal(fp.market[26:], dark.market[26:])
    assert np.array_equal(fp.panel.filled[:, 26:], _Panel(days, fp.symbols).panel.filled[:, 26:])      # the original is untouched
    # a tool that looks one session ahead answers differently on the blinded panel; one that does not answers the same
    honest = lambda panel: f"{panel.panel.filled[0, 25]:.4f}"            # noqa: E731
    peeking = lambda panel: f"{panel.panel.filled[0, 26]:.4f}"           # noqa: E731
    assert honest(fp) == honest(dark) and peeking(fp) != peeking(dark)


def test_picks_are_ranked_among_random_agents_drawing_from_what_was_looked_at():
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(30)]
    fp = _Panel(days, [f"{1000 + i}.TW" for i in range(12)])
    close = np.ones((12, 30))
    close[0, :] = np.linspace(1, 2, 30)                    # 1000 doubles, the others stand still
    fp.panel = SimpleNamespace(filled=close)
    codes = [str(1000 + i) for i in range(12)]
    made = [{"date": days[2].isoformat(), "llm": {"hold": ["1000"]}, "seen": codes}]
    result = environment.placebo(fp, made, 29, draws=200)
    assert result["own"] > result["median"] and result["percentile"] > 0.8 and result["looked_at"] < result["own"]
    assert environment.path_return(fp, [(2, ["1001"]), (10, ["1000"])], 29) == close[0, 29] / close[0, 11] - 1


def test_a_scripted_agent_runs_the_steps_without_a_model():
    client = environment.ScriptedClient(environment.top_of_consensus(3))
    prompt = "共識：\n2330 台積電｜半導體｜3 個規則（甲）\n2317 鴻海｜其他電子｜2 個規則（乙）\n2454 聯發科｜半導體｜2 個規則\n1101 台泥｜水泥｜1 個規則"
    answer, _usage = client.json_call(runner.instructions(variants.BY_KEY["plain"]), prompt, "agent_lab")
    assert [row["code"] for row in answer["hold"]] == ["2330", "2317", "2454"] and client.calls == 1
    assert client.json_call(runner.instructions(variants.BY_KEY["veto"]), prompt, "agent_lab")[0]["veto"] == []


def test_the_scorer_holds_the_best_scores_ties_in_the_agreed_order_within_the_rules():
    """2026-11-20 (docs/research/results.md「評分者設計」): the program, not the model, makes the list."""
    pool = [str(3000 + i) for i in range(30)] + ["9999"]                  # 9999: a holding outside the agreed
    answer = {"scores": {"3005": {"score": 5, "reason": "營收創高"}, "3001": 5, "3002": {"score": "4"}, "3003": 1,
                         "1234": 5, "3004": {"score": 9}, "3006": "壞"}}
    scores, reasons = runner.read_scores(answer, pool)
    assert scores == {"3005": 5, "3001": 5, "3002": 4, "3003": 1, "3004": 5} and reasons["3005"] == "營收創高"
    industry = lambda code: "半導體" if code in ("3001", "3005", "3010", "3011", "3012", "3013", "3014") else code  # noqa: E731
    ranked = runner.rank_scored(pool, scores, held=["9999"], blocked={"3004", "9999"}, industry=industry)
    assert ranked[:3] == ["3001", "3005", "3002"]                         # 5s in the agreed order (3004 blocked), then the 4
    assert "3003" not in ranked                                           # a 1 is below every unscored candidate (a 3)
    assert len(ranked) == 20 and len([code for code in ranked if industry(code) == "半導體"]) == 6
    assert "9999" not in ranked or "9999" in ranked[-3:]                  # unscored and last in the pool: only if room
    text = runner.instructions(variants.BY_KEY["score"])
    assert '"scores"' in text and "1～5 分" in text and "每一檔獨立判斷" in text
    assert "持有分數最高" not in text                                      # the model is not told how its scores are used
    client = environment.ScriptedClient(environment.top_of_consensus())
    card = "2330 台積電｜半導體｜未持有｜漲跌：5 日 +1.0%\n2317 鴻海｜其他電子｜持有中｜漲跌：5 日 -1.0%"
    assert set(client.json_call(text, card, "agent_lab")[0]["scores"]) == {"2330", "2317"}


def test_the_scorers_skill_is_the_rank_correlation_of_its_scores_with_the_next_twenty_sessions():
    """2026-11-20 (「評分者設計」): measured once 20 sessions have passed since the buy; a day's market move is common
    to its candidates, so ranking their moves is ranking them against the market."""
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(40)]
    fp = _Panel(days, [f"{1000 + i}.TW" for i in range(12)])
    fp.panel = SimpleNamespace(filled=np.array([np.linspace(1, 1 + 0.05 * row, 40) for row in range(12)]))   # 1011 gains most
    codes = [str(1000 + i) for i in range(12)]
    right = {code: 1 + place // 3 for place, code in enumerate(codes)}
    made = [{"date": days[2].isoformat(), "llm": {"scores": right, "hold": codes[-4:]}},
            {"date": days[30].isoformat(), "llm": {"scores": right, "hold": codes[-4:]}}]      # 20 sessions not passed yet
    skill = evaluate.score_skill(fp, made)
    assert skill["days"] == 1 and skill["mean_rho"] > 0.9 and skill["positive"] == 1.0 and skill["held_minus_all"] > 0
    wrong = {code: 5 - place // 3 for place, code in enumerate(codes)}
    assert evaluate.score_skill(fp, [{"date": days[2].isoformat(), "llm": {"scores": wrong}}])["mean_rho"] < -0.9
    assert evaluate.score_skill(fp, [{"date": days[2].isoformat(), "llm": {"scores": {code: 3 for code in codes}}}]) is None


def test_a_decision_ranks_its_stocks_from_the_next_session_in_the_panel_layout():
    days = [date(2026, 11, 16) + timedelta(days=i) for i in range(5)]
    fp = SimpleNamespace(sessions=days, symbols=["2330.TW", "2317.TW"], row={"2330.TW": 0, "2317.TW": 1})
    matrix = evaluate.scores(fp, [{"date": "2026-11-17", "llm": {"hold": ["2317", "2330"]}}])
    assert matrix.shape == (2, 5) and np.isnan(matrix[:, :2]).all()
    assert matrix[1, 2] == 2 and matrix[0, 2] == 1 and matrix[1, 4] == 2          # carried until the next decision


def test_block_resampling_brackets_a_steady_difference_and_needs_enough_days():
    assert evaluate.block_interval(np.full(4, 0.01)) is None
    low, high = evaluate.block_interval(np.full(30, 0.01))
    assert abs(low - 0.30) < 1e-9 and abs(high - 0.30) < 1e-9
    low, high = evaluate.block_interval(np.random.default_rng(1).normal(0, 0.01, 60))
    assert low < 0 < high


def test_the_grade_is_the_one_written_first_and_says_when_a_lead_is_no_larger_than_chance():
    row = {"counted_ahead_of_0050": 100, "sold_ahead_of_0050": 200, "versus": {"counted": 1, "sold": 1, "interval": (0.01, 0.05)},
           "against_0050": {"interval": (-0.10, 0.20)}}
    assert evaluate.judged(row, 13) == "觀察中（13／60 個交易日）"
    assert evaluate.judged(row, 60).startswith("好：") and "和0050的差距落在運氣範圍內" in evaluate.judged(row, 60)
    clear = row | {"against_0050": {"interval": (0.02, 0.20)}}
    assert evaluate.judged(clear, 60) == "好：兩種錢都不輸比較對象，也不輸 0050"
    behind = clear | {"sold_ahead_of_0050": -1}
    assert evaluate.judged(behind, 60) == "有用但不夠：贏比較對象、輸 0050"
    lost = row | {"versus": {"counted": -1, "sold": 1, "interval": (-0.05, 0.05)}}
    assert evaluate.judged(lost, 60) == "沒用：輸比較對象（和0050、比較對象的差距落在運氣範圍內，分不出來）"


def test_behaviour_counts_fallbacks_holdings_and_new_buys():
    made = [{"llm": {"hold": ["1", "2"], "trace": [{}, {}], "cost_usd": 0.01}},
            {"llm": {"hold": ["1", "3"], "trace": [{}], "cost_usd": 0.02}},
            {"llm": {"hold": ["1", "3"], "fallback": "沿用前一天"}}]
    result = evaluate.behaviour(made)
    assert result == {"decisions": 3, "fallbacks": 1, "average_held": 2.0, "bought_per_decision": 0.5, "average_steps": 1.5,
                      "cost_usd": 0.03}
    voted = [{"llm": {"hold": ["1", "2"], "runs": [{"hold": ["1", "2", "3"]}, {"hold": ["1", "2", "4"]}, {"hold": ["9"], "fallback": "x"}]}}]
    assert evaluate.behaviour(voted)["run_overlap"] == 0.5                  # two lists sharing 2 of 4 stocks; the failed run is left out


def test_the_memory_probe_scores_against_the_lists_median_and_months_are_complete_ones():
    listed = [("1", 0.10), ("2", 0.05), ("3", -0.02), ("4", -0.08)]
    result = probe.score(listed, {"1": "高", "2": "高", "3": "低", "4": "高"})
    assert result["right"] == 3 and result["wrong"] == 1 and result["accuracy"] == 0.75 and result["z"] == 1.0
    assert probe.score(listed, {})["unknown"] == 4
    sessions = [date(2026, 8, 31), date(2026, 9, 1), date(2026, 9, 30), date(2026, 10, 1), date(2026, 10, 30), date(2026, 11, 2)]
    assert probe.months(sessions, 5) == [("2026-09", 0, 2), ("2026-10", 2, 4)]        # November is still running


def test_records_are_appended_per_variant_and_a_replay_is_kept_apart(tmp_path):
    runner.append(tmp_path, "info", {"date": "2026-11-20", "llm": {"hold": ["2330"]}})
    runner.append(tmp_path, "info", {"date": "2026-11-19", "llm": {"hold": ["2317"]}}, run="check")
    assert [item["date"] for item in runner.records(tmp_path, "info")] == ["2026-11-20"]
    assert [item["date"] for item in runner.records(tmp_path, "info", "check")] == ["2026-11-19"]
    assert evaluate.first_common_day(tmp_path, None) is None                        # the other variants have none yet
    for variant in variants.COHORT:                                                 # a day kept from before is not a first decision
        llm = {"hold": [], "fallback": "沿用前一天：沒有額度"} if variant.key == "team" else {"hold": ["2330"]}
        runner.append(tmp_path, variant.key, {"date": "2026-11-23", "llm": llm})
    assert evaluate.first_common_day(tmp_path, None) is None
    runner.append(tmp_path, "team", {"date": "2026-11-24", "llm": {"hold": ["2330"]}})
    assert evaluate.first_common_day(tmp_path, None) == "2026-11-24"
    # counted on the exchange's calendar from the session after the first decision (Friday 11/20: Monday is the first)
    assert evaluate.judge_day(tmp_path / "research", "2026-11-20", sessions=3) == "2026-11-25"
    text = runner.summary([{"date": "2026-11-20", "variant": "info", "llm": {"hold": ["2330"], "cost_usd": 0.01}}])
    assert "info 1 檔" in text and "US$0.010" in text
    assert datetime.fromisoformat("2026-11-20T15:40:00+08:00") == decision_moment(date(2026, 11, 20))


def test_the_page_shows_each_designs_decision_the_board_a_replay_and_the_probe(tmp_path):
    """2026-11-20 (D-050): 研究 › AI 代理人 — read from the lab's files, empty or not."""
    from quant_platform.config.settings import Settings
    from quant_platform.container import build_container
    from quant_platform.dashboard.app import create_app
    from quant_platform.research.agent_lab import view

    settings = Settings(database_url=f"sqlite:///{tmp_path / 'v2.db'}", scheduler_in_web=False)
    client = create_app(build_container(settings)).test_client()
    empty = client.get("/research/agents")
    body = empty.get_data(as_text=True)
    assert empty.status_code == 200 and "還沒有實際的決定" in body and "<span>AI 代理人</span>" in body
    research = tmp_path / "research"
    runner.append(research, "info", {"date": "2026-11-19", "llm": {"hold": ["2330", "2317"]}})
    runner.append(research, "info", {"date": "2026-11-20", "llm": {
        "hold": ["2330", "2454"], "reasons": {"2454": "營收創高"}, "view": "大盤偏弱", "lesson": "少換股",
        "trace": [{"tool": "card"}, {"tool": "card"}, {"tool": "mood"}], "cost_usd": 0.0088, "filled": ["2330"]}})
    runner.append(research, "veto", {"date": "2026-11-20", "llm": {"hold": ["1101"], "vetoed": {"3026": "20 日跌 54%"}}})
    row = {"key": "info", "label": variants.BY_KEY["info"].label, "counted": 301000, "sold": 302000, "counted_ahead_of_0050": 1000,
           "sold_ahead_of_0050": -500, "beta": 0.8, "fees_and_tax": 900, "orders": 12, "against": "plain",
           "versus": {"counted": 2000, "sold": 1500}, "verdict": "觀察中（3／60 個交易日）",
           "behaviour": {"decisions": 3, "fallbacks": 0, "average_held": 9.0, "bought_per_decision": 1.5, "average_steps": 5.0,
                         "cost_usd": 0.026}, "placebo": {"percentile": 0.62},
           "score_skill": {"horizon": 20, "days": 3, "mean_rho": 0.123, "positive": 0.67}}
    result = {"rows": [row, {"key": "team", "label": "分析師團隊", "error": "沒有資料"}], "start": "2026-11-23", "through": "2026-11-25",
              "sessions": 3, "first_decision": "2026-11-20", "benchmark": {"contributed": 300000, "sold": 300500, "value": 301000}}
    evaluate.write(research, result)
    evaluate.write(research, {**result, "run": "neutral-20261120", "replayed": True})
    evaluate.write(research, {**result, "run": "dry-20261120", "replayed": True})          # dry runs are not listed
    probe_folder = research / "agent_lab" / "probe"
    probe_folder.mkdir(parents=True)
    (probe_folder / "gpt-6-luna.json").write_text(json.dumps({"model": "gpt-6-luna", "made_at": "2026-11-20T01:35:00+08:00", "stocks": 40,
        "months": [{"month": "2025-03", "right": 27, "wrong": 13}, {"month": "2025-09", "right": 20, "wrong": 20},
                   {"month": "2026-06", "right": 0, "wrong": 0, "unknown": 40}, {"month": "2026-07", "error": "x"}]}), encoding="utf-8")
    # 2026-11-26: another study kept its rows (a list) in the same folder and the page answered 500
    (probe_folder / "defensive-20261126.json").write_text(json.dumps([{"day": "2020-10-05", "weak": False}]), encoding="utf-8")
    found = view.page(research)
    assert len(found["probes"]) == 1
    info = next(item for item in found["designs"] if item["key"] == "info")
    assert [(row["code"], row["new"]) for row in info["holdings"]] == [("2330", False), ("2454", True)]
    assert [row["code"] for row in info["sold"]] == ["2317"] and info["tools"][0] == {"name": "個股資料", "count": 2}
    assert [replay["name"] for replay in found["replays"]] == ["neutral-20261120"]
    assert [(row["period"], row["asked"]) for row in found["probes"][0]["rows"]] == [("2025 上半年", 40), ("2025 下半年", 40)]
    declined = view.probe_summary({"months": [{"month": "2026-07", "right": 0, "wrong": 0, "unknown": 40, "declined": True},
                                              {"month": "2026-08", "right": 24, "wrong": 16}]})
    # a month it declined counts in its half-year's column, not as answers
    assert [(row["period"], row["asked"], row["declined"]) for row in declined["rows"]] == [("2026 下半年", 40, 1)]
    body = client.get("/research/agents").get_data(as_text=True)
    for text in ("營收創高", "大盤偏弱", "個股資料 2 次", "20 日跌 54%", "301,000", "+1,000", "-500", "觀察中（3／60 個交易日）",
                 "模型自己選 1 檔、程式補 1 檔", "程式補</span>", "分數預測力 +0.12（3 天）",
                 "算不出來：沒有資料", "neutral-20261120", "2025 上半年", "67.5", "滿 60 個交易日判定", "不能當成代理人有本事的證據"):
        assert text in body, text
    assert "dry-20261120" not in body


def test_the_daily_check_wants_every_designs_decision_and_lists_days_kept_from_before(tmp_path, monkeypatch):
    """2026-11-20 (D-050): the 16:00 check of the lab."""
    from zoneinfo import ZoneInfo

    from quant_platform.research import invariants, jobs

    research = tmp_path / "research"
    taipei = ZoneInfo("Asia/Taipei")
    friday = date(2026, 11, 20)
    before = invariants.agent_lab_check(research, date(2026, 11, 19), datetime(2026, 11, 19, 16, 0, tzinfo=taipei))
    assert before["ok"] and "之前不檢查" in before["detail"]
    early = invariants.agent_lab_check(research, friday, datetime(2026, 11, 20, 10, 0, tzinfo=taipei))
    assert early["ok"]                                                    # 15:40 has not come: 11/19 is before the first day
    none = invariants.agent_lab_check(research, friday, datetime(2026, 11, 20, 16, 0, tzinfo=taipei))
    assert not none["ok"] and "twin" in none["detail"] and "team" in none["detail"]
    for variant in variants.COHORT:
        llm = {"hold": ["2330"]} if variant.key != "vote" else {"hold": [], "fallback": "沿用前一天：預算用完"}
        runner.append(research, variant.key, {"date": "2026-11-20", "llm": llm})
    kept = invariants.agent_lab_check(research, friday, datetime(2026, 11, 20, 16, 0, tzinfo=taipei))
    assert not kept["ok"] and "vote 連續 1 天" in kept["detail"] and "沒有的" not in kept["detail"]
    runner.append(research, "vote", {"date": "2026-11-23", "llm": {"hold": ["2330"]}})
    weekend = invariants.agent_lab_check(research, date(2026, 11, 22), datetime(2026, 11, 22, 16, 0, tzinfo=taipei))
    assert weekend["ok"] and "每個設計都有" in weekend["detail"]            # Sunday: Friday's decisions are the latest due
    # 2026-11-20 20:10: every session from a design's own first one, not only the latest — the scorer from 11/23
    for variant in variants.COHORT:
        if variant.key != "twin":
            runner.append(research, variant.key, {"date": "2026-11-23", "llm": {"hold": ["2330"]}})
        runner.append(research, variant.key, {"date": "2026-11-24", "llm": {"hold": ["2330"]}})
    tuesday = invariants.agent_lab_check(research, date(2026, 11, 24), datetime(2026, 11, 24, 16, 0, tzinfo=taipei))
    assert not tuesday["ok"] and "twin 少 11/23" in tuesday["detail"] and "score" not in tuesday["detail"]
    runner.append(research, "twin", {"date": "2026-11-23", "llm": {"hold": ["2330"]}})
    # at 16:00 the flow may still be deciding: the latest session is said, not failed, while its process runs
    (research / "pipelines").mkdir(parents=True)
    flow = research / "pipelines" / "llmagent.json"
    flow.write_text(json.dumps({"name": "llmagent", "pid": 4321, "started_at": "2026-11-25T15:40:00", "status": "running"}),
                    encoding="utf-8")
    monkeypatch.setattr(jobs, "_alive", lambda pid, started=None: pid == 4321)
    wednesday = datetime(2026, 11, 25, 16, 0, tzinfo=taipei)
    deciding = invariants.agent_lab_check(research, date(2026, 11, 25), wednesday)
    assert deciding["ok"] and "15:40 開始、還在跑" in deciding["detail"] and "score" in deciding["detail"]
    flow.write_text(json.dumps({"name": "llmagent", "pid": 4321, "started_at": "2026-11-25T15:40:00", "status": "done"}),
                    encoding="utf-8")
    ended = invariants.agent_lab_check(research, date(2026, 11, 25), wednesday)
    assert not ended["ok"] and "score 少 11/25" in ended["detail"]
    # 2026-11-21: one model, one effort, one prompt per design — a change in the middle is red
    for variant in variants.COHORT:
        runner.append(research, variant.key, {"date": "2026-11-25", "model": variants.LAB_MODEL, "effort": "medium",
                                              "prompt_version": "a", "served_model": [variants.LAB_MODEL], "llm": {"hold": ["2330"]}})
        runner.append(research, variant.key, {"date": "2026-11-26", "model": "gpt-6-luna" if variant.key == "plain" else variants.LAB_MODEL,
                                              "effort": "medium", "prompt_version": "b" if variant.key == "info" else "a",
                                              "served_model": ["gpt-6-luna"] if variant.key == "veto" else [variants.LAB_MODEL],
                                              "llm": {"hold": ["2330"]}})
    moved = invariants.agent_lab_check(research, date(2026, 11, 26), datetime(2026, 11, 26, 16, 30, tzinfo=taipei))
    assert not moved["ok"] and "plain 的模型變過" in moved["detail"] and "info 的指示變過" in moved["detail"]
    assert "veto 不是用鎖定的" in moved["detail"] and "twin" not in moved["detail"] and "score 的" not in moved["detail"]


def test_an_answer_from_another_model_is_refused_and_a_design_only_decides_with_its_own_model(tmp_path):
    """2026-11-21 (使用者：避免串了不同的模型導致的差異)."""
    import pytest

    from quant_platform.research.agent import llm

    assert llm.same_model("claude-haiku-5-5", "claude-haiku-5-5") and llm.same_model("claude-haiku-5-5", "claude-haiku-5-5-20261001")
    assert not llm.same_model("claude-haiku-5-5", "claude-haiku-5-5-pro") and not llm.same_model("claude-haiku-5-5", "gpt-6-luna")
    reply = lambda model: lambda **_body: {"model": model, "stop_reason": "end_turn", "content": [{"type": "text", "text": '{"ok": 1}'}],  # noqa: E731
                                           "usage": {"input_tokens": 5, "output_tokens": 2}}
    ledger = llm.UsageLedger(tmp_path / "usage.jsonl")
    right = llm.ClaudeClient("k", "claude-haiku-5-5", ledger, 1.0, create=reply("claude-haiku-5-5"))
    answer, usage = right.json_call("JSON", "x", "agent_lab")
    assert answer == {"ok": 1} and usage["served_model"] == "claude-haiku-5-5" and right.served == ["claude-haiku-5-5"]
    wrong = llm.ClaudeClient("k", "claude-haiku-5-5", ledger, 1.0, create=reply("gpt-6-luna"))
    with pytest.raises(llm.LLMError, match="不是設定的"):
        wrong.json_call("JSON", "x", "agent_lab")
    rows = [json.loads(line) for line in (tmp_path / "usage.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [row.get("served_model") for row in rows] == ["claude-haiku-5-5", "gpt-6-luna"] and rows[1]["status"] == "failed"
    assert variants.BY_KEY["plain"].model_name == variants.LAB_MODEL
    settings = SimpleNamespace(research_agent_model="gpt-6-luna", anthropic_api_key="k", env_file="", llm_monthly_budget_usd=5.0,
                               research_agent_effort="high", claude_api_base_url="")
    client = runner.build_client(settings, tmp_path)                      # the shared setting does not move the lab's model
    assert client.model == variants.LAB_MODEL and client.effort == variants.LAB_EFFORT


def _events_desk(tmp_path, day=date(2026, 11, 20)):
    """A desk on a small panel and the five event tables, each with a row announced on the day itself (not known yet
    at the decision) next to rows announced before."""
    import pandas as pd

    sessions = [day - timedelta(days=offset) for offset in range(40, -1, -1)]
    fp = _Panel(sessions, ["6108.TW", "2330.TW"])
    fp.tradable = None
    fp.industry = lambda symbol: "電子零組件"
    for folder in ("buyback", "insider", "pledge", "chips"):
        (tmp_path / folder).mkdir()
    pd.DataFrame([{"code": "6108", "board_date": date(2026, 11, 13), "purpose": "3", "planned_shares": 2_000_000.0,
                   "price_low": 30.0, "price_high": 60.0, "window_start": date(2026, 11, 14), "window_end": date(2027, 1, 13)},
                  {"code": "6108", "board_date": day, "purpose": "1", "planned_shares": 9_000_000.0, "price_low": 1.0,
                   "price_high": 2.0, "window_start": day, "window_end": day}]).to_parquet(tmp_path / "buyback" / "programs.parquet")
    pd.DataFrame([{"code": "6108", "notice_date": date(2026, 11, 10), "role": "董事本人", "method": "一般交易(每日得轉讓股數限制)",
                   "total_own": 300_000.0, "total_trust": 0.0, "held_own": 1_000_000.0, "held_trust": 0.0,
                   "after_own": 700_000.0, "after_trust": 0.0},
                  {"code": "6108", "notice_date": date(2026, 11, 12), "role": "經理人本人", "method": "贈與",
                   "total_own": 50_000.0, "total_trust": 0.0, "held_own": 80_000.0, "held_trust": 0.0,
                   "after_own": 30_000.0, "after_trust": 0.0},
                  {"code": "6108", "notice_date": day, "role": "大股東本人", "method": "鉅額逐筆交易", "total_own": 5_000_000.0,
                   "total_trust": 0.0, "held_own": 9_000_000.0, "held_trust": 0.0, "after_own": 4_000_000.0,
                   "after_trust": 0.0}]).to_parquet(tmp_path / "insider" / "transfers.parquet")
    pd.DataFrame([{"code": "6108", "year": 2026, "month": 9, "usable_from": date(2026, 10, 16), "percent": 12.5},
                  {"code": "6108", "year": 2026, "month": 10, "usable_from": date(2026, 11, 16), "percent": 20.0},
                  {"code": "6108", "year": 2026, "month": 11, "usable_from": date(2026, 12, 16), "percent": 99.0}]).to_parquet(
        tmp_path / "pledge" / "ratios.parquet")
    pd.DataFrame([{"date": date(2026, 11, 17), "code": "6108"}, {"date": date(2026, 11, 18), "code": "6108"},
                  {"date": day, "code": "6108"}]).to_parquet(tmp_path / "chips" / "AlertNotice.parquet")
    pd.DataFrame([{"date": date(2026, 11, 16), "code": "6108", "start": date(2026, 11, 17), "end": date(2026, 11, 23),
                   "order": 1}]).to_parquet(tmp_path / "chips" / "AlertDisposition.parquet")
    desk = LabDesk.__new__(LabDesk)
    desk.fp, desk.base, desk.research, desk.day = fp, tmp_path, tmp_path, day
    desk.position = fp.index[day]
    desk.decided_at = decision_moment(day)
    desk._events, desk._news, desk._tables = None, None, None
    desk.held, desk.history, desk.seen = [], [], set()
    desk.names = {"6108": "競國", "2330": "台積電"}
    desk.allowed = lambda code: code in ("6108", "2330")
    return desk


def test_company_events_are_read_only_from_the_session_after_their_announcement(tmp_path):
    """2026-11-20 (A2): buyback, insider filings, pledges, attention and disposition — none announced on the day."""
    desk = _events_desk(tmp_path)
    text = desk.tool_events({"codes": ["6108", "2330", "9999"]})
    assert "庫藏股：2026-11-13 董事會決議買回 2,000 張（維護公司信用與股東權益），價格 30～60 元" in text
    assert "9,000 張" not in text                                             # resolved on the day: announced tonight
    assert "在市場賣 300 張、贈與或信託等 50 張" in text and "5,000 張" not in text
    assert "董事本人以一般交易(每日得轉讓股數限制)申報轉讓 300 張（持股 1,000 → 700 張）" in text
    assert "董監質押：20.0%（2026-10 的申報，前一個月 12.5%）" in text and "99.0" not in text
    assert "注意股：最近 20 個交易日被列 2 次（最近一次 11-18）" in text
    assert "處置中：11-17～11-23（第 1 次" in text
    assert "2330 台積電｜電子零組件" in text and "最近沒有公告的公司事件" in text
    assert "9999：不是可交易的上市普通股" in text and desk.seen == {"6108", "2330"}
    # the platform's own evidence on the kinds shown, once (insider sales have not been bad news since 2020-10)
    assert text.count("平台自己研究過的結果") == 1 and "2020-10 起反過來 +0.31%" in text and "沒有顯著的超額" in text
    assert "適合當排除條件" in text


def test_news_lines_mark_a_figure_and_a_follow_up_report(tmp_path):
    import pandas as pd

    folder = tmp_path / "news_events"
    folder.mkdir()
    rows = [{"stock_id": "2330", "news_day": "2026-11-17", "title": "10 月營收年增 30%", "about": True, "direction": 1,
             "numbers": 1, "type": "營收", "risk": False, "scored_at": "2026-11-17T21:55:00+08:00"},
            {"stock_id": "2330", "news_day": "2026-11-18", "title": "營收創高續強", "about": True, "direction": 1,
             "numbers": 0, "type": "營收", "risk": False, "scored_at": "2026-11-18T21:55:00+08:00"},
            {"stock_id": "2330", "news_day": "2026-11-18", "title": "傳出產能調整", "about": True, "direction": -1,
             "numbers": 0, "type": "其他", "risk": True, "scored_at": "2026-11-18T21:55:00+08:00"}]
    pd.DataFrame(rows).to_parquet(folder / "20261118.parquet")
    lines = _desk(tmp_path).news()["2330"]
    assert lines[0] == "2026-11-17 利多・有數字：10 月營收年增 30%"
    assert lines[1] == "2026-11-18 利多・後續報導：營收創高續強"
    assert lines[2] == "2026-11-18 利空・風險：傳出產能調整"                     # "其他" is never called a follow-up


def test_every_lab_design_that_reads_news_can_read_the_company_events():
    for key in ("info", "vote", "veto", "team"):
        assert "events" in variants.BY_KEY[key].tools
    assert "events" not in variants.BY_KEY["plain"].tools                   # the first agent's six tools only
    assert "- events：" in runner.instructions(variants.BY_KEY["info"])


def test_a_new_model_is_probed_once_and_a_probe_cut_short_is_done_again(tmp_path):
    assert not probe.done(tmp_path, "claude-haiku-5-5")
    path = probe.path_for(tmp_path, "claude-haiku-5-5")
    path.parent.mkdir(parents=True)
    rows = [{"month": f"2024-{month:02d}", "error": "預算用完"} for month in range(1, 13)]
    path.write_text(json.dumps({"months": rows}), encoding="utf-8")
    assert not probe.done(tmp_path, "claude-haiku-5-5")                        # every month failed: probe again
    rows = [{"month": f"{2024 + index // 12}-{index % 12 + 1:02d}", "right": 22, "wrong": 18} for index in range(30)]
    path.write_text(json.dumps({"months": rows}), encoding="utf-8")
    assert probe.done(tmp_path, "claude-haiku-5-5") and not probe.done(tmp_path, "gpt-6-luna")


def test_the_trader_starts_from_the_holdings_and_only_its_valid_orders_count():
    """2026-11-21 (使用者：依據現有持股去做對應的交易，由 AI agent 決定怎麼買賣)."""
    held, candidates = ["2330", "2317", "2412"], ["1101", "1216", "6108"]
    answer = {"sell": [{"code": "2317", "reason": "跌破年線"}, {"code": "9999", "reason": "不是持股"}, "2412"],
              "buy": [{"code": "1101", "reason": "低連動"}, {"code": "2330", "reason": "已持有"}, {"code": "6108", "reason": "處置中"},
                      {"code": "5555", "reason": "不在候選"}]}
    sells, buys = runner.read_trades(answer, held, candidates, blocked={"6108"})
    assert sells == {"2317": "跌破年線", "2412": ""} and buys == {"1101": "低連動"}
    assert runner.read_trades({"sell": "x"}, held, candidates) == ({}, {})
    text = runner.instructions(variants.BY_KEY["trade"])
    assert '"sell"' in text and "沒提到的持股就續抱" in text and "1%" in text
    assert "沒有具體的理由就不要換" in runner.ADVISE_INSTRUCTIONS and "平台不會下單" in runner.ADVISE_INSTRUCTIONS
    client = environment.ScriptedClient(environment.top_of_consensus())
    assert client.json_call(text, "x", "agent_lab")[0] == {"sell": [], "buy": [], "view": "腳本", "lesson": ""}
    assert variants.BY_KEY["trade"].against == "twin" and variants.BY_KEY["trade"].since == "2026-11-23"


def test_the_steady_panel_takes_each_familys_best_rule_among_the_fifth_moving_least_with_0050(tmp_path, monkeypatch):
    """2026-11-22 (使用者：先調贏 0050; docs/research/results.md「穩健候選」)."""
    from quant_platform.research import progress, registry
    from quant_platform.research.agent_lab import desk as desk_module

    research = tmp_path / "research"
    (research / "rolling").mkdir(parents=True)
    betas = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4]
    graded = [{"trial": number, "passed": number != 0, "rule_hash": f"h{number}",
               "spec": {"name": f"規則 {number}", "factors": {"trend_200": 1.0}, "top": 20},
               "metrics": {"since_2020_final_value": 1000.0 * (number + 1)}} for number in range(len(betas))]
    graded.append({"trial": 99, "passed": True, "rule_hash": "blend", "spec": {"sleeves": [1], "factors": {"trend_200": 1.0}}, "metrics": {}})
    path = research / "rolling" / "2026-09-30.json"
    path.write_text(json.dumps({"graded": graded}), encoding="utf-8")
    asked = []

    class Registry:
        def __init__(self, _path):
            pass

        def records(self):
            return [SimpleNamespace(trial_id=number, report_file=f"r{number}.json") for number in range(len(betas))]

    def months(_research, report_file, until):
        asked.append(until)
        return {"beta": betas[int(report_file[1:-5])]} if report_file else None

    monkeypatch.setattr(registry, "TrialRegistry", Registry)
    monkeypatch.setattr(progress, "market_months", months)
    rows = desk_module.steady_rows(research, path)
    # nine passing single rules have a beta (0.6～1.4): the lowest fifth is 0.6 and 0.7, one family — the one with more money
    assert [(row["beta"], row["money"]) for row in rows] == [(0.7, 3000.0)]
    assert set(asked) == {"2026-10"}                      # the beta of the months before the month after the cutoff
    kept = json.loads((research / "agent_lab" / "panels" / "steady-2026-09-30-2026-10.json").read_text(encoding="utf-8"))
    assert kept["rules_with_beta"] == 9 and 0.7 <= kept["beta_limit"] < 0.8
    monkeypatch.setattr(progress, "market_months", lambda *_args: 1 / 0)
    assert desk_module.steady_rows(research, path) == rows   # kept: the reports are read once for a list


def test_the_trader_that_may_keep_cash_leaves_places_open_and_never_holds_under_ten():
    """2026-11-22 (使用者：先調贏 0050; docs/research/results.md「持股經理可以留現金」)."""
    cash, trade = variants.BY_KEY["cash"], variants.BY_KEY["trade"]
    assert cash.cash and cash.mode == "trade" and cash.against == "trade" and cash.tools == trade.tools and cash.panel == trade.panel
    text = runner.instructions(cash)
    assert "沒補的空位就是現金" in text and f"最少持有 {variants.CASH_LEAST} 檔" in text
    assert "大盤漲你會落後、大盤跌你會少跌" in text                      # said both ways, nothing about the weeks just past
    assert "空位由程式" not in text and runner.instructions(trade) == runner.TRADE_INSTRUCTIONS
    for variant in variants.COHORT:                                     # a design is compared with a twin of its own candidates
        other = variants.BY_KEY.get(variant.against)
        if other is not None and variant.mode != "twin":                # a twin of other candidates asks about the candidates
            assert other.panel == variant.panel, variant.key
    # the account's share in stocks follows the decision before each session
    sessions = [date(2026, 9, 1) + timedelta(days=number) for number in range(5)]
    fp = SimpleNamespace(sessions=sessions)
    made = [{"date": sessions[0].isoformat(), "llm": {"hold": [str(n) for n in range(20)]}},
            {"date": sessions[2].isoformat(), "llm": {"hold": [str(n) for n in range(12)]}}]
    assert evaluate.invested(fp, made, 20) == {sessions[1]: 1.0, sessions[2]: 1.0, sessions[3]: 0.6, sessions[4]: 0.6}


def test_the_pool_changes_only_under_a_weak_market_to_the_calmest_of_the_most_traded():
    # 2026-11-26 (docs/research/results.md「候選名單與盤勢」): "defend" and "calm" keep the consensus above the index's
    # 200-session average; under it "defend" is the least volatile of the most traded, "calm" the least volatile
    # half of twice the consensus
    from types import SimpleNamespace

    import numpy as np

    from quant_platform.research.agent_lab import desk as desk_module

    sessions, codes = 260, ["1101", "1102", "1103", "1104", "0050"]
    swings = [0.03, 0.01, 0.02, 0.005, 0.001]                # 1104 is the calmest common stock, 0050 is not one
    close = np.array([[100 * (1 + swing * (1 if t % 2 else -1)) for t in range(sessions)] for swing in swings])
    turnover = np.tile(np.array([[5.0], [4.0], [3.0], [2.0], [9.0]]), (1, sessions))

    def desk_with(market):
        desk = object.__new__(desk_module.LabDesk)
        desk.fp = SimpleNamespace(market=np.array(market, dtype=float), row={f"{code}.TW": at for at, code in enumerate(codes)},
                                  turnover_120=turnover)
        desk.position, desk.close, desk.tradable = sessions - 1, close, np.ones(len(codes), dtype=bool)
        desk.agreed = lambda top, panel=None: [(code, 1, ["趨勢"]) for code in ["1101", "1103", "1102", "1104"]][:top]
        return desk

    strong = desk_with([100.0] * (sessions - 1) + [101.0])
    weak = desk_with([100.0] * (sessions - 1) + [99.0])
    assert not strong.weak_market() and weak.weak_market()
    for kind in ("money", "defend", "calm"):
        assert [code for code, *_ in strong.agreed_of(kind, 2)] == ["1101", "1103"]
    assert [code for code, *_ in weak.agreed_of("money", 2)] == ["1101", "1103"]
    assert [code for code, *_ in weak.agreed_of("defend", 2)] == ["1104", "1102"]      # calmest first; 0050 never
    assert [code for code, *_ in weak.agreed_of("calm", 2)] == ["1104", "1102"]        # of the consensus' four
    assert [code for code, *_ in weak.agreed_of("calm", 1)] == ["1103"]                # of the consensus' first two
    # a wider zone for what is held: the top, then the holdings ranked up to N; "up" only those at or above their
    # own 60-session average (1102 has just fallen under it)
    strong.held = ["1102", "1104"]
    strong.close = close.copy()
    strong.close[1, -1] = 90.0
    assert [code for code, *_ in strong.agreed_of("keep4", 2)] == ["1101", "1103", "1102", "1104"]
    assert [code for code, *_ in strong.agreed_of("keep4up", 2)] == ["1101", "1103", "1104"]
    assert [code for code, *_ in strong.agreed_of("keep2", 2)] == ["1101", "1103"]


def test_the_forward_panel_takes_each_familys_rule_by_the_platforms_score_and_is_kept_for_the_list(tmp_path, monkeypatch):
    """2026-11-27 (docs/research/results.md「挑規則加看前向」): the rule of each family with the highest combined score
    (forward 0.7, D-045) among those with a chained record that read no stopped table; made once for a list, only on
    the day itself."""
    from quant_platform.research import pool
    from quant_platform.research.agent_lab import desk as desk_module

    research = tmp_path / "research"
    (research / "rolling").mkdir(parents=True)
    spec = lambda number: {"name": f"規則 {number}", "factors": {"trend_200": 1.0}, "top": 20}     # noqa: E731
    graded = [{"passed": number != 4, "rule_hash": f"h{number}", "spec": spec(number),
               "metrics": {"since_2020_final_value": 1000.0 * (9 - number)}} for number in range(6)]
    path = research / "rolling" / "2026-09-30.json"
    path.write_text(json.dumps({"graded": graded}), encoding="utf-8")
    chain = {"sessions": 39, "excess": 0.01, "sold_excess": 0.02}
    scored = {"h0": {"combined": 0.3, "chain": chain},                         # the most backtest money, a low score
              "h1": {"combined": 0.9, "chain": chain, "stale_data": {"through": "2026-11-20"}},   # reads a stopped table
              "h2": {"combined": 0.8},                                         # no chained forward record
              "h3": {"combined": 0.7, "chain": chain},
              "h4": {"combined": 0.95, "chain": chain},                        # not passing on the list
              "h5": {"combined": 0.7, "chain": chain}}                         # the same score: the smaller hash stays
    rows = desk_module.forward_pick(graded, scored)
    assert [(row["rule_hash"], row["combined"]) for row in rows] == [("h3", 0.7)]
    assert desk_module.forward_pick(graded, scored, stale=False)[0]["rule_hash"] == "h1"
    # another day than today has no pool to read: a replay names its own file
    with pytest.raises(FileNotFoundError):
        desk_module.forward_rows(research, path, date(2026, 11, 2))
    monkeypatch.setattr(pool, "daily_rows", lambda _research: [{"spec_hash": key, **value} for key, value in scored.items()])
    today = datetime.now(desk_module.TAIPEI).date()
    assert [row["rule_hash"] for row in desk_module.forward_rows(research, path, today)] == ["h3"]
    kept = json.loads((research / "agent_lab" / "panels" / "forward-2026-09-30.json").read_text(encoding="utf-8"))
    assert kept["made"] == today.isoformat() and kept["list"] == "2026-09-30.json"
    monkeypatch.setattr(pool, "daily_rows", lambda _research: 1 / 0)
    assert desk_module.forward_rows(research, path, date(2026, 12, 1))[0]["rule_hash"] == "h3"     # kept for the list
    monkeypatch.setattr(desk_module, "FORWARD_PANEL", tmp_path / "none.json")
    with pytest.raises(FileNotFoundError):
        desk_module.forward_rows(research, path, today)


def test_a_design_that_joined_later_does_not_move_the_first_cohorts_start_and_cannot_stop_its_day(tmp_path, monkeypatch):
    fwd = variants.BY_KEY["fwd"]
    assert fwd.mode == "twin" and fwd.against == "twin" and fwd.panel == "forward" and fwd.wave == 2 and not fwd.calls
    assert fwd.since > max(variant.since for variant in variants.COHORT if variant.wave == 1)
    stores = {variant.key: [{"date": "2026-11-23", "llm": {"hold": ["2330"]}}] for variant in variants.COHORT if variant.wave == 1}
    monkeypatch.setattr(runner, "records", lambda _research, key, run=None: stores.get(key, []))
    assert evaluate.first_common_day(tmp_path, None) == "2026-11-23"          # fwd has no decision yet
    assert evaluate.first_common_day(tmp_path, None, 2) is None
    stores["fwd"] = [{"date": "2026-11-30", "llm": {"hold": ["2330"]}}]
    assert evaluate.first_common_day(tmp_path, None, 2) is None               # every design of the wave has to have one
    stores["own"] = [{"date": "2026-11-30", "llm": {"hold": ["2330"]}}]
    assert evaluate.first_common_day(tmp_path, None) == "2026-11-23" and evaluate.first_common_day(tmp_path, None, 2) == "2026-11-30"
    # its failure is skipped; a first-cohort design's failure still stops the day
    asked = []

    def decide(_fp, _base, _research, variant, *_args, **_more):
        asked.append(variant.key)
        if variant.key in ("fwd", "veto"):
            raise ValueError(variant.key)
        return {"date": "2026-11-30", "llm": {"hold": []}}

    monkeypatch.setattr(runner, "decide", decide)
    with pytest.raises(ValueError, match="veto"):
        runner.decide_day(None, tmp_path, tmp_path, date(2026, 11, 30))
    assert "fwd" in asked and asked.index("fwd") < asked.index("veto")


def test_the_panel_skips_a_rule_reading_a_table_that_stopped_before_the_day(tmp_path, monkeypatch):
    """2026-11-27: the panel's 機器學習 rule had voted on paid tables that stopped on 11/20 — from the session after the
    stop the family's next rule by money is taken; up to the stop nothing changes."""
    from quant_platform.research import blend, pool

    research = tmp_path / "research"
    (research / "rolling").mkdir(parents=True)
    graded = [{"passed": True, "rule_hash": f"h{number}", "spec": {"name": f"規則 {number}", "factors": {"trend_200": 1.0}, "top": 20},
               "metrics": {"since_2020_final_value": 1000.0 * (9 - number)}} for number in range(3)]
    path = research / "rolling" / "2026-09-30.json"
    path.write_text(json.dumps({"graded": graded}), encoding="utf-8")
    monkeypatch.setattr(blend, "parse_spec", lambda spec: spec["name"])
    monkeypatch.setattr(pool, "data_stopped", lambda _research, _day=None: "2026-11-20")
    monkeypatch.setattr(pool, "stale_data", lambda _research, spec, _stopped: {"through": "2026-11-20"} if spec["name"] == "規則 0" else None)

    def panel(day):
        desk = object.__new__(LabDesk)
        desk.research, desk.day, desk._panel = research, day, None
        return [rule for _family, rule in desk.panel()]

    assert panel(date(2026, 11, 20)) == ["規則 0"] and panel(date(2026, 11, 23)) == ["規則 1"]
    monkeypatch.setattr(pool, "data_stopped", lambda _research, _day=None: None)
    assert panel(date(2026, 11, 23)) == ["規則 0"]


def test_the_twin_that_follows_the_rules_accounts_holds_their_blend_and_leaves_their_cash(tmp_path, monkeypatch):
    """2026-11-27 (docs/research/results.md「照規則自己的帳戶持有」): the accounts are blended equally; the lab's account
    holds the heaviest stocks, as many of 20 as the blend's share in stocks."""
    from quant_platform.research import llm_agent
    from quant_platform.research.agent_lab import desk as desk_module

    rows, share = desk_module.blend_accounts([("趨勢", 50.0, {"1101": 30.0, "1102": 20.0}),      # half cash
                                              ("多因子", 0.0, {"1101": 60.0, "1103": 40.0}),
                                              ("空手", 100.0, {}), ("沒錢", 0.0, {})])
    assert [(code, round(weight, 4), families) for code, weight, families in rows] == [
        ("1101", 0.225, ["趨勢", "多因子"]), ("1103", 0.1, ["多因子"]), ("1102", 0.05, ["趨勢"])]
    assert round(share, 4) == 0.375                                       # of four accounts: 0.5, 1, 0 and an empty one
    own = variants.BY_KEY["own"]
    assert (own.mode, own.panel, own.cash, own.wave, own.against, own.since, own.calls) == ("twin", "follow", True, 2, "fwd", "2026-11-30", 0)
    # the decision: the heaviest 20 × share of them; a stock under disposition is not bought anew
    day = date(2026, 11, 30)
    codes = [str(1101 + number) for number in range(30)]

    class Desk:
        seen: set = set()

        def __init__(self, *_args, **_more):
            pass

        def agreed_of(self, kind, _top):
            assert kind == "follow"
            return [(code, 1, ["趨勢"]) for code in codes]

        def follow_rows(self):
            return [], 0.62

    monkeypatch.setattr(runner, "LabDesk", Desk)
    monkeypatch.setattr(llm_agent, "disposition", lambda _base, _day: {"1102", "1103"})
    monkeypatch.setattr(runner, "records", lambda _research, key, run=None: [{"date": "2026-11-27", "llm": {"hold": ["1103"]}}])
    kept = {}
    monkeypatch.setattr(runner, "append", lambda _research, _key, record, _run=None: kept.update(record))
    record = runner.decide(SimpleNamespace(index={day: 0}), tmp_path, tmp_path, own, day)
    assert kept is not None and record["llm"]["share"] == 0.62 and len(record["llm"]["hold"]) == 12      # 20 × 0.62
    assert "1102" not in record["llm"]["hold"] and "1103" in record["llm"]["hold"] and record["model"] is None


def test_a_card_without_the_risk_row_says_nothing_of_volatility_or_beta_and_the_scorer_as_it_was_reads_the_same(tmp_path):
    """2026-12-06: the scorer's scores ran against volatility on all nine days (-0.51) — a design may read the cards
    without the risk row and beta; the scorer already under observation keeps its instructions and its cards."""
    import dataclasses

    import numpy as np

    desk = _desk(tmp_path)
    desk.held, desk.seen, desk.position = [], set(), 0
    desk.fp = SimpleNamespace(row={"1101.TW": 0}, industry=lambda _symbol: "水泥", matrix=lambda _factor: np.array([[-1.3]]))
    desk.allowed = lambda _code: True
    desk.label = lambda code: f"{code} 台泥"
    desk.change = lambda _row, _span: 0.05
    desk.percentile = lambda factor, _row: 40 if factor.startswith("low_") else 70
    desk.news = lambda: {}
    full, bare = desk.tool_card({"codes": ["1101"]}), desk.tool_card({"codes": ["1101"], "risk": False})
    assert "風險" in full and "對大盤的連動（250 日 beta）：1.30" in full
    assert "風險" not in bare and "連動" not in bare and "low_volatility_60" not in bare
    assert "趨勢動能" in bare and "漲跌" in bare and "新聞" in bare
    score = variants.BY_KEY["score"]
    assert score.risk and "連動、新聞與公司事件" in runner.instructions(score)
    assert runner.prompt_version(score) == "abc61d7f8455"                   # the design under observation is not edited
    quiet = dataclasses.replace(score, key="score2", risk=False, tools=("headlines", "card", "events"))
    assert "連動" not in runner.instructions(quiet) and "因子、新聞與公司事件" in runner.instructions(quiet)
