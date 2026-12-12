---
status: audit
owner: AI-analysis
date: 2026-12-10
supersedes: null
---

# ThreeC 规则盘点与修订建议（2026-12-10）

> 性质：**只读分析 + 提议**。本轮**未修改** `AGENTS.md`、未修改任何冻结文档、未改代码 / 数据 / 产物。
> 基线：`HEAD d91e035`（工作树存在与本报告无关的未提交修改，不计入结论）。
> 本文件不是宪法；是否执行、执行到哪一步，由用户拍板。

---

## 0 · 一句话诊断

ThreeC 的问题不是「规则太多」，而是**少数几条立身之本（不编造 / 时点防火墙 / Research-Product 分层 / 静态不联网）和大量一次性事故补丁，被放在了同一层级、同一强制强度上**：前者必须留，后者被写成了只有人工审批才能解开的逐字节锁。结果是——**新增一个研究对象没有合法入口，而给已有对象补一条证据要同时改 5 个文件、过 20 多个 `--check`。**

量化证据（本轮实测）：

| 项 | 数值 |
|---|---|
| `docs/*.md` | **136** 份 |
| `research/scripts/*.py` | **194** 个 |
| `research/current/*.json` | **137** 份 / **85.9 MB**（`pattern_discovery` 15 个版本并存） |
| `research/research/reports/*.json` | **113** 份 / **58.0 MB**（SA research 14 版 + SA explanations 14 版 = **46.8 MB**） |
| Git 跟踪 | **1,362** 文件 / **170.1 MB** |

---

## 1 · 规则地图（五层）

### 1.1 L0 宪法：`AGENTS.md`

| 条款 | 行号 | 内容 | 执行方式 | 强制力 |
|---|---|---|---|---|
| §1 初心 | L6–30 | 历史机会时间轴；禁买卖信号 / 荐股 / 实时监控 / 学术库 / 未声明口径预测 | 人工解释 | 宪法 |
| §2 两层系统 | L32–46 | Research 生产结论；Product 消费；运行时无网无 LLM | 架构 + 测试 | 宪法 |
| §3 数据原则 | L48–62 | 不编造；UNKNOWN 合法；PROVISIONAL≠VERIFIED；失败年份保留；PIT | 人工 + 校验器 | 宪法 |
| §3.1 概率规则 | L64–93 | 口径七要素 / 分母 / 原数据结果定义 / Wilson / 时序验证 / 三层口径 | 人工解释 + 部分脚本 | 宪法 |
| §4 Frozen 基座 | L95–112 | Research Model v1.0、`schema.sql`、`contracts/` 与「canonical export v1.0」、冻结结论、provenance；SA 规则以 **v0_2** 为准 | 人工 | 宪法 |
| §5 语义边界 | L114–123 | Timeline / Calendar / Lifecycle / SA 四视角；「相似」必须讲为什么 | 产品测试 | 宪法 |
| §5.1 消费清单 | L125–186 | 允许 / 禁止消费；两个指定 artifact；G-1 退役 `currentSimilarity` 分档 | 人工 + 部分测试 | 宪法 |
| §6 Git 安全 | L188–194 | 禁 reset --hard / clean -fd / force push / amend / add -A；LF 与逐字节 | 人工 | 宪法 |
| §7 工作方式 | L196–203 | 先核对 HEAD；只改允许范围；先验证再结论 | 人工 | 工作纪律 |

### 1.2 L1 方法论冻结件（`docs/` + `research/research/methodology/`）

