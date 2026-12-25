---
status: audit
owner: AI-analysis
date: 2026-12-24
supersedes: null
---

# 独立复核：ThreeC 重构 Stage B（行级可信度契约与提取器）

> | 项目 | 值 |
> |---|---|
> | 性质 | **独立复核（只读）**：未参与实现；把 Stage B 自述当作待验证项，逐条实算 / 实跑；未修改被复核代码与数据，未 commit / push |
> | 基线 | `HEAD 1eb381c`（main）+ 工作树未提交改动（Stage A 改动 + Stage B 新增文件） |
> | 环境 | Windows + PowerShell 7 + `C:\Python312\python.exe`；Node/npm 可用 |
> | 方法 | ① 静态读 `extract_row_confidence_v0_1.py` 全部 1,829 行，定位对账两侧取值来源；② 自写独立脚本解析 5 个源 payload，重算行数与三类状态；③ 对 848 行逐行独立复算 `confidence_status / verification / missing_reason / n / comparable_n / denominator_status / exclusions / vintage_state`；④ 独立重取全部 `field_checks` 的原始 payload 路径并分类；⑤ 实跑门禁、`npm test` / `tsc -b` / `npm run build` 与 `PYTHON` 对照 |

---

## 〇、结论

**Stage B 可以验收，无阻断性返工项。** 自述 5 条全部 **PASS**；重点怀疑点「对账是不是自己跟自己比」结论为 **否**——对账右侧取的是原始 payload（及 contract/mapping），不是它刚生成的派生文件。另附 3 条非阻断观察（对账中有少量同变量/字面量断言、`stage_b_verification_v0_1.json` 不在 `--check` 产物清单内、契约 display_mapping 少一个未命中的状态键）。

| # | 自述 | 判定 | 一句话依据 |
|---|---|---|---|
| 1 | 产出契约 / 提取器 / 5 个派生文件 / `current.json` / 预览页 | **PASS** | 全部存在；5 个派生文件与对账文件名以源产物 sha256 命名，sha 与磁盘 / 映射表一致；`--check` exit 0 |
| 2 | 行级覆盖 848 行，111 / 477 / 260（分产物 89、68、623、6、62） | **PASS** | 独立解析 5 个源 payload 重算：行数与三类状态**逐项完全一致** |
| 3 | 逐字段对账 21,136 项，0 不一致 | **PASS** | 5 份对账 `fields_checked` 之和 = 21,136，`mismatch=0`；右侧全部取自原始 payload / 契约 / 映射，无任何检查读取派生文件；独立全量复算 848 行亦 0 差异（附对账强度说明） |
| 4 | `ThemeAnnualRow.comparableYears` 标为 `NOT_DENOMINATOR`，季节窗口分母为 `n_years` | **PASS** | 6 个 pattern 行 `n = comparable_n = n_years = len(years)`（8/8、12/12）；`comparableYears` 仅以 `role=NOT_DENOMINATOR, value=null` 出现，契约 / 预览页 / timeline notes 四处声明齐全 |
| 5 | 已发布产物字节未改，`src/`、`exports/` 无 diff | **PASS** | `git diff HEAD -- src exports research/research/reports research/current` 为空；5 个源产物磁盘 sha 与映射表一致；`research/current/` 仅有 3 个未跟踪的 `new_theme_radar_v0_12*`（属 Stage A 收尾，非 Stage B 产出） |

---

## 一、重点验证：对账右侧是原始 payload，不是派生文件

### 1.1 代码位置与取值链

