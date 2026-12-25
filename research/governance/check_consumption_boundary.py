# -*- coding: utf-8 -*-
"""check_consumption_boundary.py —— G4 消费边界 + 直连禁止（TypeScript AST 扫描）。

规则（AGENTS.md §5.1 + 设计 §3.7）：
- 运行时代码只能通过生成的访问层 `src/data/artifacts.generated.ts` 读取产物；
  其它非测试文件出现 `@exports / @current / @observation / @market / @artifacts`
  别名 import、指向 `research/` / `exports/` 的相对/绝对路径 import、非字面量
  动态 `import()` / `require()` / `import.meta.glob`、生产代码 `fetch` /
  `new URL` 读取产物、或生产代码 import 测试路径 helper → FAIL；
- `src/**/__tests__/`（以及 `*.test.ts(x)` / `*.spec.ts(x)`）的合法直连**按路径规则豁免**，
  由扫描自动列入报告，**不写手工白名单**；但指向的文件必须存在，且 legacy 别名过期仍判红；
- 访问层 import / glob 必须能在账本中解析到未撤回版本且 sha256 与磁盘一致；
- 报告写入 `research/registry/consumption_boundary_v0_1.json`（`--write`）；
  `--check` 只读比对报告与当前源码，且任何 violation 都判红。

扫描实现：调用同目录 `ast_import_scan.mjs`（Node + TypeScript Compiler API），
对每个 `.ts/.tsx/.js/.jsx/.mjs/.cjs` 生成真实 AST，不再用正则匹配字面量 import。
`fetch` 属于**运行时不联网**风险：其目标即使 AST 可解析也无法证明运行时不会拼接；
因此生产代码一律禁止 `fetch`（测试文件豁免）。`new URL` 对字面量产物路径判红，
对以 `import.meta.url` 为基准的非字面量参数也判红（无法静态验证边界）。

用法：
  python research/governance/check_consumption_boundary.py --write
  python research/governance/check_consumption_boundary.py --check
"""
from __future__ import annotations

import argparse
import glob
import io
import json
import os
import re
import subprocess
import sys

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
if GOV_DIR not in sys.path:
    sys.path.insert(0, GOV_DIR)
import ledger as L  # noqa: E402

REPORT_REL = "research/registry/consumption_boundary_v0_1.json"
AST_SCRIPT = os.path.join(GOV_DIR, "ast_import_scan.mjs")
ALIASES = {
    "@exports": "exports",
    "@current": "research/current",
    "@observation": "research/research/reports",
    "@market": "research/current/market_snapshots",
    "@artifacts": "research/artifacts",
}
ACCESS_LAYER = "src/data/artifacts.generated.ts"
COMPAT_LAYER = "src/data/artifacts.ts"


