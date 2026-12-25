---
status: current
owner: AI-analysis
date: 2026-12-23
supersedes: null
---

# DESIGN_LONG_CYCLE_ONSET_CHANNEL_v0_1.md

> | 项目 | 值 |
> |---|---|
> | 性质 | **设计评估** —— 只做现状对照与画法方案；**不实施**、不改产品代码、不提交 |
> | 日期 | 2026-12-23 |
> | 范围 | 月份轴机会地图中「长周期对象」（MAIN_RISE > 183 天 → `onset`）的视觉通道 |
> | 现状依据 | `src/data/timeline/themeAnnualWindow.ts` · `src/data/timeline/monthlyWindowClusters.ts` · `src/components/SeasonalMap/SeasonalMap.tsx` · `exports/timeline_export_v1.json` |
> | 结论 | 推荐 **方案 A：onset 独立泳道** |

---

## 〇、结论先说

1. **现状**：14 个 macro 主题行、44 个 `kind='window'` 年内窗口段、37 个「起始月窗口簇」；
   另有 **36 个 `onset`**，分布在 8 个主题行。
2. **只有 onset 的行**：**电力设备**（0 个年内窗口簇、2 个 onset）。
   `药械审评 / 创新药 BD / 人形机器人量产` 三条 2026-12-13 新增 Campaign 也都是 **onset-only 对象**，
   但它们所在的 `医药健康` / `高端装备` 行本身还有常规窗口簇。
3. **推荐方案 A（onset 独立泳道）**：长周期对象与季节性窗口**在结构上分开**；
   只标真实起止，不把跨年跨度铺到 1–12 月轴上；不参与窗口聚类、不进入 n、不进入年内集中度。
4. **最大翻车风险**：独立泳道仍共用月份轴，若把 onset 按月聚合、用实心长条/热力深浅呈现，
   或与下方「窗口胶囊」混排，会让 **n=1 的长周期对象看起来像季节性规律** ——
   尤其 医药健康（2 个 n=1 窗口簇 + 4 个 onset）与 消费（4 个 n=1 窗口簇 + 10 个 onset）。

---

## 一、现状核对

### 1.1 现有落点（代码事实）

- `themeAnnualWindow.ts` · `projectMainRise()`（L123–172）：
  - `MAIN_RISE` 总跨度 `> BROAD_WINDOW_DAYS`（183 天，L47）→ 判定长周期；
  - 只在起始年投影 **1 条 `onset`**（L135–150）：`segStart = mr.start`、`segEnd = null`，
    `endFrac = min(startFrac + ONSET_MARKER_DAYS / diy, 1)`（视觉宽度仅 9 天，L50）；
  - 不为中间年份生成 onset（避免虚假的季节性密度）。
- `monthlyWindowClusters.ts` · `windowClustersOf()`（L73–112）：
  - 只取 `w.kind === 'window' && w.segStart && w.segEnd`（L74–76）；
  - **onset 不参与聚类、不计入 n**；
  - 胶囊显示「月份范围 + 样本表述 + 年份摊开 + span」。
- `SeasonalMap.tsx`：
  - 主轨道 `packLanes(row.windows)`（L94–112、L177–180）**把 `window` 与 `onset` 混在同一组车道**；
  - onset 仍被渲染成一条 9 天宽的淡色 `.sm-bar.onset`（L353–394），tooltip 写着真实区间（L360）；
  - 行内胶囊条只渲染 `windowClustersOf(row)`（L405–428）；
  - 没有任何常规窗口簇时显示空态「年内无常规窗口（长周期仅标起始，不按季节窗口计数）」（L429–433）。
  - 因此「看不见」的精确说法是：**onset 在轨道上有一条极淡、极窄的标记和 tooltip，但没有带日期/时长的胶囊，且不进入下方按年摊开的窗口层**；`电力设备` 整行没有任何胶囊。
- `firstScreen.ts` · `themesOverlappingMonth()`（L87–94）：
  - 当前对 `row.windows` 不区分 `kind`，onset 的 9 天标记也参与「本月在窗主题」计数；
  - 地图页头会把非 `regular` 的匹配标成「（长周期起始）」（`SeasonalMap.tsx` L153–156、L223–232）。
  - ★ 这是既有行为；任何方案若改成「宽条带」都会连带改变该计数（见 §二 方案 B）。
