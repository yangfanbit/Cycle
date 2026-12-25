import { useEffect, useMemo, useState } from 'react';
import { allCampaignSecurities, ruleById, themeById, themesOfCampaign } from '../../data';
import type { HistoricalCampaign } from '../../models';
import { campaignDrivers } from '../../data/timeline/timelineAdapter';
import {
  ATTRIBUTION_PHASE_LABEL,
  ATTRIBUTION_QUESTION_LABEL,
  EVIDENCE_CATEGORY_LABEL,
  LIFECYCLE_STAGE_LABEL,
  MAPPING_STATUS_LABEL,
  PHASE_SIGNAL_CLARIFICATION,
  evidenceCategoriesOf,
  historicalCaseOf,
  historicalEvidenceTimelineOf,
  loadMechanismDrivers,
  withMechanismDrivers,
  type HistoricalCaseAnalogyContext,
  type HistoricalCaseView,
  type HistoricalEvidenceTimeline,
  type MechanismDriverView,
} from '../../data/timeline/historicalCase';
import type { ExportConflictV1, ExportDriversV1, TimelineCampaign } from '../../data/timeline/timelineTypes';
import { klineConfirmationOf } from '../../data/timeline/klineConfirmation';
import { earlyObservationOf } from '../../data/timeline/earlyObservation';
import {
  earlyRowOf,
  klineRowOf,
  timelineRowOf,
  useRowConfidenceDocs,
} from '../../data/timeline/rowConfidence';
import { RowConfidenceBlock } from '../RowConfidence/RowConfidenceBlock';
import { diffDays } from '../../utils';
import {
  conflictLine,
  DATA_STATUS_LABEL,
  EVENT_TYPE_LABEL,
  RESULT_LABEL,
  ROLE_LABEL,
  RULE_STATUS_LABEL,
  SIGNAL_CONFIDENCE_LABEL,
  SIGNAL_TYPE_LABEL,
  STRENGTH_LABEL,
} from '../labels';
import { RichText } from '../RichText';

interface CampaignDetailProps {
  /** 生产 HistoricalCampaign（verified）或 Timeline 预览 Campaign（Research Preview） */
  campaign: HistoricalCampaign | TimelineCampaign;
  onOpenRule: (ruleId: string) => void;
  onClose: () => void;
  /** 从 Structural Analogy 进入时携带的轻量上下文（**原样消费，不重算**）。 */
  analogyContext?: HistoricalCaseAnalogyContext | null;
  /** 返回 Structural Analogy（保持 Current Candidate 上下文）。 */
  onBackToAnalogy?: () => void;
}

interface CampaignDetailModel {
  title: string;
  seasonId: string;
  start: string;
  end: string;
  peak: string | null;
  crossYear: boolean;
  ruleId: string;
  kind: 'campaign' | 'candidate';
  openEnded: boolean;
  themes: { name: string; role?: string }[];
  /** Theme Cycle（research metadata 透传；缺失 null —— 不推断） */
  themeCycleId: string | null;
  /** Macro Theme（由 theme_type ∈ {industry, sector} 的题材透传；缺失 null） */
  macroTheme: string | null;
  securities: { name: string; ticker?: string; role?: string }[];
  events: { name: string; date: string; event_type: string; role?: string | null }[];
  signals: { type: string; date: string; confidence?: string }[];
  /** Research V1.7 驱动因素归因（仅 Research 导出数据源提供；生产 verified 无） */
  drivers?: ExportDriversV1;
  description?: string;
  sourceText: string;
  status: 'verified' | 'provisional' | 'preview' | 'conflict';
  conflicts: ExportConflictV1[] | undefined;
  /**
   * ★ Gate T8：**Research lifecycle 分段**（来自 export `lifecycle`）。
   *
   * 与 `TimelineCampaign.phases`（= `timelineAdapter.derivePhases()` 派生的**视图分段**）
   * **严格区分**：视图分段在 `peak == null` 时无条件产出 `main_rise`，
   * 用它当 Research 阶段展示 = 在 Product 层虚构研究未确立的阶段。
   * Research 未记录生命周期时本数组为 `[]` → 该字段区**不渲染**。
   * `start` / `end` 可为 null（开放区间，Contract 允许）。
   */
  lifecycle: { stage: string; label: string; start: string | null; end: string | null }[];
  earlySignal: { start: string; end: string; label?: string } | null;
  strength?: HistoricalCampaign['strength'];
  result?: HistoricalCampaign['result'];
  production: boolean;
  campaignId: string;
}

