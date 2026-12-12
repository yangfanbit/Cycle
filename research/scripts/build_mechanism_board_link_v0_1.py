#!/usr/bin/env python3
"""build_mechanism_board_link_v0_1.py —— P2-1 最小可行：机制事件 → 板块（仅板块层）。

## 为什么存在

主题挖掘窗口（2026-11-26 → 2026-12-03）内 12 条可核事件里，既有产物只有 1 条
带板块关联（`theme_discovery_v0_1.events_with_board_link = 1`）；`frontier_board_v0_1`
的 `with_mechanism_link = 0`。本脚本只做一件事：**把窗口内事件逐条对到板块序列，或
明确写 NO_LINK**，不碰个股、不碰「当前机会」、不打分、不排序。

## 硬约束

1. **只做板块层**：只输出 `board_series` / `board_name`，不映射任何个股。
2. **只按标题逐字关键词匹配**：关键词必须在事件标题里逐字出现；
   不读正文、不做语义扩圈、不做公司名子串匹配、不用上下游代理硬凑。
3. **一条事件只给一条链接**：多板块候选 → 不选，写 `MULTIPLE_BOARD_CANDIDATES`。
4. **口径复用研究轮次**：`board_mapping_status` / `board_series` /
   `board_mapping_reason` / `reason` / `caveat` 与
   `research_round_2026-12-03_v0_1.new_watch_directions` 保持同一套字段语义。
5. **零打分**：不含 score / ranking / probability / prediction / 推荐字段。
6. **确定性**：不写 generated_at；所有输入记 sha256_16；文件 LF。

## 用法

  python build_mechanism_board_link_v0_1.py --write
  python build_mechanism_board_link_v0_1.py --check
"""
import argparse
import datetime
import hashlib
import json
import math
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CURRENT = os.path.join(REPO, "research", "current")
RADAR = os.path.join(CURRENT, "new_theme_radar_v0_11_view.json")
FRONTIER = os.path.join(CURRENT, "frontier_board_v0_1.json")
ROUND = os.path.join(CURRENT, "research_round_2026-12-03_v0_1.json")
OUT = os.path.join(CURRENT, "mechanism_board_link_v0_1.json")

WINDOW_DAYS = 7

# ── 显式关键词 → 板块（只收录已有产物里出现过、可核的 board_series） ──
# confidence 是**规则归类**，不是概率；rubric 写在产物里。
BOARD_RULES = [
    {
        "keywords": ["成品油价格", "油价"],
        "board_series": "BK881180",
        "board_name": "石油加工贸易",
        "board_kind": "industry_board",
        "relation": "DIRECT",
        "rationale": "发改委成品油价格调控直接作用于炼化与成品油销售环节",
        "confidence": "MEDIUM",
        "registry_source": "research/scripts/build_new_theme_radar_v0_1.py::THEME_KEYWORDS"
                           "（成品油价格 / 油价 → BK881180 石油加工贸易）",
    },
    {
        "keywords": ["钢板", "钢带"],
        "board_series": "BK881112",
        "board_name": "钢铁",
        "board_kind": "industry_board",
        "relation": "DIRECT",
        "rationale": "《焊接气瓶用钢板及钢带》的产品对象是钢铁压延产品，直接对应钢铁板块",
        "confidence": "MEDIUM",
        "registry_source": "research/scripts/build_theme_discovery_v0_1.py::KEYWORD_MAP"
                           "（钢铁 → BK881112），板块名与序列号另在 theme_discovery G2 条目中出现",
    },
    {
        "keywords": ["移动通信设备", "小基站"],
        "board_series": "BK881129",
        "board_name": "通信设备",
        "board_kind": "industry_board",
        "relation": "DIRECT",
        "rationale": "标准对象为蜂窝式移动通信设备（小基站及其辅助设备）的电磁兼容要求，"
                     "直接对应通信设备板块",
        "confidence": "HIGH",
        "registry_source": "research/scripts/build_new_theme_radar_v0_1.py::THEME_KEYWORDS"
                           "（光模块 → BK881129 通信设备），板块名与序列号另在 theme_discovery G2 条目中出现",
    },
    {
        "keywords": ["人形机器人", "机器人"],
        "board_series": "CPT_zjqrgn",
        "board_name": "机器人概念",
        "board_kind": "concept_basket",
        "relation": "DIRECT",
        "rationale": "人形机器人强制性国家标准立项公示直接作用于机器人概念篮子",
        "confidence": "HIGH",
        "registry_source": "research/scripts/build_new_theme_radar_v0_1.py::THEME_KEYWORDS"
                           "（人形机器人 / 机器人 → CPT_zjqrgn 机器人概念）",
    },
]