- `themeSeasonality.ts` · `seasonalityOf()`（L85–90）：
  - 已显式只取 `kind === 'window'`；onset 不参与年内集中度。
- 外部对照 `externalThemeComparison.ts` · `toComparisonWindow()`（L89–103）：
  - 消费全部 `row.windows`（含 onset）。改 `AnnualWindow` 的段数/比例会连带影响该层与测试。

### 1.2 口径说明（读表前）

- **常规窗口段** = `row.windows` 中 `kind === 'window'` 的段数，全表合计 **44**（与「44 个窗口」一致）。
- **起始月窗口簇** = `windowClustersOf(row)` 的簇数；同一主题同一日历月开始的主要炒作归为一簇，
  合计 **37 簇**；`n` = 该簇覆盖的不同年份数。
- **onset** = `kind === 'onset'` 的投影段；一条 onset 对应一个对象一次（不会跨年重复投影）。
- 下表的「天数」是 `MAIN_RISE` 起止日期的**日历天差**（仅用于清单核对）：
  - **36 条 onset 中 31 条 `precision = PHASE_WINDOW`**；按项目既有 `lifecycleDuration.ts` 口径，
    粗粒度阶段窗口**不应**呈现为「精确时长」（只显示起止日期，或明确标注粗粒度）；
  - 仅 5 条精度足够：`C-2025-RES-COPPER` / `C-2025-PHARMA-BDOUT` / `C-2017-PHARMA-REVIEW` /
    `C-2024-HIEQ-HUMANOID-MASS`（`EXACT_DATE`）与 `C-2019-PHARMA-INNOV`（`DATE_WINDOW`）。
- **「跨年」** = 起止不在同一自然年。注意「长周期」不等于「跨年」：
  **36 条中 29 条跨自然年、7 条在同一自然年内但超过 183 天**（如 2025-01-01→2025-12-31）。

### 1.3 14 行逐行清单（macro 粒度）

