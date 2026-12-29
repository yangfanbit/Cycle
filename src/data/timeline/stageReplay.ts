/**
 * stageReplay.ts —— THREEC-LAB「S4 阶段回放 · 当前状态」查询的只读数据层。
 *
 * 数据来源（均经账本发布、current 别名）：
 * - `stage_replay_index`：覆盖范围 / 交易日历 / 最新日快照 / 按年分块索引 / 口径 / 行级可信度规则；
 * - `stage_replay_year_2010` … `stage_replay_year_2026`：按年份分块的市场日行 + 簇日行。
 * 全部通过 `src/data/artifacts.generated.ts` 的懒加载函数按需 import ——
 * 95,297 行（6.9 MB）不进首屏 bundle；选哪年加载哪年。
 *
 * 语义边界（硬约束）：
 * - 这是「当前状态」描述，属全局位置；不得渲染进任何历史波段的详情面板；
 * - 页面固定声明：这是状态描述，不是信号；数据截止 2026-12-11，需要更新历史库才能往后走；
 * - 本层只展示 Research 已判定的状态与行级可信度（COMPLETE / PARTIAL / UNKNOWN），
 *   不重算、不生成评分 / 排名 / 买卖措辞 / 概率 / 预测；
 * - 查较早日期有回退规则：非交易日或该日无数据 → 自动取最近更早交易日并提示；
 *   超出截止日 → 提示并回退到最近更早交易日（2026-12-11）。
 */
import { useEffect, useState } from 'react';
import {
  ARTIFACT_META,
  loadStageReplayIndex,
  loadStageReplayYear2010,
  loadStageReplayYear2011,
  loadStageReplayYear2012,
  loadStageReplayYear2013,
  loadStageReplayYear2014,
  loadStageReplayYear2015,
  loadStageReplayYear2016,
  loadStageReplayYear2017,
  loadStageReplayYear2018,
  loadStageReplayYear2019,
  loadStageReplayYear2020,
  loadStageReplayYear2021,
  loadStageReplayYear2022,
  loadStageReplayYear2023,
  loadStageReplayYear2024,
  loadStageReplayYear2025,
  loadStageReplayYear2026,
} from '../artifacts.generated';

export const STAGE_REPLAY_DISCLAIMER =
  '这是状态描述，不是信号；数据截止 2026-12-11，需要更新历史库才能往后走。';
export const STAGE_REPLAY_CUTOFF = '2026-12-11';
export const STAGE_REPLAY_YEARS = [
  '2010', '2011', '2012', '2013', '2014', '2015', '2016', '2017', '2018',
  '2019', '2020', '2021', '2022', '2023', '2024', '2025', '2026',
] as const;
export type StageReplayYear = (typeof STAGE_REPLAY_YEARS)[number];

export const STAGE_REPLAY_STAGE_ORDER: Record<string, number> = {
  高潮: 0,
  扩散: 1,
  启动: 2,
  衰退: 3,
  未启动: 4,
};
export const STAGE_REPLAY_STAGE_LABELS: Record<string, string> = {
  高潮: '高潮',
  扩散: '扩散',
  启动: '启动',
  衰退: '衰退',
  未启动: '未启动',
};

export type StageReplayLoadState = 'loading' | 'ready' | 'failed';
export type StageReplayConfidenceStatus = 'COMPLETE' | 'PARTIAL' | 'UNKNOWN';
export type StageReplayConfidenceCode = 'C' | 'P' | 'U';

export interface StageReplayCoverage {
  first_date: string;
  last_date: string;
  market_days: number;
  cluster_rows: number;
  cluster_days: number;
  tracks: number;
  years?: string[];
}

export interface StageReplayYearMeta {
  artifact_id: string;
  label: string;
  first_date: string | null;
  last_date: string | null;
  market_days: number;
  cluster_rows: number;
  cluster_days: number;
  tracks: number;
  confidence: StageReplayConfidenceSummary;
}

export interface StageReplayDataVintage {
  vintage_id: string;
  vintage_state: string;
  ui_status?: string;
  decision_basis?: string;
  reproducibility?: string;
}

export interface StageReplayRowConfidenceGap {
  field?: string;
  reason?: string;
  where?: string;
}

