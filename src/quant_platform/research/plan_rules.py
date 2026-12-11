"""2026-12-07 (使用者：我的目標到底實現了沒、要用多久; roadmap S10-W03): a rule the owner approved as the plan's strategy.

The plan page offers the built-in baselines and, after them, every rule the owner approved on the T0 list
(research/approvals.py) and has not taken back — key ``rule:<rule hash>``. A plan that names one gets its daily advice
from the same reading as the "照規則今天要買賣什麼" page (research/my_orders.py): the rule's forward account after the
day's 13:50 orders is the target, the owner's own cash and holdings are brought to the same proportions, and the
difference is today's orders. An approval taken back removes the key, and the plan then says the strategy is no longer
available (REQUIREMENTS §8).

Nothing here places an order (real order placement is permanently closed, D-001).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

PREFIX = "rule:"


@dataclass(frozen=True)
class ApprovedRule:
    """One entry of the plan's strategy list: a rule the owner approved."""

    rule_hash: str
    name: str
    description: str
    kind: str = "rule"


def catalog(research: str | Path) -> dict[str, ApprovedRule]:
    """{plan strategy key: the rule} for the rules approved and not taken back, the newest approval first."""
    from quant_platform.research.approvals import current

    out: dict[str, ApprovedRule] = {}
    for key, row in sorted(current(research).items(), key=lambda pair: str(pair[1].get("at")), reverse=True):
        day = str(row.get("at") or "")[:10]
        out[PREFIX + key] = ApprovedRule(
            key, f"你核准的規則：{row.get('name') or key[:8]}",
            f"{day} 核准。每個交易日 13:50 的盤後單出來後，拿這個規則前向帳戶的持股比你的持股，列出當天要買賣什麼；"
            "每天都可能有委託，不是只有投入日。撤銷核准後這個選項會消失。")
    return out


def today(research: str | Path, rule_hash: str, cash: float, held: dict[str, int], day: date,
          costs=None, previous: date | None = None) -> dict[str, object]:
    """Today's orders for the owner's account following ``rule_hash``. ``state``: "waiting" — the day's 13:50 orders
    are not written yet; "no_account" — they are, without this rule; "blocked" (2026-12-11, with ``previous``, the
    session before) — the data they read are broken, ``reasons`` says how (quality.blocking); "ready" — ``result`` is
    my_orders.plan's."""
    from quant_platform.research import my_orders
    from quant_platform.research.after_close import load

    base = Path(research)
    if day not in my_orders.days(base):
        return {"state": "waiting"}
    report = load(base, day) or {}
    entry = next((item for item in report.get("rules") or []
                  if str(item.get("rule_hash")) == rule_hash and not item.get("error")), None)
    if entry is None:
        return {"state": "no_account"}
    closes, before = my_orders.closes(base, day)
    if previous is not None:
        from quant_platform.research.quality import blocking

        reasons = blocking(base / "history", previous, closes)
        if reasons:
            return {"state": "blocked", "reasons": reasons}
    return {"state": "ready", "result": my_orders.plan(entry, cash, held, closes, before, costs),
            "holdings": sum(1 for row in entry.get("holdings") or [] if row.get("shares"))}
