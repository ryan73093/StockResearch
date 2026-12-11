"""2026-12-11 (docs/research/results.md「合約負債年增在上櫃股票上驗一次」): the quarterly statements as the companies filed
them, from the Market Observation Post System's old site — one zip a quarter with every company's file
(tifrs-<year>Q<n>.zip), which holds items FinMind's statements do not: contract liabilities (money customers paid for
goods not yet delivered; IFRS 15, from 2018) and research expense.

The zips are bulk data (D:, D-053). Each quarter is read from its own filing only — never another quarter's
comparative column, which may have been restated. The general industry ("ci") only, as the cash-flow factors leave the
financial companies out; the consolidated report when a company files both. XML until 2018Q4, inline XBRL in HTML from
2019Q1 (thousands separators, a scale and the sign apart).

The factor: contract liabilities less those a year before ÷ total assets, usable from the day after the filing
deadline, its own table and versions (as the cash flows')."""
from __future__ import annotations

import os
import re
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from quant_platform.research.fundamentals import (
    FILE, FundamentalStore, deadline, due_quarter, factor_table_as_seen, record_versions, versions,
)

ORDER_FACTORS = {"orders_up": "合約負債增加（客戶先付錢、還沒交貨的訂單比一年前多多少，÷總資產；金融保險業不算）"}
ORDERS_FILE = Path("fundamentals") / "orders.parquet"
ORDERS_VERSIONS = Path("fundamentals") / "orders_versions.parquet"
ORDERS_COLUMNS = ["assets", "contract_liabilities"]
FIRST_QUARTER = date(2013, 3, 31)
URL = ("https://mopsov.twse.com.tw/server-java/FileDownLoad?step=9&fileName=tifrs-{name}.zip"
       "&filePath=/home/html/nas/ifrs/{year}/")
PAUSE, TRIES = 5.0, 4

NAME = re.compile(r"tifrs-fr\d+-m\d+-(\w+)-(cr|ir)-(\w+)-(\d{4})Q(\d)\.(?:xml|html)$")
ITEMS = "ResearchAndDevelopmentExpenses?|CurrentContractLiabilities|NoncurrentContractLiabilities"
PLAIN = re.compile(rf"<[\w\-]+:({ITEMS})\s+contextRef=\"([^\"]+)\"[^>]*>\s*(-?[\d.]+)")
INLINE = re.compile(rf"<ix:nonFraction\b([^>]*\bname=\"[\w\-]+:(?:{ITEMS})\"[^>]*)>\s*([\d.,]+)")
ATTRIBUTE = re.compile(r"(\w+)=\"([^\"]*)\"")


def folder() -> Path:
    bulk = os.environ.get("STOCKRESEARCH_BULK_DIR")
    return Path(bulk or r"D:\StockResearch-data") / "mops-tifrs"


def quarter_name(quarter: date) -> str:
    return f"{quarter.year}Q{quarter.month // 3}"


def quarters_until(last: date) -> list[date]:
    ends = [date(year, month, day) for year in range(FIRST_QUARTER.year, last.year + 1)
            for month, day in ((3, 31), (6, 30), (9, 30), (12, 31))]
    return [quarter for quarter in ends if FIRST_QUARTER <= quarter <= last]


