#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_archive_manifest_v0_1.py —— 旧版产物归档索引 + 引用回归校验（A-4）。

## 为什么存在

`research/current/` 里同一个 artifact 长期全版本并存（`pattern_discovery` 曾有 15 版），
消费端分不清现行版。A-4 的做法是：**不删字节**，把「确认无 src / 脚本引用」的旧版
`git mv` 到 `research/archive/<kind>/`，并生成 `research/archive/MANIFEST.json`
（原路径 / sha256 / 版本 / 取代关系 / 引用检查结果 / 归档原因）。

本脚本既是**索引生成器**，也是**回归门禁**：

    --write   # 扫描 research/archive/*/ 生成 MANIFEST.json
    --check   # 只读：索引是否最新 + 归档文件是否完整 + 是否仍被 src/scripts 引用

`--check` 的失败条件：

1. 归档文件缺失，或 sha256 与 MANIFEST 不一致（字节被改动）；
2. **原路径又出现了同名文件**（归档后又被复制回工作树）；
3. `src/**` 或**非测试** `research/scripts/*.py` 仍出现归档文件名（「归档了但还有引用」）；
4. archive 目录里有未登记文件（索引遗漏）。

## 边界

- 不删除、不改写任何归档文件；`--write` 只写 MANIFEST.json。
- 测试脚本（`test_*.py`）里作为临时夹具的名字只 WARN，不判红 —— 它们不消费归档文件。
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
ARCHIVE_ROOT = os.path.join(ROOT, "research", "archive")
CURRENT = os.path.join(ROOT, "research", "current")
MANIFEST = os.path.join(ARCHIVE_ROOT, "MANIFEST.json")
SRC = os.path.join(ROOT, "src")
SCRIPTS = os.path.join(ROOT, "research", "scripts")

_KINDS = {
    "pattern_discovery": {
        "original_dir": "research/current",
        "reason": (
            "工作树只保留现行版本；v0_1–v0_9 未被 src/ 或非测试脚本引用。"
            "不删字节、不就地修改；需要时可从 research/archive/ 按 sha256 校验后恢复。"
            "v0_10/v0_11 仍留在 research/current，因为 docs/ 里有可复现命令引用。"
        ),
    },
    "candidate_digest": {
        "original_dir": "research/current",
        "reason": (
            "工作树只保留现行版本 v0_18（AGENTS.md §4 指针）+ **6 个仍被声明为上游的旧版**。"
            "归档 v0_1–v0_8 / v0_16 的依据：src/、research/scripts（含 test_）、contracts、exports "
            "无带引号引用，docs/ 无可复现命令，**且不被任何在库产物的 provenance 声明为上游**。"
            "★ 保留 v0_9–v0_13、v0_17 的原因（首次归档时漏判，已被 check_derived_chain 拦下并还原）："
            "它们分别是 candidate_formation_log_v0_1 / candidate_ledger_snapshots/* / "
            "candidate_ledger_v0_1 / frontier_board_v0_1 里声明的上游文件，移动会让"
            "「声明的上游文件找不到」变红 —— 属 §4.1「有引用的版本保留」。"
            "★ docs/PROJECT_STATE.md 有数处**历史叙述**提到 v0_1–v0_9/v0_13 文件名（无路径、无命令），"
            "本批按「叙述 ≠ 引用」处理。不删字节、不就地修改；可按本 MANIFEST 的 sha256 恢复。"
        ),
    },
}
_VERSION_RE = re.compile(r"_v(\d+)_(\d+)$")
_VERSION1_RE = re.compile(r"_v(\d+)$")


def _posix(path: str) -> str:
    return path.replace(os.sep, "/")


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _strip_version(stem: str) -> str:
    return _VERSION1_RE.sub("", _VERSION_RE.sub("", stem))


def _version(stem: str):
    m = _VERSION_RE.search(stem)
    if m:
        return (int(m.group(1)), int(m.group(2)))
    m = _VERSION1_RE.search(stem)
    return (int(m.group(1)), 0) if m else None


def _load_json(path: str):
    try:
        with io.open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _latest_current(family: str):
    """同 family 在 research/current 中的最高版本文件名（数值比较，不按字典序）。"""
    best = None
    for name in os.listdir(CURRENT):
        if not name.endswith(".json"):
            continue
        stem = name[:-5]
        if _strip_version(stem) != family:
            continue
        v = _version(stem)
        if v is not None and (best is None or v > best[0]):
            best = (v, name)
    return best[1] if best else None


def _contains_quoted(text: str, basename: str) -> bool:
    """只把**带引号的字符串**视为真实引用；docstring / 注释里的裸文件名不算。"""
    return ('"%s"' % basename) in text or ("'%s'" % basename) in text


def _src_references(basename: str) -> list[str]:
    hits = []
    for base, _dirs, files in os.walk(SRC):
        for name in files:
            if not name.endswith((".ts", ".tsx")):
                continue
            path = os.path.join(base, name)
            with io.open(path, encoding="utf-8", errors="ignore") as fh:
                if _contains_quoted(fh.read(), basename):
                    hits.append(_posix(os.path.relpath(path, ROOT)))
    return sorted(hits)


