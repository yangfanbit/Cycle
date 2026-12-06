# 主题池生命周期 v0.2（2026-12-06 冻结）

> 取代关系：v0.2 **只取代 v0.1 §4.5**（「新增候选先提案、人工确认后才进池」）。
> v0.1 其余章节（三态定义 / RETIRE 三判据 / REACTIVATE 条件 / 先归档再改 / append-only）
> **全部继续有效**，`docs/THEME_POOL_LIFECYCLE_v0_1.md` 逐字节保留。
>
> 触发：v0.88 交付后使用者明确指令 ——
> **「动态提案和入池，这个不需要人工审核，只有退出删除需要人工审核」**。
> v0.1 §4.5 把入池也设成人工闸门，与这条指令冲突，故升版。

---

## 0 · 一句话

**两阶段不对称治理**：入池自动，退出人工。

| 动作 | 谁决定 | 需要人工吗 | 产出状态 |
|---|---|---|---|
| **ADMIT**（入池） | 机器按 A1–A5 判据 | ❌ 不需要 | `ACTIVE` + `THEME_FORMING` + `RESEARCHING` |
| **RETIRE / DROP**（退出） | 机器只产出建议 | ✅ **必须** | 先 `RETIRE_PENDING`，人工批准后才 `RETIRED` |

---

## 1 · 为什么不对称（不是偷懒，是代价不对称）

| 维度 | ADMIT | RETIRE / DROP |
|---|---|---|
| 产出状态强度 | **最弱**：`THEME_FORMING` + `RESEARCHING` + `stage_review=PROVISIONAL` | 从当前研究对象池**移除** |
| 判错的代价 | 多一个待研究项，下一轮 `DROP` 即可 | 研究对象被隐藏，可能漏掉机会，且档案语义被改写 |
| 可逆性 | 高（DROP 是低门槛动作） | 低（复活需 REACTIVATE 三条件同时满足） |
| 判据依赖 | 只依赖**静态**来源分级（T1 / doc_class / 主题归类 / 去重） | 依赖**行情**（可能缺数据、可能停牌、可能映射错） |
| 结论 | 机器可判 → **自动** | 机器判不了「这是数据问题还是真退潮」 → **人工** |

★ 一句话：**入池是「提出一个问题」，退出是「关掉一个问题」**。提出问题的成本远低于关掉。

---

## 2 · ADMIT 判据（A1–A5，全部机器可判）

| # | 判据 | 判定方式 | 不满足时 |
|---|---|---|---|
| **A1** | 机制级 **T1 ≥ 1 条** | `tier ∈ {T1_OFFICIAL_ORIGINAL, T1_OFFICIAL_LIST_PAGE}` 且 `doc_class ∈ {GUIDANCE, NOTICE, PLAN, STANDARD_DRAFT, REPLY, STATISTICS}`；`T3_MEDIA_TRANSCRIPT` 不计 | 拒绝，`reason=NO_MECHANISM_T1` |
| **A2** | `macro_theme` **在既有枚举内** | 取值必须已出现在 `current_candidates` 的 `macro_theme` 集合里 | 拒绝，`reason=THEME_NOT_IN_TAXONOMY`（新造主题类目需人工 taxonomy 轮次） |
| **A3** | 与既有对象**不重复** | `candidate_id` / `display_name` 归一化后（去空格与括号内容）与既有 6 个均不同；若声明 `board_series`，该序列不得已被其它对象占用 | 拒绝，`reason=DUPLICATE` |
| **A4** | **直接指向该主题机制** | `directly_on_mechanism == true`；相邻方向（例如「听觉脑干植入体」之于脑机接口）不计入 A1 的条数 | 拒绝，`reason=ADJACENT_ONLY` |
| **A5** | 无交易性措辞 | 同 `check_research_round` 的 `BANNED` 集合 | 拒绝，`reason=BANNED_WORD` |

### 2.1 去重口径（A1 的「条」怎么数）

★ **同一篇稿件在不同栏目重复发布，只算 1 条**：按 `title_sha256_16` 去重。
本轮实测踩到：计量支撑产业的两条 URL（`.../gzdt/art_...` 与 `.../jscx/zscqhcggl/art/...`）
**同日期、同标题**，是同一篇稿子发在两个栏目 —— 不得当成 2 条 T1。

