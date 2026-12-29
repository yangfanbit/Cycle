# -*- coding: utf-8 -*-
"""check_ledger_gates.py —— Stage C 账本门禁（G1 / G4 的账本侧）。

检查项：
1. 事件文件名/序号连续/type 合法/UTF-8 无 BOM/LF/≤8KB/哈希链/必需字段/无内联 claims；
2. 版本文件存在且 sha256 与账本一致；版本 (artifact_id, label) 唯一；
3. 别名键 `(artifact_id, alias)` 合法；legacy 必须带 owner/reason/expires_on，
   过期由 G4 判红（今天日期比较）；current/candidate 指向未撤回版本；
4. `inputs_declared` 解析到账本版本且 sha 一致；若提供 `inputs_observed_ref`，
   执行 G1「声明 ⊆ 实读」；未提供时标 `NOT_COLLECTED`（迁移期不阻塞，但计数）；
5. 新发布产物（G0）不得内嵌旧治理字段；claims 只走 claims_ref；
6. `registry/state.json` checkpoint 与全量重放投影一致；
7. 消费映射行集合与 contracts/consumption_manifest.json 的 key 集合逐一相等
   （数量与集合均从清单推导，不写死），且均能解析到账本别名。

用法：
  python research/governance/check_ledger_gates.py --check
退出码：0 PASS / 1 FAIL。
"""
from __future__ import annotations

import argparse
import os
import sys

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
if GOV_DIR not in sys.path:
    sys.path.insert(0, GOV_DIR)
import ledger as L  # noqa: E402


def check_consumption_map(root_dir=None) -> tuple[list[str], dict]:
    fails = []
    path = L.p(root_dir, L.CONSUMPTION_MAP_REL)
    if not os.path.isfile(path):
        return ["缺少 %s" % L.CONSUMPTION_MAP_REL], {"rows": 0}
    cmap = L.load_json(path)
    rows = cmap.get("rows") or []
    manifest_path = L.p(root_dir, "contracts/consumption_manifest.json")
    if not os.path.isfile(manifest_path):
        fails.append("缺少 contracts/consumption_manifest.json（无法推导消费映射行集合）")
    else:
        manifest = L.load_json(manifest_path)
        manifest_keys = {a["key"] for a in (manifest.get("artifacts") or [])}
        row_keys = [r.get("key") for r in rows]
        dups = sorted({k for k in row_keys if row_keys.count(k) > 1})
        if dups:
            fails.append("consumption_map 存在重复 key：%s" % dups)
        missing = sorted(manifest_keys - set(row_keys))
        extra = sorted(k for k in set(row_keys) - manifest_keys if k is not None)
        if missing or extra:
            fails.append("consumption_map key 集合与 consumption_manifest 不一致："
                         "缺失=%s；多余=%s" % (missing, extra))
        if len(rows) != len(manifest_keys):
            fails.append("consumption_map 行数=%d ≠ consumption_manifest key 数=%d"
                         % (len(rows), len(manifest_keys)))
    events = L.load_events(root_dir)
    proj = L.replay(events)
    resolved = 0
    for row in rows:
        res = L.resolve_alias(proj, row["artifact_id"], row["alias"])
        if not res:
            fails.append("消费映射无法解析：%s → %s@%s"
                         % (row["key"], row["artifact_id"], row["alias"]))
            continue
        if res["label"] != row["label"]:
            fails.append("消费映射 label 不一致：%s 账本=%s 映射=%s"
                         % (row["key"], res["label"], row["label"]))
        if res["sha256"] != row["sha256"]:
            fails.append("消费映射 sha256 不一致：%s" % row["key"])
        if res["path"] != row["source_file"]:
            fails.append("消费映射文件不一致：%s 账本=%s 映射=%s"
                         % (row["key"], res["path"], row["source_file"]))
        resolved += 1
    return fails, {"rows": len(rows), "resolved": resolved}


def check_published_inputs(root_dir=None) -> tuple[list[str], dict]:
    fails = []
    events = L.load_events(root_dir)
    proj = L.replay(events)
    versions_by_sha = set()
    for art in proj["artifacts"].values():
        for v in art["versions"].values():
            versions_by_sha.add(v["sha256"])
    declared_checked = 0
    for item in events:
        ev = item["event"]
        if ev["type"] != "ARTIFACT_PUBLISHED":
            continue
        for d in ev.get("inputs_declared") or []:
            declared_checked += 1
            aid, label = d.get("artifact_id"), d.get("label")
            sha = d.get("sha256")
            if aid and label:
                art = proj["artifacts"].get(aid)
                v = art["versions"].get(label) if art else None
                if not v:
                    fails.append("G1：%s@%s 声明的输入不在账本：%s@%s"
                                 % (ev["artifact_id"], ev["label"], aid, label))
                elif sha and v["sha256"] != sha:
                    fails.append("G1：%s@%s 声明的输入 sha 不一致：%s@%s"
                                 % (ev["artifact_id"], ev["label"], aid, label))
            elif sha:
                if sha not in versions_by_sha:
                    fails.append("G1：%s@%s 声明的输入 sha 不在账本：%s"
                                 % (ev["artifact_id"], ev["label"], sha[:16]))
            else:
                fails.append("G1：%s@%s 的 inputs_declared 项缺 artifact_id/label/sha"
                             % (ev["artifact_id"], ev["label"]))
    return fails, {"declared_inputs_checked": declared_checked}