| 文件 | 冻结内容 | 变更方式 | 现状 |
|---|---|---|---|
| `structural_analogy_rule_set_v0_2.md` | SA 四维判定 / 负控制 / 禁止项 | 必须新建 v0.3 | **已被取代**（v0_3 §0 L10 明写） |
| `structural_analogy_rule_set_v0_3.md` | 同上，生效 2026-09-22 | 新建 v0.4 | **当前生效** |
| `THEME_POOL_LIFECYCLE_v0_1/v0_2/v0_3.md` | 三态 / A1–A5 自动入池 / 双档 / 60 天 SLA / 单源写入 | 新建版本，旧版逐字节保留 | v0_3 为现行 |
| `REAL_USE_DECISION_RULE_v0_1.md` | 事前判定：三指标阈值 / <20 cluster 不下结论 / 首次判断才计分 | 改文件即 `--check` 失败 | 冻结，记录 **0 条** |
| `PHASE_GOVERNANCE_v0_1.md` | `auto_change_phase=false`；阶段只由人工研究轮次改 | 新建勘误块 | 有效 |
| `MARKET_SNAPSHOT_GOVERNANCE.md` | 纠错 / 晋升 / 4 个人工节点 | 待确认 | 草案 |
| `EVALUATION_FRAMEWORK_v0_1.md` | 有效性 = 研究增量；`priority_score` 仅评估视图 | 勘误块 | 有效 |
| `DENOMINATOR_FEASIBILITY_REVIEW_v0_1.md` | 分母 A/B/C 三分；B 不可建分母 | 只读结论 | 有效 |
| `DEPLOYMENT_RUNBOOK.md` | 11 步发布 / base path / 回滚 / 门禁总览 | 人工授权 | 有效 |

### 1.3 L2 契约与导出

| 项 | 出处 | 实际值 | 冲突 |
|---|---|---|---|
| 契约标题 | `contracts/timeline_export_v1.md` L1 | 「v1.1」 | 与正文不符 |
| 正文版本 | 同文件 L4 | `timeline_export_version = "1.2"` | — |
| §2「当前」 | 同文件 L46 | 「**1.1**（canonical）」 | **与 L4 直接矛盾** |
| 校验器白名单 | `research/scripts/validate_timeline_export.py` L193 | 接受 `1.0 / 1.1 / 1.2` | — |
| 宪法指向 | `AGENTS.md` L101 / L131 | 「canonical export **v1.0**」「Contract **v1.0**」 | **两代过期** |

### 1.4 L3 CI / 脚本硬失败（`.github/workflows/deploy.yml`）

| 组 | 具体门禁 | 失败后果 |
|---|---|---|
| 构建 | `tsc -b`（L69）· `npm test`（L73） | 不部署 |
| 行情库 | `restore_market_data --apply` + `--check`（L109–117） | 不部署 |
| 产物一致性 | theme_market_performance（L133）· participant_evidence（L150）· limit_up audit（L171）· historical_market_roles（L183） | 不部署 |
| 统计轨 | forward_observation · seasonal v0_5 · pattern_summary · candidate_ledger v0_2 · new_theme_radar · theme_discovery（L199–231） | 不部署；无大库时**显式 SKIP** |
| 交叉层 | `validate_db` · `validate_timeline_export` · `validate_market_snapshot` · `validate_historical_research_intake` · **`refresh_downstream --check`（C0–C10）** · `check_derived_chain` · `check_real_use_protocol` · `admit_new_themes` · historical_info · replay v0_3（L233–298） | 不部署 |
| 版本 | `resolve_sa_artifact.py`（L332–336）：产品 import 必须等于最新 SA，且文件存在 | **拒绝部署** |
| 部署 | base path 断言（L303–317） | 不部署 |

### 1.5 L4 命名空间与 promotion

