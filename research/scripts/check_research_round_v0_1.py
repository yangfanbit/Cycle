#!/usr/bin/env python3
"""check_research_round_v0_1.py —— 研究轮次产物的**只读**校验（v0.81）。

检查范围：形状 / 枚举 / 日期窗口 / 来源分级 / 与当前研究对象集合对账 /
阶段维持一致性 / 计数自洽 / PIT 锚点 / 板块映射状态 / 禁用措辞 / 占位符。
★ 不核实外部网页内容（那是离线研究轮次里的人工动作，本脚本不联网）。

用法：--check
"""
import argparse
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CURRENT = os.path.join(REPO, "research", "current")
ROUND = os.path.join(CURRENT, "research_round_2026-11-08_v0_1.json")
CC = os.path.join(CURRENT, "current_candidates.json")

VERDICTS = {
    # 阶段复查（declared_phase 不变）
    "MAINTAINED_WITH_NEW_LEAD", "MAINTAINED_ADJACENT_EVIDENCE",
    "MAINTAINED_COVERAGE_GAP",
    # ★ v0.89：主题池新陈代谢（设计 docs/THEME_POOL_LIFECYCLE_v0_2.md）
    #   入池**自动**（AUTO_ADMITTED，走 admission_candidates，不经 theme_reviews）；
    #   退出**人工**（机器最高到 RETIRE_PENDING，RETIRED 需 approved_by）。
    "AUTO_ADMITTED", "PROPOSED_NEW", "PROPOSED_RETIRE", "PROPOSED_DROP",
    "RETIRE_PENDING", "PHASE_CHANGE",
}
TRACKING_STATES = {"ACTIVE", "RETIRE_PENDING", "RETIRED"}
TRACKING_VERDICTS = {"PROPOSED_RETIRE", "RETIRE_PENDING", "RETIRE_APPROVED",
                     "RETIRE_REJECTED", "KEEP_ACTIVE"}
TIERS = {"T1_OFFICIAL_ORIGINAL", "T1_OFFICIAL_LIST_PAGE", "T3_MEDIA_TRANSCRIPT"}
BANNED = ("买入", "卖出", "目标价", "仓位", "胜率", "评分",
          "TODO", "TBD", "PLACEHOLDER", "待回填")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# ★ v0.90（THEME_POOL_LIFECYCLE_v0_3 §5.1）：tracking evidence 六字段必填且非 null。
#   实测 2026-12-03 轮曾出现 as_of / t1_new_evidence_count 为 null，
#   而 current_candidates 另写一份值 —— 同一轮两套口径。这里改为硬失败。
TRACKING_EVIDENCE_FIELDS = (
    "amount_ratio_20_over_prev20", "as_of", "excess_60d_pp",
    "peak_date", "peak_drawdown_pct", "t1_new_evidence_count",
)
TRACKING_CRITERIA_KEYS = (
    "C1_peak_drawdown_le_-40", "C2_excess_60d_le_-15", "C3_no_t1_new_evidence",
)


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def latest_round():
    """默认校验**最新**轮次；旧轮次仍可用 --round 显式指定逐份复核。"""
    import glob
    fs = sorted(glob.glob(os.path.join(CURRENT, "research_round_*.json")))
    return fs[-1] if fs else ROUND


