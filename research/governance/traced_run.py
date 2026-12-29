# -*- coding: utf-8 -*-
"""traced_run.py —— 用 Python 审计钩子捕获构建器**实际读取与写入**的文件。

依据设计 §3.4 / Stage D：
- `inputs_declared` 是注解里声明的依赖，`inputs_observed` 是运行期 `open()` 审计钩子
  捕获的真实读取；G1 校验「声明 ⊆ 实读」，实读多出的未声明输入只 WARN；
- `observed_writes` 记录运行期实际写入的文件（sha256/bytes），用于核对 builder 的产出；
- `--stage-writes`：把指向产物目录（research/current、research/research/reports、
  exports、research/artifacts、research/research/methodology）的写入重定向到
  `.tmp/governed_run/<run_id>/staged/`，由 `run_builder.py` 再经 `publish.py` 发布到账本；
  这样 builder 不会直接写产物文件绕过账本。

用法：
  python -m research.governance.traced_run [--root DIR] [--out FILE] \
      [--run-id ID] [--stage-writes] <builder.py> [builder args...]
默认输出：`<root>/.tmp/traced_run/<run_id>/observed_inputs.json`
"""
from __future__ import annotations

import argparse
import builtins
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

# 写入重定向目标：只拦截「产物目录」，不拦截 .tmp / 脚本 / 账本等
STAGED_WRITE_PREFIXES = (
    "research/current/", "research/research/reports/",
    "research/research/methodology/", "exports/", "research/artifacts/",
)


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


def _is_write(mode, flags) -> bool:
    if isinstance(mode, str) and mode:
        return any(c in mode for c in ("w", "a", "x", "+"))
    try:
        acc = int(flags) & os.O_ACCMODE
        if acc in (os.O_WRONLY, os.O_RDWR):
            return True
        return bool(int(flags) & (getattr(os, "O_CREAT", 0) | getattr(os, "O_TRUNC", 0)
                                  | getattr(os, "O_APPEND", 0)))
    except Exception:  # noqa: BLE001
        return False


def _rel_if_monitored(root_abs, ab, ext_filter=True):
    try:
        rel = os.path.relpath(ab, root_abs).replace(os.sep, "/")
    except ValueError:
        return None
    if rel.startswith(".."):
        return None
    if not rel.startswith(MONITORED_PREFIXES):
        return None
    if rel.startswith(EXCLUDED_PREFIXES):
        return None
    if ext_filter and not rel.lower().endswith(READABLE_EXT):
        return None
    return rel


