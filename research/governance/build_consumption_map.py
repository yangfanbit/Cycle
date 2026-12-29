# -*- coding: utf-8 -*-
"""build_consumption_map.py —— 生成被消费 key 的一次性迁移裁决输入（基线 + 行级可信度派生）。

产出：`research/migrations/consumption_map_v0_1.json`
- 每行：product key → {artifact_id, alias, label, owner, export_name, lazy_export_name, ...}
- 显式记录两项双版本裁决：`flu_historical_events`（v0_4 / v0_7）与
  `new_theme_radar`（v0_9 view/evidence / v0_11 / v0_12）；
- **不改变任何产品消费行为**：裁决只表达账本别名（current / legacy），
  实际消费路径仍由 `src/data/artifacts.generated.ts` 指向同一文件。

用法：
  python research/governance/build_consumption_map.py --write
  python research/governance/build_consumption_map.py --check
"""
from __future__ import annotations

import argparse
import io
import os
import sys

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
if GOV_DIR not in sys.path:
    sys.path.insert(0, GOV_DIR)
import ledger as L  # noqa: E402

ROOT = L.DEFAULT_ROOT
MANIFEST_REL = "contracts/consumption_manifest.json"
SHADOW_REL = "research/shadow_ledger/ledger_seed_v0_1.json"
OUT_REL = L.CONSUMPTION_MAP_REL
OWNER = "product"
ADOPTED_AT = "2026-12-25"
LEGACY_FLU_EXPIRES = "2027-03-31"

