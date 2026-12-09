"""多灾种目录、重点灾种历史案例研判、外部 JSON 只读试算与评估快照接口。"""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import ROLE_ADMIN, ROLE_ANALYST, ROLE_REVIEWER, CurrentUser, get_current_user, require_roles
from ..errors import error_response
from ..hazards import HAZARDS, hazard_summary
from ..schemas import HazardAssessmentOut, HazardAssessmentCreate
from ..services.audit import audit_context
from ..services.hazard_engine import (
    HazardTrialError,
    create_assessment_record,
    evaluate_key_trial,
    get_assessment_record,
    list_basic_presets,
    list_key_cases,
    predict_basic_hazard,
)
from .replay import read_trial_file

router = APIRouter()

analyst_required = require_roles(ROLE_ANALYST, ROLE_ADMIN)
staff_required = require_roles(ROLE_ANALYST, ROLE_REVIEWER, ROLE_ADMIN)


@router.get("/hazards")
def list_hazards(_=Depends(get_current_user)) -> dict:
    return {"hazards": HAZARDS, "summary": hazard_summary()}


@router.get("/hazards/{code}/cases")
def get_key_hazard_cases(code: str, _=Depends(get_current_user)) -> dict:
    cases = list_key_cases(code)
    return {"hazard_type": code, "cases": cases}


@router.post("/hazards/{code}/trial")
def run_key_hazard_trial(
    code: str,
    request: Request,
    response: Response,
    threshold_code: str,
    current: CurrentUser = Depends(analyst_required),
    dataset=Depends(read_trial_file),
    db: Session = Depends(get_db),
):
    try:
        result = evaluate_key_trial(code, dataset, threshold_code)
    except HazardTrialError as exc:
        return error_response(request, 422, "VALIDATION_ERROR", message=str(exc))

    audit_context(request, db, current).record(
        "HAZARD_TRIAL",
        resource_type="hazard",
        resource_id=code,
        reason=f"threshold={threshold_code}; rows={len(result['rows'])}",
    )
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/hazards/{code}/assessments", response_model=HazardAssessmentOut)
def create_key_hazard_assessment(
    code: str,
    body: HazardAssessmentCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: CurrentUser = Depends(analyst_required),
):
    row = create_assessment_record(
        db,
        code,
        body,
        current,
        audit_context(request, db, current),
    )
    db.commit()
    db.refresh(row)
    return HazardAssessmentOut(
        id=row.id,
        hazard_type=row.hazard_type,
        city_code=row.city_code,
        city_name=row.city_name,
        valid_date=row.valid_date,
        indicator_name=row.indicator_name,
        indicator_unit=row.indicator_unit,
        indicator_value=float(row.indicator_value),
        risk_level=row.risk_level,
        threshold_code=row.threshold_code,
        source_mode=row.source_mode,
        payload_json=row.payload_json,
        created_at=row.created_at,
    )


@router.get("/hazards/assessments/{assessment_id}", response_model=HazardAssessmentOut)
def get_key_hazard_assessment(
    assessment_id: int,
    db: Session = Depends(get_db),
    _=Depends(staff_required),
):
    row = get_assessment_record(db, assessment_id)
    return HazardAssessmentOut(
        id=row.id,
        hazard_type=row.hazard_type,
        city_code=row.city_code,
        city_name=row.city_name,
        valid_date=row.valid_date,
        indicator_name=row.indicator_name,
        indicator_unit=row.indicator_unit,
        indicator_value=float(row.indicator_value),
        risk_level=row.risk_level,
        threshold_code=row.threshold_code,
        source_mode=row.source_mode,
        payload_json=row.payload_json,
        created_at=row.created_at,
    )


@router.get("/hazards/{code}/presets")
def get_basic_hazard_presets(code: str, _=Depends(get_current_user)) -> dict:
    return list_basic_presets(code)


@router.post("/hazards/{code}/predict")
def run_basic_hazard_predict(
    code: str,
    request: Request,
    response: Response,
    current: CurrentUser = Depends(analyst_required),
    payload=Depends(read_trial_file),
    db: Session = Depends(get_db),
):
    try:
        result = predict_basic_hazard(code, payload)
    except HazardTrialError as exc:
        return error_response(request, 422, "VALIDATION_ERROR", message=str(exc))

    audit_context(request, db, current).record(
        "HAZARD_PREDICT",
        resource_type="hazard",
        resource_id=code,
        reason=f"value={result['indicator_value']}{result['indicator_unit']}; level={result['risk_level'] or 'NONE'}",
    )
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result
