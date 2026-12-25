---
status: audit
owner: AI-analysis
date: 2026-12-25
supersedes: null
---

# 独立复核：ThreeC 重构 Stage C（事件账本 / 别名 legacy / 消费边界 / 生成访问层）

> | 项目 | 值 |
> |---|---|
> | 性质 | **独立复核（只读）**：未参与实现；把 Stage C 自述当作待验证项，逐条实算 / 实跑；未修改被复核代码与数据，未 commit / push |
> | 基线 | `HEAD 1eb381c`（main）+ 工作树未提交改动（Stage A/B/C） |
> | 环境 | Windows + PowerShell 7 + `C:\Python312\python.exe`；Node / npm / tsc 可用 |
> | 方法 | ① 自写独立脚本（**不调用** `research/governance` 的校验器）逐个读 428 个事件文件重算哈希链、独立重放并与 `state.json` 对账；② 对 386 个版本文件与 37 个消费 key 逐文件回磁盘重算 sha256；③ 实跑 `test_stage_c_governance.py`（12 项）与 Stage C 全部门禁；④ 对比 `HEAD:src/data/artifacts.ts` 与 `artifacts.generated.ts` 的导出集合；⑤ 在沙盒副本中把 `expires_on` 改成过去日期验证 G4；⑥ 构造 17 种绕过样本测试直连扫描；⑦ 用 `HEAD` 快照重跑 `vitest` 对照基线 |

---

## 〇、结论

**Stage C 可验收，无阻断性返工项。** 6 条待验证声明中 5 条 **PASS**、1 条 **PASS（附注）**（`artifacts.generated.ts` 保留全部 38 个既有导出，另按设计 §3.3 规则 5 新增 2 个别名导出，非静默替换）。重点怀疑点结论：

- **哈希链是真完整**：独立重算 428 个事件的 `prev_event_sha256` / `head`，0 断裂；`state.json` 的 `through_seq=428`、`head_event_sha256`、`event_count` 与独立重放投影一致。
- **等价夹具不是自己跟自己比**：`test_stage_c_governance.py` 的比较两侧是「旧表（`consumption_manifest` / `POINTERS` / `artifact_family_baseline` / `archive MANIFEST`）」与「账本投影 / 由账本生成的兼容视图」，不是账本投影 vs 它自己生成的产物。**但夹具自身不重算磁盘 sha**（只比旧表与投影里的 sha 字符串），另 `family_baseline` 只做「旧表 ⊆ 账本」单向比对；这两点已由本复核的独立磁盘核对补足（37/37、386/386 全一致）。
- **legacy 到期机制真的会判红**：`expires_on` 改成过去日期后，`validate_ledger` 输出 `legacy 别名已过期（G4 判红）`，`check_consumption_boundary` 同时报违规。
- **直连扫描有已知盲区**：字面量 `import` / `from` / `require` / 内联注释 / 多行 import 都能抓到；**非字面量动态 import、模板字符串、`import.meta.glob`、`fetch` / `new URL`、以及「生产文件经测试路径 helper 中转」会漏过**（见第六节）。
- **旧表未删、未降级**：`POINTERS.json`、`archive/MANIFEST.json`、`consumption_legacy_allowlist.json`、`consumption_baseline.json` 相对 HEAD 无改动；`consumption_manifest.json` 只改了 37 个 key 的 `consumers`（`artifacts.ts` → `artifacts.generated.ts`），`sha256 / file / version / family / imports` 全部未变；`consumption_registrations.json` 为 +37 条追加登记。
- **17 个 jsdom 错误是既有基线**：在 `HEAD` 快照上重跑 `vitest`，同样 1 failed（本机无 `python3`）+ 17 errors + 1577 passed，与当前工作树逐项一致。

