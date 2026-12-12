---
status: audit
owner: AI-analysis
date: 2026-12-10
supersedes: null
---

# 工作区未提交改动 · 整体 Review（2026-12-10）

> 审查对象：`main` @ `d91e035`（2026-12-06）之上的**工作区未提交改动**，不含 HEAD 历史。
> 审查方式：只读。除本文件外未修改任何代码、数据、产物；未 `git add` / `commit` / `push`。
> 说明：本次 review 的所有数字均来自实际命令输出与真实浏览器渲染，不是复述任务说明。

---

## 0 · 结论摘要

| 维度 | 结论 |
|---|---|
| 验收 8 项 | **5 项 PASS**，**3 项部分达成**（③⑦ 只差证据；⑧ 数据自洽但文档缺位），**0 项 FAIL** |
| 构建 | `npm run build` = **PASS**（`tsc -b` + `vite build`，6.12 s，主包 5,025.74 kB） |
| 测试 | 72 个文件 / 1558 条：**1557 pass · 1 fail**。唯一失败为 `python3` 存根导致，非代码缺陷 |
| Research `--check` | 7 个脚本：**6 PASS · 2 FAIL**（`build_frontier_board_v0_1.py`、`build_theme_market_v0_1.py`）；**1 个文档声明的脚本不存在** |
| 浏览器核验 | 127.0.0.1:4173 实开：四视角常驻、分桶 4/2/1、三日期、证据 7 链 + 4 仅标题、快照「未解析」；**0 console error** |
| 禁止区域 | `research/schema/schema.sql`、`exports/`、`contracts/`、已冻结文档：**均未改动** |
| Git 危险操作痕迹 | **无**。`git diff --cached` 为空；reflog 仅 `pull --ff-only` + 初始 clone |
| 是否可整体一次提交 | **不建议**。有 2 项 P0 级别的事实/口径问题需先处理（见 §5） |

**一句话**：产品信息架构（裁决 A）与当前候选面（v0_18 + 双档分桶）落地得比较干净，SSR 测试和浏览器都验证了；真正的问题不在 UI，而在**研究产物与消费端之间的版本/口径断层**——工作台仍在读一个已不可复现的 `frontier_board_v0_1`，状态文档声称"未改 research/"而实际改了 9 个 research 文件，以及快照区因为 SA 0.13→0.14 全部降级为"未解析"。

---

## 1 · 改动范围（实测）

### 1.1 总体

```text
git diff --shortstat  →  42 files changed, 2516 insertions(+), 1031 deletions(-)
git diff --cached     →  空（无暂存）
untracked             →  16 个文件 + .trae/ 目录
                          （其中 docs/RULE_INVENTORY_AND_REVISION_PROPOSAL_2026-12-10.md
                            于审查期间 22:19 由**另一会话**写入，不属于本次被审 diff，
                            本报告不对其内容负责）
```

### 1.2 按主题分组