| # | 主题 | 起始月簇（月份 / n / 年份） | 常规窗口段 | onset 数 | 只有 onset？ | onset 起止（日期差 · 自然年） |
|---|---|---|---:|---:|---|---|
| 1 | 消费 | 4 簇：1月(n=1:2023) · 4–7月(n=1:2022) · 8–10月(n=1:2024) · 12月(n=1:2022) | 4 | 10 | 否 | `C-2016-CONS-BAIJIU-UPGRADE` 2016-06-01→2017-12-31 · 578 天 · 跨年<br>`C-2018-CONS-HOG-AFRICAN` 2019-01-01→2019-12-31 · 364 天 · 年内<br>`C-2019-CONS-BAIJIU-CORE` 2019-03-01→2020-12-31 · 671 天 · 跨年<br>`C-2019-CONS-AESTHETICS` 2020-01-01→2021-06-30 · 546 天 · 跨年<br>`RC-2020-CONS-SMALL-APPLIANCE` 2020-02-01→2021-06-30 · 515 天 · 跨年<br>`C-2020-CONS-DUTYFREE` 2020-06-01→2021-02-18 · 262 天 · 跨年<br>`C-2020-CONS-WHITE-GOODS` 2020-06-01→2021-02-28 · 272 天 · 跨年<br>`C-2020-CONS-BEAUTY-CN` 2020-06-29→2021-06-30 · 366 天 · 跨年<br>`C-2023-CONS-VALUE-RETAIL` 2023-01-01→2024-12-31 · 730 天 · 跨年<br>`RC-2024-CONS-PET-FOOD` 2024-10-01→2025-06-30 · 272 天 · 跨年 |
| 2 | 资源 | 3 簇：3–4月(n=1:2019) · 4–9月(n=1:2017) · 8–10月(n=1:2021) | 4 | 9 | 否 | `RC-2016-RES-CHEM-ENV` 2016-01-01→2016-12-31 · 365 天 · 年内<br>`RC-2020-RES-GOLD-RATES` 2019-05-01→2020-08-07 · 464 天 · 跨年<br>`C-2020-RES-NONFERROUS` 2020-04-01→2021-05-10 · 404 天 · 跨年<br>`C-2020-RES-RAREEARTH` 2020-05-01→2021-10-01 · 518 天 · 跨年<br>`C-2020-RES-LITHIUM` 2020-10-30→2021-09-13 · 318 天 · 跨年<br>`RC-2022-RES-FERTILIZER` 2021-01-01→2022-03-01 · 424 天 · 跨年<br>`C-2023-RES-COAL-DIVIDEND` 2023-08-21→2024-05-29 · 282 天 · 跨年<br>`C-2024-RES-GOLD-CB` 2024-02-01→2025-12-26 · 694 天 · 跨年<br>`C-2025-RES-COPPER` 2025-06-01→2026-01-29 · 242 天 · 跨年 |
| 3 | 电子 | 5 簇：1–6月(n=2:2015/2023) · 4–7月(n=1:2021) · 6–11月(n=1:2017) · 7–10月(n=1:2025) · 9–11月(n=1:2024) | 6 | 5 | 否 | `C-2016-PANEL-CYCLE` 2016-02-01→2017-01-31 · 365 天 · 跨年<br>`C-2019-CONSUMER-TWS` 2019-01-04→2020-07-14 · 557 天 · 跨年<br>`C-2019-SEMI-LOCALIZATION` 2019-05-16→2020-07-14 · 425 天 · 跨年<br>`C-2020-PANEL-CYCLE` 2020-06-01→2021-07-31 · 425 天 · 跨年<br>`RC-2022-SEMI-CHIPSHORTAGE` 2020-12-01→2021-12-31 · 395 天 · 跨年 |
| 4 | 汽车 | 4 簇：5–6月(n=1:2022) · 6–8月(n=3:2020/2021/2025) · 7月(n=2:2023/2024) · 8–9月(n=1:2019) | 7 | 0 | 否 | 无 |
| 5 | 医药健康 | 2 簇：2–3月(n=1:2023) · 9–10月(n=1:2023) | 2 | 4 | 否 | `C-2017-PHARMA-REVIEW` ★ 2017-10-08→2018-05-28 · 232 天 · 跨年<br>`C-2019-PHARMA-INNOV` 2020-01-01→2020-12-24 · 358 天 · 年内<br>`RC-2020-PANDEMIC` 2020-02-03→2020-12-31 · 332 天 · 年内<br>`C-2025-PHARMA-BDOUT` ★ 2025-01-01→2025-08-25 · 236 天 · 年内 |
| 6 | 高端装备 | 3 簇：1–2月(n=1:2023) · 3–7月(n=1:2024) · 8–10月(n=1:2023) | 3 | 3 | 否 | `C-2016-HIEQ-CONSTR` 2016-08-01→2021-03-31 · 1703 天 · 跨年<br>`C-2020-HIEQ-AUTOMATION` 2020-04-01→2021-06-30 · 455 天 · 跨年<br>`C-2024-HIEQ-HUMANOID-MASS` ★ 2024-09-01→2026-06-18 · 655 天 · 跨年 |
| 7 | 金融 | 4 簇：1–3月(n=1:2021) · 4–5月(n=1:2023) · 9–10月(n=1:2024) · 10–12月(n=1:2020) | 4 | 2 | 否 | `C-2024-FIN-BANK-DIVIDEND` 2024-01-01→2024-12-31 · 365 天 · 年内<br>`C-2025-FIN-INSURANCE` 2025-01-01→2025-12-31 · 364 天 · 年内 |
| 8 | 信息通信 | 3 簇：1–2月(n=1:2020) · 8–11月(n=1:2017) · 10–12月(n=1:2019) | 3 | 1 | 否 | `C-2023-COMM-OPTICAL` 2023-08-28→2024-10-07 · 406 天 · 跨年 |
| 9 | 文化传媒 | 3 簇：1–3月(n=2:2019/2022) · 3–7月(n=1:2023) · 9–12月(n=1:2021) | 4 | 0 | 否 | 无 |
| 10 | 国防军工 | 1 簇：6–8月(n=2:2020/2025) | 2 | 0 | 否 | 无 |
| 11 | 房地产 | 2 簇：5月(n=1:2024) · 11月(n=1:2022) | 2 | 0 | 否 | 无 |
| 12 | 电力设备 | 0 簇 | 0 | 2 | **是（整行仅 onset）** | `C-2020-POWER-NE` 2020-12-12→2021-10-26 · 318 天 · 跨年<br>`C-2022-POWER-GRID` 2023-01-01→2024-07-08 · 554 天 · 跨年 |
| 13 | 电力（运营端） | 2 簇：1–5月(n=1:2023) · 9月(n=1:2021) | 2 | 0 | 否 | 无 |
| 14 | 未标注大主题 | 1 簇：9–10月(n=1:2023) | 1 | 0 | 否 | 无 |