| # | 自述 | 判定 | 一句话依据 |
|---|---|---|---|
| 1 | 账本 428 事件、无 BOM/LF/≤3449B、哈希链完整、checkpoint `through_seq=428` | **PASS** | 独立重算 428/428 链一致；最大 3449B（`000102-LEGACY_IMPORTED.json`）；`state.json` head 与独立重算一致；386 个版本文件磁盘 sha 0 不一致 |
| 2 | 37 key 映射、`flu` current v0_7 / legacy v0_4（2027-03-31）、`new_theme_radar` current v0_9、v0_11/v0_12 未别名 | **PASS** | `consumption_map_v0_1.json` 37 行 0 问题；独立重放别名与 map 一致；`new_theme_radar_view/evidence` 仅 `current=v0_9`，版本含 v0_11/v0_12 |
| 3 | `artifacts.generated.ts` 确定性生成；`artifacts.ts` 为 `export *` 兼容层；符号与路径不变 | **PASS（附注）** | 两次生成逐字节一致、无 BOM/CR/时间戳；HEAD 38 个导出 **0 丢失、0 改路径**；**新增 2 个** `fluHistoricalEvents`(v0_7) / `fluHistoricalEventsLegacy`(v0_4)，属设计 §3.3 规则 5 预期，非替换 |
| 4 | 等价夹具 12 项证明新视图 == 旧表（37 key / 8 POINTERS / 78 族 223 文件 / 18 归档 / CHAIN 9/14） | **PASS（附注）** | 12 项全过；比较两侧为旧表 vs 账本投影；独立核对 37/37、386/386 磁盘 sha 一致。附注：夹具不直接回磁盘算 sha；family 只验旧表 ⊆ 账本（账本同目录实有 141 族/295 文件，多出 63 族/72 文件不在旧表） |
| 5 | 直连禁止由 `check_consumption_boundary.py` 静态扫描，测试目录按路径自动豁免，0 违规 | **PASS（附盲区）** | 实跑 207 文件、访问层 import 37、测试直连 34、violations 0；测试按 `__tests__`/`.test.`/`.spec.` 路径规则自动列出，无手工白名单；盲区见第六节 |
| 6 | 旧五表未删、未降级；`consumption_manifest.json` 在夹具通过后才重生成 | **PASS（附注）** | 无删除；POINTERS/archive MANIFEST/allowlist/baseline 无 diff；manifest 仅 `consumers` 变化；旧 `audit_consumption_refs.py --check` 仍 PASS（但有 40 条 WARN）。「先后顺序」无法从单工作树证明，只能证明最终态一致 |

---

## 一、独立重算哈希链（不复用其校验器）

自写脚本 `review_stage_c_independent.py` 直接读 `research/ledger/events/`：

| 项 | 独立实测 |
|---|---|
| 事件文件数 | **428**（2 `VINTAGE_REGISTERED` + 386 `LEGACY_IMPORTED` + 39 `ALIAS_SET` + 1 `ARTIFACT_FROZEN`） |
| 文件名 / seq 连续性 | 1..428 连续，`seq` / `type` 字段与文件名一致 |
| UTF-8 无 BOM / LF / 结尾换行 | 428/428 通过（无 `\xef\xbb\xbf`、无 `\r`、均以 `\n` 结尾） |
| 单事件大小 | 最大 **3,449 B**（`000102-LEGACY_IMPORTED.json`），全部 ≤ 8192 B；`claims` 无内联 |
| `prev_event_sha256` 链 | 逐文件 `sha256(raw)` 递推：**0 断裂**；首事件 prev = 64 个 `0` |
| 独立重算 head | `fb7f92223af91c816fce93a24af811ad3ae76c0a6bd289ebdae09588b7794a61` |
| `state.json` checkpoint | `through_seq=428`、`head_event_sha256` 与重算 head 一致、`event_count=428`、`projection_sha256` 与 state 自身投影摘要一致 |
| 独立重放对账 | 自写最小重放得到 200 artifacts / 386 versions / 39 aliases；与 `state.json` 逐字段（sha/path/family/bytes/embedded_version/status/source_event_seq/vintage/alias.label/previous/owner/expires_on/seq）对比 **0 差异** |
| 版本文件回磁盘 | 386 个版本路径全部存在，逐文件 sha256 与账本记录 **0 不一致 / 0 缺失** |