| 规则 | 出处 | 机制 |
|---|---|---|
| `C-*` / `RC-*` 只进 export 的 `campaigns[]` / `research_candidates[]` | `validate_timeline_export.py` L227–278 | 候选**不得**有生产 `status`，不得 `VERIFIED` |
| `CC-*` 只在 `research/current/current_candidates.json` | `docs/CURRENT_RESEARCH_REFRESH_LOOP_V0_1.md` L43 / L245 | 「历史 Timeline 不受影响」 |
| `FX-*` 仅 fixture；`URO-*` 仅 Draft | `MARKET_SNAPSHOT_GOVERNANCE.md` B.3；`MARKET_SNAPSHOT_CONTRACT_v0.3.md` L122 | — |
| RC → Campaign 六闸门 | `MARKET_SNAPSHOT_GOVERNANCE.md` B.5 L127–141 | A 股证据 / Beta / 四态 / 无 look-ahead / CMTR 合法 / **人工确认** |
| 4 个人工节点 | 同上 C.1 L156–163 | 禁 AI 自动结构确认 / 自动晋升 / 自动评分 |
| 纠错只改事实层 | 同上 A.6 L78–83 | 改结论必须重跑 SA round |

---

## 2 · 逐条三问

### 2.1 数据与研究原则

| 条款（出处） | 在防什么事故 | 风险还在吗 | 维持代价 | 性质 |
|---|---|---|---|---|
| 不编造；UNKNOWN 合法（§3 L50–56） | 用缺失数据讲故事、伪造日期/涨幅 | **在**（模型最易犯） | 低。只在写结论时多一句 | 规则 |
| PIT / Temporal Firewall（§3 L62） | 事后信息回填、look-ahead | **在**（历史重放的核心） | 中：每个新特征都要证明可得时点 | 规则 |
| 失败年份保留、不为让规律成立而删 | 幸存者偏差 | **在** | 低 | 规则 |
| §3.1 七要素 + 分母 + Wilson + ③层（L64–93） | 把噪声当概率、点估计冒充精度 | **在** | **高**：见 §5.5，主要卡在数据而非条款 | 规则 |

### 2.2 Frozen 与版本

| 条款（出处） | 在防什么事故 | 风险还在吗 | 维持代价 | 性质 |
|---|---|---|---|---|
| Frozen 基座文件清单（§4 L97–103） | 悄悄改历史结论 / 覆盖基线 | **部分在** | **很高**：指针已过期（见 §5.1/§5.6），照字面执行会与现行产物冲突 | 规则 |
| 新增轮次不得覆盖旧轮次（L105） | 归档被改写、无法回看「当时记了什么」 | **在** | 中：见下条的执行代价 | 规则 |
| 每次人工新建 round + 归档（`archive_current_round.py` L23–34） | 同名不同内容 | 已被 `--force` 与自动快照部分化解 | **高**：每轮 5 处手改 | **执行方式** |
| CMTR v1 唯一实现（L107–108） | 产品侧造第二套 taxonomy | **在** | 低 | 规则 |
| SA 规则以 v0_2 为准（L110–112） | 执行中擅自调规则 | **已不成立**：v0_3 于 2026-09-22 取代，产物 `rule_set_version=v0.3` | 高：按字面会「违规使用 v0.3」 | **规则（已过期）** |
| 版本化产物只增不减（`MARKET_SNAPSHOT_GOVERNANCE` A.5 L62–76） | 历史 artifact 被就地修正 | **在** | 高：见 §5.2 | 规则 |
| SA/TO/Driver 生成器逐字节 `--check` | 生成器漂移、内容不可复现 | 在 | 高：任何上游推进都可能连带红 | 规则 |

### 2.3 Product 边界

| 条款（出处） | 在防什么事故 | 风险还在吗 | 维持代价 | 性质 |
|---|---|---|---|---|
| Research 生产 / Product 消费（§2 L32–46） | Product 自造研究结论 | **在** | 低 | 规则 |
| 允许/禁止消费清单（§5.1 L125–186） | 前端直读原始库 / 中间结果 | **在** | **中高**：清单与实际 import 脱节（约 20 份 `@current`，见 §5.6a），且**无脚本校验** | 规则（执行缺失） |
| 四视角区分（§5 L114–123） | 视角混成「相似度分数」 | **在** | 低 | 规则 |
| G-1 退役 `currentSimilarity` 分档（L184–186） | 两套「相似」矛盾 | 在（已退役） | 低 | 规则 |

### 2.4 验证与流程

