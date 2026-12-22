from urllib.error import URLError

import pytest
from fastapi import HTTPException


def _make_hourly_payload(dates: list[str], model_daily: dict[str, dict[str, float]]):
    """生成 4 模式逐小时合成 Open-Meteo 响应。"""
    times: list[str] = []
    hourly: dict[str, list] = {}
    models = ["ecmwf_ifs025", "gfs_global", "icon_global", "gem_global"]
    for m in models:
        for var in ("precipitation", "wind_speed_10m", "wind_gusts_10m", "snowfall", "cape", "temperature_2m"):
            hourly[f"{var}_{m}"] = []

    for d in dates:
        spec = model_daily.get(d, {})
        for h in range(24):
            times.append(f"{d}T{h:02d}:00")
            for m in models:
                p_vals = spec.get("precip", {})
                p_total = p_vals.get(m, 0.0)
                hourly[f"precipitation_{m}"].append(None if p_total is None else p_total / 24.0)

                wind_peak = spec.get("wind", {}).get(m, 3.0)
                hourly[f"wind_speed_10m_{m}"].append(wind_peak if h == 12 else 2.0)

                gust_peak = spec.get("gust", {}).get(m, 5.0)
                hourly[f"wind_gusts_10m_{m}"].append(gust_peak if h == 12 else 3.0)

                snow_total = spec.get("snow", {}).get(m, 0.0)
                hourly[f"snowfall_{m}"].append(snow_total / 24.0)

                cape_peak = spec.get("cape", {}).get(m, 100.0)
                hourly[f"cape_{m}"].append(cape_peak if h == 14 else 50.0)

                tmin = spec.get("tmin", 10.0)
                tmax = spec.get("tmax", 20.0)
                hourly[f"temperature_2m_{m}"].append(tmin if h == 4 else (tmax if h == 14 else (tmin + tmax) / 2.0))

    hourly["time"] = times
    return {"hourly": hourly}


def _make_obs_payload(dates: list[str], daily_precip: dict[str, float]):
    times: list[str] = []
    precip: list[float] = []
    wind: list[float] = []
    temp: list[float] = []
    for d in dates:
        total = daily_precip.get(d, 0.0)
        for h in range(24):
            times.append(f"{d}T{h:02d}:00")
            precip.append(total / 24.0)
            wind.append(3.0)
            temp.append(15.0)
    return {
        "hourly": {
            "time": times,
            "precipitation": precip,
            "wind_speed_10m": wind,
            "temperature_2m": temp,
        }
    }


def test_fusion_math_missing_model_and_observation_mae():
    from backend.app.services.live_forecast import SKILL_WEIGHTS_2024, build_city_live_forecast

    dates = ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23"]
    multi = _make_hourly_payload(
        dates,
        {
            "2026-12-20": {"precip": {"ecmwf_ifs025": 20.0, "gfs_global": 10.0, "icon_global": 14.0, "gem_global": 12.0}},
            "2026-12-21": {"precip": {"ecmwf_ifs025": 4.0, "gfs_global": 2.0, "icon_global": 6.0, "gem_global": None}},
            "2026-12-22": {"precip": {"ecmwf_ifs025": 30.0, "gfs_global": 26.0, "icon_global": 28.0, "gem_global": 24.0}},
            "2026-12-23": {"precip": {"ecmwf_ifs025": 0.0, "gfs_global": 0.0, "icon_global": 0.0, "gem_global": 0.0}},
        },
    )
    obs = _make_obs_payload(dates[:2], {"2026-12-20": 12.0, "2026-12-21": 4.0})

    result = build_city_live_forecast("NANJING", multi, obs, today_str="2026-12-22", days=2)

    assert result["city_code"] == "NANJING"
    assert result["city_name"] == "南京"
    assert result["is_featured"] is True
    assert len(result["past_comparison"]) == 2
    assert len(result["future_days"]) == 2

    day0 = result["past_comparison"][0]
    assert day0["fused_mean_mm"] == pytest.approx(14.0, abs=1e-2)
    expected_skill_0 = (
        20.0 * SKILL_WEIGHTS_2024["ecmwf_ifs025"]
        + 10.0 * SKILL_WEIGHTS_2024["gfs_global"]
        + 14.0 * SKILL_WEIGHTS_2024["icon_global"]
        + 12.0 * SKILL_WEIGHTS_2024["gem_global"]
    ) / sum(SKILL_WEIGHTS_2024.values())
    assert day0["fused_skill_mm"] == pytest.approx(expected_skill_0, abs=1e-2)
    assert day0["observed_mm"] == pytest.approx(12.0, abs=1e-2)
    assert day0["abs_error_mm"] == pytest.approx(2.0, abs=1e-2)
    assert day0["baseline_error_mm"] == pytest.approx(8.0, abs=1e-2)
    assert day0["hit_10mm"] is True

    # Missing GEM on 2026-12-21: equal mean uses only the 3 available models
    day1 = result["past_comparison"][1]
    assert day1["models"]["gem_global"] is None
    assert day1["fused_mean_mm"] == pytest.approx(4.0, abs=1e-2)
    assert day1["abs_error_mm"] == pytest.approx(0.0, abs=1e-2)

    # Past 2-day MAE: fusion = (2 + 0) / 2 = 1.0, ECMWF baseline = (8 + 0) / 2 = 4.0
    assert result["comparison_summary"]["n_days"] == 2
    assert result["comparison_summary"]["fusion_mae_mm"] == pytest.approx(1.0, abs=1e-2)
    assert result["comparison_summary"]["baseline_mae_mm"] == pytest.approx(4.0, abs=1e-2)
    assert result["comparison_summary"]["hit_rate_10mm"] == pytest.approx(1.0, abs=1e-2)


