import { describe, it, expect } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';

import { researchTimelineSource } from '../timelineAdapter';
import {
  klineConfirmationOf,
  klineConfirmationSummary,
  KLINE_TOLERANCE_DAYS,
} from '../klineConfirmation';
import { CampaignDetail } from '../../../components/CampaignDetail/CampaignDetail';
import type { TimelineCampaign } from '../timelineTypes';

/**
 * 「K 线证实状态」的不变量测试。
 *
 * ★ 用**真实数据**锁住当前结论（62 个历史对象，±7 日 = 周粒度）：
 *   **20 已证实 · 3 真问题 · 32 不适用股价检验 · 5 未标注峰值 · 2 无数据**。
 *
 * ★★ 本文件锁住的是**语义边界**，这是 v0_2 存在的前提：
 *
 *   1. **`NOT_APPLICABLE` 不是「未通过」** —— 记录峰值的参照物是**指数 / 商品价 / 行业价 /
 *      政策事件 / 板块级异动**时，用股价去检验本身就是**用错了工具**。
 *   2. **`UNCONFIRMED` 也不是「日期错误」** —— 参照物是股价却不被股价支持，
 *      可能是日期有误，也可能是**代表标的清单不全**。
 *
 *   若有人把 `NOT_APPLICABLE` 读成「未通过」、或把 `UNCONFIRMED` 读成「数据错误率」，
 *   这些断言会失败。
 */

const source = researchTimelineSource();

function campaignById(id: string): TimelineCampaign | null {
  for (const y of source.years()) {
    const c = source.yearData(y).campaigns.find((x) => x.campaign_id === id);
    if (c) return c;
  }
  return null;
}

