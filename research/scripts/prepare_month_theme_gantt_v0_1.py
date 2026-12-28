# -*- coding: utf-8 -*-
"""prepare_month_theme_gantt_v0_1.py —— 把 THREEC-LAB 的 month_theme_gantt.json 转成主项目版本化产物 payload。

迁入规则（2026-12-28 用户要求）：
- 保留 A 参考口径全部数值：676 波 / 336 段主题波段 / 218 行业板块 / 22 主题；
- **不带春节轴**：删除 spring 字段、anchors、summary.spring、theme_stats 的 spring_* 字段、
  config.spring_note、counts.spring_covered，其余数值逐项不变；
- 补充 data_vintage（HS-2026-12-11，已用本地 history_scan.db 核对 MATCH）与 provenance；
- 产物由 publish.py 写入账本并以 sha256 固定；上游脚本需 history_scan.db（1.7 GB，gitignored），
  主项目 CI 不复算，只校验产物字节与治理门禁。

用法：
  python research/scripts/prepare_month_theme_gantt_v0_1.py \
      --source D:/AAIWORK/Freedom/THREEC-LAB/output/month_theme_gantt.json \
      --out <payload.json>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def strip_spring(doc: dict) -> dict:
    out = json.loads(json.dumps(doc, ensure_ascii=False))

    # 1) 顶部春节轴锚点
    out.pop("anchors", None)

    # 2) config.spring_note
    cfg = out.get("config") or {}
    cfg.pop("spring_note", None)
    out["config"] = cfg

    # 3) counts.spring_covered
    counts = out.get("counts") or {}
    counts.pop("spring_covered", None)
    out["counts"] = counts

    # 4) summary.spring 与 theme_stats 的 spring_* 字段
    summary = out.get("summary") or {}
    summary.pop("spring", None)
    stats = summary.get("theme_stats") or {}
    for name, row in stats.items():
        if isinstance(row, dict):
            for k in [k for k in row if k.startswith("spring_")]:
                row.pop(k)
    out["summary"] = summary

    # 5) 每波 spring 窗口
    waves = out.get("waves") or {}
    for w in waves.values():
        if isinstance(w, dict):
            w.pop("spring", None)
    out["waves"] = waves
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    source = os.path.abspath(args.source)
    raw = open(source, "rb").read()
    doc = json.loads(raw.decode("utf-8"))
    source_sha = hashlib.sha256(raw).hexdigest()

    # 迁移前硬校验（不编造 / 不静默丢数）
    counts = doc.get("counts") or {}
    expect = {
        "waves": 676,
        "episodes": 336,
        "boards": 218,
        "themes": 22,
        "effective": 22,
        "dur_ge5": 384,
        "dur_gt15": 80,
    }
    for k, v in expect.items():
        if counts.get(k) != v:
            raise SystemExit("FAIL: source counts.%s=%r，期望 %r" % (k, counts.get(k), v))
    if len(doc.get("waves") or {}) != 676:
        raise SystemExit("FAIL: waves 数不是 676")
    if len(doc.get("themes") or []) != 22:
        raise SystemExit("FAIL: themes 数不是 22")

    cleaned = strip_spring(doc)

    # 确认春节字段已彻底移除
    blob = json.dumps(cleaned, ensure_ascii=False)
    for bad in ("spring", "春节", "anchors"):
        if bad in blob:
            raise SystemExit("FAIL: 清理后仍含春节轴痕迹：%s" % bad)

    cleaned["data_vintage"] = {
        "vintage_id": "HS-2026-12-11",
        "vintage_state": "EMBEDDED_DATA_VINTAGE",
        "reads_history_scan_db": "direct",
        "indirect_sources": [],
        "ui_status": "V2 数据（HS-2026-12-11）· 需 history_scan.db，CI 不复算",
        "decision_basis": (
            "由 THREEC-LAB s7/s8 从 history_scan.db 生成；本地库指纹已核对为 HS-2026-12-11（MATCH）。"
            "主项目 CI 无该库，故按版本化研究产物搬入并以 sha256 固定。"
        ),
        "reproducibility": "STRUCTURE_ONLY",
    }
    cleaned["provenance"] = {
        "source_system": "THREEC-LAB",
        "source_file": "THREEC-LAB/output/month_theme_gantt.json",
        "source_sha256": source_sha,
        "source_generated_at": doc.get("generated_at"),
        "generator": "research/scripts/lab_archive/s8_month_theme_gantt.py",
        "upstream": "research/scripts/lab_archive/s7_month_theme.py",
        "requires": "history_scan.db（1.7 GB，gitignored）",
        "ci_recompute": False,
        "ci_note": "需 history_scan.db，CI 不复算；本产物按版本化研究产物搬入并以 sha256 固定。",
        "excluded_views": ["spring_festival_axis"],
        "transform_note": "仅剔除春节轴字段（spring / anchors / summary.spring / theme_stats.spring_* / config.spring_note / counts.spring_covered）；其余数值未改。",
    }

    text = json.dumps(cleaned, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "wb") as fh:
        fh.write(text.encode("utf-8"))
    print("PASS: wrote %s bytes=%d sha256=%s" % (args.out, len(text.encode("utf-8")),
                                                 hashlib.sha256(text.encode("utf-8")).hexdigest()))
    print("source_sha256=%s" % source_sha)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
