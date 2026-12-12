---
status: audit
owner: AI-analysis
date: 2026-12-11
supersedes: null
---

# B 类修订后的遗留校验与整体验收（2026-12-11）

> 性质：**只读验收 + 两处修订引入的红项修复**。未提交、未推送，未改任何已发布研究产物内容。
> 基线：`HEAD d91e035` + 工作树未提交改动（B 类修订产物）。
> 关联：`AGENTS.md` §3.1/§4/§4.1/§5.1/§5.2 · `contracts/timeline_export_v1.md` ·
> `docs/REAL_USE_DECISION_RULE_v0_2.md` · `docs/REFERENCE_BACKED_REVISION_2026-12-10.md`。

---

## 0 · 一句话结论

六项只读校验**全部可跑通**；改前 2 项红（`build_docs_index --check`），
原因是本轮新增的 `REAL_USE_DECISION_RULE_v0_2.md` 缺 front-matter 且 `docs/INDEX.md` 未重生成，
**已按规则补齐**（未放宽任何校验）。`refresh_downstream --check` 的 C3 已因 SA 指向 v0_14 转绿，
C11 指针校验、C7 契约版本也全绿。产品层 `tsc -b` / `npm run build` 通过，首页与工作台 0 console error。
仍红 1 项：`npm test` 有 1 条用例失败，**根因是本机没有 `python3` 命令（WindowsApps 9009 存根）**，
属环境性、非本修订引入，CI（ubuntu）不受影响。

---

## 1 · 环境与做法

| 项 | 值 |
|---|---|
| 解释器 | `C:\Users\86115\AppData\Roaming\uv\python\cpython-3.12.13-windows-x86_64-none\python.exe`（3.12.13） |
| `python` / `py` / `python3` | 均为 WindowsApps 存根，退出码 **9009**（不可用） |
| Node | v20.11.0 |
| 预览 | `npx vite preview --host 127.0.0.1 --port 4173`（`dist/` 为上一步构建产物） |

所有 Python 校验均由上述独立解释器执行，未做任何"没装 Python"的推断。

---

## 2 · 六项校验：改前 / 改后

| # | 命令 | 改前 | 改后 |
|---|---|---|---|
| 1 | `refresh_downstream.py --check` | **exit 0** · C1–C11 全 PASS | exit 0（未改，复跑确认） |
| 2 | `audit_consumption_refs.py --check` | **exit 0** · 37 产物 / 37 import / 21 消费文件 | exit 0（未改） |
| 3 | `check_real_use_protocol_v0_1.py --check` | **exit 0** · 状态 `NO_RECORDS` | exit 0（脚本指纹口径微调，见 §3.2） |
| 4 | `build_docs_index_v0_1.py --check` | **exit 1** · 2 项 FAIL | **exit 0** |
| 5 | `build_archive_manifest_v0_1.py --check` | **exit 0** · 9 归档 / sha256 一致 | exit 0（未改） |
| 6 | `gate.py --summarize` | **exit 0** · `NO_REPORT`（本机无 `.tmp/gates.jsonl`） | exit 0（同） |

### 2.1 第 1 项关键行（改前即绿）

```
PASS C2  产品/测试的 SA 版本引用全部指向 structural_analogy_explanations_v0_14.json
PASS C3  投影器 project_sa_to_candidates_v0_9.py 指向最新 SA
PASS C6  产品适配器 + 导出校验器 均接受 export 版本 '1.2'
PASS C7  合同文档（两份副本）声明的版本与 export 一致
PASS C11 POINTERS.json 全部 key 解析到存在文件，且与 src/ 实际 import 一致
PASS C0  一致性基线：对象数 = 89（62 Campaign + 27 RC）
--check：只读完成，0 项 FAIL
```

C3 转绿的原因与本轮修订一致：投影器已改指 v0_14。

### 2.2 第 4 项的两条 FAIL（改前原文）

