# Stage A 影子账本差异报告（v0_1）

> 自动生成：`research/scripts/build_shadow_ledger_v0_1.py`。影子模式：只并行生成与比对，
> **未切换、未删除**任何旧登记表 / 门禁。字段级差异见下（JSON 全量见 `research/shadow_ledger/diff_report_v0_1.json`）。

## 1. 覆盖率

- 影子账本条目：**400**（按层：{"exports": 1, "research/archive": 18, "research/artifacts": 14, "research/current": 199, "research/research/methodology": 15, "research/research/reports": 153}；distinct families=195）
- POINTERS：9 files；影子覆盖 9
- consumption_manifest：45 files；影子覆盖 45
- artifact_family_baseline：78 families / 223 files；影子覆盖 223 files
- archive_MANIFEST：18 files；影子覆盖 18
- 四表并集文件：259，影子覆盖 259，未覆盖 0 

## 2. vs POINTERS

- 旧表记录数：9；影子匹配记录：9；字段级差异：23

| # | record | field | kind | legacy | shadow |
|---|---|---|---|---|---|
| 1 | candidate_digest | status | missing_in_shadow | `"CURRENT"` | `null` |
| 2 | candidate_digest | must_match_src_import | missing_in_shadow | `true` | `null` |
| 3 | current_candidates | version | missing_in_legacy | `null` | `"1.2"` |
| 4 | current_candidates | status | missing_in_shadow | `"CURRENT"` | `null` |
| 5 | current_candidates | must_match_src_import | missing_in_shadow | `true` | `null` |
| 6 | kline_confirmation | status | missing_in_shadow | `"CURRENT"` | `null` |
| 7 | kline_confirmation | must_match_src_import | missing_in_shadow | `true` | `null` |
| 8 | market_snapshot | version | missing_in_legacy | `null` | `"0.1"` |
| 9 | market_snapshot | artifact_id | representation_difference | `"market_snapshot"` | `"index"` |
| 10 | market_snapshot | status | missing_in_shadow | `"CURRENT"` | `null` |
| 11 | market_snapshot | must_match_src_import | missing_in_shadow | `true` | `null` |
| 12 | month_theme_gantt | version | missing_in_shadow | `"0.1"` | `null` |
| 13 | month_theme_gantt | artifact_id | representation_difference | `"month_theme_gantt"` | `"77f2e1a3ea530fda99a31e01e4ed660f40ecf903282e7d0c0370787eae4a3dbd"` |
| 14 | month_theme_gantt | status | missing_in_shadow | `"CURRENT"` | `null` |
| 15 | month_theme_gantt | must_match_src_import | missing_in_shadow | `true` | `null` |
| 16 | peak_referent | status | missing_in_shadow | `"CURRENT"` | `null` |
| 17 | peak_referent | must_match_src_import | missing_in_shadow | `false` | `null` |
| 18 | structural_analogy_explanations | status | missing_in_shadow | `"CURRENT"` | `null` |
| 19 | structural_analogy_explanations | must_match_src_import | missing_in_shadow | `true` | `null` |
| 20 | structural_analogy_rule_set | status | missing_in_shadow | `"CURRENT"` | `null` |
| 21 | structural_analogy_rule_set | must_match_src_import | missing_in_shadow | `false` | `null` |
| 22 | timeline_export | status | missing_in_shadow | `"CURRENT"` | `null` |
| 23 | timeline_export | must_match_src_import | missing_in_shadow | `true` | `null` |

## 3. vs consumption_manifest

- 旧表记录数：45；影子匹配记录：45；字段级差异：201