★ `doc_class` 由**标题正则**判定，不靠人工标注，保证可复现：

| doc_class | 标题特征 |
|---|---|
| `GUIDANCE` | 含「指导意见 / 实施意见 / 若干意见」 |
| `PLAN` | 含「方案 / 规划 / 行动计划」 |
| `NOTICE` | 含「通知 / 公告 / 通告 / 复函 / 批复」 |
| `STANDARD_DRAFT` | 含「公示 / 征求意见 / 标准制修订计划」 |
| `STATISTICS` | 含「统计 / 运行情况 / 数据」 |

### 2.2 为什么 ADMIT 门槛（≥1 条 T1）低于 REACTIVATE（≥2 条 T1）

- **ADMIT** 产出的是最弱状态（`THEME_FORMING` + `RESEARCHING` + `PROVISIONAL`），
  它只声明「这里有一份机制级官方文件，值得立项研究」，**不声明产业已成势**；
- **REACTIVATE** 是把一个**已被判定研究价值耗尽**的对象重新拉回池子，
  必须证明不是噪声反弹 → 要求 ≥2 条 T1 + 行情结构修复 + 60 日超额转正。

★ 两者不可互相替代：把 ADMIT 抬到 ≥2 条，会让「刚出现的单份机制文件」无法立项；
把 REACTIVATE 降到 ≥1 条，会让主题池反复进出。

---

## 3 · 入池与行情映射**解耦**

★ 这是 v0.2 的关键工程约束，来自实测：

`theme_market` 的代表股不是从 `current_candidates` 读的，而是脚本内 `REFERENCE_STOCKS`
常量，且其 `basis` 只能是 `EXPLICIT_IN_STAGE_REVIEW`（**必须在该主题的 `stage_review`
正文里被显式点名**）。因此：

1. **入池不要求**板块或个股映射；
2. 无映射的候选在 `theme_market` 里标 `market_layer.status = NO_MAPPED_SERIES`，
   `reference_stocks = []`，`decay_metrics = null`，`equal_weight` 各期限为 `null`；
3. **机器不得自动选代表股** —— 自动选股等于变相生成选股清单，触碰产品红线；
4. ★ **推论（重要）**：无映射候选的 C1 / C2 **无法计算** → 不可能被自动判退
   → 只能人工 `DROP`。这天然满足「退出需人工」。

★ 补齐映射的唯一合法路径：在该主题的 `stage_review` 正文里**显式点名**代表股，
再由人工在 `REFERENCE_STOCKS` 登记。机器不参与。

---

## 4 · 退出状态机（人工闸门在这里）

```
ACTIVE ──(C1 ∧ C2 ∧ C3 全过)──> RETIRE_PENDING ──(approved_by 非空)──> RETIRED
                                      │
                                      └──(人工驳回 keep_active_reason)──> ACTIVE
```

| 字段 | 谁写 | 断言 |
|---|---|---|
| `tracking_state = RETIRE_PENDING` | 机器（判据全过时） | 必须有 `criteria_result` 三判据全 `true` + `evidence` |
| `tracking_state = RETIRED` | **人工** | 必须有 `approved_by` + `approved_at`，否则 `--check` FAIL |
| `tracking_state = ACTIVE`（判据全过但驳回） | 人工 | 必须有 `keep_active_reason` |

★ **v0.1 期间已确认的 RETIRED 视为已批准**：光互联（`CC-2026-OPTICAL-LINK`）
于 2026-12-03 经使用者「按A落地」明确批准 → 补 `approved_by="USER"` /
`approved_at="2026-12-03"` 作为审计补全，**不改结论、不改判据数值**。

---

## 5 · 变更纪律（沿用 v0.1 §4，仅补 ADMIT 段）

1. **先归档再改**：改 `current_candidates.json` 前必须 `archive_current_round.py` 归档。
2. **`change_log[]` append-only**：`{changed_at, change_type, candidate_id, from, to, basis,
   criteria_version, evidence, decided_by}`。
   ★ `decided_by ∈ {MACHINE, USER}` —— 入池必须是 `MACHINE`，退出必须是 `USER`。
3. **自动入池必须留可追溯的准入记录**：新 candidate 带
   `admission = {decided_by: "MACHINE", criteria_version, criteria_result: {A1..A5},
   source_refs: [...], decided_at}`。
