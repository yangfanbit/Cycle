/**
 * 当前候选前瞻（v0.90）—— **当前研究对象按跟踪状态分桶展示**。
 *
 * ## 这一版解决的三件事
 * 1. **数据切到 `candidate_digest_v0_20`**（as_of 2026-12-03、7 个当前对象）；
 *    旧 `v0_13`（11-05、6 个对象）不再被产品引用。
 * 2. **当前对象分桶（CORE / OBSERVE / ARCHIVE）**：只改**展示**，不修改 Research 的
 *    `tracking_state` / 阈值 / 判定；分桶直接读 Research 侧 `tracking_tier`
 *    （RETIRED 不参与分档，归入 ARCHIVE 且不计入跟踪计数）。每行理由列出
 *    `tier_basis.criteria` 五条升档判据的实际结果，不再用阶段名代替。
 * 3. **对象级日期与证据可点**：每行展示 证据截至 / 阶段复审 / 行情跟踪（无映射显示
 *    「无行情映射」），并在对象级显示 `research_stale`；证据渲染 `source_title` +
 *    `source_url`，URL 为空的历史证据只显示标题、不生成死链。
 *
 * ## 边界（AGENTS.md §5.1）
 * 只读消费 `research/current/` 下的 Product-facing artifact；纯静态、不联网、不调用 LLM；
 * 分桶不是评分 / 排序 / 概率，也不是「今天也有这种机会」的对照。
 */
import { useEffect, useMemo, useState } from 'react';
import { candidateDigest as raw } from '../../data/artifacts.generated';
// ★ 跟踪状态 / C1-C3 退出判据来自 canonical 当前候选数据集（只读，用于**解释分桶**；
//   本组件不修改 tracking_state、不改阈值、不重新判定）。
import { currentCandidates as trackingRaw } from '../../data/artifacts.generated';
import { RichText } from '../RichText';

interface RelatedSecurity {
  security_id: string; name: string; ticker?: string | null;
  basis?: string; evidence_id?: string | null; quote?: string;
  /** 直接点名公司 / 产业链环节明确可对应（Research 侧枚举，产品只展示） */
  mapping_type?: string;
  mapping_type_label?: string;
  confidence?: { grade?: string; basis?: string; is_probability?: boolean };
  review_status?: string;
}
interface RelatedSecurities {
  status: 'MAPPED' | 'NOT_MAPPED';
  label?: string; nature?: string; basis_rule?: string; as_of?: string | null;
  items?: RelatedSecurity[]; reason?: string; what_is_needed?: string;
  reason_code?: string; review_status?: string; review_note?: string;
  dropped?: { security_id?: string; name?: string; reason: string }[];
}
/** 当前对象的单条证据（`candidate_digest_v0_20` 原样字段） */
export interface CardEvidence {
  evidence_id?: string | null;
  source_type?: string | null;
  source_title?: string | null;
  source_url?: string | null;
  source_date?: string | null;
  event_date?: string | null;
  claim?: string | null;
  evidence_strength?: string | null;
  direction?: string | null;
}
export interface Card {
  id: string; source: string[]; kind: string; title: string; subtitle?: string;
  why_now?: string | null; time_position: string; group: 'G1' | 'G2' | 'G3' | 'G4';
  history: Record<string, unknown>;
  representative_stocks?: { series_id: string; name?: string | null; median_excess_pct: number; years?: number }[];
  /** ★ v0.65：缺股**原因**（null = 有股） */
  stock_gap_reason?: 'NO_HISTORICAL_CONSTITUENTS' | 'NO_SECURITY_MAPPING' | 'HYPOTHESIS_NO_SECURITY_LINK' | null;
  /** ★ v0.65：当前研究主题的「当前相关标的」 */
  related_securities?: RelatedSecurities | null;
  /** ★ v0.90：当前对象的证据台账（含 source_title / source_url） */
  evidence?: CardEvidence[] | null;
  /** ★ v0.65：发现结果的公共元信息 */
  discovery?: {
    source_class?: string; source?: string[]; method_version?: string | null;
    as_of?: string | null; coverage?: string; tracking?: string;
    settlement_horizons?: string[] | null;
  } | null;
  gap?: string | null; watch_next?: string | null; invalidate_if?: string | null;
  trigger?: { items?: { category?: string; note?: string }[] };
  watchboard?: {
    attention_state?: string | null; candidate_status?: string | null; theme_type?: string | null;
    phase_window?: { start?: string | null; end?: string | null } | null;
    phase_evidence?: Record<string, string> | null;
    narrative_types?: string[] | null; conflict_notes?: string[] | null;
    uncertainty_notes?: string[] | string | null; research_questions?: string[] | null;
    reference_cases?: { campaign_id?: string; note?: string }[] | null;
    source_summary?: string | null;
  } | null;
  /**
   * ★ v0.90：对象级日期（`candidate_digest_v0_20.date_semantics`）。
   * 当前对象带 evidence/content/stage/tracking/research 五个日期；季节窗口等仍用旧字段。
   */
  dates: {
    evidence_as_of?: string | null;
    content_as_of?: string | null;
    stage_reviewed_at?: string | null;
    tracking_as_of?: string | null;
    research_as_of?: string | null;
    research_days_old?: number | null;
    research_stale?: boolean;
    price_as_of?: string | null;
    data_as_of?: string | null;
    artifact_generated_at?: string | null;
  };
  evidence_ref?: Record<string, string>;
}
interface Section { ids: string[]; note: string }
interface Doc {
  as_of: string; counts: Record<string, number>; group_rule: Record<string, string>;
  data_dates: Record<string, unknown>; cards: Card[];
  /** ★ v0.65：三个入口（取代原 featured 单一 6 条混合精选） */
  sections?: { current_objects?: Section; seasonal_preview?: Section; special_hypotheses?: Section };
  /** ★ v0.65：季节性统计规模（全量 / 当前窗口 / 样本外 / 仅时点资格） */
  seasonal_scale?: Record<string, number | string | null>;
  limitations: string[];
}
const doc = raw as unknown as Doc;

