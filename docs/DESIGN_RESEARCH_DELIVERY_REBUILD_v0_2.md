---
status: current
owner: AI-analysis
date: 2026-12-24
supersedes: DESIGN_RESEARCH_DELIVERY_REBUILD_v0_1.md
---

# ThreeC 研究/交付治理体系重构方案 v0.2（回应独立评审）

> | 项目 | 值 |
> |---|---|
> | 性质 | **设计交付（修订版）**：只读分析 + 可执行方案；不改代码、不重算产物、不提交 |
> | 基线 | `HEAD 1eb381c` + 工作树既有未提交改动 |
> | 修订依据 | `docs/REVIEW_2026-12-24_DESIGN_RESEARCH_DELIVERY_REBUILD_v0_1.md`（25 条问题 + 6 阻断项） |
> | 前版 | `docs/DESIGN_RESEARCH_DELIVERY_REBUILD_v0_1.md` —— **逐字节保留、不修改**；本文件 `supersedes` 指向它 |
> | 同日约束文档 | `docs/DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md` —— **vintage 结论以它为准**，本文件不再另立一套；冲突处见 §3.8 |
> | 判定 | 采纳评审全部阻断项与中等项；放弃 v0_1 的「一次性自研完整平台」路径，改为**止血 → 只读最小切片 → 发布闭环 → 等价退役**四阶段 |

---

## 〇、对六个阻断项的直接回答

| 编号 | v0_1 的错误 | v0_2 的答案（详见对应节） |
|---|---|---|
| **B1 双版本消费** | 声称生成访问层「结构上不可能双版本」；忽略 `artifacts.ts` 正同时导出 `flu v0_4` 与 `v0_7`，以及 `new_theme_radar` 产品用 v0_9 而目录最新为 v0_11 | **撤回该断言**。别名键 `(artifact_id, alias)`；`artifact_id` 以**单个被消费 payload** 为身份单位（view / evidence 可各自独立），`current` 只指向产品实际消费版本，其他新构建版本可以是未别名版本或 `candidate`；同族允许 `current + legacy` 并存。迁移时一次性裁决 37 个 key → `(artifact_id, alias)` 映射；`legacy` 必须带 `owner / reason / expires_on`，过期由 G4 判红。机制见 §3.3。 |
| **B2 回滚语义** | 把「追加别名事件」说成秒级回滚；hash 路径与固定路径并存未裁决 | **回滚 = 追加别名事件 → 重新生成访问层 → tsc/test/build → Pages 部署（分钟级，可审计）**，不是秒级；不改成运行时 fetch。路径**二选一**：`exports/timeline_export_v1.json` 这类契约固定路径就是其唯一 canonical 位置（不复制到内容仓库）；其余产物放 `research/artifacts/<artifact_id>/<完整 sha256>.json`；旧工作树目录只读迁移、不再写入。见 §3.1、§3.5。 |
| **B3 inputs 实读** | `publish --inputs` 是人工声明，却宣称「实际读取」；删 `CHAIN` 会丢 14 节点对账 | **分两层**：`inputs_declared`（语义声明，独立可审文件）与 `inputs_observed`（`traced_run` 用 `sys.addaudithook` 捕获实际 `open()` 读取，按 sha 记录）；G1 要求 `declared ⊆ observed`、声明未读则 FAIL、多读仅 WARN。seed 阶段从产物内嵌指纹恢复依赖，恢复不了的标 `UNKNOWN`。**`check_derived_chain_v0_1.py` / `CHAIN` 不删，直到 14 节点 100% 被账本 inputs 覆盖且等价验收通过**。见 §3.4。 |
| **B4 账本工程细节** | 单文件 JSONL 追加（临时文件替换 ≠ 追加）、Windows CRLF、单行含 claims 膨胀、无误发布撤销、无 checkpoint | **放弃单文件追加以作为权威**：改为**每事件一文件** `research/ledger/events/<seq:06d>-<type>.json`（UTF-8 无 BOM、LF、单写者、目录锁、`newline='\n'`/二进制写入）；`ledger.jsonl` 只是生成器产出的只读拼接视图（不提交）。`claims` 不进事件，只存 `claims_ref`；事件 ≤ 8 KB 由 G1 校验；新增 `ARTIFACT_RETRACTED`；`registry/state.json` checkpoint（state = replay through seq N），全链重放仅 `--full` 审计；哈希链只作手工编辑/乱序检测，不宣称安全边界。见 §3.2、§3.6。 |
| **B5 行级口径 + 快照 + vintage 冲突** | 只有产物级 `confidence` 和手写 `trust_label`；漏掉 `POINTERS` 指向 DRAFT 快照；与同日的 vintage 文档结论相反（`new_theme_radar` 冻结 vs 可升版；两套状态枚举） | **行级展示契约**：每个窗口/每个 Campaign/每条可展示结论有 `row_confidence`（key、n、可比较数、分母定义、排除项、不确定性、vintage_id/vintage_state、reproducibility、verification、layer、缺失原因）；无行级数据必须显示 `UNKNOWN`，**禁止用产物级 n 顶替**，明确 `comparableYears` 不是分母。快照：迁移时把 `MS-2026-10-23-01`（DRAFT）的现行指针冲突列为显式裁决项，未裁决前保持产品行为并显示「草案未签发」徽章。vintage：**完全采纳 `DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md` 的 Path A/C 与状态枚举**——4 类概念依赖产物冻结 V1，`new_theme_radar` 可在 V2 升版（新版本、缺 CPT 标不可用，是否替换产品消费版另行裁决）；不另造一套词汇。见 §3.7、§3.8。 |
| **B6 估算** | 21–30 人日、最小切片 4–6 人日，低于自身阶段之和，漏算 schema / builder / 测试迁移 / ESLint / 等价夹具 | **承认现实量级：核心范围 35–50+ 人日**（含隐含工作），全量严格 schema + 全量提取器 + 文档分层可到 50–75。重排为 A–D 四阶段；最小切片单独 4–6 人日，但**其前必须先做 Stage A 止血 5–8 人日**，首段合计 **9–14 人日**，不再宣称 4–6。见 §七。 |

---

## 一、对评审其余问题的处理摘要

> 评审的 25 条中，阻断 6 条已列于 §〇；下列为中/严重项的明确处置，避免「只修显眼的」。

