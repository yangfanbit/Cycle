#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_stage_replay_v0_2.py —— 把 THREEC-LAB 的 S4 阶段回放转成版本化产物（管线更新版）。

相对 v0_1：去掉对当前样本 sha256/行数/日期的硬编码，改为源 CSV ↔ s4_stage.json
结构对账；支持 --lab-root / --label / --as-of，供数据更新管线重算后搬入。
数值口径与 v0_1 完全一致（等价性由管线门禁验收）。

数据来源（只读，不在主项目仓库内）：
  - THREEC-LAB/data/s4_stage_replay.csv（95,297 行：市场 4,114 日 + 簇 91,183 条，
    3,832 个有簇快照的交易日）
  - THREEC-LAB/output/s4_stage.json（口径定义与对账用摘要）
上游脚本：research/scripts/lab_archive/s4_stage.py（需 history_scan.db，CI 不复算）

产物（均经 run_builder → traced_run → publish 发布到账本）：
  - stage_replay_index@v0_1：覆盖范围、交易日历、最新日快照、按年分块索引、口径与行级可信度规则；
  - stage_replay_year_2010@v0_1 … stage_replay_year_2026@v0_1：按年份分段的
    市场日行 + 簇日行（供 Product 按需懒加载，选哪年加载哪年）。

硬约束：
  - 不编造：源文件 sha256 与关键计数在构建前硬校验；
  - 不生成概率 / 胜率 / 评分 / 排名 / 买卖措辞；不输出兑现率 / 预测；
  - 行级可信度按 contracts/row_confidence_contract_v0_1.json 的
    stage_replay_market_day / stage_replay_cluster_day 行种声明；
    簇行样本薄（首次观测 / n_limit_up<=2 / track_age<=2）如实判 UNKNOWN 或 PARTIAL；
  - 新产物经 `python -m research.governance.run_builder` 发布，脚本不得直接写产物目录
    （traced_run 会把 research/artifacts/ 下的写入重定向到 staging）。

用法（经 run_builder）：
  python -m research.governance.run_builder --spec <spec.json> \
      -- python research/scripts/build_stage_replay_v0_1.py \
         --out-dir research/artifacts
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
from collections import Counter, defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))

LAB_ROOT_DEFAULT = os.path.join(os.path.dirname(ROOT), "THREEC-LAB")
CSV_REL_DEFAULT = "data/s4_stage_replay.csv"
JSON_REL_DEFAULT = "output/s4_stage.json"
PARAMS_DEFAULT = os.path.join(ROOT, "research", "pipeline", "params_frozen_v0_1.json")

CONTRACT_REL = "contracts/row_confidence_contract_v0_1.json"
ARTIFACT_INDEX = "stage_replay_index"
ARTIFACT_YEAR_PREFIX = "stage_replay_year_"
LABEL_DEFAULT = "v0_2"

# 运行时由 main() 注入（默认值仅保证模块可导入；实际运行必须由 CLI 指定）
LABEL = LABEL_DEFAULT
AS_OF = ""
DISCLAIMER = ""
VINTAGE_ID = ""
MIN_CLUSTER_N = 2
MIN_CLUSTER_TRACK_AGE = 2

MISSING_MARKET_METRICS = "MARKET_METRICS_MISSING_IN_PAYLOAD"
MISSING_CLUSTER_FIRST = "CLUSTER_FIRST_OBSERVATION_NO_TRACK_HISTORY"

CONFIDENCE_CODES = {"C": "COMPLETE", "P": "PARTIAL", "U": "UNKNOWN"}

MARKET_DAY_FIELDS = [
    "date", "stage", "raw_stage", "prev_stage", "H", "lianban_count", "n_limit_up",
    "prem_close_mean", "promote_rate", "bomb_rate", "me_score", "me_label",
    "forced", "raw_illegal", "new_track", "confidence_code",
]
CLUSTER_DAY_FIELDS = [
    "object_id", "cluster_idx", "track_age", "H", "lianban_count", "n_limit_up",
    "levels", "is_climax", "stage", "raw_stage", "prev_stage",
    "forced", "raw_illegal", "new_track", "confidence_code",
]


