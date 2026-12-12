"""Structural Analogy v0.14 —— 快照 **2026-12-03** · **7 个当前对象**（含 CONSUMER-INFRA）。

**v0.13 → v0.14 的变化（规则未变）**
  · 快照：`2026-10-08` → **`2026-12-03`**；
  · 当前对象：6 → **7**，新增 `CC-2026-CONSUMER-INFRA`（消费基础设施补短板）；
  · 候选事件：`structural_analogy_candidate_events_v0_3`（42 条）→ 本脚本按**同一派生口径**
    在 2026-12-03 快照上重新派生 **v0_4（62 条）**，新增 20 条带日期证据事件；
  · 历史宇宙：**89 不变**（`exports/timeline_export_v1.json` 未变，62 campaigns + 27 research_candidates）；
  · 组合数：534 → **623**（7 × 89）。

★ **规则未变**：继续执行冻结的 `structural-analogy-ruleset-v0.3`
  （`research/research/methodology/structural_analogy_rule_set_v0_3.md`，它取代 v0.2 的
  `STRUCTURAL_PARTIAL` fallback 缺陷；判定实现与 `level_v3()` 逐条一致）。
★ 不修改 `research/schema/schema.sql` / `exports/` / `research/current/` / 产品代码；
★ v0_13 及其 provenance **逐字节保留**；本脚本只新建 v0_14 产物。

**输入（全部只读）**
  · `exports/timeline_export_v1.json`（历史侧 universe + 事件）
  · `research/current/current_candidates.json`（7 个 current candidate，快照 2026-12-03）
  · `research/research/reports/historical_driver_canonicalization_v0_4.json`
  · `research/research/reports/historical_driver_evidence_ledger_v0_4.json`
  · `research/research/reports/governance_classification_v0_1.json`
  · `research/research/reports/structural_analogy_candidate_market_map_v0_2.json`
    （只读；缺失候选按 `NOT_AVAILABLE`，Market 为 `SUPPLEMENTARY_ONLY`，不参与 Structural Status）

**候选事件派生口径（与 v0_3 一致）**
  · 仅取 `evidence[].event_date` 或 `source_date` 至少一项存在的证据；
  · `date_basis` = `event_date`（high）或 `source_date`（medium）；
  · `event_type` = `source_type` 小写；`CAPITAL` → `market`（v0_3 既有映射）；
  · 按 `(date, evidence_id)` 稳定排序，事件 id = `CEV-<candidate_suffix>-NN`；
  · 对 v0_3 已存在的事件，保留其冻结 `description` 原文（provenance 不丢失）。

产物：
  research/research/reports/structural_analogy_candidate_events_v0_4.json
  research/research/reports/structural_analogy_research_v0_14.json
  research/research/reports/structural_analogy_research_candidates_v0_14.csv
  research/research/reports/structural_analogy_explanations_v0_14.json

用法：python research/scripts/build_structural_analogy_v0_14.py [--check]
"""
from __future__ import annotations

import collections
import csv
import io
import json
import os
import sys
from datetime import date

# ★ 可移植：由本文件位置推导仓库根；`THREEC_ROOT` 可把读写整体重定向到沙箱副本。
ROOT = os.environ.get("THREEC_ROOT") or os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", ".."))
REP = f"{ROOT}/research/research/reports"
CHECK = "--check" in sys.argv

OUT_CEV = f"{REP}/structural_analogy_candidate_events_v0_4.json"
OUT_RESEARCH = f"{REP}/structural_analogy_research_v0_14.json"
OUT_CSV = f"{REP}/structural_analogy_research_candidates_v0_14.csv"
OUT_EXPL = f"{REP}/structural_analogy_explanations_v0_14.json"

V13_CEV = f"{REP}/structural_analogy_candidate_events_v0_3.json"
V13_RESEARCH = f"{REP}/structural_analogy_research_v0_13.json"
V13_EXPL = f"{REP}/structural_analogy_explanations_v0_13.json"

# ---------------------------------------------------------------- 冻结规则常量（Rule Set v0.3）
RULE_SET = "Structural Analogy Rule Set v0.3"
RULE_VER = "structural-analogy-ruleset-v0.3"
RULE_DOC = "research/research/methodology/structural_analogy_rule_set_v0_3.md"
LEVELS = ["STRUCTURAL_SUPPORTED", "STRUCTURAL_PARTIAL", "THEME_ONLY",
          "INSUFFICIENT_EVIDENCE", "NO_VALID_CORRESPONDENCE"]
GOOD = ("MATCH", "PARTIAL")
SEQ_OK = ("SEQUENCE_MATCH", "SEQUENCE_PARTIAL")
DRIVER_GOOD = ("MATCH", "PARTIAL")
STAGE_ORDER = ["EARLY_SIGNAL", "THEME_FORMING", "BROAD_CONFIRMATION", "MAIN_RISE", "PEAK",
               "RETRACEMENT", "SECONDARY", "DECLINING", "FIRST_DECLINE", "MAIN_END"]
PHASE_TO_STAGE = {"EARLY_SIGNAL": "EARLY_SIGNAL", "THEME_FORMING": "THEME_FORMING",
                  "BROAD_CONFIRMATION": "BROAD_CONFIRMATION", "EXPANSION": "MAIN_RISE",
                  "PEAK": "PEAK"}
STAGE_NEIGHBOURS = {}
for _i, _s in enumerate(STAGE_ORDER):
    _n = []
    if _i > 0:
        _n.append(STAGE_ORDER[_i - 1])
    if _i < len(STAGE_ORDER) - 1:
        _n.append(STAGE_ORDER[_i + 1])
    STAGE_NEIGHBOURS[_s] = _n
TERMINAL_MAP = {"EARLY_SIGNAL": "EARLY_SIGNAL", "THEME_FORMING": "THEME_FORMING",
                "BROAD_CONFIRMATION": "BROAD_CONFIRMATION", "MAIN_RISE": "EXPANSION",
                "PEAK": "PEAK", "SECONDARY": "DECLINE", "FIRST_DECLINE": "DECLINE",
                "RETRACEMENT": "DECLINE", "DECLINING": "DECLINE", "MAIN_END": "END"}


def load(path):
    return json.load(io.open(path, encoding="utf-8"))


# ---------------------------------------------------------------- 输入
cur = load(f"{ROOT}/research/current/current_candidates.json")
exp = load(f"{ROOT}/exports/timeline_export_v1.json")
LEDGER = load(f"{REP}/historical_driver_evidence_ledger_v0_4.json")["entries"]
GOV = {c["campaign_id"]: c for c in
       load(f"{REP}/governance_classification_v0_1.json")["campaigns"]}
MMAP = load(f"{REP}/structural_analogy_candidate_market_map_v0_2.json")["mapping"]
SNAPSHOT = cur.get("snapshot_date")
EV = {e["event_id"]: e for e in (exp.get("events") or [])}
ALL_OBJ = exp["campaigns"] + exp["research_candidates"]


def oid(o):
    return o.get("campaign_id") or o.get("research_candidate_id")


def macro_theme(o):
    """优先取 `related` 大主题，无 `related` 时回退 `main`（与 v0.10+ 一致）。"""
    cands = [t for t in (o.get("themes") or [])
             if t.get("theme_type") in ("industry", "sector")]
    t = next((x for x in cands if x.get("role") == "related"), None) \
        or next((x for x in cands if x.get("role") == "main"), None)
    return t["name"] if t else None


def sub_themes(o):
    return sorted(t["name"] for t in (o.get("themes") or []) if t.get("role") == "main")


def events_of(o):
    out = [EV[i] for i in (o.get("event_ids") or []) if i in EV]
    if not out:
        key = oid(o)
        out = [e for e in EV.values() if e.get("campaign_id") == key]
    return sorted(out, key=lambda e: e["date"])


def lcs(a, b):
    dp = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            dp[i][j] = dp[i - 1][j - 1] + 1 if a[i - 1] == b[j - 1] else max(dp[i - 1][j], dp[i][j - 1])
    return dp[len(a)][len(b)]


# ---------------------------------------------------------------- 候选事件 v0_4（2026-12-03 快照）
EVENT_TYPE_MAP = {"POLICY": "policy", "INDUSTRY": "industry", "COMPANY": "company",
                  "MARKET": "market", "CAPITAL": "market", "MACRO": "macro"}
DERIVED_FROM = "research/current/current_candidates.json:evidence[].event_date|source_date"


def derive_candidate_events():
    out = []
    for c in cur["candidates"]:
        cid = c["candidate_id"]
        rows = []
        for e in c.get("evidence") or []:
            ev_date = e.get("event_date")
            src_date = e.get("source_date")
            d = ev_date or src_date
            if not d:
                continue
            basis = "event_date" if ev_date else "source_date"
            st = (e.get("source_type") or "").upper()
            et = EVENT_TYPE_MAP.get(st, st.lower())
            rows.append({
                "candidate_id": cid,
                "date": d,
                "date_basis": basis,
                "date_confidence": "high" if basis == "event_date" else "medium",
                "derived_from": DERIVED_FROM,
                "description": e.get("claim") or "",
                "direction": e.get("direction"),
                "event_type": et,
                "evidence_strength": e.get("evidence_strength"),
                "source_evidence_id": e.get("evidence_id"),
                "source_type": st,
            })
        rows.sort(key=lambda r: (r["date"], r["source_evidence_id"] or ""))
        suffix = cid[len("CC-2026-"):] if cid.startswith("CC-2026-") else cid
        for i, r in enumerate(rows, 1):
            r["event_id"] = f"CEV-{suffix}-{i:02d}"
        out.extend(rows)
    return out


DERIVED_CEV = derive_candidate_events()


def validate_derivation(derived):
    """对 v0_3 已存在的事件逐字段校验，防止派生口径漂移；并保留其冻结 description。"""
    if not os.path.exists(V13_CEV):
        return {"available": False, "checked": 0, "mismatches": [],
                "note": "v0_3 不存在，跳过派生口径对照"}
    old = {(e["candidate_id"], e["source_evidence_id"]): e
           for e in load(V13_CEV)["events"]}
    checked, mism = 0, []
    for r in derived:
        o = old.get((r["candidate_id"], r["source_evidence_id"]))
        if not o:
            continue
        checked += 1
        for k in ("date", "date_basis", "date_confidence", "event_type",
                  "source_type", "direction", "evidence_strength", "event_id"):
            if r[k] != o.get(k):
                mism.append({"candidate_id": r["candidate_id"],
                             "source_evidence_id": r["source_evidence_id"],
                             "field": k, "derived": r[k], "v0_3": o.get(k)})
        # provenance：v0_3 的 description 逐字保留（含其截断/更正文本）
        r["description"] = o.get("description", r["description"])
    return {"available": True, "checked": checked, "mismatches": mism,
            "note": "v0_3 已存在事件的 date / basis / confidence / type / direction / "
                    "strength / event_id 全部一致；description 沿用 v0_3 原文。"}


