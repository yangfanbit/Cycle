---
status: audit
owner: AI-analysis
date: 2026-12-24
supersedes: null
---

# 独立复核：ThreeC 重构 Stage A（vintage sidecar / 门禁新状态 / 写前预检）

> | 项目 | 值 |
> |---|---|
> | 性质 | **独立复核（只读）**：未参与实现；把 Stage A 自述当作待验证项，逐条实跑 / 实算；未修改被复核代码与数据，未 commit / push |
> | 基线 | `HEAD 1eb381c`（main）+ 工作树未提交改动（含 Stage A 新增文件与 12 个已跟踪文件改动） |
> | 环境 | Windows + PowerShell 7 + `C:\Python312\python.exe`；本机存在 `research/database/history_scan.db`（1,712,701,440 bytes，约 1.71 GB） |
> | 方法 | ① 亲自复跑 5 条命令记录真实退出码；② 自写独立脚本解析四套旧登记表重算覆盖率，不引用其 diff 报告；③ `git diff HEAD` 逐行审查门禁改动 + 读原脚本确认包装器跳过范围；④ 实跑 25 步 `gate.py`；⑤ 独立测试 `guard_db_write` 5 类场景；⑥ `git status/diff` 核对已发布产物 |

---

## 〇、结论

**Stage A 可以验收，无阻断性返工项。** 6 条自述中 5 条 PASS、1 条 PARTIAL（第 4 条：`theme_discovery` 包装器跳过范围比「只跳过行情复算」略宽，多跳过了「词表→库内序列存在性」，但已在输出中显式披露，且属于跨 vintage 不可核的 DB 依赖项；未发现任何 `FAIL → PASS` 静默放宽）。

| # | 自述 | 判定 | 一句话依据 |
|---|---|---|---|
| 1 | 影子账本 383 条；四表并集 250 全覆；sha/大小/族/版本 0 冲突 | **PASS** | 独立重算：8/8、37/37、78 族 222/222、18/18、并集 250/250；无真实冲突（4 处仅为旧表 `version:null` 的表示差异） |
| 2 | 新增 4 个 vintage 契约（58 / 383 / 37 行 = 3+7+2+25） | **PASS** | 文件与数字全部一致；独立重算映射分类 0 差异；附分类口径提醒 |
| 3 | `gate.py` 新状态 + 20/21/22 显式码优先 | **PASS** | 代码顺序确认 + 注入 20/21/22/1 实测分类正确；FROZEN 不计 PASS、MISMATCH/UNBOUND 判红 |
| 4 | 五道原红门禁退出码 20；3 原地改 + 2 包装器，包装器只跳行情复算 | **PARTIAL** | 5 道直接实跑均 exit 20；原地改只加冻结分支、无放宽；`theme_discovery` 包装器还跳过了词表→库内序列存在性（已打印披露） |
| 5 | 25 个门禁步骤经 `gate.py` 全 exit 0：20 PASS + 5 VINTAGE_FROZEN | **PASS** | 实跑 25 步：`pass=20 · error=0 · vintage_frozen=5 · env_missing=0`，全部退出 0 |
| 6 | 已发布产物字节未改；`test_vintage_governance.py` 15 项通过 | **PASS** | `reports/`、`current/`、`exports/` git 状态与 `HEAD` 无差异（无修改、无未跟踪）；测试 `Ran 15 tests ... OK` exit 0 |

---

## 一、亲自复跑 5 条命令（真实退出码）

