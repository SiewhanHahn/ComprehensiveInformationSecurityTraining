"""灾种注册表（4 重点灾种 + 4 基本预测灾种）。

严格对齐教师验收口径：
- 4 个重点灾种 (`tier="KEY"`): 暴雨 (`RAINSTORM`)、台风 (`TYPHOON`)、雪灾 (`SNOWSTORM`)、雷电 (`THUNDERSTORM`)，
  均已实现历史样本接入、外部试算/研判评估与完整预警发布闭环。
- 4 个基本预测灾种 (`tier="BASIC"`): 干旱 (`DROUGHT`)、高温 (`HEATWAVE`)、低温 (`COLD_WAVE`)、风雹 (`HAIL_WIND`)，
  提供统一参数校验、典型场景预设与风险等级预测。
"""

from __future__ import annotations

HAZARD_STATUS_IMPLEMENTED = "IMPLEMENTED"
HAZARD_STATUS_BASIC = "BASIC"
HAZARD_STATUS_FRAMEWORK = "FRAMEWORK"

HAZARD_TIER_KEY = "KEY"
HAZARD_TIER_BASIC = "BASIC"

# 订阅里表示「不限灾种」的哨兵值；不能用 NULL，MySQL 唯一索引不把 NULL 视为相等
ALL_HAZARDS = "*"

