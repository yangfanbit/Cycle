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
  ganttThemeMonthRowConfidence,
  ganttWaveRowConfidence,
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
  it('A 参考口径计数：679 波 / 336 段 / 218 板块 / 22 主题；分档 679/385/80/22', () => {
    expect(doc.counts.waves).toBe(679);
    expect(doc.counts.episodes).toBe(336);
    expect(doc.counts.boards).toBe(218);
    expect(doc.counts.themes).toBe(22);
    expect(Object.keys(doc.waves).length).toBe(679);
    expect(doc.themes.length).toBe(22);
    const byKey = Object.fromEntries(doc.buckets.map((b) => [b.key, b.n]));
    expect(byKey).toEqual({ all: 679, ge5: 385, gt15: 80, eff: 22 });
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

  it('数据版本固定为 HS-2026-12-30（需 history_scan.db，CI 不复算）', () => {
    expect(doc.data_vintage?.vintage_id).toBe('HS-2026-12-30');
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
    expect(html).toContain('data-bucket-n="679"');
    expect(html).toContain('data-bucket-n="385"');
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

  it('点击横条 → 明细含年份/起止/高潮日/主升持续/最高板/主升涨幅/C1C2C3/PIT/代表个股/真实行级可信度', async () => {
    await mount();
    const defaultTheme = sortedThemes(doc)[0].name;
    const target = Object.values(doc.waves).find(
      (w) => w.theme === defaultTheme && w.evaluable && w.attr.members.length > 0 && w.attr.snapshots.length > 0,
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
    const rc = detail.querySelector<HTMLElement>('[data-gantt-row-confidence]')!;
    expect(rc).not.toBeNull();
    expect(rc.getAttribute('data-gantt-row-confidence')).toBe('COMPLETE');
    expect(rc.getAttribute('data-gantt-row-n')).toBe('1');
    expect(rc.getAttribute('data-gantt-row-comparable-n')).toBe('1');
    expect(detail.textContent).toContain('分母：');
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

  it('点击年份网格格子 → 主题×公历月行级可信度显示真实状态与 n / 分母（PARTIAL 与 UNKNOWN 均可见）', async () => {
    await mount();
    const defaultTheme = sortedThemes(doc)[0].name;
    // 默认主题 2026-11：含 6 条末端截断排除 → PARTIAL
    const partialCell = container.querySelector<SVGRectElement>('[data-grid-cell="2026-11"]')!;
    expect(partialCell).not.toBeNull();
    await act(async () => {
      partialCell.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      await new Promise((r) => setTimeout(r, 0));
    });
    const partialRow = ganttThemeMonthRowConfidence(doc, defaultTheme, 11)!;
    expect(partialRow.confidence_status).toBe('PARTIAL');
    const partialDetail = container.querySelector<HTMLElement>('[data-detail-cell]')!;
    const partialRc = partialDetail.querySelector<HTMLElement>('[data-gantt-row-confidence]')!;
    expect(partialRc.getAttribute('data-gantt-row-confidence')).toBe('PARTIAL');
    expect(partialRc.getAttribute('data-gantt-row-n')).toBe(String(partialRow.n));
    expect(partialRc.getAttribute('data-gantt-row-comparable-n')).toBe(String(partialRow.comparable_n));
    expect(partialDetail.textContent).toContain('行级可信度：');
    expect(partialDetail.textContent).toContain('分母：');
    expect(partialDetail.textContent).toContain('排除 6 条');

    // 切到「石油石化」并点击零样本月（2 月）→ UNKNOWN + missing_reason
    const select = container.querySelector<HTMLSelectElement>('[data-theme-select="1"]')!;
    await act(async () => {
      select.value = '石油石化';
      select.dispatchEvent(new Event('change', { bubbles: true }));
      await new Promise((r) => setTimeout(r, 0));
    });
    const zeroCell = container.querySelector<SVGRectElement>('[data-grid-cell="2010-02"]')!;
    expect(zeroCell).not.toBeNull();
    await act(async () => {
      zeroCell.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      await new Promise((r) => setTimeout(r, 0));
    });
    const zeroRow = ganttThemeMonthRowConfidence(doc, '石油石化', 2)!;
    expect(zeroRow.confidence_status).toBe('UNKNOWN');
    expect(zeroRow.missing_reason).toBe('NO_WAVES_IN_THEME_MONTH');
    const zeroDetail = container.querySelector<HTMLElement>('[data-detail-cell]')!;
    const zeroRc = zeroDetail.querySelector<HTMLElement>('[data-gantt-row-confidence]')!;
    expect(zeroRc.getAttribute('data-gantt-row-confidence')).toBe('UNKNOWN');
    expect(zeroRc.getAttribute('data-gantt-row-n')).toBe('0');
    expect(zeroDetail.textContent).toContain('NO_WAVES_IN_THEME_MONTH');
  });
});

describe('月份 × 主题甘特图 · 行级可信度（v0_2 内嵌，不许全绿）', () => {
  it('943 行 = 264 主题×月 + 679 波段；状态分布 COMPLETE 801 / PARTIAL 111 / UNKNOWN 31', () => {
    expect(doc.row_confidence).toBeTruthy();
    const rows = doc.row_confidence!.rows;
    expect(rows).toHaveLength(943);
    const counts = { COMPLETE: 0, PARTIAL: 0, UNKNOWN: 0 };
    for (const r of rows) counts[r.confidence_status] += 1;
    expect(counts).toEqual({ COMPLETE: 801, PARTIAL: 111, UNKNOWN: 31 });
    const byKind = (kind: string) => rows.filter((r) => r.row_key.kind === kind);
    expect(byKind('theme_month')).toHaveLength(264);
    expect(byKind('wave')).toHaveLength(679);
  });

  it('主题×月：薄样本（n<=2 或只覆盖 1 年）判 PARTIAL；n=0 判 UNKNOWN；只有 n>=3 且年数>=2 且无排除才 COMPLETE', () => {
    const rows = doc.row_confidence!.rows.filter((r) => r.row_key.kind === 'theme_month');
    for (const r of rows) {
      const c = r.conclusion as Record<string, unknown>;
      if (r.confidence_status === 'UNKNOWN') {
        expect(r.n).toBe(0);
        expect(r.missing_reason).toBe('NO_WAVES_IN_THEME_MONTH');
        expect(r.payload_gaps.length).toBeGreaterThan(0);
      } else if (r.confidence_status === 'COMPLETE') {
        expect(r.n as number).toBeGreaterThanOrEqual(3);
        expect(c.year_count as number).toBeGreaterThanOrEqual(2);
        expect(r.comparable_n).toBe(r.n);
        expect(r.exclusions).toEqual([]);
      } else {
        expect(r.missing_reason).toBeNull();
        const basis = c.basis_codes as string[];
        const thin = (r.n as number) <= 2 || (c.year_count as number) <= 1;
        expect(thin || (r.comparable_n as number) < (r.n as number)).toBe(true);
        expect(basis.some((b) => ['THIN_N_LE_2', 'SINGLE_YEAR_ONLY', 'EXCLUSIONS_PRESENT'].includes(b))).toBe(true);
      }
    }
    const thin = rows.find((r) => r.n === 1)!;
    expect(thin.confidence_status).toBe('PARTIAL');
    expect((thin.conclusion as Record<string, unknown>).basis_codes).toContain('THIN_N_LE_2');
    const zero = rows.find((r) => r.confidence_status === 'UNKNOWN')!;
    expect(zero.missing_reason).toBe('NO_WAVES_IN_THEME_MONTH');
  });

  it('波段明细：可评估 664 行 COMPLETE；末端截断 15 行 PARTIAL 且逐条列出排除项', () => {
    const rows = doc.row_confidence!.rows.filter((r) => r.row_key.kind === 'wave');
    const complete = rows.filter((r) => r.confidence_status === 'COMPLETE');
    const partial = rows.filter((r) => r.confidence_status === 'PARTIAL');
    expect(complete).toHaveLength(664);
    expect(partial).toHaveLength(15);
    expect(rows.filter((r) => r.confidence_status === 'UNKNOWN')).toHaveLength(0);
    for (const r of complete) {
      expect(r.n).toBe(1);
      expect(r.comparable_n).toBe(1);
      expect(r.exclusions).toEqual([]);
    }
    for (const r of partial) {
      expect(r.n).toBe(1);
      expect(r.comparable_n).toBe(0);
      expect(r.exclusions).toEqual([
        { id: r.row_key.wave_id, reason: 'END_TRUNCATED_WINDOW_INSUFFICIENT' },
      ]);
      expect(r.payload_gaps.length).toBeGreaterThan(0);
    }
    expect(ganttWaveRowConfidence(doc, 'A0001')?.confidence_status).toBe('COMPLETE');
    expect(ganttWaveRowConfidence(doc, 'A0679')?.confidence_status).toBe('PARTIAL');
    expect(ganttWaveRowConfidence(doc, '不存在')).toBeNull();
    expect(ganttThemeMonthRowConfidence(doc, '石油石化', 2)?.confidence_status).toBe('UNKNOWN');
    expect(ganttThemeMonthRowConfidence(doc, '不存在', 1)).toBeNull();
  });
});