def test_all_eight_hazards_thresholds_and_cold_wave_drop():
    from backend.app.services.live_forecast import build_city_live_forecast

    dates = ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23"]
    multi = _make_hourly_payload(
        dates,
        {
            "2026-12-20": {"tmin": 12.0, "tmax": 20.0},
            "2026-12-21": {"tmin": 10.0, "tmax": 22.0},
            "2026-12-22": {
                "precip": {"ecmwf_ifs025": 52.0, "gfs_global": 50.0, "icon_global": 54.0, "gem_global": 48.0},
                "wind": {"ecmwf_ifs025": 25.0, "gfs_global": 18.0, "icon_global": 12.0, "gem_global": 10.0},
                "gust": {"ecmwf_ifs025": 26.0, "gfs_global": 19.0, "icon_global": 15.0, "gem_global": 14.0},
                "snow": {"ecmwf_ifs025": 6.0, "gfs_global": 8.0, "icon_global": 4.0, "gem_global": 6.0},
                "cape": {"ecmwf_ifs025": 2100.0, "gfs_global": 800.0, "icon_global": 500.0, "gem_global": 600.0},
                "tmin": 1.0,  # 48h drop from 12.0 -> 11.0°C (YELLOW)
                "tmax": 38.0,  # ORANGE heatwave
            },
            "2026-12-23": {"tmin": 2.0, "tmax": 15.0},
        },
    )

    res = build_city_live_forecast("NANJING", multi, None, today_str="2026-12-22", days=2)
    by_code = {h["code"]: h for h in res["hazards_summary"]}
    assert [h["code"] for h in res["hazards_summary"][:4]] == ["RAINSTORM", "TYPHOON", "SNOWSTORM", "THUNDERSTORM"]
    assert len(res["hazards_summary"]) == 8

    assert by_code["RAINSTORM"]["risk_level"] == "ORANGE"
    assert by_code["RAINSTORM"]["can_create_warning"] is True
    assert by_code["RAINSTORM"]["aggregation_method"] == "四模式等权融合"
    assert by_code["TYPHOON"]["risk_level"] == "YELLOW"
    assert by_code["TYPHOON"]["can_create_warning"] is True
    assert by_code["TYPHOON"]["aggregation_method"] == "四模式包络最大值（防灾保守）"
    assert by_code["SNOWSTORM"]["risk_level"] == "BLUE"
    assert by_code["SNOWSTORM"]["can_create_warning"] is True
    assert by_code["SNOWSTORM"]["aggregation_method"] == "四模式等权均值"
    assert by_code["THUNDERSTORM"]["risk_level"] == "YELLOW"
    assert by_code["THUNDERSTORM"]["can_create_warning"] is True
    assert by_code["THUNDERSTORM"]["aggregation_method"] == "四模式包络最大值（防灾保守）"

    assert by_code["HEATWAVE"]["risk_level"] == "ORANGE"
    assert by_code["HEATWAVE"]["can_create_warning"] is False
    assert by_code["HEATWAVE"]["aggregation_method"] == "四模式包络最大值（防灾保守）"
    assert by_code["COLD_WAVE"]["peak_value"] == pytest.approx(11.0, abs=1e-2)
    assert by_code["COLD_WAVE"]["risk_level"] == "YELLOW"
    assert by_code["COLD_WAVE"]["aggregation_method"] == "四模式最低温均值 · 48h 降幅"
    assert by_code["HAIL_WIND"]["risk_level"] == "ORANGE"
    assert by_code["HAIL_WIND"]["aggregation_method"] == "四模式包络最大值（防灾保守）"
    assert by_code["DROUGHT"]["risk_level"] is None
    assert by_code["DROUGHT"]["aggregation_method"] == "融合降水 <1mm 连续干日"

    res_skill = build_city_live_forecast(
        "NANJING", multi, None, today_str="2026-12-22", days=2, fusion_strategy="skill_weighted"
    )
    by_code_skill = {h["code"]: h for h in res_skill["hazards_summary"]}
    assert by_code_skill["RAINSTORM"]["aggregation_method"] == "2024 降水技能加权融合"
    for non_rain in ("TYPHOON", "SNOWSTORM", "THUNDERSTORM", "HEATWAVE", "COLD_WAVE", "HAIL_WIND", "DROUGHT"):
        assert by_code_skill[non_rain]["aggregation_method"] == by_code[non_rain]["aggregation_method"]

    res_custom = build_city_live_forecast(
        "NANJING",
        multi,
        None,
        today_str="2026-12-22",
        days=2,
        fusion_strategy="custom_weights",
        weights={"ecmwf_ifs025": 0.5, "gfs_global": 0.5, "icon_global": 0.0, "gem_global": 0.0},
    )
    by_code_custom = {h["code"]: h for h in res_custom["hazards_summary"]}
    assert by_code_custom["RAINSTORM"]["aggregation_method"] == "自定义加权融合"
    for non_rain in ("TYPHOON", "SNOWSTORM", "THUNDERSTORM", "HEATWAVE", "COLD_WAVE", "HAIL_WIND", "DROUGHT"):
        assert by_code_custom[non_rain]["aggregation_method"] == by_code[non_rain]["aggregation_method"]

    mbv = res["future_days"][0]["models_by_var"]
    expected_models = {"ecmwf_ifs025", "gfs_global", "icon_global", "gem_global"}
    for var_key in ("precip", "wind", "gust", "snow", "cape", "tmax", "tmin"):
        assert var_key in mbv
        assert set(mbv[var_key].keys()) == expected_models
    assert mbv["wind"]["ecmwf_ifs025"] == pytest.approx(25.0, abs=1e-2)
    assert mbv["cape"]["ecmwf_ifs025"] == pytest.approx(2100.0, abs=1e-2)
    assert mbv["tmax"]["gfs_global"] == pytest.approx(38.0, abs=1e-2)