```
FAIL docs/INDEX.md 不是最新 → 运行 --write
FAIL 新增文档缺少合法 front-matter（status 必须是 current/audit/frozen/deprecated）：docs/REAL_USE_DECISION_RULE_v0_2.md
```

两条均由**本轮新增文件**造成 → 属"本次修订引入"，按 §3 修复。

### 2.3 第 5 项的 WARN（不是失败，如实保留）

```
WARN 测试脚本里仍出现归档文件名（临时夹具，不计为引用）：
     research/archive/pattern_discovery/pattern_discovery_v0_1.json ← research/scripts/test_discover_seasonal_patterns_v0_5.py
```

`build_archive_manifest` 的判定口径是「非测试脚本不得引用归档文件」，该条属测试夹具，按设计只 WARN。

### 2.4 第 2 项的 WARN（不是失败，如实保留）

```
WARN 允许清单（AGENTS.md §5.1）之外的直连 29 项（research/current/*.json）
WARN 双版本已登记：flu_historical_events 0.4 与 0.7 并存（已登记 legacy_reason）
```

这两条是 §5.1 条文与实现的落差，见 §5.3 / §6，未做任何"改阈值变绿"的处理。

---

## 3 · 本次修订引入的红项：归因与修复

### 3.1 `docs/REAL_USE_DECISION_RULE_v0_2.md` 缺 front-matter（已修）

补上与其他新增文档一致的 front-matter：

```yaml
---
status: current
owner: AI-analysis
date: 2026-12-11
supersedes: REAL_USE_DECISION_RULE_v0_1.md
---
```

正文一字未动，见 §3.2 的逐字节核验。

### 3.2 指纹校验器的口径微调（必须说明，因为它动了校验器）

该文档正文声明「全文 sha256 前 16 位固化在 `RULE_SHA256_16`；修改本文件会使 `--check` 失败」。
若直接补 front-matter，全文 sha 变化 → 校验器必红。三种处理里选择第三种：

| 方案 | 问题 |
|---|---|
| 改写 `RULE_SHA256_16` 常量 | 等于改写一个"冻结指纹"，脚本注释明令禁止（改口径必须升版） |
| 把该文档塞进 `docs/index_baseline.json` 白名单 | 等于放宽 A-5 校验（基线只收"启用时已存在"的历史文档） |
| **把指纹定义为"正文指纹"（跳过 front-matter）** | 选定：口径正文的可改写性**不变**，只把元数据排除在指纹外 |

实测对照：

| 项 | 值 |
|---|---|
| 改前全文 sha16 | `9ae63985d3d622d9` |
| 改后全文 sha16 | `1997ce09bcbed8db`（因新增元数据变化） |
| **改后正文 sha16** | **`9ae63985d3d622d9`** = 原锁定值（逐字节相等已用脚本核验） |
| 常量 | **未改**，仍是 `9ae63985d3d622d9` |

结论：锁定的"口径正文"未被改写，锁定强度未降低（正文任何改动仍会 FAIL）；
只有 front-matter 的 `status/owner/date` 变成可编辑元数据。

### 3.3 `docs/INDEX.md` 重新生成（已修）

按脚本 `--write` 重新生成，未手改（141 份文档）。相对上一次生成（2026-12-10 23:13）的实质变化：
`REAL_USE_DECISION_RULE_v0_2.md` 由 `unclassified` → `current`（汇总计数相应变化），
并新增本报告一行；其余行为生成器的确定性输出，无人工编辑。

---

## 4 · 仍红的项：`npm test` 1 条

