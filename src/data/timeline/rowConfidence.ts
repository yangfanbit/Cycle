/**
 * rowConfidence.ts —— Research Stage B「行级可信度」的只读产品适配层。
 *
 * ## 数据来源（版本化 · 只读 · 懒加载）
 * 6 个派生文件已通过 `research/governance/publish.py` 正式登记到事件账本
 * （`research/artifacts/row_confidence_<name>/<sha256>.json`），产品**只经访问层**
 * `src/data/artifacts.generated.ts` 的 `loadRowConfidence*` 动态 import。
 *
 * ## 硬约束（contracts/row_confidence_contract_v0_1.json · AGENTS.md §3.1 / §5）
 * - **不重算**：只解码 / 查找 / 展示 Research 已给出的行级字段与枚举文案。
 * - **无行级数据 → UNKNOWN + missing_reason**：禁止用产物级 n 或手写 trust_label 冒充行级可信度。
 * - **comparableYears 不是分母**：任何窗口/行级 `n` 不得取自 `ThemeAnnualRow.comparableYears`。
 * - **不产生 score / 排名 / 胜负 / 概率点估计**：本层只展示计数与区间原样字段。
 * - **UNKNOWN 不隐藏**：缺失字段逐条展示（payload_gaps / unknown_fields / missing_reason）。
 * - **按需动态加载**：派生文件不进入首屏静态 bundle（candidate_digest 仅 7 行，按需加载）。
 */

import { useEffect, useState } from 'react';
import {
  loadRowConfidenceCandidateDigest,
  loadRowConfidenceEarlyObservation,
  loadRowConfidenceKlineConfirmation,
  loadRowConfidencePatternDiscovery,
  loadRowConfidenceStructuralAnalogy,
  loadRowConfidenceThemeWindow,
  loadRowConfidenceTimelineExport,
} from '../artifacts.generated';

export type RowConfidenceArtifactId =
  | 'timeline_export'
  | 'kline_confirmation'
  | 'structural_analogy_explanations'
  | 'pattern_discovery_summary'
  | 'early_observation'
  | 'candidate_digest'
  | 'theme_window';

export type ConfidenceStatus = 'COMPLETE' | 'PARTIAL' | 'UNKNOWN';

export interface RowMissingField {
  field?: string;
  reason?: string;
  where?: string;
  id?: string;
}

export interface RowNonDenominatorCount {
  field?: string;
  value?: number | null;
  role?: string;
  note?: string;
}

export interface RowConfidenceRow {
  artifact_id: string;
  row_key: Record<string, unknown>;
  label: string;
  sha256: string;
  layer: string;
  verification: string;
  n: number | null;
  comparable_n: number | null;
  denominator_definition: string | null;
  denominator_status: string;
  exclusions: RowMissingField[] | null;
  uncertainty: unknown;
  non_denominator_counts: RowNonDenominatorCount[];
  vintage_id: string | null;
  vintage_state: string;
  reproducibility: string;
  confidence_status: ConfidenceStatus;
  missing_reason: string | null;
  unknown_fields: RowMissingField[];
  payload_gaps: RowMissingField[];
  conclusion: Record<string, unknown> | null;
  source_ref: string;
}

export interface RowConfidenceDoc {
  artifact_id: string;
  label: string;
  sha256: string;
  data_vintage?: Record<string, unknown>;
  coverage?: Record<string, unknown>;
  rows: RowConfidenceRow[];
}

/* ================= 枚举 → 中文（契约 display_mapping 原样映射） ================= */

export const VINTAGE_STATE_LABEL: Record<string, string> = {
  LOST_IRREPRODUCIBLE: '旧口径冻结 · 不可逐字节复算',
  AVAILABLE: '数据 vintage 可用',
  FROZEN_VINTAGE_LOST: '旧口径冻结 · 不可逐字节复算',
  FROZEN_VINTAGE_LOST_INDIRECT: '旧口径冻结（间接派生）· 未重算',
  FROZEN_VINTAGE_LOST_EVIDENCED: '旧口径冻结（有证据链）· 不可逐字节复算',
  NO_MARKET_DATA_DEPENDENCY: '无行情数据 vintage 依赖（基于可见字段保守判定）',
  REPRODUCIBLE_MARKET_DATA_SNAPSHOT: '行情来自独立 market_data.db 便携快照（非 history_scan）· 可逐字节复算',
  UNKNOWN: '未登记 vintage',
};

