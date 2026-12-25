---
status: current
owner: AI-analysis
date: 2026-12-25
supersedes: null
---

# 独立复核：`new_theme_radar` current 别名 v0_9 → v0_12 切换

> | 项目 | 值 |
> |---|---|
> | 性质 | **只读独立复核**：未参与实现；按 5 条待验证声明逐条自查代码 / 数据 / 构建产物，未修改被复核代码与数据，未 commit / push |
> | 基线 | `HEAD a3cc2bc` + 工作树未提交改动（工作树中另有并行产品任务，未计入本报告问题） |
> | 复核对象 | ALIAS_SET seq 435 / 436、`src/data/artifacts.generated.ts`、`src/components/NewThemeRadar/NewThemeRadarSection.tsx`、`research/current/new_theme_radar_v0_12_{view,evidence}.json`、`dist/` 构建产物 |
> | 方法 | 自写独立 Python 脚本（不依赖被复核方的 `--check` 结论）逐文件重算 436 个事件哈希链、逐文件回 `git show HEAD:` 比对旧字节、独立重算产物 sha256、全仓库与 `dist/assets/*.js` 字符串扫描、逐行阅读组件渲染分支与文案 |

---

## 〇、结论

**可验收。** 5 条声明全部 **PASS**（其中第 3 条附非阻断说明，见下）；无阻断性返工项。

| # | 待验证声明 | 判定 | 一句话依据 |
|---|---|---|---|
| 1 | 仅新增 2 条 `ALIAS_SET`（435 view / 436 evidence），`previous=v0_9`，`through_seq=436`；哈希链自 428 之后未断、旧事件字节未改 | **PASS** | 独立重算 436/436 连续、0 断链；435/436 `prev_event_sha256` 分别等于 434/435 实际文件 sha；434 个已在 Git 中的事件与 `HEAD` 逐字节一致（0 差异）；`state.json` head 与重算一致 |
| 2 | `artifacts.generated.ts` 两个 radar 条目指向 v0_12 且 sha256 与磁盘一致；v0_9 三文件字节未变 | **PASS** | 两个 sha256 与磁盘逐字节重算一致（`fab685…` / `909b96…`）；v0_9 三个文件相对 `HEAD` 均 `unchanged: True` |
| 3 | 产品不再有任何路径显示旧不可复现数值；AEB 三数不再出现；无 `?? 0` / `|| 0` 兜底 | **PASS（附注）** | `src` 无三个数；v0_12 中 AEB 三数为 `null` + `NOT_AVAILABLE_IN_VINTAGE`；`dist` 中 AEB 对象内三数 0 次命中、整包命中均来自无关行情数组 / 另一事件；`?? 0` 仅用于汇总计数且不涉及不可得观察 |
| 4 | `NOT_AVAILABLE_IN_VINTAGE` 渲染分支独立于普通「行情不可核验」分支 | **PASS** | 渲染为独立三选一分支（`OBSERVED` / `isVintageMissing` / 其他），带新属性 `data-market-unavailable` 与新文案，不复用旧分支 |
| 5 | 文案不含概率、推荐、买卖措辞 | **PASS** | 新增文案只陈述数据版本与不可得事实；组件中出现的「概率 / 买卖」均为既有否定式免责声明，非新增、非推荐 |

---

## 一、声明 1：账本事件与哈希链

### 独立重算方法

自写脚本遍历 `research/ledger/events/*.json`（按文件名排序），从 genesis `64×"0"` 起逐文件重算 `sha256(raw)`，检查序号连续、`seq`/`type` 与文件名一致、`prev_event_sha256 == 上一文件实际 sha`、无 BOM / 无 CR / 以 LF 结尾；并逐个把 Git 已跟踪的旧事件与 `git show HEAD:<path>` 做字节比对。

### 实测结果

