import { describe, it, expect } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';

import { researchTimelineSource } from '../timelineAdapter';
import { themeAnnualRowsOf, seasonalMapRows, type ThemeAnnualRow } from '../themeAnnualWindow';
import {
  seasonalityOf,
  seasonalityByTheme,
  SEASONALITY_NOTE,
  MIN_WINDOWS_FOR_CONCENTRATION,
  isTodayInConcentrationWindow,
} from '../themeSeasonality';
import { SeasonalMap } from '../../../components/SeasonalMap/SeasonalMap';

/**
 * 「年内时间集中度」的不变量测试。
 *
 * ## ★★ 它锁住的是「**只报计数**」
 *
 * 用户问「哪些主题受时间因素影响最显著，可以加个特别标注？」—— 数据支持，且**地图原本已有
 * 「集中 X–Y」（共识窗口中位数）**，但**没说有多少个窗口真的落在那里**：资源（3/4）与汽车（6/6）
 * 看起来一样。本层补的就是这个计数。
 *
 * ★ 红线：只输出**计数**，不给强度 / 评分 / 等级，也不声称「明年也会」。
 */

const rows = seasonalMapRows(themeAnnualRowsOf(researchTimelineSource()));
const byLabel = new Map<string, ThemeAnnualRow>(rows.map((r) => [r.label, r]));

describe('themeSeasonality · 年内集中度（真实数据）', () => {
  it('★★ 汽车：7 个年内窗口中 6 个落在约两个月内（样本 7 年）', () => {
    const s = seasonalityOf(byLabel.get('汽车')!);
    // ★ 2026-10-11（Contract v1.1）：`C-2019-AD` 归位到「汽车」→ 窗口 6 → **7**，带内仍 6。
    expect(s.windowCount).toBe(7);
    expect(s.inBand).toBe(6);
    expect(s.concentrated).toBe(true);
    expect(s.band!.from).toBe('05-23');
    expect(s.band!.to).toBe('07-23');
    expect(s.statement).toBe('年内窗口 7 个 · 其中 6 个落在 05-23 ~ 07-23');
  });

  it('★ 金融：4/3 达到判据；资源（2026-12-13 后 4/2）· 电子 / 消费（分散）**不**标注', () => {
    // ★★ 2026-10-11（R02-03 入库后）：`资源` 由 3/4 → 5/3 ——
    //     新增的 `C-2021-RES-COAL` 窗口（2021-08~10）落在原集中带（03-02~05-02）**之外**，
    //     3/5 = 0.6 < 2/3 → **不再达标**。这正是「新增对象会改变集中度」的正常后果，
    //     不是缺陷：集中度是**计数的确定性派生**，样本变了结论就该变。
    // ★★ 2026-12-13：铜 2024-03 段并入 2025-06 新结构 → `资源` 变为 **4/2**（0.5 < 2/3），仍不达标。
    const zy = seasonalityOf(byLabel.get('资源')!);
    expect(zy.windowCount).toBe(4);
    expect(zy.inBand).toBe(2);
    expect(zy.concentrated).toBe(false);
    expect(zy.statement).toBeNull();
    expect(seasonalityOf(byLabel.get('金融')!).concentrated).toBe(true);
    // 分散的：电子 2/6、消费 2/4 → 不标注，且 statement 为 null（不编造）
    const el = seasonalityOf(byLabel.get('电子')!);
    expect(el.windowCount).toBe(6);
    expect(el.inBand).toBe(2);
    expect(el.concentrated).toBe(false);
    expect(el.statement).toBeNull();
    expect(seasonalityOf(byLabel.get('消费')!).concentrated).toBe(false);
  });

  it('★ 样本不足（窗口 < 3）不标注 —— 不靠小样本下结论', () => {
    const gj = seasonalityOf(byLabel.get('国防军工')!);
    expect(gj.windowCount).toBe(2);
    expect(gj.inBand).toBe(2); // 2/2 看起来「全中」，但样本太小
    expect(gj.concentrated).toBe(false);
    expect(gj.statement).toBeNull();
    expect(MIN_WINDOWS_FOR_CONCENTRATION).toBe(3);
  });

  it('无常规窗口 → 不编造区间', () => {
    const s = seasonalityOf(byLabel.get('电力设备')!);
    expect(s.windowCount).toBe(0);
    expect(s.band).toBeNull();
    expect(s.statement).toBeNull();
  });

  it('★ 输出只有**计数**，不含任何强度 / 评分 / 概率字段', () => {
    const s = seasonalityOf(byLabel.get('汽车')!);
    const keys = Object.keys(s).map((x) => x.toLowerCase());
    for (const banned of ['score', 'strength', 'rating', 'rank', 'probability', 'level', 'grade']) {
      expect(keys.some((x) => x.includes(banned))).toBe(false);
    }
  });

  it('★★ 语义边界：必须写明「是历史计数、不是概率、不代表明年」', () => {
    expect(SEASONALITY_NOTE).toContain('历史计数事实');
    expect(SEASONALITY_NOTE).toContain('不是概率');
    expect(SEASONALITY_NOTE).toContain('明年');
    // ★ 既有护栏禁止地图 HTML 出现这些词 —— 措辞必须绕开，**不放宽护栏**
    for (const bad of ['胜率', '推荐分', '预测', '**']) {
      expect(SEASONALITY_NOTE).not.toContain(bad);
    }
  });

  it('★★★ 「画的带」与「说的计数」**同源**（bandFrac 必须对应 band）', () => {
    const car = seasonalityOf(byLabel.get('汽车')!);
    expect(car.bandFrac).not.toBeNull();
    // 05-23 是一年第 143 天（非闰年）；61 天带宽
    const doy = (mmdd: string) => {
      const [m, d] = mmdd.split('-').map(Number);
      const days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
      let n = d;
      for (let i = 0; i < m - 1; i += 1) n += days[i];
      return n;
    };
    expect(car.bandFrac!.startFrac).toBeCloseTo(doy(car.band!.from) / 365, 4);
    expect(car.bandFrac!.endFrac).toBeCloseTo((doy(car.band!.from) + 61) / 365, 4);
  });

  it('批量计算覆盖全部上地图主题', () => {
    const map = seasonalityByTheme(rows);
    expect(map.size).toBe(rows.length);
    expect(map.get('汽车')!.concentrated).toBe(true);
  });
});