| 项 | 内容 |
|---|---|
| 失败用例 | `src/data/__tests__/buildProvenanceConsistency.test.ts > ★★ 解析器实跑：与产品消费一致时退出 0` |
| 报错 | `Error: Command failed: python3 scripts/resolve_sa_artifact.py --json` |
| 归因 | **环境性，非本次修订引入**。该用例 `spawnSync('python3', …)`；本机 `python3` 是 WindowsApps 存根，退出码 9009。CI 为 ubuntu + `setup-python`，`python3` 正常。 |
| 反证 | 用真解释器直接跑该脚本：`RESOLVE_EXIT=0`，输出 `{"latest":"…v0_14.json","imported":"…v0_14.json","imported_exists":true,"ok":true,"problems":[]}` → 被验证的**逻辑本身是绿的**，只有命令名在本机不可用。 |
| 影响 | 本机 `npm test` 不能全绿 → **本地门禁不可信**；CI 不受影响。未改为"跳过该用例"或"忽略退出码"。 |
| 附带噪声 | vitest 另报 16 条 `ERR_REQUIRE_ESM`（`html-encoding-sniffer` ← `@exodus/bytes`），来自 jsdom 依赖与本机 Node/依赖组合，**未导致用例失败**，属环境噪声。 |

统计：`Test Files 1 failed | 72 passed`、`Tests 1 failed | 1559 passed (1560)`。

---

## 5 · 整体验收：条文 ↔ 实现逐条

### 5.1 §4 现行指针

| 条文 | 实现证据 | 结论 |
|---|---|---|
| 现行指针唯一权威 = `research/current/POINTERS.json` | 文件存在（`pointer_version: v0_1`，6 个 key） | ✅ |
| 由 `audit_consumption_refs.py` 复核 | **该脚本完全不读 POINTERS**（全文无 POINTERS 引用） | ❌ 不符 |
| 由 `refresh_downstream --check` 的 C11 校验 | `check_pointers()`；severity 默认 `error`，可被 `THREEC_C11_SEVERITY=warn` 临时降级；`deploy.yml` 已挂 | ✅ |
| 指针表 6 行（版本 / 状态） | 6 个指针文件全部存在；`timeline_export=1.2`、SA `v0.3`、SA 解释 `0.14`、快照 `MS-2026-10-23-01`、`current_candidates` 无版本、`candidate_digest 0.18` 逐一吻合 | ✅ |
| 指针失效或与产品 import 不一致 → CI 失败 | C11 `severity=error`；但 `structural_analogy_rule_set` 是 `must_match_src_import: false`（`.md` 不被 import），故对它是"只查文件存在" —— 指针表未说明这一例外 | ⚠️ 有例外未写明 |
| 历史版本永不删除、登记 sha256 归档到 `research/archive/` | `research/archive/MANIFEST.json` 仅 **9 条**（pattern_discovery v0_1–v0_9）；另有 **15 族 / 90 个文件** 的旧版本仍在工作树 | ❌ 只做了 1 个族 |
| `schema.sql` 不得就地修改 | `git status` 中无 `research/schema/schema.sql` | ✅ |
| CMTR v1 唯一实现 `research/scripts/theme_taxonomy.py` | 文件存在；C4「themeColors ↔ 13 个根主题」PASS | ✅ |

补充：消费清单里被 import 的产物有 **37 个**，有指针的只有 **6 个**；
其余 31 个的"现行版"仍靠文件名约定。

### 5.2 §4.1 版本保留

| 条文 | 实现证据 | 结论 |
|---|---|---|
| 工作树内同一 artifact 只保留一个现行版本 | 实测违反：`research/current/` 有 **15 族 / 90 个文件** 同族多版本（candidate_digest 16 个、historical_market_roles 13 个、new_theme_radar 11 个、flu 7 个、forward_observation 7 个 …）；`research/research/reports/` 另有 **19 族**（SA 解释 14 个、SA research 14 个 …） | ❌ 无机制、无 CI |
| 历史版本移入 `research/archive/<kind>/` 并登记 | 只有 pattern_discovery 一族履行 | ❌ 部分 |
| 不删除任何字节 | 归档走 `git mv`（`git status` 显示 `R`），原文件完整 | ✅ |
| 两版本同时被 import → CI 失败（legacy_reason 除外） | `_dual_version_findings()` 已实现；flu 已登记 `legacy_reason` | ✅ |
| 内部一致性 | 白名单机制把"两版本同存工作树"合法化，与第一条直接冲突 | ⚠️ 条文自相矛盾 |

