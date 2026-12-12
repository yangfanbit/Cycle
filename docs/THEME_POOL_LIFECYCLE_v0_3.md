# 主题池生命周期 v0.3（2026-12-10）

> 取代关系：v0.3 **只补充** v0.2 未覆盖的四件事 ——
> ① 双档（`OBSERVE` / `CORE`）；② 无映射对象的映射复核到期；③ 阶段复审 SLA；
> ④ 入池 / 退池的**单源写入**与校验前置。
>
> v0.1（三态 / RETIRE 三判据 / REACTIVATE / 先归档再改 / append-only）与
> v0.2（自动入池 A1–A5 / 入池与行情映射解耦 / 退出人工闸门）**全部继续有效**，
> `docs/THEME_POOL_LIFECYCLE_v0_1.md` 与 `docs/THEME_POOL_LIFECYCLE_v0_2.md`
> **逐字节保留，不覆盖**。
>
> 本轮不改：C1 / C2 阈值与判定逻辑；`research/schema/schema.sql`；`exports/`；
> 产品 UI。新字段全部落在**产物层**（`current_candidates.json` / `theme_market_v0_1.json`）。

---

## 0 · 一句话

**入池自动、但分两档；退出仍人工；两档都跟踪，只有 `CORE` 进主结论。**

| 档 | 谁决定 | 含义 | 是否进主结论 |
|---|---|---|---|
| `OBSERVE` | 机器（A1–A5 通过即默认） | 「已立项、待足够证据」 | ❌ |
| `CORE` | 机器按 §1.2 五项判据复核 | 「证据、映射、结构类比、时效都齐」 | ✅ |
| `RETIRED` | **人工**（沿用 v0.1 §4 / v0.2 §4） | 已退出研究对象池 | ❌（不参与分档） |

★ `OBSERVE` **不是**「不跟踪」：它照常进 `tracking_reviews`、照常算 C1/C2；
只是**不得**作为当前研究主结论的证据来源。

---

## 1 · 双档入池

### 1.1 `OBSERVE`（默认档）

A1–A5 判据（v0.2 §2）**一字不改**。通过即自动入池，`tracking_tier = "OBSERVE"`，
初始状态仍是 v0.2 §5.4 的 `RESEARCHING` + `THEME_FORMING` + `PROVISIONAL` + `ACTIVE`。

### 1.2 `CORE`（升档）

`OBSERVE` 升 `CORE` 必须**同时**满足五项，缺一不可：

| # | 判据 | 机械口径（脚本可复算） |
|---|---|---|
| **T1** | ≥ **2 条 STRONG** 证据 | `evidence[]` 中 `evidence_strength == "STRONG"` 且 `adjacent_direction != true` 的条数 ≥ 2 |
| **T2** | ≥ **1 条板块行情映射** | `theme_market_v0_1.json` 的 `market_layer.status == "MAPPED"`，且 `reference_stocks` 中 `verified == true` 的 ≥ 1 |
| **T3** | 有 SA 记录，或书面的「SA 不适用」理由 | 最新 `structural_analogy_research_v0_*.json` 的 `candidate_profiles` 含该 `candidate_id` 且 `matrix` 有 ≥ 1 行；否则必须有 `sa_applicability.status == "NOT_APPLICABLE"` + 非空 `reason` |
| **T4** | 阶段复审 ≤ **60 天** | `stage_review.reviewed_at` 与行情基准日 `theme_market.as_of` 相差 ≤ 60 天 |
| **T5** | 无核心字段 UNKNOWN | `attention_state` / `candidate_status` / `tracking_state` / `stage_review.declared_phase` / `macro_theme` 五个字段均非空且 ≠ `"UNKNOWN"` |

★ **核心字段的边界（防止把合法 UNKNOWN 当缺陷）**：
`phase_evidence` 的三个维度（`narrative` / `breadth` / `information_marginal`）允许 `UNKNOWN`
（AGENTS §3：「缺少证据是合法状态」），**不阻塞** `CORE`，但必须在 `tier_basis` 里原样披露。

### 1.3 落库字段（产物层，不改 schema）

每个 candidate 新增：

```json
"tracking_tier": "OBSERVE | CORE | null",
"tracking_tier_status": "ASSIGNED | NOT_APPLICABLE_RETIRED",
"main_conclusion_eligible": false,
"tier_basis": {
  "rule_version": "THEME_POOL_LIFECYCLE_v0_3",
  "evaluated_as_of": "YYYY-MM-DD",
  "criteria": { "...": {"value": "...", "pass": true} },
  "decided_by": "MACHINE",
  "note": "PROVISIONAL：升档是机器按机械口径复核，不等于结论已验证"
}
```

`theme_market_v0_1.json` 的每个 `themes[]` 同步得到
`tracking.tier` / `tracking.main_conclusion_eligible`（只读投影，不参与阶段判定）。

