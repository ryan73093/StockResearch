"""Conditional random controls, never written into the forward tracker or candidate list."""
import hashlib
import json
import random
import runpy
from bisect import bisect_left
from collections import Counter
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from quant_platform.research import blend, daily, decisions, stock_forward, stock_rules
from quant_platform.research.chips import ChipStore
from quant_platform.research.costs import broker_costs
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

study = runpy.run_path(str(Path(__file__).with_name("health-study.py")))
ROOT = study["ROOT"]
DRAWS = 100
SEED = 20261216


def same_thirds(values, target):
    return (np.ceil(values * 3) == np.ceil(target * 3)).all(axis=1)


class Peers:
    def __init__(self, history, panel, start, strict=False, pairs=False):
        self.strict = strict
        self.pairs = pairs
        self.anchor = bisect_left(panel.sessions, start) - 1
        self.groups = {}
        self.fp = daily.FactorPanel(panel, chips=ChipStore(history, panel.sessions, panel.symbols, panel.close))
        self.cap = self.fp.matrix("market_cap")
        path = history / daily.INDUSTRY_FILE
        self.industry_sha = hashlib.sha256(path.read_bytes()).hexdigest()
        self.industry = {}
        for row in sorted(json.loads(path.read_text(encoding="utf-8"))["data"], key=lambda x: x["date"]):
            if row["date"] < start.isoformat() and row["type"] == "twse" and row["industry_category"]:
                self.industry[row["stock_id"] + ".TW"] = row["industry_category"]
        self.features = {}
        self.pools = {}

    def group(self, rule, symbol):
        key = rule.min_price, rule.min_turnover, rule.min_history, rule.large_caps
        if key not in self.groups:
            metrics = self.metrics(self.anchor)
            buckets = {}
            for i in np.flatnonzero(self.fp.eligible(rule, self.anchor)):
                name = self.fp.symbols[i]
                industry = self.industry.get(name)
                if industry and np.isfinite(metrics[i]).all():
                    bucket = (industry, *np.ceil(metrics[i] * 3))
                    buckets.setdefault(bucket, []).append((name, metrics[i]))
            self.groups[key] = {s: pool for pool in buckets.values() for s, _ in pool}
        return self.groups[key].get(symbol, [])

    def metrics(self, pos):
        if pos < 60:
            raise ValueError("歷史不足")
        if pos not in self.features:
            p = self.fp.panel
            with np.errstate(invalid="ignore", divide="ignore"):
                ret = p.filled[:, pos-59:pos+1] / p.filled[:, pos-60:pos] - 1
                market = p.benchmark[pos-59:pos+1] / p.benchmark[pos-60:pos] - 1
                centered = market - market.mean()
                beta = ret @ centered / (centered @ centered)
                raw = np.column_stack((self.cap[:, pos], ret.std(axis=1), beta))
            raw[~np.isfinite(raw)] = np.nan
            self.features[pos] = pd.DataFrame(raw).rank(pct=True).to_numpy()
        return self.features[pos]

    def choices(self, rule, when, symbol):
        pos = self.fp.index[when] - 1
        key = pos, rule.min_price, rule.min_turnover, rule.min_history, rule.large_caps, symbol
        if key not in self.pools:
            group = self.industry.get(symbol)
            metrics = self.metrics(pos)
            target = metrics[self.fp.row[symbol]]
            rows = np.flatnonzero(self.fp.eligible(rule, pos))
            if self.strict:
                rows = rows[same_thirds(metrics[rows], target)]
            distances = np.abs(metrics[rows] - target)
            options = [(float(diff.sum()), self.fp.symbols[i], diff) for i, diff in zip(rows, distances)
                       if group and self.industry.get(self.fp.symbols[i]) == group
                       and np.isfinite(diff).all() and self.fp.symbols[i] != symbol]
            self.pools[key] = sorted(options, key=lambda entry: entry[:2])
        return self.pools[key]


def draw_pairs(schedule, rng):
    # Materialise each fixed permutation lazily. Its universe is frozen before the account starts.
    mapping, gaps, ranks, weights = {}, {}, {}, {}
    missing = total = 0
    delta = np.zeros(3)
    for day, picks, sizes, entries in schedule:
        for symbol, group in entries:
            if symbol not in mapping:
                mapping[symbol] = symbol
                if len(group) > 1:
                    order = list(group)
                    rng.shuffle(order)
                    for (a, x), (b, y) in zip(order, order[1:] + order[:1]):
                        mapping[a] = b
                        gaps[a] = np.abs(x - y)
            total += 1
            if symbol == mapping[symbol]:
                missing += 1
            else:
                delta += gaps[symbol]
        ranks[day] = [mapping[s] for s in picks]
        if sizes:
            weights[day] = {mapping[s]: sizes[s] for s in picks}
    if len(set(mapping.values())) != len(mapping):
        raise RuntimeError("期初置換非一對一")
    return ranks, weights, missing, total, delta


