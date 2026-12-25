/**
 * firstScreen.ts —— 首屏「位置带 + 结论卡」的**纯展示模型**（方案 B）。
 *
 * ## 为什么存在
 *
 * 改版前实测（1440×900）：整页 19.24 屏、首屏 0 个对象 0 条结论。
 * 首屏必须先回答「今天在哪、现在能看什么」，而不是先铺满四视角的图。
 *
 * ## 三层结构（结论 / 可信度 / 推导链）
 *
 * - **结论**：直接读 Research 产物 `candidate_digest_v0_20` 的 `verdict.text`
 *   （一句话事实复述，生成规则见产物 `verdict_rule`）。本层**不生成任何判断**。
 * - **可信度**：只数本卡已登记的字段（证据条数 / 强证据 / 有链接 / 三个对象级日期 / 缺口）。
 * - **推导链**：五环 —— 原始事件 → 板块映射 → 历史类似结构 → 当时后续 → 与现在的差异。
 *   每环都带 `source`（产物文件 + 字段），**不重算**：SA 只读冻结解释，
 *   「当时后续」只读 export 的生命周期与 K 线证实状态。
 *
 * ## 红线（AGENTS.md §3.1 / §5.2）
 *
 * - 首屏**不出现**命中率 / 超额收益 / 代表股 / score / 排名 / 概率：
 *   本模块不产出这些字段，链里也不渲染概率数值（因而不需要 Wilson 区间）。
 * - 当前对象**不与历史行并列**：结论卡是当前对象，历史对象只作为推导链里的一环出现。
 * - 「当前 → 历史」只经 Structural Analogy（不调用 `currentSimilarity`）。
 */

import { candidateDigest, structuralAnalogyExplanations } from '../artifacts';
import {
  parseStructuralAnalogyDataset,
  structuralAnalogyForCandidate,
  type StructuralAnalogyDataset,
} from './structuralAnalogy';
import { klineConfirmationOf } from './klineConfirmation';
import {
  CANDIDATE_DIGEST_ARTIFACT_VINTAGE,
  CONFIDENCE_STATUS_LABEL,
  DENOMINATOR_STATUS_LABEL,
  candidateDigestRowOf,
  frozenVintageMessage,
  missingFieldsOf,
  vintageStateLabel,
  type RowConfidenceDoc,
  type RowConfidenceRow,
} from './rowConfidence';
import type { ThemeAnnualRow, AnnualWindow } from './themeAnnualWindow';
import type { TimelineCampaign } from './timelineTypes';
import { daysInYear } from '../../utils';

/* ============================ 位置带 ============================ */

export interface PositionBand {
  today: string;
  /** 年内第 N 周（ISO 8601，周一起算） */
  isoWeek: number;
  /** 月份（1–12） */
  month: number;
  /** 本月仍在历史窗口内的主题数（**取自与地图同一份行**） */
  monthThemeCount: number;
  /** 地图总行数（同一份行） */
  mapThemeCount: number;
}

const DAY_MS = 86400000;

/** 年内第 N 周（ISO 8601）：不依赖运行环境时区，纯 UTC 计算。 */
export function isoWeekOf(dateISO: string): number {
  const y = Number(dateISO.slice(0, 4));
  const m = Number(dateISO.slice(5, 7));
  const d = Number(dateISO.slice(8, 10));
  const t = Date.UTC(y, m - 1, d);
  if (!Number.isFinite(t)) return 1;
  const dow = new Date(t).getUTCDay() || 7;        // 周一 = 1 … 周日 = 7
  const thursday = new Date(t + (4 - dow) * DAY_MS);
  const yearStart = Date.UTC(thursday.getUTCFullYear(), 0, 1);
  return Math.floor((thursday.getTime() - yearStart) / DAY_MS / 7) + 1;
}

