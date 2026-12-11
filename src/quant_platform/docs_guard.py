"""2026-11-11 (使用者：D 要能確保後續文件開發後也要能維持文件的穩定、ai 要能讀對資料、省 token;
docs/archive/problem_register_2026-11-11.md「D 的設計」第 4 點): the documents' guard. ``tests/test_docs_guard.py`` runs it on
every test run and the 16:00 check (``research/invariants.py``) every day, so the documents cannot grow back into
what they were on 11-11 (AGENTS.md 14,609 characters loaded into every conversation, a handoff of six dated blocks,
T0 defined in five places, the roadmap 63 commits and the architecture 286 behind).

What it holds the documents to:

- sizes: ``AGENTS.md`` (loaded into every conversation) at most 3,000 characters, each ``docs/rules/*.md`` 4,000,
  the handoff, the research conclusions, the requirements, the trading rules and the architecture their own limits
  (the last three since 2026-12-11, 使用者：會不會寫了一大堆不是重點的東西 — without one they had grown to 24,402,
  13,748 and 33,156 characters of quotes, dates and per-file history);
- one rule one line: no line of those documents longer than its ``LINE_LIMITS`` (2026-12-07, D-065: the totals were
  met by packing — a 1,654-character handoff item, an 827-character rule — so a reader could not tell the rule from
  its history; the reason, the incident and the numbers belong in the decisions and the records);
- the handoff only has its fixed fields (當前工作包、等使用者決定、下一步) — no dated blocks, no hand-written 現況;
- T0, 截止日 and 可以上線 are defined in one place only (a ``<!-- 定義：… -->`` marker there; nowhere else words that
  define them);
- every decision number a document cites (``D-001``) is in ``docs/decisions.md``, and every decision there is cited
  by AGENTS.md or a ``docs/rules`` file (none dropped) unless it is retired — a line ``- 狀態：已退役`` in its entry
  (finished or wholly replaced, D-065) — and a retired one is not cited by the rules; AGENTS.md names every
  ``docs/rules`` file;
- every file a living document names in backticks exists, the scripts inside a command included;
- 2026-12-11 (使用者：完整檢查所有文件; what a guard that passed had let through): no control character (README's test
  command had lost its ``\\r``), no pointer to a section that is not there (「見第 9 節」, ``docs/trading_rules.md`` §7),
  every setting of ``DailyRule`` named in the trading rules, every file of ``docs/archive`` headed 已停用 and listed
  in its README — and ``README.md`` is held to all of this too;
- the roadmap and the architecture are not more than ``LAG_LIMIT`` code commits behind HEAD.

Characters are counted as Python counts them (``len``): what a conversation loads."""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
from pathlib import Path

