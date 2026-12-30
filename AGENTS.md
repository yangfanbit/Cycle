# AGENTS.md — ThreeC 项目宪法

> 接手顺序：先读本文件，再读 `docs/PROJECT_STATE.md`。只有任务涉及 Research / Product 具体实现时，再读取对应局部文档。
> **本文件只放长期有效规则；当前阶段、数字、下一步不写在这里。**

## 1. 项目初心

ThreeC = **A股历史机会时间轴 / 历史机会地图**。

核心链路：

`今天的位置 → 历史同期 → Theme / Campaign 生命周期 → 相关因素 → 提前观察 → 当前状态与历史结构对照`

产品目标是帮助用户**发现值得继续研究的方向**，不是交易决策系统。

禁止把 ThreeC 做成：
- 买卖信号 / 自动交易
- 荐股 / 选股清单
- 实时行情 / 资金异动监控
- 学术型历史数据库
- **未声明口径、未验证的「预测」**（见 §3.1 —— 概率与预测**可研究**，但必须可评估）

> ★★ **2026-10-18 规则调整（v0.9）**：原「永久禁止价格或收益预测 / 概率 / 胜率 / 推荐分」
> 已**撤销全局禁令**。理由：把「概率 / 预测」整词禁掉，等于禁止回答用户最自然的问题
> （「历史上这种情况多久出现一次？」），也逼得研究侧只能做**描述**、无法做**可评估的推断**。
> 新的边界不是「不许算」，而是「**算出来必须能被检验、被追责**」——
> 预测目标、样本、分母、排除规则、来源、不确定性、时间顺序验证、基准比较、校准与误差，
> 缺一项就不能叫「概率研究」。详见 §3.1。
>
> 仍然**永久禁止**：买卖信号 / 荐股 / 选股清单 / 实时行情 / 未声明口径的「预测」。

## 2. 一个项目、两层系统

仓库只有一个 Git、一个项目根目录、一个 canonical Research、一个 Product。

- `src/`：Product，React + TypeScript + Vite
- `research/`：Research，Python + SQLite
- `exports/`：Research → Product 唯一交换目录
- `contracts/`：Export contract
- `docs/`：项目规范、状态、路线与审计记录

逻辑边界必须保持：

> **Research 生产研究结论；Product 消费研究结果。**

Product runtime 不联网、不调用 LLM、不自行生成研究结论。

**Builder 写入账本（Stage D 起）**：Research builder 的 `--write` 必须经
`python -m research.governance.run_builder`（`traced_run` 记录实际读写 + `publish` 发布到账本），
不得由脚本直接写产物目录；例外登记在 `research/governance/builders_v0_1.json` 并写明原因，
产物目录出现账本未登记文件由 `check_ledger_gates.py --check` 判红。

## 3. 数据与研究原则

永久有效的概念链：

`Source ≠ Evidence ≠ Rule ≠ Historical Fact ≠ Verification ≠ Prediction`

必须遵守：

- 不编造历史事实、日期、涨幅、代表股或统计结论。
- 缺少证据是合法状态，使用 `UNKNOWN / NOT_AVAILABLE / INSUFFICIENT` 表达。
- `PROVISIONAL ≠ VERIFIED`。
- 失败年份保留，不为让规律成立而删除。
- Research Candidate 不自动成为正式 Campaign。
- Theme / Name 相似不等于 Structural Correspondence。
- 历史比较必须遵守 Point-in-Time / Temporal Firewall，禁止 look-ahead。

### 3.1 概率与预测研究规则（v0.9 起，长期有效）

ThreeC **可以**研究：历史频率 · 条件概率 · 阶段变化概率 · 未来窗口预测。
「可以研究」不等于「可以随便给一个数字」—— 下列要求是**准入条件**，不是建议：

1. **口径七要素必须写明**：预测目标 · 样本范围 · 观察期限 · 分母 · 排除规则 · 来源 · 不确定性。
   缺任一项 → 该数字**不得**出现在产品里。
