#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build_peak_referent_v0_5.py —— 为 2026-12-13 升级的 6 个 Campaign 补 peak 参照物。

v0_4 覆盖 62 个 Campaign。本版本在 v0_4 **逐字节语义不变**的基础上，新增 6 个对象：

  C-2017-RES-ALUMINUM   SECURITY_HIGH      （云铝股份 2017-09-20 与板块同日区间最高）
  C-2025-RES-COPPER     SECTOR_INDEX_HIGH  （铜板块 2026-01-29 区间最高）
  C-2025-MIL-PARADE-80  SECTOR_INDEX_HIGH  （地面兵装代理指数 2025-08-13）
  C-2017-PHARMA-REVIEW  SECURITY_HIGH      （恒瑞医药 2018-05-29 与记录 2018-05-28 相差 1 日）
  C-2025-PHARMA-BDOUT   SECTOR_INDEX_HIGH  （化学制药板块 2025-08-25）
  C-2024-HIEQ-HUMANOID-MASS SECTOR_INDEX_HIGH（自动化设备代理指数 2026-06-18）

★ 不修改旧对象的 referent；不产生 score / ranking / probability。
用法：--check（与既有产物比对）| 无参数（写盘）
"""

from __future__ import annotations

import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REP = os.path.join(ROOT, "research", "research", "reports")
BASE = os.path.join(REP, "peak_referent_v0_4.json")
ALIGN = os.path.join(REP, "kline_alignment_v0_3.json")
OUT = os.path.join(REP, "peak_referent_v0_5.json")

NEW = {
    "C-2017-RES-ALUMINUM": dict(
        referent="SECURITY_HIGH",
        note="记录 peak 2017-09-20：云铝股份（000807）同日收于区间最高；工业金属板块 BK881168 亦同日区间最高。"
             "中国铝业 601600 数据止于 2017-09-11（停牌前），不参与同日判定。",
        evidence=("E-RES-44", "2017-09-20", "行情数据（本地板块扫描库）",
                  "A 股口径峰值 2017-09-20：工业金属板块 BK881168 收于区间最高；云铝股份 000807 同日区间最高"
                  "（2017-04-12→2017-09-20 +110.0%）；中国铝业 601600 数据止于 2017-09-11（其后停牌）。"),
        coincide=["YUNAL"],
    ),
    "C-2025-RES-COPPER": dict(
        referent="SECTOR_INDEX_HIGH",
        note="记录 peak 2026-01-29：铜板块 BK884054 区间最高。代表标的紫金矿业原始价 high 峰为 2025-12-31"
             "（NEAR，差 29 日），不同日；故以板块指数为参照物。",
        evidence=("E-RES-48", "2026-01-29", "行情数据（本地板块扫描库）",
                  "A 股峰值 2026-01-29：铜板块 BK884054 区间最高，2025-06-03→2026-01-29 +150.4%。"
                  "2026-01-29→2026-11-25 回撤 -49.96% 属事后观察（subsequent）。"),
        coincide=[],
    ),
    "C-2025-MIL-PARADE-80": dict(
        referent="SECTOR_INDEX_HIGH",
        note="记录 peak 2025-08-13：代理指数地面兵装 BK884182 区间最高；本地无军工个股行情，无法做标的层同日核验。",
        evidence=("E-MIL-46", "2025-08-13", "行情数据（本地板块扫描库）",
                  "代理指数地面兵装 BK884182 于 2025-08-13 收于区间最高；2025-06-24→2025-08-13 +69.5%（收盘口径）。"),
        coincide=[],
    ),
    "C-2017-PHARMA-REVIEW": dict(
        referent="SECURITY_HIGH",
        note="记录 peak 2018-05-28：恒瑞医药原始价 high 峰 2018-05-29（SAME，差 1 日）；医疗服务板块同日区间最高。",
        evidence=("E-MED-17", "2018-05-28", "行情数据（本地板块扫描库）",
                  "A 股峰值 2018-05-28：医疗服务板块 BK881175 区间最高（2017-10-09→2018-05-28 +37.1%）；"
                  "恒瑞医药 600276 同日区间最高（+63.5%）。"),
        coincide=["HENGRUI"],
    ),
    "C-2025-PHARMA-BDOUT": dict(
        referent="SECTOR_INDEX_HIGH",
        note="记录 peak 2025-08-25：化学制药板块 BK881140 区间最高；本地恒瑞医药日线止于 2022-12，无法做标的层核验。",
        evidence=("E-MED-22", "2025-08-25", "行情数据（本地板块扫描库）",
                  "A 股峰值 2025-08-25：化学制药板块 BK881140 区间最高（2025-01-02→2025-08-25 +58.1%）；"
                  "恒瑞医药同日 +47.4%（其自身峰值 2025-09-05，+61.2%）。"),
        coincide=[],
    ),
    "C-2024-HIEQ-HUMANOID-MASS": dict(
        referent="SECTOR_INDEX_HIGH",
        note="记录 peak 2026-06-18：代理指数自动化设备 BK881171 区间最高；代表标的峰值分歧"
             "（埃斯顿 2025-02-27 / 汇川技术无数据 / 绿的谐波 2026-07-03），故以板块指数为参照物。",
        evidence=("E-HIEQ-46", "2026-06-18", "行情数据（本地板块扫描库）",
                  "代理指数自动化设备 BK881171 于 2026-06-18 收于区间最高；2024-09-02→2026-06-18 +198.6%"
                  "（收盘口径）。该指数含大量非人形机器人自动化标的。"),
        coincide=[],
    ),
}


def main(argv):
    base = json.load(io.open(BASE, encoding="utf-8"))
    align = json.load(io.open(ALIGN, encoding="utf-8"))["by_campaign"]
    out = dict(base)
    out["artifact_version"] = "0.5"
    out["generated_by"] = "research/scripts/build_peak_referent_v0_5.py"
    out["supersedes"] = "peak_referent_v0_4.json"
    out["source_alignment"] = "kline_alignment_v0_3.json"
    out["v0_4_to_v0_5"] = {
        "why": "2026-12-13 六个 RC 升级为 Campaign，需为其 peak 补参照物；旧 62 个对象的 referent 不变。",
        "new_objects": list(NEW),
        "boundary": "参照物属研究判断，全部 PROVISIONAL；不含 score / ranking / probability。",
    }
    by = out["by_campaign"]
    for cid, spec in NEW.items():
        a = align.get(cid) or {}
        per = a.get("per_security") or []
        ok = [x for x in per if x.get("status") == "OK"]
        nearest = None
        rec_peak = (a.get("recorded") or {}).get("peak")
        if rec_peak and ok:
            from datetime import date
            best = min(ok, key=lambda x: abs((date.fromisoformat(x["peak_date"]) - date.fromisoformat(rec_peak)).days))
            nearest = {"security_id": best["security_id"], "peak_date": best["peak_date"],
                       "delta_days": abs((date.fromisoformat(best["peak_date"]) - date.fromisoformat(rec_peak)).days)}
        eid, edate, etype, excerpt = spec["evidence"]
        by[cid] = {
            "campaign_id": cid,
            "recorded": (a.get("recorded") or {}),
            "peak_referent": spec["referent"],
            "peak_referent_label": out["enum"][spec["referent"]],
            "referent_basis_note": spec["note"],
            "referent_evidence": [{"kind": "evidence", "evidence_id": eid, "date": edate,
                                   "type": etype, "excerpt": excerpt,
                                   "source_field": "evidences.description"}],
            "referent_assigned_by": "Research Agent role（AI 离线判定，2026-12-13）",
            "referent_review_status": "PROVISIONAL",
            "securities_coincide": spec["coincide"],
            "nearest_security": nearest,
            "coverage": {"securities": len(per), "with_data": len(ok)},
        }
    summary = {}
    for v in by.values():
        summary[v["peak_referent"]] = summary.get(v["peak_referent"], 0) + 1
    out["summary"] = dict(sorted(summary.items()))
    body = json.dumps(out, ensure_ascii=False, indent=1) + "\n"
    if "--check" in argv:
        if os.path.exists(OUT) and io.open(OUT, encoding="utf-8").read() == body:
            print("PASS —— 与既有产物逐字节一致")
            return 0
        print("FAIL —— 与既有产物不一致（或产物不存在）")
        return 1
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(body)
    print("written", OUT, "| campaigns", len(by), "| summary", out["summary"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