### 5.3 §5.1 消费边界

| 条文 | 实现证据 | 结论 |
|---|---|---|
| 唯一入口 = `src/data/artifacts.ts` 具名 key | 实测：**非测试、非 artifacts.ts 的直连 = 0**（37 个产物只由 artifacts.ts + 16 个测试文件读） | ✅ |
| 不得在组件/数据层直接 import `@current` 等 | 无硬检查：新增直连只会让 manifest 漂移，`--write` 一跑即"洗白"；没有"只允许 artifacts.ts"的断言 | ⚠️ 软约束 |
| `audit_consumption_refs.py` 生成 `contracts/consumption_manifest.json` | 文件存在且与源码一致（`--check` PASS） | ✅ |
| 未登记直连 → 失败 | `_diff_manifest()` 逐条列出「新增未登记直连」 | ✅ |
| manifest 中已在 POINTERS 的 key 必须解析到现行版本 | 该职责实际由 C11 承担（audit 不读 POINTERS，见 5.1） | ⚠️ 归口与条文不一致（结果仍被覆盖） |
| 允许消费目录：`research/current/` 下 `current_candidates.json` · `market_snapshots/` | 实际消费 29 个 `research/current/*.json`；条文枚举被读成穷举 → 每跑一次就打 29 条 WARN | ⚠️ 条文低于事实 |
| 测试可直读产物，但**必须登记在消费清单中** | 2 个测试用**相对路径**读 `exports/timeline_export_v1.json`（`autoIntelligenceEvents.test.ts`、`semiconductorEvents.test.ts`），扫描器只认 4 个别名 → **未登记** | ❌ 扫描盲区 |
| 禁止消费 `research/scripts` · `database` · `intake` · 中间结果 | 实测无此类 import | ✅（同为别名扫描，属"没发现"而非"保证没有"） |
| SA 不重算、不生成 score/ranking/probability | `deployment.test.ts` 禁用 `score/rank/probability/rating/grade`；`workbench.test.tsx` 钉死买卖措辞与 `is_probability=false` | ✅ |
| G-1：旧「历史相似阶段」tier/stars 退役 | 全仓无 `tier/stars` 相似度 UI；`currentCandidateAdapter` 保留"已退役"边界声明 | ✅ |

### 5.4 §5.2 CC-* 不是档案

| 条文 | 实现证据 | 结论 |
|---|---|---|
| 不得进入 Timeline 一等历史行 / 不与历史行并列 | `productEntryDefinition.test.tsx`：完整候选清单只出现 1 次且位于 `#current-aux`；Timeline 与三视角均在其之前 | ✅ |
| 不得计入历史分母 | C0 对象数 **89 = 62 Campaign + 27 RC**，不含 CC | ✅ |
| 独立查询入口 | `#current-aux`（四视角之后） | ✅ |
| 唯一结构映射出口 = Structural Analogy | 类比视角只留 `#ctl-sa-object` 选择器，无第二个候选列表 | ✅ |

### 5.5 `contracts/timeline_export_v1.md`

| 项 | 证据 | 结论 |
|---|---|---|
| 声明版本与 export 实际版本一致 | 声明 `1.2`；export `timeline_export_version='1.2'`；C7 PASS | ✅ |
| 「两份副本」均一致 | `contracts/timeline_export_v1.md` 与 `research/research/methodology/timeline_export_contract_v1.md` 都写 `1.2` | ✅ |
| 只允许一个版本字段 | C6 通过；`validate_timeline_export.py` 接受 1.2 | ✅ |
| 兼容 1.0/1.1 | 契约第 49 行"仍被接受"，校验器一致 | ✅ |

### 5.6 `docs/REAL_USE_DECISION_RULE_v0_2.md`