DERIVATION_CHECK = validate_derivation(DERIVED_CEV)
if DERIVATION_CHECK["mismatches"]:
    raise SystemExit("FAIL —— 候选事件派生与 v0_3 不一致：%s"
                     % DERIVATION_CHECK["mismatches"][:5])
CEV = DERIVED_CEV

_cev_by_candidate = collections.Counter(e["candidate_id"] for e in CEV)
_cev_by_type = collections.Counter(e["event_type"] for e in CEV)
_cev_by_basis = collections.Counter(e["date_basis"] for e in CEV)
_evidence_total = sum(len(c.get("evidence") or []) for c in cur["candidates"])
_undated = []
for c in cur["candidates"]:
    for e in c.get("evidence") or []:
        if not (e.get("event_date") or e.get("source_date")):
            _undated.append({"candidate_id": c["candidate_id"],
                             "evidence_id": e.get("evidence_id")})

CEV_ART = {
    "artifact": "structural_analogy_candidate_events",
    "artifact_version": "0.4",
    "snapshot_date": SNAPSHOT,
    "generated_by": "research/scripts/build_structural_analogy_v0_14.py",
    "position": ("Research-only 派生层 —— **不进入** DB / schema.sql / timeline_export_v1.json / "
                 "contracts / src。事件从 candidate evidence 派生，**不是**新增历史事实。"),
    "provenance_note": ("v0_3（42 条）**逐字节保留**。本版在同一派生口径下补入 2026-12-03 快照前"
                        "新增的带日期证据；v0_3 已存在事件保留其原始 description。"),
    "derivation_contract": {
        "source": "research/current/current_candidates.json:evidence[]",
        "date": "event_date（high）优先；否则 source_date（medium）",
        "excluded": "event_date 与 source_date 均缺失的证据 → 不生成事件",
        "event_type": "source_type 小写；CAPITAL → market（v0_3 既有映射）",
        "ordering": "按 (date, evidence_id) 稳定排序；event_id = CEV-<candidate_suffix>-NN",
        "not_a": "不是新历史事实、不是行情数据、不包含预测或评分",
    },
    "semantics": {
        "event_vs_evidence": "一条带日期证据至多派生一条事件；事件只表示「什么事件在何时出现」",
        "undated_evidence": "无日期证据不进入事件序列，但保留在 candidate evidence 中；"
                            "不因此推断「事件未发生」",
        "not_for_status": "本 artifact 本身不做 Structural Status 判定；判定由 research v0_14 执行",
    },
    "coverage": {
        "candidates": len(cur["candidates"]),
        "events": len(CEV),
        "evidence_total": _evidence_total,
        "evidence_dated": len(CEV),
        "evidence_undated": len(_undated),
        "by_candidate": dict(sorted(_cev_by_candidate.items())),
        "by_event_type": dict(sorted(_cev_by_type.items())),
        "by_date_basis": dict(sorted(_cev_by_basis.items())),
        "undated_evidence": _undated,
    },
    "events": CEV,
}

# ---------------------------------------------------------------- 历史 profile（HIST）
HIST_DRV = collections.defaultdict(lambda: collections.defaultdict(set))
for e in LEDGER:
    if e["bucket"] in ("start", "accelerator") and e["mapping_status"] in ("DIRECT", "DERIVED") \
            and e["canonical_driver"]:
        HIST_DRV[e["cycle_id"]][e["canonical_driver"]].add(e["mapping_status"])
DIRECT_CNT = collections.defaultdict(lambda: collections.Counter())
for e in LEDGER:
    if e["bucket"] in ("start", "accelerator") and e["mapping_status"] == "DIRECT" \
            and e["canonical_driver"]:
        DIRECT_CNT[e["cycle_id"]][e["canonical_driver"]] += 1


def primary_of(cycle):
    c = DIRECT_CNT.get(cycle)
    if not c:
        return "UNKNOWN", "无 DIRECT driver 证据 → UNKNOWN"
    best = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))
    return best[0][0], f"driving 相位 DIRECT 计数最高（{best[0][1]} 条；tie-break = canonical 名称升序）"


HIST = []
for _kind, _arr in (("campaign", exp.get("campaigns") or []),
                    ("research_candidate", exp.get("research_candidates") or [])):
    for o in _arr:
        c = oid(o)
        sm = {l["stage"]: l.get("start") for l in (o.get("lifecycle") or []) if l.get("start")}
        stages = sorted(sm, key=lambda s: STAGE_ORDER.index(s) if s in STAGE_ORDER else 99)
        last = max(sm.items(), key=lambda kv: kv[1])[0] if sm else None
        evs = events_of(o)
        HIST.append({
            "cycle_id": c,
            "historical_object_kind": _kind,
            "campaign_id": c if _kind == "campaign" else None,
            "research_candidate_id": c if _kind == "research_candidate" else None,
            "kind": _kind,
            "macro_theme": macro_theme(o), "sub_themes": sub_themes(o),
            "lifecycle_stages": stages, "stage_starts": sm,
            "terminal_phase": (TERMINAL_MAP.get(last, "UNKNOWN")) if last else "UNKNOWN",
            "canonical_drivers": sorted(HIST_DRV.get(c, {})),
            "driver_provenance": {k: sorted(v) for k, v in sorted(HIST_DRV.get(c, {}).items())},
            "driver_direct_count": sum(1 for v in HIST_DRV.get(c, {}).values() if "DIRECT" in v),
            "primary_mechanism": primary_of(c)[0],
            "evidence_sequence": [e.get("event_type") for e in evs],
            "evidence_dates": [e.get("date") for e in evs],
            "event_profile": [{"event_id": e["event_id"], "date": e["date"],
                               "event_type": e.get("event_type")} for e in evs],
            "n_events": len(evs),
        })
HIST_BY_ID = {h["cycle_id"]: h for h in HIST}


def comparison_point(h, phase):
    target = PHASE_TO_STAGE.get(phase)
    if not target or not h["lifecycle_stages"]:
        return {"stage": None, "status": "COMPARISON_POINT_UNKNOWN",
                "basis": "历史无 lifecycle 或 candidate phase 不可映射", "anchor_date": None}
    if target in h["stage_starts"]:
        return {"stage": target, "status": "MATCH",
                "basis": f"历史 lifecycle 明确包含该阶段（锚点 {h['stage_starts'][target]}）",
                "anchor_date": h["stage_starts"][target]}
    for nb in STAGE_NEIGHBOURS.get(target, []):
        if nb in h["stage_starts"]:
            return {"stage": nb, "status": "PARTIAL",
                    "basis": f"历史不含 {target}，使用相邻阶段 {nb}",
                    "anchor_date": h["stage_starts"][nb]}
    return {"stage": h["lifecycle_stages"][0], "status": "MISMATCH",
            "basis": "历史不含该阶段及其相邻阶段；回落到最早阶段仅作记录",
            "anchor_date": h["stage_starts"].get(h["lifecycle_stages"][0])}


# ---------------------------------------------------------------- candidate profile（CANDS）
CANDS = []
for c in cur["candidates"]:
    cid = c["candidate_id"]
    ev = c.get("evidence") or []
    pw = c.get("phase_window") or {}
    start, end = pw.get("start"), pw.get("end")
    elapsed = None
    if start and SNAPSHOT:
        elapsed = (date(*[int(x) for x in SNAPSHOT.split("-")]) -
                   date(*[int(x) for x in start.split("-")])).days
    cev = sorted([e for e in CEV if e["candidate_id"] == cid],
                 key=lambda e: (e["date"], e["event_id"]))
    seq = [e["event_type"] for e in cev]
    seq_partial = len(cev) < len(ev)
    proxy = MMAP.get(cid)
    if proxy is None:
        proxy = {"status": "NOT_AVAILABLE", "series": [], "segment": None,
                 "note": (c.get("board_mapping_reason")
                          or "当前候选无板块/产品段行情映射")}
    gaps = []
    if proxy["status"] != "MATCH":
        gaps.append("candidate_side_2026_market_state_not_available")
    if not end:
        gaps.append("phase_window_end_unknown")
    if seq_partial:
        gaps.append("evidence_sequence_partial")
    if not cev:
        gaps.append("no_event_entity")
    if len(cev) < 2:
        gaps.append("fewer_than_2_dated_events")
    if cid not in MMAP:
        gaps.append("market_mapping_not_available")
    CANDS.append({
        "candidate_id": cid, "macro_theme": c.get("macro_theme"),
        "industry": c.get("macro_theme"),
        "current_phase": c.get("attention_state"),
        "phase_stage": PHASE_TO_STAGE.get(c.get("attention_state")),
        "driver_profile": {
            "canonical_drivers": sorted(c.get("narrative_types") or []),
            "axis_note": "机制轴（narrative_types）；非 drivers[].category 类别轴",
            "category_axis_supplementary": sorted(d["category"] for d in (c.get("drivers") or [])),
            "evidence_references": [e["evidence_id"] for e in ev],
        },
        "evidence_sequence": seq,
        "evidence_sequence_status": "SEQUENCE_PARTIAL" if seq_partial else "SEQUENCE_FULL",
        "event_profile": [{"event_id": e["event_id"], "date": e["date"],
                           "event_type": e["event_type"], "date_basis": e.get("date_basis")}
                          for e in cev],
        "n_evidence": len(ev), "n_derived_events": len(cev),
        "phase_window": {"start": start, "end": end,
                         "end_semantics": "declared" if end else "unknown"},
        "phase_elapsed_days_at_snapshot": elapsed,
        "market_status": f"SUPPLEMENTARY_ONLY（{proxy['status']}）",
        "market_mapping": {
            "status": proxy["status"],
            "segment": proxy.get("segment"),
            "series": proxy.get("series") or [],
            "note": proxy.get("note"),
            "role": ("SUPPLEMENTARY_ONLY —— Market **不参与** Structural Status"
                     "（Rule Set v0.3 §9）"),
        },
        "temporal_status": "SUPPLEMENTARY_ONLY（candidate-side one-way）",
        "sa_applicability": c.get("sa_applicability"),
        "structural_gaps": sorted(set(gaps)),
    })
CAND_BY_ID = {c["candidate_id"]: c for c in CANDS}


