# -*- coding: utf-8 -*-
"""gate_new_theme_radar_vintage.py —— 新题材雷达的 vintage 门禁包装器（Stage A）。

★ 为什么不直接改 `build_new_theme_radar_v0_1.py`：
  该脚本的 sha256_16（92e99328ae71c3f8）被已发布产物
  `historical_info_events_v0_1.json` 的 `source_sha256_16` 锁定；改一个字节就会让
  `check_derived_chain_v0_1.py` 的上游指纹对账变红（既有门禁不得被 Stage A 破坏）。
  因此 vintage 分支放在本包装器：复用原模块的 `check()`，仅在冻结分支把
  `SCAN_DB` 指向不存在路径以跳过跨 vintage 行情复算（原脚本自身即按此开关走结构校验），
  其余结构/不变量断言原样执行。

用法：
  python research/scripts/gate_new_theme_radar_vintage.py --check
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import os
import sys

import vintage_support as vs


def _load_module(name: str, filename: str):
    path = os.path.join(vs.SCRIPTS_DIR, filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if not a.check:
        print("FAIL: 本包装器只支持 --check（写路径仍由原脚本承担）")
        return 2
    mod = _load_module("new_theme_radar_v0_1", "build_new_theme_radar_v0_1.py")
    files = sorted([f for f in os.listdir(mod.CURRENT) if mod.OUT_RE.match(f)],
                   key=lambda f: int(mod.OUT_RE.match(f).group(1)))
    if not files:
        print("FAIL: 事件产物不存在")
        return 1
    target = os.path.join(mod.CURRENT, files[-1])
    verdict = vs.evaluate_artifact(target)
    if verdict["status"] == vs.STATUS_FROZEN:
        # 跳过 ⑤ 行情复算（等价于「无库」结构校验分支），原模块其余断言全部照常跑
        mod.SCAN_DB = os.path.join(vs.ROOT, ".tmp", "__vintage_frozen_absent__.db")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = mod.check()
        if rc != 0:
            print(buf.getvalue().rstrip())
            return rc
        print("结构/不变量已校验（展示包/证据/计数/状态机/时点口径/禁用词）；"
              "行情复算跳过 —— **未重算**（原脚本字节被上游指纹锁定，未改动）")
        vs.emit_frozen(verdict)
        return vs.EXIT_VINTAGE_FROZEN
    if verdict["status"] in (vs.STATUS_MISMATCH, vs.STATUS_UNBOUND,
                             vs.STATUS_BINDING_SHA_MISMATCH):
        vs.emit_blocking(verdict)
        return vs.exit_code_for(verdict)
    if verdict["status"] == vs.STATUS_OK and str(verdict.get("source") or "").startswith(
            "embedded_data_vintage"):
        # ★ V2 新版本（内嵌 data_vintage）：不再走 V1 冻结分支，改由 V2 重算校验器检查
        #   （内部仍调用原模块 check() 的全部结构/不变量断言，并加 V2 逐字节复算与 CPT 缺口标注）。
        v2 = _load_module("new_theme_radar_v0_12", "build_new_theme_radar_v0_12.py")
        return v2.check()
    return mod.check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