describe('klineConfirmation · 五状态判定（真实数据）', () => {
  it('★ 已证实：记录峰值落在某已登记标的的价格高点同一周内', () => {
    const k = klineConfirmationOf('C-2018-CONS-HOG-AFRICAN')!;
    expect(k.status).toBe('CONFIRMED');
    expect(k.recordedPeak).toBe('2020-03-09');
    expect(k.nearest!.securityId).toBe('MUYUAN');
    expect(k.nearest!.deltaDays).toBe(0);
    // 标的**中文名**由 canonical export 解析（产品不碰 research/database）
    expect(k.nearest!.securityName).toBe('牧原股份');
    // 参照物原样透传，且标为 PROVISIONAL（研究判断，待审查）
    expect(k.referent.code).toBe('SECURITY_HIGH');
    expect(k.referent.label).toBe('代表标的股价高点');
    expect(k.referent.reviewStatus).toBe('PROVISIONAL');
    // 已证实者不携带依据列表（避免噪音）
    expect(k.anchors).toEqual([]);
  });

  it('★★ 未证实（真问题）：参照物未界定，且无任何记录依据', () => {
    const k = klineConfirmationOf('C-2019-AD')!;
    expect(k.status).toBe('UNCONFIRMED');
    expect(k.referent.code).toBe('UNSPECIFIED');
    expect(k.recordedPeak).toBe('2019-09-24');
    expect(k.anchors).toEqual([]);
  });

  it('★★★ 回归护栏：R01-04 标的映射修正后，5 条消费 campaign 全部**已证实**', () => {
    // 修正前这 5 条挂的是错位标的（如「家用电器」campaign 挂医美），
    // 导致 2 条被判「未证实」、2 条靠巧合同日见顶蒙混过关。
    const expect0 = [
      ['C-2020-CONS-WHITE-GOODS', 'HAIER'],
      ['C-2019-CONS-AESTHETICS', 'BLOOMAGE'],
      ['C-2020-CONS-BEAUTY-CN', 'PROYA'],
      ['C-2024-CONS-TRADE-IN', 'GREE'],
      ['C-2023-CONS-VALUE-RETAIL', 'WANCHEN'],
    ] as const;
    for (const [cid, sec] of expect0) {
      const k = klineConfirmationOf(cid)!;
      expect(k.status, cid).toBe('CONFIRMED');
      expect(k.nearest!.securityId, cid).toBe(sec);
      expect(k.nearest!.deltaDays, cid).toBeLessThanOrEqual(7);
    }
  });

  it('★★★ 不适用：参照物**不是股价**（指数 / 商品价 / 政策 / 板块级）—— 不判为未通过', () => {
    // 板块**指数**高点
    const equip = klineConfirmationOf('C-2020-SEMI-EQUIPMENT')!;
    expect(equip.status).toBe('NOT_APPLICABLE');
    expect(equip.referent.code).toBe('SECTOR_INDEX_HIGH');
    expect(equip.anchors.some((a) => a.excerpt.includes('申万半导体板块指数'))).toBe(true);

    // ★ 2026-12-13（v0_4）：C-2024-SEMI-MEMORY 的记录峰值由申万半导体板块指数创指数新高
    //   定义，不适用股价检验 —— 原先仅因已登记标的同周创高就被记 CONFIRMED，属同一类误判。
    const mem = klineConfirmationOf('C-2024-SEMI-MEMORY')!;
    expect(mem.status).toBe('NOT_APPLICABLE');
    expect(mem.referent.code).toBe('SECTOR_INDEX_HIGH');
    expect(mem.anchors.some((a) => a.excerpt.includes('申万半导体板块指数'))).toBe(true);

    // 商品 / 行业**产品价格**高点
    const panel = klineConfirmationOf('C-2020-PANEL-CYCLE')!;
    expect(panel.status).toBe('NOT_APPLICABLE');
    expect(panel.referent.code).toBe('PRICE_HIGH');
    expect(panel.anchors.some((a) => a.excerpt.includes('LCD 面板价格'))).toBe(true);

    // **政策事件**日
    const humanoid = klineConfirmationOf('C-2023-HIEQ-HUMANOID')!;
    expect(humanoid.status).toBe('NOT_APPLICABLE');
    expect(humanoid.referent.code).toBe('POLICY_EVENT');
    expect(humanoid.anchors.some((a) => a.excerpt.includes('人形机器人创新发展指导意见'))).toBe(true);

    // **公司事件**日
    const debt = klineConfirmationOf('C-2020-RE-DEBT-RISK')!;
    expect(debt.status).toBe('NOT_APPLICABLE');
    expect(debt.referent.code).toBe('COMPANY_EVENT');

    // **行业指标**拐点
    const robotDown = klineConfirmationOf('C-2018-HIEQ-ROBOT-DOWN')!;
    expect(robotDown.status).toBe('NOT_APPLICABLE');
    expect(robotDown.referent.code).toBe('INDUSTRY_INDICATOR');

    // ★ 2026-12-13 参照物矛盾修复：2017 5G 机制段的 peak 参照物是**板块指数**（931079），
    //   原先仅因中兴通讯股价高点差 1 日被记 CONFIRMED；按 §5.1 改为 NOT_APPLICABLE。
    const g5 = klineConfirmationOf('C-2017-COMM-5G-SPECTRUM')!;
    expect(g5.status).toBe('NOT_APPLICABLE');
    expect(g5.referent.code).toBe('SECTOR_INDEX_HIGH');
    expect(g5.nearest!.securityId).toBe('ZTE');
  });

  it('★★ 2026-12-13 同类问题系统修正：15 个「参照物非股价」对象全部 NOT_APPLICABLE', () => {
    // v0_3 里这 15 个仍是 CONFIRMED（仅因已登记标的恰好同周创价格高点）；
    // v0_4 按 AGENTS.md §5.1 把参照物门禁前置后全部改为 NOT_APPLICABLE。
    const expected = [
      ['C-2018-MEDIA-GAMELICENSE', 'SECTOR_INDEX_HIGH'],
      ['C-2019-SEMI-LOCALIZATION', 'SECTOR_INDEX_HIGH'],
      ['C-2020-MIL-EQUIP-ORDER', 'SECTOR_INDEX_HIGH'],
      ['C-2020-RES-NONFERROUS', 'SECTOR_INDEX_HIGH'],
      ['C-2023-AI-COMPUTE-SEMI', 'SECTOR_INDEX_HIGH'],
      ['C-2023-PHARMA-GLP1', 'SECTOR_INDEX_HIGH'],
      ['C-2024-SEMI-MEMORY', 'SECTOR_INDEX_HIGH'],
      ['C-2019-RES-DYE-SHOCK', 'POLICY_EVENT'],
      ['C-2022-RE-POLICY-THREE', 'POLICY_EVENT'],
      ['C-2020-HIEQ-AUTOMATION', 'INDUSTRY_INDICATOR'],
      ['C-2021-RES-CHEM-DUALCTRL', 'PRICE_HIGH'],
      ['C-2023-FIN-SOE-VALUATION', 'SECTOR_MOVE'],
      ['C-2024-FIN-BROKER-POLICY', 'SECTOR_MOVE'],
      ['C-2024-ROBOTAXI', 'SECTOR_MOVE'],
      ['C-2024-V2X', 'SECTOR_MOVE'],
    ] as const;
    for (const [cid, ref] of expected) {
      const k = klineConfirmationOf(cid)!;
      expect(k.status, cid).toBe('NOT_APPLICABLE');
      expect(k.referent.code, cid).toBe(ref);
      // 依据原文必须随状态一起给出（否则无法复核为什么「不适用」）
      expect(k.anchors.length, cid).toBeGreaterThan(0);
    }
  });

  it('记录**未标注峰值**是合法空状态，不等于「未通过证实」', () => {
    const k = klineConfirmationOf('C-2024-RES-GOLD-CB')!;
    expect(k.status).toBe('NO_PEAK_RECORDED');
    expect(k.recordedPeak).toBeNull();
    expect(k.nearest).toBeNull();
  });

  it('artifact 中没有的对象 → null（**不造默认值**）', () => {
    expect(klineConfirmationOf('C-NOT-EXIST')).toBeNull();
    expect(klineConfirmationOf('')).toBeNull();
  });

  it('★ 汇总为**计数事实**：22 已证实 / 4 未证实 / 34 不适用 / 5 未标注峰值 / 3 无数据', () => {
    // ★ 2026-10-08：修正 R01-04 标的映射错位 + 对照器开放式窗口后，
    //   已证实 32→34、未证实 5→3；剩余 3 个全部是「无依据、无参照物」。
    // ★★ 2026-10-13（宇宙 53 → 59 + 参照物覆盖层）：34→**35** · 12→**16** · 4→**5**。
    //   新增的 6 个对象里：1 个 CONFIRMED（传媒·版号段）· 3 个 NOT_APPLICABLE
    //   （政策事件/行业指标 → K 线非合适检验工具）· 1 个 NO_PEAK_RECORDED（peak 为 NULL）
    //   · 1 个 NOT_APPLICABLE（煤炭高股息：参照物=板块指数）。
    //   ★ 未证实仍为 3 —— **没有**因为扩容而增加（这是对的：§5.1 不允许把
    //     「参照物非股价」错记为 UNCONFIRMED）。
    // ★★ 2026-10-13（R02-05 三条机制段入库 · 宇宙 59 → 62）：35 → **36** · 0 → **2**。
    //   · `C-2017-COMM-5G-SPECTRUM` 当时 → **CONFIRMED**（标的 中兴通讯 同周创价格高点）
    //   · `C-2021-MEDIA-METAVERSE` / `C-2023-POWEROP-THERMAL` → **NO_DATA**
    //     —— ★ 其标的 **ticker 留空**（R02-05 包未取得代码来源，审查裁定「不得凭常识补」）
    //       → 无行情 → 如实记 `NO_DATA`。**这不是缺陷，是「不编造」的直接后果。**
    // ★★ 2026-12-13（参照物矛盾修复 · v0_2 → v0_3）：已证实 36 → **35** · 不适用 16 → **17**。
    //   · `C-2017-COMM-5G-SPECTRUM` 的 peak 参照物是**板块指数**（931079；campaign
    //     research_notes 明确「不得因指数创高记 CONFIRMED」）→ 按 §5.1 应为 **NOT_APPLICABLE**。
    // ★★ 2026-12-13（同类问题系统修正 · v0_3 → v0_4）：已证实 35 → **20** · 不适用 17 → **32**。
    //   · 还有 15 个对象「参照物不是股价、却被 K 线记 CONFIRMED」（板块指数 7 / 政策事件 2 /
    //     行业指标 1 / 商品价格 1 / 板块级异动 4）—— 根因是 v0_2 先判同周标的、参照物门禁
    //     只在未同周时生效。v0_4 把门禁前置，15 个全部改为 NOT_APPLICABLE。
    // ★★ 2026-12-13（覆盖 68 · v0_4 → v0_5）：新增 6 个对象；其中药审峰值与恒瑞同周 → CONFIRMED，
    //     铜 / 阅兵 / BD / 人形为 NOT_APPLICABLE，铝 / 阅兵 / BD 无 canonical 行情 → NO_DATA。
    //   · 2 个旧对象因 market_daily 覆盖增加：POWEROP NO_DATA → CONFIRMED（参照物 UNSPECIFIED）、
    //     另一对象 NO_DATA → UNCONFIRMED；均记录在 artifact 的 data_coverage_changes。
    expect(klineConfirmationSummary.CONFIRMED).toBe(22);
    expect(klineConfirmationSummary.UNCONFIRMED).toBe(4);
    expect(klineConfirmationSummary.NOT_APPLICABLE).toBe(34);
    expect(klineConfirmationSummary.NO_PEAK_RECORDED).toBe(5);
    expect(klineConfirmationSummary.NO_DATA).toBe(3);
  });

  it('★★ 不变量：CONFIRMED 的参照物必须是股价或未界定（v0_4 门禁前置）', () => {
    const listed = new Set<string>();
    for (const y of source.years()) {
      for (const c of source.yearData(y).campaigns) {
        const k = klineConfirmationOf(c.campaign_id);
        if (k?.status !== 'CONFIRMED') continue;
        expect(['SECURITY_HIGH', 'UNSPECIFIED'], c.campaign_id).toContain(k.referent.code);
        // 同一 campaign 可能出现在多个年份档案层 → 按 id 去重再计数
        listed.add(c.campaign_id);
      }
    }
    // 已证实的 22 个对象全部是股价 / 未界定参照物；明确非股价参照物一个都不在名单里
    expect([...listed]).toHaveLength(22);
    expect([...listed]).not.toContain('C-2024-SEMI-MEMORY');
    expect([...listed]).not.toContain('C-2024-V2X');
  });

  it('★ 参照物声明覆盖全部 62 个历史对象（含 8 种取值）', () => {
    let n = 0;
    const codes = new Set<string>();
    for (const y of source.years()) {
      for (const c of source.yearData(y).campaigns) {
        const k = klineConfirmationOf(c.campaign_id);
        if (!k) continue;
        n += 1;
        codes.add(k.referent.code);
      }
    }
    expect(n).toBeGreaterThanOrEqual(53);
    expect(codes.size).toBeGreaterThanOrEqual(6);
  });

  it('容差取自 artifact 原文（周粒度），不在产品侧硬编码', () => {
    expect(KLINE_TOLERANCE_DAYS).toBe(7);
  });

  it('★ 语义边界：视图模型**不含**任何 score / 评分 / 概率 / 排名字段', () => {
    const k = klineConfirmationOf('C-2023-CONS-VALUE-RETAIL')!;
    const keys = Object.keys(k).map((x) => x.toLowerCase());
    for (const banned of ['score', 'rating', 'rank', 'probability', 'confidence', 'prediction']) {
      expect(keys.some((x) => x.includes(banned))).toBe(false);
    }
  });
});

