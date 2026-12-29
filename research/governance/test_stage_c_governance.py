# -*- coding: utf-8 -*-
"""Stage C 等价夹具 + 治理回归测试。

覆盖：
1. 等价夹具（字段级，不是数量级）：
   - 消费 key（集合由 consumption_manifest.json 推导）：账本投影 vs manifest（含 2 个已登记的
     version 表示差异：manifest null vs payload 内嵌 current_candidates_version）；
   - 旧 POINTERS / family baseline 已于 Stage D 退役：断言文件不存在，并核对账本投影
     与生成视图（pointers_compat / registry current）一致；
   - 18 条 archive 记录：账本 vs research/archive/MANIFEST.json 逐字段；
   - CHAIN 14 节点覆盖报告（未覆盖如实标 UNKNOWN / FROZEN_SKIP）。
2. 沙盒发布链路：traced_run 捕获实读 → publish（claims_ref / observed）→
   ALIAS_SET 切换 → 回滚 → ARTIFACT_RETRACTED → 重生成。
3. G1：inputs_declared ⊆ inputs_observed；G4：legacy 过期判红。
4. G0：新 payload 禁止旧治理字段 / CRLF 拒绝。
5. 直连禁止：非测试文件直连判红；`src/**/__tests__/` 按路径规则豁免并自动列出。
6. B1/B4：`(artifact_id, alias)` 双版本并存、事件 ≤8KB、LF/无 BOM、state checkpoint。

运行：
  python research/governance/test_stage_c_governance.py
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
if GOV_DIR not in sys.path:
    sys.path.insert(0, GOV_DIR)
import ledger as L  # noqa: E402
import build_registry as BR  # noqa: E402
import publish as PUB  # noqa: E402
import seed_ledger as S  # noqa: E402
import check_consumption_boundary as CB  # noqa: E402
import chain_coverage as CC  # noqa: E402
import check_ledger_gates as CLG  # noqa: E402
import traced_run as TR  # noqa: E402
import run_builder as RB  # noqa: E402

REPO = L.DEFAULT_ROOT


def _load(rel):
    return L.load_json(os.path.join(REPO, rel))


def _proj():
    return L.replay(L.load_events(REPO))


class EquivalenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proj = _proj()
        cls.cmap = _load(L.CONSUMPTION_MAP_REL)
        cls.manifest = _load("contracts/consumption_manifest.json")
        cls.pointers_compat = _load(L.POINTERS_COMPAT_REL)
        cls.generated_ts = _read_text(os.path.join(REPO, L.GENERATED_TS_REL))

    def test_01_consumption_map_field_level_equivalence(self):
        row_list = self.cmap["rows"]
        rows = {r["key"]: r for r in row_list}
        manifest_arts = {a["key"]: a for a in self.manifest["artifacts"]}
        self.assertEqual(len(row_list), len(rows), "consumption_map 存在重复 key")
        self.assertEqual(len(row_list), len(manifest_arts),
                         "consumption_map 行数应与 consumption_manifest key 数相等")
        self.assertEqual(set(rows), set(manifest_arts))
        rep_diffs = []
        disk_files = set()
        for key, man in manifest_arts.items():
            row = rows[key]
            res = L.resolve_alias(self.proj, row["artifact_id"], row["alias"])
            self.assertIsNotNone(res, "消费映射无法解析：%s" % key)
            # 逐字段
            self.assertEqual(res["path"], man["file"], "file 不一致：%s" % key)
            self.assertEqual(res["sha256"], man["sha256"], "sha256 不一致：%s" % key)
            self.assertEqual(res["version"].get("family"), man["family"],
                             "family 不一致：%s" % key)
            self.assertEqual(row["source_file"], man["file"])
            self.assertEqual(row["sha256"], man["sha256"])
            # 回磁盘重算 sha（双向：账本投影 ↔ 磁盘文件）
            fp = os.path.join(REPO, row["source_file"])
            self.assertTrue(os.path.isfile(fp), "消费 key 文件不存在：%s" % key)
            disk_sha = L.sha256_file(fp)
            self.assertEqual(disk_sha, res["sha256"],
                             "磁盘 sha 与账本投影不一致：%s" % key)
            self.assertEqual(disk_sha, row["sha256"],
                             "磁盘 sha 与迁移映射不一致：%s" % key)
            self.assertEqual(disk_sha, man["sha256"],
                             "磁盘 sha 与消费清单不一致：%s" % key)
            disk_files.add(row["source_file"])
            # 导出名与 manifest imports 对齐
            spec = BR.ts_specifier(res["path"])
            self.assertIn("'%s'" % spec, self.generated_ts)
            self.assertIn(man["imports"][0], self.generated_ts)
            # version：字段级比较，允许 Stage A 已登记的 2 个表示差异
            emb = res["version"].get("embedded_version")
            if man["version"] != emb:
                rep_diffs.append((key, man["version"], emb))
            # consumers：只允许访问层 + 测试文件
            for c in man.get("consumers") or []:
                allowed = c == L.GENERATED_TS_REL or \
                    "/__tests__/" in c or c.endswith(".test.ts") or c.endswith(".test.tsx")
                self.assertTrue(allowed, "非法 consumer：%s → %s" % (key, c))
            self.assertTrue(any(c == L.GENERATED_TS_REL
                                for c in man.get("consumers") or []),
                            "消费清单缺访问层 consumer：%s" % key)
        self.assertEqual(
            sorted(rep_diffs),
            [("current_candidates", None, {"field": "current_candidates_version", "value": "1.2"}),
             ("fixtures.example_candidates", None,
              {"field": "current_candidates_version", "value": "1.0"})],
            "version 表示差异超出 Stage A 已登记范围")
        # 反向：消费清单/映射里登记的每个产物文件都在磁盘集合中（数量由 manifest 推导）
        self.assertEqual(len(disk_files), len(manifest_arts))
        self.assertEqual(disk_files, {a["file"] for a in manifest_arts.values()})
        self.assertEqual(disk_files, {r["source_file"] for r in self.cmap["rows"]})

    def test_02_retired_legacy_tables_absent_and_pointers_from_ledger(self):
        # Stage D：五张旧表退役后不得复活
        for rel in ("research/current/POINTERS.json",
                    "contracts/consumption_registrations.json",
                    "contracts/consumption_baseline.json",
                    "contracts/consumption_legacy_allowlist.json",
                    "contracts/artifact_family_baseline.json"):
            self.assertFalse(os.path.exists(os.path.join(REPO, rel)),
                             "已退役旧表仍存在：%s" % rel)
        # pointers_compat 的每个指针都必须能解析到账本现行版本
        for key, entry in self.pointers_compat["pointers"].items():
            self.assertEqual(entry["status"], "CURRENT")
            fp = os.path.join(REPO, entry["file"])
            self.assertTrue(os.path.isfile(fp), "指针文件不存在：%s → %s" % (key, entry["file"]))
        self.assertEqual(self.pointers_compat["_meta"]["governance_flag"],
                         "DRAFT_CONSUMED")
        self.assertEqual(self.pointers_compat["_meta"]["resolved_snapshot_status"], "DRAFT")
        self.assertEqual(self.pointers_compat["_meta"]["status"], "GENERATED_COMPAT_VIEW")

    def test_03_family_projection_has_no_duplicate_current(self):
        # 旧 family baseline 退役后，「一 artifact 一 current」由账本别名约束
        for aid, art in self.proj["artifacts"].items():
            cur = [a for a in art.get("aliases", {}) if a == "current"]
            self.assertLessEqual(len(cur), 1, "artifact 出现多个 current 别名：%s" % aid)
            if cur:
                label = art["aliases"]["current"]["label"]
                self.assertIn(label, art["versions"], "%s current 指向不存在版本" % aid)
        # 账本投影的消费 key 全部解析到磁盘上存在的现行版本
        for row in self.cmap["rows"]:
            res = L.resolve_alias(self.proj, row["artifact_id"], row["alias"])
            self.assertIsNotNone(res)
            self.assertTrue(os.path.isfile(os.path.join(REPO, res["path"])))

    def test_08_ledger_versions_disk_sha_bidirectional(self):
        versions = []
        for aid, art in self.proj["artifacts"].items():
            for label, v in art["versions"].items():
                versions.append((aid, label, v))
        seed_versions = [x for x in versions if x[2].get("status") == "LEGACY_IMPORTED"]
        self.assertEqual(len(seed_versions), 386)
        paths = [v["path"] for _aid, _label, v in versions]
        self.assertEqual(len(paths), len(set(paths)), "账本版本路径不唯一")
        # 正向：每个账本版本 → 磁盘文件存在且 sha/bytes 一致（含演练新增版本）
        for aid, label, v in versions:
            fp = os.path.join(REPO, v["path"])
            self.assertTrue(os.path.isfile(fp),
                            "账本版本文件不存在：%s@%s → %s" % (aid, label, v["path"]))
            self.assertEqual(L.sha256_file(fp), v["sha256"],
                             "账本版本磁盘 sha 不一致：%s@%s" % (aid, label))
            if v.get("bytes") is not None:
                self.assertEqual(os.path.getsize(fp), v["bytes"],
                                 "账本版本磁盘 bytes 不一致：%s@%s" % (aid, label))
        # 反向：旧产物目录下全部 .json/.md 产物文件 == 386 个 seed 账本版本路径
        roots = ("research/current", "research/research/reports",
                 "research/research/methodology", "research/archive", "exports")
        skip = {"research/archive/MANIFEST.json"}
        disk_artifacts = set()
        for root_rel in roots:
            base = os.path.join(REPO, root_rel)
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames[:] = [d for d in dirnames if d != "__pycache__"]
                for fn in filenames:
                    if not fn.endswith((".json", ".md")):
                        continue
                    rel = os.path.relpath(os.path.join(dirpath, fn), REPO).replace(os.sep, "/")
                    if rel in skip:
                        continue
                    disk_artifacts.add(rel)
        seed_by_path = {v["path"]: v for _aid, _label, v in seed_versions}
        self.assertEqual(disk_artifacts, set(seed_by_path),
                         "磁盘产物集合与 386 个账本 seed 版本路径不一致（双向）")
        for rel in sorted(disk_artifacts):
            self.assertEqual(L.sha256_file(os.path.join(REPO, rel)),
                             seed_by_path[rel]["sha256"],
                             "反向磁盘 sha 与账本不一致：%s" % rel)

    def test_04_archive_manifest_field_level_equivalence(self):
        manifest = _load("research/archive/MANIFEST.json")["entries"]
        by_path = {v["path"]: v for a in self.proj["artifacts"].values()
                   for v in a["versions"].values()}
        self.assertEqual(len(manifest), 18)
        for e in manifest:
            v = by_path.get(e["archived_path"])
            self.assertIsNotNone(v, "归档条目不在账本：%s" % e["archived_path"])
            self.assertEqual(v["sha256"], e["sha256"])
            self.assertEqual(v["bytes"], e["size_bytes"])
            self.assertEqual(v["family"], e["family"])
            self.assertEqual(v["label"], e["filename_version"])
            self.assertEqual((v.get("embedded_version") or {}).get("value"),
                             e["artifact_version"])

    def test_05_chain_coverage_report_14_nodes(self):
        report = _load(L.CHAIN_COVERAGE_REL)
        self.assertEqual(report["chain_node_count"], 14)
        self.assertEqual(len(report["nodes"]), 14)
        self.assertEqual(sum(report["status_counts"].values()), 14)
        for n in report["nodes"]:
            self.assertIn(n["status"], ("COVERED", "PARTIAL", "UNKNOWN",
                                        "NO_DECL", "INTERNAL_SKIP", "FROZEN_SKIP"))
        # 未覆盖节点如实保留，不删 CHAIN
        self.assertIn("candidate_ledger_v0_2.json", report["unknown_or_uncovered"])
        self.assertTrue(os.path.isfile(os.path.join(
            REPO, "research/scripts/check_derived_chain_v0_1.py")))

    def test_06_dual_version_adjudications(self):
        # flu：v0_7 current / v0_4 legacy（带 owner/reason/expires_on）
        art = self.proj["artifacts"]["flu_historical_events"]
        self.assertEqual(art["aliases"]["current"]["label"], "v0_7")
        leg = art["aliases"]["legacy:flu"]
        self.assertEqual(leg["label"], "v0_4")
        self.assertEqual(leg["owner"], "product")
        self.assertEqual(leg["expires_on"], "2027-03-31")
        self.assertTrue(leg["reason"])
        # new_theme_radar：current=v0_12（2026-12-25 用户裁决切版；v0_9 字节保留）
        for aid in ("new_theme_radar_view", "new_theme_radar_evidence"):
            a = self.proj["artifacts"][aid]
            self.assertEqual(a["aliases"]["current"]["label"], "v0_12")
            self.assertIn("v0_9", a["versions"])
            self.assertIn("v0_11", a["versions"])
            self.assertIn("v0_12", a["versions"])
            self.assertEqual(set(a["aliases"]), {"current"})
        v12 = self.proj["artifacts"]["new_theme_radar_view"]["versions"]["v0_12"]
        self.assertEqual(v12.get("vintage_id"), "HS-2026-12-11")
        self.assertEqual(v12.get("vintage_state"), "EMBEDDED")
        self.assertEqual((v12.get("embedded_version") or {}).get("value"), "0.12")

    def test_07_generated_ts_covers_all_manifest_imports(self):
        meta = json.loads(self.generated_ts.split("ARTIFACT_META = ", 1)[1]
                          .rsplit(" as const;", 1)[0])
        self.assertEqual(len(meta), len(self.manifest["artifacts"]))
        for a in self.manifest["artifacts"]:
            self.assertIn(a["key"], meta)
            self.assertIn(a["imports"][0], self.generated_ts)
        # legacy 双版本标记
        self.assertTrue(meta["flu_historical_events@0.4"]["legacy"])
        self.assertFalse(meta["flu_historical_events@0.7"]["legacy"])
        self.assertEqual(meta["index"]["governance_flag"], "DRAFT_CONSUMED")


class SandboxTests(unittest.TestCase):
    def _make_sandbox(self):
        os.makedirs(os.path.join(REPO, ".tmp"), exist_ok=True)
        base = tempfile.mkdtemp(prefix="stage_c_", dir=os.path.join(REPO, ".tmp"))
        shutil.copytree(os.path.join(REPO, "research/ledger/events"),
                        os.path.join(base, "research/ledger/events"))
        os.makedirs(os.path.join(base, "research/migrations"), exist_ok=True)
        cmap = _load(L.CONSUMPTION_MAP_REL)
        cmap["rows"].append({
            "key": "stage_c_probe", "artifact_id": "stage_c_probe",
            "alias": "current", "label": "v0_1", "owner": "test",
            "legacy": False, "source_file": "research/artifacts/stage_c_probe/",
            "family": "stage_c_probe", "sha256": None, "embedded_version": None,
            "export_name": "stageCProbe", "lazy_export_name": None,
            "extra_export_names": [], "reason": "sandbox test",
        })
        L.write_text_lf(os.path.join(base, L.CONSUMPTION_MAP_REL),
                        L.canonical_json(cmap))
        idx_src = os.path.join(REPO, "research/current/market_snapshots/index.json")
        idx_dst = os.path.join(base, "research/current/market_snapshots/index.json")
        os.makedirs(os.path.dirname(idx_dst), exist_ok=True)
        shutil.copy2(idx_src, idx_dst)
        exp_src = os.path.join(REPO, "exports/timeline_export_v1.json")
        exp_dst = os.path.join(base, "exports/timeline_export_v1.json")
        os.makedirs(os.path.dirname(exp_dst), exist_ok=True)
        shutil.copy2(exp_src, exp_dst)
        return base

    def _write_json(self, path, obj):
        L.write_text_lf(path, L.canonical_json(obj))

    def test_publish_traced_rollback_retract(self):
        sb = self._make_sandbox()
        try:
            base_seq = len(L.load_events(sb))
            # v0_1
            p1 = os.path.join(sb, "payload_v1.json")
            self._write_json(p1, {"probe": "v1"})
            a1 = os.path.join(sb, "annotation_v1.json")
            self._write_json(a1, {
                "annotation_version": "v0_1", "artifact_id": "stage_c_probe",
                "label": "v0_1", "owner": "test",
                "inputs_declared": [], "reproducibility": "FULL",
                "verification": "PROVISIONAL", "actor": "test:stage_c",
            })
            r1 = PUB.publish(sb, "stage_c_probe", "v0_1", p1, a1,
                             alias="current", ts="2026-12-25T00:00:01Z",
                             decided_at="2026-12-25")
            self.assertTrue(os.path.isfile(os.path.join(sb, r1["path"])))
            self.assertTrue(os.path.isfile(os.path.join(
                sb, "research/ledger/events/%06d-ARTIFACT_PUBLISHED.json" % (base_seq + 1))))
            self.assertTrue(os.path.isfile(os.path.join(
                sb, "research/ledger/events/%06d-ALIAS_SET.json" % (base_seq + 2))))
            ts1 = _read_text(os.path.join(sb, L.GENERATED_TS_REL))
            self.assertIn("stageCProbe", ts1)
            self.assertIn(r1["sha256"][:8], ts1)

            # traced_run 捕获实读 timeline_export
            builder_rel = "research/scripts/probe_builder.py"
            builder_abs = os.path.join(sb, builder_rel)
            os.makedirs(os.path.dirname(builder_abs), exist_ok=True)
            L.write_text_lf(builder_abs, (
                "import json, os\n"
                "root = os.environ['THREEC_GOVERNANCE_ROOT']\n"
                "p = os.path.join(root, 'exports', 'timeline_export_v1.json')\n"
                "with open(p, encoding='utf-8') as f:\n"
                "    json.load(f)\n"
                "print('builder-ok')\n"))
            proc = subprocess.run(
                [sys.executable, "-m", "research.governance.traced_run",
                 "--root", sb, "--out", ".tmp/observed.json", "--run-id", "test",
                 builder_rel],
                cwd=REPO, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            obs = _load_abs(os.path.join(sb, ".tmp/observed.json"))
            self.assertEqual(obs["exit_code"], 0)
            paths = [o["path"] for o in obs["observed_inputs"]]
            self.assertIn("exports/timeline_export_v1.json", paths)

            # v0_2（声明 timeline_export + observed + claims_ref）
            te_sha = L.sha256_file(os.path.join(sb, "exports/timeline_export_v1.json"))
            p2 = os.path.join(sb, "payload_v2.json")
            self._write_json(p2, {"probe": "v2"})
            a2 = os.path.join(sb, "annotation_v2.json")
            self._write_json(a2, {
                "annotation_version": "v0_1", "artifact_id": "stage_c_probe",
                "label": "v0_2", "owner": "test",
                "inputs_declared": [{"artifact_id": "timeline_export", "label": "v1",
                                     "sha256": te_sha, "role": "canonical"}],
                "inputs_observed_ref": ".tmp/observed.json",
                "reproducibility": "FULL", "verification": "PROVISIONAL",
                "builder": {"script": builder_rel},
                "claims": [{"id": "c-1", "text": "sandbox claim"}],
                "actor": "test:stage_c",
            })
            r2 = PUB.publish(sb, "stage_c_probe", "v0_2", p2, a2,
                             alias="current", ts="2026-12-25T00:00:02Z",
                             decided_at="2026-12-25")
            self.assertEqual(r2["observed_status"], "COLLECTED")
            ev2 = L.load_json(os.path.join(
                sb, "research/ledger/events/%06d-ARTIFACT_PUBLISHED.json" % (base_seq + 3)))
            self.assertNotIn("claims", ev2)
            self.assertTrue(ev2["claims_ref"])
            self.assertTrue(os.path.isfile(os.path.join(sb, ev2["claims_ref"])))
            ts2 = _read_text(os.path.join(sb, L.GENERATED_TS_REL))
            self.assertIn(r2["sha256"][:8], ts2)

            # 回滚：current v0_2 → v0_1
            from set_alias import append_alias
            evs = L.load_events(sb)
            proj = L.replay(evs)
            rec = append_alias(sb, proj, "stage_c_probe", "current", "v0_1",
                               "v0_2", "test:rollback", "2026-12-25",
                               "rollback drill", "rollback_drill",
                               ts="2026-12-25T00:00:03Z")
            outputs, info = BR.build_all(sb, full=False)
            for rel, text in outputs.items():
                L.write_text_lf(os.path.join(sb, rel), text)
            ts3 = _read_text(os.path.join(sb, L.GENERATED_TS_REL))
            self.assertIn(r1["sha256"][:8], ts3)
            self.assertNotIn(r2["sha256"][:8], ts3)
            cur = L.load_json(os.path.join(sb, L.CURRENT_REL))
            self.assertEqual(cur["artifacts"]["stage_c_probe"]["current"]["label"], "v0_1")
            self.assertEqual(cur["artifacts"]["stage_c_probe"]["versions"]["v0_2"]["status"],
                             "PUBLISHED")

            # 撤回 v0_2（当前别名已不在它上面）
            import retract as RET
            rc = RET.main(["--artifact", "stage_c_probe", "--label", "v0_2",
                           "--reason", "sandbox retract", "--decided-by", "test:stage_c",
                           "--root", sb, "--ts", "2026-12-25T00:00:04Z"])
            self.assertEqual(rc, 0)
            cur = L.load_json(os.path.join(sb, L.CURRENT_REL))
            self.assertEqual(cur["artifacts"]["stage_c_probe"]["versions"]["v0_2"]["status"],
                             "RETRACTED")
            # 撤回后 current 仍解析 v0_1
            proj2 = L.replay(L.load_events(sb))
            res = L.resolve_alias(proj2, "stage_c_probe", "current")
            self.assertEqual(res["label"], "v0_1")
        finally:
            shutil.rmtree(sb, ignore_errors=True)

    def test_publish_rejects_crlf_and_old_governance_fields(self):
        sb = self._make_sandbox()
        try:
            p = os.path.join(sb, "bad_crlf.json")
            with open(p, "wb") as fh:
                fh.write(b'{"x": 1}\r\n')
            a = os.path.join(sb, "ann.json")
            self._write_json(a, {
                "annotation_version": "v0_1", "artifact_id": "stage_c_probe",
                "label": "v0_1", "owner": "test", "inputs_declared": [],
                "reproducibility": "FULL", "verification": "UNKNOWN"})
            with self.assertRaises(L.LedgerError) as ctx:
                PUB.publish(sb, "stage_c_probe", "v0_1", p, a)
            self.assertIn("CRLF", str(ctx.exception))
            p2 = os.path.join(sb, "old_gov.json")
            self._write_json(p2, {"status": "CURRENT", "x": 1})
            with self.assertRaises(L.LedgerError) as ctx2:
                PUB.publish(sb, "stage_c_probe", "v0_1", p2, a)
            self.assertIn("G0", str(ctx2.exception))
        finally:
            shutil.rmtree(sb, ignore_errors=True)

    def test_run_builder_stages_writes_and_publishes_to_ledger(self):
        sb = self._make_sandbox()
        try:
            builder_rel = "research/scripts/probe_ledger_builder.py"
            builder_abs = os.path.join(sb, builder_rel)
            os.makedirs(os.path.dirname(builder_abs), exist_ok=True)
            L.write_text_lf(builder_abs, (
                "import json, os\n"
                "root = os.environ['THREEC_GOVERNANCE_ROOT']\n"
                "inp = os.path.join(root, 'exports', 'timeline_export_v1.json')\n"
                "with open(inp, encoding='utf-8') as f:\n"
                "    json.load(f)\n"
                "out = os.path.join(root, 'research/current/probe_v0_1.json')\n"
                "with open(out, 'w', encoding='utf-8', newline='\\n') as f:\n"
                "    f.write('{\"probe\": \"v1\"}\\n')\n"
                "print('built')\n"))
            ann_rel = "research/annotations/stage_c_probe/v0_1.json"
            ann_abs = os.path.join(sb, ann_rel)
            os.makedirs(os.path.dirname(ann_abs), exist_ok=True)
            self._write_json(ann_abs, {
                "annotation_version": "v0_1", "artifact_id": "stage_c_probe",
                "label": "v0_1", "owner": "test", "inputs_declared": [],
                "reproducibility": "FULL", "verification": "PROVISIONAL",
                "actor": "test:stage_d"})
            spec = [{"match": "research/current/probe_v0_1.json",
                     "artifact_id": "stage_c_probe", "label": "v0_1",
                     "annotation": ann_rel, "alias": "current"}]
            res = RB.run_builder(sb, spec, builder_rel, [], run_id="rb1")
            self.assertTrue(res["ok"], res)
            # builder 不得直接写产物目录：旧路径不存在，只在 .tmp staging 里有
            self.assertFalse(os.path.exists(
                os.path.join(sb, "research/current/probe_v0_1.json")))
            staged_abs = os.path.join(
                sb, ".tmp/governed_run/rb1/staged/research/current/probe_v0_1.json")
            self.assertTrue(os.path.isfile(staged_abs))
            # 已发布到账本内容寻址路径 + 切 current 别名
            pub = res["published"][0]
            self.assertTrue(pub["path"].startswith("research/artifacts/stage_c_probe/"))
            self.assertTrue(os.path.isfile(os.path.join(sb, pub["path"])))
            proj = L.replay(L.load_events(sb))
            cur = proj["artifacts"]["stage_c_probe"]["aliases"]["current"]
            self.assertEqual(cur["label"], "v0_1")
            # traced 文档同时记录 reads 与 writes，且 observed 引用已进事件
            obs = _load_abs(os.path.join(
                sb, ".tmp/traced_run/rb1/observed_inputs.json"))
            self.assertTrue(any(i["path"] == "exports/timeline_export_v1.json"
                                for i in obs["observed_inputs"]))
            self.assertTrue(any(w["path"] == "research/current/probe_v0_1.json"
                                for w in obs["observed_writes"]))
            pub_events = [item["event"] for item in L.load_events(sb)
                          if item["event"]["type"] == "ARTIFACT_PUBLISHED"
                          and item["event"]["artifact_id"] == "stage_c_probe"]
            self.assertTrue(pub_events)
            ev = pub_events[-1]
            self.assertIn(ev["observed_status"],
                          ("COLLECTED", "COLLECTED_WITH_UNVERIFIED"))
            persistent_ref = "%s/%06d.json" % (L.OBSERVED_DIR_REL, ev["seq"])
            self.assertEqual(ev["inputs_observed_ref"], persistent_ref)
            self.assertFalse(ev["inputs_observed_ref"].startswith(".tmp/"))
            self.assertTrue(os.path.isfile(os.path.join(sb, persistent_ref)))
            self.assertEqual(
                L.sha256_file(os.path.join(sb, persistent_ref)),
                L.sha256_file(os.path.join(
                    sb, ".tmp/traced_run/rb1/observed_inputs.json")))

            # 缺注解 → 拒绝发布，且旧路径仍不被写入
            builder2 = "research/scripts/probe_ledger_builder2.py"
            b2 = os.path.join(sb, builder2)
            L.write_text_lf(b2, (
                "import os\n"
                "root = os.environ['THREEC_GOVERNANCE_ROOT']\n"
                "out = os.path.join(root, 'research/current/probe2_v0_1.json')\n"
                "with open(out, 'w', encoding='utf-8', newline='\\n') as f:\n"
                "    f.write('{\"probe\": \"v2\"}\\n')\n"))
            spec2 = [{"match": "research/current/probe2_v0_1.json",
                      "artifact_id": "stage_c_probe", "label": "v0_2",
                      "annotation": "research/annotations/stage_c_probe/v0_2.json"}]
            res2 = RB.run_builder(sb, spec2, builder2, [], run_id="rb2")
            self.assertFalse(res2["ok"])
            self.assertIn("annotation 文件不存在", res2["error"])
            self.assertFalse(os.path.exists(
                os.path.join(sb, "research/current/probe2_v0_1.json")))
        finally:
            shutil.rmtree(sb, ignore_errors=True)

    def test_traced_run_records_reads_and_writes_without_staging(self):
        os.makedirs(os.path.join(REPO, ".tmp"), exist_ok=True)
        sb = tempfile.mkdtemp(prefix="stage_d_trace_", dir=os.path.join(REPO, ".tmp"))
        try:
            for rel in ("research/current/a.json",
                        "research/research/reports/out.json"):
                p = os.path.join(sb, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
            L.write_text_lf(os.path.join(sb, "research/current/a.json"),
                            L.canonical_json({"a": 1}))
            builder = os.path.join(sb, "research/scripts/probe_trace.py")
            os.makedirs(os.path.dirname(builder), exist_ok=True)
            L.write_text_lf(builder, (
                "import json, os\n"
                "root = os.environ['THREEC_GOVERNANCE_ROOT']\n"
                "with open(os.path.join(root, 'research/current/a.json'), encoding='utf-8') as f:\n"
                "    json.load(f)\n"
                "out = os.path.join(root, 'research/research/reports/out.json')\n"
                "with open(out, 'w', encoding='utf-8', newline='\\n') as f:\n"
                "    f.write('{\"b\": 2}\\n')\n"))
            res = TR.run_traced(sb, builder, [], run_id="tr1")
            self.assertEqual(res["exit_code"], 0)
            doc = res["doc"]
            self.assertEqual([i["path"] for i in doc["observed_inputs"]],
                             ["research/current/a.json"])
            self.assertEqual([w["path"] for w in doc["observed_writes"]],
                             ["research/research/reports/out.json"])
            self.assertTrue(doc["observed_writes"][0]["exists"])
            self.assertEqual(len(doc["observed_writes"][0]["sha256"]), 64)
        finally:
            shutil.rmtree(sb, ignore_errors=True)


class MinimalGateTests(unittest.TestCase):
    def _minimal_root(self, events_spec, base_dir=None):
        if base_dir is None:
            os.makedirs(os.path.join(REPO, ".tmp"), exist_ok=True)
            base_dir = os.path.join(REPO, ".tmp")
        root = tempfile.mkdtemp(prefix="stage_c_min_", dir=base_dir)
        payload_rel = "research/artifacts/probe/a.json"
        payload_abs = os.path.join(root, payload_rel)
        os.makedirs(os.path.dirname(payload_abs), exist_ok=True)
        with open(payload_abs, "wb") as fh:
            fh.write(b'{"x": 1}\n')
        sha = L.sha256_file(payload_abs)
        prev = L.GENESIS_SHA
        seq = 0
        for spec in events_spec(sha):
            seq += 1
            ev = L.make_event(seq, prev, spec["type"], "2026-12-25T00:00:00Z",
                              **spec["fields"])
            rec = L.append_event(root, ev)
            prev = rec["sha256"]
        evs = L.load_events(root)
        proj = L.replay(evs)
        state = {
            "schema_version": "v0_1", "generated_by": "test",
            "through_seq": evs[-1]["seq"], "head_event_sha256": evs[-1]["sha256"],
            "event_count": len(evs), "projection_sha256": L.projection_digest(proj),
            "artifacts": proj["artifacts"], "vintages": proj["vintages"],
        }
        L.write_text_lf(os.path.join(root, L.STATE_REL), L.canonical_json(state))
        return root, sha

    def _published_fields(self, sha, declared, obs_ref=None):
        return {
            "actor": "test", "artifact_id": "probe", "label": "v0_1",
            "version_id": "sha256:" + sha, "sha256": sha, "bytes": 9,
            "path": "research/artifacts/probe/a.json",
            "builder": {"script": None, "sha256": None}, "params_hash": "0" * 64,
            "inputs_declared": declared,
            "inputs_observed_ref": obs_ref,
            "observed_status": "COLLECTED" if obs_ref else "NOT_COLLECTED",
            "reproducibility": "FULL", "verification": "PROVISIONAL",
            "data_vintage": None, "confidence_summary": None, "claims_ref": None,
        }

    def test_g1_declared_must_be_subset_of_observed(self):
        declared = [{"artifact_id": "up", "label": "v1", "sha256": "a" * 64}]
        root, sha = self._minimal_root(lambda s: [{
            "type": "ARTIFACT_PUBLISHED",
            "fields": self._published_fields(s, declared, ".tmp/obs.json"),
        }])
        try:
            L.write_text_lf(os.path.join(root, ".tmp/obs.json"),
                            L.canonical_json({"observed_inputs": []}))
            fails, _warns, _stats = L.validate_ledger(root)
            self.assertTrue(any("声明了但实际未读取" in f for f in fails), fails)
            # 实读包含声明 sha → 通过
            L.write_text_lf(os.path.join(root, ".tmp/obs.json"),
                            L.canonical_json({"observed_inputs": [
                                {"path": "x", "sha256": "a" * 64}]}))
            fails2, _warns2, _stats2 = L.validate_ledger(root)
            self.assertFalse(any("声明了但实际未读取" in f for f in fails2), fails2)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_event_file_ref_ignored_path_is_red(self):
        """负例：账本事件引用被 .gitignore 忽略的路径（.tmp/）必须判红。"""
        os.makedirs(os.path.join(REPO, ".tmp"), exist_ok=True)
        sb = tempfile.mkdtemp(prefix="stage_c_git_", dir=os.path.join(REPO, ".tmp"))
        try:
            subprocess.run(["git", "init", "-q"], cwd=sb, check=True)
            L.write_text_lf(os.path.join(sb, ".gitignore"), ".tmp/\n")
            root, _sha = self._minimal_root(lambda s: [{
                "type": "ARTIFACT_PUBLISHED",
                "fields": self._published_fields(s, [], ".tmp/obs.json"),
            }], base_dir=sb)
            L.write_text_lf(os.path.join(root, ".tmp/obs.json"),
                            L.canonical_json({"observed_inputs": []}))
            fails, stats = CLG.check_event_file_refs(root)
            self.assertEqual(stats["ignored"], 1, stats)
            self.assertTrue(
                any(".tmp/obs.json" in f and "被 .gitignore 忽略" in f for f in fails),
                fails)
            # 同构事件改为引用未被忽略的持久路径 → 不再因 ignore 判红
            root2, _sha2 = self._minimal_root(lambda s: [{
                "type": "ARTIFACT_PUBLISHED",
                "fields": self._published_fields(
                    s, [], "research/ledger/observed/000001.json"),
            }], base_dir=sb)
            L.write_text_lf(
                os.path.join(root2, "research/ledger/observed/000001.json"),
                L.canonical_json({"observed_inputs": []}))
            fails2, stats2 = CLG.check_event_file_refs(root2)
            self.assertEqual(stats2["ignored"], 0, stats2)
            self.assertFalse(
                any("被 .gitignore 忽略" in f for f in fails2), fails2)
        finally:
            shutil.rmtree(sb, ignore_errors=True)

    def test_g4_legacy_expiry_red(self):
        root, sha = self._minimal_root(lambda s: [
            {"type": "ARTIFACT_PUBLISHED",
             "fields": self._published_fields(s, [])},
            {"type": "ALIAS_SET",
             "fields": {"alias": "legacy:old", "artifact_id": "probe",
                        "label": "v0_1", "previous": None,
                        "decided_by": "test", "decided_at": "2026-12-25",
                        "reason": "expired test", "gate_run": "test",
                        "owner": "test", "expires_on": "2020-01-01"}},
        ])
        try:
            fails, _warns, _stats = L.validate_ledger(root)
            self.assertTrue(any("legacy 别名已过期" in f for f in fails), fails)
        finally:
            shutil.rmtree(root, ignore_errors=True)


class SeedLedgerTests(unittest.TestCase):
    def test_seed_prefix_byte_identical_after_alias_switch(self):
        """别名切版只追加 ALIAS_SET，不得让 seed 前缀重算漂移。"""
        events = S.build_events()
        self.assertEqual(len(events), 428)
        self.assertIsNone(S.check_seed_prefix(events, L.event_dir(REPO)))
        # 种子期裁决冻结：165/166（v0_12）inferred_alias=null，181/182（v0_9）=current
        self.assertIsNone(events[164][2]["inferred_alias"])
        self.assertIsNone(events[165][2]["inferred_alias"])
        self.assertEqual(events[180][2]["inferred_alias"], "current")
        self.assertEqual(events[181][2]["inferred_alias"], "current")
        # 种子 ALIAS_SET 固定 v0_9，不随 consumption_map 现行值 v0_12 变化
        plan = {(a["artifact_id"], a["alias"]): a["label"]
                for a in S._build_alias_plan()}
        self.assertEqual(plan[("new_theme_radar_view", "current")], "v0_9")
        self.assertEqual(plan[("new_theme_radar_evidence", "current")], "v0_9")

    def test_seed_check_rejects_tampered_event_byte(self):
        """负例：篡改 seed 内任意事件字节必须判红。"""
        os.makedirs(os.path.join(REPO, ".tmp"), exist_ok=True)
        sb = tempfile.mkdtemp(prefix="seed_tamper_", dir=os.path.join(REPO, ".tmp"))
        try:
            dst = os.path.join(sb, "events")
            shutil.copytree(L.event_dir(REPO), dst)
            events = S.build_events()
            self.assertIsNone(S.check_seed_prefix(events, dst))
            for name, old, new in (
                ("000165-LEGACY_IMPORTED.json",
                 b'"inferred_alias": null', b'"inferred_alias": "current"'),
                ("000410-ALIAS_SET.json",
                 b'"label": "v0_9"', b'"label": "v0_12"'),
            ):
                path = os.path.join(dst, name)
                with open(path, "rb") as fh:
                    orig = fh.read()
                tampered = orig.replace(old, new, 1)
                self.assertNotEqual(tampered, orig)
                with open(path, "wb") as fh:
                    fh.write(tampered)
                err = S.check_seed_prefix(events, dst)
                self.assertIsNotNone(err, "篡改 %s 未被抓到" % name)
                self.assertIn(name, err)
                with open(path, "wb") as fh:
                    fh.write(orig)
        finally:
            shutil.rmtree(sb, ignore_errors=True)


class BoundaryTests(unittest.TestCase):
    def test_direct_import_forbidden_except_access_layer_and_tests(self):
        os.makedirs(os.path.join(REPO, ".tmp"), exist_ok=True)
        root = tempfile.mkdtemp(prefix="stage_c_bound_", dir=os.path.join(REPO, ".tmp"))
        try:
            os.makedirs(os.path.join(root, "research/current"), exist_ok=True)
            with open(os.path.join(root, "research/current/x.json"), "w",
                      encoding="utf-8") as fh:
                fh.write("{}\n")
            def put(rel, text):
                p = os.path.join(root, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(text)
            put("src/components/Bad.tsx",
                "import x from '@current/x.json';\nexport default x;\n")
            put("src/components/__tests__/Good.test.tsx",
                "import x from '@current/x.json';\ntest('x', () => expect(x).toBeTruthy());\n")
            put("src/data/artifacts.generated.ts",
                "export { default as x } from '@current/x.json';\n")
            rep = CB.scan(root)
            self.assertTrue(any("src/components/Bad.tsx" in v for v in rep["violations"]),
                            rep["violations"])
            self.assertFalse(any("__tests__/Good.test.tsx" in v for v in rep["violations"]))
            self.assertTrue(any(t["file"] == "src/components/__tests__/Good.test.tsx"
                                for t in rep["test_direct_imports"]))
            self.assertFalse(any("artifacts.generated.ts" in v for v in rep["violations"]))
            # Stage D：兼容层 artifacts.ts 已移除；若有人新建同名文件直连产物，同样判红
            put("src/data/artifacts.ts",
                "export { default as x } from '@current/x.json';\n")
            rep2 = CB.scan(root)
            self.assertTrue(any("直连禁止" in v and "artifacts.ts" in v
                                for v in rep2["violations"]),
                            rep2["violations"])
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def _make_boundary_root(self, files):
        os.makedirs(os.path.join(REPO, ".tmp"), exist_ok=True)
        root = tempfile.mkdtemp(prefix="stage_c_bound_", dir=os.path.join(REPO, ".tmp"))
        self.addCleanup(shutil.rmtree, root, True)

        def put(rel, text):
            p = os.path.join(root, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)

        put("research/current/x.json", "{}\n")
        put("src/data/artifacts.generated.ts",
            "export { default as x } from '@current/x.json';\n"
            "export const all = import.meta.glob('@current/*.json');\n")
        for rel, text in files.items():
            put(rel, text)
        return root

    def test_ast_blocks_dynamic_import_and_require_bypasses(self):
        root = self._make_boundary_root({
            "src/components/DynVar.ts":
                "const p = '@current/x.json';\n"
                "export async function f() { return import(p); }\n",
            "src/components/DynConcat.ts":
                "export const f = () => import('@current/' + 'x.json');\n",
            "src/components/DynTemplate.ts":
                "export const f = () => import(`@current/x.json`);\n",
            "src/components/DynTemplateExpr.ts":
                "const n = 'x';\n"
                "export const f = () => import(`@current/${n}.json`);\n",
            "src/components/ReqVar.ts":
                "const p = '@current/x.json';\n"
                "export const r = require(p);\n",
            "src/components/ReqLit.ts":
                "export const r = require('@current/x.json');\n",
        })
        rep = CB.scan(root)
        for rel in ("src/components/DynVar.ts", "src/components/DynConcat.ts",
                    "src/components/DynTemplate.ts",
                    "src/components/DynTemplateExpr.ts",
                    "src/components/ReqVar.ts", "src/components/ReqLit.ts"):
            self.assertTrue(any(rel in v for v in rep["violations"]),
                            "未拦住 %s：%s" % (rel, rep["violations"]))
        self.assertFalse(any("artifacts.generated.ts" in v for v in rep["violations"]))

    def test_ast_blocks_import_meta_glob_bypass(self):
        root = self._make_boundary_root({
            "src/components/GlobAlias.ts":
                "export const all = import.meta.glob('@current/*.json');\n",
            "src/components/GlobAbs.ts":
                "export const all = import.meta.glob('/research/current/*.json');\n",
            "src/components/GlobDyn.ts":
                "const p = '/research/current/*.json';\n"
                "export const all = import.meta.glob(p);\n",
        })
        rep = CB.scan(root)
        for rel in ("src/components/GlobAlias.ts", "src/components/GlobAbs.ts",
                    "src/components/GlobDyn.ts"):
            self.assertTrue(any(rel in v for v in rep["violations"]),
                            "未拦住 %s：%s" % (rel, rep["violations"]))
        # 访问层持有 glob 是唯一允许入口
        self.assertFalse(any("artifacts.generated.ts" in v for v in rep["violations"]),
                         rep["violations"])
        self.assertEqual(rep["access_layer_globs"], ["@current/*.json"])

    def test_ast_blocks_fetch_and_new_url_bypasses(self):
        root = self._make_boundary_root({
            "src/components/FetchLit.ts":
                "export const f = () => fetch('/research/current/x.json');\n",
            "src/components/FetchVar.ts":
                "const u = '/research/current/x.json';\n"
                "export const f = () => fetch(u);\n",
            "src/components/NewUrlLit.ts":
                "export const u = new URL('@current/x.json', import.meta.url);\n",
            "src/components/NewUrlVar.ts":
                "const p = '@current/x.json';\n"
                "export const u = new URL(p, import.meta.url);\n",
        })
        rep = CB.scan(root)
        for rel in ("src/components/FetchLit.ts", "src/components/FetchVar.ts",
                    "src/components/NewUrlLit.ts", "src/components/NewUrlVar.ts"):
            self.assertTrue(any(rel in v for v in rep["violations"]),
                            "未拦住 %s：%s" % (rel, rep["violations"]))
        self.assertTrue(any("fetch" in v and "不联网" in v for v in rep["violations"]),
                        rep["violations"])

    def test_production_cannot_import_test_helper(self):
        root = self._make_boundary_root({
            "src/components/__tests__/helper.ts":
                "import x from '@current/x.json';\nexport default x;\n",
            "src/components/Consumer.ts":
                "import helper from './__tests__/helper';\nexport default helper;\n",
            "src/components/__tests__/Good.test.tsx":
                "import x from '@current/x.json';\ntest('x', () => expect(x).toBeTruthy());\n",
        })
        rep = CB.scan(root)
        self.assertTrue(any("src/components/Consumer.ts" in v and "测试路径 helper" in v
                            for v in rep["violations"]), rep["violations"])
        self.assertFalse(any("__tests__/helper.ts" in v for v in rep["violations"]),
                         rep["violations"])
        self.assertTrue(any(t["file"] == "src/components/__tests__/helper.ts"
                            for t in rep["test_direct_imports"]))


def _load_abs(path):
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _read_text(path):
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


if __name__ == "__main__":
    unittest.main(verbosity=2)
