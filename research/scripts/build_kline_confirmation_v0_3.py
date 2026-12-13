#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build_kline_confirmation_v0_3.py —— 修正 2017 5G 对象的 K 线证实状态。

## 矛盾

`C-2017-COMM-5G-SPECTRUM` 的 peak 参照物是**板块指数**（见
`peak_referent_v0_3.json`：`SECTOR_INDEX_HIGH`），但 v0_2 仍按「已登记标的
中兴通讯 2017-11-22 的价格高点与 peak 2017-11-21 相差 1 日」记为 `CONFIRMED`。

按 `AGENTS.md` §5.1：参照物非股价时，K 线不是合适的检验工具 → `NOT_APPLICABLE`，
既不是 `CONFIRMED`（会把指数峰值误读成个股价格证实），也不是 `UNCONFIRMED`
（后者表示参照物是股价/未界定而股价不支持）。

## v0_3 改什么

只改这一处：`CONFIRMED → NOT_APPLICABLE`，同时把参照物更新为
`SECTOR_INDEX_HIGH`，并附上 peak ±7 日内的原文依据。其余 61 个对象与 v0_2
逐字节一致；v0_2 不覆盖、不删除。

★ 本版是**单点显式裁定**，不改 v0_2 的判定规则本身 —— 其余对象仍按 v0_2
规则取值（`CONFIRMED` = 有已登记标的同周创价格高点，无论参照物是什么）。

## 用法

    python research/scripts/build_kline_confirmation_v0_3.py
"""

from __future__ import annotations

import io
import json
import os

REP = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "reports"
)
SRC = os.path.join(REP, "kline_confirmation_v0_2.json")
REFERENT = os.path.join(REP, "peak_referent_v0_3.json")
OUT = os.path.join(REP, "kline_confirmation_v0_3.json")
CID = "C-2017-COMM-5G-SPECTRUM"

DELTA = {
    "changed_campaigns": [CID],
    "delta": {
        "peak_referent": {"from": "UNSPECIFIED", "to": "SECTOR_INDEX_HIGH"},
        "confirmation": {"from": "CONFIRMED", "to": "NOT_APPLICABLE"},
        "summary": {"CONFIRMED": "36 → 35", "NOT_APPLICABLE": "16 → 17"},
    },
    "reason": (
        "该对象 peak 参照物是板块指数（931079），记录明确不得因指数创高记 CONFIRMED；"
        "v0_2 仅因中兴通讯股价高点相差 1 日就记 CONFIRMED，属参照物与检验工具不匹配。"
    ),
    "why_not_unconfirmed": (
        "UNCONFIRMED 表示参照物是股价或未界定、而股价不支持；本对象参照物是板块指数，"
        "K 线不是合适的检验工具，故为 NOT_APPLICABLE（不判为未通过）。"
    ),
    "rule_scope": (
        "单点显式裁定：本版不改 v0_2 的 CONFIRMED 判定规则，其余 61 个对象的取值与 v0_2 "
        "逐字节一致。v0_2 保留未删。"
    ),
}


def main():
    doc = json.load(io.open(SRC, encoding="utf-8"))
    ref = json.load(io.open(REFERENT, encoding="utf-8"))
    row = doc["by_campaign"][CID]
    ref_row = ref["by_campaign"][CID]
    assert row["confirmation"] == "CONFIRMED", row["confirmation"]
    assert ref_row["peak_referent"] == "SECTOR_INDEX_HIGH", ref_row["peak_referent"]

    row["peak_referent"] = "SECTOR_INDEX_HIGH"
    row["peak_referent_label"] = ref_row["peak_referent_label"]
    row["referent_basis"] = ref_row["referent_basis_note"]
    row["confirmation"] = "NOT_APPLICABLE"
    row["evidence_anchors"] = ref_row["referent_evidence"]
    row["confirmation_overridden"] = {
        "from": "CONFIRMED",
        "to": "NOT_APPLICABLE",
        "basis": (
            "peak 参照物为板块指数（931079），AGENTS.md §5.1：参照物非股价时 K 线不是"
            "合适的检验工具，不因指数创高记 CONFIRMED。"
        ),
        "review_ref": "research/research/reports/peak_referent_v0_3.json",
        "overridden_by": "ThreeC Agent（矛盾修复）· 2026-12-13",
        "source": "research/research/reports/kline_confirmation_v0_2.json → kline_confirmation_v0_3.json",
    }

    doc["summary"]["CONFIRMED"] -= 1
    doc["summary"]["NOT_APPLICABLE"] += 1

    ordered = {}
    for key in (
        "artifact",
        "artifact_version",
        "generated_by",
        "source_alignment",
        "source_referent",
        "position",
    ):
        ordered[key] = doc[key]
    ordered["supersedes"] = "research/research/reports/kline_confirmation_v0_2.json"
    ordered["v0_2_to_v0_3"] = DELTA
    for key in ("rules", "summary", "by_campaign"):
        ordered[key] = doc[key]

    ordered["artifact_version"] = "0.3"
    ordered["generated_by"] = "research/scripts/build_kline_confirmation_v0_3.py"
    ordered["source_referent"] = "research/research/reports/peak_referent_v0_3.json"

    with io.open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(ordered, ensure_ascii=False, indent=1) + "\n")

    print("written", OUT)
    print("summary:", json.dumps(ordered["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
