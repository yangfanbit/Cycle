# -*- coding: utf-8 -*-
"""run_builder.py —— builder 接入账本的唯一执行入口（Stage D）。

链路：
    python -m research.governance.run_builder \
        --artifact <artifact_id> --label <label> \
        --annotation research/annotations/<artifact_id>/<label>.json \
        [--alias current] -- <builder.py> [builder args...]

    1. traced_run.run_traced(..., stage_writes=True) 运行 builder：
       - 审计钩子记录真实读取（observed_inputs）与写入（observed_writes）；
       - 指向产物目录（research/current、research/research/reports、exports、
         research/artifacts、research/research/methodology）的写入被重定向到
         `.tmp/governed_run/<run_id>/staged/`，builder **不再直接写产物文件**。
    2. 对每个 staged 产物：
       - 按 `--artifact/--label/--annotation` 或 `--spec`（多产物）匹配；
       - 注解文件必须存在（缺注解即失败，不写产物）；
       - 注入 builder sha 与 inputs_observed_ref 后调用 publish.publish 发布到账本：
         publish 会把实读证据复制到持久路径 `research/ledger/observed/<seq>.json`，
         事件只引用该持久路径（不引用 .tmp/ 临时文件），
         并（可选）切换 current 别名、重建 registry/current.json 与 generated.ts。

多产物 builder 用 `--spec <json>`：
    {"outputs": [
       {"match": "research/research/reports/foo_v0_3.json",
        "artifact_id": "foo", "label": "v0_3",
        "annotation": "research/annotations/foo/v0_3.json",
        "alias": "current"},
       ...
    ]}
`match` 支持精确相对路径或 fnmatch 通配。
"""
from __future__ import annotations

import argparse
import fnmatch
import io
import json
import os
import sys

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
if GOV_DIR not in sys.path:
    sys.path.insert(0, GOV_DIR)
import ledger as L  # noqa: E402
import publish as PUB  # noqa: E402
import traced_run as TR  # noqa: E402


def _match_spec(rel, specs):
    for s in specs:
        m = s.get("match")
        if not m:
            continue
        if rel == m or fnmatch.fnmatch(rel, m):
            return s
    return None


def _validate_specs(root_abs, specs, staged_targets):
    errors = []
    mapping = {}
    for rel in staged_targets:
        s = _match_spec(rel, specs)
        if not s:
            errors.append("staged 产物没有匹配的发布规格：%s" % rel)
            continue
        aid = s.get("artifact_id")
        label = s.get("label")
        ann = s.get("annotation")
        if not (aid and label and ann):
            errors.append("发布规格缺 artifact_id/label/annotation：%s" % rel)
            continue
        ann_abs = ann if os.path.isabs(ann) else os.path.join(root_abs, ann)
        if not os.path.isfile(ann_abs):
            errors.append("annotation 文件不存在：%s（请先写注解再发布）" % ann)
            continue
        try:
            ann_doc = L.load_json(ann_abs)
            PUB._validate_annotation(ann_doc, aid, label)
        except Exception as exc:  # noqa: BLE001
            errors.append("annotation 校验失败 %s：%s" % (ann, exc))
            continue
        mapping[rel] = (s, ann_abs, ann_doc)
    if errors:
        return None, errors
    return mapping, []