export interface StageReplayRowConfidenceRow {
  row_key: Record<string, unknown>;
  artifact_id: string;
  label: string;
  sha256: string;
  layer: string;
  verification: string;
  n: number | null;
  comparable_n: number | null;
  denominator_definition: string | null;
  denominator_status: string;
  exclusions: unknown[];
  uncertainty: unknown;
  non_denominator_counts: {
    field?: string;
    value?: number | null;
    role?: string;
    note?: string;
  }[];
  vintage_id: string | null;
  vintage_state: string;
  reproducibility: string;
  confidence_status: StageReplayConfidenceStatus;
  missing_reason: string | null;
  unknown_fields: StageReplayRowConfidenceGap[];
  payload_gaps: StageReplayRowConfidenceGap[];
  conclusion: Record<string, unknown> | null;
  source_ref: string;
}

export interface StageReplayConfidenceSummary {
  market_day: {
    rows: number;
    COMPLETE: number;
    PARTIAL: number;
    UNKNOWN: number;
    missing_reason?: Record<string, number>;
  };
  cluster_day: {
    rows: number;
    COMPLETE: number;
    PARTIAL: number;
    UNKNOWN: number;
    missing_reason?: Record<string, number>;
  };
}

export interface StageReplayRowConfidenceBlock {
  schema_version?: string;
  contract?: Record<string, unknown>;
  confidence_codes?: Record<string, string>;
  rules?: Record<string, unknown>;
  summary?: StageReplayConfidenceSummary;
}

export interface StageReplayFields {
  market_day: string[];
  cluster_day: string[];
  confidence_codes: Record<string, string>;
}

export interface StageReplayIndexLatest {
  date: string;
  market: unknown[];
  cluster_total: number;
  cluster_non_unstarted: number;
  cluster_stage_counts: Record<string, number>;
}

export interface StageReplayIndexDoc {
  artifact_id: string;
  label: string;
  schema_version: string;
  scope: string;
  disclaimer: string;
  coverage: StageReplayCoverage;
  definitions: Record<string, unknown>;
  fields: StageReplayFields;
  trading_dates: string[];
  latest: StageReplayIndexLatest;
  year_chunks: Record<string, StageReplayYearMeta>;
  row_confidence: StageReplayRowConfidenceBlock;
  data_vintage: StageReplayDataVintage;
  provenance: Record<string, unknown>;
}

export interface StageReplayYearDoc {
  artifact_id: string;
  label: string;
  schema_version: string;
  year: string;
  scope: string;
  disclaimer: string;
  coverage: StageReplayCoverage;
  fields: StageReplayFields;
  market_days: unknown[][];
  cluster_days: Record<string, unknown[][]>;
  row_confidence: StageReplayRowConfidenceBlock;
  data_vintage: StageReplayDataVintage;
  provenance: Record<string, unknown>;
}

export interface StageReplayMarketDay {
  date: string;
  stage: string;
  rawStage: string;
  prevStage: string;
  H: number;
  lianbanCount: number;
  nLimitUp: number;
  premCloseMean: number | null;
  promoteRate: number | null;
  bombRate: number | null;
  meScore: number;
  meLabel: string;
  forced: boolean;
  rawIllegal: boolean;
  newTrack: boolean;
  confidence: StageReplayConfidenceStatus;
}

export interface StageReplayClusterDay {
  date: string;
  objectId: string;
  clusterIdx: number;
  trackAge: number;
  H: number;
  lianbanCount: number;
  nLimitUp: number;
  levels: number;
  isClimax: boolean;
  stage: string;
  rawStage: string;
  prevStage: string;
  forced: boolean;
  rawIllegal: boolean;
  newTrack: boolean;
  confidence: StageReplayConfidenceStatus;
}

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v);
}

function num(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}

function numOr0(v: unknown): number {
  return num(v) ?? 0;
}

function str(v: unknown): string {
  return typeof v === 'string' ? v : String(v ?? '');
}

function flag(v: unknown): boolean {
  return v === 1 || v === true || v === '1';
}

export function confidenceCodeToStatus(code: unknown): StageReplayConfidenceStatus {
  if (code === 'C' || code === 'COMPLETE') return 'COMPLETE';
  if (code === 'P' || code === 'PARTIAL') return 'PARTIAL';
  return 'UNKNOWN';
}

