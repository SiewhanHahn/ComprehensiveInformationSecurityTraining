from fastapi import APIRouter, Depends, HTTPException

from ..deps import get_current_user
from ..schemas import (
    AblationSummaryOut,
    ExperimentDetail,
    ExperimentListItem,
    LatestPredictionsOut,
    ModelAblationOut,
)
from ..services import metrics

router = APIRouter()


@router.get("/metrics/experiments", response_model=list[ExperimentListItem])
def experiments(_=Depends(get_current_user)):
    return metrics.list_experiments()


@router.get("/metrics/ablation", response_model=AblationSummaryOut)
def ablation(_=Depends(get_current_user)):
    summary = metrics.get_ablation_summary()
    if summary is None:
        raise HTTPException(status_code=404, detail="NOT_FOUND")
    return summary


@router.get("/metrics/model-ablation", response_model=ModelAblationOut)
def model_ablation(_=Depends(get_current_user)):
    summary = metrics.get_model_ablation_summary()
    if summary is None:
        raise HTTPException(status_code=404, detail="NOT_FOUND")
    return summary


@router.get("/metrics/latest-predictions", response_model=LatestPredictionsOut)
def latest_predictions(_=Depends(get_current_user)):
    summary = metrics.get_latest_predictions()
    if summary is None:
        raise HTTPException(status_code=404, detail="NOT_FOUND")
    return summary


@router.get("/metrics/experiments/{version}", response_model=ExperimentDetail)
def experiment(version: str, _=Depends(get_current_user)):
    detail = metrics.get_experiment(version)
    if detail is None:
        raise HTTPException(status_code=404, detail="NOT_FOUND")
    return detail
