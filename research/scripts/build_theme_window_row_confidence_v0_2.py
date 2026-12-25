#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_theme_window_row_confidence_v0_2.py —— 月份轴主题窗口的 CMTR v2 聚合行级可信度。

与 v0_1 的关系：
  v0_1（`build_theme_window_row_confidence_v0_1.py`）与 CMTR v1（`theme_taxonomy.py`）
  逐字节保留、继续可 `--check`。v0_2 **不修改** v0_1 的产物、脚本与账本别名。

本脚本只做一件事：
  用 CMTR v2（`theme_taxonomy_v2.py`）重跑同一份 `pattern_discovery_v0_15.json#patterns[]`
  的 (宏观主题, 起始月) 聚合：
    · 先走 CMTR v1（DB themes 精确同名）；
    · 再只应用 `board_theme_classification@v0_1` 中 `decision = EXACT` 的显式板块映射；
    · `NEEDS_REVIEW` / `EXCLUDE` 一律不映射，保持 UNKNOWN 并记录原因码；
    · 同一窗口内各参与板块 years 取并集，n = 去重后的年份数（不是 n_years 之和）。

硬约束：
  - 不做名称模糊匹配；不把宏观主题硬套板块指数；不把 NEEDS_REVIEW 当已确认。
  - 不改写任何已发布产物字节；新产物 `row_confidence_theme_window_v2@v0_2` 由
    `research/governance/publish.py` 发布到账本；vintage 继承 FROZEN_VINTAGE_LOST_INDIRECT。
  - 行内不出现命中率 / 超额收益 / 代表股 / 概率点估计 / score / 买卖措辞。

用法：
  python research/scripts/build_theme_window_row_confidence_v0_2.py --write
  python research/scripts/build_theme_window_row_confidence_v0_2.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
import theme_taxonomy  # noqa: E402
import theme_taxonomy_v2 as tt2  # noqa: E402
import extract_row_confidence_v0_1 as rc  # noqa: E402

SCRIPT_REL = "research/scripts/build_theme_window_row_confidence_v0_2.py"
ARTIFACT_ID = "row_confidence_theme_window_v2"
LABEL = "v0_2"
SCHEMA = "threec-row-confidence-derived-v0_1"

PATTERN_REL = "research/current/pattern_discovery_v0_15.json"
SUMMARY_REL = "research/current/pattern_discovery_summary_v0_1.json"
CLASSIFICATION_REL = tt2.CLASSIFICATION_REL
CLASSIFICATION_ARTIFACT_ID = "board_theme_classification"
CLASSIFICATION_LABEL = "v0_1"
CONTRACT_REL = "contracts/row_confidence_contract_v0_1.json"
MAPPING_REL = "contracts/artifact_vintage_mapping_v0_1.json"
V2_SCRIPT_REL = "research/scripts/theme_taxonomy_v2.py"
V1_SCRIPT_REL = "research/scripts/theme_taxonomy.py"

DERIVED_REL = "research/derived/theme_window_row_confidence/%s_v0_2.json" % ARTIFACT_ID
ANNOTATION_REL = "research/annotations/%s/v0_2.json" % ARTIFACT_ID

UNRESOLVED_REASON_CODES = ("NEEDS_REVIEW", "EXCLUDE", "UNCLASSIFIED")

FORBIDDEN_ROW_KEYS = {
    "hit_rate",
    "median_excess_pct",
    "excess_pct",
    "oos_hit_rate",
    "oos_median_excess_pct",
    "representative_stocks",
    "score",
    "probability",
    "prediction",
    "buy",
    "sell",
}


def abs_path(rel: str) -> str:
    return os.path.join(ROOT, rel.replace("/", os.sep))


def read_json(rel: str):
    with io.open(abs_path(rel), encoding="utf-8") as fh:
        return json.load(fh)


def dump_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def write_lf(rel: str, text: str) -> None:
    path = abs_path(rel)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    data = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    if not data.endswith(b"\n"):
        data += b"\n"
    with open(path, "wb") as fh:
        fh.write(data)


def file_sha_and_bytes(rel: str):
    with open(abs_path(rel), "rb") as fh:
        raw = fh.read()
    return hashlib.sha256(raw).hexdigest(), len(raw)