| # | record | field | kind | legacy | shadow |
|---|---|---|---|---|---|
| 1 | timeline_export | alias | missing_in_shadow | `"@exports"` | `null` |
| 2 | timeline_export | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 3 | timeline_export | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 4 | timeline_export | imports | missing_in_shadow | `["@exports/timeline_export_v1.json"]` | `null` |
| 5 | month_theme_gantt | family | mismatch | `"month_theme_gantt"` | `"77f2e1a3ea530fda99a31e01e4ed660f40ecf903282e7d0c0370787eae4a3dbd"` |
| 6 | month_theme_gantt | key | representation_difference | `"month_theme_gantt"` | `"77f2e1a3ea530fda99a31e01e4ed660f40ecf903282e7d0c0370787eae4a3dbd (label=unversioned)"` |
| 7 | month_theme_gantt | alias | missing_in_shadow | `"@artifacts"` | `null` |
| 8 | month_theme_gantt | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 9 | month_theme_gantt | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 10 | month_theme_gantt | imports | missing_in_shadow | `["@artifacts/month_theme_gantt/77f2e1a3ea530fda99a31e01e4ed660f40ecf903282e7d0c0370787eae4a3dbd.json"]` | `null` |
| 11 | row_confidence_candidate_digest | family | mismatch | `"row_confidence_candidate_digest"` | `"09e69172eb8fe18327487ccc50a778e40c08e308bbff2c32db3e1eaf369d5fb5"` |
| 12 | row_confidence_candidate_digest | key | representation_difference | `"row_confidence_candidate_digest"` | `"09e69172eb8fe18327487ccc50a778e40c08e308bbff2c32db3e1eaf369d5fb5 (label=unversioned)"` |
| 13 | row_confidence_candidate_digest | alias | missing_in_shadow | `"@artifacts"` | `null` |
| 14 | row_confidence_candidate_digest | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 15 | row_confidence_candidate_digest | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 16 | row_confidence_candidate_digest | imports | missing_in_shadow | `["@artifacts/row_confidence_candidate_digest/09e69172eb8fe18327487ccc50a778e40c08e308bbff2c32db3e1eaf369d5fb5.json"]` | `null` |
| 17 | row_confidence_early_observation | family | mismatch | `"row_confidence_early_observation"` | `"bdf83a1da6e31a77e828db0ccda08668cbb136012572c16040a9458ec3f11264"` |
| 18 | row_confidence_early_observation | key | representation_difference | `"row_confidence_early_observation"` | `"bdf83a1da6e31a77e828db0ccda08668cbb136012572c16040a9458ec3f11264 (label=unversioned)"` |
| 19 | row_confidence_early_observation | alias | missing_in_shadow | `"@artifacts"` | `null` |
| 20 | row_confidence_early_observation | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 21 | row_confidence_early_observation | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 22 | row_confidence_early_observation | imports | missing_in_shadow | `["@artifacts/row_confidence_early_observation/bdf83a1da6e31a77e828db0ccda08668cbb136012572c16040a9458ec3f11264.json"]` | `null` |
| 23 | row_confidence_kline_confirmation | family | mismatch | `"row_confidence_kline_confirmation"` | `"bfb77f1687eff0969574f07f4be9b50de14cd38027e91097cdf39c2849357e6c"` |
| 24 | row_confidence_kline_confirmation | key | representation_difference | `"row_confidence_kline_confirmation"` | `"bfb77f1687eff0969574f07f4be9b50de14cd38027e91097cdf39c2849357e6c (label=unversioned)"` |
| 25 | row_confidence_kline_confirmation | alias | missing_in_shadow | `"@artifacts"` | `null` |
| 26 | row_confidence_kline_confirmation | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 27 | row_confidence_kline_confirmation | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 28 | row_confidence_kline_confirmation | imports | missing_in_shadow | `["@artifacts/row_confidence_kline_confirmation/bfb77f1687eff0969574f07f4be9b50de14cd38027e91097cdf39c2849357e6c.json"]` | `null` |
| 29 | row_confidence_pattern_discovery_summary | family | mismatch | `"row_confidence_pattern_discovery_summary"` | `"f7bc1719012060b6c05f6e7441b491f39123a9348ca5425e14e0e4f7a184ca46"` |
| 30 | row_confidence_pattern_discovery_summary | key | representation_difference | `"row_confidence_pattern_discovery_summary"` | `"f7bc1719012060b6c05f6e7441b491f39123a9348ca5425e14e0e4f7a184ca46 (label=unversioned)"` |
| 31 | row_confidence_pattern_discovery_summary | alias | missing_in_shadow | `"@artifacts"` | `null` |
| 32 | row_confidence_pattern_discovery_summary | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 33 | row_confidence_pattern_discovery_summary | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 34 | row_confidence_pattern_discovery_summary | imports | missing_in_shadow | `["@artifacts/row_confidence_pattern_discovery_summary/f7bc1719012060b6c05f6e7441b491f39123a9348ca5425e14e0e4f7a184ca46.json"]` | `null` |
| 35 | row_confidence_structural_analogy_explanations | family | mismatch | `"row_confidence_structural_analogy_explanations"` | `"e9f056e7cd0a9c1299de48a99e70fafe07a7ee5c935ff4b8f290fc557e8950bd"` |
| 36 | row_confidence_structural_analogy_explanations | key | representation_difference | `"row_confidence_structural_analogy_explanations"` | `"e9f056e7cd0a9c1299de48a99e70fafe07a7ee5c935ff4b8f290fc557e8950bd (label=unversioned)"` |
| 37 | row_confidence_structural_analogy_explanations | alias | missing_in_shadow | `"@artifacts"` | `null` |
| 38 | row_confidence_structural_analogy_explanations | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 39 | row_confidence_structural_analogy_explanations | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 40 | row_confidence_structural_analogy_explanations | imports | missing_in_shadow | `["@artifacts/row_confidence_structural_analogy_explanations/e9f056e7cd0a9c1299de48a99e70fafe07a7ee5c935ff4b8f290fc557e8950bd.json"]` | `null` |
| 41 | row_confidence_theme_window_v2 | family | mismatch | `"row_confidence_theme_window_v2"` | `"9974c6a8b64e1abbc8178d965198c47948532dd4b76697e9184d32cf4a75fab3"` |
| 42 | row_confidence_theme_window_v2 | key | representation_difference | `"row_confidence_theme_window_v2"` | `"9974c6a8b64e1abbc8178d965198c47948532dd4b76697e9184d32cf4a75fab3 (label=unversioned)"` |
| 43 | row_confidence_theme_window_v2 | alias | missing_in_shadow | `"@artifacts"` | `null` |
| 44 | row_confidence_theme_window_v2 | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 45 | row_confidence_theme_window_v2 | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 46 | row_confidence_theme_window_v2 | imports | missing_in_shadow | `["@artifacts/row_confidence_theme_window_v2/9974c6a8b64e1abbc8178d965198c47948532dd4b76697e9184d32cf4a75fab3.json"]` | `null` |
| 47 | row_confidence_timeline_export | family | mismatch | `"row_confidence_timeline_export"` | `"5599437ca8aaba0de89dd0c6a5b8f054d60f708234c33722eec9cb84b52a377e"` |
| 48 | row_confidence_timeline_export | key | representation_difference | `"row_confidence_timeline_export"` | `"5599437ca8aaba0de89dd0c6a5b8f054d60f708234c33722eec9cb84b52a377e (label=unversioned)"` |
| 49 | row_confidence_timeline_export | alias | missing_in_shadow | `"@artifacts"` | `null` |
| 50 | row_confidence_timeline_export | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 51 | row_confidence_timeline_export | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 52 | row_confidence_timeline_export | imports | missing_in_shadow | `["@artifacts/row_confidence_timeline_export/5599437ca8aaba0de89dd0c6a5b8f054d60f708234c33722eec9cb84b52a377e.json"]` | `null` |
| 53 | auto_intelligence_historical_events | alias | missing_in_shadow | `"@current"` | `null` |
| 54 | auto_intelligence_historical_events | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 55 | auto_intelligence_historical_events | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 56 | auto_intelligence_historical_events | imports | missing_in_shadow | `["@current/auto_intelligence_historical_events_v0_1.json"]` | `null` |
| 57 | benchmark_parallel | alias | missing_in_shadow | `"@current"` | `null` |
| 58 | benchmark_parallel | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 59 | benchmark_parallel | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 60 | benchmark_parallel | imports | missing_in_shadow | `["@current/benchmark_parallel_v0_1.json"]` | `null` |
| 61 | candidate_digest | alias | missing_in_shadow | `"@current"` | `null` |
| 62 | candidate_digest | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 63 | candidate_digest | consumers | missing_in_shadow | `["src/components/Candidates/__tests__/candidateSections.test.tsx", "src/components/ForwardObservation/__tests__/discoveredPatternsLedger.test.tsx", "src/data...` | `null` |
| 64 | candidate_digest | imports | missing_in_shadow | `["@current/candidate_digest_v0_20.json"]` | `null` |
| 65 | consumer_season_historical_events | alias | missing_in_shadow | `"@current"` | `null` |
| 66 | consumer_season_historical_events | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 67 | consumer_season_historical_events | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 68 | consumer_season_historical_events | imports | missing_in_shadow | `["@current/consumer_season_historical_events_v0_3.json"]` | `null` |
| 69 | current_candidates | version | missing_in_legacy | `null` | `{"field": "current_candidates_version", "value": "1.2"}` |
| 70 | current_candidates | alias | missing_in_shadow | `"@current"` | `null` |
| 71 | current_candidates | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 72 | current_candidates | consumers | missing_in_shadow | `["src/components/CurrentTimeLens/__tests__/LifecycleComparisonSection.test.tsx", "src/components/DirectionLookup/__tests__/draftInteraction.test.tsx", "src/c...` | `null` |
| 73 | current_candidates | imports | missing_in_shadow | `["@current/current_candidates.json"]` | `null` |
| 74 | event_calendar | alias | missing_in_shadow | `"@current"` | `null` |
| 75 | event_calendar | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 76 | event_calendar | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts", "src/workbench/__tests__/workbench.test.tsx"]` | `null` |
| 77 | event_calendar | imports | missing_in_shadow | `["@current/event_calendar_v0_1.json"]` | `null` |
| 78 | external_claim_verification | alias | missing_in_shadow | `"@current"` | `null` |
| 79 | external_claim_verification | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 80 | external_claim_verification | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 81 | external_claim_verification | imports | missing_in_shadow | `["@current/external_claim_verification_v0_1.json"]` | `null` |
| 82 | external_seasonal_calendar | alias | missing_in_shadow | `"@current"` | `null` |
| 83 | external_seasonal_calendar | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 84 | external_seasonal_calendar | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 85 | external_seasonal_calendar | imports | missing_in_shadow | `["@current/external_seasonal_calendar_v0_2.json"]` | `null` |
| 86 | fixtures.example_candidates | version | missing_in_legacy | `null` | `{"field": "current_candidates_version", "value": "1.0"}` |
| 87 | fixtures.example_candidates | key | representation_difference | `"fixtures.example_candidates"` | `"example_candidates (label=unversioned)"` |
| 88 | fixtures.example_candidates | alias | missing_in_shadow | `"@current"` | `null` |
| 89 | fixtures.example_candidates | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 90 | fixtures.example_candidates | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts", "src/data/timeline/__tests__/currentResearch.test.tsx"]` | `null` |
| 91 | fixtures.example_candidates | imports | missing_in_shadow | `["@current/fixtures/example_candidates.json"]` | `null` |
| 92 | flu_historical_events@0.4 | key | representation_difference | `"flu_historical_events@0.4"` | `"flu_historical_events (label=v0_4)"` |
| 93 | flu_historical_events@0.4 | alias | missing_in_shadow | `"@current"` | `null` |
| 94 | flu_historical_events@0.4 | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 95 | flu_historical_events@0.4 | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 96 | flu_historical_events@0.4 | imports | missing_in_shadow | `["@current/flu_historical_events_v0_4.json"]` | `null` |
| 97 | flu_historical_events@0.7 | key | representation_difference | `"flu_historical_events@0.7"` | `"flu_historical_events (label=v0_7)"` |
| 98 | flu_historical_events@0.7 | alias | missing_in_shadow | `"@current"` | `null` |
| 99 | flu_historical_events@0.7 | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 100 | flu_historical_events@0.7 | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 101 | flu_historical_events@0.7 | imports | missing_in_shadow | `["@current/flu_historical_events_v0_7.json"]` | `null` |
| 102 | forward_observation | alias | missing_in_shadow | `"@current"` | `null` |
| 103 | forward_observation | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 104 | forward_observation | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 105 | forward_observation | imports | missing_in_shadow | `["@current/forward_observation_v0_7.json"]` | `null` |
| 106 | frontier_board | alias | missing_in_shadow | `"@current"` | `null` |
| 107 | frontier_board | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 108 | frontier_board | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts", "src/workbench/__tests__/workbench.test.tsx"]` | `null` |
| 109 | frontier_board | imports | missing_in_shadow | `["@current/frontier_board_v0_2.json"]` | `null` |
| 110 | historical_event_maps_index | alias | missing_in_shadow | `"@current"` | `null` |
| 111 | historical_event_maps_index | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 112 | historical_event_maps_index | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 113 | historical_event_maps_index | imports | missing_in_shadow | `["@current/historical_event_maps_index.json"]` | `null` |
| 114 | historical_market_roles | alias | missing_in_shadow | `"@current"` | `null` |
| 115 | historical_market_roles | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 116 | historical_market_roles | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 117 | historical_market_roles | imports | missing_in_shadow | `["@current/historical_market_roles_v0_13.json"]` | `null` |
| 118 | index | alias | missing_in_shadow | `"@market"` | `null` |
| 119 | index | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 120 | index | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 121 | index | imports | missing_in_shadow | `["@market/index.json"]` | `null` |
| 122 | media_historical_events | alias | missing_in_shadow | `"@current"` | `null` |
| 123 | media_historical_events | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 124 | media_historical_events | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 125 | media_historical_events | imports | missing_in_shadow | `["@current/media_historical_events_v0_1.json"]` | `null` |
| 126 | narrative_annotations | alias | missing_in_shadow | `"@current"` | `null` |
| 127 | narrative_annotations | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 128 | narrative_annotations | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts", "src/data/timeline/__tests__/currentResearch.test.tsx"]` | `null` |
| 129 | narrative_annotations | imports | missing_in_shadow | `["@current/narrative_annotations.json"]` | `null` |
| 130 | new_theme_radar_v0_12_evidence | alias | missing_in_shadow | `"@current"` | `null` |
| 131 | new_theme_radar_v0_12_evidence | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 132 | new_theme_radar_v0_12_evidence | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 133 | new_theme_radar_v0_12_evidence | imports | missing_in_shadow | `["@current/new_theme_radar_v0_12_evidence.json"]` | `null` |
| 134 | new_theme_radar_v0_12_view | alias | missing_in_shadow | `"@current"` | `null` |
| 135 | new_theme_radar_v0_12_view | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 136 | new_theme_radar_v0_12_view | consumers | missing_in_shadow | `["src/components/NewThemeRadar/__tests__/newThemeRadar.test.tsx", "src/data/artifacts.generated.ts"]` | `null` |
| 137 | new_theme_radar_v0_12_view | imports | missing_in_shadow | `["@current/new_theme_radar_v0_12_view.json"]` | `null` |
| 138 | participant_evidence | alias | missing_in_shadow | `"@current"` | `null` |
| 139 | participant_evidence | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 140 | participant_evidence | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 141 | participant_evidence | imports | missing_in_shadow | `["@current/participant_evidence_v0_4.json"]` | `null` |
| 142 | pattern_discovery_summary | alias | missing_in_shadow | `"@current"` | `null` |
| 143 | pattern_discovery_summary | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 144 | pattern_discovery_summary | consumers | missing_in_shadow | `["src/components/ForwardObservation/__tests__/candidateTracking.test.tsx", "src/components/ForwardObservation/__tests__/discoveredPatternsLedger.test.tsx", "...` | `null` |
| 145 | pattern_discovery_summary | imports | missing_in_shadow | `["@current/pattern_discovery_summary_v0_1.json"]` | `null` |
| 146 | phase_declaration_log_v0_1_view | alias | missing_in_shadow | `"@current"` | `null` |
| 147 | phase_declaration_log_v0_1_view | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 148 | phase_declaration_log_v0_1_view | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts", "src/workbench/__tests__/workbench.test.tsx"]` | `null` |
| 149 | phase_declaration_log_v0_1_view | imports | missing_in_shadow | `["@current/phase_declaration_log_v0_1_view.json"]` | `null` |
| 150 | power_historical_events | alias | missing_in_shadow | `"@current"` | `null` |
| 151 | power_historical_events | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 152 | power_historical_events | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 153 | power_historical_events | imports | missing_in_shadow | `["@current/power_historical_events_v0_5.json"]` | `null` |
| 154 | resource_metal_historical_events | alias | missing_in_shadow | `"@current"` | `null` |
| 155 | resource_metal_historical_events | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 156 | resource_metal_historical_events | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 157 | resource_metal_historical_events | imports | missing_in_shadow | `["@current/resource_metal_historical_events_v0_3.json"]` | `null` |
| 158 | robotics_historical_events | alias | missing_in_shadow | `"@current"` | `null` |
| 159 | robotics_historical_events | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 160 | robotics_historical_events | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 161 | robotics_historical_events | imports | missing_in_shadow | `["@current/robotics_historical_events_v0_1.json"]` | `null` |
| 162 | semiconductor_ai_compute_historical_events | alias | missing_in_shadow | `"@current"` | `null` |
| 163 | semiconductor_ai_compute_historical_events | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 164 | semiconductor_ai_compute_historical_events | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 165 | semiconductor_ai_compute_historical_events | imports | missing_in_shadow | `["@current/semiconductor_ai_compute_historical_events_v0_6.json"]` | `null` |
| 166 | theme_discovery | alias | missing_in_shadow | `"@current"` | `null` |
| 167 | theme_discovery | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 168 | theme_discovery | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts", "src/workbench/__tests__/workbench.test.tsx"]` | `null` |
| 169 | theme_discovery | imports | missing_in_shadow | `["@current/theme_discovery_v0_1.json"]` | `null` |
| 170 | weekly_research | alias | missing_in_shadow | `"@current"` | `null` |
| 171 | weekly_research | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 172 | weekly_research | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts", "src/workbench/__tests__/workbench.test.tsx"]` | `null` |
| 173 | weekly_research | imports | missing_in_shadow | `["@current/weekly_research_v0_1.json"]` | `null` |
| 174 | workbench_eval_basis | alias | missing_in_shadow | `"@current"` | `null` |
| 175 | workbench_eval_basis | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 176 | workbench_eval_basis | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts", "src/workbench/__tests__/workbench.test.tsx"]` | `null` |
| 177 | workbench_eval_basis | imports | missing_in_shadow | `["@current/workbench_eval_basis_v0_1.json"]` | `null` |
| 178 | workbench_index | alias | missing_in_shadow | `"@current"` | `null` |
| 179 | workbench_index | declared_allowlisted | missing_in_shadow | `false` | `null` |
| 180 | workbench_index | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts", "src/workbench/__tests__/workbench.test.tsx"]` | `null` |
| 181 | workbench_index | imports | missing_in_shadow | `["@current/workbench_index_v0_1.json"]` | `null` |
| 182 | early_observation | alias | missing_in_shadow | `"@observation"` | `null` |
| 183 | early_observation | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 184 | early_observation | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 185 | early_observation | imports | missing_in_shadow | `["@observation/early_observation_v0_3.json"]` | `null` |
| 186 | historical_driver_canonicalization | alias | missing_in_shadow | `"@observation"` | `null` |
| 187 | historical_driver_canonicalization | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 188 | historical_driver_canonicalization | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts", "src/data/timeline/__tests__/historicalCase.test.tsx"]` | `null` |
| 189 | historical_driver_canonicalization | imports | missing_in_shadow | `["@observation/historical_driver_canonicalization_v0_1.json"]` | `null` |
| 190 | kline_confirmation | alias | missing_in_shadow | `"@observation"` | `null` |
| 191 | kline_confirmation | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 192 | kline_confirmation | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts"]` | `null` |
| 193 | kline_confirmation | imports | missing_in_shadow | `["@observation/kline_confirmation_v0_5.json"]` | `null` |
| 194 | structural_analogy_explanations | alias | missing_in_shadow | `"@observation"` | `null` |
| 195 | structural_analogy_explanations | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 196 | structural_analogy_explanations | consumers | missing_in_shadow | `["src/components/CurrentTimeLens/__tests__/LifecycleComparisonSection.test.tsx", "src/data/artifacts.generated.ts", "src/data/timeline/__tests__/releaseGateS...` | `null` |
| 197 | structural_analogy_explanations | imports | missing_in_shadow | `["@observation/structural_analogy_explanations_v0_15.json"]` | `null` |
| 198 | time_observation_patterns | alias | missing_in_shadow | `"@observation"` | `null` |
| 199 | time_observation_patterns | declared_allowlisted | missing_in_shadow | `true` | `null` |
| 200 | time_observation_patterns | consumers | missing_in_shadow | `["src/data/artifacts.generated.ts", "src/data/timeline/__tests__/timeObservationPatterns.test.tsx"]` | `null` |
| 201 | time_observation_patterns | imports | missing_in_shadow | `["@observation/time_observation_patterns_v0_2.json"]` | `null` |