**合计**：14 行 · 37 个起始月窗口簇 · 44 个常规窗口段 · **36 个 onset** · 8 行含 onset · 1 行仅 onset（电力设备）。
★ 标记为 2026-12-13 新增的三条 Campaign。

### 1.4 三条新增 Campaign 的落点

| Campaign | 所属 macro 行 | MAIN_RISE | 日期差 | 自然年 | 精度 | 当前在地图上的呈现 |
|---|---|---|---:|---|---|---|
| `C-2017-PHARMA-REVIEW` 药械审评 | 医药健康 | 2017-10-08 → 2018-05-28 | 232 天 | 跨年 | EXACT_DATE | 9 天淡色起点 + tooltip；无胶囊 |
| `C-2025-PHARMA-BDOUT` 创新药 BD | 医药健康 | 2025-01-01 → 2025-08-25 | 236 天 | 年内 | EXACT_DATE | 9 天淡色起点 + tooltip；无胶囊 |
| `C-2024-HIEQ-HUMANOID-MASS` 人形机器人量产 | 高端装备 | 2024-09-01 → 2026-06-18（peak 2026-06-18） | 655 天 | 跨年 | EXACT_DATE | 9 天淡色起点 + tooltip；无胶囊 |

> 注意：这三条是 **对象级 onset-only**；它们所在的 `医药健康`（2 簇）/ `高端装备`（3 簇）行并非 onset-only。

---

## 二、候选画法方案

三个方案都不新增研究事实、不改 canonical export / Research 产物；
共性数据源仍是 `ThemeAnnualRow.windows` 中 `kind === 'onset'` 的段与 `AnnualWindow.mainRise`。

### 方案 A：onset 独立泳道（推荐）

**视觉效果**

- 12 个月轨道（`.sm-track`）只保留季节性窗口（`kind === 'window'`），不再让 onset 挤占季节车道；
- 在每个主题行的胶囊条下方，为含 onset 的行增加一条**独立泳道**（如 `.sm-onset-lane`），
  仍与 1–12 月横轴对齐，但视觉上明确分区（分隔线 + 标题「长周期 · 非季节性窗口」）：
  - 泳道中在起始月画一个**空心/虚线的起点刻度**（不画跨月宽度）；
  - 每条 onset 一张紧凑胶囊/条目，**逐对象列出**：
    `[跨年] 2017-10-08 → 2018-05-28 · 232 天`（`PHASE_WINDOW` 条目改为不称精确时长，只显示起止或标「粗粒度」）；
  - Rows 中 onset 较多时（消费 10、资源 9）默认折叠为「长周期对象 10 个 · 展开」，
    展开后逐条列；不按月汇总、不显示月度次数。
  - `电力设备` 行不再只显示空态，而是展示 2 条长周期对象。
- 新增一个纯派生 helper（建议扩展 `monthlyWindowClusters.ts`，或新增
  `longCycleOnsets.ts`）：`longCycleOnsetsOf(row)` → 每条含
  `object / mainRise / startMonth / startYear / endYear / durationDays / crossYear / precision`；
  排序按真实 start 升序（确定性）。

**跨年怎么表达**

- **不在 1–12 月轴上拉伸**（否则等于把跨年长周期伪装成年内窗口）；
- 用**完整起止日期 + `跨年` 徽标**表达：如 `2024-09-01 → 2026-06-18 · 655 天 · 跨年`；
- 起点刻度只落在起始月；不征服后续年份，延续信息放在文字和徽标中。

**对「n 与年份摊开」语义的影响**

- 窗口簇、n、年份摊开、`thin` 判定、`span` 全部不变：
  onset 仍不进入 `windowClustersOf`、不进入 n、不进入 `themeSeasonality`；
- 泳道不是「窗口」，不能显示 `n=` / 「仅出现过 N 年」；应使用独立表述
  「长周期对象 N 个（不参与季节性窗口 n）」；
