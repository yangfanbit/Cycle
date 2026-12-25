/**
 * artifacts.ts —— Product 读取 Research 产物的**兼容入口**（Stage C 起）。
 *
 * ## 处置：保留为兼容层（不替换）
 * - 真正的静态绑定由 `research/governance/build_registry.py` 从事件账本生成到
 *   `src/data/artifacts.generated.ts`（账本 `research/ledger/events/` 是唯一权威）；
 * - 本文件只做 `export *`，既有 `@/data/artifacts` / `./artifacts` import 路径与导出符号
 *   **全部不变**，避免 Stage C 架构迁移改变产品行为；
 * - **不要**在本文件重新写 `@current/...` 等别名直连：G4 消费边界检查会判红。
 *
 * ## 规则（与 AGENTS.md §5.1 一致）
 * - 运行时代码只从这里取产物；不在组件 / 数据层直接写别名 import。
 * - 版本/别名（current / legacy）由账本事件表达，本层不解释研究结论。
 * - `fluHistoricalEventsV0_4`（legacy:flu，带 owner/expires_on）与 `...V0_7`（current）
 *   并存是 B1 显式裁决，见 `research/migrations/consumption_map_v0_1.json`。
 */

export * from './artifacts.generated';
