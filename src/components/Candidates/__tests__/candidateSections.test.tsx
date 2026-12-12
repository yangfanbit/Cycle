/**
 * ★★ v0.90 回归：当前候选面（`candidate_digest_v0_20`）。
 *
 * 真实使用问题（不是文案偏好）：
 * ① 旧产物 `v0_13`（11-05、6 个对象）已过期 → 必须切到 `v0_20`（12-03、7 个对象）。
 * ② 7 个对象混在一个列表里，看不出「谁还在跟踪、谁已退出」→ 按 Research 侧
 *    `tracking_tier` 分桶 CORE / OBSERVE / ARCHIVE（只改展示，不改 `tracking_state`；
 *    RETIRED 归入 ARCHIVE，不计入跟踪计数；每行给出五条升档判据的实际结果）。
 * ③ 旧的全局 `as_of` 被当成每个对象的日期 → 每行必须给出对象级三日期
 *    （证据截至 / 阶段复审 / 行情跟踪；无映射显示「无行情映射」）。
 * ④ 证据只有 claim、没有可点来源 → 渲染 `source_title` + `source_url`；
 *    URL 为空的历史证据只显示标题，不生成死链。
 *
 * ★ 使用 SSR（node 环境）而不是 jsdom：本仓库的 jsdom 依赖链在当前 Node 下
 *   无法启动（`html-encoding-sniffer` / `@exodus/bytes` 的 ESM 兼容问题）。
 *   本文件只断言渲染结果，不依赖浏览器交互，因此 SSR 足够。
 */
import { describe, it, expect } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';

import { CurrentCandidatesSection, CurrentObjectRow, Detail, type Card } from '../CurrentCandidatesSection';
import raw from '@current/candidate_digest_v0_20.json';

interface Ev {
  evidence_id?: string; source_title?: string | null; source_url?: string | null;
  source_date?: string | null; event_date?: string | null; evidence_strength?: string | null;
}
interface D {
  as_of: string;
  cards: (Card & { evidence?: Ev[] | null })[];
  sections?: { current_objects?: { ids: string[] }; seasonal_preview?: { ids: string[] };
    special_hypotheses?: { ids: string[] } };
  seasonal_scale?: { patterns_total: number; patterns_strict: number;
    patterns_exploratory: number; current_windows: number;
    oos_reportable: number; pit_only: number };
}
const doc = raw as unknown as D;
const cardById = (id: string) => doc.cards.find((c) => c.id === id)!;

const html = renderToStaticMarkup(<CurrentCandidatesSection />);
const countOf = (s: string) => (html.match(new RegExp(s, 'g')) ?? []).length;
/** 取某一行（`li[data-candidate]`）的 HTML 片段 */
function rowHtml(id: string): string {
  const i = html.indexOf(`data-candidate="${id}"`);
  expect(i, `${id} 必须渲染`).toBeGreaterThan(-1);
  return html.slice(i, html.indexOf('</li>', i));
}