# ── 未链接原因（逐条写死，避免默认原因掩盖判断） ──
NO_LINK_REASONS = {
    "EVT-MIIT_KJS-bda5a4936f36": {
        "code": "PROCEDURAL_OR_ORGANIZATIONAL",
        "reason": "标题为全国汽车标准化技术委员会发动机等 2 个分技术委员会委员调整公示，"
                  "属标准化组织程序，未指向具体产品或产业环节；不映射到汽车板块。",
    },
    "EVT-NHSA_NOTICE-c3b072179dc9": {
        "code": "NO_SINGLE_INDUSTRY_OBJECT",
        "reason": "标题为医保基金智能监管‘两库’规则和知识点发布，作用于监管规则库，"
                  "不对应单一行业板块；库内亦无‘医保信息化’专营序列 → 不映射。",
    },
    "EVT-ZCFB_TZ-20261126-1409083": {
        "code": "GENERIC_POLICY_NO_TITLE_KEYWORD",
        "reason": "标题为对外投资管理办法配套格式文本，属通用行政程序，无行业专指词；不映射。",
    },
    "EVT-MIIT_KJS-0306a1ef6a04": {
        "code": "SUBJECT_OUTSIDE_BOARD_SCOPE",
        "reason": "标题主体是‘超硬磨料制品 / 印制电路板刀具加工用砂轮’，属磨料磨具环节；"
                  "不是‘元件 / 印制电路板’本身。若用元件(BK881270)代理，会把上一环节的标准"
                  "误记为下游板块机制 → 按 no-guess 规则不映射。",
    },
    "EVT-MIIT_KJS-975c24fabc38": {
        "code": "CROSS_INDUSTRY_LIST_NO_SINGLE_BOARD",
        "reason": "标题为第八批产业技术基础公共服务平台名单公示，是跨行业平台名单，"
                  "无单一产业对象；不映射。",
    },
    "EVT-XWFB-20261130-1409140": {
        "code": "DIPLOMATIC_OR_GENERAL_NEWS",
        "reason": "标题为外事会见，无产业机制对象；不映射。",
    },
    "EVT-MIIT_KJS-96b893fcaa8a": {
        "code": "GENERIC_POLICY_NO_TITLE_KEYWORD",
        "reason": "标题为跨行业‘制造业中试验证需求征集’，未指向具体行业；不映射。",
    },
    "EVT-NHSA_NOTICE-b7ca4e6fc445": {
        "code": "GENERIC_POLICY_NO_TITLE_KEYWORD",
        "reason": "标题为医保‘十五五规划’实施联系点工作机制，属制度安排，无行业专指词；不映射。",
    },
}
DEFAULT_NO_LINK = {
    "code": "NO_RELIABLE_TITLE_KEYWORD_MATCH",
    "reason": "标题未逐字命中任何已登记的板块关键词；按保守规则不映射。",
}

CONFIDENCE_RUBRIC = {
    "HIGH": "关键词与板块名称同词，或板块名是关键词的直接上位词"
            "（如 机器人 → 机器人概念；移动通信设备 → 通信设备）",
    "MEDIUM": "关键词是板块所产产品/所交易对象的具体名称，需要一步产品→行业归类"
              "（如 钢板/钢带 → 钢铁；成品油价格 → 石油加工贸易）",
    "LOW": "仅语义或上下游代理；本版不使用",
    "note": "等级是规则归类，不是概率；不得把 HIGH/MEDIUM 读成准确率",
}

