#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build_kline_confirmation_v0_4.py —— 把「参照物不是股价」的 15 个对象改为 NOT_APPLICABLE。

## 修的是什么

v0_2 / v0_3 的判定顺序有洞：

    先看「有没有已登记标的在同周创价格高点」→ 命中即 CONFIRMED
    参照物门禁（SECURITY_LIKE）只在**未同周**时才生效

于是只要某个标的**碰巧**在记录峰值附近创了股价高点，参照物即使写的是板块指数 /
政策事件 / 行业指标 / 商品价格 / 板块级异动，也会被记成 `CONFIRMED` ——
把「指数峰值」「政策日」误读成「个股股价被证实」。

v0_4 把门禁**前置**：参照物不是股价（非 `SECURITY_HIGH` / `UNSPECIFIED`）
→ 一律 `NOT_APPLICABLE`，无论是否有标的高点同周。

`NOT_APPLICABLE` 不是「未通过」；`UNCONFIRMED` 只用于参照物是股价或未界定、
而股价不支持的情形（AGENTS.md §5.1）。

## 改哪些

只改 v0_3 里 `CONFIRMED` 且参照物非股价的 15 个对象；其余 47 个与 v0_3 逐字节一致。
每个改动对象附 `delta_from_v0_3`（原值 / 新值 / 依据字段 / 原文摘录 /
为什么不是 UNCONFIRMED）。参照物复核数据来自
`build_peak_referent_v0_4.py` 的 `REVIEW`，避免两份真相。

## 用法

    python research/scripts/build_kline_confirmation_v0_4.py
