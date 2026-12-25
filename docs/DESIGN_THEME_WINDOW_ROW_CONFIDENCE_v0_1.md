---
status: current
owner: AI-analysis
date: 2026-12-25
supersedes: null
---

# 月份轴「主题窗口」行级可信度：为什么现在只能 UNKNOWN，以及要补什么契约 v0.1

> | 项目 | 值 |
> |---|---|
> | 性质 | **方案设计（只写方案）** —— 不实现主题↔板块匹配、不改研究产物、不改产品代码 |
> | 关联 | `contracts/row_confidence_contract_v0_1.json` · `src/components/SeasonalMap/SeasonalMap.tsx` · `research/current/pattern_discovery_summary_v0_1.json` |

## 1. 现状：为什么月份轴主题窗口只能显示 UNKNOWN

1. **产品侧的行键是「主题」**：月份轴第一视觉来自 `themeAnnualWindow.ts` 的 `ThemeAnnualRow`，按 Canonical Macro Theme Resolution（CMTR v1）主题聚合，窗口字段是 `windows[]`（起止日期 / 起点月份 / 年份），行里**没有**行业板块字段。
2. **研究侧现有行级派生是「板块 × 月份」**：`pattern_discovery_summary` 的行级可信度派生只有 **6 条 `top_windows`**（`row_key.kind ∈ {industry_board, concept_basket}`，`row_key.board` + `row_key.month`），而原产物 `counts.current_windows = 16`，覆盖本身就不全。
3. **两侧没有可连接的稳定 ID**：`patternRowOf` 只允许 `board === 传入值 && month === 传入值` 的**严格相等**匹配；主题名与行业板块名不是同一命名体系（回归测试已钉死：`patternRowOf(doc, '汽车', 6) === null`）。主题窗口的起止月份还是区间，不能直接等于板块的单一 `month`。
4. **契约没有主题↔板块映射**：`row_confidence_contract_v0_1.json` 未定义任何 `theme_window` 行种，也没有主题↔板块映射绑定；因此产品拿不到可核对的逐窗口行，只能如实显示 `UNKNOWN（不知道）`，并写清 `missing_reason`。

结论：**UNKNOWN 不是缺陷，而是当前证据链到此为止的正确状态**。把 `ThemeAnnualRow.comparableYears`、产物级计数或「看起来同名的板块」顶上去，都会把非样本年份包装成行级分母。

## 2. 要补的契约：主题 ↔ 板块映射（只定义，不实现匹配）

### 2.1 新增独立 Research 产物：`theme_board_mapping`（版本化、进账本）

建议最小字段（每行一条**有向映射**，不是相似度分数）：

| 字段 | 含义 / 约束 |
|---|---|
| `mapping_id` | 稳定主键，版本内唯一 |
| `theme_id` | CMTR canonical 主题稳定 ID（不得用标题字符串当键） |
| `theme_name` | 仅作展示，明确标注 `NOT_KEY` |
| `board_id` | 板块/概念篮子/指数的官方代码（不得用简称字符串当键） |
| `board_name` | 展示名 |
| `board_kind` | `INDUSTRY_BOARD` / `CONCEPT_BASKET` / `BROAD_INDEX`（封闭枚举） |
| `mapping_status` | `VERIFIED` / `PROVISIONAL` / `NOT_MAPPED`（封闭枚举；`PROVISIONAL ≠ VERIFIED`） |
| `relation` | `CORE` / `SECONDARY` / `PROXY` / `NONE`（只描述机制角色，不是分数/排序） |
| `evidence_basis` | 映射依据：成分股重叠的**原始计数**（重叠数 / 分母声明）或明确研究记录引用；必须列 `evidence_refs` |
| `valid_from` / `valid_to` | Point-in-Time 生效区间；观察时点不可得的映射不得用于历史行 |
| `as_of` / `vintage` | 与既有 artifact vintage 口径一致；冻结 vintage 必须如实声明不可逐字节复算 |
| `review_ref` | 人工/研究复核记录；`PROVISIONAL` 必须写明待审项 |

### 2.2 行级可信度侧的 `theme_window` 行种

- 行键：`{kind: "theme_window", theme_id, window_id 或 start_month/end_month}`；只能通过 `mapping_id` 关联到板块行情行，不做名称查找。
- **映射缺失 / 未验证 / 非 PIT 可得** → 该主题窗口行必须 `UNKNOWN`，`missing_reason = THEME_BOARD_MAPPING_ABSENT_OR_UNVERIFIED`，`payload_gaps` 逐条列出缺的是哪个 `theme_id`、哪段窗口、哪种映射状态。
- **映射已验证** 才允许定义分母：分母只能是「映射契约声明的板块集合 × 该窗口的完整可比较观察」，并逐条列出排除项与原因；不得把 `comparableYears`（含窗口的年份数）或 `current_windows=16` 产物总量当分母。
- **多板块不得偷偷平均**：一个主题映射到多个板块时，要么按板块逐行展示（不做主题级合并），要么先在契约里声明聚合规则与完整覆盖分母；未声明的板块网格空缺必须显式列缺，不得补 0、不得静默丢弃。
- 映射本身是研究判断：必须走独立产物、版本化发布、账本登记；不允许在产品侧现算或内联在组件里（AGENTS.md §5.1）。

## 3. 明确禁止的近似（不得为了「不再是 UNKNOWN」而做）

1. **禁止按名称模糊匹配**：主题名 ↔ 板块名的包含/编辑距离/同义词/拼音/LLM 猜配一律禁止；「名字像」不等于结构对应（`Theme / Name 相似不等于 Structural Correspondence`）。
2. **禁止把宏观主题硬套板块指数**：宏观主题（如消费基础设施、出海、政策主题）没有唯一对应板块指数；不得为了凑出行级口径而绑一个板块，再用该板块的 K 线/涨跌当主题机制结果。
3. **禁止把现有 6 条 `top_windows` 推广到其他主题/其他月份**，也禁止把板块行复制成主题行。
4. **禁止拿 `ThemeAnnualRow.comparableYears`、`n_years` 之外的产物级计数或年份数当分母**；分母必须按 §3.1 七要素重新声明。
5. **禁止事后追认映射**：不得用窗口发生后才建立的映射回填历史行，破坏 Point-in-Time / Temporal Firewall。
6. **禁止用代表股、成分股涨幅或板块指数收益替代映射证据**：非本题材机制驱动的行情不得记作本题材机制成功（AGENTS.md §3.1 第 3 条）。
7. **禁止产品侧兜底**：无映射时不得显示猜测、不得隐藏 UNKNOWN 行、不得退化为产物级计数。

## 4. 落地前提（本次均不实施）

需要依次满足才算具备实现条件：

1. `theme_board_mapping` 作为独立 Research 产物完成研究复核、版本化发布与账本登记（含 PIT 生效区间与 vintage）。
2. `row_confidence_contract_v0_1.json` 扩展 `theme_board_mapping` 绑定与 `theme_window` 行种，提取器逐字段对账并覆盖 `NULL_IN_PAYLOAD`。
3. 产品访问层按现有懒加载方式接入新派生，主题窗口行只有命中 `theme_id + mapping_id + window` 才显示可信度，否则继续 UNKNOWN。
4. 回归测试钉死：名称相似不命中、宏观主题无映射仍 UNKNOWN、排除项逐条可见、不出现 score / 排名 / 概率点估计 / 买卖措辞。

> 本文只写方案；不实现任何匹配，不改任何已发布研究产物字节。
