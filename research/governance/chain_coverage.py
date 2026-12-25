# -*- coding: utf-8 -*-
"""chain_coverage.py —— CHAIN 14 节点在账本中的 inputs_declared 覆盖报告。

依据 B3：区分 `inputs_declared`（声明）与 `inputs_observed`（审计钩子实读）；
seed 阶段从产物内嵌指纹恢复 `inputs_declared`（`inferred_inputs`），
恢复不了的节点如实标 `UNKNOWN` / `NO_DECL` / `FROZEN_SKIP`，**不删除 CHAIN**。

产出：`research/registry/chain_coverage_v0_1.json`
用法：
  python research/governance/chain_coverage.py --write
  python research/governance/chain_coverage.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import os
import sys

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
if GOV_DIR not in sys.path:
    sys.path.insert(0, GOV_DIR)
import ledger as L  # noqa: E402


def _load_chain_module(root_dir: str):
    path = os.path.join(L.root(root_dir), "research", "scripts", "check_derived_chain_v0_1.py")
    if not os.path.isfile(path):
        # 沙盒 root 没有脚本时回退到真实仓库的只读定义
        path = os.path.join(L.DEFAULT_ROOT, "research", "scripts", "check_derived_chain_v0_1.py")
    spec = importlib.util.spec_from_file_location("check_derived_chain_v0_1", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _dig(obj, path):
    for k in path:
        if not isinstance(obj, dict) or k not in obj:
            return None
        obj = obj[k]
    return obj


def _resolve_file(fname: str, search_dirs: list[str], root_dir: str):
    if os.path.isabs(fname) and os.path.exists(fname):
        return fname
    for d in search_dirs:
        cand = os.path.join(d, os.path.basename(fname))
        if os.path.exists(cand):
            return cand
    cand = os.path.join(L.root(root_dir), fname)
    return cand if os.path.exists(cand) else None


def _actual_sha(path: str, width: int) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:width]


def _entry_for_path(entries_by_path: dict, path: str, root_dir: str):
    rel = L.posix_rel(path, root_dir)
    if rel in entries_by_path:
        return entries_by_path[rel]
    base = os.path.basename(rel)
    for k, v in entries_by_path.items():
        if os.path.basename(k) == base:
            return v
    return None


def derive_inputs(node: dict, payload: dict, entries_by_path: dict,
                  root_dir: str) -> list[dict]:
    """从 payload 内嵌指纹恢复声明的上游输入（seed 的 inferred_inputs）。"""
    specs = node["decl"] if isinstance(node["decl"], list) else [node["decl"]]
    root_abs = L.root(root_dir)
    out = []
    for spec in specs:
        kind = spec["kind"]
        if kind in ("INTERNAL", "NO_DECL"):
            continue
        width = spec.get("width", 16)
        search = spec.get("search") or [os.path.join(root_abs, "research", "current")]
        optional = set(spec.get("optional_missing") or [])
        if kind == "EXTERNAL_FILE":
            declared = _dig(payload, spec["path"])
            if not isinstance(declared, dict):
                continue
            for fname, dsha in sorted(declared.items()):
                if fname in optional:
                    out.append({"file": fname, "declared_sha": dsha,
                                "status": "OPTIONAL_MISSING", "sha_match": None,
                                "artifact_id": None, "label": None, "sha256": None})
                    continue
                fp = _resolve_file(fname, search, root_dir)
                if not fp:
                    out.append({"file": fname, "declared_sha": dsha,
                                "status": "UNRESOLVED", "sha_match": False,
                                "artifact_id": None, "label": None, "sha256": None})
                    continue
                actual = _actual_sha(fp, width)
                ent = _entry_for_path(entries_by_path, fp, root_dir)
                out.append({
                    "file": fname, "declared_sha": dsha, "actual_sha": actual,
                    "sha_match": actual == dsha,
                    "status": "RESOLVED" if actual == dsha else "SHA_MISMATCH",
                    "artifact_id": (L.artifact_identity(ent["path"])[0] if ent else None),
                    "label": (L.artifact_identity(ent["path"])[1] if ent else None),
                    "sha256": (ent["sha256"] if ent else None),
                })
        elif kind == "EXTERNAL_SINGLE":
            dsha = _dig(payload, spec["path"])
            fname = _dig(payload, spec["file_key"]) if spec.get("file_key") else spec.get("file")
            if not dsha or not fname:
                out.append({"file": fname or "UNKNOWN", "declared_sha": dsha,
                            "status": "UNRESOLVED", "sha_match": False,
                            "artifact_id": None, "label": None, "sha256": None})
                continue
            fp = _resolve_file(fname, search, root_dir)
            if not fp:
                out.append({"file": fname, "declared_sha": dsha,
                            "status": "UNRESOLVED", "sha_match": False,
                            "artifact_id": None, "label": None, "sha256": None})
                continue
            actual = _actual_sha(fp, width)
            ent = _entry_for_path(entries_by_path, fp, root_dir)
            out.append({
                "file": fname, "declared_sha": dsha, "actual_sha": actual,
                "sha_match": actual == dsha,
                "status": "RESOLVED" if actual == dsha else "SHA_MISMATCH",
                "artifact_id": (L.artifact_identity(ent["path"])[0] if ent else None),
                "label": (L.artifact_identity(ent["path"])[1] if ent else None),
                "sha256": (ent["sha256"] if ent else None),
            })
    return out


def build_report(root_dir: str | None = None) -> dict:
    root_abs = L.root(root_dir)
    mod = _load_chain_module(root_dir)
    chain = mod.CHAIN
    events = L.load_events(root_dir)
    proj = L.replay(events)
    # path → 账本版本
    by_path = {}
    by_basename = {}
    for aid, art in proj["artifacts"].items():
        for label, v in art["versions"].items():
            by_path[v["path"]] = {"artifact_id": aid, "label": label, **v}
            by_basename.setdefault(os.path.basename(v["path"]), []).append(
                {"artifact_id": aid, "label": label, **v})
    nodes = []
    counts = {}
    for node in sorted(chain, key=lambda n: n.get("order", 0)):
        art = node["artifact"]
        rel = "research/current/%s" % art
        led = by_path.get(rel)
        if not led and by_basename.get(art):
            led = by_basename[art][0]
        entry = {"order": node.get("order"), "artifact": art,
                 "artifact_id": led["artifact_id"] if led else None,
                 "label": led["label"] if led else None,
                 "sha256": led["sha256"] if led else None}
        if not led:
            entry.update({"status": "UNKNOWN", "reason": "产物不在账本中",
                          "inputs_declared": []})
            counts["UNKNOWN"] = counts.get("UNKNOWN", 0) + 1
            nodes.append(entry)
            continue
        if node.get("frozen") or node.get("superseded"):
            entry.update({
                "status": "FROZEN_SKIP",
                "reason": ("SUPERSEDED by %s" % node.get("superseded_by")
                           if node.get("superseded") else "历史基线冻结"),
                "inputs_declared": led.get("inferred_inputs") or [],
            })
            counts["FROZEN_SKIP"] = counts.get("FROZEN_SKIP", 0) + 1
            nodes.append(entry)
            continue
        specs = node["decl"] if isinstance(node["decl"], list) else [node["decl"]]
        kinds = {s["kind"] for s in specs}
        payload = L.load_json(os.path.join(root_abs, rel))
        declared = derive_inputs(node, payload, by_path, root_dir)
        entry["inputs_declared"] = declared
        if kinds <= {"INTERNAL"}:
            status = "INTERNAL_SKIP"
            reason = "仅内部 payload 自证摘要，无上游依赖"
        elif kinds <= {"NO_DECL"}:
            status = "UNKNOWN"
            reason = "无声明字段（NO_DECL），依赖未知"
        elif not declared:
            status = "UNKNOWN"
            reason = "声明字段为空/无法解析"
        else:
            bad = [d for d in declared if d.get("status") not in ("RESOLVED", "OPTIONAL_MISSING")]
            status = "COVERED" if not bad else "PARTIAL"
            reason = None if not bad else "存在未解析/指纹不一致的上游声明"
        entry["status"] = status
        if reason:
            entry["reason"] = reason
        counts[status] = counts.get(status, 0) + 1
        nodes.append(entry)
    covered = counts.get("COVERED", 0)
    return {
        "schema_version": "v0_1",
        "generated_by": "research/governance/chain_coverage.py",
        "source_chain": "research/scripts/check_derived_chain_v0_1.py::CHAIN",
        "chain_node_count": len(chain),
        "status_counts": counts,
        "covered_nodes": covered,
        "coverage_ratio": round(covered / len(chain), 4) if chain else 0.0,
        "unknown_or_uncovered": [n["artifact"] for n in nodes
                                 if n["status"] not in ("COVERED", "INTERNAL_SKIP")],
        "note": ("未覆盖节点如实标 UNKNOWN / NO_DECL / FROZEN_SKIP / PARTIAL；"
                 "CHAIN 保留，不因未覆盖删除；直到 14 节点 100% 覆盖且等价夹具通过才可退役。"),
        "nodes": nodes,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    report = build_report(None)
    text = L.canonical_json(report)
    out = os.path.join(L.DEFAULT_ROOT, L.CHAIN_COVERAGE_REL)
    if args.write:
        L.write_text_lf(out, text)
        print("已写 %s：%d 节点，status=%s，covered=%d/%d"
              % (L.CHAIN_COVERAGE_REL, report["chain_node_count"],
                 report["status_counts"], report["covered_nodes"],
                 report["chain_node_count"]))
        return 0
    if not os.path.isfile(out):
        print("FAIL: 缺少 %s" % L.CHAIN_COVERAGE_REL)
        return 1
    with io.open(out, encoding="utf-8", newline="") as fh:
        got = fh.read()
    if got != text:
        print("FAIL: %s 与当前账本/CHAIN 重算结果不一致" % L.CHAIN_COVERAGE_REL)
        return 1
    print("PASS: chain coverage 报告一致（%d 节点，covered=%d/%d，未覆盖=%s）"
          % (report["chain_node_count"], report["covered_nodes"],
             report["chain_node_count"], report["unknown_or_uncovered"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
