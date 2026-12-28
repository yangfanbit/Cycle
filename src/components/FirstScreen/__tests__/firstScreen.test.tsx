/**
 * 首屏改版（2026-12-12 · 方案 B）回归。
 *
 * 改版前实测（1440×900）：整页 19.24 屏 / 28,121 字、首屏 0 个对象 0 条结论、
 * 当前侧占 51% 页高 / 71% 文本、新题材线索 34 条占 6,587px。
 *
 * 这里钉死的是**信息架构**，不是像素：
 *   ① 首屏必须有唯一位置带 + ≥5 张结论卡（三层结构齐全）；
 *   ② 首屏不得出现命中率 / 超额收益 / 代表股 / score / 排名 / 概率 / 买卖措辞；
 *   ③ 位置带的「本月在窗主题」必须与历史机会地图页头是**同一个数**；
 *   ④ 四视角锚点仍可达（且标为推导链展开目标），当前对象不得出现在 Timeline 历史行里；
 *   ⑤ Timeline 默认只展开 Campaign 层，事件 / 规律 / 时间观察折叠但内容仍在 DOM 中。
 *
 * 只用 SSR（node 环境）断言，不依赖浏览器运行时。
 */
import { describe, it, expect } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';

import App from '../../../App';
import { conclusionCardsOf, isoWeekOf } from '../../../data/timeline/firstScreen';

const html = renderToStaticMarkup(<App />);

/** 首屏区段：`#first-screen` → 月份 × 主题甘特图（第一视觉） */
function firstScreenHtml(): string {
  const start = html.indexOf('id="first-screen"');
  const end = html.indexOf('data-primary-view="map"');
  expect(start).toBeGreaterThan(-1);
  expect(end).toBeGreaterThan(start);
  return html.slice(start, end);
}

function insideDetails(pos: number): boolean {
  const before = html.slice(0, pos);
  return (before.match(/<details\b/g) ?? []).length > (before.match(/<\/details>/g) ?? []).length;
}

