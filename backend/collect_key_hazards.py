"""采集并冻结 3 个新增重点灾种（台风、雪灾、雷电）的可溯源历史典型案例。

仅使用 Python 标准库请求 Open-Meteo Archive (ERA5) 与 Previous Runs API，
将结果写入 ``data/sample/hazards_key_cases.json``，供离线演示、单元测试与答辩使用。
所有数值均直接来自 API 返回并附带原始请求 URL 与响应 SHA-256 校验码，绝不伪造或插补数据。
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from backend.app.hazards import get_hazard_spec

OUT = Path(__file__).resolve().parents[1] / "data/sample/hazards_key_cases.json"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"


def _fetch_json(base_url: str, params: dict[str, str]) -> tuple[dict, dict]:
    url = base_url + "?" + urlencode(params)
    with urlopen(url, timeout=45) as resp:
        raw = resp.read()
    payload = json.loads(raw.decode("utf-8"))
    meta = {
        "url": url,
        "sha256_response": sha256(raw).hexdigest(),
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    return payload, meta


def _eval_thresholds(hazard_code: str, value: float) -> tuple[str | None, str | None]:
    spec = get_hazard_spec(hazard_code)
    assert spec is not None
    matched_level = None
    matched_code = None
    for item in spec["thresholds"]:
        if value >= float(item["value"]):
            matched_level = item["level"]
            matched_code = item["code"]
    return matched_level, matched_code


def _window_dates(center_iso: str) -> tuple[str, str]:
    d = date.fromisoformat(center_iso)
    return (d - timedelta(days=1)).isoformat(), (d + timedelta(days=1)).isoformat()


def _collect_typhoon_case(
    case_id: str,
    city_code: str,
    city_name: str,
    lat: float,
    lon: float,
    center_date: str,
    event_note: str,
) -> dict:
    start_d, end_d = _window_dates(center_date)
    payload, meta = _fetch_json(
        ARCHIVE_URL,
        {
            "latitude": f"{lat:.2f}",
            "longitude": f"{lon:.2f}",
            "start_date": start_d,
            "end_date": end_d,
            "daily": "wind_speed_10m_max,wind_gusts_10m_max,precipitation_sum",
            "hourly": "pressure_msl",
            "wind_speed_unit": "ms",
            "timezone": "GMT",
        },
    )
    daily = payload["daily"]
    times = daily["time"]
    winds = daily["wind_speed_10m_max"]
    gusts = daily["wind_gusts_10m_max"]
    precips = daily["precipitation_sum"]
    if any(v is None for v in winds):
        raise ValueError(f"TYPHOON {case_id}: wind_speed_10m_max 存在空值")

    best_idx = max(range(len(winds)), key=lambda i: float(winds[i]))
    best_day = times[best_idx]
    wind_val = round(float(winds[best_idx]), 3)
    gust_val = round(float(gusts[best_idx]), 3) if gusts[best_idx] is not None else None
    precip_val = round(float(precips[best_idx]), 3) if precips[best_idx] is not None else None

    hourly_times = payload["hourly"]["time"]
    hourly_msl = payload["hourly"]["pressure_msl"]
    day_msl = [
        float(val)
        for ts, val in zip(hourly_times, hourly_msl)
        if ts.startswith(best_day) and val is not None
    ]
    min_msl = round(min(day_msl), 2) if day_msl else None

    risk_level, threshold_code = _eval_thresholds("TYPHOON", wind_val)
    return {
        "case_id": case_id,
        "hazard_type": "TYPHOON",
        "city_code": city_code,
        "city_name": city_name,
        "latitude": lat,
        "longitude": lon,
        "valid_date": best_day,
        "event_note": event_note,
        "source_mode": "ERA5_ARCHIVE",
        "indicator_name": "10 米最大风速",
        "indicator_unit": "m/s",
        "indicator_value": wind_val,
        "risk_level": risk_level,
        "suggested_threshold_code": threshold_code,
        "auxiliary": {
            "wind_gusts_10m_max_ms": gust_val,
            "precipitation_sum_mm": precip_val,
            "min_pressure_msl_hpa": min_msl,
        },
        "provenance": {
            "provider": "Open-Meteo Archive (Copernicus ERA5)",
            "proxy_disclaimer": "ERA5 再分析网格代理值，非气象站实测风速，也不替代官方台风预警。",
            **meta,
        },
    }


def _collect_snowstorm_case(
    case_id: str,
    city_code: str,
    city_name: str,
    lat: float,
    lon: float,
    center_date: str,
    event_note: str,
) -> dict:
    start_d, end_d = _window_dates(center_date)
    payload, meta = _fetch_json(
        ARCHIVE_URL,
        {
            "latitude": f"{lat:.2f}",
            "longitude": f"{lon:.2f}",
            "start_date": start_d,
            "end_date": end_d,
            "daily": "snowfall_sum,temperature_2m_min,wind_speed_10m_max,precipitation_sum",
            "wind_speed_unit": "ms",
            "timezone": "GMT",
        },
    )
    daily = payload["daily"]
    times = daily["time"]
    snows = daily["snowfall_sum"]
    tmins = daily["temperature_2m_min"]
    winds = daily["wind_speed_10m_max"]
    precips = daily["precipitation_sum"]
    if any(v is None for v in snows):
        raise ValueError(f"SNOWSTORM {case_id}: snowfall_sum 存在空值")

    best_idx = max(range(len(snows)), key=lambda i: float(snows[i]))
    snow_val = round(float(snows[best_idx]), 3)
    risk_level, threshold_code = _eval_thresholds("SNOWSTORM", snow_val)
    return {
        "case_id": case_id,
        "hazard_type": "SNOWSTORM",
        "city_code": city_code,
        "city_name": city_name,
        "latitude": lat,
        "longitude": lon,
        "valid_date": times[best_idx],
        "event_note": event_note,
        "source_mode": "ERA5_ARCHIVE",
        "indicator_name": "24 小时累计降雪量",
        "indicator_unit": "cm",
        "indicator_value": snow_val,
        "risk_level": risk_level,
        "suggested_threshold_code": threshold_code,
        "auxiliary": {
            "temperature_2m_min_c": round(float(tmins[best_idx]), 2) if tmins[best_idx] is not None else None,
            "wind_speed_10m_max_ms": round(float(winds[best_idx]), 2) if winds[best_idx] is not None else None,
            "precipitation_sum_mm": round(float(precips[best_idx]), 2) if precips[best_idx] is not None else None,
        },
        "provenance": {
            "provider": "Open-Meteo Archive (Copernicus ERA5)",
            "proxy_disclaimer": "ERA5 再分析网格代理值，非气象站雪深观测真值，仅用于教学研判。",
            **meta,
        },
    }


def _collect_thunderstorm_case(
    case_id: str,
    city_code: str,
    city_name: str,
    lat: float,
    lon: float,
    center_date: str,
    event_note: str,
) -> dict:
    start_d, end_d = _window_dates(center_date)
    payload, meta = _fetch_json(
        PREVIOUS_RUNS_URL,
        {
            "latitude": f"{lat:.2f}",
            "longitude": f"{lon:.2f}",
            "start_date": start_d,
            "end_date": end_d,
            "hourly": "cape,precipitation,wind_gusts_10m",
            "wind_speed_unit": "ms",
            "timezone": "GMT",
        },
    )
    hourly = payload["hourly"]
    times = hourly["time"]
    capes = hourly["cape"]
    precips = hourly["precipitation"]
    gusts = hourly["wind_gusts_10m"]

    by_day: dict[str, dict] = {}
    for ts, c, p, g in zip(times, capes, precips, gusts):
        day = ts[:10]
        bucket = by_day.setdefault(day, {"capes": [], "precips": [], "gusts": []})
        if c is not None:
            bucket["capes"].append(float(c))
        if p is not None:
            bucket["precips"].append(float(p))
        if g is not None:
            bucket["gusts"].append(float(g))

    valid_days = {d: b for d, b in by_day.items() if b["capes"]}
    if not valid_days:
        raise ValueError(f"THUNDERSTORM {case_id}: CAPE 数据全部为空")

    best_day = max(valid_days, key=lambda d: max(valid_days[d]["capes"]))
    day_bucket = valid_days[best_day]
    cape_val = round(max(day_bucket["capes"]), 3)
    risk_level, threshold_code = _eval_thresholds("THUNDERSTORM", cape_val)
    return {
        "case_id": case_id,
        "hazard_type": "THUNDERSTORM",
        "city_code": city_code,
        "city_name": city_name,
        "latitude": lat,
        "longitude": lon,
        "valid_date": best_day,
        "event_note": event_note,
        "source_mode": "PREVIOUS_RUNS_FORECAST",
        "indicator_name": "日最大对流有效位能 (CAPE)",
        "indicator_unit": "J/kg",
        "indicator_value": cape_val,
        "risk_level": risk_level,
        "suggested_threshold_code": threshold_code,
        "auxiliary": {
            "daily_precip_sum_mm": round(sum(day_bucket["precips"]), 2) if day_bucket["precips"] else None,
            "max_wind_gusts_10m_ms": round(max(day_bucket["gusts"]), 2) if day_bucket["gusts"] else None,
        },
        "provenance": {
            "provider": "Open-Meteo Previous Runs (Hourly Forecast)",
            "proxy_disclaimer": "数值模式预报强对流指标，非闪电定位网实测数据，仅用于教学风险判定。",
            **meta,
        },
    }


def main() -> None:
    typhoon_specs = [
        ("TYPHOON-20240906-HAIKOU", "HAIKOU", "海口", 20.04, 110.20, "2024-09-06", "2024年第11号超强台风“摩羯”登陆影响海南"),
        ("TYPHOON-20240906-ZHANJIANG", "ZHANJIANG", "湛江", 21.27, 110.36, "2024-09-06", "2024年台风“摩羯”影响粤西沿海"),
        ("TYPHOON-20240916-SHANGHAI", "SHANGHAI", "上海", 31.23, 121.47, "2024-09-16", "2024年第13号台风“贝碧嘉”影响上海"),
        ("TYPHOON-20240725-FUZHOU", "FUZHOU", "福州", 26.07, 119.30, "2024-07-25", "2024年第3号台风“格美”登陆福建"),
    ]
    snowstorm_specs = [
        ("SNOWSTORM-20231106-HARBIN", "HARBIN", "哈尔滨", 45.80, 126.53, "2023-11-06", "2023年11月上旬东北特大暴雪过程（哈尔滨）"),
        ("SNOWSTORM-20231106-CHANGCHUN", "CHANGCHUN", "长春", 43.82, 125.32, "2023-11-06", "2023年11月上旬东北强降雪过程（长春）"),
        ("SNOWSTORM-20231221-YANTAI", "YANTAI", "烟台", 37.46, 121.45, "2023-12-21", "2023年12月山东半岛冷流暴雪过程（烟台）"),
        ("SNOWSTORM-20240203-WUHAN", "WUHAN", "武汉", 30.59, 114.31, "2024-02-03", "2024年2月初江汉平原低温雨雪冰冻过程（武汉）"),
    ]
    thunderstorm_specs = [
        ("THUNDERSTORM-20240420-GUANGZHOU", "GUANGZHOU", "广州", 23.13, 113.26, "2024-04-20", "2024年4月华南前汛期强对流雷雨天气（广州）"),
        ("THUNDERSTORM-20240331-NANCHANG", "NANCHANG", "南昌", 28.68, 115.86, "2024-03-31", "2024年3月底江南强对流大风雷暴过程（南昌）"),
        ("THUNDERSTORM-20240416-CHANGSHA", "CHANGSHA", "长沙", 28.23, 112.94, "2024-04-16", "2024年4月中旬湘中强对流雷电过程（长沙）"),
        ("THUNDERSTORM-20240720-HANGZHOU", "HANGZHOU", "杭州", 30.27, 120.15, "2024-07-20", "2024年盛夏午后热对流强雷暴过程（杭州）"),
    ]

    cases = {
        "TYPHOON": [_collect_typhoon_case(*s) for s in typhoon_specs],
        "SNOWSTORM": [_collect_snowstorm_case(*s) for s in snowstorm_specs],
        "THUNDERSTORM": [_collect_thunderstorm_case(*s) for s in thunderstorm_specs],
    }

    for hazard_code, items in cases.items():
        triggered = [c for c in items if c["risk_level"] is not None]
        print(
            f"[collect_key_hazards] {hazard_code}: total={len(items)}, triggered={len(triggered)}, "
            f"values={[(c['city_name'], c['valid_date'], c['indicator_value'], c['risk_level']) for c in items]}"
        )
        if len(triggered) < 2:
            raise RuntimeError(f"{hazard_code} 达到预警阈值的真实案例不足 2 条: {triggered}")

    bundle = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "attribution": "Weather data by Open-Meteo; Copernicus ERA5 & numerical forecast outputs (CC-BY 4.0).",
        "note": "仅覆盖 3 个新增重点灾种的离线可溯源典型历史病例（暴雨请查看 replay_sample.json 与 9 城市消融缓存）。",
        "cases": cases,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[collect_key_hazards] 已写入 {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
