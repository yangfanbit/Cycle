# -*- coding: utf-8 -*-
"""build_vintage_sidecar_v0_1.py —— 生成 / 校验 Stage A 的 vintage sidecar 契约。

产物（纯新增契约，不改任何既有产物字节）：
  contracts/data_vintages.json             数据 vintage 登记（V1 旧库丢失 / V2 新库指纹）
  contracts/artifact_vintage_bindings.json 五族既有产物 → V1 冻结绑定（路径 + sha256）
  contracts/artifact_vintage_baseline.json 历史基线（只拦新增产物；path → sha256）

用法：
  python research/scripts/build_vintage_sidecar_v0_1.py --write
  python research/scripts/build_vintage_sidecar_v0_1.py --check
"""
from __future__ import annotations

import argparse
import glob
import io
import json
import os
import sqlite3
import sys

import vintage_support as vs

V1_ID = "HS-LEGACY-2026-12-03"
V2_ID = "HS-2026-12-11"
V3_ID = "HS-2026-12-30"
REGISTERED_AT = "2026-12-24"
V3_RECORDED_AT = "2026-12-31"

BINDING_PATTERNS = {
    "pattern_discovery": (
        "research/current/pattern_discovery_v0_*.json",
        "research/archive/pattern_discovery/pattern_discovery_v0_*.json",
    ),
    "candidate_ledger": (
        "research/current/candidate_ledger_v0_*.json",
        "research/current/candidate_formation_log_v0_1.json",
        "research/current/candidate_ledger_snapshots/*.json",
        "research/research/reports/candidate_ledger_refresh_*.json",
    ),
    "historical_replay": (
        "research/current/historical_replay_v0_*.json",
    ),
    "new_theme_radar": (
        "research/current/new_theme_radar_v0_*.json",
    ),
    "theme_discovery": (
        "research/current/theme_discovery_v0_*.json",
    ),
}


def _v1_doc() -> dict:
    return {
        "vintage_id": V1_ID,
        "label": "V1 · 旧库口径（2026-10）",
        "db_path": "research/database/history_scan.db",
        "availability": "LOST_IRREPRODUCIBLE",
        "as_of": "2026-12-03",
        "db_sha256": None,
        "manifest_sha256": None,
        "file_size_bytes": None,
        "series_counts": {
            "industry_board_plus_concept_basket": 399,
            "concept_basket": 173,
            "note": "来自 docs/DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md §1.1；"
                    "旧库无不可变副本，无法重算更细的 kind 计数",
        },
        "concept_basket_policy": "PRESENT_MEMBERS_LOST",
        "concept_members_status": "LOST_IRREPRODUCIBLE",
        "backup_location": None,
        "verified_at": None,
        "limitations": [
            "旧库已被覆盖，无不可变副本；整库 sha / manifest 不可恢复（保持 null，不编造）",
            "概念成员快照 scan_meta.members:CPT_* 随旧库丢失，永久不可恢复",
            "不得用今日成分重建 CPT_* 序列；不得用新库重算冒充旧结论",
            "冻结 ≠ 认证：旧口径的成分回溯限制仍在，仅停止漂移并保住可追溯性",
        ],
        "recorded_at": REGISTERED_AT,
    }


def _read_ingest_meta() -> dict:
    """读取增量补数写入 scan_meta 的来源与时间（拉取来源/时间必须如实登记）。"""
    con = sqlite3.connect("file:%s?mode=ro" % vs.SCAN_DB, uri=True)
    try:
        row = con.execute(
            "SELECT k, v FROM scan_meta WHERE k LIKE 'incremental_update_%' ORDER BY k DESC LIMIT 1"
        ).fetchone()
    finally:
        con.close()
    if not row:
        raise SystemExit("FAIL: scan_meta 缺少 incremental_update_* 来源记录，无法登记 %s" % V3_ID)
    meta = json.loads(row[1])
    return {
        "meta_key": row[0],
        "script": meta.get("script"),
        "fetched_at": meta.get("fetched_at"),
        "cutoff": meta.get("cutoff"),
        "calendar_new_dates": meta.get("calendar_new_dates") or [],
        "appended_rows_by_kind": meta.get("appended_rows_by_kind") or {},
        "sources": meta.get("sources") or {},
    }


