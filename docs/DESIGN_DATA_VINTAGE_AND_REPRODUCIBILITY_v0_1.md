---
status: current
owner: AI-analysis
date: 2026-12-23
supersedes: null
---

# 数据 vintage 与可复现性方案 v0.1

> | 项目 | 值 |
> |---|---|
> | 性质 | **只读分析与方案设计** —— 不重算产物、不改产品代码、不修改数据库、不提交 |
> | 基线 | `HEAD 1eb381c` + 工作树既有改动（`docs/INDEX.md`、`research/scripts/refresh_downstream.py` 等由其他会话处理） |
> | 问题 | `research/database/history_scan.db` 于 2026-12-11 后重建，数据口径已变；五道只读门禁现为红 |
> | 结论 | **推荐路径 C（混合）**：旧统计冻结到绑定 vintage，门禁比对 vintage；无概念依赖的机制产物可升版到新库；概念依赖的历史统计不在新库上重算 |

---

## 〇、先回答根问题

### 问题：历史统计以哪一版数据为准？

**以产物所绑定的「数据 vintage」为准，而不是以当前磁盘上的 `history_scan.db` 为准。**

具体到当前仓库：

| 范畴 | 权威数据版本 | 处置 |
|---|---|---|
| 已发布的历史统计（旧库算出的产物） | **V1 · 旧库口径（2026-10）**，数据截止 `2026-12-03` | **冻结并绑定 V1**；不得就地改写，不得用新库重算覆盖；明确标注「旧口径、成分快照已丢失、不可逐字节重算」 |
| 后续新研究 / 新版本产物 | **V2 · 新库口径（2026-12-11 重建）** | 只使用 V2；必须声明 `data_vintage`；不得混入 V1 的概念篮子序列 |
| 概念篮子（`CPT_*`） | **V1 存在但成员快照已丢失；V2 不存在** | 既不拿今日成分重建，也不假装旧成员仍可恢复；作为明确的 `LOST / NOT_AVAILABLE` 缺口保留 |

一条可执行规则：

> **产物结论只在它绑定的 vintage 内有效。当前库只是「另一个候选 vintage」，不能追溯性地充当旧产物的裁判。**
> **同 vintage 才要求重算一致；跨 vintage 是 `VINTAGE_MISMATCH`（或冻结态 `VINTAGE_FROZEN`），不是 `CONTENT_ERROR`。**

同时必须说清楚：**冻结 ≠ 认证**。旧库的概念篮子本来就是「用 2026-10 当时的成分回溯合成」，
产物自己也写了这条限制；冻结它只是停止漂移、保住已发布结论的可追溯性，并不把它升级为 PIT 干净的历史统计。

---

## 一、事实基线：两版库与五道红门

### 1.1 数据 vintage 对照（依据仓库现状与 2026-12-11 重建事实）

| 维度 | V1 · 旧库（`HS-LEGACY-2026-12-03`） | V2 · 新库（`HS-2026-12-11`） |
|---|---|---|
| 建库口径 | 2026-10 口径 | 2026-12-11 后重建 |
| 可扫描序列（季节统计用：industry_board + concept_basket） | **399** | **218**（4 指数 / 218 行业板块 / 5,582 个股 / **0 概念篮子**） |
| 概念篮子 `CPT_*` | 173 条 | **0 条**（本轮未重建） |
| 概念成员快照 | `scan_meta.members:CPT_xxx` 曾存在 | 随旧库丢失，**不可恢复** |
| 个股深度 | 旧口径（3,000 根上限截断问题见于既有审查） | 回溯到 1995、6,000 根深度 |
| 行情截止 | 产物 `as_of` 为 `2026-12-03` 及更早 | 新库最后交易日，需以实际查询为准 |
| 当前文件 | 已被覆盖，无版本化副本 | `research/database/history_scan.db`（约 1.7 GB，未入库） |

关键事实：**同一个路径 `research/database/history_scan.db` 先后指向了两版数据**。
路径本身不是版本身份；旧库没有不可变副本，也没有在 `research/archive/` 中留存。
这意味着「重跑旧产物」在当前机器上已经**物理上不可能**，不是流程问题。

### 1.2 五道红门的逐项机理