def draw(schedule, rng):
    # Keep a substitute until its original leaves. Never assign two slots the same security.
    ranks, weights, mapping = {}, {}, {}
    missing = total = 0
    differences = np.zeros(3)
    for day, picks, sizes, choices in schedule:
        mapping = {s: mapping[s] for s in picks if s in mapping}
        used = set(mapping.values())
        outgoing = set(picks)
        for s, options in choices:
            total += 1
            available = []
            for _, other, delta in options:
                if other not in used and other not in outgoing:
                    available.append((other, delta))
                    if len(available) == 5:
                        break
            if available:
                chosen, distance = rng.choice(available)
                differences += distance
            else:
                # Report unmatched slots, leaving their exposure unchanged where possible.
                missing += 1
                if s in used:
                    return None
                chosen = s
            used.add(chosen)
            mapping[s] = chosen
        ranks[day] = [mapping[s] for s in picks]
        if sizes:
            weights[day] = {mapping[s]: sizes[s] for s in picks}
    return ranks, weights, missing, total, differences


def prepare(store, name, rule, end, peers):
    fixed, sizing = store.fixed(name), store.sized(name)
    if not fixed or fixed["through"] < end or not sizing or sizing["through"] < end.isoformat():
        raise ValueError("未留完整決策或部位")
    if sizing.get("parked") or rule.core:
        raise ValueError("非全個股")
    exposure = {date.fromisoformat(d): v for d, v in sizing["exposure"].items()}
    weights = {date.fromisoformat(d): v for d, v in sizing["weights"].items()}
    schedule = []
    before = set()
    for d, picks in sorted(fixed["days"].items()):
        if d > end:
            continue
        sizes = weights.get(d)
        if sizes and set(sizes) != set(picks):
            raise ValueError("權重和名單不符")
        choices = [(s, peers.group(rule, s) if peers.pairs else peers.choices(rule, d, s))
                   for s in picks if s not in before]
        schedule.append((d, picks, sizes, sorted(choices, key=lambda x: len(x[1]))))
        before = set(picks)
    return rule, fixed["days"], weights, exposure, schedule


def merged_cash(data, costs, end, books):
    # Match BlendAccount.run and the stored forward record's precision before charging fees.
    units = Counter()
    cash = 0.0
    for balance, positions in books:
        units.update(positions)
        cash += balance
    holdings = [dict(code=s.split(".")[0], units=round(n, 6), close=data.last_close(s, end) or 0)
                for s, n in units.items()]
    record = dict(cash=round(cash, 2), holdings=holdings, contributed=0, benchmark_value=0)
    return stock_forward.sell_all(record, costs)["cash_back"]


def replay(data, costs, start, end, parts, rng=None, pairs=False, split=None):
    runs, ledger = [], []
    books = []
    total = missing = 0
    differences = np.zeros(3)
    for plan, (rule, ranks, weights, exposure, schedule) in parts:
        if rng is not None:
            result = draw_pairs(schedule, rng) if pairs else draw(schedule, rng)
            if result is None:
                return None
            ranks, weights, lost, slots, delta = result
            missing += lost
            total += slots
            differences += delta
        logs = [] if rng is None else None
        snapshots = {}
        runs.append(daily.simulate_daily(data, rule, costs, start, end, ranks, plan, ledger=logs, snapshots=snapshots,
                                         weights=weights or None, exposure=exposure or None))
        books.append(snapshots[runs[-1].days[-1]])
        for t in logs or []:
            if t["side"] in ("BUY", "SELL"):
                ledger.append((t["day"].isoformat(), t["symbol"].split(".")[0], t["side"],
                               round(t["shares"], 6), t["price"], t["fee"], t["tax"], rule.execution))
    ledger.sort(key=lambda t: t[0])
    run = blend.combine("control", runs)
    if split is not None:
        split.append(round(run.sold_value, 2))
    run.sold_value = merged_cash(data, costs, run.days[-1], books)
    return run, ledger, missing, total, differences