- 源 payload 由 `build_all()` 从磁盘源产物读入：`extract_row_confidence_v0_1.py` L1247 `payload = load_json(full)`（`full` = `exports/timeline_export_v1.json` 等 5 个源产物），L1248 计算源 sha。
- 提取器 `EXTRACTORS[artifact_id](payload, ctx, mapping_row)`（L1314）只用这份**原始 payload** 与 `mapping_row` 构造内存中的行对象。
- 对账函数 `add_check()`（L146–164）只是比较 `payload_value` 与 `extracted_value`；`add_aggregate()`（L167–184）同理。两者都不读任何文件。
- 各提取器的右侧取值：
  - `extract_timeline_export`（L249–418）：L347–351 `pv = get_path(payload, "%s.%s" % (base, sub))`；`get_path` 定义在 L118–143，直接索引原始 payload 字典。
  - `extract_kline_confirmation`（L423–606）：L539–543 `pv = get_path(payload, ...)`；L552–559 `n/comparable_n` 取自 payload 的 `coverage.securities / with_data`；L560–568 取自 payload 的 `referent_review_status`；L570–577 按 payload 的 `coverage` 计数重算 `exclusions`。
  - `extract_sa_explanations`（L611–779）：L701–705 `pv = get_path(payload, src_path)`；L710–731 的 `n / comparable_n / exclusions / consistency.*` 全部由 payload 的 `dimensions` / `unknown_dimensions` / `supported_dimensions` / `unsupported_dimensions` 重算。
  - `extract_pattern_discovery_summary`（L784–984）：L909–913 `pv = get_path(payload, src_path)`；L914–935 由 payload 的 `n_years / years / pit_eligible_years / oos_tests` 重算。
  - `extract_early_observation`（L989–1148）：L1084–1088 `pv = get_path(payload, src_path)`；L1089–1118 由 payload 的 `market_layer.checkpoints` 与 `security_layer.per_security` 重算。
- 对账结果写入 `research/derived/confidence/<artifact_id>/<源sha>.reconciliation.json`（L1363–1390），来源是 `res["checks"]`（内存中的逐字段比对记录）。
- `cmd_check()`（L1776–1816）只做「重新 `build_all()` → 期望字节 vs 磁盘派生文件字节」的确定性校验，**不参与**字段对账，也不把派生文件喂回对账。

**结论：对账不是「派生文件 vs 派生文件」的自比。** 右侧是原始 payload 字段（以及 contract / mapping 的规则值），左侧是提取器在内存中构造的行字段。

### 1.2 对 21,136 条检查的独立分类与重取

自写脚本读取 5 份 `.reconciliation.json` 的 `field_checks`（共 21,136 条）并分类、按 `source_path` 独立回到原始 payload 重取：

| 类别 | 条数 | 说明 / 独立重取结果 |
|---|---:|---|
| 引用原始 payload 路径（字面路径） | 10,858 | 逐条用独立 `get_path` 回源重取；**0 条值不一致**（其中 202 条是 SA 的 `consistency.unknown_dimensions_vs_status`，右侧为排序后的列表，属顺序无关比较，非内容不一致） |
| 由 payload 字段投影（如 `themes`→main 主题名、`lifecycle`→stage 列表、`checkpoints.length`、`[*]`、`[status=NO_DATA]`） | 2,366 | 逐类用独立逻辑从原始 payload 重算，与对账中 `payload_value` **全部一致** |
| 契约 / 规则 / 映射断言（`RULE:*`、`contract.*`、`mapping.*`、`payload.embedded_version`） | 7,807 | 对照契约枚举、mapping 的 `sha256/vintage_id/vintage_state`、payload 内嵌版本字段；全部一致 |
| payload 中该键不存在（取值为 null） | 105 | 原始 payload 确实无此键，派生值为 null；非编造 |
| **合计** | **21,136** | `field_mismatch_count = 0` |

另外 `aggregate_checks` 共 46 条（版本号、各产物行数 / summary 计数 / 状态枚举 / 覆盖率计数等），逐条核对原始 payload 的聚合字段，**全部 match**。Stage B 自述的 21,136 是 `fields_checked` 之和（2,324 + 1,728 + 15,497 + 210 + 1,377），未含 46 条聚合检查；两者均 0 不一致。

### 1.3 对账强度的诚实说明（非阻断）

对账右侧不是派生文件，但也不是「第二套独立实现」：
- `timeline_export` 的 `conclusion.main_themes` / `conclusion.lifecycle_stages`（187 条投影检查）把同一个 Python 列表对象同时赋给行字段和 `payload_value`，属**同对象断言**（恒真）；
- `sa_explanation` 的 `n` 检查用字面量 `4` 对比（未从 `len(dimensions)` 重取；独立复核确认 623 行 payload 的 `dimensions` 均恰为 4 键）；
- `pattern_window` 的 `comparableYears.is_denominator` 检查为字面量 `False == False`。

