# -*- coding: utf-8 -*-
# [ARCHIVED 2026-12-28] 迁自 THREEC-LAB/scripts，仅作 provenance 归档。
# 运行需 history_scan.db（1.7 GB，gitignored）及 THREEC-LAB/data；主项目 CI 不复算本产物。
"""收尾（二）：月份 × 主题历史分布图数据（A 参考口径）。

数据口径（硬要求）：
  - 只用 A 参考口径（PIT 滚动收益相关性映射的 676 条行业板块波；合并为 336 段主题波段；218 个行业板块、22 个主题）；
    不用 B 滚动共现簇主表（簇没有主题身份）。
  - 月份归档两套：start=按启动月（start_date 年月），climax=按高潮月（climax_date 年月）。
  - 主题视图：单位 = 主题波段（data/s3_merged_theme_episodes.json，336 段）；格内 years=该格内波段出现过的不同年份、
    n=波段数。
  - 行业板块明细视图：单位 = A 路径板块波（data/waves_A.json，676 波）；同样按 start_date/climax_date 的年月归档。
  - 归属依据：对每个 A 波，复算其成员涨停事件在事件日所取 PIT 季度快照（<= 事件日的最近快照）的 top1 板块与相关度
    （与 s2_path_a.py 同一套映射，事件日仅用截至快照日数据；非官方历史成分）。
  - 历史分布，不是概率，也不是规律；事后描述。

产出：output/month_theme.json
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab_common import DATA_DIR, OUT_DIR, norm_date, open_history_ro  # noqa: E402
from s2_core import load_universe, load_pit_board_map  # noqa: E402

MONTHS = [f"{m:02d}" for m in range(1, 13)]
MONTH_NAMES = [f"{m}月" for m in range(1, 13)]


def build_cells(records, basis, kind):
    """按 (row, month) 聚合。kind: 'episode'（主题波段）或 'wave'（A 板块波）。"""
    acc = defaultdict(lambda: defaultdict(list))
    for r in records:
        if kind == "episode":
            row = r["theme"]
            mo = r[f"{basis}_month"]
            yr = r[f"{basis}_year"]
            rid = r["episode_id"]
        else:
            row = r["category"]
            mo = r[f"{basis}_date"][5:7]
            yr = r[f"{basis}_date"][:4]
            rid = r["wave_id"]
        acc[row][mo].append((yr, rid))
    cells = {}
    id_key = "episodes" if kind == "episode" else "waves"
    for row, mm in sorted(acc.items()):
        cells[row] = {}
        for mo in sorted(mm):
            items = mm[mo]
            years = sorted({y for y, _ in items})
            cells[row][mo] = {
                "years": years, "year_count": len(years), "n": len(items),
                id_key: sorted(i for _, i in items),
            }
    return cells


def summarize(cells, total_rows):
    nonempty = rare = single = multi = rare_single = rare_multi = single_gt2 = multi_colored = 0
    combos = []
    for row, mm in cells.items():
        for mo, c in mm.items():
            nonempty += 1
            yc, n = c["year_count"], c["n"]
            if n <= 2:
                rare += 1
            if yc <= 1:
                single += 1
                if n <= 2:
                    rare_single += 1
                else:
                    single_gt2 += 1
            else:
                multi += 1
                if n <= 2:
                    rare_multi += 1
                else:
                    multi_colored += 1
            combos.append(dict(row=row, month=mo, n=n, year_count=yc, years=c["years"]))
    combos.sort(key=lambda x: (-x["n"], -x["year_count"], x["row"], x["month"]))
    total = total_rows * 12
    return dict(
        cells_total=total, cells_nonempty=nonempty, cells_rare=rare,
        rare_share_nonempty=round(rare / nonempty, 4) if nonempty else None,
        rare_share_total=round(rare / total, 4),
        cells_single_year=single, cells_multi_year=multi,
        rare_single_year=rare_single, rare_multi_year=rare_multi,
        single_year_n_gt2=single_gt2, multi_year_n_gt2_colored=multi_colored,
        top_combos=combos[:8],
    )


def main():
    t0 = time.time()
    A = json.loads((DATA_DIR / "waves_A.json").read_text(encoding="utf-8"))
    waves_A = A["waves"]
    episodes = json.loads((DATA_DIR / "s3_merged_theme_episodes.json").read_text(encoding="utf-8"))
    theme_map_rows = list(csv.DictReader((DATA_DIR / "board_theme_map.csv").open(encoding="utf-8")))
    theme_of_board = {r["board_name"]: r["theme"] for r in theme_map_rows}
    order_of_board = {r["board_name"]: int(r["theme_order"]) for r in theme_map_rows}
    order_of_theme = {}
    for r in theme_map_rows:
        order_of_theme.setdefault(r["theme"], int(r["theme_order"]))
    s3 = json.loads((OUT_DIR / "seasonality.json").read_text(encoding="utf-8"))
    matrix_old = s3["matrix_theme_month"]

    # ---------- 复算 PIT 归属依据（与 s2_path_a.py 同口径） ----------
    events = load_universe()
    pit = load_pit_board_map()
    conn = open_history_ro()
    closes_cache = {}

    def board_dates(bid):
        if bid not in closes_cache:
            rows = conn.execute(
                "select trade_date, close from scan_daily where series_id=? order by trade_date", (bid,)).fetchall()
            closes_cache[bid] = {norm_date(d) for d, c in rows if c and c > 0}
        return closes_cache[bid]

    bid_events = defaultdict(lambda: defaultdict(list))   # bid -> date -> [(sid, name, snap, corr)]
    unmapped = 0
    not_active = 0
    for e in events:
        d = e["date"]
        snap = pit.snapshot_for_date(d)
        if snap is None:
            unmapped += 1
            continue
        rec = pit.by_snap[snap].get(e["sid"])
        if not rec:
            unmapped += 1
            continue
        bid, bnm, corr = rec
        if d not in board_dates(bid):
            not_active += 1
            continue
        bid_events[bid][d].append((e["sid"], e["name"], snap, corr))
    conn.close()
    print(f"events={len(events)} unmapped={unmapped} not_active={not_active} boards_with_events={len(bid_events)} "
          f"elapsed={time.time()-t0:.1f}s", flush=True)

    bid_dates_sorted = {bid: sorted(dd.keys()) for bid, dd in bid_events.items()}
    import bisect
    attribution = {}
    for w in waves_A:
        wid = w["wave_id"]
        bid = w["group_id"]
        board = w["category"]
        dd = bid_events.get(bid)
        if not dd:
            raise RuntimeError(f"wave {wid} board {board} has no mapped events")
        sd = bid_dates_sorted[bid]
        lo = bisect.bisect_left(sd, w["start_date"])
        hi = bisect.bisect_right(sd, w["end_date"])
        evs = []
        for d in sd[lo:hi]:
            for sid, name, snap, corr in dd[d]:
                evs.append((d, sid, name, snap, corr))
        if not evs:
            raise RuntimeError(f"wave {wid} no member events in [{w['start_date']},{w['end_date']}]")
        # 板块名一致性（PIT 映射 rec[1] 应与波 category 一致）
        snap_cnt = Counter()
        snap_corr = defaultdict(list)
        corrs = []
        per_sid = {}
        for d, sid, name, snap, corr in evs:
            snap_cnt[snap] += 1
            snap_corr[snap].append(corr)
            corrs.append(corr)
            s = per_sid.setdefault(sid, dict(sid=sid, name=name, n=0, corr_sum=0.0, snaps=Counter()))
            s["n"] += 1
            s["corr_sum"] += corr
            s["snaps"][snap] += 1
        # 校验成员数：与 waves_A.member_count 同口径（段内去重个股）
        if len(per_sid) != w.get("member_count"):
            raise RuntimeError(f"wave {wid} member_count mismatch: computed {len(per_sid)} vs {w.get('member_count')}")
        members = []
        for s in per_sid.values():
            snap_latest = max(s["snaps"].keys())
            members.append(dict(
                sid=s["sid"], name=s["name"], n_events=s["n"],
                snapshot_date=snap_latest,
                top1_corr=round(s["corr_sum"] / s["n"], 4),
            ))
        members.sort(key=lambda x: (-x["n_events"], -x["top1_corr"], x["name"]))
        snaps_out = [dict(snapshot_date=sn, events=cnt,
                          corr_mean=round(sum(snap_corr[sn]) / len(snap_corr[sn]), 4))
                     for sn, cnt in sorted(snap_cnt.items(), key=lambda kv: (-kv[1], kv[0]))]
        attribution[wid] = dict(
            mapping="PIT 滚动收益相关性近似（季度快照，事件日取 <= 当日的最近快照 top1 行业板块；非官方历史成分）",
            event_count=len(evs),
            member_count=len(per_sid),
            snapshots=snaps_out,
            corr_mean=round(sum(corrs) / len(corrs), 4),
            corr_min=round(min(corrs), 4),
            corr_max=round(max(corrs), 4),
            members=members[:5],
        )
    print(f"attribution built waves={len(attribution)} elapsed={time.time()-t0:.1f}s", flush=True)

    # ---------- cells ----------
    theme_cells = {"start": build_cells(episodes, "start", "episode"),
                   "climax": build_cells(episodes, "climax", "episode")}
    board_cells = {"start": build_cells(waves_A, "start", "wave"),
                   "climax": build_cells(waves_A, "climax", "wave")}

    # ---------- 不变量断言（与已有输出对齐） ----------
    themes_sorted = sorted(order_of_theme.items(), key=lambda kv: kv[1])
    theme_names = [t for t, _ in themes_sorted]
    board_names = [r["board_name"] for r in theme_map_rows]
    assert len(waves_A) == 676 and len(episodes) == 336 and len(board_names) == 218 and len(theme_names) == 22
    assert len({w["wave_id"] for w in waves_A}) == 676
    assert len({e["episode_id"] for e in episodes}) == 336
    assert sum(len(e["member_wave_ids"]) for e in episodes) == 676
    all_member = [wid for e in episodes for wid in e["member_wave_ids"]]
    assert len(set(all_member)) == 676 and set(all_member) == {w["wave_id"] for w in waves_A}
    # 与旧 seasonality.json 交叉核对：
    #   - start 口径：矩阵 start_years 与矩阵核对；
    #   - climax 口径：旧 matrix_theme_month.climax_years 字段有口径笔误（用了 start_year），改与 by_month_theme_climax 核对；
    #     本页统一按定义 climax_date 的年月计算（climax_year）。
    old_climax_years = {}
    for mo in MONTHS:
        block = s3["by_month_theme_climax"][mo]
        for rec in block["multi_year"] + block["single_year"]:
            old_climax_years[(rec["name"], mo)] = sorted(rec["years"])
    mismatch_old_matrix_climax = []
    for theme in theme_names:
        for mo in MONTHS:
            new = (theme_cells["start"].get(theme) or {}).get(mo)
            new_years = new["years"] if new else []
            new_yc = new["year_count"] if new else 0
            old = (matrix_old.get(theme) or {}).get(mo) or {}
            assert sorted(old.get("start_years") or []) == new_years and old.get("start_year_count", 0) == new_yc, \
                ("start", theme, mo, old.get("start_years"), new_years)
            newc = (theme_cells["climax"].get(theme) or {}).get(mo)
            newc_years = newc["years"] if newc else []
            assert old_climax_years.get((theme, mo), []) == newc_years, ("climax", theme, mo, old_climax_years.get((theme, mo)), newc_years)
            if sorted(old.get("climax_years") or []) != newc_years:
                mismatch_old_matrix_climax.append(dict(theme=theme, month=mo, old=old.get("climax_years"), corrected=newc_years))
    for basis in ("start", "climax"):
        # 单元格总数守恒
        assert sum(c["n"] for mm in theme_cells[basis].values() for c in mm.values()) == 336
        assert sum(c["n"] for mm in board_cells[basis].values() for c in mm.values()) == 676
    print("old matrix climax_years 口径笔误格数:", len(mismatch_old_matrix_climax), mismatch_old_matrix_climax[:3], flush=True)
    for basis in ("start", "climax"):
        for cells in (theme_cells[basis], board_cells[basis]):
            for row, mm in cells.items():
                for mo, c in mm.items():
                    assert 1 <= len(c["years"]) <= 12 and c["year_count"] == len(c["years"]) and c["n"] == len(
                        c.get("episodes") or c.get("waves"))
    print(f"invariants ok elapsed={time.time()-t0:.1f}s", flush=True)

    # ---------- 输出结构 ----------
    waves_out = {}
    for w in waves_A:
        wid = w["wave_id"]
        price = w.get("price") or {}
        waves_out[wid] = dict(
            wave_id=wid, board=w["category"], theme=theme_of_board.get(w["category"], "其他（未归类）"),
            group_id=w["group_id"],
            start_date=w["start_date"], climax_date=w["climax_date"], end_date=w["end_date"],
            climax_type=w.get("climax_type"), max_streak=w.get("max_streak"), climax_n=w.get("climax_n"),
            formation_days=w.get("formation_days"), main_up_pct=price.get("main_up_pct"),
            member_count=w.get("member_count"), status=w.get("status"), complete=w.get("complete"),
            attribution=attribution[wid],
        )
    eps_out = {}
    for e in episodes:
        eps_out[e["episode_id"]] = {k: e.get(k) for k in (
            "episode_id", "theme", "start_date", "climax_date", "end_date", "start_year", "start_month",
            "climax_year", "climax_month", "boards", "waves_count", "member_wave_ids", "peak_H", "peak_n",
            "peak_levels", "peak_leaders", "known_wave_tags")}
    wave_cnt_board = Counter(w["category"] for w in waves_A)
    ep_cnt_theme = Counter(e["theme"] for e in episodes)
    themes_out = []
    for theme, order in themes_sorted:
        eps_t = [e for e in episodes if e["theme"] == theme]
        bset = sorted({b for e in eps_t for b in (e.get("boards") or [])})
        themes_out.append(dict(
            name=theme, order=order, episodes_total=ep_cnt_theme.get(theme, 0),
            waves_total=sum(e.get("waves_count", 0) for e in eps_t),
            board_count=len(bset), boards=bset,
            years_start=len({e["start_year"] for e in eps_t}),
            years_climax=len({e["climax_year"] for e in eps_t}),
        ))
    boards_out = [dict(name=r["board_name"], theme=r["theme"], theme_order=int(r["theme_order"]),
                       waves_total=wave_cnt_board.get(r["board_name"], 0)) for r in theme_map_rows]

    summary = dict(
        by_view_basis={
            "theme|start": summarize(theme_cells["start"], 22),
            "theme|climax": summarize(theme_cells["climax"], 22),
            "board|start": summarize(board_cells["start"], 218),
            "board|climax": summarize(board_cells["climax"], 218),
        },
        attribution_check=dict(
            waves=len(attribution),
            events_total=sum(a["event_count"] for a in attribution.values()),
            member_stocks_total=sum(a["member_count"] for a in attribution.values()),
            corr_mean_over_waves=round(sum(a["corr_mean"] for a in attribution.values()) / len(attribution), 4),
            snapshot_dates_used=sorted({s["snapshot_date"] for a in attribution.values() for s in a["snapshots"]}),
            mapping=attribution[next(iter(attribution))]["mapping"],
        ),
    )

    out = dict(
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        scope="A 参考口径：PIT 映射 676 波 / 336 段主题波段；218 个行业板块、22 个主题",
        counts=dict(waves=676, episodes=336, boards=218, themes=22,
                    boards_with_waves=sum(1 for b in boards_out if b["waves_total"] > 0),
                    themes_with_episodes=sum(1 for t in themes_out if t["episodes_total"] > 0)),
        labels=dict(
            top="这是历史分布，不是概率，也不是规律；板块归属为 PIT 收益相关性近似。",
            detail="事后描述（全样本历史统计，非 PIT 信号，不做前瞻外推）",
            unit_theme="主题视图：格内「n 年 · m 波」的「波」= 主题波段（合并后 336 段）；「年」= 该格内波段出现过的不同年份数",
            unit_board="行业板块视图：格内「n 年 · m 波」的「波」= A 路径板块波段（676 波）；「年」= 该格内波段出现过的不同年份数",
        ),
        config=dict(
            universe=("A 路径（行业板块粒度）：S1 梯队宇宙涨停事件按 PIT 滚动收益相关性映射到行业板块"
                      "（事件日取 <= 当日的最近季度快照 top1；非官方历史成分）；676 条板块波。"),
            theme="主题=人工归并映射 data/board_theme_map.csv（218 板块 → 22 主题，非官方分类）；主题波段=同主题相邻 A 波"
                  "按 <=5 交易日间隔或重叠合并（336 段，data/s3_merged_theme_episodes.json）。",
            month_basis="start=按启动月（start_date 的年月）；climax=按高潮月（climax_date 的年月）。",
            cell_encoding=("每格直接标注「年份数 · 波段数」；仅 1 个年份的格子用斜纹（与多年格子的实心色阶分开）；"
                           "n<=2 的格子为浅灰无强度色阶、只显示「仅出现过」（附小字年份数与波段数）；多年且 n>2 的格子按年份数上实心色阶。"),
            attribution="每格可点开：具体年份、波段起始/高潮日、最高板、主升涨幅、以及归属该板块的 PIT 快照日期与相关度"
                        "（按该波段成员涨停事件复算：事件日所取快照、top1 相关度均值/范围、代表个股）。",
            note_old_matrix=("本页按定义由 data/s3_merged_theme_episodes.json 计算：按启动月=start_date 的年月；按高潮月=climax_date 的年月。"
                             f"旧 output/seasonality.json 的 matrix_theme_month.climax_years 字段有口径笔误（用了 start_year），"
                             f"共 {len(mismatch_old_matrix_climax)} 个格子与本页不同（全部见 note_old_matrix_cells），"
                             "本页按 climax_year 计算并与 by_month_theme_climax 一致。"),
            note_old_matrix_cells=mismatch_old_matrix_climax,
        ),
        months=MONTHS, month_names=MONTH_NAMES,
        themes=themes_out, boards=boards_out,
        theme_cells=theme_cells, board_cells=board_cells,
        episodes=eps_out, waves=waves_out,
        summary=summary,
    )
    core = dict(counts=out["counts"], theme_cells=theme_cells, board_cells=board_cells, episodes=eps_out, waves=waves_out)
    out["digest"] = hashlib.sha1(
        json.dumps(core, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")).hexdigest()

    p = OUT_DIR / "month_theme.json"
    p.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("wrote", p, "bytes", p.stat().st_size, "elapsed", round(time.time() - t0, 1), "s")
    for k, v in summary["by_view_basis"].items():
        print(f"  {k}: nonempty={v['cells_nonempty']}/{v['cells_total']} rare(n<=2)={v['cells_rare']} "
              f"({v['rare_share_nonempty']*100:.1f}% of nonempty) single_year={v['cells_single_year']} "
              f"multi_year={v['cells_multi_year']} top={[(c['row'], c['month'], c['n'], c['year_count']) for c in v['top_combos'][:5]]}")
    print("attribution_check:", json.dumps(summary["attribution_check"], ensure_ascii=False)[:600])


if __name__ == "__main__":
    main()