def sort_years(years):
    return sorted({str(y) for y in years}, key=lambda y: (int(y), y))


def find_source_vintage_row():
    mapping = read_json(MAPPING_REL)
    row = next(
        (r for r in mapping.get("rows") or []
         if r.get("product_key") == "pattern_discovery_summary"),
        None,
    )
    if not row:
        raise SystemExit("FAIL: artifact_vintage_mapping 缺 pattern_discovery_summary 绑定行")
    if row.get("vintage_state") != "FROZEN_VINTAGE_LOST_INDIRECT":
        raise SystemExit("FAIL: 源绑定不是 FROZEN_VINTAGE_LOST_INDIRECT：%r"
                         % row.get("vintage_state"))
    return row


def build_rows_and_coverage(tax, pattern_doc, contract, source_vintage, classification_doc):
    patterns = pattern_doc.get("patterns") or []
    if not isinstance(patterns, list) or not patterns:
        raise SystemExit("FAIL: pattern_discovery_v0_15.json 缺 patterns[]")

    board_cache = {}
    groups = {}
    resolved_patterns = 0
    unresolved_patterns = 0
    pattern_status_counts = {}
    pattern_reason_counts = {}

    for p in patterns:
        board = str(p.get("board") or "")
        month = int(p.get("month"))
        pattern_id = str(p.get("pattern_id") or "")
        years = [str(y) for y in (p.get("years") or [])]
        n_years = p.get("n_years")
        if not board or not pattern_id or not (1 <= month <= 12):
            raise SystemExit("FAIL: patterns[] 行字段非法：%r" % p.get("pattern_id"))

        if board not in board_cache:
            board_cache[board] = tax.resolve_board(board)
        res = board_cache[board]
        status = str(res.get("status") or "UNKNOWN")
        pattern_status_counts[status] = pattern_status_counts.get(status, 0) + 1

        if status != "RESOLVED" or len(res.get("macro_theme_ids") or []) != 1:
            unresolved_patterns += 1
            code = str(res.get("reason_code") or "UNKNOWN")
            pattern_reason_counts[code] = pattern_reason_counts.get(code, 0) + 1
            continue

        resolved_patterns += 1
        theme_id = res["macro_theme_ids"][0]
        theme_name = res["macro_theme_names"][0]
        key = (theme_id, month)
        groups.setdefault(key, {"theme_name": theme_name, "patterns": []})
        groups[key]["patterns"].append({
            "pattern_id": pattern_id,
            "board": board,
            "board_series": p.get("board_series"),
            "board_kind": p.get("kind"),
            "month": month,
            "n_years": n_years,
            "years": sort_years(years),
            "years_len_equals_n_years": (
                isinstance(n_years, int)
                and len(years) == n_years
                and len(set(years)) == n_years
            ),
            "cmtr_resolution": {
                "ruleset": tt2.RULESET,
                "input_name": board,
                "status": status,
                "resolution_source": res.get("resolution_source"),
                "matched_theme_node_id": res.get("matched_theme_node_id"),
                "macro_theme_ids": list(res.get("macro_theme_ids") or []),
                "macro_theme_names": list(res.get("macro_theme_names") or []),
                "matched_names": list(res.get("matched_names") or []),
                "unmatched_names": list(res.get("unmatched_names") or []),
                "ambiguous_names": list(res.get("ambiguous_names") or []),
            },
        })

    pattern_sha, _ = file_sha_and_bytes(PATTERN_REL)
    contract_sha, _ = file_sha_and_bytes(CONTRACT_REL)

    rows = []
    themes_index = {}
    for (theme_id, month) in sorted(groups.keys()):
        g = groups[(theme_id, month)]
        theme_name = g["theme_name"]
        plist = sorted(
            g["patterns"],
            key=lambda x: (str(x["board_series"] or ""), x["board"], x["pattern_id"]),
        )
        years_union = sort_years(y for x in plist for y in x["years"])
        n = len(years_union)
        sum_before = sum(int(x["n_years"]) for x in plist if isinstance(x["n_years"], int))
        all_ok = all(x["years_len_equals_n_years"] for x in plist)

        year_contributors = []
        for year in years_union:
            boards = sorted({x["board"] for x in plist if year in x["years"]})
            year_contributors.append({"year": year, "boards": boards})

        board_names = []
        for x in plist:
            if x["board"] not in board_names:
                board_names.append(x["board"])

        participating = [
            {
                "board": x["board"],
                "board_series": x["board_series"],
                "board_kind": x["board_kind"],
                "pattern_id": x["pattern_id"],
                "n_years": x["n_years"],
                "years": x["years"],
                "cmtr_resolution_source": x["cmtr_resolution"]["resolution_source"],
                "matched_theme_node_id": x["cmtr_resolution"]["matched_theme_node_id"],
            }
            for x in plist
        ]
        source_pattern_ids = [x["pattern_id"] for x in plist]

        conclusion = {
            "theme_id": theme_id,
            "theme_name": theme_name,
            "month": month,
            "cmtr_ruleset": tt2.RULESET,
            "cmtr_rule": (
                "CMTR v2 = CMTR v1（DB themes 精确同名 → 上溯宏观根）+ 仅应用显式分类表中 "
                "decision=EXACT 的板块映射；NEEDS_REVIEW / EXCLUDE 不映射、保持 UNKNOWN；"
                "不做名称模糊匹配、不把宏观主题硬套板块指数。"
            ),
            "participating_board_count": len(participating),
            "participating_board_names": board_names,
            "participating_boards": participating,
            "n_years_after_dedup": n,
            "sum_board_n_years_before_dedup": sum_before,
            "duplicate_year_occurrences_removed": sum_before - n,
            "years": years_union,
            "year_contributors": year_contributors,
            "dedup_rule": (
                "同一 (宏观主题, 起始月) 下各参与板块的 years 取并集；"
                "n = 去重后的年份数，不是各板块 n_years 之和。"
            ),
            "source_pattern_ids": source_pattern_ids,
            "source_vintage_lost": True,
            "source_vintage_state": source_vintage["vintage_state"],
        }

        denominator_definition = (
            "CMTR v2（%s）先按 DB themes 表精确同名解析、再只应用 board_theme_classification@v0_1 "
            "的 EXACT 板块映射，把板块解析到宏观根主题 %s（%s）；"
            "仅聚合本主题、本起始月（%d 月）经 CMTR v2 RESOLVED 的板块窗口；"
            "参与板块 %d 个：%s；去重规则：各板块 years 取并集，n = 去重后的年份数"
            "（去重前各板块 n_years 之和 = %d，重复年份计数 %d 条已合并）；"
            "NEEDS_REVIEW / EXCLUDE 板块不聚合；不按名称模糊匹配。"
            % (
                tt2.RULESET,
                theme_name,
                theme_id,
                month,
                len(participating),
                "、".join(board_names),
                sum_before,
                sum_before - n,
            )
        )

        row = {
            "row_key": {
                "kind": "theme_window",
                "theme_id": theme_id,
                "theme_name": theme_name,
                "month": month,
            },
            "artifact_id": ARTIFACT_ID,
            "label": "%s · %d 月窗口（CMTR v2 聚合）" % (theme_name, month),
            "sha256": pattern_sha,
            "layer": "HISTORICAL_DESCRIPTION",
            "verification": "PROVISIONAL",
            "n": n,
            "comparable_n": n if all_ok else None,
            "denominator_definition": denominator_definition,
            "denominator_status": "DERIVED_FROM_PAYLOAD_FIELDS",
            "exclusions": None,
            "uncertainty": None,
            "non_denominator_counts": [
                {
                    "field": "ThemeAnnualRow.comparableYears",
                    "value": None,
                    "role": "NOT_DENOMINATOR",
                    "note": "Product 侧覆盖年份数；不是 Research 聚合行的分母",
                },
                {
                    "field": "sum_board_n_years_before_dedup",
                    "value": sum_before,
                    "role": "NOT_DENOMINATOR",
                    "note": "去重前各参与板块 n_years 之和；不是分母（本行 n 是去重后的年份数）",
                },
                {
                    "field": "duplicate_year_occurrences_removed",
                    "value": sum_before - n,
                    "role": "NOT_DENOMINATOR",
                    "note": "并集去重时合并掉的重复年份计数；不是分母",
                },
                {
                    "field": "participating_board_count",
                    "value": len(participating),
                    "role": "NOT_DENOMINATOR",
                    "note": "参与聚合的板块数（计数事实，不是分母）",
                },
            ],
            "vintage_id": source_vintage["vintage_id"],
            "vintage_state": source_vintage["vintage_state"],
            "reproducibility": "IRREPRODUCIBLE_FROZEN",
            "confidence_status": "PARTIAL",
            "missing_reason": None,
            "unknown_fields": [
                {
                    "field": "exclusions",
                    "reason": "SOURCE_PATTERNS_LIST_INCLUDED_YEARS_ONLY_EXCLUDED_YEARS_NOT_ENUMERATED",
                },
                {
                    "field": "uncertainty",
                    "reason": "THIS_ROW_IS_A_COUNT_DESCRIPTION_NOT_A_PROPORTION",
                },
            ],
            "payload_gaps": [],
            "conclusion": conclusion,
            "source_ref": "%s#patterns[board∈CMTR_v2→%s, month=%d]"
                          % (PATTERN_REL, theme_id, month),
        }
        if not all_ok:
            row["payload_gaps"].append({
                "field": "years",
                "reason": "YEARS_LEN_MISMATCH_N_YEARS",
            })
        if row["payload_gaps"]:
            row["confidence_status"] = "PARTIAL"

        errs = rc.validate_row_contract(row, contract)
        if errs:
            raise SystemExit("FAIL: 主题窗口行不符合契约 %s：%s"
                             % (row["row_key"], "；".join(errs)))
        bad_keys = sorted(k for k in FORBIDDEN_ROW_KEYS
                          if k in json.dumps(conclusion, ensure_ascii=False).lower())
        if bad_keys:
            raise SystemExit("FAIL: 主题窗口行含禁止字段：%s" % bad_keys)

        rows.append(row)
        t = themes_index.setdefault(theme_id, {
            "theme_id": theme_id,
            "theme_name": theme_name,
            "months": [],
            "row_count": 0,
        })
        t["months"].append(month)
        t["row_count"] += 1

    themes = []
    for theme_id in sorted(themes_index):
        t = themes_index[theme_id]
        t["months"] = sorted(set(t["months"]))
        themes.append(t)

    unresolved_boards = []
    resolved_boards = []
    board_reason_counts = {}
    board_source_counts = {}
    for board in sorted(board_cache):
        res = board_cache[board]
        is_resolved = (res.get("status") == "RESOLVED"
                       and len(res.get("macro_theme_ids") or []) == 1)
        if is_resolved:
            src = str(res.get("resolution_source") or "UNKNOWN")
            board_source_counts[src] = board_source_counts.get(src, 0) + 1
            resolved_boards.append({
                "board": board,
                "status": res.get("status"),
                "resolution_source": src,
                "matched_theme_node_id": res.get("matched_theme_node_id"),
                "macro_theme_ids": list(res.get("macro_theme_ids") or []),
                "macro_theme_names": list(res.get("macro_theme_names") or []),
                "matched_names": list(res.get("matched_names") or []),
                "unmatched_names": list(res.get("unmatched_names") or []),
                "ambiguous_names": list(res.get("ambiguous_names") or []),
            })
        else:
            code = str(res.get("reason_code") or "UNKNOWN")
            board_reason_counts[code] = board_reason_counts.get(code, 0) + 1
            unresolved_boards.append({
                "board": board,
                "status": res.get("status"),
                "resolution_source": res.get("resolution_source"),
                "reason_code": code,
                "macro_theme_ids": list(res.get("macro_theme_ids") or []),
                "macro_theme_names": list(res.get("macro_theme_names") or []),
                "matched_names": list(res.get("matched_names") or []),
                "unmatched_names": list(res.get("unmatched_names") or []),
                "ambiguous_names": list(res.get("ambiguous_names") or []),
                "suggested_macro_theme_id": res.get("suggested_macro_theme_id"),
                "suggested_macro_theme_name": res.get("suggested_macro_theme_name"),
                "basis": res.get("basis"),
            })

    resolution_counts_by_status = {
        s: pattern_status_counts.get(s, 0) for s in tt2.STATUSES
    }
    cls_counts = classification_doc.get("counts") or {}

    coverage = {
        "source": PATTERN_REL,
        "source_artifact_version": pattern_doc.get("artifact_version"),
        "source_as_of": pattern_doc.get("as_of"),
        "patterns_in_payload": len(patterns),
        "patterns_resolved_by_cmtr": resolved_patterns,
        "patterns_unresolved": unresolved_patterns,
        "pit_only_patterns_excluded": len(pattern_doc.get("pit_only_patterns") or []),
        "patterns_scope_note": (
            "仅聚合 patterns[]（历史等级达标 / 曾进入逐窗口来源的板块窗口）；"
            "pit_only_patterns 不纳入聚合。"
        ),
        "distinct_boards_total": len(board_cache),
        "distinct_boards_resolved": len(resolved_boards),
        "distinct_boards_unresolved": len(unresolved_boards),
        "cmtr_ruleset": tt2.RULESET,
        "cmtr_version": tt2.VERSION,
        "cmtr_v1_ruleset": tt2.V1_RULESET,
        "cmtr_exact_mapping_enabled": True,
        "classification_artifact": {
            "artifact_id": CLASSIFICATION_ARTIFACT_ID,
            "label": CLASSIFICATION_LABEL,
            "schema": classification_doc.get("schema"),
            "counts": {
                "classified_total": cls_counts.get("classified_total"),
                "EXACT": cls_counts.get("EXACT"),
                "NEEDS_REVIEW": cls_counts.get("NEEDS_REVIEW"),
                "EXCLUDE": cls_counts.get("EXCLUDE"),
            },
        },
        "resolution_counts_by_status": resolution_counts_by_status,
        "board_resolution_source_counts": dict(sorted(board_source_counts.items())),
        "board_unresolved_reason_counts": dict(sorted(board_reason_counts.items())),
        "pattern_unresolved_reason_counts": dict(sorted(pattern_reason_counts.items())),
        "covered_theme_month_count": len(rows),
        "covered_theme_count": len(themes),
        "themes": themes,
        "resolved_boards": resolved_boards,
        "unresolved_boards": unresolved_boards,
        "rows_missing_expected": [],
        "notes": [
            "CMTR v2 = CMTR v1 + 仅应用 board_theme_classification@v0_1 的 EXACT 板块映射。",
            "NEEDS_REVIEW / EXCLUDE 一律不映射，保持 UNKNOWN 并带原因码；不做名称模糊匹配。",
            "同一 (宏观主题, 起始月) 下多个板块按年份去重：n = 去重后的年份数，不是各板块 n 之和。",
            "只应用 EXACT，不为提高覆盖率把 NEEDS_REVIEW / EXCLUDE 映射上；不把宏观主题硬套板块指数。",
            "上游 pattern_discovery_v0_15 属于 V1 冻结数据：来源 vintage 已丢失、不可逐字节复现。",
            "本产物只描述历史计数与参与板块，不输出命中率 / 超额收益 / 代表股 / 概率 / score / 买卖措辞。",
        ],
    }
    return rows, coverage, themes


