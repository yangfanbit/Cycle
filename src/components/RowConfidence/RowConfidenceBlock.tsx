/**
 * RowConfidenceBlock —— 行级可信度的只读展示块（Campaign / SA / 季节窗口共用）。
 *
 * 边界：只展示 Research Stage B 行级字段与契约枚举文案；
 * 不评分、不排名、不产生任何预测概率；无行级数据时显示 UNKNOWN + 原因。
 */
import {
  CONFIDENCE_STATUS_LABEL,
  DENOMINATOR_STATUS_LABEL,
  exclusionsLabel,
  frozenVintageMessage,
  missingFieldsOf,
  nonComparableCount,
  vintageStateLabel,
  type RowConfidenceRow,
} from '../../data/timeline/rowConfidence';

export interface RowConfidenceBlockProps {
  row: RowConfidenceRow | null;
  /** 可选标签（例如「timeline_export · 本对象行」） */
  label?: string | null;
  /** row 为 null 时的原因（缺失原因必须写清，不得用 0 / 空白代替） */
  missingReason?: string;
  /** 紧凑模式：只显示状态 / vintage / 冻结提示 / UNKNOWN 缺失项 */
  compact?: boolean;
  /** 可选：替换分母定义的展示文案（季节窗口首屏用它避开绩效 / 命中类细则措辞） */
  denominatorNote?: string;
  /** 可选：行级 n 的展示标签（默认「行级 n」）；主题窗口聚合行用它区分「覆盖年份数」与对象数 / 次数 */
  nLabel?: string;
  /** 可选：可比 n 的展示标签（默认「可比 n（计入分母）」） */
  comparableNLabel?: string;
}

/** 非分母计数字段 → 可读名称（只做字段名映射，不改变数值与 role） */
const NON_DENOMINATOR_FIELD_LABEL: Record<string, string> = {
  'ThemeAnnualRow.comparableYears': 'ThemeAnnualRow.comparableYears（主题行全部历史年份数，不是本窗口计数）',
  sum_board_n_years_before_dedup: 'sum_board_n_years_before_dedup（去重前各板块覆盖年份数之和，未去重）',
  duplicate_year_occurrences_removed: 'duplicate_year_occurrences_removed（合并掉的重复年份计数）',
  participating_board_count: 'participating_board_count（参与板块数）',
  pit_eligible_years: 'pit_eligible_years（时点资格年份数）',
  oos_tests: 'oos_tests（oos 检验年数，另一个指标的分母）',
};

export function RowConfidenceBlock({
  row,
  label,
  missingReason,
  compact = false,
  denominatorNote,
  nLabel = '行级 n',
  comparableNLabel = '可比 n（计入分母）',
}: RowConfidenceBlockProps) {
  if (!row) {
    return (
      <div
        className="rc-block rc-unknown"
        data-row-confidence="UNKNOWN"
        data-row-confidence-missing="1"
      >
        {label ? <div className="rc-label">{label}</div> : null}
        <p className="rc-line">
          行级可信度：<strong>UNKNOWN（不知道）</strong>
          {' · '}missing_reason：<code>NO_ROW_DATA</code>
        </p>
        <p className="rc-note">
          {missingReason ?? '该对象没有行级口径 —— 这里我们不知道，不编造、不回退用产物级计数顶替。'}
        </p>
      </div>
    );
  }

  const frozen = frozenVintageMessage(row.vintage_state);
  const missing = missingFieldsOf(row);
  const nonComparable = nonComparableCount(row);
  const isUnknown = row.confidence_status === 'UNKNOWN';

  return (
    <div
      className={`rc-block rc-${row.confidence_status.toLowerCase()}`}
      data-row-confidence={row.confidence_status}
      data-vintage-state={row.vintage_state}
    >
      {label ? <div className="rc-label">{label}</div> : null}
      <p className="rc-line">
        行级可信度：<strong>{CONFIDENCE_STATUS_LABEL[row.confidence_status]}</strong>
        {' · '}vintage 状态：<span className="rc-vintage">{vintageStateLabel(row.vintage_state)}</span>
        {row.vintage_id ? <>（<code>{row.vintage_id}</code>）</> : null}
      </p>
      {frozen ? (
        <p className="rc-frozen" data-frozen-vintage="1">★ {frozen}</p>
      ) : null}

      {isUnknown ? (
        <div className="rc-unknown-detail" data-unknown-detail="1">
          <p className="rc-unknown-line">
            <strong>这里我们不知道：</strong>行级可信度为 UNKNOWN，missing_reason：{' '}
            <code>{row.missing_reason ?? 'UNKNOWN'}</code>
            {missing.length > 0 ? (
              <>
                ；缺的是：<strong>{missing.join('；')}</strong>
              </>
            ) : (
              '；缺失字段未在派生文件中逐条列出'
            )}
          </p>
        </div>
      ) : null}

      {!compact ? (
        <dl className="rc-kv">
          <dt>{nLabel}</dt>
          <dd>
            {row.n === null || row.n === undefined ? 'UNKNOWN' : row.n}
            {row.denominator_status === 'NOT_APPLICABLE' ? '（单对象行，分母不适用）' : ''}
          </dd>
          <dt>{comparableNLabel}</dt>
          <dd>{row.comparable_n === null || row.comparable_n === undefined ? 'UNKNOWN' : row.comparable_n}</dd>
          <dt>分母状态</dt>
          <dd>{DENOMINATOR_STATUS_LABEL[row.denominator_status] ?? row.denominator_status}</dd>
          <dt>分母定义</dt>
          <dd>{denominatorNote ?? row.denominator_definition ?? 'UNKNOWN'}</dd>
          <dt>排除项</dt>
          <dd>{exclusionsLabel(row)}</dd>
          <dt>不可比较观察数</dt>
          <dd>{nonComparable === null ? 'UNKNOWN' : nonComparable}</dd>
        </dl>
      ) : null}

      {row.non_denominator_counts && row.non_denominator_counts.length > 0 ? (
        <p className="rc-note">
          显式不是分母的计数：
          {row.non_denominator_counts
            .map(
              (c) =>
                `${c.field ? (NON_DENOMINATOR_FIELD_LABEL[c.field] ?? c.field) : '未标注'}${
                  c.value !== null && c.value !== undefined ? ` = ${c.value}` : ''
                }（${c.role ?? 'NOT_DENOMINATOR'}）`,
            )
            .join('；')}
        </p>
      ) : null}

      {!isUnknown && missing.length > 0 ? (
        <p className="rc-note">部分字段缺失：{missing.join('；')}</p>
      ) : null}

      {row.uncertainty === null || row.uncertainty === undefined ? (
        row.conclusion !== null &&
        row.conclusion !== undefined &&
        Object.prototype.hasOwnProperty.call(row.conclusion, 'hit_rate') ? (
          <p className="rc-note">区间未由 payload 提供（UNKNOWN）—— 不用点估计冒充精度。</p>
        ) : null
      ) : null}

      <p className="rc-note">
        来源：<code>{row.artifact_id}</code> · <code>{row.source_ref}</code> · layer <code>{row.layer}</code> ·
        confidence_status <code>{row.confidence_status}</code>
      </p>
    </div>
  );
}
