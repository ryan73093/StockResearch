"""2026-12-11 (docs/research/results.md「大搜尋的每週設定照五天平均重挑」, written before the run): the large searches' weekly
settings chosen again by what they earn as one account in five parts deciding on Monday … Friday.

Every search scored a weekly setting by the account that decides on each week's first session and took the best of
hundreds of thousands. The same rule on another weekday ends with about 40% more or less money, so the first places went
partly to the luckiest: picked by the five days' mean, the best 1% earned 1.5 and 1.7 points a year more in the years after
(build/measure_pick_by_five.py). Here the weekly settings that passed the earlier searches' first stage (``pool_rows``) are
walked on the GPU once for each weekday (``five_part``), the split account is scored, each set of signals keeps its best
setting, and the finalists — apart from each other — run in the full engine as the split rule (``blend.five_days``).

Beside them run as many finalists chosen the old way, by Monday's account alone (``ARMS``), as the split rule too: on the
years they were chosen from the first lot must look better, so only the forward accounts of both can say which is."""

from __future__ import annotations

import heapq
import json
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

VERSION = "fivescan-1.0.0"
FROM = "20261119"               # the searches from this day on end at the months' cutoffs (the earlier ones in 2020-09)
POOL, COUNT = 100_000, 80
KEY = ("factors", "universe", "weighting", "check", "hold")
ARMS = {"five": "照五天平均挑", "monday": "照星期一挑（對照）"}