def _v3_doc(existing: dict = None) -> dict:
    """从当前 history_scan.db 计算 V3（HS-2026-12-30）指纹；无库时保留已有记录。

    - 已登记 V3 不得就地改写：当前库指纹与已有记录不一致时直接失败；
    - HS-2026-12-11（V2）记录由 build_data_vintages 原样保留，不在此重算。
    """
    db = vs.SCAN_DB
    if not os.path.exists(db):
        if existing:
            return existing
        raise SystemExit("FAIL: 本地无 history_scan.db，无法生成 %s 指纹" % V3_ID)
    fp = vs.db_fingerprint(db, with_file_sha=True)
    manifest = fp["manifest"]
    if existing:
        if (existing.get("manifest_sha256") != fp["manifest_sha256"]
                or existing.get("db_sha256") != fp["file_sha256"]):
            raise SystemExit(
                "FAIL: 当前 history_scan.db 指纹与已登记 %s 不一致；"
                "已登记 vintage 不得就地改写，请新增 vintage" % V3_ID)
    return {
        "vintage_id": V3_ID,
        "label": "V3 · 增量更新口径（2026-12-30；基于 HS-2026-12-11 追加 13 交易日）",
        "db_path": vs.SCAN_DB_REL,
        "availability": "AVAILABLE",
        "as_of": manifest["scan_daily"]["last_date"],
        "db_sha256": fp["file_sha256"],
        "manifest_sha256": fp["manifest_sha256"],
        "manifest": manifest,
        "file_size_bytes": fp["file_size_bytes"],
        "series_counts": {
            "index": manifest["series_by_kind_ok_rows_gt0"].get("index", 0),
            "industry_board": manifest["series_by_kind_ok_rows_gt0"].get("industry_board", 0),
            "concept_basket": manifest["series_by_kind_ok_rows_gt0"].get("concept_basket", 0),
            "stock": manifest["series_by_kind_ok_rows_gt0"].get("stock", 0),
        },
        "rows_by_kind_ok": manifest["rows_by_kind_ok"],
        "date_ranges_by_kind_ok": manifest["date_ranges_by_kind_ok"],
        "scan_daily_rows": manifest["scan_daily"]["rows"],
        "ingest": _read_ingest_meta(),
        "concept_basket_policy": "ABSENT",
        "scope": "INDUSTRY_BOARD_ONLY",
        "reproducibility": "FULL_WITHIN_VINTAGE",
        "backup_location": None,
        "verified_at": None,
        "limitations": [
            "仅对既有 5,582 只个股 / 218 个行业板块 / 4 个指数追加 2026-12-12~2026-12-30 新交易日；"
            "期间新上市或已退市股票不在库内，存在幸存者偏差",
            "概念篮子 CPT_* 仍为 0 条；概念相关历史统计不可在本 vintage 复现",
            "全库 price_type='raw'，无复权因子；除权嫌疑仅事后检测排除",
            "行业板块：4 个旧板块（BK884125/884140/884147/884157）无重叠未填；"
            "5 个板块缺 2026-12-30（BK884176/884178/884180/884181/884184）",
            "V3 与 V2 结论不可直接拼接或相减（截止日不同）",
        ],
        "recorded_at": V3_RECORDED_AT,
    }


def build_data_vintages() -> dict:
    existing = {}
    if os.path.isfile(vs.VINTAGES_PATH):
        existing = vs.load_json(vs.VINTAGES_PATH).get("vintages") or {}
    if V2_ID not in existing:
        raise SystemExit("FAIL: contracts/data_vintages.json 缺少历史登记 %s（不得重算覆盖）" % V2_ID)
    vintages = {
        V1_ID: _v1_doc(),
        V2_ID: existing[V2_ID],
    }
    v3 = _v3_doc(existing.get(V3_ID))
    if v3:
        vintages[V3_ID] = v3
    return {
        "schema_version": "v0_1",
        "generated_by": "research/scripts/build_vintage_sidecar_v0_1.py",
        "source_design": "docs/DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md",
        "availability_enum": list(vs.AVAILABILITY_ENUM),
        "note": "Stage A sidecar：不改任何已发布产物字节；V1 为历史丢失 vintage，"
                "V2 为 2026-12-11 重建库，V3 为 2026-12-30 增量库（V2 记录逐字节保留）。",
        "vintages": vintages,
    }