export const CONFIDENCE_STATUS_LABEL: Record<ConfidenceStatus, string> = {
  COMPLETE: '证据完整',
  PARTIAL: '部分证据缺失',
  UNKNOWN: 'UNKNOWN（不知道）',
};

export const DENOMINATOR_STATUS_LABEL: Record<string, string> = {
  EXPLICIT_IN_PAYLOAD: 'payload 直接给出',
  DERIVED_FROM_PAYLOAD_FIELDS: '由 payload 字段按规则派生',
  NOT_APPLICABLE: '不适用（单对象 / 工具不适用）',
  NOT_APPLICABLE_NON_SAMPLING: '不适用（当前研究对象不是统计样本，没有分母）',
  UNKNOWN: '未知（UNKNOWN）',
};

/** 已丢失历史数据版本（契约要求明说「无法复现」） */
export function isFrozenLost(vintageState: string | null | undefined): boolean {
  return (
    vintageState === 'FROZEN_VINTAGE_LOST' ||
    vintageState === 'FROZEN_VINTAGE_LOST_INDIRECT' ||
    vintageState === 'FROZEN_VINTAGE_LOST_EVIDENCED' ||
    vintageState === 'LOST_IRREPRODUCIBLE'
  );
}

export function vintageStateLabel(vintageState: string | null | undefined): string {
  if (!vintageState) return VINTAGE_STATE_LABEL.UNKNOWN;
  return VINTAGE_STATE_LABEL[vintageState] ?? `未登记 vintage（${vintageState}）`;
}

/** 契约要求的冻结文案：FROZEN_VINTAGE_LOST 逐字；间接派生加注「（间接派生）」但仍包含原句。 */
export function frozenVintageMessage(vintageState: string | null | undefined): string | null {
  if (!isFrozenLost(vintageState)) return null;
  if (vintageState === 'FROZEN_VINTAGE_LOST_INDIRECT') {
    return '本行数据来自已丢失的历史数据版本，无法复现（间接派生）。';
  }
  return '本行数据来自已丢失的历史数据版本，无法复现。';
}

/** 结论卡所属产物 candidate_digest 的**产物级** vintage 绑定（不冒充行级可信度）。 */
export const CANDIDATE_DIGEST_ARTIFACT_VINTAGE = {
  vintageId: 'HS-LEGACY-2026-12-03',
  vintageState: 'FROZEN_VINTAGE_LOST_INDIRECT',
} as const;

/* ================= 缺失信息 → 可读文案 ================= */

export function formatMissingField(m: RowMissingField): string {
  if (m.field) {
    return `${m.field}${m.reason ? `（${m.reason}）` : ''}${m.where ? ` · ${m.where}` : ''}`;
  }
  if (m.id) return `${m.id}${m.reason ? `（${m.reason}）` : ''}`;
  return '未标注缺失项';
}

export function missingFieldsOf(row: RowConfidenceRow): string[] {
  const out: string[] = [];
  for (const m of row.payload_gaps ?? []) out.push(formatMissingField(m));
  for (const m of row.unknown_fields ?? []) out.push(`字段 ${formatMissingField(m)}`);
  return out;
}

/** 不可比较观察数：仅当 n 与 comparable_n 都有值时可算 n - comparable_n；否则 UNKNOWN（null）。 */
export function nonComparableCount(row: Pick<RowConfidenceRow, 'n' | 'comparable_n'>): number | null {
  if (typeof row.n !== 'number' || typeof row.comparable_n !== 'number') return null;
  return Math.max(row.n - row.comparable_n, 0);
}