| 门禁脚本 / 产物 | `--check` 原本假设 | 在新库上为何红 | 规模 / 依赖 |
|---|---|---|---|
| `build_historical_replay_v0_3 --check`<br>`historical_replay_v0_3.json` | 第 4 步：有库时 `build()` 逐字节重算并与产物比较；样本范围声明为旧库的行业板块 + 173 概念篮子 | 新库只有 218 行业、0 概念、深度与截止日也变了 → 重建结果必然不一致；跨截面中位数分母也随概念篮子消失而改变 | v0.1–v0.3 三个版本；v0.3 有 50 簇 / 15,732 可比较观察；映射事件仅 3 个 `CPT_*` 但全库 `load_market` 读入全部行业 + 概念 |
| `discover_seasonal_patterns_v0_5 --check`<br>`pattern_discovery_v0_15.json` | ① `as_of` 必须等于 CSI300 最后交易日；② 有库时重算 `current_windows` 并逐字段比对 | 新库 `as_of` 与历史窗口数据都变了；窗口中的概念篮子序列在新库直接为空；扫描宇宙从 399 降到 218 | `research/current` 中有 v0_10–v0_15 六个版本；v0_15 共 **2,326** 条 pattern 记录，其中 **1,018** 条（约 44%）`board_series` 为 `CPT_*` |
| `build_candidate_ledger_v0_2 --check`<br>`candidate_ledger_v0_2.json` + 9 个快照 | 结算一致性 S1–S5：钉在 `market_as_of` 从行情库重算全部候选结算字段 | 候选里概念篮子缺失、价格/窗口变化 → 大批字段与重算不一致（实测 131 项）；形成日志本身只追加、不能回改 | v0_1 / v0_2 + 9 个快照；v0_2 共 **220** 个候选，**134 个是 concept_basket（61%）**，86 个是 industry_board |
| `build_new_theme_radar_v0_1 --check`<br>`new_theme_radar_v0_11.json`（+ view/evidence） | 有库时对已核验板块观察逐字段复算 `market_of()`（收益 / 基准 / 超额 / 交易日 / 窗口） | 事件本身主要来自信息页；失败集中在 9 个 `CPT_*` 板块观察及其行情窗口，以及行情推进后的数值复核 | 主版本 v0_1–v0_11 + view/evidence 多份；v0_11 中 9 处 CPT 引用 vs 182 处 BK 引用 |
| `build_theme_discovery_v0_1 --check`<br>`theme_discovery_v0_1.json` | 有库时全量 `build()` 逐字节比对；校验 `KEYWORD_MAP` 指向的序列存在于库内 | ① 全量重算不一致（旧 414 扫描序列含 173 概念）；② 词表仍含 `CPT_zjqrgn / CPT_gtdc / CPT_cxy` 等概念映射，新库无对应序列（实测 4 项失败） | 单一版本 v0_1；`scanned_series=414`、`series_with_market_structure=399`；产品通过 `src/data/artifacts.ts` 消费 |

### 1.3 为什么不能把它当成「重跑一遍就好」

1. **样本宇宙变了**：季节统计的扫描宇宙 399 → 218（概念篮子 173 → 0），且行业板块登记数也有变化，
   跨截面分母（如 replay 的同簇中位）随之改变；旧结论与新结论回答的不是同一个问题。
2. **历史深度变了**：新库个股回溯到 1995、6,000 根深度，基准与窗口长度可能改变 `n_years` 与显著性；
   这不是修 bug 后的同一结果，而是新研究口径。
3. **概念篮子不可重建**：用今天的成分重建 2014 年起的序列 = 成分前视偏差；
   而且它与旧库「2026-10 成分回溯」也不是同一条序列，等于制造第二套前视偏差。
4. **下游是链式投影**：`pattern_discovery` → `pattern_discovery_summary_v0_1`（内嵌 source sha256）
   → `workbench_eval_basis_v0_1` / `candidate_digest_v0_20`（产品指针）→ Product；
   `candidate_ledger_v0_2` 被 summary 引用；`historical_replay_v0_3` 的 `source_sha256_16` 锁定了
   `theme_discovery_v0_1.json` 与 `build_theme_discovery_v0_1.py`。
   任何「就地改一版」都会连锁触发指纹漂移，甚至影响产品消费指针。

---

## 二、口径原则：把 vintage 变成一等公民

### 2.1 定义

**数据 vintage** 是一次可命名的数据快照，至少包含：

