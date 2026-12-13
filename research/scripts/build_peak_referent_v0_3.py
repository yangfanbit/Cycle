#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build_peak_referent_v0_3.py —— 修正 2017 5G 对象的参照物矛盾（单点修复）。

## 矛盾

`C-2017-COMM-5G-SPECTRUM`（2017-08-31 → 2018-02-09，peak 2017-11-21）的
`campaigns.research_notes` 明确写：

    参照物 = 板块指数（非股价）→ 按 AGENTS.md §5.1 不得因「指数创高」记 CONFIRMED

`end_date_basis` 亦以 `931079` 收盘 1133.22 复算该段峰值；该 campaign 的全部
peak 证据都是指数日行情，没有一条把峰值归因到已登记标的的股价高点。

但 `peak_referent_v0_2.json` 对该对象记 `UNSPECIFIED` —— 因为 v0_2 的判定表 `R`
没有登记该对象，默认落到「未在本表中声明」。这是**漏登记**，不是「参照物未界定」。

## v0_3 改什么

只改这一处：`UNSPECIFIED → SECTOR_INDEX_HIGH`，并把判断说明写进
`referent_basis_note`（不使用「」引号）。其余 61 个对象的取值与 v0_2 逐字节一致；
v0_2 不覆盖、不删除。

## 用法

    python research/scripts/build_peak_referent_v0_3.py
"""

from __future__ import annotations

import io
import json
import os

REP = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "reports"
)
SRC = os.path.join(REP, "peak_referent_v0_2.json")
OUT = os.path.join(REP, "peak_referent_v0_3.json")
CID = "C-2017-COMM-5G-SPECTRUM"

DELTA = {
    "changed_campaigns": [CID],
    "delta": {
        "peak_referent": {"from": "UNSPECIFIED", "to": "SECTOR_INDEX_HIGH"},
        "peak_referent_label": {"from": "未界定", "to": "板块 / 行业指数高点"},
    },
    "reason": (
        "v0_2 的判定表未登记该对象，默认落到 UNSPECIFIED；但 campaign 的 research_notes "
        "明确参照物为板块指数（非股价），end_date_basis 以 931079 收盘 1133.22 复算峰值，"
        "peak 证据全部为指数日行情。按 AGENTS.md §5.1，参照物非股价时不得用股价 K 线判 CONFIRMED。"
    ),
    "scope": "只改此一处；其余 61 个对象与 v0_2 逐字节一致。v0_2 保留未删。",
}


def main():
    doc = json.load(io.open(SRC, encoding="utf-8"))
    row = doc["by_campaign"][CID]
    assert row["peak_referent"] == "UNSPECIFIED", row["peak_referent"]

    row["peak_referent"] = "SECTOR_INDEX_HIGH"
    row["peak_referent_label"] = "板块 / 行业指数高点"
    row["referent_basis_note"] = (
        "campaign research_notes 明确参照物为板块指数（非股价），并写明不得因指数创高记 "
        "CONFIRMED；end_date_basis 以 931079 收盘 1133.22 复算该段峰值。"
    )
    row["referent_overridden"] = {
        "from": "UNSPECIFIED",
        "to": "SECTOR_INDEX_HIGH",
        "basis": (
            "campaign research_notes + end_date_basis + peak 证据（均为 931079 指数日行情）"
            "一致指向板块指数，而不是已登记标的的股价。"
        ),
        "review_ref": "research/database/cycle_research.db · campaigns.research_notes（%s）" % CID,
        "overridden_by": "ThreeC Agent（矛盾修复）· 2026-12-13",
        "source": "research/research/reports/peak_referent_v0_2.json → peak_referent_v0_3.json",
    }

    doc["summary"]["UNSPECIFIED"] -= 1
    doc["summary"]["SECTOR_INDEX_HIGH"] += 1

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
    ):
        ordered[key] = doc[key]
    ordered["v0_2_to_v0_3"] = DELTA
    for key in ("rules", "enum", "summary", "by_campaign"):
        ordered[key] = doc[key]

    ordered["artifact_version"] = "0.3"
    ordered["generated_by"] = "research/scripts/build_peak_referent_v0_3.py"
    ordered["supersedes"] = "research/research/reports/peak_referent_v0_2.json"

    with io.open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(ordered, ensure_ascii=False, indent=1) + "\n")

    print("written", OUT)
    print("summary:", json.dumps(ordered["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
