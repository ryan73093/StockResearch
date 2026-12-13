"""Monthly research choices and first-seen close evidence. Never writes approvals or orders."""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from quant_platform.market_calendar.store import MarketCalendarStore
from quant_platform.research import approvals, numbers
from quant_platform.research.daily import FORWARD_SESSIONS
from quant_platform.research.evidence import publish

TAIPEI = ZoneInfo("Asia/Taipei")
FIXED = (9789, 12805, 8038)


def account(row):
    """A trade result is distinct from both the conservative score and an assumed liquidation."""
    kept = row.get("kept")
    if not kept:
        return None
    sales = row["wins"] + row["losses"]
    result = dict(sales=sales, realized=row["realized"], income=row.get("income"),
                  held_loss=kept["held_loss"], paper=kept["paper"], score=kept["gain"],
                  liquidated=kept["gain"] + kept["paper"], benchmark=kept["bench_gain"],
                  ahead=kept["ahead"], doubled=kept["ahead"] - row["costs"])
    result.update({k: row.get(k) for k in (
        "since", "date", "sessions", "late", "contributed", "cash", "costs", "engine", "fingerprint",
        "recorded_at", "late_today", "replay_mismatches", "problems", "rebased")})
    result["residual"] = (result["score"] - result["realized"] - result["income"] - result["held_loss"]
                          if result["income"] is not None else None)
    return result


def decision(rows, required=FORWARD_SESSIONS):
    if not rows:
        return "暫不採用", "沒有可核對的候選帳戶"
    if any(not r.get("account") or not r["eligible"] for r in rows):
        return "暫不採用", "首選未通過當期判定或缺少帳戶"
    for r in rows:
        a = r["account"]
        if not a["sales"]:
            return "暫不採用", "本期沒有賣出成交"
        if a["ahead"] < 0:
            return "暫不採用", "本期前向計分落後 0050"
        if r["verified"] < required:
            return "暫不採用", "事前選定後連續留下的當日紀錄還不足"
        if a["realized"] <= 0:
            return "暫不採用", "本期賣出扣費稅後尚未獲利"
    return "建議送審", "符合本版研究條件，仍須人工核准"


def save_once(path, payload):
    publish(path, json.dumps(payload, ensure_ascii=False, allow_nan=False).encode())
    return json.loads(path.read_text(encoding="utf-8"))


def verified(folder, key, calendar, end, engine):
    """Only first editions made on the day, after selection. A gap or engine change breaks the run."""
    count = 0
    while calendar.covers(end):
        path = folder / "close" / f"{end}.json"
        if not path.exists() or (folder / "revised" / str(end) / f"{key}.json").exists():
            break
        entry = json.loads(path.read_text(encoding="utf-8")).get(key)
        if not entry or not entry["valid"] or entry["engine"] != engine:
            break
        count += 1
        end = calendar.previous_trading_day(end, inclusive=False)
    return count


def report(research, listed, pool, summary, now=None):
    now = now or datetime.now(TAIPEI)
    today = now.date()
    folder = Path(research) / "adoption" / "v1"
    calendar = MarketCalendarStore(Path(research).parent).calendar("TW")
    end = listed["end"]
    due = calendar.previous_trading_day(today, inclusive=(now.hour, now.minute) >= (15, 45))
    if not end or not calendar.covers(today) or end != due.isoformat():
        return {"status": "暫不採用", "reason": "等待最新交易日完整帳戶", "entries": []}
    ids = numbers.numbers(research)
    lookup = {n: key for key, n in ids.items()}
    scores = {r["spec_hash"]: r.get("combined") for r in pool}
    eligible = {r["spec_hash"]: r for r in listed["rows"] if approvals.is_t0(r)
                and summary.get(r["spec_hash"], {}).get("date") == end
                and scores.get(r["spec_hash"]) is not None}
    if (not eligible or len(eligible) != listed["t0"] or listed["sessions"] < FORWARD_SESSIONS
            or any(n not in lookup for n in FIXED)):
        return {"status": "暫不採用", "reason": "清單或對帳未齊", "entries": []}
    best = max(sorted(eligible), key=scores.get)
    month = end[:7]
    selection = {
        "selected": today.isoformat(), "as_of": end, "at": now.isoformat(), "best": best,
        "score": scores[best], "fixed": [lookup.get(n) for n in FIXED]}
    choice = save_once(folder / "choices" / f"{month}.json", selection)
    following = calendar.next_trading_day(date.fromisoformat(end))
    if following.isoformat()[:7] != month and calendar.covers(following) and today < following:
        save_once(folder / "choices" / f"{following.isoformat()[:7]}.json", selection)
    keys = list(dict.fromkeys([*choice["fixed"], choice["best"]]))
    accounts = {k: account(summary.get(k, {})) for k in keys if k}
    revised = set()
    if choice["selected"] < end and (end == today.isoformat() or (folder / "close" / f"{end}.json").exists()):
        close = {}
        for key, a in accounts.items():
            if not a or a["date"] != end:
                continue
            valid = (key in eligible and a["late_today"] is False and a["engine"] and a["fingerprint"]
                     and (a["recorded_at"] or "")[:10] == end and not a["problems"]
                     and not a["replay_mismatches"] and a["residual"] is not None
                     and abs(a["residual"]) <= 1 and not any(d == end for d, _ in a["rebased"] or []))
            close[key] = {**a, "valid": bool(valid)}
        original = save_once(folder / "close" / f"{end}.json", close)
        revised = {k for k in close if close[k] != original.get(k)}
        for key in revised:
            save_once(folder / "revised" / end / f"{key}.json", close[key])
    entries = []
    for key in keys:
        a = accounts.get(key)
        count = verified(folder, key, calendar, date.fromisoformat(end), a["engine"]) if a else 0
        entry = {"key": key, "number": ids.get(key), "account": a, "dynamic": key == choice["best"],
                 "eligible": key in eligible and key not in revised, "verified": count}
        entry["status"], entry["reason"] = decision([entry])
        entries.append(entry)
    status, reason = decision(entries[:1])
    earliest = date.fromisoformat(end)
    for _ in range(max(0, FORWARD_SESSIONS - entries[0]["verified"])):
        earliest = calendar.next_trading_day(earliest)
    result = {"status": status, "reason": reason, "entries": entries, "end": end, "choice": choice,
              "earliest": earliest.isoformat() if calendar.covers(earliest) else None,
              "needed": FORWARD_SESSIONS, "next": str(following),
              "count": len(eligible), "leader": ids.get(best)}
    original = save_once(folder / "reports" / f"{end}.json", result)
    if result != original:
        from hashlib import sha256
        digest = sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
        save_once(folder / "reports" / "revisions" / end / f"{digest}.json", result)
    return result
