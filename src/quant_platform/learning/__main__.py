"""``python -m quant_platform.learning check [1-12 | 5 | all]`` — every lesson's format problems (FORMAT.md)."""

from __future__ import annotations

import sys

from quant_platform.learning.lessons import minutes, parse, length, problems, text_of
from quant_platform.learning.syllabus import TOTAL, lesson


def _days(argument: str) -> list[int]:
    if argument in ("", "all"):
        return list(range(1, TOTAL + 1))
    days: list[int] = []
    for part in argument.split(","):
        if "-" in part:
            first, last = part.split("-", 1)
            days += list(range(int(first), int(last) + 1))
        else:
            days.append(int(part))
    return days


def main(argv: list[str]) -> int:
    if not argv or argv[0] != "check":
        print(__doc__)
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    bad = 0
    for day in _days(argv[1] if len(argv) > 1 else "all"):
        item, text = lesson(day), text_of(day)
        found = problems(day)
        size = f"{length(parse(text).prose):,} 字、約 {minutes(text)} 分鐘" if text else "沒有內容"
        print(f"第 {day} 天 {item.title if item else '?'}（{size}）：{'OK' if not found else '有問題'}")
        for problem in found:
            print(f"    - {problem}")
        bad += bool(found)
    print(f"共 {bad} 課有問題" if bad else "全部沒問題")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
