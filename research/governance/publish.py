# -*- coding: utf-8 -*-
"""publish.py —— 发布一个新版本（payload + 注解 → ARTIFACT_PUBLISHED 事件 → 重生成）。

依据设计 §3.4 / §3.5：
- 写锁（research/ledger/.lock，mkdir 原子锁）；
- 新产物：UTF-8 无 BOM、LF、合法 JSON、不得内嵌旧治理字段（G0）；
- payload 落到 `research/artifacts/<artifact_id>/<sha256>.json`
  （`timeline_export` 例外：contract 固定路径 `exports/timeline_export_v1.json`）；
- annotation：`research/annotations/<artifact_id>/<label>.json` 语义注解；
- `claims` 写 `research/claims/<artifact_id>/<sha256>.json`，事件只带 `claims_ref`；
- `inputs_declared` 必须解析到账本版本且 sha 一致；若给 `inputs_observed_ref`，
  执行 G1「声明 ⊆ 实读」；`inputs_declared` 的 sha 必须出现在实际读取列表里；
  实读证据会被持久化到 `research/ledger/observed/<seq>.json`，事件引用该持久路径；
- 事件 ≤8KB；追加后立即 `build_registry` 重生成 state/current/generated.ts；
- 失败时回滚本次刚写的事件文件（不触碰历史事件）。

用法：
  python research/governance/publish.py --artifact <id> --label <label> \
      --file <payload.json> --annotation <annotation.json> [--alias current]
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
if GOV_DIR not in sys.path:
    sys.path.insert(0, GOV_DIR)
import ledger as L  # noqa: E402
import set_alias as SA  # noqa: E402
import build_registry as BR  # noqa: E402


def _resolve_input_path(root_dir, p):
    if os.path.isabs(p):
        return p
    cand = L.p(root_dir, p)
    return cand if os.path.exists(cand) else os.path.abspath(p)


def _validate_payload(root_dir, path, artifact_id):
    if not os.path.isfile(path):
        raise L.LedgerError("payload 文件不存在：%s" % path)
    with open(path, "rb") as fh:
        raw = fh.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise L.LedgerError("新 payload 含 BOM：%s" % path)
    if b"\r" in raw:
        raise L.LedgerError("新 payload 含 CRLF/CR（必须 LF）：%s" % path)
    if not raw.endswith(b"\n"):
        raise L.LedgerError("新 payload 缺结尾换行（LF）：%s" % path)
    try:
        doc = json.loads(raw.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise L.LedgerError("新 payload 不是合法 UTF-8 JSON：%s（%s）" % (path, exc))
    bad = L.validate_artifact_for_publish(doc, artifact_id)
    if bad:
        raise L.LedgerError("G0 失败：%s" % "；".join(bad))
    return raw, doc


def _validate_annotation(doc, artifact_id, label):
    req = ("annotation_version", "artifact_id", "label", "owner",
           "inputs_declared", "reproducibility", "verification")
    missing = [k for k in req if k not in doc]
    if missing:
        raise L.LedgerError("annotation 缺必需字段：%s" % missing)
    if doc["artifact_id"] != artifact_id:
        raise L.LedgerError("annotation.artifact_id=%r ≠ --artifact=%r"
                            % (doc["artifact_id"], artifact_id))
    if doc["label"] != label:
        raise L.LedgerError("annotation.label=%r ≠ --label=%r" % (doc["label"], label))
    if doc["reproducibility"] not in L.REPRODUCIBILITY_ENUM:
        raise L.LedgerError("annotation.reproducibility 非法：%r" % doc["reproducibility"])
    if doc["verification"] not in L.VERIFICATION_ENUM:
        raise L.LedgerError("annotation.verification 非法：%r" % doc["verification"])
    if not isinstance(doc["inputs_declared"], list):
        raise L.LedgerError("annotation.inputs_declared 必须是数组")
    if "claims" in doc and not isinstance(doc["claims"], list):
        raise L.LedgerError("annotation.claims 必须是数组（只写 claims_ref，不进事件）")


def _validate_declared_against_ledger(proj, declared):
    for d in declared:
        aid, label, sha = d.get("artifact_id"), d.get("label"), d.get("sha256")
        if aid and label:
            art = proj["artifacts"].get(aid)
            v = art["versions"].get(label) if art else None
            if not v:
                raise L.LedgerError("G1：声明的输入不在账本：%s@%s" % (aid, label))
            if sha and v["sha256"] != sha:
                raise L.LedgerError("G1：声明输入 sha 不一致：%s@%s" % (aid, label))
        elif sha:
            found = any(v["sha256"] == sha for a in proj["artifacts"].values()
                        for v in a["versions"].values())
            if not found:
                raise L.LedgerError("G1：声明输入 sha 不在账本：%s" % sha[:16])
        else:
            raise L.LedgerError("G1：inputs_declared 项缺 artifact_id/label/sha")


def publish(root_dir, artifact_id, label, payload_path, annotation_path,
            alias=None, alias_owner=None, alias_expires_on=None, alias_reason=None,
            ts=None, decided_at=None, decided_by="governance:publish",
            gate_run="publish_preflight"):
    root_abs = L.root(root_dir)
    ann_path = _resolve_input_path(root_abs, annotation_path)
    if not os.path.isfile(ann_path):
        raise L.LedgerError("annotation 文件不存在：%s" % annotation_path)
    ann = L.load_json(ann_path)
    _validate_annotation(ann, artifact_id, label)
    payload_abs = _resolve_input_path(root_abs, payload_path)
    raw, doc = _validate_payload(root_abs, payload_abs, artifact_id)
    sha = L.sha256_bytes(raw)

    with L.WriterLock(root_abs):
        events = L.load_events(root_abs)
        proj = L.replay(events)
        # 版本唯一性
        art = proj["artifacts"].get(artifact_id)
        if art and label in art["versions"]:
            raise L.LedgerError("版本已存在：%s@%s（已发布不得就地改写，只能新增版本）"
                                % (artifact_id, label))
        # 输入声明
        declared = ann["inputs_declared"]
        _validate_declared_against_ledger(proj, declared)
        # 实读对账（G1）
        obs_ref = ann.get("inputs_observed_ref")
        observed_status = "NOT_COLLECTED"
        unverified = []
        obs_raw = None
        if obs_ref:
            op = _resolve_input_path(root_abs, obs_ref)
            if not os.path.isfile(op):
                raise L.LedgerError("inputs_observed_ref 文件不存在：%s" % obs_ref)
            with open(op, "rb") as fh:
                obs_raw = fh.read()
            if obs_raw.startswith(b"\xef\xbb\xbf"):
                raise L.LedgerError("inputs_observed_ref 含 BOM：%s" % obs_ref)
            if b"\r" in obs_raw:
                raise L.LedgerError("inputs_observed_ref 含 CRLF/CR（必须 LF）：%s" % obs_ref)
            odoc = L.load_json(op)
            observed = odoc.get("observed_inputs")
            if not isinstance(observed, list):
                raise L.LedgerError("observed_inputs 不是数组：%s" % obs_ref)
            missing, extra = L.check_declared_subset_observed(declared, observed)
            if missing:
                raise L.LedgerError(
                    "G1 失败：inputs_declared 中声明了但实际未读取：%s"
                    % [m.get("artifact_id") or m.get("path") for m in missing])
            observed_status = "COLLECTED" if not extra else "COLLECTED_WITH_UNVERIFIED"
            unverified = [{"path": e.get("path"), "sha256": e.get("sha256")}
                          for e in extra]
        # 目标路径
        if artifact_id == "timeline_export":
            target_rel = "exports/timeline_export_v1.json"
        else:
            target_rel = "research/artifacts/%s/%s.json" % (artifact_id, sha)
        target_abs = L.p(root_abs, target_rel)
        if os.path.isfile(target_abs):
            with open(target_abs, "rb") as fh:
                if L.sha256_bytes(fh.read()) != sha:
                    raise L.LedgerError("目标路径已有不同内容（拒绝覆盖已发布字节）：%s"
                                        % target_rel)
        else:
            L.write_bytes_lf(target_abs, raw)
        # claims
        claims_ref = None
        claims_path = None
        claims = ann.get("claims")
        if claims:
            claims_rel = "research/claims/%s/%s.json" % (artifact_id, sha)
            claims_path = L.p(root_abs, claims_rel)
            L.write_text_lf(claims_path, L.canonical_json({
                "schema_version": "v0_1", "artifact_id": artifact_id,
                "label": label, "sha256": sha, "claims": claims,
            }))
            claims_ref = claims_rel
        # builder / params
        builder = ann.get("builder") or {}
        if isinstance(builder, str):
            builder = {"script": builder}
        bscript = builder.get("script")
        bsha = builder.get("sha256")
        if bscript and not bsha:
            bp = _resolve_input_path(root_abs, bscript)
            if os.path.isfile(bp):
                bsha = L.sha256_file(bp)
        builder_rec = {"script": bscript, "sha256": bsha}
        params_hash = ann.get("params_hash") or L.sha256_bytes(L.compact_json({
            "inputs_declared": declared,
            "reproducibility": ann["reproducibility"],
            "verification": ann["verification"],
            "data_vintage": ann.get("data_vintage"),
            "builder": builder_rec,
        }).encode("utf-8"))
        seq, prev = L.next_seq_and_prev(root_abs)
        # 实读证据持久化：事件只引用会随仓库提交的 research/ledger/observed/<seq>.json，
        # 不再引用 .tmp/ 等被 .gitignore 忽略的临时文件。
        persistent_obs_ref = None
        persistent_obs_path = None
        persistent_obs_written = False
        if obs_ref:
            persistent_obs_ref = "%s/%06d.json" % (L.OBSERVED_DIR_REL, seq)
            persistent_obs_path = L.p(root_abs, persistent_obs_ref)
            if obs_raw is not None and not obs_raw.endswith(b"\n"):
                obs_raw += b"\n"
        ev = L.make_event(
            seq, prev, "ARTIFACT_PUBLISHED", ts or L.now_ts(),
            actor=ann.get("actor") or decided_by,
            artifact_id=artifact_id, label=label,
            version_id="sha256:" + sha, sha256=sha, bytes=len(raw),
            path=target_rel,
            builder=builder_rec, params_hash=params_hash,
            inputs_declared=declared,
            inputs_observed_ref=persistent_obs_ref,
            observed_status=observed_status,
            unverified_observed=unverified,
            reproducibility=ann["reproducibility"],
            verification=ann["verification"],
            data_vintage=ann.get("data_vintage"),
            confidence_summary=ann.get("confidence"),
            claims_ref=claims_ref,
            family=ann.get("family"),
            layer=ann.get("layer"),
            kind=ann.get("kind"),
            embedded_version=ann.get("embedded_version"),
            vintage_state=ann.get("vintage_state"),
        )
        ev_raw = L.serialize_event(ev)
        if len(ev_raw) > L.MAX_EVENT_BYTES:
            raise L.LedgerError("事件超过 %d 字节（%d）" % (L.MAX_EVENT_BYTES, len(ev_raw)))
        if persistent_obs_ref:
            if os.path.isfile(persistent_obs_path):
                with open(persistent_obs_path, "rb") as fh:
                    existing = fh.read()
                if existing != obs_raw:
                    raise L.LedgerError("持久化 observed 路径已有不同内容：%s"
                                        % persistent_obs_ref)
            else:
                L.write_bytes_lf(persistent_obs_path, obs_raw)
                persistent_obs_written = True
        written = []
        rec = None
        try:
            rec = L.append_event(root_abs, ev)
            written.append(rec["path"])
            L.apply_event(proj, ev)
            if alias:
                art_now = proj["artifacts"].get(artifact_id) or {}
                cur_alias = art_now.get("aliases", {}).get(alias)
                previous_alias = cur_alias["label"] if cur_alias else None
                alias_rec = SA.append_alias(
                    root_abs, proj, artifact_id, alias, label,
                    previous=previous_alias, decided_by=decided_by,
                    decided_at=decided_at or L.today_iso(),
                    reason=alias_reason or "publish 同步设置别名 %s" % alias,
                    gate_run=gate_run, owner=alias_owner,
                    expires_on=alias_expires_on, ts=ts)
                written.append(alias_rec["path"])
            outputs, info = BR.build_all(root_abs, full=False)
            for rel, text in outputs.items():
                L.write_text_lf(L.p(root_abs, rel), text)
        except Exception:
            # 回滚本次刚写的事件文件（只删本次新建的）
            for w in written:
                if os.path.isfile(w):
                    os.remove(w)
            if claims_path and os.path.isfile(claims_path):
                os.remove(claims_path)
            if persistent_obs_written and persistent_obs_path and os.path.isfile(persistent_obs_path):
                os.remove(persistent_obs_path)
            raise
    return {"event_seq": rec["seq"], "path": target_rel, "sha256": sha,
            "bytes": len(raw), "observed_status": observed_status,
            "observed_ref": persistent_obs_ref,
            "through_seq": info["through_seq"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--artifact", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--annotation", required=True)
    ap.add_argument("--alias")
    ap.add_argument("--alias-owner")
    ap.add_argument("--alias-expires-on")
    ap.add_argument("--alias-reason")
    ap.add_argument("--root")
    ap.add_argument("--ts")
    ap.add_argument("--decided-at")
    ap.add_argument("--decided-by", default="governance:publish")
    ap.add_argument("--gate-run", default="publish_preflight")
    args = ap.parse_args(argv)
    try:
        res = publish(args.root, args.artifact, args.label, args.file,
                      args.annotation, alias=args.alias,
                      alias_owner=args.alias_owner,
                      alias_expires_on=args.alias_expires_on,
                      alias_reason=args.alias_reason, ts=args.ts,
                      decided_at=args.decided_at, decided_by=args.decided_by,
                      gate_run=args.gate_run)
    except L.LedgerError as exc:
        print("FAIL: %s" % exc)
        return 1
    print("PASS: ARTIFACT_PUBLISHED seq=%d %s@%s → %s (sha=%s bytes=%d observed=%s)；"
          "registry through_seq=%d"
          % (res["event_seq"], args.artifact, args.label, res["path"],
             res["sha256"][:16], res["bytes"], res["observed_status"],
             res["through_seq"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