def build_doc():
    pattern_doc = read_json(PATTERN_REL)
    contract = read_json(CONTRACT_REL)
    classification_doc = read_json(CLASSIFICATION_REL)
    source_vintage = find_source_vintage_row()
    tax = tt2.load(classification_doc)

    pattern_sha, pattern_bytes = file_sha_and_bytes(PATTERN_REL)
    summary_sha, summary_bytes = file_sha_and_bytes(SUMMARY_REL)
    contract_sha, _ = file_sha_and_bytes(CONTRACT_REL)
    v1_script_sha, _ = file_sha_and_bytes(V1_SCRIPT_REL)
    v2_script_sha, _ = file_sha_and_bytes(V2_SCRIPT_REL)
    builder_sha, _ = file_sha_and_bytes(SCRIPT_REL)
    cls_sha, cls_bytes = file_sha_and_bytes(CLASSIFICATION_REL)
    if v1_script_sha != tt2.V1_IMPLEMENTATION_SHA256:
        raise SystemExit("FAIL: CMTR v1 实现文件字节已变化（旧 v1 行为必须逐字节保留）")

    rows, coverage, _themes = build_rows_and_coverage(
        tax, pattern_doc, contract, source_vintage, classification_doc
    )

    taxonomy_snapshot_sha = hashlib.sha256(
        dump_json(tax.v1.rows).encode("utf-8")
    ).hexdigest()

    summary_label = "v0_1"

    data_vintage = {
        "vintage_id": source_vintage["vintage_id"],
        "vintage_state": source_vintage["vintage_state"],
        "vintage_availability": "LOST_IRREPRODUCIBLE",
        "reproducibility": "IRREPRODUCIBLE_FROZEN",
        "source_artifact": SUMMARY_REL,
        "source_sha256": summary_sha,
        "aggregation_source_artifact": PATTERN_REL,
        "aggregation_source_sha256": pattern_sha,
        "reads_history_scan_db": source_vintage["reads_history_scan_db"],
        "indirect_sources": list(source_vintage["indirect_sources"]),
        "sidecar_bound": False,
        "ui_status": source_vintage["ui_status"],
        "decision_basis": source_vintage["decision_basis"],
        "binding_rule": (
            "继承 pattern_discovery_summary 的 V1 冻结绑定（FROZEN_VINTAGE_LOST_INDIRECT）；"
            "窗口来源为 pattern_discovery_v0_15.json（V1 冻结，vintage 已丢失、不可复现）。"
        ),
        "source_vintage_lost": True,
    }
    if data_vintage["vintage_state"] == "AVAILABLE":
        raise SystemExit("FAIL: 新产物不得标 AVAILABLE")

    counts = {"COMPLETE": 0, "PARTIAL": 0, "UNKNOWN": 0}
    for r in rows:
        counts[r["confidence_status"]] += 1

    doc = {
        "schema": SCHEMA,
        "artifact_id": ARTIFACT_ID,
        "label": LABEL,
        "source_artifact": {
            "path": SUMMARY_REL,
            "sha256": summary_sha,
            "bytes": summary_bytes,
            "label": summary_label,
            "role": "vintage_binding_parent",
        },
        "aggregation_source": {
            "path": PATTERN_REL,
            "sha256": pattern_sha,
            "bytes": pattern_bytes,
            "ledger_artifact_id": "pattern_discovery",
            "ledger_label": "v0_15",
            "role": "window_rows (patterns[])",
        },
        "classification_source": {
            "path": CLASSIFICATION_REL,
            "sha256": cls_sha,
            "bytes": cls_bytes,
            "ledger_artifact_id": CLASSIFICATION_ARTIFACT_ID,
            "ledger_label": CLASSIFICATION_LABEL,
            "role": "cmtr_v2_exact_board_map",
            "summary": {
                "classified_total": (classification_doc.get("counts") or {}).get("classified_total"),
                "EXACT": (classification_doc.get("counts") or {}).get("EXACT"),
                "NEEDS_REVIEW": (classification_doc.get("counts") or {}).get("NEEDS_REVIEW"),
                "EXCLUDE": (classification_doc.get("counts") or {}).get("EXCLUDE"),
                "prohibitions": list(classification_doc.get("prohibitions") or []),
            },
        },
        "builder": {
            "script": SCRIPT_REL,
            "sha256": builder_sha,
        },
        "contract": {
            "path": CONTRACT_REL,
            "sha256": contract_sha,
        },
        "cmtr": {
            "ruleset": tt2.RULESET,
            "version": tt2.VERSION,
            "implementation": V2_SCRIPT_REL,
            "implementation_sha256": v2_script_sha,
            "v1_ruleset": tt2.V1_RULESET,
            "v1_implementation": V1_SCRIPT_REL,
            "v1_implementation_sha256": v1_script_sha,
            "classification_artifact": "%s@%s" % (CLASSIFICATION_ARTIFACT_ID, CLASSIFICATION_LABEL),
            "classification_sha256": cls_sha,
            "exact_board_map_count": len(tax.exact_map),
            "db": tt2.DB_REL,
            "taxonomy_snapshot_sha256": taxonomy_snapshot_sha,
            "macro_theme_count": len(tax.v1.macro_ids),
            "macro_themes": [
                {"theme_id": tid, "theme_name": tax.v1.macro_names[tid]}
                for tid in sorted(tax.v1.macro_ids)
            ],
            "rule": (
                "CMTR v2 = CMTR v1（DB themes 精确同名 → 上溯宏观根）+ 显式人工分类表中"
                "仅 decision=EXACT 的板块映射；NEEDS_REVIEW / EXCLUDE 一律不映射并带原因码；"
                "不做名称模糊匹配、不把宏观主题硬套板块指数。"
            ),
            "no_fuzzy_name_matching": True,
            "exact_board_map_only": True,
            "needs_review_mapped": False,
            "exclude_mapped": False,
            "no_new_theme_board_mapping_table": False,
        },
        "layer": "HISTORICAL_DESCRIPTION",
        "data_vintage": data_vintage,
        "row_count": len(rows),
        "coverage": coverage,
        "rows": rows,
    }
    return doc, counts