| 编号 | 评审问题 | v0_2 修正 |
|---|---|---|
| R1 | 手工登记从 5 表搬进 1 条更重的 `publish` CLI | 发布参数拆两类：机器可推导（sha/bytes/path/LF/builder.sha/时间）由 `publish` 自动算；语义输入（inputs 声明、reproducibility、verification、confidence 口径、claims）放**独立可审文件** `research/annotations/<artifact_id>/<label>.json`（带 owner），不在 CLI 长参数里；先做 **3–5 个产物提取器试点**，不承诺一开始 100% 覆盖 |
| R2 | 账本 / 生成视图 / payload 内置治理字段 / 登记表并存 | 明确优先级：**账本别名 > payload 内置字段**；payload 中 `artifact_version / status / supersedes / supersedes_note` 降级为 `LEGACY_EMBEDDED`，只读映射；新产物禁止再写这些字段（G0 FAIL）；seed 对账报告逐条裁决；两份 2026-12-23 文档冲突以 vintage 文档 + 本文件 §3.8 为唯一答案 |
| R3 | 生成视图全进 Git、确定性与「生成物陈旧」 | 定义生成器确定性规范（§3.9）；**只提交人类可读生成物**（`docs/INDEX.md`、可选的 `docs/STATUS.generated.md`、`graph.mmd` 延后）；`artifacts.generated.ts` / `current.json` 构建期生成、CI `--check` 用干净重生成 diff 校验，可不必提交；`catalog.json` 等按需生成到 `.tmp/` 或 CI artifact；文档只校验生成块（标记包裹） |
| R4/G4 | JSON Schema 维护面、动态字典、构建耗时 | 只对**37 个被 Product 消费产物**建 schema，且先 dry-run 出违规清单再修 schema；动态键用 `patternProperties`；跨字段口径仍留在 G3 代码断言；schema 覆盖范围分期，全量 78 族只要求通用 envelope（sha/size/LF）。保留现有 lazy import 策略，并在阶段 B/C 记录 `tsc/build/test` 耗时基线 |
| R5 | 宪法改写与 G5 关系 | `AGENTS.md` 只保留语义不变量和「现行视图见 `registry/current.json`」；需要放清单的地方用 `<!-- BEGIN GENERATED -->` 块，G5 只比对生成块，不解析自由文本猜版本号 |
| L6 | `.gitattributes` `eol=lf` 与现有 `-text` 冲突 | **不改现有 `research/** / exports/** / contracts/**` 的 `-text`**，也不批量转换 docs 的 CRLF；只对**新目录**声明 `text eol=lf`（`research/ledger/**`、`research/registry/**`、`research/artifacts/**`、`research/annotations/**`、`contracts/schemas/**`） |
| O1/E4 | G0–G5 不是检查变少；计数口径 25 vs 26 行 | **明确承认：组织方式简化 ≠ 检查量减少**，新增了账本/schema/生成物/消费边界检查。先只落 **3 类**：`A` 现有语义检查（原样跑）、`B` 消费边界 + 生成物一致、`C` 文档/索引；账本/vintage 检查先放在 `publish` 与现有 `--check` 内，稳定后再抽象。删除旧 gate 须有机器生成的等价映射表（旧 gate id → 新 check id → 保留断言与测试文件），同提交通过夹具。计数：**25 个门禁步骤**（21 `gate.py --id` + 4 直调）；`test_*.py` 作为步骤内调用单列，不再混算 |
| O2 | JSONL + 内容目录 vs SQLite / git tag | 对比后选 **每事件一文件 + 生成 JSONL 视图**；Git 提供不可变历史/回滚/审计，事件目录提供可读可审语义，不重复造并发与追加；不引入 SQLite 账本；Git tag 作为可选发布锚点 |
| O3/O4 | 过度铺开、事件表过大 | 砍到 4 阶段、首期三个小工具（`publish` / `build_registry` / 复用现有 `--check` + 新增 2 条）；`graph.json` / OpenLineage facet / `DECISION` 事件 / `CONSUMPTION_EXCEPTION` 事件延后或删除；事件类型收敛为 6 种（§3.2） |
| G2 | 「不删字节」与工作树收敛冲突 | 明确拆三概念：**不可变存档 = Git 历史**；**工作树物化 = 现行 + 被引用 fixture/测试依赖**；**工作树清理 = 非现行无引用版本从工作树移除但保留在 Git 历史与 sha 清单**。是否执行清理**列为用户裁决项**；未裁决前不做任何删除/移动；任何情况下不产生「旧路径 + 新内容仓库」两份现行版 |
| G3 | 迁移期双真相与未提交改动 | 进入 Stage A 起对旧五套登记表**写者冻结**；每阶段定义唯一权威与退出条件；切换在单一提交完成；`object_change_registry.json` + `refresh_downstream.py` 的 C0 **原样保留**，Stage D 才包装进新检查，不在迁移窗口重写 |
| G5 | 37 个产物 × vintage 映射表未给 | Stage A 产出**机器生成的 37 行表**（product key / 是否读 db / vintage_id 或 no_market_data / UI 状态）；未判定默认 `UNKNOWN`，**禁止默认 `AVAILABLE`** |
| G6 | 重建前快照协议无机器强制 | vintage 清单小文件入库（分 kind 计数、日期、行数、表级/年分片 manifest sha）；DB 重建/抓取脚本入口加 **pre-flight guard**：目标 db 已有 manifest 未登记或 sha 不符时拒绝覆盖，除非 `--force-after-snapshot`；`LOCAL_ONLY` 必须有 `backup_location + verified_at`，否则降级 `AT_RISK` 并在门禁告警 |
| E3 | 「0 处手改登记表」营销式验收 | 改成两条可计量指标：`manual_registry_edits = 0` **且** `semantic_input_files_committed ≤ 1`；同时列出一次发布的完整提交文件清单（payload + 事件 + 生成物），不掩盖生成物大 diff |

---

## 二、不可触碰的边界（沿用 v0_1 §八，未变）

1. **研究逻辑与口径不动**：统计方法、阈值、分母、排除、OOS/走查、Wilson、SA 规则集、生命周期、K 线五状态、提前观察边界、真实使用协议、主题池判据、对象变动登记语义。本方案只改「产物如何发布/登记/校验/展示」。
2. **语义不变量不动**：`Source ≠ Evidence ≠ Rule ≠ Historical Fact ≠ Verification ≠ Prediction`；不编造；`UNKNOWN / NOT_AVAILABLE / INSUFFICIENT` 合法；`PROVISIONAL ≠ VERIFIED`；失败年份保留；PIT/Temporal Firewall；§3.1 三层概率口径与七要素；不产出买卖信号 / 荐股 / 排序 / 概率分数。
3. **已发布字节不改**：`research/current/`、`reports/`、`exports/`、contracts 中既有文件不补字段、不改数字、不改日期、不重格式化；本方案两条设计文档（v0_1 与 vintage 文档）只读保留；v0_1 不改，本文件 `supersedes` 指向它。
4. **`research/schema/schema.sql` 冻结**：不新增表/列。
5. **数据事实不伪造**：V1 概念成员快照已丢，永久 `LOST_IRREPRODUCIBLE`；禁止用今日成分重建 `CPT_*`；禁止在 V2 上追加旧 `candidate_ledger` 形成日志；禁止用新库重算结果冒充旧结论修复。
6. **Product 语义边界不动**：月份轴第一视觉；`n ≤ 2` 只写「仅出现过」；Timeline 档案层；K 线 `NOT_APPLICABLE ≠ 未通过` / `UNCONFIRMED ≠ 日期错误`；提前观察当前市场状态不进历史详情；SA 是唯一结构对应入口；CC-* 是查询不是档案。
7. **架构硬约束**：Research 生产结论、Product 只消费版本化产物；纯静态、运行时不联网、不调用 LLM；Research 脚本是产物唯一生产者；Product 不重算研究。
8. **Git 安全**：不执行未授权 `reset --hard / clean -fd / 覆盖工作区 / force push / rebase / amend`；不 commit、不 push；不删 Git 历史字节。
9. **迁移窗口不动他人未提交工作**：`research/scripts/refresh_downstream.py`（C0 对象登记）与 `contracts/object_change_registry.json` 保持原样，不重写其语义。

---

## 三、目标架构 v0.2

### 3.1 产物身份、存储与路径（解决 L1、G2）

**身份单位修正（回应 B1）：**

- `artifact_id` = **一个被发布/被消费的 payload 文件**的稳定 slug（不是概念大族）。`new_theme_radar_v0_9_view` 与 `v0_9_evidence` 是两个 `artifact_id`（各自可停在 v0_9）；`pattern_discovery` 是一个 `artifact_id`。概念上的「家族」只作为可选分组标签 `family`，不承担 identity。
- `version_id = sha256:<完整 64 位>`；**路径使用完整 sha256**，不使用截断 16 位。
- `(artifact_id, label)` 唯一；`label` 跨 artifact 可重复（每个族都有 `v0_1`）。
- `(artifact_id, alias)` 是别名的唯一键；`current`、`candidate`、`legacy`（`legacy` 可带后缀如 `legacy:flu`，见 §3.3）。

**存储裁决（回应 B2 的「二选一」）：一个产物只有一个 canonical 位置。**