# key → 导出名（保持现有 src/data/artifacts.ts 的导出符号不变）
EXPORTS = {
    "timeline_export": {"export": "timelineExportV1"},
    "auto_intelligence_historical_events": {"export": "autoIntelligenceHistoricalEvents"},
    "benchmark_parallel": {"lazy": "loadBenchmarkParallel"},
    "candidate_digest": {"export": "candidateDigest"},
    "consumer_season_historical_events": {"export": "consumerSeasonHistoricalEvents"},
    "current_candidates": {"export": "currentCandidates"},
    "event_calendar": {"export": "eventCalendar"},
    "external_claim_verification": {"export": "externalClaimVerification"},
    "external_seasonal_calendar": {"export": "externalSeasonalCalendar"},
    "fixtures.example_candidates": {"export": "exampleCandidatesFixture"},
    "flu_historical_events@0.4": {
        "export": "fluHistoricalEventsV0_4",
        "extra": ["fluHistoricalEventsLegacy"],
    },
    "flu_historical_events@0.7": {
        "export": "fluHistoricalEventsV0_7",
        "extra": ["fluHistoricalEvents"],
    },
    "forward_observation": {"export": "forwardObservation"},
    "frontier_board": {"export": "frontierBoard"},
    "historical_event_maps_index": {"export": "historicalEventMapsIndex"},
    "historical_market_roles": {"export": "historicalMarketRoles"},
    "index": {"export": "marketSnapshotIndex"},
    "media_historical_events": {"export": "mediaHistoricalEvents"},
    "narrative_annotations": {"export": "narrativeAnnotations"},
    "new_theme_radar_v0_9_evidence": {"lazy": "loadNewThemeRadarEvidence"},
    "new_theme_radar_v0_9_view": {"export": "newThemeRadarView"},
    "new_theme_radar_v0_12_evidence": {"lazy": "loadNewThemeRadarEvidence"},
    "new_theme_radar_v0_12_view": {"export": "newThemeRadarView"},
    "participant_evidence": {"export": "participantEvidence"},
    "pattern_discovery_summary": {"export": "patternDiscoverySummary"},
    "phase_declaration_log_v0_1_view": {"lazy": "loadPhaseDeclarationLog"},
    "power_historical_events": {"export": "powerHistoricalEvents"},
    "resource_metal_historical_events": {"export": "resourceMetalHistoricalEvents"},
    "robotics_historical_events": {"export": "roboticsHistoricalEvents"},
    "semiconductor_ai_compute_historical_events": {"export": "semiconductorHistoricalEvents"},
    "theme_discovery": {"export": "themeDiscovery"},
    "weekly_research": {"export": "weeklyResearch"},
    "workbench_eval_basis": {"lazy": "loadWorkbenchEvalBasis"},
    "workbench_index": {"export": "workbenchIndex"},
    "early_observation": {"export": "earlyObservation"},
    "historical_driver_canonicalization": {"lazy": "loadHistoricalDriverCanonicalization"},
    "kline_confirmation": {"export": "klineConfirmation"},
    "structural_analogy_explanations": {
        "export": "structuralAnalogyExplanations",
        "lazy": "loadStructuralAnalogyExplanations",
    },
    "time_observation_patterns": {"export": "timeObservationPatterns"},
    # Stage B 行级可信度派生（2026-12-25 登记）：仅懒加载，不进首屏 bundle。
    "row_confidence_timeline_export": {"lazy": "loadRowConfidenceTimelineExport"},
    "row_confidence_kline_confirmation": {"lazy": "loadRowConfidenceKlineConfirmation"},
    "row_confidence_structural_analogy_explanations": {"lazy": "loadRowConfidenceStructuralAnalogy"},
    "row_confidence_pattern_discovery_summary": {"lazy": "loadRowConfidencePatternDiscovery"},
    "row_confidence_early_observation": {"lazy": "loadRowConfidenceEarlyObservation"},
    "row_confidence_candidate_digest": {"lazy": "loadRowConfidenceCandidateDigest"},
    # 2026-12-26：主题窗口派生升级到 CMTR v2（新 artifact 族 row_confidence_theme_window_v2@v0_2），
    # 导出名保持不变；旧族 row_confidence_theme_window@v0_1 逐字节保留在账本，但不再被产品消费。
    "row_confidence_theme_window_v2": {"lazy": "loadRowConfidenceThemeWindow"},
    # 2026-12-28：从 THREEC-LAB 迁入的月份×主题甘特图（A 参考口径，不含春节轴），
    # 账本发布、按需懒加载；大 JSON 不进首屏 bundle。
    "month_theme_gantt": {"lazy": "loadMonthThemeGantt"},
    # 2026-12-29：从 THREEC-LAB 迁入的 S4 阶段回放「当前状态」查询：
    # 索引 + 按年份分块（18 个账本产物），按需懒加载，选哪年加载哪年。
    "stage_replay_index": {"lazy": "loadStageReplayIndex"},
    "stage_replay_year_2010": {"lazy": "loadStageReplayYear2010"},
    "stage_replay_year_2011": {"lazy": "loadStageReplayYear2011"},
    "stage_replay_year_2012": {"lazy": "loadStageReplayYear2012"},
    "stage_replay_year_2013": {"lazy": "loadStageReplayYear2013"},
    "stage_replay_year_2014": {"lazy": "loadStageReplayYear2014"},
    "stage_replay_year_2015": {"lazy": "loadStageReplayYear2015"},
    "stage_replay_year_2016": {"lazy": "loadStageReplayYear2016"},
    "stage_replay_year_2017": {"lazy": "loadStageReplayYear2017"},
    "stage_replay_year_2018": {"lazy": "loadStageReplayYear2018"},
    "stage_replay_year_2019": {"lazy": "loadStageReplayYear2019"},
    "stage_replay_year_2020": {"lazy": "loadStageReplayYear2020"},
    "stage_replay_year_2021": {"lazy": "loadStageReplayYear2021"},
    "stage_replay_year_2022": {"lazy": "loadStageReplayYear2022"},
    "stage_replay_year_2023": {"lazy": "loadStageReplayYear2023"},
    "stage_replay_year_2024": {"lazy": "loadStageReplayYear2024"},
    "stage_replay_year_2025": {"lazy": "loadStageReplayYear2025"},
    "stage_replay_year_2026": {"lazy": "loadStageReplayYear2026"},
}

STAGE_REPLAY_KEYS = frozenset({"stage_replay_index"} | {
    "stage_replay_year_%d" % y for y in range(2010, 2027)
})

# 2026-12-25 新增：由 publish.py 写入 research/artifacts/ 的派生产物（不在影子账本中）。
# 它们只能从账本别名解析，不接受影子账本回退。
DERIVED_CONFIDENCE_KEYS = frozenset({
    "row_confidence_timeline_export",
    "row_confidence_kline_confirmation",
    "row_confidence_structural_analogy_explanations",
    "row_confidence_pattern_discovery_summary",
    "row_confidence_early_observation",
    "row_confidence_candidate_digest",
    "row_confidence_theme_window_v2",
})