4. **自动入池的 candidate 初始状态固定**：
   `candidate_status=RESEARCHING` · `attention_state=THEME_FORMING` ·
   `stage_review.status=PROVISIONAL` · `tracking_state=ACTIVE`。
   ★ `PROVISIONAL ≠ VERIFIED`：入池只表示「立项待研究」，不表示结论成立。
5. **声明日志**：入池与退出都写 `tracking_events[]`（append-only），
   `event_type ∈ {ADMIT, RETIRE_PENDING, RETIRE_APPROVED, RETIRE_REJECTED}`。

---

## 6 · 明确不做

- 不自动 `RETIRED`（机器最高只能到 `RETIRE_PENDING`）；
- 不自动选代表股、不自动生成个股清单；
- 不新造 `macro_theme`（新类目要单独 taxonomy 轮次）；
- 不为「让池子看起来在动」而降低 A1 / 放宽 A2；
- 不把自动入池对象写进默认页精选（精选门槛不变，仍要 OOS / PIT / `interpretable`）；
- 不因入池改写任何历史声明或归档。

---

## 7 · 本轮实测（判据应用结果，2026-12-06）

机器判定逐条留痕：`research/current/theme_admission_log_v0_1.json`
（`considered 2 / admitted 1 / rejected 1`）。

| 线索 | 去重后机制级 T1 | doc_class | macro_theme（CMTR v1） | A1 | A2 | 结论 |
|---|---|---|---|---|---|---|
| 消费基础设施（发改就业〔2026〕1508号，10-30） | **1** | `GUIDANCE` | **消费**（`TH-CONSUMER` ✅） | ✅ | ✅ | **ADMITTED** |
| 计量支撑产业（2026 年度十大重点项目，11-23） | **0** | `NEWS` | 高端装备 ✅ | ❌ | ✅ | **REJECTED** |

### 7.1 两条都「看起来够格」，但判据只放行一条

- **消费基础设施**过：它是一份**真文件**（指导意见，正文 4,673 字，第（十五）（十六）条
  逐字可核），且 `macro_theme="消费"` 在 CMTR v1 根主题枚举内。
- **计量支撑被拒**：科技司「工作动态」栏目的**新闻稿**（841 字），标题是「联合发布…重点项目」。
  它不是文件本身 —— 真正的文件是《计量支撑产业新质生产力发展行动方案（2025—2030年）》，
  属 2025 年，不在本轮窗口。**A1 的 doc_class 判定（`NEWS`）挡住了它**。
  → 该线索不丢弃，转为 `new_watch_directions` 保留，待取得项目立项文件后再评估。

### 7.2 ★ 实现中发现并修正的一处判据缺陷（A2）

初版 A2 写成「`macro_theme` 必须在**当前候选用到的集合**内」——
那会让**任何新方向永远进不来**（现有 5 个主题覆盖不了新领域），
等于把「自动入池」退化成「只能入既有主题的子方向」。

**修正为**：`macro_theme` 必须在 **CMTR v1 的根主题枚举**内（读
`cycle_research.db` 的 `themes` 表 `parent_theme_id IS NULL AND theme_type='industry'`）。
库缺失时显式判 `A2 无法判定` 并拒绝（不静默通过）。

★ 这条修正让「消费」（`TH-CONSUMER`）合法通过；若沿用初版，本轮会是 0 入池。

### 7.3 去重口径的实测价值

计量支撑的两个 URL（`.../gzdt/art/...` 与 `.../jscx/zscqhcggl/art/...`）**同日期、同标题**，
是同一篇稿子发在两个栏目。按 `title_sha256_16` 去重后只算 1 条 ——
若按「URL 数」计就会虚增为 2 条，凑出一个假的 A1 通过。

---

## 8 · 明确不做（补充）

- 不为「让池子看起来在动」而降低 A1 / 放宽 A2；
- 不把被拒的线索静默丢弃（必须转 `new_watch_directions` 或写 `rejected[]` 原因）；
- 不自动生成 `structural_analogy` 解释（SA 属研究判断，新入池对象**允许暂时没有 SA**，
  产品侧必须显式显示「尚未做结构类比」，不得伪造、不得拿别的对象顶替）。