- `vintage_id`（稳定 ID，如 `HS-LEGACY-2026-12-03` / `HS-2026-12-11`）；
- 数据库路径与**内容指纹**（整库 sha256 或等价的表级/序列级 manifest 哈希）；
- 表级规模：各 `kind` 的序列数、行数、日期范围；
- `concept_basket_policy`：`PRESENT_WITH_MEMBERS` / `PRESENT_MEMBERS_LOST` / `ABSENT`；
- 构建脚本/来源与已知限制；
- 可用性状态：`AVAILABLE` / `LOST_IRREPRODUCIBLE`。

**产物绑定**：每个读取 `history_scan.db` 的产物必须能解析到一个 vintage。
由于「已发布结论不得就地改写，修订只能新增版本」：

- **既有产物不回填字段**（改写会改变 bytes，并破坏下游 `source_sha256_16` / `sha256` 链）；
  用 **sidecar 绑定表**登记「产物路径 + sha256 + vintage_id + 绑定状态 + 依据」。
- **新版本产物**在自身 JSON 中内嵌 `data_vintage` 对象（见 §3.3 字段示例）。

### 2.2 五条硬规则

1. 历史统计只对其绑定的 vintage 负责；跨 vintage 不可直接拼接、相减或替代。
2. 同一 vintage 内，原本设计为逐字节可复现的 `--check` 继续严格比对；
   跨 vintage 不得再用「重算一致」作为门禁条件。
3. 当前库与产物绑定不一致时：若绑定为 `FROZEN_VINTAGE_LOST` → 显式 `VINTAGE_FROZEN`（WARN，不重算，**不得显示为 PASS**）；
   否则 → `VINTAGE_MISMATCH`（红）。
4. 任何新产物缺 vintage 绑定 → 红（可仿照 `docs/index_baseline.json` 只对历史文件设基线，只拦新增）。
5. 缺失即缺失：`LOST_IRREPRODUCIBLE` / `NOT_AVAILABLE` 是合法状态，不得用重算结果或今日成分伪装成原结果。

---

## 三、三条可选路径

### 3.1 路径 A：登记 vintage + 冻结旧产物 + 门禁比对 vintage（最小改动）

**做法**

- 新增 `contracts/data_vintages.json`：登记 V1（状态 `LOST_IRREPRODUCIBLE`，概念成员快照 `LOST`）、V2（`AVAILABLE`，指纹与计数）。
- 新增 `contracts/artifact_vintage_bindings.json`：把现有五族产物（含快照/子文件）按路径 + sha256 绑定到 V1，
  绑定状态统一为 `FROZEN_VINTAGE_LOST`；**不修改任何既有产物字节**。
- `gate.py` 增加 vintage 态；五个 `--check` 在进入重算前先解析绑定：
  - 绑定 V1 且当前库是 V2（或旧库不可得）→ 只跑结构/不变量/禁用词检查，返回 `VINTAGE_FROZEN`（WARN），明确打印「未重算」；
  - 绑定当前库且指纹一致 → 走原有严格重算，仍为 `PASS` / `CONTENT_ERROR`；
  - 绑定与当前库不一致且不是冻结态 → `VINTAGE_MISMATCH`（红）；
  - 新产物无绑定且不在历史基线 → 红。
- 保留全部结构与口径检查（计数守恒、PIT、禁用词、来源 URL、指纹锁定等），只豁免「跨 vintage 重算一致」。

**对可信度的影响**

- 正面：诚实、可追溯；CI 不再用错误版本的库去否定已发布结论，也不再假装旧结论「今日复算通过」。
- 负面：旧统计仍然**不能证明可复现**，只能证明「发布时指纹 + 当时口径」；
  概念篮子的已知前视限制仍在旧产物里，只被标注，不会被修复；新库数据暂时不产生新的历史统计结论。
- 风险：若 UI / 导出材料不显示 `VINTAGE_FROZEN`，用户可能仍把旧结论当成当前库结论。

**门禁与字段改动**

- 代码：`research/scripts/gate.py` + 五个检查脚本；
- 契约：`contracts/data_vintages.json`、`contracts/artifact_vintage_bindings.json`；
- 不需要改任何产物 JSON、不需要改 `POINTERS.json`（现有产品消费指针不变）；
- 测试：补 vintage 分类单测与五个检查器的「冻结分支」用例。

**影响面（数量级）**