这些不改变「右侧 = 原始 payload」的结论，也不影响 0 不一致的真实性。**本复核另做了 848 行全量独立复算（见第二节），0 差异**，可补足对账强度。

---

## 二、独立重算行数与三类状态

不引用 Stage B 的派生文件，直接解析 5 个源 payload（`C:\Python312\python.exe`）：

| 产物 | 源文件 sha256（前 12 位） | 独立重算行数 | 独立重算 COMPLETE / PARTIAL / UNKNOWN | 自述 | 对比 |
|---|---|---:|---|---|---|
| `timeline_export` | `ea5caba87879` | 89（68 Campaign + 21 RC） | 56 / 19 / 14 | 89（56/19/14） | ✅ |
| `kline_confirmation` | `b5e660040256` | 68（`by_campaign`） | 55 / 5 / 8 | 68（55/5/8） | ✅ |
| `structural_analogy_explanations` | `999787be71ca` | 623（7 候选 × explanations） | 0 / 385 / 238 | 623（0/385/238） | ✅ |
| `pattern_discovery_summary` | `14dd0617895a` | 6（`top_windows`） | 0 / 6 / 0 | 6（0/6/0） | ✅ |
| `early_observation` | `a27c1120b42e` | 62（`by_campaign`） | 0 / 62 / 0 | 62（0/62/0） | ✅ |
| **合计** | — | **848** | **111 / 477 / 260** | **848（111/477/260）** | ✅ |

独立判定规则按 `contracts/row_confidence_contract_v0_1.json` 的 `row_kinds` 与 `confidence_status_rules` 重写，不调用提取器：

- `timeline_export`：Campaign 中 `PROVISIONAL` 55 行无日期/lifecycle 缺口 → COMPLETE，12 行有缺口 → PARTIAL，1 行 `CONFLICT` → PARTIAL；RC 中 `PROVISIONAL` 1 行 → COMPLETE，5 行有缺口 → PARTIAL，1 行 `CONFLICT` → PARTIAL，14 行 `INSUFFICIENT` → UNKNOWN（`RESEARCH_STATUS_INSUFFICIENT`）。合计 56/19/14。
- `kline_confirmation`：payload `summary` = CONFIRMED 22 / UNCONFIRMED 4 / NOT_APPLICABLE 34 / NO_PEAK_RECORDED 5 / NO_DATA 3。NOT_APPLICABLE 中 29 行 COMPLETE、5 行因 `with_data < securities` → PARTIAL；CONFIRMED+UNCONFIRMED 26 行 COMPLETE；NO_PEAK_RECORDED 5 + NO_DATA 3 → UNKNOWN。合计 55/5/8。
- `structural_analogy_explanations`：payload `coverage.by_status` = 238 INSUFFICIENT_EVIDENCE / 385 其余；623 行 payload **均无 `verification` 字段**（键集合逐行一致，均 15 个键），按契约 `verification=UNKNOWN` 不能为 COMPLETE；238 行 INSUFFICIENT_EVIDENCE → UNKNOWN，其余 385 行 `comparable_n > 0` → PARTIAL。**0 COMPLETE 成立**。
- `pattern_discovery_summary`：6 行 `n_years` 均等于 `len(years)`；因 `verification=UNKNOWN` 且 `unknown_fields` 含 `exclusions/uncertainty` → 全部 PARTIAL。合计 0/6/0。
- `early_observation`：62 行检查点数均为 6，观测量全非空（`comparable_n=6`）；因 `verification=UNKNOWN` → 全部 PARTIAL。合计 0/62/0。

### 2.1 848 行全量独立复算

自写脚本对 848 行逐行比较派生行与独立重算结果（字段：`confidence_status`、`verification`、`missing_reason`、`n`、`comparable_n`、`denominator_status`、`exclusions`、`vintage_state`；pattern 另比 `uncertainty`）：

```
early_observation: mismatches=0
kline_confirmation: mismatches=0
pattern_discovery_summary: mismatches=0
structural_analogy_explanations: mismatches=0
timeline_export: mismatches=0
```

### 2.2 重点抽查（源 JSON ↔ 派生行）

