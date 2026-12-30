# -*- coding: utf-8 -*-
"""seed_ledger.py —— Stage C 一次性账本种子（旧版本只 seed，不重算）。

从 `research/shadow_ledger/ledger_seed_v0_1.json`（只读影子账本中的旧产物条目，
不含 `research/artifacts/` 下 Stage B/C 派生载荷）导入：
- VINTAGE_REGISTERED × 2（来自 contracts/data_vintages.json）；
- LEGACY_IMPORTED × 386（旧产物只登记，不改字节；含 CHAIN 节点可恢复的 inferred_inputs）；
- ARTIFACT_FROZEN × 1（frontier_board v0_1，SUPERSEDED）；
- ALIAS_SET：37 个被消费 key + 2 个 Research-only 指针（peak_referent / rule_set）。

事件写入 `research/ledger/events/<seq:06d>-<TYPE>.json`（UTF-8 无 BOM、LF、≤8KB、哈希链）。
`--check` 只读比对磁盘与重算结果，不写任何字节。

种子前缀（seq 1..428）是不可变的历史事实：其别名裁决来自冻结快照
`research/shadow_ledger/seed_alias_plan_v0_1.json`，**不得**读取可变的
`consumption_map_v0_1.json`（该表随后续切版更新，只驱动账本投影与访问层；
切版通过追加 ALIAS_SET 事件表达，不能回头改写 seed 期望值）。

用法：
  python research/governance/seed_ledger.py --write
  python research/governance/seed_ledger.py --check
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
import chain_coverage as CC  # noqa: E402

ROOT = L.DEFAULT_ROOT
SHADOW_REL = "research/shadow_ledger/ledger_seed_v0_1.json"
SEED_ALIAS_PLAN_REL = "research/shadow_ledger/seed_alias_plan_v0_1.json"
VINTAGES_REL = "contracts/data_vintages.json"
SEED_TS = "2026-12-25T00:00:00Z"
DECIDED_AT = "2026-12-25"
GATE_RUN = "stage_c_seed_equivalence"
# 种子前缀不可变：只 seed 当时已登记的 2 个 vintage；后续新登记 vintage 只能
# 通过追加 VINTAGE_REGISTERED 事件入账，不得进入 seed 重算（否则会回溯改写 seq 1..428）。
SEED_VINTAGE_IDS = ("HS-2026-12-11", "HS-LEGACY-2026-12-03")


def _build_alias_plan():
    doc = L.load_json(os.path.join(ROOT, SEED_ALIAS_PLAN_REL))
    return [dict(a) for a in doc["aliases"]]


def build_events():
    shadow = L.load_json(os.path.join(ROOT, SHADOW_REL))
    # 种子前缀只覆盖旧产物；research/artifacts 下的 Stage B/C 派生载荷
    # 已在 seed 之后通过 ARTIFACT_PUBLISHED / ALIAS_SET 追加事件入账，
    # 不能再进入 LEGACY_IMPORTED（否则会回溯改写不可变 seed 前缀）。
    entries = sorted((e for e in shadow["entries"]
                      if not e["path"].startswith("research/artifacts/")),
                     key=lambda e: e["path"])
    by_path = {e["path"]: e for e in entries}
    vintages = L.load_json(os.path.join(ROOT, VINTAGES_REL)).get("vintages") or {}
    alias_plan = _build_alias_plan()

    # (artifact_id, label) → 别名（用于 LEGACY_IMPORTED.inferred_alias）
    alias_by_version = {}
    for a in alias_plan:
        alias_by_version[(a["artifact_id"], a["label"])] = a["alias"]

    # CHAIN 节点 → 可恢复的 inferred_inputs
    mod = CC._load_chain_module(None)
    chain_by_artifact = {n["artifact"]: n for n in mod.CHAIN}
    inferred_inputs_by_path = {}
    for rel, entry in by_path.items():
        if not rel.startswith("research/current/"):
            continue
        base = os.path.basename(rel)
        node = chain_by_artifact.get(base)
        if not node:
            continue
        if node.get("frozen") or node.get("superseded"):
            continue
        payload = L.load_json(os.path.join(ROOT, rel))
        inferred_inputs_by_path[rel] = CC.derive_inputs(node, payload, by_path, None)

    seq = 0
    prev = L.GENESIS_SHA
    out = []

    def add(typ, **fields):
        nonlocal seq, prev
        seq += 1
        ev = L.make_event(seq, prev, typ, SEED_TS, **fields)
        raw = L.serialize_event(ev)
        if len(raw) > L.MAX_EVENT_BYTES:
            raise SystemExit("FAIL: 事件超过 %d 字节：seq=%d %s (%d)"
                             % (L.MAX_EVENT_BYTES, seq, typ, len(raw)))
        out.append((L.event_filename(seq, typ), raw, ev))
        prev = L.sha256_bytes(raw)

    # 1) VINTAGE_REGISTERED（仅 seed 期已登记的两个；后续 vintage 追加事件入账）
    for vid in sorted(SEED_VINTAGE_IDS):
        v = vintages[vid]
        add("VINTAGE_REGISTERED",
            vintage_id=vid,
            source=VINTAGES_REL,
            content={
                "manifest_sha256": v.get("manifest_sha256"),
                "bytes": v.get("file_size_bytes"),
                "as_of": v.get("as_of"),
                "series_counts": v.get("series_counts"),
                "db_path": v.get("db_path"),
                "db_sha256": v.get("db_sha256"),
                "concept_basket_policy": v.get("concept_basket_policy"),
                "label": v.get("label"),
            },
            availability=v.get("availability"),
            backup_location=v.get("backup_location"),
            verified_at=v.get("verified_at"),
            limitations=v.get("limitations"),
            recorded_at=v.get("recorded_at"))

    # 2) LEGACY_IMPORTED
    for entry in entries:
        rel = entry["path"]
        aid, label = L.artifact_identity(rel)
        fields = dict(
            artifact_id=aid,
            family=entry.get("family"),
            bytes=entry.get("bytes"),
            layer=entry.get("layer"),
            kind=entry.get("kind"),
            original_path=rel,
            sha256=entry["sha256"],
            inferred_label=label,
            inferred_alias=alias_by_version.get((aid, label)),
            inferred_embedded_fields=entry.get("embedded_governance_fields") or {},
            embedded_version=entry.get("embedded_version"),
            vintage_id=entry.get("vintage_id"),
            vintage_state=entry.get("vintage_state"),
            source_registry=SHADOW_REL,
        )
        if rel in inferred_inputs_by_path and inferred_inputs_by_path[rel]:
            fields["inferred_inputs"] = inferred_inputs_by_path[rel]
        add("LEGACY_IMPORTED", **fields)

    # 3) ALIAS_SET
    alias_state = {}
    for a in alias_plan:
        key = (a["artifact_id"], a["alias"])
        previous = alias_state.get(key)
        fields = dict(
            alias=a["alias"], artifact_id=a["artifact_id"], label=a["label"],
            previous=previous, decided_by="migration:stage_c",
            decided_at=DECIDED_AT, reason=a["reason"], gate_run=GATE_RUN,
        )
        if a["alias"].startswith("legacy"):
            fields["owner"] = a.get("owner") or "product"
            fields["expires_on"] = a.get("expires_on")
        add("ALIAS_SET", **fields)
        alias_state[key] = a["label"]

    # 4) ARTIFACT_FROZEN：frontier_board v0_1 SUPERSEDED（v0_2 为现行消费版本）
    add("ARTIFACT_FROZEN",
        artifact_id="frontier_board", label="v0_1", frozen_kind="SUPERSEDED",
        reason="被 frontier_board_v0_2.json 取代（产品只读 v0_2）；"
               "保留顺序图位置与引用，不归档、不重算。",
        decided_by="migration:stage_c", review_by="2027-06-30")

    return out


def check_seed_prefix(events, event_dir_path):
    """逐字节比对 seed 前缀；返回失败描述，全部一致返回 None。"""
    existing = sorted(n for n in os.listdir(event_dir_path) if n.endswith(".json"))
    expected_names = [n for n, _r, _e in events]
    if existing[:len(expected_names)] != expected_names:
        extra = sorted(set(existing) - set(expected_names))
        missing = sorted(set(expected_names) - set(existing))
        msg = "账本 seed 前缀与 seed 不一致（extra=%d missing=%d）" % (
            len(extra), len(missing))
        if extra:
            msg += "\n  extra: %s" % extra[:10]
        if missing:
            msg += "\n  missing: %s" % missing[:10]
        return msg
    for name, raw, _ev in events:
        with open(os.path.join(event_dir_path, name), "rb") as fh:
            got = fh.read()
        if got != raw:
            return "事件字节与 seed 重算不一致：%s" % name
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    events = build_events()
    d = L.event_dir(None)
    if args.write:
        os.makedirs(d, exist_ok=True)
        for name, raw, _ev in events:
            L.write_bytes_lf(os.path.join(d, name), raw)
        print("已写 %s：%d 个事件（VINTAGE_REGISTERED / LEGACY_IMPORTED / ALIAS_SET / ARTIFACT_FROZEN）"
              % (L.EVENT_DIR_REL, len(events)))
        return 0
    if not os.path.isdir(d):
        print("FAIL: 缺少事件目录 %s" % L.EVENT_DIR_REL)
        return 1
    err = check_seed_prefix(events, d)
    if err:
        print("FAIL: %s" % err)
        return 1
    existing = sorted(n for n in os.listdir(d) if n.endswith(".json"))
    appended = existing[len(events):]
    if appended:
        # 账本是 append-only：seed 之后允许新增事件，但必须通过完整哈希链/字段校验。
        try:
            L.load_events(None)
        except L.LedgerError as exc:
            print("FAIL: seed 之后追加事件未通过账本校验：%s" % exc)
            return 1
    print("PASS: 账本 seed 前缀一致（%d 事件逐字节匹配；另有 %d 条后续追加事件通过校验）"
          % (len(events), len(appended)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
