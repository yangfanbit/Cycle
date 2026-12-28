# -*- coding: utf-8 -*-
# [ARCHIVED 2026-12-28] 迁自 THREEC-LAB/scripts，仅作 provenance 归档。
# 运行需 history_scan.db（1.7 GB，gitignored）及 THREEC-LAB/data；主项目 CI 不复算本产物。
"""收尾（三）重画：月份 × 主题「甘特式」历史分布 + 春节 T±20 交易日轴。

只重画、不重算已有波段：
  输入（只读）：output/month_theme.json（676 波、22 主题、归属依据 attribution）、
                output/board_theme_map.csv / data/board_theme_map.csv、data/s3_merged_theme_episodes.json、
                history_scan.db（只读：交易日历、行业板块指数收盘，用于春节锚点 T0 推导与 A 口径有效走出重判）。
  产出：
    data/spring_festival_anchors.json     17 个 T0（春节后首个交易日）及推导方式（可复核）
    output/month_theme_gantt.json          甘特式页面数据（lazy 渲染，HTML 内嵌；体积控制在 ~0.4MB）

口径：
  - 横条 = A 参考口径行业板块波（676 波；主题=人工归并 board_theme_map.csv），start_date → end_date 跨月连续绘制；
    start→climax 实心（主升）、climax→end 浅色（高潮后）、climax 打标记。
  - 公历轴：行为年份 2010–2026；每行月列宽按该年该月实际交易日数成比例（2 月自然变窄）；总览用 2010–2025 平均月交易日数。
  - 春节轴：T0=春节后首个交易日；由库内交易日历每年 1–2 月内相邻交易日最大自然日间隔（最长连续休市）推导；
    横轴 −20…+20 交易日、0 居中；只有与窗口有交集的波段才画。
  - 时长分档（主升持续交易日 = climax_idx - start_idx + 1）：全部 / 主升 ≥5 日 / 主升 >15 日 / 仅有效走出（C1∧C2∧C3，A 口径重判）。
  - 覆盖分摊（副视图）：一波覆盖 k 个月，每覆盖月记 1/k，单位「波段-月」，格子同时标 k 年 · n 波。
  - 页顶固定：历史分布，不是概率，不是规律；板块/主题归属为 PIT 收益相关性近似 + 人工归并。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab_common import DATA_DIR, OUT_DIR, open_history_ro  # noqa: E402
from s2_core import PriceStore, load_calendar, load_universe  # noqa: E402

YEARS = list(range(2010, 2027))
WINDOW = 20  # T-20 .. T+20
DROP_TOL_PCT = -8.0   # C2: 高潮后 20 交易日最大回撤 >= 8%
NH_TOL_PCT = 0.0      # C3: 回撤低点后 20 交易日不创新高


def _d(s: str) -> date:
    return date(int(s[:4]), int(s[5:7]), int(s[8:10]))


def _m_end_leap(y: int) -> str:
    leap = (y % 4 == 0 and y % 100 != 0) or (y % 400 == 0)
    return f"{y}-02-29" if leap else f"{y}-02-28"


def derive_anchors(cal: list[str]):
    """用库内交易日历推导每年春节 T0：
    每年 1 月 1 日 ~ 2 月末内相邻交易日自然日间隔最大的一对（= 最长连续休市），
    后一交易日即 T0（春节后首个交易日）；并列取较早的一对。判不出则记入 missing，不猜。
    """
    ci = {d: i for i, d in enumerate(cal)}
    rows, missing = [], []
    for y in YEARS:
        ds = [d for d in cal if d.startswith(str(y)) and d <= _m_end_leap(y)]
        if len(ds) < 2:
            missing.append(dict(year=y, reason="该年 1–2 月交易日不足 2 个，无法比较休市间隔"))
            continue
        gaps = [((_d(b) - _d(a)).days, a, b) for a, b in zip(ds, ds[1:])]
        gaps.sort(key=lambda x: (-x[0], x[1]))
        gap_days, prev_d, t0 = gaps[0]
        second_gap = gaps[1][0] if len(gaps) > 1 else None
        # 可自证的合理性：春节休市窗口（含周末）应 >= 7 自然日，且明显大于次大间隔（通常 3 天 = 周末）
        if gap_days < 7 or (second_gap is not None and gap_days <= second_gap):
            missing.append(dict(year=y, reason=f"最长休市间隔 {gap_days} 天，不足以与普通周末区分（次大 {second_gap} 天）",
                                gap_days=gap_days, second_gap_days=second_gap, prev_trade_date=prev_d, next_trade_date=t0))
            continue
        idx = ci.get(t0)
        if idx is None:
            missing.append(dict(year=y, reason="T0 不在交易日历索引中", t0=t0))
            continue
        if idx - WINDOW < 0 or idx + WINDOW >= len(cal):
            missing.append(dict(year=y, reason="T0 前后 ±20 交易日超出交易日历范围", t0=t0, t0_index=idx))
            continue
        rows.append(dict(
            year=y, t0=t0, prev_trade_date=prev_d,
            gap_calendar_days=gap_days, second_gap_days=second_gap,
            closure_start_date=(_d(prev_d) + timedelta(days=1)).isoformat(),
            closure_end_date=(_d(t0) - timedelta(days=1)).isoformat(),
            t0_index_in_calendar=idx,
            window_start_date=cal[idx - WINDOW], window_end_date=cal[idx + WINDOW],
            window_trading_days=2 * WINDOW + 1,
            trading_days_in_jan_feb=len(ds),
        ))
    return rows, missing


def eval_a_effective(waves: dict, conn, cal: list[str], ci: dict[str, int]):
    """A 参考口径按 C1∧C2∧C3 逐波重判（与 s2_effective 同判据；板块指数收盘；只读）。
    C1: 主升持续交易日 climax_idx-start_idx+1 > 15 且 主升涨幅 > 10%
    C2: 高潮后 20 交易日最大回撤 >= 8%（dd20 <= -8）
    C3: C2 窗口最低点 trough 后 20 交易日最大收盘 <= 高潮收盘（不创新高，容忍 0%）
    可评估 = climax_idx + 20 + 20 <= 最后交易日；末端截断不计入分母。
    """
    store = PriceStore(conn)
    last = len(cal) - 1
    n_eval = n_cens = n_c1 = n_c1c2 = n_c1c3 = n_c2c3 = n_eff = 0
    flags = {}
    for wid, w in sorted(waves.items()):
        s_i, c_i = ci[w["start_date"]], ci[w["climax_date"]]
        closes = store.get_board_close(w["group_id"])
        base_i = s_i - 1 if s_i > 0 else s_i

        def cl_at(i: int):
            j = i
            while j >= 0:
                c = closes.get(cal[j])
                if c:
                    return c
                j -= 1
            return None

        base_c, clim_c = cl_at(base_i), cl_at(c_i)
        main_days = c_i - s_i + 1
        main_gain = (w["main_up_pct"] if w.get("main_up_pct") is not None
                     else ((clim_c / base_c - 1.0) * 100.0 if (base_c and clim_c) else None))
        c1 = bool(main_days > 15 and main_gain is not None and main_gain > 10.0)
        evaluable = c_i + 2 * WINDOW <= last and bool(clim_c)
        c2 = c3 = False
        dd20_pct = None
        post_nh_pct = None
        trough_date = None
        if evaluable:
            vals = []
            for k in range(1, WINDOW + 1):
                v = cl_at(c_i + k)
                if v:
                    vals.append((v, k))
            if vals:
                mn, tk = min(vals, key=lambda x: x[0])
                dd20_pct = (mn / clim_c - 1.0) * 100.0
                c2 = dd20_pct <= DROP_TOL_PCT
                trough_date = cal[c_i + tk]
                seg = [cl_at(c_i + tk + k) for k in range(1, WINDOW + 1)]
                seg = [v for v in seg if v]
                if seg:
                    post_nh_pct = (max(seg) / clim_c - 1.0) * 100.0
                    c3 = post_nh_pct <= NH_TOL_PCT
        eff = bool(evaluable and c1 and c2 and c3)
        if evaluable:
            n_eval += 1
            if c1:
                n_c1 += 1
            if c1 and c2:
                n_c1c2 += 1
            if c1 and c3:
                n_c1c3 += 1
            if c2 and c3:
                n_c2c3 += 1
            if eff:
                n_eff += 1
        else:
            n_cens += 1
        flags[wid] = dict(c1=c1, c2=c2, c3=c3, eff=eff, evaluable=evaluable,
                          main_days=main_days, main_gain_pct=round(main_gain, 2) if main_gain is not None else None,
                          dd20_pct=round(dd20_pct, 2) if dd20_pct is not None else None,
                          post_nh_pct=round(post_nh_pct, 2) if post_nh_pct is not None else None,
                          trough_date=trough_date)
    summary = dict(evaluable=n_eval, censored=n_cens, c1=n_c1, c1_c2=n_c1c2, c1_c3=n_c1c3,
                   c2_c3=n_c2c3, effective=n_eff,
                   drop_tol_pct=DROP_TOL_PCT, nh_tol_pct=NH_TOL_PCT,
                   note="A 参考口径逐波按 C1∧C2∧C3 重判（板块指数收盘）；可评估=高潮后 40 交易日仍在数据内；末端截断不计入分母")
    return flags, summary


def main():
    t0 = time.time()
    mt = json.loads((OUT_DIR / "month_theme.json").read_text(encoding="utf-8"))
    old_waves = mt["waves"]
    themes_old = mt["themes"]
    assert len(old_waves) == 676 and len(themes_old) == 22 and len(mt["boards"]) == 218
    assert mt["counts"]["episodes"] == 336

    conn = open_history_ro()
    events = load_universe()
    cal = load_calendar(conn, events)
    ci = {d: i for i, d in enumerate(cal)}
    print(f"calendar days={len(cal)} {cal[0]}~{cal[-1]} elapsed={time.time()-t0:.1f}s", flush=True)

    # ---------- 1) 春节锚点 T0 ----------
    anchor_rows, missing = derive_anchors(cal)
    anchors_doc = dict(
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        source=("history_scan.db 只读交易日历：scan_daily 中 series_id like 'BK%' 的 trade_date ∪ 涨停事件日期，"
                f"区间 {cal[0]} ~ {cal[-1]}，共 {len(cal)} 个交易日"),
        method=("对每年 y（2010–2026）：取当年 1 月 1 日至 2 月末（2/28 或闰年 2/29）内全部交易日并按日期排序；"
                "计算相邻交易日的自然日间隔 gap_days = 后一交易日 − 前一交易日；取 gap_days 最大的一对（并列取较早者），"
                "该对之间即当年 1–2 月最长连续休市；T0 = 后一交易日（春节后首个交易日）。"
                "合理性校验：gap_days >= 7 自然日且严格大于次大间隔（普通周末为 3 天）；不满足则记入 missing，不猜。"),
        verification=dict(
            gap_calendar_days_min=min([r["gap_calendar_days"] for r in anchor_rows]) if anchor_rows else None,
            gap_calendar_days_max=max([r["gap_calendar_days"] for r in anchor_rows]) if anchor_rows else None,
            second_gap_days_max=max([r["second_gap_days"] for r in anchor_rows if r["second_gap_days"] is not None]) if anchor_rows else None,
            all_gap_strictly_gt_second=all(r["second_gap_days"] is None or r["gap_calendar_days"] > r["second_gap_days"] for r in anchor_rows),
            window_trading_days=2 * WINDOW + 1,
        ),
        years=anchor_rows,
        missing=missing,
        counts=dict(years=len(YEARS), derived=len(anchor_rows), missing=len(missing)),
    )
    (DATA_DIR / "spring_festival_anchors.json").write_text(
        json.dumps(anchors_doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"spring anchors derived={len(anchor_rows)} missing={len(missing)} elapsed={time.time()-t0:.1f}s", flush=True)

    # ---------- 2) A 口径有效走出 C1∧C2∧C3 ----------
    eff_flags, eff_summary = eval_a_effective(old_waves, conn, cal, ci)
    print("A effective:", json.dumps(eff_summary, ensure_ascii=False), f"elapsed={time.time()-t0:.1f}s", flush=True)

    # ---------- 3) 各年各月实际交易日数 ----------
    year_td = {str(y): [0] * 12 for y in YEARS}
    for d in cal:
        y, m = d[:4], int(d[5:7])
        if y in year_td:
            year_td[y][m - 1] += 1
    full_years = [str(y) for y in range(2010, 2026)]  # 2026 数据截至 12-11，不参与总览平均列宽
    month_avg_td = [round(sum(year_td[y][m] for y in full_years) / len(full_years), 2) for m in range(12)]
    print("year_td 2026:", year_td["2026"], "avg:", month_avg_td)

    # ---------- 4) 春节窗口交集（每波：年份、起止/高潮相对 T0 交易日偏移） ----------
    anchor_by_year = {r["year"]: r for r in anchor_rows}
    waves_out = {}
    spring_cov = {}
    for wid, w in sorted(old_waves.items()):
        s_i, c_i, e_i = ci[w["start_date"]], ci[w["climax_date"]], ci[w["end_date"]]
        sp = []
        for r in anchor_rows:
            lo, hi = r["t0_index_in_calendar"] - WINDOW, r["t0_index_in_calendar"] + WINDOW
            if s_i <= hi and e_i >= lo:
                sp.append([r["year"], s_i - r["t0_index_in_calendar"],
                           c_i - r["t0_index_in_calendar"], e_i - r["t0_index_in_calendar"]])
        if sp:
            spring_cov[wid] = sp
        fl = eff_flags[wid]
        a = w["attribution"]
        waves_out[wid] = dict(
            id=wid, theme=w["theme"], board=w["board"],
            start=w["start_date"], climax=w["climax_date"], end=w["end_date"],
            max_streak=w["max_streak"], climax_n=w.get("climax_n"), main_up_pct=w["main_up_pct"],
            main_days=fl["main_days"], c1=fl["c1"], c2=fl["c2"], c3=fl["c3"],
            eff=fl["eff"], evaluable=fl["evaluable"],
            spring=sp,
            attr=dict(
                snapshots=[[s["snapshot_date"], s["events"], s["corr_mean"]] for s in a["snapshots"]],
                corr_mean=a["corr_mean"], corr_min=a["corr_min"], corr_max=a["corr_max"],
                event_count=a["event_count"], member_count=a["member_count"],
                members=[[m["name"], m["sid"], m["snapshot_date"], m["top1_corr"], m["n_events"]] for m in a["members"]],
            ),
        )

    # ---------- 5) 分档统计 ----------
    bucket_defs = [("all", "全部"), ("ge5", "主升 ≥5 日"), ("gt15", "主升 >15 日"), ("eff", "仅有效走出（C1∧C2∧C3）")]
    def match(wid, key):
        w = waves_out[wid]
        if key == "all":
            return True
        if key == "ge5":
            return w["main_days"] >= 5
        if key == "gt15":
            return w["main_days"] > 15
        if key == "eff":
            return bool(w["eff"])
        return False

    buckets = []
    for key, label in bucket_defs:
        ids = [wid for wid in waves_out if match(wid, key)]
        buckets.append(dict(key=key, label=label, n=len(ids)))
    bucket_counts = {b["key"]: b["n"] for b in buckets}
    print("buckets:", bucket_counts)

    # 春节覆盖：按年、按分档
    spring_by_year = {str(r["year"]): 0 for r in anchor_rows}
    for wid, sp in spring_cov.items():
        for yi, _, _, _ in sp:
            spring_by_year[str(yi)] += 1
    spring_by_bucket = {}
    for key, _ in bucket_defs:
        spring_by_bucket[key] = sum(1 for wid in spring_cov if match(wid, key))
    spring_covered = len(spring_cov)
    spring_summary = dict(
        windows=len(anchor_rows), window_days=2 * WINDOW + 1, window_range=[-WINDOW, WINDOW],
        covered_waves=spring_covered, uncovered_waves=676 - spring_covered,
        coverage_share=round(spring_covered / 676, 4),
        by_year=spring_by_year, by_bucket=spring_by_bucket,
        note=("只有与 17 个年度春节窗口（T±20 交易日）有交集的波段才画；"
              f"全样本覆盖 {spring_covered}/676，窗口外 {676 - spring_covered} 波看不到；各分档覆盖数见 by_bucket"),
    )
    greg_summary = dict(
        covered_waves=676, uncovered_waves=0, by_bucket=dict(bucket_counts),
        years=len(YEARS), month_note="每行（年）月列宽按该年该月实际交易日数成比例；总览用 2010–2025 平均月交易日数",
    )

    # ---------- 6) 覆盖分摊核对 + 主题集中度统计 ----------
    cover_total = 0.0
    for wid in waves_out:
        w = waves_out[wid]
        sy, sm = int(w["start"][:4]), int(w["start"][5:7])
        ey, em = int(w["end"][:4]), int(w["end"][5:7])
        k = (ey - sy) * 12 + (em - sm) + 1
        cover_total += k * (1.0 / k)
    assert abs(cover_total - 676.0) < 1e-9

    # 主题统计：公历月份覆盖集中度（按覆盖月计，每波在覆盖月记 1） vs 春节窗口逐交易日槽覆盖集中度
    theme_stats = {}
    by_theme = defaultdict(list)
    for wid, w in waves_out.items():
        by_theme[w["theme"]].append(wid)
    for th, ids in by_theme.items():
        mcnt = Counter()
        for wid in ids:
            w = waves_out[wid]
            sy, sm = int(w["start"][:4]), int(w["start"][5:7])
            ey, em = int(w["end"][:4]), int(w["end"][5:7])
            y, m = sy, sm
            while (y, m) <= (ey, em):
                mcnt[m] += 1
                m += 1
                if m > 12:
                    m = 1
                    y += 1
        peak_m, peak_mn = (max(mcnt.items(), key=lambda kv: (kv[1], -kv[0])) if mcnt else (None, 0))
        scnt = Counter()
        for wid in ids:
            for yi, os_, oc_, oe_ in waves_out[wid]["spring"]:
                for off in range(max(-WINDOW, os_), min(WINDOW, oe_) + 1):
                    scnt[off] += 1
        peak_o, peak_on = (max(scnt.items(), key=lambda kv: (kv[1], -kv[0])) if scnt else (None, 0))
        theme_stats[th] = dict(
            waves=len(ids),
            spring_covered=sum(1 for wid in ids if wid in spring_cov),
            greg_peak_month=f"{peak_m:02d}" if peak_m else None, greg_peak_n=peak_mn,
            greg_peak_share=round(peak_mn / len(ids), 4) if ids else None,
            spring_peak_offset=peak_o, spring_peak_n=peak_on,
            spring_peak_share=round(peak_on / len(ids), 4) if ids else None,
        )

    themes_out = [dict(name=t["name"], order=t["order"], episodes_total=t["episodes_total"],
                       waves_total=t["waves_total"], board_count=t["board_count"]) for t in themes_old]

    TOP_FIX = "历史分布，不是概率，不是规律；板块/主题归属为 PIT 收益相关性近似 + 人工归并。"
    labels = dict(
        top=TOP_FIX,
        detail="事后描述（全样本历史统计，非 PIT 信号，不做前瞻外推）",
        unit="横条=A 参考口径行业板块波（676 波）；主题=人工归并（board_theme_map.csv，非官方分类）；"
             "主题波段=同主题相邻 A 波合并（336 段，本页按 A 波绘制横条）",
    )
    config = dict(
        scope=mt["scope"],
        bar_encoding=("一根横条 = 一波（A 参考口径行业板块波），从 start_date 画到 end_date，跨月连续绘制不切断；"
                      "start→climax 实心=主升，climax→end 浅色=高潮后，climax 处打标记◆。跨年波在相邻两年的行内各画其所属段。"),
        greg_note=("公历月轴：行为年份（2010–2026），列为 1–12 月；每行（年）的月列宽按该年该月实际交易日数成比例"
                   "（2 月自然变窄，避免把 2 月的样本稀少误读成情绪弱）；总览行用 2010–2025 各月平均交易日数作为列宽"
                   "（2026 年数据截至 12-11，不参与平均）。"),
        spring_note=("春节 T±20 交易日轴：T0=春节后首个交易日；由库内交易日历每年 1–2 月内最长连续休市推导"
                     "（data/spring_festival_anchors.json，17 年逐年 T0 与推导方式）；横轴 −20…+20 交易日、0 居中；"
                     "只有与窗口有交集的波段才画（超出窗口部分裁到窗口边界）；窗口外的波段看不到。"),
        bucket_note=("时长分档按主升持续交易日（climax_idx - start_idx + 1）：主升 ≥5 日 / 主升 >15 日；"
                     "仅有效走出 = C1∧C2∧C3（主升 >15 交易日且主升涨幅 >10%；高潮后 20 交易日最大回撤 ≥8%；"
                     "回撤低点后 20 交易日不创新高）；全部为事后描述。"),
        effective_note=("既有「有效走出 75 波」是 B 滚动共现簇主表口径（1337 波中可评估 1322、有效 75），"
                        "簇没有主题身份、无法上主题甘特；本页 A 参考口径按同一 C1∧C2∧C3 判据逐波重判："
                        f"可评估 {eff_summary['evaluable']} 波（剔除数据末端截断 {eff_summary['censored']} 波），"
                        f"C1 通过 {eff_summary['c1']} 波，C1∧C2∧C3 有效 {eff_summary['effective']} 波。"),
        cover_note=("覆盖分摊（副视图）：一波若覆盖 k 个月（start 所在月到 end 所在月，含首尾），则每个覆盖月各记 1/k，"
                    "单位「波段-月」；格子同时标 k 年（覆盖该月的不同年份数）· n 波（覆盖该月的波段数）；"
                    "全样本合计 676 波段-月；点击月份列头可按该列排序。"),
        attribution=("每波归属依据：成员涨停事件按事件日所取 PIT 季度快照（<= 当日的最近快照）的收益相关性 top1 归入行业板块"
                     "（近似，非官方历史成分）；点击横条或格子可看快照日期、事件数、相关度均值/范围与代表个股。"),
    )

    summary = dict(
        waves_total=676, themes=22, boards=218, episodes=336,
        buckets=bucket_counts,
        effective=eff_summary,
        gregorian=greg_summary,
        spring=spring_summary,
        coverage=dict(unit="波段-月", total_all=676.0, formula="每波覆盖 k 个月，每月记 1/k"),
        theme_stats=theme_stats,
    )
    out = dict(
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        scope=mt["scope"],
        labels=labels, config=config,
        counts=dict(waves=676, episodes=336, boards=218, themes=22,
                    effective=eff_summary["effective"], effective_evaluable=eff_summary["evaluable"],
                    dur_ge5=bucket_counts["ge5"], dur_gt15=bucket_counts["gt15"],
                    spring_covered=spring_covered),
        years=[str(y) for y in YEARS],
        year_td=year_td, month_avg_td=month_avg_td,
        themes=themes_out,
        buckets=buckets,
        anchors=dict(method=anchors_doc["method"], verification=anchors_doc["verification"],
                     years=[dict(year=r["year"], t0=r["t0"], prev_trade_date=r["prev_trade_date"],
                                 gap_calendar_days=r["gap_calendar_days"], second_gap_days=r["second_gap_days"],
                                 closure_start_date=r["closure_start_date"], closure_end_date=r["closure_end_date"],
                                 window_start_date=r["window_start_date"], window_end_date=r["window_end_date"])
                            for r in anchor_rows],
                     missing=missing),
        waves=waves_out,
        summary=summary,
    )
    core = dict(counts=out["counts"], years=out["years"], year_td=out["year_td"], month_avg_td=out["month_avg_td"],
                themes=out["themes"], buckets=out["buckets"], anchors=out["anchors"], waves=out["waves"],
                summary=out["summary"])
    out["digest"] = hashlib.sha1(
        json.dumps(core, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")).hexdigest()

    p = OUT_DIR / "month_theme_gantt.json"
    p.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    conn.close()
    print(f"wrote {p} bytes={p.stat().st_size} elapsed={time.time()-t0:.1f}s")
    print("spring summary:", json.dumps({k: spring_summary[k] for k in ("covered_waves", "uncovered_waves", "coverage_share", "by_bucket")}, ensure_ascii=False))
    print("greg summary:", json.dumps(greg_summary["by_bucket"], ensure_ascii=False))
    print("digest:", out["digest"])


if __name__ == "__main__":
    main()