AGENTS = "AGENTS.md"
RULES = "docs/rules"
DECISIONS = "docs/decisions.md"
HANDOFF = "docs/development_handoff.md"
CONCLUSIONS = "docs/research/conclusions.md"
REQUIREMENTS = "REQUIREMENTS.md"
TRADING = "docs/trading_rules.md"
ARCHITECTURE = "docs/system_architecture.md"
# 2026-11-12: the conclusions were moved on 11/11 as they were (17,901 characters, a log written by date, limit 18,000);
# rewritten to a sentence or two each (4,415), what was taken out is in the results record word for word
LIMITS = {AGENTS: 3000, HANDOFF: 2000, CONCLUSIONS: 4000, REQUIREMENTS: 9000, TRADING: 12000, ARCHITECTURE: 12000}
RULES_LIMIT = 4000
# The longest line (a rule, a conclusion, a handoff item); a table row has its own limit, fenced code has none
LINE_LIMITS = {AGENTS: 160, HANDOFF: 200, CONCLUSIONS: 160, REQUIREMENTS: 220, TRADING: 240, ARCHITECTURE: 220}
ROW_LIMIT = 400                    # a table row of those documents (the architecture's had held 1,100)
RULES_LINE_LIMIT = 220
RETIRED = re.compile(r"^- 狀態：已退役", re.MULTILINE)
HANDOFF_FIELDS = ("當前工作包", "等使用者決定", "下一步")
HANDOFF_WORDS = ("現況", "重點", "背景執行中", "接手前必讀")       # what the dated blocks were called
LAG_LIMIT = 30                     # code commits (src/, scripts/) a living document may be behind HEAD
LAGGING = ("docs/development_roadmap.md", ARCHITECTURE)
DEFINITIONS = {
    "T0": (r"T0(?: 候選)?(?:（高風險）)?\s*[＝=]", r"^\s*(?:[-*]|\d+\.)\s*\**T0(?: 候選)?(?:（高風險）)?\**\s*[：:]",
           r"T0 判定[（(：:]"),
    "截止日": (r"截止日\s*[＝=]", r"截止日是", r"為截止日"),
    "可以上線": (r"可以上線\s*[＝=：:]", r"的就是當月可用", r"當月就可以用", r"當月可用\s*[＝=：:]",
             r"前向模擬[^。\n|]{0,6}(?:至少|滿)\s*\d+\s*(?:週|個交易日)", r"(?:至少|滿)\s*\d+\s*個交易日後等待使用者核准"),
}
MARKER = re.compile(r"<!--\s*定義：(\S+?)\s*-->")
DECISION = re.compile(r"\bD-\d{3}\b")
DECISION_HEADING = re.compile(r"^## (D-\d{3})\b", re.MULTILINE)
# The records that only grow, the dated reviews and the decisions' own words quote old wording on purpose
RECORDS = (DECISIONS, "docs/research/results.md", "DEVELOPMENT_HISTORY.md")
DATED = re.compile(r"\d{4}-\d{2}-\d{2}")
CODE = re.compile(r"`([^`\n]+)`")
# code and documents (data files such as .json or .parquet are named relative to instance/research, not the repository)
PATHLIKE = re.compile(r"^[\w.\-/\\]+\.(?:py|md|ps1|toml|txt|html|css|js|ya?ml|cfg|ini|bat|cmd)$")
SCRIPT = re.compile(r"(?<![\w./\\-])scripts[\\/][\w.\-\\/]+?\.(?:ps1|py|js)\b")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f]")
ENGINE = "src/quant_platform/research/daily.py"
ARCHIVE = "docs/archive"
NUMBERED = re.compile(r"^#{2,3} (\d+)\.", re.MULTILINE)
SECTION = r"(?:§ ?|第 ?)(\d+)"
# 「見第 9 節」 of the document itself; `docs/x.md` §7; [需求](x.md) §7 or [需求 §7](x.md); 交易需知 §7
OWN_SECTION = re.compile(r"見第 ?(\d+) ?節")
NAMED_SECTION = (re.compile(r"`([\w./\-]+\.md)`\s*" + SECTION), re.compile(r"\]\(([\w./\-]+\.md)\)\s*" + SECTION))
LINKED_SECTION = re.compile(r"\[[^\]\n]*?§ ?(\d+)\]\(([\w./\-]+\.md)\)")
TRADING_SECTION = re.compile(r"交易需知[」）]?\s*" + SECTION)
DATA_PREFIXES = ("instance/", ".runtime/", ".venv/", "build/", ".env")


def _read(root: Path, name: str) -> str:
    path = root / name
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def rules_files(root: Path) -> list[Path]:
    folder = root / RULES
    return sorted(folder.glob("*.md")) if folder.is_dir() else []


def living(root: Path) -> list[Path]:
    """The documents that state how things are now (not the records that only grow, the archive or a dated review)."""
    found = [root / AGENTS, root / "README.md", root / "REQUIREMENTS.md", *sorted((root / "docs").rglob("*.md"))]
    output = []
    for path in found:
        name = path.relative_to(root).as_posix()
        if not path.is_file() or name in RECORDS or name.startswith("docs/archive/") or DATED.search(path.name):
            continue
        output.append(path)
    return output