| 组 | 文件 | 规模 |
|---|---|---|
| **A. 产品定义裁决 A（入口 / 信息架构）** | `src/App.tsx`（257 行变动）、`src/styles.css`（72）、`index.html`、`src/workbench/Workbench.tsx`（20）、`src/workbench/workbench.css`、`workbench.html`、`README.md`、`docs/PRODUCT_PURPOSE.md`、`docs/PROJECT_STATE.md` | 9 个已跟踪文件 |
| **B. 结构类比视角收敛** | `src/components/CurrentTimeLens/CurrentTimeLens.tsx`（−440/+135，净删 305 行）、`src/components/Candidates/CurrentCandidatesSection.tsx`（432 行变动） | 2 个组件 |
| **C. SA v0_14 接入** | `src/data/timeline/structuralAnalogy.ts`（2 行：注释 + 动态 import）、`src/data/buildProvenance.ts`（静态 import 与注释） | 2 个已跟踪文件 |
| **D. Research 产物 / 脚本** | `research/current/current_candidates.json` (+1159)、`theme_market_v0_1.json`、`research_round_2026-12-03_v0_1.json`、`candidates_archive/archive_index.json`；`research/scripts/{admit_new_themes_v0_1,archive_current_round,build_candidate_digest_v0_1,build_theme_market_v0_1,check_research_round_v0_1}.py` | 9 个已跟踪 |
| **E. 测试** | 20 个测试文件被改；新增 `src/components/__tests__/productEntryDefinition.test.tsx` | 21 个 |
| **F. 新增未跟踪产物** | `candidate_digest_v0_18.json`、`frontier_board_v0_2.json`、`mechanism_board_link_v0_1.json`、`candidates_archive/current_candidates_2026-12-03.json`、SA `…_v0_14.json` ×3 + `…_v0_14.csv`、`structural_analogy_candidate_events_v0_4.json` | 9 个 |
| **G. 新增未跟踪脚本** | `build_frontier_board_v0_2.py`、`build_mechanism_board_link_v0_1.py`、`build_structural_analogy_v0_14.py`、`refresh_theme_pool_v0_3.py` | 4 个 |
| **H. 文档新增** | `docs/THEME_POOL_LIFECYCLE_v0_3.md`（230 行）；另有审查期间由另一会话写入的 `docs/RULE_INVENTORY_AND_REVISION_PROPOSAL_2026-12-10.md`（26 KB，不在本次被审范围） | 2 个 |
| **I. 工具目录（不应提交）** | `.trae/`（2,399,240 bytes，含 attachments / mcp-schemas） | 未忽略 |

### 1.3 禁止区域核对

| 区域 | 状态 |
|---|---|
| `research/schema/schema.sql` | 未出现在 `git status` → **未改** |
| `exports/`（canonical export） | 未出现在 `git status` → **未改** |
| `contracts/` | 未改 |
| 已冻结历史轮次产物（`research/current/candidates_archive/current_candidates_2026-{09-15,10-08,10-23}.json`、旧 SA v0_1…v0_13） | 未改；新增的是新文件 |
| `research/database/*.db` | 未改（`history_scan.db` 本身被 `.gitignore`） |

### 1.4 Git 安全 / 可复现性

- `git reflog`：只有 `pull --ff-only origin main`（2026-12-08）与初始 `clone`，**无 reset / rebase / amend 痕迹**。
- 无 `git add -A` 后果：暂存区为空。
- EOL：所有被改的 `research/**` 文件 `git ls-files --eol` = `i/lf w/lf attr/-text`；4 个新增 research JSON 实测 CRLF=0 → **符合 AGENTS §6**。
- `docs/**` 在 Windows 工作区显示 `w/crlf`，但 `i/lf` + autocrlf，提交后仍为 LF，属既有行为。

---

## 2 · 逐项验收