HAZARDS: list[dict] = [
    {
        "code": "RAINSTORM",
        "name": "暴雨",
        "tier": HAZARD_TIER_KEY,
        "status": HAZARD_STATUS_IMPLEMENTED,
        "indicator": "24 小时累计降水",
        "unit": "mm",
        "thresholds": [
            {"code": "MODERATE", "label": "中雨", "value": 10.0, "level": "BLUE"},
            {"code": "HEAVY", "label": "大雨", "value": 25.0, "level": "YELLOW"},
            {"code": "STORM", "label": "暴雨", "value": 50.0, "level": "ORANGE"},
        ],
        "data_sources": [
            "Open-Meteo Previous Runs（ECMWF / GFS / ICON / GEM）",
            "Open-Meteo ERA5（代理标签，非站点实测）",
        ],
        "judgement": "四模式 24 小时累计降水多方法融合与独立验证（2024训练/2025验证/2026测试）",
        "note": "核心重点灾种：已完成 9 城市 4 单模式 vs 5 融合策略消融实验与完整发布闭环",
    },
    {
        "code": "TYPHOON",
        "name": "台风",
        "tier": HAZARD_TIER_KEY,
        "status": HAZARD_STATUS_IMPLEMENTED,
        "indicator": "10 米最大风速",
        "unit": "m/s",
        "thresholds": [
            {"code": "BLUE", "label": "热带风暴", "value": 17.2, "level": "BLUE"},
            {"code": "YELLOW", "label": "强热带风暴", "value": 24.5, "level": "YELLOW"},
            {"code": "ORANGE", "label": "台风", "value": 32.7, "level": "ORANGE"},
        ],
        "data_sources": [
            "Open-Meteo ERA5 再分析历史极端台风个例（代理标签）",
            "外部上传 JSON 实时试算（m/s）",
        ],
        "judgement": "基于 10m 日最大风速（辅以阵风与最低海平面气压）按蒲福/热带气旋分级判定并转入正式预警闭环",
        "note": "重点灾种：已接入真实历史台风个例，支持外部试算、评估入库与预警审批发布闭环",
    },
    {
        "code": "SNOWSTORM",
        "name": "雪灾",
        "tier": HAZARD_TIER_KEY,
        "status": HAZARD_STATUS_IMPLEMENTED,
        "indicator": "24 小时累计降雪量",
        "unit": "cm",
        "thresholds": [
            {"code": "BLUE", "label": "大雪", "value": 5.0, "level": "BLUE"},
            {"code": "YELLOW", "label": "暴雪", "value": 10.0, "level": "YELLOW"},
            {"code": "ORANGE", "label": "大暴雪", "value": 20.0, "level": "ORANGE"},
        ],
        "data_sources": [
            "Open-Meteo ERA5 再分析历史暴雪个例（snowfall_sum，代理标签）",
            "外部上传 JSON 实时试算（cm）",
        ],
        "judgement": "基于 24 小时降雪深度增量（辅以日最低气温与最大风速）判定雪灾教学风险并流转预警闭环",
        "note": "重点灾种：已接入真实历史暴雪个例，支持外部试算、评估入库与预警审批发布闭环",
    },
    {
        "code": "THUNDERSTORM",
        "name": "雷电",
        "tier": HAZARD_TIER_KEY,
        "status": HAZARD_STATUS_IMPLEMENTED,
        "indicator": "日最大对流有效位能 (CAPE)",
        "unit": "J/kg",
        "thresholds": [
            {"code": "BLUE", "label": "较易发生", "value": 1000.0, "level": "BLUE"},
            {"code": "YELLOW", "label": "易发生", "value": 2000.0, "level": "YELLOW"},
            {"code": "ORANGE", "label": "极易发生", "value": 3000.0, "level": "ORANGE"},
        ],
        "data_sources": [
            "Open-Meteo Previous Runs 强对流历史个例（CAPE / 阵风 / 降水）",
            "外部上传 JSON 实时试算（J/kg）",
        ],
        "judgement": "基于日最大 CAPE 结合短时阵风与降水综合研判强对流/雷电潜势并生成正式预警",
        "note": "重点灾种：已接入真实强对流预报个例，支持外部试算、评估入库与预警审批发布闭环",
    },
    {
        "code": "DROUGHT",
        "name": "干旱",
        "tier": HAZARD_TIER_BASIC,
        "status": HAZARD_STATUS_BASIC,
        "indicator": "连续无有效降水日数",
        "unit": "天",
        "thresholds": [
            {"code": "YELLOW", "label": "轻旱", "value": 10.0, "level": "YELLOW"},
            {"code": "ORANGE", "label": "中旱", "value": 20.0, "level": "ORANGE"},
            {"code": "RED", "label": "重旱", "value": 30.0, "level": "RED"},
        ],
        "data_sources": ["累计无有效降水日数", "标准化降水指数 / 土壤墒情输入"],
        "judgement": "依据连续无有效降水日数及可配 SPI / 土壤湿度辅助指标执行基本阈值分级预测",
        "note": "基本预测灾种：支持典型情景预设、实时输入校验与教学等级预测",
    },
    {
        "code": "HEATWAVE",
        "name": "高温",
        "tier": HAZARD_TIER_BASIC,
        "status": HAZARD_STATUS_BASIC,
        "indicator": "日最高气温",
        "unit": "°C",
        "thresholds": [
            {"code": "YELLOW", "label": "高温", "value": 35.0, "level": "YELLOW"},
            {"code": "ORANGE", "label": "强高温", "value": 37.0, "level": "ORANGE"},
            {"code": "RED", "label": "特强高温", "value": 40.0, "level": "RED"},
        ],
        "data_sources": ["日最高气温观测 / 预报输入", "持续高温日数"],
        "judgement": "依据日最高气温（°C）及连续天数执行三级高温教学风险判定",
        "note": "基本预测灾种：支持典型情景预设、实时输入校验与教学等级预测",
    },
    {
        "code": "COLD_WAVE",
        "name": "低温",
        "tier": HAZARD_TIER_BASIC,
        "status": HAZARD_STATUS_BASIC,
        "indicator": "48 小时降温幅度",
        "unit": "°C",
        "thresholds": [
            {"code": "BLUE", "label": "寒潮蓝色", "value": 8.0, "level": "BLUE"},
            {"code": "YELLOW", "label": "寒潮黄色", "value": 10.0, "level": "YELLOW"},
            {"code": "ORANGE", "label": "寒潮橙色", "value": 12.0, "level": "ORANGE"},
        ],
        "data_sources": ["48 小时最低气温降幅", "过程最低气温"],
        "judgement": "依据 48 小时降温幅度（°C）结合过程最低气温执行寒潮低温教学风险判定",
        "note": "基本预测灾种：支持典型情景预设、实时输入校验与教学等级预测",
    },
    {
        "code": "HAIL_WIND",
        "name": "风雹",
        "tier": HAZARD_TIER_BASIC,
        "status": HAZARD_STATUS_BASIC,
        "indicator": "短时最大阵风",
        "unit": "m/s",
        "thresholds": [
            {"code": "BLUE", "label": "雷暴大风", "value": 17.2, "level": "BLUE"},
            {"code": "YELLOW", "label": "强风雹", "value": 20.8, "level": "YELLOW"},
            {"code": "ORANGE", "label": "极端风雹", "value": 24.5, "level": "ORANGE"},
        ],
        "data_sources": ["短时最大阵风", "冰雹直径 / 强对流参数"],
        "judgement": "依据短时最大阵风风速（m/s）及可选冰雹直径执行强风雹教学风险判定",
        "note": "基本预测灾种：支持典型情景预设、实时输入校验与教学等级预测",
    },
]

HAZARDS_BY_CODE: dict[str, dict] = {h["code"]: h for h in HAZARDS}
KEY_HAZARD_CODES: frozenset[str] = frozenset(h["code"] for h in HAZARDS if h["tier"] == HAZARD_TIER_KEY)
BASIC_HAZARD_CODES: frozenset[str] = frozenset(h["code"] for h in HAZARDS if h["tier"] == HAZARD_TIER_BASIC)


def get_hazard_spec(code: str) -> dict | None:
    return HAZARDS_BY_CODE.get(code)


def hazard_summary() -> dict:
    key_count = len(KEY_HAZARD_CODES)
    basic_count = len(BASIC_HAZARD_CODES)
    return {
        "total": len(HAZARDS),
        "implemented": key_count,
        "key": key_count,
        "basic": basic_count,
        # 兼容既有前端展示字段：将 4 个基本预测灾种同时保留在 framework 计数中直到 M3 前端全面升级
        "framework": basic_count,
    }
