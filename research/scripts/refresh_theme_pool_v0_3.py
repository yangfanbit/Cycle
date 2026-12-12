#!/usr/bin/env python3
"""refresh_theme_pool_v0_3.py —— 主题池 v0.3 治理写入 / 校验（2026-12-10）。

设计文档：`docs/THEME_POOL_LIFECYCLE_v0_3.md`（不覆盖 v0.1 / v0.2）。

## 它做什么（一次写入，三处同源）

1. **单源写入**：以最新研究轮次的 `tracking_reviews[]` 为唯一源，写
   `current_candidates.json` 的 `tracking_review`、`theme_market_v0_1.json` 的
   `tracking`、`change_log[]` 的 `SYNC_TRACKING_REVIEW` 条目；
   三处的 `criteria_result` / `verdict` / `as_of` 逐字段一致（v0.3 §4）。
2. **双档**：给每个对象写 `tracking_tier`（`OBSERVE` / `CORE`）。
   `CORE` 需同时满足 v0.3 §1.2 五项；`RETIRED` 不参与分档。
3. **映射复核到期**：`NO_MAPPED_SERIES` 写 `mapping_review_due`
   （入池轮 + 2 个周更轮次）；到期仍未映射 → `REVIEW_OVERDUE` + 人工退出审议，
   **不改** `tracking_state`（v0.3 §2）。
4. **阶段复审 SLA**：`industry_phase.reviewed_at` 距今 > 60 天 → `REVIEW_OVERDUE`，
   只提示，不改状态（v0.3 §3）。

## 硬约束

- 不改 C1 / C2 阈值与判定逻辑；不自动 `RETIRED`；不新增 / 删除当前对象；
- 不改 `research/schema/schema.sql`；新字段只在产物层；
- 所有写入 LF、UTF-8、确定性排序（`sort_keys=True`）。

## 用法

    python research/scripts/refresh_theme_pool_v0_3.py --write
    python research/scripts/refresh_theme_pool_v0_3.py --check
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
CURRENT = os.path.join(REPO, "research", "current")
CANDIDATES = os.path.join(CURRENT, "current_candidates.json")
THEME_MARKET = os.path.join(CURRENT, "theme_market_v0_1.json")
SA_GLOB = os.path.join(REPO, "research", "research", "reports",
                       "structural_analogy_research_v0_*.json")
ARCHIVE = os.path.join(CURRENT, "candidates_archive", "current_candidates_2026-12-03.json")

sys.path.insert(0, HERE)
import build_theme_market_v0_1 as BTM  # noqa: E402

RULE_VERSION = "THEME_POOL_LIFECYCLE_v0_3"
REVIEW_SLA_DAYS = 60
MAPPING_DUE_ROUNDS = 2
WEEKLY_DAYS = 7
TRACKING_EVIDENCE_FIELDS = (
    "amount_ratio_20_over_prev20", "as_of", "excess_60d_pp",
    "peak_date", "peak_drawdown_pct", "t1_new_evidence_count",
)
TRACKING_CRITERIA_KEYS = (
    "C1_peak_drawdown_le_-40", "C2_excess_60d_le_-15", "C3_no_t1_new_evidence",
)
CORE_FIELDS = (
    ("attention_state", "attention_state"),
    ("candidate_status", "candidate_status"),
    ("tracking_state", "tracking_state"),
    ("stage_review.declared_phase", "stage_review.declared_phase"),
    ("macro_theme", "macro_theme"),
)
# ★ 研究判断（PROVISIONAL）：本轮确无 SA 可用输入时，必须写下「不适用」的理由，
#   不得只在字段里留空。除该对象外，其余对象均有 SA v0_13 记录。
SA_NOT_APPLICABLE = {
    "CC-2026-CONSUMER-INFRA":
        "2026-12-03 自动入池：仅 1 条政策、无行情映射、无同名历史主题与相位序列，"
        "无法构造可比的当前→历史阶段点 → 本轮 SA 不适用；待映射与历史对照建立后重评。",
}


# ---------------------------------------------------------------- 基础

def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def dump(p, doc, indent=2, sort_keys=True):
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, indent=indent,
                            sort_keys=sort_keys) + "\n")


def iso(d):
    if not d:
        return None
    s = str(d)[:10]
    return "%s-%s-%s" % (s[:4], s[4:6], s[6:8]) if "-" not in s else s


def _vnum(path):
    m = re.search(r"_v0_(\d+)\.json$", os.path.basename(path))
    return int(m.group(1)) if m else -1


def latest_round():
    fs = sorted(glob.glob(os.path.join(CURRENT, "research_round_*.json")))
    return fs[-1] if fs else None


def all_rounds():
    out = []
    for p in sorted(glob.glob(os.path.join(CURRENT, "research_round_*.json"))):
        try:
            out.append((p, load(p)))
        except Exception:  # noqa: BLE001
            continue
    return out


def sa_index():
    """最新 SA 研究产物里，有 candidate_profile 且 matrix 行数 ≥1 的对象。"""
    fs = sorted(glob.glob(SA_GLOB), key=_vnum)
    if not fs:
        return {}, None
    p = fs[-1]
    d = load(p)
    profiles = {x.get("candidate_id") for x in d.get("candidate_profiles") or []}
    rows = {}
    for r in d.get("matrix") or []:
        cid = r.get("candidate_id")
        rows[cid] = rows.get(cid, 0) + 1
    return {cid: {"artifact": os.path.relpath(p, REPO).replace("\\", "/"),
                  "matrix_rows": rows.get(cid, 0)}
            for cid in profiles if rows.get(cid, 0) > 0}, p


def mapping_source():
    """优先用 DB 重新派生（CI）；本机缺 history_scan.db 时退回既有产物（不静默通过）。"""
    try:
        doc = BTM.build()
        return doc, "DERIVED_FROM_DB"
    except Exception as e:  # noqa: BLE001
        if not os.path.exists(THEME_MARKET):
            raise SystemExit("FAIL 既无可用行情库，也无 %s：%s" % (THEME_MARKET, e))
        return load(THEME_MARKET), "EXISTING_ARTIFACT_NO_DB(%s)" % type(e).__name__


# ---------------------------------------------------------------- 单源写入

def resolve_verdict(r, cand):
    """v0.3 §4.3：唯一允许的 verdict 升级（机器提案 + 人工批准）。"""
    v = r.get("verdict")
    tr = cand.get("tracking_review") or {}
    if (v == "PROPOSED_RETIRE" and r.get("to_state") == "RETIRED"
            and tr.get("approved_by") == "USER"):
        return "PROPOSED_RETIRE_ACCEPTED", "ROUND_PROPOSED_RETIRE+USER_APPROVED"
    return v, "ROUND_TRACKING_REVIEW"


def sync_tracking_review(cand, r, round_id):
    old = dict(cand.get("tracking_review") or {})
    verdict, source = resolve_verdict(r, cand)
    ev = dict(r.get("evidence") or {})
    # 保留原 evidence.note（例如 C3 矛盾的留痕说明），不被轮次覆盖
    if old.get("evidence", {}).get("note"):
        ev.setdefault("note", old["evidence"]["note"])
    new = dict(old)
    new.update({
        "basis": r.get("basis"),
        "criteria_result": dict(r.get("criteria_result") or {}),
        "evidence": ev,
        "reviewed_at": old.get("reviewed_at") or iso(r.get("evidence", {}).get("as_of")),
        "verdict": verdict,
        "as_of": r.get("evidence", {}).get("as_of"),
        "round_id": round_id,
        "verdict_source": source,
    })
    new.setdefault("criteria_version", "THEME_POOL_LIFECYCLE_v0_1")
    cand["tracking_review"] = new
    return old, new


def sync_change_log(doc, round_doc, round_id, today):
    """为每条 tracking review 追加（或跳过已存在的）SYNC_TRACKING_REVIEW 条目。"""
    log = doc.setdefault("change_log", [])
    by_id = {c.get("candidate_id"): c for c in doc.get("candidates") or []}
    added = 0
    for r in round_doc.get("tracking_reviews") or []:
        cid = r.get("candidate_id")
        cand = by_id.get(cid)
        if not cand:
            continue
        tr = cand.get("tracking_review") or {}
        exists = any(e.get("change_type") == "SYNC_TRACKING_REVIEW"
                     and e.get("candidate_id") == cid
                     and e.get("round_id") == round_id for e in log)
        if exists:
            continue
        log.append({
            "as_of": tr.get("as_of"),
            "basis": "研究轮次 tracking_reviews 单源写入（%s §4）" % RULE_VERSION,
            "candidate_id": cid,
            "change_type": "SYNC_TRACKING_REVIEW",
            "changed_at": today,
            "criteria_result": tr.get("criteria_result"),
            "criteria_version": tr.get("criteria_version"),
            "decided_by": ("USER" if tr.get("verdict") == "PROPOSED_RETIRE_ACCEPTED"
                           else "MACHINE"),
            "evidence": tr.get("evidence"),
            "from": r.get("from_state"),
            "note": "与 current_candidates.tracking_review / theme_market.tracking 同源；"
                    "三处 criteria_result / verdict / as_of 必须逐字段一致，不得单独手改",
            "round_id": round_id,
            "to": r.get("to_state"),
            "verdict": tr.get("verdict"),
            "verdict_source": tr.get("verdict_source"),
        })
        added += 1
    return added


# ---------------------------------------------------------------- 双档 / 映射 / SLA

def core_unknown_fields(cand):
    bad = []
    for label, path in CORE_FIELDS:
        if "." in path:
            a, b = path.split(".", 1)
            v = (cand.get(a) or {}).get(b)
        else:
            v = cand.get(path)
        if v in (None, "", "UNKNOWN"):
            bad.append(label)
    return bad


def evaluate_candidate(cand, theme, as_of, sa_map, later_rounds):
    cid = cand["candidate_id"]
    state = cand.get("tracking_state") or "ACTIVE"
    sr = cand.get("stage_review") or {}
    reviewed = sr.get("reviewed_at") or cand.get("snapshot_date")
    age = None
    if reviewed and as_of:
        age = (date.fromisoformat(iso(as_of)) - date.fromisoformat(iso(reviewed))).days

    strong = sum(1 for e in cand.get("evidence") or []
                 if e.get("evidence_strength") == "STRONG"
                 and e.get("adjacent_direction") is not True)

    ml = (theme or {}).get("market_layer") or {}
    mapped = (ml.get("status") == "MAPPED"
              and any(s.get("verified") for s in (theme or {}).get("reference_stocks") or []))

    sa_info = sa_map.get(cid)
    existing_sa = cand.get("sa_applicability") or {}
    if sa_info:
        sa_status, sa_pass = "RECORDED", True
        sa_doc = {"status": "RECORDED", "decided_by": "MACHINE", **sa_info}
    elif existing_sa.get("status") == "NOT_APPLICABLE" and existing_sa.get("reason"):
        sa_status, sa_pass = "NOT_APPLICABLE", True
        sa_doc = dict(existing_sa)
    elif SA_NOT_APPLICABLE.get(cid):
        sa_status, sa_pass = "NOT_APPLICABLE", True
        sa_doc = {"status": "NOT_APPLICABLE", "reason": SA_NOT_APPLICABLE[cid],
                  "decided_by": "MACHINE", "judgement": "PROVISIONAL"}
    else:
        sa_status, sa_pass = "MISSING", False
        sa_doc = {"status": "MISSING", "reason": "无 SA 记录且未写「不适用」理由"}

    unknown = core_unknown_fields(cand)
    criteria = {
        "CORE_strong_evidence_ge_2": {"value": strong, "pass": strong >= 2},
        "CORE_board_mapping_ge_1": {"value": "MAPPED" if mapped else "NO_MAPPED_SERIES",
                                    "pass": mapped},
        "CORE_sa_recorded_or_not_applicable": {"value": sa_status, "pass": sa_pass},
        "CORE_stage_review_le_60d": {"value": age, "pass": age is not None and age <= REVIEW_SLA_DAYS},
        "CORE_no_core_field_unknown": {"value": unknown, "pass": not unknown},
    }
    if state == "RETIRED":
        tier, tier_status, eligible = None, "NOT_APPLICABLE_RETIRED", False
    else:
        tier_status = "ASSIGNED"
        tier = "CORE" if all(v["pass"] for v in criteria.values()) else "OBSERVE"
        eligible = tier == "CORE"

    # ---- 映射复核到期（仅 NO_MAPPED_SERIES）
    mapping_due, mapping_status, exit_review = None, "MAPPED", {"required": False}
    if not mapped:
        admission = cand.get("admission") or {}
        admitted_at = iso(admission.get("decided_at") or cand.get("snapshot_date"))
        due_date = (date.fromisoformat(admitted_at)
                    + timedelta(days=MAPPING_DUE_ROUNDS * WEEKLY_DAYS)).isoformat()
        # ★ 只数「入池轮之后」的轮次；把入池轮自己算进去会提前判到期
        later = [x for x in sorted(later_rounds, key=lambda z: z["as_of"])
                 if x["as_of"] and admitted_at and x["as_of"] > admitted_at]
        due_round = (later[MAPPING_DUE_ROUNDS - 1]["round_id"]
                     if len(later) >= MAPPING_DUE_ROUNDS else None)
        overdue = len(later) >= MAPPING_DUE_ROUNDS or iso(as_of) >= due_date
        mapping_due = {
            "round_offset": MAPPING_DUE_ROUNDS,
            "due_round_id": due_round,
            "due_date": due_date,
            "basis": "ADMISSION_ROUND_PLUS_2_WEEKLY_ROUNDS",
        }
        mapping_status = "REVIEW_OVERDUE" if overdue else "PENDING"
        exit_review = {"required": overdue, "decided_by": "MACHINE",
                       "reason": "MAPPING_REVIEW_OVERDUE" if overdue else None}

    flags = []
    if mapping_status == "REVIEW_OVERDUE":
        flags.append({"id": "REVIEW_OVERDUE", "source": "MAPPING_REVIEW_DUE"})
    if age is not None and age > REVIEW_SLA_DAYS:
        flags.append({"id": "REVIEW_OVERDUE", "source": "STAGE_REVIEW_SLA"})

    return {
        "tracking_tier": tier,
        "tracking_tier_status": tier_status,
        "main_conclusion_eligible": eligible,
        "tier_basis": {
            "rule_version": RULE_VERSION,
            "evaluated_as_of": iso(as_of),
            "criteria": criteria,
            "decided_by": "MACHINE",
            "note": "PROVISIONAL：升档是机器按机械口径复核，不等于结论已验证",
        },
        "sa_applicability": sa_doc,
        "mapping_review_due": mapping_due,
        "mapping_review_status": mapping_status,
        "exit_review": exit_review,
        "review_flags": flags,
    }


def apply_status(doc, theme_doc, sa_map, later_rounds):
    themes = {t.get("candidate_id"): t for t in theme_doc.get("themes") or []}
    as_of = theme_doc.get("as_of")
    changed = []
    for cand in doc.get("candidates") or []:
        cid = cand["candidate_id"]
        new = evaluate_candidate(cand, themes.get(cid), as_of, sa_map, later_rounds)
        old_tier = cand.get("tracking_tier")
        for k, v in new.items():
            cand[k] = v
        changed.append((cid, old_tier, new["tracking_tier"]))
    return changed, iso(as_of)


def append_tier_log(doc, changes, as_of, today):
    log = doc.setdefault("change_log", [])
    added = 0
    for cid, old_tier, new_tier in changes:
        if any(e.get("change_type") == "SET_TRACKING_TIER"
               and e.get("candidate_id") == cid
               and (e.get("evidence") or {}).get("as_of") == as_of
               and e.get("to") == new_tier for e in log):
            continue
        cand = next(c for c in doc["candidates"] if c["candidate_id"] == cid)
        log.append({
            "basis": "%s §1.2 五项判据（T1–T5）" % RULE_VERSION,
            "candidate_id": cid,
            "change_type": "SET_TRACKING_TIER",
            "changed_at": today,
            "criteria_version": RULE_VERSION,
            "decided_by": "MACHINE",
            "evidence": {"as_of": as_of,
                         "criteria": cand.get("tier_basis", {}).get("criteria")},
            "from": old_tier,
            "note": "OBSERVE / CORE 双档；两档都跟踪，只有 CORE 进主结论",
            "to": new_tier,
        })
        added += 1
    return added


# ---------------------------------------------------------------- theme_market 投影

def project_theme_market(doc, cand_doc):
    """把 candidates 派生的字段完整投影进 theme_market（DB 缺失时的确定性补丁）。

    ★ 必须逐字段复刻 `build_theme_market_v0_1.build()` 的候选派生部分
      （industry_phase / tracking / signals / counts / source hash）；行情层
      （market_layer / reference_stocks）保持不变。否则 CI 里有库重跑 --check 会不一致。
    """
    by = {c["candidate_id"]: c for c in cand_doc.get("candidates") or []}
    as_of = doc.get("as_of")
    for t in doc.get("themes") or []:
        c = by.get(t.get("candidate_id")) or {}
        sr = c.get("stage_review") or {}
        tr = c.get("tracking_review") or {}
        declared = c.get("attention_state") or "UNKNOWN"
        reviewed = sr.get("reviewed_at") or c.get("snapshot_date") or c.get("last_updated")
        age = (date.fromisoformat(iso(as_of)) - date.fromisoformat(iso(reviewed))).days \
            if reviewed and as_of else None
        overdue = age is not None and age > REVIEW_SLA_DAYS

        t["display_name"] = c.get("display_name")
        t["industry_phase"] = {
            "declared": declared,
            "label": BTM.PHASE_LABEL.get(declared, declared),
            "source": "研究侧人工声明（ai-offline），不是行情推导",
            "reviewed_at": reviewed,
            "research_days_old": age,
            "review_sla_days": REVIEW_SLA_DAYS,
            "review_overdue": overdue,
            "review_status": sr.get("status"),
            "review_round": sr.get("review_round"),
            "basis": sr.get("basis"),
            "phase_evidence": c.get("phase_evidence"),
            "market_excluded_from_phase": True,
        }
        tt = t.setdefault("tracking", {})
        tt.update({
            "state": c.get("tracking_state") or "ACTIVE",
            "tier": c.get("tracking_tier"),
            "main_conclusion_eligible": bool(c.get("main_conclusion_eligible")),
            "reviewed_at": tr.get("reviewed_at"),
            "verdict": tr.get("verdict"),
            "as_of": tr.get("as_of"),
            "criteria_result": tr.get("criteria_result"),
            "basis": tr.get("basis"),
            "criteria_version": tr.get("criteria_version"),
            "note": "研究跟踪状态；RETIRED ≠ 产业机制结束 ≠ 看空",
        })

        signals = []
        if age is not None and age > BTM.STALE_DAYS:
            signals.append({"id": "REVIEW_STALE",
                            "detail": "阶段判定距今 %d 天（> %d）→ 待人工重评"
                                      % (age, BTM.STALE_DAYS)})
        if overdue:
            signals.append({"id": "REVIEW_OVERDUE",
                            "detail": "阶段复审距今 %d 天（> %d 天 SLA）→ 仅提示，"
                                      "不改 attention_state / tracking_state"
                                      % (age, REVIEW_SLA_DAYS)})
        ex20 = (((t.get("market_layer") or {}).get("equal_weight") or {})
                .get("20", {}).get("equal_weight_excess_pp"))
        if declared in BTM.EXPANSIVE and ex20 is not None and ex20 < BTM.DIVERGENCE_PP:
            signals.append({"id": "DIVERGENCE_INDUSTRY_VS_MARKET",
                            "detail": "产业机制阶段=%s，关联标的 20 日等权相对超额 %.2f pp（< %.0f）"
                                      % (BTM.PHASE_LABEL.get(declared, declared), ex20,
                                         BTM.DIVERGENCE_PP)})
        t["signals"] = signals
        t["core_narrative_excerpt"] = (c.get("core_narrative") or "")[:260]

    themes = doc.get("themes") or []
    counts = doc.setdefault("counts", {})
    counts.update({
        "themes": len(themes),
        "declared_stocks": sum(len(t.get("reference_stocks") or []) for t in themes),
        "verified_stocks": sum(sum(1 for s in t.get("reference_stocks") or [] if s.get("verified"))
                               for t in themes),
        "with_divergence": sum(1 for t in themes if any(
            s.get("id") == "DIVERGENCE_INDUSTRY_VS_MARKET" for s in t.get("signals") or [])),
        "with_stale_review": sum(1 for t in themes if any(
            s.get("id") == "REVIEW_STALE" for s in t.get("signals") or [])),
        "with_review_overdue": sum(1 for t in themes if any(
            s.get("id") == "REVIEW_OVERDUE" for s in t.get("signals") or [])),
        "active": sum(1 for t in themes if (t.get("tracking") or {}).get("state") == "ACTIVE"),
        "retired": sum(1 for t in themes if (t.get("tracking") or {}).get("state") == "RETIRED"),
        "core": sum(1 for t in themes if (t.get("tracking") or {}).get("tier") == "CORE"),
        "observe": sum(1 for t in themes if (t.get("tracking") or {}).get("tier") == "OBSERVE"),
        "unmapped": sum(1 for t in themes if (t.get("market_layer") or {}).get("status")
                        == "NO_MAPPED_SERIES"),
    })
    doc["source_sha256_16"] = {os.path.basename(CANDIDATES): BTM._sha(CANDIDATES)}
    return doc


def write_theme_market(cand_doc, mode):
    if mode == "DERIVED_FROM_DB":
        doc = BTM.build()
        dump(THEME_MARKET, doc, indent=1, sort_keys=False)
        return "REBUILT_FROM_DB"
    doc = project_theme_market(load(THEME_MARKET), cand_doc)
    dump(THEME_MARKET, doc, indent=1, sort_keys=False)
    return "PROJECTED_INTO_EXISTING_ARTIFACT"


# ---------------------------------------------------------------- 校验

def collect_errors():
    """返回全部 FAIL 项（供本脚本 --check 与 admit_new_themes --check 复用）。"""
    errs = []
    doc = load(CANDIDATES)
    tm = load(THEME_MARKET)
    rp = latest_round()
    rd = load(rp) if rp else {}
    round_id = rd.get("round_id") or (os.path.basename(rp) if rp else None)
    by = {c["candidate_id"]: c for c in doc.get("candidates") or []}
    themes = {t.get("candidate_id"): t for t in tm.get("themes") or []}

    # ---- A. 轮次 schema 硬失败（v0.3 §5.1，与 check_research_round 同口径）
    for r in rd.get("tracking_reviews") or []:
        cid = r.get("candidate_id")
        cr = r.get("criteria_result") or {}
        for k in TRACKING_CRITERIA_KEYS:
            if not isinstance(cr.get(k), bool):
                errs.append("%s criteria_result.%s 必须为布尔" % (cid, k))
        ev = r.get("evidence") or {}
        miss = [k for k in TRACKING_EVIDENCE_FIELDS if k not in ev or ev.get(k) is None]
        if miss:
            errs.append("%s tracking evidence 六字段缺 %s" % (cid, ", ".join(miss)))
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(ev.get("as_of") or "")):
            errs.append("%s tracking evidence.as_of 缺失或非法" % cid)

    # ---- B. 三处同源：candidate / theme_market / change_log
    log = doc.get("change_log") or []
    for r in rd.get("tracking_reviews") or []:
        cid = r.get("candidate_id")
        c = by.get(cid)
        if not c:
            errs.append("轮次跟踪对象不在 current_candidates：%s" % cid)
            continue
        tr = c.get("tracking_review") or {}
        expect_v, _ = resolve_verdict(r, c)
        for f, want in (("criteria_result", r.get("criteria_result")),
                        ("verdict", expect_v),
                        ("as_of", r.get("evidence", {}).get("as_of"))):
            if tr.get(f) != want:
                errs.append("%s candidate.tracking_review.%s 与轮次不一致" % (cid, f))
            tt = (themes.get(cid) or {}).get("tracking") or {}
            if tt.get(f) != want:
                errs.append("%s theme_market.tracking.%s 与轮次不一致" % (cid, f))
        entries = [e for e in log if e.get("change_type") == "SYNC_TRACKING_REVIEW"
                   and e.get("candidate_id") == cid
                   and e.get("round_id") == round_id]
        if not entries:
            errs.append("%s 缺 SYNC_TRACKING_REVIEW 记录（change_log）" % cid)
        else:
            e = entries[-1]
            for f, want in (("criteria_result", tr.get("criteria_result")),
                            ("verdict", tr.get("verdict")),
                            ("as_of", tr.get("as_of"))):
                if e.get(f) != want:
                    errs.append("%s change_log.%s 与 candidate.tracking_review 不一致" % (cid, f))

    # ---- C. 双档 / 映射 / SLA 复算
    sa_map, _ = sa_index()
    rounds = [{"as_of": iso((d or {}).get("as_of")),
               "round_id": (d or {}).get("round_id") or os.path.basename(p)}
              for p, d in all_rounds()]
    for c in doc.get("candidates") or []:
        cid = c.get("candidate_id")
        # 入池轮之后的研究轮次（用于映射到期）
        adm = iso((c.get("admission") or {}).get("decided_at") or c.get("snapshot_date"))
        later = [x for x in sorted(rounds, key=lambda z: z["as_of"] or "")
                 if x["as_of"] and adm and x["as_of"] > adm]
        expect = evaluate_candidate(c, themes.get(cid), iso(tm.get("as_of")), sa_map, later)
        for k in ("tracking_tier", "tracking_tier_status", "main_conclusion_eligible",
                  "mapping_review_status"):
            if c.get(k) != expect.get(k):
                errs.append("%s %s 与复算不一致（%r ≠ %r）"
                            % (cid, k, c.get(k), expect.get(k)))
        if c.get("tracking_state") == "RETIRED" and c.get("tracking_tier") is not None:
            errs.append("%s 已 RETIRED 却仍被分档" % cid)
        if c.get("tracking_tier") == "CORE":
            bad = [k for k, v in (c.get("tier_basis", {}).get("criteria") or {}).items()
                   if not v.get("pass")]
            if bad or not c.get("main_conclusion_eligible"):
                errs.append("%s 标 CORE 但判据未全部满足：%s" % (cid, ", ".join(bad)))
        if c.get("mapping_review_status") == "REVIEW_OVERDUE":
            if not (c.get("exit_review") or {}).get("required"):
                errs.append("%s 映射复核超期却未进入人工退出审议" % cid)
        tt = (themes.get(cid) or {}).get("tracking") or {}
        for f in ("criteria_result", "verdict", "as_of"):
            if tt.get(f) != (c.get("tracking_review") or {}).get(f):
                errs.append("%s theme_market.tracking.%s 与 candidate 不一致" % (cid, f))
        if tt.get("tier") != c.get("tracking_tier"):
            errs.append("%s theme_market.tracking.tier 与 candidate 不一致" % cid)

    # ---- D. 对象集合不得变动（以 2026-12-03 归档为基线）
    if os.path.exists(ARCHIVE):
        base = {x.get("candidate_id") for x in load(ARCHIVE).get("candidates") or []}
        if base != set(by):
            errs.append("当前对象集合被改动：新增 %s / 删除 %s"
                        % (sorted(set(by) - base), sorted(base - set(by))))

    # ---- E. RETIRED 必须人工批准；REVIEW_OVERDUE 不得自动改状态
    for c in doc.get("candidates") or []:
        if c.get("tracking_state") == "RETIRED":
            tr = c.get("tracking_review") or {}
            if not (tr.get("approved_by") and tr.get("approved_at")):
                errs.append("%s RETIRED 缺人工批准" % c["candidate_id"])

    return errs


def check():
    errs = collect_errors()
    if errs:
        for e in errs:
            print("FAIL " + e)
        print("--check：%d 项 FAIL" % len(errs))
        return 1
    doc = load(CANDIDATES)
    tm = load(THEME_MARKET)
    by = {c["candidate_id"]: c for c in doc.get("candidates") or []}
    themes = {t.get("candidate_id"): t for t in tm.get("themes") or []}
    core = sum(1 for c in by.values() if c.get("tracking_tier") == "CORE")
    obs = sum(1 for c in by.values() if c.get("tracking_tier") == "OBSERVE")
    overdue = sum(1 for c in by.values() if c.get("mapping_review_status") == "REVIEW_OVERDUE")
    print("--check PASS · %s（as_of %s）· 对象 %d（CORE %d / OBSERVE %d / 不参与分档 %d）"
          " · 映射超期 %d · 阶段 SLA 超期 %d"
          % (RULE_VERSION, iso(tm.get("as_of")), len(by), core, obs,
             len(by) - core - obs, overdue,
             sum(1 for t in themes.values()
                 if (t.get("industry_phase") or {}).get("review_overdue"))))
    return 0


# ---------------------------------------------------------------- main

def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.check and not a.write:
        return check()

    rp = latest_round()
    if not rp:
        print("FAIL 无研究轮次产物")
        return 1
    rd = load(rp)
    round_id = rd.get("round_id") or os.path.basename(rp)
    today = date.today().isoformat()

    doc = load(CANDIDATES)
    theme_doc, mode = mapping_source()
    sa_map, _ = sa_index()

    # ① 单源写入 tracking_review
    for r in rd.get("tracking_reviews") or []:
        cid = r.get("candidate_id")
        cand = next((c for c in doc["candidates"] if c["candidate_id"] == cid), None)
        if cand:
            sync_tracking_review(cand, r, round_id)

    # ② 双档 / 映射到期 / SLA
    rounds = [{"as_of": iso((d or {}).get("as_of")),
               "round_id": (d or {}).get("round_id") or os.path.basename(p)}
              for p, d in all_rounds()]
    changes, as_of_iso = apply_status(doc, theme_doc, sa_map, rounds)

    # ③ change_log（append-only，去重）
    n_sync = sync_change_log(doc, rd, round_id, today)
    n_tier = append_tier_log(doc, changes, as_of_iso, today)
    doc["tracking_contract"] = RULE_VERSION
    doc["pool_tiers"] = {
        "rule_version": RULE_VERSION,
        "evaluated_as_of": as_of_iso,
        "core": sorted(c["candidate_id"] for c in doc["candidates"]
                       if c.get("tracking_tier") == "CORE"),
        "observe": sorted(c["candidate_id"] for c in doc["candidates"]
                          if c.get("tracking_tier") == "OBSERVE"),
        "not_applicable_retired": sorted(c["candidate_id"] for c in doc["candidates"]
                                         if c.get("tracking_tier_status") == "NOT_APPLICABLE_RETIRED"),
        "main_conclusion_policy": "只有 CORE 进主结论；OBSERVE 照常跟踪",
    }
    dump(CANDIDATES, doc, indent=2)

    # ④ theme_market 投影 / 重建
    how = write_theme_market(doc, mode)

    print("已写入 %s：tracking 同步 %d 条 · 档位变更 %d 条 · theme_market %s"
          % (RULE_VERSION, n_sync, n_tier, how))
    return check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
