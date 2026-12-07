"""2026-12-06 (使用者 12/04：所以結論是什麼 — nine T0 rules and no way to approve one; roadmap S10-W02): the owner's
approval of a T0 rule, and its withdrawal.

"可以上線" has one meaning (docs/trading_rules.md §7; D-046 item 8): the rule is T0 and the owner approved it. T0 is
judged by the programme every day; the approval is the owner's own act, on the T0 list page, and is kept here.

The ledger (``instance/research/approvals.jsonl``) is append-only: one line per act — approve or revoke — with the day,
the rule and what the T0 list showed for it at that moment (both gaps to 0050, the sessions, the beta), so a later
reading can see what the owner approved on. Nothing is rewritten; the state is the last act per rule.

An approval is refused for a rule that is not T0 on the list right now. A rule approved earlier that is no longer T0
stays approved — taking it back is the owner's decision, not the programme's — and is shown as such (``standing``).

Nothing here places an order (real order placement is permanently closed, D-001). Today's advice follows an
approved rule only once the owner's plan names it (research/plan_rules.py, 2026-12-07).
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

FILE = "approvals.jsonl"
ACTIONS = ("approve", "revoke")
TAIPEI = ZoneInfo("Asia/Taipei")
KEPT = ("name", "tier", "excess", "sold_excess", "beta", "return", "family", "settings")


class ApprovalError(ValueError):
    """An act the ledger refuses, in words for the owner."""


def is_t0(row: dict | None) -> bool:
    """A row of the T0 list (research/progress.py t0_list) the pool graded T0 — not a 候選 — whose account reconciles."""
    tier = str((row or {}).get("tier") or "")
    return bool(row) and tier.startswith("T0") and "候選" not in tier and bool(row.get("reconciled", True))


def ledger(research: str | Path) -> list[dict]:
    """Every act, oldest first; a line that does not read is left out."""
    path = Path(research) / FILE
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("action") in ACTIONS and row.get("rule_hash"):
            out.append(row)
    return out


def current(research: str | Path) -> dict[str, dict]:
    """{rule: its approval} for the rules approved and not taken back since."""
    state: dict[str, dict] = {}
    for row in ledger(research):
        if row["action"] == "approve":
            state[str(row["rule_hash"])] = row
        else:
            state.pop(str(row["rule_hash"]), None)
    return state


def _append(research: Path, row: dict) -> dict:
    research.mkdir(parents=True, exist_ok=True)
    with (research / FILE).open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return row


def _checked(rule_hash: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{8,64}", str(rule_hash)):
        raise ApprovalError("規則代號不對。")
    return str(rule_hash)


def approve(research: str | Path, rule_hash: str, t0: dict, note: str = "", now: datetime | None = None) -> dict:
    """The owner approves ``rule_hash``. ``t0``: what progress.t0_list returned just now — the rule has to be on it,
    graded T0 and reconciled."""
    key = _checked(rule_hash)
    row = next((item for item in t0.get("rows") or [] if item.get("spec_hash") == key), None)
    if row is None:
        raise ApprovalError("這個規則現在不在判定清單上（兩種算法要都不輸 0050），不能核准。")
    if int(t0.get("sessions") or 0) < int(t0.get("needed") or 0):
        raise ApprovalError(f"前向紀錄 {t0.get('sessions')} 個交易日，還沒滿 {t0.get('needed')} 個，不能核准。")
    if not row.get("reconciled", True):
        raise ApprovalError("這個規則的帳戶對帳有問題，不是 T0，不能核准。")
    if not is_t0(row):
        raise ApprovalError(f"這個規則現在是「{row.get('tier')}」，不是 T0，不能核准。")
    if key in current(research):
        raise ApprovalError("這個規則已經核准過了。")
    when = now or datetime.now(TAIPEI)
    return _append(Path(research), {
        "action": "approve", "rule_hash": key, "at": when.isoformat(timespec="seconds"), "note": str(note).strip()[:300],
        "sessions": t0.get("sessions"), "start": t0.get("start"), "end": t0.get("end"),
        "benchmark": t0.get("benchmark"), **{name: row.get(name) for name in KEPT}})


def revoke(research: str | Path, rule_hash: str, note: str = "", now: datetime | None = None) -> dict:
    """The owner takes an approval back."""
    key = _checked(rule_hash)
    approved = current(research).get(key)
    if approved is None:
        raise ApprovalError("這個規則沒有核准過，沒有東西可以撤銷。")
    when = now or datetime.now(TAIPEI)
    return _append(Path(research), {"action": "revoke", "rule_hash": key, "at": when.isoformat(timespec="seconds"),
                                    "note": str(note).strip()[:300], "name": approved.get("name")})


def standing(research: str | Path, t0: dict) -> list[dict]:
    """The approved rules, the newest approval first, each with what the T0 list shows for it today: ``live`` — still
    T0 (可以上線); otherwise ``why`` says what changed. An approval is not withdrawn by the programme."""
    rows = {item.get("spec_hash"): item for item in t0.get("rows") or []}
    out = []
    for key, approved in current(research).items():
        today = rows.get(key)
        if today is None:
            why = "今天不在判定清單上（至少一種算法落後 0050，或讀的資料停了）"
        elif not today.get("reconciled", True):
            why = "帳戶對帳有問題"
        elif not is_t0(today):
            why = f"今天是「{today.get('tier')}」，不是 T0"
        else:
            why = ""
        out.append({"rule_hash": key, "name": approved.get("name") or (today or {}).get("name") or key[:8],
                    "at": approved.get("at"), "note": approved.get("note") or "", "live": not why, "why": why,
                    "then": {name: approved.get(name) for name in ("excess", "sold_excess", "sessions")},
                    "now": ({name: today.get(name) for name in ("excess", "sold_excess")} if today else None)})
    out.sort(key=lambda item: str(item["at"]), reverse=True)
    return out


def live_count(research: str | Path, pool_rows: list[dict]) -> int:
    """How many rules can go live now: approved by the owner and graded T0 by the pool today (交易規則 §7)."""
    approved = current(research)
    return sum(1 for row in pool_rows if row.get("spec_hash") in approved and is_t0({**row, "reconciled": True}))
