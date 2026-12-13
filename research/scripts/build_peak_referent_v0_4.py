#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build_peak_referent_v0_4.py —— 逐条复核「参照物不是股价」的 15 个对象。

## 为什么有 v0_4

v0_3 修了 `C-2017-COMM-5G-SPECTRUM` 一处：参照物是板块指数 931079，却被
`kline_confirmation` 记成 `CONFIRMED`。而按 v0_2 / v0_3 的数据，同类对象还有 **15 个**：
它们的 `peak_referent` 已经不是股价，但 K 线证实状态仍是 `CONFIRMED`。

本脚本**不改任何参照物取值**（逐条复核后 15 个全部成立），只做两件事：

1. 把 15 个对象的复核过程写成 `v0_3_to_v0_4.review`：每条给出
   `basis_fields`（依据字段）+ `excerpts`（**逐字原文**）+ `conclusion`（为什么不是股价）。
   摘录在生成时用 `assert excerpt in 原字段` 机械校验，写不出来就失败。
2. 修正 `C-2018-MEDIA-GAMELICENSE` 的 `referent_basis_note`
   （v0_3 仍是派生器默认文案「未在本表中声明」，与覆盖层裁定的实际依据矛盾）。

其余 61 个对象与 v0_3 逐字节一致；v0_3 及更早版本**不覆盖、不删除**。

## 用法

    python research/scripts/build_peak_referent_v0_4.py