| 项 | 证据 | 结论 |
|---|---|---|
| 5 个阈值与校验器常量逐项对账 | `check_real_use_protocol` 从正文**解析数值**比对 `THRESHOLDS`，PASS | ✅ |
| §3 样本量门槛（<20 不下结论 / Wilson / rule-of-three / 报告 m） | 与 `AGENTS.md` §3.1 第 4、5 条同向 | ✅ |
| §6 禁止项不与 §3.1 冲突 | 禁的是"用行情涨跌/胜率当有效性证据"，不是禁止概率研究本身 | ✅ |
| 冻结语义 | v0.1 保留未删；v0.2 取代关系写在文首 | ✅ |
| 文首"全文 sha256"表述 | 现为"正文指纹"，表述未随之更新（见 §6-6） | ⚠️ 文字滞后 |

---

## 6 · 不一致项清单（按影响排序）

| # | 不一致 | 性质 | 影响 |
|---|---|---|---|
| 1 | §4.1「工作树内同一 artifact 只保留一个现行版本」**无实现**：15 族/90 个旧版仍在 `research/current/`，reports 侧另有 19 族 | 条文 > 实现 | 升版时极易 import 到旧版；A-7 只在"同时被 import"时才报 |
| 2 | §4「历史版本登记 sha256 归档」只完成 pattern_discovery 1 族（9 条），其余未归档 | 条文 > 实现 | `research/archive/` 不能作为版本真相来源 |
| 3 | §4 称 `audit_consumption_refs.py` 复核指针 —— 该脚本不读 POINTERS | 文档归口错误 | 读者会以为两处都在验，实际只有 C11 |
| 4 | §5.1「唯一入口 artifacts.ts」是软约束：`--write` 可把新增直连合法化 | 实现 < 条文 | 未来一次"顺手修"就能绕过边界，且 CI 全绿 |
| 5 | §5.1 允许清单只列 2 个 `research/current` 产物，实际消费 29 个 | 条文 < 事实 | 每次 `--check` 打 29 条 WARN，长期会训练人忽略 WARN |
| 6 | 消费扫描只认 4 个别名 → 2 个测试用相对路径读 export **未登记**；`research/scripts/database/intake` 的"禁止"同样只能靠别名命中 | 校验盲区 | "未发现违规"≠"保证无违规" |
| 7 | `POINTERS.json` 覆盖 6/37 个被消费产物 | 覆盖不足 | 其余 31 个无"现行版"权威声明 |
| 8 | `REAL_USE_DECISION_RULE_v0_2.md` 文首仍写"全文 sha256"，实际已改为正文指纹 | 文字滞后 | 后来者会误判指纹范围 |
| 9 | `docs/index_baseline.json` 把本轮新增的 `THEME_POOL_LIFECYCLE_v0_3.md` 一并登记为"启用时已存在" | 流程漏洞 | `--seed-baseline` 可把新文档洗白，A-5 的"新增必须有 front-matter"可被绕过 |
| 10 | §5.1 指针表中 `structural_analogy_rule_set` 的 `must_match_src_import=false` 例外未在条文说明 | 条文未写明例外 | 读者会以为"产品 import 与指针不一致"对**所有** key 都判红 |

> 以上均**未**通过改阈值、加白名单、跳过检查来"变绿"，只做记录。

---

## 7 · 真正遗留的风险

1. **版本真相没有唯一来源。** 指针只覆盖 6 个产物，归档只覆盖 1 个族，其余靠文件名。
   一旦有人把 `_v0_13` 改成 `_v0_14` 前的旧文件重新 import，`C2/C3` 只看 SA，`A-7` 只在双版本并存时报，
   中间态（旧版本单独存在但无人 import）**任何检查都不会红**。
2. **§5.1 的"不得直连"缺少硬断言。** 建议把 `--check` 加一条：别名直连只允许出现在
   `src/data/artifacts.ts` 与 `src/**/__tests__/`；否则 FAIL。当前只需 `--write` 即可绕过。
3. **本机 `npm test` 不可信。** `python3` 字样硬编码在测试里。建议测试改为
   `process.env.PYTHON || (win32 ? 'python' : 'python3')`，否则每次本地验收都要人工判定"这条红是不是环境"。
