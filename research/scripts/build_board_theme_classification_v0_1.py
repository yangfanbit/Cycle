#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_board_theme_classification_v0_1.py —— CMTR 板块名全量分类清单（v0_1）。

背景：
  `build_theme_window_row_confidence_v0_1.py` 用 CMTR v1（`theme_taxonomy.py`）从
  `pattern_discovery_v0_15.json#patterns[]` 的 353 个去重板块名里只精确解析了 13 个，
  其余 340 个全部 `UNRESOLVED_NAME`，导致月份轴 37 个主题窗口只有 7 个能拿到行级数据。

本脚本只做一件事（不映射、不改任何既有产物）：
  为 340 个未解析板块名逐条给出研究判断：
    EXACT        名称可直接对应现有 DB 主题词（无歧义）→ 可进入 CMTR v2 映射表
    NEEDS_REVIEW 语义上可能属于某主题，但需要研究判断 → 不映射，保持 UNKNOWN
    EXCLUDE      不该归（已停用 / 非行业板块 / 概念篮子 / 跨行业综合 / 名称过泛 /
                 现有 13 个宏观主题无对应方向）→ 不映射，保持 UNKNOWN

硬约束（与 docs/DESIGN_THEME_WINDOW_ROW_CONFIDENCE_v0_1.md §3 一致）：
  - 不做名称模糊匹配（编辑距离 / 包含关系算法 / 同义词自动猜配）；分类是逐条人工研究判断，
    每条 basis 必须写明依据（主题词表里的哪个已有词 / 板块全名 / 为何歧义）。
  - 不把宏观主题硬套到板块指数；`NEEDS_REVIEW` 不等于已确认；`EXCLUDE` 绝不映射。
  - 已发布产物只读；本脚本只写：
      research/derived/board_theme_classification/board_theme_classification_v0_1.json
      docs/BOARD_THEME_CLASSIFICATION_v0_1.md
  - 两处输出均为 UTF-8 无 BOM + LF + 结尾换行，无时间戳 / 机器名 / 绝对路径。

用法：
  python research/scripts/build_board_theme_classification_v0_1.py --write
  python research/scripts/build_board_theme_classification_v0_1.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sqlite3
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))

import theme_taxonomy  # noqa: E402

ARTIFACT_ID = "board_theme_classification"
LABEL = "v0_1"
SCHEMA = "threec-board-theme-classification-v0_1"

PATTERN_REL = "research/current/pattern_discovery_v0_15.json"
DB_REL = "research/database/cycle_research.db"
DERIVED_REL = "research/derived/board_theme_classification/board_theme_classification_v0_1.json"
DOC_REL = "docs/BOARD_THEME_CLASSIFICATION_v0_1.md"

DECISIONS = ("EXACT", "NEEDS_REVIEW", "EXCLUDE")
_DECISION_KEY = {"E": "EXACT", "R": "NEEDS_REVIEW", "X": "EXCLUDE"}

PROHIBITIONS = [
    "禁止按名称模糊匹配（编辑距离 / 包含关系算法 / 同义词 / 拼音 / LLM 猜配）；"
    "本清单是逐条人工判断，不是字符串相似度函数。",
    "禁止把宏观主题硬套板块指数：现有 13 个宏观主题没有对应方向的板块一律 EXCLUDE。",
    "禁止把 NEEDS_REVIEW 当成已确认：NEEDS_REVIEW / EXCLUDE 都不进入 CMTR v2 映射表。",
    "禁止为了覆盖率把 EXCLUDE 也映射上。",
    "禁止把宏观主题硬套某个板块指数、用板块行情替代主题机制结果。",
    "禁止事后追认映射破坏 Point-in-Time / Temporal Firewall。",
    "禁止用代表股 / 成分股涨幅或板块指数收益替代映射证据。",
]