describe('首屏（方案 B）：位置带 + 结论卡', () => {
  it('★ 位置带唯一，且在月份 × 主题甘特图 / 档案层之前', () => {
    expect((html.match(/data-position-band="1"/g) ?? []).length).toBe(1);
    const bandPos = html.indexOf('data-position-band="1"');
    expect(bandPos).toBeLessThan(html.indexOf('data-primary-view="map"'));
    expect(bandPos).toBeLessThan(html.indexOf('data-core-view="view-timeline"'));
    expect(bandPos).toBeGreaterThan(-1);
  });

  it('★ 位置带四段齐全：Today → 年内第 N 周 → 本月在窗主题 → 进入历史同期', () => {
    const band = firstScreenHtml().slice(0, firstScreenHtml().indexOf('<ol'));
    expect(band).toContain('Today');
    expect(band).toContain('年内第');
    expect(band).toContain('本月在窗主题');
    expect(band).toContain('href="#view-calendar"');
  });

  it('★★ 位置带与地图共用同一计数（SSR 懒加载未完成时都如实显示「—」，不编造数字）', () => {
    // SSR 不执行 useEffect：甘特图 JSON 尚未按需加载 → 位置带与地图页头都不得编造计数
    expect(html).toMatch(/本月在窗主题\s*<strong>—<\/strong>/);
    expect(html).toContain('data-month-theme-gantt="1"');
    expect(html).toContain('data-gantt-state="loading"');
    expect(html).not.toContain('data-month-theme-count="');
  });

  it('★ ISO 周号是纯日期函数（不随运行时时区变化）', () => {
    expect(isoWeekOf('2026-01-01')).toBe(1);
    expect(isoWeekOf('2026-12-12')).toBe(50);
    expect(isoWeekOf('2020-12-31')).toBe(53);
  });

  it('★★ 首屏至少 5 张结论卡，且三层结构齐全（结论 / 可信度 / 推导链）', () => {
    const screen = firstScreenHtml();
    const cards = screen.match(/data-conclusion-card="/g) ?? [];
    expect(cards.length).toBeGreaterThanOrEqual(5);
    expect(screen.match(/data-verdict-text="1"/g)?.length).toBe(cards.length);
    expect(screen.match(/data-confidence="1"/g)?.length).toBe(cards.length);
    expect(screen.match(/data-derivation="1"/g)?.length).toBe(cards.length);
    // 推导链五环齐全，且每环写明出处
    for (const key of ['event', 'mapping', 'analogy', 'aftermath', 'diff']) {
      expect(screen.match(new RegExp(`data-chain-step="${key}"`, 'g'))?.length).toBe(cards.length);
      expect(screen.match(new RegExp(`data-chain-source="${key}"`, 'g'))?.length).toBe(cards.length);
    }
    // 默认折叠：推导链的 <details> 不得带 open
    expect(screen).not.toMatch(/<details[^>]*data-derivation="1"[^>]*\sopen/);
  });

  it('★ 结论卡默认折叠（保证第一视觉甘特图在 1440×900 首屏可见；内容仍在 DOM）', () => {
    const pos = html.indexOf('data-conclusion-cards="1"');
    expect(pos).toBeGreaterThan(-1);
    const tagStart = html.lastIndexOf('<details', pos);
    const openingTag = html.slice(tagStart, html.indexOf('>', pos) + 1);
    expect(openingTag).toContain('fs-cards-fold');
    expect(openingTag).not.toMatch(/\sopen(=|\s|>)/);
  });

  it('★★ 首屏无命中率 / 超额收益 / 代表股 / score / 排名 / 概率 / 买卖措辞', () => {
    const screen = firstScreenHtml();
    for (const word of ['命中率', '超额收益', '代表股', 'score', '排名', '概率', '胜率', '买入', '卖出', '加仓', '减仓']) {
      expect(screen.includes(word), `首屏不得出现「${word}」`).toBe(false);
    }
  });

  it('★★ 结论卡只取当前研究对象：已退出跟踪的不进首屏', () => {
    const cards = conclusionCardsOf();
    expect(cards.length).toBeGreaterThanOrEqual(5);
    expect(cards.length).toBeLessThanOrEqual(6);
    expect(cards.some((c) => c.id === 'OPTICAL-LINK')).toBe(false);   // RETIRED
    // CORE 优先：前若干张必须是 CORE 档
    const firstObserve = cards.findIndex((c) => c.tier !== 'CORE');
    if (firstObserve > 0) {
      expect(cards.slice(firstObserve).every((c) => c.tier !== 'CORE')).toBe(true);
    }
  });

  it('★★ 当前对象不与档案层 Timeline 历史行并列；锚点仍可达', () => {
    // 档案层：按年 Timeline 已降级为默认折叠的 <details>（内容仍在）
    const archivePos = html.indexOf('data-core-view="view-timeline"');
    expect(archivePos).toBeGreaterThan(-1);
    const archiveTagStart = html.lastIndexOf('<details', archivePos);
    const archiveOpeningTag = html.slice(archiveTagStart, html.indexOf('>', archivePos) + 1);
    expect(archiveOpeningTag).toContain('archive-layer');
    expect(archiveOpeningTag).not.toMatch(/\sopen(=|\s|>)/);
    const lifecyclePos = html.indexOf('data-core-view="view-lifecycle"');
    const timeline = html.slice(archivePos, lifecyclePos);
    expect(timeline).toContain('class="timeline"');
    expect(timeline).not.toContain('data-conclusion-card');

    // 第一视觉 = 月份 × 主题甘特图；本月在窗主题并入该图页头（旧锚点保留为别名）
    expect(html).toContain('id="view-map"');
    expect(html).toContain('data-primary-view="map"');
    expect(html).toContain('data-month-theme-gantt="1"');
    expect(html).not.toContain('data-month-axis="1"');
    expect(html).toContain('id="view-calendar"');
    for (const id of ['view-map', 'view-timeline', 'view-lifecycle', 'view-analogy']) {
      expect(html).toContain(`id="${id}"`);
      expect(html).toContain(`href="#${id}"`);
    }
    // Lifecycle / SA 仍为推导链展开目标（标题降级），但不在 <details> 里
    for (const id of ['view-lifecycle', 'view-analogy']) {
      expect(html).toMatch(new RegExp(`data-core-view="${id}"[^>]*data-demoted="1"`));
    }
  });

  it('★ 档案层 Timeline：外层默认折叠；展开后只显示 Campaign 层，其余层折叠但内容仍在', () => {
    const campaignsPos = html.indexOf('data-timeline-layer="campaigns"');
    expect(campaignsPos).toBeGreaterThan(-1);
    // 2026-12-12：Timeline 降为档案层，整段包在默认折叠的 <details> 内（契约变更）
    expect(insideDetails(campaignsPos)).toBe(true);
    const archiveMarker = html.lastIndexOf('data-archive-layer="1"', campaignsPos);
    expect(archiveMarker).toBeGreaterThan(-1);
    const outerStart = html.lastIndexOf('<details', archiveMarker);
    const outerTag = html.slice(outerStart, html.indexOf('>', archiveMarker) + 1);
    expect(outerTag).toContain('archive-layer');
    expect(outerTag).not.toMatch(/\sopen(=|\s|>)/);

    for (const layer of ['events', 'rules', 'time-observation']) {
      const pos = html.indexOf(`data-timeline-layer="${layer}"`);
      expect(pos, `${layer} 层应仍在页面中`).toBeGreaterThan(-1);
      const tagStart = html.lastIndexOf('<details', pos);
      expect(tagStart).toBeGreaterThan(-1);
      const openingTag = html.slice(tagStart, html.indexOf('>', pos) + 1);
      expect(openingTag).not.toMatch(/\sopen(=|\s|>)/);
    }
  });

  it('★ 首屏之后不再有「当前侧（辅助）」独立大区块：当前侧改为默认折叠的钻取项', () => {
    const auxPos = html.indexOf('id="current-aux"');
    expect(auxPos).toBeGreaterThan(-1);
    const tagStart = html.lastIndexOf('<details', auxPos);
    const openingTag = html.slice(tagStart, html.indexOf('>', auxPos) + 1);
    expect(openingTag).toContain('aux-drill');
    expect(openingTag).not.toMatch(/\sopen(=|\s|>)/);
    expect(html.includes('当前侧（辅助）')).toBe(false);

    // 线索池独立、默认折叠
    const poolPos = html.indexOf('data-lead-pool="1"');
    expect(poolPos).toBeGreaterThan(-1);
    const poolTagStart = html.lastIndexOf('<details', poolPos);
    const poolOpeningTag = html.slice(poolTagStart, html.indexOf('>', poolPos) + 1);
    expect(poolOpeningTag).not.toMatch(/\sopen(=|\s|>)/);
  });
});