| 产物 | 抽查行 | 源 payload 事实 | 派生行事实 | 一致 |
|---|---|---|---|---|
| timeline | `C-2019-AD`（campaign） | `research_status=PROVISIONAL`，start/peak/end 齐全，含 MAIN_RISE | `COMPLETE / PROVISIONAL / n=1 / comparable_n=null / NOT_APPLICABLE / gaps=[]` | ✅ |
| timeline | `RC-2024-CONS-PET-FOOD`（RC） | `research_status=INSUFFICIENT`，`end_date=null` | `UNKNOWN / INSUFFICIENT / missing=RESEARCH_STATUS_INSUFFICIENT / gaps=[research_status, end_date]` | ✅ |
| kline | `C-2017-RES-ALUMINUM` | `confirmation=NO_DATA`，`coverage={securities:null,with_data:null}`，`recorded.peak=null` | `UNKNOWN / n=null / cn=null / missing=NO_MARKET_DATA / ver=PROVISIONAL` | ✅ |
| kline | `C-2019-MIL-GROUP-RESTRUCTURE` | `confirmation=NO_PEAK_RECORDED`，`coverage={3,3}`，`recorded.peak=null` | `UNKNOWN / n=3 / cn=3 / missing=PEAK_DATE_NOT_RECORDED` | ✅ |
| kline | `C-2016-CONS-BAIJIU-UPGRADE` | `confirmation=UNCONFIRMED`，`coverage={3,3}` | `COMPLETE / n=3 / cn=3 / missing=null` | ✅ |
| SA | `CC-2026-BCI-MEDTECH / C-2016-PANEL-CYCLE` | `structural_status=INSUFFICIENT_EVIDENCE`，`unknown_dimensions=[evidence_sequence,event_structure]`，两维 `NOT_AVAILABLE` | `UNKNOWN / n=4 / cn=2 / exclusions=[两项 NOT_AVAILABLE] / missing=STRUCTURAL_STATUS_INSUFFICIENT_EVIDENCE` | ✅ |
| SA | `CC-2026-BCI-MEDTECH / C-2016-CONS-BAIJIU-UPGRADE` | `structural_status=NO_VALID_CORRESPONDENCE`，`unknown_dimensions=[]` | `PARTIAL / n=4 / cn=4 / exclusions=[] / ver=UNKNOWN` | ✅ |
| pattern | `SEAS-BK884189-M12` | `n_years=8`，`len(years)=8`，`hit_rate=0.75`，`pit_eligible_years=3`，`oos_tests=3` | `PARTIAL / n=8 / cn=8 / ver=UNKNOWN / exclusions=null / uncertainty=null`；`non_denominator_counts` 三条 | ✅ |
| early | `C-2017-COMM-5G-SPECTRUM` | `status=PARTIAL`，L2 中 `WUHANFANGU=NO_DATA`、`ZTE=OK`，L1 检查点 6 个 | `PARTIAL / n=6 / cn=6 / exclusions=[] / gaps=[security_layer.per_security[WUHANFANGU].status: NO_DATA]` | ✅ |

### 2.3 `kline_confirmation` 的 8 个 UNKNOWN

独立重算与派生 `unknown_rows` 完全一致：

- `NO_DATA`（3）：`C-2017-RES-ALUMINUM`、`C-2025-MIL-PARADE-80`、`C-2025-PHARMA-BDOUT`
- `NO_PEAK_RECORDED`（5）：`C-2019-MIL-GROUP-RESTRUCTURE`、`C-2023-MEDIA-AI`、`C-2024-FIN-BANK-DIVIDEND`、`C-2024-RES-GOLD-CB`、`C-2025-FIN-INSURANCE`

### 2.4 `structural_analogy_explanations` 的 0 COMPLETE

成立。623 行 payload 均无逐行 `verification` 字段；按契约 `COMPLETE` 要求 `verification ∉ {CONFLICT, INSUFFICIENT, UNKNOWN}`，因此全部 623 行不可能为 COMPLETE；238 行 `INSUFFICIENT_EVIDENCE` 为 UNKNOWN，其余 385 行为 PARTIAL（`verification=UNKNOWN` 已写入 `unknown_fields`，未把 `structural_status` 改写成 verification）。另核对 623 行 `unknown_dimensions` 与 `dimensions[*].status ∈ {UNKNOWN, NOT_AVAILABLE, COMPARISON_POINT_UNKNOWN}` **逐行一致**（0 行不一致）。

