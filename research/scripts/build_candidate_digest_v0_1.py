#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build_candidate_digest_v0_1.py —— 统一「当前候选前瞻」汇总产物（v0.38）。

把四类来源合并成**一份**候选池，按可解释规则分组排序：
  · current_candidates.json       当前研究对象（6 个，研究记录 2026-10-23）
  · forward_observation_v0_2.json 专项前瞻候选（生肖 / 流感 / 台海）
  · pattern_discovery_v0_9.json   自动发现的当前/下月窗口（204 条，含双层时点资格）
  · market_snapshots/index.json   本期快照状态（已签发/草稿）

★ 合并只按**明确 ID**；名称相近不合并（宁可分开）。
★ 排序是**研究浏览优先顺序**，不是收益预测：G1 历史重复+OOS+时间优势 → G2 结构参照/催化临近 →
  G3 有当前事实但历史证据不足 → G4 探索/陈旧/无法检验/时点不可发现。
★ ★★ G1/G2 额外要求 `pit_eligible_years >= 1`：只在回看时成立（当年无法被发现）的窗口一律降到 G4，
  否则等于用未来信息给它排序。
★ 所有日期原样保留（price_as_of / research_as_of / snapshot_status），不把旧数据改成最新。
"""
from __future__ import annotations

import argparse, json, os, re, sqlite3, sys, time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CURRENT = os.path.join(REPO, "research", "current")
OUT_RE = re.compile(r"candidate_digest_v0_(\d+)\.json$")
SEC_DB = os.path.join(REPO, "research", "database", "cycle_research.db")

# ★★ v0.65：三类对象**不再共用一组六条精选**。
#   `sections` 明确给出三个互不替代的入口：当前研究主题（全部）/ 季节窗口预览 / 专项假设。
#   卡片同时带 `discovery`（来源类别 · 方法版本 · as_of · 覆盖 · 跟踪入口）与
#   `stock_gap_reason`（缺股**原因**，不是一律「没有成分」）。
SOURCE_CLASS = {
    "SEASONAL_WINDOW": "MONTHLY_RETURN_PATTERN",      # 月度收益模式（自动发现）
    "SPECIAL_HYPOTHESIS": "SPECIAL_HYPOTHESIS",        # 人工预设假设的历史检验
    "CURRENT_OBJECT": "CURRENT_THEME_EVIDENCE",        # 当前主题证据研究
}
# ★ 缺股原因三分 —— 前端必须分开显示，不能统一写成「没有可核实的成分」
STOCK_GAP_TEXT = {
    "NO_HISTORICAL_CONSTITUENTS":
        "行业板块没有已接入的历史成分数据 → 不绑个股（不用当前成分冒充当年成分）",
    "NO_SECURITY_MAPPING":
        "当前研究主题尚未建立 A 股标的映射 → 不列个股",
    "HYPOTHESIS_NO_SECURITY_LINK":
        "专项假设未接入个股列表 → 不列个股",
}
# ★★ 当前研究主题的**可核验**标的映射（v0_20）。
#   唯一来源：既有 `theme_market_v0_1.json` 的**人工声明参照池**（reference_stocks）。
#   同一来源也派生 `current_candidates.mapping_review_status`（见 refresh_theme_pool_v0_3.py），
#   因此 digest 不再另建一份名单，也不读历史 campaign 的 `securities` 表。
#
#   构建时逐条校验（任一不过 → 丢弃并写入 `dropped[]`，绝不静默输出）：
#     ① 只取 reference_stocks 中 `verified == true` 的条目；
#     ② 名称必须在既有 `evidence[].claim` / `core_narrative` / `stage_review.basis`
#        正文中**逐字出现**；简称映射按参照池 basis 里登记的「正文「X」」解析，
#        单独标 `ENTITY_MAPPED`（不当作逐字点名）；
#     ③ 每条附 evidence_id（或字段名）+ 原文片段 + mapping_type + confidence。
#
#   ★ 只收「研究正文点名的公司」，**不是**历史代表股、不是推荐、不参与排序。
#   ★ 不自动抽取同段并列的其他公司：参照池是人工登记边界，避免把一段并列名单扩成标的清单。
THEME_MARKET = os.path.join(CURRENT, "theme_market_v0_1.json")

MAPPING_TYPE_RULE = {
    "EXPLICIT_IN_NARRATIVE": "直接点名公司：名称在研究正文中逐字出现",
    "EXPLICIT_IN_STAGE_REVIEW": "直接点名公司：名称在阶段复审正文中逐字出现",
    "RESEARCHER_DECLARED_SUPPLY_CHAIN":
        "产业链环节明确可对应：既有参照池人工声明 + 名称在证据正文中逐字出现",
    "NARRATIVE_ENTITY_MAPPED": "正文以简称出现，实体对应到参照池名称（如「长安」→ 长安汽车）",
}
MAPPING_TYPE_LABEL = {
    "EXPLICIT_IN_NARRATIVE": "直接点名公司",
    "EXPLICIT_IN_STAGE_REVIEW": "直接点名公司",
    "RESEARCHER_DECLARED_SUPPLY_CHAIN": "产业链环节明确可对应",
    "NARRATIVE_ENTITY_MAPPED": "正文简称实体对应",
}
CONFIDENCE_GRADE_RULE = {
    "HIGH": "出处 evidence_strength=STRONG，且名称逐字出现",
    "MEDIUM": "出处 evidence_strength=MEDIUM，或名称只出现在 core_narrative / stage_review",
    "LOW": "出处 evidence_strength=WEAK（含单日行情列举），或简称实体对应",
}
REASON_CODES = {
    "POLICY_ONLY_NO_NAMED_COMPANY": "证据均为政策文件，正文只列设施 / 环节，未点名任何公司或证券",
    "CROSS_INDUSTRY": "事件跨多个行业，单一题材无法对应到可核证券",
    "NO_EVIDENCE": "没有可核证据条目",
    "NAMED_NOT_IN_REFERENCE_POOL": "正文点名了公司，但均未进入既有 verified 参照池",
}


def load_theme_market():
    """只读既有主题市场产物，取人工声明的 reference_stocks（不联网、不重算）。"""
    if not os.path.exists(THEME_MARKET):
        return {}
    with open(THEME_MARKET, encoding="utf-8") as fh:
        doc = json.load(fh)
    return {t.get("candidate_id"): t for t in (doc.get("themes") or [])}


def _quote(text, name, pad=14):
    i = text.find(name)
    if i < 0:
        return None
    return text[max(0, i - pad): i + len(name) + pad]


def _alias_of(stock):
    """参照池 basis 里「正文「X」」是人工登记的简称；没有则按全名逐字校验。"""
    m = re.search(r"正文「([^」]+)」", stock.get("basis") or "")
    return m.group(1) if m else (stock.get("name") or "")


def _basis_code_of(stock):
    """沿用 `theme_market` 既有枚举：EXPLICIT_IN_NARRATIVE / EXPLICIT_IN_STAGE_REVIEW /
    RESEARCHER_DECLARED_SUPPLY_CHAIN / NARRATIVE_ENTITY_MAPPED。"""
    return (stock.get("basis") or "").split("（")[0].strip()


def _locate(x, needle):
    """在既有正文里定位名称：先 evidence（按文件顺序），再 core_narrative，再 stage_review.basis。

    同名在多条 evidence 出现时，优先非「反向证据」、再按证据强度、再按文件顺序。
    返回 (evidence_id, field, quote, evidence_strength)；找不到返回四个 None。
    """
    rank = {"STRONG": 3, "MEDIUM": 2, "WEAK": 1}
    hits = []
    for i, e in enumerate(x.get("evidence") or []):
        claim = e.get("claim") or ""
        q = _quote(claim, needle)
        if q:
            hits.append((("反向证据" not in claim), rank.get(e.get("evidence_strength"), 0), -i,
                         e.get("evidence_id"), q, e.get("evidence_strength")))
    if hits:
        _, _, _, ev_id, q, strength = max(hits, key=lambda h: h[:3])
        return ev_id, "evidence", q, strength
    q = _quote(x.get("core_narrative") or "", needle)
    if q:
        return None, "core_narrative", q, None
    q = _quote((x.get("stage_review") or {}).get("basis") or "", needle)
    if q:
        return None, "stage_review", q, None
    return None, None, None, None


def _grade(mapping_type, field, strength):
    """映射置信分级（不是概率；只反映出处强度与名称对应方式）。"""
    if mapping_type == "NARRATIVE_ENTITY_MAPPED":
        return "LOW"
    if field == "evidence":
        return {"STRONG": "HIGH", "MEDIUM": "MEDIUM", "WEAK": "LOW"}.get(strength, "MEDIUM")
    return "MEDIUM"


def _reason_code_of(x, theme):
    """无映射时给出**可机读**的原因码；这是合法结论，不为好看而填。"""
    ev = x.get("evidence") or []
    types = {e.get("source_type") for e in ev if e.get("source_type")}
    if not ev:
        return "NO_EVIDENCE"
    if types == {"POLICY"}:
        return "POLICY_ONLY_NO_NAMED_COMPANY"
    if (theme or {}).get("reference_stocks"):
        return "NAMED_NOT_IN_REFERENCE_POOL"
    if "POLICY" in types:
        return "POLICY_ONLY_NO_NAMED_COMPANY"
    return "NO_EVIDENCE"


def related_securities_of(x, theme):
    """当前研究主题 → 投射既有 verified 参照池；无映射时给出原因码与下一步。"""
    items, dropped = [], []
    for s in ((theme or {}).get("reference_stocks") or []):
        series_id, name = s.get("series_id") or "", s.get("name") or ""
        if not s.get("verified"):
            dropped.append({"name": name or series_id,
                            "reason": "参照池条目未经既有行情库校验（verified=false）"})
            continue
        if not series_id or not name:
            dropped.append({"name": name or series_id,
                            "reason": "参照池条目缺 series_id 或 name"})
            continue
        alias = _alias_of(s)
        mapping_type = _basis_code_of(s)
        if mapping_type not in MAPPING_TYPE_RULE:
            dropped.append({"name": name,
                            "reason": "参照池 basis 不在既有枚举内（%s）" % (s.get("basis"),)})
            continue
        ev_id, field, quote, strength = _locate(x, alias)
        if not quote:
            dropped.append({"name": name,
                            "reason": "既有 evidence / core_narrative / stage_review 正文未逐字出现「%s」"
                                      % alias})
            continue
        ticker = series_id[2:] if series_id[:2] in ("sh", "sz") else series_id
        items.append({
            "security_id": series_id,
            "name": name,
            "ticker": ticker,
            "basis": ("研究正文枚举点名" if field == "core_narrative"
                      else "阶段复审正文点名" if field == "stage_review"
                      else "证据条目点名"),
            "mapping_type": mapping_type,
            "mapping_type_label": MAPPING_TYPE_LABEL[mapping_type],
            "evidence_id": ev_id,
            "quote": quote,
            "confidence": {
                "grade": _grade(mapping_type, field, strength),
                "basis": "参照池 verified=true；出处=%s%s" % (
                    field, ("（%s，%s）" % (ev_id, strength)) if ev_id else ""),
                "is_probability": False,
            },
            "review_status": "PROVISIONAL",
        })
    out = {
        "status": "MAPPED" if items else "NOT_MAPPED",
        "label": "当前相关标的",
        "nature": "研究正文点名的公司；**不是**历史代表股，也不是选股清单，不参与排序",
        "basis_rule": ("只投射既有 theme_market_v0_1.reference_stocks（人工声明并 verified 的参照池）；"
                       "每条必须在既有 evidence / core_narrative / stage_review 正文中逐字出现"
                       "（简称映射按参照池登记的「正文「X」」解析，标 NARRATIVE_ENTITY_MAPPED）；"
                       "附 evidence_id + 原文片段 + mapping_type + confidence。"
                       "未进参照池的公司不自动纳入；不选股、不打分、不排序。"),
        "as_of": iso(x.get("snapshot_date")),
        "mapping_type_rule": MAPPING_TYPE_RULE,
        "confidence_grade_rule": CONFIDENCE_GRADE_RULE,
        "review_status": "PROVISIONAL",
        "review_note": ("本轮投射/复核的映射均为 PROVISIONAL：出处与原文可核，"
                        "但未由 ThreeC Agent 审查；不改阶段、不打分、不排序。"),
        "items": items,
    }
    if not items:
        code = _reason_code_of(x, theme)
        out["reason_code"] = code
        out["reason"] = "%s → 尚未建立标的映射" % REASON_CODES[code]
        out["what_is_needed"] = ("若后续研究正文给出具名公司 / 证券，需由人工登记到 "
                                 "theme_market REFERENCE_STOCKS 并附出处；不以行业常识代填")
    if dropped:
        out["dropped"] = dropped
    return out


def _has_stocks(card):
    """★★ 个股有无的口径**按类型分开**：
    - 当前研究主题 → `related_securities.status == MAPPED`（「当前相关标的」，不是历史代表股）
    - 季节窗口 / 专项假设 → `representative_stocks` 非空
    两套语义不得互相顶替，所以不能只看一个字段。"""
    if card.get("kind") == "CURRENT_OBJECT":
        return (card.get("related_securities") or {}).get("status") == "MAPPED"
    return bool(card.get("representative_stocks"))


# ================================================================ 一句话结论（v0_19）
#
# ★★ 目的：首页要回答「这张卡说明了什么」，而不是让使用者自己从十几个字段里拼。
# `verdict` 是**本卡已登记事实的一句话复述**，不是新增研究判断：
#   · 只能读本卡已有字段（见 `VERDICT_BASIS_*`）；
#   · 不引入新数字、不引入概率 / 评分 / 排序含义；
#   · 证据不足时必须写「证据不足，暂不判断」；
#   · 不得出现买卖措辞。
# 生成方式与来源逐卡写在 `basis`（字段路径，可被 `--check` 逐条解析验证）。
VERDICT_RULE_VERSION = "candidate_verdict_v0_1"

# 禁止出现在 verdict 文本里的词（判据见 `_verdict_forbidden`）
VERDICT_FORBIDDEN = (
    "命中率", "胜率", "概率", "评分", "打分", "排名", "推荐", "买入", "卖出",
    "加仓", "减仓", "目标价", "超额收益", "预测", "大概率", "有望", "必涨",
)

STAGE_LABEL = {
    "THEME_FORMING": "主题形成中", "BROAD_CONFIRMATION": "广泛确认",
    "EXPANSION": "扩散中", "COOLING": "降温", "DORMANT": "沉寂",
}
ATTENTION_UNKNOWN = "阶段未标注"

_CURRENT_BASIS = [
    "evidence[].evidence_strength",
    "evidence[].source_url",
    "related_securities.status",
    "sa_status.status",
    "tracking.criteria_result",
    "tracking.core_unknown_fields",
    "watchboard.attention_state",
    "dates.evidence_as_of",
    "dates.stage_reviewed_at",
    "dates.tracking_as_of",
]
_SEASONAL_BASIS = [
    "history.n_years",
    "history.oos_status",
    "history.pit_eligible_years",
    "history.tier",
]
_HYPOTHESIS_BASIS = ["time_position", "history", "discovery.as_of"]


def _evidence_stats(card):
    """证据条数 / 强证据条数 / 有链接条数（只数本卡已登记的 evidence 行）。"""
    ev = card.get("evidence") or []
    strong = sum(1 for e in ev if (e.get("evidence_strength") or "") == "STRONG")
    urls = sum(1 for e in ev if (e.get("source_url") or "").strip())
    return len(ev), strong, urls


def _critical_triggered(card):
    """C1 / C2 / C3 的**已触发**与**未判定**清单（原样读 research 侧 criteria_result）。"""
    crit = ((card.get("tracking") or {}).get("criteria_result") or {})
    triggered, undecided = [], []
    for key, val in crit.items():
        code = key.split("_")[0]
        if val is True:
            triggered.append(code)
        elif val is None:
            undecided.append(code)
    return sorted(triggered), sorted(undecided)


def verdict_of_current(card):
    """当前研究对象：阶段 + 证据量 + 映射 / SA + 退出判据 + 日期缺口。"""
    n, strong, urls = _evidence_stats(card)
    d = card.get("dates") or {}
    rel = (card.get("related_securities") or {}).get("status")
    sa = (card.get("sa_status") or {}).get("status")
    stage = STAGE_LABEL.get((card.get("watchboard") or {}).get("attention_state") or "", ATTENTION_UNKNOWN)
    state = (card.get("tracking") or {}).get("state")
    triggered, undecided = _critical_triggered(card)
    core_unknown = (card.get("tracking") or {}).get("core_unknown_fields") or []

    gaps = []
    if rel != "MAPPED":
        gaps.append("无标的映射")
    if sa != "RECORDED":
        gaps.append("SA 不适用" if sa == "NOT_APPLICABLE" else "无 SA 记录")
    if not d.get("tracking_as_of"):
        gaps.append("无行情跟踪日")
    if isinstance(core_unknown, list) and core_unknown:
        gaps.append("核心字段未定（%s）" % " / ".join(str(x) for x in core_unknown))

    if n <= 1 or strong == 0:
        text = ("证据不足，暂不判断：仅 %d 条证据（强证据 %d 条、有链接 %d 条）%s。"
                % (n, strong, urls, ("；缺口：" + "、".join(gaps)) if gaps else ""))
        return {"text": text, "judgement": "INSUFFICIENT", "basis": _CURRENT_BASIS}

    parts = ["阶段「%s」" % stage,
             "%d 条证据（强 %d · 有链接 %d）" % (n, strong, urls),
             "标的映射%s" % ("已建立" if rel == "MAPPED" else "未建立"),
             "SA %s" % ("已记录" if sa == "RECORDED" else
                        "不适用" if sa == "NOT_APPLICABLE" else "未记录")]
    if triggered or undecided:
        parts.append("退出判据 %d/3 已触发%s%s" % (
            len(triggered),
            ("（%s）" % " / ".join(triggered)) if triggered else "",
            ("，%s 未判定" % " / ".join(undecided)) if undecided else ""))
    tail = ("；本卡仍在本轮跟踪，缺口：%s。" % "、".join(gaps)) if gaps else \
        ("；本卡仍在本轮跟踪，三日期齐全。" if state == "ACTIVE" else "；本卡已退出跟踪。")
    if state != "ACTIVE":
        tail = ("；本卡已退出跟踪，缺口：%s。" % "、".join(gaps)) if gaps else "；本卡已退出跟踪。"
    return {"text": "，".join(parts) + tail, "judgement": "DESCRIPTIVE", "basis": _CURRENT_BASIS}


def verdict_of_seasonal(card):
    """季节窗口：只复述历史样本年数 / 样本外可报告 / 时点可发现年数。"""
    h = card.get("history") or {}
    n_years = h.get("n_years") or 0
    oos = h.get("oos_status")
    pit = h.get("pit_eligible_years") or 0
    tier = h.get("tier")
    if not n_years or n_years < 3:
        text = ("证据不足，暂不判断：历史仅 %d 个可比年份%s。"
                % (n_years, "、样本外未报告" if oos != "REPORTED" else ""))
        judgement = "INSUFFICIENT"
    else:
        text = ("历史 %d 个可比年份（%s），样本外%s，时点可发现 %d 年；"
                "本卡只说明该月窗口是否反复出现，不含方向结论。"
                % (n_years, tier or "未分档",
                   "已报告" if oos == "REPORTED" else "未报告", pit))
        judgement = "DESCRIPTIVE"
    return {"text": text, "judgement": judgement, "basis": _SEASONAL_BASIS}


def verdict_of_hypothesis(card):
    """专项假设：人工预设，只说明当前是否进入观察窗口。"""
    pos = card.get("time_position")
    if pos == "PRE_OBSERVATION":
        text = "人工预设假设，当前处于观察前窗口；本卡只有预设与统计口径，尚未产生观察结果。"
        judgement = "DESCRIPTIVE"
    elif pos in ("INSUFFICIENT", None):
        text = "证据不足，暂不判断：该假设尚未进入可观察窗口。"
        judgement = "INSUFFICIENT"
    else:
        text = "人工预设假设，当前状态「%s」；本卡只登记假设与观察窗口，不是通用主题挖掘结果。" % pos
        judgement = "DESCRIPTIVE"
    return {"text": text, "judgement": judgement, "basis": _HYPOTHESIS_BASIS}


def verdict_of(card):
    kind = card.get("kind")
    if kind == "CURRENT_OBJECT":
        return verdict_of_current(card)
    if kind == "SPECIAL_HYPOTHESIS":
        return verdict_of_hypothesis(card)
    return verdict_of_seasonal(card)


def _resolve(card, path):
    """解析 `a.b.c` / `evidence[]` 形式的字段路径；返回 (found, value)。"""
    cur = card
    for seg in path.split("."):
        is_list = seg.endswith("[]")
        key = seg[:-2] if is_list else seg
        if not isinstance(cur, dict) or key not in cur:
            return False, None
        cur = cur[key]
        if is_list:
            if not isinstance(cur, list):
                return False, None
            return True, cur     # 列表只校验「字段存在且是数组」
    return True, cur


def verdict_problems(card):
    """`--check` 用：verdict 必须在、可追溯、不含被禁措辞。"""
    errs = []
    v = card.get("verdict")
    if not isinstance(v, dict) or not (v.get("text") or "").strip():
        return ["%s 缺 verdict.text" % card["id"]]
    text = v["text"]
    for word in VERDICT_FORBIDDEN:
        if word in text:
            errs.append("%s verdict 含被禁措辞「%s」" % (card["id"], word))
    if len(text) > 140:
        errs.append("%s verdict 超过一句话长度（%d 字）" % (card["id"], len(text)))
    basis = v.get("basis") or []
    if not basis:
        errs.append("%s verdict 缺 basis（无法追溯）" % card["id"])
    for path in basis:
        ok, _ = _resolve(card, path)
        if not ok:
            errs.append("%s verdict.basis 指向不存在字段：%s" % (card["id"], path))
    if v.get("judgement") not in ("DESCRIPTIVE", "INSUFFICIENT"):
        errs.append("%s verdict.judgement 非法（%s）" % (card["id"], v.get("judgement")))
    return errs


def discovery_of(kind, src, method_version, as_of, coverage, tracking, horizons=None):
    """所有发现结果的公共元信息（来源类别 / 方法 / 时点 / 覆盖 / 跟踪入口）。"""
    return {
        "source_class": SOURCE_CLASS[kind],
        "source": src,
        "method_version": method_version,
        "as_of": as_of,
        "coverage": coverage,
        "tracking": tracking,
        "settlement_horizons": horizons,
    }



def iso(d):
    """20261023 / 2026-10-23 / 2026-10-23T.. → 2026-10-23"""
    if not d:
        return None
    d = str(d)[:10]
    return "%s-%s-%s" % (d[:4], d[4:6], d[6:8]) if "-" not in d else d


def days_old(d, ref):
    from datetime import date
    try:
        a = date.fromisoformat(iso(d)); b = date.fromisoformat(iso(ref))
        return (b - a).days
    except Exception:
        return None


def _non_negative(n):
    """★ 负数天数一律置空：研究记录日**晚于**行情基准时，「早 N 天」的说法不成立。"""
    return None if (isinstance(n, int) and n < 0) else n


def load(name):
    p = os.path.join(CURRENT, name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def latest(prefix):
    files = sorted([f for f in os.listdir(CURRENT) if re.match(prefix + r"_v0_(\d+)\.json$", f)],
                   key=lambda f: int(re.search(r"v0_(\d+)", f).group(1)))
    return files[-1] if files else None


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--version", type=int, default=None)
    a = ap.parse_args(argv)

    pd_file = latest("pattern_discovery")
    pd = load(pd_file)
    # ★★ v0.60：原硬编码 `forward_observation_v0_2.json` —— 前瞻产物升到 v0_3/v0_4 后，
    #   摘要里的 `price_as_of` / `data_as_of` 会**停在旧版**（实测仍显示 2026-10-20），
    #   与页面其他位置显示的行情日期自相矛盾。改为取版本号最大的。
    fwd_file = latest("forward_observation")
    fwd = load(fwd_file) if fwd_file else None
    cand = load("current_candidates.json")
    snap = load(os.path.join("market_snapshots", "index.json"))

    cards = []

    # ① 自动发现的当前/下月窗口
    for p in pd["current_windows"]:
        oos_ok = p.get("oos_status") == "REPORTED" and (p.get("oos_hit_rate") or 0) >= 0.5
        # ★★ 时点可发现性是**独立门槛**：只在回看时成立（当年无法被发现）的窗口，
        #    不得进 G1/G2 —— 否则等于用未来信息给它排序。
        discoverable = (p.get("pit_eligible_years") or 0) >= 1
        g = ("G1" if (discoverable and p["tier"] == "STRICT" and oos_ok) else
             "G2" if (discoverable and p["tier"] == "STRICT") else "G4")
        cards.append({
            "id": p["pattern_id"], "source": ["pattern_discovery"], "kind": "SEASONAL_WINDOW",
            "title": "%s · %d 月" % (p["board"], p["month"]),
            "subtitle": ("自建概念等权" if p["kind"] == "concept_basket" else "行业板块"),
            "why_now": "进入历史 %d 月窗口（%s）" % (p["month"], "当月" if p["current_status"] == "IN_WINDOW" else "下月"),
            "time_position": p["current_status"], "group": g,
            "history": {"n_years": p["n_years"], "median_excess_pct": p["median_excess_pct"],
                        "hit_rate": p["hit_rate"], "tier": p["tier"],
                        "oos_status": p.get("oos_status"), "oos_tests": p.get("oos_tests"),
                        "oos_hit_rate": p.get("oos_hit_rate"),
                        "oos_median_excess_pct": p.get("oos_median_excess_pct"),
                        "years": p.get("years"),
                        # ★ 时点可发现性 + 证据等级（新方法新增，产品据此降级）
                        "pit_eligible_years": p.get("pit_eligible_years"),
                        "pit_first_year": p.get("pit_first_year"),
                        "pit_basis": p.get("pit_basis"),
                        "discovery_basis": p.get("discovery_basis"),
                        "evidence_grade": p.get("evidence_grade"),
                        # ★ 两层训练的样本外统计分开保留（不把两类混成一个数）
                        "oos_by_train_tier": p.get("oos_by_train_tier"),
                        "oos_scope": p.get("oos_scope")},
            "representative_stocks": p.get("representative_stocks") or [],
            # ★★ v0.65：缺股要说明**原因**（行业板块无历史成分 ≠ 没数据）
            "stock_gap_reason": (None if (p.get("representative_stocks") or []) else
                                 ("NO_HISTORICAL_CONSTITUENTS" if p["kind"] != "concept_basket"
                                  else "NO_SECURITY_MAPPING")),
            "discovery": discovery_of(
                "SEASONAL_WINDOW", ["pattern_discovery"], pd.get("artifact_version"), iso(pd["as_of"]),
                # ★ 不重复 `history` 里的 n_years / tier（213 张卡片逐条重复会让摘要虚胖）
                ("自建概念等权" if p["kind"] == "concept_basket" else "行业板块") + " · 历史重复统计",
                "CANDIDATE_LEDGER", ["5d", "10d", "20d"]),
            "gap": ("；".join(x for x in (
                        ("行业板块无历史成分 → 不绑个股" if p["kind"] != "concept_basket" else p.get("rep_stock_gap")),
                        "时点资格为「按当前序列、只用过去数据」的统计资格，不代表当时分类/成分可得") if x)),
            "watch_next": "窗口内该板块相对沪深300的 20 日超额与广度",
            "invalidate_if": "窗口结束前中位超额 ≤ 0 且广度 < 0.5",
            "trigger_type": "CALENDAR_WINDOW",
            "dates": {"price_as_of": iso(pd["as_of"]), "data_as_of": iso(pd["as_of"]),
                      "research_as_of": None,   # ★ 模式统计不是「研究对象记录日」
                      "artifact_generated_at": iso(pd["generated_at"])},
            "evidence_ref": {"artifact": pd_file, "pattern_id": p["pattern_id"]},
        })

    # ② 专项前瞻候选（人工预设假设）
    for c in (fwd or {}).get("candidates", []):
        st = c.get("evidence_status")
        g = "G2" if st == "PRE_OBSERVATION" else "G4"
        cards.append({
            "id": c["candidate_id"], "source": ["forward_observation"], "kind": "SPECIAL_HYPOTHESIS",
            "title": c["title"], "subtitle": "专项假设（非全部规律）",
            "why_now": c.get("why_now"), "time_position": st, "group": g,
            "history": c.get("historical_stats") or {},
            "current_performance": c.get("current_performance"),
            # ★ v0.65：专项假设本轮未接入个股列表 —— 与「行业板块无历史成分」是不同原因
            "stock_gap_reason": "HYPOTHESIS_NO_SECURITY_LINK",
            "discovery": discovery_of(
                "SPECIAL_HYPOTHESIS", ["forward_observation"], (fwd or {}).get("method_version"),
                iso((fwd or {}).get("as_of")),
                "预设假设 · 观察窗口 %s → %s" % ((c.get("window") or {}).get("start"),
                                                (c.get("window") or {}).get("end")),
                "FORWARD_OBSERVATION", None),
            "gap": c.get("not_a_candidate_reason"),
            "watch_next": c.get("what_to_watch"), "invalidate_if": c.get("invalidate_if"),
            "trigger_type": "ASSUMPTION",
            "dates": {"price_as_of": iso((c.get("current_performance") or {}).get("price_as_of")),
                      "data_as_of": iso((fwd or {}).get("as_of")),
                      "research_as_of": None,
                      "artifact_generated_at": iso((fwd or {}).get("as_of"))},
            "evidence_ref": {"artifact": fwd_file, "candidate_id": c["candidate_id"]},
        })

    # ③ 当前研究对象
    theme_market = load_theme_market()
    for x in (cand or {}).get("candidates", []):
        refs = x.get("reference_cases") or []
        drivers = x.get("drivers") or []
        scheduled = [d for d in drivers if d.get("category") in ("POLICY", "INDUSTRY", "STANDARD", "EVENT")]
        g = "G2" if refs else "G3"
        rel = related_securities_of(x, theme_market.get(x.get("candidate_id")))
        # ★ 对象级日期分列：内容/阶段复审日 与 行情跟踪日 不得由数据集日期顶替。
        #   `tracking_as_of` 显式为 null 时保持 null（无映射 ≠ 行情日期为零/最新）。
        content_as_of = iso(x.get("content_as_of") or x.get("snapshot_date")
                            or (cand or {}).get("snapshot_date"))
        stage_reviewed_at = iso((x.get("stage_review") or {}).get("reviewed_at"))
        if "tracking_as_of" in x:
            tracking_as_of = iso(x.get("tracking_as_of"))
        else:
            tracking_as_of = iso(
                ((x.get("tracking_review") or {}).get("evidence") or {}).get("as_of")
                or (cand or {}).get("tracking_snapshot_date"))
        ev_rows = [{
            "evidence_id": e.get("evidence_id"),
            "source_date": iso(e.get("source_date") or e.get("event_date")),
            "source_type": e.get("source_type"),
            "evidence_strength": e.get("evidence_strength"),
            "direction": e.get("direction"),
            "source_title": e.get("source_title"),
            "source_url": e.get("source_url"),
        } for e in (x.get("evidence") or [])]
        ev_dates = sorted(r["source_date"] for r in ev_rows if r.get("source_date"))
        cards.append({
            "id": x["candidate_id"], "source": ["current_candidates"], "kind": "CURRENT_OBJECT",
            "title": x.get("display_name"), "subtitle": x.get("theme_type") or "",
            "why_now": x.get("core_narrative") or "",   # ★ 保留全文（首页用 CSS line-clamp 控制行数）
            "time_position": x.get("attention_state") or "UNKNOWN", "group": g,
            "history": {"reference_cases": refs},
            # ★ 证据标题与可点 URL：产品辅助区不必再回读 current_candidates 才能显示来源
            "evidence": ev_rows,
            # ★★ v0.65：当前研究主题的「当前相关标的」（可核验、带出处）+ 缺股原因
            "related_securities": rel,
            "stock_gap_reason": (None if rel["status"] == "MAPPED" else "NO_SECURITY_MAPPING"),
            "discovery": discovery_of(
                "CURRENT_OBJECT", ["current_candidates"], (cand or {}).get("current_candidates_version"),
                iso(x.get("snapshot_date") or (cand or {}).get("generated_at")),
                "当前主题证据研究（研究记录日 %s）· 不含历史重复统计"
                % iso(x.get("snapshot_date") or (cand or {}).get("generated_at")),
                "NONE", None),
            "trigger": {"type": "CURRENT_FACT+EXPECTATION",
                        "items": [{"category": d.get("category"), "note": (d.get("note") or "")[:160]}
                                  for d in scheduled[:3]]},
            "watch_next": (x.get("research_questions") or [None])[0],
            "invalidate_if": None,
            "trigger_type": "CURRENT_FACT",
            "watchboard": {
                "attention_state": x.get("attention_state"),
                "candidate_status": x.get("candidate_status"),
                "theme_type": x.get("theme_type"),
                "phase_window": x.get("phase_window"),
                "phase_evidence": x.get("phase_evidence"),
                "narrative_types": x.get("narrative_types"),
                "conflict_notes": x.get("conflict_notes"),
                "uncertainty_notes": x.get("uncertainty_notes"),
                "research_questions": x.get("research_questions"),
                "source_summary": x.get("source_summary"),
                "reference_cases": x.get("reference_cases"),
            },
            # ★★ v0_19：把**已落库**的 SA 适用性与跟踪判据原样暴露给产品层，
            #   让「可信度」可以列出缺口（无映射 / 无 SA / 核心字段未定），
            #   也让 `verdict` 的每一句都有可追溯字段。**不新增判定、不改阈值。**
            "sa_status": (x.get("sa_applicability") or None),
            "tracking": {
                "state": x.get("tracking_state"),
                "tier": x.get("tracking_tier"),
                "tier_status": x.get("tracking_tier_status"),
                "criteria_result": ((x.get("tracking_review") or {}).get("criteria_result") or None),
                "criteria_version": (x.get("tracking_review") or {}).get("criteria_version"),
                "review_verdict": (x.get("tracking_review") or {}).get("verdict"),
                "reviewed_at": iso((x.get("tracking_review") or {}).get("reviewed_at")),
                "core_unknown_fields": (
                    (((x.get("tier_basis") or {}).get("criteria") or {})
                     .get("CORE_no_core_field_unknown") or {}).get("value") or []),
                "tier_basis_rule_version": (x.get("tier_basis") or {}).get("rule_version"),
            },
            "dates": {
                "evidence_as_of": (ev_dates[-1] if ev_dates else None),
                "content_as_of": content_as_of,
                "stage_reviewed_at": stage_reviewed_at,
                "tracking_as_of": tracking_as_of,
                "research_as_of": content_as_of,
                "price_as_of": None,
            },
            "evidence_ref": {"artifact": "current_candidates.json", "candidate_id": x["candidate_id"]},
        })

    # ④ 快照状态（只作数据日期披露，不生成候选）
    snaps = (snap or {}).get("snapshots") or []
    canonical = [s for s in snaps if s.get("status") == "CANONICAL"]

    for c in cards:
        d = c["dates"].get("research_as_of")
        n = days_old(d, pd["as_of"]) if d else None
        if n is not None and n < 0:
            n = None   # ★ 研究记录日晚于行情基准 → 不作为「陈旧天数」，也不显示负数
        c["dates"]["research_days_old"] = n
        c["dates"]["research_stale"] = bool(n is not None and n > 7)
        # ★★ v0_19：每张卡的一句话结论（只复述本卡已登记事实，见 verdict_of_*）
        c["verdict"] = verdict_of(c)
    order = {"G1": 0, "G2": 1, "G3": 2, "G4": 3}

    def rank_key(c):
        """★ 精选排序：样本外证据 > 检验样本数 > 历史复现年数 > 当前时间位置 > 中位超额（不是只看收益）。"""
        h = c["history"]
        oos_ok = 1 if h.get("oos_status") == "REPORTED" else 0
        oos_tests = h.get("oos_tests") or 0
        oos_hit = h.get("oos_hit_rate") or 0
        n_years = h.get("n_years") or 0
        pos = {"IN_WINDOW": 3, "PRE_WINDOW": 2}.get(c["time_position"], 1)
        # ★ 顺序与 featured_note 逐字一致：样本外证据（可报告 → 检验年数 → 命中率）→ 历史年数 → 时间位置 → 中位超额 → 分组
        return (-oos_ok, -oos_tests, -oos_hit, -n_years, -pos,
                -(h.get("median_excess_pct") or -99), order[c["group"]])

    cards.sort(key=rank_key)

    # ★★ v0.65：三类对象**各自成段**，不再共用一组六条精选。
    #   原实现把 213 张卡片混排后取前 6（同月 ≤2 / 同类型 ≤3 / 当前题材保底 1）——
    #   季节窗口一旦占满，6 个当前研究主题里就有 4 个被挤出主入口。
    #   现在：当前主题**全部**展示；季节窗口只给预览（另附全量规模）；专项假设单独一段。
    def _pick_seasonal(limit=6):
        picked, months = [], {}
        for c in cards:
            if len(picked) >= limit:
                break
            if c["kind"] != "SEASONAL_WINDOW":
                continue
            m = re.search(r"·\s*(\d+)\s*月", c["title"])
            mk = m.group(1) if m else None
            # 预览要有月份多样性：同月份最多 3 条（原混合精选是 2 条；这里只放季节窗口，故放宽 1 条）
            if mk and months.get(mk, 0) >= 3:
                continue
            picked.append(c["id"])
            if mk:
                months[mk] = months.get(mk, 0) + 1
        return picked

    seasonal_preview = _pick_seasonal(6)
    cur_ids = [c["id"] for c in cards if c["kind"] == "CURRENT_OBJECT"]
    hyp_ids = [c["id"] for c in cards if c["kind"] == "SPECIAL_HYPOTHESIS"]
    sections = {
        "current_objects": {
            "ids": cur_ids,
            "note": ("当前研究主题：独立入口、**全部展示**（不受统计候选数量影响）；属于当前主题证据研究，"
                     "不是算法发现的季节窗口，也**不适用** 5/10/20 交易日结算。"),
        },
        "seasonal_preview": {
            "ids": seasonal_preview,
            "note": ("季节性统计窗口：这里只是**预览 %d 条**（同月份 ≤3 条，保证月份多样性），"
                     "全量 %d 条当前/下月窗口见「查看全部」—— 预览不等于系统只发现了这几条。"
                     % (len(seasonal_preview), len(pd["current_windows"]))),
        },
        "special_hypotheses": {
            "ids": hyp_ids,
            "note": ("专项假设的历史检验：**人工预设**假设（生肖名称 / 台海事件 / 流感季节性），"
                     "不是通用主题挖掘器；与月度收益模式（季节窗口）的分母不同，不得混算。"),
        },
    }
    _sa = pd.get("scan_audit") or {}
    seasonal_scale = {
        "patterns_total": len(pd["patterns"]),
        "patterns_strict": (_sa.get("history_group") or {}).get("strict"),
        "patterns_exploratory": (_sa.get("history_group") or {}).get("exploratory"),
        "current_windows": len(pd["current_windows"]),
        "oos_reportable": sum(1 for p in pd["patterns"] if p.get("evidence_grade") == "OOS_REPORTED"),
        "pit_only": (_sa.get("records") or {}).get("pit_only"),
        "note": ("四个数互不替代：全量模式统计 / 当前或下月窗口 / 样本外可报告 / 仅时点资格。"
                 "**结算结果不在本产物**，见候选账本 `candidate_ledger_v0_2.json`。"),
    }
    doc = {
        "artifact": "candidate_digest",
        # ★ v0_20：related_securities 改投射既有 theme_market verified 参照池（v0_19 及更早读 securities 表）
        "artifact_version": "0.20",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "as_of": iso(pd["as_of"]),
        "group_rule": {
            "G1": "历史重复 STRICT + 样本外 REPORTED 且命中≥50% + 当前/下月窗口",
            "G2": "历史重复 STRICT（无合格 OOS）或有结构参照的当前对象 / 前置观察",
            "G3": "有当前事实与驱动，但历史重复证据不足",
            "G4": "探索线索 / 数据陈旧 / 证据不足 / 无法检验",
            "note": "排序=研究浏览优先顺序，不是收益预测；同组按中位超额与 OOS 命中排序",
        },
        "counts": {g: sum(1 for c in cards if c["group"] == g) for g in ("G1", "G2", "G3", "G4")},
        # ★ 时点资格的规模与质量分层（不把 960 条塞进首页，先交代数量与口径）
        "pattern_pit_summary": (pd.get("pit_only_summary") or {}),
        "pattern_scan_audit": (pd.get("scan_audit") or {}),
        "data_dates": {
            "price_as_of": pd["as_of"],
            # ★ 研究记录日 = 研究侧的 PIT 基准（`snapshot_date`），**不是**产物写出时间。
            #   用 generated_at 会把「今天写文件」当成「今天做了研究」，刷新后立刻出现负天数。
            "research_candidates_as_of": iso((cand or {}).get("snapshot_date") or (cand or {}).get("generated_at")),
            "research_candidates_generated_at": iso((cand or {}).get("generated_at")),
            "research_candidates_days_old": _non_negative(
                days_old((cand or {}).get("snapshot_date") or (cand or {}).get("generated_at"), pd["as_of"])),
            "pattern_discovery_generated_at": iso(pd["generated_at"]),
            "snapshot_latest_canonical": (canonical[-1] if canonical else None),
            "snapshot_latest_any": (snaps[-1] if snaps else None),
            # ★ 不再写死日期：行情基准与快照日都由数据决定，避免字段之间互相矛盾。
            "market_strip_note": "市场状态条行情截至 %s；最新已签发快照 %s" % (
                iso(pd["as_of"]), (canonical[-1] or {}).get("snapshot_date") if canonical else "—"),
        },
        # ★ 对象级日期口径：数据集级 snapshot_date 不得替代任一对象的内容/跟踪日期
        "date_semantics": {
            "evidence_as_of": "该对象 evidence 中最新 source_date/event_date；不代表阶段复审日",
            "content_as_of": "该对象内容与阶段复审的截至日（对象级）",
            "stage_reviewed_at": "stage_review.reviewed_at",
            "tracking_as_of": "行情跟踪日（tracking_review.evidence.as_of；无行情映射时为 null）",
            "dataset_snapshot_date": "数据集级日期；不得替代任一对象的 content_as_of / tracking_as_of",
            "research_as_of": "= content_as_of；research_stale 由行情基准日与该日期比较",
        },
        "sources": [
            {"id": "current_candidates", "file": "current_candidates.json", "count": len((cand or {}).get("candidates", [])),
             "date": iso((cand or {}).get("snapshot_date") or (cand or {}).get("generated_at"))},
            {"id": "forward_observation", "file": fwd_file,
             "count": len((fwd or {}).get("candidates", [])), "date": (fwd or {}).get("as_of")},
            {"id": "pattern_discovery", "file": pd_file, "count": len(pd["current_windows"]), "date": pd["as_of"]},
            {"id": "market_snapshots", "file": "market_snapshots/index.json", "count": len(snaps),
             "date": (snaps[-1] or {}).get("snapshot_date") if snaps else None},
        ],
        "cards": cards,
        # ★★ v0_19：一句话结论的**生成规则**（产品只渲染，不重算）
        "verdict_rule": {
            "rule_version": VERDICT_RULE_VERSION,
            "generated_by": "research/scripts/build_candidate_digest_v0_1.py",
            "what": "每张卡的一句话 `verdict.text`：只复述本卡已登记事实",
            "allowed_inputs": [
                "evidence 条数 / evidence_strength 计数 / source_url 有无",
                "dates.evidence_as_of · dates.stage_reviewed_at · dates.tracking_as_of",
                "related_securities.status（标的映射）",
                "sa_status.status（RECORDED / NOT_APPLICABLE）",
                "tracking.criteria_result（C1 / C2 / C3）· tracking.core_unknown_fields",
                "history.n_years / oos_status / pit_eligible_years / tier",
            ],
            "forbidden": [
                "新增数字（只能复述本卡已有计数）",
                "概率 / 胜率 / 评分 / 排序含义",
                "买卖措辞",
            ],
            "insufficient_phrasing": "证据不足，暂不判断",
            "traceability": "每张卡 verdict.basis 列出所用字段路径，--check 逐条解析验证",
            "not_a": ["预测", "概率", "推荐", "排序依据"],
        },
        # ★★ v0.65：三个入口各自成段（取代原 `featured` 单一 6 条混合精选）
        "sections": sections,
        # ★ 全量规模：避免「只有 6 条精选」被读成「系统只发现了 6 条」
        "seasonal_scale": seasonal_scale,
        "limitations": [
            "★ 不同来源日期不同（研究记录 / 行情 / 快照），卡片分别标注，不统一改写为最新。",
            "★ 分组是研究浏览优先顺序，不是概率、胜率或荐股。",
            "★ 缺股原因分三种：行业板块无历史成分 / 当前主题未建标的映射 / 专项假设未接入个股 —— "
            "卡片按 `stock_gap_reason` 分别说明，不统一写成「没有成分」。",
            "★ 当前相关标的是**研究正文点名的公司**（附出处），不是历史代表股，也不参与排序。",
            "★ 外部线索的内部同月结构支持 ≠ 外部报告已验证。",
            "★ v0_19 `verdict` 是一句话**事实复述**，不是新增研究判断："
            "它只读本卡已登记的证据 / 日期 / 映射 / SA / 退出判据字段，"
            "不含概率、评分、排序含义与买卖措辞；证据不足时明确写「证据不足，暂不判断」。",
        ],
    }

    if a.check:
        files = sorted([f for f in os.listdir(CURRENT) if OUT_RE.match(f)],
                       key=lambda f: int(OUT_RE.match(f).group(1)))
        if not files:
            print("FAIL: 汇总产物不存在")
            return 1
        d = json.load(open(os.path.join(CURRENT, files[-1]), encoding="utf-8"))
        errs = []
        # ★★ v0_19：每张卡必须有可追溯的一句话结论（缺 = 「首屏没有结论」）
        for c in d["cards"]:
            errs.extend(verdict_problems(c))
        for c in d["cards"]:
            if c["group"] not in ("G1", "G2", "G3", "G4"):
                errs.append("%s 分组非法" % c["id"])
            if c["group"] == "G1":
                h = c["history"]
                if h.get("tier") != "STRICT" or h.get("oos_status") != "REPORTED":
                    errs.append("%s 进 G1 但证据不足" % c["id"])
                if (h.get("pit_eligible_years") or 0) < 1:
                    errs.append("%s 进 G1 但时点不可发现（只在回看时成立）" % c["id"])
            # ★★ v0.65：公共元信息必须齐全；缺股必须写清原因（不写就是「统一说没成分」）
            disc = c.get("discovery") or {}
            if disc.get("source_class") not in SOURCE_CLASS.values():
                errs.append("%s 缺 discovery.source_class" % c["id"])
            if not disc.get("tracking"):
                errs.append("%s 缺 discovery.tracking" % c["id"])
            if not _has_stocks(c) and not c.get("stock_gap_reason"):
                errs.append("%s 无个股但未写 stock_gap_reason" % c["id"])
            if c.get("stock_gap_reason") and c.get("stock_gap_reason") not in STOCK_GAP_TEXT:
                errs.append("%s stock_gap_reason 非法（%s）" % (c["id"], c.get("stock_gap_reason")))
            # ★ 当前研究主题**不适用** 5/10/20 日结算
            if c["kind"] == "CURRENT_OBJECT":
                if disc.get("settlement_horizons"):
                    errs.append("%s 当前主题不得带结算期限" % c["id"])
                rel = c.get("related_securities") or {}
                if rel.get("status") == "MAPPED" and not (rel.get("items") or []):
                    errs.append("%s 标的映射标 MAPPED 但 items 为空" % c["id"])
                if rel.get("status") == "NOT_MAPPED" and rel.get("reason_code") not in REASON_CODES:
                    errs.append("%s NOT_MAPPED 缺合法 reason_code（%s）" % (c["id"], rel.get("reason_code")))
                if rel.get("review_status") != "PROVISIONAL":
                    errs.append("%s 标的映射未标 PROVISIONAL" % c["id"])
                for it in (rel.get("items") or []):
                    if not it.get("ticker") or not it.get("quote"):
                        errs.append("%s 标的 %s 缺 ticker 或原文出处" % (c["id"], it.get("name")))
                    if it.get("mapping_type") not in MAPPING_TYPE_RULE:
                        errs.append("%s 标的 %s mapping_type 非法（%s）"
                                    % (c["id"], it.get("name"), it.get("mapping_type")))
                    if (it.get("confidence") or {}).get("grade") not in CONFIDENCE_GRADE_RULE:
                        errs.append("%s 标的 %s 缺合法置信分级" % (c["id"], it.get("name")))
                    if it.get("review_status") != "PROVISIONAL":
                        errs.append("%s 标的 %s 未标 PROVISIONAL" % (c["id"], it.get("name")))
        # ★ 三个入口必须覆盖全部同类对象（当前主题不得被精选挤出）
        sec = d.get("sections") or {}
        for key, kind in (("current_objects", "CURRENT_OBJECT"),
                          ("special_hypotheses", "SPECIAL_HYPOTHESIS")):
            want = [c["id"] for c in d["cards"] if c["kind"] == kind]
            got = (sec.get(key) or {}).get("ids") or []
            if sorted(got) != sorted(want):
                errs.append("%s 未覆盖全部 %s（%d/%d）" % (key, kind, len(got), len(want)))
        if not ((sec.get("seasonal_preview") or {}).get("ids")):
            errs.append("seasonal_preview 为空")
        # ★ v0.88：原写死 `< 100` 是旧行为快照（11 月窗口多时约 177 张）。
        #   季节性窗口**按月变化**（12 月仅 16 个窗口 → 25 张），不能写死下限。
        #   改为数据推导：卡片数必须覆盖当期窗口数，且不得为 0。
        n_win = len(((sec.get("seasonal_preview") or {}).get("ids")) or [])
        if len(d["cards"]) < n_win:
            errs.append("候选数（%d）少于当期季节窗口数（%d）—— 窗口未接入？"
                        % (len(d["cards"]), n_win))
        if not d["cards"]:
            errs.append("候选为空")
        if errs:
            print("FAIL: %s" % errs[:5])
            return 1
        print("PASS: 候选汇总一致（%d 张 · %s · 当前主题 %d / 专项假设 %d / 季节预览 %d）"
              % (len(d["cards"]), d["counts"],
                 len((sec.get("current_objects") or {}).get("ids") or []),
                 len((sec.get("special_hypotheses") or {}).get("ids") or []),
                 len((sec.get("seasonal_preview") or {}).get("ids") or [])))
        return 0

    print("候选 %d 张 · 分组 %s" % (len(cards), doc["counts"]))
    for c in cards[:5]:
        print("  [%s] %s · %s" % (c["group"], c["title"], c["time_position"]))
    if a.write:
        if a.version is None:
            print("FAIL: --write 需要 --version N")
            return 1
        out = os.path.join(CURRENT, "candidate_digest_v0_%d.json" % a.version)
        if os.path.exists(out):
            print("FAIL: 目标已存在：%s" % out)
            return 1
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
        print("已生成 %s" % os.path.relpath(out, REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
