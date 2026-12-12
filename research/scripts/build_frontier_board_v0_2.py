#!/usr/bin/env python3
"""build_frontier_board_v0_2.py —— 「前瞻排程」派生器 v0.2（机制链接口径修正）。

## 为什么有 v0_2

v0_1 的 `counts.with_mechanism_link` **只**统计「季节卡 SEAS-* 的板块序列 EXACT 命中」，
但字段名读起来像「整张排程里有多少条挂了机制理由」。实测该值恒为 0，
而同期 `mechanism_board_link_v0_1.json` 已把 4 条机制事件挂到板块、其中
「人形机器人事件 → 机器人概念(CPT_zjqrgn)」与研究轮次明确关联的当前对象
`CC-2026-EMBODIED-AI` 对得上 —— 该对象根本不在 v0_1 的统计范围内。

v0_2 的唯一目的是**把范围写进字段名**，并把依据落进产物：

  seasonal_card_linked_items      季节卡命中（SEAS-<series>-M<月> 与 LINKED board_series 相等）
  current_object_linked_items     当前对象命中（对象自身证据 source_url 与 LINKED 事件 URL 逐字符相等）
  total_linked_items              两者之和，并显式列出 includes / excludes

不再提供含混的单一机制链接字段；也不再输出 v0_1 里那个名称与范围不符的字段。

## 其余部分

除机制链接层外，items / top6 / theme_market / board_semantics / mechanism_feed 的派生
与 v0_1 **逐字段保持一致**（同一份输入下）。日历轨不重写：直接只读引用
`event_calendar_v0_1.json`，并在产物里写明「与 v0_1 一致」。

## 输入 / 输出

输入（全部只读）：
  candidate_digest_v0_*.json          → 取最新（本版 v0_18）
  forward_observation_v0_*.json       → 取最新
  new_theme_radar_v0_*_view.json      → 取最新
  board_semantics_v0_1.json
  theme_market_v0_1.json
  event_calendar_v0_1.json
  mechanism_board_link_v0_1.json      → 只读；板块登记 + LINKED 事件 + 近失记录

输出：
  research/current/frontier_board_v0_2.json   （不覆盖 v0_1）

用法：
  python build_frontier_board_v0_2.py --write    生成产物（写完即自检）
  python build_frontier_board_v0_2.py --check    只读复算（逐字段对账 + 不变量）
"""
import argparse
import glob
import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timedelta

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CURRENT = os.path.join(REPO, "research", "current")
OUT_BOARD = os.path.join(CURRENT, "frontier_board_v0_2.json")
CALENDAR = os.path.join(CURRENT, "event_calendar_v0_1.json")
LINK = os.path.join(CURRENT, "mechanism_board_link_v0_1.json")
BOARD_SEMANTICS = os.path.join(CURRENT, "board_semantics_v0_1.json")
THEME_MARKET = os.path.join(CURRENT, "theme_market_v0_1.json")

PATTERNS = {
    "digest": ("candidate_digest_v0_*.json", r"_v0_(\d+)\.json$"),
    "forward": ("forward_observation_v0_*.json", r"_v0_(\d+)\.json$"),
    "radar_view": ("new_theme_radar_v0_*_view.json", r"_v0_(\d+)_view\.json$"),
}

GROUP_ORDER = ["G1", "G2", "G3", "G4"]
ATTENTION_BY_GROUP = {
    "G1": "值得关注",
    "G2": "可斟酌的决策点",
    "G3": "探索线索",
    "G4": "探索线索 / 仅留档",
}

TOP_N = 6
POS_RANK = {"IN_WINDOW": 3, "PRE_WINDOW": 2}
HIT_RATE_DEFINITION = ("历史该板块×月份窗口 n 年里，月收益跑赢沪深300 的年份数 / n；"
                       "是历史描述统计，不是事件命中，也不是对未来涨跌的预测")

SELECTION_RULE = {
    "hard_gate": "仅 G1（STRICT + OOS REPORTED + oos_hit_rate >= 0.5 + pit_eligible_years >= 1），"
                 "且 time_position != INSUFFICIENT",
    "sort_keys": ["oos_tests DESC", "oos_hit_rate DESC", "n_years DESC",
                  "time_position(IN_WINDOW>PRE_WINDOW>其它)", "Wilson 区间下界 DESC",
                  "median_excess_pct DESC（仅平局）", "id ASC（确定性）"],
    "month_quota": None,
    "month_quota_note": "不设同月配额：实测 G1 里绝大多数为 11 月，硬套同月≤3 只能凑出 4 条；"
                        "当前就是 11 月，全部为当月窗口是合理的",
    "fixed_sections_not_competing": ["CURRENT_OBJECT（7 条）", "SPECIAL_HYPOTHESIS（3 条）"],
    "note": "排序是证据强度/研究浏览优先顺序，不是收益预测、不是概率；"
            "Wilson 下界在 n=12 时区分度很低，只作平局裁决，不当分数展示",
}

# ── 机制链接口径（v0_2 的核心） ──
SCOPE_SEASONAL = "SEASONAL_CARD_SERIES_MATCH"
SCOPE_CURRENT = "CURRENT_OBJECT_EVENT_EVIDENCE_MATCH"