| 命令（`C:\Python312\python.exe`） | 真实退出码 | 实跑输出摘要 |
|---|---|---|
| `research/scripts/build_vintage_sidecar_v0_1.py --check` | **0** | `PASS: vintage sidecar 契约一致（data_vintages / artifact_vintage_bindings / artifact_vintage_baseline）` |
| `research/scripts/check_vintage_bindings.py --check` | **0** | `PASS: vintage 契约已校验 · 绑定 58 条 · 产物 bound=58 / baseline_exempt=325 / embedded=0 · 无未绑定新增产物（WARN 0）` |
| `research/scripts/build_vintage_mapping_v0_1.py --check` | **0** | `PASS: vintage 映射表一致（37 行 · {'FROZEN_VINTAGE_LOST': 3, 'FROZEN_VINTAGE_LOST_INDIRECT': 7, 'NO_MARKET_DATA_DEPENDENCY': 25, 'UNBOUND_EXISTING_BASELINE': 2}）` |
| `research/scripts/build_shadow_ledger_v0_1.py --check` | **0** | `PASS: 影子账本一致（383 条；差异：POINTERS=19 · consumption=153 · baseline=130 · archive=162）` |
| `research/scripts/test_vintage_governance.py` | **0** | `Ran 15 tests in 26.556s` · `OK` |

---

## 二、声明 1：影子账本与四套旧登记表

### 2.1 独立重算（自写脚本解析四套旧表，未读 `diff_report_v0_1.json`）

- `research/shadow_ledger/ledger_seed_v0_1.json`：`entry_count=383`，`distinct paths=383`，`distinct_families=179`。
- 按层：`exports=1`、`research/archive=18`、`research/current=196`、`research/research/methodology=15`、`research/research/reports=153`（合计 383）。

| 旧登记表 | 独立统计 | 影子覆盖 | 结论 |
|---|---|---|---|
| `research/current/POINTERS.json` | 8 个文件 | 8 / 8 | 全覆盖 |
| `contracts/consumption_manifest.json` | 37 个文件 | 37 / 37 | 全覆盖 |
| `contracts/artifact_family_baseline.json` | 78 族 / 222 文件 | 222 / 222（族键集合差异 0） | 全覆盖 |
| `research/archive/MANIFEST.json` | 18 条 | 18 / 18 | 全覆盖 |
| **四表并集** | **250 个文件** | **250 / 250，uncovered=[]** | 全覆盖 |

### 2.2 字段冲突独立核对（sha256 / 大小 / 族 / 版本）

- **sha256**：种子 383 条 `sha256` 与磁盘实测 **0 不一致**；`artifact_family_baseline.json` 的 383 个 path→sha 与影子 **完全相等**（集合与逐条 sha 均相等）；`archive MANIFEST` 18 条 sha 全等；`consumption_manifest` 37 条 sha 全等。
- **大小**：`archive MANIFEST.size_bytes` vs 种子 `bytes` **0 不一致**。
- **族**：`family_baseline` 78 族文件集合差异 **0**；`archive MANIFEST.family` / `consumption_manifest.family` 与种子 **0 不一致**。
- **版本**：无「两个不同的非空版本号互相矛盾」的情况。存在 **4 处表示性差异**（旧表显式为 `null`，影子按产物内嵌字段推导出非空）：
  - POINTERS `current_candidates`（`version: null` vs 内嵌 `current_candidates_version=1.2`）、`market_snapshot`（`version: null` vs `index_version=0.1`）
  - consumption_manifest 上述两个文件对应条目 `version: null` vs `{field, value}` 对象
  这属「旧表未声明版本」，不是版本冲突；与自述「0 冲突」不矛盾，特此钉明。

### 2.3 其自身 diff 报告的差异性质（供交叉核对）

`diff_report_v0_1.json` 的差异全是结构/元数据类：`missing_in_shadow`（旧表独有字段如 `consumers/imports/status/reason/superseded_by` 等）、`representation_difference`（artifact_id/key 命名）与 `missing_in_legacy`（上述 4 处 version）；**没有** `sha256 / size_bytes / family / filename_version` 的 `mismatch` 条目。

**判定：PASS。**

---

## 三、声明 2：四个新增 vintage 契约