- 事件文件总数 **436**，首 `000001-VINTAGE_REGISTERED.json`，尾 `000436-ALIAS_SET.json`；序号 1..436 连续，**0 处断链**，格式（无 BOM / LF / 结尾换行）全部通过。
- `000434-ARTIFACT_RETRACTED.json` sha256 = `beda18fe2d7071fd2a66f9011f89505626f74b871daf600a44d14676c862ce06`。
- `000435-ALIAS_SET.json`：`artifact_id=new_theme_radar_view`、`alias=current`、`previous=v0_9`、`label=v0_12`、`prev_event_sha256=beda18fe…`（与 434 实际 sha 一致）；文件 sha256 = `e57f1358c343f719f8b92527f756d18bf29acefb017de7334183677fe2aaba48`。
- `000436-ALIAS_SET.json`：`artifact_id=new_theme_radar_evidence`、`alias=current`、`previous=v0_9`、`label=v0_12`、`prev_event_sha256=e57f1358…`（与 435 实际 sha 一致）；文件 sha256 = `1b01793e887f0fd5ed998cac2b2cdedc65067025a873f5cf811f740cf3a20b74`。
- 独立重算 head = `1b01793e…0b74`，与 `research/registry/state.json` 的 `head_event_sha256`、`through_seq=436`、`event_count=436` 一致；`research/registry/current.json` 中两个 artifact 的 `current` 均解析到 v0_12（seq 435 / 436，sha 与磁盘文件一致）。
- 旧事件字节未改写：`git ls-files research/ledger/events` 共 434 个文件，逐文件与 `HEAD` 比对 **0 个不一致**；`git status` 在 `research/ledger` 下只多出 435 / 436 两个未跟踪文件，没有已跟踪事件被修改。
- 补充：只读调用 `ledger.validate_ledger` 同样返回 `fails=[]`、`warns=[]`（仅作旁证，不作为本报告判据）。

**判定：PASS。**

---

## 二、声明 2：访问层条目与旧版字节

- `src/data/artifacts.generated.ts`（头部 `through_seq=436, head=1b01793e…`）：
  - `export const loadNewThemeRadarEvidence = () => import('@current/new_theme_radar_v0_12_evidence.json')`
  - `export { default as newThemeRadarView } from '@current/new_theme_radar_v0_12_view.json'`
  - `ARTIFACT_META.new_theme_radar_v0_12_view`：`label=v0_12`、`sha256=fab685cb0f7557ab754b1cf17cbee273cbcb296fb0f04f2ab6bed2e29a46929e`
  - `ARTIFACT_META.new_theme_radar_v0_12_evidence`：`label=v0_12`、`sha256=909b969281ac04f11b1f82a02e9c67484d979139e16948f8fa1fff2574982127`
- 磁盘逐字节重算：
  - `research/current/new_theme_radar_v0_12_view.json`：599,799 B，sha256 = `fab685cb0f7557ab754b1cf17cbee273cbcb296fb0f04f2ab6bed2e29a46929e`，无 CR（LF）
  - `research/current/new_theme_radar_v0_12_evidence.json`：347,021 B，sha256 = `909b969281ac04f11b1f82a02e9c67484d979139e16948f8fa1fff2574982127`，无 CR（LF）
  - 两处与 `ARTIFACT_META` 完全一致。
- v0_9 三个文件与 `git show HEAD:...` 逐字节比对：
  - `research/current/new_theme_radar_v0_9_view.json`：536,682 B，sha `8b31455879e2ac8c7d5ab733fc10f895258ca0019cf396f503be3928e3591b9d`，`unchanged_vs_HEAD: True`
  - `research/current/new_theme_radar_v0_9_evidence.json`：311,261 B，sha `0c9d62aa423d155727a46ae6f21b12b863060cc22e76593526a40659b9af93d5`，`unchanged_vs_HEAD: True`
  - `research/current/new_theme_radar_v0_9.json`：861,794 B，sha `e9a8dcf871cecd930f3507da410c37f5f8ebb15a142111890b4749171433bf81`，`unchanged_vs_HEAD: True`
- 消费清单同步：`contracts/consumption_manifest.json` 与 `contracts/consumption_registrations.json` 已将 radar 两个 key/文件 sha 指向 v0_12。

**判定：PASS。**

---

## 三、声明 3：旧不可复现数值不再显示，且无 0 兜底

### 3.1 AEB 事件在 v0_12 中的实际数据

`EVT-MIIT_KJS-eb49da20088b`（工信部 AEB 强标征求意见）：

- `status = INSUFFICIENT`
- `markets[0]`：`board_series = CPT_qcdz`、`board_name = 汽车电子`、`relation = PROXY`，`window = null`、`board_ret_pct = null`、`bench_ret_pct = null`、`excess_pp = null`、`drift = null`、`assessment = null`
- `status = NOT_AVAILABLE_IN_VINTAGE`、`vintage_observation_status = NOT_AVAILABLE_IN_VINTAGE`、`vintage_id = HS-2026-12-11`、`missing_reason = SERIES_ABSENT_IN_VINTAGE`

旧 v0_9 中的 `-5.88% / -1.64% / -4.24pp` 在 v0_12 的该事件对象中完全不存在。另一条受影响事件 `EVT-MIIT_KJS-33087bf6df99`（`CPT_zjqrgn`）同样为 `NOT_AVAILABLE_IN_VINTAGE`；全 v0_12 共 2 条该状态观察。

### 3.2 全仓库扫描（排除 `dist` / `.git` / `node_modules`）

- `src/`：**没有任何文件**包含 `-5.88`、`-1.64`、`-4.24`。
- `src` 中对 radar 的引用只有 `src/data/artifacts.generated.ts`（v0_12）、`src/components/NewThemeRadar/NewThemeRadarSection.tsx`（经访问层取 v0_12）、`src/components/NewThemeRadar/__tests__/newThemeRadar.test.tsx`（直读 v0_12）；无任何 `new_theme_radar_v0_9` 引用。`src/data/artifacts.ts` 只做 `export * from './artifacts.generated'`。
- `research/current/workbench_index_v0_1.json` 含该事件 id 与 `status: WATCH`，但**不含**这三个数值。
- `research/current/new_theme_radar_v0_12_view.json`：`-5.88` 与 `-4.24` 0 次；`-1.64` 1 次，属另一条事件（`BK881145` 的 `bench_ret_pct`），与 AEB 无关。
- 历史/归档产物中仍保留旧数值：`research/current/new_theme_radar_v0_9{,_view}.json`、`new_theme_radar_v0_10*`、`new_theme_radar_v0_11*` 以及 `research/archive/`、`research/research/reports/` 下若干历史文件。这符合「历史版本逐字节保留、不删除」规则；它们**不在产品导入/显示路径上**（见上一条）。

### 3.3 构建产物扫描（`dist/assets/*.js`）

- `main-DkS8uGjW.js` 中 AEB 事件对象（`markets:[...]`）实际内联为 `window:null, board_ret_pct:null, bench_ret_pct:null, excess_pp:null, drift:null, status:"NOT_AVAILABLE_IN_VINTAGE", vintage_id:"HS-2026-12-11"`：
  - 该事件对象内 `-5.88` 0 次、`-1.64` 0 次、`-4.24` 0 次；
  - 该事件对象内含 `NOT_AVAILABLE_IN_VINTAGE` 5 次、`HS-2026-12-11` 4 次、`INSUFFICIENT` 1 次。
- 整个 `main` 包中三个数的命中经逐条查看均为**无关来源**：`-5.88` 2 次均为 K 线 `rel_strength_20:-5.88`；`-4.24` 3 次均为 K 线 `ret_20_pct:-4.24`；`-1.64` 7 次中 6 次为 K 线 / 快照数据，1 次为 v0_12 另一条事件 `BK881145` 的 `bench_ret_pct:-1.64`（不是 AEB）。
- `new_theme_radar_v0_12_evidence-*.js`：三个数均 0 次；`workbench-*.js` 仅 1 次 `-5.88`，上下文为能源金属 `excess_20_pp`，与 radar 无关。
- `dist` 全部 JS 中无 `new_theme_radar_v0_9` 字符串；`main` 与 `new_theme_radar_v0_12_evidence` 均含 `HS-2026-12-11`，`main` 含 `当前数据版本不可得`（3 次）。构建产物时间 2026-12-25 22:53（晚于事件时间），内容已反映 v0_12。
- 说明：`dist` 内字符串扫描命中的是弱证据，但同时已核对内联数据的实际字段（null + 新状态），二者互相印证。

### 3.4 `?? 0` / `|| 0` / 默认值兜底检查

- `NewThemeRadarSection.tsx` 中 `?? 0` 共 5 处，全部位于**顶部骨干汇总计数**（第 604–610 行）：
  - `doc.summary.by_nature.{NEW_CATALYST,ROUTINE_RECURRING,BACKGROUND,UNCLASSIFIED} ?? 0`
  - `c.by_time_certainty.{EXACT,CONSERVATIVE,UNCERTAIN} ?? 0`
  - 两处外层均有对象存在性守卫；v0_12 中 `by_nature` 与 `by_time_certainty` 键齐全，兜底不会触发；且它们统计的是事件性质 / 时点分类条数，与不可得观察数值无关。
- `|| 0`：0 处。
- 行情数值渲染：`num()` 对 `null/undefined/NaN` 返回 `'—'`，不会变成 0；`NOT_AVAILABLE_IN_VINTAGE` 分支根本不渲染窗口 / 交易日 / 板块收益 / 基准收益 / 超额。
- 其他默认值均为文字占位（如 `generated_at ?? '未记录'`、`source_artifact ?? 'new_theme_radar_v0_12.json'`），不涉及把不可得数值变成 0。
- **附注（非阻断）**：v0_12 数据层为两条不可得观察保留了 `observation_trading_days: 0`（同时 `board_ret_pct/bench_ret_pct/excess_pp` 均为 `null`）；产品渲染分支不显示该字段（测试亦断言不出现交易日 / 窗口 / 超额 / 板块数值）。当前不影响产品显示，但若后续有消费方按数值直接读取 `observation_trading_days`，需注意它不是「0 个交易日」的观测值。