/** 归一化详情视图模型：生产 / 预览两种输入共用同一渲染 */
function normalize(c: HistoricalCampaign | TimelineCampaign): CampaignDetailModel {
  if ('start_date' in c) {
    // 生产 verified 层：题材 / 龙头关系从 barrel 查询
    const themes = themesOfCampaign(c.campaign_id)
      .map((ct) => {
        const theme = themeById.get(ct.theme_id);
        return theme ? { name: theme.name, role: ct.role } : null;
      })
      .filter((t): t is NonNullable<typeof t> => t !== null);
    const mainTheme = themes.find((t) => t.role === 'main');
    const securities = allCampaignSecurities
      .filter((cs) => cs.campaign_id === c.campaign_id)
      .map((cs) => ({ name: cs.security_id, role: cs.role as string | undefined }));
    return {
      title: mainTheme ? mainTheme.name : c.season_id,
      seasonId: c.season_id,
      start: c.start_date,
      end: c.end_date,
      peak: c.peak_date ?? null,
      crossYear: c.cross_year,
      ruleId: c.rule_id,
      kind: 'campaign',
      openEnded: false,
      themes,
      themeCycleId: null,
      macroTheme: null,
      securities,
      events: [],
      signals: [],
      description: c.description,
      sourceText: `data/verified（已人工核验 L2）`,
      status: 'verified' as const,
      conflicts: undefined,
      lifecycle: [],
      earlySignal: null,
      strength: c.strength,
      result: c.result,
      production: true,
      campaignId: c.campaign_id,
    };
  }
  // Timeline（预览 / provisional / conflict；含 Research Candidate）
  return {
    title: c.title,
    seasonId: c.season_id,
    start: c.start,
    end: c.end,
    peak: c.peak ?? null,
    crossYear: c.cross_year,
    ruleId: c.rule_id,
    kind: c.kind,
    openEnded: c.openEnded ?? false,
    themes: c.themes,
    themeCycleId: c.theme_cycle_id ?? null,
    macroTheme:
      c.themes.find((t) => t.theme_type === 'industry' || t.theme_type === 'sector')?.name ?? null,
    securities: c.securities,
    events: c.events,
    signals: c.signals,
    drivers: c.drivers,
    description: c.description,
    sourceText: c.sourceNote ?? '—',
    status: c.status,
    conflicts: c.conflicts,
    // ★ Gate T8：只透传 **Research lifecycle**（`TimelineCampaign.lifecycle`），
    //   不使用 `c.phases`（adapter 派生的视图分段）。
    lifecycle: (c.lifecycle ?? []).map((s) => ({
      stage: s.stage,
      label: LIFECYCLE_STAGE_LABEL[s.stage] ?? s.stage,
      start: s.start,
      end: s.end,
    })),
    earlySignal: c.early_signal ?? null,
    strength: undefined,
    result: undefined,
    production: false,
    campaignId: c.campaign_id,
  };
}