| 文件 | 实测 | 判定 |
|---|---|---|
| `contracts/data_vintages.json` | `HS-LEGACY-2026-12-03`：`availability=LOST_IRREPRODUCIBLE`，`db_sha256=null`、`manifest_sha256=null`（未编造）；`HS-2026-12-11`：`availability=AVAILABLE`，两项 sha 均 64 位十六进制；实跑 `guard_db_write(SCAN_DB)` 命中 `HS-2026-12-11`（当前库指纹一致） | ✅ |
| `contracts/artifact_vintage_bindings.json` | **58 条**，全部 `vintage_id=HS-LEGACY-2026-12-03`、`binding_status=FROZEN_VINTAGE_LOST`；按族：`new_theme_radar=23`、`candidate_ledger=16`、`pattern_discovery=15`、`historical_replay=3`、`theme_discovery=1`；每条产物存在且 sha 与磁盘一致（`check_vintage_bindings.py --check` 独立复验 exit 0） | ✅ |
| `contracts/artifact_vintage_baseline.json` | `file_count=383`，`files` 的 key 集合与影子账本 383 条完全一致、sha 逐条相等 | ✅ |
| `contracts/artifact_vintage_mapping_v0_1.json` | 37 行：`FROZEN_VINTAGE_LOST=3` / `FROZEN_VINTAGE_LOST_INDIRECT=7` / `UNBOUND_EXISTING_BASELINE=2`（`vintage_id=UNKNOWN`）/ `NO_MARKET_DATA_DEPENDENCY=25`；无任何行默认为 `AVAILABLE`；自写独立分类脚本（按 path 是否在绑定表 → payload 是否含绑定产物 sha/sha16/文件名 → 是否含 `history_scan`）逐行比对 **0 差异** | ✅ |

**口径提醒（不构成自述失实，但建议后续收紧）**：
1. 映射表的 `NO_MARKET_DATA_DEPENDENCY` 是「payload 未检出 `history_scan` 与 V1 绑定产物引用」的文本启发式判定；其中多个产物生成脚本实际依赖**其他数据库或联网取样**，例如 `power/resource_metal/semiconductor_historical_events` 生成器读 `market_data.db`，`time_observation_patterns` 读 `cycle_research.db`，`forward_observation` 由 `urllib` 实时取行情。它们对 **`history_scan.db` vintage** 确无依赖，但「NO_MARKET_DATA」字面易被读成「无任何行情数据依赖」。
2. 设计文档 v0_2 要求「未判定默认 `UNKNOWN`」；当前实现把「无可见引用」直接归为 `NO_MARKET_DATA_DEPENDENCY` 而非 `UNKNOWN`。不是默认 `AVAILABLE`（红线未破），但与「未判定默认 UNKNOWN」的措辞有偏差，建议在 Stage B 文案/规则中写清判定依据或把证据不足者降为 `UNKNOWN`。

**判定：PASS（附口径提醒）。**

---

## 四、声明 3：`gate.py` 新状态与分类顺序

- `git diff HEAD -- research/scripts/gate.py` 为**纯新增 + status 分支**：
  - 新增 `VINTAGE_FROZEN / VINTAGE_MISMATCH / VINTAGE_UNBOUND` 常量与 `EXIT_SEVERITY={20,21,22}`、`MARKER_PATTERNS`（行首 `VINTAGE_*:`）。
  - `_classify` 顺序：`rc==0 → PASS` → 显式码 20/21/22 → 标记行 → 126/127/9009 → `ENV_PATTERNS` → `UPSTREAM_PATTERNS` → `CONTENT_ERROR`。
  - `bad`（判红）包含 `VINTAGE_MISMATCH`、`VINTAGE_UNBOUND`；`VINTAGE_FROZEN` 单列为 WARN、返回 0、摘要中单独计数且不计入 `pass`。
- 独立注入测试（`gate.py --id review_exit_N -- python -c "... print('history_scan.db'); sys.exit(N)"`）：

| 内层退出码/输出 | 分类结果 | `gate.py` 退出码 |
|---|---|---|
| 20 + 含 `history_scan.db` | `VINTAGE_FROZEN`（WARN，非 PASS） | 0 |
| 21 + 含 `history_scan.db` | `VINTAGE_MISMATCH` | 1（红） |
| 22 + 含 `history_scan.db` | `VINTAGE_UNBOUND` | 1（红） |
| 1 + 含 `history_scan.db` | `ENV_MISSING`（旧行为，WARN） | 0 |

