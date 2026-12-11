"""2026-12-11 (使用者：下載啊): the companies' own quarterly filings — contract liabilities growing (orders_up)."""
import zipfile
from datetime import date

import numpy as np
import pandas as pd
import pytest

from quant_platform.research import filings
from quant_platform.research.fundamentals import FILE, deadline

INLINE = ('<ix:nonFraction name="ifrs-full:CurrentContractLiabilities" contextRef="AsOf{end}" format="ixt:numdotdecimal" '
          'scale="3" decimals="-3" unitRef="TWD">{now}</ix:nonFraction>')
PLAIN = '<ifrs-full:{item} contextRef="{context}" decimals="-3" unitRef="TWD">{value}\n</ifrs-full:{item}>'


def write_zip(folder, name, files):
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(folder / f"tifrs-{name}.zip", "w") as archive:
        for file, text in files.items():
            archive.writestr(file, text)


def test_both_formats_the_quarters_own_figures_and_a_repeated_fact_once(tmp_path):
    old = (PLAIN.format(item="CurrentContractLiabilities", context="AsOf20180930", value="1000000") * 2
           + PLAIN.format(item="NoncurrentContractLiabilities", context="AsOf20180930", value="500000")
           + PLAIN.format(item="CurrentContractLiabilities", context="AsOf20171231", value="9000000")
           + PLAIN.format(item="ResearchAndDevelopmentExpense", context="From20180701To20180930", value="7")
           + PLAIN.format(item="ResearchAndDevelopmentExpense", context="From20180101To20180930", value="21"))
    write_zip(tmp_path, "2018Q3", {"tifrs-fr1-m1-ci-cr-1101-2018Q3.xml": old,
                                   "tifrs-fr1-m1-ci-ir-1101-2018Q3.xml": old.replace("1000000", "3"),
                                   "tifrs-fr1-m1-bd-cr-6005-2018Q3.xml": old})
    rows = filings.read_quarter(tmp_path / "tifrs-2018Q3.zip")
    assert list(rows["code"]) == ["1101"]                                    # the broker is not general industry
    assert rows.loc[0, "contract_liabilities"] == 1_500_000 and rows.loc[0, "research_ytd"] == 21
    assert rows.loc[0, "quarter"] == date(2018, 9, 30) and rows.loc[0, "report"] == "cr"

    new = INLINE.format(end="20190331", now="2,337,198") + INLINE.format(end="20181231", now="1,508,874")
    write_zip(tmp_path, "2019Q1", {"tifrs-fr1-m1-ci-cr-2454-2019Q1.html": new,
                                   "tifrs-fr1-m1-ci-cr-2330-2019Q1.html": "<html>nothing owed</html>"})
    rows = filings.read_quarter(tmp_path / "tifrs-2019Q1.zip").set_index("code")
    assert rows.loc["2454", "contract_liabilities"] == 2_337_198_000
    assert np.isnan(rows.loc["2330", "contract_liabilities"])                # no such line: unknown, not zero


def statements(history, quarters, assets=1000.0):
    path = history / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"code": "2454", "quarter": quarter, "available": deadline(quarter), "assets": assets}
                  for quarter in quarters]).to_parquet(path, index=False)


def owed(folder, values):
    for quarter, value in values.items():
        write_zip(folder, filings.quarter_name(quarter),
                  {f"tifrs-fr1-m1-ci-cr-2454-{filings.quarter_name(quarter)}.html":
                   INLINE.format(end=f"{quarter:%Y%m%d}", now=value).replace('scale="3"', 'scale="0"')})


def test_the_factor_by_hand_usable_after_the_deadline_and_a_correction_only_forward(tmp_path):
    history, bulk = tmp_path / "history", tmp_path / "bulk"
    quarters = {date(2024, 9, 30): "100", date(2024, 12, 31): "110", date(2025, 3, 31): "120", date(2025, 6, 30): "130",
                date(2025, 9, 30): "180"}
    owed(bulk, quarters)
    statements(history, quarters)
    assert filings.build_orders(history, date(2025, 11, 20), bulk) == {"rows": 5, "versions_added": 0}
    sessions = [date(2025, 11, 14), date(2025, 11, 17), date(2025, 12, 1), date(2025, 12, 2)]
    values = filings.OrderStore(history, sessions, ["2454.TW", "1101.TW"]).matrix("orders_up")
    assert np.isnan(values[0][0])                                            # the deadline day itself: not yet
    assert values[0][1] == pytest.approx((180 - 100) / 1000)
    assert np.isnan(values[1]).all()

    import os
    owed(bulk, {date(2025, 9, 30): "150"})                                   # a corrected filing, seen on 12-02
    os.utime(bulk / "tifrs-2025Q3.zip", (4e9, 4e9))
    assert filings.build_orders(history, date(2025, 12, 2), bulk)["versions_added"] == 1
    values = filings.OrderStore(history, sessions, ["2454.TW"]).matrix("orders_up")[0]
    assert values[2] == pytest.approx(0.08) and values[3] == pytest.approx(0.05)


def test_a_download_cut_short_is_tried_again_and_the_latest_two_quarters_are_fetched_again(tmp_path, monkeypatch):
    monkeypatch.setattr(filings, "FIRST_QUARTER", date(2025, 3, 31))
    asked = []

    def fetch(quarter, target):
        asked.append(filings.quarter_name(quarter))
        if asked.count("2025Q2") == 1 and asked[-1] == "2025Q2":
            target.write_bytes(b"half a file")
            return filings.readable(target)
        if quarter == date(2025, 3, 31):
            raise OSError("gone")
        with zipfile.ZipFile(target, "w") as archive:
            archive.writestr("a", "b")
        return True

    today = date(2025, 11, 20)                                               # 2025Q3's deadline has passed
    assert filings.download(today, tmp_path, fetch, pause=0) == {"fetched": ["2025Q2", "2025Q3"], "failed": ["2025Q1"]}
    assert asked.count("2025Q2") == 2 and asked.count("2025Q1") == filings.TRIES
    assert not list(tmp_path.glob("*.partial"))
    write_zip(tmp_path, "2025Q1", {"a": "b"})
    asked.clear()
    assert filings.download(today, tmp_path, fetch, pause=0)["failed"] == [] and "2025Q1" not in asked


def test_it_is_a_rule_factor_with_its_own_input_and_the_searches_take_it():
    from pathlib import Path

    from quant_platform.research import categories, daily, decay, model, scan

    assert "orders_up" in daily.RULE_FACTORS and "orders_up" not in daily.FACTOR_LABELS
    assert "orders_up" in scan.SHORT and "orders_up" in scan.signals() and categories.FACTOR_FAMILY["orders_up"] == "營收財報"
    assert "orders_up" not in model.features() and decay.label("orders_up") == filings.ORDER_FACTORS["orders_up"]
    digests = daily.input_digests(Path("nowhere"), ["orders_up"], False)
    assert "orders" in digests and "statements" not in digests
    root = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("research-pipeline.ps1", "start-research.ps1"):
        assert '"ordersup"' in (root / name).read_text(encoding="utf-8-sig")
