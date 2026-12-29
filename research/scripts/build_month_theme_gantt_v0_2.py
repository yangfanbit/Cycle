#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_month_theme_gantt_v0_2.py —— month_theme_gantt v0_2：补行级可信度声明。

做什么：
  - 以 `month_theme_gantt@v0_1` 的已发布字节为唯一数据源（只读、不改 v0_1 字节）；
  - 按 `contracts/row_confidence_contract_v0_1.json` 的
    `month_theme_gantt_theme_month` / `month_theme_gantt_wave` 行种，为
    22 主题 × 12 公历月（264 行）与 676 条波段明细（676 行）声明：
    分母定义、n、comparable_n、exclusions（逐条）与 COMPLETE / PARTIAL / UNKNOWN；
  - 每个状态都在行内留下可复核依据（conclusion.basis_codes + 计数 + 阈值），
    并在 `row_confidence.rules` 写明判定规则与阈值；
  - 薄样本（n <= 2 或只覆盖 1 年）判 PARTIAL；n=0 判 UNKNOWN（missing_reason）；
    含末端截断波（evaluable=false）的行判 PARTIAL 并逐条列出被排除波段。

硬约束：
  - 先核实源产物数字：676 波 / 可评估 661 / 末端截断 15（均 2026 年）；
  - 不编造、不生成概率 / 胜率 / 评分 / 排名 / 买卖措辞；
  - 新产物经 `python -m research.governance.run_builder`（traced_run + publish）发布，
    脚本不得直接写产物目录（由 traced_run 重定向到 staging）。

用法（必须经 run_builder）：
  python -m research.governance.run_builder \
      --artifact month_theme_gantt --label v0_2 \
      --annotation research/annotations/month_theme_gantt/v0_2.json --alias current \
      -- python research/scripts/build_month_theme_gantt_v0_2.py \
         --out research/artifacts/month_theme_gantt/v0_2.json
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
LABEL = "v0_2"
SOURCE_REL = "research/artifacts/month_theme_gantt/77f2e1a3ea530fda99a31e01e4ed660f40ecf903282e7d0c0370787eae4a3dbd.json"
SOURCE_SHA = "77f2e1a3ea530fda99a31e01e4ed660f40ecf903282e7d0c0370787eae4a3dbd"
CONTRACT_REL = "contracts/row_confidence_contract_v0_1.json"

EXPECTED_WAVES = 676
EXPECTED_EVALUABLE = 661
EXPECTED_CENSORED = 15
EXPECTED_THEMES = 22
EXPECTED_EFFECTIVE = 22
CENSORED_YEAR = "2026"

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
    """回归前核实源产物数字（不照抄描述）：676 波 / 661 可评估 / 15 末端截断（均 2026）。"""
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
    if counts.get("waves") != EXPECTED_WAVES or len(waves) != EXPECTED_WAVES:
        fails.append("waves 不是 %d" % EXPECTED_WAVES)
    if counts.get("themes") != EXPECTED_THEMES or len(themes) != EXPECTED_THEMES:
        fails.append("themes 不是 %d" % EXPECTED_THEMES)
    if evaluable != EXPECTED_EVALUABLE or eff.get("evaluable") != EXPECTED_EVALUABLE:
        fails.append("可评估波段不是 %d" % EXPECTED_EVALUABLE)
    if len(censored) != EXPECTED_CENSORED or eff.get("censored") != EXPECTED_CENSORED:
        fails.append("末端截断波段不是 %d" % EXPECTED_CENSORED)
    if censored_years != [CENSORED_YEAR]:
        fails.append("末端截断波段年份不是仅 %s：%s" % (CENSORED_YEAR, censored_years))
    if eff.get("effective") != EXPECTED_EFFECTIVE:
        fails.append("有效走出不是 %d" % EXPECTED_EFFECTIVE)
    if fails:
        raise SystemExit("FAIL: 源产物口径核实失败：%s（checks=%r）" % ("；".join(fails), checks))
    return checks


