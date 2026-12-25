import { useMemo, useState } from 'react';
import { MONTHS, MonthGrid, TodaySpan, monthFractions, pct } from '../Timeline/trackPrimitives';
import type {
  ThemeAnnualRow,
  AnnualWindow,
  ThemeGranularity,
} from '../../data/timeline/themeAnnualWindow';
import {
  themeKey,
  GRANULARITY_OPTIONS,
  granularityAxis,
  SUB_GRANULARITY_NOTE,
} from '../../data/timeline/themeAnnualWindow';
import {
  seasonalityByTheme,
  SEASONALITY_NOTE,
  isTodayInConcentrationWindow,
} from '../../data/timeline/themeSeasonality';
import {
  clusterMonthLabel,
  clusterSampleLabel,
  clusterSpanLabel,
  clusterYearsLabel,
  windowClustersOf,
  type MonthlyWindowCluster,
} from '../../data/timeline/monthlyWindowClusters';
import { monthFractionRange, themesOverlappingMonth } from '../../data/timeline/firstScreen';
import {
  cmtrRulesetLabel,
  CONFIDENCE_STATUS_LABEL,
  exclusionsLabel,
  nonComparableCount,
  themeWindowAggregationOf,
  themeWindowMissingReason,
  themeWindowRowOf,
  useRowConfidenceDoc,
  vintageStateLabel,
  type RowConfidenceRow,
  type ThemeWindowAggregation,
} from '../../data/timeline/rowConfidence';
import { RowConfidenceBlock } from '../RowConfidence/RowConfidenceBlock';
import { themeColorOf, themeOnsetColorOf } from './themeColors';
import { dayOfYearISO, daysInYear } from '../../utils';

/**
 * 月份轴历史机会地图（2026-12-12 起 = **第一视觉**）。
 *
 * 回答的问题是：**一年中历史上哪些月份反复出现过什么类型的题材炒作**。
 *
 * - 横轴 = 1–12 月；纵轴 = **主题（一主题一行）**，粒度可切换：
 *   `macro` = 大主题（默认，样本厚）· `sub` = 主题材（具体方向，样本薄）。
 * - 每条只画 Research `MAIN_RISE`（主要炒作）在年内的投影；
 *   **不画**完整生命周期 / Decline / End 跨度（那些在主题附页与 CampaignDetail）。
 * - 长周期（跨年、总跨度 > 183 天）只投影**起始月-日**一次，极淡呈现，不铺满首页。
 * - 每个主题下方列出**按起始月聚类的窗口**：月份范围 + n（几个年份）+ 年份摊开。
 *   `n ≤ 2` 一律写「仅出现过 N 年」，不让 2/2 看起来像规律。
 * - 点窗口 → 就地列出那几年具体历史对象 → 可进入 CampaignDetail（链路不再停在主题）。
 * - 点主题行 → 主题附页（按年份列出全部对象）。
 * - Today 只有**一根**贯穿全图的细红线 + 表头一个日期标记；今天所在**月份**有淡色列底。
 *
 * 统计口径：「历史 N 次 / 覆盖 N 个年份 / 窗口 n 年」是**计数事实**，
 * 不是概率、不是胜率、不是推荐分、不是预测；本层不出现任何概率数值或热力色阶。
 */

interface SeasonalMapProps {
  /** 已过滤为「有年内窗口」的主题行（已按 `granularity` 聚合） */
  rows: ThemeAnnualRow[];
  today: string;
  /** 当前展开的主题 key（null = 未展开） */
  openTheme: string | null;
  onOpenTheme: (key: string | null) => void;
  /**
   * 聚合粒度（默认 `macro`）。★ 只是**分组口径**，不新增研究结论。
   * 切换时**必须重置 `openTheme`** —— 换口径后原来的 key 未必存在（由容器负责）。
   */
  granularity?: ThemeGranularity;
  onGranularity?: (g: ThemeGranularity) => void;
  /**
   * ★ 2026-12-12：本月仍在窗的主题数 —— 由容器用 `positionBandOf(mapRows, today)` **只算一次**，
   * 与首屏位置带同源。这里只显示，不另行计算（否则会出现「位置带 12 / 地图 14」）。
   */
  monthThemeCount?: number;
  /**
   * ★ 2026-12-12：窗口下钻 → 进入具体历史对象（CampaignDetail）。
   * 只做导航；解析不了的空实现即可（地图不判断对象是否可打开）。
   */
  onOpenObject?: (id: string, year: number) => void;
}

const LANE_H = 9;
const LANE_GAP = 2;
const ROW_PAD = 5;
const MAX_LANES = 4;

