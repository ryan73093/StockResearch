"""2026-12-11 (docs/research/results.md「照引擎成交的帳戶來挑，之後真的比較好嗎」, written before the run): every setting the large
searches since 11/19 kept, judged again with the account traded as the engine trades (``scan_traded``).

Stage 1: each setting walks once on its own calendar; the platform's gate is read from its daily returns
(``scan_traded.owner_gate``) and the ones that pass are written block by block with their daily excess, so a stopped run
goes on. Stage 2: the
weekly settings with the most money from 2020-10 walk once more on each of Monday … Friday, a fifth of the money each, and
are ranked by that split account — a daily setting by its own. Stage 3: each set of signals by its best setting, best
first while ahead of 0050, skipping any whose daily excess moves with one already taken or with a rule of the pool that already passes; the
chosen run in the full engine and are registered."""

from __future__ import annotations

import json
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

VERSION = "scan-again-1.0.0"
FROM = "20261119"               # the searches from this day on end at the months' cutoffs (the earlier ones in 2020-09)
GROUP = ("universe", "weighting", "check", "hold")
BATCH = 4096                    # 2026-12-11: 15,000 settings a minute; 2,048 at once gave 9,000
WEEKLY, COUNT = 40_000, 80
KNOWN_LIMIT = 0.9               # near a rule of the pool that passes: the same strategy again
WALKED = ("equal", "inverse_vol", "inverse_beta")    # the weightings the accounts walk (12/12: not "rank")
REJECTED = "scan-rejected-1.0.0"    # 2026-12-12: what the old screen threw away (results「舊快篩丟掉的 1,780 萬組…」)
QUIET = (13 * 60 + 20, 14 * 60 + 40)   # weekdays, minutes of the day: the after-close orders


def stored(scans: Path, names: list[str], since: str = FROM) -> tuple[dict[tuple, list[tuple[int, ...]]], dict[str, int]]:
    """Every different setting the searches since ``since`` kept whose signals the arrays have: (universe, weighting,
    check, hold) → its signal sets as positions in ``names``, sorted; and how many each search gave first."""
    place = {name: number for number, name in enumerate(names)}
    found: dict[tuple, set[tuple[int, ...]]] = {}
    first: Counter = Counter()
    for folder in sorted(Path(scans).glob("scan-large-1.0.0-*")):
        if folder.name.split("-")[-2] < since:
            continue
        for path in sorted(folder.glob("screen-s*.jsonl")):
            with path.open(encoding="utf-8") as lines:
                for line in lines:
                    row = json.loads(line) if line.strip() else None
                    if row is None or not all(name in place for name in row["factors"]):
                        continue
                    one = tuple(sorted(place[name] for name in row["factors"]))
                    group = found.setdefault(tuple(row[key] for key in GROUP), set())
                    if one not in group:
                        group.add(one)
                        first[folder.name] += 1
    return {key: sorted(found[key]) for key in sorted(found)}, dict(first)


def items_of(group: tuple, sets, names: list[str]) -> list[dict]:
    return [{"factors": [names[number] for number in one], **dict(zip(GROUP, group, strict=True)), "named_hold": True}
            for one in sets]


def _blocks(settings: dict[tuple, list[tuple[int, ...]]]):
    for group, sets in settings.items():
        for start in range(0, len(sets), BATCH):
            yield group, sets[start:start + BATCH]


def _wait_quiet(job=None, now=datetime.now, sleep=time.sleep) -> None:
    """Weekdays 13:20-14:40 the after-close orders run (D-031): a block about to be walked waits (2026-12-12: a walk of
    the thrown-away settings takes about 20 hours)."""
    while True:
        moment = now()
        minute = moment.hour * 60 + moment.minute
        if moment.weekday() >= 5 or not QUIET[0] <= minute < QUIET[1]:
            return
        if job:
            job.update(current="13:20～14:40 盤後單時段，研究程式避開", force=True)
        sleep(60)