2. **分母必须正确**：只把**完整可比较**的观察计入分母。`partial` / 不可比 / 缺数据的观察
   **逐条列出并说明原因**，**不得**默默算成成功或失败。
   ★ `ThemeAnnualRow.comparableYears` 这类「含窗口的年份数」**不是**分母。
3. **结果定义来自原数据**：沿用既有 `outcome_rule`，不得把「任意上涨」改写成严格规则的成功，
   也不得把**非本题材机制**驱动的事件记作本题材的机制成功。
4. **不确定性必须显示**：二元比例给 **95% Wilson 区间**（小样本自然宽），
   样本不足时如实说「不足」，**不得**用点估计冒充精度。
5. **新预测模型必须按时间顺序验证**：禁止随机拆分、禁止未来信息泄漏；
   必须与**简单历史基准**（如历史频率）比较，并记录 **Brier / Log Loss / 校准 / 样本量**。
6. **价格 / 收益预测不自动等于买卖建议**：它属于**可评估的研究目标**；
   但任何概率输出**不得**与买卖措辞共现，**不得**用于生成买卖信号 / 荐股 / 选股清单。
7. **架构不变**：Research 生产结论，Product 消费**版本化产物**；
   纯静态部署、不运行时联网、不调用 LLM —— 这三条**不因引入概率而放宽**。

**三层口径不得混淆**（产品与文档都必须分开表述）：

| 层 | 含义 | 允许的说法 |
|---|---|---|
| ① 历史统计描述 | 过去发生了什么 | 「N 个可比较年份中 X 年为 …」 |
| ② 经验基准概率 | 把历史结果折算成比例 + 区间 | 「探索性经验基准概率 k/n（95% Wilson …）」**且必须声明未校准** |
| ③ 已验证预测模型 | 用事前特征、时间前推、与基准比较并记录校准 | 「样本外 Brier …」—— **ThreeC 目前没有这一层** |

★ ② **不得**被写成「未来概率」「大概率」；③ 未建立前，任何文案**不得**暗示模型已验证。

## 4. Frozen 基座与现行指针

**冻结语义，不冻结文件名或版本号。** 以下四条永不改写：

1. 不编造历史事实、日期、涨幅、代表股或统计结论；UNKNOWN / NOT_AVAILABLE /
   INSUFFICIENT 是合法状态。
2. Point-in-Time / Temporal Firewall：任何进入比较的特征必须能证明其在观察时点可得。
3. Research 生产结论，Product 只消费版本化产物；Product 运行时无网络、不调用 LLM。
4. 已发布结论不得就地改写：修订只能新增版本，旧版本逐字节保留。

**结构冻结**：`research/schema/schema.sql` 不得就地修改；结构变更只能新增迁移脚本，
并在 `docs/decisions/` 留一条记录。

**现行版本唯一权威 = 事件账本** `research/ledger/events/`；机器可读视图是
`research/registry/current.json`（由 `research/governance/build_registry.py` 从账本投影生成，
**不手改**）。原 `research/current/POINTERS.json` 与 C11 已于 Stage D 退役；
`research/governance/check_ledger_gates.py --check` 与 `build_registry.py --check --full`
校验别名、sha 与生成视图一致。以下为指针 key 的语义清单（**不在此手写版本号**，
现行版本以生成视图为准）：

| key | 说明 |
|---|---|
| timeline_export | canonical export（固定路径 `exports/timeline_export_v1.json`） |
| structural_analogy_rule_set | SA 方法论文档（`.md`） |
| structural_analogy_explanations | SA 解释（Product-facing） |
| market_snapshot | 市场快照索引（`market_snapshots/index.json`） |
| current_candidates | 当前候选（无版本字段） |
| candidate_digest | 候选摘要（Product-facing） |
| kline_confirmation | K 线证实状态（Product-facing） |
| peak_referent | 峰值参照物（Research-only 上游产物） |
| month_theme_gantt | 月份×主题历史分布（`research/artifacts/`，账本发布） |

