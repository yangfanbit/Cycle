# 决策：第一视觉改为月份 × 主题历史分布甘特图（2026-12-28）

## 状态

已由使用者决定并落地（工作区改动，未提交）。

## 决定

ThreeC 主产品的**第一视觉**从「月份轴 37 窗口机会地图（`SeasonalMap`）」改为
「**月份 × 主题历史分布甘特图**」，数据从 THREEC-LAB 迁入。

- 数据：`month_theme_gantt@v0_1`（A 参考口径：676 波 / 336 段主题波段 / 218 行业板块 / 22 主题）。
- 产物：经 `research/governance/publish.py` 写入账本，落盘
  `research/artifacts/month_theme_gantt/77f2e1a3ea530fda99a31e01e4ed660f40ecf903282e7d0c0370787eae4a3dbd.json`，
  sha256 固定、只读；登记进 `POINTERS.json` 与消费清单，由访问层 `src/data/artifacts.ts`
  的具名 key（`loadMonthThemeGantt`）按需动态 import —— **大 JSON 不进首屏主包**。
- 生成脚本归档进 `research/scripts/lab_archive/`（`s7_month_theme.py` / `s8_month_theme_gantt.py`
  及其依赖），注明：**需 `history_scan.db`（1.7 GB，gitignored），主项目 CI 不复算**。
- **不带春节轴**：迁入时删除 `spring` / `anchors` / `summary.spring` / `theme_stats.spring_*` /
  `config.spring_note` / `counts.spring_covered`，其余数值逐项不变；页面不保留任何春节入口。
- 前端保留交互：单主题「年份 × 月份」网格（列宽按该年该月实际交易日数成比例）、22 主题总览、
  时长分档（全部 676 / 主升 ≥5 日 384 / >15 日 80 / 仅有效走出 22，并注明有效走出是
  **A 参考口径**而非簇口径的 75）、覆盖分摊副视图（单位「波段-月」）、点击任一条或格子看明细
  （年份 / 起止 / 高潮日 / 主升持续天数 / 最高板 / 主升涨幅 / C1C2C3 / PIT 快照日期与相关度 / 代表个股）。
- 页面固定声明：**历史分布，不是概率也不是规律；板块与主题归属为 PIT 收益相关性近似 +
  人工归并，非官方分类。** 行级可信度如实为 `UNKNOWN`，不生成概率 / 胜率 / 预测。
- 旧 `SeasonalMap` **移除而不是并存**：删除 `src/components/SeasonalMap/SeasonalMap.tsx` 及
  其专属下钻测试；其余视角语义不变。

## 理由

1. **旧 37 窗口本质上没有分母**：现有季节性地图的 37 个窗口里 **36 个 n≤2**，
   窗口计数无法支撑任何稳定比较；继续作为第一视觉会让用户把薄样本当成规律。
2. **新图把样本与分布摊开**：676 波逐条落在「年份 × 月份」网格上，列宽按该年该月实际
   交易日数成比例（2 月更窄），覆盖分摊副视图给出「波段-月」的单位与合计，
   分档开关把全部 / 主升 ≥5 日 / >15 日 / 有效走出分层呈现。
3. **THREEC-LAB 已给出更完整的历史分布**：A 参考口径覆盖 22 主题、336 段主题波段、
   218 行业板块，且保留 PIT 快照相关度与代表个股，可直接回答「历史上这种情况落在几月、
   持续多久、后来怎么走」——但仍然只是**第①层历史统计描述**。
4. **诚实声明优先**：页面固定声明「历史分布，不是概率也不是规律」，
   板块与主题归属明确为 PIT 收益相关性近似 + 人工归并、非官方分类；
   有效走出必须注明是 A 参考口径（22 波）而非簇口径的 75 波。

## 被否决的替代方案

1. **新旧两张地图并存 / 加切换开关。**
   否决原因：用户明确要求「移除而不是并存，不留两个版本」；并存会让两个分母不同的
   月份视图互相矛盾，也违背第一视觉唯一性。
2. **迁入春节轴视图。**
   否决原因：用户已明确不要；不留半成品入口，产物中的 spring 字段一并剔除。
3. **把甘特图 JSON 静态打进主包。**
   否决原因：产物 ~454 KB；必须按需懒加载，保持首屏主包体积基本不变。
4. **把「有效走出 22」写成「有效走出 75」。**
   否决原因：75 是 B 滚动共现簇主表口径，A 参考口径逐波按 C1∧C2∧C3 重判为 22；
   两者不得混用，UI 必须写明区别。

## 边界

- 不编造：`UNKNOWN / NOT_AVAILABLE / INSUFFICIENT` 仍是合法状态；本产物未提供逐行置信度，
  UI 如实显示 `UNKNOWN`。
- 不生成 score / ranking / probability / prediction；所有概率措辞只以否定形式出现在固定声明中。
- 当前对象（CC-*）仍不与历史行并列；「当前 → 历史」仍只经冻结 SA。
- 静态部署、运行时不联网、不调用 LLM 三条不变。
- 研究侧：新增 1 个账本产物 + 归档脚本 + 迁移脚本；不改 `research/schema/schema.sql`，
  不改既有产物字节，不改判定阈值。

## 影响

- `AGENTS.md` §4：指针表新增 `month_theme_gantt | v0.1 | CURRENT`；
  §5：第一视觉定义改为月份 × 主题历史分布甘特图，旧 SeasonalMap 不得并存。
- `docs/PROJECT_STATE.md`：当前定义表同步。
- `research/current/POINTERS.json`、`research/governance/build_registry.py`、
  `research/governance/build_consumption_map.py`、`contracts/consumption_registrations.json`、
  账本事件 / 影子账本 / vintage 映射 / 消费边界报告同步。
- 前端：新增 `src/components/MonthThemeGantt/` 与 `src/data/timeline/monthThemeGantt.ts`；
  删除 `SeasonalMap.tsx`；首屏位置带改为与甘特图共用同一计数（懒加载未完成时如实显示「—」）。
- 测试契约变更：`productEntryDefinition.test.tsx` / `firstScreen.test.tsx` /
  `v026UseFlowFixes.test.tsx` / `themeRows.test.tsx` 中旧 SeasonalMap 断言改为新架构；
  新增 `monthThemeGantt.test.tsx` 锁定口径、几何、分档、覆盖分摊与点击明细。