def build_annotation(doc, counts):
    return {
        "annotation_version": "v0_2",
        "artifact_id": ARTIFACT_ID,
        "label": LABEL,
        "owner": "research-owner",
        "family": ARTIFACT_ID,
        "kind": "DERIVED_ROW_CONFIDENCE",
        "layer": "HISTORICAL_DESCRIPTION",
        "inputs_declared": [
            {
                "artifact_id": "pattern_discovery",
                "label": "v0_15",
                "sha256": doc["aggregation_source"]["sha256"],
                "role": "window_rows_source",
            },
            {
                "artifact_id": "pattern_discovery_summary",
                "label": "v0_1",
                "sha256": doc["source_artifact"]["sha256"],
                "role": "vintage_binding_parent",
            },
            {
                "artifact_id": CLASSIFICATION_ARTIFACT_ID,
                "label": CLASSIFICATION_LABEL,
                "sha256": doc["classification_source"]["sha256"],
                "role": "cmtr_v2_exact_board_map",
            },
        ],
        "reproducibility": "IRREPRODUCIBLE_FROZEN",
        "verification": "PROVISIONAL",
        "data_vintage": doc["data_vintage"]["vintage_id"],
        "vintage_state": doc["data_vintage"]["vintage_state"],
        "embedded_version": None,
        "confidence": {
            "layer": "HISTORICAL_DESCRIPTION",
            "rows": doc["row_count"],
            "COMPLETE": counts["COMPLETE"],
            "PARTIAL": counts["PARTIAL"],
            "UNKNOWN": counts["UNKNOWN"],
        },
        "builder": {"script": SCRIPT_REL},
        "claims": [
            {
                "id": "row-confidence-theme-window-cmtr2-v0_2",
                "layer": "HISTORICAL_DESCRIPTION",
                "evidence_refs": [DERIVED_REL],
            }
        ],
        "actor": "product-integration:row-confidence-theme-window",
        "notes": (
            "月份轴主题窗口行级可信度（CMTR v2）：在 CMTR v1 精确同名解析之上，仅应用 "
            "board_theme_classification@v0_1 中 decision=EXACT 的板块映射（15 条），按 "
            "(theme_id, month) 聚合、按年份去重；NEEDS_REVIEW / EXCLUDE 一律不映射并保留原因码；"
            "不做名称模糊匹配。vintage 继承 pattern_discovery_summary 的 "
            "FROZEN_VINTAGE_LOST_INDIRECT（源 V1 冻结、不可复现）。只读派生，不改源产物字节。"
        ),
    }


