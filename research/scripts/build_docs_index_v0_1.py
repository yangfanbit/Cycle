#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_docs_index_v0_1.py —— docs/INDEX.md 生成 + 新增文档 front-matter 校验（A-5）。

## 为什么存在

`docs/` 有 130+ 份文档，状态文档 3,700+ 行；「哪条规则还有效」只能靠人记。
手写索引会以同样速度腐烂，所以索引**必须生成**（arc42 / living documentation）：

- 索引来源 = 每份文档顶部的 front-matter（可选）：
      ---
      status: current | audit | frozen | deprecated
      owner: ...
      date: YYYY-MM-DD
      supersedes: ...
      ---
- 没有 front-matter 的文档保持 `UNCLASSIFIED`（历史文档不强制回填）；
- 文件名带 `_v0_N` 且存在更高版本同名文档时，索引生成 `superseded_by`（事实，不是评价）。

## 用法

    --seed-baseline   # 首次启用：把「当前没有 front-matter 的文档」登记为基线
    --write           # 生成 docs/INDEX.md
    --check           # CI：索引是否最新 + **新增文档**必须带合法 front-matter

## 边界

- 只读 docs/ 与 AGENTS.md；只写 `docs/INDEX.md`（以及首次的 `docs/index_baseline.json`）。
- 不改任何既有文档的正文；不给历史文档强行编 status。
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
DOCS = os.path.join(ROOT, "docs")
INDEX = os.path.join(DOCS, "INDEX.md")
BASELINE = os.path.join(DOCS, "index_baseline.json")

VALID_STATUS = ("current", "audit", "frozen", "deprecated")
STATUS_RANK = {"current": 0, "frozen": 1, "audit": 2, "deprecated": 3, "unclassified": 4}
_VERSION_RE = re.compile(r"_v(\d+)_(\d+)$")
_VERSION1_RE = re.compile(r"_v(\d+)$")


def _read(path: str) -> str:
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


def _parse_front_matter(text: str):
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end < 0:
        return {}, text
    block = text[4:end]
    meta = {}
    for line in block.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        value = value.strip()
        if value and value.lower() not in ("null", "~"):
            meta[key.strip()] = value
    return meta, text[end + 4:]


