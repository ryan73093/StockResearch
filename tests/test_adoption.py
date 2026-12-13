from datetime import date, datetime
import gzip
import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from quant_platform.research import adoption, chips, evidence
from quant_platform.research.stock_forward import explain_trades, kept_by_day


def test_exposure_diagnostic_uses_previous_weight_and_excludes_deposits():
    import runpy
    from pathlib import Path

    compare = runpy.run_path(str(Path(__file__).parents[1] / "scripts/adoption-check.py"))["compare"]
    days = [dict(contributed=1000, value=1000, cash=500, benchmark_value=1000),
            dict(contributed=1100, value=1070, cash=1070, benchmark_value=1000)]
    assert compare(days) == [-3, -10, -5, 5, 2]


class Free:
    slippage_bps = 0

    def fee(self, amount):
        return 0

    def tax(self, *args):
        return 0


def test_no_exit_then_partial_sale_and_price_fall():
    def day(n, cash, shares, price, trades):
        return {"date": f"2026-12-0{n}", "cash": cash, "contributed": 1000, "benchmark_value": 1000,
                "holdings": [dict(code="1101", units=shares, close=price, value=shares * price)],
                "trades_today": trades}

    buy = dict(code="1101", side="BUY", shares=10, price=90, fee=10, tax=0)
    sale = dict(code="1101", side="SELL", shares=4, price=120, fee=5, tax=3)
    days = [day(1, 90, 10, 120, [buy]), day(2, 562, 6, 120, [sale]), day(3, 562, 6, 80, [])]
    assert explain_trades(days[:1], {}, 0)[1]["realized"] == 0
    assert explain_trades(days, {}, 0)[1]["realized"] == pytest.approx(108)
    a, b, c = kept_by_day(days, Free()).values()
    assert (a["gain"], a["paper"]) == (0, 290)
    assert (b["gain"], b["paper"]) == (108, 174)
    assert (c["gain"], c["held_loss"]) == (42, -66)


def test_revenue_versions(tmp_path):
    path = tmp_path / "r.parquet"
    old = pa.table(dict(code=["a"], date=[date(2026, 1, 1)], revenue=[9.0]))
    pq.write_table(old, path)
    incoming = pa.table(dict(code=["a", "b"], date=[date(2026, 1, 1)] * 2, revenue=[11.0, 3.0]))
    assert chips.append_revenue(path, incoming)["revenue"].to_pylist() == [9, 3]
    assert chips.append_revenue(path, old.slice(0, 0)).equals(old)
    assert len(list((tmp_path / "revenue_versions").glob("*.csv"))) == 1


def test_store_editions(tmp_path):
    for value in [1, 2]:
        evidence.preserve(tmp_path, "accounts", [{"value": value}])
    assert sorted(json.loads(gzip.decompress(p.read_bytes()))[0]["value"] for p in tmp_path.rglob("*.gz")) == [1, 2]


def test_no_profit_credit_for_paper_or_income():
    row = dict(wins=0, losses=0, realized=0, income=100, costs=20,
               kept=dict(gain=90, bench_gain=-500, ahead=590, held_loss=-10, paper=300))
    a = adoption.account(row)
    assert (a["realized"], a["residual"], a["liquidated"]) == (0, 0, 390)
    entry = dict(account=a, eligible=True, verified=100)
    assert adoption.decision([entry]) == ("暫不採用", "本期沒有賣出成交")
    a.update(sales=1, realized=-1)
    assert adoption.decision([entry])[0] == "暫不採用"


def test_decision_archive_keeps_removed_version(tmp_path):
    from quant_platform.research.decisions import DecisionStore

    store = DecisionStore(tmp_path)
    day = date(2026, 12, 11)
    for code in ["1101", "2330"]:
        store.keep("one", {day: [code]}, None, day)
        store.save()
    store.drop({"one"})
    saved = list((store.path.parent / "evidence" / "decisions").glob("*.gz"))
    assert len(saved) == 2
    edit = next(data for p in saved if (data := json.loads(gzip.decompress(p.read_bytes())))["one"]["before"])
    assert edit["one"]["before"]["days"][str(day)] == ["1101"]
    removed = next((store.path.parent / "evidence" / "removed").glob("*.gz"))
    assert json.loads(gzip.decompress(removed.read_bytes()))["one"]["days"][str(day)] == ["2330"]


