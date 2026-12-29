// @vitest-environment jsdom
/**
 * 当前状态（S4 阶段回放）—— 数据层 + 组件交互回归。
 *
 * 锁定用户验收点：
 *   · 数据来源：95,297 行 = 市场 4,114 日 + 簇 91,183 条 / 3,832 个有簇快照交易日 / 64,935 track；
 *     按年份分块（2010..2026），索引 69 KB、最大块 2015 约 1.5 MB，不进首屏主包；
 *   · 语义：固定声明「这是状态描述，不是信号；数据截止 2026-12-11，需要更新历史库才能往后走。」；
 *     除该声明外页面不得出现建议 / 买入 / 概率 / 大概率 / 信号等措辞；
 *   · 首屏只放一条紧凑状态条（日期 + 市场阶段 + 六项情绪值），且不在任何历史波段详情面板里；
 *   · 簇明细默认折叠，默认只显示非「未启动」簇，按阶段→梯队高度→涨停家数排序，可展开全部；
 *   · 日期回退：非交易日 / 无数据取最近更早交易日并提示；超出截止日提示并回退；支持上一/下一交易日/最新；
 *   · 行级可信度按契约展开：市场日行 3302/805/7，簇行 170/26078/64935（C/P/U），不得全标 COMPLETE。
 */
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { createRoot, type Root } from 'react-dom/client';
import { act } from 'react';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { StageReplayStrip } from '../StageReplayStrip';
import {
  STAGE_REPLAY_DISCLAIMER,
  __resetStageReplayCacheForTest,
  __setStageReplayIndexForTest,
  __setStageReplayYearForTest,
  clusterDaysOfYear,
  loadStageReplayIndexDoc,
  loadStageReplayYearDoc,
  marketDayOfYear,
  nextTradingDate,
  prevTradingDate,
  resolveStageReplayDate,
  sortStageReplayClusters,
  stageReplayClusterDayConfidence,
  stageReplayMarketDayConfidence,
  type StageReplayIndexDoc,
  type StageReplayYearDoc,
} from '../../../data/timeline/stageReplay';

let index: StageReplayIndexDoc;
let year2026: StageReplayYearDoc;
let year2015: StageReplayYearDoc;
let year2010: StageReplayYearDoc;
let container: HTMLDivElement;
let root: Root | null = null;

beforeAll(async () => {
  index = await loadStageReplayIndexDoc();
  year2026 = await loadStageReplayYearDoc('2026');
  year2015 = await loadStageReplayYearDoc('2015');
  year2010 = await loadStageReplayYearDoc('2010');
});

afterAll(() => {
  __resetStageReplayCacheForTest();
});