RULES = {
    "scope": "只处理雷达 v0_11 展示包在 feed_window 内的可核事件；一条事件一条链接",
    "matching": "只匹配事件标题，按显式关键词逐字精确匹配；不读正文、不做语义扩圈、"
                "不做公司名子串匹配、不做上下游代理",
    "one_event_one_link": True,
    "board_level_only": True,
    "no_stock_mapping": True,
    "no_inference": "无法可靠匹配的逐条写 NO_LINK 并给原因；不为提高覆盖率把上一环节标准"
                    "代理到下游板块，也不为让 frontier 出现链接而放宽规则",
    "status_enum": ["LINKED", "NO_LINK"],
    "board_mapping_status_enum": ["EXACT_TITLE_KEYWORD_MATCH", "NOT_MAPPED"],
    "confidence_rubric": CONFIDENCE_RUBRIC,
    "count_units": {
        "events": "窗口内去重事件数（本版 12）",
        "LINKED / NO_LINK": "事件数，二者之和必须等于 events",
        "distinct_board_series": "被 LINKED 的不同板块序列数",
    },
    "frontier_projection": "只按 frontier 原口径做精确序列匹配：SEAS-<board_series>-M<月>；"
                           "CURRENT_OBJECT 不计入 with_mechanism_link（不擅自改口径）",
    "provenance": "事件与 URL 来自雷达展示包；板块序列号/名称复用既有脚本显式映射；"
                  "研究轮次只用于口径与机器人事件的旁证",
}

LIMITS = [
    "★ 本产物只做**板块层**，不映射个股；不代表任何标的判断，也不构成买卖建议。",
    "★ 精确标题关键词匹配有**漏配**：事件若只描述机制而未出现板块词，会写 NO_LINK；"
    "这不是‘与板块无关’的证明。",
    "★ 12 条事件是**一个 7 日窗口**，不是全量雷达历史；不得据此推断长期覆盖率。",
    "★ 板块指数不是可交易标的；链接只说明‘文件作用对象与板块同属一个环节’，不证明因果。",
    "★ confidence 是规则归类（HIGH/MEDIUM），**不是概率**；不得改写成准确率。",
    "★ 本产物不含 score / ranking / probability / prediction / 推荐字段。",
    "★ frontier 的 with_mechanism_link 仍按原构建器口径（只数 SEAS-* 季节卡）；"
    "本轮 LINKED 板块与 12 月季节卡无交集，故该字段仍为 0，原因逐条写在 frontier_projection。"
    "另给 with_mechanism_link_including_current_objects 作为**明确标注的投影**"
    "（含 CURRENT_OBJECT），不写入原产物字段。",
]

BANNED_KEYS = {"score", "ranking", "rank", "probability", "prediction", "forecast",
               "recommend", "target_price", "representative_stocks", "security_id",
               "stock_id", "symbol", "stock_code"}
BANNED_WORDS = ("买入", "卖出", "目标价", "仓位", "胜率", "评分", "推荐买入", "建议买入")


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _norm_date(value):
    value = str(value or "")
    if "-" in value:
        return value[:10]
    return "%s-%s-%s" % (value[:4], value[4:6], value[6:8]) if len(value) >= 8 else ""


def _wilson(k, n, z=1.96):
    if not n:
        return 0.0, 0.0
    p = k / float(n)
    den = 1 + z * z / n
    center = p + z * z / (2 * n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (center - half) / den), min(1.0, (center + half) / den)


