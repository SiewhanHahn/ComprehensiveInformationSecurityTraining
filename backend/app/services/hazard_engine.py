# Copyright (c) 2026 谢文瀚(Wenhan Xie)、周嘉诣(Yijia Chou). All Rights Reserved.
# 版权所有，保留所有权利。仅限课程考核评阅，详见 LICENSE / Course evaluation only; see LICENSE.

"""重点灾种离线案例加载、只读外部 JSON 试算校验与研判评估入库。"""

from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..cities import CITIES, DEFAULT_MODELS
from ..deps import CurrentUser
from ..hazards import BASIC_HAZARD_CODES, KEY_HAZARD_CODES, get_hazard_spec
from ..models import HazardAssessment, WarningThreshold
from .audit import AuditContext

DATA_ROOT = Path(__file__).resolve().parents[3] / "data" / "sample"
KEY_CASES_PATH = DATA_ROOT / "hazards_key_cases.json"
REPLAY_SAMPLE_PATH = DATA_ROOT / "replay_sample.json"

HAZARD_VALUE_BOUNDS: dict[str, tuple[Decimal, Decimal]] = {
    "RAINSTORM": (Decimal("0"), Decimal("2000")),
    "TYPHOON": (Decimal("0"), Decimal("120")),
    "SNOWSTORM": (Decimal("0"), Decimal("300")),
    "THUNDERSTORM": (Decimal("0"), Decimal("10000")),
}

_QUANT = Decimal("0.001")
_CITY_CODE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,32}$")

_cases_cache_mtime: float | None = None
_cases_cache_data: dict | None = None
_replay_cache_mtime: float | None = None
_replay_cache_list: list[dict] | None = None


class HazardTrialError(ValueError):
    """安全、面向字段的试算校验异常（绝不回显原始输入数值）。"""


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(_QUANT, rounding=ROUND_HALF_UP)


def _validate_numeric(
    raw: Any,
    field: str,
    low: Decimal,
    high: Decimal,
    unit: str,
) -> Decimal:
    if type(raw) not in (int, float, Decimal):
        raise HazardTrialError(f"{field}：需要数值（{unit}）")
    amount = Decimal(str(raw))
    if not amount.is_finite() or not (low <= amount <= high) or amount.normalize().as_tuple().exponent < -3:
        raise HazardTrialError(f"{field}：应为 {low}–{high} {unit} 的有限数，最多三位小数")
    return _quantize(amount)


def _eval_thresholds(spec: dict, value: Decimal) -> tuple[str | None, str | None]:
    risk_level = None
    threshold_code = None
    for item in spec["thresholds"]:
        thr_val = Decimal(str(item["value"]))
        if value >= thr_val:
            risk_level = item.get("level") or item["code"]
            threshold_code = item["code"]
    return risk_level, threshold_code


def _load_key_cases_bundle() -> dict:
    global _cases_cache_mtime, _cases_cache_data
    if not KEY_CASES_PATH.exists():
        return {"cases": {}}
    mtime = KEY_CASES_PATH.stat().st_mtime
    if _cases_cache_data is not None and _cases_cache_mtime == mtime:
        return _cases_cache_data
    _cases_cache_data = json.loads(KEY_CASES_PATH.read_text(encoding="utf-8"))
    _cases_cache_mtime = mtime
    return _cases_cache_data


