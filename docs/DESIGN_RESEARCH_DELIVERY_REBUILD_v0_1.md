---
status: current
owner: AI-analysis
date: 2026-12-23
supersedes: null
---

# ThreeC 研究/交付治理体系重构方案 v0.1

> | 项目 | 值 |
> |---|---|
> | 性质 | **设计交付**：只读分析 + 可执行方案；**不改代码、不重算产物、不提交** |
> | 基线 | `HEAD 1eb381c` + 工作树既有未提交改动（`docs/INDEX.md`、`research/scripts/refresh_downstream.py`、未跟踪的 `contracts/object_change_registry.json`、两份 2026-12-23 设计文档） |
> | 日期 | 2026-12-23 |
> | 范围 | 研究产物身份 / 登记 / 血缘 / 门禁 / 发布回滚 / Product 消费 / 文档索引 / 数据 vintage |
> | 判据 | 是否真正服务项目目标：**更快看到结论 → 看到可信度 → 展开推导链**，且硬语义不被削弱 |
> | 允许 | **推翻现有治理体系重来**；现有研究逻辑与已发布字节不动 |

---

## 〇、结论摘要

**病灶不是「规则写得不够清楚」，而是「产物身份 = 文件路径 + 文件名版本号」**。  
只要身份仍是路径，五套登记表就必须并存来回答五个不同问题（谁是现行版 / 谁被消费 / 谁被归档 / 谁被冻结 / 谁依赖谁）；只要「冻结」被实现成「文件字节锁死」，例外就必然膨胀；只要「允许清单」「版本表」写在宪法与文档里，规则与脚本就必然对不上。

**目标形态（一句话）：**

> **一个追加式事件账本（`research/ledger/ledger.jsonl`）是唯一权威；产物按内容哈希不可变存储；版本以可变别名（`current` / `candidate` / `legacy`）引用；所有登记表、清单、血缘图、索引、Product 静态 import 全部由同一生成器派生。**

四项结构性替换：

| 现在 | 目标 |
|---|---|
| 文件路径即身份，文件名 `v0_N` 排序取最新 | `artifact_id`（语义族）+ `sha256`（不可变版本身份）+ `label`（人类可读标签）；禁止 `latest` glob |
| 五套登记表手工同步，升版改五处 | 一次 `publish` 追加事件 + 重建派生视图；**升版只需 0 处手改登记表** |
| 22+ 道门禁各写一套 `--check`，`gate.py` 用正则猜故障类型 | 一个运行器 + 五类门禁（契约 / 登记完整性 / 可复现 / 领域不变量 / 消费边界），检查函数**显式返回状态** |
| 冻结 = 锁字节 + `frozen_reason` 逃生口 | 不可变是存储默认；治理只表达**别名状态 + 可复现等级 + 数据 vintage**；冻结不是例外，是一等状态 |
| vintage 只是文档里的提醒 | vintage 是账本一等实体；每个产物必须绑定；不可复现用 `FROZEN_UNREPRODUCIBLE` 明示，不伪装成 PASS 或 CONTENT_ERROR |

**优先级结论（详细见 §九）：** 最小切片是 **「种子账本 + 生成式现行视图 + Product 可信度条」**（约 4–6 人日）——直接把「升版改五处」降为「一次发布事件」，并让用户在月份轴地图第一屏看到每个结论的 **n / 口径层 / vintage / 可复现等级 / 版本与推导链**。这比先重写门禁更小，却更直接命中「看到结论 → 看到可信度」。

---

## 一、实测现状基线

> 以下数字按本轮工作树实测；与题面数字的差异已注明口径。

### 1.1 规模

| 项 | 实测 | 口径 / 备注 |
|---|---|---|
| `research/scripts/*.py` | **209** | 顶层递归计数（含测试脚本）；题面 194 为较早时点 |
| `docs/*.md` | **144** | 含 `INDEX.md`；题面 142 为较早时点 |
| `research/current/` | **212 文件 / 66.1 MB**（195 JSON） | 含子目录（market_snapshots / fixtures 等） |
| `research/research/reports/` | **193 文件 / 72.2 MB**（129 JSON） | 含 SA 全版本族 |
| 产品直连产物 | **37 产物 / 37 条 import / 21 消费文件** | `contracts/consumption_manifest.json` |
| `src/` 非 node_modules 源码文件 | **206** | `.ts` / `.tsx` |
| 版本族基线 | **78 族 / 222 个版本文件** | `contracts/artifact_family_baseline.json` |
| 归档 | **18 条**（candidate_digest ×9、pattern_discovery ×9） | `research/archive/MANIFEST.json` |
| 无 front-matter 文档基线 | **136 份** | `docs/index_baseline.json` |
| 对象变动登记 | `object_change_registry.json`（2026-12-23 新建，未跟踪） | C0 已从「恒为 89」改为追加登记 |

### 1.2 `deploy.yml` 里的只读门禁：实测 **25 项**，不是 22

按 `.github/workflows/deploy.yml` 精确计数：

- `gate.py --id …` 包装的检查：**21 项**
- 直接调用 `python research/scripts/* --check`：**4 项**（consumption / archive / family count / docs index）
- 合计 **25 项**；另有若干 `test_*.py`、`tsc -b`、`npm test`、base path、provenance 检查，不计入门禁计数。

题面说「约 22 道」是近似口径；本方案 §七按实测 25 项**逐条**给出保留 / 合并 / 删除。

### 1.3 五套（实际七处）治理事实存储

题面说五套登记表；按「必须手工同步的事实存在哪里」拆开，仓库里实际有 **7 处**：

1. `AGENTS.md` §4 指针表（key → 文件 / 版本）+ §4.1 版本保留 + §5.1 允许消费 7 项
2. `research/current/POINTERS.json`（8 个 key）
3. 消费四件套：`consumption_manifest.json` + `consumption_registrations.json` + `consumption_baseline.json` + `consumption_legacy_allowlist.json`
4. `contracts/artifact_family_baseline.json`（78 族 / 222 文件）
5. `research/archive/MANIFEST.json` + 产物内/侧的 `superseded` / `frozen_reason` 标记
6. `docs/INDEX.md`（生成）+ `docs/index_baseline.json`（手工种子基线）
7. `check_derived_chain_v0_1.py` 的 `CHAIN` 注册表（14 产物 / 30+ 指纹）+ `deploy.yml` 的检查清单 + `refresh_downstream.py` 的 C0–C11 + `gate.py` 的严重度正则

> 这 7 处里，至少 5 处是在**重复表达同一组事实**：哪个产物是现行版、谁消费它、谁依赖谁、哪些是历史版本。

### 1.4 已现形的错配（实测片段）

- `market_snapshots/snapshots/MS-2026-10-23-01.json` 的 `candidates_source` 仍指向 SA `structural_analogy_explanations_v0_13.json`（`artifact_version: "0.13"`），而 `POINTERS.json` 现行指针已到 `v0_15`，产品因此落入 fail-closed 未解析 / 陈旧态。
- `research/current/market_snapshots` 下快照仍是 `DRAFT`；`index.json` 多份 `ARCHIVED`。
- `refresh_downstream.py` 注释明确记录：C0 曾要求「对象数 = 89」，2026-12-13 一轮为了守住 89 不得不做退役替换；现已改为登记制，但登记表本身又是新的一份手工表。
- `gate.py` 的 `ENV_PATTERNS` 含 `history_scan\.db`：任何失败输出只要提到该文件名就会被归为 `ENV_MISSING`（WARN、返回 0），**存在把真实内容错误吞成「假绿」的风险**。
- `research/current/` 与 `reports/` 共 **145 MB** 的 JSON 中，大量是同一族的旧版本（SA 71 份 / 49 MB、pattern_discovery 15 版 / 51 MB）。

---

## 二、七条失败模式的根因解剖

> 要求「每条在方案里有答案」；先分清**根因**，再谈机制。补丁式修补（例如再加一张表）会复制同一种病。

| # | 失败模式 | 直接原因 | 根因（结构） | 目标架构里的结构性答案 |
|---|---|---|---|---|
| 1 | 每升一版要改五处登记，漏一处 CI 红 | 指针 / 清单 / 基线 / 归档 / 文档各存一份「现行」 | 没有**唯一写入路径**；`current` 是散落在多文件里的手工事实 | 唯一权威是追加式账本；`current` 是账本上的别名事件，其余全部生成（§5.3、§5.6） |
| 2 | 冻结=锁字节，于是发明 `frozen_reason` / sidecar / `SUPERSEDED` / `FROZEN_VINTAGE_LOST` | 把「不可变」当成治理开关 | 不可变应当是**存储属性**；治理要表达的是「别名 + 可复现等级 + vintage」，不是逐文件逃生口 | 内容寻址存储天然不可变；冻结/降级只是 `ARTIFACT_PUBLISHED.reproducibility` 或 `ALIAS_SET`/`VINTAGE_REGISTERED` 的状态（§5.2、§5.9） |
| 3 | 规则与脚本各说一套（7 项 vs 37 项；1 个版本 vs 34 族多版本） | 宪法里**枚举事实** | 文档不是派生源，却承担了清单职责；脚本各自重算另一套 | 宪法只写语义不变量；所有清单由账本/源码生成；文档引用生成视图并受 G5 校验（§5.8） |
| 4 | 对象数钉死 89，加一必须退一 | 用常量表达「集合不变量」 | 把「对象集合」当成文件计数而非**有身份、有变更记录的实体集合** | 对象集合由领域登记表（追加式）表达；任何增删改名都有事件与原因；门禁校验「每个现行对象有登记」，不校验常数（§5.4、§5.5） |
| 5 | `history_scan.db` 被重建为 V2，V1 概念成员快照不可逆丢失；5 类产物与新库不一致 | 数据库路径不是版本身份；重建前未做不可变快照 | 数据没有 vintage 身份，产物不声明 vintage；门禁假设「当前库 = 产物所用库」 | vintage 一等实体 + 产物必绑 + 跨 vintage 显式状态 + 重建前快照协议（§5.9） |
| 6 | 快照绑 SA 0.13，产品消费 v0_14/0.15 → 只能 fail-closed 显示未解析 | 版本引用写死在快照里，兼容性靠产品代码比对 | 缺少「产物间依赖」的显式记录与生成式兼容性判定 | 快照是带 pinned inputs 的产物；账本计算 `stale_inputs` 并生成解析态；产品读生成态而非猜版本（§5.4、§5.7） |
| 7 | Windows CRLF 假红；本机无 python3 假红 | 门禁把环境问题与内容问题混成同一退出码，再靠正则猜 | 门禁没有显式状态模型；没有统一运行环境入口；EOL 无仓库级约束 | 统一运行器显式返回状态枚举；`SKIP_ENV` 仅本地、CI 必跑；`.gitattributes` 强制 LF + 发布工具拒绝 CRLF（§5.5） |