# 2026-12-28：同样由 publish.py 写入 research/artifacts/、只能从账本别名解析的产物 key。
# （非行级可信度派生，但不在影子账本中，走同一账本解析分支。）
LEDGER_ONLY_KEYS = DERIVED_CONFIDENCE_KEYS | frozenset({
    "month_theme_gantt",
}) | STAGE_REPLAY_KEYS


def _ledger_only_reason(key: str) -> str:
    if key in STAGE_REPLAY_KEYS:
        return (
            "2026-12-29 从 THREEC-LAB 迁入的 S4 阶段回放「当前状态」查询（索引 + 按年份分块）："
            "经账本发布并由访问层按需懒加载（loadStageReplayIndex / loadStageReplayYearYYYY），"
            "95,297 行不进首屏 bundle；产物需 history_scan.db，CI 不复算，只读。"
        )
    if key == "month_theme_gantt":
        return (
            "2026-12-28 从 THREEC-LAB 迁入的月份×主题历史分布甘特图（A 参考口径，不含春节轴）："
            "经账本发布并由访问层按需懒加载（loadMonthThemeGantt），大 JSON 不进首屏 bundle；"
            "产物需 history_scan.db，CI 不复算，只读。"
        )
    return (
        "Stage B 行级可信度派生（research/derived/confidence 正式登记）："
        "产品通过访问层按需动态 import，不拖慢首屏；只读、不改源产物字节。"
    )

# 已退役的产品消费 key：旧 artifact 仍保留在账本（逐字节保留），但产品不再 import；
# 生成消费映射时跳过，避免把已退役 key 写回迁移表。
RETIRED_CONSUMPTION_KEYS = frozenset({
    "row_confidence_theme_window",
})

# 显式别名覆盖（默认 current）
ALIAS_OVERRIDES = {
    "flu_historical_events@0.4": {
        "artifact_id": "flu_historical_events",
        "alias": "legacy:flu",
        "legacy": True,
        "owner": "product",
        "expires_on": LEGACY_FLU_EXPIRES,
        "reason": (
            "FluEventMap 仍消费 v0_4 的事件结构（src/data/timeline/fluHistoricalEvents.ts:17 "
            "import fluHistoricalEventsV0_4）；v0_7 只补 FLU-2023-H1N1 的对象关联，"
            "不改事件/行情数值。迁移期以 legacy:flu 显式并存，到期前由研究侧裁决是否收敛到 v0_7。"
        ),
    },
    "flu_historical_events@0.7": {
        "artifact_id": "flu_historical_events",
        "alias": "current",
        "legacy": False,
        "reason": (
            "historicalEventMaps 消费 v0_7（src/data/timeline/historicalEventMaps.ts:23），"
            "且 contracts/consumption_legacy_allowlist.json 登记 current_version=0.7；"
            "作为 current 不改变产品行为。"
        ),
    },
    "new_theme_radar_v0_9_view": {
        "artifact_id": "new_theme_radar_view",
        "alias": "current",
        "legacy": False,
        "reason": (
            "产品实际消费 v0_9 view（src/data/artifacts.ts:34 newThemeRadarView）；"
            "v0_11 / v0_12 均未被产品 import。current 指向产品实际消费版本，不擅自升级。"
        ),
    },
    "new_theme_radar_v0_9_evidence": {
        "artifact_id": "new_theme_radar_evidence",
        "alias": "current",
        "legacy": False,
        "reason": (
            "产品实际按需加载 v0_9 evidence（src/data/artifacts.ts:68-69 loadNewThemeRadarEvidence）；"
            "v0_11 / v0_12 evidence 未被产品 import。"
        ),
    },
    # ★ 2026-12-25 用户裁决切版 v0_12（见 docs/REVIEW_2026-12-25_RADAR_V0_12_ALIAS_SWITCH_VERIFIED.md）
    "new_theme_radar_v0_12_view": {
        "artifact_id": "new_theme_radar_view",
        "alias": "current",
        "legacy": False,
        "reason": (
            "2026-12-25 用户裁决 current 切到 v0_12（新别名）；产品经访问层 newThemeRadarView 消费。"
        ),
    },
    "new_theme_radar_v0_12_evidence": {
        "artifact_id": "new_theme_radar_evidence",
        "alias": "current",
        "legacy": False,
        "reason": (
            "2026-12-25 用户裁决 current 切到 v0_12（新别名）；产品按需懒加载 loadNewThemeRadarEvidence。"
        ),
    },
    "index": {
        "artifact_id": "market_snapshot_index",
        "alias": "current",
        "legacy": False,
        "reason": (
            "市场快照索引（research/current/market_snapshots/index.json）；"
            "POINTERS.market_snapshot 指向同一文件，当前 resolved_snapshot=MS-2026-10-23-01（payload DRAFT），"
            "Stage C 只显式化 DRAFT_CONSUMED，不改消费行为。"
        ),
    },
}