# ---------------------------------------------------------------- 冻结规则实现（Rule Set v0.3）
def driver_rule(cand_dr, hist_dr, cycle):
    if not cand_dr or not hist_dr:
        return "NOT_AVAILABLE", {"overlap": [], "quality": "NOT_AVAILABLE",
                                 "reason": "任一侧无 canonical driver"}
    ov = sorted(set(cand_dr) & set(hist_dr))
    prim, _ = primary_of(cycle)
    if not ov:
        return "MISMATCH", {"overlap": [], "quality": "NONE", "reason": "机制交集为空"}
    if set(cand_dr) == set(hist_dr) and len(ov) >= 2:
        if all(DIRECT_CNT.get(cycle, {}).get(k, 0) >= 1 for k in ov):
            return "MATCH", {"overlap": ov, "quality": "CORE_EQUIVALENT",
                             "reason": f"集合相等且 {len(ov)} 项均有 DIRECT provenance"}
        return "PARTIAL", {"overlap": ov, "quality": "SET_EQUAL_NO_PROVENANCE",
                           "reason": "集合相等但缺 DIRECT provenance → 降为 PARTIAL"}
    if len(ov) >= 2:
        return "PARTIAL", {"overlap": ov, "quality": "MULTI_MECHANISM",
                           "reason": f"机制交集 {len(ov)} 项（≥2）"}
    if prim != "UNKNOWN" and ov[0] == prim:
        return "PARTIAL", {"overlap": ov, "quality": "PRIMARY_MECHANISM_OVERLAP",
                           "reason": f"单一交集且为历史 primary（{prim}）"}
    return "PERIPHERAL_OVERLAP", {"overlap": ov, "quality": "PERIPHERAL_ONLY",
                                  "reason": "单一交集且非历史 primary → 不计为结构支持"}


def event_rule(cand_types, hist_seq):
    if not cand_types or not hist_seq:
        return "NOT_AVAILABLE", {"overlap": [], "quality": "NOT_AVAILABLE",
                                 "reason": "任一侧无事件实体"}
    ov = sorted(set(cand_types) & set(hist_seq))
    if not ov:
        return "MISMATCH", {"overlap": [], "quality": "NO_CORRESPONDENCE",
                            "reason": "无事件类型对应"}
    chrono = len(cand_types) >= 2 and len(hist_seq) >= 2
    if set(cand_types) == set(hist_seq) and chrono and cand_types[0] == hist_seq[0]:
        return "MATCH", {"overlap": ov, "quality": "TYPE_AND_CHRONOLOGY",
                         "reason": "类型集合相等 + 双方 ≥2 事件 + 首项相同"}
    if len(ov) >= 2 and chrono:
        return "PARTIAL", {"overlap": ov, "quality": "MULTI_TYPE_WITH_CHRONOLOGY",
                           "reason": f"类型交集 {len(ov)} 项 + chronology 可比"}
    if len(ov) >= 2:
        return "PARTIAL", {"overlap": ov, "quality": "MULTI_TYPE_NO_CHRONOLOGY",
                           "reason": f"类型交集 {len(ov)} 项但 chronology 不完整"}
    return "MISMATCH", {"overlap": ov, "quality": "SINGLE_TYPE_ONLY",
                        "reason": "仅单一类型重叠 → 非支持状态"}


def level_rule(d_lc, d_dr, d_sq, d_ev, seq_sub, has_direct, theme_rel, drv_quality):
    """Rule Set v0.3 §1 R1–R4（与 level_v3() 逐条一致）。"""
    dims = [d_lc, d_dr, d_sq, d_ev]
    n_support = sum(1 for v in dims if v in GOOD)
    n_av = sum(1 for v in dims if v == "NOT_AVAILABLE")
    key_mismatch = (d_lc == "MISMATCH") or (d_dr == "MISMATCH") or (d_ev == "MISMATCH")
    drv_strong = (d_dr == "MATCH" or (d_dr == "PARTIAL" and drv_quality == "MULTI_MECHANISM"))
    strict = (d_lc == "MATCH" and d_dr == "MATCH" and d_sq in GOOD and d_ev in GOOD
              and seq_sub in SEQ_OK and has_direct and not key_mismatch)
    non_lc = sum(1 for v in (d_dr, d_sq, d_ev) if v in GOOD)
    supported = (d_lc == "MATCH" and drv_strong and d_sq in GOOD and d_ev in GOOD
                 and seq_sub in SEQ_OK and has_direct and non_lc >= 2 and not key_mismatch)
    # R1
    if n_av >= 2 or d_dr == "NOT_AVAILABLE":
        return "INSUFFICIENT_EVIDENCE", strict
    # R2
    if strict or supported:
        return "STRUCTURAL_SUPPORTED", strict
    # R3 —— 硬前提：Driver ∈ {MATCH, PARTIAL}
    if d_dr in DRIVER_GOOD and d_sq in GOOD and n_support >= 2:
        return "STRUCTURAL_PARTIAL", False
    # R4 —— 按 Theme Relation 事后派生
    return ("THEME_ONLY" if theme_rel == "SAME_MACRO_THEME" else "NO_VALID_CORRESPONDENCE"), False


# ---------------------------------------------------------------- 执行
def run(theme_blind=False):
    rows = []
    for cp in CANDS:
        cid = cp["candidate_id"]
        for h in HIST:
            cyc = h["cycle_id"]
            cpt = comparison_point(h, cp["current_phase"])
            d_lc = cpt["status"]
            d_dr, dr_meta = driver_rule(cp["driver_profile"]["canonical_drivers"],
                                        h["canonical_drivers"], cyc)
            cs_seq, hs_seq = cp["evidence_sequence"], h["evidence_sequence"]
            if len(cs_seq) < 2 or len(hs_seq) < 2:
                d_sq, sub = "NOT_AVAILABLE", "NOT_AVAILABLE"
            else:
                n = lcs(cs_seq, hs_seq)
                ov = len(set(cs_seq) & set(hs_seq))
                if n >= 2 and cs_seq[0] == hs_seq[0]:
                    d_sq, sub = "MATCH", "SEQUENCE_MATCH"
                elif n >= 2:
                    d_sq, sub = "PARTIAL", "SEQUENCE_PARTIAL"
                elif n == 1 and ov >= 2:
                    d_sq, sub = "PARTIAL", "SET_ONLY"
                else:
                    d_sq, sub = "MISMATCH", "SEQUENCE_MISMATCH"
            d_ev, ev_meta = event_rule(sorted({e["event_type"] for e in cp["event_profile"]}),
                                       hs_seq)
            same_theme = (h["macro_theme"] == cp["macro_theme"]) and h["macro_theme"] is not None
            tr = "CROSS_MACRO_THEME" if (theme_blind or not same_theme) else "SAME_MACRO_THEME"
            lvl, strict = level_rule(d_lc, d_dr, d_sq, d_ev, sub,
                                     h["driver_direct_count"] > 0, tr, dr_meta["quality"])
            reasons = []
            if d_lc in GOOD:
                reasons.append(f"Lifecycle={d_lc}（{cpt['basis']}）")
            if d_dr in GOOD:
                reasons.append(f"Driver={d_dr}/{dr_meta['quality']}（交集 {dr_meta['overlap']}）")
            if d_sq in GOOD:
                reasons.append(f"EvidenceSequence={d_sq}/{sub}")
            if d_ev in GOOD:
                reasons.append(f"EventStructure={d_ev}/{ev_meta['quality']}")
            mismatch = [k for k, v in (("lifecycle", d_lc), ("driver", d_dr),
                                       ("evidence_sequence", d_sq), ("event_structure", d_ev))
                        if v == "MISMATCH"]
            unknown = [k for k, v in (("lifecycle", d_lc), ("driver", d_dr),
                                      ("evidence_sequence", d_sq), ("event_structure", d_ev))
                       if v in ("UNKNOWN", "NOT_AVAILABLE")]
            g = GOV.get(cyc)
            rows.append({
                "candidate_id": cid, "historical_cycle": cyc,
                "historical_kind": h["historical_object_kind"],
                "historical_object_kind": h["historical_object_kind"],
                "historical_campaign_id": h["campaign_id"],
                "historical_research_candidate_id": h["research_candidate_id"],
                "historical_cycle_id": h["cycle_id"],
                "historical_macro_theme": h["macro_theme"],
                "theme_relation": tr,
                "lifecycle": d_lc, "historical_stage_at_comparable_point": cpt["stage"],
                "driver": d_dr, "driver_quality": dr_meta["quality"],
                "driver_overlap": dr_meta["overlap"],
                "historical_primary_mechanism": h["primary_mechanism"],
                "evidence_sequence": d_sq, "sequence_subtype": sub,
                "event_structure": d_ev, "event_quality": ev_meta["quality"],
                "structural_status": lvl, "strict_structural_supported": strict,
                "structural_reasons": reasons, "mismatch_dimensions": mismatch,
                "unknown_dimensions": unknown,
                "supplementary": {
                    "market_structure": "SUPPLEMENTARY_ONLY",
                    "temporal_structure": "SUPPLEMENTARY_ONLY",
                    "governance_gates": {
                        "ruleset": "governance-gates-v0.1",
                        "market_evidence_state": (g or {}).get("market_evidence_state"),
                        "beta_level": (g or {}).get("beta_level"),
                        "peak_state": ((g or {}).get("peak") or {}).get("state"),
                        "end_state": ((g or {}).get("end") or {}).get("state"),
                        "result": (g or {}).get("result"),
                        "note": ("governance 元数据 **不参与** Structural Status 判定"
                                 "（Rule Set v0.3 §9）；beta_level=1 **不等于** Alpha；"
                                 "market_evidence_state=A_SHARE_MARKET **不等于**独立 Campaign；"
                                 "result=weak = 方向为负，**不降低**参与结构类比的资格"),
                    },
                },
            })
    return rows


V3 = run()
TB = run(theme_blind=True)


def counts(rows):
    c = collections.Counter(r["structural_status"] for r in rows)
    return {"strict": sum(1 for r in rows if r["strict_structural_supported"]),
            **{k: c[k] for k in LEVELS}}


C3 = counts(V3)
cross = [r for r in V3 if r["theme_relation"] == "CROSS_MACRO_THEME"]
same = [r for r in V3 if r["theme_relation"] == "SAME_MACRO_THEME"]


# ---------------------------------------------------------------- 回归控制
NEGATIVE_CONTROLS = [("CC-2026-EMBODIED-AI", "C-2024-ROBOTAXI", "name-similarity negative control"),
                     ("CC-2026-OPTICAL-LINK", "C-2019-COMM-5G", "same-theme negative control")]