def test_invalid_city_raises_400():
    from backend.app.services.live_forecast import get_live_forecast

    with pytest.raises(HTTPException) as exc:
        get_live_forecast("ATLANTIS")
    assert exc.value.status_code == 400
    assert exc.value.detail == "INVALID_PARAMETER"


def test_fallback_snapshot_used_on_network_error(monkeypatch, tmp_path):
    import json
    from backend.app.services import live_forecast

    dates = ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23"]
    snap = {
        "fetched_at": "2026-12-22T12:00:00+08:00",
        "cities": {
            "NANJING": {
                "multi": _make_hourly_payload(dates, {"2026-12-22": {"precip": {"ecmwf_ifs025": 12.0, "gfs_global": 12.0, "icon_global": 12.0, "gem_global": 12.0}}}),
                "obs": _make_obs_payload(dates[:2], {"2026-12-20": 0.0, "2026-12-21": 0.0}),
                "today_str": "2026-12-22",
            }
        },
    }
    snap_path = tmp_path / "fallback.json"
    snap_path.write_text(json.dumps(snap), encoding="utf-8")

    monkeypatch.setattr(live_forecast, "FALLBACK_SNAPSHOT_PATH", snap_path)
    monkeypatch.setattr(live_forecast, "_mem_cache", {})
    monkeypatch.setattr(live_forecast, "_redis_get", lambda _k: None)
    monkeypatch.setattr(live_forecast, "_redis_set", lambda _k, _v, _ttl: None)

    def _boom(_city, past_days=2, forecast_days=5):
        raise URLError("network down")

    monkeypatch.setattr(live_forecast, "_fetch_open_meteo_city", _boom)

    res = live_forecast.get_live_forecast("NANJING", days=2, refresh=True)
    assert res["data_source"] == "FALLBACK_SNAPSHOT"
    assert res["fallback_reason"]
    assert res["city_code"] == "NANJING"
    assert res["future_days"][0]["fused_mean_mm"] == pytest.approx(12.0, abs=1e-2)


