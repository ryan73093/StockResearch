"""Long-history research dataset CLI (S3-W01, S3-W02).

    python -m quant_platform.research.history fetch [--series 0050,TAIEX]
    python -m quant_platform.research.history build [--series ...]   # from cache only
    python -m quant_platform.research.history actions                # dividends, splits, total return
    python -m quant_platform.research.history status
    python -m quant_platform.research.history crosscheck [--series ...]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from quant_platform.research.history.actions import build_actions
from quant_platform.research.history.catalog import SERIES_BY_KEY
from quant_platform.research.history.crosscheck import _yahoo_json, crosscheck
from quant_platform.research.history.dataset import HistoryDataset
from quant_platform.research.history.odd_lot import build_odd_lot_report
from quant_platform.research.history.official import OfficialHistoryClient, SourceRefused

DEFAULT_BASE = Path("instance") / "research" / "history"


def _keys(value: str | None) -> list[str] | None:
    if not value:
        return None
    keys = [item.strip() for item in value.split(",") if item.strip()]
    unknown = [key for key in keys if key not in SERIES_BY_KEY]
    if unknown:
        raise SystemExit(f"未知序列：{', '.join(unknown)}；可用：{', '.join(SERIES_BY_KEY)}")
    return keys


def _summary(manifest: dict) -> None:
    for key, entry in (manifest.get("series") or {}).items():
        quality = entry.get("quality") or {}
        stress = quality.get("stress_covered") or {}
        print(
            f"{key:9s} {quality.get('rows', 0):6,d} 筆 {quality.get('first')}～{quality.get('last')} "
            f"缺交易日 {quality.get('missing_sessions', 0)}、無成交 {quality.get('no_trade_days', 0)}、"
            f"開高低收異常 {len(quality.get('ohlc_inconsistent') or [])}、分割註記 {quality.get('split_markers') or '無'}；"
            f"涵蓋下跌期 {sum(stress.values())}/{len(stress)}",
            flush=True,
        )
    if manifest.get("requests"):
        print(f"請求：網路 {manifest['requests']['network']} 次、快取 {manifest['requests']['cache']} 次")


def main() -> int:
    parser = argparse.ArgumentParser(description="長歷史研究資料集")
    parser.add_argument("command", choices=("fetch", "build", "actions", "oddlot", "status", "crosscheck", "stocks", "finmind",
                                            "chips", "tpex", "fundamentals", "cash", "filings", "alerts", "reductions", "insider", "buyback", "pledge", "tdcc",
                                            "holders", "paid", "finmind-daily", "paid-daily", "us"))
    parser.add_argument("--kind", choices=("govbank", "branches"), default="govbank", help="finmind-daily：八大行庫或分點")
    parser.add_argument("--part", help="finmind-daily --kind branches：第幾份／共幾份（例如 0/2），兩個下載分工")
    parser.add_argument("--datasets", help="finmind：逗號分隔的資料集，預設全部；statements＝三種財報；paid＝付費方案的資料集")
    parser.add_argument("--per-hour", type=int, help="finmind：這個程序每小時最多幾次（幾個下載同時跑時分配上限）")
    parser.add_argument("--refresh-quarter", help="finmind：季更新，due＝法定期限已過的最新一季；只重抓近期有交易、"
                                                  "還沒有這一季的檔（2026-10-07）")
    parser.add_argument("--codes", default="twse", choices=("twse", "tpex", "all", "lists", "paid-lists"),
                        help="finmind：上市、上櫃、全部，或 lists（下市清單、股票基本資料、期貨法人部位）")
    parser.add_argument("--exchange", default="twse,tpex", help="stocks：twse、tpex 或兩者")
    parser.add_argument("--from-year", type=int, default=2004, help="stocks：起始年")
    parser.add_argument("--every", type=int, default=5, help="oddlot：每幾個交易日抽樣一次")
    parser.add_argument("--series", help="逗號分隔，預設全部")
    parser.add_argument("--base", default=str(DEFAULT_BASE))
    args = parser.parse_args()
    base = Path(args.base)
    keys = _keys(args.series)

    if args.command == "us":          # 2026-11-21: US stocks, market series and every vintage of the revised statistics
        from quant_platform.research.history import us
        counts = us.fetch(base)
        report = us.status(base)
        print(f"美股個股與指數：這次抓到 {len(counts['prices'])}／{report['prices']['wanted']} 檔，存著 {report['prices']['kept']} 檔；"
              f"不修正的市場序列：這次抓到 {len(counts['daily'])}／{report['daily']['wanted']} 個；"
              f"會修正的統計（歷次公布版本）：存著 {report['revised']['kept']}／{report['revised']['wanted']} 個", flush=True)
        for series, entry in report["revised"]["series"].items():
            print(f"  {series} {us.REVISED[series][0]}：{entry['vintages']} 個版本，最新 {entry['last_vintage']} 公布、"
                  f"資料到 {entry['last_observation']}")
        missing = ([key for key in us.US_STOCKS if key not in report["prices"]["last"]]
                   + [key for key in us.DAILY if key not in report["daily"]["last_published"]]
                   + [key for key in us.REVISED if key not in report["revised"]["series"]])
        if missing:
            print("沒有抓到：" + "、".join(missing))
        return 0 if not missing else 1
    if args.command == "status":
        manifest_path = base / "manifest.json"
        if not manifest_path.is_file():
            print("尚未建立資料集")
            return 1
        _summary(json.loads(manifest_path.read_text(encoding="utf-8")))
        return 0
    if args.command == "crosscheck":
        report = crosscheck(base, keys=keys)
        for key, entry in report["series"].items():
            tr = entry.get("total_return_vs_yahoo_adjclose") or {}
            print(
                f"{key:9s} 共同 {entry['common_days']:5d} 天；僅官方 {entry['only_official']}、僅 Yahoo {entry['only_yahoo']}；"
                f">0.5% {entry['over_0_5pct']}、>2% {entry['over_2pct']}；最大 {entry['max_relative_difference']}；"
                f"分割 {entry['splits'] or '無'}（{entry['split_source'] or '－'}）；"
                f"Yahoo 未調整分割 {entry['yahoo_unadjusted_days']} 天；Yahoo 起 {entry['first_yahoo_day']}；"
                f"總報酬對 Yahoo 還原價 {tr.get('first', '－')} 起年化漂移 {tr.get('annualized_drift', '－')}",
                flush=True,
            )
        print(f"報告：{base / 'crosscheck.json'}")
        return 0

    if args.command == "oddlot":
        try:
            report = build_odd_lot_report(
                base, OfficialHistoryClient(base / "raw"), every=args.every,
                progress=lambda message: print(message, flush=True),
            )
        except SourceRefused as exc:
            print(f"官方來源拒絕連線，已停止：{exc}", file=sys.stderr)
            return 2
        for key, entry in report["series"].items():
            if entry.get("traded_sessions"):
                print(
                    f"{key:7s} 抽樣 {entry['sampled_sessions']} 天、有成交 {entry['traded_sessions']} 天；"
                    f"成交價相對收盤 中位 {entry['median_bps']:+.1f} bps、P10 {entry['p10_bps']:+.1f}、P90 {entry['p90_bps']:+.1f}；"
                    f"不高於收盤 {entry['at_or_below_close']:.0%}",
                    flush=True,
                )
                recent = entry.get("recent") or {}
                if recent.get("traded_sessions"):
                    rates = recent["fill_rates"]
                    print(
                        f"        {recent['since']} 起抽樣 {recent['sampled_sessions']} 天：中位 {recent['median_bps']:+.1f} bps、"
                        f"P95 {recent['p95_bps']:+.1f}、最高 {recent['max_bps']:+.1f}；買進限價收盤加 0.2% 成交 {rates['20']:.0%}、"
                        f"加 0.5% {rates['50']:.0%}、加 1% {rates['100']:.0%}、加 1.5% {rates['150']:.0%}",
                        flush=True,
                    )
        print(f"報告：{base / 'odd_lot.json'}")
        return 0

    if args.command == "stocks":
        from datetime import date as _date

        from quant_platform.research.history.dataset import read_series
        from quant_platform.research.history.stocks import TWSE_ALL_START, fetch_exchange, save_summary

        sessions = [row["date"] for row in read_series(base / "daily" / "TAIEX.parquet")]
        sessions = [day for day in sessions if day >= max(TWSE_ALL_START, _date(args.from_year, 1, 1))]
        client = OfficialHistoryClient(base / "raw")
        for exchange in [item.strip() for item in args.exchange.split(",") if item.strip()]:
            try:
                result = fetch_exchange(exchange, client, sessions, base, progress=lambda m: print(m, flush=True))
            except SourceRefused as exc:
                print(f"{exchange}：官方來源拒絕連線，已停止：{exc}", file=sys.stderr)
                return 2
            print(f"{exchange}：請求 {result['requests']} 次、寫入年份 {result['years']}", flush=True)
        path = save_summary(base)
        print(json.dumps(json.loads(path.read_text(encoding="utf-8")), ensure_ascii=False))
        return 0

    if args.command == "finmind":
        from quant_platform.config import Settings
        from quant_platform.research.history.finmind import (
            DATASETS, PAID, PAID_SHARE, PER_HOUR, STATEMENTS, env_token, fetch_all, fetch_lists, request_limit,
            stock_codes, tpex_codes,
        )
        from quant_platform.research.jobs import JobLog

        token = env_token(Path.cwd()) or Settings.from_env().finmind_token      # 2026-10-21: the .env as it is now
        if not token:
            print("沒有 FINMIND_TOKEN（.env）", file=sys.stderr)
            return 2
        if args.codes == "paid-lists":           # 2026-10-21: the paid whole-market tables, one request each
            from quant_platform.research.history.finmind import PAID_LISTS, path_for

            import gzip
            import urllib.parse
            import urllib.request

            from quant_platform.research.history.finmind import URL

            counts = {}
            for dataset in PAID_LISTS:
                query = urllib.parse.urlencode({"dataset": dataset, "start_date": "2000-01-01"})
                request = urllib.request.Request(f"{URL}?{query}", headers={"Authorization": f"Bearer {token}",
                                                                             "User-Agent": "StockResearch/1.0"})
                with urllib.request.urlopen(request, timeout=120) as response:
                    rows = json.loads(response.read().decode("utf-8")).get("data") or []
                path = path_for(base, dataset, "all")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(gzip.compress(json.dumps({"dataset": dataset, "code": "", "data": rows},
                                                          ensure_ascii=False).encode("utf-8")))
                counts[dataset] = len(rows)
            print(json.dumps(counts, ensure_ascii=False), flush=True)
            return 0
        if args.codes == "lists":
            with JobLog(base.parent).start("下載清單資料（FinMind：下市、股票基本資料、期貨法人部位）",
                                           "python -m quant_platform.research.history " + " ".join(sys.argv[1:])) as job:
                counts = fetch_lists(base, token)
                job.payload["summary"] = "、".join(f"{key} {value:,} 列" for key, value in counts.items())
            print(json.dumps(counts, ensure_ascii=False), flush=True)
            return 0
        text = args.datasets or ",".join(DATASETS)
        text = text.replace("statements", ",".join(STATEMENTS)).replace("paid", ",".join(PAID))
        datasets = [item.strip() for item in text.split(",") if item.strip()]
        codes = {"twse": stock_codes(base), "tpex": tpex_codes(base),
                 "all": sorted(set(stock_codes(base)) | set(tpex_codes(base)))}[args.codes]
        market = {"twse": "上市", "tpex": "上櫃", "all": "上市＋上櫃"}[args.codes]
        refresh = None
        if args.refresh_quarter:             # the quarterly statements refresh: trading codes only
            from datetime import date as day_type

            from quant_platform.research.fundamentals import due_quarter
            from quant_platform.research.history.finmind import active_codes

            refresh = (due_quarter(day_type.today()) if args.refresh_quarter == "due"
                       else day_type.fromisoformat(args.refresh_quarter))
            codes = sorted(set(codes) & set(active_codes(base)))
            market += f"，更新到 {refresh}"
        with JobLog(base.parent).start(f"下載 FinMind（{market}，{len(datasets)} 種 × {len(codes)} 檔：{'、'.join(datasets)}）"[:120],
                                       "python -m quant_platform.research.history " + " ".join(sys.argv[1:])) as job:
            per_hour = PER_HOUR
            if any(name in PAID for name in datasets):           # 2026-10-21: a paid plan's own hourly limit
                limit = request_limit(token)
                if not limit or limit <= 600:
                    job.payload["summary"] = f"帳號每小時上限 {limit}：不是付費方案，沒有下載"
                    print(job.payload["summary"], file=sys.stderr)
                    return 3
                per_hour = min(int(limit * PAID_SHARE), args.per_hour or limit)   # 2026-10-21: downloaders share it
            result = fetch_all(base, token, codes, datasets, job=job, refresh_before=refresh, per_hour=per_hour)
        print(json.dumps(result, ensure_ascii=False)[:2000], flush=True)
        return 0

    if args.command == "filings":           # 2026-12-11: the companies' own quarterly filings (contract liabilities)
        from datetime import date as day_type

        from quant_platform.research.filings import build_orders, download
        from quant_platform.research.jobs import JobLog

        with JobLog(base.parent).start("下載每季財報申報檔（公開資訊觀測站，合約負債）",
                                       "python -m quant_platform.research.history filings") as job:
            result = download(day_type.today())
            result = {**result, **build_orders(base)}
            job.payload["summary"] = (f"抓了 {len(result['fetched'])} 季、沒抓到 {result['failed'] or '無'}；"
                                      f"{result['rows']:,} 個公司季、修訂 {result['versions_added']}")
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0 if not result["failed"] else 2

    if args.command == "cash":              # 2026-11-20: the cash flow table alone (the statements table untouched)
        from quant_platform.research.fundamentals import build_cash

        print(json.dumps(build_cash(base), ensure_ascii=False), flush=True)
        return 0

    if args.command == "fundamentals":      # 2026-10-06: the quarterly statement table
        from quant_platform.research.fundamentals import build as build_fundamentals

        print(json.dumps(build_fundamentals(base), ensure_ascii=False), flush=True)
        return 0

    if args.command == "tpex":
        from quant_platform.research.history.stocks import build_tpex_from_finmind, save_summary

        result = build_tpex_from_finmind(base)
        save_summary(base)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0

    if args.command == "alerts":             # 2026-10-14: TWSE's attention and disposition announcements
        from datetime import date as _date

        from quant_platform.research.history.alerts import build as build_alerts
        from quant_platform.research.history.alerts import fetch as fetch_alerts
        from quant_platform.research.history.official import OfficialHistoryClient
        from quant_platform.research.jobs import JobLog

        with JobLog(base.parent).start("下載注意股與處置股公告（證交所，2014 起）",
                                       "python -m quant_platform.research.history alerts") as job:
            requested = fetch_alerts(OfficialHistoryClient(base / "raw"), _date.today())
            written = build_alerts(base)
            job.payload["summary"] = f"注意 {written['notice']:,} 筆、處置 {written['disposition']:,} 筆"
        print(json.dumps({"requested": requested, **written}, ensure_ascii=False), flush=True)
        return 0

    if args.command == "reductions":         # 2026-10-16: both exchanges' capital reductions and their details
        from datetime import date as _date

        from quant_platform.research.history import reductions
        from quant_platform.research.history.official import OfficialHistoryClient
        from quant_platform.research.jobs import JobLog

        with JobLog(base.parent).start("下載減資資料（證交所與櫃買，2005 起，含每筆換發比例與退還股款）",
                                       "python -m quant_platform.research.history reductions") as job:
            client = OfficialHistoryClient(base / "raw")
            listed = reductions.fetch(client, _date.today())
            known = sum(len(days) for days in reductions.exchanges(base / "raw", reductions.FIRST_YEAR).values())
            job.payload["summary"] = f"減資 {listed} 筆，換發比例已知 {known} 筆；請求 {client.requests} 次"
        print(json.dumps({"listed": listed, "terms": known, "requests": client.requests}, ensure_ascii=False), flush=True)
        return 0

    if args.command == "insider":            # 2026-10-19: insiders' advance notices of share transfers (MOPS)
        from datetime import date as _date

        from quant_platform.research.history import insider
        from quant_platform.research.jobs import JobLog

        with JobLog(base.parent).start("下載內部人持股轉讓事前申報（公開資訊觀測站，上市＋上櫃，2015-06 起每個交易日）",
                                       "python -m quant_platform.research.history insider") as job:
            fetched = insider.download(base, _date.today(), job=job)
            written = insider.build(base)
            job.payload["summary"] = (f"新下載 {fetched['stored']:,} 天、共 {written['days']:,} 天；申報 {written['filings']:,} 筆，"
                                      f"在市場賣出的 {written['on_market']:,} 筆")
        print(json.dumps({**fetched, **written}, ensure_ascii=False), flush=True)
        return 0

    if args.command == "finmind-daily":      # 2026-10-22: the government banks and the branches, a day a request
        from quant_platform.research.history import finmind_daily
        from quant_platform.research.history.finmind import PAID_SHARE, env_token, request_limit
        from quant_platform.research.jobs import JobLog

        token = env_token(Path.cwd())
        limit = request_limit(token) if token else None
        if not limit or limit <= 600:
            print("FinMind 不是付費方案，沒有下載", file=sys.stderr)
            return 3
        days = finmind_daily.sessions(base)
        if args.kind == "govbank":
            tasks = [("", day) for day in days]
            title = f"下載八大行庫買賣（2021-06-30 起 {len(days)} 個交易日，一天一次全市場）"
        else:
            codes = finmind_daily.branch_codes(base)
            part, parts = (int(value) for value in (args.part or "0/1").split("/"))
            codes = codes[part::parts]
            tasks = [(code, day) for code in codes for day in days]
            title = f"下載分點買賣（{len(codes)} 檔 × {len(days)} 個交易日，第 {part + 1}／{parts} 份）"
        per_hour = min(int(limit * PAID_SHARE), args.per_hour or limit)
        with JobLog(base.parent).start(title, "python -m quant_platform.research.history " + " ".join(sys.argv[1:])) as job:
            found = finmind_daily.download(base, token, tasks, args.kind, per_hour, job)
            job.payload["summary"] = f"請求 {found['asked']:,} 次、已有 {found['skipped']:,}、錯誤 {found['errors']}"
        print(json.dumps(found, ensure_ascii=False), flush=True)
        return 0

    if args.command == "paid-daily":
        # 2026-11-02: the paid tables had stopped on 10-21/22 (downloaded once, nothing daily) and the forward accounts
        # reading them decided on "no block trade, no branch buying" since: every day the plan lasts, what is missing —
        # the government banks' and the four tables' days (one request each, every stock), the branches' stock-days —
        # then the tables (history/paid.py; paid/through.json, the last day each covers)
        from quant_platform.research.history import finmind_daily, paid
        from quant_platform.research.history.finmind import PAID_SHARE, env_token, request_limit
        from quant_platform.research.jobs import JobLog

        token = env_token(Path.cwd())
        limit = request_limit(token) if token else None
        if not limit or limit <= 600:
            print("FinMind 不是付費方案，沒有下載", file=sys.stderr)
            return 3
        days = finmind_daily.sessions(base)
        fresh = days[-2] if len(days) >= 2 else (days[-1] if days else None)    # the last two sessions may not be out
        per_hour = min(int(limit * PAID_SHARE), args.per_hour or limit)
        plans = [("govbank", [("", day) for day in days])]
        plans += [(dataset, [("", day) for day in days if day >= finmind_daily.BY_DATE_FROM])
                  for dataset in finmind_daily.PAID_BY_DATE]
        branch_tasks, branch_days = [], set()
        for code in finmind_daily.branch_codes(base):
            folder = base / "raw" / "finmind" / "branches" / code
            stored = {name[:10] for name in os.listdir(folder)} if folder.is_dir() else set()
            branch_days.update(stored)
            branch_tasks += [(code, day) for day in days if day.isoformat() not in stored]
        plans.append(("branches", branch_tasks))
        published = {day for day in days if day.isoformat() in branch_days}     # 2026-11-03: a day others have
        found = {}
        with JobLog(base.parent).start("付費資料每天補到最新（八大行庫、融資維持率、借券擔保、鉅額交易、主力集中度、分點）",
                                       "python -m quant_platform.research.history " + " ".join(sys.argv[1:])) as job:
            for kind, tasks in plans:
                missing = [(code, day) for code, day in tasks if not finmind_daily.task_path(base, kind, code, day).is_file()]
                job.update(current=f"{kind}：{len(missing):,} 個要抓", force=True)
                found[kind] = finmind_daily.download(base, token, missing, kind, per_hour, job, fresh=fresh,
                                                     published=published if kind == "branches" else None)
            found["tables"] = paid.update(base)
            covered = json.loads((paid.folder(base) / paid.THROUGH).read_text(encoding="utf-8"))
            asked = "、".join(f"{kind} {item['asked']:,}" for kind, item in found.items() if kind != "tables" and item["asked"])
            job.payload["summary"] = (f"請求 {asked}" if asked else "沒有缺的日子") + (
                f"；各表涵蓋到 {min(covered.get(name, '') for name in (*paid.TABLES, paid.GOVBANK))}")
        print(json.dumps(found, ensure_ascii=False), flush=True)
        return 0

    if args.command == "paid":               # 2026-10-21: the paid FinMind tables, one Parquet file each
        from quant_platform.research.history import paid

        chosen = tuple(item.strip() for item in args.datasets.split(",") if item.strip()) if args.datasets else None
        print(json.dumps(paid.build(base, chosen) if chosen else paid.build(base), ensure_ascii=False), flush=True)
        return 0

    if args.command == "holders":            # 2026-10-21: FinMind's holder history and the weekly files, one table
        from quant_platform.research.history import tdcc

        print(json.dumps(tdcc.build(base), ensure_ascii=False), flush=True)
        return 0

    if args.command == "tdcc":               # 2026-10-20: the depository's weekly holder distribution (latest week)
        from quant_platform.research.history import tdcc

        found = tdcc.fetch(base)
        print(json.dumps({**found, **(tdcc.build(base) if found["stored"] else {})}, ensure_ascii=False), flush=True)
        return 0

    if args.command == "pledge":             # 2026-10-20: directors' pledged shares (MOPS IRB180, a page a month)
        from datetime import date as _date

        from quant_platform.research.history import pledge
        from quant_platform.research.jobs import JobLog

        with JobLog(base.parent).start("下載董監質押比率（公開資訊觀測站 IRB180，上市＋上櫃，2015 起每月）",
                                       "python -m quant_platform.research.history pledge") as job:
            fetched = pledge.fetch(base, _date.today())
            written = pledge.build(base)
            job.payload["summary"] = f"請求 {fetched['asked']} 次；{written['months']} 個月、{written['rows']:,} 筆"
        print(json.dumps({**fetched, **written}, ensure_ascii=False), flush=True)
        return 0

    if args.command == "buyback":            # 2026-10-19: companies' buyback programs (MOPS 庫藏股統計彙總表)
        from datetime import date as _date

        from quant_platform.research.history import buyback
        from quant_platform.research.jobs import JobLog

        with JobLog(base.parent).start("下載庫藏股買回案（公開資訊觀測站，上市＋上櫃，2015 起）",
                                       "python -m quant_platform.research.history buyback") as job:
            fetched = buyback.fetch(base, _date.today())
            written = buyback.build(base)
            job.payload["summary"] = f"請求 {fetched['asked']} 次；買回案 {written['programs']:,} 筆（維護股東權益 {written['protect']:,} 筆）"
        print(json.dumps({**fetched, **written}, ensure_ascii=False), flush=True)
        return 0

    if args.command == "chips":
        from quant_platform.research.chips import build as build_chips
        from quant_platform.research.jobs import JobLog

        with JobLog(base.parent).start("整理籌碼與基本面資料（FinMind → Parquet）",
                                       "python -m quant_platform.research.history chips") as job:
            written = build_chips(base, job=job)
        print(json.dumps(written, ensure_ascii=False), flush=True)
        return 0

    if args.command == "actions":
        client = OfficialHistoryClient(base / "raw")
        try:
            report = build_actions(
                base, client, yahoo_fetch=_yahoo_json, progress=lambda message: print(message, flush=True)
            )
        except SourceRefused as exc:
            print(f"官方來源拒絕連線，已停止：{exc}", file=sys.stderr)
            return 2
        for key, entry in report["series"].items():
            check = entry.get("yahoo_dividend_check") or {}
            print(
                f"{key:7s} {entry['first']}～{entry['last']} 現金股利 {entry['cash_dividends']} 次、"
                f"配股 {entry['stock_dividends']} 次、分割 {entry['splits'] or '無'}；"
                f"總報酬年化 {entry['total_return_cagr']:.2%}"
                f"（未調整價格 {entry['price_only_cagr_unadjusted']:.2%}）；"
                f"參考價不符 {len(entry['reference_mismatches'])} 筆；"
                f"Yahoo 股利 {check.get('yahoo_events', '－')} 次、金額不符 {len(check.get('amount_mismatches') or [])} 筆；"
                f"來源 {', '.join(entry['sources']) or '無'}",
                flush=True,
            )
        print(f"報告：{base / 'actions.json'}")
        return 0

    client = OfficialHistoryClient(base / "raw", offline=args.command == "build")
    dataset = HistoryDataset(base, client=client, progress=lambda message: print(message, flush=True))
    try:
        manifest = dataset.build(keys)
    except SourceRefused as exc:
        print(f"官方來源拒絕連線，已停止（快取保留，可稍後續抓）：{exc}", file=sys.stderr)
        return 2
    _summary(manifest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