def ledger_current_record():
    gov_dir = os.path.join(ROOT, "research", "governance")
    if gov_dir not in sys.path:
        sys.path.insert(0, gov_dir)
    import ledger as L  # noqa: E402
    proj = L.replay(L.load_events(ROOT))
    res = L.resolve_alias(proj, ARTIFACT_ID, "current")
    if not res:
        return None
    return {
        "path": res["path"],
        "sha256": res["sha256"],
        "label": res["label"],
    }


def ledger_version_record(artifact_id, label):
    gov_dir = os.path.join(ROOT, "research", "governance")
    if gov_dir not in sys.path:
        sys.path.insert(0, gov_dir)
    import ledger as L  # noqa: E402
    proj = L.replay(L.load_events(ROOT))
    v = (proj["artifacts"].get(artifact_id, {}).get("versions") or {}).get(label)
    return v


def cmd_write() -> int:
    doc, counts = build_doc()
    ann = build_annotation(doc, counts)
    write_lf(DERIVED_REL, dump_json(doc))
    write_lf(ANNOTATION_REL, dump_json(ann))
    h = hashlib.sha256(dump_json(doc).encode("utf-8")).hexdigest()
    cov = doc["coverage"]
    print(
        "WROTE: %s · rows=%d · COMPLETE=%d PARTIAL=%d UNKNOWN=%d · "
        "themes=%d · theme_month=%d · CMTR v2 板块 %d/%d · sha256=%s"
        % (
            DERIVED_REL,
            doc["row_count"],
            counts["COMPLETE"],
            counts["PARTIAL"],
            counts["UNKNOWN"],
            cov["covered_theme_count"],
            cov["covered_theme_month_count"],
            cov["distinct_boards_resolved"],
            cov["distinct_boards_total"],
            h,
        )
    )
    return 0


