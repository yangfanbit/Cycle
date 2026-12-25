---
status: audit
owner: AI-analysis
date: 2026-12-24
supersedes: null
---

# 独立评审：《ThreeC 研究/交付治理体系重构方案 v0.1》

> | 项目 | 值 |
> |---|---|
> | 性质 | **外部架构评审（只读）**：未参与方案撰写；未修改方案原文、未改代码/数据/产物、未提交 |
> | 评审对象 | `docs/DESIGN_RESEARCH_DELIVERY_REBUILD_v0_1.md`（2026-12-23，754 行） |
> | 基线 | `HEAD 1eb381c` + 工作树既有未提交改动（`docs/INDEX.md`、`research/scripts/refresh_downstream.py`、`contracts/object_change_registry.json`、三份 2026-12-23 设计文档） |
> | 方法 | 逐条对照仓库实测（文件数、体积、指针、快照、manifest、CI、`.gitattributes`、`src/` import、payload 顶层结构），不采纳方案自述数字作为论据 |
> | 立场 | **外部评审，专挑问题**：把方案当作待审提案，不替它圆场；每条问题给严重度、论证、可执行修法 |

---

## 〇、结论先行

### 判定：**不能直接动工**（方向对，但有 6 个阻断级问题必须先修）

方案的问题诊断是本轮所有设计文档里最准的：病灶确实是「**产物身份 = 文件路径 + 文件名版本号**」，由此派生出五/七处手工登记、字节锁冻结、例外膨胀、规则与脚本不一致。目标原则（内容不可变、显式状态、诚实默认、不碰研究逻辑）也基本正确。

但方案把「诊断」直接跳到了「**自研一套事件溯源 + 内容寻址 + 别名注册 + 生成式门禁框架**」，而在五个被要求重点审的维度上都能找到会导致返工的硬伤：**身份与别名的语义未收敛、`inputs` 记录的不是"实际读取"、账本 JSONL 的工程可行性没论证、可信度展示缺少"行级口径"契约、估算把大量隐性工作排除在外**。

### 必须先修的条目（阻断级，按优先级）

| 编号 | 一句话 | 对应问题 |
|---|---|---|
| **B1** | 别名/标签/双版本消费的语义自相矛盾；`src/data/artifacts.ts` 现在就同时消费 `flu_historical_events` v0_4 与 v0_7，「生成访问层结构上不可能双版本」是错的 | L3 |
| **B2** | 用 sha 路径 + 生成式 `artifacts.generated.ts` 做 Product 静态 import：回滚不是"一次别名"而是"重新生成 + tsc + build + 部署"；hash 路径与固定路径两套并存未裁决 | L1 |
| **B3** | 「记录 builder 实际读取的 inputs」做不到——`publish.py --inputs` 是人工声明，与现有 `CHAIN` 手写注册表同病；删 `CHAIN` 会丢掉现存 14 节点派生链核对 | L2 / L5 |
| **B4** | JSONL 账本的关键工程细节不成立/缺失：原子追加、Windows 换行、单行含 `claims[]` 可能到 MB 级、误发布无法撤销、全链重放无 checkpoint | L4 |
| **B5** | 可信度条（用户目标第二段）没有**行级口径绑定**设计；且与 payload 内置治理字段、以及同日的 vintage 设计文档存在双重真相/直接冲突 | R2 / G1 / G5 |
| **B6** | 估算不成立：最小切片 4–6 人日低于其自身阶段估算之和；总估 21–30 人日漏掉 schema 迁移、builder 改造、测试迁移、ESLint、门禁等价性夹具等至少 15–25 人日 | E1 / E2 |

**建议的正确起手式**（修订后的最小切片，见 §四）：先按同日的 `docs/DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md` 的 **Path A（sidecar 绑定 + 门禁新状态，S–M）止血**，再做一个「**3–5 个产物 → 只读生成 `current.json` → 一个页面显示行级可信度**」的只读切片；新表/新门禁体系全部后置。

---

## 一、方案基线的实测核对

> 目的：先确认方案的事实基础是否可信。**大部分数字准确**，但有若干口径瑕疵与被漏掉的关键事实。

| 项 | 方案 §1.1–§1.4 声称 | 本轮实测 | 判定 |
|---|---|---|---|
| `research/scripts/*.py` | 209 | 209 | ✓ |
| `docs/*.md` | 144 | 145（含 `INDEX.md`，即正文文档 144） | ✓（口径一致） |
| `research/current/` | 212 文件 / 66.1 MB | 212 / 63.1 MiB（= 66.1 MB 十进制） | ✓（单位差异） |
| `research/research/reports/` | 193 文件 / 72.2 MB | 193 / 68.8 MiB（= 72.1 MB 十进制） | ✓ |
| 产品直连产物 | 37 产物 / 37 import / 21 消费文件 | 37 / 37 / 21 | ✓ |
| 版本族基线 | 78 族 / 222 版本文件 | 78 族（35 族多版本），文件计数同源 | ✓ |
| `deploy.yml` 只读门禁 | 25 项（21 个 `gate.py --id` + 4 个直调 `--check`） | 21 + 4 = 25 | ✓（但 §7.1 表有 26 行 + 2 附，计数口径不严，见 E4） |
| `POINTERS.json` | 8 个 key | 8 个 key | ✓ |
| 快照绑旧 SA | `MS-2026-10-23-01` 的 `candidates_source` 指向 SA `v0_13`，指针已到 `v0_15` | 确认：`candidates_source.artifact_version="0.13"` | ✓ |
| 同上，**方案漏掉** | — | 该快照自身 `status="DRAFT"`；`index.json` 里唯一 `CANONICAL` 是 `MS-2026-10-13-01`；而 `POINTERS.json` 的 `resolved_snapshot` 指向的正是这个 **DRAFT** | **新发现（R2/G1）** |
| `gate.py` 正则吞错 | `ENV_PATTERNS` 含 `history_scan\.db`，失败输出提到即归 `ENV_MISSING` 返回 0 | 确认：`ENV_PATTERNS` 同时含 `history_scan.db` / `cycle_research.db` / `market_data.db`；`ENV_MISSING` 非 strict 时 `return 0` | ✓ |
| `.gitattributes` 现状 | 方案 §5.2.3 要「对研究/契约/文档文本强制 `eol=lf`」 | 现状是 `research/**` `exports/**` `contracts/**` 为 **`-text`（禁止任何 EOL 转换）**，只有 workflow 与两份锁字节规则文档单独处理；`docs/` 实测 **137/153 份在工作树是 CRLF**（`core.autocrlf=true` 所致）；`research/current` / `reports` / `contracts` / `exports` 实测 0 CRLF | **方案与现状冲突（L6）** |
| ESLint | §5.7.3 用 ESLint `no-restricted-imports` 强制消费边界 | `package.json` 无 ESLint（只有 react/vite/vitest/typescript），仓库无任何 `*eslint*` 配置 | **未计入的新依赖（E2）** |
| 本机 Python | 痛点 #7 提到「本机无 python3 假红」 | `python`/`python3` 均为 WindowsApps 9009 存根，无 `py` 启动器，无 miniconda；**本机无法运行任何 `--check`** | ✓ 痛点真实；也意味着本机 `SKIP_ENV` 的"绿"没有验收价值 |
| 37 个被消费产物结构 | 方案假设可从既有字段提取统一 `confidence`（n / 分母 / 不确定性 / vintage） | 37 个共约 9.47 MB，顶层字段**完全异构**：`timeline_export_v1`=`contract/.../campaigns`；`new_theme_radar_v0_9_evidence` 顶层就是 `EVT-*` 键字典（无固定属性）；`kline_confirmation_v0_5` 只有 `summary/by_campaign`；`structural_analogy_explanations_v0_15` 3.4 MB；多数没有统一 `n`/`denominator`/`vintage` 字段 | **隐含工作量被低估（R1/G1/E2）** |
| 双版本消费 | §5.7 声称生成访问层「同一 artifact 双版本同时 import 结构上不可能」 | `src/data/artifacts.ts` 第 42–44 行**现在**就同时导出 `fluHistoricalEventsV0_4` 与 `V0_7`（同族两版） | **方案断言被现状反驳（L3）** |
| `CHAIN` 依赖来源 | §5.4 称发布时记录"实际读取"的 inputs，可替代 `CHAIN` | `check_derived_chain_v0_1.py` 的 14 个节点靠**产物内嵌字段**（`source_sha256_16` 等，且每份 `decl.path/kind` 不同）或 `EXTERNAL_FILE`；`frontier_board_v0_1` 已 `SUPERSEDED` + `frozen_reason` 冻结 | **依赖不能自动升级为"实际读取"（L2）** |
| 两份 2026-12-23 设计文档 | 附录 B 引用了 vintage 文档，但正文用另一套词汇与结论 | vintage 文档：`contracts/data_vintages.json` + `contracts/artifact_vintage_bindings.json`；状态 `AVAILABLE / LOST_IRREPRODUCIBLE / FROZEN_VINTAGE_LOST / VINTAGE_FROZEN / VINTAGE_MISMATCH`；**`new_theme_radar` 可在 V2 升版重算（如 v0_12）**。重建方案：`registry/vintages.json`、`FROZEN_UNREPRODUCIBLE / VINTAGE_LOST / SNAPSHOT_STALE`；**五类（含 `new_theme_radar`）一律绑 V1 冻结** | **同一事实两套结论，必须先合并（B5/G5）** |