def first_stage(folder: Path, settings, arrays, walk, job=None, total: int | None = None) -> list[dict]:
    """The settings that pass the platform's gate on their own calendar, with its figures and where their daily excess is
    (``first-<block>.jsonl`` and ``.npy``; a block already written is read, not walked again). ``settings``: by group,
    or (2026-12-12) (group, sets) blocks in a fixed order, with about how many there are in ``total``."""
    from quant_platform.research.scan_traded import owner_gate

    if isinstance(settings, dict):
        settings, total = _blocks(settings), sum(map(len, settings.values()))
    total = total or 0
    done, number, kept, began, walked = 0, 0, [], time.time(), 0
    for group, sets in settings:
        path = folder / f"first-{number:05d}.jsonl"
        if path.is_file():
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        else:
            _wait_quiet(job)
            items = items_of(group, sets, arrays.names)
            returns = walk(items)
            judged = owner_gate(returns, arrays.bench, arrays.days)
            passed = np.flatnonzero(judged["passes"])
            np.save(path.with_suffix(".npy"), (returns[passed] - arrays.bench[: returns.shape[1]]).astype(np.float16))
            rows = [{**items[index], "at": [path.with_suffix(".npy").name, place],
                     **{key: round(float(judged[key][index]), 4) for key in ("ratio", "three", "one", "fall", "gap")}}
                    for place, index in enumerate(passed)]
            partial = path.with_suffix(".partial")
            partial.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
            partial.replace(path)
            walked += len(items)
        kept += rows
        number, done = number + 1, done + len(sets)
        if job:
            rate = walked / max(time.time() - began, 1e-9) * 60
            job.update(done=done, total=max(total, done), current=f"照引擎成交各走一次：{done:,}／{total:,}（過門檻 {len(kept):,}，每分鐘 {rate:,.0f} 組，"
                                                                 f"還要 {max(total - done, 0) / max(rate, 1) / 60:.1f} 小時）")
    return kept


def _holds(space: dict, group: tuple[str, ...], key: tuple) -> bool:
    return (len(group) in space["sizes"] and key in space["keys"] and space["names"].issuperset(group)
            and (not space["required"] or not space["required"].isdisjoint(group)))


def rejected_blocks(scans: Path, names: list[str], kept: dict[tuple, set], counts: Counter, since: str = FROM):
    """(group, sets) blocks, in a fixed order, of every setting the searches since ``since`` walked and did not keep
    (each search's ``progress.json``: its signals, sizes, required signals, holdings, universes and weightings); one an
    earlier search's space holds is left to that one. ``counts``: how many each search adds (2026-12-12)."""
    from itertools import combinations

    from quant_platform.research import scan_large

    place = {name: index for index, name in enumerate(names)}
    earlier: list[dict] = []
    for folder in sorted(scans.glob(f"{scan_large.VERSION}-*")):
        if folder.name.split("-")[-2] < since or not (folder / "progress.json").is_file():
            continue
        progress = json.loads((folder / "progress.json").read_text(encoding="utf-8"))
        order = scan_large.keys(tuple(progress["holds"]), tuple(progress["universes"]),
                                tuple(progress.get("weightings") or scan_large.WEIGHTINGS))
        space = {"names": set(progress["names"]), "sizes": set(progress["sizes"]), "keys": set(order),
                 "required": set(progress.get("required") or ())}
        for size in progress["sizes"]:
            for key in order:
                held, batch = kept.get(key, set()), []
                for group in combinations(progress["names"], size):
                    if space["required"] and space["required"].isdisjoint(group) or not all(name in place for name in group):
                        continue
                    one = tuple(sorted(place[name] for name in group))
                    if one in held or any(_holds(other, group, key) for other in earlier):
                        continue
                    batch.append(one)
                    if len(batch) == BATCH:
                        counts[folder.name] += len(batch)
                        yield key, batch
                        batch = []
                if batch:
                    counts[folder.name] += len(batch)
                    yield key, batch
        earlier.append(space)


