#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_history_scan_incremental_v0_1.py —— history_scan.db 增量追加新交易日。

## 数据来源（与 2026-12-11 重建该库时使用的公开源一致，本次已实测可达）

- 个股 / 指数：新浪 `CN_MarketData.getKLineData`（`scale=240&ma=no`，日线，未复权）
  `https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData`
- 行业板块：同花顺 `d.10jqka.com.cn` 按年线接口（`bk_<code>/01/<year>.js`，未复权）
  `http://d.10jqka.com.cn/v6/line/bk_<code>/01/<year>.js`

来源核对依据：`research/scripts/backfill_history_v0_1.py`（库内 `scan_series.provider`
分别为 `sina` / `ths`，`price_type` 全部 `raw`）。

## 口径（硬约束）

- **只追加** `trade_date > 库内全局最新交易日` 的行；**不 UPDATE、不 DELETE 任何
  scan_daily 历史行**（主键 `(series_id, trade_date)` + `INSERT OR IGNORE`）。
- 写入前必须存在与当前库等大的备份（默认 `.tmp/backups/`），否则拒绝写入。
- 追加前做**重叠校验**：远端与库内最后一行同日的收盘价必须一致（容差 1e-6），
  不一致或无法重叠 → 该序列跳过并报告，不改历史。
- 日期格式**沿用该序列既有格式**（个股/指数 `YYYY-MM-DD`，行业板块 `YYYYMMDD`）。
- 拉不到 / 返回空 / 部分日期缺失：如实记录缺口，**绝不编造或插值**。
- 串行/并发均只读远端公开接口；并发默认 6，带节流与重试。

## 用法

    python scripts/fetch_history_scan_incremental_v0_1.py --check
    python scripts/fetch_history_scan_incremental_v0_1.py --write \
        --report deliverables/data_update_2026-12-30.json
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import io
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "research", "database", "history_scan.db")
DEFAULT_BACKUP = os.path.join(
    ROOT, ".tmp", "backups", "history_scan_HS-2026-12-11_20261230.db")
DEFAULT_REPORT = os.path.join(ROOT, "deliverables", "data_update_2026-12-30.json")

SOURCES = {
    "stock": {
        "provider": "sina",
        "api": "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
               "CN_MarketData.getKLineData?symbol=<symbol>&scale=240&ma=no&datalen=<n>",
        "note": "新浪日线（未复权），字段 day/open/high/low/close/volume",
    },
    "index": {
        "provider": "sina",
        "api": "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
               "CN_MarketData.getKLineData?symbol=<symbol>&scale=240&ma=no&datalen=<n>",
        "note": "新浪指数日线（未复权）",
    },
    "industry_board": {
        "provider": "ths",
        "api": "http://d.10jqka.com.cn/v6/line/bk_<code>/01/<year>.js",
        "note": "同花顺行业板块按年日线（未复权），字段 date,open,high,low,close,volume,...",
    },
}

UA_SINA = {"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn"}
UA_THS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"),
    "Referer": "http://q.10jqka.com.cn/",
}
DATALEN = 80
RETRIES = 3
RETRIES_THS = 12
THS_PACING = 3.0
THS_BACKOFF = 90.0
THS_CACHE_DIR = os.path.join(ROOT, ".tmp", "ths_cache")
TIMEOUT = 25
_THS_LOCK = threading.Lock()


def norm_date(d: str) -> str:
    d = (d or "").strip()
    if len(d) == 8 and d.isdigit():
        return "%s-%s-%s" % (d[:4], d[4:6], d[6:])
    return d


def compact(d: str) -> str:
    return d.replace("-", "")


def _get_json(url: str, headers: dict) -> object:
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def fetch_sina(symbol: str) -> tuple[list, str | None]:
    """返回 [(date_iso, open, high, low, close, volume)]，按日期升序。"""
    url = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
           "CN_MarketData.getKLineData?symbol=%s&scale=240&ma=no&datalen=%d"
           % (symbol, DATALEN))
    last_err = None
    for attempt in range(RETRIES):
        try:
            data = _get_json(url, UA_SINA)
            if not isinstance(data, list):
                return [], "empty_or_null"
            out = []
            for x in data:
                try:
                    out.append((str(x["day"]), float(x["open"]), float(x["high"]),
                                float(x["low"]), float(x["close"]), float(x["volume"])))
                except (KeyError, TypeError, ValueError):
                    continue
            out.sort(key=lambda r: r[0])
            return out, None
        except Exception as exc:  # noqa: BLE001
            last_err = "%s: %s" % (type(exc).__name__, str(exc)[:80])
            time.sleep(0.5 * (attempt + 1))
    return [], last_err or "unreachable"


def fetch_ths_board(symbol: str, year: int) -> tuple[list, str | None]:
    """同花顺板块按年线。symbol 形如 bk_881101。

    同花顺对突发请求会返回 HTTP 403（限流）→ 全局限流（串行）+ 成功响应缓存 +
    403 退避冷却重试。缓存只用于本次增量拉取的重试续跑，不改历史。
    """
    code = symbol[3:] if symbol.startswith("bk_") else symbol
    urls = [
        ("year", "http://d.10jqka.com.cn/v6/line/bk_%s/01/%d.js" % (code, year)),
        ("last", "http://d.10jqka.com.cn/v6/line/bk_%s/01/last.js" % code),
    ]
    os.makedirs(THS_CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(THS_CACHE_DIR, "bk_%s_%d.json" % (code, year))
    last_err = None
    with _THS_LOCK:
        if os.path.isfile(cache_path):
            try:
                with io.open(cache_path, encoding="utf-8") as fh:
                    doc = json.load(fh)
                rows = [(r[0], float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]))
                        for r in doc.get("rows") or []]
                return rows, None
            except Exception:  # noqa: BLE001
                pass
        for src, url in urls:
            for attempt in range(RETRIES_THS):
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers=UA_THS),
                                                timeout=TIMEOUT) as resp:
                        raw = resp.read().decode("utf-8", "replace")
                    m = re.search(r'"data":"([^"]*)"', raw)
                    if not m:
                        return [], "no_data_field"
                    out = []
                    for seg in m.group(1).split(";"):
                        p = seg.split(",")
                        if len(p) < 6:
                            continue
                        try:
                            d = p[0].strip()
                            if len(d) != 8 or not d.isdigit():
                                continue
                            out.append((norm_date(d), float(p[1]), float(p[2]), float(p[3]),
                                        float(p[4]), float(p[5])))
                        except (TypeError, ValueError):
                            continue
                    out.sort(key=lambda r: r[0])
                    with io.open(cache_path, "w", encoding="utf-8", newline="\n") as fh:
                        fh.write(json.dumps({"symbol": symbol, "year": year, "source": src,
                                             "fetched_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                                             "rows": out}, ensure_ascii=False))
                    time.sleep(THS_PACING)
                    return out, None
                except urllib.error.HTTPError as exc:
                    last_err = "HTTPError: %s" % exc
                    if src == "year" and exc.code in (404, 500, 502, 503):
                        break  # 该板块按年接口不提供（如旧代码）→ 回退 last.js（近 140 交易日）
                    # 403 限流：冷却后重试（退避），避免越打越封
                    time.sleep(THS_BACKOFF + 30.0 * attempt)
                except Exception as exc:  # noqa: BLE001
                    last_err = "%s: %s" % (type(exc).__name__, str(exc)[:80])
                    time.sleep(THS_BACKOFF + 30.0 * attempt)
        return [], last_err or "unreachable"


def fetch_series(kind: str, symbol: str, year: int) -> dict:
    t0 = time.time()
    if kind == "industry_board":
        rows, err = fetch_ths_board(symbol, year)
    else:
        rows, err = fetch_sina(symbol)
        time.sleep(0.05)
    return {"kind": kind, "symbol": symbol, "rows": rows, "error": err,
            "elapsed": round(time.time() - t0, 3)}


def fmt_of(con: sqlite3.Connection, sid: str) -> str:
    r = con.execute("SELECT trade_date FROM scan_daily WHERE series_id=? LIMIT 1", (sid,)).fetchone()
    return "dashed" if (r and "-" in r[0]) else "compact"


def load_series(con: sqlite3.Connection, kinds: list[str], limit: int | None):
    q = ("SELECT series_id, name, kind, provider, symbol, first_date, last_date, rows "
         "FROM scan_series WHERE kind IN (%s) AND rows>0 ORDER BY kind, series_id"
         % ",".join("?" for _ in kinds))
    out = list(con.execute(q, kinds))
    if limit:
        out = out[:limit]
    return out


def validate_rows(rows: list) -> tuple[list, int]:
    """基础合法性检查：价格为正、high>=low。返回 (valid, dropped)。"""
    valid, dropped = [], 0
    for r in rows:
        d, o, h, l, c, v = r
        if not (o and h and l and c) or min(o, h, l, c) <= 0 or h < l or v is None or v < 0:
            dropped += 1
            continue
        valid.append(r)
    return valid, dropped


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="history_scan.db 增量追加新交易日（只追加，不改历史）")
    ap.add_argument("--check", action="store_true", help="只读检查（默认）")
    ap.add_argument("--write", action="store_true", help="写入新交易日")
    ap.add_argument("--kinds", default="stock,industry_board,index")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--year", type=int, default=2026, help="同花顺按年接口年份")
    ap.add_argument("--cutoff", default=None, help="只追加 > cutoff 的日期（缺省=库内全局最新日）")
    ap.add_argument("--backup", default=DEFAULT_BACKUP)
    ap.add_argument("--report", default=DEFAULT_REPORT)
    a = ap.parse_args(argv)
    if not os.path.exists(DB):
        print("FAIL: 数据库不存在 %s" % DB)
        return 1
    kinds = [k.strip() for k in a.kinds.split(",") if k.strip()]
    for k in kinds:
        if k not in SOURCES:
            print("FAIL: 未知 kind %r（可用：%s）" % (k, ", ".join(SOURCES)))
            return 1

    con = sqlite3.connect(DB, timeout=60)
    con.execute("PRAGMA synchronous=NORMAL")
    try:
        db_max = norm_date(con.execute("SELECT MAX(trade_date) FROM scan_daily").fetchone()[0])
        cutoff = a.cutoff or db_max
        print("库内全局最新交易日=%s · 追加 cutoff(> %s)" % (db_max, cutoff))

        series = load_series(con, kinds, a.limit)
        print("目标序列 %d 条：%s" % (len(series), ", ".join(
            "%s=%d" % (k, sum(1 for s in series if s[2] == k)) for k in kinds)))

        # 备份 pre-flight（只读检查也要报告）
        backup_ok = False
        if os.path.isfile(a.backup):
            backup_ok = os.path.getsize(a.backup) == os.path.getsize(DB)
        print("备份 %s：%s" % (a.backup, "OK（等大）" if backup_ok else "缺失或大小不一致"))
        if a.write and not backup_ok:
            print("REFUSE: 写入前必须先有与当前库等大的备份（--backup）")
            return 2

        # 先取交易日历（CSI300 新行）——用于判断各序列缺口
        cal_rows, cal_err = fetch_sina("sh000300")
        calendar = sorted({r[0] for r in cal_rows if r[0] > cutoff})
        if not calendar:
            print("FAIL: 基准 sh000300 未取到 > %s 的新交易日（%s）" % (cutoff, cal_err or "empty"))
            return 2
        print("新交易日 %d 个：%s" % (len(calendar), ", ".join(calendar)))

        last_close = {}
        fmts = {}
        for sid, _name, _kind, _prov, _sym, _fd, ld, _rows in series:
            row = con.execute(
                "SELECT trade_date, close FROM scan_daily WHERE series_id=? ORDER BY trade_date DESC LIMIT 1",
                (sid,)).fetchone()
            last_close[sid] = (norm_date(row[0]), row[1]) if row else (norm_date(ld or ""), None)
            fmts[sid] = fmt_of(con, sid)

        results = {}
        t_start = time.time()
        fetched = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, a.workers)) as ex:
            futs = {}
            for sid, name, kind, prov, sym, fd, ld, nrows in series:
                if not sym:
                    results[sid] = {"error": "no_symbol", "rows": []}
                    continue
                futs[ex.submit(fetch_series, kind, sym, a.year)] = sid
            for fut in concurrent.futures.as_completed(futs):
                sid = futs[fut]
                try:
                    results[sid] = fut.result()
                except Exception as exc:  # noqa: BLE001
                    results[sid] = {"error": "%s: %s" % (type(exc).__name__, str(exc)[:80]),
                                    "rows": []}
                fetched += 1
                if fetched % 500 == 0:
                    print("  fetched %d/%d (%.1fs)" % (fetched, len(series),
                                                       time.time() - t_start), flush=True)

        now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        stats = {k: {"series_total": 0, "appended_series": 0, "appended_rows": 0,
                     "no_new_rows": 0, "overlap_mismatch": 0, "no_overlap": 0,
                     "fetch_failed": 0, "parse_empty": 0, "invalid_rows_dropped": 0,
                     "partial_series": 0, "complete_series": 0, "no_new_series_list": [],
                     "failures": [], "partial": []} for k in kinds}
        per_day = {k: {} for k in kinds}
        updated = 0
        for sid, name, kind, prov, sym, fd, ld, nrows in series:
            st = stats[kind]
            st["series_total"] += 1
            res = results.get(sid) or {"error": "missing_result", "rows": []}
            if res.get("error"):
                st["fetch_failed"] += 1
                st["failures"].append({"series_id": sid, "name": name, "symbol": sym,
                                       "error": res.get("error")})
                continue
            rows, dropped = validate_rows(res.get("rows") or [])
            st["invalid_rows_dropped"] += dropped
            if not rows:
                st["parse_empty"] += 1
                st["failures"].append({"series_id": sid, "name": name, "symbol": sym,
                                       "error": "empty"})
                continue
            remote_by_date = {r[0]: r for r in rows}
            db_last, db_close = last_close[sid]
            if db_last in remote_by_date:
                rc = remote_by_date[db_last][4]
                if db_close is not None and abs(rc - db_close) > 1e-6:
                    st["overlap_mismatch"] += 1
                    st["failures"].append({
                        "series_id": sid, "name": name, "symbol": sym,
                        "error": "overlap_mismatch", "date": db_last,
                        "db_close": db_close, "remote_close": rc})
                    continue
            new_rows = [r for r in rows if r[0] > cutoff]
            if not new_rows:
                st["no_new_rows"] += 1
                st["no_new_series_list"].append({
                    "series_id": sid, "name": name, "db_last": db_last,
                    "remote_last": rows[-1][0]})
                continue
            if db_last not in remote_by_date:
                st["no_overlap"] += 1
                st["failures"].append({
                    "series_id": sid, "name": name, "symbol": sym,
                    "error": "no_overlap_window", "db_last": db_last,
                    "remote_first": rows[0][0], "remote_last": rows[-1][0]})
                continue

            fmt = fmts[sid]
            payload = []
            for d, o, h, l, c, v in new_rows:
                td = d if fmt == "dashed" else compact(d)
                payload.append((sid, td, o, h, l, c, v))
            if a.write:
                before = con.total_changes
                con.executemany(
                    "INSERT OR IGNORE INTO scan_daily "
                    "(series_id, trade_date, open, high, low, close, volume) VALUES (?,?,?,?,?,?,?)",
                    payload)
                inserted = con.total_changes - before
                n2, f2, l2 = con.execute(
                    "SELECT COUNT(*), MIN(trade_date), MAX(trade_date) FROM scan_daily WHERE series_id=?",
                    (sid,)).fetchone()
                con.execute(
                    "UPDATE scan_series SET rows=?, first_date=?, last_date=?, fetched_at=? "
                    "WHERE series_id=?", (n2, f2, l2, now, sid))
                updated += 1
                if updated % (10 if kind == "industry_board" else 200) == 0:
                    con.commit()
            else:
                inserted = len(payload)
            st["appended_series"] += 1
            st["appended_rows"] += inserted
            dates = [r[0] for r in new_rows]
            for d in dates:
                per_day[kind][d] = per_day[kind].get(d, 0) + 1
            missing = [d for d in calendar if d not in set(dates)]
            if missing:
                st["partial_series"] += 1
                st["partial"].append({"series_id": sid, "name": name, "dates": dates,
                                      "missing_dates": missing})
            else:
                st["complete_series"] += 1
        if a.write:
            con.commit()
            # 数据来源与拉取时间写入 scan_meta（仅元数据，不动 scan_daily 历史行）
            meta_key = "incremental_update_%s" % cutoff
            old_meta = con.execute("SELECT v FROM scan_meta WHERE k=?", (meta_key,)).fetchone()
            prev = {}
            if old_meta and old_meta[0]:
                try:
                    prev = json.loads(old_meta[0])
                except Exception:  # noqa: BLE001
                    prev = {}
            prev_sources = dict(prev.get("sources") or {})
            prev_sources.update({k: SOURCES[k] for k in kinds})
            prev_rows = dict(prev.get("appended_rows_by_kind") or {})
            prev_rows.update({k: stats[k]["appended_rows"] for k in kinds})
            meta_val = json.dumps({
                "fetched_at": now,
                "cutoff": cutoff,
                "calendar_new_dates": calendar,
                "sources": prev_sources,
                "appended_rows_by_kind": prev_rows,
                "script": "scripts/fetch_history_scan_incremental_v0_1.py",
            }, ensure_ascii=False, sort_keys=True)
            con.execute("INSERT OR REPLACE INTO scan_meta (k, v) VALUES (?, ?)",
                        (meta_key, meta_val))
            con.commit()

        report = {
            "generated_at": now,
            "db": os.path.relpath(DB, ROOT).replace(os.sep, "/"),
            "backup": os.path.relpath(a.backup, ROOT).replace(os.sep, "/") if os.path.isfile(a.backup) else None,
            "mode": "write" if a.write else "check",
            "cutoff": cutoff,
            "db_max_before": db_max,
            "sources": {k: SOURCES[k] for k in kinds},
            "calendar_new_dates": calendar,
            "calendar_new_trading_days": len(calendar),
            "by_kind": stats,
            "appended_rows_per_day": {k: dict(sorted(per_day[k].items())) for k in kinds},
            "elapsed_sec": round(time.time() - t_start, 2),
        }
        os.makedirs(os.path.dirname(a.report), exist_ok=True)
        with io.open(a.report, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print("\n=== 汇总（%s）===" % ("已写入" if a.write else "只读，未写入"))
        for k in kinds:
            s = stats[k]
            print("%-16s 序列 %4d · 追加 %5d 行 / %4d 条 · 无新行 %4d · 部分缺口 %3d · 完整 %4d"
                  " · 重叠不一致 %d · 无重叠 %d · 取数失败 %d · 空 %d"
                  % (k, s["series_total"], s["appended_rows"], s["appended_series"],
                     s["no_new_rows"], s["partial_series"], s["complete_series"],
                     s["overlap_mismatch"], s["no_overlap"], s["fetch_failed"], s["parse_empty"]))
        print("报告：%s" % a.report)
        return 0
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
