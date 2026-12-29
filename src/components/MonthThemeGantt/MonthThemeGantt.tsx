/**
 * MonthThemeGantt —— 「月份 × 主题」历史分布甘特图（A 参考口径，第一视觉）。
 *
 * 迁自 THREEC-LAB（676 波 / 336 段主题波段 / 218 行业板块 / 22 主题），
 * 数据经账本发布、由 `useMonthThemeGanttDoc` 按需懒加载（大 JSON 不进首屏主包）。
 *
 * 交互：
 * - 单主题「年份 × 月份」网格：列宽按该年该月实际交易日数成比例；
 * - 22 主题总览：各年波叠加在一行（颜色越深 = 年份越近）；
 * - 时长分档：全部 676 / 主升 ≥5 日 384 / >15 日 80 / 仅有效走出 22；
 * - 覆盖分摊副视图：单位「波段-月」，点击列头排序；
 * - 点击任一条或格子看明细（年份 / 起止 / 高潮日 / 主升持续 / 最高板 / 主升涨幅 /
 *   C1C2C3 / PIT 快照与相关度 / 代表个股）。
 *
 * 固定声明：历史分布，不是概率也不是规律；板块与主题归属为 PIT 收益相关性近似 + 人工归并，非官方分类。
 * 不含春节轴（用户已明确不要，产物与视图均无该入口）。
 */
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  activeThemesInMonth,
  coverageRows,
  effText,
  ganttThemeMonthRowConfidence,
  ganttWaveRowConfidence,
  gregLayout,
  gregRect,
  monthThemeCountOf,
  monthsCovered,
  passBucket,
  sortedThemes,
  waveYearLabel,
  wavesOfTheme,
  type GanttBucketKey,
  type GanttLoadState,
  type GanttRowConfidenceRow,
  type GanttWave,
  type MonthThemeGanttDoc,
} from '../../data/timeline/monthThemeGantt';

const W = 1120;
const RIGHT = 10;
const TOP = 28;
const ROW_THEME = 18;
const ROW_OVERVIEW = 17;
const LEFT_THEME = 54;
const LEFT_OVERVIEW = 152;

function f2(v: number | null | undefined): string {
  return v === null || v === undefined || !Number.isFinite(v) ? '—' : Number(v).toFixed(2);
}

function f3(v: number | null | undefined): string {
  return v === null || v === undefined || !Number.isFinite(v) ? '—' : Number(v).toFixed(3);
}

function waveTitle(w: GanttWave): string {
  return `${w.id} ${w.board}｜${w.start} → 高潮 ${w.climax} → ${w.end}｜主升 ${w.main_days} 交易日 ${f2(w.main_up_pct)}%｜最高 ${w.max_streak} 板${w.eff ? '｜有效走出 C1∧C2∧C3' : ''}`;
}

function yearColor(ys: string, years: string[]): string {
  const c0 = [199, 210, 254];
  const c1 = [49, 46, 129];
  const yi = years.indexOf(ys);
  const t = years.length > 1 ? (yi < 0 ? 0 : yi) / (years.length - 1) : 0;
  return `rgb(${Math.round(c0[0] + (c1[0] - c0[0]) * t)},${Math.round(c0[1] + (c1[1] - c0[1]) * t)},${Math.round(c0[2] + (c1[2] - c0[2]) * t)})`;
}

function confidenceGaps(row: GanttRowConfidenceRow): string[] {
  const out: string[] = [];
  for (const g of row.payload_gaps ?? []) {
    out.push(`${g.field ?? '字段'}（${g.reason ?? '缺失'}）${g.where ? ` · ${g.where}` : ''}`);
  }
  for (const g of row.unknown_fields ?? []) {
    out.push(`字段 ${g.field ?? '未标注'}（${g.reason ?? '未知'}）`);
  }
  return out;
}

