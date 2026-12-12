/**
 * artifacts.ts —— Product 读取 Research 产物的**单一访问层**（A-6b）。
 *
 * ## 规则（与 AGENTS.md §5.1 的意图一致）
 *
 * - 运行时代码只从这里取产物；**不**在组件 / 数据层直接写 `@current/...` 等别名 import。
 * - 每个 key 对应一个**具体文件**，版本仍可在
 *   `contracts/consumption_manifest.json`（由 `research/scripts/audit_consumption_refs.py`
 *   生成）里查到（file / version / sha256 / consumers）。
 * - 这里**不重算、不解释**任何研究结论，只做静态转发；语义仍由各消费模块负责。
 *
 * ## 过渡说明（A 类）
 *
 * 本轮只迁移**运行时**（非 `__tests__`）的直连 import。测试仍可直接读产物做对照，
 * 它们已登记在 consumption manifest 中，**不是**新的消费边界。
 * `fluHistoricalEventsV0_4` 与 `...V0_7` 并存是已登记的历史事实
 * （见 `contracts/consumption_legacy_allowlist.json`），本层不替研究侧决定现行版。
 */

// ---- canonical export ----
export { default as timelineExportV1 } from '@exports/timeline_export_v1.json';

// ---- current candidates / annotations ----
export { default as currentCandidates } from '@current/current_candidates.json';
export { default as exampleCandidatesFixture } from '@current/fixtures/example_candidates.json';
export { default as narrativeAnnotations } from '@current/narrative_annotations.json';

// ---- workbench / frontier / discovery ----
export { default as workbenchIndex } from '@current/workbench_index_v0_1.json';
export { default as frontierBoard } from '@current/frontier_board_v0_2.json';
export { default as eventCalendar } from '@current/event_calendar_v0_1.json';
export { default as weeklyResearch } from '@current/weekly_research_v0_1.json';
export { default as themeDiscovery } from '@current/theme_discovery_v0_1.json';
export { default as newThemeRadarView } from '@current/new_theme_radar_v0_9_view.json';
export { default as externalClaimVerification } from '@current/external_claim_verification_v0_1.json';
export { default as patternDiscoverySummary } from '@current/pattern_discovery_summary_v0_1.json';
export { default as candidateDigest } from '@current/candidate_digest_v0_20.json';

// ---- historical market roles / event maps ----
export { default as historicalMarketRoles } from '@current/historical_market_roles_v0_13.json';
export { default as historicalEventMapsIndex } from '@current/historical_event_maps_index.json';
/** ★ legacy：FluEventMap 仍消费 v0_4；与 v0_7 并存已登记（A-7 只暴露，不改研究判断） */
export { default as fluHistoricalEventsV0_4 } from '@current/flu_historical_events_v0_4.json';
export { default as fluHistoricalEventsV0_7 } from '@current/flu_historical_events_v0_7.json';
export { default as powerHistoricalEvents } from '@current/power_historical_events_v0_5.json';
export { default as mediaHistoricalEvents } from '@current/media_historical_events_v0_1.json';
export { default as roboticsHistoricalEvents } from '@current/robotics_historical_events_v0_1.json';
export { default as autoIntelligenceHistoricalEvents } from '@current/auto_intelligence_historical_events_v0_1.json';
export { default as semiconductorHistoricalEvents } from '@current/semiconductor_ai_compute_historical_events_v0_6.json';
export { default as consumerSeasonHistoricalEvents } from '@current/consumer_season_historical_events_v0_3.json';
export { default as resourceMetalHistoricalEvents } from '@current/resource_metal_historical_events_v0_3.json';

// ---- forward observation ----
export { default as participantEvidence } from '@current/participant_evidence_v0_4.json';
export { default as forwardObservation } from '@current/forward_observation_v0_6.json';
export { default as externalSeasonalCalendar } from '@current/external_seasonal_calendar_v0_2.json';

// ---- market snapshot index ----
export { default as marketSnapshotIndex } from '@market/index.json';

// ---- Research reports（已指定的 Product-facing artifact）----
export { default as structuralAnalogyExplanations } from '@observation/structural_analogy_explanations_v0_14.json';
export { default as timeObservationPatterns } from '@observation/time_observation_patterns_v0_2.json';
export { default as klineConfirmation } from '@observation/kline_confirmation_v0_2.json';
export { default as earlyObservation } from '@observation/early_observation_v0_2.json';

// ---- 按需加载（保留代码分割；调用方不再直接写产物路径）----
export const loadNewThemeRadarEvidence = () =>
  import('@current/new_theme_radar_v0_9_evidence.json');
export const loadHistoricalDriverCanonicalization = () =>
  import('@observation/historical_driver_canonicalization_v0_1.json');
export const loadStructuralAnalogyExplanations = () =>
  import('@observation/structural_analogy_explanations_v0_14.json');
export const loadBenchmarkParallel = () =>
  import('@current/benchmark_parallel_v0_1.json');
export const loadWorkbenchEvalBasis = () =>
  import('@current/workbench_eval_basis_v0_1.json');
export const loadPhaseDeclarationLog = () =>
  import('@current/phase_declaration_log_v0_1_view.json');