# ---------------------------------------------------------------------------
# 340 条分类表（逐条人工判断；格式：板块名|决定|目标宏观主题ID|匹配到的 DB theme 节点|依据）
# 目标宏观主题 ID 为空 = 不映射；EXACT 必须带目标宏观根与匹配节点；NEEDS_REVIEW 必须带建议目标。
# ---------------------------------------------------------------------------
TABLE = r"""
3D打印|R|TH-HIEQ||增材制造/3D打印属高端装备与专用设备方向；主题词表无「3D打印/增材制造」节点，需研究判断。
5G概念|E|TH-COMM|TH-COMM-5G|主题词表已有『5G网络建设/通信设备』(TH-COMM-5G)；板块全名『5G概念』直接对应其 5G 网络建设概念篮子。
BC电池|R|TH-POWER||BC 电池为光伏电池技术路线；主题词表只有『光伏/新能源发电设备』(TH-POWER-PV)，无电池技术路线节点。
CRO概念|R|TH-PHARMA||主题词表已有『CXO(研发外包)』(TH-PHARMA-CXO)；CRO 是其子集，是否等同需研究判断。
CXO概念|E|TH-PHARMA|TH-PHARMA-CXO|主题词表已有『CXO(研发外包)』(TH-PHARMA-CXO)；板块全名『CXO概念』直接对应。
HIT电池|R|TH-POWER||异质结(HJT)光伏电池技术路线；主题词表只有『光伏/新能源发电设备』(TH-POWER-PV)。
IT服务|X|||现有 13 个宏观主题无「计算机/软件/IT 服务」方向；硬套信息通信会混淆通信设备与软件服务机制。
QFII重仓|X|||机构持仓属性概念篮子，不是行业/产业机制。
ST板块|X|||交易风险警示板块，不是行业/产业机制。
TOPCon|R|TH-POWER||TOPCon 光伏电池技术路线；主题词表只有『光伏/新能源发电设备』(TH-POWER-PV)。
三板精选|X|||新三板精选层交易板块，已停用/非行业板块。
三沙概念|X|||地域概念，不是行业/产业机制。
上海本地|X|||地域概念，不是行业/产业机制。
上海自贸|X|||区域自贸政策概念，不是行业/产业机制。
专业工程|X|||名称过泛：建筑专业工程横跨多个下游，不是单一产业机制。
专业连锁|R|TH-CONSUMER||商贸零售/专业连锁属消费零售方向；主题词表无对应节点。
专用设备|X|||名称过泛：专用设备覆盖多个彼此无关的下游，不是单一产业机制。
专精特新|X|||资质/政策标签概念，跨行业。
业绩预升|X|||业绩预告事件概念，不是行业/产业机制。
业绩预降|X|||业绩预告事件概念，不是行业/产业机制。
东亚自贸|X|||区域自贸政策概念，不是行业/产业机制。
中药|R|TH-PHARMA||主题词表已有『中医药』(TH-PHARMA-TCM)；板块全名『中药』与主题词用词不同（中药 vs 中医药），是否等同需研究确认。
乡村振兴|X|||政策主题概念，跨行业。
互联网电商|R|TH-CONSUMER||电商零售属消费方向；主题词表无对应节点。
互联金融|R|TH-FIN||互联网金融跨金融与信息技术；需研究判断是否纳入金融主题。
京津冀|X|||区域概念，不是行业/产业机制。
人工景点|R|TH-CONSUMER||旅游/社会服务子行业；主题词表『社会服务』(TH-CONSUMER-SERVICE) 未直接命名。
仪器仪表|R|TH-HIEQ||仪器仪表属高端装备/专用设备方向；主题词表无对应节点。
仿制药|R|TH-PHARMA||化学制药/仿制药属医药健康；主题词表无对应节点。
低碳经济|X|||跨行业政策概念，不是单一产业机制。
体育概念|R|TH-CONSUMER||体育产业属消费/社会服务方向；主题词表无对应节点。
保险|R|TH-FIN||保险为『非银金融』(TH-FIN-NONBANK) 子行业；主题词表未单列保险，粒度需研究确认。
保险重仓|X|||机构持仓概念，不是行业/产业机制。
信息安全|X|||现有宏观主题无计算机/网络安全方向；硬套信息通信会混淆机制。
信托重仓|X|||机构持仓概念，不是行业/产业机制。
元件|R|TH-ELEC||元件属电子行业子板块（被动元件）；主题词表无「元件」节点。
充电桩|R|TH-AUTO||充电桩为新能源汽车产业链配套；主题词表无节点，且跨汽车与电力设备。
光伏|E|TH-POWER|TH-POWER-PV|主题词表『光伏/新能源发电设备』(TH-POWER-PV) 含「光伏」；板块全名『光伏』直接对应。
光伏概念|E|TH-POWER|TH-POWER-PV|主题词表『光伏/新能源发电设备』(TH-POWER-PV) 含「光伏」；『光伏概念』为其概念篮子（「概念」为通用后缀）。
光伏设备|E|TH-POWER|TH-POWER-PV|主题词表『光伏/新能源发电设备』(TH-POWER-PV)；行业板块『光伏设备』直接对应其光伏设备方向。
光学光电子|R|TH-ELEC||电子行业子板块（面板/显示、光学）；主题词『面板/显示』(TH-ELEC-PANEL) 不等于整个光学光电子，需判断。
免疫治疗|R|TH-PHARMA||生物医药治疗概念；主题词表无对应节点。
公交|X|||现有 13 个宏观主题无「交通运输」方向。
公路铁路运输|X|||现有 13 个宏观主题无「交通运输」方向。
其他农产品加工|X|||名称含「其他」兜底桶（research/current/board_semantics_v0_1.json 规则），不是单一产业机制。
其他化学制品|X|||名称含「其他」兜底桶，不是单一产业机制。
其他化学原料|X|||名称含「其他」兜底桶，不是单一产业机制。
其他塑料制品|X|||名称含「其他」兜底桶，不是单一产业机制。
其他小金属|X|||名称含「其他」兜底桶，不是单一产业机制。
其他建材|X|||名称含「其他」兜底桶，不是单一产业机制。
其他橡胶制品|X|||名称含「其他」兜底桶，不是单一产业机制。
其他电子|X|||名称含「其他」兜底桶，不是单一产业机制。
其他电源设备|X|||名称含「其他」兜底桶，不是单一产业机制。
其他社会服务|X|||名称含「其他」兜底桶，不是单一产业机制。
其他种植业|X|||名称含「其他」兜底桶，不是单一产业机制。
其他纤维|X|||名称含「其他」兜底桶，不是单一产业机制。
其他通用设备|X|||名称含「其他」兜底桶，不是单一产业机制。
其他金属新材料|X|||名称含「其他」兜底桶，不是单一产业机制。
养殖业|R|TH-CONSUMER||养殖业属农林牧渔(TH-CONSUMER-AGRI) 子行业；主题词未直接命名该板块。
内贸规划|X|||政策规划概念，不是行业/产业机制。
军工航天|R|TH-DEFENSE||军工航天概念篮子横跨航天装备/航空装备/军工电子；主题词未直接对应这个概念篮子。
军工装备|R|TH-DEFENSE||军工装备指向国防军工方向；主题词『国防军工』(TH-DEFENSE) 用词不同，需确认粒度。
军民融合|X|||政策/资质概念，跨行业。
农业综合|X|||名称含「综合」兜底桶（board_semantics 规则）。
农产品加工|R|TH-CONSUMER||农产品加工属农林牧渔/食品加工方向；主题词表无对应节点。
农化制品|E|TH-RES|TH-RES-AGRI|主题词表已有『农化』(TH-RES-AGRI)；行业板块『农化制品』直接对应农化制品行业。
农药|R|TH-RES||农药属『农化』(TH-RES-AGRI) 子行业；主题词未直接等于板块名。
准ST股|X|||风险警示/交易属性概念，不是行业/产业机制。
出口退税|X|||政策/税务概念，不是行业/产业机制。
出版|R|TH-MEDIA||出版属文化传媒方向；主题词『文化传媒』(TH-MEDIA) 未直接命名。
分拆上市|X|||资本事件概念，不是行业/产业机制。
制冷空调设备|R|TH-HIEQ||制冷空调设备属通用机械/专用设备方向；主题词表无节点，也可能属家用电器，需判断。
券商重仓|X|||机构持仓概念，不是行业/产业机制。
前海概念|X|||地域概念，不是行业/产业机制。
动物保健|R|TH-CONSUMER||动物保健属农林牧渔（兽药/动物疫苗）；主题词表无节点。
包装印刷|X|||现有 13 个宏观主题无「轻工制造/包装印刷」方向。
化学制品|R|TH-RES||基础化工(TH-RES-CHEM) 子行业（化学制品）；主题词未直接命名该板块。
化学制药|R|TH-PHARMA||化学制药属医药健康；主题词表无对应节点。
化学原料|R|TH-RES||基础化工(TH-RES-CHEM) 子行业（化学原料）；主题词未直接命名该板块。
化学纤维|R|TH-RES||基础化工/化纤子行业；主题词表无对应节点。
医疗器械|R|TH-PHARMA||医疗器械属医药健康；主题词表无对应节点。
医疗服务|R|TH-PHARMA||医疗服务属医药健康；主题词表无对应节点。
医疗设备|R|TH-PHARMA||医疗设备属医药健康；主题词表无对应节点。
医药商业|R|TH-PHARMA||医药商业属医药健康；主题词表无对应节点。
医药流通|R|TH-PHARMA||医药流通属医药健康；主题词表无对应节点。
华为概念|X|||单一公司跨行业产业链概念篮子（通信/电子/计算机/汽车），无单一宏观主题。
华为汽车|R|TH-AUTO||华为汽车概念篮子；F7 已知 taxonomy 缺口（RC-2023-HUAWEI 题材「华为汽车」不在 DB themes）。
华为海思|R|TH-ELEC||华为海思芯片产业链概念，跨半导体/通信；单一公司产业链需研究判断。
华为鸿蒙|X|||单一生态概念，跨软件/电子且无计算机宏观主题。
博彩概念|X|||跨行业/政策概念，不是行业/产业机制。
卫星导航|R|TH-DEFENSE||卫星导航（北斗）跨国防军工与信息通信；主题词表无对应节点。
厨卫电器|R|TH-CONSUMER||厨卫电器属家用电器(TH-CONSUMER-APPLIANCE) 子行业；主题词未直接命名该板块。
参股金融|X|||属性概念（参股金融），不是行业/产业机制。
含B股|X|||交易属性概念，不是行业/产业机制。
含H股|X|||交易属性概念，不是行业/产业机制。
商业物业经营|R|TH-REALESTATE||商业地产/物业经营属房地产方向；主题词表无对应节点。
啤酒|R|TH-CONSUMER||啤酒属食品饮料(TH-CONSUMER-FOOD) 子行业；主题词未直接命名该板块。
固废处理|X|||现有 13 个宏观主题无「环保」方向。
固态电池|R|TH-AUTO||固态电池为电池技术路线；主题词『新能源汽车/电池』(TH-NEV) 未直接命名该技术路线。
国产软件|X|||现有宏观主题无计算机/软件方向。
国企改革|X|||政策/改革概念，跨行业。
图们江|X|||区域概念，不是行业/产业机制。
土地流转|X|||政策概念，不是行业/产业机制。
地热能|R|TH-POWER||地热发电属新能源发电方向；主题词表无地热节点。
地面兵装|R|TH-DEFENSE||地面兵装属国防军工子行业；主题词『国防军工』(TH-DEFENSE) 未直接命名该板块。
垃圾分类|X|||政策/环保概念，不是行业/产业机制。
基因概念|R|TH-PHARMA||基因/生物医药概念；主题词表无节点。
基因测序|R|TH-PHARMA||基因测序属医药健康方向；主题词表无节点。
基础建设|X|||现有宏观主题无「建筑/基建」方向（房地产宏观只含房地产开发与建筑材料）。
基金重仓|X|||机构持仓概念，不是行业/产业机制。
塑料制品|R|TH-RES||基础化工(TH-RES-CHEM) 子行业（塑料制品）；主题词未直接命名该板块。
复合肥|R|TH-RES||复合肥属农化(TH-RES-AGRI) 子行业；主题词未直接命名该板块。
外资背景|X|||股东背景属性概念，不是行业/产业机制。
多元金融|R|TH-FIN||多元金融属金融方向；主题词『非银金融』(TH-FIN-NONBANK) 相近但不等同。
大飞机|R|TH-DEFENSE||大飞机概念横跨航空装备/军工/民航产业链；主题词『航空装备』(TH-DEFENSE-AIR) 不等同。
天津自贸|X|||区域自贸政策概念，不是行业/产业机制。
央企50|X|||指数成份概念（央企50），不是行业/产业机制。
奢侈品|R|TH-CONSUMER||奢侈品消费概念；主题词表无对应节点。
婴童概念|R|TH-CONSUMER||婴童消费概念；主题词表无对应节点。
安防服务|X|||跨电子与软件，现有宏观主题无对应方向。
家居用品|R|TH-CONSUMER||家居用品属轻工/家居消费；主题词表无对应节点。
宽带提速|R|TH-COMM||宽带网络建设与通信服务概念；主题词『5G网络建设/通信设备』不等同。
小家电|R|TH-CONSUMER||小家电属家用电器(TH-CONSUMER-APPLIANCE) 子行业；主题词未直接命名该板块。
小米概念|X|||单一公司跨行业产业链概念篮子（消费电子/智能硬件/汽车），无单一宏观主题。
小金属|R|TH-RES||小金属属有色金属(TH-RES-METAL) 子行业；主题词未直接命名该板块。
工业金属|R|TH-RES||工业金属属有色金属(TH-RES-METAL) 子行业；主题词未直接命名该板块。
广告营销|R|TH-MEDIA||广告营销属文化传媒方向；主题词未直接命名该板块。
建筑节能|X|||跨行业政策/技术概念（建筑/材料/环保），无单一宏观主题。
建筑装饰|X|||现有宏观主题无「建筑/装饰」方向（房地产宏观只含房地产开发与建筑材料）。
影视院线|R|TH-MEDIA||影视院线属文化传媒(TH-MEDIA) 子行业；主题词未直接命名该板块。
循环经济|X|||跨行业政策概念，不是单一产业机制。
恒大概念|X|||单一公司/事件概念，不是行业/产业机制。
成渝特区|X|||区域概念，不是行业/产业机制。
房屋建设|X|||现有宏观主题无「建筑」方向。
抗癌|R|TH-PHARMA||抗癌药/肿瘤治疗概念；主题词表无对应节点。
振兴沈阳|X|||区域概念，不是行业/产业机制。
摘帽概念|X|||交易状态事件概念，不是行业/产业机制。
改性塑料|R|TH-RES||基础化工(TH-RES-CHEM) 子行业（改性塑料）；主题词未直接命名该板块。
教育|R|TH-CONSUMER||教育属社会服务/消费方向；主题词表无对应节点。
整体上市|X|||资本事件概念，不是行业/产业机制。
文化振兴|R|TH-MEDIA||文化产业政策规划概念；与主题词『文化传媒』(TH-MEDIA) 相关但非行业板块。
新能源|X|||跨行业综合概念篮子（覆盖光伏、风电、电池、新能源车多个宏观主题），无法归单一宏观主题。
新能源发电|R|TH-POWER-OP||新能源发电（运营端）与『绿电 / 新能源运营商』(TH-POWER-OP-GREEN) 相近；主题词未直接命名该板块。
旅游及酒店|R|TH-CONSUMER||旅游及酒店属社会服务方向；主题词表无对应节点。
旅游综合|R|TH-CONSUMER||旅游综合属社会服务方向；主题词表无对应节点。
无机盐|R|TH-RES||基础化工(TH-RES-CHEM) 子行业（无机盐）；主题词未直接命名该板块。
无线耳机|R|TH-ELEC||无线耳机属消费电子概念；主题词表无对应节点。
日韩贸易|X|||区域/贸易政策概念，不是行业/产业机制。
普钢|R|TH-RES||普钢属钢铁子行业；现有宏观主题无钢铁节点，最接近资源需研究判断。
智能家居|R|TH-CONSUMER||智能家居属消费/家电智能化概念；主题词表无对应节点。
智能机器|R|TH-HIEQ||智能机器（机器人）概念；主题词『机器人』(TH-HIEQ-ROBOT) 用词不同，需判断是否等同。
智能电网|R|TH-POWER||智能电网属电网/输变电设备方向；主题词『电网/输变电设备』(TH-POWER-GRID) 不等同于智能化概念。
智能穿戴|R|TH-ELEC||智能穿戴属消费电子概念；主题词表无对应节点。
服装家纺|R|TH-CONSUMER||服装家纺属消费方向；主题词表无对应节点。
朝鲜改革|X|||区域/政策概念，不是行业/产业机制。
未股改|X|||股权分置改革历史状态概念（已停用），不是行业/产业机制。
本月解禁|X|||限售解禁事件概念，不是行业/产业机制。
机器人概念|E|TH-HIEQ|TH-HIEQ-ROBOT|主题词表已有『机器人』(TH-HIEQ-ROBOT)；板块全名『机器人概念』即其概念篮子（「概念」为通用后缀）。
机场|X|||现有 13 个宏观主题无「交通运输」方向。
机场航运|X|||现有 13 个宏观主题无「交通运输」方向。
机床工具|R|TH-HIEQ||机床工具属高端装备/通用设备方向；主题词表无对应节点。
林业|R|TH-CONSUMER||林业属农林牧渔(TH-CONSUMER-AGRI) 子行业；主题词未直接命名该板块。
果蔬加工|R|TH-CONSUMER||果蔬加工属农林牧渔/食品加工方向；主题词表无对应节点。
核污防治|X|||事件/环保概念，不是行业/产业机制。
核电核能|R|TH-POWER||核电跨电力设备与电力运营端；主题词表无核电节点，需判断归属。
橡胶制品|R|TH-RES||基础化工(TH-RES-CHEM) 子行业（橡胶制品）；主题词未直接命名该板块。
武汉规划|X|||区域概念，不是行业/产业机制。
民爆用品|R|TH-RES||民爆用品属基础化工子行业；主题词表无对应节点。
民营医院|R|TH-PHARMA||民营医院属医疗服务；主题词表无对应节点。
民营银行|R|TH-FIN||民营银行属银行(TH-FIN-BANK) 子行业；主题词未直接命名该板块。
氟化工|R|TH-RES||氟化工属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。
氢能源|X|||跨行业综合概念（化工/电力设备/汽车），无单一宏观主题。
氨纶|R|TH-RES||氨纶属化学纤维子行业；主题词表无对应节点。
氮肥|R|TH-RES||氮肥属农化(TH-RES-AGRI) 子行业；主题词未直接命名该板块。
氯碱|R|TH-RES||氯碱属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。
水产养殖|R|TH-CONSUMER||水产养殖属农林牧渔(TH-CONSUMER-AGRI) 子行业；主题词未直接命名该板块。
水产品|R|TH-CONSUMER||水产品属农林牧渔/食品方向；主题词表无对应节点。
水利建设|X|||现有宏观主题无「建筑/水利」方向。
水域改革|X|||政策概念，不是行业/产业机制。
水泥|R|TH-REALESTATE||水泥属建筑材料(TH-REALESTATE-MATERIAL) 子行业；主题词未直接命名该板块。
污水处理|X|||现有 13 个宏观主题无「环保」方向。
汽车整车|E|TH-AUTO|TH-AUTO|主题词表已有『汽车』(TH-AUTO)；行业板块『汽车整车』为汽车行业核心整车板块，直接对应主题词「汽车」。
汽车服务|R|TH-AUTO||汽车服务/经销商属汽车产业链服务端；主题词『汽车』(TH-AUTO) 未直接命名，粒度需判断。
汽车服务及其他|X|||名称含「及其他」兜底桶（board_semantics 规则）。
汽车电子|R|TH-AUTO||汽车电子跨汽车与电子；主题词表无对应节点，归属需研究判断。
汽车零部件|R|TH-AUTO||汽车零部件属汽车产业链子行业；主题词『汽车』(TH-AUTO) 未直接命名，粒度需判断。
油品石化贸易|R|TH-RES||石油石化贸易属能源资源方向；现有宏观主题『资源』(TH-RES) 未单列石油石化，需判断。
油服工程|R|TH-RES||油服工程属油气产业链；现有宏观主题无石油天然气节点，最接近资源需判断。
油气开采|R|TH-RES||油气开采属能源资源方向；主题词『资源』(TH-RES) 含煤炭等资源但未单列石油天然气。
油气开采及服务|R|TH-RES||油气开采及服务属能源资源方向；主题词表无石油天然气节点。
油气改革|X|||政策/改革概念，不是行业/产业机制。
沿海发展|X|||区域概念，不是行业/产业机制。
海上丝路|X|||区域/政策概念，不是行业/产业机制。
海南自贸|X|||区域自贸政策概念，不是行业/产业机制。
海峡西岸|X|||区域概念，不是行业/产业机制。
海工装备|R|TH-HIEQ||海洋工程装备属高端装备/船舶方向；主题词『船舶制造』(TH-DEFENSE-SHIP) 不等同。
海水淡化|X|||现有宏观主题无「环保/水务」方向。
海洋捕捞|R|TH-CONSUMER||海洋捕捞属农林牧渔（渔业）子行业；主题词未直接命名该板块。
涂料油墨|R|TH-RES||涂料油墨属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。
消费电子|R|TH-ELEC||消费电子属电子行业子板块；主题词表无对应节点。
涉矿概念|X|||属性概念（涉矿），不是行业/产业机制。
涤纶|R|TH-RES||涤纶属化学纤维子行业；主题词表无对应节点。
深圳本地|X|||地域概念，不是行业/产业机制。
港口|X|||现有 13 个宏观主题无「交通运输」方向。
港口航运|X|||现有 13 个宏观主题无「交通运输」方向。
游戏|R|TH-MEDIA||游戏属文化传媒(TH-MEDIA) 方向；主题词未直接命名该板块。
炭黑|R|TH-RES||炭黑属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。
热力|R|TH-POWER-OP||热力属电力/公用事业运营端；主题词『电力（运营端）』(TH-POWER-OP) 不等同于热力。
焦炭加工|R|TH-RES||焦炭加工属煤炭(TH-RES-COAL) 子行业；主题词未直接命名该板块。
煤炭开采|E|TH-RES|TH-RES-COAL|主题词表已有『煤炭』(TH-RES-COAL)；行业板块『煤炭开采』直接对应煤炭开采环节。
煤炭开采加工|E|TH-RES|TH-RES-COAL|主题词表已有『煤炭』(TH-RES-COAL)；行业板块『煤炭开采加工』直接对应煤炭行业。
燃气|X|||现有宏观主题无燃气/公用事业方向（『电力（运营端）』机制限定为电力）。
物流|X|||现有 13 个宏观主题无「交通运输/物流」方向。
物联网|X|||跨行业概念（通信/电子/计算机），无单一宏观主题。
特斯拉|E|TH-AUTO|TH-TESLA-CHAIN|主题词表已有『特斯拉产业链』(TH-TESLA-CHAIN，隶属 TH-NEV→TH-AUTO)；板块全名『特斯拉』即特斯拉产业链概念篮子。
特钢|R|TH-RES||特钢属钢铁子行业；现有宏观主题无钢铁节点，最接近资源需研究判断。
猪肉|R|TH-CONSUMER||猪肉属农林牧渔/养殖概念；主题词表无对应节点。
环保设备|X|||现有 13 个宏观主题无「环保」方向。
环境治理|X|||现有 13 个宏观主题无「环保」方向。
玻璃玻纤|R|TH-REALESTATE||玻璃玻纤属建筑材料(TH-REALESTATE-MATERIAL) 子行业；主题词未直接命名该板块。
生态农业|R|TH-CONSUMER||生态农业属农林牧渔概念；主题词表无对应节点。
生物制品|R|TH-PHARMA||生物制品属医药健康；主题词表无对应节点。
生物燃料|X|||跨行业概念（化工/农业/能源），无单一宏观主题。
生物疫苗|R|TH-PHARMA||疫苗属医药健康方向；主题词『流感疫苗』(TH-PHARMA-FLU) 仅为细分。
生物育种|R|TH-CONSUMER||生物育种属农林牧渔（种业）方向；主题词表无对应节点。
甲型流感|R|TH-PHARMA||甲型流感防治概念与主题词『流感疫苗』(TH-PHARMA-FLU) 相近但不等同（疾病/防治 vs 疫苗）。
电力|E|TH-POWER-OP|TH-POWER-OP|主题词表已有『电力（运营端）』(TH-POWER-OP)；同花顺行业板块『电力』为发电运营企业（非电力设备制造），直接对应运营端。
电商概念|R|TH-CONSUMER||电商消费概念属消费方向；主题词表无对应节点。
电子化学品|R|TH-ELEC||电子化学品跨电子材料/基础化工；主题词表仅有『半导体材料』(TH-ELEC-SEMI-MAT) 等更窄节点。
电子支付|R|TH-FIN||电子支付跨金融与信息技术；主题词表无对应节点，需判断是否纳入金融主题。
电机|R|TH-POWER||电机属电力设备(TH-POWER) 子行业；主题词未直接命名该板块。
电池|E|TH-AUTO|TH-NEV|主题词表『新能源汽车/电池』(TH-NEV，隶属 TH-AUTO) 含斜杠词「电池」；板块全名『电池』直接对应。
电网设备|E|TH-POWER|TH-POWER-GRID|主题词表『电网/输变电设备』(TH-POWER-GRID)；行业板块『电网设备』直接对应该电网/输变电设备方向。
电视广播|R|TH-MEDIA||电视广播属文化传媒(TH-MEDIA) 子行业；主题词未直接命名该板块。
电解液|R|TH-AUTO||电解液属电池材料（新能源汽车/电池产业链）；主题词表无对应节点。
白色家电|R|TH-CONSUMER||白色家电属家用电器(TH-CONSUMER-APPLIANCE) 子行业；主题词未直接命名该板块。
白酒|R|TH-CONSUMER||白酒属食品饮料(TH-CONSUMER-FOOD) 子行业；主题词未直接命名该板块。
白酒概念|R|TH-CONSUMER||白酒概念属食品饮料(TH-CONSUMER-FOOD) 方向；主题词未直接命名该板块。
百度概念|X|||单一公司跨行业产业链概念（AI/自动驾驶等），无单一宏观主题。
百货零售|R|TH-CONSUMER||百货零售属商贸零售/消费方向；主题词表无对应节点。
皖江区域|X|||区域概念，不是行业/产业机制。
盐湖提锂|R|TH-RES||盐湖提锂属锂资源提取，跨资源与电池产业链；主题词表无对应节点。
石墨烯|X|||跨行业新材料概念（化工/电子/能源），无单一宏观主题。
石油加工|R|TH-RES||石油加工属能源资源方向；现有宏观主题『资源』(TH-RES) 未单列石油炼化。
石油加工贸易|R|TH-RES||石油加工贸易属能源资源方向；主题词表无石油石化节点。
碳中和|X|||跨行业政策概念，不是行业/产业机制。
碳交易|X|||政策/交易机制概念，不是行业/产业机制。
碳纤维|R|TH-RES||碳纤维属新材料/化工方向；现有宏观主题无对应节点，最接近资源需研究判断。
磁性材料|R|TH-RES||磁性材料跨金属新材料与电子；主题词表无对应节点。
磨具磨料|R|TH-HIEQ||磨具磨料属通用/专用设备方向；主题词表无对应节点。
磷肥及磷化工|R|TH-RES||磷肥及磷化工属农化/基础化工方向；主题词『农化』(TH-RES-AGRI) 相近但不等同。
社保重仓|X|||机构持仓概念，不是行业/产业机制。
种子生产|R|TH-CONSUMER||种子生产属农林牧渔（种业）方向；主题词表无对应节点。
种植业与林业|R|TH-CONSUMER||种植业与林业属农林牧渔(TH-CONSUMER-AGRI) 子行业；主题词未直接命名该板块。
稀缺资源|R|TH-RES||稀缺资源是跨资源子行业概念篮子；需研究判断是否可代表『资源』(TH-RES) 宏观主题。
空气治理|X|||现有 13 个宏观主题无「环保」方向。
管材|R|TH-REALESTATE||管材属建筑材料(TH-REALESTATE-MATERIAL) 子行业；主题词未直接命名该板块。
粘胶|R|TH-RES||粘胶属化学纤维子行业；主题词表无对应节点。
粮油加工|R|TH-CONSUMER||粮油加工属农林牧渔/食品加工方向；主题词表无对应节点。
粮食种植|R|TH-CONSUMER||粮食种植属农林牧渔（种植业）方向；主题词表无对应节点。
纯碱|R|TH-RES||纯碱属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。
纺织制造|R|TH-CONSUMER||纺织制造属纺织服装/消费方向；主题词表无对应节点。
纺织化学用品|R|TH-RES||纺织化学用品属基础化工子行业；主题词表无对应节点。
纺织服装设备|R|TH-HIEQ||纺织服装设备属专用设备/高端装备方向；主题词表无对应节点。
维生素|R|TH-PHARMA||维生素跨医药与化工（原料药/饲料添加剂）；主题词表无对应节点，归属需判断。
综合|X|||名称「综合」兜底桶（board_semantics 规则），不是单一产业机制。
绿色照明|R|TH-ELEC||绿色照明（LED 照明）属电子/光电子方向；主题词表无对应节点。
网络游戏|R|TH-MEDIA||网络游戏属文化传媒(TH-MEDIA) 方向；主题词未直接命名该板块。
美容护理|R|TH-CONSUMER||美容护理属消费方向；主题词表无对应节点。
耐火材料|R|TH-REALESTATE||耐火材料属建筑材料(TH-REALESTATE-MATERIAL) 子行业；主题词未直接命名该板块。
聚氨酯|R|TH-RES||聚氨酯属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。
股期概念|X|||股指期货相关交易属性概念，不是行业/产业机制。
股权激励|X|||公司事件概念，不是行业/产业机制。
能源金属|R|TH-RES||能源金属属有色金属子行业（锂钴稀土等）；主题词『有色金属』/『稀有金属/稀土』相近但不等同。
自动化设备|R|TH-HIEQ||自动化设备属高端装备方向；主题词『工业自动化』(TH-HIEQ-AUTOMATION) 用词不同，需判断。
自然景点|R|TH-CONSUMER||自然景点属社会服务/旅游方向；主题词表无对应节点。
自贸区|X|||区域自贸政策概念，不是行业/产业机制。
航海装备|R|TH-DEFENSE||航海装备（船舶/海工）属国防军工船舶方向；主题词『船舶制造』(TH-DEFENSE-SHIP) 用词不同。
航空运输|X|||现有 13 个宏观主题无「交通运输」方向。
航运|X|||现有 13 个宏观主题无「交通运输」方向。
节能环保|X|||跨行业/环保政策概念，现有宏观主题无环保方向。
苹果概念|X|||单一公司产业链概念（跨电子/消费电子），无单一宏观主题。
草甘膦|R|TH-RES||草甘膦属农药/农化(TH-RES-AGRI) 子行业；主题词未直接命名该板块。
融资融券|X|||交易机制/属性概念，不是行业/产业机制。
装饰园林|X|||现有宏观主题无「建筑/装饰」方向。
触摸屏|R|TH-ELEC||触摸屏属消费电子/面板概念；主题词『面板/显示』(TH-ELEC-PANEL) 不等同。
计算机设备|X|||现有宏观主题无计算机方向。
证券|R|TH-FIN||证券属『非银金融』(TH-FIN-NONBANK) 子行业；主题词未单列证券，粒度需研究确认。
贸易|X|||现有宏观主题无进出口/商贸方向（不硬套消费）。
资产注入|X|||资本事件概念，不是行业/产业机制。
赛马概念|X|||主题/区域概念（赛马），跨行业。
超大盘|X|||市值风格/指数概念，不是行业/产业机制。
超导概念|X|||跨行业概念（材料/电力/医疗），无单一宏观主题。
超级细菌|R|TH-PHARMA||超级细菌/抗生素概念属医药健康方向；主题词表无对应节点。
轨交设备|R|TH-HIEQ||轨交设备与主题词『轨道交通装备』(TH-HIEQ-RAIL) 用词不同（简称/装备 vs 设备），需确认是否等同。
软件开发|X|||现有宏观主题无计算机/软件方向。
迪士尼|X|||单一公司/主题概念，不是行业/产业机制。
送转潜力|X|||财务事件概念，不是行业/产业机制。
通信服务|R|TH-COMM||通信服务属信息通信(TH-COMM) 子行业；主题词未直接命名该板块（服务 vs 设备）。
通信设备|E|TH-COMM|TH-COMM-5G|主题词表『5G网络建设/通信设备』(TH-COMM-5G) 含斜杠词「通信设备」；行业板块『通信设备』直接对应。
通用设备|X|||名称过泛：通用设备覆盖多个彼此无关的下游，不是单一产业机制。
造纸|X|||现有 13 个宏观主题无「轻工制造/造纸」方向。
酒店|R|TH-CONSUMER||酒店属社会服务/旅游方向；主题词表无对应节点。
重组概念|X|||资本事件概念，不是行业/产业机制。
金属制品|R|TH-HIEQ||金属制品属机械/金属制品方向；主题词表无对应节点。
金属新材料|R|TH-RES||金属新材料属有色金属子行业；主题词『有色金属』相近但不等同。
金融参股|X|||属性概念（参股金融），不是行业/产业机制。
金融改革|X|||政策/改革概念，不是行业/产业机制。
钒电池|R|TH-AUTO||钒电池主要面向储能；主题词『新能源汽车/电池』(TH-NEV) 机制为车用电池，需判断是否纳入。
钙钛矿|R|TH-POWER||钙钛矿为光伏电池技术路线；主题词表只有『光伏/新能源发电设备』(TH-POWER-PV)。
钠电池|R|TH-AUTO||钠电池为电池技术路线；主题词『新能源汽车/电池』(TH-NEV) 未直接命名该技术路线。
钢铁|R|TH-RES||钢铁属资源/材料方向；现有宏观主题无钢铁节点，最接近『资源』(TH-RES) 需研究判断。
钾肥|R|TH-RES||钾肥属农化(TH-RES-AGRI) 子行业；主题词未直接命名该板块。
铁路运输|X|||现有 13 个宏观主题无「交通运输」方向。
铅锌|R|TH-RES||铅锌属有色金属(TH-RES-METAL) 子行业；主题词未直接命名该板块。
铜|R|TH-RES||铜属有色金属(TH-RES-METAL) 子行业；主题词未直接命名该板块。
铝|R|TH-RES||铝属有色金属(TH-RES-METAL) 子行业；主题词未直接命名该板块。
锂电池|R|TH-AUTO||锂电池属电池产业链；主题词『新能源汽车/电池』(TH-NEV) 未直接命名该技术路线。
锂矿|R|TH-RES||锂矿属有色金属/稀有金属资源方向；主题词『稀有金属/稀土』相近但不等同。
长株潭|X|||区域概念，不是行业/产业机制。
陕甘宁|X|||区域概念，不是行业/产业机制。
雄安新区|X|||区域概念，不是行业/产业机制。
零售|R|TH-CONSUMER||零售属商贸零售/消费方向；主题词表无对应节点。
非金属材料|R|TH-REALESTATE||非金属材料属建筑材料(TH-REALESTATE-MATERIAL) 子行业；主题词未直接命名该板块。
页岩气|R|TH-RES||页岩气属油气资源；现有宏观主题『资源』(TH-RES) 未单列石油天然气。
风电|R|TH-POWER||风电概念篮子（含设备与运营）与主题词『风电设备』(TH-POWER-WIND) 范围不完全一致，需判断。
风能|R|TH-POWER||风能与主题词『风电设备』(TH-POWER-WIND) 用词不同（同义表述），需确认。
风能概念|R|TH-POWER||风能概念与主题词『风电设备』(TH-POWER-WIND) 用词不同，需确认。
食品加工制造|R|TH-CONSUMER||食品加工制造属食品饮料(TH-CONSUMER-FOOD) 子行业；主题词未直接命名该板块。
食品安全|R|TH-CONSUMER||食品安全属食品饮料/消费概念；主题词表无对应节点。
餐饮|R|TH-CONSUMER||餐饮属社会服务方向；主题词表无对应节点。
饮料制造|R|TH-CONSUMER||饮料制造属食品饮料(TH-CONSUMER-FOOD) 子行业；主题词未直接命名该板块。
高压快充|R|TH-AUTO||高压快充属新能源汽车充电技术概念；主题词表无对应节点。
高校背景|X|||股东背景属性概念，不是行业/产业机制。
高速公路|X|||现有 13 个宏观主题无「交通运输」方向。
鸡肉|R|TH-CONSUMER||鸡肉属农林牧渔/养殖概念；主题词表无对应节点。
鸿蒙概念|X|||单一生态概念，跨软件/电子且无计算机宏观主题。
黄河三角|X|||区域概念，不是行业/产业机制。
黄金概念|R|TH-RES||黄金概念与主题词『贵金属』(TH-RES-PRECIOUS) 不完全等同（黄金是贵金属子集），需判断。
黑色家电|R|TH-CONSUMER||黑色家电属家用电器(TH-CONSUMER-APPLIANCE) 子行业；主题词未直接命名该板块。
"""


