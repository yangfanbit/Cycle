#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""switch_pointer.py —— 单独一条命令切换 current 指针（管线默认不执行）。

默认读取 `.tmp/update_pipeline/latest.json`（或 --run-id 对应的 state.json），
仅当该次更新管线完整执行且状态为 PASS 时才允许切换；切换时追加 ALIAS_SET
事件（不修改任何已发布产物字节），随后重生成 registry / 消费映射 / 访问层。

用法：
  python -m research.pipeline.switch_pointer --run-id <run_id> --dry-run   # 只看计划
  python -m research.pipeline.switch_pointer --run-id <run_id>             # 执行切换
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research.pipeline.common import load_config, load_json, resolve  # noqa: E402

GOV_DIR = ROOT / "research" / "governance"
if str(GOV_DIR) not in sys.path:
    sys.path.insert(0, str(GOV_DIR))
import ledger as L  # noqa: E402
import set_alias as SA  # noqa: E402
import build_registry as BR  # noqa: E402


def _load_targets(root: Path, cfg: dict, run_id: str | None, state_path: str | None) -> tuple[dict, list]:
    if state_path:
        state_file = Path(state_path)
    elif run_id:
        state_file = resolve(root, cfg["paths"]["workspace_root"]) / run_id / "state.json"
    else:
        latest = resolve(root, cfg["paths"]["workspace_root"]) / "latest.json"
        if not latest.is_file():
            raise SystemExit("FAIL: 没有可用的 latest.json；请先完整运行 update_pipeline 或指定 --run-id")
        latest_doc = load_json(latest)
        run_id = latest_doc.get("run_id")
        state_file = resolve(root, cfg["paths"]["workspace_root"]) / run_id / "state.json"
    if not state_file.is_file():
        raise SystemExit("FAIL: 找不到运行状态：%s" % state_file)
    state = load_json(state_file)
    if state.get("status") != "PASS":
        raise SystemExit("FAIL: 该次管线状态=%r，只有 PASS 才允许切指针" % state.get("status"))
    if state.get("dry_run"):
        raise SystemExit("FAIL: 该次为 dry-run，没有发布可切换的新版本")
    targets = state.get("published") or []
    if not targets:
        raise SystemExit("FAIL: 该次运行没有已发布产物")
    return state, targets


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="单独切换 current 指针（默认不随管线执行）")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--state", default=None, help="直接指定 state.json 路径")
    ap.add_argument("--dry-run", action="store_true", help="只打印切换计划，不追加事件")
    ap.add_argument("--reason", default="人工确认后切换 current 指针（update_pipeline）")
    ap.add_argument("--decided-by", default="pipeline:switch_pointer")
    args = ap.parse_args(argv)

    root = ROOT
    cfg = load_config(root)
    state, targets = _load_targets(root, cfg, args.run_id, args.state)
    run_id = state.get("run_id")

    events = L.load_events(root)
    proj = L.replay(events)
    plan = []
    for t in targets:
        aid, label = t.get("artifact_id"), t.get("label")
        art = (proj.get("artifacts") or {}).get(aid) or {}
        cur = (art.get("aliases") or {}).get("current") or {}
        plan.append({"artifact_id": aid, "from": cur.get("label"), "to": label})
    print("切换计划（run_id=%s，as_of=%s）：" % (run_id, state.get("as_of")))
    for p in plan:
        print("  %s: %s -> %s" % (p["artifact_id"], p["from"], p["to"]))
    if args.dry_run:
        print("dry-run：未追加 ALIAS_SET 事件，未改任何文件。")
        return 0

    try:
        with L.WriterLock(str(root)):
            events = L.load_events(root)
            proj = L.replay(events)
            for t in targets:
                aid, label = t.get("artifact_id"), t.get("label")
                art = (proj.get("artifacts") or {}).get(aid) or {}
                if label not in (art.get("versions") or {}):
                    raise L.LedgerError("未知版本：%s@%s" % (aid, label))
                cur = (art.get("aliases") or {}).get("current") or {}
                previous = cur.get("label")
                SA.append_alias(
                    str(root), proj, aid, "current", label, previous,
                    args.decided_by, L.today_iso(), args.reason, "switch_pointer",
                )
            outputs, info = BR.build_all(str(root), full=False)
            for rel, text in outputs.items():
                L.write_text_lf(L.p(str(root), rel), text)
    except L.LedgerError as exc:
        print("FAIL: %s" % exc)
        return 1

    # 切指针后重生成消费映射 / 访问层（与管线 regenerate 一致）
    for cmd in cfg.get("regenerate_commands") or []:
        proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            print("FAIL: 重生步骤失败 %s\n%s" % (" ".join(cmd), (proc.stdout + proc.stderr)[-500:]))
            return 1
    print("PASS: current 指针已切换（through_seq=%d）；请重跑前端构建并验证后部署。" % info["through_seq"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