| 条款（出处） | 在防什么事故 | 风险还在吗 | 维持代价 | 性质 |
|---|---|---|---|---|
| 真实使用事前判定 + <20 cluster 不下结论（`REAL_USE_DECISION_RULE` §2–3） | 事后挑阈值 / 小样本讲故事 | **在** | **高**：当前记录 **0 条**，D 永远不启动 | 规则 |
| `check_derived_chain` 声明 vs 实际（`check_derived_chain_v0_1.py` L5–8） | 上游推进下游不重算（v0.81 CI 首跑变红） | **在** | 中：每次重算要同步 sha | 规则 |
| 入池自动 / 退出人工（`THEME_POOL_LIFECYCLE_v0_3` §0 / §6） | 机器自行关掉研究对象 | **在** | 低（已自动化） | 规则 |
| 部署 11 步 + 回滚 revert（`DEPLOYMENT_RUNBOOK` §1/§7） | 半成品上线、回滚破坏历史 | 在 | 低 | 执行方式 |

### 2.5 「规则本身」与「执行方式」的界线（本轮最重要的区分）

| 属于规则（动了会失守） | 属于执行方式（可自动化/合并，不动语义） |
|---|---|
| 不得覆盖旧结论 | 每轮必须**人工**新建 round、手写 5 处 |
| 不得自动 RETIRE / 自动 promotion | 校验器要求每次全量重跑 24 个 `--check` |
| Product 不得自算 SA | 升一个 artifact 要同时改 `buildProvenance.ts`、`resolve_sa_artifact.py`、`deploy.yml`、`refresh_downstream C2`、文档 |
| 不得 look-ahead | 归档靠人工记得跑 `archive_current_round.py` |
| 不得编造 UNKNOWN | 每个产物都要单独记一份 `--check` 指纹 |

---

## 3 · 排序

### 3.1 立身之本（不许动）

| # | 条款 | 为什么不可让 |
|---|---|---|
| 1 | 不编造；UNKNOWN / NOT_AVAILABLE / INSUFFICIENT 是合法状态（`AGENTS.md` §3 L50–56） | 产品全部价值建立在「可核」上；一旦允许补造，历史地图即失去意义 |
| 2 | PIT / Temporal Firewall（§3 L62；`MARKET_SNAPSHOT_GOVERNANCE` B.2、B.4） | 唯一能防「事后诸葛亮」的机制 |
| 3 | Research 生产 / Product 消费（§2 L32–46） | 越过即让产品变成「自算结论」的黑箱 |
| 4 | 纯静态 / 不联网 / 不调 LLM（§3.1 L82–83；`DEPLOYMENT_RUNBOOK` §0 L27–28） | 决定部署形态与可复现性 |
| 5 | SA 是「当前 → 历史」唯一入口，G-1（§5.1 L184–186） | 防两套互相矛盾的相似度 |
| 6 | 人工 promotion / 退出闸门（`MARKET_SNAPSHOT_GOVERNANCE` C.1） | 防机器自行把研究对象关掉或推上历史 |
| 7 | Git 安全（§6 L188–194） | 防不可逆的历史改写 |

### 3.2 已经过度（可放开或降级为提示）

| # | 条款 | 过度在哪 | 建议 |
|---|---|---|---|
| 1 | Frozen 基座按**文件清单**冻结（§4 L97–103） | 冻结了「版本号」而不是「语义」，导致已合法升版的产物反过来「不合宪」 | 改为「语义冻结 + 现行指针表」（B-1） |
| 2 | 「每次必须人工新建 round」（§4 L105 的执行方式） | 规则只要求「不覆盖」，执行却要求「每轮手工」 | 保留规则，自动化归档 / 变更集（A-3、A-5） |
| 3 | 所有历史版本永久 `--check` | 冻结版每次因上游推进而红，已用 `frozen` SKIP 打补丁（deploy.yml L279–286） | 明确「只有现行版本参与门禁」（B-4） |
| 4 | `<20 cluster 一律不得输出任何比例`（`REAL_USE_DECISION_RULE` §3） | 合理，但连「描述量 + 覆盖边界」也容易被读成禁止输出 | 保留阈值，明确「描述层可用」（B-5） |
| 5 | §5.1 消费清单 | 措辞是开放式 + 两个示例，实际约 20 份 import，清单形同虚设 | 改为目录白名单 + 脚本生成（B-2） |

