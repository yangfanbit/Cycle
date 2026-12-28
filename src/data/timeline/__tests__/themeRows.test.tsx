import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { SamePeriodView } from '../../../components/SamePeriodView/SamePeriodView';
import { CurrentTimeLens } from '../../../components/CurrentTimeLens/CurrentTimeLens';
import {
  UNTITLED_THEME_KEY,
  UNTITLED_THEME_TITLE,
  primaryThemeName,
  themeRowsOf,
} from '../themeRows';
import {
  previewTimelineSource,
  samePeriodCampaigns,
  verifiedTimelineSource,
} from '../timelineAdapter';
import { fixtureCampaigns } from '../../../../tests/fixtures/campaignFixtures';

/**
 * V1.8.1 主题级历史机会视图测试（11 项场景 + IA / 产品约束）。
 *
 * 分组：
 *   - 主题分组 1–8：一行一主题 / 主主题选取 / 同主题多条不合并 / RC badge /
 *                    阶段映射 / 相关概念 / 未标注主题 / 与 samePeriodCampaigns 口径一致
 *   - IA 9：Timeline 在前、Lens 在后（页面顺序）
 *   - 产品 10：无交易建议措辞
 *   - 产品 11：不由 Event 自动生成相关因素
 *   - 5b（F-MED-1 回归）：跨年 Campaign 明细 year = 所属展示年份（不是起始年）；
 *                          汽车单年度各行零变化
 */

const SEPT = 9; // 9 月 → 窗口 08-15 ~ 10-15
const TODAY = '2026-09-13';

/** 渲染顺序提取：同时含两个视图的页面片段中，Timeline 必须先于 Lens 出现 */
function indexOfFirst(hay: string, needle: string): number {
  return hay.indexOf(needle);
}

/* ---------------- 主题分组 1–8 ---------------- */

describe('1. 一行 = 一个主主题（不是一行一个 Campaign）', () => {
  it('9 月窗口：主题行数量 < 同期 Campaign 总数（已聚类）', () => {
    const src = previewTimelineSource();
    const result = themeRowsOf(src, SEPT);
    const totalCampaigns = samePeriodCampaigns(src, SEPT)
      .flatMap((r) => r.campaigns).length;
    expect(result.rows.length).toBeGreaterThan(0);
    expect(result.rows.length).toBeLessThan(totalCampaigns);
  });

  it('每行的 themeKey = 该组主主题名，且行内每条行情都归属于同一主主题', () => {
    const result = themeRowsOf(previewTimelineSource(), SEPT);
    for (const row of result.rows) {
      for (const e of row.campaigns) {
        if (row.untitled) {
          expect(e.mainTheme).toBeNull();
        } else {
          expect(e.mainTheme).toBe(row.themeKey);
        }
      }
    }
  });
});

describe('2. 主主题选取：role=main 优先，否则第一个主题', () => {
  it('primaryThemeName：main 优先于 related', () => {
    expect(
      primaryThemeName({
        themes: [
          { name: '汽车', role: 'related' },
          { name: '新能源汽车/电池', role: 'main' },
        ],
      }),
    ).toBe('新能源汽车/电池');
  });

  it('primaryThemeName：无 main 时取第一个；无主题时 null（不编造）', () => {
    expect(primaryThemeName({ themes: [{ name: 'A', role: 'secondary' }] })).toBe('A');
    expect(primaryThemeName({ themes: [] })).toBeNull();
  });
});

describe('3. 同主题多条独立行情：聚类但不合并（明细仍逐条）', () => {
  it('新能源汽车/电池 主题在 2020/2021/2022 各有一条独立行情，全部保留', () => {
    const result = themeRowsOf(previewTimelineSource(), SEPT);
    const row = result.rows.find((r) => r.themeKey === '新能源汽车/电池');
    // 2020 与 2021 该主题为 main；2022 为 related（归入 汽车消费/购置税刺激 主主题）
    expect(row).toBeDefined();
    const years = row!.campaigns.map((e) => e.year);
    expect(years).toContain(2020);
    expect(years).toContain(2021);
    // 独立行情不合并：每条有各自 campaign_id
    const ids = new Set(row!.campaigns.map((e) => e.campaign_id));
    expect(ids.size).toBe(row!.campaigns.length);
  });

  it('行内明细按年份升序，且每条携带原始 campaign 对象（供 selection 使用）', () => {
    const result = themeRowsOf(previewTimelineSource(), SEPT);
    for (const row of result.rows) {
      const ys = row.campaigns.map((e) => e.year);
      expect([...ys].sort((a, b) => a - b)).toEqual(ys);
      for (const e of row.campaigns) {
        expect(e.campaign.campaign_id).toBe(e.campaign_id);
      }
    }
  });
});

