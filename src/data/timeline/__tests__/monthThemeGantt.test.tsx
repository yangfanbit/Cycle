// @vitest-environment jsdom
/**
 * 月份 × 主题历史分布甘特图（A 参考口径）—— 数据层 + 交互回归。
 *
 * 锁定用户验收点：
 *   · 676 波 / 336 段 / 218 板块 / 22 主题；分档 676 / 384 / 80 / 22；
 *   · 有效走出是 A 参考口径（22），不是簇口径的 75；
 *   · 不带春节轴（产物与视图均无该入口）；
 *   · 单主题年份×月份网格（列宽按该年该月实际交易日数成比例）、22 主题总览、
 *     覆盖分摊副视图（单位波段-月，合计 = 当前分档 n）；
 *   · 点击任一条或格子出现明细（年份/起止/高潮日/主升持续/最高板/主升涨幅/C1C2C3/
 *     PIT 快照日期与相关度/代表个股）；
 *   · 固定声明：历史分布，不是概率也不是规律；板块与主题归属为 PIT 收益相关性近似 +
 *     人工归并，非官方分类；行级可信度 UNKNOWN，不生成概率/胜率/预测。
 */
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { createRoot, type Root } from 'react-dom/client';
import { act } from 'react';

import { MonthThemeGantt } from '../../../components/MonthThemeGantt/MonthThemeGantt';
import {
  __setMonthThemeGanttDocForTest,
  activeThemesInMonth,
  coverageRows,
  gregLayout,
  gregRect,
  loadMonthThemeGanttDoc,
  monthThemeCountOf,
  sortedThemes,
  type GanttBucketKey,
  type MonthThemeGanttDoc,
} from '../monthThemeGantt';

let doc: MonthThemeGanttDoc;
const TODAY = '2026-12-28';
let container: HTMLDivElement;
let root: Root | null = null;

beforeAll(async () => {
  doc = await loadMonthThemeGanttDoc();
  __setMonthThemeGanttDocForTest(doc);
});

afterAll(() => {
  __setMonthThemeGanttDocForTest(null);
});