- 行顶「历史 N 次 · 覆盖 N 年」仍是包含 onset 的既有对象计数，不因本方案改变（不要把它改成「窗口数」）；
- ★ 需明确 `themesOverlappingMonth` 的既有行为：它目前把 onset 的 9 天标记也算进「本月在窗主题」。
  方案 A 若把 onset 从主轨道移出，建议二选一并在实施前确认：
  1. 保持 `firstScreen.ts` 计数不变（页头已有「（长周期起始）」标注），只加独立泳道；改动面最小；
  2. 让「在窗」只计 `kind === 'window'`，另给「本月长周期起始」独立计数（需同步改 `firstScreen.ts` 与页头/位置带）。

**改动面**

- 数据层：`src/data/timeline/monthlyWindowClusters.ts`（新增 `LongCycleOnset` / `longCycleOnsetsOf`，纯派生）
  + `src/data/timeline/__tests__/monthlyWindowClusters.test.ts`（或新测试文件）；
  - 若选口径 2：`src/data/timeline/firstScreen.ts`、`src/components/FirstScreen/__tests__/firstScreen.test.tsx`。
- 组件层：`src/components/SeasonalMap/SeasonalMap.tsx`
  - `packLanes` / 主轨道只处理 `kind === 'window'`；
  - 新增 onset 泳道渲染、折叠/展开、`onOpenObject` 点击（复用现有回调）；
  - 若折叠，注意不要用会匹配 `/class="sm-row/` 的类名（现有 `seasonalMap.test.tsx` L237 用该正则数行数）。
- 样式层：`src/styles.css`（新增 `.sm-onset-lane` / 刻度 / 胶囊 / 跨年徽标；不改成热力色阶）。
- 测试：
  - 新增数据口径测试：onset 不进 n；`longCycleOnsetsOf` 逐条返回起止 / `crossYear` / 精度；消费 10、资源 9、电力设备 2；
  - `src/data/timeline/__tests__/seasonalMap.test.tsx`：保留 L138–169 的「不铺满首页」断言；补「主轨道只有 win」与「onset 泳道存在但不在 cluster 列表」；
  - `src/components/SeasonalMap/__tests__/monthAxisDrilldown.test.tsx`：点 onset → 进入对象；断言泳道无 `n=`/概率措辞；
  - 若选口径 2：`firstScreen.test.tsx` 的「位置带与地图同源」断言同步调整。
- **不改**：`themeAnnualWindow.ts` 的投影规则、`themeSeasonality.ts`、`externalThemeComparison.ts`、任何 Research 产物。

---

### 方案 B：主题行内画跨月条带

**视觉效果**

- 在现有 `.sm-track` 的季节性车道里，给 onset 画一条从起始月到结束月的**连续长条带**
  （跨年部分按年裁剪 / 或统一画到 12 月底并在右端加「→ 继续」箭头）；
- 为与 `.sm-bar.win` 区分，需用斜纹 / 虚线描边 / 低透明度，并在条带上标「长周期 · 跨年」；
- 代价：长条带会占用现有最多 4 条车道（`MAX_LANES=4`），36 条长周期会挤占季节窗口车道或彼此遮挡。

**跨年怎么表达**

- 1–12 月轴只能表示**单年**，无法真实表达多年跨度：
  - 方案 B1：每年生成一段 `window` 风格条带 → 违反现有「不为中间年份重复生成 onset / 不制造虚假密度」；
  - 方案 B2：只画起始年到 12 月并加箭头 + 文字注记 → 条带右端会被误读为「12 月结束」，需要额外解释。

**对「n 与年份摊开」语义的影响**

- 若只改视觉宽度、不改 `AnnualWindow`：
  - `windowClustersOf` 仍会过滤掉 onset，n 与年份摊开在数据上不变；
  - 但视觉上与季节窗口共用同一轨道与同一宽度语义，**会让长周期看起来像一条更长的季节性窗口**，
    薄样本（多数 n=1 簇）被「长条 = 更强」误读；`n` 与年份摊开反而失去视觉对应。
- 若改 `projectMainRise` 的 `endFrac` 或增加多年 segment：
  - `themesOverlappingMonth` / 位置带月份计数会变化（onset 覆盖的每个月都可能被算成「本月在窗」）；
  - `externalThemeComparison` 消费 `row.windows`（消费测试期望 14 段、医药健康 6 段），
    段数变化会连带改测试与外部对照口径；
  - 违反现有契约测试 L145「`endFrac - startFrac < 0.05`」与 L157–169「多年大周期只出现一次起始标记」。

**改动面**