- 约 8–12 个代码/契约/测试文件 + 1 份文档；
- 24 个 `research/current` 产物与 2 个 reports 引用了 `history_scan.db`，但只需在 sidecar 登记五族受影响产物；
- 不重算任何大产物，不触碰产品指针与消费清单。

**工作量粗估**

- **S–M**：核心是「分类正确 + 不误伤原有结构检查」，没有大结果重算，也没有产品迁移。

**如何回退**

- sidecar 与 `gate.py`/检查脚本都是纯新增逻辑；`git revert` 即恢复原状。
- 旧产物、旧快照逐字节未改，回退零数据损失。

---

### 3.2 路径 B：按新库重算成新版本并归档旧版（全量换轨）

**做法**

- 在 V2 上重算五族产物，并沿派生链升级所有下游：
  - `pattern_discovery` → `pattern_discovery_summary` → `workbench_eval_basis` / `candidate_digest`；
  - `candidate_ledger` 新账本与新快照；
  - `new_theme_radar` 新主产物 + view/evidence；
  - `theme_discovery` 新版本；
  - `historical_replay` 新版本。
- 概念篮子按新库事实标注为 `ABSENT / NOT_AVAILABLE`，**不得用今日成分重建**；
  因此新统计只能在「行业板块 only」范围回答，概念相关结论整体缺失。
- 旧版本逐字节保留，按 §4.1 归档；更新指针、消费清单、版本族基线、测试与来源指纹。

**对可信度的影响**

- 正面（有条件）：V2 产物在同一库上可逐字节重算，且不引入新的成分前视偏差；覆盖了新库更长的个股历史。
- 负面：历史结论发生大幅收缩与变化——v0_15 的 2,326 条记录中约 44% 是概念篮子，
  220 个候选里 61% 是概念篮子；换轨后这些结论会消失或改变。
  用户看到的机会地图会「换一张图」，必须作为**口径变更**显式发布，不能包装成 bug 修复。
  新库深度增加也会改变 `n_years` 与显著性，旧新数字不可比。
- 额外风险：`candidate_ledger` 的形成日志是追加式、且含旧 CPT 实例；新账本无法结算旧 CPT，
  若增量写入形成日志则不可回退（append-only 违反「回退」要求）。

**门禁与字段改动**

- 五族产物新增版本字段 `data_vintage`、`scope`（如 `INDUSTRY_BOARD_ONLY`）、`concept_basket_status: ABSENT`；
- 下游 `pattern_discovery_summary_v0_1` 的 `source.sha256` / `ledger.sha256` 必须指向新版本；
- `candidate_digest_v0_20`（产品指针）需要新版本；`src/data/artifacts.ts`、`POINTERS.json`、
  `contracts/consumption_manifest.json`、`contracts/consumption_baseline.json` / 登记表、
  `contracts/artifact_family_baseline.json`、`check_derived_chain_v0_1.py` 的链注册、测试夹具都需同步；
- 五个检查脚本仍需要 vintage 分支（至少区分 V1/V2），否则旧版 `--check` 仍会红。

**影响面（数量级）**

- 约 6–8 个产物族、20–35 个产物/视图/快照文件，再加上下游摘要/评估基础/候选摘要、指针与消费清单、测试；
- 重算涉及 1.7 GB 库上的多轮扫描/结算；
- 产品实际 import 的 `theme_discovery`、`pattern_discovery_summary`、`new_theme_radar_v0_9_view` 都可能进入版本迁移。

**工作量粗估**

- **L**：改动面跨 Research、契约、Product 指针与测试，且需要重新审阅「新口径结论是否可信」；
  不是纯工程替换。

**如何回退**

- 代码与指针可 revert；旧产物逐字节保留，可切回旧指针与消费清单。
- 但若已向形成日志追加新批次，因日志只允许追加，**无法干净回退**；
  必须先把新账本做成独立新族/新日志文件才具备可回退性。

---

### 3.3 路径 C：混合（推荐）

**核心：不是按「哪个库新」统一换轨，而是按「结论是否依赖概念篮子 / 是否改变样本定义」分类。**

