#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate.py —— 只读门禁的**逐检查项 severity 包装器**（A-2）。

此前所有 `--check` 都用同一种失败方式：非零退出。于是**环境缺失**
（本机没装 python3 / 没有大库）、**上游未同步**（上游推进、下游没重算）、
**内容真的不对** 三种情况在日志里长得一样。本包装器把退出码变成结构化结果：

    {id, severity, status, exit_code, detail}

| severity | 含义 | 是否让 CI 红 |
|---|---|---|
| `PASS` | 检查通过 | 否 |
| `VINTAGE_FROZEN` | 绑定旧库 vintage 已丢失：仅结构/不变量，**未重算**（WARN，非 PASS） | 否 |
| `VINTAGE_MISMATCH` | 产物绑定与当前库指纹不一致（跨 vintage 不可比） | 是 |
| `VINTAGE_UNBOUND` | 新产物缺 vintage 绑定/内嵌，且不在历史基线 | 是 |
| `ENV_MISSING` | 缺解释器 / 数据库 / 依赖，不是内容错误 | 否（WARN） |
| `UPSTREAM_STALE` | 上游产物推进后下游未重算 | 是 |
| `CONTENT_ERROR` | 产物内容确实不符合契约 | 是 |

★ 分类顺序：**先看显式退出码（20/21/22）与专用标记行**（`VINTAGE_FROZEN:` 等），
再走原正则；这样输出里出现 `history_scan.db` 不会被 `ENV_PATTERNS` 误吞成
`ENV_MISSING`。

用法：

    python research/scripts/gate.py --id theme_market -- \
        python research/scripts/build_theme_market_performance.py --check

- 默认追加到 `.tmp/gates.jsonl`（gitignore），可用 `--report PATH` 覆盖。
- `--strict-env`：把 `ENV_MISSING` 也判红（回滚到旧行为）。
- **不修改被包装脚本**，只解释退出码；不放宽任何真实内容错误。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))

ENV_PATTERNS = [
    r"modulenotfounderror",
    r"no module named",
    r"importerror",
    r"unable to open database file",
    r"no such table",
    r"database is locked",
    r"command not found",
    r"not recognized as an internal or external command",
    r"python3: (?:command )?not found",
    r"'python3'",
    r"filenotfounderror",
    r"no such file or directory",
    r"系统找不到指定的文件",
    r"找不到指定的文件",
    r"不是内部或外部命令",
    r"cannot open",
    r"无法连接",
    r"找不到数据库",
    r"缺少数据库",
    r"数据库不存在",
    r"环境缺失",
    r"history_scan\.db",
    r"cycle_research\.db",
    r"market_data\.db",
]

UPSTREAM_PATTERNS = [
    r"指纹漂移",
    r"上游",
    r"需按 sop",
    r"未同步",
    r"不同步",
    r"版本不一致",
    r"需要重算",
    r"请先跑",
    r"应先运行",
    r"上游产物",
    r"\bstale\b",
    r"out of date",
]

PASS, ENV_MISSING, UPSTREAM_STALE, CONTENT_ERROR = (
    "PASS", "ENV_MISSING", "UPSTREAM_STALE", "CONTENT_ERROR",
)
VINTAGE_FROZEN, VINTAGE_MISMATCH, VINTAGE_UNBOUND = (
    "VINTAGE_FROZEN", "VINTAGE_MISMATCH", "VINTAGE_UNBOUND",
)

# 显式退出码（由 vintage_support.py 约定）
EXIT_SEVERITY = {
    20: VINTAGE_FROZEN,
    21: VINTAGE_MISMATCH,
    22: VINTAGE_UNBOUND,
}
# 显式标记行（输出中以行首出现，优先级高于正则）
MARKER_PATTERNS = (
    (re.compile(r"(?m)^\s*VINTAGE_FROZEN\s*[:：]"), VINTAGE_FROZEN),
    (re.compile(r"(?m)^\s*VINTAGE_MISMATCH\s*[:：]"), VINTAGE_MISMATCH),
    (re.compile(r"(?m)^\s*VINTAGE_UNBOUND\s*[:：]"), VINTAGE_UNBOUND),
)


def _classify(rc: int, output: str) -> str:
    if rc == 0:
        return PASS
    # ★ 显式退出码优先（不被 ENV_PATTERNS 中的 history_scan.db 吞掉）
    if rc in EXIT_SEVERITY:
        return EXIT_SEVERITY[rc]
    for pat, sev in MARKER_PATTERNS:
        if pat.search(output):
            return sev
    # 126/127（Unix：不可执行 / 命令不存在）、9009（Windows：命令不存在）
    if rc in (126, 127, 9009):
        return ENV_MISSING
    low = output.lower()
    if any(re.search(p, low) for p in ENV_PATTERNS):
        return ENV_MISSING
    if any(re.search(p, low) for p in UPSTREAM_PATTERNS):
        return UPSTREAM_STALE
    return CONTENT_ERROR


def _tail(text: str, lines: int = 30) -> str:
    rows = [r for r in text.strip().splitlines() if r.strip()]
    return "\n".join(rows[-lines:])