| 产物类型 | 唯一 canonical 位置 | 说明 |
|---|---|---|
| 对外契约固定路径（当前仅 `timeline_export`：`exports/timeline_export_v1.json`） | **固定路径本身** | `publish` 直接写入该路径并记录完整 sha；**不在 `research/artifacts/` 再复制一份** |
| 其余产物（新版本） | `research/artifacts/<artifact_id>/<完整sha256>.json` | 不可变；同字节跨 artifact 不重复优化延后（不是首期要求） |
| 迁移期旧产物 | 原路径（`research/current/...`、`reports/...`）**只读** | 账本登记其 `path + sha`；旧脚本仍可读；新版本不得再写旧目录；何时移出工作树见 G2 裁决 |

**关于「不删字节」与工作树膨胀（G2，需用户裁决）：**

- **不可变存档的载体是 Git 历史**（所有旧版 blob 已在历史上；`git show <commit>:<path>` 可按账本 sha 校验恢复），不要求工作树长期保留全部历史版本。
- 推荐方案（待用户批准）：**工作树只保留现行版 + 被测试/门禁显式引用的 fixture/旧版**；非现行、无引用的历史版本从工作树移除（`git rm`，保留 Git 历史与账本 sha 清单）；同步修订 AGENTS §4.1 措辞。
- 备选方案：用户坚持工作树逐字节保留 → 接受约 130MB+ 持续增长，不再承诺「收敛工作空间」。
- **未获裁决前：不删、不移、不归档任何现有文件；不双写。**
- 无论选哪条：禁止「旧路径 + 新内容目录」同时存在两份现行版。
- `research/archive/<id>/<sha>` 目录取消（避免第三份副本）；若用户选择保留工作树旧版，旧路径即其位置；否则从 Git 历史恢复。

### 3.2 账本：每事件一文件（解决 B4、L4、O2、O4）

**目录形态（唯一权威）：**

```
research/ledger/
  events/
    000001-ARTIFACT_PUBLISHED.json
    000002-ALIAS_SET.json
    ...
  .lock                     # 单写者目录锁（publish 创建；存在即拒绝并发写）
  SCHEMA.md                 # 事件字段与枚举说明
research/registry/
  state.json                # checkpoint：至 seq=N 的别名/版本投影 + head sha
  current.json              # 生成视图（供 Product/自检；非权威）
  ledger.jsonl              # 生成器拼接的只读视图（不提交，供审计/人读）
  ...
```

**事件类型收敛为 6 种：**

| type | 必需字段 | 说明 |
|---|---|---|
| `ARTIFACT_PUBLISHED` | `seq, prev_event_sha256, ts, actor, artifact_id, label, version_id, sha256, bytes, path, builder{script,sha256}, params_hash, inputs_declared[], reproducibility, verification, data_vintage, confidence_summary, claims_ref` | 不可变版本；**不含 `claims[]` 明细**；单事件 ≤ 8 KB（G1 校验） |
| `ALIAS_SET` | `seq, alias, artifact_id, label, previous, decided_by, decided_at, reason, gate_run`；当 `alias` 为 `legacy*` 时另必填 `owner, expires_on` | 晋级/回滚/标 legacy；`previous` 必须等于当前值（乐观并发） |
| `ARTIFACT_RETRACTED` | `seq, target_seq, artifact_id, label, reason, decided_by` | 撤回错误发布；版本不得参与 `current/candidate` 解析；目录/视图标 `RETRACTED` |
| `ARTIFACT_FROZEN` | `seq, artifact_id, label, frozen_kind, reason, decided_by, review_by` | 非 vintage 治理冻结；解冻用同类型 `frozen_kind: UNFROZEN`（不改旧事件） |
| `VINTAGE_REGISTERED` | `seq, vintage_id, source, content{manifest_sha256, bytes, as_of, series_counts}, availability, backup_location, verified_at, limitations, recorded_at` | Stage A 先落在 `contracts/data_vintages.json`，Stage C 起同步/迁移进账本；字段与 vintage 文档一致 |
| `LEGACY_IMPORTED` | `seq, original_path, sha256, inferred_label, inferred_alias, inferred_embedded_fields, source_registry` | 一次性种子；不改旧文件；记录无法恢复的 `inputs` 为 `UNKNOWN` |

**工程细节：**

- **不再单文件追加**：每个事件写独立文件，Git 按文件记录 diff；顺序由 `seq` 字段与文件名双保证；不做 `os.replace` 伪追加；`ledger.jsonl` 仅由 `build_registry` 生成，不提交、不作为输入。
- **单写者**：`publish` 用原子 `mkdir research/ledger/.lock` 获取锁（已存在即拒绝并提示）；写完事件再释放；文档写明同一时间只允许一个发布进程。
- **换行**：所有事件/生成物以二进制方式写入 UTF-8（无 BOM）+ LF + 结尾单换行；G1 拒绝含 `\r` 的事件与生成物。`.gitattributes` 只对新目录声明 `text eol=lf`（见 §3.9）。
- **顺序与哈希链**：`prev_event_sha256` 记录上一事件文件全文 sha256；仅用于检测手工编辑/乱序并给出可读错误；**不宣称安全边界**（有写权限者可重算；真正不可变由 Git 历史/远端保证）。
- **checkpoint**：`registry/state.json` 记录 `through_seq`、`head_sha` 与投影摘要；`build_registry` 默认从 state + 增量事件（`seq > through_seq`）计算；`--full` 才重放全部事件并与 state 对账（CI 周期性/发版前执行）。
- **误发布**：`ARTIFACT_RETRACTED` 追加撤回；`publish` 前必须 schema 干跑 + sha/LF 检查；撤回不改旧事件、不物理删内容，`catalog` 标 `RETRACTED`。
- **payload 内治理字段优先级（R2）**：账本别名 > payload 内嵌字段。`artifact_version / status / supersedes / supersedes_note` 等旧字段在 seed 时记录为 `LEGACY_EMBEDDED` 并由对账报告列出差异；新产物写入这些字段 → G0 FAIL。

### 3.3 别名、legacy 与双版本消费（解决 B1、L3）

**规则：**

1. 别名键 = `(artifact_id, alias)`；`label` 唯一范围 = `(artifact_id, label)`。
2. 每个 artifact 至多一个 `current`、至多一个 `candidate`；`legacy` 允许一个或带后缀多个（如 `legacy:flu`）。
3. `current` 的语义 = **产品/下游实际消费的版本**，不是「目录里最新的文件」。新构建的更高版本在没有 `ALIAS_SET current` 之前只是未别名版本（或 `candidate`），不影响消费。
4. `legacy` 别名是**过渡性双版本消费的显式机制**：`ALIAS_SET` 必须带 `owner / reason / expires_on`；G4 对过期 `legacy` 判红；产品页面对 legacy 渲染来源版本徽章。它取代 `consumption_legacy_allowlist.json` 的手工白名单，但**不假装双版本不存在**。
5. 生成访问层为每个被消费的 `(artifact_id, alias)` 生成显式导出 key（如 `fluHistoricalEvents` → `current v0_7`，`fluHistoricalEventsLegacy` → `legacy v0_4`），并在 `ARTIFACT_META` 标 `alias / label / sha / legacy: true`。测试若需其他版本，走测试专用静态路径并登记在生成清单中（由扫描自动列出，不手写）。

**迁移期一次性裁决（不是架构替研究决定）：**

- 产出唯一迁移输入 `research/migrations/consumption_map_v0_1.json`：37 个消费 key → `{artifact_id, alias, label, owner}`，由研究侧/用户确认一次；`build_registry` 读取它并对账实际 `src/` import。
- 已知必须裁决的两项：
  - `flu_historical_events`：现状 `artifacts.ts` 同时导出 v0_4 与 v0_7 → 裁决谁是 `current`、谁是 `legacy`（及到期日）；裁决前保持现状并全部标 `legacy`（不擅自改产品行为）。
  - `new_theme_radar`：产品消费 v0_9 view/evidence，目录最新 v0_11 → `artifact_id = new_theme_radar_view` 的 `current` 指向产品实际消费的 v0_9（除非研究侧明确决定升级）；v0_11 作为未别名构建版本存在；