---

## 三、外部调研（含来源）

> 每条写清：**它解决什么机制问题 → 对应我们哪条痛点 → 我们采用什么 → 哪里不适用 / 明确不照搬**。详细来源见 §附录 B。

### 3.1 数据契约、变更感知与门禁分级 —— dbt

| 实践 | 机制要点 | 对应痛点 | 我们采用 | 不适用 / 不照搬 |
|---|---|---|---|---|
| [dbt model contracts](https://docs.getdbt.com/docs/mesh/govern/model-contracts) | 模型声明列/类型/约束；构建时校验，不符即失败；破坏性变更在 state 比较时暴露 | #3 规则与脚本各说一套；产物结构漂移 | 每个 `artifact_id` 一份 JSON Schema（`contracts/schemas/<id>.schema.json`），发布时与门禁时都校验；`additionalProperties: false` | ThreeC 不是 SQL 数仓；无 dbt 运行时；契约对象是 JSON 研究产物，不是表 |
| [dbt `state:modified` / `state` 选择器](https://docs.getdbt.com/reference/node-selection/methods) | 与上一版 manifest 比较，只选出变更节点及其下游 | #1 升版连锁；#5 下游未重算 | 账本天然保存每个版本的 inputs 与 sha；生成 `changed_since(alias)` 与影响集；门禁只重算/校验受影响或声明的产物 | 不引入 dbt manifest 文件；不做全量 SQL 解析；动态依赖来自**发布时实际读取的 inputs**，比静态解析更可信 |
| [dbt 测试 severity / `warn_if` / `error_if`](https://docs.getdbt.com/reference/resource-configs/severity) · [data tests](https://docs.getdbt.com/docs/build/data-tests) | 每条检查独立分级，失败可按阈值;失败行可落表查看 | #7 假红/真错混在一起；22 道同强度硬失败 | 门禁运行器每条检查带 `severity: blocking\|advisory` 与 `status` 枚举；**内容错误才阻断**；输出机器可读 JSON 并上传 | 三态 `PASS/WARN/ERROR` 不够表达「冻结/不可复现/缺环境」；我们扩成显式状态枚举（§5.5） |
| [dbt exposures](https://docs.getdbt.com/docs/build/exposures) | 下游消费者显式声明并进入血缘，可反查「谁在消费」 | #3 允许清单 7 项 vs 实际 37 项 | 消费关系由 `src/` 静态分析 + 生成访问层派生；不再手写白名单 | 手写 YAML exposures 一样会腐烂；我们让消费关系**从代码生成**，而不是再引入一份手工声明 |

### 3.2 内容寻址与数据版本化 —— DVC / lakeFS / Iceberg

| 实践 | 机制要点 | 对应痛点 | 我们采用 | 不适用 / 不照搬 |
|---|---|---|---|---|
| [DVC `.dvc` 文件](https://dvc.org/doc/user-guide/project-structure/dvc-files) · [`dvc add`](https://doc.dvc.org/command-reference/add) · [`dvc.yaml` / `dvc.lock`](https://dvc.org/doc/user-guide/project-structure/dvcyaml-files) | 指针（哈希）进 Git，内容进缓存；`dvc.lock` 固化每步输入输出哈希；`dvc checkout` 还原工作树 | #1 多文件登记；#2 字节锁定；#5 数据版本丢失 | **借思想不借工具**：产物以 `sha256` 命名/寻址；版本不可变；账本记录每个版本的输入哈希；工作树只物化现行版 | 不引入远程缓存 / 第二真相源；纯静态部署要求内容自包含、离线可构建；不把 1.7GB 数据库塞进 DVC |
| [lakeFS 分支 / 提交 / 合并 / 回滚 / hooks](https://docs.lakefs.io/concepts/internals/) · [glossary](https://docs.lakefs.io/dev/understand/glossary/) | 对对象存储做 Git 式零拷贝分支、原子 commit、merge、revert；hooks 在关键生命周期前校验 | #1 发布流程；#2 回滚；#3 门禁与发布耦合 | 借「**原子提交 + 可回滚指针 + 预合并钩子**」模型：发布 = 追加事件；晋级/回滚 = 别名事件；门禁是合并前钩子 | 没有对象存储与服务端；不引入 lakeFS 运行时；Git 本身就是代码/小 JSON 的提交存储 |
| [Iceberg snapshots / time travel / 分支与标签](https://iceberg.apache.org/spec/) · [branching](https://iceberg.apache.org/docs/latest/branching/) · [time travel 查询](https://iceberg.apache.org/docs/latest/spark-queries/) | 快照不可变，表元数据记录 snapshot-log 与父子谱系；可用版本/时间旅行；分支标签与回滚 | #5 vintage 身份；#6 版本错配；#1 可回滚 | 数据 vintage 显式建模（快照 ID + 父谱系 + 清单哈希）；别名/标签指向快照；`as_of` 查询语义写进契约 | ThreeC 不是湖仓，不能把 SQLite 直接变 Iceberg；不引入表格式依赖，只借「快照清单 + 谱系 + 标签」概念 |
| 跨版本失效（失败年份保留、不删旧版、今日成分不得重建历史） | 数据历史不可伪造 | #5 概念篮子丢失 | 旧 vintage 标 `LOST_IRREPRODUCIBLE` 并冻结；绝不拿今日成分重建 173 个 `CPT_*` | Iceberg 的 `expire_snapshots` 与「回滚删数据」式操作**不适用**；ThreeC 永不物理删除已发布字节 |

### 3.3 资产图与物化模型 —— Dagster / Prefect

| 实践 | 机制要点 | 对应痛点 | 我们采用 | 不适用 / 不照搬 |
|---|---|---|---|---|
| [Dagster software-defined assets](https://docs.dagster.io/concepts/assets/software-defined-assets) · [blog](https://dagster.io/blog/software-defined-assets) | 以「资产」为声明单位：AssetKey + 计算函数 + 上游资产；物化事件记录产出与依赖；血缘是第一等公民 | #6 快照依赖 SA；#1 版本关系；#3 清单重复 | 每个研究结论是 `artifact_id`；发布事件声明实际 inputs；依赖图由账本生成；「物化」= `ARTIFACT_PUBLISHED` | 不引入 Dagster daemon / 调度器 / Web 服务；纯静态、离线；我们不需要运行时编排，只需要**设计时声明 + 门禁校验** |
| [Prefect Assets（`@materialize` / 资产事件）](https://docs.prefect.io/v3/concepts/assets) · [Introducing Assets](https://www.prefect.io/blog/introducing-assets-from-task-to-materialize) | 以 flow/task 为中心；资产物化事件与引用事件可从任务图推断依赖 | #1 事件记录；#3 血缘 | 借「**物化事件 / 引用事件**」类型命名与事件模型；账本同时记录 publish 与 alias/reference 事件 | Prefect 本质仍是 run-centric，资产图能力晚于 Dagster；不引入 Prefect 服务或事件总线；不把研究脚本改成 tasks |

### 3.4 双时态、as-of 与追加式账本 —— Fowler / 事件溯源

| 实践 | 机制要点 | 对应痛点 | 我们采用 | 不适用 / 不照搬 |
|---|---|---|---|---|
| [Bitemporal History](https://martinfowler.com/articles/bitemporal-history.html) | 两条时间轴：事件真正发生的时间（valid time）与系统记录/知晓的时间（transaction/record time）；更正通过追加新记录，不覆盖旧记录 | #5 vintage 与 PIT；#2 只新增版本 | 产物元数据显式区分 `as_of`（事件/数据截止）与 `recorded_at`（记录/发布）；PIT 防火墙落到契约字段与门禁检查；修订只追加版本 | 不改 `research/schema/schema.sql`（结构冻结）；不在 SQLite 表上全量双时态化；在产物账本层实现，避免 B 级数据库迁移 |
| [Event Sourcing](https://martinfowler.com/eaaDev/EventSourcing.html) · [What do you mean by “Event-Driven”?](https://martinfowler.com/articles/201701-event-driven.html) | 状态变化存为事件序列；当前状态可重放事件重建；事件存储是主真相源 | #1 多源登记；#2 逃生口；#7 回滚 | **唯一权威 = `research/ledger/ledger.jsonl`**；所有查询视图（current / catalog / graph / archive / consumption）都是投影；回滚 = 追加补偿事件（`ALIAS_SET` 指回旧版） | 不需要 CQRS 框架、消息队列、服务或数据库；Git 中的 JSONL 已足够；不引入分布式一致性 |

### 3.5 可复现构建、内容寻址 —— Nix / Bazel

| 实践 | 机制要点 | 对应痛点 | 我们采用 | 不适用 / 不照搬 |
|---|---|---|---|---|
| [Nix 纯函数式构建](https://nixos.org/manual/nix/stable/)（derivation 由输入哈希标识；fixed-output derivation 校验输出哈希） | 构建结果身份由全部输入决定；输出可校验 | #5 不可复现；#1 版本可追 | 发布记录 `builder{script, sha256}` + `inputs[{artifact, version, sha256}]` + `params` 哈希；`reproducibility` 分三级；可复算产物由门禁重算比对 | Python/SQLite/数据源非 hermetic，不能宣称 Nix 级可复现；不引入 Nix 工具链。我们只采纳「**哈希全部输入 + 显式声明不可复现**」 |
| [Bazel action key / action cache / CAS](https://bazel.build/reference/glossary) · [remote caching](https://bazel.build/remote/caching) · [artifact-based builds](https://bazel.build/basics/artifact-based-builds) | action key 由命令、输入文件哈希等决定；输出存内容寻址仓库；命中即复用 | #1 下游重算；#2 不可变存储；#7 环境 | 借「action key 思想」：账本输入的 sha 组合决定产物是否可复用/是否 stale；内容按 sha 存；外部依赖（数据库）登记清单哈希 | 不引入 Bazel；不把 JSON 构建改成编译图；Bazel 的 hermetic 假设与「联网抓取历史资讯 / 本地大库」冲突 |

### 3.6 模型注册表与别名 —— MLflow

| 实践 | 机制要点 | 对应痛点 | 我们采用 | 不适用 / 不照搬 |
|---|---|---|---|---|
| [MLflow Model Registry](https://mlflow.org/docs/latest/model-registry/) · [workflow / aliases](https://mlflow.org/docs/latest/ml/model-registry/workflow/) | 版本不可变；Stage 已废弃，改用可变 alias（如 `champion`）指向某一版本；晋级/回滚就是移动别名 | #1 现行指针；#2 冻结/取代；#6 版本错配 | 产物版本不可变；别名 `current` / `candidate` / `legacy` 可变；晋级与回滚都是 `ALIAS_SET` 事件；产品只读生成后的别名解析结果 | 不引入 MLflow 服务；不用指标阈值自动晋级；ThreeC 的晋级是**语义评审**，只在账本留记录（`decided_by` / `reason`） |

### 3.7 静态分析基线（baseline / ratchet）

| 实践 | 机制要点 | 对应痛点 | 我们采用 | 不适用 / 不照搬 |
|---|---|---|---|---|
| [SonarQube「New Code」/ 参考分支](https://docs.sonarsource.com/sonarqube-server/latest/user-guide/clean-as-you-code/about-new-code/) | 与参考分支比较，只对新增代码追责；历史问题不阻断 | #3 历史存量债务导致门禁只能全红或全松 | 迁移期一次性基线（已入库账本的 `LEGACY_IMPORTED` + 存量冻结状态）；**新增**产物/消费/文档用 git diff 或账本序号判定，不再维护长期基线文件 | 不引入 Sonar；基线不能永久存在——每条存量例外带 `owner` / `reason` / `review_by`，到期复核（见下条） |
| [Ratcheting baseline（CVE Lite CLI）](https://owasp.github.io/cve-lite-cli/docs/ratcheting) | 只拦「超出基线的新问题」；每条基线可带原因与到期日 | #2 例外膨胀；#7 存量 vs 新增 | 遗留问题登记进账本事件并带到期日；到期未处理自动转 WARN/FAIL；新版本不得再新增同类例外 | 三方扫描器的规则不适用；我们把它用于**治理债务**而非漏洞 |

### 3.8 血缘 —— OpenLineage

| 实践 | 机制要点 | 对应痛点 | 我们采用 | 不适用 / 不照搬 |
|---|---|---|---|---|
| [OpenLineage Object Model](https://openlineage.io/docs/spec/object-model/) · [Facets](https://openlineage.io/docs/spec/facets/) | `Job / Run / Dataset` 核心对象；运行时 `RunEvent` 与设计时 `JobEvent`；facet 可扩展带 schemaURL | #6 推导链；#1 依赖图；#5 vintage 可声明 | 账本事件按此形状组织：`job` = builder 脚本哈希，`run` = publish 事件，`dataset` = artifact/vintage；facet = `confidence` / `pit` / `reproducibility`；生成 `graph.json` 供页面展开推导链 | 不接入 OpenLineage emitter / 后端服务；不传事件流；只借**对象模型与 facet 形状**，保持零运行时依赖 |

### 3.9 外部实践不支持、明确不做的四件事

1. **不引入任何服务或远端存储**：DVC remote / lakeFS / Iceberg / Dagster / Prefect / MLflow / OpenLineage backend 全部违反「纯静态、离线、无运行时网络」。
2. **不引入 hermetic 构建工具链**：Nix/Bazel 的成本远超收益，且无法覆盖联网采集与本地大库；只借「输入哈希」。
3. **不引入永久基线**：静态分析基线只用于迁移期存量债务，必须带原因和到期日；否则它就是第 6 套登记表。
4. **不让自动门禁替代语义判断**：晋级仍是人的决定；账本只负责把决定记清楚、可回滚。

---

## 四、从项目目标反推的必备属性

> 不是「少改文件」，而是用户要的三段体验 + 四条硬语义。每条属性都要能被验收，且要指出它治疗哪条痛点。

| 属性 | 含义（产品/工程可验证） | 服务的用户体验 | 对应痛点 | 验收信号 |
|---|---|---|---|---|
| **P1 结论可核（Verifiable）** | 每个展示结论关联到具体产物版本、输入、证据字段与口径；`UNKNOWN/INSUFFICIENT` 合法 | 点开结论能看到「凭什么」 | #3、#5、#6 | 100% 现行产物有 `claims`/`confidence` 块（缺省须显式 `NOT_APPLICABLE` + 理由）；页面能展开推导链 |
| **P2 可复现（Reproducible）** | 每个产物声明 `reproducibility`：可逐字节复算 / 仅契约与不变量 / 不可复现冻结；门禁按等级执行 | 知道哪些数字是「刚才重算过」的 | #2、#5、#7 | 对 `FULL` 产物重算一致；对不可复现产物核对 sha+结构并显式标注，绝不算 PASS |
| **P3 版本可追（Traceable）** | 身份 = 内容哈希；版本不可变；任何发布/晋级/回滚/冻结都是账本事件；别名历史可回放 | 「昨天看到的那个结论」永远找得到 | #1、#2、#4 | 任意页面展示的版本可反查到 ledger seq；回滚是一次别名事件 |
| **P4 数据 vintage 可声明（Vintage-aware）** | 读行情/大库的产物必须绑定 `vintage_id`；vintage 有清单哈希、覆盖、限制、可得性 | 知道结论基于哪一版数据、是否旧口径 | #5、#6 | 新产物缺 vintage → FAIL；跨 vintage 错配 → 显式状态；5 类旧产物标 `FROZEN_UNREPRODUCIBLE` |
| **P5 可信度可展示（Confidence-visible）** | 统一 `confidence` 块：n / 可比样本 / 分母定义 / 排除项 / 不确定性 / 三层口径 / 验证状态 / 限制 | 第一屏直接看到 n、年份、是否薄样本、是否冻结 | #3、#6、§3.1 | Product 只读生成的可信度投影；无「自行反推口径」；概率三层口径不混写 |
| **P6 演化成本低（One-place change）** | 升版只产生：新产物文件（不可变）+ 一条账本事件 + 重新生成视图；回滚只移动别名 | 研究迭代不被治理税拖住 | #1、#4 | 新增版本的手工登记文件数 = 0；一次命令完成发布/生成/校验 |
| **P7 规则与系统一致（Single source）** | 宪法只写语义不变量；所有清单/表/数量都是生成视图或可执行检查 | 不会出现「条文写 7 项、代码 37 项」 | #3、#4 | 文档中的清单由生成器产出或被 G5 校验；不写死对象数/版本号 |
| **P8 诚实默认（Honest states）** | `FAIL / FROZEN_UNREPRODUCIBLE / STALE_INPUT / SKIP_ENV / NOT_APPLICABLE` 五态显式；`PROVISIONAL ≠ VERIFIED` | 假绿与假红都消失 | #2、#5、#7 | 门禁输出结构化状态；无正则猜测；本地缺环境不阻断、CI 缺失必阻断 |

---

## 五、目标架构（可完全推翻现有体系）

### 5.1 总览

```
写入路径（唯一）                                     读取/消费路径
┌──────────────────────────────┐              ┌───────────────────────────────┐
│ research/governance/publish  │              │ research/registry/*.json      │
│  - 校验 schema / LF / hash   │  append      │  (current / catalog / graph / │
│  - 复制到 artifacts/<id>/<sha>│ ───────────▶ │   consumption / archive /     │
│  - 追加 ARTIFACT_PUBLISHED   │              │   vintages / provenance)      │
└──────────────────────────────┘              └──────────────┬────────────────┘
               │                                              │ generate
               ▼                                              ▼
  research/ledger/ledger.jsonl                    src/data/artifacts.generated.ts
  (唯一权威 · 追加 · 哈希链)                        Product 静态 import（零运行时依赖）
                                                              │
                                                              ▼
                                                 UI：结论 → 可信度条 → 推导链
```

### 5.2 产物身份与存储

**身份三层，永不混用：**

| 层 | 字段 | 规则 | 示例 |
|---|---|---|---|
| 语义族 | `artifact_id` | 稳定小写 slug，一个 = 一个可展示结论族；**不含版本号** | `kline_confirmation` |
| 不可变版本 | `version_id` = `sha256:<64位>` | 由产物**精确字节**计算；内容变了就是新版本，不可能覆盖 | `sha256:9f3a…` |
| 人类标签 | `label` | 账本内唯一、可读；仅用于沟通（`v0_6` / `1.2`），**不再靠文件名排序/glob 取最新** | `v0_5` |

**存储布局（目标态）：**

```
research/
  ledger/
    ledger.jsonl                 # 唯一权威（追加式，哈希链）
    SCHEMA.md                    # 事件类型说明（或引用 contracts/schemas/ledger_event.schema.json）
  artifacts/                     # 不可变内容仓库（物化现行版；按 sha 命名，无 v0_N 覆写）
    <artifact_id>/
      <sha256_16>.json
  archive/                       # 旧版本（按 hash 命名；ledger 记录原路径/label/取代关系）
    <artifact_id>/
      <sha256_16>.json
  registry/                      # 全部由生成器产出，禁止手改
    current.json                 # artifact_id → 现行版本、路径、sha、vintage、confidence、inputs、状态
    catalog.json                 # 所有版本（含历史）索引
    graph.json / graph.mmd       # 依赖与血缘图
    consumption.json             # 源码实际消费关系（生成）
    archive.json                 # 归档视图（替代 MANIFEST.json）
    vintages.json                # 数据 vintage 注册表
    provenance.json              # 部署/构建溯源投影
  governance/
    publish.py                   # 发布/晋级/回滚/登记 vintage（唯一写账本入口）
    build_registry.py            # 账本 → 所有生成视图 + Product 访问层
    run_gates.py                 # 统一门禁运行器
    checks/                      # 按类组织的检查模块（G0–G5）
contracts/
  schemas/
    ledger_event.schema.json
    artifact.schema.json
    confidence.schema.json
    vintage.schema.json
    <artifact_id>.schema.json    # 从既有契约迁移
src/data/
  artifacts.generated.ts         # 由 build_registry 生成：静态 import + 元数据
  artifacts.ts                   # 唯一对外入口（re-export 生成内容；禁止组件直连）
```

**规则：**

1. 产物 JSON **只存 payload**，不往已发布文件里补治理字段；版本元数据全在账本 publish 事件里（不修改字节 → 不破坏哈希链）。
2. `research/current/`、`research/research/reports/`、`exports/` 在目标态退出「手工目录」角色：迁移期保留原路径，账本记录 `path`；新版本进入 `research/artifacts/`。对外契约要求的固定路径（如 `exports/timeline_export_v1.json`）可作为**生成物化副本**存在，内容从内容仓库复制、sha 必须与账本一致。
3. 所有发布文件强制 LF；发布工具在计算 sha 前拒绝 CRLF。仓库加 `.gitattributes` 对研究/契约/文档文本强制 `eol=lf`。
4. 不删字节：旧版本进 `archive/`（或保留原路径），账本仍可解析；`catalog.json` 可查全部历史。

### 5.3 唯一登记表：追加式事件账本

**文件：** `research/ledger/ledger.jsonl`，每行一个 JSON 事件，`seq` 单调递增，`prev` 为上一行 sha256（篡改/乱序可检出；Git 提供第二层完整性）。

**核心事件类型（封闭集合，新增须走决定记录）：**

```json
{"seq": 412, "prev": "sha256:…", "ts": "2026-12-23T10:00:00Z", "type": "ARTIFACT_PUBLISHED",
 "actor": "user:owner",
 "artifact_id": "kline_confirmation", "label": "v0_6",
 "version_id": "sha256:9f3a…", "sha256": "9f3a…",
 "path": "research/artifacts/kline_confirmation/9f3a….json",
 "schema": "contracts/schemas/kline_confirmation.schema.json",
 "builder": {"script": "research/scripts/build_kline_confirmation_v0_6.py", "sha256": "…"},
 "params": {"hash": "…", "args": "…"},
 "inputs": [
   {"artifact_id": "timeline_export", "label": "1.3", "sha256": "…", "role": "source"},
   {"vintage": "HS-2026-12-11", "role": "market_data"}
 ],
 "data_vintage": "HS-2026-12-11",
 "reproducibility": "FULL",
 "verification": "VERIFIED",
 "claims": [{"id": "kline:C-2024-HIEQ-HUMANOID-MASS", "layer": "HISTORICAL_DESCRIPTION", "evidence_refs": ["…"], "confidence_key": "…"}],
 "confidence": {"layer": "HISTORICAL_DESCRIPTION", "n": 68, "comparable_n": 68, "denominator": "…", "exclusions": [], "uncertainty": null, "limitations": []},
 "supersedes": null}
```

```json
{"seq": 415, "type": "ALIAS_SET", "alias": "current",
 "artifact_id": "structural_analogy_explanations", "label": "v0_15",
 "previous": "v0_14", "decided_by": "user", "decided_at": "2026-12-23",
 "reason": "规则未变；对象集 68 + 21；组合 623", "gate_run": "…"}
```

```json
{"seq": 5, "type": "VINTAGE_REGISTERED", "vintage_id": "HS-2026-12-11",
 "source": "research/database/history_scan.db",
 "content": {"manifest_sha256": "…", "bytes": 1700000000, "as_of": "YYYY-MM-DD",
             "series_counts": {"index": 4, "industry_board": 218, "concept_basket": 0, "stock": 5582}},
 "availability": "LOCAL_ONLY", "schema_version": "…",
 "limitations": ["concept baskets not rebuilt"], "recorded_at": "2026-12-23"}
```

**其他事件：** `LEGACY_IMPORTED`（迁移种子，一次性把存量产物按当前 sha 登记，不改字节）、`ARTIFACT_FROZEN`（显式冻结/解冻，带理由与复核日）、`CONSUMPTION_EXCEPTION`（仅迁移期，带 `expires_on`）、`VINTAGE_LOST`（V1 类不可逆丢失）、`SUPERSEDED_BY`（可选，表达取代关系；也可只靠别名历史）。

**唯一写入入口：** `publish.py`；它负责校验 schema、强制 LF、复制到内容仓库、追加事件（先写临时文件再原子追加；并发用文件锁）。**任何脚本不得直接写 `research/registry/` 或手改账本**；生成器只读账本写视图。

**权威重定义：**

- 唯一权威 = 账本。`current` 别名 = 当前版本；没有「按文件名取最大」。
- `AGENTS.md` §4 只写语义不变量 + 指向 `research/registry/current.json` 的说明；不再内嵌版本表。
- `POINTERS.json` 在切轨后删除或降级为生成物的兼容软链（内容由 `build_registry` 从账本生成，禁止手改）。

### 5.4 依赖图与血缘

- **边在发布时产生**：`ARTIFACT_PUBLISHED.inputs` 记录 builder 实际读取的每个上游 `artifact_id + sha256`（以及 `vintage`、构建脚本 sha、参数哈希）。这比 `CHAIN` 手工声明的「声明 vs 实际」更可靠：它记录的是**实际读取**。
- **生成图**：`registry/graph.json`（节点 = artifact/version/vintage；边 = `INPUT` / `USED_VINTAGE` / `SUPERSEDED_BY`），并提供 `graph.mmd` 方便人看。OpenLineage 形状：`job`（脚本）、`run`（事件）、`dataset`（产物/vintage）、`facets`（confidence / pit / reproducibility）。
- **两类依赖语义**：
  - `pin`（默认）：下游记录它实际用的上游版本；上游推进不自动使下游失效，但生成 `stale_inputs`（下游 pinned sha ≠ 上游 current sha）供页面展示。
  - `track: current`：下游声明跟随现行版；一旦上游 `current` 移动，门禁标 `STALE_INPUT`（阻断或按到期日 advisory）。
- **关系不变量由账本校验，不再硬编码**：
  - 每个 `current` 解析到存在的版本文件且 sha 一致；
  - 每个 `inputs[].sha256` 能在账本中找到对应发布记录（或为同次构建的代码/数据哈希）；
  - 依赖无环（按 seq 偏序检查）；
  - 禁止同一 `artifact_id` 同时有两个 `current`；禁止无账本记录的产物文件出现在 `research/artifacts/`；
  - 快照/投影类产物的 `inputs` 记录其 pin 的 SA 版本 → 账本直接算出 `stale_inputs`，产品读 `registry/current.json` 里的 `resolution.state = SNAPSHOT_STALE`，不再靠组件里写死版本比对。

### 5.5 门禁模型

**一个运行器：** `research/governance/run_gates.py`。每个检查是一个模块/函数，**显式返回状态**，不再靠解析 stderr 正则猜类型。

**状态枚举（封闭）：**

| 状态 | 含义 | 是否阻断 |
|---|---|---|
| `PASS` | 检查通过 | 否 |
| `FAIL` | 产物/登记/契约确实错误 | **是** |
| `FROZEN_UNREPRODUCIBLE` | 产物绑定不可复现 vintage，已核对 sha + 结构；**未重算** | 否（但**不是 PASS**，计入 provenance 与 UI） |
| `STALE_INPUT` | 上游现行版已推进，下游记录的是旧版 | `track:current` 是；pinned 仅 advisory |
| `NOT_APPLICABLE` | 条件不成立（如无真实使用记录） | 否（不得显示为 PASS） |
| `SKIP_ENV` | 本地缺解释器/大库/依赖；CI 必跑，CI 出现即 FAIL | 本地否 / CI 是 |

**门禁分类（按「检查什么」而不是「按哪个脚本」）：**

| 类 | 检查内容 | 替代的旧机制 |
|---|---|---|
| **G0 契约与结构** | JSON Schema、闭合枚举、禁用措辞、必需字段（含 `confidence`）、LF 校验、schema 版本 | `validate_timeline_export` / `validate_market_snapshot` / `validate_db` / 各脚本里的结构断言 |
| **G1 登记与血缘完整性** | 账本哈希链、别名解析、文件存在、sha 一致、inputs 存在、无环、无未登记产物、生产消费边界（G4 也可归此但独立） | `POINTERS` C11、`check_derived_chain`、`build_archive_manifest`、`family_version_count` |
| **G2 可复现性与 vintage** | `FULL` → 在正确 vintage 上重算并比对；`STRUCTURE_ONLY` → 契约+不变量+sha；`FROZEN_UNREPRODUCIBLE` → 绑定检查 + 显式状态；vintage 注册/覆盖/限制匹配 | `refresh_downstream` C8、各 `--check` 的重算部分、五道红门 |
| **G3 领域不变量与 PIT** | 现有的语义检查：分母/Wilson/三层口径、PIT 防火墙、K 线五状态、提前观察边界、对象变动登记、入池/退出治理、真实使用协议 | 现有各 `validate_*` / `build_* --check` 的断言 + `test_*.py` |
| **G4 Product 消费边界** | 扫描 `src/` AST；只允许 `src/data/artifacts.ts`（或生成文件）直连；`__tests__` 单独规则；不得出现 `latest` glob/写死版本号；生成物与账本一致 | `audit_consumption_refs` + consumption 四件套 + `resolve_sa_artifact.py` |
| **G5 文档与索引** | front-matter、`docs/INDEX.md` 最新、新增文档规则、文档中引用的版本/清单与账本一致 | `build_docs_index` + `index_baseline` + 文档漂移检查 |

**运行策略：**

- 输出单一 `gates.json`（每条含 `id, class, artifact, status, severity, detail, env_requirements, duration_ms`），CI 上传 artifact，Actions Summary 打印表。
- 退出码只由策略计算：任一 `blocking` 检查为 `FAIL`（或 CI 中 `SKIP_ENV`）→ 1；`FROZEN_UNREPRODUCIBLE`/`NOT_APPLICABLE`/advisory 不阻断，但**汇总里单列**。
- **CI 权威**：本地 Windows 缺 python / CRLF 经 `.gitattributes` 与运行器预检消除；本地 `SKIP_ENV` 不阻断，但 CI 必须真正执行同一检查。
- 不再需要 `gate.py` 的正则分类；环境缺失由运行器预检（`shutil.which`, `import` 探测）显式返回。
- 每条检查注册在其检查模块头部（id/class/所属 artifact/severity/env_requirements）；CI 不维护第二份检查清单。

### 5.6 发布与回滚

**发布流程（一次命令）：**

```text
build script --write → research/governance/publish.py \
  --artifact <id> --label <vX> --file <out.json> \
  --inputs <artifact@label | vintage_id> ... \
  --reproducibility FULL|STRUCTURE_ONLY|IRREPRODUCIBLE_FROZEN \
  --verification ... --confidence-file <...> --claims <...>
```

`publish` 内部：schema 校验 → 强制 LF → 计算 sha → 内容移动到 `research/artifacts/<id>/<sha16>.json` → 追加 `ARTIFACT_PUBLISHED` →（可选）写 `ALIAS_SET candidate`。随后 `build_registry.py` 生成全部视图与 `src/data/artifacts.generated.ts`。

**晋级 / 回滚：**

- 晋级 = 追加 `ALIAS_SET alias=current`（记录 `decided_by`、`reason`、`gate_run`）。`candidate` 别名用于先影子消费/预览。
- 回滚 = 追加 `ALIAS_SET alias=current label=<旧版>`（不重写历史）；重新生成并部署即可，**秒级且可审计**。
- 财产不可变：旧版文件永不改写、永不删除；`SUPERSEDED` 不是文件内标记，而是别名历史的事实。
- 部署 provenance：`registry/provenance.json` 由账本生成（各现行版本、sha、vintage、reproducibility、构建脚本、gate 结果摘要）；Actions Summary 与页面页脚直接读它，不再写死 `SA_ARTIFACT` 路径或用 `resolve_sa_artifact.py` 反推。

**快照与版本错配：**

- 快照是产物，`inputs` 钉住当时的 SA 版本；账本计算与现行版的偏差并在 `registry/current.json` 输出 `resolution: {state: SNAPSHOT_STALE, snapshot_version, current_version}`。
- 处理有两种合法路径：① 重签新快照（新版本 + 新 inputs + 晋级）；② 保留旧快照并让 UI 显示明确的陈旧态。由研究决定，不由组件 fail-closed 猜测。

### 5.7 Product 消费边界与可信度展示

**消费边界（结构性强制，不靠登记表）：**

1. `src/data/artifacts.generated.ts` 由 `build_registry` 生成：静态 import 每个现行版本的精确路径（`research/artifacts/<id>/<sha>.json` 或迁移期原路径），并导出 `ARTIFACT_META`（版本、sha、vintage、reproducibility、confidence、resolution）。
2. `src/data/artifacts.ts` 是唯一人工/组件可用入口，重新导出生成内容与类型；Provider/组件只能从这里拿。
3. 禁止直连：通过 ESLint `no-restricted-imports`（禁止 `**/research/**`、`**/exports/**`，生成文件与 `__tests__` 豁免）+ G4 静态扫描双保险；**不再需要 `consumption_baseline/registrations/allowlist`**——违反是代码错误，不是要登记的例外。测试直读由扫描自动列出（生成视图），不手写。
4. 产品运行时：仍纯静态、无网络、无 LLM；版本解析在构建期完成，运行时零计算。
5. 晋级只改别名：产品构建从账本生成 import，组件代码不需要改路径/版本号。

**可信度展示（直接服务「看到结论 → 看到可信度 → 推导链」）：**

- 账本 publish 事件携带（或迁移种子从现有字段提取）统一的 `confidence` 块；缺省必须写 `NOT_APPLICABLE` + 原因，不许留空。
- `registry/current.json` 投影 `display`（纯展示标签），例如：

```json
"display": {
  "trust_label": "旧口径冻结 · 概念成分已丢失",
  "reproducibility_label": "不可逐字节复算（已登记）",
  "vintage_label": "HS-LEGACY-2026-12-03",
  "sample_label": "n=12 个可比较年份（另 3 年不可比）",
  "layer_label": "历史统计描述（非预测）",
  "uncertainty_label": "95% Wilson [0.11, 0.52]",
  "chain_ref": "registry/graph.json#/artifacts/pattern_discovery/v0_15"
}
```

- 月份轴机会地图 / 窗口下钻 / Campaign 详情：结论旁显示 **n + 年份摊开 + 口径层 + vintage + 可信度/复现等级**；点击展开推导链（inputs → 上游产物版本 → vintage → 源数据/证据）。「薄样本」（`n ≤ 2`）继续只写「仅出现过」，不因新架构放松。
- 三层概率口径继续分开标注：① 历史统计描述、② 经验基准概率（未校准）、③ 已验证预测模型（目前没有）；架构上 `confidence.layer` 是闭合枚举，缺省 `NOT_APPLICABLE`，防止文案混层。
- 版本错配/冻结：用生成的 `resolution` / `trust_label` 展示，不显示成「未解析」黑洞。

### 5.8 文档与索引

- `docs/INDEX.md` 继续**生成**（front-matter 为源），但 `docs/index_baseline.json` 删除：历史文档保留 `unclassified` 即可；「新增文档必须有 front-matter」用 **git diff（新增文件）** 判定，不再维护一份手工基线。
- 目录分层（目标态，迁移后分批移动）：
  - `docs/current/`：少量现行说明（front-matter 必填 `status: current`、`owner`、`date`、`supersedes`、`artifact_refs`）；
  - `docs/decisions/`：ADR（一个决定一个文件，`superseded_by` 不改旧文）；
  - `docs/history/`：历史叙事/审计归档（只读，不强制 front-matter）。
- `docs/PROJECT_STATE.md`（当前 3,777 行）拆成：
  - 一页**生成式状态摘要**（现行别名、vintage 状态、冻结清单、门禁摘要 → 由 `build_registry` 生成到 `docs/STATUS.generated.md` 或块）；
  - 短叙事「现在是什么状态 / 下一步」；
  - 其余逐年记录移入 `docs/history/`，不再作为事实源。
- 文档里不写死版本表/对象数/消费清单；需要表格的地方引用生成视图或被 G5 校验（例如文中提到 artifact 版本必须与账本 `current` 一致）。

### 5.9 数据 vintage 与不可复现产物的处置

**vintage 是一等实体**（`VINTAGE_REGISTERED` 事件 + `registry/vintages.json` 视图），必填字段：

| 字段 | 说明 |
|---|---|
| `vintage_id` | 稳定 ID，如 `HS-LEGACY-2026-12-03` / `HS-2026-12-11` |
| `source` | 数据库路径或源快照路径 |
| `content` | `manifest_sha256`（整库或表级/序列级清单哈希）、`bytes`、`as_of`、`series_counts` 分 kind |
| `schema_version` | 结构版本 |
| `availability` | `LOCAL_PRESENT` / `SNAPSHOT_RESTORABLE` / `LOST_IRREPRODUCIBLE` |
| `limitations` | 已知口径限制（如概念篮子成分前视、概念缺失） |
| `retention` | 快照存放位置、恢复方式、是否需要备份 |

**产物绑定规则：**

1. 新产物发布必须给 `data_vintage`（或 `no_market_data` + 原因）；缺失/未登记 → 发布拒绝 + 门禁 FAIL。
2. 门禁解析产物绑定：
   - 绑定 vintage 与当前可用 vintage 一致 → 进入 G2 严格重算；
   - 绑定 vintage 标记 `LOST_IRREPRODUCIBLE` → 只跑结构/不变量（G0/G3），返回 `FROZEN_UNREPRODUCIBLE`（非 PASS、非 FAIL），并核对已存 sha；
   - 绑定与当前库不一致但该 vintage 可恢复 → 自动切/提示使用绑定 vintage；不可得 → `STALE_INPUT`/`VINTAGE_MISMATCH` 按策略处理，绝不用当前库当裁判。
3. **五类受影响产物（路径 C）**：`pattern_discovery` / `candidate_ledger` / `historical_replay` / `new_theme_radar` / `theme_discovery` 在种子里绑定 V1 → `LOST_IRREPRODUCIBLE` + `FROZEN_UNREPRODUCIBLE`；不重算、不就地改字节；UI 显示旧口径与概念成分丢失。新库 V2 的行业-only 研究应**另立 `artifact_id`**（不要新增 `pattern_discovery_v0_16.json` 触发 latest 语义），显式声明 `scope=INDUSTRY_BOARD_ONLY`、`concept_basket_policy=ABSENT`。
4. **禁止**：用今日成分重建 `CPT_*` 伪造历史序列；在旧产物上补 `data_vintage` 字段破坏 sha 链；在 V2 上直接 `--write` 旧账本追加形成日志。
5. **未来防复发**：
   - 重建/替换 `history_scan.db` 前，先按 `vintage_id` 生成清单哈希与便携快照（按年/分页 `.csv.gz` + `MANIFEST.json`，类似现有 `research/data/market/snapshot/` 模式；如体积超 Git 限制，则登记为 `LOCAL_ONLY` + 明确备份责任，门禁不假装可复现）；
   - 构建脚本接受 `--vintage <path|id>`，产物由 `publish` 强制写 `data_vintage`；
   - `vintages.json` 记录父子/谱系，`candidate_ledger` 形成日志只追加、不跨 vintage 混写。

---

## 六、迁移路线（影子模式优先）

> 原则：**先让账本与旧体系并行跑并把差异暴露出来，再切轨；每阶段可独立回退；已发布字节永不改**。  
> 人日为粗估，单人熟悉仓库前提。

### 阶段 0 · 种子账本（只读扫描 + 影子生成）

- 写 `research/governance/seed_ledger.py`：扫描 `research/current/`、`reports/`、`exports/`、`archive/`、现有五套登记表，按当前 sha 生成 `LEGACY_IMPORTED` + `ARTIFACT_PUBLISHED`（`reproducibility` 按现状推断）+ 别名（`current` 取自 POINTERS/产品 import 事实；`legacy` 取自 archive/allowlist）+ `VINTAGE_REGISTERED`（V1 LOST / V2 LOCAL）。
- 生成影子视图到 `research/registry/shadow/`，与现有 `POINTERS` / `consumption_manifest` / `family_baseline` / `archive MANIFEST` / `docs/INDEX` 逐项对账，产出差异报告。
- **不改任何 CI、不改任何既有文件字节**。
- 验收：37 个产品产物全部有 seed；78 族 / 222 文件全部可追溯；差异列表可解释（每个差异要么是旧表缺陷、要么是 seed 规则缺陷）。  
- 回退：删除新增目录。  
- 约 3–4 人日。可与「vintage 盘点」「schema 草案」并行。

### 阶段 1 · 工具与影子门禁

- 实现 `publish.py`、`build_registry.py`、`run_gates.py`（先落 G0/G1/G4/G5 与少量 G2 试点）；`build_registry` 生成 `current.json`、`graph.json`、`consumption.json`、`artifacts.generated.ts`（尚未接入产品）。
- CI **并行**跑旧门禁 + 新运行器（新结果只报告、不阻断）；用故障夹具对比两者：CRLF、缺环境、哈希漂移、双版本消费、冻结 vintage、缺失契约。
- 验收：生成器幂等（连续两次输出逐字节一致）；同一输入新旧门禁结论映射一致（允许显式标注旧门禁缺陷）；`artifacts.generated.ts` 类型检查通过；影子阶段零产品影响。  
- 回退：关闭 CI 新步骤 / 删除生成物。  
- 约 6–8 人日。需要阶段 0 的 seed 格式冻结。

### 阶段 2 · 切轨：单一指针 + 消费边界 + 可信度首屏

- 切 CI 为运行时新门禁阻断；`POINTERS.json` 降级为生成视图（或删除）；`consumption_*` 四件套与 `family_baseline` 停止写入并归档；`src/data/artifacts.ts` 改读生成文件；ESLint 禁直连生效；`resolve_sa_artifact.py` 与相关校验改为读账本。
- **Product 最小切片并行推进**：生成 `confidence/display` 投影；月份轴地图 / 窗口 / Campaign 详情显示 n、年份、口径层、vintage、复现等级、推导链入口。
- 验收：
  - 在沙盒分支做一次真实升版：只新增产物文件 + 1 次 publish + 生成器 → CI 全绿，**手改登记表 0 处**；
  - 回滚演练：追加一个 `ALIAS_SET current 旧版` 事件 → 重新构建 → 页面回到旧版且 provenance 可查；
  - Product 测试全绿，无直连 import；页面可见可信度条与版本号。
- 回退：切回旧 workflow + 旧 `artifacts.ts`（旧文件未删）；账本只是影子/新文件，不影响旧体系。  
- 约 4–6 人日（含产品可信度条 2–3 人日）。依赖阶段 1 的生成格式冻结。

### 阶段 3 · vintage 与不可复现状态落地

- 注册 V1/V2 与五类绑定；五个检查脚本加 vintage 分支；G2 输出 `FROZEN_UNREPRODUCIBLE`；新产物缺 vintage 阻断；UI 显示旧口径/冻结徽章。
- 验收：五道红门不再以「内容错误」变红，而是显式冻结状态且结构/不变量检查照常执行；新产物缺 vintage 发布失败；V1/V2 不混用；页面可见「旧口径冻结 · 不可逐字节复算」。  
- 回退：vintage 分支兼容开关 + 旧门禁脚本保留在 Git 历史；产物字节未动。  
- 约 3–5 人日。可与阶段 0 盘点并行准备。

### 阶段 4 · 清理与文档收口

- 删除被替代的治理脚本/CI 步骤/登记表（§七）；旧版本文件迁入 `archive/<artifact_id>/<sha16>.json`；docs 分层与 PROJECT_STATE 拆分；`docs/INDEX.md` 继续生成。
- 验收：仓库无手写现行版本表；无 `latest` glob；`grep` 无组件直连；活跃文档数量收敛、front-matter 全覆盖；旧文件可经账本 sha 恢复。  
- 回退：旧文件在 Git 历史 + 账本有 hash；按需恢复；删除仅针对治理壳，不删研究语义脚本与产物字节。  
- 约 3–4 人日（文档迁移另 2–3 人日）。

### 并行关系

| 可以并行 | 必须先做 |
|---|---|
| vintage 盘点 / V1-V2 登记草案与阶段 0–1 并行 | 阶段 0（seed 完整）→ 阶段 1（格式冻结）→ 阶段 2（切轨） |
| Product 可信度条在 `current.json` 字段冻结后即开工 | 消费边界切轨必须在访问层生成后 |
| docs 分层/清理与阶段 3 并行 | 删除旧门禁必须在阶段 2 新门禁稳定通过至少一个发布周期后 |
| 五类产物 vintage 分支彼此独立 | 五类冻结绑定须在阶段 3 统一登记，不能各自为政 |

---

## 七、删除清单

### 7.1 现有 25 道只读门禁逐条处置

> 说明：**「保留语义」不等于保留旧脚本壳**——语义检查进入统一运行器的 G 类检查模块；下面「合并」指旧独立步骤取消、语义并入新检查；「删除」指该检查本身是重复/错误机制，不再保留。

| # | 现有门禁（`deploy.yml` / `gate.py`） | 处置 | 目标 | 理由 |
|---|---|---|---|---|
| 1 | `audit_consumption_refs.py --check` | **合并** | G4 | 保留 AST 扫描能力；删掉 registry/baseline/allowlist 的手工同步职责 |
| 2 | `build_archive_manifest_v0_1.py --check` | **删除** | G1 生成 `registry/archive.json` | 归档在内容寻址下天然可校验；不再维护第二份 MANIFEST |
| 3 | `check_family_version_count.py --check` | **删除** | 账本「一 artifact 一 current」 | 该门禁是为「多版本并存」打的补丁；新身份模型下同族多现行不存在；存储按 sha 分目录 |
| 4 | `build_docs_index_v0_1.py --check` | **合并** | G5 | 保留生成索引；删 `index_baseline.json`，新增判定改用 git diff |
| 5 | `restore_market_data_check`（`restore_market_data.py`） | **保留（移位）** | 数据准备 + `vintages.json` 哈希校验 | 不是内容门禁，是 CI 环境/数据恢复；失败仍必阻断，但归环境/数据层 |
| 6 | `theme_market_performance` + 契约测试 | **合并** | G0/G3（artifact=`theme_market_performance`） | 语义检查保留；测试归 G3 套件，不再单独步骤 |
| 7 | `participant_evidence` + 不变量测试 | **合并** | G0/G3 | 同上（参与标的证据维度、禁用字段等保留） |
| 8 | `market_limit_up_audit` + ST 规则测试 | **合并** | G0/G3 | 原始/复权双口径、ST 规则不变量保留 |
| 9 | `historical_market_roles` + PIT 不变量 | **合并** | G3（PIT 归此）+ G0 | PIT 全路径封口保留；去掉「每个脚本各写一套 --check」 |
| 10 | `forward_observation` --check | **合并** | G0/G2（依赖 vintage） | 前瞻/当前观察校验保留，绑定 vintage |
| 11 | `seasonal_patterns_v0_5` --check | **合并** | G2/G3（vintage-aware） | 结构/协议/OOS 不变量保留；跨 vintage 走冻结状态 |
| 12 | `pattern_summary` --check | **合并** | G1/G0 | 摘要对上游 sha 的核对由账本 inputs 自动校验 |
| 13 | `test_discover_seasonal_patterns_v0_5.py` | **合并** | G3 测试套件 | 作为领域不变量测试保留，统一由运行器调度 |
| 14 | `candidate_ledger_v0_2` --check + 测试 | **保留（拆分）** | 形成稳定性 → G3；结算 → G2 | append-only 形成日志是高价值不变量；结算依赖 vintage，须显式区分 |
| 15 | `new_theme_radar` --check + 测试 | **合并** | G0/G2（vintage-aware） | 事件/URL/关联依据/原文哈希等语义检查保留 |
| 16 | `theme_discovery` --check | **合并** | G0/G2/G3 | 互斥计数、事件 URL、缺口原因、禁用措辞保留；概念映射在 V2 标不可用 |
| 17 | `validate_db` | **合并** | G0 源数据契约 | 数据库结构/证据门槛检查保留 |
| 18 | `validate_timeline_export` | **合并** | G0（artifact=`timeline_export` schema） | 导出契约由 JSON Schema 单源校验 |
| 19 | `validate_market_snapshot` | **合并** | G0 + 账本 inputs 兼容性 | 快照自身结构保留；SA 版本错配由生成 `resolution` 表达 |
| 20 | `validate_historical_research_intake --check` | **合并** | G0 源/证据契约 | 保留 intake 证据门槛，不再占独立门禁 |
| 21 | `refresh_downstream --check`（C0–C11） | **拆分合并** | 见下 | 大monolith：C0 对象登记 → G3；C1 规则覆盖 → G3；C2/C3 SA 硬编码版本引用 → **删除**（生成访问层取代）；C4 themeColors 根主题 → G3；C5 lifecycle 覆盖 → G3；C6 export 版本接受处 → G0 schema；C7 两份契约副本 → **删除**（单源生成）；C8 DB↔export 同步 → G2；C9 年度综述覆盖 → G3；C10 覆盖 → G3；C11 POINTERS 一致性 → **删除**（G1 取代） |
| 22 | `check_derived_chain_v0_1 --check` | **删除** | 账本 inputs + G1 | `CHAIN` 手写注册表与「声明 vs 实际」是版本族手工同步的产物；发布时记录实际 inputs 后可自动推导 |
| 23 | `check_real_use_protocol_v0_1 --check` | **保留（改状态）** | G3；无记录 → `NOT_APPLICABLE` | 事前判定规则指纹仍重要；但「没记录」不再静默 PASS |
| 24 | `admit_new_themes_v0_1 --check` | **保留** | G3 领域治理 | 入池机器判 / 退出人工批是长期语义，保留 |
| 25 | `build_historical_info_events_v0_1 --check` | **合并** | G0/G1（源快照契约/指纹） | 页级指纹/覆盖守恒保留；上游指纹由账本 inputs 核对 |
| 26 | `build_historical_replay_v0_3 --check` | **合并** | G3 不变量 + G2 vintage 状态 | 形状/语义/PIT/三层口径保留；行情重算在 V1 丢失后显式冻结 |
| 附 | `resolve_sa_artifact.py`（provenance 步骤） | **删除** | 账本 `current` 生成 provenance | 用「导入即权威 + 扫目录取最大」反推现行版，正是错配根源 |
| 附 | `gate.py` 的 `--summarize` / 正则分类 | **删除** | 运行器显式状态 + JSON | 正则猜测会把真正内容错误吞成 ENV WARN（见 §1.4） |

> **保留的语义不能丢**：所有 PIT、分母、Wilson、禁用措辞、K 线五状态、提前观察边界、真实使用协议、主题池治理、对象变动登记，都进入 G3/G0，只是不再以 25 个独立脚本门的形式存在。迁移后「检查项数量」可能看似减少，但**语义检查覆盖率必须不低于今天**，由 G3 套件用例清单对账保证。

### 7.2 五套（七处）登记表如何合并成一份

| 现有存储 | 处置 | 目标形态 |
|---|---|---|
| `AGENTS.md` §4 版本表 / §4.1 / §5.1 清单 | **改写为语义不变量 + 指向生成视图**；不再枚举版本/消费项 | 文档层引用 `registry/current.json` / `registry/consumption.json`；表由生成器产出或删除 |
| `research/current/POINTERS.json` | **降级为生成的兼容视图**（切轨后删除） | `registry/current.json`（账本投影）；别名由 `ALIAS_SET` 事件改变 |
| `consumption_manifest.json` | **降级为生成视图** | `registry/consumption.json`（AST 扫描 + 生成访问层派生） |
| `consumption_registrations.json` | **删除** | 新直连由 ESLint/G4 结构性禁止；迁移期例外以 `CONSUMPTION_EXCEPTION` 事件记入账本（带到期日） |
| `consumption_baseline.json` | **删除** | 新增/存量由 git diff + 账本 seed 区分；不维护长期基线 |
| `consumption_legacy_allowlist.json` | **删除** | 双版本消费事实 → `LEGACY_IMPORTED`/`LEGACY_CONSUMPTION` 种子事件；目标架构中生成访问层不可能同时 import 两版 |
| `artifact_family_baseline.json` | **删除** | 账本 `catalog.json` 可查全版本；「一 artifact 一 current」由账本约束，不再靠计数基线 |
| `research/archive/MANIFEST.json` + 产物内 `superseded` / `frozen_reason` 标记 | **降级为生成视图 + 账本事件** | `registry/archive.json` 由账本生成；冻结/取代是 `ALIAS_SET` / `ARTIFACT_FROZEN` / `SUPERSEDED_BY` 事件，不写回已发布字节 |
| `docs/INDEX.md` | **保留（生成视图）** | 继续由 front-matter 生成；索引是派生不是权威 |
| `docs/index_baseline.json` | **删除** | 存量文档标 `unclassified`；新增判定用 git diff |
| `check_derived_chain` 的 `CHAIN` | **删除** | `registry/graph.json` 从发布 inputs 生成；不再手工声明依赖 |
| `deploy.yml` 的逐检查步骤清单 | **合并为一份运行器配置/检查注册** | `research/governance/checks/` 模块自声明；CI 只调 `run_gates.py` |
| `contracts/object_change_registry.json` | **保留** | 这是研究对象域的追加式领域登记（不是治理登记表）；作为领域工件被账本引用/校验；不在本次合并范围 |

**合并后唯一权威：`research/ledger/ledger.jsonl`。** 其余全部是生成视图或领域数据。

---

## 八、不要动什么（硬边界）

以下为本方案**明确不触碰**的内容；任何迁移阶段都不得以「重构」为名改动：

1. **研究逻辑与口径**：统计方法、阈值、分母定义、排除规则、OOS/walk-forward 协议、Wilson 计算、SA 规则集、生命周期判定、K 线五状态、提前观察边界、真实使用协议、主题池入池/退出判据、驱动归因等。只改「产物怎么被登记/发布/校验/展示」，不改「怎么算出结论」。
2. **语义不变量**：`Source ≠ Evidence ≠ Rule ≠ Historical Fact ≠ Verification ≠ Prediction`；不编造；`UNKNOWN / NOT_AVAILABLE / INSUFFICIENT` 合法；`PROVISIONAL ≠ VERIFIED`；失败年份保留；Research Candidate 不自动成为 Campaign；Theme/Name 相似 ≠ Structural Correspondence；Point-in-Time / Temporal Firewall；§3.1 概率三层口径与七要素。
3. **已发布结论的字节**：现有 `research/current/`、`research/research/reports/`、`exports/`、归档文件**逐字节保留**；不补字段、不改数字、不改日期、不重新格式化、不批量转换 EOL（新文件才强制 LF）。迁移通过账本 seed 描述旧产物，不改旧产物。
4. **`research/schema/schema.sql`**：结构冻结；不新增表/列；本方案不要求数据库双时态改造。
5. **数据事实**：V1 概念成员快照已丢，永远标 `LOST_IRREPRODUCIBLE`；**禁止用今日成分重建** 173 个 `CPT_*`、禁止在 V2 上追加旧账本形成日志、禁止把新库重算结果冒充旧结论的修复。
6. **Product 语义边界**：月份轴机会地图第一视觉、`n ≤ 2` 只能写「仅出现过」且不热力包装、Timeline 是档案层、K 线 `NOT_APPLICABLE ≠ 未通过` / `UNCONFIRMED ≠ 日期错误`、提前观察的当前市场状态不得进入历史行情详情面板、Structural Analogy 是唯一结构对应入口、CC-* 是查询不是档案、不生成买卖信号/荐股/排序/概率分数。
7. **架构硬约束**：Research 生产结论、Product 只消费版本化产物；纯静态部署、运行时不联网、不调用 LLM；Research 脚本是唯一写入 Research 产物的主体；Product 不重算研究。
8. **Git 安全**：不执行 未授权 `reset --hard` / `clean -fd` / 覆盖工作区 / force push / rebase 已推送历史 / amend；不删历史字节；本设计文档本身不提交。
9. **未跟踪/他人改动**：本方案不修改工作中已有的未提交文件（`docs/INDEX.md` 仅按生成规则更新索引、`refresh_downstream.py`、`object_change_registry.json`、两份 2026-12-23 设计文档）。

---

## 九、工作量、优先级与收益

### 9.1 各阶段粗估（人日）

| 阶段 | 内容 | 粗估 | 风险 | 依赖 |
|---|---|---:|---|---|
| P0 | 种子账本 + 差异报告（只读、影子） | 3–4 | 低 | 无 |
| P1 | `publish` / `build_registry` / 门禁运行器（影子并行 + 夹具） | 6–8 | 中（格式需冻结） | P0 |
| P2 | 切轨单指针 + 消费访问层 + **Product 可信度条/推导链** | 4–6（其中产品 2–3） | 中 | P1 格式冻结 |
| P3 | vintage 一等化 + 五类冻结状态 + UI 徽章 | 3–5 | 中（口径须评审） | P0 可并行准备，P2 后切轨 |
| P4 | 删除旧门禁/登记表 + 归档旧版 | 3–4 | 中（防误删语义检查） | P2 稳定一个发布周期 |
| P5 | 文档分层 / PROJECT_STATE 拆分 / 索引收口 | 2–3 | 低 | 可随时并行 |
| **合计** | | **21–30 人日** | | |

### 9.2 优先级（按「目标收益 / 投入」排序）

1. **P2 的最小切片（4–6 人日）** = P0 种子账本 + `build_registry` 生成 `current.json`/`artifacts.generated.ts` + 产品可信度条与推导链入口（不需要等门禁全面重写）。
   - **投入最小、对「看到结论 → 看到可信度」提升最大**：它把分散在 37 个产物里的 `n / 年份 / 分母 / 不确定性 / vintage / 验证状态` 汇总成统一投影，直接显示在月份轴地图与 Campaign 详情；同时升版从「改五处登记」变成「一次事件 + 重建」。
   - 不需要重算任何研究产物；旧 artifact 的 metadata 从既有字段提取，缺失明确显示 `NOT_APPLICABLE / INSUFFICIENT`，不编造。
2. **P1 影子门禁（6–8 人日）**：消灭假红/假绿与逐脚本门禁；为后续删门禁提供等价性证据。
3. **P3 vintage（3–5 人日）**：五道红门变显式冻结状态；用户看到「旧口径、不可复算」而不是「未解析」或「错误」；防止 V1 丢失重演。
4. **P4 清理（3–4 人日）**：删掉多套登记表与冗余门禁，降低长期税；必须等前面稳定后再做。
5. **P5 文档（2–3 人日）**：142 份文档收敛；收益偏工程可读性，可并行、不阻塞主目标。

### 9.3 交付后的可量化验收

- **升版成本**：新增一个产物版本的手工登记文件数 = **0**；只需新 payload + 1 条账本事件 + 生成器重建。
- **回滚成本**：一次 `ALIAS_SET` 事件 + 重建；旧字节零改动。
- **可信度覆盖**：100% 现行产品产物在 `current.json` 中有 `confidence`（或显式 `NOT_APPLICABLE`）、`reproducibility`、`data_vintage`（或 `no_market_data`）、`inputs`。
- **门禁诚实度**：门禁输出无正则分类；`FROZEN_UNREPRODUCIBLE` 不计为 PASS；本地缺环境 ≠ 内容错误；CI 必跑全量内容检查。
- **vintage 纪律**：新产物缺 vintage 发布失败；跨 vintage 不混算；五类旧产物全部有冻结标注与不可复现原因。
- **消费边界**：`src/` 组件层直连产物 import = 0；不存在 `latest` glob / 硬编码版本号；同一 artifact 双版本同时 import 结构上不可能。
- **文档一致**：`docs/INDEX.md` 最新；现行文档 front-matter 合规；文档中的现行版本/清单与账本一致（G5 校验）。

---

## 附录 A · 关键结构示例

### A.1 账本事件封闭集合（v0.1）

| type | 关键字段 | 说明 |
|---|---|---|
| `VINTAGE_REGISTERED` | `vintage_id, source, content{manifest_sha256, bytes, as_of, series_counts}, availability, limitations, schema_version` | 登记数据快照 |
| `VINTAGE_LOST` | `vintage_id, reason, evidence` | 声明不可逆丢失（如 V1 概念成员快照） |
| `ARTIFACT_PUBLISHED` | `artifact_id, label, version_id, sha256, path, schema, builder{script,sha256}, params, inputs[], data_vintage, reproducibility, verification, claims[], confidence, supersedes` | 不可变版本发布 |
| `ALIAS_SET` | `alias, artifact_id, label, previous, decided_by, decided_at, reason, gate_run` | 晋级 / 回滚 / 标 legacy |
| `ARTIFACT_FROZEN` | `artifact_id, label, frozen_kind, reason, review_by` | 治理冻结/解冻（非必须；优先用 reproducibility/vintage 表达） |
| `LEGACY_IMPORTED` | `original_path, sha256, inferred_label, inferred_alias, source_registry` | 迁移一次性种子 |
| `CONSUMPTION_EXCEPTION` | `file, consumer, reason, expires_on` | 仅迁移期例外，到期复核 |
| `DECISION` | `topic, decision, evidence_refs, decided_by` | 可选：关键治理决定留痕（相当于轻量 ADR 指针） |

### A.2 `confidence` 块（每个产物/可选每结论）

```json
{
  "layer": "HISTORICAL_DESCRIPTION",
  "verification": "PROVISIONAL",
  "n": 12,
  "comparable_n": 12,
  "denominator": {"definition": "可比较年份：行情覆盖 ≥ 窗口且非 partial", "excluded": [{"id": "2019", "reason": "数据覆盖不足"}]},
  "uncertainty": {"method": "wilson95", "k": 3, "n": 12, "low": 0.112, "high": 0.522},
  "attempts_m": 1,
  "limitations": ["概念成分快照已丢失，旧口径不可逐字节复算"],
  "vintage_id": "HS-LEGACY-2026-12-03",
  "probability_layer_allowed": ["HISTORICAL_DESCRIPTION"]
}
```

- `layer` 闭合枚举：`HISTORICAL_DESCRIPTION` / `EMPIRICAL_BASELINE_UNVALIDATED` / `VALIDATED_MODEL` / `NOT_APPLICABLE`（与 `AGENTS.md` §3.1 三层口径一一对应；未建立模型时不得出现 `VALIDATED_MODEL`）。
- `uncertainty` 与 §3.1 要求一致：二元比例给 95% Wilson；`n < 20` 不得给「概率/胜率」结论；同时报告 `attempts_m` 与 rule-of-three（若适用）。

### A.3 生成的 `current.json` 单条（示意）

```json
"pattern_discovery": {
  "label": "v0_15",
  "version_id": "sha256:…",
  "sha256": "…",
  "path": "research/artifacts/pattern_discovery/….json",
  "data_vintage": {"id": "HS-LEGACY-2026-12-03", "availability": "LOST_IRREPRODUCIBLE", "frozen": true},
  "reproducibility": "IRREPRODUCIBLE_FROZEN",
  "verification": "PROVISIONAL",
  "inputs": [{"artifact_id": "theme_discovery", "label": "v0_1", "sha256": "…"}],
  "confidence": {"layer": "HISTORICAL_DESCRIPTION", "n": 2326, "limitations": ["概念篮子占 44% 且新旧口径不可混算"]},
  "resolution": {"state": "FROZEN_UNREPRODUCIBLE", "reason": "V1 概念成员快照已丢失；不得用今日成分重建"},
  "display": {"trust_label": "旧口径冻结 · 概念成分已丢失", "chain_ref": "registry/graph.json#/artifacts/pattern_discovery/v0_15"}
}
```

---

## 附录 B · 参考来源

**契约、变更感知、门禁分级**

- [dbt Model contracts](https://docs.getdbt.com/docs/mesh/govern/model-contracts)
- [dbt Node selector methods（`state` / `state:modified`）](https://docs.getdbt.com/reference/node-selection/methods)
- [dbt data tests](https://docs.getdbt.com/docs/build/data-tests) · [severity / warn_if / error_if](https://docs.getdbt.com/reference/resource-configs/severity)
- [dbt exposures](https://docs.getdbt.com/docs/build/exposures)

**内容寻址与数据版本化**

- [DVC：.dvc Files](https://dvc.org/doc/user-guide/project-structure/dvc-files) · [`dvc add`](https://doc.dvc.org/command-reference/add) · [`dvc.yaml` / `dvc.lock`](https://dvc.org/doc/user-guide/project-structure/dvcyaml-files)
- [lakeFS：Internals（零拷贝分支/提交）](https://docs.lakefs.io/concepts/internals/) · [Glossary（commit / branch / hooks）](https://docs.lakefs.io/dev/understand/glossary/)
- [Apache Iceberg Spec（snapshot-log / 时间旅行）](https://iceberg.apache.org/spec/) · [Branching and Tagging](https://iceberg.apache.org/docs/latest/branching/) · [Spark queries（`VERSION AS OF` / `TIMESTAMP AS OF`）](https://iceberg.apache.org/docs/latest/spark-queries/)

**资产图与编排**

- [Dagster Software-defined assets](https://docs.dagster.io/concepts/assets/software-defined-assets) · [Introducing Software-Defined Assets](https://dagster.io/blog/software-defined-assets)
- [Prefect Assets（v3 concepts）](https://docs.prefect.io/v3/concepts/assets) · [Introducing Assets: From @task to @materialize](https://www.prefect.io/blog/introducing-assets-from-task-to-materialize)

**双时态、事件溯源、追加式账本**

- [Martin Fowler：Bitemporal History](https://martinfowler.com/articles/bitemporal-history.html)
- [Martin Fowler：Event Sourcing](https://martinfowler.com/eaaDev/EventSourcing.html) · [What do you mean by “Event-Driven”?](https://martinfowler.com/articles/201701-event-driven.html)

**可复现构建与内容寻址**

- [Nix Package Manager Manual（derivation / 输入寻址 / fixed-output）](https://nixos.org/manual/nix/stable/)
- [Bazel Glossary（Action cache / action key）](https://bazel.build/reference/glossary) · [Remote Caching（CAS）](https://bazel.build/remote/caching) · [Artifact-Based Build Systems](https://bazel.build/basics/artifact-based-builds)

**模型注册表**

- [MLflow Model Registry](https://mlflow.org/docs/latest/model-registry/) · [Model Registry Workflows（aliases）](https://mlflow.org/docs/latest/ml/model-registry/workflow/)

**静态分析基线**

- [SonarQube：About new code（参考分支）](https://docs.sonarsource.com/sonarqube-server/latest/user-guide/clean-as-you-code/about-new-code/)
- [CVE Lite CLI：Ratcheting Mode（基线 + 原因 + 到期日）](https://owasp.github.io/cve-lite-cli/docs/ratcheting)

**血缘**

- [OpenLineage Object Model（Job / Run / Dataset）](https://openlineage.io/docs/spec/object-model/) · [Facets & Extensibility](https://openlineage.io/docs/spec/facets/)

**仓库内既有分析（内部参考，不替代外部来源）**

- [REFERENCE_BACKED_REVISION_2026-12-10.md](REFERENCE_BACKED_REVISION_2026-12-10.md)
- [DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md](DESIGN_DATA_VINTAGE_AND_REPRODUCIBILITY_v0_1.md)

---

*本文件为设计交付，未修改任何代码、脚本、产物、契约或数据库，未提交。*