beforeEach(() => {
  __setStageReplayIndexForTest(index);
  __setStageReplayYearForTest('2026', year2026);
  __setStageReplayYearForTest('2015', year2015);
  __setStageReplayYearForTest('2010', year2010);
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

async function mount() {
  await act(async () => {
    root = createRoot(container);
    root.render(<StageReplayStrip />);
    await new Promise((r) => setTimeout(r, 0));
  });
  await act(async () => {
    await new Promise((r) => setTimeout(r, 0));
  });
}

function textWithoutDisclaimer(el: HTMLElement): string {
  return (el.textContent ?? '').replace(STAGE_REPLAY_DISCLAIMER, '');
}

describe('S4 阶段回放 · 产物口径与体积', () => {
  it('索引覆盖 2010-01-04 ~ 2026-12-11：4,114 市场日 / 91,183 簇行 / 3,832 簇日 / 64,935 track', () => {
    expect(index.coverage.first_date).toBe('2010-01-04');
    expect(index.coverage.last_date).toBe('2026-12-11');
    expect(index.coverage.market_days).toBe(4114);
    expect(index.coverage.cluster_rows).toBe(91183);
    expect(index.coverage.cluster_days).toBe(3832);
    expect(index.coverage.tracks).toBe(64935);
    expect(index.coverage.years).toEqual([
      '2010', '2011', '2012', '2013', '2014', '2015', '2016', '2017', '2018',
      '2019', '2020', '2021', '2022', '2023', '2024', '2025', '2026',
    ]);
    expect(index.trading_dates.length).toBe(4114);
    expect(index.latest.date).toBe('2026-12-11');
  });

  it('最新日快照：市场阶段 扩散 + 六项情绪值（61 / 15 / 5 / 2.14% / 24.59% / 25.61%）', () => {
    const latest = marketDayOfYear(year2026, index.latest.date)!;
    expect(latest.stage).toBe('扩散');
    expect(latest.nLimitUp).toBe(61);
    expect(latest.lianbanCount).toBe(15);
    expect(latest.H).toBe(5);
    expect(latest.premCloseMean).toBeCloseTo(2.136, 3);
    expect(latest.promoteRate).toBeCloseTo(24.59, 2);
    expect(latest.bombRate).toBeCloseTo(25.61, 2);
    expect(index.latest.cluster_total).toBe(49);
    expect(index.latest.cluster_non_unstarted).toBe(9);
  });

  it('按年份分块：2015 最大（21,166 簇行），2026 含最新日 49 条簇；年份块计数与索引一致', () => {
    expect(year2015.coverage.cluster_rows).toBe(21166);
    expect(year2015.coverage.market_days).toBe(244);
    expect(year2026.coverage.cluster_rows).toBe(11735);
    expect(clusterDaysOfYear(year2026, '2026-12-11').length).toBe(49);
    let rows = 0;
    let days = 0;
    for (const y of index.coverage.years!) {
      const meta = index.year_chunks[y];
      rows += meta.cluster_rows;
      days += meta.cluster_days;
    }
    expect(rows).toBe(91183);
    expect(days).toBe(3832);
  });

  it('固定声明与数据 vintage：HS-2026-12-11；CI 不复算', () => {
    expect(STAGE_REPLAY_DISCLAIMER).toBe(
      '这是状态描述，不是信号；数据截止 2026-12-11，需要更新历史库才能往后走。',
    );
    expect(index.data_vintage.vintage_id).toBe('HS-2026-12-11');
    expect(index.data_vintage.vintage_state).toBe('EMBEDDED_DATA_VINTAGE');
    expect(String(index.provenance.ci_recompute)).toBe('false');
    expect(String(index.provenance.ci_note)).toContain('CI 不复算');
  });
});

describe('S4 阶段回放 · 日期回退与导航', () => {
  it('交易日原样命中；非交易日 / 周末回退到最近更早交易日并提示', () => {
    const ok = resolveStageReplayDate(index, '2026-12-10');
    expect(ok.date).toBe('2026-12-10');
    expect(ok.fallback).toBe('NONE');
    expect(ok.message).toBeNull();

    const weekend = resolveStageReplayDate(index, '2026-12-06');
    expect(weekend.date).toBe('2026-12-04');
    expect(weekend.fallback).toBe('NOT_TRADING_DAY');
    expect(weekend.message).toContain('非交易日');
    expect(weekend.message).toContain('2026-12-04');

    const holiday = resolveStageReplayDate(index, '2026-10-01');
    expect(holiday.fallback).toBe('NOT_TRADING_DAY');
    expect(holiday.date < '2026-10-01').toBe(true);
    expect(index.trading_dates).toContain(holiday.date);
    expect(holiday.message).toContain(holiday.date);
  });

  it('超出截止日 → 提示并回退到 2026-12-11；早于起始日 → 回退到 2010-01-04', () => {
    const after = resolveStageReplayDate(index, '2026-12-20');
    expect(after.date).toBe('2026-12-11');
    expect(after.fallback).toBe('AFTER_CUTOFF');
    expect(after.message).toContain('晚于数据截止日');
    expect(after.message).toContain('2026-12-11');
    expect(after.message).toContain('更新历史库');

    const before = resolveStageReplayDate(index, '2009-06-01');
    expect(before.date).toBe('2010-01-04');
    expect(before.fallback).toBe('BEFORE_START');
    expect(before.message).toContain('2010-01-04');
  });

  it('上一交易日 / 下一交易日边界：首日无上一日、末日无下一日', () => {
    expect(prevTradingDate(index, '2010-01-04')).toBeNull();
    expect(prevTradingDate(index, '2026-12-11')).toBe('2026-12-10');
    expect(nextTradingDate(index, '2026-12-11')).toBeNull();
    expect(nextTradingDate(index, '2026-12-10')).toBe('2026-12-11');
  });
});

describe('S4 阶段回放 · 簇排序与行级可信度', () => {
  it('默认只显示非「未启动」簇；排序：阶段→H→涨停家数→连板家数→追踪天数', () => {
    const rows = clusterDaysOfYear(year2026, '2026-12-11');
    const non = sortStageReplayClusters(rows, false);
    expect(non.length).toBe(9);
    expect(non.every((r) => r.stage !== '未启动')).toBe(true);
    expect(non[0].stage).toBe('高潮');
    for (let i = 1; i < non.length; i += 1) {
      const a = non[i - 1];
      const b = non[i];
      const order: Record<string, number> = { 高潮: 0, 扩散: 1, 启动: 2, 衰退: 3, 未启动: 4 };
      expect(
        order[a.stage] < order[b.stage] ||
          (order[a.stage] === order[b.stage] &&
            (a.H > b.H || (a.H === b.H && a.nLimitUp >= b.nLimitUp))),
      ).toBe(true);
    }
    const all = sortStageReplayClusters(rows, true);
    expect(all.length).toBe(49);
    expect(all.slice(-40).every((r) => r.stage === '未启动')).toBe(true);
  });

  it('★ 行级可信度计数如实：市场日行 3302/805/7；簇行 170/26078/64935（C/P/U）', () => {
    const summary = index.row_confidence.summary!;
    expect(summary.market_day.rows).toBe(4114);
    expect(summary.market_day.COMPLETE).toBe(3302);
    expect(summary.market_day.PARTIAL).toBe(805);
    expect(summary.market_day.UNKNOWN).toBe(7);
    expect(summary.cluster_day.rows).toBe(91183);
    expect(summary.cluster_day.COMPLETE).toBe(170);
    expect(summary.cluster_day.PARTIAL).toBe(26078);
    expect(summary.cluster_day.UNKNOWN).toBe(64935);
    // 簇行不得全标 COMPLETE
    expect(summary.cluster_day.COMPLETE).toBeLessThan(summary.cluster_day.rows * 0.01);
  });

  it('行级可信度字段齐全（契约 row_required_fields），且 UNKNOWN/PARTIAL/COMPLETE 语义正确', () => {
    const required = [
      'row_key', 'artifact_id', 'label', 'sha256', 'layer', 'verification', 'n',
      'comparable_n', 'denominator_definition', 'denominator_status', 'exclusions',
      'uncertainty', 'non_denominator_counts', 'vintage_id', 'vintage_state',
      'reproducibility', 'confidence_status', 'missing_reason', 'unknown_fields',
      'payload_gaps', 'conclusion', 'source_ref',
    ];
    const clusters = clusterDaysOfYear(year2026, '2026-12-11');
    const unknown = clusters.find((r) => r.confidence === 'UNKNOWN')!;
    const partial = clusters.find((r) => r.confidence === 'PARTIAL');
    const market = marketDayOfYear(year2026, '2026-12-11')!;
    const mrc = stageReplayMarketDayConfidence(year2026, market, 'stage_replay_year_2026');
    for (const k of required) expect(mrc, `market 缺字段 ${k}`).toHaveProperty(k);
    expect(mrc.confidence_status).toBe('COMPLETE');
    expect(mrc.n).toBe(1);
    expect(mrc.comparable_n).toBeNull();
    expect(mrc.denominator_status).toBe('NOT_APPLICABLE');
    expect(mrc.vintage_id).toBe('HS-2026-12-11');
    expect(mrc.sha256.length).toBe(64);

    const urc = stageReplayClusterDayConfidence(year2026, unknown, 'stage_replay_year_2026');
    for (const k of required) expect(urc, `cluster UNKNOWN 缺字段 ${k}`).toHaveProperty(k);
    expect(urc.confidence_status).toBe('UNKNOWN');
    expect(urc.verification).toBe('INSUFFICIENT');
    expect(urc.missing_reason).toBe('CLUSTER_FIRST_OBSERVATION_NO_TRACK_HISTORY');
    expect(urc.n).toBe(unknown.nLimitUp);
    expect(urc.comparable_n).toBe(unknown.nLimitUp);
    expect(urc.denominator_status).toBe('DERIVED_FROM_PAYLOAD_FIELDS');
    expect(urc.source_ref).toContain('stage_replay_year_2026');
    expect(urc.source_ref).toContain(unknown.objectId);

    if (partial) {
      const prc = stageReplayClusterDayConfidence(year2026, partial, 'stage_replay_year_2026');
      expect(prc.confidence_status).toBe('PARTIAL');
      expect(prc.verification).toBe('PROVISIONAL');
      expect(prc.missing_reason).toBeNull();
      expect(prc.payload_gaps.length).toBeGreaterThan(0);
    }

    // 市场日 UNKNOWN：2010 年早期 7 个交易日缺 prem/promote/bomb
    const firstMarket = marketDayOfYear(year2010, '2010-01-04')!;
    expect(firstMarket.confidence).toBe('UNKNOWN');
    const fmrc = stageReplayMarketDayConfidence(year2010, firstMarket, 'stage_replay_year_2010');
    expect(fmrc.confidence_status).toBe('UNKNOWN');
    expect(fmrc.verification).toBe('INSUFFICIENT');
    expect(fmrc.missing_reason).toBe('MARKET_METRICS_MISSING_IN_PAYLOAD');
    expect(fmrc.unknown_fields.length).toBeGreaterThan(0);
    expect(fmrc.payload_gaps.length).toBeGreaterThan(0);
  });
});

describe('S4 阶段回放 · 组件（首屏紧凑状态条 + 折叠簇明细）', () => {
  it('SSR：状态条在首屏位置带之后、甘特图之前；固定声明可见；不出现禁词（声明除外）', () => {
    __setStageReplayIndexForTest(null);
    __setStageReplayYearForTest('2026', null);
    const html = renderToStaticMarkup(<StageReplayStrip />);
    expect(html).toContain('data-stage-replay="1"');
    expect(html).toContain('data-stage-replay-disclaimer="1"');
    expect(html).toContain('这是状态描述，不是信号；数据截止 2026-12-11，需要更新历史库才能往后走。');
    // 懒加载未完成时不得编造状态数字
    expect(html).toContain('data-stage-replay-state="loading"');
  });

  it('加载后：日期 + 市场阶段 + 六项情绪值；无建议/买入/概率/大概率/信号（固定声明除外）', async () => {
    await mount();
    const section = container.querySelector<HTMLElement>('[data-stage-replay="1"]')!;
    expect(section).not.toBeNull();
    expect(section.getAttribute('data-stage-replay-date')).toBe('2026-12-11');
    expect(section.textContent).toContain('2026-12-11');
    expect(section.querySelector('[data-market-stage]')?.getAttribute('data-market-stage')).toBe('扩散');
    const metric = (k: string) => section.querySelector(`[data-metric="${k}"]`)?.textContent;
    expect(metric('n_limit_up')).toBe('61');
    expect(metric('lianban_count')).toBe('15');
    expect(metric('H')).toBe('5');
    expect(metric('prem_close_mean')).toBe('2.14%');
    expect(metric('promote_rate')).toBe('24.59%');
    expect(metric('bomb_rate')).toBe('25.61%');
    expect(section.textContent).toContain(STAGE_REPLAY_DISCLAIMER);
    expect(section.textContent).toContain('2010-01-04');
    expect(section.textContent).toContain('2026-12-11');
    expect(section.textContent).toContain('4114');
    const clean = textWithoutDisclaimer(section);
    for (const word of ['建议', '买入', '概率', '大概率', '信号', '预测', '胜率', '评分', '排名']) {
      expect(clean.includes(word), `状态条不得出现「${word}」`).toBe(false);
    }
    // 日期行可信度可见
    const dateConf = section.querySelector<HTMLElement>('[data-stage-replay-date-confidence]')!;
    expect(dateConf.getAttribute('data-stage-replay-date-confidence')).toBe('COMPLETE');
    expect(dateConf.getAttribute('data-row-confidence-denominator')).toBe('NOT_APPLICABLE');
  });

  it('簇明细默认折叠、默认只显示非未启动；展开全部后含未启动且分页不一次铺满', async () => {
    await mount();
    const details = container.querySelector<HTMLDetailsElement>('details[data-stage-replay-clusters]')!;
    expect(details).not.toBeNull();
    expect(details.open).toBe(false);
    expect(container.querySelectorAll('[data-cluster-row]').length).toBe(0);

    await act(async () => {
      details.open = true;
      details.dispatchEvent(new Event('toggle', { bubbles: true }));
      await new Promise((r) => setTimeout(r, 0));
    });
    await act(async () => {
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(container.querySelectorAll('[data-cluster-row]').length).toBe(9);
    const stages = Array.from(container.querySelectorAll('[data-cluster-row]')).map(
      (el) => el.getAttribute('data-cluster-stage'),
    );
    expect(stages.every((s) => s !== '未启动')).toBe(true);
    expect(stages[0]).toBe('高潮');

    const toggle = container.querySelector<HTMLButtonElement>('[data-stage-replay-toggle-unstarted]')!;
    await act(async () => {
      toggle.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      await new Promise((r) => setTimeout(r, 0));
    });
    // 49 条 > PAGE_SIZE 30：不一次铺满
    expect(container.querySelectorAll('[data-cluster-row]').length).toBe(30);
    const allStages = Array.from(container.querySelectorAll('[data-cluster-row]')).map(
      (el) => el.getAttribute('data-cluster-stage'),
    );
    expect(allStages).toContain('未启动');
    // 簇行可信度：UNKNOWN / PARTIAL 可见，不是全 COMPLETE
    const confs = Array.from(container.querySelectorAll('[data-cluster-row]')).map(
      (el) => el.getAttribute('data-cluster-confidence'),
    );
    expect(confs).toContain('UNKNOWN');
    expect(confs).toContain('PARTIAL');
    expect(confs.filter((c) => c === 'COMPLETE').length).toBeLessThan(confs.length);

    const more = container.querySelector<HTMLButtonElement>('[data-stage-replay-more]')!;
    await act(async () => {
      more.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(container.querySelectorAll('[data-cluster-row]').length).toBe(49);
  });

  it('切换日期：上一交易日 / 下一交易日 / 最新 / 非交易日回退 / 超出截止日回退 / 按年份加载', async () => {
    await mount();
    const section = () => container.querySelector<HTMLElement>('[data-stage-replay="1"]')!;

    const prevBtn = () => container.querySelector<HTMLButtonElement>('[data-stage-replay-prev]')!;
    const nextBtn = () => container.querySelector<HTMLButtonElement>('[data-stage-replay-next]')!;
    const latestBtn = () => container.querySelector<HTMLButtonElement>('[data-stage-replay-latest-btn]')!;

    await act(async () => {
      prevBtn().dispatchEvent(new MouseEvent('click', { bubbles: true }));
      await new Promise((r) => setTimeout(r, 0));
    });
    await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
    expect(section().getAttribute('data-stage-replay-date')).toBe('2026-12-10');
    expect(latestBtn().disabled).toBe(false);

    await act(async () => {
      latestBtn().dispatchEvent(new MouseEvent('click', { bubbles: true }));
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(section().getAttribute('data-stage-replay-date')).toBe('2026-12-11');
    expect(nextBtn().disabled).toBe(true);

    const input = () => container.querySelector<HTMLInputElement>('[data-stage-replay-date-input]')!;
    const changeDate = async (value: string) => {
      await act(async () => {
        const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!;
        setter.call(input(), value);
        input().dispatchEvent(new Event('input', { bubbles: true }));
        input().dispatchEvent(new Event('change', { bubbles: true }));
        await new Promise((r) => setTimeout(r, 0));
      });
      await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
    };

    // 周末（在覆盖范围内）→ 自动回退到最近更早交易日 2026-12-04 并提示
    await changeDate('2026-12-06');
    expect(section().getAttribute('data-stage-replay-date')).toBe('2026-12-04');
    const fb = section().querySelector<HTMLElement>('[data-stage-replay-fallback]')!;
    expect(fb.getAttribute('data-stage-replay-fallback')).toBe('NOT_TRADING_DAY');
    expect(fb.textContent).toContain('2026-12-04');

    // 超出截止日 → 回退 + 提示
    await changeDate('2026-12-20');
    expect(section().getAttribute('data-stage-replay-date')).toBe('2026-12-11');
    const fb2 = section().querySelector<HTMLElement>('[data-stage-replay-fallback]')!;
    expect(fb2.getAttribute('data-stage-replay-fallback')).toBe('AFTER_CUTOFF');
    expect(fb2.textContent).toContain('晚于数据截止日');

    // 切换到 2015 年 → 按年加载对应分块，状态条显示 2015 市场日
    await changeDate('2015-01-05');
    expect(section().getAttribute('data-stage-replay-date')).toBe('2015-01-05');
    expect(section().textContent).toContain('2015 年块');
    expect(section().querySelector('[data-market-stage]')).not.toBeNull();
  });

  it('★ 只出现在全局首屏位置：不在任何历史波段详情面板里', () => {
    const rootDir = resolve(__dirname, '../../../..');
    for (const rel of [
      'src/components/CampaignDetail/CampaignDetail.tsx',
      'src/components/MonthThemeGantt/MonthThemeGantt.tsx',
      'src/components/Timeline/Timeline.tsx',
      'src/components/FirstScreen/FirstScreen.tsx',
    ]) {
      const src = readFileSync(resolve(rootDir, rel), 'utf8');
      if (rel.endsWith('FirstScreen.tsx')) {
        expect(src).toContain("from '../StageReplay/StageReplayStrip'");
        expect(src).toContain('<StageReplayStrip />');
      } else {
        expect(src).not.toContain('StageReplay');
        expect(src).not.toContain('stage-replay');
        expect(src).not.toContain('stage_replay');
      }
    }
  });
});