★ `month_theme_gantt` 为 2026-12-28 从 THREEC-LAB 迁入的 A 参考口径月份×主题历史分布
（679 波 / 336 段 / 218 板块 / 22 主题，**不含春节轴**）；产物在 `research/artifacts/`，
经账本发布并按 sha256 固定；生成脚本需 `history_scan.db`（1.7 GB，gitignored），CI 不复算。

指针指向的文件不存在、或产品实际 import 与账本现行版本不一致时，CI 失败。

★ **例外（必须知道）**：`structural_analogy_rule_set` 是 `.md` 方法论文档、`peak_referent`
是 Research-only 上游产物，产品都不 import，故这两个 key 的 `must_match_src_import` 为
`false` —— 对它们**只校验文件存在**，不校验 import 一致性。
其余 key 均为 `true`，按账本/消费边界规则判红。

历史版本永不删除，只登记 sha256 并归档到 `research/archive/`。
`Research Model v1.0` 无独立文件，其语义由本节前四条承载，故不单列指针。

Canonical Macro Theme Resolution = **CMTR v1**，唯一实现：
`research/scripts/theme_taxonomy.py`。

### 4.1 版本保留（迁移期口径）

★ **2026-12-11 改成诚实的迁移期口径**：工作树内「同一个 artifact 只保留一个现行版本」
是**目标状态**，不是当前事实。`research/current/` 与 `research/research/reports/` 至今仍有
多族版本并存。
★ **2026-12-29（Stage D）**：旧 `contracts/artifact_family_baseline.json` 与
`check_family_version_count.py` 已退役 —— 「一 artifact 一 current」由事件账本别名约束
（`research/governance/check_ledger_gates.py --check` 校验 current 指向未撤回版本）。
因此本节的可执行约束是**下面这几条**，而不是一句「只保留一个版本」：

- **迁移期按族逐步归档**：每批只清一族，清完一批再收口；优先清引用关系明确的族。
- **新版本只能走账本发布**：新增版本以账本事件 + 新 `(artifact_id, label)` 表达，
  不再在旧目录悄悄放一个新文件。
- 历史版本移入 `research/archive/<kind>/`，并在 `research/archive/MANIFEST.json`
  登记 path / sha256 / 生成脚本 / 生成日期 / 取代关系。
- 不删除任何字节；不就地修改；需要时按 sha256 校验后可恢复到工作树。
- 同一 artifact 有两个版本同时被 Product import → CI 失败
  （仅允许账本 `legacy` 别名显式表达，且必须带 `owner/reason/expires_on`，过期 G4 判红）。
- ★ **有引用的版本不得硬归档**：归档前逐条确认 `src/`、脚本、测试、文档中的可复现命令
  都不再引用它；只要还有引用就保留，并在本文件或 `docs/` 写明原因。

## 5. Product 语义边界

当前产品的核心视角必须保持区分：

- **月份 × 主题历史分布甘特图**：第一视觉（2026-12-28 迁自 THREEC-LAB 的 A 参考口径：
  679 波 / 336 段主题波段 / 218 行业板块 / 22 主题；**不含春节轴**）。
  保留交互：单主题「年份 × 月份」网格（列宽按该年该月实际交易日数成比例）、
  22 主题总览、时长分档（全部 679 / 主升 ≥5 日 385 / >15 日 80 / 仅有效走出 22，
  且必须注明有效走出是 **A 参考口径**而非簇口径的 75）、覆盖分摊副视图（单位「波段-月」）、
  点击任一条或格子看明细（年份 / 起止 / 高潮日 / 主升持续天数 / 最高板 / 主升涨幅 /
  C1C2C3 / PIT 快照日期与相关度 / 代表个股）。
  页面固定声明：**历史分布，不是概率也不是规律；板块与主题归属为 PIT 收益相关性近似 +
  人工归并，非官方分类。** 行级可信度如实为 `UNKNOWN`（不生成概率 / 胜率 / 预测）。
  旧的 37 窗口 `SeasonalMap` 已移除（36/37 窗口 n≤2，本质上没有分母），**不得并存**。