def returns_of(rows: list[dict], walk, checks) -> np.ndarray:
    """Each row's daily returns: a weekly setting as one account of five parts deciding on different weekdays, a daily one
    as it is. ``walk(items, check, share)`` takes settings that share everything but their signals."""
    from quant_platform.research.scan_five import five_part
    from quant_platform.research.scan_gpu import groups

    output: np.ndarray | None = None
    for _key, indexes in groups(rows).items():
        for start in range(0, len(indexes), BATCH):
            part = indexes[start:start + BATCH]
            items = [rows[index] for index in part]
            found = (five_part([walk(items, check, 1 / len(checks)) for check in checks]) if items[0]["check"] == "weekly"
                     else walk(items))
            if output is None:
                output = np.zeros((len(rows), found.shape[1]), dtype=np.float32)
            output[part] = found
    return output if output is not None else np.zeros((0, 0), dtype=np.float32)


def second_stage(folder: Path, rows: list[dict], arrays, walk, checks, weekly: int = WEEKLY, job=None) -> list[dict]:
    """Every row with its ``score``: the money from 2020-10 over 0050's, of the split account for the ``weekly`` richest
    weekly settings (the others are left out), whether that one passes the gate too (``split_passes``) and where its
    daily excess is."""
    from quant_platform.research.scan_traded import owner_gate

    daily = [{**row, "score": row["ratio"]} for row in rows if row["check"] != "weekly"]
    best = sorted((row for row in rows if row["check"] == "weekly"), key=lambda row: -row["ratio"])[:weekly]
    if job:
        job.update(current=f"每週的 {len(best):,} 組再從五個決策日各走一次", force=True)
    returns = returns_of(best, walk, checks)                       # all at once: a walk costs the same for one or thousands
    for number, start in enumerate(range(0, len(best), BATCH)):
        part = returns[start:start + BATCH]
        judged, name = owner_gate(part, arrays.bench, arrays.days), f"second-{number:05d}.npy"
        np.save(folder / name, (part - arrays.bench[: part.shape[1]]).astype(np.float16))
        for index, row in enumerate(best[start:start + BATCH]):
            row.update(score=round(float(judged["ratio"][index]), 4), split_passes=bool(judged["passes"][index]), at=[name, index])
    return daily + best


def written(folder: Path, rows: list[dict]) -> np.ndarray:
    """The rows' daily excess, read where the stages put it."""
    found: dict[str, np.ndarray] = {}
    output = []
    for row in rows:
        name, place = row["at"]
        if name not in found:
            found[name] = np.load(folder / name, mmap_mode="r")
        output.append(np.asarray(found[name][place], dtype=np.float32))
    return np.array(output)


def _unit(excess: np.ndarray) -> np.ndarray:
    centred = excess - excess.mean(axis=1, keepdims=True)
    size = np.linalg.norm(centred, axis=1, keepdims=True)
    return centred / np.where(size > 0, size, 1.0)


def choose(rows: list[dict], excess_of, known: np.ndarray, count: int = COUNT, chunk: int = 512) -> tuple[list[dict], Counter]:
    """Best ``score`` first as far as 0050's money, one setting a set of signals, none moving with one taken (``scan.EXCESS_CORRELATION_LIMIT``)
    or with a ``known`` one (KNOWN_LIMIT); ``excess_of(rows)``: their daily excess over 0050. Also how many were skipped
    and why."""
    from quant_platform.research.scan import EXCESS_CORRELATION_LIMIT

    seen, best = set(), []
    for row in sorted(rows, key=lambda item: -item["score"]):
        key = tuple(sorted(row["factors"]))
        if key not in seen and row["score"] > 1:
            seen.add(key)
            best.append(row)
    taken, kept, why = [], [], Counter()
    for start in range(0, len(best), chunk):
        part = best[start:start + chunk]
        units = _unit(excess_of(part))
        near_known = (units @ _unit(known).T).max(axis=1) if len(known) else np.zeros(len(part))
        for row, unit, near in zip(part, units, near_known, strict=True):
            if near > KNOWN_LIMIT:
                why["和選手池過門檻的太像"] += 1
            elif any(float(unit @ other) > EXCESS_CORRELATION_LIMIT for other in kept):
                why["和已選的太像"] += 1
            else:
                taken.append({**row, "near_known": round(float(near), 3)})
                kept.append(unit)
            if len(taken) >= count:
                return taken, why
    return taken, why