### 3.3 历史事故补丁，已被新机制覆盖（可合并 / 删除）

| # | 旧补丁 | 现在由什么覆盖 | 证据 |
|---|---|---|---|
| 1 | 「研究轮次 verdict 只能 `MAINTAINED_*`」 | `THEME_POOL_LIFECYCLE_v0_1` 三判据 + `PHASE_CHANGE` / `PROPOSED_RETIRE` | `check_research_round_v0_1.py` L21–33 已扩词表 |
| 2 | 「deploy.yml 写死 SA v0_5」 | `resolve_sa_artifact.py` 自动发现 + 硬门禁 | `deploy.yml` L323–336 注释即事故记录 |
| 3 | 「冻结版重放永久 FAIL」 | `check_derived_chain` 的 `frozen` 节点显式 SKIP | `deploy.yml` L279–286 |
| 4 | 「archive 同名覆盖」 | `--force` + 入池前快照 `candidates_archive/pre_admission/` | `archive_current_round.py` L23–34；`PROJECT_STATE.md` v0.89 表 |
| 5 | 「currentSimilarity 分档」 | G-1 退役 + SA Section 唯一入口 | `AGENTS.md` L184–186 |
| 6 | 「入池要人工确认」 | A1–A5 机器判定 + `admit_new_themes --check` | `THEME_POOL_LIFECYCLE_v0_2` §2；`admit_new_themes_v0_1.py` L13–18 |

---

## 4 · 修订方案（A / B / C）

### A. 可立即执行（不涉及宪法，不改冻结语义）

| # | 改什么 | 为什么 | 影响面 | 迁移 / 回滚 |
|---|---|---|---|---|
| A-1 | 新增只读脚本 `audit_consumption_refs.py`：列出 `src/` 实际 import 的每个 `@current` / `@observation` 文件与版本 | 现在没人能一眼回答「产品到底消费了哪些版本」；`refresh_downstream` C2 只查 SA | 零语义改动；输出一份清单 | 纯新增，删除即回滚 |
| A-2 | `--check` 退出码分级：`0` = PASS（含显式 SKIP）、`1` = 内容不一致、`2` = 环境缺失 | 现在「缺 db / 缺 python」与「产物真的不对」都是非零，CI 日志要人读 | 需改各 check 的 `sys.exit`；CI 只在 `1` 时红 | 先用环境变量开关，默认旧行为 |
| A-3 | 新增 `refresh_downstream` C11：校验**所有** `src/` 里硬编码的 artifact 版本文件存在且是现行版本（先 WARN 一个月） | `candidate_digest_v0_18` / `historical_market_roles_v0_13` / `new_theme_radar_v0_9_view` 都是手改，SA 之外的升版没有任何门禁 | 会暴露 3–10 处漂移；先 WARN 不阻断 | 改回 WARN 即回滚 |
| A-4 | 把 `research/current` 中**未被 import、未被 CHAIN 引用**的旧版本 `git mv` 到 `research/archive/`（预计 `pattern_discovery_v0_11–v0_14` 约 21.4 MB） | 只增不减让仓库 170 MB、消费端分不清现行版 | 需先跑 A-1 确认无引用；`git mv` 保留历史 | `git mv` 反向即可；不删任何字节 |
| A-5 | 新增 `docs/INDEX.md`：把 136 份文档标为「现行 / 审计记录 / 已冻结 / 已废弃」 | 状态文档 3,752 行，查询本身成为瓶颈 | 纯文档；不动原文 | 删除即回滚 |