def run_builder(root_dir, specs, builder, builder_args, run_id=None, dry_run=False):
    root_abs = L.root(root_dir)
    res = TR.run_traced(root_abs, builder, builder_args, run_id=run_id,
                        stage_writes=True)
    if res["exit_code"] != 0:
        return {"ok": False, "exit_code": res["exit_code"],
                "error": res["doc"].get("error") or "builder 非零退出",
                "traced": res}
    staged = res["staged_map"]
    if not staged:
        return {"ok": False, "exit_code": 1,
                "error": "builder 没有写出任何产物目录文件（staged 为空）",
                "traced": res}
    mapping, errors = _validate_specs(root_abs, specs, sorted(staged))
    if errors:
        return {"ok": False, "exit_code": 1, "error": "；".join(errors),
                "traced": res}
    # 预检：目标版本不得已存在
    proj = L.replay(L.load_events(root_abs))
    for rel, (s, ann_abs, ann_doc) in mapping.items():
        aid, label = s["artifact_id"], s["label"]
        art = proj["artifacts"].get(aid)
        if art and label in art["versions"]:
            return {"ok": False, "exit_code": 1,
                    "error": "版本已存在：%s@%s（已发布不得就地改写，只能新增版本）"
                             % (aid, label), "traced": res}
    published = []
    if not dry_run:
        obs_rel = os.path.relpath(res["out_path"], root_abs).replace(os.sep, "/")
        run_tmp = os.path.join(root_abs, ".tmp", "governed_run", res["run_id"])
        os.makedirs(run_tmp, exist_ok=True)
        for rel in sorted(mapping):
            s, ann_abs, ann_doc = mapping[rel]
            aid, label = s["artifact_id"], s["label"]
            staged_path = staged[rel]
            # 注入实读引用与 builder 指纹（不修改原注解文件）
            ann2 = dict(ann_doc)
            ann2["inputs_observed_ref"] = obs_rel
            b = ann2.get("builder")
            if isinstance(b, str):
                b = {"script": b}
            b = dict(b or {})
            b.setdefault("script", res["doc"]["builder"])
            b.setdefault("sha256", res["doc"]["builder_sha256"])
            ann2["builder"] = b
            ann_tmp = os.path.join(run_tmp, "annotation_%s_%s.json" % (aid, label))
            L.write_text_lf(ann_tmp, L.canonical_json(ann2))
            try:
                out = PUB.publish(
                    root_abs, aid, label, staged_path, ann_tmp,
                    alias=s.get("alias"),
                    alias_owner=s.get("alias_owner"),
                    alias_expires_on=s.get("alias_expires_on"),
                    alias_reason=s.get("alias_reason") or "run_builder 发布并切换别名",
                    decided_by="governance:run_builder",
                    gate_run="run_builder",
                )
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "exit_code": 1,
                        "error": "发布失败 %s@%s：%s" % (aid, label, exc),
                        "traced": res, "published": published}
            published.append({"artifact_id": aid, "label": label,
                              "source_rel": rel, **out})
    return {"ok": True, "exit_code": 0, "traced": res,
            "staged": sorted(staged), "published": published, "dry_run": dry_run}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="通过 traced_run + publish 运行 builder")
    ap.add_argument("--root")
    ap.add_argument("--run-id")
    ap.add_argument("--spec", help="多产物发布规格 JSON")
    ap.add_argument("--artifact")
    ap.add_argument("--label")
    ap.add_argument("--annotation")
    ap.add_argument("--alias", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("builder")
    ap.add_argument("builder_args", nargs=argparse.REMAINDER)
    args = ap.parse_args(argv)
    root_abs = L.root(args.root)
    if args.spec:
        spec_path = args.spec if os.path.isabs(args.spec) else os.path.join(root_abs, args.spec)
        if not os.path.isfile(spec_path):
            print("FAIL: spec 不存在：%s" % args.spec)
            return 1
        specs = L.load_json(spec_path).get("outputs") or []
    elif args.artifact and args.label and args.annotation:
        specs = [{"match": "*", "artifact_id": args.artifact, "label": args.label,
                  "annotation": args.annotation, "alias": args.alias}]
    else:
        print("FAIL: 需要 --spec 或 --artifact/--label/--annotation")
        return 2
    builder_args = list(args.builder_args)
    if builder_args and builder_args[0] == "--":
        builder_args = builder_args[1:]
    try:
        res = run_builder(root_abs, specs, args.builder, builder_args,
                          run_id=args.run_id, dry_run=args.dry_run)
    except Exception as exc:  # noqa: BLE001
        print("FAIL: %s" % exc)
        return 1
    if not res["ok"]:
        print("FAIL: %s" % res["error"])
        if res.get("traced", {}).get("out_path"):
            print("observed: %s" % res["traced"]["out_path"])
        return res["exit_code"] or 1
    print("PASS run_builder: staged=%d published=%d dry_run=%s observed=%s"
          % (len(res["staged"]), len(res["published"]), res["dry_run"],
             res["traced"]["out_path"]))
    for p in res["published"]:
        print("  %s@%s -> %s (seq %s)" % (p["artifact_id"], p["label"], p["path"], p["event_seq"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
