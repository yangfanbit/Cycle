#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""extract_row_confidence_v0_1.py —— Stage B 行级可信度提取器（只读派生）。

设计依据：`docs/DESIGN_RESEARCH_DELIVERY_REBUILD_v0_2.md` §3.7 与 Stage B。

做什么：
  1. 从 5 个代表产物的 payload 提取逐行 `RowConfidence`（契约见
     `contracts/row_confidence_contract_v0_1.json`）；
  2. 输出到 `research/derived/confidence/<artifact_id>/<源sha256>.json`
     （带 `extractor_sha256` 与 vintage 绑定，不改任何已发布产物字节）；
  3. 对每一行、每一个提取字段做**逐字段对账**（不是抽样），结果写入
     `research/derived/confidence/<artifact_id>/<源sha256>.reconciliation.json`；
     对不上的列在 `mismatches` 里，不静默对齐；
  4. 生成只读 `research/derived/current.json`（provenance + 行级派生投影 +
     覆盖率/缺口报告）与独立预览页 `research/derived/confidence_preview.html`。

硬约束：
  - 已发布产物只读（先校验磁盘 sha 与 `artifact_vintage_mapping_v0_1.json` 一致）；
  - 不写 `research/ledger/`、不改 `POINTERS.json`/旧登记表/门禁/`src/`；
  - `VALIDATED_MODEL` 不得出现；`comparableYears` 不得当分母（见契约）；
  - 全部输出 UTF-8 无 BOM + LF + 结尾单换行；无时间戳/机器名/绝对路径。

用法：
  python research/scripts/extract_row_confidence_v0_1.py --write
  python research/scripts/extract_row_confidence_v0_1.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import os
import re
import sys
from datetime import date

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPTS_DIR))

CONTRACT_PATH = os.path.join(ROOT, "contracts", "row_confidence_contract_v0_1.json")
MAPPING_PATH = os.path.join(ROOT, "contracts", "artifact_vintage_mapping_v0_1.json")
VINTAGES_PATH = os.path.join(ROOT, "contracts", "data_vintages.json")

DERIVED_ROOT = os.path.join(ROOT, "research", "derived")
CONF_DIR = os.path.join(DERIVED_ROOT, "confidence")
CURRENT_PATH = os.path.join(DERIVED_ROOT, "current.json")
PREVIEW_PATH = os.path.join(DERIVED_ROOT, "confidence_preview.html")

SCHEMA_DERIVED = "threec-row-confidence-derived-v0_1"
SCHEMA_RECON = "threec-row-confidence-reconciliation-v0_1"
SCHEMA_CURRENT = "threec-row-confidence-current-v0_1"

ARTIFACT_ORDER = [
    ("timeline_export", "exports/timeline_export_v1.json"),
    ("kline_confirmation", "research/research/reports/kline_confirmation_v0_5.json"),
    ("structural_analogy_explanations",
     "research/research/reports/structural_analogy_explanations_v0_15.json"),
    ("pattern_discovery_summary", "research/current/pattern_discovery_summary_v0_1.json"),
    ("early_observation", "research/research/reports/early_observation_v0_2.json"),
    ("candidate_digest", "research/current/candidate_digest_v0_20.json"),
]

REPRO_FROM_STATE = {
    "REPRODUCIBLE_MARKET_DATA_SNAPSHOT": "REPRODUCIBLE_NOW",
    "FROZEN_VINTAGE_LOST": "IRREPRODUCIBLE_FROZEN",
    "FROZEN_VINTAGE_LOST_INDIRECT": "IRREPRODUCIBLE_FROZEN",
    "FROZEN_VINTAGE_LOST_EVIDENCED": "IRREPRODUCIBLE_FROZEN",
    "NO_MARKET_DATA_DEPENDENCY": "NOT_MARKET_DATA_DEPENDENT",
}

KLINE_STATES = ("CONFIRMED", "UNCONFIRMED", "NOT_APPLICABLE",
                "NO_PEAK_RECORDED", "NO_DATA")
SA_STATUSES = ("STRUCTURAL_SUPPORTED", "STRUCTURAL_PARTIAL", "THEME_ONLY",
               "INSUFFICIENT_EVIDENCE", "NO_VALID_CORRESPONDENCE")
SA_UNKNOWN_DIM_STATUSES = ("UNKNOWN", "NOT_AVAILABLE", "COMPARISON_POINT_UNKNOWN")
EARLY_OBSERVABLES = ("vol_pct60", "ret_20_pct", "vol_ratio",
                     "above_ma20", "above_ma60")
TIMELINE_VERIFY_ALLOWED = ("VERIFIED", "PROVISIONAL", "CONFLICT", "INSUFFICIENT")


# ───────────────────────────── 基础工具 ─────────────────────────────

