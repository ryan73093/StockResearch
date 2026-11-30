"""每日財經課的頁面 (2026-11-30, the owner: 每天 15 分鐘的財經課程，要有範例、圖文、表格，不要讓人想睡覺).

/learn opens the next lesson not yet finished; /learn/<day> any lesson; POST /learn/<day>/done marks it finished (or
not). The lesson's Markdown goes to the page as it is and ``static/js/learn.js`` draws it with its charts, flows, quizzes
and boxes; the progress is one small file next to the database (``learning.lessons``).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from flask import abort, flash, redirect, render_template, request, url_for

from quant_platform.container import _instance_dir
from quant_platform.learning.lessons import load_progress, mark, minutes, progress_view, text_of
from quant_platform.learning.syllabus import LESSONS, TOTAL, UNITS, lesson as lesson_of

TAIPEI = ZoneInfo("Asia/Taipei")
WEEKDAYS = "一二三四五六日"


def _md(day: date) -> str:
    return f"{day.month}/{day.day}（{WEEKDAYS[day.weekday()]}）"


def _ymd(day: date) -> str:
    return f"{day.year}/{_md(day)}"


def schedule(done: dict[int, str], today: date) -> dict[int, dict[str, str]]:
    """Every lesson's state: finished (on which day), today's, or the day it falls on at one lesson a day."""
    view = progress_view(done, today)
    first = today + timedelta(days=1) if view["finished_today"] else today
    rows: dict[int, dict[str, str]] = {}
    left = 0
    for item in LESSONS:
        if item.day in done:
            when = done[item.day]
            try:
                text = f"{_md(date.fromisoformat(when))}讀完"
            except ValueError:
                text = "讀完"
            rows[item.day] = {"state": "done", "text": text}
            continue
        planned = first + timedelta(days=left)
        state = "today" if item.day == view["current"] and planned == today else "later"
        rows[item.day] = {"state": state, "text": "今天這一課" if state == "today" else f"預計 {_md(planned)}"}
        left += 1
    return rows


def register_learn_routes(blueprint, dependencies) -> None:
    def folder():
        return _instance_dir(dependencies.settings.database_url)

    def page(day: int | None):
        today = datetime.now(TAIPEI).date()
        done = load_progress(folder())
        view = progress_view(done, today)
        number = view["current"] if day is None else day
        item = lesson_of(number)
        if item is None:
            abort(404)
        unit_index = next(index for index, unit in enumerate(UNITS) if unit.key == item.unit)
        text = text_of(number)
        states = schedule(done, today)
        units = [{
            "index": index + 1, "unit": unit,
            "done": sum(1 for row in unit.lessons if row.day in done),
            "lessons": [{"item": row, **states[row.day]} for row in unit.lessons],
        } for index, unit in enumerate(UNITS)]
        return render_template(
            "v2/learn.html", active_nav="learn",
            item=item, unit=UNITS[unit_index], unit_number=unit_index + 1, text=text,
            minutes=minutes(text) if text else None, state=states[number], finished_on=done.get(number, ""),
            progress=view, total=TOTAL, units=units, today_md=_md(today),
            ends_md=_ymd(date.fromisoformat(view["ends"])) if view["ends"] else "",
            previous=lesson_of(number - 1), following=lesson_of(number + 1),
            is_current=number == view["current"],
        )

    @blueprint.get("/learn")
    def learn():
        return page(None)

    @blueprint.get("/learn/<int:day>")
    def learn_day(day: int):
        return page(day)

    @blueprint.post("/learn/<int:day>/done")
    def learn_done(day: int):
        if lesson_of(day) is None:
            abort(404)
        finished = request.form.get("done", "1") != "0"
        today = datetime.now(TAIPEI).date()
        done = mark(folder(), day, finished, today)
        if not finished:
            flash(f"第 {day} 天改回還沒讀。", "info")
            return redirect(url_for("v2.learn_day", day=day))
        view = progress_view(done, today)
        if view["complete"]:
            flash(f"{TOTAL} 天全部讀完了！恭喜結業。", "success")
            return redirect(url_for("v2.learn_day", day=day))
        streak = f"，連續 {view['streak']} 天" if view["streak"] > 1 else ""
        nxt = lesson_of(view["current"])
        flash(f"第 {day} 天完成（已讀 {view['done']}／{TOTAL}{streak}）。下一課是第 {nxt.day} 天「{nxt.title}」。", "success")
        return redirect(url_for("v2.learn_day", day=day))