ARTIFACT_SCAN_ROOTS = (
    "research/current", "research/research/reports",
    "research/research/methodology", "exports", "research/artifacts",
)
# 与 Stage C 种子扫描口径一致：只把 .json / .md 视作产物；CSV 是研究侧中间证据表，
# 不在账本版本集合内（不进入 Product 消费）。
ARTIFACT_SCAN_EXT = (".json", ".md")


def check_builder_ledger(root_dir=None) -> tuple[list[str], dict]:
    """Stage D：builder 接入账本（builders_v0_1.json）+ 产物目录无未登记文件。

    - governed 脚本必须存在；
    - exceptions 必须写明 reason；
    - 产物目录内出现**账本未登记**的产物文件 → 说明有脚本绕开账本直接写了产物。
    """
    fails = []
    root_abs = L.root(root_dir)
    rel = "research/governance/builders_v0_1.json"
    p = L.p(root_abs, rel)
    if not os.path.isfile(p):
        return ["缺少 %s" % rel], {"governed": 0}
    doc = L.load_json(p)
    governed = doc.get("governed") or []
    exceptions = doc.get("exceptions") or []
    for g in governed:
        script = g.get("script")
        if not script:
            fails.append("builders_v0_1：governed 条目缺 script")
            continue
        if not os.path.isfile(L.p(root_abs, script)):
            fails.append("builders_v0_1：governed 脚本不存在：%s" % script)
        if not g.get("artifacts"):
            fails.append("builders_v0_1：governed 缺 artifacts：%s" % script)
    for e in exceptions:
        if not e.get("reason"):
            fails.append("builders_v0_1：exception 缺 reason：%s" % e.get("kind"))
    # 产物目录扫描：账本版本路径之外的文件 = 绕开账本的直写
    proj = L.replay(L.load_events(root_abs))
    registered = set()
    for art in proj["artifacts"].values():
        for v in art["versions"].values():
            registered.add(v["path"])
    allowed_extra = {"research/archive/MANIFEST.json"}
    unregistered = []
    for scan_root in ARTIFACT_SCAN_ROOTS:
        base = L.p(root_abs, scan_root)
        if not os.path.isdir(base):
            continue
        for dp, dn, fns in os.walk(base):
            dn[:] = [d for d in dn if d not in ("__pycache__",)]
            for fn in sorted(fns):
                if not fn.lower().endswith(ARTIFACT_SCAN_EXT):
                    continue
                relp = os.path.relpath(os.path.join(dp, fn), root_abs).replace(os.sep, "/")
                if relp in registered or relp in allowed_extra:
                    continue
                unregistered.append(relp)
    for relp in sorted(unregistered):
        fails.append("产物目录出现账本未登记文件（疑似绕过账本直写）：%s" % relp)
    return fails, {"governed": len(governed), "exceptions": len(exceptions),
                   "unregistered": len(unregistered)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", required=True)
    ap.parse_args(argv)
    fails, warns, stats = L.validate_ledger(None, full=True)
    cmap_fails, cmap_stats = check_consumption_map(None)
    pub_fails, pub_stats = check_published_inputs(None)
    bld_fails, bld_stats = check_builder_ledger(None)
    fails.extend(cmap_fails)
    fails.extend(pub_fails)
    fails.extend(bld_fails)
    for w in warns:
        print("WARN:", w)
    if fails:
        for f in fails:
            print("FAIL:", f)
        print("GATE FAIL: ledger（%d 项失败）" % len(fails))
        return 1
    print("PASS: ledger gates（events=%d versions=%d aliases=%d vintages=%d；"
          "消费映射 %d/%d；observed checked=%d not_collected=%d；legacy_expired=%d；"
          "builders governed=%d exceptions=%d unregistered=%d）"
          % (stats.get("events", 0), stats.get("versions", 0),
             stats.get("aliases", 0), stats.get("vintages", 0),
             cmap_stats["resolved"], cmap_stats["rows"],
             stats.get("observed_checked", 0),
             stats.get("observed_not_collected", 0),
             stats.get("legacy_expired", 0),
             bld_stats.get("governed", 0), bld_stats.get("exceptions", 0),
             bld_stats.get("unregistered", 0)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