interface TierCriterion {
  pass?: boolean | null;
  value?: unknown;
}
/** 当前候选数据集里的分档依据（THEME_POOL_LIFECYCLE_v0_3，只读展示）。 */
interface TierBasis {
  rule_version?: string | null;
  evaluated_as_of?: string | null;
  criteria?: Record<string, TierCriterion> | null;
  decided_by?: string | null;
  note?: string | null;
}
/** 当前候选数据集里的跟踪字段（只读用于解释分桶；**不修改**）。 */
interface TrackingRecord {
  candidate_id: string;
  tracking_state?: string | null;
  /** ★ 分桶唯一依据：Research 侧已落库的档位（CORE / OBSERVE / null）。 */
  tracking_tier?: string | null;
  tracking_tier_status?: string | null;
  tier_basis?: TierBasis | null;
  tracking_as_of?: string | null;
  tracking_review?: {
    basis?: string | null;
    criteria_result?: Record<string, boolean | null> | null;
    criteria_version?: string | null;
    reviewed_at?: string | null;
    verdict?: string | null;
    approved_at?: string | null;
    approved_by?: string | null;
    approval_basis?: string | null;
  } | null;
}
const trackingById = new Map<string, TrackingRecord>(
  (((trackingRaw as unknown as { candidates?: TrackingRecord[] }).candidates) ?? [])
    .map((t) => [t.candidate_id, t] as const),
);

const GROUP_OF: Record<string, string> = { G1: '优先观察', G2: '结构参照', G3: '结构参照', G4: '探索线索' };
const KIND_LABEL: Record<string, string> = {
  SEASONAL_WINDOW: '季节窗口', SPECIAL_HYPOTHESIS: '专项假设', CURRENT_OBJECT: '当前新题材',
};
const TIME_LABEL: Record<string, string> = {
  PRE_WINDOW: '窗口未到', IN_WINDOW: '窗口内', ALREADY_WARM: '已升温', DATA_STALE: '数据陈旧',
  INSUFFICIENT: '证据不足', WATCH_ONLY: '事件驱动', UNKNOWN: '状态未知', PASSED: '窗口已过', LATER: '窗口较远',
};
const TIME_ORDER = ['PRE_WINDOW', 'IN_WINDOW', 'ALREADY_WARM', 'DATA_STALE', 'INSUFFICIENT',
  'WATCH_ONLY', 'UNKNOWN', 'PASSED', 'LATER',
  // ★ 当前题材的阶段状态（attention_state）也参与「时间位置」
  'THEME_FORMING', 'BROAD_CONFIRMATION', 'EXPANSION', 'COOLING', 'DORMANT'];
const ATTENTION_LABEL: Record<string, string> = {
  THEME_FORMING: '主题形成中', BROAD_CONFIRMATION: '广泛确认', EXPANSION: '扩散阶段',
  COOLING: '降温', DORMANT: '沉寂', UNKNOWN: '未知',
};
const STATUS_LABEL: Record<string, string> = {
  RESEARCHING: '研究中', WATCHING: '观察中', ARCHIVED: '已归档', CANDIDATE: '候选',
};
const EVIDENCE_DIM: Record<string, string> = {
  breadth: '市场广度', information_marginal: '信息边际', narrative: '叙事',
  policy: '政策', industry: '产业', capital: '资金',
};
const EVIDENCE_VAL: Record<string, string> = {
  EMERGING: '初现', PRESENT: '已出现', ABSENT: '缺失', STRONG: '强', WEAK: '弱', UNKNOWN: '未知',
};
const EV_STRENGTH_LABEL: Record<string, string> = { STRONG: '强', MEDIUM: '中', WEAK: '弱' };
const EV_DIRECTION_LABEL: Record<string, string> = {
  SUPPORTIVE: '支持', NEUTRAL: '中性', NEGATIVE: '反向', UNKNOWN: '未标注',
};
const EV_SOURCE_LABEL: Record<string, string> = {
  POLICY: '政策', INDUSTRY: '产业', COMPANY: '公司', MARKET: '市场',
  MACRO: '宏观', CAPITAL: '资金', SENTIMENT: '情绪', OTHER: '其他',
};

/** ★ 统一「时间位置 / 阶段」标签：时间状态优先，其次阶段状态，未知保留原值 */
function timeLabel(tp: string): string {
  return TIME_LABEL[tp] ?? ATTENTION_LABEL[tp] ?? tp;
}

const num = (v: unknown, s = '%') => (typeof v === 'number' ? `${v > 0 ? '+' : ''}${v.toFixed(2)}${s}` : '—');
/**
 * ★★ v0.64：比例（命中率）的显示 —— **0 是有效值**，不能与「缺失」混为一谈。
 *
 * 原实现用 truthy 判断 `h.hit_rate ? … : '—'` → `hit_rate === 0`（真实存在、就是 0%）
 * 被当成缺失显示「—」，把「0% 命中」读成「没有数据」。
 * 判据改为**显式数值判断**：有限数值 → 百分比（含 0%）；其余 → `—`。
 * 不改统计口径与排序逻辑。
 */
export const pctOrDash = (v: unknown): string =>
  typeof v === 'number' && Number.isFinite(v) ? `${Math.round(v * 100)}%` : '—';

const asList = (v: string[] | string | null | undefined): string[] =>
  Array.isArray(v) ? v : (typeof v === 'string' && v.trim() ? [v] : []);

function historyLine(c: Card): string {
  const h = c.history as Record<string, unknown>;
  if (typeof h.n_years === 'number') {
    const oos = h.oos_status === 'REPORTED'
      ? ` · 样本外 ${h.oos_tests} 年命中 ${pctOrDash(h.oos_hit_rate)}`
      : ' · 样本外证据不足';
    return `历史 ${h.n_years} 年 · 中位 ${num(h.median_excess_pct)}${oos}`;
  }
  const refs = h.reference_cases;
  if (Array.isArray(refs) && refs.length) return `历史参照 ${refs.length} 个案例`;
  return '尚无可靠历史参照';
}