/** 当前月对应的年内比例区间（用于「本月在窗」判定）。 */
export function monthFractionRange(today: string): { from: number; to: number } {
  const y = Number(today.slice(0, 4));
  const m = Number(today.slice(5, 7));
  const diy = daysInYear(y);
  const yearStart = Date.UTC(y, 0, 1);
  const monthStart = Date.UTC(y, m - 1, 1);
  const nextMonth = Date.UTC(y, m, 1);
  const doyOf = (t: number) => Math.floor((t - yearStart) / DAY_MS) + 1;
  return {
    from: (doyOf(monthStart) - 1) / diy,
    to: doyOf(nextMonth - DAY_MS) / diy,
  };
}

/**
 * 本月仍在历史窗口内的主题行。
 *
 * ★ 判定只用**已投影的年内窗口**（`AnnualWindow.startFrac/endFrac`），
 *   与 `SeasonalMap` 画的是同一份 `rows` —— 因此不会出现「位置带 12 / 地图 14」。
 */
export function themesOverlappingMonth(
  rows: ThemeAnnualRow[],
  today: string,
): ThemeAnnualRow[] {
  const { from, to } = monthFractionRange(today);
  const overlaps = (w: AnnualWindow) => w.startFrac <= to && w.endFrac >= from;
  return rows.filter((r) => r.windows.some(overlaps));
}

/** 首屏位置带（唯一计数来源：调用方传入的 `mapRows`）。 */
export function positionBandOf(rows: ThemeAnnualRow[], today: string): PositionBand {
  return {
    today,
    isoWeek: isoWeekOf(today),
    month: Number(today.slice(5, 7)),
    monthThemeCount: themesOverlappingMonth(rows, today).length,
    mapThemeCount: rows.length,
  };
}

/* ============================ 结论卡 ============================ */

export type VerdictJudgement = 'DESCRIPTIVE' | 'INSUFFICIENT';

/** 推导链的一环（每一环都可回溯到具体产物字段） */
export interface ChainStep {
  key: 'event' | 'mapping' | 'analogy' | 'aftermath' | 'diff';
  title: string;
  /** 该环的事实行（只复述，不评价） */
  lines: string[];
  /** 出处：产物文件名 + 字段（可追溯） */
  source: string;
  /** 可跳转到的视角锚点（四视角 / 当前侧钻取） */
  anchor?: { href: string; label: string };
}

/** 当前对象卡的行级可信度（当前研究对象不是统计样本：n / 分母恒不适用）。 */
export interface CardRowLevel {
  status: 'COMPLETE' | 'PARTIAL' | 'UNKNOWN';
  label: string;
  missingReason: string | null;
  /** payload_gaps / unknown_fields 逐条（缺什么） */
  missing: string[];
  denominatorStatus: string;
  denominatorLabel: string;
  vintageState: string | null;
  sourceRef: string | null;
  fields: {
    evidenceCount: number | null;
    strongCount: number | null;
    withUrlCount: number | null;
    relatedSecuritiesStatus: string | null;
    saStatus: string | null;
    stageReviewAgeDays: number | null;
    coreUnknownFields: string[] | null;
  } | null;
}

export interface ConclusionCard {
  id: string;
  title: string;
  subtitle: string | null;
  /** Research 侧一句话结论（原样，不改写） */
  verdict: string;
  judgement: VerdictJudgement;
  /** Research 侧跟踪档位（CORE / OBSERVE）；null = 未落库 */
  tier: string | null;
  stageLabel: string;
  /** 证据是否充分（直接来自 Research verdict.judgement，不做措辞掩饰） */
  sufficiency: {
    status: 'SUFFICIENT' | 'INSUFFICIENT';
    label: string;
  };
  /**
   * 结论卡所属产物 candidate_digest 的**产物级** vintage 绑定
   * （来源 contracts/artifact_vintage_mapping_v0_1.json；不代表行级可信度）。
   */
  vintage: {
    artifactId: 'candidate_digest';
    vintageId: string;
    vintageState: string;
    label: string;
    frozenMessage: string | null;
  };
  /** 行级可信度（Research 行级派生；未加载/缺行时如实 UNKNOWN，不回退产物级 n） */
  rowLevel: CardRowLevel;
  confidence: {
    evidenceCount: number;
    strongCount: number;
    withUrlCount: number;
    dates: {
      evidenceAsOf: string | null;
      stageReviewedAt: string | null;
      trackingAsOf: string | null;
    };
    /** 缺口（无标的映射 / 无 SA / 核心字段未定 …） */
    gaps: string[];
  };
  chain: ChainStep[];
}

