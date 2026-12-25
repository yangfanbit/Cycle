# -*- coding: utf-8 -*-
"""build_new_theme_radar_v0_12.py —— new_theme_radar 在 V2（HS-2026-12-11）上的确定性重算版本。

## 为什么需要新脚本

- `new_theme_radar_v0_1`–`v0_11` 绑定旧库 `HS-LEGACY-2026-12-03`（已丢失）→ Stage A 冻结为
  `VINTAGE_FROZEN`，不再在 V1 上重算；
- 本产物以**事件/机制**为主（概念篮子引用最少），按 `docs/DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md`
  路径 C 可在 V2 上升版；
- `build_new_theme_radar_v0_1.py` 的 sha256_16 被 `historical_info_events_v0_1.json` 的上游指纹锁定
  → **不改原脚本**，也不改任何旧版本字节；本脚本复用其函数，只产出新版本 `v0_12`。

## 口径（不做的事）

- **不联网重抓**：事件档案（标题 / URL / 原文哈希 / first_seen / presence）逐字段沿用 v0_11；
- **在 HS-2026-12-11 上重算**：交易日历、时点基准（basis_day / observe_from / time_certainty）、
  逐板块行情观察（market_of）与状态机（classify）；
- **显式标注缺失的概念篮子观察**：V2 的 `concept_basket = 0` → 任何 `CPT_*` 观察逐条标
  `NOT_AVAILABLE_IN_VINTAGE`（`vintage_observations` 汇总 + 事件 `markets` 记录 + `gaps`），
  **不用代理 / 今日成分补造，也不静默少算**；
- **确定性**：不写运行时刻时间戳；同一输入连续两次生成逐字节一致。

用法：
  python research/scripts/build_new_theme_radar_v0_12.py --write
  python research/scripts/build_new_theme_radar_v0_12.py --check
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sqlite3
import sys

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import vintage_support as vs  # noqa: E402
import build_new_theme_radar_v0_1 as B  # noqa: E402

V2_ID = "HS-2026-12-11"
BASE_NAME = "new_theme_radar_v0_11"
OUT_NAME = "new_theme_radar_v0_12"
CPT_STATUS = "NOT_AVAILABLE_IN_VINTAGE"
CPT_ABSENT_REASON = (
    "HS-2026-12-11 的 concept_basket = 0（V2 重建未包含概念篮子；V1 成员快照已永久丢失）"
    "→ 该观察标 NOT_AVAILABLE_IN_VINTAGE；不以代理或今日成分补造，也不静默少算"
)

BASE_MAIN = os.path.join(B.CURRENT, BASE_NAME + ".json")
BASE_EVIDENCE = os.path.join(B.CURRENT, BASE_NAME + "_evidence.json")
OUT_MAIN = os.path.join(B.CURRENT, OUT_NAME + ".json")
OUT_VIEW = os.path.join(B.CURRENT, OUT_NAME + "_view.json")
OUT_EVIDENCE = os.path.join(B.CURRENT, OUT_NAME + "_evidence.json")
ARCHIVE_ONLY_GAP = "本次列表页未再出现（可能已翻页下沉）→ 历史记录保留，不视为删除"


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _v2_registered():
    vint = (vs.load_vintages().get("vintages") or {}).get(V2_ID)
    if not vint:
        raise SystemExit("FAIL: contracts/data_vintages.json 未登记 %s" % V2_ID)
    if vint.get("availability") != "AVAILABLE":
        raise SystemExit("FAIL: %s 不是 AVAILABLE（%r）" % (V2_ID, vint.get("availability")))
    return vint


def _data_vintage_block(vint):
    return {
        "vintage_id": V2_ID,
        "db": vint.get("db_path"),
        "db_sha256": vint.get("db_sha256"),
        "manifest_sha256": vint.get("manifest_sha256"),
        "as_of": B.iso(vint.get("as_of")),
        "series_counts": vint.get("series_counts"),
        "concept_basket_policy": vint.get("concept_basket_policy"),
        "scope": vint.get("scope"),
        "reproducibility": vint.get("reproducibility"),
    }


def _check_base_integrity():
    if not os.path.isfile(BASE_MAIN):
        raise SystemExit("FAIL: 底稿缺失 %s" % vs.posix_rel(BASE_MAIN))
    rel = vs.posix_rel(BASE_MAIN)
    b = vs.bindings_by_path().get(rel)
    if b and b.get("sha256") != _sha256(BASE_MAIN):
        raise SystemExit("FAIL: 底稿 %s 字节与 sidecar 绑定不一致（疑似被改写）" % rel)


def _missing_market(sid, link, as_of):
    return {
        "board_series": sid,
        "board_name": link.get("board_name"),
        "relation": link.get("relation"),
        "as_of": as_of,
        "window": None,
        "board_ret_pct": None,
        "bench_ret_pct": None,
        "excess_pp": None,
        "observation_trading_days": 0,
        "breadth": None,
        "drift": None,
        "status": CPT_STATUS,
        "gaps": [
            "概念篮子序列 %s 在数据 vintage %s 中不存在（concept_basket=0；成员快照已丢失）"
            "→ 该观察标 NOT_AVAILABLE_IN_VINTAGE，不用代理或今日成分补造" % (sid, V2_ID)],
        "vintage_observation_status": CPT_STATUS,
        "vintage_id": V2_ID,
        "concept_basket_policy": "ABSENT",
        "missing_reason": "SERIES_ABSENT_IN_VINTAGE",
    }


def _build_doc(base, con, cal, as_of, valid_series, vint):
    """以 v0_11 事件档案为底稿，在 V2 上重算时点 / 行情观察 / 状态机。"""
    doc = copy.deepcopy(base)
    events = doc.get("events") or []
    pub_counts = {}
    for e in events:
        pub = e.get("evidence") or {}
        pd_ = (pub.get("published") or {}).get("date") if isinstance(pub.get("published"), dict) else None
        if pd_:
            pub_counts[pd_] = pub_counts.get(pd_, 0) + 1

    missing_observations = []
    planned = 0
    computed = 0
    uncertain_with_links = 0

    for e in events:
        src = B.SRC_BY_ID.get((e.get("source") or {}).get("id")) or {}
        sem = ((src.get("time_field") or {}).get("semantics")) or "UNKNOWN"
        pub = (e.get("evidence") or {}).get("published")
        conflict = B.date_conflict_of(e.get("event_date"), pub, sem, pub_counts)
        tb = B.time_basis_of(e.get("event_date"), cal, pub, sem, conflict)
        t = e.get("time") or {}
        t.update({
            "time_field_semantics": sem,
            "time_certainty": tb["time_certainty"],
            "precise_time_rejected": tb["precise_time_rejected"],
            "date_conflict": tb["date_conflict"],
            "reaction_basis": tb["rule"],
            "basis_day": tb["basis_day"],
            "observe_from": tb["observe_from"],
            "note": tb["note"],
        })
        e["time"] = t

        links = e.get("theme_links") or []
        markets, done = [], set()
        if links and tb["time_certainty"] == "UNCERTAIN":
            uncertain_with_links += 1
        if links and tb["time_certainty"] != "UNCERTAIN":
            for L in links:
                sid = L["board_series"]
                if sid in done:
                    continue
                done.add(sid)
                planned += 1
                if sid not in valid_series:
                    m = _missing_market(sid, L, as_of)
                    markets.append(m)
                    kws = sorted({x.get("keyword") for x in links
                                  if x.get("board_series") == sid and x.get("keyword")})
                    missing_observations.append({
                        "event_id": e.get("event_id"),
                        "event_date": e.get("event_date"),
                        "board_series": sid,
                        "board_name": L.get("board_name"),
                        "relation": L.get("relation"),
                        "theme_tags": sorted({x.get("theme_tag") for x in links
                                              if x.get("board_series") == sid
                                              and x.get("theme_tag")}),
                        "keywords": kws,
                        "status": CPT_STATUS,
                        "reason": CPT_ABSENT_REASON,
                    })
                else:
                    m = B.market_of(con, cal, sid, tb["basis_day"],
                                    tb["observe_from"], as_of)
                    m["board_name"], m["relation"] = L["board_name"], L["relation"]
                    markets.append(m)
                    computed += 1
            B.attach_assessments(markets)
        e["markets"] = markets
        e["market_recomputed"] = bool(links and tb["time_certainty"] != "UNCERTAIN")

        if as_of:
            status, base_gaps = B.classify(e, as_of)
        else:
            status, base_gaps = "INSUFFICIENT", ["无行情基准日"]
        gaps = list(base_gaps)
        if tb["time_certainty"] == "UNCERTAIN":
            gaps = ["时点不确定：%s → 不计算数值化事件反应"
                    % (conflict or {}).get("note")] + gaps
        for m in markets:
            for g in m.get("gaps") or []:
                if g not in gaps:
                    gaps.append(g)
        if e.get("presence") == "HISTORICAL_ONLY" and ARCHIVE_ONLY_GAP not in gaps:
            gaps.append(ARCHIVE_ONLY_GAP)
        e["status"] = status
        e["gaps"] = gaps
        e["review"] = B.review_of(e.get("title") or "", status)

    # ── coverage / summary：与 v0_1 build() 同口径重算（页面抓取记录沿用底稿）──
    cov = dict(doc.get("coverage") or {})
    pages = cov.get("pages_fetched") or []
    failures = cov.get("failures") or []
    uniq = events
    dates = [e.get("event_date") for e in uniq]
    by_doc_class = B._count_by(uniq, lambda e: e.get("doc_class"))
    by_certainty = B._count_by(uniq, lambda e: (e.get("time") or {}).get("time_certainty"))
    date_conflicts = {}
    for e in uniq:
        c = (e.get("time") or {}).get("date_conflict")
        if not c:
            continue
        g = date_conflicts.setdefault(c["kind"], {"events": 0, "max_abs_days": 0,
                                                  "shared_values": {}})
        g["events"] += 1
        d_ = c.get("delta_days")
        if isinstance(d_, int):
            g["max_abs_days"] = max(g["max_abs_days"], abs(d_))
        if c["kind"] == "BULK_MIGRATION_ARTIFACT":
            g["shared_values"][c["published_date"]] = c.get("shared_by")
    cov.update({
        "date_range": [min(dates), max(dates)] if dates else None,
        "events": len(uniq),
        "by_source": {sid: sum(1 for e in uniq if (e.get("source") or {}).get("id") == sid)
                      for sid in B.SRC_BY_ID},
        "historical_only": sum(1 for e in uniq if e.get("presence") == "HISTORICAL_ONLY"),
        "by_doc_class": by_doc_class,
        "by_time_certainty": by_certainty,
        "date_conflicts": date_conflicts,
        "limits": B.coverage_limits(uniq, pages, failures),
        "evidence_kinds": B._count_by(uniq, lambda e: (e.get("evidence") or {}).get("kind")),
        "event_date_sources": B._count_by(
            uniq, lambda e: (e.get("time") or {}).get("event_date_source")),
        "reaction_bases": B._count_by(
            uniq, lambda e: (e.get("time") or {}).get("reaction_basis")),
    })
    doc["coverage"] = cov

    by_status = {}
    for e in uniq:
        by_status[e.get("status")] = by_status.get(e.get("status"), 0) + 1
    review_counts = {}
    for e in uniq:
        v = (e.get("review") or {}).get("verdict")
        if v:
            review_counts[v] = review_counts.get(v, 0) + 1
    routine_groups = {}
    for e in uniq:
        n = e.get("nature") or {}
        if n.get("kind") != "ROUTINE_RECURRING":
            continue
        for kw, _ in B.ROUTINE_PATTERNS:
            if kw in (e.get("title") or ""):
                routine_groups.setdefault(kw, []).append(e)
                n["repeat_group"] = kw
                break
    for kw, evs in routine_groups.items():
        for e in evs:
            e["nature"]["repeat_count"] = len(evs)
            e["nature"]["repeat_note"] = (
                "同一机制（%s）在本产物中重复出现 %d 次；每次事件**分别计数**，不合并、不删除"
                % (kw, len(evs)))
    by_nature, by_direction = {}, {}
    for e in uniq:
        k = (e.get("nature") or {}).get("kind")
        if k:
            by_nature[k] = by_nature.get(k, 0) + 1
        for d in (e.get("research_directions") or []):
            by_direction[d] = by_direction.get(d, 0) + 1
    doc["summary"] = {
        "events": len(uniq), "by_status": by_status,
        "candidates": by_status.get("CANDIDATE", 0),
        "candidates_are": "EVENTS_NOT_THEMES",
        "by_presence": {
            "IN_LATEST_LIST": sum(1 for e in uniq if e.get("presence") == "IN_LATEST_LIST"),
            "HISTORICAL_ONLY": sum(1 for e in uniq if e.get("presence") == "HISTORICAL_ONLY")},
        "review_verdicts": review_counts,
        "by_nature": by_nature,
        "by_direction": by_direction,
        "by_theme_tag": B._count_by(uniq, lambda e: None, multi="theme_tags"),
        "by_doc_class": by_doc_class,
        "low_signal_events": sum(1 for e in uniq
                                 if e.get("doc_class") in B.LOW_SIGNAL_DOC_CLASSES),
        "routine_repeat_groups": {k: len(v) for k, v in routine_groups.items()},
    }

    # ── 缺失概念篮子观察的汇总（逐条列出，不静默少算）──
    refs = {}
    for kw in (doc.get("theme_keywords") or []):
        sid = kw.get("board_series")
        if str(sid or "").startswith("CPT_"):
            refs.setdefault(sid, {"theme_keywords": [], "research_directions": [],
                                  "events": []})["theme_keywords"].append(kw.get("keyword"))
    for d in (doc.get("research_directions") or []):
        for sid in d.get("series") or []:
            if str(sid).startswith("CPT_"):
                refs.setdefault(sid, {"theme_keywords": [], "research_directions": [],
                                      "events": []})["research_directions"].append(d.get("direction"))
    for obs in missing_observations:
        refs.setdefault(obs["board_series"], {"theme_keywords": [], "research_directions": [],
                                              "events": []})["events"].append(obs["event_id"])
    missing_series = []
    for sid in sorted(refs):
        r = refs[sid]
        missing_series.append({
            "series_id": sid,
            "kind": "concept_basket",
            "status": CPT_STATUS,
            "reason": CPT_ABSENT_REASON,
            "referenced_by": {
                "theme_keywords": sorted(set(r["theme_keywords"])),
                "research_directions": sorted(set(r["research_directions"])),
                "events": sorted(set(r["events"])),
            },
        })
    doc["vintage_observations"] = {
        "vintage_id": V2_ID,
        "concept_basket_policy": vint.get("concept_basket_policy"),
        "status_enum": ["OBSERVED_IN_VINTAGE", CPT_STATUS],
        "note": ("V2 概念篮子为 0：任何 CPT_* 观察逐条列出并标 NOT_AVAILABLE_IN_VINTAGE，"
                 "不用代理或今日成分补造，也不静默少算；受影响事件状态如实降为 INSUFFICIENT。"),
        "missing_series": missing_series,
        "observations_missing": missing_observations,
        "counts": {
            "planned_observations": planned,
            "computed_observations": computed,
            "not_available_in_vintage": len(missing_observations),
            "events_with_missing_observation": len({o["event_id"] for o in missing_observations}),
            "uncertain_events_no_numeric": uncertain_with_links,
        },
    }

    doc["artifact_version"] = "0.12"
    doc["supersedes"] = BASE_NAME + ".json"
    doc["as_of"] = as_of
    doc["generated_at"] = None
    doc["data_vintage"] = _data_vintage_block(vint)
    doc["rebuild"] = {
        "base_artifact": vs.posix_rel(BASE_MAIN),
        "base_sha256": _sha256(BASE_MAIN),
        "base_vintage_id": "HS-LEGACY-2026-12-03",
        "data_vintage_id": V2_ID,
        "script": "research/scripts/build_new_theme_radar_v0_12.py",
        "no_network_fetch": True,
        "deterministic": True,
        "method": ("沿用 v0_11 事件档案（标题 / URL / 原文哈希 / first_seen / presence 不改）；"
                   "在 HS-2026-12-11 上重算交易日历、时点基准、逐板块行情观察与状态机；"
                   "V2 缺失的 CPT_* 概念篮子观察显式标 NOT_AVAILABLE_IN_VINTAGE"),
        "preserved_from_base": ["events 的标题 / URL / 来源 / 原文哈希 / first_seen / last_seen / "
                                "presence / theme_links / research_directions / theme_tags / nature",
                                "coverage 的页面抓取记录（pages_fetched / failures / carried_over）"],
        "recomputed_on_v2": ["as_of", "time（basis_day / observe_from / time_certainty）",
                             "markets（逐板块行情观察）", "status / gaps / review",
                             "coverage 派生计数与 limits", "summary 计数"],
    }
    return doc


def _evidence_out(base_evidence, dv):
    out = copy.deepcopy(base_evidence)
    out["data_vintage"] = dv
    return out


def _build_view(doc):
    return B.derive_view(doc)


def _dump_main_view(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=False) + "\n")


def _dump_evidence(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def _open_v2():
    if not os.path.exists(B.SCAN_DB):
        return None, None, None
    fp = vs.db_fingerprint(B.SCAN_DB)
    if fp.get("state") != "PRESENT":
        return None, None, None
    resolved = vs.resolve_db_vintage(B.SCAN_DB, fp)
    if resolved.get("state") != "MATCH" or resolved.get("vintage_id") != V2_ID:
        raise SystemExit(
            "VINTAGE_MISMATCH: 当前 history_scan.db 不是已登记的 %s（state=%s · vintage=%s）"
            % (V2_ID, resolved.get("state"), resolved.get("vintage_id")))
    con = sqlite3.connect("file:%s?mode=ro" % B.SCAN_DB, uri=True)
    try:
        cal = B._cal(con)
        as_of = cal[-1] if cal else None
        valid = {r[0] for r in con.execute(
            "select series_id from scan_series where kind in ('industry_board','concept_basket')")}
    finally:
        con.close()
    return cal, as_of, valid


def write():
    existing = [p for p in (OUT_MAIN, OUT_VIEW, OUT_EVIDENCE) if os.path.exists(p)]
    if existing:
        print("FAIL: 目标已存在：%s" % "、".join(os.path.basename(p) for p in existing))
        return 1
    _check_base_integrity()
    vint = _v2_registered()
    if not os.path.exists(B.SCAN_DB):
        print("FAIL: 缺 history_scan.db，无法在 %s 上重算" % V2_ID)
        return 1
    cal, as_of, valid = _open_v2()
    if not cal:
        print("FAIL: 交易日历为空，无法重算")
        return 1
    base = _load(BASE_MAIN)
    base_ev = _load(BASE_EVIDENCE)
    con = sqlite3.connect("file:%s?mode=ro" % B.SCAN_DB, uri=True)
    try:
        doc = _build_doc(base, con, cal, as_of, valid, vint)
    finally:
        con.close()
    dv = doc["data_vintage"]
    ev_out = _evidence_out(base_ev, dv)
    view = _build_view(doc)
    _dump_main_view(OUT_MAIN, doc)
    _dump_main_view(OUT_VIEW, view)
    _dump_evidence(OUT_EVIDENCE, ev_out)
    vo = doc["vintage_observations"]
    print("已生成 %s（%d 字节）" % (vs.posix_rel(OUT_MAIN), os.path.getsize(OUT_MAIN)))
    print("已生成 %s（%d 字节）" % (vs.posix_rel(OUT_VIEW), os.path.getsize(OUT_VIEW)))
    print("已生成 %s（%d 字节）" % (vs.posix_rel(OUT_EVIDENCE), os.path.getsize(OUT_EVIDENCE)))
    print("vintage=%s · as_of=%s · events=%d · by_status=%s"
          % (V2_ID, as_of, len(doc["events"]), json.dumps(doc["summary"]["by_status"],
                                                           ensure_ascii=False, sort_keys=True)))
    print("概念篮子观察：planned=%d · computed=%d · NOT_AVAILABLE_IN_VINTAGE=%d · 受影响事件=%d · 缺失序列=%s"
          % (vo["counts"]["planned_observations"], vo["counts"]["computed_observations"],
             vo["counts"]["not_available_in_vintage"],
             vo["counts"]["events_with_missing_observation"],
             [x["series_id"] for x in vo["missing_series"]]))
    return 0


def check():
    errs = []
    _check_base_integrity()
    vint = _v2_registered()
    for p in (OUT_MAIN, OUT_VIEW, OUT_EVIDENCE):
        if not os.path.isfile(p):
            print("FAIL: 产物不存在：%s" % vs.posix_rel(p))
            return 1
    doc = _load(OUT_MAIN)
    view = _load(OUT_VIEW)
    ev_out = _load(OUT_EVIDENCE)

    # 1) vintage 内嵌与登记一致
    dv = doc.get("data_vintage") or {}
    want_dv = _data_vintage_block(vint)
    if dv != want_dv:
        errs.append("data_vintage 与 contracts/data_vintages.json 登记不一致")
    if (ev_out.get("data_vintage") or {}) != dv:
        errs.append("evidence 文件的 data_vintage 与主产物不一致")
    if doc.get("as_of") != B.iso(vint.get("as_of")):
        errs.append("as_of 与 %s 登记不一致（%r）" % (V2_ID, doc.get("as_of")))

    # 2) 原有结构/不变量/禁用词/时点口径/状态机（复用原模块 check，选最新 = v0_12）
    buf_rc = B.check()
    if buf_rc != 0:
        errs.append("原模块 check() 未通过（见上方输出）")

    # 3) CPT 缺失观察必须显式标注且完整（不静默少算）
    vo = doc.get("vintage_observations") or {}
    obs_missing = vo.get("observations_missing") or []
    missing_pairs = {(o.get("event_id"), o.get("board_series")) for o in obs_missing}
    actual_pairs = set()
    planned = computed = 0
    for e in doc.get("events") or []:
        links = e.get("theme_links") or []
        cert = (e.get("time") or {}).get("time_certainty")
        if not links or cert == "UNCERTAIN":
            continue
        sids = list(dict.fromkeys(L.get("board_series") for L in links))
        for sid in sids:
            planned += 1
            ms = [m for m in (e.get("markets") or []) if m.get("board_series") == sid]
            if str(sid).startswith("CPT_"):
                actual_pairs.add((e.get("event_id"), sid))
                if len(ms) != 1:
                    errs.append("%s 缺 %s 的显式缺失观察记录" % (e.get("event_id"), sid))
                    continue
                m = ms[0]
                if m.get("status") != CPT_STATUS or m.get("vintage_observation_status") != CPT_STATUS:
                    errs.append("%s/%s 未标 %s（status=%r）"
                                % (e.get("event_id"), sid, CPT_STATUS, m.get("status")))
                for k in ("window", "board_ret_pct", "bench_ret_pct", "excess_pp", "drift"):
                    if m.get(k) is not None:
                        errs.append("%s/%s 标缺失却仍有 %s=%r"
                                    % (e.get("event_id"), sid, k, m.get(k)))
                if not any(CPT_STATUS in g for g in (m.get("gaps") or [])):
                    errs.append("%s/%s 缺显式 gap 说明" % (e.get("event_id"), sid))
                if e.get("status") != "INSUFFICIENT":
                    errs.append("%s 含缺失概念篮子观察但状态为 %s（应为 INSUFFICIENT）"
                                % (e.get("event_id"), e.get("status")))
            else:
                computed += 1
    if actual_pairs != missing_pairs:
        errs.append("vintage_observations.observations_missing 与实际缺失对不上（差集 %s）"
                    % sorted(actual_pairs ^ missing_pairs)[:6])
    cnt = vo.get("counts") or {}
    if cnt.get("planned_observations") != planned:
        errs.append("planned_observations 与实际不一致（产物 %r vs 实际 %d）"
                    % (cnt.get("planned_observations"), planned))
    if cnt.get("computed_observations") != computed:
        errs.append("computed_observations 与实际不一致（产物 %r vs 实际 %d）"
                    % (cnt.get("computed_observations"), computed))
    if cnt.get("not_available_in_vintage") != len(obs_missing):
        errs.append("not_available_in_vintage 与逐条清单长度不一致")
    if computed + len(obs_missing) != planned:
        errs.append("观察计数不守恒：computed + missing != planned")
    if cnt.get("events_with_missing_observation") != len({p[0] for p in actual_pairs}):
        errs.append("events_with_missing_observation 与实际不一致")
    # 登记表里引用的 CPT_* 必须全部在 missing_series 里列出
    ref_cpt = set()
    for kw in doc.get("theme_keywords") or []:
        if str(kw.get("board_series") or "").startswith("CPT_"):
            ref_cpt.add(kw["board_series"])
    for d in doc.get("research_directions") or []:
        for sid in d.get("series") or []:
            if str(sid).startswith("CPT_"):
                ref_cpt.add(sid)
    ref_cpt |= {sid for _eid, sid in actual_pairs}
    listed = {x.get("series_id") for x in (vo.get("missing_series") or [])}
    if not ref_cpt <= listed:
        errs.append("missing_series 未覆盖全部 CPT_* 引用：缺 %s" % sorted(ref_cpt - listed))
    for x in vo.get("missing_series") or []:
        if x.get("status") != CPT_STATUS:
            errs.append("missing_series %s 状态非 %s" % (x.get("series_id"), CPT_STATUS))

    # 4) 本地有 V2 库 → 逐字节复算（无库时显式 SKIP，不静默）
    recomputed = False
    if os.path.exists(B.SCAN_DB):
        cal, as_of, valid = _open_v2()
        if not cal:
            errs.append("history_scan.db 存在但交易日历为空")
        else:
            base = _load(BASE_MAIN)
            con = sqlite3.connect("file:%s?mode=ro" % B.SCAN_DB, uri=True)
            try:
                want = _build_doc(base, con, cal, as_of, valid, vint)
            finally:
                con.close()
            if json.dumps(want, ensure_ascii=False, sort_keys=True) != \
               json.dumps(doc, ensure_ascii=False, sort_keys=True):
                errs.append("主产物与 V2 重算结果不一致（需重跑 --write）")
            want_view = _build_view(want)
            if json.dumps(want_view, ensure_ascii=False, sort_keys=True) != \
               json.dumps(view, ensure_ascii=False, sort_keys=True):
                errs.append("展示包与 V2 重算派生结果不一致")
            base_ev = _load(BASE_EVIDENCE)
            want_ev = _evidence_out(base_ev, want["data_vintage"])
            if json.dumps(want_ev, ensure_ascii=False, sort_keys=True) != \
               json.dumps(ev_out, ensure_ascii=False, sort_keys=True):
                errs.append("证据文件与底稿 + data_vintage 不一致")
            recomputed = True

    # 5) 三个文件的 vintage 判定：主产物/证据内嵌；展示包继承主产物
    for p in (OUT_MAIN, OUT_EVIDENCE, OUT_VIEW):
        v = vs.evaluate_artifact(p)
        if v.get("status") != vs.STATUS_OK or not str(v.get("source") or "").startswith(
                "embedded_data_vintage"):
            errs.append("%s 的 vintage 判定非内嵌 %s：%s（%s）"
                        % (os.path.basename(p), V2_ID, v.get("status"), v.get("source")))

    if errs:
        for e in errs[:20]:
            print("FAIL " + e)
        print("--check：%d 项 FAIL" % len(errs))
        return 1
    scope = ("V2 内嵌 data_vintage / 原模块全部结构断言 / CPT 缺失观察逐条标注与计数守恒")
    scope += " / V2 逐字节复算" if recomputed else " / SKIP 逐字节复算（缺 history_scan.db，CI 环境）"
    print("PASS: new_theme_radar v0_12 一致（%s · as_of %s · %d 事件 · CPT 缺失观察 %d 条 / 缺失序列 %s）"
          % (scope, doc.get("as_of"), len(doc.get("events") or []),
             len(obs_missing), [x["series_id"] for x in vo.get("missing_series") or []]))
    return 0


def main(argv):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    return write() if a.write else check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
