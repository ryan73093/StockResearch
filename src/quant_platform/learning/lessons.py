"""A lesson's text, its format check (FORMAT.md) and the reader's progress.

The text of day N is ``lessons/dNNN.md``; the page renders it in the browser (``static/js/learn.js``) and the
special blocks (``chart``, ``flow``, ``quiz`` and the ``> [!TIP]`` boxes) are checked here so a broken lesson is
found by the tests, not by the reader.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from quant_platform.learning.syllabus import LESSONS, TOTAL, lesson

FOLDER = Path(__file__).parent / "lessons"
CALLOUTS = {"TIP": "小提醒", "EXAMPLE": "舉個例子", "WARNING": "常見陷阱", "STORY": "小故事", "MATH": "算一算"}
BLOCKS = ("chart", "flow", "quiz")
OVERLAYS = {"ma5", "ma10", "ma20", "ma60", "ema12", "ema26", "boll", "donchian20"}
PANELS = {"volume", "rsi", "macd", "kd", "atr", "obv", "bias", "adx", "none"}
REQUIRED = ("## 在這個平台上", "## 小測驗", "## 今天記住三件事")
_FENCE = re.compile(r"^```([A-Za-z]*)[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)
_CALLOUT = re.compile(r"^>\s*\[!([A-Za-z]+)\]", re.M)
_TABLE = re.compile(r"^\|.*\|\s*\n\|\s*:?-{3,}", re.M)
READ_CHARS_PER_MINUTE = 250


def path_of(day: int) -> Path:
    return FOLDER / f"d{day:03d}.md"


def text_of(day: int) -> str | None:
    path = path_of(day)
    return path.read_text(encoding="utf-8") if path.is_file() else None


@dataclass(frozen=True)
class Parsed:
    blocks: list[tuple[str, object]]     # (kind, decoded JSON or the error text)
    prose: str                           # the text without the fenced blocks
    headings: list[str]
    callouts: list[str]
    tables: int


def parse(text: str) -> Parsed:
    blocks: list[tuple[str, object]] = []
    for match in _FENCE.finditer(text):
        kind, body = match.group(1).lower(), match.group(2)
        if kind in BLOCKS:
            try:
                blocks.append((kind, json.loads(body)))
            except json.JSONDecodeError as error:
                blocks.append((kind, f"JSON 錯誤：{error}"))
        else:
            blocks.append((kind or "plain", body))
    prose = _FENCE.sub("", text)
    headings = [line.strip() for line in prose.splitlines() if line.startswith("#")]
    return Parsed(blocks, prose, headings, _CALLOUT.findall(prose), len(_TABLE.findall(prose)))


def length(prose: str) -> int:
    """Characters a reader reads: the prose without Markdown marks, links' targets or spaces."""
    clean = re.sub(r"\]\([^)]*\)", "]", prose)
    clean = re.sub(r"[#>*|`\-\[\]!:\s]", "", clean)
    return len(clean)


def minutes(text: str) -> int:
    parsed = parse(text)
    charts = sum(1 for kind, _ in parsed.blocks if kind in ("chart", "flow"))
    quizzes = sum(1 for kind, _ in parsed.blocks if kind == "quiz")
    return max(5, round(length(parsed.prose) / READ_CHARS_PER_MINUTE + charts * 1 + quizzes * 0.5 + parsed.tables * 0.5))


def _numbers(values, allow_null: bool = False) -> bool:
    return isinstance(values, list) and all(
        (allow_null and value is None) or (isinstance(value, (int, float)) and not isinstance(value, bool)) for value in values)


def _path_series(spec: dict, where: str, wrong: list[str]) -> None:
    if not _numbers(spec.get("path")) or len(spec["path"]) < 2:
        wrong.append(f"{where}：path 要是 2 個以上的數字")
    n = spec.get("n", 60)
    if not isinstance(n, int) or not 20 <= n <= 160:
        wrong.append(f"{where}：n 要是 20～160 的整數")
    if not isinstance(spec.get("seed", 1), int):
        wrong.append(f"{where}：seed 要是整數")
    if not isinstance(spec.get("noise", 1.0), (int, float)) or not 0 <= spec.get("noise", 1.0) <= 5:
        wrong.append(f"{where}：noise 要是 0～5 的數字")


