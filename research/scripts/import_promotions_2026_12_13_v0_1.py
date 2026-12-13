#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""import_promotions_2026_12_13_v0_1.py —— 2026-12-13 六个 RC → Campaign 升级。

依据（本轮裁决，只读复核 history_scan.db 后的结论）：
  · R01-03：RC-2017-RES-ALUMINUM、RC-2025-RES-COPPER
  · R01-06：RC-2025-MIL-PARADE-80
  · R02-02：R02-PHARMA-003 → C-2017-PHARMA-REVIEW
  · R02-01：R02-PHARMA-002 → C-2025-PHARMA-BDOUT
  · R01-01：RC-2024-HIEQ-HUMANOID-MASS

**维持 RESEARCH_ONLY（不升级）**：
  · RC-2017-MIL-MIXED-REFORM（仍缺机制专属、可持续的行情结构）
  · RC-2017-GPU-MINING（半导体上涨由大基金/国产替代驱动；0 个矿机专属标的）

硬约束（写入 notes / 证据描述，不得改写）：
  1. 阅兵 / 人形机器人：必须写明代理指数（地面兵装 BK884182 / 自动化设备 BK881171）
     与复合机制；strength **不作最高档**。
  2. 铜 / 创新药（BD 出海）：end = 2026 属**事后观察**（subsequent），
     不得写成「2025 当时已知」。
  3. 电解铝：canonical peak = **A 股口径 2017-09-20**；商品口径 2017-08-09 作 alternative。
  4. 军工混改 / 显卡矿机：保持 RESEARCH_ONLY，缺口写入导出层 notes（另见
     batch_auto_research.py 的 RESEARCH_CANDIDATES 注记）。