describe('v0.90 当前候选面：v0_20 + 7 个对象', () => {
  it('★★ 使用 v0_20：7 个当前对象全部出现（不再只有 6 个）', () => {
    const want = doc.sections?.current_objects?.ids ?? [];
    expect(want.length, '当前研究主题应有 7 个').toBe(7);
    expect(doc.cards.filter((c) => c.kind === 'CURRENT_OBJECT')).toHaveLength(7);

    // 7 行当前对象（季节窗口 / 专项假设的 li 带 data-kind，另算）
    for (const id of want) expect(html).toContain(`data-candidate="${id}"`);
    expect(countOf('data-object-dates="1"')).toBe(7);

    expect(html).toContain('data-cand-section="current_objects"');
    expect(html).toContain('data-cand-section="seasonal_preview"');
    expect(html).toContain('data-cand-section="special_hypotheses"');
  });

  it('★★ 4 / 2 / 1 分桶：读 Research 的 tracking_tier，ARCHIVE 不计入跟踪计数', () => {
    expect(html).toContain('data-bucket="CORE" data-bucket-count="4"');
    expect(html).toContain('data-bucket="OBSERVE" data-bucket-count="2"');
    expect(html).toContain('data-bucket="ARCHIVE" data-bucket-count="1"');

    const core = [
      'CC-2026-BCI-MEDTECH',
      'CC-2026-COMPUTE-POWER',
      'CC-2026-EMBODIED-AI',
      'CC-2026-AUTO-SMARTDRIVE',
    ];
    for (const id of core) expect(rowHtml(id), id).toContain('data-bucket="CORE"');
    for (const id of ['CC-2026-OFFSHORE-WIND', 'CC-2026-CONSUMER-INFRA']) {
      expect(rowHtml(id), id).toContain('data-bucket="OBSERVE"');
    }
    expect(rowHtml('CC-2026-OPTICAL-LINK')).toContain('data-bucket="ARCHIVE"');
    expect(rowHtml('CC-2026-OPTICAL-LINK')).toContain('已退出跟踪');

    const count = html.slice(html.indexOf('data-tracking-count'), html.indexOf('</p>', html.indexOf('data-tracking-count')));
    expect(count).toContain('跟踪中 <strong>6</strong>');
    expect(count).toContain('CORE 4');
    expect(count).toContain('OBSERVE 2');
    expect(count).toContain('已归档 <strong>1</strong>');
    expect(count).toContain('不计入跟踪');
  });

  it('★★ 每行都有分桶理由（五条升档判据的实际结果，不用阶段名代替）', () => {
    expect(countOf('data-bucket-why="1"')).toBe(7);
    for (const card of doc.cards.filter((c) => c.kind === 'CURRENT_OBJECT')) {
      const row = rowHtml(card.id);
      const why = row.slice(row.indexOf('data-bucket-why'), row.indexOf('</span>', row.indexOf('data-bucket-why')));
      expect(why, `${card.id} 必须有分桶理由`).toContain('五条升档判据');
      for (const token of ['强证据', '行情映射', 'SA', '阶段复审', '核心 UNKNOWN']) {
        expect(why, `${card.id} 理由缺少 ${token}`).toContain(token);
      }
    }
    expect(rowHtml('CC-2026-OPTICAL-LINK')).toContain('RETIRED');
  });
});

describe('v0.90 当前候选面：对象级日期（不被全局 as_of 覆盖）', () => {
  it('★★ 每行三个日期：证据截至 / 阶段复审 / 行情跟踪', () => {
    for (const card of doc.cards.filter((c) => c.kind === 'CURRENT_OBJECT')) {
      const row = rowHtml(card.id);
      expect(row, `${card.id} 缺少对象级日期`).toContain('证据截至');
      expect(row).toContain('阶段复审');
      expect(row).toContain('行情跟踪');
    }
  });

  it('★★ 无行情映射显示「无行情映射」，不是空白或 0', () => {
    expect((doc.cards.find((c) => c.id === 'CC-2026-CONSUMER-INFRA')!.dates as { tracking_as_of?: string | null }).tracking_as_of).toBeNull();
    const row = rowHtml('CC-2026-CONSUMER-INFRA');
    expect(row).toContain('无行情映射');
    expect(row).not.toMatch(/行情跟踪\s*0/);
  });

  it('★★ 对象级日期与产物逐行一致（不使用数据集 as_of 覆盖）', () => {
    for (const card of doc.cards.filter((c) => c.kind === 'CURRENT_OBJECT')) {
      const row = rowHtml(card.id);
      const d = card.dates as {
        evidence_as_of?: string | null; stage_reviewed_at?: string | null; tracking_as_of?: string | null;
      };
      expect(row).toContain(d.evidence_as_of ?? '—');
      expect(row).toContain(d.stage_reviewed_at ?? '—');
      if (d.tracking_as_of) expect(row).toContain(d.tracking_as_of);
    }
  });

  it('★★ 对象级 research_stale 为 true 时显示「研究记录较旧（早 N 天）」', () => {
    const base = cardById('CC-2026-CONSUMER-INFRA');
    const stale: Card = {
      ...base,
      dates: { ...base.dates, research_stale: true, research_days_old: 12 },
    };
    const row = renderToStaticMarkup(
      <ol><CurrentObjectRow c={stale} index={1} onPick={() => {}} /></ol>,
    );
    expect(row).toContain('研究记录较旧');
    expect(row).toContain('比行情基准早 12 天');
    // 同时保留「无行情映射」的显式表述
    expect(row).toContain('无行情映射');
  });
});

