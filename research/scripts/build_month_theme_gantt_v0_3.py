#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_month_theme_gantt_v0_3.py —— 管线更新版：从 THREEC-LAB 重算结果直接生成 month_theme_gantt。

做什么：
  - 读取 THREEC-LAB/output/month_theme_gantt.json（只读），剔除春节轴字段，
    补 data_vintage / provenance，再按 contracts/row_confidence_contract_v0_1.json
    派生行级可信度块（口径与 v0_2 完全一致，阈值来自冻结参数文件）；
  - 去掉对当前样本 676/661/15/22 的硬编码，改为源 JSON 内部结构对账，
    供数据更新管线在任意 --as-of 重算后搬入；数值等价性由管线门禁验收。

用法（必须经 run_builder）：
  python -m research.governance.run_builder \
      --artifact month_theme_gantt --label v0_3 \
      --annotation research/annotations/month_theme_gantt/v0_3.json \
      -- python research/scripts/build_month_theme_gantt_v0_3.py \
         --source <lab>/output/month_theme_gantt.json --as-of YYYY-MM-DD \
         --label v0_3 --out research/artifacts/month_theme_gantt/v0_3.json
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import io
import json
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))

ARTIFACT_ID = "month_theme_gantt"
LABEL = "v0_3"
PARAMS_DEFAULT = os.path.join(ROOT, "research", "pipeline", "params_frozen_v0_1.json")
CONTRACT_REL = "contracts/row_confidence_contract_v0_1.json"

AS_OF = ""
VINTAGE_ID = ""
MIN_N = 3
MIN_YEARS = 2
EXCL_END_TRUNCATED = "END_TRUNCATED_WINDOW_INSUFFICIENT"
MISSING_NO_WAVES = "NO_WAVES_IN_THEME_MONTH"


def abs_path(rel: str) -> str:
    return os.path.join(ROOT, rel.replace("/", os.sep))


def read_json(rel: str):
    with io.open(abs_path(rel), encoding="utf-8") as fh:
        return json.load(fh)


