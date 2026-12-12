import { useEffect, useMemo, useState } from 'react';
import type { TimelineDataSource } from '../../data/timeline/timelineTypes';
import type { Selection } from '../Timeline/Timeline';
import type { HistoricalCaseAnalogyContext } from '../../data/timeline/historicalCase';
import {
  defaultCurrentCandidateParse,
  type CurrentCandidateDataset,
} from '../../data/timeline/currentCandidate';
import { StructuralAnalogySection } from './StructuralAnalogySection';

interface CurrentTimeLensProps {
  dataSource: TimelineDataSource;
  /** A股市场日期基准（Asia/Shanghai）；本视角不再使用，保留以兼容既有接线。 */
  today: string;
  /** 现有选中态（与 Timeline 共用）。 */
  selection: Selection;
  /** 现有选中回调（点击 SA 内历史对象 → 打开 Campaign Detail）。 */
  onSelect: (sel: Selection) => void;
  /** 从 Structural Analogy 打开 Historical Case 时携带 SA 上下文（透传到 CampaignDetail）。 */
  onOpenHistoricalCase?: (sel: Selection, ctx: HistoricalCaseAnalogyContext) => void;
  /**
   * Current Candidate 数据集（Phase 7）。
   * 缺省 → 消费 canonical 数据集（`research/current/current_candidates.json`）。
   */
  currentCandidates?: CurrentCandidateDataset | null;
  /** 外部请求聚焦的候选（如「本期快照」的研究对象）→ 切换选择器。 */
  focusCandidateId?: string | null;
}

/**
 * Structural Analogy 视角（2026-12-08 产品定义裁决 A 之后）。
 *
 * ## 这一屏只做一件事
 * **对象选择器 → 该对象的结构对应解释（SA）**。
 *
 * 原先这里同时渲染了：完整的当前候选列表（与下方「当前侧（辅助）」重复）、
 * 日历同期内容（与 Calendar Lens 重复）、周级 Historical Cycle Map —— 同一页面出现
 * 两个当前候选列表、两套日历同期。现在完整候选清单只保留在「当前侧（辅助）」，
 * 本视角只保留唯一的结构对应入口（AGENTS.md §5：Current → Historical 唯一入口）。
 *
 * 语义不变：SA 解释由 Research 侧判定并冻结，产品只读展示，不重算、不评分、不排序。
 */
export function CurrentTimeLens({
  dataSource,
  onSelect,
  onOpenHistoricalCase,
  currentCandidates,
  focusCandidateId,
}: CurrentTimeLensProps) {
  const dataset = useMemo(
    () => currentCandidates ?? defaultCurrentCandidateParse().dataset,
    [currentCandidates],
  );
  const candidates = dataset.candidates;

  const [pickedId, setPickedId] = useState<string | null>(focusCandidateId ?? null);

  // 外部聚焦（「本期快照」研究对象）→ 切换选择器；不覆盖用户的其他手动选择。
  useEffect(() => {
    if (focusCandidateId) setPickedId(focusCandidateId);
  }, [focusCandidateId]);

  // 选择器值必须真实存在于数据集；否则回退到第一个对象（不显示不存在的对象）。
  const activeId =
    pickedId && candidates.some((c) => c.candidate_id === pickedId)
      ? pickedId
      : (candidates[0]?.candidate_id ?? null);

  // 历史对象显示名：campaign_id → title（**纯查找，不做判定**）
  const historicalLabelOf = useMemo(() => {
    const map = new Map<string, string>();
    for (const y of dataSource.years()) {
      for (const c of dataSource.yearData(y).campaigns) map.set(c.campaign_id, c.title);
    }
    return (id: string) => map.get(id) ?? null;
  }, [dataSource]);

  return (
    <section className="ctl-view" aria-label="结构类比（当前 → 历史）">
      <h3 className="tl-layer-title">
        结构类比
        <span className="ctl-tag">当前 → 历史 · 研究 · 非预测</span>
      </h3>

      <p className="ctl-sub">
        选择一个当前研究对象，查看 Research 侧冻结的
        <strong>结构对应解释</strong>（为什么对应 / 哪里不同 / 哪些维度未知）。
        完整候选清单见页面下方「当前侧（钻取）」。
      </p>

      {candidates.length === 0 ? (
        <p className="ctl-empty">
          当前暂无经过验证的 Current Candidate 数据 —— 不编造结构对应。
        </p>
      ) : (
        <>
          <div className="ctl-object-picker" data-object-picker="1">
            <label htmlFor="ctl-sa-object">当前研究对象（{candidates.length} 个）</label>
            <select
              id="ctl-sa-object"
              value={activeId ?? ''}
              onChange={(e) => setPickedId(e.target.value || null)}
            >
              {candidates.map((c) => (
                <option key={c.candidate_id} value={c.candidate_id}>
                  {c.display_name}
                </option>
              ))}
            </select>
            <span className="ctl-hint">
              切换只决定「看哪一个对象的结构对应」；不是排名、不是概率、不是买卖建议，
              也不改变研究结论。
            </span>
          </div>

          {dataset.fixture && (
            <p className="ccs-fixture" role="status">
              <strong>示例 fixture（非真实研究数据）</strong>
              本页展示的是协议示例，用于验证链路，<strong>不是</strong>任何真实研究对象。
            </p>
          )}

          {activeId && (
            <StructuralAnalogySection
              candidateId={activeId}
              onSelect={onSelect}
              onOpenHistoricalCase={onOpenHistoricalCase}
              historicalLabelOf={historicalLabelOf}
            />
          )}
        </>
      )}
    </section>
  );
}