/** 比例 → 「M月D日」（用于共识窗口文案） */
function fracToMD(f: number): string {
  const diy = 365;
  let doy = Math.round(f * diy) + 1;
  if (doy < 1) doy = 1;
  if (doy > diy) doy = diy;
  const D = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
  let m = 1;
  while (m < 12 && doy > D[m]) m += 1;
  return `${m}月${doy - D[m - 1]}日`;
}

/** 车道打包：同主题内不互相遮挡（最多 MAX_LANES 条） */
function packLanes(windows: AnnualWindow[]): { w: AnnualWindow; lane: number }[] {
  const sorted = [...windows].sort((a, b) => a.startFrac - b.startFrac);
  const laneEnds: number[] = [];
  return sorted.map((w) => {
    let lane = laneEnds.findIndex((end) => w.startFrac >= end - 0.002);
    if (lane === -1) {
      if (laneEnds.length < MAX_LANES) {
        laneEnds.push(w.endFrac);
        lane = laneEnds.length - 1;
      } else {
        lane = MAX_LANES - 1;
        laneEnds[lane] = Math.max(laneEnds[lane], w.endFrac);
      }
    } else {
      laneEnds[lane] = w.endFrac;
    }
    return { w, lane };
  });
}

/** 备忘：窗口内对象按年份排序，同一年保留原始顺序（不合并对象） */
function clusterObjects(cluster: MonthlyWindowCluster): {
  key: string;
  year: number;
  object: AnnualWindow['object'];
  window: AnnualWindow;
}[] {
  const seen = new Set<string>();
  const out: { key: string; year: number; object: AnnualWindow['object']; window: AnnualWindow }[] = [];
  for (const w of cluster.windows) {
    const key = `${w.object.campaign_id}@${w.year}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ key, year: w.year, object: w.object, window: w });
  }
  return out.sort((a, b) => a.year - b.year || a.window.startFrac - b.window.startFrac);
}

/**
 * 季节窗口首屏的分母定义展示：保留 Research 的分母口径要点，
 * 不把其中关于绩效 / 命中类指标的细则原文铺到季节首屏。
 */
const SEASONAL_DENOMINATOR_NOTE =
  '全样本历史年份：n = n_years = years 列表长度；仅完整已结束月份；序列两端都要有收盘（完整原文见 source_ref）。';

/** 主题窗口没有聚合行时的可读原因（只解释缺失，不猜测数值） */
function themeWindowMissingNote(code: string, themeLabel: string, startMonth: number): string {
  if (code === 'THEME_NOT_A_MACRO_THEME') {
    return `该行（${themeLabel}）未归属宏观主题或当前不是宏观粒度，因此不参与 CMTR v2 主题窗口聚合。`;
  }
  if (code === 'NO_CMTR_MAPPED_BOARD_FOR_THEME') {
    return `该宏观主题（${themeLabel}）下没有经 CMTR v2 解析到本主题的板块窗口；NEEDS_REVIEW / EXCLUDE / 未解析板块保持不映射，不按名称模糊匹配，也不把宏观主题硬套到板块指数。`;
  }
  if (code === 'NO_CMTR_MAPPED_BOARD_FOR_THIS_THEME_MONTH') {
    return `该宏观主题（${themeLabel}）存在经 CMTR v2 解析的板块窗口，但不覆盖本窗口的起始 ${startMonth} 月；不借用其它月份的板块窗口凑数。`;
  }
  return `主题窗口聚合产物中没有「${themeLabel} · 起始 ${startMonth} 月」这一行。`;
}

/**
 * 窗口展开层的「行级可信度」。
 * ★ 有 CMTR 聚合行 → 显示聚合口径 / 参与板块数 / 参与板块覆盖年份（去重后）/ 去重说明 / vintage 状态；
 *   无行级数据 → 如实 UNKNOWN + missing_reason；**不得**把 comparableYears 当作分母 / n。
 * ★★ 两个计数口径必须区分（2026-12-26）：
 *   · 本窗口历史对象数 = Product 侧该窗口内的历史记录条数（data-window-object-count）；
 *   · 参与板块覆盖年份（去重后） = Research CMTR 聚合行各参与板块 years 取并集后的年份数
 *     （data-row-coverage-years）—— 不是「出现过 N 次」、不是对象计数、不是分母，
 *     与本窗口历史对象数不可比较、不可相加。
 */
function WindowRowConfidence({
  row,
  missingReasonCode,
  loading,
  failed,
  themeLabel,
  startMonth,
  windowObjectCount,
  windowYearCount,
  themeComparableYears,
}: {
  row: RowConfidenceRow | null;
  missingReasonCode: string | null;
  loading: boolean;
  failed: boolean;
  themeLabel: string;
  startMonth: number;
  windowObjectCount: number;
  windowYearCount: number;
  themeComparableYears: number;
}) {
  const agg: ThemeWindowAggregation | null = row ? themeWindowAggregationOf(row) : null;
  const reasonCode = missingReasonCode ?? 'NO_ROW_DATA_FOR_THIS_THEME_WINDOW';
  return (
    <div
      className="sm-wd-rc"
      data-window-row-confidence={row ? row.confidence_status : 'UNKNOWN'}
      data-window-row-confidence-loading={loading ? '1' : undefined}
      data-window-row-missing-reason={row ? undefined : reasonCode}
    >
      <p className="sm-wd-rc-title">
        <strong>行级可信度（Research Stage B · 主题窗口 CMTR 聚合）</strong>
      </p>
      {loading ? (
        <p className="sm-wd-rc-note">正在加载行级可信度…</p>
      ) : failed ? (
        <p className="sm-wd-rc-note" role="alert">
          行级可信度加载失败 —— 这不代表没有数据；刷新后重试。这里不显示猜测值。
        </p>
      ) : row ? (
        <>
          {agg ? (
            <div className="sm-wd-agg" data-theme-window-aggregation="1">
              <p className="sm-wd-rc-line">
                聚合口径：{cmtrRulesetLabel(agg.cmtrRuleset)}{' '}
                <code>{agg.cmtrRuleset ?? 'UNKNOWN'}</code>
                {' · '}参与板块 <strong>{agg.participatingBoardCount}</strong> 个：
                {agg.participatingBoards.length > 0
                  ? agg.participatingBoards.join('、')
                  : 'UNKNOWN'}
              </p>
              <p className="sm-wd-rc-line sm-wd-count-note" data-row-coverage-years-note="1">
                参与板块覆盖年份（{agg.participatingBoardCount} 个板块去重后）：
                <strong
                  data-row-coverage-years={
                    agg.nYearsAfterDedup === null ? undefined : String(agg.nYearsAfterDedup)
                  }
                >
                  {agg.nYearsAfterDedup ?? 'UNKNOWN'}
                </strong>
                {' '}—— 指参与板块（
                {agg.participatingBoards.length > 0
                  ? agg.participatingBoards.join('、')
                  : 'UNKNOWN'}
                ）各自覆盖年份取并集后的年份数；
                <strong>
                  不是「出现过 {agg.nYearsAfterDedup ?? 'N'} 次」、不是对象计数、不是分母
                </strong>
                。它与本窗口历史对象数 {windowObjectCount} 条（覆盖 {windowYearCount} 个年份）口径不同，
                <strong>两者不可比较、不可相加</strong>。
              </p>
              <p className="sm-wd-rc-line" data-dedup-detail="1">
                去重说明：{agg.dedupRule ?? 'UNKNOWN'}
                {' '}去重前各板块覆盖年份数之和（未去重，仅说明去重量）= <strong>{agg.sumBoardNYearsBeforeDedup ?? 'UNKNOWN'}</strong>
                {' → '}去重后行级覆盖年份数 = <strong>{agg.nYearsAfterDedup ?? 'UNKNOWN'}</strong>
                {'（'}合并重复年份计数 {agg.duplicateYearOccurrencesRemoved ?? 'UNKNOWN'}{'）'}
              </p>
              {agg.yearContributors.length > 0 ? (
                <details className="sm-wd-agg-years">
                  <summary>
                    年份 → 贡献板块（去重后 {agg.yearContributors.length} 年）
                  </summary>
                  <ul>
                    {agg.yearContributors.map((yc) => (
                      <li key={yc.year}>
                        <strong>{yc.year}</strong>：{yc.boards.join('、') || 'UNKNOWN'}
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </div>
          ) : null}
          <RowConfidenceBlock
            row={row}
            nLabel="行级覆盖年份（去重后）"
            comparableNLabel="可比 n（本行为计数描述，不是比例分母）"
          />
        </>
      ) : (
        <>
          <p className="sm-wd-rc-line">
            行级可信度：<strong>UNKNOWN（不知道）</strong>
            {' · '}missing_reason：<code>{reasonCode}</code>
          </p>
          <p className="sm-wd-rc-line">
            行级覆盖年份数：<strong>UNKNOWN</strong>
            {' · '}分母定义：<strong>UNKNOWN</strong>
            {' · '}排除项：<strong>UNKNOWN</strong>
            {' · '}不可比较观察数：<strong>UNKNOWN</strong>
          </p>
          <p className="sm-wd-rc-note">
            该主题窗口（{themeLabel} · 起始 {startMonth} 月）没有 CMTR v2 聚合行级口径：
            {themeWindowMissingNote(reasonCode, themeLabel, startMonth)}
            {' '}本窗口历史对象数 = {windowObjectCount} 条（覆盖 {windowYearCount} 个年份），
            主题行 comparableYears = {themeComparableYears}（该主题全部历史年份数，不是本窗口计数）。
            两者都只是 Product 侧计数事实，<strong>不是分母，也不得当作行级覆盖年份数</strong>。
          </p>
        </>
      )}
      {row ? (
        <p className="sm-wd-rc-note" data-comparable-years-not-denominator="1">
          主题行 ThemeAnnualRow.comparableYears = {themeComparableYears}（该主题全部历史年份数，不是本窗口计数）
          只是 Product 侧覆盖年份数，<strong>不是分母，也不得当作行级覆盖年份数</strong>。
        </p>
      ) : null}
    </div>
  );
}

export function SeasonalMap({
  rows,
  today,
  openTheme,
  onOpenTheme,
  granularity = 'macro',
  onGranularity,
  monthThemeCount,
  onOpenObject,
}: SeasonalMapProps) {
  // ★ 年内时间集中度（**纯计数**派生；不新增研究结论、不给强度）
  const seasonality = useMemo(() => seasonalityByTheme(rows), [rows]);
  // ★ 行级可信度：图案窗口派生（24 KB）与原 6 条 top_windows 展示，按需懒加载
  const { doc: patternDoc, state: patternState } = useRowConfidenceDoc('pattern_discovery_summary');
  // ★ 月份轴主题窗口的 CMTR v2 聚合行级派生（按需懒加载；不进首屏静态 bundle）
  const { doc: themeWindowDoc, state: themeWindowState } = useRowConfidenceDoc('theme_window');
  // ★ 窗口聚类（按起始月；n = 年份数）
  const clustersByTheme = useMemo(() => {
    const m = new Map<string, MonthlyWindowCluster[]>();
    for (const row of rows) m.set(themeKey(row), windowClustersOf(row));
    return m;
  }, [rows]);
  const monthThemes = useMemo(() => {
    const { from, to } = monthFractionRange(today);
    return themesOverlappingMonth(rows, today).map((r) => {
      const regular = r.windows.some(
        (w) => w.kind === 'window' && w.startFrac <= to && w.endFrac >= from,
      );
      return { label: r.label, regular };
    });
  }, [rows, today]);
  const todayMonth = Number(today.slice(5, 7));
  // Today 的年内位置（月-日）：季节性地图的横轴是「一年」，与具体年份无关
  const todayFrac = useMemo(() => {
    const y = Number(today.slice(0, 4));
    return (dayOfYearISO(today) - 1) / daysInYear(y);
  }, [today]);
  // 今天所在月份在轨道上的区间（淡色列底，不是热力色阶）
  const nowMonth = useMemo(() => {
    const fracs = monthFractions(2025);
    const i = Math.min(Math.max(todayMonth, 1), 12) - 1;
    const from = fracs[i];
    const to = i < 11 ? fracs[i + 1] : 1;
    return { from, to };
  }, [todayMonth]);

  // 展开的窗口：key = `${themeKey}|${cluster.key}`（本地交互，不改主题附页状态）
  const [openClusterKey, setOpenClusterKey] = useState<string | null>(null);

  const packed = useMemo(
    () => rows.map((row) => ({ row, items: packLanes(row.windows) })),
    [rows],
  );

  return (
    <section className="seasonal-block" aria-label="月份轴历史机会地图">
      <div className="seasonal-head">
        <h2 className="seasonal-title">月份轴历史机会地图</h2>
        <p className="seasonal-sub">
          横轴 1–12 月 · 一行一个{granularityAxis(granularity)}：条形是该主题历史
          <strong>主要炒作</strong>在年内的投影；条形下方是「起始月窗口」——
          <strong>n = 出现在几个年份</strong>，年份逐条摊开，<strong>n ≤ 2 一律写「仅出现过」</strong>。
          这是计数事实，不是概率。
        </p>

        {/* ★ 粒度切换（ThreeC 1.2 · Usage-Driven）
            用户的原话：「很多小主题，比如煤炭、电力、流感疫苗、文化传媒……现在是大主题展示，
            如何能在地图上加入小主题呢」。
            ★ 这只是**换一个分组口径看同一份研究事实** —— 不新增对象、不新增结论；
              样本薄的告警写在 SUB_GRANULARITY_NOTE 里，与切换控件同显。 */}
        <div className="sm-gran" role="group" aria-label="聚合粒度">
          <span className="sm-gran-cap">纵轴口径</span>
          {GRANULARITY_OPTIONS.map((o) => (
            <button
              key={o.value}
              type="button"
              className={`sm-gran-btn${granularity === o.value ? ' on' : ''}`}
              aria-pressed={granularity === o.value}
              onClick={() => {
                if (granularity !== o.value) onGranularity?.(o.value);
              }}
            >
              {o.label}
            </button>
          ))}
        </div>

        <p className="seasonal-legend">
          <span className="lg win">主要炒作窗口</span>
          <span className="lg onset">长周期起始（仅标起点）</span>
          <span className="lg rc">Research Candidate</span>
          <span className="lg band">年内集中区间</span>
          <span className="lg now">Today</span>
          <span className="lg-note">柱子颜色 = 该行大主题（分类，不表示强弱 / 涨跌）</span>
        </p>
        {typeof monthThemeCount === 'number' && (
          <p className="seasonal-month-count" data-month-theme-count={monthThemeCount}>
            本月（{todayMonth} 月）在窗主题 <strong>{monthThemeCount}</strong> 个（共 {rows.length} 个主题行；
            与首屏位置带<strong>同一计数</strong>）
            {monthThemes.length > 0 ? (
              <span className="seasonal-month-themes" data-month-themes="1">
                ：{monthThemes.map((t) => `${t.label}${t.regular ? '' : '（长周期起始）'}`).join(' · ')}
              </span>
            ) : null}
          </p>
        )}
      </div>

      <div className="seasonal-scroll">
        <div className="seasonal-map">
          {/* 月份表头 + 唯一的 Today 日期标记 */}
          <div className="sm-month-row">
            <div className="sm-axis">{granularityAxis(granularity)}</div>
            <div className="sm-months">
              {monthFractions(2025).map((f, i) => (
                <span
                  key={i}
                  className={`month-label${i + 1 === todayMonth ? ' is-now' : ''}`}
                  style={{ left: pct(f) }}
                >
                  {MONTHS[i]}
                </span>
              ))}
              <span className="sm-today-mark" style={{ left: pct(todayFrac) }}>
                {today.slice(5)}
              </span>
            </div>
          </div>

          {packed.map(({ row, items }) => {
            const lanes = Math.max(
              1,
              Math.min(items.reduce((m, x) => Math.max(m, x.lane + 1), 1), MAX_LANES),
            );
            const key = themeKey(row);
            const sea = seasonality.get(row.label);
            const open = openTheme === key;
            const clusters = clustersByTheme.get(key) ?? [];
            // 每个大主题一个分类色（颜色只表示「属于哪个主题」，不表示强弱 / 涨跌）
            const rowColor = themeColorOf(row.theme);
            const rowOnsetColor = themeOnsetColorOf(row.theme);
            const activeCluster = clusters.find((c) => `${key}|${c.key}` === openClusterKey) ?? null;
            return (
              <div key={key} className="sm-theme-group">
                <div
                  className={`sm-row${open ? ' on' : ''}`}
                  data-theme={row.theme}
                  data-month-axis="1"
                  onClick={() => onOpenTheme(open ? null : key)}
                  role="button"
                  tabIndex={0}
                  aria-expanded={open}
                  title="查看该主题的历史年度明细"
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onOpenTheme(open ? null : key);
                    }
                  }}
                >
                  <div className="sm-rmain">
                    <div className="sm-axis">
                      <span className="sm-theme">{row.label}</span>
                      <span className="sm-stat">
                        历史 {row.occurrences} 次 · {row.comparableYears} 年
                        {sea && sea.band
                          ? ` · ${sea.concentrated ? '集中' : '最多'} ${sea.band.from}–${sea.band.to}（${sea.inBand}/${sea.windowCount}）`
                          : ''}
                        {/* ★ 时间集中度：**纯计数**。达到判据者加标记，但不给强度 / 评分 */}
                        {sea?.concentrated && (
                          <span className="sm-seasonal-flag" title={SEASONALITY_NOTE}>
                            年内集中
                          </span>
                        )}
                        {/* ★★ 「今天是否落在窗口内」—— 项目落脚点在**时间**，这是最直接的兑现。
                            ★ 只在**已达集中判据**时才有意义（未达判据时 band 只是「覆盖最多的两个月」，
                              据此说「在窗口内」会过度声称）。
                            ★ 纯日期比较：在 / 不在，**不含**概率、强度、排序或「值得关注」。 */}
                        {sea && isTodayInConcentrationWindow(sea, today) && (
                          <span
                            className="sm-in-window"
                            title={
                              `今天 ${today.slice(5)} 落在该主题的年内集中窗口 ` +
                              `${sea.band!.from} ~ ${sea.band!.to} 之内` +
                              `（${sea.windowCount} 个年内窗口中的 ${sea.inBand} 个在此区间）`
                            }
                          >
                            今天在窗口内
                          </span>
                        )}
                      </span>
                    </div>
                    <div
                      className="sm-track"
                      style={{ height: lanes * LANE_H + (lanes - 1) * LANE_GAP + ROW_PAD * 2 }}
                    >
                      {/* 今天所在月份：淡色列底（不是热力色阶，只标位置） */}
                      <span
                        className="sm-now-col"
                        aria-hidden="true"
                        style={{
                          left: pct(nowMonth.from),
                          width: pct(Math.max(nowMonth.to - nowMonth.from, 0.004)),
                        }}
                      />
                      <MonthGrid year={2025} />
                      {/* ★★ 集中区间：该主题年内窗口**最集中的约两个月**。
                          ★ 与行内文字「集中 X–Y（M/N 个）」**同源**（同一 `bandFrac`）——
                            避免「画的带」与「说的计数」不一致。
                          ★ 未达到集中判据时**也画**（它就是覆盖最多窗口的那个区间），
                            只是文字里不叫「集中」、也不加标记。 */}
                      {sea?.bandFrac && (
                        <span
                          className={`sm-band${sea.concentrated ? ' concentrated' : ''}`}
                          title={
                            sea.concentrated
                              ? `年内窗口 ${sea.windowCount} 个，其中 ${sea.inBand} 个落在 ${sea.band!.from} ~ ${sea.band!.to}`
                              : `覆盖窗口最多的两个月：${sea.band!.from} ~ ${sea.band!.to}（${sea.windowCount} 个中的 ${sea.inBand} 个）`
                          }
                          style={{
                            left: pct(sea.bandFrac.startFrac),
                            width: pct(Math.max(sea.bandFrac.endFrac - sea.bandFrac.startFrac, 0.004)),
                          }}
                        />
                      )}
                      {items.map(({ w, lane }) => {
                        const isRc = w.object.kind === 'candidate';
                        const cls = ['sm-bar', w.kind === 'onset' ? 'onset' : 'win', isRc ? 'rc' : '']
                          .filter(Boolean)
                          .join(' ');
                        const tip =
                          w.kind === 'onset'
                            ? `${w.object.title} · ${w.year}（长周期起始，真实区间 ${w.mainRise?.start} → ${w.mainRise?.end}）`
                            : `${w.object.title} · ${w.year}（主要炒作 ${w.mainRise?.start} → ${w.mainRise?.end}）`;
                        return (
                          <span
                            key={`${w.object.campaign_id}@${w.year}`}
                            className={cls}
                            title={tip}
                            role={onOpenObject ? 'button' : undefined}
                            tabIndex={onOpenObject ? 0 : undefined}
                            onClick={(e) => {
                              if (!onOpenObject) return;
                              e.stopPropagation();
                              onOpenObject(w.object.campaign_id, w.year);
                            }}
                            onKeyDown={(e) => {
                              if (!onOpenObject) return;
                              if (e.key === 'Enter' || e.key === ' ') {
                                e.preventDefault();
                                e.stopPropagation();
                                onOpenObject(w.object.campaign_id, w.year);
                              }
                            }}
                            style={{
                              left: pct(w.startFrac),
                              width: pct(Math.max(w.endFrac - w.startFrac, 0.004)),
                              top: ROW_PAD + lane * (LANE_H + LANE_GAP),
                              height: LANE_H,
                              // Research Candidate 保持「未晋升」语义：透明填充 + 该主题色虚线描边
                              ...(isRc
                                ? { borderColor: rowColor }
                                : { background: w.kind === 'onset' ? rowOnsetColor : rowColor }),
                            }}
                          />
                        );
                      })}
                    </div>
                  </div>

                  {/* ★ 月份轴窗口：把「哪几个月 / 哪几年 / 几年样本」摊开在行内。
                      ★ n ≤ 2 用虚线胶囊 + 「仅出现过」表述；不出现热力色阶与概率数值。 */}
                  <div
                    className="sm-cluster-strip"
                    onClick={(e) => e.stopPropagation()}
                    onKeyDown={(e) => e.stopPropagation()}
                  >
                    {clusters.length > 0 ? (
                      clusters.map((c) => {
                        const ck = `${key}|${c.key}`;
                        const active = openClusterKey === ck;
                        const spanNote = clusterSpanLabel(c);
                        return (
                          <button
                            key={c.key}
                            type="button"
                            className={`sm-cluster${c.thin ? ' is-thin' : ''}${active ? ' is-open' : ''}`}
                            data-window-cluster="1"
                            data-cluster-start={c.startMonth}
                            data-cluster-n={c.n}
                            aria-expanded={active}
                            onClick={() => setOpenClusterKey(active ? null : ck)}
                            title={`${clusterMonthLabel(c)} · ${clusterSampleLabel(c)} · 年份 ${clusterYearsLabel(c)}`}
                          >
                            <span className="sm-c-months">{clusterMonthLabel(c)}</span>
                            <span className="sm-c-n">{clusterSampleLabel(c)}</span>
                            <span className="sm-c-years">{clusterYearsLabel(c)}</span>
                            {spanNote ? <span className="sm-c-span">{spanNote}</span> : null}
                          </button>
                        );
                      })
                    ) : (
                      <span className="sm-cluster-empty">
                        年内无常规窗口（长周期仅标起始，不按季节窗口计数）
                      </span>
                    )}
                  </div>
                </div>

                {activeCluster && (
                  <div className="sm-cluster-detail" data-window-detail="1">
                    <div className="sm-wd-head">
                      <strong className="sm-wd-title">
                        {row.label} · {clusterMonthLabel(activeCluster)}
                      </strong>
                      <span
                        className="sm-wd-object-count"
                        data-window-object-count={activeCluster.occurrences}
                        data-window-year-count={activeCluster.n}
                      >
                        本窗口历史对象数 <strong>{activeCluster.occurrences}</strong> 条（覆盖{' '}
                        <strong>{activeCluster.n}</strong> 个年份）
                      </span>
                      <span className="sm-wd-years">年份：{clusterYearsLabel(activeCluster)}</span>
                      <button
                        type="button"
                        className="sm-wd-close"
                        onClick={() => setOpenClusterKey(null)}
                      >
                        收起
                      </button>
                    </div>
                    {(() => {
                      const themeRow = themeWindowRowOf(
                        themeWindowDoc,
                        row.themeId,
                        activeCluster.startMonth,
                      );
                      const missingReasonCode = themeRow
                        ? null
                        : themeWindowMissingReason(
                            themeWindowDoc,
                            row.themeId,
                            activeCluster.startMonth,
                          ) ?? 'NO_ROW_DATA_FOR_THIS_THEME_WINDOW';
                      return (
                        <WindowRowConfidence
                          row={themeRow}
                          missingReasonCode={missingReasonCode}
                          loading={themeWindowState === 'loading'}
                          failed={themeWindowState === 'failed'}
                          themeLabel={row.label}
                          startMonth={activeCluster.startMonth}
                          windowObjectCount={activeCluster.occurrences}
                          windowYearCount={activeCluster.n}
                          themeComparableYears={row.comparableYears}
                        />
                      );
                    })()}
                    <ul className="sm-wd-list">
                      {clusterObjects(activeCluster).map(({ key: ok, year, object, window }) => (
                        <li key={ok} className="sm-wd-item">
                          <span className="sm-wd-year">{year}</span>
                          <span className="sm-wd-name">
                            {object.kind === 'candidate' && <em className="rc-badge">RC</em>}
                            {object.title}
                          </span>
                          <span className="sm-wd-dates">
                            {window.segStart}
                            {window.segEnd ? ` → ${window.segEnd}` : ''}
                          </span>
                          {onOpenObject ? (
                            <button
                              type="button"
                              className="sm-wd-open"
                              onClick={() => onOpenObject(object.campaign_id, year)}
                            >
                              查看历史案例 →
                            </button>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                    <p className="sm-wd-note">
                      {activeCluster.span >= 4
                        ? `该窗口跨 ${activeCluster.span} 个月，时长跨度较大，不构成集中窗口；`
                        : ''}
                      只列该窗口内已登记的 {activeCluster.occurrences} 条历史记录（本窗口历史对象数）；
                      本窗口覆盖年份数 = {activeCluster.n}（{clusterYearsLabel(activeCluster)}，同年多个对象仍记 1 年）。
                      不构成概率、胜率或预测，也不代表明年仍会出现。
                    </p>
                  </div>
                )}
              </div>
            );
          })}

          {/* 贯穿整张地图的**唯一** Today 细红线 */}
          <div className="sm-today-layer" aria-hidden="true">
            <TodaySpan frac={todayFrac} />
          </div>
        </div>
      </div>

      {/* ★★ Research 行级可信度：季节窗口（Stage B 只覆盖 6 个行业板块 top_windows）
          ★ 只展示行级可信度字段；不渲染任何绩效数值，也不把 hit_rate / oos 之类结论带入首屏。 */}
      <div className="sm-rc-patterns" data-pattern-rows="1">
        <h3 className="sm-rc-patterns-title">
          Research 行级可信度 · 季节窗口（<code>pattern_discovery_summary</code> · 6 条 top_windows）
        </h3>
        <p className="sm-rc-patterns-note">
          本区保留原 6 个<strong>板块 / 概念</strong>窗口（5 个行业板块 + 1 个概念篮子）的逐窗口行级口径。
          上方月份轴的<strong>主题行窗口</strong>另读 CMTR v2 聚合派生 <code>row_confidence_theme_window_v2</code>：
          只聚合经 CMTR v2（v1 精确同名 + 仅 EXACT 显式板块映射）解析到宏观主题的板块窗口并按年份去重；
          NEEDS_REVIEW / EXCLUDE 不映射，没有映射的窗口仍如实显示 UNKNOWN
          （不拿产物级计数或 comparableYears 顶替）。本区只展示行级可信度字段
          （n / 分母 / 排除项 / 不可比较观察数 / vintage），不渲染任何绩效数值。
        </p>
        {patternState === 'loading' ? (
          <p className="sm-rc-patterns-state">正在加载行级可信度…</p>
        ) : patternState === 'failed' ? (
          <p className="sm-rc-patterns-state" role="alert">
            行级可信度加载失败 —— 这不代表没有数据；刷新后重试。
          </p>
        ) : patternDoc ? (
          <>
            {(() => {
              const cov = patternDoc.coverage as
                | { rows_missing_expected?: { expected_total?: number; missing_count?: number; present?: number; reason?: string }[] }
                | undefined;
              const gap = cov?.rows_missing_expected?.[0];
              if (!gap) return null;
              return (
                <p className="sm-rc-patterns-state" data-pattern-coverage-gap="1">
                  覆盖缺口：本 payload 只收录 <strong>{gap.present ?? 0}</strong> / {gap.expected_total ?? 'UNKNOWN'} 个当前窗口，
                  另 <strong>{gap.missing_count ?? 'UNKNOWN'}</strong> 个窗口不在 payload 中（<code>{gap.reason ?? 'NOT_PROVIDED'}</code>）
                  → 没有行级口径，不在本区伪造展示。
                </p>
              );
            })()}
            <ul className="sm-rc-pattern-list">
            {patternDoc.rows.map((r) => {
              const board = String(r.row_key?.board ?? '未标注板块');
              const month = r.row_key?.month;
              const pid = String(r.row_key?.pattern_id ?? `${board}-${String(month)}`);
              const nc = nonComparableCount(r);
              return (
                <li
                  key={pid}
                  className={`sm-rc-pattern rc-${r.confidence_status.toLowerCase()}`}
                  data-pattern-id={pid}
                  data-row-confidence={r.confidence_status}
                  data-vintage-state={r.vintage_state}
                >
                  <details className="sm-rc-pattern-detail">
                    <summary className="sm-rc-pattern-summary">
                      <strong>{board}</strong> · {String(month)} 月 · 行级 n = {r.n ?? 'UNKNOWN'} ·
                      行级可信度 {CONFIDENCE_STATUS_LABEL[r.confidence_status]}（{r.confidence_status}）·
                      vintage：{vintageStateLabel(r.vintage_state)}
                    </summary>
                    <RowConfidenceBlock row={r} denominatorNote={SEASONAL_DENOMINATOR_NOTE} />
                    {r.exclusions === null ? (
                      <p className="rc-note">排除项：{exclusionsLabel(r)}</p>
                    ) : null}
                  </details>
                </li>
              );
            })}
            </ul>
          </>
        ) : null}
      </div>

      {/* ★ 时间集中度的语义边界：与标注同显，避免被读成「明年也会」 */}
      <p className="seasonal-hint sm-seasonality-note">{SEASONALITY_NOTE}</p>

      {/* ★★ 主题材粒度的样本边界：只在切到 `sub` 时出现，避免薄样本被读成结论 */}
      {granularity === 'sub' && (
        <p className="seasonal-hint sm-granularity-note">{SUB_GRANULARITY_NOTE}</p>
      )}

      <p className="seasonal-hint">
        点窗口 → 展开那几年的具体历史对象（可进入完整案例）；点主题行 → 按年份查看该主题全部明细。
      </p>
    </section>
  );
}
