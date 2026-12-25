// @vitest-environment jsdom
/**
 * 月份轴地图 · 窗口下钻（2026-12-12）。
 *
 * 旧地图点主题即止：能看到「汽车 6 月窗口 n=3」，却看不到那 3 年是哪些对象。
 * 本测试锁定新链路：**窗口胶囊 → 那几年的历史对象 → CampaignDetail**。
 *
 * 同时锁定两条语义：
 *   · n ≤ 2 的窗口必须显示「仅出现过」，不得只给一个数字；
 *   · 下钻面板只列计数与对象，不出现概率 / 胜率 / 推荐分 / 预测。
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { createRoot, type Root } from 'react-dom/client';
import { act } from 'react';

import { SeasonalMap } from '../SeasonalMap';
import { researchTimelineSource } from '../../../data/timeline/timelineAdapter';
import { seasonalMapRows, themeAnnualRowsOf } from '../../../data/timeline/themeAnnualWindow';

const rows = seasonalMapRows(themeAnnualRowsOf(researchTimelineSource()));
const container = document.createElement('div');
let root: Root | null = null;

beforeEach(() => {
  (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  document.body.appendChild(container);
});
afterEach(() => {
  act(() => root?.unmount());
  root = null;
  container.innerHTML = '';
  container.remove();
  (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = false;
});

function renderMap(onOpenObject = vi.fn()) {
  act(() => {
    root = createRoot(container);
    root.render(
      <SeasonalMap
        rows={rows}
        today="2026-12-12"
        openTheme={null}
        onOpenTheme={() => {}}
        monthThemeCount={6}
        onOpenObject={onOpenObject}
      />,
    );
  });
  return onOpenObject;
}

function rowOf(label: string): HTMLElement {
  const row = [...container.querySelectorAll<HTMLElement>('[data-month-axis="1"]')].find((el) =>
    el.textContent?.includes(label),
  );
  if (!row) throw new Error(`missing row: ${label}`);
  return row;
}

describe('月份轴地图 · 窗口下钻', () => {
  it('★ 汽车 6 月窗口 n=3：展开后列出 2020 / 2021 / 2025 三条对象', () => {
    renderMap();
    const car = rowOf('汽车');
    const june = car.querySelector<HTMLButtonElement>('[data-window-cluster][data-cluster-start="6"]')!;
    expect(june.textContent).toContain('在 3 个年份出现');
    expect(june.textContent).toContain('2020');
    expect(june.textContent).toContain('2025');

    act(() => june.click());
    const detail = container.querySelector<HTMLElement>('[data-window-detail="1"]');
    expect(detail).not.toBeNull();
    expect(detail!.textContent).toContain('汽车 · 6–8月');
    expect(detail!.textContent).toContain('本窗口历史对象数');
    expect(detail!.textContent).toContain('覆盖 3 个年份');
    expect(
      detail!.querySelector('[data-window-object-count]')?.getAttribute('data-window-object-count'),
    ).toBe('3');
    expect(detail!.textContent).toContain('年份：2020 · 2021 · 2025');
    const items = [...detail!.querySelectorAll('.sm-wd-item')];
    expect(items).toHaveLength(3);
    expect(items.map((x) => x.textContent).join(' ')).toContain('2020-06-11');
  });

  it('★ 点「查看历史案例」进入具体对象（带年份），不是停在主题', () => {
    const onOpenObject = renderMap();
    const car = rowOf('汽车');
    act(() => car.querySelector<HTMLButtonElement>('[data-cluster-start="6"]')!.click());
    const open = container.querySelector<HTMLButtonElement>('[data-window-detail="1"] .sm-wd-open')!;
    act(() => open.click());
    expect(onOpenObject).toHaveBeenCalledTimes(1);
    const [id, year] = onOpenObject.mock.calls[0];
    expect(typeof id).toBe('string');
    expect(id.length).toBeGreaterThan(0);
    expect(year).toBe(2020);
  });

  it('★ n ≤ 2 的窗口必须写「仅出现过」，不得只给数字', () => {
    renderMap();
    const clusters = [...container.querySelectorAll<HTMLButtonElement>('[data-window-cluster]')];
    for (const chip of clusters) {
      const n = Number(chip.getAttribute('data-cluster-n'));
      if (n <= 2) expect(chip.textContent).toContain('仅出现过');
    }
  });

  it('★ 下钻面板不含概率 / 胜率 / 推荐分 / 预测数值', () => {
    renderMap();
    act(() => rowOf('汽车').querySelector<HTMLButtonElement>('[data-cluster-start="6"]')!.click());
    const detail = container.querySelector<HTMLElement>('[data-window-detail="1"]')!;
    // 允许出现「不构成概率 / 胜率 / 预测」这类**否定句**；禁止的是带数值或百分号的概率表达。
    expect(detail.textContent).not.toMatch(/(胜率|推荐分|命中率|预测值|概率)\s*[=:：]?\s*\d/);
    expect(detail.textContent).not.toContain('%');
  });
});