def cmd_check() -> int:
    doc, counts = build_doc()
    ann = build_annotation(doc, counts)
    text = dump_json(doc)
    expected = text.encode("utf-8")
    sha = hashlib.sha256(expected).hexdigest()
    fails = []

    for rel, want_text in ((DERIVED_REL, text), (ANNOTATION_REL, dump_json(ann))):
        path = abs_path(rel)
        if not os.path.isfile(path):
            fails.append("缺文件：%s（先 --write）" % rel)
            continue
        with open(path, "rb") as fh:
            got = fh.read()
        want = want_text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
        if not want.endswith(b"\n"):
            want += b"\n"
        if got != want:
            fails.append("暂存文件字节不一致：%s（请重跑 --write）" % rel)

    rec = ledger_current_record()
    if not rec:
        fails.append("账本中未找到 %s@current（需先 publish）" % ARTIFACT_ID)
    else:
        if rec["sha256"] != sha:
            fails.append("账本 current sha=%s ≠ 生成内容 sha=%s（产物已漂移）"
                         % (rec["sha256"], sha))
        pub_path = abs_path(rec["path"])
        if not os.path.isfile(pub_path):
            fails.append("账本指向的已发布文件不存在：%s" % rec["path"])
        else:
            with open(pub_path, "rb") as fh:
                if fh.read() != expected:
                    fails.append("已发布产物字节与生成内容不一致：%s" % rec["path"])

    # 源产物与分类产物字节未被改写
    try:
        proj_checks = (
            ("pattern_discovery", "v0_15", PATTERN_REL),
            ("pattern_discovery_summary", "v0_1", SUMMARY_REL),
            (CLASSIFICATION_ARTIFACT_ID, CLASSIFICATION_LABEL, CLASSIFICATION_REL),
        )
        for aid, label, rel in proj_checks:
            v = ledger_version_record(aid, label)
            disk_sha, _ = file_sha_and_bytes(rel)
            if not v or v["sha256"] != disk_sha:
                fails.append("源/分类产物 %s@%s 与账本不一致（禁止改写）：%s"
                             % (aid, label, rel))
    except Exception as exc:  # noqa: BLE001
        fails.append("源产物账本核对失败：%s" % exc)

    # CMTR v1 实现逐字节保留
    v1_sha, _ = file_sha_and_bytes(V1_SCRIPT_REL)
    if v1_sha != tt2.V1_IMPLEMENTATION_SHA256:
        fails.append("CMTR v1 实现文件字节已变化：%s" % v1_sha)

    # 非 EXACT 映射守卫
    cls = read_json(CLASSIFICATION_REL)
    non_exact = {e["board"] for e in (cls.get("entries") or [])
                 if e.get("decision") != "EXACT"}
    for e in doc["coverage"]["resolved_boards"]:
        if e["board"] in non_exact:
            fails.append("非 EXACT 板块被错误聚合：%s" % e["board"])

    if doc["data_vintage"]["vintage_state"] == "AVAILABLE":
        fails.append("data_vintage 不得为 AVAILABLE")

    if fails:
        for f in fails:
            print("FAIL: %s" % f)
        return 1
    cov = doc["coverage"]
    print(
        "PASS: 主题窗口行级可信度 CMTR v2 一致（rows=%d · themes=%d · theme_month=%d · "
        "CMTR v2 板块 %d/%d · vintage=%s · sha256=%s）"
        % (
            doc["row_count"],
            cov["covered_theme_count"],
            cov["covered_theme_month_count"],
            cov["distinct_boards_resolved"],
            cov["distinct_boards_total"],
            doc["data_vintage"]["vintage_state"],
            sha,
        )
    )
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