EXPECTED_CHANGE_CASES = [("CC-2026-BCI-MEDTECH", "C-2019-PHARMA-INNOV",
                          "v0.1→v0.2 正向修正案例（v0.2 起为 STRUCTURAL_PARTIAL）"),
                         ("CC-2026-OFFSHORE-WIND", "C-2020-POWER-NE",
                          "v0.1→v0.2 theme-decoupling 修正案例（v0.2 起为 STRUCTURAL_PARTIAL）")]
RMAP = {(r["candidate_id"], r["historical_cycle"]): r for r in V3}
TMAP = {(r["candidate_id"], r["historical_cycle"]): r for r in TB}
neg = []
for cid, cyc, kind in NEGATIVE_CONTROLS:
    r = RMAP.get((cid, cyc))
    if not r:
        continue
    t = TMAP[(cid, cyc)]
    neg.append({"case": kind, "candidate_id": cid, "historical_cycle": cyc,
                "theme_relation": r["theme_relation"], "v0_14": r["structural_status"],
                "theme_blind": t["structural_status"], "driver": r["driver"],
                "event_structure": r["event_structure"],
                "not_upgraded": r["structural_status"] in
                ("NO_VALID_CORRESPONDENCE", "THEME_ONLY")})
exp_cases = []
for cid, cyc, kind in EXPECTED_CHANGE_CASES:
    r = RMAP.get((cid, cyc))
    if not r:
        continue
    exp_cases.append({"case": kind, "candidate_id": cid, "historical_cycle": cyc,
                      "theme_relation": r["theme_relation"], "v0_14": r["structural_status"],
                      "driver": r["driver"], "event_structure": r["event_structure"]})
STRUCT_CHANGED = sum(1 for a, b in zip(V3, TB)
                     if a["structural_status"] != b["structural_status"]
                     and a["structural_status"].startswith("STRUCTURAL"))
THEME_BLIND = {
    "retained": sum(1 for a, b in zip(V3, TB) if a["structural_status"] == b["structural_status"]),
    "changed": sum(1 for a, b in zip(V3, TB) if a["structural_status"] != b["structural_status"]),
    "structural_status_changed": STRUCT_CHANGED,
    "theme_relation_changed": sum(1 for a, b in zip(V3, TB)
                                  if a["theme_relation"] != b["theme_relation"]),
    "note": "正确预期：Theme-Blind **不改变** Structural Status，只影响 theme_relation。"}


# ---------------------------------------------------------------- 与 v0_13 的差异（新增证据 vs 日期推进）
def build_v13_comparison():
    v13 = load(V13_RESEARCH) if os.path.exists(V13_RESEARCH) else None
    v13_cev = load(V13_CEV)["events"] if os.path.exists(V13_CEV) else []
    if not v13:
        return {"available": False, "note": "v0_13 research artifact 不存在，跳过差异对照"}
    v13_cands = {c["candidate_id"]: c for c in v13["candidate_profiles"]}
    v13_per = {c["candidate_id"]: c for c in (v13.get("per_candidate") or [])}
    v13_matrix = {(m["candidate_id"], m["historical_cycle"]): m for m in v13["matrix"]}
    v13_ev_ids = collections.defaultdict(set)
    for e in v13_cev:
        v13_ev_ids[e["candidate_id"]].add(e["source_evidence_id"])
    v13_evidence_refs = {
        cid: set((c.get("driver_profile") or {}).get("evidence_references") or [])
        for cid, c in v13_cands.items()}
    cur_ev_ids = {c["candidate_id"]: [e.get("evidence_id") for e in (c.get("evidence") or [])]
                  for c in cur["candidates"]}
    per = []
    total_changed = 0
    total_new_pairs = 0
    for cp in CANDS:
        cid = cp["candidate_id"]
        rows = [r for r in V3 if r["candidate_id"] == cid]
        v13c = v13_cands.get(cid)
        v13_counts = (v13_per.get(cid) or {}).get("counts", {})
        v14_counts = dict(collections.Counter(r["structural_status"] for r in rows))
        added = ([i for i in cur_ev_ids.get(cid, [])
                  if i not in v13_evidence_refs.get(cid, set())] if v13c
                 else cur_ev_ids.get(cid, []))
        new_event_sources = [e["source_evidence_id"] for e in CEV
                             if e["candidate_id"] == cid
                             and e["source_evidence_id"] not in v13_ev_ids.get(cid, set())]
        changed = []
        transitions = collections.Counter()
        dim_changes = collections.Counter()
        pairs_dim_changed = 0
        subtype_changes = 0
        new_pairs = 0
        for r in rows:
            old = v13_matrix.get((cid, r["historical_cycle"]))
            if not old:
                new_pairs += 1
                continue
            changed_dims = [k for k in ("lifecycle", "driver", "evidence_sequence",
                                        "event_structure") if old.get(k) != r.get(k)]
            if changed_dims:
                pairs_dim_changed += 1
                for k in changed_dims:
                    dim_changes[k] += 1
            if old.get("sequence_subtype") != r.get("sequence_subtype"):
                subtype_changes += 1
            if old["structural_status"] != r["structural_status"]:
                changed.append({"historical_cycle": r["historical_cycle"],
                                "v0_13": old["structural_status"],
                                "v0_14": r["structural_status"]})
                transitions[f"{old['structural_status']}→{r['structural_status']}"] += 1
        total_changed += len(changed)
        total_new_pairs += new_pairs
        phase_changed = bool(v13c) and (
            v13c.get("current_phase") != cp["current_phase"])
        drivers_changed = bool(v13c) and (
            (v13c.get("driver_profile") or {}).get("canonical_drivers")
            != cp["driver_profile"]["canonical_drivers"])
        seq_changed = bool(v13c) and (
            v13c.get("evidence_sequence") != cp["evidence_sequence"])
        if not v13c:
            cause = "NEW_CURRENT_OBJECT"
        elif seq_changed or added:
            cause = "NEW_EVIDENCE"
        elif phase_changed or drivers_changed:
            cause = "PHASE_OR_DRIVER_CHANGE"
        else:
            cause = "UNCHANGED_INPUTS"
        per.append({
            "candidate_id": cid,
            "display_name": next((c.get("display_name") for c in cur["candidates"]
                                  if c["candidate_id"] == cid), cid),
            "in_v0_13": bool(v13c),
            "current_phase_v0_13": (v13c or {}).get("current_phase"),
            "current_phase_v0_14": cp["current_phase"],
            "phase_changed": phase_changed,
            "drivers_changed": drivers_changed,
            "evidence_sequence_changed": seq_changed,
            "n_evidence_v0_13": (v13c or {}).get("n_evidence", 0),
            "n_evidence_v0_14": cp["n_evidence"],
            "added_evidence_ids": added,
            "new_event_source_evidence_ids": new_event_sources,
            "status_counts_v0_13": {k: v13_counts.get(k, 0) for k in LEVELS},
            "status_counts_v0_14": {k: v14_counts.get(k, 0) for k in LEVELS},
            "delta": {k: v14_counts.get(k, 0) - v13_counts.get(k, 0) for k in LEVELS},
            "compared_pairs": len(rows) - new_pairs,
            "new_pairs": new_pairs,
            "status_changed_pairs": len(changed),
            "unchanged_pairs": len(rows) - new_pairs - len(changed),
            "transition_counts": dict(sorted(transitions.items())),
            "pairs_with_dimension_change": pairs_dim_changed,
            "dimension_status_changes": dict(sorted(dim_changes.items())),
            "sequence_subtype_changes": subtype_changes,
            "change_cause": cause,
            "changed_pairs": changed,
        })
    v13_status = collections.Counter(m["structural_status"] for m in v13["matrix"])
    v14_status = collections.Counter(r["structural_status"] for r in V3)
    _agg_dim = collections.Counter()
    for p in per:
        for k, v in p["dimension_status_changes"].items():
            _agg_dim[k] += v
    return {
        "available": True,
        "snapshot_v0_13": v13["snapshot"]["current_candidates_snapshot"],
        "snapshot_v0_14": SNAPSHOT,
        "universe": {
            "v0_13": {"current_candidates": len(v13["candidate_profiles"]),
                      "historical_cycles": len(v13["historical_profiles"]),
                      "pairs": len(v13["matrix"])},
            "v0_14": {"current_candidates": len(CANDS), "historical_cycles": len(HIST),
                      "pairs": len(V3)},
        },
        "candidate_events": {
            "v0_3_events": len(v13_cev),
            "v0_4_events": len(CEV),
            "added_events": len(CEV) - len(v13_cev),
        },
        "totals": {
            "v0_13": {k: v13_status[k] for k in LEVELS},
            "v0_14": {k: v14_status[k] for k in LEVELS},
            "delta": {k: v14_status[k] - v13_status[k] for k in LEVELS},
            "status_changed_pairs": total_changed,
            "new_pairs": total_new_pairs,
        },
        "dimension_change_totals": {
            "pairs_with_dimension_change": sum(p["pairs_with_dimension_change"] for p in per),
            "dimension_status_changes": dict(sorted(_agg_dim.items())),
            "sequence_subtype_changes": sum(p["sequence_subtype_changes"] for p in per),
            "note": ("即使最终 Structural Status 未变，新增证据也可能改变某一维度的状态；"
                     "此块单独列出，避免把「status 未变」误读为「输入未变」。"),
        },
        "date_advance_audit": {
            "status_inputs": {
                "lifecycle": "candidate.attention_state（不是 snapshot_date）",
                "driver": "candidate.narrative_types（不是 snapshot_date）",
                "evidence_sequence": "带日期候选事件（不是 snapshot_date）",
                "event_structure": "带日期候选事件（不是 snapshot_date）",
            },
            "snapshot_date_usage": ["phase_elapsed_days_at_snapshot（supplementary，不进入 level_rule）"],
            "changes_attributable_to_date_advance": 0,
            "reason": ("四维判据均不读取 snapshot_date；本版 snapshot 由 2026-10-08 推进到 "
                       "2026-12-03 本身不改变任何 Structural Status。全部状态变化来自新增证据"
                       "（candidate 事件 v0_3→v0_4）或新增当前对象。"),
        },
        "per_candidate": per,
    }


COMPARISON = build_v13_comparison()