describe('SeasonalMap · 集中度标注渲染', () => {
  const html = renderToStaticMarkup(
    <SeasonalMap rows={rows} today="2026-10-08" openTheme={null} onOpenTheme={() => {}} />,
  );

  it('★ 行内标注带**计数**（M/N），不只是区间', () => {
    // 2026-12-12：行内文字压缩为「集中 MM-DD–MM-DD（M/N）」，计数语义不变。
    expect(html).toContain('集中 05-23–07-23');
    expect(html).toContain('（6/7）');
  });

  it('★ 达到判据的主题有标记；未达到的没有', () => {
    // 标记是 span.sm-seasonal-flag。★ 2026-10-11（R02-03 入库后）由 3 → **2**：
    // `资源` 因新增煤炭窗口（2021-08~10）落在集中带外而不再达标（3/5 < 2/3）。
    // 达标者 = 汽车（6/6）· 金融（4/3）。
    // ★★ 2026-10-13（R02-05 入库后）2 → **3**：新增 **信息通信**
    //   （T1 补入 C-2017-COMM-5G-SPECTRUM → 对象数 2 → 3，跨过样本门槛）。
    // ★★ 2026-12-13：3 → **4**，新增 **高端装备**（人形机器人量产段升级后跨过门槛）。
    const flags = (html.match(/sm-seasonal-flag/g) ?? []).length;
    expect(flags).toBe(4);
  });

  it('★★ 集中区间在地图上**画出来**，且与行内计数一致', () => {
    // 达到判据者：带上有 concentrated 类；未达到者也画（覆盖最多窗口的区间）
    expect(html).toContain('sm-band');
    expect(html).toContain('sm-band concentrated');
    expect(html).toContain('年内集中区间'); // 图例
    // 汽车那一行的 title 必须与行内文字说同一件事
    expect(html).toContain('年内窗口 7 个，其中 6 个落在 05-23 ~ 07-23');
  });

  it('★★ 语义边界说明必须与标注同显', () => {
    expect(html).toContain('历史计数事实');
    expect(html).toContain('不代表该主题');
  });
});