> 附：39 条 `ALIAS_SET` = 37 个消费 key + 2 个 Research-only 指针（`peak_referent` v0_5、`structural_analogy_rule_set` v0_3），与 `seed_ledger.py` 的 `POINTER_ONLY_ALIASES` 对应。

---

## 二、37 key 映射与双版本裁决

独立核对 `research/migrations/consumption_map_v0_1.json` 与事件重放：

- 行数 37，key 唯一 37，全部能解析到 `(artifact_id, alias)`；`source_file` / `sha256` / `label` 与账本一致；37 个磁盘文件重算 sha256 与行内 sha 一致（0 问题）。
- `flu_historical_events`：`current` = **v0_7**；`legacy:flu` = **v0_4**，`owner=product`，`expires_on=2027-03-31`，`reason` 非空；账本版本含 v0_1…v0_7。
- `new_theme_radar_view` / `new_theme_radar_evidence`：别名集合均只有 `{"current"}` 且指向 **v0_9**；版本列表均含 v0_6…v0_12（含 **v0_11 / v0_12**，均未设别名）；v0_12 的 `vintage_id=HS-2026-12-11`、`vintage_state=EMBEDDED`、`embedded_version=0.12`。
- 访问层 `ARTIFACT_META` 37 项；`flu_historical_events@0.4` 标 `legacy: true`，`@0.7` 标 `legacy: false`；`index` 标 `governance_flag: DRAFT_CONSUMED`。

---

## 三、等价夹具是否真等价

读 `research/governance/test_stage_c_governance.py` 并实跑：**12 tests OK（18.7s）**。

| 测试 | 比较的两侧 | 是否真等价 | 备注 |
|---|---|---|---|
| `test_01` 37 key | 账本投影（`resolve_alias`）vs `contracts/consumption_manifest.json` + `consumption_map` | 是（旧表 vs 新投影） | 逐字段比 path/sha/family/version/export/consumers；**未直接读磁盘算 sha**，只比两侧字符串。本复核独立回磁盘核对 37/37 + 386/386 全一致 |
| `test_02` 8 POINTERS | 旧 `research/current/POINTERS.json` vs 由账本生成的 `pointers_compat.json` | 是 | 8 key 集合相等、逐 key 字段相等；`_meta` 标 `DRAFT_CONSUMED` / `DRAFT` |
| `test_03` 78 族 223 文件 | 旧 `contracts/artifact_family_baseline.json` vs 账本 family 投影 | **单向**（旧表 ⊆ 账本） | 78 族 223 文件全部在账本且清单相等；但账本在 `research/current` + `reports` 同口径下有 **141 族 / 295 文件**，多出 63 族 / 72 文件（未登记族如 `CF-*`/`CL-*`/`FO-*`/README/`new_theme_radar_view/evidence` 等）被测试忽略；测试未断言投影集合 == 基线集合 |
| `test_04` 18 归档 | 旧 `research/archive/MANIFEST.json` vs 账本版本 | 是 | 18 条逐条核对 archived_path/sha/bytes/family/label/artifact_version，全一致 |
| `test_05` CHAIN 14 节点 | 报告结构 + 保留 CHAIN | 是（结构级） | 报告 14 节点；`status_counts = {COVERED: 9, FROZEN_SKIP: 3, INTERNAL_SKIP: 1, UNKNOWN: 1}`，`covered=9/14`；未覆盖 `frontier_board_v0_1` / `candidate_ledger_v0_2` / `historical_replay_v0_1` / `historical_replay_v0_2` 如实保留，`check_derived_chain_v0_1.py` 仍在 |
| `test_06` 双版本 | 账本别名 / 版本 | 是 | `flu` 与 `new_theme_radar` 裁决与第二节一致 |
| `test_07` 访问层 | `ARTIFACT_META` vs manifest | 是 | 37 项，全部 import 在生成文件中 |
| `SandboxTests` / `MinimalGateTests` / `BoundaryTests` | 沙盒与合成根 | 是 | 覆盖发布→traced_run→ALIAS_SET→回滚→RETRACTED、G1、G4、G0、直连边界；均为独立临时根，不读写真实账本 |

