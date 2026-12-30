#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""update_pipeline.py —— THREEC 数据更新管线第一期（编排 + 报告，不改口径）。

七步：
  1 market_coverage  行情数据覆盖检查（history_scan.db 是否覆盖 --as-of；不覆盖直接报错，第一期不做增量层）
  2 lab_recompute    THREEC-LAB 的 S1/S2/S2.5/S3/S4/甘特重算（在 .tmp 工作区隔离执行，参数来自冻结文件）
  3 canary           金丝雀校验（5 个已知波段 / 每日涨停数与情绪面板 / 行级可信度状态合计）
  4 publish          搬入候选产物 → 等价性门禁 → python -m research.governance.run_builder 发布（不切 current 别名）
  5 regenerate       重生账本视图 / registry / 消费映射 / 访问层
  6 frontend_build   前端构建（npm run build）
  7 report           生成可读 update_report.md

切指针（current 别名）不在本管线内：必须由单独命令
  python -m research.pipeline.switch_pointer --run-id <run_id>
执行；失败时绝不切指针，线上继续用上一版。

用法：
  python -m research.pipeline.update_pipeline --as-of 2026-12-11
  python -m research.pipeline.update_pipeline --as-of 2026-12-11 --dry-run
  python -m research.pipeline.update_pipeline --from-step canary --run-id <run_id>
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research.pipeline.common import (  # noqa: E402
    CONFIG_REL, PARAMS_REL, env_for_lab, load_config, load_json, load_params, rel_posix, resolve,
)

DROP_KEYS = {
    "generated_at", "provenance", "data_vintage", "label", "sha256",
    "source_artifact", "sha_note", "source_generated_at", "builder",
    "source_file", "source_sha256", "source_system", "source_csv",
    "source_csv_sha256", "source_json", "source_json_sha256", "generator",
    "requires", "ci_recompute", "ci_note", "transform_note", "excluded_views",
    "decision_basis", "ui_status", "reads_history_scan_db", "indirect_sources",
    "reproducibility", "vintage_id", "vintage_state",
}


