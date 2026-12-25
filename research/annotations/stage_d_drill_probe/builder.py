# -*- coding: utf-8 -*-
"""Stage D 演练用最小构建器：只读一个既有产物输入，不生成任何研究结论。

由 `python -m research.governance.traced_run` 执行，用于验证审计钩子能捕获真实
`open()` 读取，并与 publish 的 `inputs_declared ⊆ inputs_observed` 对账。
"""
import json
import os

ROOT = os.environ.get("THREEC_GOVERNANCE_ROOT") or os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
INPUT_REL = "research/current/theme_admission_log_v0_1.json"
with open(os.path.join(ROOT, INPUT_REL), encoding="utf-8") as fh:
    doc = json.load(fh)
print("stage_d_drill_builder read %s (%d keys)"
      % (INPUT_REL, len(doc) if isinstance(doc, dict) else 0))