### B. 需用户拍板（改 `AGENTS.md` 或冻结面）

| # | 改什么 | 为什么 | 影响面 | 迁移 / 回滚 |
|---|---|---|---|---|
| B-1 | §4 从「文件清单冻结」改为「**语义冻结 + 现行指针表**」：冻结不编造 / PIT / 分层 / 静态；指针列出 Contract 1.2、SA Rule Set v0.3、Model v1.0、现行 artifact | 现状自相矛盾：§4 L101 写 export v1.0（实际 1.2）、L110 写 SA v0_2（已被 v0_3 取代） | 宪法级；需一次全量审计 | 旧 §4 原文整段保留在附录，随时可回退 |
| B-2 | §5.1 改为「目录白名单 + 由 A-1 脚本生成的现行清单」 | 现清单只举 2 例，实际约 20 份 import，且无校验 | 会把未登记 import 暴露出来 | 先只加清单、不改禁止项 |
| B-3 | 契约版本三处对齐：标题 → v1.2、§2 L46「当前」→ 1.2、§4 L101 / L131 → 1.2 | `contracts/timeline_export_v1.md` L1/L4/L46 自相矛盾，`refresh_downstream` C7 依赖它 | 中：C7 可能先红一次 | 单文件改动，revert 即可 |
| B-4 | 明确版本保留策略：**现行版 + 最近 1 个前版 + 全部规则版本**，其余归档；不再无条件全留 | 14+14 个 SA 版本 46.8 MB，实际只消费 1 个 | 需先 A-1 证明无引用 | 归档不删；可恢复 |
| B-5 | 真实使用规则：保留「<20 cluster 不下结论」，明确「描述层（触发量 / 覆盖 / 摩擦）可输出」；§6「不得以功能不足启动开发」改为「不得以功能不足替代证据」 | 现在 0 条记录，D 阶段事实上冻结；但纪律本身不能废 | 中：需同步 `REAL_USE_DECISION_RULE` 升 v0.2 并更新 sha 常量 | 旧文件逐字节保留，校验器常量双版本 |
| B-6 | 命名空间：明确 `CC-*` 是否允许以「今天的位置」进入 Timeline 一等层；建议**明确不做**，并写进 §5 | 核心链第一环「今天的位置」目前只在辅助区块，Timeline 里没有一等形式 | 产品 IA；不涉及数据 | 文档明确即可，回滚为删除该段 |
| B-7 | `THEME_POOL_LIFECYCLE_v0_3` §7 的「SA 取 v0_13」改为「取现行版」 | 实际产品消费 v0_14（`buildProvenance.ts` L44），v0_3 §7 已成为过期示例 | 低 | 单段修改 |

### C. 建议保留并说明理由

| # | 条款 | 保留理由 |
|---|---|---|
| C-1 | 不编造 / UNKNOWN 合法（§3） | 产品定位是「可核的历史」，不是「完整的数据库」；缺证据本身是结论 |
| C-2 | PIT / Temporal Firewall | 四视角全部依赖「当时可知」；削弱即退化为事后归因 |
| C-3 | Research / Product 分层 + 静态不联网 | 保证结论可追责、部署可复现 |
| C-4 | §3.1 七要素 + Wilson + 三层口径 | 不是让推断难产，而是让「不可评估的推断」不能上线（见 §5.5） |
| C-5 | 人工 promotion / 退出闸门 | 机器无法判断「机制是否结束」，只能判断价格与证据条数 |
| C-6 | G-1 / SA 唯一入口 | 防止两套相似度并存 |
| C-7 | Git 安全（§6） | 历史可回滚是所有「冻结」的前提 |

---

## 5 · 高摩擦点专项评估

### 5.1 Frozen 基座：范围不是「过大」，是「冻错了对象」