/** 当前对象卡的原始字段（只声明本模块用到的部分，其余原样保留） */
interface DigestCard {
  id: string;
  kind: string;
  title: string;
  subtitle?: string | null;
  verdict?: { text?: string; judgement?: string } | null;
  evidence?: {
    evidence_id?: string | null;
    source_date?: string | null;
    event_date?: string | null;
    source_type?: string | null;
    source_title?: string | null;
    source_url?: string | null;
    evidence_strength?: string | null;
  }[] | null;
  related_securities?: {
    status?: string; items?: unknown[]; reason?: string; what_is_needed?: string;
    reason_code?: string;
  } | null;
  sa_status?: { status?: string | null; reason?: string | null } | null;
  tracking?: {
    state?: string | null; tier?: string | null;
    criteria_result?: Record<string, boolean | null> | null;
    core_unknown_fields?: string[] | null;
  } | null;
  watchboard?: { attention_state?: string | null } | null;
  dates: {
    evidence_as_of?: string | null;
    stage_reviewed_at?: string | null;
    tracking_as_of?: string | null;
  };
}

interface DigestDoc {
  as_of: string;
  artifact_version?: string;
  cards: DigestCard[];
  sections?: { current_objects?: { ids: string[] } };
}

const digest = candidateDigest as unknown as DigestDoc;

const STAGE_LABEL: Record<string, string> = {
  THEME_FORMING: '主题形成中',
  BROAD_CONFIRMATION: '广泛确认',
  EXPANSION: '扩散中',
  COOLING: '降温',
  DORMANT: '沉寂',
};

const PHASE_LABEL: Record<string, string> = {
  early_signal: '早期信号',
  main_rise: '主升',
  retracement: '回撤',
  declining: '衰退',
};

const SOURCE_LABEL: Record<string, string> = {
  POLICY: '政策', INDUSTRY: '产业', COMPANY: '公司', MARKET: '市场',
  MACRO: '宏观', CAPITAL: '资金', SENTIMENT: '情绪', OTHER: '其他',
};

/** 写进推导链的出处标签（文件名固定，便于逐环核对） */
export const CHAIN_SOURCES = {
  evidence: 'candidate_digest_v0_20 · evidence[]',
  mapping: 'candidate_digest_v0_20 · related_securities',
  analogy: 'structural_analogy_explanations_v0_15 · explanations[]',
  aftermath: 'timeline_export_v1 · phases / peak · kline_confirmation_v0_5',
  diff: 'structural_analogy_explanations_v0_15 · why_not_similar / dimensions',
} as const;

function stageLabelOf(card: DigestCard): string {
  const s = card.watchboard?.attention_state ?? '';
  return STAGE_LABEL[s] ?? '阶段未标注';
}

function gapsOf(card: DigestCard): string[] {
  const gaps: string[] = [];
  if ((card.related_securities?.status ?? '') !== 'MAPPED') gaps.push('无标的映射');
  const sa = card.sa_status?.status ?? null;
  if (sa !== 'RECORDED') gaps.push(sa === 'NOT_APPLICABLE' ? 'SA 不适用' : '无 SA 记录');
  if (!card.dates.tracking_as_of) gaps.push('无行情跟踪日');
  const unknown = card.tracking?.core_unknown_fields ?? [];
  if (unknown.length > 0) gaps.push(`核心字段未定（${unknown.join(' / ')}）`);
  return gaps;
}