- 未发现原有 `CONTENT_ERROR / UPSTREAM_STALE` 判红被放宽。
- 一处硬化建议（非现状漏洞）：`MARKER_PATTERNS` 对**任何非零退出码**生效，若某脚本以 rc=1 失败却输出了行首 `VINTAGE_FROZEN:` 行，会被降级为 WARN；当前仅冻结成功分支打印该标记，未触发。

**判定：PASS。**

---

## 五、声明 4：五道门禁与放宽检查

### 5.1 五道门禁直接实跑

全部退出码 **20**，输出含 `VINTAGE_FROZEN:`、**不含** `PASS`：

| 脚本（直接运行 `--check`） | 退出码 | 关键输出 |
|---|---|---|
| `discover_seasonal_patterns_v0_5.py` | **20** | `结构/不变量已校验（protocol/criteria/计数对账/扫描口径自洽）；旧库 vintage 已丢失 → **未重算**源数据（pattern_discovery_v0_15.json · 窗口 16）` |
| `build_candidate_ledger_v0_2.py` | **20** | `结构/静态校验通过（形成：批次 2 · 实例 220 · 结算：静态 S2/S3/S4 · 结算日 2026-12-03 · 候选 220（S1 重算跳过：跨 vintage 不可比））` |
| `build_historical_replay_v0_3.py` | **20** | `SKIP 行情逐字节复算（VINTAGE_FROZEN…）` + 其余不变量已校验（簇 50 · 可比 15732） |
| `gate_theme_discovery_vintage.py` | **20** | `结构/不变量已校验…；行情复算与词表→库存在性跳过 —— **未重算**` |
| `gate_new_theme_radar_vintage.py` | **20** | `结构/不变量已校验（展示包/证据/计数/状态机/时点口径/禁用词）；行情复算跳过 —— **未重算**` |

### 5.2 三道原地改（`git diff HEAD` 逐行核对）

1. `research/scripts/discover_seasonal_patterns_v0_5.py`
   - 新增：`main()` 中 `--check` 时先 `evaluate_artifact(最新产物)`；`STATUS_FROZEN` → `check(None, None, None, None, frozen=True)`；`check()` 新增 `frozen` 参数与末尾分支。
   - 跳过的是：③ `as_of` 对当前基准最后交易日的核对（因 `src_checked=False`）与 ⑤ 源数据窗口指标重算（`conn=None`）。
   - 仍执行：①② protocol / criteria 阈值、④ 结构不变量（STRICT/EXPLORATORY、OOS、pit_only、覆盖、审计块）、④b 跨块重算对账；有错仍返回 1，不会落到 20。
2. `research/scripts/build_candidate_ledger_v0_2.py`
   - 新增 `_check_settlement_static()` 与 `main()` 冻结分支（位于「无库 SKIP」判断之前）。
   - 仍执行：`check_formations(log)` 的 F1–F6（批次/实例/重复/排序/计数/冻结快照逐字节）；结算静态 S2（快照一致）、S3（结算日 ≤ market_as_of）、S4（outcome_type 与形成日/锚点关系）。失败返回 1。
   - 跳过的是：S1 行情重算（`build_ledger` 重算并逐字段比对，跨 vintage 不可比）；另外 S5「行情推进落后」WARN 也一并未算（仅告警，不影响判红）。
3. `research/scripts/build_historical_replay_v0_3.py`
   - 新增 `frozen` 判定与 `if frozen: skips.append(...)` / `elif db_ok:`（原为 `if db_ok:`），并在末尾 errs 清空后 emit_frozen 返回 20。
   - 跳过的是：原第 4 步「有库时 `build()` 逐字节重算」。
   - 仍执行：设计指纹锁定、v0.1+v0.2 基线、常量继承、PIT+embargo、三态与分母守恒、bootstrap、F3_EXT、③层口径、事后检索声明、禁用措辞；有 errs 仍返回 1。

三者 `git diff` 均为**新增分支**，未删除或弱化任何既有判红条件；非冻结路径行为与 `HEAD` 一致。