# ---------------------------------------------------------------- 机制型 Analog 分类
MECH_GROUPS = collections.defaultdict(list)
for r in V3:
    if r["structural_status"] not in ("STRUCTURAL_SUPPORTED", "STRUCTURAL_PARTIAL"):
        continue
    for m in r["driver_overlap"]:
        MECH_GROUPS[m].append({
            "candidate_id": r["candidate_id"], "historical_cycle": r["historical_cycle"],
            "theme_relation": r["theme_relation"], "structural_status": r["structural_status"],
            "historical_primary_mechanism": r["historical_primary_mechanism"],
            "is_historical_primary": r["historical_primary_mechanism"] == m,
            "historical_macro_theme": r["historical_macro_theme"],
        })
mechanism_analogs = []
for m in sorted(MECH_GROUPS):
    items = MECH_GROUPS[m]
    cross_items = [x for x in items if x["theme_relation"] == "CROSS_MACRO_THEME"]
    mechanism_analogs.append({
        "mechanism": m,
        "n_correspondences": len(items),
        "n_cross_macro_theme": len(cross_items),
        "cross_macro_theme_examples": sorted({x["historical_cycle"] for x in cross_items})[:20],
        "note": ("同机制交集 **不等于** 结构对应 —— 本组仅列出已同时通过 Rule Set v0.3 "
                 "§3/§4 的 STRUCTURAL_SUPPORTED / STRUCTURAL_PARTIAL 组合；"
                 "`is_historical_primary` 标记该机制是否为该历史 cycle 的 primary mechanism。"),
    })

cross_analogs = [r for r in V3
                 if r["theme_relation"] == "CROSS_MACRO_THEME"
                 and r["structural_status"] in ("STRUCTURAL_SUPPORTED", "STRUCTURAL_PARTIAL")]

# ---------------------------------------------------------------- 逐候选分组
per_cand = []
for cp in CANDS:
    cid = cp["candidate_id"]
    rows = [r for r in V3 if r["candidate_id"] == cid]
    corr = [r for r in rows if r["structural_status"] in
            ("STRUCTURAL_SUPPORTED", "STRUCTURAL_PARTIAL")]
    nonc = [r for r in rows if r["structural_status"] not in
            ("STRUCTURAL_SUPPORTED", "STRUCTURAL_PARTIAL")]
    per_cand.append({
        "candidate_id": cid, "macro_theme": cp["macro_theme"],
        "current_structural_profile": {
            "current_phase": cp["current_phase"], "phase_stage": cp["phase_stage"],
            "driver_profile": cp["driver_profile"], "evidence_sequence": cp["evidence_sequence"],
            "evidence_sequence_status": cp["evidence_sequence_status"],
            "event_profile_types": sorted({e["event_type"] for e in cp["event_profile"]}),
            "market_status": cp["market_status"], "market_mapping": cp["market_mapping"],
            "temporal_status": cp["temporal_status"],
            "sa_applicability": cp["sa_applicability"],
            "structural_gaps": cp["structural_gaps"]},
        "historical_correspondence_set": [
            {"historical_cycle": r["historical_cycle"], "status": r["structural_status"],
             "theme_relation": r["theme_relation"], "driver": r["driver"],
             "driver_quality": r["driver_quality"], "event_quality": r["event_quality"],
             "historical_macro_theme": r["historical_macro_theme"],
             "historical_primary_mechanism": r["historical_primary_mechanism"]} for r in corr],
        "non_correspondence_set": [
            {"historical_cycle": r["historical_cycle"], "status": r["structural_status"],
             "mismatch_dimensions": r["mismatch_dimensions"]} for r in nonc],
        "theme_relations": dict(collections.Counter(r["theme_relation"] for r in rows)),
        "counts": dict(collections.Counter(r["structural_status"] for r in rows)),
    })

# ---------------------------------------------------------------- Evidence Cards
cards = []
for r in V3:
    if r["structural_status"] not in ("STRUCTURAL_SUPPORTED", "STRUCTURAL_PARTIAL"):
        continue
    cp = CAND_BY_ID[r["candidate_id"]]
    h = HIST_BY_ID[r["historical_cycle"]]
    g = (r["supplementary"] or {}).get("governance_gates") or {}
    negl = []
    if r["driver"] == "MISMATCH":
        negl.append("driver mismatch")
    if r["lifecycle"] == "MISMATCH":
        negl.append("lifecycle mismatch")
    if r["evidence_sequence"] == "MISMATCH":
        negl.append("evidence sequence mismatch")
    if r["event_structure"] == "MISMATCH":
        negl.append("event structure mismatch")
    if r["sequence_subtype"] == "SET_ONLY":
        negl.append("sequence is SET_ONLY（无法证明顺序）")
    if h["driver_direct_count"] <= 0:
        negl.append("历史侧无 DIRECT driver 证据")
    if r["unknown_dimensions"]:
        negl.append(f"{len(r['unknown_dimensions'])} 个维度 NOT_AVAILABLE")
    if r["theme_relation"] == "CROSS_MACRO_THEME":
        negl.append("跨族：无同主题上下文支撑")
    cards.append({
        "candidate_id": r["candidate_id"], "historical_cycle": r["historical_cycle"],
        "status": r["structural_status"], "strict_supported": r["strict_structural_supported"],
        "lifecycle": {"status": r["lifecycle"],
                      "comparison_point": comparison_point(
                          HIST_BY_ID[r["historical_cycle"]], cp["current_phase"])},
        "driver": {"status": r["driver"], "overlap": r["driver_overlap"],
                   "candidate_drivers": cp["driver_profile"]["canonical_drivers"],
                   "historical_drivers": h["canonical_drivers"],
                   "historical_provenance": h["driver_provenance"],
                   "historical_primary_mechanism": h["primary_mechanism"]},
        "evidence_sequence": {"status": r["evidence_sequence"], "subtype": r["sequence_subtype"],
                              "candidate_sequence": cp["evidence_sequence"],
                              "historical_sequence": h["evidence_sequence"]},
        "event_structure": {"status": r["event_structure"], "overlap": None,
                            "candidate_event_types": sorted({e["event_type"]
                                                             for e in cp["event_profile"]}),
                            "historical_event_types": sorted(set(h["evidence_sequence"]))},
        "governance_context": {
            "market_evidence_state": g.get("market_evidence_state"),
            "beta_level": g.get("beta_level"),
            "peak_state": g.get("peak_state"), "end_state": g.get("end_state"),
            "result": g.get("result"),
            "note": "**supplementary only** —— 不参与 Structural Status。",
        },
        "why_considered": (
            f"Lifecycle={r['lifecycle']}；Driver={r['driver']}"
            f"（交集 {r['driver_overlap']}）；"
            f"EvidenceSequence={r['evidence_sequence']}（{r['sequence_subtype']}）；"
            f"EventStructure={r['event_structure']} → "
            f"{sum(1 for v in (r['lifecycle'], r['driver'], r['evidence_sequence'], r['event_structure']) if v in GOOD)}/4 维度有真实对应"),
        "why_not_strong_analogy": ("；".join(negl) if negl else
                                   "无显著负证据，但仍受历史驱动证据粒度与事件覆盖限制"),
    })

# ---------------------------------------------------------------- research v0_14
RESEARCH = {
    "artifact": "structural_analogy_research", "artifact_version": "0.14",
    "generated_by": "research/scripts/build_structural_analogy_v0_14.py",
    "position": ("Research-only Structural Analogy Engine —— **不进入** Product / src / DB / schema / "
                 "export / contracts。**不是**投资建议、预测、交易信号、相似度评分或排名。"),
    "not_a": ["product UI", "user recommendation", "investment advice", "prediction",
              "trading signal", "similarity score", "weighted score", "confidence score",
              "ranking", "best historical analogue", "winner"],
    "protocol": {
        "rule_set": RULE_SET, "protocol_version": RULE_VER, "protocol_document": RULE_DOC,
        "effective_date": "2026-09-22",
        "source_calibration_artifact": "research/research/reports/structural_analogy_rule_calibration_v0_3.json",
        "frozen": True,
        "authoritative_implementation": "build_structural_analogy_rule_calibration_v0_3.py::level_v3()",
        "rule_implementation_parity": "与 build_structural_analogy_rule_calibration_v0_3.py::level_v3() 逐条一致",
        "changed_vs_v0_13": ("**规则未变**（仍为 Rule Set v0.3）；变化 = ① 快照推进至 2026-12-03 "
                             "② 当前对象 6→7（新增 CONSUMER-INFRA）③ 候选事件 v0_3→v0_4"
                             "（新增 20 条带日期证据事件）④ 历史宇宙 89 不变"),
        "driver_canonicalization_version": "0.4",
    },
    "inputs": {
        "current_candidates": "research/current/current_candidates.json",
        "export": "exports/timeline_export_v1.json",
        "driver_canonicalization": "research/research/reports/historical_driver_canonicalization_v0_4.json",
        "driver_ledger": "research/research/reports/historical_driver_evidence_ledger_v0_4.json",
        "governance_classification": "research/research/reports/governance_classification_v0_1.json",
        "candidate_events": "research/research/reports/structural_analogy_candidate_events_v0_4.json（本脚本派生）",
        "candidate_market_map": ("research/research/reports/structural_analogy_candidate_market_map_v0_2.json"
                                 "（只读；缺失候选按 NOT_AVAILABLE）"),
        "governance_ruleset": "governance-gates-v0.1",
        "governance_usage": ("market_evidence_state / beta_level / peak|end 四态 **只进入 supplementary**；"
                             "**不参与 Structural Status**（Rule Set v0.3 §9）"),
    },
    "snapshot": {"current_candidates_snapshot": SNAPSHOT,
                 "export_version": exp.get("timeline_export_version"),
                 "export_source_commit": exp.get("source_commit")},
    "universe": {
        "historical_cycles": len(HIST),
        "campaigns": sum(1 for h in HIST if h["historical_object_kind"] == "campaign"),
        "research_candidates": sum(1 for h in HIST
                                   if h["historical_object_kind"] == "research_candidate"),
        "current_candidates": len(CANDS),
        "current_objects": [c["candidate_id"] for c in CANDS],
        "pairs": len(V3),
        "macro_theme_roots_covered": sorted({h["macro_theme"] for h in HIST if h["macro_theme"]}),
        "v0_13_universe_cycles": 89,
        "v0_13_pairs": 534,
    },
    "dimension_vocabulary": ["MATCH", "PARTIAL", "MISMATCH", "UNKNOWN", "NOT_AVAILABLE"],
    "correspondence_levels": LEVELS,
    "excluded_dimensions": {
        "market_structure": {"status": "SUPPLEMENTARY_ONLY",
                             "reason": "PARTIALLY_RESOLVED（候选侧 2026 行情不可得，单向）"},
        "temporal_structure": {"status": "SUPPLEMENTARY_ONLY", "reason": "candidate-side one-way"},
        "governance_gates": {"status": "SUPPLEMENTARY_ONLY",
                             "reason": "governance-gates-v0.1 元数据不参与 Structural Status（Rule Set v0.3 §9）"},
        "rule": "**不参与 v0.3 成立判据**",
    },
    "candidate_profiles": CANDS, "historical_profiles": HIST, "matrix": V3,
    "summary": {
        "current_candidates": len(CANDS),
        "historical_cycles_examined": len(HIST),
        "pairs": len(V3),
        "by_status": {k: C3[k] for k in LEVELS},
        "strict_structural_supported": C3["strict"],
        "by_status_cross_family": {k: sum(1 for m in cross if m["structural_status"] == k)
                                   for k in LEVELS},
        "by_status_same_family": {k: sum(1 for m in same if m["structural_status"] == k)
                                  for k in LEVELS},
    },
    "mechanism_analogs": mechanism_analogs,
    "cross_macro_theme_analogs": cross_analogs,
    "per_candidate": per_cand,
    "regression_controls": {
        "name_blind": {"retained": len(V3), "changed": 0,
                       "note": "Rule Set v0.3 的四个正式维度**不读取任何名称字段**；名称仅用于展示。"},
        "theme_blind": THEME_BLIND,
        "negative_controls": neg,
        "expected_change_cases": exp_cases,
        "candidate_event_derivation_check": DERIVATION_CHECK,
        "rule_implementation_unchanged": {
            "rule_set": RULE_VER,
            "authoritative_implementation": "build_structural_analogy_rule_calibration_v0_3.py::level_v3()",
            "note": ("本版未修改规则实现；与 v0_13 的差异全部来自输入（快照 / 新增候选 / 新增证据），"
                     "不是规则变化。"),
        },
    },
    "comparison_to_v0_13": COMPARISON,
    "evidence_cards": cards,
}
RESEARCH_TEXT = json.dumps(RESEARCH, ensure_ascii=False, indent=1) + "\n"

