/**
 * StageReplayStrip —— 全局位置上的「当前状态」紧凑状态条（S4 阶段回放）。
 *
 * 语义硬约束（见 AGENTS.md §5 / §5.2 与 docs/DESIGN_RESEARCH_DELIVERY_REBUILD_v0_2.md）：
 * - 属全局位置，**不得渲染进任何历史波段的详情面板**；
 * - 页面固定声明：这是状态描述，不是信号；数据截止 2026-12-30，需要更新历史库才能往后走；
 * - 只展示 Research 已判定的状态与行级可信度；不出现买卖措辞 / 评分 / 排名 / 概率 / 预测；
 * - 首屏只放一条紧凑状态条，甘特图仍是第一视觉；簇明细默认折叠，展开后默认只显示非「未启动」簇。
 *
 * 加载：索引 `stage_replay_index` 懒加载（约 69 KB）；簇明细与切换日期时按年份加载
 * `stage_replay_year_YYYY`（选哪年加载哪年），95,297 行不进首屏 bundle。
 */
import { useEffect, useMemo, useState } from 'react';
import {
  STAGE_REPLAY_DISCLAIMER,
  clusterDaysOfYear,
  formatStageReplayNumber,
  formatStageReplayPercent,
  marketDayFromTuple,
  marketDayOfYear,
  nextTradingDate,
  prevTradingDate,
  resolveStageReplayDate,
  sortStageReplayClusters,
  stageReplayClusterDayConfidence,
  stageReplayMarketDayConfidence,
  useStageReplayIndex,
  useStageReplayYear,
  yearOfDate,
  type StageReplayClusterDay,
  type StageReplayDateResolution,
  type StageReplayIndexDoc,
  type StageReplayMarketDay,
} from '../../data/timeline/stageReplay';

const PAGE_SIZE = 30;

function clusterConfidenceShort(row: StageReplayClusterDay): string {
  if (row.confidence === 'UNKNOWN') {
    return '首次观测，无历史 track 可迁移（阶段仅为出生状态）';
  }
  if (row.confidence === 'PARTIAL') {
    const bits: string[] = [];
    if (row.nLimitUp <= 2) bits.push(`n=${row.nLimitUp}≤2 样本薄`);
    if (row.trackAge <= 2) bits.push(`track_age=${row.trackAge}≤2`);
    if (row.forced) bits.push('状态机校正');
    if (row.rawIllegal) bits.push('原始阈值阶段非法');
    return bits.join('；') || '样本薄';
  }
  return `n=${row.nLimitUp}，track_age=${row.trackAge}`;
}

function stageClass(stage: string): string {
  if (stage === '高潮') return 'is-climax';
  if (stage === '扩散') return 'is-diffusion';
  if (stage === '启动') return 'is-start';
  if (stage === '衰退') return 'is-decline';
  return 'is-unstarted';
}

function DateConfidenceLine({
  index,
  row,
}: {
  index: StageReplayIndexDoc;
  row: StageReplayMarketDay;
}) {
  const artifactKey = `stage_replay_year_${yearOfDate(row.date)}`;
  const rc = stageReplayMarketDayConfidence(index, row, artifactKey);
  return (
    <p
      className="sr-rowconf"
      data-stage-replay-date-confidence={rc.confidence_status}
      data-row-confidence-status={rc.confidence_status}
      data-row-confidence-n={String(rc.n)}
      data-row-confidence-comparable-n={rc.comparable_n === null ? '' : String(rc.comparable_n)}
      data-row-confidence-denominator={rc.denominator_status}
      data-row-confidence-verification={rc.verification}
      data-row-confidence-missing-reason={rc.missing_reason ?? ''}
    >
      日期行可信度：<strong>{rc.confidence_status}</strong>
      {' · '}n=<b>{rc.n}</b>（单日对象）
      {' · '}可比 n=<b>{rc.comparable_n === null ? '—' : rc.comparable_n}</b>
      {' · '}分母 <code>{rc.denominator_status}</code>
      {' · '}verification <code>{rc.verification}</code>
      {rc.missing_reason ? (
        <>
          {' · '}missing_reason <code>{rc.missing_reason}</code>
        </>
      ) : null}
      {rc.payload_gaps.length > 0 ? (
        <>
          {' · '}缺口：
          {rc.payload_gaps.map((g) => `${g.field ?? '字段'}=${g.reason ?? '未知'}`).join('、')}
        </>
      ) : null}
    </p>
  );
}

