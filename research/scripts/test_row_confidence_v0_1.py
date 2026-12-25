#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_row_confidence_v0_1.py —— Stage B 行级可信度契约与提取器测试。"""
from __future__ import annotations

import json
import os
import sys
import unittest

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS_DIR)

import extract_row_confidence_v0_1 as mod  # noqa: E402


class RowConfidenceStageBTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = mod.load_json(mod.CONTRACT_PATH)
        cls.mapping = mod.load_json(mod.MAPPING_PATH)
        cls.built = mod.build_all()
        cls.current = cls.built["current"]

    def test_01_reconciliation_zero_mismatch(self):
        self.assertEqual(self.built["mismatches_total"], 0)
        self.assertEqual(self.current["summary"]["reconciliation_result"], "PASS")
        for aid, a in self.current["artifacts"].items():
            self.assertEqual(a["reconciliation"]["result"], "PASS", aid)
            self.assertGreater(a["reconciliation"]["fields_checked"], 0, aid)

    def test_02_source_artifacts_unchanged_vs_mapping(self):
        rows = {r["product_key"]: r for r in self.mapping["rows"]}
        for aid, rel in mod.ARTIFACT_ORDER:
            full = os.path.join(mod.ROOT, rel)
            self.assertEqual(mod.sha256_file(full), rows[aid]["sha256"], aid)

    def test_03_contract_fields_and_enums_on_every_row(self):
        enums = self.contract["enums"]
        total = 0
        for aid, a in self.current["artifacts"].items():
            for row in a["rows"]:
                total += 1
                for f in self.contract["row_required_fields"]:
                    self.assertIn(f, row, aid)
                self.assertIn(row["layer"], enums["layer"])
                self.assertNotEqual(row["layer"], "VALIDATED_MODEL")
                self.assertIn(row["verification"], enums["verification"])
                self.assertIn(row["denominator_status"], enums["denominator_status"])
                self.assertIn(row["confidence_status"], enums["confidence_status"])
                self.assertIn(row["reproducibility"], enums["reproducibility"])
                for nd in row["non_denominator_counts"]:
                    self.assertIn(nd["role"], enums["non_denominator_role"])
                if row["confidence_status"] == "UNKNOWN":
                    self.assertTrue(row["missing_reason"])
                    self.assertIn(row["missing_reason"],
                                  self.contract["missing_reason_codes"])
                    self.assertTrue(row["unknown_fields"] or row["payload_gaps"],
                                    "UNKNOWN 行必须逐条写明缺什么")
                else:
                    self.assertIsNone(row["missing_reason"])
                self.assertEqual(mod.validate_row_contract(row, self.contract), [])
        self.assertEqual(total, self.current["summary"]["rows_total"])

    def test_04_no_product_level_n_used_as_row_n(self):
        # 每个 artifact 的 row n 不得等于产物级总量
        for aid, a in self.current["artifacts"].items():
            payload_total = a["coverage"]["rows_in_payload"]
            for row in a["rows"]:
                if row["n"] is not None:
                    self.assertNotEqual(row["n"], payload_total,
                                        "%s 行 n 疑似用了产物级 n" % aid)

    def test_05_pattern_comparable_years_is_not_denominator(self):
        rows = self.current["artifacts"]["pattern_discovery_summary"]["rows"]
        self.assertEqual(len(rows), 6,
                         "pattern_discovery_summary 业务不变量：应覆盖 6 个板块窗口行")
        for row in rows:
            self.assertEqual(row["n"], row["comparable_n"])
            self.assertEqual(row["comparable_n"], row["conclusion"]["n_years"])
            nd = {x["field"]: x for x in row["non_denominator_counts"]}
            self.assertIn("ThemeAnnualRow.comparableYears", nd)
            self.assertEqual(nd["ThemeAnnualRow.comparableYears"]["role"],
                             "NOT_DENOMINATOR")
            self.assertIsNone(nd["ThemeAnnualRow.comparableYears"]["value"])
            self.assertIn("pit_eligible_years", nd)
            self.assertEqual(nd["pit_eligible_years"]["role"], "NOT_DENOMINATOR")
            self.assertIn("不得当作分母",
                          nd["ThemeAnnualRow.comparableYears"]["note"])
            fields = {u["field"] for u in row["unknown_fields"]}
            self.assertIn("exclusions", fields)
            self.assertIn("uncertainty", fields)
        gap = self.current["artifacts"]["pattern_discovery_summary"]["coverage"][
            "rows_missing_expected"]
        self.assertEqual(gap[0]["missing_count"], 10)

    def test_06_kline_state_semantics_and_unknown(self):
        a = self.current["artifacts"]["kline_confirmation"]
        rows = a["rows"]
        self.assertEqual(len(rows), 68,
                         "kline_confirmation 业务不变量：应覆盖 68 个 Campaign 对象")
        self.assertEqual(a["coverage"]["by_confidence_status"]["UNKNOWN"], 8)
        for row in rows:
            st = row["conclusion"]["confirmation"]
            if st == "NOT_APPLICABLE":
                self.assertEqual(row["denominator_status"], "NOT_APPLICABLE")
                self.assertIsNone(row["n"])
                self.assertIsNone(row["comparable_n"])
                cov = row["conclusion"]["coverage"]
                if cov["with_data"] < cov["securities"]:
                    self.assertEqual(row["confidence_status"], "PARTIAL")
                    self.assertTrue(row["payload_gaps"])
                else:
                    self.assertEqual(row["confidence_status"], "COMPLETE")
            elif st == "NO_DATA":
                self.assertEqual(row["confidence_status"], "UNKNOWN")
                self.assertEqual(row["missing_reason"], "NO_MARKET_DATA")
            elif st == "NO_PEAK_RECORDED":
                self.assertEqual(row["confidence_status"], "UNKNOWN")
                self.assertEqual(row["missing_reason"], "PEAK_DATE_NOT_RECORDED")
            else:
                self.assertEqual(row["confidence_status"], "COMPLETE")
                self.assertEqual(row["comparable_n"],
                                 row["conclusion"]["coverage"]["with_data"])

    def test_07_sa_insufficient_evidence_rows_unknown_with_dimension_gaps(self):
        rows = self.current["artifacts"]["structural_analogy_explanations"]["rows"]
        self.assertEqual(len(rows), 623,
                         "SA explanations 业务不变量：当前结构对象 × 历史对照 共 623 行")
        insufficient = [r for r in rows
                        if r["conclusion"]["structural_status"] == "INSUFFICIENT_EVIDENCE"]
        self.assertEqual(len(insufficient), 238,
                         "SA 业务不变量：INSUFFICIENT_EVIDENCE 应为 238 行")
        for row in insufficient:
            self.assertEqual(row["confidence_status"], "UNKNOWN")
            self.assertEqual(row["missing_reason"],
                             "STRUCTURAL_STATUS_INSUFFICIENT_EVIDENCE")
            self.assertTrue(row["payload_gaps"])
            self.assertTrue(row["conclusion"]["unknown_dimensions"])
        for row in rows:
            self.assertEqual(row["n"], 4)
            self.assertEqual(row["comparable_n"],
                             4 - len(row["conclusion"]["unknown_dimensions"]))
            self.assertEqual([e["id"] for e in row["exclusions"]],
                             row["conclusion"]["unknown_dimensions"])
            self.assertEqual(row["verification"], "UNKNOWN")

    def test_08_timeline_single_object_and_insufficient(self):
        rows = self.current["artifacts"]["timeline_export"]["rows"]
        self.assertEqual(len(rows), 89,
                         "timeline_export 业务不变量：89 个历史对象（68 Campaign + 21 RC）")
        self.assertEqual(sum(1 for r in rows
                             if r["row_key"]["kind"] == "timeline_campaign"), 68,
                         "timeline_export 业务不变量：Campaign 应为 68 个")
        self.assertEqual(sum(1 for r in rows
                             if r["row_key"]["kind"] == "timeline_research_candidate"),
                         21,
                         "timeline_export 业务不变量：Research Candidate 应为 21 个")
        for row in rows:
            self.assertEqual(row["n"], 1)
            self.assertIsNone(row["comparable_n"])
            self.assertEqual(row["denominator_status"], "NOT_APPLICABLE")
            self.assertEqual(row["verification"],
                             row["conclusion"]["research_status"])
        insufficient = [r for r in rows
                        if r["verification"] == "INSUFFICIENT"]
        self.assertEqual(len(insufficient), 14,
                         "timeline_export 业务不变量：INSUFFICIENT 对象应为 14 个")
        for row in insufficient:
            self.assertEqual(row["confidence_status"], "UNKNOWN")
            self.assertEqual(row["missing_reason"], "RESEARCH_STATUS_INSUFFICIENT")

    def test_09_early_observation_l1_denominator_and_l2_gaps(self):
        a = self.current["artifacts"]["early_observation"]
        rows = a["rows"]
        self.assertEqual(len(rows), 62,
                         "early_observation 业务不变量：应覆盖 62 个 Campaign 对象")
        self.assertEqual(a["coverage"]["by_confidence_status"]["UNKNOWN"], 0)
        for row in rows:
            self.assertEqual(row["n"], 6)
            self.assertEqual(row["comparable_n"], 6)
            self.assertIn("L1 市场层", row["denominator_definition"])
            self.assertIn("不含 L2", row["denominator_definition"])
        partial_rows = [r for r in rows
                        if r["conclusion"]["observation_status"] == "PARTIAL"]
        self.assertEqual(len(partial_rows), 8,
                         "early_observation 业务不变量：PARTIAL 应为 8 行")
        self.assertEqual(sum(len(r["payload_gaps"]) for r in rows), 13)
        missing = a["coverage"]["rows_missing_expected"][0]
        self.assertEqual(missing["missing_count"], 6)
        self.assertEqual(sorted(missing["ids"]), [
            "C-2017-PHARMA-REVIEW", "C-2017-RES-ALUMINUM",
            "C-2024-HIEQ-HUMANOID-MASS", "C-2025-MIL-PARADE-80",
            "C-2025-PHARMA-BDOUT", "C-2025-RES-COPPER",
        ])

    def test_10_deterministic_and_check_mode(self):
        built2 = mod.build_all()
        f1 = mod.expected_files(self.built)
        f2 = mod.expected_files(built2)
        self.assertEqual(sorted(f1.keys()), sorted(f2.keys()))
        for k in f1:
            self.assertEqual(f1[k], f2[k], k)
        self.assertEqual(mod.cmd_check(), 0)

    def test_11_no_published_artifact_or_src_modified_by_extractor(self):
        # 派生文件必须在 research/derived/ 下；不得写入 reports/current/exports
        for rel in mod.expected_files(self.built):
            self.assertTrue(rel.startswith("research/derived/"), rel)

    def test_12_candidate_digest_non_sampling_no_denominator(self):
        a = self.current["artifacts"]["candidate_digest"]
        rows = a["rows"]
        self.assertEqual(len(rows), 7,
                         "candidate_digest 业务不变量：当前候选卡片应为 7 行")
        self.assertEqual(a["coverage"]["by_confidence_status"],
                         {"COMPLETE": 6, "PARTIAL": 1, "UNKNOWN": 0})
        self.assertEqual(a["coverage"]["rows_in_payload"], 7)
        self.assertEqual(a["coverage"]["rows_missing_expected"], [])
        for row in rows:
            self.assertEqual(row["row_key"]["kind"], "candidate_digest_card")
            self.assertIsNone(row["n"])
            self.assertIsNone(row["comparable_n"])
            self.assertEqual(row["denominator_status"],
                             "NOT_APPLICABLE_NON_SAMPLING")
            self.assertIn("不是统计样本", row["denominator_definition"])
            self.assertIsNone(row["uncertainty"])
            self.assertEqual(row["exclusions"], [])
            nd = {x["field"]: x for x in row["non_denominator_counts"]}
            for f in ("evidence_count", "strong_evidence_count", "with_url_count"):
                self.assertIn(f, nd)
                self.assertEqual(nd[f]["role"], "NOT_DENOMINATOR")
                self.assertEqual(nd[f]["value"], row["conclusion"][f])
            c = row["conclusion"]
            for f in ("evidence_count", "strong_evidence_count", "with_url_count",
                      "related_securities_status", "sa_status",
                      "stage_review_age_days", "core_unknown_fields"):
                self.assertIn(f, c)
        consumer = [r for r in rows
                    if r["row_key"]["card_id"] == "CC-2026-CONSUMER-INFRA"][0]
        # 行级元数据齐全，但证据不足 + 无标的映射 / SA 不适用 / 无行情跟踪日 → PARTIAL（不是 UNKNOWN）
        self.assertEqual(consumer["confidence_status"], "PARTIAL")
        self.assertIsNone(consumer["missing_reason"])
        self.assertEqual(consumer["verification"], "INSUFFICIENT")
        gap_fields = {g["field"]: g["reason"] for g in consumer["payload_gaps"]}
        self.assertEqual(gap_fields["verdict.judgement"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(gap_fields["related_securities.status"], "NOT_MAPPED")
        self.assertEqual(gap_fields["sa_status.status"], "NOT_APPLICABLE")
        self.assertEqual(gap_fields["dates.tracking_as_of"], "NULL_IN_PAYLOAD")
        # 逐条与 payload 核对（不许推算/默认值）
        payload = mod.load_json(os.path.join(
            mod.ROOT, "research/current/candidate_digest_v0_20.json"))
        cards = {c["id"]: c for c in payload["cards"]
                 if c.get("kind") == "CURRENT_OBJECT"}
        for row in rows:
            c = cards[row["row_key"]["card_id"]]
            ev = c["evidence"]
            concl = row["conclusion"]
            self.assertEqual(concl["evidence_count"], len(ev))
            self.assertEqual(concl["strong_evidence_count"],
                             sum(1 for e in ev
                                 if e.get("evidence_strength") == "STRONG"))
            self.assertEqual(concl["with_url_count"],
                             sum(1 for e in ev if (e.get("source_url") or "")))
            self.assertEqual(concl["related_securities_status"],
                             c["related_securities"]["status"])
            self.assertEqual(concl["sa_status"], c["sa_status"]["status"])
            self.assertEqual(concl["core_unknown_fields"],
                             c["tracking"]["core_unknown_fields"])
            self.assertEqual(concl["stage_review_age_days"],
                             mod._date_diff_days(
                                 payload["as_of"],
                                 c["dates"]["stage_reviewed_at"]))
        self.assertGreater(a["reconciliation"]["fields_checked"], 0)

    def test_13_missing_payload_fields_are_null_in_payload_not_defaults(self):
        mapping_row = next(
            r for r in self.mapping["rows"]
            if r["product_key"] == "candidate_digest")
        ctx = {
            "artifact_id": "candidate_digest",
            "label": "v0_20",
            "sha256": mapping_row["sha256"],
            "path": "research/current/candidate_digest_v0_20.json",
            "vintage_id": mapping_row["vintage_id"],
            "vintage_state": mapping_row["vintage_state"],
            "reproducibility": "IRREPRODUCIBLE_FROZEN",
        }
        payload = {
            "artifact_version": "0.20",
            "as_of": None,
            "sections": {"current_objects": {"ids": ["CC-TEST"]}},
            "cards": [{
                "id": "CC-TEST",
                "kind": "CURRENT_OBJECT",
                "title": "测试对象（缺字段）",
                "verdict": {"judgement": "DESCRIPTIVE"},
                "tracking": {},
            }],
        }
        res = mod.extract_candidate_digest(payload, ctx, mapping_row)
        self.assertEqual(res["mismatches"], [])
        row = res["rows"][0]
        self.assertEqual(row["confidence_status"], "UNKNOWN")
        self.assertEqual(row["missing_reason"], "CORE_FIELDS_MISSING_IN_PAYLOAD")
        for f in ("evidence_count", "strong_evidence_count", "with_url_count",
                  "related_securities_status", "sa_status",
                  "stage_review_age_days", "core_unknown_fields"):
            self.assertIsNone(row["conclusion"][f], f)
        gaps = {g["field"]: g["reason"] for g in row["payload_gaps"]}
        for f in ("evidence", "related_securities.status", "sa_status.status",
                  "dates.stage_reviewed_at", "as_of",
                  "tracking.core_unknown_fields", "dates.tracking_as_of"):
            self.assertEqual(gaps.get(f), "NULL_IN_PAYLOAD", f)
        self.assertIsNone(row["n"])
        self.assertIsNone(row["comparable_n"])
        self.assertEqual(row["denominator_status"],
                         "NOT_APPLICABLE_NON_SAMPLING")


if __name__ == "__main__":
    unittest.main(verbosity=2)