describe('4. RC 保留独立行情身份（badge，不升级状态、不合并进正式 Campaign）', () => {
  it('2023 RC-2023-HUAWEI 与 2024 RC-2024-SECONDARY 均为 kind=candidate', () => {
    const result = themeRowsOf(previewTimelineSource(), SEPT);
    const all = result.rows.flatMap((r) => r.campaigns);
    const rc2023 = all.find((e) => e.campaign_id === 'RC-2023-HUAWEI');
    const rc2024 = all.find((e) => e.campaign_id === 'RC-2024-SECONDARY');
    expect(rc2023?.kind).toBe('candidate');
    expect(rc2024?.kind).toBe('candidate');
    // RC 不映射为 verified
    expect(rc2023?.status).not.toBe('verified');
    expect(rc2024?.status).not.toBe('verified');
  });
});

describe('5. 阶段映射：当年窗口内主要阶段（历史事实）+ 其余保留为 phaseAlso', () => {
  it('2019 智能驾驶/无人驾驶：窗口内主要阶段与 currentTimeLens 口径一致（主升）', () => {
    const result = themeRowsOf(previewTimelineSource(), SEPT);
    const row = result.rows.find((r) => r.themeKey === '智能驾驶/无人驾驶');
    expect(row).toBeDefined();
    const e2019 = row!.campaigns.find((e) => e.year === 2019)!;
    expect(e2019.phaseLabel).toBe('主升');
    expect(e2019.phaseAlso.length).toBeGreaterThan(0);
  });

  it('主题行 primaryPhase 与 phaseSummary 一致（代表阶段必来自组内命中的阶段标签）', () => {
    const result = themeRowsOf(previewTimelineSource(), SEPT);
    for (const row of result.rows) {
      if (row.primaryPhase === null) {
        expect(row.phaseSummary).toBe('阶段未标注');
      } else {
        expect(row.phaseSummary).toContain('个年份');
        expect(row.campaigns.map((e) => e.phaseLabel)).toContain(row.primaryPhase);
      }
    }
  });

});

