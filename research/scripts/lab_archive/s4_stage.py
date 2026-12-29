# -*- coding: utf-8 -*-
# [ARCHIVED 2026-12-29] 迁自 THREEC-LAB/scripts，仅作 provenance 归档。
# 运行需 history_scan.db（1.7 GB，gitignored）及 THREEC-LAB/data；主项目 CI 不复算本产物。
"""第三批（二）：S4 · point-in-time 阶段判定器与逐日回放 / 兑现率检验。

对象：
  - 市场整体（MARKET）：全市场梯队 + 市场赚钱效应面板；
  - 每个滚动共现簇（滚动共现簇快照 data/s2_B_rolling_clusters.csv 中的簇；按成员 Jaccard 追踪为 track）。
阶段：未启动 / 启动 / 扩散 / 高潮 / 衰退（5 阶段）。

判定依据（三轴）：
  1) 梯队高度 H：市场=max_board（梯队口径）；簇=簇内当日涨停股最高连板数。
  2) 连板家数 LB：市场=lianban_count（梯队口径）；簇=簇内当日连板(>=2板)家数（由涨停事件逐日复算）。
  3) 赚钱效应三项（全市场当日收盘后可得，来自 data/s2_5_sentiment_market_daily.csv）：
       prem_close_mean 昨涨停今收溢价、promote_rate 晋级率、bomb_rate 炸板率；
       me_score = [prem>=0] + [promote>=20%] + [bomb<=30%] ∈ {0,1,2,3}（缺失项不计分）。

因果性（PIT）：
  - 阶段判定只用当日及以前：H/LB/n 由当日涨停事件算；赚钱效应用当日面板；滚动共现簇快照本身严格因果
    （s2_path_b.py：仅用 <= 当日 20 交易日共现图）；追踪只匹配以前已观测的 track；状态机只读 prev_stage。
  - 回放中 CausalFeed 每日设置 as_of=当日，任何读取 > as_of 的数据立即抛 FutureAccessError；审计输出违规 0。
  - 另做截断回放：对抽样日只用 <= 该日的数据从 2010-01-04 重放到该日，与全量回放该日输出逐项比对，应 0 差异。

阶段迁移：
  - 每日先按固定阈值得到 raw_stage（独立特征阈值）；再经合法迁移状态机（prev_stage 只允许合法邻接）得到最终 stage。
  - 合法迁移图（ALLOWED）：
      未启动 -> {未启动, 启动}
      启动   -> {启动, 扩散, 衰退, 未启动}
      扩散   -> {扩散, 高潮, 衰退, 启动}
      高潮   -> {高潮, 衰退}
      衰退   -> {衰退, 启动, 未启动}
  - raw_stage 直接按日跳变会出现非法迁移（如 未启动→高潮 / 高潮→启动），全部计数；状态机用一步桥接/降级
    强制合法（forced_correction 计数），最终迁移非法数 = 0（代码层断言）。不隐去 raw 非法数。

兑现率（沿用第二批 C1∧C2∧C3「有效走出」）：
  - 对象日：最终 stage ∈ {启动, 扩散} 的 track 观测日（市场整体/簇分别统计）。
  - 后来达到有效走出：从该日之后、horizon=120 交易日内，同一 track 的某个 B 波段（簇）/ 任一 B 波段（市场）
    在 output/effective_criteria.json 中 effective=True，且 climax_date 严格晚于该日。
  - 排除规则：前瞻窗口不足右截断剔除：需 idx(t) + 120(观察窗) + 40(有效走出确认缓冲=DD20+NH20) <= 最后交易日；
    即 idx(t) > last-160 的对象日不计入分母（否则未来有效走出状态可能尚未确认）。
  - Wilson 95% 区间；随机同分布基线：按 (年份, 月份, 簇规模桶) 分层，从同层非信号日的观测结果率中
    随机抽取与信号样本同数量的基线样本（B=2000，seed=20261227），给出基线均值、95% 区间、经验单侧 p、lift。
  - 簇另输出 episode 级（同一 track 连续被标 启动/扩散 的首日）作为稳健性参考。

产出：output/s4_stage.json、data/s4_stage_replay.csv
用法：
  python scripts/s4_stage.py                 # 全量回放
  python scripts/s4_stage.py --replay        # 全量回放
  python scripts/s4_stage.py --date YYYY-MM-DD  # 查询某日输出（市场 + 当日全部簇）
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
import time
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab_common import DATA_DIR, OUT_DIR  # noqa: E402
from s2_core import S2_END, S2_START, climax_type  # noqa: E402

STAGES = ["未启动", "启动", "扩散", "高潮", "衰退"]
ALLOWED = {
    "未启动": {"未启动", "启动"},
    "启动": {"启动", "扩散", "衰退", "未启动"},
    "扩散": {"扩散", "高潮", "衰退", "启动"},
    "高潮": {"高潮", "衰退"},
    "衰退": {"衰退", "启动", "未启动"},
}
MATCH_JACCARD = 0.30
MATCH_GAP = 10          # 追踪允许的观测空档（交易日）；超过则旧 track 失效
OVERLAP_MIN = 0.30      # 兑现率：当前簇与未来有效 B 波较小集合的成员重叠比例阈值
HORIZON = 120           # 兑现率前瞻窗口（交易日）
CONFIRM_BUFFER = 40     # C1∧C2∧C3 确认缓冲（DD20 + 回撤后20）
BASELINE_DRAWS = 2000
SEED = 20261227
WILSON_Z = 1.959963984540054

# 固定阈值（按市场分布先验设定，不按兑现率调参；改动须记录）
MARKET_RULES_TEXT = {
    "climax": "高潮: (H>=7 且 LB>=12) 或 (H>=6 且 LB>=10 且 n>=50) 或 (H>=5 且 n>=90 且 LB>=12 且 me_score>=2)",
    "decline": "衰退: me_score<=1 且 (prem<0 或 bomb>40) 且 LB<=2 且 H<=3",
    "diffusion": "扩散: 非高潮/衰退 且 [(H>=5 且 LB>=8) 或 (n>=80 且 LB>=8) 或 (H>=4 且 n>=60 且 me_score>=2)]",
    "start": "启动: 非以上 且 [(H>=4 且 (LB>=3 或 n>=30)) 或 (H>=3 且 LB>=3) 或 (n>=40 且 me_score>=2)]",
    "unstarted": "未启动: 其余",
}
CLUSTER_RULES_TEXT = {
    "climax": "高潮: 簇内当日梯队满足 S2 高潮判据（climax_type：金字塔/浅梯队/宽底趋势，由簇内事件复算）",
    "diffusion": "扩散: 非高潮 且 [(H>=3) 或 (H>=2 且 n>=4)]",
    "start": "启动: 非以上 且 [(H>=2)]（簇内出现至少一只 2 板及以上）",
    "decline": "衰退: 非以上 且 H<=1 且 me_score<=1（仅有首板且赚钱效应偏冷）",
    "unstarted": "未启动: 其余（如首板簇且赚钱效应尚可）",
}


def fnum(x):
    if x is None:
        return None
    s = str(x).strip()
    if s == "":
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def wilson(k: int, n: int, z: float = WILSON_Z):
    if n <= 0:
        return [None, None]
    p = k / n
    den = 1.0 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def money_effect(mrow: dict | None) -> dict:
    if not mrow:
        return dict(prem_close_mean=None, promote_rate=None, bomb_rate=None,
                    prem_ok=False, promote_ok=False, bomb_ok=False, me_score=0, me_label="缺失")
    prem = fnum(mrow.get("prem_close_mean"))
    prom = fnum(mrow.get("promote_rate"))
    bomb = fnum(mrow.get("bomb_rate"))
    prem_ok = bool(prem is not None and prem >= 0.0)
    prom_ok = bool(prom is not None and prom >= 20.0)
    bomb_ok = bool(bomb is not None and bomb <= 30.0)
    score = int(prem_ok) + int(prom_ok) + int(bomb_ok)
    label = "热" if score >= 2 else ("中" if score == 1 else "冷")
    return dict(prem_close_mean=prem, promote_rate=prom, bomb_rate=bomb,
                prem_ok=prem_ok, promote_ok=prom_ok, bomb_ok=bomb_ok,
                me_score=score, me_label=label)


def market_raw_stage(H: float, LB: float, n: float, me: int,
                     prem: float | None, bomb: float | None) -> str:
    if (H >= 7 and LB >= 12) or (H >= 6 and LB >= 10 and n >= 50) or (
            H >= 5 and n >= 90 and LB >= 12 and me >= 2):
        return "高潮"
    if me <= 1 and ((prem is not None and prem < 0) or (bomb is not None and bomb > 40)) and LB <= 2 and H <= 3:
        return "衰退"
    if (H >= 5 and LB >= 8) or (n >= 80 and LB >= 8) or (H >= 4 and n >= 60 and me >= 2):
        return "扩散"
    if (H >= 4 and (LB >= 3 or n >= 30)) or (H >= 3 and LB >= 3) or (n >= 40 and me >= 2):
        return "启动"
    return "未启动"


def cluster_raw_stage(H: int, LB: int, n: int, is_climax: bool, me: int) -> str:
    if is_climax:
        return "高潮"
    if H >= 3 or (H >= 2 and n >= 4):
        return "扩散"
    if H >= 2:
        return "启动"
    if H <= 1 and me <= 1:
        return "衰退"
    return "未启动"


def resolve_transition(prev: str, raw: str):
    """合法迁移状态机：返回 (final_stage, forced_correction or None)。结果必在 ALLOWED[prev]。"""
    if raw in ALLOWED[prev]:
        return raw, None
    if prev == "未启动":
        if raw in ("扩散", "高潮"):
            return "启动", f"未启动→{raw} 非法，一步桥接为启动"
        if raw == "衰退":
            return "未启动", "未启动→衰退 非法，忽略衰退信号保持未启动"
    elif prev == "启动":
        if raw == "高潮":
            return "扩散", "启动→高潮 非法，一步桥接为扩散"
    elif prev == "扩散":
        if raw == "未启动":
            return "衰退", "扩散→未启动 非法，一步降级为衰退"
    elif prev == "高潮":
        if raw in ("启动", "扩散", "未启动"):
            return "衰退", f"高潮→{raw} 非法，一步降级为衰退"
    elif prev == "衰退":
        if raw in ("扩散", "高潮"):
            return "启动", f"衰退→{raw} 非法，一步重启为启动"
    # 兜底（不应到达）：保持 prev
    return prev, f"未覆盖非法迁移 {prev}→{raw}，保持{prev}"


def transition_legal(prev: str, cur: str) -> bool:
    return cur in ALLOWED[prev]


class FutureAccessError(RuntimeError):
    pass


class CausalFeed:
    """带 as-of 隔离的数据访问器：任何读取日期 > as_of 立即抛 FutureAccessError 并计数。"""

    def __init__(self, market_by_date, events_by_date, clusters_by_date):
        self.market_by_date = market_by_date
        self.events_by_date = events_by_date
        self.clusters_by_date = clusters_by_date
        self.as_of = None
        self.violations = 0
        self.access_count = 0
        self.max_accessed = None
        self.last_day_violations = 0

    def set_as_of(self, d: str):
        self.as_of = d
        self.last_day_violations = 0

    def _check(self, d: str):
        if self.as_of is None:
            raise FutureAccessError("as_of 未设置")
        if d > self.as_of:
            self.violations += 1
            self.last_day_violations += 1
            raise FutureAccessError(f"尝试读取未来数据 {d} > as_of {self.as_of}")
        self.access_count += 1
        if self.max_accessed is None or d > self.max_accessed:
            self.max_accessed = d

    def market(self, d: str):
        self._check(d)
        return self.market_by_date.get(d)

    def events(self, d: str):
        self._check(d)
        return self.events_by_date.get(d, {})

    def clusters(self, d: str):
        self._check(d)
        return self.clusters_by_date.get(d, [])


def load_inputs():
    t0 = time.time()
    # 市场日频面板
    market_rows = list(csv.DictReader((DATA_DIR / "s2_5_sentiment_market_daily.csv").open(encoding="utf-8")))
    market_rows = [r for r in market_rows if S2_START <= r["date"] <= S2_END]
    market_rows.sort(key=lambda r: r["date"])
    market_by_date = {r["date"]: r for r in market_rows}
    market_dates = [r["date"] for r in market_rows]
    # 涨停事件（梯队宇宙）
    events_by_date = defaultdict(dict)
    with (DATA_DIR / "limit_up_events.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["is_recent_ipo"] == "1" or r["is_st_like"] == "1" or r["board"] == "BSE":
                continue
            d = r["trade_date"]
            if not (S2_START <= d <= S2_END):
                continue
            events_by_date[d][r["series_id"]] = int(r["streak"])
    # 滚动共现簇快照（s2_path_b.py 产出；严格因果）
    clusters_by_date = defaultdict(list)
    keymap = {}
    with (DATA_DIR / "s2_B_rolling_clusters.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["date"]
            mem = tuple(sorted(r["members"].split("|"))) if r["members"] else ()
            rr = dict(date=d, cidx=int(r["cluster_idx"]), members=mem,
                      n_csv=int(r["n_limit_up"]), H_csv=int(r["H"]), levels_csv=int(r["levels"]),
                      n_members=int(r["n_members"]), is_climax_csv=int(r["is_climax"]),
                      climax_type_csv=r["climax_type"], score=float(r["score"]))
            clusters_by_date[d].append(rr)
            keymap[(d, frozenset(mem))] = (d, rr["cidx"])
    # B 波段与有效走出
    B = json.loads((DATA_DIR / "waves_B.json").read_text(encoding="utf-8"))
    EFF = json.loads((OUT_DIR / "effective_criteria.json").read_text(encoding="utf-8"))
    eff_by_id = {r["wave_id"]: r for r in EFF["waves"]}
    waves = []
    for w in B["waves"]:
        e = eff_by_id.get(w["wave_id"], {})
        waves.append(dict(
            wave_id=w["wave_id"], anchor_date=w["anchor_date"], start_date=w["start_date"],
            climax_date=w["climax_date"], end_date=w["end_date"], members=frozenset(w["members"]),
            category=w.get("category"), effective=bool(e.get("effective")),
            evaluable=bool(e.get("evaluable")), known_wave_tags=w.get("known_wave_tags") or [],
        ))
    print(f"s4 inputs: market_days={len(market_rows)} event_days={len(events_by_date)} "
          f"cluster_days={len(clusters_by_date)} cluster_rows={sum(len(v) for v in clusters_by_date.values())} "
          f"waves={len(waves)} elapsed={time.time()-t0:.1f}s", flush=True)
    return market_dates, market_by_date, events_by_date, clusters_by_date, keymap, waves


def compute_cluster_features(row: dict, evmap: dict, mrow: dict | None):
    members = row["members"]
    streaks = [evmap[sid] for sid in members if sid in evmap]
    missing = len(members) - len(streaks)
    n = len(streaks)
    H = max(streaks) if streaks else 0
    LB = sum(1 for s in streaks if s >= 2)
    levels = len(set(streaks))
    hist = Counter(streaks)
    is_climax = bool(n > 0 and climax_type(dict(n=n, H=H, levels=levels)) is not None)
    me = money_effect(mrow)
    raw = cluster_raw_stage(H, LB, n, is_climax, me["me_score"])
    return dict(H=H, LB=LB, n=n, levels=levels, is_climax=is_climax, hist=dict(hist),
                missing_events=missing, raw_stage=raw, me=me,
                csv_match=(H == row["H_csv"] and n == row["n_csv"] and levels == row["levels_csv"]
                           and is_climax == bool(row["is_climax_csv"])))


def replay(feed: CausalFeed, calendar: list[str], start_date: str = None, end_date: str = None):
    """逐日回放：市场整体 + 滚动共现簇 track。只用 feed 的 as-of 数据与内存中的过去状态。"""
    ci = {d: i for i, d in enumerate(calendar)}
    last_idx = len(calendar) - 1

    # 市场状态
    mkt_rows = []
    mkt_prev_stage = "未启动"
    mkt_prev_raw = "未启动"
    mkt_first = True
    # 簇追踪状态
    tracks = {}            # tid -> {members, last_seen, stage, raw, first_seen, obs_count}
    member_index = defaultdict(set)
    next_tid = 1
    cl_rows = []
    cl_track_of = {}       # (date, cidx) -> tid
    csv_mismatch = 0
    day_audit = []
    for i, d in enumerate(calendar):
        if start_date and d < start_date:
            continue
        if end_date and d > end_date:
            break
        feed.set_as_of(d)
        mrow = feed.market(d)
        if mrow is None:
            continue
        evmap = feed.events(d)
        me = money_effect(mrow)
        H = fnum(mrow.get("max_board")) or 0.0
        LB = fnum(mrow.get("lianban_count")) or 0.0
        n = fnum(mrow.get("limit_up_count")) or 0.0
        ld = fnum(mrow.get("limit_down_count")) or 0.0
        raw_m = market_raw_stage(H, LB, n, me["me_score"], me["prem_close_mean"], me["bomb_rate"])
        forced = None
        if not transition_legal(mkt_prev_raw, raw_m):
            # 仅统计 raw 非法（首日 prev_raw=未启动）
            pass
        stage_m, forced_m = resolve_transition(mkt_prev_stage, raw_m)
        assert transition_legal(mkt_prev_stage, stage_m)
        mkt_rows.append(dict(
            date=d, idx=i, object_type="market", object_id="MARKET", track_age=None,
            H=H, lianban_count=LB, n_limit_up=n, limit_down_count=ld,
            prem_close_mean=me["prem_close_mean"], promote_rate=me["promote_rate"],
            bomb_rate=me["bomb_rate"], me_score=me["me_score"], me_label=me["me_label"],
            is_climax=False, raw_stage=raw_m, prev_stage=mkt_prev_stage, stage=stage_m,
            forced_correction=forced_m, raw_illegal=not transition_legal(mkt_prev_raw, raw_m),
            prev_raw=mkt_prev_raw, new_track=mkt_first,
        ))
        mkt_prev_stage = stage_m
        mkt_prev_raw = raw_m
        mkt_first = False

        crows = feed.clusters(d)
        if crows:
            # 清理过期 track
            expired = [tid for tid, tr in tracks.items() if i - tr["last_seen"] > MATCH_GAP]
            for tid in expired:
                for sid in tracks[tid]["members"]:
                    member_index[sid].discard(tid)
                del tracks[tid]
            # 当前簇特征（只读当日事件与当日市场面板）
            feats = []
            for r in crows:
                f = compute_cluster_features(r, evmap, mrow)
                if not f["csv_match"]:
                    csv_mismatch += 1
                feats.append((r, f))
            # 贪心匹配（使用当日开始前活跃 track 的成员；同一 track 当日只用一次）
            used = set()
            matches = {}
            order = sorted(range(len(feats)), key=lambda j: (-len(feats[j][0]["members"]), feats[j][0]["cidx"]))
            for j in order:
                r, f = feats[j]
                ms = set(r["members"])
                cand = set()
                for sid in ms:
                    cand |= member_index.get(sid, set())
                best_tid, best_j = None, 0.0
                for tid in cand:
                    if tid in used:
                        continue
                    tset = tracks[tid]["members"]
                    inter = len(ms & tset)
                    if inter <= 0:
                        continue
                    jac = inter / len(ms | tset)
                    if jac >= MATCH_JACCARD and (jac > best_j + 1e-12 or (abs(jac - best_j) <= 1e-12 and (best_tid is None or tid < best_tid))):
                        best_tid, best_j = tid, jac
                if best_tid is not None:
                    used.add(best_tid)
                    matches[j] = (best_tid, best_j)
            # 更新/新建 track 并产出阶段
            for j, (r, f) in enumerate(feats):
                raw_c = f["raw_stage"]
                if j in matches:
                    tid, jac = matches[j]
                    tr = tracks[tid]
                    prev_stage = tr["stage"]
                    prev_raw = tr["raw"]
                    new_track = False
                    stage_c, forced_c = resolve_transition(prev_stage, raw_c)
                    assert transition_legal(prev_stage, stage_c)
                    raw_illegal_c = not transition_legal(prev_raw, raw_c)
                else:
                    tid = f"T{next_tid:06d}"
                    next_tid += 1
                    new_track = True
                    # 新簇是“首次观测”：不把首日特征当作从 未启动 迁移，直接以首日状态出生；
                    # 但新生簇若 raw=衰退（只是首板且赚钱效应冷），没有前置活跃期，出生状态记为 未启动。
                    prev_stage = "新生"
                    prev_raw = raw_c
                    birth_stage = "未启动" if raw_c == "衰退" else raw_c
                    stage_c = birth_stage
                    forced_c = None
                    raw_illegal_c = False
                    tr = dict(members=set(r["members"]), last_seen=i, stage=stage_c,
                              raw=raw_c, first_seen=i, obs_count=0)
                    tracks[tid] = tr
                    for sid in tr["members"]:
                        member_index[sid].add(tid)
                    jac = None
                # 更新 track（保存当前成员/最近观测/状态）
                old_members = tr["members"]
                new_members = set(r["members"])
                if old_members != new_members:
                    for sid in old_members - new_members:
                        member_index[sid].discard(tid)
                    for sid in new_members - old_members:
                        member_index[sid].add(tid)
                tr.update(members=new_members, last_seen=i, stage=stage_c, raw=raw_c)
                tr["obs_count"] += 1
                cl_rows.append(dict(
                    date=d, idx=i, object_type="cluster", object_id=tid, cluster_idx=r["cidx"],
                    track_age=i - tr["first_seen"], H=f["H"], lianban_count=f["LB"], n_limit_up=f["n"],
                    levels=f["levels"], is_climax=f["is_climax"],
                    prem_close_mean=f["me"]["prem_close_mean"], promote_rate=f["me"]["promote_rate"],
                    bomb_rate=f["me"]["bomb_rate"], me_score=f["me"]["me_score"], me_label=f["me"]["me_label"],
                    raw_stage=raw_c, prev_stage=prev_stage, stage=stage_c,
                    forced_correction=forced_c, raw_illegal=raw_illegal_c,
                    prev_raw=prev_raw, new_track=new_track, match_jaccard=jac,
                    members=sorted(r["members"]),
                ))
                cl_track_of[(d, r["cidx"])] = tid
        day_audit.append(dict(date=d, feed_violations_today=feed.last_day_violations,
                              max_accessed_le_asof=(feed.max_accessed is None or feed.max_accessed <= d)))
    return dict(market=mkt_rows, clusters=cl_rows, track_of=cl_track_of,
                tracks=tracks, csv_mismatch=csv_mismatch, feed=feed, day_audit=day_audit)


def _transition_audit(rows: list[dict], label: str):
    final_trans = Counter()
    raw_trans = Counter()
    raw_illegal = Counter()
    raw_illegal_examples = []
    forced = Counter()
    final_illegal = []
    births = Counter()
    births_raw = Counter()
    # rows per object in chronological order (rows already date sorted; cluster tracks interleaved)
    by_obj = defaultdict(list)
    for r in rows:
        by_obj[r["object_id"]].append(r)
    for oid, arr in by_obj.items():
        arr.sort(key=lambda x: x["date"])
        prev_s = None
        prev_raw = None
        for r in arr:
            if r.get("prev_stage") == "新生":
                # 新生对象：首次观测不构成状态迁移；单独统计出生状态
                births[r["stage"]] += 1
                births_raw[r["raw_stage"]] += 1
                prev_s = r["stage"]
                prev_raw = r["raw_stage"]
                continue
            if prev_s is None:
                # 市场等从历史首日存在：首次迁移从 未启动 起算
                prev_s = "未启动"
                prev_raw = "未启动"
            final_trans[(prev_s, r["stage"])] += 1
            if not transition_legal(prev_s, r["stage"]):
                final_illegal.append((oid, r["date"], prev_s, r["stage"]))
            raw_trans[(prev_raw, r["raw_stage"])] += 1
            if not transition_legal(prev_raw, r["raw_stage"]):
                pair = f"{prev_raw}→{r['raw_stage']}"
                raw_illegal[pair] += 1
                if len(raw_illegal_examples) < 12:
                    raw_illegal_examples.append(dict(date=r["date"], object_id=oid, from_raw=prev_raw,
                                                     to_raw=r["raw_stage"], final_stage=r["stage"],
                                                     forced=r["forced_correction"]))
            if r.get("forced_correction"):
                forced[r["forced_correction"]] += 1
            prev_s = r["stage"]
            prev_raw = r["raw_stage"]
    return dict(
        object=label,
        objects=len(by_obj),
        observations=len(rows),
        birth_stage_counts=dict(births),
        birth_raw_stage_counts=dict(births_raw),
        birth_note=("簇对象为逐日滚动共现簇快照追踪，绝大多数 track 仅在少数天出现（新生对象首日直接按首日特征出生，"
                    "不把首日当迁移）；新生 raw=衰退者出生状态记未启动。市场整体从 2010-01-04 起视为已存在，首迁从 未启动 起算。")
        if label == "cluster" else "市场整体视为历史已存在，首迁从 未启动 起算。",
        final_transition_counts={f"{a}→{b}": v for (a, b), v in sorted(final_trans.items())},
        final_illegal_count=len(final_illegal),
        final_illegal_examples=final_illegal[:10],
        raw_transition_counts={f"{a}→{b}": v for (a, b), v in sorted(raw_trans.items())},
        raw_illegal_count=sum(raw_illegal.values()),
        raw_illegal_by_pair=dict(sorted(raw_illegal.items(), key=lambda kv: -kv[1])),
        raw_illegal_examples=raw_illegal_examples,
        forced_correction_counts=dict(sorted(forced.items(), key=lambda kv: -kv[1])),
    )


def _stratified_baseline(obs: list[dict], flagged: list[dict], strata_fn, rng_seed=SEED):
    """obs: 全部可评估窗口内观测（含 flagged 与 non-flagged）；flagged: 信号对象日。
    基线：按 strata_fn 分层，同层非信号观测的结果率作为随机基线率；按信号样本的分层人数随机抽样。"""
    nonflag_by_strata = defaultdict(lambda: [0, 0])
    for r in obs:
        if r["flagged"]:
            continue
        k = strata_fn(r)
        nonflag_by_strata[k][0] += 1
        nonflag_by_strata[k][1] += int(bool(r["outcome"]))
    all_nf_n = sum(v[0] for v in nonflag_by_strata.values())
    all_nf_k = sum(v[1] for v in nonflag_by_strata.values())
    overall_rate = all_nf_k / all_nf_n if all_nf_n else 0.0
    strata_counts = Counter(strata_fn(r) for r in flagged)
    exp_k = 0.0
    strata_detail = []
    for k, f in sorted(strata_counts.items(), key=lambda kv: str(kv[0])):
        n_s, k_s = nonflag_by_strata.get(k, [0, 0])
        rate = (k_s / n_s) if n_s else overall_rate
        exp_k += f * rate
        strata_detail.append(dict(stratum=str(k), flagged=f, nonflag_n=n_s, nonflag_rate=round(rate, 4),
                                  contribution=round(f * rate, 2)))
    n_flag = len(flagged)
    obs_k = sum(int(bool(r["outcome"])) for r in flagged)
    rng = random.Random(rng_seed)
    draws = []
    # 用二项分布抽样：按层
    for _ in range(BASELINE_DRAWS):
        kdraw = 0
        for k, f in strata_counts.items():
            n_s, k_s = nonflag_by_strata.get(k, [0, 0])
            rate = (k_s / n_s) if n_s else overall_rate
            if rate <= 0:
                continue
            if rate >= 1:
                kdraw += f
            else:
                # 无 numpy：用 k 次伯努利；f 合计一般几千 ×2000 次可行（若太大用正态近似）
                p = rate
                # 用二项随机变量：伯努利当 f<=50；否则用正态近似（均值 f*p，方差 f*p*(1-p)）
                if f <= 50:
                    kdraw += sum(1 for _ in range(f) if rng.random() < p)
                else:
                    mu = f * p
                    sd = math.sqrt(f * p * (1 - p))
                    kdraw += max(0, min(f, int(round(rng.gauss(mu, sd)))))
        draws.append(kdraw / n_flag if n_flag else 0.0)
    draws.sort()
    base_mean = exp_k / n_flag if n_flag else 0.0
    lo = draws[int(0.025 * len(draws))] if draws else None
    hi = draws[int(0.975 * len(draws)) - 1] if draws else None
    p_ge = (1 + sum(1 for x in draws if x >= obs_k / n_flag - 1e-12)) / (len(draws) + 1) if n_flag else None
    return dict(
        method="按 (年份, 月份[, 簇规模桶]) 分层的随机同分布基线：同层非信号观测的兑现率作为基线率，按信号样本分层人数重抽；二项抽样 B=2000（seed=20261227）",
        nonflag_population_n=all_nf_n,
        nonflag_overall_rate=round(overall_rate, 4),
        expected_baseline_rate=round(base_mean, 4),
        draws_95pct=[round(lo, 4) if lo is not None else None, round(hi, 4) if hi is not None else None],
        empirical_p_one_sided_greater=round(p_ge, 5) if p_ge is not None else None,
        lift_pp=round((obs_k / n_flag - base_mean) * 100.0, 2) if n_flag else None,
        lift_ratio=round((obs_k / n_flag) / base_mean, 3) if (n_flag and base_mean > 0) else None,
        strata_detail=strata_detail[:30],
    )


def compute_fulfillment(mkt_rows, cl_rows, tracks, track_of, keymap, waves, calendar):
    ci = {d: i for i, d in enumerate(calendar)}
    last_idx = len(calendar) - 1
    # 映射 B 波段到 track
    wave_track = {}
    for w in waves:
        key = (w["anchor_date"], w["members"])
        kk = keymap.get(key)
        tid = track_of.get(kk) if kk else None
        wave_track[w["wave_id"]] = tid
        w["track_id"] = tid
    unmatched_waves = [w["wave_id"] for w in waves if not w["track_id"]]
    # 有效走出 B 波段（含成员集合；用于簇对象日的未来兑现判定）
    mkt_eff = sorted([dict(wave_id=w["wave_id"], climax_idx=ci[w["climax_date"]],
                           start_date=w["start_date"], climax_date=w["climax_date"],
                           track_id=w["track_id"], members=set(w["members"]),
                           known_wave_tags=w["known_wave_tags"])
                      for w in waves if w["effective"]], key=lambda x: x["climax_idx"])
    mkt_eff_idx = [x["climax_idx"] for x in mkt_eff]
    # 评估窗口：idx + HORIZON + CONFIRM_BUFFER <= last_idx
    def enough_window(idx):
        return idx + HORIZON <= last_idx - CONFIRM_BUFFER

    def n_bucket(n):
        if n <= 1:
            return "1"
        if n <= 3:
            return "2-3"
        if n <= 6:
            return "4-6"
        return "7+"

    # ---- 簇对象日 ----
    cl_obs = []
    excluded_future = 0
    flagged_raw = 0
    same_track_flag = 0
    for r in cl_rows:
        idx = r["idx"]
        t = r["date"]
        flag = r["stage"] in ("启动", "扩散")
        if flag:
            flagged_raw += 1
        win_ok = enough_window(idx)
        if not win_ok:
            if flag:
                excluded_future += 1
            continue
        tid = r["object_id"]
        mem = set(r.get("members") or [])
        lo = bisect_right(mkt_eff_idx, idx)
        hi = bisect_right(mkt_eff_idx, idx + HORIZON)
        fut = []
        for w in mkt_eff[lo:hi]:
            if not mem or not w["members"]:
                continue
            inter = len(mem & w["members"])
            if inter <= 0:
                continue
            # 兑现判定：当前簇与未来有效走出 B 波的成员池显著重叠（较小集合占比 >= OVERLAP_MIN）
            if inter / min(len(mem), len(w["members"])) >= OVERLAP_MIN:
                fut.append(w["wave_id"])
        outcome = bool(fut)
        if flag and outcome and any(w["wave_id"] in fut for w in mkt_eff[lo:hi] if w["track_id"] == tid):
            same_track_flag += 1
        cl_obs.append(dict(
            date=t, idx=idx, tid=tid, stage=r["stage"], flagged=flag, outcome=outcome,
            outcome_waves=fut[:10], n_limit_up=r["n_limit_up"], H=r["H"],
            year=t[:4], month=t[5:7], n_bucket=n_bucket(r["n_limit_up"]),
        ))
    cl_flag = [r for r in cl_obs if r["flagged"]]
    k_cl = sum(int(r["outcome"]) for r in cl_flag)
    n_cl = len(cl_flag)

    def cluster_report(rows_flag, rows_all, title):
        kk = sum(int(r["outcome"]) for r in rows_flag)
        nn = len(rows_flag)
        base = _stratified_baseline(rows_all, rows_flag,
                                    lambda r: (r["year"], r["month"], r["n_bucket"]))
        return dict(
            unit=title,
            flagged_evaluable=nn, outcome_count=kk,
            rate=round(kk / nn, 4) if nn else None,
            wilson_95=wilson(kk, nn),
            baseline=base,
        )
    by_stage = {}
    for st in ("启动", "扩散"):
        sub = [r for r in cl_obs if r["flagged"] and r["stage"] == st]
        kk = sum(int(r["outcome"]) for r in sub)
        nn = len(sub)
        base = _stratified_baseline(cl_obs, sub, lambda r: (r["year"], r["month"], r["n_bucket"]))
        by_stage[st] = dict(flagged_evaluable=nn, outcome_count=kk,
                            rate=round(kk / nn, 4) if nn else None, wilson_95=wilson(kk, nn),
                            baseline_rate=base["expected_baseline_rate"], lift_pp=base["lift_pp"],
                            empirical_p_one_sided_greater=base["empirical_p_one_sided_greater"])
    # episode 级：同一 track 观测序列中连续 flagged 的首日
    episodes = []
    by_t = defaultdict(list)
    for r in cl_obs:
        by_t[r["tid"]].append(r)
    total_track_obs = len(cl_rows)
    for tid, arr in by_t.items():
        arr.sort(key=lambda x: x["idx"])
        prev_flag = False
        for r in arr:
            if r["flagged"] and not prev_flag:
                episodes.append(r)
            prev_flag = r["flagged"]
    k_ep = sum(int(r["outcome"]) for r in episodes)
    n_ep = len(episodes)
    ep_base = _stratified_baseline(cl_obs, episodes, lambda r: (r["year"], r["month"], r["n_bucket"]))
    cl_report = dict(
        all_track_observations=total_track_obs,
        flagged_observations_before_exclusion=flagged_raw,
        excluded_insufficient_forward=excluded_future,
        evaluable_population=len(cl_obs),
        outcome_overlap_min=OVERLAP_MIN,
        same_track_outcome_diagnostic=same_track_flag,
        **cluster_report(cl_flag, cl_obs, "track-object-day：stage∈{启动,扩散} 的簇 track 观测日；outcome=未来120交易日内出现 climax 严格晚于该日、与该簇成员重叠（较小集合占比>=30%）的 B 有效走出波"),
        by_stage=by_stage,
        episode_level=dict(
            unit="episode：同一 track 连续 flagged 的首日",
            flagged_evaluable=n_ep, outcome_count=k_ep,
            rate=round(k_ep / n_ep, 4) if n_ep else None, wilson_95=wilson(k_ep, n_ep),
            baseline=ep_base,
        ),
        waves_mapped_to_track=sum(1 for w in waves if w["track_id"]),
        waves_unmatched_to_track=unmatched_waves,
        tracks_observed=len(by_t),
    )

    # ---- 市场整体 ----
    mkt_obs = []
    m_excl = 0
    m_flag_raw = 0
    for r in mkt_rows:
        idx = r["idx"]
        flag = r["stage"] in ("启动", "扩散")
        if flag:
            m_flag_raw += 1
        if not enough_window(idx):
            if flag:
                m_excl += 1
            continue
        lo = bisect_right(mkt_eff_idx, idx)
        hi = bisect_right(mkt_eff_idx, idx + HORIZON)
        fut = mkt_eff[lo:hi]
        mkt_obs.append(dict(date=r["date"], idx=idx, stage=r["stage"], flagged=flag,
                            outcome=bool(fut), outcome_waves=[x["wave_id"] for x in fut][:10],
                            year=r["date"][:4], month=r["date"][5:7], n_bucket="market",
                            n_limit_up=r["n_limit_up"], H=r["H"]))
    m_flag = [r for r in mkt_obs if r["flagged"]]
    k_m = sum(int(r["outcome"]) for r in m_flag)
    n_m = len(m_flag)
    m_base = _stratified_baseline(mkt_obs, m_flag, lambda r: (r["year"], r["month"]))
    m_by_stage = {}
    for st in ("启动", "扩散"):
        sub = [r for r in mkt_obs if r["flagged"] and r["stage"] == st]
        kk = sum(int(r["outcome"]) for r in sub)
        nn = len(sub)
        base = _stratified_baseline(mkt_obs, sub, lambda r: (r["year"], r["month"]))
        m_by_stage[st] = dict(flagged_evaluable=nn, outcome_count=kk,
                              rate=round(kk / nn, 4) if nn else None, wilson_95=wilson(kk, nn),
                              baseline_rate=base["expected_baseline_rate"], lift_pp=base["lift_pp"],
                              empirical_p_one_sided_greater=base["empirical_p_one_sided_greater"])
    market_report = dict(
        all_market_days=len(mkt_rows),
        flagged_days_before_exclusion=m_flag_raw,
        excluded_insufficient_forward=m_excl,
        evaluable_population=len(mkt_obs),
        unit="market-day：stage∈{启动,扩散} 的市场整体交易日；outcome=未来120交易日内任一 B 有效走出簇波（climax 严格晚于该日）",
        flagged_evaluable=n_m, outcome_count=k_m,
        rate=round(k_m / n_m, 4) if n_m else None,
        wilson_95=wilson(k_m, n_m),
        baseline=m_base,
        by_stage=m_by_stage,
    )
    return dict(
        parameters=dict(horizon_trading_days=HORIZON, confirm_buffer_trading_days=CONFIRM_BUFFER,
                        required_forward_window=HORIZON + CONFIRM_BUFFER,
                        exclusion_rule=f"obj_idx + {HORIZON} + {CONFIRM_BUFFER} > last_idx 的对象日不计入分母（右截断）",
                        outcome_definition="未来 horizon 交易日内（climax_idx 严格大于信号日）出现 B 波段 effective=True；簇要求该有效波成员集合与当前簇成员重叠（|交集|/min(|当前簇|,|波成员|) >= 30%），市场不要求成员匹配（任一有效波）；另给出簇 same_track 诊断计数",
                        baseline_draws=BASELINE_DRAWS, seed=SEED,
                        baseline_strata="簇：(年份, 月份, 簇规模桶 n_limit_up=[1,2-3,4-6,7+])；市场：(年份, 月份)"),
        cluster=cl_report,
        market=market_report,
    )


def write_replay_csv(mkt_rows, cl_rows, path: Path):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "object_type", "object_id", "cluster_idx", "track_age", "H", "lianban_count",
                    "n_limit_up", "levels", "is_climax", "prem_close_mean", "promote_rate", "bomb_rate",
                    "me_score", "me_label", "raw_stage", "prev_stage", "stage", "forced_correction",
                    "raw_illegal", "new_track"])
        for r in mkt_rows:
            w.writerow([r["date"], "market", "MARKET", "", "", r["H"], r["lianban_count"], r["n_limit_up"],
                        "", int(r.get("is_climax", False)), r["prem_close_mean"], r["promote_rate"],
                        r["bomb_rate"], r["me_score"], r["me_label"], r["raw_stage"], r["prev_stage"],
                        r["stage"], r["forced_correction"] or "", int(r["raw_illegal"]), int(r["new_track"])])
        for r in cl_rows:
            w.writerow([r["date"], "cluster", r["object_id"], r["cluster_idx"], r["track_age"], r["H"],
                        r["lianban_count"], r["n_limit_up"], r["levels"], int(r["is_climax"]),
                        r["prem_close_mean"], r["promote_rate"], r["bomb_rate"], r["me_score"],
                        r["me_label"], r["raw_stage"], r["prev_stage"], r["stage"],
                        r["forced_correction"] or "", int(r["raw_illegal"]), int(r["new_track"])])


def build_summary(mkt_rows, cl_rows, tracks, feed, day_audit, audit_checks, keymap, waves,
                  calendar, csv_mismatch):
    mkt_stage_counts = dict(Counter(r["stage"] for r in mkt_rows))
    cl_stage_counts = dict(Counter(r["stage"] for r in cl_rows))
    mkt_raw_counts = dict(Counter(r["raw_stage"] for r in mkt_rows))
    cl_raw_counts = dict(Counter(r["raw_stage"] for r in cl_rows))
    # 按年计数（便于展示与检查）
    mkt_by_year = {}
    for y in sorted({r["date"][:4] for r in mkt_rows}):
        arr = [r for r in mkt_rows if r["date"][:4] == y]
        mkt_by_year[y] = dict(days=len(arr), stages=dict(Counter(r["stage"] for r in arr)))
    cl_by_year = {}
    for y in sorted({r["date"][:4] for r in cl_rows}):
        arr = [r for r in cl_rows if r["date"][:4] == y]
        cl_by_year[y] = dict(observations=len(arr), stages=dict(Counter(r["stage"] for r in arr)))
    # 最新日快照
    latest_date = calendar[-1]
    latest_rows = [r for r in mkt_rows if r["date"] == latest_date] + [r for r in cl_rows if r["date"] == latest_date]
    # 精选示例日
    sample_dates = []
    for d in ("2015-06-12", "2020-07-09", "2024-10-08", latest_date):
        if d in set(calendar):
            sample_dates.append(d)
    # 去掉重复并确保有市场行
    sample_dates = list(dict.fromkeys(sample_dates))
    queries = []
    for d in sample_dates:
        q = query_from_rows(d, mkt_rows, cl_rows)
        if q:
            queries.append(q)
    return dict(
        market_stage_counts=mkt_stage_counts,
        market_raw_stage_counts=mkt_raw_counts,
        cluster_stage_counts=cl_stage_counts,
        cluster_raw_stage_counts=cl_raw_counts,
        market_by_year=mkt_by_year,
        cluster_by_year=cl_by_year,
        latest_date=latest_date,
        latest_market=[r for r in mkt_rows if r["date"] == latest_date][0] if any(r["date"] == latest_date for r in mkt_rows) else None,
        latest_cluster_count=sum(1 for r in cl_rows if r["date"] == latest_date),
        sample_queries=queries,
        tracks_total=len({r["object_id"] for r in cl_rows}),
        cluster_rows=len(cl_rows),
        market_rows=len(mkt_rows),
        csv_feature_mismatch_rows=csv_mismatch,
        causal_audit=audit_checks,
        day_level_future_violations=feed.violations,
        day_level_max_accessed=feed.max_accessed,
        day_level_access_count=feed.access_count,
        day_level_audit_all_true=all(x["max_accessed_le_asof"] for x in day_audit),
    )


def query_from_rows(date: str, mkt_rows, cl_rows):
    m = [r for r in mkt_rows if r["date"] == date]
    if not m:
        return None
    mr = m[0]
    cs = [r for r in cl_rows if r["date"] == date]
    def slim(r):
        return dict(
            object_type=r["object_type"], object_id=r["object_id"],
            cluster_idx=r.get("cluster_idx"), track_age=r.get("track_age"),
            stage=r["stage"], raw_stage=r["raw_stage"], prev_stage=r["prev_stage"],
            forced_correction=r.get("forced_correction"),
            evidence=dict(
                tier_height_H=r["H"], lianban_count=r["lianban_count"], limit_up_count=r["n_limit_up"],
                is_climax=r.get("is_climax", False),
                money_effect=dict(prem_close_mean=r["prem_close_mean"], promote_rate=r["promote_rate"],
                                  bomb_rate=r["bomb_rate"], me_score=r["me_score"], me_label=r["me_label"]),
            ),
        )
    return dict(date=date, market=slim(mr), clusters=[slim(r) for r in cs])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None)
    ap.add_argument("--replay", action="store_true")
    args = ap.parse_args()
    out_json = OUT_DIR / "s4_stage.json"
    replay_csv = DATA_DIR / "s4_stage_replay.csv"
    if args.date and not args.replay:
        if not replay_csv.exists():
            print("replay CSV 不存在，请先运行 python scripts/s4_stage.py --replay", file=sys.stderr)
            sys.exit(1)
        rows = list(csv.DictReader(replay_csv.open(encoding="utf-8")))
        mkt = [r for r in rows if r["object_type"] == "market"]
        for r in mkt:
            r["H"] = fnum(r["H"]) or 0; r["lianban_count"] = fnum(r["lianban_count"]) or 0
            r["n_limit_up"] = fnum(r["n_limit_up"]) or 0; r["me_score"] = int(float(r["me_score"] or 0))
            r["prem_close_mean"] = fnum(r["prem_close_mean"]); r["promote_rate"] = fnum(r["promote_rate"]); r["bomb_rate"] = fnum(r["bomb_rate"])
            r["cluster_idx"] = None; r["track_age"] = None
            r["is_climax"] = bool(int(float(r["is_climax"] or 0)))
        cl = []
        for r in rows:
            if r["object_type"] != "cluster":
                continue
            r["H"] = int(float(r["H"])); r["lianban_count"] = int(float(r["lianban_count"])); r["n_limit_up"] = int(float(r["n_limit_up"]))
            r["me_score"] = int(float(r["me_score"] or 0)); r["cluster_idx"] = int(float(r["cluster_idx"] or 0))
            r["track_age"] = int(float(r["track_age"] or 0))
            r["prem_close_mean"] = fnum(r["prem_close_mean"]); r["promote_rate"] = fnum(r["promote_rate"]); r["bomb_rate"] = fnum(r["bomb_rate"])
            r["is_climax"] = bool(int(float(r["is_climax"] or 0)))
            cl.append(r)
        mkt_by = {r["date"]: r for r in mkt}
        cl_by = defaultdict(list)
        for r in cl:
            cl_by[r["date"]].append(r)
        res = query_from_rows(args.date, list(mkt_by.values()), cl)
        if res is None:
            print(json.dumps(dict(error=f"{args.date} 不在交易日历/回放中"), ensure_ascii=False, indent=1))
        else:
            print(json.dumps(res, ensure_ascii=False, indent=1))
        return

    t0 = time.time()
    calendar, market_by_date, events_by_date, clusters_by_date, keymap, waves = load_inputs()
    # ---------- 全量回放 ----------
    feed = CausalFeed(market_by_date, events_by_date, clusters_by_date)
    rep = replay(feed, calendar)
    if feed.violations > 0:
        raise RuntimeError(f"CausalFeed violations={feed.violations}")
    mkt_rows, cl_rows = rep["market"], rep["clusters"]
    print(f"full replay done mkt={len(mkt_rows)} cl={len(cl_rows)} tracks={len(rep['tracks'])} "
          f"feed_violations={feed.violations} csv_mismatch={rep['csv_mismatch']} elapsed={time.time()-t0:.1f}s", flush=True)
    write_replay_csv(mkt_rows, cl_rows, replay_csv)
    audit_mkt = _transition_audit(mkt_rows, "market")
    audit_cl = _transition_audit(cl_rows, "cluster")
    fulfillment = compute_fulfillment(mkt_rows, cl_rows, rep["tracks"], rep["track_of"], keymap, waves, calendar)

    # ---------- 因果审计：截断回放比对（仅用 <= 抽样日数据） ----------
    cand_audit_dates = []
    for d in ("2015-06-12", "2020-07-09", "2024-10-08", calendar[-1]):
        if d in set(calendar):
            cand_audit_dates.append(d)
    audit_checks = []
    full_mkt_by = {r["date"]: r for r in mkt_rows}
    full_cl_by_date = defaultdict(list)
    for r in cl_rows:
        full_cl_by_date[r["date"]].append(r)
    for d in cand_audit_dates:
        t1 = time.time()
        # 新 feed：只允许读取 <= d；从 2010-01-04 重放到 d
        feed2 = CausalFeed(market_by_date, events_by_date, clusters_by_date)
        rep2 = replay(feed2, calendar, end_date=d)
        m2 = [r for r in rep2["market"] if r["date"] == d]
        c2 = [r for r in rep2["clusters"] if r["date"] == d]
        m1 = [full_mkt_by[d]] if d in full_mkt_by else []
        c1 = full_cl_by_date.get(d, [])
        def key_of(r):
            return (r["object_type"], r["object_id"], r.get("cluster_idx"), r["stage"], r["raw_stage"],
                    r["H"], r["lianban_count"], r["n_limit_up"], r["me_score"], r.get("is_climax", False))
        same_m = len(m1) == len(m2) and all(key_of(a) == key_of(b) for a, b in zip(m1, m2))
        same_c = len(c1) == len(c2) and all(key_of(a) == key_of(b) for a, b in zip(
            sorted(c1, key=lambda x: (x["object_id"], x.get("cluster_idx") or 0)),
            sorted(c2, key=lambda x: (x["object_id"], x.get("cluster_idx") or 0))))
        audit_checks.append(dict(
            date=d, market_match=same_m, clusters_match=same_c,
            full_market_count=len(m1), trunc_market_count=len(m2),
            full_cluster_count=len(c1), trunc_cluster_count=len(c2),
            trunc_feed_violations=feed2.violations,
            trunc_max_accessed=feed2.max_accessed,
            trunc_evaluated_clusters=len(c2),
            elapsed_sec=round(time.time() - t1, 2),
        ))
        print(f" audit cutoff {d}: market_match={same_m} clusters_match={same_c} "
              f"violations={feed2.violations} elapsed={time.time()-t1:.1f}s", flush=True)

    summary = build_summary(mkt_rows, cl_rows, rep["tracks"], feed, rep["day_audit"], audit_checks,
                            keymap, waves, calendar, rep["csv_mismatch"])
    # 市场日频紧凑序列（HTML 图表/明细）
    market_daily = [[r["date"], r["stage"], r["raw_stage"], r["H"], r["lianban_count"], r["n_limit_up"],
                     r["prem_close_mean"], r["promote_rate"], r["bomb_rate"], r["me_score"]]
                    for r in mkt_rows]
    # 已知 5 波段在阶段回放里是否有覆盖（诊断）
    known_map = {}
    for w in waves:
        for tag in w["known_wave_tags"]:
            st_at = None
            for r in cl_rows:
                if r["object_id"] == w["track_id"] and r["date"] in (w["anchor_date"], w["climax_date"]):
                    st_at = r["stage"]
                    break
            known_map.setdefault(tag, []).append(dict(
                wave_id=w["wave_id"], track_id=w["track_id"],
                anchor_date=w["anchor_date"], climax_date=w["climax_date"], stage_at_anchor=st_at))
    out = dict(
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        scope="S4 point-in-time 阶段判定器（市场整体 + 滚动共现簇 track）逐日回放与兑现率",
        definitions=dict(
            stages="未启动 / 启动 / 扩散 / 高潮 / 衰退（5 阶段）",
            evidence_axes="梯队高度 H、连板家数 LB、赚钱效应三项（prem_close_mean>=0 / promote_rate>=20% / bomb_rate<=30%；me_score 0-3，缺失不计分）",
            market_rules=MARKET_RULES_TEXT,
            cluster_rules=CLUSTER_RULES_TEXT,
            allowed_transitions={k: sorted(v) for k, v in ALLOWED.items()},
            state_machine="每日先算 raw_stage（独立特征阈值），再用 prev_stage 限制到合法迁移；非法 raw 跳变计数并用一步桥接/降级（forced_correction），最终迁移非法=0",
            tracking=f"滚动簇按成员 Jaccard>={MATCH_JACCARD} 贪心匹配前 {MATCH_GAP} 交易日内活跃 track；超过 {MATCH_GAP} 交易日无匹配则失效；新 track 初始 prev=未启动",
            causal="所有特征只用 <= 当日数据；CausalFeed 在每日 as_of 下拒绝未来日期；截断回放比对 0 差异",
            fulfillment="信号日 stage∈{启动,扩散}；后来达到有效走出=未来 horizon=120 交易日内（climax 严格晚于信号日）出现 B 波段 effective=True（沿用 C1∧C2∧C3）；簇要求与当前簇成员重叠（较小集合占比>=30%），市场为任一有效波；右截断排除 idx+120+40>last；Wilson 95%；按(year,month[,簇规模桶])分层随机同分布基线",
            labels="阶段输出与迁移/因果审计=PIT 可用；兑现率与有效走出（事后确认）相关结论=事后描述",
        ),
        transition_audit=dict(market=audit_mkt, cluster=audit_cl),
        fulfillment=fulfillment,
        summary=summary,
        known_wave_stage=known_map,
        latest=dict(market=summary["latest_market"],
                    clusters=[query_from_rows(calendar[-1], mkt_rows, cl_rows)["clusters"][i]
                              for i in range(min(10, len(query_from_rows(calendar[-1], mkt_rows, cl_rows)["clusters"])))]
                    if query_from_rows(calendar[-1], mkt_rows, cl_rows) else None),
        market_daily=market_daily,
        files=dict(replay_csv=str(replay_csv.name), summary_json="s4_stage.json"),
    )
    out_json.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", out_json, out_json.stat().st_size, "bytes; replay", replay_csv, replay_csv.stat().st_size, "bytes")
    print("market stages:", summary["market_stage_counts"], "raw:", summary["market_raw_stage_counts"])
    print("cluster stages:", summary["cluster_stage_counts"], "raw:", summary["cluster_raw_stage_counts"])
    print("transition final illegal mkt/cl:", audit_mkt["final_illegal_count"], audit_cl["final_illegal_count"],
          "raw illegal mkt/cl:", audit_mkt["raw_illegal_count"], audit_cl["raw_illegal_count"])
    fc = fulfillment["cluster"]; fm = fulfillment["market"]
    print("fulfillment cluster:", fc["flagged_evaluable"], fc["outcome_count"], fc["rate"], fc["wilson_95"],
          "base", fc["baseline"]["expected_baseline_rate"], "p", fc["baseline"]["empirical_p_one_sided_greater"])
    print("fulfillment market:", fm["flagged_evaluable"], fm["outcome_count"], fm["rate"], fm["wilson_95"],
          "base", fm["baseline"]["expected_baseline_rate"], "p", fm["baseline"]["empirical_p_one_sided_greater"])
    print("elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