- G4 校验：`consumption_map` 中每个 key 都能解析到账本别名；每个 `src/` 实际 import 都在映射中；每个 `legacy` 别名有未过期的 `expires_on`。

### 3.4 依赖：声明 + 实读追踪，不删 CHAIN（解决 B3、L2）

**两层 inputs：**

- `inputs_declared`：发布者在独立注解文件（或 `LEGACY_IMPORTED` 种子）声明的上游依赖 `{artifact_id, label, sha256, role}`；G1 在发布时校验被声明上游存在且 sha 与账本一致。**它只是声明，不冒充实际读取。**
- `inputs_observed`：构建经统一包装器 `python -m research.governance.traced_run <builder.py> --write ...` 运行；包装器用 `sys.addaudithook` 捕获 `open()` 事件中命中 `research/`、`exports/`、`research/database/*.db` 的读取路径，运行结束后按 sha 记录到 `.tmp/run_<id>/observed_inputs.json`，随注解一起提交/发布。
- **一致性规则（G1）**：`inputs_declared ⊆ inputs_observed`（声明了但未读 → FAIL，防止陈旧声明）；`observed \ declared` 非空 → WARN（首期）并列入 `unverified_observed`；新 builder 若未用 `traced_run` → 只有声明，标注 `observed: NOT_COLLECTED`（ advisory，不阻断迁移期）。
- **`CHAIN` 保留**：`check_derived_chain_v0_1.py` 的 14 节点对账**继续运行**，直到 seed 迁移满足：14/14 节点在账本有 `inputs_declared`（能从内嵌指纹 `source_sha256_16` / `source_artifact` / `source_reports` 等恢复的自动导入；`INTERNAL` / `optional_missing` / `superseded` 语义逐条映射；无法恢复的标 `inputs: UNKNOWN` 并 WARN）；且新 G1 在故障夹具上给出等价结论。此前**不删除、不改写 `CHAIN`**。
- 依赖图不强制先做：`graph.json` 延后到 Stage C 之后按需生成；门禁先直接校验事件与 inputs，不依赖图算法。

### 3.5 发布与回滚的真实链路（解决 B2、L1）

**发布（一次命令 + 一个注解文件）：**

```text
python -m research.governance.traced_run builder.py --write ...
  → research/annotations/<artifact_id>/<label>.json   # 语义输入（可审、带 owner）
  → python research/governance/publish.py --artifact <id> --label <vX> \
       --file <out.json> --annotation research/annotations/<id>/<vX>.json
```

`publish` 自动计算：sha256、bytes、path、LF 校验、builder/script sha、params_hash、时间；校验注解字段；写内容到 canonical 位置；写事件文件 `seq = max+1`；追加 `ALIAS_SET` 可选；调用 `build_registry`。

**晋级 / 回滚（真实 SLO，不再写「秒级」）：**

1. `publish` / `ALIAS_SET` 追加事件（别名 `current` 指向旧版）；
2. `build_registry` 重新生成 `current.json` + `src/data/artifacts.generated.ts`（静态 import 指向旧 sha 路径）；
3. `tsc -b` → `npm test` → `npm run build` → 部署 GitHub Pages；
4. 若生成物提交在 Git：还需 commit + push 触发 CI。
- **代价：分钟级（CI + 构建 + 部署）**；回滚前先确认 CI 绿；账本事件保证可审计；旧版本文件保留在历史/工作树，确保回退可构建。
- 不改为运行时 fetch 动态加载（保持运行时不联网/静态 import；如未来要运行时切换，需另行评估首屏请求与包体积）。
- 迁移/清理未做之前，回退只需切回旧 `artifacts.ts`/旧 workflow；旧文件仍在工作树。若未来按 G2 清理，则回退依赖 Git 历史恢复，验收需演练一次恢复。

**部署 provenance**：从 `registry/current.json` / state 生成，显示各现行产物的 `label + sha + vintage + reproducibility + gate 摘要`；不再用 `resolve_sa_artifact.py` 扫目录取最大版本。

### 3.6 门禁：先 3 类、再做等价映射；不宣称检查变少（解决 O1、E4、R4）

**先只落地 3 类（Stage C），其余检查暂留原脚本内：**

| 类 | 内容 | 形态 |
|---|---|---|
| **A 现有语义检查** | 现有 21 个 `--check` / 25 个步骤里的语义断言与 `test_*.py` **原样保留** | 由统一 runner 调用原脚本（或原函数），不重写语义 |
| **B 消费边界 + 生成物一致** | AST 检查 `src/` 只从 `artifacts.ts`/生成文件取产物；生成物 `--check`（干净重生成 diff）；legacy 别名过期检查；新产物禁写旧治理字段 | Python AST 脚本（首期不新增 npm 依赖）或后续 ESLint（单独计费，见 §七） |
| **C 文档 / 索引** | front-matter + `docs/INDEX.md` 最新；新增文档用 git diff 判定（删除 `index_baseline.json`）；生成块一致 | 沿用 `build_docs_index_v0_1.py` 规则 + 生成块比对 |

- **明确撤回「G0–G5 更少」的暗示**：v0_1 只是把 25 步重新分类，并新增账本/schema/生成物/消费边界检查；检查总量不会减少，减少的是重复的**登记表维护**。v0_2 先把 schema/账本/vintage 校验放在 `publish` 与现有脚本内部，等稳定后再决定是否抽象成 G1/G2。
- **等价性映射表（机器生成）**：从现存 `deploy.yml` / `gate.py --id` / `test_*.py` 生成 `research/migrations/gate_equivalence_v0_1.csv`：`old_gate_id, old_script, tests, new_check_id, status(keep/merge/delete), fixture_ids, owner`。CI 校验每个 `delete` 都有存在且通过夹具的 `new_check_id`；每删一条旧 gate 的同一提交必须带对应新检查与夹具。不再维护手写「语义覆盖率」口号。
- **状态枚举（与 vintage 文档统一，见 §3.8）**：`PASS / FAIL / VINTAGE_FROZEN / VINTAGE_MISMATCH / VINTAGE_UNBOUND / STALE_INPUT / NOT_APPLICABLE / SKIP_ENV`；**`VINTAGE_FROZEN` 是 WARN/未重算，不得计为 PASS，不阻断部署（已登记冻结）；`SKIP_ENV` 本地 WARN、CI 必须 FAIL**。删除 `gate.py` 的正则分类，由 runner 调用检查模块显式返回状态；`duration_ms` 不进任何被提交生成物。
- **环境与本地假红**：runner 启动时显式探测解释器/依赖/数据库并返回 `SKIP_ENV` 而非猜；本机无 Python 时本地不能当验收，以 CI（Linux + Python 3.12）为准；发布/CI 仍要求所有内容检查在 CI 通过。

### 3.7 Product 消费边界与**行级**可信度契约（解决 B5、G1、G4）

**消费边界：**

- `src/data/artifacts.ts` 仍是唯一人工入口；其内容由 `build_registry` 从账本生成（或由生成的 `artifacts.generated.ts` re-export）。生成文件包含静态 import 与 `ARTIFACT_META`。
- 保留现有 lazy import 策略（`loadStructuralAnalogyExplanations` 等按需加载），**不把 3.4 MB SA/1.6 MB early_observation 等全部塞入主包**；Stage B/C 增加 `tsc -b`、`npm test`、`npm run build` 耗时基线回归，超过阈值（建议 20%）需说明。
- 生成物一致性：CI 用干净 checkout 重新生成 → 与提交版逐字节 diff（若选择不提交生成 TS，则在 CI 生成后直接 build）；本地可选 pre-commit。
- 直连禁止：首期用 Python AST 检查 `src/` 导入（不需新依赖）；后续若引入 ESLint 单列工作量。测试直连不登记手工白名单，由扫描生成清单并在 G4 中按规则豁免。
- **`POINTERS.json` 的去向明确**：Stage C 起改为 `build_registry` 生成的只读兼容视图（字段与旧一致，内容来自账本），旧 C11 / `resolve_sa_artifact.py` 继续读它并因生成物一致而通过；Stage D 才与 C11、`resolve_sa_artifact.py` 一起删除。避免「或」与双真相漂移。

