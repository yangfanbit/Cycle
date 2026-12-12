/**
 * ★★ 2026-12-08 产品定义裁决（A）的入口回归：
 *
 * 主产品 = 历史机会地图 / 时间轴 + 四视角。
 *   · Timeline 是第一视觉（四视角中的第一个，且真实渲染）；
 *   · Calendar Lens / Lifecycle Lens / Structural Analogy 均在主路径上，
 *     常驻展开，**不得**被 `<details>` / `hidden` 默认折叠；
 *   · 「历史档案视图（只读）」这类自我降级表述必须消失；
 *   · 研究工作台保留，但页头只以「辅助入口」出现。
 *
 * 只断言**入口与信息架构**，不改变任何视角内部语义（AGENTS.md §5）。
 * 使用 SSR（node 环境）而非 jsdom，避免测试依赖浏览器运行时。
 */
import { describe, it, expect } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';

import App from '../../App';

const html = renderToStaticMarkup(<App />);

const CORE_VIEWS = ['view-timeline', 'view-calendar', 'view-lifecycle', 'view-analogy'];

function indexOfCoreView(id: string): number {
  return html.indexOf(`data-core-view="${id}"`);
}

/**
 * 某个位置是否落在 `<details>` 内部（按开闭标签深度判断）。
 *
 * ★ 2026-12-12 方案 B 起，页面里必然**先于四视角**出现 `<details>`
 *   （首屏结论卡的推导链、Timeline 里默认折叠的事件 / 规律 / 时间观察层），
 *   因此「四视角早于第一个 `<details>`」这条旧写法不再等价于「四视角未被折叠」，
 *   改为直接判断四视角的 section 是否被包在 `<details>` 内。
 */
function insideDetails(pos: number): boolean {
  const before = html.slice(0, pos);
  const opens = (before.match(/<details\b/g) ?? []).length;
  const closes = (before.match(/<\/details>/g) ?? []).length;
  return opens > closes;
}

describe('2026-12-08 裁决 A：主产品入口 = 四视角 + 历史机会地图', () => {
  it('★★ Timeline 是第一视觉，四视角按顺序常驻展开', () => {
    const positions = CORE_VIEWS.map(indexOfCoreView);
    for (let i = 0; i < positions.length; i += 1) {
      expect(positions[i], `${CORE_VIEWS[i]} 应渲染`).toBeGreaterThan(-1);
      if (i > 0) expect(positions[i]).toBeGreaterThan(positions[i - 1]);
    }

    // Timeline 是第一视觉：四视角的第一个，且真实渲染出时间轴
    expect(positions[0]).toBeLessThan(positions[1]);
    const timelineSectionStart = html.lastIndexOf('<section', positions[0]);
    const timelineSection = html.slice(timelineSectionStart, positions[1]);
    expect(timelineSection).toContain('class="timeline"');

    // 四视角均不在 `<details>` 内（推导链 / 折叠层可以有，但不得包住四视角）
    const firstDetails = html.indexOf('<details');
    expect(firstDetails, '页面应仍有收起的附加明细（证明检查有效）').toBeGreaterThan(-1);
    for (let i = 0; i < positions.length; i += 1) {
      expect(insideDetails(positions[i]), `${CORE_VIEWS[i]} 不得被 <details> 默认折叠`).toBe(false);
    }

    // 每个核心视角自身的 section 开标签不得带 hidden
    for (const pos of positions) {
      const tagStart = html.lastIndexOf('<section', pos);
      const openingTag = html.slice(tagStart, html.indexOf('>', pos) + 1);
      expect(openingTag).not.toContain('hidden');
    }
  });

  it('★★ 不再自我降级为「历史档案（只读）」；工作台只作辅助入口', () => {
    expect(html.includes('data-archive-banner')).toBe(false);
    expect(html).not.toContain('历史档案视图');

    const navStart = html.indexOf('class="app-viewnav"');
    expect(navStart).toBeGreaterThan(-1);
    const navHtml = html.slice(navStart, html.indexOf('</nav>', navStart));
    expect(navHtml).toContain('href="#view-timeline"');
    expect(navHtml).toContain('href="./workbench.html"');
    expect(navHtml).toContain('辅助入口');
    // 页头导航的第一项必须是 Timeline，不是工作台
    expect(navHtml.indexOf('href="#view-timeline"'))
      .toBeLessThan(navHtml.indexOf('href="./workbench.html"'));
  });

  it('★★ 当前候选面收成一个：完整清单只在「当前侧（辅助）」，结构类比只留对象选择器 + SA', () => {
    // 完整清单只出现一次（含 7 个当前对象的三日期行）
    expect((html.match(/data-candidate-buckets="1"/g) ?? []).length).toBe(1);
    expect((html.match(/data-object-dates="1"/g) ?? []).length).toBe(7);

    // 结构类比视角：只有对象选择器（select），没有第二个候选列表 / 日历同期
    const analogyStart = indexOfCoreView('view-analogy');
    const auxStart = html.indexOf('id="current-aux"', analogyStart);
    expect(analogyStart).toBeGreaterThan(-1);
    expect(auxStart, '「当前侧（辅助）」应紧随四视角之后').toBeGreaterThan(analogyStart);
    const analogy = html.slice(analogyStart, auxStart);
    expect(analogy).toContain('id="ctl-sa-object"');
    expect((analogy.match(/id="ctl-sa-object"/g) ?? []).length).toBe(1);
    expect(analogy).not.toContain('data-candidate=');
    expect(analogy).not.toContain('日历同期视角');
    expect(analogy).not.toContain('可能相关因素');
  });
});
