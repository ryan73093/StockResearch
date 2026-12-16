"""Freeze the initial positives once. Later reads keep dropouts and use current official grades."""
import gzip
import json
import pickle
from collections import Counter
from pathlib import Path

from quant_platform.dashboard import warm
from quant_platform.research import daily, numbers
from quant_platform.research.evidence import preserve
from quant_platform.research.jobs import JobLog

ROOT = Path("instance/research")
DEST = ROOT / "adoption/v1"
BASE = DEST / "evidence"


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def selected(rows, accounts):
    return sorted(k for k, r in rows.items() if r["net"] > 0 and accounts[k]["both"])


def evaluate(keys, live, chain, pool, official, end, expected=None):
    result = []
    for key in keys:
        entry = dict(key=key, t0=key in official)
        result.append(entry)
        a, history, rule = live.get(key), chain.get(key), pool.get(key)
        if not a or not history or not rule or a.get("date") != end or not a.get("kept") or not a.get("sell_all"):
            if expected is not None:
                raise ValueError("首版看板缺原帳戶")
            entry["issue"] = "缺同日帳戶或串接資料"
            continue
        both = min(a["kept"]["ahead"], a["sell_all"]["ahead"]) >= 0
        if expected is not None and (not both or abs(expected[key]["net"] - a["realized"]) > .01):
            raise ValueError("原始帳戶賣出損益或兩種錢不同")
        entry.update(net=a["realized"], both=both, kept=a["kept"]["ahead"], sold=a["sell_all"]["ahead"],
                     tier=rule["tier"], sessions=history["sessions"], stale=bool(rule.get("stale_data")),
                     errors=len(a.get("problems") or []), since=a["since"], fingerprint=a["fingerprint"],
                     chained_kept=history["excess"], chained_sold=history["sold_excess"])
    return result


def main():
    first = min((BASE/"positive-watch").glob("*.json.gz"), default=None)
    original = load(first) if first else None
    path = BASE/"stress"/original["stress"] if first else max((BASE/"stress").glob("*.json.gz"))
    stress = load(path)
    methods = load(BASE/"methods"/stress["methods"])
    keys = selected(stress["rows"], methods["accounts"])
    if original and keys != [r["key"] for r in original["rows"]]:
        raise ValueError("原名單不同")
    versions = [p for p in (ROOT/warm.FOLDER).iterdir() if (p/"adoption.pkl").exists()]
    folder = max(versions, key=lambda p: (p/"adoption.pkl").stat().st_mtime_ns)

    def read(name):
        with (folder / f"{name}.pkl").open("rb") as handle:
            return pickle.load(handle)

    decision = read("adoption")
    end = decision["end"]
    start = methods["months"][-1]["end"]
    if end < start or (not first and end != start):
        raise ValueError("原始看板日期不同")
    live = {r["rule_hash"]:r for r in read("forward") if not r.get("stopped")}
    pool = {r["spec_hash"]:r for r in read("pool-seed")["daily"]}
    official = {r["key"] for r in decision["reviewed"]}
    if len(official) != decision["count"]:
        raise ValueError("採用判定清單不完整")
    rows = evaluate(keys, live, read("chained"), pool, official, end, None if first else stress["rows"])
    ids = numbers.numbers(ROOT)
    for r in rows:
        r["number"] = ids.get(r["key"])
    print("起始", start, "核對", end, "當期賣出正數", sum(x["net"]>0 for x in stress["rows"].values()),
          "原組", len(rows), "當日仍符合", sum(x.get("both") and x.get("net",0)>0 or False for x in rows),
          "列入正式 T0", sum(x["t0"] for x in rows), "應滿", daily.FORWARD_SESSIONS,
          "天數、停更、對帳問題", Counter((r.get("sessions"),r.get("stale"),r.get("errors")) for r in rows))
    preserve(DEST, "positive-watch", dict(stress=path.name, start=start, end=end, board=folder.name, rows=rows))


if __name__ == "__main__":
    with JobLog(ROOT).start("賣出正數候選追蹤", "scripts/health-watch.py"):
        main()
