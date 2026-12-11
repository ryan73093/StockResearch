"""Failure notifications by email.

2026-12-11 (使用者：「不要再用line提醒了」, D-069): LINE is gone — the push client, the invest-day advice and the daily
summary. The day's orders are read on the home page. What is still sent is a failure: a job that ended on an error, a
backup, the 16:00 check, the weekly tests (scheduler/runner.py ``_notify_failure``), by email when EMAIL_ENABLED,
SMTP_HOST, SMTP_FROM and REPORT_EMAIL_TO are set.

Every attempt is recorded in ``notification_deliveries`` with a key in the subject; a key that was sent already is not
sent again, so a job that fails every five minutes writes one message. A failure with no mailbox set is "disabled" —
the 16:00 check and the status command say so.
"""

from __future__ import annotations

from datetime import UTC, datetime

from quant_platform.domain.entities import NotificationDelivery

SEPARATOR = "｜"


class NotificationService:
    def __init__(self, settings, repository, email=None) -> None:
        if email is None:
            from quant_platform.application.automation import SmtpEmailNotifier

            email = SmtpEmailNotifier(settings)
        self._email = email
        self._repository = repository

    def _history(self) -> list[NotificationDelivery]:
        """The failures' deliveries, the newest first (the mailed reports are in the same table, without a key)."""
        return [item for item in self._repository.list_deliveries(200)
                if item.channel == "email" and SEPARATOR in item.subject]

    def status(self) -> dict[str, object]:
        history = self._history()
        return {"configured": self._email.configured, "last": history[0] if history else None}

    def failure_channel(self) -> str | None:
        """Where a failure would go out now: "email", or None when the mailbox is not set."""
        return "email" if self._email.configured else None

    def send_failure(self, key: str, title: str, text: str) -> str:
        """sent | duplicate | disabled | failed."""
        if not self._email.configured:
            return "disabled"
        if any(item.status == "sent" and item.subject.split(SEPARATOR, 1)[0] == key for item in self._history()):
            return "duplicate"
        status, error = self._email.send(f"【交易研究分析平台】{title}", text)
        self._repository.save_delivery(NotificationDelivery(
            id=None, channel="email", recipient="email", subject=f"{key}{SEPARATOR}{title}"[:240], status=status,
            related_run_id=None, attempted_at=datetime.now(UTC), error=error,
        ))
        return status


def failure_text(what: str, error: str | None, public_url: str = "") -> str:
    lines = [f"【交易研究分析平台】{what}失敗", (error or "未知錯誤")[:500], "請到「系統」頁查看紀錄。"]
    if public_url:
        lines.append(public_url.rstrip("/") + "/system")
    return "\n".join(lines)
