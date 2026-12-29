/**
 * FirstScreen —— 首屏「位置带 + 结论卡」（方案 B）。
 *
 * ## 这一屏回答什么
 *
 * 1. **位置带**：`Today → 年内第 N 周 → 本月在窗主题 X 个 → 进入历史同期`。
 *    计数只来自调用方传入的月份 × 主题甘特图产物（**与地图同一份**），不新增研究结论。
 * 2. **结论卡**：5–6 张活跃当前对象（CORE 优先），三层结构：
 *    **结论**（Research 产物的一句话 `verdict`）· **可信度**（证据条数 / 强证据 / 有链接 /
 *    三个对象级日期 / 缺口）· **推导链**（原始事件 → 板块映射 → 历史类似结构 →
 *    当时后续 → 与现在的差异，默认折叠，每环可回溯出处）。
 *
 * ## 边界
 *
 * - 不出现命中率 / 超额收益 / 代表股 / score / 排名 / 概率；也不出现买卖措辞。
 * - 当前对象**不与 Timeline 历史行并列**：历史对象只出现在推导链里（AGENTS.md §5.2）。
 * - 「当前 → 历史」只经冻结 SA（本组件不调用 `currentSimilarity`）。
 * - ★ 2026-12-28：结论卡默认折叠，保证第一视觉「月份 × 主题甘特图」在 1440×900 首屏可见。
 */
import type { TimelineCampaign } from '../../data/timeline/timelineTypes';
import {
  conclusionCardsOf,
  type ChainStep,
  type ConclusionCard,
  type PositionBand,
} from '../../data/timeline/firstScreen';
import { useRowConfidenceDoc } from '../../data/timeline/rowConfidence';
import { RichText } from '../RichText';
import { StageReplayStrip } from '../StageReplay/StageReplayStrip';

const dated = (v: string | null) => (v ? v : '—');
const numText = (v: number | null) => (v === null ? 'UNKNOWN' : String(v));

function ChainRow({ step }: { step: ChainStep }) {
  return (
    <li className="fs-chain-step" data-chain-step={step.key}>
      <strong className="fs-chain-title">{step.title}</strong>
      <ul className="fs-chain-lines">
        {step.lines.map((t, i) => <li key={i}><RichText text={t} /></li>)}
      </ul>
      <span className="fs-chain-src" data-chain-source={step.key}>出处：{step.source}</span>
      {step.anchor ? (
        <a className="fs-chain-link" href={step.anchor.href}>{step.anchor.label} ↗</a>
      ) : null}
    </li>
  );
}

function Card({ card }: { card: ConclusionCard }) {
  const c = card.confidence;
  return (
    <li
      className={`fs-card${card.judgement === 'INSUFFICIENT' ? ' is-insufficient' : ''}`}
      data-conclusion-card={card.id}
      data-judgement={card.judgement}
      data-tier={card.tier ?? 'NONE'}
      data-sufficiency={card.sufficiency.status}
      data-vintage-state={card.vintage.vintageState}
      data-card-row-confidence={card.rowLevel.status}
    >
      <div className="fs-card-head">
        <strong className="fs-card-title">{card.title}</strong>
        <span className="fs-chip">{card.stageLabel}</span>
        <span className="fs-chip">{card.tier ?? '档位未落库'}</span>
        <span
          className={`fs-chip${card.sufficiency.status === 'INSUFFICIENT' ? ' fs-chip-warn' : ''}`}
          data-sufficiency-chip={card.sufficiency.status}
        >
          {card.sufficiency.label}
        </span>
        <span
          className={`fs-chip${card.rowLevel.status === 'COMPLETE' ? ' fs-chip-ok' : ' fs-chip-warn'}`}
          data-row-confidence-chip={card.rowLevel.status}
        >
          行级 {card.rowLevel.label}
        </span>
      </div>

      {/* ① 结论（Research 产物原文，不改写） */}
      <p className="fs-verdict" data-verdict-text="1"><RichText text={card.verdict} /></p>

      {/* ② 可信度（只数本卡已登记字段） */}
      <p className="fs-confidence" data-confidence="1">
        证据 <strong>{c.evidenceCount}</strong> 条 · 强证据 <strong>{c.strongCount}</strong> ·
        有链接 <strong>{c.withUrlCount}</strong>
        {' · '}证据截至 <code>{dated(c.dates.evidenceAsOf)}</code>
        {' · '}阶段复审 <code>{dated(c.dates.stageReviewedAt)}</code>
        {' · '}行情跟踪{' '}
        {c.dates.trackingAsOf ? <code>{c.dates.trackingAsOf}</code> : <em>无行情映射</em>}
        {c.gaps.length > 0
          ? <> · 缺口：<strong>{c.gaps.join('、')}</strong></>
          : ' · 无缺口'}
        {' · '}vintage 状态：<strong data-card-vintage-label="1">{card.vintage.label}</strong>
        （<code>{card.vintage.vintageId}</code>，产物级绑定）
      </p>
      {card.vintage.frozenMessage ? (
        <p className="fs-frozen-vintage" data-card-frozen-vintage="1">
          ★ {card.vintage.frozenMessage}
        </p>
      ) : null}
      <p
        className="fs-rowconf"
        data-card-row-confidence-line="1"
        data-row-confidence-status={card.rowLevel.status}
        data-denominator-status={card.rowLevel.denominatorStatus}
      >
        行级可信度：<strong>{card.rowLevel.label}</strong>
        {' · '}分母口径：<code>{card.rowLevel.denominatorStatus}</code>（{card.rowLevel.denominatorLabel}）
        {card.rowLevel.fields ? (
          <>
            {' · '}证据 <strong>{numText(card.rowLevel.fields.evidenceCount)}</strong> 条
            {' · '}强证据 <strong>{numText(card.rowLevel.fields.strongCount)}</strong>
            {' · '}有链接 <strong>{numText(card.rowLevel.fields.withUrlCount)}</strong>
            {' · '}标的映射 <code>{card.rowLevel.fields.relatedSecuritiesStatus ?? 'UNKNOWN'}</code>
            {' · '}SA <code>{card.rowLevel.fields.saStatus ?? 'UNKNOWN'}</code>
            {' · '}阶段复审距今天数{' '}
            <code>{numText(card.rowLevel.fields.stageReviewAgeDays)}</code>
            {' · '}core_unknown_fields{' '}
            <code>
              {card.rowLevel.fields.coreUnknownFields === null
                ? 'UNKNOWN'
                : card.rowLevel.fields.coreUnknownFields.length
                  ? card.rowLevel.fields.coreUnknownFields.join(' / ')
                  : '[]'}
            </code>
          </>
        ) : null}
        {card.rowLevel.missing.length > 0 ? (
          <>
            {' · '}缺：<strong data-row-confidence-missing="1">{card.rowLevel.missing.join('、')}</strong>
          </>
        ) : null}
        {card.rowLevel.missingReason ? (
          <>
            {' · '}missing_reason：<code>{card.rowLevel.missingReason}</code>
          </>
        ) : null}
      </p>

      {/* ③ 推导链（默认折叠；每环带出处） */}
      <details className="fs-chain" data-derivation="1">
        <summary className="fs-chain-summary">
          推导链（{card.chain.length} 环：原始事件 → 板块映射 → 历史类似结构 → 当时后续 → 与现在的差异）
        </summary>
        <ol className="fs-chain-list">
          {card.chain.map((s) => <ChainRow key={s.key} step={s} />)}
        </ol>
        <p className="fs-chain-note">
          每一环都只复述已发布产物里的字段；本层不重算、不打分、不排序。
        </p>
      </details>
    </li>
  );
}