**行级口径契约（RowConfidence，先定义再存储）：**

每个可展示行（月份轴窗口 `theme_id × window`、Campaign 行、候选行等）必须能被以下字段描述：

```json
{
  "row_key": {"kind": "theme_window", "theme_id": "…", "start_month": 10, "end_month": 11},
  "artifact_id": "…", "label": "…", "sha256": "…",
  "layer": "HISTORICAL_DESCRIPTION",
  "verification": "PROVISIONAL",
  "n": 2,
  "comparable_n": 2,
  "denominator_definition": "覆盖该窗口且非 partial 的年份；不含窗口的年份不计入",
  "exclusions": [{"id": "2019", "reason": "数据覆盖不足"}],
  "uncertainty": null,
  "vintage_id": "HS-LEGACY-2026-12-03",
  "vintage_state": "LOST_IRREPRODUCIBLE",
  "reproducibility": "IRREPRODUCIBLE_FROZEN",
  "missing_reason": null
}
```

**硬规则（写入展示契约并由 G0/G3 校验）：**

1. **行级优先**：可信度条按当前点击/悬停的窗口或行渲染；**没有行级数据 → 显示 `UNKNOWN` + 原因**（如「该产物未提供逐窗口口径」），**禁止**回退显示产物级 `n` 或手写 `trust_label` 冒充行级可信度。
2. `ThemeAnnualRow.comparableYears` 这类「含窗口的年份数」**明确不是分母**；每个窗口必须给出自己的 `denominator_definition` 与 `exclusions`。
3. `layer` 闭合枚举与 §3.1 一致：`HISTORICAL_DESCRIPTION / EMPIRICAL_BASELINE_UNVALIDATED / VALIDATED_MODEL / NOT_APPLICABLE`；未建模型不得出现 `VALIDATED_MODEL`。
4. 行级数据由**提取器**从 payload 生成到 `research/derived/confidence/<artifact_id>/<sha>.json`（带 `extractor_sha256`）；提取出的数字不可被人工覆盖；人工只写口径解释；提取不出 → `UNKNOWN/NOT_APPLICABLE` + 原因。
5. 先选 **3–5 个代表性产物**（`timeline_export`、`kline_confirmation`、`structural_analogy_explanations`、`pattern_discovery_summary`、`early_observation`）做提取器样板，得出覆盖率和缺口报告；**不先承诺 100% 覆盖**，也不在行级契约验证前上线「全局可信度条」。
6. UI 用字段驱动文案（映射表），不手写字符串；例如 `vintage_state` 映射：`LOST_IRREPRODUCIBLE → 「旧口径冻结 · 不可逐字节复算」`、`AVAILABLE → 「数据 vintage：<id>」`、`UNKNOWN → 「未登记 vintage」`。

**快照 DRAFT/CANONICAL 冲突的裁决（B5）：**

- 实测：`POINTERS.json` 的 `market_snapshot.resolved_snapshot = MS-2026-10-23-01`，该快照 payload/索引 `status = DRAFT`；`index.json` 唯一 `CANONICAL` 是 `MS-2026-10-13-01`。
- 规则：账本别名 > payload 内嵌 status。迁移 seed 把「产品实际消费的快照」登记为 `current`，同时把 payload 的 `DRAFT` 记为 `embedded_status: DRAFT`，生成视图输出 `governance_flag: DRAFT_CONSUMED`，UI **必须**显示「草案未签发」徽章（沿用既有 `?snapshot=draft` 的诚实展示）。
- 这是**研究/产品裁决项**：是否把 `current` 改到 CANONICAL `10-13` 或重签 `10-23`，由用户决定；架构迁移**不擅自改**当前消费行为，只把冲突显式化并禁止新产物再内嵌两套 status。
- 新产物禁止写 `status/supersedes/artifact_version` 等治理字段（G0 FAIL）。

### 3.8 数据 vintage：与同日文档合并为唯一答案（解决 B5、G5、G6）

**总原则：不另立一套。** `docs/DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md` 是 vintage 的权威设计；本文件 v0_2 撤销 v0_1 中与之冲突的章节（v0_1 原文保留但已被 supersede）：

1. **Stage A 直接按该文档 Path A 落地**：`contracts/data_vintages.json` + `contracts/artifact_vintage_bindings.json` sidecar（不改任何已发布产物字节、不改指针）+ `gate.py` 新状态 + 五个检查脚本的 vintage 分支 + 历史基线（只拦新增）。**五道红门变为 `VINTAGE_FROZEN`（WARN，非 PASS），不是 PASS，也不是 CONTENT_ERROR。**
2. **状态枚举合并（唯一一套，沿用 vintage 文档）**：

| 层 | 枚举 | 含义 |
|---|---|---|
| vintage 可得性 | `AVAILABLE / LOST_IRREPRODUCIBLE`（扩展 `LOCAL_ONLY` 时须带 `backup_location + verified_at`，否则 `AT_RISK`） | 数据快照本身状态 |
| 产物绑定 | `FROZEN_VINTAGE_LOST / VINTAGE_FROZEN` | 绑定已丢失 vintage；门禁仅结构/不变量，状态 WARN |
| 门禁异常 | `VINTAGE_MISMATCH / VINTAGE_UNBOUND` | 跨 vintage 不可比（红）；新产物未绑定（红；历史基线豁免） |
| 旧 v0_1 词汇 | `FROZEN_UNREPRODUCIBLE` 仅作为旧提案名 | **不采用**；展示标签从上述字段映射 |

3. **五类产物的统一答案（采纳 vintage 文档 Path C，修正 v0_1「五类一律冻结」）**：

| 产物 | 处置（两份文档一致） |
|---|---|
| `pattern_discovery` · `candidate_ledger`（含快照）· `historical_replay` · `theme_discovery` | **冻结到 V1**，绑定 `FROZEN_VINTAGE_LOST`；不重算、不升版；标注旧口径、概念成分快照丢失、不可逐字节复算 |
| `new_theme_radar` | **不冻结为永久**：可在 V2 升版（如 `v0_12` + 新 view/evidence），缺失 CPT 观察标 `NOT_AVAILABLE_IN_VINTAGE`，不得用代理/今日成分补造；是否替换产品消费版本另行裁决（按 §3.3 的 current 决策） |
| 未来行业-only 研究 | **另立新 `artifact_id`**（如 `seasonal_industry_v1`），声明 `scope=INDUSTRY_BOARD_ONLY`、`concept_basket_status=ABSENT`，不新增 `pattern_discovery_v0_16` 触发 latest 语义 |

4. **37 个被消费产物 × vintage 映射**：Stage A 产出机器生成的 37 行表（product key / 是否读 `history_scan.db` / 间接依赖源 / `vintage_id` 或 `no_market_data` / UI 状态）；**未判定默认 `UNKNOWN` 并在 UI 显示「未登记 vintage」**，禁止默认为 `AVAILABLE`。
5. **防复发（机器强制，G6）**：
   - `vintages.json` 入库最小清单：分 kind 序列数、日期范围、行数、按表/按年分片 manifest sha；不要求整库入库；
   - 任何重建/抓取脚本写目标 DB 前执行 pre-flight：若目标路径已存在且其 manifest 未登记或 sha 不符 → **默认拒绝覆盖**；只有 `--force-after-snapshot` 且先落新 vintage 记录与快照才可继续；
   - `LOCAL_ONLY` 必须带 `backup_location + verified_at`，缺失则降级 `AT_RISK` 并在 G2 告警；恢复脚本 `--check` 验证清单哈希；
   - 在 Stage C 账本就绪后，vintage 记录写入 `VINTAGE_REGISTERED` 事件，binding 作为产物发布属性/独立事件保留同一字段名，不双写两套。