def _script_references(basename: str):
    live, test = [], []
    for name in sorted(os.listdir(SCRIPTS)):
        if not name.endswith(".py"):
            continue
        path = os.path.join(SCRIPTS, name)
        with io.open(path, encoding="utf-8", errors="ignore") as fh:
            if _contains_quoted(fh.read(), basename):
                (test if name.startswith("test_") else live).append(
                    _posix(os.path.relpath(path, ROOT)))
    return sorted(live), sorted(test)


def build_manifest() -> dict:
    entries = []
    known = set()
    for kind in sorted(os.listdir(ARCHIVE_ROOT)):
        kind_dir = os.path.join(ARCHIVE_ROOT, kind)
        if not os.path.isdir(kind_dir) or kind not in _KINDS:
            continue
        meta = _KINDS[kind]
        for name in sorted(os.listdir(kind_dir)):
            if not name.endswith(".json"):
                continue
            archived_abs = os.path.join(kind_dir, name)
            archived_rel = _posix(os.path.relpath(archived_abs, ROOT))
            original_rel = _posix(os.path.join(meta["original_dir"], name))
            known.add(archived_rel)
            doc = _load_json(archived_abs) or {}
            family = _strip_version(name[:-5])
            live_refs, test_refs = _script_references(name)
            entries.append({
                "kind": kind,
                "archived_path": archived_rel,
                "original_path": original_rel,
                "family": family,
                "filename_version": "v%d_%d" % _version(name[:-5]) if _version(name[:-5]) else None,
                "artifact_version": doc.get("artifact_version"),
                "as_of": doc.get("as_of"),
                "generated_at": doc.get("generated_at"),
                "sha256": _sha256(archived_abs),
                "size_bytes": os.path.getsize(archived_abs),
                "superseded_by": _latest_current(family),
                "referenced_by_src": _src_references(name),
                "referenced_by_nontest_scripts": live_refs,
                "referenced_by_test_scripts": test_refs,
                "reason": meta["reason"],
                "status": "ARCHIVED",
            })
    entries.sort(key=lambda e: (e["kind"], e["filename_version"] or ""))
    return {
        "manifest_version": "v0_1",
        "generated_by": "research/scripts/build_archive_manifest_v0_1.py",
        "policy": "不删字节；工作树只物化现行版；归档文件按 sha256 可校验恢复；同一 artifact 两个版本同时被 Product import 由 A-7 拦截。",
        "entries": entries,
    }


def _write_manifest(m: dict) -> None:
    os.makedirs(ARCHIVE_ROOT, exist_ok=True)
    with io.open(MANIFEST, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(m, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def _check(m: dict) -> int:
    fails, warns = [], []
    if not os.path.isfile(MANIFEST):
        print("FAIL 未找到 %s —— 先运行 --write" % _posix(os.path.relpath(MANIFEST, ROOT)))
        return 1
    with io.open(MANIFEST, encoding="utf-8") as fh:
        committed = json.load(fh)
    if committed != m:
        fails.append("MANIFEST.json 与归档目录不一致（新增/删除/改字节）→ 请重新 --write")
    by_path = {e["archived_path"]: e for e in committed.get("entries", [])}
    for entry in committed.get("entries", []):
        archived_abs = os.path.join(ROOT, entry["archived_path"])
        if not os.path.isfile(archived_abs):
            fails.append("归档文件缺失：%s" % entry["archived_path"])
            continue
        if _sha256(archived_abs) != entry["sha256"]:
            fails.append("归档文件字节被改动：%s" % entry["archived_path"])
        if os.path.exists(os.path.join(ROOT, entry["original_path"])):
            fails.append("原路径又出现同名文件（归档后又复制回工作树）：%s" % entry["original_path"])
        if entry.get("referenced_by_src"):
            fails.append("归档文件仍被 src/ 引用：%s ← %s"
                         % (entry["archived_path"], ", ".join(entry["referenced_by_src"])))
        if entry.get("referenced_by_nontest_scripts"):
            fails.append("归档文件仍被非测试脚本引用：%s ← %s"
                         % (entry["archived_path"], ", ".join(entry["referenced_by_nontest_scripts"])))
        if entry.get("referenced_by_test_scripts"):
            warns.append("测试脚本里仍出现归档文件名（临时夹具，不计为引用）：%s ← %s"
                         % (entry["archived_path"], ", ".join(entry["referenced_by_test_scripts"])))
    for entry in m.get("entries", []):
        if entry["archived_path"] not in by_path:
            fails.append("archive 目录有未登记文件：%s" % entry["archived_path"])

    for w in warns:
        print("WARN " + w)
    if fails:
        for f in fails:
            print("FAIL " + f)
        print("--check：%d 项 FAIL" % len(fails))
        return 1
    print("--check PASS：%d 个归档文件 · sha256 一致 · 原路径未复活 · 无 src/非测试脚本引用"
          % len(committed.get("entries", [])))
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="归档索引生成 + 引用回归校验")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    m = build_manifest()
    if args.write:
        _write_manifest(m)
        print("已写入 %s：%d 个归档条目"
              % (_posix(os.path.relpath(MANIFEST, ROOT)), len(m["entries"])))
        for e in m["entries"]:
            print("  %-52s ← %s" % (e["archived_path"], e["original_path"]))
        return 0
    return _check(m)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
