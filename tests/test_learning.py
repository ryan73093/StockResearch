"""每日財經課 (2026-11-30, the owner: 每天 15 分鐘、要有範例圖文表格的財經課程): the course, every lesson's format,
the page and the reader's progress."""

import json
from datetime import date

import pytest

from quant_platform.config import Settings
from quant_platform.container import _instance_dir, build_container
from quant_platform.dashboard.app import create_app
from quant_platform.learning import lessons
from quant_platform.learning.syllabus import LESSONS, TOTAL, UNITS, lesson


@pytest.fixture
def setup(tmp_path):
    container = build_container(Settings(database_url=f"sqlite:///{tmp_path / 'app.db'}", scheduler_in_web=False))
    return container, create_app(container).test_client()


def test_the_course_is_one_lesson_a_day_and_every_unit_ends_with_a_review():
    assert TOTAL == len(LESSONS) == 155
    assert [item.day for item in LESSONS] == list(range(1, TOTAL + 1))
    assert len(UNITS) == 16
    for unit in UNITS:
        assert unit.lessons[-1].review, unit.name
        assert not any(item.review for item in unit.lessons[:-1]), unit.name
        assert unit.why
    titles = [item.title for item in LESSONS]
    assert len(titles) == len(set(titles))
    for item in LESSONS:
        assert item.points and (not item.link or item.link.startswith("/"))


def test_every_lesson_is_written_and_follows_the_format():
    """A broken chart, a quiz without an answer or a missing section is found here, not by the reader."""
    assert lessons.all_problems() == {}


def test_the_format_check_finds_broken_blocks():
    good = lessons.text_of(1)
    assert lessons.problems(1, good) == []
    broken = good.replace('"answer": 1,', '"answer": 7,', 1)
    assert any("answer" in problem for problem in lessons.problems(1, broken))
    assert any("JSON" in problem for problem in lessons.problems(1, good.replace('"type": "line",', '"type": "line"', 1)))
    assert "少了「## 小測驗」" in lessons.problems(1, good.replace("## 小測驗", "## 測驗"))
    candle = {"type": "candle", "title": "t", "path": [1, 2, 3], "overlays": ["ma7"], "panel": "rsi",
              "marks": [{"anchor": 5, "text": "x"}]}
    found = lessons.check_chart(candle, "c")
    assert any("ma7" in problem for problem in found) and any("anchor 5" in problem for problem in found)
    assert lessons.check_chart({"type": "candle", "title": "t", "ohlc": [[10, 9, 8, 9]] * 5}, "c")   # high below open
    assert lessons.check_chart({"type": "line", "title": "t", "series": [{"name": "a", "data": [1, 2]},
                                                                          {"name": "b", "data": [1, 2, 3]}]}, "l")


def test_progress_streak_and_the_day_the_course_ends(tmp_path):
    today = date(2026, 12, 3)
    assert lessons.load_progress(tmp_path) == {}
    lessons.mark(tmp_path, 1, True, date(2026, 12, 1))
    lessons.mark(tmp_path, 2, True, date(2026, 12, 2))
    done = lessons.mark(tmp_path, 3, True, today)
    assert done == {1: "2026-12-01", 2: "2026-12-02", 3: "2026-12-03"}
    view = lessons.progress_view(done, today)
    assert view["current"] == 4 and view["done"] == 3 and view["streak"] == 3 and view["finished_today"]
    assert view["ends"] == "2027-05-04"                    # 152 lessons left, one a day from tomorrow
    assert lessons.streak(done, date(2026, 12, 4)) == 3    # nothing yet today: yesterday's streak still counts
    assert lessons.streak(done, date(2026, 12, 6)) == 0
    done = lessons.mark(tmp_path, 2, False, today)
    assert lessons.progress_view(done, today)["current"] == 2
    with pytest.raises(ValueError):
        lessons.mark(tmp_path, TOTAL + 1, True, today)


def test_the_page_opens_the_next_lesson_and_remembers_it_was_read(setup):
    container, client = setup

    page = client.get("/learn")
    body = page.get_data(as_text=True)
    assert page.status_code == 200 and "<h1>每日財經課</h1>" in body and lesson(1).title in body
    markdown = json.loads(body.split('id="lesson-markdown">', 1)[1].split("</script>", 1)[0])
    assert markdown == lessons.text_of(1)
    assert "static/js/learn.js" in body and 'data-tab="課程表"' in body and 'data-tab="我的進度"' in body
    assert body.count('class="learn-row ') == TOTAL                       # the timetable lists every day

    answer = client.post("/learn/1/done", data={"done": "1"})
    assert answer.status_code == 302 and answer.headers["Location"].endswith("/learn/1")
    folder = _instance_dir(container.settings.database_url)
    assert list(lessons.load_progress(folder)) == [1]
    body = client.get("/learn").get_data(as_text=True)
    assert lesson(2).title in body.split('class="learn-title">', 1)[1].split("</h2>", 1)[0]
    assert "今天已經讀完一課了" in body and "已讀 1／155 課" in body

    client.post("/learn/1/done", data={"done": "0"})
    assert lessons.load_progress(folder) == {}
    assert client.get("/learn/155").status_code == 200
    assert client.get("/learn/156").status_code == 404
    assert client.post("/learn/0/done").status_code == 404


def test_the_course_is_in_the_navigation(setup):
    _container, client = setup
    assert 'href="/learn"' in client.get("/menu").get_data(as_text=True)
    assert 'href="/learn"' in client.get("/help").get_data(as_text=True)