function tupleToMarketDay(fields: string[], arr: unknown[]): StageReplayMarketDay {
  const at = (name: string): unknown => {
    const i = fields.indexOf(name);
    return i >= 0 ? arr[i] : undefined;
  };
  return {
    date: str(at('date')),
    stage: str(at('stage')),
    rawStage: str(at('raw_stage')),
    prevStage: str(at('prev_stage')),
    H: numOr0(at('H')),
    lianbanCount: numOr0(at('lianban_count')),
    nLimitUp: numOr0(at('n_limit_up')),
    premCloseMean: num(at('prem_close_mean')),
    promoteRate: num(at('promote_rate')),
    bombRate: num(at('bomb_rate')),
    meScore: numOr0(at('me_score')),
    meLabel: str(at('me_label')),
    forced: flag(at('forced')),
    rawIllegal: flag(at('raw_illegal')),
    newTrack: flag(at('new_track')),
    confidence: confidenceCodeToStatus(at('confidence_code')),
  };
}

function tupleToClusterDay(
  date: string,
  fields: string[],
  arr: unknown[],
): StageReplayClusterDay {
  const at = (name: string): unknown => {
    const i = fields.indexOf(name);
    return i >= 0 ? arr[i] : undefined;
  };
  return {
    date,
    objectId: str(at('object_id')),
    clusterIdx: numOr0(at('cluster_idx')),
    trackAge: numOr0(at('track_age')),
    H: numOr0(at('H')),
    lianbanCount: numOr0(at('lianban_count')),
    nLimitUp: numOr0(at('n_limit_up')),
    levels: numOr0(at('levels')),
    isClimax: flag(at('is_climax')),
    stage: str(at('stage')),
    rawStage: str(at('raw_stage')),
    prevStage: str(at('prev_stage')),
    forced: flag(at('forced')),
    rawIllegal: flag(at('raw_illegal')),
    newTrack: flag(at('new_track')),
    confidence: confidenceCodeToStatus(at('confidence_code')),
  };
}

export function parseStageReplayIndexDoc(raw: unknown): StageReplayIndexDoc {
  if (!isObject(raw)) throw new Error('stage_replay_index: payload 不是对象');
  if (!Array.isArray(raw.trading_dates) || raw.trading_dates.length === 0) {
    throw new Error('stage_replay_index: 缺少 trading_dates');
  }
  if (!isObject(raw.fields) || !Array.isArray(raw.fields.market_day)) {
    throw new Error('stage_replay_index: 缺少 fields');
  }
  if (!isObject(raw.latest) || typeof raw.latest.date !== 'string') {
    throw new Error('stage_replay_index: 缺少 latest');
  }
  if (!isObject(raw.year_chunks)) throw new Error('stage_replay_index: 缺少 year_chunks');
  return raw as unknown as StageReplayIndexDoc;
}

export function parseStageReplayYearDoc(raw: unknown): StageReplayYearDoc {
  if (!isObject(raw)) throw new Error('stage_replay_year: payload 不是对象');
  if (!isObject(raw.fields) || !Array.isArray(raw.fields.market_day)) {
    throw new Error('stage_replay_year: 缺少 fields');
  }
  if (!Array.isArray(raw.market_days) || !isObject(raw.cluster_days)) {
    throw new Error('stage_replay_year: 缺少 market_days / cluster_days');
  }
  return raw as unknown as StageReplayYearDoc;
}

/* ============================ 按需加载 + 缓存 ============================ */

const YEAR_LOADERS: Record<string, () => Promise<unknown>> = {
  '2010': loadStageReplayYear2010,
  '2011': loadStageReplayYear2011,
  '2012': loadStageReplayYear2012,
  '2013': loadStageReplayYear2013,
  '2014': loadStageReplayYear2014,
  '2015': loadStageReplayYear2015,
  '2016': loadStageReplayYear2016,
  '2017': loadStageReplayYear2017,
  '2018': loadStageReplayYear2018,
  '2019': loadStageReplayYear2019,
  '2020': loadStageReplayYear2020,
  '2021': loadStageReplayYear2021,
  '2022': loadStageReplayYear2022,
  '2023': loadStageReplayYear2023,
  '2024': loadStageReplayYear2024,
  '2025': loadStageReplayYear2025,
  '2026': loadStageReplayYear2026,
};

let indexCache: Promise<StageReplayIndexDoc> | null = null;
const yearCache = new Map<string, Promise<StageReplayYearDoc>>();