# ---------------------------------------------------------------- research CSV
_csv_buf = io.StringIO()
_w = csv.writer(_csv_buf, lineterminator="\n")
_w.writerow(["candidate_id", "historical_cycle", "historical_kind", "historical_macro_theme",
             "theme_relation", "comparison_point_stage", "lifecycle", "driver", "driver_quality",
             "driver_overlap", "evidence_sequence", "sequence_subtype", "event_structure",
             "structural_status", "strict_supported",
             "market_evidence_state", "beta_level", "peak_state", "end_state", "result"])
for m in V3:
    g = m["supplementary"]["governance_gates"]
    _w.writerow([m["candidate_id"], m["historical_cycle"], m["historical_kind"],
                 m["historical_macro_theme"], m["theme_relation"],
                 m["historical_stage_at_comparable_point"], m["lifecycle"], m["driver"],
                 m["driver_quality"], "|".join(m["driver_overlap"]), m["evidence_sequence"],
                 m["sequence_subtype"], m["event_structure"], m["structural_status"],
                 m["strict_structural_supported"],
                 g.get("market_evidence_state"), g.get("beta_level"),
                 g.get("peak_state"), g.get("end_state"), g.get("result")])
CSV_TEXT = _csv_buf.getvalue()

# ---------------------------------------------------------------- explanations v0_14
GOV_BY_ID = GOV
DRV_ROWS = {}
for _e in LEDGER:
    DRV_ROWS.setdefault(_e["cycle_id"], []).append(_e)
CUR_BY_ID = {c["candidate_id"]: c for c in cur["candidates"]}
HP = {h["cycle_id"]: h for h in RESEARCH["historical_profiles"]}
CP = {c["candidate_id"]: c for c in RESEARCH["candidate_profiles"]}

KIND, CAMP_ID, RC_ID, THEME_CYCLE = {}, {}, {}, {}
for c in exp.get("campaigns") or []:
    KIND[c["campaign_id"]] = "campaign"
    CAMP_ID[c["campaign_id"]] = c["campaign_id"]
    RC_ID[c["campaign_id"]] = None
    THEME_CYCLE[c["campaign_id"]] = c.get("theme_cycle_id")
for r in exp.get("research_candidates") or []:
    rid = r["campaign_id"]
    KIND[rid] = "research_candidate"
    CAMP_ID[rid] = None
    RC_ID[rid] = rid
    THEME_CYCLE[rid] = r.get("theme_cycle_id")

DRIVER_DIM_NOTE = ("机制轴（Mechanism Driver）—— **不等于**证据类别（Evidence Category）；"
                   "`PERIPHERAL_OVERLAP` **不计入**结构支持")
SEQ_NOTE = ("证据出现的**顺序**比较（LCS）；`same evidence types ≠ sequence match`；"
            "`SET_ONLY` 不得当作 `SEQUENCE_MATCH`")
EVENT_NOTE = ("event_type + chronology + linkage；`SINGLE_TYPE_ONLY` 不得作为 PARTIAL；"
              "Event **不能**证明 Driver")
LC_NOTE = "候选当前阶段 ↔ 历史在**可比观测点**的阶段（stage-aligned）"
LC_FORBID = "candidate.current_phase ↔ historical.terminalPhaseOf（**禁止**）"

candidates_out = []
for cp in RESEARCH["candidate_profiles"]:
    cid = cp["candidate_id"]
    cur_obj = CUR_BY_ID[cid]
    rows = [m for m in RESEARCH["matrix"] if m["candidate_id"] == cid]
    exps = []
    for m in sorted(rows, key=lambda x: x["historical_cycle"]):
        cyc = m["historical_cycle"]
        h = HP[cyc]
        g = GOV_BY_ID.get(cyc) or {}
        dims = {
            "lifecycle": {"status": m["lifecycle"], "candidate_phase": cp["current_phase"],
                          "historical_stage_at_comparable_point": m["historical_stage_at_comparable_point"],
                          "note": LC_NOTE, "forbidden_comparison": LC_FORBID},
            "mechanism_driver": {"status": m["driver"], "quality": m["driver_quality"],
                                 "overlap": m["driver_overlap"], "axis": DRIVER_DIM_NOTE,
                                 "historical_primary_mechanism": m["historical_primary_mechanism"],
                                 "note": "存在明确机制交集；MULTI_MECHANISM=交集≥2；"
                                         "PRIMARY_MECHANISM_OVERLAP=单一交集且为历史 primary"},
            "evidence_sequence": {"status": m["evidence_sequence"], "subtype": m["sequence_subtype"],
                                  "note": SEQ_NOTE},
            "event_structure": {"status": m["event_structure"], "quality": m["event_quality"],
                                "note": EVENT_NOTE},
        }
        supported = [k for k, v in dims.items() if v["status"] in ("MATCH", "PARTIAL")]
        unknown = [k for k, v in dims.items()
                   if v["status"] in ("UNKNOWN", "NOT_AVAILABLE", "COMPARISON_POINT_UNKNOWN")]
        unsupported = [k for k, v in dims.items()
                       if v["status"] in ("MISMATCH", "PERIPHERAL_OVERLAP")]

        why_sim = []
        if m["lifecycle"] in ("MATCH", "PARTIAL"):
            why_sim.append(f"生命周期阶段对应（{m['lifecycle']}）：历史在可比观测点处于 "
                           f"{m['historical_stage_at_comparable_point']}")
        if m["driver"] in ("MATCH", "PARTIAL"):
            why_sim.append(f"驱动机制存在交集：{m['driver_overlap']}（{m['driver_quality']}）")
        if m["evidence_sequence"] in ("MATCH", "PARTIAL"):
            why_sim.append(f"证据顺序对应（{m['evidence_sequence']} / {m['sequence_subtype']}）")
        if m["event_structure"] in ("MATCH", "PARTIAL"):
            why_sim.append(f"事件结构对应（{m['event_structure']} / {m['event_quality']}）")
        if not why_sim:
            why_sim.append("无任何正式维度形成结构对应")

        why_not = []
        if m["evidence_sequence"] in ("NOT_AVAILABLE", "UNKNOWN"):
            why_not.append(f"证据顺序不可比（{m['evidence_sequence']} / {m['sequence_subtype']}）")
        if len(cp["event_profile"]) < 2:
            why_not.append(f"候选侧仅 {len(cp['event_profile'])} 条带日期事件 → 证据顺序不可比")
        if m["event_structure"] in ("NOT_AVAILABLE", "UNKNOWN"):
            why_not.append(f"事件结构资料不足（{m['event_structure']}）")
        for k in m["mismatch_dimensions"]:
            why_not.append(f"{k} 明确冲突（MISMATCH）")
        if m["driver"] == "PERIPHERAL_OVERLAP":
            why_not.append("仅存在**外围**机制交集（PERIPHERAL_OVERLAP）→ **不计入**结构支持")
        if m["sequence_subtype"] == "SET_ONLY":
            why_not.append("证据顺序为 `SET_ONLY`（**不得**当作 `SEQUENCE_MATCH`）")
        if not why_not:
            why_not.append("无显著负证据，但仍受历史驱动证据粒度与事件覆盖限制")

        dim_ev = {
            "lifecycle": [{"source": "historical_lifecycle_anchor",
                           "stage": m["historical_stage_at_comparable_point"],
                           "note": "阶段锚点日期见 historical_profiles.stage_starts"}],
            "mechanism_driver": [{
                "canonical_driver": k,
                "mapping_status": "|".join(h["driver_provenance"].get(k, [])),
                "raw_driver": next((e["raw_driver"] for e in DRV_ROWS.get(cyc, [])
                                    if e["canonical_driver"] == k
                                    and e["bucket"] in ("start", "accelerator")), ""),
                "references": next((e["references"] for e in DRV_ROWS.get(cyc, [])
                                    if e["canonical_driver"] == k
                                    and e["bucket"] in ("start", "accelerator")), []),
                "note": ("raw → canonical（Historical Driver Canonicalization **v0.5**；"
                         "规则集 = Rule Set v0.3）"),
            } for k in m["driver_overlap"]],
            "evidence_sequence": [{"source": "candidate_evidence",
                                   "sequence": cp["evidence_sequence"]},
                                  {"source": "historical_events",
                                   "sequence": h["evidence_sequence"]}],
            "event_structure": [{"source": "candidate_event_types",
                                 "values": sorted({e["event_type"] for e in cp["event_profile"]})},
                                {"source": "historical_event_types",
                                 "values": sorted(set(h["evidence_sequence"]))}],
        }

        exps.append({
            "identity": {
                "historical_object_kind": KIND.get(cyc, h["kind"]),
                "historical_cycle_id": cyc,
                "historical_campaign_id": CAMP_ID.get(cyc),
                "historical_research_candidate_id": RC_ID.get(cyc),
                "historical_theme_cycle_id": THEME_CYCLE.get(cyc),
                "identity_note": ("`historical_campaign_id` **仅对真实 Campaign 非空**；"
                                  "Research Candidate 的 id 见 `historical_research_candidate_id`。"),
            },
            "snapshot_date": SNAPSHOT,
            "rule_set_version": RULE_VER,
            "structural_status": m["structural_status"],
            "strict_structural_supported": m["strict_structural_supported"],
            "theme_relation": {
                "value": m["theme_relation"],
                "role": "METADATA_ONLY —— **不参与** Structural Status 判定，**不得**据此升降级",
                "note": "跨 Macro Theme **不是**「不相似」的依据；同族 **也不是**「相似」的依据。",
            },
            "dimensions": dims,
            "supported_dimensions": supported,
            "unknown_dimensions": unknown,
            "unsupported_dimensions": unsupported,
            "why_similar": why_sim,
            "why_not_similar": why_not,
            "dimension_evidence": dim_ev,
            "background_sources": [
                {"source": "historical_macro_theme", "value": h["macro_theme"],
                 "role": "BACKGROUND_ONLY（不参与 Structural Status）"},
                {"source": "historical_terminal_phase", "value": h["terminal_phase"],
                 "role": "BACKGROUND_ONLY（不得用于 current-phase analogy）"},
                {"source": "historical_primary_mechanism", "value": h["primary_mechanism"],
                 "role": "BACKGROUND_ONLY（Rule Set §4 派生）"},
                {"source": "historical_driver_provenance_summary",
                 "value": h["driver_provenance"],
                 "role": "BACKGROUND_ONLY（逐维直接依据见 dimension_evidence）"},
            ],
            "governance_context": {
                "ruleset": "governance-gates-v0.1",
                "market_evidence_state": g.get("market_evidence_state"),
                "beta_level": g.get("beta_level"),
                "peak_state": (g.get("peak") or {}).get("state"),
                "end_state": (g.get("end") or {}).get("state"),
                "result": g.get("result"),
                "role": ("SUPPLEMENTARY_ONLY —— **不参与** Structural Status（Rule Set v0.3 §9）；"
                         "`beta_level=1` **不等于** Alpha；`A_SHARE_MARKET` **不等于**独立 Campaign；"
                         "`result=weak` = 方向为负，**不降低**该历史结构参与类比的资格"),
            },
            "supplementary_context": {
                "market_structure": "SUPPLEMENTARY_ONLY",
                "temporal_structure": "SUPPLEMENTARY_ONLY",
                "note": "Market / Temporal / governance **均不参与** Structural Status，仅作补充背景",
            },
        })

    counts_c = dict(collections.Counter(e["structural_status"] for e in exps))
    block = {
        "candidate_id": cid,
        "display_name": cur_obj.get("display_name") or cur_obj.get("title") or cid,
        "macro_theme": cp["macro_theme"],
        "current_structural_profile": {
            "current_phase": cp["current_phase"], "phase_stage": cp["phase_stage"],
            "mechanism_drivers": cp["driver_profile"]["canonical_drivers"],
            "evidence_categories": sorted({e["event_type"].upper()
                                           for e in cp["event_profile"]}),
            "evidence_sequence": cp["evidence_sequence"],
            "evidence_sequence_status": cp["evidence_sequence_status"],
            "event_types": sorted({e["event_type"] for e in cp["event_profile"]}),
            "market_status": cp["market_status"],
            "market_mapping": cp["market_mapping"],
            "temporal_status": cp["temporal_status"],
            "sa_applicability": cp["sa_applicability"],
            "structural_gaps": cp["structural_gaps"],
        },
        "summary": counts_c,
        "explanations": exps,
    }
    if cid == "CC-2026-CONSUMER-INFRA":
        block["research_note"] = (
            "`current_candidates.sa_applicability.status = NOT_APPLICABLE` 是自动入池口径的 "
            "**PROVISIONAL** 标记，不是 SA 规则的第五种结构状态。本版按任务要求覆盖全部 7 个"
            "当前对象，仍执行 Rule Set v0.3 的 R1–R4：89 条解释按四个正式维度如实判定。"
            "`market_mapping.status = NOT_AVAILABLE`（库内无消费基础设施板块/产品段序列）"
            "属 **SUPPLEMENTARY_ONLY，不参与 Structural Status**；"
            "其中 `INSUFFICIENT_EVIDENCE` 来自历史侧无 driver 或 ≥2 维 NOT_AVAILABLE，"
            "`THEME_ONLY` / `NO_VALID_CORRESPONDENCE` 来自候选侧仅 1 条带日期事件"
            "（证据顺序 NOT_AVAILABLE、事件结构 SINGLE_TYPE_ONLY = MISMATCH）与其它正式维度的"
            "明确冲突，**不是**因行情映射缺失而降级。")
    candidates_out.append(block)