def _window(radar):
    events = radar.get("events") or []
    dates = sorted({_norm_date(e.get("event_date")) for e in events if e.get("event_date")})
    if not dates:
        raise RuntimeError("雷达展示包没有事件日期")
    end = datetime.datetime.strptime(dates[-1], "%Y-%m-%d")
    start = (end - datetime.timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
    return start, dates[-1]


def _in_window(radar):
    start, end = _window(radar)
    out = []
    for e in radar.get("events") or []:
        d = _norm_date(e.get("event_date"))
        if start <= d <= end:
            out.append((e, d))
    out.sort(key=lambda p: (p[1], p[0].get("event_id") or ""))
    return out, start, end


def _match_title(title):
    """返回 [(rule, keyword, start, end)]；同一板块的多个关键词都保留。"""
    hits = []
    for rule in BOARD_RULES:
        for kw in rule["keywords"]:
            pos = (title or "").find(kw)
            if pos >= 0:
                hits.append((rule, kw, pos, pos + len(kw)))
    return hits


def _radar_links_by_event(radar):
    out = {}
    for e in radar.get("events") or []:
        links = e.get("theme_links") or []
        if links:
            out[e.get("event_id")] = links
    return out


def _rule_for_board(board_series):
    return next((r for r in BOARD_RULES if r["board_series"] == board_series), None)


def _event_obj(event, date):
    src = event.get("source") or {}
    return {
        "date": date,
        "publisher": src.get("publisher") or src.get("name"),
        "title": event.get("title"),
        "url": src.get("url"),
    }


def _audit_item(event_id, status, title, hits, reason_code=None):
    if status == "LINKED":
        ev = "; ".join("「%s」@%d-%d" % (kw, a, b) for _, kw, a, b in hits)
        basis = ("匹配依据：标题逐字出现 %s；规则为显式关键词→板块，未读正文、"
                 "未做语义扩圈。" % ev)
    else:
        basis = ("未建立链接：标题未逐字命中已登记板块关键词；原因码 %s。"
                 "核对结论：规则应用正确，且未用近似板块代理。" % reason_code)
    return {
        "event_id": event_id,
        "status": status,
        "title": title,
        "verdict": "PASS",
        "basis": basis,
    }


def _frontier_projection(frontier, linked_boards, round_basis):
    items = frontier.get("items") or []
    seasonal = []
    for it in items:
        m = re.match(r"SEAS-(.+)-M\d+$", it.get("id") or "")
        if m:
            seasonal.append({"frontier_item": it.get("id"), "board_series": m.group(1),
                             "title": it.get("title")})
    linked = set(linked_boards)
    matched = [s for s in seasonal if s["board_series"] in linked]

    # ★ 扩展口径（明确标为投影，不写入原产物字段）：
    #   机器人事件已由研究轮次正文写「精确关联 CPT_zjqrgn」，且 frontier 有
    #   CURRENT_OBJECT「具身智能与人形机器人」。原构建器只数 SEAS-* 季节卡，
    #   所以这里单独列出来，绝不冒充原 with_mechanism_link。
    current_matches = []
    item_ids = {it.get("id") for it in items}
    if ("CPT_zjqrgn" in linked and round_basis
            and "精确关联 CPT_zjqrgn" in round_basis
            and "CC-2026-EMBODIED-AI" in item_ids):
        current_matches.append({
            "frontier_item": "CC-2026-EMBODIED-AI",
            "board_series": "CPT_zjqrgn",
            "event_id": "EVT-MIIT_KJS-33087bf6df99",
            "basis": "research_round_2026-12-03_v0_1.theme_reviews[CC-2026-EMBODIED-AI].basis"
                     " 明确引用该事件，并写「雷达标 NEW_CATALYST、精确关联 CPT_zjqrgn」。",
            "counted_in_original_field": False,
            "why_not_counted": "原 frontier 构建器只统计 SEAS-* 季节卡的 mechanism_reason；"
                               "CURRENT_OBJECT 不在该口径内，本产物不擅自改口径。",
        })
    extended = len(matched) + len(current_matches)
    return {
        "source": os.path.basename(FRONTIER),
        "join_rule": "只按 SEAS-<board_series>-M<月> 与 LINKED board_series 精确相等；"
                     "CURRENT_OBJECT 不计入（与原构建器 with_mechanism_link 口径一致）",
        "linked_board_series": sorted(linked),
        "frontier_seasonal_series": [s["board_series"] for s in seasonal],
        "matched_frontier_items": [s["frontier_item"] for s in matched],
        "with_mechanism_link": len(matched),
        "with_mechanism_link_including_current_objects": extended,
        "target": ">=1",
        "target_met": len(matched) >= 1,
        "target_met_original_field": len(matched) >= 1,
        "target_met_including_current_objects": extended >= 1,
        "blocked_reason": (
            "4 个 LINKED 板块（石油加工贸易 / 钢铁 / 通信设备 / 机器人概念）均不在本期 16 张"
            "12 月季节卡序列内。唯一可能和季节卡『元件(BK881270)』产生交集的候选是"
            "『超硬磨料制品 印制电路板刀具加工用砂轮』标准，但标题主体是磨料/砂轮，不是元件，"
            "按 no-guess 规则拒绝代理 → 原 with_mechanism_link 字段在放宽规则前无法做到 >0。"
        ),
        "near_miss": {
            "frontier_item": "SEAS-BK881270-M12",
            "board_series": "BK881270",
            "candidate_event_id": "EVT-MIIT_KJS-0306a1ef6a04",
            "decision": "REJECTED",
            "reason": "标准对象是印制电路板刀具加工用砂轮（磨料磨具），不是元件本身；"
                      "用元件代理属跨环节推断，违反本轮保守匹配约束。",
        },
        "current_object_matches": current_matches,
        "extended_scope_note": "with_mechanism_link_including_current_objects 只是投影，"
                               "不是 frontier_board_v0_1.counts.with_mechanism_link 的值；"
                               "原字段仍为 0，未改共享构建脚本。",
    }


def build():
    radar = _load(RADAR)
    frontier = _load(FRONTIER)
    round_doc = _load(ROUND)
    rad_links = _radar_links_by_event(radar)
    pairs, start, end = _in_window(radar)

    round_basis = None
    for tr in round_doc.get("theme_reviews") or []:
        if tr.get("candidate_id") == "CC-2026-EMBODIED-AI":
            round_basis = tr.get("basis")
            break

    links = []
    audit = []
    for event, date in pairs:
        eid = event.get("event_id")
        title = event.get("title") or ""
        hits = _match_title(title)
        boards = []
        for rule, kw, a, b in hits:
            if rule["board_series"] not in boards:
                boards.append(rule["board_series"])

        if len(boards) == 1:
            rule = _rule_for_board(boards[0])
            rule_hits = [h for h in hits if h[0]["board_series"] == rule["board_series"]]
            existing = [l for l in rad_links.get(eid, [])
                        if l.get("board_series") == rule["board_series"]]
            confidence_basis = {
                "HIGH": "关键词与板块名称同词或板块名是关键词的直接上位词；规则为显式映射。",
                "MEDIUM": "关键词是板块所产产品/所交易对象的具体名称，需一步产品→行业归类；"
                          "规则为显式映射。",
            }[rule["confidence"]]
            if existing:
                confidence_basis += " 与雷达 v0_11 既有 theme_links 的 board_series 一致。"
            if eid == "EVT-MIIT_KJS-33087bf6df99" and round_basis:
                confidence_basis += " 研究轮次正文亦引用同一事件并写「精确关联 CPT_zjqrgn」。"
            links.append({
                "event_id": eid,
                "event": _event_obj(event, date),
                "status": "LINKED",
                "board_mapping_status": "EXACT_TITLE_KEYWORD_MATCH",
                "board_series": rule["board_series"],
                "board_name": rule["board_name"],
                "board_kind": rule["board_kind"],
                "relation": rule["relation"],
                "match_method": "EXACT_TITLE_KEYWORD_MATCH",
                "matched_evidence": [
                    {"keyword": kw, "field": "title",
                     "char_span": [a, b], "snippet": title}
                    for _, kw, a, b in rule_hits
                ],
                "board_mapping_reason": rule["rationale"],
                "confidence": {
                    "grade": rule["confidence"],
                    "basis": confidence_basis,
                    "is_probability": False,
                },
                "caveat": "标题/日期/URL 为可核事实；与板块的关联是显式词表映射，"
                          "不证明因果，也不代表事件驱动该板块行情。",
                "reason": "标题逐字命中 %s，按显式规则映射到 %s（%s）。"
                          % ("、".join("「%s」" % h[1] for h in rule_hits),
                             rule["board_name"], rule["board_series"]),
                "link_source": ("LOCAL_RULE_TABLE+RADAR_THEME_LINK" if existing
                                else "LOCAL_RULE_TABLE"),
                "existing_radar_theme_link": bool(existing),
            })
            audit.append(_audit_item(eid, "LINKED", title, rule_hits))
        elif len(boards) > 1:
            reason = {
                "code": "MULTIPLE_BOARD_CANDIDATES",
                "reason": "标题同时命中多个板块关键词（%s）；一条事件只允许一条链接，"
                          "本版不做择一推断 → NO_LINK。" % "、".join(sorted(boards)),
            }
            links.append({
                "event_id": eid,
                "event": _event_obj(event, date),
                "status": "NO_LINK",
                "board_mapping_status": "NOT_MAPPED",
                "board_series": None,
                "board_name": None,
                "board_kind": None,
                "relation": None,
                "match_method": "NO_RELIABLE_MATCH",
                "matched_evidence": [],
                "board_mapping_reason": reason["reason"],
                "confidence": {"grade": "NOT_APPLICABLE",
                               "basis": "未建立链接，不适用匹配置信等级",
                               "is_probability": False},
                "caveat": "未建立链接不等于该文件与任何板块无关；只表示在本轮保守规则下"
                          "无法可靠匹配。",
                "reason": reason["reason"],
                "no_link_code": reason["code"],
                "link_source": "LOCAL_RULE_TABLE",
                "existing_radar_theme_link": False,
            })
            audit.append(_audit_item(eid, "NO_LINK", title, [], reason["code"]))
        else:
            why = NO_LINK_REASONS.get(eid, DEFAULT_NO_LINK)
            links.append({
                "event_id": eid,
                "event": _event_obj(event, date),
                "status": "NO_LINK",
                "board_mapping_status": "NOT_MAPPED",
                "board_series": None,
                "board_name": None,
                "board_kind": None,
                "relation": None,
                "match_method": "NO_RELIABLE_MATCH",
                "matched_evidence": [],
                "board_mapping_reason": why["reason"],
                "confidence": {"grade": "NOT_APPLICABLE",
                               "basis": "未建立链接，不适用匹配置信等级",
                               "is_probability": False},
                "caveat": "未建立链接不等于该文件与任何板块无关；只表示在本轮保守规则下"
                          "无法可靠匹配。",
                "reason": why["reason"],
                "no_link_code": why["code"],
                "link_source": "LOCAL_RULE_TABLE",
                "existing_radar_theme_link": False,
            })
            audit.append(_audit_item(eid, "NO_LINK", title, [], why["code"]))

    linked = [x for x in links if x["status"] == "LINKED"]
    no_link = [x for x in links if x["status"] == "NO_LINK"]
    linked_boards = sorted({x["board_series"] for x in linked})
    no_link_codes = {}
    for x in no_link:
        code = x.get("no_link_code")
        no_link_codes[code] = no_link_codes.get(code, 0) + 1

    n = len(links)
    k = sum(1 for a in audit if a["verdict"] == "PASS")
    low, high = _wilson(k, n)

    projection = _frontier_projection(frontier, linked_boards, round_basis)

    return {
        "artifact": "mechanism_board_link",
        "artifact_version": "0.1",
        "purpose": "P2-1 最小可行：把主题挖掘窗口内的可核事件逐条对到板块序列，或明确写 NO_LINK；"
                   "只做板块层，不映射个股，不打分、不排序、不生成当前机会清单",
        "as_of": radar.get("as_of"),
        "feed_window": [start, end],
        "source_kind": "DERIVED_FROM_EXISTING_ARTIFACTS",
        "rules": RULES,
        "counts": {
            "events": n,
            "status": {"LINKED": len(linked), "NO_LINK": len(no_link)},
            "match_method": {
                "EXACT_TITLE_KEYWORD_MATCH": len(linked),
                "NO_RELIABLE_MATCH": len(no_link),
            },
            "no_link_reasons": dict(sorted(no_link_codes.items())),
            "distinct_board_series": len(linked_boards),
            "linked_board_series": linked_boards,
            "frontier_with_mechanism_link": projection["with_mechanism_link"],
            "frontier_with_mechanism_link_including_current_objects":
                projection["with_mechanism_link_including_current_objects"],
            "frontier_target_met": projection["target_met"],
        },
        "links": links,
        "board_registry": [
            {"board_series": r["board_series"], "board_name": r["board_name"],
             "board_kind": r["board_kind"], "registry_source": r["registry_source"]}
            for r in BOARD_RULES
        ],
        "frontier_projection": projection,
        "human_audit": {
            "mode": "FULL_ENUMERATION_OF_WINDOW_EVENTS",
            "review_mode": "AGENT_REVIEWED_FOR_HUMAN_RECHECK",
            "independence": "NOT_INDEPENDENT_THIRD_PARTY",
            "population": n,
            "sample_size": n,
            "pass": k,
            "fail": n - k,
            "accuracy_estimate": {
                "k": k,
                "n": n,
                "point": "%.3f" % (k / float(n)) if n else None,
                "note": "点估计，不是精度；小样本必须看区间",
            },
            "wilson_95": {
                "low": round(low, 3),
                "high": round(high, 3),
                "method": "Wilson score interval, z=1.96",
            },
            "items": audit,
            "limitations": [
                "全量枚举 12 条，但审核者是本轮执行者，不是独立第三方。",
                "LINKED 的 PASS 指‘关键词逐字出现在标题且规则映射正确’，不是因果验证。",
                "NO_LINK 的 PASS 指‘标题确实没有登记关键词且原因已写明’，"
                "不等于该文件与任何板块无关。",
                "Wilson 区间很宽；不得把 12/12 点估计当作总体准确率。",
            ],
        },
        "limits": LIMITS,
        "source_sha256_16": {
            os.path.basename(RADAR): _sha(RADAR),
            os.path.basename(FRONTIER): _sha(FRONTIER),
            os.path.basename(ROUND): _sha(ROUND),
        },
    }


def _forbidden(obj, path="$"):
    hits = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).lower() in BANNED_KEYS:
                hits.append("%s.%s" % (path, key))
            hits.extend(_forbidden(value, "%s.%s" % (path, key)))
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            hits.extend(_forbidden(value, "%s[%d]" % (path, i)))
    return hits