function eventStep(card: DigestCard): ChainStep {
  const ev = [...(card.evidence ?? [])]
    .filter((e) => (e.source_title ?? '').length > 0)
    .sort((a, b) => ((a.source_date ?? '') < (b.source_date ?? '') ? 1 : -1))
    .slice(0, 2);
  const lines = ev.length > 0
    ? ev.map((e) => [
      e.source_date ?? e.event_date ?? '日期未标注',
      SOURCE_LABEL[e.source_type ?? ''] ?? (e.source_type ?? '其他'),
      e.evidence_strength === 'STRONG' ? '强' : e.evidence_strength === 'WEAK' ? '弱' : '中',
      e.source_title ?? '',
      (e.source_url ?? '').length > 0 ? '（可点开原文）' : '（仅标题，无公开链接）',
    ].join(' · '))
    : ['本卡尚无已登记的证据条目'];
  return {
    key: 'event',
    title: '原始事件',
    lines,
    source: CHAIN_SOURCES.evidence,
  };
}

function mappingStep(card: DigestCard): ChainStep {
  const rel = card.related_securities;
  const mapped = (rel?.status ?? '') === 'MAPPED';
  const n = rel?.items?.length ?? 0;
  const lines = mapped
    ? [`已建立标的映射 ${n} 个（研究正文点名的公司；首屏不列名称）`]
    : [
      `尚未建立标的映射${rel?.reason_code ? `（${rel.reason_code}）` : ''}`,
      ...(rel?.reason ? [`原因：${rel.reason}`] : []),
    ];
  return {
    key: 'mapping',
    title: '板块映射',
    lines,
    source: CHAIN_SOURCES.mapping,
    anchor: { href: '#current-aux', label: '当前侧钻取（含标的与证据台账）' },
  };
}

/** SA 解释里取「最接近结构对应」的一条：按固定优先级，**不是**打分。 */
const STATUS_PRIORITY = [
  'STRUCTURAL_SUPPORTED',
  'STRUCTURAL_PARTIAL',
  'THEME_ONLY',
  'NO_VALID_CORRESPONDENCE',
  'INSUFFICIENT_EVIDENCE',
] as const;

/** 冻结解释数据集：**惰性解析一次**（同一份静态产物，不联网）。 */
let _sa: StructuralAnalogyDataset | null = null;
function saDataset(): StructuralAnalogyDataset {
  if (!_sa) _sa = parseStructuralAnalogyDataset(structuralAnalogyExplanations);
  return _sa;
}

function pickExplanation(candidateId: string) {
  const cand = structuralAnalogyForCandidate(saDataset(), candidateId);
  if (!cand) return null;
  const sorted = [...cand.explanations].sort(
    (a, b) => STATUS_PRIORITY.indexOf(a.structuralStatus as typeof STATUS_PRIORITY[number])
      - STATUS_PRIORITY.indexOf(b.structuralStatus as typeof STATUS_PRIORITY[number]),
  );
  return sorted[0] ?? null;
}

function analogyStep(candidateId: string): ChainStep {
  const exp = pickExplanation(candidateId);
  if (!exp) {
    return {
      key: 'analogy', title: '历史类似结构',
      lines: ['冻结 SA 没有为该对象给出可展示的解释（SA 状态见可信度缺口）'],
      source: CHAIN_SOURCES.analogy,
      anchor: { href: '#view-analogy', label: '结构类比视角' },
    };
  }
  const id = exp.identity.historicalCampaignId
    ?? exp.identity.historicalResearchCandidateId
    ?? '历史对象未登记';
  return {
    key: 'analogy',
    title: '历史类似结构',
    lines: [
      `结构状态：${exp.structuralStatus}${exp.strictStructuralSupported ? '（strict 支持）' : ''}`,
      `对应历史对象：${id}`,
      ...exp.whySimilar.slice(0, 2).map((t) => `可对应：${t}`),
    ],
    source: CHAIN_SOURCES.analogy,
    anchor: { href: '#view-analogy', label: '结构类比视角（冻结解释）' },
  };
}