def passing_settings(research: Path, names: list[str]) -> list[dict]:
    """The pool's passing single rules that are exactly a setting the searches walk (``scan.to_rule`` gives their hash)."""
    from quant_platform.research import scan
    from quant_platform.research.daily import PASSING_TIERS, RECENT_END, tier
    from quant_platform.research.registry import TrialRegistry, newest

    latest = newest(TrialRegistry(Path(research) / "trials.jsonl").records(),
                    lambda record: record.kind == "candidate" and record.period == "recent")
    found = []
    for record in latest.values():
        metrics = record.metrics or {}
        if metrics.get("end") != RECENT_END.isoformat() or tier(metrics)[0] not in PASSING_TIERS:
            continue
        try:
            spec = json.loads((Path(research) / "reports" / record.report_file).read_text(encoding="utf-8"))["spec"]
        except (OSError, ValueError, KeyError):
            continue
        factors = spec.get("factors") or {}
        if (spec.get("kind") == "blend" or not factors or not set(factors) <= set(names) or set(factors.values()) != {1.0}
                or spec.get("weighting", "equal") not in WALKED):
            continue
        row = {"factors": sorted(factors), "universe": "large" if spec.get("large_caps") else "all",
               "weighting": spec.get("weighting", "equal"), "check": spec.get("check", "daily"), "named_hold": True,
               "hold": "trend" if spec.get("hold") == "trend" else "days" if spec.get("min_hold") else "free"}
        if scan.to_rule(row).rule_hash == record.spec_hash:
            found.append(row)
    return found


def pick(research: Path, folder: Path, arrays, market, costs, rows: list[dict], weekly: int = WEEKLY, count: int = COUNT,
         split_gate: bool = False, job=None) -> tuple[list[dict], Counter, int]:
    """Stages 2 and 3 on rows that passed the first (also the new large searches', ``scan_large.run``): the chosen rows,
    what was skipped and why, and how many of the pool's passing rules they were kept apart from. ``split_gate``: a
    weekly setting must pass the gate as the split account too."""
    from quant_platform.research import scan_five, scan_traded
    from quant_platform.research.scan_gpu import Device
    from quant_platform.research.scan_large import _with_room

    accounts = scan_traded.Accounts(Device(arrays), market)

    def walk(items: list[dict], check=None, share: float = 1.0) -> np.ndarray:
        return _with_room(lambda part: accounts(part, costs, check, share)[0], items, job)

    checks = scan_five.weekday_checks(arrays.days)
    scored = second_stage(folder, rows, arrays, walk, checks, weekly, job)
    if split_gate:
        scored = [row for row in scored if row["check"] != "weekly" or row["split_passes"]]
    bench = arrays.bench[: len(arrays.days) - 1]
    known = passing_settings(research, arrays.names)
    if job:
        job.update(current=f"挑彼此不像的（選手池過門檻的 {len(known):,} 個先走一次）", force=True)
    chosen, skipped = choose(scored, lambda part: written(folder, part),
                             returns_of(known, walk, checks) - bench if known else np.zeros((0, len(bench))), count)
    return chosen, skipped, len(known)