**夹具强度结论**：不是「账本投影 vs 它自己生成的产物」，核心对账方向成立；两处需诚实标注（非阻断）：① 夹具未回磁盘校验 sha（本复核已补）；② family 基线是单向包含，不是集合相等。

---

## 四、`artifacts.generated.ts` 是否改变行为

对比 `git show HEAD:src/data/artifacts.ts` 与当前 `src/data/artifacts.generated.ts`：

| 项 | 结果 |
|---|---|
| HEAD 导出符号 | 38 个（32 个 `export { default as … } from` + 6 个 `export const load… = () => import(...)`） |
| 生成文件导出符号 | 40 个（34 default + 6 lazy） |
| 丢失导出 | **0** |
| 既有导出路径/类型改变 | **0**（38/38 specifier 与 kind 完全一致） |
| 新增导出 | **2 个**：`fluHistoricalEvents` → `@current/flu_historical_events_v0_7.json`（current）；`fluHistoricalEventsLegacy` → `@current/flu_historical_events_v0_4.json`（legacy）。设计 §3.3 规则 5 明确要求为 `(artifact_id, alias)` 生成显式 key，属**追加**，不替换既有符号 |
| legacy/current 是否被悄悄互换 | 否：`fluHistoricalEventsV0_4` 仍指 v0_4、`V0_7` 仍指 v0_7；`newThemeRadarView` / `loadNewThemeRadarEvidence` 仍指 v0_9；SA / K 线 / early observation 等全部指向 HEAD 同一文件 |
| `artifacts.ts` 现状 | 仅 `export * from './artifacts.generated';`（兼容层，路径不变） |
| 确定性 | 连续两次 `build_all` 输出 5 个文件逐字节一致；磁盘生成物与重算一致；无 BOM、无 CR、以 LF 结尾、无时间戳 |
| 类型检查 | `npx tsc -b` 退出 0 |

> 严格按字面，「符号不变」应读作「既有符号与路径不变」；实际多出 2 个设计预期的别名导出。若验收要求导出集合严格相等，需在声明中改为「既有符号不变 + 新增 2 个别名导出」。

---

## 五、legacy 到期机制实测

未改动仓库内任何事件文件（`000399-ALIAS_SET.json` 为 `legacy:flu` 的 `expires_on=2027-03-31` 所在事件）；用两种只读/沙盒方式实测：

1. **真实账本 + 注入未来日期（只读）**：`validate_ledger(None, today="2027-04-01")` →
   `FAIL: legacy 别名已过期（G4 判红）：flu_historical_events@legacy:flu expires_on=2027-03-31`（`legacy_expired=1`，其余 0 失败）；同一天 `check_consumption_boundary.scan` 报 `legacy 别名过期：flu_historical_events@legacy:flu expires_on=2027-03-31`。
2. **沙盒副本真实改 `expires_on`**：复制事件目录到 `.tmp` 沙盒，把 seq 399 的 `expires_on` 改为 `2020-01-01` 并重连后续事件哈希链、重建 state → `validate_ledger(sandbox)` 出现 `legacy 别名已过期（G4 判红）：flu_historical_events@legacy:flu expires_on=2020-01-01`，边界扫描同样报违规。

**注意**：若直接在真实事件文件上改 `expires_on`，该事件字节变化会先让下一个事件的 `prev_event_sha256` 失配（哈希链断裂），G4 会以「事件哈希链断裂」判红而非到期判定；这符合「哈希链只作手工编辑检测」的设计，但说明**直接手改不可作为到期测试方式**。到期路径本身已由上面两种方式证实有效。

---

## 六、直连扫描盲区实测

在 `.tmp` 合成根构造 17 个样本跑 `check_consumption_boundary.scan`：

