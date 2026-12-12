#!/usr/bin/env python3
"""admit_new_themes_v0_1.py —— 主题池**自动入池**（v0.89）。

## 依据

`docs/THEME_POOL_LIFECYCLE_v0_2.md`（2026-12-06 冻结）§2：ADMIT 判据 A1–A5
**全部机器可判** → 入池不需要人工审核；退出仍需人工（机器最高到 `RETIRE_PENDING`）。

> 使用者 2026-12-06 指令：「动态提案和入池，这个不需要人工审核，只有退出删除需要人工审核」。

## 判据（逐条可复现，不含人工判断）

- **A1** 机制级 T1 ≥ 1 条：`tier ∈ T1_*` 且 `doc_class ∈ 机制级集合`；
  ★ 同一篇稿件多栏目重复发布按 `title_sha256_16` 去重，只算 1 条。
- **A2** `macro_theme` 在**既有枚举**内（取值已出现在 current_candidates）。
- **A3** 与既有对象不重复（candidate_id / 归一化 display_name / 已占用的 board_series）。
- **A4** `directly_on_mechanism == true`（相邻方向不计）。
- **A5** 无交易性措辞。

## 纪律

- **先归档再改**：写 `current_candidates.json` 前先调 `archive_current_round.py`。
- **append-only**：`change_log[]` 只追加；已存在对象**不覆盖**（幂等，记为 SKIPPED）。
- **不自动选代表股**：入池不产生任何个股清单；无映射标 `NO_MAPPED_SERIES`。
- **PROVISIONAL ≠ VERIFIED**：入池状态固定为 THEME_FORMING + RESEARCHING + PROVISIONAL。

## 用法

    python research/scripts/admit_new_themes_v0_1.py --write   # 归档 + 入池 + 写日志
    python research/scripts/admit_new_themes_v0_1.py --check   # 只读校验
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CURRENT = os.path.join(REPO, "research", "current")
CC = os.path.join(CURRENT, "current_candidates.json")
LOG = os.path.join(CURRENT, "theme_admission_log_v0_1.json")
# ★ 入池前快照单独放，不走 archive_current_round.py：
#   该工具按 snapshot_date 命名，而同一 snapshot_date 可能被多次变更
#   （v0.88 补 tracking_state 时就没换 snapshot_date）→ 会误报「同名不同内容」并拒绝。
#   这里用「日期 + 内容 sha」命名，天然不冲突、可幂等。
PRE_DIR = os.path.join(CURRENT, "candidates_archive", "pre_admission")

CRITERIA_VERSION = "THEME_POOL_LIFECYCLE_v0_2"
T1_TIERS = {"T1_OFFICIAL_ORIGINAL", "T1_OFFICIAL_LIST_PAGE"}

# A1 的 doc_class 判定：标题正则（不靠人工标注，保证可复现）
# ★ 顺序敏感：先判「文件类」，再判「新闻类」——「工作动态」里的新闻稿
#   常在标题写「联合发布…重点项目」，实质是报道而非文件，不能算机制级文件。
DOC_CLASS_RULES = (
    ("GUIDANCE", r"指导意见|实施意见|若干意见"),
    ("PLAN", r"方案|规划|行动计划"),
    ("STANDARD_DRAFT", r"公示|征求意见|标准制修订计划"),
    ("NOTICE", r"通知|公告|通告|复函|批复|决定|办法"),
    ("STATISTICS", r"统计公报|运行情况|统计数据"),
    # 新闻类（非文件）：工作动态 / 新闻发布 / 会议报道
    ("NEWS", r"联合发布|发布(会)?|召开|举行|调研|座谈|签约|揭牌|通报会|发布会"),
)
MECHANISM_DOC_CLASSES = {"GUIDANCE", "PLAN", "NOTICE", "STANDARD_DRAFT", "STATISTICS"}
TAXONOMY_DB = os.path.join(REPO, "research", "database", "cycle_research.db")

BANNED = ("买入", "卖出", "目标价", "仓位", "胜率", "评分",
          "TODO", "TBD", "PLACEHOLDER", "待回填")


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def dump(p, d):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(d, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def sha16(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def doc_class(title):
    for name, pat in DOC_CLASS_RULES:
        if re.search(pat, title or ""):
            return name
    return "OTHER"


def norm_name(s):
    """A3 归一化：去空白、去括号内容（含全角）。"""
    s = re.sub(r"[（(][^）)]*[）)]", "", s or "")
    return re.sub(r"\s+", "", s)


def latest_round():
    import glob
    fs = sorted(glob.glob(os.path.join(CURRENT, "research_round_*.json")))
    return fs[-1] if fs else None


def t1_mechanism_sources(round_doc, refs):
    """A1：从 source_refs 取来源，筛机制级 T1，按标题指纹去重。

    返回 (kept, dropped)，dropped 逐条写原因 —— 「取不到」≠「没有」。
    """
    by_id = {s.get("source_id"): s for s in (round_doc.get("sources") or [])}
    kept, dropped, seen = [], [], {}
    for sid in refs or []:
        s = by_id.get(sid)
        if not s:
            dropped.append({"source_ref": sid, "reason": "SOURCE_NOT_IN_ROUND"})
            continue
        if s.get("tier") not in T1_TIERS:
            dropped.append({"source_ref": sid, "reason": "NOT_T1",
                            "tier": s.get("tier")})
            continue
        dc = doc_class(s.get("title"))
        if dc not in MECHANISM_DOC_CLASSES:
            dropped.append({"source_ref": sid, "reason": "NOT_MECHANISM_DOC",
                            "doc_class": dc})
            continue
        h = sha16(s.get("title") or "")
        if h in seen:
            # ★ 同稿多栏目重复发布：只算 1 条，但逐条记录，不静默吞掉
            dropped.append({"source_ref": sid, "reason": "DUPLICATE_TITLE",
                            "same_as": seen[h], "title_sha256_16": h})
            continue
        seen[h] = sid
        kept.append({"source_ref": sid, "doc_class": dc, "date": s.get("date"),
                     "title": s.get("title"), "url": s.get("url"),
                     "title_sha256_16": h})
    return kept, dropped


def macro_theme_roots():
    """A2 的枚举来源：CMTR v1（`themes` 表的根节点）。

    ★ 不读「当前候选用到的 macro_theme 集合」——那会让新方向永远进不来；
      正确口径是「在 taxonomy 定义的宏观主题枚举内」。库缺失时返回 None（显式 SKIP，不静默通过）。
    """
    if not os.path.exists(TAXONOMY_DB):
        return None
    import sqlite3
    con = sqlite3.connect("file:%s?mode=ro" % TAXONOMY_DB, uri=True)
    try:
        rows = con.execute(
            "SELECT name FROM themes WHERE parent_theme_id IS NULL "
            "AND theme_type='industry'").fetchall()
    finally:
        con.close()
    return {r[0] for r in rows if r[0]}


def judge(ac, round_doc, cc):
    """跑 A1–A5，返回 (criteria_result, reasons, kept_t1, dropped_t1)。"""
    reasons = []
    kept, dropped = t1_mechanism_sources(round_doc, ac.get("source_refs"))

    # A1
    a1 = len(kept) >= 1
    if not a1:
        reasons.append("A1 未达：机制级 T1 去重后 0 条（原始引用 %d 条）"
                       % len(ac.get("source_refs") or []))

    # A2：macro_theme 必须在 CMTR v1 根主题枚举内
    roots = macro_theme_roots()
    if roots is None:
        a2 = False
        reasons.append("A2 无法判定：taxonomy 库缺失（%s）" % TAXONOMY_DB)
    else:
        a2 = ac.get("macro_theme") in roots
        if not a2:
            reasons.append("A2 未达：macro_theme=%r 不在 CMTR v1 根主题枚举 %s"
                           % (ac.get("macro_theme"), sorted(roots)))

    # A3：去重
    existing_ids = {c.get("candidate_id") for c in (cc.get("candidates") or [])}
    existing_names = {norm_name(c.get("display_name")) for c in (cc.get("candidates") or [])}
    existing_boards = {b for b in (c.get("board_series") for c in (cc.get("candidates") or []))
                       if b}
    dup = []
    if ac.get("candidate_id") in existing_ids:
        dup.append("candidate_id")
    if norm_name(ac.get("display_name")) in existing_names:
        dup.append("display_name")
    if ac.get("board_series") and ac["board_series"] in existing_boards:
        dup.append("board_series")
    a3 = not dup
    if not a3:
        reasons.append("A3 未达：与既有对象重复（%s）" % "、".join(dup))

    # A4：直接性
    a4 = ac.get("directly_on_mechanism") is True
    if not a4:
        reasons.append("A4 未达：directly_on_mechanism 不为 true（相邻方向不计）")

    # A5：禁词
    blob = json.dumps(ac, ensure_ascii=False)
    hits = [w for w in BANNED if w in blob]
    a5 = not hits
    if not a5:
        reasons.append("A5 未达：出现禁止措辞 %s" % "、".join(hits))

    return ({"A1_mechanism_t1_ge_1": a1, "A2_theme_in_taxonomy": a2,
             "A3_not_duplicate": a3, "A4_directly_on_mechanism": a4,
             "A5_no_banned_word": a5}, reasons, kept, dropped)


def build_candidate(ac, kept, round_doc, as_of, round_id):
    """构造完整 candidate。★ 所有文本都由证据派生或如实声明 PROVISIONAL，不编造。"""
    ev = []
    for k in kept:
        ev.append({
            "claim": k["title"],
            "event_date": k["date"],
            "source_id": k["source_ref"],
            "url": k["url"],
            "publisher": None,  # 由 sources 派生，见下
            "direction": "SUPPORTIVE",
        })
    by_id = {s.get("source_id"): s for s in (round_doc.get("sources") or [])}
    for e in ev:
        e["publisher"] = (by_id.get(e["source_id"]) or {}).get("publisher")

    dates = sorted(k["date"] for k in kept if k.get("date"))
    n = len(kept)
    return {
        "candidate_id": ac["candidate_id"],
        "display_name": ac["display_name"],
        "macro_theme": ac["macro_theme"],
        "theme_type": ac.get("theme_type") or "concept",
        "attention_state": "THEME_FORMING",
        "candidate_status": "RESEARCHING",
        "board_series": ac.get("board_series"),
        "board_mapping_status": ac.get("board_mapping_status") or "NOT_MAPPED",
        "board_mapping_reason": ac.get("board_mapping_reason"),
        "core_narrative": ac.get("core_narrative"),
        "drivers": ac.get("drivers") or [],
        "narrative_types": ac.get("narrative_types") or [],
        "evidence": ev,
        "phase_evidence": {"breadth": "EMERGING", "information_marginal": "EMERGING",
                           "narrative": "PRESENT"},
        "phase_window": {"start": dates[0] if dates else None, "end": None},
        "reference_cases": [],
        "research_questions": ac.get("research_questions") or [],
        "uncertainty_notes": (ac.get("uncertainty_notes") or []) + [
            "★ 本对象由 %s 按 %s 自动入池（decided_by=MACHINE）；"
            "入池只表示「立项待研究」，不表示产业已成势。" % (CRITERIA_VERSION, "A1–A5"),
        ],
        "conflict_notes": [],
        "source_summary": "自动入池时登记 %d 条机制级 T1（按标题指纹去重后）。" % n,
        "snapshot_date": as_of,
        "last_updated": as_of,
        "stage_review": {
            "status": "PROVISIONAL",
            "declared_phase": "THEME_FORMING",
            "reviewed_at": as_of,
            "review_round": round_id,
            "basis": "自动入池，阶段取最保守档（THEME_FORMING）；"
                     "尚无行情映射与多轮证据，待后续研究轮次人工评审。",
        },
        "tracking_state": "ACTIVE",
        "tracking_review": {
            "reviewed_at": as_of,
            "verdict": "KEEP_ACTIVE",
            "criteria_version": CRITERIA_VERSION,
            "basis": "刚入池且无行情映射 → C1/C2 不可算（null），不构成退出条件；"
                     "退出须人工批准（见 THEME_POOL_LIFECYCLE_v0_2 §4）。",
            "criteria_result": {"C1_peak_drawdown_le_-40": None,
                                "C2_excess_60d_le_-15": None,
                                "C3_no_t1_new_evidence": False},
            "evidence": {"peak_drawdown_pct": None, "excess_60d_pp": None,
                         "t1_new_evidence_count": n, "as_of": None,
                         "note": "无映射 → 行情判据不可计算，不是「为零」"},
        },
        "admission": {
            "decided_by": "MACHINE",
            "criteria_version": CRITERIA_VERSION,
            "decided_at": as_of,
            "criteria_result": None,  # 由调用方填
            "source_refs": [k["source_ref"] for k in kept],
            "round_ref": round_id,
        },
    }


def build():
    rp = latest_round()
    if not rp:
        raise RuntimeError("找不到研究轮次产物")
    round_doc = load(rp)
    round_id = os.path.basename(rp)
    as_of = round_doc.get("as_of")
    cc = load(CC)

    acs = round_doc.get("admission_candidates") or []
    existing_ids = {c.get("candidate_id") for c in (cc.get("candidates") or [])}
    decisions, added = [], []

    for ac in acs:
        cid = ac.get("candidate_id")
        if cid in existing_ids:
            decisions.append({"candidate_id": cid, "decision": "SKIPPED_ALREADY_IN_POOL",
                              "decided_by": "MACHINE",
                              "reason": "对象已在池内（幂等：不覆盖、不改历史）"})
            continue
        cr, reasons, kept, dropped = judge(ac, round_doc, cc)
        if not all(cr.values()):
            decisions.append({"candidate_id": cid, "decision": "REJECTED",
                              "decided_by": "MACHINE", "criteria_result": cr,
                              "reason": "；".join(reasons),
                              "t1_kept": kept, "t1_dropped": dropped})
            continue
        cand = build_candidate(ac, kept, round_doc, as_of, round_id)
        cand["admission"]["criteria_result"] = cr
        added.append(cand)
        decisions.append({"candidate_id": cid, "decision": "ADMITTED",
                          "decided_by": "MACHINE", "criteria_result": cr,
                          "t1_kept": kept, "t1_dropped": dropped,
                          "reason": "A1–A5 全部满足 → 自动入池（THEME_FORMING/RESEARCHING/PROVISIONAL）"})

    log = {
        "artifact": "theme_admission_log",
        "artifact_version": "0.1",
        "purpose": "主题池自动入池的机器判定留痕（A1–A5 逐条）；退出仍由人工批准",
        "as_of": as_of,
        "criteria_version": CRITERIA_VERSION,
        "round_ref": round_id,
        "decisions": decisions,
        "counts": {
            "considered": len(acs),
            "admitted": sum(1 for d in decisions if d["decision"] == "ADMITTED"),
            "rejected": sum(1 for d in decisions if d["decision"] == "REJECTED"),
            "skipped": sum(1 for d in decisions if d["decision"].startswith("SKIPPED")),
        },
        "limits": [
            "本日志只记录 ADMIT；退出（RETIRE/DROP）不由本脚本产生，机器最高只到 RETIRE_PENDING，须人工批准。",
            "入池不产生任何个股清单：无映射标 NO_MAPPED_SERIES，代表股只能来自 stage_review 显式点名。",
            "PROVISIONAL ≠ VERIFIED：入池只表示立项待研究。",
        ],
    }
    return cc, added, log, as_of


def snapshot_before(cc, as_of):
    """入池前快照（不可变、幂等）：同日同内容只落一次。返回 (相对路径, sha256)。"""
    os.makedirs(PRE_DIR, exist_ok=True)
    text = json.dumps(cc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    name = "current_candidates_%s_%s.json" % (as_of, h[:12])
    dest = os.path.join(PRE_DIR, name)
    if not os.path.exists(dest):
        with open(dest, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    rel = os.path.relpath(dest, REPO)
    return rel, h


def write():
    cc, added, log, as_of = build()
    if added:
        # ★ 先快照再改
        rel, h = snapshot_before(cc, as_of)
        print("✓ 入池前快照：%s（sha256 %s…）" % (rel, h[:12]))
        log["pre_admission_snapshot"] = {"path": rel, "sha256": h}
        cc["candidates"] = (cc.get("candidates") or []) + added
        cc.setdefault("change_log", []).extend([{
            "changed_at": as_of,
            "change_type": "ADMIT",
            "candidate_id": c["candidate_id"],
            "from": None,
            "to": "ACTIVE",
            "decided_by": "MACHINE",
            "criteria_version": CRITERIA_VERSION,
            "basis": "A1–A5 全部满足（自动入池）；初始 THEME_FORMING + RESEARCHING + PROVISIONAL",
            "evidence": {"source_refs": c["admission"]["source_refs"],
                         "criteria_result": c["admission"]["criteria_result"]},
            "note": "只新增对象，不改既有对象的任何字段",
        } for c in added])
        cc["current_candidates_version"] = "1.2"
        cc["tracking_contract"] = CRITERIA_VERSION
        cc["tracking_snapshot_date"] = as_of
        # ★ snapshot_date 随「证据截止日」推进（本轮新增了 10-30 的文件）
        cc["snapshot_date"] = as_of
        dump(CC, cc)
        print("✓ 入池 %d 个：%s" % (len(added), ", ".join(c["candidate_id"] for c in added)))
    else:
        print("= 无需入池（0 个达标）—— 不写 current_candidates，仅写判定日志")
    dump(LOG, log)
    print("✓ 判定日志：%d 条（ADMITTED %d / REJECTED %d / SKIPPED %d）"
          % (log["counts"]["considered"], log["counts"]["admitted"],
             log["counts"]["rejected"], log["counts"]["skipped"]))
    return 0


def check():
    errs = []
    if not os.path.exists(LOG):
        print("FAIL 入池日志不存在：%s" % LOG)
        return 1
    log = load(LOG)
    cc = load(CC)
    rp = os.path.join(CURRENT, log.get("round_ref") or "")
    if not os.path.exists(rp):
        print("FAIL 入池日志引用的轮次不存在：%s" % log.get("round_ref"))
        return 1
    round_doc = load(rp)

    if log.get("criteria_version") != CRITERIA_VERSION:
        errs.append("判据版本不是 %s：%s" % (CRITERIA_VERSION, log.get("criteria_version")))

    by_id = {c.get("candidate_id"): c for c in (cc.get("candidates") or [])}
    for d in log.get("decisions") or []:
        cid = d.get("candidate_id")
        if d.get("decided_by") != "MACHINE":
            errs.append("入池判定必须由机器执行：%s" % cid)
        if d.get("decision") == "ADMITTED":
            c = by_id.get(cid)
            if not c:
                errs.append("日志记为 ADMITTED 但池内不存在：%s" % cid)
                continue
            adm = c.get("admission") or {}
            if adm.get("decided_by") != "MACHINE":
                errs.append("池内对象缺 admission.decided_by=MACHINE：%s" % cid)
            if adm.get("criteria_version") != CRITERIA_VERSION:
                errs.append("池内对象判据版本不符：%s" % cid)
            if not adm.get("source_refs"):
                errs.append("池内对象缺 source_refs：%s" % cid)
            # ★ 追溯：source_refs 必须能在该轮次里找到，且仍是机制级 T1
            kept, _ = t1_mechanism_sources(round_doc, adm.get("source_refs"))
            if not kept:
                errs.append("入池对象无可核机制级 T1（source_refs 追溯失败）：%s" % cid)
            # ★ 初始状态固定（不得自动给强状态）
            if c.get("attention_state") != "THEME_FORMING":
                errs.append("自动入池对象的阶段必须是 THEME_FORMING：%s" % cid)
            if c.get("candidate_status") != "RESEARCHING":
                errs.append("自动入池对象的状态必须是 RESEARCHING：%s" % cid)
            if (c.get("stage_review") or {}).get("status") != "PROVISIONAL":
                errs.append("自动入池对象的评审必须是 PROVISIONAL：%s" % cid)
            if c.get("tracking_state") != "ACTIVE":
                errs.append("自动入池对象必须是 ACTIVE（退出须人工）：%s" % cid)
        if d.get("decision") == "REJECTED" and not d.get("reason"):
            errs.append("拒绝必须写原因：%s" % cid)

    # ★ 退出侧：机器不得产生 RETIRED
    for c in cc.get("candidates") or []:
        if c.get("tracking_state") == "RETIRED":
            tr = c.get("tracking_review") or {}
            if not tr.get("approved_by") or not tr.get("approved_at"):
                errs.append("RETIRED 缺人工批准字段（approved_by/approved_at）：%s"
                            % c.get("candidate_id"))

    # ★ 计数自洽
    ds = log.get("decisions") or []
    cnt = log.get("counts") or {}
    if cnt.get("considered") != len(ds):
        errs.append("counts.considered 与逐条不一致")
    for k, v in (("admitted", "ADMITTED"), ("rejected", "REJECTED")):
        if cnt.get(k) != sum(1 for d in ds if d.get("decision") == v):
            errs.append("counts.%s 与逐条不一致" % k)

    # ★ 禁词
    blob = json.dumps(log, ensure_ascii=False)
    for w in BANNED:
        if w in blob:
            errs.append("日志出现禁止措辞：%s" % w)

    # ★ v0.90：主题池 v0.3 治理不变量（docs/THEME_POOL_LIFECYCLE_v0_3.md）
    #   双档 OBSERVE/CORE · 三处同源（round/candidates/theme_market/change_log）·
    #   映射复核到期 · 阶段复审 60 天 SLA · 对象集合不变。
    #   放进这条已在 CI 的门禁，避免「新脚本没人跑」→ schema 分叉再次发生。
    try:
        import refresh_theme_pool_v0_3 as TP
        errs.extend(TP.collect_errors())
    except Exception as e:  # noqa: BLE001
        errs.append("主题池 v0.3 校验无法执行：%s" % e)

    if errs:
        for e in errs:
            print("FAIL " + e)
        print("--check：%d 项 FAIL" % len(errs))
        return 1
    print("--check PASS · 范围：判据版本 / 机器判定留痕 / 入池对象可追溯（A1 重算）/"
          " 初始状态固定（THEME_FORMING+RESEARCHING+PROVISIONAL+ACTIVE）/"
          " 退出必须带人工批准 / 计数自洽 / 禁用词 /"
          " 主题池 v0.3（双档 OBSERVE·CORE / 三处同源 / 映射复核到期 / 复审 60 天 SLA）"
          " · 候选 %d 条（ADMITTED %d / REJECTED %d / SKIPPED %d）· 轮次 %s"
          % (cnt.get("considered", 0), cnt.get("admitted", 0),
             cnt.get("rejected", 0), cnt.get("skipped", 0), log.get("round_ref")))
    return 0


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args()
    return write() if a.write else check()


if __name__ == "__main__":
    sys.exit(main())