def _load_rainstorm_cases() -> list[dict]:
    global _replay_cache_mtime, _replay_cache_list
    if not REPLAY_SAMPLE_PATH.exists():
        return []
    mtime = REPLAY_SAMPLE_PATH.stat().st_mtime
    if _replay_cache_list is not None and _replay_cache_mtime == mtime:
        return _replay_cache_list

    spec = get_hazard_spec("RAINSTORM")
    assert spec is not None
    raw = json.loads(REPLAY_SAMPLE_PATH.read_text(encoding="utf-8"))
    rows: list[dict] = []
    for day in raw.get("days", []):
        models = day.get("models") or {}
        if not set(DEFAULT_MODELS).issubset(set(models)) or any(models.get(m) is None for m in DEFAULT_MODELS):
            continue
        vals = [Decimal(str(models[m])) for m in DEFAULT_MODELS]
        fused = _quantize(sum(vals, Decimal(0)) / Decimal(len(vals)))
        if fused < Decimal("10"):
            continue
        risk_level, threshold_code = _eval_thresholds(spec, fused)
        city_code = day["city_code"]
        city_name = CITIES.get(city_code, city_code)
        rows.append(
            {
                "case_id": f"RAINSTORM-{day['valid_date'].replace('-', '')}-{city_code}",
                "hazard_type": "RAINSTORM",
                "city_code": city_code,
                "city_name": city_name,
                "valid_date": day["valid_date"],
                "event_note": f"{city_name}四模式等权融合达标历史样本（{day['valid_date']}）",
                "source_mode": "REPLAY_SAMPLE",
                "indicator_name": spec["indicator"],
                "indicator_unit": spec["unit"],
                "indicator_value": float(fused),
                "risk_level": risk_level,
                "suggested_threshold_code": threshold_code,
                "auxiliary": {
                    "models_mm": {m: float(models[m]) for m in DEFAULT_MODELS},
                    "proxy_label_mm": day.get("proxy_label_mm"),
                },
                "provenance": {
                    "provider": "Open-Meteo Previous Runs + ERA5 (Frozen Replay Sample)",
                    "proxy_disclaimer": "ERA5 再分析仅作代理标签，非气象站地面实测真值。",
                },
            }
        )
    rows.sort(key=lambda item: item["indicator_value"], reverse=True)
    _replay_cache_list = rows[:12]
    _replay_cache_mtime = mtime
    return _replay_cache_list


def list_key_cases(hazard_code: str) -> list[dict]:
    if hazard_code not in KEY_HAZARD_CODES:
        raise HTTPException(status_code=404, detail="NOT_FOUND")
    if hazard_code == "RAINSTORM":
        return _load_rainstorm_cases()
    bundle = _load_key_cases_bundle()
    return list((bundle.get("cases") or {}).get(hazard_code, []))


def _find_case(hazard_code: str, case_id: str) -> dict | None:
    for item in list_key_cases(hazard_code):
        if item.get("case_id") == case_id:
            return item
    return None