def _install_write_staging(root_abs, stage_dir):
    """把写入产物目录的 open() 重定向到 stage_dir；返回 (restore, staged_map)。"""
    staged_map = {}
    real_open = builtins.open
    real_io_open = io.open
    real_os_open = os.open

    def _redirect(path):
        try:
            spath = os.fsdecode(path)
        except Exception:  # noqa: BLE001
            return path
        if not os.path.isabs(spath):
            spath = os.path.abspath(spath)
        try:
            rel = os.path.relpath(spath, root_abs).replace(os.sep, "/")
        except ValueError:
            return path
        if rel.startswith(".."):
            return path
        if not rel.startswith(STAGED_WRITE_PREFIXES):
            return path
        dest = os.path.join(stage_dir, *rel.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        staged_map[rel] = dest
        return dest

    def _wrapped_open(file, mode="r", *args, **kwargs):
        if isinstance(file, (str, bytes, os.PathLike)) and _is_write(mode, None):
            file = _redirect(file)
        return real_open(file, mode, *args, **kwargs)

    def _wrapped_io_open(file, mode="r", *args, **kwargs):
        if isinstance(file, (str, bytes, os.PathLike)) and _is_write(mode, None):
            file = _redirect(file)
        return real_io_open(file, mode, *args, **kwargs)

    def _wrapped_os_open(path, flags, *args, **kwargs):
        if isinstance(path, (str, bytes, os.PathLike)) and _is_write(None, flags):
            path = _redirect(path)
        return real_os_open(path, flags, *args, **kwargs)

    builtins.open = _wrapped_open
    io.open = _wrapped_io_open
    os.open = _wrapped_os_open

    def restore():
        builtins.open = real_open
        io.open = real_io_open
        os.open = real_os_open

    return restore, staged_map


def run_traced(root_dir, builder, builder_args, out_path=None, run_id=None,
               stage_writes=False, stage_dir=None):
    root_abs = os.path.abspath(root_dir)
    prev_root_env = os.environ.get("THREEC_GOVERNANCE_ROOT")
    os.environ["THREEC_GOVERNANCE_ROOT"] = root_abs
    builder_abs = builder if os.path.isabs(builder) else os.path.join(root_abs, builder)
    if not os.path.isfile(builder_abs):
        raise L.LedgerError("builder 不存在：%s" % builder_abs)
    run_id = run_id or ("run_%s_%d" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()), os.getpid()))
    reads = {}
    writes = {}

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
        ab = os.path.abspath(spath)
        rel = _rel_if_monitored(root_abs, ab)
        if not rel:
            return
        if _is_read(mode, flags):
            reads[rel] = ab
        elif _is_write(mode, flags):
            writes[rel] = ab

    restore = None
    staged_map = {}
    if stage_writes:
        if stage_dir is None:
            stage_dir = os.path.join(root_abs, ".tmp", "governed_run", run_id, "staged")
        elif not os.path.isabs(stage_dir):
            stage_dir = os.path.join(root_abs, stage_dir)
        restore, staged_map = _install_write_staging(root_abs, stage_dir)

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
        if restore is not None:
            restore()
        if prev_root_env is None:
            os.environ.pop("THREEC_GOVERNANCE_ROOT", None)
        else:
            os.environ["THREEC_GOVERNANCE_ROOT"] = prev_root_env
    # stage_writes=true 时，审计钩子看到的是 staged 路径；把目标产物路径补记进 writes
    for rel, staged_path in staged_map.items():
        if os.path.isfile(staged_path):
            writes.setdefault(rel, staged_path)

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
    observed_writes = []
    for rel in sorted(writes):
        target_ab = staged_map.get(rel, writes[rel])
        entry = {"path": rel, "access": "write"}
        if os.path.isfile(target_ab):
            entry["sha256"] = L.sha256_file(target_ab)
            entry["bytes"] = os.path.getsize(target_ab)
            entry["exists"] = True
        else:
            entry["sha256"] = None
            entry["bytes"] = None
            entry["exists"] = False
        if rel in staged_map:
            entry["staged"] = True
            try:
                entry["staged_path"] = os.path.relpath(
                    target_ab, root_abs).replace(os.sep, "/")
            except ValueError:
                entry["staged_path"] = target_ab
        observed_writes.append(entry)

    doc = {
        "schema_version": "v0_1",
        "run_id": run_id,
        "builder": os.path.relpath(builder_abs, root_abs).replace(os.sep, "/"),
        "builder_sha256": L.sha256_file(builder_abs),
        "exit_code": exit_code,
        "observed_inputs": observed,
        "observed_writes": observed_writes,
        "monitored_roots": ["research/", "exports/"],
        "excluded_prefixes": list(EXCLUDED_PREFIXES),
        "stage_writes": bool(stage_writes),
        "note": ("由 sys.addaudithook 捕获的 open() 读取与写入；仅记录产物类扩展名，"
                 "不含脚本/账本/生成物。stage_writes=true 时产物目录写入被重定向到 .tmp staging，"
                 "由 run_builder.py 经 publish.py 发布。"),
    }
    if error:
        doc["error"] = error
    if out_path is None:
        out_path = os.path.join(root_abs, ".tmp", "traced_run", run_id, "observed_inputs.json")
    elif not os.path.isabs(out_path):
        out_path = os.path.join(root_abs, out_path)
    L.write_text_lf(out_path, L.canonical_json(doc))
    return {"exit_code": exit_code, "out_path": out_path, "run_id": run_id,
            "observed_count": len(observed), "written_count": len(observed_writes),
            "staged_map": staged_map, "doc": doc}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root")
    ap.add_argument("--out")
    ap.add_argument("--run-id")
    ap.add_argument("--stage-writes", action="store_true")
    ap.add_argument("builder")
    ap.add_argument("builder_args", nargs=argparse.REMAINDER)
    args = ap.parse_args(argv)
    root_abs = L.root(args.root)
    try:
        res = run_traced(root_abs, args.builder, args.builder_args,
                         out_path=args.out, run_id=args.run_id,
                         stage_writes=args.stage_writes)
    except L.LedgerError as exc:
        print("FAIL: %s" % exc)
        return 1
    print("traced_run: builder=%s exit=%d observed=%d written=%d out=%s"
          % (args.builder, res["exit_code"], res["observed_count"],
             res["written_count"], res["out_path"]))
    if res["exit_code"] != 0:
        print(res["doc"].get("error") or "FAIL: builder 非零退出")
    return res["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
