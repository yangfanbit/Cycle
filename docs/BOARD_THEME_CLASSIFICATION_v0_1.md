---
status: current
owner: research
date: 2026-12-26
supersedes: null
---

# CMTR 板块名全量分类清单 v0_1（340 个未解析板块）

> 自动生成：`research/scripts/build_board_theme_classification_v0_1.py`。
> 结构化产物：`research/derived/board_theme_classification/board_theme_classification_v0_1.json`（经账本发布为 `board_theme_classification@v0_1`）。
> 本清单是**逐条研究判断**，不是字符串模糊匹配；`PROVISIONAL`（待复核）。

## 1. 汇总

- 来源：`research/current/pattern_discovery_v0_15.json`（去重板块 353 个；CMTR v1 已解析 13 个；未解析 340 个）
- **EXACT（可直接对应现有主题词）**：15
- **NEEDS_REVIEW（可能属于某主题，需研究判断）**：184
- **EXCLUDE（不该归 / 无对应方向）**：141

## 2. 判定规则

- **EXACT**：名称可直接对应现有 DB 主题词、无歧义；仅 EXACT 进入 CMTR v2 映射表。basis 必须写明主题词表里的已有词与板块全名。
- **NEEDS_REVIEW**：语义上可能属于某主题，但需要研究判断（粒度/范围/同义表述等）；一律不映射，保持 UNKNOWN 并带原因码 NEEDS_REVIEW。
- **EXCLUDE**：不该归：已停用、非行业板块、事件/属性概念篮子、跨行业综合、名称过泛，或现有 13 个宏观主题无对应方向；一律不映射，保持 UNKNOWN 并带原因码 EXCLUDE。
- 只把 **EXACT** 写入 CMTR v2 映射表；NEEDS_REVIEW / EXCLUDE 一律保持 UNKNOWN + 原因码。

## 3. 禁止的近似

1. 禁止按名称模糊匹配（编辑距离 / 包含关系算法 / 同义词 / 拼音 / LLM 猜配）；本清单是逐条人工判断，不是字符串相似度函数。
2. 禁止把宏观主题硬套板块指数：现有 13 个宏观主题没有对应方向的板块一律 EXCLUDE。
3. 禁止把 NEEDS_REVIEW 当成已确认：NEEDS_REVIEW / EXCLUDE 都不进入 CMTR v2 映射表。
4. 禁止为了覆盖率把 EXCLUDE 也映射上。
5. 禁止把宏观主题硬套某个板块指数、用板块行情替代主题机制结果。
6. 禁止事后追认映射破坏 Point-in-Time / Temporal Firewall。
7. 禁止用代表股 / 成分股涨幅或板块指数收益替代映射证据。

## 4. EXACT 清单（15 条，应用为 CMTR v2）

| 板块 | 类型 | 目标宏观主题 | 匹配主题节点 | 依据 |
|---|---|---|---|---|
| 5G概念 | concept_basket | 信息通信（TH-COMM） | 5G网络建设/通信设备（TH-COMM-5G） | 主题词表已有『5G网络建设/通信设备』(TH-COMM-5G)；板块全名『5G概念』直接对应其 5G 网络建设概念篮子。 |
| CXO概念 | concept_basket | 医药健康（TH-PHARMA） | CXO(研发外包)（TH-PHARMA-CXO） | 主题词表已有『CXO(研发外包)』(TH-PHARMA-CXO)；板块全名『CXO概念』直接对应。 |
| 光伏 | concept_basket | 电力设备（TH-POWER） | 光伏/新能源发电设备（TH-POWER-PV） | 主题词表『光伏/新能源发电设备』(TH-POWER-PV) 含「光伏」；板块全名『光伏』直接对应。 |
| 光伏概念 | concept_basket | 电力设备（TH-POWER） | 光伏/新能源发电设备（TH-POWER-PV） | 主题词表『光伏/新能源发电设备』(TH-POWER-PV) 含「光伏」；『光伏概念』为其概念篮子（「概念」为通用后缀）。 |
| 光伏设备 | industry_board | 电力设备（TH-POWER） | 光伏/新能源发电设备（TH-POWER-PV） | 主题词表『光伏/新能源发电设备』(TH-POWER-PV)；行业板块『光伏设备』直接对应其光伏设备方向。 |
| 农化制品 | industry_board | 资源（TH-RES） | 农化（TH-RES-AGRI） | 主题词表已有『农化』(TH-RES-AGRI)；行业板块『农化制品』直接对应农化制品行业。 |
| 机器人概念 | concept_basket | 高端装备（TH-HIEQ） | 机器人（TH-HIEQ-ROBOT） | 主题词表已有『机器人』(TH-HIEQ-ROBOT)；板块全名『机器人概念』即其概念篮子（「概念」为通用后缀）。 |
| 汽车整车 | industry_board | 汽车（TH-AUTO） | 汽车（TH-AUTO） | 主题词表已有『汽车』(TH-AUTO)；行业板块『汽车整车』为汽车行业核心整车板块，直接对应主题词「汽车」。 |
| 煤炭开采 | industry_board | 资源（TH-RES） | 煤炭（TH-RES-COAL） | 主题词表已有『煤炭』(TH-RES-COAL)；行业板块『煤炭开采』直接对应煤炭开采环节。 |
| 煤炭开采加工 | industry_board | 资源（TH-RES） | 煤炭（TH-RES-COAL） | 主题词表已有『煤炭』(TH-RES-COAL)；行业板块『煤炭开采加工』直接对应煤炭行业。 |
| 特斯拉 | concept_basket | 汽车（TH-AUTO） | 特斯拉产业链（TH-TESLA-CHAIN） | 主题词表已有『特斯拉产业链』(TH-TESLA-CHAIN，隶属 TH-NEV→TH-AUTO)；板块全名『特斯拉』即特斯拉产业链概念篮子。 |
| 电力 | industry_board | 电力（运营端）（TH-POWER-OP） | 电力（运营端）（TH-POWER-OP） | 主题词表已有『电力（运营端）』(TH-POWER-OP)；同花顺行业板块『电力』为发电运营企业（非电力设备制造），直接对应运营端。 |
| 电池 | industry_board | 汽车（TH-AUTO） | 新能源汽车/电池（TH-NEV） | 主题词表『新能源汽车/电池』(TH-NEV，隶属 TH-AUTO) 含斜杠词「电池」；板块全名『电池』直接对应。 |
| 电网设备 | industry_board | 电力设备（TH-POWER） | 电网/输变电设备（TH-POWER-GRID） | 主题词表『电网/输变电设备』(TH-POWER-GRID)；行业板块『电网设备』直接对应该电网/输变电设备方向。 |
| 通信设备 | industry_board | 信息通信（TH-COMM） | 5G网络建设/通信设备（TH-COMM-5G） | 主题词表『5G网络建设/通信设备』(TH-COMM-5G) 含斜杠词「通信设备」；行业板块『通信设备』直接对应。 |