---

## 二、逐条问题清单

> 严重度定义：**阻断** = 不修就不能动工；**严重** = 会导致返工或验收失败；**中等** = 需要在 v0.2 补齐；**轻微** = 文字/口径修订。

### I. 冗余：是否又造了一层要人维护的东西？账本会不会变成第二个"五处手改"？

#### R1 · 严重 · 「升版 0 处手改登记表」把手工登记从 5 张表搬进了 1 条更重的发布命令

**论证**  
§9.3 的验收标准是「新增一个产物版本的手工登记文件数 = 0」。但 §5.6 的 `publish.py` 要调用者手填：

```
--inputs <artifact@label | vintage_id> ...
--reproducibility FULL|STRUCTURE_ONLY|IRREPRODUCIBLE_FROZEN
--verification ... --confidence-file <...> --claims <...>
```

也就是说：`inputs`（谁是我的上游）、`reproducibility`、`verification`、`confidence`（n、可比较样本、分母定义、排除项、不确定性、限制）、`claims[]`（每条结论的 id、层、证据引用）全部仍是**人工声明的语义事实**，只是从"改 5 个 JSON/MD 文件"变成"在 1 条 CLI 里塞 6 组参数"。§5.7 又说「旧 artifact 的 metadata 从既有字段提取」——实测 37 个被消费产物里，绝大多数没有统一的 `n / comparable_n / denominator / uncertainty / vintage` 顶层字段（见 §一），`new_theme_radar_v0_9_evidence.json` 甚至不是固定键对象。谁来写这 37 份提取器？提取不出来的（多数产物没有"可比较年份"概念）是标 `NOT_APPLICABLE` 还是人工编造？方案没有回答。

**另外**：新增一个 `artifact_id` 家族还要手写 `contracts/schemas/<id>.schema.json`（§5.2 布局、§5.6 publish 校验）。把"登记税"换成了"契约税 + 提取器税"，没有消失。

**建议修法**
1. 把发布参数拆成两类，**机器可推导的不得由人填**：`sha256 / bytes / path / LF / builder.script / builder.sha256 / published_at` 由 `publish` 算；只有 `inputs 声明 / reproducibility / verification / confidence / claims` 是语义输入，且必须落在一个**独立、可审、带 owner** 的文件（如 `research/annotations/<artifact_id>/<sha>.json`），而不是混在 CLI 一长串参数里。
2. `confidence / claims` 优先做**提取器**（per-artifact 小型纯函数：payload → confidence 草稿），提取不出的字段写 `UNKNOWN/NOT_APPLICABLE` 并附原因；人工只能补「口径解释」，不能覆盖机器提取的数字。G0 校验 `confidence.n` 与 payload 内对应字段一致（能提取时）。
3. 先用 **3–5 个代表性产物**（`timeline_export`、`kline_confirmation`、`structural_analogy_explanations`、`pattern_discovery_summary`、`early_observation`）做提取样板，测出覆盖率再承诺「100% 现行产物有 confidence」；不要一开始就说全量。

#### R2 · 阻断 · 账本 / 生成视图 / payload 内置治理字段 / 登记表并存 → 仍然是多份真相

**论证**  
方案说「产物 JSON 只存 payload，治理元数据全在账本」，但**已发布产物里本来就带着治理字段**：`artifact_version`（几乎每个）、`supersedes` / `supersedes_note`（如 `flu_historical_events_v0_4`）、`status`（`market_snapshots/index.json` 里的 `DRAFT / CANONICAL / ARCHIVED`）、以及 `candidate_digest` 的 `counts` 等。方案没有定义：

- 当账本别名 `current` 与 payload 内 `status` / `supersedes` 不一致时**谁赢**？
- 实测已经出现矛盾的现实：`POINTERS.json` 指向的 `MS-2026-10-23-01` 在 `index.json` 自身是 `DRAFT`，而同文件里 `CANONICAL` 是 `MS-2026-10-13-01`。新模型里 `current` 是账本别名，但快照 payload 里还有一套 `DRAFT/CANONICAL/ARCHIVED` 枚举——**两套别名系统并行**，方案完全没提。
- 同日 vintage 文档与重建方案给出两套 vintage 词汇/路径/结论（见 §一末行），无论最后采纳哪套，另一份必须标 `superseded` 或合并，否则实施者会实现出两套。

**建议修法**
1. 明确写一条**优先级规则**：`ledger 别名 > payload 内置治理字段`；payload 内历史字段一律降级为 `LEGACY_EMBEDDED`，新产物**禁止**再写 `status/supersedes/artifact_version`（版本号可由 `label` 表达），G0 检查新增产物出现这些字段即 FAIL。
2. 账本 seed 时对 `artifact_version` 与 `label`、`supersedes` 与别名历史做一次**对账报告**；不一致的逐条列出并裁决（尤其 snapshot 的 DRAFT/CANONICAL 必须映射成 `(artifact_id, alias)`，并解释为什么现行指针合法地指向一个 DRAFT）。
3. **先合并两份设计文档**：vintage 实体放哪（`contracts/` 还是 `registry/`）、状态枚举用哪套、`new_theme_radar` 是冻结 V1 还是可在 V2 升版——三者必须只有一个答案。建议以 vintage 文档 Path A 为准（更小、可先落地），重建方案只保留身份/发布/消费边界部分，vintage 章节改为引用而不是重新定义。

#### R3 · 中等 · 生成视图全部进 Git：10+ 个生成文件的提交放大与"生成物陈旧"

