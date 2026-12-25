# -*- coding: utf-8 -*-
"""build_shadow_ledger_v0_1.py —— 影子账本种子 + 与四套既有登记表的逐字段差异报告。

Stage A 影子模式：
- 新账本只并行生成，**不切换、不删除**任何旧注册表 / 门禁；
- 账本条目只从文件系统 + sidecar 绑定 + 产物内嵌治理字段推导，不复制旧表别名；
- 差异报告逐字段列出（POINTERS / consumption_manifest / family baseline / archive MANIFEST）。

产出（全部确定性、UTF-8 LF，无时间戳）：
  research/shadow_ledger/ledger_seed_v0_1.json
  research/shadow_ledger/diff_report_v0_1.json
  research/shadow_ledger/DIFF_REPORT_v0_1.md

用法：
  python research/scripts/build_shadow_ledger_v0_1.py --write
  python research/scripts/build_shadow_ledger_v0_1.py --check
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys

import vintage_support as vs

OUT_DIR = os.path.join(vs.ROOT, "research", "shadow_ledger")
SEED_PATH = os.path.join(OUT_DIR, "ledger_seed_v0_1.json")
DIFF_JSON_PATH = os.path.join(OUT_DIR, "diff_report_v0_1.json")
DIFF_MD_PATH = os.path.join(OUT_DIR, "DIFF_REPORT_v0_1.md")

_V2_RE = re.compile(r"_v(\d+)_(\d+)$")
_V1_RE = re.compile(r"_v(\d+)$")
_EXT_RE = re.compile(r"\.(json|md)$", re.I)


def _strip_ext(name: str) -> str:
    return _EXT_RE.sub("", name)


def _filename_version(stem: str):
    m = _V2_RE.search(stem)
    if m:
        return "v%s_%s" % (m.group(1), m.group(2))
    m = _V1_RE.search(stem)
    if m:
        return "v%s" % m.group(1)
    return None


def _family(stem: str) -> str:
    stem = _V2_RE.sub("", stem)
    return _V1_RE.sub("", stem)


def _norm_version(v):
    if v is None:
        return None
    s = str(v).strip()
    if s.startswith("v") or s.startswith("V"):
        s = s[1:]
    return s.replace("_", ".")


def _layer(rel: str) -> str:
    for layer in ("research/archive", "research/current", "research/research/reports",
                  "research/research/methodology", "exports", "research/artifacts"):
        if rel == layer or rel.startswith(layer + "/"):
            return layer
    return "other"


def _load_doc(path: str):
    if not path.endswith(".json"):
        return None
    try:
        return vs.load_json(path)
    except Exception:  # noqa: BLE001
        return None


def build_seed() -> dict:
    bindings = vs.bindings_by_path()
    vintages = vs.load_vintages().get("vintages") or {}
    baseline = vs.load_baseline().get("files") or {}
    entries = []
    scanned = []
    # Stage C 账本载荷目录（research/artifacts）也属于已发布产物，影子必须覆盖；
    # 不并入 vs.ARTIFACT_DIRS，避免影响 Stage A 历史基线 / sidecar 门禁口径。
    for d in vs.ARTIFACT_DIRS + ("research/artifacts",):
        root = os.path.join(vs.ROOT, d)
        if not os.path.isdir(root):
            continue
        for base, _dirs, names in os.walk(root):
            for name in sorted(names):
                if not name.endswith(vs.ARTIFACT_EXTS):
                    continue
                p = os.path.join(base, name)
                rel = vs.posix_rel(p)
                if rel in vs.NON_ARTIFACT_REL:
                    continue
                scanned.append(rel)
    for rel in sorted(scanned):
        p = os.path.join(vs.ROOT, rel)
        fname = os.path.basename(rel)
        stem = _strip_ext(fname)
        fver = _filename_version(stem)
        fam = _family(stem)
        doc = _load_doc(p)
        embedded = {}
        if isinstance(doc, dict):
            for k in vs.GOVERNANCE_FIELDS:
                if k in doc:
                    embedded[k] = doc[k]
        ver = vs.embedded_version(doc) if isinstance(doc, dict) else None
        if ver is None and fver:
            ver = {"field": "filename", "value": fver}
        b = bindings.get(rel)
        vintage_id = None
        vintage_state = "UNBOUND"
        if b:
            vintage_id = b.get("vintage_id")
            vintage_state = b.get("binding_status") or "BOUND"
        else:
            vid_emb, _src = vs.resolve_embedded_vintage(rel, doc if isinstance(doc, dict) else None)
            if vid_emb:
                vintage_id = vid_emb
                vintage_state = "EMBEDDED"
        sha = vs.sha256_file(p)
        entries.append({
            "artifact_id": fam,
            "family": fam,
            "label": fver or "unversioned",
            "filename_version": fver,
            "path": rel,
            "layer": _layer(rel),
            "kind": "markdown" if rel.endswith(".md") else "json",
            "sha256": sha,
            "bytes": os.path.getsize(p),
            "version_id": "sha256:" + sha,
            "embedded_version": ver,
            "embedded_governance_fields": embedded,
            "vintage_id": vintage_id,
            "vintage_state": vintage_state,
            "in_historical_baseline": rel in baseline and baseline.get(rel) == sha,
        })
    by_layer = {}
    for e in entries:
        by_layer[e["layer"]] = by_layer.get(e["layer"], 0) + 1
    families = {}
    for e in entries:
        families[e["family"]] = families.get(e["family"], 0) + 1
    return {
        "schema_version": "v0_1",
        "mode": "SHADOW",
        "generated_by": "research/scripts/build_shadow_ledger_v0_1.py",
        "note": "Stage A 影子账本种子：并行生成、不切换/不删除旧表；"
                "条目只来自文件系统 / sidecar 绑定 / 产物内嵌治理字段。",
        "entry_count": len(entries),
        "coverage_by_layer": dict(sorted(by_layer.items())),
        "distinct_families": len(families),
        "entries": entries,
    }


# ─────────────────────────── 差异比对 ───────────────────────────

def _diff(registry, record, field, legacy, shadow, kind):
    return {"registry": registry, "record": record, "field": field,
            "legacy": legacy, "shadow": shadow, "kind": kind}


def _cmp(registry, record, field, legacy, shadow, diffs, kind=None):
    if legacy == shadow:
        return
    if kind is None:
        if legacy is None:
            kind = "missing_in_legacy"
        elif shadow is None:
            kind = "missing_in_shadow"
        else:
            kind = "mismatch"
    diffs.append(_diff(registry, record, field, legacy, shadow, kind))


def compare_pointers(seed, shadow_by_path):
    doc = vs.load_json(os.path.join(vs.ROOT, "research/current/POINTERS.json"))
    pointers = doc.get("pointers") or {}
    diffs = []
    matched = 0
    for key, p in sorted(pointers.items()):
        rel = p.get("file")
        e = shadow_by_path.get(rel)
        if not e:
            diffs.append(_diff("POINTERS", key, "file", rel, None, "missing_in_shadow"))
            continue
        matched += 1
        # 版本：指针 version vs 影子（优先内嵌版本字段，其次文件名版本）
        shadow_ver = None
        if e.get("embedded_version"):
            shadow_ver = e["embedded_version"]["value"]
        elif e.get("filename_version"):
            shadow_ver = e["filename_version"]
        _cmp("POINTERS", key, "version", _norm_version(p.get("version")),
             _norm_version(shadow_ver), diffs)
        # market_snapshot 的 resolved_snapshot 对应影子里的快照文件
        if "resolved_snapshot" in p:
            snap = p.get("resolved_snapshot")
            hits = [x["path"] for x in seed["entries"]
                    if os.path.basename(x["path"]).startswith(str(snap))]
            shadow_snap = os.path.splitext(os.path.basename(hits[0]))[0] if hits else None
            _cmp("POINTERS", key, "resolved_snapshot", snap, shadow_snap, diffs)
        if e["artifact_id"] != key:
            diffs.append(_diff("POINTERS", key, "artifact_id", key, e["artifact_id"],
                               "representation_difference"))
        for f in ("status", "must_match_src_import"):
            if f in p:
                diffs.append(_diff("POINTERS", key, f, p[f], None, "missing_in_shadow"))
    return {
        "legacy_record_count": len(pointers),
        "shadow_matched_records": matched,
        "difference_count": len(diffs),
        "differences": diffs,
    }


def compare_consumption(seed, shadow_by_path):
    doc = vs.load_json(os.path.join(vs.CONTRACTS, "consumption_manifest.json"))
    arts = doc.get("artifacts") or []
    diffs = []
    matched = 0
    for art in arts:
        rel = art["file"]
        e = shadow_by_path.get(rel)
        if not e:
            diffs.append(_diff("consumption_manifest", art["key"], "file", rel, None,
                               "missing_in_shadow"))
            continue
        matched += 1
        _cmp("consumption_manifest", art["key"], "sha256", art.get("sha256"),
             e["sha256"], diffs)
        _cmp("consumption_manifest", art["key"], "family", art.get("family"),
             e["family"], diffs)
        _cmp("consumption_manifest", art["key"], "version", art.get("version"),
             e.get("embedded_version"), diffs)
        if art["key"] != e["artifact_id"]:
            diffs.append(_diff(
                "consumption_manifest", art["key"], "key", art["key"],
                "%s (label=%s)" % (e["artifact_id"], e["label"]),
                "representation_difference"))
        for f in ("alias", "declared_allowlisted", "consumers", "imports"):
            if f in art:
                diffs.append(_diff("consumption_manifest", art["key"], f,
                                   art[f], None, "missing_in_shadow"))
    return {
        "legacy_record_count": len(arts),
        "shadow_matched_records": matched,
        "manifest_summary": doc.get("summary"),
        "difference_count": len(diffs),
        "differences": diffs,
    }


def _shadow_families(seed):
    fams = {}
    for e in seed["entries"]:
        p = e["path"]
        if p.startswith("research/current/"):
            prefix = "research/current"
        elif p.startswith("research/research/reports/"):
            prefix = "research/research/reports"
        else:
            prefix = os.path.dirname(p)
        key = "%s::%s" % (prefix, e["family"])
        fams.setdefault(key, set()).add(os.path.basename(p))
    return fams


def compare_family_baseline(seed, shadow_by_path):
    path = os.path.join(vs.CONTRACTS, "artifact_family_baseline.json")
    doc = vs.load_json(path)
    families = doc.get("families") or {}
    additions = doc.get("additions") or []
    diffs = []
    matched = 0
    sh_fams = _shadow_families(seed)
    for key, files in sorted(families.items()):
        want = set(files)
        got = sh_fams.get(key, set())
        if not got:
            diffs.append(_diff("artifact_family_baseline", key, "family", sorted(want),
                               None, "missing_in_shadow"))
            continue
        if want == got:
            matched += 1
            continue
        for f in sorted(want - got):
            diffs.append(_diff("artifact_family_baseline", key, "files", f, None,
                               "missing_in_shadow"))
        for f in sorted(got - want):
            diffs.append(_diff("artifact_family_baseline", key, "files", None, f,
                               "extra_in_shadow"))
    # 基线里的 additions（新增版本登记）
    for add in additions:
        key = add.get("family")
        rel_dir, fam = (key.split("::", 1) + ["", ""])[:2] if key else ("", "")
        rel = "%s/%s" % (rel_dir, add.get("file"))
        e = shadow_by_path.get(rel)
        record = "%s (%s)" % (key, add.get("file"))
        if not e:
            diffs.append(_diff("artifact_family_baseline", record, "file", rel, None,
                               "missing_in_shadow"))
            continue
        _cmp("artifact_family_baseline", record, "family", fam, e["family"], diffs)
        for f in ("added_at", "reason"):
            if f in add:
                diffs.append(_diff("artifact_family_baseline", record, f, add[f], None,
                                   "missing_in_shadow"))
    # 影子中不在基线的族（archive / exports / methodology / snapshots 等）
    for key in sorted(set(sh_fams) - set(families)):
        diffs.append(_diff("artifact_family_baseline", key, "family",
                           None, sorted(sh_fams[key]), "extra_in_shadow"))
    return {
        "legacy_record_count": len(families),
        "shadow_matched_records": matched,
        "baseline_additions": len(additions),
        "shadow_family_count": len(sh_fams),
        "difference_count": len(diffs),
        "differences": diffs,
    }


def compare_archive(seed, shadow_by_path):
    doc = vs.load_json(os.path.join(vs.ROOT, "research/archive/MANIFEST.json"))
    entries = doc.get("entries") or []
    diffs = []
    matched = 0
    meta_fields = ("as_of", "generated_at", "original_path", "superseded_by",
                   "referenced_by_src", "referenced_by_nontest_scripts",
                   "referenced_by_test_scripts", "reason", "status")
    for ent in entries:
        rel = ent.get("archived_path")
        record = rel or ent.get("kind")
        e = shadow_by_path.get(rel)
        if not e:
            diffs.append(_diff("archive_manifest", record, "archived_path", rel, None,
                               "missing_in_shadow"))
            continue
        matched += 1
        _cmp("archive_manifest", record, "sha256", ent.get("sha256"), e["sha256"], diffs)
        _cmp("archive_manifest", record, "size_bytes", ent.get("size_bytes"),
             e["bytes"], diffs)
        _cmp("archive_manifest", record, "family", ent.get("family"), e["family"], diffs)
        _cmp("archive_manifest", record, "filename_version", ent.get("filename_version"),
             e["filename_version"], diffs)
        emb_ver = (e.get("embedded_governance_fields") or {}).get("artifact_version")
        _cmp("archive_manifest", record, "artifact_version", ent.get("artifact_version"),
             emb_ver, diffs)
        for f in meta_fields:
            if f in ent:
                diffs.append(_diff("archive_manifest", record, f, ent[f], None,
                                   "missing_in_shadow"))
    return {
        "legacy_record_count": len(entries),
        "shadow_matched_records": matched,
        "difference_count": len(diffs),
        "differences": diffs,
    }


def build_report(seed) -> dict:
    shadow_by_path = {e["path"]: e for e in seed["entries"]}
    # 影子覆盖率 vs 四套登记表涉及的文件
    ptr = vs.load_json(os.path.join(vs.ROOT, "research/current/POINTERS.json"))
    cm = vs.load_json(os.path.join(vs.CONTRACTS, "consumption_manifest.json"))
    fb = vs.load_json(os.path.join(vs.CONTRACTS, "artifact_family_baseline.json"))
    am = vs.load_json(os.path.join(vs.ROOT, "research/archive/MANIFEST.json"))
    ptr_files = {p["file"] for p in (ptr.get("pointers") or {}).values()}
    cm_files = {a["file"] for a in (cm.get("artifacts") or [])}
    fb_files = set()
    for key, files in (fb.get("families") or {}).items():
        d = key.split("::", 1)[0] if "::" in key else ""
        for f in files:
            fb_files.add("%s/%s" % (d, f))
    am_files = {e["archived_path"] for e in (am.get("entries") or [])}
    union = ptr_files | cm_files | fb_files | am_files
    uncovered = sorted(f for f in union if f not in shadow_by_path)
    report = {
        "report_version": "v0_1",
        "generated_by": "research/scripts/build_shadow_ledger_v0_1.py",
        "mode": "SHADOW（只比对，不切换/不删除旧表）",
        "seed_summary": {
            "entry_count": seed["entry_count"],
            "coverage_by_layer": seed["coverage_by_layer"],
            "distinct_families": seed["distinct_families"],
        },
        "registry_file_coverage": {
            "POINTERS": {"files": len(ptr_files),
                         "covered": len(ptr_files & set(shadow_by_path))},
            "consumption_manifest": {"files": len(cm_files),
                                     "covered": len(cm_files & set(shadow_by_path))},
            "artifact_family_baseline": {"families": len(fb.get("families") or {}),
                                         "files": len(fb_files),
                                         "covered": len(fb_files & set(shadow_by_path))},
            "archive_MANIFEST": {"files": len(am_files),
                                 "covered": len(am_files & set(shadow_by_path))},
            "union_files": len(union),
            "union_covered": len(union & set(shadow_by_path)),
            "uncovered": uncovered,
        },
        "vs_pointers": compare_pointers(seed, shadow_by_path),
        "vs_consumption_manifest": compare_consumption(seed, shadow_by_path),
        "vs_artifact_family_baseline": compare_family_baseline(seed, shadow_by_path),
        "vs_archive_manifest": compare_archive(seed, shadow_by_path),
    }
    return report


def render_md(report) -> str:
    lines = []
    a = lines.append
    a("# Stage A 影子账本差异报告（v0_1）")
    a("")
    a("> 自动生成：`research/scripts/build_shadow_ledger_v0_1.py`。影子模式：只并行生成与比对，")
    a("> **未切换、未删除**任何旧登记表 / 门禁。字段级差异见下（JSON 全量见 "
      "`research/shadow_ledger/diff_report_v0_1.json`）。")
    a("")
    a("## 1. 覆盖率")
    a("")
    s = report["seed_summary"]
    a("- 影子账本条目：**%d**（按层：%s；distinct families=%d）"
      % (s["entry_count"], json.dumps(s["coverage_by_layer"], ensure_ascii=False,
                                      sort_keys=True), s["distinct_families"]))
    cov = report["registry_file_coverage"]
    for name in ("POINTERS", "consumption_manifest", "artifact_family_baseline",
                 "archive_MANIFEST"):
        c = cov[name]
        if "families" in c:
            a("- %s：%d families / %d files；影子覆盖 %d files"
              % (name, c["families"], c["files"], c["covered"]))
        else:
            a("- %s：%d files；影子覆盖 %d" % (name, c["files"], c["covered"]))
    a("- 四表并集文件：%d，影子覆盖 %d，未覆盖 %d %s"
      % (cov["union_files"], cov["union_covered"], len(cov["uncovered"]),
         cov["uncovered"] if cov["uncovered"] else ""))
    a("")
    for title, key in (
            ("2. vs POINTERS", "vs_pointers"),
            ("3. vs consumption_manifest", "vs_consumption_manifest"),
            ("4. vs artifact_family_baseline", "vs_artifact_family_baseline"),
            ("5. vs archive MANIFEST", "vs_archive_manifest")):
        sec = report[key]
        a("## " + title)
        a("")
        a("- 旧表记录数：%d；影子匹配记录：%d；字段级差异：%d"
          % (sec["legacy_record_count"], sec["shadow_matched_records"],
             sec["difference_count"]))
        if not sec["differences"]:
            a("- 无字段级差异。")
            a("")
            continue
        a("")
        a("| # | record | field | kind | legacy | shadow |")
        a("|---|---|---|---|---|---|")
        for i, d in enumerate(sec["differences"], 1):
            lv = json.dumps(d["legacy"], ensure_ascii=False, sort_keys=True)
            sv = json.dumps(d["shadow"], ensure_ascii=False, sort_keys=True)
            if len(lv) > 160:
                lv = lv[:157] + "..."
            if len(sv) > 160:
                sv = sv[:157] + "..."
            a("| %d | %s | %s | %s | `%s` | `%s` |"
              % (i, d["record"], d["field"], d["kind"],
                 lv.replace("|", "\\|"), sv.replace("|", "\\|")))
        a("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    seed = build_seed()
    report = build_report(seed)
    md = render_md(report)
    payloads = {
        SEED_PATH: vs.dump_json(seed),
        DIFF_JSON_PATH: vs.dump_json(report),
        DIFF_MD_PATH: md,
    }
    if a.write:
        for path, text in payloads.items():
            vs.write_text_lf(path, text)
            print("已写 %s" % vs.posix_rel(path))
        print("影子覆盖 %d 条；差异：POINTERS=%d · consumption=%d · baseline=%d · archive=%d"
              % (seed["entry_count"], report["vs_pointers"]["difference_count"],
                 report["vs_consumption_manifest"]["difference_count"],
                 report["vs_artifact_family_baseline"]["difference_count"],
                 report["vs_archive_manifest"]["difference_count"]))
        return 0
    fails = []
    for path, want in payloads.items():
        if not os.path.isfile(path):
            fails.append("缺影子产物 %s" % vs.posix_rel(path))
            continue
        with io.open(path, encoding="utf-8", newline="") as fh:
            got = fh.read()
        if got != want:
            fails.append("影子产物过期/不一致 %s（请重跑 --write）" % vs.posix_rel(path))
    if fails:
        for f in fails:
            print("FAIL: " + f)
        return 1
    print("PASS: 影子账本一致（%d 条；差异：POINTERS=%d · consumption=%d · baseline=%d · archive=%d）"
          % (seed["entry_count"], report["vs_pointers"]["difference_count"],
             report["vs_consumption_manifest"]["difference_count"],
             report["vs_artifact_family_baseline"]["difference_count"],
             report["vs_archive_manifest"]["difference_count"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