★ `RETIRED` 对象不参与分档：`tracking_tier = null` +
`tracking_tier_status = "NOT_APPLICABLE_RETIRED"`。**不得**把已退出对象重新写成 OBSERVE。

---

## 2 · 映射复核到期（`NO_MAPPED_SERIES`）

v0.2 §3 允许无映射入池，但**不允许无限期无映射**。

| 项 | 口径 |
|---|---|
| 适用范围 | `theme_market.market_layer.status == "NO_MAPPED_SERIES"` 的对象 |
| `mapping_review_due` | `{round_offset: 2, due_round_id: <入池轮之后第 2 个轮次 id 或 null>, due_date: <入池日 + 2 × 7 天>, basis: "ADMISSION_ROUND_PLUS_2_WEEKLY_ROUNDS"}` |
| 到期判定 | 满足任一即到期：① 已出现第 2 个后续研究轮次；② 行情基准日 ≥ `due_date` |
| 到期仍未映射 | `mapping_review_status = "REVIEW_OVERDUE"`，写 `exit_review = {required: true, reason: "MAPPING_REVIEW_OVERDUE", decided_by: "MACHINE"}` |
| **硬边界** | `REVIEW_OVERDUE` **只提示人工退出审议**，**不自动改** `tracking_state`；真正退出仍走 v0.2 §4 人工闸门 |
| 已映射 | `mapping_review_status = "MAPPED"`，`exit_review.required = false` |

★ 补齐映射的唯一合法路径仍是 v0.2 §3：在该主题 `stage_review` 正文显式点名代表股，
由人工登记到 `REFERENCE_STOCKS`。机器不自动选股。

---

## 3 · 阶段复审 SLA（60 天）

| 项 | 口径 |
|---|---|
| 字段 | `theme_market_v0_1.json` → `themes[].industry_phase.reviewed_at`（= `stage_review.reviewed_at`） |
| 参考日 | 行情基准日 `theme_market.as_of`（确定性；不用运行当天） |
| 阈值 | 60 天（`review_sla_days = 60`） |
| 超期 | `industry_phase.review_overdue = true`，并追加信号 `{"id": "REVIEW_OVERDUE", ...}` |
| **硬边界** | **只提示**：不改 `attention_state`、不改 `tracking_state`、不改 `declared_phase` |

★ 与既有 `REVIEW_STALE`（>7 天）并存：`REVIEW_STALE` 是「该重评了」，
`REVIEW_OVERDUE` 是「已超过 SLA 上限」。两者都不构成状态变更。

---

## 4 · 入池 / 退池同源写入

### 4.1 唯一源

**研究轮次产物的 `tracking_reviews[]` 是唯一源**。`current_candidates.json`、
`theme_market_v0_1.json`、`change_log[]` 三处**都由一次写入生成**，
不再分别手写。

```text
research_round_*.json / tracking_reviews[]
        │  （apply_tracking_reviews_v0_1.py --write）
        ├──> current_candidates.json / candidates[].tracking_review
        ├──> theme_market_v0_1.json / themes[].tracking        （由 tracking_review 投影）
        └──> current_candidates.json / change_log[]            （SYNC_TRACKING_REVIEW 条目）
```

### 4.2 三处必须逐字段一致

以下三个字段在三处**必须完全相同**：

- `criteria_result`（`C1_peak_drawdown_le_-40` / `C2_excess_60d_le_-15` / `C3_no_t1_new_evidence`）
- `verdict`
- `as_of`

`as_of` 规范：ISO `YYYY-MM-DD`，取行情基准日（`theme_market.as_of` 归一化）。
无映射对象（`NO_MAPPED_SERIES`）允许 `as_of = null`，且必须同时有
`market_layer.status = "NO_MAPPED_SERIES"`；其余情况 `as_of` 缺失即 FAIL。

### 4.3 唯一允许的 verdict 升级

机器提案 → 人工批准之间允许且仅允许这一条映射：

```text
PROPOSED_RETIRE  ──(approved_by == "USER" ∧ to_state == "RETIRED")──>  PROPOSED_RETIRE_ACCEPTED
```

升级后的最终值同时写入三处，并记 `verdict_source = "ROUND_PROPOSED_RETIRE+USER_APPROVED"`。
除此外**不得**改写 verdict。

### 4.4 写入脚本

`research/scripts/apply_tracking_reviews_v0_1.py`

- `--write`：读最新轮次 → 写 `current_candidates.json` → 重建 / 投影 `theme_market_v0_1.json`；
  `change_log` 按 `(candidate_id, round_id)` 去重，append-only。
- `--check`：校验 §4.2 三处一致 + §5 硬失败项。

---