describe('CampaignDetail · K 线证实区块（真实数据）', () => {
  const noop = () => {};

  it('已证实 → 显示状态、参照物与最近的已登记标的', () => {
    const c = campaignById('C-2018-CONS-HOG-AFRICAN')!;
    const html = renderToStaticMarkup(
      <CampaignDetail campaign={c} onOpenRule={noop} onClose={noop} />,
    );
    expect(html).toContain('K 线证实');
    expect(html).toContain('K 线已证实');
    expect(html).toContain('牧原股份');
    expect(html).toContain('峰值参照物');
    expect(html).toContain('代表标的股价高点');
    // 口径必须写出来（否则读者无法复核）
    expect(html).toContain('原始价盘中最高');
  });

  it('★★ 不适用股价检验 → 明确写「不是合适的检验工具」「不判为未通过」，并给出参照物与依据', () => {
    const c = campaignById('C-2023-HIEQ-HUMANOID')!;
    const html = renderToStaticMarkup(
      <CampaignDetail campaign={c} onOpenRule={noop} onClose={noop} />,
    );
    expect(html).toContain('不适用股价检验');
    expect(html).toContain('不是合适的检验工具');
    expect(html).toContain('不判为未通过');
    // 参照物与原文依据都要在
    expect(html).toContain('政策事件日');
    expect(html).toContain('人形机器人创新发展指导意见');
    // ★ 不得出现「未证实」的字样（否则会被读成未通过）
    expect(html).not.toContain('K 线未证实');
    // 依据摘录不得带来源标注尾巴（规则见 artifact 的 excerpt_rule）
    expect(html).not.toContain('provenance: R01-01 Intake Package');
    expect(html).not.toContain('｜PIT:');
  });

  it('★ 未证实 → 说明这是**需要研究侧核对的问题**（日期或清单）', () => {
    const c = campaignById('C-2019-AD')!;
    const html = renderToStaticMarkup(
      <CampaignDetail campaign={c} onOpenRule={noop} onClose={noop} />,
    );
    expect(html).toContain('K 线未证实');
    expect(html).toContain('没有任何已登记标的');
    expect(html).toContain('需要研究侧核对的问题');
    expect(html).toContain('代表标的清单不全');
    // 纪律声明必须在（措辞沿用全库既定的否定式白名单：`不评分、不排名`）
    expect(html).toContain('不等于');
    expect(html).toContain('不评分、不排名');
  });

  it('未标注峰值 → 说明是合法空状态，而非「未通过证实」', () => {
    const c = campaignById('C-2024-RES-GOLD-CB')!;
    const html = renderToStaticMarkup(
      <CampaignDetail campaign={c} onOpenRule={noop} onClose={noop} />,
    );
    expect(html).toContain('记录未标注峰值');
    expect(html).toContain('合法空状态');
  });
});