边界：不改 schema · 不改 Export Contract · 不改 CMTR v1 · 不改 taxonomy。
幂等：已存在则跳过。用法：--dry-run | (apply) | --verify
"""

from __future__ import annotations

import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB_PATH = os.path.join(ROOT, "research", "database", "cycle_research.db")

PROV = "2026-12-13 Canonical Promotion Decision（复核 history_scan.db 只读行情）"

# 行情证据统一口径说明
MKT_SRC_NOTE = (
    "ThreeC 本地板块行情扫描库（history_scan.db，只读）—— 同花顺板块日线；"
    "收盘价口径；仅用于复核峰值/区间涨跌，不构成 Point-in-Time 可交易篮子。"
)


def pk(cid: str) -> str:
    return cid


# ---------------------------------------------------------------------------
# 年度评审（缺失的年份补建；既有年份只追加 review_notes，不改 status，除非注明）
# ---------------------------------------------------------------------------
ANNUAL = {
    # (rule_id, year): (status, summary)
    ("rule_resources", 2017): (
        "medium",
        "电解铝行政去产能：2017-04-12 四部委专项行动 → 2017-07 山东关停 321 万吨 → "
        "A 股峰值 2017-09-20（云铝股份 +110.0%，工业金属板块 +17.2%）。",
    ),
    ("rule_resources", 2025): (
        "strong",
        "铜：矿端结构性供给缺口 + 电网/新能源需求；A 股峰值 2026-01-29（铜板块 +150.4%），"
        "随后 -50.0%（2026-11-25）。结构在 2025 年启动，峰值/退潮为事后观察。",
    ),
    ("rule_defense_military", 2025): (
        "medium",
        "抗战胜利 80 周年阅兵（复合机制：阅兵 + 军贸 + 十五五预期）；代理指数地面兵装 BK884182 "
        "2025-06-24→2025-08-13 +69.5%。strength 不作最高档（复合机制、无订单兑现）。",
    ),
    ("rule_pharma_upgrade", 2017): (
        "medium",
        "药品与医疗器械审评审批制度改革（2017-10-08 中办国办意见）；A 股峰值 2018-05-28"
        "（医疗服务 +37.1%，恒瑞医药 +63.5%）。",
    ),
    ("rule_pharma_upgrade", 2025): (
        "strong",
        "创新药 BD 出海（License-out）；峰值 2025-08-25（化学制药 +58.1%），"
        "随后 -33.3%（2026-11-26，事后观察）。",
    ),
}

# 既有年度评审的修订：(annual_review_id, append_note)
ANNUAL_APPEND = {
    "AR-HIEQ-2024": (
        "2026-12-13 追加：2024-09 起的人形机器人量产预期段升级为 canonical Campaign"
        "（C-2024-HIEQ-HUMANOID-MASS）；2024 年 status 由 weak 调为 medium —— "
        "2024 年内仅启动了该段（强段在 2025–2026），故不标 strong。"
    ),
}

# ---------------------------------------------------------------------------
# 六个 Campaign
# ---------------------------------------------------------------------------
CAMPAIGNS = [
    dict(
        cid="C-2017-RES-ALUMINUM", year=2017,
        start="2017-04-12", peak="2017-09-20", end="2017-12-31",
        cls="theme_campaign", strength="medium", result="positive", dc="medium",
        cycle="aluminum_capacity_cut_2017",
        themes=[("TH-RES", "related"), ("TH-RES-METAL", "main")],
        title="2017 电解铝清理违规产能（有色·行政去产能）",
        start_basis="官方事件：2017-04-12 四部委联合发布《清理整顿电解铝行业违法违规项目专项行动工作方案》",
        end_basis="研究窗口末端；不主张电解铝结构已在 2017-12-31 确定结束",
        notes=(
            "★ **canonical peak = 2017-09-20（A 股口径）**：工业金属板块 BK881168 与云铝股份 000807 "
            "同日收于区间最高；云铝 2017-04-12→2017-09-20 **+110.0%**、工业金属板块 **+17.2%**。"
            "中国铝业 601600 数据止于 **2017-09-11**（其后停牌，区间 +61.5%）—— 停牌不是「日期错误」。"
            "★ **商品口径峰值 2017-08-09**（沪铝急涨 / 包内原 peak 候选）**作为 alternative 保留**，"
            "**不强行同步**（商品 peak ≠ A 股 peak）。"
            "★ 机制 = 行政去产能（四部委专项行动 → 山东魏桥/信发关停 321 万吨 → 产量下滑）。"
            "★ 原 RC 判为 RESEARCH_ONLY 的原因是「无 A 股权益行情证据」；本轮已用只读板块扫描库补齐"
            "A 股板块与个股行情锚点，故升级。行情库为 Tier 3 二手整理，`strength = medium`，不标 strong。"
            "★ `end = 2017-12-31` 是研究窗口末端，不是结构终局日。"
        ),
    ),
    dict(
        cid="C-2025-RES-COPPER", year=2025,
        start="2025-06-01", peak="2026-01-29", end="2026-11-25",
        cls="theme_campaign", strength="strong", result="positive", dc="medium",
        cycle="copper_structural_deficit_2025_2026",
        themes=[("TH-RES", "related"), ("TH-RES-METAL", "main")],
        title="2025–2026 铜：矿端结构性供给缺口与电网/新能源需求",
        start_basis="研究起点：2024-03 第一段已于 2024-08 前完全回撤；本轮以 2025-06 为新结构起点（inferred）",
        end_basis="事后观察锚点（subsequent）：2026-11-25 较峰值 -50.0%；不主张矿端缺口已终结",
        notes=(
            "★ **起点口径**：包内原 date_candidates.start = 2024-03（窗口段），但 **2024-03→2024-05 的第一段"
            "在 2024-08 前已完全回撤**；本轮把 2025-06-01 作为**新结构起点**，2024-03 段保留为前一轮候选。"
            "★ **A 股峰值 2026-01-29**：铜板块 BK884054 区间最高；2025-06-03→2026-01-29 **+150.4%**（收盘口径）。"
            "商品口径 2024-05-20（LME 铜 11104.5 美元/吨）**作为前一轮高点 alternative 保留**。"
            "★ **★ end = 2026-11-25 是事后观察（subsequent），不是 2025 年当时可知的信息**："
            "自 2026-01-29 峰值至 2026-11-25 回撤 **-50.0%**；本 Campaign 的「退潮」判断只能事后成立。"
            "★ 机制 = 矿端结构性缺口（Grasberg 不可抗力、El Teniente、Kamoa-Kakula） + 电网/新能源需求；"
            "加工费降至 21.3 美元/吨、散单转负。"
            "★ 原 RC 缺 A 股板块行情证据；本轮用只读板块扫描库补齐，故升级。"
        ),
    ),
    dict(
        cid="C-2025-MIL-PARADE-80", year=2025,
        start="2025-06-24", peak="2025-08-13", end="2025-09-30",
        cls="event_driven", strength="medium", result="positive", dc="medium",
        cycle="military_parade_event_2025",
        themes=[("TH-DEFENSE", "related"), ("TH-DEFENSE-AIR", "main")],
        title="2025 年抗战胜利 80 周年阅兵 / 军贸与新质战斗力主题",
        start_basis="官方宣布日：2025-06-24 国新办发布会宣布 9 月 3 日举行纪念大会（含阅兵）",
        end_basis="研究窗口末端（阅兵后一个月）；不把阅兵事件结束直接等同于 Campaign 结束",
        notes=(
            "★ **代理指数 = 地面兵装（BK884182）**：2025-06-24→2025-08-13 区间最高，**+69.5%**（收盘口径）；"
            "不是全军工指数，也不是个股篮子。"
            "★ **复合机制（不得简化为单一「阅兵」）**：阅兵事件（Tier 1 官方锚点 2025-06-24 / 2025-08-20）"
            "+ 军贸外需 + 十五五订单预期 + 新质战斗力叙事；本 Campaign 不为其中任一单一机制背书。"
            "★ **strength = medium，不作最高档** —— 阅兵事件本身有官方锚点，但 **无订单兑现证据**，"
            "且市场响应仅 Tier 3 相对强弱描述。"
            "★ 原 RC 的 Gate 缺口（无独立代表标的组、生命周期未闭合）仍未完全消除；本轮升级的依据是"
            "**官方事件锚点 + 可复核的板块峰值**，不是「事件重大所以成立」。"
            "★ `end = 2025-09-30` 为研究窗口末端；阅兵后的市场走向仍属 UNKNOWN。"
        ),
    ),
    dict(
        cid="C-2017-PHARMA-REVIEW", year=2017,
        start="2017-10-08", peak="2018-05-28", end="2018-07-23",
        cls="event_driven", strength="medium", result="positive", dc="medium",
        cycle="pharma_review_2017_2018",
        themes=[("TH-PHARMA", "related"), ("TH-PHARMA-INNOV", "main")],
        title="药品与医疗器械审评审批制度改革驱动的创新周期（2017–2018）",
        start_basis="政策原文：2017-10-08 中办国办《关于深化审评审批制度改革鼓励药品医疗器械创新的意见》",
        end_basis="降温窗口：2018-07-15 疫苗记录造假通告 / 2018-07-23 医药板块领跌 4.83%",
        notes=(
            "★ 原包 **R02-PHARMA-003 为 INSUFFICIENT**，核心缺口 = **peak 未界定**（包内明确留空，不推断）。"
            "本轮用只读板块扫描库补齐 A 股峰值：**2018-05-28**——医疗服务板块 BK881175 区间最高 "
            "（2017-10-09→2018-05-28 **+37.1%**），恒瑞医药 600276 同日区间最高（**+63.5%**）。"
            "★ 升级只补「峰值日期」这一项；原包的政策锚点、降温锚点、证据与 INSUFFICIENT 记录全部保留。"
            "★ 机制 = 审评审批制度改革（覆盖药品 + 医疗器械），不是单一「创新药」概念。"
            "★ `end = 2018-07-23` 是**降温窗口**，不声称是终局日。"
            "★ 行情为 Tier 3 二手整理，`strength = medium`。"
        ),
    ),
    dict(
        cid="C-2025-PHARMA-BDOUT", year=2025,
        start="2025-01-01", peak="2025-08-25", end="2026-11-26",
        cls="industry_trend", strength="medium", result="positive", dc="low",
        cycle="pharma_bd_out_2025_2026",
        themes=[("TH-PHARMA", "related"), ("TH-PHARMA-INNOV", "main")],
        title="创新药 BD 出海（License-out）行情 —— 交易兑现驱动",
        start_basis="原包 DATE_WINDOW 左沿 2025-01-01（未取得精确起涨日，不编造）",
        end_basis="事后观察锚点（subsequent）：2026-11-26 较峰值 -33.3%；不声称 BD 周期已结束",
        notes=(
            "★ **★ end = 2026-11-26 是事后观察（subsequent），不是 2025 年当时可知的信息**："
            "2025-08-25 峰值（化学制药 BK881140 区间最高，2025-01-02→2025-08-25 **+58.1%**）之后，"
            "至 2026-11-26 回撤 **-33.3%**；恒瑞医药同期 -28.5%。"
            "★ 恒瑞医药自身峰值 **2025-09-05**（2025-01-02→2025-09-05 +61.2%）作为 alternative 保留；"
            "canonical peak 取板块口径 2025-08-25。"
            "★ 原包 **R02-PHARMA-002 为 INSUFFICIENT**，`end` 按 **OPEN_ENDED** 处理、peak 未界定；"
            "本轮补 A 股板块峰值与事后回撤，但不把 2026 年信息写成 2025 年当时已知。"
            "★ 机制 = BD 出海交易兑现（ADC / 双抗 / GLP-1），不是「所有创新药上涨」。"
            "★ `date_confidence = low`（start 为窗口左沿，非精确起涨日）。"
        ),
    ),
    dict(
        cid="C-2024-HIEQ-HUMANOID-MASS", year=2024,
        start="2024-09-01", peak="2026-06-18", end="2026-11-26",
        cls="theme_campaign", strength="medium", result="positive", dc="medium",
        cycle="humanoid_mass_production_2024_2026",
        themes=[("TH-HIEQ", "related"), ("TH-HIEQ-ROBOT", "main")],
        title="人形机器人量产预期与国产产业链加速段（2024-09 至 2026）",
        start_basis="研究起点：2024-09 量产预期叙事起点（retrospective 标注；非当时可确认的精确起涨日）",
        end_basis="研究窗口末端（2026-11-26）；不主张量产周期已结束",
        notes=(
            "★ **代理指数 = 自动化设备（BK881171）**：2024-09-02→2026-06-18 区间最高，**+198.6%**"
            "（收盘口径）；不是人形机器人专属指数（当前无该指数），也不是个股篮子。"
            "★ **复合机制（不得简化为单一「人形机器人」）**：AI 大模型能力提升 + 量产预期 + "
            "国产零部件替代 + 设备更新/制造业自动化共振；本 Campaign 不为其中任一单一机制背书。"
            "★ **strength = medium，不作最高档** —— 代理指数包含大量非人形机器人自动化标的，"
            "「人形机器人」纯度不足；且 2024-09 起点为 **retrospective** 标注。"
            "★ 原 RC 的 status = INSUFFICIENT；本轮补齐代理指数峰值与生命周期锚点后升级，"
            "但**不声称已分离 Beta**，也不声称代理指数 = 人形机器人产业指数。"
            "★ `end = 2026-11-26` 为研究窗口末端，结构是否终结仍属 UNKNOWN。"
        ),
    ),
]

# ---------------------------------------------------------------------------
# Sources（连同包内来源一起落库；包内来源 ID 映射见下）
# ---------------------------------------------------------------------------
SOURCES = [
    # aluminum
    dict(sid="S-RES-49", st="media_tier2", tier=2,
         title="市场规律在铝市现扭曲 谁导演了跨年大戏", publisher="中国经济网金融",
         url="https://finance.ce.cn/rolling/201709/20/t20170920_26123718.shtml", pub="2017-09-20",
         desc="四部委文件名称/发布日期/执行节奏；铝价冲高与「遇事实而跌」描述。"),
    dict(sid="S-RES-50", st="media_tier2", tier=2,
         title="山东清理违规电解铝产能 321 万吨 电解铝供需拐点将现", publisher="中证网",
         url="https://cs.com.cn/xwzx/201708/t20170810_5418176.html", pub="2017-08-10",
         desc="山东关停规模与占全国运行产能比例。"),
    dict(sid="S-RES-51", st="media_tier2", tier=2,
         title="铝价一度逼近 17000 元每吨：谁导演了这场跨年大戏", publisher="人民网产业经济频道",
         url="https://industry.people.com.cn/BIG5/n1/2017/0920/c413883-29547023.html", pub="2017-09-20",
         desc="铝价冲高区间（商品口径）与市场结构描述。"),
    dict(sid="S-RES-52", st="website", tier=3,
         title="工业金属板块（BK881168）/ 云铝股份（000807）/ 中国铝业（601600）2017 年日线",
         publisher="同花顺（经 ThreeC 本地扫描库 history_scan.db）",
         url=None, pub=None, desc=MKT_SRC_NOTE),
    # copper
    dict(sid="S-RES-53", st="media_tier3", tier=3,
         title="Mysteel：资源稀缺与能源革命驱动下的铜供需格局", publisher="我的钢铁网（经网易转载）",
         url="https://www.163.com/dy/article/K2H060QL0514AHGG.html", pub=None,
         desc="2024 年铜价高点与供需缺口数据。"),
    dict(sid="S-RES-54", st="website", tier=3,
         title="国际铜价近三年走向分析", publisher="三个皮匠报告",
         url="https://www.sgpjbg.com/searchtag/25971060.html", pub=None,
         desc="2025 年矿端供给冲击与产量指引下调；加工费与产量数据。"),
    dict(sid="S-RES-55", st="website", tier=3,
         title="Why are copper prices so high? The factors behind copper's record highs",
         publisher="FT Mercati", url="https://www.ftmercati.com/en/copper-price-guide.html", pub=None,
         desc="2025-10-09 铜价突破的当日/次日记录。"),
    dict(sid="S-RES-56", st="website", tier=3,
         title="铜板块（BK884054）2024-2026 年日线", publisher="同花顺（经 ThreeC 本地扫描库 history_scan.db）",
         url=None, pub=None, desc=MKT_SRC_NOTE),
    # military parade
    dict(sid="S-MIL-38", st="regulator", tier=1,
         title="国务院新闻办举行发布会 介绍中国人民抗日战争暨世界反法西斯战争胜利80周年纪念活动总体安排",
         publisher="中国政府网", url="https://www.gov.cn/lianbo/fabu/202506/content_7029235.htm", pub="2025-06-24",
         desc="官方宣布 9 月 3 日纪念大会（含阅兵）。"),
    dict(sid="S-MIL-39", st="regulator", tier=1,
         title="九三阅兵将实现多个首次！", publisher="中华人民共和国国防部",
         url="http://www.mod.gov.cn/gfbw/qwfb/16403517.html", pub="2025-08-20",
         desc="阅兵准备发布会（第二次官方信息节点）。"),
    dict(sid="S-MIL-40", st="media_tier3", tier=3,
         title="国防军工行业专题研究：「阅兵」主题下的军工板块投资机会和发展透视",
         publisher="东方财富（券商研报转载）",
         url="https://data.eastmoney.com/report/zw_industry.jshtml?infocode=AP202508071723298180", pub="2025-08-07",
         desc="地面兵装自 2025-06 以来走势显著（相对强弱，非绝对涨幅）。"),
    dict(sid="S-MIL-41", st="website", tier=3,
         title="地面兵装板块（BK884182）2025 年日线", publisher="同花顺（经 ThreeC 本地扫描库 history_scan.db）",
         url=None, pub=None, desc=MKT_SRC_NOTE),
    # pharma review
    dict(sid="S-MED-10", st="regulator", tier=1,
         title="中共中央办公厅 国务院办公厅印发《关于深化审评审批制度改革鼓励药品医疗器械创新的意见》",
         publisher="中国政府网", url="https://www.gov.cn/zhengce/2017-10/08/content_5230105.htm", pub="2017-10-08",
         desc="制度起点（覆盖药品 + 医疗器械）。"),
    dict(sid="S-MED-11", st="media_tier3", tier=3,
         title="【2018A股策略报告】医药创新研发迎来黄金时代", publisher="界面新闻",
         url="https://www.jiemian.com/article/1837947.html", pub="2017-12-24",
         desc="上行段同期佐证；恒瑞医药等表现突出。"),
    dict(sid="S-MED-12", st="media_tier3", tier=3,
         title="长生生物被证监会立案调查 医药板块领跌市场，跌幅4.83%", publisher="经济观察网",
         url="https://www.eeo.com.cn/2018/0723/333066.shtml", pub="2018-07-23",
         desc="降温/终结锚：2018-07-15 通告、2018-07-23 板块反应。"),
    dict(sid="S-MED-13", st="media_tier3", tier=3,
         title="国产疫苗公司集体暴跌：370亿市值瞬间蒸发", publisher="每日经济新闻",
         url="https://www.nbd.com.cn/articles/2018-07-23/1237683.html", pub="2018-07-23",
         desc="与 S-MED-12 互证。"),
    dict(sid="S-MED-14", st="website", tier=3,
         title="医疗服务板块（BK881175）/ 恒瑞医药（600276）2017-2018 年日线",
         publisher="同花顺（经 ThreeC 本地扫描库 history_scan.db）",
         url=None, pub=None, desc=MKT_SRC_NOTE),
    # pharma BD out
    dict(sid="S-MED-15", st="media_tier3", tier=3,
         title="狂揽1357亿美元，谁是2025中国创新药出海「最贵」十单",
         publisher="36氪（引医药魔方 NextPharma 数据库）",
         url="https://m.36kr.com/p/3655501743661189", pub="2026-01-26",
         desc="BD 出海段规模依据；数据库口径非一手。"),
    dict(sid="S-MED-16", st="media_tier2", tier=2,
         title="BD授权热潮涌现 科创板创新药企出海持续升温", publisher="上海证券报",
         url="https://finance.sina.com.cn/roll/2025-09-09/doc-infpxfwc3383682.shtml", pub="2025-09-09",
         desc="2025H1 BD 出海时间线索。"),
    dict(sid="S-MED-17", st="media_tier3", tier=3,
         title="9月医药BD交易密集披露：创新药与类似药出海并进", publisher="腾讯新闻",
         url="https://news.qq.com/rain/a/20260929A0BRI100", pub="2026-09-29",
         desc="恒瑞与诺和诺德 HRS-1596 交易（潜在 26 亿美元）。"),
    dict(sid="S-MED-18", st="media_tier3", tier=3,
         title="创新药板块H1爆发 BD出海+商业化双轮驱动", publisher="中财网",
         url="https://stock.cfi.cn/p20260930000256.html", pub="2026-09-30",
         desc="商业化兑现（2026H1 财务数据）。"),
    dict(sid="S-MED-19", st="website", tier=3,
         title="化学制药板块（BK881140）/ 恒瑞医药（600276）2025-2026 年日线",
         publisher="同花顺（经 ThreeC 本地扫描库 history_scan.db）",
         url=None, pub=None, desc=MKT_SRC_NOTE),
    # humanoid
    dict(sid="S-HIEQ-36", st="research_report", tier=2,
         title="可转债主题研究系列（五）：人形机器人产业进程加速，中长期市场空间广阔",
         publisher="新浪财经（转载财信证券研究报告）",
         url="https://finance.sina.com.cn/roll/2025-09-16/doc-infqrvxu0936476.shtml", pub="2025-09-16",
         desc="产业事件梳理：华为具身智能创新中心（2024-11）、特斯拉 Optimus 量产指引（2025-01）。"),
    dict(sid="S-HIEQ-37", st="media_tier2", tier=2,
         title="人形机器人量产和商业化元年，谁能成赢家？", publisher="界面新闻",
         url="https://m.jiemian.com/article/13293312.html", pub="2025-09-05",
         desc="订单事件（2025-07 后中国移动/优必选中标）与产能规划。"),
    dict(sid="S-HIEQ-38", st="website", tier=3,
         title="自动化设备板块（BK881171）2024-2026 年日线",
         publisher="同花顺（经 ThreeC 本地扫描库 history_scan.db）",
         url=None, pub=None, desc=MKT_SRC_NOTE),
]

# ---------------------------------------------------------------------------
# Evidences（canonical 新号段：RES 41+ / MIL 43+ / MED 13+ / HIEQ 42+）
# ---------------------------------------------------------------------------
EVIDENCES = [
    # aluminum
    dict(eid="E-RES-41", sid="S-RES-49", date="2017-04-12", etype="官方文件（媒体转述）",
         desc="2017-04-12 四部委联合发布《清理整顿电解铝行业违法违规项目专项行动工作方案》；"
              "2017-04-16 新疆昌吉州率先停止 3 家违规在建项目。",
         role="supporting", conf="high", ig="IG-CECN-AL2017", tr="contemporaneous"),
    dict(eid="E-RES-42", sid="S-RES-50", date="2017-07-24", etype="行业事件（媒体转述）",
         desc="山东责令魏桥、信发关停违规产能 321 万吨（约占全国运行产能 1/11）。",
         role="supporting", conf="high", ig="IG-CSN-AL2017", tr="contemporaneous"),
    dict(eid="E-RES-43", sid="S-RES-51", date="2017-09-20", etype="商品价格（媒体转述）",
         desc="铝价一度逼近 17000 元/吨（商品口径）；报道同时给出「遇事实而跌」的退潮描述。"
              "商品口径峰值 2017-08-09，作为 A 股峰值的 alternative。",
         role="supporting", conf="medium", ig="IG-PEOPLE-AL2017", tr="contemporaneous"),
    dict(eid="E-RES-44", sid="S-RES-52", date="2017-09-20", etype="行情数据（本地板块扫描库）",
         desc="A 股口径峰值 2017-09-20：工业金属板块 BK881168 收于区间最高；云铝股份 000807 同日区间最高"
              "（2017-04-12→2017-09-20 +110.0%）；工业金属板块 +17.2%；中国铝业 601600 数据止于 "
              "2017-09-11（其后停牌，区间 +61.5%）。",
         role="supporting", conf="medium", ig="IG-MARKET-AL2017", tr="contemporaneous"),
    # copper
    dict(eid="E-RES-45", sid="S-RES-53", date="2024-05-20", etype="行业研究（媒体转述）",
         desc="2024-05-20 LME 铜 11104.5 美元/吨历史新高；2024-06 至 2024-09 铜价自高点回落超 15%。",
         role="supporting", conf="medium", ig="IG-MYSTEEL-CU", tr="subsequent"),
    dict(eid="E-RES-46", sid="S-RES-54", date="2025-09-01", etype="行业研究",
         desc="2025-09 印尼 Grasberg 泥石流不可抗力、El Teniente 事故、Kamoa-Kakula 矿震；"
              "全球铜矿产量增速预期由 2.3% 下调至 1.4%；铜精矿长单加工费降至 21.3 美元/吨。",
         role="supporting", conf="medium", ig="IG-SGPJ-CU", tr="subsequent"),
    dict(eid="E-RES-47", sid="S-RES-55", date="2025-10-09", etype="商品价格（媒体转述）",
         desc="2025-10-09 铜价突破的当日/次日记录（商品口径）。",
         role="supporting", conf="medium", ig="IG-FTM-CU", tr="contemporaneous"),
    dict(eid="E-RES-48", sid="S-RES-56", date="2026-01-29", etype="行情数据（本地板块扫描库）",
         desc="A 股峰值 2026-01-29：铜板块 BK884054 区间最高，2025-06-03→2026-01-29 +150.4%。"
              "★ 2026-01-29→2026-11-25 回撤 -49.96% 属**事后观察（subsequent）**，"
              "不是 2025 年当时已知信息。",
         role="supporting", conf="medium", ig="IG-MARKET-CU2025", tr="subsequent"),
    # military parade
    dict(eid="E-MIL-43", sid="S-MIL-38", date="2025-06-24", etype="官方发布（中国政府网）",
         desc="2025-06-24 国新办发布会宣布 9 月 3 日纪念大会（含阅兵）；这是官方宣布日，不是阅兵举办日。",
         role="supporting", conf="high", ig="IG-GOV-2025", tr="contemporaneous"),
    dict(eid="E-MIL-44", sid="S-MIL-39", date="2025-08-20", etype="官方发布（国防部）",
         desc="2025-08-20 阅兵准备发布会；主题在 8 月仍被持续关注。",
         role="supporting", conf="high", ig="IG-MOD-2025", tr="contemporaneous"),
    dict(eid="E-MIL-45", sid="S-MIL-40", date="2025-08-07", etype="券商研报（Tier 3）",
         desc="券商专题指出地面兵装自 2025-06 以来走势显著（截至 2025-08-05）；仅相对强弱，无绝对涨幅。",
         role="supporting", conf="medium", ig="IG-EM-2025", tr="contemporaneous"),
    dict(eid="E-MIL-46", sid="S-MIL-41", date="2025-08-13", etype="行情数据（本地板块扫描库）",
         desc="代理指数地面兵装 BK884182 于 2025-08-13 收于区间最高；2025-06-24→2025-08-13 +69.5%"
              "（收盘口径）。复合机制中的「军贸 / 十五五」无订单兑现证据，不以本行情单独证明。",
         role="supporting", conf="medium", ig="IG-MARKET-MIL2025", tr="contemporaneous"),
    # pharma review
    dict(eid="E-MED-13", sid="S-MED-10", date="2017-10-08", etype="政策原文",
         desc="中办国办《关于深化审评审批制度改革鼓励药品医疗器械创新的意见》—— 制度起点（Tier 1）。",
         role="supporting", conf="high", ig="IG-POLICY-2017-INNOVATION-OPINION", tr="contemporaneous"),
    dict(eid="E-MED-14", sid="S-MED-11", date="2017-12-24", etype="行情与个股表现（媒体转述）",
         desc="上行段同期佐证：创新研发企业获政策利好，恒瑞医药、复星医药等表现突出；未取得指数级一手数据。",
         role="supporting", conf="medium", ig="IG-MEDIA-2017-PHARMA-RALLY", tr="contemporaneous"),
    dict(eid="E-MED-15", sid="S-MED-12", date="2018-07-23", etype="监管事件与行情",
         desc="降温/终结锚：2018-07-15 药监局通告疫苗记录造假；2018-07-23 医药板块领跌 4.83%。"
              "事件日与板块反应日已区分，不声称 07-23 为终局日。",
         role="supporting", conf="medium", ig="IG-MEDIA-2018-VACCINE-SELLOFF", tr="contemporaneous"),
    dict(eid="E-MED-16", sid="S-MED-13", date="2018-07-23", etype="市值变化（媒体转述）",
         desc="与 E-MED-15 互证（来源独立）：国产疫苗公司集体暴跌、370 亿市值蒸发。",
         role="supporting", conf="medium", ig="IG-MEDIA-2018-VACCINE-MKTCAP", tr="contemporaneous"),
    dict(eid="E-MED-17", sid="S-MED-14", date="2018-05-28", etype="行情数据（本地板块扫描库）",
         desc="A 股峰值 2018-05-28：医疗服务板块 BK881175 区间最高（2017-10-09→2018-05-28 +37.1%）；"
              "恒瑞医药 600276 同日区间最高（+63.5%）。该峰值在原包中为 UNKNOWN，本轮以行情库补齐。",
         role="supporting", conf="medium", ig="IG-MARKET-MED2017", tr="contemporaneous"),
    # pharma BD out
    dict(eid="E-MED-18", sid="S-MED-15", date="2026-01-26", etype="行业交易统计（第三方数据库转述）",
         desc="2025 年中国创新药出海 BD 总规模约 1357 亿美元；数据库口径非一手。",
         role="supporting", conf="medium", ig="IG-MEDIA-2025BD-TOTAL", tr="subsequent"),
    dict(eid="E-MED-19", sid="S-MED-16", date="2025-09-09", etype="行业观察",
         desc="2025 年上半年科创板创新药企业出海 BD 掀起新高潮（时间线索）。",
         role="supporting", conf="medium", ig="IG-MEDIA-2025BD-STAR", tr="contemporaneous"),
    dict(eid="E-MED-20", sid="S-MED-17", date="2026-09-29", etype="公司 BD 交易（媒体转述）",
         desc="2026-09-29 恒瑞医药与诺和诺德就 HRS-1596 达成合作，潜在总额最高 26 亿美元"
              "（含 3 亿美元首付款）—— 属事后观察（subsequent）。",
         role="supporting", conf="high", ig="IG-CO-2026BD-HENGRUI", tr="subsequent"),
    dict(eid="E-MED-21", sid="S-MED-18", date="2026-09-30", etype="行业财务数据",
         desc="A 股创新药板块 2026H1 营收 620.63 亿元（+32.54%）、Q2 单季归母净利同比 +390.19%"
              "—— 属事后观察（subsequent）。",
         role="supporting", conf="medium", ig="IG-MEDIA-2026BD-H1", tr="subsequent"),
    dict(eid="E-MED-22", sid="S-MED-19", date="2025-08-25", etype="行情数据（本地板块扫描库）",
         desc="A 股峰值 2025-08-25：化学制药板块 BK881140 区间最高（2025-01-02→2025-08-25 +58.1%）；"
              "恒瑞医药同日 +47.4%（其自身峰值 2025-09-05，+61.2%）。"
              "★ 2025-08-25→2026-11-26 回撤 -33.3% 属**事后观察（subsequent）**。",
         role="supporting", conf="medium", ig="IG-MARKET-MED2025", tr="subsequent"),
    # humanoid
    dict(eid="E-HIEQ-42", sid="S-HIEQ-36", date="2024-11-15", etype="行业研究（产业事件梳理）",
         desc="2024-11 华为具身智能创新中心正式运营，并与乐聚机器人、拓斯达、埃夫特、兆威机电等 "
              "16 家企业签署合作备忘录（国产产业链组织化）。",
         role="supporting", conf="medium", ig="IG-INDUSTRY-HUAWEI-EMBODIED", tr="retrospective"),
    dict(eid="E-HIEQ-43", sid="S-HIEQ-36", date="2025-01-29", etype="行业研究（产业事件梳理）",
         desc="2025-01 特斯拉在 2024Q4 业绩会提高 Optimus 量产指引；第三代人形机器人预计 2025 年推出、"
              "次年量产、5 年内年产 100 万台目标；宇树机器人亮相央视春晚。",
         role="supporting", conf="medium", ig="IG-INDUSTRY-OPTIMUS-GUIDANCE", tr="retrospective"),
    dict(eid="E-HIEQ-44", sid="S-HIEQ-37", date="2025-07-31", etype="财经媒体报道（订单事件）",
         desc="2025-07 后智元、宇树中标中国移动人形双足机器人代工服务采购（合计 1.24 亿元，国内首笔上亿大单）；"
              "优必选中标觅亿 9051 万元项目；大订单总额超 2 亿元，远超此前行业全年订单规模。",
         role="supporting", conf="medium", ig="IG-MEDIA-HUMANOID-BIGORDERS", tr="contemporaneous"),
    dict(eid="E-HIEQ-45", sid="S-HIEQ-37", date="2025-09-05", etype="财经媒体报道（规划与产能）",
         desc="2025 年头部厂商规模量产规划：智元临港工厂月均产能可达千台、宇树计划量产超 5000 台；"
              "特斯拉计划 1 万台、1X 数千台、Figure AI 未来 4 年 10 万台。",
         role="context", conf="low", ig="IG-MEDIA-HUMANOID-CAPACITY", tr="contemporaneous"),
    dict(eid="E-HIEQ-46", sid="S-HIEQ-38", date="2026-06-18", etype="行情数据（本地板块扫描库）",
         desc="代理指数自动化设备 BK881171 于 2026-06-18 收于区间最高；"
              "2024-09-02→2026-06-18 +198.6%（收盘口径）。该指数含大量非人形机器人自动化标的，"
              "不能等同于人形机器人产业指数。",
         role="supporting", conf="medium", ig="IG-MARKET-HIEQ2024", tr="subsequent"),
]

# ---------------------------------------------------------------------------
# Events（新号段）
# ---------------------------------------------------------------------------
EVENTS = [
    ("EV-RES-16", "2017-04-12", "四部委联合发布清理整顿电解铝违法违规项目专项行动方案", "policy", "S-RES-49"),
    ("EV-RES-17", "2017-07-24", "山东责令魏桥、信发关停违规电解铝产能 321 万吨", "industry", "S-RES-50"),
    ("EV-RES-18", "2017-09-20", "工业金属板块与云铝股份收于区间最高（A 股口径峰值）", "market", "S-RES-52"),
    ("EV-RES-19", "2024-05-20", "LME 铜 11104.5 美元/吨创历史新高（前一轮高点）", "market", "S-RES-53"),
    ("EV-RES-20", "2025-09-01", "印尼 Grasberg 铜矿泥石流不可抗力，全球铜矿产量指引下调", "industry", "S-RES-54"),
    ("EV-RES-21", "2026-01-29", "铜板块收于区间最高（A 股口径峰值）", "market", "S-RES-56"),
    ("EV-MIL-09", "2025-06-24", "国新办宣布 9 月 3 日举行抗战胜利 80 周年纪念大会（含阅兵）", "policy", "S-MIL-38"),
    ("EV-MIL-10", "2025-08-20", "国新办举行阅兵准备发布会", "policy", "S-MIL-39"),
    ("EV-MIL-11", "2025-08-13", "地面兵装板块收于区间最高（代理指数峰值）", "market", "S-MIL-41"),
    ("EV-MED-11", "2017-10-08", "中办国办印发鼓励药品医疗器械创新的意见", "policy", "S-MED-10"),
    ("EV-MED-12", "2018-07-15", "国家药监局通告长春长生狂犬病疫苗生产记录造假", "policy", "S-MED-12"),
    ("EV-MED-13", "2018-07-23", "医药板块领跌 4.83%（降温窗口）", "market", "S-MED-12"),
    ("EV-MED-14", "2018-05-28", "医疗服务板块与恒瑞医药收于区间最高（A 股口径峰值）", "market", "S-MED-14"),
    ("EV-MED-15", "2025-08-25", "化学制药板块收于区间最高（A 股口径峰值）", "market", "S-MED-19"),
    ("EV-MED-16", "2026-09-29", "恒瑞医药与诺和诺德就 HRS-1596 达成合作（事后观察）", "company", "S-MED-17"),
    ("EV-HIEQ-16", "2026-06-18", "自动化设备板块收于区间最高（代理指数峰值）", "market", "S-HIEQ-38"),
]

CAMPAIGN_EVENTS = [
    ("C-2017-RES-ALUMINUM", "EV-RES-16", "trigger"),
    ("C-2017-RES-ALUMINUM", "EV-RES-17", "catalyst"),
    ("C-2017-RES-ALUMINUM", "EV-RES-18", "follow_up"),
    ("C-2025-RES-COPPER", "EV-RES-19", "context"),
    ("C-2025-RES-COPPER", "EV-RES-20", "catalyst"),
    ("C-2025-RES-COPPER", "EV-RES-21", "follow_up"),
    ("C-2025-MIL-PARADE-80", "EV-MIL-09", "trigger"),
    ("C-2025-MIL-PARADE-80", "EV-MIL-10", "catalyst"),
    ("C-2025-MIL-PARADE-80", "EV-MIL-11", "follow_up"),
    ("C-2017-PHARMA-REVIEW", "EV-MED-11", "trigger"),
    ("C-2017-PHARMA-REVIEW", "EV-MED-12", "context"),
    ("C-2017-PHARMA-REVIEW", "EV-MED-13", "follow_up"),
    ("C-2017-PHARMA-REVIEW", "EV-MED-14", "follow_up"),
    ("C-2025-PHARMA-BDOUT", "EV-MED-15", "follow_up"),
    ("C-2025-PHARMA-BDOUT", "EV-MED-16", "follow_up"),
    ("C-2024-HIEQ-HUMANOID-MASS", "EV-HIEQ-16", "follow_up"),
]

# Campaign → evidence
CAMPAIGN_EVIDENCES = {
    "C-2017-RES-ALUMINUM": ["E-RES-41", "E-RES-42", "E-RES-43", "E-RES-44"],
    "C-2025-RES-COPPER": ["E-RES-45", "E-RES-46", "E-RES-47", "E-RES-48"],
    "C-2025-MIL-PARADE-80": ["E-MIL-43", "E-MIL-44", "E-MIL-45", "E-MIL-46"],
    "C-2017-PHARMA-REVIEW": ["E-MED-13", "E-MED-14", "E-MED-15", "E-MED-16", "E-MED-17"],
    "C-2025-PHARMA-BDOUT": ["E-MED-18", "E-MED-19", "E-MED-20", "E-MED-21", "E-MED-22"],
    "C-2024-HIEQ-HUMANOID-MASS": [
        "E-HIEQ-42", "E-HIEQ-43", "E-HIEQ-44", "E-HIEQ-45", "E-HIEQ-46",
    ],
}

# Campaign → securities（复用既有 canonical security_id）
CAMPAIGN_SECURITIES = {
    "C-2017-RES-ALUMINUM": [("CHALCO", "leader"), ("YUNAL", "representative"), ("SHENHUO", "follow")],
    "C-2025-RES-COPPER": [("JXCOPPER", "leader"), ("ZIJIN", "leader"), ("CMOC", "representative")],
    "C-2025-MIL-PARADE-80": [("CSIMIL", "representative")],
    "C-2017-PHARMA-REVIEW": [("HENGRUI", "leader")],
    "C-2025-PHARMA-BDOUT": [("HENGRUI", "leader")],
    "C-2024-HIEQ-HUMANOID-MASS": [
        ("LEADERDRIVE", "representative"), ("INOVANCE", "representative"),
        ("ESTUN", "representative"), ("TOPSTAR", "representative"),
    ],
}

# Campaign → phases（仅写有依据的阶段）
PHASES = {
    "C-2017-RES-ALUMINUM": [
        ("main_rise", "2017-04-12", "2017-09-20", "行政去产能推进段（至 A 股口径峰值）"),
        ("retracement", "2017-09-21", "2017-12-31", "峰值后回撤段（研究窗口末端）"),
    ],
    "C-2025-RES-COPPER": [
        ("main_rise", "2025-06-01", "2026-01-29", "矿端缺口叙事强化至 A 股峰值"),
        ("decline", "2026-01-30", "2026-11-25", "峰值后回撤（事后观察，subsequent）"),
    ],
    "C-2025-MIL-PARADE-80": [
        ("acceleration", "2025-06-24", "2025-08-13", "官宣至代理指数峰值"),
        ("retracement", "2025-08-14", "2025-09-30", "阅兵前后降温（研究窗口末端）"),
    ],
    "C-2017-PHARMA-REVIEW": [
        ("main_rise", "2017-10-08", "2018-05-28", "制度起点至 A 股峰值"),
        ("decline", "2018-05-29", "2018-07-23", "疫苗事件冲击至降温窗口"),
    ],
    "C-2025-PHARMA-BDOUT": [
        ("main_rise", "2025-01-01", "2025-08-25", "BD 出海交易密集披露至 A 股峰值"),
        ("decline", "2025-08-26", "2026-11-26", "峰值后回撤（事后观察，subsequent）"),
    ],
    "C-2024-HIEQ-HUMANOID-MASS": [
        ("main_rise", "2024-09-01", "2026-06-18", "量产预期与国产产业链加速段（代理指数）"),
        ("retracement", "2026-06-19", "2026-11-26", "峰值后回撤（研究窗口末端）"),
    ],
}

# Campaign → CDO 观测（candidate 快照；peak 用 market_data 方法）
CDO = {
    c["cid"]: [
        ("start", c["start"], "unknown", c["dc"], None,
         "start 为研究候选锚点（政策/窗口）；由本轮裁决固定"),
        ("peak", c["peak"], "market_data", "medium", None,
         "peak 由只读板块扫描库复核（收盘口径）；原包 peak 若有冲突已写入 notes"),
        ("end", c["end"], "market_data" if c["cid"] in (
            "C-2025-RES-COPPER", "C-2025-PHARMA-BDOUT") else "unknown", c["dc"], None,
         "end 为研究窗口/事后观察锚点；不主张结构终局"),
    ]
    for c in CAMPAIGNS
}


def main():
    dry = "--dry-run" in sys.argv
    verify_only = "--verify" in sys.argv

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    def have(table, col, val):
        return cur.execute("SELECT 1 FROM %s WHERE %s=?" % (table, col), (val,)).fetchone() is not None

    plan = []

    def add(table, key, sql, params):
        plan.append((table, key, lambda s=sql, p=params: cur.execute(s, p)))

    # ---- annual reviews ----
    for (rid, yr), (st, summary) in ANNUAL.items():
        arid = "AR-%s-%d" % (
            {"rule_resources": "RES", "rule_defense_military": "MIL",
             "rule_pharma_upgrade": "MED", "rule_high_end_equipment": "HIEQ"}[rid], yr)
        if not have("annual_reviews", "annual_review_id", arid):
            add("annual_reviews", arid,
                "INSERT INTO annual_reviews (annual_review_id,rule_id,year,status,summary,review_notes)"
                " VALUES (?,?,?,?,?,?)",
                (arid, rid, yr, st, summary, PROV))

    # 既有 2024 HIEQ 年度评审：weak → medium（仅 status），并追加说明（幂等）
    if have("annual_reviews", "annual_review_id", "AR-HIEQ-2024"):
        note = ANNUAL_APPEND["AR-HIEQ-2024"]
        row = cur.execute("SELECT review_notes FROM annual_reviews WHERE annual_review_id='AR-HIEQ-2024'").fetchone()
        if note not in (row["review_notes"] or ""):
            add("annual_reviews", "AR-HIEQ-2024-status",
                "UPDATE annual_reviews SET status='medium', review_notes=COALESCE(review_notes,'')||? "
                "WHERE annual_review_id='AR-HIEQ-2024'",
                ("｜" + note,))

    # ---- campaigns ----
    for c in CAMPAIGNS:
        if not have("campaigns", "campaign_id", c["cid"]):
            arid = "AR-%s-%d" % (
                {"C-2017-RES-ALUMINUM": "RES", "C-2025-RES-COPPER": "RES",
                 "C-2025-MIL-PARADE-80": "MIL", "C-2017-PHARMA-REVIEW": "MED",
                 "C-2025-PHARMA-BDOUT": "MED", "C-2024-HIEQ-HUMANOID-MASS": "HIEQ"}[c["cid"]],
                c["year"])
            rule = {
                "C-2017-RES-ALUMINUM": "rule_resources", "C-2025-RES-COPPER": "rule_resources",
                "C-2025-MIL-PARADE-80": "rule_defense_military",
                "C-2017-PHARMA-REVIEW": "rule_pharma_upgrade", "C-2025-PHARMA-BDOUT": "rule_pharma_upgrade",
                "C-2024-HIEQ-HUMANOID-MASS": "rule_high_end_equipment"}[c["cid"]]
            add("campaigns", c["cid"],
                "INSERT INTO campaigns (campaign_id,annual_review_id,rule_id,season_id,campaign_year,"
                "start_date,end_date,peak_date,strength,result,classification,start_date_basis,end_date_basis,"
                "date_confidence,description,research_notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (c["cid"], arid, rule, c["cycle"], c["year"], c["start"], c["end"], c["peak"],
                 c["strength"], c["result"], c["cls"], c["start_basis"], c["end_basis"], c["dc"],
                 c["title"], c["notes"] + "｜theme_cycle_id=%s｜provenance: %s" % (c["cycle"], PROV)))

    # ---- themes ----
    for c in CAMPAIGNS:
        for tid, role in c["themes"]:
            if not cur.execute("SELECT 1 FROM campaign_themes WHERE campaign_id=? AND theme_id=?",
                               (c["cid"], tid)).fetchone():
                add("campaign_themes", "%s/%s" % (c["cid"], tid),
                    "INSERT INTO campaign_themes (campaign_id,theme_id,role) VALUES (?,?,?)",
                    (c["cid"], tid, role))

    # ---- sources ----
    for s in SOURCES:
        if not have("sources", "source_id", s["sid"]):
            add("sources", s["sid"],
                "INSERT INTO sources (source_id,source_type,title,author,url,published_at,captured_at,"
                "publisher,description,tier) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (s["sid"], s["st"], s["title"], None, s["url"], s["pub"], None,
                 s["publisher"], s["desc"] + "｜" + PROV, s["tier"]))

    # ---- evidences ----
    for e in EVIDENCES:
        if not have("evidences", "evidence_id", e["eid"]):
            add("evidences", e["eid"],
                "INSERT INTO evidences (evidence_id,source_id,date,evidence_type,description,evidence_role,"
                "confidence,independence_group,temporal_relation) VALUES (?,?,?,?,?,?,?,?,?)",
                (e["eid"], e["sid"], e["date"], e["etype"], e["desc"] + "｜" + PROV,
                 e["role"], e["conf"], e["ig"], e["tr"]))

    # ---- events ----
    for eid, date, name, etype, sid in EVENTS:
        if not have("events", "event_id", eid):
            add("events", eid,
                "INSERT INTO events (event_id,date,name,event_type,description,source_id)"
                " VALUES (?,?,?,?,?,?)",
                (eid, date, name, etype, PROV, sid))

    # ---- bridges ----
    for cid, eids in CAMPAIGN_EVIDENCES.items():
        for eid in eids:
            if not cur.execute("SELECT 1 FROM campaign_evidences WHERE campaign_id=? AND evidence_id=?",
                               (cid, eid)).fetchone():
                role = next((e["role"] for e in EVIDENCES if e["eid"] == eid), "supporting")
                add("campaign_evidences", "%s/%s" % (cid, eid),
                    "INSERT INTO campaign_evidences (campaign_id,evidence_id,role) VALUES (?,?,?)",
                    (cid, eid, role))

    for cid, eid, role in CAMPAIGN_EVENTS:
        if not cur.execute("SELECT 1 FROM campaign_events WHERE campaign_id=? AND event_id=?",
                           (cid, eid)).fetchone():
            add("campaign_events", "%s/%s" % (cid, eid),
                "INSERT INTO campaign_events (campaign_id,event_id,role) VALUES (?,?,?)",
                (cid, eid, role))

    for cid, secs in CAMPAIGN_SECURITIES.items():
        for sid, role in secs:
            if not cur.execute("SELECT 1 FROM campaign_securities WHERE campaign_id=? AND security_id=?",
                               (cid, sid)).fetchone():
                add("campaign_securities", "%s/%s" % (cid, sid),
                    "INSERT INTO campaign_securities (campaign_id,security_id,role) VALUES (?,?,?)",
                    (cid, sid, role))

    # ---- phases ----
    ph_n = 0
    for cid, phs in PHASES.items():
        for ptype, s, e, desc in phs:
            ph_n += 1
            pid = "PH-PROMO-%02d" % ph_n
            if not have("campaign_phases", "phase_id", pid):
                add("campaign_phases", pid,
                    "INSERT INTO campaign_phases (phase_id,campaign_id,phase_type,start_date,end_date,description)"
                    " VALUES (?,?,?,?,?,?)",
                    (pid, cid, ptype, s, e, desc + "｜" + PROV))

    # ---- CDO ----
    for cid, rows in CDO.items():
        for role, val, method, conf, eid, note in rows:
            if not val:
                continue
            oid = "OBS-%s-%s" % (cid, role)
            if not have("campaign_date_observations", "observation_id", oid):
                add("campaign_date_observations", oid,
                    "INSERT INTO campaign_date_observations (observation_id,campaign_id,date_role,"
                    "candidate_date,verified_date,verification_method,confidence,evidence_id,notes)"
                    " VALUES (?,?,?,?,?,?,?,?,?)",
                    (oid, cid, role, val, None, method, conf, eid, note + "｜" + PROV))

    from collections import Counter
    print("=== 计划写入 %d 行 ===" % len(plan))
    for t, n in sorted(Counter(p[0] for p in plan).items()):
        print("  %-30s %d" % (t, n))
    for t, k, _ in plan:
        print("    + %-30s %s" % (t, k))

    if verify_only:
        print("verify: %s" % ("PASS（全部已存在）" if not plan else "FAIL（仍有 %d 行待写入）" % len(plan)))
        conn.close()
        return 0 if not plan else 1

    if dry:
        print("--dry-run：未写入。")
        conn.close()
        return 0

    for _t, _k, fn in plan:
        fn()
    conn.commit()
    print("=== 写入完成 ===")
    for t in ("annual_reviews", "campaigns", "sources", "evidences", "events",
              "campaign_themes", "campaign_evidences", "campaign_events",
              "campaign_securities", "campaign_phases", "campaign_date_observations"):
        print("  %-30s %d" % (t, cur.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]))
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
