#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_theme_window_row_confidence_v0_1.py —— 月份轴主题窗口的 CMTR v1 聚合行级可信度。

背景：
  产品月份轴按「宏观主题 → 起始月窗口」分行，而既有逐窗口行级可信度
  （row_confidence_pattern_discovery_summary）只覆盖 pattern_discovery_summary 的 6 个
  top_windows（板块 / 概念级）→ 主题窗口展开后全是 UNKNOWN。

本脚本只做一件事：
  从已发布的 `research/current/pattern_discovery_v0_15.json#patterns[]` 中，
  仅对**经 CMTR v1 精确解析到某个宏观根主题**的板块窗口，按
  (macro_theme_id, month) 聚合，按年份**去重**，产出行级可信度 rows。

硬约束：
  - 映射只复用 `research/scripts/theme_taxonomy.py`（CMTR v1）；不新造主题↔板块对照表；
    不做名称模糊匹配；未解析 / 冲突 / 歧义板块不聚合（留在 coverage.unresolved_boards）。
  - 不改写 `pattern_discovery_v0_15.json` 或任何已发布产物字节。
  - 新产物由 `research/governance/publish.py` 发布到账本；vintage 继承
    `pattern_discovery_summary` 的 FROZEN_VINTAGE_LOST_INDIRECT（禁止 AVAILABLE）。
  - 行内不出现命中率 / 超额收益 / 代表股 / 概率点估计 / score / 买卖措辞。

用法：
  python research/scripts/build_theme_window_row_confidence_v0_1.py --write
  python research/scripts/build_theme_window_row_confidence_v0_1.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sqlite3
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
import theme_taxonomy  # noqa: E402
import extract_row_confidence_v0_1 as rc  # noqa: E402

ARTIFACT_ID = "row_confidence_theme_window"
LABEL = "v0_1"
SCHEMA = "threec-row-confidence-derived-v0_1"

PATTERN_REL = "research/current/pattern_discovery_v0_15.json"
SUMMARY_REL = "research/current/pattern_discovery_summary_v0_1.json"
DB_REL = "research/database/cycle_research.db"
CONTRACT_REL = "contracts/row_confidence_contract_v0_1.json"
MAPPING_REL = "contracts/artifact_vintage_mapping_v0_1.json"
TAXONOMY_SCRIPT_REL = "research/scripts/theme_taxonomy.py"

DERIVED_REL = "research/derived/theme_window_row_confidence/%s_v0_1.json" % ARTIFACT_ID
ANNOTATION_REL = "research/annotations/%s/v0_1.json" % ARTIFACT_ID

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


def load_taxonomy():
    db_abs = abs_path(DB_REL).replace("\\", "/")
    conn = sqlite3.connect("file:%s?mode=ro" % db_abs, uri=True)
    try:
        return theme_taxonomy.load(conn)
    finally:
        conn.close()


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