export function loadStageReplayIndexDoc(): Promise<StageReplayIndexDoc> {
  if (!indexCache) {
    indexCache = loadStageReplayIndex().then((mod) => {
      const m = mod as { default?: unknown };
      return parseStageReplayIndexDoc(m.default ?? mod);
    });
  }
  return indexCache;
}

export function loadStageReplayYearDoc(year: string): Promise<StageReplayYearDoc> {
  if (!STAGE_REPLAY_YEARS.includes(year as StageReplayYear)) {
    return Promise.reject(new Error(`stage_replay_year: 未知年份 ${year}`));
  }
  let p = yearCache.get(year);
  if (!p) {
    const loader = YEAR_LOADERS[year];
    p = loader().then((mod) => {
      const m = mod as { default?: unknown };
      return parseStageReplayYearDoc(m.default ?? mod);
    });
    yearCache.set(year, p);
  }
  return p;
}

/** 仅测试：注入/清空缓存（避免测试依赖动态 import 的真实时序）。 */
export function __setStageReplayIndexForTest(doc: StageReplayIndexDoc | null): void {
  indexCache = doc ? Promise.resolve(doc) : null;
}

export function __setStageReplayYearForTest(
  year: string,
  doc: StageReplayYearDoc | null,
): void {
  if (doc) yearCache.set(year, Promise.resolve(doc));
  else yearCache.delete(year);
}

export function __resetStageReplayCacheForTest(): void {
  indexCache = null;
  yearCache.clear();
}

export function useStageReplayIndex(): {
  doc: StageReplayIndexDoc | null;
  state: StageReplayLoadState;
} {
  const [doc, setDoc] = useState<StageReplayIndexDoc | null>(null);
  const [state, setState] = useState<StageReplayLoadState>('loading');
  useEffect(() => {
    let alive = true;
    setState('loading');
    loadStageReplayIndexDoc()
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
  }, []);
  return { doc, state };
}

export function useStageReplayYear(year: string | null): {
  doc: StageReplayYearDoc | null;
  state: StageReplayLoadState;
} {
  const [doc, setDoc] = useState<StageReplayYearDoc | null>(null);
  const [state, setState] = useState<StageReplayLoadState>(year ? 'loading' : 'loading');
  useEffect(() => {
    if (!year) return undefined;
    let alive = true;
    setDoc(null);
    setState('loading');
    loadStageReplayYearDoc(year)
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
  }, [year]);
  return { doc, state };
}

/* ============================ 日期解析与回退 ============================ */

export type StageReplayFallback =
  | 'NONE'
  | 'AFTER_CUTOFF'
  | 'NOT_TRADING_DAY'
  | 'BEFORE_START';

export interface StageReplayDateResolution {
  date: string;
  requested: string;
  fallback: StageReplayFallback;
  message: string | null;
}

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

/**
 * 查较早 / 任意日期时的回退规则（只描述数据覆盖，不推断）：
 * - 晚于截止日 → 回退到最近更早交易日（截止日）并提示；
 * - 非交易日或该日无市场数据 → 回退到最近更早交易日并提示；
 * - 早于起始日 → 回退到首个交易日并提示；
 * - 命中交易日 → 原样返回，无提示。
 */
export function resolveStageReplayDate(
  index: StageReplayIndexDoc,
  requestedRaw: string,
): StageReplayDateResolution {
  const dates = index.trading_dates;
  const first = dates[0];
  const last = dates[dates.length - 1];
  const requested = (requestedRaw || '').trim();
  if (!DATE_RE.test(requested)) {
    return {
      date: last,
      requested,
      fallback: 'NOT_TRADING_DAY',
      message: `日期格式应为 YYYY-MM-DD，已回退到最新交易日 ${last}。`,
    };
  }
  if (requested > last) {
    return {
      date: last,
      requested,
      fallback: 'AFTER_CUTOFF',
      message: `所选日期 ${requested} 晚于数据截止日 ${last}，已回退到最近更早交易日 ${last}；需要更新历史库才能往后走。`,
    };
  }
  if (requested < first) {
    return {
      date: first,
      requested,
      fallback: 'BEFORE_START',
      message: `所选日期 ${requested} 早于数据起始日 ${first}，已回退到首个交易日 ${first}。`,
    };
  }
  if (dates.includes(requested)) {
    return { date: requested, requested, fallback: 'NONE', message: null };
  }
  let prev: string | null = null;
  for (const d of dates) {
    if (d < requested) prev = d;
    else break;
  }
  if (!prev) {
    return {
      date: first,
      requested,
      fallback: 'BEFORE_START',
      message: `所选日期 ${requested} 早于数据起始日 ${first}，已回退到首个交易日 ${first}。`,
    };
  }
  return {
    date: prev,
    requested,
    fallback: 'NOT_TRADING_DAY',
    message: `${requested} 非交易日或该日无市场数据，已自动回退到最近更早交易日 ${prev}。`,
  };
}