/* ================================================================
 * ★★ 「今天是否落在集中窗口内」—— 项目落脚点在**时间**，这是最直接的兑现
 *
 * ★ 判据是**纯日期比较**；本组测试同时钉死两条**不得越过**的边界：
 *   ① 未达集中判据的主题，**不得**声称「今天在窗口内」
 *      （未达判据时 band 只是「覆盖最多的两个月」）
 *   ② 跨年窗口必须正确处理（如 12-15 ~ 02-14）
 * ================================================================ */
describe('★★ 今天是否落在集中窗口内（纯日期比较）', () => {
  const rows = seasonalMapRows(themeAnnualRowsOf(researchTimelineSource(), 'macro'));
  const byLabel = new Map(rows.map((r) => [r.label, r]));
  const seaOf = (label: string) => seasonalityOf(byLabel.get(label)!);

  it('窗口内的日期 → true；窗口外的日期 → false（汽车：集中带内的日子才算）', () => {
    const sea = seaOf('汽车');
    expect(sea.concentrated).toBe(true);
    expect(sea.band).not.toBeNull();
    const from = sea.band!.from;
    const to = sea.band!.to;
    // 带内取一天（起点当日）
    expect(isTodayInConcentrationWindow(sea, `2026-${from}`)).toBe(true);
    // 带外取一天：带起点前 60 天（非闰年参考下一定在带外）
    const outside = new Date(Date.UTC(2026, Number(from.slice(0, 2)) - 1, Number(from.slice(3, 5))));
    outside.setUTCDate(outside.getUTCDate() - 60);
    const md = `${String(outside.getUTCMonth() + 1).padStart(2, '0')}-${String(outside.getUTCDate()).padStart(2, '0')}`;
    expect(isTodayInConcentrationWindow(sea, `2026-${md}`)).toBe(false);
    // 带上界当日也算「在窗口内」（闭区间）
    expect(isTodayInConcentrationWindow(sea, `2026-${to}`)).toBe(true);
  });

  it('★ 未达集中判据的主题 —— **一律不得**声称「今天在窗口内」', () => {
    // 资源在 R02-03 之后为 5/3（不达标），它仍有 band，但**不得**标「今天在窗口内」
    const zy = seaOf('资源');
    expect(zy.concentrated).toBe(false);
    expect(zy.band).not.toBeNull();          // band 仍存在（覆盖最多的两个月）
    // ★ 即使今天正好落在那个 band 里，也必须返回 false —— 不得过度声称
    expect(isTodayInConcentrationWindow(zy, `2026-${zy.band!.from}`)).toBe(false);
  });

  it('★ 跨年窗口正确处理（12-15 ~ 02-14 这类）', () => {
    const wrap = {
      label: 'x', windowCount: 3, inBand: 3,
      band: { from: '12-15', to: '02-14' }, bandFrac: null,
      concentrated: true, statement: null,
    };
    expect(isTodayInConcentrationWindow(wrap, '2026-12-20')).toBe(true);   // 年末
    expect(isTodayInConcentrationWindow(wrap, '2026-01-10')).toBe(true);   // 年初
    expect(isTodayInConcentrationWindow(wrap, '2026-02-14')).toBe(true);   // 上界闭
    expect(isTodayInConcentrationWindow(wrap, '2026-12-15')).toBe(true);   // 下界闭
    expect(isTodayInConcentrationWindow(wrap, '2026-06-01')).toBe(false);  // 年中
  });

  it('无 band / undefined 时安全返回 false', () => {
    expect(isTodayInConcentrationWindow(undefined, '2026-06-01')).toBe(false);
    const noBand = { label: 'y', windowCount: 0, inBand: 0, band: null, bandFrac: null, concentrated: false, statement: null };
    expect(isTodayInConcentrationWindow(noBand, '2026-06-01')).toBe(false);
  });
});
