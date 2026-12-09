"""4 重点灾种（暴雨 + 台风/雪灾/雷电）案例、外部试算只读隔离与全闭环 RBAC 测试。

前半部分基于 SQLite 内存库与依赖注入在本地免外部依赖运行；
带 ``@pytest.mark.integration`` 的用例在 MySQL/Redis 环境（``RUN_INTEGRATION=1``）下跑真实库闭环。
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import csrf_headers


def _build_sqlite_app_and_users():
    from backend.app.db import get_db
    from backend.app.deps import CurrentUser, get_current_user
    from backend.app.hazards import HAZARDS
    from backend.app.main import app
    from backend.app.models import Role, User, UserRole, WarningSubscription, WarningThreshold

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as conn:
        for ddl in (
            "CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password_hash TEXT, display_name TEXT, is_active INTEGER, failed_login_count INTEGER, locked_until DATETIME, created_at DATETIME, updated_at DATETIME)",
            "CREATE TABLE roles (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, name TEXT, created_at DATETIME)",
            "CREATE TABLE user_roles (user_id INTEGER, role_id INTEGER, granted_by INTEGER, granted_at DATETIME, PRIMARY KEY (user_id, role_id))",
            "CREATE TABLE data_sources (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, name TEXT, data_type TEXT, endpoint TEXT, license_note TEXT, is_active INTEGER, created_at DATETIME)",
            "CREATE TABLE datasets (id INTEGER PRIMARY KEY AUTOINCREMENT, source_id INTEGER, dataset_type TEXT, version TEXT, period_start DATE, period_end DATE, row_count INTEGER, quality_status TEXT, imported_at DATETIME, checksum TEXT)",
            "CREATE TABLE forecast_records (id INTEGER PRIMARY KEY AUTOINCREMENT, dataset_id INTEGER, city_code TEXT, model_code TEXT, valid_at DATETIME, lead_hours INTEGER, precipitation_mm NUMERIC, is_complete INTEGER, created_at DATETIME)",
            "CREATE TABLE observation_records (id INTEGER PRIMARY KEY AUTOINCREMENT, dataset_id INTEGER, city_code TEXT, station_code TEXT, observation_type TEXT, observed_date DATE, precipitation_mm NUMERIC, quality_flag TEXT, created_at DATETIME)",
            "CREATE TABLE warning_thresholds (id INTEGER PRIMARY KEY AUTOINCREMENT, hazard_type TEXT, code TEXT, threshold_mm NUMERIC, level TEXT, is_active INTEGER, UNIQUE (hazard_type, code))",
            "CREATE TABLE fusion_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, algorithm_version TEXT, method TEXT, lead_hours INTEGER, weights_json TEXT, input_count INTEGER, status TEXT, executed_at DATETIME, created_by INTEGER)",
            "CREATE TABLE fusion_inputs (fusion_run_id INTEGER, forecast_record_id INTEGER, model_code TEXT, value_mm NUMERIC, PRIMARY KEY (fusion_run_id, forecast_record_id))",
            "CREATE TABLE warning_results (id INTEGER PRIMARY KEY AUTOINCREMENT, fusion_run_id INTEGER, threshold_id INTEGER, city_code TEXT, valid_date DATE, fused_mm NUMERIC, baseline_mm NUMERIC, proxy_label_mm NUMERIC, risk_level TEXT, data_status TEXT, created_at DATETIME)",
            "CREATE TABLE hazard_assessments (id INTEGER PRIMARY KEY AUTOINCREMENT, hazard_type TEXT, city_code TEXT, city_name TEXT, valid_date DATE, indicator_name TEXT, indicator_unit TEXT, indicator_value NUMERIC, risk_level TEXT, threshold_code TEXT, source_mode TEXT, payload_json TEXT, created_by INTEGER, created_at DATETIME)",
            "CREATE TABLE warnings (id INTEGER PRIMARY KEY AUTOINCREMENT, public_id TEXT UNIQUE, warning_result_id INTEGER, hazard_assessment_id INTEGER, hazard_type TEXT, created_by INTEGER, status TEXT, title TEXT, area_text TEXT, impact_text TEXT, reasoning_text TEXT, version_no INTEGER, submitted_at DATETIME, approved_at DATETIME, published_at DATETIME, withdrawn_at DATETIME, published_by INTEGER, withdrawn_by INTEGER, created_at DATETIME, updated_at DATETIME)",
            "CREATE TABLE warning_reviews (id INTEGER PRIMARY KEY AUTOINCREMENT, warning_id INTEGER, reviewer_id INTEGER, decision TEXT, comment TEXT, created_at DATETIME)",
            "CREATE TABLE warning_feedback (id INTEGER PRIMARY KEY AUTOINCREMENT, warning_id INTEGER, created_by INTEGER, response_status TEXT, content TEXT, created_at DATETIME)",
            "CREATE TABLE warning_subscriptions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, hazard_type TEXT, city_code TEXT, created_at DATETIME, updated_at DATETIME, UNIQUE (user_id, hazard_type, city_code))",
            "CREATE TABLE notifications (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, title TEXT, body TEXT, resource_type TEXT, resource_id TEXT, dedupe_key TEXT UNIQUE, read_at DATETIME, created_at DATETIME)",
            "CREATE TABLE response_tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, warning_id INTEGER, assignee_id INTEGER, created_by INTEGER, status TEXT, due_at DATETIME, acked_at DATETIME, completed_at DATETIME, escalated_at DATETIME, escalation_level INTEGER, note TEXT, created_at DATETIME, updated_at DATETIME)",
            "CREATE TABLE audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id INTEGER, actor_role TEXT, action TEXT, resource_type TEXT, resource_id TEXT, result TEXT, reason TEXT, request_id TEXT, ip_address TEXT, created_at DATETIME)",
        ):
            conn.execute(text(ddl))

    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with SessionLocal() as db:
        roles = {
            code: Role(code=code, name=code)
            for code in ("ADMIN", "ANALYST", "REVIEWER", "VIEWER")
        }
        db.add_all(list(roles.values()))
        db.flush()

        users = {
            "analyst": User(username="analyst", password_hash="x", display_name="分析员", is_active=True),
            "reviewer": User(username="reviewer", password_hash="x", display_name="审核员", is_active=True),
            "viewer": User(username="viewer", password_hash="x", display_name="查看用户", is_active=True),
            "admin": User(username="admin", password_hash="x", display_name="管理员", is_active=True),
        }
        db.add_all(list(users.values()))
        db.flush()

        role_map = {
            "analyst": ["ANALYST"],
            "reviewer": ["REVIEWER"],
            "viewer": ["VIEWER"],
            "admin": ["ADMIN"],
        }
        for uname, uobj in users.items():
            for rcode in role_map[uname]:
                db.add(UserRole(user_id=uobj.id, role_id=roles[rcode].id))

        for h in HAZARDS:
            for t in h["thresholds"]:
                db.add(
                    WarningThreshold(
                        hazard_type=h["code"],
                        code=t["code"],
                        threshold_mm=Decimal(str(t["value"])),
                        level=t["code"],
                        is_active=True,
                    )
                )

        # 查看用户订阅全部重点灾种
        for key_code in ("TYPHOON", "SNOWSTORM", "THUNDERSTORM"):
            db.add(WarningSubscription(user_id=users["viewer"].id, hazard_type=key_code, city_code=""))

        db.commit()

        user_map = {
            uname: CurrentUser(
                id=uobj.id,
                username=uobj.username,
                roles=role_map[uname],
                display_name=uobj.display_name,
            )
            for uname, uobj in users.items()
        }

    state = {"current": user_map["analyst"]}

    def override_db():
        db: Session = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_user():
        return state["current"]

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = override_user
    client = TestClient(app)
    return app, client, SessionLocal, state, user_map


def test_key_hazards_cases_and_trial_readonly_and_rbac():
    from backend.app.models import AuditLog, HazardAssessment, Warning

    app, client, SessionLocal, state, user_map = _build_sqlite_app_and_users()
    try:
        # 已登录用户可读 4 个重点灾种案例，非重点/未知返回 404
        state["current"] = user_map["viewer"]
        for code in ("RAINSTORM", "TYPHOON", "SNOWSTORM", "THUNDERSTORM"):
            resp = client.get(f"/api/v1/hazards/{code}/cases")
            assert resp.status_code == 200, (code, resp.text)
            body = resp.json()
            assert body["hazard_type"] == code
            assert len(body["cases"]) >= 1
        assert client.get("/api/v1/hazards/HEATWAVE/cases").status_code == 404
        assert client.get("/api/v1/hazards/UNKNOWN/cases").status_code == 404

        payload = {
            "schema_version": 1,
            "hazard_type": "TYPHOON",
            "rows": [
                {"city": "海口", "valid_date": "2024-09-06", "indicator_value": 29.73},
            ],
        }
        # VIEWER 与纯 REVIEWER 均不得调用试算（403）
        for uname in ("viewer", "reviewer"):
            state["current"] = user_map[uname]
            denied = client.post("/api/v1/hazards/TYPHOON/trial?threshold_code=YELLOW", json=payload)
            assert denied.status_code == 403

        # ANALYST 合法试算只读隔离 + 审计
        state["current"] = user_map["analyst"]
        with SessionLocal() as db:
            before_w = db.scalar(select(func.count()).select_from(Warning))
            before_a = db.scalar(select(func.count()).select_from(HazardAssessment))

        ok = client.post("/api/v1/hazards/TYPHOON/trial?threshold_code=YELLOW", json=payload)
        assert ok.status_code == 200, ok.text
        assert ok.headers["cache-control"] == "no-store"
        assert ok.json()["rows"][0]["threshold_hit"] is True
        assert ok.json()["rows"][0]["risk_level"] == "YELLOW"

        # 异常校验 422 & 超大载荷 413
        bad = client.post(
            "/api/v1/hazards/TYPHOON/trial?threshold_code=YELLOW",
            json={"schema_version": 1, "hazard_type": "TYPHOON", "rows": [{"city": "海口", "valid_date": "2024-09-06", "indicator_value": 999}]},
        )
        assert bad.status_code == 422
        assert client.post(
            "/api/v1/hazards/TYPHOON/trial?threshold_code=YELLOW",
            content=b" " * (256 * 1024 + 1),
        ).status_code == 413

        with SessionLocal() as db:
            after_w = db.scalar(select(func.count()).select_from(Warning))
            after_a = db.scalar(select(func.count()).select_from(HazardAssessment))
            assert (after_w, after_a) == (before_w, before_a)
            audit_rows = db.scalars(select(AuditLog).where(AuditLog.action == "HAZARD_TRIAL")).all()
            assert len(audit_rows) == 1
            assert audit_rows[0].resource_id == "TYPHOON"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "hazard_code,threshold_code,high_value,low_value,expected_unit",
    [
        ("TYPHOON", "YELLOW", 29.73, 12.0, "m/s"),
        ("SNOWSTORM", "YELLOW", 14.14, 3.0, "cm"),
        ("THUNDERSTORM", "BLUE", 1620.0, 400.0, "J/kg"),
    ],
)
def test_three_new_key_hazards_full_closed_loop_and_rbac(
    hazard_code: str,
    threshold_code: str,
    high_value: float,
    low_value: float,
    expected_unit: str,
):
    from backend.app.models import AuditLog, Notification, ResponseTask

    app, client, SessionLocal, state, user_map = _build_sqlite_app_and_users()
    try:
        # 1. ANALYST 创建低于阈值评估 -> 建预警应返回 409 THRESHOLD_NOT_REACHED
        state["current"] = user_map["analyst"]
        low_assess = client.post(
            f"/api/v1/hazards/{hazard_code}/assessments",
            json={
                "city_name": "测试站点",
                "city_code": "EXT_TEST",
                "valid_date": "2024-09-06",
                "threshold_code": threshold_code,
                "indicator_value": low_value,
            },
        )
        assert low_assess.status_code == 200, low_assess.text
        assert low_assess.json()["risk_level"] is None

        not_reached = client.post(
            "/api/v1/warnings",
            json={
                "hazard_type": hazard_code,
                "hazard_assessment_id": low_assess.json()["id"],
                "title": f"{hazard_code}未达阈值测试",
                "area_text": "测试区域",
                "reasoning_text": "测试",
            },
        )
        assert not_reached.status_code == 409
        assert not_reached.json()["error"]["code"] == "THRESHOLD_NOT_REACHED"

        # 2. 创建达标研判快照 + 跨灾种防误绑校验（422 HAZARD_MISMATCH）
        high_assess = client.post(
            f"/api/v1/hazards/{hazard_code}/assessments",
            json={
                "city_name": "海口/哈尔滨/广州",
                "city_code": "EXT_CITY",
                "valid_date": "2024-09-06",
                "threshold_code": threshold_code,
                "indicator_value": high_value,
            },
        )
        assert high_assess.status_code == 200, high_assess.text
        assess_id = high_assess.json()["id"]
        assert high_assess.json()["indicator_unit"] == expected_unit

        mismatch_type = "SNOWSTORM" if hazard_code != "SNOWSTORM" else "TYPHOON"
        mismatch = client.post(
            "/api/v1/warnings",
            json={
                "hazard_type": mismatch_type,
                "hazard_assessment_id": assess_id,
                "title": "错误灾种绑定",
                "area_text": "测试区",
                "reasoning_text": "测试",
            },
        )
        assert mismatch.status_code == 422
        assert mismatch.json()["error"]["code"] == "HAZARD_MISMATCH"

        # 3. ANALYST 创建正式草稿
        draft = client.post(
            "/api/v1/warnings",
            json={
                "hazard_type": hazard_code,
                "hazard_assessment_id": assess_id,
                "title": f"{hazard_code}端到端闭环预警",
                "area_text": "重点演示城市",
                "reasoning_text": "达到教学预警阈值",
            },
        )
        assert draft.status_code == 200, draft.text
        public_id = draft.json()["public_id"]
        assert draft.json()["hazard_type"] == hazard_code
        assert draft.json()["indicator_unit"] == expected_unit

        # 4. VIEWER 不可见草稿（404），筛选列表为空
        state["current"] = user_map["viewer"]
        assert client.get(f"/api/v1/warnings/{public_id}").status_code == 404
        assert client.get(f"/api/v1/warnings?hazard_type={hazard_code}").json() == []

        # 5. ANALYST 提交审核，且无权自审或发布（403）
        state["current"] = user_map["analyst"]
        assert client.post(f"/api/v1/warnings/{public_id}/submit").status_code == 200
        assert client.post(
            f"/api/v1/warnings/{public_id}/review", json={"decision": "APPROVE", "comment": "x"}
        ).status_code == 403
        assert client.post(f"/api/v1/warnings/{public_id}/publish").status_code == 403

        # 验证自审拦截：临时给 analyst 加上 REVIEWER 角色
        analyst_dual = type(user_map["analyst"])(
            id=user_map["analyst"].id,
            username="analyst",
            roles=["ANALYST", "REVIEWER"],
            display_name="双角色分析员",
        )
        state["current"] = analyst_dual
        self_rev = client.post(
            f"/api/v1/warnings/{public_id}/review",
            json={"decision": "APPROVE", "comment": "自审测试"},
        )
        assert self_rev.status_code == 403
        assert self_rev.json()["error"]["code"] == "SELF_REVIEW_FORBIDDEN"

        # 6. REVIEWER 批准并发布
        state["current"] = user_map["reviewer"]
        assert client.post(
            f"/api/v1/warnings/{public_id}/review",
            json={"decision": "APPROVE", "comment": "研判成立"},
        ).status_code == 200
        pub = client.post(f"/api/v1/warnings/{public_id}/publish")
        assert pub.status_code == 200, pub.text
        assert pub.json()["status"] == "PUBLISHED"

        # 7. VIEWER 可见发布后详情与正确单位，且收到订阅通知
        state["current"] = user_map["viewer"]
        detail = client.get(f"/api/v1/warnings/{public_id}")
        assert detail.status_code == 200, detail.text
        assert detail.json()["indicator_unit"] == expected_unit
        assert detail.json()["assessment"]["id"] == assess_id
        assert len(client.get(f"/api/v1/warnings?hazard_type={hazard_code}").json()) == 1

        notifs = client.get("/api/v1/notifications").json()["items"]
        pub_notifs = [n for n in notifs if n["resource_id"] == public_id and n["kind"] == "WARNING_PUBLISHED"]
        assert len(pub_notifs) == 1
        assert expected_unit in pub_notifs[0]["body"]

        # 8. ANALYST 接单完成响应任务并提交反馈
        state["current"] = user_map["analyst"]
        with SessionLocal() as db:
            task = db.scalar(select(ResponseTask).where(ResponseTask.assignee_id == user_map["analyst"].id))
            assert task is not None
            task_id = task.id
        assert client.post(f"/api/v1/response-tasks/{task_id}/ack").status_code == 200
        assert client.post(f"/api/v1/response-tasks/{task_id}/complete", json={"note": "已现场处置"}).status_code == 200
        assert client.post(
            f"/api/v1/warnings/{public_id}/feedback",
            json={"response_status": "COMPLETED", "content": "部门已完成应急响应"},
        ).status_code == 200

        # 9. REVIEWER 撤回 -> VIEWER 再次不可见
        state["current"] = user_map["reviewer"]
        assert client.post(f"/api/v1/warnings/{public_id}/withdraw").status_code == 200

        state["current"] = user_map["viewer"]
        assert client.get(f"/api/v1/warnings/{public_id}").status_code == 404

        with SessionLocal() as db:
            actions = set(db.scalars(select(AuditLog.action)).all())
            for required_action in (
                "HAZARD_ASSESSMENT_CREATE",
                "WARNING_CREATE",
                "WARNING_SUBMIT",
                "WARNING_REVIEW",
                "WARNING_PUBLISH",
                "RESPONSE_TASK_CREATE",
                "RESPONSE_TASK_ACK",
                "RESPONSE_TASK_COMPLETE",
                "WARNING_FEEDBACK",
                "WARNING_WITHDRAW",
            ):
                assert required_action in actions, required_action
    finally:
        app.dependency_overrides.clear()


@pytest.mark.integration
@pytest.mark.parametrize("hazard_code", ["TYPHOON", "SNOWSTORM", "THUNDERSTORM"])
def test_live_db_key_hazard_end_to_end_and_rbac(
    hazard_code: str,
    login,
    created_warnings,
):
    analyst, analyst_csrf = login("analyst_demo")
    reviewer, reviewer_csrf = login("reviewer_demo")
    viewer, _ = login("viewer_demo")

    cases_resp = analyst.get(f"/api/v1/hazards/{hazard_code}/cases")
    assert cases_resp.status_code == 200, cases_resp.text
    cases = cases_resp.json()["cases"]
    triggered = next((c for c in cases if c.get("suggested_threshold_code")), cases[0])

    trial_payload = {
        "schema_version": 1,
        "hazard_type": hazard_code,
        "rows": [
            {
                "city": triggered["city_name"],
                "valid_date": triggered["valid_date"],
                "indicator_value": triggered["indicator_value"],
            }
        ],
    }
    thr_code = triggered.get("suggested_threshold_code") or "BLUE"
    trial_resp = analyst.post(
        f"/api/v1/hazards/{hazard_code}/trial?threshold_code={thr_code}",
        headers=csrf_headers(analyst_csrf),
        json=trial_payload,
    )
    assert trial_resp.status_code == 200, trial_resp.text
    assert trial_resp.json()["rows"][0]["threshold_hit"] is True

    assess_resp = analyst.post(
        f"/api/v1/hazards/{hazard_code}/assessments",
        headers=csrf_headers(analyst_csrf),
        json={"case_id": triggered["case_id"], "threshold_code": thr_code},
    )
    assert assess_resp.status_code == 200, assess_resp.text
    assess_id = assess_resp.json()["id"]

    create_resp = analyst.post(
        "/api/v1/warnings",
        headers=csrf_headers(analyst_csrf),
        json={
            "hazard_type": hazard_code,
            "hazard_assessment_id": assess_id,
            "title": f"{hazard_code}-{uuid4().hex[:6]}",
            "area_text": triggered["city_name"],
            "reasoning_text": f"历史实测/再分析案例：{triggered['case_id']}",
        },
    )
    assert create_resp.status_code == 200, create_resp.text
    public_id = create_resp.json()["public_id"]
    created_warnings.append(public_id)

    # VIEWER 看不到草稿
    assert viewer.get(f"/api/v1/warnings/{public_id}").status_code == 404


def test_basic_hazards_presets_predict_rbac_and_audit():
    from backend.app.models import AuditLog, HazardAssessment, Warning

    app, client, SessionLocal, state, user_map = _build_sqlite_app_and_users()
    try:
        # 1. VIEWER 可读取 4 个基本灾种预设，非基本/未知灾种返回 404
        state["current"] = user_map["viewer"]
        for code in ("DROUGHT", "HEATWAVE", "COLD_WAVE", "HAIL_WIND"):
            resp = client.get(f"/api/v1/hazards/{code}/presets")
            assert resp.status_code == 200, (code, resp.text)
            body = resp.json()
            assert body["hazard_type"] == code
            assert len(body["presets"]) == 3
        assert client.get("/api/v1/hazards/RAINSTORM/presets").status_code == 404
        assert client.get("/api/v1/hazards/TYPHOON/presets").status_code == 404
        assert client.get("/api/v1/hazards/UNKNOWN/presets").status_code == 404

        # 2. VIEWER 与纯 REVIEWER 无权调用在线预测（403）
        for uname in ("viewer", "reviewer"):
            state["current"] = user_map[uname]
            denied = client.post(
                "/api/v1/hazards/HEATWAVE/predict",
                json={"max_temp_c": 37.5},
            )
            assert denied.status_code == 403

        # 3. ANALYST & ADMIN 调用 4 基本灾种预测，验证只读隔离 + 审计
        with SessionLocal() as db:
            before_w = db.scalar(select(func.count()).select_from(Warning))
            before_a = db.scalar(select(func.count()).select_from(HazardAssessment))

        sample_calls = [
            ("DROUGHT", {"consecutive_dry_days": 20, "city_name": "郑州"}, "ORANGE"),
            ("HEATWAVE", {"max_temp_c": 40.0, "city_name": "重庆"}, "RED"),
            ("COLD_WAVE", {"temp_drop_48h_c": 8.0, "city_name": "济南"}, "BLUE"),
            ("HAIL_WIND", {"max_gust_ms": 20.8, "city_name": "南京"}, "YELLOW"),
        ]
        state["current"] = user_map["analyst"]
        for code, payload, expected_level in sample_calls:
            ok = client.post(f"/api/v1/hazards/{code}/predict", json=payload)
            assert ok.status_code == 200, (code, ok.text)
            assert ok.headers["cache-control"] == "no-store"
            data = ok.json()
            assert data["risk_level"] == expected_level
            assert "不替代" in data["boundary_note"]

        # ADMIN 也可调用，异常参数返回 422
        state["current"] = user_map["admin"]
        bad = client.post("/api/v1/hazards/HAIL_WIND/predict", json={"max_gust_ms": -2})
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "VALIDATION_ERROR"
        assert client.post("/api/v1/hazards/HEATWAVE/predict", json={}).status_code == 422
        assert client.post("/api/v1/hazards/RAINSTORM/predict", json={"max_temp_c": 35}).status_code == 404

        with SessionLocal() as db:
            after_w = db.scalar(select(func.count()).select_from(Warning))
            after_a = db.scalar(select(func.count()).select_from(HazardAssessment))
            assert (after_w, after_a) == (before_w, before_a)
            audit_rows = db.scalars(select(AuditLog).where(AuditLog.action == "HAZARD_PREDICT")).all()
            assert len(audit_rows) == 4
            assert {r.resource_id for r in audit_rows} == {"DROUGHT", "HEATWAVE", "COLD_WAVE", "HAIL_WIND"}

        # 4. GET /hazards/assessments/{id} 权限隔离与查询
        state["current"] = user_map["analyst"]
        assess = client.post(
            "/api/v1/hazards/TYPHOON/assessments",
            json={"city_name": "海口", "valid_date": "2024-09-06", "threshold_code": "YELLOW", "indicator_value": 29.73},
        )
        assert assess.status_code == 200
        aid = assess.json()["id"]

        for uname in ("analyst", "reviewer", "admin"):
            state["current"] = user_map[uname]
            r = client.get(f"/api/v1/hazards/assessments/{aid}")
            assert r.status_code == 200
            assert r.json()["id"] == aid
            assert r.json()["indicator_unit"] == "m/s"

        state["current"] = user_map["viewer"]
        assert client.get(f"/api/v1/hazards/assessments/{aid}").status_code == 403
        state["current"] = user_map["analyst"]
        assert client.get("/api/v1/hazards/assessments/999999").status_code == 404
    finally:
        app.dependency_overrides.clear()


@pytest.mark.integration
@pytest.mark.parametrize("hazard_code", ["DROUGHT", "HEATWAVE", "COLD_WAVE", "HAIL_WIND"])
def test_live_db_basic_hazard_predict_and_rbac(hazard_code: str, login):
    analyst, analyst_csrf = login("analyst_demo")
    viewer, viewer_csrf = login("viewer_demo")

    presets_resp = viewer.get(f"/api/v1/hazards/{hazard_code}/presets")
    assert presets_resp.status_code == 200, presets_resp.text
    presets = presets_resp.json()["presets"]
    assert len(presets) == 3

    high_inputs = presets[2]["inputs"]
    denied = viewer.post(
        f"/api/v1/hazards/{hazard_code}/predict",
        headers=csrf_headers(viewer_csrf),
        json=high_inputs,
    )
    assert denied.status_code == 403

    ok = analyst.post(
        f"/api/v1/hazards/{hazard_code}/predict",
        headers=csrf_headers(analyst_csrf),
        json=high_inputs,
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["risk_level"] is not None

    bad = analyst.post(
        f"/api/v1/hazards/{hazard_code}/predict",
        headers=csrf_headers(analyst_csrf),
        json={},
    )
    assert bad.status_code == 422

    assert analyst.post(
        f"/api/v1/warnings/{public_id}/submit", headers=csrf_headers(analyst_csrf)
    ).status_code == 200
    assert reviewer.post(
        f"/api/v1/warnings/{public_id}/review",
        headers=csrf_headers(reviewer_csrf),
        json={"decision": "APPROVE", "comment": "同意发布"},
    ).status_code == 200
    assert reviewer.post(
        f"/api/v1/warnings/{public_id}/publish", headers=csrf_headers(reviewer_csrf)
    ).status_code == 200

    assert viewer.get(f"/api/v1/warnings/{public_id}").status_code == 200
    assert analyst.post(
        f"/api/v1/warnings/{public_id}/feedback",
        headers=csrf_headers(analyst_csrf),
        json={"response_status": "RECEIVED", "content": "已确认多灾种联动通知"},
    ).status_code == 200
    assert reviewer.post(
        f"/api/v1/warnings/{public_id}/withdraw", headers=csrf_headers(reviewer_csrf)
    ).status_code == 200
    assert viewer.get(f"/api/v1/warnings/{public_id}").status_code == 404


def test_basic_hazards_presets_predict_rbac_and_audit():
    from backend.app.models import AuditLog, HazardAssessment, Warning

    app, client, SessionLocal, state, user_map = _build_sqlite_app_and_users()
    try:
        # 1. VIEWER 可读取 4 个基本灾种预设，非基本/未知灾种返回 404
        state["current"] = user_map["viewer"]
        for code in ("DROUGHT", "HEATWAVE", "COLD_WAVE", "HAIL_WIND"):
            resp = client.get(f"/api/v1/hazards/{code}/presets")
            assert resp.status_code == 200, (code, resp.text)
            body = resp.json()
            assert body["hazard_type"] == code
            assert len(body["presets"]) == 3
        assert client.get("/api/v1/hazards/RAINSTORM/presets").status_code == 404
        assert client.get("/api/v1/hazards/TYPHOON/presets").status_code == 404
        assert client.get("/api/v1/hazards/UNKNOWN/presets").status_code == 404

        # 2. VIEWER 与纯 REVIEWER 无权调用在线预测（403）
        for uname in ("viewer", "reviewer"):
            state["current"] = user_map[uname]
            denied = client.post(
                "/api/v1/hazards/HEATWAVE/predict",
                json={"max_temp_c": 37.5},
            )
            assert denied.status_code == 403

        # 3. ANALYST & ADMIN 调用 4 基本灾种预测，验证只读隔离 + 审计
        with SessionLocal() as db:
            before_w = db.scalar(select(func.count()).select_from(Warning))
            before_a = db.scalar(select(func.count()).select_from(HazardAssessment))

        sample_calls = [
            ("DROUGHT", {"consecutive_dry_days": 20, "city_name": "郑州"}, "ORANGE"),
            ("HEATWAVE", {"max_temp_c": 40.0, "city_name": "重庆"}, "RED"),
            ("COLD_WAVE", {"temp_drop_48h_c": 8.0, "city_name": "济南"}, "BLUE"),
            ("HAIL_WIND", {"max_gust_ms": 20.8, "city_name": "南京"}, "YELLOW"),
        ]
        state["current"] = user_map["analyst"]
        for code, payload, expected_level in sample_calls:
            ok = client.post(f"/api/v1/hazards/{code}/predict", json=payload)
            assert ok.status_code == 200, (code, ok.text)
            assert ok.headers["cache-control"] == "no-store"
            data = ok.json()
            assert data["risk_level"] == expected_level
            assert "不替代" in data["boundary_note"]

        # ADMIN 也可调用，异常参数返回 422
        state["current"] = user_map["admin"]
        bad = client.post("/api/v1/hazards/HAIL_WIND/predict", json={"max_gust_ms": -2})
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "VALIDATION_ERROR"
        assert client.post("/api/v1/hazards/HEATWAVE/predict", json={}).status_code == 422
        assert client.post("/api/v1/hazards/RAINSTORM/predict", json={"max_temp_c": 35}).status_code == 404

        with SessionLocal() as db:
            after_w = db.scalar(select(func.count()).select_from(Warning))
            after_a = db.scalar(select(func.count()).select_from(HazardAssessment))
            assert (after_w, after_a) == (before_w, before_a)
            audit_rows = db.scalars(select(AuditLog).where(AuditLog.action == "HAZARD_PREDICT")).all()
            assert len(audit_rows) == 4
            assert {r.resource_id for r in audit_rows} == {"DROUGHT", "HEATWAVE", "COLD_WAVE", "HAIL_WIND"}

        # 4. GET /hazards/assessments/{id} 权限隔离与查询
        state["current"] = user_map["analyst"]
        assess = client.post(
            "/api/v1/hazards/TYPHOON/assessments",
            json={"city_name": "海口", "valid_date": "2024-09-06", "threshold_code": "YELLOW", "indicator_value": 29.73},
        )
        assert assess.status_code == 200
        aid = assess.json()["id"]

        for uname in ("analyst", "reviewer", "admin"):
            state["current"] = user_map[uname]
            r = client.get(f"/api/v1/hazards/assessments/{aid}")
            assert r.status_code == 200
            assert r.json()["id"] == aid
            assert r.json()["indicator_unit"] == "m/s"

        state["current"] = user_map["viewer"]
        assert client.get(f"/api/v1/hazards/assessments/{aid}").status_code == 403
        state["current"] = user_map["analyst"]
        assert client.get("/api/v1/hazards/assessments/999999").status_code == 404
    finally:
        app.dependency_overrides.clear()


@pytest.mark.integration
@pytest.mark.parametrize("hazard_code", ["DROUGHT", "HEATWAVE", "COLD_WAVE", "HAIL_WIND"])
def test_live_db_basic_hazard_predict_and_rbac(hazard_code: str, login):
    analyst, analyst_csrf = login("analyst_demo")
    viewer, viewer_csrf = login("viewer_demo")

    presets_resp = viewer.get(f"/api/v1/hazards/{hazard_code}/presets")
    assert presets_resp.status_code == 200, presets_resp.text
    presets = presets_resp.json()["presets"]
    assert len(presets) == 3

    high_inputs = presets[2]["inputs"]
    denied = viewer.post(
        f"/api/v1/hazards/{hazard_code}/predict",
        headers=csrf_headers(viewer_csrf),
        json=high_inputs,
    )
    assert denied.status_code == 403

    ok = analyst.post(
        f"/api/v1/hazards/{hazard_code}/predict",
        headers=csrf_headers(analyst_csrf),
        json=high_inputs,
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["risk_level"] is not None

    bad = analyst.post(
        f"/api/v1/hazards/{hazard_code}/predict",
        headers=csrf_headers(analyst_csrf),
        json={},
    )
    assert bad.status_code == 422
