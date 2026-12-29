# ThreeC 事件账本 Schema（v0_1）

权威形态：`research/ledger/events/<seq:06d>-<TYPE>.json`，每事件一文件。
- UTF-8 无 BOM、LF、结尾换行、单事件 ≤ 8192 字节；
- `seq` 从 1 连续递增；`prev_event_sha256` 指向上一个事件文件字节的 sha256（首个为 64 个 `0`）；
- 单写者锁：`research/ledger/.lock/`（`mkdir` 原子创建，进程退出删除）；
- `research/registry/ledger.jsonl` 只是生成视图（不提交，`.gitignore` 忽略）；
- `claims` **不得**内联进事件，只能通过 `claims_ref` 指向 `research/claims/`；
- 新发布产物（`ARTIFACT_PUBLISHED`）不得内嵌 `artifact_version / status / supersedes / supersedes_note`
  （G0 判红）；版本关系一律由 `ALIAS_SET` 表达。

## 事件类型（7 种封闭集合）

| 类型 | 必需字段 |
|---|---|
| `ARTIFACT_PUBLISHED` | `seq, prev_event_sha256, type, ts, actor, artifact_id, label, version_id, sha256, bytes, path, builder, params_hash, inputs_declared, reproducibility, verification, data_vintage, confidence_summary, claims_ref`（可选 `inputs_observed_ref, observed_status, unverified_observed, family, layer, kind, embedded_version, vintage_state`；`inputs_observed_ref` 必须指向随仓库提交的持久路径，通常为 `research/ledger/observed/<seq>.json`，不得指向被 `.gitignore` 忽略的 `.tmp/`） |
| `ALIAS_SET` | `seq, prev_event_sha256, type, ts, alias, artifact_id, label, previous, decided_by, decided_at, reason, gate_run`；`alias` 以 `legacy` 开头时另需 `owner, expires_on` |
| `ARTIFACT_RETRACTED` | `seq, prev_event_sha256, type, ts, target_seq, artifact_id, label, reason, decided_by` |
| `ARTIFACT_FROZEN` | `seq, prev_event_sha256, type, ts, artifact_id, label, frozen_kind, reason, decided_by, review_by` |
| `VINTAGE_REGISTERED` | `seq, prev_event_sha256, type, ts, vintage_id, source, content, availability, backup_location, verified_at, limitations, recorded_at` |
| `LEGACY_IMPORTED` | `seq, prev_event_sha256, type, ts, original_path, sha256, inferred_label, inferred_alias, inferred_embedded_fields, source_registry`（可选 `artifact_id, family, bytes, layer, kind, embedded_version, vintage_id, vintage_state, inferred_inputs`） |
| `ARTIFACT_OBSERVED_REF_CORRECTED` | `seq, prev_event_sha256, type, ts, target_seq, artifact_id, label, previous_inputs_observed_ref, inputs_observed_ref, reason, decided_by`（只追加、不就地改写已发布事件；`target_seq` 必须等于该版本 `ARTIFACT_PUBLISHED` 的 seq，`previous_inputs_observed_ref` 必须等于修正前的引用） |

## 别名键

`(artifact_id, alias)`：`current` / `candidate` 各至多一个；`legacy*` 可多个并存，
必须带 `owner / reason / expires_on`；`expires_on < 今天` 由 G4 判红。
`previous` 必须等于当前别名值（乐观并发）；回滚 = 追加新的 `ALIAS_SET`，不删旧事件。

## 投影与 checkpoint

`research/registry/state.json` 保存 `through_seq`、`head_event_sha256`、
`projection_sha256` 与投影；`build_registry.py --write` 默认增量、`--check --full` 全量重放对账。
`research/registry/current.json`、`pointers_compat.json`、`src/data/artifacts.generated.ts`
均由 `build_registry.py` 确定性生成，禁止手工编辑。