def build_rows_and_coverage(tax, pattern_doc, contract, source_vintage):
    patterns = pattern_doc.get("patterns") or []
    if not isinstance(patterns, list) or not patterns:
        raise SystemExit("FAIL: pattern_discovery_v0_15.json 缺 patterns[]")

    board_cache = {}
    groups = {}
    resolved_patterns = 0
    unresolved_patterns = 0
    pattern_status_counts = {}

    for p in patterns:
        board = str(p.get("board") or "")
        month = int(p.get("month"))
        pattern_id = str(p.get("pattern_id") or "")
        years = [str(y) for y in (p.get("years") or [])]
        n_years = p.get("n_years")
        if not board or not pattern_id or not (1 <= month <= 12):
            raise SystemExit("FAIL: patterns[] 行字段非法：%r" % p.get("pattern_id"))

        if board not in board_cache:
            board_cache[board] = tax.resolve_names([board])
        res = board_cache[board]
        status = str(res.get("status") or "UNKNOWN")
        pattern_status_counts[status] = pattern_status_counts.get(status, 0) + 1

        if status != "RESOLVED" or len(res.get("macro_theme_ids") or []) != 1:
            unresolved_patterns += 1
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
                "ruleset": theme_taxonomy.RULESET,
                "input_name": board,
                "status": status,
                "macro_theme_ids": list(res.get("macro_theme_ids") or []),
                "macro_theme_names": list(res.get("macro_theme_names") or []),
                "matched_names": list(res.get("matched_names") or []),
                "unmatched_names": list(res.get("unmatched_names") or []),
                "ambiguous_names": list(res.get("ambiguous_names") or []),
            },
        })

    pattern_sha, _ = file_sha_and_bytes(PATTERN_REL)
    summary_sha, _ = file_sha_and_bytes(SUMMARY_REL)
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
            }
            for x in plist
        ]
        source_pattern_ids = [x["pattern_id"] for x in plist]

        conclusion = {
            "theme_id": theme_id,
            "theme_name": theme_name,
            "month": month,
            "cmtr_ruleset": theme_taxonomy.RULESET,
            "cmtr_rule": (
                "板块名 → DB themes 表精确名称解析 → 沿 parent_theme_id 上溯至宏观根节点；"
                "只聚合 RESOLVED 且根唯一的板块；不做名称模糊匹配。"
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
            "CMTR v1（%s）把板块名按 DB themes 表精确解析到宏观根主题 %s（%s）；"
            "仅聚合本主题、本起始月（%d 月）经 CMTR RESOLVED 的板块窗口；"
            "参与板块 %d 个：%s；去重规则：各板块 years 取并集，n = 去重后的年份数"
            "（去重前各板块 n_years 之和 = %d，重复年份计数 %d 条已合并）；"
            "未解析 / 冲突 / 歧义板块不聚合，不按名称模糊匹配。"
            % (
                theme_taxonomy.RULESET,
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
            "label": "%s · %d 月窗口（CMTR 聚合）" % (theme_name, month),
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
            "source_ref": "%s#patterns[board∈CMTR→%s, month=%d]"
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
    for board in sorted(board_cache):
        res = board_cache[board]
        rec = {
            "board": board,
            "status": res.get("status"),
            "macro_theme_ids": list(res.get("macro_theme_ids") or []),
            "macro_theme_names": list(res.get("macro_theme_names") or []),
            "matched_names": list(res.get("matched_names") or []),
            "unmatched_names": list(res.get("unmatched_names") or []),
            "ambiguous_names": list(res.get("ambiguous_names") or []),
        }
        if res.get("status") == "RESOLVED" and len(res.get("macro_theme_ids") or []) == 1:
            resolved_boards.append(rec)
        else:
            unresolved_boards.append(rec)

    resolution_counts_by_status = {
        s: pattern_status_counts.get(s, 0) for s in theme_taxonomy.STATUSES
    }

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
        "cmtr_ruleset": theme_taxonomy.RULESET,
        "resolution_counts_by_status": resolution_counts_by_status,
        "covered_theme_month_count": len(rows),
        "covered_theme_count": len(themes),
        "themes": themes,
        "resolved_boards": resolved_boards,
        "unresolved_boards": unresolved_boards,
        "rows_missing_expected": [],
        "notes": [
            "只聚合经 CMTR v1 精确名称解析（DB themes 表 → 根）到单一宏观主题的板块窗口。",
            "同一 (宏观主题, 起始月) 下多个板块按年份去重：n = 去重后的年份数，不是各板块 n 之和。",
            "未解析 / 冲突 / 歧义板块保持不映射；不按名称模糊匹配、不新造主题↔板块对照表。",
            "上游 pattern_discovery_v0_15 属于 V1 冻结数据：来源 vintage 已丢失、不可逐字节复现。",
            "本产物只描述历史计数与参与板块，不输出命中率 / 超额收益 / 代表股 / 概率 / score / 买卖措辞。",
        ],
    }
    return rows, coverage, themes


def build_doc():
    pattern_doc = read_json(PATTERN_REL)
    summary_doc = read_json(SUMMARY_REL)
    contract = read_json(CONTRACT_REL)
    source_vintage = find_source_vintage_row()
    tax = load_taxonomy()

    pattern_sha, pattern_bytes = file_sha_and_bytes(PATTERN_REL)
    summary_sha, summary_bytes = file_sha_and_bytes(SUMMARY_REL)
    contract_sha, _ = file_sha_and_bytes(CONTRACT_REL)
    tax_script_sha, _ = file_sha_and_bytes(TAXONOMY_SCRIPT_REL)
    builder_sha, _ = file_sha_and_bytes(
        "research/scripts/build_theme_window_row_confidence_v0_1.py"
    )

    rows, coverage, _themes = build_rows_and_coverage(
        tax, pattern_doc, contract, source_vintage
    )

    taxonomy_snapshot_sha = hashlib.sha256(
        dump_json(tax.rows).encode("utf-8")
    ).hexdigest()

    # 账本里 pattern_discovery_summary 的 label 是 v0_1（它没有 artifact_version 字段）。
    summary_label = "v0_1"
    del summary_doc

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
        "builder": {
            "script": "research/scripts/build_theme_window_row_confidence_v0_1.py",
            "sha256": builder_sha,
        },
        "contract": {
            "path": CONTRACT_REL,
            "sha256": contract_sha,
        },
        "cmtr": {
            "ruleset": theme_taxonomy.RULESET,
            "implementation": TAXONOMY_SCRIPT_REL,
            "implementation_sha256": tax_script_sha,
            "db": DB_REL,
            "taxonomy_snapshot_sha256": taxonomy_snapshot_sha,
            "macro_theme_count": len(tax.macro_ids),
            "macro_themes": [
                {"theme_id": tid, "theme_name": tax.macro_names[tid]}
                for tid in sorted(tax.macro_ids)
            ],
            "rule": (
                "板块名 → DB themes 表精确解析 → 沿 parent_theme_id 上溯至宏观根节点；"
                "仅 RESOLVED 且根唯一才聚合；不做模糊匹配、不新造主题↔板块对照表。"
            ),
            "no_fuzzy_name_matching": True,
            "no_new_theme_board_mapping_table": True,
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
        "annotation_version": "v0_1",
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
        "builder": {
            "script": "research/scripts/build_theme_window_row_confidence_v0_1.py",
        },
        "claims": [
            {
                "id": "row-confidence-theme-window-v0_1",
                "layer": "HISTORICAL_DESCRIPTION",
                "evidence_refs": [DERIVED_REL],
            }
        ],
        "actor": "product-integration:row-confidence-theme-window",
        "notes": (
            "月份轴主题窗口行级可信度：只对经 CMTR v1 精确解析到宏观主题的板块窗口按 "
            "(theme_id, month) 聚合、按年份去重；未解析板块不聚合。vintage 继承 "
            "pattern_discovery_summary 的 FROZEN_VINTAGE_LOST_INDIRECT（源 V1 冻结、不可复现）。"
            "只读派生，不改源产物字节；经账本 publish 登记供产品按需懒加载。"
        ),
    }


def ledger_current_record():
    """从账本解析当前别名；未发布时返回 None。"""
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


def cmd_write() -> int:
    doc, counts = build_doc()
    ann = build_annotation(doc, counts)
    write_lf(DERIVED_REL, dump_json(doc))
    write_lf(ANNOTATION_REL, dump_json(ann))
    h = hashlib.sha256(dump_json(doc).encode("utf-8")).hexdigest()
    print(
        "WROTE: %s · rows=%d · COMPLETE=%d PARTIAL=%d UNKNOWN=%d · "
        "themes=%d · theme_month=%d · cmtr_boards=%d/%d · sha256=%s"
        % (
            DERIVED_REL,
            doc["row_count"],
            counts["COMPLETE"],
            counts["PARTIAL"],
            counts["UNKNOWN"],
            doc["coverage"]["covered_theme_count"],
            doc["coverage"]["covered_theme_month_count"],
            doc["coverage"]["distinct_boards_resolved"],
            doc["coverage"]["distinct_boards_total"],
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

    # 1) 暂存派生文件与注解必须与生成一致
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

    # 2) 必须已通过 publish 发布，账本 current 别名指向生成内容的 sha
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

    # 3) 源产物字节未被改写（与账本 v0_15 / v0_1 一致）
    try:
        gov_dir = os.path.join(ROOT, "research", "governance")
        if gov_dir not in sys.path:
            sys.path.insert(0, gov_dir)
        import ledger as L  # noqa: E402
        proj = L.replay(L.load_events(ROOT))
        for aid, label, rel in (
            ("pattern_discovery", "v0_15", PATTERN_REL),
            ("pattern_discovery_summary", "v0_1", SUMMARY_REL),
        ):
            v = (proj["artifacts"].get(aid, {}).get("versions") or {}).get(label)
            disk_sha, _ = file_sha_and_bytes(rel)
            if not v or v["sha256"] != disk_sha:
                fails.append("源产物 %s@%s 与账本不一致（禁止改写）：%s" % (aid, label, rel))
    except Exception as exc:  # noqa: BLE001
        fails.append("源产物账本核对失败：%s" % exc)

    # 4) 禁止 AVAILABLE
    if doc["data_vintage"]["vintage_state"] == "AVAILABLE":
        fails.append("data_vintage 不得为 AVAILABLE")

    if fails:
        for f in fails:
            print("FAIL: %s" % f)
        return 1
    print(
        "PASS: 主题窗口行级可信度一致（rows=%d · themes=%d · theme_month=%d · "
        "CMTR 解析板块 %d/%d · vintage=%s · sha256=%s）"
        % (
            doc["row_count"],
            doc["coverage"]["covered_theme_count"],
            doc["coverage"]["covered_theme_month_count"],
            doc["coverage"]["distinct_boards_resolved"],
            doc["coverage"]["distinct_boards_total"],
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
