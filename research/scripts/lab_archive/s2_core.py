# -*- coding: utf-8 -*-
# [ARCHIVED 2026-12-28] 迁自 THREEC-LAB/scripts，仅作 provenance 归档。
# 运行需 history_scan.db（1.7 GB，gitignored）及 THREEC-LAB/data；主项目 CI 不复算本产物。
"""S2 波段识别核心：涨停梯队特征、高潮判定、主升→回撤→衰退分段、价格伴生字段。

口径（v1，冻结）：
  涨停宇宙（梯队宇宙） = S1 涨停事件中排除 次新股(is_recent_ipo=1)、历史ST/5%档(is_st_like=1)、北交所(board=BSE)；
    —— 这三类连板高度不可与主板/创业板/科创板 10%/20% 板直接比较，排除方向为「漏报」。
  分析区间 = 2010-01-04 ~ 2026-12-11（两条路径同区间，便于对比）。
  高潮候选（粗粒度，不做精细涨幅划分）：
    金字塔型：最高连板 H>=4 且 涨停家数 n>=4 且 梯队层数 levels>=2；
    浅梯队金字塔：H==3 且 levels>=3 且 n>=7；
    宽底趋势型：2<=H<=3 且 n>=7（覆盖 2017 有色这类「家数多、高度低」的趋势型主线）。
  波段 = 同组活跃日的连续段（活跃：n>=2 或 H>=2；允许最多 2 个交易日空档），每段取峰值日为主高潮；
    主升(成形) = 段起点 → 高潮日；回撤 = 高潮日次日 → 塌陷确认日；
    衰退 = 塌陷确认日次日 → 段末（若段末不晚于塌陷确认日，则衰退未展开，标 complete=false）。
  塌陷确认日 = 高潮后首个满足以下任一条件的交易日：
    H_t < H_c，或 n_t <= 0.5*n_c（空仓日 n=0 自然满足）。
  「走势伴生字段」（板块指数/等权成员指数涨跌）只记录，不作判据。
"""
from __future__ import annotations

import csv
import json
import math
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from pathlib import Path

from lab_common import DATA_DIR, OUT_DIR, norm_date, open_history_ro

S2_START = "2010-01-04"
S2_END = "2026-12-11"

# 高潮判定参数（冻结）
DEEP_MIN_H = 4          # 金字塔型最低最高板
DEEP_MIN_N = 4          # 金字塔型最低涨停家数
SHALLOW_H = 3           # 浅梯队金字塔最高板
SHALLOW_MIN_N = 7
SHALLOW_MIN_LEVELS = 3
WIDE_MIN_H = 2
WIDE_MAX_H = 3
WIDE_MIN_N = 7

# 波段分段参数（冻结）
GAP_TOL = 2             # 活跃日之间最多允许的空档交易日数
DEDUPE_DAYS = 20        # 同组/相似簇高潮去重窗口（交易日）

OLD_ERA_END = "2018-11-26"

WAVE_RULES_TEXT = {
    "universe": "S1涨停事件，排除次新股(上市60交易日内)/历史ST与5%档/北交所；排除方向=漏报",
    "range": f"{S2_START} ~ {S2_END}",
    "climax_pyramid": f"金字塔型：H>={DEEP_MIN_H} 且 n>={DEEP_MIN_N} 且 levels>=2；或 H=={SHALLOW_H} 且 levels>={SHALLOW_MIN_LEVELS} 且 n>={SHALLOW_MIN_N}",
    "climax_wide": f"宽底趋势型：{WIDE_MIN_H}<=H<={WIDE_MAX_H} 且 n>={WIDE_MIN_N}（levels>=2 自然成立）",
    "active": "组内当日 n>=2 或 H>=2；活跃日空档<=2个交易日仍属同一段",
    "peak": "每段取候选高潮中 score=2H+0.4n+0.5levels 最高者为主高潮",
    "stages": "主升=段起点→高潮日；回撤=高潮次日→塌陷确认日（H<Hc 或 n<=0.5nc）；衰退=塌陷次日→段末",
    "complete": "完整走完 = 塌陷确认且段末晚于塌陷日（衰退段>=1个交易日）",
    "price": "价格涨跌为伴生字段，不作判据",
}


