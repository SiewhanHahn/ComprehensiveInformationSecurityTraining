from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import false, func, select
from sqlalchemy.orm import Session

from ..cities import CITIES, DEFAULT_MODELS, LEAD_HOURS
from ..clock import utcnow
from ..db import get_db
from ..deps import get_current_user
from ..models import DataSource, Dataset, ForecastRecord, ObservationRecord
from ..services.replay import latest_dataset

router = APIRouter()


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


@router.get("/monitor/status")
def monitor_status(
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
) -> dict:
    sources = db.scalars(select(DataSource).order_by(DataSource.id)).all()
    datasets = db.scalars(select(Dataset).order_by(Dataset.id.desc())).all()

    # 与回放口径对齐：最新非 FAILED 的 FORECAST 数据集、固定 24 小时提前量、只认四个默认模式、
    # 且只算有值且标记完整的记录。否则监测页会说 COMPLETE，同一天的 /replay 判 PARTIAL、
    # 创建预警再返回 409 PARTIAL_DATA。所有计数都必须落在同一个数据集上，不能把
    # 历史数据集/其他提前量的行混进来。
    forecast_dataset = latest_dataset(db, "FORECAST")
    # 观测必须与预报同一版本，不能各自取最新：否则卡片会用 V2 的预报配 V1 的观测。
    observation_dataset = (
        latest_dataset(db, "ERA5_LABEL", version=forecast_dataset.version)
        if forecast_dataset is not None
        else None
    )
    expected = len(DEFAULT_MODELS)
    aligned = (
        ForecastRecord.lead_hours == LEAD_HOURS,
        ForecastRecord.model_code.in_(DEFAULT_MODELS),
        ForecastRecord.precipitation_mm.is_not(None),
        ForecastRecord.is_complete.is_(True),
    )
    forecast_scope = (
        (ForecastRecord.dataset_id == forecast_dataset.id,) if forecast_dataset is not None else (false(),)
    )
    observation_scope = (
        (ObservationRecord.dataset_id == observation_dataset.id,)
        if observation_dataset is not None
        else (false(),)
    )

    forecast_count = db.scalar(
        select(func.count()).select_from(ForecastRecord).where(*forecast_scope, *aligned)
    ) or 0
    # 观测统计只含 ERA5 代理标签且具备有效降水量，避免与 GHCN 站点观测或空值行混算
    observation_count = db.scalar(
        select(func.count())
        .select_from(ObservationRecord)
        .where(
            ObservationRecord.observation_type == "ERA5_PROXY",
            ObservationRecord.precipitation_mm.is_not(None),
            *observation_scope,
        )
    ) or 0
    latest_valid_at = db.scalar(select(func.max(ForecastRecord.valid_at)).where(*forecast_scope, *aligned))
    latest_observed_date = db.scalar(
        select(func.max(ObservationRecord.observed_date)).where(
            ObservationRecord.observation_type == "ERA5_PROXY",
            ObservationRecord.precipitation_mm.is_not(None),
            *observation_scope,
        )
    )
    cities = sorted(
        db.scalars(
            select(ForecastRecord.city_code).distinct().where(*forecast_scope, *aligned)
        ).all()
    )

    models_stmt = select(func.distinct(ForecastRecord.model_code)).where(*aligned, *forecast_scope)
    per_city_stmt = (
        select(
            ForecastRecord.city_code,
            func.count(func.distinct(ForecastRecord.model_code)),
        )
        .where(*aligned, *forecast_scope)
        .group_by(ForecastRecord.city_code)
    )
    partial_stmt = (
        select(
            ForecastRecord.city_code,
            ForecastRecord.valid_at,
        )
        .where(*aligned, *forecast_scope)
        .group_by(ForecastRecord.city_code, ForecastRecord.valid_at)
        .having(func.count(func.distinct(ForecastRecord.model_code)) < expected)
    )

    models = sorted(db.scalars(models_stmt).all())
    per_city_rows = db.execute(per_city_stmt).all()
    per_city = [
        {"city_code": city, "model_count": count}
        for city, count in per_city_rows
    ]
    partial_days = len(db.execute(partial_stmt).all())
    present_cities = {city for city, _ in per_city_rows}
    completeness = (
        "COMPLETE"
        if set(CITIES).issubset(present_cities)
        and partial_days == 0
        and all(count >= expected for _, count in per_city_rows)
        else "PARTIAL"
    )

    return {
        "mode": "SNAPSHOT",
        "generated_at": utcnow().isoformat(),
        "sources": [
            {
                "code": s.code,
                "name": s.name,
                "data_type": s.data_type,
                "license_note": s.license_note,
                "is_active": s.is_active,
            }
            for s in sources
        ],
        "datasets": [
            {
                "id": d.id,
                "dataset_type": d.dataset_type,
                "version": d.version,
                "period_start": d.period_start.isoformat(),
                "period_end": d.period_end.isoformat(),
                "row_count": d.row_count,
                "quality_status": d.quality_status,
                "imported_at": _iso(d.imported_at),
            }
            for d in datasets
        ],
        "records": {
            "forecast": forecast_count,
            "observation": observation_count,
            "latest_forecast_valid_at": _iso(latest_valid_at),
            "latest_observed_date": latest_observed_date.isoformat() if latest_observed_date else None,
        },
        "coverage": {
            "models": models,
            "expected_models": DEFAULT_MODELS,
            "cities": cities,
            "per_city": per_city,
            "partial_days": partial_days,
            "dataset_version": forecast_dataset.version if forecast_dataset is not None else None,
            "completeness": completeness,
        },
    }
