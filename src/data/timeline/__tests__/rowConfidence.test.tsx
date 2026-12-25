import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { createElement } from 'react';

import {
  CANDIDATE_DIGEST_ARTIFACT_VINTAGE,
  __setRowConfidenceDocForTest,
  candidateDigestRowOf,
  exclusionsLabel,
  frozenVintageMessage,
  nonComparableCount,
  patternRowOf,
  saConfidenceCountsForCandidate,
  saRowOf,
  timelineRowOf,
  vintageStateLabel,
  type RowConfidenceDoc,
  type RowConfidenceRow,
} from '../rowConfidence';
import { RowConfidenceBlock } from '../../../components/RowConfidence/RowConfidenceBlock';
import { conclusionCardsOf } from '../firstScreen';

const root = process.cwd();
const readJson = <T,>(rel: string): T => JSON.parse(readFileSync(resolve(root, rel), 'utf8')) as T;

const DERIVED = {
  timeline_export:
    'research/derived/confidence/timeline_export/ea5caba878792f60ea9e94abcffe3a57666e7491d6a374ea5984fb63c76c1748.json',
  kline_confirmation:
    'research/derived/confidence/kline_confirmation/b5e66004025622ca841f9c59b61912860171eacb350962de85b3e65b1079959e.json',
  structural_analogy_explanations:
    'research/derived/confidence/structural_analogy_explanations/999787be71cad28625a68d8b94c7145e25dc157f2fddbb1d47739ecb0c4427ff.json',
  pattern_discovery_summary:
    'research/derived/confidence/pattern_discovery_summary/14dd0617895a893274a8f25e65d49ebe236672ae0752c4be22f2c877f82ef841.json',
  early_observation:
    'research/derived/confidence/early_observation/a27c1120b42e169900db7f9423a9571005e6614b99bf43166f6846b2b1d2f671.json',
  candidate_digest:
    'research/derived/confidence/candidate_digest/fb2edf6058d52b2682ca9e15a5017932b876d3edd24bab9739dbcea8e60e1cae.json',
} as const;

const docs = Object.fromEntries(
  Object.entries(DERIVED).map(([k, p]) => [k, readJson<RowConfidenceDoc>(p)]),
) as Record<keyof typeof DERIVED, RowConfidenceDoc>;

describe('行级可信度数据完整性（855 行 · 260 UNKNOWN 如实保留）', () => {
  it('6 个派生合计 855 行，且 UNKNOWN 恰好 260 行（不过滤）', () => {
    const rows = Object.values(docs).flatMap((d) => d.rows);
    expect(rows).toHaveLength(855);
    const counts = { COMPLETE: 0, PARTIAL: 0, UNKNOWN: 0 };
    for (const r of rows) counts[r.confidence_status] += 1;
    expect(counts).toEqual({ COMPLETE: 117, PARTIAL: 478, UNKNOWN: 260 });
    const unknownByArtifact: Record<string, number> = {};
    for (const [k, d] of Object.entries(docs)) {
      unknownByArtifact[k] = d.rows.filter((r) => r.confidence_status === 'UNKNOWN').length;
    }
    expect(unknownByArtifact).toEqual({
      timeline_export: 14,
      kline_confirmation: 8,
      structural_analogy_explanations: 238,
      pattern_discovery_summary: 0,
      early_observation: 0,
      candidate_digest: 0,
    });
  });

  it('candidate_digest：7 个当前对象均无分母（NOT_APPLICABLE_NON_SAMPLING），6 COMPLETE / 1 PARTIAL / 0 UNKNOWN', () => {
    const doc = docs.candidate_digest;
    expect(doc.rows).toHaveLength(7);
    const counts = { COMPLETE: 0, PARTIAL: 0, UNKNOWN: 0 };
    for (const r of doc.rows) {
      counts[r.confidence_status] += 1;
      expect(r.n).toBeNull();
      expect(r.comparable_n).toBeNull();
      expect(r.denominator_status).toBe('NOT_APPLICABLE_NON_SAMPLING');
      expect(r.conclusion?.evidence_count).not.toBeUndefined();
    }
    expect(counts).toEqual({ COMPLETE: 6, PARTIAL: 1, UNKNOWN: 0 });
    const consumer = candidateDigestRowOf(doc, 'CC-2026-CONSUMER-INFRA');
    expect(consumer?.confidence_status).toBe('PARTIAL');
    expect(consumer?.missing_reason).toBeNull();
    expect(consumer?.verification).toBe('INSUFFICIENT');
    expect(consumer?.payload_gaps.length).toBeGreaterThan(0);
    expect(candidateDigestRowOf(doc, '不存在的卡')).toBeNull();
  });

  it('每一条 UNKNOWN 都带 missing_reason 与逐条缺失字段', () => {
    const unknownRows = Object.values(docs)
      .flatMap((d) => d.rows)
      .filter((r) => r.confidence_status === 'UNKNOWN');
    expect(unknownRows).toHaveLength(260);
    for (const r of unknownRows) {
      expect(r.missing_reason, JSON.stringify(r.row_key)).toBeTruthy();
      const gaps = [...(r.payload_gaps ?? []), ...(r.unknown_fields ?? [])];
      expect(gaps.length, JSON.stringify(r.row_key)).toBeGreaterThan(0);
    }
  });
});

