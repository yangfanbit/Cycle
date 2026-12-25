# -*- coding: utf-8 -*-
"""gate_theme_discovery_vintage.py —— 主题挖掘的 vintage 门禁包装器（Stage A）。

★ 为什么不直接改 `build_theme_discovery_v0_1.py`：
  该脚本的 sha256_16（ef0200eca849f254）被 `historical_replay_v0_3.json`、
  `historical_info_events_v0_1.json` 的上游指纹锁定；改字节会让既有门禁
  `check_derived_chain_v0_1.py` 变红。包装器复用原模块 `check()`，冻结分支把
  `DB` 指向不存在路径以跳过跨 vintage 重算（原脚本自身即按此开关走结构校验）。

★ 冻结分支的检查范围（逐项，不概括）：
  执行：结构/不变量（互斥计数 / 事件 URL / 禁用字段与措辞 / 历史角色 / 词表形状）。
  恢复：词表→库内序列存在性 —— 不再整项跳过，按可核证据拆开：
    · 12 个 BK* 行业板块条目：在 V2 `scan_series` 元数据中核验存在；
    · 产物内已关联的条目（CPT_zjqrgn）：由产物自身 G1/G3 候选 + 未进
      `dropped_mappings` 核验（V1 构建时 `valid_series` 门槛已过）。
  SKIP（逐项打印原因）：
    1. 上游逐字节复算 + 行情结构量 —— 需 V1 旧库（LOST_IRREPRODUCIBLE）；
    2. 词表→V1 库内序列存在性（仅无产物内证据的 CPT_* 条目）—— V1 概念篮子已丢失、
       V2 无 CPT_*；
    3. 若当前环境无 history_scan.db（CI）：词表→V2 库内序列存在性（BK* 条目）。

用法：
  python research/scripts/gate_theme_discovery_vintage.py --check
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import sqlite3
import sys

import vintage_support as vs


def _load_module(name: str, filename: str):
    path = os.path.join(vs.SCRIPTS_DIR, filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _keyword_series_checks(mod, real_db):
    """恢复「词表→库内序列存在性」检查：只对真正依赖 V1 已丢失行情/成员的部分 SKIP。"""
    with open(mod.OUT, encoding="utf-8") as fh:
        doc = json.load(fh)
    secs = doc.get("sections") or {}
    evidence_sids = set()
    for k in ("G1", "G3"):
        for it in (secs.get(k) or {}).get("items") or []:
            if it.get("board_series"):
                evidence_sids.add(it["board_series"])
    dropped_kw = {d.get("keyword") for d in (doc.get("dropped_mappings") or [])}

    v2_valid = None
    if os.path.isfile(real_db) and os.path.getsize(real_db) > 0:
        con = sqlite3.connect("file:%s?mode=ro" % real_db, uri=True)
        try:
            v2_valid = {r[0] for r in con.execute(
                "select series_id from scan_series where kind in ('industry_board','concept_basket')")}
        finally:
            con.close()

    errs = []
    by_v2 = []
    by_artifact = []
    skip_cpt = []
    skip_v2 = []
    for kw, v in mod.KEYWORD_MAP.items():
        sid = str(v[1] or "")
        if kw in dropped_kw:
            errs.append("词表映射的序列在 V1 构建时被丢弃（dropped_mappings）：%s -> %s" % (kw, sid))
            continue
        if sid in evidence_sids:
            by_artifact.append((kw, sid))
            continue
        if sid.startswith("CPT_"):
            skip_cpt.append((kw, sid))
            continue
        if v2_valid is None:
            skip_v2.append((kw, sid))
            continue
        if sid not in v2_valid:
            errs.append("词表映射的行业板块序列在 V2 scan_series 中不存在且产物内无证据：%s -> %s"
                        % (kw, sid))
            continue
        by_v2.append((kw, sid))
    return errs, by_v2, by_artifact, skip_cpt, skip_v2


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if not a.check:
        print("FAIL: 本包装器只支持 --check（写路径仍由原脚本承担）")
        return 2
    mod = _load_module("theme_discovery_v0_1", "build_theme_discovery_v0_1.py")
    verdict = vs.evaluate_artifact(mod.OUT)
    if verdict["status"] == vs.STATUS_FROZEN:
        real_db = mod.DB
        mod.DB = os.path.join(vs.ROOT, ".tmp", "__vintage_frozen_absent__.db")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = mod.check()
        if rc != 0:
            print(buf.getvalue().rstrip())
            return rc
        errs, by_v2, by_artifact, skip_cpt, skip_v2 = _keyword_series_checks(mod, real_db)
        if errs:
            for e in errs:
                print("FAIL " + e)
            print("--check：%d 项 FAIL" % len(errs))
            return 1
        print("结构/不变量已校验（互斥计数 / 事件 URL / 禁用字段与措辞 / 历史角色）；"
              "未重算（VINTAGE_FROZEN）")
        print("已恢复检查：词表→库内序列存在性")
        print("  - 经 V2 scan_series 元数据核验存在（%d 个 BK* 序列 / %d 个关键词条目）：%s"
              % (len({s for _, s in by_v2}), len(by_v2),
                 ", ".join(sorted({s for _, s in by_v2})) or "（无）"))
        print("  - 经产物内证据核验存在（V1 构建时 valid_series 门槛 + 未进 dropped_mappings；"
              "%d 个序列 / %d 个关键词条目）：%s"
              % (len({s for _, s in by_artifact}), len(by_artifact),
                 ", ".join(sorted({s for _, s in by_artifact})) or "（无）"))
        print("逐项 SKIP（被跳过的检查及原因）：")
        print("  1. 上游逐字节复算 + 行情结构量 —— 需要 V1 旧库（HS-LEGACY-2026-12-03，"
              "LOST_IRREPRODUCIBLE）；V2 是不同 vintage，不能代算")
        print("  2. 词表→V1 库内序列存在性：%s —— V1 概念篮子已丢失、V2 无 CPT_*；"
              "窗口内无事件命中这些词，产物内亦无存在证据；仅形状校验通过"
              % (", ".join(sorted({s for _, s in skip_cpt})) or "（无）"))
        if skip_v2:
            print("  3. 词表→V2 库内序列存在性（%d 条 BK*）—— 当前环境无 history_scan.db（CI 环境），"
                  "仅保留形状校验" % len({s for _, s in skip_v2}))
        vs.emit_frozen(verdict)
        return vs.EXIT_VINTAGE_FROZEN
    if verdict["status"] in (vs.STATUS_MISMATCH, vs.STATUS_UNBOUND,
                             vs.STATUS_BINDING_SHA_MISMATCH):
        vs.emit_blocking(verdict)
        return vs.exit_code_for(verdict)
    return mod.check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