def test_resolve_fusion_weights_and_validation():
    from backend.app.services.live_forecast import SKILL_WEIGHTS_2024, resolve_fusion_weights

    strat, w_eq = resolve_fusion_weights("equal_mean")
    assert strat == "equal_mean"
    assert all(v == pytest.approx(0.25, abs=1e-4) for v in w_eq.values())

    strat, w_sk = resolve_fusion_weights("skill_weighted")
    assert strat == "skill_weighted"
    assert sum(w_sk.values()) == pytest.approx(1.0, abs=1e-3)
    assert w_sk["ecmwf_ifs025"] > w_sk["gfs_global"]
    assert w_sk["ecmwf_ifs025"] == pytest.approx(
        SKILL_WEIGHTS_2024["ecmwf_ifs025"] / sum(SKILL_WEIGHTS_2024.values()), abs=1e-3
    )

    strat, w_cu = resolve_fusion_weights(
        "custom_weights",
        {"ecmwf_ifs025": 3.0, "gfs_global": 1.0, "icon_global": 0.0, "gem_global": 0.0},
    )
    assert strat == "custom_weights"
    assert w_cu == {
        "ecmwf_ifs025": 0.75,
        "gfs_global": 0.25,
        "icon_global": 0.0,
        "gem_global": 0.0,
    }

    for bad_weights in (None, {}, {"ecmwf_ifs025": -1.0}, {"ecmwf_ifs025": 0.0}):
        with pytest.raises(HTTPException) as exc:
            resolve_fusion_weights("custom_weights", bad_weights)
        assert exc.value.status_code == 422

    with pytest.raises(HTTPException) as exc:
        resolve_fusion_weights("unknown_strategy")
    assert exc.value.status_code == 422


def test_custom_city_coords_and_custom_weights_provenance():
    from backend.app.services.live_forecast import build_city_live_forecast

    dates = ["2026-12-21", "2026-12-22", "2026-12-23"]
    multi = _make_hourly_payload(
        dates,
        {
            "2026-12-22": {"precip": {"ecmwf_ifs025": 40.0, "gfs_global": 0.0, "icon_global": 0.0, "gem_global": 0.0}},
        },
    )
    res = build_city_live_forecast(
        "HARBIN",
        multi,
        None,
        city_name="哈尔滨",
        lat=45.8038,
        lon=126.5349,
        today_str="2026-12-22",
        days=2,
        fusion_strategy="custom_weights",
        weights={"ecmwf_ifs025": 0.75, "gfs_global": 0.25, "icon_global": 0.0, "gem_global": 0.0},
    )
    assert res["city_code"] == "HARBIN"
    assert res["city_name"] == "哈尔滨"
    assert res["lat"] == pytest.approx(45.8038, abs=1e-4)
    assert res["lon"] == pytest.approx(126.5349, abs=1e-4)
    assert res["fusion_strategy"] == "custom_weights"
    assert res["future_days"][0]["fused_mean_mm"] == pytest.approx(10.0, abs=1e-2)
    assert res["future_days"][0]["fused_active_mm"] == pytest.approx(30.0, abs=1e-2)
    assert res["future_days"][0]["risk_level"] == "YELLOW"
    assert len(res["provenance"]["payload_sha256"]) == 64
    assert res["provenance"]["hourly_points"] == 72