export function CampaignDetail({
  campaign,
  onOpenRule,
  onClose,
  analogyContext = null,
  onBackToAnalogy,
}: CampaignDetailProps) {
  const m = normalize(campaign);
  /**
   * ★★ v0.64：详情面板支持 **Escape 关闭** —— 与候选详情（`CurrentCandidatesSection`）
   * 保持一致。原先这里只有右上角关闭按钮，同一类弹层键盘行为不一致：
   * 用户按 Esc 在候选详情有效、在历史案例 / 研究对象详情却毫无反应。
   * 只加关闭通道，不改面板内容与判定。
   */
  useEffect(() => {
    const fn = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', fn);
    return () => document.removeEventListener('keydown', fn);
  }, [onClose]);

  const rule = ruleById.get(m.ruleId);
  // ★ K 线证实状态：**只读** Research artifact（不改动任何研究数据、不重算峰值）。
  //   artifact 中无该对象时返回 null → 整个区块不渲染（**不造默认值**）。
  const kline = klineConfirmationOf(m.campaignId);
  // ★ 「启动前观察」：**只读** Research 描述性产物（不含概率 / 评分 / 排序）。
  const early = earlyObservationOf(m.campaignId);
  /** ★ Stage B 行级可信度：按需懒加载（不改写任何源产物字段） */
  const { docs: rcDocs, state: rcState } = useRowConfidenceDocs([
    'timeline_export',
    'kline_confirmation',
    'early_observation',
  ]);
  const rcReady = rcState === 'ready';
  const timelineRc = rcReady ? timelineRowOf(rcDocs.timeline_export, m.campaignId) : null;
  const klineRc = rcReady ? klineRowOf(rcDocs.kline_confirmation, m.campaignId) : null;
  const earlyRc = rcReady ? earlyRowOf(rcDocs.early_observation, m.campaignId) : null;
  /** 数值展示：缺值显示「—」，不补零、不推断 */
  const num = (v: number | null | undefined, digits = 2, suffix = '') =>
    v === null || v === undefined ? '—' : `${v.toFixed(digits)}${suffix}`;
  const maLabel = (p: { aboveMa20: boolean | null; aboveMa60: boolean | null }) =>
    `MA20 ${p.aboveMa20 === null ? '—' : p.aboveMa20 ? '上' : '下'} · MA60 ${
      p.aboveMa60 === null ? '—' : p.aboveMa60 ? '上' : '下'
    }`;

  // Historical Case 基础视图（**同步纯映射**，SSR 与首帧即可用）
  const caseBase = useMemo<HistoricalCaseView | null>(
    () => (m.production || !('phases' in campaign) ? null : historicalCaseOf(campaign as TimelineCampaign)),
    [campaign, m.production],
  );

  // 驱动机制：**按需加载**（独立 chunk）；加载中为 null → 显示「正在加载…」
  const [mechanismDrivers, setMechanismDrivers] = useState<MechanismDriverView[] | null>(null);
  useEffect(() => {
    if (!caseBase) return;
    let alive = true;
    loadMechanismDrivers()
      .then((table) => {
        if (alive) setMechanismDrivers(withMechanismDrivers(caseBase, table).mechanismDrivers ?? []);
      })
      .catch(() => {
        if (alive) setMechanismDrivers([]);
      });
    return () => {
      alive = false;
    };
  }, [caseBase]);

  const evidenceCategories = caseBase?.evidenceCategories ?? evidenceCategoriesOf(m.events);

  // ★ Rework v0.1：统一的「历史演化证据」时间线（**每个事件只出现一次**）
  const evidenceTimeline: HistoricalEvidenceTimeline | null = useMemo(
    () => (m.production || !('phases' in campaign) ? null : historicalEvidenceTimelineOf(campaign as TimelineCampaign)),
    [campaign, m.production],
  );
  const duration = diffDays(m.start, m.end) + 1;
  // 驱动因素四问（Research V1.7 人工归因优先；缺失时基于研究事件时间归组；
  // 无数据组 → "暂无可靠归因"，不编造）
  const drivers = campaignDrivers({
    start: m.start,
    peak: m.peak,
    end: m.end,
    openEnded: m.openEnded,
    events: m.events,
    drivers: m.drivers,
  });
  const driverRows: { q: string; tags: string[] }[] = [
    { q: '为什么启动？', tags: drivers.start },
    { q: '为什么加速？', tags: drivers.accelerate },
    { q: '为什么转折？', tags: drivers.turn },
    { q: '为什么结束？', tags: drivers.end },
  ];

  return (
    <aside
      className="detail-panel"
      role="dialog"
      aria-label="完整历史案例"
      /* ★ v0.14：对象身份锚点（标题只显示 season_id；这里给 campaign_id，
         让「从哪个对象进来」可被页面本身与测试核对） */
      data-campaign-id={m.campaignId}
      data-object-kind={m.kind}
    >
      <button className="detail-close" onClick={onClose} aria-label="关闭">
        ×
      </button>
      <h2>
        {m.kind === 'candidate' ? '研究候选 · ' : '历史行情 · '}
        {m.seasonId}
      </h2>
      <div>
        {m.kind === 'candidate' && !m.production && (
          <span className="rc-badge" title="Research Candidate：研究候选，非正式 Historical Campaign">
            Research Candidate
          </span>
        )}
        {m.crossYear && <span className="badge badge-cross">跨年行情</span>}
        {m.production ? (
          <>
            <span className="badge badge-plain">强度 {STRENGTH_LABEL[m.strength!]}</span>
            <span className="badge badge-plain">结果 {RESULT_LABEL[m.result!]}</span>
          </>
        ) : (
          <span className={`st-badge st-${m.status}`}>{DATA_STATUS_LABEL[m.status]}</span>
        )}
      </div>

      {!m.production && (
        <div className="preview-note">
          <strong>{m.kind === 'candidate' ? 'Research Candidate（研究候选）' : 'Research Preview'}</strong>
          <p>
            {m.kind === 'candidate'
              ? '本条为 Cycle-Research 研究候选（未达正式 Campaign 门槛），与 Historical Campaign 并列展示；'
              : '本条为 Cycle-Research 研究预览数据，非正式 Verified 数据；'}
            {m.status === 'conflict'
              ? '且研究结论存在分歧，仅供模式探索，不得视为历史事实。'
              : '尚未完成人工最终核验，仅供界面与历史模式探索。'}
          </p>
        </div>
      )}

      {/* ---------- Structural Analogy 上下文（从 SA 进入时；**不重算**） ---------- */}
      {analogyContext && (
        <div className="hcx-sa" role="note">
          <div className="hcx-sa-head">
            <strong>为什么当前对象与这个历史案例对应</strong>
            <span className="hcx-sa-status">{analogyContext.structuralStatus}</span>
            {analogyContext.strictStructuralSupported && (
              <span className="hcx-sa-strict">严格口径</span>
            )}
          </div>
          <p className="hcx-sa-from">
            当前对象：{analogyContext.candidateName ?? analogyContext.candidateId}
            <span className="phase-text">
              （{analogyContext.themeRelation.label} · 背景信息，不参与结构判定）
            </span>
          </p>
          <ul className="hcx-sa-dims">
            {analogyContext.dimensions.map((d) => (
              <li key={d.key}>
                <span className="hcx-sa-dim-label">{d.label}</span>
                <span className="hcx-sa-dim-status">{d.statusLabel}</span>
              </li>
            ))}
          </ul>
          {analogyContext.whySimilar.length > 0 && (
            <div className="hcx-sa-block">
              <span className="phase-text">为什么对应</span>
              <ul>
                {analogyContext.whySimilar.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            </div>
          )}
          {analogyContext.whyNotSimilar.length > 0 && (
            <div className="hcx-sa-block">
              <span className="phase-text">哪里不同</span>
              <ul>
                {analogyContext.whyNotSimilar.map((t) => (
                  <li key={t}><RichText text={t} /></li>
                ))}
              </ul>
            </div>
          )}
          {analogyContext.unknownDimensionLabels.length > 0 && (
            <p className="phase-text">
              未知维度：{analogyContext.unknownDimensionLabels.join('、')}
              —— 资料不足，<strong>不等于</strong>「不存在」或「不对应」。
            </p>
          )}
          <p className="phase-text">
            快照 {analogyContext.snapshotDate} · 规则版本 {analogyContext.ruleSetVersion}
            （本区块原样消费 Research 结果，产品不重新计算）
          </p>
          {onBackToAnalogy && (
            <button className="hcx-back" type="button" onClick={onBackToAnalogy}>
              ← 返回 Structural Analogy（保持当前候选上下文）
            </button>
          )}
        </div>
      )}

      <dl className="kv">
        <dt>历史对象类型</dt>
        <dd>
          {m.kind === 'candidate' ? 'Research Candidate（研究候选，非 Campaign）' : 'Historical Campaign'}
        </dd>

        <dt>Macro Theme</dt>
        <dd>{m.macroTheme ?? <span className="empty-note">未标注（不推断）</span>}</dd>

        <dt>Theme Cycle</dt>
        <dd>{m.themeCycleId ?? <span className="empty-note">未标注（不推断）</span>}</dd>

        <dt>行情</dt>
        <dd>{m.title}</dd>

        <dt>完整日期</dt>
        <dd>
          {m.start} → {m.end}
          {m.conflicts && m.conflicts.length > 0 ? (
            <span className="phase-text">
              （日期存在研究分歧，A / B 候选见下方；本区间为 DB Candidate 口径）
            </span>
          ) : m.openEnded ? (
            <span className="phase-text">（候选观察中，结束日期未记录，end 为年末近似）</span>
          ) : (
            <span className="phase-text">（共 {duration} 天）</span>
          )}
        </dd>

        <dt>峰值</dt>
        <dd>{m.peak ?? '未核验（合法空状态）'}</dd>

        {/* ---------- 行级可信度（Research Stage B · 只读 · 按需懒加载） ---------- */}
        <dt>行级可信度</dt>
        <dd className="rc-campaign" data-campaign-row-confidence="1">
          {rcState === 'loading' ? (
            <p className="rc-note">正在加载行级可信度…</p>
          ) : rcState === 'failed' ? (
            <p className="rc-note" role="alert">
              行级可信度加载失败 —— 这不代表没有数据；请刷新重试。这里不显示猜测值。
            </p>
          ) : (
            <>
              <RowConfidenceBlock
                row={timelineRc}
                label="timeline_export · 本对象行"
                missingReason={
                  m.production
                    ? '生产 verified 层对象不在 Research Stage B 行级派生中（Stage B 覆盖 5 个代表研究产物）'
                    : 'timeline_export 行级派生中未找到该对象 —— 这里我们不知道，不回退用产物级计数顶替。'
                }
              />
              <RowConfidenceBlock
                row={klineRc}
                label="kline_confirmation · 本对象行"
                compact
                missingReason={
                  m.kind === 'candidate'
                    ? 'kline_confirmation 只覆盖 Campaign；Research Candidate 没有 K 线证实行。'
                    : 'kline_confirmation 行级派生中未找到该对象 —— 这里我们不知道。'
                }
              />
              <RowConfidenceBlock
                row={earlyRc}
                label="early_observation · 本对象行"
                compact
                missingReason={
                  m.kind === 'candidate'
                    ? 'early_observation 只覆盖 Campaign；Research Candidate 没有启动前观察行。'
                    : 'early_observation 覆盖缺口（6 个 Campaign 未在源 payload 中）或该对象不在其中 —— 这里我们不知道。'
                }
              />
            </>
          )}
        </dd>

        {/* ---------- K 线证实状态（ThreeC 1.2 · 只读消费，不改动任何研究数据） ---------- */}
        {kline && (
          <>
            <dt>K 线证实</dt>
            <dd className={`kc kc-${kline.status.toLowerCase()}`}>
              <span className="kc-badge">{kline.statusLabel}</span>

              {/* 参照物：先说清这个 peak 相对于什么 —— 它决定「未同周」是否算问题 */}
              {kline.referent.label && (
                <p className="kc-ref">
                  峰值参照物：<strong>{kline.referent.label}</strong>
                  {kline.referent.reviewStatus && (
                    <span className="phase-text">（{kline.referent.reviewStatus}）</span>
                  )}
                  {kline.referent.basis && (
                    <span className="kc-ref-basis">记录依据：{kline.referent.basis}</span>
                  )}
                </p>
              )}

              {kline.status === 'CONFIRMED' && kline.nearest && (
                <span className="kc-line">
                  已登记标的 <strong>{kline.nearest.securityName ?? kline.nearest.securityId}</strong>{' '}
                  的价格高点 {kline.nearest.peakDate}（相差 {kline.nearest.deltaDays} 日）落在记录峰值的
                  ±{kline.toleranceDays} 日内
                </span>
              )}

              {kline.status === 'UNCONFIRMED' && (
                <>
                  <p className="kc-line">
                    记录峰值 <strong>{kline.recordedPeak}</strong>，但
                    <strong>没有任何已登记标的</strong>在该周（±{kline.toleranceDays} 日）创出价格高点。
                    {kline.nearest && (
                      <>
                        {' '}
                        最近的是 {kline.nearest.securityName ?? kline.nearest.securityId}
                        （{kline.nearest.peakDate}，相差 {kline.nearest.deltaDays} 日）。
                      </>
                    )}
                  </p>
                  <p className="kc-note kc-note-flag">
                    参照物<strong>是股价</strong>（或记录未界定参照物），而股价不支持 ——
                    这属于<strong>需要研究侧核对的问题</strong>：可能是日期有误，也可能是
                    <strong>代表标的清单不全</strong>。
                  </p>
                </>
              )}

              {kline.status === 'NOT_APPLICABLE' && (
                <p className="kc-line">
                  记录峰值 <strong>{kline.recordedPeak}</strong> 的参照物是
                  <strong>{kline.referent.label}</strong>，<strong>不是股价</strong> ——
                  因此「K 线是否证实」<strong>不是合适的检验工具</strong>，此处<strong>不判为未通过</strong>。
                  {kline.nearest && (
                    <>
                      {' '}
                      顺带记录：最近的可比标的是{' '}
                      {kline.nearest.securityName ?? kline.nearest.securityId}
                      （{kline.nearest.peakDate}，相差 {kline.nearest.deltaDays} 日）。
                    </>
                  )}
                </p>
              )}

              {(kline.status === 'UNCONFIRMED' || kline.status === 'NOT_APPLICABLE') &&
                (kline.anchors.length > 0 ? (
                  <div className="kc-anchors">
                    <span className="phase-text">★ 记录里在同一周内的依据（原文摘录，未作归类）：</span>
                    <ul>
                      {kline.anchors.map((a, i) => (
                        <li key={`${a.date}-${a.kind}-${i}`}>
                          <span className="kc-anchor-date">
                            {a.date} · {a.kind === 'event' ? '事件' : '证据'}
                            {a.type ? ` · ${a.type}` : ''}
                          </span>
                          {a.excerpt}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <p className="phase-text">
                    ★ 记录里在 ±{kline.toleranceDays} 日内<strong>没有</strong>任何 evidence / 事件依据。
                  </p>
                ))}

              {kline.status === 'NO_PEAK_RECORDED' && (
                <span className="kc-line">
                  该对象记录里<strong>未标注峰值</strong> —— 属合法空状态，非「未通过证实」。
                </span>
              )}
              {kline.status === 'NO_DATA' && (
                <span className="kc-line">未能取得该对象的行情数据，无法对照。</span>
              )}

              <p className="kc-note">
                「未证实」<strong>不等于</strong>「日期错误」；「不适用股价检验」<strong>不等于</strong>
                「未通过」。本处只报<strong>计数事实</strong>与原文依据，不作归类、不评分、不排名。
              </p>
              <span className="phase-text">
                （口径：原始价盘中最高 · 容差 ±{kline.toleranceDays} 日 · 覆盖{' '}
                {kline.coverage.withData ?? '—'}/{kline.coverage.securities ?? '—'} 个标的；
                参照物由 Research 侧声明，本区块原样消费，产品不重新计算）
              </span>
            </dd>
          </>
        )}

        {/* ---------- 启动前观察（ThreeC 1.2 · 只读描述性产物，不含概率 / 评分 / 排序） ---------- */}
        {early && (early.marketLayer || early.securityLayer) && (
          <>
            <dt>启动前观察</dt>
            <dd className="eo">
              {early.marketLayer && early.marketLayer.checkpoints.length > 0 && (
                <div className="eo-layer">
                  <span className="eo-head">
                    L1 · 市场层（{early.marketLayer.seriesId}）· 启动前检查点
                  </span>
                  <span className="phase-text">
                    基准指数不是选出来的，故不受代表标的的选择偏差影响
                  </span>
                  <ul className="eo-list">
                    {early.marketLayer.checkpoints.map((c) => (
                      <li key={c.tMinus}>
                        <span className="eo-name">T-{c.tMinus}</span>
                        <span className="eo-vals">
                          {c.date} · 量分位 {num(c.volPct60, 2)} · 20 日 {num(c.ret20Pct, 1, 'pct')} ·
                          波动率比 {num(c.volRatio, 2)} · {maLabel(c)}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {early.securityLayer && early.securityLayer.securities.length > 0 && (
                <div className="eo-layer">
                  <span className="eo-head">L2 · 标的层 · 启动前 20 个交易日（逐标的）</span>
                  <ul className="eo-list">
                    {early.securityLayer.securities.map((s) => (
                      <li key={s.securityId}>
                        <span className="eo-name">{s.securityName ?? s.securityId}</span>
                        {s.atLastDay ? (
                          <span className="eo-vals">
                            {s.atLastDay.date} · 量分位 {num(s.atLastDay.volPct60, 2)} · 20 日相对强度{' '}
                            {num(s.atLastDay.relStrength20, 1, 'pct')} · 波动率比{' '}
                            {num(s.atLastDay.volRatio, 2)} · {maLabel(s.atLastDay)}
                          </span>
                        ) : (
                          <span className="phase-text">
                            启动前数据不足（{s.reason === 'listed_after_campaign_start'
                              ? '该证券上市/序列起始日晚于本 Campaign 起始'
                              : s.reason === 'no_series'
                                ? '行情库无该证券序列'
                                : s.reason === 'insufficient_pre_history'
                                  ? '启动前交易日不足 60'
                                  : s.reason === 'no_observable_points'
                                    ? '启动前数据算不出检查点'
                                    : '原因未标注'}）
                            {s.rowsBeforeStart !== null && ` · 启动前 ${s.rowsBeforeStart} 个交易日`}
                            {s.why && ` · ${s.why}`}
                          </span>
                        )}
                      </li>
                    ))}
                  </ul>
                  {early.securityLayer.medianAtLastDay && early.securityLayer.securities.length > 1 && (
                    <span className="phase-text">
                      跨标的中位数（辅助口径，非主口径）：量分位{' '}
                      {num(early.securityLayer.medianAtLastDay.volPct60, 2)} · 相对强度{' '}
                      {num(early.securityLayer.medianAtLastDay.relStrength20, 1, 'pct')} · 波动率比{' '}
                      {num(early.securityLayer.medianAtLastDay.volRatio, 2)}
                    </span>
                  )}
                  {early.securityLayer.biasNote && (
                    <p className="kc-note kc-note-flag">★ {early.securityLayer.biasNote}</p>
                  )}
                </div>
              )}

              <p className="kc-note">
                只描述<strong>启动前</strong>的量价状态（全部为 ex-ante 滚动计算）；<strong>非预测</strong>，
                不评分、不排名，也不预示启动后的走势。
              </p>
            </dd>
          </>
        )}

        <dt>所属规律</dt>
        <dd>
          {rule ? (
            <a
              href="#"
              onClick={(e) => {
                e.preventDefault();
                onOpenRule(rule.rule_id);
              }}
            >
              {rule.name}
            </a>
          ) : (
            m.ruleId
          )}
          {rule && <span className="phase-text">（{RULE_STATUS_LABEL[rule.status]}）</span>}
        </dd>

        {m.earlySignal && (
          <>
            <dt>早期信号</dt>
            <dd>
              {m.earlySignal.start} → {m.earlySignal.end}
              {m.earlySignal.label ? `（${m.earlySignal.label}）` : ''}
              <span className="phase-text">（前置观察，非正式行情起点）</span>
            </dd>
          </>
        )}

        {m.lifecycle.length > 0 && (
          <>
            <dt>生命周期</dt>
            <dd>
              {m.lifecycle
                .map((s) => {
                  const from = s.start ? s.start.slice(5) : '未标注';
                  const to = s.end ? s.end.slice(5) : '未记录';
                  return `${s.label} ${from}→${to}`;
                })
                .join('；')}
            </dd>
          </>
        )}

        <dt>题材</dt>
        <dd>
          {m.themes.length === 0 && <span className="empty-note">题材信息待补充</span>}
          {m.themes.map((t) => (
            <span className="tag" key={t.name}>
              {t.name}
              {t.role ? `（${ROLE_LABEL[t.role] ?? t.role}）` : ''}
            </span>
          ))}
        </dd>

        <dt>代表股票</dt>
        <dd>
          {m.securities.length === 0 ? (
            <span className="empty-note">
              {m.production ? '暂无代表股票记录（待历史数据核实后补充）' : '研究候选龙头（非正式）'}
            </span>
          ) : (
            m.securities.map((s) => (
              <span className="tag" key={`${s.ticker ?? ''}-${s.name}`}>
                {s.name}
                {s.ticker ? `（${s.ticker}）` : ''}
                {s.role ? ` · ${ROLE_LABEL[s.role] ?? s.role}` : ''}
              </span>
            ))
          )}
        </dd>

        {m.conflicts && m.conflicts.length > 0 && (
          <>
            <dt>研究分歧</dt>
            <dd>
              {[...m.conflicts]
                .sort((a, b) => a.field.localeCompare(b.field))
                .map((c) => (
                  <div key={`${c.field}-${c.candidate_a.date}`} className="conflict-line">
                    {conflictLine(c)}
                  </div>
                ))}
              <div className="phase-text">（保留 candidate A / B 双方口径，未自行取舍；非历史事实）</div>
            </dd>
          </>
        )}

        {caseBase && (
          <>
            <dt>驱动机制（Mechanism Driver）</dt>
            <dd>
              {mechanismDrivers === null ? (
                <span className="empty-note">正在加载…</span>
              ) : mechanismDrivers.length === 0 ? (
                <span className="empty-note">
                  未标注可用驱动机制（NOT_AVAILABLE）—— 不代表「没有驱动」，只代表当前研究资料不足以编码。
                </span>
              ) : (
                mechanismDrivers.map((d) => (
                  <span className="tag" key={d.driver} title={MAPPING_STATUS_LABEL[d.mappingStatus]}>
                    {d.driver}
                    <span className="phase-text">（{MAPPING_STATUS_LABEL[d.mappingStatus]}）</span>
                  </span>
                ))
              )}
              <div className="phase-text">
                机制判断（如「政策驱动」），来自 Historical Driver Canonicalization（Research 层），产品不重新推导。
              </div>
            </dd>

            <dt>证据类别（Evidence Category）</dt>
            <dd>
              {evidenceCategories.length === 0 ? (
                <span className="empty-note">无可用事件 → 无法映射证据类别（NOT_AVAILABLE）</span>
              ) : (
                evidenceCategories.map((c) => (
                  <span className="tag" key={c}>
                    {EVIDENCE_CATEGORY_LABEL[c]}
                    <span className="phase-text">（{c}）</span>
                  </span>
                ))
              )}
              <div className="phase-text">
                证据<strong>来源</strong>类别（由事件的 event_type 确定性映射）。
                「证据类别」与「驱动机制」<strong>不是同一维</strong>，不可混用。
              </div>
            </dd>

          </>
        )}

        {/* ---------- ★ 历史演化证据（统一证据视图 · Rework v0.1） ---------- */}
        {evidenceTimeline && (
          <>
            <dt>历史演化证据</dt>
            <dd>
              {!evidenceTimeline.hasEvents ? (
                <span className="empty-note">
                  无关联事件记录（NOT_AVAILABLE）—— 这不代表「当时没有事件」，只代表当前资料未记录。
                </span>
              ) : (
                <>
                  <p className="phase-text hcx-ev-intro">
                    按时间排序，<strong>每个事件只展示一次</strong>；
                    同一行承载 日期 · 生命周期阶段 · 事件类型 · 角色 · 事件名 · 归组阶段。
                    归组阶段表示该事件在案例时间轴上的<strong>位置</strong>，<strong>不代表</strong>因果证明。
                  </p>
                  <ol className="hcx-ev">
                    {evidenceTimeline.rows.map((r) => (
                      <li key={r.key} className="hcx-ev-row">
                        <div className="hcx-ev-line1">
                          <span className="hcx-ev-date">{r.date}</span>
                          <span className={`hcx-ev-stage${r.lifecycleStage === null ? ' is-unknown' : ''}`}>
                            {r.lifecycleStageLabel}
                          </span>
                          <span className="hcx-ev-type">
                            {r.eventType}
                            {r.role ? ` · ${r.role}` : ''}
                          </span>
                          <span className="hcx-ev-attr" title="时间归组位置，非因果证明">
                            {ATTRIBUTION_PHASE_LABEL[r.attributionPhase]}
                          </span>
                        </div>
                        <div className="hcx-ev-name">{r.name}</div>
                      </li>
                    ))}
                  </ol>
                  {evidenceTimeline.hasUnknownStage && (
                    <p className="phase-text hcx-ev-note">
                      「阶段未知」= 该事件日期不落在任何已记录生命周期区间内（UNKNOWN）——
                      <strong>不代表</strong>事件不存在或不重要。
                    </p>
                  )}
                </>
              )}
            </dd>

            {/* ---------- 阶段级研究归因（**不是**重复事件列表） ---------- */}
            <dt>阶段级研究归因</dt>
            <dd>
              <p className="phase-text hcx-ev-intro">
                {evidenceTimeline.attributionSource === 'RESEARCH'
                  ? '来自 Research V1.7 研究归因（原样展示，按阶段归组）。'
                  : 'Research 未提供归因 → 以下为按事件时间窗口的归组线索。'}
                <strong>归因是研究归组 / 研究判断，不是单条事件的因果证明。</strong>
              </p>
              <div className="hcx-attr">
                {evidenceTimeline.attribution.map((g) => (
                  <div key={g.phase} className="hcx-attr-row">
                    <span className="hcx-attr-q">{g.question}</span>
                    <span className="hcx-attr-phase">{g.phaseLabel}</span>
                    {g.items.length > 0 ? (
                      <ul className="hcx-attr-items">
                        {g.items.map((t) => (
                          <li key={t} title={t}>
                            {t}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <span className="phase-text">暂无可靠归因</span>
                    )}
                  </div>
                ))}
              </div>
              <p className="phase-text">
                {evidenceTimeline.attributionSource === 'RESEARCH'
                  ? '（来自 Cycle-Research V1.7 研究归因，原样展示；非因果结论，不构成买卖建议。）'
                  : '（基于研究事件的时间归组线索，非因果结论。）'}
              </p>
            </dd>
          </>
        )}

        {m.signals.length > 0 && (
          <>
            <dt>研究信号</dt>
            <dd>
              {m.signals.map((s, i) => (
                <div key={i} className="event-line">
                  <span className="phase-text">{s.date}</span>{' '}
                  {SIGNAL_TYPE_LABEL[s.type] ?? s.type}
                  <span className="phase-text">
                    （置信度 {SIGNAL_CONFIDENCE_LABEL[s.confidence ?? ''] ?? s.confidence ?? '—'}）
                  </span>
                </div>
              ))}
              <div className="phase-text">（研究层「值得观察」信息，不是交易信号）</div>
              <div className="phase-text hcx-phase-signal">{PHASE_SIGNAL_CLARIFICATION}</div>
            </dd>
          </>
        )}

        <dt>备注</dt>
        <dd>{m.description ?? '—'}</dd>

        <dt>信息来源</dt>
        <dd>{m.sourceText || `${m.seasonId} 行情（data/verified）`}</dd>
      </dl>

      <p className="disclaimer">
        历史行情记录用于规律研究，不构成任何买卖建议；strength / result 未经量化验证时记为
        unknown；预览数据（Research Preview）非正式历史事实。
      </p>
    </aside>
  );
}
