# Copyright (c) 2026 谢文瀚(Wenhan Xie)、周嘉诣(Yijia Chou). All Rights Reserved.
# 版权所有，保留所有权利。仅限课程考核评阅，详见 LICENSE / Course evaluation only; see LICENSE.

"""实时多模式预报与全 8 灾种风险判定服务。

数据源：Open-Meteo 实时多模式接口（免 API Key）：
  - 四模式逐小时预报：ecmwf_ifs025 / gfs_global / icon_global / gem_global
  - 近 2 日实况对比基线：best-match 归档序列（标注为 Open-Meteo 实况参考序列）
  - 传输优化：全局 `httpx.Client` Keep-Alive 连接池（`keepalive_expiry=30s`）+ `ThreadPoolExecutor` 并发拉取预报与实况；
  - 缓存：内存 + Redis（TTL=900s）；网络失败或限流时自动降级到本地离线快照。
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import secrets
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from threading import Lock
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..cities import CITIES, CITY_COORDS, DEFAULT_LIVE_CITY, DEFAULT_MODELS, MODEL_DISPLAY
from ..clock import utcnow
from ..deps import CurrentUser
from ..hazards import HAZARDS, get_hazard_spec
from ..models import PredictionRun, User
from .audit import AuditContext

try:
    from zoneinfo import ZoneInfo

    _SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
except Exception:
    _SHANGHAI_TZ = timezone(timedelta(hours=8))

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
LIVE_CACHE_TTL_SECONDS = 900
GEOCODE_CACHE_TTL_SECONDS = 600
SKILL_WEIGHTS_2024: dict[str, float] = {
    "ecmwf_ifs025": 0.2630,
    "gfs_global": 0.2347,
    "icon_global": 0.2590,
    "gem_global": 0.2433,
}
FUSION_STRATEGIES = frozenset({"equal_mean", "skill_weighted", "custom_weights"})
FALLBACK_SNAPSHOT_PATH = Path(__file__).resolve().parents[3] / "data" / "sample" / "live_forecast_fallback.json"

_CITY_CODE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,32}$")
_RISK_ORDER = {None: 0, "BLUE": 1, "YELLOW": 2, "ORANGE": 3, "RED": 4}
_MEM_CACHE_LOCK = Lock()
_mem_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_GEOCODE_CACHE_LOCK = Lock()
_geocode_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_fallback_lock = Lock()
_fallback_cache: tuple[float, dict[str, Any]] | None = None

FALLBACK_GEOCODE_CITIES: list[dict[str, Any]] = [
    {"city_code": "NANJING", "city_name": "南京", "admin1": "江苏省", "country": "中国", "lat": 32.0603, "lon": 118.7969},
    {"city_code": "WUHAN", "city_name": "武汉", "admin1": "湖北省", "country": "中国", "lat": 30.5928, "lon": 114.3055},
    {"city_code": "GUANGZHOU", "city_name": "广州", "admin1": "广东省", "country": "中国", "lat": 23.1291, "lon": 113.2644},
    {"city_code": "HONGKONG", "city_name": "香港", "admin1": "香港特别行政区", "country": "中国", "lat": 22.3193, "lon": 114.1694},
    {"city_code": "SHANGHAI", "city_name": "上海", "admin1": "上海市", "country": "中国", "lat": 31.2304, "lon": 121.4737},
    {"city_code": "HANGZHOU", "city_name": "杭州", "admin1": "浙江省", "country": "中国", "lat": 30.2741, "lon": 120.1551},
    {"city_code": "CHANGSHA", "city_name": "长沙", "admin1": "湖南省", "country": "中国", "lat": 28.2282, "lon": 112.9388},
    {"city_code": "NANCHANG", "city_name": "南昌", "admin1": "江西省", "country": "中国", "lat": 28.682, "lon": 115.8579},
    {"city_code": "NANNING", "city_name": "南宁", "admin1": "广西壮族自治区", "country": "中国", "lat": 22.817, "lon": 108.3665},
    {"city_code": "ZHENGZHOU", "city_name": "郑州", "admin1": "河南省", "country": "中国", "lat": 34.7466, "lon": 113.6253},
    {"city_code": "BEIJING", "city_name": "北京", "admin1": "北京市", "country": "中国", "lat": 39.9042, "lon": 116.4074},
    {"city_code": "SHENZHEN", "city_name": "深圳", "admin1": "广东省", "country": "中国", "lat": 22.5431, "lon": 114.0579},
    {"city_code": "CHENGDU", "city_name": "成都", "admin1": "四川省", "country": "中国", "lat": 30.5728, "lon": 104.0668},
    {"city_code": "CHONGQING", "city_name": "重庆", "admin1": "重庆市", "country": "中国", "lat": 29.4316, "lon": 106.9123},
    {"city_code": "XIAN", "city_name": "西安", "admin1": "陕西省", "country": "中国", "lat": 34.3416, "lon": 108.9398},
    {"city_code": "HARBIN", "city_name": "哈尔滨", "admin1": "黑龙江省", "country": "中国", "lat": 45.8038, "lon": 126.5349},
    {"city_code": "SHENYANG", "city_name": "沈阳", "admin1": "辽宁省", "country": "中国", "lat": 41.8057, "lon": 123.4315},
    {"city_code": "URUMQI", "city_name": "乌鲁木齐", "admin1": "新疆维吾尔自治区", "country": "中国", "lat": 43.8256, "lon": 87.6168},
    {"city_code": "LHASA", "city_name": "拉萨", "admin1": "西藏自治区", "country": "中国", "lat": 29.6525, "lon": 91.1721},
    {"city_code": "KUNMING", "city_name": "昆明", "admin1": "云南省", "country": "中国", "lat": 24.8801, "lon": 102.8329},
    {"city_code": "XIAMEN", "city_name": "厦门", "admin1": "福建省", "country": "中国", "lat": 24.4798, "lon": 118.0894},
    {"city_code": "QINGDAO", "city_name": "青岛", "admin1": "山东省", "country": "中国", "lat": 36.0671, "lon": 120.3826},
    {"city_code": "DALIAN", "city_name": "大连", "admin1": "辽宁省", "country": "中国", "lat": 38.914, "lon": 121.6147},
    {"city_code": "HAIKOU", "city_name": "海口", "admin1": "海南省", "country": "中国", "lat": 20.044, "lon": 110.1999},
    {"city_code": "SUZHOU", "city_name": "苏州", "admin1": "江苏省", "country": "中国", "lat": 31.2989, "lon": 120.5853},
    {"city_code": "HEFEI", "city_name": "合肥", "admin1": "安徽省", "country": "中国", "lat": 31.8206, "lon": 117.2272},
    {"city_code": "JINAN", "city_name": "济南", "admin1": "山东省", "country": "中国", "lat": 36.6512, "lon": 117.1201},
    {"city_code": "TIANJIN", "city_name": "天津", "admin1": "天津市", "country": "中国", "lat": 39.3434, "lon": 117.3616},
    {"city_code": "TAIPEI", "city_name": "台北", "admin1": "台湾", "country": "中国", "lat": 25.033, "lon": 121.5654},
    {"city_code": "TOKYO", "city_name": "东京", "admin1": "东京都", "country": "日本", "lat": 35.6762, "lon": 139.6503},
]


def _now_shanghai() -> datetime:
    return datetime.now(_SHANGHAI_TZ)


def _redis_get(key: str) -> dict[str, Any] | None:
    try:
        from ..db import get_redis

        raw = get_redis().get(key)
        if not raw:
            return None
        return json.loads(raw)
    except Exception:
        return None


def _redis_set(key: str, value: dict[str, Any], ttl: int) -> None:
    try:
        from ..db import get_redis

        get_redis().setex(key, ttl, json.dumps(value, ensure_ascii=False))
    except Exception:
        pass


_HTTP_CLIENT_LOCK = Lock()
_http_client: httpx.Client | None = None


def _get_http_client() -> httpx.Client:
    global _http_client
    if _http_client is None:
        with _HTTP_CLIENT_LOCK:
            if _http_client is None:
                _http_client = httpx.Client(
                    headers={"User-Agent": "weather-warning-edu/1.0"},
                    limits=httpx.Limits(
                        max_connections=16,
                        max_keepalive_connections=8,
                        keepalive_expiry=30.0,
                    ),
                    follow_redirects=True,
                )
    return _http_client


def _http_get_json(url: str, timeout: int = 15, retries: int = 2) -> dict[str, Any]:
    client = _get_http_client()
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            resp = client.get(url, timeout=timeout)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            last_exc = exc
            if attempt + 1 < retries:
                time.sleep(0.5)
    assert last_exc is not None
    raise last_exc


def _payload_sha256(obj: dict[str, Any]) -> str:
    canonical = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _match_known_city_code(name: str, lat: float, lon: float) -> str | None:
    clean_name = name.strip()
    for code, cname in CITIES.items():
        if clean_name == cname or clean_name == f"{cname}市":
            return code
        clat, clon = CITY_COORDS[code]
        if abs(lat - clat) < 0.2 and abs(lon - clon) < 0.2:
            return code
    return None


def resolve_fusion_weights(
    strategy: str = "equal_mean",
    custom_weights: dict[str, float] | None = None,
) -> tuple[str, dict[str, float]]:
    strat = (strategy or "equal_mean").strip().lower()
    if strat not in FUSION_STRATEGIES:
        raise HTTPException(status_code=422, detail="VALIDATION_ERROR")

    if strat == "equal_mean":
        w = 1.0 / len(DEFAULT_MODELS)
        return strat, {m: round(w, 4) for m in DEFAULT_MODELS}

    if strat == "skill_weighted":
        total = sum(SKILL_WEIGHTS_2024.values())
        return strat, {m: round(SKILL_WEIGHTS_2024[m] / total, 4) for m in DEFAULT_MODELS}

    if not isinstance(custom_weights, dict):
        raise HTTPException(status_code=422, detail="VALIDATION_ERROR")
    raw: dict[str, float] = {}
    for m in DEFAULT_MODELS:
        val = custom_weights.get(m, 0.0)
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise HTTPException(status_code=422, detail="VALIDATION_ERROR")
        fval = float(val)
        if not math.isfinite(fval) or fval < 0.0:
            raise HTTPException(status_code=422, detail="VALIDATION_ERROR")
        raw[m] = fval
    total = sum(raw.values())
    if total <= 0.0:
        raise HTTPException(status_code=422, detail="VALIDATION_ERROR")
    return strat, {m: round(raw[m] / total, 4) for m in DEFAULT_MODELS}


def geocode_cities(query: str, count: int = 6) -> list[dict[str, Any]]:
    q = (query or "").strip()
    if not q:
        return []
    clamped_count = max(1, min(10, int(count)))
    cache_key = f"{q.lower()}:{clamped_count}"
    now_ts = time.time()
    with _GEOCODE_CACHE_LOCK:
        hit = _geocode_cache.get(cache_key)
        if hit is not None and hit[0] > now_ts:
            return hit[1]

    try:
        params = urllib.parse.urlencode(
            {"name": q, "count": clamped_count, "language": "zh", "format": "json"}
        )
        data = _http_get_json(f"{OPEN_METEO_GEOCODING_URL}?{params}", timeout=10, retries=1)
        raw_results = data.get("results") or []
        items: list[dict[str, Any]] = []
        for item in raw_results[:clamped_count]:
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            lat = round(float(item["latitude"]), 4)
            lon = round(float(item["longitude"]), 4)
            known = _match_known_city_code(name, lat, lon)
            geo_id = item.get("id")
            city_code = known or (f"GEO_{geo_id}"[:32] if geo_id is not None else "CUSTOM")
            items.append(
                {
                    "city_code": city_code,
                    "city_name": name,
                    "admin1": str(item.get("admin1") or "").strip(),
                    "country": str(item.get("country") or "").strip(),
                    "lat": lat,
                    "lon": lon,
                    "source": "OPEN_METEO_GEOCODING",
                }
            )
        with _GEOCODE_CACHE_LOCK:
            _geocode_cache[cache_key] = (now_ts + GEOCODE_CACHE_TTL_SECONDS, items)
        return items
    except Exception:
        ql = q.lower()
        fallback_items = [
            {**entry, "source": "LOCAL_FALLBACK"}
            for entry in FALLBACK_GEOCODE_CITIES
            if ql in entry["city_name"].lower()
            or ql in entry["admin1"].lower()
            or ql in entry["country"].lower()
            or ql in entry["city_code"].lower()
        ][:clamped_count]
        return fallback_items


def _fetch_open_meteo_coords(
    lat: float,
    lon: float,
    past_days: int = 2,
    forecast_days: int = 5,
) -> dict[str, Any]:
    query_params = {
        "latitude": round(float(lat), 4),
        "longitude": round(float(lon), 4),
        "hourly": "precipitation,wind_speed_10m,wind_gusts_10m,snowfall,cape,temperature_2m",
        "models": ",".join(DEFAULT_MODELS),
        "wind_speed_unit": "ms",
        "past_days": past_days,
        "forecast_days": forecast_days,
        "timezone": "Asia/Shanghai",
    }
    multi_url = f"{OPEN_METEO_FORECAST_URL}?{urllib.parse.urlencode(query_params)}"
    query_obs = urllib.parse.urlencode(
        {
            "latitude": round(float(lat), 4),
            "longitude": round(float(lon), 4),
            "hourly": "precipitation,wind_speed_10m,temperature_2m",
            "wind_speed_unit": "ms",
            "past_days": past_days,
            "forecast_days": 1,
            "timezone": "Asia/Shanghai",
        }
    )
    obs_url = f"{OPEN_METEO_FORECAST_URL}?{query_obs}"
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        multi_future = pool.submit(_http_get_json, multi_url, 15)
        obs_future = pool.submit(_http_get_json, obs_url, 10)
        multi = multi_future.result()
        try:
            obs: dict[str, Any] | None = obs_future.result()
        except Exception:
            obs = None

    fetch_latency_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
    fetched_at = _now_shanghai().isoformat(timespec="seconds")
    today_str = _now_shanghai().date().isoformat()
    hourly_points = len((multi.get("hourly") or {}).get("time") or [])
    payload_sha256 = _payload_sha256(multi)

    return {
        "multi": multi,
        "obs": obs,
        "fetched_at": fetched_at,
        "today_str": today_str,
        "provenance": {
            "endpoint": OPEN_METEO_FORECAST_URL,
            "request_url": multi_url,
            "query_params": query_params,
            "fetch_latency_ms": fetch_latency_ms,
            "payload_sha256": payload_sha256,
            "hourly_points": hourly_points,
            "models": list(DEFAULT_MODELS),
            "fetched_at": fetched_at,
        },
    }


def _fetch_open_meteo_city(city_code: str, past_days: int = 2, forecast_days: int = 5) -> dict[str, Any]:
    lat, lon = CITY_COORDS[city_code]
    return _fetch_open_meteo_coords(lat, lon, past_days=past_days, forecast_days=forecast_days)


def _fetch_open_meteo_obs_only(
    lat: float,
    lon: float,
    past_days: int = 5,
    forecast_days: int = 2,
) -> dict[str, Any]:
    obs_params = {
        "latitude": round(float(lat), 4),
        "longitude": round(float(lon), 4),
        "hourly": "precipitation,wind_speed_10m,temperature_2m",
        "wind_speed_unit": "ms",
        "past_days": past_days,
        "forecast_days": forecast_days,
        "timezone": "Asia/Shanghai",
    }
    obs_url = f"{OPEN_METEO_FORECAST_URL}?{urllib.parse.urlencode(obs_params)}"
    t0 = time.perf_counter()
    obs = _http_get_json(obs_url, timeout=15)
    verify_latency_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
    return {
        "obs": obs,
        "today_str": _now_shanghai().date().isoformat(),
        "verified_at": _now_shanghai().isoformat(timespec="seconds"),
        "verify_latency_ms": verify_latency_ms,
        "verify_sha256": _payload_sha256(obs),
        "verify_endpoint": obs_url,
    }


def _eval_hazard(code: str, value: float | None) -> tuple[str | None, str | None, str | None]:
    if value is None:
        return None, None, None
    spec = get_hazard_spec(code)
    if spec is None:
        return None, None, None
    risk_level: str | None = None
    threshold_code: str | None = None
    threshold_label: str | None = None
    for item in spec["thresholds"]:
        if value >= float(item["value"]):
            risk_level = item.get("level") or item["code"]
            threshold_code = item["code"]
            threshold_label = item["label"]
    return risk_level, threshold_code, threshold_label


def _group_indices_by_day(times: list[str]) -> dict[str, list[int]]:
    grouped: dict[str, list[int]] = {}
    for idx, ts in enumerate(times):
        if not isinstance(ts, str) or len(ts) < 10:
            continue
        day = ts[:10]
        grouped.setdefault(day, []).append(idx)
    return grouped


def _series_sum(hourly: dict[str, Any], key: str, idxs: list[int]) -> float | None:
    arr = hourly.get(key)
    if not isinstance(arr, list):
        return None
    vals = [float(arr[i]) for i in idxs if i < len(arr) and arr[i] is not None]
    if not vals:
        return None
    return sum(vals)


def _series_max(hourly: dict[str, Any], key: str, idxs: list[int]) -> float | None:
    arr = hourly.get(key)
    if not isinstance(arr, list):
        return None
    vals = [float(arr[i]) for i in idxs if i < len(arr) and arr[i] is not None]
    if not vals:
        return None
    return max(vals)


def _series_min(hourly: dict[str, Any], key: str, idxs: list[int]) -> float | None:
    arr = hourly.get(key)
    if not isinstance(arr, list):
        return None
    vals = [float(arr[i]) for i in idxs if i < len(arr) and arr[i] is not None]
    if not vals:
        return None
    return min(vals)


def _weighted_mean(values: dict[str, float | None], weights: dict[str, float]) -> float | None:
    num = 0.0
    den = 0.0
    for m, val in values.items():
        if val is not None:
            w = weights.get(m, 0.0)
            num += val * w
            den += w
    if den <= 0:
        return None
    return num / den


def _round2(val: float | None) -> float | None:
    return round(val, 2) if val is not None else None


def _hazard_aggregation_method(code: str, strategy: str) -> str:
    if code == "RAINSTORM":
        if strategy == "skill_weighted":
            return "2024 降水技能加权融合"
        if strategy == "custom_weights":
            return "自定义加权融合"
        return "四模式等权融合"
    if code == "SNOWSTORM":
        return "四模式等权均值"
    if code in ("TYPHOON", "HAIL_WIND", "THUNDERSTORM", "HEATWAVE"):
        return "四模式包络最大值（防灾保守）"
    if code == "COLD_WAVE":
        return "四模式最低温均值 · 48h 降幅"
    if code == "DROUGHT":
        return "融合降水 <1mm 连续干日"
    return "四模式实时聚合"


def build_city_live_forecast(
    city_code: str,
    multi_payload: dict[str, Any],
    obs_payload: dict[str, Any] | None,
    *,
    city_name: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    today_str: str | None = None,
    days: int = 5,
    fusion_strategy: str = "equal_mean",
    weights: dict[str, float] | None = None,
    provenance: dict[str, Any] | None = None,
    data_source: str = "OPEN_METEO_LIVE",
    fetched_at: str | None = None,
    fallback_reason: str | None = None,
) -> dict[str, Any]:
    if city_code in CITIES:
        resolved_name = city_name or CITIES[city_code]
        default_lat, default_lon = CITY_COORDS[city_code]
        resolved_lat = default_lat if lat is None else float(lat)
        resolved_lon = default_lon if lon is None else float(lon)
    else:
        if lat is None or lon is None:
            raise HTTPException(status_code=400, detail="INVALID_PARAMETER")
        resolved_lat = float(lat)
        resolved_lon = float(lon)
        if (
            not math.isfinite(resolved_lat)
            or not math.isfinite(resolved_lon)
            or not (-90.0 <= resolved_lat <= 90.0)
            or not (-180.0 <= resolved_lon <= 180.0)
        ):
            raise HTTPException(status_code=400, detail="INVALID_PARAMETER")
        resolved_name = (city_name or city_code).strip() or city_code

    strategy, active_weights = resolve_fusion_weights(fusion_strategy, weights)

    today = today_str or _now_shanghai().date().isoformat()
    multi_hourly = (multi_payload or {}).get("hourly") or {}
    multi_days = _group_indices_by_day(multi_hourly.get("time") or [])

    obs_hourly = (obs_payload or {}).get("hourly") or {}
    obs_days = _group_indices_by_day(obs_hourly.get("time") or [])

    ordered_dates = sorted(multi_days.keys())
    daily_records: list[dict[str, Any]] = []
    dry_streak = 0
    min_temps: list[float | None] = []

    for idx_day, d_str in enumerate(ordered_dates):
        idxs = multi_days[d_str]
        precip_models: dict[str, float | None] = {}
        wind_models: dict[str, float | None] = {}
        gust_models: dict[str, float | None] = {}
        snow_models: dict[str, float | None] = {}
        cape_models: dict[str, float | None] = {}
        tmax_models: dict[str, float | None] = {}
        tmin_models: dict[str, float | None] = {}
        snow_vals: list[float] = []
        wind_max_vals: list[float] = []
        gust_max_vals: list[float] = []
        cape_max_vals: list[float] = []
        temp_max_vals: list[float] = []
        temp_min_vals: list[float] = []

        for m in DEFAULT_MODELS:
            p = _series_sum(multi_hourly, f"precipitation_{m}", idxs)
            precip_models[m] = _round2(p)

            s = _series_sum(multi_hourly, f"snowfall_{m}", idxs)
            snow_models[m] = _round2(s)
            if s is not None:
                snow_vals.append(s)

            w = _series_max(multi_hourly, f"wind_speed_10m_{m}", idxs)
            wind_models[m] = _round2(w)
            if w is not None:
                wind_max_vals.append(w)

            g = _series_max(multi_hourly, f"wind_gusts_10m_{m}", idxs)
            gust_models[m] = _round2(g)
            if g is not None:
                gust_max_vals.append(g)

            c = _series_max(multi_hourly, f"cape_{m}", idxs)
            cape_models[m] = _round2(c)
            if c is not None:
                cape_max_vals.append(c)

            tmax = _series_max(multi_hourly, f"temperature_2m_{m}", idxs)
            tmax_models[m] = _round2(tmax)
            if tmax is not None:
                temp_max_vals.append(tmax)

            tmin = _series_min(multi_hourly, f"temperature_2m_{m}", idxs)
            tmin_models[m] = _round2(tmin)
            if tmin is not None:
                temp_min_vals.append(tmin)

        avail_precip = {m: v for m, v in precip_models.items() if v is not None}
        fused_mean = (
            sum(avail_precip.values()) / len(avail_precip) if avail_precip else None
        )
        fused_skill = _weighted_mean(precip_models, SKILL_WEIGHTS_2024)
        fused_active = (
            fused_mean
            if strategy == "equal_mean"
            else _weighted_mean(precip_models, active_weights)
        )

        day_snow = (sum(snow_vals) / len(snow_vals)) if snow_vals else None
        day_wind = max(wind_max_vals) if wind_max_vals else None
        day_gust = max(gust_max_vals) if gust_max_vals else None
        day_cape = max(cape_max_vals) if cape_max_vals else None
        day_tmax = max(temp_max_vals) if temp_max_vals else None
        day_tmin = (sum(temp_min_vals) / len(temp_min_vals)) if temp_min_vals else None

        min_temps.append(day_tmin)
        drop_48h = 0.0
        if day_tmin is not None:
            ref_candidates = [
                min_temps[j]
                for j in (idx_day - 1, idx_day - 2)
                if j >= 0 and min_temps[j] is not None
            ]
            if ref_candidates:
                drop_48h = max(0.0, max(ref_candidates) - day_tmin)

        if fused_active is not None and fused_active < 1.0:
            dry_streak += 1
        else:
            dry_streak = 0

        obs_idxs = obs_days.get(d_str)
        obs_precip = _series_sum(obs_hourly, "precipitation", obs_idxs) if obs_idxs else None
        obs_wind = _series_max(obs_hourly, "wind_speed_10m", obs_idxs) if obs_idxs else None
        obs_tmax = _series_max(obs_hourly, "temperature_2m", obs_idxs) if obs_idxs else None

        ecmwf_p = precip_models.get("ecmwf_ifs025")
        abs_error = (
            abs(fused_active - obs_precip)
            if fused_active is not None and obs_precip is not None
            else None
        )
        base_error = (
            abs(ecmwf_p - obs_precip)
            if ecmwf_p is not None and obs_precip is not None
            else None
        )
        hit_10 = (
            (fused_active >= 10.0) == (obs_precip >= 10.0)
            if fused_active is not None and obs_precip is not None
            else None
        )

        rain_lvl, _, _ = _eval_hazard("RAINSTORM", fused_active)
        hazards_daily = {
            "RAINSTORM": _round2(fused_active),
            "TYPHOON": _round2(day_wind),
            "SNOWSTORM": _round2(day_snow),
            "THUNDERSTORM": _round2(day_cape),
            "HEATWAVE": _round2(day_tmax),
            "COLD_WAVE": _round2(drop_48h),
            "HAIL_WIND": _round2(day_gust),
            "DROUGHT": float(dry_streak),
        }

        daily_records.append(
            {
                "date": d_str,
                "is_past": d_str < today,
                "models": precip_models,
                "models_by_var": {
                    "precip": precip_models,
                    "wind": wind_models,
                    "gust": gust_models,
                    "snow": snow_models,
                    "cape": cape_models,
                    "tmax": tmax_models,
                    "tmin": tmin_models,
                },
                "fused_mean_mm": _round2(fused_mean),
                "fused_skill_mm": _round2(fused_skill),
                "fused_active_mm": _round2(fused_active),
                "risk_level": rain_lvl,
                "observed_mm": _round2(obs_precip),
                "observed_wind_ms": _round2(obs_wind),
                "observed_tmax_c": _round2(obs_tmax),
                "abs_error_mm": _round2(abs_error),
                "baseline_error_mm": _round2(base_error),
                "hit_10mm": hit_10,
                "metrics": {
                    "wind_max_ms": _round2(day_wind),
                    "gust_max_ms": _round2(day_gust),
                    "snowfall_cm": _round2(day_snow),
                    "cape_max_jkg": _round2(day_cape),
                    "temp_max_c": _round2(day_tmax),
                    "temp_min_c": _round2(day_tmin),
                    "temp_drop_48h_c": _round2(drop_48h),
                    "dry_streak_days": dry_streak,
                },
                "hazard_values": hazards_daily,
            }
        )

    past_comparison = [r for r in daily_records if r["is_past"]][-2:]
    future_days = [r for r in daily_records if not r["is_past"]][:days]

    fusion_errs = [r["abs_error_mm"] for r in past_comparison if r["abs_error_mm"] is not None]
    base_errs = [r["baseline_error_mm"] for r in past_comparison if r["baseline_error_mm"] is not None]
    hits = [1.0 if r["hit_10mm"] else 0.0 for r in past_comparison if r["hit_10mm"] is not None]
    comparison_summary = {
        "n_days": len(fusion_errs),
        "fusion_mae_mm": _round2(sum(fusion_errs) / len(fusion_errs)) if fusion_errs else None,
        "baseline_mae_mm": _round2(sum(base_errs) / len(base_errs)) if base_errs else None,
        "hit_rate_10mm": _round2(sum(hits) / len(hits)) if hits else None,
    }

    target_window = future_days if future_days else daily_records
    hazards_summary: list[dict[str, Any]] = []
    for spec in HAZARDS:
        code = spec["code"]
        best_val: float | None = None
        best_date: str | None = None
        for day in target_window:
            val = day["hazard_values"].get(code)
            if val is None:
                continue
            if best_val is None or val > best_val:
                best_val = val
                best_date = day["date"]
        risk_level, thr_code, thr_label = _eval_hazard(code, best_val)
        hazards_summary.append(
            {
                "code": code,
                "name": spec["name"],
                "tier": spec["tier"],
                "indicator": spec["indicator"],
                "unit": spec["unit"],
                "peak_value": _round2(best_val),
                "peak_date": best_date,
                "risk_level": risk_level,
                "threshold_code": thr_code,
                "threshold_label": thr_label,
                "aggregation_method": _hazard_aggregation_method(code, strategy),
                "can_create_warning": spec["tier"] == "KEY" and risk_level is not None,
            }
        )

    final_fetched_at = fetched_at or _now_shanghai().isoformat(timespec="seconds")
    resolved_provenance = dict(provenance) if isinstance(provenance, dict) else {}
    resolved_provenance.setdefault("endpoint", OPEN_METEO_FORECAST_URL)
    resolved_provenance.setdefault("request_url", "")
    resolved_provenance.setdefault("query_params", {"latitude": round(resolved_lat, 4), "longitude": round(resolved_lon, 4), "forecast_days": days})
    resolved_provenance.setdefault("fetch_latency_ms", None)
    resolved_provenance.setdefault("payload_sha256", _payload_sha256(multi_payload or {}))
    resolved_provenance.setdefault("hourly_points", len(multi_hourly.get("time") or []))
    resolved_provenance.setdefault("models", list(DEFAULT_MODELS))
    resolved_provenance.setdefault("fetched_at", final_fetched_at)

    return {
        "city_code": city_code,
        "city_name": resolved_name,
        "lat": round(resolved_lat, 4),
        "lon": round(resolved_lon, 4),
        "is_featured": city_code == DEFAULT_LIVE_CITY,
        "data_source": data_source,
        "fetched_at": final_fetched_at,
        "fallback_reason": fallback_reason,
        "fusion_strategy": strategy,
        "active_weights": active_weights,
        "provenance": resolved_provenance,
        "model_labels": MODEL_DISPLAY,
        "skill_weights": SKILL_WEIGHTS_2024,
        "past_comparison": past_comparison,
        "future_days": future_days,
        "comparison_summary": comparison_summary,
        "hazards_summary": hazards_summary,
    }


def _load_fallback_bundle() -> dict[str, Any]:
    global _fallback_cache
    if not FALLBACK_SNAPSHOT_PATH.exists():
        return {"fetched_at": None, "cities": {}}
    mtime = FALLBACK_SNAPSHOT_PATH.stat().st_mtime
    with _fallback_lock:
        if _fallback_cache is None or _fallback_cache[0] != mtime:
            data = json.loads(FALLBACK_SNAPSHOT_PATH.read_text(encoding="utf-8"))
            _fallback_cache = (mtime, data)
        return _fallback_cache[1]


def get_live_forecast(city_code: str = DEFAULT_LIVE_CITY, days: int = 5, refresh: bool = False) -> dict[str, Any]:
    code = (city_code or DEFAULT_LIVE_CITY).upper().strip()
    if code not in CITIES:
        raise HTTPException(status_code=400, detail="INVALID_PARAMETER")
    clamped_days = max(1, min(7, int(days)))

    cache_key = f"live_forecast:v3:{code}:{clamped_days}"
    now_ts = time.time()

    if not refresh:
        with _MEM_CACHE_LOCK:
            hit = _mem_cache.get(cache_key)
            if hit is not None and hit[0] > now_ts:
                return {**hit[1], "cache_hit": True}
        redis_hit = _redis_get(cache_key)
        if redis_hit is not None:
            with _MEM_CACHE_LOCK:
                _mem_cache[cache_key] = (now_ts + 60, redis_hit)
            return {**redis_hit, "cache_hit": True}

    try:
        raw = _fetch_open_meteo_city(code, past_days=2, forecast_days=max(5, clamped_days))
        result = build_city_live_forecast(
            code,
            raw["multi"],
            raw["obs"],
            today_str=raw.get("today_str"),
            days=clamped_days,
            provenance=raw.get("provenance"),
            data_source="OPEN_METEO_LIVE",
            fetched_at=raw.get("fetched_at"),
        )
        with _MEM_CACHE_LOCK:
            _mem_cache[cache_key] = (now_ts + LIVE_CACHE_TTL_SECONDS, result)
        _redis_set(cache_key, result, LIVE_CACHE_TTL_SECONDS)
        return {**result, "cache_hit": False}
    except Exception as exc:
        bundle = _load_fallback_bundle()
        city_snap = (bundle.get("cities") or {}).get(code)
        if city_snap is None:
            raise HTTPException(status_code=503, detail="DEPENDENCY_UNAVAILABLE") from exc
        result = build_city_live_forecast(
            code,
            city_snap.get("multi") or {},
            city_snap.get("obs"),
            today_str=city_snap.get("today_str"),
            days=clamped_days,
            data_source="FALLBACK_SNAPSHOT",
            fetched_at=bundle.get("fetched_at"),
            fallback_reason=f"实时接口暂不可用（{type(exc).__name__}），已自动切换至离线实况快照",
        )
        return {**result, "cache_hit": False}


def _summarize_city_overview(city_data: dict[str, Any]) -> dict[str, Any]:
    tomorrow = city_data["future_days"][0] if city_data["future_days"] else None
    highest_hazard = max(
        city_data["hazards_summary"],
        key=lambda h: _RISK_ORDER.get(h["risk_level"], 0),
        default=None,
    )
    highest_level = highest_hazard["risk_level"] if highest_hazard else None
    return {
        "city_code": city_data["city_code"],
        "city_name": city_data["city_name"],
        "is_featured": city_data["is_featured"],
        "next_24h_date": tomorrow["date"] if tomorrow else None,
        "fused_mean_mm": tomorrow["fused_mean_mm"] if tomorrow else None,
        "fused_skill_mm": tomorrow["fused_skill_mm"] if tomorrow else None,
        "highest_risk_level": highest_level,
        "highest_hazard_name": highest_hazard["name"] if highest_level else None,
        "past_mae_mm": city_data["comparison_summary"]["fusion_mae_mm"],
        "data_source": city_data["data_source"],
        "fetched_at": city_data["fetched_at"],
    }


def get_live_overview(refresh: bool = False) -> dict[str, Any]:
    ordered_codes = list(CITIES.keys())  # NANJING is first
    results: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {
            code: pool.submit(get_live_forecast, code, 5, refresh)
            for code in ordered_codes
        }
        for code, fut in futures.items():
            try:
                results[code] = fut.result()
            except Exception:
                continue

    cities = [
        _summarize_city_overview(results[code])
        for code in ordered_codes
        if code in results
    ]
    sources = {c["data_source"] for c in cities}
    overall_source = (
        "OPEN_METEO_LIVE"
        if sources == {"OPEN_METEO_LIVE"}
        else ("FALLBACK_SNAPSHOT" if "FALLBACK_SNAPSHOT" in sources else "UNKNOWN")
    )
    return {
        "default_city": DEFAULT_LIVE_CITY,
        "data_source": overall_source,
        "generated_at": _now_shanghai().isoformat(timespec="seconds"),
        "cities": cities,
    }


def export_fallback_snapshot(out_path: Path = FALLBACK_SNAPSHOT_PATH) -> dict[str, Any]:
    """拉取 10 城真实 Open-Meteo 快照并写入离线兜底文件。"""
    fetched_at = _now_shanghai().isoformat(timespec="seconds")
    cities_bundle: dict[str, Any] = {}
    for code in CITIES:
        cities_bundle[code] = _fetch_open_meteo_city(code, past_days=2, forecast_days=5)
        time.sleep(0.3)
    payload = {
        "fetched_at": fetched_at,
        "source": "https://api.open-meteo.com/v1/forecast",
        "cities": cities_bundle,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return payload


def _serialize_prediction_run(
    run: PredictionRun,
    *,
    include_result: bool = False,
    creator_name: str | None = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "public_id": run.public_id,
        "city_code": run.city_code,
        "city_name": run.city_name,
        "lat": float(run.latitude),
        "lon": float(run.longitude),
        "forecast_days": int(run.forecast_days),
        "fusion_strategy": run.fusion_strategy,
        "weights": run.weights_json or {},
        "data_source": run.data_source,
        "status": run.status,
        "fetch_latency_ms": run.fetch_latency_ms,
        "payload_sha256": run.payload_sha256,
        "provenance": run.provenance_json or {},
        "verification": run.verification_json,
        "verified_at": run.verified_at.isoformat() if run.verified_at else None,
        "created_by": creator_name,
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }
    if include_result:
        data["result"] = run.result_json
    return data


def _resolve_target_location(payload: Any) -> tuple[str, str, float, float]:
    raw_code = (getattr(payload, "city_code", None) or "").strip().upper()
    raw_name = (getattr(payload, "city_name", None) or "").strip()
    raw_lat = getattr(payload, "lat", None)
    raw_lon = getattr(payload, "lon", None)

    if raw_code in CITIES and raw_lat is None and raw_lon is None:
        lat, lon = CITY_COORDS[raw_code]
        return raw_code, raw_name or CITIES[raw_code], float(lat), float(lon)

    if raw_lat is None or raw_lon is None:
        raise HTTPException(status_code=422, detail="VALIDATION_ERROR")
    lat = float(raw_lat)
    lon = float(raw_lon)
    if (
        not math.isfinite(lat)
        or not math.isfinite(lon)
        or not (-90.0 <= lat <= 90.0)
        or not (-180.0 <= lon <= 180.0)
    ):
        raise HTTPException(status_code=422, detail="VALIDATION_ERROR")

    if raw_code in CITIES:
        clat, clon = CITY_COORDS[raw_code]
        if abs(lat - clat) <= 0.2 and abs(lon - clon) <= 0.2:
            city_code = raw_code
        else:
            city_code = _match_known_city_code(raw_name, lat, lon) or "CUSTOM"
    elif raw_code and _CITY_CODE_RE.match(raw_code):
        city_code = raw_code
    else:
        city_code = _match_known_city_code(raw_name, lat, lon) or "CUSTOM"
    city_name = raw_name or (CITIES.get(city_code) if city_code in CITIES else f"自定义点({lat:.2f},{lon:.2f})")
    return city_code, city_name[:64], round(lat, 4), round(lon, 4)


def execute_live_prediction_run(
    db: Session,
    payload: Any,
    current: CurrentUser,
    audit: AuditContext,
) -> dict[str, Any]:
    city_code, city_name, lat, lon = _resolve_target_location(payload)
    clamped_days = max(1, min(7, int(getattr(payload, "days", 5))))
    strategy, active_weights = resolve_fusion_weights(
        getattr(payload, "fusion_strategy", "equal_mean"),
        getattr(payload, "weights", None),
    )

    try:
        raw = _fetch_open_meteo_coords(lat, lon, past_days=2, forecast_days=max(5, clamped_days))
        result = build_city_live_forecast(
            city_code,
            raw["multi"],
            raw["obs"],
            city_name=city_name,
            lat=lat,
            lon=lon,
            today_str=raw.get("today_str"),
            days=clamped_days,
            fusion_strategy=strategy,
            weights=active_weights,
            provenance=raw.get("provenance"),
            data_source="OPEN_METEO_LIVE",
            fetched_at=raw.get("fetched_at"),
        )
    except Exception as exc:
        bundle = _load_fallback_bundle()
        city_snap = (bundle.get("cities") or {}).get(city_code) if city_code in CITIES else None
        if city_snap is None:
            raise HTTPException(status_code=503, detail="DEPENDENCY_UNAVAILABLE") from exc
        result = build_city_live_forecast(
            city_code,
            city_snap.get("multi") or {},
            city_snap.get("obs"),
            city_name=city_name,
            lat=lat,
            lon=lon,
            today_str=city_snap.get("today_str"),
            days=clamped_days,
            fusion_strategy=strategy,
            weights=active_weights,
            data_source="FALLBACK_SNAPSHOT",
            fetched_at=bundle.get("fetched_at"),
            fallback_reason=f"实时接口暂不可用（{type(exc).__name__}），已自动切换至离线实况快照",
        )

    provenance = result["provenance"]
    public_id = f"PR-{secrets.token_hex(6).upper()}"
    run = PredictionRun(
        public_id=public_id,
        city_code=city_code,
        city_name=city_name,
        latitude=Decimal(f"{lat:.4f}"),
        longitude=Decimal(f"{lon:.4f}"),
        forecast_days=clamped_days,
        fusion_strategy=strategy,
        weights_json=active_weights,
        data_source=result["data_source"],
        status="PREDICTED",
        fetch_latency_ms=provenance.get("fetch_latency_ms"),
        payload_sha256=str(provenance.get("payload_sha256") or "")[:64],
        provenance_json=provenance,
        result_json=result,
        created_by=current.id,
        created_at=utcnow(),
    )
    db.add(run)
    db.flush()
    audit.record(
        "LIVE_FORECAST_RUN",
        resource_type="prediction_run",
        resource_id=run.public_id,
        reason=f"{city_name}({lat:.2f},{lon:.2f}):{clamped_days}d:{strategy}:{result['data_source']}",
    )
    return _serialize_prediction_run(run, include_result=True, creator_name=current.username)


def verify_prediction_run(
    db: Session,
    public_id: str,
    current: CurrentUser,
    audit: AuditContext,
) -> dict[str, Any]:
    run = db.scalar(select(PredictionRun).where(PredictionRun.public_id == public_id))
    if run is None:
        raise HTTPException(status_code=404, detail="NOT_FOUND")

    verify_source = "OPEN_METEO_LIVE"
    try:
        obs_meta = _fetch_open_meteo_obs_only(
            float(run.latitude), float(run.longitude), past_days=5, forecast_days=2
        )
    except Exception as exc:
        bundle = _load_fallback_bundle()
        city_snap = (bundle.get("cities") or {}).get(run.city_code) if run.city_code in CITIES else None
        if city_snap is None or not city_snap.get("obs"):
            raise HTTPException(status_code=503, detail="DEPENDENCY_UNAVAILABLE") from exc
        verify_source = "FALLBACK_SNAPSHOT"
        obs_payload = city_snap["obs"]
        obs_meta = {
            "obs": obs_payload,
            "today_str": city_snap.get("today_str") or _now_shanghai().date().isoformat(),
            "verified_at": _now_shanghai().isoformat(timespec="seconds"),
            "verify_latency_ms": None,
            "verify_sha256": _payload_sha256(obs_payload),
            "verify_endpoint": "FALLBACK_SNAPSHOT",
        }

    obs_hourly = (obs_meta.get("obs") or {}).get("hourly") or {}
    obs_days = _group_indices_by_day(obs_hourly.get("time") or [])
    today_str = str(obs_meta.get("today_str") or _now_shanghai().date().isoformat())

    result_json = run.result_json or {}
    candidates: dict[str, dict[str, Any]] = {}
    for item in (result_json.get("past_comparison") or []) + (result_json.get("future_days") or []):
        d_str = item.get("date")
        if d_str and d_str not in candidates:
            candidates[d_str] = item

    verified_days: list[dict[str, Any]] = []
    fusion_errs: list[float] = []
    base_errs: list[float] = []
    hits: list[float] = []

    for d_str in sorted(candidates.keys()):
        if d_str > today_str:
            continue
        obs_idxs = obs_days.get(d_str)
        if not obs_idxs:
            continue
        obs_precip = _series_sum(obs_hourly, "precipitation", obs_idxs)
        if obs_precip is None:
            continue
        rec = candidates[d_str]
        pred_mm = rec.get("fused_active_mm")
        if pred_mm is None:
            pred_mm = rec.get("fused_mean_mm")
        ecmwf_mm = (rec.get("models") or {}).get("ecmwf_ifs025")
        abs_err = abs(float(pred_mm) - obs_precip) if pred_mm is not None else None
        base_err = abs(float(ecmwf_mm) - obs_precip) if ecmwf_mm is not None else None
        hit_10 = ((float(pred_mm) >= 10.0) == (obs_precip >= 10.0)) if pred_mm is not None else None

        if abs_err is not None:
            fusion_errs.append(abs_err)
        if base_err is not None:
            base_errs.append(base_err)
        if hit_10 is not None:
            hits.append(1.0 if hit_10 else 0.0)

        verified_days.append(
            {
                "date": d_str,
                "predicted_mm": _round2(float(pred_mm)) if pred_mm is not None else None,
                "ecmwf_mm": _round2(float(ecmwf_mm)) if ecmwf_mm is not None else None,
                "observed_mm": _round2(obs_precip),
                "abs_error_mm": _round2(abs_err),
                "baseline_error_mm": _round2(base_err),
                "hit_10mm": hit_10,
            }
        )

    n_days = len(fusion_errs)
    fusion_mae_mm = _round2(sum(fusion_errs) / n_days) if n_days else None
    baseline_mae_mm = _round2(sum(base_errs) / len(base_errs)) if base_errs else None
    hit_rate_10mm = _round2(sum(hits) / len(hits)) if hits else None

    verification = {
        "n_days": n_days,
        "fusion_mae_mm": fusion_mae_mm,
        "baseline_mae_mm": baseline_mae_mm,
        "hit_rate_10mm": hit_rate_10mm,
        "verify_source": verify_source,
        "verified_at": obs_meta.get("verified_at"),
        "verify_latency_ms": obs_meta.get("verify_latency_ms"),
        "verify_sha256": obs_meta.get("verify_sha256"),
        "verify_endpoint": obs_meta.get("verify_endpoint"),
        "days": verified_days,
    }
    run.verification_json = verification
    run.verified_at = utcnow()
    run.status = "VERIFIED"
    db.flush()

    audit.record(
        "LIVE_FORECAST_VERIFY",
        resource_type="prediction_run",
        resource_id=run.public_id,
        reason=f"{run.city_name}:n={n_days}:mae={fusion_mae_mm}",
    )
    creator = db.get(User, run.created_by)
    return _serialize_prediction_run(run, include_result=True, creator_name=creator.username if creator else None)


def list_prediction_runs(db: Session, limit: int = 20) -> list[dict[str, Any]]:
    clamped_limit = max(1, min(50, int(limit)))
    rows = list(
        db.scalars(
            select(PredictionRun)
            .order_by(PredictionRun.created_at.desc(), PredictionRun.id.desc())
            .limit(clamped_limit)
        )
    )
    user_ids = {r.created_by for r in rows if r.created_by is not None}
    users_map: dict[int, str] = {}
    if user_ids:
        for u in db.scalars(select(User).where(User.id.in_(user_ids))):
            users_map[u.id] = u.username
    return [
        _serialize_prediction_run(r, include_result=False, creator_name=users_map.get(r.created_by))
        for r in rows
    ]


def get_prediction_run(db: Session, public_id: str) -> dict[str, Any]:
    run = db.scalar(select(PredictionRun).where(PredictionRun.public_id == public_id))
    if run is None:
        raise HTTPException(status_code=404, detail="NOT_FOUND")
    creator = db.get(User, run.created_by)
    return _serialize_prediction_run(run, include_result=True, creator_name=creator.username if creator else None)