function useEscape(onClose: () => void) {
  useEffect(() => {
    const fn = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', fn);
    return () => document.removeEventListener('keydown', fn);
  }, [onClose]);
}

/**
 * ★★ v0.65：缺股**原因**的三分文案。
 *
 * 原来三种情况都显示「没有可核实的成分或历史成分」，读者无法区分
 * 「这个板块本来就没有历史成分数据」与「这个当前主题还没做标的映射」——
 * 后者是研究待办，前者是数据边界，混在一起会让人误判研究进度。
 */
const STOCK_GAP_SHORT: Record<string, string> = {
  NO_HISTORICAL_CONSTITUENTS: '不绑个股：行业板块没有已接入的历史成分数据',
  NO_SECURITY_MAPPING: '尚未建立标的映射：本主题研究正文未点名可核证券',
  HYPOTHESIS_NO_SECURITY_LINK: '不列个股：专项假设未接入个股列表',
};

/** 卡片列表里的一行个股说明（完整说明见详情） */
function stockLine(c: Card): string {
  if (c.kind === 'CURRENT_OBJECT') {
    const rel = c.related_securities;
    const items = rel?.items ?? [];
    if (rel?.status === 'MAPPED' && items.length > 0) {
      return `当前相关标的：${items.map((x) => `${x.name}${x.ticker ? ` ${x.ticker}` : ''}`).join(' · ')}`
        + '（研究正文点名，非历史代表股）';
    }
    return STOCK_GAP_SHORT.NO_SECURITY_MAPPING;
  }
  const stocks = c.representative_stocks ?? [];
  if (stocks.length > 0) {
    return `代表股票：${stocks.slice(0, 4).map((x) => x.name ?? x.series_id).join(' · ')}`
      + `${stocks.length > 4 ? ` 等 ${stocks.length} 只` : ''}`;
  }
  return STOCK_GAP_SHORT[c.stock_gap_reason ?? ''] ?? '未列个股';
}

/* ================= 当前对象分桶（只改展示，不改 tracking_state） ================= */

export type CandidateBucket = 'CORE' | 'OBSERVE' | 'ARCHIVE';

const BUCKET_ORDER: CandidateBucket[] = ['CORE', 'OBSERVE', 'ARCHIVE'];

export const BUCKET_LABEL: Record<CandidateBucket, string> = {
  CORE: 'CORE · 核心跟踪',
  OBSERVE: 'OBSERVE · 观察档',
  ARCHIVE: 'ARCHIVE · 已归档',
};

const BUCKET_NOTE: Record<CandidateBucket, string> = {
  CORE: '五条升档判据全部通过（Research 侧 tracking_tier = CORE）',
  OBSERVE: '跟踪中，五条升档判据未全部通过（tracking_tier = OBSERVE）',
  ARCHIVE: '已退出当前研究对象池（RETIRED），不参与分档，不计入跟踪计数',
};

/**
 * 分桶判定（**展示层**）：
 *   ARCHIVE ← `tracking_state === 'RETIRED'`（事实，不改写）
 *   CORE / OBSERVE ← Research 侧产物 `tracking_tier`（THEME_POOL_LIFECYCLE_v0_3）
 * 产品**不重新判定档位**：只读已落库的 `tracking_tier`，缺失时按跟踪中的默认档展示。
 */
export function bucketOf(card: Card, tracking: TrackingRecord | undefined): CandidateBucket {
  if (tracking?.tracking_state === 'RETIRED') return 'ARCHIVE';
  return tracking?.tracking_tier === 'CORE' ? 'CORE' : 'OBSERVE';
}

const PASS_MARK = (pass: boolean | null | undefined): string => (pass === true ? '✓' : '✗');

const datedText = (v: string | null | undefined): string => (v && v.length > 0 ? v : '—');

/** 五条升档判据（键与 `tier_basis.criteria` 一一对应；只做取值展示）。 */
const TIER_CRITERIA: { key: string; label: string; fmt: (v: unknown) => string }[] = [
  {
    key: 'CORE_strong_evidence_ge_2',
    label: '强证据',
    fmt: (v) => `${typeof v === 'number' ? v : '—'}/≥2`,
  },
  {
    key: 'CORE_board_mapping_ge_1',
    label: '行情映射',
    fmt: (v) => (typeof v === 'string' && v ? v : '—'),
  },
  {
    key: 'CORE_sa_recorded_or_not_applicable',
    label: 'SA',
    fmt: (v) => (typeof v === 'string' && v ? v : '—'),
  },
  {
    key: 'CORE_stage_review_le_60d',
    label: '阶段复审',
    fmt: (v) => `${typeof v === 'number' ? v : '—'} 天≤60`,
  },
  {
    key: 'CORE_no_core_field_unknown',
    label: '核心 UNKNOWN',
    fmt: (v) => {
      const fields = Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];
      return fields.length > 0 ? fields.join(' / ') : '无';
    },
  },
];

/**
 * 每行的分桶理由：**五条升档判据的实际结果**（取值 + 通过 / 未通过）。
 *
 * 不再用阶段名代替档位理由；这里只读 `tier_basis`，不做任何重新判定。
 */