MECHANISM_LINK_POLICY = {
    "count_unit": "frontier item 条数（一条 item 在每个 scope 下最多计 1 次）",
    "scopes": {
        SCOPE_SEASONAL: {
            "label": "季节卡命中",
            "join_rule": "item.id 形如 SEAS-<board_series>-M<月>，且 <board_series> 在 "
                         "mechanism_board_link_v0_1.json 的 LINKED 板块序列集合内（精确相等）",
            "match_method": "EXACT_BOARD_SERIES_EQUALITY",
            "applies_to_kind": "SEASONAL_WINDOW",
        },
        SCOPE_CURRENT: {
            "label": "当前对象命中",
            "join_rule": "item.kind == CURRENT_OBJECT，且该对象自身 evidence[].source_url 与 "
                         "某个 LINKED 事件的 event.url 逐字符相等（不做子串/域名/标题相似匹配）",
            "match_method": "EXACT_EVENT_URL_EQUALITY",
            "applies_to_kind": "CURRENT_OBJECT",
        },
    },
    "total_rule": "total_linked_items = seasonal_card_linked_items + current_object_linked_items",
    "explicitly_not_counted": {
        "SPECIAL_HYPOTHESIS": "假说类条目（生肖 / 流感 / ST 摘帽观察）不参与机制链接计数",
        "UPSTREAM_OR_DOWNSTREAM_PROXY": "跨环节代理一律不计：例如用「元件(BK881270)」代理"
                                        "「磨料磨具标准」，属上游标准误记为下游板块机制",
        "SEMANTIC_OR_SUBSTRING_MATCH": "不做语义扩圈、不做关键词子串、不做公司名匹配",
        "UNMAPPED_EVENTS": "status=NO_LINK 的 8 条事件不计入任何条目",
    },
    "authority": "板块登记与 LINKED 判定全部来自 mechanism_board_link_v0_1.json，本脚本不改判、不新增映射",
}


def _wilson_low(k, n, z=1.96):
    if not n:
        return 0.0
    p = k / n
    den = 1 + z * z / n
    return (p + z * z / (2 * n)
            - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / den


def _evidence_key(c):
    h = c.get("history") or {}
    n = h.get("n_years") or 0
    k = round((h.get("hit_rate") or 0) * n)
    oos_ok = 1 if h.get("oos_status") == "REPORTED" else 0
    return (-oos_ok, -(h.get("oos_tests") or 0), -(h.get("oos_hit_rate") or 0),
            -n, -POS_RANK.get(c.get("time_position"), 1), -_wilson_low(k, n),
            -(h.get("median_excess_pct") or -99), c.get("id") or "")


def _rank_reason(c):
    h = c.get("history") or {}
    n = h.get("n_years") or 0
    k = round((h.get("hit_rate") or 0) * n)
    pos = {"IN_WINDOW": "窗口内", "PRE_WINDOW": "窗口未开始"}.get(
        c.get("time_position"), c.get("time_position") or "—")
    return ("样本外 %s / %s 次（命中 %s）· 历史 %s 年（跑赢 %s 年）· "
            "Wilson 下界 %.3f · %s"
            % (h.get("oos_status") or "—", h.get("oos_tests") or 0,
               h.get("oos_hit_rate") or "—", n, k,
               _wilson_low(k, n), pos))


CALENDAR_HYPOTHESIS_TITLE = "生肖名称炒作（春节前 20 交易日 ~ 节后 20 交易日）"


def _latest(key):
    pat, rex = PATTERNS[key]
    fs = [f for f in glob.glob(os.path.join(CURRENT, pat)) if re.search(rex, f)]
    if not fs:
        raise RuntimeError("找不到输入产物：%s" % pat)
    fs.sort(key=lambda f: int(re.search(rex, f).group(1)))
    return fs[-1]


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]


def _month_hint(card):
    m = re.search(r"-M(\d{1,2})$", card.get("id") or "")
    if m:
        return "%s 月窗口（月份级；产物无精确起止日，不推算具体交易日）" % int(m.group(1))
    return "无固定月份窗口（专项假设 / 当前对象）"


def _stat_reason(card):
    h = card.get("history") or {}
    keep = ("n_years", "hit_rate", "median_excess_pct", "tier", "oos_status", "oos_tests",
            "oos_hit_rate", "pit_eligible_years", "pit_first_year", "pit_basis",
            "discovery_basis", "evidence_grade")
    out = {k: h.get(k) for k in keep if k in h}
    n = h.get("n_years") or 0
    out["hit_years"] = round((h.get("hit_rate") or 0) * n) if n else None
    out["hit_rate_definition"] = HIT_RATE_DEFINITION
    out["wilson_ci_low"] = _wilson_low(out["hit_years"] or 0, n)
    out["note"] = "历史统计，未校准，不是未来概率；只作行情附注，不参与研究增量验收"
    return out if any(v is not None for k, v in out.items()
                      if k not in ("note", "hit_rate_definition")) else None


def _sorted_dict(d):
    return {k: d[k] for k in sorted(d)}


def _linked_boards(link):
    """只取 mechanism_board_link 判定为 LINKED 且带板块序列与事件 URL 的条目。"""
    reg = {b["board_series"]: b for b in (link.get("board_registry") or [])}
    out = {}
    for l in link.get("links") or []:
        if l.get("status") != "LINKED":
            continue
        sid = l.get("board_series")
        ev = l.get("event") or {}
        if not sid or not (ev.get("url") or "").startswith(("http://", "https://")):
            continue
        out.setdefault(sid, []).append({"link": l, "registry": reg.get(sid) or {}})
    return out