def sizes(root: Path) -> list[str]:
    wrong = []
    for name, limit in LIMITS.items():
        text = _read(root, name)
        if not text:
            wrong.append(f"沒有 {name}")
        elif len(text) > limit:
            wrong.append(f"{name} {len(text):,} 字，上限 {limit:,}")
    found = rules_files(root)
    if not found:
        wrong.append(f"沒有 {RULES}/*.md（依工作類型分的規則）")
    for path in found:
        count = len(path.read_text(encoding="utf-8"))
        if count > RULES_LIMIT:
            wrong.append(f"{RULES}/{path.name} {count:,} 字，上限 {RULES_LIMIT:,}")
    return wrong


def long_lines(root: Path) -> list[str]:
    """No line longer than its limit in the documents every conversation or every piece of work reads."""
    limits = {root / name: limit for name, limit in LINE_LIMITS.items()}
    limits.update({path: RULES_LINE_LIMIT for path in rules_files(root)})
    wrong = []
    for path, limit in limits.items():
        if not path.is_file():
            continue
        lines, rows, fenced = [], [], False
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if line.startswith("```"):
                fenced = not fenced
            elif line.lstrip().startswith("|"):
                rows += [(number, len(line))] if len(line) > ROW_LIMIT else []
            elif not fenced and len(line) > limit:
                lines.append((number, len(line)))
        for found, most, what in ((lines, limit, "行"), (rows, ROW_LIMIT, "列表格")):
            if found:
                number, count = max(found, key=lambda item: item[1])
                wrong.append(f"{path.relative_to(root).as_posix()} 有 {len(found)} {what}超過 {most} 字（一條只寫一句現在要做的事；"
                             f"最長第 {number} 行 {count} 字）")
    return wrong


def retired(text: str) -> set[str]:
    """The decisions whose entry says ``- 狀態：已退役`` (finished, or wholly replaced by a later one)."""
    parts = DECISION_HEADING.split(text)
    return {number for number, body in zip(parts[1::2], parts[2::2]) if RETIRED.search(body)}


def handoff(root: Path) -> list[str]:
    """Only the fixed fields, in order; no dated block (a heading or bold line with a date or 現況／重點)."""
    text = _read(root, HANDOFF)
    if not text:
        return [f"沒有 {HANDOFF}"]
    wrong = []
    headings = re.findall(r"^(#{2,6})\s+(.+?)\s*$", text, re.MULTILINE)
    names = [title for level, title in headings]
    if any(level != "##" for level, title in headings) or names != list(HANDOFF_FIELDS):
        wrong.append(f"交接檔的欄位應該只有 {'、'.join(HANDOFF_FIELDS)}（依序），現在是 {'、'.join(names) or '沒有'}")
    for line in text.splitlines():
        head = re.match(r"^\s*(?:#+\s*|\*\*)(.{0,40})", line)
        if not head:
            continue
        words = head.group(1)
        if re.search(r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}", words) or any(word in words for word in HANDOFF_WORDS):
            wrong.append(f"交接檔有日期區塊：{line.strip()[:40]}")
    return wrong


def definitions(root: Path) -> list[str]:
    """Each of T0, 截止日, 可以上線: one ``<!-- 定義：… -->`` marker, and no other living document with words that
    define it."""
    wrong = []
    pages = {path: path.read_text(encoding="utf-8") for path in living(root)}
    for term, patterns in DEFINITIONS.items():
        homes = [path for path, text in pages.items() if term in MARKER.findall(text)]
        if len(homes) != 1:
            wrong.append(f"「{term}」的定義標記應該剛好一處，現在 {len(homes)} 處"
                         + (f"（{'、'.join(path.relative_to(root).as_posix() for path in homes)}）" if homes else ""))
        for path, text in pages.items():
            if path in homes:
                continue
            for number, line in enumerate(text.splitlines(), start=1):
                if any(re.search(pattern, line) for pattern in patterns):
                    wrong.append(f"「{term}」在 {path.relative_to(root).as_posix()}:{number} 又定義一次")
                    break
    return wrong