function GanttRowConfidenceLine({
  row,
  note,
}: {
  row: GanttRowConfidenceRow | null;
  note?: string;
}) {
  if (!row) {
    return (
      <p className="mtg-detail-line mtg-muted" data-gantt-row-confidence="UNKNOWN">
        行级可信度：<b>UNKNOWN</b>（本产物未提供该行行级口径；不回退产物级计数）
      </p>
    );
  }
  const excl = Array.isArray(row.exclusions) ? row.exclusions : null;
  const gaps = confidenceGaps(row);
  return (
    <p
      className="mtg-detail-line mtg-muted"
      data-gantt-row-confidence={row.confidence_status}
      data-gantt-row-n={row.n === null ? '' : String(row.n)}
      data-gantt-row-comparable-n={row.comparable_n === null ? '' : String(row.comparable_n)}
      data-gantt-row-exclusions={excl === null ? '' : String(excl.length)}
    >
      行级可信度：<b>{row.confidence_status}</b>
      {' · '}n = <b>{row.n === null ? '—' : row.n}</b>
      {' · '}可比 n = <b>{row.comparable_n === null ? '—' : row.comparable_n}</b>
      {' · '}排除 {excl === null ? '未知' : `${excl.length} 条`}
      {excl && excl.length > 0
        ? `（${excl.map((e) => `${e.id ?? '?'}：${e.reason ?? '未注明'}`).join('；')}）`
        : ''}
      {' · '}分母：{row.denominator_definition ?? 'UNKNOWN'}
      {row.missing_reason ? (
        <>
          {' · '}missing_reason：<code>{row.missing_reason}</code>
        </>
      ) : null}
      {gaps.length > 0 ? <>{' · '}缺口：{gaps.join('；')}</> : null}
      {note ? <>{' · '}{note}</> : null}
    </p>
  );
}

