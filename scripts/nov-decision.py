"""Reconstruct the first T0 decision with only evidence recorded by the Taipei close of November 30."""
from datetime import date, datetime
from pathlib import Path
from collections import Counter
from math import prod
import json

from quant_platform.research import numbers, pool, stock_forward as sf
from quant_platform.research.categories import uses_0050
from quant_platform.research.daily import tier, FORWARD_SESSIONS
from quant_platform.research.evidence import preserve
from quant_platform.research.registry import TrialRegistry, newest

DAY = date(2026, 11, 30)
ROOT = Path("instance/research")


def by_deadline(stamp):
    if not stamp:
        return False
    at = datetime.fromisoformat(stamp)
    return (at.astimezone(sf.TAIPEI) if at.tzinfo else at).date() <= DAY


def accounts(files, runs):
    positions = {}
    wanted = {(k, sf._since_of(m)) for k, months in runs.items() for m in months}
    for path in files:
        with path.open("rb") as handle:
            offset = 0
            for line in handle:
                key = sf._marked(line, sf._RULE_MARK), sf._marked(line, sf._SINCE_MARK)
                if key in wanted:
                    day = sf._marked(line, sf._DAY_MARK)
                    stamp = sf._marked(line, b'"recorded_at": "')
                    if day <= DAY.isoformat() and by_deadline(stamp):
                        positions.setdefault(key, {})[day] = (path, offset)
                offset += len(line)
    for key, loc in positions.items():
        days = {}
        for path in {v[0] for v in loc.values()}:
            with path.open("rb") as handle:
                for day, (source, offset) in loc.items():
                    if source == path:
                        handle.seek(offset)
                        days[day] = json.loads(handle.readline())
        yield key, [days[d] for d in sorted(days)]


def main():
    lists, snapshot = {}, {}
    for cutoff in ["2026-08-31", "2026-09-30"]:
        snapshot = json.loads((ROOT / "rolling" / f"{cutoff}.json").read_text(encoding="utf-8"))
        assert by_deadline(snapshot["selected_at"]) and by_deadline(snapshot["holdout_refreshed_at"])
        lists[cutoff] = {g["rule_hash"] for g in snapshot["graded"] if g["passed"]}
    saved = {x["rule_hash"]: x for x in snapshot["holdout"]}
    runs = sf.chain_runs(lists, DAY)
    folder = ROOT / "forward/stocks"
    costs = sf.broker_costs(sf.BROKER)
    data, results, original, old_results = {}, {}, {}, {}
    for (key, since), days in accounts([folder / "log-archive.jsonl", folder / "log.jsonl"], runs):
        counted = sf.kept_by_day(days, costs)
        data[key, since] = {d["date"]: dict(contributed=d["contributed"], value=c["cash_back"],
                                            sold_value=c["cash_back"] + c["paper"], benchmark_value=c["bench_back"])
                            for d in days for c in [counted[d["date"]]]}
        # Before Dec 11, costs were allocated before adjusting quantities and reconciliation multiplied factors.
        adjusted = any(d.get("adjustments_today") for d in days)
        prior = [{**d, "adjustments_today": []} for d in days] if adjusted else days
        original[key, since] = (sf._counted_days({d["date"]: d for d in prior}, costs)
                                if adjusted else data[key, since])
        if since != "2026-10-01":
            continue
        c = counted[days[-1]["date"]]
        trades = sf.explain_trades(days, {}, 0)[1]
        old_days = []
        for d in days:
            changes = d.get("adjustments_today") or []
            old_days.append({**d, "adjustments_today": [
                dict(code=k, factor=prod(t["factor"] for t in changes if t["code"] == k))
                for k in {t["code"] for t in changes}]})
        old_results[key] = dict(problems=sf.reconcile(old_days).get(key, []),
                                realized=round(sf.explain_trades(prior, {}, 0)[1]["realized"], 2))
        ref = saved.get(key, {})
        results[key] = dict(problems=sf.reconcile(days).get(key, []), end=days[-1]["date"],
                            sales=trades["sells"], realized=round(trades["realized"], 2),
                            gain=round(c["gain"], 2), paper=round(c["paper"], 2), held_loss=round(c["held_loss"], 2),
                            bench=round(c["bench_gain"], 2), late=sum(d["late"] for d in days),
                            matches=all(ref.get(field) is not None and abs(ref[field]-v) <= 1 for field, v in
                                        [("ahead_kept", c["ahead"]), ("ahead_sold", c["ahead"] + c["paper"])]))
    chained = sf._chain_accounts(data, runs)
    prior_chain = sf._chain_accounts(original, runs)
    latest = newest(TrialRegistry(ROOT / "trials.jsonl").records(),
                    lambda x: x.kind == "candidate" and x.period == "recent" and by_deadline(x.created_at))
    ids = numbers.numbers(ROOT)
    rows = []
    for key, trial in latest.items():
        forward = chained.get(key)
        grade, _ = tier(trial.metrics, {**forward, "problems": results.get(key, {}).get("problems", [])} if forward else None)
        spec = pool._spec_of(ROOT, trial.report_file)
        rows.append(dict(spec_hash=key, tier=grade, uses_0050=uses_0050(spec), number=ids.get(key),
                         name=trial.spec_name, stale=bool(pool.stale_data(ROOT, spec, "2026-11-20")),
                         since_2020_excess=trial.metrics.get("since_2020_excess")))
    pool.combine(rows, chained)
    full = [r for r in rows if chained.get(r["spec_hash"], {}).get("sessions", 0) >= FORWARD_SESSIONS]
    passed = []
    for row in full:
        k = row["spec_hash"]
        if not row["uses_0050"] and not row["stale"] and row["tier"].startswith("T0") and "候選" not in row["tier"]:
            passed.append({**row, **results[k], **chained[k]})
    passed.sort(key=lambda x: -x["combined"])
    old_pass = set()
    for row in rows:
        k = row["spec_hash"]
        if k not in old_results or row["uses_0050"] or row["stale"]:
            continue
        old_grade, _ = tier(latest[k].metrics, {**prior_chain[k], "problems": old_results[k]["problems"]})
        if old_grade.startswith("T0") and "候選" not in old_grade:
            old_pass.add(k)
    print("舊版通過", len(old_pass), "名單差異", len(old_pass ^ {r["spec_hash"] for r in passed}),
          "賣出金額不同", [r["number"] for r in passed if old_results[r["spec_hash"]]["realized"] != r["realized"]],
          "通過者串接差異", sum(prior_chain[k] != chained[k] for k in old_pass), flush=True)
    print("兩份都過", len(set.intersection(*lists.values())), "滿期", len(full), "T0", Counter(x["tier"] for x in passed),
          "金額相符", sum(x["matches"] for x in passed), "有賣出淨利", sum(x["realized"] > 0 for x in passed),
          "本期計分不輸",sum(x["gain"] >= x["bench"] for x in passed),flush=True)
    for row in passed[:5]:
        print({k:v for k,v in row.items() if k not in ("parts","spec_hash","chain","combined_parts")},flush=True)
    preserve(ROOT / "adoption/v1", "november", passed)


if __name__ == "__main__":
    main()