def abs_path(rel: str) -> str:
    return os.path.join(ROOT, rel.replace("/", os.sep))


def read_json(rel: str):
    with io.open(abs_path(rel), encoding="utf-8") as fh:
        return json.load(fh)


def dump_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def write_lf(rel: str, text: str) -> None:
    path = abs_path(rel)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    data = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    if not data.endswith(b"\n"):
        data += b"\n"
    with open(path, "wb") as fh:
        fh.write(data)


def file_sha(rel: str) -> str:
    with open(abs_path(rel), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def load_taxonomy():
    db_abs = abs_path(DB_REL).replace("\\", "/")
    conn = sqlite3.connect("file:%s?mode=ro" % db_abs, uri=True)
    try:
        return theme_taxonomy.load(conn)
    finally:
        conn.close()


def parse_table():
    rows = {}
    for raw in TABLE.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|")
        if len(parts) != 5:
            raise SystemExit("FAIL: 分类表行格式非法：%r" % raw)
        board, code, macro_id, node_id, basis = [p.strip() for p in parts]
        if code not in _DECISION_KEY:
            raise SystemExit("FAIL: 未知决定码 %r（%s）" % (code, board))
        if board in rows:
            raise SystemExit("FAIL: 分类表重复板块名：%s" % board)
        rows[board] = {
            "board": board,
            "decision": _DECISION_KEY[code],
            "target_macro_theme_id": macro_id or None,
            "matched_theme_node_id": node_id or None,
            "basis": basis,
        }
    return rows


def build_doc():
    tax = load_taxonomy()
    pattern_doc = read_json(PATTERN_REL)
    patterns = pattern_doc.get("patterns") or []

    boards = sorted({str(p.get("board") or "") for p in patterns if p.get("board")})
    v1 = {b: tax.resolve_names([b]) for b in boards}
    unresolved = [b for b in boards if v1[b]["status"] != "RESOLVED"]
    resolved_v1 = [b for b in boards if v1[b]["status"] == "RESOLVED"]

    decisions = parse_table()
    missing = sorted(set(unresolved) - set(decisions))
    extra = sorted(set(decisions) - set(unresolved))
    if missing or extra:
        raise SystemExit("FAIL: 分类表与未解析板块集合不一致：missing=%r extra=%r"
                         % (missing, extra))

    # 合法性校验：EXACT 必须指向真实宏观根 + 节点属于该根；NEEDS_REVIEW 必须有建议宏观目标
    macro_ids = set(tax.macro_ids)
    for b in sorted(decisions):
        d = decisions[b]
        if d["decision"] == "EXACT":
            if not d["target_macro_theme_id"] or not d["matched_theme_node_id"]:
                raise SystemExit("FAIL: EXACT 缺目标宏观主题/匹配节点：%s" % b)
            if d["target_macro_theme_id"] not in macro_ids:
                raise SystemExit("FAIL: EXACT 目标不是宏观根：%s → %s"
                                 % (b, d["target_macro_theme_id"]))
            node = d["matched_theme_node_id"]
            if node not in tax.root_of:
                raise SystemExit("FAIL: EXACT 匹配节点不在 themes 表：%s → %s" % (b, node))
            if tax.root_of[node] != d["target_macro_theme_id"]:
                raise SystemExit("FAIL: EXACT 节点根 ≠ 目标宏观主题：%s" % b)
        elif d["decision"] == "NEEDS_REVIEW":
            if d["target_macro_theme_id"] not in macro_ids:
                raise SystemExit("FAIL: NEEDS_REVIEW 缺合法建议宏观主题：%s" % b)
            if d["matched_theme_node_id"]:
                raise SystemExit("FAIL: NEEDS_REVIEW 不得填写 matched_theme_node_id：%s" % b)
        else:
            if d["target_macro_theme_id"] or d["matched_theme_node_id"]:
                raise SystemExit("FAIL: EXCLUDE 不得填写目标主题/节点：%s" % b)

    by_board = {}
    for p in patterns:
        b = str(p.get("board") or "")
        if not b:
            continue
        rec = by_board.setdefault(b, {
            "board_series": p.get("board_series"),
            "board_kind": p.get("kind"),
            "pattern_count": 0,
            "months": set(),
            "years_union": set(),
        })
        rec["pattern_count"] += 1
        rec["months"].add(int(p.get("month")))
        rec["years_union"].update(str(y) for y in (p.get("years") or []))

    entries = []
    for b in sorted(decisions):
        d = decisions[b]
        meta = by_board[b]
        e = {
            "board": b,
            "board_series": meta["board_series"],
            "board_kind": meta["board_kind"],
            "pattern_count": meta["pattern_count"],
            "months": sorted(meta["months"]),
            "years_union_count": len(meta["years_union"]),
            "decision": d["decision"],
            "reason_code": (
                "EXACT_TERM_MATCH" if d["decision"] == "EXACT"
                else ("NEEDS_REVIEW" if d["decision"] == "NEEDS_REVIEW" else "EXCLUDE")
            ),
            "target_macro_theme_id": d["target_macro_theme_id"],
            "target_macro_theme_name": (
                tax.macro_names.get(d["target_macro_theme_id"])
                if d["target_macro_theme_id"] else None
            ),
            "matched_theme_node_id": d["matched_theme_node_id"],
            "matched_theme_node_name": (
                tax.name_of.get(d["matched_theme_node_id"])
                if d["matched_theme_node_id"] else None
            ),
            "basis": d["basis"],
        }
        entries.append(e)

    counts = {k: 0 for k in DECISIONS}
    for e in entries:
        counts[e["decision"]] += 1

    exact_board_map = {
        e["board"]: {
            "theme_id": e["target_macro_theme_id"],
            "theme_name": e["target_macro_theme_name"],
            "matched_theme_node_id": e["matched_theme_node_id"],
            "matched_theme_node_name": e["matched_theme_node_name"],
            "basis": e["basis"],
        }
        for e in entries if e["decision"] == "EXACT"
    }

    doc = {
        "schema": SCHEMA,
        "artifact_id": ARTIFACT_ID,
        "label": LABEL,
        "layer": "RESEARCH_JUDGMENT",
        "verification": "PROVISIONAL",
        "generated_by": "research/scripts/build_board_theme_classification_v0_1.py",
        "source": {
            "patterns_artifact": PATTERN_REL,
            "patterns_sha256": file_sha(PATTERN_REL),
            "patterns_version": pattern_doc.get("artifact_version"),
            "cmtr_v1_ruleset": theme_taxonomy.RULESET,
            "cmtr_v1_implementation": "research/scripts/theme_taxonomy.py",
            "cmtr_v1_implementation_sha256": file_sha("research/scripts/theme_taxonomy.py"),
            "themes_db": DB_REL,
            "taxonomy_snapshot_sha256": hashlib.sha256(
                dump_json(tax.rows).encode("utf-8")).hexdigest(),
        },
        "scope": (
            "仅覆盖 pattern_discovery_v0_15.json#patterns[] 中去重后经 CMTR v1 精确名称解析"
            "未成功的 %d 个板块名；已由 CMTR v1 解析的 %d 个板块不在本清单内。"
            % (len(unresolved), len(resolved_v1))
        ),
        "decision_vocabulary": list(DECISIONS),
        "rules": {
            "EXACT": (
                "名称可直接对应现有 DB 主题词、无歧义；仅 EXACT 进入 CMTR v2 映射表。"
                "basis 必须写明主题词表里的已有词与板块全名。"
            ),
            "NEEDS_REVIEW": (
                "语义上可能属于某主题，但需要研究判断（粒度/范围/同义表述等）；"
                "一律不映射，保持 UNKNOWN 并带原因码 NEEDS_REVIEW。"
            ),
            "EXCLUDE": (
                "不该归：已停用、非行业板块、事件/属性概念篮子、跨行业综合、名称过泛，"
                "或现有 13 个宏观主题无对应方向；一律不映射，保持 UNKNOWN 并带原因码 EXCLUDE。"
            ),
            "no_fuzzy_name_matching": True,
            "no_theme_board_mapping_from_similarity": True,
        },
        "prohibitions": PROHIBITIONS,
        "counts": {
            "boards_total_in_patterns": len(boards),
            "resolved_by_cmtr_v1": len(resolved_v1),
            "unresolved_by_cmtr_v1": len(unresolved),
            "classified_total": len(entries),
            "EXACT": counts["EXACT"],
            "NEEDS_REVIEW": counts["NEEDS_REVIEW"],
            "EXCLUDE": counts["EXCLUDE"],
        },
        "v1_resolved_boards": sorted(resolved_v1),
        "exact_board_map": exact_board_map,
        "entries": entries,
    }
    return doc


def render_md(doc) -> str:
    c = doc["counts"]
    entries = doc["entries"]
    lines = []
    a = lines.append
    a("---")
    a("status: current")
    a("owner: research")
    a("date: 2026-12-26")
    a("supersedes: null")
    a("---")
    a("")
    a("# CMTR 板块名全量分类清单 v0_1（340 个未解析板块）")
    a("")
    a("> 自动生成：`research/scripts/build_board_theme_classification_v0_1.py`。")
    a("> 结构化产物：`research/derived/board_theme_classification/"
      "board_theme_classification_v0_1.json`（经账本发布为 "
      "`board_theme_classification@v0_1`）。")
    a("> 本清单是**逐条研究判断**，不是字符串模糊匹配；`PROVISIONAL`（待复核）。")
    a("")
    a("## 1. 汇总")
    a("")
    a("- 来源：`%s`（去重板块 %d 个；CMTR v1 已解析 %d 个；未解析 %d 个）"
      % (doc["source"]["patterns_artifact"],
         c["boards_total_in_patterns"], c["resolved_by_cmtr_v1"],
         c["unresolved_by_cmtr_v1"]))
    a("- **EXACT（可直接对应现有主题词）**：%d" % c["EXACT"])
    a("- **NEEDS_REVIEW（可能属于某主题，需研究判断）**：%d" % c["NEEDS_REVIEW"])
    a("- **EXCLUDE（不该归 / 无对应方向）**：%d" % c["EXCLUDE"])
    a("")
    a("## 2. 判定规则")
    a("")
    for k in ("EXACT", "NEEDS_REVIEW", "EXCLUDE"):
        a("- **%s**：%s" % (k, doc["rules"][k]))
    a("- 只把 **EXACT** 写入 CMTR v2 映射表；NEEDS_REVIEW / EXCLUDE 一律保持 UNKNOWN + 原因码。")
    a("")
    a("## 3. 禁止的近似")
    a("")
    for i, p in enumerate(doc["prohibitions"], 1):
        a("%d. %s" % (i, p))
    a("")
    a("## 4. EXACT 清单（%d 条，应用为 CMTR v2）" % c["EXACT"])
    a("")
    a("| 板块 | 类型 | 目标宏观主题 | 匹配主题节点 | 依据 |")
    a("|---|---|---|---|---|")
    for e in entries:
        if e["decision"] != "EXACT":
            continue
        a("| %s | %s | %s（%s） | %s（%s） | %s |" % (
            e["board"], e["board_kind"], e["target_macro_theme_name"],
            e["target_macro_theme_id"], e["matched_theme_node_name"],
            e["matched_theme_node_id"], e["basis"].replace("|", "\\|")))
    a("")
    a("## 5. NEEDS_REVIEW 清单（%d 条，不自动应用）" % c["NEEDS_REVIEW"])
    a("")
    a("| 板块 | 类型 | 建议目标宏观主题 | 依据 |")
    a("|---|---|---|---|")
    for e in entries:
        if e["decision"] != "NEEDS_REVIEW":
            continue
        a("| %s | %s | %s（%s） | %s |" % (
            e["board"], e["board_kind"], e["target_macro_theme_name"],
            e["target_macro_theme_id"], e["basis"].replace("|", "\\|")))
    a("")
    a("## 6. EXCLUDE 清单（%d 条，不映射）" % c["EXCLUDE"])
    a("")
    a("| 板块 | 类型 | 依据 |")
    a("|---|---|---|")
    for e in entries:
        if e["decision"] != "EXCLUDE":
            continue
        a("| %s | %s | %s |" % (
            e["board"], e["board_kind"], e["basis"].replace("|", "\\|")))
    a("")
    return "\n".join(lines)


def expected_files():
    doc = build_doc()
    return {
        DERIVED_REL: dump_json(doc),
        DOC_REL: render_md(doc),
    }, doc


def cmd_write() -> int:
    files, doc = expected_files()
    for rel, text in sorted(files.items()):
        write_lf(rel, text)
    c = doc["counts"]
    print("WROTE: %s · total=%d · EXACT=%d NEEDS_REVIEW=%d EXCLUDE=%d · sha256=%s"
          % (DERIVED_REL, c["classified_total"], c["EXACT"], c["NEEDS_REVIEW"],
             c["EXCLUDE"], file_sha(DERIVED_REL)))
    print("WROTE: %s" % DOC_REL)
    return 0


def cmd_check() -> int:
    files, doc = expected_files()
    fails = []
    for rel, text in sorted(files.items()):
        want = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
        if not want.endswith(b"\n"):
            want += b"\n"
        if not os.path.isfile(abs_path(rel)):
            fails.append("缺文件：%s（先 --write）" % rel)
            continue
        with open(abs_path(rel), "rb") as fh:
            got = fh.read()
        if got != want:
            fails.append("字节不一致：%s（请重跑 --write）" % rel)
    c = doc["counts"]
    if c["classified_total"] != c["unresolved_by_cmtr_v1"]:
        fails.append("分类条数 %d ≠ 未解析板块数 %d"
                     % (c["classified_total"], c["unresolved_by_cmtr_v1"]))
    if c["EXACT"] + c["NEEDS_REVIEW"] + c["EXCLUDE"] != c["classified_total"]:
        fails.append("三类计数之和 ≠ 总数")
    if fails:
        for f in fails:
            print("FAIL: %s" % f)
        return 1
    print("PASS: 板块分类清单一致（total=%d · EXACT=%d NEEDS_REVIEW=%d EXCLUDE=%d · sha256=%s）"
          % (c["classified_total"], c["EXACT"], c["NEEDS_REVIEW"], c["EXCLUDE"],
             file_sha(DERIVED_REL)))
    return 0


def main(argv) -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    return cmd_write() if a.write else cmd_check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