def sha256_file(rel: str) -> str:
    h = hashlib.sha256()
    with open(abs_path(rel), "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def months_covered(w: dict) -> list[tuple[int, int]]:
    y, m = int(w["start"][:4]), int(w["start"][5:7])
    ey, em = int(w["end"][:4]), int(w["end"][5:7])
    out: list[tuple[int, int]] = []
    while y < ey or (y == ey and m <= em):
        out.append((y, m))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def verify_source(doc: dict) -> dict:
    """源产物内部结构对账（不硬编码当前样本数；计数随数据更新可变化）。"""
    counts = doc.get("counts") or {}
    waves = doc.get("waves") or {}
    summary = doc.get("summary") or {}
    eff = summary.get("effective") or {}
    themes = doc.get("themes") or []
    wave_list = list(waves.values())
    evaluable = sum(1 for w in wave_list if w.get("evaluable") is True)
    censored = [w for w in wave_list if w.get("evaluable") is not True]
    censored_years = sorted({str(w.get("start", ""))[:4] for w in censored})
    checks = {
        "counts.waves": counts.get("waves"),
        "len(waves)": len(waves),
        "counts.themes": counts.get("themes"),
        "len(themes)": len(themes),
        "summary.effective.evaluable": eff.get("evaluable"),
        "summary.effective.censored": eff.get("censored"),
        "computed.evaluable": evaluable,
        "computed.censored": len(censored),
        "summary.effective.effective": eff.get("effective"),
        "censored_years": censored_years,
    }
    fails = []
    if not wave_list:
        fails.append("waves 为空")
    if counts.get("waves") != len(waves):
        fails.append("counts.waves != len(waves)")
    if counts.get("themes") != len(themes):
        fails.append("counts.themes != len(themes)")
    if evaluable != eff.get("evaluable"):
        fails.append("可评估波段与 summary.effective.evaluable 不一致")
    if len(censored) != eff.get("censored"):
        fails.append("末端截断波段与 summary.effective.censored 不一致")
    if eff.get("effective") != counts.get("effective"):
        fails.append("有效走出与 counts.effective 不一致")
    if fails:
        raise SystemExit("FAIL: 源产物口径核实失败：%s（checks=%r）" % ("；".join(fails), checks))
    return checks


def strip_spring(doc: dict) -> dict:
    out = json.loads(json.dumps(doc, ensure_ascii=False))
    out.pop("anchors", None)
    cfg = out.get("config") or {}
    cfg.pop("spring_note", None)
    out["config"] = cfg
    counts = out.get("counts") or {}
    counts.pop("spring_covered", None)
    out["counts"] = counts
    summary = out.get("summary") or {}
    summary.pop("spring", None)
    stats = summary.get("theme_stats") or {}
    for _name, row in stats.items():
        if isinstance(row, dict):
            for k in [k for k in row if k.startswith("spring_")]:
                row.pop(k)
    out["summary"] = summary
    waves = out.get("waves") or {}
    for w in waves.values():
        if isinstance(w, dict):
            w.pop("spring", None)
    out["waves"] = waves
    return out


def add_vintage_provenance(doc: dict, source_sha: str) -> dict:
    out = json.loads(json.dumps(doc, ensure_ascii=False))
    out["data_vintage"] = {
        "vintage_id": VINTAGE_ID,
        "vintage_state": "EMBEDDED_DATA_VINTAGE",
        "reads_history_scan_db": "direct",
        "indirect_sources": [],
        "ui_status": "V2 数据（%s）· 需 history_scan.db，CI 不复算" % VINTAGE_ID,
        "decision_basis": (
            "由 THREEC-LAB s7/s8 从 history_scan.db 生成；"
            "主项目 CI 无该库，故按版本化研究产物搬入并以 sha256 固定。"
        ),
        "reproducibility": "STRUCTURE_ONLY",
    }
    out["provenance"] = {
        "source_system": "THREEC-LAB",
        "source_file": "THREEC-LAB/output/month_theme_gantt.json",
        "source_sha256": source_sha,
        "source_generated_at": doc.get("generated_at"),
        "generator": "research/scripts/lab_archive/s8_month_theme_gantt.py",
        "upstream": "research/scripts/lab_archive/s7_month_theme.py",
        "builder": "research/scripts/build_month_theme_gantt_v0_3.py",
        "requires": "history_scan.db（1.7 GB，gitignored）",
        "ci_recompute": False,
        "ci_note": "需 history_scan.db，CI 不复算；本产物按版本化研究产物搬入并以 sha256 固定。",
        "excluded_views": ["spring_festival_axis"],
        "transform_note": "仅剔除春节轴字段（spring / anchors / summary.spring / theme_stats.spring_* / config.spring_note / counts.spring_covered）；其余数值未改。",
    }
    return out


def base_fields(source_sha: str) -> dict:
    return {
        "artifact_id": ARTIFACT_ID,
        "label": LABEL,
        "sha256": source_sha,
        "layer": "HISTORICAL_DESCRIPTION",
        "vintage_id": VINTAGE_ID,
        "vintage_state": "EMBEDDED_DATA_VINTAGE",
        "reproducibility": "REPRODUCIBLE_NOW",
        "uncertainty": None,
    }


def theme_month_row(theme: str, month: int, entries: list[tuple[dict, int]],
                    theme_waves_total: int, source_sha: str) -> dict:
    n = len(entries)
    years = sorted({str(y) for _, y in entries})
    year_count = len(years)
    exclusions = sorted(
        ({"id": w["id"], "reason": EXCL_END_TRUNCATED}
         for w, _y in entries if w.get("evaluable") is not True),
        key=lambda x: x["id"],
    )
    comparable_n = n - len(exclusions)
    coverage_wave_months = round(
        sum(1.0 / max(len(months_covered(w)), 1) for w, _y in entries), 6)

    if n == 0:
        status = "UNKNOWN"
        missing_reason = MISSING_NO_WAVES
        verification = "INSUFFICIENT"
        basis = ["N_ZERO", "NO_OBSERVATIONS"]
        payload_gaps = [{
            "field": "observations",
            "reason": MISSING_NO_WAVES,
            "where": "waves[theme=%s,month=%d]" % (theme, month),
        }]
    elif n < MIN_N or year_count < MIN_YEARS or comparable_n < n:
        status = "PARTIAL"
        missing_reason = None
        basis = []
        payload_gaps = []
        if n < MIN_N:
            basis.append("THIN_N_LE_2")
        if year_count < MIN_YEARS:
            basis.append("SINGLE_YEAR_ONLY")
        if comparable_n < n:
            basis.append("EXCLUSIONS_PRESENT")
        if n < MIN_N or year_count < MIN_YEARS:
            verification = "INSUFFICIENT"
            payload_gaps.append({
                "field": "sample_size",
                "reason": "THIN_SAMPLE",
                "where": "n=%d, year_count=%d; thresholds n>=%d & year_count>=%d"
                         % (n, year_count, MIN_N, MIN_YEARS),
            })
        else:
            verification = "PROVISIONAL"
        if comparable_n < n:
            payload_gaps.append({
                "field": "comparable_n",
                "reason": "EXCLUDED_END_TRUNCATED_WAVES",
                "where": "excluded=%d" % len(exclusions),
            })
    else:
        status = "COMPLETE"
        missing_reason = None
        verification = "PROVISIONAL"
        basis = ["N_GE_3", "YEARS_GE_2", "COMPARABLE_EQ_N"]
        payload_gaps = []

    denominator_definition = (
        "主题「%s」A 参考口径全部波段中覆盖公历 %d 月的波段集合"
        "（按 start..end 覆盖月份计入，同一波段在该月只计 1 次）；"
        "n = 覆盖波段数，comparable_n = 其中 evaluable=true 的波段数"
        "（排除末端截断：高潮后 40 交易日窗口不在数据内）；"
        "year_count（覆盖年份数）与 coverage_wave_months（波段-月）不是分母。"
        % (theme, month)
    )
    row = dict(base_fields(source_sha))
    row.update({
        "row_key": {"kind": "theme_month", "theme": theme, "month": month},
        "verification": verification,
        "n": n,
        "comparable_n": comparable_n,
        "denominator_definition": denominator_definition,
        "denominator_status": "DERIVED_FROM_PAYLOAD_FIELDS",
        "exclusions": exclusions,
        "non_denominator_counts": [
            {
                "field": "year_count",
                "value": year_count,
                "role": "NOT_DENOMINATOR",
                "note": "覆盖该公历月的不同年份数（覆盖广度计数，不是分母）",
            },
            {
                "field": "coverage_wave_months",
                "value": coverage_wave_months,
                "role": "NOT_DENOMINATOR",
                "note": "覆盖分摊「波段-月」= Σ(1/覆盖月数)，不是分母",
            },
            {
                "field": "theme_waves_total",
                "value": theme_waves_total,
                "role": "NOT_DENOMINATOR",
                "note": "该主题 A 参考口径全样本波段数（产物级计数，不是本行分母）",
            },
        ],
        "confidence_status": status,
        "missing_reason": missing_reason,
        "unknown_fields": [],
        "payload_gaps": payload_gaps,
        "conclusion": {
            "kind": "theme_month",
            "theme": theme,
            "month": month,
            "wave_count": n,
            "comparable_wave_count": comparable_n,
            "excluded_wave_count": len(exclusions),
            "year_count": year_count,
            "years": years,
            "coverage_wave_months": coverage_wave_months,
            "basis_codes": basis,
            "thresholds": {"min_n": MIN_N, "min_years": MIN_YEARS},
        },
        "source_ref": "waves[theme=%s,month=%d]" % (theme, month),
    })
    return row


def wave_row(w: dict, source_sha: str, stats: dict) -> dict:
    evaluable = w.get("evaluable") is True
    exclusions = [] if evaluable else [{"id": w["id"], "reason": EXCL_END_TRUNCATED}]
    comparable_n = 1 if evaluable else 0
    if evaluable:
        status = "COMPLETE"
        verification = "PROVISIONAL"
        basis = ["SINGLE_OBJECT", "EVALUABLE"]
        payload_gaps = []
    else:
        status = "PARTIAL"
        verification = "INSUFFICIENT"
        basis = ["SINGLE_OBJECT", "END_TRUNCATED_EXCLUDED"]
        payload_gaps = [{
            "field": "evaluable",
            "reason": EXCL_END_TRUNCATED,
            "where": "waves[%s].evaluable=false" % w["id"],
        }]
    attr = w.get("attr") or {}
    row = dict(base_fields(source_sha))
    row.update({
        "row_key": {"kind": "wave", "wave_id": w["id"]},
        "verification": verification,
        "n": 1,
        "comparable_n": comparable_n,
        "denominator_definition": (
            "单波明细行（n=1，描述该历史波段本身）；有效走出（C1∧C2∧C3）判定的可评估波段集合为 "
            "A 参考口径 %d / %d（高潮后 40 交易日在数据内；末端截断 %d 波%s，不计入分母）；"
            "本行 comparable_n = 1（evaluable=true）或 0（末端截断）。"
            % (stats["evaluable"], stats["waves"], stats["censored"],
               ("均 " + "/".join(stats["censored_years"]) + " 年") if stats["censored_years"] else "")
        ),
        "denominator_status": "DERIVED_FROM_PAYLOAD_FIELDS",
        "exclusions": exclusions,
        "non_denominator_counts": [
            {
                "field": "event_count",
                "value": attr.get("event_count"),
                "role": "NOT_DENOMINATOR",
                "note": "PIT 成员涨停事件条数（证据计数，不是分母）",
            },
            {
                "field": "member_count",
                "value": attr.get("member_count"),
                "role": "NOT_DENOMINATOR",
                "note": "成员股数（证据计数，不是分母）",
            },
            {
                "field": "climax_n",
                "value": w.get("climax_n"),
                "role": "NOT_DENOMINATOR",
                "note": "高潮日涨停家数（描述量，不是分母）",
            },
        ],
        "confidence_status": status,
        "missing_reason": None,
        "unknown_fields": [],
        "payload_gaps": payload_gaps,
        "conclusion": {
            "kind": "wave",
            "wave_id": w["id"],
            "theme": w.get("theme"),
            "board": w.get("board"),
            "evaluable": evaluable,
            "eff": bool(w.get("eff")),
            "excluded_count": len(exclusions),
            "basis_codes": basis,
        },
        "source_ref": "waves[%s]" % w["id"],
    })
    return row


def build_rows(doc: dict, source_sha: str):
    waves = doc.get("waves") or {}
    themes = doc.get("themes") or []
    wave_list = list(waves.values())
    stats = {
        "waves": len(wave_list),
        "evaluable": sum(1 for w in wave_list if w.get("evaluable") is True),
        "censored": sum(1 for w in wave_list if w.get("evaluable") is not True),
        "censored_years": sorted({str(w.get("start", ""))[:4] for w in wave_list
                                  if w.get("evaluable") is not True}),
    }
    cells: dict[tuple[str, int], list[tuple[dict, int]]] = collections.defaultdict(list)
    for w in waves.values():
        for y, m in months_covered(w):
            cells[(w["theme"], m)].append((w, y))
    theme_rows = []
    for t in themes:
        name = t["name"]
        total = t.get("waves_total")
        for month in range(1, 13):
            entries = sorted(cells.get((name, month), []),
                             key=lambda e: (e[0]["id"], e[1]))
            theme_rows.append(theme_month_row(name, month, entries, total, source_sha))
    wave_rows = [wave_row(waves[wid], source_sha, stats) for wid in sorted(waves)]
    return theme_rows, wave_rows


def build_coverage(theme_rows: list[dict], wave_rows: list[dict],
                   source_checks: dict) -> dict:
    def count_status(rows):
        c = collections.Counter(r["confidence_status"] for r in rows)
        return {k: c.get(k, 0) for k in ("COMPLETE", "PARTIAL", "UNKNOWN")}

    all_rows = theme_rows + wave_rows
    theme_thin = [r for r in theme_rows if "THIN_N_LE_2" in r["conclusion"]["basis_codes"]
                  or "SINGLE_YEAR_ONLY" in r["conclusion"]["basis_codes"]]
    theme_zero = [r for r in theme_rows if r["confidence_status"] == "UNKNOWN"]
    theme_excl = [r for r in theme_rows if r["exclusions"]]
    wave_excl = [r for r in wave_rows if r["exclusions"]]
    return {
        "rows_total": len(all_rows),
        "by_kind": {"theme_month": len(theme_rows), "wave": len(wave_rows)},
        "by_confidence_status": count_status(all_rows),
        "by_kind_confidence_status": {
            "theme_month": count_status(theme_rows),
            "wave": count_status(wave_rows),
        },
        "theme_month": {
            "cells_total": len(theme_rows),
            "zero_observation_cells": len(theme_zero),
            "thin_sample_cells": len(theme_thin),
            "thin_n_le_2": sum(1 for r in theme_rows
                               if "THIN_N_LE_2" in r["conclusion"]["basis_codes"]),
            "thin_single_year_only": sum(1 for r in theme_rows
                                         if "SINGLE_YEAR_ONLY" in r["conclusion"]["basis_codes"]),
            "cells_with_exclusions": len(theme_excl),
            "exclusion_entries": sum(len(r["exclusions"]) for r in theme_rows),
        },
        "wave": {
            "waves_total": len(wave_rows),
            "evaluable": sum(1 for r in wave_rows if r["conclusion"]["evaluable"]),
            "excluded_end_truncated": len(wave_excl),
        },
        "exclusion_reason_counts": {
            EXCL_END_TRUNCATED: (sum(len(r["exclusions"]) for r in theme_rows)
                                 + sum(len(r["exclusions"]) for r in wave_rows)),
        },
        "source_checks": source_checks,
    }


def build_payload(doc: dict, contract: dict, contract_sha: str, source_sha: str) -> dict:
    if "row_confidence" in doc:
        raise SystemExit("FAIL: 源 payload 不应已含 row_confidence")
    source_checks = verify_source(doc)
    theme_rows, wave_rows = build_rows(doc, source_sha)
    rows = theme_rows + wave_rows
    n_waves = len(doc.get("waves") or {})
    n_censored = sum(1 for w in (doc.get("waves") or {}).values()
                     if w.get("evaluable") is not True)
    censored_years = sorted({str(w.get("start", ""))[:4]
                             for w in (doc.get("waves") or {}).values()
                             if w.get("evaluable") is not True})
    censored_year_text = "，均 " + "/".join(censored_years) + " 年" if censored_years else ""
    block = {
        "schema_version": "threec-row-confidence-embedded-v0_1",
        "contract": {
            "path": CONTRACT_REL,
            "version": contract.get("contract_version"),
            "sha256": contract_sha,
            "row_kinds": ["month_theme_gantt_theme_month", "month_theme_gantt_wave"],
        },
        "source_artifact": {
            "artifact_id": ARTIFACT_ID,
            "label": "THREEC-LAB:month_theme_gantt.json",
            "sha256": source_sha,
            "note": "由 THREEC-LAB 重算结果剔除春节轴后派生；源文件只读。",
        },
        "sha_note": (
            "每行 sha256 指向派生所依据的 THREEC-LAB 源产物 sha256；"
            "本版本自身 sha256 由事件账本与访问层给出，无法内嵌自引用。"
        ),
        "rules": {
            "theme_month": {
                "row_key": "{kind:'theme_month', theme, month}",
                "n_rule": "覆盖该公历月的波段数（A 参考口径 %d 波；按 start..end 覆盖月份计入，同一波段在该月只计 1 次）" % n_waves,
                "comparable_n_rule": "覆盖波段中 evaluable=true 的波段数（排除末端截断 %d 波%s）" % (n_censored, censored_year_text),
                "thresholds": {"min_n": MIN_N, "min_years": MIN_YEARS},
                "confidence_status": {
                    "UNKNOWN": "n == 0 → missing_reason=%s" % MISSING_NO_WAVES,
                    "PARTIAL": "n > 0 且（n <= 2 或 year_count <= 1 或 comparable_n < n）",
                    "COMPLETE": "n >= 3 且 year_count >= 2 且 comparable_n == n",
                },
                "basis_codes": {
                    "N_ZERO": "n == 0（无覆盖波段）",
                    "THIN_N_LE_2": "n <= 2（样本太薄）",
                    "SINGLE_YEAR_ONLY": "year_count <= 1（只出现过 1 个年份）",
                    "EXCLUSIONS_PRESENT": "comparable_n < n（含末端截断波段被排除）",
                    "N_GE_3": "n >= 3",
                    "YEARS_GE_2": "year_count >= 2",
                    "COMPARABLE_EQ_N": "comparable_n == n（无排除）",
                },
                "not_denominator": "year_count 与 coverage_wave_months 不是分母",
            },
            "wave": {
                "row_key": "{kind:'wave', wave_id}",
                "n_rule": "1（单波明细行，描述该历史波段本身）",
                "comparable_n_rule": "1 若 evaluable=true；0 若 evaluable=false（末端截断）",
                "confidence_status": {
                    "UNKNOWN": "波段关键字段缺失（本产物未出现）",
                    "PARTIAL": "evaluable=false（comparable_n=0，末端截断窗口不足）",
                    "COMPLETE": "evaluable=true（n=1, comparable_n=1, exclusions=[]）",
                },
                "basis_codes": {
                    "SINGLE_OBJECT": "单波明细行",
                    "EVALUABLE": "高潮后 40 交易日在数据内",
                    "END_TRUNCATED_EXCLUDED": "末端截断，不计入有效走出分母",
                },
                "not_denominator": "event_count / member_count / climax_n 不是分母",
            },
            "uncertainty_note": "本产物只输出计数与可信度状态，不计算概率/胜率/评分/预测；uncertainty=null 不表示点估计精度。",
        },
        "coverage": build_coverage(theme_rows, wave_rows, source_checks),
        "rows": rows,
    }
    out = json.loads(json.dumps(doc, ensure_ascii=False))
    out["row_confidence"] = block
    return out


def main(argv=None) -> int:
    global LABEL, AS_OF, VINTAGE_ID, MIN_N, MIN_YEARS
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True,
                    help="staged 输出路径（run_builder 会把产物目录写入重定向到 staging）")
    ap.add_argument("--source", required=True)
    ap.add_argument("--label", default="v0_3")
    ap.add_argument("--as-of", default=None)
    ap.add_argument("--params", default=PARAMS_DEFAULT)
    args = ap.parse_args(argv)

    LABEL = args.label
    AS_OF = args.as_of or os.environ.get("THREEC_AS_OF") or ""
    if not AS_OF:
        raise SystemExit("FAIL: 必须指定 --as-of 或环境变量 THREEC_AS_OF")
    VINTAGE_ID = "HS-" + AS_OF
    if os.path.isfile(args.params):
        rp = (read_json(os.path.abspath(args.params)).get("row_confidence") or {}).get("month_theme_gantt") or {}
        MIN_N = int(rp.get("MIN_N", 3))
        MIN_YEARS = int(rp.get("MIN_YEARS", 2))

    source_abs = os.path.abspath(args.source)
    if not os.path.isfile(source_abs):
        raise SystemExit("FAIL: 源文件不存在：%s" % source_abs)
    with open(source_abs, "rb") as fh:
        raw = fh.read()
    source_sha = hashlib.sha256(raw).hexdigest()
    doc = json.loads(raw.decode("utf-8"))
    cleaned = strip_spring(doc)
    blob = json.dumps(cleaned, ensure_ascii=False)
    for bad in ("spring", "春节", "anchors"):
        if bad in blob:
            raise SystemExit("FAIL: 清理后仍含春节轴痕迹：%s" % bad)
    cleaned = add_vintage_provenance(cleaned, source_sha)
    verify_source(cleaned)
    contract = read_json(CONTRACT_REL)
    for kind in ("month_theme_gantt_theme_month", "month_theme_gantt_wave"):
        if kind not in (contract.get("row_kinds") or {}):
            raise SystemExit("FAIL: 契约缺行种 %s" % kind)
    if MISSING_NO_WAVES not in (contract.get("missing_reason_codes") or {}):
        raise SystemExit("FAIL: 契约缺 missing_reason_code %s" % MISSING_NO_WAVES)
    contract_sha = sha256_file(CONTRACT_REL)

    payload = build_payload(cleaned, contract, contract_sha, source_sha)
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")) + "\n"
    out_abs = args.out if os.path.isabs(args.out) else abs_path(args.out)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    with open(out_abs, "wb") as fh:
        fh.write(text.encode("utf-8"))
    cov = payload["row_confidence"]["coverage"]
    print("PASS build_month_theme_gantt_v0_3: rows=%d %s bytes=%d"
          % (cov["rows_total"], cov["by_confidence_status"], len(text.encode("utf-8"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