- §4 L97–103 冻结的是**文件 / 版本号**：`Research Model v1.0`、`schema.sql`、`contracts/...` 与「canonical export **v1.0**」。
- 但仓库已经合法走到 Contract **1.2**（契约 L4）、SA Rule Set **v0.3**（v0_3 L8「Effective 2026-09-22」）、SA artifact **0.14**（`rule_set_version=structural-analogy-ruleset-v0.3`）。
- 结论：**照字面执行 §4，当前的合法产物全部「越界」**。真正该冻结的是「不编造 / PIT / 分层 / 静态 / 结论不可覆盖」，不是文件名里的 1.0。
- 代价：每次升版都要论证「这算不算改宪法」，实际只能靠人工解释绕过。

### 5.2 只增不减 → 仓库膨胀 + 消费端版本混乱（成立，且有实测）

- 体量：`research/current` 85.9 MB / 137 份；`pattern_discovery` 15 版；SA research 14 版 + explanations 14 版 = 46.8 MB。
- 消费端：真正被 import 的只有 `structural_analogy_explanations_v0_14.json`（`buildProvenance.ts` L44、`structuralAnalogy.ts` L519）与 `candidate_digest_v0_18.json`（`CurrentCandidatesSection.tsx` L20）。
- 版本混用的**必然结果**：市场快照 `candidates_source.artifact_version = "0.13"`，而产品消费 0.14 → `snapshotAdapter.ts` L201–212 fail-closed → 测试直接断言「诚实未解析」（`e2eScenarios.test.tsx` L42、`snapshotAdapter.test.ts` L77）。
- 这不是 bug，是策略的必然产物：**要么重签快照（需 C-4 人工节点），要么永久「未解析」**。当前选择了后者。
- 建议：B-4 明确保留策略；A-4 先归档无引用版本；快照重签单独立项，不混在规则修订里。

### 5.3 `--check` 硬失败 ≠ 环境红灯（结论：部分成立，需分级）

- 当前 CI **有** Python 3.12 与行情库恢复（`deploy.yml` L86–117），所以「缺 db → 红灯」在 CI 不成立。
- 本地 / 干净 checkout 已有显式 SKIP 先例：candidate ledger（L207–210）、new_theme_radar（L216–219）、theme_discovery（L226–229）、`check_derived_chain` 的 `optional_missing`（L20–24、L66–68）。
- 真正的摩擦是**混在一起**：环境缺失、上游推进未同步、内容真的不对，三种都表现为非零退出。v0.81 的 CI 首跑变红就是第二类（`check_derived_chain` docstring L5–8）。
- 建议 A-2：区分 `1`（内容）/ `2`（环境），CI 只对 `1` 红；SKIP 必须打印范围（现有约定已如此）。

### 5.4 命名空间隔离是否阻挡「当前对象进入四视角」

- 事实：`CC-*` 只在 `research/current`，export 只收 `C-*` / `RC-*`；`validate_timeline_export.py` L276–278 禁止候选带生产 `status`。
- 当前对象的入口是 SA 映射（`PROJECT_STATE.md` L3698–3702：按精确 `currentObjectId` 解析，解析不了就不给按钮）。
- 判断：**不构成阻断**。2026-12-08 已拍板「历史机会地图为主产品，当前侧为辅助」（`PROJECT_STATE.md` L6–23），命名空间与产品定义一致。
- 但存在一个**结构性缺口**：核心链第一环「今天的位置」在 Timeline 里没有一等形式，只能从辅助区块进入。建议 B-6 明确写死「不做」，而不是留白等未来误解。

### 5.5 §3.1 是否让「可评估的推断」难以产出

- 结论：**条款没有卡住推断，卡住的是数据**。
  - A 类分母已存在且可复核，上限 `n_years ≈ 13`，原因是基准 CSI300 被 3,000 根截断在 2014-06（`DENOMINATOR_FEASIBILITY_REVIEW` L54–56、L150–154），**不是** §3.1 造成的。
  - B 类（脉冲 → 成势）**不可建分母**：Campaign 库 58/62 positive、**0 条 failed**，判据含定性项（同文 L125–135、L285）。
  - 历史重放 v0_2 / v0_3 已按 §3.1 跑完，结论是「③ 层不存在」：BASELINE Brier 0.249999 优于全部候选规则，两主检验区间跨 0（`PROJECT_STATE.md` L118–121、L98）。