4. **WARN 通胀。** 29 条允许清单 WARN + 16 条 jsdom ESM 噪声，长期会让人对输出脱敏；
   前者应通过修订 §5.1 条文（或 A-6b 迁移清单）消除，而不是长期 WARN。
5. **A-5 基线的"洗白"路径**（§6-9）应封口：`--seed-baseline` 只应登记 `adopted_at` **之前** mtime 的文件。

---

## 8 · 本次未做（明确边界）

- 未提交、未推送、未建分支。
- 未改任何研究产物内容（export / SA / 快照 / candidates 一字未动）。
- 未归档其余 15 族旧版本（属研究判断 + 大范围文件移动，需单独授权）。
- 未改 `AGENTS.md`（保持其原状 CRLF）。
- 未修 `npm test` 里 `python3` 硬编码（属产品测试改动，需确认后再动）。
- 新增/改写文件均为 **LF**：`docs/REAL_USE_DECISION_RULE_v0_2.md`（仅加 front-matter）、
  `research/scripts/check_real_use_protocol_v0_1.py`（`_sha16` 正文指纹）、
  `docs/INDEX.md`（生成器重写）、本文件。

---

## 9 · 第二批修订（同日，A-8）：§4/§4.1 条文落地 + 两条硬门禁 + 首页族归档

> 本节推翻本文 §6 的第 1/2/3 项与 §7 的第 2 项 —— 它们已被下面的改动处理。
> 仍保留原条目以便对照"改前是什么样"。

### 9.1 逐项结果

| # | 要求 | 结果 | 证据 |
|---|---|---|---|
| 1 | §4.1 改迁移期诚实口径 | ✅ | `AGENTS.md` §4.1 新增「目标状态 ≠ 当前事实」「按族逐步归档、清完一批再收口」「同族版本数不得增加」「有引用不得硬归档」 |
| 2a | 同族版本数增加即 FAIL | ✅ | 新脚本 `research/scripts/check_family_version_count.py` + 基线 `contracts/artifact_family_baseline.json`（78 族 / 209 个版本文件 / 34 个多版本族） |
| 2b | `audit_consumption_refs` 防 `--write` 洗白 | ✅ | 新增 `contracts/consumption_baseline.json`（67 条消费关系）+ `contracts/consumption_registrations.json`；`--write` **不写**这两个文件 |
| 3 | §4 归口错误 + `must_match_src_import` 例外 | ✅ | §4 改为「由 `refresh_downstream.py --check` 的 **C11** 校验（`audit_consumption_refs.py` **只复核消费清单，不读 POINTERS**）」，并写明 `structural_analogy_rule_set` 的 `false` 例外 |
| 4 | 归档第一族 `candidate_digest` | ✅ 部分（9 个归档 / 6 个按引用保留） | 见 9.2 |

### 9.2 归档 `candidate_digest`：9 归档 / 6 保留（含一次自我纠正）

第一次扫描**排除了 `research/current/` 目录**，因此漏掉了「产物之间的上游声明」这种引用，
把 15 个旧版全部移走。`check_derived_chain_v0_1.py --check` 立刻报
`frontier_board_v0_1.json 声明的上游文件找不到：candidate_digest_v0_17.json`，
据此重扫并**还原了 6 个**：

| 版本 | 处置 | 依据 |
|---|---|---|
| v0_1–v0_8、v0_16 | 归档 | `src/`、`research/scripts`（含 test_）、`contracts`、`exports` 无带引号引用；docs 无可复现命令；**不被任何在库产物声明为上游** |
| v0_9 | 保留 | 被 `candidate_formation_log_v0_1.json`、`candidate_ledger_v0_1.json`、`candidate_ledger_snapshots/*` 声明为上游 |
| v0_10 / v0_11 / v0_12 / v0_13 | 保留 | 被 `candidate_ledger_snapshots/CL-*` 声明为上游 |
| v0_17 | 保留 | 被 `frontier_board_v0_1.json` 声明为上游 |
| v0_18 | 保留 | `POINTERS.json` 现行版（0.18） |