describe('vintage / 缺失文案映射（契约 v0_1）', () => {
  it('FROZEN_VINTAGE_LOST 明说「本行数据来自已丢失的历史数据版本，无法复现」', () => {
    expect(frozenVintageMessage('FROZEN_VINTAGE_LOST')).toBe('本行数据来自已丢失的历史数据版本，无法复现。');
    expect(vintageStateLabel('FROZEN_VINTAGE_LOST')).toBe('旧口径冻结 · 不可逐字节复算');
  });

  it('FROZEN_VINTAGE_LOST_INDIRECT 保留同句并标明「间接派生」', () => {
    const msg = frozenVintageMessage('FROZEN_VINTAGE_LOST_INDIRECT')!;
    expect(msg).toContain('本行数据来自已丢失的历史数据版本，无法复现');
    expect(msg).toContain('间接派生');
  });

  it('非冻结 vintage 不产生冻结文案', () => {
    expect(frozenVintageMessage('NO_MARKET_DATA_DEPENDENCY')).toBeNull();
    expect(frozenVintageMessage('REPRODUCIBLE_MARKET_DATA_SNAPSHOT')).toBeNull();
  });

  it('结论卡产物级 vintage 绑定与 contracts 一致（不手写漂移）', () => {
    const mapping = readJson<{ rows: Record<string, unknown>[] }>('contracts/artifact_vintage_mapping_v0_1.json');
    const row = mapping.rows.find((r) => r.product_key === 'candidate_digest');
    expect(row).toBeTruthy();
    expect(row!.vintage_state).toBe(CANDIDATE_DIGEST_ARTIFACT_VINTAGE.vintageState);
    expect(row!.vintage_id).toBe(CANDIDATE_DIGEST_ARTIFACT_VINTAGE.vintageId);
  });

  it('exclusions = null → UNKNOWN（不得当 0）；非比较计数按 n - comparable_n', () => {
    expect(exclusionsLabel({ exclusions: null })).toContain('UNKNOWN');
    expect(exclusionsLabel({ exclusions: [] })).toBe('无');
    expect(nonComparableCount({ n: 4, comparable_n: 2 })).toBe(2);
    expect(nonComparableCount({ n: null, comparable_n: 2 })).toBeNull();
  });
});

describe('首屏结论卡：vintage + 证据充分性 + 行级可信度', () => {
  it('未加载行级派生时如实 UNKNOWN（不回退产物级 n）', () => {
    const cards = conclusionCardsOf();
    expect(cards.length).toBeGreaterThan(0);
    for (const c of cards) {
      expect(c.rowLevel.status).toBe('UNKNOWN');
      expect(c.rowLevel.missingReason).toContain('candidate_digest');
      expect(c.confidence.evidenceCount).toBeGreaterThanOrEqual(0);
    }
  });

  it('证据不足的卡明说「证据不足」；加载行级派生后首屏 6 卡不再显示 UNKNOWN', () => {
    const cards = conclusionCardsOf({ rowConfidenceDoc: docs.candidate_digest });
    expect(cards).toHaveLength(6);
    const insufficient = cards.filter((c) => c.judgement === 'INSUFFICIENT');
    expect(insufficient.length).toBe(1);
    for (const c of insufficient) {
      expect(c.sufficiency.status).toBe('INSUFFICIENT');
      expect(c.sufficiency.label).toContain('证据不足');
    }
    const complete = cards.filter((c) => c.rowLevel.status === 'COMPLETE');
    expect(complete).toHaveLength(5);
    for (const c of complete) {
      expect(c.rowLevel.denominatorStatus).toBe('NOT_APPLICABLE_NON_SAMPLING');
      expect(c.rowLevel.missingReason).toBeNull();
      expect(c.rowLevel.missing).toHaveLength(0);
      expect(c.rowLevel.fields?.evidenceCount).toBeGreaterThanOrEqual(0);
      expect(c.rowLevel.fields?.stageReviewAgeDays).toBe(0);
    }
    expect(cards.some((c) => c.rowLevel.status === 'UNKNOWN')).toBe(false);
    const partial = cards.filter((c) => c.rowLevel.status === 'PARTIAL');
    expect(partial).toHaveLength(1);
    expect(partial[0].id).toBe('CC-2026-CONSUMER-INFRA');
    expect(partial[0].rowLevel.missingReason).toBeNull();
    expect(partial[0].rowLevel.missing.join('、')).toContain('related_securities.status');
    for (const c of cards) {
      expect(c.vintage.vintageState).toBe(CANDIDATE_DIGEST_ARTIFACT_VINTAGE.vintageState);
      expect(c.vintage.frozenMessage).toContain('本行数据来自已丢失的历史数据版本，无法复现');
    }
  });
});