function aftermathStep(candidateId: string, campaignsById: Map<string, TimelineCampaign> | undefined): ChainStep {
  const exp = pickExplanation(candidateId);
  const hid = exp?.identity.historicalCampaignId ?? null;
  if (!hid) {
    return {
      key: 'aftermath', title: '当时后续',
      lines: ['该解释对应的历史对象不是 Campaign → 没有可展示的生命周期后续'],
      source: CHAIN_SOURCES.aftermath,
      anchor: { href: '#view-lifecycle', label: '生命周期视角' },
    };
  }
  const c = campaignsById?.get(hid);
  if (!c) {
    return {
      key: 'aftermath', title: '当时后续',
      lines: [`历史对象 ${hid} 当前不在本次数据源的逐年对象中 → 不展示生命周期后续`],
      source: CHAIN_SOURCES.aftermath,
      anchor: { href: '#view-timeline', label: '历史时间轴' },
    };
  }
  const phases = (c.phases ?? [])
    .filter((p) => p.phase === 'main_rise' || p.phase === 'retracement' || p.phase === 'declining')
    .map((p) => `${PHASE_LABEL[p.phase] ?? p.phase} ${p.start} → ${p.end}`);
  const kline = klineConfirmationOf(hid);
  return {
    key: 'aftermath',
    title: '当时后续',
    lines: [
      `${hid} · ${c.title}`,
      phases.length > 0 ? phases.join(' · ') : '生命周期分段未记录',
      `记录峰值 ${c.peak ?? '未标注'}`,
      kline ? `K 线证实状态：${kline.statusLabel}` : 'K 线证实状态：未收录',
    ],
    source: CHAIN_SOURCES.aftermath,
    anchor: { href: '#view-timeline', label: '历史时间轴（按对象查）' },
  };
}

function diffStep(candidateId: string): ChainStep {
  const exp = pickExplanation(candidateId);
  if (!exp) {
    return {
      key: 'diff', title: '与现在的差异',
      lines: ['无冻结解释 → 无法说明差异（不推断）'],
      source: CHAIN_SOURCES.diff,
      anchor: { href: '#view-analogy', label: '结构类比视角' },
    };
  }
  const lines = exp.whyNotSimilar.length > 0
    ? exp.whyNotSimilar.slice(0, 3)
    : ['解释未记录明确的不对应维度（不等于结构相同）'];
  if (exp.unknownDimensions.length > 0) {
    lines.push(`未判定维度：${exp.unknownDimensions.join(' / ')}`);
  }
  return {
    key: 'diff',
    title: '与现在的差异',
    lines,
    source: CHAIN_SOURCES.diff,
    anchor: { href: '#view-analogy', label: '结构类比视角' },
  };
}

export interface ConclusionCardsOptions {
  /** 最多展示几张（默认 6） */
  limit?: number;
  /** 历史对象索引（用于「当时后续」的生命周期） */
  campaignsById?: Map<string, TimelineCampaign>;
  /** candidate_digest 的行级可信度派生（懒加载；缺省时如实 UNKNOWN） */
  rowConfidenceDoc?: RowConfidenceDoc | null;
}

const FALLBACK_ROW_LEVEL: CardRowLevel = {
  status: 'UNKNOWN',
  label: CONFIDENCE_STATUS_LABEL.UNKNOWN,
  missingReason: 'candidate_digest 行级可信度尚未加载（懒加载中；不回退产物级 n）',
  missing: [],
  denominatorStatus: 'UNKNOWN',
  denominatorLabel: DENOMINATOR_STATUS_LABEL.UNKNOWN,
  vintageState: null,
  sourceRef: null,
  fields: null,
};

function numOrNull(v: unknown): number | null {
  return typeof v === 'number' ? v : null;
}

function strOrNull(v: unknown): string | null {
  return typeof v === 'string' ? v : null;
}

