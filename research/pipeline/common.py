"""数据更新管线公共工具：集中读取配置与冻结参数。"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_REL = "research/pipeline/config_v0_1.json"
PARAMS_REL = "research/pipeline/params_frozen_v0_1.json"


def load_json(path: Path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_config(root: Path | None = None) -> dict:
    root = Path(root or ROOT)
    return load_json(root / CONFIG_REL)


def load_params(root: Path | None = None, rel: str | None = None) -> dict:
    root = Path(root or ROOT)
    return load_json(root / (rel or PARAMS_REL))


def resolve(root: Path, rel: str) -> Path:
    p = Path(rel)
    return p if p.is_absolute() else (Path(root) / p)


def rel_posix(root: Path, path: Path) -> str:
    return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()


def env_for_lab(root: Path, cfg: dict, params_path: Path, as_of: str,
                data_dir: Path, out_dir: Path) -> dict:
    db = resolve(root, cfg["paths"]["history_scan_db"])
    lab_root = resolve(root, cfg["paths"]["lab_root"])
    env = os.environ.copy()
    env.update({
        "THREEC_HISTORY_DB": str(db),
        "THREEC_LAB_ROOT": str(lab_root),
        "THREEC_LAB_DATA_DIR": str(data_dir),
        "THREEC_LAB_OUT_DIR": str(out_dir),
        "THREEC_PIPELINE_PARAMS": str(params_path),
        "THREEC_AS_OF": as_of,
        "PYTHONIOENCODING": "utf-8",
        "PYTHONHASHSEED": "0",
    })
    return env
