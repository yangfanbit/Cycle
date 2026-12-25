#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""theme_taxonomy_v2.py —— Canonical Macro Theme Resolution v2（CMTR v2）。

## 与 CMTR v1 的关系（不得混淆）

- **CMTR v1**：`research/scripts/theme_taxonomy.py`，`RULESET = canonical-macro-theme-resolution-1`。
  唯一规则 = 名称在 DB `themes` 表中**精确同名** → 沿 `parent_theme_id` 上溯至根。
  本模块**不修改** v1 的任何实现/行为；v1 文件逐字节保留（sha256 由 `--check` 校验）。
- **CMTR v2**（本模块）：`RULESET = canonical-macro-theme-resolution-2`。
  先执行 CMTR v1；仅当 v1 返回 `UNRESOLVED_NAME` 时，查**显式人工分类表**
  `research/derived/board_theme_classification/board_theme_classification_v0_1.json`
  （经账本发布为 `board_theme_classification@v0_1`）：
    · 只应用 `decision = EXACT` 的条目 → 映射到该条目声明的宏观根（并记录匹配的 DB theme 节点）；
    · `NEEDS_REVIEW` / `EXCLUDE` **一律不映射**，保持 `UNRESOLVED_NAME` 并带 `reason_code`；
    · 分类表中不存在的名称 → `reason_code = UNCLASSIFIED`（不猜）。

## 硬约束

- 不做名称模糊匹配（无编辑距离 / 包含关系 / 同义词 / 拼音 / LLM 猜配逻辑）；
  v2 新增的映射只能来自显式分类表的 `exact_board_map`。
- 不新造 DB taxonomy 行；不修改 `themes` 表 / schema。
- 只读；输出确定性字段。

用法：
  python research/scripts/theme_taxonomy_v2.py --check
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

RULESET = "canonical-macro-theme-resolution-2"
VERSION = "v2"
V1_RULESET = theme_taxonomy.RULESET
V1_SCRIPT_REL = "research/scripts/theme_taxonomy.py"
# v1 唯一实现的字节指纹（--check 校验 v1 未被就地改动）
V1_IMPLEMENTATION_SHA256 = (
    "3ce61564156db9c9ecd99a671e2044a8c05c9edab9285ff0174f23839570c720"
)

DB_REL = "research/database/cycle_research.db"
CLASSIFICATION_REL = (
    "research/derived/board_theme_classification/board_theme_classification_v0_1.json"
)
CLASSIFICATION_ARTIFACT = "board_theme_classification@v0_1"

STATUSES = theme_taxonomy.STATUSES


def abs_path(rel: str) -> str:
    return os.path.join(ROOT, rel.replace("/", os.sep))


def read_json(rel: str):
    with io.open(abs_path(rel), encoding="utf-8") as fh:
        return json.load(fh)