| 类别 | 产物 | 处置 |
|---|---|---|
| **依赖概念篮子或跨截面宇宙** | `pattern_discovery_v0_15` · `candidate_ledger_v0_2`（含快照）· `historical_replay_v0_3` · `theme_discovery_v0_1` | **冻结到 V1**，sidecar 绑定 `FROZEN_VINTAGE_LOST`；不重算、不升版；明确标注「旧口径 / 概念成分快照已丢失 / 不可逐字节复算」 |
| **以事件/机制为主、概念引用很少** | `new_theme_radar`（最新 v0_11 仅 9 处 `CPT_*` 行情引用） | 可在 V2 上**新版本**重算（如 v0_12 + 新 view/evidence）；缺失的 CPT 观察标 `NOT_AVAILABLE_IN_VINTAGE`，不得用代理或今日成分补造；是否替换产品消费版本单独决策 |
| **未来想用 V2 做行业-only 统计** | 新研究（如行业-only 季节性 / 候选） | **另立新产物族与独立命名**（不要直接新增 `pattern_discovery_v0_16.json`），显式声明 `scope=INDUSTRY_BOARD_ONLY`、`concept_basket_status=ABSENT`；作为新基准/敏感性对照，不覆盖旧结论 |

> ★ 为什么行业-only 统计不建议直接叫 `pattern_discovery_v0_16`：
> 多个脚本按 `pattern_discovery_v0_(\d+).json` 取「最新版本」；新增 v0_16 会自动替换 summary / digest 的输入，
> 触发整条下游与产品指针连锁变更。用新族名可把「新口径研究」与「旧口径已发布结论」物理隔离。

**vintage 字段设计（新版本产物）**

```json
"data_vintage": {
  "vintage_id": "HS-2026-12-11",
  "db": "research/database/history_scan.db",
  "db_sha256": "<登记时计算的整库 sha256 或等价 manifest 哈希>",
  "as_of": "YYYY-MM-DD",
  "series_counts": {"index": 4, "industry_board": 218, "concept_basket": 0, "stock": 5582},
  "concept_basket_policy": "ABSENT",
  "scope": "INDUSTRY_BOARD_ONLY",
  "reproducibility": "FULL_WITHIN_VINTAGE"
}
```

既存产物不改字节；sidecar `contracts/artifact_vintage_bindings.json` 形如：

```json
{
  "artifact": "research/current/pattern_discovery_v0_15.json",
  "sha256": "<发布时 sha256>",
  "vintage_id": "HS-LEGACY-2026-12-03",
  "binding_status": "FROZEN_VINTAGE_LOST",
  "registered_at": "2026-12-23",
  "reason": "旧库已丢失；概念成员快照不可恢复；不得用今日成分重建"
}
```

**门禁改动细节**

1. `research/scripts/gate.py`
   - 新增 severity：`VINTAGE_FROZEN`（WARN，不阻断但明确计为「未重算」）、
     `VINTAGE_MISMATCH`（红）、`VINTAGE_UNBOUND`（新产物红；历史基线豁免）。
   - **先按显式退出码/专用标记分类，再走现有正则**；否则新提示里只要出现 `history_scan.db`
     就会被现有 `ENV_PATTERNS` 吞成 `ENV_MISSING`（WARN），或者出现「上游/指纹漂移」被误判为 `UPSTREAM_STALE`。
   - 汇总表单独列 `vintage_frozen` 数量；部署 provenance 可查看，但不得显示为 PASS。
2. 五个检查脚本

   | 脚本 | 要改的点 |
   |---|---|
   | `discover_seasonal_patterns_v0_5.py` | 入口 `main()` / `check()` 先查产物绑定与当前库指纹；跨 vintage 冻结分支跳过 `as_of` 比对与 `current_windows` 重算，保留 protocol/criteria/计数对账/结构不变量/OOS 检查 |
   | `build_candidate_ledger_v0_2.py` | `check_settlement()` 增加 vintage 门；冻结 V1 时只跑 `check_formations`（F1–F6）与静态 S3/S4，跳过 `build_ledger` 重算；`--write` 必须强制当前库为 V2 且写 `data_vintage` |
   | `build_historical_replay_v0_3.py` | 第 4 步「有库逐字节重算」加 vintage 门；F3_EXT 在冻结态按 `SKIPPED_VINTAGE` 处理；原有设计指纹/基线/常量/PIT/分母/bootstrap 检查全部保留 |
   | `build_new_theme_radar_v0_1.py` | 第 ⑤ 步行情复算按绑定 vintage 决定；新版本在 V2 上对缺失 CPT 观察显式写缺口而不是报错或补数 |
   | `build_theme_discovery_v0_1.py` | 冻结 V1 时跳过 `build()` 逐字节比对；`KEYWORD_MAP` 中指向 `CPT_*` 的映射在 V1 可核验、在 V2 标 `NOT_AVAILABLE_IN_VINTAGE`（不得算作内容错误）；新 V2 版本需同步处理 G 分组计数与 `scanned_series` |