export function prevTradingDate(index: StageReplayIndexDoc, date: string): string | null {
  const i = index.trading_dates.indexOf(date);
  if (i <= 0) return null;
  return index.trading_dates[i - 1];
}

export function nextTradingDate(index: StageReplayIndexDoc, date: string): string | null {
  const i = index.trading_dates.indexOf(date);
  if (i < 0 || i >= index.trading_dates.length - 1) return null;
  return index.trading_dates[i + 1];
}

export function yearOfDate(date: string): string {
  return date.slice(0, 4);
}

/* ============================ 行解析 / 排序 ============================ */

export function marketDayFromTuple(
  fields: string[],
  tuple: unknown[],
): StageReplayMarketDay {
  return tupleToMarketDay(fields, tuple);
}

export function marketDaysOfYear(doc: StageReplayYearDoc): StageReplayMarketDay[] {
  return doc.market_days.map((arr) => tupleToMarketDay(doc.fields.market_day, arr));
}

export function marketDayOfYear(
  doc: StageReplayYearDoc | null,
  date: string,
): StageReplayMarketDay | null {
  if (!doc) return null;
  const i = doc.fields.market_day.indexOf('date');
  const arr = doc.market_days.find((row) => row[i] === date);
  return arr ? tupleToMarketDay(doc.fields.market_day, arr) : null;
}

export function clusterDaysOfYear(
  doc: StageReplayYearDoc | null,
  date: string,
): StageReplayClusterDay[] {
  if (!doc) return [];
  const raw = doc.cluster_days[date] ?? [];
  const fields = doc.fields.cluster_day;
  return raw.map((arr) => tupleToClusterDay(date, fields, arr));
}

/** 默认只显示非「未启动」簇；排序：阶段（高潮→扩散→启动→衰退→未启动）→ 梯队高度 H → 涨停家数 → 连板家数 → 追踪天数 → object_id。 */
export function sortStageReplayClusters(
  rows: StageReplayClusterDay[],
  includeUnstarted: boolean,
): StageReplayClusterDay[] {
  return rows
    .filter((r) => includeUnstarted || r.stage !== '未启动')
    .sort((a, b) => {
      const sa = STAGE_REPLAY_STAGE_ORDER[a.stage] ?? 9;
      const sb = STAGE_REPLAY_STAGE_ORDER[b.stage] ?? 9;
      return (
        (sa - sb) ||
        (b.H - a.H) ||
        (b.nLimitUp - a.nLimitUp) ||
        (b.lianbanCount - a.lianbanCount) ||
        (b.trackAge - a.trackAge) ||
        (a.objectId < b.objectId ? -1 : a.objectId > b.objectId ? 1 : 0) ||
        (a.clusterIdx - b.clusterIdx)
      );
    });
}

/* ============================ 行级可信度（按契约展开，不重算状态） ============================ */

export function artifactSha256(artifactKey: string): string {
  const meta = (ARTIFACT_META as Record<string, { sha256?: string } | undefined>)[artifactKey];
  return meta?.sha256 ?? '';
}

function artifactLabel(artifactKey: string): string {
  const meta = (ARTIFACT_META as Record<string, { label?: string } | undefined>)[artifactKey];
  return meta?.label ?? 'v0_1';
}

function marketNonDenominators(row: StageReplayMarketDay) {
  return [
    {
      field: 'n_limit_up',
      value: row.nLimitUp,
      role: 'NOT_DENOMINATOR',
      note: '当日涨停家数（观测值，不是任何比例的分母）',
    },
    {
      field: 'lianban_count',
      value: row.lianbanCount,
      role: 'NOT_DENOMINATOR',
      note: '当日连板家数（观测值，不是分母）',
    },
    {
      field: 'H',
      value: row.H,
      role: 'NOT_DENOMINATOR',
      note: '当日最高板（观测值，不是分母）',
    },
    {
      field: 'prem_close_mean',
      value: row.premCloseMean,
      role: 'NOT_DENOMINATOR',
      note: '昨涨停今收溢价（观测值，不是分母）',
    },
    {
      field: 'promote_rate',
      value: row.promoteRate,
      role: 'NOT_DENOMINATOR',
      note: '晋级率（观测值，不是分母）',
    },
    {
      field: 'bomb_rate',
      value: row.bombRate,
      role: 'NOT_DENOMINATOR',
      note: '炸板率（观测值，不是分母）',
    },
  ];
}

