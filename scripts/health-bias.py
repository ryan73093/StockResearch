"""Search diagnostics on shared monthly active returns, not a gate or cash-flow score."""
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog
from quant_platform.research.registry import TrialRegistry

ROOT = Path("instance/research")


def bootstrap(panel, length, draws=5000, seed=20261216):
    """Resample common circular blocks after imposing zero mean per rule."""
    months, count = panel.shape
    if not np.isfinite(panel).all() or months < length or not count:
        raise ValueError("月資料不完整")
    rng = np.random.default_rng(seed)
    means = panel.mean(axis=0)
    centered = panel - means
    sizes = sorted({min(n, count) for n in (10, 100, 1000, count)})
    samples = {n: [] for n in sizes}
    for offset in range(0, draws, 128):
        batch = min(draws - offset, 128)
        starts = rng.integers(months, size=(batch, (months + length - 1) // length))
        idx = ((starts[:, :, None] + np.arange(length)) % months).reshape(batch, -1)[:, :months]
        weights = np.zeros((batch, months))
        np.add.at(weights, (np.arange(batch)[:, None], idx), 1 / months)
        values = weights @ centered
        for n in sizes:
            samples[n].extend(values[:, :n].max(axis=1).tolist())
    return [dict(settings=n, best=float(means[:n].max()), null_median=float(np.median(samples[n])),
                 null95=float(np.quantile(samples[n], .95)),
                 p=(1 + sum(v >= means[:n].max() for v in samples[n])) / (draws + 1)) for n in sizes]


def main(job):
    stat = max((ROOT / "stats").glob("daily-recent-*.json"))
    raw = stat.read_bytes()
    stats = json.loads(raw)
    rows = {c["trial_id"]: c for c in stats["candidates"]}
    records = [r for r in TrialRegistry(ROOT / "trials.jsonl").records() if r.trial_id in rows]
    if len(records) != len(rows) or len({r.spec_hash for r in records}) != len(records):
        raise ValueError("統計檔與試驗登錄對不上")
    series, ids, skips = [], [], Counter()
    through = None
    for i, r in enumerate(sorted(records, key=lambda x: x.trial_id)):
        if i % 500 == 0:
            job.update(done=i, total=len(records), current=f"讀取 #{r.trial_id}", force=True)
        if r.data_fingerprint != stats["basis"]:
            raise ValueError("資料版本不一致")
        try:
            report = json.loads((ROOT / "reports" / r.report_file).read_bytes())
        except (OSError, ValueError):
            skips["缺報告"] += 1
            continue
        if report.get("rule_hash") != r.spec_hash or report.get("data_fingerprint") != stats["basis"]:
            skips["識別不符"] += 1
            continue
        active = report["monthly_active_returns"]
        if through is None:
            through = report["end"]
        if report["end"] != through:
            skips["截止日不同"] += 1
            continue
        series.append(active)
        ids.append(r.trial_id)
    if not series:
        raise ValueError(f"找不到同一版月超額：{skips}")
    months = sorted(m for m in set.intersection(*(set(v) for v in series)) if m >= "2020-11")
    ordinals = [int(m[:4])*12 + int(m[5:]) for m in months]
    if len(months) < 12 or any(b-a != 1 for a,b in zip(ordinals, ordinals[1:])):
        raise ValueError("共同月太短或不連續")
    matrix = np.array([[v[m] for v in series] for m in months])
    counts = {}
    for field in ("dsr", "dsr_effective", "dsr_screened"):
        values = [(rows[i].get(field) or {}).get("deflated_sharpe") for i in ids]
        counts[field] = dict(available=sum(v is not None for v in values),
                             above95=sum(v is not None and v >= .95 for v in values))
    payload = dict(stats=stat.name, sha=hashlib.sha256(raw).hexdigest(), basis=stats["basis"], end=through,
                   registered=stats["trials"], scans=stats["scans"], existing_pbo=stats.get("pbo"),
                   dsr=counts, skipped=dict(skips), ids=ids, months=months, blocks={}, draws=5000, seed=20261216)
    print("原統計檔", stat.name, stats["trials"], stats["scans"], stats.get("pbo"), counts, flush=True)
    print("共同月份", months[0], months[-1], matrix.shape, "排除", dict(skips), flush=True)
    for length in (3, 6):
        job.update(current=f"同步重抽 {length} 個月區塊", force=True)
        result = bootstrap(matrix, length)
        payload["blocks"][length] = result
        print(length, result, flush=True)
    preserve(ROOT / "adoption/v1", "search-bias", payload)


if __name__ == "__main__":
    with threadpool_limits(limits=1), JobLog(ROOT).start("整批搜尋的運氣幅度", "scripts/health-bias.py") as job:
        main(job)