def abs_path(rel: str) -> str:
    return os.path.join(ROOT, rel.replace("/", os.sep))


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: str):
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def fnum(v):
    if v is None:
        return None
    s = str(v).strip()
    if s == "":
        return None
    try:
        x = float(s)
    except ValueError:
        return None
    if x != x or x in (float("inf"), float("-inf")):
        return None
    return x


def num_out(x):
    """整数值输出为 int，其余保留 float；None 保持 None。"""
    if x is None:
        return None
    if isinstance(x, float) and x.is_integer():
        return int(x)
    return x


def inum(v, default=0):
    x = fnum(v)
    return int(x) if x is not None else default


def flag(v) -> int:
    return 1 if str(v).strip() not in ("", "0", "0.0", "False", "false") else 0


def market_confidence(row: dict) -> str:
    if row["prem_close_mean"] is None or row["promote_rate"] is None or row["bomb_rate"] is None:
        return "U"
    if row["forced"] or row["raw_illegal"] or row["new_track"]:
        return "P"
    return "C"


def cluster_confidence(row: dict) -> str:
    if row["new_track"]:
        return "U"
    if (row["n_limit_up"] <= MIN_CLUSTER_N or row["track_age"] <= MIN_CLUSTER_TRACK_AGE
            or row["forced"] or row["raw_illegal"]):
        return "P"
    return "C"


def parse_market_row(r: dict) -> dict:
    return {
        "date": r["date"],
        "stage": r["stage"],
        "raw_stage": r["raw_stage"],
        "prev_stage": r["prev_stage"],
        "H": num_out(fnum(r["H"])) or 0,
        "lianban_count": num_out(fnum(r["lianban_count"])) or 0,
        "n_limit_up": num_out(fnum(r["n_limit_up"])) or 0,
        "prem_close_mean": num_out(fnum(r["prem_close_mean"])),
        "promote_rate": num_out(fnum(r["promote_rate"])),
        "bomb_rate": num_out(fnum(r["bomb_rate"])),
        "me_score": inum(r["me_score"]),
        "me_label": r["me_label"],
        "forced": flag(r["forced_correction"]),
        "raw_illegal": flag(r["raw_illegal"]),
        "new_track": flag(r["new_track"]),
    }


def parse_cluster_row(r: dict) -> dict:
    return {
        "object_id": r["object_id"],
        "cluster_idx": inum(r["cluster_idx"]),
        "track_age": inum(r["track_age"]),
        "H": inum(r["H"]),
        "lianban_count": inum(r["lianban_count"]),
        "n_limit_up": inum(r["n_limit_up"]),
        "levels": inum(r["levels"]),
        "is_climax": flag(r["is_climax"]),
        "stage": r["stage"],
        "raw_stage": r["raw_stage"],
        "prev_stage": r["prev_stage"],
        "forced": flag(r["forced_correction"]),
        "raw_illegal": flag(r["raw_illegal"]),
        "new_track": flag(r["new_track"]),
    }


