---
status: audit
owner: AI-analysis
date: 2026-12-10
supersedes: null
---

# ThreeC 外部参考与规则修订方案（2026-12-10）

> 性质：**只读分析 + 提议**。本轮未修改 `AGENTS.md`、未改代码 / 数据 / 冻结文档、未提交。
> 基线：`HEAD d91e035`（工作树存在与本报告无关的未提交修改，不计入结论）。
> 关联：本文件复核 [RULE_INVENTORY_AND_REVISION_PROPOSAL_2026-12-10.md](file:///D:/AAIWORK/Freedom/THREEC/docs/RULE_INVENTORY_AND_REVISION_PROPOSAL_2026-12-10.md)，不取代它。
> 本文件不是宪法；A 类可由工程侧执行，B 类必须用户拍板。

---

## 0 · 一句话结论

外部实践**支持既有方案的方向，但把其中三条「文档层」修法纠正为「数据层」修法**：
ThreeC 版本混乱的根因不是规则写得不清楚，而是 **「现行版本」这个指针被放在了 TypeScript import 里**（`resolve_sa_artifact.py` 把「产品实际 import」当作权威）。
只要指针是代码，任何一次升版都必然是多文件手改，任何一次快照与产物的错配都只能表现为「未解析」。
**先引入单一指针 + 生成式清单 + 分级门禁（A 类），再改宪法（B 类）。**

---

## 1 · 本轮实测基线

与旧报告的差异来自**统计口径**，不是仓库变了。旧报告部分数字含子目录或统计时点不同；下表为可复现口径。

| 项 | 本轮实测 | 口径 |
|---|---|---|
| `research/scripts/*.py` | **194** | 递归 |
| `docs/*.md` | **138** | 顶层 |
| `research/current/*.json` | **137 份 / 78.3 MB** | 顶层 JSON（旧报告 85.9 MB 含子目录） |
| 其中 `pattern_discovery_v0_1..v0_15` | **15 份 / 51.2 MB** | 全版本并存 |
| `reports/*.json` | **113 份 / 58.0 MB** | 顶层 JSON |
| 其中 `structural_analogy*` | **71 份 / 49.2 MB** | 含 research + explanations 两族 |
| Git 跟踪 | **1,362** 文件 | `git ls-files` |
| `deploy.yml` 中 `python … --check` | **18 条**（文件 376 行） | 不含注释与 `--apply` |
| `src/` 非测试代码直连产物 import | **37 个不同文件** | `@current` 30 · `@observation` 5 · `@exports` 1 · `@market` 1 |
| 同一题材双版本并存 | **流感 v0_4 与 v0_7 同时被 import** | 见 §3-R6 |

> 结论：旧报告说「约 20 份」，实测是 **37 份**。宪法 §5.1 举了 7 个允许项，覆盖率不到 1/5。

---

## 2 · 外部参考摘要

> 全部为可点击的真实文档/仓库。每条都写「不适用之处」——**外部实践只在它解决的问题域内有效**。

### 2.1 研究框架的产物版本与可复现

| 项目 | 具体做法 | 可借鉴点 | 不适用之处 |
|---|---|---|---|
| [Qlib Recorder](https://qlib.readthedocs.io/en/stable/component/recorder.html) | `ExperimentManager → Experiment → Recorder` 三级；一次运行一个 recorder，记录参数/指标/对象；API 刻意模仿 MLflow | 一切下游引用**run id**，不引用文件路径；「一次运行」是最小可追溯单位 | 面向 ML 训练，不面向「人工研究结论」；不解决语义正确性 |
| [DVC `dvc.yaml` / `dvc.lock`](https://dvc.org/doc/user-guide/project-structure/dvcyaml-files) · [`dvc checkout`](https://dvc.org/doc/command-reference/checkout) | 流水线在 `dvc.yaml` 声明；`dvc.lock` 固化每个输入输出的**内容哈希**；Git 里只放指针，内容在缓存；`dvc checkout` 按 commit 复原工作树 | **指针进 Git，内容进缓存**；「晋级」= 移动指针，不是复制文件 | ThreeC 要求产物逐字节在仓库内、且离线可复现；引入远程缓存会造第二个真相源 |
| [MLflow Model Registry](https://mlflow.org/docs/latest/model-registry) | 注册模型 → 不可变 version；**2.9 起废弃 Stage**（Staging/Production），改用可变 **alias**（`champion`）+ tag | **不可变版本 + 可变别名**；Stage 之所以被废弃，是因为它把流程写死成三段，无法表达真实工作流 | ThreeC 的「晋级」是语义评审，不是指标阈值；不能照搬自动晋级 |
| [W&B Artifacts](https://docs.wandb.ai/guides/artifacts) | 版本 `v0,v1…`，内容哈希去重；`latest` / `best` / `production` 别名；记录「哪个 run 产出 / 消费」 | 版本、别名、**使用血缘**三件事分开建模 | 托管服务、运行时联网，与 §3.1「纯静态不联网」冲突 |

### 2.2 数据契约与可执行校验

| 项目 | 具体做法 | 可借鉴点 | 不适用之处 |
|---|---|---|---|
| [dbt data tests](https://docs.getdbt.com/docs/build/data-tests) · [severity / warn_if / error_if](https://docs.getdbt.com/reference/data-test-configs) | 测试是 DAG 的一等公民；每条测试可设 `severity: warn\|error`、阈值、`store_failures` 把失败行落表 | **按检查项分级**，不是全局一个退出码；失败要能「打开看是哪几行」 | dbt 作用于 SQL 模型，不解决跨文件版本一致性 |
| [dbt exposures](https://docs.getdbt.com/docs/build/exposures) | 显式声明下游消费者（看板/应用），进入 lineage；可 `dbt ls --select exposure:*` 反查「谁在消费」 | 消费关系应当**被声明、可查询**，而不是写在宪法里靠人记 | 手写 YAML 一样会腐烂——这是对 ThreeC 的警告，不是解药 |
| [Great Expectations Checkpoint](https://docs.greatexpectations.io/docs/0.18/reference/learn/terms/checkpoint/) | Expectation Suite（断言集合）+ Checkpoint（把套件、批次、**后续动作**绑在一起）；校验结果与处置动作分离 | 把「发现了什么」与「因此做什么」解耦，便于同一结果多种处置 | 重型框架；ThreeC 的 18 个 check 不需要引入 GX |
| [Pandera](https://pandera.readthedocs.io/en/stable/) | `DataFrameSchema` 在运行时校验；`strict=True` 把「多余列」也判为错误 | **严格模式才是契约**；宽松模式等于没有契约 | 面向 DataFrame；ThreeC 用 JSON Schema 更贴切 |
| [JSON Schema](https://json-schema.org/understanding-json-schema/) | 声明式契约，可被任意语言校验；`additionalProperties: false` 提供严格性 | 让 `contracts/*.md` 从**文档**变成**可执行校验** | 只能校验单文件结构，跨文件一致性仍需 C 系列检查 |
| [OpenLineage](https://openlineage.io/docs/1.50.0/spec/object-model/) | `Job / Run / Dataset` + facet；运行事件带输入输出与列级血缘 | 血缘有标准形状；「谁产出了它、谁消费了它」应可机读 | 需要在每个作业里埋 emitter；ThreeC 可只借形状不接协议 |

### 2.3 架构决策与规则治理

| 项目 | 具体做法 | 可借鉴点 | 不适用之处 |
|---|---|---|---|
| [MADR](https://adr.github.io/madr/) · [Nygard ADR](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions) | 一个决策一个文件；含 context / decision / consequences；**已接受的决策不修改，只标记 `superseded by ADR-XXX`** | 「不覆盖旧结论」是对的；但必须补 **superseded-by 指针**，否则读者不知道哪条还有效 | 面向架构决策，不是研究结论 |
| [Rust RFC](https://github.com/rust-lang/rfcs) | 提案 → 10 天 **Final Comment Period** → 合并/关闭；FCP 可因实质反对而中止 | 冻结一条规则前留**有时限的异议窗口**，而不是无限讨论 | 委员会流程对单人/小团队是纯开销 |
| [arc42](https://arc42.org/documentation/) · living documentation | 文档尽量**从权威源派生**；手写只保留「意图与理由」；派生的索引不会漂移 | 索引/清单/血缘**必须生成**，手写必然腐烂 | 需要工具纪律；一次性补 138 份文档成本高 |

### 2.4 研究到产品的发布闸门

| 项目 | 具体做法 | 可借鉴点 | 不适用之处 |
|---|---|---|---|
| [Feast point-in-time join](https://docs.feast.dev/) | 离线/在线两套存储；训练集按**事件时点**回填特征，结构性杜绝未来信息泄漏；并监控 offline/online skew | PIT 应当是**join 原语**，不是评审清单；「离线产物 ↔ 产品消费」也需要 skew 检查 | ThreeC 没有在线存储；对应物是「research 产物 ↔ product 投影」 |
| [MLflow alias 晋级](https://mlflow.org/docs/latest/model-registry) | 晋级 = 把 `champion` 别名指向新版本；回滚 = 指回旧版本；版本本身不可变 | 晋级与回滚都是**一次指针移动**，可审计、可秒回滚 | 不能自动按指标晋级 |
| [Argo Rollouts Analysis](https://argoproj.github.io/argo-rollouts/features/analysis/) | `AnalysisTemplate` 预声明指标、`successCondition`、`failureLimit`；金丝雀期自动判定继续/中止 | **晋级前先声明成功条件**，并由机器判定；失败自动回滚 | 静态站点没有流量可切；对应物是「测试/预览消费」，不是线上分流 |

### 2.5 历史类比 / 相似行情 / 状态识别

| 项目 | 具体做法 | 可借鉴点 | 不适用之处 |
|---|---|---|---|
| [STUMPY / matrix profile](https://stumpy.readthedocs.io/en/latest/) | 对每个子序列算最近邻距离；`exclusion_zone` 防止把自身/重叠窗口当匹配；motif 需显著性 | ①「相似」首先是**距离**，不是结论；②必须有**排除区**，否则同一段行情被重复计数；③motif 要做显著性 | z-normalized 欧氏距离对价格**水平与尺度不敏感**；单靠它找「相似行情」会大量假阳性 |
| [statsmodels MarkovRegression](https://www.statsmodels.org/stable/generated/statsmodels.tsa.regime_switching.markov_regression.MarkovRegression.html) · [hmmlearn](https://hmmlearn.readthedocs.io/en/latest/) | 显式声明 k 个 regime 的马尔可夫切换模型，MLE 估计，输出状态概率与诊断 | 状态标签必须来自**声明了假设的模型**，并附诊断；不能靠眼看 | 模型输出不是历史事实，不能直接进 Timeline |
| [tslearn](https://tslearn.readthedocs.io/en/stable/) | DTW / shapelet / 核方法；距离与预处理必须显式选择 | 距离函数本身就是研究选择，必须写进方法说明 | 不提供显著性；DTW 在长序列上易过拟合 |
| [AnDA（analog data assimilation）](https://github.com/ptandeo/AnDA) | 把「当前状态」投影到历史吸引子，检索 k 个 analog，用集合传播 | analog 检索是一个**算子**：状态向量 + 度量 + 档案 + 集合；「当前」是查询，不是档案成员 | 需要长且同质的历史档案；ThreeC 的 Campaign 库只有 58/62 条 positive |
| [Deflated Sharpe Ratio（Bailey & López de Prado）](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf) | 多重检验下的选择偏差会系统性抬高指标；校正必须知道**尝试次数** | §3.1 缺一条硬要求：**报告尝试过的规格数 m** | 公式针对 Sharpe，不能直接套命中率；借原则不套公式 |
| [Fowler《Bitemporal History》](https://martinfowler.com/articles/bitemporal-history.html) | 两个时间轴：**事件时间**（何时发生）与**记录时间**（何时知道）；追溯修正新增记录，不覆盖 | ThreeC 的 PIT 与「纠错只改事实层」正是双时态模型；应显式建模 | 需要 schema 变更，属冻结面 |

---

## 3 · 现象 → 参考 → ThreeC 落地

| # | 我们的现象（真实路径） | 参考项目怎么做 | 在 ThreeC 具体怎么落地 | 收益 | 代价与风险 |
|---|---|---|---|---|---|
| R1 | §5.1 只列 7 个允许项，`src/` 实际直连 **37 个**产物文件 | dbt exposures 声明消费者 + OpenLineage 血缘 | 新增 `research/scripts/audit_consumption_refs.py`，生成 `contracts/consumption_manifest.json`；新增 `src/data/artifacts.ts` 单点访问层；CI 对未登记直连 import 报错 | 「允许消费清单」第一次变成可执行边界；升版只改一处 | 30 个模块需机械迁移；访问层写错会集中出错（由现有 700+ 测试兜底） |
| R2 | 快照 `MS-2026-10-23-01` 的 `candidates_source.artifact_version = "0.13"`，产品 import `v0_14`（`buildProvenance.ts:44`、`structuralAnalogy.ts:519`）→ `snapshotAdapter.ts:204-215` fail-closed，永远「未解析」 | MLflow alias / W&B alias / DVC lock | 新增 `research/current/POINTERS.json`；`snapshotAdapter.ts` 增加第三态 **`SNAPSHOT_STALE`**（不是 UNRESOLVED），UI 显式写「快照签约于 0.13，现行 0.14」 | 版本错配从「沉默失败」变成「显式陈旧」；不必为改规则而重签快照 | 状态枚举变更波及 `snapshotAdapter.test.ts` / `e2eScenarios.test.tsx`；需同步文案 |
| R3 | `AGENTS.md` §4 冻结「export v1.0」「SA 规则 v0_2」，而实际是 1.2 / v0.3 | ADR「已被取代」而非改写原决策 | §4 改为「语义冻结 + 指针表」；旧版本以 `superseded_by` 登记；新增 `docs/decisions/`（MADR-lite） | 照字面执行不再「违宪」；读者一眼知道哪条有效 | 宪法级修改；旧文本必须整段留档，回滚成本高 |
| R4 | 18 个 `--check` 同强度硬失败；环境缺失 / 上游推进 / 内容真错都是非零 | dbt `severity` + `warn_if/error_if` + `store_failures` | 每个 check 输出 `{id, severity, status, detail}`；CI 只对 `error` 红；`--json` 落盘作为 artifact | 日志可机读；漂移与真错分开 | 18 个脚本统一改造；WARN 若过宽会掩盖真错（设到期日） |
| R5 | `pattern_discovery` 15 版 / 51.2 MB；SA 71 份 / 49.2 MB | DVC 内容寻址 + 指针；W&B 去重 | 工作树只留现行版；其余 `git mv research/archive/<kind>/` + `MANIFEST.json`（sha256 + 取代关系） | 消费端不再面对 15 个同名版本 | **不删字节**，仓库总量不降（收益是「可读」不是「变小」）；迁移前须证明无引用 |
| R6 | 同一题材两版并存：`fluHistoricalEvents.ts:17` 用 v0_4（`FluEventMap.tsx:10`），`historicalEventMaps.ts:21` 用 v0_7 | STUMPY `exclusion_zone`：同一段不能被算两次 | 指针明确 v0_7 为现行；v0_4 在 manifest 标 `legacy_reason`；CI 检查「同一 artifact 两个版本被 import」 | 立刻暴露一处真实的「两份真相」 | 是否把 FluEventMap 迁到 v0_7 是研究判断，不能顺手改 |
| R7 | 15 个 `pattern_discovery` 版本 → 天然的多重检验风险；§3.1 未要求报告尝试次数 | Deflated Sharpe Ratio；STUMPY motif 显著性 | §3.1 增补：报告规格尝试数 `m` + 定义重叠窗口**排除区**；生成器自动累计 run 计数 | 不可评估的数字进不了产品；15 个版本从「资产」变成「证据」 | 研究流程多一步登记；可能让既有结论降级 |
| R8 | PIT 靠人工审查 + 文档条款 | Feast point-in-time join；Fowler 双时态 | intake 显式区分 `as_of`（事件时间）与 `recorded_at`（记录时间）；PIT 检查改成 join 语义 | 防泄漏从「记得检查」变成「结构上不可能」 | `schema.sql` 属冻结面，需 B 级授权 + 迁移 |
| R9 | 产物「晋级为产品消费」没有状态机，靠 `resolve_sa_artifact.py` 反推 | MLflow alias；Argo `successCondition` | 指针里带 `DRAFT / CANDIDATE / CURRENT / SUPERSEDED / ARCHIVED`；晋级记录「验收条件 + 结果 + 回滚目标」 | 晋级可审计、可秒回滚 | 新增字段与一份记录；**不引入服务** |
| R10 | 138 份 docs，`PROJECT_STATE.md` 3,752 行 | arc42 / living documentation | `docs/INDEX.md` 由 front-matter（status/owner/date）**生成**，CI 校验；手写只保留「为什么」 | 找得到现行规则 | 一次性补 front-matter 成本高；可先覆盖「现行」子集 |
| R11 | 核心链第一环「今天的位置」在 Timeline 无一等入口；CC-* 只在辅助区块 | analog forecasting：**查询 ≠ 档案** | 明确 CC-* 是查询：**不进 Timeline 行**，但给独立查询入口；唯一结构出口仍是 SA | 避免「查询行」污染档案、避免 self-match | 产品 IA 决策，需拍板 |

---

## 4 · 修订清单

### A. 可立即执行（不碰宪法、可回滚）

| # | 改什么 | 依据 | 影响面 | 验收方式 | 回滚方式 |
|---|---|---|---|---|---|
| **A-1** | 新增只读脚本 `research/scripts/audit_consumption_refs.py`：扫 `src/**/*.{ts,tsx}`，输出 `contracts/consumption_manifest.json`（key / 文件 / 版本 / 消费模块 / sha256）；CI 增加「未登记直连 import → 失败」 | dbt exposures、OpenLineage | 纯新增 + 一条 CI 步骤；先只覆盖 `@current/@observation/@exports/@market` 四种 alias | 清单与 §1 的 37 个文件一一对应；故意加一个直连 import，CI 应变红 | 删除脚本与 CI 步骤即可；不改任何现有产物 |
| **A-2** | 18 个 check 统一输出结构化结果：`{id, severity: error\|warn\|info, status, detail}`，支持 `--json`；CI 步骤只按 `severity=error && status=FAIL` 判红 | dbt severity / warn_if | 18 个脚本的 `sys.exit` 与 `rep()`；建议先改 `refresh_downstream.py` + `check_derived_chain_v0_1.py` 作样板 | 同一故障在改造前后都变红；环境缺失从「红」变「黄 + 原因」 | 保留 `--json` 开关；关掉即回旧行为 |
| **A-3** | `refresh_downstream` 增加 **C11**：`POINTERS.json` 的每个 key 必须解析到存在文件，且与 `src/` 实际 import 一致；首月 WARN，次月 ERROR | MLflow alias 一致性 | 只增一个 check；不触碰 C0–C10 | 把指针改错一个版本，C11 应变 WARN/FAIL | 改回 WARN 即回滚 |
| **A-4** | A-1 证明「无 import、无 CHAIN 引用」的旧版本 `git mv` 到 `research/archive/<kind>/`，并写 `MANIFEST.json`（path/sha256/生成脚本/日期/取代关系）；**不删字节** | DVC 内容寻址 | 预计 `pattern_discovery_v0_1..v0_11`，回收工作树可读性；Git 历史保留 | `git log --follow` 每个文件仍可查；构建与测试全绿 | `git mv` 反向即可，字节不变 |
| **A-5** | 新增 `docs/INDEX.md`，**由 front-matter 生成**（status: current/audit/frozen/deprecated、owner、date、supersedes）；CI 校验新增文档必须带 front-matter | arc42 / living documentation | 138 份文档；可先只要求「新增文档」 | 抽查 10 份标记正确；新增无 front-matter 文档时 CI 失败 | 删除 `INDEX.md` 与校验步骤 |
| **A-6a** | `snapshotAdapter.ts` 增加 `SNAPSHOT_STALE` 第三态：版本不一致时返回「陈旧」而非「未解析」，并带 `snapshotVersion / currentVersion` | MLflow alias + Argo 失败可见性 | `src/data/marketSnapshot/*` 与 3 个测试 | 现有 0.13 vs 0.14 场景从「未解析」变为「陈旧（0.13 → 0.14）」 | 还原状态枚举，恢复旧断言 |
| **A-6b** | 新增 `src/data/artifacts.ts` 单点访问层；把 37 个直连 import 逐个迁入（纯机械，不改语义） | dbt exposures / Pandera strict | 约 30 个模块；一次性大 diff | 迁移前后 `npm test` 全绿；`audit_consumption_refs` 直连数归零 | 逐模块回退，访问层可并存 |
| **A-7** | 新增 check：同一 artifact 的两个版本同时被 `src/` import → FAIL（`legacy_reason` 白名单除外） | STUMPY exclusion zone / 单一现行指针 | 立刻命中流感 v0_4 + v0_7 | 白名单外再制造一处双版本，CI 变红 | 删除 check |

> A-6b 是 A 类里唯一的大改（约 2 个半天）。**不要**与 A-6a 合并提交：状态修复是行为变更，访问层是纯重构。

### B. 需用户拍板（改 `AGENTS.md` 或冻结面）

> B 类一次集中改，避免反复动宪法。每条给出**建议新条文原文**，可直接替换对应段落。

#### B-1 · §4 从「文件清单冻结」改为「语义冻结 + 现行指针」

**依据**：ADR「已被取代」、MADR status、MLflow alias。**关键修正**：指针必须同时是**运行时数据文件**，不能只是文档里的一段表——否则「现行版本」仍由 TypeScript import 决定。

建议条文（替换 `AGENTS.md` §4 全段）：

```
## 4. Frozen 基座与现行指针

**冻结语义，不冻结文件名或版本号。** 以下四条永不改写：

1. 不编造历史事实、日期、涨幅、代表股或统计结论；UNKNOWN / NOT_AVAILABLE /
   INSUFFICIENT 是合法状态。
2. Point-in-Time / Temporal Firewall：任何进入比较的特征必须能证明其在观察时点可得。
3. Research 生产结论，Product 只消费版本化产物；Product 运行时无网络、不调用 LLM。
4. 已发布结论不得就地改写；修订只能新增版本。

**现行指针**是唯一权威，位于 `research/current/POINTERS.json`，
由 `research/scripts/build_pointers.py` 生成、由 `refresh_downstream --check` 校验：

| key | 现行版本 | 状态 |
|---|---|---|
| timeline_export | 1.2 | CURRENT |
| structural_analogy_rule_set | v0.3 | CURRENT |
| structural_analogy_explanations | v0_14 | CURRENT |
| market_snapshot | MS-2026-10-23-01 | CURRENT |

指针指向的文件不存在、或产品实际 import 与指针不一致时，CI 失败。
历史版本永不删除，只登记 sha256 并归档到 `research/archive/`。
```

- **影响面**：宪法级；需同步 `buildProvenance.ts`、`resolve_sa_artifact.py`、`refresh_downstream` C2/C11。
- **验收**：指针改错 → CI 红；`resolve_sa_artifact.py` 不再以 import 为权威，而是「读指针 → 核对 import」。
- **回滚**：旧 §4 原文整段保留在 `docs/decisions/` 首条记录中。

#### B-2 · §5.1 改为「单一访问层 + 生成清单」，不再写中心白名单

**依据**：dbt exposures（消费者声明）与 living documentation。**修正既有方案**：把 37 个 import 写成宪法列表必然继续腐烂；宪法只应规定「怎么读」，不规定「读了哪些」。

建议条文（替换 `AGENTS.md` §5.1 前两段，允许/禁止目录清单保留）：

```
## 5.1 Product 消费边界

Product 读取研究产物的**唯一入口**是 `src/data/artifacts.ts` 的具名 key；
不得在组件或数据层直接 import `@current` / `@observation` / `@exports` / `@market` 路径。

`research/scripts/audit_consumption_refs.py` 从源码生成
`contracts/consumption_manifest.json`（key → 文件 → 版本 → 消费模块）。
CI 规则：
- 源码出现未登记的直连 import → 失败；
- manifest 中的 key 无法解析到 `POINTERS.json` 的现行版本 → 失败；
- 新增消费点必须在同一次提交中更新 manifest（脚本生成，不手写）。

允许消费的目录不变：`exports/` · `research/current/` · `reports/` 中已指定的 artifact。
禁止不变：`research/scripts` · `research/database` · `research/intake` · 中间结果。
```

- **影响面**：依赖 A-6b 完成；未完成前本条无法执行。
- **验收**：`grep -R "@current/" src --include=*.tsx` 在组件层为空。
- **回滚**：恢复旧 §5.1 文本；访问层可继续保留（无害）。

#### B-3 · 契约单一真相 + 版本三处对齐

**依据**：living documentation「从权威源派生」。当前 `refresh_downstream.py:233-248` 的 C7 **在校验两份副本**，这本身就是病灶：重复源必然漂移。

- 保留 `contracts/timeline_export_v1.md` 为唯一正文；
- `research/research/methodology/timeline_export_contract_v1.md` 改为**生成物**（或删除并在 C7 里只校验一份）；
- 标题「v1.1」、正文 L4「1.2」、§2「当前 1.1」三处统一为 **1.2**；
- §4 与 §5.1 中所有「canonical export v1.0」「Contract v1.0」改为引用指针表，不写死版本。

- **影响面**：单文件 + C7；可能先红一次。
- **验收**：C7 通过且只剩 1 个正文来源。
- **回滚**：单文件 revert。

#### B-4 · 版本保留策略（撤销「保留最近 1 个前版」）

**依据**：DVC / W&B 的做法是「版本全留、工作树只物化一个」。既有方案 B-4 的「保留现行 + 最近 1 个前版」是**没有依据的任意阈值**，且会破坏可复现。

建议条文（新增到 §4 末尾）：

```
### 4.x 版本保留

- 工作树内同一个 artifact 只保留一个现行版本。
- 历史版本移入 `research/archive/<kind>/`，并在 `research/archive/MANIFEST.json`
  登记 path / sha256 / 生成脚本 / 生成日期 / 取代关系。
- 不删除任何字节；不就地修改；需要时按 sha256 校验后可恢复到工作树。
- 同一 artifact 有两个版本同时被 Product import → CI 失败
  （`legacy_reason` 白名单除外）。
```

- **影响面**：依赖 A-4；`tsconfig.json` 的 `include` 含 `research/current`，归档目录不进入编译。
- **验收**：`git ls-files research/current | wc -l` 下降；总仓库字节不降。
- **回滚**：`git mv` 反向。

#### B-5 · 小样本与比例：补 rule-of-three + 尝试次数

**依据**：Wilson 区间 + DSR 的多重检验。**既有方案漏了一条**：§3.1 的七要素里没有「尝试次数」，而 15 个 `pattern_discovery` 版本说明这恰恰是当前最大的可评估性缺口。

建议条文（替换 `REAL_USE_DECISION_RULE_v0_1.md` §3，并作为 §3.1 附录）：

```
### 6. 小样本、比例与尝试次数

- n < 20：不得给出「概率 / 胜率」结论；可给出 k/n 与 95% Wilson 区间，
  并同时给出 rule-of-three 上界 3/n。
- 任何比例必须标注 n、分母定义、排除规则、不可比较观察的条数与原因。
- 判据必须在观察前冻结（pre-registration）；事后修改判据的观察作废并留档。
- 若同一问题尝试过 m 个规格 / 版本 / 参数，必须一并报告 m；
  未报告 m 的比例不得进入 Product。
```

- **影响面**：`check_real_use_protocol_v0_1.py`、`REAL_USE_DECISION_RULE_v0_1.md` 的 sha 常量；产物侧可能降级若干结论。
- **验收**：任一比例输出都带 `n / m / wilson / rule_of_three` 四字段；缺一即校验失败。
- **回滚**：旧文件逐字节保留，校验器常量双版本并存一个周期。

#### B-6 · CC-* 是查询，不是档案

**依据**：analog forecasting 的「query ≠ archive」+ STUMPY 的 self-match 问题。既有方案只说「明确不做」，建议**同时给出正向入口**，否则会再次变成留白。

建议条文（新增到 §5）：

```
## 5.x 当前对象（CC-*）不是档案

- CC-* 是**查询**，不是**历史档案**：不得进入 Timeline 的一等历史行，
  不得与历史行并列渲染，不得计入历史分母。
- 当前对象必须有独立的查询入口；其唯一的结构映射出口是 SA。
- 这不是临时留白，是长期设计：把查询与档案混排，等价于把「答案」和「题库」放在一起。
```

- **影响面**：产品 IA；不涉及数据。
- **验收**：`earlyObservation.test.tsx` 之外新增一条断言：Timeline 行不含 `CC-*`。
- **回滚**：删除该段。

#### B-7 · 并入 B-1（原「SA 取 v0_13 改为取现行版」）

`THEME_POOL_LIFECYCLE_v0_3` §7 的写死版本改由指针表统一兜住，不再单列一条修订。

### C. 明确保留（外部实践同样支持）

| # | 条款 | 保留理由（含外部证据） |
|---|---|---|
| C-1 | 不编造 / UNKNOWN 合法（§3） | 所有外部框架都**假设输入是真的**（dbt/GE/Pandera 只校验形状，不校验诚实）。这条没有替代品，必须手写。 |
| C-2 | PIT / Temporal Firewall | Feast 把 PIT 做成 join 原语、Fowler 把它形式化为双时态——说明这是**架构属性**，不是文档口号。保留，并应按 R8 落到 schema。 |
| C-3 | Research / Product 分层 + 静态不联网 | 与 feature store 的 offline/online 分离同构：线上不做研究。保留。 |
| C-4 | §3.1 七要素 + Wilson + 三层口径 | backtest overfitting / DSR 文献支持「先声明口径再给数字」。**保留并加一条**（B-5 的 `m`）。 |
| C-5 | 「相似必须说明为什么」 | stumpy/tslearn 只给距离，不给解释；「解释」正是 ThreeC 的差异点。保留，并禁止只给分数。 |
| C-6 | 人工 promotion / 退出闸门 | MLflow 别名与 Argo 金丝雀都需要一个**显式晋级决定**。保留；但「人工」应指「有记录的决定」，不是「手改 5 个文件」。 |
| C-7 | Git 安全（§6） | DVC 的指针模型同样把 Git 当作唯一可信历史。保留。 |

---

## 5 · 执行顺序与工作量（半天为粒度）

| 序 | 任务 | 工作量 | 前置 | 产出 |
|---|---|---|---|---|
| 1 | A-1 消费清单（只读） | 0.5 | — | `consumption_manifest.json`，37 条 |
| 2 | A-7 双版本检测 | 0.5 | A-1 | 命中流感 v0_4/v0_7 |
| 3 | A-4 归档无引用旧版 | 0.5 | A-1 | `research/archive/` + `MANIFEST.json` |
| 4 | A-2 门禁分级 | 1.5 | — | 18 个 check 结构化输出 |
| 5 | A-3 C11 指针一致性（WARN） | 0.5 | B-1 的 `POINTERS.json` 草案 | 一条新 check |
| 6 | A-5 docs INDEX（生成） | 1.0 | — | `docs/INDEX.md` + 校验 |
| 7 | A-6a `SNAPSHOT_STALE` | 1.0 | — | 第三态 + 文案 + 测试 |
| 8 | A-6b 访问层迁移 | 2.0 | A-1 | `src/data/artifacts.ts`，直连归零 |
| 9 | B-1 指针文件 + §4 新条文 | 1.0 | 1–5 | `POINTERS.json`、`build_pointers.py`、新 §4 |
| 10 | B-3 契约单一真相 | 0.5 | — | 版本对齐、C7 单源 |
| 11 | B-2 §5.1 新条文 | 0.5 | 8 | 访问层写入宪法 |
| 12 | B-4 版本保留条文 | 0.5 | 3 | §4 附录 |
| 13 | B-5 小样本条文 | 0.5 | — | 规则 v0.2 + 校验器 |
| 14 | B-6 CC-* 条文 | 0.5 | — | §5 新增段 |

合计 **约 11 个半天**（A 类 7.5，B 类 3.5）。顺序原则：**先让「谁在消费什么」可见（1–3），再让门禁说人话（4–5），最后才动宪法（9–14）**。

---

## 6 · 对既有 `RULE_INVENTORY` 报告的逐条复核

### 6.1 关键诊断

| 既有判断 | 外部证据 | 结论 | 说明 |
|---|---|---|---|
| §0「立身之本与事故补丁同层级、同强度」 | dbt severity、ADR status | **加强** | 外部系统的常规做法就是「规则分级 + 状态化」，不是「全部硬锁」 |
| §5.1「冻错了对象」 | ADR supersede、MADR | **加强 + 修正** | 方向对；但「指针表」必须落到 `POINTERS.json`，否则仍是文档口号 |
| §5.2「只增不减 → 膨胀 + 消费端混乱」 | DVC/W&B/MLflow | **加强** | 实测更严重：同一题材两版**同时**被 import（流感 v0_4/v0_7） |
| §5.3「`--check` 需分级」 | dbt warn/error | **加强 + 扩大** | 不止退出码：要**每检查项** severity + 结果 JSON + 失败明细 |
| §5.4「CC-* 不构成阻断」 | analog forecasting query≠archive | **加强 + 细化** | 对；但应给独立查询入口，而不是「什么都不做」 |
| §5.5「§3.1 没卡推断，卡在数据」 | DSR、Feast | **加强** | 对；但 §3.1 缺「尝试次数 m」，这是真实缺口 |
| §5.6a「消费清单脱节」 | dbt exposures / OpenLineage | **加强** | 实测 **37 份**（旧报告估 ~20）；且清单必须生成 + CI 强制 |
| §5.6b「契约三处矛盾」 | living documentation | **加强 + 修正** | C7 正在校验**两份副本**——副本本身是病灶，应删/生成 |
| §5.6c「SA 规则指向 v0_2」 | MLflow alias | **加强** | 表象是版本号过期，根因是「没有指针」 |
| §5.6d「v0_13 vs v0_14」 | MLflow alias | **加强** | 同上 |
| §5.6e「非 SA 升版无门禁」 | alias/pointer | **加强 + 修正** | 不是再加一个 C11 扫硬编码，而是统一走指针 |
| §5.6f「状态文档 3,752 行」 | arc42 | **加强 + 修正** | A-5 必须**生成**，手写索引会以同样速度腐烂 |

### 6.2 修订条目

| 既有条目 | 外部证据 | 结论 | 修订后 |
|---|---|---|---|
| A-1 引用审计脚本 | dbt exposures | **加强** | 输出物进 CI：未登记直连 import = 失败，不只是「产出一份清单」 |
| A-2 退出码 1/2 分级 | dbt severity | **修正（范围扩大）** | 改为 per-check severity；退出码只是汇总 |
| A-3 C11 扫硬编码版本 | MLflow alias | **修正（方向）** | 仅作过渡；目标是「产品读指针」，扫硬编码退化为兜底 |
| A-4 归档旧版本 | DVC / W&B | **加强 + 细化** | 必须带 `MANIFEST.json` + sha256 + 取代关系；不删字节 |
| A-5 `docs/INDEX.md` | living documentation | **修正** | 由 front-matter **生成** + CI 校验，不手写 |
| B-1 语义冻结 + 指针表 | ADR / MLflow | **加强 + 修正** | 增加**运行时** `POINTERS.json`，`resolve_sa_artifact.py` 改为读指针 |
| B-2 §5.1 目录白名单 + 生成清单 | dbt exposures | **修正** | 不做中心白名单；改为「单一访问层 + 生成 manifest」 |
| B-3 契约三处对齐 | living documentation | **加强 + 修正** | 在此基础上**删除/生成**第二份副本 |
| B-4 保留「现行 + 最近 1 前版」 | DVC / W&B | **修正** | 撤销任意阈值；版本全留、工作树只物化一个 |
| B-5 <20 cluster 不下结论 | Wilson / rule-of-three | **加强 + 补充** | 输出 k/n + Wilson + 3/n；补「尝试次数 m」 |
| B-6 `CC-*` 明确不做 | analog forecasting | **加强 + 细化** | 明确「不做行」+「必须有独立查询入口」 |
| B-7 SA 取 v0_13 改现行 | — | **并入** | 由 B-1 指针统一解决 |
| C-1 ~ C-7 | 见 §4-C | **全部加强** | 无一被外部实践削弱 |

### 6.3 结论

- **被削弱：0 条。** 没有一条既有判断被外部实践推翻。
- **被加强：绝大多数**（诊断 12 条中 11 条、修订 11 条中 8 条）。
- **被修正方向：4 条**——B-1（文档指针 → 运行时指针）、B-2（中心白名单 → 访问层）、B-4（任意保留阈值 → 全留可恢复）、A-5（手写索引 → 生成）。
- **被扩大范围：1 条**——A-2（退出码 → per-check severity）。
- **既有报告完全没提、但外部实践指出的缺口：1 条**——§3.1 缺「尝试次数 m」；这是 15 个 `pattern_discovery` 版本最直接的后果，也是唯一需要新增的宪法级要求。

---

## 7 · 外部实践**不支持**的四种做法

写在这里，防止「参考外部」变成「引入外部复杂度」：

1. **不要引入 DVC 远程缓存 / MLflow 服务 / W&B**。它们都要求运行时依赖与第二个真相源，直接违反 §3.1「纯静态、不联网、逐字节可复现」。只借「指针 + 内容哈希」的思想。
2. **不要引入完整 RFC 委员会流程**。Rust 的 FCP 是 10 天公示 + 多团队签字，对单人研究项目是纯等待。只借「决策记录 + 状态字段」。
3. **不要让自动门禁替代语义判断**。MLflow 的别名、Argo 的 `successCondition` 都仍需人设定条件。ThreeC 的人工 promotion 节点不能自动化，只能**记录化**。
4. **不要把「相似」外包给 DTW / matrix profile**。它们只产出距离；ThreeC 的立身之本是「说明为什么」。距离可以作为输入，不能作为结论。

---

## 8 · 参考来源

按类别列出（均为公开文档/仓库，2026-12-10 可访问）：

- 版本与可复现：[Qlib Recorder](https://qlib.readthedocs.io/en/stable/component/recorder.html) · [DVC dvc.yaml](https://dvc.org/doc/user-guide/project-structure/dvcyaml-files) · [DVC checkout](https://dvc.org/doc/command-reference/checkout) · [MLflow Model Registry](https://mlflow.org/docs/latest/model-registry) · [W&B Artifacts](https://docs.wandb.ai/guides/artifacts)
- 契约与校验：[dbt data tests](https://docs.getdbt.com/docs/build/data-tests) · [dbt test configs](https://docs.getdbt.com/reference/data-test-configs) · [dbt exposures](https://docs.getdbt.com/docs/build/exposures) · [Great Expectations Checkpoint](https://docs.greatexpectations.io/docs/0.18/reference/learn/terms/checkpoint/) · [Pandera](https://pandera.readthedocs.io/en/stable/) · [JSON Schema](https://json-schema.org/understanding-json-schema/) · [OpenLineage Object Model](https://openlineage.io/docs/1.50.0/spec/object-model/)
- 决策治理：[MADR](https://adr.github.io/madr/) · [Nygard, Documenting Architecture Decisions](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions) · [Rust RFCs](https://github.com/rust-lang/rfcs) · [arc42](https://arc42.org/documentation/)
- 发布闸门：[Feast](https://docs.feast.dev/) · [Argo Rollouts Analysis](https://argoproj.github.io/argo-rollouts/features/analysis/) · [MLflow aliases](https://mlflow.org/docs/latest/model-registry)
- 类比与状态识别：[STUMPY](https://stumpy.readthedocs.io/en/latest/) · [statsmodels MarkovRegression](https://www.statsmodels.org/stable/generated/statsmodels.tsa.regime_switching.markov_regression.MarkovRegression.html) · [hmmlearn](https://hmmlearn.readthedocs.io/en/latest/) · [tslearn](https://tslearn.readthedocs.io/en/stable/) · [AnDA](https://github.com/ptandeo/AnDA) · [Deflated Sharpe Ratio](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf) · [Bitemporal History](https://martinfowler.com/articles/bitemporal-history.html)

---

*外部参考与规则修订方案结束 · 2026-12-10 · 只读分析，零代码 / 零冻结文档改动*