---

## 三、`comparableYears` 不是分母

- 契约 `denominator_semantics.comparable_years_rule`：`is_denominator=false`，并列出 4 处强制位置（契约 / pattern 行 `non_denominator_counts` / timeline 派生 `coverage.notes` / 预览页顶部提示）。
- 6 个 pattern 行：`n = comparable_n = conclusion.n_years`（8、8、12、8、8、12，均等于 `years` 列表长度）；`non_denominator_counts` 中：
  - `ThemeAnnualRow.comparableYears`：`value=null`，`role=NOT_DENOMINATOR`，note 含「不得当作分母」；
  - `pit_eligible_years`：`role=NOT_DENOMINATOR`；
  - `oos_tests`：`role=DENOMINATOR_OF_OTHER_METRIC`（oos_hit_rate 的分母）。
- 全量扫描 848 行派生数据：除 6 个 pattern 行的上述声明外，无任何行把 `comparableYears` 写入 `n` / `comparable_n` / `denominator_definition`；源 `pattern_discovery_summary_v0_1.json` payload 中不含 `comparableYears` 字段。
- 预览页嵌入数据可正常解析，汇总为 `rows_total=848 / COMPLETE=111 / PARTIAL=477 / UNKNOWN=260 / mismatches=0`，顶部提示条含「ThemeAnnualRow.comparableYears 不是分母」。`validate_row_contract()`（L1213–1219）对 pattern 行强制检查该声明。

---

## 四、payload 整行缺失声明

- **`early_observation` 缺 6 个 campaign**：独立比对 `exports/timeline_export_v1.json` 的 68 个 campaign 与 `early_observation_v0_2.json` 的 62 个 `by_campaign` key，差集恰为 6 个，且与自述完全一致：`C-2017-PHARMA-REVIEW`、`C-2017-RES-ALUMINUM`、`C-2024-HIEQ-HUMANOID-MASS`、`C-2025-MIL-PARADE-80`、`C-2025-PHARMA-BDOUT`、`C-2025-RES-COPPER`；无多余 key。
- **`pattern_discovery_summary` 只含 6/16 窗口**：payload 自身 `counts.current_windows=16`、`top_windows` 长度 6；独立读取 `research/current/pattern_discovery_v0_15.json` 确认其 `current_windows` 确有 16 条，summary 的 6 条是其中子集，另 10 条不在 summary payload 中（`rows_missing_expected` 已如实记为 `SUMMARY_PAYLOAD_ONLY_SHIPS_TOP_6_WINDOWS`，`ids=null`）。
- 跨产物覆盖：`kline_confirmation` 覆盖 68/68 campaign；`structural_analogy_explanations` 覆盖 89/89（68 Campaign + 21 RC），无缺无多。

---

## 五、G4 耗时基线与 `npm test` 失败原因

### 5.1 失败原因独立验证

- 失败测试：`src/data/__tests__/buildProvenanceConsistency.test.ts:97-107`，L99 `process.env.PYTHON ?? 'python3'` 调 `scripts/resolve_sa_artifact.py --json`。
- 本机 `Get-Command python3` 找到 `C:\Users\86115\AppData\Local\Microsoft\WindowsApps\python3.exe`，但 `python3 --version` 退出码 **9009**（WindowsApps 占位存根，不能运行 Python）。所以「Windows 无 `python3` 命令」措辞略宽，**准确表述是「`python3` 只是不可用的 WindowsApps 存根」**；失败机理成立。
- 对照验证：`C:\Python312\python.exe scripts/resolve_sa_artifact.py --json` 输出 `ok=true, imported=structural_analogy_explanations_v0_15.json`，exit 0；设置 `PYTHON=C:\Python312\python.exe` 后单跑该测试文件 **7/7 passed，exit 0**。
- 全量 `npm test` 实跑：exit 1；`Test Files 1 failed | 73 passed (74)`、`Tests 1 failed | 1577 passed (1578)`、`Errors 17 errors`（均为 `ERR_REQUIRE_ESM: @exodus/bytes/encoding-lite.js` 既有 jsdom/ESM 错误），与自述「1577 passed / 1 failed，17 个既有 jsdom/ESM unhandled errors」**完全一致**。

