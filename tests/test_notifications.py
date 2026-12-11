"""Failure notifications: by email only (使用者 2026-12-11：「不要再用line提醒了」, D-069)."""
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from quant_platform.application.notifications import NotificationService, failure_text
from quant_platform.config import Settings
from quant_platform.domain.entities import NotificationDelivery


def test_the_failure_text_says_what_and_where():
    text = failure_text("夜間資料庫備份", "disk full", "https://stockresearch.pimi-sunsun.com")
    assert text.splitlines()[:2] == ["【交易研究分析平台】夜間資料庫備份失敗", "disk full"]
    assert text.endswith("https://stockresearch.pimi-sunsun.com/system")


def test_failed_workflow_sends_one_failure_message():
    from quant_platform.scheduler.runner import run_scheduled_workflow

    sent = []
    calendar = SimpleNamespace(holiday_aware=True, closure=lambda day: None)
    container = SimpleNamespace(
        settings=Settings(public_url="", scheduler_timezone="Asia/Taipei"),
        market_calendar=SimpleNamespace(calendar=lambda market: calendar),
        notification_service=SimpleNamespace(send_failure=lambda key, title, text: sent.append((key, title, text)) or "sent"),
        automation_service=SimpleNamespace(execute=lambda job_key: SimpleNamespace(status="failed", error="TWSE timeout")))
    run_scheduled_workflow(container, "tw_daily", "TW", "Asia/Taipei",
                           now=datetime(2026, 10, 5, 13, 50, tzinfo=ZoneInfo("Asia/Taipei")))
    (key, title, text), = sent
    assert key == "workflow:tw_daily:2026-10-05" and title == "每日資料流程（TW）失敗" and "TWSE timeout" in text


def test_nothing_of_line_is_left_on_the_site_or_in_the_schedule(tmp_path):
    """D-069: no tile, no button, no setup step, no document, no job, no setting."""
    from pathlib import Path

    import quant_platform
    from quant_platform.container import build_container
    from quant_platform.dashboard.app import create_app

    container = build_container(Settings(database_url=f"sqlite:///{tmp_path / 'app.db'}", scheduler_in_web=False))
    app = create_app(container).test_client()
    for url in ("/", "/system", "/plan", "/holdings", "/help"):
        page = app.get(url)
        assert page.status_code == 200 and "LINE" not in page.get_data(as_text=True), url
    body = app.get("/system").get_data(as_text=True)
    assert "失敗通知" in body and "信箱未設定" in body
    assert app.get("/project/line").status_code == 404 and app.post("/system/line-test").status_code in (404, 405)
    assert not [name for name in Settings.__dataclass_fields__ if name.startswith("line")]
    root = Path(quant_platform.__file__).parent
    assert [path.name for path in root.rglob("*.py") if "api.line.me" in path.read_text(encoding="utf-8")] == []


def test_a_failure_goes_out_by_email_once_a_key():
    """2026-11-12 (problem register P6): every failure notification ended as "disabled" — nine failed nights of the model
    refit reached nobody. A failure goes out by email when the SMTP settings are filled in; once a key, and written down."""

    class Repository:
        def __init__(self):
            self.rows: list[NotificationDelivery] = []

        def list_deliveries(self, limit):
            return list(reversed(self.rows))[:limit]

        def save_delivery(self, delivery):
            self.rows.append(delivery)

    class Email:
        def __init__(self, configured=True, result=("sent", None)):
            self.configured, self.result, self.sent = configured, result, []

        def send(self, subject, body):
            self.sent.append((subject, body))
            return self.result

    settings = SimpleNamespace()
    repository, email = Repository(), Email()
    service = NotificationService(settings, repository, email=email)
    assert service.send_failure("job:model_retrain:2026-11-12", "模型重訓失敗", "KeyError") == "sent"
    assert email.sent == [("【交易研究分析平台】模型重訓失敗", "KeyError")]
    assert service.send_failure("job:model_retrain:2026-11-12", "模型重訓失敗", "KeyError") == "duplicate"
    assert [(row.channel, row.status) for row in repository.rows] == [("email", "sent")]
    repository.rows.append(NotificationDelivery(id=None, channel="email", recipient="x", subject="每日報告", status="failed",
                                                related_run_id=None, attempted_at=datetime.now(ZoneInfo("UTC")), error="x"))
    assert service.status()["last"].status == "sent" and service.status()["configured"]   # a mailed report is not a failure's
    assert service.failure_channel() == "email"
    # nothing set: the failure is still written down once, as not delivered
    nothing = NotificationService(settings, Repository(), email=Email(configured=False))
    assert nothing.send_failure("k", "需求檢查失敗", "x") == "disabled" and nothing.failure_channel() is None
    # an SMTP error is recorded as failed and may be tried again
    broken = Email(result=("failed", "auth"))
    failing = NotificationService(settings, repository, email=broken)
    assert failing.send_failure("job:other:2026-11-12", "其他失敗", "x") == "failed"
    assert failing.send_failure("job:other:2026-11-12", "其他失敗", "x") == "failed" and len(broken.sent) == 2