| # | 验收项 | 结论 | 实际证据 |
|---|---|---|---|
| ① | 时间轴第一视觉、四视角常驻 | **PASS** | [App.tsx](file:///d:/AAIWORK/Freedom/THREEC/src/App.tsx#L362-L421) 中 `view-timeline` 是 `<main>` 内第一个 section；四个 `CoreView`（`view-timeline` / `view-calendar` / `view-lifecycle` / `view-analogy`）均为普通 `<section>`，不在 `<details>` 内。新增 [productEntryDefinition.test.tsx](file:///d:/AAIWORK/Freedom/THREEC/src/components/__tests__/productEntryDefinition.test.tsx#L28-L52) 断言顺序 + `positions[3] < firstDetails` + opening tag 不含 `hidden`，实测通过。浏览器：导航顺序 ① Timeline → ② Calendar → ③ Lifecycle → ④ SA → 历史机会地图 → 辅助入口；四个 region 全部在 DOM |
| ② | 全页只有一个当前候选列表；结构类比只剩选择器 + SA | **PASS** | SSR 断言 `data-candidate-buckets="1"` 出现 **1** 次、`data-object-dates="1"` **7** 次；SA 视角片段内 `id="ctl-sa-object"` **1** 次，且不含 `data-candidate=` / `日历同期视角` / `可能相关因素`。[CurrentTimeLens.tsx](file:///d:/AAIWORK/Freedom/THREEC/src/components/CurrentTimeLens/CurrentTimeLens.tsx#L43-L130) 已删除候选列表、LensV2 三层、Historical Cycle Map、日历同期四块。注：`本期研究快照` 仍列出 6 个**历史候选**（快照对象），语义不同，不构成第二个"当前对象清单" |
| ③ | 分桶 CORE 4 / OBSERVE 2 / ARCHIVE 1 且读 `tracking_tier` | **PASS** | [bucketOf](file:///d:/AAIWORK/Freedom/THREEC/src/components/Candidates/CurrentCandidatesSection.tsx#L275-L278) 只读 `tracking_state === 'RETIRED'`（→ARCHIVE）与 `tracking_tier === 'CORE'`（→CORE），不重新判定。数据：`current_candidates.json` 7 条 = CORE 4（BCI / COMPUTE-POWER / EMBODIED-AI / AUTO-SMARTDRIVE）· OBSERVE 2（OFFSHORE-WIND / CONSUMER-INFRA）· RETIRED 1（OPTICAL-LINK，`tracking_tier=null` + `NOT_APPLICABLE_RETIRED`）。浏览器实见 `CORE · 核心跟踪（4）`/`OBSERVE · 观察档（2）`/`ARCHIVE · 已归档（1）`，计数行"跟踪中 6 个（CORE 4 · OBSERVE 2）· 已归档 1 个（不计入跟踪）" |
| ④ | 每行三日期；无映射显示"无行情映射" | **PASS** | [CurrentObjectRow](file:///d:/AAIWORK/Freedom/THREEC/src/components/Candidates/CurrentCandidatesSection.tsx#L346-L410) 渲染 `证据截至 / 阶段复审 / 行情跟踪`，`tracking_as_of` 为空时输出 `<em>无行情映射</em>`。浏览器：脑机接口行 "证据截至 2026-11-16 · 阶段复审 2026-12-03 · 行情跟踪 2026-12-03"；消费基建行 "行情跟踪 无行情映射"（数据 `tracking_as_of=null`）。7 行日期全部与 artifact 逐行一致（测试断言） |
| ⑤ | 证据链接可点、无死链 | **PASS（有限定）** | 65 条证据中 47 条有 `source_url`，全部 `^https?://`，**0 条空串 / javascript:**；18 条无 URL。UI：有 URL → `<a target="_blank" rel="noopener noreferrer">`；无 URL → 只渲染标题 + "（无公开链接）"，**不生成 `<a>`**。浏览器：脑机接口详情"证据台账（11 条 · 有链接 7 · 仅有标题 4）"，实见 7 个外链（央视网 / 中国经济网 / 证券时报 / 药监局等）。**限定**：未做在线可达性探测（HTTP 状态），"无死链"仅指不生成空/伪链接 |
| ⑥ | SA 使用 v0_14（快照 2026-12-03、7 对象、623 条） | **PASS** | `structural_analogy_research_v0_14.json`：`snapshot.current_candidates_snapshot=2026-12-03`，`candidate_profiles` **7**，`matrix` **623**。`build_structural_analogy_v0_14.py --check` PASS："candidates: 7 · historical cycles: 89 · pairs: 623"。产品侧 [structuralAnalogy.ts](file:///d:/AAIWORK/Freedom/THREEC/src/data/timeline/structuralAnalogy.ts#L519) 动态 import `…_v0_14.json`；[buildProvenance.ts](file:///d:/AAIWORK/Freedom/THREEC/src/data/buildProvenance.ts#L44) 静态 import v0_14；`resolve_sa_artifact.py --json` 返回 `ok:true, latest/imported = v0_14` |
| ⑦ | 入池 v0_3：双档 / 映射到期 / SLA / 三项硬失败校验 | **部分达成** | 生效部分：`refresh_theme_pool_v0_3.py --check` PASS（"对象 7（CORE 4 / OBSERVE 2 / 不参与分档 1）· 映射超期 0 · 阶段 SLA 超期 0"）；`theme_market` 每主题 `review_sla_days=60`、`review_overdue=false`；CONSUMER-INFRA `mapping_review_due={round_offset:2, due_date:"2026-12-17", due_round_id:null}`、`mapping_review_status=PENDING`；`check_research_round_v0_1.py --check` PASS 且已加"判据布尔强制 / 证据六字段必填 / as_of 必存"。**未达成**：v0_3 §4.4 指定的 `research/scripts/apply_tracking_reviews_v0_1.py` **不存在**（全仓仅 `apply_taxonomy_*`）；`change_log` 23 条里**没有** `SYNC_TRACKING_REVIEW` 条目；CONSUMER-INFRA 的 `tracking_review` 不在轮次 `tracking_reviews[]`（只有 6 条）里 → 其 `as_of` 缺键、C1/C2 为 `null` 的记录**逃过了** §5.1/§5.2 的硬校验 |
| ⑧ | 机制→板块 v0_1 与 frontier v0_2 的口径/计数 | **部分达成** | 数据自洽：`mechanism_board_link_v0_1.json` = events **12** / LINKED **4** / NO_LINK **8** / 板块 **4**（BK881112、BK881129、BK881180、CPT_zjqrgn）；`frontier_board_v0_2.json` = items **26**（G1 1 / G2 13 / G3 1 / G4 11）、`mechanism_link_counts` = 季节卡 **0** + 当前对象 **1** = **1**、机制事件 12、linked-to-board 4、no-match 8，与前者数字一致；两脚本 `--check` 均 PASS。**未达成**：(a) 仓库内**没有任何文档**记录这两个产物的口径与计数（全 docs 搜索 `frontier_board_v0_2` / `mechanism_board_link_v0_1` **0 命中**），"与报告一致"无报告可对；(b) 产品**不消费** v0_2，仍消费 v0_1，而 v0_1 `--check` FAIL（见 §4 P0-1） |

---

## 3 · 验证记录

### 3.1 命令结果

| 命令 | 结果 |
|---|---|
| `npm run build` | **PASS**（`✓ built in 6.12s`；`main-Cot5xIyp.js` 5,025.74 kB / gzip 716.76 kB；有 chunk >500 kB 警告，既有） |
| `npm test` | **1557 pass / 1 fail / 72 files**；另有 16 条 unhandled `ERR_REQUIRE_ESM`（`html-encoding-sniffer` ← `@exodus/bytes`），但相关用例仍 pass |
| 失败用例 | `src/data/__tests__/buildProvenanceConsistency.test.ts > 解析器实跑`：`Command failed: python3 scripts/resolve_sa_artifact.py --json` |
| 复验 | 直接跑 `python3 …` → **exit 9009**（Windows Store 存根）；换真实解释器（Python 3.12.13）→ `{"ok": true, "latest": "…v0_14.json", "artifact_count": 14}` **exit 0** → **环境问题，非代码回归** |
| `build_frontier_board_v0_1.py --check` | **FAIL**：`FAIL frontier_board 与重新派生结果不一致（逐字段）` → `--check：1 项 FAIL` |
| `build_theme_market_v0_1.py --check` | **FAIL**：`sqlite3.OperationalError: no such table: scan_daily`（`history_scan.db` 缺失/空） |
| `check_research_round_v0_1.py --check` | PASS（复查 6 主题 · 跟踪复查 6（RETIRED 1）· 入池候选 2 · 来源 13） |
| `build_candidate_digest_v0_1.py --check` | PASS（26 张 · G1 1/G2 13/G3 1/G4 11 · 当前主题 7 / 专项假设 3 / 季节预览 3） |
| `build_frontier_board_v0_2.py --check` | PASS（items=26 · 当前对象命中=1 · 机制事件=12 · 日历=15 · source=candidate_digest_v0_18.json） |
| `build_mechanism_board_link_v0_1.py --check` | PASS（events=12 · LINKED=4 · NO_LINK=8 · boards=4 · frontier_with_mechanism_link=0，含 CURRENT_OBJECT 投影=1） |
| `refresh_theme_pool_v0_3.py --check` | PASS（7 对象：CORE 4 / OBSERVE 2 / 不分档 1） |
| `build_structural_analogy_v0_14.py --check` | PASS（7 / 89 / 623；STRICT_STRUCTURAL_SUPPORTED 2） |
| 副作用检查 | 所有 `--check` 跑完后 `git status` 仍为 42 modified，无新改动 |

### 3.2 浏览器实际渲染（http://127.0.0.1:4173/，dist 已重建）

- 标题：`A股历史机会时间轴 · 历史机会地图 + 四视角`
- 导航（顺序）：`① 时间轴 Timeline` → `② 历史同期 Calendar Lens` → `③ 生命周期 Lifecycle Lens` → `④ 结构类比 Structural Analogy` → `历史机会地图` → `辅助入口：研究工作台（当前侧前瞻排程）↗`
- 四区块（同页、均展开）：`历史时间轴（Timeline）` / `历史同期（Calendar Lens）` / `生命周期（Lifecycle Lens）` / `结构类比（Structural Analogy）`
- 当前候选：`一、当前研究主题（7）`；`CORE · 核心跟踪（4）`、`OBSERVE · 观察档（2）`、`ARCHIVE · 已归档（1）`；计数行 `跟踪中 6 个（CORE 4 · OBSERVE 2）· 已归档 1 个（不计入跟踪）· 当前对象共 7 个`
- 行内三日期：`证据截至 2026-11-16 · 阶段复审 2026-12-03 · 行情跟踪 2026-12-03`
- 分桶理由：`五条升档判据：强证据 4/≥2 ✓ · 行情映射 MAPPED ✓ · SA RECORDED ✓ · 阶段复审 0 天≤60 ✓ · 核心 UNKNOWN 无 ✓（THEME_POOL_LIFECYCLE_v0_3 · 2026-12-03） → 五条全部通过 → CORE。`
- 无映射行：消费基础设施 —— `行情跟踪 无行情映射`
- 证据台账：`证据台账（11 条 · 有链接 7 · 仅有标题 4）`，7 个外链可点（如 `https://news.cctv.com/2026/09/15/ARTI5cMkNDOuqwq77p22xkHR260915.shtml`）
- 本期研究快照：`MS-2026-10-13-01`（2026-10-13，契约 0.3）→ `结构解释未解析（SA artifact 与快照的规则版本不一致，或尚未载入）—— 此处不显示可能对不上的细节。这不等于「没有对应」。`
- Console：**none**

---

## 4 · 问题清单（按严重度）

### P0-1 · 产品仍消费 `frontier_board_v0_1`，而该产物已不可复现（且 v0_2 未被接入）

- **证据**：[Workbench.tsx](file:///d:/AAIWORK/Freedom/THREEC/src/workbench/Workbench.tsx#L19) `import frontierRaw from '@current/frontier_board_v0_1.json'`；页脚仍写"`build_frontier_board_v0_1.py --check` 逐字段复算"（[Workbench.tsx](file:///d:/AAIWORK/Freedom/THREEC/src/workbench/Workbench.tsx#L387-L389)）。实跑 `build_frontier_board_v0_1.py --check` → **1 项 FAIL：逐字段不一致**。`frontier_board_v0_2.json` 的 `delta_from_v0_1` 自述"重建改用最新 candidate_digest（v0_18），修复 v0_1 --check 的输入版本漂移"，但该文件**没有任何产品引用**（全 `src/` 搜索 `frontier_board_v0_2` 0 命中）。
- **影响**：工作台"前瞻排程"展示的是按旧 digest 派生的 board；用户看到的 26 条与当前 v0_18 输入不再一致，页脚的可复算承诺已为假。交付后 CI 若跑该检查会红。
- **建议**：二选一并在本次明确——(a) 若 v0_2 是正确口径：改 Workbench import 到 v0_2 + 页脚脚本名 + 补一条断言；或 (b) 若暂不切：`build_frontier_board_v0_1.py` 固定读取 v0_18（或显式报"输入版本已漂移"而不是静默 FAIL）。**不要**两个产物都留、页面读旧的那个。

### P0-2 · `docs/PROJECT_STATE.md` 与事实矛盾：声称"未改 `research/`"，实际改了 9 个 research 文件

- **证据**：[PROJECT_STATE.md](file:///d:/AAIWORK/Freedom/THREEC/docs/PROJECT_STATE.md#L19-L20) 新增行："本次边界 ｜ 只改产品入口 / 信息架构与文档；未重跑研究、未改 `research/` / `exports/` / `schema.sql`"。而 `git diff --name-only -- research` 列出 9 个已跟踪文件，另有 12 个未跟踪 research 产物/脚本。
- **影响**：这是接班文档、AGENTS §7 指定的"当前状态唯一来源"。写错会让下一个人误判"研究产物没动"，直接违反"先核对真实状态"的流程。
- **建议**：改为"改产品信息架构 + 研究侧产物写回（digest v0_18 / theme_market / SA v0_14 / frontier v0_2 / mechanism v0_1），未改 schema / exports / 已冻结轮次"，并把本次 review 的结论链接进来。

### P1-1 · `build_theme_market_v0_1.py --check` 不可执行，theme_market 无法复算

- **证据**：`sqlite3.OperationalError: no such table: scan_daily`；脚本 `build()` 在 `_series(con, "CSI300")` 处崩溃。`history_scan.db` 被 `.gitignore`，干净环境无此库。v0_3 §5.3 声称该脚本 `--check` 会断言 `tracking` 三字段与 SLA——**该断言在本机从未真正执行过**。
- **影响**：7 个对象 / 17 只已校验标的 / `core=4`、`observe=2`、`unmapped=1` 这些数字目前只有"生成时"的可信度，没有复算证据；CI 里若跑必红。
- **建议**：要么把 `scan_daily` 依赖改为走 `market_data.db`（已入库的快照来源），要么在 `--check` 明确降级为"仅校验 JSON 内自洽 + 与 current_candidates 三字段一致"，并在文档标注"行情复算需 `history_scan.db`，本地不可用"。

### P1-2 · 唯一 CANONICAL 市场快照绑 SA 0.13，快照区 6 个对象全部"未解析"

- **证据**：`research/current/market_snapshots/snapshots/MS-2026-10-13-01.json` → `status: CANONICAL`，`candidates_source.artifact_version: "0.13"`；产品已消费 0.14 → 门禁 fail-closed，`detailsByObject` 6 条全部 `resolved=false`、`details=[]`。原先的 `534 = 6 × 89` 明细归零。测试被**改写为接受该状态**（[snapshotAdapter.test.ts](file:///d:/AAIWORK/Freedom/THREEC/src/data/marketSnapshot/__tests__/snapshotAdapter.test.ts#L69-L89)、[e2eScenarios.test.tsx](file:///d:/AAIWORK/Freedom/THREEC/src/data/marketSnapshot/__tests__/e2eScenarios.test.tsx#L42-L50)），把"特异性 / 唯一跨主题支持"等断言整段删除。
- **影响**：主产品里的"本期研究快照"从"有 534 行结构细节"退化到"全部未解析"。文案是诚实的（明确说不等于没有对应），但**功能上是静默降级**，且仓库内没有再冻结 0.14 快照的路径 → 不修就一直如此。
- **建议**：作为独立事项决策：重签 `MS-2026-xx-xx-01` 快照（Research 侧，需授权）或明确"快照层暂停使用"并在 UI/文档标注；不建议继续靠改测试来"接受"。

### P1-3 · AUTO-SMARTDRIVE 的 C3 与 `t1_new_evidence_count=0` 自相矛盾，且检查器抓不到

- **证据**：`tracking_reviews[CC-2026-AUTO-SMARTDRIVE]`：`evidence.t1_new_evidence_count = 0`，但 `criteria_result.C3_no_t1_new_evidence = false`。若"本轮无 T1 新证据"为真，C3 应为 `true`。`check_research_round` 只校验"C3 是布尔"，不校验"C3 与 t1 计数一致"。v0_3 §7 已把它标为"留痕待人工复核"。
- **影响**：C3 是退出判据之一。矛盾记录会让"未同时满足三判据"的结论建立在错误输入上；因为 C1/C2 也不满足，当前 verdict `KEEP_ACTIVE` 暂未受影响，但同类矛盾下次可能直接改变退出结果。
- **建议**：人工复核该条并把 C3 改为与计数一致（`true`），或在 `check_research_round` 增加硬失败：`C3 == (t1_new_evidence_count == 0)`（先确认口径再落规则）。

### P1-4 · v0_3 的"单源写入"未实现：脚本不存在、change_log 无同步条目、CONSUMER-INFRA 绕过校验

- **证据**：`docs/THEME_POOL_LIFECYCLE_v0_3.md` §4.4 指定 `research/scripts/apply_tracking_reviews_v0_1.py`（`--write` / `--check`）→ 全仓搜索 **0 命中**（只有 `apply_taxonomy_t01/t02`）。`current_candidates.change_log` 23 条 `change_type` 为 `SET_TRACKING_TIER` 等，**无 `SYNC_TRACKING_REVIEW`**。轮次 `tracking_reviews` 只有 6 条，CONSUMER-INFRA 不在其中，其 `current_candidates.tracking_review`（C1/C2=`null`、`as_of` 键缺失）因此不受 §5.1/§5.2 约束。
- **影响**：§4.2"三处必须逐字段一致"目前只由 `build_theme_market --check` 做了一半（且该脚本跑不了，见 P1-1）；"唯一源"在文档里存在、在代码里不存在。`as_of` 缺键这类问题正是 §5 想消灭的 schema 分叉。
- **建议**：要么补 `apply_tracking_reviews_v0_1.py` 的 `--check`（读三处逐键对比），要么把 v0_3 §4.4/§5.2 明确标注为"未实现（计划中）"，并把 CONSUMER-INFRA 这条新入池对象纳入下一轮 `tracking_reviews`。

### P2-1 · 同一行同时出现"无标的映射"与"行情映射 MAPPED ✓"

- **证据**：行首 chip 依据 `related_securities.status`（[CurrentCandidatesSection.tsx](file:///d:/AAIWORK/Freedom/THREEC/src/components/Candidates/CurrentCandidatesSection.tsx#L356-L360)），digest 里 BCI / COMPUTE-POWER / EMBODIED-AI / OFFSHORE-WIND / CONSUMER-INFRA **5 个**都是 `NOT_MAPPED`（"研究正文未出现可与注册表精确对应的公司名"）；而分桶理由里的"行情映射 MAPPED ✓"读的是 `theme_market.market_layer` + `reference_stocks`（17 只已校验）。两者是不同概念，却共用"映射"二字且并排显示。
- **影响**：用户会读到"无标的映射"+"行情映射 MAPPED ✓"的矛盾句；README/AGENTS 要求的"说明为什么"在这里变成两个同词异义标签。
- **建议**：把 chip 文案改成"研究正文未点名个股"，与"板块行情映射"明确区分（纯文案层改动，不动数据）。

### P2-2 · 1,024+ 行产品组件已不再渲染，但代码与测试全部保留

- **证据**：无产品代码 import `CurrentCandidateSection.tsx`（470 行）、`HistoricalCycleMapSection.tsx`（270 行）、`data/timeline/currentTimeLens.ts`（284 行）；`buildCurrentLensV2` 仅测试引用。这些仍被 `currentResearch.test` / `historicalCycleMap.test` / `researchNavigation.test` 直接挂载并通过，造成"能力还在"的错觉。
- **影响**：维护成本 + 读者误判信息架构；也让 `--check`/测试绿灯的覆盖面与实际产品不一致。
- **建议**：本次先不删（超范围），但登记为技术债；下次要么删除组件+测试，要么在文件头标注 `LEGACY / NOT_RENDERED`。

### P2-3 · `.trae/`（2.4 MB）未被忽略，存在误提交风险

- **证据**：`git status` 显示 `?? .trae/`，`.gitignore` 无 `.trae` 条目；目录含 `attachments/.../mcp-schemas/**`。
- **影响**：一次 `git add -A`（本项目明令禁止）即可把工具缓存提交进仓库。
- **建议**：只按显式路径 `git add`；如需保留 `.trae/mcp.json`，单独 `git add .trae/mcp.json`，其余加入 `.gitignore`。

### P2-4 · 日期格式跨产物不一致

- **证据**：`theme_market_v0_1.json` 顶层 `as_of = "20261203"`（继承 HEAD，压缩格式）；`current_candidates` / digest / `tracking.as_of` 用 `"2026-12-03"`。v0_3 §4.2 要求"ISO `YYYY-MM-DD`，取 `theme_market.as_of` 归一化"。
- **影响**：目前靠脚本内部归一化兜住，但任何新消费者直接读 `theme_market.as_of` 都会拿到非 ISO 串。
- **建议**：在 `build_theme_market` 输出层统一为 ISO（或文档明确"顶层 as_of 为 DB 原生压缩格式，消费方须归一化"）。

### P2-5 · 测试环境的两个已知噪声（非本次改动引入）

- **证据**：`python3` 指向 Windows Store 存根（exit 9009）导致 `buildProvenanceConsistency` 失败；16 条 `ERR_REQUIRE_ESM`（`html-encoding-sniffer` ← `@exodus/bytes`）。换真实 Python 即 PASS。
- **影响**：本地/CI 的"全绿"判断被污染，容易被误读为代码回归。
- **建议**：测试里改用 `process.env.PYTHON ?? 'python'` 并做可用性探测；或 CI 固定解释器。

---

## 5 · 建议的下一步与提交策略

### 5.1 提交前必须先处理（阻断项）

1. **P0-2**：修 `docs/PROJECT_STATE.md` 的"未改 research/"表述——这是唯一一条"文档主动说谎"，代价最小、优先级最高。
2. **P0-1**：决定 frontier 的单一事实源。建议直接切 v0_2（它存在的理由就是修 v0_1 的输入漂移），同时改 Workbench import + 页脚脚本名 + 一条断言；若决定不切，则把 v0_1 的生成输入钉在 v0_18 并让 `--check` 恢复绿色。
3. **P1-2**：给出"快照区全部未解析"的明确处置（重签快照 或 UI 标注"暂停使用"），不要只靠改测试接受。

### 5.2 建议拆成 4 个提交（不要一次提交）

| 提交 | 内容 | 理由 |
|---|---|---|
| **commit 1 · research 产物写回** | `research/current/{current_candidates,theme_market_v0_1,research_round_*}.json`、`candidates_archive/*`、`candidate_digest_v0_18.json`、SA v0_14 三件 + csv + candidate_events v0_4、`frontier_board_v0_2.json`、`mechanism_board_link_v0_1.json`、`research/scripts/*`（5 改 4 新） | 研究侧自洽、可单独复算；先把"数据底座"落地，产品再跟上 |
| **commit 2 · 产品信息架构（裁决 A）** | `src/App.tsx`、`src/styles.css`、`index.html`、`workbench.html`、`src/workbench/Workbench.tsx`、`workbench.css`、`README.md`、`docs/PRODUCT_PURPOSE.md`、`docs/PROJECT_STATE.md`（修正后）、`productEntryDefinition.test.tsx` | 纯入口/IA，不含数据口径，回滚面小 |
| **commit 3 · 当前候选面（v0_18 + 双档）** | `CurrentCandidatesSection.tsx`、`CurrentTimeLens.tsx`、`structuralAnalogy.ts`、`buildProvenance.ts` 及对应测试 | 依赖 commit 1 的产物，单独可回归；建议随附 P2-1 文案修正 |
| **commit 4 · 文档** | `docs/THEME_POOL_LIFECYCLE_v0_3.md`（并把 §4.4/§5.2 标为"未实现"）、本 review | 文档与代码同批，避免"文档先行"造成第二处失真 |

**明确不要进任何提交**：`.trae/`（除经确认的 `mcp.json`）、`dist/`（已 ignore）、任何 `--check` 产生的临时文件。

### 5.3 后续（不在本次 diff 内，但建议排期）

- 补 `apply_tracking_reviews_v0_1.py --check`（或把 v0_3 降级为"计划"）。
- theme_market 的行情复算路径去掉对 `history_scan.db` 的硬依赖。
- 清理 1,024 行已不渲染的组件与对应测试，或在文件头标 `LEGACY`。
- 给 C3 增加"与 `t1_new_evidence_count` 一致"的机械校验（先定口径）。
- SA 0.13 → 0.14 的快照重签（需 Research 侧授权，属新轮次产物，不覆盖旧轮次）。

---

## 附：本次审查未做的事（避免误读）

- 未联网核验 47 条 `source_url` 的可达性（只验证了格式与渲染不带死链）。
- 未运行任何 `--write` 脚本；未改动 `research/`、`exports/`、`schema.sql`。
- 未提交、未推送、未修改产物或测试。