- 因此：**删 §3.1 不会让推断变多，只会让不可评估的数字变多**。要加速，应投入数据侧（官方指数授权、基准延长、信息源产业专指性），不是放松条款。

### 5.6 额外发现（比题目列出的更严重）

| # | 发现 | 证据 | 严重度 |
|---|---|---|---|
| a | §5.1「允许消费清单」与实际 import 严重脱节，且**无任何校验** | `AGENTS.md` L129–133 只列 `current_candidates.json` / `market_snapshots/`；实测 `src/` 还直接 import `candidate_digest_v0_18`、`workbench_index`、`frontier_board`、`theme_discovery`、`new_theme_radar_v0_9_view/_evidence`、`historical_market_roles_v0_13`、`participant_evidence_v0_4`、`forward_observation_v0_6`、`pattern_discovery_summary` 等约 20 份 | **高**（宪法条文与实现不一致，等于没有边界） |
| b | 契约版本三处自相矛盾 | 契约 L1「v1.1」/ L4「1.2」/ L46「当前 1.1」 | 高（下游 C7 与文档对不上） |
| c | 宪法指向已被取代的 SA 规则集 | §4 L110–112 → v0_2；v0_3 L8/L10 明写取代；产物 `rule_set_version=v0.3` | 高 |
| d | 研究轮次文档与产品版本脱节 | `THEME_POOL_LIFECYCLE_v0_3` L206 写「SA 取 v0_13」；产品实际 v0_14 | 中 |
| e | 非 SA artifact 的版本升级无门禁 | `refresh_downstream` C2 只查 SA；`candidate_digest` 等靠手改 import | 中（A-3 处理） |
| f | 状态文档 3,752 行 | `docs/PROJECT_STATE.md` | 中（A-5 处理） |

---

## 6 · 建议的推进顺序

### 阶段 0：本周，A 类（零宪法改动，可逆）

1. **A-1 引用审计**（只读）→ 产出「产品实际消费的 artifact 清单 + 版本」。
2. **A-5 `docs/INDEX.md`** → 把 136 份文档分级，先让人找得到现行规则。
3. **A-2 退出码分级** → 环境问题不再伪装成内容失败。
4. **A-3 C11（WARN）** → 暴露 SA 之外的版本漂移。
5. **A-4 归档无引用旧版本** → 预计回收 ~21 MB，不动任何现行产物。

### 阶段 1：需拍板，B 类（一次集中改，避免反复动宪法）

6. **B-1** §4 语义冻结 + 现行指针（与 B-3 一起做，否则指针仍指向旧版本）。
7. **B-3** 契约版本三处对齐；同步 `refresh_downstream` C7。
8. **B-2** §5.1 交给脚本生成清单。
9. **B-4** 版本保留策略；**快照重签**单独立项（需 C-4 人工节点）。
10. **B-5 / B-6 / B-7** 真实使用表述、命名空间留白、SA 版本示例。

### 阶段 2：研究侧（不改规则，改投入方向）

11. §3.1 不动；把资源转向**数据**：官方指数授权、基准历史延长、信息源产业专指性。
12. 真实使用记录（当前 **0 条**）是最大空洞；没有它，D 阶段永远不会启动。

### 明确不做

- 不删「不编造 / PIT / 分层 / 静态」；
- 不放开 Product 自算 SA / 生成 score；
- 不允许自动 RETIRE / 自动 promotion；
- 不为了「让仓库变小」删除任何已冻结的历史结论（只归档，不删字节）。

---

*规则盘点结束 · 2026-12-10 · 只读分析，零代码 / 零冻结文档改动*