def test_monthly_choice_and_no_retroactive_result(tmp_path, monkeypatch):
    monkeypatch.setattr(adoption.numbers, "numbers", lambda _: {"a": 9789, "b": 8038, "c": 12805})
    rows = [{"spec_hash": k, "tier": "T0", "combined": n} for n, k in enumerate("abc")]
    def evaluate(end, today, late=False, gain=1):
        listed = {"end": end, "rows": rows, "sessions": 69, "t0": 3}
        summary = {k: dict(date=end, wins=1, losses=0, realized=gain, costs=1, income=0,
                           fingerprint="f", recorded_at=end+"T16:00", engine="e", late_today=late,
                           kept=dict(gain=gain, bench_gain=0, ahead=gain, held_loss=0, paper=10)) for k in "abc"}
        return adoption.report(tmp_path, listed, rows, summary, datetime.fromisoformat(today+"T17:00"))
    start = evaluate("2026-12-11", "2026-12-13")
    assert start["status"] == "建議送審" and start["entries"][0]["verified"] == 0
    assert start["leader"] == 12805 and len(start["reviewed"]) == 3
    assert start["choice"]["best"] == "c"
    rows[0]["combined"] = 8
    next_day = evaluate("2026-12-14", "2026-12-14")
    assert next_day["choice"] == start["choice"] and next_day["leader"] == 9789
    assert next_day["entries"][0]["verified"] == 1
    assert adoption.decision(next_day["entries"][:1])[0] == "建議送審"
    revised = evaluate("2026-12-14", "2026-12-14", gain=3)
    assert not revised["entries"][0]["eligible"]
    assert revised["entries"][0]["verified"] == 0
    assert json.loads(next(tmp_path.rglob("close/2026-12-14.json")).read_text(encoding="utf-8"))["a"]["score"] == 1
    assert evaluate("2026-12-15", "2026-12-15", late=True)["entries"][0]["verified"] == 0
    assert evaluate("2026-12-15", "2026-12-16")["entries"] == []
    assert len(list(tmp_path.rglob("revisions/2026-12-14/*.json"))) == 1
    # Isolated tests don't have the host's official 2027 schedule. Unknown years must fail closed.
    instance = tmp_path / "fixture"
    calendar = instance / "market_calendar"
    calendar.mkdir(parents=True)
    (calendar / "twse_cache.json").write_text(json.dumps({
        "years": {"2027": {"closures": [{"date": "2027-01-01", "name": "元旦"}]}}
    }), encoding="utf-8")
    tmp_path = instance / "research"
    start = evaluate("2026-12-11", "2026-12-13")
    assert start["choice"]["best"] == "a"
    rows[2]["combined"] = 10
    december = evaluate("2026-12-31", "2026-12-31")
    assert december["choice"]["best"] == "a"
    rows[1]["combined"] = 11
    january = evaluate("2027-01-04", "2027-01-04")
    assert january["choice"]["best"] == "c"
    assert january["leader"] == 8038
    assert january["choice"]["selected"] == "2026-12-31"


def test_entire_list_can_win_without_fixed_comparators(tmp_path, monkeypatch):
    monkeypatch.setattr(adoption.numbers, "numbers", lambda _: {"a": 12, "b": 13})
    rows = [dict(spec_hash=k, tier="T0", combined=score) for k, score in (("a", .9), ("b", .8))]
    listed = dict(end="2026-12-11", rows=rows, sessions=60, t0=2)
    summary = {k: dict(date=listed["end"], wins=int(v>0), losses=int(v<0), realized=v, costs=1, income=0,
                       late=30, late_today=True, kept=dict(gain=v, bench_gain=-5, ahead=v+5, held_loss=0, paper=0))
               for k, v in (("a", -1), ("b", 2))}
    out = adoption.report(tmp_path, listed, rows, summary, datetime(2026,12,13,17))
    assert out["leader"] == 12 and out["positive"] == 1
    assert out["status"] == "建議送審" and "#13" in out["reason"]
    assert len(out["reviewed"]) == 2


def test_november_cutoff_is_taipei_time():
    import runpy
    from pathlib import Path
    cutoff = runpy.run_path(str(Path(__file__).parents[1] / "scripts/nov-decision.py"))["by_deadline"]
    assert cutoff("2026-11-30T15:59:59+00:00")
    assert not cutoff("2026-11-30T16:00:00+00:00")
    assert not cutoff(None)