def check_chart(spec: object, where: str) -> list[str]:
    wrong: list[str] = []
    if not isinstance(spec, dict):
        return [f"{where}：chart 要是一個 JSON 物件"]
    kind = spec.get("type")
    if not isinstance(spec.get("title"), str) or not spec["title"].strip():
        wrong.append(f"{where}：沒有 title")
    if kind == "line":
        series = spec.get("series")
        if not isinstance(series, list) or not 1 <= len(series) <= 4:
            return wrong + [f"{where}：line 要 1～4 條 series"]
        lengths = set()
        for index, item in enumerate(series):
            label = f"{where} 第 {index + 1} 條線"
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                wrong.append(f"{label}：要有 name")
                continue
            if "path" in item:
                _path_series(item, label, wrong)
                lengths.add(item.get("n", 60))
            elif _numbers(item.get("data"), allow_null=True) and len(item["data"]) >= 2:
                lengths.add(len(item["data"]))
            else:
                wrong.append(f"{label}：data 要是 2 個以上的數字（或用 path）")
        if len(lengths) > 1:
            wrong.append(f"{where}：每條線的點數要一樣（{sorted(lengths)}）")
        if "x" in spec and (not isinstance(spec["x"], list) or (lengths and len(spec["x"]) not in lengths)):
            wrong.append(f"{where}：x 的個數要和 data 一樣")
    elif kind == "bar":
        x, series = spec.get("x"), spec.get("series")
        if not isinstance(x, list) or not x:
            wrong.append(f"{where}：bar 要有 x（每根柱子的名稱）")
        if not isinstance(series, list) or not 1 <= len(series) <= 3:
            return wrong + [f"{where}：bar 要 1～3 組 series"]
        for index, item in enumerate(series):
            if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not _numbers(item.get("data"), True):
                wrong.append(f"{where} 第 {index + 1} 組：要有 name 與 data（數字）")
            elif isinstance(x, list) and len(item["data"]) != len(x):
                wrong.append(f"{where} 第 {index + 1} 組：data 的個數要和 x 一樣")
    elif kind == "pie":
        items = spec.get("items")
        if not isinstance(items, list) or not 2 <= len(items) <= 8 or not all(
                isinstance(item, dict) and isinstance(item.get("name"), str) and _numbers([item.get("value")])
                and item["value"] >= 0 for item in items):
            wrong.append(f"{where}：pie 要 2～8 個 {{name, value}}，value 不能是負的")
    elif kind == "candle":
        if "ohlc" in spec:
            bars = spec["ohlc"]
            if not isinstance(bars, list) or not 5 <= len(bars) <= 160 or not all(
                    _numbers(bar) and len(bar) == 4 for bar in bars):
                wrong.append(f"{where}：ohlc 要 5～160 根 [開, 高, 低, 收]")
            else:
                for index, (o, h, low, c) in enumerate(bars):
                    if h < max(o, c) or low > min(o, c):
                        wrong.append(f"{where}：第 {index + 1} 根 K 線的高低和開收對不上")
                        break
        elif "path" in spec:
            _path_series(spec, where, wrong)
        else:
            wrong.append(f"{where}：candle 要有 path 或 ohlc")
        unknown = set(spec.get("overlays", [])) - OVERLAYS
        if unknown:
            wrong.append(f"{where}：不認得的 overlays {sorted(unknown)}")
        if spec.get("panel", "volume") not in PANELS:
            wrong.append(f"{where}：不認得的 panel {spec.get('panel')!r}")
        anchors = len(spec.get("path", [])) if "path" in spec else 0
        bars = spec.get("n", 60) if "path" in spec else len(spec.get("ohlc") or [])
        for key in ("marks", "spikes"):
            for item in spec.get(key, []):
                if not isinstance(item, dict):
                    wrong.append(f"{where}：{key} 的每一項要是物件")
                elif "anchor" in item and not (isinstance(item["anchor"], int) and 0 <= item["anchor"] < anchors):
                    wrong.append(f"{where}：{key} 的 anchor {item['anchor']} 超出錨點（共 {anchors} 個）")
                elif "i" in item and not (isinstance(item["i"], int) and 0 <= item["i"] < bars):
                    wrong.append(f"{where}：{key} 的 i {item['i']} 超出 K 線根數（共 {bars} 根）")
                elif "anchor" not in item and "i" not in item:
                    wrong.append(f"{where}：{key} 的每一項要有 anchor 或 i")
    else:
        wrong.append(f"{where}：type 要是 line、bar、pie 或 candle（現在是 {kind!r}）")
    for item in spec.get("hlines", []) if isinstance(spec.get("hlines", []), list) else [None]:
        if not isinstance(item, dict) or not _numbers([item.get("y")]):
            wrong.append(f"{where}：hlines 的每一項要有數字 y")
    if kind == "line":
        count = next(iter(lengths), 0) if lengths else 0
        for item in spec.get("marks", []):
            if not isinstance(item, dict) or not isinstance(item.get("i"), int) or not 0 <= item["i"] < max(count, 1):
                wrong.append(f"{where}：marks 的 i 要是 0～{count - 1} 的整數")
            elif "series" in item and not (isinstance(item["series"], int) and 0 <= item["series"] < len(series)):
                wrong.append(f"{where}：marks 的 series 要是 0～{len(series) - 1}")
    return wrong