def readable(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as archive:
            return bool(archive.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


def _fetch(quarter: date, target: Path) -> bool:
    request = urllib.request.Request(URL.format(name=quarter_name(quarter), year=quarter.year),
                                     headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=120) as response, target.open("wb") as handle:
        while chunk := response.read(1 << 20):
            handle.write(chunk)
    return readable(target)


def download(today: date, where: Path | None = None, fetch=_fetch, pause: float = PAUSE) -> dict[str, list[str]]:
    """Every quarter past its deadline that is not here, and the latest two again (late and corrected filings). One
    request at a time; a transfer cut short is tried again, and never replaces a file that was whole."""
    where = where or folder()
    where.mkdir(parents=True, exist_ok=True)
    due = quarters_until(due_quarter(today))
    fetched, failed = [], []
    for quarter in due:
        out = where / f"tifrs-{quarter_name(quarter)}.zip"
        if quarter not in due[-2:] and readable(out):
            continue
        partial = out.with_suffix(".zip.partial")
        done = False
        for _try in range(TRIES):
            try:
                done = fetch(quarter, partial)
            except (urllib.error.URLError, TimeoutError, OSError):
                done = False
            if done:
                break
            time.sleep(pause)
        if done:
            partial.replace(out)
            fetched.append(quarter_name(quarter))
        else:
            partial.unlink(missing_ok=True)
            failed.append(quarter_name(quarter))
        time.sleep(pause)
    return {"fetched": fetched, "failed": failed}


def facts(text: str, inline: bool) -> dict[tuple[str, str], float]:
    """(item, context) → value in NT$; a fact printed twice in a file counts once."""
    output: dict[tuple[str, str], float] = {}
    if inline:
        for head, value in INLINE.findall(text):
            at = dict(ATTRIBUTE.findall(head))
            number = float(value.replace(",", "")) * 10 ** int(at.get("scale") or 0)
            key = (at["name"].split(":")[1].replace("Expenses", "Expense"), at.get("contextRef", ""))
            output.setdefault(key, -number if at.get("sign") == "-" else number)
    else:
        for item, context, value in PLAIN.findall(text):
            output.setdefault((item.replace("Expenses", "Expense"), context), float(value))
    return output


def read_quarter(path: Path) -> pd.DataFrame:
    """One row per company: research expense from 1 January, contract liabilities (current and not) at the quarter's end."""
    rows: dict[str, dict[str, object]] = {}
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            match = NAME.search(name)
            if not match or match.group(1) != "ci":
                continue
            _industry, kind, code, year, number = match.groups()
            if code in rows and (rows[code]["report"] == "cr" or kind == "ir"):
                continue                                              # the consolidated report stands
            end = quarters_until(date(int(year), 12, 31))[-4:][int(number) - 1]
            found = facts(archive.read(name).decode("utf-8", errors="replace"), name.endswith(".html"))
            owed = [found[key] for key in ((item, f"AsOf{end:%Y%m%d}") for item in
                                           ("CurrentContractLiabilities", "NoncurrentContractLiabilities")) if key in found]
            rows[code] = {"code": code, "quarter": end, "report": kind,
                          "research_ytd": found.get(("ResearchAndDevelopmentExpense", f"From{year}0101To{end:%Y%m%d}"), np.nan),
                          "contract_liabilities": float(sum(owed)) if owed else np.nan}
    return pd.DataFrame(list(rows.values()), columns=["code", "quarter", "report", "research_ytd", "contract_liabilities"])


def parsed(where: Path | None = None) -> pd.DataFrame:
    """Every quarter's rows, each zip read once (kept beside it until the zip changes)."""
    where = where or folder()
    frames = []
    for path in sorted(where.glob("tifrs-*.zip")):
        kept = path.with_suffix(".parquet")
        if not kept.is_file() or kept.stat().st_mtime < path.stat().st_mtime:
            partial = kept.with_suffix(".parquet.partial")
            read_quarter(path).to_parquet(partial, index=False)
            partial.replace(kept)
        frames.append(pd.read_parquet(kept))
    if not frames:
        return pd.DataFrame(columns=["code", "quarter", "report", "research_ytd", "contract_liabilities"])
    table = pd.concat(frames, ignore_index=True)
    table["quarter"] = pd.to_datetime(table["quarter"]).dt.date
    return table


def build_orders(history: str | Path, today: date | None = None, where: Path | None = None) -> dict[str, int]:
    """history/fundamentals/orders.parquet: code, quarter, available, total assets (the statements table's) and the
    quarter's contract liabilities; versions kept as the statements' are."""
    base = Path(history)
    table = parsed(where)
    table = table[table["contract_liabilities"].notna()]
    if not len(table) or not (base / FILE).is_file():
        return {"rows": 0, "versions_added": 0}
    assets = pq.read_table(base / FILE, columns=["code", "quarter", "assets"]).to_pandas()
    assets["quarter"] = pd.to_datetime(assets["quarter"]).dt.date
    table = table[["code", "quarter", "contract_liabilities"]].merge(assets, on=["code", "quarter"], how="inner")
    table["available"] = [deadline(quarter) for quarter in table["quarter"]]
    table = table[["code", "quarter", "available", *ORDERS_COLUMNS]].sort_values(["code", "quarter"]).reset_index(drop=True)
    out = base / ORDERS_FILE
    partial = out.with_suffix(".parquet.partial")
    table.to_parquet(partial, index=False, compression="zstd")
    partial.replace(out)
    added = record_versions(base, table, today or date.today(), ORDERS_VERSIONS, ORDERS_COLUMNS)
    return {"rows": len(table), "versions_added": added}


def order_factor_table(frame: pd.DataFrame) -> pd.DataFrame:
    """One row per company and quarter with ORDER_FACTORS (against the same quarter a year before)."""
    frame = frame.sort_values(["code", "quarter"]).reset_index(drop=True)
    frame["index"] = frame["quarter"].map(lambda day: day.year * 4 + (day.month - 1) // 3)
    output = []
    for _code, group in frame.groupby("code", sort=False):
        full = group.set_index("index").reindex(range(group["index"].min(), group["index"].max() + 1))
        owed = full["contract_liabilities"]
        factors = pd.DataFrame({"orders_up": ((owed - owed.shift(4)) / full["assets"].where(full["assets"] > 0)).clip(-5, 5)})
        factors["code"], factors["available"] = full["code"], full["available"]
        output.append(factors[full["code"].notna()])
    return pd.concat(output) if output else pd.DataFrame(columns=["code", "available", *ORDER_FACTORS])


class OrderStore(FundamentalStore):
    """ORDER_FACTORS on a factor panel's sessions × stocks, from the table's versions as they were seen."""

    def __init__(self, history: str | Path, sessions: list[date], symbols: list[str], until: date | None = None) -> None:
        super().__init__(history, sessions, symbols, until)
        self._path = Path(history) / ORDERS_FILE

    def _table(self) -> pd.DataFrame:
        if self._factors is None:
            self._factors = factor_table_as_seen(versions(self._path.parent.parent, ORDERS_FILE, ORDERS_VERSIONS),
                                                 order_factor_table, list(ORDER_FACTORS))
        return self._factors