- 若做 **B2（仅视觉加宽）**：
  - `SeasonalMap.tsx`：onset 条带渲染、车道打包、tooltip/图例；
  - `styles.css`：斜纹/箭头/多段样式；
  - 需更新 `seasonalMap.test.tsx` 的 onset 宽度断言（L138–146、L157–169）；
  - `themeSeasonality.ts` 不用改；`firstScreen.ts` 若按 `AnnualWindow` 比例判定仍只覆盖原 9 天起点，
    可能与该视觉条带不一致（位置带与地图脱节）。
- 若做 **B1（多年多段）**：
  - `themeAnnualWindow.ts`（投影逻辑、`AnnualWindow` 语义、可能的 kind 扩展）；
  - `firstScreen.ts`、`externalThemeComparison.ts` 及其测试（段数/年份计数全变）；
  - `monthlyWindowClusters.ts` 需继续排除新段类型，相关测试全改；
  - `seasonalMap.test.tsx`、`externalThemeComparison.test.ts`、`firstScreen.test.tsx`、
    `monthAxisDrilldown.test.tsx`。
- **语义风险最大，改动面也最大；不推荐。**

---

### 方案 C：只标起点月 + 时长注记

**视觉效果**

- 保留现有轨道上的淡色 onset 起点（9 天标记），不新增独立泳道；
- 在主题行胶囊条下方补一行/一组**文字注记**（或可展开的列表）：
  `长周期起点：2017-10-08 → 2018-05-28 · 232 天 · 跨年`；
- `电力设备` 行把空态文案替换为 2 条长周期注记；
- 消费 / 资源这类 onset 多的行需折叠，避免 10 行文字把行高撑爆。

**跨年怎么表达**

- 完全靠文字：完整起止日期 + `跨年` 徽标；月份轴上仍只在起始月有一个刻度。

**对「n 与年份摊开」语义的影响**

- 与方案 A 相同：n / 年份摊开 / 集中度都不变；onset 不进入聚类、不显示 n；
- 风险低于 B，但**空间可见性最弱**：3 条新 Campaign 仍只是极窄淡色起点，除非用户看文字或展开，
  否则「在地图上看不见」的问题只解决了一半。

**改动面**

- 数据层：`monthlyWindowClusters.ts` 新增 `longCycleOnsetsOf`（同方案 A 的 helper）
  + `monthlyWindowClusters.test.ts`；
- 组件层：`SeasonalMap.tsx` 胶囊区（或行内注记区）+ `styles.css`；
- 测试：`seasonalMap.test.tsx`（渲染契约）、`monthAxisDrilldown.test.tsx`（可选点击对象）；
- 不改 `themeAnnualWindow.ts` / `themeSeasonality.ts` / `firstScreen.ts` / `externalThemeComparison.ts`。
- 改动面最小，但解决程度也最小。

---

## 三、推荐：方案 A（onset 独立泳道）

理由：

1. **语义正确**：长周期（>183 天）与年内季节性窗口是两类不同的历史事实；
   方案 A 在结构上分开（独立泳道、独立表述、不参与 n），
   避免把「2016–2021 工程机械」这样的趋势硬塞进 12 个月里。
2. **真正解决可见性**：`电力设备` 不再是一行空胶囊；
   `药械审评 / 创新药 BD / 人形机器人量产` 三条新 Campaign 各有一条带完整起止与跨年标识的记录。
3. **跨年诚实**：不在 1–12 月轴上画跨年宽度，只用起止日期 + `跨年` 徽标；
   不需要改变 `projectMainRise` 的投影结构。
4. **对既有口径扰动可控**：不改 `themeAnnualWindow` / `themeSeasonality` / `externalThemeComparison`；
   n、年份摊开、行顶计数、外部对照、位置带都能保持现状（除是否把 onset 计进「本月在窗」这一处需明确）。
5. **可渐进**：先做泳道 + 逐条胶囊（默认折叠），后续若要增强可加展开详情，不动研究层。

方案 B 被否决的原因：跨年投影在单年轴上天然失真，且「长条带」会直接破坏
「n ≤ 2 不得看起来像规律」的视觉前提；方案 C 被否决的原因：改动虽小，但空间可见性不足，
对 `电力设备` 和三条新 Campaign 的发现帮助有限，且大量文字注记会让行高失控。

---

## 四、最大翻车风险与护栏