### 5.2 耗时基线

| 命令 | 自述 baseline | 自述 post | 本机实测（复核时） | 退出码 |
|---|---|---|---|---|
| `npx tsc -b` | 31.73s | 29.81s | 17.37s | 0 |
| `npm run build` | 37.31s | 37.59s | 22.66s | 0 |
| `npm test` | 93.53s | 89.89s | 34.83s | 1（同上既有失败） |

本机实测更快（缓存/机器差异），无法回溯复核当时记录的秒数；但 `src/`、`package.json`、`vite.config.ts` 无 diff，构建与类型检查均 exit 0，未观察到退化。**判定 PASS（历史耗时数字属自述，不可独立重建；失败原因与退出码已独立验证）。**

---

## 六、`research/derived/` 是否污染版本族统计或消费清单

| 检查 | 结果 |
|---|---|
| `research/scripts/check_family_version_count.py --check` | **PASS**：78 族 / 223 个版本文件；脚本只扫 `research/current` 与 `research/research/reports` 顶层，`research/derived/` 不在扫描范围 |
| `research/scripts/audit_consumption_refs.py --check` | **PASS**：37 产物 / 37 条 import / 21 消费文件；`contracts/consumption_manifest.json` 中无 `derived` 条目；29 条 WARN 为既有允许清单之外直连，与 Stage B 无关 |
| `research/scripts/refresh_downstream.py --check` | **PASS**：C0–C11 全 PASS（含 C11 指针与 import 一致性） |
| `research/scripts/check_vintage_bindings.py --check` | **PASS**：绑定 58 条；bound=58 / baseline_exempt=325 / embedded=3；WARN 0（`research/derived` 未触发未绑定新增） |
| `research/scripts/build_vintage_mapping_v0_1.py --check` | **PASS**：37 行一致 |
| `research/scripts/build_vintage_sidecar_v0_1.py --check` | **PASS** |
| `research/scripts/build_shadow_ledger_v0_1.py --check` | **PASS**：386 条（Stage A 基线 383 + 3 个 `new_theme_radar_v0_12*`）；`research/shadow_ledger/ledger_seed_v0_1.json` 中无 `research/derived` 条目 |
| `contracts/artifact_family_baseline.json` diff | 仅新增 `new_theme_radar_v0_12.json`（原因写明「Stage A 收尾第 1 条」），无 derived 条目 |
| `contracts/artifact_vintage_baseline.json` | 无 `derived` 条目 |

`research/derived/` 当前为未跟踪目录（`?? research/derived/`），不在任何旧登记表 / 账本 / 消费清单内；派生文件与对账文件全部 UTF-8 无 BOM、LF、结尾单换行；`current.json` 的 `generated_by.sha256` 与实际提取器 sha 一致，`contract.sha256` 与实际契约一致。**未发现污染。**

---

## 七、产出与确定性复核

- `C:\Python312\python.exe research/scripts/extract_row_confidence_v0_1.py --check`：**exit 0**，`PASS: 行级可信度派生一致（12 文件 · rows=848 · COMPLETE=111 PARTIAL=477 UNKNOWN=260 · 对账 PASS · 不一致 0）`。
- `C:\Python312\python.exe research/scripts/test_row_confidence_v0_1.py`：**11 tests OK**（含确定性、契约字段/枚举、无产物级 n 顶替、comparableYears、kline 语义、SA 238、early 62 等）。
- 产出文件：契约 1、提取器 1、5 份派生 JSON + 5 份对账 JSON、`research/derived/current.json`、`research/derived/confidence_preview.html`；另有 `research/derived/stage_b_verification_v0_1.json`（自述验证文件，**不在** `expected_files()` 的 12 个受 `--check` 保护文件内）。
- `--check` 的 12 文件清单来自 `expected_files()`（L1743–1750）：5 派生 + 5 对账 + `current.json` + 预览页；脚本写入范围仅 `research/derived/`（`cmd_write` L1753–1773）。
- 已发布产物：`git diff HEAD -- src exports research/research/reports research/current` 为空；`git status --porcelain -- src exports research/research/reports` 为空；`research/current/` 仅 3 个未跟踪 `new_theme_radar_v0_12*` 文件（Stage A 收尾，非 Stage B 声明产出）。5 个源产物 sha256 与 `artifact_vintage_mapping_v0_1.json`、`artifact_vintage_baseline.json` 一致。
- 预览页静态校验：嵌入 JSON 可解析，summary 与 `current.json` 一致；提示条含 comparableYears 声明；`current_market` 仅出现在 notes 文本中，未进入行级数据（未复跑浏览器交互；自述的 `browser_check: PASS` 未独立复现）。