def test_geocode_cities_live_and_fallback(monkeypatch):
    from backend.app.services import live_forecast

    monkeypatch.setattr(live_forecast, "_geocode_cache", {})

    def _fake_geo(_url, timeout=10, retries=1):
        return {
            "results": [
                {
                    "id": 2037013,
                    "name": "哈尔滨",
                    "admin1": "黑龙江省",
                    "country": "中国",
                    "latitude": 45.8038,
                    "longitude": 126.5349,
                },
                {
                    "id": 1799962,
                    "name": "南京",
                    "admin1": "江苏省",
                    "country": "中国",
                    "latitude": 32.0617,
                    "longitude": 118.7778,
                },
            ]
        }

    monkeypatch.setattr(live_forecast, "_http_get_json", _fake_geo)
    items = live_forecast.geocode_cities("哈尔滨", count=5)
    assert len(items) == 2
    assert items[0]["city_code"] == "GEO_2037013"
    assert items[0]["city_name"] == "哈尔滨"
    assert items[0]["source"] == "OPEN_METEO_GEOCODING"
    assert items[1]["city_code"] == "NANJING"

    monkeypatch.setattr(live_forecast, "_geocode_cache", {})

    def _fail(_url, timeout=10, retries=1):
        raise URLError("offline")

    monkeypatch.setattr(live_forecast, "_http_get_json", _fail)
    fb = live_forecast.geocode_cities("哈尔滨", count=5)
    assert len(fb) == 1
    assert fb[0]["city_name"] == "哈尔滨"
    assert fb[0]["source"] == "LOCAL_FALLBACK"


def test_execute_and_verify_prediction_run_closed_loop(monkeypatch):
    from types import SimpleNamespace

    from backend.app.deps import CurrentUser
    from backend.app.schemas import LiveForecastRunCreate
    from backend.app.services import live_forecast

    class FakeSession:
        def __init__(self):
            self.rows = []

        def add(self, obj):
            obj.id = len(self.rows) + 1
            self.rows.append(obj)

        def flush(self):
            return None

        def scalar(self, _stmt):
            return self.rows[-1] if self.rows else None

        def get(self, _cls, _id):
            return SimpleNamespace(id=7, username="analyst_demo")

    class FakeAudit:
        def __init__(self):
            self.events = []

        def record(self, action, **kwargs):
            self.events.append((action, kwargs))

    dates = ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23"]
    multi = _make_hourly_payload(
        dates,
        {
            "2026-12-20": {"precip": {"ecmwf_ifs025": 10.0, "gfs_global": 10.0, "icon_global": 10.0, "gem_global": 10.0}},
            "2026-12-21": {"precip": {"ecmwf_ifs025": 2.0, "gfs_global": 2.0, "icon_global": 2.0, "gem_global": 2.0}},
            "2026-12-22": {"precip": {"ecmwf_ifs025": 20.0, "gfs_global": 12.0, "icon_global": 16.0, "gem_global": 12.0}},
            "2026-12-23": {"precip": {"ecmwf_ifs025": 0.0, "gfs_global": 0.0, "icon_global": 0.0, "gem_global": 0.0}},
        },
    )
    obs_initial = _make_obs_payload(dates[:2], {"2026-12-20": 8.0, "2026-12-21": 2.0})
    obs_fresh = _make_obs_payload(dates[:3], {"2026-12-20": 10.0, "2026-12-21": 4.0, "2026-12-22": 14.0})

    monkeypatch.setattr(
        live_forecast,
        "_fetch_open_meteo_coords",
        lambda _lat, _lon, past_days=2, forecast_days=5: {
            "multi": multi,
            "obs": obs_initial,
            "fetched_at": "2026-12-22T10:00:00+08:00",
            "today_str": "2026-12-22",
            "provenance": {
                "endpoint": "https://api.open-meteo.com/v1/forecast",
                "request_url": "https://api.open-meteo.com/v1/forecast?test=1",
                "query_params": {"latitude": 45.8038, "longitude": 126.5349},
                "fetch_latency_ms": 182,
                "payload_sha256": "a" * 64,
                "hourly_points": 96,
                "models": ["ecmwf_ifs025", "gfs_global", "icon_global", "gem_global"],
                "fetched_at": "2026-12-22T10:00:00+08:00",
            },
        },
    )
    monkeypatch.setattr(
        live_forecast,
        "_fetch_open_meteo_obs_only",
        lambda _lat, _lon, past_days=5, forecast_days=2: {
            "obs": obs_fresh,
            "today_str": "2026-12-22",
            "verified_at": "2026-12-22T22:00:00+08:00",
            "verify_latency_ms": 95,
            "verify_sha256": "b" * 64,
            "verify_endpoint": "https://api.open-meteo.com/v1/forecast?obs=1",
        },
    )

    db = FakeSession()
    audit = FakeAudit()
    user = CurrentUser(id=7, username="analyst_demo", roles=["ANALYST"])
    payload = LiveForecastRunCreate(
        city_code="GEO_2037013",
        city_name="哈尔滨",
        lat=45.8038,
        lon=126.5349,
        days=2,
        fusion_strategy="equal_mean",
    )
    created = live_forecast.execute_live_prediction_run(db, payload, user, audit)
    assert created["public_id"].startswith("PR-")
    assert created["status"] == "PREDICTED"
    assert created["city_name"] == "哈尔滨"
    assert created["fetch_latency_ms"] == 182
    assert created["payload_sha256"] == "a" * 64
    assert audit.events[0][0] == "LIVE_FORECAST_RUN"
    assert audit.events[0][1]["resource_type"] == "prediction_run"

    verified = live_forecast.verify_prediction_run(db, created["public_id"], user, audit)
    assert verified["status"] == "VERIFIED"
    v = verified["verification"]
    assert v["n_days"] == 3
    # 12-20: |10-10|=0, 12-21: |2-4|=2, 12-22: |15-14|=1 => MAE=1.0
    assert v["fusion_mae_mm"] == pytest.approx(1.0, abs=1e-2)
    # ECMWF: 12-20: 0, 12-21: 2, 12-22: |20-14|=6 => MAE=2.67
    assert v["baseline_mae_mm"] == pytest.approx(2.67, abs=1e-2)
    assert v["hit_rate_10mm"] == pytest.approx(1.0, abs=1e-2)
    assert v["verify_latency_ms"] == 95
    assert audit.events[1][0] == "LIVE_FORECAST_VERIFY"


