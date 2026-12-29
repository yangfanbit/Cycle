#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit_consumption_refs.py —— Product 直连 Research 产物的**只读消费审计**（A-1 / A-7）。

## 为什么存在

`AGENTS.md` §5.1 只举了 7 个「允许消费」的例子，而 `src/` 实际直连了几十个产物文件。
清单与实现长期脱节，且**没有任何校验**：升一个 artifact 版本要靠人记住所有 import。

本脚本把「谁在消费什么」变成**可生成、可对账**的产物：

    src/**/*.{ts,tsx}
      → 扫描 @exports / @current / @observation / @market / @artifacts 别名 import
      → contracts/consumption_manifest.json（key / file / version / consumers / sha256）

## 用法

    python research/scripts/audit_consumption_refs.py --write        # 生成/更新 manifest
    python research/scripts/audit_consumption_refs.py --check        # CI 对账（只读）

`--check` 的失败条件（任一即退出 1）：

1. `src/` 出现**未登记**的直连 import（重新生成的 manifest 与已提交文件不一致）；
2. import 指向的文件不存在；
3. key 冲突。

## Stage D 口径

`contracts/consumption_baseline.json` / `consumption_registrations.json` /
`consumption_legacy_allowlist.json` 已退役（设计 §5.2）：
- 新增直连由 `research/governance/check_consumption_boundary.py`（G4 AST）判红；
- 双版本并存由账本 `legacy` 别名（带 `owner/expires_on`）与 G4 过期检查表达；
- 本脚本只负责生成 / 对账 `consumption_manifest.json` 这一生成视图。

## 边界

- **只读**（`--write` 只写 manifest）。
- 不改任何 Research 产物 / 冻结文档。
- 允许清单外但仍在允许目录内的直连**只报告 WARN**，不判红。
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
SRC = os.path.join(ROOT, "src")
MANIFEST = os.path.join(ROOT, "contracts", "consumption_manifest.json")

# 别名 → 仓库内目录（与 tsconfig.json / vite.config.ts 保持一致）
ALIASES = {
    "@exports": "exports",
    "@current": "research/current",
    "@observation": "research/research/reports",
    "@market": "research/current/market_snapshots",
    "@artifacts": "research/artifacts",
}

_ALIAS_RE = r"@(?:exports|current|observation|market|artifacts)/[^'\"]+"
IMPORT_PATTERNS = [
    re.compile(r"""\bfrom\s+['"](%s)['"]""" % _ALIAS_RE),
    re.compile(r"""\bimport\s+['"](%s)['"]""" % _ALIAS_RE),
    re.compile(r"""\bimport\s*\(\s*['"](%s)['"]\s*\)""" % _ALIAS_RE),
]

# AGENTS.md §5.1 的「允许消费」范围（目录级；用于把清单外的直连**逐条报出**）
DECLARED_ALLOWLIST = [
    "exports/",
    "research/current/current_candidates.json",
    "research/current/market_snapshots/",
    "research/research/reports/structural_analogy_explanations_",
    "research/research/reports/time_observation_patterns_",
    "research/research/reports/historical_driver_canonicalization_",
    "research/research/reports/kline_confirmation_",
    "research/research/reports/early_observation_",
    "research/artifacts/",  # Stage C 账本载荷目录（仅通过生成的访问层消费）
]

_VERSION_RE = re.compile(r"_v(\d+)_(\d+)$")
_VERSION1_RE = re.compile(r"_v(\d+)$")


def _posix(path: str) -> str:
    return path.replace(os.sep, "/")


def _iter_src_files():
    for base, _dirs, files in os.walk(SRC):
        for name in sorted(files):
            if name.endswith((".ts", ".tsx")):
                yield os.path.join(base, name)


def _read_text(path: str) -> str:
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _strip_version(stem: str) -> str:
    stem = _VERSION_RE.sub("", stem)
    return _VERSION1_RE.sub("", stem)


def _filename_version(name: str):
    stem = name[:-5] if name.endswith(".json") else name
    m = _VERSION_RE.search(stem)
    if m:
        return "v%s_%s" % (m.group(1), m.group(2))
    m = _VERSION1_RE.search(stem)
    if m:
        return "v%s" % m.group(1)
    return None


def _document_version(path: str):
    """从产物内容里取「版本字段」；读不到就退回文件名版本。"""
    fname = os.path.basename(path)
    try:
        with io.open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        doc = None
    if isinstance(doc, dict):
        for key in ("artifact_version", "timeline_export_version", "index_version"):
            if key in doc and isinstance(doc[key], (str, int, float)):
                return {"field": key, "value": doc[key]}
    fv = _filename_version(fname)
    return {"field": "filename", "value": fv} if fv else None