---

## 八、非阻断观察与建议

1. **对账强度**：虽非「派生文件自比」，但含 187 条同对象投影断言与若干字面量断言（见 1.3）。建议后续把 `timeline` 的 `main_themes / lifecycle_stages` 改为按原始 `themes / lifecycle` 独立重算后再比对；`sa_explanation` 的 `n` 改为 `len(payload dimensions)`。
2. **`stage_b_verification_v0_1.json` 不在 `--check` 清单**：其中的 `browser_check`、`timings_g4` 为手写/一次性记录，`--check` 不校验它。建议要么由脚本生成并纳入 `expected_files()`，要么在文档中明确它是人工自述文件。
3. **契约小缺口**：`contracts/row_confidence_contract_v0_1.json` 的 `display_mapping.vintage_state` 未包含 `FROZEN_VINTAGE_LOST_EVIDENCED`（而 `reproducibility_from_vintage_state` 包含）；本 Stage B 的 5 个产物实际只命中 `NO_MARKET_DATA_DEPENDENCY / REPRODUCIBLE_MARKET_DATA_SNAPSHOT / FROZEN_VINTAGE_LOST_INDIRECT`，未触发，不影响本次结论。
4. **代码小瑕疵**：`extract_row_confidence_v0_1.py` L1379 的 `aggregate_mismatch_count` 先写成 `len(res["mismatches"]) - len(res["mismatches"])`（恒 0），随后 L1387–1390 显式重算覆盖；无功能影响，可清理。
5. **工作树归属**：`research/current/new_theme_radar_v0_12*.json`、`contracts/artifact_family_baseline.json` 的改动与 Stage B 自述无关（属 Stage A 收尾 / 其他工作），复核时已分开核对，不应混入 Stage B 交付叙述。
6. **EOL 约定**：`research/derived/` 尚未纳入 `.gitattributes` 的 LF 规则；当前提取器自身强制写 LF，若未来提交该目录，建议加 `research/derived/** text eol=lf` 以防 Windows 编辑污染。

---

## 九、验收结论

**可验收。** Stage B 自述的产出、行数与状态分布、逐字段对账、`comparableYears` 非分母声明、已发布产物未改均经独立重算 / 实跑成立；重点怀疑「对账自己跟自己比」不成立（右侧为原始 payload / 契约 / 映射，无派生文件回读）。未发现阻断性返工项；上述非阻断建议可在后续 Stage C 或小修中处理。

---

## 附：复核复现命令

```powershell
$py = "C:\Python312\python.exe"
& $py research/scripts/extract_row_confidence_v0_1.py --check
& $py research/scripts/test_row_confidence_v0_1.py

& $py research/scripts/audit_consumption_refs.py --check
& $py research/scripts/check_family_version_count.py --check
& $py research/scripts/refresh_downstream.py --check
& $py research/scripts/check_vintage_bindings.py --check
& $py research/scripts/build_vintage_mapping_v0_1.py --check
& $py research/scripts/build_vintage_sidecar_v0_1.py --check
& $py research/scripts/build_shadow_ledger_v0_1.py --check

# 已发布产物范围
git diff HEAD --stat -- src exports research/research/reports research/current
git status --porcelain -- src exports research/research/reports

# npm test 失败原因对照
python3 --version                    # WindowsApps 存根 → 9009
$env:PYTHON = "C:\Python312\python.exe"
npx vitest run src/data/__tests__/buildProvenanceConsistency.test.ts   # 7/7 pass
Remove-Item Env:PYTHON
npm test                             # 1 failed (buildProvenanceConsistency) / 1577 passed / 17 errors
```