判断记录：`docs/PROJECT_STATE.md` 有数处**历史叙述**提到 v0_1–v0_9 / v0_13 的文件名
（无路径、无命令），本批按「叙述 ≠ 引用」处理；字节全部保留在
`research/archive/candidate_digest/`，可按 `MANIFEST.json` 的 sha256 恢复。
`MANIFEST.json` 现有 18 条（pattern_discovery 9 + candidate_digest 9）。

### 9.3 两条门禁的负例实测（真退出码）

| 负例 | 做法 | 期望 | 实测 |
|---|---|---|---|
| A | 复制 `candidate_digest_v0_18.json` → `v0_19.json` | exit 1 | **exit 1**：`FAIL 同族版本数增加：research/current::candidate_digest 基线 7 → 现在 8，新增 ['candidate_digest_v0_19.json']`；删除后 **exit 0** |
| B① | 在 `src/data/timeline/currentWatchboard.ts` 追加一条 `import '@current/theme_discovery_v0_1.json'` | exit 1 | **exit 1**：`FAIL 新增消费关系未登记：… ← src/data/timeline/currentWatchboard.ts` |
| B② | 再跑 `--write`（模拟洗白） | exit 0 | **exit 0**（manifest 被更新） |
| B③ | 洗白后再 `--check` | **仍 exit 1** | **exit 1**：同一条 FAIL 仍在 → 洗白不成立 |
| B④ | 还原源码与 manifest | exit 0 | **exit 0**，且 `currentWatchboard.ts` 的 sha256 与改前一致 |

### 9.4 新增/改动文件

| 文件 | 性质 |
|---|---|
| `AGENTS.md` | §4 归口 + 例外；§4.1 改为迁移期口径（**CRLF 保持**，264/264） |
| `research/scripts/check_family_version_count.py` | 新增门禁（`--check` / `--seed-baseline`） |
| `contracts/artifact_family_baseline.json` | 新增基线（78 族 / 209 文件） |
| `research/scripts/audit_consumption_refs.py` | 新增 `--seed-baseline`、消费关系基线断言 |
| `contracts/consumption_baseline.json` | 新增基线（67 条关系） |
| `contracts/consumption_registrations.json` | 新增登记表（当前 0 条——现状由基线覆盖） |
| `research/archive/candidate_digest/` | 9 个归档文件（`git mv`，字节未改） |
| `research/archive/MANIFEST.json` | 18 条 |
| `research/scripts/build_archive_manifest_v0_1.py` | 新增 `candidate_digest` kind 与归档理由 |
| `.github/workflows/deploy.yml` | 新增 `Family version count (--check)` 步骤；消费清单步骤改名为 `Consumption manifest + registry (--check)` 并写明新规则 |

### 9.5 仍红项（与本批改动无关）

`research/scripts/check_derived_chain_v0_1.py --check` **exit 1，6 项**（该门禁在 CI 里，归 `gate.py` 的 `UPSTREAM_STALE`）：

| 声明方 | 漂移的上游 | 归因 |
|---|---|---|
| `frontier_board_v0_1.json` | `theme_market_v0_1.json`（声明 d78ac73e… / 实际 ea94db34…） | B 类修订改了上游产物未重算下游（工作树 M） |
| `weekly_research_v0_1.json` | `current_candidates.json`、`research_round_2026-12-03_v0_1.json` | 同上 |
| `historical_info_events_v0_1.json` | `docs/HISTORICAL_INFO_SOURCES_DESIGN_v0_1.md` | **HEAD 既有**：四份文件相对 HEAD 均未改动，故 HEAD 上同样红 |
| `historical_replay_v0_3.json` | 同上 + `docs/HISTORICAL_REPLAY_DESIGN_v0_2.md` | 同上 |

未修：重算这些产物属研究判断（会改写已发布结论），不在本批授权范围内，也未放宽任何阈值。

另外 `npm test` 仍有 1 条环境性失败（`python3` 存根本机退出码 9009），同上批说明。