def pool_rows(scans: Path, names: list[str], count: int = POOL, since: str = FROM) -> tuple[list[dict], dict[str, object]]:
    """The weekly settings that passed the first stage of the searches since ``since`` and whose signals the arrays have,
    each once: the ``count`` with the most excess on Monday's account, and how many there were."""
    known, best, read = set(names), {}, Counter()
    for folder in sorted(Path(scans).glob("scan-large-1.0.0-*")):
        if folder.name.split("-")[-2] < since:
            continue
        for path in sorted(folder.glob("screen-s*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if '"check": "weekly"' not in line:
                    continue
                row = json.loads(line)
                if not set(row["factors"]) <= known:
                    continue
                read[folder.name] += 1
                key = (tuple(sorted(row["factors"])), row["universe"], row["weighting"], row["hold"])
                if key not in best or row["excess"] > best[key]["excess"]:
                    best[key] = {"excess": row["excess"], **{name: row[name] for name in KEY}}
    top = heapq.nlargest(count, best.values(), key=lambda row: row["excess"])
    return [{**{name: row[name] for name in KEY}, "factors": sorted(row["factors"]), "monday": row["excess"], "named_hold": True}
            for row in top], {"searches": dict(read), "different": len(best), "walked": len(top)}


def weekday_checks(days) -> list[np.ndarray]:
    from quant_platform.research.blend import FIVE_DAYS
    from quant_platform.research.daily import check_days

    chosen = [check_days(list(days), "weekly", weekday) for weekday in FIVE_DAYS]
    return [np.array([day in found for day in days]) for found in chosen]


def five_part(walks: list[np.ndarray]) -> np.ndarray:
    """Daily returns of one account whose five equal parts each earned one walk's returns and were never put back to
    equal: the mean of the parts' values, not of their returns."""
    value = np.mean([np.cumprod(1 + walk, axis=-1) for walk in walks], axis=0)
    before = np.concatenate([np.ones_like(value[..., :1]), value[..., :-1]], axis=-1)
    return value / before - 1


def score(arrays, rows: list[dict], accounts, batch: int = 2048, job=None) -> dict[str, tuple[list[dict], np.ndarray]]:
    """For each arm — the split account, Monday's account alone — the ``rows`` that pass the first stage in both halves,
    with that account's figures, and their daily excess over 0050; ``accounts(chunk, checks)`` walks settings that share
    everything but their signals."""
    from quant_platform.research.scan import metrics, passes
    from quant_platform.research.scan_gpu import groups

    checks, years = weekday_checks(arrays.days), (arrays.days[-1] - arrays.days[0]).days / 365.25
    kept: dict[str, list[dict]] = {arm: [] for arm in ARMS}
    excess: dict[str, list[np.ndarray]] = {arm: [] for arm in ARMS}
    done = 0
    for _key, indexes in sorted(groups(rows).items()):
        for start in range(0, len(indexes), batch):
            chunk = [rows[index] for index in indexes[start:start + batch]]
            walks = [accounts(chunk, check) for check in checks]
            found = {"five": (five_part([walk for walk, _entries in walks]), np.mean([count for _walk, count in walks], axis=0)),
                     "monday": walks[0]}
            for arm, (returns, entries) in found.items():
                for row, mine, count in zip(chunk, returns, entries, strict=True):
                    judged = {**row, **metrics(mine, arrays.bench, years, float(count))}
                    if passes(judged, True):
                        kept[arm].append(judged)
                        excess[arm].append((mine - arrays.bench[: len(mine)]).astype(np.float16))
            done += len(chunk)
            if job:
                job.update(done=done, total=len(rows), current=f"五個決策日各走一次：{done:,}／{len(rows):,}（過 {len(kept['five']):,}）")
    return {arm: (kept[arm], np.array(excess[arm])) for arm in ARMS}


def choose(rows: list[dict], excess: np.ndarray, count: int = COUNT) -> list[dict]:
    """Best first: each set of signals by its best setting, skipping any whose daily excess moves with one already taken
    (``scan.EXCESS_CORRELATION_LIMIT``)."""
    from quant_platform.research.scan import EXCESS_CORRELATION_LIMIT

    seen, taken = set(), []
    for index in sorted(range(len(rows)), key=lambda number: -rows[number]["excess"]):
        key = tuple(sorted(rows[index]["factors"]))
        if key in seen:
            continue
        seen.add(key)
        mine = excess[index].astype(np.float64)
        if np.std(mine) == 0 or any(np.corrcoef(mine, other)[0, 1] > EXCESS_CORRELATION_LIMIT for _row, other in taken):
            continue
        taken.append((rows[index], mine))
        if len(taken) >= count:
            break
    return [row for row, _mine in taken]


def run(base: Path, research: Path, costs, count: int = COUNT, pool: int = POOL, job=None) -> dict[str, object]:
    from quant_platform.research import daily, scan
    from quant_platform.research.blend import five_days, run_blend_trial
    from quant_platform.research.pool import record_sources
    from quant_platform.research.registry import TrialRegistry
    from quant_platform.research.scan_gpu import Device
    from quant_platform.research.scan_gpu import accounts as gpu_accounts
    from quant_platform.research.scan_large import _with_room

    started, stamp = time.time(), datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = research / "scans" / f"{VERSION}-{stamp}"
    folder.mkdir(parents=True)
    newest = max(path.parent for path in (research / "scans").glob("scan-large-1.0.0-*/arrays/meta.json"))
    arrays = scan.load_arrays(newest)
    if job:
        job.update(current="讀前幾次大搜尋過快篩的每週設定", force=True)
    rows, read = pool_rows(research / "scans", arrays.names, pool)
    device = Device(arrays)
    scored = score(arrays, rows, lambda chunk, checks: _with_room(lambda part: gpu_accounts(device, part, costs, checks), chunk, job),
                   job=job)
    chosen = {arm: choose(*scored[arm], count) for arm in ARMS}
    passed = {arm: len(scored[arm][0]) for arm in ARMS}
    (folder / "chosen.json").write_text(json.dumps({"read": read, "passed": passed, "chosen": chosen}, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    del device, scored
    items: dict[str, dict] = {}                                   # rule hash → the rule and the arms that chose it
    for arm, picked in chosen.items():
        rules = [five_days(scan.to_rule(row)) for row in picked]
        record_sources(research, rules, f"大搜尋重挑 {folder.name}：{ARMS[arm]}")
        for row, rule in zip(picked, rules, strict=True):
            items.setdefault(rule.rule_hash, {"rule": rule, "arms": {}})["arms"][arm] = row["excess"]
    data, fp = daily.load(base)
    fingerprint, registry, cache, results = daily.fingerprint(base), TrialRegistry(research / "trials.jsonl"), {}, []
    for index, item in enumerate(items.values()):
        rule = item["rule"]
        if job:
            job.update(done=index, total=len(items), current=f"引擎（{index + 1}／{len(items)}）：{rule.name}", force=True)
        record, report = run_blend_trial(rule, base, registry, research / "reports", costs, data, fp, fingerprint, cache)
        results.append({"trial_id": record.trial_id, "rule_hash": rule.rule_hash, "name": rule.name, "arms": item["arms"],
                        "full_excess": report["full_period_excess"], "since_2020": report["since_2020"]["excess"],
                        "drawdown": report["strategy"]["max_drawdown"], "tier": daily.tier(record.metrics)[0]})
    summary = {"version": VERSION, "stamp": stamp, "arrays": str(newest), "read": read, "passed": passed,
               "finalists": {arm: len(picked) for arm, picked in chosen.items()},
               "both": sum(len(item["arms"]) == len(ARMS) for item in items.values()), "results": results,
               "tiers": {arm: dict(Counter(item["tier"] for item in results if arm in item["arms"])) for arm in ARMS},
               "minutes": round((time.time() - started) / 60, 1)}
    (folder / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary
