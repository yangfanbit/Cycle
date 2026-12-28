# -*- coding: utf-8 -*-
# [ARCHIVED 2026-12-28] 迁自 THREEC-LAB/scripts，仅作 provenance 归档。
# 运行需 history_scan.db（1.7 GB，gitignored）及 THREEC-LAB/data；主项目 CI 不复算本产物。
"""THREEC-LAB 公共工具：只读打开历史库、日期/板块/涨跌停价规则。"""
from __future__ import annotations

import sqlite3
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = LAB_ROOT / "data"
OUT_DIR = LAB_ROOT / "output"
HISTORY_DB = Path(r"d:\AAIWORK\Freedom\THREEC\research\database\history_scan.db")

# 历史库股票数据从 2001-07-25 起才覆盖全部老股；之前仅零星样本
STOCK_DATA_FULL_START = "2001-07-25"
GEM_REFORM_DATE = "2020-08-24"       # 创业板注册制改革，涨跌幅 10% -> 20%
STAR_LAUNCH_DATE = "2019-07-22"      # 科创板开市，20%
MAIN_ST_10PCT_DATE = "2026-07-06"    # 主板风险警示股涨跌幅 5% -> 10%
BSE_30PCT_START = "2020-07-27"       # 精选层/北交所 30%（此前新三板规则不在本库口径）


def open_history_ro() -> sqlite3.Connection:
    """只读打开历史库（不复制、不写入）。"""
    uri = "file:" + str(HISTORY_DB).replace("\\", "/") + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.execute("PRAGMA query_only=ON")
    return conn


def norm_date(d: str) -> str:
    """统一为 YYYY-MM-DD（股票/指数为 ISO，行业板块为 YYYYMMDD）。"""
    d = (d or "").strip()
    if len(d) == 8 and d.isdigit():
        return f"{d[:4]}-{d[4:6]}-{d[6:]}"
    return d


def board_of(symbol: str) -> str:
    s = (symbol or "").lower()
    if s.startswith("sh68"):
        return "STAR"
    if s.startswith("sz30"):
        return "GEM"
    if s.startswith("bj"):
        return "BSE"
    return "MAIN"


def board_label(board: str) -> str:
    return {"MAIN": "主板", "GEM": "创业板", "STAR": "科创板", "BSE": "北交所"}.get(board, board)


def limit_price(prev_close: float, pct: float) -> float:
    """涨停价 = 前收盘 × (1 + 涨跌幅)，四舍五入到 0.01 元。"""
    v = Decimal(str(prev_close)) * (Decimal("1") + Decimal(str(pct)) / Decimal("100"))
    return float(v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def cents(x: float) -> int:
    return int(round(float(x) * 100))


def new_listing_window(board: str, listing_date: str) -> int:
    """注册制/科创板新股上市前 N 个交易日不设涨跌幅，需要排除。"""
    if board == "STAR":
        return 5
    if board == "GEM":
        return 5 if listing_date >= GEM_REFORM_DATE else 1
    if board == "MAIN":
        return 5 if listing_date >= "2023-04-10" else 1
    if board == "BSE":
        return 1
    return 1


def base_limit_pct(board: str, trade_date: str) -> float | None:
    """不考虑 ST 的常规涨跌幅档位；BSE 2020-07-27 前返回 None（规则不支持）。"""
    if board == "MAIN":
        return 10.0
    if board == "GEM":
        return 20.0 if trade_date >= GEM_REFORM_DATE else 10.0
    if board == "STAR":
        return 20.0
    if board == "BSE":
        return 30.0 if trade_date >= BSE_30PCT_START else None
    return None