export function bucketReasonOf(card: Card, tracking: TrackingRecord | undefined, bucket: CandidateBucket): string {
  const basis = tracking?.tier_basis;
  const crit = basis?.criteria;
  if (!crit) {
    return '五条升档判据：Research 侧未提供 tier_basis，展示层不自行推定档位。';
  }
  const parts = TIER_CRITERIA.map(({ key, label, fmt }) => {
    const c = crit[key];
    return `${label} ${fmt(c?.value)} ${PASS_MARK(c?.pass)}`;
  });
  const stamp = [basis?.rule_version, basis?.evaluated_as_of].filter(Boolean).join(' · ');
  const head = `五条升档判据：${parts.join(' · ')}${stamp ? `（${stamp}）` : ''}`;

  if (bucket === 'ARCHIVE') {
    const approved = tracking?.tracking_review?.approved_at;
    return `${head} → 已人工批准 RETIRED${approved ? `（${approved}）` : ''}，不参与分档（ARCHIVE）；tracking_state 不变。`;
  }
  if (bucket === 'CORE') {
    return `${head} → 五条全部通过 → CORE。`;
  }
  return `${head} → 未全部通过 → OBSERVE（仍跟踪，不退出）。`;
}

/* ================= 当前对象行 ================= */

export function CurrentObjectRow({
  c,
  index,
  tracking,
  onPick,
}: {
  c: Card;
  index: number;
  tracking?: TrackingRecord;
  onPick: (c: Card) => void;
}) {
  const bucket = bucketOf(c, tracking);
  const d = c.dates;
  const ev = c.evidence ?? [];
  const withUrl = ev.filter((e) => (e.source_url ?? '').length > 0).length;
  const withoutUrl = ev.length - withUrl;
  const mapped = c.related_securities?.status === 'MAPPED';

  return (
    <li className="cand-row" data-candidate={c.id} data-group={c.group}
        data-time={c.time_position} data-kind={c.kind} data-bucket={bucket}>
      <button type="button" className="cand-row-btn" onClick={() => onPick(c)}>
        <span className="cr-line1">
          <span className="ccs-idx">{String(index).padStart(2, '0')}</span>
          <strong>{c.title}</strong>
          <span className="cr-chip">{timeLabel(c.time_position)}</span>
          <span className="cr-chip">{mapped ? '有标的映射' : '无标的映射'}</span>
          {bucket === 'ARCHIVE' && <span className="cr-stale">已退出跟踪</span>}
          {d.research_stale && <span className="cr-stale">研究记录较旧</span>}
        </span>

        {/* ★ 对象级三日期：不得用数据集全局 as_of 覆盖 */}
        <span className="cr-line3" data-object-dates="1">
          证据截至 <code>{datedText(d.evidence_as_of)}</code>
          {' · '}阶段复审 <code>{datedText(d.stage_reviewed_at)}</code>
          {' · '}行情跟踪{' '}
          {d.tracking_as_of
            ? <code>{d.tracking_as_of}</code>
            : <em className="cand-no-map">无行情映射</em>}
          {d.research_stale && (
            <span className="cr-stale">
              研究记录较旧
              {typeof d.research_days_old === 'number' ? `（比行情基准早 ${d.research_days_old} 天）` : ''}
            </span>
          )}
        </span>

        <span className="cr-line4 cand-bucket-why" data-bucket-why="1">
          分桶理由：{bucketReasonOf(c, tracking, bucket)}
        </span>

        <span className="cr-line5" data-evidence-meta="1">
          证据 {ev.length} 条 · 有链接 {withUrl} · 仅标题 {withoutUrl}
          <span className="cand-note">（展开查看逐条来源）</span>
        </span>
      </button>
    </li>
  );
}

/* ================= 当前对象详情 ================= */

/** ★ 当前研究主题的「当前相关标的」区块（带出处；不是历史代表股） */
function RelatedSecuritiesBlock({ rel }: { rel: RelatedSecurities }) {
  if (rel.status === 'MAPPED') {
    return (
      <section className="cd-sec" data-related-securities="MAPPED">
        <h4>{rel.label ?? '当前相关标的'}</h4>
        <ul className="cd-secs">
          {(rel.items ?? []).map((x) => (
            <li key={x.security_id} data-mapping-type={x.mapping_type ?? 'UNKNOWN'}>
              <strong>{x.name}</strong>
              {x.ticker ? <code> {x.ticker}</code> : null}
              <span className="cd-sec-basis">
                {x.mapping_type_label ?? x.basis ?? '研究正文点名'}
                {x.basis ? ` · ${x.basis}` : ''}
                {x.evidence_id ? `（${x.evidence_id}）` : ''}
              </span>
              {x.confidence?.grade ? (
                <span className="cd-sec-basis"> 置信 {x.confidence.grade} · {x.review_status ?? 'PROVISIONAL'}</span>
              ) : null}
              {x.quote ? <p className="cd-sec-quote">原文：…{x.quote}…</p> : null}
            </li>
          ))}
        </ul>
        <p className="cd-gap"><RichText text={rel.nature ?? ''} /></p>
        {rel.basis_rule ? <p className="cd-gap">{rel.basis_rule}</p> : null}
        {rel.review_note ? <p className="cd-gap">{rel.review_note}</p> : null}
      </section>
    );
  }
  return (
    <section className="cd-sec" data-related-securities="NOT_MAPPED">
      <h4>{rel.label ?? '当前相关标的'}</h4>
      {rel.reason_code ? <p className="cd-gap">原因码：<code>{rel.reason_code}</code></p> : null}
      <p className="cd-gap">尚未建立映射：{rel.reason ?? '本主题还没有可核验的标的映射'}</p>
      {rel.what_is_needed ? <p className="cd-gap">下一步：{rel.what_is_needed}</p> : null}
    </section>
  );
}

/**
 * 证据台账（当前对象）。
 *
 * ★ URL 为空的历史证据**只显示标题**，不生成 `href=""` / `javascript:` 之类的死链；
 *   同时给出「无公开链接」说明，避免把「没链接」读成「没有来源」。
 */