| 样本 | 结果 |
|---|---|
| `import * as x from '@current/x.json'` | 抓到 |
| `require('@current/x.json')`（字面量） | 抓到 |
| `export { default as x } from '@current/x.json'` | 抓到 |
| `import(/* chunk */ '@current/x.json')` | 抓到 |
| 跨行 `import {\n…\n} from\n'@current/x.json'` | 抓到 |
| `const p='@current/x.json'; import(p)`（变量） | **漏** |
| `import('@current/' + 'x.json')`（拼接） | **漏** |
| `` import(`@current/x.json`) ``（模板字符串） | **漏** |
| `` const name='x'; import(`@current/${name}.json`) `` | **漏** |
| `require(p)`（变量） | **漏** |
| `import.meta.glob('@current/*.json')` | **漏** |
| `fetch('/research/current/x.json')` | **漏** |
| `new URL('@current/x.json', import.meta.url)` | **漏** |
| 生产文件 `src/n_test_helper_bypass.ts` import `./components/__tests__/helper.ts`，helper 内直连 `@current` | **漏**（helper 按路径豁免，生产文件只 import 相对 helper） |
| 访问层字面量 import | 允许（符合规则） |
| 兼容层 `export * from './artifacts.generated'` | 允许（符合规则） |

**已知盲区归纳**：
1. 只匹配字面量引号字符串（`'` / `"`），**不解析表达式**：变量、拼接、模板字符串、`require(var)` 均漏；实现是正则 + 手写注释剥离，不是设计 §3.6 所说的 Python AST，因此抓不到 `ImportExpression` 的非字面量参数。
2. 不识别 `import.meta.glob`、`fetch`、`new URL` 等非 import 语法的静态资源读取。
3. 测试豁免纯按**路径**（`__tests__` 任一路径段 / `*.test.*` / `*.spec.*`），生产文件可经测试路径模块中转；虽然 Vite 打包通常会摇掉未引用代码，但该路径本身未被规则拦截。
4. 仅扫描 `src/` 下 `.ts/.tsx/.js/.jsx/.mjs/.cjs`；其他目录/扩展名不覆盖。

当前真实仓库 0 违规、扫描 207 文件、访问层 import 37、测试直连 34 条自动列出，且访问层每个 import 均核对「文件存在 + 在账本 + 非 RETRACTED + 磁盘 sha 与账本一致」，这一层是实打实的。建议 Stage D 换成 AST 或补一条「生产代码不得 import `__tests__` 路径」的规则。

---

## 七、旧表是否被动过

`git diff HEAD` 核对：

| 文件 | 状态 |
|---|---|
| `research/current/POINTERS.json` | **无 diff** |
| `research/archive/MANIFEST.json` | **无 diff** |
| `contracts/consumption_legacy_allowlist.json` | **无 diff** |
| `contracts/consumption_baseline.json` | **无 diff** |
| `exports/`、`research/research/reports/`、`research/current/`（除 Stage A 的 v0_12 未跟踪文件） | **无 diff** |
| `contracts/consumption_manifest.json` | 有 diff：37 个 key 的 `consumers` 由 `src/data/artifacts.ts` → `src/data/artifacts.generated.ts`；`scan.aliases` 增 `@artifacts`；`sha256 / file / version / family / imports` **全部未变** |
| `contracts/consumption_registrations.json` | 有 diff：entries 15 → 52（+37 条 `artifacts.generated.ts` 登记，全部为新增） |
| `contracts/artifact_family_baseline.json` | 有 diff：仅新增 `new_theme_radar_v0_12.json`（Stage A 收尾，2026-12-24 条目） |
| `research/schema/schema.sql` | **无 diff** |

- 旧门禁 `python research/scripts/audit_consumption_refs.py --check`：**exit 0 PASS**；但输出 **40 条 WARN**「消费关系消失（请 --seed-baseline 收口）：… ← src/data/artifacts.ts」——原因是旧 `consumption_baseline.json` 仍记录旧访问层 `artifacts.ts`，未随 manifest 重播种。不是失败，但属于迁移期噪声，Stage D 收口时需处理。
- 「`consumption_manifest.json` 在夹具通过后才重生成」：单工作树无法还原时间顺序；只能确认最终态与夹具/账本一致，且 manifest 的 `consumers` 已指向新访问层。此条按最终态判 PASS，不宣称已证明先后顺序。
- 旧表数量与名称未减少；Stage C 新增文件均在 `research/ledger/`、`research/registry/`、`research/migrations/`、`research/governance/`、`src/data/artifacts.generated.ts`。

