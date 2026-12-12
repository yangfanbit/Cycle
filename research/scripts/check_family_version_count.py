#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_family_version_count.py —— 「同族版本数不得增加」只读门禁（§4.1 迁移期）。

## 为什么存在

`AGENTS.md` §4.1 原来的写法是「工作树内同一个 artifact 只保留一个现行版本」，
但 `research/current/` 与 `research/research/reports/` 至今仍有大量同族多版本并存。
把这句话当成已实现的事实，等于让条文与仓库互相说谎。

2026-12-11 起改为**诚实的迁移期口径**（见 §4.1）：按族逐步归档，清完一批再收口，
但有一条可以机器判定的硬约束 —— **同族版本数不得增加**。

本脚本就是这条约束的执行者：拿当前各族版本文件清单与
`contracts/artifact_family_baseline.json`（基线）比对，

- **出现基线里没有的版本文件** → FAIL（新增版本必须同批更新基线并说明原因）；
- 版本文件消失（已归档）→ WARN（提示收口更新基线）；
- 新族一次出现多个版本 → FAIL（新产物应从 v0_1 单版本开始）。

## 用法

    --check           # CI：只读，比对基线
    --seed-baseline   # 人工：把当前状态写成新基线（**只允许在归档/收口后运行**）

## 边界

- 只读 `research/current` / `research/research/reports`；`--seed-baseline` 只写基线文件。
- 不判断哪一版是现行版（那是 `POINTERS.json` 的职责），只拦「悄悄多出一版」。
- 跳过 `market_snapshots/`（快照有自己的 `index.json`）与 `candidates_archive/`（历史存档）。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
BASELINE = os.path.join(ROOT, "contracts", "artifact_family_baseline.json")

ROOTS = [
    ("research/current", {"market_snapshots", "candidates_archive", "fixtures"}),
    ("research/research/reports", set()),
]

_VERSION_RE = re.compile(r"_v(\d+)_(\d+)$")
_VERSION1_RE = re.compile(r"_v(\d+)$")


def _posix(path: str) -> str:
    return path.replace(os.sep, "/")


def _family(name: str) -> str:
    stem = name[:-5] if name.endswith(".json") else name
    return _VERSION1_RE.sub("", _VERSION_RE.sub("", stem))


def _is_versioned(name: str) -> bool:
    stem = name[:-5] if name.endswith(".json") else name
    return bool(_VERSION_RE.search(stem) or _VERSION1_RE.search(stem))


def scan() -> dict[str, list[str]]:
    """返回 {"<root>::<family>": [文件名…]}（已排序）。"""
    out: dict[str, list[str]] = {}
    for rel_root, skip in ROOTS:
        base = os.path.join(ROOT, rel_root)
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            path = os.path.join(base, name)
            if not os.path.isfile(path) or not name.endswith(".json"):
                continue
            if not _is_versioned(name):
                continue
            key = "%s::%s" % (rel_root, _family(name))
            out.setdefault(key, []).append(name)
    return out


def _load_baseline():
    if not os.path.isfile(BASELINE):
        return None
    with io.open(BASELINE, encoding="utf-8") as fh:
        return json.load(fh)


def _write_baseline(families: dict[str, list[str]]) -> None:
    doc = {
        "baseline_version": "v0_1",
        "adopted_at": "2026-12-11",
        "note": (
            "AGENTS.md §4.1 迁移期口径的执行基线：记录此刻各族在 worktree 里的版本文件清单。"
            "此后**出现基线里没有的版本文件即 CI 失败**；归档使版本减少时运行 --seed-baseline 收口。"
            "新增版本只能以「新增文件 + 同批更新本文件 + 写明原因」的方式进入。"
        ),
        "policy": "只拦新增（fail on added files）；减少只 WARN（提示收口）。",
        "families": {k: sorted(v) for k, v in sorted(families.items())},
    }
    with io.open(BASELINE, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="同族版本数不得增加（§4.1 迁移期门禁）")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="CI：只读比对基线")
    g.add_argument("--seed-baseline", action="store_true", help="人工：把当前状态写成新基线")
    args = ap.parse_args(argv)

    current = scan()
    total_files = sum(len(v) for v in current.values())
    multi = {k: v for k, v in current.items() if len(v) > 1}

    if args.seed_baseline:
        old = _load_baseline()
        _write_baseline(current)
        print("已写入 %s：%d 族 / %d 个版本文件（其中多版本族 %d）"
              % (_posix(os.path.relpath(BASELINE, ROOT)), len(current), total_files, len(multi)))
        if old:
            oldf = old.get("families", {})
            for key in sorted(set(oldf) | set(current)):
                a = set(oldf.get(key, []))
                b = set(current.get(key, []))
                if b - a:
                    print("  ↑ %s 新增 %s" % (key, sorted(b - a)))
                if a - b:
                    print("  ↓ %s 减少 %s" % (key, sorted(a - b)))
        return 0

    baseline = _load_baseline()
    if baseline is None:
        print("FAIL 未找到 %s —— 先运行 --seed-baseline" % _posix(os.path.relpath(BASELINE, ROOT)))
        return 1

    base = {k: set(v) for k, v in (baseline.get("families") or {}).items()}
    fails, warns = [], []
    for key in sorted(set(base) | set(current)):
        cur = set(current.get(key, []))
        old = base.get(key, set())
        added = sorted(cur - old)
        if added:
            if key not in base:
                if len(cur) > 1:
                    fails.append("新族一次出现多版本（应从单版本开始）：%s → %s"
                                 % (key, sorted(cur)))
                else:
                    warns.append("新族未登记（确认后运行 --seed-baseline）：%s → %s"
                                 % (key, sorted(cur)))
            else:
                fails.append("同族版本数增加：%s 基线 %d → 现在 %d，新增 %s"
                             % (key, len(old), len(cur), added))
        removed = sorted(old - cur)
        if removed:
            warns.append("同族版本减少（已归档？运行 --seed-baseline 收口）：%s 减少 %s"
                         % (key, removed))

    for w in warns:
        print("WARN " + w)
    if fails:
        for f in fails:
            print("FAIL " + f)
        print("--check：%d 项 FAIL" % len(fails))
        return 1
    print("--check PASS：%d 族 / %d 个版本文件 · 无新增版本（多版本族 %d，按 §4.1 迁移期逐步归档）"
          % (len(current), total_files, len(multi)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