def check_quiz(spec: object, where: str) -> list[str]:
    if not isinstance(spec, dict):
        return [f"{where}：quiz 要是一個 JSON 物件"]
    wrong = []
    options = spec.get("options")
    if not isinstance(spec.get("q"), str) or not spec["q"].strip():
        wrong.append(f"{where}：沒有題目 q")
    if not isinstance(options, list) or not 2 <= len(options) <= 4 or not all(isinstance(o, str) and o for o in options):
        wrong.append(f"{where}：options 要 2～4 個文字選項")
    elif not isinstance(spec.get("answer"), int) or not 0 <= spec["answer"] < len(options):
        wrong.append(f"{where}：answer 要是 0～{len(options) - 1}")
    if not isinstance(spec.get("why"), str) or len(spec["why"]) < 8:
        wrong.append(f"{where}：why 要解釋答案")
    return wrong


def check_flow(spec: object, where: str) -> list[str]:
    if not isinstance(spec, dict):
        return [f"{where}：flow 要是一個 JSON 物件"]
    steps = spec.get("steps")
    if not isinstance(steps, list) or not 2 <= len(steps) <= 7 or not all(isinstance(s, str) and s for s in steps):
        return [f"{where}：steps 要 2～7 個文字"]
    return [f"{where}：第 {i + 1} 步超過 24 字" for i, step in enumerate(steps) if len(step) > 24]