def _is_embedded_v2(path: str) -> bool:
    """新版本 V2 产物自带 `data_vintage`：不走 V1 冻结绑定，也不入历史基线。"""
    if not path.endswith(".json"):
        return False
    try:
        doc = vs.load_json(path)
    except Exception:  # noqa: BLE001
        return False
    if not isinstance(doc, dict):
        return False
    vid, _src = vs.resolve_embedded_vintage(vs.posix_rel(path), doc)
    return bool(vid) and vid != V1_ID


def build_bindings() -> dict:
    entries = []
    for family, patterns in sorted(BINDING_PATTERNS.items()):
        paths = set()
        for pat in patterns:
            for p in glob.glob(os.path.join(vs.ROOT, pat)):
                if os.path.isfile(p) and not _is_embedded_v2(p):
                    paths.add(os.path.abspath(p))
        for p in sorted(paths, key=lambda x: vs.posix_rel(x)):
            entries.append({
                "artifact": vs.posix_rel(p),
                "sha256": vs.sha256_file(p),
                "vintage_id": V1_ID,
                "binding_status": "FROZEN_VINTAGE_LOST",
                "family": family,
                "registered_at": REGISTERED_AT,
                "reason": "旧库 HS-LEGACY-2026-12-03 已丢失（概念成员快照不可恢复）；"
                          "冻结绑定 V1，只跑结构/不变量，不用今日成分或新库重算冒充旧结论",
            })
    entries.sort(key=lambda e: e["artifact"])
    return {
        "schema_version": "v0_1",
        "generated_by": "research/scripts/build_vintage_sidecar_v0_1.py",
        "note": "sidecar 绑定表：路径 + sha256 + vintage_id + binding_status；"
                "不修改任何既有产物字段或字节。",
        "binding_status_enum": list(vs.BINDING_STATUS_ENUM),
        "bindings": entries,
    }


def build_baseline() -> dict:
    files = {}
    for d in vs.ARTIFACT_DIRS:
        root = os.path.join(vs.ROOT, d)
        if not os.path.isdir(root):
            continue
        for base, _dirs, names in os.walk(root):
            for name in sorted(names):
                if not name.endswith(vs.ARTIFACT_EXTS):
                    continue
                p = os.path.join(base, name)
                rel = vs.posix_rel(p)
                if rel in vs.NON_ARTIFACT_REL:
                    continue
                if _is_embedded_v2(p):
                    continue
                files[rel] = vs.sha256_file(p)
    return {
        "schema_version": "v0_1",
        "generated_by": "research/scripts/build_vintage_sidecar_v0_1.py",
        "adopted_at": REGISTERED_AT,
        "note": "Stage A 历史基线：只豁免既有产物（path 与 sha256 均未变）；"
                "新产物必须 sidecar 绑定或内嵌 data_vintage，否则 VINTAGE_UNBOUND 判红。"
                "本文件只允许人工一次性重定基线，不可随新产物自动扩容。",
        "policy": "fail on new/unbound or modified artifact；历史基线只拦新增",
        "file_count": len(files),
        "files": files,
    }


def _serialize_all() -> dict:
    docs = {
        vs.VINTAGES_PATH: build_data_vintages(),
        vs.BINDINGS_PATH: build_bindings(),
        vs.BASELINE_PATH: build_baseline(),
    }
    return {path: vs.dump_json(doc) for path, doc in docs.items()}


def write_all() -> int:
    for path, text in _serialize_all().items():
        vs.write_text_lf(path, text)
        print("已写 %s" % vs.posix_rel(path))
    return 0


def check_all() -> int:
    fails = []
    docs = _serialize_all()
    for path, want in docs.items():
        if not os.path.isfile(path):
            fails.append("缺契约文件：%s" % vs.posix_rel(path))
            continue
        with io.open(path, encoding="utf-8", newline="") as fh:
            got = fh.read()
        if got != want:
            # 无库环境下 data_vintages 允许保留已登记 V2 而不重算文件 sha
            if path == vs.VINTAGES_PATH and not os.path.exists(vs.SCAN_DB):
                continue
            fails.append("契约内容与当前仓库不一致：%s（请重跑 --write）" % vs.posix_rel(path))
    if fails:
        for f in fails:
            print("FAIL " + f)
        return 1
    print("PASS: vintage sidecar 契约一致（data_vintages / artifact_vintage_bindings / "
          "artifact_vintage_baseline）")
    return 0


def main(argv):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    return write_all() if a.write else check_all()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