### 3.9 生成器确定性、文档与 `.gitattributes`（解决 R3、R5、L6）

**确定性契约（所有生成器强制）：**

- UTF-8 无 BOM、LF、文件结尾单换行；JSON 使用固定格式（`ensure_ascii=False, sort_keys=True, indent=2` 或紧凑分隔符，按文件类型固定）；路径全部 POSIX `/`；
- **禁止**时间戳、机器名、绝对路径、`duration_ms`、随机数进入任何被提交生成物；时间只来自账本事件 `ts`；
- 幂等：同一输入连续两次生成逐字节一致；CI `--check` 在临时目录重生成后与提交版逐字节 diff；
- 生成物分级：人类可读（`docs/INDEX.md`、可选 `docs/STATUS.generated.md`、`graph.mmd`）可提交；构建输入（`current.json`、`artifacts.generated.ts`）CI 生成 + diff 校验（可提交也可不提交，二选一由实施时固定）；查询型大视图（`catalog.json` 等）不提交，按需生成到 `.tmp/` 或 CI artifact；
- G5 只比对 `<!-- BEGIN GENERATED --> … <!-- END GENERATED -->` 块，不解析自由文本猜版本号。

**`.gitattributes`（L6）：**

- **保持**现有 `research/**`、`exports/**`、`contracts/**` 的 `-text` 与 docs 历史规则不变；**不批量转换** docs 的 CRLF。
- 仅对**新增目录**追加：`research/ledger/**`、`research/registry/**`、`research/artifacts/**`、`research/annotations/**`、`contracts/schemas/**` 声明 `text eol=lf`。
- `publish` 与生成器写文件时显式 `newline='\n'` 或二进制 UTF-8；拒绝 CRLF；不依赖操作系统默认文本模式。

**文档与索引：**

- `docs/INDEX.md` 继续由 `build_docs_index_v0_1.py` 从 front-matter 生成；删除 `docs/index_baseline.json`，新增文档用 git diff 判定；历史文档保持 `unclassified`，不强制回填。
- `docs/PROJECT_STATE.md` 拆分与 docs 分层**后置到 Stage D**，不在首期扩大范围；如需显示当前状态，先只生成一个受控块（不搬 3,777 行）。
- AGENTS.md 的版本表/清单改为引用生成视图；若保留表格则包进生成块。

---

## 四、迁移路线（重排为 A–D 四阶段）

> 每阶段可独立回退；**旧表在 Stage A 起到切换前写者冻结**（只读，不再手工更新），避免影子对账追移动靶。若期间必须发布新版本，要么暂缓，要么*只*走新发布工具；不得两套写入口并存。

### Stage A · 止血：vintage sidecar + 门禁新状态 + preflight（不改产物字节）

- 按 `DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md` Phase 1 落地：`contracts/data_vintages.json`、`contracts/artifact_vintage_bindings.json`；`gate.py` 新分类状态（显式退出码/标记优先，不用正则）；五个检查脚本 vintage 分支；历史基线（只拦新增）；37 产物 vintage 映射表（未判定 `UNKNOWN`）；DB 重建 pre-flight guard + `LOCAL_ONLY` 备份字段（G6）。
- 不改任何产物/指针/产品；不删旧 gate。
- **验收**：五道红门输出 `VINTAGE_FROZEN`（WARN、非 PASS）且结构/不变量检查照常跑；新产物缺 vintage 红；37 行映射表生成且 `UNKNOWN` 默认；pre-flight 在已存在未登记 DB 上拒绝覆盖。**回退**：纯新增逻辑 + `git revert`。
- 估 **5–8 人日**。可并行：37 映射表盘点与实现。

### Stage B · 只读最小切片：3–5 产物 → `current.json` + 行级可信度页面

- 选 3–5 个代表产物（`timeline_export`、`kline_confirmation`、`structural_analogy_explanations`、`pattern_discovery_summary`、`early_observation`）写提取器 → 生成只读 `current.json`（含 provenance/行级 `row_confidence` 派生子集）+ 一个页面/窗口展示「版本、n、口径层、分母/排除、vintage 状态、缺失原因」；不能确认的字段显示 `UNKNOWN`，不显示产物级 n。
- **不动旧表、不动 CI、不写 ledger、不改产品现有消费路径**（可在新路由/预览页验证）；同时记录 `tsc -b` / `npm test` / `vite build` 耗时基线（G4）。
- **验收**：展示契约字段完整；每个窗口有独立 n/分母/排除或 `UNKNOWN`；提取器数字与 payload 一致；构建耗时无明显退化；用户能看到「结论 → 可信度」。**回退**：删除新增只读文件/预览页。
- 估 **4–6 人日**。依赖 Stage A 的映射口径可并行设计，但**不得在 Stage A 前自称为最小切片**。

### Stage C · 发布闭环：事件目录 + 别名/legacy + 消费边界 + 生成访问层

- 实现 `publish`（事件文件 + 内容落盘 + 注解文件）、`build_registry`（state/checkpoint + `current.json` + `artifacts.generated.ts` + 生成只读 `ledger.jsonl`）、`traced_run`、迁移 `consumption_map_v0_1.json`（37 key 裁决）与 legacy 别名机制；旧表写者冻结 → 在单一提交切换权威；G4 消费边界检查（Python AST 首期，ESLint 可选另计）；21 个测试文件迁移/豁免；30+ builder 逐步接入 `traced_run`/publish（首期新版本走 publish，旧版本只 seed）；保留 `CHAIN` 与所有现有 `--check` 并行运行。
- **验收**：沙盒新增版本：payload + 注解 + 事件 + 生成器 → CI 绿，`manual_registry_edits = 0`、`semantic_input_files_committed ≤ 1`；回滚演练走完整「事件 → 生成 → 构建 → 部署」并计时；`flu`/`new_theme_radar` 映射显式；`CHAIN` 14 节点覆盖报告（未覆盖标 `UNKNOWN`，仍不删）；旧表冻结后无双写。
- 估 **14–24 人日**（拆分见 §七；含 builder 改造、测试迁移、G4、消费映射裁决与生成物确定性实现，不含全量 37 schema）。

### Stage D · 等价退役、schema 收口与清理（等新体系稳定一个发布周期后）

- 生成 `gate_equivalence_v0_1.csv`，逐条退役旧 gate（每删一条带等价新检查 + 夹具）；`POINTERS.json` + C11 + `resolve_sa_artifact.py` 一并删除（已由生成视图与账本取代）；`CHAIN` 仅在 14 节点 100% 覆盖且夹具通过后退役；37 个消费产物 schema 编写 + dry-run 修复（如不在 Stage C 做则在此；动态键用 `patternProperties`，其余 80+ 族只要求 envelope）；旧版本工作树清理**仅在用户批准 G2 后**（`git rm` 保留 Git 历史与 sha 清单）；docs/PROJECT_STATE 拆分与分层（最后做）。
- **验收**：每条旧 gate 的 target 存在且夹具通过；无手写现行版本表；无 legacy 过期消费；旧路径清理前已演练按 sha 从 Git 恢复；文档生成块与账本一致。**回退**：旧文件在 Git 历史，可恢复；删除仅在确认覆盖后。
- 估 **12–25 人日**（取决于是否全量 37 schema、是否 G2 清理、docs 拆分）。

**阶段依赖与并行：**

- 必须串行主线：A → B（验证展示契约）→ C（发布闭环）→ D（删除与清理）。
- 可并行：Stage A 的 37 行映射与 Stage B 提取器原型；Stage B 的耗时基线；Stage C 的测试迁移评估；Stage D 的 docs 准备。
- 不并行：旧表写入与新账本写入口；legacy 裁决与产品消费替换。

---