- **Timeline（按年档案层）**：历史机会的档案层，保留、可访问、内容不删；
  不在第一屏、不占第一视觉。打开方式为页面内的档案折叠块，不是默认展开的主视图。
- **Calendar Lens**：「本月在窗主题 + 主题名」已并入月份 × 主题甘特图页头，
  不再单列一个大区块。
- **Lifecycle Lens**：历史上处于类似生命周期位置的案例。
- **Structural Analogy**：当前结构与历史结构有哪些可解释的对应与不对应。

“相似”必须说明**为什么**，不能只给一个分数。

### 5.1 Product 消费边界（ThreeC 1.2 固化）

Product 读取研究产物的**唯一入口**是 `src/data/artifacts.generated.ts` 的具名 key
（由 `research/governance/build_registry.py` 从事件账本生成，不手改；
原 `src/data/artifacts.ts` 兼容层已于 Stage D 移除）；
不得在组件或数据层直接 import `@current` / `@observation` / `@exports` / `@market` / `@artifacts` 路径。
（`src/**/__tests__/` 为对照测试，可直接读取产物，但必须登记在消费清单中。）

`research/scripts/audit_consumption_refs.py` 从源码生成
`contracts/consumption_manifest.json`（key → 文件 → 版本 → 消费模块，生成视图）。
CI 规则：
- 源码出现未登记的直连 import → 失败（G4 AST 检查）；
- manifest 中每个消费 key 必须能解析到账本别名现行版本 → 失败；
- 新增消费点必须在同一次提交中更新 manifest（脚本生成，不手写）。

允许消费的目录（版本化 · 只读 · 静态 import，无运行时网络）：

- `exports/timeline_export_v1.json` —— canonical export（版本以账本现行别名为准）
- `research/current/` 下的 Product-facing artifact（`current_candidates.json` · `market_snapshots/`）
- `research/research/reports/` 下被正式指定的 Product-facing artifact
  （SA · TO · Driver canonicalization · K-Line Confirmation · Early Observation）
- `research/artifacts/` 下经 `publish.py` 账本发布的版本化产物（含 `month_theme_gantt`；
  按需动态 import，大 JSON 不进首屏主包）

禁止消费：`research/scripts` · `research/database` · `research/intake` · 任何中间结果。
同一 artifact 的两个版本同时被消费 → 失败；迁移期双版本只能由账本 `legacy` 别名
（带 `owner / reason / expires_on`）显式表达，过期由 G4 判红
（原 `contracts/consumption_legacy_allowlist.json` 已于 Stage D 退役）。

> ★ **2026-10-08 新增指定**：`research/research/reports/early_observation_v0_2.json` ——
> 「**启动前观察**」：每个历史 Campaign **启动前多检查点**（T-60/40/20/10/5/1 交易日）的量价状态
> （成交量分位 / 20 日收益 / 波动率比 / 均线位置），**外加当前市场状态**（基准 `SH000300`）。
> 设计见 `docs/DESIGN_EARLY_OBSERVATION_v0_2.md`。
>
> **依据**：核心链路声明 `… → 相关因素 → **提前观察** → 当前状态与历史结构对照`，
> 但实测 export 里 `early_signal` **0 个 campaign 有值** —— 这一段**从未实现**。
>
> ★★ **分层（按选择偏差的性质，不是按内容）**：
> **L1 市场层**（基准指数，**不是选出来的** → 无选择偏差）· **L2 标的层**（campaign 已登记标的，
> **事后选定** → 有选择偏差）。**L3（当前对象→标的）不做** —— 会事实上成为个股清单。
>
> ★★ **两条硬约束**：
> ① `L2 不得与当前并列` —— 把「已经涨过」的篮子与当下比形态，会让比较系统性偏高；
> ② **当前市场状态只出现在全局位置，不得渲染进任何历史行情的详情面板** ——
>    把「它启动前」与「现在」摆在同一张卡片，等于替使用者摆好「像不像」的题面。
>    （已由测试钉死：`earlyObservation.test.tsx` 断言 campaign 详情不含当前市场状态。）
>
> ★★ **红线**：只描述事实，全部观测量 **ex-ante**；**本层（Time Observation）不含**概率 / 评分 / 排序 / 预测 / 匹配判定。
> ★ v0.9 口径更正：这条是**本层的范围限定**，不是全局禁令 —— 概率研究由 §3.1 管辖，
> 在**独立**的经验基准概率区块里表达（不得混进本层的时间观察表述）。