def test_stale_builtin_city_code_ignored_when_coords_far_away():
    from backend.app.schemas import LiveForecastRunCreate
    from backend.app.services.live_forecast import _resolve_target_location

    payload = LiveForecastRunCreate(
        city_code="NANJING",
        city_name="成都",
        lat=30.5728,
        lon=104.0668,
        days=5,
        fusion_strategy="equal_mean",
    )
    code, name, lat, lon = _resolve_target_location(payload)
    assert code == "CUSTOM"
    assert name == "成都"
    assert lat == pytest.approx(30.5728, abs=1e-4)
    assert lon == pytest.approx(104.0668, abs=1e-4)


def test_fetch_open_meteo_coords_fetches_multi_and_obs_concurrently(monkeypatch):
    import time

    from backend.app.services import live_forecast

    def _slow_get(url: str, timeout: int = 15, retries: int = 2):
        time.sleep(0.15)
        if "models=" in url:
            return {"hourly": {"time": ["2026-12-23T00:00"]}}
        return {"hourly": {"time": ["2026-12-22T00:00"], "precipitation": [0.0]}}

    monkeypatch.setattr(live_forecast, "_http_get_json", _slow_get)
    t0 = time.perf_counter()
    res = live_forecast._fetch_open_meteo_coords(32.0603, 118.7969, past_days=2, forecast_days=5)
    elapsed = time.perf_counter() - t0
    assert res["multi"]["hourly"]["time"] == ["2026-12-23T00:00"]
    assert res["obs"]["hourly"]["time"] == ["2026-12-22T00:00"]
    assert elapsed < 0.28

    def _obs_fail(url: str, timeout: int = 15, retries: int = 2):
        if "models=" in url:
            return {"hourly": {"time": ["2026-12-23T00:00"]}}
        raise RuntimeError("obs timeout")

    monkeypatch.setattr(live_forecast, "_http_get_json", _obs_fail)
    res_degraded = live_forecast._fetch_open_meteo_coords(32.0603, 118.7969, past_days=2, forecast_days=5)
    assert res_degraded["multi"]["hourly"]["time"] == ["2026-12-23T00:00"]
    assert res_degraded["obs"] is None