3. 链与治理
   - `research/scripts/check_derived_chain_v0_1.py`：冻结节点按 `frontier_board_v0_1` 的 SUPERSEDED 方式登记 SKIP 原因；
     若产生新版本，登记新节点与上游指纹。
   - `audit_consumption_refs.py` / `POINTERS.json`：路径 A/C 的冻结阶段不改指针；
     Phase 2 若替换雷达/主题挖掘的产品消费版本，再按脚本生成消费清单并更新指针。
   - `contracts/artifact_family_baseline.json`：若 Phase 2 新增版本，同批登记新增文件与理由。
   - `build_docs_index_v0_1.py`：本文档已带 front-matter；索引由另一个会话生成，本方案不运行、不改 `docs/INDEX.md`。

**推荐实施顺序**

- **Phase 1（先止血，不改任何产物）**：V1/V2 登记 + sidecar 绑定 + `gate.py` 新态 + 五个检查脚本 vintage 分支 + 历史基线（只拦新增）。目标：五道红门变成显式 `VINTAGE_FROZEN`（WARN），结构检查全量保留，CI 可重新评估部署；任何新产物缺 vintage 仍红。
- **Phase 2（可选，机制产物升版）**：在 V2 上为 `new_theme_radar` 出新版本，明确缺失 CPT 观察；若要替换产品视图，同步 `POINTERS.json` / 消费清单 / 版本族基线 / 测试。
- **Phase 3（可选，新研究）**：如确需新库行业-only 历史统计，另立新族做一次 V2 研究，并可与 V1 结果做「口径差异说明 / 敏感性对照」，不得覆盖 V1。
- **永不执行**：用今日概念成分重算 173 个 `CPT_*` 并冒充历史序列；在旧产物上就地补字段或改数字；在 V2 上跑 `build_candidate_ledger_v0_2.py --write` 追加旧账本批次。

**对可信度的影响**

- 正面：已发布结论保持可追溯（sha256 + 绑定 vintage + 冻结原因），不再被新库「错误地判红」；
  新机制产物明确绑定 V2；用户可见的来源链条能区分「旧口径冻结结论」与「新库新结论」；
  概念篮子的 44% 模式 / 61% 候选缺失被如实标注，而不是悄悄换一批结论。
- 代价：旧统计仍无法逐字节重算，可信度上限是「发布时指纹 + 当时口径 + 已知限制」；
  研究侧短期不能给出基于新库的完整历史统计地图；
  两套 vintage 并存期间，任何跨版本比较都必须出现在独立对照里。

**影响面 / 工作量粗估**

- Phase 1：约 10–13 个文件（`gate.py`、5 个检查脚本、1 个 vintage 解析/校验辅助或内联、2 个契约 JSON、测试、文档）；无大产物重算。**M**
- Phase 2：约 5–8 个文件（雷达构建脚本 + 主产物 + view/evidence + 测试；若替换产品视图再加指针/清单）。**M**
- Phase 3：独立新族，另算；不影响旧族。**M–L**（取决于是否产品化）

**如何回退**

- Phase 1 只新增契约与门禁判定，旧产物/旧库未改 → git revert 即可；
- Phase 2 新版本以新增文件进入，旧版本保留，回退只需切回指针与消费清单；
- Phase 3 独立新族，可归档/标 deprecated（按 §4.1 不删字节）；
- 全程不修改形成日志，回退不受 append-only 约束限制。

---

## 四、推荐与理由

**推荐路径 C。**

理由：

1. **符合根规则**：已发布结论不得就地改写；冻结 + 绑定是唯一能同时满足「不改旧字节」与「诚实交代数据来源」的做法。
2. **避免不可逆的前视偏差**：概念篮子只能冻结为 `LOST`；任何用今日成分重建的方案都违反 Point-in-Time 硬规则。
3. **控制爆炸半径**：直接把五族重算会牵动 `pattern_discovery_summary` → `workbench_eval_basis` / `candidate_digest_v0_20` → 产品指针与消费清单；混合路径把影响限制在门禁与来源登记层。
4. **区分「可重算」与「已发布」**：机制/事件产物（雷达）可以升版到 V2；概念依赖的统计结论保留旧口径标签，避免把「新库没有概念」误呈现为「旧结论错了」。
5. **给未来留接口**：V2 行业-only 研究可以作为独立新族出现，并可做 V1↔V2 敏感性对照；等未来真有了 PIT 概念成员快照，再谈重建概念统计。