by_status = collections.Counter()
by_kind = collections.Counter()
for c in candidates_out:
    for e in c["explanations"]:
        by_status[e["structural_status"]] += 1
        by_kind[e["identity"]["historical_object_kind"]] += 1

EXPL = {
    "artifact": "structural_analogy_explanations",
    "artifact_version": "0.14",
    "generated_by": "research/scripts/build_structural_analogy_v0_14.py",
    "supersedes_note": ("v0_13（`structural_analogy_explanations_v0_13.json`）**逐字节保留**；"
                        "本版规则与契约语义不变，变化 = ① 快照 2026-12-03 ② 覆盖 7 个当前对象"
                        "（新增 CC-2026-CONSUMER-INFRA）③ 候选事件升版 v0_4（新增证据）"
                        "④ 历史宇宙仍 89。"),
    "contract": {
        "consumer": "Product",
        "mode": "READ_ONLY —— Product **不得重新实现** Structural Analogy 规则",
        "rule_source": f"{RULE_SET}（唯一规则来源；**未修改**）",
        "rule_set_version": RULE_VER,
        "driver_canonicalization_version": "0.4",
        "source_artifact": "research/research/reports/structural_analogy_research_v0_14.json",
    },
    "not_a": ["product UI", "user recommendation", "investment advice", "prediction",
              "trading signal", "similarity score", "weighted score", "confidence score",
              "ranking", "best historical analogue"],
    "snapshot_date": SNAPSHOT,
    "rule_set": RULE_SET,
    "rule_set_version": RULE_VER,
    "changelog_v0_13_to_v0_14": [
        {"id": "U1", "issue": "v0_13 快照停在 2026-10-08、仅 6 个候选",
         "fix": "快照推进至 2026-12-03，覆盖全部 7 个当前对象（新增 CC-2026-CONSUMER-INFRA）"},
        {"id": "U2", "issue": "候选事件 v0_3 停在旧快照（42 条）",
         "fix": "按同一派生口径生成 candidate_events v0_4（62 条）；新增 20 条带日期证据事件"},
        {"id": "U3", "issue": "CONSUMER-INFRA 无板块/产品段行情映射",
         "fix": ("market mapping 记 NOT_AVAILABLE（SUPPLEMENTARY_ONLY，不参与 Structural Status）；"
                 "结构状态由四个正式维度如实判定")},
        {"id": "U4", "issue": "规则集是否变化",
         "fix": "未变化：仍为 structural-analogy-ruleset-v0.3；未修改任何规则 / 校准 / 旧产物"},
    ],
    "status_vocabulary": LEVELS,
    "dimension_vocabulary": {
        "lifecycle": ["MATCH", "PARTIAL", "MISMATCH", "UNKNOWN", "NOT_AVAILABLE",
                      "COMPARISON_POINT_UNKNOWN"],
        "mechanism_driver": ["MATCH", "PARTIAL", "PERIPHERAL_OVERLAP", "MISMATCH",
                             "UNKNOWN", "NOT_AVAILABLE"],
        "evidence_sequence": ["SEQUENCE_MATCH", "SEQUENCE_PARTIAL", "SET_ONLY",
                              "SEQUENCE_MISMATCH", "UNKNOWN", "NOT_AVAILABLE"],
        "event_structure": ["MATCH", "PARTIAL", "MISMATCH", "NOT_AVAILABLE"],
    },
    "dimension_naming": {
        "rule": "产品文案**不要**把两者都简称「Driver」",
        "evidence_category": {"label_zh": "证据类别", "label_en": "Evidence Category",
                              "values": ["POLICY", "INDUSTRY", "COMPANY", "MARKET", "CAPITAL",
                                         "MACRO", "SENTIMENT", "OTHER"],
                              "meaning": "「公司公告」是一类**证据来源**"},
        "mechanism_driver": {"label_zh": "驱动机制", "label_en": "Mechanism Driver",
                             "values": ["POLICY_DRIVEN", "INDUSTRY_UPGRADE", "TECH_BREAKTHROUGH",
                                        "DEMAND_SURGE", "SUPPLY_CONTRACTION", "VALUATION_RESET",
                                        "CYCLE_REVERSAL", "EVENT_CATALYST", "UNKNOWN"],
                             "meaning": "「产业升级」是一个**机制判断**"},
    },
    "semantics": {
        "unknown_vs_absent": "`UNKNOWN` / `NOT_AVAILABLE` ≠ 现象不存在；表示**当前资料不足以编码**",
        "theme_relation_is_metadata": "`theme_relation` **不参与** Structural Status 判定，仅为背景 metadata",
        "ordering_semantics": "`explanations[]` 按 `historical_cycle_id` 升序 —— **这是稳定 identity 顺序，不是排名**",
        "supplementary_only": "Market / Temporal / governance 为 `SUPPLEMENTARY_ONLY`，不参与 Structural Status",
        "governance_gates": ("`governance-gates-v0.1`：`beta_level=1` **不等于** Alpha；"
                             "`A_SHARE_MARKET` **不等于**独立 Campaign；`result=weak` = 方向为负，"
                             "**不降低**参与结构类比的资格"),
        "market_mapping": ("候选侧行情映射为同段历史代理，**不是**候选自身行情；"
                           "缺失映射记 `NOT_AVAILABLE`，**不因此**改变 Structural Status。"),
        "product_must_not": ["重新实现规则", "计算 similarity / score / probability",
                             "按 status 排序或排名", "把 theme_relation 当作升降级依据",
                             "把 `UNKNOWN` / `NOT_AVAILABLE` 显示为「不相似」",
                             "把 governance 元数据（beta_level / market_evidence_state）当作 Structural Status 依据",
                             "把 market mapping 缺失当作 Structural Status 依据"],
    },
    "candidates": candidates_out,
    "coverage": {
        "candidates": len(candidates_out),
        "explanations": sum(len(c["explanations"]) for c in candidates_out),
        "by_status": {k: by_status[k] for k in LEVELS},
        "by_historical_object_kind": dict(by_kind),
    },
}
EXPL_TEXT = json.dumps(EXPL, ensure_ascii=False, indent=1) + "\n"
CEV_TEXT = json.dumps(CEV_ART, ensure_ascii=False, indent=1) + "\n"