def _key_for(alias: str, rel: str) -> str:
    # ★ 2026-12-25：research/artifacts/<artifact_id>/<sha256>.json 的唯一 key
    # 就是 artifact_id（文件名是内容寻址 sha，不含版本后缀）。
    if alias == "@artifacts":
        parts = rel.split("/")
        if len(parts) >= 2:
            return parts[0]
    stem = rel[:-5] if rel.endswith(".json") else rel
    stem = _strip_version(stem)
    return stem.replace("/", ".") or alias.lstrip("@") + ".index"


_LEDGER_FAMILIES: dict | None = None


def _ledger_families() -> dict:
    """账本 current 投影里的 artifact family（多块同族产物以账本登记为准）。"""
    global _LEDGER_FAMILIES
    if _LEDGER_FAMILIES is None:
        _LEDGER_FAMILIES = {}
        path = os.path.join(ROOT, "research", "registry", "current.json")
        if os.path.isfile(path):
            try:
                with io.open(path, encoding="utf-8") as fh:
                    doc = json.load(fh)
                for aid, art in (doc.get("artifacts") or {}).items():
                    fam = (art or {}).get("family")
                    if fam:
                        _LEDGER_FAMILIES[aid] = fam
            except (OSError, ValueError):
                _LEDGER_FAMILIES = {}
    return _LEDGER_FAMILIES


def _family_for(rel: str) -> str:
    """family = 文件名去掉版本后缀（跨目录同名视为同族，便于双版本检测）。"""
    parts = rel.replace("\\", "/").split("/")
    if len(parts) >= 3 and parts[0] == "research" and parts[1] == "artifacts":
        aid = parts[2]
        # 账本发布的多块同族产物（如 stage_replay_index + stage_replay_year_*）：
        # family 由账本事件登记，须与账本投影一致；无登记时退回 artifact_id。
        return _ledger_families().get(aid, aid)
    stem = os.path.basename(rel)
    stem = stem[:-5] if stem.endswith(".json") else stem
    return _strip_version(stem)


def _is_declared_allowlisted(rel: str) -> bool:
    return any(rel == p or rel.startswith(p) for p in DECLARED_ALLOWLIST)


def scan() -> dict:
    """扫描 src，返回结构化清单（不写文件）。"""
    artifacts: dict[str, dict] = {}
    missing: list[dict] = []

    for path in _iter_src_files():
        consumer = _posix(os.path.relpath(path, ROOT))
        text = _read_text(path)
        specs = set()
        for pat in IMPORT_PATTERNS:
            specs.update(pat.findall(text))
        for spec in sorted(specs):
            alias, rel = spec.split("/", 1)
            target_rel = _posix(os.path.join(ALIASES[alias], rel))
            target_abs = os.path.join(ROOT, target_rel)
            if not os.path.isfile(target_abs):
                missing.append({"spec": spec, "consumer": consumer})
                continue
            entry = artifacts.setdefault(target_rel, {
                "key": _key_for(alias, rel),
                "alias": alias,
                "file": target_rel,
                "family": _family_for(target_rel),
                "declared_allowlisted": _is_declared_allowlisted(target_rel),
                "consumers": [],
                "imports": [],
                "missing": False,
            })
            if consumer not in entry["consumers"]:
                entry["consumers"].append(consumer)
            if spec not in entry["imports"]:
                entry["imports"].append(spec)

    rows = []
    for target_rel in sorted(artifacts):
        entry = artifacts[target_rel]
        entry["consumers"].sort()
        entry["imports"].sort()
        version = _document_version(os.path.join(ROOT, target_rel))
        rows.append({
            "key": entry["key"],
            "alias": entry["alias"],
            "file": entry["file"],
            "family": entry["family"],
            "version": version,
            "declared_allowlisted": entry["declared_allowlisted"],
            "sha256": _sha256(os.path.join(ROOT, target_rel)),
            "consumers": entry["consumers"],
            "imports": entry["imports"],
        })

    # key 冲突（同一 family 两个版本同时被 import）→ 用版本后缀消歧，保证 key 唯一。
    # ★ 这里只做「可见化 + 消歧」；**不**替产品决定哪一版是现行版（A-7 只报冲突）。
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["key"]] = counts.get(row["key"], 0) + 1
    for row in rows:
        if counts[row["key"]] > 1:
            suffix = (row["version"] or {}).get("value") or "unversioned"
            row["key"] = "%s@%s" % (row["key"], suffix)

    seen: dict[str, str] = {}
    duplicate_keys = []
    for row in rows:
        if row["key"] in seen:
            duplicate_keys.append("%s ↔ %s" % (seen[row["key"]], row["file"]))
        else:
            seen[row["key"]] = row["file"]

    return {
        "manifest_version": "v0_1",
        "generated_by": "research/scripts/audit_consumption_refs.py",
        "scan": {
            "roots": ["src"],
            "aliases": ALIASES,
            "includes_tests": True,
        },
        "summary": {
            "artifact_files": len(rows),
            "import_lines": sum(len(r["imports"]) for r in rows),
            "consumer_files": len({c for r in rows for c in r["consumers"]}),
            "outside_declared_allowlist": [r["file"] for r in rows if not r["declared_allowlisted"]],
        },
        "duplicate_keys": duplicate_keys,
        "missing": sorted(missing, key=lambda x: (x["consumer"], x["spec"])),
        "artifacts": rows,
    }