def file_sha(rel: str) -> str:
    with open(abs_path(rel), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def load_v1_taxonomy():
    db_abs = abs_path(DB_REL).replace("\\", "/")
    conn = sqlite3.connect("file:%s?mode=ro" % db_abs, uri=True)
    try:
        return theme_taxonomy.load(conn)
    finally:
        conn.close()


class TaxonomyV2:
    """CMTR v1 + 显式 EXACT 板块映射表（只读内存视图）。"""

    def __init__(self, v1, classification_doc):
        self.v1 = v1
        self.classification = classification_doc or {}
        self.exact_map = dict(self.classification.get("exact_board_map") or {})
        self.entries = {
            e["board"]: e for e in (self.classification.get("entries") or [])
        }
        # 仅保留合法 EXACT 条目（构建时已校验；这里再次防御，非法条目视为未映射）
        self._exact = {}
        for board, m in self.exact_map.items():
            root = m.get("theme_id")
            node = m.get("matched_theme_node_id")
            e = self.entries.get(board)
            if (not e or e.get("decision") != "EXACT"
                    or root not in self.v1.macro_ids
                    or node not in self.v1.root_of
                    or self.v1.root_of[node] != root):
                continue
            self._exact[board] = m

    def _v1_result(self, res, board):
        out = dict(res)
        out.update({
            "ruleset": RULESET,
            "v1_ruleset": V1_RULESET,
            "resolution_source": "CMTR_V1_EXACT",
            "reason_code": None,
            "v2_applied": False,
            "input_name": board,
            "matched_theme_node_id": (
                self.v1.by_name.get(board) if res.get("status") == "RESOLVED" else None
            ),
        })
        if out["matched_theme_node_id"]:
            out["matched_theme_node_name"] = self.v1.name_of.get(
                out["matched_theme_node_id"])
        return out

    def resolve_board(self, board):
        """按 CMTR v2 解析单个板块名 → 结构化结果（含 reason_code）。"""
        res = self.v1.resolve_names([board])
        if res["status"] == "RESOLVED" and len(res["macro_theme_ids"]) == 1:
            return self._v1_result(res, board)

        entry = self.entries.get(board)
        if entry and entry.get("decision") == "EXACT" and board in self._exact:
            m = self._exact[board]
            root = m["theme_id"]
            return {
                "macro_theme_ids": [root],
                "macro_theme_names": [self.v1.macro_names[root]],
                "status": "RESOLVED",
                "matched_names": [board],
                "unmatched_names": [],
                "ambiguous_names": [],
                "has_taxonomy_gap": False,
                "ruleset": RULESET,
                "v1_ruleset": V1_RULESET,
                "resolution_source": "CMTR_V2_EXACT_BOARD_MAP",
                "reason_code": None,
                "v2_applied": True,
                "input_name": board,
                "matched_theme_node_id": m.get("matched_theme_node_id"),
                "matched_theme_node_name": m.get("matched_theme_node_name"),
                "basis": m.get("basis"),
            }

        if entry:
            reason = entry.get("decision") or "UNCLASSIFIED"
            return {
                "macro_theme_ids": [],
                "macro_theme_names": [],
                "status": "UNRESOLVED_NAME",
                "matched_names": [],
                "unmatched_names": [board],
                "ambiguous_names": list(res.get("ambiguous_names") or []),
                "has_taxonomy_gap": False,
                "ruleset": RULESET,
                "v1_ruleset": V1_RULESET,
                "resolution_source": "NOT_MAPPED_BY_CMTR_V2",
                "reason_code": reason,
                "v2_applied": False,
                "v1_status": res.get("status"),
                "input_name": board,
                "basis": entry.get("basis"),
                "suggested_macro_theme_id": entry.get("target_macro_theme_id"),
                "suggested_macro_theme_name": entry.get("target_macro_theme_name"),
            }

        return {
            "macro_theme_ids": [],
            "macro_theme_names": [],
            "status": "UNRESOLVED_NAME",
            "matched_names": [],
            "unmatched_names": [board] if board else [],
            "ambiguous_names": list(res.get("ambiguous_names") or []),
            "has_taxonomy_gap": False,
            "ruleset": RULESET,
            "v1_ruleset": V1_RULESET,
            "resolution_source": "NOT_MAPPED_BY_CMTR_V2",
            "reason_code": "UNCLASSIFIED",
            "v2_applied": False,
            "v1_status": res.get("status"),
            "input_name": board,
        }

    def resolve_names(self, names):
        """解析一组名称（多名称聚合规则与 v1 同形，但保留逐名称原因码）。"""
        roots = set()
        matched = []
        unmatched = []
        ambiguous = []
        per_name = []
        for nm in names or []:
            if nm is None:
                continue
            r = self.resolve_board(nm)
            per_name.append({
                "name": nm,
                "status": r["status"],
                "reason_code": r.get("reason_code"),
                "resolution_source": r.get("resolution_source"),
                "macro_theme_ids": list(r.get("macro_theme_ids") or []),
            })
            if r["status"] == "RESOLVED" and len(r.get("macro_theme_ids") or []) == 1:
                matched.append(nm)
                roots.add(r["macro_theme_ids"][0])
            elif r.get("ambiguous_names"):
                ambiguous.append(nm)
            else:
                unmatched.append(nm)

        n = len(roots)
        if n == 1:
            status = "RESOLVED"
        elif n >= 2:
            status = "CONFLICT"
        elif unmatched or ambiguous:
            status = "UNRESOLVED_NAME"
        else:
            status = "NO_THEME"

        reasons = sorted({
            p["reason_code"] for p in per_name
            if p["status"] != "RESOLVED" and p.get("reason_code")
        })
        return {
            "macro_theme_ids": sorted(roots),
            "macro_theme_names": sorted(self.v1.macro_names.get(r, r) for r in roots),
            "status": status,
            "matched_names": sorted(set(matched)),
            "unmatched_names": sorted(set(unmatched)),
            "ambiguous_names": sorted(set(ambiguous)),
            "has_taxonomy_gap": bool(n >= 1 and (unmatched or ambiguous)),
            "ruleset": RULESET,
            "v1_ruleset": V1_RULESET,
            "reason_code": reasons[0] if len(reasons) == 1 else (reasons or None),
            "per_name": per_name,
        }


def load(classification_doc=None):
    """装载 CMTR v2（v1 taxonomy 从 DB 只读装载 + 分类表显式 EXACT 映射）。"""
    v1 = load_v1_taxonomy()
    if classification_doc is None:
        classification_doc = read_json(CLASSIFICATION_REL)
    return TaxonomyV2(v1, classification_doc)


def cmd_check() -> int:
    fails = []
    # 1) v1 实现逐字节保留
    v1_sha = file_sha(V1_SCRIPT_REL)
    if v1_sha != V1_IMPLEMENTATION_SHA256:
        fails.append("CMTR v1 实现文件字节已变化：%s（sha=%s）" % (V1_SCRIPT_REL, v1_sha))
    if theme_taxonomy.RULESET != "canonical-macro-theme-resolution-1":
        fails.append("CMTR v1 RULESET 异常：%r" % theme_taxonomy.RULESET)

    # 2) 分类表自洽：EXACT 与 exact_board_map 一致、非 EXACT 不得进入映射表
    cls = read_json(CLASSIFICATION_REL)
    entries = {e["board"]: e for e in (cls.get("entries") or [])}
    exact_entries = {b for b, e in entries.items() if e.get("decision") == "EXACT"}
    exact_map = set((cls.get("exact_board_map") or {}).keys())
    if exact_entries != exact_map:
        fails.append("exact_board_map 与 EXACT 分类条目不相等：%r"
                     % sorted(exact_entries ^ exact_map))
    for b, e in entries.items():
        if e.get("decision") != "EXACT":
            if b in exact_map:
                fails.append("非 EXACT 板块出现在映射表：%s（%s）" % (b, e.get("decision")))
            if e.get("decision") == "NEEDS_REVIEW" and not e.get("target_macro_theme_id"):
                fails.append("NEEDS_REVIEW 缺建议目标主题：%s" % b)
            if e.get("decision") == "EXCLUDE" and e.get("target_macro_theme_id"):
                fails.append("EXCLUDE 不得带目标主题：%s" % b)

    tax = load(cls)
    # 3) 每个 EXACT 都能解析到声明的宏观根；v1 行为不变
    for b in sorted(exact_entries):
        m = (cls.get("exact_board_map") or {})[b]
        r = tax.resolve_board(b)
        if r["status"] != "RESOLVED" or r["macro_theme_ids"] != [m["theme_id"]]:
            fails.append("EXACT 板块 v2 解析结果异常：%s → %r" % (b, r))
        if r.get("resolution_source") != "CMTR_V2_EXACT_BOARD_MAP":
            fails.append("EXACT 板块未走 v2 映射：%s → %r" % (b, r.get("resolution_source")))
        v1res = tax.v1.resolve_names([b])
        if v1res["status"] == "RESOLVED":
            fails.append("EXACT 板块本已由 v1 解析（不应出现在未解析清单）：%s" % b)

    # 4) NEEDS_REVIEW / EXCLUDE 一律不映射
    for b, e in entries.items():
        if e.get("decision") in ("NEEDS_REVIEW", "EXCLUDE"):
            r = tax.resolve_board(b)
            if r["status"] != "UNRESOLVED_NAME" or r["macro_theme_ids"]:
                fails.append("非 EXACT 板块被错误映射：%s → %r" % (b, r["status"]))
            if r.get("reason_code") != e.get("decision"):
                fails.append("原因码不一致：%s → %r ≠ %r"
                             % (b, r.get("reason_code"), e.get("decision")))

    # 5) 来源指纹（分类表记录的 v1 指纹 / taxonomy 快照）
    src = cls.get("source") or {}
    if src.get("cmtr_v1_implementation_sha256") != V1_IMPLEMENTATION_SHA256:
        fails.append("分类表记录的 v1 实现指纹不一致")

    # 6) 汇总
    boards = sorted(entries)
    resolved_v2 = [b for b in boards if tax.resolve_board(b)["status"] == "RESOLVED"]
    if len(resolved_v2) != len(exact_entries):
        fails.append("v2 解析出的板块数 %d ≠ EXACT 条数 %d"
                     % (len(resolved_v2), len(exact_entries)))

    if fails:
        for f in fails:
            print("FAIL: %s" % f)
        return 1
    c = cls.get("counts") or {}
    print(
        "PASS: CMTR v2 一致性（ruleset=%s · v1 实现逐字节保留 sha=%s · 分类 total=%d · "
        "EXACT=%d NEEDS_REVIEW=%d EXCLUDE=%d；NEEDS_REVIEW/EXCLUDE 均未映射）"
        % (RULESET, v1_sha[:16], c.get("classified_total"),
           c.get("EXACT"), c.get("NEEDS_REVIEW"), c.get("EXCLUDE"))
    )
    return 0


def main(argv) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", required=True)
    ap.parse_args(argv)
    return cmd_check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