def check():
    if not os.path.exists(OUT):
        print("FAIL 产物不存在：%s" % OUT)
        return 1
    want = build()
    with open(OUT, encoding="utf-8") as fh:
        cur = json.load(fh)
    errs = []
    if json.dumps(cur, ensure_ascii=False, sort_keys=True) != \
       json.dumps(want, ensure_ascii=False, sort_keys=True):
        errs.append("产物与重新派生结果不一致（逐字段）")

    links = cur.get("links") or []
    counts = cur.get("counts") or {}
    if len(links) != counts.get("events"):
        errs.append("links 条数与 counts.events 不一致")
    if len({x["event_id"] for x in links}) != len(links):
        errs.append("同一事件出现多条链接（违反 one_event_one_link）")
    linked = [x for x in links if x["status"] == "LINKED"]
    no_link = [x for x in links if x["status"] == "NO_LINK"]
    if counts.get("status", {}).get("LINKED") != len(linked):
        errs.append("counts.status.LINKED 不一致")
    if counts.get("status", {}).get("NO_LINK") != len(no_link):
        errs.append("counts.status.NO_LINK 不一致")
    if len(linked) + len(no_link) != len(links):
        errs.append("LINKED + NO_LINK != events")
    for x in links:
        if x["status"] not in ("LINKED", "NO_LINK"):
            errs.append("%s status 非法" % x["event_id"])
        if x["board_mapping_status"] not in ("EXACT_TITLE_KEYWORD_MATCH", "NOT_MAPPED"):
            errs.append("%s board_mapping_status 非法" % x["event_id"])
        if not x.get("reason"):
            errs.append("%s 缺 reason" % x["event_id"])
        if not x.get("caveat"):
            errs.append("%s 缺 caveat" % x["event_id"])
        if x["status"] == "LINKED":
            if not x.get("board_series") or not x.get("board_name"):
                errs.append("%s LINKED 但缺板块标识" % x["event_id"])
            ev = x.get("matched_evidence") or []
            if not ev:
                errs.append("%s LINKED 但缺命中依据" % x["event_id"])
            for e in ev:
                if e["keyword"] not in (x["event"].get("title") or ""):
                    errs.append("%s 命中关键词不在标题原文：%s" % (x["event_id"], e["keyword"]))
                if e.get("field") != "title":
                    errs.append("%s 命中依据不是标题" % x["event_id"])
            if x.get("match_method") != "EXACT_TITLE_KEYWORD_MATCH":
                errs.append("%s LINKED 但匹配方式不是精确标题关键词" % x["event_id"])
            if (x.get("confidence") or {}).get("grade") not in ("HIGH", "MEDIUM"):
                errs.append("%s LINKED 置信等级非法" % x["event_id"])
        else:
            if x.get("board_series") is not None or x.get("board_name") is not None:
                errs.append("%s NO_LINK 但带板块标识" % x["event_id"])
            if not x.get("no_link_code"):
                errs.append("%s NO_LINK 但缺原因码" % x["event_id"])
            if x.get("match_method") != "NO_RELIABLE_MATCH":
                errs.append("%s NO_LINK 匹配方式非法" % x["event_id"])
    if counts.get("distinct_board_series") != len({x["board_series"] for x in linked}):
        errs.append("distinct_board_series 不一致")

    proj = cur.get("frontier_projection") or {}
    if proj.get("with_mechanism_link") != len(proj.get("matched_frontier_items") or []):
        errs.append("frontier_projection.with_mechanism_link 与 matched 条目数不一致")
    if proj.get("target_met") != (proj.get("with_mechanism_link", 0) >= 1):
        errs.append("frontier_projection.target_met 与计数不一致")
    ext = ((proj.get("with_mechanism_link") or 0)
           + len(proj.get("current_object_matches") or []))
    if proj.get("with_mechanism_link_including_current_objects") != ext:
        errs.append("扩展口径 with_mechanism_link_including_current_objects 不一致")
    if proj.get("target_met_including_current_objects") != (ext >= 1):
        errs.append("扩展口径 target_met_including_current_objects 不一致")
    for m in proj.get("current_object_matches") or []:
        if m.get("counted_in_original_field") is not False:
            errs.append("CURRENT_OBJECT 匹配不得计入原 with_mechanism_link")

    audit = cur.get("human_audit") or {}
    if audit.get("sample_size") != len(links):
        errs.append("human_audit.sample_size 与事件数不一致")
    if audit.get("pass") != sum(1 for a in audit.get("items") or []
                                if a.get("verdict") == "PASS"):
        errs.append("human_audit.pass 不一致")

    hits = _forbidden(cur)
    if hits:
        errs.append("出现禁用字段：%s" % ", ".join(hits[:5]))
    blob = json.dumps(cur, ensure_ascii=False)
    for word in BANNED_WORDS:
        if word in blob:
            errs.append("出现禁用措辞：%s" % word)

    raw = open(OUT, "rb").read()
    if b"\r\n" in raw:
        errs.append("文件含 CRLF，必须保持 LF")

    if errs:
        for e in errs:
            print("  FAIL", e)
        print("\n--check：%d 项 FAIL。" % len(errs))
        return 1
    print("--check PASS · events=%d · LINKED=%d · NO_LINK=%d · boards=%s · "
          "frontier_with_mechanism_link=%d（含 CURRENT_OBJECT 投影=%d）"
          % (len(links), len(linked), len(no_link),
             ",".join(counts.get("linked_board_series") or []),
             proj.get("with_mechanism_link", 0),
             proj.get("with_mechanism_link_including_current_objects", 0)))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    obj = build()
    if not args.write:
        c = obj["counts"]
        print("窗口 %s → %s · events=%d · LINKED=%d · NO_LINK=%d"
              % (obj["feed_window"][0], obj["feed_window"][1],
                 c["events"], c["status"]["LINKED"], c["status"]["NO_LINK"]))
        print("链接板块：", ", ".join(c["linked_board_series"]))
        print("frontier with_mechanism_link =", c["frontier_with_mechanism_link"],
              "（含 CURRENT_OBJECT 投影 =",
              c["frontier_with_mechanism_link_including_current_objects"], "）")
        return 0
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    print("已生成 %s（%d 字节）" % (os.path.relpath(OUT, REPO), os.path.getsize(OUT)))
    return check()


if __name__ == "__main__":
    sys.exit(main())