**论证**  
§5.2 布局把 `registry/{current,catalog,graph.json,graph.mmd,consumption,archive,vintages,provenance}.json`、`src/data/artifacts.generated.ts`、`docs/STATUS.generated.md`、`docs/INDEX.md` 全部作为仓库内容。每次发布 = payload + ledger + 这些生成文件全量重写；其中 `catalog.json`（222+ 版本 + 历史元数据）与 `provenance.json`（含 gate 结果）会随每次发布整体变化。方案只说「生成器幂等（连续两次输出逐字节一致）」，但没有定义**跨平台确定性契约**：JSON 键排序、`ensure_ascii`、缩进/分隔符、路径分隔符（Windows `\` vs `/`）、时间戳/时长（`gates.json` 的 `duration_ms` 若进 provenance 每次必变）。仓库已经多次被 CRLF / 字节锁 / 本地环境差异咬过（见 `.gitattributes` 注释与 commit `0f32587`）。

**建议修法**
1. 生成器规范写死：UTF-8 无 BOM、LF、`json.dumps(..., ensure_ascii=False, sort_keys=True, separators=(",", ":"))` 或统一 indent=2、所有路径 POSIX 化、**禁止时间戳/机器路径/耗时**进入任何被提交的生成物（`provenance.json` 只能来自 ledger 的 `recorded_at` 与 gate 的稳定 id/status 摘要，不放 `duration_ms`）。
2. 生成物分级：
   - **构建期必需、可不提交**：`artifacts.generated.ts` 与产品用到的 `current.json` 片段——CI 从 ledger 生成后直接 `tsc -b` / `vite build`，`--check` 用「干净 checkout 重新生成 → diff」验证提交版与账本一致（不强制提交大视图）；
   - **供人读、可提交**：`docs/STATUS.generated.md`、`graph.mmd`、`docs/INDEX.md`；
   - **不提交**：`catalog.json` 等查询型大视图改为按需生成到 `.tmp/` 或 CI artifact。
3. G5 只校验"受控生成块 = 生成器输出"（用 `<!-- BEGIN GENERATED -->` / `<!-- END GENERATED -->` 包裹），**不解析自由文本来猜版本号**。

#### R4 · 中等 · 新增 schema 的维护面被当作零成本

**论证**  
78 族里只有一部分有正式契约；方案说「`<artifact_id>.schema.json` 从既有契约迁移」，但没有迁移清单、没有 dry-run 兼容性结论。实测产物大量使用动态字典键（`new_theme_radar_v0_9_evidence` 顶层是 `EVT-*`；`historical_event_maps_index` 的 `maps`；`narrative_annotations`），`additionalProperties:false` 不能直接套；`validate_*` 脚本的断言（条件字段、枚举、跨字段口径）也不是 JSON Schema 能全表达的（G3 仍需要代码）。把 25 项门禁压成 G0 schema 的说法会低估工作量。

**建议修法**
- 只对「被 Product 消费的 37 个现行版本」建 schema，且 dry-run：对现有文件跑一遍，产出违规清单，**先修 schema 而不是先让门禁红**；动态字典用 `patternProperties` / `$defs` 开放；schema 只管结构/必需字段/闭合枚举，跨字段口径仍留在 G3 代码断言。
- 其余 80+ 族不要求 schema，用通用 `envelope.schema.json`（只约束账本里登记的 sha/size/LF）。

#### R5 · 轻微 · 宪法改写与 G5 的关系没写清

AGENTS.md §4/§4.1/§5.1 改成"只写语义不变量 + 指向 `registry/current.json`"。但 AGENTS.md 本身是手工文档；如果文中还出现"37 项""8 个 key"等数字，G5 要么解析 markdown（脆弱），要么形同虚设。**修法**：AGENTS.md 只保留不变量与一句「现行清单/版本见生成视图」；需要放表的地方包进生成块，G5 只比对生成块。

---

### II. 逻辑：sha 身份 + 别名、生成 TS、JSONL 账本是否真成立？

#### L1 · 阻断 · sha 内容寻址 + 静态 import 的「回滚秒级」不成立；hash 路径与固定路径两套语义并存

**论证**  
方案的卖点是「回滚 = 追加一个 `ALIAS_SET` 事件，秒级且可审计」（§5.6）。但在「Product 静态 import」约束下：

- Product 的 import 路径是**构建期**由 `artifacts.generated.ts` 固化的静态模块图。把 `current` 别名指回旧版，必须重新生成 `artifacts.generated.ts`（import 指向旧 sha 路径）→ `tsc -b` → `vite build` → GitHub Pages 部署。这是**分钟级的重新构建 + 部署**，不是"秒级"；如果 `artifacts.generated.ts` 提交在 Git 里，还多一次 `git commit + push`。方案没有把这个真实链路写出来，却把它当作核心卖点，会误导验收。
- 路径语义自相矛盾：`version_id = sha256:<64位>`，存储路径却是 `<sha256_16>.json`（16 位十六进制 = 64 bit 前缀）。身份是完整 sha，寻址是截断 hash，两套标识没有规则说"路径只是缓存键，校验必须用完整 sha"。
- 双路径并存：§5.2 规则 2 说「迁移期保留 `research/current/`、`reports/`、`exports/` 原路径，账本记录 path；新版本进入 `research/artifacts/`」；同时 §5.2 规则 2 又说「对外契约要求的固定路径（如 `exports/timeline_export_v1.json`）可作为生成物化副本存在，内容从内容仓库复制、sha 必须与账本一致」。结果：同一份现行产物同时存在于 `exports/`（固定路径，产品/外部契约依赖）与 `research/artifacts/<id>/<sha16>.json`（内容仓库），并且**两处都可能被写**。生成访问层到底 import 哪个？方案没有二选一。
- 内容寻址"天然不删旧版"意味着：现行版在 `research/artifacts/` 有一份，旧版在 `archive/` 有一份，而迁移期 `research/current/` 与 `reports/` 还有全部 132 MB 历史版本。**每次升级都新建一个文件、从不回收**，工作树只增不减（见 G2）。

**建议修法**
1. 明确回滚 SLO：**回滚 = 追加别名事件 + 重新生成访问层 + 重新构建部署（分钟级，可审计）**；不要写"秒级"。如果要求运行时切换，就必须放弃静态 import 改为运行时 fetch 一个 `current.json` 再动态加载——但运行时不联网/纯静态下 fetch 同源静态 JSON 可选，代价是首屏多一次请求与包体积策略变化；**建议保留构建期解析**，只改宣传与验收口径。
2. 二选一路径策略，推荐：
   - `exports/timeline_export_v1.json` 这类**对外契约固定路径**是唯一 canonical 位置；`publish` 写入它并让账本记录其 sha；不再在 `research/artifacts/` 复制一份同内容；
   - 其他产权物放 `research/artifacts/<artifact_id>/<完整sha256>.json`（或 `blobs/<sha256>` 扁平内容仓库 + 账本按 `(artifact_id, sha)` 索引，避免跨家族同字节重复存储）；生成访问层一律 import 内容仓库的**稳定 key**（或完整 sha 路径），**不要再 import 旧目录**；
   - `research/current/` 与 `reports/` 进入只读归档/移出工作树（需要用户裁决，见 G2），不再作为 import 源。
3. `artifacts.generated.ts` 一致性：CI 里加一步 `--check`（重新生成到临时目录 → 与提交版逐字节 diff）；本地作为可选 pre-commit；G4 同时检查覆盖生成文件一致。

#### L2 · 阻断 · 「发布时记录 builder 实际读取的 inputs」无法实现；`CHAIN` 删早了会丢派生链

**论证**  
§5.4 宣称「`ARTIFACT_PUBLISHED.inputs` 记录 builder 实际读取的每个上游 `artifact_id + sha256`…这比 `CHAIN` 手工声明的『声明 vs 实际』更可靠：它记录的是**实际读取**」。但 §5.6 的发布命令是 `publish.py ... --inputs <artifact@label | vintage_id> ...`，**这是调用者手敲的声明**，`publish.py` 自己并不执行 builder，无法知道 builder 读了什么。这与现有 `CHAIN` 手工注册是同一性质的问题，只是从 Python 列表挪到了命令行参数。

可视化事实：现仓库的依赖关系恰恰是靠**产物内嵌指纹**（`source_sha256_16` / `source_artifact` / `source_reports` 等，各产物字段名不同）与 `check_derived_chain_v0_1.py` 的 `decl` 声明来对的（14 个节点，且 `frontier_board_v0_1` 已 `SUPERSEDED` 带 `frozen_reason`）。seed 阶段扫描历史文件时，**没有任何办法知道"实际读取"**——只能从这些内嵌字段或人工声明恢复，而且很多产物根本没有内嵌上游指纹（例如 `historical_market_roles_v0_13`、`participant_evidence_v0_4`、`early_observation_v0_2` 顶层都没有上游 sha 字段）。

**建议修法**
1. 把措辞降级：`inputs` = **发布时声明的依赖，并由 G1 校验被声明上游在发布时点的 sha 与账本一致**。不要宣称"实际读取"。
2. 若要接近"实际读取"，必须给出机制而不是口号：
   - 方案 A（推荐、零侵入测试）：给 builder 统一 wrapper——`python -m research.governance.traced_run build_xxx.py --write`，用 `sys.addaudithook` 捕获 `open()` 读到的 `research/`、`exports/`、`research/database/*.db` 路径，读取后按 sha 记录进 `publish` 的 `inputs`；与 `--inputs` 声明做并集并要求声明 ⊆ 实际读取（多读未声明 → WARN/FAIL）；
   - 方案 B：要求所有 builder 改为通过 `governance.inputs.open_artifact(...)` 读取上游，读即登记。
3. `CHAIN` 的删除必须**晚于**账本 inputs 对 14 个现有链路节点达到 100% 覆盖，且逐条迁移 `decl` 语义（`INTERNAL` / `EXTERNAL_FILE` / `optional_missing` / `superseded` 冻结）。在 seed 阶段把可恢复的内嵌指纹先导入账本，把无法恢复的显式标 `inputs: UNKNOWN`（G1 对 `UNKNOWN` 只 WARN），**不要删 `check_derived_chain_v0_1.py` 直到覆盖达标**。

#### L3 · 阻断 · 别名/标签/双版本消费语义未收敛，且被现状直接反驳

**论证**（三处自相矛盾）

1. **`label` 作用域**：§5.2 表说 `label`「账本内唯一」；但 §5.6 的 `--inputs <artifact@label>` 语法隐含 label 只在 artifact 内唯一。实际 label 跨家族大量重复（每个家族都有 `v0_1`、`v0_2`…）。必须写成「`(artifact_id, label)` 唯一；label 跨 artifact 可重复」，否则事件校验会写成全局唯一而把所有 v0_1 判冲突。
2. **别名作用域**：§5.2/§5.6 的事件形如 `ALIAS_SET alias=current, artifact_id=..., label=...`（按 artifact 命名空间），但没有明说别名键是 `(artifact_id, alias)`。`candidate` 是否允许同族多个候选（如多个 `v0_16-rc1`）？没有定义；`legacy` 与 `current` 能否同族并存？`ALIAS_SET` 的 `previous` 在并发/回滚时如何校验？
3. **双版本消费是现实，不是可消除的历史**：§5.7 第 3 条写「目标架构中生成访问层不可能同时 import 两版」。但 `src/data/artifacts.ts` 第 42–44 行**现在**同时导出 `flu_historical_events_v0_4` 与 `flu_historical_events_v0_7`（同族），且 `contracts/consumption_legacy_allowlist.json` 已登记这是历史事实。更普遍地：`new_theme_radar` 产品消费的是 `v0_9_view`/`v0_9_evidence`，而目录里最新是 `v0_11`——**"现行版"本身就是按消费者而异的**。如果 `current` 是唯一别名，产品到底 import v0_9 还是 v0_11？生成访问层若只导出 `current`，要么破坏现有产品（改读 v0_11 是研究决策，不能由架构擅自决定），要么给每个消费点开后门（又回到手工登记）。
   - 生成访问层「不可能双版本」只是**它自己只生成一行 import**，并不能阻止测试/组件通过 `artifacts.ts` 同时导出 `legacy` 别名；把它写成"结构上不可能"是错的。

**建议修法**
1. 别名键定义为 `(artifact_id, alias)`；`label` 唯一性为 `(artifact_id, label)`；事件 schema 里把这三个字段标 required，并在 G1 中校验。
2. 允许同族并存 `current` 与 `legacy`（以及 `candidate` 可多个，用 `label` 区分，`ALIAS_SET candidate` 不要求 previous 唯一但需 `sequence`）。generated access layer 为每个 `(artifact_id, alias)` 生成导出 key（`fluHistoricalEvents@legacy` 与 `fluHistoricalEvents@current`），把"双版本消费"变为**显式的 `legacy` 别名 + 到期日**，G4 检查 `legacy` 必须有 `owner/reason/expires_on`（沿用 `CONSUMPTION_EXCEPTION` 语义）。
3. 现在就 baseline：列出 37 个消费 key 各自对应的 `(artifact_id, label)` 与 alias（`flu` 两个：v0_4→legacy、v0_7→current 或反之需要研究侧裁决；`new_theme_radar` v0_9 vs v0_11 同样需要裁决）。**不要把架构迁移和研究侧"哪个版本现行"的裁决混在一起**。

#### L4 · 阻断 · JSONL 账本的工程细节：追加原子性、换行、行膨胀、误发布撤销、无 checkpoint

**论证**

- **"先写临时文件再原子追加"实现不了追加**。`os.replace(tmp, ledger.jsonl)` 是**整文件替换**不是追加；并发写者会互相覆盖（读完到 rename 之间别人的行丢失）。要真正追加，必须单写者或文件锁。Windows 上 `flock` 不可用，`msvcrt.locking` 区域锁语义粗糙；仓库已明确 `-text` + `core.autocrlf=true`，文本模式 `open(..., 'a')` 默认会写 `\r\n`（现有 `gate.py` 已特意用 `newline="\n"`）——新工具若漏写 `newline="\n"` 会在 Windows 上制造 CRLF 行，CI（Linux）读出来多一个 `\r` 进 hash 链，全链校验失败。方案只写了"强制 LF"是给产物 JSON 的，**没有给 ledger 本身写规则**。
- **误发布无法撤销**：`ARTIFACT_PUBLISHED` 一旦写入（比如写错 label 或错文件），内容文件 sha 不可变、ledger 哈希链不可改行（改一行会让后续所有 `prev` 失配），只能追加补偿事件。但事件集合（附录 A.1）里**没有 `RETRACT` / `UNPUBLISH`**；`ALIAS_SET` 只能改别名不能撤销一条错误的 publish 记录。以后 `catalog.json` 会把这条错误当成合法历史；`--inputs` 若引用了错误 sha 也无从纠正。
- **每行可能膨胀到 MB 级**：事件示例含 `"claims": [{"id": "kline:C-2024-...", ...}]`；`kline_confirmation_v0_5` 有 68 个 campaign，`pattern_discovery` 是 2326 条记录，`new_theme_radar_v0_9` 有数百个事件，`early_observation_v0_2` 有 68 个 campaign × 6 个检查点。如果 claims 按"每结论一条"进 publish 事件，**一行可达数百 KB 到数 MB**。`build_registry` 每次发布要读取并重放**全部**历史行做哈希链校验，单文件线性增长，没有 checkpoint/snapshot 设计；git diff 虽只多一行，但这一行本身无法审阅（人读不了 1MB 单行 JSON）。
- **hash 链的防篡改价值有限**：单机单人 Git 仓库里，有写权限的人可以重算全链；真正提供不可变历史的是 Git object（commit 链 + 签名/远端）。哈希链增加实现复杂度却没有带来仓库本就缺少的保证；如果要保留，应明确其真实收益只是"检测手工编辑/乱序"并能给出可读错误，而不是安全边界。

**建议修法**
1. **换实现模型，最简且稳健**：不要单个 `ledger.jsonl` 追加，改为**每事件一个文件** `research/ledger/events/<seq:06d>-<type>.json`（或 `ledger/events/<artifact_id>/<sha256>.json` + `aliases/<artifact_id>.json` 最终态）。好处：Git 天然按文件记录、无追加/并发/换行问题、diff 逐事件可审、顺序由文件名/字段保证；`ledger.jsonl` 只作为 `build_registry` 生成的**只读拼接视图**（generated，不同步手改）。如果坚持单文件 JSONL：必须 `open(..., 'a', encoding='utf-8', newline='\n')` 用单次 `write` + `flush` + `fsync`，并显式限定单写者（文档写死"同一时间只允许一个 publish 进程"），Windows 用锁文件；**删掉"临时文件 + 原子追加"这句错误描述**。
2. 增加 `ARTIFACT_RETRACTED` 事件（`target_seq`、`reason`、`decided_by`）；要求 publish 前至少做 schema 校验 + 干跑，减少误发布；`catalog.json` 对撤回版本标 `RETRACTED`，不参与 `current`/`candidate` 解析。
3. **`claims` 不进账本事件**：账本只存 `claims_ref`（如 `claims_sha256` + 路径，指向产物旁的派生视图或单独 `research/claims/<artifact_id>/<sha>.json`）。单行事件限制大小（例如 ≤ 8 KB，G1 校验）。`confidence` 摘要保留在账本（小），逐行/逐窗口的 confidence 放派生视图。
4. 增加 **checkpoint 投影**：`registry/state.json` 记录至 `seq=N` 的当前别名/版本摘要 + `ledger_head_sha`；G1 校验 `state == replay(ledger)`；日常构建只从 `state.json` + 增量事件（`seq > N`）计算，重放全链作为定期审计（或 `--full` 选项）。这同时解决 O(n) 性能与"单文件越来越大"。

#### L5 · 严重 · 相对现有 Git 能力，"账本 + 内容寻址 + 别名"是否值得自研？（详见 O2）

此处只补一个工程点：`research/docs` 下已有大量历史产物，`git` 已存全部 blob（`.git` 78.6 MB 含全部历史）；再建一个 `research/artifacts/<id>/<sha>` 内容目录等于**同一批字节在 Git 里再存一份**（除非旧路径被移出 Git，见 G2），并且每次升级在工作树新增一份完整文件。若采纳"每事件一文件 + 内容仓库"设计，应把内容仓库定位为**工作树的现行物化目录**（gitignore 或只保留现行），而不是"所有历史版本的副本"；历史版本靠 Git 历史/tag 恢复，账本记录 sha 用于校验。

#### L6 · 中等 · `.gitattributes` 的 `eol=lf` 提案与现有 `-text` 保护冲突

**论证**  
现状 `.gitattributes` 明确写：`research/**`、`exports/**`、`contracts/**` 是 `-text`（**不做任何 EOL 转换**），原因注释写得很清楚：`core.autocrlf=true` 会在重新 checkout 时把 LF 改写成 CRLF，破坏逐字节校验与 sha 锁。方案 §5.2 规则 3 说「仓库加 `.gitattributes` 对研究/契约/文档文本强制 `eol=lf`」：
- 对 `research/**`、`contracts/**`、`exports/**` 现有规则是 `-text`，改成 `eol=lf` 会改变 checkout 行为（虽然多数已跟踪文件存的是 LF，但任何历史上以 CRLF 入库的文件会在 checkout 时被改写，直接破 sha）；
- 对 `docs/`，实测 137/153 份在当前 Windows 工作树是 CRLF（无 `-text` 规则）；强制 `eol=lf` 会让所有 137 份文档在 checkout 后变成"已修改"，或者产生一次性大 diff，违反 §八.3「不批量转换 EOL」。

**建议修法**
- **不要动现有 `-text` 路径的规则**。只对新目录（`research/ledger/**`、`research/registry/**`、`research/artifacts/**`、`contracts/schemas/**`）声明 `text eol=lf`（新文件从第一天就是 LF）；已有 `-text` 保持原样（它已经担保研究产物字节不被转换）。
- `publish.py` 保留"拒绝 CRLF"（新产物）即可；`ledger` / 生成器输出在写入前断言 LF、结尾单个换行。

---

### III. 过度设计：JSONL + 内容寻址 vs SQLite / git tag；G0–G5 是否真的更少？

#### O1 · 严重 · G0–G5 不是"更少"，而是把 25 个步骤重组成 6 类 + 新增机制检查；方案没有给出等价性对账

**论证**  
现状 25 项 = 21 个 `gate.py --id`（多数实际跑 `--check` + 一个 `test_*.py`） + 4 个直调 `--check`。§7.1 的处置表里，"合并"= 语义并入新模块，检查**并没有消失**；同时新增了：每个 artifact 的 JSON Schema 校验、账本哈希链/别名解析/inputs 存在/无环/无未登记产物、生成视图与账本一致、vintage 绑定解析、两端生成物 diff、`artifacts.generated.ts` 一致性、ESLint、文档生成块一致……**删除的是"检查的壳"，保留并增加了"检查的语义"**。所以"一个运行器 + 六类"是**组织方式简化**，不是**检查量减少**；方案却把它当作"门禁变少"的收益来陈述（§〇、§9.3）。

另外 §7.1 表有 26 个编号行 + 2 个"附"，与 §1.2 的"25 项"不一致（把 `test_discover_seasonal_patterns_v0_5.py` 从 gate 步骤里拆成独立一行 #13）。这说明"25 项逐条处置"本身计数口径就需要统一。

**建议修法**
1. 在阶段 1 之前做一张**等价性映射表**：旧 `gate id` → 新 `check id` → 保留哪些断言/测试文件/夹具 → 谁迁移。**每删除一个旧 gate，必须在同一提交里让对应新 check id 进入注册表并通过等价夹具**（CSV/JSON 映射文件，由 CI 检查"旧清单里每一行都有 target，且 target 存在"）。
2. G 类先只落地 3 类可判定的：**A 现有语义检查（原 `--check`/`test_*.py` 原样跑）**、**B 消费边界 + 生成物一致（AST + 生成 diff）**、**C 文档/索引**。账本/血缘/vintage 的检查在 `publish.py` 与既有 `--check` 脚本内实现，等账本稳定后再抽成 G1/G2；不要第一次就把六类目录建齐。
3. 给出"净变化"数字：`新增 check 数 - 删除 gate 数`，并将"语义覆盖率不低于今天"落成**用例清单**（每条含旧脚本名与测试文件名），而不是一句口号。

#### O2 · 中等 · JSONL 账本 + 内容寻址目录 vs SQLite / git tag 的取舍没有认真比较

**论证**  
这是单机、单人（或小团队）、已有 Git 的研究仓库。Git 已经提供：
- 内容寻址（blob sha256 前身 SHA-1/SHA-256，`git hash-object`）；
- 不可变历史、回滚（`git revert` / `git checkout <commit> -- <path>`）、签出旧版本；
- 标签（`git tag <artifact_id>@<label>`）；
- 行/文件级 diff 与审计。

方案自研了 jsonl + 哈希链 + 内容目录 + 别名规则 + 生成图/索引，**重造了大半 Git 能力**，还要自己处理原子追加/换行/并发（L4）/确定性（R3）。对比替代方案：

| 方案 | 优点 | 缺点 | 何时更合适 |
|---|---|---|---|
| **本提案：JSONL + 内容目录** | 纯文本可审；不依赖工具；查询/视图可生成 | 自研并发/原子/换行/确定性；单文件线性增长；与 Git 重复存储 | 有多个写者、需要跨机器同步账本、或运行时需要读 ledger 时 |
| **精简版：`current.json` + 每事件一文件（`ledger/events/`）** | 无追加/并发/换行问题；Git diff 干净；可读性好；恢复简单 | 事件多了需要目录扫描（可生成 `ledger.jsonl` 视图） | **单机仓库首选**（保留可审阅性，弃掉追加难题） |
| **SQLite 账本（stdlib `sqlite3`）** | 事务/原子/并发/查询天然解决；schema 约束强；Windows 换行无关 | 二进制不易 diff/审阅；并发提交冲突；不"纯文本" | 需要复杂查询/多写者、且接受二进制产物 |
| **Git tag + 一份 `current.json`** | 零新机制；tag 天然不可变、可回滚；sha 用 Git blob | 语义校验仍要自定义脚本；tag 语义需要在文档规定；跨仓库没远端也 OK | 优先最少机制时（但"别名状态"要另写一个 JSON） |

**建议**：把账本降级为**每事件一文件 + 生成 `ledger.jsonl` 只读视图**；用 Git tag 作为发布点的额外可追溯锚点（可选）；哈希链去掉或只保留"每事件文件内的 `prev_event_sha`" 做顺序校验，不做全文件重放硬性依赖。

#### O3 · 中等 · 迁移路线过度铺开（P0–P5 六阶段 + 7 个生成视图 + 8 种事件 + 6 类门禁）

对 1–2 人研究员维护的仓库，这套体系的元成本会挤占研究时间。方案里最值钱的三件事是：(1) 升级只写 1 条记录 + 重建；(2) 消费边界由代码结构强制（不再手写四件套）；(3) vintage 显式化。最小可行集合只需三个小工具：`publish`（校验+落盘+写一条记录）、`build_registry`（生成 `current.json` + `artifacts.generated.ts`）、`check`（沿用现有 `--check` + 新加 2 条）。`graph.json` / OpenLineage facet / `DECISION` 事件 / `CONSUMPTION_EXCEPTION` 事件都可以延后或留在 docs。

**建议**：v0.2 砍到 3 阶段：**Stage A 止血（vintage sidecar + 门禁状态）** / **Stage B 发布与消费最小闭环（publish + current + artifacts.ts 生成 + 1 个可信度页面）** / **Stage C 清理与抽象（门禁合并、docs 分层、删旧表）**。每阶段单独可回退。

#### O4 · 轻微 · 事件模型表面积过大

附录 A.1 8 种事件 + facet 词汇（`confidence / pit / reproducibility`）借 OpenLineage 形状只是命名装饰；在 v0.1 用 5 种（`PUBLISHED / ALIAS / FROZEN / VINTAGE / LEGACY_IMPORTED`）+1 种 `RETRACTED`（L4）足够。少一种事件 = 少一个 schema、少一个生成器分支、少一组测试。

---

### IV. 遗漏

#### G1 · 阻断 · 数据 vintage / 可复现等级怎么与「用户看到可信度」真正连起来？——缺少**行级口径**契约

**论证**  
用户目标第二段是"看到可信度"，方案 §5.7 的落法是给每个 artifact 一个 `display` 块（`trust_label / vintage_label / sample_label / layer_label / uncertainty_label`）。问题：

1. **实例级 → 展示级的粒度断裂**：`pattern_discovery`、`candidate_digest`、`structural_analogy_explanations`、`kline_confirmation` 都是「一个文件里很多条结论」。方案 A.2 的 `confidence` 只有全局 `n / comparable_n / denominator / uncertainty`，没有定义"每个主题/每个月份窗口/每个 Campaign 的 n 与分母"如何进入展示；而月份轴机会地图第一视觉要摊开的是**每个窗口覆盖哪几年、有几年样本（n）**（AGENTS §5）。全局 `n=2326` 贴到每一行窗口上不是可信度，是误导；反之，若按窗口拆，一个产物可能有成百上千个窗口的 confidence，方案里没有这个数据结构，也没有"行级缺失时显示 UNKNOWN"的规则。
2. **AGENTS §3.1 的明确警告被绕开**：§3.1 说 `ThemeAnnualRow.comparableYears` 这类"含窗口的年份数"**不是分母**；方案 A.2 只有一个 `comparable_n` 顶层字段，无法表达"逐窗口分母 + 排除项 + 不可比原因"。如果产品在第一屏展示一个顶层 `n / Wilson`，很容易与 §3.1 冲突。
3. **vintage 与可信度的连接是标签不是机制**：§5.9 只说五类产物标 `LOST_IRREPRODUCIBLE`，§5.7 示例里 `trust_label = "旧口径冻结 · 概念成分已丢失"` 是**手写字符串**。谁生成这句？哪个字段驱动它？如果另一个产物绑 V1 但没标（漏登记），UI 会显示什么？方案没有默认值与降级路径。
4. **vintage 文档与重建方案冲突未合**（见 §一末行）：`new_theme_radar` 到底冻结还是 V2 升版未决；两套状态枚举映射关系未定义（`FROZEN_VINTAGE_LOST` ↔ `FROZEN_UNREPRODUCIBLE`？`VINTAGE_FROZEN` ↔ `STALE_INPUT`？）。

**建议修法**（先定义 UI 契约，再定存储）
1. 写一份**展示契约**（可放 `docs/DECISIONS/` 或本节附录）：每个可展示结论必须能回答的字段：
   - `artifact_id + label + sha`（可点开推导链）
   - `layer`（三层口径枚举，缺省 `NOT_APPLICABLE`）
   - `n`、`comparable_n`、`denominator_definition`、`exclusions[]`、`uncertainty`（**行级**：按 `theme_id × window` 或 `campaign_id`）
   - `vintage_id`、`vintage_state`（`AVAILABLE / LOST_IRREPRODUCIBLE / UNKNOWN`）
   - `reproducibility`、`verification`（`PROVISIONAL ≠ VERIFIED`）
   - 缺失时统一渲染 `UNKNOWN / INSUFFICIENT` + 原因，**不得**回退到全局数字。
2. 产物侧：账本 `confidence` 只存**产物级**摘要 + `row_confidence_ref`（指向按行/按窗口的派生 JSON，由现有 payload 的提取器生成，附 `extractor_sha256`）；`row_confidence_ref` 缺失 → G0 FAIL（新产物）或 `UNKNOWN`（历史 seed）。
3. 产品侧：可信度条以**当前被点击的行/窗口**为粒度渲染；没有行级数据就显示"该结论未提供逐项口径"，而不是展示产物级 n。**在行级契约落地前，不要先上线一个"全局可信度条"**，否则会把旧产物的薄样本包装成看起来被验证过的数字，违反 §3.1。
4. vintage 状态映射：写一张 5 类产物 × 页面读口 × 当前绑定状态 × UI 文案 的表，并把两份设计文档的状态枚举合并成一张映射表；`UNKNOWN` 是默认（未登记），不是 `AVAILABLE`。

#### G2 · 阻断（需用户裁决）· 「已发布字节不可改」与「工作空间不留不需要的部分」冲突没有操作规则

**论证**  
方案 §八.3 说旧产物逐字节保留（路径也不动到迁移后），§5.2 又说旧版迁 `archive/<id>/<sha16>.json`，§5.2 规则 2 又说迁移期保留原路径。三个说法叠加后可能的终局是：

- `research/current/`（63 MiB）+ `research/research/reports/`（69 MiB）原样保留（超过 130 MiB 历史 JSON，含 SA 71 个文件约 49 MB、pattern_discovery 15 版约 51 MB）；
- 新版本进入 `research/artifacts/<id>/<sha>`，**只增不减**；
- 旧版"迁入 archive"若只是 `git mv`（同一 blob，不增加 .git 体积），但路径变更会让引用旧路径的脚本/测试/文档断；
- 同时 `exports/timeline_export_v1.json` 又要"生成物化副本"（+0.4MB 每次）。

也就是说："不删字节" × "工作空间不膨胀" × "旧路径永不改"三者不可同时满足。方案没有给出规则，只说"不删字节"和"迁移期保留"。

**建议修法**（明示为决策题，请用户选）
- 区分三个概念并写入规范：
  1. **不可变存档** = Git 历史（已包含所有旧版本字节；`git show <commit>:<path>` / 按账本 sha 可恢复）。**"不删字节"的正确载体是 Git 历史，不是工作树**；
  2. **工作树物化** = 只保留：现行版本（被产品消费 / 被 G 校验引用）、以及显式登记的 fixture/测试依赖；
  3. **工作树清理** = 对非现行、无引用的历史版本，从工作树移除（`git rm` 但保留在历史与 `archive/MANIFEST`/账本 sha 清单中，可按 sha 校验恢复），**不违反"不删 Git 历史中的字节"**，但需要同步修订 AGENTS §4.1 的措辞（现写着"历史版本永不移除，只登记 sha256 并归档到 `research/archive/`"）。
- 若用户坚持工作树也逐字节保留所有旧版：那就接受 ~130MB+ 的持续增长，并明确它是仓库成本；不要在方案里同时承诺"收敛工作空间"。
- 无论选哪条，**不要同时保留"旧路径"和"新内容目录"两份现行版**（选一个 canonical 位置；`exports/` 契约固定路径留一份即可）。

#### G3 · 严重 · 迁移期"新旧两套并存"的双真相防护不足

**论证**  
阶段 0–1 要求"影子切轨、旧表继续写" —— 那么在切轨前，旧五套登记表（`POINTERS`、`consumption_*`、`family_baseline`、`CHAIN`）与影子视图会**同时变化**；"差异列表可解释"是移动靶。而且切轨时点：

- 当前工作树里 `research/scripts/refresh_downstream.py` 未提交的 +93 行（C0 对象登记 + `contracts/object_change_registry.json`）是**另一个会话正在改的**旧门禁逻辑。方案 §七说 `object_change_registry.json` 保留、C0 归 G3，但没有说这个未提交改动如何进入迁移（是否保留 C0 在 refresh_downstream，还是迁到 G3 新 check？）。如果不明确，切轨会把别人刚做的对象登记门禁架空或丢失。
- 旧 `POINTERS.json` 在阶段 2 "降级为生成视图（或删除）"——"或"字说明没有决定；但 `C11` 读它、`resolve_sa_artifact.py` 读它、`audit_consumption_refs.py` 不读它。生成视图会不会自己漂移？
- 切轨回退方案"切回旧 workflow + 旧 `artifacts.ts`"成立的前提是旧文件全都还在工作树（与 G2 的清理冲突；如果阶段 2 前已清掉旧文件，回退会断）。

**建议修法**
1. 迁移期设**写者冻结**：进入阶段 0 后，旧登记表（`POINTERS` / `consumption_*` / `family_baseline` / `archive MANIFEST` / `docs/index_baseline`）**只允许读取**，不再手工更新；任何需要发布的新版本暂缓或只走新 `publish`（若还没就绪就先只做只读盘点，不同时发布新版本）。这样影子对账基准是稳定的。
2. 定义每阶段的**唯一权威**与**退出条件**（如：连续 2 次全量对账差异 = 0、故障夹具全部通过、产品测试全绿）。在权威切换的那一个 commit 里完成"旧写入口关闭 + 新写入口开启"的原子切换。
3. 把 `object_change_registry.json` + C0 明确归属：建议保留为领域登记（方案 §7.2 最后一行已经这么写），在阶段 2 把 `refresh_downstream.py` 的 `check_object_registry` 原样包进新 G3 check（先包装调用，不重写语义），**不要**在迁移窗口内重写 C0。本评审不修改该未提交文件。
4. 回退预案写清楚"旧文件未删除前才可原子切回"；若做 G2 的工作树清理，必须在阶段 4 之后且清理不删 Git 历史。

#### G4 · 中等 · JSON Schema 与异构 payload 的兼容方案缺失（见 R4）

补充点：`new_theme_radar_v0_9_evidence.json` 顶层是事件 ID 映射（约 304 KB，数百个 `EVT-*` 键）；`workbench_eval_basis_v0_1.json` 869 KB、`early_observation_v0_2.json` 1.6 MB、`structural_analogy_explanations_v0_15.json` 3.4 MB。对这类文件做严格 schema 时，除了 `patternProperties` 的兼容，还要考虑 **`tsc -b` / vitest 的构建与转换时间**（目前 37 个消费产物共 ~9.47 MB 已被静态 import；如果生成访问层把路径指向 `research/artifacts/<sha>` 而不复用 alias，Vite 的依赖扫描/类型推断是否变慢需要实测）。方案没有“构建时延/包体”验收项。**修法**：在阶段 1 加一项基线与回归（`tsc -b` / `npm run build` / `npm test` 耗时），并在 `artifacts.generated.ts` 里保留现有 lazy import 策略（`loadStructuralAnalogyExplanations` 等），别把 3.4MB JSON 全部塞进主包。

#### G5 · 中等 · 产物 → vintage 的映射表未给，默认状态不明

方案只说了"五类受影响产物"，但没有把 37 个被消费产物逐个判定"是否读 `history_scan.db` / 绑定哪个 vintage / 页面显示什么"。实测有 24 个 `research/current` 产物与 2 个 reports 引用了 `history_scan.db`（vintage 文档 §3.1 已统计），但 `candidate_digest_v0_20`、`pattern_discovery_summary_v0_1`、`workbench_eval_basis_v0_1` 等下游摘要也间接依赖 db，它们绑 V1 还是 V2？方案没有回答。**修法**：阶段 3 前产出这张表（37 行），每行四列：`product key / reads db? / vintage_id 或 no_market_data / UI 显示状态`；未判定的默认 `UNKNOWN` 并在 UI 显示"未登记 vintage"，禁止默认为 `AVAILABLE`。

#### G6 · 中等 · "重建前快照协议"没有机器强制执行，下一次仍可能丢

**论证**  
V1 丢失的直接原因：`history_scan.db` 是 `.gitignore` 里的 1.7 GB 本地库，重建脚本直接覆盖同路径。方案 §5.9.5 只说"重建前先按 vintage_id 生成清单哈希与便携快照；如体积超 Git 限制，则登记为 LOCAL_ONLY + 明确备份责任，门禁不假装可复现"。这是**文档义务**，不是机器约束；没有 pre-flight guard，下一次重建照样可能覆盖。且"LOCAL_ONLY + 明确备份责任"如果备份不存在/不可验证，vintage 仍会 LOST。

**建议修法**
- vintage 注册的最小内容入库（小文件）：序列 kind 计数、每序列起止日期、行数、指纹（对 db 按表/按年分片算 manifest sha），不要求整库入库；
- 重建/抓取脚本入口加 **pre-flight 检查**：若目标 db 路径已存在且其 manifest 不在 `vintages.json`（或 sha 不一致），**默认拒绝覆盖**，除非显式 `--force-after-snapshot`（并先落新 vintage 记录）；
- `vintages.json` 里 `availability` 为 `LOCAL_ONLY` 时必须带 `backup_location` + `verified_at`；无备份 → 状态退化 `AT_RISK` 并在 G2 输出告警；有备份 → 提供恢复脚本的 `--check` 验证清单哈希。

---

### V. 估算：21–30 人日全程、4–6 人日最小切片是否现实？

#### E1 · 严重 · 最小切片 4–6 人日与自身阶段估算矛盾

**论证**
- 方案 §9.2 说最小切片 = P0 种子账本（§9.1 估 **3–4 人日**）+ `build_registry` 生成 `current.json` / `artifacts.generated.ts` + 产品可信度条与推导链入口（§9.1 P2 里产品占 **2–3 人日**，而 P2 合计 4–6）。仅 P0 3–4 + 产品 2–3 = **5–7 人日**，还没算 `build_registry`、也没算 37 个异构产物的 confidence 提取（R1/G1 至少还要 2–4 人日）。「4–6 人日」低于自己阶段表的下界。
- 阶段 0 的验收要求"37 个产品产物全部有 seed；78 族 / 222 文件全部可追溯；差异列表可解释"——在 Windows 无可用 Python（实测本机 `python` 是 9009 存根）、存在 CRLF/字节锁历史陷阱、7 处治理事实来源需要交叉解析的条件下，3–4 人日做完整 seed + 对账报告很紧，若 seed 规则要覆盖各产物的内嵌上游指纹（`source_sha256_16`、`source_artifact`、`source_reports` 等不同字段名），还要额外提取器代码。

**建议修法**
- 把"最小切片"缩到**可一次演示 + 可回退**的规模：只读扫描 **3 个产物**（`kline_confirmation_v0_5`、`structural_analogy_explanations_v0_15`、`timeline_export_v1`）→ 生成一个 `current.json`（3 条）→ 在产品 **1 个页面**（Campaign 详情或月份轴的一个窗口）显示版本、n、口径层、缺失项，**不动任何旧表、不动 CI、不写 ledger**。估 3–5 人日，且验证"行级/展示契约"（G1）后再扩。
- 全量 222 文件的 seed 放阶段 1，并把它的验收从"全可追溯"改成"差异报告列出不可恢复 inputs 清单（标 UNKNOWN）"。

#### E2 · 严重 · 总估 21–30 人日漏掉至少 15–25 人日的隐性工作

把方案各阶段的真实工作拆开对照：

| 隐性工作 | 方案是否计入 | 粗估 |
|---|---|---|
| 37 个被消费产物（或 78 族）的 JSON Schema 编写 + 现有文件 dry-run 兼容修复 | 未计入（当成"从既有契约迁移"） | 37 产物 × 0.25–0.5 人日 ≈ **9–18**；若 78 族更大 |
| 30+ 个 `build_*.py --write` 改为经 `publish.py` 输出 + 声明 inputs + 回归 `--check` | 未计入（只说"发布一次命令"） | **6–10** |
| 21 个测试文件直连产物迁移为走新访问层（或确认豁免） | 未计入 | **2–3** |
| ESLint + `no-restricted-imports` 配置（仓库当前没有 ESLint） | 未计入 | **0.5–1** |
| 25 个旧 gate 的等价性夹具（CRLF/缺环境/哈希漂移/双版本/冻结 vintage/缺 schema）+ 新旧结论映射表 | 只在 P1 一句话提"故障夹具"，无天数 | **3–5** |
| 37 个产物 confidence/claims 的语义提取与口径评审（不是纯代码；含 §3.1 分母/Wilson/层判定） | 未计入 | **3–6**（且需要研究侧确认） |
| `docs/PROJECT_STATE.md` 3,777 行拆分 + 144→145 文档分层 + 生成块迁移 | P5 2–3 人日只写"拆分/收口" | **3–5** |
| 旧版本归档/移出工作树（按 G2 裁决）+ 引用修复 | 阶段 4 "归档旧版" 3–4 人日，未含引用断链修复 | **2–4** |
| 合计隐性增量 | | **约 26–52 人日**（取决于 schema/提取器范围） |

把上述与原有 21–30 相加，**现实区间更接近 45–80 人日**（即使砍到"只服务 37 个被消费产物 + 5 类 vintage"也在 35–50）。而且这是跨 5–6 个阶段串行推进，会长时间占用研究迭代带宽。

**建议修法**
1. 重排为 3 阶段（O3），每阶段给"可砍范围"与硬退出条件；**先砍 schema 全量、先砍 graph/OpenLineage、先砍 docs 分层**。
2. 把"发布工具最小版"限定为：`publish.py`（校验 LF + schema 可选 + 写事件文件）+ `build_registry`（只生成 `current.json` + `artifacts.generated.ts` 两个文件）；不先做 7 个视图。
3. 估算改用"范围 × 人日"区间并列明假设（是否包含 schema、是否包含 builder 改造、是否包含测试迁移），不要把选做项藏在"迁移"里。

#### E3 · 中等 · 「0 处手改登记表」是营销式验收，掩盖了语义声明与生成 diff

见 R1。建议把验收改为两条**可计量**指标：
- `manual_registry_edits = 0`（登记表/指针/基线确实 0 处手改）；
- `semantic_input_files_committed ≤ 1`（一次发布新增/修改的语义声明文件数 ≤ 1，可审阅），且**一次发布的提交文件清单**必须列出（payload + 事件 + 生成物），避免"0 登记"掩盖 10+ 个生成文件的大 diff。

#### E4 · 中等 · 门禁计数与"语义不丢"的验收不可执行

- §1.2 说 25 项，§7.1 表 26 行 + 2 附；`test_discover_seasonal_patterns_v0_5.py` 在一处算进 gate 步骤、另一处又单独成行，口径要统一（建议：区分"gate 步骤数"与"被调用的检查/测试脚本数"，分别计数）。
- "语义检查覆盖率不低于今天，由 G3 套件用例清单对账保证"——这个"用例清单"如果还是新维护的一份手工清单，它自己就是方案要消灭的第 8 套登记表。**修法**：用例清单从旧脚本/测试文件**机器生成**（`git grep` 旧 check id / `test_*.py` 列表），删除旧 gate 时在映射表里登记 target，CI 校验"被删除的旧 gate 均有现存 target 且 target 确实调用了对应测试函数"。

---

## 三、对五个重点审查问题的直接回答（摘要）

1. **冗余 / 第二份真相**：会。账本本身没变成"第二个要手改五处"，但 `publish` 的参数、per-artifact 的 `confidence/claims`、每族 schema、37 个提取器合起来是**更重的人工登记**；且 payload 内置治理字段、snapshot 的 `DRAFT/CANONICAL`、两份 2026-12-23 设计文档的状态枚举都还是并行真相。**必须先定义优先级与合并 vintage 文档**（R1/R2/G1）。
2. **逻辑**：sha 内容寻址 + 别名在"构建期静态 import"下成立，但**回滚是"重新生成 + 构建 + 部署"而非秒级**；`artifacts.generated.ts` 进仓库会引入"生成物必须与账本一致"这道新门禁（需要确定性输出规范 + CI diff 校验）；JSONL 追加在 Windows 有真实换行/原子性陷阱，且历史行会线性增长（单行含 claims 可达 MB）；**建议改为每事件一文件 + 生成只读 jsonl 视图**。`inputs` 也不是"实际读取"（L1–L4）。
3. **过度设计**：相对 SQLite/git tag，JSONL+内容目录在单机仓库里性价比不高；G0–G5 主要是**重分类**而非检查变少（方案自己保留了全部语义检查并新增了账本/schema/生成物检查）。应对：砍到 3 类门禁、事件目录替代单文件追加、只对 37 个被消费产物建 schema（O1–O4）。
4. **遗漏**：vintage 如何连到用户可信度——目前连的是**产物级手写标签**，不是**行级口径**，必须先定义展示契约（行级 n/分母/排除/不确定性/vintage 状态/缺失=UNKNOWN）；"已发布字节不可改"与"工作空间不留冗余"需要在"Git 历史承载不可变、工作树只物化现行+被引用"这条规则上让用户裁决；迁移期需要"旧表写者冻结 + 每阶段唯一权威 + 原子切换"（G1–G6）。
5. **估算**：21–30 人日不现实（漏 15–25+ 人日隐性工作，现实约 35–50 甚至更多）；4–6 人日最小切片低于自身阶段估算之和，建议缩到 3–5 个产物 + 1 个页面 + 只读 `current.json`，估 3–5 人日（E1–E2）。

---

## 四、建议的修订路线（给方案 v0.2 的输入）

1. **先合并两份设计文档**：vintage 采用 `DESIGN_DATA_VINTAGE...` 的 Path A（sidecar `contracts/data_vintages.json` + `artifact_vintage_bindings.json` + `gate.py` 新态），把重建方案的 §5.9 改为引用它；`new_theme_radar` 冻结 vs V2 升版做成一个显式 ADR 由用户裁决。
2. **先做止血（Stage A，S–M，按 vintage 文档 Phase 1）**：不改任何产物字节、不改指针；五道红门变 `VINTAGE_FROZEN`（WARN，非 PASS）；新产物缺 vintage 红；vintage 预检（G6 的 pre-flight guard）同步做。
3. **再做一个只读最小切片（Stage B，3–5 人日）**：3–5 个产物 → `current.json` + `artifacts.generated.ts`（只这两个生成文件，加确定性规范）→ 1 个页面展示行级可信度（先用现有 payload 能确认的字段；不能确认的显示 `UNKNOWN`，不显示产物级 n）。**不写 ledger、不动旧表、不动 CI**。用它验证 G1 的展示契约和 R1 的提取器思路。
4. **验证通过后才做发布闭环（Stage C）**：每事件一文件的事件目录 + `publish`（机器字段自动 / 语义字段独立可审文件）+ 消费边界（ESLint 或 G4 AST，先不加新依赖也可用 Python AST 检查）+ 旧表的"写者冻结 → 切轨 → 清理"。
5. **门禁与清理（Stage D，等新体系稳定一个发布周期后）**：按 O1 的等价性映射表逐条退役旧 gate；按 G2 的用户裁决做工作树清理；docs 分层最后做。

**可保留不动的部分（方案做对的）**：根因诊断与"身份=路径"的否定；内容不可变默认；显式状态枚举（`PASS / FAIL / FROZEN_UNREPRODUCIBLE / STALE_INPUT / NOT_APPLICABLE / SKIP_ENV` 的方向）；`PROVISIONAL ≠ VERIFIED`、`UNKNOWN` 合法；不动研究逻辑与口径；不引入运行时服务/网络/LLM；影子迁移与可回退；`gate.py` 正则分类必须废除；`docs/index_baseline.json` 用 git diff 替代；消费边界由结构强制（而不是手写四件套）。

---

## 五、评审范围与限制声明

- 本评审为**只读**：未修改 `docs/DESIGN_RESEARCH_DELIVERY_REBUILD_v0_1.md`，未改任何 Research/Product 代码、契约、产物或数据库，未 commit / push。
- 本机没有可用的 Python 解释器（`python`/`python3` 为 WindowsApps 9009 存根，无 `py` 启动器），因此**未实际运行**任何 `--check` 门禁；所有数字来自文件系统/JSON/文本实测，门禁语义来自源码阅读（`gate.py`、`build_docs_index_v0_1.py`、`check_derived_chain_v0_1.py`、`deploy.yml`）。
- 为保持 `docs/INDEX.md` 与新增评审文档一致，仅按其生成格式追加了本文件的行（与 `build_docs_index_v0_1.py` 的排序/标题规则一致）。
- 文中提到的 `research/scripts/refresh_downstream.py` 未提交改动（C0 对象登记）与 `contracts/object_change_registry.json` 属于工作树既有内容，本评审未修改，仅在 G3 中提示其迁移归属。

---

*本文件为独立评审交付，非方案正文；方案的任何采纳/修订由方案作者与用户决定。*