def check(round_path=None):
    errs = []
    rp = round_path or latest_round()
    if not os.path.exists(rp):
        print("FAIL 研究轮次产物不存在：%s" % rp)
        return 1
    d = load(rp)
    cc = load(CC)
    as_of = d.get("as_of")

    for k in ("artifact", "round_id", "as_of", "purpose", "scope",
              "sources", "theme_reviews", "new_watch_directions", "counts", "limits"):
        if not d.get(k):
            errs.append("缺必需字段 %s" % k)

    sc = d.get("scope") or {}
    if not (sc.get("from", "") <= sc.get("to", "") == as_of):
        errs.append("复查窗口与 as_of 不自洽（from <= to == as_of）")
    if sc.get("market_data_role") and "不参与阶段判定" not in sc["market_data_role"]:
        errs.append("未声明行情数据不参与阶段判定")

    # ① 来源：分级 / URL / 日期 / Tier 3 纪律
    for s in d.get("sources") or []:
        sid = s.get("source_id")
        if s.get("tier") not in TIERS:
            errs.append("非法来源分级：%s" % sid)
        if not str(s.get("url") or "").startswith(("http://", "https://")):
            errs.append("来源缺可核 URL：%s" % sid)
        if (s.get("date") or "") > (as_of or ""):
            errs.append("来源日期超过 as_of：%s" % sid)
        if not s.get("facts") or not s.get("not_claimed"):
            errs.append("来源缺 facts / not_claimed：%s" % sid)
        if s.get("tier") == "T3_MEDIA_TRANSCRIPT" and \
           "不单独承担结论" not in str(s.get("not_claimed")):
            errs.append("Tier 3 媒体转述必须声明不单独承担结论：%s" % sid)

    # ② 主题复查：覆盖 canonical 全部研究对象、阶段维持、PIT 锚点
    cc_ids = {c["candidate_id"] for c in cc.get("candidates") or []}
    cc_phase = {c["candidate_id"]: c.get("attention_state") for c in cc.get("candidates") or []}
    seen = set()
    verdict_counts = {}
    for r in d.get("theme_reviews") or []:
        cid = r.get("candidate_id")
        if cid in seen:
            errs.append("重复的 candidate_id：%s" % cid)
        seen.add(cid)
        if cid not in cc_ids and r.get("verdict") != "PROPOSED_NEW":
            errs.append("复查对象不在 current_candidates：%s" % cid)
        if r.get("verdict") not in VERDICTS:
            errs.append("非法 verdict：%s / %s" % (cid, r.get("verdict")))
        verdict_counts[r.get("verdict")] = verdict_counts.get(r.get("verdict"), 0) + 1
        # ★ v0.88：只有 PHASE_CHANGE 允许改产业机制阶段；PROPOSED_NEW 无既有阶段可比
        if r.get("verdict") not in ("PHASE_CHANGE", "PROPOSED_NEW") and \
           r.get("declared_phase") != cc_phase.get(cid):
            errs.append("阶段漂移（未声明 PHASE_CHANGE）：%s" % cid)
        if r.get("verdict") == "PHASE_CHANGE" and not r.get("phase_change_basis"):
            errs.append("PHASE_CHANGE 缺变更依据：%s" % cid)
        if not r.get("basis") or not r.get("next_research_question"):
            errs.append("复查缺 basis / 下一步问题：%s" % cid)
        n = r.get("new_evidence_count")
        if r.get("verdict") == "MAINTAINED_COVERAGE_GAP" and n != 0:
            errs.append("覆盖缺口却报新增证据：%s" % cid)
        if r.get("verdict") != "MAINTAINED_COVERAGE_GAP" and (not isinstance(n, int) or n < 1):
            errs.append("有新增证据的复查未计数：%s" % cid)
        a = r.get("market_anchor") or {}
        if a.get("as_of") != as_of or \
           a.get("basis") != "DECLARATION_DATE_AS_PIT_UPPER_BOUND":
            errs.append("PIT 锚点不等于声明日 / 口径被改：%s" % cid)
    # ★ v0.89：本轮**自动入池**的对象（admission_candidates）算已处理，
    #   不需要出现在 theme_reviews（它们是「新增」而非「复查」）。
    #   ★★ 且：**晚于该轮次才入池**的对象，历史轮次不要求覆盖
    #   （否则每次入池都会把历史轮次判 FAIL —— 那是「用当前池审判过去」，违反 PIT）。
    admitted_ids = {a.get("candidate_id") for a in (d.get("admission_candidates") or [])}
    late_admitted = {c.get("candidate_id") for c in cc.get("candidates") or []
                     if (c.get("admission") or {}).get("decided_at")
                     and c["admission"]["decided_at"] > (as_of or "")}
    missing = cc_ids - seen - admitted_ids - late_admitted
    if missing:
        errs.append("复查对象集合与 current_candidates 不一致：缺 %s"
                    % ", ".join(sorted(missing)))

    # ②b 研究跟踪状态复查（设计 THEME_POOL_LIFECYCLE_v0_1 §2）
    tr_list = d.get("tracking_reviews") or []
    tr_seen = set()
    for r in tr_list:
        cid = r.get("candidate_id")
        tr_seen.add(cid)
        if cid not in cc_ids:
            errs.append("跟踪复查对象不在 current_candidates：%s" % cid)
        if r.get("verdict") not in TRACKING_VERDICTS:
            errs.append("非法 tracking verdict：%s / %s" % (cid, r.get("verdict")))
        if r.get("to_state") not in TRACKING_STATES:
            errs.append("非法 tracking_state：%s" % cid)
        cr = r.get("criteria_result") or {}
        keys = TRACKING_CRITERIA_KEYS
        if any(k not in cr for k in keys):
            errs.append("跟踪复查缺三判据结果：%s" % cid)
        # ★ v0.90：三判据必须是**布尔**（null / 字符串一律 FAIL）。
        #   旧实现用 bool(cr[k])，null 会被静默当成 False，C3 的 schema 分叉因此看不出来。
        for k in keys:
            if not isinstance(cr.get(k), bool):
                errs.append("判据结果必须为布尔（true/false，不得为 null/字符串）：%s / %s"
                            % (cid, k))
        all_pass = all(cr.get(k) is True for k in keys)
        if r.get("to_state") == "RETIRED" and not all_pass:
            errs.append("RETIRED 但未同时满足三判据：%s" % cid)
        # ★ v0.89：机器最高只能到 RETIRE_PENDING（退出须人工批准，见 v0.2 §4）
        if r.get("to_state") == "RETIRE_PENDING" and not all_pass:
            errs.append("RETIRE_PENDING 但未同时满足三判据：%s" % cid)
        if r.get("to_state") == "ACTIVE" and all_pass and not r.get("keep_active_reason"):
            errs.append("三判据全过却保持 ACTIVE，缺人工理由：%s" % cid)
        if not r.get("basis"):
            errs.append("跟踪复查缺依据：%s" % cid)
        ev = r.get("evidence") or {}
        # ★ v0.90：evidence 六字段必填且非 null（schema 分叉的入口）
        missing = [k for k in TRACKING_EVIDENCE_FIELDS
                   if k not in ev or ev.get(k) is None]
        if missing:
            errs.append("跟踪证据六字段必填且非 null（缺 %s）：%s"
                        % (", ".join(missing), cid))
        as_of_val = ev.get("as_of")
        if as_of_val is not None and not DATE_RE.match(str(as_of_val)):
            errs.append("tracking evidence.as_of 非法（需 YYYY-MM-DD）：%s / %r"
                        % (cid, as_of_val))
        if r.get("to_state") == "RETIRED":
            for k in ("peak_drawdown_pct", "excess_60d_pp"):
                if not isinstance(ev.get(k), (int, float)):
                    errs.append("RETIRED 缺可核证据 %s：%s" % (k, cid))
            if ev.get("t1_new_evidence_count") != 0:
                errs.append("RETIRED 但本轮有 T1 新增证据：%s" % cid)
    if tr_list and (cc_ids - tr_seen - admitted_ids - late_admitted):
        errs.append("跟踪复查未覆盖全部对象：缺 %s"
                    % ", ".join(sorted(cc_ids - tr_seen - admitted_ids - late_admitted)))

    # ★ v0.89：退出侧人工闸门 —— current_candidates 里任何 RETIRED 必须带批准字段
    for c in cc.get("candidates") or []:
        if c.get("tracking_state") == "RETIRED":
            tr = c.get("tracking_review") or {}
            if not tr.get("approved_by") or not tr.get("approved_at"):
                errs.append("RETIRED 缺人工批准（approved_by/approved_at）：%s"
                            % c.get("candidate_id"))

    # ②c 自动入池候选（设计 THEME_POOL_LIFECYCLE_v0_2 §2）
    src_ids = {s.get("source_id") for s in d.get("sources") or []}
    for a in d.get("admission_candidates") or []:
        cid = a.get("candidate_id")
        for k in ("candidate_id", "display_name", "macro_theme",
                  "directly_on_mechanism", "source_refs"):
            if k not in a:
                errs.append("入池候选缺字段 %s：%s" % (k, cid))
        if a.get("directly_on_mechanism") is not True:
            errs.append("入池候选必须直接指向该主题机制（相邻方向不计）：%s" % cid)
        if not a.get("source_refs"):
            errs.append("入池候选缺 source_refs：%s" % cid)
        for sid in a.get("source_refs") or []:
            if sid not in src_ids:
                errs.append("入池候选引用了本轮不存在的来源：%s / %s" % (cid, sid))
        if a.get("board_mapping_status") == "NOT_MAPPED" and a.get("board_series"):
            errs.append("入池候选声明未映射却给了板块序列：%s" % cid)
        if a.get("board_mapping_status") == "NOT_MAPPED" and not a.get("board_mapping_reason"):
            errs.append("入池候选未映射必须写原因：%s" % cid)

    # ③ 新增观察方向：映射状态与板块一致、事件可核
    for w in d.get("new_watch_directions") or []:
        wid = w.get("direction_id")
        bs, st = w.get("board_series"), w.get("board_mapping_status")
        if st == "NOT_MAPPED" and bs:
            errs.append("声明未映射却给了板块序列：%s" % wid)
        if st == "EXACT_TITLE_KEYWORD_MATCH" and not bs:
            errs.append("声明精确匹配却缺板块序列：%s" % wid)
        if st == "NOT_MAPPED" and not w.get("board_mapping_reason"):
            errs.append("未映射必须写原因：%s" % wid)
        e = w.get("event") or {}
        if not str(e.get("url") or "").startswith(("http://", "https://")):
            errs.append("观察方向缺可核事件 URL：%s" % wid)
        if (e.get("date") or "") > (as_of or ""):
            errs.append("观察方向事件日期超过 as_of：%s" % wid)
        if not w.get("reason") or not w.get("caveat"):
            errs.append("观察方向缺理由 / 边界：%s" % wid)

    # ④ 计数自洽
    c = d.get("counts") or {}
    if c.get("sources") != len(d.get("sources") or []):
        errs.append("counts.sources 与列表不一致")
    if c.get("theme_reviews") != len(d.get("theme_reviews") or []):
        errs.append("counts.theme_reviews 与列表不一致")
    if c.get("new_watch_directions") != len(d.get("new_watch_directions") or []):
        errs.append("counts.new_watch_directions 与列表不一致")
    if c.get("verdicts") != verdict_counts:
        errs.append("counts.verdicts 与逐条 verdict 分组不一致")
    if c.get("tier3_media_only") != sum(1 for s in d.get("sources") or []
                                        if s.get("tier") == "T3_MEDIA_TRANSCRIPT"):
        errs.append("counts.tier3_media_only 与实际不一致")
    if "tracking_reviews" in d and c.get("tracking_reviews") != len(d.get("tracking_reviews") or []):
        errs.append("counts.tracking_reviews 与列表不一致")
    if "tracking_reviews" in d and c.get("retired") != sum(
            1 for r in d["tracking_reviews"] if r.get("to_state") == "RETIRED"):
        errs.append("counts.retired 与实际不一致")
    if "admission_candidates" in d and \
            c.get("admission_candidates") != len(d.get("admission_candidates") or []):
        errs.append("counts.admission_candidates 与列表不一致")

    # ⑤ 引用产物存在
    for f in d.get("referenced_artifacts") or []:
        if not os.path.exists(os.path.join(CURRENT, f)):
            errs.append("引用的产物不存在：%s" % f)

    # ⑥ 禁用措辞 / 占位符 / 裸 Markdown 由前端 RichText 处理，这里只查禁词
    blob = json.dumps(d, ensure_ascii=False)
    for w in BANNED:
        if w in blob:
            errs.append("出现禁止措辞或占位符：%s" % w)

    if errs:
        for e in errs:
            print("FAIL " + e)
        print("--check：%d 项 FAIL" % len(errs))
        return 1
    print("--check PASS · 轮次 %s（as_of %s）· 范围：形状 / 分级 / 日期 / 主题覆盖 /"
          " 阶段维持或显式 PHASE_CHANGE / 跟踪状态三判据（布尔强制） /"
          " 跟踪证据六字段必填 + as_of 必存 / 退出须人工批准 /"
          " 入池候选 A1–A5 形状 / PIT 锚点 / 计数 / 映射状态 /"
          " 禁用词（不联网核实外部网页）"
          " · 复查 %d 主题 · 跟踪复查 %d（RETIRED %d）· 入池候选 %d ·"
          " 新增观察方向 %d 条 · 来源 %d 条"
          % (os.path.basename(rp), as_of,
             len(d["theme_reviews"]), len(d.get("tracking_reviews") or []),
             sum(1 for r in (d.get("tracking_reviews") or []) if r.get("to_state") == "RETIRED"),
             len(d.get("admission_candidates") or []),
             len(d["new_watch_directions"]), len(d["sources"])))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", required=True)
    ap.add_argument("--round", default=None, help="指定轮次文件；默认取最新")
    a = ap.parse_args()
    return check(a.round)


if __name__ == "__main__":
    sys.exit(main())
