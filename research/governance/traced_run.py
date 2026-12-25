# -*- coding: utf-8 -*-
"""traced_run.py —— 用 Python 审计钩子捕获构建器**实际读取**的上游输入（inputs_observed）。

依据 B3：`inputs_declared` 是注解里声明的依赖，`inputs_observed` 是运行期 `open()`
审计钩子捕获的真实读取；G1 校验「声明 ⊆ 实读」，实读多出的未声明输入只 WARN。

用法：
  python -m research.governance.traced_run [--root DIR] [--out FILE] \
      [--run-id ID] <builder.py> [builder args...]
默认输出：`<root>/.tmp/traced_run/<run_id>/observed_inputs.json`
"""
from __future__ import annotations

import argparse
import io
import os
import runpy
import sys
import time
import traceback

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
if GOV_DIR not in sys.path:
    sys.path.insert(0, GOV_DIR)
import ledger as L  # noqa: E402

MONITORED_PREFIXES = ("research/", "exports/")
EXCLUDED_PREFIXES = (
    "research/scripts/", "research/governance/", "research/ledger/",
    "research/registry/", "research/annotations/", "research/claims/",
    "research/derived/",
)
READABLE_EXT = (".json", ".jsonl", ".db", ".csv", ".md")


def _is_read(mode, flags) -> bool:
    if isinstance(mode, str) and mode:
        if "w" in mode or "a" in mode or "x" in mode:
            return False
        return ("r" in mode) or ("+" in mode)
    try:
        acc = int(flags) & os.O_ACCMODE
        return acc in (os.O_RDONLY, os.O_RDWR)
    except Exception:  # noqa: BLE001
        return False


def run_traced(root_dir, builder, builder_args, out_path=None, run_id=None):
    root_abs = os.path.abspath(root_dir)
    os.environ["THREEC_GOVERNANCE_ROOT"] = root_abs
    builder_abs = builder if os.path.isabs(builder) else os.path.join(root_abs, builder)
    if not os.path.isfile(builder_abs):
        raise L.LedgerError("builder 不存在：%s" % builder_abs)
    run_id = run_id or ("run_%s_%d" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()), os.getpid()))
    reads = {}

    def _hook(event, args):
        if event != "open":
            return
        try:
            path, mode, flags = args[0], args[1], args[2]
        except Exception:  # noqa: BLE001
            return
        if not isinstance(path, (str, bytes, os.PathLike)):
            return
        try:
            spath = os.fsdecode(path)
        except Exception:  # noqa: BLE001
            return
        if not _is_read(mode, flags):
            return
        ab = os.path.abspath(spath)
        try:
            rel = os.path.relpath(ab, root_abs).replace(os.sep, "/")
        except ValueError:
            return
        if rel.startswith(".."):
            return
        if not rel.startswith(MONITORED_PREFIXES):
            return
        if rel.startswith(EXCLUDED_PREFIXES):
            return
        if not rel.lower().endswith(READABLE_EXT):
            return
        reads[rel] = ab

    sys.addaudithook(_hook)
    old_argv = sys.argv
    sys.argv = [builder_abs] + list(builder_args)
    exit_code = 0
    error = None
    try:
        runpy.run_path(builder_abs, run_name="__main__")
    except SystemExit as exc:
        code = exc.code
        exit_code = code if isinstance(code, int) else (0 if code is None else 1)
    except Exception:  # noqa: BLE001
        exit_code = 1
        error = traceback.format_exc()
    finally:
        sys.argv = old_argv

    observed = []
    for rel in sorted(reads):
        ab = reads[rel]
        if os.path.isfile(ab):
            observed.append({
                "path": rel,
                "sha256": L.sha256_file(ab),
                "bytes": os.path.getsize(ab),
                "access": "read",
            })
    doc = {
        "schema_version": "v0_1",
        "run_id": run_id,
        "builder": os.path.relpath(builder_abs, root_abs).replace(os.sep, "/"),
        "builder_sha256": L.sha256_file(builder_abs),
        "exit_code": exit_code,
        "observed_inputs": observed,
        "monitored_roots": ["research/", "exports/"],
        "excluded_prefixes": list(EXCLUDED_PREFIXES),
        "note": "由 sys.addaudithook 捕获的 open() 读取；仅记录产物类扩展名，不含脚本/账本/生成物。",
    }
    if error:
        doc["error"] = error
    if out_path is None:
        out_path = os.path.join(root_abs, ".tmp", "traced_run", run_id, "observed_inputs.json")
    elif not os.path.isabs(out_path):
        out_path = os.path.join(root_abs, out_path)
    L.write_text_lf(out_path, L.canonical_json(doc))
    return {"exit_code": exit_code, "out_path": out_path, "run_id": run_id,
            "observed_count": len(observed), "doc": doc}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root")
    ap.add_argument("--out")
    ap.add_argument("--run-id")
    ap.add_argument("builder")
    ap.add_argument("builder_args", nargs=argparse.REMAINDER)
    args = ap.parse_args(argv)
    root_abs = L.root(args.root)
    try:
        res = run_traced(root_abs, args.builder, args.builder_args,
                         out_path=args.out, run_id=args.run_id)
    except L.LedgerError as exc:
        print("FAIL: %s" % exc)
        return 1
    print("traced_run: builder=%s exit=%d observed=%d out=%s"
          % (args.builder, res["exit_code"], res["observed_count"], res["out_path"]))
    if res["exit_code"] != 0:
        print(res["doc"].get("error") or "FAIL: builder 非零退出")
    return res["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