def base_fields(source_sha: str) -> dict:
    return {
        "artifact_id": ARTIFACT_ID,
        "label": LABEL,
        # v0_2 自身 sha 由账本/访问层给出，无法内嵌自引用；行级 sha256 指向派生所依据的 v0_1 源产物。
        "sha256": source_sha,
        "layer": "HISTORICAL_DESCRIPTION",
        "vintage_id": "HS-2026-12-11",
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
    elif n <= 2 or year_count <= 1 or comparable_n < n:
        status = "PARTIAL"
        missing_reason = None
        basis = []
        payload_gaps = []
        if n <= 2:
            basis.append("THIN_N_LE_2")
        if year_count <= 1:
            basis.append("SINGLE_YEAR_ONLY")
        if comparable_n < n:
            basis.append("EXCLUSIONS_PRESENT")
        if n <= 2 or year_count <= 1:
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


def wave_row(w: dict, source_sha: str) -> dict:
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
            "A 参考口径 661 / 676（高潮后 40 交易日在数据内；末端截断 15 波均 2026 年，不计入分母）；"
            "本行 comparable_n = 1（evaluable=true）或 0（末端截断）。"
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
    wave_rows = [wave_row(waves[wid], source_sha) for wid in sorted(waves)]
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
        raise SystemExit("FAIL: 源 v0_1 payload 不应已含 row_confidence")
    theme_rows, wave_rows = build_rows(doc, source_sha)
    rows = theme_rows + wave_rows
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
            "label": "v0_1",
            "sha256": source_sha,
            "note": "v0_2 = v0_1 payload + 本行级可信度块；v0_1 逐字节保留、未被改写。",
        },
        "sha_note": (
            "每行 sha256 指向派生所依据的 v0_1 源产物 sha256；"
            "v0_2 自身 sha256 由事件账本与访问层给出，无法内嵌自引用。"
        ),
        "rules": {
            "theme_month": {
                "row_key": "{kind:'theme_month', theme, month}",
                "n_rule": "覆盖该公历月的波段数（A 参考口径 676 波；按 start..end 覆盖月份计入，同一波段在该月只计 1 次）",
                "comparable_n_rule": "覆盖波段中 evaluable=true 的波段数（排除末端截断 15 波，均 2026 年）",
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
        "coverage": build_coverage(theme_rows, wave_rows, verify_source(doc)),
        "rows": rows,
    }
    out = json.loads(json.dumps(doc, ensure_ascii=False))
    out["row_confidence"] = block
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True,
                    help="staged 输出路径（run_builder 会把产物目录写入重定向到 staging）")
    ap.add_argument("--source", default=SOURCE_REL)
    args = ap.parse_args(argv)

    source_rel = args.source.replace("\\", "/")
    source_sha = sha256_file(source_rel)
    if source_sha != SOURCE_SHA:
        raise SystemExit("FAIL: 源 v0_1 产物 sha256 不一致：%s（期望 %s）"
                         % (source_sha, SOURCE_SHA))
    doc = read_json(source_rel)
    verify_source(doc)
    contract = read_json(CONTRACT_REL)
    for kind in ("month_theme_gantt_theme_month", "month_theme_gantt_wave"):
        if kind not in (contract.get("row_kinds") or {}):
            raise SystemExit("FAIL: 契约缺行种 %s" % kind)
    if MISSING_NO_WAVES not in (contract.get("missing_reason_codes") or {}):
        raise SystemExit("FAIL: 契约缺 missing_reason_code %s" % MISSING_NO_WAVES)
    contract_sha = sha256_file(CONTRACT_REL)

    payload = build_payload(doc, contract, contract_sha, source_sha)
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")) + "\n"
    out_abs = args.out if os.path.isabs(args.out) else abs_path(args.out)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    with open(out_abs, "wb") as fh:
        fh.write(text.encode("utf-8"))
    cov = payload["row_confidence"]["coverage"]
    print("PASS build_month_theme_gantt_v0_2: rows=%d %s bytes=%d"
          % (cov["rows_total"], cov["by_confidence_status"], len(text.encode("utf-8"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
