"""Look for archived, independently timestamped evidence of the original holdout."""
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import runpy
from zoneinfo import ZoneInfo

from quant_platform.research import stock_forward as sf
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

base = runpy.run_path(str(Path(__file__).with_name("health-cross.py")))
ROOT = base["ROOT"]


def available(d, cutoff):
    when = datetime.fromisoformat(d["recorded_at"])
    if not when.tzinfo:
        when = when.replace(tzinfo=ZoneInfo("Asia/Taipei"))
    archived = d.get("archived_at")
    if archived:
        removed = datetime.fromisoformat(archived)
        if not removed.tzinfo:
            removed = removed.replace(tzinfo=ZoneInfo("Asia/Taipei"))
        if removed <= cutoff:
            return False
    return when <= cutoff


def main():
    source, saved = base["latest"]()
    since = "2026-09-01"
    cohort = saved["cohorts"][since]
    raw = (ROOT/"rolling"/(cohort["cutoff"]+".json")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != cohort["sha"]:
        raise ValueError("月名單已改版")
    m = json.loads(raw)
    cutoff = datetime.fromisoformat(m["holdout_refreshed_at"])
    expected = {x["rule_hash"]:x for x in m["holdout"]}
    records = defaultdict(dict)
    keys = set(cohort["skipped"])
    for name in ("log-archive.jsonl","log.jsonl"):
        with (ROOT/"forward/stocks"/name).open("rb") as f:
            for line in f:
                if sf._marked(line,sf._SINCE_MARK) != since:
                    continue
                key = sf._marked(line,sf._RULE_MARK)
                if key in keys:
                    d = json.loads(line)
                    if available(d,cutoff):
                        records[key][d["date"]] = d
    rows = {}
    costs = sf.StockForwardTracker(ROOT)._costs
    for key in sorted(keys):
        days = [records[key][s] for s in cohort["dates"] if s in records[key]]
        row = rows[key] = dict(days=len(days), reason=cohort["skipped"][key])
        if key not in expected or not expected[key].get("from_records"):
            row["result"] = "原月成績無原帳簿標記"
            continue
        try:
            base["extract"](days,expected[key],cohort["dates"],cohort["split"],costs)
            row.update(result="原版核對相符", recorded=days[-1]["recorded_at"],
                       archived=days[-1].get("archived_at"), fingerprint=days[-1].get("data_fingerprint"))
        except ValueError as exc:
            row["result"] = str(exc)
    print(m["holdout_refreshed_at"],Counter((x["result"],x["days"]) for x in rows.values()))
    preserve(base["DEST"],"month-versions",dict(source=source, through=cutoff.isoformat(), rows=rows))


if __name__ == "__main__":
    with JobLog(ROOT).start("月名單原版與修訂核對","scripts/health-versions.py"):
        main()