def decisions(root: Path) -> list[str]:
    """The decision numbers: each cited one exists, none listed twice, every one cited by AGENTS.md or a rules file;
    AGENTS.md names every rules file."""
    text = _read(root, DECISIONS)
    if not text:
        return [f"沒有 {DECISIONS}（決定登記簿）"]
    listed = DECISION_HEADING.findall(text)
    wrong = [f"決定 {number} 登記了 {listed.count(number)} 次" for number in sorted(set(listed)) if listed.count(number) > 1]
    known = set(listed)
    rules = [root / AGENTS, *rules_files(root)]
    cited: set[str] = set()
    for path in living(root):
        if path.relative_to(root).as_posix() == DECISIONS:
            continue
        found = set(DECISION.findall(path.read_text(encoding="utf-8")))
        wrong += [f"{path.relative_to(root).as_posix()} 引用的 {number} 不在決定登記簿" for number in sorted(found - known)]
        if path in rules:
            cited |= found
    done = retired(text)
    lost = sorted(known - cited - done)
    still = sorted(cited & done)
    if still:
        wrong.append(f"已退役的決定還被規則引用 {len(still)} 個：{'、'.join(still[:8])}")
    if lost:
        wrong.append(f"決定登記簿裡沒有被 AGENTS.md 或 {RULES} 引用的 {len(lost)} 個：{'、'.join(lost[:8])}")
    agents = _read(root, AGENTS)
    wrong += [f"AGENTS.md 的索引沒有 {RULES}/{path.name}" for path in rules_files(root) if f"{RULES}/{path.name}" not in agents]
    return wrong


def _package_folders(root: Path) -> set[str]:
    package = root / "src" / "quant_platform"
    return {path.name for path in package.iterdir() if path.is_dir()} if package.is_dir() else set()


def named_paths(text: str) -> list[str]:
    """The file paths a document names in backticks (``scripts\\deploy.ps1``, ``research/daily.py``,
    ``docs/decisions.md:12``), without placeholders, globs or commands."""
    found = []
    for raw in CODE.findall(text):
        if " " in raw.strip():                         # a command: the scripts it runs
            found += [name.replace("\\", "/") for name in SCRIPT.findall(raw)]
            continue
        token = raw.strip().replace("\\", "/")
        token = re.sub(r":\d+(?:-\d+)?$", "", token).split("#")[0]
        if not token or any(mark in token for mark in "<>*{}…$% ") or "..." in token or ":" in token:
            continue
        if PATHLIKE.match(token) and ("/" in token or token.endswith(".md")):
            found.append(token.lstrip("./") if token.startswith("./") else token)
    return found


def paths(root: Path) -> list[str]:
    """Every repository file a living document names in backticks exists (data under instance/ and the like are not
    the repository's; ``research/daily.py`` is the package's)."""
    folders = _package_folders(root)
    top = {path.name for path in root.iterdir()}
    wrong = []
    for page in living(root):
        missing = []
        for token in named_paths(page.read_text(encoding="utf-8")):
            if token.startswith(DATA_PREFIXES):
                continue
            first = token.split("/")[0]
            candidates = []
            if first in top or "/" not in token:
                candidates.append(root / token)
            if "/" not in token:                       # a bare document name: at the root or in docs/
                candidates.append(root / "docs" / token)
            if first in folders:
                candidates.append(root / "src" / "quant_platform" / token)
            if first == "quant_platform":
                candidates.append(root / "src" / token)
            if candidates and not any(path.exists() for path in candidates):
                missing.append(token)
        if missing:
            unique = sorted(set(missing))
            wrong.append(f"{page.relative_to(root).as_posix()} 提到不存在的檔案 {len(unique)} 個：{'、'.join(unique[:6])}")
    return wrong


def control(root: Path) -> list[str]:
    """A control character in a document: a backslash some shell or script ate (``\\run`` became a carriage return)."""
    wrong = []
    for path in [*living(root), *(root / name for name in RECORDS if (root / name).is_file())]:
        text = path.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")
        found = CONTROL.search(text)
        if found:
            line = text.count("\n", 0, found.start()) + 1
            wrong.append(f"{path.relative_to(root).as_posix()}:{line} 有看不見的控制字元（多半是反斜線被吃掉）")
    return wrong