describe('5b. F-MED-1 跨年 Campaign 年份语义（回归）', () => {
  /**
   * 缺陷（F-MED-1，已修复）：`themeRows.ts` 构造明细时曾用 `year: c.year`
   * —— 取的是 Campaign **起始年份**，而非明细**所属主题行年份**。
   * 后果：跨年 Campaign（C-2019-PHARMA-INNOV 2019-01-02 ~ 2022-10-31）在各年份行生成的
   * 4 条明细全部标 2019 → 行级阶段聚合用错 `samePeriodWindow(2019, 9)` → primaryPhase
   * 丢失（显示「阶段未标注」）。汽车各行 campaign_year == 展示年，故一直未暴露。
   * 正确语义：主题行明细属于**当前展示年份**（与 phaseLabel / phaseAlso 同一 win）。
   */
  it('跨年 Campaign 生成 2021 行明细时 year === 2021（而不是 2019）', () => {
    const result = themeRowsOf(previewTimelineSource(), SEPT);
    const row = result.rows.find((r) => r.themeKey === '创新药');
    expect(row).toBeDefined();
    // 2026-12-13：创新药行现含 3 个 Campaign（2017 / 2019–2022 / 2025–2026）
    expect(row!.campaigns.map((e) => e.year)).toEqual([2017, 2019, 2020, 2021, 2022, 2025, 2026]);

    const pharma = row!.campaigns.filter((e) => e.campaign_id === 'C-2019-PHARMA-INNOV');
    expect(pharma.map((e) => e.year)).toEqual([2019, 2020, 2021, 2022]);
    const e2021 = pharma.find((e) => e.year === 2021);
    expect(e2021).toBeDefined();
    // 2021 窗口（08-15 ~ 10-15）落在退潮段（2021-07-02 ~ 2022-10-31）
    expect(e2021!.phaseLabel).toBe('退潮');
  });

  it('明细 year 取展示年份，但底层 Campaign 数据不被改写', () => {
    const result = themeRowsOf(previewTimelineSource(), SEPT);
    const row = result.rows.find((r) => r.themeKey === '创新药')!;
    const pharma = row.campaigns.filter((e) => e.campaign_id === 'C-2019-PHARMA-INNOV');
    expect(pharma).toHaveLength(4);
    for (const e of pharma) {
      expect(e.campaign.campaign_id).toBe('C-2019-PHARMA-INNOV');
      expect(e.campaign.year).toBe(2019); // 历史事实不被改写
      expect(e.start).toBe('2019-01-02');
      expect(e.end).toBe('2022-10-31');
    }
  });

  it('行级 primaryPhase 不再因跨年取错窗口而丢失', () => {
    const result = themeRowsOf(previewTimelineSource(), SEPT);
    const row = result.rows.find((r) => r.themeKey === '创新药')!;
    // 对照：phaseLabel 本就按行年份计算，不受该缺陷影响
    expect(row.campaigns.map((e) => e.phaseLabel)).toEqual(
      ['主升', null, '主升', '退潮', '退潮', '退潮', '退潮'],
    );
    // 聚合：退潮 5 年 > 主升 2 年 → 退潮；行覆盖 7 个展示年份
    expect(row.primaryPhase).toBe('退潮');
    expect(row.phaseSummary).toBe('退潮 · 7 个年份');
    expect(row.years).toEqual([2017, 2019, 2020, 2021, 2022, 2025, 2026]);
  });

  it('汽车（单年度）各行零变化：years / primaryPhase 保持修复前取值', () => {
    const result = themeRowsOf(previewTimelineSource(), SEPT);
    const pin = (key: string, years: number[], primary: string | null) => {
      const row = result.rows.find((r) => r.themeKey === key);
      expect(row, key).toBeDefined();
      expect(row!.years).toEqual(years);
      expect(row!.primaryPhase).toBe(primary);
      // 单年度明细：展示年份恒等于 Campaign 自身年份（修复对汽车为恒等变换）
      for (const e of row!.campaigns) expect(e.year).toBe(e.campaign.year);
    };
    pin('智能驾驶/无人驾驶', [2019], '主升');
    pin('新能源汽车/电池', [2020, 2021], '退潮');
    pin('汽车消费/购置税刺激', [2022], '退潮');
    pin('华为汽车', [2023], '主升');
    pin('Robotaxi/无人驾驶/智能网约车', [2024, 2025], '主段结束');
  });
});

describe('6. 相关概念：组内其余主题名去重（不含主主题本身）', () => {
  it('新能源汽车/电池 行的相关概念包含「汽车」（related 主题）', () => {
    const result = themeRowsOf(previewTimelineSource(), SEPT);
    const row = result.rows.find((r) => r.themeKey === '新能源汽车/电池')!;
    expect(row.relatedConcepts).toContain('汽车');
    expect(row.relatedConcepts).not.toContain('新能源汽车/电池');
    // 去重
    expect(new Set(row.relatedConcepts).size).toBe(row.relatedConcepts.length);
  });
});

describe('7. 未标注主题：无 theme 信息时归入占位组（不编造主题名）', () => {
  it('verified fixture（无 themes）→ 单行 untitled，标题为「未标注主题」', () => {
    const result = themeRowsOf(verifiedTimelineSource(fixtureCampaigns), 7);
    const untitled = result.rows.filter((r) => r.untitled);
    expect(untitled.length).toBe(1);
    expect(untitled[0].themeKey).toBe(UNTITLED_THEME_KEY);
    expect(untitled[0].title).toBe(UNTITLED_THEME_TITLE);
    expect(untitled[0].relatedConcepts).toEqual([]);
  });
});

describe('8. 与 samePeriodCampaigns 完全同口径（不发明新日期逻辑）', () => {
  it('主题行内 campaign_id 集合 = samePeriodCampaigns 输出的并集', () => {
    const src = previewTimelineSource();
    const expected = new Set(
      samePeriodCampaigns(src, SEPT).flatMap((r) => r.campaigns.map((c) => c.campaign_id)),
    );
    const actual = new Set(
      themeRowsOf(src, SEPT).rows.flatMap((r) => r.campaigns.map((e) => e.campaign_id)),
    );
    expect(actual).toEqual(expected);
  });

  it('生产 verified 为空 → 无主题行，uncovered = true', () => {
    const result = themeRowsOf(verifiedTimelineSource(), SEPT);
    expect(result.rows).toEqual([]);
    expect(result.uncovered).toBe(true);
  });
});