function EvidenceLedger({ evidence }: { evidence: CardEvidence[] }) {
  const withUrl = evidence.filter((e) => (e.source_url ?? '').length > 0).length;
  const withoutUrl = evidence.length - withUrl;

  return (
    <section className="cd-sec" data-evidence-ledger="1">
      <h4>
        证据台账（{evidence.length} 条 · 有链接 {withUrl} · 仅有标题 {withoutUrl}）
      </h4>
      <p className="cd-gap">
        只渲染 `source_title` 与 `source_url`；URL 为空的历史证据只显示标题，
        <strong>不生成死链</strong>。
      </p>
      <ul className="cd-evidence">
        {evidence.map((e, i) => (
          <li key={e.evidence_id ?? `${i}`} data-evidence-id={e.evidence_id ?? undefined}
              data-evidence-no-url={(e.source_url ?? '').length === 0 ? '1' : undefined}>
            <span className="cd-ev-date">{e.source_date ?? e.event_date ?? '日期未知'}</span>
            <span className="cd-ev-type">{EV_SOURCE_LABEL[e.source_type ?? ''] ?? (e.source_type ?? '其他')}</span>
            <span className="cd-ev-str">{EV_STRENGTH_LABEL[e.evidence_strength ?? ''] ?? (e.evidence_strength ?? '—')}</span>
            <span className="cd-ev-dir">{EV_DIRECTION_LABEL[e.direction ?? 'UNKNOWN'] ?? (e.direction ?? '未标注')}</span>
            {e.source_url ? (
              <a
                className="cd-ev-link"
                data-evidence-link="1"
                href={e.source_url}
                target="_blank"
                rel="noopener noreferrer"
              >
                {e.source_title ?? e.source_url}
              </a>
            ) : (
              <span className="cd-ev-title" data-evidence-title="1">
                {e.source_title ?? '未标注来源标题'}
                <em className="cd-ev-nolink">（无公开链接）</em>
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Detail({ c, onClose }: { c: Card; onClose: () => void }) {
  useEscape(onClose);
  const h = c.history as Record<string, unknown>;
  const wb = c.watchboard ?? {};
  const years = (h.years as string[] | undefined) ?? [];
  const per = (h.per_year as { year: string; excess_pct: number }[] | undefined) ?? [];
  const pw = wb.phase_window;
  const pe = wb.phase_evidence ?? {};
  const refs = wb.reference_cases ?? [];
  const unc = asList(wb.uncertainty_notes);
  const conflicts = asList(wb.conflict_notes);
  const questions = asList(wb.research_questions);
  const d = c.dates;
  const isCurrent = c.kind === 'CURRENT_OBJECT';

  return (
    <div className="cd-backdrop" onClick={onClose} role="presentation">
      <aside className="cd-panel" role="dialog" aria-modal="true" aria-label={`${c.title} 详情`}
             onClick={(e) => e.stopPropagation()} data-candidate-detail={c.id}>
        <header className="cd-head">
          <div>
            <h3>{c.title}</h3>
            <p className="cd-sub">
              {KIND_LABEL[c.kind] ?? c.kind}{c.subtitle ? ` · ${c.subtitle}` : ''} ·
              {timeLabel(c.time_position)} · {GROUP_OF[c.group]}
            </p>
          </div>
          <button type="button" className="cd-close" onClick={onClose} aria-label="关闭详情">✕</button>
        </header>

        <section className="cd-sec">
          <h4>当前判断依据</h4>
          {c.why_now && <p><RichText text={c.why_now} /></p>}
          {c.trigger?.items?.length ? (
            <ul>{c.trigger.items.map((t, i) => <li key={i}>{t.category} · <RichText text={t.note ?? ''} /></li>)}</ul>
          ) : <p className="cd-gap">未记录结构化触发（日历窗口或研究假设，不是已发生事实）。</p>}
          <p className="cd-kv">
            阶段：{ATTENTION_LABEL[wb.attention_state ?? ''] ?? (wb.attention_state ?? '未知')}
            {wb.candidate_status ? ` · 状态：${STATUS_LABEL[wb.candidate_status] ?? wb.candidate_status}` : ''}
            {wb.phase_window
              ? ` · 阶段窗口：${pw?.start ?? '起点未知'} → ${pw?.end ?? '进行中（未定结束）'}`
              : ''}
          </p>
          {Object.keys(pe).length > 0 && (
            <ul className="cd-dims">
              {Object.entries(pe).map(([k, v]) => (
                <li key={k}>{EVIDENCE_DIM[k] ?? k}：{EVIDENCE_VAL[v] ?? v}</li>
              ))}
            </ul>
          )}
          {asList(wb.narrative_types).length > 0 && (
            <p className="cd-gap">叙事类型：{asList(wb.narrative_types).join(' · ')}</p>
          )}
        </section>

        {/* ★ 证据台账：source_title + source_url 可点；URL 为空只显示标题 */}
        {isCurrent && <EvidenceLedger evidence={c.evidence ?? []} />}

        {/* ★★ v0.65：个股区按**原因**分开展示 ——
            当前主题用「当前相关标的」（带出处），季节窗口/专项假设用各自的原因说明。 */}
        {isCurrent && c.related_securities ? (
          <RelatedSecuritiesBlock rel={c.related_securities} />
        ) : (
          <section className="cd-sec" data-stock-gap={c.stock_gap_reason ?? 'NONE'}>
            <h4>代表股票</h4>
            <p className="cd-gap">
              {STOCK_GAP_SHORT[c.stock_gap_reason ?? ''] ?? '未列个股'}
            </p>
            {(c.representative_stocks ?? []).length > 0 && (
              <ul className="cd-secs">
                {(c.representative_stocks ?? []).map((s) => (
                  <li key={s.series_id}>
                    <strong>{s.name ?? s.series_id}</strong>
                    {s.years ? <span className="cd-sec-basis"> {s.years} 年</span> : null}
                    <span className="cd-sec-basis"> 中位超额 {num(s.median_excess_pct)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        <section className="cd-sec">
          <h4>历史结构与验证</h4>
          {typeof h.n_years === 'number' ? (
            <>
              <p>样本 {h.n_years} 年（{years.length ? `${years[0]}–${years[years.length - 1]}` : '—'}）
                · 中位超额 {num(h.median_excess_pct)} · 命中 {pctOrDash(h.hit_rate)}</p>
              <p>样本外：{h.oos_status === 'REPORTED'
                ? `${h.oos_tests} 个检验年 · 命中 ${pctOrDash(h.oos_hit_rate)} · 中位 ${num(h.oos_median_excess_pct)}`
                : '证据不足，不作结论'}</p>
              {per.length > 0 && (
                <p className="cd-per">逐年：{per.map((x) => `${x.year} ${x.excess_pct > 0 ? '+' : ''}${x.excess_pct}%`).join(' · ')}</p>
              )}
            </>
          ) : (
            <p>{(h.reference_cases as unknown[] | undefined)?.length
              ? `历史参照 ${(h.reference_cases as unknown[]).length} 个案例（见下方「历史案例」）`
              : '暂无可靠历史参照 —— 该方向属当前事实驱动，历史证据不足。'}</p>
          )}
          {refs.length > 0 && (
            <>
              <h4 className="cd-h4-sub">历史案例</h4>
              <ul>{refs.map((r, i) => (
                <li key={i}><code>{r.campaign_id ?? '未知案例'}</code>
                  {r.note ? <> · <RichText text={r.note} /></> : null}</li>))}
              </ul>
              <p className="cd-gap">案例 ID 可在「历史机会地图 → 历史题材/事件」中按对象检索。</p>
            </>
          )}
          {c.evidence_ref?.artifact && (
            <p className="cd-gap">证据文件：{c.evidence_ref.artifact}
              {c.evidence_ref.pattern_id ? ` · ${c.evidence_ref.pattern_id}` : ''}</p>
          )}
        </section>

        <section className="cd-sec">
          <h4>代表股票</h4>
          {(c.representative_stocks ?? []).length ? (
            <>
              <ul>{(c.representative_stocks ?? []).map((s) => (
                <li key={s.series_id}>{s.name ?? s.series_id}（{s.series_id}）· 该月中位超额 {num(s.median_excess_pct)}
                  {s.years ? ` · ${s.years} 年` : ''}</li>))}
              </ul>
              <p className="cd-gap">★ 当前成分回溯，非当年成分；不代表当年龙头。</p>
            </>
          ) : <p className="cd-gap">无个股映射：{c.gap ?? '该方向没有可核实的成分或历史成分。'}</p>}
        </section>

        <section className="cd-sec">
          <h4>下一步观察 / 降低关注</h4>
          {c.watch_next ? <p>接下来看：<RichText text={c.watch_next} /></p> : <p className="cd-gap">未记录。</p>}
          {c.invalidate_if ? <p>降低关注：<RichText text={c.invalidate_if} /></p> : null}
          {questions.length > 0 && (
            <ul>{questions.slice(0, 3).map((q, i) => <li key={i}>研究问题：{q}</li>)}</ul>
          )}
        </section>

        {conflicts.length > 0 && (
          <section className="cd-sec">
            <h4>冲突与未决</h4>
            <ul>{conflicts.map((t, i) => <li key={i}><RichText text={t} /></li>)}</ul>
          </section>
        )}

        <section className="cd-sec" data-object-dates-detail="1">
          <h4>数据日期与限制</h4>
          {isCurrent ? (
            <>
              {/* ★ 对象级 vintage：不使用数据集全局 as_of 覆盖 */}
              <p>
                证据截至 <code>{datedText(d.evidence_as_of)}</code>
                {' · '}阶段复审 <code>{datedText(d.stage_reviewed_at)}</code>
                {' · '}行情跟踪{' '}
                {d.tracking_as_of ? <code>{d.tracking_as_of}</code> : <em className="cand-no-map">无行情映射</em>}
              </p>
              <p>
                内容截至 <code>{datedText(d.content_as_of)}</code>
                {' · '}研究记录 <code>{datedText(d.research_as_of)}</code>
                {d.research_stale
                  ? `（比行情基准早 ${d.research_days_old ?? '—'} 天，当前状态待确认）`
                  : '（与行情基准日一致）'}
                {' · '}数据集基准日 <code>{doc.as_of}</code>
                <span className="cd-gap">（仅数据集级说明，不替代本对象日期）</span>
              </p>
            </>
          ) : (
            <p>
              统计截至 {d.data_as_of ?? d.price_as_of ?? '—'}（模式统计，无研究对象记录日）·{' '}
              行情 {d.price_as_of ?? '—'}
              {d.artifact_generated_at ? ` · 产物生成 ${d.artifact_generated_at}` : ''}
            </p>
          )}
          {unc.length > 0 && (
            <>
              <h4 className="cd-h4-sub">不确定项</h4>
              <ul>{unc.slice(0, 6).map((t, i) => <li key={i}><RichText text={t} /></li>)}</ul>
            </>
          )}
          {wb.source_summary ? <p className="cd-gap"><RichText text={wb.source_summary} /></p> : null}
          <p className="cd-gap"><RichText text={doc.limitations[0]} /></p>
        </section>
      </aside>
    </div>
  );
}

function FullList({ cards, onPick, onClose }: { cards: Card[]; onPick: (c: Card) => void; onClose: () => void }) {
  useEscape(onClose);
  const [q, setQ] = useState('');
  const [month, setMonth] = useState('all');
  const [kind, setKind] = useState('all');
  const [time, setTime] = useState('all');
  const months = useMemo(() => {
    const s = new Set<string>();
    cards.forEach((c) => { const m = /·\s*(\d+)\s*月/.exec(c.title); if (m) s.add(m[1]); });
    return [...s].sort((a, b) => Number(a) - Number(b));
  }, [cards]);
  const times = useMemo(() => {
    const present = new Set(cards.map((c) => c.time_position));
    const known = TIME_ORDER.filter((t) => present.has(t));
    const unknown = [...present].filter((t) => !TIME_ORDER.includes(t)).sort();
    return [...known, ...unknown];   // ★ 未知新状态保留原值，不被静默过滤
  }, [cards]);
  const list = useMemo(() => cards.filter((c) => {
    if (q && !c.title.includes(q)) return false;
    if (kind !== 'all' && c.kind !== kind) return false;
    if (time !== 'all' && c.time_position !== time) return false;
    if (month !== 'all') {
      const m = /·\s*(\d+)\s*月/.exec(c.title);
      if (!m || m[1] !== month) return false;
    }
    return true;
  }), [cards, q, kind, time, month]);

  return (
    <div className="cd-backdrop" onClick={onClose} role="presentation">
      <aside className="cd-panel cd-panel-wide" role="dialog" aria-modal="true" aria-label="全部候选"
             onClick={(e) => e.stopPropagation()}>
        <header className="cd-head">
          <div><h3>全部候选（{list.length}/{cards.length}）</h3>
            <p className="cd-sub">筛选：月份 / 类型 / 时间位置 / 名称搜索（选项随产物动态生成）</p></div>
          <button type="button" className="cd-close" onClick={onClose} aria-label="关闭">✕</button>
        </header>
        <div className="cd-filters">
          <input aria-label="搜索候选名称" placeholder="搜索名称…" value={q} onChange={(e) => setQ(e.target.value)} />
          <select aria-label="月份" value={month} onChange={(e) => setMonth(e.target.value)}>
            <option value="all">全部月份</option>
            {months.map((m) => <option key={m} value={m}>{m} 月</option>)}
          </select>
          <select aria-label="类型" value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="all">全部类型</option>
            <option value="SEASONAL_WINDOW">季节窗口</option>
            <option value="CURRENT_OBJECT">当前新题材</option>
            <option value="SPECIAL_HYPOTHESIS">专项假设</option>
          </select>
          <select aria-label="时间位置" value={time} onChange={(e) => setTime(e.target.value)}>
            <option value="all">全部时机</option>
            {times.map((t) => <option key={t} value={t}>{timeLabel(t)}</option>)}
          </select>
        </div>
        <ul className="cd-full-list">
          {list.slice(0, 400).map((c) => (
            <li key={c.id}>
              <button type="button" onClick={() => onPick(c)}>
                <span className="cd-fl-title">{c.title}</span>
                <span className="cd-fl-meta">{KIND_LABEL[c.kind] ?? c.kind} · {timeLabel(c.time_position)} · {GROUP_OF[c.group]}</span>
                <span className="cd-fl-hist">{historyLine(c)}</span>
              </button>
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}

/** 一段候选列表（季节窗口 / 专项假设共用同一行样式） */
function CardRow({ c, onPick }: { c: Card; onPick: (c: Card) => void }) {
  return (
    <li className="cand-row" data-candidate={c.id} data-group={c.group}
        data-time={c.time_position} data-kind={c.kind}>
      <button type="button" className="cand-row-btn" onClick={() => onPick(c)}>
        <span className="cr-line1">
          <strong>{c.title}</strong>
          <span className="cr-chip">{KIND_LABEL[c.kind] ?? c.kind}</span>
          <span className={`cr-time t-${c.time_position.toLowerCase()}`}>{timeLabel(c.time_position)}</span>
          <span className="cr-group">{GROUP_OF[c.group]}</span>
          {c.dates.research_stale && <span className="cr-stale">研究记录较旧</span>}
        </span>
        <span className="cr-line2"><RichText text={c.why_now ?? ''} /></span>
        <span className="cr-line3">{historyLine(c)}</span>
        <span className="cr-line4" data-stock-line="1">{stockLine(c)}</span>
      </button>
    </li>
  );
}

export function CurrentCandidatesSection() {
  const [detail, setDetail] = useState<Card | null>(null);
  const [all, setAll] = useState(false);
  const byId = useMemo(() => new Map(doc.cards.map((c) => [c.id, c])), []);
  const pick = (ids: string[] | undefined) =>
    (ids ?? []).map((id) => byId.get(id)).filter((c): c is Card => Boolean(c));
  // ★ 兼容旧产物：没有 `sections` 时按 kind 回退（当前主题仍然全部展示，不再只给 1 条）
  const fallback = (kind: string) => doc.cards.filter((c) => c.kind === kind).map((c) => c.id);
  const curObjects = pick(doc.sections?.current_objects?.ids ?? fallback('CURRENT_OBJECT'));
  const seasonal = pick(doc.sections?.seasonal_preview?.ids
    ?? doc.cards.filter((c) => c.kind === 'SEASONAL_WINDOW').slice(0, 6).map((c) => c.id));
  const hypotheses = pick(doc.sections?.special_hypotheses?.ids ?? fallback('SPECIAL_HYPOTHESIS'));
  const dd = doc.data_dates as Record<string, unknown>;
  const snap = dd.snapshot_latest_canonical as { snapshot_date?: string } | null;
  const scale = doc.seasonal_scale ?? {};
  const seasonalTotal = Number(scale.current_windows ?? 0);

  // 分桶（展示层）：ARCHIVE 不计入跟踪计数
  const bucketed = BUCKET_ORDER.map((bucket) => ({
    bucket,
    items: curObjects.filter((c) => bucketOf(c, trackingById.get(c.id)) === bucket),
  }));
  const trackedCount = curObjects.filter((c) => bucketOf(c, trackingById.get(c.id)) !== 'ARCHIVE').length;
  const archivedCount = curObjects.length - trackedCount;
  const countOfBucket = (b: CandidateBucket) => bucketed.find((x) => x.bucket === b)?.items.length ?? 0;

  return (
    <section className="cand" aria-label="当前候选前瞻" data-candidates-as-of={doc.as_of}>
      <div className="cand-head-row">
        <h2 className="cand-h2">当前候选前瞻</h2>
        <span className="cand-meta" data-dates="1">
          数据集基准日 <code>{doc.as_of}</code>
          <span className="cand-note">（只作数据集级说明，不替代对象级日期）</span>
          {' · '}当前研究对象记录于 <code>{String(dd.research_candidates_as_of ?? '—')}</code>
          {' · '}最新已签发快照 <code>{snap?.snapshot_date ?? '—'}</code>
        </span>
      </div>
      <p className="cand-lead">
        这里有三类<strong>互不替代</strong>的研究入口：<strong>当前研究主题</strong>（人正在研究什么）、
        <strong>季节性统计窗口</strong>（历史月度收益模式的当前/下月窗口）、
        <strong>专项假设的历史检验</strong>（人工预设假设）。分组是研究浏览顺序，
        <strong>不是</strong>概率、胜率或收益预测。
      </p>

      {/* ---------- ① 当前研究主题：全部展示 + 跟踪状态分桶 ---------- */}
      <h3 className="cand-sec-h3" data-cand-section="current_objects">
        一、当前研究主题（{curObjects.length}）
      </h3>
      <p className="cand-sec-note">
        <RichText text={doc.sections?.current_objects?.note
          ?? '当前研究主题：独立入口、全部展示；不适用 5/10/20 交易日结算。'} />
      </p>

      <p className="cand-bucket-legend" data-bucket-legend="1">
        分桶读 Research 侧已落库的 <strong>tracking_tier</strong>（CORE / OBSERVE）；
        <strong>RETIRED</strong> 归入 ARCHIVE、不参与分档。
        每行理由列出五条升档判据的实际结果：≥2 条强证据 · ≥1 条行情映射 ·
        有 SA 或书面不适用 · 阶段复审 ≤60 天 · 无核心 UNKNOWN。
        <strong>不是</strong>收益排序、<strong>不是</strong>推荐、<strong>不是</strong>概率。
        C1 / C2 / C3 仍是 Research 侧记录的退出判据（C1 峰值回撤 ≤ −40% · C2 60 日超额 ≤ −15pp ·
        C3 本轮无 T1 新证据），<strong>三条同时触发</strong>才退出跟踪；本页<strong>不修改</strong>阈值、判定与 `tracking_state`。
      </p>

      <div className="cand-buckets" data-candidate-buckets="1">
        {bucketed.map(({ bucket, items }) => (
          items.length > 0 && (
            <section key={bucket} className={`cand-bucket b-${bucket.toLowerCase()}`} data-bucket={bucket}
                     data-bucket-count={items.length}>
              <h4 className="cand-bucket-h">
                {BUCKET_LABEL[bucket]}（{items.length}）
                <span className="cand-bucket-note">{BUCKET_NOTE[bucket]}</span>
              </h4>
              <ol className="cand-rows" data-rows={`object_${bucket.toLowerCase()}`}>
                {items.map((c, i) => (
                  <CurrentObjectRow
                    key={c.id}
                    c={c}
                    index={i + 1}
                    tracking={trackingById.get(c.id)}
                    onPick={setDetail}
                  />
                ))}
              </ol>
            </section>
          )
        ))}
      </div>

      <p className="cand-track-count" data-tracking-count="1">
        跟踪中 <strong>{trackedCount}</strong> 个（CORE {countOfBucket('CORE')} · OBSERVE {countOfBucket('OBSERVE')}）
        {' · '}已归档 <strong>{archivedCount}</strong> 个<strong>（不计入跟踪）</strong>
        {' · '}当前对象共 {curObjects.length} 个
      </p>

      {/* ---------- ② 季节性统计窗口：预览 + 全量规模 ---------- */}
      <h3 className="cand-sec-h3" data-cand-section="seasonal_preview">
        二、季节性统计窗口 · 预览（{seasonal.length} / {seasonalTotal || '—'}）
      </h3>
      <p className="cand-sec-note">
        <RichText text={doc.sections?.seasonal_preview?.note
          ?? '季节性统计窗口：这里只是预览，全量见「查看全部」。'} />
      </p>
      {seasonalTotal > 0 && (
        <p className="cand-scale" data-seasonal-scale="1">
          全量模式 <strong>{String(scale.patterns_total ?? '—')}</strong> 条
          （STRICT {String(scale.patterns_strict ?? '—')} / 探索 {String(scale.patterns_exploratory ?? '—')}）
          · 当前或下月窗口 <strong>{String(scale.current_windows ?? '—')}</strong>
          · 样本外可报告 <strong>{String(scale.oos_reportable ?? '—')}</strong>
          · 仅时点资格 <strong>{String(scale.pit_only ?? '—')}</strong>
          <span className="cand-note">（四个数互不替代；结算结果见候选账本，不在此处）</span>
        </p>
      )}
      <ol className="cand-rows" data-rows="seasonal_preview">
        {seasonal.map((c) => <CardRow key={c.id} c={c} onPick={setDetail} />)}
      </ol>

      {/* ---------- ③ 专项假设：人工预设，不是通用挖掘器 ---------- */}
      <h3 className="cand-sec-h3" data-cand-section="special_hypotheses">
        三、专项假设的历史检验（{hypotheses.length}）
      </h3>
      <p className="cand-sec-note">
        <RichText text={doc.sections?.special_hypotheses?.note
          ?? '专项假设的历史检验：人工预设假设，不是通用主题挖掘器。'} />
      </p>
      <ol className="cand-rows" data-rows="special_hypotheses">
        {hypotheses.map((c) => <CardRow key={c.id} c={c} onPick={setDetail} />)}
      </ol>

      <div className="cand-actions">
        <button type="button" className="cand-all" onClick={() => setAll(true)} data-show-all="1">
          查看全部（{doc.cards.length}）
        </button>
        <span className="cand-note">
          共 {doc.cards.length} 条 · 优先观察 {doc.counts.G1} · 结构参照 {doc.counts.G2 + doc.counts.G3}
          {' '}· 探索线索 {doc.counts.G4}
        </span>
      </div>

      {detail && <Detail c={detail} onClose={() => setDetail(null)} />}
      {all && <FullList cards={doc.cards} onPick={(c) => { setAll(false); setDetail(c); }} onClose={() => setAll(false)} />}
    </section>
  );
}