describe('SA / Campaign / 窗口的行级查找', () => {
  it('SA 派生：7 个候选合计 623 行，UNKNOWN 238 行可逐条取出', () => {
    const doc = docs.structural_analogy_explanations;
    const candIds = [...new Set(doc.rows.map((r) => String(r.row_key.candidate_id)))];
    expect(candIds).toHaveLength(7);
    let total = 0;
    let unknown = 0;
    for (const cid of candIds) {
      const c = saConfidenceCountsForCandidate(doc, cid);
      total += c.total;
      unknown += c.UNKNOWN;
      expect(c.unknownRows).toHaveLength(c.UNKNOWN);
      expect(c.COMPLETE + c.PARTIAL + c.UNKNOWN).toBe(c.total);
    }
    expect(total).toBe(623);
    expect(unknown).toBe(238);
  });

  it('SA UNKNOWN 行可取到（例如 CC-2026-BCI-MEDTECH / C-2016-PANEL-CYCLE）', () => {
    const row = saRowOf(docs.structural_analogy_explanations, 'CC-2026-BCI-MEDTECH', 'C-2016-PANEL-CYCLE');
    expect(row?.confidence_status).toBe('UNKNOWN');
    expect(row?.missing_reason).toBe('STRUCTURAL_STATUS_INSUFFICIENT_EVIDENCE');
  });

  it('timeline UNKNOWN 行可按对象取出（14 行均为 Research Candidate）', () => {
    const doc = docs.timeline_export;
    const unknown = doc.rows.filter((r) => r.confidence_status === 'UNKNOWN');
    expect(unknown).toHaveLength(14);
    for (const r of unknown) {
      expect(r.row_key.kind).toBe('timeline_research_candidate');
      const found = timelineRowOf(doc, String(r.row_key.campaign_id));
      expect(found?.row_key.campaign_id).toBe(r.row_key.campaign_id);
      expect(found?.confidence_status).toBe('UNKNOWN');
    }
  });

  it('pattern 窗口：6 条全为 FROZEN_VINTAGE_LOST_INDIRECT；主题窗口不强行匹配', () => {
    const doc = docs.pattern_discovery_summary;
    expect(doc.rows).toHaveLength(6);
    for (const r of doc.rows) {
      expect(r.vintage_state).toBe('FROZEN_VINTAGE_LOST_INDIRECT');
      expect(frozenVintageMessage(r.vintage_state)).toContain('本行数据来自已丢失的历史数据版本，无法复现');
    }
    expect(patternRowOf(doc, '汽车', 6)).toBeNull();
    expect(patternRowOf(doc, '啤酒', 12)?.confidence_status).toBe('PARTIAL');
    const comparable = doc.rows[0].non_denominator_counts.some(
      (c) => c.field === 'ThemeAnnualRow.comparableYears' && c.role === 'NOT_DENOMINATOR',
    );
    expect(comparable).toBe(true);
  });
});

describe('RowConfidenceBlock 渲染（UNKNOWN / FROZEN 真实文案）', () => {
  it('UNKNOWN 行展示 missing_reason 与缺失字段，不显示 0 / 空白', () => {
    const row = docs.timeline_export.rows.find((r) => r.confidence_status === 'UNKNOWN') as RowConfidenceRow;
    const html = renderToStaticMarkup(createElement(RowConfidenceBlock, { row }));
    expect(html).toContain('UNKNOWN（不知道）');
    expect(html).toContain(String(row.missing_reason));
    expect(html).toContain('这里我们不知道');
    expect(html).toContain('缺的是');
  });

  it('FROZEN 行展示冻结文案与 vintage 状态', () => {
    const row = docs.pattern_discovery_summary.rows[0];
    const html = renderToStaticMarkup(createElement(RowConfidenceBlock, { row }));
    expect(html).toContain('FROZEN_VINTAGE_LOST_INDIRECT');
    expect(html).toContain('旧口径冻结（间接派生）· 未重算');
    expect(html).toContain('本行数据来自已丢失的历史数据版本，无法复现');
  });

  it('缺失行：UNKNOWN + 原因，而不是 0 或空白', () => {
    const html = renderToStaticMarkup(
      createElement(RowConfidenceBlock, { row: null, label: '示例行', missingReason: '该对象没有行级口径' }),
    );
    const text = html.replace(/<[^>]+>/g, '');
    expect(text).toContain('UNKNOWN（不知道）');
    expect(text).toContain('NO_ROW_DATA');
    expect(text).toContain('该对象没有行级口径');
    expect(text).not.toMatch(/n\s*[=:]\s*0/);
  });
});

describe('hooks 缓存注入不影响纯查找', () => {
  it('__setRowConfidenceDocForTest 可注入并清理', () => {
    __setRowConfidenceDocForTest('pattern_discovery_summary', docs.pattern_discovery_summary);
    expect(patternRowOf(docs.pattern_discovery_summary, '啤酒', 12)).not.toBeNull();
    __setRowConfidenceDocForTest('pattern_discovery_summary', null);
  });
});