/** 排除项展示：null = 未提供（UNKNOWN），[] = 无排除，非空 = 逐条列出。 */
export function exclusionsLabel(row: Pick<RowConfidenceRow, 'exclusions'>): string {
  if (row.exclusions === null || row.exclusions === undefined) return 'UNKNOWN（payload 未提供排除项清单）';
  if (row.exclusions.length === 0) return '无';
  return row.exclusions.map(formatMissingField).join('、');
}

/* ================= 懒加载 + 缓存 ================= */

type Loader = () => Promise<unknown>;

const LOADERS: Record<RowConfidenceArtifactId, Loader> = {
  timeline_export: loadRowConfidenceTimelineExport,
  kline_confirmation: loadRowConfidenceKlineConfirmation,
  structural_analogy_explanations: loadRowConfidenceStructuralAnalogy,
  pattern_discovery_summary: loadRowConfidencePatternDiscovery,
  early_observation: loadRowConfidenceEarlyObservation,
  candidate_digest: loadRowConfidenceCandidateDigest,
  theme_window: loadRowConfidenceThemeWindow,
};

const cache: Partial<Record<RowConfidenceArtifactId, Promise<RowConfidenceDoc>>> = {};

function parseDoc(raw: unknown, artifactId: RowConfidenceArtifactId): RowConfidenceDoc {
  const d = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>;
  const rows = Array.isArray(d.rows) ? (d.rows as RowConfidenceRow[]) : [];
  return {
    artifact_id: typeof d.artifact_id === 'string' ? d.artifact_id : artifactId,
    label: typeof d.label === 'string' ? d.label : '',
    sha256: typeof d.sha256 === 'string' ? d.sha256 : '',
    data_vintage: (d.data_vintage as Record<string, unknown>) ?? undefined,
    coverage: (d.coverage as Record<string, unknown>) ?? undefined,
    rows,
  };
}

export function loadRowConfidenceDoc(id: RowConfidenceArtifactId): Promise<RowConfidenceDoc> {
  if (!cache[id]) {
    cache[id] = LOADERS[id]().then((mod) => {
      const m = mod as { default?: unknown };
      return parseDoc(m.default ?? mod, id);
    });
  }
  return cache[id]!;
}

/** 仅测试：注入/清空缓存（避免测试依赖动态 import 的真实时序）。 */
export function __setRowConfidenceDocForTest(id: RowConfidenceArtifactId, doc: RowConfidenceDoc | null): void {
  if (doc) cache[id] = Promise.resolve(doc);
  else delete cache[id];
}

export type RowConfidenceLoadState = 'loading' | 'ready' | 'failed';

/** 按需加载一个派生文件（组件挂载后才触发 → 不拖慢首屏）。 */
export function useRowConfidenceDoc(id: RowConfidenceArtifactId): {
  doc: RowConfidenceDoc | null;
  state: RowConfidenceLoadState;
} {
  const [doc, setDoc] = useState<RowConfidenceDoc | null>(null);
  const [state, setState] = useState<RowConfidenceLoadState>('loading');
  useEffect(() => {
    let alive = true;
    setState('loading');
    loadRowConfidenceDoc(id)
      .then((d) => {
        if (!alive) return;
        setDoc(d);
        setState('ready');
      })
      .catch(() => {
        if (alive) setState('failed');
      });
    return () => {
      alive = false;
    };
  }, [id]);
  return { doc, state };
}

