# -*- coding: utf-8 -*-
"""build_vintage_mapping_v0_1.py —— 生成 / 校验被消费产物的 vintage 映射表。

依据 `docs/DESIGN_RESEARCH_DELIVERY_REBUILD_v0_2.md` Stage A：
  机器生成映射表（product key / 是否读 history_scan.db / 间接依赖源 /
  vintage_id 或 NO_MARKET_DATA / UI 状态）；行集合由
  `contracts/consumption_manifest.json` 的 key 集合推导（不写死行数），
  并断言映射表 key 集合与之一一相等；**未判定默认 UNKNOWN**，
  禁止未登记产物默认为 AVAILABLE。

判定只基于可见证据（不猜、不补）：
  1. 在 `contracts/artifact_vintage_bindings.json` 中 → 五族冻结 V1；
  2. payload 出现已绑 V1 产物的 sha256 / sha16 / 文件名 → 间接依赖 V1；
  3. payload 出现 `history_scan` 但未绑定 → `UNKNOWN`（旧基线存在，未登记 vintage）；
  4. 以上皆无 → `NO_MARKET_DATA`（基于可见字段的保守判定，basis 写明）。

用法：
  python research/scripts/build_vintage_mapping_v0_1.py --write
  python research/scripts/build_vintage_mapping_v0_1.py --check
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys

import vintage_support as vs

MANIFEST_PATH = os.path.join(vs.CONTRACTS, "consumption_manifest.json")
OUT_PATH = os.path.join(vs.CONTRACTS, "artifact_vintage_mapping_v0_1.json")
V1_ID = "HS-LEGACY-2026-12-03"

# ── 证据判定覆盖（sha256 钉死；产物字节一变即自动失效，回落到通用规则）──
# 只用于修正「payload 字面出现 history_scan 但真实数据源需读 builder 才能判定」的两行；
# 每条都写明 builder / 实际读取的表与序列 / 日期范围 / 为何 V1 或为何不依赖 history_scan。
EVIDENCE_OVERRIDES = {
    "research/current/benchmark_parallel_v0_1.json": {
        "sha256": "b6147f9e27ea6fe5b0aa2fbfe3cc31c8dacb57b8da014a5afbbd6fa95949e485",
        "vintage_id": V1_ID,
        "vintage_state": "FROZEN_VINTAGE_LOST_EVIDENCED",
        "reads_history_scan_db": "direct",
        "ui_status": "旧口径冻结（V1 证据判定）· 未重算（VINTAGE_FROZEN）",
        "decision_basis": (
            "证据判定 V1：builder 直接读 history_scan.db 的 scan_daily(side='CSI300')；"
            "payload 内库内 CSI300 区间 2014-06-20..2026-11-05（重叠 3009 日）与 V2 现状 "
            "2014-08-08..2026-12-11（3000 根）不一致，且 generated_at=2026-11-07 早于 2026-12-11 重建；"
            "官方 000300 原始响应未归档（仅 sha16）+ 需联网 → 不可逐字节复算，判 V1 冻结"),
        "evidence": {
            "builder": "research/scripts/build_benchmark_parallel_v0_1.py",
            "data_sources": [
                "research/database/history_scan.db :: scan_daily WHERE series_id='CSI300' AND close>0"
                "（直接读取；payload.overlap_check.local_series 自述 history_scan.db / provider=sina）",
                "中证官网 000300 日线接口（联网抓取；endDate=20261107；rows=5305；"
                "raw_sha256_16=88b28a21a09d95b1，原始响应未归档）",
            ],
            "date_ranges": {
                "local_csi300_in_payload": {
                    "first": "2014-06-20", "last": "2026-11-05",
                    "matched_trading_days": 3009},
                "v2_csi300_now": {
                    "first": "2014-08-08", "last": "2026-12-11", "rows": 3000},
                "official_000300_in_payload": {
                    "first": "2005-01-01", "last": "2026-11-06", "rows": 5305},
            },
            "generated_at": "2026-11-07T13:20:36+08:00",
            "depends_on_history_scan_vintage": True,
            "v1_frozen": True,
            "v2_recomputable": False,
            "why": (
                "库内 CSI300 区间与 V2 不同（V1 旧库已被 2026-12-11 重建覆盖）；"
                "官方原始响应未归档且需联网；在 V2 上重跑只会得到区间不同的新对照，不是本结论的重算"),
            "current_check": "build_benchmark_parallel_v0_1.py --check exit 0（仅结构校验）",
        },
    },
    "research/research/reports/kline_confirmation_v0_5.json": {
        "sha256": "b5e66004025622ca841f9c59b61912860171eacb350962de85b3e65b1079959e",
        "vintage_id": "MARKET_DATA_SNAPSHOT",
        "vintage_state": "REPRODUCIBLE_MARKET_DATA_SNAPSHOT",
        "reads_history_scan_db": "no",
        "ui_status": "行情来自独立 market_data.db 便携快照（非 history_scan）· 可逐字节复算",
        "decision_basis": (
            "证据判定不依赖 history_scan vintage：builder 读 cycle_research.db + market_data.db"
            "(market_daily，经 kline_alignment_v0_3.json) + peak_referent_v0_5.json；"
            "payload 中 2 处 history_scan 仅位于 evidence 原文摘录（'复核 history_scan.db 只读行情'），"
            "不是数据读取；当前可逐字节复算（--check exit 0）"),
        "evidence": {
            "builder": "research/scripts/build_kline_confirmation_v0_5.py",
            "data_sources": [
                "research/database/cycle_research.db :: campaigns / campaign_securities / "
                "campaign_evidences / evidences / campaign_events / events（db.connect）",
                "research/database/market_data.db :: market_daily（经 kline_alignment_v0_3.json；"
                "build_kline_alignment_v0_3.py 经 db.connect() 读取）",
                "research/research/reports/kline_alignment_v0_3.json（source_alignment）",
                "research/research/reports/peak_referent_v0_5.json（source_referent）",
            ],
            "history_scan_mentions": (
                "payload 含 2 处 history_scan 字符串，均为 evidence_anchors[].excerpt 的原文摘录"
                "（'2026-12-13 Canonical Promotion Decision（复核 history_scan.db 只读行情）'）；"
                "builder 及上游 builder 均未打开 history_scan.db"),
            "date_ranges": {
                "market_data_db_market_daily": {
                    "first": "2015-01-05", "last": "2026-12-03", "rows": 416718},
                "kline_alignment_per_security": {
                    "first": "2015-12-03", "last": "2026-10-20", "ok_securities": 221},
                "campaigns_covered": 68,
            },
            "snapshot_pin": {
                "snapshot_dir": "research/data/market/snapshot（16 个 Git 跟踪文件）",
                "market_data_db_sha256": (
                    "596ee8e8b7d8673018a79d2f3ac5c88170b8a9232fc89bf5a8ecba547f70e22c"),
                "restore_check": "restore_market_data.py --check exit 0（快照与库逐分片哈希一致）",
            },
            "depends_on_history_scan_vintage": False,
            "v1_frozen": False,
            "v2_recomputable": False,
            "reproducible_now": True,
            "why": "数据源是独立 tracked 快照的 market_data.db 与 cycle_research.db，与 history_scan V1/V2 无关；当前工作树可逐字节复现",
            "current_check": (
                "build_kline_confirmation_v0_5.py --check exit 0（逐字节一致）；"
                "build_kline_alignment_v0_3.py --check exit 0"),
        },
    },
}


def _ref_index():
    bindings = vs.load_bindings().get("bindings") or []
    by_path = {b["artifact"]: b for b in bindings}
    haystack = {}
    for b in bindings:
        ap = b["artifact"]
        haystack[b["sha256"]] = ap
        haystack[b["sha256"][:16]] = ap
        haystack[os.path.basename(ap)] = ap
    return by_path, haystack


def _load_payload(raw: str):
    if not raw:
        return None
    try:
        doc = json.loads(raw)
    except ValueError:
        return None
    return doc if isinstance(doc, dict) else None


def build_rows() -> list:
    manifest = vs.load_json(MANIFEST_PATH)
    by_path, haystack = _ref_index()
    rows = []
    for art in sorted(manifest.get("artifacts") or [], key=lambda x: x["key"]):
        rel = art["file"]
        p = os.path.join(vs.ROOT, rel)
        sha = vs.sha256_file(p) if os.path.isfile(p) else None
        raw = io.open(p, encoding="utf-8", errors="ignore").read() if os.path.isfile(p) else ""
        refs = sorted({ap for token, ap in haystack.items()
                       if token and token in raw and ap != rel})
        has_db_mention = ("history_scan.db" in raw) or ("history_scan" in raw)
        payload = _load_payload(raw)
        dv = payload.get("data_vintage") if isinstance(payload, dict) else None
        embedded_vid = None
        embedded_src = None
        if not (isinstance(dv, dict) and dv.get("vintage_id") and dv.get("vintage_state")):
            embedded_vid, embedded_src = vs.resolve_embedded_vintage(
                rel, payload if isinstance(payload, dict) else None)
        ov = EVIDENCE_OVERRIDES.get(rel)
        if isinstance(dv, dict) and dv.get("vintage_id") and dv.get("vintage_state"):
            if dv["vintage_id"] == "AVAILABLE":
                raise SystemExit(
                    "FAIL: 派生产物 %s 的 data_vintage 不得为 AVAILABLE（禁止默认 AVAILABLE）" % rel)
            row = {
                "product_key": art["key"],
                "artifact_file": rel,
                "family": art.get("family"),
                "sha256": sha,
                "sidecar_bound": bool(dv.get("sidecar_bound", False)),
                "reads_history_scan_db": dv.get("reads_history_scan_db") or "UNKNOWN",
                "indirect_sources": list(dv.get("indirect_sources") or []),
                "vintage_id": dv["vintage_id"],
                "vintage_state": dv["vintage_state"],
                "ui_status": dv.get("ui_status") or "派生文件继承源产物 vintage 状态",
                "decision_basis": dv.get("decision_basis")
                or dv.get("binding_rule")
                or "派生文件继承源产物 vintage 绑定",
                "evidence": {
                    "derivation": "embedded_data_vintage_inherited",
                    "source_artifact": dv.get("source_artifact"),
                    "source_sha256": dv.get("source_sha256"),
                    "binding_rule": dv.get("binding_rule"),
                    "reproducibility": dv.get("reproducibility"),
                    "vintage_availability": dv.get("vintage_availability"),
                },
            }
        elif embedded_vid:
            row = {
                "product_key": art["key"],
                "artifact_file": rel,
                "family": art.get("family"),
                "sha256": sha,
                "sidecar_bound": False,
                "reads_history_scan_db": "direct",
                "indirect_sources": [],
                "vintage_id": embedded_vid,
                "vintage_state": "EMBEDDED_DATA_VINTAGE",
                "ui_status": "新版本内嵌 data_vintage · 与当前库指纹对齐（非旧口径冻结）",
                "decision_basis": "payload（或同族主产物）内嵌 data_vintage 指向已登记 vintage：%s"
                % embedded_src,
                "evidence": {
                    "derivation": embedded_src,
                    "data_vintage": dv,
                },
            }
        elif rel not in by_path and ov and ov.get("sha256") == sha:
            row = {
                "product_key": art["key"],
                "artifact_file": rel,
                "family": art.get("family"),
                "sha256": sha,
                "sidecar_bound": False,
                "reads_history_scan_db": ov["reads_history_scan_db"],
                "indirect_sources": [],
                "vintage_id": ov["vintage_id"],
                "vintage_state": ov["vintage_state"],
                "ui_status": ov["ui_status"],
                "decision_basis": ov["decision_basis"],
                "evidence": ov["evidence"],
            }
        elif rel in by_path:
            vintage_id = by_path[rel]["vintage_id"]
            row = {
                "product_key": art["key"],
                "artifact_file": rel,
                "family": art.get("family"),
                "sha256": sha,
                "sidecar_bound": True,
                "reads_history_scan_db": "direct",
                "indirect_sources": [],
                "vintage_id": vintage_id,
                "vintage_state": "FROZEN_VINTAGE_LOST",
                "ui_status": "旧口径冻结 · 未重算（VINTAGE_FROZEN）",
                "decision_basis": "sidecar 绑定：五族既有产物 → V1 冻结",
            }
        elif refs:
            row = {
                "product_key": art["key"],
                "artifact_file": rel,
                "family": art.get("family"),
                "sha256": sha,
                "sidecar_bound": False,
                "reads_history_scan_db": "indirect",
                "indirect_sources": refs,
                "vintage_id": V1_ID,
                "vintage_state": "FROZEN_VINTAGE_LOST_INDIRECT",
                "ui_status": "旧口径冻结（间接派生）· 未重算",
                "decision_basis": "payload 可检出已绑 V1 冻结产物引用（sha/filename）",
            }
        elif has_db_mention:
            row = {
                "product_key": art["key"],
                "artifact_file": rel,
                "family": art.get("family"),
                "sha256": sha,
                "sidecar_bound": False,
                "reads_history_scan_db": "direct",
                "indirect_sources": [],
                "vintage_id": "UNKNOWN",
                "vintage_state": "UNBOUND_EXISTING_BASELINE",
                "ui_status": "未登记 vintage（历史基线豁免；禁止默认 AVAILABLE）",
                "decision_basis": "payload 引用 history_scan，但不在 Stage A 五族 sidecar 绑定范围",
            }
        else:
            row = {
                "product_key": art["key"],
                "artifact_file": rel,
                "family": art.get("family"),
                "sha256": sha,
                "sidecar_bound": False,
                "reads_history_scan_db": "no",
                "indirect_sources": [],
                "vintage_id": "NO_MARKET_DATA",
                "vintage_state": "NO_MARKET_DATA_DEPENDENCY",
                "ui_status": "无行情数据 vintage 依赖（基于可见字段保守判定）",
                "decision_basis": "payload 无 history_scan 引用、无可检出的 V1 冻结产物引用",
            }
        rows.append(row)
    _validate_derived_inheritance(rows)
    return rows


def _validate_derived_inheritance(rows: list) -> None:
    """派生行必须与其源产物在映射表中的 vintage 归属一致（不得凭空改写）。"""
    by_file = {r["artifact_file"]: r for r in rows}
    for r in rows:
        ev = r.get("evidence") or {}
        if ev.get("derivation") != "embedded_data_vintage_inherited":
            continue
        src_rel = ev.get("source_artifact")
        if not src_rel or src_rel not in by_file:
            continue
        src = by_file[src_rel]
        pairs = {
            "vintage_id": (r["vintage_id"], src["vintage_id"]),
            "vintage_state": (r["vintage_state"], src["vintage_state"]),
            "reads_history_scan_db": (r["reads_history_scan_db"],
                                      src["reads_history_scan_db"]),
            "indirect_sources": (sorted(r["indirect_sources"]),
                                 sorted(src["indirect_sources"])),
        }
        for field, (got, want) in pairs.items():
            if got != want:
                raise SystemExit(
                    "FAIL: 派生产物 %s 的 %s=%r 与源产物 %s 的 %r 不一致（应继承源产物 vintage）"
                    % (r["artifact_file"], field, got, src_rel, want))


def build_doc() -> dict:
    rows = build_rows()
    manifest = vs.load_json(MANIFEST_PATH)
    summary = {}
    for r in rows:
        summary[r["vintage_state"]] = summary.get(r["vintage_state"], 0) + 1
    return {
        "schema_version": "v0_1",
        "generated_by": "research/scripts/build_vintage_mapping_v0_1.py",
        "source_manifest": "contracts/consumption_manifest.json",
        "source_manifest_artifact_count": len(manifest.get("artifacts") or []),
        "rule": "未判定默认 UNKNOWN；禁止未登记产物默认为 AVAILABLE；本表不改变任何门禁",
        "row_count": len(rows),
        "summary_by_state": dict(sorted(summary.items())),
        "rows": rows,
    }


def _validate_against_manifest(doc: dict, manifest: dict) -> list:
    """断言：映射表行集合与 consumption_manifest 的 key 集合逐一相等（比数量更严格）。"""
    fails = []
    manifest_keys = {a["key"] for a in (manifest.get("artifacts") or [])}
    row_keys = [r["product_key"] for r in doc["rows"]]
    dups = sorted({k for k in row_keys if row_keys.count(k) > 1})
    if dups:
        fails.append("映射表存在重复 product_key：%s" % dups)
    missing = sorted(manifest_keys - set(row_keys))
    extra = sorted(set(row_keys) - manifest_keys)
    if missing or extra:
        fails.append("映射表 key 集合与 consumption_manifest 不一致：缺失=%s；多余=%s"
                     % (missing, extra))
    if len(row_keys) != len(manifest_keys):
        fails.append("映射表行数=%d ≠ consumption_manifest key 数=%d"
                     % (len(row_keys), len(manifest_keys)))
    if doc["row_count"] != len(row_keys):
        fails.append("row_count=%d ≠ rows 实际数=%d" % (doc["row_count"], len(row_keys)))
    return fails


def main(argv):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    doc = build_doc()
    fails = _validate_against_manifest(doc, vs.load_json(MANIFEST_PATH))
    if fails:
        for f in fails:
            print("FAIL: %s" % f)
        return 1
    if a.write:
        vs.write_text_lf(OUT_PATH, vs.dump_json(doc))
        print("已写 %s（%d 行 · %s）"
              % (vs.posix_rel(OUT_PATH), doc["row_count"], doc["summary_by_state"]))
        return 0
    if not os.path.isfile(OUT_PATH):
        print("FAIL: 缺映射表 %s" % vs.posix_rel(OUT_PATH))
        return 1
    with io.open(OUT_PATH, encoding="utf-8", newline="") as fh:
        got = fh.read()
    if got != vs.dump_json(doc):
        print("FAIL: 映射表与当前消费清单/绑定表不一致（请重跑 --write）")
        return 1
    print("PASS: vintage 映射表一致（%d 行 · %s）"
          % (doc["row_count"], doc["summary_by_state"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