## 4. vs artifact_family_baseline

- 旧表记录数：78；影子匹配记录：78；字段级差异：148

| # | record | field | kind | legacy | shadow |
|---|---|---|---|---|---|
| 1 | research/current::candidate_digest (candidate_digest_v0_19.json) | added_at | missing_in_shadow | `"2026-12-12"` | `null` |
| 2 | research/current::candidate_digest (candidate_digest_v0_19.json) | reason | missing_in_shadow | `"首屏结论卡需要每张卡一句话 `verdict`；v0_18 无此字段，按「已发布不得就地改写」新增 v0_19（不覆盖 v0_18）。verdict 只复述本卡已登记事实，见产物 verdict_rule。"` | `null` |
| 3 | research/current::candidate_digest (candidate_digest_v0_20.json) | added_at | missing_in_shadow | `"2026-12-12"` | `null` |
| 4 | research/current::candidate_digest (candidate_digest_v0_20.json) | reason | missing_in_shadow | `"`related_securities` 原读历史 campaign 的 securities 表，导致 5 个当前对象在首屏显示「标的映射未建立」，与 current_candidates.mapping_review_status 及 theme_market reference_stocks 不一致。v0...` | `null` |
| 5 | research/research/reports::peak_referent (peak_referent_v0_3.json) | added_at | missing_in_shadow | `"2026-12-13"` | `null` |
| 6 | research/research/reports::peak_referent (peak_referent_v0_3.json) | reason | missing_in_shadow | `"修正 C-2017-COMM-5G-SPECTRUM 的参照物 UNSPECIFIED → SECTOR_INDEX_HIGH：campaign research_notes 明确参照物为板块指数（非股价），end_date_basis 以 931079 复算峰值。其余 61 个对象与 v0_2 一致，不覆盖 ...` | `null` |
| 7 | research/research/reports::kline_confirmation (kline_confirmation_v0_3.json) | added_at | missing_in_shadow | `"2026-12-13"` | `null` |
| 8 | research/research/reports::kline_confirmation (kline_confirmation_v0_3.json) | reason | missing_in_shadow | `"同步该对象的 K 线证实状态 CONFIRMED → NOT_APPLICABLE：参照物是板块指数时 K 线不是合适的检验工具（AGENTS.md §5.1）。其余 61 个对象与 v0_2 一致，不覆盖 v0_2。"` | `null` |
| 9 | research/research/reports::peak_referent (peak_referent_v0_4.json) | added_at | missing_in_shadow | `"2026-12-13"` | `null` |
| 10 | research/research/reports::peak_referent (peak_referent_v0_4.json) | reason | missing_in_shadow | `"逐条复核 15 个「参照物非股价」对象并写复核账本（依据字段 + 逐字原文）；参照物取值全部成立、无一改值。另修正 C-2018-MEDIA-GAMELICENSE 的依据说明（原为派生器默认文案）。其余 61 个对象与 v0_3 一致，不覆盖 v0_3。"` | `null` |
| 11 | research/research/reports::kline_confirmation (kline_confirmation_v0_4.json) | added_at | missing_in_shadow | `"2026-12-13"` | `null` |
| 12 | research/research/reports::kline_confirmation (kline_confirmation_v0_4.json) | reason | missing_in_shadow | `"同类问题系统修正：15 个参照物为板块指数/政策事件/行业指标/商品价格/板块级异动、却被记 CONFIRMED 的对象改为 NOT_APPLICABLE（v0_2 的参照物门禁只在未同周时生效，v0_4 前置）。其余 47 个对象与 v0_3 一致，不覆盖 v0_3。"` | `null` |
| 13 | research/research/reports::early_observation (early_observation_v0_3.json) | added_at | missing_in_shadow | `"2026-12-13"` | `null` |
| 14 | research/research/reports::early_observation (early_observation_v0_3.json) | reason | missing_in_shadow | `"2026-12-13 六个 RC 升级为 Campaign，提前观察覆盖 62 → 68；检查点与 ex-ante 口径不变，无数据对象如实 NO_DATA。"` | `null` |
| 15 | research/research/reports::kline_alignment (kline_alignment_v0_3.json) | added_at | missing_in_shadow | `"2026-12-13"` | `null` |
| 16 | research/research/reports::kline_alignment (kline_alignment_v0_3.json) | reason | missing_in_shadow | `"同一轮升级，K 线对齐覆盖 62 → 68；价格口径（原始价 high）与阈值不变。"` | `null` |
| 17 | research/research/reports::kline_confirmation (kline_confirmation_v0_5.json) | added_at | missing_in_shadow | `"2026-12-13"` | `null` |
| 18 | research/research/reports::kline_confirmation (kline_confirmation_v0_5.json) | reason | missing_in_shadow | `"同一轮升级，K 线证实状态覆盖 62 → 68；门禁前置规则与 v0_4 一致；2 个旧对象因 market_daily 覆盖增加由 NO_DATA 变为可判定，已在 data_coverage_changes 列明。"` | `null` |
| 19 | research/research/reports::peak_referent (peak_referent_v0_5.json) | added_at | missing_in_shadow | `"2026-12-13"` | `null` |
| 20 | research/research/reports::peak_referent (peak_referent_v0_5.json) | reason | missing_in_shadow | `"为 6 个新 Campaign 补 peak 参照物（4 个 SECTOR_INDEX_HIGH / 2 个 SECURITY_HIGH），旧 62 个 referent 不变。"` | `null` |
| 21 | research/research/reports::structural_analogy_candidate_events (structural_analogy_candidate_events_v0_5.json) | added_at | missing_in_shadow | `"2026-12-13"` | `null` |
| 22 | research/research/reports::structural_analogy_candidate_events (structural_analogy_candidate_events_v0_5.json) | reason | missing_in_shadow | `"2026-12-03 快照上按同一派生口径重算候选事件；描述冻结继承 v0_4。"` | `null` |
| 23 | research/research/reports::structural_analogy_explanations (structural_analogy_explanations_v0_15.json) | added_at | missing_in_shadow | `"2026-12-13"` | `null` |
| 24 | research/research/reports::structural_analogy_explanations (structural_analogy_explanations_v0_15.json) | reason | missing_in_shadow | `"规则未变；历史宇宙 89 不变、组成由 62+27 变为 68+21（6 个 RC 升级、2 个军事 RC 退役），组合数 623。"` | `null` |
| 25 | research/research/reports::structural_analogy_research (structural_analogy_research_v0_15.json) | added_at | missing_in_shadow | `"2026-12-13"` | `null` |
| 26 | research/research/reports::structural_analogy_research (structural_analogy_research_v0_15.json) | reason | missing_in_shadow | `"与 explanations v0_15 同批生成的研究侧明细；规则未变。"` | `null` |
| 27 | research/current::new_theme_radar (new_theme_radar_v0_12.json) | added_at | missing_in_shadow | `"2026-12-24"` | `null` |
| 28 | research/current::new_theme_radar (new_theme_radar_v0_12.json) | reason | missing_in_shadow | `"Stage A 收尾第 1 条：new_theme_radar 按 V2（HS-2026-12-11）出新版本，不再冻结在 V1；以 v0_11 事件档案为底稿在 V2 上重算时点/行情/状态机，V2 缺失的 CPT_* 概念篮子观察逐条标 NOT_AVAILABLE_IN_VINTAGE（不用代理或今日成分补...` | `null` |
| 29 | exports::timeline_export | family | extra_in_shadow | `null` | `["timeline_export_v1.json"]` |
| 30 | research/archive/candidate_digest::candidate_digest | family | extra_in_shadow | `null` | `["candidate_digest_v0_1.json", "candidate_digest_v0_16.json", "candidate_digest_v0_2.json", "candidate_digest_v0_3.json", "candidate_digest_v0_4.json", "cand...` |
| 31 | research/archive/pattern_discovery::pattern_discovery | family | extra_in_shadow | `null` | `["pattern_discovery_v0_1.json", "pattern_discovery_v0_2.json", "pattern_discovery_v0_3.json", "pattern_discovery_v0_4.json", "pattern_discovery_v0_5.json", "...` |
| 32 | research/artifacts/board_theme_classification::ccb302fd22a851ea73c8057d62887edd84c24a2fe4c02fb36335dff3fe7dc360 | family | extra_in_shadow | `null` | `["ccb302fd22a851ea73c8057d62887edd84c24a2fe4c02fb36335dff3fe7dc360.json"]` |
| 33 | research/artifacts/month_theme_gantt::77f2e1a3ea530fda99a31e01e4ed660f40ecf903282e7d0c0370787eae4a3dbd | family | extra_in_shadow | `null` | `["77f2e1a3ea530fda99a31e01e4ed660f40ecf903282e7d0c0370787eae4a3dbd.json"]` |
| 34 | research/artifacts/row_confidence_candidate_digest::09e69172eb8fe18327487ccc50a778e40c08e308bbff2c32db3e1eaf369d5fb5 | family | extra_in_shadow | `null` | `["09e69172eb8fe18327487ccc50a778e40c08e308bbff2c32db3e1eaf369d5fb5.json"]` |
| 35 | research/artifacts/row_confidence_candidate_digest::8a283256f46fcd867bfab45aaf931eb3e964b9a6c3bff11c27c57a9ed2c3b034 | family | extra_in_shadow | `null` | `["8a283256f46fcd867bfab45aaf931eb3e964b9a6c3bff11c27c57a9ed2c3b034.json"]` |
| 36 | research/artifacts/row_confidence_early_observation::bdf83a1da6e31a77e828db0ccda08668cbb136012572c16040a9458ec3f11264 | family | extra_in_shadow | `null` | `["bdf83a1da6e31a77e828db0ccda08668cbb136012572c16040a9458ec3f11264.json"]` |
| 37 | research/artifacts/row_confidence_early_observation::d18ba219788711a7dc9f7b21a4141112e6a6fcceca68ef708af7692380f36912 | family | extra_in_shadow | `null` | `["d18ba219788711a7dc9f7b21a4141112e6a6fcceca68ef708af7692380f36912.json"]` |
| 38 | research/artifacts/row_confidence_kline_confirmation::bfb77f1687eff0969574f07f4be9b50de14cd38027e91097cdf39c2849357e6c | family | extra_in_shadow | `null` | `["bfb77f1687eff0969574f07f4be9b50de14cd38027e91097cdf39c2849357e6c.json"]` |
| 39 | research/artifacts/row_confidence_pattern_discovery_summary::f7bc1719012060b6c05f6e7441b491f39123a9348ca5425e14e0e4f7a184ca46 | family | extra_in_shadow | `null` | `["f7bc1719012060b6c05f6e7441b491f39123a9348ca5425e14e0e4f7a184ca46.json"]` |
| 40 | research/artifacts/row_confidence_structural_analogy_explanations::e9f056e7cd0a9c1299de48a99e70fafe07a7ee5c935ff4b8f290fc557e8950bd | family | extra_in_shadow | `null` | `["e9f056e7cd0a9c1299de48a99e70fafe07a7ee5c935ff4b8f290fc557e8950bd.json"]` |
| 41 | research/artifacts/row_confidence_theme_window::27e87d395d75aca96daac6aa660e069ac6bfa862be02e24b48f103889a0e84dc | family | extra_in_shadow | `null` | `["27e87d395d75aca96daac6aa660e069ac6bfa862be02e24b48f103889a0e84dc.json"]` |
| 42 | research/artifacts/row_confidence_theme_window_v2::9974c6a8b64e1abbc8178d965198c47948532dd4b76697e9184d32cf4a75fab3 | family | extra_in_shadow | `null` | `["9974c6a8b64e1abbc8178d965198c47948532dd4b76697e9184d32cf4a75fab3.json"]` |
| 43 | research/artifacts/row_confidence_timeline_export::5599437ca8aaba0de89dd0c6a5b8f054d60f708234c33722eec9cb84b52a377e | family | extra_in_shadow | `null` | `["5599437ca8aaba0de89dd0c6a5b8f054d60f708234c33722eec9cb84b52a377e.json"]` |
| 44 | research/artifacts/stage_d_drill_probe::12ef27f548e0b819ec6bd79a07e74c3b81e0e03ac1708176e165f28346cc93af | family | extra_in_shadow | `null` | `["12ef27f548e0b819ec6bd79a07e74c3b81e0e03ac1708176e165f28346cc93af.json"]` |
| 45 | research/artifacts/stage_d_drill_probe::6779eab936de91daab71aae798b6c2ac6900ebd4b240225af31e373908eaa692 | family | extra_in_shadow | `null` | `["6779eab936de91daab71aae798b6c2ac6900ebd4b240225af31e373908eaa692.json"]` |
| 46 | research/current::CF-2026-10-23-01 | family | extra_in_shadow | `null` | `["CF-2026-10-23-01.json"]` |
| 47 | research/current::CF-2026-11-05-01 | family | extra_in_shadow | `null` | `["CF-2026-11-05-01.json"]` |
| 48 | research/current::CL-2026-10-23-v0_1 | family | extra_in_shadow | `null` | `["CL-2026-10-23-v0_1.json"]` |
| 49 | research/current::CL-2026-10-23-v0_2 | family | extra_in_shadow | `null` | `["CL-2026-10-23-v0_2.json"]` |
| 50 | research/current::CL-2026-10-29-v0_2 | family | extra_in_shadow | `null` | `["CL-2026-10-29-v0_2.json"]` |
| 51 | research/current::CL-2026-10-30-v0_2 | family | extra_in_shadow | `null` | `["CL-2026-10-30-v0_2.json"]` |
| 52 | research/current::CL-2026-11-05-v0_2 | family | extra_in_shadow | `null` | `["CL-2026-11-05-v0_2.json"]` |
| 53 | research/current::CL-2026-11-06-v0_2 | family | extra_in_shadow | `null` | `["CL-2026-11-06-v0_2.json"]` |
| 54 | research/current::CL-2026-12-03-v0_2 | family | extra_in_shadow | `null` | `["CL-2026-12-03-v0_2.json"]` |
| 55 | research/current::FO-2026-10-23 | family | extra_in_shadow | `null` | `["FO-2026-10-23.json"]` |
| 56 | research/current::FO-2026-10-23-v0_2 | family | extra_in_shadow | `null` | `["FO-2026-10-23-v0_2.json"]` |
| 57 | research/current::FO-2026-10-23-v0_3 | family | extra_in_shadow | `null` | `["FO-2026-10-23-v0_3.json"]` |
| 58 | research/current::FO-2026-10-29-v0_3 | family | extra_in_shadow | `null` | `["FO-2026-10-29-v0_3.json"]` |
| 59 | research/current::FO-2026-10-30-v0_3 | family | extra_in_shadow | `null` | `["FO-2026-10-30-v0_3.json"]` |
| 60 | research/current::FO-2026-11-05-v0_3 | family | extra_in_shadow | `null` | `["FO-2026-11-05-v0_3.json"]` |
| 61 | research/current::FO-2026-12-03-v0_3 | family | extra_in_shadow | `null` | `["FO-2026-12-03-v0_3.json"]` |
| 62 | research/current::MS-2026-09-15-01 | family | extra_in_shadow | `null` | `["MS-2026-09-15-01.json"]` |
| 63 | research/current::MS-2026-10-06-01 | family | extra_in_shadow | `null` | `["MS-2026-10-06-01.json"]` |
| 64 | research/current::MS-2026-10-06-02 | family | extra_in_shadow | `null` | `["MS-2026-10-06-02.json"]` |
| 65 | research/current::MS-2026-10-06-03 | family | extra_in_shadow | `null` | `["MS-2026-10-06-03.json"]` |
| 66 | research/current::MS-2026-10-06-04 | family | extra_in_shadow | `null` | `["MS-2026-10-06-04.json"]` |
| 67 | research/current::MS-2026-10-06-05 | family | extra_in_shadow | `null` | `["MS-2026-10-06-05.json"]` |
| 68 | research/current::MS-2026-10-06-06 | family | extra_in_shadow | `null` | `["MS-2026-10-06-06.json"]` |
| 69 | research/current::MS-2026-10-06-07 | family | extra_in_shadow | `null` | `["MS-2026-10-06-07.json"]` |
| 70 | research/current::MS-2026-10-06-08 | family | extra_in_shadow | `null` | `["MS-2026-10-06-08.json"]` |
| 71 | research/current::MS-2026-10-06-09 | family | extra_in_shadow | `null` | `["MS-2026-10-06-09.json"]` |
| 72 | research/current::MS-2026-10-06-10 | family | extra_in_shadow | `null` | `["MS-2026-10-06-10.json"]` |
| 73 | research/current::MS-2026-10-11-01 | family | extra_in_shadow | `null` | `["MS-2026-10-11-01.json"]` |
| 74 | research/current::MS-2026-10-12-01 | family | extra_in_shadow | `null` | `["MS-2026-10-12-01.json"]` |
| 75 | research/current::MS-2026-10-13-01 | family | extra_in_shadow | `null` | `["MS-2026-10-13-01.json"]` |
| 76 | research/current::MS-2026-10-23-01 | family | extra_in_shadow | `null` | `["MS-2026-10-23-01.json"]` |
| 77 | research/current::README | family | extra_in_shadow | `null` | `["README.md"]` |
| 78 | research/current::archive_index | family | extra_in_shadow | `null` | `["archive_index.json"]` |
| 79 | research/current::current_candidates | family | extra_in_shadow | `null` | `["current_candidates.json"]` |
| 80 | research/current::current_candidates_2026-09-15 | family | extra_in_shadow | `null` | `["current_candidates_2026-09-15.json"]` |
| 81 | research/current::current_candidates_2026-10-08 | family | extra_in_shadow | `null` | `["current_candidates_2026-10-08.json"]` |
| 82 | research/current::current_candidates_2026-10-23 | family | extra_in_shadow | `null` | `["current_candidates_2026-10-23.json"]` |
| 83 | research/current::current_candidates_2026-12-03 | family | extra_in_shadow | `null` | `["current_candidates_2026-12-03.json"]` |
| 84 | research/current::current_candidates_2026-12-03_5ad372013355 | family | extra_in_shadow | `null` | `["current_candidates_2026-12-03_5ad372013355.json"]` |
| 85 | research/current::example_candidates | family | extra_in_shadow | `null` | `["example_candidates.json"]` |
| 86 | research/current::example_market_regime_draft | family | extra_in_shadow | `null` | `["example_market_regime_draft.json"]` |
| 87 | research/current::example_market_snapshot | family | extra_in_shadow | `null` | `["example_market_snapshot.json"]` |
| 88 | research/current::historical_event_maps_index | family | extra_in_shadow | `null` | `["historical_event_maps_index.json"]` |
| 89 | research/current::index | family | extra_in_shadow | `null` | `["index.json"]` |
| 90 | research/current::manifest | family | extra_in_shadow | `null` | `["manifest.json"]` |
| 91 | research/current::market_regime.schema | family | extra_in_shadow | `null` | `["market_regime.schema.json"]` |
| 92 | research/current::market_snapshot.schema | family | extra_in_shadow | `null` | `["market_snapshot.schema.json"]` |
| 93 | research/current::narrative_annotations | family | extra_in_shadow | `null` | `["narrative_annotations.json"]` |
| 94 | research/current::new_theme_radar_v0_10_evidence | family | extra_in_shadow | `null` | `["new_theme_radar_v0_10_evidence.json"]` |
| 95 | research/current::new_theme_radar_v0_10_view | family | extra_in_shadow | `null` | `["new_theme_radar_v0_10_view.json"]` |
| 96 | research/current::new_theme_radar_v0_11_evidence | family | extra_in_shadow | `null` | `["new_theme_radar_v0_11_evidence.json"]` |
| 97 | research/current::new_theme_radar_v0_11_view | family | extra_in_shadow | `null` | `["new_theme_radar_v0_11_view.json"]` |
| 98 | research/current::new_theme_radar_v0_12_evidence | family | extra_in_shadow | `null` | `["new_theme_radar_v0_12_evidence.json"]` |
| 99 | research/current::new_theme_radar_v0_12_view | family | extra_in_shadow | `null` | `["new_theme_radar_v0_12_view.json"]` |
| 100 | research/current::new_theme_radar_v0_6_evidence | family | extra_in_shadow | `null` | `["new_theme_radar_v0_6_evidence.json"]` |
| 101 | research/current::new_theme_radar_v0_6_view | family | extra_in_shadow | `null` | `["new_theme_radar_v0_6_view.json"]` |
| 102 | research/current::new_theme_radar_v0_7_evidence | family | extra_in_shadow | `null` | `["new_theme_radar_v0_7_evidence.json"]` |
| 103 | research/current::new_theme_radar_v0_7_view | family | extra_in_shadow | `null` | `["new_theme_radar_v0_7_view.json"]` |
| 104 | research/current::new_theme_radar_v0_8_evidence | family | extra_in_shadow | `null` | `["new_theme_radar_v0_8_evidence.json"]` |
| 105 | research/current::new_theme_radar_v0_8_view | family | extra_in_shadow | `null` | `["new_theme_radar_v0_8_view.json"]` |
| 106 | research/current::new_theme_radar_v0_9_evidence | family | extra_in_shadow | `null` | `["new_theme_radar_v0_9_evidence.json"]` |
| 107 | research/current::new_theme_radar_v0_9_view | family | extra_in_shadow | `null` | `["new_theme_radar_v0_9_view.json"]` |
| 108 | research/current::phase_declaration_log_v0_1_view | family | extra_in_shadow | `null` | `["phase_declaration_log_v0_1_view.json"]` |
| 109 | research/current::schema | family | extra_in_shadow | `null` | `["schema.json"]` |
| 110 | research/research/methodology::campaign_date_quality | family | extra_in_shadow | `null` | `["campaign_date_quality.md"]` |
| 111 | research/research/methodology::historical_campaign_validation | family | extra_in_shadow | `null` | `["historical_campaign_validation_v1.md"]` |
| 112 | research/research/methodology::macro_theme_primary_related | family | extra_in_shadow | `null` | `["macro_theme_primary_related_v0_1.md"]` |
| 113 | research/research/methodology::market_data_validation | family | extra_in_shadow | `null` | `["market_data_validation.md"]` |
| 114 | research/research/methodology::point_in_time | family | extra_in_shadow | `null` | `["point_in_time.md"]` |
| 115 | research/research/methodology::product_purpose_checkpoint | family | extra_in_shadow | `null` | `["product_purpose_checkpoint.md"]` |
| 116 | research/research/methodology::research_model | family | extra_in_shadow | `null` | `["research_model_v1_0.md"]` |
| 117 | research/research/methodology::rule_candidates | family | extra_in_shadow | `null` | `["rule_candidates_v1.md"]` |
| 118 | research/research/methodology::structural_analogy_rule_set | family | extra_in_shadow | `null` | `["structural_analogy_rule_set_v0_2.md", "structural_analogy_rule_set_v0_3.md"]` |
| 119 | research/research/methodology::theme_campaign_separation | family | extra_in_shadow | `null` | `["theme_campaign_separation_v1.md"]` |
| 120 | research/research/methodology::theme_lifecycle | family | extra_in_shadow | `null` | `["theme_lifecycle_v0_1.md", "theme_lifecycle_v0_2.md"]` |
| 121 | research/research/methodology::theme_lifecycle_schema | family | extra_in_shadow | `null` | `["theme_lifecycle_schema_v0_1.md"]` |
| 122 | research/research/methodology::timeline_export_contract | family | extra_in_shadow | `null` | `["timeline_export_contract_v1.md"]` |
| 123 | research/research/reports::FLU_BACKFILL_LIST | family | extra_in_shadow | `null` | `["FLU_BACKFILL_LIST_v0_1.md"]` |
| 124 | research/research/reports::FLU_WINDOW_BACKFILL_LIST | family | extra_in_shadow | `null` | `["FLU_WINDOW_BACKFILL_LIST_v0_1.md"]` |
| 125 | research/research/reports::Historical_Coverage_Audit | family | extra_in_shadow | `null` | `["Historical_Coverage_Audit_v0_1.md", "Historical_Coverage_Audit_v0_2.md"]` |
| 126 | research/research/reports::MULTITHEME_EVENT_MAP | family | extra_in_shadow | `null` | `["MULTITHEME_EVENT_MAP_v0_1.md", "MULTITHEME_EVENT_MAP_v0_2.md", "MULTITHEME_EVENT_MAP_v0_3.md"]` |
| 127 | research/research/reports::Medical_Health_Campaign_Boundary_Decision | family | extra_in_shadow | `null` | `["Medical_Health_Campaign_Boundary_Decision_v0_1.md"]` |
| 128 | research/research/reports::Medical_Health_Data_Entry_v0_1_Audit | family | extra_in_shadow | `null` | `["Medical_Health_Data_Entry_v0_1_Audit.md"]` |
| 129 | research/research/reports::README | family | extra_in_shadow | `null` | `["README.md"]` |
| 130 | research/research/reports::SEASONAL_BATCH_SCAN | family | extra_in_shadow | `null` | `["SEASONAL_BATCH_SCAN_v0_1.md"]` |
| 131 | research/research/reports::Seasonal_Observation_Pattern_Discovery | family | extra_in_shadow | `null` | `["Seasonal_Observation_Pattern_Discovery_v0_1.md"]` |
| 132 | research/research/reports::Structural_Analogy_Feasibility | family | extra_in_shadow | `null` | `["Structural_Analogy_Feasibility_v0_1.md", "Structural_Analogy_Feasibility_v0_2.md", "Structural_Analogy_Feasibility_v0_3.md"]` |
| 133 | research/research/reports::Structural_Analogy_Research | family | extra_in_shadow | `null` | `["Structural_Analogy_Research_v0_1.md", "Structural_Analogy_Research_v0_2.md"]` |
| 134 | research/research/reports::Structural_Analogy_Robustness | family | extra_in_shadow | `null` | `["Structural_Analogy_Robustness_v0_1.md"]` |
| 135 | research/research/reports::Structural_Analogy_Rule_Calibration | family | extra_in_shadow | `null` | `["Structural_Analogy_Rule_Calibration_v0_2.md"]` |
| 136 | research/research/reports::Time_Observation_Discovery | family | extra_in_shadow | `null` | `["Time_Observation_Discovery_v0_2.md", "Time_Observation_Discovery_v0_3.md", "Time_Observation_Discovery_v0_4.md", "Time_Observation_Discovery_v0_5.md"]` |
| 137 | research/research/reports::Time_Observation_Pattern_Integration | family | extra_in_shadow | `null` | `["Time_Observation_Pattern_Integration_v0_1.md"]` |
| 138 | research/research/reports::baseline_analysis | family | extra_in_shadow | `null` | `["baseline_analysis.json"]` |
| 139 | research/research/reports::candidate_ledger_refresh_2026-10-23 | family | extra_in_shadow | `null` | `["candidate_ledger_refresh_2026-10-23.json"]` |
| 140 | research/research/reports::candidate_ledger_refresh_2026-10-29 | family | extra_in_shadow | `null` | `["candidate_ledger_refresh_2026-10-29.json"]` |
| 141 | research/research/reports::candidate_ledger_refresh_2026-10-30 | family | extra_in_shadow | `null` | `["candidate_ledger_refresh_2026-10-30.json"]` |
| 142 | research/research/reports::candidate_ledger_refresh_2026-11-05 | family | extra_in_shadow | `null` | `["candidate_ledger_refresh_2026-11-05.json"]` |
| 143 | research/research/reports::data_fitness | family | extra_in_shadow | `null` | `["data_fitness.json"]` |
| 144 | research/research/reports::family_analysis | family | extra_in_shadow | `null` | `["family_analysis.json"]` |
| 145 | research/research/reports::market_fetch_v0_3_report | family | extra_in_shadow | `null` | `["market_fetch_v0_3_report.json"]` |
| 146 | research/research/reports::monthly_refresh_2026-10-08 | family | extra_in_shadow | `null` | `["monthly_refresh_2026-10-08.json"]` |
| 147 | research/research/reports::pattern_validation | family | extra_in_shadow | `null` | `["pattern_validation.json"]` |
| 148 | research/research/reports::statistics_results | family | extra_in_shadow | `null` | `["statistics_results.json"]` |