def _link_payload(scope, item_match_method, link, registry, event):
    """一条机制链接的完整可核依据：来源 / 匹配方式 / 置信度 / 为什么是这个板块。

    ★ 两种匹配方式必须分开写，不得共用一个字段：
      item_match_method   —— 本条目如何对上这条机制事件（精确序列 / 精确 URL）
      event_board_match_method —— 该事件如何对上板块（来自 mechanism_board_link 的既有判定）
    """
    conf = link.get("confidence") or {}
    return {
        "scope": scope,
        "item_match_method": item_match_method,
        "event_board_match_method": link.get("match_method"),
        "board_kind": link.get("board_kind"),
        "board_name": link.get("board_name"),
        "board_series": link.get("board_series"),
        "board_mapping_status": link.get("board_mapping_status"),
        "board_mapping_source": registry.get("registry_source"),
        "why_this_board": link.get("board_mapping_reason"),
        "event_id": link.get("event_id"),
        "event_date": event.get("date"),
        "event_title": event.get("title"),
        "event_publisher": event.get("publisher"),
        "event_url": event.get("url"),
        "event_board_relation": link.get("relation"),
        "event_board_link_source": link.get("link_source"),
        "confidence": {
            "grade": conf.get("grade"),
            "is_probability": False,
            "basis": conf.get("basis"),
        },
        "caveat": "同一板块序列上的已发布文件；序列/URL 精确相等只说明作用对象同属一个环节，"
                  "不证明因果，也不代表该事件驱动该窗口",
    }