def evaluate(book, data, costs, store, peers):
    row, item, days = book
    start, end = date.fromisoformat(row["since"]), date.fromisoformat(row["date"])
    plan = stock_forward.plan_of(item, data.sessions)
    name = decisions.key(row["rule"], start)
    if item["kind"] == "blend":
        mix = blend.BlendRule.model_validate(item["rule"])
        parts = [(blend.scaled(plan, s.share), prepare(store, f"{name}#{i}", s.rule, end, peers))
                 for i, s in enumerate(mix.sleeves)]
    else:
        parts = [(plan, prepare(store, name, daily.DailyRule.model_validate(item["rule"]), end, peers))]
    split = []
    original, ledger, *_ = replay(data, costs, start, end, parts, split=split)
    if abs(original.sold_value - stock_forward.sell_all(days[-1], costs)["cash_back"]) > .01:
        raise ValueError("原帳戶清算額不同")
    expected = [(d["date"], t["code"], t["side"], t["shares"], t["price"], t["fee"], t["tax"])
                for d in days for t in d["trades_today"]]
    if [t[:-1] for t in ledger] != expected:
        raise ValueError("逐筆交易不同")
    if ([d.isoformat() for d in original.days] != [d["date"] for d in days]
            or any(abs(d["value"] - v) > .01 for d, v in zip(days, original.values, strict=True))):
        raise ValueError("每日資產不同")
    rng = random.Random(str(SEED) + row["rule"])
    samples = []
    missing = total = 0
    delta = np.zeros(3)
    for _ in range(DRAWS):
        result = replay(data, costs, start, end, parts, rng, peers.pairs, split)
        if result is None:
            continue
        run, _, lost, slots, diff = result
        if run.contributions != original.contributions:
            raise RuntimeError("對照組入金不一致")
        samples.append(round(run.sold_value, 2))
        missing += lost
        total += slots
        delta += diff
    slots = Counter(study["slot"](t[-1], t[2], date.fromisoformat(t[0])) for t in ledger if round(t[3]) % 1000)
    stats = dict(timing=slots, executions=[t[-1] for t in ledger],
                 split=dict(actual=split[0], samples=split[1:]), liquidation="merged",
                 samples=samples, missing=missing, total=total, actual=round(original.sold_value, 2),
                 contributed=days[-1]["contributed"], gaps=(delta / (total - missing)).tolist() if total > missing else None)
    if len(samples) < DRAWS or total == missing:
        return dict(stats, issue="抽樣不完整或無法配對")
    values = np.asarray(samples)
    return dict(stats, gap=round(float(stats["actual"] - np.median(values)), 2),
                percentile=float(((values < stats["actual"]).sum() + .5 * (values == stats["actual"]).sum()) / DRAWS))


def main(job, strict=False, pairs=False):
    source, books = study["cohort"](ROOT)
    history = ROOT / "history"
    store = decisions.DecisionStore(ROOT)
    costs = broker_costs("cathay")
    start = date.fromisoformat(books[0][0]["since"])
    end = date.fromisoformat(books[0][0]["date"])
    print(source, start, end, len(books), "載入上市個股", flush=True)
    job.update(total=len(books), current="載入上市個股及已留存決策", force=True)
    data = stock_rules.load_stock_data(history, start.year - stock_rules.WARMUP_YEARS, end.year)
    peers = Peers(history, stock_rules.Panel(data), start, strict, pairs)
    anchor = peers.fp.sessions[peers.anchor].isoformat() if pairs else None
    if anchor:
        print("凍結股票池", anchor, flush=True)
    results = []
    for i, book in enumerate(books, 1):
        row, item, _ = book
        try:
            if item["rule"].get("universe", "twse") != "twse":
                raise ValueError("非上市股票池")
            stats = evaluate(book, data, costs, store, peers)
        except ValueError as exc:
            stats = dict(issue=str(exc)[:120])
        results.append(dict(number=row["number"], rule=row["rule"], **stats))
        job.update(done=i, current=f"已核對 #{row['number']}，每戶 {DRAWS} 次")
        if i % 20 == 0 or i == 1:
            print(i, Counter(r.get("issue", "完成") for r in results), flush=True)
    good = [r for r in results if "gap" in r]
    print("覆蓋", len(good), "缺漏", Counter(r["issue"] for r in results if "issue" in r))
    if good:
        print("清算高於對照中位數", sum(r["gap"] > 0 for r in good), "差額中位數", np.median([r["gap"] for r in good]),
              "未配比例", sum(r["missing"] for r in good) / sum(r["total"] for r in good),
              "排名絕對差均值", np.mean([r["gaps"] for r in good], axis=0))
    for r in results:
        if r["number"] in (12805, 8038, 9789):
            print({k: v for k, v in r.items() if k not in ("samples", "rule", "executions")})
    fingerprint = hashlib.sha256()
    for pos, values in sorted(peers.features.items()):
        fingerprint.update(peers.fp.sessions[pos].isoformat().encode())
        fingerprint.update(values.tobytes())
    folder = "controls-pairs" if pairs else ("controls-thirds" if strict else "controls")
    preserve(study["DEST"], folder,
             dict(source=source, seed=SEED, draws=DRAWS, engine=daily.ENGINE_VERSION, anchor=anchor,
                  features=fingerprint.hexdigest(), industry=peers.industry_sha, rows=results))
    if not good:
        raise RuntimeError("沒有可用的對照")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--thirds", action="store_true")
    mode.add_argument("--pairs", action="store_true")
    args = parser.parse_args()
    method = "期初一對一" if args.pairs else ("同業三等分" if args.thirds else "同業近鄰")
    flag = " --pairs" if args.pairs else (" --thirds" if args.thirds else "")
    with JobLog(ROOT).start("選股隨機對照：" + method, "scripts/health-control.py" + flag) as job:
        main(job, args.thirds, args.pairs)