def _title(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return "(无标题)"


def _version(stem: str):
    m = _VERSION_RE.search(stem)
    if m:
        return (int(m.group(1)), int(m.group(2)))
    m = _VERSION1_RE.search(stem)
    return (int(m.group(1)), 0) if m else None


def _stem(name: str) -> str:
    return name[:-3] if name.endswith(".md") else name


def _family(stem: str) -> str:
    return _VERSION1_RE.sub("", _VERSION_RE.sub("", stem))


def _docs() -> list[str]:
    return sorted(n for n in os.listdir(DOCS)
                  if n.endswith(".md") and n != "INDEX.md" and os.path.isfile(os.path.join(DOCS, n)))


def _superseded_by(name: str, names: list[str]):
    stem = _stem(name)
    v = _version(stem)
    if v is None:
        return None
    fam = _family(stem)
    best = None
    for other in names:
        if other == name:
            continue
        ostem = _stem(other)
        if _family(ostem) != fam:
            continue
        ov = _version(ostem)
        if ov is not None and ov > v and (best is None or ov > best[0]):
            best = (ov, other)
    return best[1] if best else None


def _rows():
    names = _docs()
    rows = []
    for name in names:
        path = os.path.join(DOCS, name)
        meta, body = _parse_front_matter(_read(path))
        status = (meta.get("status") or "").strip().lower()
        if status not in VALID_STATUS:
            status = "unclassified"
        rows.append({
            "file": name,
            "title": _title(body),
            "status": status,
            "owner": meta.get("owner") or "",
            "date": meta.get("date") or "",
            "supersedes": meta.get("supersedes") or "",
            "superseded_by": _superseded_by(name, names) or "",
            "has_front_matter": bool(meta.get("status")),
        })
    rows.sort(key=lambda r: (STATUS_RANK.get(r["status"], 9), r["file"]))
    return rows


def _render(rows) -> str:
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    lines = [
        "# docs/INDEX.md（自动生成，请勿手改）",
        "",
        "> 生成器：`research/scripts/build_docs_index_v0_1.py`（A-5）。",
        "> front-matter 是状态的唯一来源；没有 front-matter 的历史文档标 `unclassified`，",
        "> 不强行回填。`superseded_by` 由文件名版本号推导（事实，不是评价）。",
        "",
        "## 汇总",
        "",
        "| status | 数量 |",
        "|---|---|",
    ]
    for status in ("current", "frozen", "audit", "deprecated", "unclassified"):
        lines.append("| %s | %d |" % (status, counts.get(status, 0)))
    lines += ["", "## 文档", "",
              "| 文件 | status | owner | date | supersedes | superseded_by | 标题 |",
              "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| [%s](%s) | %s | %s | %s | %s | %s | %s |" % (
            r["file"], r["file"], r["status"], r["owner"], r["date"],
            r["supersedes"], r["superseded_by"], r["title"].replace("|", "\\|")))
    lines.append("")
    return "\n".join(lines)


def _load_baseline() -> set[str]:
    if not os.path.isfile(BASELINE):
        return set()
    with io.open(BASELINE, encoding="utf-8") as fh:
        return set(json.load(fh).get("files", []))


def _write_baseline(files: list[str]) -> None:
    doc = {
        "baseline_version": "v0_1",
        "adopted_at": "2026-12-10",
        "note": "启用 A-5 时已存在、且没有 front-matter 的文档。它们不强制回填；此后**新增**的文档必须带 front-matter，否则 --check 失败。",
        "files": sorted(files),
    }
    with io.open(BASELINE, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def _write_index(rows) -> None:
    with io.open(INDEX, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(_render(rows))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="docs/INDEX.md 生成与 front-matter 校验")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--seed-baseline", action="store_true",
                   help="首次启用：登记当前无 front-matter 的文档为基线，并生成索引")
    g.add_argument("--write", action="store_true", help="生成 docs/INDEX.md")
    g.add_argument("--check", action="store_true", help="CI：索引一致性 + 新增文档 front-matter")
    args = ap.parse_args(argv)

    rows = _rows()
    if args.seed_baseline:
        if os.path.isfile(BASELINE):
            print("基线已存在：%s（不覆盖）" % os.path.relpath(BASELINE, ROOT))
        else:
            _write_baseline([r["file"] for r in rows if not r["has_front_matter"]])
            print("已写入基线：%s" % os.path.relpath(BASELINE, ROOT))
        _write_index(rows)
        print("已写入 %s：%d 份文档" % (os.path.relpath(INDEX, ROOT), len(rows)))
        return 0

    if args.write:
        _write_index(rows)
        print("已写入 %s：%d 份文档" % (os.path.relpath(INDEX, ROOT), len(rows)))
        return 0

    # ---------- --check ----------
    fails = []
    if not os.path.isfile(INDEX):
        fails.append("docs/INDEX.md 不存在 → 运行 --write")
    else:
        current = _read(INDEX)
        if current != _render(rows):
            fails.append("docs/INDEX.md 不是最新 → 运行 --write")

    baseline = _load_baseline()
    for r in rows:
        if r["file"] in baseline:
            continue
        if not r["has_front_matter"] or r["status"] not in VALID_STATUS:
            fails.append("新增文档缺少合法 front-matter（status 必须是 %s）：docs/%s"
                         % ("/".join(VALID_STATUS), r["file"]))

    if fails:
        for f in fails:
            print("FAIL " + f)
        print("--check：%d 项 FAIL" % len(fails))
        return 1
    print("--check PASS：%d 份文档 · 索引最新 · 新增文档 front-matter 合规" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