def run(base: Path, research: Path, costs, folder: Path | None = None, weekly: int = WEEKLY, count: int = COUNT,
        split_gate: bool = False, job=None, rejected: bool = False) -> dict[str, object]:
    """All three stages on what the searches since FROM kept (``rejected``: on what they walked and did not keep,
    2026-12-12); ``folder``: a stopped run to go on with."""
    from quant_platform.research import daily, scan, scan_traded
    from quant_platform.research.pool import record_sources
    from quant_platform.research.registry import TrialRegistry
    from quant_platform.research.scan_gpu import Device
    from quant_platform.research.scan_large import _with_room

    started, stamp = time.time(), datetime.now().strftime("%Y%m%d-%H%M%S")
    scans = research / "scans"
    newest = max(path.parent for path in scans.glob("scan-large-1.0.0-*/arrays/meta.json"))
    arrays = scan.load_arrays(newest)
    market = scan_traded.load_market(newest)
    if market is None:
        if job:
            job.update(current="讀行情：漲跌停、成交值、入金日", force=True)
        data, fp = daily.load(base)
        market = scan_traded.write_market(data, fp, arrays.days, newest)
        del data, fp
    if folder is None:
        folder = scans / f"{REJECTED if rejected else VERSION}-{stamp}"
        folder.mkdir(parents=True)
    if job:
        job.update(current="讀大搜尋留下的設定", force=True)
    settings, read = stored(scans, arrays.names)
    total = sum(map(len, settings.values()))
    if rejected:
        stated = sum(json.loads(path.read_text(encoding="utf-8"))["total"] for path in sorted(scans.glob("scan-large-1.0.0-*/progress.json"))
                     if path.parent.name.split("-")[-2] >= FROM)
        read = Counter()
        settings, total = rejected_blocks(scans, arrays.names, {group: set(sets) for group, sets in settings.items()}, read), stated - total
    accounts = scan_traded.Accounts(Device(arrays), market)

    def walk(items: list[dict]) -> np.ndarray:
        return _with_room(lambda part: accounts(part, costs)[0], items, job)

    rows = first_stage(folder, settings, arrays, walk, job, total)
    walked = sum(read.values()) if rejected else total
    del accounts, walk
    chosen, skipped, known = pick(research, folder, arrays, market, costs, rows, weekly, count, split_gate, job)
    (folder / "chosen.json").write_text(json.dumps({"read": read, "settings": walked, "passed": len(rows),
                                                    "skipped": skipped, "chosen": chosen}, ensure_ascii=False, indent=1), encoding="utf-8")
    rules = [scan.to_rule(row) for row in chosen]
    record_sources(research, rules, f"{'大搜尋舊快篩丟掉的照引擎成交重走' if rejected else '大搜尋照引擎成交重排'} {folder.name}")
    data, fp = daily.load(base)
    fingerprint, registry, cache, results = daily.fingerprint(base), TrialRegistry(research / "trials.jsonl"), {}, []
    for index, (row, rule) in enumerate(zip(chosen, rules, strict=True)):
        if job:
            job.update(done=index, total=len(rules), current=f"引擎（{index + 1}／{len(rules)}）：{rule.name}", force=True)
        record, report = daily.run_trial(rule, base, registry, research / "reports", costs, data, fp, fingerprint, cache, stamp)
        results.append({"trial_id": record.trial_id, "rule_hash": rule.rule_hash, "name": rule.name, "score": row["score"],
                        "near_known": row["near_known"], "split_passes": row.get("split_passes"),
                        "since_2020": report["since_2020"]["excess"], "drawdown": report["strategy"]["max_drawdown"],
                        "tier": daily.tier(record.metrics)[0]})
    summary = {"version": REJECTED if rejected else VERSION, "stamp": stamp, "arrays": str(newest), "read": dict(read), "settings": walked,
               "passed": len(rows), "passed_by_check": dict(Counter(row["check"] for row in rows)), "skipped": dict(skipped),
               "known": known, "finalists": len(chosen), "tiers": dict(Counter(item["tier"] for item in results)),
               "passing": sum(item["tier"] in daily.PASSING_TIERS for item in results), "results": results,
               "minutes": round((time.time() - started) / 60, 1)}
    (folder / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary
