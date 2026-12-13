/**
 * 月份轴窗口聚类 —— 月份轴机会地图的**只读派生层**。
 *
 * ## 它回答什么
 *
 * 「同一个主题历史上**在几月反复出现**，那个窗口覆盖了哪几年，有几年样本」。
 *
 * ## 口径（全部来自既有产物，不新增研究事实）
 *
 * - 输入只取 `ThemeAnnualRow.windows` 中 `kind === 'window'` 的年内窗口
 *   （来自 Research `MAIN_RISE`，按日历年裁剪后的真实起始月）。
 * - `onset`（长周期 > 183 天）**不参与聚类**：它只标起始位置，不能当成季节窗口。
 * - **一个窗口 = 一个起始月**：同一主题在同一个日历月开始的主要炒作归为一组；
 *   窗口的月份范围取该组所有窗口 `segStart → segEnd` 的并集。
 *   按起始月分组而不是「月份区间有交集就合并」，是为了避免把
 *   「1 月一次、3 月一次、5 月一次」链式并成一整年 —— 那会把薄样本掩盖成一条大窗口。
 * - **n = 该窗口覆盖的年份数（distinct years）**，不是对象数、不是概率分母。
 *   同一年有两个对象落在同一窗口时，n 仍为 1，另以 `occurrences` 记录对象次数。
 * - `thin`（n ≤ 2）只表示「样本薄」，**不是**「规律不成立」或「没有机会」。
 *
 * ## 红线
 *
 * 不输出概率 / 胜率 / 推荐分 / 预测 / 评分 / 排名；本层只报计数。
 */

import type { AnnualWindow, ThemeAnnualRow } from './themeAnnualWindow';

export interface MonthlyWindowCluster {
  /** 行内稳定标识（同一主题下按起始月排序） */
  key: string;
  /** 窗口起始月（1–12） */
  startMonth: number;
  /** 窗口结束月（1–12，≥ startMonth） */
  endMonth: number;
  /** 覆盖的月份（闭区间展开） */
  months: number[];
  /** 覆盖的年份（升序去重）—— n 的唯一来源 */
  years: number[];
  /** 年份数（几年样本） */
  n: number;
  /** 窗口内的对象条数（同一年可能有多个对象） */
  occurrences: number;
  /** n ≤ 2：样本薄，界面必须用「仅出现过 N 年」表述 */
  thin: boolean;
  /** 月份跨度（月数） */
  span: number;
  /** 该窗口内的年内投影段（按年份升序） */
  windows: AnnualWindow[];
}

/** `YYYY-MM-DD` → 月份（1–12） */
function monthOf(iso: string): number {
  const m = Number(iso.slice(5, 7));
  return Number.isFinite(m) && m >= 1 && m <= 12 ? m : 1;
}

/**
 * 一个年内窗口段的月份区间。
 * `segEnd` 为 null 的 onset 不进入聚类；这里只处理 window 段。
 */
export function monthRangeOf(w: AnnualWindow): { startMonth: number; endMonth: number } {
  const startMonth = monthOf(w.segStart);
  const endMonth = w.segEnd ? monthOf(w.segEnd) : startMonth;
  // 跨年段本应在投影时已按年裁开；若仍出现倒序，按同月处理，不制造虚假跨度。
  return { startMonth, endMonth: Math.max(startMonth, endMonth) };
}

/**
 * 主题的月份窗口聚类（按起始月分组，确定性）。
 *
 * 排序：起始月升序。
 */
export function windowClustersOf(row: ThemeAnnualRow): MonthlyWindowCluster[] {
  const wins = (row.windows ?? []).filter(
    (w) => w.kind === 'window' && w.segStart && w.segEnd,
  );
  if (wins.length === 0) return [];

  const byStart = new Map<number, AnnualWindow[]>();
  for (const w of wins) {
    const m = monthRangeOf(w).startMonth;
    const arr = byStart.get(m);
    if (arr) arr.push(w);
    else byStart.set(m, [w]);
  }

  return [...byStart.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([startMonth, group], i) => {
      const endMonth = Math.max(...group.map((w) => monthRangeOf(w).endMonth));
      const years = [...new Set(group.map((w) => w.year))].sort((a, b) => a - b);
      const occurrences = new Set(
        group.map((w) => `${w.object.campaign_id}@${w.year}`),
      ).size;
      const months: number[] = [];
      for (let m = startMonth; m <= endMonth; m += 1) months.push(m);
      return {
        key: `${i + 1}:${startMonth}-${endMonth}`,
        startMonth,
        endMonth,
        months,
        years,
        n: years.length,
        occurrences,
        thin: years.length <= 2,
        span: endMonth - startMonth + 1,
        windows: [...group].sort(
          (a, b) => a.year - b.year || a.startFrac - b.startFrac,
        ),
      };
    });
}

/** `6–7月` / `12月`（展示用，不改变数据口径） */
export function clusterMonthLabel(c: Pick<MonthlyWindowCluster, 'startMonth' | 'endMonth'>): string {
  return c.startMonth === c.endMonth
    ? `${c.startMonth}月`
    : `${c.startMonth}–${c.endMonth}月`;
}

/**
 * 年份摊开（**必须显式列出**，不让 n 单独出现）。
 * 用 `·` 分隔，保持可换行；不合并成区间，避免把中间缺席的年份藏掉。
 */
export function clusterYearsLabel(c: Pick<MonthlyWindowCluster, 'years'>): string {
  return c.years.join(' · ');
}

/**
 * 样本表述：只有 n ≥ 3 才用「N 个年份出现」；n ≤ 2 一律显式说「仅出现过」。
 * 这是为了让 2/2 不会被读成规律。
 */
export function clusterSampleLabel(c: Pick<MonthlyWindowCluster, 'n'>): string {
  if (c.n <= 0) return '无年份样本';
  if (c.n === 1) return '仅出现过 1 年';
  if (c.n === 2) return '仅出现过 2 年（样本薄）';
  return `在 ${c.n} 个年份出现`;
}

/** 窗口跨度较大时的如实说明（避免把「全年都有」读成「集中窗口」） */
export function clusterSpanLabel(c: Pick<MonthlyWindowCluster, 'span'>): string | null {
  return c.span >= 4 ? `跨 ${c.span} 个月` : null;
}
