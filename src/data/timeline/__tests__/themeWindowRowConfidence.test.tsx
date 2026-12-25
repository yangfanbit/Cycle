// @vitest-environment jsdom
/**
 * 月份轴主题窗口 · CMTR v1 聚合行级可信度（v0_1）。
 *
 * 锁定：
 *   · 只聚合经 CMTR v1 精确解析到宏观主题的板块窗口（13/353），按年份去重；
 *   · 有聚合行 → 显示 n / 参与板块数 / 去重说明 / vintage 状态；无 → UNKNOWN + 原因；
 *   · 不出现命中率 / 超额收益 / 代表股 / 概率点估计 / score / 买卖措辞。
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { createRoot, type Root } from 'react-dom/client';
import { act } from 'react';

import { SeasonalMap } from '../../../components/SeasonalMap/SeasonalMap';
import { researchTimelineSource } from '../timelineAdapter';
import { seasonalMapRows, themeAnnualRowsOf } from '../themeAnnualWindow';
import {
  __setRowConfidenceDocForTest,
  loadRowConfidenceDoc,
  themeWindowAggregationOf,
  themeWindowMissingReason,
  themeWindowRowOf,
  type RowConfidenceDoc,
} from '../rowConfidence';

const rows = seasonalMapRows(themeAnnualRowsOf(researchTimelineSource()));
let doc: RowConfidenceDoc;
let patternDoc: RowConfidenceDoc;

const container = document.createElement('div');
let root: Root | null = null;

beforeEach(async () => {
  doc = await loadRowConfidenceDoc('theme_window');
  patternDoc = await loadRowConfidenceDoc('pattern_discovery_summary');
  __setRowConfidenceDocForTest('theme_window', doc);
  __setRowConfidenceDocForTest('pattern_discovery_summary', patternDoc);
  (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  document.body.appendChild(container);
});

afterEach(() => {
  act(() => root?.unmount());
  root = null;
  container.innerHTML = '';
  container.remove();
  __setRowConfidenceDocForTest('theme_window', null);
  __setRowConfidenceDocForTest('pattern_discovery_summary', null);
  (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = false;
});

function rowOf(label: string): HTMLElement {
  const row = [...container.querySelectorAll<HTMLElement>('[data-month-axis="1"]')].find((el) =>
    el.textContent?.includes(label),
  );
  if (!row) throw new Error(`missing row: ${label}`);
  return row;
}

async function renderMap() {
  await act(async () => {
    root = createRoot(container);
    root.render(
      <SeasonalMap
        rows={rows}
        today="2026-12-26"
        openTheme={null}
        onOpenTheme={() => {}}
        monthThemeCount={6}
      />,
    );
    await new Promise((r) => setTimeout(r, 0));
  });
}

async function openCluster(label: string, startMonth: number) {
  await act(async () => {
    rowOf(label)
      .querySelector<HTMLButtonElement>(`[data-window-cluster][data-cluster-start="${startMonth}"]`)!
      .click();
    await new Promise((r) => setTimeout(r, 0));
  });
}

describe('CMTR v1 主题窗口聚合数据（真实发布产物）', () => {
  it('38 个 theme_month 行 · 9 个宏观主题 · 全部继承 FROZEN_VINTAGE_LOST_INDIRECT', () => {
    expect(doc.rows).toHaveLength(38);
    const themes = new Set(doc.rows.map((r) => String(r.row_key.theme_id)));
    expect(themes.size).toBe(9);
    for (const r of doc.rows) {
      expect(r.row_key.kind).toBe('theme_window');
      expect(r.vintage_state).toBe('FROZEN_VINTAGE_LOST_INDIRECT');
      expect(r.confidence_status).toBe('PARTIAL');
      expect(r.missing_reason).toBeNull();
    }
    const cov = doc.coverage as {
      distinct_boards_resolved: number;
      distinct_boards_unresolved: number;
      patterns_resolved_by_cmtr: number;
    };
    expect(cov.distinct_boards_resolved).toBe(13);
    expect(cov.distinct_boards_unresolved).toBe(340);
    expect(cov.patterns_resolved_by_cmtr).toBe(50);
  });

  it('房地产 11 月：2 板块按年份去重（26 → 13），并给出年份贡献者', () => {
    const row = themeWindowRowOf(doc, 'TH-REALESTATE', 11)!;
    expect(row).not.toBeNull();
    expect(row.n).toBe(13);
    expect(row.comparable_n).toBe(13);
    const agg = themeWindowAggregationOf(row)!;
    expect(agg.participatingBoardCount).toBe(2);
    expect(agg.participatingBoards).toEqual(['建筑材料', '房地产']);
    expect(agg.sumBoardNYearsBeforeDedup).toBe(26);
    expect(agg.duplicateYearOccurrencesRemoved).toBe(13);
    expect(agg.yearContributors).toHaveLength(13);
    for (const yc of agg.yearContributors) {
      expect(yc.boards).toEqual(['建筑材料', '房地产']);
    }
    const nd = Object.fromEntries(row.non_denominator_counts.map((c) => [c.field, c]));
    expect(nd.sum_board_n_years_before_dedup.value).toBe(26);
    expect(nd.sum_board_n_years_before_dedup.role).toBe('NOT_DENOMINATOR');
  });

  it('未映射板块不硬凑：啤酒 / 饮料制造不在参与板块中', () => {
    const text = JSON.stringify(doc.rows);
    expect(text).not.toContain('啤酒');
    expect(text).not.toContain('饮料制造');
    expect(text).not.toContain('种子生产');
  });

  it('缺失原因：主题无映射 / 有映射但该月缺失 / 未归属宏观主题', () => {
    expect(themeWindowRowOf(doc, 'TH-AUTO', 6)).toBeNull();
    expect(themeWindowMissingReason(doc, 'TH-AUTO', 6)).toBe(
      'NO_CMTR_MAPPED_BOARD_FOR_THEME',
    );
    expect(themeWindowRowOf(doc, 'TH-ELEC', 1)).toBeNull();
    expect(themeWindowMissingReason(doc, 'TH-ELEC', 1)).toBe(
      'NO_CMTR_MAPPED_BOARD_FOR_THIS_THEME_MONTH',
    );
    expect(themeWindowRowOf(doc, null, 9)).toBeNull();
    expect(themeWindowMissingReason(doc, null, 9)).toBe('THEME_NOT_A_MACRO_THEME');
  });

  it('宏观主题行带稳定 themeId；未归属行为 null', () => {
    const byLabel = new Map(rows.map((r) => [r.label, r]));
    expect(byLabel.get('房地产')!.themeId).toBe('TH-REALESTATE');
    expect(byLabel.get('电子')!.themeId).toBe('TH-ELEC');
    expect(byLabel.get('未标注大主题')!.themeId).toBeNull();
  });

  it('行内容不含命中率 / 超额收益 / 代表股 / 概率 / score', () => {
    const text = JSON.stringify(doc.rows).toLowerCase();
    for (const forbidden of [
      '"hit_rate"',
      '"median_excess_pct"',
      '"excess_pct"',
      '"representative_stocks"',
      '"score"',
      '"probability"',
      '"prediction"',
    ]) {
      expect(text).not.toContain(forbidden);
    }
  });
});

describe('月份轴窗口展开层 · 聚合行与 UNKNOWN 原因', () => {
  it('房地产 11 月窗口：展示聚合 n / 参与板块数 / 去重说明 / vintage 状态', async () => {
    await renderMap();
    await openCluster('房地产', 11);
    const detail = container.querySelector<HTMLElement>('[data-window-detail="1"]')!;
    const rc = detail.querySelector<HTMLElement>('[data-window-row-confidence]')!;
    expect(rc.getAttribute('data-window-row-confidence')).toBe('PARTIAL');
    expect(rc.querySelector('[data-theme-window-aggregation="1"]')).not.toBeNull();
    expect(rc.textContent).toContain('CMTR v1');
    expect(rc.textContent).toContain('参与板块 2 个');
    expect(rc.textContent).toContain('建筑材料、房地产');
    expect(rc.textContent).toContain('去重前各板块 n 之和 = 26');
    expect(rc.textContent).toContain('去重后行级 n = 13');
    expect(rc.querySelector('[data-vintage-state]')?.getAttribute('data-vintage-state')).toBe(
      'FROZEN_VINTAGE_LOST_INDIRECT',
    );
    expect(rc.textContent).toContain('旧口径冻结（间接派生）');
    expect(rc.textContent).toContain('本行数据来自已丢失的历史数据版本，无法复现');
    // 不出现绩效 / 概率 / 买卖措辞
    expect(rc.textContent).not.toContain('%');
    expect(rc.textContent).not.toMatch(/(胜率|推荐分|命中率|预测值|概率|score)\s*[=:：]?\s*\d/i);
    expect(rc.textContent).not.toMatch(/买入|卖出|推荐股/);
  });

  it('汽车 6 月窗口：无 CMTR 映射 → UNKNOWN + 原因码', async () => {
    await renderMap();
    await openCluster('汽车', 6);
    const rc = container.querySelector<HTMLElement>('[data-window-detail="1"] [data-window-row-confidence]')!;
    expect(rc.getAttribute('data-window-row-confidence')).toBe('UNKNOWN');
    expect(rc.getAttribute('data-window-row-missing-reason')).toBe(
      'NO_CMTR_MAPPED_BOARD_FOR_THEME',
    );
    expect(rc.textContent).toContain('NO_CMTR_MAPPED_BOARD_FOR_THEME');
    expect(rc.textContent).toContain('不按名称模糊匹配');
    expect(rc.textContent).toContain('不是分母');
  });

  it('电子 1 月窗口：主题有映射但该起始月无映射 → UNKNOWN + 月份原因', async () => {
    await renderMap();
    await openCluster('电子', 1);
    const rc = container.querySelector<HTMLElement>('[data-window-detail="1"] [data-window-row-confidence]')!;
    expect(rc.getAttribute('data-window-row-confidence')).toBe('UNKNOWN');
    expect(rc.getAttribute('data-window-row-missing-reason')).toBe(
      'NO_CMTR_MAPPED_BOARD_FOR_THIS_THEME_MONTH',
    );
    expect(rc.textContent).toContain('NO_CMTR_MAPPED_BOARD_FOR_THIS_THEME_MONTH');
    expect(rc.textContent).toContain('不覆盖本窗口的起始 1 月');
  });

  it('未标注大主题 9 月窗口：UNKNOWN + THEME_NOT_A_MACRO_THEME', async () => {
    await renderMap();
    await openCluster('未标注大主题', 9);
    const rc = container.querySelector<HTMLElement>('[data-window-detail="1"] [data-window-row-confidence]')!;
    expect(rc.getAttribute('data-window-row-missing-reason')).toBe('THEME_NOT_A_MACRO_THEME');
  });
});