def build():
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    paths = {k: _latest(k) for k in PATTERNS}
    digest, forward, radar = (_load(paths[k]) for k in ("digest", "forward", "radar_view"))
    sem = _load(BOARD_SEMANTICS)
    tmark = _load(THEME_MARKET)
    cal = _load(CALENDAR)
    link = _load(LINK)
    if link.get("artifact") != "mechanism_board_link":
        raise RuntimeError("mechanism_board_link 产物标识不符")
    if cal.get("artifact") != "event_calendar":
        raise RuntimeError("event_calendar 产物标识不符")

    fuzzy_series = {e["series_id"] for e in sem["entries"] if not e["interpretable"]}
    linked_boards = _linked_boards(link)

    def _card_series(cid):
        m = re.match(r"SEAS-([A-Za-z0-9_]+)-M\d+$", cid or "")
        return m.group(1) if m else None

    def _interpretable(c):
        return _card_series(c.get("id")) not in fuzzy_series

    # ── 机制信息流（与 v0_1 同口径：以雷达最新事件日往前 7 天） ──
    evs = radar.get("events") or []
    dates = sorted({e.get("event_date") for e in evs if e.get("event_date")})
    if not dates:
        raise RuntimeError("雷达展示包无事件日期")
    t_end = dates[-1]
    t_start = (datetime.strptime(t_end, "%Y-%m-%d") - timedelta(days=7)).strftime("%Y-%m-%d")

    feed = []
    for e in sorted(evs, key=lambda x: (x.get("event_date") or "", x.get("event_id") or "")):
        d = e.get("event_date") or ""
        if not (t_start <= d <= t_end):
            continue
        src = e.get("source") or {}
        feed.append({
            "event_id": e.get("event_id"), "date": d, "title": e.get("title"),
            "publisher": src.get("name") or src.get("publisher"),
            "url": src.get("url"), "doc_class": e.get("doc_class"),
            "theme_tags": e.get("theme_tags") or [],
            "fact_vs_assumption": "FACT_PUBLISHED_DOCUMENT",
            "caveat": "已发布文件的标题 / 日期 / URL 是事实；与板块的关联是关键词匹配，不证明因果",
        })

    # ── 逐条 item + 机制链接（两个 scope，各自独立判定） ──
    items = []
    cards = digest.get("cards") or []
    ordered = sorted(enumerate(cards), key=lambda p: (
        GROUP_ORDER.index(p[1].get("group", "G4"))
        if p[1].get("group") in GROUP_ORDER else 99,
        _evidence_key(p[1]), p[0]))
    for order, (_, c) in enumerate(ordered):
        group = c.get("group", "G4")
        kind = c.get("kind")
        mech = []

        series = _card_series(c.get("id"))
        if kind == "SEASONAL_WINDOW" and series in linked_boards:
            cands = sorted(linked_boards[series],
                           key=lambda x: (x["link"]["event"].get("date") or ""))
            l, rg = cands[-1]["link"], cands[-1]["registry"]
            p = _link_payload(SCOPE_SEASONAL, "EXACT_BOARD_SERIES_EQUALITY",
                              l, rg, l.get("event") or {})
            p["join_basis"] = "item.id = %s；板块序列 %s 在 LINKED 集合内（精确相等）" % (
                c.get("id"), series)
            mech.append(p)

        if kind == "CURRENT_OBJECT":
            for ev in sorted((c.get("evidence") or []),
                             key=lambda x: (x.get("source_date") or "", x.get("evidence_id") or "")):
                url = ev.get("source_url")
                if not url:
                    continue
                for cand in linked_boards_all(linked_boards, url):
                    l, rg = cand["link"], cand["registry"]
                    p = _link_payload(SCOPE_CURRENT, "EXACT_EVENT_URL_EQUALITY",
                                      l, rg, l.get("event") or {})
                    p["join_basis"] = ("card.evidence[%s].source_url 与 event.url 逐字符相等：%s"
                                       % (ev.get("evidence_id"), url))
                    p["matched_evidence"] = {
                        "evidence_id": ev.get("evidence_id"),
                        "source_date": ev.get("source_date"),
                        "source_type": ev.get("source_type"),
                        "evidence_strength": ev.get("evidence_strength"),
                        "direction": ev.get("direction"),
                        "source_title": ev.get("source_title"),
                        "source_url": url,
                    }
                    mech.append(p)

        items.append({
            "id": c.get("id"), "track": "STATISTICAL", "group": group, "order": order,
            "attention_label": ATTENTION_BY_GROUP.get(group, "探索线索 / 仅留档"),
            "title": c.get("title"), "subtitle": c.get("subtitle"),
            "kind": kind, "time_position": c.get("time_position"),
            "window_hint": _month_hint(c),
            "why_now": c.get("why_now"),
            "statistical_reason": _stat_reason(c),
            "mechanism_links": mech,
            "trigger_type": c.get("trigger_type"), "watch_next": c.get("watch_next"),
            "invalidate_if": c.get("invalidate_if"), "gap": c.get("gap"),
            "evidence_ref": c.get("evidence_ref"),
            "source_artifacts": c.get("source"),
            "representative_stocks": (c.get("representative_stocks") or [])[:6],
            "representative_stocks_total": len(c.get("representative_stocks") or []),
            "stock_gap_reason": c.get("stock_gap_reason"),
            "interpretable": _interpretable(c),
            "board_note": None if _interpretable(c) else (
                next((e["classification_note"] for e in sem["entries"]
                      if e["series_id"] == _card_series(c.get("id"))), None)),
        })

    # ── 机制链接计数（两个具名子计数 + 显式总和） ──
    seasonal_linked = [x["id"] for x in items
                       if any(m["scope"] == SCOPE_SEASONAL for m in x["mechanism_links"])]
    current_linked = [x["id"] for x in items
                      if any(m["scope"] == SCOPE_CURRENT for m in x["mechanism_links"])]
    if set(seasonal_linked) & set(current_linked):
        raise RuntimeError("同一 item 同时命中两个机制链接 scope，口径互斥性被破坏")

    matched_boards = set()
    for x in items:
        for m in x["mechanism_links"]:
            matched_boards.add(m["board_series"])
    all_linked_boards = sorted(linked_boards)
    unmatched_boards = sorted(set(all_linked_boards) - matched_boards)
    link_counts_artifact = (link.get("counts") or {})

    items_by_kind = {}
    unlinked_by_kind = {}
    for x in items:
        items_by_kind[x["kind"]] = items_by_kind.get(x["kind"], 0) + 1
        if not x["mechanism_links"]:
            unlinked_by_kind[x["kind"]] = unlinked_by_kind.get(x["kind"], 0) + 1
    items_by_kind = _sorted_dict(items_by_kind)
    unlinked_by_kind = _sorted_dict(unlinked_by_kind)

    mechanism_link_counts = {
        "unit": MECHANISM_LINK_POLICY["count_unit"],
        "seasonal_card_linked_items": len(seasonal_linked),
        "current_object_linked_items": len(current_linked),
        "total_linked_items": len(seasonal_linked) + len(current_linked),
        "total_linked_items_includes": ["seasonal_card_linked_items",
                                        "current_object_linked_items"],
        "total_linked_items_excludes": {
            "special_hypothesis_items": items_by_kind.get("SPECIAL_HYPOTHESIS", 0),
            "upstream_or_downstream_proxy_matches": 0,
            "semantic_or_substring_matches": 0,
            "items_matched_to_an_event_without_board_link": 0,
        },
        "linked_item_ids": {
            SCOPE_SEASONAL: sorted(seasonal_linked),
            SCOPE_CURRENT: sorted(current_linked),
        },
        "items_by_kind": items_by_kind,
        "unlinked_items_by_kind": unlinked_by_kind,
        "unlinked_items_by_kind_note":
            "SPECIAL_HYPOTHESIS 按口径本就不参与机制链接（不是匹配失败）；"
            "CURRENT_OBJECT 未命中的条目，指该对象自身证据列表里没有本期 LINKED 事件的可核 URL；"
            "SEASONAL_WINDOW 未命中的条目，指其板块序列不在本期 LINKED 板块集合内",
        "seasonal_cards_total": items_by_kind.get("SEASONAL_WINDOW", 0),
        "current_objects_total": items_by_kind.get("CURRENT_OBJECT", 0),
        "linked_board_series": sorted(matched_boards),
        "board_series_with_link_but_no_frontier_item": unmatched_boards,
        "board_series_with_link_but_no_frontier_item_note":
            "这些板块在 mechanism_board_link_v0_1.json 里有可核事件链接，但本期 16 张季节卡与 7 个"
            "当前对象均未指向它们 → 如实计 0，不用其他板块代理，也不把事件当作条目",
        "mechanism_events_in_window": link_counts_artifact.get("events"),
        "mechanism_events_linked_to_board": (link_counts_artifact.get("status") or {}).get("LINKED"),
        "mechanism_events_no_reliable_match": (link_counts_artifact.get("status") or {}).get("NO_LINK"),
        "explanation": "季节卡命中与当前对象命中是两条独立判据，互不替代；"
                       "总计数 = 两者之和，不代表机制轨已覆盖全部条目",
    }

    # ── Top 6（同 v0_1 规则） ──
    def _gate(c):
        h = c.get("history") or {}
        return (c.get("group") == "G1" and h.get("tier") == "STRICT"
                and h.get("oos_status") == "REPORTED"
                and (h.get("oos_hit_rate") or 0) >= 0.5
                and (h.get("pit_eligible_years") or 0) >= 1
                and c.get("time_position") != "INSUFFICIENT"
                and _interpretable(c))

    eligible = [c for c in cards if _gate(c)]
    excluded = [{"id": c["id"], "title": c.get("title"),
                 "reason": next((e["exclude_reason"] for e in sem["entries"]
                                 if e["series_id"] == _card_series(c.get("id"))),
                                "名称不可解释")}
                for c in cards
                if not _interpretable(c)
                and c.get("group") == "G1"
                and (c.get("history") or {}).get("oos_status") == "REPORTED"]
    top_cards = sorted(eligible, key=_evidence_key)[:TOP_N]
    theme_rows = [{
        "candidate_id": t["candidate_id"], "display_name": t["display_name"],
        "phase": t["industry_phase"]["declared"], "phase_label": t["industry_phase"]["label"],
        "reviewed_at": t["industry_phase"]["reviewed_at"],
        "research_days_old": t["industry_phase"]["research_days_old"],
        "review_status": t["industry_phase"]["review_status"],
        "market_as_of": t["market_layer"]["as_of"],
        "equal_weight": t["market_layer"]["equal_weight"],
        "decay_metrics": t["market_layer"].get("decay_metrics"),
        "tracking": t.get("tracking"),
        "signals": t["signals"],
        "stock_count": len(t["reference_stocks"]),
    } for t in tmark["themes"]]
    top6 = [{"id": c["id"], "rank": i + 1, "rank_reason": _rank_reason(c)}
            for i, c in enumerate(top_cards)]
    fixed = {
        "current_objects": [c["id"] for c in cards if c.get("kind") == "CURRENT_OBJECT"],
        "special_hypotheses": [c["id"] for c in cards if c.get("kind") == "SPECIAL_HYPOTHESIS"],
    }

    near_miss = (link.get("frontier_projection") or {}).get("near_miss")
    policy = dict(MECHANISM_LINK_POLICY)
    policy["source_artifact"] = os.path.basename(LINK)
    policy["near_miss"] = ([{
        "board_series": near_miss.get("board_series"),
        "frontier_item": near_miss.get("frontier_item"),
        "candidate_event_id": near_miss.get("candidate_event_id"),
        "decision": near_miss.get("decision"),
        "reason": near_miss.get("reason"),
        "counted": False,
    }] if near_miss else [])
    policy["rename_note"] = ("v0_2 起，机制链接拆成两个具名子计数并把范围写进字段名；"
                             "总计数单独命名且显式声明包含关系，不再用单一字段承载两种含义")

    board = {
        "artifact": "frontier_board", "artifact_version": "0.2", "generated_at": now,
        "supersedes": "frontier_board_v0_1.json",
        "source_kind": "DERIVED_FROM_EXISTING_ARTIFACTS",
        "purpose": "系统主动推出的前置观察清单：统计轨 + 机制轨并列，各自可核、互不冒充",
        "delta_from_v0_1": [
            "机制链接计数拆为 seasonal_card_linked_items / current_object_linked_items，"
            "并给出 total_linked_items（= 两者之和，includes 已声明）",
            "重建改用最新 candidate_digest（v0_18），修复 v0_1 --check 的输入版本漂移",
            "每条命中都写入 mapping_source / match_method / confidence / join_basis，便于人工核对",
            "日历轨不重写：只读引用 event_calendar_v0_1.json，与 v0_1 完全一致",
        ],
        "tracks": {
            "statistical": {
                "as_of": digest.get("as_of"), "cadence": "QUARTERLY",
                "source": os.path.basename(paths["digest"]),
                "note": "历史统计按季度全量重算；每周行情/信息更新不改本轨 as_of",
            },
            "mechanism": {
                "as_of": radar.get("as_of"), "cadence": "WEEKLY",
                "source": [os.path.basename(paths["radar_view"]),
                           os.path.basename(CALENDAR),
                           os.path.basename(LINK)],
                "note": "使用者每周触发、AI 辅助更新行情与市场信息后重算；"
                        "无后端、无常驻抓取、无新增 CI Job",
                "feed_window": [t_start, t_end],
            },
        },
        "group_rule": {
            "order": GROUP_ORDER,
            "source": digest.get("group_rule"),
            "meaning": "研究浏览优先顺序：分组 G1→G4，组内按证据强度；"
                       "不是收益排序、不是概率、不是买卖建议",
            "attention_label_rule": ATTENTION_BY_GROUP,
        },
        "selection_rule": {**SELECTION_RULE,
                           "hard_gate": SELECTION_RULE["hard_gate"] +
                                        "；且 interpretable == true（名称不可解释的分类兜底桶不进精选）"},
        "top6": top6,
        "top6_shortfall": {
            "actual": len(top6), "max": TOP_N,
            "reason": None if len(top6) >= TOP_N else
                      ("本期符合硬门槛（G1 + STRICT + OOS REPORTED + oos_hit_rate≥0.5 + "
                       "pit_eligible_years≥1 + interpretable）的板块只有 %d 条；"
                       "季节性窗口按月变化，不补造、不降低门槛" % len(top6)),
        },
        "excluded_from_top6": excluded,
        "fixed_sections": fixed,
        "mechanism_link_policy": policy,
        "mechanism_link_counts": mechanism_link_counts,
        "board_semantics": {
            "source": os.path.basename(BOARD_SEMANTICS),
            "counts": sem["counts"],
            "known_gaps": sem["known_gaps"],
            "entries": sem["entries"],
        },
        "theme_market": {
            "source": os.path.basename(THEME_MARKET),
            "as_of": tmark["as_of"], "cadence": tmark["cadence"],
            "phase_governance": tmark["phase_governance"],
            "counts": tmark["counts"],
            "themes": theme_rows,
            "limits": tmark["limits"],
        },
        "hit_rate_definition": HIT_RATE_DEFINITION,
        "counts": {
            "items": len(items),
            "by_group": {g: sum(1 for x in items if x["group"] == g) for g in GROUP_ORDER},
            "by_track": {"STATISTICAL": len(items)},
            "with_representative_stocks": sum(1 for x in items if x["representative_stocks_total"]),
            "mechanism_feed": len(feed),
            "calendar_entries": len(cal.get("entries") or []),
            "top6_eligible": len(eligible),
            "top6_selected": len(top6),
            "excluded_from_top6": len(excluded),
            "fuzzy_boards": len(sem["entries"]),
            "theme_market_rows": len(theme_rows),
            "note": "机制链接条数不在本块：见 mechanism_link_counts（两个子计数 + 显式总和）",
        },
        "limits": [
            "★ 两轨**并列**，统计理由与机制理由分别标注各自 as_of；不做因果拼接。",
            "★ 机制链接计的是 **item 条数**，分两个具名子计数：季节卡命中 %d 条、当前对象命中 %d 条；"
            "两者判据不同，不可互相替代。" % (len(seasonal_linked), len(current_linked)),
            "★ 有机制链接**不等于**该条目被机制驱动：序列/URL 精确相等只说明作用对象同属一个环节。",
            "★ 统计理由是历史重复与样本外检验结果，**未校准、不是未来概率**；"
            "5/10/20 日超额只作行情附注，不参与研究增量验收。",
            "★ 「值得关注 / 可斟酌的决策点」= 前置观察窗口 / 研究起点，"
            "**不是买卖点**；具体的买卖决策由使用者自行做出。",
            "★ 窗口只有**月份级**，产物无精确起止交易日，不推算具体交易日。",
            "★ 机制轨的事件标题/日期/URL 是可核事实；与板块的关联是显式词表映射，不证明因果。",
            "★ 日历只含库内可核事实，本版引用 event_calendar_v0_1.json（内容与 v0_1 一致）；"
            "未来政策日程、历史证券名称快照尚未接入，见该产物 known_gaps。",
            "★ 「命中率」= 历史该板块×月份窗口跑赢沪深300 的年份占比，**不是**事件命中，"
            "也不预测未来涨跌；页面一律显示为「历史跑赢 N/M 年」。",
            "★ 个股参照来自**当前概念成分 + 基准日历对齐**（幸存者/成分变更偏差）；"
            "行业板块无历史成分名单，如实标 NO_HISTORICAL_CONSTITUENTS，**不编造代表股**。",
            "★ 本产物不含启发式打分字段；wilson_ci_low 是公开统计区间下界，"
            "只作平局裁决与可核依据，不是分数。",
            "★ 名称含「其他 / 综合」的分类兜底桶**不进精选**，但保留统计、单独展示并给出排除理由。",
            "★ 未链接的板块（%s）如实列在 mechanism_link_counts，不用近似板块凑数。"
            % (" / ".join(unmatched_boards) if unmatched_boards else "无"),
        ],
        "items": items,
        "mechanism_feed": feed,
        "calendar_ref": os.path.basename(CALENDAR),
        "calendar_layer": {
            "artifact": os.path.basename(CALENDAR),
            "unchanged_from_v0_1": True,
            "as_of": cal.get("as_of"),
            "entries": len(cal.get("entries") or []),
            "hypotheses": [h.get("pattern_id") for h in (cal.get("hypotheses") or [])],
            "known_gaps": [g.get("id") for g in (cal.get("known_gaps") or [])],
            "note": "本版不重写日历产物，逐字节只读引用；日历轨内容与 v0_1 完全一致",
        },
        "source_sha256_16": {os.path.basename(p): _sha(p) for p in
                             list(paths.values()) + [CALENDAR, LINK, BOARD_SEMANTICS, THEME_MARKET]},
    }
    return board, paths


