/**
 * ★★ 2026-12-28 用户决定：产品第一视觉 = **月份 × 主题历史分布甘特图**
 *（从 THREEC-LAB 迁入的 A 参考口径；旧 37 窗口 SeasonalMap 已移除，不并存）。
 *
 * 契约变更（不是行为回归）：
 *   · 第一视觉从「月份轴 37 窗口机会地图」改为「月份 × 主题历史分布甘特图」；
 *   · 按年 Timeline 仍为**档案层**（默认折叠的 `<details>`，内容一项不删）；
 *   · Calendar Lens 的「本月在窗主题」并入甘特图页头，不再单列大区块；
 *   · Lifecycle / Structural Analogy 仍为主路径上的常驻视角，标题降级为推导链目标。
 *
 * 只断言**入口与信息架构**，不改变任何视角内部语义（AGENTS.md §5）。
 * 使用 SSR（node 环境）而非 jsdom，避免测试依赖浏览器运行时。
 */
import { describe, it, expect } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';

import App from '../../App';

const html = renderToStaticMarkup(<App />);

const CORE_VIEWS = ['view-lifecycle', 'view-analogy'];

function indexOfCoreView(id: string): number {
  return html.indexOf(`data-core-view="${id}"`);
}

/**
 * 某个位置是否落在 `<details>` 内部（按开闭标签深度判断）。
 *
 * ★ 2026-12-12 起，档案层 Timeline 本身就是 `<details>`；
 *   因此这里只用于检查 Lifecycle / SA **不得**被折叠。
 */
function insideDetails(pos: number): boolean {
  const before = html.slice(0, pos);
  const opens = (before.match(/<details\b/g) ?? []).length;
  const closes = (before.match(/<\/details>/g) ?? []).length;
  return opens > closes;
}

describe('2026-12-28 第一视觉：月份 × 主题甘特图 + 档案层 Timeline', () => {
  it('★★ 月份 × 主题甘特图是第一视觉；按年 Timeline 是档案层（默认折叠、内容仍在）', () => {
    const mapPos = html.indexOf('data-primary-view="map"');
    const archivePos = html.indexOf('data-core-view="view-timeline"');
    expect(mapPos, '第一视觉应渲染').toBeGreaterThan(-1);
    expect(archivePos, '档案层应渲染').toBeGreaterThan(-1);
    expect(mapPos).toBeLessThan(archivePos);

    // 第一视觉必须是月份 × 主题甘特图，不是时间轴 / 事件列表；旧 SeasonalMap 不得并存
    const mapSectionStart = html.lastIndexOf('<section', mapPos);
    const mapSection = html.slice(mapSectionStart, archivePos);
    expect(mapSection).toContain('data-month-theme-gantt="1"');
    expect(mapSection).toContain('历史分布，不是概率也不是规律');
    expect(mapSection).toContain('PIT 收益相关性近似 + 人工归并，非官方分类');
    expect(mapSection).not.toContain('class="seasonal-block"');
    expect(mapSection).not.toContain('data-month-axis="1"');

    // 档案层 Timeline：包在默认折叠的 <details> 内，且真实渲染出时间轴
    const archiveTagStart = html.lastIndexOf('<details', archivePos);
    const archiveTag = html.slice(archiveTagStart, html.indexOf('>', archivePos) + 1);
    expect(archiveTag).toContain('archive-layer');
    expect(archiveTag).not.toMatch(/\sopen(=|\s|>)/);
    const lifecyclePos = indexOfCoreView('view-lifecycle');
    expect(html.slice(archivePos, lifecyclePos)).toContain('class="timeline"');

    // Lifecycle / SA 仍常驻、不在 <details> 内
    const positions = CORE_VIEWS.map(indexOfCoreView);
    for (let i = 0; i < positions.length; i += 1) {
      expect(positions[i], `${CORE_VIEWS[i]} 应渲染`).toBeGreaterThan(archivePos);
      if (i > 0) expect(positions[i]).toBeGreaterThan(positions[i - 1]);
      expect(insideDetails(positions[i]), `${CORE_VIEWS[i]} 不得被 <details> 默认折叠`).toBe(false);
    }
  });

  it('★★ 页头导航：月份 × 主题甘特图第一项，工作台只作辅助入口', () => {
    expect(html.includes('data-archive-banner')).toBe(false);
    expect(html).not.toContain('历史档案视图');

    const navStart = html.indexOf('class="app-viewnav"');
    expect(navStart).toBeGreaterThan(-1);
    const navHtml = html.slice(navStart, html.indexOf('</nav>', navStart));
    expect(navHtml).toContain('href="#view-map"');
    expect(navHtml).toContain('href="#view-timeline"');
    expect(navHtml).toContain('href="./workbench.html"');
    expect(navHtml).toContain('辅助入口');
    // 第一项必须是月份 × 主题甘特图，不是 Timeline / 工作台
    expect(navHtml.indexOf('href="#view-map"'))
      .toBeLessThan(navHtml.indexOf('href="#view-timeline"'));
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