export interface FirstScreenProps {
  /** 位置带（由容器用 `positionBandOf(monthThemeCount, themeCount, today)` **只算一次**，与地图共用） */
  band: PositionBand;
  /** 历史对象索引（用于推导链「当时后续」的生命周期；缺省时该环如实说明不可用） */
  campaignsById?: Map<string, TimelineCampaign>;
}

export function FirstScreen({ band, campaignsById }: FirstScreenProps) {
  const { doc: rowConfidenceDoc } = useRowConfidenceDoc('candidate_digest');
  const cards = conclusionCardsOf({ campaignsById, rowConfidenceDoc });

  return (
    <section className="fs" id="first-screen" aria-label="首屏：位置带与结论卡">
      <div className="fs-band" data-position-band="1">
        <span className="fs-band-step">
          Today <code>{band.today}</code>
        </span>
        <span className="fs-band-arrow">→</span>
        <span className="fs-band-step">年内第 <strong>{band.isoWeek}</strong> 周</span>
        <span className="fs-band-arrow">→</span>
        <span className="fs-band-step">
          本月在窗主题{' '}
          <strong>{band.monthThemeCount === null ? '—' : band.monthThemeCount}</strong> 个
        </span>
        <span className="fs-band-arrow">→</span>
        <a className="fs-band-link" href="#view-calendar">进入历史同期</a>
        <span className="fs-band-note">
          计数来自下方月份 × 主题甘特图的同一份产物（共 {band.themeCount === null ? '—' : band.themeCount} 个主题）；
          只描述位置，不作推断。
        </span>
      </div>

      {/* ★ 2026-12-29：THREEC-LAB「当前状态」查询 —— 全局位置上的紧凑状态条。
          只放在这里（首屏全局位置），不得渲染进任何历史波段详情面板；
          甘特图仍是第一视觉，本条不占主体。 */}
      <StageReplayStrip />

      {/* ★ 2026-12-28：甘特图接替第一视觉后，结论卡默认折叠 —— 保证 1440×900 首屏
          直接看到下方「月份 × 主题历史分布甘特图」主体；内容一项不删，点开即可看。 */}
      <details className="fs-cards-fold" data-conclusion-cards="1">
        <summary className="fs-cards-summary">
          现在能看什么：{cards.length} 张结论卡（默认折叠：结论 / 可信度 / 推导链；内容一项不删）
        </summary>
        <p className="fs-cards-note">
          只列<strong>当前研究对象</strong>（已退出跟踪的不进首屏），按 Research 侧跟踪档位排序；
          结论一句话只复述该卡已登记事实；本页不给任何建议、排序依据或推断；
          推导链默认折叠，每一环都写明出处。
        </p>
        <ol className="fs-list">
          {cards.map((card) => <Card key={card.id} card={card} />)}
        </ol>
      </details>
    </section>
  );
}