def _summarize(path: str) -> int:
    if not os.path.isfile(path):
        print("NO_REPORT %s（本次运行没有产生门禁结果）" % path)
        return 0
    rows = []
    with io.open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    if not rows:
        print("NO_REPORT %s（空文件）" % path)
        return 0
    width = max(len(r["id"]) for r in rows)
    print("%-*s  %-14s %-5s %s" % (width, "check", "severity", "exit", "command"))
    for r in rows:
        print("%-*s  %-14s %-5s %s" % (width, r["id"], r["severity"], r["exit_code"], r["command"]))
    bad = [r for r in rows if r["severity"] in (
        UPSTREAM_STALE, CONTENT_ERROR, VINTAGE_MISMATCH, VINTAGE_UNBOUND)]
    env = [r for r in rows if r["severity"] == ENV_MISSING]
    frozen = [r for r in rows if r["severity"] == VINTAGE_FROZEN]
    passed = [r for r in rows if r["severity"] == PASS]
    print("\n汇总：%d 项 · pass=%d · error=%d · vintage_frozen=%d（WARN，非 PASS）· env_missing=%d"
          % (len(rows), len(passed), len(bad), len(frozen), len(env)))
    if bad:
        print("需修复（error）：%s" % ", ".join(r["id"] for r in bad))
    if frozen:
        print("旧库 vintage 已丢失（VINTAGE_FROZEN，未重算，不计为 PASS）：%s"
              % ", ".join(r["id"] for r in frozen))
    if env:
        print("环境缺失（WARN，不阻断）：%s" % ", ".join(r["id"] for r in env))
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="逐检查项 severity 包装器")
    ap.add_argument("--id", default=None, help="稳定检查项标识（写入 JSON）")
    ap.add_argument("--report", default=os.path.join(ROOT, ".tmp", "gates.jsonl"),
                    help="JSONL 结果追加路径（默认 .tmp/gates.jsonl）")
    ap.add_argument("--strict-env", action="store_true",
                    help="把 ENV_MISSING 也判红（回滚到旧行为）")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--summarize", metavar="JSONL", default=None,
                    help="只读汇总：把 JSONL 结果打印成表并退出")
    ap.add_argument("cmd", nargs=argparse.REMAINDER, help="-- 之后的真实命令")
    args = ap.parse_args(argv)

    if args.summarize:
        return _summarize(args.summarize)

    if not args.id:
        ap.error("缺少 --id（或使用 --summarize）")
    cmd = args.cmd
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        ap.error("缺少要执行的命令（放在 -- 之后）")

    started = datetime.now(timezone.utc)
    forced = None
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                              timeout=args.timeout)
        rc, out, err = proc.returncode, proc.stdout or "", proc.stderr or ""
    except FileNotFoundError as exc:
        # 命令本身不存在 = 环境缺失（不是内容错误）
        forced, rc, out, err = ENV_MISSING, 2, "", str(exc)
    except subprocess.TimeoutExpired:
        rc, out, err = 3, "", "TIMEOUT after %ss" % args.timeout

    output = out + "\n" + err
    severity = forced or _classify(rc, output)
    if severity == PASS:
        status = "PASS"
    elif severity == VINTAGE_FROZEN:
        status = "WARN"
    else:
        status = "FAIL"
    detail = "" if severity == PASS else _tail(output)

    record = {
        "id": args.id,
        "severity": severity,
        "status": status,
        "exit_code": rc,
        "command": " ".join(cmd),
        "detail": detail,
        "started_at": started.isoformat(),
        "duration_ms": int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
    }

    report = args.report
    if report:
        os.makedirs(os.path.dirname(os.path.abspath(report)), exist_ok=True)
        with io.open(report, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    if severity == PASS:
        print("PASS %-32s %s" % (args.id, cmd[0]))
        return 0

    if severity == VINTAGE_FROZEN:
        print("VINTAGE_FROZEN %-24s WARN（未重算，不计为 PASS）exit=%d"
              % (args.id, rc))
        for line in detail.splitlines():
            print("  | " + line)
        return 0

    print("FAIL %-32s severity=%s exit=%d" % (args.id, severity, rc))
    print("  cmd: %s" % " ".join(cmd))
    for line in detail.splitlines():
        print("  | " + line)

    if severity == ENV_MISSING and not args.strict_env:
        print("  → 环境缺失，按 WARN 处理（不阻断；--strict-env 可恢复旧行为）")
        return 0

    if severity == ENV_MISSING:
        reason = "环境缺失（--strict-env：也判红）"
    elif severity == UPSTREAM_STALE:
        reason = "上游未同步"
    elif severity == VINTAGE_MISMATCH:
        reason = "跨 vintage 不一致（VINTAGE_MISMATCH）"
    elif severity == VINTAGE_UNBOUND:
        reason = "新产物缺 vintage 绑定（VINTAGE_UNBOUND）"
    else:
        reason = "内容错误"
    print("  → %s，必须修复后才能部署" % reason)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