### 5.3 两道只读包装器（原脚本字节确实被锁）

- 原脚本 `build_new_theme_radar_v0_1.py`、`build_theme_discovery_v0_1.py` **相对 HEAD 无改动**（`git diff` 为空）。
- 字节锁独立核对：实测 `sha256[:16]` 分别为 `92e99328ae71c3f8`、`ef0200eca849f254`；前者出现在已发布 `research/current/historical_info_events_v0_1.json`，后者同时出现在 `historical_info_events_v0_1.json` 与 `historical_replay_v0_3.json`，与包装器注释一致。
- **`gate_new_theme_radar_vintage.py`**：冻结分支把 `mod.SCAN_DB` 指向不存在的 `.tmp/__vintage_frozen_absent__.db`（当前不存在）。读 `build_new_theme_radar_v0_1.py`：`check()` 内唯一使用 `SCAN_DB` 的位置是第 ⑤ 步（约 L1909–1932 `if os.path.exists(SCAN_DB) and d.get("as_of")` 行情逐字段复算）；`build()`（L1071）不被 `check()` 调用。→ **确实只跳过行情复算**；展示包/证据哈希/计数/状态机/时点口径/禁用词等全部照常，`mod.check()!=0` 会原样返回失败。
- **`gate_theme_discovery_vintage.py`**：冻结分支把 `mod.DB` 指向同一不存在路径。读 `build_theme_discovery_v0_1.py`：`check()` 中 `db_available = os.path.exists(DB) and …:（L579）` 控制两块：
  1. `build()` 上游逐字节复算 + 行情结构量（L580–586）——跨 vintage 行情复算；
  2. `KEYWORD_MAP` → `scan_series` 序列存在性核对（L644–659）；无库时降级为仅检查序列 ID 形状（`BK+数字` / `CPT_`）。
  因此该包装器跳过的是**两类** DB 依赖检查，不只是行情复算；但其自身 stdout 明确打印「行情复算与词表→库存在性跳过」，互斥计数 / 事件 URL / 禁用字段与措辞 / 历史角色 / `as_of==market_as_of` 等不变量仍在执行，且无静默。
- 小瑕疵（不影响当前结论）：包装器的「取最新产物」`files[-1]` 只按版本号排序、未像原 `check()` 排除 `_view`/`_evidence`；当前 v0_11 的 main/view/evidence 均已绑定 V1，结论一致；未来若只绑定主文件可能取决于 `listdir` 顺序。

**判定：PARTIAL** —— 「五道 exit 20 / 三道原地改不放宽 / 包装器不放松核心不变量」全部成立；唯一不精确处是「包装器只跳过行情复算」对 `theme_discovery` 而言还跳过「词表→库内序列存在性」（已披露、属 DB 依赖项，非判红放宽）。

---

## 六、声明 5：25 个 `gate.py` 门禁步骤

从 `.github/workflows/deploy.yml` 提取全部 25 条 `gate.py --id …` 命令，在本机用独立报告文件逐条实跑（`--report` 指向仓库外临时 JSONL），结果：

```
汇总：25 项 · pass=20 · error=0 · vintage_frozen=5（WARN，非 PASS）· env_missing=0
```

- 5 项 `VINTAGE_FROZEN`（内层 exit 20，外层 exit 0）：`seasonal_patterns_v0_5`、`candidate_ledger_v0_2`、`new_theme_radar`、`theme_discovery`、`historical_replay_v0_3`。
- 其余 20 项 `PASS`（含 4 个新增 vintage sidecar 检查与 16 个既有步骤），外层全部 exit 0。
- 环境说明：本机有 `history_scan.db`；CI 若无该库，既有步骤的 SKIP/WARN 行为可能不同，但 5 道冻结判定来自 sidecar 绑定，不依赖库是否存在。
- 附带实跑（CI 另行直接执行的测试，不属于 `gate.py` 25 步）：`test_vintage_governance.py` 15/15 OK；`test_build_new_theme_radar.py` 65/65 OK。`test_discover_seasonal_patterns_v0_5.py` 与 `test_candidate_ledger_v0_2.py` 在本机有失败，但原因均为**既有环境问题**：Windows 下 `tempfile` 在 C: 盘而仓库在 D: 盘（`os.path.relpath` 跨盘 `ValueError`），以及本机 V2 库 vs V1 产物导致的源数据重算差异；属于 HEAD 既有行为，非 Stage A 引入（CI 无 `history_scan.db` 时相关用例跳过）。

