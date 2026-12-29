---
status: current
owner: ThreeC
updated_on: 2026-12-29
---

# 决策：Stage D 收尾（退役旧表 / builder 接入账本 / 移除 artifacts.ts 兼容层）

## 状态

已落地（工作区改动，未提交）。

## 决定

### 1. 退役五张旧表（设计 §5.2）

| 旧表 | 处置 | 理由 |
|---|---|---|
| `research/current/POINTERS.json` | 删除 | Stage D 定义：现行版本由事件账本 + 生成视图 `research/registry/current.json` / `pointers_compat.json` 表达；随 C11、`scripts/resolve_sa_artifact.py` 一并退役 |
| `contracts/consumption_registrations.json` | 删除 | 迁移种子已完成；消费关系由 `consumption_map_v0_1.json` + 账本别名 + G4 AST 边界检查取代 |
| `contracts/consumption_baseline.json` | 删除 | 同上；不再保留长期手工基线 |
| `contracts/consumption_legacy_allowlist.json` | 删除 | 双版本改由账本 `legacy` 别名（`owner/reason/expires_on`，过期 G4 判红）表达 |
| `contracts/artifact_family_baseline.json` | 删除 | 一 artifact 一 current 由账本别名约束；`check_family_version_count.py` 门禁一并退役 |

**不退役（避免凑数）**：
- `contracts/consumption_manifest.json`：保留为**生成视图**（`audit_consumption_refs.py --write`），供消费映射/账本门禁对账；
- `research/archive/MANIFEST.json`：G2 工作树清理未批准，归档与归档门禁保留；
- `CHAIN`（`check_derived_chain_v0_1.py`）：当前覆盖 9/14 节点 < 100%，按设计暂留；
- `docs/INDEX.md` / `docs/index_baseline.json`：文档分层属 Stage D 最后阶段，本次不动；
- `contracts/object_change_registry.json` + C0：领域对象变更登记，按设计保留。

**连带调整**：
- `refresh_downstream.py`：C11 退役（保留 C0–C10）；
- `scripts/resolve_sa_artifact.py` 删除；deploy.yml provenance 改读 `research/registry/current.json`；
- `research/scripts/check_family_version_count.py` 删除；deploy.yml 对应步骤移除；
- `build_shadow_ledger_v0_1.py --check` 从 deploy.yml 与 `test_vintage_governance.py` 移除（Stage A 影子对照依赖已退役旧表；历史影子产物保留不删）；
- `audit_consumption_refs.py` 去掉 baseline/registrations/legacy_allowlist 逻辑，仅生成/对账 `consumption_manifest.json`。

### 2. builder 接入账本

- `research/governance/traced_run.py`：审计钩子同时记录实际**读取**（`observed_inputs`）与**写入**（`observed_writes`）；`stage_writes=true` 时把产物目录写入重定向到 `.tmp/governed_run/<run_id>/staged/`。
- 新增 `research/governance/run_builder.py`：唯一执行入口 `python -m research.governance.run_builder ...`，运行 builder（traced_run）→ 校验注解 → `publish.publish` 发布并切换别名 → 重建生成视图。
- 新增 `research/governance/builders_v0_1.json`：清点 40 个 governed builder + 4 类例外（无版本就地改写 / 无 builder 脚本 / 已冻结历史版本 / 测试与治理辅助）。
- `check_ledger_gates.py` 新增 `check_builder_ledger`：校验 governed 脚本存在、例外有原因，并扫描产物目录发现**账本未登记文件**（绕过账本直写即判红）。

### 3. 移除 `src/data/artifacts.ts` 兼容层

- 删除 `src/data/artifacts.ts`；`src/` 全部消费 import 迁到 `src/data/artifacts.generated.ts`。
- **唯一入口** = `src/data/artifacts.generated.ts`（由 `build_registry.py` 从事件账本生成，不手改）。
- `check_consumption_boundary.py` 移除 `COMPAT_LAYER` 分支；若有人重建 `src/data/artifacts.ts` 直连产物，按普通非测试文件判红。
- `buildProvenanceConsistency.test.ts` / `snapshotVersionBinding.test.ts` 改为只读 `artifacts.generated.ts`。

## AGENTS.md 修改清单

1. **§4 现行指针**：删除「`research/current/POINTERS.json` 是唯一权威、C11 校验」段落；改为「事件账本唯一权威 + `research/registry/current.json` 生成视图」，指针表去掉手写版本号，改语义清单。
2. **§4.1 版本保留**：删除 `artifact_family_baseline.json` / `check_family_version_count.py --check` 作为同族版本数基线；改为「新版本只能走账本发布；一 artifact 一 current 由账本别名约束」。
3. **§5.1 Product 消费边界**：唯一入口从 `src/data/artifacts.ts` 改为 `src/data/artifacts.generated.ts`；消费 key 与现行版本对账改为账本别名；双版本白名单从 `consumption_legacy_allowlist.json` 改为账本 `legacy` 别名（过期 G4 判红）。
4. **§2 逻辑边界**：补充 builder 写入规则（必须经 `traced_run` + `publish` 账本发布，不得直写产物目录；例外登记在 `builders_v0_1.json`）。

## 影响

- 已发布产物字节未改动；仅生成视图（`research/registry/current.json`、`pointers_compat.json`、`consumption_manifest.json`、`consumption_map_v0_1.json`、`src/data/artifacts.generated.ts`）按新口径重生成。
- 前端行为不变：仅 import 路径从兼容层改为生成层（同名导出、同一 JSON 文件）。
- 部署 provenance 不再扫目录取最大版本，改读账本生成视图；`resolve_sa_artifact.py` 退役。
- 后续 builder `--write` 需经 `run_builder` 并提供 `research/annotations/<artifact_id>/<label>.json`，否则不会写入产物目录。