function AttrBlock({ w }: { w: GanttWave }) {
  const a = w.attr;
  return (
    <div className="mtg-attr">
      <div>
        PIT 快照：
        {a.snapshots.length === 0
          ? '—'
          : a.snapshots.map((s, i) => (
            <span key={`${s[0]}-${i}`}>
              {i > 0 ? '；' : ''}
              <b>{s[0]}</b> × {s[1]} 条事件（均值相关度 {f3(s[2])}）
            </span>
          ))}
      </div>
      <div>
        相关度：均值 <b>{f3(a.corr_mean)}</b>（最小 {f3(a.corr_min)} ~ 最大 {f3(a.corr_max)}；n={a.event_count} 条成员事件 / {a.member_count} 只成员股）
      </div>
      {a.members.length > 0 ? (
        <div>
          代表个股：
          {a.members.map((m, i) => (
            <span key={`${m[1]}-${i}`}>
              {i > 0 ? '；' : ''}
              {m[0]}({m[1]}，快照 {m[2]}，top1 相关度 {f3(m[3])}，{m[4]} 次)
            </span>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export interface MonthThemeGanttProps {
  doc: MonthThemeGanttDoc | null;
  state: GanttLoadState;
  today: string;
  /** 与 FirstScreen 位置带共用同一计数（App 传入，避免两处各算一次） */
  monthThemeCount?: number | null;
  monthThemeNames?: string[];
}

export function MonthThemeGantt({
  doc,
  state,
  today,
  monthThemeCount,
  monthThemeNames,
}: MonthThemeGanttProps) {
  const [bucket, setBucket] = useState<GanttBucketKey>('all');
  const [sub, setSub] = useState<'theme' | 'overview' | 'cover'>('theme');
  const [theme, setTheme] = useState<string>('');
  const [selectedWaveId, setSelectedWaveId] = useState<string | null>(null);
  const [selectedCell, setSelectedCell] = useState<{ theme: string; month: number; year?: number } | null>(null);
  const [covSort, setCovSort] = useState<string>('total');
  const [covDesc, setCovDesc] = useState<boolean>(true);
  const detailRef = useRef<HTMLDivElement | null>(null);

  const themes = useMemo(() => (doc ? sortedThemes(doc) : []), [doc]);
  const themeNames = useMemo(() => themes.map((t) => t.name), [themes]);

  useEffect(() => {
    if (doc && !theme) setTheme(sortedThemes(doc)[0]?.name ?? '');
  }, [doc, theme]);

  useEffect(() => {
    if (!selectedWaveId && !selectedCell) return;
    if (typeof detailRef.current?.scrollIntoView === 'function') {
      detailRef.current.scrollIntoView({ block: 'nearest' });
    }
  }, [selectedWaveId, selectedCell]);

  const count = monthThemeCount ?? (doc ? monthThemeCountOf(doc, today) : null);
  const names = monthThemeNames ?? (doc ? activeThemesInMonth(doc, today) : []);
  const selectedWave = selectedWaveId && doc ? doc.waves[selectedWaveId] : null;
  const bucketDef = doc?.buckets.find((b) => b.key === bucket) ?? null;

  const covRows = useMemo(
    () => (doc ? coverageRows(doc, bucket, covSort, covDesc) : []),
    [doc, bucket, covSort, covDesc],
  );
  const covMax = useMemo(
    () => covRows.reduce((mx, r) => r.vals.reduce((m, v) => (v > m ? v : m), mx), 0),
    [covRows],
  );

  const cellWaves = useMemo(() => {
    if (!doc || !selectedCell) return [];
    const { theme: th, month, year } = selectedCell;
    return Object.values(doc.waves)
      .filter((w) => {
        if (w.theme !== th || !passBucket(w, bucket)) return false;
        return monthsCovered(w).some(([y, m]) => m === month && (year === undefined || y === year));
      })
      .sort((a, b) => (a.start < b.start ? -1 : a.start > b.start ? 1 : a.id < b.id ? -1 : 1));
  }, [doc, selectedCell, bucket]);

  function selectWave(id: string) {
    setSelectedCell(null);
    setSelectedWaveId(id);
  }

  function selectCell(themeName: string, month: number, year?: number) {
    setSelectedWaveId(null);
    setSelectedCell({ theme: themeName, month, year });
  }

  function toggleSort(k: string) {
    if (covSort === k) setCovDesc((d) => !d);
    else {
      setCovSort(k);
      setCovDesc(true);
    }
  }

  return (
    <section className="mtg" data-month-theme-gantt="1" aria-label="月份 × 主题历史分布甘特图">
      <div className="mtg-head">
        <div className="mtg-head-main">
          <h2 className="mtg-title">月份 × 主题历史分布甘特图</h2>
          <p className="mtg-statement" data-gantt-statement="1">
            历史分布，不是概率也不是规律；板块与主题归属为 PIT 收益相关性近似 + 人工归并，非官方分类。
            <span className="mtg-sub">
              （A 参考口径：676 波 / 336 段主题波段 / 218 行业板块 / 22 主题；事后描述，非 PIT 信号，不做前瞻外推）
            </span>
          </p>
        </div>
        <div className="mtg-today">
          <span className="mtg-today-label">本月在窗主题</span>
          <strong
            className="mtg-today-count"
            data-month-theme-count={count === null ? undefined : String(count)}
          >
            {count === null ? '—' : count}
          </strong>
          <span className="mtg-today-unit">个</span>
          {names.length > 0 ? (
            <span className="mtg-today-names" data-month-theme-names="1">{names.join(' · ')}</span>
          ) : null}
        </div>
      </div>

      {!doc ? (
        <div className="mtg-state" data-gantt-state={state === 'failed' ? 'failed' : 'loading'}>
          {state === 'failed'
            ? '月份 × 主题数据加载失败（静态产物不可用；页面其余内容不受影响）。'
            : '月份 × 主题历史分布按需加载中…（大 JSON 不进入首屏主包）'}
        </div>
      ) : (
        <>
          <div className="mtg-controls">
            <div className="mtg-ctl-row">
              <span className="mtg-ctl-label">时长分档</span>
              <div className="mtg-seg" role="group" aria-label="时长分档">
                {doc.buckets.map((b) => (
                  <button
                    key={b.key}
                    type="button"
                    className={`mtg-seg-btn${bucket === b.key ? ' is-active' : ''}`}
                    data-gantt-bucket={b.key}
                    data-bucket-n={b.n}
                    aria-pressed={bucket === b.key}
                    onClick={() => setBucket(b.key)}
                  >
                    {b.label}（{b.n} 波）
                  </button>
                ))}
              </div>
            </div>
            <div className="mtg-ctl-row">
              <span className="mtg-ctl-label">视图</span>
              <div className="mtg-seg" role="group" aria-label="视图">
                <button
                  type="button"
                  className={`mtg-seg-btn${sub === 'theme' ? ' is-active' : ''}`}
                  data-gantt-view-btn="theme"
                  aria-pressed={sub === 'theme'}
                  onClick={() => setSub('theme')}
                >
                  单主题年份网格
                </button>
                <button
                  type="button"
                  className={`mtg-seg-btn${sub === 'overview' ? ' is-active' : ''}`}
                  data-gantt-view-btn="overview"
                  aria-pressed={sub === 'overview'}
                  onClick={() => setSub('overview')}
                >
                  22 主题总览
                </button>
                <button
                  type="button"
                  className={`mtg-seg-btn${sub === 'cover' ? ' is-active' : ''}`}
                  data-gantt-view-btn="cover"
                  aria-pressed={sub === 'cover'}
                  onClick={() => setSub('cover')}
                >
                  覆盖分摊（副视图）
                </button>
              </div>
              {sub === 'theme' ? (
                <label className="mtg-theme-pick">
                  <span className="mtg-ctl-label">主题</span>
                  <select
                    data-theme-select="1"
                    value={theme}
                    onChange={(e) => setTheme(e.target.value)}
                  >
                    {themes.map((t) => (
                      <option key={t.name} value={t.name}>
                        {t.name}（{t.waves_total} 波 / {t.episodes_total} 段）
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
            </div>
            <div className="mtg-info" data-gantt-info="1">
              {doc.scope} · 当前分档「{bucketDef?.label ?? bucket}」{bucketDef?.n ?? 0} 波
              {sub === 'cover'
                ? ' · 覆盖分摊（副视图）：一波覆盖 k 个月则每月各记 1/k，单位「波段-月」；点击列头排序，点击格子看明细。'
                : sub === 'overview'
                  ? ' · 22 主题总览：一行一个主题，把各年份的波叠在同一行（颜色越深 = 年份越近）；列宽按 2010–2025 平均月交易日数。'
                  : ' · 公历月轴：行为年份（2010–2026）、列为 1–12 月；每行月列宽按该年该月实际交易日数成比例（2 月更窄）。'}
            </div>
            <div className="mtg-eff-note" data-gantt-eff-note="1">
              有效走出为 <b>A 参考口径</b>（逐波按 C1∧C2∧C3 重判：可评估 {doc.summary.effective.evaluable} 波，有效 {doc.summary.effective.effective} 波），
              不是 B 滚动共现簇主表口径的 75 波。
            </div>
            <div className="mtg-legend">
              {sub === 'cover' ? (
                <>
                  <span className="mtg-lg"><span className="mtg-sw mtg-sw-cover" />底色越深 波段-月 越大</span>
                  <span className="mtg-lg">主数字 = 波段-月 · 小字 = k 年 · n 波 · 点击列头排序</span>
                </>
              ) : (
                <>
                  <span className="mtg-lg"><span className="mtg-sw mtg-sw-main" />主升（start→climax，实心）</span>
                  <span className="mtg-lg"><span className="mtg-sw mtg-sw-post" />高潮后（climax→end，浅色）</span>
                  <span className="mtg-lg"><span className="mtg-sw mtg-sw-mark">◆</span>高潮日</span>
                  {sub === 'overview' ? (
                    <span className="mtg-lg"><span className="mtg-sw mtg-sw-years" />叠年：颜色越深 = 年份越近</span>
                  ) : (
                    <span className="mtg-lg">行 = 年份（2010–2026）</span>
                  )}
                  <span className="mtg-lg">点击任一横条或格子看明细</span>
                </>
              )}
            </div>
          </div>

          {/* 明细面板：点击横条 / 格子后出现（不依赖浏览器弹窗） */}
          <div ref={detailRef} className="mtg-detail" data-gantt-detail="1">
            {selectedWave ? (
              <div className="mtg-detail-card" data-detail-wave={selectedWave.id}>
                <div className="mtg-detail-head">
                  <strong>{selectedWave.id} · {selectedWave.theme} · {selectedWave.board}</strong>
                  <button type="button" className="mtg-close" onClick={() => setSelectedWaveId(null)}>
                    收起明细
                  </button>
                </div>
                <p className="mtg-detail-line">
                  年份：<b>{waveYearLabel(selectedWave)}</b>
                  {' · '}起始日 <b>{selectedWave.start}</b>
                  {' · '}高潮日 <b>{selectedWave.climax}</b>
                  {' · '}结束日 <b>{selectedWave.end}</b>
                  {' · '}主升持续 <b>{selectedWave.main_days}</b> 交易日
                  {' · '}最高板 <b>{selectedWave.max_streak} 板</b>
                  {' · '}高潮涨停 {selectedWave.climax_n === null ? '—' : `${selectedWave.climax_n} 家`}
                  {' · '}主升涨幅 <b>{f2(selectedWave.main_up_pct)}%</b>
                </p>
                <p className="mtg-detail-line mtg-muted">
                  有效走出：{effText(selectedWave)}（{selectedWave.eff ? '是' : '否'}）
                </p>
                <AttrBlock w={selectedWave} />
                <p className="mtg-detail-line mtg-muted">
                  归属口径：{doc.config.attribution} · {doc.labels.detail}
                </p>
                <GanttRowConfidenceLine
                  row={ganttWaveRowConfidence(doc, selectedWave.id)}
                />
              </div>
            ) : selectedCell ? (
              <div
                className="mtg-detail-card"
                data-detail-cell={`${selectedCell.theme}-${selectedCell.month}${selectedCell.year ? `-${selectedCell.year}` : ''}`}
              >
                <div className="mtg-detail-head">
                  <strong>
                    {selectedCell.year ? `${selectedCell.year} 年 ` : ''}{selectedCell.theme} · {selectedCell.month} 月
                    （{bucketDef?.label ?? bucket} {bucketDef?.n ?? 0} 波）
                  </strong>
                  <button type="button" className="mtg-close" onClick={() => setSelectedCell(null)}>
                    收起明细
                  </button>
                </div>
                <p className="mtg-detail-line mtg-muted">
                  覆盖该月的波段 {cellWaves.length} 个；一波覆盖 k 个月则每月各记 1/k，单位「波段-月」。
                  {cellWaves.length > 0 ? ' 点击表格行可看单波 PIT 归属与代表个股。' : ' 当前分档下该月没有波段。'}
                </p>
                <GanttRowConfidenceLine
                  row={ganttThemeMonthRowConfidence(doc, selectedCell.theme, selectedCell.month)}
                  note="行级口径按主题×公历月全样本（不按单年 / 当前分档细分）"
                />
                {cellWaves.length === 0 ? null : (
                <div className="mtg-table-wrap">
                  <table className="mtg-table">
                    <thead>
                      <tr>
                        <th>年份</th>
                        <th>波段</th>
                        <th>板块</th>
                        <th>起始日</th>
                        <th>高潮日</th>
                        <th>结束日</th>
                        <th className="num">主升(日)</th>
                        <th className="num">最高板</th>
                        <th className="num">主升涨幅</th>
                        <th>C1C2C3</th>
                        <th>有效走出</th>
                        <th>PIT 快照与相关度</th>
                        <th>代表个股</th>
                      </tr>
                    </thead>
                    <tbody>
                      {cellWaves.map((w) => (
                        <tr
                          key={w.id}
                          data-detail-wave-row={w.id}
                          onClick={() => selectWave(w.id)}
                        >
                          <td>{waveYearLabel(w)}</td>
                          <td><b>{w.id}</b></td>
                          <td>{w.board}</td>
                          <td>{w.start}</td>
                          <td>{w.climax}</td>
                          <td>{w.end}</td>
                          <td className="num">{w.main_days}</td>
                          <td className="num">{w.max_streak} 板</td>
                          <td className="num">{f2(w.main_up_pct)}%</td>
                          <td>{`C1 ${w.c1 ? '✓' : '✗'} / C2 ${w.c2 ? '✓' : '✗'} / C3 ${w.c3 ? '✓' : '✗'}`}</td>
                          <td>{w.eff ? '是' : '否'}{w.evaluable ? '' : '（截断）'}</td>
                          <td>
                            {w.attr.snapshots.length === 0
                              ? '—'
                              : w.attr.snapshots.map((s) => `${s[0]} × ${s[1]}（${f3(s[2])}）`).join('；')}
                            {' · '}均值 {f3(w.attr.corr_mean)}
                          </td>
                          <td>
                            {w.attr.members.length === 0
                              ? '—'
                              : w.attr.members.map((m) => `${m[0]}(${m[1]}，${f3(m[3])}，${m[4]} 次)`).join('；')}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                )}
              </div>
            ) : null}
          </div>

          {sub === 'cover' ? (
            <div className="mtg-cover-wrap" data-gantt-view="cover">
              <div className="mtg-note">
                <b>覆盖分摊（副视图）</b> · 单位：<b>波段-月</b> · 当前分档「{bucketDef?.label}」{bucketDef?.n} 波 ·
                一波若覆盖 k 个月，每个覆盖月各记 1/k；格子主数字 = 波段-月，小字 = k 年 · n 波；
                <b>点击月份列头可按该列排序</b>，点击格子看具体波段明细。全部主题合计始终为 {bucketDef?.n} 波段-月。
              </div>
              <div className="mtg-table-wrap">
                <table className="mtg-cov-table" data-cov-table="1">
                  <thead>
                    <tr>
                      <th className="rh">主题 ＼ 月份（波段-月）</th>
                      {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => {
                        const k = String(m).padStart(2, '0');
                        const arrow = covSort === k ? (covDesc ? ' ▼' : ' ▲') : '';
                        return (
                          <th
                            key={m}
                            data-sort={k}
                            className={covSort === k ? 'sorted' : ''}
                            onClick={() => toggleSort(k)}
                            title="点击按该月排序"
                          >
                            {m}月{arrow}
                          </th>
                        );
                      })}
                      <th
                        data-sort="total"
                        className={covSort === 'total' ? 'sorted' : ''}
                        onClick={() => toggleSort('total')}
                        title="点击按合计排序"
                      >
                        合计{covSort === 'total' ? (covDesc ? ' ▼' : ' ▲') : ''}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {covRows.map((r) => (
                      <tr key={r.theme.name}>
                        <td className="rh">
                          {r.theme.name}
                          <span className="mtg-rsub">{r.theme.waves_total} 波 / {r.theme.episodes_total} 段</span>
                        </td>
                        {r.vals.map((v, i) => {
                          if (v <= 0) {
                            return <td key={i} className="mtg-cov-cell is-zero">·</td>;
                          }
                          const alpha = 0.06 + 0.5 * (v / (covMax || 1));
                          const isSel = selectedCell?.theme === r.theme.name && selectedCell.month === i + 1 && !selectedCell.year;
                          return (
                            <td
                              key={i}
                              className={`mtg-cov-cell${isSel ? ' is-selected' : ''}`}
                              data-cov-theme={r.theme.name}
                              data-cov-month={i + 1}
                              style={{ background: `rgba(99,102,241,${alpha.toFixed(3)})` }}
                              title={`${r.theme.name} · ${i + 1}月：${v.toFixed(2)} 波段-月；${r.years[i]} 年 · ${r.cnt[i]} 波`}
                              onClick={() => selectCell(r.theme.name, i + 1)}
                            >
                              <div className="mtg-cell-main">{v.toFixed(2)}</div>
                              <div className="mtg-cell-sub">{r.years[i]} 年 · {r.cnt[i]} 波</div>
                            </td>
                          );
                        })}
                        <td className="mtg-cov-total">{r.total.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <div className="mtg-svgwrap" data-gantt-view={sub}>
              {sub === 'theme' ? (
                <ThemeGrid
                  doc={doc}
                  theme={theme || themeNames[0] || ''}
                  bucket={bucket}
                  onSelectWave={selectWave}
                  onSelectCell={selectCell}
                />
              ) : (
                <OverviewGrid
                  doc={doc}
                  bucket={bucket}
                  onSelectWave={selectWave}
                  onSelectTheme={(name) => {
                    setTheme(name);
                    setSub('theme');
                  }}
                />
              )}
              <div className="mtg-note">
                {sub === 'theme'
                  ? `行为年份（2010–2026），列为 1–12 月；每行月列宽 = 该年该月实际交易日数（2 月更窄）；一根横条 = 一波，start→climax 实心、climax→end 浅色、◆ = 高潮日；跨年波在相邻两年各画所属段。当前分档「${bucketDef?.label}」${bucketDef?.n} 波；共 22 个主题可选。`
                  : '共 22 行（一行一个主题，各年叠加）；行首数字 = 当前分档波数；不同深浅 = 不同年份；同一行内横条重叠表示多年都落在这段月份。点击横条看明细，点击主题名切到单主题网格。'}
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}

/* ============================ 单主题年份 × 月份网格 ============================ */

function ThemeGrid({
  doc,
  theme,
  bucket,
  onSelectWave,
  onSelectCell,
}: {
  doc: MonthThemeGanttDoc;
  theme: string;
  bucket: GanttBucketKey;
  onSelectWave: (id: string) => void;
  onSelectCell: (theme: string, month: number, year?: number) => void;
}) {
  const waves = useMemo(() => wavesOfTheme(doc, theme, bucket), [doc, theme, bucket]);
  const years = doc.years;
  const rowsH = years.length * ROW_THEME;
  const H = TOP + rowsH + 8;
  const chartW = W - LEFT_THEME - RIGHT;
  const avg = doc.month_avg_td;

  return (
    <svg
      className="mtg-svg"
      viewBox={`0 0 ${W} ${H}`}
      width="100%"
      role="img"
      aria-label={`${theme} 年份×月份甘特图（${waves.length} 波）`}
    >
      <text x={4} y={14} fontSize={11} fontWeight={700} fill="#1f2937">
        {theme} · 年份×月份甘特（{waves.length} 波）
      </text>
      <text x={LEFT_THEME + chartW / 2} y={14} fontSize={10} fill="#566476" textAnchor="middle">
        公历月 1–12（每行月列宽 = 该年该月实际交易日数；行内小字 = 月份）
      </text>
      {years.map((ys, yi) => {
        const y0 = TOP + yi * ROW_THEME;
        const lay = gregLayout(doc.year_td[ys] ?? avg);
        const cy = y0 + ROW_THEME / 2 + 1.5;
        return (
          <g key={ys}>
            <rect
              x={LEFT_THEME}
              y={y0}
              width={chartW}
              height={ROW_THEME}
              fill={yi % 2 ? '#f7f9fb' : '#ffffff'}
            />
            {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => {
              const x0 = LEFT_THEME + (lay.cum[m - 1] / lay.tot) * chartW;
              const mw = (lay.widths[m - 1] / lay.tot) * chartW;
              return (
                <g key={m}>
                  <line
                    x1={x0}
                    y1={y0}
                    x2={x0}
                    y2={y0 + ROW_THEME}
                    stroke="#e7ecf1"
                    strokeWidth={0.8}
                  />
                  {mw >= 15 ? (
                    <text x={x0 + 2} y={y0 + 7.5} fontSize={7} fill="#94a3b8">{m}</text>
                  ) : null}
                  <rect
                    className="mtg-cell-hit"
                    data-grid-cell={`${ys}-${String(m).padStart(2, '0')}`}
                    x={x0}
                    y={y0}
                    width={Math.max(0.5, mw)}
                    height={ROW_THEME}
                    fill="transparent"
                    onClick={() => onSelectCell(theme, m, Number(ys))}
                  >
                    <title>{`${theme} · ${ys} 年 ${m} 月（点击看该月波段）`}</title>
                  </rect>
                </g>
              );
            })}
            <text
              x={LEFT_THEME - 5}
              y={y0 + 12}
              fontSize={10}
              fill="#344054"
              textAnchor="end"
              fontFamily="Consolas,monospace"
            >
              {ys}
            </text>
            {waves.map((w) => {
              const ymin = `${ys}-01-01`;
              const ymax = `${ys}-12-31`;
              const a = w.start > ymin ? w.start : ymin;
              const b = w.end < ymax ? w.end : ymax;
              if (a > b) return null;
              const t = waveTitle(w);
              const xa = gregRect(lay, LEFT_THEME, chartW, a, false);
              const mainEnd = w.climax < b ? w.climax : b;
              const xb = gregRect(lay, LEFT_THEME, chartW, mainEnd, true);
              const ps = w.climax >= a ? gregRect(lay, LEFT_THEME, chartW, w.climax, true) : xa;
              const pe = gregRect(lay, LEFT_THEME, chartW, b, true);
              const cx = (gregRect(lay, LEFT_THEME, chartW, w.climax, false) + gregRect(lay, LEFT_THEME, chartW, w.climax, true)) / 2;
              return (
                <g
                  key={`${ys}-${w.id}`}
                  className="mtg-bar"
                  data-wave={w.id}
                  data-wave-year={ys}
                  role="button"
                  tabIndex={0}
                  aria-label={t}
                  onClick={() => onSelectWave(w.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectWave(w.id);
                    }
                  }}
                >
                  <title>{t}</title>
                  {w.climax >= a ? (
                    <rect
                      x={xa}
                      y={cy - 4}
                      width={Math.max(0.8, xb - xa)}
                      height={8}
                      rx={1.5}
                      fill="#4f46e5"
                    />
                  ) : null}
                  {b > w.climax ? (
                    pe - ps > 0.4 ? (
                      <rect
                        x={ps}
                        y={cy - 4}
                        width={pe - ps}
                        height={8}
                        rx={1.5}
                        fill="#a5b4fc"
                        fillOpacity={0.55}
                      />
                    ) : null
                  ) : null}
                  {w.climax >= a && w.climax <= b ? (
                    <polygon
                      points={`${cx.toFixed(1)},${(cy - 2.6).toFixed(1)} ${(cx + 2.6).toFixed(1)},${cy.toFixed(1)} ${cx.toFixed(1)},${(cy + 2.6).toFixed(1)} ${(cx - 2.6).toFixed(1)},${cy.toFixed(1)}`}
                      fill="#ffffff"
                      stroke="#312e81"
                      strokeWidth={0.7}
                    />
                  ) : null}
                </g>
              );
            })}
          </g>
        );
      })}
      <rect
        x={LEFT_THEME}
        y={TOP}
        width={chartW}
        height={rowsH}
        fill="none"
        stroke="#cbd5e1"
        strokeWidth={1}
      />
    </svg>
  );
}

/* ============================ 22 主题总览 ============================ */

function OverviewGrid({
  doc,
  bucket,
  onSelectWave,
  onSelectTheme,
}: {
  doc: MonthThemeGanttDoc;
  bucket: GanttBucketKey;
  onSelectWave: (id: string) => void;
  onSelectTheme: (name: string) => void;
}) {
  const themes = useMemo(() => sortedThemes(doc), [doc]);
  const lay = useMemo(() => gregLayout(doc.month_avg_td), [doc]);
  const waves = useMemo(() => Object.values(doc.waves).filter((w) => passBucket(w, bucket)), [doc, bucket]);
  const byTheme = useMemo(() => {
    const m = new Map<string, GanttWave[]>();
    for (const t of themes) m.set(t.name, []);
    for (const w of waves) m.get(w.theme)?.push(w);
    for (const arr of m.values()) {
      arr.sort((a, b) => (a.start < b.start ? -1 : a.start > b.start ? 1 : a.id < b.id ? -1 : 1));
    }
    return m;
  }, [themes, waves]);
  const rowsH = themes.length * ROW_OVERVIEW;
  const H = TOP + rowsH + 8;
  const chartW = W - LEFT_OVERVIEW - RIGHT;

  return (
    <svg
      className="mtg-svg"
      viewBox={`0 0 ${W} ${H}`}
      width="100%"
      role="img"
      aria-label="22 主题总览（叠年）"
    >
      <text x={4} y={13} fontSize={11} fontWeight={700} fill="#1f2937">
        22 主题总览 · 一行一个主题，把各年份的波叠在同一行（颜色越深 = 年份越近）
      </text>
      {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => {
        const x0 = LEFT_OVERVIEW + (lay.cum[m - 1] / lay.tot) * chartW;
        const xm = LEFT_OVERVIEW + ((lay.cum[m - 1] + lay.widths[m - 1] / 2) / lay.tot) * chartW;
        return (
          <g key={m}>
            <text x={xm} y={26} fontSize={9} fill="#566476" textAnchor="middle">{m}月</text>
            <line x1={x0} y1={TOP} x2={x0} y2={TOP + rowsH} stroke="#e7ecf1" strokeWidth={0.8} />
          </g>
        );
      })}
      {themes.map((T, ti) => {
        const y0 = TOP + ti * ROW_OVERVIEW;
        const ws = byTheme.get(T.name) ?? [];
        const cy = y0 + ROW_OVERVIEW / 2 + 1;
        return (
          <g key={T.name}>
            <rect
              x={LEFT_OVERVIEW}
              y={y0}
              width={chartW}
              height={ROW_OVERVIEW}
              fill={ti % 2 ? '#f7f9fb' : '#ffffff'}
            />
            <text
              className="mtg-theme-label"
              data-theme-row={T.name}
              x={LEFT_OVERVIEW - 5}
              y={y0 + 12}
              fontSize={10}
              fill="#344054"
              textAnchor="end"
              onClick={() => onSelectTheme(T.name)}
              style={{ cursor: 'pointer' }}
            >
              {T.name}
              <tspan fill="#94a3b8" fontSize={9}> {ws.length}</tspan>
            </text>
            {ws.map((w) => {
              const col = yearColor(w.start.slice(0, 4), doc.years);
              const t = waveTitle(w);
              const xs = gregRect(lay, LEFT_OVERVIEW, chartW, w.start, false);
              const xc = gregRect(lay, LEFT_OVERVIEW, chartW, w.climax, true);
              const xe = gregRect(lay, LEFT_OVERVIEW, chartW, w.end, true);
              const cx = (gregRect(lay, LEFT_OVERVIEW, chartW, w.climax, false) + xc) / 2;
              return (
                <g
                  key={w.id}
                  className="mtg-bar"
                  data-wave={w.id}
                  role="button"
                  tabIndex={0}
                  aria-label={t}
                  onClick={() => onSelectWave(w.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectWave(w.id);
                    }
                  }}
                >
                  <title>{t}</title>
                  {w.climax >= w.start ? (
                    <rect
                      x={xs}
                      y={cy - 3}
                      width={Math.max(0.8, xc - xs)}
                      height={6}
                      rx={1.5}
                      fill={col}
                      fillOpacity={0.88}
                    />
                  ) : null}
                  {xe > xc + 0.4 ? (
                    <rect
                      x={xc}
                      y={cy - 3}
                      width={xe - xc}
                      height={6}
                      rx={1.5}
                      fill={col}
                      fillOpacity={0.34}
                    />
                  ) : null}
                  <polygon
                    points={`${cx.toFixed(1)},${(cy - 2.6).toFixed(1)} ${(cx + 2.6).toFixed(1)},${cy.toFixed(1)} ${cx.toFixed(1)},${(cy + 2.6).toFixed(1)} ${(cx - 2.6).toFixed(1)},${cy.toFixed(1)}`}
                    fill="#ffffff"
                    stroke="#312e81"
                    strokeWidth={0.7}
                  />
                </g>
              );
            })}
          </g>
        );
      })}
      <rect
        x={LEFT_OVERVIEW}
        y={TOP}
        width={chartW}
        height={rowsH}
        fill="none"
        stroke="#cbd5e1"
        strokeWidth={1}
      />
    </svg>
  );
}