> ★ **2026-10-08 新增指定**：`research/research/reports/kline_confirmation_v0_2.json` ——
> 每个历史对象的「K 线证实状态」。四个视角（Timeline · Lifecycle · SA · 季节性地图）**全部读**
> campaign 的 start / peak / end，而此前**没有任何机制对照过市场**。
>
> **五个状态（封闭集合）**：
> `CONFIRMED`（已登记标的同周创价格高点）· `UNCONFIRMED`（未同周，**且参照物是股价或未界定** → 真问题）·
> `NOT_APPLICABLE`（未同周，但**参照物不是股价** → K 线不是合适的检验工具）·
> `NO_PEAK_RECORDED`（记录未标注峰值）· `NO_DATA`。
>
> ★★ **两条硬语义边界**（不得违反）：
> **`NOT_APPLICABLE` 不是「未通过」**；**`UNCONFIRMED` 不是「日期错误」**。
> 二者均可与「记录里有依据」同时成立。
>
> **配套声明**：`research/research/reports/peak_referent_v0_1.json` —— 为 `peak_date` 补上**参照物**
> （8 值封闭枚举：代表标的股价 / 板块指数 / 商品价 / 政策事件 / 公司事件 / 板块级异动 / 行业指标 / 未界定）。
> 该 artifact **不**改 `campaigns` 表、**不**改 `schema.sql`、**不**改任何日期数值；
> 参照物属**研究判断**，全部标 `PROVISIONAL` 待 ThreeC Agent 审查。
> 产品侧**只消费确认状态**（其中已嵌入参照物），**不**直接读参照物 artifact。
>
> 该产物 **只读**、**不含** score / ranking / probability。

**禁止触碰**：

- `research/scripts` · `research/database` · `research/intake` · 任何中间结果（`_seasonal_analysis/` 等）
- 不得在 Product 侧重新计算 Structural Analogy
- 不得生成 score / ranking / probability / prediction

> ★ **G-1（ThreeC 1.1）**：旧「历史相似阶段」视图（`currentSimilarity.ts` 自算 tier / stars）**已退役，不得再进入任何 UI**。
> `currentSimilarity.ts` 文件保留为 LEGACY（仅供 `researchQuestionsOf` 引用历史案例），但**不得**恢复其分档 / 星级展示。
> 正式「当前 → 历史」入口**唯一** = `StructuralAnalogySection`（冻结 SA 解释）。

### 5.2 当前对象（CC-*）不是档案

- CC-* 是**查询**，不是**历史档案**：不得进入 Timeline 的一等历史行，
  不得与历史行并列渲染，不得计入历史分母。
- 当前对象必须有独立的查询入口；其唯一的结构映射出口是 Structural Analogy。
- 这不是临时留白，是长期设计：把查询与档案混排，等价于把「答案」和「题库」放在一起。

## 6. Git 安全

禁止未经明确授权执行：

`git reset --hard` · `git clean -fd` · `git checkout/restore 覆盖工作` · force push · 已推送历史 rebase · commit amend · `git add -A` · `git add --renormalize`

Research / export / contract 文件保持 LF 与逐字节可复现；Windows 编辑后必须检查 EOL。

## 7. 每次任务默认工作方式

1. 先自行核对真实 HEAD / working tree / 当前状态。
2. 读取必要的文档，而不是把整个仓库重新“培训”一遍。
3. 只修改本任务允许的范围。
4. 先验证，再写结论。
5. 完成目标即停止，不顺手扩范围。

> 动态状态请以 `docs/PROJECT_STATE.md` 为准；未来路线请以 `docs/ROADMAP.md` 为准；历史细节以 `docs/CHANGELOG.md` 为准。
