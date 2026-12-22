# Copyright (c) 2026 谢文瀚(Wenhan Xie)、周嘉诣(Yijia Chou). All Rights Reserved.
# 版权所有，保留所有权利。仅限课程考核评阅，详见 LICENSE / Course evaluation only; see LICENSE.

"""实时多模式预报、动态预测闭环与全 8 灾种风险总览接口。"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..cities import DEFAULT_LIVE_CITY
from ..db import get_db
from ..deps import CurrentUser, get_current_user
from ..schemas import LiveForecastRunCreate
from ..services.audit import audit_context
from ..services.live_forecast import (
    execute_live_prediction_run,
    geocode_cities,
    get_live_forecast,
    get_live_overview,
    get_prediction_run,
    list_prediction_runs,
    verify_prediction_run,
)

router = APIRouter()


@router.get("/forecast/live")
def live_forecast(
    city: str = Query(default=DEFAULT_LIVE_CITY, max_length=32),
    days: int = Query(default=5, ge=1, le=7),
    refresh: bool = Query(default=False),
    _=Depends(get_current_user),
) -> dict:
    return get_live_forecast(city_code=city, days=days, refresh=refresh)


@router.get("/forecast/live/overview")
def live_forecast_overview(
    refresh: bool = Query(default=False),
    _=Depends(get_current_user),
) -> dict:
    return get_live_overview(refresh=refresh)


@router.get("/forecast/geocode")
def forecast_geocode(
    q: str = Query(default="", max_length=64),
    count: int = Query(default=6, ge=1, le=10),
    _=Depends(get_current_user),
) -> dict:
    return {"query": q, "items": geocode_cities(q, count=count)}


@router.post("/forecast/live/run")
def run_live_forecast(
    payload: LiveForecastRunCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
) -> dict:
    audit = audit_context(request, db, current)
    result = execute_live_prediction_run(db, payload, current, audit)
    db.commit()
    return result


@router.get("/forecast/runs")
def forecast_runs_list(
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
) -> dict:
    return {"items": list_prediction_runs(db, limit=limit)}


@router.get("/forecast/runs/{public_id}")
def forecast_run_detail(
    public_id: str,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
) -> dict:
    return get_prediction_run(db, public_id)


@router.post("/forecast/runs/{public_id}/verify")
def forecast_run_verify(
    public_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
) -> dict:
    audit = audit_context(request, db, current)
    result = verify_prediction_run(db, public_id, current, audit)
    db.commit()
    return result