function clusterNonDenominators(row: StageReplayClusterDay) {
  return [
    {
      field: 'track_age',
      value: row.trackAge,
      role: 'NOT_DENOMINATOR',
      note: '该 track 已追踪交易日数（证据厚度参考，不是分母）',
    },
    {
      field: 'levels',
      value: row.levels,
      role: 'NOT_DENOMINATOR',
      note: '梯队层数（观测值，不是分母）',
    },
    {
      field: 'H',
      value: row.H,
      role: 'NOT_DENOMINATOR',
      note: '簇内最高板（观测值，不是分母）',
    },
    {
      field: 'lianban_count',
      value: row.lianbanCount,
      role: 'NOT_DENOMINATOR',
      note: '簇内连板家数（观测值，不是分母）',
    },
  ];
}

export function stageReplayMarketDayConfidence(
  doc: Pick<StageReplayIndexDoc | StageReplayYearDoc, 'data_vintage'>,
  row: StageReplayMarketDay,
  artifactKey = 'stage_replay_index',
): StageReplayRowConfidenceRow {
  const status = row.confidence;
  const sha = artifactSha256(artifactKey);
  const artifactPath = `research/artifacts/${artifactKey}/${sha}.json`;
  const unknownFields: StageReplayRowConfidenceGap[] = [];
  const payloadGaps: StageReplayRowConfidenceGap[] = [];
  if (status === 'UNKNOWN') {
    for (const [field, value] of [
      ['prem_close_mean', row.premCloseMean],
      ['promote_rate', row.promoteRate],
      ['bomb_rate', row.bombRate],
    ] as const) {
      if (value === null) {
        unknownFields.push({ field, reason: 'NULL_IN_PAYLOAD' });
        payloadGaps.push({
          field,
          reason: 'NULL_IN_PAYLOAD',
          where: `market_days[date=${row.date}]`,
        });
      }
    }
  } else if (status === 'PARTIAL') {
    if (row.forced) {
      payloadGaps.push({
        field: 'forced',
        reason: 'STATE_MACHINE_CORRECTION',
        where: `market_days[date=${row.date}]`,
      });
    }
    if (row.rawIllegal) {
      payloadGaps.push({
        field: 'raw_illegal',
        reason: 'RAW_STAGE_ILLEGAL',
        where: `market_days[date=${row.date}]`,
      });
    }
    if (row.newTrack) {
      payloadGaps.push({
        field: 'new_track',
        reason: 'FIRST_OBSERVATION',
        where: `market_days[date=${row.date}]`,
      });
    }
  }
  return {
    row_key: { kind: 'stage_replay_market_day', date: row.date },
    artifact_id: artifactKey,
    label: artifactLabel(artifactKey),
    sha256: sha,
    layer: 'HISTORICAL_DESCRIPTION',
    verification: status === 'UNKNOWN' ? 'INSUFFICIENT' : 'PROVISIONAL',
    n: 1,
    comparable_n: null,
    denominator_definition: null,
    denominator_status: 'NOT_APPLICABLE',
    exclusions: [],
    uncertainty: null,
    non_denominator_counts: marketNonDenominators(row),
    vintage_id: doc.data_vintage?.vintage_id ?? null,
    vintage_state: doc.data_vintage?.vintage_state ?? 'UNKNOWN',
    reproducibility: doc.data_vintage?.reproducibility ?? 'STRUCTURE_ONLY',
    confidence_status: status,
    missing_reason: status === 'UNKNOWN' ? 'MARKET_METRICS_MISSING_IN_PAYLOAD' : null,
    unknown_fields: unknownFields,
    payload_gaps: payloadGaps,
    conclusion: {
      kind: 'stage_replay_market_day',
      date: row.date,
      stage: row.stage,
      raw_stage: row.rawStage,
      prev_stage: row.prevStage,
    },
    source_ref: `${artifactPath}#market_days[date=${row.date}]`,
  };
}