def _run_ast_scan(root_abs):
    node = os.environ.get("THREEC_NODE") or "node"
    if not os.path.isfile(AST_SCRIPT):
        raise RuntimeError("缺少 AST 扫描脚本：%s" % AST_SCRIPT)
    try:
        proc = subprocess.run(
            [node, AST_SCRIPT, root_abs],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise RuntimeError("未找到 Node（AST 扫描需要 Node + TypeScript）：%s" % node)
    if proc.returncode != 0:
        raise RuntimeError("AST 扫描失败（node rc=%d）：%s"
                           % (proc.returncode, (proc.stderr or "").strip()[:400]))
    try:
        return json.loads(proc.stdout)
    except ValueError as exc:
        raise RuntimeError("AST 扫描输出不是合法 JSON：%s" % exc)


def _is_test_path(rel: str) -> bool:
    parts = rel.replace("\\", "/").split("/")
    if "__tests__" in parts:
        return True
    base = parts[-1]
    return bool(re.search(r"\.(test|spec)\.[jt]sx?$", base))


def _is_test_file(rel: str) -> bool:
    return _is_test_path(rel)


def _resolve_spec(root_abs, src_rel, spec):
    if not isinstance(spec, str) or not spec:
        return None
    if spec.startswith("@"):
        for alias, base in ALIASES.items():
            if spec == alias or spec.startswith(alias + "/"):
                rest = spec[len(alias):].lstrip("/")
                return (base + ("/" + rest if rest else "")).replace("\\", "/")
        return None
    if spec.startswith("/"):
        cand = spec.lstrip("/")
        if cand.startswith("research/") or cand.startswith("exports/"):
            return cand
        return None
    if spec.startswith("./") or spec.startswith("../"):
        base_dir = os.path.dirname(os.path.join(root_abs, src_rel))
        cand = os.path.abspath(os.path.join(base_dir, spec))
        rel = os.path.relpath(cand, root_abs).replace(os.sep, "/")
        if rel == ".." or rel.startswith("../"):
            return None
        return rel
    return None


def _is_artifact_target(target: str) -> bool:
    return target.startswith("research/") or target.startswith("exports/")


def _ledger_matches(proj, versions_by_path, target, target_abs) -> bool:
    if proj is None:
        return True
    cands = versions_by_path.get(target) or []
    if not cands:
        return False
    disk_sha = L.sha256_file(target_abs)
    for c in cands:
        if c.get("status") == "RETRACTED":
            continue
        if disk_sha == c["sha256"]:
            return True
    return False


def scan(root_dir=None) -> dict:
    root_abs = L.root(root_dir)
    events = None
    proj = None
    try:
        events = L.load_events(root_abs)
        proj = L.replay(events)
    except L.LedgerError:
        events = None
    versions_by_path = {}
    if proj:
        for aid, art in proj["artifacts"].items():
            for label, v in art["versions"].items():
                versions_by_path.setdefault(v["path"], []).append(
                    {"artifact_id": aid, "label": label, **v})

    ast_doc = _run_ast_scan(root_abs)
    files = ast_doc.get("files") or []
    today = L.today_iso()
    violations, test_imports, access_imports, access_globs = [], [], [], []
    seen_test, seen_access, seen_globs = set(), set(), set()

    for entry in files:
        rel = entry["file"]
        is_test = _is_test_file(rel)
        if not is_test:
            for pe in entry.get("parse_errors") or []:
                violations.append("无法解析 %s:%s（%s）——无法验证消费边界"
                                  % (rel, pe.get("line"), pe.get("message")))
        for ref in entry.get("refs") or []:
            kind = ref.get("kind")
            spec = ref.get("specifier")
            dynamic = bool(ref.get("dynamic")) or spec is None
            line = ref.get("line")
            loc = "%s:%s" % (rel, line)

            if kind == "fetch":
                if is_test:
                    continue
                violations.append(
                    "直连禁止：%s 生产代码调用 fetch（%s）——产品运行时不联网，"
                    "且 fetch 目标无法静态判定为安全"
                    % (loc, "参数非字面量" if dynamic else repr(spec)))
                continue

            if kind == "new_url":
                if is_test:
                    continue
                if dynamic:
                    if ref.get("base_import_meta_url"):
                        violations.append(
                            "直连禁止：%s new URL 参数非字面量（以 import.meta.url 为基准，"
                            "无法静态验证边界）" % loc)
                    continue
                target = _resolve_spec(root_abs, rel, spec)
                if target and _is_artifact_target(target):
                    violations.append(
                        "直连禁止：%s new URL 读取产物 %s（目标 %s）" % (loc, spec, target))
                continue

            if kind == "import_meta_glob":
                if is_test:
                    continue
                if dynamic:
                    violations.append(
                        "直连禁止：%s import.meta.glob 参数非字面量（无法静态判定目标）" % loc)
                    continue
                target = _resolve_spec(root_abs, rel, spec)
                if not target or not _is_artifact_target(target):
                    continue
                if rel == COMPAT_LAYER:
                    violations.append(
                        "%s：兼容层不得直连 %s（请由 artifacts.generated.ts 承接）" % (loc, spec))
                    continue
                if rel != ACCESS_LAYER:
                    violations.append(
                        "直连禁止：%s 使用 import.meta.glob 读取 %s（目标 %s）"
                        % (loc, spec, target))
                    continue
                pattern_abs = os.path.join(root_abs, *target.split("/"))
                matches = sorted(p for p in glob.glob(pattern_abs) if os.path.isfile(p))
                if not matches:
                    violations.append("%s：访问层 glob 未匹配任何文件 %s" % (loc, spec))
                for m in matches:
                    mrel = os.path.relpath(m, root_abs).replace(os.sep, "/")
                    key = (rel, mrel)
                    if key in seen_globs:
                        continue
                    seen_globs.add(key)
                    access_globs.append({"file": rel, "specifier": spec,
                                         "target": mrel, "exists": True,
                                         "kind": "import_meta_glob", "line": line})
                    if proj is not None and not _ledger_matches(
                            proj, versions_by_path, mrel, m):
                        violations.append(
                            "访问层 glob 目标不在账本或 sha 不匹配：%s" % mrel)
                continue

            # import / export / dynamic_import / require
            if dynamic:
                if is_test:
                    continue
                violations.append(
                    "直连禁止：%s %s 参数非字面量（禁止变量/拼接/模板动态加载，"
                    "无法静态判定目标）" % (loc, kind))
                continue
            target = _resolve_spec(root_abs, rel, spec)
            if not is_test:
                if _is_test_path(spec) or (target and _is_test_path(target)):
                    violations.append(
                        "直连禁止：%s 生产代码 import 测试路径 helper %s"
                        "（__tests__ 豁免不得被生产代码中转利用）" % (loc, spec))
                    continue
            if not target:
                continue
            if not _is_artifact_target(target):
                continue
            target_abs = os.path.join(root_abs, *target.split("/"))
            exists = os.path.isfile(target_abs)
            if is_test:
                key = (rel, spec)
                if key not in seen_test:
                    seen_test.add(key)
                    test_imports.append({
                        "file": rel, "specifier": spec, "target": target,
                        "exists": exists, "kind": kind, "line": line})
                if not exists:
                    violations.append("%s：测试直连目标不存在 %s" % (loc, spec))
                continue
            if rel == COMPAT_LAYER:
                violations.append(
                    "%s：兼容层不得直连 %s（请由 artifacts.generated.ts 承接）" % (loc, spec))
                continue
            if rel != ACCESS_LAYER:
                violations.append(
                    "直连禁止：%s 直接 import %s（目标 %s）" % (loc, spec, target))
                continue
            if not exists:
                violations.append("%s：访问层 import 目标不存在 %s" % (loc, spec))
                continue
            key = (rel, spec)
            if key not in seen_access:
                seen_access.add(key)
                access_imports.append({
                    "file": rel, "specifier": spec, "target": target,
                    "exists": True, "kind": kind, "line": line})
            if proj is not None and not _ledger_matches(
                    proj, versions_by_path, target, target_abs):
                violations.append(
                    "访问层 import 与账本版本/sha 不匹配：%s" % target)

    # legacy 过期（全局 G4）
    if proj is not None:
        for aid, art in proj["artifacts"].items():
            for alias, a in art["aliases"].items():
                if alias.startswith("legacy") and a.get("expires_on") \
                        and str(a["expires_on"]) < today:
                    violations.append("legacy 别名过期：%s@%s expires_on=%s"
                                      % (aid, alias, a["expires_on"]))
    return {
        "schema_version": "v0_1",
        "generated_by": "research/governance/check_consumption_boundary.py",
        "scanner": ast_doc.get("parser"),
        "typescript_version": ast_doc.get("typescript_version"),
        "rule": ("AST 扫描：非测试文件只允许 src/data/artifacts.generated.ts 直连；"
                 "动态 import/require/glob/fetch/测试 helper 中转均判红；"
                 "src/**/__tests__/ 按路径规则豁免并自动列出"),
        "access_layer": ACCESS_LAYER,
        "compat_layer": COMPAT_LAYER,
        "scanned_files": len(files),
        "access_layer_imports": len(access_imports),
        "access_layer_globs": sorted({g["specifier"] for g in access_globs}),
        "access_layer_glob_files": len(access_globs),
        "violations": sorted(set(violations)),
        "test_direct_imports": sorted(test_imports,
                                      key=lambda r: (r["file"], r["specifier"])),
        "note": ("测试直连不写手工白名单：由扫描自动列出；指向文件必须存在。"
                 "fetch 属运行时联网风险，生产代码一律禁止；"
                 "生产代码 import __tests__ helper 单独判红。"),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    try:
        report = scan(None)
    except RuntimeError as exc:
        print("FAIL:", exc)
        return 1
    text = L.canonical_json(report)
    out = L.p(None, REPORT_REL)
    if args.write:
        L.write_text_lf(out, text)
        print("已写 %s：AST 扫描 %d 文件；访问层 import=%d；glob 文件=%d；"
              "测试直连=%d；violations=%d"
              % (REPORT_REL, report["scanned_files"],
                 report["access_layer_imports"], report["access_layer_glob_files"],
                 len(report["test_direct_imports"]), len(report["violations"])))
        if report["violations"]:
            for v in report["violations"]:
                print("FAIL:", v)
            return 1
        return 0
    fails = []
    if report["violations"]:
        fails.extend(report["violations"])
    if not os.path.isfile(out):
        fails.append("缺少报告 %s" % REPORT_REL)
    else:
        with io.open(out, encoding="utf-8", newline="") as fh:
            if fh.read() != text:
                fails.append("报告与当前源码扫描不一致 → 请重跑 --write")
    if fails:
        for f in fails:
            print("FAIL:", f)
        print("GATE FAIL: consumption boundary（%d 项）" % len(fails))
        return 1
    print("PASS: consumption boundary（AST 扫描 %d 文件；访问层 import=%d；"
          "glob 文件=%d；测试直连=%d 已按路径规则豁免）"
          % (report["scanned_files"], report["access_layer_imports"],
             report["access_layer_glob_files"], len(report["test_direct_imports"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