describe('v0.90 当前候选面：证据可点 / 空 URL 不成死链', () => {
  it('★★ 详情证据台账：source_title 可点，URL 为空只显示标题', () => {
    const card = cardById('CC-2026-COMPUTE-POWER');
    const ev = card.evidence ?? [];
    const linked = ev.filter((e) => (e.source_url ?? '').length > 0);
    const noUrl = ev.filter((e) => (e.source_url ?? '').length === 0);
    expect(linked.length).toBeGreaterThan(0);
    expect(noUrl.length).toBeGreaterThan(0);

    const detail = renderToStaticMarkup(<Detail c={card} onClose={() => {}} />);
    expect(detail).toContain('data-evidence-ledger="1"');

    const links = [...detail.matchAll(/<a[^>]*data-evidence-link="1"[^>]*>[^<]*<\/a>/g)].map((m) => m[0]);
    expect(links).toHaveLength(linked.length);
    for (const a of links) {
      const href = /href="([^"]+)"/.exec(a)?.[1] ?? '';
      expect(href).toMatch(/^https?:\/\//);
      const text = a.replace(/<[^>]+>/g, '');
      expect(text.length).toBeGreaterThan(0);
    }

    // 无 URL：不生成 <a>，只显示标题 + 「无公开链接」
    const noUrlBlocks = [...detail.matchAll(/data-evidence-no-url="1"[\s\S]*?<\/li>/g)];
    expect(noUrlBlocks).toHaveLength(noUrl.length);
    for (const b of noUrlBlocks) {
      expect(b[0]).not.toContain('<a ');
      expect(b[0]).toContain('无公开链接');
    }

    // 18 条无 URL 的历史证据在数据里真实存在（本页口径：只显示标题）
    const totalNoUrl = doc.cards
      .filter((c) => c.kind === 'CURRENT_OBJECT')
      .flatMap((c) => c.evidence ?? [])
      .filter((e) => (e.source_url ?? '').length === 0);
    expect(totalNoUrl).toHaveLength(18);
  });

  it('★★ 行内可见证据条数与可点链接数', () => {
    const card = cardById('CC-2026-COMPUTE-POWER');
    const ev = card.evidence ?? [];
    const linked = ev.filter((e) => (e.source_url ?? '').length > 0).length;
    const row = rowHtml('CC-2026-COMPUTE-POWER');
    expect(row).toContain(`证据 ${ev.length} 条`);
    expect(row).toContain(`有链接 ${linked}`);
    expect(row).toContain(`仅标题 ${ev.length - linked}`);
  });
});

describe('v0.65 发现链路：三段入口保持', () => {
  it('★★ 季节窗口只作预览，并就地给出全量规模', () => {
    const previewIds = doc.sections?.seasonal_preview?.ids ?? [];
    for (const id of previewIds) expect(html).toContain(`data-candidate="${id}"`);

    const note = html.slice(
      html.indexOf('data-cand-section="seasonal_preview"'),
      html.indexOf('data-cand-section="special_hypotheses"'),
    );
    expect(note).toContain('预览');
    expect(note).toContain('不等于');

    const scale = html.slice(html.indexOf('data-seasonal-scale'), html.indexOf('</p>', html.indexOf('data-seasonal-scale')));
    const s = doc.seasonal_scale!;
    for (const n of [s.patterns_total, s.patterns_strict, s.patterns_exploratory,
      s.current_windows, s.oos_reportable, s.pit_only]) {
      expect(scale, `规模说明必须含产物数字 ${n}`).toContain(String(n));
    }
    expect(scale).toContain('四个数互不替代');
  });

  it('★★ 专项假设段明确标注「人工预设、不是通用挖掘器」', () => {
    const section = html.slice(html.indexOf('data-cand-section="special_hypotheses"'));
    expect(section).toContain('人工预设');
    expect(section).toContain('不是通用主题挖掘器');
    expect(section).toContain('不得混算');
  });
});

