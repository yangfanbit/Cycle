# -*- coding: utf-8 -*-
"""test_vintage_governance.py —— Stage A vintage 契约 / 门禁分类 / 写前 pre-flight 测试。"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPTS))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import gate  # noqa: E402
import vintage_support as vs  # noqa: E402


def _run(script, *args):
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + list(args),
                       cwd=ROOT, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


class TestVintageContract(unittest.TestCase):
    def test_v1_lost_v2_available(self):
        v = vs.load_vintages()["vintages"]
        self.assertIn("HS-LEGACY-2026-12-03", v)
        self.assertEqual(v["HS-LEGACY-2026-12-03"]["availability"], "LOST_IRREPRODUCIBLE")
        self.assertIsNone(v["HS-LEGACY-2026-12-03"]["db_sha256"])
        self.assertIsNone(v["HS-LEGACY-2026-12-03"]["manifest_sha256"])
        self.assertIn("HS-2026-12-11", v)
        self.assertEqual(v["HS-2026-12-11"]["availability"], "AVAILABLE")
        self.assertEqual(len(v["HS-2026-12-11"]["db_sha256"]), 64)
        self.assertEqual(len(v["HS-2026-12-11"]["manifest_sha256"]), 64)

    def test_bindings_all_frozen_and_sha_match(self):
        doc = vs.load_bindings()
        self.assertGreaterEqual(len(doc["bindings"]), 40)
        for b in doc["bindings"]:
            self.assertEqual(b["vintage_id"], "HS-LEGACY-2026-12-03")
            self.assertEqual(b["binding_status"], "FROZEN_VINTAGE_LOST")
            p = os.path.join(ROOT, b["artifact"])
            self.assertTrue(os.path.isfile(p), b["artifact"])
            self.assertEqual(vs.sha256_file(p), b["sha256"])

    def test_sidecar_and_mapping_and_shadow_checks_green(self):
        for script, args in (
            ("build_vintage_sidecar_v0_1.py", ["--check"]),
            ("check_vintage_bindings.py", ["--check"]),
            ("build_vintage_mapping_v0_1.py", ["--check"]),
            ("build_shadow_ledger_v0_1.py", ["--check"]),
        ):
            rc, out, err = _run(script, *args)
            self.assertEqual(rc, 0, "%s rc=%s out=%s err=%s" % (script, rc, out, err))
            self.assertIn("PASS", out)


class TestArtifactEvaluation(unittest.TestCase):
    def test_bound_artifact_is_frozen(self):
        b = vs.load_bindings()["bindings"][0]
        verdict = vs.evaluate_artifact(os.path.join(ROOT, b["artifact"]))
        self.assertEqual(verdict["status"], vs.STATUS_FROZEN)
        self.assertEqual(vs.exit_code_for(verdict), 20)

    def test_new_unbound_artifact_is_red(self):
        base = os.path.join(ROOT, ".tmp")
        os.makedirs(base, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                         encoding="utf-8", dir=base) as fh:
            json.dump({"hello": "no_vintage"}, fh)
            tmp = fh.name
        try:
            verdict = vs.evaluate_artifact(tmp)
            self.assertEqual(verdict["status"], vs.STATUS_UNBOUND)
            self.assertEqual(vs.exit_code_for(verdict), 22)
        finally:
            os.remove(tmp)

    def test_new_embedded_data_vintage_ok(self):
        base = os.path.join(ROOT, ".tmp")
        os.makedirs(base, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                         encoding="utf-8", dir=base) as fh:
            json.dump({"data_vintage": {"vintage_id": "HS-2026-12-11"}}, fh)
            tmp = fh.name
        try:
            verdict = vs.evaluate_artifact(tmp)
            self.assertEqual(verdict["status"], vs.STATUS_OK)
            self.assertEqual(verdict["source"], "embedded_data_vintage")
        finally:
            os.remove(tmp)

    def test_scan_artifacts_flags_new_unbound_red_and_accepts_embedded(self):
        import check_vintage_bindings as cvb
        base = os.path.join(ROOT, ".tmp")
        os.makedirs(base, exist_ok=True)
        tmp = tempfile.mkdtemp(prefix="scan_", dir=base)
        old_root, old_dirs = vs.ROOT, vs.ARTIFACT_DIRS
        try:
            os.makedirs(os.path.join(tmp, "research", "current"))
            unbound = os.path.join(tmp, "research", "current", "new_thing_v0_1.json")
            with open(unbound, "w", encoding="utf-8") as fh:
                json.dump({"artifact_version": "0.1"}, fh)
            vs.ROOT = tmp
            vs.ARTIFACT_DIRS = ("research/current",)
            fails, _warns, counts = cvb.scan_artifacts()
            self.assertEqual(counts["unbound"], 1)
            self.assertTrue(any("VINTAGE_UNBOUND" in f and "new_thing_v0_1" in f
                                for f in fails), fails)
            # 补上内嵌 data_vintage 后不再判红（但仍不是旧表切换，只是新产物登记）
            with open(unbound, "w", encoding="utf-8") as fh:
                json.dump({"artifact_version": "0.1",
                           "data_vintage": {"vintage_id": "HS-2026-12-11"}}, fh)
            fails2, _w2, counts2 = cvb.scan_artifacts()
            self.assertEqual(fails2, [])
            self.assertEqual(counts2["embedded"], 1)
        finally:
            vs.ROOT, vs.ARTIFACT_DIRS = old_root, old_dirs
            shutil.rmtree(tmp, ignore_errors=True)

    def test_mapping_table_never_defaults_available(self):
        doc = vs.load_json(os.path.join(vs.CONTRACTS, "artifact_vintage_mapping_v0_1.json"))
        manifest = vs.load_json(os.path.join(vs.CONTRACTS, "consumption_manifest.json"))
        expected_keys = {a["key"] for a in manifest["artifacts"]}
        self.assertEqual(doc["row_count"], len(doc["rows"]))
        self.assertEqual(len(doc["rows"]), len(expected_keys))
        self.assertEqual({r["product_key"] for r in doc["rows"]}, expected_keys,
                         "映射表 key 集合必须与 consumption_manifest 逐一相等")
        for r in doc["rows"]:
            self.assertNotEqual(r["vintage_id"], "AVAILABLE")
            for k in ("product_key", "artifact_file", "reads_history_scan_db",
                      "indirect_sources", "vintage_id", "vintage_state", "ui_status"):
                self.assertIn(k, r)
            if r["product_key"].startswith("row_confidence_"):
                dv = (vs.load_json(os.path.join(vs.ROOT, r["artifact_file"]))
                      .get("data_vintage") or {})
                self.assertEqual(r["vintage_id"], dv.get("vintage_id"),
                                 "派生行 vintage 必须继承自 payload.data_vintage：%s"
                                 % r["product_key"])
                self.assertEqual(r["vintage_state"], dv.get("vintage_state"),
                                 "派生行 vintage_state 必须继承自 payload.data_vintage：%s"
                                 % r["product_key"])

    def test_theme_discovery_wrapper_restores_keyword_series_check(self):
        rc, out, err = _run("gate_theme_discovery_vintage.py", "--check")
        self.assertEqual(rc, 20, "rc=%s out=%s err=%s" % (rc, out, err))
        self.assertIn("已恢复检查：词表→库内序列存在性", out)
        self.assertIn("CPT_zjqrgn", out)
        self.assertIn("逐项 SKIP", out)
        self.assertIn("CPT_cxy", out)
        self.assertIn("CPT_gtdc", out)
        self.assertIn("上游逐字节复算 + 行情结构量", out)
        self.assertNotIn("行情复算与词表→库存在性跳过", out)

    def test_theme_discovery_wrapper_keyword_check_without_db(self):
        import gate_theme_discovery_vintage as gw
        mod = gw._load_module("theme_discovery_v0_1_test", "build_theme_discovery_v0_1.py")
        errs, by_v2, by_artifact, skip_cpt, skip_v2 = gw._keyword_series_checks(
            mod, os.path.join(ROOT, ".tmp", "__absent_history_scan__.db"))
        self.assertEqual(errs, [])
        self.assertEqual(by_v2, [])
        self.assertEqual([s for _, s in by_artifact], ["CPT_zjqrgn"])
        self.assertEqual(sorted(s for _, s in skip_cpt), ["CPT_cxy", "CPT_gtdc"])
        self.assertEqual(len(skip_v2), 12)

    def test_mapping_evidence_verdicts_for_two_former_unknown_rows(self):
        doc = vs.load_json(os.path.join(vs.CONTRACTS, "artifact_vintage_mapping_v0_1.json"))
        rows = {r["product_key"]: r for r in doc["rows"]}
        self.assertFalse([k for k, r in rows.items() if r["vintage_id"] == "UNKNOWN"])
        bp = rows["benchmark_parallel"]
        self.assertEqual(bp["vintage_id"], "HS-LEGACY-2026-12-03")
        self.assertEqual(bp["vintage_state"], "FROZEN_VINTAGE_LOST_EVIDENCED")
        self.assertEqual(bp["reads_history_scan_db"], "direct")
        self.assertTrue(bp["evidence"]["v1_frozen"])
        self.assertFalse(bp["evidence"]["v2_recomputable"])
        kc = rows["kline_confirmation"]
        self.assertEqual(kc["reads_history_scan_db"], "no")
        self.assertEqual(kc["vintage_state"], "REPRODUCIBLE_MARKET_DATA_SNAPSHOT")
        self.assertFalse(kc["evidence"]["depends_on_history_scan_vintage"])
        self.assertTrue(kc["evidence"]["reproducible_now"])
        self.assertIn("history_scan", kc["evidence"]["history_scan_mentions"])

    def test_shadow_seed_covers_baseline(self):
        seed = vs.load_json(os.path.join(ROOT, "research", "shadow_ledger",
                                         "ledger_seed_v0_1.json"))
        baseline = vs.load_baseline()["files"]
        seed_paths = {e["path"] for e in seed["entries"]}
        self.assertEqual(seed["entry_count"], len(seed["entries"]))
        # 历史基线（V1 既有产物）必须被影子全覆盖；新版本 V2 产物（内嵌 data_vintage）额外入账
        self.assertTrue(set(baseline) <= seed_paths)
        report = vs.load_json(os.path.join(ROOT, "research", "shadow_ledger",
                                           "diff_report_v0_1.json"))
        self.assertEqual(report["registry_file_coverage"]["uncovered"], [])

    def test_new_theme_radar_v0_12_embedded_v2_and_cpt_gaps(self):
        main = os.path.join(ROOT, "research", "current", "new_theme_radar_v0_12.json")
        for name in ("new_theme_radar_v0_12.json", "new_theme_radar_v0_12_view.json",
                     "new_theme_radar_v0_12_evidence.json"):
            v = vs.evaluate_artifact(os.path.join(ROOT, "research", "current", name))
            self.assertEqual(v["status"], vs.STATUS_OK, name)
            self.assertTrue(str(v.get("source")).startswith("embedded_data_vintage"), name)
            self.assertEqual(v["vintage_id"], "HS-2026-12-11", name)
        doc = vs.load_json(main)
        self.assertEqual(doc["data_vintage"]["vintage_id"], "HS-2026-12-11")
        self.assertEqual(doc["data_vintage"]["concept_basket_policy"], "ABSENT")
        vo = doc["vintage_observations"]
        self.assertGreaterEqual(vo["counts"]["not_available_in_vintage"], 1)
        self.assertEqual(vo["counts"]["computed_observations"]
                         + vo["counts"]["not_available_in_vintage"],
                         vo["counts"]["planned_observations"])
        missing = {(o["event_id"], o["board_series"]) for o in vo["observations_missing"]}
        seen = set()
        for e in doc["events"]:
            for m in e.get("markets") or []:
                if str(m.get("board_series") or "").startswith("CPT_"):
                    self.assertEqual(m["status"], "NOT_AVAILABLE_IN_VINTAGE")
                    self.assertIsNone(m.get("excess_pp"))
                    self.assertEqual(e["status"], "INSUFFICIENT")
                    seen.add((e["event_id"], m["board_series"]))
        self.assertEqual(seen, missing)
        self.assertTrue(missing)


class TestGateClassification(unittest.TestCase):
    def test_explicit_exit_codes_win_over_env_patterns(self):
        self.assertEqual(gate._classify(20, "history_scan.db missing"), "VINTAGE_FROZEN")
        self.assertEqual(gate._classify(21, "history_scan.db missing"), "VINTAGE_MISMATCH")
        self.assertEqual(gate._classify(22, "history_scan.db missing"), "VINTAGE_UNBOUND")
        self.assertEqual(gate._classify(1, "VINTAGE_FROZEN: x\nhistory_scan.db"),
                         "VINTAGE_FROZEN")
        self.assertEqual(gate._classify(1, "VINTAGE_MISMATCH: x\nhistory_scan.db"),
                         "VINTAGE_MISMATCH")
        self.assertEqual(gate._classify(1, "history_scan.db not found"), "ENV_MISSING")

    def test_frozen_gates_exit_20_and_do_not_say_pass(self):
        # 仍冻结在 V1 的四道门禁（new_theme_radar 已按 V2 出 v0_12，见下一个用例）
        cmds = [
            ("discover_seasonal_patterns_v0_5.py", "--check"),
            ("build_candidate_ledger_v0_2.py", "--check"),
            ("build_historical_replay_v0_3.py", "--check"),
            ("gate_theme_discovery_vintage.py", "--check"),
        ]
        for script, arg in cmds:
            rc, out, err = _run(script, arg)
            self.assertEqual(rc, vs.EXIT_VINTAGE_FROZEN,
                             "%s rc=%s out=%s err=%s" % (script, rc, out, err))
            self.assertIn("VINTAGE_FROZEN", out)
            self.assertNotIn("PASS", out, script)

    def test_new_theme_radar_gate_passes_on_v2_version(self):
        rc, out, err = _run("gate_new_theme_radar_vintage.py", "--check")
        self.assertEqual(rc, 0, "out=%s err=%s" % (out, err))
        self.assertIn("PASS", out)
        self.assertIn("new_theme_radar_v0_12.json", out)
        self.assertNotIn("VINTAGE_FROZEN", out)


class TestPreflight(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.mkdtemp()
        self._vpath, self._bpath, self._basepath = (
            vs.VINTAGES_PATH, vs.BINDINGS_PATH, vs.BASELINE_PATH)
        self.vpath = os.path.join(self._tmpdir, "data_vintages.json")
        vs.VINTAGES_PATH = self.vpath
        vs.BINDINGS_PATH = os.path.join(self._tmpdir, "bindings.json")
        vs.BASELINE_PATH = os.path.join(self._tmpdir, "baseline.json")

    def tearDown(self):
        vs.VINTAGES_PATH, vs.BINDINGS_PATH, vs.BASELINE_PATH = (
            self._vpath, self._bpath, self._basepath)

    def _make_db(self, path, rows=1):
        con = sqlite3.connect(path)
        con.execute("create table scan_series(kind text,status text,rows int,"
                    "first_date text,last_date text)")
        con.execute("create table scan_daily(trade_date text)")
        for i in range(rows):
            con.execute("insert into scan_series values('stock','OK',1,'2020-01-01',"
                        "'2020-01-02')")
            con.execute("insert into scan_daily values('2020-01-02')")
        con.commit()
        con.close()

    def _register(self, path, vid="TEST-VINTAGE", availability="AVAILABLE"):
        fp = vs.db_fingerprint(path, with_file_sha=True)
        with open(self.vpath, "w", encoding="utf-8") as fh:
            json.dump({"vintages": {vid: {
                "vintage_id": vid, "availability": availability,
                "db_sha256": fp["file_sha256"],
                "manifest_sha256": fp["manifest_sha256"],
                "backup_location": None, "verified_at": None,
            }}}, fh)

    def test_missing_db_allowed(self):
        r = vs.guard_db_write(os.path.join(self._tmpdir, "nope.db"))
        self.assertTrue(r["allowed"])

    def test_unregistered_existing_db_refused(self):
        db = os.path.join(self._tmpdir, "unreg.db")
        self._make_db(db)
        with open(self.vpath, "w", encoding="utf-8") as fh:
            json.dump({"vintages": {}}, fh)
        with self.assertRaises(vs.PreflightRefused):
            vs.guard_db_write(db)
        with self.assertRaises(vs.PreflightRefused):
            vs.guard_db_write(db, force_after_snapshot=True)

    def test_registered_available_allowed(self):
        db = os.path.join(self._tmpdir, "reg.db")
        self._make_db(db)
        self._register(db)
        self.assertTrue(vs.guard_db_write(db)["allowed"])

    def test_local_only_without_backup_becomes_at_risk(self):
        db = os.path.join(self._tmpdir, "local.db")
        self._make_db(db)
        self._register(db, availability="LOCAL_ONLY")
        with self.assertRaises(vs.PreflightRefused):
            vs.guard_db_write(db)


if __name__ == "__main__":
    unittest.main(verbosity=2)