def load_universe() -> list[dict]:
    """读取 S1 涨停事件并筛出梯队宇宙。"""
    events = []
    with (DATA_DIR / "limit_up_events.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["is_recent_ipo"] == "1" or r["is_st_like"] == "1" or r["board"] == "BSE":
                continue
            d = r["trade_date"]
            if not (S2_START <= d <= S2_END):
                continue
            events.append(dict(
                sid=r["series_id"], date=d, name=r["name"], board=r["board"],
                limit_pct=float(r["limit_pct"]), streak=int(r["streak"]),
                yizi=(r["is_yizi"] == "1"), tzi=(r["is_tzi"] == "1"),
                open=float(r["open"]), high=float(r["high"]), low=float(r["low"]),
                close=float(r["close"]), pct_chg=float(r["pct_chg"]),
            ))
    return events


class PitBoardMap:
    """PIT 滚动个股->行业板块映射：事件日 d 取 <= d 的最近快照日 top1。"""

    def __init__(self, path=None):
        path = path or (DATA_DIR / "stock_board_map_pit.csv")
        self.by_snap = {}
        self.dates = []
        self._cache = {}
        if not path.exists():
            return
        with path.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                snap = r["snapshot_date"]
                if snap not in self.by_snap:
                    self.by_snap[snap] = {}
                    self.dates.append(snap)
                self.by_snap[snap][r["series_id"]] = (r["top1_board"], r["top1_name"], float(r["top1_corr"] or 0))
        self.dates.sort()

    def snapshot_for_date(self, d: str):
        i = bisect_right(self.dates, d) - 1
        if i < 0:
            return None
        return self.dates[i]

    def for_date(self, d: str) -> dict:
        hit = self._cache.get(d)
        if hit is not None:
            return hit
        s = self.snapshot_for_date(d)
        m = self.by_snap.get(s, {}) if s else {}
        self._cache[d] = m
        return m


_PIT_MAP = None


def load_pit_board_map() -> PitBoardMap:
    global _PIT_MAP
    if _PIT_MAP is None:
        _PIT_MAP = PitBoardMap()
    return _PIT_MAP


def map_for_date(d: str, pit: PitBoardMap) -> dict:
    return pit.for_date(d)


_ADJ_SUSPECTS = None


def load_adjust_suspects() -> set:
    """复权排除清单：疑似除权/异常股票日集合 {(series_id, trade_date)}。"""
    global _ADJ_SUSPECTS
    if _ADJ_SUSPECTS is None:
        s = set()
        p = DATA_DIR / "adjust_suspects.csv"
        if p.exists():
            with p.open(encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    s.add((r["series_id"], r["trade_date"]))
        _ADJ_SUSPECTS = s
    return _ADJ_SUSPECTS


def load_calendar(conn, events: list[dict]) -> list[str]:
    """交易日历：行业板块日线日期 ∪ 涨停事件日期（2010-01-04 起）。"""
    dates = {e["date"] for e in events}
    for (dt,) in conn.execute("select distinct trade_date from scan_daily where series_id like 'BK%'"):
        d = norm_date(dt)
        if S2_START <= d <= S2_END:
            dates.add(d)
    return sorted(dates)


def ladder(evs: list[dict]) -> dict:
    """当日涨停梯队特征。"""
    n = len(evs)
    if n == 0:
        return dict(n=0, H=0, levels=0, hist={}, top=None, leaders=[], n_ge2=0, yizi=0, tzi=0)
    hist = Counter(e["streak"] for e in evs)
    H = max(hist)
    leaders = sorted(evs, key=lambda e: (-e["streak"], e["name"]))[:5]
    return dict(
        n=n, H=H, levels=len(hist), hist=dict(sorted(hist.items(), reverse=True)),
        top=leaders[0], leaders=leaders,
        n_ge2=sum(v for k, v in hist.items() if k >= 2),
        yizi=sum(1 for e in evs if e["yizi"]), tzi=sum(1 for e in evs if e["tzi"]),
    )


def climax_type(st: dict) -> str | None:
    """返回高潮类型；非高潮返回 None。"""
    n, H, levels = st["n"], st["H"], st["levels"]
    if n == 0:
        return None
    if (H >= DEEP_MIN_H and n >= DEEP_MIN_N and levels >= 2) or (
            H == SHALLOW_H and levels >= SHALLOW_MIN_LEVELS and n >= SHALLOW_MIN_N):
        return "金字塔型"
    if WIDE_MIN_H <= H <= WIDE_MAX_H and n >= WIDE_MIN_N and levels >= 2:
        return "宽底趋势型"
    return None


def peak_score(st: dict) -> float:
    return 2.0 * st["H"] + 0.4 * st["n"] + 0.5 * st["levels"]


def _finite(x):
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x)


def _pct(a, b):
    if a is None or b is None or b == 0:
        return None
    return round((a / b - 1.0) * 100.0, 2)


class PriceStore:
    """价格序列缓存：行业板块指数（真实指数）与个股收盘（等权成员指数用）。"""

    def __init__(self, conn):
        self.conn = conn
        self.board_close = {}
        self.stock_cache = {}

    def get_board_close(self, board_id: str) -> dict:
        if board_id not in self.board_close:
            rows = self.conn.execute(
                "select trade_date, close from scan_daily where series_id=? order by trade_date", (board_id,)).fetchall()
            self.board_close[board_id] = {norm_date(d): c for d, c in rows if c and c > 0}
        return self.board_close[board_id]

    def get_stock_closes(self, sids: list[str], d1: str, d2: str) -> dict:
        """返回 sid -> {date: close}，只查 [d1,d2] 窗口。"""
        if not sids:
            return {}
        out = {}
        # 分块避免 SQL 变量过多
        for i in range(0, len(sids), 400):
            chunk = sids[i:i + 400]
            q = "select series_id, trade_date, close from scan_daily where series_id in (%s) and trade_date between ? and ? order by series_id, trade_date" % ",".join("?" * len(chunk))
            for sid, dt, cl in self.conn.execute(q, (*chunk, d1, d2)):
                if cl and cl > 0:
                    out.setdefault(sid, {})[norm_date(dt)] = cl
        return out


def board_returns(store: PriceStore, board_id: str, cal: list[str], ci: dict, wave: dict) -> dict:
    """板块指数伴生涨跌：主升（启动日前收→高潮收）、回撤（高潮收→塌陷收）、衰退（塌陷收→段末收）。"""
    closes = store.get_board_close(board_id)
    s_i, c_i, k_i, e_i = ci[wave["start_date"]], ci[wave["climax_date"]], ci[wave["collapse_date"]], ci[wave["end_date"]]
    base_i = s_i - 1 if s_i > 0 else s_i

    def cl_at(i):
        j = i
        while j >= 0:
            c = closes.get(cal[j])
            if c:
                return c
            j -= 1
        return None

    def cl_fwd(i):
        j = i
        while j < len(cal):
            c = closes.get(cal[j])
            if c:
                return c
            j += 1
        return None

    base_c = cl_at(base_i)
    climax_c = cl_at(c_i)
    collapse_c = cl_fwd(k_i)
    end_c = cl_fwd(e_i)
    # 高潮后最大回撤（高潮收盘 → 段内最低收盘）
    lows = [closes.get(cal[j]) for j in range(c_i, min(e_i, len(cal) - 1) + 1)]
    lows = [x for x in lows if x]
    mdd = _pct(min(lows), climax_c) if lows else None
    return dict(
        basis="行业板块指数（真实指数收盘）",
        start_base_close=base_c, climax_close=climax_c, collapse_close=collapse_c, end_close=end_c,
        main_up_pct=_pct(climax_c, base_c),
        pullback_pct=_pct(collapse_c, climax_c),
        decline_pct=_pct(end_c, collapse_c) if collapse_c and end_c else None,
        max_drawdown_from_climax_pct=mdd,
    )


def equal_weight_returns(store: PriceStore, members: list[str], cal: list[str], ci: dict, wave: dict) -> dict:
    """簇成员等权指数伴生涨跌：日收益=当日可计算成员的等权平均，逐日复利。

    复权排除：成员在疑似除权/异常日的个股收益不计入（adjust_suspects.csv），并标记 adjust_flag。
    """
    suspects = load_adjust_suspects()
    s_i, c_i, k_i, e_i = ci[wave["start_date"]], ci[wave["climax_date"]], ci[wave["collapse_date"]], ci[wave["end_date"]]
    base_i = s_i - 1 if s_i > 0 else s_i
    d1, d2 = cal[base_i], cal[e_i]
    closes = store.get_stock_closes(members, d1, d2)
    # 计算每日等权收益
    idx = {base_i: 100.0}
    level = 100.0
    excluded = 0
    excluded_dates = []
    for j in range(base_i + 1, e_i + 1):
        d, pd = cal[j], cal[j - 1]
        rets = []
        for sid in members:
            m = closes.get(sid)
            if not m:
                continue
            c1, c0 = m.get(d), m.get(pd)
            if c1 and c0:
                if (sid, d) in suspects:
                    excluded += 1
                    if len(excluded_dates) < 10:
                        excluded_dates.append(dict(sid=sid, date=d))
                    continue
                rets.append(c1 / c0 - 1.0)
        if rets:
            level *= (1.0 + sum(rets) / len(rets))
        idx[j] = level
    vals = [idx[j] for j in range(c_i, min(e_i, len(cal) - 1) + 1) if j in idx]

    def val(i):
        # 若该日无收益（全部停牌），沿用前值
        j = i
        while j >= base_i:
            if j in idx:
                return idx[j]
            j -= 1
        return None

    climax_v, collapse_v, end_v, base_v = val(c_i), val(k_i), val(e_i), idx.get(base_i)
    mdd = _pct(min(vals), climax_v) if vals and climax_v else None
    return dict(
        basis="簇成员等权指数（成员收益等权平均，逐日复利；仅作伴生记录；疑似除权/异常股票日已剔除并标灰）",
        members_with_price=len(closes), start_base_close=round(base_v, 2) if base_v else None,
        climax_close=round(climax_v, 2) if climax_v else None,
        collapse_close=round(collapse_v, 2) if collapse_v else None,
        end_close=round(end_v, 2) if end_v else None,
        main_up_pct=_pct(climax_v, base_v),
        pullback_pct=_pct(collapse_v, climax_v),
        decline_pct=_pct(end_v, collapse_v) if collapse_v and end_v else None,
        max_drawdown_from_climax_pct=mdd,
        adjust_flag=bool(excluded),
        excluded_exrights_stock_days=excluded,
        excluded_examples=excluded_dates,
    )


def _daily_stats(evs: list[dict]) -> dict:
    return ladder(evs)


def segment_group(daily: dict[str, list[dict]], cal: list[str], ci: dict,
                  price_fn=None) -> list[dict]:
    """对单个「组」（A: 行业板块；B: 共现簇成员集合）做波段分段。

    daily: date -> 当日该组成员的涨停事件列表（仅含有涨停的日期）
    price_fn(wave_dict) -> 伴生价格字段 dict
    返回 wave 列表（不含 wave_id/大类/样本类型等外层字段）。
    """
    if not daily:
        return []
    stat = {d: _daily_stats(evs) for d, evs in daily.items()}
    # 活跃日（n>=2 或 H>=2）
    active = sorted(d for d, st in stat.items() if st["n"] >= 2 or st["H"] >= 2)
    if not active:
        return []
    # 切分活跃段
    runs = []
    cur = [active[0]]
    for d in active[1:]:
        gap = ci[d] - ci[cur[-1]] - 1
        if gap <= GAP_TOL:
            cur.append(d)
        else:
            runs.append(cur)
            cur = [d]
    runs.append(cur)

    waves = []
    last_idx = len(cal) - 1
    for run in runs:
        cands = []
        for d in run:
            st = stat[d]
            ct = climax_type(st)
            if ct:
                cands.append((d, ct, peak_score(st)))
        if not cands:
            continue
        # 取 score 最高者为主高潮；并列取较早
        cands.sort(key=lambda x: (-x[2], ci[x[0]]))
        c = cands[0][0]
        c_i = ci[c]
        start = run[0]
        # 若峰值日即段首日，尝试用前一交易日的「成形日」(n>=1) 作为起点
        if start == c and c_i > 0:
            prev_d = cal[c_i - 1]
            if stat.get(prev_d, {}).get("n", 0) >= 1:
                start = prev_d
        if start == c:
            # 没有成形期（单日脉冲）→ 不构成波段
            continue
        s_i = ci[start]
        run_end = run[-1]
        e_run = ci[run_end]
        # 找塌陷确认日（可越过段末，最多看 10 个交易日；空仓日 n=0 会自然触发）
        collapse = None
        limit_j = min(last_idx, max(e_run + 5, c_i + 10))
        for j in range(c_i + 1, limit_j + 1):
            st_t = stat.get(cal[j])
            n_t = st_t["n"] if st_t else 0
            H_t = st_t["H"] if st_t else 0
            if H_t < stat[c]["H"] or n_t <= 0.5 * stat[c]["n"]:
                collapse = cal[j]
                break
        if collapse is None:
            # 数据末端未确认塌陷
            wave = dict(
                start_date=start, climax_date=c, collapse_date=None, end_date=run_end,
                climax_type=climax_type(stat[c]),
                max_streak=stat[c]["H"], wave_max_streak=max(stat[d]["H"] for d in run),
                climax_n=stat[c]["n"], climax_levels=stat[c]["levels"],
                climax_hist=stat[c]["hist"],
                climax_leaders=[dict(sid=e["sid"], name=e["name"], streak=e["streak"], board=e["board"], limit_pct=e["limit_pct"]) for e in stat[c]["leaders"]],
                formation_days=ci[c] - s_i + 1, active_days=len(run),
                status="高潮后待确认（数据末端）", complete=False,
                phases=None, collapse_reason="数据末端前未确认塌陷", leader_broken=None,
                ladder_trace=[
                    dict(date=d, n=stat[d]["n"], H=stat[d]["H"], levels=stat[d]["levels"],
                         hist=stat[d]["hist"],
                         leaders=[dict(sid=e["sid"], name=e["name"], streak=e["streak"]) for e in stat[d]["leaders"][:3]])
                    for d in run
                ],
                climax_score=round(peak_score(stat[c]), 2),
            )
            waves.append(wave)
            continue
        k_i = ci[collapse]
        end = cal[max(e_run, k_i)]
        e_i = ci[end]
        # 塌陷确认依据
        st_k = stat.get(collapse)
        reasons = []
        if st_k is None or st_k["n"] == 0:
            reasons.append("组内涨停归零（n=0）")
        else:
            if st_k["H"] < stat[c]["H"]:
                reasons.append(f"最高板由 {stat[c]['H']} 降至 {st_k['H']}")
            if st_k["n"] <= 0.5 * stat[c]["n"]:
                reasons.append(f"涨停家数由 {stat[c]['n']} 缩至 {st_k['n']}（<=50%）")
        # 龙头是否断板
        c_leaders = {e["sid"] for e in stat[c]["leaders"] if e["streak"] == stat[c]["H"]}
        k_sids = {e["sid"] for e in daily.get(collapse, [])}
        leader_broken = len(c_leaders & k_sids) == 0
        if leader_broken:
            reasons.append("高潮日最高板龙头次日断板")
        complete = k_i < e_run or (k_i == e_run and False)
        # 完整走完：衰退段至少 1 个交易日 → k_i < e_run
        complete = k_i < e_run
        phases = dict(
            main=dict(start=start, end=c, trading_days=ci[c] - s_i + 1),
            pullback=dict(start=cal[c_i + 1], end=collapse, trading_days=k_i - c_i),
            decline=dict(start=cal[k_i + 1], end=end, trading_days=e_i - k_i) if k_i < e_i else None,
        )
        wave = dict(
            start_date=start, climax_date=c, collapse_date=collapse, end_date=end,
            climax_type=climax_type(stat[c]),
            max_streak=stat[c]["H"], wave_max_streak=max(stat[d]["H"] for d in run),
            climax_n=stat[c]["n"], climax_levels=stat[c]["levels"],
            climax_hist=stat[c]["hist"],
            climax_leaders=[dict(sid=e["sid"], name=e["name"], streak=e["streak"], board=e["board"], limit_pct=e["limit_pct"]) for e in stat[c]["leaders"]],
            formation_days=ci[c] - s_i + 1, active_days=len(run),
            status="完整走完" if complete else "已塌陷·衰退未展开",
            complete=complete,
            phases=phases,
            collapse_reason="；".join(reasons),
            leader_broken=leader_broken,
            # 证据：段内起/中/末梯队
            ladder_trace=[
                dict(date=d, n=stat[d]["n"], H=stat[d]["H"], levels=stat[d]["levels"],
                     hist=stat[d]["hist"],
                     leaders=[dict(sid=e["sid"], name=e["name"], streak=e["streak"]) for e in stat[d]["leaders"][:3]])
                for d in run
            ],
            climax_score=round(peak_score(stat[c]), 2),
        )
        if price_fn is not None:
            wave["price"] = price_fn(wave)
        waves.append(wave)
    return waves


def wave_summary(waves: list[dict]) -> dict:
    """统计摘要（不排序、不打分，仅分布）。"""
    n = len(waves)
    if n == 0:
        return dict(total=0)
    def med(xs):
        xs = sorted(x for x in xs if _finite(x))
        if not xs:
            return None
        m = len(xs) // 2
        return xs[m] if len(xs) % 2 else round((xs[m - 1] + xs[m]) / 2, 2)

    def dist(key):
        vals = [w.get(key) for w in waves if _finite(w.get(key))]
        return dict(median=med(vals), p25=None, p75=None, min=min(vals) if vals else None, max=max(vals) if vals else None)

    def phases_price(key):
        vals = []
        for w in waves:
            p = w.get("price") or {}
            if _finite(p.get(key)):
                vals.append(p[key])
        return dict(median=med(vals), min=min(vals) if vals else None, max=max(vals) if vals else None, n=len(vals))

    types = Counter(w["climax_type"] for w in waves)
    status = Counter(w["status"] for w in waves)
    complete = sum(1 for w in waves if w["complete"])
    spans = []
    dur = []
    for w in waves:
        try:
            from datetime import date
            a = date.fromisoformat(w["start_date"]); b = date.fromisoformat(w["end_date"])
            spans.append((b - a).days)
        except Exception:
            pass
        if w.get("phases"):
            m = w["phases"]["main"]; p = w["phases"]["pullback"]; d = w["phases"]["decline"]
            dur.append(m["trading_days"] + p["trading_days"] + (d["trading_days"] if d else 0))
    # 按年分布
    by_year = Counter(w["climax_date"][:4] for w in waves)
    by_type_year = defaultdict(Counter)
    for w in waves:
        by_type_year[w["climax_date"][:4]][w["climax_type"]] += 1
    return dict(
        total=n, complete=complete, complete_ratio=round(complete / n, 3),
        by_type=dict(types), by_status=dict(status),
        by_year=dict(sorted(by_year.items())),
        by_year_type={y: dict(c) for y, c in sorted(by_type_year.items())},
        max_streak=dist("max_streak"), climax_n=dist("climax_n"), climax_levels=dist("climax_levels"),
        formation_days=dist("formation_days"), active_days=dist("active_days"),
        calendar_span_days=dict(median=med(spans), min=min(spans) if spans else None, max=max(spans) if spans else None),
        trading_days=dict(median=med(dur), min=min(dur) if dur else None, max=max(dur) if dur else None),
        price_main_up=phases_price("main_up_pct"),
        price_pullback=phases_price("pullback_pct"),
        price_decline=phases_price("decline_pct"),
        price_mdd=phases_price("max_drawdown_from_climax_pct"),
    )