export function stageReplayClusterDayConfidence(
  doc: Pick<StageReplayIndexDoc | StageReplayYearDoc, 'data_vintage'>,
  row: StageReplayClusterDay,
  artifactKey = 'stage_replay_index',
): StageReplayRowConfidenceRow {
  const status = row.confidence;
  const sha = artifactSha256(artifactKey);
  const artifactPath = `research/artifacts/${artifactKey}/${sha}.json`;
  const unknownFields: StageReplayRowConfidenceGap[] = [];
  const payloadGaps: StageReplayRowConfidenceGap[] = [];
  if (status === 'UNKNOWN') {
    unknownFields.push({ field: 'prior_track_history', reason: 'NO_PRIOR_OBSERVATION' });
    payloadGaps.push({
      field: 'prior_track_history',
      reason: 'FIRST_OBSERVATION_NO_TRACK_HISTORY',
      where: `cluster_days[date=${row.date}].object_id=${row.objectId}`,
    });
  } else if (status === 'PARTIAL') {
    if (row.nLimitUp <= 2) {
      payloadGaps.push({
        field: 'n_limit_up',
        reason: 'THIN_SAMPLE_LE_2',
        where: `cluster_days[date=${row.date}].object_id=${row.objectId}`,
      });
    }
    if (row.trackAge <= 2) {
      payloadGaps.push({
        field: 'track_age',
        reason: 'THIN_TRACK_AGE_LE_2',
        where: `cluster_days[date=${row.date}].object_id=${row.objectId}`,
      });
    }
    if (row.forced) {
      payloadGaps.push({
        field: 'forced',
        reason: 'STATE_MACHINE_CORRECTION',
        where: `cluster_days[date=${row.date}].object_id=${row.objectId}`,
      });
    }
    if (row.rawIllegal) {
      payloadGaps.push({
        field: 'raw_illegal',
        reason: 'RAW_STAGE_ILLEGAL',
        where: `cluster_days[date=${row.date}].object_id=${row.objectId}`,
      });
    }
  }
  return {
    row_key: { kind: 'stage_replay_cluster_day', date: row.date, object_id: row.objectId },
    artifact_id: artifactKey,
    label: artifactLabel(artifactKey),
    sha256: sha,
    layer: 'HISTORICAL_DESCRIPTION',
    verification: status === 'UNKNOWN' ? 'INSUFFICIENT' : 'PROVISIONAL',
    n: row.nLimitUp,
    comparable_n: row.nLimitUp,
    denominator_definition: '该簇当日涨停成员数 n_limit_up',
    denominator_status: 'DERIVED_FROM_PAYLOAD_FIELDS',
    exclusions: [],
    uncertainty: null,
    non_denominator_counts: clusterNonDenominators(row),
    vintage_id: doc.data_vintage?.vintage_id ?? null,
    vintage_state: doc.data_vintage?.vintage_state ?? 'UNKNOWN',
    reproducibility: doc.data_vintage?.reproducibility ?? 'STRUCTURE_ONLY',
    confidence_status: status,
    missing_reason:
      status === 'UNKNOWN' ? 'CLUSTER_FIRST_OBSERVATION_NO_TRACK_HISTORY' : null,
    unknown_fields: unknownFields,
    payload_gaps: payloadGaps,
    conclusion: {
      kind: 'stage_replay_cluster_day',
      date: row.date,
      object_id: row.objectId,
      stage: row.stage,
      H: row.H,
      lianban_count: row.lianbanCount,
      n_limit_up: row.nLimitUp,
    },
    source_ref: `${artifactPath}#cluster_days[date=${row.date}].object_id=${row.objectId}`,
  };
}

/* ============================ 展示格式化（只描述，不判断） ============================ */

export function formatStageReplayPercent(v: number | null): string {
  if (v === null || !Number.isFinite(v)) return '—';
  return `${Number(v).toFixed(2)}%`;
}

export function formatStageReplayNumber(v: number | null): string {
  if (v === null || !Number.isFinite(v)) return '—';
  return String(v);
}

export function stageReplayConfidenceLabel(status: StageReplayConfidenceStatus): string {
  if (status === 'COMPLETE') return 'COMPLETE（字段齐全）';
  if (status === 'PARTIAL') return 'PARTIAL（样本薄或含状态机校正）';
  return 'UNKNOWN（证据不足）';
}
