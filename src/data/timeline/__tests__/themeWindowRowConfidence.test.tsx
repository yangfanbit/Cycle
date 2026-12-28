/**
 * 月份轴主题窗口 · CMTR v2 聚合行级可信度（v0_2）—— 数据层回归。
 *
 * 旧 SeasonalMap 已于 2026-12-28 移除（由月份 × 主题甘特图接替第一视觉）；
 * 本文件只保留 Research 派生产物的数据级断言（不挂载已删除组件）。
 *
 * 锁定：
 *   · CMTR v2 = CMTR v1 精确同名 + 仅应用 board_theme_classification@v0_1 的 EXACT 板块映射（28/353），
 *     按年份去重；NEEDS_REVIEW / EXCLUDE 一律不映射并保留原因码；
 *   · 汽车 6 月窗口（全图唯一 n≥3）必须拿到行级数据且 n 与年份贡献者能对上；
 *   · 不出现命中率 / 超额收益 / 代表股 / 概率点估计 / score / 买卖措辞。
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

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

beforeEach(async () => {
  doc = await loadRowConfidenceDoc('theme_window');
  patternDoc = await loadRowConfidenceDoc('pattern_discovery_summary');
  __setRowConfidenceDocForTest('theme_window', doc);
  __setRowConfidenceDocForTest('pattern_discovery_summary', patternDoc);
});

afterEach(() => {
  __setRowConfidenceDocForTest('theme_window', null);
  __setRowConfidenceDocForTest('pattern_discovery_summary', null);
});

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