# ---------------------------------------------------------------- 独立校验
def independent_level(d_lc, d_dr, d_sq, d_ev, seq_sub, has_direct, theme_rel, drv_quality):
    """依据 Rule Set v0.3 文本独立重算（不调用 level_rule）。"""
    dims = [d_lc, d_dr, d_sq, d_ev]
    n_support = sum(1 for v in dims if v in GOOD)
    n_av = sum(1 for v in dims if v == "NOT_AVAILABLE")
    key_mismatch = (d_lc == "MISMATCH") or (d_dr == "MISMATCH") or (d_ev == "MISMATCH")
    drv_strong = (d_dr == "MATCH") or (d_dr == "PARTIAL" and drv_quality == "MULTI_MECHANISM")
    strict = (d_lc == "MATCH" and d_dr == "MATCH" and d_sq in GOOD and d_ev in GOOD
              and seq_sub in SEQ_OK and has_direct and not key_mismatch)
    non_lc = sum(1 for v in (d_dr, d_sq, d_ev) if v in GOOD)
    supported = (d_lc == "MATCH" and drv_strong and d_sq in GOOD and d_ev in GOOD
                 and seq_sub in SEQ_OK and has_direct and non_lc >= 2 and not key_mismatch)
    if n_av >= 2 or d_dr == "NOT_AVAILABLE":
        return "INSUFFICIENT_EVIDENCE", strict
    if strict or supported:
        return "STRUCTURAL_SUPPORTED", strict
    if d_dr in DRIVER_GOOD and d_sq in GOOD and n_support >= 2:
        return "STRUCTURAL_PARTIAL", False
    return ("THEME_ONLY" if theme_rel == "SAME_MACRO_THEME"
            else "NO_VALID_CORRESPONDENCE"), False


def validate_all(research, expl, cev_art):
    errs = []
    # 1) universe / pair completeness
    if len(research["historical_profiles"]) != 89:
        errs.append(f"historical cycles = {len(research['historical_profiles'])} != 89")
    if len(research["candidate_profiles"]) != 7:
        errs.append(f"current candidates = {len(research['candidate_profiles'])} != 7")
    if len(research["matrix"]) != 7 * 89:
        errs.append(f"pairs = {len(research['matrix'])} != 623")
    seen = set()
    per_counts = collections.Counter()
    for r in research["matrix"]:
        key = (r["candidate_id"], r["historical_cycle"])
        if key in seen:
            errs.append(f"duplicate pair {key}")
        seen.add(key)
        per_counts[r["candidate_id"]] += 1
        if r["structural_status"] not in LEVELS:
            errs.append(f"bad status {r['structural_status']} @ {key}")
        if r["historical_object_kind"] == "campaign":
            if r["historical_campaign_id"] != r["historical_cycle"] \
                    or r["historical_research_candidate_id"] is not None:
                errs.append(f"bad campaign identity @ {key}")
        elif r["historical_object_kind"] == "research_candidate":
            if r["historical_research_candidate_id"] != r["historical_cycle"] \
                    or r["historical_campaign_id"] is not None:
                errs.append(f"bad research_candidate identity @ {key}")
        else:
            errs.append(f"bad kind @ {key}")
    for cid, n in per_counts.items():
        if n != 89:
            errs.append(f"{cid} has {n} rows != 89")
    # 2) independent rule recompute
    for r in research["matrix"]:
        h = HIST_BY_ID[r["historical_cycle"]]
        lvl, strict = independent_level(
            r["lifecycle"], r["driver"], r["evidence_sequence"], r["event_structure"],
            r["sequence_subtype"], h["driver_direct_count"] > 0, r["theme_relation"],
            r["driver_quality"])
        if lvl != r["structural_status"] or bool(strict) != bool(r["strict_structural_supported"]):
            errs.append(f"rule recompute mismatch @ {(r['candidate_id'], r['historical_cycle'])}: "
                        f"{r['structural_status']}/{r['strict_structural_supported']} vs {lvl}/{strict}")
    # 3) semantic invariants（S1–S5 / S9–S11）
    for r in research["matrix"]:
        st = r["structural_status"]
        dims = [r["lifecycle"], r["driver"], r["evidence_sequence"], r["event_structure"]]
        n_support = sum(1 for v in dims if v in GOOD)
        n_av = sum(1 for v in dims if v == "NOT_AVAILABLE")
        if st == "STRUCTURAL_PARTIAL":
            if r["driver"] not in DRIVER_GOOD:
                errs.append(f"S1 driver={r['driver']} in PARTIAL @ {r['historical_cycle']}")
            if r["evidence_sequence"] not in GOOD:
                errs.append(f"S2 seq={r['evidence_sequence']} in PARTIAL @ {r['historical_cycle']}")
            if n_support < 2:
                errs.append(f"S3 n_support={n_support} in PARTIAL @ {r['historical_cycle']}")
        if st.startswith("STRUCTURAL_"):
            if r["driver"] in ("MISMATCH", "PERIPHERAL_OVERLAP"):
                errs.append(f"S4/S5 driver={r['driver']} in {st}")
        if r["event_quality"] == "SINGLE_TYPE_ONLY" and r["event_structure"] == "PARTIAL":
            errs.append("S9 SINGLE_TYPE_ONLY treated as PARTIAL")
        if st == "INSUFFICIENT_EVIDENCE" and not (n_av >= 2 or r["driver"] == "NOT_AVAILABLE"):
            errs.append(f"S10 INSUFFICIENT without n_av>=2/driver NA @ {r['historical_cycle']}")
        if st not in ("INSUFFICIENT_EVIDENCE", "STRUCTURAL_SUPPORTED", "STRUCTURAL_PARTIAL"):
            expected = ("THEME_ONLY" if r["theme_relation"] == "SAME_MACRO_THEME"
                        else "NO_VALID_CORRESPONDENCE")
            if st != expected:
                errs.append(f"S11 {st} != {expected} @ {r['historical_cycle']}")
    # 4) explanation ↔ matrix
    exp_map = {}
    for c in expl["candidates"]:
        for e in c["explanations"]:
            exp_map[(c["candidate_id"], e["identity"]["historical_cycle_id"])] = e
    if len(exp_map) != len(research["matrix"]):
        errs.append(f"explanations {len(exp_map)} != matrix {len(research['matrix'])}")
    for r in research["matrix"]:
        e = exp_map.get((r["candidate_id"], r["historical_cycle"]))
        if not e:
            errs.append(f"missing explanation @ {(r['candidate_id'], r['historical_cycle'])}")
        elif e["structural_status"] != r["structural_status"]:
            errs.append(f"explanation status mismatch @ {(r['candidate_id'], r['historical_cycle'])}")
    # 5) controls / theme-blind
    if research["regression_controls"]["theme_blind"]["structural_status_changed"] != 0:
        errs.append("theme-blind changed structural status")
    if not all(n["not_upgraded"]
               for n in research["regression_controls"]["negative_controls"]):
        errs.append("negative control upgraded")
    # 6) candidate events coverage
    if len(cev_art["events"]) != sum(len(c["event_profile"])
                                     for c in research["candidate_profiles"]):
        errs.append("candidate events count != sum(event_profile)")
    ids = [e["event_id"] for e in cev_art["events"]]
    if len(ids) != len(set(ids)):
        errs.append("duplicate event_id")
    # 7) CONSUMER-INFRA market mapping must be NOT_AVAILABLE (supplementary only)
    con = next(c for c in research["candidate_profiles"]
               if c["candidate_id"] == "CC-2026-CONSUMER-INFRA")
    if con["market_mapping"]["status"] != "NOT_AVAILABLE":
        errs.append("CONSUMER-INFRA market mapping not NOT_AVAILABLE")
    return errs


ERRORS = validate_all(RESEARCH, EXPL, CEV_ART)


# ---------------------------------------------------------------- 写出 / --check
def emit(path, text, label):
    if CHECK:
        if not os.path.exists(path):
            raise SystemExit(f"FAIL —— 缺少 {label}：{path}")
        with io.open(path, encoding="utf-8", newline="") as f:
            if f.read() != text:
                raise SystemExit(f"FAIL —— {label} 与重算结果不一致")
    else:
        with io.open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


emit(OUT_CEV, CEV_TEXT, "candidate_events_v0_4")
emit(OUT_RESEARCH, RESEARCH_TEXT, "research_v0_14")
emit(OUT_CSV, CSV_TEXT, "research_candidates_v0_14.csv")
emit(OUT_EXPL, EXPL_TEXT, "explanations_v0_14")

if ERRORS:
    print("VALIDATION FAIL")
    for e in ERRORS:
        print("  -", e)
    raise SystemExit(1)

print("PASS —— v0_14 写入/校验完成；独立规则重算、语义不变量、负控制、explanation↔matrix 全部通过。")
print("candidates:", len(CANDS), "| historical cycles:", len(HIST), "| pairs:", len(V3))
print("by_status:", {k: C3[k] for k in LEVELS})
print("STRICT_STRUCTURAL_SUPPORTED:", C3["strict"])
print("cross-family:", {k: sum(1 for m in cross if m["structural_status"] == k) for k in LEVELS})
print("same-family:", {k: sum(1 for m in same if m["structural_status"] == k) for k in LEVELS})
print("candidate events:", len(CEV), "（v0_3 =", len(load(V13_CEV)["events"]) if os.path.exists(V13_CEV) else "NA", "）")
for c in candidates_out:
    print(" ", c["candidate_id"], c["summary"])
print("comparison: changed pairs =", COMPARISON.get("totals", {}).get("status_changed_pairs"),
      "| new pairs =", COMPARISON.get("totals", {}).get("new_pairs"),
      "| date-advance changes =",
      COMPARISON.get("date_advance_audit", {}).get("changes_attributable_to_date_advance"))