function ClusterRow({ doc, row }: { doc: Parameters<typeof stageReplayClusterDayConfidence>[0]; row: StageReplayClusterDay }) {
  const rc = stageReplayClusterDayConfidence(doc, row, `stage_replay_year_${yearOfDate(row.date)}`);
  const confClass =
    row.confidence === 'COMPLETE'
      ? 'is-complete'
      : row.confidence === 'PARTIAL'
        ? 'is-partial'
        : 'is-unknown';
  return (
    <tr
      className="sr-cluster-row"
      data-cluster-row={row.objectId}
      data-cluster-stage={row.stage}
      data-cluster-confidence={row.confidence}
      data-row-confidence-status={rc.confidence_status}
      data-row-confidence-n={String(rc.n)}
      data-row-confidence-comparable-n={String(rc.comparable_n)}
      data-row-confidence-missing-reason={rc.missing_reason ?? ''}
    >
      <td>
        <code>{row.objectId}</code>
        <span className="sr-muted"> #{row.clusterIdx}</span>
      </td>
      <td>
        <span className={`sr-stage-chip ${stageClass(row.stage)}`}>{row.stage}</span>
      </td>
      <td className="sr-num">{formatStageReplayNumber(row.H)}</td>
      <td className="sr-num">{formatStageReplayNumber(row.lianbanCount)}</td>
      <td className="sr-num">{formatStageReplayNumber(row.nLimitUp)}</td>
      <td className="sr-num">{formatStageReplayNumber(row.levels)}</td>
      <td className="sr-num">{formatStageReplayNumber(row.trackAge)}</td>
      <td>
        <span className="sr-muted">
          {row.prevStage} → {row.stage}
          {row.rawStage !== row.stage ? `（raw ${row.rawStage}）` : ''}
        </span>
        {row.forced ? <span className="sr-tag">状态机校正</span> : null}
        {row.rawIllegal ? <span className="sr-tag">raw 非法</span> : null}
        {row.newTrack ? <span className="sr-tag">首次观测</span> : null}
        {row.isClimax ? <span className="sr-tag">簇内高潮</span> : null}
      </td>
      <td>
        <span className={`sr-conf-chip ${confClass}`}>{row.confidence}</span>
        <span className="sr-conf-note">
          n={rc.n} · {clusterConfidenceShort(row)}
        </span>
      </td>
    </tr>
  );
}