"""

from __future__ import annotations

import io
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import build_peak_referent_v0_4 as pr  # noqa: E402

REP = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "reports"
)
SRC = os.path.join(REP, "kline_confirmation_v0_3.json")
REFERENT = os.path.join(REP, "peak_referent_v0_4.json")
OUT = os.path.join(REP, "kline_confirmation_v0_4.json")

SECURITY_STOCK = "SECURITY_HIGH"
SECURITY_LIKE = ("SECURITY_HIGH", "UNSPECIFIED")


def main():
    doc = json.load(io.open(SRC, encoding="utf-8"))
    ref = json.load(io.open(REFERENT, encoding="utf-8"))
    assert doc["artifact_version"] == "0.3", doc["artifact_version"]
    assert ref["artifact_version"] == "0.4", ref["artifact_version"]

    rows = doc["by_campaign"]
    ref_rows = ref["by_campaign"]
    targets = [item["campaign_id"] for item in pr.REVIEW]
    assert len(targets) == 15, len(targets)

    changed = []
    for item in pr.REVIEW:
        cid = item["campaign_id"]
        row = rows[cid]
        rr = ref_rows[cid]
        assert row["confirmation"] == "CONFIRMED", (cid, row["confirmation"])
        assert rr["peak_referent"] not in SECURITY_LIKE, (cid, rr["peak_referent"])
        assert rr["peak_referent"] == row["peak_referent"], (cid, rr["peak_referent"])

        nearest = row.get("nearest") or {}
        row["confirmation"] = "NOT_APPLICABLE"
        row["referent_basis"] = rr["referent_basis_note"]
        row["evidence_anchors"] = rr["referent_evidence"]
        row["delta_from_v0_3"] = {
            "confirmation": {"from": "CONFIRMED", "to": "NOT_APPLICABLE"},
            "peak_referent": {
                "value": rr["peak_referent"],
                "label": rr["peak_referent_label"],
                "changed": False,
            },
            "basis_fields": item["basis_fields"],
            "excerpts": [
                {"source_field": f, "excerpt": t} for f, t in item["excerpts"]
            ],
            "stock_coincidence": nearest or None,
            "why_v0_3_was_confirmed": (
                "v0_2 / v0_3 先看「是否有已登记标的同周创价格高点」，命中即 CONFIRMED，"
                "参照物门禁只在未同周时生效 → 该对象仅因 %s 的价格高点 %s 与记录峰值相差 "
                "%s 日（±7 日内）被记 CONFIRMED。"
                % (nearest.get("security_id"), nearest.get("peak_date"),
                   nearest.get("delta_days"))
            ),
            "why_not_unconfirmed": (
                "参照物是%s，不是股价 —— 按 AGENTS.md §5.1，K 线不是合适的检验工具，"
                "故为 NOT_APPLICABLE；UNCONFIRMED 仅用于参照物是股价或未界定、而股价不支持"
                "的情形。"
                % rr["peak_referent_label"]
            ),
        }
        changed.append(cid)

    # ---- 汇总：从行重算，不手工加减 ----
    summary = {k: 0 for k in ("CONFIRMED", "UNCONFIRMED", "NOT_APPLICABLE",
                             "NO_PEAK_RECORDED", "NO_DATA")}
    for row in rows.values():
        summary[row["confirmation"]] += 1
    before = doc["summary"]
    doc["summary"] = summary

    rules = doc["rules"]
    rules["states"]["CONFIRMED"] = (
        "有已登记标的在同周（±7 日）创出价格高点，**且参照物是股价或未界定**"
    )
    rules["states"]["NOT_APPLICABLE"] = (
        "**参照物不是股价**（无论是否有标的同周创高）→ K 线不是合适的检验工具"
    )
    rules["referent_gate"] = (
        "★ v0_4 起门禁**前置**：参照物 ∈ %s 时股价检验才适用；其余参照物一律 "
        "NOT_APPLICABLE（即使已登记标的恰好同周创高）。未同周时 SECURITY_HIGH / "
        "UNSPECIFIED → UNCONFIRMED。" % (SECURITY_LIKE,)
    )
    rules["gate_order"] = "先判参照物是否适用，再判是否同周 —— v0_2 / v0_3 的顺序相反，是本次 15 处误判的根因。"

    delta = {
        "changed_campaigns": changed,
        "delta": {
            "confirmation": {"CONFIRMED → NOT_APPLICABLE": len(changed)},
            "summary": {
                "CONFIRMED": "%d → %d" % (before["CONFIRMED"], summary["CONFIRMED"]),
                "UNCONFIRMED": "%d → %d" % (before["UNCONFIRMED"], summary["UNCONFIRMED"]),
                "NOT_APPLICABLE": "%d → %d" % (before["NOT_APPLICABLE"], summary["NOT_APPLICABLE"]),
                "NO_PEAK_RECORDED": "%d → %d" % (before["NO_PEAK_RECORDED"],
                                                 summary["NO_PEAK_RECORDED"]),
                "NO_DATA": "%d → %d" % (before["NO_DATA"], summary["NO_DATA"]),
            },
        },
        "rule_change": (
            "v0_2 / v0_3 先找「同周是否有已登记标的创价格高点」，命中即 CONFIRMED，"
            "参照物只在未同周时才影响状态。这使参照物为板块指数 / 政策事件 / 行业指标 / "
            "商品价格 / 板块级异动的对象，只要碰巧有标的高点同周就被记成 CONFIRMED。"
            "v0_4 把参照物门禁前置：参照物不是股价 → 一律 NOT_APPLICABLE。"
        ),
        "why_not_unconfirmed": (
            "UNCONFIRMED 表示「参照物是股价或未界定，而股价不支持」。这 15 个对象的参照物"
            "明确不是股价，K 线不是合适的检验工具，不能判为「未通过」。"
        ),
        "scope": (
            "只改这 15 个对象；其余 47 个对象与 v0_3 逐字节一致。v0_2 / v0_3 保留未删。"
        ),
        "unspecified_check": (
            "复核 v0_3 的 35 个 CONFIRMED：20 个参照物为 SECURITY_HIGH，15 个为非股价参照物，"
            "0 个为 UNSPECIFIED —— 不存在「参照物未界定却记 CONFIRMED」的第三类问题。"
        ),
    }

    ordered = {}
    for key in (
        "artifact",
        "artifact_version",
        "generated_by",
        "source_alignment",
        "source_referent",
        "position",
        "supersedes",
    ):
        ordered[key] = doc[key]
    ordered["v0_3_to_v0_4"] = delta
    for key in ("rules", "summary", "by_campaign"):
        ordered[key] = doc[key]

    ordered["artifact_version"] = "0.4"
    ordered["generated_by"] = "research/scripts/build_kline_confirmation_v0_4.py"
    ordered["source_referent"] = "research/research/reports/peak_referent_v0_4.json"
    ordered["supersedes"] = "research/research/reports/kline_confirmation_v0_3.json"

    with io.open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(ordered, ensure_ascii=False, indent=1) + "\n")

    print("written", OUT)
    print("summary:", json.dumps(summary, ensure_ascii=False))
    print("changed:", len(changed))
    # 不变量：CONFIRMED 必须全部是 SECURITY_HIGH
    bad = [c for c, r in rows.items()
           if r["confirmation"] == "CONFIRMED" and r["peak_referent"] != SECURITY_STOCK]
    print("自检 CONFIRMED 但参照物不是股价：", bad if bad else "（无 ✓）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