def linked_boards_all(linked_boards, url):
    """按事件 URL 精确相等找 LINKED 板块链接（不做子串 / 域名 / 标题近似）。"""
    out = []
    for sid in sorted(linked_boards):
        for cand in linked_boards[sid]:
            if (cand["link"].get("event") or {}).get("url") == url:
                out.append(cand)
    return out


def check():
    errs = []
    if not os.path.exists(OUT_BOARD):
        print("FAIL 产物不存在：%s" % OUT_BOARD)
        return 1
    board, paths = build()
    cur = _load(OUT_BOARD)

    def norm(o):
        o = dict(o)
        o.pop("generated_at", None)
        return json.dumps(o, ensure_ascii=False, sort_keys=True)

    if norm(cur) != norm(board):
        errs.append("frontier_board_v0_2 与重新派生结果不一致（逐字段）")

    items = cur.get("items") or []
    if not items:
        errs.append("零条目前瞻排程不得通过校验")
    if [x["order"] for x in items] != list(range(len(items))):
        errs.append("order 必须连续，且按 G1→G4 后组内证据强度")
    groups = [x["group"] for x in items]
    if groups != sorted(groups, key=lambda g: GROUP_ORDER.index(g) if g in GROUP_ORDER else 99):
        errs.append("默认顺序不是 G1→G4 研究浏览顺序")
    for x in items:
        if x["attention_label"] != ATTENTION_BY_GROUP.get(x["group"], "探索线索 / 仅留档"):
            errs.append("%s attention_label 与分组规则不符" % x["id"])

    # ── 机制链接：结构、范围互斥、依据完整性 ──
    mc = cur.get("mechanism_link_counts") or {}
    seen = {SCOPE_SEASONAL: [], SCOPE_CURRENT: []}
    for x in items:
        links = x.get("mechanism_links")
        if links is None:
            errs.append("%s 缺 mechanism_links 字段" % x["id"])
            continue
        scopes = [m.get("scope") for m in links]
        if len(scopes) != len(set(scopes)):
            errs.append("%s 同一 scope 重复计数" % x["id"])
        for m in links:
            s = m.get("scope")
            if s not in (SCOPE_SEASONAL, SCOPE_CURRENT):
                errs.append("%s 机制链接 scope 非法：%s" % (x["id"], s))
                continue
            seen[s].append(x["id"])
            if s == SCOPE_SEASONAL:
                if x["kind"] != "SEASONAL_WINDOW" or not x["id"].startswith("SEAS-"):
                    errs.append("%s 非季节卡却计入季节卡命中" % x["id"])
                if not re.match(r"SEAS-%s-M\d+$" % re.escape(m.get("board_series") or ""),
                                x["id"] or ""):
                    errs.append("%s 季节卡命中但 id 与 board_series 不相等" % x["id"])
            if s == SCOPE_CURRENT and x["kind"] != "CURRENT_OBJECT":
                errs.append("%s 非当前对象却计入当前对象命中" % x["id"])
            if not (m.get("event_url") or "").startswith(("http://", "https://")):
                errs.append("%s 机制链接缺可核 URL" % x["id"])
            if not m.get("board_mapping_source"):
                errs.append("%s 机制链接缺板块映射来源" % x["id"])
            if not m.get("join_basis"):
                errs.append("%s 机制链接缺命中依据" % x["id"])
            if not m.get("event_id"):
                errs.append("%s 机制链接缺事件 id" % x["id"])
            if m.get("item_match_method") != MECHANISM_LINK_POLICY["scopes"][s]["match_method"]:
                errs.append("%s 机制链接的条目匹配方式与 scope 声明不符" % x["id"])
            if (m.get("confidence") or {}).get("is_probability") is not False:
                errs.append("%s 机制链接置信度被写成概率" % x["id"])
            if (m.get("confidence") or {}).get("grade") not in ("HIGH", "MEDIUM"):
                errs.append("%s 机制链接置信等级非法" % x["id"])
            if s == SCOPE_CURRENT:
                me = m.get("matched_evidence") or {}
                if not me.get("evidence_id") or me.get("source_url") != m.get("event_url"):
                    errs.append("%s 当前对象命中缺逐字符相等的证据记录" % x["id"])
    for s in (SCOPE_SEASONAL, SCOPE_CURRENT):
        if len(seen[s]) != len(set(seen[s])):
            errs.append("%s 出现重复条目" % s)

    if mc.get("seasonal_card_linked_items") != len(seen[SCOPE_SEASONAL]):
        errs.append("seasonal_card_linked_items 与 items 复算不一致")
    if mc.get("current_object_linked_items") != len(seen[SCOPE_CURRENT]):
        errs.append("current_object_linked_items 与 items 复算不一致")
    if mc.get("total_linked_items") != (len(seen[SCOPE_SEASONAL]) + len(seen[SCOPE_CURRENT])):
        errs.append("total_linked_items 不等于两个子计数之和")
    if mc.get("total_linked_items_includes") != ["seasonal_card_linked_items",
                                                 "current_object_linked_items"]:
        errs.append("total_linked_items 未声明包含范围")

    # ── 独立复算：两条判据各自重跑一遍（不依赖 items 构建过程） ──
    link_art = _load(LINK)
    digest_art = _load(paths["digest"])
    lb = _linked_boards(link_art)
    seasonal_want = sorted(
        c["id"] for c in digest_art.get("cards") or []
        if c.get("kind") == "SEASONAL_WINDOW"
        and re.match(r"SEAS-([A-Za-z0-9_]+)-M\d+$", c.get("id") or "")
        and re.match(r"SEAS-([A-Za-z0-9_]+)-M\d+$", c.get("id") or "").group(1) in lb)
    current_want = sorted(
        c["id"] for c in digest_art.get("cards") or []
        if c.get("kind") == "CURRENT_OBJECT"
        and any(ev.get("source_url") and linked_boards_all(lb, ev["source_url"])
                for ev in (c.get("evidence") or [])))
    if sorted(seen[SCOPE_SEASONAL]) != seasonal_want:
        errs.append("季节卡命中与独立复算不一致：产物 %s vs 复算 %s"
                    % (sorted(seen[SCOPE_SEASONAL]), seasonal_want))
    if sorted(seen[SCOPE_CURRENT]) != current_want:
        errs.append("当前对象命中与独立复算不一致：产物 %s vs 复算 %s"
                    % (sorted(seen[SCOPE_CURRENT]), current_want))

    # ── 输入版本必须是最新（v0_1 的 --check 失败根因就是这里漂移） ──
    if (cur.get("tracks") or {}).get("statistical", {}).get("source") != os.path.basename(paths["digest"]):
        errs.append("统计轨 source 不是最新 digest：%s" % os.path.basename(paths["digest"]))

    # ── 近失必须记为未计入，且不得真的计入 ──
    pol = cur.get("mechanism_link_policy") or {}
    for nm in pol.get("near_miss") or []:
        if nm.get("decision") != "REJECTED" or nm.get("counted") is not False:
            errs.append("近失记录未标 REJECTED / counted=false")
        if nm.get("board_series") in {m["board_series"] for x in items
                                      for m in x["mechanism_links"]}:
            errs.append("近失板块 %s 被计入机制链接" % nm.get("board_series"))

    # ── 禁用字段/措辞；含混旧字段名不得出现在 v0_2 ──
    blob = json.dumps(cur, ensure_ascii=False)
    for banned in ("priority_score", "wilson_low", "INTERNAL_EVAL_ONLY", "买入", "卖出",
                   "目标价", "仓位", "胜率", "推荐买入", "with_mechanism_link"):
        if banned in blob:
            errs.append("产物出现禁用字段/措辞：%s" % banned)

    tr = cur.get("tracks") or {}
    if not tr.get("statistical", {}).get("as_of") or not tr.get("mechanism", {}).get("as_of"):
        errs.append("两轨 as_of 缺失")
    if tr.get("statistical", {}).get("cadence") != "QUARTERLY" or \
       tr.get("mechanism", {}).get("cadence") != "WEEKLY":
        errs.append("两轨更新节奏声明错误")

    # ── 日历轨引用一致性 ──
    cal = _load(CALENDAR)
    cl = cur.get("calendar_layer") or {}
    if cl.get("unchanged_from_v0_1") is not True:
        errs.append("日历层未声明与 v0_1 一致")
    if cl.get("entries") != len(cal.get("entries") or []):
        errs.append("日历条目数与引用产物不一致")
    if cur.get("calendar_ref") != os.path.basename(CALENDAR):
        errs.append("calendar_ref 与实际引用不一致")
    if not any(h.get("pattern_id") == "ZODIAC_NAME" for h in cal.get("hypotheses") or []):
        errs.append("引用的日历产物缺 ZODIAC_NAME 假说登记")

    # ── Top6 / 个股 / 命中率口径不变量（与 v0_1 同规则） ──
    by_id = {x["id"]: x for x in items}
    top = cur.get("top6") or []
    if not (1 <= len(top) <= TOP_N):
        errs.append("Top 精选必须在 1..%d 条之间，实际 %d" % (TOP_N, len(top)))
    sf = cur.get("top6_shortfall") or {}
    if sf.get("actual") != len(top) or sf.get("max") != TOP_N:
        errs.append("top6_shortfall 与实际条数不一致")
    if len(top) < TOP_N and not sf.get("reason"):
        errs.append("精选不足 %d 条但未写原因" % TOP_N)
    if len(top) == TOP_N and sf.get("reason"):
        errs.append("精选已满 %d 条却仍写不足原因" % TOP_N)
    if len({t["id"] for t in top}) != len(top):
        errs.append("Top 6 出现重复 id")
    for i, t in enumerate(top, 1):
        x = by_id.get(t["id"])
        if not x:
            errs.append("Top 6 的 %s 不在 items 里" % t["id"])
            continue
        if t["rank"] != i:
            errs.append("Top 6 rank 不连续：%s" % t["id"])
        if not t.get("rank_reason"):
            errs.append("Top 6 的 %s 缺可核排序理由" % t["id"])
    fixed = cur.get("fixed_sections") or {}
    for key in ("current_objects", "special_hypotheses"):
        for cid in fixed.get(key) or []:
            if cid not in by_id:
                errs.append("固定区 %s 的 %s 不在 items 里" % (key, cid))
        if set(fixed.get(key) or []) & {t["id"] for t in top}:
            errs.append("固定区 %s 与 Top 6 不得重复" % key)
    if cur["counts"]["with_representative_stocks"] == 0:
        errs.append("个股参照字段丢失")
    for x in items:
        if "representative_stocks" not in x or "stock_gap_reason" not in x:
            errs.append("%s 缺个股/缺股原因字段" % x["id"])
            break
    if cur.get("hit_rate_definition") != HIT_RATE_DEFINITION:
        errs.append("hit_rate_definition 与常量不一致")

    # ── 板块可解释性 / 阶段语义不变量 ──
    bs = cur.get("board_semantics") or {}
    if len(bs.get("entries") or []) != cur["counts"]["fuzzy_boards"]:
        errs.append("模糊板块条目数与 counts 不一致")
    for x in items:
        if "interpretable" not in x:
            errs.append("%s 缺 interpretable 字段" % x["id"]); break
    tm = cur.get("theme_market") or {}
    if len(tm.get("themes") or []) != len(fixed.get("current_objects") or []):
        errs.append("主题行情行数与固定区当前主题数不一致")
    if (tm.get("phase_governance") or {}).get("update_policy", {}).get("auto_change_phase") is not False:
        errs.append("阶段被允许自动改写（违反 v0.79 决策）")

    if errs:
        for e in errs:
            print("  FAIL", e)
        print("\n--check：%d 项 FAIL。" % len(errs))
        return 1
    print("--check PASS · items=%d · 季节卡命中=%d · 当前对象命中=%d · 合计=%d · "
          "机制事件=%d · 日历=%d · 统计轨 source=%s"
          % (len(items), mc["seasonal_card_linked_items"], mc["current_object_linked_items"],
             mc["total_linked_items"], cur["counts"]["mechanism_feed"],
             cur["counts"]["calendar_entries"], tr["statistical"]["source"]))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        return check()
    board, paths = build()
    if not a.write:
        mc = board["mechanism_link_counts"]
        print("输入：", ", ".join(os.path.basename(p) for p in paths.values()))
        print("items=%d  G1/G2/G3/G4=%s  季节卡命中=%d  当前对象命中=%d  合计=%d"
              % (board["counts"]["items"],
                 "/".join(str(board["counts"]["by_group"][g]) for g in GROUP_ORDER),
                 mc["seasonal_card_linked_items"], mc["current_object_linked_items"],
                 mc["total_linked_items"]))
        return 0
    with open(OUT_BOARD, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(board, ensure_ascii=False, indent=1) + "\n")
    print("已生成 %s（%d 字节）" % (os.path.relpath(OUT_BOARD, REPO),
                                   os.path.getsize(OUT_BOARD)))
    return check()


if __name__ == "__main__":
    sys.exit(main())