## 5 · 校验前置（`--check` 硬失败项）

### 5.1 `check_research_round_v0_1.py --check` 新增硬失败

对每个 `tracking_reviews[]`：

1. **`evidence` 六字段必填且非 null**：
   `amount_ratio_20_over_prev20` · `as_of` · `excess_60d_pp` ·
   `peak_date` · `peak_drawdown_pct` · `t1_new_evidence_count`。
2. **`C3_no_t1_new_evidence` 必须为布尔**（`true` / `false`，不得为 `null` / 字符串 / 缺省）；
   C1 / C2 同规则。
3. **`as_of` 必须存在**且为合法 ISO 日期。

★ 任何一条不满足 → 退出码 1。目的：防止「一处写 `null`、另一处写值」的 schema 分叉再次发生。

### 5.2 `apply_tracking_reviews_v0_1.py --check` 新增硬失败

- 三处（candidate / theme_market / change_log）`criteria_result` 逐键相等；
- `verdict` 相等（或命中 §4.3 的唯一升级）；
- `as_of` 相等（无映射对象允许同为 `null`）；
- `tracking_reviews` 覆盖全部非本轮入池对象。

### 5.3 `build_theme_market_v0_1.py --check` 新增断言

- `tracking.as_of` / `criteria_result` / `verdict` 必须与 candidate 的 `tracking_review` 一致；
- `industry_phase.review_sla_days == 60`；
- `REVIEW_OVERDUE` 不得改变 `tracking.state`。

---

## 6 · 明确不做（沿用并重申）

- 不改 C1 / C2 阈值与判定逻辑；
- 不自动 `RETIRED`（机器最高到 `RETIRE_PENDING` / `REVIEW_OVERDUE`）；
- 不新增 / 删除当前研究对象（本轮仍为 7 个）；
- 不改 `research/schema/schema.sql`；新字段只在产物层；
- 不自动选代表股、不生成个股清单；
- 不把 `OBSERVE` 对象写进主结论或默认页精选。

---

## 7 · 2026-12-10 首次应用（7 个对象）

判定基准：`theme_market.as_of = 2026-12-03`；`stage_review.reviewed_at = 2026-12-03`（年龄 0 天）；
SA 取 `research/research/reports/structural_analogy_research_v0_13.json`（89 行 / 对象）。

| candidate | STRONG（非相邻） | 行情映射 | SA | 阶段复审 | 核心字段 UNKNOWN | 档 |
|---|---|---|---|---|---|---|
| `CC-2026-BCI-MEDTECH` | 4 | ✅ MAPPED（2 只已校验） | ✅ v0_13 | 0 天 | 无 | **CORE** |
| `CC-2026-COMPUTE-POWER` | 4 | ✅ MAPPED（1 只已校验） | ✅ v0_13 | 0 天 | 无 | **CORE** |
| `CC-2026-EMBODIED-AI` | 3 | ✅ MAPPED（3 只已校验） | ✅ v0_13 | 0 天 | 无 | **CORE** |
| `CC-2026-AUTO-SMARTDRIVE` | 4 | ✅ MAPPED（3 只已校验） | ✅ v0_13 | 0 天 | 无 | **CORE** |
| `CC-2026-OFFSHORE-WIND` | **1** | ✅ MAPPED | ✅ v0_13 | 0 天 | 无 | **OBSERVE**（T1 未达 ≥2） |
| `CC-2026-CONSUMER-INFRA` | **1** | ❌ `NO_MAPPED_SERIES` | ⚠️ 书面「不适用」 | 0 天 | 无 | **OBSERVE**（T1/T2 未达） |
| `CC-2026-OPTICAL-LINK` | 2 | ✅ MAPPED | ✅ v0_13 | 0 天 | 无 | **不参与分档**（`RETIRED`，人工已批准） |

★ `CC-2026-OFFSHORE-WIND` 的证据以 MEDIUM 为主（1 条 STRONG），
所以是 `OBSERVE` 而不是 `CORE` —— 这正是双档要暴露的差别：**有映射 ≠ 证据够硬**。

★ `CC-2026-AUTO-SMARTDRIVE` 已知 `C3=false` 与同轮 `new_evidence_count=0` 自相矛盾，
按原记录保留、**留痕待人工复核**，本轮不改判据、不改结论。

映射复核：`CC-2026-CONSUMER-INFRA` 于 2026-12-03 入池（第 1 轮），
`mapping_review_due = {round_offset: 2, due_date: "2026-12-17"}`，
当前 `mapping_review_status = "PENDING"`，未到期 → 无 `REVIEW_OVERDUE`。
其余 6 个已映射。

阶段复审 SLA：7 个对象 `reviewed_at = 2026-12-03`，
距行情基准日 0 天 → **全部未触发** `REVIEW_OVERDUE`。
