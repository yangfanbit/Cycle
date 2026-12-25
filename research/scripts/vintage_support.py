# -*- coding: utf-8 -*-
"""vintage_support.py —— 数据 vintage 绑定 / 门禁状态 / 写前 pre-flight（Stage A）。

设计依据：`docs/DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md`（Path A/C）与
`docs/DESIGN_RESEARCH_DELIVERY_REBUILD_v0_2.md` Stage A。

硬约束：
- 已发布产物逐字节不改：旧产物只通过 sidecar 绑定；
- 不编造指纹：V1 旧库已丢失 → `LOST_IRREPRODUCIBLE`，sha 字段保持 null；
- 门禁先按显式退出码 / 专用标记分类，再走原正则（避免 `history_scan.db`
  出现在输出里被误吞成 `ENV_MISSING`）；
- 新产物缺 vintage → `VINTAGE_UNBOUND`（红）；历史基线只豁免既有路径与 sha。
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPTS_DIR))
CONTRACTS = os.path.join(ROOT, "contracts")
VINTAGES_PATH = os.path.join(CONTRACTS, "data_vintages.json")
BINDINGS_PATH = os.path.join(CONTRACTS, "artifact_vintage_bindings.json")
BASELINE_PATH = os.path.join(CONTRACTS, "artifact_vintage_baseline.json")
SCAN_DB = os.path.join(ROOT, "research", "database", "history_scan.db")
SCAN_DB_REL = "research/database/history_scan.db"

# 显式退出码：gate.py 在正则分类之前先看这些码
EXIT_VINTAGE_FROZEN = 20
EXIT_VINTAGE_MISMATCH = 21
EXIT_VINTAGE_UNBOUND = 22

STATUS_FROZEN = "VINTAGE_FROZEN"
STATUS_MISMATCH = "VINTAGE_MISMATCH"
STATUS_UNBOUND = "VINTAGE_UNBOUND"
STATUS_OK = "OK"
STATUS_SKIP_ENV = "SKIP_ENV"
STATUS_BASELINE_EXEMPT = "BASELINE_EXEMPT"
STATUS_BINDING_SHA_MISMATCH = "BINDING_SHA_MISMATCH"

AVAILABILITY_ENUM = ("AVAILABLE", "LOST_IRREPRODUCIBLE", "LOCAL_ONLY", "AT_RISK")
BINDING_STATUS_ENUM = ("FROZEN_VINTAGE_LOST", "VINTAGE_FROZEN", "VINTAGE_MISMATCH", "VINTAGE_UNBOUND")

# 参与历史基线扫描的目录（相对仓库根）
ARTIFACT_DIRS = (
    "research/current",
    "research/research/reports",
    "research/archive",
    "exports",
    "research/research/methodology",
)
ARTIFACT_EXTS = (".json", ".md")
# 登记表 / 非产物文件不纳入“已发布产物”基线
NON_ARTIFACT_REL = {
    "research/current/POINTERS.json",
    "research/archive/MANIFEST.json",
}
GOVERNANCE_FIELDS = (
    "artifact_version",
    "timeline_export_version",
    "index_version",
    "current_candidates_version",
    "status",
    "supersedes",
    "supersedes_note",
)


def posix_rel(path: str, root: str = ROOT) -> str:
    return os.path.relpath(os.path.abspath(path), root).replace(os.sep, "/")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: str):
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def dump_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def write_text_lf(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    data = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    if not data.endswith(b"\n"):
        data += b"\n"
    with open(path, "wb") as fh:
        fh.write(data)


def load_vintages() -> dict:
    if not os.path.isfile(VINTAGES_PATH):
        return {"vintages": {}}
    return load_json(VINTAGES_PATH)


def load_bindings() -> dict:
    if not os.path.isfile(BINDINGS_PATH):
        return {"bindings": []}
    return load_json(BINDINGS_PATH)


def bindings_by_path() -> dict:
    doc = load_bindings()
    out = {}
    for b in doc.get("bindings") or []:
        out[b.get("artifact")] = b
    return out


def load_baseline() -> dict:
    if not os.path.isfile(BASELINE_PATH):
        return {"files": {}}
    return load_json(BASELINE_PATH)


# ─────────────────────────── DB manifest / 指纹 ───────────────────────────

def compute_db_manifest(db_path: str = SCAN_DB) -> dict:
    """依据库内统计生成稳定 manifest（不含时间戳/绝对路径）。"""
    con = sqlite3.connect("file:%s?mode=ro" % db_path, uri=True)
    try:
        tables = sorted(r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"))
        by_all, by_ok, rows_ok, dr = {}, {}, {}, {}
        for kind, cnt in con.execute(
                "SELECT kind, COUNT(*) FROM scan_series GROUP BY kind ORDER BY kind"):
            by_all[kind] = cnt
        for kind, cnt, rows, mn, mx in con.execute(
                "SELECT kind, COUNT(*), COALESCE(SUM(rows),0), MIN(first_date), MAX(last_date) "
                "FROM scan_series WHERE status='OK' AND rows>0 GROUP BY kind ORDER BY kind"):
            by_ok[kind] = cnt
            rows_ok[kind] = rows
            dr[kind] = {"first_date": mn, "last_date": mx}
        d = con.execute(
            "SELECT COUNT(*), MIN(trade_date), MAX(trade_date) FROM scan_daily").fetchone()
    finally:
        con.close()
    return {
        "schema": "threec-history-scan-manifest-v1",
        "file_size_bytes": os.path.getsize(db_path),
        "tables": tables,
        "series_by_kind_all": by_all,
        "series_by_kind_ok_rows_gt0": by_ok,
        "rows_by_kind_ok": rows_ok,
        "date_ranges_by_kind_ok": dr,
        "scan_daily": {"rows": d[0], "first_date": d[1], "last_date": d[2]},
    }


def manifest_sha256(manifest: dict) -> str:
    raw = json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def db_fingerprint(db_path: str = SCAN_DB, with_file_sha: bool = False) -> dict:
    if not os.path.exists(db_path):
        return {"state": "ABSENT", "db_path": SCAN_DB_REL}
    try:
        manifest = compute_db_manifest(db_path)
        msha = manifest_sha256(manifest)
    except sqlite3.Error:
        # 不是 history_scan 结构（或损坏）→ 无法识别，交给调用方按未登记处理
        manifest = None
        msha = None
    fp = {
        "state": "PRESENT",
        "db_path": SCAN_DB_REL,
        "file_size_bytes": os.path.getsize(db_path),
        "manifest": manifest,
        "manifest_sha256": msha,
    }
    if with_file_sha:
        fp["file_sha256"] = sha256_file(db_path)
    return fp


def resolve_db_vintage(db_path: str = SCAN_DB, fingerprint: dict = None) -> dict:
    fp = fingerprint or db_fingerprint(db_path)
    if fp.get("state") == "ABSENT":
        return {"state": "DB_ABSENT", "vintage_id": None, "fingerprint": fp}
    for vid, v in (load_vintages().get("vintages") or {}).items():
        if v.get("manifest_sha256") == fp.get("manifest_sha256"):
            return {"state": "MATCH", "vintage_id": vid,
                    "availability": v.get("availability"), "fingerprint": fp}
        if fp.get("file_sha256") and v.get("db_sha256") == fp.get("file_sha256"):
            return {"state": "MATCH", "vintage_id": vid,
                    "availability": v.get("availability"), "fingerprint": fp}
    return {"state": "UNRECOGNIZED", "vintage_id": None, "fingerprint": fp}


# ─────────────────────────── 产物 vintage 判定 ───────────────────────────

def embedded_version(doc: dict):
    if not isinstance(doc, dict):
        return None
    for key in ("artifact_version", "timeline_export_version", "index_version",
                "current_candidates_version"):
        if key in doc and isinstance(doc[key], (str, int, float)):
            return {"field": key, "value": doc[key]}
    return None


_DERIVED_SUFFIXES = ("_view.json", "_evidence.json")


def resolve_embedded_vintage(rel: str, doc=None):
    """解析产物内嵌 `data_vintage`（新版本 V2 产物）。

    派生文件（`*_view.json` / `*_evidence.json`）自身不重复写治理字段时，
    继承同族主产物（去掉 `_view` / `_evidence` 后缀的兄弟文件）的内嵌 vintage。
    返回 (vintage_id, source)；无则 (None, None)。
    """
    vintages = load_vintages().get("vintages") or {}
    if isinstance(doc, dict) and isinstance(doc.get("data_vintage"), dict):
        vid = doc["data_vintage"].get("vintage_id")
        if vid in vintages:
            return vid, "embedded_data_vintage"
    for suf in _DERIVED_SUFFIXES:
        if rel.endswith(suf):
            main_rel = rel[:-len(suf)] + ".json"
            main_path = os.path.join(ROOT, main_rel)
            if not os.path.isfile(main_path):
                continue
            try:
                mdoc = load_json(main_path)
            except Exception:  # noqa: BLE001
                mdoc = None
            if isinstance(mdoc, dict) and isinstance(mdoc.get("data_vintage"), dict):
                vid = mdoc["data_vintage"].get("vintage_id")
                if vid in vintages:
                    return vid, "embedded_data_vintage_inherited"
    return None, None


def evaluate_artifact(path: str, db_state: dict = None) -> dict:
    """返回该产物在 Stage A 的 vintage 判定（不改任何文件）。"""
    rel = posix_rel(path)
    if not os.path.isfile(path):
        return {"artifact": rel, "status": STATUS_UNBOUND, "reason": "产物文件不存在"}
    sha = sha256_file(path)
    bindings = bindings_by_path()
    if rel in bindings:
        b = bindings[rel]
        base = {"artifact": rel, "sha256": sha, "vintage_id": b.get("vintage_id"),
                "binding_status": b.get("binding_status"), "source": "sidecar_binding"}
        if b.get("sha256") != sha:
            return dict(base, status=STATUS_BINDING_SHA_MISMATCH,
                        reason="产物字节与绑定表登记的 sha256 不一致（疑似就地改写）")
        vint = (load_vintages().get("vintages") or {}).get(b.get("vintage_id"))
        if not vint:
            return dict(base, status=STATUS_UNBOUND, reason="绑定的 vintage_id 不在登记表")
        if b.get("binding_status") == "FROZEN_VINTAGE_LOST" or \
                vint.get("availability") == "LOST_IRREPRODUCIBLE":
            return dict(base, status=STATUS_FROZEN,
                        reason="绑定旧库 vintage（LOST_IRREPRODUCIBLE）：只跑结构/不变量，不重算")
        db = db_state or resolve_db_vintage()
        if db.get("state") == "MATCH" and db.get("vintage_id") == b.get("vintage_id"):
            return dict(base, status=STATUS_OK, reason="绑定与当前库 fingerprint 一致，可严格重算")
        if db.get("state") == "DB_ABSENT":
            return dict(base, status=STATUS_SKIP_ENV,
                        reason="当前无库；无法重算，不得计为 PASS")
        return dict(base, status=STATUS_MISMATCH,
                    reason="绑定 vintage=%s 与当前库=%s 不一致"
                           % (b.get("vintage_id"), db.get("vintage_id")))

    # 未在 sidecar：允许新产物内嵌 data_vintage；历史基线按 path+sha 豁免
    if path.endswith(".json"):
        try:
            doc = load_json(path)
        except Exception:  # noqa: BLE001
            doc = None
        vid, src = resolve_embedded_vintage(rel, doc if isinstance(doc, dict) else None)
        if vid:
            return {"artifact": rel, "sha256": sha, "vintage_id": vid,
                    "status": STATUS_OK, "source": src,
                    "binding_status": "EMBEDDED",
                    "reason": "payload 内嵌 data_vintage 已登记"
                              if src == "embedded_data_vintage"
                              else "派生文件继承源产物内嵌 data_vintage"}
    baseline = load_baseline().get("files") or {}
    if rel in baseline and baseline[rel] == sha:
        return {"artifact": rel, "sha256": sha, "status": STATUS_BASELINE_EXEMPT,
                "source": "historical_baseline",
                "reason": "Stage A 历史基线（既有产物只读、未绑定 vintage，只拦新增）"}
    if rel in baseline:
        return {"artifact": rel, "sha256": sha, "status": STATUS_UNBOUND,
                "source": "historical_baseline",
                "reason": "历史基线路径的字节已变化且无 vintage 绑定"}
    return {"artifact": rel, "sha256": sha,
            "status": STATUS_UNBOUND, "source": "new_artifact",
            "reason": "新产物缺 vintage 绑定且不在历史基线（须 sidecar 绑定或内嵌 data_vintage）"}


def exit_code_for(verdict: dict) -> int:
    st = verdict.get("status")
    if st == STATUS_FROZEN:
        return EXIT_VINTAGE_FROZEN
    if st == STATUS_MISMATCH:
        return EXIT_VINTAGE_MISMATCH
    if st == STATUS_UNBOUND:
        return EXIT_VINTAGE_UNBOUND
    if st == STATUS_BINDING_SHA_MISMATCH:
        return 1
    return 0


def emit_frozen(verdict: dict) -> None:
    print("VINTAGE_FROZEN: %s · vintage=%s · %s"
          % (verdict.get("artifact"), verdict.get("vintage_id"),
             verdict.get("reason") or "旧库 vintage 已丢失；未重算"))


def emit_blocking(verdict: dict) -> None:
    print("%s: %s · %s" % (verdict.get("status"), verdict.get("artifact"),
                           verdict.get("reason") or ""))


# ─────────────────────────── 写前 pre-flight（G6） ───────────────────────────

class PreflightRefused(RuntimeError):
    pass


def guard_db_write(db_path: str = SCAN_DB, force_after_snapshot: bool = False,
                   purpose: str = "写入") -> dict:
    """写目标 DB 前的 pre-flight。

    - 目标不存在：允许（新建后应登记 vintage）；
    - 目标 fingerprint 命中已登记 `AVAILABLE` vintage：允许（受管工作库，常规增量更新）；
    - `LOCAL_ONLY` 缺 `backup_location + verified_at` → 降级 `AT_RISK`；
    - 未登记 / 指纹不符 / 绑定已丢失：默认拒绝；`force_after_snapshot` 只允许在
      **当前文件已有可核快照登记（backup_location + verified_at）** 时放行。
    """
    if not os.path.exists(db_path):
        return {"allowed": True, "reason": "目标 DB 不存在，允许创建（创建后应登记 vintage）"}
    fp = db_fingerprint(db_path, with_file_sha=True)
    vintages = load_vintages().get("vintages") or {}
    matched = []
    for vid, v in vintages.items():
        if v.get("manifest_sha256") == fp.get("manifest_sha256") or \
                v.get("db_sha256") == fp.get("file_sha256"):
            matched.append((vid, v))
    if matched:
        vid, v = matched[0]
        avail = v.get("availability")
        if avail == "AVAILABLE":
            return {"allowed": True, "vintage_id": vid,
                    "reason": "当前库命中已登记 AVAILABLE vintage，允许受管写入"}
        if avail == "LOCAL_ONLY":
            if v.get("backup_location") and v.get("verified_at"):
                return {"allowed": True, "vintage_id": vid,
                        "reason": "LOCAL_ONLY 且已登记 backup_location + verified_at"}
            if not force_after_snapshot:
                raise PreflightRefused(
                    "REFUSE: %s 命中 LOCAL_ONLY vintage %s 但缺 backup_location / verified_at"
                    " → 降级 AT_RISK；请先补快照登记（或显式 --force-after-snapshot）"
                    % (db_path, vid))
    if force_after_snapshot:
        if matched and any(v.get("backup_location") and v.get("verified_at")
                           for _vid, v in matched):
            return {"allowed": True, "vintage_id": matched[0][0],
                    "reason": "--force-after-snapshot：当前 DB 已有可核快照登记"}
        raise PreflightRefused(
            "REFUSE: --force-after-snapshot 仍拒绝 —— 当前文件必须先落 vintage 记录与快照"
            "（backup_location + verified_at），否则覆盖后不可恢复")
    raise PreflightRefused(
        "REFUSE: %s 的 fingerprint 未登记或与登记不符（sha=%s · manifest=%s）。"
        "→ 默认拒绝覆盖；请先登记当前 DB 的 vintage 快照，确需继续请用 --force-after-snapshot"
        % (db_path, (fp.get("file_sha256") or "")[:16],
           (fp.get("manifest_sha256") or "")[:16]))
