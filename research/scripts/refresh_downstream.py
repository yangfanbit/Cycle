#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""refresh_downstream.py —— **canonical 变更后，一次跑完所有下游 + 一致性自检**。

## 为什么需要它（2026-10-11 实测，R02-03 那轮踩出来的）

canonical DB 变更后，下游是一条**多层嵌入投影**的链：

```
DB（canonical）
  → ① lifecycle / drivers   build_lifecycle_from_intake_v0_2.py
  → ② canonical export      batch_auto_research.py
  → ③④ SA research/explanations —— **人工升版**（v0_14 起改为单脚本
      build_structural_analogy_v0_N.py；旧 research/explanation 双脚本命名已废弃，
      不再由 --apply 自动执行，C12 在 --check 中明确提示）
  → ⑤ 快照 candidates 投影    project_sa_to_candidates_v0_N.py
  → ⑥ 快照 objects 投影       project_cc_to_objects_v0_1.py
  → ⑦ Market Snapshot       build_market_snapshot_v0_1.py
  → ⑧ 产品侧                structuralAnalogy.ts / buildProvenance.ts / themeColors.ts / 计数断言
```

**每一层都嵌入了上游的投影**，所以 DB 一变，**每一层都要重跑**。
此前**全靠手工按序执行**，而**每一层都硬编码了上游版本** ——
R02-03 那一轮我在**三处**各踩一次：

| # | 坑 | 后果 | 是否有报错 |
|---|---|---|---|
| 1 | `batch_auto_research.RULES` 白名单**漏登记新 rule** | 导出**静默少 2 条 Campaign**（57 → 55） | ❌ 无 |
| 2 | 产品侧 **7 处**硬编码 `explanations_v0_10`（含 `buildProvenance.ts`） | 产品仍读旧 SA | ❌ 无 |
| 3 | 投影器 `SA_ARTIFACT_REL` 硬编码 v0_10 | 快照回指旧 SA | ❌ 无 |

**三个坑的共同点：不报错。** 所以本脚本的重点**不是「按序跑」**，
而是**「跑之前先把这三类不一致查出来」**。

## 用法

    python research/scripts/refresh_downstream.py --check    # 只做前置自检（不写任何文件）
    python research/scripts/refresh_downstream.py --apply    # 按序跑 + 跑后自检

★ `--check` 是**只读**的，应作为每次 DB 变更后的**第一件事**。
★ 版本号**自动发现**（扫 reports 目录取最大 N），不硬编码 —— 从根上避免坑 2/3。
★ C12：`--apply` 会执行的每一步（含跑后校验器）所引用的脚本必须真实存在且语法可解析，
  缺失/不可解析即 FAIL —— 避免「`--check` 绿、`--apply` 却因脚本不存在而失败」。

## 边界