def evaluate_key_trial(hazard_code: str, dataset: Any, threshold_code: str) -> dict:
    """对外部上传的重点灾种 JSON 执行严格校验与只读风险判定。"""
    if hazard_code not in KEY_HAZARD_CODES:
        raise HTTPException(status_code=404, detail="NOT_FOUND")
    spec = get_hazard_spec(hazard_code)
    assert spec is not None
    thr_map = {t["code"]: t for t in spec["thresholds"]}
    if threshold_code not in thr_map:
        raise HTTPException(status_code=404, detail="NOT_FOUND")
    selected_thr = thr_map[threshold_code]
    selected_val = Decimal(str(selected_thr["value"]))
    low, high = HAZARD_VALUE_BOUNDS[hazard_code]
    unit = spec["unit"]

    if not isinstance(dataset, dict) or type(dataset.get("schema_version")) is not int or dataset["schema_version"] != 1:
        raise HazardTrialError("schema_version：需要版本 1 的 JSON 模板")
    if dataset.get("hazard_type") != hazard_code:
        raise HazardTrialError(f"hazard_type：应为 {hazard_code}")
    if set(dataset) - {"schema_version", "hazard_type", "rows"}:
        raise HazardTrialError("文件包含未知字段，请使用对应灾种模板")

    rows = dataset.get("rows")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 200:
        raise HazardTrialError("rows：每批需要 1–200 条记录")

    seen: set[tuple[str, str]] = set()
    output: list[dict] = []
    allowed_row_keys = {
        "city",
        "valid_date",
        "indicator_value",
        "auxiliary",
        "reference_value",
        "reference_type",
    }

    for idx, row in enumerate(rows, 1):
        prefix = f"第 {idx} 行"
        if not isinstance(row, dict):
            raise HazardTrialError(f"{prefix}：需要 JSON 对象")
        if set(row) - allowed_row_keys:
            raise HazardTrialError(f"{prefix}：未知字段，请与模板列名对照")

        city = row.get("city")
        day = row.get("valid_date")
        if not isinstance(city, str) or not 1 <= len(city.strip()) <= 64:
            raise HazardTrialError(f"{prefix} city：请填写 1–64 字的城市名")
        city = city.strip()
        if not city.isprintable():
            raise HazardTrialError(f"{prefix} city：城市名包含不可显示字符")

        try:
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except (TypeError, ValueError):
            raise HazardTrialError(f"{prefix} valid_date：需要有效 UTC 日期 YYYY-MM-DD") from None

        if (city, day) in seen:
            raise HazardTrialError(f"{prefix}：城市和日期重复")
        seen.add((city, day))

        if "indicator_value" not in row:
            raise HazardTrialError(f"{prefix} indicator_value：缺少主研判指标值（{unit}）")
        val = _validate_numeric(row.get("indicator_value"), f"{prefix} indicator_value", low, high, unit)

        aux = row.get("auxiliary")
        safe_aux: dict[str, Any] | None = None
        if aux is not None:
            if not isinstance(aux, dict) or len(aux) > 10:
                raise HazardTrialError(f"{prefix} auxiliary：需为不超过 10 项的 JSON 对象")
            safe_aux = {}
            for ak, av in aux.items():
                if not isinstance(ak, str) or not 1 <= len(ak) <= 48:
                    raise HazardTrialError(f"{prefix} auxiliary：键名不合法")
                if av is None or isinstance(av, (bool, str, int, float)):
                    if isinstance(av, float) and not Decimal(str(av)).is_finite():
                        raise HazardTrialError(f"{prefix} auxiliary.{ak}：存在非有限数值")
                    safe_aux[ak] = av
                elif isinstance(av, Decimal):
                    if not av.is_finite():
                        raise HazardTrialError(f"{prefix} auxiliary.{ak}：存在非有限数值")
                    safe_aux[ak] = float(av)
                else:
                    raise HazardTrialError(f"{prefix} auxiliary.{ak}：仅支持标量辅助字段")

        ref_raw = row.get("reference_value")
        ref_kind = row.get("reference_type")
        ref_val: Decimal | None = None
        if ref_raw is not None or ref_kind is not None:
            if ref_kind not in ("ERA5_PROXY", "STATION_OBS"):
                raise HazardTrialError(f"{prefix} reference_type：应为 ERA5_PROXY 或 STATION_OBS")
            ref_val = _validate_numeric(ref_raw, f"{prefix} reference_value", low, high, unit)

        row_risk, _ = _eval_thresholds(spec, val)
        threshold_hit = val >= selected_val
        output.append(
            {
                "city": city,
                "valid_date": day,
                "indicator_value": float(val),
                "indicator_unit": unit,
                "threshold_hit": threshold_hit,
                "risk_level": row_risk,
                "auxiliary": safe_aux,
                "reference_value": float(ref_val) if ref_val is not None else None,
                "reference_type": ref_kind,
                "reference_hit": (ref_val >= selected_val) if ref_val is not None else None,
            }
        )

    return {
        "hazard_type": hazard_code,
        "hazard_name": spec["name"],
        "indicator_name": spec["indicator"],
        "indicator_unit": unit,
        "threshold_code": selected_thr["code"],
        "threshold_label": selected_thr["label"],
        "threshold_value": float(selected_val),
        "rows": output,
    }