def problems(day: int, text: str | None = None) -> list[str]:
    """What is wrong with day ``day``'s text against FORMAT.md; empty when it is fine."""
    item = lesson(day)
    if item is None:
        return [f"第 {day} 天不在課程表裡"]
    text = text_of(day) if text is None else text
    if text is None:
        return [f"第 {day} 天還沒有內容（{path_of(day).name}）"]
    parsed = parse(text)
    wrong: list[str] = []
    if any(line.startswith("# ") for line in text.splitlines()):
        wrong.append("不要寫 # 標題（標題在 syllabus.py）")
    for heading in REQUIRED:
        if heading == "## 在這個平台上" and item.review:
            continue
        if not any(found == heading or found.startswith(heading) for found in parsed.headings):
            wrong.append(f"少了「{heading}」")
    order = [next((i for i, h in enumerate(parsed.headings) if h.startswith(name)), None) for name in REQUIRED]
    present = [index for index in order if index is not None]
    if present != sorted(present):
        wrong.append("「在這個平台上」「小測驗」「今天記住三件事」的順序不對")
    remember = parsed.prose.split("## 今天記住三件事", 1)
    if len(remember) == 2:
        points = re.findall(r"^\s*\d+[.、]\s+\S", remember[1].split("\n## ", 1)[0], re.M)
        if len(points) != 3:
            wrong.append(f"「今天記住三件事」要剛好 3 點（現在 {len(points)} 點）")
    quizzes = charts = flows = 0
    for number, (kind, body) in enumerate(parsed.blocks, start=1):
        where = f"第 {number} 個區塊（{kind}）"
        if kind not in BLOCKS:
            wrong.append(f"{where}：不認得的區塊，只能用 chart、flow、quiz")
            continue
        if isinstance(body, str):
            wrong.append(f"{where}：{body}")
            continue
        if kind == "quiz":
            quizzes += 1
            wrong += check_quiz(body, where)
        elif kind == "chart":
            charts += 1
            wrong += check_chart(body, where)
        else:
            flows += 1
            wrong += check_flow(body, where)
    need = 5 if item.review else 2
    if quizzes < need:
        wrong.append(f"小測驗至少 {need} 題（現在 {quizzes} 題）")
    if not item.review and charts + flows == 0:
        wrong.append("至少要一個圖（chart）或流程（flow）")
    if not item.review and parsed.tables == 0:
        wrong.append("至少要一個表格")
    for kind in parsed.callouts:
        if kind.upper() not in CALLOUTS:
            wrong.append(f"不認得的提示框 [!{kind}]（只能用 {'、'.join(CALLOUTS)}）")
    if not parsed.callouts:
        wrong.append("至少要一個提示框（> [!TIP] 之類）")
    size = length(parsed.prose)
    low = 500 if item.review else 1200
    if size < low:
        wrong.append(f"本文只有 {size} 字，太短（至少 {low}）")
    if size > 4000:
        wrong.append(f"本文 {size} 字，太長（15 分鐘讀不完，最多 4000）")
    return wrong


def all_problems() -> dict[int, list[str]]:
    return {item.day: found for item in LESSONS if (found := problems(item.day))}


# ---- the reader's progress (one reader: the owner; kept next to the database, like the other runtime files) ----

def _progress_path(folder: Path) -> Path:
    return Path(folder) / "learning" / "progress.json"


def load_progress(folder: Path) -> dict[int, str]:
    """{day: the date it was finished (YYYY-MM-DD)}."""
    path = _progress_path(folder)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    done = raw.get("done") if isinstance(raw, dict) else None
    if not isinstance(done, dict):
        return {}
    return {int(day): str(when) for day, when in done.items() if str(day).isdigit() and 1 <= int(day) <= TOTAL}


def mark(folder: Path, day: int, finished: bool, today: date) -> dict[int, str]:
    if lesson(day) is None:
        raise ValueError(f"no lesson {day}")
    done = load_progress(folder)
    if finished:
        done.setdefault(day, today.isoformat())
    else:
        done.pop(day, None)
    path = _progress_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"done": {str(k): v for k, v in sorted(done.items())}}, ensure_ascii=False, indent=1),
                         encoding="utf-8")
    os.replace(temporary, path)
    return done


def streak(done: dict[int, str], today: date) -> int:
    """Days in a row, ending today or yesterday, with at least one lesson finished."""
    days = {date.fromisoformat(when) for when in done.values() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", when)}
    start = today if today in days else today - timedelta(days=1)
    count = 0
    while start in days:
        count += 1
        start -= timedelta(days=1)
    return count


def progress_view(done: dict[int, str], today: date) -> dict[str, object]:
    """Where the reader is: the next lesson not finished, how many are done, the streak and, at one lesson a day,
    the day the course ends."""
    left = [item.day for item in LESSONS if item.day not in done]
    current = left[0] if left else TOTAL
    finished_today = any(when == today.isoformat() for when in done.values())
    first_day = today + timedelta(days=1) if finished_today else today
    return {
        "current": current,
        "done": len(done),
        "left": len(left),
        "percent": round(len(done) / TOTAL * 100),
        "streak": streak(done, today),
        "finished_today": finished_today,
        "ends": (first_day + timedelta(days=len(left) - 1)).isoformat() if left else "",
        "complete": not left,
    }