## 五、删除 / 替换清单（修正计数口径）

### 5.1 25 个只读门禁步骤（与 §1.2 口径一致；测试脚本并入所属步骤，不另列一行）

| # | 旧门禁步骤 | 处置 | 目标 / 说明 |
|---|---|---|---|
| 1 | `audit_consumption_refs.py --check` | 合并 | G4 消费边界检查；消费关系由 `consumption_map` + AST 生成；四件套不再手改 |
| 2 | `build_archive_manifest_v0_1.py --check` | 删除 | 工作树清理按 G2 用户裁决；不可变存档 = Git 历史 + 账本 sha |
| 3 | `check_family_version_count.py --check` | 删除 | 身份改为单 payload artifact；不再需要「同族版本数不得增加」补丁 |
| 4 | `build_docs_index_v0_1.py --check` | 合并 | G5：索引生成 + 新增文档 git diff 判定；删 `index_baseline.json` |
| 5 | `restore_market_data_check` | 保留（移位） | 数据准备/环境层 + vintage 清单 hash 校验；失败必阻断 |
| 6 | `theme_market_performance`（含契约测试） | 合并 | 语义检查进 A 类；测试保持运行 |
| 7 | `participant_evidence`（含不变量测试） | 合并 | 同上 |
| 8 | `market_limit_up_audit`（含 ST 规则测试） | 合并 | 双口径/ST 不变量保留 |
| 9 | `historical_market_roles`（含 PIT 不变量测试） | 合并 | PIT 全路径保留 |
| 10 | `forward_observation` | 合并 | 语义保留；接入 vintage 状态 |
| 11 | `seasonal_patterns_v0_5`（含测试） | 合并 | 协议/OOS/结构保留；跨 vintage 走 `VINTAGE_FROZEN` |
| 12 | `pattern_summary` | 合并 | 上游 sha 对账由 inputs/账本校验 |
| 13 | `candidate_ledger_v0_2`（含测试） | 保留（拆分） | 形成稳定性保留为领域不变量；结算按 vintage 门 |
| 14 | `new_theme_radar`（含测试） | 合并 | 语义保留；V2 可升版按 vintage 文档 |
| 15 | `theme_discovery` | 合并 | 语义保留；概念映射在 V2 标不可用 |
| 16 | `validate_db` | 合并 | 源数据契约检查保留 |
| 17 | `validate_timeline_export` | 合并 | export 契约 schema / 结构检查保留 |
| 18 | `validate_market_snapshot` | 合并 | 结构保留；快照版本兼容由生成视图/裁决表达 |
| 19 | `validate_historical_research_intake --check` | 合并 | 证据门槛保留 |
| 20 | `refresh_downstream --check`（C0–C11） | 拆分合并 | C0 对象登记**原样保留**（Stage D 才包装）；C1/C4/C5/C9/C10 语义保留；C8 保留；C2/C3/C6/C7/C11 由生成视图/契约取代（**C11/POINTERS 随 Stage D 一并退役**） |
| 21 | `check_derived_chain_v0_1 --check` | **保留至覆盖达标** | 14 节点覆盖 100% 且等价夹具通过前不删；之后由账本 inputs + 校验替代 |
| 22 | `check_real_use_protocol_v0_1 --check` | 保留（改状态） | 无记录 → `NOT_APPLICABLE`，不静默 PASS |
| 23 | `admit_new_themes_v0_1 --check` | 保留 | 入池/退出治理语义不动 |
| 24 | `build_historical_info_events_v0_1 --check` | 合并 | 页级指纹/覆盖守恒保留 |
| 25 | `build_historical_replay_v0_3 --check` | 合并 | 不变量保留；V1 vintage 冻结状态 |
| 附 | `resolve_sa_artifact.py` / `gate.py` 正则分类 | 删除（Stage D / 替换） | 前者随 POINTERS 退役；后者由统一 runner 显式状态替代 |

> 说明：上表 25 行严格对应 §1.2 的 25 个步骤（`test_*.py` 不拆行）；G0–G5 重新分类不是「检查变少」，所有语义断言与测试均须在等价映射表中找到 target。

### 5.2 五套（七处）登记表去向

| 现有 | 处置 | 目标 |
|---|---|---|
| AGENTS §4 / §4.1 / §5.1 表 | 改为语义不变量 + 指向生成视图 | 生成块由 G5 校验 |
| `POINTERS.json` | 迁移期保留；Stage C 降为生成只读视图；Stage D 删除 | `registry/current.json` |
| `consumption_manifest.json` | 生成视图 | `registry/consumption.json`（可选生成） |
| `consumption_registrations.json` / `consumption_baseline.json` / `consumption_legacy_allowlist.json` | 删除（迁移种子后） | 由 `consumption_map_v0_1.json`（一次性裁决）+ 账本 `legacy` 别名（带 `expires_on`）取代；不保留长期基线 |
| `artifact_family_baseline.json` | 删除 | 一 artifact 一 current 由账本约束 |
| `archive/MANIFEST.json` + `superseded`/`frozen_reason` | 删除/降级为生成视图与事件 | 归档取消或按 G2 裁决；冻结/取代由事件表达 |
| `docs/INDEX.md` | 保留生成视图 | 继续生成；`index_baseline.json` 删除 |
| `CHAIN` | 暂留，满足覆盖后删 | 账本 inputs + A 类检查 |
| `deploy.yml` 逐检查步骤 / `gate.py` 正则汇总 | 合并为 runner（3 类起步） | `run_gates.py` + 等价映射 |
| `object_change_registry.json` + C0 | 保留 | 领域数据，原样迁移包装 |

---

## 六、需要用户裁决的开放项（不替用户决定）

1. **G2 工作树清理**：A. 不可变存档 = Git 历史，工作树只保留现行 + 被引用 fixture（推荐）；B. 工作树继续逐字节保留所有旧版（接受 ~130MB+）。未裁决前不删不移。
2. **快照 DRAFT 冲突**：`current` 保持产品实际消费的 `MS-2026-10-23-01`（显示「草案未签发」）还是切到 `CANONICAL` `MS-2026-10-13-01` / 重签；架构只显式化，不改行为。
3. **`flu_historical_events` v0_4 / v0_7 与 `new_theme_radar` v0_9 / v0_11 的现行版裁决**：由研究侧/用户确认映射；裁决前两者都显式标出（不擅自升级）。
4. **`new_theme_radar` 是否在 V2 升版并替换产品消费版本**：vintage 文档 Path C 允许；替换产品指针另行决定。
5. **schema 覆盖范围**：首期只做 37 个被消费产物（推荐），或全量 78 族（额外 9–18 人日）。

---

## 七、工作量与优先级（修正 B6）

### 7.1 分阶段估算（人日，含隐含工作）

| 阶段 | 范围 | 粗估 |
|---|---|---:|
| **Stage A 止血** | vintage sidecar 契约 + `gate.py` 状态显式化 + 5 个检查 vintage 分支 + 37 行映射表 + pre-flight guard/备份字段 | **5–8** |
| **Stage B 只读最小切片** | 3–5 产物提取器 + 只读 `current.json` + 行级可信度单页/窗口 + 构建耗时基线 | **4–6** |
| **Stage C 发布闭环** | 事件目录 + `publish`/`build_registry`/`traced_run` + 状态 checkpoint + 别名/legacy/迁移映射 + 生成访问层 + G4 AST/ESLint（0.5–1） + 21 测试文件迁移（2–3） + ~30 builder 接入（6–10） + 确定性/生成 diff | **14–24** |
| **Stage D 等价退役与收口** | 等价映射表 + 夹具 3–5 + 逐条退役旧 gate + `POINTERS`/C11/`resolve_sa_artifact`/`CHAIN` 退役 + 37 schema dry-run（9–18，若首期不做则放这里）+ confidence/claims 提取评审（3–6，若未在 B 完成）+ G2 清理（如批准，2–4）+ docs 分层（3–5） | **12–25**（若含全量 schema/提取器/文档） |
| **合计（核心，不含全量 37 schema 与 G2 清理）** | | **约 35–45 人日** |
| **合计（含全量 schema + 提取器评审 + 清理/文档）** | | **约 45–60+ 人日** |