describe('v0.65 发现链路：缺股原因三分 + 当前相关标的', () => {
  it('★★ 行业板块窗口：说明「没有历史成分数据」，不是笼统「没有成分」', () => {
    const row = doc.cards.find((c) => c.stock_gap_reason === 'NO_HISTORICAL_CONSTITUENTS');
    expect(row, '产物中应存在「行业板块无历史成分」的窗口').toBeTruthy();
    const detail = renderToStaticMarkup(<Detail c={row!} onClose={() => {}} />);
    expect(detail).toContain('data-stock-gap="NO_HISTORICAL_CONSTITUENTS"');
    expect(detail).toContain('没有已接入的历史成分数据');
  });

  it('★★ 当前主题已有可核验映射：显示「当前相关标的」+ 代码 + 原文出处，不叫历史代表股', () => {
    const detail = renderToStaticMarkup(<Detail c={cardById('CC-2026-OPTICAL-LINK')} onClose={() => {}} />);
    const i = detail.indexOf('data-related-securities="MAPPED"');
    expect(i).toBeGreaterThan(-1);
    const sec = detail.slice(i, detail.indexOf('</section>', i));
    expect(sec).toContain('当前相关标的');
    expect(sec).toContain('300502');            // 新易盛
    expect(sec).toContain('300308');            // 中际旭创
    expect(sec).toContain('原文：');            // 附出处片段
    expect(sec).toContain('置信');
    expect(sec).toContain('PROVISIONAL');
    expect(sec).toContain('不是');
    expect(sec).toContain('历史代表股');
  });

  it('★★ 新补映射逐条带 evidence_id/原文/置信分级，且不出现推荐式措辞', () => {
    const detail = renderToStaticMarkup(<Detail c={cardById('CC-2026-OFFSHORE-WIND')} onClose={() => {}} />);
    const i = detail.indexOf('data-related-securities="MAPPED"');
    expect(i).toBeGreaterThan(-1);
    const sec = detail.slice(i, detail.indexOf('</section>', i));
    expect(sec).toContain('601615');            // 明阳智能
    expect(sec).toContain('001289');            // 龙源电力
    expect(sec).toContain('E-WIND-07');
    expect(sec).toContain('直接点名公司');
    expect(sec).toContain('产业链环节明确可对应');
    expect(sec).toContain('置信 HIGH');
    expect(sec).toContain('置信 LOW');
    expect(sec).not.toMatch(/推荐|龙头|受益|买入|卖出/);
  });

  it('★★ 政策-only 对象保持 NOT_MAPPED 并给出原因码（合法结论，不凑数）', () => {
    const detail = renderToStaticMarkup(<Detail c={cardById('CC-2026-CONSUMER-INFRA')} onClose={() => {}} />);
    const i = detail.indexOf('data-related-securities="NOT_MAPPED"');
    expect(i).toBeGreaterThan(-1);
    const sec = detail.slice(i, detail.indexOf('</section>', i));
    expect(sec).toContain('POLICY_ONLY_NO_NAMED_COMPANY');
    expect(sec).toContain('尚未建立映射');
    expect(sec).toContain('下一步');
    expect(sec).not.toMatch(/推荐|龙头|受益|买入|卖出/);
  });

  it('★ 当前主题详情不出现 5/10/20 交易日结算措辞（不套用不适用规则）', () => {
    const detail = renderToStaticMarkup(<Detail c={cardById('CC-2026-COMPUTE-POWER')} onClose={() => {}} />);
    expect(detail).not.toMatch(/5\s*日.*(结算|收益)/);
    expect(detail).not.toMatch(/20\s*个交易日.*结算/);
  });
});