/* ---------------- IA 9 / 产品 10–11 ---------------- */

describe('9. IA（2026-12-28 用户决定）：月份 × 主题甘特图 > 档案层 Timeline > Lifecycle > Structural Analogy', () => {
  it('App.tsx 顺序：MonthThemeGantt → Timeline（档案层）→ HistoricalSimilarPhase → CurrentTimeLens', () => {
    // 直接检验 App.tsx 源码顺序，避免依赖 jsdom 渲染
    const fs = require('node:fs') as typeof import('node:fs');
    const path = require('node:path') as typeof import('node:path');
    const appSrc = fs.readFileSync(
      path.resolve(__dirname, '../../../App.tsx'),
      'utf-8',
    );
    // ① 第一视觉 = 月份 × 主题历史分布甘特图（旧 SeasonalMap 已移除，不得并存）
    expect(indexOfFirst(appSrc, '<MonthThemeGantt')).toBeLessThan(indexOfFirst(appSrc, '<Timeline'));
    expect(appSrc).not.toContain('<SeasonalMap');
    // ② Calendar 的「本月同期」并入月图，不再由 App 渲染 SamePeriodView
    expect(appSrc).not.toContain('<SamePeriodView');
    // ③ 档案层 Timeline 在生命周期之前
    expect(indexOfFirst(appSrc, '<Timeline')).toBeLessThan(
      indexOfFirst(appSrc, '<HistoricalSimilarPhase'),
    );
    // ④ 生命周期（Lifecycle Lens）在结构类比（Structural Analogy）之前
    expect(indexOfFirst(appSrc, '<HistoricalSimilarPhase')).toBeLessThan(
      indexOfFirst(appSrc, '<CurrentTimeLens'),
    );
  });

  it('SamePeriodView 渲染主题行（一行 = 主题），且标题为「历史同周期主题」', () => {
    const html = renderToStaticMarkup(
      <SamePeriodView dataSource={previewTimelineSource()} today={TODAY} />,
    );
    expect(html).toContain('历史同周期主题');
    expect(html).toContain('sp-theme-row');
    // 不应再是每年一行的旧结构
    expect(html).toContain('sp-theme-title');
  });

  it('CurrentTimeLens 只保留「对象选择器 + SA 解释」（v0.90 收成一个当前候选面）', () => {
    const html = renderToStaticMarkup(
      <CurrentTimeLens
        dataSource={previewTimelineSource()}
        today={TODAY}
        selection={null}
        onSelect={() => {}}
      />,
    );
    expect(html).toContain('结构类比');
    expect(html).not.toContain('Current Time Lens');
    expect(html).toContain('当前研究对象');
    expect(html).toContain('Structural Analogy');
    // 旧的 A/B/C 研究导航与日历同期不再重复出现在结构类比视角
    expect(html).not.toContain('A · A股整体环境');
    expect(html).not.toContain('B · 当前 Theme / Theme Cycle');
    expect(html).not.toContain('C · Research Attention');
    expect(html).not.toContain('日历同期视角');
  });
});

describe('10. 产品：界面不含交易建议 / 预测措辞', () => {
  it('SamePeriodView + Lens 渲染文本不含买入 / 建议 / 会涨 等措辞', () => {
    const html =
      renderToStaticMarkup(<SamePeriodView dataSource={previewTimelineSource()} today={TODAY} />) +
      renderToStaticMarkup(
        <CurrentTimeLens
          dataSource={previewTimelineSource()}
          today={TODAY}
          selection={null}
          onSelect={() => {}}
        />,
      );
    for (const banned of ['买入', '卖出', '建议买', '会涨', '目标价', '止盈', '止损', '仓位']) {
      expect(html).not.toContain(banned);
    }
  });
});

describe('11. 产品：历史归因只在日历同期视图出现（结构类比视角不重复）', () => {
  it('结构类比视角不再渲染「可能相关因素」；Research 归因仍由数据层携带', () => {
    const src = previewTimelineSource();
    const row2025 = src.yearData(2025).campaigns.find((c) => c.campaign_id === 'C-2025-ROBOTAXI');
    expect(row2025?.drivers).toBeDefined(); // 导出携带研究层归因
    const html = renderToStaticMarkup(
      <CurrentTimeLens dataSource={src} today={TODAY} selection={null} onSelect={() => {}} />,
    );
    expect(html).not.toContain('可能相关因素');
    expect(html).not.toContain('可能驱动 / 相关因素');
  });
});