**什么时候改选路径 B**：如果团队明确决定「永久放弃概念篮子，接受历史统计宇宙缩减到 218 个行业板块」，
并且愿意同步更新产品指针与重新审阅全部结论，可把行业-only 重算作为独立研究族推进（仍建议不要复用旧族名）。
**路径 A 只适合**：只需要 CI 绿 + 来源可追溯、暂时不做任何新 V2 结论的情况；它会把全部可复现性债务留在旧产物上。

---

## 五、最容易忽略的陷阱

1. **今日成分重建概念篮子 = 成分前视偏差**。哪怕只用于「最近几年」，也改变了序列定义；
   旧库的 173 条本来就是当时成分回溯，新重建会造出第二条不同口径序列，既违反 PIT，又让旧结论无法对照。
2. **旧库 `scan_meta.members:CPT_xxx` 丢失是不可逆事实**。没有成员名单就无法复现旧篮子；
   不要把「找一个备份/猜成员」写进方案前提；应直接标 `LOST_IRREPRODUCIBLE`。
3. **不能在旧产物上就地补 `data_vintage` 字段**。AGENTS §4 禁止改写已发布结论；
   改字节还会让下游 `source_sha256_16`、`source.sha256`、`ledger.sha256` 对账全部漂移。必须用 sidecar。
4. **改构建脚本也会触发上游指纹漂移**。例如 `historical_replay_v0_3` 的 `source_sha256_16` 含
   `build_theme_discovery_v0_1.py`、`theme_discovery_v0_1.json`、`new_theme_radar_v0_10_view.json` 等；
   `pattern_discovery_summary_v0_1` 内嵌 pattern 与 ledger 的 sha256。
   方案应优先改 `--check` 门禁层；必须改生产脚本时走新版本脚本。
5. **`latest` 自动发现会改变下游输入**。新增 `pattern_discovery_v0_16.json` 会被 summary / digest 自动选为最新；
   新增 `candidate_ledger_v0_3.json` 会改变 ledger latest 语义。新口径研究要另立族名，不要悄悄升号。
6. **形成日志 append-only 使 `candidate_ledger` 难以回退**。不要在 V2 上直接 `--write` 旧族账本；
   旧 CPT 候选无法结算，会污染新快照且无法删改。新账本应使用独立日志/独立族。
7. **`gate.py` 的 `ENV_PATTERNS` 含 `history_scan.db`**。任何提及该文件名的失败输出都会被归为
   `ENV_MISSING`（WARN、返回 0）——新 vintage 错误信息若不小心带文件名，就会「假绿」；
   必须用显式退出码/标记先行分类，并考虑收窄该正则。
8. **CI 没有 1.7 GB 大库**。冻结态在本地有库时必须显式 `VINTAGE_FROZEN`，在 CI 无库时也必须显式标注未重算；
   不能把「没库」和「已核对」混成同一个 PASS；也不能把冻结态当成永久免检漏洞，新产物必须绑 V2。
9. **新库不是「少了几条概念」而已**。行业板块数量、个股深度（1995 / 6,000 根）、基准覆盖与 `as_of` 都变了；
   即便只想重算行业板块，得到的也是新口径结论，必须按新版本/新族发布并重新审阅，不可宣称修复旧结果。
10. **产品侧文案与 provenance 同样关键**。只改研究侧 vintage 绑定、而页面仍把旧统计显示成当前结论，
    可信度问题只解决了一半；后续需在构建溯源/页面标注数据 vintage 与冻结限制（本轮按要求不改产品代码）。

---

## 六、本轮边界

- 仅新增本方案文档；未重算任何产物、未修改 `research/current/`、`research/research/reports/`、
  `research/scripts/`、`src/`、`docs/INDEX.md`、`docs/index_baseline.json`。
- 未运行 `build_docs_index_v0_1.py`（索引由另一会话处理）；本文件已提供完整 front-matter：
  `status / owner / date / supersedes`。
- 未提交。
