"""2026-12-07: the minute-bar fetch ends when the source refuses it. After the paid plan ended every request was
answered HTTP 400 "Your level is register" and each of 1,485 stock-days was tried three times 30 s apart — a
registered worker job of 37 hours during which nothing may be deployed."""
import gzip
import io
import json
import urllib.error

import pytest

from quant_platform.research import intraday

ROWS = [{"code": f"{1101 + number}", "filled": "2026-12-04"} for number in range(30)]


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


def refused(code=400, text='{"msg":"Your level is register. Please update your user level.","status":400,"token_tail":"...SECRET12"}'):
    return urllib.error.HTTPError("http://x", code, "Bad Request", {}, io.BytesIO(text.encode("utf-8")))


@pytest.fixture
def slept(monkeypatch):
    waits = []
    monkeypatch.setattr(intraday.time, "sleep", waits.append)
    return waits


def source(monkeypatch, answers):
    """``answers(code)`` → bytes of the answer, or an exception to raise; returns the codes asked, in order."""
    asked = []

    def urlopen(request, timeout=60):
        code = request.full_url.split("data_id=")[1].split("&")[0]
        asked.append(code)
        found = answers(code)
        if isinstance(found, Exception):
            raise found
        return Answer(found)

    monkeypatch.setattr(intraday.urllib.request, "urlopen", urlopen)
    return asked


def test_an_account_that_may_not_read_the_data_ends_the_fetch_at_the_first_answer(tmp_path, monkeypatch, slept):
    asked = source(monkeypatch, lambda code: refused())
    found = intraday.fetch(tmp_path, ROWS, "token")
    assert asked == ["1101"] and slept == []                                     # one request, no waiting to ask again
    assert found["wanted"] == 30 and found["asked"] == 0 and found["errors"] == 1
    assert found["stopped"] == "資料來源拒絕（HTTP 400）：Your level is register. Please update your user level."
    assert "SECRET" not in json.dumps(found)                                     # the answer's token tail is not kept
    assert not (tmp_path / "raw").exists()


def test_refusals_of_single_stocks_end_it_only_after_five_in_a_row(tmp_path, monkeypatch, slept):
    good = json.dumps({"status": 200, "data": [{"minute": "09:00"}]}).encode("utf-8")
    bad = {"1102", "1104", "1105", "1106", "1107", "1108"}
    asked = source(monkeypatch, lambda code: refused(text='{"msg":"data_id not found"}') if code in bad else good)
    found = intraday.fetch(tmp_path, ROWS, "token")
    # 1102 alone is passed over (1103 answers and the count starts again); 1104-1108 are five in a row
    assert asked == ["1101", "1102", "1103", "1104", "1105", "1106", "1107", "1108"]
    assert found["asked"] == 2 and found["errors"] == 6 and found["stopped"] == "資料來源拒絕（HTTP 400）：data_id not found"
    assert 30 not in slept                                                       # a refusal is not asked again
    stored = intraday.path_for(tmp_path, "1103", intraday.date(2026, 12, 4))
    assert json.loads(gzip.decompress(stored.read_bytes())) == [{"minute": "09:00"}]
    again = source(monkeypatch, lambda code: good)                               # the next run: the stored are not asked
    assert intraday.fetch(tmp_path, ROWS[:4], "token") == {"wanted": 4, "asked": 2, "errors": 0, "stopped": None}
    assert again == ["1102", "1104"]


def test_a_source_that_cannot_be_reached_is_tried_three_times_a_stock_and_left_after_ten_stocks(tmp_path, monkeypatch, slept):
    asked = source(monkeypatch, lambda code: urllib.error.URLError("no route"))
    found = intraday.fetch(tmp_path, ROWS, "token")
    assert len(asked) == 30 and asked[:4] == ["1101", "1101", "1101", "1102"] and asked[-1] == "1110"
    assert found["errors"] == 10 and found["asked"] == 0 and found["stopped"] == "連續 10 檔抓不到（連不上或回應不對）"
    assert slept.count(30) == 30


def test_the_job_ends_as_a_failure_that_says_why(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from quant_platform.scheduler import runner

    stopped = {"wanted": 1485, "asked": 0, "errors": 1, "days": 6, "stopped": "資料來源拒絕（HTTP 400）：Your level is register."}
    monkeypatch.setattr(intraday, "fetch_forward", lambda *args, **kwargs: dict(stopped))
    container = SimpleNamespace(settings=SimpleNamespace(database_url=f"sqlite:///{tmp_path / 'instance' / 'x.db'}",
                                                         scheduler_timezone="Asia/Taipei", finmind_token="token"))
    with pytest.raises(RuntimeError, match="沒抓完：資料來源拒絕"):
        runner.fetch_forward_minutes(container)
    jobs = list((tmp_path / "instance" / "research" / "jobs").glob("*.json"))
    assert len(jobs) == 1
    job = json.loads(jobs[0].read_text(encoding="utf-8"))
    assert job["summary"] == "6 天、1485 筆、新抓 0、失敗 1；沒抓完就停：資料來源拒絕（HTTP 400）：Your level is register."
    monkeypatch.setattr(intraday, "fetch_forward", lambda *args, **kwargs: {**stopped, "asked": 1485, "errors": 0, "stopped": None})
    assert runner.fetch_forward_minutes(container)["asked"] == 1485                      # a whole fetch ends as before
