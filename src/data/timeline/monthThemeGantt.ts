/**
 * monthThemeGantt.ts —— 月份 × 主题历史分布甘特图（A 参考口径）的只读数据层。
 *
 * 数据来源：`research/artifacts/month_theme_gantt/<sha256>.json`（账本发布，current 别名）。
 * 由 `src/data/artifacts.generated.ts` 的 `loadMonthThemeGantt` 按需动态 import —— 大 JSON 不进首屏 bundle。
 *
 * 口径（产物内嵌，原样消费，不改写）：
 * - 676 波 / 336 段主题波段 / 218 行业板块 / 22 主题；
 * - 历史分布，不是概率也不是规律；板块与主题归属为 PIT 收益相关性近似 + 人工归并，非官方分类；
 * - 不含春节轴（迁入时已剔除 spring 相关字段）；
 * - 行级可信度：v0_2 起产物内嵌 `row_confidence`（主题×公历月 + 波段明细两种行种），
 *   只读展示 Research 已判定的 COMPLETE / PARTIAL / UNKNOWN 与 n / 分母 / 排除项；不重算、不生成概率 / 胜率 / 评分。
 */
import { useEffect, useState } from 'react';
import { loadMonthThemeGantt } from '../artifacts.generated';

export type GanttBucketKey = 'all' | 'ge5' | 'gt15' | 'eff';
export type GanttLoadState = 'loading' | 'ready' | 'failed';

export interface GanttWaveAttr {
  snapshots: [string, number, number][];
  corr_mean: number | null;
  corr_min: number | null;
  corr_max: number | null;
  event_count: number;
  member_count: number;
  members: [string, string, string, number, number][];
}

export interface GanttWave {
  id: string;
  theme: string;
  board: string;
  start: string;
  climax: string;
  end: string;
  max_streak: number;
  climax_n: number | null;
  main_up_pct: number | null;
  main_days: number;
  c1: boolean;
  c2: boolean;
  c3: boolean;
  eff: boolean;
  evaluable: boolean;
  attr: GanttWaveAttr;
}

export interface GanttTheme {
  name: string;
  order: number;
  episodes_total: number;
  waves_total: number;
  board_count: number;
}

export interface GanttBucket {
  key: GanttBucketKey;
  label: string;
  n: number;
}

export interface GanttConfig {
  scope: string;
  bar_encoding: string;
  greg_note: string;
  bucket_note: string;
  effective_note: string;
  cover_note: string;
  attribution: string;
}

export interface GanttLabels {
  top: string;
  detail: string;
  unit: string;
}

export interface GanttDataVintage {
  vintage_id: string;
  vintage_state: string;
  ui_status?: string;
  decision_basis?: string;
  reproducibility?: string;
}

export interface GanttRowConfidenceExclusion {
  id?: string;
  reason?: string;
}

export interface GanttRowConfidenceGap {
  field?: string;
  reason?: string;
  where?: string;
}

export interface GanttRowConfidenceRow {
  row_key: { kind: string; theme?: string; month?: number; wave_id?: string };
  artifact_id: string;
  label: string;
  sha256: string;
  layer: string;
  verification: string;
  n: number | null;
  comparable_n: number | null;
  denominator_definition: string | null;
  denominator_status: string;
  exclusions: GanttRowConfidenceExclusion[] | null;
  uncertainty: unknown;
  non_denominator_counts: { field?: string; value?: number | null; role?: string; note?: string }[];
  vintage_id: string | null;
  vintage_state: string;
  reproducibility: string;
  confidence_status: 'COMPLETE' | 'PARTIAL' | 'UNKNOWN';
  missing_reason: string | null;
  unknown_fields: GanttRowConfidenceGap[];
  payload_gaps: GanttRowConfidenceGap[];
  conclusion: Record<string, unknown> | null;
  source_ref: string;
}

export interface GanttRowConfidenceBlock {
  schema_version?: string;
  rules?: Record<string, unknown>;
  coverage?: Record<string, unknown>;
  rows: GanttRowConfidenceRow[];
}

export interface MonthThemeGanttDoc {
  generated_at?: string;
  scope: string;
  labels: GanttLabels;
  config: GanttConfig;
  counts: {
    waves: number;
    episodes: number;
    boards: number;
    themes: number;
    effective: number;
    effective_evaluable: number;
    dur_ge5: number;
    dur_gt15: number;
  };
  years: string[];
  year_td: Record<string, number[]>;
  month_avg_td: number[];
  themes: GanttTheme[];
  buckets: GanttBucket[];
  waves: Record<string, GanttWave>;
  summary: {
    waves_total: number;
    themes: number;
    boards: number;
    episodes: number;
    buckets: Record<string, number>;
    effective: {
      evaluable: number;
      censored: number;
      c1: number;
      c1_c2: number;
      c1_c3: number;
      c2_c3: number;
      effective: number;
      drop_tol_pct: number;
      nh_tol_pct: number;
      note: string;
    };
    gregorian: {
      covered_waves: number;
      uncovered_waves: number;
      by_bucket: Record<string, number>;
      years: number;
      month_note: string;
    };
    coverage: { unit: string; total_all: number; formula: string };
    theme_stats: Record<string, {
      waves: number;
      greg_peak_month: string;
      greg_peak_n: number;
      greg_peak_share: number;
    }>;
  };
  data_vintage?: GanttDataVintage;
  provenance?: Record<string, unknown>;
  row_confidence?: GanttRowConfidenceBlock;
}

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v);
}