export function StageReplayStrip() {
  const { doc: index, state: indexState } = useStageReplayIndex();
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [resolution, setResolution] = useState<StageReplayDateResolution | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [needYear, setNeedYear] = useState<string | null>(null);
  const [includeUnstarted, setIncludeUnstarted] = useState(false);
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);

  const { doc: yearDoc, state: yearState } = useStageReplayYear(needYear);

  useEffect(() => {
    if (index && selectedDate === null) setSelectedDate(index.latest.date);
  }, [index, selectedDate]);

  const date = selectedDate ?? index?.latest.date ?? null;
  const year = date ? yearOfDate(date) : null;
  const isLatest = Boolean(index && date === index.latest.date);

  const marketRow: StageReplayMarketDay | null = useMemo(() => {
    if (!index || !date) return null;
    if (isLatest) {
      return marketDayFromTuple(index.fields.market_day, index.latest.market);
    }
    if (yearDoc && yearDoc.year === yearOfDate(date)) {
      return marketDayOfYear(yearDoc, date);
    }
    return null;
  }, [index, date, isLatest, yearDoc]);

  const clusters: StageReplayClusterDay[] = useMemo(() => {
    if (!detailsOpen || !yearDoc || !date || yearDoc.year !== yearOfDate(date)) return [];
    return clusterDaysOfYear(yearDoc, date);
  }, [detailsOpen, yearDoc, date]);

  const sortedClusters = useMemo(
    () => sortStageReplayClusters(clusters, includeUnstarted),
    [clusters, includeUnstarted],
  );

  const clusterCounts = useMemo(() => {
    const total = clusters.length;
    const nonUnstarted = clusters.filter((r) => r.stage !== '未启动').length;
    const byStatus = { COMPLETE: 0, PARTIAL: 0, UNKNOWN: 0 };
    for (const r of clusters) byStatus[r.confidence] += 1;
    return { total, nonUnstarted, byStatus };
  }, [clusters]);

  const visibleClusters = sortedClusters.slice(0, visibleCount);
  const latestSummary = index?.latest;

  const selectDate = (next: string, nextResolution: StageReplayDateResolution | null) => {
    setSelectedDate(next);
    setResolution(nextResolution);
    setVisibleCount(PAGE_SIZE);
    if (detailsOpen || next !== index?.latest.date) {
      setNeedYear(yearOfDate(next));
    }
  };

  const handleRequestedDate = (value: string) => {
    if (!index) return;
    const res = resolveStageReplayDate(index, value);
    selectDate(res.date, res);
  };

  const handlePrev = () => {
    if (!index || !date) return;
    const p = prevTradingDate(index, date);
    if (p) selectDate(p, null);
  };

  const handleNext = () => {
    if (!index || !date) return;
    const n = nextTradingDate(index, date);
    if (n) selectDate(n, null);
  };

  const handleLatest = () => {
    if (!index) return;
    selectDate(index.latest.date, null);
  };

  const handleDetailsToggle = (open: boolean) => {
    setDetailsOpen(open);
    if (open && date) setNeedYear(yearOfDate(date));
  };

  if (indexState === 'failed') {
    return (
      <section className="stage-replay" data-stage-replay="1" aria-label="当前状态（S4 阶段回放）">
        <p className="sr-failed" data-stage-replay-state="failed">
          当前状态索引加载失败（产物未就绪）。
        </p>
        <p className="sr-disclaimer" data-stage-replay-disclaimer="1">
          {STAGE_REPLAY_DISCLAIMER}
        </p>
      </section>
    );
  }

  if (!index) {
    return (
      <section className="stage-replay" data-stage-replay="1" data-stage-replay-state="loading" aria-label="当前状态（S4 阶段回放）">
        <p className="sr-loading">当前状态（S4 阶段回放）索引加载中…</p>
        <p className="sr-disclaimer" data-stage-replay-disclaimer="1">
          {STAGE_REPLAY_DISCLAIMER}
        </p>
      </section>
    );
  }

  const prev = date ? prevTradingDate(index, date) : null;
  const next = date ? nextTradingDate(index, date) : null;
  const yearLoading = needYear !== null && (yearState === 'loading' || yearDoc?.year !== yearOfDate(date ?? ''));
  const clusterLoading = detailsOpen && yearLoading;
  const clusterFailed = detailsOpen && yearState === 'failed';
  const activeYearLabel = needYear ?? '未加载（首屏仅加载索引）';
  const dateConfidenceStatus = marketRow?.confidence ?? 'UNKNOWN';

  return (
    <section
      className="stage-replay"
      data-stage-replay="1"
      data-stage-replay-date={date ?? ''}
      data-stage-replay-latest={isLatest ? '1' : '0'}
      aria-label="当前状态（S4 阶段回放）"
    >
      <div className="sr-strip">
        <div className="sr-line">
          <strong className="sr-title">当前状态</strong>
          <span className="sr-date" data-stage-replay-date-label="1">
            {date ?? '—'}
          </span>
          {marketRow ? (
            <>
              <span className={`sr-stage-chip sr-market-stage ${stageClass(marketRow.stage)}`} data-market-stage={marketRow.stage}>
                市场阶段：{marketRow.stage}
              </span>
              <span className="sr-metrics" data-stage-replay-metrics="1">
                <span>涨停家数 <b data-metric="n_limit_up">{formatStageReplayNumber(marketRow.nLimitUp)}</b></span>
                <span>连板家数 <b data-metric="lianban_count">{formatStageReplayNumber(marketRow.lianbanCount)}</b></span>
                <span>最高板 <b data-metric="H">{formatStageReplayNumber(marketRow.H)}</b></span>
                <span>次日溢价 <b data-metric="prem_close_mean">{formatStageReplayPercent(marketRow.premCloseMean)}</b></span>
                <span>晋级率 <b data-metric="promote_rate">{formatStageReplayPercent(marketRow.promoteRate)}</b></span>
                <span>炸板率 <b data-metric="bomb_rate">{formatStageReplayPercent(marketRow.bombRate)}</b></span>
                <span className="sr-muted">赚钱效应 <b>{marketRow.meLabel || '—'}</b>（{marketRow.meScore}/3）</span>
              </span>
            </>
          ) : (
            <span className="sr-muted" data-stage-replay-state="year-loading">
              {yearLoading ? `加载 ${year} 年分块中…` : '该日无市场状态数据'}
            </span>
          )}
        </div>

        <div className="sr-controls">
          <button type="button" onClick={handlePrev} disabled={!prev} data-stage-replay-prev="1">
            上一交易日
          </button>
          <button type="button" onClick={handleNext} disabled={!next} data-stage-replay-next="1">
            下一交易日
          </button>
          <button type="button" onClick={handleLatest} disabled={isLatest} data-stage-replay-latest-btn="1">
            最新
          </button>
          <label className="sr-date-input">
            查询日期
            <input
              type="date"
              value={date ?? ''}
              onChange={(e) => handleRequestedDate(e.target.value)}
              data-stage-replay-date-input="1"
              aria-label="查询日期（YYYY-MM-DD）"
            />
          </label>
          <span className="sr-muted">
            上一交易日 <code>{prev ?? '—'}</code> · 下一交易日 <code>{next ?? '—'}</code>
          </span>
        </div>

        <p className="sr-disclaimer" data-stage-replay-disclaimer="1">
          {STAGE_REPLAY_DISCLAIMER}
        </p>

        {resolution?.message ? (
          <p
            className="sr-fallback"
            data-stage-replay-fallback={resolution.fallback}
            data-stage-replay-requested={resolution.requested}
          >
            {resolution.message}
          </p>
        ) : null}

        <p className="sr-coverage" data-stage-replay-coverage="1">
          覆盖 <code>{index.coverage.first_date}</code> ~ <code>{index.coverage.last_date}</code>
          （{index.coverage.market_days} 个交易日 / {index.coverage.cluster_rows} 条簇观测 /
          {index.coverage.tracks} 个 track；{index.coverage.cluster_days} 个有簇快照交易日）。
          按年份分段懒加载：当前已加载 <b data-stage-replay-loaded-year={needYear ?? ''}>{activeYearLabel}</b>
          {needYear ? ' 年块' : ''}；索引约 69 KB，各年块按需加载。
        </p>

        {marketRow ? <DateConfidenceLine index={index} row={marketRow} /> : null}
      </div>

      <details
        className="sr-clusters"
        data-stage-replay-clusters="1"
        onToggle={(e) => handleDetailsToggle((e.currentTarget as HTMLDetailsElement).open)}
      >
        <summary className="sr-clusters-summary">
          簇阶段明细（{isLatest
            ? `${latestSummary?.cluster_total ?? 0} 条，其中非未启动 ${latestSummary?.cluster_non_unstarted ?? 0} 条`
            : detailsOpen && yearDoc ? `${clusterCounts.total} 条，其中非未启动 ${clusterCounts.nonUnstarted} 条` : '展开后按年加载'}
          ；默认只显示非「未启动」簇，可展开全部）
        </summary>

        {clusterLoading ? (
          <p className="sr-loading" data-stage-replay-clusters-state="loading">
            正在加载 {year} 年簇分块…
          </p>
        ) : clusterFailed ? (
          <p className="sr-failed" data-stage-replay-clusters-state="failed">
            {year} 年簇分块加载失败。
          </p>
        ) : !yearDoc || !date || yearDoc.year !== yearOfDate(date) ? (
          <p className="sr-muted" data-stage-replay-clusters-state="idle">
            展开后加载该年份的簇分块。
          </p>
        ) : (
          <>
            <div className="sr-cluster-tools">
              <button
                type="button"
                onClick={() => {
                  setIncludeUnstarted((v) => !v);
                  setVisibleCount(PAGE_SIZE);
                }}
                data-stage-replay-toggle-unstarted="1"
              >
                {includeUnstarted
                  ? `只看非未启动簇（${clusterCounts.nonUnstarted} 条）`
                  : `展开全部簇（含未启动，共 ${clusterCounts.total} 条）`}
              </button>
              <span className="sr-muted">
                排序：阶段（高潮→扩散→启动→衰退→未启动）→ 梯队高度 H → 涨停家数；
                仅作展示排序，属状态描述，不是判断。
              </span>
              <span className="sr-muted">
                当日行级可信度：COMPLETE {clusterCounts.byStatus.COMPLETE} · PARTIAL {clusterCounts.byStatus.PARTIAL} ·
                UNKNOWN {clusterCounts.byStatus.UNKNOWN}
              </span>
            </div>

            {clusters.length === 0 ? (
              <p className="sr-muted" data-stage-replay-clusters-empty="1">
                该交易日无簇快照记录（市场日状态仍见上方）。
              </p>
            ) : (
              <>
                <p className="sr-cluster-note">
                  簇行可信度规则：首次观测（new_track=1）判 <b>UNKNOWN</b>；n_limit_up≤2 或 track_age≤2
                  或含状态机校正判 <b>PARTIAL</b>；仅非首次观测且 n_limit_up≥3、track_age≥3、无校正判 <b>COMPLETE</b>。
                  簇行样本很薄，如实标注，不统一标 COMPLETE。
                </p>
                <div className="sr-table-wrap">
                  <table className="sr-table">
                    <thead>
                      <tr>
                        <th>对象</th>
                        <th>阶段</th>
                        <th>最高板 H</th>
                        <th>连板家数</th>
                        <th>涨停家数 n</th>
                        <th>层级</th>
                        <th>追踪天数</th>
                        <th>迁移 / 标记</th>
                        <th>行级可信度</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visibleClusters.map((row) => (
                        <ClusterRow key={`${row.objectId}-${row.clusterIdx}`} doc={yearDoc} row={row} />
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="sr-more">
                  <span className="sr-muted">
                    已显示 {visibleClusters.length} / {sortedClusters.length} 条
                    {includeUnstarted ? '（含未启动）' : '（仅非未启动）'}
                  </span>
                  {visibleClusters.length < sortedClusters.length ? (
                    <button
                      type="button"
                      onClick={() => setVisibleCount((n) => n + PAGE_SIZE)}
                      data-stage-replay-more="1"
                    >
                      显示更多（再显示 {Math.min(PAGE_SIZE, sortedClusters.length - visibleClusters.length)} 条）
                    </button>
                  ) : null}
                </div>
              </>
            )}
          </>
        )}
      </details>
    </section>
  );
}