def create_assessment_record(
    db: Session,
    hazard_code: str,
    payload: Any,
    current: CurrentUser,
    audit: AuditContext,
) -> HazardAssessment:
    """保存重点灾种研判评估快照（只 flush，由路由统一 commit）。"""
    if hazard_code not in KEY_HAZARD_CODES:
        raise HTTPException(status_code=400, detail="HAZARD_NOT_KEY")
    spec = get_hazard_spec(hazard_code)
    assert spec is not None

    threshold_row = db.scalar(
        select(WarningThreshold).where(
            WarningThreshold.hazard_type == hazard_code,
            WarningThreshold.code == payload.threshold_code,
            WarningThreshold.is_active.is_(True),
        )
    )
    if threshold_row is None:
        raise HTTPException(status_code=404, detail="NOT_FOUND")

    low, high = HAZARD_VALUE_BOUNDS[hazard_code]
    unit = spec["unit"]

    if payload.case_id:
        case = _find_case(hazard_code, payload.case_id)
        if case is None:
            raise HTTPException(status_code=404, detail="NOT_FOUND")
        city_code = str(case["city_code"])[:32]
        city_name = str(case["city_name"])[:64]
        valid_date_obj = date.fromisoformat(case["valid_date"])
        source_mode = str(payload.source_mode or case.get("source_mode") or "ERA5_ARCHIVE")[:32]
        raw_value = payload.indicator_value if payload.indicator_value is not None else case["indicator_value"]
        aux_payload: dict[str, Any] = {
            "case_id": case["case_id"],
            "event_note": case.get("event_note"),
            "auxiliary": payload.auxiliary if payload.auxiliary is not None else case.get("auxiliary"),
            "provenance": case.get("provenance"),
        }
    else:
        if not payload.city_name or payload.valid_date is None or payload.indicator_value is None:
            raise HTTPException(status_code=422, detail="VALIDATION_ERROR")
        city_name = payload.city_name.strip()
        raw_city_code = (payload.city_code or "").strip().upper()
        if raw_city_code and _CITY_CODE_RE.match(raw_city_code):
            city_code = raw_city_code
        else:
            city_code = "EXT_CUSTOM"
        valid_date_obj = payload.valid_date
        source_mode = str(payload.source_mode or "EXTERNAL_TRIAL")[:32]
        raw_value = payload.indicator_value
        aux_payload = {
            "auxiliary": payload.auxiliary or {},
            "note": payload.note,
        }

    try:
        quant_value = _validate_numeric(raw_value, "indicator_value", low, high, unit)
    except HazardTrialError as exc:
        raise HTTPException(status_code=422, detail="VALIDATION_ERROR") from exc

    # 严格按所选阈值判定是否达到风险等级：未达到所选阈值记为 None
    risk_level: str | None = threshold_row.level if quant_value >= threshold_row.threshold_mm else None

    row = HazardAssessment(
        hazard_type=hazard_code,
        city_code=city_code,
        city_name=city_name,
        valid_date=valid_date_obj,
        indicator_name=spec["indicator"],
        indicator_unit=unit,
        indicator_value=quant_value,
        risk_level=risk_level,
        threshold_code=threshold_row.code,
        source_mode=source_mode,
        payload_json=aux_payload,
        created_by=current.id,
    )
    db.add(row)
    db.flush()
    audit.record(
        "HAZARD_ASSESSMENT_CREATE",
        resource_type="hazard_assessment",
        resource_id=str(row.id),
        reason=f"{hazard_code}:{city_name}:{valid_date_obj}:{quant_value}{unit}",
    )
    return row


def get_assessment_record(db: Session, assessment_id: int) -> HazardAssessment:
    row = db.get(HazardAssessment, assessment_id)
    if row is None:
        raise HTTPException(status_code=404, detail="NOT_FOUND")
    return row


BASIC_BOUNDARY_NOTE = (
    "本结果为教学规则阈值预测，仅依据输入指标与教学阈值计算，不写入正式预警表，"
    "不代表气象台监测实况，亦不替代国家气象台官方预警信号。"
)