**判定：PASS（附注如上，不影响验收）。**

---

## 四、声明 4：`NOT_AVAILABLE_IN_VINTAGE` 独立渲染分支

`src/components/NewThemeRadar/NewThemeRadarSection.tsx` 第 387–413 行为三选一三元分支：

1. `m.status === 'OBSERVED'` → 旧数值展示（窗口 / 交易日 / 板块 / 沪深300 / 超额 / drift / assessment）；
2. `isVintageMissing(m)`（`m.status === 'NOT_AVAILABLE_IN_VINTAGE'` 或 `m.vintage_observation_status === 'NOT_AVAILABLE_IN_VINTAGE'`）→
   `<span className="ntr-unavail" data-market-unavailable="NOT_AVAILABLE_IN_VINTAGE">`
   输出「`当前数据版本不可得`：概念篮子数据在当前数据版本不可得（数据版本 `HS-2026-12-11`，未用代理或今日成分补造）· SERIES_ABSENT_IN_VINTAGE」；
3. 其他状态 → 旧文案「行情不可核验（{m.gaps?.[0] ?? '原因未记录'}）」。

分支条件、DOM 属性（`data-market-unavailable="NOT_AVAILABLE_IN_VINTAGE"`）、文案均与旧「行情不可核验」分支分离，未复用旧文案。此外区块级还有：

- `data-data-vintage="HS-2026-12-11"`（由 `vintageIdOf` 从逐条观察 `vintage_id` 回退取得，因 v0_12 view 顶层无 `data_vintage`）
- `data-vintage-note="1" data-vintage-missing="2"` 的数据版本说明（2 条概念篮子观察缺行情、逐条显示不可得、不用代理板块或今日成分补造、不按 0 计入核验）

**判定：PASS。**

---

## 五、声明 5：文案不含概率 / 推荐 / 买卖措辞

- 新增文案（组件第 201–230、404–410、580–589 行及数据层 `gaps` / `missing_reason` / `status_legend`）只包含「当前数据版本不可得」「概念篮子数据在当前数据版本不可得」「未用代理或今日成分补造」「不按 0 计入核验」「数据版本 HS-2026-12-11」「SERIES_ABSENT_IN_VINTAGE」等事实陈述，无概率、推荐、买卖、买入、卖出、胜率、建议关注、目标价措辞。
- 组件内检索到的「概率 / 买卖」仅 2 处，均为**既有**否定式免责声明（本轮 diff 未改动）：
  - 第 571 行：「不含打分、概率、收益排序或交易信号；不是买卖建议」
  - 第 635 行：「结果待人工复核，不含打分、概率或买卖建议」
  「建议」其余命中为文档类型「提案/建议答复」及注释「不得写成…建议关注」，非推荐措辞。
- 数据侧：v0_12 view 中「概率」1 次位于 `rules.not_scored`（否定式免责）、「目标价」5 次均为政策名「棉花目标价格」，非目标价推荐。

**判定：PASS。**

---

## 六、范围外观察（不影响本报告判定）

1. `research/migrations/consumption_map_v0_1.json` 的 `new_theme_radar` 条目已加入 `upgrade_decision_2026_12_25` 并更新 `current` 为 v0_12，但仍保留切换前写的描述性 `evidence` 文本（其中提到「`src/data/artifacts.ts:34` 指向 v0_9」「v0_12 未被产品 import」）。这是历史说明字段，不参与运行时/门禁消费，但可能误导后续阅读者；建议后续另开任务决定是否标注为「切换前快照」。
2. `research/registry/state.json`、`current.json`、消费清单等随切换同步更新，属预期；`contracts/consumption_registrations.json` 已追加 v0_12 登记。
3. 未运行 `vitest` / `tsc` / 构建（避免写入工件影响并行任务）；本报告结论基于独立数据重算、代码逐行阅读与对现有 `dist` 产物的字符串/对象核对。

---

## 七、最终结论

**可验收。** 5 条声明全部 **PASS**（第 3 条带非阻断附注）。`new_theme_radar_view` / `new_theme_radar_evidence` 的 `current` 已由 v0_9 切到 v0_12，账本哈希链完整、旧版本字节未动、访问层与磁盘 sha 一致，旧 AEB 不可复现数值不再存在于任何产品显示路径（源码 / 当前产物 / 构建产物），`NOT_AVAILABLE_IN_VINTAGE` 有独立渲染分支与明确文案，且无概率 / 推荐 / 买卖措辞。
