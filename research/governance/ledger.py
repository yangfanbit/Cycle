# -*- coding: utf-8 -*-
"""ledger.py —— Stage C 事件账本核心（每事件一文件、LF、哈希链、checkpoint 投影）。

依据 `docs/DESIGN_RESEARCH_DELIVERY_REBUILD_v0_2.md` §3.2 / §3.3 / §3.4 与 B1/B3/B4：
- 权威形态：`research/ledger/events/<seq:06d>-<TYPE>.json`（UTF-8 无 BOM、LF、单写者锁）；
- `research/registry/ledger.jsonl` 只是生成器拼接的只读视图，不提交；
- 事件类型 7 种：ARTIFACT_PUBLISHED / ALIAS_SET / ARTIFACT_RETRACTED /
  ARTIFACT_FROZEN / VINTAGE_REGISTERED / LEGACY_IMPORTED /
  ARTIFACT_OBSERVED_REF_CORRECTED；
- 单事件 ≤ 8 KB（G1 校验）；`claims` 不进事件，只走 `claims_ref`；
- 别名键 = `(artifact_id, alias)`；`current` / `candidate` 各至多一个；
  `legacy*` 允许并存，必须带 `owner / reason / expires_on`（过期由 G4 判红）；
- `registry/state.json` = checkpoint（through_seq + head_event_sha256 + 投影摘要）。

本模块不修改任何已发布研究产物字节；只读它们做 sha 校验。
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
from datetime import datetime, timezone

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.dirname(os.path.dirname(GOV_DIR))

EVENT_TYPES = (
    "ARTIFACT_PUBLISHED",
    "ALIAS_SET",
    "ARTIFACT_RETRACTED",
    "ARTIFACT_FROZEN",
    "VINTAGE_REGISTERED",
    "LEGACY_IMPORTED",
    "ARTIFACT_OBSERVED_REF_CORRECTED",
)

EVENT_DIR_REL = "research/ledger/events"
OBSERVED_DIR_REL = "research/ledger/observed"
LOCK_REL = "research/ledger/.lock"
REGISTRY_DIR_REL = "research/registry"
STATE_REL = "research/registry/state.json"
CURRENT_REL = "research/registry/current.json"
POINTERS_COMPAT_REL = "research/registry/pointers_compat.json"
LEDGER_JSONL_REL = "research/registry/ledger.jsonl"
GENERATED_TS_REL = "src/data/artifacts.generated.ts"
CONSUMPTION_MAP_REL = "research/migrations/consumption_map_v0_1.json"
CHAIN_COVERAGE_REL = "research/registry/chain_coverage_v0_1.json"
MAX_EVENT_BYTES = 8192
GENESIS_SHA = "0" * 64

FORBIDDEN_NEW_PAYLOAD_FIELDS = ("artifact_version", "status", "supersedes", "supersedes_note")
REPRODUCIBILITY_ENUM = ("FULL", "STRUCTURE_ONLY", "IRREPRODUCIBLE_FROZEN", "UNKNOWN")
VERIFICATION_ENUM = ("VERIFIED", "PROVISIONAL", "UNKNOWN")
FROZEN_KIND_ENUM = ("SUPERSEDED", "GOVERNANCE_FREEZE", "UNFROZEN")

_EVENT_FILE_RE = re.compile(r"^(\d{6})-([A-Z_]+)\.json$")
_VERSION_V2_RE = re.compile(r"^(.+)_v(\d+)_(\d+)(_view|_evidence)?$")
_VERSION_V1_RE = re.compile(r"^(.+)_v(\d+)(_view|_evidence)?$")


class LedgerError(RuntimeError):
    pass


def root(root_dir: str | None = None) -> str:
    if root_dir:
        return os.path.abspath(root_dir)
    return os.path.abspath(os.environ.get("THREEC_GOVERNANCE_ROOT") or DEFAULT_ROOT)


def p(root_dir: str, rel: str) -> str:
    return os.path.join(root(root_dir), rel.replace("/", os.sep))


def posix_rel(path: str, root_dir: str | None = None) -> str:
    return os.path.relpath(os.path.abspath(path), root(root_dir)).replace(os.sep, "/")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def compact_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load_json(path: str):
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write_bytes_lf(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if data.startswith(b"\xef\xbb\xbf"):
        raise LedgerError("拒绝写入带 BOM 的文件：%s" % path)
    if b"\r" in data:
        raise LedgerError("拒绝写入含 CR 的文件（必须 LF）：%s" % path)
    if not data.endswith(b"\n"):
        data += b"\n"
    with open(path, "wb") as fh:
        fh.write(data)


def write_text_lf(path: str, text: str) -> None:
    write_bytes_lf(path, text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8"))


def now_ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


# ─────────────────────────── 身份（artifact_id / label）───────────────────────────

def _slug(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", s)
    return s.strip("_") or "unnamed"


def artifact_identity(rel: str) -> tuple[str, str]:
    """从路径推导稳定 artifact_id 与 label。

    - 普通版本文件：`<base>_v0_4.json` → (`<base>`, `v0_4`)；
    - 派生 view/evidence：`new_theme_radar_v0_9_view.json` →
      (`new_theme_radar_view`, `v0_9`)（B1：同一 artifact_id 下 v0_9/v0_11/v0_12 可并存）；
    - market_snapshots 下按角色消歧：`market_snapshot_<role>_<stem>`；
    - README 等无版本重复文件：按路径 slug 消歧。
    """
    rel = rel.replace("\\", "/")
    base = os.path.basename(rel)
    stem = base[:-5] if base.endswith(".json") else (base[:-3] if base.endswith(".md") else base)
    m = _VERSION_V2_RE.match(stem)
    if m:
        aid = _slug(m.group(1) + (m.group(4) or ""))
        return aid, "v%s_%s" % (m.group(2), m.group(3))
    m = _VERSION_V1_RE.match(stem)
    if m:
        aid = _slug(m.group(1) + (m.group(3) or ""))
        return aid, "v%s" % m.group(2)
    if rel.startswith("research/current/market_snapshots/"):
        rest = rel[len("research/current/market_snapshots/"):]
        parts = rest.split("/")
        if parts == ["index.json"]:
            return "market_snapshot_index", "unversioned"
        if parts == ["README.md"]:
            return "market_snapshots_readme", "unversioned"
        if len(parts) >= 2:
            role = _slug(parts[0])
            return _slug("market_snapshot_%s_%s" % (role, stem)), "unversioned"
    if base == "README.md":
        return _slug(rel[:-3].replace("/", "_")), "unversioned"
    return _slug(stem), "unversioned"


# ─────────────────────────── 事件读写 ───────────────────────────

def event_dir(root_dir: str | None = None) -> str:
    return p(root_dir, EVENT_DIR_REL)


def lock_path(root_dir: str | None = None) -> str:
    return p(root_dir, LOCK_REL)


class WriterLock:
    """单写者目录锁：`mkdir` 原子创建；存在即拒绝并发写。"""

    def __init__(self, root_dir: str | None = None):
        self.path = lock_path(root_dir)
        self.acquired = False

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        try:
            os.mkdir(self.path)
        except FileExistsError:
            raise LedgerError(
                "写锁已存在：%s —— 同一时间只允许一个发布/撤回进程；"
                "确认无并发写者后手工删除该目录" % self.path)
        self.acquired = True
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.acquired:
            try:
                os.rmdir(self.path)
            except OSError:
                pass
            self.acquired = False
        return False


def serialize_event(ev: dict) -> bytes:
    return canonical_json(ev).encode("utf-8")


def event_filename(seq: int, typ: str) -> str:
    return "%06d-%s.json" % (seq, typ)


def make_event(seq: int, prev_sha: str, typ: str, ts: str, **fields) -> dict:
    if typ not in EVENT_TYPES:
        raise LedgerError("未知事件类型：%s" % typ)
    ev = {"seq": int(seq), "prev_event_sha256": prev_sha, "type": typ, "ts": ts}
    ev.update(fields)
    return ev


def load_events(root_dir: str | None = None) -> list[dict]:
    """读取并做基础校验；返回 [{seq,type,filename,path,bytes,sha256,event}]。"""
    d = event_dir(root_dir)
    if not os.path.isdir(d):
        raise LedgerError("账本事件目录不存在：%s" % d)
    names = sorted(n for n in os.listdir(d) if n.endswith(".json"))
    out = []
    prev_seq = 0
    prev_sha = GENESIS_SHA
    for name in names:
        m = _EVENT_FILE_RE.match(name)
        if not m:
            raise LedgerError("事件文件名不合规：%s" % name)
        seq = int(m.group(1))
        ftype = m.group(2)
        if seq != prev_seq + 1:
            raise LedgerError("事件序号不连续：期望 %06d，实得 %s" % (prev_seq + 1, name))
        path = os.path.join(d, name)
        with open(path, "rb") as fh:
            raw = fh.read()
        if raw.startswith(b"\xef\xbb\xbf"):
            raise LedgerError("事件文件含 BOM：%s" % name)
        if b"\r" in raw:
            raise LedgerError("事件文件含 CR（必须 LF）：%s" % name)
        if not raw.endswith(b"\n"):
            raise LedgerError("事件文件缺结尾换行：%s" % name)
        if len(raw) > MAX_EVENT_BYTES:
            raise LedgerError("事件超过 %d 字节：%s（%d）" % (MAX_EVENT_BYTES, name, len(raw)))
        try:
            ev = json.loads(raw.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise LedgerError("事件 JSON 无法解析：%s（%s）" % (name, exc))
        if ev.get("seq") != seq:
            raise LedgerError("事件 seq 字段与文件名不一致：%s" % name)
        if ev.get("type") != ftype:
            raise LedgerError("事件 type 字段与文件名不一致：%s" % name)
        if ev.get("prev_event_sha256") != prev_sha:
            raise LedgerError("事件哈希链断裂：%s（prev=%s 实际应为 %s）"
                              % (name, str(ev.get("prev_event_sha256"))[:16], prev_sha[:16]))
        if "claims" in ev:
            raise LedgerError("事件不得内联 claims[]（必须走 claims_ref）：%s" % name)
        validate_event_required(ev)
        sha = sha256_bytes(raw)
        out.append({"seq": seq, "type": ftype, "filename": name, "path": path,
                    "bytes": raw, "sha256": sha, "event": ev})
        prev_seq = seq
        prev_sha = sha
    return out


def validate_event_required(ev: dict) -> None:
    typ = ev.get("type")
    req = ["seq", "prev_event_sha256", "type", "ts"]
    if typ == "ARTIFACT_PUBLISHED":
        req += ["actor", "artifact_id", "label", "version_id", "sha256", "bytes",
                "path", "builder", "params_hash", "inputs_declared", "reproducibility",
                "verification", "data_vintage", "confidence_summary", "claims_ref"]
    elif typ == "ALIAS_SET":
        req += ["alias", "artifact_id", "label", "previous", "decided_by",
                "decided_at", "reason", "gate_run"]
        if str(ev.get("alias") or "").startswith("legacy"):
            req += ["owner", "expires_on"]
    elif typ == "ARTIFACT_RETRACTED":
        req += ["target_seq", "artifact_id", "label", "reason", "decided_by"]
    elif typ == "ARTIFACT_FROZEN":
        req += ["artifact_id", "label", "frozen_kind", "reason", "decided_by", "review_by"]
    elif typ == "VINTAGE_REGISTERED":
        req += ["vintage_id", "source", "content", "availability", "backup_location",
                "verified_at", "limitations", "recorded_at"]
    elif typ == "LEGACY_IMPORTED":
        req += ["original_path", "sha256", "inferred_label", "inferred_alias",
                "inferred_embedded_fields", "source_registry"]
    elif typ == "ARTIFACT_OBSERVED_REF_CORRECTED":
        req += ["target_seq", "artifact_id", "label",
                "previous_inputs_observed_ref", "inputs_observed_ref",
                "reason", "decided_by"]
    missing = [k for k in req if k not in ev]
    if missing:
        raise LedgerError("事件 %s(seq=%s) 缺必需字段：%s"
                          % (typ, ev.get("seq"), missing))
    if typ == "ARTIFACT_FROZEN" and ev.get("frozen_kind") not in FROZEN_KIND_ENUM:
        raise LedgerError("ARTIFACT_FROZEN frozen_kind 非法：%r" % ev.get("frozen_kind"))
    if typ == "ARTIFACT_PUBLISHED":
        if ev.get("reproducibility") not in REPRODUCIBILITY_ENUM:
            raise LedgerError("reproducibility 非法：%r" % ev.get("reproducibility"))
        if ev.get("verification") not in VERIFICATION_ENUM:
            raise LedgerError("verification 非法：%r" % ev.get("verification"))
        if not isinstance(ev.get("inputs_declared"), list):
            raise LedgerError("inputs_declared 必须是数组")


# ─────────────────────────── 重放 / 投影 ───────────────────────────

def _new_artifact(aid: str, family=None):
    return {"artifact_id": aid, "family": family, "versions": {},
            "aliases": {}, "frozen": [], "retracted": []}


def replay(events: list[dict]) -> dict:
    proj = {"artifacts": {}, "vintages": {}}
    for item in events:
        apply_event(proj, item["event"])
    return proj


def apply_event(proj: dict, ev: dict) -> None:
    typ = ev["type"]
    if True:
        if typ == "VINTAGE_REGISTERED":
            proj["vintages"][ev["vintage_id"]] = {
                "vintage_id": ev["vintage_id"], "source": ev["source"],
                "content": ev["content"], "availability": ev["availability"],
                "backup_location": ev["backup_location"],
                "verified_at": ev["verified_at"], "limitations": ev["limitations"],
                "recorded_at": ev["recorded_at"], "seq": ev["seq"],
            }
        elif typ == "LEGACY_IMPORTED":
            aid = ev.get("artifact_id") or artifact_identity(ev["original_path"])[0]
            label = ev["inferred_label"]
            art = proj["artifacts"].setdefault(aid, _new_artifact(aid, ev.get("family")))
            if art.get("family") is None and ev.get("family"):
                art["family"] = ev.get("family")
            if label in art["versions"]:
                raise LedgerError("版本重复（artifact_id=%s label=%s）" % (aid, label))
            art["versions"][label] = {
                "label": label, "sha256": ev["sha256"],
                "bytes": ev.get("bytes"), "path": ev["original_path"],
                "version_id": "sha256:" + ev["sha256"],
                "status": "LEGACY_IMPORTED",
                "source_event_seq": ev["seq"],
                "family": ev.get("family"), "layer": ev.get("layer"),
                "kind": ev.get("kind"),
                "embedded_version": ev.get("embedded_version"),
                "embedded_governance_fields": ev.get("inferred_embedded_fields") or {},
                "vintage_id": ev.get("vintage_id"),
                "vintage_state": ev.get("vintage_state"),
                "inferred_inputs": ev.get("inferred_inputs") or [],
                "inputs_declared": [],
                "inputs_observed_ref": None,
                "observed_status": "NOT_COLLECTED",
                "reproducibility": "UNKNOWN",
                "verification": "UNKNOWN",
                "data_vintage": ev.get("vintage_id"),
                "confidence_summary": None,
                "claims_ref": None,
            }
        elif typ == "ARTIFACT_PUBLISHED":
            aid = ev["artifact_id"]
            label = ev["label"]
            art = proj["artifacts"].setdefault(aid, _new_artifact(aid, ev.get("family")))
            if label in art["versions"]:
                raise LedgerError("版本重复（artifact_id=%s label=%s）" % (aid, label))
            art["versions"][label] = {
                "label": label, "sha256": ev["sha256"], "bytes": ev["bytes"],
                "path": ev["path"], "version_id": ev["version_id"],
                "status": "PUBLISHED", "source_event_seq": ev["seq"],
                "family": ev.get("family"), "layer": ev.get("layer"),
                "kind": ev.get("kind"),
                "embedded_version": ev.get("embedded_version"),
                "embedded_governance_fields": ev.get("embedded_governance_fields") or {},
                "vintage_id": ev.get("data_vintage"),
                "vintage_state": ev.get("vintage_state"),
                "inferred_inputs": [],
                "inputs_declared": ev["inputs_declared"],
                "inputs_observed_ref": ev.get("inputs_observed_ref"),
                "observed_status": ev.get("observed_status", "NOT_COLLECTED"),
                "unverified_observed": ev.get("unverified_observed") or [],
                "reproducibility": ev["reproducibility"],
                "verification": ev["verification"],
                "data_vintage": ev.get("data_vintage"),
                "confidence_summary": ev.get("confidence_summary"),
                "claims_ref": ev.get("claims_ref"),
                "builder": ev.get("builder"),
                "params_hash": ev.get("params_hash"),
            }
        elif typ == "ALIAS_SET":
            aid = ev["artifact_id"]
            art = proj["artifacts"].get(aid)
            if not art:
                raise LedgerError("ALIAS_SET 指向未知 artifact_id：%s" % aid)
            label = ev["label"]
            if label not in art["versions"]:
                raise LedgerError("ALIAS_SET 指向未知版本：%s@%s" % (aid, label))
            if art["versions"][label].get("status") == "RETRACTED":
                raise LedgerError("ALIAS_SET 不得指向已撤回版本：%s@%s" % (aid, label))
            alias = ev["alias"]
            cur = art["aliases"].get(alias)
            cur_label = cur["label"] if cur else None
            if ev.get("previous") != cur_label:
                raise LedgerError(
                    "ALIAS_SET 乐观并发失败：%s@%s previous=%r 当前=%r"
                    % (aid, alias, ev.get("previous"), cur_label))
            rec = {k: ev.get(k) for k in (
                "alias", "label", "previous", "decided_by", "decided_at",
                "reason", "gate_run", "owner", "expires_on")}
            rec["seq"] = ev["seq"]
            art["aliases"][alias] = rec
        elif typ == "ARTIFACT_RETRACTED":
            aid = ev["artifact_id"]
            label = ev["label"]
            art = proj["artifacts"].get(aid)
            if not art or label not in art["versions"]:
                raise LedgerError("撤回指向未知版本：%s@%s" % (aid, label))
            ver = art["versions"][label]
            if ev.get("target_seq") != ver.get("source_event_seq"):
                raise LedgerError(
                    "撤回 target_seq 不匹配：%s@%s target_seq=%s 实际=%s"
                    % (aid, label, ev.get("target_seq"), ver.get("source_event_seq")))
            ver["status"] = "RETRACTED"
            ver["retracted"] = {"seq": ev["seq"], "reason": ev["reason"],
                                "decided_by": ev["decided_by"]}
            art["retracted"].append({"seq": ev["seq"], "label": label,
                                     "reason": ev["reason"],
                                     "decided_by": ev["decided_by"]})
        elif typ == "ARTIFACT_FROZEN":
            aid = ev["artifact_id"]
            art = proj["artifacts"].get(aid)
            if not art:
                raise LedgerError("冻结指向未知 artifact_id：%s" % aid)
            if ev.get("label") not in art["versions"]:
                raise LedgerError("冻结指向未知版本：%s@%s" % (aid, ev.get("label")))
            art["frozen"].append({
                "seq": ev["seq"], "label": ev["label"],
                "frozen_kind": ev["frozen_kind"], "reason": ev["reason"],
                "decided_by": ev["decided_by"], "review_by": ev.get("review_by"),
            })
        elif typ == "ARTIFACT_OBSERVED_REF_CORRECTED":
            aid = ev["artifact_id"]
            label = ev["label"]
            art = proj["artifacts"].get(aid)
            if not art or label not in art["versions"]:
                raise LedgerError("observed_ref 修正指向未知版本：%s@%s" % (aid, label))
            ver = art["versions"][label]
            if ev.get("target_seq") != ver.get("source_event_seq"):
                raise LedgerError(
                    "observed_ref 修正 target_seq 不匹配：%s@%s target_seq=%s 实际=%s"
                    % (aid, label, ev.get("target_seq"), ver.get("source_event_seq")))
            if ev.get("previous_inputs_observed_ref") != ver.get("inputs_observed_ref"):
                raise LedgerError(
                    "observed_ref 修正 previous 不匹配：%s@%s previous=%r 实际=%r"
                    % (aid, label, ev.get("previous_inputs_observed_ref"),
                       ver.get("inputs_observed_ref")))
            ver["inputs_observed_ref"] = ev["inputs_observed_ref"]
        else:
            raise LedgerError("未处理的事件类型：%s" % typ)


def projection_digest(proj: dict) -> str:
    payload = {"artifacts": proj["artifacts"], "vintages": proj["vintages"]}
    return sha256_bytes(compact_json(payload).encode("utf-8"))


def _latest_frozen(art: dict):
    active = None
    for f in art.get("frozen") or []:
        if f.get("frozen_kind") == "UNFROZEN":
            active = None
        else:
            active = f
    return active


def public_projection(proj: dict, through_seq: int, head_sha: str) -> dict:
    """生成 `current.json`（供 Product/自检；非权威）。"""
    artifacts = {}
    for aid in sorted(proj["artifacts"]):
        art = proj["artifacts"][aid]
        versions = {}
        for label in sorted(art["versions"]):
            v = art["versions"][label]
            versions[label] = {
                k: v.get(k) for k in (
                    "label", "sha256", "bytes", "path", "version_id", "status",
                    "source_event_seq", "family", "layer", "kind", "embedded_version",
                    "vintage_id", "vintage_state", "inputs_declared",
                    "inputs_observed_ref", "observed_status", "reproducibility",
                    "verification", "data_vintage", "confidence_summary",
                    "claims_ref", "retracted")
            }
        aliases = {}
        for alias in sorted(art["aliases"]):
            a = art["aliases"][alias]
            v = versions.get(a["label"]) or {}
            aliases[alias] = {
                "alias": alias, "label": a["label"], "sha256": v.get("sha256"),
                "path": v.get("path"), "legacy": alias.startswith("legacy"),
                "owner": a.get("owner"), "reason": a.get("reason"),
                "expires_on": a.get("expires_on"), "decided_by": a.get("decided_by"),
                "decided_at": a.get("decided_at"), "seq": a.get("seq"),
            }
        current = aliases.get("current")
        legacy = [aliases[a] for a in sorted(aliases) if a.startswith("legacy")]
        candidate = aliases.get("candidate")
        resolution = {"state": "OK" if current else "NO_CURRENT"}
        if current:
            v = versions.get(current["label"]) or {}
            if v.get("status") == "RETRACTED":
                resolution = {"state": "ALIAS_TARGETS_RETRACTED"}
        for leg in legacy:
            if leg.get("expires_on") and str(leg["expires_on"]) < today_iso():
                resolution = {"state": "LEGACY_EXPIRED"}
        if art.get("retracted"):
            resolution.setdefault("retracted_count", len(art["retracted"]))
        frozen = _latest_frozen(art)
        artifacts[aid] = {
            "artifact_id": aid, "family": art.get("family"),
            "current": current, "legacy": legacy, "candidate": candidate,
            "aliases": aliases, "versions": versions,
            "frozen": frozen, "retracted": art.get("retracted") or [],
            "resolution": resolution,
        }
    return {
        "schema_version": "v0_1",
        "generated_by": "research/governance/build_registry.py",
        "through_seq": through_seq,
        "head_sha256": head_sha,
        "artifacts": artifacts,
        "vintages": proj["vintages"],
    }


def load_projection(root_dir: str | None = None):
    events = load_events(root_dir)
    proj = replay(events)
    head = events[-1]["sha256"] if events else GENESIS_SHA
    through = events[-1]["seq"] if events else 0
    return proj, through, head, events


def resolve_alias(proj: dict, artifact_id: str, alias: str):
    art = proj["artifacts"].get(artifact_id)
    if not art:
        return None
    a = art["aliases"].get(alias)
    if not a:
        return None
    v = art["versions"].get(a["label"])
    if not v or v.get("status") == "RETRACTED":
        return None
    return {"artifact_id": artifact_id, "alias": alias, "label": a["label"],
            "sha256": v.get("sha256"), "path": v.get("path"),
            "bytes": v.get("bytes"), "version": v, "alias_record": a}


# ─────────────────────────── G1 / G4 校验 ───────────────────────────

def _observed_paths(root_dir: str, ref: str):
    path = p(root_dir, ref) if not os.path.isabs(ref) else ref
    if not os.path.isfile(path):
        raise LedgerError("inputs_observed_ref 指向的文件不存在：%s" % ref)
    doc = load_json(path)
    obs = doc.get("observed_inputs")
    if not isinstance(obs, list):
        raise LedgerError("observed_inputs 不是数组：%s" % ref)
    return doc, obs


def check_declared_subset_observed(declared: list, observed: list) -> tuple[list, list]:
    """G1：`inputs_declared ⊆ inputs_observed`。返回 (missing, extra)。"""
    obs_shas = {str(o.get("sha256")) for o in observed if o.get("sha256")}
    obs_paths = {str(o.get("path")) for o in observed if o.get("path")}
    missing = []
    declared_shas = set()
    for d in declared or []:
        sha = str(d.get("sha256") or "")
        if sha:
            declared_shas.add(sha)
        ok = False
        if sha and sha in obs_shas:
            ok = True
        if not ok and d.get("path") and str(d.get("path")) in obs_paths:
            ok = True
        if not ok:
            missing.append(d)
    extra = []
    for o in observed or []:
        sha = str(o.get("sha256") or "")
        if sha and sha not in declared_shas:
            extra.append(o)
    return missing, extra


def validate_ledger(root_dir: str | None = None, full: bool = True,
                    today: str | None = None) -> tuple[list[str], list[str], dict]:
    fails, warns = [], []
    stats = {}
    try:
        events = load_events(root_dir)
    except LedgerError as exc:
        return ["事件加载/基础校验失败：%s" % exc], warns, stats
    try:
        proj = replay(events)
    except LedgerError as exc:
        return ["账本重放失败：%s" % exc], warns, stats

    head_sha = events[-1]["sha256"] if events else GENESIS_SHA
    through_seq = events[-1]["seq"] if events else 0
    stats.update({"events": len(events), "through_seq": through_seq,
                  "head_event_sha256": head_sha,
                  "artifacts": len(proj["artifacts"]),
                  "versions": sum(len(a["versions"]) for a in proj["artifacts"].values()),
                  "aliases": sum(len(a["aliases"]) for a in proj["artifacts"].values()),
                  "vintages": len(proj["vintages"])})

    # 版本文件存在性与 sha
    missing_files, sha_mismatch = [], []
    for aid, art in sorted(proj["artifacts"].items()):
        for label, v in sorted(art["versions"].items()):
            fp = p(root_dir, v["path"])
            if not os.path.isfile(fp):
                missing_files.append("%s@%s → %s" % (aid, label, v["path"]))
                continue
            if sha256_file(fp) != v["sha256"]:
                sha_mismatch.append("%s@%s → %s" % (aid, label, v["path"]))
    fails.extend("版本文件不存在：%s" % x for x in missing_files)
    fails.extend("版本文件 sha256 与账本不一致：%s" % x for x in sha_mismatch)
    stats["missing_files"] = len(missing_files)
    stats["sha_mismatch"] = len(sha_mismatch)

    # 别名规则 / legacy 过期 / 撤回目标
    today = today or today_iso()
    legacy_expired = []
    retracted_aliases = []
    for aid, art in sorted(proj["artifacts"].items()):
        for alias, a in sorted(art["aliases"].items()):
            v = art["versions"].get(a["label"])
            if not v:
                fails.append("别名指向不存在版本：%s@%s → %s" % (aid, alias, a["label"]))
                continue
            if v.get("status") == "RETRACTED":
                retracted_aliases.append("%s@%s → %s" % (aid, alias, a["label"]))
            if alias.startswith("legacy"):
                for k in ("owner", "reason", "expires_on"):
                    if not a.get(k):
                        fails.append("legacy 别名缺 %s：%s@%s" % (k, aid, alias))
                exp = a.get("expires_on")
                if exp and str(exp) < today:
                    legacy_expired.append("%s@%s expires_on=%s" % (aid, alias, exp))
    fails.extend("别名指向已撤回版本：%s" % x for x in retracted_aliases)
    fails.extend("legacy 别名已过期（G4 判红）：%s" % x for x in legacy_expired)
    stats["legacy_expired"] = len(legacy_expired)

    # claims_ref / 新产物禁止旧治理字段 / inputs_declared ⊆ inputs_observed
    observed_checked = 0
    observed_missing = 0
    not_collected = 0
    corrections = {}
    for item in events:
        ev = item["event"]
        if ev["type"] == "ARTIFACT_OBSERVED_REF_CORRECTED":
            corrections[(ev["artifact_id"], ev["label"], ev["target_seq"])] = \
                ev["inputs_observed_ref"]
    for item in events:
        ev = item["event"]
        if ev["type"] != "ARTIFACT_PUBLISHED":
            continue
        ref = ev.get("claims_ref")
        if ref:
            cp = p(root_dir, ref)
            if not os.path.isfile(cp):
                fails.append("claims_ref 指向的文件不存在：%s" % ref)
            else:
                try:
                    load_json(cp)
                except Exception as exc:  # noqa: BLE001
                    fails.append("claims_ref JSON 无法解析：%s（%s）" % (ref, exc))
        fp = p(root_dir, ev["path"])
        if os.path.isfile(fp):
            try:
                doc = load_json(fp)
            except Exception:  # noqa: BLE001
                doc = None
            if isinstance(doc, dict):
                bad = [k for k in FORBIDDEN_NEW_PAYLOAD_FIELDS if k in doc]
                if bad:
                    fails.append("G0：新发布产物 %s@%s 仍含旧治理字段 %s"
                                 % (ev["artifact_id"], ev["label"], bad))
        obs_ref = corrections.get(
            (ev["artifact_id"], ev["label"], ev["seq"]),
            ev.get("inputs_observed_ref"))
        declared = ev.get("inputs_declared") or []
        if obs_ref:
            try:
                _doc, observed = _observed_paths(root_dir, obs_ref)
            except LedgerError as exc:
                fails.append(str(exc))
                continue
            missing, extra = check_declared_subset_observed(declared, observed)
            observed_checked += 1
            if missing:
                observed_missing += 1
                fails.append("G1：%s@%s 声明了但实际未读取的 inputs：%s"
                             % (ev["artifact_id"], ev["label"],
                                [m.get("artifact_id") or m.get("path") for m in missing]))
            if extra:
                warns.append("G1 WARN：%s@%s 实际多读了 %d 个未声明输入"
                             % (ev["artifact_id"], ev["label"], len(extra)))
        elif declared:
            not_collected += 1
    stats.update({"observed_checked": observed_checked,
                  "observed_missing_declared": observed_missing,
                  "observed_not_collected": not_collected,
                  "observed_ref_corrections": len(corrections)})

    # state checkpoint 对账
    state_path = p(root_dir, STATE_REL)
    if not os.path.isfile(state_path):
        fails.append("缺少 checkpoint：%s" % STATE_REL)
    else:
        state = load_json(state_path)
        if state.get("through_seq") != through_seq:
            fails.append("state.through_seq=%r ≠ 事件最大 seq=%r"
                         % (state.get("through_seq"), through_seq))
        if state.get("head_event_sha256") != head_sha:
            fails.append("state.head_event_sha256 与最后事件文件 sha 不一致")
        digest = projection_digest(proj)
        if state.get("projection_sha256") != digest:
            fails.append("state.projection_sha256 与全量重放投影不一致")
        stats["state_through_seq"] = state.get("through_seq")
        stats["projection_sha256"] = digest
    return fails, warns, stats


def validate_artifact_for_publish(doc, artifact_id: str) -> list[str]:
    """G0 干跑：新产物不得写旧治理字段（账本别名 > payload 内嵌字段）。"""
    bad = []
    if isinstance(doc, dict):
        for k in FORBIDDEN_NEW_PAYLOAD_FIELDS:
            if k in doc:
                bad.append("新产物禁止写旧治理字段 `%s`（应由账本别名表达）" % k)
    return bad


def append_event(root_dir: str | None, ev: dict) -> dict:
    """把事件写到下一 seq 文件；调用方必须持有 WriterLock。返回记录。"""
    d = event_dir(root_dir)
    os.makedirs(d, exist_ok=True)
    existing = sorted(n for n in os.listdir(d) if n.endswith(".json"))
    if existing:
        last = existing[-1]
        m = _EVENT_FILE_RE.match(last)
        if not m:
            raise LedgerError("最后一个事件文件名不合规：%s" % last)
        last_seq = int(m.group(1))
        with open(os.path.join(d, last), "rb") as fh:
            last_sha = sha256_bytes(fh.read())
    else:
        last_seq, last_sha = 0, GENESIS_SHA
    if ev.get("seq") != last_seq + 1:
        raise LedgerError("append_event seq=%r 应为 %r" % (ev.get("seq"), last_seq + 1))
    if ev.get("prev_event_sha256") != last_sha:
        raise LedgerError("append_event prev_event_sha256 与最后事件不一致")
    raw = serialize_event(ev)
    if len(raw) > MAX_EVENT_BYTES:
        raise LedgerError("事件超过 %d 字节（%d）：拒绝写入" % (MAX_EVENT_BYTES, len(raw)))
    name = event_filename(ev["seq"], ev["type"])
    path = os.path.join(d, name)
    write_bytes_lf(path, raw)
    return {"seq": ev["seq"], "type": ev["type"], "filename": name,
            "path": path, "bytes": raw, "sha256": sha256_bytes(raw), "event": ev}


def next_seq_and_prev(root_dir: str | None) -> tuple[int, str]:
    d = event_dir(root_dir)
    if not os.path.isdir(d):
        return 1, GENESIS_SHA
    existing = sorted(n for n in os.listdir(d) if n.endswith(".json"))
    if not existing:
        return 1, GENESIS_SHA
    last = existing[-1]
    m = _EVENT_FILE_RE.match(last)
    if not m:
        raise LedgerError("最后一个事件文件名不合规：%s" % last)
    with open(os.path.join(d, last), "rb") as fh:
        sha = sha256_bytes(fh.read())
    return int(m.group(1)) + 1, sha