/** 只做结构校验（不重算、不补数）：缺关键字段直接失败，避免渲染半成品。 */
export function parseMonthThemeGanttDoc(raw: unknown): MonthThemeGanttDoc {
  if (!isObject(raw)) throw new Error('month_theme_gantt: payload 不是对象');
  if (!isObject(raw.waves) || !Array.isArray(raw.themes)) {
    throw new Error('month_theme_gantt: 缺少 waves / themes');
  }
  if (!isObject(raw.year_td) || !Array.isArray(raw.month_avg_td)) {
    throw new Error('month_theme_gantt: 缺少 year_td / month_avg_td');
  }
  return raw as unknown as MonthThemeGanttDoc;
}

let cache: Promise<MonthThemeGanttDoc> | null = null;

export function loadMonthThemeGanttDoc(): Promise<MonthThemeGanttDoc> {
  if (!cache) {
    cache = loadMonthThemeGantt().then((mod) => {
      const m = mod as { default?: unknown };
      return parseMonthThemeGanttDoc(m.default ?? mod);
    });
  }
  return cache;
}

/** 仅测试：注入/清空缓存（避免测试依赖动态 import 的真实时序）。 */
export function __setMonthThemeGanttDocForTest(doc: MonthThemeGanttDoc | null): void {
  if (doc) cache = Promise.resolve(doc);
  else cache = null;
}

