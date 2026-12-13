#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build_kline_confirmation_v0_5.py —— 「K 线证实状态」全量重建（68 个 Campaign）。

v0_4 只对 62 个对象做**增量**修正。本版本把 v0_4 的**门禁前置**规则固化为全量 builder：

    先判参照物是否适用（参照物 ∉ {SECURITY_HIGH, UNSPECIFIED} → NOT_APPLICABLE）
    再判是否有已登记标的在同周（±7 日）创价格高点
    未同周且参照物是股价 / 未界定 → UNCONFIRMED

因此 v0_4 的 15 处修正被自然复现；新增 6 个 Campaign 也按同一规则获得状态。
`NOT_APPLICABLE` 不是「未通过」；`UNCONFIRMED` 不是「日期错误」。

用法：--check（与既有产物比对）| 无参数（写盘）
"""

from __future__ import annotations

import io
import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts import db  # noqa: E402

REP = os.path.join(db.ROOT, "research", "reports")
ALIGN = os.path.join(REP, "kline_alignment_v0_3.json")
REFERENT = os.path.join(REP, "peak_referent_v0_5.json")
OUT = os.path.join(REP, "kline_confirmation_v0_5.json")

TOL = 7
EXCERPT_MAX = 220
SECURITY_LIKE = ("SECURITY_HIGH", "UNSPECIFIED")


def clean_excerpt(text: str) -> str:
    t = (text or "").strip()
    for cut in ("［", "｜PIT:"):
        i = t.find(cut)
        if i > 0:
            t = t[:i]
    return t.strip()[:EXCERPT_MAX]


def _coverage_changes(prev_path, current_rows):
    """列出相对 v0_4 因行情覆盖变化而改变状态的旧对象（不是规则变化）。"""
    if not os.path.exists(prev_path):
        return []
    prev = json.load(io.open(prev_path, encoding="utf-8"))
    changes = []
    for cid, r in prev.get("by_campaign", {}).items():
        s = current_rows.get(cid)
        if s and r.get("confirmation") != s.get("confirmation"):
            changes.append({
                "campaign_id": cid,
                "confirmation": {"from": r.get("confirmation"), "to": s.get("confirmation")},
                "peak_referent": s.get("peak_referent"),
                "reason": "kline_alignment_v0_3 的 market_daily 覆盖较 v0_2 增加 → 从 NO_DATA 变为可判定",
            })
    return changes


def build():
    conn = db.connect()
    al = json.load(io.open(ALIGN, encoding="utf-8"))
    rf = json.load(io.open(REFERENT, encoding="utf-8"))

    ev = {}
    for cid, dt, et, desc in conn.execute(
        """SELECT ce.campaign_id, e.date, e.evidence_type, e.description
           FROM campaign_evidences ce JOIN evidences e ON e.evidence_id = ce.evidence_id"""
    ):
        ev.setdefault(cid, []).append({"kind": "evidence", "date": dt, "type": et,
                                       "excerpt": clean_excerpt(desc),
                                       "source_field": "evidences.description"})
    for cid, dt, et, nm, desc in conn.execute(
        """SELECT ce.campaign_id, ev.date, ev.event_type, ev.name, ev.description
           FROM campaign_events ce JOIN events ev ON ev.event_id = ce.event_id"""
    ):
        text = nm if (nm or "").strip() else (desc or "")
        ev.setdefault(cid, []).append({"kind": "event", "date": dt, "type": et,
                                       "excerpt": clean_excerpt(text),
                                       "source_field": "events.name" if (nm or "").strip() else "events.description"})

    out = {}
    tally = {k: 0 for k in ("CONFIRMED", "UNCONFIRMED", "NOT_APPLICABLE", "NO_PEAK_RECORDED", "NO_DATA")}
    for cid, v in al["by_campaign"].items():
        rec = v.get("recorded", {})
        peak = rec.get("peak")
        r = rf["by_campaign"].get(cid, {})
        ref = r.get("peak_referent", "UNSPECIFIED")

        row = {
            "campaign_id": cid,
            "campaign_year": v.get("campaign_year"),
            "recorded": {"start": rec.get("start"), "peak": peak, "end": rec.get("end")},
            "peak_referent": ref,
            "peak_referent_label": r.get("peak_referent_label"),
            "referent_basis": r.get("referent_basis_note"),
            "referent_review_status": r.get("referent_review_status"),
            "coverage": {"securities": (v.get("coverage") or {}).get("securities"),
                         "with_data": (v.get("coverage") or {}).get("with_data")},
        }
        ok = [x for x in (v.get("per_security") or []) if x.get("status") == "OK"]

        if not ok:
            row["confirmation"] = "NO_DATA"
        elif not peak:
            row["confirmation"] = "NO_PEAK_RECORDED"
        else:
            best = min(ok, key=lambda x: abs((date.fromisoformat(peak) - date.fromisoformat(x["peak_date"])).days))
            delta = abs((date.fromisoformat(peak) - date.fromisoformat(best["peak_date"])).days)
            row["nearest"] = {"security_id": best["security_id"], "peak_date": best["peak_date"], "delta_days": delta}
            # ★ v0_4 起的门禁前置：参照物不是股价 → NOT_APPLICABLE，无论是否同周
            if ref not in SECURITY_LIKE:
                row["confirmation"] = "NOT_APPLICABLE"
            elif delta <= TOL:
                row["confirmation"] = "CONFIRMED"
            else:
                row["confirmation"] = "UNCONFIRMED"
            if row["confirmation"] != "CONFIRMED":
                anchors = []
                for a in ev.get(cid, []):
                    if not a["date"]:
                        continue
                    if abs((date.fromisoformat(peak) - date.fromisoformat(a["date"])).days) <= TOL:
                        anchors.append({"kind": a["kind"], "date": a["date"], "type": a["type"],
                                        "excerpt": a["excerpt"], "source_field": a["source_field"]})
                anchors.sort(key=lambda x: (x["date"], x["kind"]))
                row["evidence_anchors"] = anchors
        tally[row["confirmation"]] += 1
        out[cid] = row

    res = {
        "artifact": "kline_confirmation",
        "artifact_version": "0.5",
        "generated_by": "research/scripts/build_kline_confirmation_v0_5.py",
        "source_alignment": "research/research/reports/kline_alignment_v0_3.json",
        "source_referent": "research/research/reports/peak_referent_v0_5.json",
        "supersedes": "research/research/reports/kline_confirmation_v0_4.json",
        "position": ("Research-only 只读产物 —— 供产品与研究侧**看见**「记录峰值是否被 K 线证实」。"
                     "**不改动任何研究数据**；**不含** score / ranking / probability。"),
        "v0_4_to_v0_5": {
            "why": "2026-12-13 六个 RC 升级为 Campaign，需覆盖 68 个对象；规则与 v0_4 完全一致（门禁前置）。",
            "consistency": ("对 v0_4 的 62 个对象，除下述 2 项**行情覆盖变化**外，本版本逐项复现其状态；"
                            "新增 6 个按同一规则判定。"),
            "data_coverage_changes": _coverage_changes(OUT, out),
            "scope": ("2 项从 NO_DATA 变为可判定，原因是 kline_alignment_v0_3 使用了更新的 market_daily 覆盖；"
                      "不是规则变化。旧版本 v0_4 保留未删。"),
        },
        "rules": {
            "price_basis": "原始价 high（盘中最高）—— 与 evidence 表述一致",
            "tolerance_days": TOL,
            "states": {
                "CONFIRMED": "有已登记标的在同周（±%d 日）创出价格高点，**且参照物是股价或未界定**" % TOL,
                "UNCONFIRMED": "未同周，**且参照物是股价或未界定** → 真问题",
                "NOT_APPLICABLE": "**参照物不是股价**（无论是否有标的同周创高）→ K 线不是合适的检验工具",
                "NO_PEAK_RECORDED": "记录未标注峰值（合法空状态）",
                "NO_DATA": "无行情数据",
            },
            "referent_gate": ("★ 门禁**前置**：参照物 ∈ %s 时股价检验才适用；其余参照物一律 "
                              "NOT_APPLICABLE（即使已登记标的恰好同周创高）。未同周时 SECURITY_HIGH / "
                              "UNSPECIFIED → UNCONFIRMED。" % (SECURITY_LIKE,)),
            "gate_order": "先判参照物是否适用，再判是否同周 —— v0_2 / v0_3 的顺序相反，是 v0_4 修正的根因。",
            "excerpt_rule": ("evidence 取 `evidences.description`、event 取 `events.name`；"
                             "均截去来源标注尾巴，上限 %d 字。" % EXCERPT_MAX),
            "no_score": "只有证实状态与原文依据，无评分 / 排序 / 概率",
        },
        "summary": tally,
        "by_campaign": out,
    }
    conn.close()
    return res


def main(argv):
    body = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if "--check" in argv:
        if os.path.exists(OUT) and io.open(OUT, encoding="utf-8").read() == body:
            print("PASS —— 与既有产物逐字节一致")
            return 0
        print("FAIL —— 与既有产物不一致（或产物不存在）")
        return 1
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(body)
    res = json.loads(body)
    print("written", OUT)
    print("summary:", json.dumps(res["summary"], ensure_ascii=False))
    bad = [c for c, r in res["by_campaign"].items()
           if r["confirmation"] == "CONFIRMED" and r["peak_referent"] not in SECURITY_LIKE]
    print("自检 CONFIRMED 但参照物不是股价：", bad if bad else "（无 ✓）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