### 4.1 最大风险：跨年长周期被看成「年内季节性窗口」

**具体场景**

- 独立泳道仍与 1–12 月横轴对齐；如果：
  - 用与季节窗口相同的实心主题色 / 宽度语义；或
  - 按起始月聚合（例如「9 月长周期起点 2 个」）并给个小数字；或
  - 把 onset 胶囊放进现有 `.sm-cluster-strip` 与窗口胶囊并排；
  那么用户很容易把「长周期对象在 9 月起步」读成「9 月是一个规律性窗口」。
- 实测数据里这种混淆有真实土壤：
  - `医药健康` 既有 2 个 n=1 的窗口簇（2–3 月、9–10 月），又有 4 个 onset；
  - `消费` 有 4 个 n=1 的窗口簇，又有 10 个 onset；
  - 大多数簇 n=1，任何视觉上的「叠加 / 合并」都会把薄样本放大成看似重复的规律。

**护栏（实施时必须同时满足）**

1. **逐条对象、绝不按月聚合**：一个 onset 一条记录；不显示 `n=`、不显示「出现 N 年」、不算百分比。
2. **视觉从属且形状不同**：空心/虚线刻度 + 文本胶囊，不用实心长条、不用热力深浅、不用「更强/更宽」暗示。
3. **跨年必须明说**：每条带真实 `YYYY-MM-DD → YYYY-MM-DD`、`跨年` 徽标；
   不允许只在轴上画一条到年末的带子。
4. **与窗口胶囊物理分离**：独立泳道 + 独立标题/图例（写明「长周期主要炒作，非季节性窗口」），
   不混入 `.sm-cluster-strip`、不参与 `thin` 判定。
5. **精度诚实**：31/36 条 `MAIN_RISE` 精度为 `PHASE_WINDOW`；按 `lifecycleDuration.ts`
   不给出「精确时长」，只显示起止日期（或明确标「粗粒度」）；不得把日历天差冒充精确研究时长。
6. **文案护栏延续**：本层仍不出现概率 / 胜率 / 推荐分 / 预测 / 评分 / 排名；
   不把长周期对象称作「机会」「值得关注」。
7. **回归测试钉死**：onset 不进入 `windowClustersOf` 的 n；onset 不少于 3 条关键样例
   （药械审评、创新药 BD、人形机器人量产）必须出现在泳道且带跨年标识；
   `电力设备` 必须有 2 条长周期条目；`seasonalMap.test.tsx` 的「不铺满首页 / 无概率词」保持通过。

### 4.2 次要风险

- **高度与噪音**：消费 10 条、资源 9 条；默认折叠 + 展开，避免主地图被长周期列表淹没。
- **计数口径漂移**：不要为了「让长周期显示」而把 onset 加进 `windowClustersOf` 或 `n`；
  不要改行顶「历史 N 次 · 覆盖 N 年」的定义。
- **位置带与地图不一致**：若采用「主轨道移除 onset」的视觉分离，
  务必同步决定 `themesOverlappingMonth` 是否仍计 onset 的 9 天标记（见 §二 方案 A），
  否则会出现「地图上本月看不到任何窗口，但位置带说本月在窗」的口径错觉。
- **不改研究层**：本文所有方案都只消费既有 `AnnualWindow.mainRise`，不新增日期、不补造尾段；
  `UNKNOWN / NOT_AVAILABLE / INSUFFICIENT` 仍是合法状态。

---

## 五、不实施声明与后续验证清单

- 本次只新增本设计文档；**不修改** `src/`、`exports/`、`research/`、contracts 或测试。
- 将来若实施，优先按方案 A 的最小版本落地：
  1. 先加 `longCycleOnsetsOf` 纯派生（含 `crossYear` / `durationDays` / `precision`）+ 单元测试；
  2. 再在 `SeasonalMap` 行内加独立泳道 + 折叠列表 + 点击进入对象；
  3. 跑 `npm test` 全量测试，重点核对：
     - `monthlyWindowClusters.test.ts`（onset 不进 n；n / 年份摊开口径不变）；
     - `seasonalMap.test.tsx`（不铺满首页；DOM 行数；无概率词）；
     - `monthAxisDrilldown.test.tsx`（窗口下钻链路不变；新增 onset 下钻）；
     - 若改位置带口径：`firstScreen.test.tsx`（位置带与地图同源）。