beforeEach(() => {
  container = document.createElement('div');
  document.body.appendChild(container);
  (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});

afterEach(() => {
  act(() => root?.unmount());
  root = null;
  container.remove();
  (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = false;
});

async function mount(d: MonthThemeGanttDoc = doc) {
  await act(async () => {
    root = createRoot(container);
    root.render(
      <MonthThemeGantt
        doc={d}
        state="ready"
        today={TODAY}
        monthThemeCount={monthThemeCountOf(d, TODAY)}
        monthThemeNames={activeThemesInMonth(d, TODAY)}
      />,
    );
    await new Promise((r) => setTimeout(r, 0));
  });
}

describe('月份 × 主题甘特图 · 产物口径', () => {
  it('A 参考口径计数：676 波 / 336 段 / 218 板块 / 22 主题；分档 676/384/80/22', () => {
    expect(doc.counts.waves).toBe(676);
    expect(doc.counts.episodes).toBe(336);
    expect(doc.counts.boards).toBe(218);
    expect(doc.counts.themes).toBe(22);
    expect(Object.keys(doc.waves).length).toBe(676);
    expect(doc.themes.length).toBe(22);
    const byKey = Object.fromEntries(doc.buckets.map((b) => [b.key, b.n]));
    expect(byKey).toEqual({ all: 676, ge5: 384, gt15: 80, eff: 22 });
    expect(doc.summary.effective.effective).toBe(22);
  });

  it('★ 有效走出是 A 参考口径（22），不是簇口径的 75；说明文字里保留 75 对比', () => {
    expect(doc.config.effective_note).toContain('A 参考口径');
    expect(doc.config.effective_note).toContain('75');
    expect(doc.config.effective_note).toContain('22');
    expect(doc.summary.effective.note).toContain('A 参考口径');
    expect(doc.summary.effective.note).not.toContain('75');
  });

  it('★ 不含春节轴：数据区没有 spring / 春节 / anchors（provenance 只留剔除说明）', () => {
    const dataBlob = JSON.stringify({
      scope: doc.scope,
      labels: doc.labels,
      config: doc.config,
      counts: doc.counts,
      years: doc.years,
      year_td: doc.year_td,
      month_avg_td: doc.month_avg_td,
      themes: doc.themes,
      buckets: doc.buckets,
      waves: doc.waves,
      summary: doc.summary,
    });
    expect(dataBlob).not.toContain('spring');
    expect(dataBlob).not.toContain('春节');
    expect(dataBlob).not.toContain('anchors');
    expect(dataBlob).not.toContain('spring_note');
    // 产物级说明只记录「已剔除春节轴」，不提供任何视图入口
    expect(String(doc.provenance?.excluded_views)).toContain('spring_festival_axis');
  });

  it('数据版本固定为 HS-2026-12-11（需 history_scan.db，CI 不复算）', () => {
    expect(doc.data_vintage?.vintage_id).toBe('HS-2026-12-11');
    expect(doc.data_vintage?.vintage_state).toBe('EMBEDDED_DATA_VINTAGE');
    expect(String(doc.provenance?.ci_recompute)).toBe('false');
    expect(String(doc.provenance?.ci_note)).toContain('CI 不复算');
  });

  it('22 主题按波数降序（同数按原 order）', () => {
    const themes = sortedThemes(doc);
    for (let i = 1; i < themes.length; i += 1) {
      const a = themes[i - 1];
      const b = themes[i];
      expect(a.waves_total > b.waves_total || (a.waves_total === b.waves_total && a.order <= b.order)).toBe(true);
    }
  });
});

describe('月份 × 主题甘特图 · 几何与覆盖分摊', () => {
  it('★ 单主题年份×月份列宽按该年该月实际交易日数成比例（2 月更窄）', () => {
    const widths = doc.year_td['2024'];
    expect(widths.length).toBe(12);
    expect(widths[1]).toBeLessThan(widths[0]);
    const lay = gregLayout(widths);
    const chartW = 1000;
    const jan = (lay.widths[0] / lay.tot) * chartW;
    const feb = (lay.widths[1] / lay.tot) * chartW;
    expect(feb).toBeLessThan(jan);
    // 月首 x 递增，跨年日期顺序一致
    expect(gregRect(lay, 0, chartW, '2024-02-01', false))
      .toBeGreaterThan(gregRect(lay, 0, chartW, '2024-01-31', true) - 0.001);
    expect(gregRect(lay, 0, chartW, '2024-12-31', true))
      .toBeLessThanOrEqual(chartW + 0.001);
  });

  it('★ 覆盖分摊：单位波段-月，全部主题合计 = 当前分档 n', () => {
    for (const b of doc.buckets) {
      const rows = coverageRows(doc, b.key as GanttBucketKey, 'total', true);
      expect(rows.length).toBe(22);
      const sum = rows.reduce((acc, r) => acc + r.total, 0);
      expect(Math.abs(sum - b.n)).toBeLessThan(1e-6);
    }
    // 每波覆盖 k 个月，每月 1/k → 该波贡献恰好 1
    const eff = coverageRows(doc, 'eff', 'total', true);
    expect(eff.reduce((a, r) => a + r.total, 0)).toBeCloseTo(22, 6);
  });

  it('本月在窗主题：位置带与页头共用同一函数；未加载时为 null', () => {
    const names = activeThemesInMonth(doc, TODAY);
    expect(names.length).toBeGreaterThan(0);
    expect(monthThemeCountOf(doc, TODAY)).toBe(names.length);
    expect(monthThemeCountOf(null, TODAY)).toBeNull();
  });
});

describe('月份 × 主题甘特图 · 渲染与交互', () => {
  it('SSR：固定声明、四档开关、有效走出 A 口径注记、22 主题选择、无春节入口', () => {
    const html = renderToStaticMarkup(
      <MonthThemeGantt
        doc={doc}
        state="ready"
        today={TODAY}
        monthThemeCount={monthThemeCountOf(doc, TODAY)}
        monthThemeNames={activeThemesInMonth(doc, TODAY)}
      />,
    );
    expect(html).toContain('data-month-theme-gantt="1"');
    expect(html).toContain('历史分布，不是概率也不是规律');
    expect(html).toContain('PIT 收益相关性近似 + 人工归并，非官方分类');
    expect(html).toContain('data-gantt-bucket="all"');
    expect(html).toContain('data-bucket-n="676"');
    expect(html).toContain('data-bucket-n="384"');
    expect(html).toContain('data-bucket-n="80"');
    expect(html).toContain('data-bucket-n="22"');
    expect(html).toContain('A 参考口径');
    expect(html).toContain('75');
    expect((html.match(/<option /g) ?? []).length).toBe(22);
    expect(html).toContain('data-gantt-view="theme"');
    expect(html).toContain('data-grid-cell=');
    expect(html).toContain('data-wave=');
    expect(html).not.toContain('春节');
    expect(html).not.toContain('买入');
    expect(html).not.toContain('卖出');
    expect(html).not.toContain('推荐分');
    expect(html).not.toContain('胜率');
  });

  it('点击横条 → 明细含年份/起止/高潮日/主升持续/最高板/主升涨幅/C1C2C3/PIT/代表个股', async () => {
    await mount();
    const defaultTheme = sortedThemes(doc)[0].name;
    const target = Object.values(doc.waves).find(
      (w) => w.theme === defaultTheme && w.attr.members.length > 0 && w.attr.snapshots.length > 0,
    )!;
    expect(target).toBeTruthy();
    const bar = container.querySelector<SVGGElement>(`[data-wave="${target.id}"]`)!;
    expect(bar).not.toBeNull();
    await act(async () => {
      bar.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      await new Promise((r) => setTimeout(r, 0));
    });
    const detail = container.querySelector<HTMLElement>(`[data-detail-wave="${target.id}"]`)!;
    expect(detail).not.toBeNull();
    for (const label of [
      '年份：', '起始日', '高潮日', '结束日', '主升持续', '最高板', '主升涨幅',
      '有效走出：', 'PIT 快照：', '相关度：', '代表个股：', '归属口径：', '行级可信度：',
    ]) {
      expect(detail.textContent).toContain(label);
    }
    expect(detail.textContent).toContain('UNKNOWN');
  });

  it('点击年份网格格子 → 出现该月波段明细表（非空格：行含全部字段）', async () => {
    await mount();
    const defaultTheme = sortedThemes(doc)[0].name;
    const sample = Object.values(doc.waves).find((w) => w.theme === defaultTheme)!;
    const ym = sample.start.slice(0, 7);
    const cell = container.querySelector<SVGRectElement>(`[data-grid-cell="${ym}"]`)!;
    expect(cell).not.toBeNull();
    await act(async () => {
      cell.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      await new Promise((r) => setTimeout(r, 0));
    });
    const detail = container.querySelector<HTMLElement>('[data-detail-cell]')!;
    expect(detail).not.toBeNull();
    expect(detail.querySelectorAll('tbody tr').length).toBeGreaterThan(0);
    expect(detail.textContent).toContain(sample.id);
    expect(detail.textContent).toContain('起始日');
    expect(detail.textContent).toContain('高潮日');
    expect(detail.textContent).toContain('主升涨幅');
    expect(detail.textContent).toContain('PIT 快照与相关度');
    expect(detail.textContent).toContain('代表个股');
  });

  it('时长分档切换：eff 22 波 + A 口径注记；22 主题总览 22 行', async () => {
    await mount();
    const effBtn = container.querySelector<HTMLButtonElement>('[data-gantt-bucket="eff"]')!;
    await act(async () => {
      effBtn.click();
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(effBtn.getAttribute('aria-pressed')).toBe('true');
    expect(container.querySelector('[data-gantt-eff-note="1"]')!.textContent).toContain('75');
    // eff 档下主题网格只画 22 波对应的有效走出
    expect(container.querySelectorAll('[data-wave]').length).toBeGreaterThan(0);
    expect(container.querySelectorAll('[data-wave]').length).toBeLessThan(100);

    const overviewBtn = container.querySelector<HTMLButtonElement>('[data-gantt-view-btn="overview"]')!;
    await act(async () => {
      overviewBtn.click();
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(container.querySelector('[data-gantt-view="overview"]')).not.toBeNull();
    expect(container.querySelectorAll('[data-theme-row]').length).toBe(22);
  });

  it('覆盖分摊副视图：22 行、列头排序、点击格子看明细', async () => {
    await mount();
    const coverBtn = container.querySelector<HTMLButtonElement>('[data-gantt-view-btn="cover"]')!;
    await act(async () => {
      coverBtn.click();
      await new Promise((r) => setTimeout(r, 0));
    });
    const table = container.querySelector('[data-cov-table="1"]')!;
    expect(table).not.toBeNull();
    expect(table.querySelectorAll('tbody tr').length).toBe(22);
    expect(table.textContent).toContain('波段-月');

    await act(async () => {
      table.querySelector<HTMLElement>('th[data-sort="01"]')!.click();
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(table.querySelector('th[data-sort="01"]')!.className).toContain('sorted');

    const cell = table.querySelector<HTMLElement>('td[data-cov-theme][data-cov-month]')!;
    expect(cell).not.toBeNull();
    await act(async () => {
      cell.click();
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(container.querySelector('[data-detail-cell]')).not.toBeNull();
  });

  it('加载中占位：未加载时不渲染假数据（不出现波次）', () => {
    const html = renderToStaticMarkup(
      <MonthThemeGantt doc={null} state="loading" today={TODAY} monthThemeCount={null} />,
    );
    expect(html).toContain('data-gantt-state="loading"');
    expect(html).toContain('历史分布，不是概率也不是规律');
    expect(html).not.toContain('data-wave=');
    expect(html).not.toContain('data-cov-table');
  });
});