/** 并行按需加载多个派生文件（例如 Campaign 详情的 timeline / kline / early 三行）。 */
export function useRowConfidenceDocs(ids: readonly RowConfidenceArtifactId[]): {
  docs: Partial<Record<RowConfidenceArtifactId, RowConfidenceDoc>>;
  state: RowConfidenceLoadState;
} {
  const key = ids.join(',');
  const [docs, setDocs] = useState<Partial<Record<RowConfidenceArtifactId, RowConfidenceDoc>>>({});
  const [state, setState] = useState<RowConfidenceLoadState>('loading');
  useEffect(() => {
    let alive = true;
    setState('loading');
    Promise.all(ids.map((id) => loadRowConfidenceDoc(id).then((d) => [id, d] as const)))
      .then((entries) => {
        if (!alive) return;
        const next: Partial<Record<RowConfidenceArtifactId, RowConfidenceDoc>> = {};
        for (const [id, d] of entries) next[id] = d;
        setDocs(next);
        setState('ready');
      })
      .catch(() => {
        if (alive) setState('failed');
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return { docs, state };
}

/* ================= 行级查找（同步 · 纯查找，不做判定） ================= */

export function timelineRowOf(doc: RowConfidenceDoc | null | undefined, campaignId: string): RowConfidenceRow | null {
  if (!doc) return null;
  return doc.rows.find((r) => r.row_key?.campaign_id === campaignId) ?? null;
}

/** candidate_digest 当前对象卡行级口径查找（card_id 相等才命中，不做名称/相似匹配）。 */
export function candidateDigestRowOf(
  doc: RowConfidenceDoc | null | undefined,
  cardId: string,
): RowConfidenceRow | null {
  if (!doc) return null;
  return (
    doc.rows.find(
      (r) => r.row_key?.kind === 'candidate_digest_card' && r.row_key?.card_id === cardId,
    ) ?? null
  );
}

export function klineRowOf(doc: RowConfidenceDoc | null | undefined, campaignId: string): RowConfidenceRow | null {
  if (!doc) return null;
  return doc.rows.find((r) => r.row_key?.campaign_id === campaignId) ?? null;
}

export function earlyRowOf(doc: RowConfidenceDoc | null | undefined, campaignId: string): RowConfidenceRow | null {
  if (!doc) return null;
  return doc.rows.find((r) => r.row_key?.campaign_id === campaignId) ?? null;
}

export function saRowOf(
  doc: RowConfidenceDoc | null | undefined,
  candidateId: string,
  historicalCycleId: string,
): RowConfidenceRow | null {
  if (!doc) return null;
  return (
    doc.rows.find(
      (r) => r.row_key?.candidate_id === candidateId && r.row_key?.historical_cycle_id === historicalCycleId,
    ) ?? null
  );
}

/**
 * 月份轴窗口 → Research 逐窗口行级口径查找。
 * 只有 board（行业板块）与 month 同时相等才算命中；**不得**用主题名相似性强行匹配。
 */
export function patternRowOf(
  doc: RowConfidenceDoc | null | undefined,
  boardOrTheme: string | null,
  month: number | null,
): RowConfidenceRow | null {
  if (!doc || !boardOrTheme || month === null) return null;
  return (
    doc.rows.find(
      (r) =>
        (r.row_key?.kind === 'industry_board' || r.row_key?.kind === 'concept_basket') &&
        r.row_key?.board === boardOrTheme &&
        r.row_key?.month === month,
    ) ?? null
  );
}

/**
 * 月份轴主题窗口 → Research 主题窗口聚合行级口径查找（CMTR v2 派生产物）。
 * 只有稳定键 theme_id 与起始月 month 同时相等才算命中；无 theme_id（未归属 / 非宏观粒度）→ null。
 * **不得**按主题显示名或板块名做相似匹配。
 */
export function themeWindowRowOf(
  doc: RowConfidenceDoc | null | undefined,
  themeId: string | null | undefined,
  month: number | null,
): RowConfidenceRow | null {
  if (!doc || !themeId || month === null) return null;
  return (
    doc.rows.find(
      (r) =>
        r.row_key?.kind === 'theme_window' &&
        r.row_key?.theme_id === themeId &&
        r.row_key?.month === month,
    ) ?? null
  );
}

/**
 * 主题窗口没有聚合行时的可复核原因码（Product 侧展示；不回退任何猜测值）。
 * - themeId=null → THEME_NOT_A_MACRO_THEME
 * - 该主题完全没有 CMTR 映射行 → NO_CMTR_MAPPED_BOARD_FOR_THEME
 * - 该主题有映射行但不覆盖该起始月 → NO_CMTR_MAPPED_BOARD_FOR_THIS_THEME_MONTH
 */
export function themeWindowMissingReason(
  doc: RowConfidenceDoc | null | undefined,
  themeId: string | null | undefined,
  month: number | null,
): string | null {
  if (!themeId || month === null) return 'THEME_NOT_A_MACRO_THEME';
  const rows = (doc?.rows ?? []).filter(
    (r) => r.row_key?.kind === 'theme_window' && r.row_key?.theme_id === themeId,
  );
  if (rows.length === 0) return 'NO_CMTR_MAPPED_BOARD_FOR_THEME';
  if (!rows.some((r) => r.row_key?.month === month)) {
    return 'NO_CMTR_MAPPED_BOARD_FOR_THIS_THEME_MONTH';
  }
  return null;
}

/**
 * CMTR 规则集 → 可读版本标签（只做规则集字符串的机械映射，不推断映射结果）。
 * 未识别规则集如实返回 'CMTR'，不猜测版本号。
 */
export function cmtrRulesetLabel(ruleset: string | null | undefined): string {
  if (ruleset === 'canonical-macro-theme-resolution-2') return 'CMTR v2';
  if (ruleset === 'canonical-macro-theme-resolution-1') return 'CMTR v1';
  return 'CMTR';
}

export interface ThemeWindowAggregation {
  participatingBoards: string[];
  participatingBoardCount: number;
  nYearsAfterDedup: number | null;
  sumBoardNYearsBeforeDedup: number | null;
  duplicateYearOccurrencesRemoved: number | null;
  yearContributors: { year: string; boards: string[] }[];
  dedupRule: string | null;
  cmtrRuleset: string | null;
}

/** 只读解码 theme_window 行 conclusion 中的聚合口径字段；缺失时如实返回 null / 空数组。 */
export function themeWindowAggregationOf(row: RowConfidenceRow): ThemeWindowAggregation | null {
  if (row.row_key?.kind !== 'theme_window') return null;
  const c = (row.conclusion ?? {}) as Record<string, unknown>;
  const boards = Array.isArray(c.participating_board_names)
    ? c.participating_board_names.filter((x): x is string => typeof x === 'string')
    : [];
  const contributors = Array.isArray(c.year_contributors)
    ? c.year_contributors
        .map((x) => {
          if (!x || typeof x !== 'object') return null;
          const o = x as Record<string, unknown>;
          const year = typeof o.year === 'string' ? o.year : null;
          const bs = Array.isArray(o.boards)
            ? o.boards.filter((b): b is string => typeof b === 'string')
            : [];
          return year ? { year, boards: bs } : null;
        })
        .filter((x): x is { year: string; boards: string[] } => x !== null)
    : [];
  const num = (v: unknown): number | null => (typeof v === 'number' ? v : null);
  return {
    participatingBoards: boards,
    participatingBoardCount:
      num(c.participating_board_count) ??
      (boards.length > 0 ? boards.length : 0),
    nYearsAfterDedup: num(c.n_years_after_dedup) ?? row.n,
    sumBoardNYearsBeforeDedup: num(c.sum_board_n_years_before_dedup),
    duplicateYearOccurrencesRemoved: num(c.duplicate_year_occurrences_removed),
    yearContributors: contributors,
    dedupRule: typeof c.dedup_rule === 'string' ? c.dedup_rule : null,
    cmtrRuleset: typeof c.cmtr_ruleset === 'string' ? c.cmtr_ruleset : null,
  };
}

/** 某候选在 SA 派生中的行级可信度计数（计数事实，不是分数）。 */
export function saConfidenceCountsForCandidate(
  doc: RowConfidenceDoc | null | undefined,
  candidateId: string,
): { total: number; COMPLETE: number; PARTIAL: number; UNKNOWN: number; unknownRows: RowConfidenceRow[] } {
  const rows = (doc?.rows ?? []).filter((r) => r.row_key?.candidate_id === candidateId);
  const unknownRows = rows.filter((r) => r.confidence_status === 'UNKNOWN');
  return {
    total: rows.length,
    COMPLETE: rows.filter((r) => r.confidence_status === 'COMPLETE').length,
    PARTIAL: rows.filter((r) => r.confidence_status === 'PARTIAL').length,
    UNKNOWN: unknownRows.length,
    unknownRows,
  };
}
