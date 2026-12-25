# -*- coding: utf-8 -*-
"""check_vintage_bindings.py —— Stage A vintage sidecar 门禁（只读）。

校验：
  1. `contracts/data_vintages.json`：枚举合法；`AVAILABLE` 必须有指纹；
     `LOCAL_ONLY` 必须带 `backup_location + verified_at`，否则降级 `AT_RISK` 并告警；
  2. `contracts/artifact_vintage_bindings.json`：vintage / binding_status 合法、
     产物存在且 sha256 与登记一致；绑定丢失 vintage 的必须是 `FROZEN_VINTAGE_LOST`；
  3. 历史基线（只拦新增）：历史基线内 path+sha 未变 → 豁免；新产物缺 sidecar 绑定且未内嵌
     `data_vintage` → `VINTAGE_UNBOUND` 红。

用法：python research/scripts/check_vintage_bindings.py --check
"""
from __future__ import annotations

import argparse
import os
import re
import sys

import vintage_support as vs

_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def check_registry() -> tuple:
    fails, warns = [], []
    doc = vs.load_vintages()
    vintages = doc.get("vintages") or {}
    if not vintages:
        return ["data_vintages.json 缺 vintages 登记"], warns
    for vid, v in sorted(vintages.items()):
        if v.get("vintage_id") != vid:
            fails.append("vintage %s 的 vintage_id 字段不一致：%r" % (vid, v.get("vintage_id")))
        avail = v.get("availability")
        if avail not in vs.AVAILABILITY_ENUM:
            fails.append("vintage %s availability 非法：%r" % (vid, avail))
            continue
        if avail == "AVAILABLE":
            for k in ("db_sha256", "manifest_sha256"):
                if not (_SHA_RE.match(str(v.get(k) or ""))):
                    fails.append("vintage %s 为 AVAILABLE 但 %s 不是 64 位 sha256" % (vid, k))
        if avail == "LOST_IRREPRODUCIBLE":
            for k in ("db_sha256", "manifest_sha256"):
                if v.get(k) is not None:
                    fails.append("vintage %s 已丢失，%s 必须为 null（不得编造）" % (vid, k))
        if avail == "LOCAL_ONLY":
            if not (v.get("backup_location") and v.get("verified_at")):
                warns.append("vintage %s 为 LOCAL_ONLY 但缺 backup_location / verified_at → "
                             "降级 AT_RISK（门禁告警）" % vid)
    return fails, warns


def check_bindings() -> tuple:
    fails = []
    vintages = vs.load_vintages().get("vintages") or {}
    doc = vs.load_bindings()
    bindings = doc.get("bindings") or []
    if not bindings:
        return ["artifact_vintage_bindings.json 缺 bindings"], 0
    seen = set()
    for b in bindings:
        rel = b.get("artifact")
        if not rel or rel in seen:
            fails.append("绑定条目 artifact 缺失或重复：%r" % rel)
            continue
        seen.add(rel)
        p = os.path.join(vs.ROOT, rel)
        if not os.path.isfile(p):
            fails.append("绑定产物不存在：%s" % rel)
            continue
        sha = vs.sha256_file(p)
        if sha != b.get("sha256"):
            fails.append("绑定 sha256 不一致（疑似产物被改写）：%s 登记 %s / 实际 %s"
                         % (rel, b.get("sha256"), sha))
        vid = b.get("vintage_id")
        if vid not in vintages:
            fails.append("绑定 %s 指向未登记 vintage：%r" % (rel, vid))
            continue
        st = b.get("binding_status")
        if st not in vs.BINDING_STATUS_ENUM:
            fails.append("绑定 %s 的 binding_status 非法：%r" % (rel, st))
        vint = vintages[vid]
        if vint.get("availability") == "LOST_IRREPRODUCIBLE" and st != "FROZEN_VINTAGE_LOST":
            fails.append("绑定 %s 指向已丢失 vintage，binding_status 必须为 "
                         "FROZEN_VINTAGE_LOST（实际 %r）" % (rel, st))
    return fails, len(bindings)


def scan_artifacts(warn_only: bool = False) -> tuple:
    """扫描已发布产物目录：历史基线只拦新增；新产物缺 vintage 红。"""
    fails, warnings = [], []
    baseline = vs.load_baseline().get("files") or {}
    bound = vs.bindings_by_path()
    counts = {"bound": 0, "baseline_exempt": 0, "embedded": 0, "unbound": 0}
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
                if rel in bound:
                    counts["bound"] += 1
                    continue
                verdict = vs.evaluate_artifact(p)
                st = verdict["status"]
                if st == vs.STATUS_BASELINE_EXEMPT:
                    counts["baseline_exempt"] += 1
                elif st == vs.STATUS_FROZEN or (st == vs.STATUS_OK
                                               and verdict.get("source") == "embedded_data_vintage"):
                    counts["embedded"] += 1
                elif st == vs.STATUS_OK:
                    counts["embedded"] += 1
                else:
                    counts["unbound"] += 1
                    msg = "VINTAGE_UNBOUND: %s（%s）" % (rel, verdict.get("reason"))
                    fails.append(msg)
                # 历史基线路径被改动也在此暴露
                if rel in baseline and baseline.get(rel) != vs.sha256_file(p):
                    msg = "VINTAGE_UNBOUND: %s（历史基线路径字节已变化且无 vintage 绑定）" % rel
                    if msg not in fails:
                        fails.append(msg)
    return fails, warnings, counts


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if not a.check:
        print("FAIL: 只支持 --check（只读门禁）")
        return 2
    fails, warns = check_registry()
    bfails, nbind = check_bindings()
    fails += bfails
    sfails, _sw, counts = scan_artifacts()
    fails += sfails
    for w in warns:
        print("WARN: %s" % w)
    if fails:
        for f in fails[:60]:
            print("FAIL: %s" % f)
        if len(fails) > 60:
            print("FAIL: …另有 %d 项" % (len(fails) - 60))
        return 1
    print("PASS: vintage 契约已校验 · 绑定 %d 条 · 产物 bound=%d / baseline_exempt=%d / "
          "embedded=%d · 无未绑定新增产物（WARN %d）"
          % (nbind, counts["bound"], counts["baseline_exempt"], counts["embedded"], len(warns)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