def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: str):
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def dump_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def write_lf(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    data = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    if not data.endswith(b"\n"):
        data += b"\n"
    with open(path, "wb") as fh:
        fh.write(data)


def posix_rel(path: str) -> str:
    return os.path.relpath(os.path.abspath(path), ROOT).replace(os.sep, "/")


def get_path(doc, path: str):
    """按 `a.b[0].c` 读取 payload；缺失返回 None。"""
    if path in ("", None):
        return None
    cur = doc
    for seg in path.split("."):
        m = re.match(r"^([^\[]+)((\[\d+\])*)$", seg)
        if not m:
            return None
        key, brackets = m.group(1), m.group(2)
        if isinstance(cur, dict):
            if key not in cur:
                return None
            cur = cur[key]
        elif isinstance(cur, list):
            if not key.isdigit() or int(key) >= len(cur):
                return None
            cur = cur[int(key)]
        else:
            return None
        for idx in re.findall(r"\[(\d+)\]", brackets):
            i = int(idx)
            if not isinstance(cur, list) or i >= len(cur):
                return None
            cur = cur[i]
    return cur


def add_check(checks, mismatches, row_key, field, source_path, payload_value,
              extracted_value):
    match = payload_value == extracted_value
    checks.append({
        "row_key": row_key,
        "field": field,
        "source_path": source_path,
        "payload_value": payload_value,
        "extracted_value": extracted_value,
        "match": match,
    })
    if not match:
        mismatches.append({
            "row_key": row_key,
            "field": field,
            "source_path": source_path,
            "payload_value": payload_value,
            "extracted_value": extracted_value,
        })


def add_aggregate(agg_checks, mismatches, name, source_path, payload_value,
                  extracted_value):
    match = payload_value == extracted_value
    agg_checks.append({
        "name": name,
        "source_path": source_path,
        "payload_value": payload_value,
        "extracted_value": extracted_value,
        "match": match,
    })
    if not match:
        mismatches.append({
            "scope": "aggregate",
            "field": name,
            "source_path": source_path,
            "payload_value": payload_value,
            "extracted_value": extracted_value,
        })


def count_by(rows, fn):
    out = {}
    for r in rows:
        k = fn(r)
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


def base_row(ctx, row_key, verification, n, comparable_n,
             denominator_definition, denominator_status, exclusions,
             confidence_status, missing_reason, unknown_fields, payload_gaps,
             conclusion, source_ref, uncertainty=None, non_denominator_counts=None):
    return {
        "row_key": row_key,
        "artifact_id": ctx["artifact_id"],
        "label": ctx["label"],
        "sha256": ctx["sha256"],
        "layer": "HISTORICAL_DESCRIPTION",
        "verification": verification,
        "n": n,
        "comparable_n": comparable_n,
        "denominator_definition": denominator_definition,
        "denominator_status": denominator_status,
        "exclusions": exclusions,
        "uncertainty": uncertainty,
        "non_denominator_counts": non_denominator_counts or [],
        "vintage_id": ctx["vintage_id"],
        "vintage_state": ctx["vintage_state"],
        "reproducibility": ctx["reproducibility"],
        "confidence_status": confidence_status,
        "missing_reason": missing_reason,
        "unknown_fields": unknown_fields,
        "payload_gaps": payload_gaps,
        "conclusion": conclusion,
        "source_ref": source_ref,
    }


def check_vintage_fields(row, ctx, checks, mismatches, mapping_row):
    rk = row["row_key"]
    add_check(checks, mismatches, rk, "artifact_id",
              "mapping.product_key", mapping_row["product_key"],
              row["artifact_id"])
    add_check(checks, mismatches, rk, "label",
              "payload.embedded_version", ctx["label"], row["label"])
    add_check(checks, mismatches, rk, "sha256",
              "mapping.sha256", mapping_row["sha256"], row["sha256"])
    add_check(checks, mismatches, rk, "vintage_id",
              "mapping.vintage_id", mapping_row["vintage_id"],
              row["vintage_id"])
    add_check(checks, mismatches, rk, "vintage_state",
              "mapping.vintage_state", mapping_row["vintage_state"],
              row["vintage_state"])
    add_check(checks, mismatches, rk, "reproducibility",
              "contract.display_mapping.reproducibility_from_vintage_state",
              ctx["reproducibility"], row["reproducibility"])
    add_check(checks, mismatches, rk, "layer",
              "contract.layer_rules", "HISTORICAL_DESCRIPTION", row["layer"])


# ───────────────────────────── 1) timeline_export ─────────────────────────────

def extract_timeline_export(payload, ctx, mapping_row):
    rows, checks, mismatches, agg = [], [], [], []
    label = payload.get("timeline_export_version")
    add_aggregate(agg, mismatches, "embedded_version",
                  "timeline_export_version",
                  "1.2", label)
    for kind, key in (("campaign", "campaigns"),
                      ("research_candidate", "research_candidates")):
        lst = payload.get(key) or []
        for i, item in enumerate(lst):
            base = "%s[%d]" % (key, i)
            cid = item.get("campaign_id")
            row_key = {"kind": "timeline_%s" % kind, "campaign_id": cid}
            rs = item.get("research_status")
            verification = rs if rs in TIMELINE_VERIFY_ALLOWED else "UNKNOWN"

            gaps = []
            for f in ("start_date", "peak_date", "end_date"):
                if item.get(f) is None:
                    gaps.append({"field": f, "reason": "NULL_IN_PAYLOAD"})
            lifecycle = item.get("lifecycle") or []
            if not any(s.get("stage") == "MAIN_RISE" for s in lifecycle):
                gaps.append({"field": "lifecycle[stage=MAIN_RISE]",
                             "reason": "ABSENT_IN_PAYLOAD"})

            unknown = []
            missing_reason = None
            if verification == "INSUFFICIENT":
                missing_reason = "RESEARCH_STATUS_INSUFFICIENT"
                conf_status = "UNKNOWN"
                gaps.insert(0, {"field": "research_status",
                                "reason": "VALUE_INSUFFICIENT"})
            elif verification == "UNKNOWN":
                missing_reason = "RESEARCH_STATUS_MISSING"
                conf_status = "UNKNOWN"
                unknown.append({"field": "verification",
                                "reason": "RESEARCH_STATUS_MISSING"})
            elif verification == "CONFLICT" or gaps:
                conf_status = "PARTIAL"
            else:
                conf_status = "COMPLETE"

            main_themes = [t.get("name") for t in (item.get("themes") or [])
                           if t.get("role") == "main"]
            stages = [s.get("stage") for s in lifecycle]
            conclusion = {
                "year": item.get("year"),
                "start_date": item.get("start_date"),
                "peak_date": item.get("peak_date"),
                "end_date": item.get("end_date"),
                "research_status": rs,
                "campaign_status": item.get("status"),
                "confidence": item.get("confidence"),
                "classification": item.get("classification"),
                "result": item.get("result"),
                "promotion_status": item.get("promotion_status"),
                "macro_theme_root_status": item.get("macro_theme_root_status"),
                "main_themes": main_themes,
                "lifecycle_stages": stages,
            }
            if kind == "research_candidate":
                conclusion["title"] = item.get("title")
                conclusion["early_signal"] = item.get("early_signal")

            row = base_row(
                ctx, row_key, verification,
                n=1, comparable_n=None,
                denominator_definition="单对象行：n 恒为 1（该历史对象本身）；"
                                       "不是频率/比例统计，分母不适用",
                denominator_status="NOT_APPLICABLE",
                exclusions=[],
                confidence_status=conf_status,
                missing_reason=missing_reason,
                unknown_fields=unknown,
                payload_gaps=gaps,
                conclusion=conclusion,
                source_ref=base,
            )
            rows.append(row)

            # 逐字段对账（每一行、每个字段）
            fmap = [
                ("row_key.campaign_id", "campaign_id", cid),
                ("conclusion.year", "year", item.get("year")),
                ("conclusion.start_date", "start_date", item.get("start_date")),
                ("conclusion.peak_date", "peak_date", item.get("peak_date")),
                ("conclusion.end_date", "end_date", item.get("end_date")),
                ("conclusion.research_status", "research_status", rs),
                ("conclusion.campaign_status", "status", item.get("status")),
                ("conclusion.confidence", "confidence", item.get("confidence")),
                ("conclusion.classification", "classification",
                 item.get("classification")),
                ("conclusion.result", "result", item.get("result")),
                ("conclusion.promotion_status", "promotion_status",
                 item.get("promotion_status")),
                ("conclusion.macro_theme_root_status", "macro_theme_root_status",
                 item.get("macro_theme_root_status")),
            ]
            for field, sub, expected in fmap:
                pv = get_path(payload, "%s.%s" % (base, sub))
                ev = get_path(row, field)
                add_check(checks, mismatches, row_key, field,
                          "%s.%s" % (base, sub), pv, ev)
            add_check(checks, mismatches, row_key, "conclusion.main_themes",
                      "%s.themes" % base, main_themes, row["conclusion"]["main_themes"])
            add_check(checks, mismatches, row_key, "conclusion.lifecycle_stages",
                      "%s.lifecycle" % base, stages,
                      row["conclusion"]["lifecycle_stages"])
            if kind == "research_candidate":
                add_check(checks, mismatches, row_key, "conclusion.title",
                          "%s.title" % base, item.get("title"),
                          row["conclusion"]["title"])
                add_check(checks, mismatches, row_key, "conclusion.early_signal",
                          "%s.early_signal" % base, item.get("early_signal"),
                          row["conclusion"]["early_signal"])
            add_check(checks, mismatches, row_key, "verification",
                      "%s.research_status" % base, rs, row["verification"])
            add_check(checks, mismatches, row_key, "n",
                      "contract.row_kinds.timeline_%s.n" % kind, 1, row["n"])
            add_check(checks, mismatches, row_key, "comparable_n",
                      "contract.row_kinds.timeline_%s.comparable_n" % kind,
                      None, row["comparable_n"])
            add_check(checks, mismatches, row_key, "denominator_status",
                      "contract.row_kinds.timeline_%s.denominator_status" % kind,
                      "NOT_APPLICABLE", row["denominator_status"])
            # payload_gaps 必须与 payload 的 null / 缺失一致
            for g in gaps:
                if g["field"] == "research_status":
                    add_check(checks, mismatches, row_key,
                              "payload_gaps.research_status",
                              "%s.research_status" % base, "INSUFFICIENT", rs)
                elif g["field"].startswith("lifecycle"):
                    actual = any(s.get("stage") == "MAIN_RISE"
                                 for s in (item.get("lifecycle") or []))
                    add_check(checks, mismatches, row_key,
                              "payload_gaps.%s" % g["field"],
                              "%s.lifecycle" % base, False, actual)
                else:
                    pv = get_path(payload, "%s.%s" % (base, g["field"]))
                    add_check(checks, mismatches, row_key,
                              "payload_gaps.%s" % g["field"],
                              "%s.%s" % (base, g["field"]), None, pv)
            check_vintage_fields(row, ctx, checks, mismatches, mapping_row)

    add_aggregate(agg, mismatches, "campaign_count", "campaigns.length",
                  len(payload.get("campaigns") or []),
                  sum(1 for r in rows if r["row_key"]["kind"] == "timeline_campaign"))
    add_aggregate(agg, mismatches, "research_candidate_count",
                  "research_candidates.length",
                  len(payload.get("research_candidates") or []),
                  sum(1 for r in rows
                      if r["row_key"]["kind"] == "timeline_research_candidate"))
    ids = [r["row_key"]["campaign_id"] for r in rows]
    add_aggregate(agg, mismatches, "unique_row_ids", "campaign_id uniqueness",
                  len(ids), len(set(ids)))

    notes = [
        "★ ThemeAnnualRow.comparableYears（Product 侧 themeAnnualWindow 的"
        "『覆盖的可比年份数』）不是任何比例的分母：它只数含历史窗口的年份。"
        "本产物的行级口径不使用它；分母见 non_denominator_counts 契约说明。",
        "campaign / research_candidate 为单对象行：n=1、分母不适用；"
        "日期缺失（peak_date/end_date/lifecycle）逐条记在 payload_gaps。",
    ]
    return {
        "rows": rows, "checks": checks, "mismatches": mismatches,
        "aggregate_checks": agg, "notes": notes,
        "rows_in_payload": len(payload.get("campaigns") or [])
        + len(payload.get("research_candidates") or []),
        "rows_missing_expected": [],
    }


# ───────────────────────────── 2) kline_confirmation ─────────────────────────────

def extract_kline_confirmation(payload, ctx, mapping_row):
    rows, checks, mismatches, agg = [], [], [], []
    add_aggregate(agg, mismatches, "embedded_version", "artifact_version",
                  "0.5", payload.get("artifact_version"))
    by = payload.get("by_campaign") or {}
    allowed_states = tuple(sorted((payload.get("rules") or {}).get("states", {}).keys()))
    add_aggregate(agg, mismatches, "state_enum", "rules.states keys",
                  sorted(KLINE_STATES), sorted(allowed_states))
    for k in sorted(by.keys()):
        src = by[k]
        base = "by_campaign.%s" % k
        conf = src.get("confirmation")
        cov = src.get("coverage") or {}
        n_cov = cov.get("securities")
        n_data = cov.get("with_data")
        referent = src.get("peak_referent")
        row_key = {"kind": "kline_campaign", "campaign_id": k}

        verification = src.get("referent_review_status") or "UNKNOWN"
        unknown, gaps = [], []
        exclusions = None
        if conf == "NOT_APPLICABLE":
            n, cn = None, None
            denom_status = "NOT_APPLICABLE"
            denom_def = ("参照物不是股价（peak_referent=%s）→ K 线不是合适检验工具"
                         "（NOT_APPLICABLE ≠ 未通过）；不计入分母；coverage 计数见"
                         " conclusion.coverage" % referent)
            exclusions = []
            conf_status = "COMPLETE"
            missing_reason = None
            if n_cov is not None and n_data is not None and n_data < n_cov:
                gaps.append({"field": "coverage.excluded_ids",
                             "reason": "NOT_ENUMERATED_IN_PAYLOAD"})
                conf_status = "PARTIAL"
        elif conf == "NO_DATA":
            n, cn = None, None
            denom_status = "UNKNOWN"
            denom_def = None
            unknown += [
                {"field": "n", "reason": "NO_MARKET_DATA"},
                {"field": "comparable_n", "reason": "NO_MARKET_DATA"},
                {"field": "denominator_definition", "reason": "NO_MARKET_DATA"},
                {"field": "exclusions", "reason": "NO_MARKET_DATA"},
            ]
            conf_status = "UNKNOWN"
            missing_reason = "NO_MARKET_DATA"
            for f in ("start", "peak", "end"):
                gaps.append({"field": "recorded.%s" % f, "reason": "NULL_IN_PAYLOAD"})
            gaps.append({"field": "coverage.securities", "reason": "NULL_IN_PAYLOAD"})
            gaps.append({"field": "coverage.with_data", "reason": "NULL_IN_PAYLOAD"})
            if src.get("campaign_year") is None:
                gaps.append({"field": "campaign_year", "reason": "NULL_IN_PAYLOAD"})
        else:
            n, cn = n_cov, n_data
            denom_status = "DERIVED_FROM_PAYLOAD_FIELDS"
            denom_def = ("已登记标的中有行情数据者（coverage.with_data）参与记录 peak 日 "
                         "±%s 日（rules.tolerance_days）价格高点比对；无行情标的不参与"
                         "（依据 payload rules 与 coverage 字段）"
                         % (payload.get("rules") or {}).get("tolerance_days"))
            if n_data is None or n_cov is None:
                exclusions = None
                unknown.append({"field": "exclusions",
                                "reason": "COVERAGE_NULL_IN_PAYLOAD"})
            elif n_data == n_cov:
                exclusions = []
            else:
                exclusions = None
                unknown.append({"field": "exclusions",
                                "reason": "PAYLOAD_GIVES_COUNTS_ONLY_NOT_EXCLUDED_IDS"})
                gaps.append({"field": "coverage.excluded_ids",
                             "reason": "NOT_ENUMERATED_IN_PAYLOAD"})
            if conf == "NO_PEAK_RECORDED":
                conf_status = "UNKNOWN"
                missing_reason = "PEAK_DATE_NOT_RECORDED"
                gaps.append({"field": "recorded.peak", "reason": "NULL_IN_PAYLOAD"})
            else:
                missing_reason = None
                if unknown or gaps or verification in ("CONFLICT", "INSUFFICIENT",
                                                       "UNKNOWN"):
                    conf_status = "PARTIAL"
                else:
                    conf_status = "COMPLETE"

        conclusion = {
            "campaign_year": src.get("campaign_year"),
            "recorded_start": get_path(payload, "%s.recorded.start" % base),
            "recorded_peak": get_path(payload, "%s.recorded.peak" % base),
            "recorded_end": get_path(payload, "%s.recorded.end" % base),
            "confirmation": conf,
            "peak_referent": referent,
            "peak_referent_label": src.get("peak_referent_label"),
            "coverage": cov,
            "nearest_security_id": get_path(payload, "%s.nearest.security_id" % base),
            "nearest_peak_date": get_path(payload, "%s.nearest.peak_date" % base),
            "nearest_delta_days": get_path(payload, "%s.nearest.delta_days" % base),
            "referent_review_status": src.get("referent_review_status"),
        }
        row = base_row(
            ctx, row_key, verification, n, cn, denom_def, denom_status,
            exclusions, conf_status, missing_reason, unknown, gaps,
            conclusion, base,
        )
        rows.append(row)

        fmap = [
            ("row_key.campaign_id", "campaign_id", k),
            ("conclusion.campaign_year", "campaign_year",
             src.get("campaign_year")),
            ("conclusion.confirmation", "confirmation", conf),
            ("conclusion.peak_referent", "peak_referent", referent),
            ("conclusion.peak_referent_label", "peak_referent_label",
             src.get("peak_referent_label")),
            ("conclusion.coverage", "coverage", cov),
            ("conclusion.referent_review_status", "referent_review_status",
             src.get("referent_review_status")),
        ]
        for field, sub, expected in fmap:
            pv = get_path(payload, "%s.%s" % (base, sub))
            ev = get_path(row, field)
            add_check(checks, mismatches, row_key, field,
                      "%s.%s" % (base, sub), pv, ev)
        for sub in ("recorded.start", "recorded.peak", "recorded.end",
                    "nearest.security_id", "nearest.peak_date",
                    "nearest.delta_days"):
            pv = get_path(payload, "%s.%s" % (base, sub))
            ev = get_path(row, "conclusion.%s" % sub.replace(".", "_"))
            add_check(checks, mismatches, row_key,
                      "conclusion.%s" % sub.replace(".", "_"),
                      "%s.%s" % (base, sub), pv, ev)
        expected_n = None if conf in ("NOT_APPLICABLE", "NO_DATA") else n_cov
        expected_cn = None if conf in ("NOT_APPLICABLE", "NO_DATA") else n_data
        add_check(checks, mismatches, row_key, "n",
                  ("RULE:not_applicable_or_no_data" if conf in ("NOT_APPLICABLE", "NO_DATA")
                   else "%s.coverage.securities" % base), expected_n, row["n"])
        add_check(checks, mismatches, row_key, "comparable_n",
                  ("RULE:not_applicable_or_no_data" if conf in ("NOT_APPLICABLE", "NO_DATA")
                   else "%s.coverage.with_data" % base), expected_cn, row["comparable_n"])
        add_check(checks, mismatches, row_key, "verification",
                  "%s.referent_review_status" % base,
                  src.get("referent_review_status"), row["verification"])
        add_check(checks, mismatches, row_key, "denominator_status",
                  "RULE:state=%s" % conf,
                  ("NOT_APPLICABLE" if conf == "NOT_APPLICABLE"
                   else ("UNKNOWN" if conf == "NO_DATA"
                         else "DERIVED_FROM_PAYLOAD_FIELDS")),
                  row["denominator_status"])
        # exclusions 独立按 payload 计数重算
        if conf == "NOT_APPLICABLE":
            exp_excl = []
        elif n_cov is None or n_data is None or n_data < n_cov:
            exp_excl = None
        else:
            exp_excl = []
        add_check(checks, mismatches, row_key, "exclusions",
                  "RULE:coverage_count_diff", exp_excl, row["exclusions"])
        for g in gaps:
            pv = get_path(payload, "%s.%s" % (base, g["field"]))
            add_check(checks, mismatches, row_key,
                      "payload_gaps.%s" % g["field"],
                      "%s.%s" % (base, g["field"]), None, pv)
        check_vintage_fields(row, ctx, checks, mismatches, mapping_row)

    summary = payload.get("summary") or {}
    actual = count_by(rows, lambda r: r["conclusion"]["confirmation"])
    for st in KLINE_STATES:
        add_aggregate(agg, mismatches, "summary.%s" % st,
                      "summary.%s" % st, summary.get(st, 0), actual.get(st, 0))
    add_aggregate(agg, mismatches, "row_count", "by_campaign.length",
                  len(by), len(rows))
    add_aggregate(agg, mismatches, "row_key_set",
                  "by_campaign keys", sorted(by.keys()),
                  sorted(r["row_key"]["campaign_id"] for r in rows))

    notes = [
        "NOT_APPLICABLE ≠ 未通过；UNCONFIRMED ≠ 日期错误（契约 state_semantics 钉死）。",
        "NOT_APPLICABLE 行不计入分母：n/comparable_n=null，coverage 计数保留在 conclusion.coverage。",
        "NO_DATA 与 NO_PEAK_RECORDED 行为 UNKNOWN，缺什么逐条列在 unknown_fields / payload_gaps。",
    ]
    return {
        "rows": rows, "checks": checks, "mismatches": mismatches,
        "aggregate_checks": agg, "notes": notes,
        "rows_in_payload": len(by),
        "rows_missing_expected": [],
    }


# ─────────────── 3) structural_analogy_explanations ───────────────

def extract_sa_explanations(payload, ctx, mapping_row):
    rows, checks, mismatches, agg = [], [], [], []
    add_aggregate(agg, mismatches, "embedded_version", "artifact_version",
                  "0.15", payload.get("artifact_version"))
    cands = payload.get("candidates") or []
    for ci, cand in enumerate(cands):
        cid = cand.get("candidate_id")
        exps = cand.get("explanations") or []
        for ei, e in enumerate(exps):
            base = "candidates[%d].explanations[%d]" % (ci, ei)
            ident = e.get("identity") or {}
            dims = e.get("dimensions") or {}
            dim_names = list(dims.keys())
            unknown_dims = list(e.get("unknown_dimensions") or [])
            unknown_set = set(unknown_dims)
            row_key = {
                "kind": "sa_explanation",
                "candidate_id": cid,
                "historical_object_kind": ident.get("historical_object_kind"),
                "historical_cycle_id": ident.get("historical_cycle_id"),
            }
            n = len(dims)
            comparable_n = n - len(unknown_dims)
            status = e.get("structural_status")
            exclusions = [{"id": d, "reason": dims[d].get("status")}
                          for d in unknown_dims]
            denom_def = ("%d 个结构维度判定（%s）；状态为 UNKNOWN / NOT_AVAILABLE / "
                         "COMPARISON_POINT_UNKNOWN 的维度列入 exclusions，不计入可比较数"
                         % (n, " / ".join(dim_names)))
            unknown_fields = [{"field": "verification",
                               "reason": "NOT_DECLARED_IN_PAYLOAD"}]
            gaps = []
            if status == "INSUFFICIENT_EVIDENCE":
                conf_status = "UNKNOWN"
                missing_reason = "STRUCTURAL_STATUS_INSUFFICIENT_EVIDENCE"
                gaps = [{"field": "dimensions.%s.status" % d,
                         "reason": dims[d].get("status")} for d in unknown_dims]
            elif comparable_n == 0:
                conf_status = "UNKNOWN"
                missing_reason = "ALL_DIMENSIONS_UNKNOWN"
                gaps = [{"field": "dimensions.%s.status" % d,
                         "reason": dims[d].get("status")} for d in dim_names]
            else:
                conf_status = "PARTIAL"
                missing_reason = None

            dim_statuses = {d: dims[d].get("status") for d in dim_names}
            conclusion = {
                "structural_status": status,
                "strict_structural_supported": e.get("strict_structural_supported"),
                "supported_dimensions": list(e.get("supported_dimensions") or []),
                "unknown_dimensions": unknown_dims,
                "unsupported_dimensions": list(e.get("unsupported_dimensions") or []),
                "dimension_statuses": dim_statuses,
                "theme_relation": (e.get("theme_relation") or {}).get("value"),
                "snapshot_date": e.get("snapshot_date"),
                "rule_set_version": e.get("rule_set_version"),
            }
            row = base_row(
                ctx, row_key, "UNKNOWN", n, comparable_n, denom_def,
                "DERIVED_FROM_PAYLOAD_FIELDS", exclusions, conf_status,
                missing_reason, unknown_fields, gaps, conclusion, base,
            )
            rows.append(row)

            add_check(checks, mismatches, row_key, "row_key.candidate_id",
                      "candidates[%d].candidate_id" % ci, cid,
                      row["row_key"]["candidate_id"])
            fmap = [
                ("conclusion.structural_status", "structural_status", status),
                ("conclusion.strict_structural_supported",
                 "strict_structural_supported",
                 e.get("strict_structural_supported")),
                ("conclusion.supported_dimensions", "supported_dimensions",
                 list(e.get("supported_dimensions") or [])),
                ("conclusion.unknown_dimensions", "unknown_dimensions",
                 list(e.get("unknown_dimensions") or [])),
                ("conclusion.unsupported_dimensions", "unsupported_dimensions",
                 list(e.get("unsupported_dimensions") or [])),
                ("conclusion.theme_relation", "theme_relation.value",
                 (e.get("theme_relation") or {}).get("value")),
                ("conclusion.snapshot_date", "snapshot_date",
                 e.get("snapshot_date")),
                ("conclusion.rule_set_version", "rule_set_version",
                 e.get("rule_set_version")),
                ("row_key.historical_object_kind", "identity.historical_object_kind",
                 ident.get("historical_object_kind")),
                ("row_key.historical_cycle_id", "identity.historical_cycle_id",
                 ident.get("historical_cycle_id")),
            ]
            for field, sub, expected in fmap:
                src_path = base if sub is None else "%s.%s" % (base, sub)
                pv = get_path(payload, src_path)
                ev = get_path(row, field)
                add_check(checks, mismatches, row_key, field, src_path, pv, ev)
            payload_dim_statuses = {d: dims[d].get("status") for d in dim_names}
            add_check(checks, mismatches, row_key, "conclusion.dimension_statuses",
                      "%s.dimensions[*].status" % base,
                      payload_dim_statuses, row["conclusion"]["dimension_statuses"])
            add_check(checks, mismatches, row_key, "n",
                      "%s.dimensions length" % base, 4, row["n"])
            add_check(checks, mismatches, row_key, "comparable_n",
                      "RULE:n-len(unknown_dimensions)", 4 - len(unknown_dims),
                      row["comparable_n"])
            add_check(checks, mismatches, row_key, "exclusions",
                      "RULE:unknown_dimensions->dimension status",
                      exclusions, row["exclusions"])
            # 独立核对 unknown_dimensions 与 dimensions[*].status 是否一致
            derived_unknown = [d for d in dim_names
                               if dims[d].get("status") in SA_UNKNOWN_DIM_STATUSES]
            add_check(checks, mismatches, row_key,
                      "consistency.unknown_dimensions_vs_status",
                      "%s.unknown_dimensions" % base,
                      sorted(derived_unknown), sorted(unknown_dims))
            partition = (set(e.get("supported_dimensions") or [])
                         | set(unknown_dims)
                         | set(e.get("unsupported_dimensions") or []))
            add_check(checks, mismatches, row_key,
                      "consistency.dimension_partition",
                      "%s.supported|unknown|unsupported" % base,
                      sorted(set(dim_names)), sorted(partition))
            for g in gaps:
                pv = get_path(payload, "%s.%s" % (base, g["field"]))
                add_check(checks, mismatches, row_key,
                          "payload_gaps.%s" % g["field"],
                          "%s.%s" % (base, g["field"]), pv, g["reason"])
            check_vintage_fields(row, ctx, checks, mismatches, mapping_row)

        # per-candidate summary
        actual_sum = count_by([r for r in rows
                               if r["row_key"]["candidate_id"] == cid],
                              lambda r: r["conclusion"]["structural_status"])
        payload_sum = cand.get("summary") or {}
        add_aggregate(agg, mismatches, "candidate_summary.%s" % cid,
                      "candidates[%d].summary" % ci, payload_sum, actual_sum)
        add_aggregate(agg, mismatches, "candidate_explanations.%s" % cid,
                      "candidates[%d].explanations.length" % ci,
                      len(exps), sum(1 for r in rows
                                     if r["row_key"]["candidate_id"] == cid))

    coverage = payload.get("coverage") or {}
    actual_status = count_by(rows, lambda r: r["conclusion"]["structural_status"])
    add_aggregate(agg, mismatches, "coverage.by_status",
                  "coverage.by_status", coverage.get("by_status"), actual_status)
    add_aggregate(agg, mismatches, "coverage.explanations",
                  "coverage.explanations", coverage.get("explanations"), len(rows))
    add_aggregate(agg, mismatches, "coverage.candidates",
                  "coverage.candidates", coverage.get("candidates"), len(cands))
    kind_counts = count_by(rows, lambda r: r["row_key"]["historical_object_kind"])
    add_aggregate(agg, mismatches, "coverage.by_historical_object_kind",
                  "coverage.by_historical_object_kind",
                  coverage.get("by_historical_object_kind"), kind_counts)
    add_aggregate(agg, mismatches, "status_enum", "status_vocabulary",
                  sorted(SA_STATUSES),
                  sorted(set(actual_status.keys())))

    notes = [
        "维度分母 = 4（payload dimensions 键）；unknown_dimensions 列出的维度作为 exclusions，"
        "comparable_n = 4 - len(unknown_dimensions)。",
        "structural_status=INSUFFICIENT_EVIDENCE 的 238 行为 UNKNOWN，缺的维度逐条列在 payload_gaps。",
        "payload 未声明逐行 verification 字段 → verification=UNKNOWN（unknown_fields 已列明）；"
        "不因此改写 structural_status。",
    ]
    return {
        "rows": rows, "checks": checks, "mismatches": mismatches,
        "aggregate_checks": agg, "notes": notes,
        "rows_in_payload": sum(len(c.get("explanations") or []) for c in cands),
        "rows_missing_expected": [],
    }


# ─────────────── 4) pattern_discovery_summary ───────────────

def extract_pattern_discovery_summary(payload, ctx, mapping_row):
    rows, checks, mismatches, agg = [], [], [], []
    add_aggregate(agg, mismatches, "embedded_version", "summary_version",
                  "0.1", payload.get("summary_version"))
    criteria = payload.get("criteria") or {}
    wins = payload.get("top_windows") or []
    denom_def_tpl = (
        "全样本历史年份：n = n_years = years 列表长度（%s）；"
        "criteria.completed_months_only=true（仅完整已结束月份）；"
        "序列两端都要有收盘（criteria.month_boundary：%s）；"
        "月度持有收益 = 末收/首收−1，超额 = 序列 − 基准同区间（criteria.rule：%s）；"
        "oos_hit_rate 的分母是 oos_tests（另一个指标，< min_oos_tests=%s 时标 "
        "INSUFFICIENT_OOS 不作结论）；pit_eligible_years 不是分母。"
    )
    for i, w in enumerate(wins):
        base = "top_windows[%d]" % i
        row_key = {
            "kind": "pattern_window",
            "pattern_id": w.get("pattern_id"),
            "board": w.get("board"),
            "kind": w.get("kind"),
            "month": w.get("month"),
        }
        n_years = w.get("n_years")
        years = w.get("years") or []
        unknown_fields = [
            {"field": "exclusions",
             "reason": "PAYLOAD_LISTS_INCLUDED_YEARS_ONLY_EXCLUDED_YEARS_NOT_ENUMERATED"},
            {"field": "uncertainty",
             "reason": "INTERVAL_NOT_PROVIDED_IN_PAYLOAD"},
            {"field": "verification",
             "reason": "NOT_DECLARED_IN_PAYLOAD"},
        ]
        gaps = []
        if isinstance(n_years, int) and len(years) == n_years:
            comparable_n = n_years
        else:
            comparable_n = None
            unknown_fields.append({"field": "comparable_n",
                                   "reason": "N_YEARS_NE_LEN_YEARS"})
            gaps.append({"field": "n_years_vs_years_length",
                         "reason": "MISMATCH"})
        if n_years is None:
            conf_status = "UNKNOWN"
            missing_reason = "N_YEARS_MISSING"
        else:
            conf_status = "PARTIAL"
            missing_reason = None
        denom_def = denom_def_tpl % (
            n_years, criteria.get("month_boundary"),
            criteria.get("rule"), criteria.get("min_oos_tests"))
        non_den = [
            {"field": "pit_eligible_years",
             "value": w.get("pit_eligible_years"),
             "role": "NOT_DENOMINATOR",
             "note": "时点资格年份数（统计资格，不等于当时可得的研究机会）；不是 hit_rate 分母"},
            {"field": "oos_tests",
             "value": w.get("oos_tests"),
             "role": "DENOMINATOR_OF_OTHER_METRIC",
             "note": "oos_hit_rate 的分母是 oos_tests（不是 hit_rate 分母）；"
                     "少于 criteria.min_oos_tests 时标 INSUFFICIENT_OOS，不作结论"},
            {"field": "ThemeAnnualRow.comparableYears",
             "value": None,
             "role": "NOT_DENOMINATOR",
             "note": "Product 侧 themeAnnualWindow 的『覆盖的可比年份数』（含历史窗口的年份数，"
                     "不在本 Research payload 中）；不得当作分母"},
        ]
        outcome = w.get("outcome") or {}
        conclusion = {
            "tier": w.get("tier"),
            "hit_rate": w.get("hit_rate"),
            "median_excess_pct": w.get("median_excess_pct"),
            "n_years": n_years,
            "years": years,
            "best_year": w.get("best_year"),
            "worst_year": w.get("worst_year"),
            "oos_status": w.get("oos_status"),
            "oos_tests": w.get("oos_tests"),
            "oos_hit_rate": w.get("oos_hit_rate"),
            "oos_median_excess_pct": w.get("oos_median_excess_pct"),
            "oos_note": w.get("oos_note"),
            "pit_eligible_years": w.get("pit_eligible_years"),
            "pit_first_year": w.get("pit_first_year"),
            "current_status": w.get("current_status"),
            "outcome_type": outcome.get("outcome_type"),
            "outcome_anchor": outcome.get("anchor"),
        }
        row = base_row(
            ctx, row_key, "UNKNOWN", n_years, comparable_n, denom_def,
            "DERIVED_FROM_PAYLOAD_FIELDS", None, conf_status, missing_reason,
            unknown_fields, gaps, conclusion, base, uncertainty=None,
            non_denominator_counts=non_den,
        )
        rows.append(row)

        fmap = [
            ("row_key.pattern_id", "pattern_id", w.get("pattern_id")),
            ("row_key.board", "board", w.get("board")),
            ("row_key.kind", "kind", w.get("kind")),
            ("row_key.month", "month", w.get("month")),
            ("conclusion.tier", "tier", w.get("tier")),
            ("conclusion.hit_rate", "hit_rate", w.get("hit_rate")),
            ("conclusion.median_excess_pct", "median_excess_pct",
             w.get("median_excess_pct")),
            ("conclusion.n_years", "n_years", n_years),
            ("conclusion.years", "years", years),
            ("conclusion.best_year", "best_year", w.get("best_year")),
            ("conclusion.worst_year", "worst_year", w.get("worst_year")),
            ("conclusion.oos_status", "oos_status", w.get("oos_status")),
            ("conclusion.oos_tests", "oos_tests", w.get("oos_tests")),
            ("conclusion.oos_hit_rate", "oos_hit_rate", w.get("oos_hit_rate")),
            ("conclusion.oos_median_excess_pct", "oos_median_excess_pct",
             w.get("oos_median_excess_pct")),
            ("conclusion.oos_note", "oos_note", w.get("oos_note")),
            ("conclusion.pit_eligible_years", "pit_eligible_years",
             w.get("pit_eligible_years")),
            ("conclusion.pit_first_year", "pit_first_year",
             w.get("pit_first_year")),
            ("conclusion.current_status", "current_status",
             w.get("current_status")),
            ("conclusion.outcome_type", "outcome.outcome_type",
             outcome.get("outcome_type")),
            ("conclusion.outcome_anchor", "outcome.anchor",
             outcome.get("anchor")),
        ]
        for field, sub, expected in fmap:
            src_path = "%s.%s" % (base, sub)
            pv = get_path(payload, src_path)
            ev = get_path(row, field)
            add_check(checks, mismatches, row_key, field, src_path, pv, ev)
        add_check(checks, mismatches, row_key, "n",
                  "%s.n_years" % base, n_years, row["n"])
        add_check(checks, mismatches, row_key, "comparable_n",
                  "RULE:len(years)==n_years",
                  n_years if len(years) == n_years else None,
                  row["comparable_n"])
        add_check(checks, mismatches, row_key, "non_denominator_counts.pit_eligible_years",
                  "%s.pit_eligible_years" % base, w.get("pit_eligible_years"),
                  non_den[0]["value"])
        add_check(checks, mismatches, row_key, "non_denominator_counts.oos_tests",
                  "%s.oos_tests" % base, w.get("oos_tests"),
                  non_den[1]["value"])
        add_check(checks, mismatches, row_key,
                  "non_denominator_counts.comparableYears.is_denominator",
                  "contract.denominator_semantics.comparable_years_rule",
                  False, False)
        add_check(checks, mismatches, row_key, "verification",
                  "RULE:payload_has_no_verification_field", "UNKNOWN",
                  row["verification"])
        add_check(checks, mismatches, row_key, "exclusions",
                  "RULE:payload_lists_included_years_only", None,
                  row["exclusions"])
        check_vintage_fields(row, ctx, checks, mismatches, mapping_row)

    counts = payload.get("counts") or {}
    add_aggregate(agg, mismatches, "counts.top_windows", "counts.top_windows",
                  counts.get("top_windows"), len(wins))
    add_aggregate(agg, mismatches, "rows_extracted_vs_top_windows",
                  "top_windows.length", len(wins), len(rows))
    residuals = []
    for w in wins:
        if isinstance(w.get("n_years"), int) and isinstance(w.get("hit_rate"), (int, float)):
            residuals.append(round(w["hit_rate"] * w["n_years"]
                                   - round(w["hit_rate"] * w["n_years"]), 6))
    add_aggregate(agg, mismatches, "hit_rate_x_n_years_near_integer",
                  "RULE:hit_rate*n_years", [0.0] * len(residuals),
                  [0.0 if abs(r) <= 0.01 else r for r in residuals])
    add_aggregate(agg, mismatches, "n_years_eq_len_years", "RULE:n_years==len(years)",
                  True, all(isinstance(w.get("n_years"), int)
                            and len(w.get("years") or []) == w["n_years"]
                            for w in wins))

    missing_expected = []
    cur_total = counts.get("current_windows")
    if isinstance(cur_total, int) and cur_total > len(wins):
        missing_expected.append({
            "scope": "current_windows_not_in_summary_payload",
            "expected_total": cur_total,
            "present": len(wins),
            "missing_count": cur_total - len(wins),
            "ids": None,
            "reason": "SUMMARY_PAYLOAD_ONLY_SHIPS_TOP_%d_WINDOWS" % len(wins),
        })
    realized = payload.get("realized_windows") or []
    notes = [
        "★ comparableYears 不是分母：本产物行级分母是 n_years（全样本历史年份数，"
        "等于 years 列表长度）；comparableYears 仅在 non_denominator_counts 中出现，role=NOT_DENOMINATOR。",
        "hit_rate 的 payload 未给区间（uncertainty=null）且未枚举被排除年份（exclusions=null）；"
        "两者均已写入 unknown_fields，不用点估计冒充精度。",
        "本 payload 只含 top_windows（%d 条）；counts.current_windows=%s，"
        "其余 %s 个窗口不在本 payload 中（缺口见 rows_missing_expected）。"
        % (len(wins), cur_total,
           (cur_total - len(wins)) if isinstance(cur_total, int) else "?"),
        "realized_windows 长度=%d。" % len(realized),
    ]
    return {
        "rows": rows, "checks": checks, "mismatches": mismatches,
        "aggregate_checks": agg, "notes": notes,
        "rows_in_payload": len(wins),
        "rows_missing_expected": missing_expected,
    }


# ─────────────── 5) candidate_digest（当前对象卡 · 非抽样） ───────────────

def _date_diff_days(later, earlier):
    """payload 两个 ISO 日期字段的整天差；任一缺失/非法返回 None（不猜、不用系统时间）。"""
    if not later or not earlier:
        return None
    try:
        d_later = date.fromisoformat(str(later)[:10])
        d_earlier = date.fromisoformat(str(earlier)[:10])
    except ValueError:
        return None
    return (d_later - d_earlier).days


def _evidence_counts(evidence):
    """从 payload 的 evidence 数组取三项计数；数组缺失 → (None, None, None)。"""
    if not isinstance(evidence, list):
        return None, None, None
    if any((not isinstance(e, dict) or "evidence_strength" not in e) for e in evidence):
        strong = None
    else:
        strong = sum(1 for e in evidence if e.get("evidence_strength") == "STRONG")
    if any((not isinstance(e, dict) or "source_url" not in e) for e in evidence):
        with_url = None
    else:
        with_url = sum(1 for e in evidence if (e.get("source_url") or "") != "")
    return len(evidence), strong, with_url


def extract_candidate_digest(payload, ctx, mapping_row):
    """candidate_digest 当前对象卡（kind=CURRENT_OBJECT）→ 行级可信度。

    ★ 当前研究对象不是统计样本：n/comparable_n 恒为 null，
      denominator_status = NOT_APPLICABLE_NON_SAMPLING，禁止硬套 n。
    ★ 所有字段逐条从 payload 取；缺失字段 → null + NULL_IN_PAYLOAD，不填默认值。
    """
    rows, checks, mismatches, agg = [], [], [], []
    add_aggregate(agg, mismatches, "embedded_version", "artifact_version",
                  "0.20", payload.get("artifact_version"))
    cards = payload.get("cards") or []
    as_of = payload.get("as_of")
    for i, item in enumerate(cards):
        if not isinstance(item, dict) or item.get("kind") != "CURRENT_OBJECT":
            continue
        base = "cards[%d]" % i
        cid = get_path(payload, "%s.id" % base)
        row_key = {"kind": "candidate_digest_card", "card_id": cid}
        evidence = get_path(payload, "%s.evidence" % base)
        ev_count, strong_count, url_count = _evidence_counts(evidence)
        verdict_judgement = get_path(payload, "%s.verdict.judgement" % base)
        rel_status = get_path(payload, "%s.related_securities.status" % base)
        sa_status = get_path(payload, "%s.sa_status.status" % base)
        stage_reviewed_at = get_path(payload, "%s.dates.stage_reviewed_at" % base)
        tracking_as_of = get_path(payload, "%s.dates.tracking_as_of" % base)
        core_unknown = get_path(payload, "%s.tracking.core_unknown_fields" % base)
        tracking_state = get_path(payload, "%s.tracking.state" % base)
        tracking_tier = get_path(payload, "%s.tracking.tier" % base)
        card_title = get_path(payload, "%s.title" % base)
        age_days = _date_diff_days(as_of, stage_reviewed_at)

        gaps = []
        if not isinstance(evidence, list):
            gaps.append({"field": "evidence", "reason": "NULL_IN_PAYLOAD"})
        else:
            if strong_count is None:
                gaps.append({"field": "evidence[].evidence_strength",
                             "reason": "NULL_IN_PAYLOAD"})
            if url_count is None:
                gaps.append({"field": "evidence[].source_url",
                             "reason": "NULL_IN_PAYLOAD"})
        if verdict_judgement is None:
            gaps.append({"field": "verdict.judgement", "reason": "NULL_IN_PAYLOAD"})
        if rel_status is None:
            gaps.append({"field": "related_securities.status",
                         "reason": "NULL_IN_PAYLOAD"})
        elif rel_status != "MAPPED":
            gaps.append({"field": "related_securities.status",
                         "reason": str(rel_status)})
        if sa_status is None:
            gaps.append({"field": "sa_status.status", "reason": "NULL_IN_PAYLOAD"})
        elif sa_status != "RECORDED":
            gaps.append({"field": "sa_status.status", "reason": str(sa_status)})
        if stage_reviewed_at is None:
            gaps.append({"field": "dates.stage_reviewed_at",
                         "reason": "NULL_IN_PAYLOAD"})
        if as_of is None:
            gaps.append({"field": "as_of", "reason": "NULL_IN_PAYLOAD"})
        if (stage_reviewed_at is not None and as_of is not None
                and age_days is None):
            gaps.append({"field": "stage_review_age_days",
                         "reason": "DATE_FORMAT_INVALID_IN_PAYLOAD"})
        if core_unknown is None:
            gaps.append({"field": "tracking.core_unknown_fields",
                         "reason": "NULL_IN_PAYLOAD"})
        elif len(core_unknown) > 0:
            gaps.append({"field": "tracking.core_unknown_fields",
                         "reason": "NON_EMPTY"})
        if tracking_as_of is None:
            gaps.append({"field": "dates.tracking_as_of",
                         "reason": "NULL_IN_PAYLOAD"})

        if verdict_judgement == "INSUFFICIENT":
            verification = "INSUFFICIENT"
        elif verdict_judgement == "DESCRIPTIVE":
            verification = "PROVISIONAL"
        else:
            verification = "UNKNOWN"

        core_fields = ("evidence", "verdict.judgement", "related_securities.status",
                       "sa_status.status", "dates.stage_reviewed_at", "as_of",
                       "tracking.core_unknown_fields")
        core_missing = any(
            g["field"] in core_fields and g["reason"] == "NULL_IN_PAYLOAD"
            for g in gaps)

        unknown_fields = []
        missing_reason = None
        if verdict_judgement == "INSUFFICIENT":
            gaps.insert(0, {"field": "verdict.judgement",
                            "reason": "INSUFFICIENT_EVIDENCE"})
        if core_missing:
            conf_status = "UNKNOWN"
            missing_reason = "CORE_FIELDS_MISSING_IN_PAYLOAD"
        elif gaps or verification in ("CONFLICT", "INSUFFICIENT", "UNKNOWN"):
            conf_status = "PARTIAL"
        else:
            conf_status = "COMPLETE"

        non_den = [
            {"field": "evidence_count", "value": ev_count,
             "role": "NOT_DENOMINATOR",
             "note": "证据条数，不是概率分母；当前研究对象为非抽样对象（无分母）"},
            {"field": "strong_evidence_count", "value": strong_count,
             "role": "NOT_DENOMINATOR",
             "note": "强证据条数，不是概率分母；仅按 payload evidence_strength=STRONG 计数"},
            {"field": "with_url_count", "value": url_count,
             "role": "NOT_DENOMINATOR",
             "note": "有公开链接的证据条数，不是概率分母"},
        ]
        conclusion = {
            "card_id": cid,
            "card_kind": get_path(payload, "%s.kind" % base),
            "title": card_title,
            "verdict_judgement": verdict_judgement,
            "evidence_count": ev_count,
            "strong_evidence_count": strong_count,
            "with_url_count": url_count,
            "related_securities_status": rel_status,
            "sa_status": sa_status,
            "stage_reviewed_at": stage_reviewed_at,
            "stage_review_age_days": age_days,
            "as_of": as_of,
            "core_unknown_fields": core_unknown,
            "tracking_state": tracking_state,
            "tracking_tier": tracking_tier,
        }
        row = base_row(
            ctx, row_key, verification,
            n=None, comparable_n=None,
            denominator_definition=("当前研究对象不是统计样本：没有分母，n 与 comparable_n "
                                    "不适用（denominator_status=NOT_APPLICABLE_NON_SAMPLING）；"
                                    "证据条数见 non_denominator_counts，不得当分母"),
            denominator_status="NOT_APPLICABLE_NON_SAMPLING",
            exclusions=[],
            confidence_status=conf_status,
            missing_reason=missing_reason,
            unknown_fields=unknown_fields,
            payload_gaps=gaps,
            conclusion=conclusion,
            source_ref=base,
            uncertainty=None,
            non_denominator_counts=non_den,
        )
        rows.append(row)

        # ── 逐字段对账：右侧独立从 payload 重取/重算 ──
        fmap = [
            ("row_key.card_id", "id", cid),
            ("conclusion.card_kind", "kind",
             get_path(payload, "%s.kind" % base)),
            ("conclusion.title", "title", card_title),
            ("conclusion.verdict_judgement", "verdict.judgement",
             verdict_judgement),
            ("conclusion.related_securities_status", "related_securities.status",
             rel_status),
            ("conclusion.sa_status", "sa_status.status", sa_status),
            ("conclusion.stage_reviewed_at", "dates.stage_reviewed_at",
             stage_reviewed_at),
            ("conclusion.tracking_state", "tracking.state", tracking_state),
            ("conclusion.tracking_tier", "tracking.tier", tracking_tier),
            ("conclusion.core_unknown_fields", "tracking.core_unknown_fields",
             core_unknown),
        ]
        for field, sub, expected in fmap:
            pv = get_path(payload, "%s.%s" % (base, sub))
            ev = get_path(row, field)
            add_check(checks, mismatches, row_key, field,
                      "%s.%s" % (base, sub), pv, ev)
        add_check(checks, mismatches, row_key, "conclusion.as_of",
                  "payload.as_of", payload.get("as_of"),
                  row["conclusion"]["as_of"])
        # 三项计数独立从 payload 的 evidence 数组重算
        ev_raw = get_path(payload, "%s.evidence" % base)
        pv_ev, pv_strong, pv_url = _evidence_counts(ev_raw)
        add_check(checks, mismatches, row_key, "conclusion.evidence_count",
                  "%s.evidence.length" % base, pv_ev,
                  row["conclusion"]["evidence_count"])
        add_check(checks, mismatches, row_key,
                  "conclusion.strong_evidence_count",
                  "%s.evidence[].evidence_strength==STRONG" % base,
                  pv_strong, row["conclusion"]["strong_evidence_count"])
        add_check(checks, mismatches, row_key, "conclusion.with_url_count",
                  "%s.evidence[].source_url!=''" % base, pv_url,
                  row["conclusion"]["with_url_count"])
        # 阶段复审距今天数：由 payload 两个日期字段重新做日期差
        pv_age = _date_diff_days(payload.get("as_of"),
                                 get_path(payload,
                                         "%s.dates.stage_reviewed_at" % base))
        add_check(checks, mismatches, row_key,
                  "conclusion.stage_review_age_days",
                  "RULE:date_diff(%s.dates.stage_reviewed_at, payload.as_of)" % base,
                  pv_age, row["conclusion"]["stage_review_age_days"])
        # 非抽样语义与 vintage
        add_check(checks, mismatches, row_key, "n",
                  "contract.row_kinds.candidate_digest_card.n", None, row["n"])
        add_check(checks, mismatches, row_key, "comparable_n",
                  "contract.row_kinds.candidate_digest_card.comparable_n",
                  None, row["comparable_n"])
        add_check(checks, mismatches, row_key, "denominator_status",
                  "contract.row_kinds.candidate_digest_card.denominator_status",
                  "NOT_APPLICABLE_NON_SAMPLING", row["denominator_status"])
        add_check(checks, mismatches, row_key, "verification",
                  "%s.verdict.judgement→verification" % base,
                  ("INSUFFICIENT" if verdict_judgement == "INSUFFICIENT"
                   else ("PROVISIONAL" if verdict_judgement == "DESCRIPTIVE"
                         else "UNKNOWN")),
                  row["verification"])
        nd_map = {x["field"]: x["value"] for x in row["non_denominator_counts"]}
        add_check(checks, mismatches, row_key,
                  "non_denominator_counts.evidence_count",
                  "%s.evidence.length" % base, pv_ev,
                  nd_map.get("evidence_count"))
        add_check(checks, mismatches, row_key,
                  "non_denominator_counts.strong_evidence_count",
                  "%s.evidence[].evidence_strength==STRONG" % base, pv_strong,
                  nd_map.get("strong_evidence_count"))
        add_check(checks, mismatches, row_key,
                  "non_denominator_counts.with_url_count",
                  "%s.evidence[].source_url!=''" % base, pv_url,
                  nd_map.get("with_url_count"))
        # payload_gaps 逐条回到 payload 核对
        for g in gaps:
            f = g["field"]
            reason = g["reason"]
            if f == "verdict.judgement" and reason == "INSUFFICIENT_EVIDENCE":
                add_check(checks, mismatches, row_key,
                          "payload_gaps.verdict.judgement",
                          "%s.verdict.judgement" % base,
                          "INSUFFICIENT", verdict_judgement)
            elif f in ("related_securities.status", "sa_status.status") \
                    and reason not in ("NULL_IN_PAYLOAD",):
                path = "%s.%s" % (base, f)
                add_check(checks, mismatches, row_key,
                          "payload_gaps.%s" % f, path,
                          get_path(payload, path), reason)
            elif f == "tracking.core_unknown_fields" and reason == "NON_EMPTY":
                add_check(checks, mismatches, row_key,
                          "payload_gaps.tracking.core_unknown_fields",
                          "%s.tracking.core_unknown_fields" % base,
                          True, bool(core_unknown))
            elif f == "as_of":
                add_check(checks, mismatches, row_key,
                          "payload_gaps.as_of", "payload.as_of",
                          None, payload.get("as_of"))
            elif reason == "DATE_FORMAT_INVALID_IN_PAYLOAD":
                add_check(checks, mismatches, row_key,
                          "payload_gaps.stage_review_age_days",
                          "RULE:date_diff(%s.dates.stage_reviewed_at, payload.as_of)"
                          % base, None, pv_age)
            elif reason == "NULL_IN_PAYLOAD":
                path = "%s.%s" % (base, f)
                add_check(checks, mismatches, row_key,
                          "payload_gaps.%s" % f, path,
                          None, get_path(payload, path))
        check_vintage_fields(row, ctx, checks, mismatches, mapping_row)

    # 聚合对账：7 个当前对象 vs sections.current_objects.ids
    sections_ids = get_path(payload, "sections.current_objects.ids") or []
    actual_ids = [r["row_key"]["card_id"] for r in rows]
    add_aggregate(agg, mismatches, "current_object_count",
                  "cards[kind=CURRENT_OBJECT].length",
                  len([c for c in cards if isinstance(c, dict)
                       and c.get("kind") == "CURRENT_OBJECT"]),
                  len(rows))
    add_aggregate(agg, mismatches, "current_object_ids",
                  "sections.current_objects.ids",
                  list(sections_ids), actual_ids)
    verdict_counts = count_by(
        rows, lambda r: r["conclusion"]["verdict_judgement"])
    payload_verdict_counts = {}
    for c in cards:
        if isinstance(c, dict) and c.get("kind") == "CURRENT_OBJECT":
            j = get_path(c, "verdict.judgement")
            payload_verdict_counts[j] = payload_verdict_counts.get(j, 0) + 1
    payload_verdict_counts = dict(sorted(payload_verdict_counts.items()))
    add_aggregate(agg, mismatches, "verdict_judgement_counts",
                  "cards[kind=CURRENT_OBJECT].verdict.judgement",
                  payload_verdict_counts, verdict_counts)

    notes = [
        "当前研究对象（CC-*）不是统计样本、没有分母：n=null、comparable_n=null、"
        "denominator_status=NOT_APPLICABLE_NON_SAMPLING；证据条数/强证据/有链接写入 "
        "non_denominator_counts（role=NOT_DENOMINATOR），禁止硬套 n。",
        "只提取 candidate_digest 中 kind=CURRENT_OBJECT 的 7 张卡；字段全部逐条取自 payload，"
        "缺失字段记 null + NULL_IN_PAYLOAD，不填默认值。",
        "vintage 状态继承契约映射（artifact_vintage_mapping_v0_1）的 candidate_digest 绑定（FROZEN_VINTAGE_LOST_INDIRECT）。",
    ]
    return {
        "rows": rows, "checks": checks, "mismatches": mismatches,
        "aggregate_checks": agg, "notes": notes,
        "rows_in_payload": len([c for c in cards if isinstance(c, dict)
                                and c.get("kind") == "CURRENT_OBJECT"]),
        "rows_missing_expected": [],
    }


# ───────────────────────────── 6) early_observation ─────────────────────────────

def extract_early_observation(payload, ctx, mapping_row):
    rows, checks, mismatches, agg = [], [], [], []
    add_aggregate(agg, mismatches, "embedded_version", "artifact_version",
                  "0.2", payload.get("artifact_version"))
    by = payload.get("by_campaign") or {}
    expected_t = list((payload.get("rules") or {}).get("checkpoints_t_minus") or [])
    add_aggregate(agg, mismatches, "checkpoints_t_minus", "rules.checkpoints_t_minus",
                  [60, 40, 20, 10, 5, 1], expected_t)
    for k in sorted(by.keys()):
        r = by[k]
        base = "by_campaign.%s" % k
        ml = r.get("market_layer") or {}
        cps = ml.get("checkpoints") or []
        sl = r.get("security_layer") or {}
        per_sec = sl.get("per_security") or []
        present_t = [c.get("t_minus") for c in cps]
        complete_cps = [c for c in cps
                        if all(c.get(f) is not None for f in EARLY_OBSERVABLES)]
        n = len(cps)
        comparable_n = len(complete_cps)
        exclusions = []
        for t in expected_t:
            if t not in present_t:
                exclusions.append({"id": "T-%s" % t,
                                   "reason": "CHECKPOINT_MISSING"})
        for c in cps:
            miss = [f for f in EARLY_OBSERVABLES if c.get(f) is None]
            if miss:
                exclusions.append({"id": "T-%s" % c.get("t_minus"),
                                   "reason": "OBSERVABLES_NULL:%s" % ",".join(miss)})
        gaps = []
        no_data_secs = []
        for s in per_sec:
            if s.get("status") == "NO_DATA":
                sid = s.get("security_id")
                no_data_secs.append(sid)
                gaps.append({"field": "security_layer.per_security[%s].status" % sid,
                             "reason": "NO_DATA"})
        status = r.get("status")
        if status == "NO_DATA" or n == 0:
            conf_status = "UNKNOWN"
            missing_reason = "NO_DATA"
        else:
            conf_status = "PARTIAL"
            missing_reason = None
        unknown_fields = [{"field": "verification",
                           "reason": "NOT_DECLARED_IN_PAYLOAD"}]
        denom_def = ("预期检查点 rules.checkpoints_t_minus（T-60/40/20/10/5/1，共 %d 个）"
                     "在 market_layer.checkpoints 中实际存在且观测量（vol_pct60 / ret_20_pct / "
                     "vol_ratio / above_ma20 / above_ma60）非空的检查点数；仅 L1 市场层"
                     "（基准 SH000300，非选出标的），不含 L2 标的层"
                     % len(expected_t))
        sec_ok = sum(1 for s in per_sec if s.get("status") == "OK")
        non_den = [
            {"field": "security_layer.per_security",
             "value": len(per_sec),
             "role": "NOT_DENOMINATOR",
             "note": "L2 标的层（事后选定，有选择偏差，不得与当前并列）；不是 L1 检查点分母"},
        ]
        conclusion = {
            "observation_status": status,
            "campaign_year": r.get("campaign_year"),
            "start": r.get("start"),
            "peak": r.get("peak"),
            "end": r.get("end"),
            "market_layer_series_id": ml.get("series_id"),
            "checkpoint_count": n,
            "t_minus_present": sorted(present_t),
            "security_layer_total": len(per_sec),
            "security_layer_ok": sec_ok,
            "security_layer_no_data": no_data_secs,
            "at_last_day_date": get_path(payload,
                                         "%s.market_layer.at_last_day.date" % base),
        }
        row_key = {"kind": "early_observation_campaign", "campaign_id": k}
        row = base_row(
            ctx, row_key, "UNKNOWN", n, comparable_n, denom_def,
            "DERIVED_FROM_PAYLOAD_FIELDS", exclusions, conf_status,
            missing_reason, unknown_fields, gaps, conclusion, base,
            uncertainty=None, non_denominator_counts=non_den,
        )
        rows.append(row)

        fmap = [
            ("row_key.campaign_id", "campaign_id", k),
            ("conclusion.observation_status", "status", status),
            ("conclusion.campaign_year", "campaign_year", r.get("campaign_year")),
            ("conclusion.start", "start", r.get("start")),
            ("conclusion.peak", "peak", r.get("peak")),
            ("conclusion.end", "end", r.get("end")),
            ("conclusion.market_layer_series_id", "market_layer.series_id",
             ml.get("series_id")),
            ("conclusion.at_last_day_date", "market_layer.at_last_day.date",
             get_path(payload, "%s.market_layer.at_last_day.date" % base)),
        ]
        for field, sub, expected in fmap:
            src_path = "%s.%s" % (base, sub)
            pv = get_path(payload, src_path)
            ev = get_path(row, field)
            add_check(checks, mismatches, row_key, field, src_path, pv, ev)
        add_check(checks, mismatches, row_key, "n",
                  "%s.market_layer.checkpoints.length" % base, n, row["n"])
        add_check(checks, mismatches, row_key, "comparable_n",
                  "RULE:checkpoints_with_all_observables_non_null",
                  comparable_n, row["comparable_n"])
        add_check(checks, mismatches, row_key, "conclusion.t_minus_present",
                  "%s.market_layer.checkpoints[].t_minus" % base,
                  sorted(present_t), row["conclusion"]["t_minus_present"])
        add_check(checks, mismatches, row_key, "conclusion.security_layer_total",
                  "%s.security_layer.per_security.length" % base,
                  len(per_sec), row["conclusion"]["security_layer_total"])
        add_check(checks, mismatches, row_key, "conclusion.security_layer_ok",
                  "%s.security_layer.per_security[].status" % base,
                  sec_ok, row["conclusion"]["security_layer_ok"])
        add_check(checks, mismatches, row_key, "conclusion.security_layer_no_data",
                  "%s.security_layer.per_security[status=NO_DATA]" % base,
                  no_data_secs, row["conclusion"]["security_layer_no_data"])
        add_check(checks, mismatches, row_key, "exclusions",
                  "RULE:missing_or_null_checkpoints", exclusions,
                  row["exclusions"])
        for g in gaps:
            sid = g["field"].split("[")[1].split("]")[0]
            pv = None
            for s in per_sec:
                if s.get("security_id") == sid:
                    pv = s.get("status")
                    break
            add_check(checks, mismatches, row_key,
                      "payload_gaps.%s" % g["field"], g["field"],
                      pv, "NO_DATA")
        check_vintage_fields(row, ctx, checks, mismatches, mapping_row)

    summary = payload.get("summary") or {}
    actual = count_by(rows, lambda r: r["conclusion"]["observation_status"])
    for st in ("OK", "PARTIAL", "NO_DATA"):
        add_aggregate(agg, mismatches, "summary.%s" % st,
                      "summary.%s" % st, summary.get(st, 0), actual.get(st, 0))
    add_aggregate(agg, mismatches, "row_count", "by_campaign.length",
                  len(by), len(rows))
    add_aggregate(agg, mismatches, "checkpoint_count_all_expected",
                  "RULE:len(checkpoints)==len(checkpoints_t_minus)", True,
                  all(r["n"] == len(expected_t) for r in rows))
    add_aggregate(agg, mismatches, "benchmark_fixed_series",
                  "market_layer.series_id == SH000300", True,
                  all(r["conclusion"]["market_layer_series_id"] == "SH000300"
                      for r in rows))

    notes = [
        "仅 L1 市场层（基准 SH000300，无选择偏差）作为行级分母；L2 标的层（事后选定，"
        "有选择偏差）只列计数，不得与当前并列，也不是分母。",
        "8 个 PARTIAL 行的 L2 标的 NO_DATA 逐条列在 payload_gaps（13 个标的）。",
        "payload 未声明逐行 verification 字段 → verification=UNKNOWN（unknown_fields 已列明）。",
        "本预览不渲染 current_market（避免与历史行并列）。",
    ]
    return {
        "rows": rows, "checks": checks, "mismatches": mismatches,
        "aggregate_checks": agg, "notes": notes,
        "rows_in_payload": len(by),
        "rows_missing_expected": [],
    }


EXTRACTORS = {
    "timeline_export": extract_timeline_export,
    "kline_confirmation": extract_kline_confirmation,
    "structural_analogy_explanations": extract_sa_explanations,
    "pattern_discovery_summary": extract_pattern_discovery_summary,
    "early_observation": extract_early_observation,
    "candidate_digest": extract_candidate_digest,
}


# ───────────────────────────── 契约校验 ─────────────────────────────

def validate_row_contract(row, contract):
    errs = []
    for f in contract["row_required_fields"]:
        if f not in row:
            errs.append("缺字段 %s" % f)
    if errs:
        return errs
    enums = contract["enums"]
    if row["layer"] not in enums["layer"]:
        errs.append("layer 非法: %r" % row["layer"])
    if row["layer"] == "VALIDATED_MODEL":
        errs.append("layer 不得为 VALIDATED_MODEL（ThreeC 目前没有已验证预测模型）")
    if row["verification"] not in enums["verification"]:
        errs.append("verification 非法: %r" % row["verification"])
    if row["denominator_status"] not in enums["denominator_status"]:
        errs.append("denominator_status 非法: %r" % row["denominator_status"])
    if row["confidence_status"] not in enums["confidence_status"]:
        errs.append("confidence_status 非法: %r" % row["confidence_status"])
    if row["reproducibility"] not in enums["reproducibility"]:
        errs.append("reproducibility 非法: %r" % row["reproducibility"])
    for nd in row["non_denominator_counts"]:
        if nd.get("role") not in enums["non_denominator_role"]:
            errs.append("non_denominator_counts.role 非法: %r" % nd.get("role"))
        if "field" not in nd or "note" not in nd or "value" not in nd:
            errs.append("non_denominator_counts 条目缺 field/value/note")
    cs = row["confidence_status"]
    if cs == "UNKNOWN":
        mr = row["missing_reason"]
        if not mr:
            errs.append("UNKNOWN 行缺 missing_reason")
        elif mr not in contract["missing_reason_codes"]:
            errs.append("missing_reason 未登记: %r" % mr)
    else:
        if row["missing_reason"] is not None:
            errs.append("非 UNKNOWN 行不应有 missing_reason")
    if cs == "PARTIAL":
        if not (row["unknown_fields"] or row["payload_gaps"]
                or row["verification"] in ("CONFLICT", "INSUFFICIENT", "UNKNOWN")):
            errs.append("PARTIAL 行必须有 unknown_fields/payload_gaps 或非确定 verification")
    if cs == "COMPLETE":
        if row["unknown_fields"] or row["payload_gaps"]:
            errs.append("COMPLETE 行不应有 unknown_fields/payload_gaps")
        if row["verification"] in ("CONFLICT", "INSUFFICIENT", "UNKNOWN"):
            errs.append("COMPLETE 行的 verification 不得为 %s" % row["verification"])
    if row["denominator_status"] == "NOT_APPLICABLE":
        if row["comparable_n"] is not None:
            errs.append("denominator_status=NOT_APPLICABLE 时 comparable_n 必须为 null")
    if row["denominator_status"] == "NOT_APPLICABLE_NON_SAMPLING":
        if row["n"] is not None or row["comparable_n"] is not None:
            errs.append("denominator_status=NOT_APPLICABLE_NON_SAMPLING 时 "
                        "n / comparable_n 必须为 null（当前研究对象不是统计样本）")
        if not row["non_denominator_counts"]:
            errs.append("NOT_APPLICABLE_NON_SAMPLING 行必须在 non_denominator_counts "
                        "显式声明证据计数不是分母")
    if row["denominator_status"] == "UNKNOWN":
        if not any(u.get("field") == "denominator_definition"
                   for u in row["unknown_fields"]):
            errs.append("denominator_status=UNKNOWN 须在 unknown_fields 写明")
    if row["artifact_id"] == "pattern_discovery_summary":
        # comparableYears 不得当分母：comparable_n 必须等于 n_years，不得是 comparableYears
        if not any(nd.get("field") == "ThemeAnnualRow.comparableYears"
                   and nd.get("role") == "NOT_DENOMINATOR"
                   for nd in row["non_denominator_counts"]):
            errs.append("pattern_window 行必须在 non_denominator_counts 显式声明 "
                        "ThemeAnnualRow.comparableYears 不是分母")
    if row["artifact_id"] == "candidate_digest":
        if row["denominator_status"] != "NOT_APPLICABLE_NON_SAMPLING":
            errs.append("candidate_digest 行必须使用 "
                        "denominator_status=NOT_APPLICABLE_NON_SAMPLING")
        if row["n"] is not None or row["comparable_n"] is not None:
            errs.append("candidate_digest 行不得硬套 n（必须为 null）")
    return errs


# ───────────────────────────── 组装输出 ─────────────────────────────

def build_all():
    contract = load_json(CONTRACT_PATH)
    mapping_doc = load_json(MAPPING_PATH)
    vintages_doc = load_json(VINTAGES_PATH)
    mapping_rows = {r["product_key"]: r for r in (mapping_doc.get("rows") or [])}
    contract_sha = sha256_file(CONTRACT_PATH)
    mapping_sha = sha256_file(MAPPING_PATH)
    vintages_sha = sha256_file(VINTAGES_PATH)
    extractor_sha = sha256_file(os.path.abspath(__file__))

    artifacts = {}
    all_rows = {}
    artifact_level_mismatches = []
    for artifact_id, rel_path in ARTIFACT_ORDER:
        full = os.path.join(ROOT, rel_path)
        if not os.path.isfile(full):
            artifact_level_mismatches.append({
                "scope": "artifact", "artifact_id": artifact_id,
                "field": "source_file_exists", "payload_value": rel_path,
                "extracted_value": None,
            })
            continue
        payload = load_json(full)
        source_sha = sha256_file(full)
        source_bytes = os.path.getsize(full)
        mapping_row = mapping_rows.get(artifact_id)
        if not mapping_row:
            artifact_level_mismatches.append({
                "scope": "artifact", "artifact_id": artifact_id,
                "field": "mapping_row_exists", "payload_value": None,
                "extracted_value": artifact_id,
            })
            continue

        # 源产物只读校验：磁盘 sha 必须与映射表登记一致
        if mapping_row.get("sha256") != source_sha:
            artifact_level_mismatches.append({
                "scope": "artifact", "artifact_id": artifact_id,
                "field": "source_sha256_vs_mapping",
                "payload_value": mapping_row.get("sha256"),
                "extracted_value": source_sha,
            })
        if mapping_row.get("artifact_file") != rel_path:
            artifact_level_mismatches.append({
                "scope": "artifact", "artifact_id": artifact_id,
                "field": "mapping_artifact_file",
                "payload_value": mapping_row.get("artifact_file"),
                "extracted_value": rel_path,
            })

        # label 来自 payload 内嵌版本字段（不手写）
        label = None
        if artifact_id == "timeline_export":
            label = payload.get("timeline_export_version")
        elif artifact_id == "pattern_discovery_summary":
            label = payload.get("summary_version")
        else:
            label = payload.get("artifact_version")
        label = str(label) if label is not None else "UNKNOWN"

        vstate = mapping_row.get("vintage_state")
        reproducibility = REPRO_FROM_STATE.get(vstate, "UNKNOWN")
        vid = mapping_row.get("vintage_id")
        vint = (vintages_doc.get("vintages") or {}).get(vid) or {}
        data_vintage = {
            "source_artifact": rel_path,
            "source_sha256": source_sha,
            "product_key": artifact_id,
            "vintage_id": vid,
            "vintage_state": vstate,
            "vintage_availability": vint.get("availability"),
            "reads_history_scan_db": mapping_row.get("reads_history_scan_db"),
            "sidecar_bound": mapping_row.get("sidecar_bound"),
            "indirect_sources": mapping_row.get("indirect_sources") or [],
            "ui_status": mapping_row.get("ui_status"),
            "decision_basis": mapping_row.get("decision_basis"),
            "reproducibility": reproducibility,
            "binding_rule": "Stage B 派生文件继承源产物在 artifact_vintage_mapping_v0_1.json "
                            "中的 vintage 绑定；不新增/改写数据 vintage",
        }
        ctx = {
            "artifact_id": artifact_id,
            "label": label,
            "sha256": source_sha,
            "path": rel_path,
            "vintage_id": vid,
            "vintage_state": vstate,
            "reproducibility": reproducibility,
        }
        res = EXTRACTORS[artifact_id](payload, ctx, mapping_row)
        rows = res["rows"]

        # 契约校验（每行）
        contract_errors = []
        for row in rows:
            for e in validate_row_contract(row, contract):
                contract_errors.append({"row_key": row["row_key"], "error": e})
        mismatches = list(res["mismatches"]) + list(artifact_level_mismatches)
        if contract_errors:
            for ce in contract_errors:
                mismatches.append({
                    "scope": "contract", "row_key": ce["row_key"],
                    "field": "row_confidence_contract", "payload_value": None,
                    "extracted_value": ce["error"],
                })

        status_counts = count_by(rows, lambda r: r["confidence_status"])
        unknown_rows = []
        for r in rows:
            if r["confidence_status"] == "UNKNOWN":
                missing = []
                for u in r["unknown_fields"]:
                    missing.append({"field": u["field"], "reason": u["reason"],
                                    "where": "unknown_fields"})
                for g in r["payload_gaps"]:
                    missing.append({"field": g["field"], "reason": g["reason"],
                                    "where": "payload_gaps"})
                unknown_rows.append({
                    "artifact_id": artifact_id,
                    "row_key": r["row_key"],
                    "missing_reason": r["missing_reason"],
                    "missing": missing,
                })
        coverage = {
            "rows_in_payload": res["rows_in_payload"],
            "rows_extracted": len(rows),
            "by_confidence_status": {
                "COMPLETE": status_counts.get("COMPLETE", 0),
                "PARTIAL": status_counts.get("PARTIAL", 0),
                "UNKNOWN": status_counts.get("UNKNOWN", 0),
            },
            "unknown_rows": unknown_rows,
            "rows_missing_expected": res["rows_missing_expected"],
            "notes": res["notes"],
        }
        derived_rel = "research/derived/confidence/%s/%s.json" % (artifact_id, source_sha)
        recon_rel = ("research/derived/confidence/%s/%s.reconciliation.json"
                     % (artifact_id, source_sha))
        recon = {
            "schema": SCHEMA_RECON,
            "artifact_id": artifact_id,
            "source_artifact": {
                "path": rel_path,
                "sha256": source_sha,
                "bytes": source_bytes,
                "label": label,
            },
            "extractor": {
                "script": posix_rel(os.path.abspath(__file__)),
                "sha256": extractor_sha,
            },
            "result": "PASS" if not mismatches else "FAIL",
            "fields_checked": len(res["checks"]),
            "field_mismatch_count": len(res["mismatches"]),
            "aggregate_mismatch_count": len(res["mismatches"]) - len(res["mismatches"]),
            "artifact_level_mismatches": list(artifact_level_mismatches),
            "contract_errors": contract_errors,
            "mismatches": mismatches,
            "aggregate_checks": res["aggregate_checks"],
            "field_checks": res["checks"],
        }
        # 修正 aggregate mismatch 计数（显式重算）
        agg_mismatches = [m for m in mismatches if m.get("scope") == "aggregate"]
        recon["aggregate_mismatch_count"] = len(agg_mismatches)
        recon["field_mismatch_count"] = len(res["mismatches"]) - len(
            [m for m in res["mismatches"] if m.get("scope") == "aggregate"])
        derived = {
            "schema": SCHEMA_DERIVED,
            "artifact_id": artifact_id,
            "source_artifact": {
                "path": rel_path,
                "sha256": source_sha,
                "bytes": source_bytes,
                "label": label,
            },
            "extractor": {
                "script": posix_rel(os.path.abspath(__file__)),
                "sha256": extractor_sha,
            },
            "contract": {
                "path": "contracts/row_confidence_contract_v0_1.json",
                "sha256": contract_sha,
            },
            "layer": "HISTORICAL_DESCRIPTION",
            "data_vintage": data_vintage,
            "row_count": len(rows),
            "coverage": coverage,
            "reconciliation": {
                "result": recon["result"],
                "fields_checked": recon["fields_checked"],
                "field_mismatch_count": recon["field_mismatch_count"],
                "aggregate_mismatch_count": recon["aggregate_mismatch_count"],
                "mismatch_count": len(mismatches),
                "mismatches": mismatches,
                "reconciliation_file": recon_rel,
            },
            "rows": rows,
        }
        artifacts[artifact_id] = {
            "artifact_id": artifact_id,
            "source_artifact": derived["source_artifact"],
            "derived_file": derived_rel,
            "reconciliation_file": recon_rel,
            "extractor": derived["extractor"],
            "contract": derived["contract"],
            "layer": derived["layer"],
            "data_vintage": data_vintage,
            "row_count": len(rows),
            "coverage": coverage,
            "reconciliation": derived["reconciliation"],
            "rows": rows,
        }
        all_rows[artifact_id] = rows
        # 暂存待写对象（覆盖缺口补写后统一 dump，保证派生文件/current 一致）
        artifacts[artifact_id]["_derived_obj"] = derived
        artifacts[artifact_id]["_recon_obj"] = recon

    # ── 跨产物覆盖缺口（以 timeline_export 的 68 Campaign + 21 RC 为参照）──
    cross = {"reference": "timeline_export campaigns(68) + research_candidates(21)", "gaps": []}
    if "timeline_export" in all_rows:
        camps = {r["row_key"]["campaign_id"] for r in all_rows["timeline_export"]
                 if r["row_key"]["kind"] == "timeline_campaign"}
        rcs = {r["row_key"]["campaign_id"] for r in all_rows["timeline_export"]
               if r["row_key"]["kind"] == "timeline_research_candidate"}
        if "kline_confirmation" in all_rows:
            kc = {r["row_key"]["campaign_id"] for r in all_rows["kline_confirmation"]}
            missing = sorted(camps - kc)
            cross["gaps"].append({
                "artifact_id": "kline_confirmation",
                "reference_scope": "timeline_export.campaigns",
                "expected": len(camps), "present": len(kc),
                "missing_count": len(missing), "missing_ids": missing,
                "reason": "ALL_CAMPAIGNS_COVERED" if not missing else "MISSING_FROM_PAYLOAD",
            })
        if "early_observation" in all_rows:
            eo = {r["row_key"]["campaign_id"] for r in all_rows["early_observation"]}
            missing = sorted(camps - eo)
            cross["gaps"].append({
                "artifact_id": "early_observation",
                "reference_scope": "timeline_export.campaigns",
                "expected": len(camps), "present": len(eo),
                "missing_count": len(missing), "missing_ids": missing,
                "reason": "CAMPAIGNS_ABSENT_FROM_PAYLOAD" if missing else "ALL_CAMPAIGNS_COVERED",
            })
        if "structural_analogy_explanations" in all_rows:
            sa = {r["row_key"]["historical_cycle_id"]
                  for r in all_rows["structural_analogy_explanations"]}
            missing = sorted((camps | rcs) - sa)
            extra = sorted(sa - (camps | rcs))
            cross["gaps"].append({
                "artifact_id": "structural_analogy_explanations",
                "reference_scope": "timeline_export.campaigns+research_candidates",
                "expected": len(camps | rcs), "present": len(sa),
                "missing_count": len(missing), "missing_ids": missing,
                "extra_count": len(extra), "extra_ids": extra,
                "reason": "ALL_OBJECTS_COVERED" if not missing and not extra
                else "MISSING_OR_EXTRA_FROM_PAYLOAD",
            })
    # early_observation 缺失的 6 个 campaign 也挂到该产物 coverage.rows_missing_expected
    if "early_observation" in artifacts:
        for g in cross["gaps"]:
            if g["artifact_id"] == "early_observation" and g["missing_count"] > 0:
                artifacts["early_observation"]["coverage"]["rows_missing_expected"].append({
                    "scope": "campaigns_in_timeline_export_not_in_early_observation",
                    "expected_total": g["expected"],
                    "present": g["present"],
                    "missing_count": g["missing_count"],
                    "ids": g["missing_ids"],
                    "reason": "CAMPAIGNS_ABSENT_FROM_PAYLOAD",
                })

    total_rows = sum(len(v) for v in all_rows.values())
    overall_status = {}
    for rows in all_rows.values():
        for st, cnt in count_by(rows, lambda r: r["confidence_status"]).items():
            overall_status[st] = overall_status.get(st, 0) + cnt
    unknown_total = overall_status.get("UNKNOWN", 0)
    mismatches_total = sum(a["reconciliation"]["mismatch_count"]
                           for a in artifacts.values())

    public_artifacts = {}
    for aid, a in artifacts.items():
        public_artifacts[aid] = {k: v for k, v in a.items()
                                 if not k.startswith("_")}
    current = {
        "schema": SCHEMA_CURRENT,
        "stage": "B",
        "design_ref": "docs/DESIGN_RESEARCH_DELIVERY_REBUILD_v0_2.md#stage-b",
        "contract": {
            "path": "contracts/row_confidence_contract_v0_1.json",
            "sha256": contract_sha,
        },
        "vintage_contracts": {
            "data_vintages": {"path": "contracts/data_vintages.json",
                              "sha256": vintages_sha},
            "artifact_vintage_mapping": {
                "path": "contracts/artifact_vintage_mapping_v0_1.json",
                "sha256": mapping_sha},
        },
        "generated_by": {
            "script": posix_rel(os.path.abspath(__file__)),
            "sha256": extractor_sha,
        },
        "summary": {
            "artifact_count": len(public_artifacts),
            "rows_total": total_rows,
            "by_confidence_status": {
                "COMPLETE": overall_status.get("COMPLETE", 0),
                "PARTIAL": overall_status.get("PARTIAL", 0),
                "UNKNOWN": overall_status.get("UNKNOWN", 0),
            },
            "unknown_rows_total": unknown_total,
            "reconciliation_mismatches_total": mismatches_total,
            "reconciliation_result": "PASS" if mismatches_total == 0 else "FAIL",
        },
        "cross_artifact_coverage": cross,
        "notes": [
            "Stage B 只读派生：不改已发布产物字节、不改产品消费路径（src/data/artifacts.ts 未动）、"
            "不写 research/ledger/（Stage C）。",
            "comparableYears 不是分母：见契约 denominator_semantics.comparable_years_rule 与各 pattern_window 行的 non_denominator_counts。",
            "本文件不渲染当前市场状态（early_observation.current_market 未进入行级派生），避免与历史行并列。",
        ],
        "artifacts": public_artifacts,
    }
    current_text = dump_json(current)
    preview_text = render_preview_html(current)
    return {
        "artifacts": artifacts,
        "current": current,
        "current_text": current_text,
        "preview_text": preview_text,
        "mismatches_total": mismatches_total,
    }


# ───────────────────────────── 预览页（独立静态 HTML）─────────────────────────────

PREVIEW_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ThreeC · Stage B 行级可信度只读预览</title>
<style>
:root{--bg:#0f1419;--panel:#171e26;--line:#2a3542;--fg:#e6edf3;--muted:#8b98a5;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--accent:#58a6ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 -apple-system,Segoe UI,Microsoft YaHei,sans-serif}
header{padding:18px 22px;border-bottom:1px solid var(--line);background:#11161c}
h1{font-size:18px;margin:0 0 6px}h2{font-size:15px;margin:18px 0 8px}
.sub{color:var(--muted);font-size:12px}
.banner{margin:14px 22px;padding:12px 14px;border:1px solid #6b4d12;background:#241c0d;border-radius:8px;color:#e6c877}
.banner b{color:#ffd479}
main{padding:0 22px 40px}
.nav{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.nav button{background:var(--panel);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:8px 12px;cursor:pointer}
.nav button.active{border-color:var(--accent);color:var(--accent)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:12px 0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 12px}
.card .k{color:var(--muted);font-size:11px}.card .v{font-size:19px;font-weight:600;margin-top:2px}
.meta{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin:10px 0}
.meta div{margin:2px 0;word-break:break-all}.meta .lbl{color:var(--muted);display:inline-block;min-width:150px}
.toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0}
.toolbar select,.toolbar input{background:var(--panel);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:6px 8px}
table{width:100%;border-collapse:collapse;font-size:12px}
th,td{border-bottom:1px solid var(--line);padding:7px 8px;vertical-align:top;text-align:left}
th{position:sticky;top:0;background:#131a22;color:var(--muted);z-index:1}
tr.row-UNKNOWN td{background:#241416}tr.row-PARTIAL td{background:#211d12}
.pill{display:inline-block;padding:1px 7px;border-radius:10px;font-size:11px;border:1px solid var(--line)}
.pill.COMPLETE{color:var(--ok);border-color:#1f5c2e}.pill.PARTIAL{color:var(--warn);border-color:#6b4d12}.pill.UNKNOWN{color:var(--bad);border-color:#6e2525}
.mono{font-family:ui-monospace,Consolas,monospace;font-size:11px;word-break:break-all}
.small{font-size:11px;color:var(--muted)}
ul{margin:4px 0;padding-left:18px}li{margin:2px 0}
.note{color:var(--muted);font-size:12px;margin:6px 0}
</style>
</head>
<body>
<header>
  <h1>ThreeC · Stage B 行级可信度只读预览</h1>
  <div class="sub">只读派生 · 非产品路由 · 不改 src/data/artifacts.ts · 不写正式账本 · 不渲染当前市场状态（避免与历史行并列）</div>
</header>
<div class="banner"><b>分母口径提示：</b>ThemeAnnualRow.comparableYears 不是分母（它只数「含历史窗口的年份」）。季节窗口行的分母是 n_years（全样本历史年份数，= years 列表长度）；comparableYears 只在 non_denominator_counts 中出现（role=NOT_DENOMINATOR）。</div>
<main>
  <div class="nav" id="nav"></div>
  <div id="summary"></div>
  <div id="detail"></div>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
(function(){
  var doc = JSON.parse(document.getElementById('data').textContent);
  var aids = Object.keys(doc.artifacts);
  var active = aids[0];
  var filterStatus = 'ALL';
  var search = '';
  function esc(s){ return String(s === null || s === undefined ? '' : s)
    .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
  function jsonInline(v){ return esc(JSON.stringify(v)); }
  function pill(st){ return '<span class="pill ' + esc(st) + '">' + esc(st) + '</span>'; }
  function renderNav(){
    document.getElementById('nav').innerHTML = aids.map(function(a){
      var s = doc.artifacts[a].coverage.by_confidence_status;
      return '<button data-a="' + esc(a) + '" class="' + (a===active?'active':'') + '">' +
        esc(a) + ' <span class="small">(' + (s.COMPLETE||0) + '/' + (s.PARTIAL||0) + '/' + (s.UNKNOWN||0) + ')</span></button>';
    }).join('');
    document.querySelectorAll('#nav button').forEach(function(b){
      b.onclick = function(){ active = b.getAttribute('data-a'); renderNav(); renderAll(); };
    });
  }
  function renderSummary(){
    var sm = doc.summary;
    var html = '<div class="cards">' +
      card('产物数', sm.artifact_count) +
      card('行总数', sm.rows_total) +
      card('COMPLETE', sm.by_confidence_status.COMPLETE) +
      card('PARTIAL', sm.by_confidence_status.PARTIAL) +
      card('UNKNOWN（缺数据）', sm.unknown_rows_total) +
      card('对账不一致', sm.reconciliation_mismatches_total) +
      '</div>';
    html += '<div class="note">对账结果：' + esc(sm.reconciliation_result) +
      ' · 契约：<span class="mono">' + esc(doc.contract.path) + '</span> · ' +
      '提取器 sha256：<span class="mono">' + esc(doc.generated_by.sha256) + '</span></div>';
    document.getElementById('summary').innerHTML = html;
  }
  function card(k,v){ return '<div class="card"><div class="k">' + esc(k) + '</div><div class="v">' + esc(v) + '</div></div>'; }
  function renderDetail(){
    var a = doc.artifacts[active];
    var dv = a.data_vintage;
    var cov = a.coverage;
    var html = '<h2>' + esc(active) + '</h2>';
    html += '<div class="meta">' +
      meta('源产物', a.source_artifact.path) +
      meta('版本 label', a.source_artifact.label) +
      meta('sha256', a.source_artifact.sha256) +
      meta('vintage_id / state', dv.vintage_id + ' / ' + dv.vintage_state) +
      meta('UI 状态', dv.ui_status) +
      meta('reproducibility', dv.reproducibility) +
      meta('vintage 可得性', dv.vintage_availability === null ? 'null（不依赖行情 vintage 或未登记）' : dv.vintage_availability) +
      meta('读取 history_scan.db', dv.reads_history_scan_db) +
      meta('行数（payload / 提取）', cov.rows_in_payload + ' / ' + cov.rows_extracted) +
      meta('行级状态 COMPLETE/PARTIAL/UNKNOWN', cov.by_confidence_status.COMPLETE + ' / ' + cov.by_confidence_status.PARTIAL + ' / ' + cov.by_confidence_status.UNKNOWN) +
      meta('逐字段对账', a.reconciliation.result + ' · 检查 ' + a.reconciliation.fields_checked + ' 项 · 不一致 ' + a.reconciliation.mismatch_count + ' 项') +
      meta('派生文件', a.derived_file) +
      meta('对账文件', a.reconciliation_file) +
      '</div>';
    if (cov.notes && cov.notes.length){
      html += '<div class="note"><b>口径说明：</b><ul>' + cov.notes.map(function(n){return '<li>' + esc(n) + '</li>';}).join('') + '</ul></div>';
    }
    if (cov.rows_missing_expected && cov.rows_missing_expected.length){
      html += '<div class="note"><b>缺失行（payload 未包含）：</b><ul>' + cov.rows_missing_expected.map(function(g){
        return '<li>' + esc(g.scope) + ' · 应有 ' + esc(g.expected_total) + ' · 现有 ' + esc(g.present) +
          ' · 缺 ' + esc(g.missing_count) + ' · ' + esc(g.reason) +
          (g.ids ? ' · ids: ' + esc(g.ids.join(', ')) : '') + '</li>';
      }).join('') + '</ul></div>';
    }
    html += '<div class="toolbar"><label>行状态 <select id="fst">' +
      ['ALL','COMPLETE','PARTIAL','UNKNOWN'].map(function(s){
        return '<option value="' + s + '"' + (s===filterStatus?' selected':'') + '>' + s + '</option>';
      }).join('') + '</select></label>' +
      '<label>搜索 <input id="fsr" placeholder="campaign / pattern / candidate / dim" value="' + esc(search) + '"></label>' +
      '<span class="small">点击表头不排序；行顺序 = payload 顺序（确定性）</span></div>';
    var rows = a.rows.filter(function(r){
      if (filterStatus !== 'ALL' && r.confidence_status !== filterStatus) return false;
      if (search && JSON.stringify(r).toLowerCase().indexOf(search.toLowerCase()) < 0) return false;
      return true;
    });
    html += '<div class="note">显示 ' + rows.length + ' / ' + a.rows.length + ' 行</div>';
    html += '<div style="overflow:auto;max-height:70vh"><table><thead><tr>' +
      '<th>行 key / 结论</th><th>状态</th><th>n / 可比 n</th><th>分母定义</th><th>排除项</th>' +
      '<th>不确定性 / 非分母计数</th><th>verification</th><th>vintage</th><th>缺失原因 / 缺什么</th>' +
      '</tr></thead><tbody>';
    rows.forEach(function(r){
      html += '<tr class="row-' + esc(r.confidence_status) + '">';
      html += '<td><div class="mono">' + jsonInline(r.row_key) + '</div><div class="small">' + jsonInline(r.conclusion) + '</div></td>';
      html += '<td>' + pill(r.confidence_status) + '</td>';
      html += '<td><b>' + esc(r.n === null ? 'null' : r.n) + '</b> / ' + esc(r.comparable_n === null ? 'null' : r.comparable_n) +
        '<div class="small">' + esc(r.denominator_status) + '</div></td>';
      html += '<td>' + (r.denominator_definition ? esc(r.denominator_definition) : '<span class="small">null</span>') + '</td>';
      html += '<td>' + (r.exclusions === null ? '<span class="small">null（未枚举）</span>' : (r.exclusions.length ? '<ul>' + r.exclusions.map(function(x){return '<li>' + esc(x.id) + ': ' + esc(x.reason) + '</li>';}).join('') + '</ul>' : '<span class="small">[]</span>')) + '</td>';
      html += '<td>' + (r.uncertainty === null ? '<span class="small">null</span>' : jsonInline(r.uncertainty));
      if (r.non_denominator_counts && r.non_denominator_counts.length){
        html += '<div class="small"><b>非分母计数：</b><ul>' + r.non_denominator_counts.map(function(x){
          return '<li>' + esc(x.field) + '=' + esc(x.value === null ? 'null' : x.value) + ' [' + esc(x.role) + '] ' + esc(x.note) + '</li>';
        }).join('') + '</ul></div>';
      }
      html += '</td>';
      html += '<td>' + esc(r.verification) + '</td>';
      html += '<td>' + esc(r.vintage_state) + '<div class="small mono">' + esc(r.vintage_id) + '</div></td>';
      html += '<td>' + (r.missing_reason ? '<b>' + esc(r.missing_reason) + '</b>' : '') +
        (r.unknown_fields.length ? '<div class="small"><b>unknown_fields</b><ul>' + r.unknown_fields.map(function(u){return '<li>' + esc(u.field) + ': ' + esc(u.reason) + '</li>';}).join('') + '</ul></div>' : '') +
        (r.payload_gaps.length ? '<div class="small"><b>payload_gaps</b><ul>' + r.payload_gaps.map(function(u){return '<li>' + esc(u.field) + ': ' + esc(u.reason) + '</li>';}).join('') + '</ul></div>' : '') +
        '</td>';
      html += '</tr>';
    });
    html += '</tbody></table></div>';
    document.getElementById('detail').innerHTML = html;
    var fst = document.getElementById('fst');
    if (fst) fst.onchange = function(){ filterStatus = fst.value; renderDetail(); };
    var fsr = document.getElementById('fsr');
    if (fsr) fsr.oninput = function(){ search = fsr.value; renderDetail(); };
  }
  function meta(k,v){ return '<div><span class="lbl">' + esc(k) + '</span><span class="mono">' + esc(v) + '</span></div>'; }
  function renderAll(){ renderSummary(); renderDetail(); }
  renderNav(); renderAll();
})();
</script>
</body>
</html>
"""


def render_preview_html(current_doc) -> str:
    data = json.dumps(current_doc, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))
    data = data.replace("</", "<\\/")
    return PREVIEW_HTML.replace("__DATA__", data)


# ───────────────────────────── 写 / 校验 ─────────────────────────────

def expected_files(built):
    out = {}
    for aid, a in built["artifacts"].items():
        out[a["derived_file"]] = dump_json(a["_derived_obj"])
        out[a["reconciliation_file"]] = dump_json(a["_recon_obj"])
    out["research/derived/current.json"] = built["current_text"]
    out["research/derived/confidence_preview.html"] = built["preview_text"]
    return out


def cmd_write() -> int:
    built = build_all()
    files = expected_files(built)
    for rel, text in sorted(files.items()):
        write_lf(os.path.join(ROOT, rel), text)
    sm = built["current"]["summary"]
    print("WROTE: %d files · artifacts=%d · rows=%d · COMPLETE=%d PARTIAL=%d UNKNOWN=%d · "
          "reconciliation=%s (mismatches=%d)"
          % (len(files), sm["artifact_count"], sm["rows_total"],
             sm["by_confidence_status"]["COMPLETE"],
             sm["by_confidence_status"]["PARTIAL"],
             sm["by_confidence_status"]["UNKNOWN"],
             sm["reconciliation_result"], sm["reconciliation_mismatches_total"]))
    if sm["reconciliation_mismatches_total"]:
        for aid, a in built["artifacts"].items():
            for m in a["reconciliation"]["mismatches"][:20]:
                print("MISMATCH: %s · %s · %s · payload=%r extracted=%r"
                      % (aid, m.get("row_key") or m.get("scope"), m.get("field"),
                         m.get("payload_value"), m.get("extracted_value")))
        return 1
    return 0


def cmd_check() -> int:
    built = build_all()
    files = expected_files(built)
    fails = []
    for rel, text in sorted(files.items()):
        path = os.path.join(ROOT, rel)
        expected = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
        if not expected.endswith(b"\n"):
            expected += b"\n"
        if not os.path.isfile(path):
            fails.append("缺文件：%s" % rel)
            continue
        with open(path, "rb") as fh:
            actual = fh.read()
        if actual != expected:
            fails.append("字节不一致：%s（期望 %d 字节 / 实际 %d 字节）"
                         % (rel, len(expected), len(actual)))
    # 检查多余/陈旧文件（同一 artifact 目录下不在期望清单中的文件）
    if os.path.isdir(CONF_DIR):
        expected_abs = {os.path.normpath(os.path.join(ROOT, r)) for r in files}
        for base, _dirs, names in os.walk(CONF_DIR):
            for n in sorted(names):
                p = os.path.normpath(os.path.join(base, n))
                if p not in expected_abs:
                    fails.append("陈旧/多余文件：%s" % posix_rel(p))
    sm = built["current"]["summary"]
    if sm["reconciliation_mismatches_total"]:
        fails.append("对账不一致 %d 项" % sm["reconciliation_mismatches_total"])
    if fails:
        for f in fails[:40]:
            print("FAIL: %s" % f)
        if len(fails) > 40:
            print("FAIL: …另有 %d 项" % (len(fails) - 40))
        return 1
    print("PASS: 行级可信度派生一致（%d 文件 · rows=%d · COMPLETE=%d PARTIAL=%d "
          "UNKNOWN=%d · 对账 PASS · 不一致 0）"
          % (len(files), sm["rows_total"],
             sm["by_confidence_status"]["COMPLETE"],
             sm["by_confidence_status"]["PARTIAL"],
             sm["by_confidence_status"]["UNKNOWN"]))
    return 0


def main(argv) -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    return cmd_write() if a.write else cmd_check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