function rowLevelOf(row: RowConfidenceRow | null): CardRowLevel {
  if (!row) return FALLBACK_ROW_LEVEL;
  const c = (row.conclusion ?? {}) as Record<string, unknown>;
  const coreUnknown = Array.isArray(c.core_unknown_fields)
    ? (c.core_unknown_fields as unknown[]).map((x) => String(x))
    : null;
  return {
    status: row.confidence_status,
    label: CONFIDENCE_STATUS_LABEL[row.confidence_status] ?? row.confidence_status,
    missingReason: row.missing_reason,
    missing: missingFieldsOf(row),
    denominatorStatus: row.denominator_status,
    denominatorLabel:
      DENOMINATOR_STATUS_LABEL[row.denominator_status] ?? row.denominator_status,
    vintageState: row.vintage_state ?? null,
    sourceRef: row.source_ref ?? null,
    fields: {
      evidenceCount: numOrNull(c.evidence_count),
      strongCount: numOrNull(c.strong_evidence_count),
      withUrlCount: numOrNull(c.with_url_count),
      relatedSecuritiesStatus: strOrNull(c.related_securities_status),
      saStatus: strOrNull(c.sa_status),
      stageReviewAgeDays: numOrNull(c.stage_review_age_days),
      coreUnknownFields: coreUnknown,
    },
  };
}

/**
 * 首屏结论卡：只取**当前研究对象**，按 Research 侧跟踪档位 CORE 优先，
 * 已退出跟踪（RETIRED）不进入首屏（它仍在当前侧钻取里）。
 */
export function conclusionCardsOf(opts: ConclusionCardsOptions = {}): ConclusionCard[] {
  const limit = opts.limit ?? 6;
  const byId = new Map(digest.cards.map((c) => [c.id, c]));
  const ids = digest.sections?.current_objects?.ids
    ?? digest.cards.filter((c) => c.kind === 'CURRENT_OBJECT').map((c) => c.id);
  const active = ids
    .map((id) => byId.get(id))
    .filter((c): c is DigestCard => Boolean(c))
    .filter((c) => (c.tracking?.state ?? '') !== 'RETIRED');
  const oriented = [
    ...active.filter((c) => c.tracking?.tier === 'CORE'),
    ...active.filter((c) => c.tracking?.tier !== 'CORE'),
  ].slice(0, limit);

  return oriented.map((c) => {
    const ev = c.evidence ?? [];
    const verdict = c.verdict ?? {};
    const judgement: VerdictJudgement = verdict.judgement === 'INSUFFICIENT' ? 'INSUFFICIENT' : 'DESCRIPTIVE';
    const vintageState = CANDIDATE_DIGEST_ARTIFACT_VINTAGE.vintageState;
    const row = candidateDigestRowOf(opts.rowConfidenceDoc, c.id);
    const rowLevel = rowLevelOf(row);
    const rf = rowLevel.fields;
    return {
      id: c.id,
      title: c.title,
      subtitle: c.subtitle ?? null,
      verdict: verdict.text ?? '证据不足，暂不判断。',
      judgement,
      tier: c.tracking?.tier ?? null,
      stageLabel: stageLabelOf(c),
      sufficiency: {
        status: judgement === 'INSUFFICIENT' ? 'INSUFFICIENT' : 'SUFFICIENT',
        label: judgement === 'INSUFFICIENT' ? '证据不足 · 暂不判断' : '证据充分（描述性）',
      },
      vintage: {
        artifactId: 'candidate_digest',
        vintageId: CANDIDATE_DIGEST_ARTIFACT_VINTAGE.vintageId,
        vintageState,
        label: vintageStateLabel(vintageState),
        frozenMessage: frozenVintageMessage(vintageState),
      },
      rowLevel,
      confidence: {
        evidenceCount: rf?.evidenceCount ?? ev.length,
        strongCount: rf?.strongCount ?? ev.filter((e) => e.evidence_strength === 'STRONG').length,
        withUrlCount: rf?.withUrlCount ?? ev.filter((e) => (e.source_url ?? '').length > 0).length,
        dates: {
          evidenceAsOf: c.dates.evidence_as_of ?? null,
          stageReviewedAt: c.dates.stage_reviewed_at ?? null,
          trackingAsOf: c.dates.tracking_as_of ?? null,
        },
        gaps: gapsOf(c),
      },
      chain: [
        eventStep(c),
        mappingStep(c),
        analogyStep(c.id),
        aftermathStep(c.id, opts.campaignsById),
        diffStep(c.id),
      ],
    };
  });
}