/** 按需加载（组件挂载后才触发 → 不拖慢首屏 bundle）。 */
export function useMonthThemeGanttDoc(): {
  doc: MonthThemeGanttDoc | null;
  state: GanttLoadState;
} {
  const [doc, setDoc] = useState<MonthThemeGanttDoc | null>(null);
  const [state, setState] = useState<GanttLoadState>('loading');
  useEffect(() => {
    let alive = true;
    setState('loading');
    loadMonthThemeGanttDoc()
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

/* ============================ 过滤 / 排序 ============================ */

export function passBucket(w: GanttWave, bucket: GanttBucketKey): boolean {
  if (bucket === 'all') return true;
  if (bucket === 'ge5') return w.main_days >= 5;
  if (bucket === 'gt15') return w.main_days > 15;
  if (bucket === 'eff') return Boolean(w.eff);
  return true;
}

/** 22 主题排序：波数多的在前，其次按产物原始 order（与 LAB 一致）。 */
export function sortedThemes(doc: MonthThemeGanttDoc): GanttTheme[] {
  return [...doc.themes].sort(
    (a, b) => (b.waves_total - a.waves_total) || (a.order - b.order),
  );
}

export function wavesOfTheme(
  doc: MonthThemeGanttDoc,
  theme: string,
  bucket: GanttBucketKey,
): GanttWave[] {
  return Object.values(doc.waves)
    .filter((w) => w.theme === theme && passBucket(w, bucket))
    .sort((a, b) => (a.start < b.start ? -1 : a.start > b.start ? 1 : a.id < b.id ? -1 : 1));
}

export function activeWaves(doc: MonthThemeGanttDoc, bucket: GanttBucketKey): GanttWave[] {
  return Object.values(doc.waves).filter((w) => passBucket(w, bucket));
}

/** 当前年月的在窗主题（同一份 gantt 数据；位置带与地图页头共用）。 */
export function activeThemesInMonth(doc: MonthThemeGanttDoc, today: string): string[] {
  const ym = today.slice(0, 7);
  const set = new Set<string>();
  for (const w of Object.values(doc.waves)) {
    if (w.start.slice(0, 7) <= ym && w.end.slice(0, 7) >= ym) set.add(w.theme);
  }
  return sortedThemes(doc)
    .map((t) => t.name)
    .filter((name) => set.has(name));
}

export function monthThemeCountOf(doc: MonthThemeGanttDoc | null, today: string): number | null {
  if (!doc) return null;
  return activeThemesInMonth(doc, today).length;
}

/* ============================ 日期 / 覆盖 ============================ */

export function parseYMD(dateStr: string): [number, number, number] {
  return [Number(dateStr.slice(0, 4)), Number(dateStr.slice(5, 7)), Number(dateStr.slice(8, 10))];
}

/** 一波覆盖的月份（含首尾），跨年连续。 */
export function monthsCovered(w: GanttWave): [number, number][] {
  const [sy, sm] = parseYMD(w.start);
  const [ey, em] = parseYMD(w.end);
  let y = sy;
  let m = sm;
  const out: [number, number][] = [];
  while (y < ey || (y === ey && m <= em)) {
    out.push([y, m]);
    m += 1;
    if (m > 12) {
      m = 1;
      y += 1;
    }
  }
  return out;
}

export function waveYearLabel(w: GanttWave): string {
  const sy = w.start.slice(0, 4);
  const ey = w.end.slice(0, 4);
  return sy === ey ? sy : `${sy} → ${ey}（跨年）`;
}

export function effText(w: GanttWave): string {
  const base = `C1 ${w.c1 ? '✓' : '✗'} · C2 ${w.c2 ? '✓' : '✗'} · C3 ${w.c3 ? '✓' : '✗'}`;
  return w.evaluable ? base : `${base}（末端截断，不计入分母）`;
}

/* ============================ 行级可信度查找（纯查找，不重算） ============================ */

/** 波段明细行 → Research 行级可信度行（只有 wave_id 相等才命中；不匹配不回退）。 */
export function ganttWaveRowConfidence(
  doc: MonthThemeGanttDoc,
  waveId: string,
): GanttRowConfidenceRow | null {
  const rows = doc.row_confidence?.rows ?? [];
  return (
    rows.find((r) => r.row_key?.kind === 'wave' && r.row_key?.wave_id === waveId) ?? null
  );
}

/** 主题 × 公历月行 → Research 行级可信度行（theme 与 month 同时相等才命中）。 */
export function ganttThemeMonthRowConfidence(
  doc: MonthThemeGanttDoc,
  theme: string,
  month: number,
): GanttRowConfidenceRow | null {
  const rows = doc.row_confidence?.rows ?? [];
  return (
    rows.find(
      (r) =>
        r.row_key?.kind === 'theme_month' &&
        r.row_key?.theme === theme &&
        r.row_key?.month === month,
    ) ?? null
  );
}

export interface CoverageRow {
  theme: GanttTheme;
  vals: number[];
  years: number[];
  cnt: number[];
  waves: string[][];
  total: number;
}

/** 覆盖分摊副视图：每波覆盖 k 个月，每月记 1/k，单位「波段-月」。 */
export function coverageRows(
  doc: MonthThemeGanttDoc,
  bucket: GanttBucketKey,
  sortKey: string,
  desc: boolean,
): CoverageRow[] {
  const themes = sortedThemes(doc);
  const data = new Map<string, {
    vals: number[];
    yearSets: Set<number>[];
    cnt: number[];
    waves: string[][];
  }>();
  for (const t of themes) {
    data.set(t.name, {
      vals: new Array<number>(12).fill(0),
      yearSets: Array.from({ length: 12 }, () => new Set<number>()),
      cnt: new Array<number>(12).fill(0),
      waves: Array.from({ length: 12 }, () => [] as string[]),
    });
  }
  for (const w of activeWaves(doc, bucket)) {
    const d = data.get(w.theme);
    if (!d) continue;
    const mo = monthsCovered(w);
    const k = mo.length || 1;
    for (const [year, month] of mo) {
      const i = month - 1;
      d.vals[i] += 1 / k;
      d.yearSets[i].add(year);
      d.cnt[i] += 1;
      d.waves[i].push(w.id);
    }
  }
  const rows: CoverageRow[] = themes.map((theme) => {
    const d = data.get(theme.name)!;
    return {
      theme,
      vals: d.vals,
      years: d.yearSets.map((s) => s.size),
      cnt: d.cnt,
      waves: d.waves,
      total: d.vals.reduce((a, b) => a + b, 0),
    };
  });
  rows.sort((a, b) => {
    const va = sortKey === 'total' ? a.total : a.vals[Number(sortKey) - 1];
    const vb = sortKey === 'total' ? b.total : b.vals[Number(sortKey) - 1];
    return desc ? (vb - va) || (b.total - a.total) : (va - vb) || (a.total - b.total);
  });
  return rows;
}

/* ============================ 公历月轴几何 ============================ */

export interface GregLayout {
  widths: number[];
  tot: number;
  cum: number[];
}

export function gregLayout(widths: number[]): GregLayout {
  const tot = widths.reduce((a, b) => a + b, 0) || 1;
  const cum: number[] = [];
  let acc = 0;
  for (const w of widths) {
    cum.push(acc);
    acc += w;
  }
  return { widths, tot, cum };
}

function daysInMonth(y: number, m: number): number {
  return new Date(y, m, 0).getDate();
}

export function gregX(
  lay: GregLayout,
  y: number,
  m: number,
  d: number,
  chartW: number,
): number {
  const w = lay.widths[m - 1] ?? 0;
  const dim = daysInMonth(y, m);
  return (lay.cum[m - 1] / lay.tot) * chartW + ((d - 1) / dim) * ((w / lay.tot) * chartW);
}

export function gregDayW(lay: GregLayout, y: number, m: number, chartW: number): number {
  const w = lay.widths[m - 1] ?? 0;
  const dim = daysInMonth(y, m);
  return ((w / lay.tot) * chartW) / dim;
}

export function gregRect(
  lay: GregLayout,
  left: number,
  chartW: number,
  dateStr: string,
  addDays: boolean,
): number {
  const [y, m, d] = parseYMD(dateStr);
  const x = left + gregX(lay, y, m, d, chartW) + (addDays ? gregDayW(lay, y, m, chartW) : 0);
  return x;
}