BASIC_HAZARD_CONFIGS: dict[str, dict[str, Any]] = {
    "DROUGHT": {
        "primary_field": "consecutive_dry_days",
        "fields": [
            {
                "name": "consecutive_dry_days",
                "label": "连续无有效降水日数",
                "unit": "天",
                "required": True,
                "min": 0,
                "max": 365,
                "step": 0.5,
                "hint": "轻旱≥10天，中旱≥20天，重旱≥30天",
            },
            {
                "name": "spi_30d",
                "label": "30 天标准化降水指数 (SPI)",
                "unit": "无量纲",
                "required": False,
                "min": -5,
                "max": 5,
                "step": 0.1,
                "hint": "负值越小越干旱（如 ≤ -1.5 表示重度偏干）",
            },
            {
                "name": "soil_moisture_pct",
                "label": "耕作层土壤相对湿度",
                "unit": "%",
                "required": False,
                "min": 0,
                "max": 100,
                "step": 1,
                "hint": "低于 40% 提示浅层土壤缺墒",
            },
        ],
        "presets": [
            {
                "key": "NORMAL",
                "label": "正常情景（未达阈值）",
                "summary": "西安 · 连旱 5 天",
                "inputs": {"city_name": "西安", "consecutive_dry_days": 5, "spi_30d": -0.2, "soil_moisture_pct": 62},
            },
            {
                "key": "BOUNDARY",
                "label": "临界触发（轻旱边界）",
                "summary": "郑州 · 连旱 10.0 天",
                "inputs": {"city_name": "郑州", "consecutive_dry_days": 10, "spi_30d": -1.1, "soil_moisture_pct": 44},
            },
            {
                "key": "HIGH_RISK",
                "label": "高风险情景（重旱）",
                "summary": "昆明 · 连旱 32 天",
                "inputs": {"city_name": "昆明", "consecutive_dry_days": 32, "spi_30d": -2.3, "soil_moisture_pct": 24},
            },
        ],
        "advice_by_level": {
            None: "连续无有效降水日数低于 10 天，墒情总体平稳，建议维持常规气象与水文监测。",
            "YELLOW": "达到轻旱教学阈值，建议关注农田墒情变化并做好节水蓄水预案。",
            "ORANGE": "达到中旱教学阈值，建议加密库塘蓄水监测并实施阶段性农业抗旱灌溉。",
            "RED": "达到重旱教学阈值，建议启动抗旱保供水调度并重点保障城乡生活用水与林火防范。",
        },
    },
    "HEATWAVE": {
        "primary_field": "max_temp_c",
        "fields": [
            {
                "name": "max_temp_c",
                "label": "日最高气温",
                "unit": "°C",
                "required": True,
                "min": -50,
                "max": 60,
                "step": 0.1,
                "hint": "高温≥35.0°C，强高温≥37.0°C，特强高温≥40.0°C",
            },
            {
                "name": "consecutive_days",
                "label": "持续高温日数",
                "unit": "天",
                "required": False,
                "min": 1,
                "max": 60,
                "step": 1,
                "hint": "持续 3 天以上热积聚效应更显著",
            },
            {
                "name": "relative_humidity_pct",
                "label": "午后相对湿度",
                "unit": "%",
                "required": False,
                "min": 0,
                "max": 100,
                "step": 1,
                "hint": "高湿环境可明显增加体感闷热风险",
            },
        ],
        "presets": [
            {
                "key": "NORMAL",
                "label": "正常情景（未达阈值）",
                "summary": "武汉 · 最高温 31.5°C",
                "inputs": {"city_name": "武汉", "max_temp_c": 31.5, "consecutive_days": 1, "relative_humidity_pct": 55},
            },
            {
                "key": "BOUNDARY",
                "label": "临界触发（高温边界）",
                "summary": "长沙 · 最高温 35.0°C",
                "inputs": {"city_name": "长沙", "max_temp_c": 35.0, "consecutive_days": 3, "relative_humidity_pct": 62},
            },
            {
                "key": "HIGH_RISK",
                "label": "高风险情景（特强高温）",
                "summary": "重庆 · 最高温 41.2°C",
                "inputs": {"city_name": "重庆", "max_temp_c": 41.2, "consecutive_days": 6, "relative_humidity_pct": 48},
            },
        ],
        "advice_by_level": {
            None: "日最高气温低于 35.0°C，未触发高温教学预警，建议保持常态防暑提示。",
            "YELLOW": "达到高温黄色教学阈值，建议错峰开展户外作业并注意补水降温。",
            "ORANGE": "达到强高温橙色教学阈值，建议缩减午后高温时段露天作业，重点关注电网迎峰度夏负荷。",
            "RED": "达到特强高温红色教学阈值，建议停止高热时段户外重体力作业并加强老幼人群防暑救助。",
        },
    },
    "COLD_WAVE": {
        "primary_field": "temp_drop_48h_c",
        "fields": [
            {
                "name": "temp_drop_48h_c",
                "label": "48 小时降温幅度",
                "unit": "°C",
                "required": True,
                "min": 0,
                "max": 40,
                "step": 0.1,
                "hint": "寒潮蓝色≥8.0°C，黄色≥10.0°C，橙色≥12.0°C",
            },
            {
                "name": "min_temp_c",
                "label": "过程最低气温",
                "unit": "°C",
                "required": False,
                "min": -60,
                "max": 35,
                "step": 0.5,
                "hint": "低于 0°C 易伴随道路结冰与设施农业冻害",
            },
            {
                "name": "wind_scale",
                "label": "伴随偏北风力",
                "unit": "级",
                "required": False,
                "min": 0,
                "max": 17,
                "step": 1,
                "hint": "强风冷效应会加大风寒体感",
            },
        ],
        "presets": [
            {
                "key": "NORMAL",
                "label": "正常情景（未达阈值）",
                "summary": "北京 · 降温 4.5°C",
                "inputs": {"city_name": "北京", "temp_drop_48h_c": 4.5, "min_temp_c": 3.0, "wind_scale": 3},
            },
            {
                "key": "BOUNDARY",
                "label": "临界触发（蓝色边界）",
                "summary": "济南 · 降温 8.0°C",
                "inputs": {"city_name": "济南", "temp_drop_48h_c": 8.0, "min_temp_c": -1.5, "wind_scale": 5},
            },
            {
                "key": "HIGH_RISK",
                "label": "高风险情景（寒潮橙色）",
                "summary": "沈阳 · 降温 13.5°C",
                "inputs": {"city_name": "沈阳", "temp_drop_48h_c": 13.5, "min_temp_c": -18.0, "wind_scale": 7},
            },
        ],
        "advice_by_level": {
            None: "48 小时降温幅度低于 8.0°C，未达寒潮教学阈值，建议常规关注早晚温差变化。",
            "BLUE": "达到寒潮蓝色教学阈值，建议加固设施大棚并提醒公众添衣防寒。",
            "YELLOW": "达到寒潮黄色教学阈值，建议加强供暖、供水管网防冻巡检与交通防滑提示。",
            "ORANGE": "达到寒潮橙色教学阈值，建议启动供热电网负荷应急保障，严防强降温引发低温冻害。",
        },
    },
    "HAIL_WIND": {
        "primary_field": "max_gust_ms",
        "fields": [
            {
                "name": "max_gust_ms",
                "label": "短时最大阵风",
                "unit": "m/s",
                "required": True,
                "min": 0,
                "max": 100,
                "step": 0.1,
                "hint": "雷暴大风≥17.2m/s（8级），强风雹≥20.8m/s（9级），极端风雹≥24.5m/s（10级）",
            },
            {
                "name": "hail_diameter_mm",
                "label": "观测/潜势冰雹直径",
                "unit": "mm",
                "required": False,
                "min": 0,
                "max": 150,
                "step": 1,
                "hint": "直径 ≥ 20 mm 易对露天车辆及农作物造成破坏",
            },
            {
                "name": "hourly_rain_mm",
                "label": "小时短时强降水",
                "unit": "mm",
                "required": False,
                "min": 0,
                "max": 300,
                "step": 1,
                "hint": "强风雹常伴随短时强对流降雨",
            },
        ],
        "presets": [
            {
                "key": "NORMAL",
                "label": "正常情景（未达阈值）",
                "summary": "成都 · 阵风 11.4 m/s",
                "inputs": {"city_name": "成都", "max_gust_ms": 11.4, "hail_diameter_mm": 0, "hourly_rain_mm": 6},
            },
            {
                "key": "BOUNDARY",
                "label": "临界触发（雷暴大风边界）",
                "summary": "南京 · 阵风 17.2 m/s",
                "inputs": {"city_name": "南京", "max_gust_ms": 17.2, "hail_diameter_mm": 10, "hourly_rain_mm": 22},
            },
            {
                "key": "HIGH_RISK",
                "label": "高风险情景（极端风雹）",
                "summary": "合肥 · 阵风 26.8 m/s",
                "inputs": {"city_name": "合肥", "max_gust_ms": 26.8, "hail_diameter_mm": 30, "hourly_rain_mm": 45},
            },
        ],
        "advice_by_level": {
            None: "短时最大阵风低于 17.2 m/s，未触发风雹教学阈值，保持常规对流监测即可。",
            "BLUE": "达到雷暴大风蓝色教学阈值，建议收回高空悬挂物并提示户外人员避开广告牌与临时构筑物。",
            "YELLOW": "达到强风雹黄色教学阈值，建议停止露天高空作业，加强农业果园防雹网与电力线路巡查。",
            "ORANGE": "达到极端风雹橙色教学阈值，建议立即组织户外人员进入坚固建筑物躲避，严防大风冰雹致灾。",
        },
    },
}