---

## 八、`npm test` 17 个 jsdom 错误基线对照

| 运行 | Test Files | Tests | Errors |
|---|---|---|---|
| 当前工作树（`npm test`） | 1 failed / 73 passed（74） | 1 failed / 1577 passed（1578） | **17 errors** |
| `HEAD` 快照（`git archive HEAD` + vitest） | 1 failed / 73 passed（74） | 1 failed / 1577 passed（1578） | **17 errors** |

- 唯一失败用例两边完全相同：`buildProvenanceConsistency.test.ts` 的「解析器实跑」调用 `python3 scripts/resolve_sa_artifact.py --json`，本机无 `python3`（环境基线，非 Stage C 引入）。
- 17 个错误两边同为 `ERR_REQUIRE_ESM`（`html-encoding-sniffer` → `@exodus/bytes/encoding-lite.js`），属于既有依赖组合问题，**不是 Stage C 回归**。
- 其余 73 个测试文件（含 2 个 Stage C 修改过的对照测试）全部通过；`npx tsc -b` 退出 0。

---

## 九、非阻断观察与建议

1. **等价夹具补强**：在 `test_01` 中直接对 37 个 `source_file` 重算磁盘 sha256（现在只比 manifest/map 字符串）；在 `test_03` 增加「账本同口径文件集合 == 基线集合」或显式列出基线外 72 个文件的白名单，避免「旧表 ⊆ 账本」被读成「相等」。
2. **CHAIN 覆盖**：9/14 已覆盖；`candidate_ledger_v0_2` 为 `UNKNOWN`（NO_DECL）、3 个 `FROZEN_SKIP`、1 个 `INTERNAL_SKIP`。保留 CHAIN 的做法正确，Stage D 退役前需把 `UNKNOWN` 节点补声明或明确豁免。
3. **直连扫描升级**：建议 Stage D 用 AST（或至少补模板字符串/动态 import 参数/`import.meta.glob`/`fetch`/测试路径中转规则），当前正则方案有第六节列出的盲区。
4. **旧门禁噪声**：`audit_consumption_refs.py --check` 的 40 条 WARN 建议在 Stage D 重播种 baseline 或显式声明过渡期允许，避免长期噪音掩盖真告警。
5. **G1 observed 在真实种子账本上未实际触发**：386 条均为 `LEGACY_IMPORTED`，`observed checked=0`；G1「声明 ⊆ 实读」目前只在合成/沙盒测试中验证。首个新 `ARTIFACT_PUBLISHED` 发布时应做一次带 `traced_run` 的真实演练。
6. **`state.json` / `current.json` 体积**：分别约 529 KB / 520 KB，且内容有重叠；不影响正确性，后续可考虑精简投影字段。

---

## 十、复核范围与限制声明

- 本复核为**只读**：未修改 `research/ledger/**`、`research/registry/**`、`research/migrations/**`、`research/governance/**`、`src/**`、`contracts/**` 中任何被复核文件；未 commit / push。
- 唯一新增交付物是本报告；另按 `build_docs_index_v0_1.py` 规则更新 `docs/INDEX.md` 索引行（与前序复核文档一致）。
- 临时验证脚本与快照均位于 `.tmp/`（gitignore），不进入版本控制；legacy 到期测试使用 `.tmp` 沙盒副本与只读 `today` 注入，未改动真实事件文件。
- 本机无可用 `python3`（WindowsApps 存根），`buildProvenanceConsistency.test.ts` 的解析器实跑失败属环境基线；Python 门禁统一使用 `C:\Python312\python.exe` 运行。
- 未运行 1.3 GB `history_scan.db` 相关的行情复算门禁（本机无库，属环境层），Stage C 账本/边界/生成器门禁均已实跑。

---

*本文件为独立复核交付，非实现说明；Stage C 的最终采纳与后续修复由实现方与用户决定。*
