# -*- coding: utf-8 -*-
"""build_registry.py —— 从事件账本生成注册表视图（只读投影，不手工编辑）。

生成物（全部确定性、LF、无时间戳）：
- `research/registry/state.json`             —— checkpoint（through_seq + head sha + 投影摘要）
- `research/registry/current.json`           —— 别名/版本/治理旗标投影（供 Product/自检；非权威）
- `research/registry/pointers_compat.json`   —— POINTERS.json 的账本兼容视图（Stage C 并行比对用）
- `src/data/artifacts.generated.ts`          —— 产品访问层（静态 import/export + ARTIFACT_META）
- `research/registry/ledger.jsonl`           —— 生成视图（不提交；.gitignore 忽略）

用法：
  python research/governance/build_registry.py --write [--full]
  python research/governance/build_registry.py --check [--full]
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
if GOV_DIR not in sys.path:
    sys.path.insert(0, GOV_DIR)
import ledger as L  # noqa: E402

POINTER_ARTIFACTS = {
    "timeline_export": ("timeline_export", "current"),
    "kline_confirmation": ("kline_confirmation", "current"),
    "peak_referent": ("peak_referent", "current"),
    "structural_analogy_rule_set": ("structural_analogy_rule_set", "current"),
    "structural_analogy_explanations": ("structural_analogy_explanations", "current"),
    "market_snapshot": ("market_snapshot_index", "current"),
    "current_candidates": ("current_candidates", "current"),
    "candidate_digest": ("candidate_digest", "current"),
    "month_theme_gantt": ("month_theme_gantt", "current"),
}


def ts_specifier(rel: str) -> str:
    rel = rel.replace("\\", "/")
    if rel.startswith("exports/"):
        return "@exports/" + rel[len("exports/"):]
    if rel.startswith("research/current/market_snapshots/"):
        return "@market/" + rel[len("research/current/market_snapshots/"):]
    if rel.startswith("research/current/"):
        return "@current/" + rel[len("research/current/"):]
    if rel.startswith("research/research/reports/"):
        return "@observation/" + rel[len("research/research/reports/"):]
    if rel.startswith("research/artifacts/"):
        return "@artifacts/" + rel[len("research/artifacts/"):]
    raise L.LedgerError("无法为路径生成 TS alias：%s" % rel)


def _load_state(root_dir):
    path = L.p(root_dir, L.STATE_REL)
    if not os.path.isfile(path):
        return None
    return L.load_json(path)


def build_projection(root_dir=None, full: bool = False):
    events = L.load_events(root_dir)
    state = _load_state(root_dir)
    if state and not full and events:
        through = state.get("through_seq") or 0
        # 校验 checkpoint 与事件链对齐
        if through > events[-1]["seq"]:
            raise L.LedgerError("state.through_seq 超过事件最大 seq")
        if through > 0:
            ref = events[through - 1]
            if ref["seq"] != through or ref["sha256"] != state.get("head_event_sha256"):
                raise L.LedgerError("state checkpoint 与事件链不对齐（head 不一致）")
            proj = {"artifacts": state.get("artifacts") or {},
                    "vintages": state.get("vintages") or {}}
        else:
            proj = {"artifacts": {}, "vintages": {}}
        for item in events:
            if item["seq"] > through:
                L.apply_event(proj, item["event"])
        return proj, events
    return L.replay(events), events


def _pointer_version(key: str, version: dict):
    ev = version.get("embedded_version")
    if ev and ev.get("field") in ("timeline_export_version", "artifact_version"):
        return ev.get("value")
    if key in ("structural_analogy_rule_set", "month_theme_gantt"):
        label = version.get("label") or ""
        m = re.match(r"^v(\d+)_(\d+)$", label)
        if m:
            return "v%s.%s" % (m.group(1), m.group(2))
        return label or None
    return None


def build_pointers_compat(proj: dict, cmap: dict, root_dir=None) -> dict:
    consumed_pairs = {(r["artifact_id"], r["alias"]) for r in cmap["rows"]}
    pointers = {}
    snapshot_status = None
    for key, (aid, alias) in POINTER_ARTIFACTS.items():
        res = L.resolve_alias(proj, aid, alias)
        if not res:
            raise L.LedgerError("指针 %s 无法解析到账本别名：%s@%s" % (key, aid, alias))
        v = res["version"]
        rec = {
            "file": res["path"],
            "version": _pointer_version(key, v),
            "status": "CURRENT",
            "must_match_src_import": (aid, alias) in consumed_pairs,
        }
        if key == "market_snapshot":
            idx_path = L.p(root_dir, res["path"])
            idx = L.load_json(idx_path)
            snaps = idx.get("snapshots") or []
            if snaps:
                latest = sorted(snaps, key=lambda s: (s.get("snapshot_date") or "",
                                                      s.get("snapshot_id") or ""))[-1]
                rec["resolved_snapshot"] = latest.get("snapshot_id")
                snapshot_status = latest.get("status")
        pointers[key] = rec
    meta_extra = {}
    if snapshot_status:
        meta_extra["resolved_snapshot_status"] = snapshot_status
        meta_extra["governance_flag"] = "DRAFT_CONSUMED" if snapshot_status == "DRAFT" else None
    return {
        "pointer_version": "v0_1",
        "_meta": {
            "status": "GENERATED_COMPAT_VIEW",
            "source": "research/ledger",
            "generated_by": "research/governance/build_registry.py",
            "note": ("Stage C 并行视图：字段与 research/current/POINTERS.json 对齐，"
                     "由账本投影生成；旧 POINTERS.json 保留为只读兼容表，Stage D 再退役。"),
            **meta_extra,
        },
        "pointers": pointers,
    }


def build_generated_ts(proj: dict, through_seq: int, head_sha: str, cmap: dict) -> str:
    lines = [
        "// AUTO-GENERATED by research/governance/build_registry.py — DO NOT EDIT.",
        "// Source: research/ledger/events (through_seq=%d, head=%s)" % (through_seq, head_sha),
        "// 访问层映射来自 research/migrations/consumption_map_v0_1.json；",
        "// 兼容入口 src/data/artifacts.ts 只做 re-export，既有 import 路径不变。",
        "",
    ]
    meta = {}
    for row in sorted(cmap["rows"], key=lambda r: r["key"]):
        res = L.resolve_alias(proj, row["artifact_id"], row["alias"])
        if not res:
            raise L.LedgerError("生成访问层失败：%s → %s@%s 无法解析"
                                % (row["key"], row["artifact_id"], row["alias"]))
        spec = ts_specifier(res["path"])
        if row.get("export_name"):
            lines.append("export { default as %s } from '%s';"
                         % (row["export_name"], spec))
        for extra in row.get("extra_export_names") or []:
            lines.append("export { default as %s } from '%s';" % (extra, spec))
        if row.get("lazy_export_name"):
            lines.append("export const %s = () => import('%s');"
                         % (row["lazy_export_name"], spec))
        meta[row["key"]] = {
            "alias": row["alias"],
            "artifact_id": row["artifact_id"],
            "file": res["path"],
            "label": res["label"],
            "legacy": bool(row.get("legacy")),
            "sha256": res["sha256"],
        }
        if row["key"] == "index":
            meta[row["key"]]["governance_flag"] = "DRAFT_CONSUMED"
    lines.append("")
    lines.append("// 快照按需加载：唯一入口由访问层持有，业务模块不得自行 import.meta.glob 直连产物。")
    lines.append("export const marketSnapshotLoaders = import.meta.glob("
                 "'/research/current/market_snapshots/snapshots/*.json');")
    lines.append("")
    lines.append("export const ARTIFACT_META = " + json.dumps(
        meta, ensure_ascii=False, sort_keys=True, indent=2) + " as const;")
    lines.append("")
    return "\n".join(lines)


def build_all(root_dir=None, full: bool = False):
    proj, events = build_projection(root_dir, full=full)
    through = events[-1]["seq"] if events else 0
    head = events[-1]["sha256"] if events else L.GENESIS_SHA
    digest = L.projection_digest(proj)
    cmap = L.load_json(L.p(root_dir, L.CONSUMPTION_MAP_REL))

    state = {
        "schema_version": "v0_1",
        "generated_by": "research/governance/build_registry.py",
        "through_seq": through,
        "head_event_sha256": head,
        "event_count": len(events),
        "projection_sha256": digest,
        "artifacts": proj["artifacts"],
        "vintages": proj["vintages"],
    }
    current = L.public_projection(proj, through, head)
    # B5：market_snapshot 的 resolved snapshot 为 DRAFT，显式标记 DRAFT_CONSUMED
    msi = current["artifacts"].get("market_snapshot_index")
    if msi and msi.get("current"):
        idx = L.load_json(L.p(root_dir, msi["current"]["path"]))
        snaps = idx.get("snapshots") or []
        if snaps:
            latest = sorted(snaps, key=lambda s: (s.get("snapshot_date") or "",
                                                  s.get("snapshot_id") or ""))[-1]
            msi["resolution"].update({
                "state": "SNAPSHOT_DRAFT_CONSUMED",
                "resolved_snapshot": latest.get("snapshot_id"),
                "snapshot_status": latest.get("status"),
            })
            msi["governance_flag"] = "DRAFT_CONSUMED"
    pointers_compat = build_pointers_compat(proj, cmap, root_dir=root_dir)
    generated_ts = build_generated_ts(proj, through, head, cmap)
    ledger_jsonl = "".join(L.compact_json(item["event"]) + "\n" for item in events)
    return {
        L.STATE_REL: L.canonical_json(state),
        L.CURRENT_REL: L.canonical_json(current),
        L.POINTERS_COMPAT_REL: L.canonical_json(pointers_compat),
        L.GENERATED_TS_REL: generated_ts,
        L.LEDGER_JSONL_REL: ledger_jsonl,
    }, {"through_seq": through, "head_sha256": head,
        "projection_sha256": digest, "events": len(events)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    ap.add_argument("--full", action="store_true", help="从 seq=1 全量重放对账 checkpoint")
    args = ap.parse_args(argv)
    try:
        outputs, info = build_all(None, full=args.full)
    except L.LedgerError as exc:
        print("FAIL: %s" % exc)
        return 1
    if args.write:
        for rel, text in outputs.items():
            L.write_text_lf(L.p(None, rel), text)
        print("已生成注册表视图：through_seq=%d head=%s events=%d"
              % (info["through_seq"], info["head_sha256"][:16], info["events"]))
        for rel in (L.STATE_REL, L.CURRENT_REL, L.POINTERS_COMPAT_REL, L.GENERATED_TS_REL):
            print("  -", rel)
        print("  - %s（生成视图，不提交）" % L.LEDGER_JSONL_REL)
        return 0
    diffs = []
    for rel in (L.STATE_REL, L.CURRENT_REL, L.POINTERS_COMPAT_REL, L.GENERATED_TS_REL):
        path = L.p(None, rel)
        if not os.path.isfile(path):
            diffs.append("缺少 %s" % rel)
            continue
        with io.open(path, encoding="utf-8", newline="") as fh:
            got = fh.read()
        if got != outputs[rel]:
            diffs.append("内容不一致 %s" % rel)
    if diffs:
        for d in diffs:
            print("FAIL:", d)
        return 1
    print("PASS: 注册表视图与账本投影一致（through_seq=%d head=%s projection=%s）"
          % (info["through_seq"], info["head_sha256"][:16],
             info["projection_sha256"][:16]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