def list_basic_presets(hazard_code: str) -> dict[str, Any]:
    if hazard_code not in BASIC_HAZARD_CODES:
        raise HTTPException(status_code=404, detail="NOT_FOUND")
    spec = get_hazard_spec(hazard_code)
    cfg = BASIC_HAZARD_CONFIGS[hazard_code]
    assert spec is not None
    return {
        "hazard_type": hazard_code,
        "hazard_name": spec["name"],
        "indicator_name": spec["indicator"],
        "indicator_unit": spec["unit"],
        "primary_field": cfg["primary_field"],
        "thresholds": spec["thresholds"],
        "fields": cfg["fields"],
        "presets": cfg["presets"],
        "boundary_note": BASIC_BOUNDARY_NOTE,
    }


def predict_basic_hazard(hazard_code: str, payload: Any) -> dict[str, Any]:
    """配置驱动的 4 类基本灾种在线分级预测与严格边界校验（只读，不落业务表）。"""
    if hazard_code not in BASIC_HAZARD_CODES:
        raise HTTPException(status_code=404, detail="NOT_FOUND")
    spec = get_hazard_spec(hazard_code)
    cfg = BASIC_HAZARD_CONFIGS[hazard_code]
    assert spec is not None

    if not isinstance(payload, dict):
        raise HazardTrialError("请求体需要为 JSON 对象")

    field_map = {f["name"]: f for f in cfg["fields"]}
    allowed_keys = set(field_map) | {"city_name"}
    unknown = sorted(set(payload) - allowed_keys)
    if unknown:
        raise HazardTrialError(f"包含未知字段：{', '.join(unknown)}")

    city_name: str | None = None
    if "city_name" in payload and payload["city_name"] is not None:
        raw_city = payload["city_name"]
        if not isinstance(raw_city, str) or not 1 <= len(raw_city.strip()) <= 64:
            raise HazardTrialError("city_name：请填写 1–64 字的城市或区域名称")
        cleaned_city = raw_city.strip()
        if not cleaned_city.isprintable():
            raise HazardTrialError("city_name：包含不可显示字符")
        city_name = cleaned_city

    primary_field = cfg["primary_field"]
    if primary_field not in payload or payload[primary_field] is None:
        p_label = field_map[primary_field]["label"]
        raise HazardTrialError(f"{primary_field}：缺少主指标「{p_label}」")

    parsed_inputs: dict[str, float] = {}
    for fname, fmeta in field_map.items():
        if fname not in payload or payload[fname] is None:
            continue
        val = _validate_numeric(
            payload[fname],
            f"{fname}（{fmeta['label']}）",
            Decimal(str(fmeta["min"])),
            Decimal(str(fmeta["max"])),
            fmeta["unit"],
        )
        parsed_inputs[fname] = float(val)

    primary_dec = Decimal(str(parsed_inputs[primary_field]))
    # 使用 Decimal 精确重算以保证边界无浮点误差
    primary_dec = _validate_numeric(
        payload[primary_field],
        primary_field,
        Decimal(str(field_map[primary_field]["min"])),
        Decimal(str(field_map[primary_field]["max"])),
        spec["unit"],
    )

    risk_level, threshold_code = _eval_thresholds(spec, primary_dec)
    matched_threshold = next((t for t in spec["thresholds"] if t["code"] == threshold_code), None)
    next_threshold = None
    for t in spec["thresholds"]:
        thr_val = Decimal(str(t["value"]))
        if primary_dec < thr_val:
            next_threshold = {
                "code": t["code"],
                "label": t["label"],
                "value": float(thr_val),
                "gap": float(_quantize(thr_val - primary_dec)),
                "unit": spec["unit"],
            }
            break

    auxiliary_notes: list[str] = []
    if hazard_code == "DROUGHT":
        if "spi_30d" in parsed_inputs and parsed_inputs["spi_30d"] <= -1.5:
            auxiliary_notes.append(f"30 天 SPI={parsed_inputs['spi_30d']}（≤ -1.5，重度气象偏干）")
        if "soil_moisture_pct" in parsed_inputs and parsed_inputs["soil_moisture_pct"] < 40:
            auxiliary_notes.append(f"土壤相对湿度 {parsed_inputs['soil_moisture_pct']}%（< 40%，浅层缺墒）")
    elif hazard_code == "HEATWAVE":
        if "consecutive_days" in parsed_inputs and parsed_inputs["consecutive_days"] >= 3:
            auxiliary_notes.append(f"连续高温 {int(parsed_inputs['consecutive_days'])} 天（热积聚效应显著）")
        if "relative_humidity_pct" in parsed_inputs and parsed_inputs["relative_humidity_pct"] >= 60:
            auxiliary_notes.append(f"午后相对湿度 {parsed_inputs['relative_humidity_pct']}%（湿热体感加重）")
    elif hazard_code == "COLD_WAVE":
        if "min_temp_c" in parsed_inputs and parsed_inputs["min_temp_c"] <= 0:
            auxiliary_notes.append(f"过程最低温 {parsed_inputs['min_temp_c']}°C（≤ 0°C，存在结冰冻害风险）")
        if "wind_scale" in parsed_inputs and parsed_inputs["wind_scale"] >= 6:
            auxiliary_notes.append(f"伴随 {int(parsed_inputs['wind_scale'])} 级偏北风（风寒叠加明显）")
    elif hazard_code == "HAIL_WIND":
        if "hail_diameter_mm" in parsed_inputs and parsed_inputs["hail_diameter_mm"] >= 20:
            auxiliary_notes.append(f"冰雹直径 {parsed_inputs['hail_diameter_mm']} mm（≥ 20 mm，需防物理砸伤）")
        if "hourly_rain_mm" in parsed_inputs and parsed_inputs["hourly_rain_mm"] >= 20:
            auxiliary_notes.append(f"小时降水 {parsed_inputs['hourly_rain_mm']} mm（伴随短时强降水）")

    return {
        "hazard_type": hazard_code,
        "hazard_name": spec["name"],
        "city_name": city_name,
        "indicator_name": spec["indicator"],
        "indicator_unit": spec["unit"],
        "indicator_value": float(primary_dec),
        "risk_level": risk_level,
        "threshold_code": threshold_code,
        "matched_threshold": matched_threshold,
        "next_threshold": next_threshold,
        "inputs": parsed_inputs,
        "auxiliary_notes": auxiliary_notes,
        "advice": cfg["advice_by_level"].get(risk_level, cfg["advice_by_level"][None]),
        "boundary_note": BASIC_BOUNDARY_NOTE,
    }