KEY_ARTIFACT_ID_OVERRIDES = {
    "fixtures.example_candidates": "example_candidates",
    "phase_declaration_log_v0_1_view": "phase_declaration_log_view",
}


def _norm_version_label(label: str) -> str:
    return label


def build_doc() -> dict:
    manifest = L.load_json(os.path.join(ROOT, MANIFEST_REL))
    shadow = L.load_json(os.path.join(ROOT, SHADOW_REL))
    by_path = {e["path"]: e for e in shadow.get("entries") or []}
    proj = L.replay(L.load_events(ROOT))
    rows = []
    for art in sorted(manifest.get("artifacts") or [], key=lambda x: x["key"]):
        key = art["key"]
        if key in RETIRED_CONSUMPTION_KEYS:
            continue
        rel = art["file"]
        ov = ALIAS_OVERRIDES.get(key, {})
        if key in LEDGER_ONLY_KEYS:
            res = L.resolve_alias(proj, key, "current")
            if not res:
                raise SystemExit("FAIL: 账本直连产物无法解析账本别名：%s@current" % key)
            if res["sha256"] != art["sha256"] or res["path"] != rel:
                raise SystemExit("FAIL: 账本直连产物账本与消费清单不一致：%s" % key)
            aid, label = key, res["label"]
            entry = {
                "sha256": res["sha256"],
                "embedded_version": res["version"].get("embedded_version"),
            }
            # 账本直连产物：family 取账本事件登记值（audit_consumption_refs 对
            # research/artifacts/<artifact_id>/ 会按目录名给 family，多块同族时须与账本一致）。
            fam = res["version"].get("family") or art.get("family")
        else:
            entry = by_path.get(rel)
            if not entry:
                raise SystemExit("FAIL: 消费产物不在影子账本中：%s" % rel)
            aid, label = L.artifact_identity(rel)
            aid = ov.get("artifact_id") or KEY_ARTIFACT_ID_OVERRIDES.get(key) or aid
            fam = art.get("family")
        alias = ov.get("alias") or "current"
        ex = EXPORTS.get(key)
        if not ex:
            raise SystemExit("FAIL: 缺导出名映射：%s" % key)
        if key in LEDGER_ONLY_KEYS:
            reason = _ledger_only_reason(key)
        else:
            reason = ov.get("reason") or (
                "单一现行版本，产品实际消费；账本别名 current 指向同一文件，不改变消费行为。"
            )
        row = {
            "key": key,
            "artifact_id": aid,
            "alias": alias,
            "label": label,
            "owner": OWNER,
            "legacy": bool(ov.get("legacy", False)),
            "source_file": rel,
            "family": fam,
            "sha256": entry["sha256"],
            "embedded_version": entry.get("embedded_version"),
            "export_name": ex.get("export"),
            "lazy_export_name": ex.get("lazy"),
            "extra_export_names": ex.get("extra") or [],
            "reason": reason,
        }
        if ov.get("expires_on"):
            row["expires_on"] = ov["expires_on"]
        if ov.get("owner"):
            row["owner"] = ov["owner"]
        rows.append(row)

    # ★ 2026-12-25：派生行级可信度产物的 key 不依赖消费清单的扫描顺序：
    # 直接由账本 current 别名解析生成（即使 manifest 尚未 --write 也能先产出访问层）。
    existing_keys = {r["key"] for r in rows}
    for key in sorted(LEDGER_ONLY_KEYS):
        if key in existing_keys:
            continue
        res = L.resolve_alias(proj, key, "current")
        if not res:
            raise SystemExit("FAIL: 账本直连产物无法解析账本别名：%s@current" % key)
        ex = EXPORTS.get(key)
        if not ex or not ex.get("lazy"):
            raise SystemExit("FAIL: 账本直连产物缺 lazy 导出名映射：%s" % key)
        rows.append({
            "key": key,
            "artifact_id": key,
            "alias": "current",
            "label": res["label"],
            "owner": OWNER,
            "legacy": False,
            "source_file": res["path"],
            "family": key,
            "sha256": res["sha256"],
            "embedded_version": res["version"].get("embedded_version"),
            "export_name": None,
            "lazy_export_name": ex["lazy"],
            "extra_export_names": [],
            "reason": _ledger_only_reason(key),
        })
    rows.sort(key=lambda r: r["key"])

    def _ver(rel):
        e = by_path.get(rel)
        return {
            "file": rel,
            "sha256": e["sha256"] if e else None,
            "bytes": e["bytes"] if e else None,
            "label": e["label"] if e else None,
            "embedded_version": e.get("embedded_version") if e else None,
            "vintage_id": e.get("vintage_id") if e else None,
            "vintage_state": e.get("vintage_state") if e else None,
        }

    adjudications = {
        "flu_historical_events": {
            "versions": [
                _ver("research/current/flu_historical_events_v0_4.json"),
                _ver("research/current/flu_historical_events_v0_7.json"),
            ],
            "current": {"label": "v0_7", "alias": "current"},
            "legacy": [{"label": "v0_4", "alias": "legacy:flu",
                        "owner": "product", "expires_on": LEGACY_FLU_EXPIRES}],
            "evidence": [
                "src/data/artifacts.ts:43-44 同时导出 fluHistoricalEventsV0_4 与 fluHistoricalEventsV0_7。",
                "src/data/timeline/fluHistoricalEvents.ts:17 消费 fluHistoricalEventsV0_4（FluEventMap 详细适配器）。",
                "src/data/timeline/historicalEventMaps.ts:23 消费 fluHistoricalEventsV0_7（历史题材地图）。",
                "contracts/consumption_legacy_allowlist.json：legacy_version=0.4 / current_version=0.7，"
                "reason=「迁移到 v0_7 属研究判断（事件结构可能不同），A-7 只暴露冲突，不顺手改」。",
                "flu_historical_events_v0_7.json 内嵌 supersedes_note：相对 v0_6 只为 FLU-2023-H1N1 补对象关联"
                "（campaign_facts → C-2023-PHARMA-FLU），事件/行情/跨年份数值零变化。",
            ],
            "recommendation": (
                "保留 v0_7 为 current、v0_4 为 legacy:flu（owner=product，expires_on=%s）。"
                "Stage C 不改产品行为（两条导出都在）；到期前由研究侧确认 FluEventMap 适配 v0_7 后，"
                "把 legacy 别名移除并让产品只消费 current。若研究侧判定 v0_4 事件结构仍需长期保留，"
                "应改为独立 artifact_id（而非同 artifact_id 的 legacy 别名）并另行登记。"
                % LEGACY_FLU_EXPIRES
            ),
            "product_impact": (
                "Stage C：零行为变化——生成访问层仍导出 fluHistoricalEventsV0_4 / V0_7 及兼容别名；"
                "G4 会在 expires_on 过期后判红，迫使到期前裁决。"
            ),
        },
        "new_theme_radar": {
            "versions": [
                _ver("research/current/new_theme_radar_v0_9.json"),
                _ver("research/current/new_theme_radar_v0_9_view.json"),
                _ver("research/current/new_theme_radar_v0_9_evidence.json"),
                _ver("research/current/new_theme_radar_v0_11.json"),
                _ver("research/current/new_theme_radar_v0_11_view.json"),
                _ver("research/current/new_theme_radar_v0_11_evidence.json"),
                _ver("research/current/new_theme_radar_v0_12.json"),
                _ver("research/current/new_theme_radar_v0_12_view.json"),
                _ver("research/current/new_theme_radar_v0_12_evidence.json"),
            ],
            "current": {"view": "v0_9", "evidence": "v0_9",
                        "alias": "current", "artifact_ids": ["new_theme_radar_view", "new_theme_radar_evidence"]},
            "unaliased_build_versions": ["v0_11", "v0_12"],
            "evidence": [
                "src/data/artifacts.ts:34 newThemeRadarView 指向 new_theme_radar_v0_9_view.json；"
                "src/data/artifacts.ts:68-69 loadNewThemeRadarEvidence 指向 new_theme_radar_v0_9_evidence.json。",
                "src/components/NewThemeRadar/NewThemeRadarSection.tsx:23 只 import 上述两个 v0_9 产物；"
                "src/** 无任何 v0_11 或 v0_12 的 import。",
                "contracts/consumption_manifest.json 只登记 v0_9 view/evidence（key=new_theme_radar_v0_9_view / _evidence）。",
                "contracts/artifact_vintage_bindings.json：v0_9/v0_11 均绑定 HS-LEGACY-2026-12-03（FROZEN_VINTAGE_LOST）。",
                "Stage A 收尾已产出 v0_12（research/current/new_theme_radar_v0_12*.json），"
                "内嵌 data_vintage.vintage_id=HS-2026-12-11（V2，concept_basket_policy=ABSENT）；"
                "v0_12 同样未被产品 import。",
            ],
            "recommendation": (
                "new_theme_radar_view / new_theme_radar_evidence 的 current 保持 v0_9（产品实际消费版本）；"
                "v0_11 作为未别名构建版本保留（V1 冻结、从未被产品消费、已被 v0_12 取代）；"
                "v0_12 作为未别名 V2 构建版本保留，是否升级为 current 由研究侧裁决（vintage 文档 Path C 允许），"
                "架构迁移不擅自切换。若研究侧批准升级：追加 ALIAS_SET current→v0_12，重生成访问层，"
                "跑 tsc/test/build 并部署（分钟级、可审计）。"
            ),
            "product_impact": (
                "Stage C：零行为变化——产品继续读 v0_9；v0_11 不进入访问层；v0_12 仅在账本/注册表中可见。"
                "若未来切到 v0_12，需同步更新消费清单与测试断言（V2 缺失 CPT 观察为 NOT_AVAILABLE_IN_VINTAGE）。"
            ),
        },
    }
    return {
        "schema_version": "v0_1",
        "generated_by": "research/governance/build_consumption_map.py",
        "adopted_at": ADOPTED_AT,
        "note": (
            "Stage C 一次性迁移裁决输入：%d 个被消费 key（%d 个基线 + %d 个账本直连产物：行级可信度派生 + 月份×主题甘特图）"
            " → (artifact_id, alias, label)。"
            "Stage D 已退役 POINTERS.json 与 consumption 三件套/族基线；"
            "consumption_manifest.json 保留为生成视图；本文件驱动账本别名与生成访问层。"
        ) % (len(rows), len(rows) - len(LEDGER_ONLY_KEYS),
             len(LEDGER_ONLY_KEYS)),
        "row_count": len(rows),
        "rows": rows,
        "dual_version_adjudications": adjudications,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    doc = build_doc()
    text = L.canonical_json(doc)
    out = os.path.join(ROOT, OUT_REL)
    if args.write:
        L.write_text_lf(out, text)
        print("已写 %s：%d 行（%d 个基线 + %d 个账本直连产物消费 key）"
              % (OUT_REL, doc["row_count"],
                 doc["row_count"] - len(LEDGER_ONLY_KEYS),
                 len(LEDGER_ONLY_KEYS)))
        return 0
    if not os.path.isfile(out):
        print("FAIL: 缺少 %s" % OUT_REL)
        return 1
    with io.open(out, encoding="utf-8", newline="") as fh:
        got = fh.read()
    if got != text:
        print("FAIL: %s 与生成结果不一致 → 请重跑 --write" % OUT_REL)
        return 1
    print("PASS: consumption_map 一致（%d 行；flu 双版本与 new_theme_radar 双版本已显式裁决）"
          % doc["row_count"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