class StepError(RuntimeError):
    pass


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json_lf(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def write_text_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def run_cmd(cmd: list[str], cwd: Path, env: dict | None, log_path: Path,
            timeout: int = 1800) -> tuple[int, float, str]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    use_shell = os.name == "nt" and cmd and cmd[0] in ("npm", "npx")
    run_cmd_arg = " ".join(cmd) if use_shell else cmd
    with open(log_path, "w", encoding="utf-8", newline="\n") as log:
        try:
            proc = subprocess.run(
                run_cmd_arg, cwd=str(cwd), env=env, capture_output=True, text=True,
                timeout=timeout, shell=use_shell, encoding="utf-8", errors="replace",
            )
            out, err, rc = proc.stdout or "", proc.stderr or "", proc.returncode
        except subprocess.TimeoutExpired as exc:
            out = exc.stdout or ""
            if isinstance(out, bytes):
                out = out.decode("utf-8", errors="replace")
            err = exc.stderr or ""
            if isinstance(err, bytes):
                err = err.decode("utf-8", errors="replace")
            err = err + "\nTIMEOUT after %ss" % timeout
            rc = 124
        elapsed = round(time.time() - started, 3)
        log.write("$ " + " ".join(cmd) + "\n")
        log.write("exit_code=%s duration_sec=%s\n" % (rc, elapsed))
        log.write("--- stdout ---\n" + out + "\n--- stderr ---\n" + err + "\n")
    tail = "\n".join((out + "\n" + err).strip().splitlines()[-20:])
    return rc, elapsed, tail


def load_registry(root: Path) -> dict:
    return load_json(root / "research" / "registry" / "current.json")


def current_artifact_path(root: Path, registry: dict, aid: str) -> Path:
    art = (registry.get("artifacts") or {}).get(aid) or {}
    cur = art.get("current") or {}
    rel = cur.get("path")
    if not rel:
        raise StepError("registry 缺少 current 别名：%s" % aid)
    return root / rel


def next_label(labels: list[str]) -> str:
    best = None
    for lab in labels:
        m = re.fullmatch(r"v(\d+)_(\d+)", str(lab))
        if m:
            val = (int(m.group(1)), int(m.group(2)))
            if best is None or val > best:
                best = val
    if best is None:
        return "v0_1"
    return "v%d_%d" % (best[0], best[1] + 1)


def compute_target_labels(root: Path, registry: dict, cfg: dict) -> dict:
    arts = registry.get("artifacts") or {}
    gantt_art = arts.get("month_theme_gantt") or {}
    gantt_next = next_label(list((gantt_art.get("versions") or {}).keys()))
    sr_labels = []
    for aid, art in arts.items():
        if aid.startswith("stage_replay_"):
            sr_labels.extend((art.get("versions") or {}).keys())
    sr_next = next_label(sr_labels)
    return {"month_theme_gantt": gantt_next, "stage_replay": sr_next}


def normalize_payload(obj, drop=DROP_KEYS):
    if isinstance(obj, dict):
        return {k: normalize_payload(v, drop) for k, v in obj.items() if k not in drop}
    if isinstance(obj, list):
        return [normalize_payload(v, drop) for v in obj]
    return obj


def diff_paths(a, b, path="", out=None, limit=30):
    if out is None:
        out = []
    if limit is not None and len(out) >= limit:
        return out
    if type(a) is not type(b):
        out.append((path, repr(a)[:120], repr(b)[:120]))
        return out
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append((path + "/" + k, repr(a.get(k))[:120], repr(b.get(k))[:120]))
            else:
                diff_paths(a[k], b[k], path + "/" + k, out, limit)
            if limit is not None and len(out) >= limit:
                break
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append((path + "/len", str(len(a)), str(len(b))))
        for i, (x, y) in enumerate(zip(a, b)):
            diff_paths(x, y, path + "[%d]" % i, out, limit)
            if limit is not None and len(out) >= limit:
                break
    elif a != b:
        out.append((path, repr(a)[:120], repr(b)[:120]))
    return out


# ---------------------------------------------------------------------------
# checkpoints / state
# ---------------------------------------------------------------------------
class RunState:
    def __init__(self, run_dir: Path, run_id: str, as_of: str, dry_run: bool):
        self.run_dir = run_dir
        self.run_id = run_id
        self.as_of = as_of
        self.dry_run = dry_run
        self.path = run_dir / "state.json"
        self.doc = {
            "run_id": run_id,
            "as_of": as_of,
            "dry_run": dry_run,
            "status": "RUNNING",
            "started_at": now_iso(),
            "updated_at": now_iso(),
            "steps": {},
            "published": [],
            "targets": {},
            "report_path": None,
        }
        if self.path.is_file():
            old = load_json(self.path)
            if not as_of:
                as_of = old.get("as_of") or ""
                self.as_of = as_of
                self.doc["as_of"] = as_of
            if old.get("as_of") and as_of and old.get("as_of") != as_of:
                raise StepError("run_id %s 已绑定 as_of=%s，与本次 --as-of=%s 不一致"
                                % (run_id, old.get("as_of"), as_of))
            old.update({"dry_run": dry_run, "status": "RUNNING", "updated_at": now_iso(),
                        "as_of": as_of or old.get("as_of")})
            self.doc = old

    def save(self):
        self.doc["updated_at"] = now_iso()
        write_json_lf(self.path, self.doc)

    def checkpoint_path(self, idx: int, step: str) -> Path:
        return self.run_dir / "checkpoints" / ("%02d_%s.json" % (idx, step))

    def read_checkpoint(self, idx: int, step: str) -> dict | None:
        p = self.checkpoint_path(idx, step)
        return load_json(p) if p.is_file() else None

    def write_checkpoint(self, idx: int, step: str, status: str, started_at: str,
                         duration: float, details: dict | None = None, error: str | None = None):
        doc = {
            "run_id": self.run_id,
            "step_index": idx,
            "step": step,
            "status": status,
            "started_at": started_at,
            "finished_at": now_iso(),
            "duration_sec": round(duration, 3),
            "as_of": self.as_of,
            "dry_run": self.dry_run,
            "details": details or {},
            "error": error,
        }
        write_json_lf(self.checkpoint_path(idx, step), doc)
        self.doc["steps"][step] = {
            "status": status,
            "duration_sec": doc["duration_sec"],
            "finished_at": doc["finished_at"],
            "error": error,
        }
        self.save()
        return doc


# ---------------------------------------------------------------------------
# steps
# ---------------------------------------------------------------------------
def step_market_coverage(ctx: dict) -> dict:
    root, cfg, run = ctx["root"], ctx["cfg"], ctx["run"]
    db = resolve(root, cfg["paths"]["history_scan_db"])
    if not db.is_file():
        raise StepError("history_scan.db 不存在：%s" % db)
    conn = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
    try:
        max_all, min_all, rows_all = conn.execute(
            "SELECT MAX(trade_date), MIN(trade_date), COUNT(*) FROM scan_daily").fetchone()
        by_kind = {}
        for kind in ("stock", "industry_board", "index", "concept_basket"):
            row = conn.execute(
                "SELECT MAX(d.trade_date), COUNT(*) FROM scan_daily d "
                "JOIN scan_series s ON s.series_id=d.series_id WHERE s.kind=?",
                (kind,)).fetchone()
            by_kind[kind] = {"max_date": row[0], "rows": row[1]}
    except sqlite3.Error as exc:
        raise StepError("读取 history_scan.db 失败：%s" % exc)
    finally:
        conn.close()

    as_of = ctx["as_of"] or max_all
    if not as_of:
        raise StepError("history_scan.db 为空，无法确定 --as-of")
    try:
        dt.datetime.strptime(as_of, "%Y-%m-%d")
    except ValueError:
        raise StepError("--as-of 必须是 YYYY-MM-DD：%r" % as_of)

    uncovered = []
    for kind in ("stock", "industry_board"):
        m = by_kind.get(kind) or {}
        if not m.get("max_date") or m["max_date"] < as_of:
            uncovered.append("%s 最新=%s" % (kind, m.get("max_date")))
    if uncovered or (max_all or "") < as_of:
        raise StepError(
            "history_scan.db 最新交易日 %s 未覆盖 --as-of %s（%s）；"
            "第一期不做增量数据层（history_scan.db 仍按现有方式获得），需要第二期才能更新到该日期。"
            % (max_all, as_of, "；".join(uncovered) or "全表"))
    if as_of > (max_all or ""):
        raise StepError("history_scan.db 未覆盖 --as-of %s" % as_of)

    # 生成 effective params：只覆盖 as_of 相关日期边界，阈值逐项保持冻结文件原值
    params_frozen_path = resolve(root, cfg["paths"]["params_file"])
    params = load_params(root, cfg["paths"]["params_file"])
    frozen_sha = sha256_file(params_frozen_path)
    eff = json.loads(json.dumps(params, ensure_ascii=False))
    eff["common"]["DATA_VINTAGE_DATE"] = as_of
    eff["common"]["DATA_VINTAGE_ID"] = "HS-" + as_of
    eff["detect_adjust"]["RANGE_END"] = as_of
    eff["build_board_map"]["S2_END"] = as_of
    eff["s2_core"]["S2_END"] = as_of
    params_eff_path = run.run_dir / "params_effective_v0_1.json"
    write_json_lf(params_eff_path, eff)
    ctx["params_eff_path"] = params_eff_path
    ctx["params_frozen_sha"] = frozen_sha
    ctx["as_of"] = as_of
    run.as_of = as_of
    run.doc["as_of"] = as_of
    run.doc["params_frozen_sha256"] = frozen_sha
    run.doc["params_effective"] = str(params_eff_path)

    return {
        "db": str(db),
        "db_min_date": min_all,
        "db_max_date": max_all,
        "db_rows": rows_all,
        "by_kind": by_kind,
        "as_of": as_of,
        "params_frozen_sha256": frozen_sha,
        "params_effective": str(params_eff_path),
    }


def _baseline_lab_metrics(lab_root: Path) -> dict:
    out = {}
    p = lab_root / "data" / "adjust_exclusions.json"
    if p.is_file():
        try:
            out["adjust_exclusions_rows"] = (load_json(p).get("totals") or {}).get("rows")
        except Exception:
            pass
    p = lab_root / "data" / "s2_5_sentiment_summary.json"
    if p.is_file():
        try:
            out["excluded_exrights_samples"] = (load_json(p).get("coverage") or {}).get(
                "excluded_exrights_samples")
        except Exception:
            pass
    return out


def step_lab_recompute(ctx: dict) -> dict:
    root, cfg, run = ctx["root"], ctx["cfg"], ctx["run"]
    lab_root = resolve(root, cfg["paths"]["lab_root"])
    scripts_dir = lab_root / "scripts"
    if not scripts_dir.is_dir():
        raise StepError("THREEC-LAB scripts 目录不存在：%s" % scripts_dir)
    data_dir = run.run_dir / "lab" / "data"
    out_dir = run.run_dir / "lab" / "output"
    steps_dir = run.run_dir / "lab" / "steps"
    for d in (data_dir, out_dir, steps_dir, run.run_dir / "logs"):
        d.mkdir(parents=True, exist_ok=True)
    params_eff = ctx.get("params_eff_path")
    if params_eff is None or not Path(params_eff).is_file():
        raise StepError("缺少 effective params（请先运行 market_coverage 或使用 --from-step market_coverage）")
    env = env_for_lab(root, cfg, Path(params_eff), ctx["as_of"], data_dir, out_dir)

    # 验证 THREEC-LAB 脚本已接入冻结参数（否则参数抽离不生效）
    probe = subprocess.run(
        [sys.executable, "-c",
         "import lab_common; print(lab_common.param('common','DATA_VINTAGE_DATE',''))"],
        cwd=str(scripts_dir), env=env, capture_output=True, text=True, timeout=60,
        encoding="utf-8", errors="replace")
    if probe.returncode != 0 or probe.stdout.strip() != ctx["as_of"]:
        raise StepError(
            "THREEC-LAB 脚本未接入冻结参数（THREEC_PIPELINE_PARAMS）；"
            "probe rc=%s out=%r err=%r" % (probe.returncode, probe.stdout.strip(), probe.stderr[-300:]))

    baseline = _baseline_lab_metrics(lab_root)
    results = []
    for spec in cfg["lab_scripts"]:
        script = spec["script"]
        outputs = [Path(x) for x in spec["outputs"]]
        marker = steps_dir / (script + ".ok")
        if marker.is_file() and all(
                (data_dir / o.name if o.parts[0] == "data" else out_dir / o.name).is_file()
                for o in outputs):
            results.append({"script": script, "status": "SKIPPED_EXISTS", "duration_sec": 0.0})
            continue
        log_path = run.run_dir / "logs" / (script + ".log")
        rc, elapsed, tail = run_cmd([sys.executable, str(scripts_dir / script)], scripts_dir,
                                    env, log_path, timeout=3600)
        if rc != 0:
            raise StepError("THREEC-LAB %s 失败（rc=%s）；日志：%s\n%s"
                            % (script, rc, log_path, tail))
        missing = []
        for o in outputs:
            base = data_dir if o.parts[0] == "data" else out_dir
            if not (base / o.name).is_file():
                missing.append(str(o))
        if missing:
            raise StepError("%s 完成但缺少输出：%s" % (script, ", ".join(missing)))
        write_json_lf(marker, {"script": script, "duration_sec": elapsed, "finished_at": now_iso()})
        results.append({"script": script, "status": "PASS", "duration_sec": elapsed})

    ctx["lab_data_dir"] = data_dir
    ctx["lab_out_dir"] = out_dir
    return {
        "lab_root": str(lab_root),
        "workspace_data": str(data_dir),
        "workspace_output": str(out_dir),
        "scripts": results,
        "total_duration_sec": round(sum(x["duration_sec"] for x in results), 3),
        "baseline_lab_metrics": baseline,
    }


def build_stage_candidates(ctx: dict, labels: dict) -> dict:
    """用新版 builder 在工作区生成候选产物（不写 research/artifacts）。"""
    root, cfg, run = ctx["root"], ctx["cfg"], ctx["run"]
    lab_data = Path(ctx.get("lab_data_dir") or (run.run_dir / "lab" / "data"))
    lab_out = Path(ctx.get("lab_out_dir") or (run.run_dir / "lab" / "output"))
    params_eff = Path(ctx.get("params_eff_path") or (run.run_dir / "params_effective_v0_1.json"))
    if not params_eff.is_file():
        raise StepError("缺少 effective params：%s" % params_eff)
    staged_dir = run.run_dir / "staged"
    (staged_dir / "month_theme_gantt").mkdir(parents=True, exist_ok=True)
    (staged_dir / "artifacts").mkdir(parents=True, exist_ok=True)

    # gantt
    g_label = labels["month_theme_gantt"]
    g_out = staged_dir / "month_theme_gantt" / (g_label + ".json")
    g_cmd = [
        sys.executable, str(root / cfg["artifacts"]["month_theme_gantt"]["builder"]),
        "--source", str(lab_out / "month_theme_gantt.json"),
        "--out", str(g_out),
        "--label", g_label,
        "--as-of", ctx["as_of"],
        "--params", str(params_eff),
    ]
    rc, elapsed, tail = run_cmd(g_cmd, root, os.environ.copy(),
                                run.run_dir / "logs" / "build_month_theme_gantt.log", timeout=600)
    if rc != 0:
        raise StepError("build_month_theme_gantt 失败（rc=%s）：%s" % (rc, tail))

    # stage replay
    sr_label = labels["stage_replay"]
    sr_dir = staged_dir / "artifacts"
    sr_cmd = [
        sys.executable, str(root / cfg["artifacts"]["stage_replay"]["builder"]),
        "--out-dir", str(sr_dir),
        "--csv", str(lab_data / "s4_stage_replay.csv"),
        "--json", str(lab_out / "s4_stage.json"),
        "--label", sr_label,
        "--as-of", ctx["as_of"],
        "--params", str(params_eff),
    ]
    rc, elapsed2, tail = run_cmd(sr_cmd, root, os.environ.copy(),
                                 run.run_dir / "logs" / "build_stage_replay.log", timeout=600)
    if rc != 0:
        raise StepError("build_stage_replay 失败（rc=%s）：%s" % (rc, tail))

    files = {}
    files["month_theme_gantt"] = str(g_out)
    for p in sorted((sr_dir / "stage_replay_index").glob("*.json")):
        files["stage_replay_index"] = str(p)
    for d in sorted(sr_dir.glob("stage_replay_year_*")):
        for p in sorted(d.glob("*.json")):
            files[d.name] = str(p)
    if "stage_replay_index" not in files or len(files) < 2:
        raise StepError("stage_replay 候选产物不完整：%r" % sorted(files))
    return {
        "labels": labels,
        "files": files,
        "builders": {
            "month_theme_gantt": {"duration_sec": elapsed},
            "stage_replay": {"duration_sec": elapsed2},
        },
    }


def _lab_csv_by_date(path: Path, key: str = "date") -> dict:
    import csv
    rows = {}
    with io.open(path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            rows[r[key]] = r
    return rows


def _gantt_rc_consistency(doc: dict) -> list[str]:
    """行级可信度内部一致性（合计必须对得上；不要求与旧 vintage 相等）。"""
    fails = []
    rc = doc.get("row_confidence") or {}
    cov = rc.get("coverage") or {}
    rows = rc.get("rows") or []
    total = cov.get("rows_total")
    by_status = cov.get("by_confidence_status") or {}
    by_kind = cov.get("by_kind") or {}
    by_kind_status = cov.get("by_kind_confidence_status") or {}
    if total is None:
        fails.append("gantt coverage.rows_total 缺失")
        return fails
    if sum(int(v or 0) for v in by_status.values()) != total:
        fails.append("gantt by_confidence_status 合计 %s != rows_total %s"
                     % (sum(int(v or 0) for v in by_status.values()), total))
    if sum(int(v or 0) for v in by_kind.values()) != total:
        fails.append("gantt by_kind 合计 %s != rows_total %s"
                     % (sum(int(v or 0) for v in by_kind.values()), total))
    if len(rows) != total:
        fails.append("gantt rows 行数 %d != rows_total %s" % (len(rows), total))
    for kind, n in by_kind.items():
        sub = by_kind_status.get(kind) or {}
        if sum(int(v or 0) for v in sub.values()) != int(n or 0):
            fails.append("gantt by_kind_confidence_status[%s] 合计 %s != by_kind %s"
                         % (kind, sum(int(v or 0) for v in sub.values()), n))
    tally = collections.Counter(r.get("confidence_status") for r in rows)
    for k in sorted(set(tally) | set(by_status)):
        if int(tally.get(k) or 0) != int(by_status.get(k) or 0):
            fails.append("gantt rows 状态计数 %s=%s 与 coverage=%s 不一致"
                         % (k, tally.get(k), by_status.get(k)))
    return fails


def _stage_replay_rc_consistency(doc: dict) -> list[str]:
    fails = []
    rc = doc.get("row_confidence") or {}
    summary = rc.get("summary") or {}
    for kind in ("market_day", "cluster_day"):
        d = summary.get(kind) or {}
        rows = int(d.get("rows") or 0)
        s = sum(int(d.get(x) or 0) for x in ("COMPLETE", "PARTIAL", "UNKNOWN"))
        if rows != s:
            fails.append("stage_replay %s 状态合计 %d != rows %d" % (kind, s, rows))
        mr = sum(int(v or 0) for v in (d.get("missing_reason") or {}).values())
        if int(d.get("UNKNOWN") or 0) != mr:
            fails.append("stage_replay %s missing_reason 合计 %d != UNKNOWN %s"
                         % (kind, mr, d.get("UNKNOWN")))
    yc = doc.get("year_chunks") or {}
    for kind in ("market_day", "cluster_day"):
        tot = 0
        for info in yc.values():
            conf = (info.get("confidence") or {}).get(kind) or {}
            tot += int(conf.get("rows") or 0)
        want = int((summary.get(kind) or {}).get("rows") or 0)
        if yc and tot != want:
            fails.append("stage_replay year_chunks %s 合计 %d != summary.rows %d"
                         % (kind, tot, want))
    return fails


def step_canary(ctx: dict) -> dict:
    root, cfg, run = ctx["root"], ctx["cfg"], ctx["run"]
    lab_data = Path(ctx.get("lab_data_dir") or (run.run_dir / "lab" / "data"))
    lab_out = Path(ctx.get("lab_out_dir") or (run.run_dir / "lab" / "output"))
    registry = load_registry(root)
    if not run.doc.get("targets"):
        run.doc["targets"] = compute_target_labels(root, registry, cfg)
        run.save()
    labels = run.doc["targets"]
    staged = ctx.get("staged") or build_stage_candidates(ctx, labels)
    ctx["staged"] = staged

    failures = []
    # 1) 已知波段 5 个仍命中
    comp_path = lab_data / "s2_comparison.json"
    if not comp_path.is_file():
        raise StepError("缺少 s2_comparison.json：%s" % comp_path)
    comp = load_json(comp_path)
    path_key = cfg["canary"].get("known_wave_path", "B")
    cov = comp.get("known_wave_coverage") or {}
    kw_by_name = {x.get("name"): x for x in comp.get("known_waves") or []}
    known_results = []
    for name in cfg["canary"]["known_waves"]:
        entry = kw_by_name.get(name)
        matched = bool(entry and (entry.get(path_key) or {}).get("matched"))
        known_results.append({"name": name, "matched": matched,
                              "match_count": (entry or {}).get(path_key, {}).get("match_count")})
        if not matched:
            failures.append("已知波段未命中：%s（path=%s）" % (name, path_key))
    if cov.get(path_key, 0) < int(cfg["canary"].get("min_known_wave_coverage", 5)):
        failures.append("已知波段覆盖 %s/%s，低于要求" % (cov.get(path_key), cfg["canary"].get("min_known_wave_coverage")))

    # 2) 每日涨停数与情绪面板逐日一致
    s25 = _lab_csv_by_date(lab_data / "s2_5_sentiment_market_daily.csv")
    s4_market = {}
    import csv
    with io.open(lab_data / "s4_stage_replay.csv", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("object_type") == "market":
                s4_market[r["date"]] = r
    mismatch_s4 = []
    for d, r in s25.items():
        s4 = s4_market.get(d)
        if s4 is None:
            mismatch_s4.append({"date": d, "reason": "S4 缺该日"})
            continue
        if int(float(s4.get("n_limit_up") or 0)) != int(float(r.get("limit_up_count") or 0)):
            mismatch_s4.append({"date": d, "s4": s4.get("n_limit_up"), "panel": r.get("limit_up_count")})
    if mismatch_s4:
        failures.append("S4 每日涨停数与情绪面板不一致：%d 天（示例 %r）" % (len(mismatch_s4), mismatch_s4[:3]))

    s1_counts = collections.Counter()
    with io.open(lab_data / "limit_up_events.csv", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            s1_counts[r["trade_date"]] += 1
    suspect_dates = collections.Counter()
    susp_path = lab_data / "adjust_suspects.csv"
    if susp_path.is_file():
        with io.open(susp_path, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                suspect_dates[r["trade_date"]] += 1
    s1_mismatch = []
    for d, r in s25.items():
        panel_n = int(float(r.get("limit_up_count") or 0))
        s1_n = s1_counts.get(d, 0)
        if s1_n != panel_n:
            diff = panel_n - s1_n
            ok = (d in suspect_dates) and 0 < diff <= suspect_dates[d]
            s1_mismatch.append({"date": d, "s1": s1_n, "panel": panel_n, "diff": diff,
                                "adjust_suspect_rows": suspect_dates.get(d, 0),
                                "explained_by_adjust_suspect": ok})
            if not ok:
                failures.append("S1 每日涨停数与情绪面板不可解释差异：%s（S1=%d panel=%d）"
                                % (d, s1_n, panel_n))
    if cfg["canary"].get("limit_up_panel_daily", True) and not s25:
        failures.append("情绪面板为空")

    # 3) 行级可信度：合计必须内部对得上；与旧 vintage 的差异如实记录（数据推进允许变化）
    cur_gantt = load_json(current_artifact_path(root, registry, "month_theme_gantt"))
    cand_gantt = load_json(Path(staged["files"]["month_theme_gantt"]))
    old_cov = (cur_gantt.get("row_confidence") or {}).get("coverage") or {}
    new_cov = (cand_gantt.get("row_confidence") or {}).get("coverage") or {}
    rc_gantt_checks = {
        "rows_total": [old_cov.get("rows_total"), new_cov.get("rows_total")],
        "by_confidence_status": [old_cov.get("by_confidence_status"), new_cov.get("by_confidence_status")],
        "by_kind_confidence_status": [old_cov.get("by_kind_confidence_status"),
                                      new_cov.get("by_kind_confidence_status")],
    }
    gantt_consistency_fails = _gantt_rc_consistency(cand_gantt)
    for msg in gantt_consistency_fails:
        failures.append(msg)

    cur_idx = load_json(current_artifact_path(root, registry, "stage_replay_index"))
    cand_idx = load_json(Path(staged["files"]["stage_replay_index"]))
    old_sum = (cur_idx.get("row_confidence") or {}).get("summary")
    new_sum = (cand_idx.get("row_confidence") or {}).get("summary")
    stage_consistency_fails = _stage_replay_rc_consistency(cand_idx)
    for msg in stage_consistency_fails:
        failures.append(msg)

    if failures:
        raise StepError("金丝雀校验未通过：" + "；".join(failures))

    return {
        "known_waves": known_results,
        "known_wave_coverage": cov,
        "daily_limit_up": {
            "s4_vs_sentiment_mismatch_days": len(mismatch_s4),
            "s1_vs_sentiment_mismatch_days": len(s1_mismatch),
            "s1_mismatches": s1_mismatch,
        },
        "row_confidence_gantt": rc_gantt_checks,
        "row_confidence_gantt_changed": any(v[0] != v[1] for v in rc_gantt_checks.values()),
        "row_confidence_gantt_consistency_ok": not gantt_consistency_fails,
        "row_confidence_stage_replay_equal": old_sum == new_sum,
        "row_confidence_stage_replay_consistency_ok": not stage_consistency_fails,
        "row_confidence_stage_replay_old": old_sum,
        "row_confidence_stage_replay_new": new_sum,
        "staged": staged,
    }


def _annotation_for(artifact_id: str, label: str, tpl: dict, builder_rel: str,
                    as_of: str, payload: dict, notes: str) -> dict:
    confidence = None
    rc = payload.get("row_confidence") or {}
    if artifact_id == "month_theme_gantt":
        cov = rc.get("coverage") or {}
        st = cov.get("by_confidence_status") or {}
        confidence = {
            "rows": cov.get("rows_total"),
            "COMPLETE": st.get("COMPLETE"),
            "PARTIAL": st.get("PARTIAL"),
            "UNKNOWN": st.get("UNKNOWN"),
            "layer": "HISTORICAL_DESCRIPTION",
        }
    else:
        summary = rc.get("summary") or {}
        confidence = {
            "market_day": summary.get("market_day"),
            "cluster_day": summary.get("cluster_day"),
            "layer": "HISTORICAL_DESCRIPTION",
        }
    return {
        "annotation_version": label,
        "artifact_id": artifact_id,
        "label": label,
        "owner": tpl.get("owner", "research"),
        "family": tpl.get("family"),
        "kind": tpl.get("kind", "HISTORICAL_DESCRIPTION"),
        "layer": tpl.get("layer", "HISTORICAL_DESCRIPTION"),
        "inputs_declared": [],
        "reproducibility": tpl.get("reproducibility", "STRUCTURE_ONLY"),
        "verification": tpl.get("verification", "PROVISIONAL"),
        "data_vintage": "HS-" + as_of,
        "vintage_state": tpl.get("vintage_state", "EMBEDDED_DATA_VINTAGE"),
        "embedded_version": None,
        "builder": {"script": builder_rel},
        "actor": tpl.get("actor", "pipeline:update_pipeline"),
        "confidence": confidence,
        "notes": notes,
    }


def step_publish(ctx: dict) -> dict:
    root, cfg, run = ctx["root"], ctx["cfg"], ctx["run"]
    registry = load_registry(root)
    if not run.doc.get("targets"):
        run.doc["targets"] = compute_target_labels(root, registry, cfg)
        run.save()
    labels = run.doc["targets"]
    staged = ctx.get("staged")
    if staged is None:
        # 从 checkpoint 恢复或重建
        cp = run.read_checkpoint(3, "canary")
        if cp and (cp.get("details") or {}).get("staged"):
            staged = cp["details"]["staged"]
        else:
            staged = build_stage_candidates(ctx, labels)
        ctx["staged"] = staged

    # ---- 等价性门禁（默认阻断；显式 --accept-changes 才放行数据推进差异）----
    accept_changes = bool(ctx.get("accept_changes"))
    run.doc["accept_changes"] = accept_changes
    eq_details = []
    same_vintage_failures = []
    allow_data_change = False
    diff_dir = run.run_dir / "equivalence_diffs"
    for aid in sorted(staged["files"]):
        cand_path = Path(staged["files"][aid])
        cur_path = current_artifact_path(root, registry, aid)
        cur_doc = load_json(cur_path)
        cand_doc = load_json(cand_path)
        old_vintage = cur_doc.get("data_vintage")
        if isinstance(old_vintage, dict):
            old_vintage = old_vintage.get("vintage_id")
        new_vintage = "HS-" + ctx["as_of"]
        same_vintage = (old_vintage == new_vintage) if old_vintage else False
        if old_vintage and old_vintage != new_vintage:
            allow_data_change = True
        norm_cur = normalize_payload(cur_doc)
        norm_cand = normalize_payload(cand_doc)
        diffs = diff_paths(norm_cur, norm_cand, limit=None)
        cur_label = (registry["artifacts"][aid].get("current") or {}).get("label")
        cand_label = labels["month_theme_gantt"] if aid == "month_theme_gantt" else labels["stage_replay"]
        diff_file = None
        if diffs:
            diff_dir.mkdir(parents=True, exist_ok=True)
            dp = diff_dir / (aid + ".json")
            write_json_lf(dp, {
                "artifact_id": aid,
                "current_label": cur_label,
                "candidate_label": cand_label,
                "old_vintage": old_vintage,
                "new_vintage": new_vintage,
                "diff_count": len(diffs),
                "diffs": [{"path": p, "old": o, "new": n} for p, o, n in diffs],
            })
            diff_file = rel_posix(root, dp)
        eq_details.append({
            "artifact_id": aid,
            "current_label": cur_label,
            "candidate_label": cand_label,
            "old_vintage": old_vintage,
            "new_vintage": new_vintage,
            "numeric_equal": len(diffs) == 0,
            "diff_count": len(diffs),
            "diff_samples": diffs[:8],
            "diff_file": diff_file,
        })
        if diffs and same_vintage:
            same_vintage_failures.append("%s 数值不一致（%d 处，示例 %r）" % (aid, len(diffs), diffs[:3]))
    total_diffs = sum(int(x["diff_count"] or 0) for x in eq_details)
    changed_artifacts = [x["artifact_id"] for x in eq_details if x["diff_count"]]
    if same_vintage_failures:
        raise StepError("等价性验收失败：数据 vintage 未变但产物数值不同，视为改了口径，停止发布。"
                        + "；".join(same_vintage_failures[:5]))
    if total_diffs and not accept_changes:
        raise StepError(
            "等价性验收阻断：数据 vintage 推进后 %d 个产物存在 %d 处数值差异（%s）。"
            "管线默认阻断；请先审阅差异清单（%s/equivalence_diffs/）确认逐条可解释，"
            "再显式加 --accept-changes 放行。"
            % (len(changed_artifacts), total_diffs, ", ".join(changed_artifacts),
               rel_posix(root, run.run_dir)))
    eq_ok = total_diffs == 0
    accepted_changes = bool(total_diffs and accept_changes)
    eq_doc = {
        "ok": eq_ok,
        "differences_present": total_diffs > 0,
        "accepted_changes": accepted_changes,
        "accept_changes_flag": accept_changes,
        "allow_data_change": allow_data_change,
        "total_diff_count": total_diffs,
        "changed_artifacts": changed_artifacts,
        "artifacts": eq_details,
    }
    run.save()

    if run.dry_run:
        return {
            "dry_run": True,
            "equivalence": eq_doc,
            "published": [],
            "note": "dry-run：等价性已校验，未写注解、未发布、未切指针",
        }

    # ---- 生成注解文件 ----
    gantt_tpl = cfg["artifacts"]["month_theme_gantt"]["annotation"]
    sr_tpl = cfg["artifacts"]["stage_replay"]["annotation"]
    ann_paths = {}
    for aid, p in staged["files"].items():
        if aid == "month_theme_gantt":
            label = labels["month_theme_gantt"]
            tpl = gantt_tpl
            builder_rel = cfg["artifacts"]["month_theme_gantt"]["builder"]
            payload = load_json(Path(p))
            notes = ("数据更新管线从 THREEC-LAB 重算结果搬入（as_of=%s）；剔除春节轴；"
                     "行级可信度按冻结阈值派生；数值等价性由管线门禁校验。不生成概率/评分/预测。"
                     % ctx["as_of"])
        else:
            label = labels["stage_replay"]
            tpl = sr_tpl
            builder_rel = cfg["artifacts"]["stage_replay"]["builder"]
            payload = load_json(Path(p))
            notes = ("数据更新管线从 THREEC-LAB S4 重算结果搬入（as_of=%s）；只读转写，不重算阶段；"
                     "行级可信度按冻结阈值派生；数值等价性由管线门禁校验。不生成概率/评分/预测。"
                     % ctx["as_of"])
        ann = _annotation_for(aid, label, tpl, builder_rel, ctx["as_of"], payload, notes)
        ann_path = root / "research" / "annotations" / aid / (label + ".json")
        write_json_lf(ann_path, ann)
        ann_paths[aid] = rel_posix(root, ann_path)

    published = []
    # ---- 发布 gantt ----
    g_label = labels["month_theme_gantt"]
    g_rel_out = "research/artifacts/month_theme_gantt/%s.json" % g_label
    g_spec = {
        "outputs": [{
            "match": g_rel_out,
            "artifact_id": "month_theme_gantt",
            "label": g_label,
            "annotation": ann_paths["month_theme_gantt"],
        }]
    }
    g_spec_path = run.run_dir / "publish_spec_gantt.json"
    write_json_lf(g_spec_path, g_spec)
    g_cmd = [
        sys.executable, "-m", "research.governance.run_builder",
        "--spec", str(g_spec_path), "--run-id", run.run_id + "-gantt",
        "--", cfg["artifacts"]["month_theme_gantt"]["builder"],
        "--source", str(Path(ctx.get("lab_out_dir") or (run.run_dir / "lab" / "output")) / "month_theme_gantt.json"),
        "--out", g_rel_out,
        "--label", g_label,
        "--as-of", ctx["as_of"],
        "--params", str(ctx.get("params_eff_path") or (run.run_dir / "params_effective_v0_1.json")),
    ]
    rc, elapsed, tail = run_cmd(g_cmd, root, os.environ.copy(),
                                run.run_dir / "logs" / "publish_gantt.log", timeout=600)
    if rc != 0:
        raise StepError("run_builder 发布 month_theme_gantt 失败（rc=%s）：%s" % (rc, tail))
    for line in (tail or "").splitlines():
        m = re.match(r"\s*(\S+)@(\S+) -> (\S+) \(seq (\d+)\)", line)
        if m:
            published.append({"artifact_id": m.group(1), "label": m.group(2),
                              "path": m.group(3), "seq": int(m.group(4))})

    # ---- 发布 stage replay ----
    sr_label = labels["stage_replay"]
    sr_aids = sorted(a for a in staged["files"] if a.startswith("stage_replay_"))
    sr_spec = {"outputs": [{
        "match": "research/artifacts/%s/%s.json" % (aid, sr_label),
        "artifact_id": aid,
        "label": sr_label,
        "annotation": ann_paths[aid],
    } for aid in sr_aids]}
    sr_spec_path = run.run_dir / "publish_spec_stage_replay.json"
    write_json_lf(sr_spec_path, sr_spec)
    lab_data = Path(ctx.get("lab_data_dir") or (run.run_dir / "lab" / "data"))
    lab_out = Path(ctx.get("lab_out_dir") or (run.run_dir / "lab" / "output"))
    sr_cmd = [
        sys.executable, "-m", "research.governance.run_builder",
        "--spec", str(sr_spec_path), "--run-id", run.run_id + "-stage-replay",
        "--", cfg["artifacts"]["stage_replay"]["builder"],
        "--out-dir", "research/artifacts",
        "--csv", str(lab_data / "s4_stage_replay.csv"),
        "--json", str(lab_out / "s4_stage.json"),
        "--label", sr_label,
        "--as-of", ctx["as_of"],
        "--params", str(ctx.get("params_eff_path") or (run.run_dir / "params_effective_v0_1.json")),
    ]
    rc2, elapsed2, tail2 = run_cmd(sr_cmd, root, os.environ.copy(),
                                   run.run_dir / "logs" / "publish_stage_replay.log", timeout=900)
    if rc2 != 0:
        raise StepError("run_builder 发布 stage_replay 失败（rc=%s）：%s" % (rc2, tail2))
    for line in (tail2 or "").splitlines():
        m = re.match(r"\s*(\S+)@(\S+) -> (\S+) \(seq (\d+)\)", line)
        if m:
            published.append({"artifact_id": m.group(1), "label": m.group(2),
                              "path": m.group(3), "seq": int(m.group(4))})
    if not published:
        raise StepError("run_builder 未报告已发布产物，请检查日志")
    run.doc["published"] = published
    run.save()
    return {
        "dry_run": False,
        "equivalence": eq_doc,
        "published": published,
        "publish_durations": {"gantt": elapsed, "stage_replay": elapsed2},
        "pointer_switched": False,
    }


def step_regenerate(ctx: dict) -> dict:
    root, cfg, run = ctx["root"], ctx["cfg"], ctx["run"]
    if run.dry_run:
        return {"dry_run": True, "skipped": True,
                "note": "dry-run：跳过 registry/消费映射/访问层重生"}
    results = []
    for i, cmd in enumerate(cfg.get("regenerate_commands") or []):
        log_path = run.run_dir / "logs" / ("regenerate_%02d_%s.log" % (i, Path(cmd[1]).stem))
        rc, elapsed, tail = run_cmd(list(cmd), root, os.environ.copy(), log_path, timeout=600)
        results.append({"cmd": cmd, "rc": rc, "duration_sec": elapsed})
        if rc != 0:
            raise StepError("重生步骤失败：%s（rc=%s）：%s" % (" ".join(cmd), rc, tail))
    return {"dry_run": False, "commands": results}


def step_frontend_build(ctx: dict) -> dict:
    root, cfg, run = ctx["root"], ctx["cfg"], ctx["run"]
    if run.dry_run:
        return {"dry_run": True, "skipped": True, "note": "dry-run：跳过前端构建"}
    cmd = cfg.get("frontend_build_command") or ["npm", "run", "build"]
    log_path = run.run_dir / "logs" / "frontend_build.log"
    rc, elapsed, tail = run_cmd(list(cmd), root, os.environ.copy(), log_path, timeout=900)
    if rc != 0:
        raise StepError("前端构建失败（rc=%s）：%s" % (rc, tail))
    return {"dry_run": False, "cmd": cmd, "duration_sec": elapsed}


def _theme_month_n(doc: dict) -> dict:
    out = {}
    rows = ((doc.get("row_confidence") or {}).get("rows")) or []
    for r in rows:
        conc = r.get("conclusion") or {}
        if conc.get("kind") != "theme_month":
            continue
        out[(conc.get("theme"), conc.get("month"))] = conc.get("wave_count")
    return out


def step_report(ctx: dict) -> dict:
    root, cfg, run = ctx["root"], ctx["cfg"], ctx["run"]
    registry = load_registry(root)
    labels = run.doc.get("targets") or compute_target_labels(root, registry, cfg)
    staged = ctx.get("staged")
    if staged is None:
        cp = run.read_checkpoint(3, "canary")
        if cp and (cp.get("details") or {}).get("staged"):
            staged = cp["details"]["staged"]
        else:
            staged = build_stage_candidates(ctx, labels)
        ctx["staged"] = staged

    cur_gantt = load_json(current_artifact_path(root, registry, "month_theme_gantt"))
    cand_gantt = load_json(Path(staged["files"]["month_theme_gantt"]))
    cur_idx = load_json(current_artifact_path(root, registry, "stage_replay_index"))
    cand_idx = load_json(Path(staged["files"]["stage_replay_index"]))

    old_c, new_c = cur_gantt.get("counts") or {}, cand_gantt.get("counts") or {}
    old_eff = (cur_gantt.get("summary") or {}).get("effective") or {}
    new_eff = (cand_gantt.get("summary") or {}).get("effective") or {}

    old_cells, new_cells = _theme_month_n(cur_gantt), _theme_month_n(cand_gantt)
    cell_deltas = []
    for key in sorted(set(old_cells) | set(new_cells)):
        o, n = old_cells.get(key), new_cells.get(key)
        if o is None or n is None:
            delta = (n or 0) - (o or 0)
        else:
            delta = n - o
        cell_deltas.append((key[0], key[1], o, n, delta))
    top_cells = sorted(cell_deltas, key=lambda x: (-abs(x[4]), -(x[3] or 0), str(x[0]), x[1]))[:20]
    changed_cells = [x for x in cell_deltas if x[4] != 0]

    old_cov = (cur_gantt.get("row_confidence") or {}).get("coverage") or {}
    new_cov = (cand_gantt.get("row_confidence") or {}).get("coverage") or {}
    old_sum = (cur_idx.get("row_confidence") or {}).get("summary") or {}
    new_sum = (cand_idx.get("row_confidence") or {}).get("summary") or {}

    lab_cp = run.read_checkpoint(2, "lab_recompute")
    baseline = ((lab_cp or {}).get("details") or {}).get("baseline_lab_metrics") or {}
    lab_data = Path(ctx.get("lab_data_dir") or (run.run_dir / "lab" / "data"))
    new_adjust_rows = None
    new_excl_samples = None
    p = lab_data / "adjust_exclusions.json"
    if p.is_file():
        new_adjust_rows = (load_json(p).get("totals") or {}).get("rows")
    p = lab_data / "s2_5_sentiment_summary.json"
    if p.is_file():
        new_excl_samples = (load_json(p).get("coverage") or {}).get("excluded_exrights_samples")

    pub_cp = run.read_checkpoint(4, "publish")
    pub_details = (pub_cp or {}).get("details") or {}
    eq = pub_details.get("equivalence") or {}
    canary_cp = run.read_checkpoint(3, "canary")
    canary = (canary_cp or {}).get("details") or {}

    steps_lines = []
    total_dur = 0.0
    for idx, step in enumerate(cfg["steps"], start=1):
        cp = run.read_checkpoint(idx, step)
        if cp:
            total_dur += float(cp.get("duration_sec") or 0)
            note = ""
            if cp["status"] != "PASS":
                note = cp["status"]
            steps_lines.append("| %d | %s | %s | %.2f | %s |"
                               % (idx, step, cp["status"], cp.get("duration_sec") or 0, note))

    def d(old, new):
        if old is None or new is None:
            return "—"
        return "%+d" % (new - old)

    lines = []
    lines.append("# THREEC 数据更新报告（update_report）")
    lines.append("")
    lines.append("- run_id：`%s`" % run.run_id)
    lines.append("- as_of：`%s`" % ctx["as_of"])
    lines.append("- 模式：%s" % ("dry-run（不发布/不重生/不构建）" if run.dry_run else
                                ("完整执行（--accept-changes 已显式放行数据变化差异；已发布新版本，未切 current 指针）"
                                 if run.doc.get("accept_changes") else
                                 "完整执行（已发布新版本，未切 current 指针）")))
    lines.append("- 生成时间：%s" % now_iso())
    lines.append("- 冻结参数：`%s`（sha256 `%s`）"
                 % (cfg["paths"]["params_file"], (run.doc.get("params_frozen_sha256") or "")[:16]))
    lines.append("- 配置：`%s`（lab_root=`%s`，history_scan_db=`%s`）"
                 % (CONFIG_REL, cfg["paths"]["lab_root"], cfg["paths"]["history_scan_db"]))
    lines.append("- 指针状态：**未切 current 指针**；线上继续使用上一版（`month_theme_gantt@%s`、`stage_replay_*@%s`）。"
                 % (((registry["artifacts"]["month_theme_gantt"].get("current") or {}).get("label")),
                    ((registry["artifacts"]["stage_replay_index"].get("current") or {}).get("label"))))
    if not run.dry_run and run.doc.get("published"):
        lines.append("- 本次新发布版本：`month_theme_gantt@%s`、`stage_replay_*@%s`（共 %d 个产物，待单独命令切指针）"
                     % (labels["month_theme_gantt"], labels["stage_replay"], len(run.doc["published"])))
        lines.append("- 切指针命令（默认不执行）：`python -m research.pipeline.switch_pointer --run-id %s`" % run.run_id)
    lines.append("")
    cov_cp = run.read_checkpoint(1, "market_coverage")
    cov_details = (cov_cp or {}).get("details") or {}
    lines.append("## 0. 数据覆盖（history_scan.db）")
    lines.append("")
    lines.append("- 覆盖区间：`%s` → `%s`；`scan_daily` 总行数 %s"
                 % (cov_details.get("db_min_date"), cov_details.get("db_max_date"),
                    cov_details.get("db_rows")))
    for kind, info in sorted((cov_details.get("by_kind") or {}).items()):
        lines.append("- `%s`：最新交易日 %s，行数 %s"
                     % (kind, (info or {}).get("max_date"), (info or {}).get("rows")))
    lines.append("")
    lines.append("## 1. 核心数值变化")
    lines.append("")
    lines.append("| 指标 | 当前已发布 | 本次重算 | 变化 |")
    lines.append("|---|---:|---:|---:|")
    lines.append("| 波数（month_theme_gantt.counts.waves） | %s | %s | %s |"
                 % (old_c.get("waves"), new_c.get("waves"), d(old_c.get("waves"), new_c.get("waves"))))
    lines.append("| 主题波段（episodes） | %s | %s | %s |"
                 % (old_c.get("episodes"), new_c.get("episodes"), d(old_c.get("episodes"), new_c.get("episodes"))))
    lines.append("| 主题数（themes） | %s | %s | %s |"
                 % (old_c.get("themes"), new_c.get("themes"), d(old_c.get("themes"), new_c.get("themes"))))
    lines.append("| 行业板块数（boards） | %s | %s | %s |"
                 % (old_c.get("boards"), new_c.get("boards"), d(old_c.get("boards"), new_c.get("boards"))))
    lines.append("| 有效走出（effective） | %s | %s | %s |"
                 % (old_eff.get("effective"), new_eff.get("effective"),
                    d(old_eff.get("effective"), new_eff.get("effective"))))
    lines.append("| 可评估波数（evaluable） | %s | %s | %s |"
                 % (old_eff.get("evaluable"), new_eff.get("evaluable"),
                    d(old_eff.get("evaluable"), new_eff.get("evaluable"))))
    lines.append("| 末端截断（censored） | %s | %s | %s |"
                 % (old_eff.get("censored"), new_eff.get("censored"),
                    d(old_eff.get("censored"), new_eff.get("censored"))))
    lines.append("")
    lines.append("## 2. 主题×月份格子 n 变化最大的前 20 个")
    lines.append("")
    if not changed_cells:
        lines.append("本期 0 个主题×月份格子的 n 发生变化（以下按 n 从大到小列出前 20 个格子）。")
    else:
        lines.append("本期 %d 个格子的 n 发生变化；以下按 |Δn| 从大到小列出前 20 个。" % len(changed_cells))
    lines.append("")
    lines.append("| 主题 | 月份 | 旧 n | 新 n | Δn |")
    lines.append("|---|---:|---:|---:|---:|")
    for theme, month, o, n, delta in top_cells:
        lines.append("| %s | %s | %s | %s | %s |"
                     % (theme, month, o if o is not None else "—", n if n is not None else "—", "%+d" % delta))
    lines.append("")
    lines.append("## 3. 被排除条数增减")
    lines.append("")
    lines.append("| 排除项 | 旧 | 新 | 变化 |")
    lines.append("|---|---:|---:|---:|")
    lines.append("| 除权嫌疑排除条数（adjust_exclusions.totals.rows） | %s | %s | %s |"
                 % (baseline.get("adjust_exclusions_rows"), new_adjust_rows,
                    d(baseline.get("adjust_exclusions_rows"), new_adjust_rows)))
    lines.append("| 情绪面板除权样本排除（excluded_exrights_samples） | %s | %s | %s |"
                 % (baseline.get("excluded_exrights_samples"), new_excl_samples,
                    d(baseline.get("excluded_exrights_samples"), new_excl_samples)))
    old_wave = (old_cov.get("wave") or {}).get("excluded_end_truncated")
    new_wave = (new_cov.get("wave") or {}).get("excluded_end_truncated")
    lines.append("| 甘特末端截断排除波数 | %s | %s | %s |" % (old_wave, new_wave, d(old_wave, new_wave)))
    old_tm = (old_cov.get("theme_month") or {}).get("exclusion_entries")
    new_tm = (new_cov.get("theme_month") or {}).get("exclusion_entries")
    lines.append("| 甘特主题×月排除条目 | %s | %s | %s |" % (old_tm, new_tm, d(old_tm, new_tm)))
    for kind in ("market_day", "cluster_day"):
        o = old_sum.get(kind) or {}
        n = new_sum.get(kind) or {}
        lines.append("| 阶段回放 %s 非 COMPLETE 条数（PARTIAL+UNKNOWN） | %s | %s | %s |"
                     % (kind,
                        (o.get("PARTIAL") or 0) + (o.get("UNKNOWN") or 0),
                        (n.get("PARTIAL") or 0) + (n.get("UNKNOWN") or 0),
                        d((o.get("PARTIAL") or 0) + (o.get("UNKNOWN") or 0),
                          (n.get("PARTIAL") or 0) + (n.get("UNKNOWN") or 0))))
    lines.append("")
    lines.append("## 4. 金丝雀校验")
    lines.append("")
    kw = canary.get("known_waves") or []
    lines.append("- 5 个已知波段命中：%s" % ("；".join("%s=%s" % (x["name"], "命中" if x["matched"] else "未命中")
                                               for x in kw) or "（未记录）"))
    dl = canary.get("daily_limit_up") or {}
    lines.append("- 每日涨停数：S4 回放 vs 情绪面板不一致 %s 天；S1 事件表 vs 情绪面板差异 %s 天（均由 adjust_suspect 排除解释）"
                 % (dl.get("s4_vs_sentiment_mismatch_days"), dl.get("s1_vs_sentiment_mismatch_days")))
    rc = canary.get("row_confidence_gantt") or {}
    rt = rc.get("rows_total") or [None, None]
    bs = rc.get("by_confidence_status") or [{}, {}]
    lines.append("- 行级可信度状态合计：甘特 `rows_total` %s → %s；状态 %s → %s；内部合计一致=%s；阶段回放 summary 与旧一致=%s、内部合计一致=%s"
                 % (rt[0], rt[1], bs[0], bs[1],
                    canary.get("row_confidence_gantt_consistency_ok"),
                    canary.get("row_confidence_stage_replay_equal"),
                    canary.get("row_confidence_stage_replay_consistency_ok")))
    if canary.get("row_confidence_gantt_changed") or not canary.get("row_confidence_stage_replay_equal"):
        lines.append("- 行级可信度变化（数据推进导致）：阶段回放旧 summary=%s → 新 summary=%s"
                     % (canary.get("row_confidence_stage_replay_old"),
                        canary.get("row_confidence_stage_replay_new")))
    lines.append("")
    lines.append("## 5. 等价性验收")
    lines.append("")
    if eq.get("ok"):
        conclusion = "**数值与当前已发布版本一致**（忽略 label/sha/时间戳/provenance 等元数据）"
    elif eq.get("accepted_changes"):
        conclusion = ("**存在 %d 处数值差异，已由 --accept-changes 显式放行**（逐条列于本节；"
                      "均来自数据 vintage 推进，金丝雀已知波段与行级可信度合计校验通过）"
                      % int(eq.get("total_diff_count") or 0))
    else:
        conclusion = "**失败 / 未通过**"
    lines.append("- 结论：%s" % conclusion)
    lines.append("- 比较产物数：%s；允许数据变化（as_of 推进）：%s；差异总数：%s；--accept-changes=%s"
                 % (len(eq.get("artifacts") or []), eq.get("allow_data_change"),
                    eq.get("total_diff_count"), eq.get("accept_changes_flag")))
    lines.append("")
    if eq.get("artifacts"):
        lines.append("| 产物 | 当前版本 | 新版本 | 旧 vintage | 新 vintage | 数值一致 | 差异数 |")
        lines.append("|---|---|---|---|---|---|---:|")
        for a in eq["artifacts"]:
            lines.append("| %s | %s | %s | %s | %s | %s | %s |"
                         % (a.get("artifact_id"), a.get("current_label"), a.get("candidate_label"),
                            a.get("old_vintage"), a.get("new_vintage"),
                            "是" if a.get("numeric_equal") else "否", a.get("diff_count")))
        lines.append("")
    # 逐条列出全部差异（来自 run 工作区 equivalence_diffs/*.json）
    if eq.get("differences_present"):
        lines.append("### 5.1 逐条差异清单")
        lines.append("")
        for a in eq.get("artifacts") or []:
            if not a.get("diff_count"):
                continue
            lines.append("#### %s（%s → %s，%d 处）"
                         % (a.get("artifact_id"), a.get("old_vintage"), a.get("new_vintage"),
                            int(a.get("diff_count") or 0)))
            lines.append("")
            diff_rel = a.get("diff_file")
            diff_path = (root / diff_rel) if diff_rel else None
            if diff_path and diff_path.is_file():
                dd = load_json(diff_path)
                for item in dd.get("diffs") or []:
                    lines.append("- `%s`：`%s` → `%s`"
                                 % (item.get("path"), item.get("old"), item.get("new")))
            else:
                for pth, o, n in a.get("diff_samples") or []:
                    lines.append("- `%s`：`%s` → `%s`" % (pth, o, n))
                lines.append("- （仅前 8 条示例；完整清单见 run 工作区）")
            lines.append("")
    lines.append("## 6. 各步骤耗时")
    lines.append("")
    lines.append("| # | 步骤 | 状态 | 耗时（秒） | 备注 |")
    lines.append("|---:|---|---|---:|---|")
    lines.extend(steps_lines)
    lines.append("")
    lines.append("总耗时：%.2f 秒（日志位于 `.tmp/update_pipeline/%s/logs/`，本报告不粘贴日志）" % (total_dur, run.run_id))
    lines.append("")
    lines.append("## 7. 局限与第一期明确未覆盖")
    lines.append("")
    lines.append("- **幸存者偏差**：本次仅对库内既有 5,582 只个股追加新交易日；期间新上市或已退市股票不在库内，无法补入（退市股数据源不提供完整历史），如实记录，不补造。")
    lines.append("- **概念篮子**：`concept_basket` 在 V2 库口径下为 0 条，本次不补；概念相关历史统计不可复现。")
    lines.append("- **复权口径**：`history_scan.db` 全部 `price_type='raw'`，无复权因子/分红送转字段；除权嫌疑日仅能事后检测并排除。")
    lines.append("- **增量数据层**：`history_scan.db` 由 `scripts/fetch_history_scan_incremental_v0_1.py` 手工增量追加；管线本身仍只检查覆盖，若库覆盖不到 `--as-of` 直接报错。")
    lines.append("- 不自动切 current 指针：切指针必须单独执行 `python -m research.pipeline.switch_pointer`，默认不执行。")
    lines.append("- 不覆盖 THREEC-LAB 的其余产物（如 HTML/案例/结论/稳健性等）；本管线只搬入 `month_theme_gantt` 与 `stage_replay_*`。")
    lines.append("- 不改任何口径、阈值数值或已发布产物字节；数值差异默认阻断，只有显式 `--accept-changes` 才放行。")
    lines.append("")

    report_path = resolve(root, cfg["paths"]["report_path"])
    write_text_lf(report_path, "\n".join(lines))
    run.doc["report_path"] = rel_posix(root, report_path)
    run.save()
    return {"report_path": rel_posix(root, report_path), "bytes": report_path.stat().st_size}


STEP_FUNCS = {
    "market_coverage": step_market_coverage,
    "lab_recompute": step_lab_recompute,
    "canary": step_canary,
    "publish": step_publish,
    "regenerate": step_regenerate,
    "frontend_build": step_frontend_build,
    "report": step_report,
}


def resolve_step_arg(cfg: dict, value: str) -> tuple[int, str]:
    steps = cfg["steps"]
    if value.isdigit():
        idx = int(value)
        if 1 <= idx <= len(steps):
            return idx, steps[idx - 1]
    if value in steps:
        return steps.index(value) + 1, value
    raise StepError("未知 --from-step=%r；可用步骤：%s" % (value, ", ".join(
        "%d:%s" % (i, s) for i, s in enumerate(steps, 1))))


def find_latest_run(workspace: Path) -> str | None:
    if not workspace.is_dir():
        return None
    runs = [p for p in workspace.iterdir() if p.is_dir() and (p / "state.json").is_file()]
    if not runs:
        return None
    runs.sort(key=lambda p: (p / "state.json").stat().st_mtime)
    return runs[-1].name


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="THREEC 数据更新管线（七步编排 + 报告）")
    ap.add_argument("--as-of", default=None, help="目标数据日期 YYYY-MM-DD（缺省=history_scan.db 最新交易日）")
    ap.add_argument("--dry-run", action="store_true", help="跑覆盖/重算/金丝雀/等价性并出报告，不发布/不重生/不构建")
    ap.add_argument("--from-step", default=None, help="从指定步骤开始（名称或 1-7 序号）；需配合已有 run-id")
    ap.add_argument("--run-id", default=None, help="复用/指定工作区 run_id（可重入）")
    ap.add_argument("--accept-changes", action="store_true",
                    help="显式放行数据 vintage 推进导致的产物数值差异（默认阻断；差异仍逐条写入报告）")
    args = ap.parse_args(argv)

    root = ROOT
    cfg = load_config(root)
    workspace = resolve(root, cfg["paths"]["workspace_root"])
    workspace.mkdir(parents=True, exist_ok=True)

    if args.run_id:
        run_id = args.run_id
    elif args.from_step:
        run_id = find_latest_run(workspace)
        if not run_id:
            print("FAIL: --from-step 需要已有 run 工作区，但 %s 下没有 state.json" % workspace)
            return 2
    else:
        run_id = dt.datetime.now().strftime("%Y%m%dT%H%M%S")

    run_dir = workspace / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    try:
        run = RunState(run_dir, run_id, args.as_of or "", args.dry_run)
        start_idx = 1
        if args.from_step:
            start_idx, _ = resolve_step_arg(cfg, args.from_step)
            for i, step in enumerate(cfg["steps"][:start_idx - 1], start=1):
                cp = run.read_checkpoint(i, step)
                if not cp or cp.get("status") not in ("PASS", "SKIPPED_DRY_RUN"):
                    raise StepError("--from-step %s 需要前序步骤已完成：%s 状态=%s"
                                    % (args.from_step, step, (cp or {}).get("status")))
        ctx = {"root": root, "cfg": cfg, "run": run, "as_of": args.as_of or run.doc.get("as_of") or "",
               "accept_changes": bool(args.accept_changes)}
        if args.accept_changes:
            run.doc["accept_changes"] = True
        # 恢复前序上下文
        if run.doc.get("params_effective"):
            pe = Path(run.doc["params_effective"])
            if pe.is_file():
                ctx["params_eff_path"] = pe
        ctx["lab_data_dir"] = run_dir / "lab" / "data"
        ctx["lab_out_dir"] = run_dir / "lab" / "output"
        ctx["staged"] = None
        run.doc["status"] = "RUNNING"
        run.save()

        for idx, step in enumerate(cfg["steps"], start=1):
            if idx < start_idx:
                continue
            started_at = now_iso()
            t0 = time.time()
            print("[%d/%d] %s ..." % (idx, len(cfg["steps"]), step), flush=True)
            try:
                details = STEP_FUNCS[step](ctx)
            except Exception as exc:  # noqa: BLE001
                elapsed = time.time() - t0
                run.write_checkpoint(idx, step, "FAILED", started_at, elapsed,
                                     details={}, error=str(exc))
                run.doc["status"] = "FAILED"
                run.save()
                print("FAIL [%s] %s" % (step, exc), flush=True)
                print("已停止；未切指针，线上继续使用上一版。", flush=True)
                return 1
            elapsed = time.time() - t0
            status = "PASS"
            if step in ("regenerate", "frontend_build") and run.dry_run:
                status = "SKIPPED_DRY_RUN"
            run.write_checkpoint(idx, step, status, started_at, elapsed, details=details)
            print("PASS [%s] %.2fs" % (step, elapsed), flush=True)

        run.doc["status"] = "PASS"
        run.save()
        if not run.dry_run:
            write_json_lf(workspace / "latest.json", {
                "run_id": run_id,
                "as_of": ctx["as_of"],
                "status": "PASS",
                "published": run.doc.get("published") or [],
                "targets": run.doc.get("targets") or {},
                "report_path": run.doc.get("report_path"),
                "finished_at": now_iso(),
            })
        print("DONE run_id=%s status=PASS dry_run=%s report=%s"
              % (run_id, run.dry_run, run.doc.get("report_path")), flush=True)
        return 0
    except StepError as exc:
        print("FAIL: %s" % exc, flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