## 5. vs archive MANIFEST

- 旧表记录数：18；影子匹配记录：18；字段级差异：162

| # | record | field | kind | legacy | shadow |
|---|---|---|---|---|---|
| 1 | research/archive/candidate_digest/candidate_digest_v0_1.json | as_of | missing_in_shadow | `"20261023"` | `null` |
| 2 | research/archive/candidate_digest/candidate_digest_v0_1.json | generated_at | missing_in_shadow | `"2026-10-24T15:59:14"` | `null` |
| 3 | research/archive/candidate_digest/candidate_digest_v0_1.json | original_path | missing_in_shadow | `"research/current/candidate_digest_v0_1.json"` | `null` |
| 4 | research/archive/candidate_digest/candidate_digest_v0_1.json | superseded_by | missing_in_shadow | `"candidate_digest_v0_20.json"` | `null` |
| 5 | research/archive/candidate_digest/candidate_digest_v0_1.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 6 | research/archive/candidate_digest/candidate_digest_v0_1.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 7 | research/archive/candidate_digest/candidate_digest_v0_1.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 8 | research/archive/candidate_digest/candidate_digest_v0_1.json | reason | missing_in_shadow | `"工作树只保留现行版本 v0_18（AGENTS.md §4 指针）+ **6 个仍被声明为上游的旧版**。归档 v0_1–v0_8 / v0_16 的依据：src/、research/scripts（含 test_）、contracts、exports 无带引号引用，docs/ 无可复现命令，**且不被任何在库...` | `null` |
| 9 | research/archive/candidate_digest/candidate_digest_v0_1.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 10 | research/archive/candidate_digest/candidate_digest_v0_16.json | as_of | missing_in_shadow | `"2026-12-03"` | `null` |
| 11 | research/archive/candidate_digest/candidate_digest_v0_16.json | generated_at | missing_in_shadow | `"2026-12-03T23:49:35"` | `null` |
| 12 | research/archive/candidate_digest/candidate_digest_v0_16.json | original_path | missing_in_shadow | `"research/current/candidate_digest_v0_16.json"` | `null` |
| 13 | research/archive/candidate_digest/candidate_digest_v0_16.json | superseded_by | missing_in_shadow | `"candidate_digest_v0_20.json"` | `null` |
| 14 | research/archive/candidate_digest/candidate_digest_v0_16.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 15 | research/archive/candidate_digest/candidate_digest_v0_16.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 16 | research/archive/candidate_digest/candidate_digest_v0_16.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 17 | research/archive/candidate_digest/candidate_digest_v0_16.json | reason | missing_in_shadow | `"工作树只保留现行版本 v0_18（AGENTS.md §4 指针）+ **6 个仍被声明为上游的旧版**。归档 v0_1–v0_8 / v0_16 的依据：src/、research/scripts（含 test_）、contracts、exports 无带引号引用，docs/ 无可复现命令，**且不被任何在库...` | `null` |
| 18 | research/archive/candidate_digest/candidate_digest_v0_16.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 19 | research/archive/candidate_digest/candidate_digest_v0_2.json | as_of | missing_in_shadow | `"2026-10-23"` | `null` |
| 20 | research/archive/candidate_digest/candidate_digest_v0_2.json | generated_at | missing_in_shadow | `"2026-10-24T16:22:14"` | `null` |
| 21 | research/archive/candidate_digest/candidate_digest_v0_2.json | original_path | missing_in_shadow | `"research/current/candidate_digest_v0_2.json"` | `null` |
| 22 | research/archive/candidate_digest/candidate_digest_v0_2.json | superseded_by | missing_in_shadow | `"candidate_digest_v0_20.json"` | `null` |
| 23 | research/archive/candidate_digest/candidate_digest_v0_2.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 24 | research/archive/candidate_digest/candidate_digest_v0_2.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 25 | research/archive/candidate_digest/candidate_digest_v0_2.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 26 | research/archive/candidate_digest/candidate_digest_v0_2.json | reason | missing_in_shadow | `"工作树只保留现行版本 v0_18（AGENTS.md §4 指针）+ **6 个仍被声明为上游的旧版**。归档 v0_1–v0_8 / v0_16 的依据：src/、research/scripts（含 test_）、contracts、exports 无带引号引用，docs/ 无可复现命令，**且不被任何在库...` | `null` |
| 27 | research/archive/candidate_digest/candidate_digest_v0_2.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 28 | research/archive/candidate_digest/candidate_digest_v0_3.json | as_of | missing_in_shadow | `"2026-10-23"` | `null` |
| 29 | research/archive/candidate_digest/candidate_digest_v0_3.json | generated_at | missing_in_shadow | `"2026-10-24T16:44:18"` | `null` |
| 30 | research/archive/candidate_digest/candidate_digest_v0_3.json | original_path | missing_in_shadow | `"research/current/candidate_digest_v0_3.json"` | `null` |
| 31 | research/archive/candidate_digest/candidate_digest_v0_3.json | superseded_by | missing_in_shadow | `"candidate_digest_v0_20.json"` | `null` |
| 32 | research/archive/candidate_digest/candidate_digest_v0_3.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 33 | research/archive/candidate_digest/candidate_digest_v0_3.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 34 | research/archive/candidate_digest/candidate_digest_v0_3.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 35 | research/archive/candidate_digest/candidate_digest_v0_3.json | reason | missing_in_shadow | `"工作树只保留现行版本 v0_18（AGENTS.md §4 指针）+ **6 个仍被声明为上游的旧版**。归档 v0_1–v0_8 / v0_16 的依据：src/、research/scripts（含 test_）、contracts、exports 无带引号引用，docs/ 无可复现命令，**且不被任何在库...` | `null` |
| 36 | research/archive/candidate_digest/candidate_digest_v0_3.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 37 | research/archive/candidate_digest/candidate_digest_v0_4.json | as_of | missing_in_shadow | `"2026-10-23"` | `null` |
| 38 | research/archive/candidate_digest/candidate_digest_v0_4.json | generated_at | missing_in_shadow | `"2026-10-24T17:05:53"` | `null` |
| 39 | research/archive/candidate_digest/candidate_digest_v0_4.json | original_path | missing_in_shadow | `"research/current/candidate_digest_v0_4.json"` | `null` |
| 40 | research/archive/candidate_digest/candidate_digest_v0_4.json | superseded_by | missing_in_shadow | `"candidate_digest_v0_20.json"` | `null` |
| 41 | research/archive/candidate_digest/candidate_digest_v0_4.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 42 | research/archive/candidate_digest/candidate_digest_v0_4.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 43 | research/archive/candidate_digest/candidate_digest_v0_4.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 44 | research/archive/candidate_digest/candidate_digest_v0_4.json | reason | missing_in_shadow | `"工作树只保留现行版本 v0_18（AGENTS.md §4 指针）+ **6 个仍被声明为上游的旧版**。归档 v0_1–v0_8 / v0_16 的依据：src/、research/scripts（含 test_）、contracts、exports 无带引号引用，docs/ 无可复现命令，**且不被任何在库...` | `null` |
| 45 | research/archive/candidate_digest/candidate_digest_v0_4.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 46 | research/archive/candidate_digest/candidate_digest_v0_5.json | as_of | missing_in_shadow | `"2026-10-23"` | `null` |
| 47 | research/archive/candidate_digest/candidate_digest_v0_5.json | generated_at | missing_in_shadow | `"2026-10-24T19:51:06"` | `null` |
| 48 | research/archive/candidate_digest/candidate_digest_v0_5.json | original_path | missing_in_shadow | `"research/current/candidate_digest_v0_5.json"` | `null` |
| 49 | research/archive/candidate_digest/candidate_digest_v0_5.json | superseded_by | missing_in_shadow | `"candidate_digest_v0_20.json"` | `null` |
| 50 | research/archive/candidate_digest/candidate_digest_v0_5.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 51 | research/archive/candidate_digest/candidate_digest_v0_5.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 52 | research/archive/candidate_digest/candidate_digest_v0_5.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 53 | research/archive/candidate_digest/candidate_digest_v0_5.json | reason | missing_in_shadow | `"工作树只保留现行版本 v0_18（AGENTS.md §4 指针）+ **6 个仍被声明为上游的旧版**。归档 v0_1–v0_8 / v0_16 的依据：src/、research/scripts（含 test_）、contracts、exports 无带引号引用，docs/ 无可复现命令，**且不被任何在库...` | `null` |
| 54 | research/archive/candidate_digest/candidate_digest_v0_5.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 55 | research/archive/candidate_digest/candidate_digest_v0_6.json | as_of | missing_in_shadow | `"2026-10-23"` | `null` |
| 56 | research/archive/candidate_digest/candidate_digest_v0_6.json | generated_at | missing_in_shadow | `"2026-10-24T20:52:14"` | `null` |
| 57 | research/archive/candidate_digest/candidate_digest_v0_6.json | original_path | missing_in_shadow | `"research/current/candidate_digest_v0_6.json"` | `null` |
| 58 | research/archive/candidate_digest/candidate_digest_v0_6.json | superseded_by | missing_in_shadow | `"candidate_digest_v0_20.json"` | `null` |
| 59 | research/archive/candidate_digest/candidate_digest_v0_6.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 60 | research/archive/candidate_digest/candidate_digest_v0_6.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 61 | research/archive/candidate_digest/candidate_digest_v0_6.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 62 | research/archive/candidate_digest/candidate_digest_v0_6.json | reason | missing_in_shadow | `"工作树只保留现行版本 v0_18（AGENTS.md §4 指针）+ **6 个仍被声明为上游的旧版**。归档 v0_1–v0_8 / v0_16 的依据：src/、research/scripts（含 test_）、contracts、exports 无带引号引用，docs/ 无可复现命令，**且不被任何在库...` | `null` |
| 63 | research/archive/candidate_digest/candidate_digest_v0_6.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 64 | research/archive/candidate_digest/candidate_digest_v0_7.json | as_of | missing_in_shadow | `"2026-10-23"` | `null` |
| 65 | research/archive/candidate_digest/candidate_digest_v0_7.json | generated_at | missing_in_shadow | `"2026-10-24T23:37:41"` | `null` |
| 66 | research/archive/candidate_digest/candidate_digest_v0_7.json | original_path | missing_in_shadow | `"research/current/candidate_digest_v0_7.json"` | `null` |
| 67 | research/archive/candidate_digest/candidate_digest_v0_7.json | superseded_by | missing_in_shadow | `"candidate_digest_v0_20.json"` | `null` |
| 68 | research/archive/candidate_digest/candidate_digest_v0_7.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 69 | research/archive/candidate_digest/candidate_digest_v0_7.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 70 | research/archive/candidate_digest/candidate_digest_v0_7.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 71 | research/archive/candidate_digest/candidate_digest_v0_7.json | reason | missing_in_shadow | `"工作树只保留现行版本 v0_18（AGENTS.md §4 指针）+ **6 个仍被声明为上游的旧版**。归档 v0_1–v0_8 / v0_16 的依据：src/、research/scripts（含 test_）、contracts、exports 无带引号引用，docs/ 无可复现命令，**且不被任何在库...` | `null` |
| 72 | research/archive/candidate_digest/candidate_digest_v0_7.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 73 | research/archive/candidate_digest/candidate_digest_v0_8.json | as_of | missing_in_shadow | `"2026-10-23"` | `null` |
| 74 | research/archive/candidate_digest/candidate_digest_v0_8.json | generated_at | missing_in_shadow | `"2026-10-25T00:20:03"` | `null` |
| 75 | research/archive/candidate_digest/candidate_digest_v0_8.json | original_path | missing_in_shadow | `"research/current/candidate_digest_v0_8.json"` | `null` |
| 76 | research/archive/candidate_digest/candidate_digest_v0_8.json | superseded_by | missing_in_shadow | `"candidate_digest_v0_20.json"` | `null` |
| 77 | research/archive/candidate_digest/candidate_digest_v0_8.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 78 | research/archive/candidate_digest/candidate_digest_v0_8.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 79 | research/archive/candidate_digest/candidate_digest_v0_8.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 80 | research/archive/candidate_digest/candidate_digest_v0_8.json | reason | missing_in_shadow | `"工作树只保留现行版本 v0_18（AGENTS.md §4 指针）+ **6 个仍被声明为上游的旧版**。归档 v0_1–v0_8 / v0_16 的依据：src/、research/scripts（含 test_）、contracts、exports 无带引号引用，docs/ 无可复现命令，**且不被任何在库...` | `null` |
| 81 | research/archive/candidate_digest/candidate_digest_v0_8.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 82 | research/archive/pattern_discovery/pattern_discovery_v0_1.json | as_of | missing_in_shadow | `"2026-10-23"` | `null` |
| 83 | research/archive/pattern_discovery/pattern_discovery_v0_1.json | generated_at | missing_in_shadow | `"2026-10-23"` | `null` |
| 84 | research/archive/pattern_discovery/pattern_discovery_v0_1.json | original_path | missing_in_shadow | `"research/current/pattern_discovery_v0_1.json"` | `null` |
| 85 | research/archive/pattern_discovery/pattern_discovery_v0_1.json | superseded_by | missing_in_shadow | `"pattern_discovery_v0_15.json"` | `null` |
| 86 | research/archive/pattern_discovery/pattern_discovery_v0_1.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 87 | research/archive/pattern_discovery/pattern_discovery_v0_1.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 88 | research/archive/pattern_discovery/pattern_discovery_v0_1.json | referenced_by_test_scripts | missing_in_shadow | `["research/scripts/test_discover_seasonal_patterns_v0_5.py"]` | `null` |
| 89 | research/archive/pattern_discovery/pattern_discovery_v0_1.json | reason | missing_in_shadow | `"工作树只保留现行版本；v0_1–v0_9 未被 src/ 或非测试脚本引用。不删字节、不就地修改；需要时可从 research/archive/ 按 sha256 校验后恢复。v0_10/v0_11 仍留在 research/current，因为 docs/ 里有可复现命令引用。"` | `null` |
| 90 | research/archive/pattern_discovery/pattern_discovery_v0_1.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 91 | research/archive/pattern_discovery/pattern_discovery_v0_2.json | as_of | missing_in_shadow | `"2026-10-23"` | `null` |
| 92 | research/archive/pattern_discovery/pattern_discovery_v0_2.json | generated_at | missing_in_shadow | `"2026-10-23"` | `null` |
| 93 | research/archive/pattern_discovery/pattern_discovery_v0_2.json | original_path | missing_in_shadow | `"research/current/pattern_discovery_v0_2.json"` | `null` |
| 94 | research/archive/pattern_discovery/pattern_discovery_v0_2.json | superseded_by | missing_in_shadow | `"pattern_discovery_v0_15.json"` | `null` |
| 95 | research/archive/pattern_discovery/pattern_discovery_v0_2.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 96 | research/archive/pattern_discovery/pattern_discovery_v0_2.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 97 | research/archive/pattern_discovery/pattern_discovery_v0_2.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 98 | research/archive/pattern_discovery/pattern_discovery_v0_2.json | reason | missing_in_shadow | `"工作树只保留现行版本；v0_1–v0_9 未被 src/ 或非测试脚本引用。不删字节、不就地修改；需要时可从 research/archive/ 按 sha256 校验后恢复。v0_10/v0_11 仍留在 research/current，因为 docs/ 里有可复现命令引用。"` | `null` |
| 99 | research/archive/pattern_discovery/pattern_discovery_v0_2.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 100 | research/archive/pattern_discovery/pattern_discovery_v0_3.json | as_of | missing_in_shadow | `"2026-10-23"` | `null` |
| 101 | research/archive/pattern_discovery/pattern_discovery_v0_3.json | generated_at | missing_in_shadow | `"2026-10-23"` | `null` |
| 102 | research/archive/pattern_discovery/pattern_discovery_v0_3.json | original_path | missing_in_shadow | `"research/current/pattern_discovery_v0_3.json"` | `null` |
| 103 | research/archive/pattern_discovery/pattern_discovery_v0_3.json | superseded_by | missing_in_shadow | `"pattern_discovery_v0_15.json"` | `null` |
| 104 | research/archive/pattern_discovery/pattern_discovery_v0_3.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 105 | research/archive/pattern_discovery/pattern_discovery_v0_3.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 106 | research/archive/pattern_discovery/pattern_discovery_v0_3.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 107 | research/archive/pattern_discovery/pattern_discovery_v0_3.json | reason | missing_in_shadow | `"工作树只保留现行版本；v0_1–v0_9 未被 src/ 或非测试脚本引用。不删字节、不就地修改；需要时可从 research/archive/ 按 sha256 校验后恢复。v0_10/v0_11 仍留在 research/current，因为 docs/ 里有可复现命令引用。"` | `null` |
| 108 | research/archive/pattern_discovery/pattern_discovery_v0_3.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 109 | research/archive/pattern_discovery/pattern_discovery_v0_4.json | as_of | missing_in_shadow | `"2026-10-23"` | `null` |
| 110 | research/archive/pattern_discovery/pattern_discovery_v0_4.json | generated_at | missing_in_shadow | `"2026-10-23"` | `null` |
| 111 | research/archive/pattern_discovery/pattern_discovery_v0_4.json | original_path | missing_in_shadow | `"research/current/pattern_discovery_v0_4.json"` | `null` |
| 112 | research/archive/pattern_discovery/pattern_discovery_v0_4.json | superseded_by | missing_in_shadow | `"pattern_discovery_v0_15.json"` | `null` |
| 113 | research/archive/pattern_discovery/pattern_discovery_v0_4.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 114 | research/archive/pattern_discovery/pattern_discovery_v0_4.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 115 | research/archive/pattern_discovery/pattern_discovery_v0_4.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 116 | research/archive/pattern_discovery/pattern_discovery_v0_4.json | reason | missing_in_shadow | `"工作树只保留现行版本；v0_1–v0_9 未被 src/ 或非测试脚本引用。不删字节、不就地修改；需要时可从 research/archive/ 按 sha256 校验后恢复。v0_10/v0_11 仍留在 research/current，因为 docs/ 里有可复现命令引用。"` | `null` |
| 117 | research/archive/pattern_discovery/pattern_discovery_v0_4.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 118 | research/archive/pattern_discovery/pattern_discovery_v0_5.json | as_of | missing_in_shadow | `"20261023"` | `null` |
| 119 | research/archive/pattern_discovery/pattern_discovery_v0_5.json | generated_at | missing_in_shadow | `"2026-10-24T13:55:31"` | `null` |
| 120 | research/archive/pattern_discovery/pattern_discovery_v0_5.json | original_path | missing_in_shadow | `"research/current/pattern_discovery_v0_5.json"` | `null` |
| 121 | research/archive/pattern_discovery/pattern_discovery_v0_5.json | superseded_by | missing_in_shadow | `"pattern_discovery_v0_15.json"` | `null` |
| 122 | research/archive/pattern_discovery/pattern_discovery_v0_5.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 123 | research/archive/pattern_discovery/pattern_discovery_v0_5.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 124 | research/archive/pattern_discovery/pattern_discovery_v0_5.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 125 | research/archive/pattern_discovery/pattern_discovery_v0_5.json | reason | missing_in_shadow | `"工作树只保留现行版本；v0_1–v0_9 未被 src/ 或非测试脚本引用。不删字节、不就地修改；需要时可从 research/archive/ 按 sha256 校验后恢复。v0_10/v0_11 仍留在 research/current，因为 docs/ 里有可复现命令引用。"` | `null` |
| 126 | research/archive/pattern_discovery/pattern_discovery_v0_5.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 127 | research/archive/pattern_discovery/pattern_discovery_v0_6.json | as_of | missing_in_shadow | `"20261023"` | `null` |
| 128 | research/archive/pattern_discovery/pattern_discovery_v0_6.json | generated_at | missing_in_shadow | `"2026-10-24T14:28:57"` | `null` |
| 129 | research/archive/pattern_discovery/pattern_discovery_v0_6.json | original_path | missing_in_shadow | `"research/current/pattern_discovery_v0_6.json"` | `null` |
| 130 | research/archive/pattern_discovery/pattern_discovery_v0_6.json | superseded_by | missing_in_shadow | `"pattern_discovery_v0_15.json"` | `null` |
| 131 | research/archive/pattern_discovery/pattern_discovery_v0_6.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 132 | research/archive/pattern_discovery/pattern_discovery_v0_6.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 133 | research/archive/pattern_discovery/pattern_discovery_v0_6.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 134 | research/archive/pattern_discovery/pattern_discovery_v0_6.json | reason | missing_in_shadow | `"工作树只保留现行版本；v0_1–v0_9 未被 src/ 或非测试脚本引用。不删字节、不就地修改；需要时可从 research/archive/ 按 sha256 校验后恢复。v0_10/v0_11 仍留在 research/current，因为 docs/ 里有可复现命令引用。"` | `null` |
| 135 | research/archive/pattern_discovery/pattern_discovery_v0_6.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 136 | research/archive/pattern_discovery/pattern_discovery_v0_7.json | as_of | missing_in_shadow | `"20261023"` | `null` |
| 137 | research/archive/pattern_discovery/pattern_discovery_v0_7.json | generated_at | missing_in_shadow | `"2026-10-24T15:09:04"` | `null` |
| 138 | research/archive/pattern_discovery/pattern_discovery_v0_7.json | original_path | missing_in_shadow | `"research/current/pattern_discovery_v0_7.json"` | `null` |
| 139 | research/archive/pattern_discovery/pattern_discovery_v0_7.json | superseded_by | missing_in_shadow | `"pattern_discovery_v0_15.json"` | `null` |
| 140 | research/archive/pattern_discovery/pattern_discovery_v0_7.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 141 | research/archive/pattern_discovery/pattern_discovery_v0_7.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 142 | research/archive/pattern_discovery/pattern_discovery_v0_7.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 143 | research/archive/pattern_discovery/pattern_discovery_v0_7.json | reason | missing_in_shadow | `"工作树只保留现行版本；v0_1–v0_9 未被 src/ 或非测试脚本引用。不删字节、不就地修改；需要时可从 research/archive/ 按 sha256 校验后恢复。v0_10/v0_11 仍留在 research/current，因为 docs/ 里有可复现命令引用。"` | `null` |
| 144 | research/archive/pattern_discovery/pattern_discovery_v0_7.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 145 | research/archive/pattern_discovery/pattern_discovery_v0_8.json | as_of | missing_in_shadow | `"20261023"` | `null` |
| 146 | research/archive/pattern_discovery/pattern_discovery_v0_8.json | generated_at | missing_in_shadow | `"2026-10-24T23:37:36"` | `null` |
| 147 | research/archive/pattern_discovery/pattern_discovery_v0_8.json | original_path | missing_in_shadow | `"research/current/pattern_discovery_v0_8.json"` | `null` |
| 148 | research/archive/pattern_discovery/pattern_discovery_v0_8.json | superseded_by | missing_in_shadow | `"pattern_discovery_v0_15.json"` | `null` |
| 149 | research/archive/pattern_discovery/pattern_discovery_v0_8.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 150 | research/archive/pattern_discovery/pattern_discovery_v0_8.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 151 | research/archive/pattern_discovery/pattern_discovery_v0_8.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 152 | research/archive/pattern_discovery/pattern_discovery_v0_8.json | reason | missing_in_shadow | `"工作树只保留现行版本；v0_1–v0_9 未被 src/ 或非测试脚本引用。不删字节、不就地修改；需要时可从 research/archive/ 按 sha256 校验后恢复。v0_10/v0_11 仍留在 research/current，因为 docs/ 里有可复现命令引用。"` | `null` |
| 153 | research/archive/pattern_discovery/pattern_discovery_v0_8.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
| 154 | research/archive/pattern_discovery/pattern_discovery_v0_9.json | as_of | missing_in_shadow | `"20261023"` | `null` |
| 155 | research/archive/pattern_discovery/pattern_discovery_v0_9.json | generated_at | missing_in_shadow | `"2026-10-25T00:19:14"` | `null` |
| 156 | research/archive/pattern_discovery/pattern_discovery_v0_9.json | original_path | missing_in_shadow | `"research/current/pattern_discovery_v0_9.json"` | `null` |
| 157 | research/archive/pattern_discovery/pattern_discovery_v0_9.json | superseded_by | missing_in_shadow | `"pattern_discovery_v0_15.json"` | `null` |
| 158 | research/archive/pattern_discovery/pattern_discovery_v0_9.json | referenced_by_src | missing_in_shadow | `[]` | `null` |
| 159 | research/archive/pattern_discovery/pattern_discovery_v0_9.json | referenced_by_nontest_scripts | missing_in_shadow | `[]` | `null` |
| 160 | research/archive/pattern_discovery/pattern_discovery_v0_9.json | referenced_by_test_scripts | missing_in_shadow | `[]` | `null` |
| 161 | research/archive/pattern_discovery/pattern_discovery_v0_9.json | reason | missing_in_shadow | `"工作树只保留现行版本；v0_1–v0_9 未被 src/ 或非测试脚本引用。不删字节、不就地修改；需要时可从 research/archive/ 按 sha256 校验后恢复。v0_10/v0_11 仍留在 research/current，因为 docs/ 里有可复现命令引用。"` | `null` |
| 162 | research/archive/pattern_discovery/pattern_discovery_v0_9.json | status | missing_in_shadow | `"ARCHIVED"` | `null` |