## 5. NEEDS_REVIEW 清单（184 条，不自动应用）

| 板块 | 类型 | 建议目标宏观主题 | 依据 |
|---|---|---|---|
| 3D打印 | concept_basket | 高端装备（TH-HIEQ） | 增材制造/3D打印属高端装备与专用设备方向；主题词表无「3D打印/增材制造」节点，需研究判断。 |
| BC电池 | concept_basket | 电力设备（TH-POWER） | BC 电池为光伏电池技术路线；主题词表只有『光伏/新能源发电设备』(TH-POWER-PV)，无电池技术路线节点。 |
| CRO概念 | concept_basket | 医药健康（TH-PHARMA） | 主题词表已有『CXO(研发外包)』(TH-PHARMA-CXO)；CRO 是其子集，是否等同需研究判断。 |
| HIT电池 | concept_basket | 电力设备（TH-POWER） | 异质结(HJT)光伏电池技术路线；主题词表只有『光伏/新能源发电设备』(TH-POWER-PV)。 |
| TOPCon | concept_basket | 电力设备（TH-POWER） | TOPCon 光伏电池技术路线；主题词表只有『光伏/新能源发电设备』(TH-POWER-PV)。 |
| 专业连锁 | industry_board | 消费（TH-CONSUMER） | 商贸零售/专业连锁属消费零售方向；主题词表无对应节点。 |
| 中药 | industry_board | 医药健康（TH-PHARMA） | 主题词表已有『中医药』(TH-PHARMA-TCM)；板块全名『中药』与主题词用词不同（中药 vs 中医药），是否等同需研究确认。 |
| 互联网电商 | industry_board | 消费（TH-CONSUMER） | 电商零售属消费方向；主题词表无对应节点。 |
| 互联金融 | concept_basket | 金融（TH-FIN） | 互联网金融跨金融与信息技术；需研究判断是否纳入金融主题。 |
| 人工景点 | industry_board | 消费（TH-CONSUMER） | 旅游/社会服务子行业；主题词表『社会服务』(TH-CONSUMER-SERVICE) 未直接命名。 |
| 仪器仪表 | industry_board | 高端装备（TH-HIEQ） | 仪器仪表属高端装备/专用设备方向；主题词表无对应节点。 |
| 仿制药 | concept_basket | 医药健康（TH-PHARMA） | 化学制药/仿制药属医药健康；主题词表无对应节点。 |
| 体育概念 | concept_basket | 消费（TH-CONSUMER） | 体育产业属消费/社会服务方向；主题词表无对应节点。 |
| 保险 | industry_board | 金融（TH-FIN） | 保险为『非银金融』(TH-FIN-NONBANK) 子行业；主题词表未单列保险，粒度需研究确认。 |
| 元件 | industry_board | 电子（TH-ELEC） | 元件属电子行业子板块（被动元件）；主题词表无「元件」节点。 |
| 充电桩 | concept_basket | 汽车（TH-AUTO） | 充电桩为新能源汽车产业链配套；主题词表无节点，且跨汽车与电力设备。 |
| 光学光电子 | industry_board | 电子（TH-ELEC） | 电子行业子板块（面板/显示、光学）；主题词『面板/显示』(TH-ELEC-PANEL) 不等于整个光学光电子，需判断。 |
| 免疫治疗 | concept_basket | 医药健康（TH-PHARMA） | 生物医药治疗概念；主题词表无对应节点。 |
| 养殖业 | industry_board | 消费（TH-CONSUMER） | 养殖业属农林牧渔(TH-CONSUMER-AGRI) 子行业；主题词未直接命名该板块。 |
| 军工航天 | concept_basket | 国防军工（TH-DEFENSE） | 军工航天概念篮子横跨航天装备/航空装备/军工电子；主题词未直接对应这个概念篮子。 |
| 军工装备 | industry_board | 国防军工（TH-DEFENSE） | 军工装备指向国防军工方向；主题词『国防军工』(TH-DEFENSE) 用词不同，需确认粒度。 |
| 农产品加工 | industry_board | 消费（TH-CONSUMER） | 农产品加工属农林牧渔/食品加工方向；主题词表无对应节点。 |
| 农药 | industry_board | 资源（TH-RES） | 农药属『农化』(TH-RES-AGRI) 子行业；主题词未直接等于板块名。 |
| 出版 | industry_board | 文化传媒（TH-MEDIA） | 出版属文化传媒方向；主题词『文化传媒』(TH-MEDIA) 未直接命名。 |
| 制冷空调设备 | industry_board | 高端装备（TH-HIEQ） | 制冷空调设备属通用机械/专用设备方向；主题词表无节点，也可能属家用电器，需判断。 |
| 动物保健 | industry_board | 消费（TH-CONSUMER） | 动物保健属农林牧渔（兽药/动物疫苗）；主题词表无节点。 |
| 化学制品 | industry_board | 资源（TH-RES） | 基础化工(TH-RES-CHEM) 子行业（化学制品）；主题词未直接命名该板块。 |
| 化学制药 | industry_board | 医药健康（TH-PHARMA） | 化学制药属医药健康；主题词表无对应节点。 |
| 化学原料 | industry_board | 资源（TH-RES） | 基础化工(TH-RES-CHEM) 子行业（化学原料）；主题词未直接命名该板块。 |
| 化学纤维 | industry_board | 资源（TH-RES） | 基础化工/化纤子行业；主题词表无对应节点。 |
| 医疗器械 | industry_board | 医药健康（TH-PHARMA） | 医疗器械属医药健康；主题词表无对应节点。 |
| 医疗服务 | industry_board | 医药健康（TH-PHARMA） | 医疗服务属医药健康；主题词表无对应节点。 |
| 医疗设备 | industry_board | 医药健康（TH-PHARMA） | 医疗设备属医药健康；主题词表无对应节点。 |
| 医药商业 | industry_board | 医药健康（TH-PHARMA） | 医药商业属医药健康；主题词表无对应节点。 |
| 医药流通 | industry_board | 医药健康（TH-PHARMA） | 医药流通属医药健康；主题词表无对应节点。 |
| 华为汽车 | concept_basket | 汽车（TH-AUTO） | 华为汽车概念篮子；F7 已知 taxonomy 缺口（RC-2023-HUAWEI 题材「华为汽车」不在 DB themes）。 |
| 华为海思 | concept_basket | 电子（TH-ELEC） | 华为海思芯片产业链概念，跨半导体/通信；单一公司产业链需研究判断。 |
| 卫星导航 | concept_basket | 国防军工（TH-DEFENSE） | 卫星导航（北斗）跨国防军工与信息通信；主题词表无对应节点。 |
| 厨卫电器 | industry_board | 消费（TH-CONSUMER） | 厨卫电器属家用电器(TH-CONSUMER-APPLIANCE) 子行业；主题词未直接命名该板块。 |
| 商业物业经营 | industry_board | 房地产（TH-REALESTATE） | 商业地产/物业经营属房地产方向；主题词表无对应节点。 |
| 啤酒 | industry_board | 消费（TH-CONSUMER） | 啤酒属食品饮料(TH-CONSUMER-FOOD) 子行业；主题词未直接命名该板块。 |
| 固态电池 | concept_basket | 汽车（TH-AUTO） | 固态电池为电池技术路线；主题词『新能源汽车/电池』(TH-NEV) 未直接命名该技术路线。 |
| 地热能 | concept_basket | 电力设备（TH-POWER） | 地热发电属新能源发电方向；主题词表无地热节点。 |
| 地面兵装 | industry_board | 国防军工（TH-DEFENSE） | 地面兵装属国防军工子行业；主题词『国防军工』(TH-DEFENSE) 未直接命名该板块。 |
| 基因概念 | concept_basket | 医药健康（TH-PHARMA） | 基因/生物医药概念；主题词表无节点。 |
| 基因测序 | concept_basket | 医药健康（TH-PHARMA） | 基因测序属医药健康方向；主题词表无节点。 |
| 塑料制品 | industry_board | 资源（TH-RES） | 基础化工(TH-RES-CHEM) 子行业（塑料制品）；主题词未直接命名该板块。 |
| 复合肥 | industry_board | 资源（TH-RES） | 复合肥属农化(TH-RES-AGRI) 子行业；主题词未直接命名该板块。 |
| 多元金融 | industry_board | 金融（TH-FIN） | 多元金融属金融方向；主题词『非银金融』(TH-FIN-NONBANK) 相近但不等同。 |
| 大飞机 | concept_basket | 国防军工（TH-DEFENSE） | 大飞机概念横跨航空装备/军工/民航产业链；主题词『航空装备』(TH-DEFENSE-AIR) 不等同。 |
| 奢侈品 | concept_basket | 消费（TH-CONSUMER） | 奢侈品消费概念；主题词表无对应节点。 |
| 婴童概念 | concept_basket | 消费（TH-CONSUMER） | 婴童消费概念；主题词表无对应节点。 |
| 家居用品 | industry_board | 消费（TH-CONSUMER） | 家居用品属轻工/家居消费；主题词表无对应节点。 |
| 宽带提速 | concept_basket | 信息通信（TH-COMM） | 宽带网络建设与通信服务概念；主题词『5G网络建设/通信设备』不等同。 |
| 小家电 | industry_board | 消费（TH-CONSUMER） | 小家电属家用电器(TH-CONSUMER-APPLIANCE) 子行业；主题词未直接命名该板块。 |
| 小金属 | industry_board | 资源（TH-RES） | 小金属属有色金属(TH-RES-METAL) 子行业；主题词未直接命名该板块。 |
| 工业金属 | industry_board | 资源（TH-RES） | 工业金属属有色金属(TH-RES-METAL) 子行业；主题词未直接命名该板块。 |
| 广告营销 | industry_board | 文化传媒（TH-MEDIA） | 广告营销属文化传媒方向；主题词未直接命名该板块。 |
| 影视院线 | industry_board | 文化传媒（TH-MEDIA） | 影视院线属文化传媒(TH-MEDIA) 子行业；主题词未直接命名该板块。 |
| 抗癌 | concept_basket | 医药健康（TH-PHARMA） | 抗癌药/肿瘤治疗概念；主题词表无对应节点。 |
| 改性塑料 | industry_board | 资源（TH-RES） | 基础化工(TH-RES-CHEM) 子行业（改性塑料）；主题词未直接命名该板块。 |
| 教育 | industry_board | 消费（TH-CONSUMER） | 教育属社会服务/消费方向；主题词表无对应节点。 |
| 文化振兴 | concept_basket | 文化传媒（TH-MEDIA） | 文化产业政策规划概念；与主题词『文化传媒』(TH-MEDIA) 相关但非行业板块。 |
| 新能源发电 | industry_board | 电力（运营端）（TH-POWER-OP） | 新能源发电（运营端）与『绿电 / 新能源运营商』(TH-POWER-OP-GREEN) 相近；主题词未直接命名该板块。 |
| 旅游及酒店 | industry_board | 消费（TH-CONSUMER） | 旅游及酒店属社会服务方向；主题词表无对应节点。 |
| 旅游综合 | industry_board | 消费（TH-CONSUMER） | 旅游综合属社会服务方向；主题词表无对应节点。 |
| 无机盐 | industry_board | 资源（TH-RES） | 基础化工(TH-RES-CHEM) 子行业（无机盐）；主题词未直接命名该板块。 |
| 无线耳机 | concept_basket | 电子（TH-ELEC） | 无线耳机属消费电子概念；主题词表无对应节点。 |
| 普钢 | industry_board | 资源（TH-RES） | 普钢属钢铁子行业；现有宏观主题无钢铁节点，最接近资源需研究判断。 |
| 智能家居 | concept_basket | 消费（TH-CONSUMER） | 智能家居属消费/家电智能化概念；主题词表无对应节点。 |
| 智能机器 | concept_basket | 高端装备（TH-HIEQ） | 智能机器（机器人）概念；主题词『机器人』(TH-HIEQ-ROBOT) 用词不同，需判断是否等同。 |
| 智能电网 | concept_basket | 电力设备（TH-POWER） | 智能电网属电网/输变电设备方向；主题词『电网/输变电设备』(TH-POWER-GRID) 不等同于智能化概念。 |
| 智能穿戴 | concept_basket | 电子（TH-ELEC） | 智能穿戴属消费电子概念；主题词表无对应节点。 |
| 服装家纺 | industry_board | 消费（TH-CONSUMER） | 服装家纺属消费方向；主题词表无对应节点。 |
| 机床工具 | industry_board | 高端装备（TH-HIEQ） | 机床工具属高端装备/通用设备方向；主题词表无对应节点。 |
| 林业 | industry_board | 消费（TH-CONSUMER） | 林业属农林牧渔(TH-CONSUMER-AGRI) 子行业；主题词未直接命名该板块。 |
| 果蔬加工 | industry_board | 消费（TH-CONSUMER） | 果蔬加工属农林牧渔/食品加工方向；主题词表无对应节点。 |
| 核电核能 | concept_basket | 电力设备（TH-POWER） | 核电跨电力设备与电力运营端；主题词表无核电节点，需判断归属。 |
| 橡胶制品 | industry_board | 资源（TH-RES） | 基础化工(TH-RES-CHEM) 子行业（橡胶制品）；主题词未直接命名该板块。 |
| 民爆用品 | industry_board | 资源（TH-RES） | 民爆用品属基础化工子行业；主题词表无对应节点。 |
| 民营医院 | concept_basket | 医药健康（TH-PHARMA） | 民营医院属医疗服务；主题词表无对应节点。 |
| 民营银行 | concept_basket | 金融（TH-FIN） | 民营银行属银行(TH-FIN-BANK) 子行业；主题词未直接命名该板块。 |
| 氟化工 | industry_board | 资源（TH-RES） | 氟化工属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。 |
| 氨纶 | industry_board | 资源（TH-RES） | 氨纶属化学纤维子行业；主题词表无对应节点。 |
| 氮肥 | industry_board | 资源（TH-RES） | 氮肥属农化(TH-RES-AGRI) 子行业；主题词未直接命名该板块。 |
| 氯碱 | industry_board | 资源（TH-RES） | 氯碱属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。 |
| 水产养殖 | industry_board | 消费（TH-CONSUMER） | 水产养殖属农林牧渔(TH-CONSUMER-AGRI) 子行业；主题词未直接命名该板块。 |
| 水产品 | concept_basket | 消费（TH-CONSUMER） | 水产品属农林牧渔/食品方向；主题词表无对应节点。 |
| 水泥 | industry_board | 房地产（TH-REALESTATE） | 水泥属建筑材料(TH-REALESTATE-MATERIAL) 子行业；主题词未直接命名该板块。 |
| 汽车服务 | industry_board | 汽车（TH-AUTO） | 汽车服务/经销商属汽车产业链服务端；主题词『汽车』(TH-AUTO) 未直接命名，粒度需判断。 |
| 汽车电子 | concept_basket | 汽车（TH-AUTO） | 汽车电子跨汽车与电子；主题词表无对应节点，归属需研究判断。 |
| 汽车零部件 | industry_board | 汽车（TH-AUTO） | 汽车零部件属汽车产业链子行业；主题词『汽车』(TH-AUTO) 未直接命名，粒度需判断。 |
| 油品石化贸易 | industry_board | 资源（TH-RES） | 石油石化贸易属能源资源方向；现有宏观主题『资源』(TH-RES) 未单列石油石化，需判断。 |
| 油服工程 | industry_board | 资源（TH-RES） | 油服工程属油气产业链；现有宏观主题无石油天然气节点，最接近资源需判断。 |
| 油气开采 | industry_board | 资源（TH-RES） | 油气开采属能源资源方向；主题词『资源』(TH-RES) 含煤炭等资源但未单列石油天然气。 |
| 油气开采及服务 | industry_board | 资源（TH-RES） | 油气开采及服务属能源资源方向；主题词表无石油天然气节点。 |
| 海工装备 | concept_basket | 高端装备（TH-HIEQ） | 海洋工程装备属高端装备/船舶方向；主题词『船舶制造』(TH-DEFENSE-SHIP) 不等同。 |
| 海洋捕捞 | industry_board | 消费（TH-CONSUMER） | 海洋捕捞属农林牧渔（渔业）子行业；主题词未直接命名该板块。 |
| 涂料油墨 | industry_board | 资源（TH-RES） | 涂料油墨属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。 |
| 消费电子 | industry_board | 电子（TH-ELEC） | 消费电子属电子行业子板块；主题词表无对应节点。 |
| 涤纶 | industry_board | 资源（TH-RES） | 涤纶属化学纤维子行业；主题词表无对应节点。 |
| 游戏 | industry_board | 文化传媒（TH-MEDIA） | 游戏属文化传媒(TH-MEDIA) 方向；主题词未直接命名该板块。 |
| 炭黑 | industry_board | 资源（TH-RES） | 炭黑属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。 |
| 热力 | industry_board | 电力（运营端）（TH-POWER-OP） | 热力属电力/公用事业运营端；主题词『电力（运营端）』(TH-POWER-OP) 不等同于热力。 |
| 焦炭加工 | industry_board | 资源（TH-RES） | 焦炭加工属煤炭(TH-RES-COAL) 子行业；主题词未直接命名该板块。 |
| 特钢 | industry_board | 资源（TH-RES） | 特钢属钢铁子行业；现有宏观主题无钢铁节点，最接近资源需研究判断。 |
| 猪肉 | concept_basket | 消费（TH-CONSUMER） | 猪肉属农林牧渔/养殖概念；主题词表无对应节点。 |
| 玻璃玻纤 | industry_board | 房地产（TH-REALESTATE） | 玻璃玻纤属建筑材料(TH-REALESTATE-MATERIAL) 子行业；主题词未直接命名该板块。 |
| 生态农业 | concept_basket | 消费（TH-CONSUMER） | 生态农业属农林牧渔概念；主题词表无对应节点。 |
| 生物制品 | industry_board | 医药健康（TH-PHARMA） | 生物制品属医药健康；主题词表无对应节点。 |
| 生物疫苗 | concept_basket | 医药健康（TH-PHARMA） | 疫苗属医药健康方向；主题词『流感疫苗』(TH-PHARMA-FLU) 仅为细分。 |
| 生物育种 | concept_basket | 消费（TH-CONSUMER） | 生物育种属农林牧渔（种业）方向；主题词表无对应节点。 |
| 甲型流感 | concept_basket | 医药健康（TH-PHARMA） | 甲型流感防治概念与主题词『流感疫苗』(TH-PHARMA-FLU) 相近但不等同（疾病/防治 vs 疫苗）。 |
| 电商概念 | concept_basket | 消费（TH-CONSUMER） | 电商消费概念属消费方向；主题词表无对应节点。 |
| 电子化学品 | industry_board | 电子（TH-ELEC） | 电子化学品跨电子材料/基础化工；主题词表仅有『半导体材料』(TH-ELEC-SEMI-MAT) 等更窄节点。 |
| 电子支付 | concept_basket | 金融（TH-FIN） | 电子支付跨金融与信息技术；主题词表无对应节点，需判断是否纳入金融主题。 |
| 电机 | industry_board | 电力设备（TH-POWER） | 电机属电力设备(TH-POWER) 子行业；主题词未直接命名该板块。 |
| 电视广播 | industry_board | 文化传媒（TH-MEDIA） | 电视广播属文化传媒(TH-MEDIA) 子行业；主题词未直接命名该板块。 |
| 电解液 | concept_basket | 汽车（TH-AUTO） | 电解液属电池材料（新能源汽车/电池产业链）；主题词表无对应节点。 |
| 白色家电 | industry_board | 消费（TH-CONSUMER） | 白色家电属家用电器(TH-CONSUMER-APPLIANCE) 子行业；主题词未直接命名该板块。 |
| 白酒 | industry_board | 消费（TH-CONSUMER） | 白酒属食品饮料(TH-CONSUMER-FOOD) 子行业；主题词未直接命名该板块。 |
| 白酒概念 | concept_basket | 消费（TH-CONSUMER） | 白酒概念属食品饮料(TH-CONSUMER-FOOD) 方向；主题词未直接命名该板块。 |
| 百货零售 | industry_board | 消费（TH-CONSUMER） | 百货零售属商贸零售/消费方向；主题词表无对应节点。 |
| 盐湖提锂 | concept_basket | 资源（TH-RES） | 盐湖提锂属锂资源提取，跨资源与电池产业链；主题词表无对应节点。 |
| 石油加工 | industry_board | 资源（TH-RES） | 石油加工属能源资源方向；现有宏观主题『资源』(TH-RES) 未单列石油炼化。 |
| 石油加工贸易 | industry_board | 资源（TH-RES） | 石油加工贸易属能源资源方向；主题词表无石油石化节点。 |
| 碳纤维 | concept_basket | 资源（TH-RES） | 碳纤维属新材料/化工方向；现有宏观主题无对应节点，最接近资源需研究判断。 |
| 磁性材料 | industry_board | 资源（TH-RES） | 磁性材料跨金属新材料与电子；主题词表无对应节点。 |
| 磨具磨料 | industry_board | 高端装备（TH-HIEQ） | 磨具磨料属通用/专用设备方向；主题词表无对应节点。 |
| 磷肥及磷化工 | industry_board | 资源（TH-RES） | 磷肥及磷化工属农化/基础化工方向；主题词『农化』(TH-RES-AGRI) 相近但不等同。 |
| 种子生产 | industry_board | 消费（TH-CONSUMER） | 种子生产属农林牧渔（种业）方向；主题词表无对应节点。 |
| 种植业与林业 | industry_board | 消费（TH-CONSUMER） | 种植业与林业属农林牧渔(TH-CONSUMER-AGRI) 子行业；主题词未直接命名该板块。 |
| 稀缺资源 | concept_basket | 资源（TH-RES） | 稀缺资源是跨资源子行业概念篮子；需研究判断是否可代表『资源』(TH-RES) 宏观主题。 |
| 管材 | industry_board | 房地产（TH-REALESTATE） | 管材属建筑材料(TH-REALESTATE-MATERIAL) 子行业；主题词未直接命名该板块。 |
| 粘胶 | industry_board | 资源（TH-RES） | 粘胶属化学纤维子行业；主题词表无对应节点。 |
| 粮油加工 | industry_board | 消费（TH-CONSUMER） | 粮油加工属农林牧渔/食品加工方向；主题词表无对应节点。 |
| 粮食种植 | industry_board | 消费（TH-CONSUMER） | 粮食种植属农林牧渔（种植业）方向；主题词表无对应节点。 |
| 纯碱 | industry_board | 资源（TH-RES） | 纯碱属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。 |
| 纺织制造 | industry_board | 消费（TH-CONSUMER） | 纺织制造属纺织服装/消费方向；主题词表无对应节点。 |
| 纺织化学用品 | industry_board | 资源（TH-RES） | 纺织化学用品属基础化工子行业；主题词表无对应节点。 |
| 纺织服装设备 | industry_board | 高端装备（TH-HIEQ） | 纺织服装设备属专用设备/高端装备方向；主题词表无对应节点。 |
| 维生素 | concept_basket | 医药健康（TH-PHARMA） | 维生素跨医药与化工（原料药/饲料添加剂）；主题词表无对应节点，归属需判断。 |
| 绿色照明 | concept_basket | 电子（TH-ELEC） | 绿色照明（LED 照明）属电子/光电子方向；主题词表无对应节点。 |
| 网络游戏 | concept_basket | 文化传媒（TH-MEDIA） | 网络游戏属文化传媒(TH-MEDIA) 方向；主题词未直接命名该板块。 |
| 美容护理 | industry_board | 消费（TH-CONSUMER） | 美容护理属消费方向；主题词表无对应节点。 |
| 耐火材料 | industry_board | 房地产（TH-REALESTATE） | 耐火材料属建筑材料(TH-REALESTATE-MATERIAL) 子行业；主题词未直接命名该板块。 |
| 聚氨酯 | industry_board | 资源（TH-RES） | 聚氨酯属基础化工(TH-RES-CHEM) 子行业；主题词未直接命名该板块。 |
| 能源金属 | industry_board | 资源（TH-RES） | 能源金属属有色金属子行业（锂钴稀土等）；主题词『有色金属』/『稀有金属/稀土』相近但不等同。 |
| 自动化设备 | industry_board | 高端装备（TH-HIEQ） | 自动化设备属高端装备方向；主题词『工业自动化』(TH-HIEQ-AUTOMATION) 用词不同，需判断。 |
| 自然景点 | industry_board | 消费（TH-CONSUMER） | 自然景点属社会服务/旅游方向；主题词表无对应节点。 |
| 航海装备 | industry_board | 国防军工（TH-DEFENSE） | 航海装备（船舶/海工）属国防军工船舶方向；主题词『船舶制造』(TH-DEFENSE-SHIP) 用词不同。 |
| 草甘膦 | concept_basket | 资源（TH-RES） | 草甘膦属农药/农化(TH-RES-AGRI) 子行业；主题词未直接命名该板块。 |
| 触摸屏 | concept_basket | 电子（TH-ELEC） | 触摸屏属消费电子/面板概念；主题词『面板/显示』(TH-ELEC-PANEL) 不等同。 |
| 证券 | industry_board | 金融（TH-FIN） | 证券属『非银金融』(TH-FIN-NONBANK) 子行业；主题词未单列证券，粒度需研究确认。 |
| 超级细菌 | concept_basket | 医药健康（TH-PHARMA） | 超级细菌/抗生素概念属医药健康方向；主题词表无对应节点。 |
| 轨交设备 | industry_board | 高端装备（TH-HIEQ） | 轨交设备与主题词『轨道交通装备』(TH-HIEQ-RAIL) 用词不同（简称/装备 vs 设备），需确认是否等同。 |
| 通信服务 | industry_board | 信息通信（TH-COMM） | 通信服务属信息通信(TH-COMM) 子行业；主题词未直接命名该板块（服务 vs 设备）。 |
| 酒店 | industry_board | 消费（TH-CONSUMER） | 酒店属社会服务/旅游方向；主题词表无对应节点。 |
| 金属制品 | industry_board | 高端装备（TH-HIEQ） | 金属制品属机械/金属制品方向；主题词表无对应节点。 |
| 金属新材料 | industry_board | 资源（TH-RES） | 金属新材料属有色金属子行业；主题词『有色金属』相近但不等同。 |
| 钒电池 | concept_basket | 汽车（TH-AUTO） | 钒电池主要面向储能；主题词『新能源汽车/电池』(TH-NEV) 机制为车用电池，需判断是否纳入。 |
| 钙钛矿 | concept_basket | 电力设备（TH-POWER） | 钙钛矿为光伏电池技术路线；主题词表只有『光伏/新能源发电设备』(TH-POWER-PV)。 |
| 钠电池 | concept_basket | 汽车（TH-AUTO） | 钠电池为电池技术路线；主题词『新能源汽车/电池』(TH-NEV) 未直接命名该技术路线。 |
| 钢铁 | industry_board | 资源（TH-RES） | 钢铁属资源/材料方向；现有宏观主题无钢铁节点，最接近『资源』(TH-RES) 需研究判断。 |
| 钾肥 | industry_board | 资源（TH-RES） | 钾肥属农化(TH-RES-AGRI) 子行业；主题词未直接命名该板块。 |
| 铅锌 | industry_board | 资源（TH-RES） | 铅锌属有色金属(TH-RES-METAL) 子行业；主题词未直接命名该板块。 |
| 铜 | industry_board | 资源（TH-RES） | 铜属有色金属(TH-RES-METAL) 子行业；主题词未直接命名该板块。 |
| 铝 | industry_board | 资源（TH-RES） | 铝属有色金属(TH-RES-METAL) 子行业；主题词未直接命名该板块。 |
| 锂电池 | concept_basket | 汽车（TH-AUTO） | 锂电池属电池产业链；主题词『新能源汽车/电池』(TH-NEV) 未直接命名该技术路线。 |
| 锂矿 | concept_basket | 资源（TH-RES） | 锂矿属有色金属/稀有金属资源方向；主题词『稀有金属/稀土』相近但不等同。 |
| 零售 | industry_board | 消费（TH-CONSUMER） | 零售属商贸零售/消费方向；主题词表无对应节点。 |
| 非金属材料 | industry_board | 房地产（TH-REALESTATE） | 非金属材料属建筑材料(TH-REALESTATE-MATERIAL) 子行业；主题词未直接命名该板块。 |
| 页岩气 | concept_basket | 资源（TH-RES） | 页岩气属油气资源；现有宏观主题『资源』(TH-RES) 未单列石油天然气。 |
| 风电 | concept_basket | 电力设备（TH-POWER） | 风电概念篮子（含设备与运营）与主题词『风电设备』(TH-POWER-WIND) 范围不完全一致，需判断。 |
| 风能 | concept_basket | 电力设备（TH-POWER） | 风能与主题词『风电设备』(TH-POWER-WIND) 用词不同（同义表述），需确认。 |
| 风能概念 | concept_basket | 电力设备（TH-POWER） | 风能概念与主题词『风电设备』(TH-POWER-WIND) 用词不同，需确认。 |
| 食品加工制造 | industry_board | 消费（TH-CONSUMER） | 食品加工制造属食品饮料(TH-CONSUMER-FOOD) 子行业；主题词未直接命名该板块。 |
| 食品安全 | concept_basket | 消费（TH-CONSUMER） | 食品安全属食品饮料/消费概念；主题词表无对应节点。 |
| 餐饮 | industry_board | 消费（TH-CONSUMER） | 餐饮属社会服务方向；主题词表无对应节点。 |
| 饮料制造 | industry_board | 消费（TH-CONSUMER） | 饮料制造属食品饮料(TH-CONSUMER-FOOD) 子行业；主题词未直接命名该板块。 |
| 高压快充 | concept_basket | 汽车（TH-AUTO） | 高压快充属新能源汽车充电技术概念；主题词表无对应节点。 |
| 鸡肉 | concept_basket | 消费（TH-CONSUMER） | 鸡肉属农林牧渔/养殖概念；主题词表无对应节点。 |
| 黄金概念 | concept_basket | 资源（TH-RES） | 黄金概念与主题词『贵金属』(TH-RES-PRECIOUS) 不完全等同（黄金是贵金属子集），需判断。 |
| 黑色家电 | industry_board | 消费（TH-CONSUMER） | 黑色家电属家用电器(TH-CONSUMER-APPLIANCE) 子行业；主题词未直接命名该板块。 |

