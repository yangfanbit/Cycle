// @vitest-environment jsdom
/**
 * 月份轴主题窗口 · CMTR v2 聚合行级可信度（v0_2）。
 *
 * 锁定：
 *   · CMTR v2 = CMTR v1 精确同名 + 仅应用 board_theme_classification@v0_1 的 EXACT 板块映射（28/353），
 *     按年份去重；NEEDS_REVIEW / EXCLUDE 一律不映射并保留原因码；
 *   · 有聚合行 → 显示 CMTR 版本 / n / 参与板块数 / 去重说明 / vintage 状态；无 → UNKNOWN + 原因；
 *   · 汽车 6 月窗口（全图唯一 n≥3）必须拿到行级数据且 n 与年份贡献者能对上；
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
  cmtrRulesetLabel,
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

describe('CMTR v2 主题窗口聚合数据（真实发布产物）', () => {
  it('61 个 theme_month 行 · 12 个宏观主题 · 全部继承 FROZEN_VINTAGE_LOST_INDIRECT', () => {
    expect(doc.rows).toHaveLength(61);
    const themes = new Set(doc.rows.map((r) => String(r.row_key.theme_id)));
    expect(themes.size).toBe(12);
    for (const r of doc.rows) {
      expect(r.row_key.kind).toBe('theme_window');
      expect(r.vintage_state).toBe('FROZEN_VINTAGE_LOST_INDIRECT');
      expect(r.confidence_status).toBe('PARTIAL');
      expect(r.missing_reason).toBeNull();
    }
    const cov = doc.coverage as {
      cmtr_ruleset: string;
      distinct_boards_resolved: number;
      distinct_boards_unresolved: number;
      patterns_resolved_by_cmtr: number;
      board_resolution_source_counts: Record<string, number>;
      board_unresolved_reason_counts: Record<string, number>;
    };
    expect(cov.cmtr_ruleset).toBe('canonical-macro-theme-resolution-2');
    expect(cov.distinct_boards_resolved).toBe(28);
    expect(cov.distinct_boards_unresolved).toBe(325);
    expect(cov.patterns_resolved_by_cmtr).toBe(108);
    expect(cov.board_resolution_source_counts).toEqual({
      CMTR_V1_EXACT: 13,
      CMTR_V2_EXACT_BOARD_MAP: 15,
    });
    expect(cov.board_unresolved_reason_counts).toEqual({
      EXCLUDE: 141,
      NEEDS_REVIEW: 184,
    });
  });

  it('CMTR 规则集标签机械映射（不猜版本）', () => {
    expect(cmtrRulesetLabel('canonical-macro-theme-resolution-2')).toBe('CMTR v2');
    expect(cmtrRulesetLabel('canonical-macro-theme-resolution-1')).toBe('CMTR v1');
    expect(cmtrRulesetLabel(null)).toBe('CMTR');
  });

  it('房地产 11 月：2 板块按年份去重（26 → 13），并给出年份贡献者', () => {
    const row = themeWindowRowOf(doc, 'TH-REALESTATE', 11)!;
    expect(row).not.toBeNull();
    expect(row.n).toBe(13);
    expect(row.comparable_n).toBe(13);
    const agg = themeWindowAggregationOf(row)!;
    expect(agg.cmtrRuleset).toBe('canonical-macro-theme-resolution-2');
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

  it('★ 汽车 6 月窗口：拿到行级数据，n = 年份贡献者 = 去重并集（不是各板块 n 之和）', () => {
    const row = themeWindowRowOf(doc, 'TH-AUTO', 6)!;
    expect(row).not.toBeNull();
    const agg = themeWindowAggregationOf(row)!;
    expect(agg.participatingBoards).toEqual(['汽车整车', '电池']);
    expect(agg.participatingBoardCount).toBe(2);
    // 两板块各自 n_years=13、years 都是 2014..2026：并集 n=13，去重前和 26，重复 13
    expect(agg.sumBoardNYearsBeforeDedup).toBe(26);
    expect(agg.duplicateYearOccurrencesRemoved).toBe(13);
    expect(agg.nYearsAfterDedup).toBe(13);
    expect(row.n).toBe(13);
    expect(row.comparable_n).toBe(13);
    expect(agg.yearContributors).toHaveLength(13);
    expect(agg.yearContributors.every((yc) => yc.boards.length === 2)).toBe(true);
    for (const yc of agg.yearContributors) {
      expect(yc.boards).toEqual(['汽车整车', '电池']);
    }
    // n = 年份贡献者条数 = sum_before − duplicate_removed
    expect(agg.yearContributors).toHaveLength(agg.nYearsAfterDedup!);
    expect(agg.sumBoardNYearsBeforeDedup! - agg.duplicateYearOccurrencesRemoved!).toBe(
      agg.nYearsAfterDedup,
    );
  });

  it('NEEDS_REVIEW / EXCLUDE 一律不映射（啤酒 / 华为汽车 / 上海本地），并带原因码', () => {
    const text = JSON.stringify(doc.rows);
    expect(text).not.toContain('啤酒');
    expect(text).not.toContain('饮料制造');
    expect(text).not.toContain('种子生产');
    expect(text).not.toContain('华为汽车');
    expect(text).not.toContain('上海本地');

    const cov = doc.coverage as {
      resolved_boards: { board: string }[];
      unresolved_boards: { board: string; reason_code: string; suggested_macro_theme_id: string | null }[];
    };
    const resolvedBoards = new Set(cov.resolved_boards.map((b) => b.board));
    for (const b of ['啤酒', '饮料制造', '种子生产', '华为汽车']) {
      expect(resolvedBoards.has(b)).toBe(false);
    }
    const byBoard = new Map(cov.unresolved_boards.map((b) => [b.board, b]));
    expect(byBoard.get('啤酒')!.reason_code).toBe('NEEDS_REVIEW');
    expect(byBoard.get('华为汽车')!.reason_code).toBe('NEEDS_REVIEW');
    expect(byBoard.get('华为汽车')!.suggested_macro_theme_id).toBe('TH-AUTO');
    expect(byBoard.get('上海本地')!.reason_code).toBe('EXCLUDE');
    expect(byBoard.get('上海本地')!.suggested_macro_theme_id).toBeNull();
  });

  it('缺失原因：主题无映射 / 有映射但该月缺失 / 未归属宏观主题', () => {
    expect(themeWindowRowOf(doc, 'TH-CONSUMER', 1)).toBeNull();
    expect(themeWindowMissingReason(doc, 'TH-CONSUMER', 1)).toBe(
      'NO_CMTR_MAPPED_BOARD_FOR_THEME',
    );
    expect(themeWindowRowOf(doc, 'TH-AUTO', 7)).toBeNull();
    expect(themeWindowMissingReason(doc, 'TH-AUTO', 7)).toBe(
      'NO_CMTR_MAPPED_BOARD_FOR_THIS_THEME_MONTH',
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
  it('房地产 11 月窗口：展示 CMTR v2 / 聚合 n / 参与板块数 / 去重说明 / vintage 状态', async () => {
    await renderMap();
    await openCluster('房地产', 11);
    const detail = container.querySelector<HTMLElement>('[data-window-detail="1"]')!;
    const rc = detail.querySelector<HTMLElement>('[data-window-row-confidence]')!;
    expect(rc.getAttribute('data-window-row-confidence')).toBe('PARTIAL');
    expect(rc.querySelector('[data-theme-window-aggregation="1"]')).not.toBeNull();
    expect(rc.textContent).toContain('CMTR v2');
    expect(rc.textContent).toContain('canonical-macro-theme-resolution-2');
    expect(rc.textContent).toContain('参与板块 2 个');
    expect(rc.textContent).toContain('建筑材料、房地产');
    expect(rc.textContent).toContain('参与板块覆盖年份（2 个板块去重后）');
    expect(rc.textContent).toContain('去重前各板块覆盖年份数之和（未去重，仅说明去重量）= 26');
    expect(rc.textContent).toContain('去重后行级覆盖年份数 = 13');
    expect(
      rc.querySelector<HTMLElement>('[data-row-coverage-years]')?.getAttribute('data-row-coverage-years'),
    ).toBe('13');
    expect(rc.textContent).toContain('行级覆盖年份（去重后）');
    expect(rc.textContent).toContain('不是比例分母');
    expect(rc.textContent).not.toContain('可比 n（计入分母）');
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

  it('★ 汽车 6 月窗口：展示 CMTR v2 聚合行（汽车整车、电池）与去重说明', async () => {
    await renderMap();
    await openCluster('汽车', 6);
    const detail = container.querySelector<HTMLElement>('[data-window-detail="1"]')!;
    const rc = detail.querySelector<HTMLElement>('[data-window-row-confidence]')!;
    expect(rc.getAttribute('data-window-row-confidence')).toBe('PARTIAL');
    expect(rc.getAttribute('data-window-row-missing-reason')).toBeNull();
    expect(rc.querySelector('[data-theme-window-aggregation="1"]')).not.toBeNull();
    expect(rc.textContent).toContain('CMTR v2');
    expect(rc.textContent).toContain('参与板块 2 个');
    expect(rc.textContent).toContain('汽车整车、电池');
    expect(rc.textContent).toContain('参与板块覆盖年份（2 个板块去重后）');
    expect(rc.textContent).toContain('去重前各板块覆盖年份数之和（未去重，仅说明去重量）= 26');
    expect(rc.textContent).toContain('去重后行级覆盖年份数 = 13');
    expect(rc.textContent).toContain('合并重复年份计数 13');
    expect(rc.querySelector('[data-comparable-years-not-denominator="1"]')).not.toBeNull();
    expect(rc.textContent).not.toContain('%');
    expect(rc.textContent).not.toMatch(/买入|卖出|推荐股/);
  });

  it('★★ 两个 n 口径区分：data-window-object-count=3 与 data-row-coverage-years=13 各有标签，不可比较 / 不可相加', async () => {
    await renderMap();
    await openCluster('汽车', 6);
    const detail = container.querySelector<HTMLElement>('[data-window-detail="1"]')!;

    // ① Product 侧：本窗口历史对象数 3 条（覆盖 3 个年份：2020 / 2021 / 2025）
    const objCount = detail.querySelector<HTMLElement>('[data-window-object-count]')!;
    expect(objCount).not.toBeNull();
    expect(objCount.getAttribute('data-window-object-count')).toBe('3');
    expect(objCount.getAttribute('data-window-year-count')).toBe('3');
    expect(objCount.textContent).toContain('本窗口历史对象数');
    expect(objCount.textContent).toContain('3 条');

    // ② Research 侧：参与板块覆盖年份 13（汽车整车 + 电池 两个板块去重后）
    const rowCoverage = detail.querySelector<HTMLElement>('[data-row-coverage-years]')!;
    expect(rowCoverage).not.toBeNull();
    expect(rowCoverage.getAttribute('data-row-coverage-years')).toBe('13');
    expect(rowCoverage).not.toBe(objCount);
    const note = detail.querySelector<HTMLElement>('[data-row-coverage-years-note="1"]')!;
    expect(note).not.toBeNull();
    expect(note.textContent).toContain('参与板块覆盖年份');
    expect(note.textContent).toContain('2 个板块去重后');
    expect(note.textContent).toContain('13');
    expect(note.textContent).toContain('不是「出现过 13 次」');
    expect(note.textContent).toContain('不是对象计数');
    expect(note.textContent).toContain('不是分母');
    expect(note.textContent).toContain('不可比较');
    expect(note.textContent).toContain('不可相加');

    // ③ 行级可信度块不再出现会与「不是分母」冲突的「可比 n（计入分母）」
    expect(detail.textContent).toContain('行级覆盖年份（去重后）');
    expect(detail.textContent).toContain('不是比例分母');
    expect(detail.textContent).not.toContain('可比 n（计入分母）');

    // ④ 不同口径不得被呈现为可相加的合计
    expect(detail.textContent).not.toMatch(/合计\s*[=:：]?\s*16|共计\s*16|3\s*\+\s*13/);

    // ⑤ 同名字段（聚合前 / 去重前）均带明确限定语
    expect(detail.textContent).toContain('去重前各板块覆盖年份数之和（未去重，仅说明去重量）= 26');
    expect(detail.textContent).toContain('合并重复年份计数 13');
    expect(detail.textContent).toContain('主题行 ThemeAnnualRow.comparableYears = 7');
    expect(detail.textContent).toContain('该主题全部历史年份数，不是本窗口计数');
  });

  it('★ 每个窗口展开：DOM 计数字段互相区分，且与列表条数 / 聚类年份数一致', async () => {
    await renderMap();
    const chips = [...container.querySelectorAll<HTMLButtonElement>('[data-window-cluster]')];
    expect(chips.length).toBeGreaterThan(0);
    for (const chip of chips) {
      await act(async () => {
        chip.click();
        await new Promise((r) => setTimeout(r, 0));
      });
      const detail = container.querySelector<HTMLElement>('[data-window-detail="1"]')!;
      expect(detail).not.toBeNull();
      const objCount = detail.querySelector<HTMLElement>('[data-window-object-count]')!;
      expect(objCount).not.toBeNull();
      expect(objCount.textContent).toContain('本窗口历史对象数');
      expect(objCount.getAttribute('data-window-object-count')).toBe(
        String(detail.querySelectorAll('.sm-wd-item').length),
      );
      expect(objCount.getAttribute('data-window-year-count')).toBe(
        chip.getAttribute('data-cluster-n'),
      );
      const rowCoverage = detail.querySelector<HTMLElement>('[data-row-coverage-years]');
      if (rowCoverage) {
        expect(rowCoverage).not.toBe(objCount);
        const note = rowCoverage.closest<HTMLElement>('[data-row-coverage-years-note="1"]')!;
        expect(note.textContent).toContain('不是分母');
        expect(note.textContent).toContain('不可比较');
        expect(note.textContent).toContain('不可相加');
      }
    }
  });

  it('消费 1 月窗口：主题无映射 → UNKNOWN + 原因码', async () => {
    await renderMap();
    await openCluster('消费', 1);
    const rc = container.querySelector<HTMLElement>(
      '[data-window-detail="1"] [data-window-row-confidence]',
    )!;
    expect(rc.getAttribute('data-window-row-confidence')).toBe('UNKNOWN');
    expect(rc.getAttribute('data-window-row-missing-reason')).toBe(
      'NO_CMTR_MAPPED_BOARD_FOR_THEME',
    );
    expect(rc.textContent).toContain('NO_CMTR_MAPPED_BOARD_FOR_THEME');
    expect(rc.textContent).toContain('CMTR v2');
    expect(rc.textContent).toContain('不按名称模糊匹配');
    expect(rc.textContent).toContain('不是分母');
  });

  it('汽车 7 月窗口：主题有映射但该起始月无映射 → UNKNOWN + 月份原因', async () => {
    await renderMap();
    await openCluster('汽车', 7);
    const rc = container.querySelector<HTMLElement>(
      '[data-window-detail="1"] [data-window-row-confidence]',
    )!;
    expect(rc.getAttribute('data-window-row-confidence')).toBe('UNKNOWN');
    expect(rc.getAttribute('data-window-row-missing-reason')).toBe(
      'NO_CMTR_MAPPED_BOARD_FOR_THIS_THEME_MONTH',
    );
    expect(rc.textContent).toContain('NO_CMTR_MAPPED_BOARD_FOR_THIS_THEME_MONTH');
    expect(rc.textContent).toContain('不覆盖本窗口的起始 7 月');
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