def _diff_manifest(current: dict) -> list[str]:
    if not os.path.isfile(MANIFEST):
        return ["未找到 %s —— 先运行 --write 生成基线" % _posix(os.path.relpath(MANIFEST, ROOT))]
    with io.open(MANIFEST, encoding="utf-8") as fh:
        committed = json.load(fh)
    if committed == current:
        return []
    problems = []
    old = {r["file"]: r for r in committed.get("artifacts", [])}
    new = {r["file"]: r for r in current.get("artifacts", [])}
    for f in sorted(set(new) - set(old)):
        problems.append("新增未登记直连 import：%s（consumers=%s）"
                        % (f, ", ".join(new[f]["consumers"])))
    for f in sorted(set(old) - set(new)):
        problems.append("已登记 import 消失（请同步 manifest）：%s" % f)
    for f in sorted(set(old) & set(new)):
        if old[f] != new[f]:
            problems.append("消费关系变化（请重新 --write）：%s" % f)
    if not problems:
        problems.append("manifest 与源码不一致（顺序/摘要等差异）→ 请重新 --write")
    return problems


def _print_manifest_summary(m: dict) -> None:
    s = m["summary"]
    print("消费清单：%d 个产物文件 / %d 条 import / %d 个消费文件"
          % (s["artifact_files"], s["import_lines"], s["consumer_files"]))
    outside = s["outside_declared_allowlist"]
    if outside:
        print("WARN 允许清单（AGENTS.md §5.1）之外的直连 %d 项：" % len(outside))
        for f in outside:
            print("  - %s" % f)
    else:
        print("允许清单之外的直连：0 项")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Product 直连 Research 产物的只读消费审计")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true", help="生成/更新 contracts/consumption_manifest.json")
    g.add_argument("--check", action="store_true", help="CI 对账（只读）")
    args = ap.parse_args(argv)

    manifest = scan()

    if args.write:
        os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
        with io.open(MANIFEST, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=2, sort_keys=False)
            fh.write("\n")
        _print_manifest_summary(manifest)
        if manifest["duplicate_keys"]:
            print("FAIL key 冲突：%s" % manifest["duplicate_keys"])
            return 1
        if manifest["missing"]:
            for item in manifest["missing"]:
                print("FAIL import 指向的文件不存在：%s ← %s"
                      % (item["spec"], item["consumer"]))
            return 1
        print("已写入 %s" % _posix(os.path.relpath(MANIFEST, ROOT)))
        return 0

    # ---------- --check ----------
    fails: list[str] = []
    warnings: list[str] = []

    if manifest["duplicate_keys"]:
        fails.extend("key 冲突：%s" % x for x in manifest["duplicate_keys"])
    for item in manifest["missing"]:
        fails.append("import 指向的文件不存在：%s ← %s" % (item["spec"], item["consumer"]))

    drift = _diff_manifest(manifest)
    fails.extend(drift)

    outside = manifest["summary"]["outside_declared_allowlist"]
    if outside:
        warnings.append("允许清单之外的直连 %d 项（仅可见，暂不判红）：%s"
                        % (len(outside), ", ".join(outside)))

    _print_manifest_summary(manifest)
    for w in warnings:
        print("WARN " + w)
    if fails:
        for f in fails:
            print("FAIL " + f)
        print("--check：%d 项 FAIL" % len(fails))
        return 1
    print("--check PASS：消费清单与源码一致")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