## 6. EXCLUDE 清单（141 条，不映射）

| 板块 | 类型 | 依据 |
|---|---|---|
| IT服务 | industry_board | 现有 13 个宏观主题无「计算机/软件/IT 服务」方向；硬套信息通信会混淆通信设备与软件服务机制。 |
| QFII重仓 | concept_basket | 机构持仓属性概念篮子，不是行业/产业机制。 |
| ST板块 | concept_basket | 交易风险警示板块，不是行业/产业机制。 |
| 三板精选 | concept_basket | 新三板精选层交易板块，已停用/非行业板块。 |
| 三沙概念 | concept_basket | 地域概念，不是行业/产业机制。 |
| 上海本地 | concept_basket | 地域概念，不是行业/产业机制。 |
| 上海自贸 | concept_basket | 区域自贸政策概念，不是行业/产业机制。 |
| 专业工程 | industry_board | 名称过泛：建筑专业工程横跨多个下游，不是单一产业机制。 |
| 专用设备 | industry_board | 名称过泛：专用设备覆盖多个彼此无关的下游，不是单一产业机制。 |
| 专精特新 | concept_basket | 资质/政策标签概念，跨行业。 |
| 业绩预升 | concept_basket | 业绩预告事件概念，不是行业/产业机制。 |
| 业绩预降 | concept_basket | 业绩预告事件概念，不是行业/产业机制。 |
| 东亚自贸 | concept_basket | 区域自贸政策概念，不是行业/产业机制。 |
| 乡村振兴 | concept_basket | 政策主题概念，跨行业。 |
| 京津冀 | concept_basket | 区域概念，不是行业/产业机制。 |
| 低碳经济 | concept_basket | 跨行业政策概念，不是单一产业机制。 |
| 保险重仓 | concept_basket | 机构持仓概念，不是行业/产业机制。 |
| 信息安全 | concept_basket | 现有宏观主题无计算机/网络安全方向；硬套信息通信会混淆机制。 |
| 信托重仓 | concept_basket | 机构持仓概念，不是行业/产业机制。 |
| 公交 | industry_board | 现有 13 个宏观主题无「交通运输」方向。 |
| 公路铁路运输 | industry_board | 现有 13 个宏观主题无「交通运输」方向。 |
| 其他农产品加工 | industry_board | 名称含「其他」兜底桶（research/current/board_semantics_v0_1.json 规则），不是单一产业机制。 |
| 其他化学制品 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他化学原料 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他塑料制品 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他小金属 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他建材 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他橡胶制品 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他电子 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他电源设备 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他社会服务 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他种植业 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他纤维 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他通用设备 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 其他金属新材料 | industry_board | 名称含「其他」兜底桶，不是单一产业机制。 |
| 内贸规划 | concept_basket | 政策规划概念，不是行业/产业机制。 |
| 军民融合 | concept_basket | 政策/资质概念，跨行业。 |
| 农业综合 | industry_board | 名称含「综合」兜底桶（board_semantics 规则）。 |
| 准ST股 | concept_basket | 风险警示/交易属性概念，不是行业/产业机制。 |
| 出口退税 | concept_basket | 政策/税务概念，不是行业/产业机制。 |
| 分拆上市 | concept_basket | 资本事件概念，不是行业/产业机制。 |
| 券商重仓 | concept_basket | 机构持仓概念，不是行业/产业机制。 |
| 前海概念 | concept_basket | 地域概念，不是行业/产业机制。 |
| 包装印刷 | industry_board | 现有 13 个宏观主题无「轻工制造/包装印刷」方向。 |
| 华为概念 | concept_basket | 单一公司跨行业产业链概念篮子（通信/电子/计算机/汽车），无单一宏观主题。 |
| 华为鸿蒙 | concept_basket | 单一生态概念，跨软件/电子且无计算机宏观主题。 |
| 博彩概念 | concept_basket | 跨行业/政策概念，不是行业/产业机制。 |
| 参股金融 | concept_basket | 属性概念（参股金融），不是行业/产业机制。 |
| 含B股 | concept_basket | 交易属性概念，不是行业/产业机制。 |
| 含H股 | concept_basket | 交易属性概念，不是行业/产业机制。 |
| 固废处理 | concept_basket | 现有 13 个宏观主题无「环保」方向。 |
| 国产软件 | concept_basket | 现有宏观主题无计算机/软件方向。 |
| 国企改革 | concept_basket | 政策/改革概念，跨行业。 |
| 图们江 | concept_basket | 区域概念，不是行业/产业机制。 |
| 土地流转 | concept_basket | 政策概念，不是行业/产业机制。 |
| 垃圾分类 | concept_basket | 政策/环保概念，不是行业/产业机制。 |
| 基础建设 | industry_board | 现有宏观主题无「建筑/基建」方向（房地产宏观只含房地产开发与建筑材料）。 |
| 基金重仓 | concept_basket | 机构持仓概念，不是行业/产业机制。 |
| 外资背景 | concept_basket | 股东背景属性概念，不是行业/产业机制。 |
| 天津自贸 | concept_basket | 区域自贸政策概念，不是行业/产业机制。 |
| 央企50 | concept_basket | 指数成份概念（央企50），不是行业/产业机制。 |
| 安防服务 | concept_basket | 跨电子与软件，现有宏观主题无对应方向。 |
| 小米概念 | concept_basket | 单一公司跨行业产业链概念篮子（消费电子/智能硬件/汽车），无单一宏观主题。 |
| 建筑节能 | concept_basket | 跨行业政策/技术概念（建筑/材料/环保），无单一宏观主题。 |
| 建筑装饰 | industry_board | 现有宏观主题无「建筑/装饰」方向（房地产宏观只含房地产开发与建筑材料）。 |
| 循环经济 | concept_basket | 跨行业政策概念，不是单一产业机制。 |
| 恒大概念 | concept_basket | 单一公司/事件概念，不是行业/产业机制。 |
| 成渝特区 | concept_basket | 区域概念，不是行业/产业机制。 |
| 房屋建设 | industry_board | 现有宏观主题无「建筑」方向。 |
| 振兴沈阳 | concept_basket | 区域概念，不是行业/产业机制。 |
| 摘帽概念 | concept_basket | 交易状态事件概念，不是行业/产业机制。 |
| 整体上市 | concept_basket | 资本事件概念，不是行业/产业机制。 |
| 新能源 | concept_basket | 跨行业综合概念篮子（覆盖光伏、风电、电池、新能源车多个宏观主题），无法归单一宏观主题。 |
| 日韩贸易 | concept_basket | 区域/贸易政策概念，不是行业/产业机制。 |
| 朝鲜改革 | concept_basket | 区域/政策概念，不是行业/产业机制。 |
| 未股改 | concept_basket | 股权分置改革历史状态概念（已停用），不是行业/产业机制。 |
| 本月解禁 | concept_basket | 限售解禁事件概念，不是行业/产业机制。 |
| 机场 | industry_board | 现有 13 个宏观主题无「交通运输」方向。 |
| 机场航运 | industry_board | 现有 13 个宏观主题无「交通运输」方向。 |
| 核污防治 | concept_basket | 事件/环保概念，不是行业/产业机制。 |
| 武汉规划 | concept_basket | 区域概念，不是行业/产业机制。 |
| 氢能源 | concept_basket | 跨行业综合概念（化工/电力设备/汽车），无单一宏观主题。 |
| 水利建设 | concept_basket | 现有宏观主题无「建筑/水利」方向。 |
| 水域改革 | concept_basket | 政策概念，不是行业/产业机制。 |
| 污水处理 | concept_basket | 现有 13 个宏观主题无「环保」方向。 |
| 汽车服务及其他 | industry_board | 名称含「及其他」兜底桶（board_semantics 规则）。 |
| 油气改革 | concept_basket | 政策/改革概念，不是行业/产业机制。 |
| 沿海发展 | concept_basket | 区域概念，不是行业/产业机制。 |
| 海上丝路 | concept_basket | 区域/政策概念，不是行业/产业机制。 |
| 海南自贸 | concept_basket | 区域自贸政策概念，不是行业/产业机制。 |
| 海峡西岸 | concept_basket | 区域概念，不是行业/产业机制。 |
| 海水淡化 | concept_basket | 现有宏观主题无「环保/水务」方向。 |
| 涉矿概念 | concept_basket | 属性概念（涉矿），不是行业/产业机制。 |
| 深圳本地 | concept_basket | 地域概念，不是行业/产业机制。 |
| 港口 | industry_board | 现有 13 个宏观主题无「交通运输」方向。 |
| 港口航运 | industry_board | 现有 13 个宏观主题无「交通运输」方向。 |
| 燃气 | industry_board | 现有宏观主题无燃气/公用事业方向（『电力（运营端）』机制限定为电力）。 |
| 物流 | industry_board | 现有 13 个宏观主题无「交通运输/物流」方向。 |
| 物联网 | concept_basket | 跨行业概念（通信/电子/计算机），无单一宏观主题。 |
| 环保设备 | industry_board | 现有 13 个宏观主题无「环保」方向。 |
| 环境治理 | industry_board | 现有 13 个宏观主题无「环保」方向。 |
| 生物燃料 | concept_basket | 跨行业概念（化工/农业/能源），无单一宏观主题。 |
| 百度概念 | concept_basket | 单一公司跨行业产业链概念（AI/自动驾驶等），无单一宏观主题。 |
| 皖江区域 | concept_basket | 区域概念，不是行业/产业机制。 |
| 石墨烯 | concept_basket | 跨行业新材料概念（化工/电子/能源），无单一宏观主题。 |
| 碳中和 | concept_basket | 跨行业政策概念，不是行业/产业机制。 |
| 碳交易 | concept_basket | 政策/交易机制概念，不是行业/产业机制。 |
| 社保重仓 | concept_basket | 机构持仓概念，不是行业/产业机制。 |
| 空气治理 | concept_basket | 现有 13 个宏观主题无「环保」方向。 |
| 综合 | industry_board | 名称「综合」兜底桶（board_semantics 规则），不是单一产业机制。 |
| 股期概念 | concept_basket | 股指期货相关交易属性概念，不是行业/产业机制。 |
| 股权激励 | concept_basket | 公司事件概念，不是行业/产业机制。 |
| 自贸区 | concept_basket | 区域自贸政策概念，不是行业/产业机制。 |
| 航空运输 | industry_board | 现有 13 个宏观主题无「交通运输」方向。 |
| 航运 | industry_board | 现有 13 个宏观主题无「交通运输」方向。 |
| 节能环保 | concept_basket | 跨行业/环保政策概念，现有宏观主题无环保方向。 |
| 苹果概念 | concept_basket | 单一公司产业链概念（跨电子/消费电子），无单一宏观主题。 |
| 融资融券 | concept_basket | 交易机制/属性概念，不是行业/产业机制。 |
| 装饰园林 | industry_board | 现有宏观主题无「建筑/装饰」方向。 |
| 计算机设备 | industry_board | 现有宏观主题无计算机方向。 |
| 贸易 | industry_board | 现有宏观主题无进出口/商贸方向（不硬套消费）。 |
| 资产注入 | concept_basket | 资本事件概念，不是行业/产业机制。 |
| 赛马概念 | concept_basket | 主题/区域概念（赛马），跨行业。 |
| 超大盘 | concept_basket | 市值风格/指数概念，不是行业/产业机制。 |
| 超导概念 | concept_basket | 跨行业概念（材料/电力/医疗），无单一宏观主题。 |
| 软件开发 | industry_board | 现有宏观主题无计算机/软件方向。 |
| 迪士尼 | concept_basket | 单一公司/主题概念，不是行业/产业机制。 |
| 送转潜力 | concept_basket | 财务事件概念，不是行业/产业机制。 |
| 通用设备 | industry_board | 名称过泛：通用设备覆盖多个彼此无关的下游，不是单一产业机制。 |
| 造纸 | industry_board | 现有 13 个宏观主题无「轻工制造/造纸」方向。 |
| 重组概念 | concept_basket | 资本事件概念，不是行业/产业机制。 |
| 金融参股 | concept_basket | 属性概念（参股金融），不是行业/产业机制。 |
| 金融改革 | concept_basket | 政策/改革概念，不是行业/产业机制。 |
| 铁路运输 | industry_board | 现有 13 个宏观主题无「交通运输」方向。 |
| 长株潭 | concept_basket | 区域概念，不是行业/产业机制。 |
| 陕甘宁 | concept_basket | 区域概念，不是行业/产业机制。 |
| 雄安新区 | concept_basket | 区域概念，不是行业/产业机制。 |
| 高校背景 | concept_basket | 股东背景属性概念，不是行业/产业机制。 |
| 高速公路 | industry_board | 现有 13 个宏观主题无「交通运输」方向。 |
| 鸿蒙概念 | concept_basket | 单一生态概念，跨软件/电子且无计算机宏观主题。 |
| 黄河三角 | concept_basket | 区域概念，不是行业/产业机制。 |