def sections(root: Path) -> list[str]:
    """A pointer to a numbered section that the document it names does not have."""
    def numbers(path: Path) -> set[str]:
        return set(NUMBERED.findall(path.read_text(encoding="utf-8")))

    def target(page: Path, name: str) -> Path | None:
        return next((path for path in (page.parent / name, root / name, root / "docs" / name) if path.is_file()), None)

    wrong = []
    for page in living(root):
        text = page.read_text(encoding="utf-8")
        pointers = [(page, number) for number in OWN_SECTION.findall(text)]
        for pattern in NAMED_SECTION:
            pointers += [(target(page, name), number) for name, number in pattern.findall(text)]
        pointers += [(target(page, name), number) for number, name in LINKED_SECTION.findall(text)]
        if (root / TRADING).is_file():
            pointers += [(root / TRADING, number) for number in TRADING_SECTION.findall(text)]
        missing = {f"{'本檔' if path == page else path.name} 第 {number} 節"
                   for path, number in pointers if path and number not in numbers(path)}
        if missing:
            wrong.append(f"{page.relative_to(root).as_posix()} 指到不存在的章節：{'、'.join(sorted(missing)[:6])}")
    return wrong


def settings(root: Path) -> list[str]:
    """Every setting of a strategy (the fields of ``DailyRule``) is named in the trading rules, where the criteria
    send the reader for what each one means."""
    source, page = _read(root, ENGINE), _read(root, TRADING)
    if not source or not page:
        return []
    rule = next((node for node in ast.parse(source).body if isinstance(node, ast.ClassDef) and node.name == "DailyRule"), None)
    fields = [node.target.id for node in rule.body if isinstance(node, ast.AnnAssign)
              and isinstance(node.target, ast.Name) and node.target.id != "model_config"] if rule else []
    missing = [name for name in fields if not re.search(rf"`{name}\b", page)]
    return [f"{TRADING} 沒寫的策略設定 {len(missing)} 個：{'、'.join(missing[:8])}"] if missing else []


def archive(root: Path) -> list[str]:
    """An archived document says at its top that it is not in use, and the archive's README lists it."""
    folder = root / ARCHIVE
    if not folder.is_dir():
        return []
    listed, wrong = _read(root, f"{ARCHIVE}/README.md"), []
    for path in sorted(folder.glob("*.md")):
        if path.name == "README.md":
            continue
        if "已停用" not in path.read_text(encoding="utf-8")[:200]:
            wrong.append(f"{ARCHIVE}/{path.name} 檔頭沒有寫「已停用」")
        if f"`{path.name}`" not in listed:
            wrong.append(f"{ARCHIVE}/README.md 沒有列 {path.name}")
    return wrong


def _git() -> str | None:
    found = shutil.which("git")
    if found:
        return found
    fallback = Path(r"C:\Program Files\Git\cmd\git.exe")
    return str(fallback) if fallback.is_file() else None


def lag(root: Path, limit: int = LAG_LIMIT) -> list[str]:
    """The roadmap and the architecture: how many code commits (touching src/ or scripts/) came after the last one
    that changed them."""
    git = _git()
    if not git:
        return ["沒有 git，沒辦法看路線圖與架構落後幾個 commit"]
    wrong = []
    for name in LAGGING:
        try:
            last = subprocess.run([git, "log", "-1", "--format=%H", "--", name], cwd=root, capture_output=True,
                                  text=True, timeout=60, check=True).stdout.strip()
            if not last:
                wrong.append(f"{name} 不在版本庫裡")
                continue
            behind = int(subprocess.run([git, "rev-list", "--count", f"{last}..HEAD", "--", "src", "scripts"], cwd=root,
                                        capture_output=True, text=True, timeout=60, check=True).stdout.strip() or 0)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            wrong.append(f"沒辦法看 {name} 落後幾個 commit：{str(exc)[:80]}")
            continue
        if behind > limit:
            wrong.append(f"{name} 落後 {behind} 個改程式的 commit（上限 {limit}）")
    return wrong


def problems(root: str | Path, with_git: bool = True) -> list[str]:
    root = Path(root)
    found = [*sizes(root), *long_lines(root), *handoff(root), *definitions(root), *decisions(root), *paths(root),
             *control(root), *sections(root), *settings(root), *archive(root)]
    return found + (lag(root) if with_git else [])