> 承认评审的量级判断：**v0_1 的 21–30 人日不现实**；本方案核心即 35–50+ 人日。明确列出被 v0_1 低估的项：37 个异构 payload 的 schema/提取（9–18 + 3–6）、30+ builder 改造（6–10）、21 个测试文件迁移（2–3）、ESLint（0.5–1；首期可用 Python AST 规避新依赖）、25 gate 等价夹具（3–5）、docs 拆分（3–5）、工作树清理/引用修复（2–4）。

### 7.2 优先级

1. **先 Stage A（5–8 人日）**：止血五道红门 + 防止 DB 再次被覆盖；不改任何产物。
2. **紧接 Stage B（4–6 人日）**：只读最小切片验证行级契约与提取器；首段合计 **9–14 人日**。**不再宣称 4–6 人日完成**。
3. Stage C（14–24 人日）：发布闭环与消费边界；只有 Stage B 的展示契约验证通过后才做，避免先上错的可信度条。
4. Stage D（12–25 人日）：等价退役与清理；等新体系稳定一个发布周期后，按用户裁决执行。
5. **最小投入、对「看到结论 → 看到可信度」提升最大的一步**：Stage B 的「3–5 产物 + 行级可信度单页」是用户可见收益；但它**依赖 Stage A 的 vintage 状态与映射**。把两者合并为第一个交付切片 9–14 人日，而不是 v0_1 的 4–6。

### 7.3 可计量验收（替代营销式口号）

- `manual_registry_edits = 0` 且 `semantic_input_files_committed ≤ 1`（一次发布列清提交文件：payload + 注解 + 事件 + 生成物）。
- 每次发布后 CI 重生成 diff = 0；确定性规范检查通过。
- 100% 被展示的行有 `row_confidence` 或显式 `UNKNOWN + missing_reason`；无任何界面把产物级 `n` 当行级 `n`。
- 2026-10-23 快照的 `DRAFT` 状态在页面/生成视图可见；未裁决前不改产品行为。
- 五道红门为 `VINTAGE_FROZEN`（非 PASS、非 CONTENT_ERROR）；新产物缺 vintage = FAIL；pre-flight 覆盖未登记 DB 被拒。
- `CHAIN` 14 节点覆盖报告可机读；未达标前脚本仍在跑。
- 回滚演练记录真实耗时（事件 → 生成 → 构建 → 部署），不写「秒级」。

---

## 附录 A · 关键结构示例（v0.2 修订）

### A.1 事件文件（每事件一文件，≤8 KB）

```json
{
  "seq": 412,
  "prev_event_sha256": "…",
  "type": "ARTIFACT_PUBLISHED",
  "ts": "2026-12-24T10:00:00Z",
  "actor": "user:owner",
  "artifact_id": "kline_confirmation",
  "label": "v0_6",
  "version_id": "sha256:完整64位…",
  "sha256": "完整64位…",
  "bytes": 123456,
  "path": "research/artifacts/kline_confirmation/完整64位….json",
  "builder": {"script": "research/scripts/build_kline_confirmation_v0_6.py", "sha256": "…"},
  "params_hash": "…",
  "inputs_declared": [{"artifact_id": "timeline_export", "label": "1.3", "sha256": "…", "role": "source"}],
  "inputs_observed_ref": "research/annotations/kline_confirmation/v0_6.run.json",
  "reproducibility": "FULL",
  "verification": "VERIFIED",
  "data_vintage": "HS-2026-12-11",
  "confidence_summary": {"layer": "HISTORICAL_DESCRIPTION", "n": 68},
  "claims_ref": "research/claims/kline_confirmation/完整64位….json"
}
```

### A.2 语义注解文件（人工可审，独立于事件）

```json
{
  "annotation_version": "v0_1",
  "artifact_id": "kline_confirmation",
  "label": "v0_6",
  "owner": "research-owner",
  "inputs_declared": [{"artifact_id": "timeline_export", "label": "1.3", "role": "source"}],
  "reproducibility": "FULL",
  "verification": "VERIFIED",
  "confidence": {"layer": "HISTORICAL_DESCRIPTION", "n": 68, "notes": "…"},
  "claims": [{"id": "…", "layer": "HISTORICAL_DESCRIPTION", "evidence_refs": ["…"]}]
}
```

### A.3 `current.json` 投影（由 state + 事件增量生成）

```json
{
  "through_seq": 415,
  "head_sha256": "…",
  "artifacts": {
    "flu_historical_events": {
      "current": {"label": "v0_7", "sha256": "…", "path": "research/current/flu_historical_events_v0_7.json"},
      "legacy": [{"alias": "legacy:flu", "label": "v0_4", "sha256": "…", "owner": "product", "expires_on": "2027-03-31"}],
      "embedded_status": null,
      "resolution": {"state": "OK"}
    },
    "market_snapshot": {
      "current": {"label": "MS-2026-10-23-01", "sha256": "…", "embedded_status": "DRAFT"},
      "governance_flag": "DRAFT_CONSUMED",
      "resolution": {"state": "SNAPSHOT_DRAFT"}
    }
  }
}
```

### A.4 行级 `RowConfidence`（单独派生文件，不入事件）

见 §3.7 示例；由提取器生成到 `research/derived/confidence/<artifact_id>/<sha>.json`，G0 校验提取器 sha 与字段完整。

---

## 附录 B · 参考来源（沿用 v0_1 外部调研，不新增结论）

- 契约/门禁分级：[dbt Model contracts](https://docs.getdbt.com/docs/mesh/govern/model-contracts) · [dbt state selection](https://docs.getdbt.com/reference/node-selection/methods) · [dbt severity](https://docs.getdbt.com/reference/resource-configs/severity) · [dbt exposures](https://docs.getdbt.com/docs/build/exposures)
- 内容寻址与版本化：[DVC .dvc files](https://dvc.org/doc/user-guide/project-structure/dvc-files) · [lakeFS internals](https://docs.lakefs.io/concepts/internals/) · [Iceberg spec](https://iceberg.apache.org/spec/) · [Iceberg branching](https://iceberg.apache.org/docs/latest/branching/)
- 资产编排：[Dagster software-defined assets](https://docs.dagster.io/concepts/assets/software-defined-assets) · [Prefect assets](https://docs.prefect.io/v3/concepts/assets)
- 双时态与账本：[Martin Fowler Bitemporal History](https://martinfowler.com/articles/bitemporal-history.html) · [Event Sourcing](https://martinfowler.com/eaaDev/EventSourcing.html)
- 可复现构建：[Nix manual](https://nixos.org/manual/nix/stable/) · [Bazel glossary](https://bazel.build/reference/glossary) · [Bazel remote caching](https://bazel.build/remote/caching)
- 注册表与基线：[MLflow Model Registry](https://mlflow.org/docs/latest/model-registry/) · [SonarQube new code](https://docs.sonarsource.com/sonarqube-server/latest/user-guide/clean-as-you-code/about-new-code/) · [CVE Lite ratcheting](https://owasp.github.io/cve-lite-cli/docs/ratcheting)
- 血缘：[OpenLineage Object Model](https://openlineage.io/docs/spec/object-model/) · [Facets](https://openlineage.io/docs/spec/facets/)
- 仓库内依据：[REVIEW_2026-12-24_DESIGN_RESEARCH_DELIVERY_REBUILD_v0_1.md](REVIEW_2026-12-24_DESIGN_RESEARCH_DELIVERY_REBUILD_v0_1.md) · [DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md](DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md)

---

*本文件为修订设计交付；v0_1 逐字节保留；未修改代码、产物、契约或数据库；未 commit / push。*