"""

from __future__ import annotations

import io
import json
import os
import sqlite3

REP = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "reports"
)
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.path.join(REPO, "research", "database", "cycle_research.db")
SRC = os.path.join(REP, "peak_referent_v0_3.json")
OUT = os.path.join(REP, "peak_referent_v0_4.json")

MEDIA = "C-2018-MEDIA-GAMELICENSE"
MEDIA_NOTE_OLD = "未在本表中声明"
MEDIA_NOTE_NEW = (
    "campaign research_notes 明确参照物为板块指数（中证传媒指数 399971 收盘高点 2019-03-12）；"
    "peak 日 ±7 日内的两条证据均为指数日行情与基准对照，未点名任何已登记标的的股价高点。"
)

# ---------------------------------------------------------------------------
# 逐条复核（ThreeC Agent · 2026-12-13）
#   excerpts 必须是 DB 原字段的**逐字子串**，生成时断言；不做摘要、不改写。
# ---------------------------------------------------------------------------
REVIEW = [
    {
        "campaign_id": MEDIA,
        "peak_referent": "SECTOR_INDEX_HIGH",
        "basis_fields": ["campaigns.research_notes", "evidences.description"],
        "excerpts": [
            ("campaigns.research_notes",
             "参照物 = 板块指数（中证传媒指数 399971 收盘高点 2019-03-12）"),
            ("evidences.description",
             "中证传媒指数（399971）2019 年内最低收盘 1072.63（2019-01-31）、"
             "最高收盘 1569.91（2019-03-12）"),
        ],
        "conclusion": (
            "research_notes 直接写明参照物是板块指数（中证传媒 399971 收盘高点）；"
            "peak 周内证据只有指数日行情与沪深300 基准对照，没有一条点名已登记标的 "
            "GIANTNET / PERFECTWORLD / SANQI 的股价高点。"
        ),
    },
    {
        "campaign_id": "C-2019-SEMI-LOCALIZATION",
        "peak_referent": "SECTOR_INDEX_HIGH",
        "basis_fields": ["campaigns.research_notes", "evidences.description"],
        "excerpts": [
            ("campaigns.research_notes",
             "★ peak = 2020-07-14（申万半导体 5869.83，E011 同期行情数据）"),
            ("evidences.description",
             "申万半导体板块指数 2020-07-14 创 5869.83 的年内最高"),
        ],
        "conclusion": (
            "research_notes 把 peak 锚在申万半导体板块指数 5869.83；peak 周内唯一证据亦为"
            "板块指数年内最高，未点名任何已登记标的的股价高点。"
        ),
    },
    {
        "campaign_id": "C-2020-MIL-EQUIP-ORDER",
        "peak_referent": "SECTOR_INDEX_HIGH",
        "basis_fields": ["campaigns.research_notes", "evidences.description"],
        "excerpts": [
            ("campaigns.research_notes",
             "`peak` 取 **2021-12-01**（中证军工指数 14748 点，EXACT_DATE）"),
            ("evidences.description",
             "中证军工指数在2021年12月1日达到14748点，为该轮区间高点"),
        ],
        "conclusion": (
            "research_notes 明确 peak 取中证军工指数 14748 点；peak 周内证据只给指数区间高点，"
            "未点名已登记标的（含被行情的 CSIMIL 指数型标的）的股价高点。"
        ),
    },
    {
        "campaign_id": "C-2020-RES-NONFERROUS",
        "peak_referent": "SECTOR_INDEX_HIGH",
        "basis_fields": ["campaigns.research_notes", "evidences.description"],
        "excerpts": [
            ("campaigns.research_notes",
             "★ **peak = 2021-09-13**（中证有色金属指数 000819.SH 区间最高 8603.88 点，E007）"),
            ("evidences.description",
             "区间最高点 8603.88 点（2021-09-13）"),
        ],
        "conclusion": (
            "research_notes 明写采用 A 股板块指数口径（中证有色金属 000819.SH 区间最高）；"
            "商品口径峰值另作 alternative 保留，peak 周内无个股价格高点记录。"
        ),
    },
    {
        "campaign_id": "C-2023-AI-COMPUTE-SEMI",
        "peak_referent": "SECTOR_INDEX_HIGH",
        "basis_fields": ["campaigns.research_notes", "evidences.description"],
        "excerpts": [
            ("campaigns.research_notes",
             "★ peak = 2023-04-10（申万半导体 5154.69，E032 同期行情数据）"),
            ("evidences.description",
             "申万半导体板块指数 2023-04-10 达 5154.69，为 2023 年内最高"),
        ],
        "conclusion": (
            "peak 由申万半导体板块指数年内最高定义，证据未点名 CAMBRICON / GIGADEVICE / NAURA "
            "的股价高点。"
        ),
    },
    {
        "campaign_id": "C-2023-PHARMA-GLP1",
        "peak_referent": "SECTOR_INDEX_HIGH",
        "basis_fields": ["events.name", "evidences.description"],
        "excerpts": [
            ("events.name", "减肥药概念达顶点（Wind 指数 21 个交易日 +26.43%）"),
            ("evidences.description",
             "Wind 减肥药指数 2023-09-08 至 10-16 共 21 个交易日上涨 26.43%，"
             "25 只成分股中 23 只上涨。"),
            ("evidences.description",
             "2023-09-01 以来常山药业总市值由 41.7 亿元升至 155.5 亿元，涨幅 272.87%"),
        ],
        "conclusion": (
            "peak 由 Wind 减肥药指数顶点定义。周内另有常山药业市值涨幅与 23/25 成分股上涨，"
            "但那是区间市值变化，不是任一已登记标的在 peak 日的股价高点 —— 按平局规则仍不构成 "
            "SECURITY_HIGH。"
        ),
    },
    {
        "campaign_id": "C-2024-SEMI-MEMORY",
        "peak_referent": "SECTOR_INDEX_HIGH",
        "basis_fields": ["campaigns.research_notes", "evidences.description"],
        "excerpts": [
            ("campaigns.research_notes",
             "2025-10 申万半导体 7964.33，**超过 2021-07 的 7642.58 创指数新高（E037）**"),
            ("evidences.description",
             "申万半导体板块指数 2025-10 月内最高 7964.33"),
        ],
        "conclusion": (
            "peak 由申万半导体板块指数创指数新高定义；证据未点名已登记标的的股价高点。"
        ),
    },
    {
        "campaign_id": "C-2019-RES-DYE-SHOCK",
        "peak_referent": "POLICY_EVENT",
        "basis_fields": ["campaigns.research_notes", "events.name"],
        "excerpts": [
            ("campaigns.research_notes",
             "★ peak = 2019-04-04（园区彻底关闭决定，政策冲击高点）"),
            ("events.name", "江苏盐城市委常委会决定彻底关闭响水化工园区"),
        ],
        "conclusion": (
            "research_notes 把 peak 定为关闭响水化工园区的政策决定日；周内证据另提染料中间体"
            "价格上涨，也不是已登记标的的股价高点。"
        ),
    },
    {
        "campaign_id": "C-2022-RE-POLICY-THREE",
        "peak_referent": "POLICY_EVENT",
        "basis_fields": ["campaigns.research_notes", "evidences.description"],
        "excerpts": [
            ("campaigns.research_notes",
             "★ peak = 2022-11-29（「第三支箭」次日近 40 股涨停，E008）"),
            ("evidences.description",
             "2022-11-29（“第三支箭”次日），A 股房地产板块暴涨，万科A 等近 40 只个股涨停。"),
        ],
        "conclusion": (
            "peak 是「第三支箭」政策发布次日的板块暴涨日。证据虽点名万科A，但记的是涨停，"
            "不是股价高点；按平局规则（要求点名已登记标的的股价高点）仍为政策事件。"
        ),
    },
    {
        "campaign_id": "C-2020-HIEQ-AUTOMATION",
        "peak_referent": "INDUSTRY_INDICATOR",
        "basis_fields": ["events.name"],
        "excerpts": [
            ("events.name", "通用自动化行业景气于 2021 年 Q3 见顶（埃斯顿年报自述）"),
        ],
        "conclusion": (
            "peak 是通用自动化行业景气见顶（埃斯顿年报自述的行业判断），不是埃斯顿股价高点；"
            "埃斯顿只是最近的可比标的。"
        ),
    },
    {
        "campaign_id": "C-2021-RES-CHEM-DUALCTRL",
        "peak_referent": "PRICE_HIGH",
        "basis_fields": ["campaigns.research_notes", "evidences.description"],
        "excerpts": [
            ("campaigns.research_notes",
             "★ peak = 2021-10-31（多地化工企业停车减产、纯碱/黄磷等价格飙升，E036）"),
            ("evidences.description",
             "纯碱、黄磷、环氧丙烷、环氧树脂等多个化工原料价格一度飙升"),
        ],
        "conclusion": (
            "peak 是能耗双控下多种化工原料价格飙升的时点（商品/行业产品价格），"
            "不是已登记标的的股价高点。"
        ),
    },
    {
        "campaign_id": "C-2023-FIN-SOE-VALUATION",
        "peak_referent": "SECTOR_MOVE",
        "basis_fields": ["campaigns.research_notes", "evidences.description"],
        "excerpts": [
            ("campaigns.research_notes",
             "★ peak = 2023-05-11（同期研报仍描述保险「明显…」的最后一日，E051/E052 窗口右沿）"),
            ("evidences.description", "2023 年 4 月以来保险明显领涨"),
        ],
        "conclusion": (
            "peak 是研报仍描述保险板块领涨的窗口右沿（板块级异动），记录未点名任何已登记标的"
            "的股价高点。"
        ),
    },
    {
        "campaign_id": "C-2024-FIN-BROKER-POLICY",
        "peak_referent": "SECTOR_MOVE",
        "basis_fields": ["events.name", "evidences.description"],
        "excerpts": [
            ("events.name", "A 股复市大幅高开后回落，同日成交额 3.5 万亿元创历史新高"),
            ("evidences.description",
             "2024-09-13 至 2024-10-08，沪深300 由 3159.25 升至 4256.10（+34.7%）；"
             "中信证券 +62.1%"),
        ],
        "conclusion": (
            "peak 是复市当日全市场高开后回落、成交额创历史新高的板块级异动日。周内虽列出"
            "中信证券等区间涨幅，但那是 9-13 起的区间收益，且当日高开后回落，不是股价高点记录。"
        ),
    },
    {
        "campaign_id": "C-2024-ROBOTAXI",
        "peak_referent": "SECTOR_MOVE",
        "basis_fields": ["evidences.description"],
        "excerpts": [
            ("evidences.description",
             "7月下旬高峰：大众交通16日涨233%、锦江15天9板、金龙12天7板"),
            ("evidences.description", "约3周脉冲、快涨快退"),
        ],
        "conclusion": (
            "peak 由龙头梯队的连续涨幅与连板数定义（板块级脉冲高峰），未归结到任何单一标的"
            "的股价高点。"
        ),
    },
    {
        "campaign_id": "C-2024-V2X",
        "peak_referent": "SECTOR_MOVE",
        "basis_fields": ["campaigns.description", "evidences.description"],
        "excerpts": [
            ("campaigns.description", "6/18高峰10余股涨停，核心股华铭/金溢/索菱/万集"),
            ("evidences.description",
             "6/18车路云全线爆发，华铭/金溢/索菱/长江通信等10余股涨停、多股2连板——行情高峰。"),
        ],
        "conclusion": (
            "peak 是车路云概念全线爆发、多股涨停的板块级异动日。点名了已登记标的，但记的是"
            "涨停与连板，不是股价高点。"
        ),
    },
]


def load_campaign_texts(cur, cid):
    row = cur.execute(
        "SELECT campaign_id, peak_date, research_notes, end_date_basis, description "
        "FROM campaigns WHERE campaign_id=?", (cid,)).fetchone()
    assert row is not None, cid
    te = cur.execute(
        "SELECT e.description FROM campaign_evidences ce "
        "JOIN evidences e ON e.evidence_id = ce.evidence_id WHERE ce.campaign_id=?",
        (cid,)).fetchall()
    tv = cur.execute(
        "SELECT ev.name FROM campaign_events ce "
        "JOIN events ev ON ev.event_id = ce.event_id WHERE ce.campaign_id=?",
        (cid,)).fetchall()
    return row, [r[0] or "" for r in te], [(r[0] or "") for r in tv]


def verify_excerpts(cur, item):
    row, evs, evnames = load_campaign_texts(cur, item["campaign_id"])
    texts = {
        "campaigns.research_notes": row[2] or "",
        "campaigns.end_date_basis": row[3] or "",
        "campaigns.description": row[4] or "",
    }
    out = []
    for field, excerpt in item["excerpts"]:
        if field == "evidences.description":
            ok = any(excerpt in t for t in evs)
        elif field == "events.name":
            ok = any(excerpt in t for t in evnames)
        else:
            ok = excerpt in texts[field]
        assert ok, "摘录不是原文字串：%s · %s · %r" % (item["campaign_id"], field, excerpt)
        out.append({"source_field": field, "excerpt": excerpt})
    return row, out


def main():
    doc = json.load(io.open(SRC, encoding="utf-8"))
    assert doc["artifact_version"] == "0.3", doc["artifact_version"]
    rows = doc["by_campaign"]

    conn = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    cur = conn.cursor()

    review = []
    for item in REVIEW:
        cid = item["campaign_id"]
        row = rows.get(cid)
        assert row is not None, cid
        assert row["peak_referent"] == item["peak_referent"], (cid, row["peak_referent"])
        db_row, excerpts = verify_excerpts(cur, item)
        assert str(db_row[1]) == row["recorded"]["peak"], (cid, db_row[1], row["recorded"]["peak"])
        review.append({
            "campaign_id": cid,
            "recorded_peak": row["recorded"]["peak"],
            "peak_referent": item["peak_referent"],
            "peak_referent_label": row["peak_referent_label"],
            "referent_value_changed": False,
            "basis_fields": item["basis_fields"],
            "excerpts": excerpts,
            "securities_coincide": row.get("securities_coincide") or [],
            "nearest_security": row.get("nearest_security"),
            "conclusion": item["conclusion"],
            "verdict": "参照物不是股价，维持原取值；K 线不是合适的检验工具",
        })
    conn.close()

    # ---- 唯一一处字段修订：MEDIA 的依据说明 ----
    media = rows[MEDIA]
    assert media["referent_basis_note"] == MEDIA_NOTE_OLD, media["referent_basis_note"]
    media["referent_basis_note"] = MEDIA_NOTE_NEW
    media["delta_from_v0_3"] = {
        "peak_referent": {
            "from": "SECTOR_INDEX_HIGH",
            "to": "SECTOR_INDEX_HIGH",
            "changed": False,
        },
        "referent_basis_note": {"from": MEDIA_NOTE_OLD, "to": MEDIA_NOTE_NEW},
        "basis_fields": ["campaigns.research_notes", "evidences.description"],
        "excerpts": [
            {"source_field": "campaigns.research_notes",
             "excerpt": "参照物 = 板块指数（中证传媒指数 399971 收盘高点 2019-03-12）"},
            {"source_field": "evidences.description",
             "excerpt": "中证传媒指数（399971）2019 年内最低收盘 1072.63（2019-01-31）、"
                       "最高收盘 1569.91（2019-03-12）"},
        ],
        "why_not_unconfirmed": (
            "参照物是板块指数，不是股价 —— K 线不是合适的检验工具，故对应状态应为 "
            "NOT_APPLICABLE，而不是 UNCONFIRMED（后者只用于「参照物是股价或未界定」）。"
        ),
    }

    delta = {
        "review_scope": [item["campaign_id"] for item in REVIEW],
        "changed_campaigns": [MEDIA],
        "referent_value_changed": [],
        "delta": {
            "referent_basis_note": {
                "campaign_id": MEDIA,
                "from": MEDIA_NOTE_OLD,
                "to": MEDIA_NOTE_NEW,
            }
        },
        "review": review,
        "reason": (
            "v0_3 只修了 C-2017-COMM-5G-SPECTRUM 一处；按 v0_3 数据，参照物已不是股价、"
            "却仍被 K 线记 CONFIRMED 的同类对象还有 15 个。本版逐个回到 campaign 的 "
            "research_notes / end_date_basis / peak±7 日证据复核：15 个参照物取值全部成立，"
            "无一处需要改值；另修正 MEDIA 的依据说明（原为派生器默认文案「未在本表中声明」，"
            "与审查裁定的覆盖层矛盾）。"
        ),
        "why_not_unconfirmed": (
            "UNCONFIRMED 只用于「参照物是股价或未界定、而股价不支持」。这 15 个参照物分别是"
            "板块指数 / 政策事件 / 行业指标 / 商品价格 / 板块级异动，K 线不是合适的检验工具，"
            "故对应 NOT_APPLICABLE（AGENTS.md §5.1）。"
        ),
        "scope": (
            "只改 MEDIA 的依据说明；其余 61 个对象的取值与 v0_3 逐字节一致。"
            "v0_3 及更早版本保留未删。"
        ),
    }

    ordered = {}
    for key in (
        "artifact",
        "artifact_version",
        "generated_by",
        "supersedes",
        "source_alignment",
        "position",
        "why",
        "v0_1_to_v0_2",
        "v0_2_to_v0_3",
    ):
        ordered[key] = doc[key]
    ordered["v0_3_to_v0_4"] = delta
    for key in ("rules", "enum", "summary", "by_campaign"):
        ordered[key] = doc[key]

    ordered["artifact_version"] = "0.4"
    ordered["generated_by"] = "research/scripts/build_peak_referent_v0_4.py"
    ordered["supersedes"] = "research/research/reports/peak_referent_v0_3.json"

    with io.open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(ordered, ensure_ascii=False, indent=1) + "\n")

    print("written", OUT)
    print("reviewed:", len(review), "· changed:", [MEDIA], "· referent values changed: 0")
    print("summary:", json.dumps(ordered["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