- **不写 DB**（DB 由 canonicalization 脚本写）· 不改 `schema.sql` / `contracts/`
- **不签发快照**（快照以 DRAFT 生成；CANONICAL 需人工 `--reviewer`）
- 不改任何**旧版本** artifact（升版 = 新版写新文件）
"""

import argparse
import glob
import io
import json
import os
import re
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
DB = os.path.join(ROOT, "research", "database", "cycle_research.db")
REPORTS = os.path.join(ROOT, "research", "research", "reports")
SNAPDIR = os.path.join(ROOT, "research", "current", "market_snapshots")
EXPORT = os.path.join(ROOT, "exports", "timeline_export_v1.json")
POINTERS = os.path.join(ROOT, "research", "current", "POINTERS.json")
OBJECT_REGISTRY = os.path.join(ROOT, "contracts", "object_change_registry.json")

OK, FAIL, WARN = "PASS", "FAIL", "WARN"
_results = []


def rep(level, code, msg):
    _results.append((level, code, msg))
    print("  %-4s %-6s %s" % (level, code, msg))


def read(p):
    with io.open(p, encoding="utf-8") as fh:
        return fh.read()


def load(p):
    return json.loads(read(p))


def latest_version(pattern, group=1):
    """扫目录取最大版本号（**不硬编码**）。"""
    best = None
    for p in glob.glob(pattern):
        m = re.search(r"_v0_(\d+)\.json$", os.path.basename(p))
        if m:
            n = int(m.group(1))
            if best is None or n > best[0]:
                best = (n, p)
    return best  # (n, path) 或 None


def db_object_ids():
    import sqlite3
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("SELECT campaign_id FROM campaigns")
    c = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT campaign_id FROM campaigns WHERE campaign_id LIKE 'RC-%'")
    rc = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT DISTINCT rule_id FROM campaigns WHERE rule_id IS NOT NULL")
    rules = sorted(r[0] for r in cur.fetchall())
    cur.execute("SELECT name FROM themes WHERE parent_theme_id IS NULL")
    roots = sorted(r[0] for r in cur.fetchall())
    conn.close()
    return c, rc, rules, roots


def check_pointers():
    """C11（A-3 / B-1）：POINTERS.json 的每个 key 必须解析到存在文件，且与 src 实际 import 一致。

    ★ B-1 已把 POINTERS.json 升为 AGENTS.md §4 的唯一指针，故本项默认 `error`；
      过渡期可用 `THREEC_C11_SEVERITY=warn` 临时降级（不改变判定，只改报红方式）。
    ★ 只增检查：不触碰 C0–C10，也不改任何产物。
    """
    severity = os.environ.get("THREEC_C11_SEVERITY", "error").strip().lower()
    bad = []
    if not os.path.isfile(POINTERS):
        bad.append("POINTERS.json 不存在（%s）" % os.path.relpath(POINTERS, ROOT))
    else:
        pointers = (load(POINTERS) or {}).get("pointers") or {}
        if not pointers:
            bad.append("POINTERS.json 没有任何 pointer")
        imported = set()
        try:
            sys.path.insert(0, SCRIPT_DIR)
            import audit_consumption_refs as audit
            imported = {r["file"] for r in audit.scan()["artifacts"]}
        except Exception as exc:  # noqa: BLE001
            bad.append("无法扫描 src/ 消费清单：%s" % exc)
        for key, entry in sorted(pointers.items()):
            rel = entry.get("file")
            if not rel:
                bad.append("%s 缺 file 字段" % key)
                continue
            if not os.path.isfile(os.path.join(ROOT, rel)):
                bad.append("%s 指向的文件不存在：%s" % (key, rel))
                continue
            if entry.get("must_match_src_import") and imported and rel not in imported:
                bad.append("%s 指向 %s，但 src/ 没有 import（指针与消费不一致）" % (key, rel))
    if bad:
        rep(FAIL if severity == "error" else WARN, "C11", "指针一致性：%s" % "；".join(bad))
    else:
        rep(OK, "C11", "POINTERS.json 全部 key 解析到存在文件，且与 src/ 实际 import 一致")


_REG_REQUIRED_FIELDS = ("object_id", "change_type", "reason", "basis", "date", "round")
_REG_ACTIVE_TYPES = {"BASELINE", "ADD", "RENAME"}
_REG_INACTIVE_TYPES = {"RETIRE", "MERGE", "SPLIT"}


def check_object_registry(export_ids, registry_path=None):
    """C0：对象集合变动必须逐条登记（对象总数允许增长，不再要求恒为 89）。

    - 每条登记必须有 object_id / change_type / reason / basis / date / round；
    - 现行集合（export.campaigns + export.research_candidates）里的每个对象都必须在
      登记表中处于活跃状态（BASELINE / ADD / RENAME，且未被后续 RETIRE / MERGE / SPLIT）；
    - 登记为非活跃（退役 / 合并 / 拆分 / RENAME 的 previous_object_id）的对象不得出现在
      现行集合 —— 恢复须新增 ADD 条目，不得改写旧条目；
    - 未登记的新增或删除均判 FAIL。entries 按追加顺序生效，同一 object_id 以最后一条为准。
    """
    path = registry_path or OBJECT_REGISTRY
    rel = os.path.relpath(path, ROOT)
    issues = []
    stats = {"entries": 0, "active": 0, "inactive": 0}
    if not os.path.isfile(path):
        return ["登记表不存在：%s" % rel], stats
    try:
        doc = load(path)
    except Exception as exc:  # noqa: BLE001
        return ["登记表无法解析：%s（%s）" % (rel, exc)], stats
    entries = doc.get("entries") if isinstance(doc, dict) else None
    if not isinstance(entries, list) or not entries:
        return ["登记表缺少非空 entries 数组：%s" % rel], stats

    state = {}
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            issues.append("entries[%d] 不是对象" % i)
            continue
        missing = [k for k in _REG_REQUIRED_FIELDS
                   if not isinstance(entry.get(k), str) or not entry.get(k).strip()]
        if missing:
            issues.append("entries[%d] 缺/空字段：%s" % (i, missing))
            continue
        ct = entry["change_type"].strip().upper()
        if ct not in (_REG_ACTIVE_TYPES | _REG_INACTIVE_TYPES):
            issues.append("entries[%d]（%s）change_type 非法：%r"
                          % (i, entry["object_id"], entry["change_type"]))
            continue
        date_s = entry["date"].strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_s):
            issues.append("entries[%d]（%s）date 非 YYYY-MM-DD：%r"
                          % (i, entry["object_id"], entry["date"]))
            continue
        oid = entry["object_id"].strip()
        if ct == "RENAME":
            prev = entry.get("previous_object_id")
            if not isinstance(prev, str) or not prev.strip():
                issues.append("entries[%d]（%s）RENAME 缺 previous_object_id" % (i, oid))
            elif prev.strip() == oid:
                issues.append("entries[%d]（%s）previous_object_id 与 object_id 相同" % (i, oid))
            else:
                state[prev.strip()] = "inactive"
        state[oid] = "active" if ct in _REG_ACTIVE_TYPES else "inactive"

    stats["entries"] = len(entries)
    active = {k for k, v in state.items() if v == "active"}
    inactive = {k for k, v in state.items() if v == "inactive"}
    stats["active"] = len(active)
    stats["inactive"] = len(inactive)

    actual = set(export_ids)
    unregistered = sorted(actual - set(state))
    missing_active = sorted(active - actual)
    resurrected = sorted(actual & inactive)
    if unregistered:
        issues.append("现行集合中有 %d 个对象未在登记表登记：%s" % (len(unregistered), unregistered))
    if missing_active:
        issues.append("登记为活跃但不在现行集合（疑似未登记退役/改名）：%s" % missing_active)
    if resurrected:
        issues.append("登记为退役/合并/拆分但仍出现在现行集合（恢复须新增登记条目）：%s" % resurrected)
    return issues, stats


# ================================================================ 前置自检（只读）

def preflight():
    print("=" * 78)
    print("① 前置自检（只读）—— 目的是**在跑之前**发现三类「不报错」的不一致")
    print("=" * 78)

    camp, rcs_db, db_rules, db_roots = db_object_ids()
    # ★ 基线取自 **export**（= 产品看到的世界）：
    #   DB `campaigns` 表只有 Campaign；**RC 来自 intake 包**，不在该表里。
    exp0 = load(EXPORT)
    db_camp = list(camp)                      # ★ 先留存 DB 侧（下一步会被 export 覆盖）
    camp = [c["campaign_id"] for c in exp0["campaigns"]]
    rcs = [c["campaign_id"] for c in exp0["research_candidates"]]
    n_objects = len(camp) + len(rcs)
    print("  DB: Campaign(表)=%d · rule=%d · 根主题=%d" % (len(camp), len(db_rules), len(db_roots)))
    print("  export 基线: Campaign=%d · RC=%d · 对象合计=**%d**" % (len(camp), len(rcs), n_objects))
    print()

    # ---- 坑 1：export 的 RULES 白名单是否覆盖 DB 的全部 rule ----
    src = read(os.path.join(SCRIPT_DIR, "batch_auto_research.py"))
    m = re.search(r"^RULES\s*=\s*\[(.*?)\]", src, re.S | re.M)
    listed = set(re.findall(r'"([a-z_]+)"', m.group(1))) if m else set()
    # RULES 里写的是常量名，展开成 rule_id
    for name, val in re.findall(r'^([A-Z_]+_RULE)\s*=\s*"([a-z_]+)"', src, re.M):
        pass
    consts = dict(re.findall(r'^([A-Z_]+_RULE)\s*=\s*"([a-z_]+)"', src, re.M))
    covered = {consts.get(t, t) for t in re.findall(r"\b([A-Z_]+_RULE)\b", m.group(1))} if m else set()
    missing = [r for r in db_rules if r not in covered]
    if missing:
        rep(FAIL, "C1", "batch_auto_research.RULES **未覆盖** DB 的 rule：%s → "
                        "导出会**静默丢**这些族的 Campaign（不报错）。请在 RULES 登记。" % missing)
    else:
        rep(OK, "C1", "batch_auto_research.RULES 覆盖 DB 全部 %d 个 rule" % len(db_rules))

    # ---- 坑 2：产品侧 / 投影器 引用的 SA 版本 vs 最新 SA 产物 ----
    latest = latest_version(os.path.join(REPORTS, "structural_analogy_explanations_v0_*.json"))
    if not latest:
        rep(FAIL, "C2", "找不到 SA explanation 产物")
        return n_objects, None, None
    n, sa_path = latest
    want = "structural_analogy_explanations_v0_%d.json" % n
    print()
    print("  最新 SA explanation 产物：v0_%d（%s）" % (n, os.path.basename(sa_path)))

    refs = [
        ("src/data/timeline/structuralAnalogy.ts", "产品 SA 加载"),
        ("src/data/buildProvenance.ts", "产品 provenance 页脚"),
        ("research/current/market_snapshots/scripts/project_sa_to_candidates_v0_%d.py" % (n + 1), None),
    ]
    # 全局扫 src/** 的 SA 版本引用（含测试）—— 坑 2 的教训：**必须全局搜**
    bad = []
    for p in glob.glob(os.path.join(ROOT, "src", "**", "*.ts"), recursive=True) + \
             glob.glob(os.path.join(ROOT, "src", "**", "*.tsx"), recursive=True):
        for m2 in re.finditer(r"structural_analogy_explanations_v0_(\d+)\.json", read(p)):
            if int(m2.group(1)) != n:   # ★ 按**版本号**比较（原先拿短名比全名，永远不等 → 误报）
                bad.append("%s → v0_%s" % (os.path.relpath(p, ROOT), m2.group(1)))
    if bad:
        rep(FAIL, "C2", "产品/测试仍引用**旧** SA 版本（应为 %s）：\n         %s" % (want, "\n         ".join(bad)))
    else:
        rep(OK, "C2", "产品/测试的 SA 版本引用全部指向 %s" % want)

    # ---- 坑 3：投影器 SA_ARTIFACT_REL ----
    projs = sorted(glob.glob(os.path.join(SNAPDIR, "scripts", "project_sa_to_candidates_v0_*.py")),
                   key=lambda p: int(re.search(r"_v0_(\d+)\.py$", p).group(1)))
    if projs:
        latest_proj = projs[-1]
        rel = re.search(r'SA_ARTIFACT_REL\s*=\s*"([^"]+)"', read(latest_proj))
        got = rel.group(1) if rel else ""
        if got != "research/research/reports/" + want:
            rep(FAIL, "C3", "投影器 %s 的 SA_ARTIFACT_REL 指向 %s（应为 %s）→ 需新建 v0_%d"
                % (os.path.basename(latest_proj), got, want, n + 1))
        else:
            rep(OK, "C3", "投影器 %s 指向最新 SA" % os.path.basename(latest_proj))

    # ---- 坑 4（本轮新发现）：产品主题配色表 vs DB 根主题 ----
    tc = read(os.path.join(ROOT, "src", "components", "SeasonalMap", "themeColors.ts"))
    block = re.search(r"THEME_COLOR[^{]*\{(.*?)\n\};", tc, re.S)
    keys = set(re.findall(r"^\s*'?([^':\n]+)'?:\s*'#", block.group(1), re.M)) if block else set()
    keys = {k.strip().strip("'") for k in keys}
    miss_c = [r for r in db_roots if r not in keys]
    extra_c = sorted(keys - set(db_roots))
    if miss_c:
        rep(FAIL, "C4", "themeColors.THEME_COLOR **缺** DB 根主题 %s → 这些行会渲染成"
                        "**与「未标注」相同的灰色**（不报错）" % miss_c)
    elif extra_c:
        rep(WARN, "C4", "THEME_COLOR 有多余键（DB 已无此根主题）：%s" % extra_c)
    else:
        rep(OK, "C4", "themeColors 与 DB 的 %d 个根主题一一对应" % len(db_roots))

    # ---- 坑 6（2026-10-11 实测踩到，代价 117 个测试）：**版本号在多处被断言** ----
    #
    # 实测：把 export 升到 `1.1` 时**漏改**产品适配器的版本断言
    # （`timelineAdapter.ts::validateTimelineExportV1` 硬断言 `'1.0'`）→
    # `fromTimelineExportV1` 直接抛错 → **117 个测试失败**。
    # 本检查把「**谁在断言 export 版本**」全部找出来并逐一核对。
    exp_v = (load(EXPORT) or {}).get("timeline_export_version")
    print()
    print("  export 实际版本：timeline_export_version = %r" % exp_v)
    targets = [
        ("src/data/timeline/timelineAdapter.ts", "产品适配器"),
        ("research/scripts/validate_timeline_export.py", "导出校验器"),
    ]
    bad_v = []
    for rel, name in targets:
        p = os.path.join(ROOT, rel)
        if not os.path.isfile(p):
            continue
        lines = read(p).splitlines()
        accepted = set()
        for i, ln in enumerate(lines):
            if "timeline_export_version" in ln:
                # 取该行 ±3 行的窗口（断言可能换行写）
                for w in lines[max(0, i - 3): i + 4]:
                    accepted |= set(re.findall(r"['\"](\d+\.\d+)['\"]", w))
        if accepted and exp_v not in accepted:
            bad_v.append("%s（%s）只接受 %s" % (rel, name, sorted(accepted)))
    if bad_v:
        rep(FAIL, "C6", "以下位置**不接受** export 的实际版本 %r → 会在运行时报错：\n         %s"
            % (exp_v, "\n         ".join(bad_v)))
    else:
        rep(OK, "C6", "产品适配器 + 导出校验器 均接受 export 版本 %r" % exp_v)

    # ---- 坑 7：**合同文档**声明的版本 vs export 实际版本（两份真相）----
    contract_docs = ["research/research/methodology/timeline_export_contract_v1.md",
                     "contracts/timeline_export_v1.md"]
    bad_d = []
    for rel in contract_docs:
        p = os.path.join(ROOT, rel)
        if not os.path.isfile(p):
            continue
        found = set(re.findall(r'timeline_export_version\s*=\s*"(\d+\.\d+)"', read(p)))
        if found and exp_v not in found:
            bad_d.append("%s 声明 %s" % (rel, sorted(found)))
    if bad_d:
        rep(FAIL, "C7", "合同文档声明的版本与 export 不一致（应含 %r）：\n         %s"
            % (exp_v, "\n         ".join(bad_d)))
    else:
        rep(OK, "C7", "合同文档（两份副本）声明的版本与 export 一致")

    # ---- 坑 5：lifecycle artifact 是否覆盖全部 DB 对象（或已在 INTAKE_MAP）----
    lfi = os.path.join(REPORTS, "lifecycle_from_intake_v0_2.json")
    if os.path.isfile(lfi):
        doc = load(lfi)
        by = set(doc.get("by_cycle") or {})
        covered_ids = set(by) | set(doc.get("drivers_by_cycle") or {})
        # ★ 早期对象（无 intake 包）的 lifecycle 来自 batch_auto_research 的**静态字典**，
        #   那些是合法的 —— 把它们也算作「已覆盖」，否则会误报。
        basrc = read(os.path.join(SCRIPT_DIR, "batch_auto_research.py"))
        covered_ids |= set(re.findall(r'"(C-[A-Z0-9\-]+|RC-[A-Z0-9\-]+)"\s*:', basrc))
        all_ids = set(camp) | set(rcs)
        not_covered = sorted(all_ids - covered_ids)
        if not_covered:
            rep(WARN, "C5", "以下对象在 lifecycle artifact 中**无 lifecycle/drivers**：\n"
                            "         %s\n         → 若它们是**新入库**的，请确认已在导入器里登记 "
                            "INTAKE_MAP；否则导出里 lifecycle 为空（不报错）。" % not_covered)
        else:
            rep(OK, "C5", "lifecycle artifact 覆盖全部 %d 个对象" % len(all_ids))

    # ---- 坑 6（C8）：**DB 与 export 是否同步** ----
    #   ★★ 2026-10-12 实测踩到：DB 已导入 2 条新 Campaign（59），而 export 仍是 57，
    #      但当时的 `--check` **全部 PASS** —— 因为 C0/C1/C5 全部以 **export 为基线**，
    #      没有任何一条把 **DB 侧**与 export 对起来。
    #      → 这正是本脚本要防的那类「静默」问题（DB 改了、下游没跟上、且不报错）。
    #      故新增：DB `campaigns` 数必须 == export `campaigns` 数（RC 不在 DB 该表里，不参与）。
    _db_only = sorted(set(db_camp) - set(camp))
    _exp_only = sorted(set(camp) - set(db_camp))
    if _db_only or _exp_only:
        rep(FAIL, "C8", "**DB 与 export 不同步** —— DB campaigns=%d，export campaigns=%d\n"
                        "         仅存在于 DB（未进入 export）：%s\n"
                        "         仅存在于 export（DB 已无）：%s\n"
                        "         → 若刚做过 canonicalization，请跑 `--apply` 重出下游；"
                        "否则导出缺对象、且**不报错**。"
            % (len(db_camp), len(camp), _db_only or '-', _exp_only or '-'))
    else:
        rep(OK, "C8", "DB 与 export 同步（campaigns 两侧均 %d）" % len(db_camp))

    # ---- 坑 7（C9）：年度综述覆盖 + id 年份约定 ----
    #   ★★ 2026-10-12 实测踩到：R02-04 的 MEDIA-002 我写成 `C-2019-MEDIA-GAMELICENSE`
    #      但 `campaign_year` 取自 start（2018）→ `(rule_media, 2018)` **无年度综述** →
    #      `batch_auto_research` 装配导出时抛 `TypeError: 'NoneType' object is not subscriptable`
    #      （`q1("SELECT status FROM annual_reviews WHERE rule_id=? AND year=?")["status"]`）。
    #   实测约定（58/58 既有对象）：`campaign_id` 前缀年份 == `campaign_year` == **start 年份**。
    #      先例：`C-2022-CONS-SERVICE-REBOUND`（start 2022-12-07 / peak 2023-01-31 → year 2022）。
    import sqlite3 as _sq
    _conn = _sq.connect(DB)
    _miss = list(_conn.execute(
        "SELECT c.campaign_id, c.rule_id, c.campaign_year FROM campaigns c "
        "WHERE NOT EXISTS (SELECT 1 FROM annual_reviews a "
        "WHERE a.rule_id = c.rule_id AND a.year = c.campaign_year)"))
    _badid = []
    for _cid, _sd, _cy in _conn.execute(
            "SELECT campaign_id, start_date, campaign_year FROM campaigns"):
        _m = re.match(r"^(?:C|RC)-(\d{4})-", _cid)
        if _m and _sd and int(_m.group(1)) != _cy:
            _badid.append("%s（id 年份 %s ≠ campaign_year %s）" % (_cid, _m.group(1), _cy))
    _conn.close()
    if _miss or _badid:
        rep(FAIL, "C9", "年度综述覆盖 / 命名约定不成立：\n"
                        "         缺 annual_reviews 的 (rule_id, campaign_year)：%s\n"
                        "         id 年份 ≠ campaign_year：%s\n"
                        "         → 前者会让**导出装配直接抛错**；后者破坏 58/58 既有约定。"
            % (_miss or '-', _badid or '-'))
    else:
        rep(OK, "C9", "年度综述覆盖完整 · id 年份 == campaign_year（全部 campaign）")

    # ---- 坑 8（C10）：**行情依赖层**是否覆盖全部 campaign ----
    #   ★★ 2026-10-12 实测踩到：`early_observation_v0_2.json` 与
    #      `kline_confirmation_v0_2.json` **都只覆盖 53/59** —— 缺的正是
    #      R02-03 的 4 个 + R02-04 的 2 个。而**两个刷新入口都不覆盖这两层**
    #      （`refresh_downstream.py` 与 `monthly_refresh.py` 中 "early_observation" 均 0 次）
    #      → 它们**完全靠手工、且无任何自检**。
    #   根因：这两个产物依赖 **`market_daily` 行情数据**，而新对象的标的
    #      在 `market_series` 中**从未注册**（实测 14 个标的 0 个在表内）。
    #   → 判据：覆盖数必须等于 DB campaign 数；不等则 WARN（**不静默**）。
    _conn2 = _sq.connect(DB)
    _camp_set = {r[0] for r in _conn2.execute("SELECT campaign_id FROM campaigns")}
    for _art, _fn in (("early_observation", "early_observation_v0_3.json"),
                      ("kline_confirmation", "kline_confirmation_v0_5.json")):
        _p = os.path.join(REPORTS, _fn)
        if not os.path.isfile(_p):
            rep(WARN, "C10", "%s 产物不存在：%s" % (_art, _fn))
            continue
        _doc = load(_p)
        _by = None
        for _k in ("by_campaign", "by_cycle", "objects"):
            if isinstance(_doc.get(_k), dict):
                _by = _doc[_k]
                break
        if _by is None:
            rep(WARN, "C10", "%s 找不到按对象索引的字段（by_campaign/by_cycle）" % _art)
            continue
        _miss = sorted(_camp_set - set(_by))
        if _miss:
            rep(WARN, "C10", "**%s 未覆盖全部 campaign** —— %d / %d，缺 %d 个：\n"
                             "         %s\n"
                             "         → 该层依赖 `market_daily` 行情；新对象的标的可能未注册/"
                             "未抓取。**不报错，但用户看不到这些对象的前瞻观察。**"
                % (_art, len(set(_by) & _camp_set), len(_camp_set), len(_miss), _miss[:8]))
        else:
            rep(OK, "C10", "%s 覆盖全部 %d 个 campaign" % (_art, len(_camp_set)))
    _conn2.close()

    # ---- C11（A-3 / B-1）：POINTERS.json 指针 ↔ 存在文件 ↔ src 实际 import ----
    #   ★ B-1 后本项默认 ERROR；过渡期可用 `THREEC_C11_SEVERITY=warn` 临时降级。
    check_pointers()

    # ---- 已废弃步骤（③④ SA 自动升版）明确提示，不参与校验 ----
    rep(WARN, "D1", "③④ SA research/explanations 自动升版步骤已废弃（v0_14 起改为单脚本 "
                    "build_structural_analogy_v0_N.py 人工升版），已从 --apply 移除，不参与校验")

    # ---- C12：--apply 每一步引用的脚本必须存在且可解析 ----
    check_apply_resolvable()

    # ---- C0：对象集合变动逐条登记（替代「对象总数恒为 89」）----
    #   ★ 2026-12-23：原 C0 只把「对象数 = 89」当基线，2026-12-13 轮为守住 89
    #     反而退役了 2 个候选。现在总数允许增长，改为要求对象集合的每一次
    #     新增/退役/改名/合并/拆分都在 contracts/object_change_registry.json 有登记；
    #     未登记的增删仍判 FAIL。
    # ---- 一致性基线（供跑后比对）----
    print()
    reg_issues, reg_stats = check_object_registry(set(camp) | set(rcs))
    if reg_issues:
        rep(FAIL, "C0", "对象集合变动登记不完整（%d 项）：%s"
            % (len(reg_issues), "；".join(reg_issues)))
    else:
        rep(OK, "C0", "对象集合变动登记完整：现行对象 = %d（允许增长；= export.campaigns + "
                      "export.research_candidates），登记条目 %d（活跃 %d / 非活跃 %d）"
            % (n_objects, reg_stats["entries"], reg_stats["active"], reg_stats["inactive"]))
    return n_objects, n, sa_path


# ================================================================ 跑后自检

def postflight(n_objects, sa_n):
    print()
    print("=" * 78)
    print("③ 跑后一致性自检（四层必须都等于 %d）" % n_objects)
    print("=" * 78)

    exp = load(EXPORT)
    got = len(exp["campaigns"]) + len(exp["research_candidates"])
    (rep(OK, "P1", "export 对象数 = %d" % got) if got == n_objects
     else rep(FAIL, "P1", "export 对象数 = %d，应为 %d" % (got, n_objects)))

    sa = load(os.path.join(REPORTS, "structural_analogy_explanations_v0_%d.json" % sa_n))
    per = {c.get("candidate_id"): len(c.get("explanations") or []) for c in (sa.get("candidates") or [])}
    bad = {k: v for k, v in per.items() if v != n_objects}
    (rep(OK, "P2", "SA 每候选解释数 = %d（%d 个候选）" % (n_objects, len(per))) if not bad
     else rep(FAIL, "P2", "SA 每候选解释数不齐：%s（应为 %d）" % (bad, n_objects)))

    idx = load(os.path.join(SNAPDIR, "index.json"))
    latest = sorted(idx["snapshots"], key=lambda s: s["snapshot_date"])[-1]
    snap = load(os.path.join(SNAPDIR, "snapshots", latest["file"]))
    hc = snap.get("historical_candidates") or []
    n_cand = len(snap.get("research_objects") or []) or 1
    if hc and len(hc) % n_cand == 0 and len(hc) // n_cand == n_objects:
        rep(OK, "P3", "快照 %s：historical_candidates=%d / %d 候选 = %d"
            % (latest["snapshot_id"], len(hc), n_cand, n_objects))
    else:
        rep(FAIL, "P3", "快照 %s：historical_candidates=%d / %d 候选 ≠ %d"
            % (latest["snapshot_id"], len(hc), n_cand, n_objects))

    # 校验器（与 C12 共用 POSTFLIGHT_VALIDATORS，避免清单漂移）
    for label, rel in POSTFLIGHT_VALIDATORS:
        cmd = [sys.executable, rel]
        if label == "validate_market_snapshot":
            cmd.append(os.path.join(SNAPDIR, "snapshots", latest["file"]))
        try:
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
            (rep(OK, "P4", "%s PASS" % label) if r.returncode == 0
             else rep(FAIL, "P4", "%s FAIL：%s" % (label, (r.stdout or "").strip().splitlines()[-1:])))
        except Exception as exc:  # noqa: BLE001
            rep(WARN, "P4", "%s 无法运行：%s" % (label, exc))


# ================================================================ 主流程

PIPELINE = [
    ("① lifecycle / drivers", ["research/scripts/build_lifecycle_from_intake_v0_2.py"]),
    ("② canonical export", ["research/scripts/batch_auto_research.py"]),
]

# 跑后校验器（postflight P4 会执行；C12 也检查它们存在且可解析）
POSTFLIGHT_VALIDATORS = [
    ("validate_timeline_export", "research/scripts/validate_timeline_export.py"),
    ("validate_market_snapshot", "research/current/market_snapshots/scripts/validate_market_snapshot_v0_1.py"),
]


def apply_steps():
    """--apply 实际执行的步骤（单一来源，--check 的 C12 与 --apply 共用）。"""
    return list(PIPELINE)


def check_apply_resolvable():
    """C12：--apply 每一步引用的脚本必须真实存在且可解析（Python 语法可编译）。"""
    targets = [(label, cmd[0]) for label, cmd in apply_steps()]
    targets += [("P4 " + label, rel) for label, rel in POSTFLIGHT_VALIDATORS]
    bad = []
    for label, rel in targets:
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            bad.append("%s：脚本不存在 %s" % (label, rel))
            continue
        try:
            compile(read(path), path, "exec")
        except Exception as exc:  # noqa: BLE001
            bad.append("%s：脚本无法解析 %s（%s）" % (label, rel, exc))
    if bad:
        rep(FAIL, "C12", "--apply 步骤不可执行：%s" % "；".join(bad))
    else:
        rep(OK, "C12", "--apply 将执行的 %d 个步骤脚本均存在且可解析" % len(targets))


def main(argv):
    ap = argparse.ArgumentParser(description="canonical 变更后刷新全部下游 + 一致性自检")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="只做前置自检（只读）")
    g.add_argument("--apply", action="store_true", help="按序跑 + 跑后自检")
    args = ap.parse_args(argv)

    n_objects, sa_n, sa_path = preflight()
    if sa_n is None:
        return 1
    if args.check:
        # ★ v0.74 自查修正：原结尾**无条件**打印「请先修掉上面的 FAIL」，
        #   即使全部 PASS 也这么写 → 会被读成校验失败（实测 0 FAIL 仍出现该句）。
        n_fail = sum(1 for l, _, _ in _results if l == FAIL)
        print()
        print("--check：只读完成，%d 项 FAIL。%s" % (
            n_fail, "请先修掉上面的 FAIL，再 --apply。" if n_fail else "全部 PASS。"))
        return 1 if n_fail else 0

    # ---- ② 按序跑（版本自动发现，不硬编码）----
    print()
    print("=" * 78)
    print("② 按序刷新下游（版本自动发现）")
    print("=" * 78)
    steps = apply_steps()
    for label, cmd in steps:
        path = os.path.join(ROOT, cmd[0])
        if not os.path.isfile(path):
            rep(FAIL, "R", "%s：脚本不存在 %s（升版时需先新建该版本脚本）" % (label, cmd[0]))
            return 1
        r = subprocess.run([sys.executable] + cmd, cwd=ROOT, capture_output=True, text=True)
        tail = (r.stdout or "").strip().splitlines()[-1:]
        (rep(OK, "R", "%s 完成%s" % (label, ("：%s" % tail[0]) if tail else "")) if r.returncode == 0
         else rep(FAIL, "R", "%s 失败：%s" % (label, (r.stderr or "").strip()[-200:])))
        if r.returncode != 0:
            return 1

    print()
    rep(WARN, "R", "⑤⑥⑦ 快照链**未自动执行** —— 它需要 --regime / --observations 两个输入，"
                   "且新快照应以 **DRAFT** 生成、由人工签发。请见 "
                   "`docs/` 或 memory 中记录的四步命令。")
    rep(WARN, "R", "⑧ 产品侧：SA 升版已不自动执行（③④ 废弃）；若对象/事件变化，需人工新建 "
                   "build_structural_analogy_v0_<N+1>.py 并全局替换 `explanations_v0_N` 引用（含测试）"
                   "与计数断言 —— 本脚本已用 C2 检查该一致性。")

    postflight(n_objects, sa_n)
    print()
    print("结论：%s" % ("PASS" if not any(l == FAIL for l, _, _ in _results) else "FAIL"))
    return 0 if not any(l == FAIL for l, _, _ in _results) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
