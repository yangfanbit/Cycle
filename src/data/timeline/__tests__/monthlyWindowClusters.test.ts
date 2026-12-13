import { describe, expect, it } from 'vitest';
import { researchTimelineSource } from '../timelineAdapter';
import { seasonalMapRows, themeAnnualRowsOf, type ThemeAnnualRow } from '../themeAnnualWindow';
import {
  clusterMonthLabel,
  clusterSampleLabel,
  clusterSpanLabel,
  clusterYearsLabel,
  windowClustersOf,
} from '../monthlyWindowClusters';

/**
 * 月份轴窗口聚类口径（2026-12-12 · 第一视觉）。
 *
 * 锁定的不是「某个主题应该长什么样」，而是三条**可复算**的规则：
 *   ① 一个窗口 = 一个**起始月**（不把相邻月份链式并成一整年）；
 *   ② n = 该窗口覆盖的**年份数**（同年多个对象仍记 1 年）；
 *   ③ onset（长周期起始）不参与窗口聚类，也不计入 n。
 */
const rows = seasonalMapRows(themeAnnualRowsOf(researchTimelineSource()));

function rowOf(label: string): ThemeAnnualRow {
  const row = rows.find((r) => r.label === label);
  if (!row) throw new Error(`missing row: ${label}`);
  return row;
}

describe('月份轴窗口聚类：口径与样本表述', () => {
  it('★ 汽车：按起始月分成 4 个窗口，6 月窗口 n=3（2020 / 2021 / 2025）', () => {
    const clusters = windowClustersOf(rowOf('汽车'));
    expect(clusters.map((c) => c.startMonth)).toEqual([5, 6, 7, 8]);
    const june = clusters.find((c) => c.startMonth === 6)!;
    expect(june.years).toEqual([2020, 2021, 2025]);
    expect(june.n).toBe(3);
    expect(june.thin).toBe(false);
    expect(clusterMonthLabel(june)).toBe('6–8月');
    expect(clusterSampleLabel(june)).toBe('在 3 个年份出现');
    expect(clusterYearsLabel(june)).toBe('2020 · 2021 · 2025');
  });

  it('★ 资源：相邻月份不链式合并；薄样本必须显式说「仅出现过」', () => {
    const clusters = windowClustersOf(rowOf('资源'));
    // 3 月 / 4 月 / 8 月是三个独立起始月窗口，不能并成 3–10 月
    expect(clusters.map((c) => c.startMonth)).toEqual([3, 4, 8]);
    const march = clusters.find((c) => c.startMonth === 3)!;
    // ★ 2026-12-13：铜的 2024-03 段已并入 2025-06 新结构，3 月只剩 2019 响水染料冲击。
    expect(march.years).toEqual([2019]);
    expect(march.thin).toBe(true);
    expect(clusterSampleLabel(march)).toBe('仅出现过 1 年');
    const april = clusters.find((c) => c.startMonth === 4)!;
    expect(april.n).toBe(1);
    expect(clusterSampleLabel(april)).toBe('仅出现过 1 年');
  });

  it('★ 每个年内常规窗口恰好归入一个聚类；onset 不参与', () => {
    for (const row of rows) {
      const clusters = windowClustersOf(row);
      const clustered = clusters.reduce((sum, c) => sum + c.windows.length, 0);
      const regular = row.windows.filter((w) => w.kind === 'window').length;
      expect(clustered, `${row.label} 常规窗口数应守恒`).toBe(regular);
      for (const c of clusters) {
        for (const w of c.windows) expect(w.kind).toBe('window');
      }
    }
  });

  it('★ n 是年份数，不是对象条数；同年多对象仍记 1 年', () => {
    for (const row of rows) {
      for (const c of windowClustersOf(row)) {
        expect(c.n).toBe(new Set(c.years).size);
        expect(c.occurrences).toBeGreaterThanOrEqual(c.n);
      }
    }
  });

  it('★ 跨度 ≥ 4 个月只写「跨 N 个月」，不冒充集中窗口', () => {
    const june = windowClustersOf(rowOf('汽车')).find((c) => c.startMonth === 6)!;
    expect(clusterSpanLabel(june)).toBeNull(); // 6–8 月，跨 3 个月
    const broad = windowClustersOf(rowOf('资源')).find((c) => c.startMonth === 4)!;
    expect(clusterSpanLabel(broad)).toBe('跨 6 个月');
  });
});