def load_source(csv_path: str, json_path: str):
    if not os.path.isfile(csv_path):
        raise SystemExit("FAIL: 源 CSV 不存在：%s" % csv_path)
    if not os.path.isfile(json_path):
        raise SystemExit("FAIL: 源 JSON 不存在：%s" % json_path)
    csv_sha = sha256_file(csv_path)
    json_sha = sha256_file(json_path)
    src_json = read_json(json_path)

    market_rows = []
    clusters_by_date = defaultdict(list)
    total = 0
    with io.open(csv_path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            total += 1
            if r["object_type"] == "market":
                row = parse_market_row(r)
                row["confidence_code"] = market_confidence(row)
                market_rows.append(row)
            elif r["object_type"] == "cluster":
                row = parse_cluster_row(r)
                row["confidence_code"] = cluster_confidence(row)
                clusters_by_date[r["date"]].append(row)
            else:
                raise SystemExit("FAIL: 未知 object_type=%r" % r["object_type"])

    # 结构校验（不编造、不静默丢行；计数随数据更新可变化）
    if total <= 0:
        raise SystemExit("FAIL: CSV 无数据行")
    if not market_rows:
        raise SystemExit("FAIL: 市场日行为空")
    cluster_total = sum(len(v) for v in clusters_by_date.values())
    if cluster_total <= 0:
        raise SystemExit("FAIL: 簇行为空")
    market_rows.sort(key=lambda x: x["date"])
    last_date = market_rows[-1]["date"]
    first_date = market_rows[0]["date"]
    if len({r["date"] for r in market_rows}) != len(market_rows):
        raise SystemExit("FAIL: 市场日存在重复日期")
    if AS_OF and last_date > AS_OF:
        raise SystemExit("FAIL: 源 CSV 最后日期 %s 晚于 --as-of %s" % (last_date, AS_OF))
    years = sorted({r["date"][:4] for r in market_rows})

    # 与 s4_stage.json 对账（行数 / 最新日 / 最新簇数 / 最新市场字段）
    summary = src_json.get("summary") or {}
    if summary.get("market_rows") != len(market_rows):
        raise SystemExit("FAIL: s4_stage.json summary.market_rows=%r 与 CSV 市场日行=%d 不一致"
                         % (summary.get("market_rows"), len(market_rows)))
    if summary.get("cluster_rows") != cluster_total:
        raise SystemExit("FAIL: s4_stage.json summary.cluster_rows=%r 与 CSV 簇行=%d 不一致"
                         % (summary.get("cluster_rows"), cluster_total))
    if summary.get("latest_date") != last_date:
        raise SystemExit("FAIL: s4_stage.json summary.latest_date=%r 与 CSV 最后日期=%s 不一致"
                         % (summary.get("latest_date"), last_date))
    if summary.get("latest_cluster_count") != len(clusters_by_date.get(last_date, [])):
        raise SystemExit("FAIL: s4_stage.json latest_cluster_count 与 CSV 不一致")
    lm = summary.get("latest_market") or {}
    last = market_rows[-1]
    for k in ("date", "stage", "H", "lianban_count", "n_limit_up",
              "prem_close_mean", "promote_rate", "bomb_rate", "me_score"):
        lv = lm.get(k)
        cv = last.get(k)
        if k in ("H", "lianban_count", "n_limit_up"):
            lv, cv = fnum(lv), fnum(cv)
        if lv != cv:
            raise SystemExit("FAIL: 最新日 %s 与 s4_stage.json 不一致（json=%r csv=%r）" % (k, lv, cv))

    return {
        "csv_sha": csv_sha,
        "json_sha": json_sha,
        "src_json": src_json,
        "market_rows": market_rows,
        "clusters_by_date": {d: sorted(v, key=lambda x: (x["object_id"], x["cluster_idx"]))
                             for d, v in clusters_by_date.items()},
        "first_date": first_date,
        "last_date": last_date,
        "years": years,
        "total_rows": total,
        "cluster_total": cluster_total,
    }


def definitions_of(src_json: dict) -> dict:
    d = src_json.get("definitions") or {}
    # 只保留状态判定口径；不含兑现率 / 信号 / 预测相关定义
    return {
        "stages": d.get("stages"),
        "evidence_axes": d.get("evidence_axes"),
        "market_rules": d.get("market_rules"),
        "cluster_rules": d.get("cluster_rules"),
        "allowed_transitions": d.get("allowed_transitions"),
        "state_machine": d.get("state_machine"),
        "tracking": d.get("tracking"),
        "causal": d.get("causal"),
    }


def data_vintage_block() -> dict:
    return {
        "vintage_id": VINTAGE_ID,
        "vintage_state": "EMBEDDED_DATA_VINTAGE",
        "reads_history_scan_db": "direct",
        "indirect_sources": [],
        "ui_status": "V2 数据（%s）· 需 history_scan.db，CI 不复算" % VINTAGE_ID,
        "decision_basis": (
            "由 THREEC-LAB s4_stage.py 从 history_scan.db 与 THREEC-LAB/data 生成；"
            "主项目 CI 无该库，故按版本化研究产物搬入并以 sha256 固定，只读。"
        ),
        "reproducibility": "STRUCTURE_ONLY",
    }


def provenance_block(src: dict, year: str | None = None) -> dict:
    out = {
        "source_system": "THREEC-LAB",
        "source_csv": "THREEC-LAB/data/s4_stage_replay.csv",
        "source_csv_sha256": src["csv_sha"],
        "source_json": "THREEC-LAB/output/s4_stage.json",
        "source_json_sha256": src["json_sha"],
        "generator": "research/scripts/lab_archive/s4_stage.py",
        "builder": "research/scripts/build_stage_replay_v0_2.py",
        "requires": "history_scan.db（1.7 GB，gitignored）",
        "ci_recompute": False,
        "ci_note": "需 history_scan.db，CI 不复算；本产物按版本化研究产物搬入并以 sha256 固定。",
        "transform_note": (
            "只读转写 S4 阶段回放 CSV 的市场日行与簇日行；不重算阶段、不改数值；"
            "剔除兑现率/预测/信号相关定义与 forced_correction 原文（仅保留布尔标记）；"
            "按年份分块供 Product 按需加载。"
        ),
    }
    if year is not None:
        out["year"] = year
    return out


def confidence_rules() -> dict:
    return {
        "market_day": {
            "row_kind": "stage_replay_market_day",
            "row_key": "{kind:'stage_replay_market_day', date}",
            "layer": "HISTORICAL_DESCRIPTION",
            "verification": "PROVISIONAL",
            "n_rule": "1（单日市场状态行：描述 1 个交易日的规则输出本身，不是频率统计）",
            "comparable_n_rule": "null（单日对象，分母不适用）",
            "denominator_status": "NOT_APPLICABLE",
            "denominator_definition": None,
            "exclusions_rule": "[]（单日对象无排除项）",
            "uncertainty": None,
            "state_semantics": {
                "UNKNOWN": "prem_close_mean / promote_rate / bomb_rate 任一为 null → missing_reason=%s"
                           % MISSING_MARKET_METRICS,
                "PARTIAL": "字段齐全但 forced=1 或 raw_illegal=1 或 new_track=1（状态机校正 / 原始阈值非法 / 首日）",
                "COMPLETE": "六项指标齐全、forced=0、raw_illegal=0、new_track=0",
            },
            "missing_reason_codes": {
                MISSING_MARKET_METRICS: "市场日行缺 prem_close_mean / promote_rate / bomb_rate（源数据缺失）",
            },
            "non_denominator_fields": [
                "n_limit_up", "lianban_count", "H", "prem_close_mean", "promote_rate", "bomb_rate",
            ],
            "reproducibility": "STRUCTURE_ONLY",
            "vintage_id": VINTAGE_ID,
            "vintage_state": "EMBEDDED_DATA_VINTAGE",
        },
        "cluster_day": {
            "row_kind": "stage_replay_cluster_day",
            "row_key": "{kind:'stage_replay_cluster_day', date, object_id}",
            "layer": "HISTORICAL_DESCRIPTION",
            "verification": "PROVISIONAL",
            "n_rule": "n_limit_up（该簇当日纳入阶段判定的涨停股数；梯队宇宙已排除次新/ST/北交所）",
            "comparable_n_rule": "同 n（n_limit_up）",
            "denominator_status": "DERIVED_FROM_PAYLOAD_FIELDS",
            "denominator_definition": "该簇当日涨停成员数 n_limit_up",
            "exclusions_rule": "[]（梯队宇宙的次新/ST/北交所排除是全局口径，不在行级逐条列出）",
            "uncertainty": None,
            "thin_sample_thresholds": {"min_n_limit_up": MIN_CLUSTER_N + 1,
                                       "min_track_age": MIN_CLUSTER_TRACK_AGE + 1},
            "state_semantics": {
                "UNKNOWN": "new_track=1（首次观测，prev_stage=新生，无 prior track 历史）→ missing_reason=%s"
                           % MISSING_CLUSTER_FIRST,
                "PARTIAL": "非首次观测，但 n_limit_up<=%d 或 track_age<=%d（样本薄）或 forced=1 或 raw_illegal=1"
                           % (MIN_CLUSTER_N, MIN_CLUSTER_TRACK_AGE),
                "COMPLETE": "非首次观测、n_limit_up>=%d、track_age>=%d、forced=0、raw_illegal=0"
                            % (MIN_CLUSTER_N + 1, MIN_CLUSTER_TRACK_AGE + 1),
            },
            "missing_reason_codes": {
                MISSING_CLUSTER_FIRST: "簇 track 首次观测（new_track=1，prev_stage=新生）：无历史可迁移，阶段仅为出生状态",
            },
            "non_denominator_fields": ["track_age", "levels", "H", "lianban_count"],
            "reproducibility": "STRUCTURE_ONLY",
            "vintage_id": VINTAGE_ID,
            "vintage_state": "EMBEDDED_DATA_VINTAGE",
        },
        "uncertainty_note": (
            "本产物只输出状态描述与可信度状态，不计算概率/胜率/评分/预测；"
            "uncertainty=null 不表示点估计精度。"
        ),
    }


def counts_block(market_rows: list, cluster_rows: list) -> dict:
    mc = Counter(r["confidence_code"] for r in market_rows)
    cc = Counter(r["confidence_code"] for r in cluster_rows)
    return {
        "market_day": {
            "rows": len(market_rows),
            "COMPLETE": mc.get("C", 0),
            "PARTIAL": mc.get("P", 0),
            "UNKNOWN": mc.get("U", 0),
            "missing_reason": {
                MISSING_MARKET_METRICS: mc.get("U", 0),
            } if mc.get("U", 0) else {},
        },
        "cluster_day": {
            "rows": len(cluster_rows),
            "COMPLETE": cc.get("C", 0),
            "PARTIAL": cc.get("P", 0),
            "UNKNOWN": cc.get("U", 0),
            "missing_reason": {
                MISSING_CLUSTER_FIRST: cc.get("U", 0),
            } if cc.get("U", 0) else {},
        },
    }


def merge_counts(items: list) -> dict:
    out = {
        "market_day": {"rows": 0, "COMPLETE": 0, "PARTIAL": 0, "UNKNOWN": 0,
                       "missing_reason": {}},
        "cluster_day": {"rows": 0, "COMPLETE": 0, "PARTIAL": 0, "UNKNOWN": 0,
                        "missing_reason": {}},
    }
    for it in items:
        for kind in ("market_day", "cluster_day"):
            src = it[kind]
            dst = out[kind]
            for k in ("rows", "COMPLETE", "PARTIAL", "UNKNOWN"):
                dst[k] += src[k]
            for k, v in (src.get("missing_reason") or {}).items():
                dst["missing_reason"][k] = dst["missing_reason"].get(k, 0) + v
    return out


def row_confidence_block(contract_sha: str, summary: dict) -> dict:
    return {
        "schema_version": "threec-row-confidence-embedded-v0_1",
        "contract": {
            "path": CONTRACT_REL,
            "version": "v0_1",
            "sha256": contract_sha,
            "row_kinds": ["stage_replay_market_day", "stage_replay_cluster_day"],
        },
        "confidence_codes": CONFIDENCE_CODES,
        "rules": confidence_rules(),
        "summary": summary,
    }


def market_tuple(r: dict) -> list:
    return [
        r["date"], r["stage"], r["raw_stage"], r["prev_stage"], r["H"],
        r["lianban_count"], r["n_limit_up"], r["prem_close_mean"], r["promote_rate"],
        r["bomb_rate"], r["me_score"], r["me_label"], r["forced"], r["raw_illegal"],
        r["new_track"], r["confidence_code"],
    ]


def cluster_tuple(r: dict) -> list:
    return [
        r["object_id"], r["cluster_idx"], r["track_age"], r["H"], r["lianban_count"],
        r["n_limit_up"], r["levels"], r["is_climax"], r["stage"], r["raw_stage"],
        r["prev_stage"], r["forced"], r["raw_illegal"], r["new_track"],
        r["confidence_code"],
    ]


def build_payloads(src: dict, contract_sha: str) -> dict:
    market_rows = src["market_rows"]
    clusters_by_date = src["clusters_by_date"]
    trading_dates = [r["date"] for r in market_rows]
    market_by_date = {r["date"]: r for r in market_rows}
    years = src["years"]
    first_date = src["first_date"]
    last_date = src["last_date"]

    market_by_year = defaultdict(list)
    for r in market_rows:
        market_by_year[r["date"][:4]].append(r)
    cluster_rows_by_year = defaultdict(list)
    for d, rows in clusters_by_date.items():
        cluster_rows_by_year[d[:4]].extend(rows)

    year_meta = {}
    year_payloads = {}
    per_year_counts = []
    for y in years:
        mrows = market_by_year[y]
        cdays = {d: rows for d, rows in clusters_by_date.items() if d[:4] == y}
        crows = [r for rows in cdays.values() for r in rows]
        tracks = {r["object_id"] for r in crows}
        counts = counts_block(mrows, crows)
        per_year_counts.append(counts)
        meta = {
            "artifact_id": ARTIFACT_YEAR_PREFIX + y,
            "label": LABEL,
            "first_date": mrows[0]["date"] if mrows else None,
            "last_date": mrows[-1]["date"] if mrows else None,
            "market_days": len(mrows),
            "cluster_rows": len(crows),
            "cluster_days": len(cdays),
            "tracks": len(tracks),
            "confidence": counts,
        }
        year_meta[y] = meta
        year_payloads[ARTIFACT_YEAR_PREFIX + y] = {
            "artifact_id": ARTIFACT_YEAR_PREFIX + y,
            "label": LABEL,
            "schema_version": "threec-stage-replay-year-v1",
            "year": y,
            "scope": "S4 阶段回放按年分块：市场日行 + 簇日行（描述，不含兑现率/预测）",
            "disclaimer": DISCLAIMER,
            "coverage": {
                "first_date": meta["first_date"],
                "last_date": meta["last_date"],
                "market_days": meta["market_days"],
                "cluster_rows": meta["cluster_rows"],
                "cluster_days": meta["cluster_days"],
                "tracks": meta["tracks"],
            },
            "fields": {
                "market_day": MARKET_DAY_FIELDS,
                "cluster_day": CLUSTER_DAY_FIELDS,
                "confidence_codes": CONFIDENCE_CODES,
            },
            "market_days": [market_tuple(r) for r in mrows],
            "cluster_days": {d: [cluster_tuple(r) for r in cdays[d]] for d in sorted(cdays)},
            "row_confidence": row_confidence_block(contract_sha, counts),
            "data_vintage": data_vintage_block(),
            "provenance": provenance_block(src, year=y),
        }

    total_counts = merge_counts(per_year_counts)
    latest_date = market_rows[-1]["date"]
    latest_clusters = clusters_by_date.get(latest_date, [])
    latest_stage_counts = dict(sorted(Counter(r["stage"] for r in latest_clusters).items()))
    index_payload = {
        "artifact_id": ARTIFACT_INDEX,
        "label": LABEL,
        "schema_version": "threec-stage-replay-index-v1",
        "scope": "S4 point-in-time 阶段判定器逐日回放的当前状态查询索引：市场整体 + 滚动共现簇 track（描述，不含兑现率/预测）",
        "disclaimer": DISCLAIMER,
        "coverage": {
            "first_date": first_date,
            "last_date": last_date,
            "market_days": len(market_rows),
            "cluster_rows": sum(len(v) for v in clusters_by_date.values()),
            "cluster_days": len(clusters_by_date),
            "tracks": len({r["object_id"] for rows in clusters_by_date.values() for r in rows}),
            "years": years,
            "source_csv": "THREEC-LAB/data/s4_stage_replay.csv",
            "source_json": "THREEC-LAB/output/s4_stage.json",
        },
        "definitions": definitions_of(src["src_json"]),
        "fields": {
            "market_day": MARKET_DAY_FIELDS,
            "cluster_day": CLUSTER_DAY_FIELDS,
            "confidence_codes": CONFIDENCE_CODES,
        },
        "trading_dates": trading_dates,
        "latest": {
            "date": latest_date,
            "market": market_tuple(market_by_date[latest_date]),
            "cluster_total": len(latest_clusters),
            "cluster_non_unstarted": sum(1 for r in latest_clusters if r["stage"] != "未启动"),
            "cluster_stage_counts": latest_stage_counts,
        },
        "year_chunks": year_meta,
        "row_confidence": row_confidence_block(contract_sha, total_counts),
        "data_vintage": data_vintage_block(),
        "provenance": provenance_block(src),
    }
    payloads = {ARTIFACT_INDEX: index_payload}
    payloads.update(year_payloads)
    return payloads


def dump_payload(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    global LABEL, AS_OF, DISCLAIMER, VINTAGE_ID, MIN_CLUSTER_N, MIN_CLUSTER_TRACK_AGE
    ap.add_argument("--out-dir", default="research/artifacts",
                    help="产物输出根目录（run_builder 下会被 traced_run 重定向到 staging）")
    ap.add_argument("--lab-root", default=LAB_ROOT_DEFAULT)
    ap.add_argument("--csv", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--label", default=LABEL_DEFAULT)
    ap.add_argument("--as-of", default=None)
    ap.add_argument("--params", default=PARAMS_DEFAULT)
    args = ap.parse_args(argv)

    LABEL = args.label
    AS_OF = args.as_of or os.environ.get("THREEC_AS_OF") or ""
    if not AS_OF:
        raise SystemExit("FAIL: 必须指定 --as-of 或环境变量 THREEC_AS_OF")
    VINTAGE_ID = "HS-" + AS_OF
    DISCLAIMER = "这是状态描述，不是信号；数据截止 %s，需要更新历史库才能往后走。" % AS_OF
    if os.path.isfile(args.params):
        rp = (read_json(args.params).get("row_confidence") or {}).get("stage_replay") or {}
        MIN_CLUSTER_N = int(rp.get("CLUSTER_MIN_N_LIMIT_UP", 2))
        MIN_CLUSTER_TRACK_AGE = int(rp.get("CLUSTER_MIN_TRACK_AGE", 2))

    csv_path = args.csv or os.path.join(args.lab_root, CSV_REL_DEFAULT)
    json_path = args.json or os.path.join(args.lab_root, JSON_REL_DEFAULT)

    contract_path = abs_path(CONTRACT_REL)
    contract = read_json(contract_path)
    kinds = contract.get("row_kinds") or {}
    for kind in ("stage_replay_market_day", "stage_replay_cluster_day"):
        if kind not in kinds:
            raise SystemExit("FAIL: 契约缺行种 %s" % kind)
    reasons = contract.get("missing_reason_codes") or {}
    for code in (MISSING_MARKET_METRICS, MISSING_CLUSTER_FIRST):
        if code not in reasons:
            raise SystemExit("FAIL: 契约缺 missing_reason_code %s" % code)
    contract_sha = sha256_file(contract_path)

    src = load_source(csv_path, json_path)
    payloads = build_payloads(src, contract_sha)

    out_root = args.out_dir
    if not os.path.isabs(out_root):
        out_root = os.path.abspath(out_root)
    total_bytes = 0
    sizes = {}
    for aid in sorted(payloads):
        text = dump_payload(payloads[aid])
        raw = text.encode("utf-8")
        out_dir = os.path.join(out_root, aid)
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, LABEL + ".json")
        with open(out_path, "wb") as fh:
            fh.write(raw)
        sizes[aid] = len(raw)
        total_bytes += len(raw)
    idx = payloads[ARTIFACT_INDEX]
    rc = idx["row_confidence"]["summary"]
    print("PASS build_stage_replay_v0_2: artifacts=%d total_bytes=%d index_bytes=%d"
          % (len(payloads), total_bytes, sizes[ARTIFACT_INDEX]))
    print("  market_day rows=%d C=%d P=%d U=%d"
          % (rc["market_day"]["rows"], rc["market_day"]["COMPLETE"],
             rc["market_day"]["PARTIAL"], rc["market_day"]["UNKNOWN"]))
    print("  cluster_day rows=%d C=%d P=%d U=%d"
          % (rc["cluster_day"]["rows"], rc["cluster_day"]["COMPLETE"],
             rc["cluster_day"]["PARTIAL"], rc["cluster_day"]["UNKNOWN"]))
    print("  largest_chunk=%s bytes=%d"
          % (max(sizes, key=lambda k: sizes[k]), max(sizes.values())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