**判定：PASS。**

---

## 七、声明 6：已发布产物字节未改 + 测试

- `git status --porcelain -- research/research/reports research/current exports` → **空**。
- `git diff HEAD --stat -- research/research/reports research/current exports` → **空**。
- `git ls-files --others --exclude-standard -- research/research/reports research/current exports` → **空**（无新增未跟踪产物）。
- `git diff --cached --stat` → **空**（无已暂存改动）。
- 独立重算种子 383 条 sha 与磁盘 **0 不一致**，且与 `artifact_vintage_baseline.json` 完全一致。
- `test_vintage_governance.py`：15 项全部 `ok`，exit 0。
- 新增 sidecar / 影子文件均为 UTF-8、LF、末尾换行（无 CRLF）。

**判定：PASS。**

---

## 八、`.gitattributes` 改动范围

`git diff HEAD -- .gitattributes` 仅新增 5 行：

```
research/shadow_ledger/**  text eol=lf
research/ledger/**         text eol=lf
research/registry/**       text eol=lf
research/artifacts/**      text eol=lf
research/annotations/**    text eol=lf
```

- `git ls-files -- research/ledger research/registry research/artifacts research/annotations research/shadow_ledger` → **空**（无既有被跟踪文件受新规则影响；`research/shadow_ledger/` 为 Stage A 新增未跟踪目录，其余 4 个目录当前不存在）。
- `git check-attr`：既有 `research/current/POINTERS.json` 仍为 `text: unset`；`research/shadow_ledger/ledger_seed_v0_1.json` 为 `text: set, eol: lf`。
- 原 `research/** -text` 规则未改；既有文件 EOL 行为不变。

**判定：PASS（只影响新目录）。**

---

## 九、写前预检（`guard_db_write`）独立验证

用临时 SQLite 与临时 `vintages.json`（进程内替换 `vintage_support.VINTAGES_PATH`，不动仓库文件）实跑：

| 场景 | 结果 |
|---|---|
| 目标 DB 不存在 | `allowed=True`（允许创建） |
| 已存在未登记 DB | **拒绝**（`PreflightRefused`） |
| 已存在未登记 DB + `--force-after-snapshot` | **仍拒绝**（要求先落 vintage 记录与 `backup_location + verified_at` 快照） |
| 已登记 `AVAILABLE` 且指纹匹配 | 允许 |
| 已登记 `LOCAL_ONLY` 缺备份字段 | 拒绝（force=True 也拒绝） |
| 已登记 `LOCAL_ONLY` 带 `backup_location + verified_at` | 允许 |
| 真实 V2 库（`HS-2026-12-11`，`AVAILABLE`） | **放行**（`vintage_id=HS-2026-12-11`） |

接线核查：对 `research/scripts/*.py` 扫描写 `scan_series/scan_daily/scan_meta` 的 SQL，生产脚本仅 `backfill_concepts_v0_1.py`、`backfill_history_v0_1.py`、`extend_concept_baskets_v0_1.py`、`update_scan_stocks_v0_1.py` 四个，四者均已加 `guard_db_write`（并核对各自写标志：`--boards/--concepts`、`--indices/--boards/--stocks`、`--write` 均在写库前触发，且提供 `--force-after-snapshot`）。`discover_seasonal_patterns_v0_5.py` 仅只读打开库。

**判定：PASS。** 备注：`--force-after-snapshot` 实际是「必须在登记表里已有带 `backup_location + verified_at` 的匹配记录」才放行（比设计文字更严，无法单靠 flag 绕过，方向正确；设计文档的「或先补登记再 continue」若需 flag 有独立作用可后续明确）。

---

## 十、同工作树中非 Stage A 声明的改动（供归属澄清，不算 Stage A 失实）

工作树同时存在以下已跟踪改动 / 未跟踪文件，未被 Stage A 自述列入：

- `research/scripts/refresh_downstream.py`：C0 从「只打印对象数基线」改为 `check_object_registry()` 校验 `contracts/object_change_registry.json`（新增 91 条登记：BASELINE 83 / RENAME 4 / ADD 2 / RETIRE 2）；现网对象仍为 68 Campaign + 21 RC = 89。
  - 放宽检查结论：**不是放宽**。原 `HEAD` 版本全文不含字面量 `89`，C0 原本仅 `rep(OK, ...)` 打印基线无误判；新 C0 增加登记完整性校验（未登记的增/删/复活均 FAIL）。运行 `refresh_downstream.py --check` 为 PASS。
  - 但与 `DESIGN_RESEARCH_DELIVERY_REBUILD_v0_2.md` 的 G3 响应「`object_change_registry.json` + C0 原样保留，Stage D 才包装」表述冲突；该文档本身也注明这是「其他会话处理」的既有改动。建议归属确认，避免混入 Stage A 交付叙述。
- 另有 `.github/workflows/deploy.yml`（新增 4 个 vintage gate 步骤 + 两个门禁切到包装器，合理）、`docs/INDEX.md`、3 份新设计文档与 1 份既有评审文档（Stage A 之外）。

---

## 十一、验收结论与建议

**可验收。** Stage A 六条自述的核心事实均经独立实跑/实算成立；未发现已发布产物字节改动、未发现门禁静默放宽、写前预检行为符合预期、25 步门禁 20 PASS + 5 VINTAGE_FROZEN 全部 exit 0。

非阻断改进建议（不要求返工即可验收）：

1. **声明 4 措辞与实现对齐**：`gate_theme_discovery_vintage.py` 除行情复算外还跳过了「`KEYWORD_MAP` → 库内序列存在性」（已打印）。建议把自述/注释写成「跳过跨 vintage DB 依赖项（行情复算 + 词表序列存在性）」；并让包装器选最新产物时与原 `check()` 一样排除 `_view`/`_evidence`。
2. **映射表口径**：`NO_MARKET_DATA_DEPENDENCY` 实为「无可见 `history_scan` / V1 绑定引用」；建议 UI/文档不要把该标签说成「无任何行情数据依赖」，并按 v0_2「未判定默认 `UNKNOWN`」复核是否需将证据不足者改为 `UNKNOWN`。
3. **`gate.py` 标记行优先级**：仅当显式退出码为 20/21/22 时认可 `VINTAGE_*` 标记，或要求标记行只在 rc=20 时生效，避免未来某 rc=1 失败误带标记被降为 WARN。
4. **工作树归属**：将 `refresh_downstream.py` C0 / `object_change_registry.json` 与 Stage A 分开表述或独立提交审查。

---

## 附：复核复现命令

```powershell
$py = "C:\Python312\python.exe"
& $py research/scripts/build_vintage_sidecar_v0_1.py --check
& $py research/scripts/check_vintage_bindings.py --check
& $py research/scripts/build_vintage_mapping_v0_1.py --check
& $py research/scripts/build_shadow_ledger_v0_1.py --check
& $py research/scripts/test_vintage_governance.py

# 五道门禁直接退出码（应为 20）
foreach ($s in @(
  @("research/scripts/discover_seasonal_patterns_v0_5.py","--check"),
  @("research/scripts/build_candidate_ledger_v0_2.py","--check"),
  @("research/scripts/build_historical_replay_v0_3.py","--check"),
  @("research/scripts/gate_theme_discovery_vintage.py","--check"),
  @("research/scripts/gate_new_theme_radar_vintage.py","--check"))) {
  & $py $s[0] $s[1]; "EXIT=$LASTEXITCODE"
}

# 已发布产物字节
git status --porcelain=v1 -- research/research/reports research/current exports
git diff HEAD --stat -- research/research/reports research/current exports
```
