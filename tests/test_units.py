import json
from pathlib import Path

from backend.app.cities import CITIES, DEFAULT_MODELS
from backend.app.deps import CurrentUser
from backend.app.models import WarningSubscription
from backend.app.services.subscriptions import matches
from backend.app.services.warnings import is_viewer_only
from backend.app.security import hash_password, new_public_id, verify_password
from backend.app.services.metrics import get_experiment, list_experiments

ROOT = Path(__file__).resolve().parent.parent


def test_password_roundtrip():
    hashed = hash_password("correct-horse-battery-staple")
    assert hashed != "correct-horse-battery-staple"
    assert verify_password("correct-horse-battery-staple", hashed)
    assert not verify_password("wrong", hashed)


def test_public_id_is_unguessable_length():
    ids = {new_public_id() for _ in range(100)}
    assert all(len(i) == 26 for i in ids)
    assert len(ids) == 100


def test_nine_cities_and_four_models():
    assert len(CITIES) == 10
    assert next(iter(CITIES)) == "NANJING"
    assert len(DEFAULT_MODELS) == 4


def test_frozen_metrics_main_result():
    detail = get_experiment("10mm")
    assert detail is not None
    assert detail.n == 2403
    assert detail.positives == 406
    assert detail.baseline.f1 == 0.7462
    assert detail.fusion.f1 == 0.79
    assert detail.delta_f1 == 4.38
    assert detail.bootstrap_interval == [1.57, 7.29]


def test_experiment_list_has_10_and_25():
    versions = {e.version for e in list_experiments()}
    assert {"10mm", "25mm"}.issubset(versions)


def test_offline_sample_structure():
    data = json.loads((ROOT / "data/sample/replay_sample.json").read_text(encoding="utf-8"))
    assert data["days"], "sample must not be empty"
    for day in data["days"]:
        assert day["city_code"] in CITIES
        assert day["valid_date"]
        assert set(day["models"]).issubset(set(DEFAULT_MODELS))
        assert day["proxy_label_mm"] is not None
    assert any(d["proxy_label_mm"] >= 25 for d in data["days"])
    assert any(d["proxy_label_mm"] < 10 for d in data["days"])


def test_viewer_only():
    assert is_viewer_only(CurrentUser(1, "v", ["VIEWER"]))
    assert is_viewer_only(CurrentUser(6, "norole", []))
    assert is_viewer_only(CurrentUser(7, "guest", ["GUEST"]))
    assert not is_viewer_only(CurrentUser(2, "a", ["ANALYST"]))
    assert not is_viewer_only(CurrentUser(3, "va", ["VIEWER", "ANALYST"]))
    assert not is_viewer_only(CurrentUser(4, "admin", ["ADMIN"]))
    assert not is_viewer_only(CurrentUser(5, "r", ["REVIEWER"]))


def test_login_request_rejects_oversized_credentials():
    import pytest
    from pydantic import ValidationError

    from backend.app.schemas import LoginRequest

    assert LoginRequest(username="", password="").username == ""
    assert LoginRequest(username="a" * 64, password="p" * 128).password == "p" * 128
    with pytest.raises(ValidationError):
        LoginRequest(username="a" * 65, password="secret")
    with pytest.raises(ValidationError):
        LoginRequest(username="admin_demo", password="p" * 129)


def test_subscription_matching():
    def sub(hazard_type, city_code):
        return WarningSubscription(hazard_type=hazard_type, city_code=city_code)

    # 两个维度各自「不限」或精确相等才投递
    assert matches(sub("*", ""), "RAINSTORM", "CHANGSHA")
    assert matches(sub("RAINSTORM", ""), "RAINSTORM", "CHANGSHA")
    assert matches(sub("*", "CHANGSHA"), "RAINSTORM", "CHANGSHA")
    assert matches(sub("RAINSTORM", "CHANGSHA"), "RAINSTORM", "CHANGSHA")
    assert not matches(sub("TYPHOON", ""), "RAINSTORM", "CHANGSHA")
    assert not matches(sub("RAINSTORM", "WUHAN"), "RAINSTORM", "CHANGSHA")
    assert not matches(sub("TYPHOON", "WUHAN"), "RAINSTORM", "CHANGSHA")


def test_seed_module_imports_and_builds_its_tables():
    """seed 是 compose 里的必经服务：导入期就崩会让新部署的 API 永远起不来。

    测试套件其余部分都不导入 seed，所以「模块级 NameError」这类问题
    只会在真正部署时才暴露——这里补一个最便宜的看门狗。
    """
    import importlib
    from decimal import Decimal

    seed = importlib.import_module("backend.app.seed")

    assert [row[0] for row in seed.THRESHOLDS] == ["MODERATE", "HEAVY", "STORM"]
    assert all(isinstance(row[1], Decimal) for row in seed.THRESHOLDS)
    assert set(seed.ROLES) == {"ADMIN", "ANALYST", "REVIEWER", "VIEWER"}


def test_csrf_comparison_survives_non_ascii():
    """compare_digest 对含非 ASCII 的 str 会抛 TypeError，必须按字节比较。"""
    from backend.app.main import csrf_matches

    assert csrf_matches("abc123", "abc123")
    assert not csrf_matches("abc123", "abc124")
    assert not csrf_matches(None, "abc123")
    assert not csrf_matches("abc123", None)
    assert not csrf_matches("café", "abc123")


def test_reasoning_text_checks_utf8_bytes_not_characters():
    """TEXT 列按字节计：20,000 个 4 字节字符仍会超过 65,535 字节。"""
    from datetime import date

    import pytest
    from pydantic import ValidationError

    from backend.app.schemas import WarningCreate, WarningUpdate

    base = dict(city_code="WUHAN", valid_date=date(2024, 1, 1), threshold_code="HEAVY", title="t", area_text="a")
    with pytest.raises(ValidationError):
        WarningCreate(**base, reasoning_text="😀" * 20000)
    with pytest.raises(ValidationError):
        WarningUpdate(reasoning_text="😀" * 20000)
    # 中文按 3 字节计，20,000 字符 = 60,000 字节，仍在 TEXT 容量内
    assert WarningCreate(**base, reasoning_text="雨" * 20000).reasoning_text


def test_read_session_rejects_non_dict_and_session_expired_handles_tz(monkeypatch):
    from datetime import datetime, timezone

    from backend.app import session as sess

    class FakeRedis:
        def __init__(self, payload):
            self.payload = payload

        def get(self, _key):
            return self.payload

    monkeypatch.setattr(sess, "get_redis", lambda: FakeRedis("123"))
    assert sess.read_session("sid") is None
    monkeypatch.setattr(sess, "get_redis", lambda: FakeRedis('["a"]'))
    assert sess.read_session("sid") is None

    assert sess.session_expired({"created_at": "2020-01-01T00:00:00+00:00"}) is True
    recent_aware = datetime.now(timezone.utc).isoformat()
    assert sess.session_expired({"created_at": recent_aware}) is False


def test_client_ip_rejects_malformed_proxy_header(monkeypatch):
    from types import SimpleNamespace

    from backend.app import deps

    monkeypatch.setattr(deps, "get_settings", lambda: SimpleNamespace(trust_proxy_headers=True))

    def make_req(header_val, host="10.0.0.1"):
        return SimpleNamespace(
            headers={"x-real-ip": header_val} if header_val is not None else {},
            client=SimpleNamespace(host=host),
        )

    assert deps.client_ip(make_req("203.0.113.5")) == "203.0.113.5"
    assert deps.client_ip(make_req("1.2.3.4, 5.6.7.8")) == "10.0.0.1"
    assert deps.client_ip(make_req("1" * 60)) == "10.0.0.1"


def test_audit_truncates_oversized_fields_and_sorts_roles():
    from backend.app.deps import CurrentUser
    from backend.app.services.audit import AuditContext

    added = []

    class FakeDB:
        def add(self, obj):
            added.append(obj)

    ctx = AuditContext(
        db=FakeDB(),
        actor=CurrentUser(1, "u", ["VIEWER", "ADMIN"]),
        request_id="r" * 60,
        ip_address="9" * 80,
    )
    ctx.record(
        "ACT_" * 30,
        resource_type="RES_" * 30,
        resource_id="ID_" * 40,
        result="RESULT_" * 10,
        reason="why_" * 200,
    )
    row = added[0]
    assert row.actor_role == "ADMIN,VIEWER"
    assert len(row.actor_role) <= 32
    assert len(row.action) <= 64
    assert len(row.resource_type) <= 64
    assert len(row.resource_id) <= 64
    assert len(row.result) <= 16
    assert len(row.reason) <= 500
    assert len(row.request_id) <= 36
    assert len(row.ip_address) <= 45


def test_import_sample_handles_missing_file_gracefully(tmp_path):
    from backend.app.services import ingest

    missing = tmp_path / "does_not_exist.json"
    result = ingest.import_sample(session=None, path=missing, forecast_source_id=1, era5_source_id=2)
    assert result["imported"] is False
    assert result.get("unusable") is True
    assert result["forecast"] == 0


def test_seed_sync_passwords_clears_lockout_and_main_orders_users_before_sample(monkeypatch):
    import sys
    from datetime import datetime, timedelta
    from pathlib import Path
    from types import SimpleNamespace

    from backend.app import seed

    existing_user = SimpleNamespace(
        id=99,
        username="admin",
        password_hash="old",
        is_active=False,
        failed_login_count=5,
        locked_until=datetime.utcnow() + timedelta(minutes=10),
    )

    class FakeSession:
        def __init__(self):
            self.committed = False

        def scalar(self, stmt):
            sql = str(stmt)
            if "roles" in sql and "users" not in sql:
                return SimpleNamespace(id=1, code="ADMIN")
            if existing_user.username in repr(stmt.compile().params):
                return existing_user
            return None

        def add(self, _obj):
            pass

        def flush(self):
            pass

        def execute(self, _stmt):
            pass

        def commit(self):
            self.committed = True

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "NewAdminPass!123")
    monkeypatch.delenv("DEMO_ANALYST_PASSWORD", raising=False)
    monkeypatch.delenv("DEMO_REVIEWER_PASSWORD", raising=False)
    monkeypatch.delenv("DEMO_VIEWER_PASSWORD", raising=False)
    seed.seed_users(FakeSession(), sync_passwords=True)
    assert existing_user.is_active is True
    assert existing_user.failed_login_count == 0
    assert existing_user.locked_until is None

    order = []
    monkeypatch.setattr(seed, "SessionLocal", lambda: FakeSession())
    monkeypatch.setattr(seed, "seed_reference_data", lambda _s: order.append("ref"))
    monkeypatch.setattr(seed, "seed_users", lambda _s, sync_passwords=False: order.append("users"))
    monkeypatch.setattr(seed, "import_sample", lambda _s, _p: order.append("sample"))
    monkeypatch.setattr(sys, "argv", ["seed.py", "--sample", str(Path("data/sample/replay_sample.json"))])
    seed.main()
    assert order == ["ref", "users", "sample"]


def test_review_and_feedback_schemas_enforce_literal_and_optional_comment():
    import pytest
    from pydantic import ValidationError

    from backend.app.schemas import FeedbackRequest, ReviewRequest

    req = ReviewRequest(decision="APPROVE")
    assert req.comment == ""

    with pytest.raises(ValidationError):
        ReviewRequest(decision="INVALID", comment="x")

    with pytest.raises(ValidationError):
        FeedbackRequest(response_status="BAD", content="x")


def test_config_rejects_samesite_none_without_cookie_secure():
    import pytest

    from backend.app.config import Settings

    s = Settings(app_env="development", cookie_samesite="none", cookie_secure=False)
    with pytest.raises(ValueError):
        s.validate_for_serving()


def test_scheduler_logs_exception_before_rollback(monkeypatch):
    from datetime import datetime

    from backend.app import scheduler

    events = []

    class FakeDB:
        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

    monkeypatch.setattr(scheduler, "backfill_published", lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("boom")))
    monkeypatch.setattr(scheduler, "escalate_overdue", lambda *_a, **_kw: 0)
    monkeypatch.setattr(scheduler.logger, "exception", lambda *_a, **_kw: events.append("log"))

    res = scheduler.run_scan(FakeDB(), now=datetime(2024, 3, 27, 0, 0), hours=24)
    assert res.failed == ("backfill",)
    assert events[:2] == ["log", "rollback"]


def test_to_detail_out_orders_models_and_warning_service_edge_guards():
    from datetime import date, datetime
    from decimal import Decimal
    from types import SimpleNamespace

    import pytest
    from fastapi import HTTPException

    from backend.app.deps import CurrentUser
    from backend.app.schemas import WarningUpdate
    from backend.app.services import warnings as svc

    wr = SimpleNamespace(
        city_code="CHANGSHA",
        valid_date=date(2024, 3, 27),
        risk_level="YELLOW",
        fused_mm=Decimal("25.0"),
        baseline_mm=Decimal("20.0"),
        proxy_label_mm=Decimal("22.0"),
        fusion_run_id=7,
    )
    w = SimpleNamespace(
        public_id="p1",
        hazard_type="RAINSTORM",
        status="DRAFT",
        title="t",
        area_text="a",
        impact_text=None,
        reasoning_text="r",
        version_no=1,
        created_by=1,
        submitted_at=None,
        approved_at=None,
        published_at=None,
        withdrawn_at=None,
        warning_result=wr,
    )
    reversed_inputs = [
        SimpleNamespace(model_code="gem_global", value_mm=Decimal("4.0"), forecast_record_id=4),
        SimpleNamespace(model_code="icon_global", value_mm=Decimal("3.0"), forecast_record_id=3),
        SimpleNamespace(model_code="gfs_global", value_mm=Decimal("2.0"), forecast_record_id=2),
        SimpleNamespace(model_code="ecmwf_ifs025", value_mm=Decimal("1.0"), forecast_record_id=1),
    ]

    class FakeDetailDB:
        def scalars(self, _stmt):
            return SimpleNamespace(all=lambda: reversed_inputs)

        def scalar(self, _stmt):
            return "v1"

    detail = svc.to_detail_out(FakeDetailDB(), w, {1: "analyst"})
    assert [m.model for m in detail.models] == ["ECMWF", "GFS", "ICON", "GEM"]

    recorded = []

    class FakeAudit:
        def record(self, *args, **kwargs):
            recorded.append((args, kwargs))

    class FakeEmptyDB:
        def scalar(self, _stmt):
            return w

        def flush(self):
            pass

    actor = CurrentUser(id=1, username="analyst", roles=["ANALYST"])
    svc.update_warning(FakeEmptyDB(), "p1", WarningUpdate(), actor, FakeAudit())
    assert recorded == []

    w.status = svc.PENDING_REVIEW
    reviewer = CurrentUser(id=2, username="reviewer", roles=["REVIEWER"])
    with pytest.raises(HTTPException) as exc_info:
        svc.review_warning(FakeEmptyDB(), "p1", "BAD_DECISION", "c", reviewer, FakeAudit())
    assert exc_info.value.status_code == 422


def test_lock_admin_raises_503_when_admin_role_missing():
    from types import SimpleNamespace

    import pytest
    from fastapi import HTTPException

    from backend.app.deps import CurrentUser
    from backend.app.routers import users as users_router

    class MissingAdminDB:
        def scalar(self, _stmt):
            return None

    with pytest.raises(HTTPException) as exc_info:
        users_router._lock_admin(MissingAdminDB(), CurrentUser(1, "admin", ["ADMIN"]), SimpleNamespace())
    assert exc_info.value.status_code == 503


def test_user_model_and_0006_migration_define_idx_users_active():
    import importlib

    from backend.app.models import User

    indexes = {idx.name: [col.name for col in idx.columns] for idx in User.__table__.indexes}
    assert indexes.get("idx_users_active") == ["is_active"]

    mig = importlib.import_module("backend.migrations.versions.0006_idx_users_active")
    assert mig.revision == "0006_idx_users_active"
    assert mig.down_revision == "0005_subscriptions_notifications"


def test_audit_context_explicit_none_does_not_fallback_to_actor_roles():
    from backend.app.deps import CurrentUser
    from backend.app.services.audit import AuditContext

    added = []

    class FakeDB:
        def add(self, obj):
            added.append(obj)

    ctx = AuditContext(
        db=FakeDB(),
        actor=CurrentUser(1, "admin", ["ADMIN", "VIEWER"]),
        request_id="req-12345678",
        ip_address="127.0.0.1",
    )
    ctx.record("TEST_EXPLICIT_NONE", resource_type="USER", actor_role=None)
    ctx.record("TEST_OMITTED_ROLE", resource_type="USER")

    assert added[0].actor_role is None
    assert added[1].actor_role == "ADMIN,VIEWER"


def test_lock_admin_denied_logs_live_roles_not_stale_snapshot():
    from types import SimpleNamespace

    import pytest
    from fastapi import HTTPException

    from backend.app.deps import CurrentUser
    from backend.app.models import AuditLog
    from backend.app.routers import users as users_router

    added = []

    class RevokedAdminDB:
        def __init__(self):
            self.scalar_calls = 0

        def scalar(self, _stmt):
            self.scalar_calls += 1
            if self.scalar_calls == 1:
                return SimpleNamespace(id=1, code="ADMIN")
            return None  # membership removed concurrently

        def execute(self, _stmt):
            return SimpleNamespace(scalar_one_or_none=lambda: True)

        def scalars(self, stmt):
            sql = str(stmt)
            if "user_roles" in sql:
                return SimpleNamespace(all=lambda: [2])
            return SimpleNamespace(all=lambda: ["VIEWER"])

        def add(self, obj):
            added.append(obj)

        def commit(self):
            pass

    req = SimpleNamespace(headers={}, client=SimpleNamespace(host="127.0.0.1"), state=SimpleNamespace(request_id="req-12345678"))
    with pytest.raises(HTTPException) as exc_info:
        users_router._lock_admin(RevokedAdminDB(), CurrentUser(1, "admin", ["ADMIN", "VIEWER"]), req)
    assert exc_info.value.status_code == 403
    audit_rows = [row for row in added if isinstance(row, AuditLog)]
    assert len(audit_rows) == 1
    assert audit_rows[0].actor_role == "VIEWER"
    assert "ADMIN" not in (audit_rows[0].actor_role or "")


def test_login_slot_lua_uses_sliding_ttl_and_release_swallows_redis_error(monkeypatch):
    from redis.exceptions import RedisError

    from backend.app.routers import auth

    assert "redis.call('EXPIRE', KEYS[1], tonumber(ARGV[2]), 'NX')" in auth._ACQUIRE_IP_SLOT_LUA
    assert "redis.call('EXPIRE', KEYS[2], tonumber(ARGV[3]))" in auth._ACQUIRE_IP_SLOT_LUA
    assert "redis.call('EXPIRE', KEYS[2], tonumber(ARGV[3]), 'NX')" not in auth._ACQUIRE_IP_SLOT_LUA

    class BrokenRedis:
        def eval(self, *_args, **_kwargs):
            raise RedisError("redis down")

    monkeypatch.setattr(auth, "get_redis", lambda: BrokenRedis())
    auth._release_ip_slot("203.0.113.10")


def test_login_redis_failure_does_not_commit_and_commit_failure_rolls_back_session(monkeypatch):
    from types import SimpleNamespace

    import pytest
    from fastapi import Response
    from redis.exceptions import RedisError

    from backend.app.routers import auth
    from backend.app.schemas import LoginRequest

    def make_db(*, commit_error=None):
        user = SimpleNamespace(
            id=7,
            username="alice",
            display_name="Alice",
            password_hash="hashed",
            failed_login_count=2,
            locked_until=None,
            is_active=True,
            roles=[SimpleNamespace(code="ADMIN")],  # 刻意制造过时快照，验证不会误用它
        )
        state = {"committed": 0, "added": []}

        class FakeDB:
            def scalar(self, _stmt):
                return user

            def execute(self, _stmt):
                return SimpleNamespace(one=lambda: (None, True))

            def scalars(self, stmt):
                sql = str(stmt)
                if "user_roles" in sql:
                    return SimpleNamespace(all=lambda: [3])
                return SimpleNamespace(all=lambda: ["VIEWER"])

            def add(self, obj):
                state["added"].append(obj)

            def commit(self):
                events.append("db_commit")
                if commit_error is not None:
                    raise commit_error
                state["committed"] += 1

        return FakeDB(), state

    req = SimpleNamespace(
        headers={"x-request-id": "req-12345678"},
        client=SimpleNamespace(host="10.0.0.5"),
        cookies={"session_id": "old-sid"},
        state=SimpleNamespace(),
    )
    monkeypatch.setattr(auth, "_acquire_ip_slot", lambda _ip: True)
    monkeypatch.setattr(auth, "_release_ip_slot", lambda _ip: None)
    monkeypatch.setattr(auth, "verify_password", lambda _p, _h: True)
    monkeypatch.setattr(auth, "get_session_id", lambda _r: "old-sid")
    monkeypatch.setattr(auth, "new_session_id", lambda: "new-sid")
    monkeypatch.setattr(auth, "new_csrf_token", lambda: "new-csrf")

    # (a) create_session 抛 RedisError -> 不应 commit，也不应删除 old-sid
    events = []
    deleted = []
    monkeypatch.setattr(auth, "create_session", lambda *_a, **_kw: (_ for _ in ()).throw(RedisError("redis down")))
    monkeypatch.setattr(auth, "delete_session", lambda sid: deleted.append(sid))
    db_a, state_a = make_db()
    with pytest.raises(RedisError):
        auth.login(LoginRequest(username="alice", password="pw"), req, Response(), db_a)
    assert state_a["committed"] == 0
    assert deleted == []

    # (b) db.commit 抛 RuntimeError -> 回滚删除 new-sid，且不删 old-sid
    events = []
    deleted = []
    monkeypatch.setattr(auth, "create_session", lambda *_a, **_kw: events.append("create_session"))
    db_b, state_b = make_db(commit_error=RuntimeError("db fail"))
    with pytest.raises(RuntimeError):
        auth.login(LoginRequest(username="alice", password="pw"), req, Response(), db_b)
    assert events == ["create_session", "db_commit"]
    assert deleted == ["new-sid"]
    assert state_b["committed"] == 0

    # (c) 正常成功 -> 先 create_session 再 db.commit，提交后删 old-sid，返回实时角色 VIEWER
    events = []
    deleted = []
    captured_roles = []
    monkeypatch.setattr(
        auth,
        "create_session",
        lambda _sid, _uid, roles, _csrf: (events.append("create_session"), captured_roles.append(roles)),
    )
    db_c, state_c = make_db()
    res = auth.login(LoginRequest(username="alice", password="pw"), req, Response(), db_c)
    assert events == ["create_session", "db_commit"]
    assert deleted == ["old-sid"]
    assert state_c["committed"] == 1
    assert captured_roles == [["VIEWER"]]
    assert res.user.roles == ["VIEWER"]


def test_monitor_status_aligns_counts_and_requires_all_cities():
    from datetime import date, datetime
    from decimal import Decimal

    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    from backend.app.cities import CITIES, DEFAULT_MODELS, LEAD_HOURS
    from backend.app.models import Dataset, ForecastRecord, ObservationRecord
    from backend.app.routers.monitor import monitor_status

    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE data_sources (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT, name TEXT, "
            "data_type TEXT, endpoint TEXT, license_note TEXT, is_active INTEGER, created_at DATETIME)"
        ))
        conn.execute(text(
            "CREATE TABLE datasets (id INTEGER PRIMARY KEY AUTOINCREMENT, source_id INTEGER, "
            "dataset_type TEXT, version TEXT, period_start DATE, period_end DATE, row_count INTEGER, "
            "quality_status TEXT, imported_at DATETIME, checksum TEXT)"
        ))
        conn.execute(text(
            "CREATE TABLE forecast_records (id INTEGER PRIMARY KEY AUTOINCREMENT, dataset_id INTEGER, "
            "city_code TEXT, model_code TEXT, valid_at DATETIME, lead_hours INTEGER, "
            "precipitation_mm NUMERIC, is_complete INTEGER, created_at DATETIME)"
        ))
        conn.execute(text(
            "CREATE TABLE observation_records (id INTEGER PRIMARY KEY AUTOINCREMENT, dataset_id INTEGER, "
            "city_code TEXT, station_code TEXT, observation_type TEXT, observed_date DATE, "
            "precipitation_mm NUMERIC, quality_flag TEXT, created_at DATETIME)"
        ))

    day1 = datetime(2024, 3, 27)
    day2 = datetime(2024, 3, 28)

    with Session(engine) as db:
        fc_ds = Dataset(
            id=1, source_id=1, dataset_type="FORECAST", version="v1",
            period_start=date(2024, 3, 27), period_end=date(2024, 3, 28),
            row_count=7, quality_status="VERIFIED",
        )
        obs_ds = Dataset(
            id=2, source_id=2, dataset_type="ERA5_LABEL", version="v1",
            period_start=date(2024, 3, 27), period_end=date(2024, 3, 28),
            row_count=2, quality_status="VERIFIED",
        )
        db.add_all([fc_ds, obs_ds])

        # 仅 1 个城市的 4 个完整模式（2024-03-27）
        for m in DEFAULT_MODELS:
            db.add(ForecastRecord(
                dataset_id=1, city_code="CHANGSHA", model_code=m,
                valid_at=day1, lead_hours=LEAD_HOURS, precipitation_mm=Decimal("20.0"), is_complete=True,
            ))
        # 3 条应被排除在 records 统计之外的无效预报行（更晚日期 / NULL / is_complete=False）
        db.add(ForecastRecord(
            dataset_id=1, city_code="CHANGSHA", model_code="ecmwf_ifs025",
            valid_at=day2, lead_hours=LEAD_HOURS + 24, precipitation_mm=Decimal("10.0"), is_complete=True,
        ))
        db.add(ForecastRecord(
            dataset_id=1, city_code="CHANGSHA", model_code="gfs_global",
            valid_at=day2, lead_hours=LEAD_HOURS, precipitation_mm=None, is_complete=True,
        ))
        db.add(ForecastRecord(
            dataset_id=1, city_code="CHANGSHA", model_code="icon_global",
            valid_at=day2, lead_hours=LEAD_HOURS, precipitation_mm=Decimal("10.0"), is_complete=False,
        ))
        # 1 条有效观测（03-27），1 条 precipitation_mm=None 的无效观测（03-28）
        db.add(ObservationRecord(
            dataset_id=2, city_code="CHANGSHA", observation_type="ERA5_PROXY",
            observed_date=date(2024, 3, 27), precipitation_mm=Decimal("18.5"),
        ))
        db.add(ObservationRecord(
            dataset_id=2, city_code="CHANGSHA", observation_type="ERA5_PROXY",
            observed_date=date(2024, 3, 28), precipitation_mm=None,
        ))
        db.commit()

        partial_status = monitor_status(db=db, _=None)
        assert partial_status["records"]["forecast"] == 4
        assert partial_status["records"]["observation"] == 1
        assert partial_status["records"]["latest_forecast_valid_at"] == day1.isoformat()
        assert partial_status["records"]["latest_observed_date"] == "2024-03-27"
        assert partial_status["coverage"]["completeness"] == "PARTIAL"

        # 补齐其余 8 个城市的 4 模式完整预报 -> COMPLETE
        for city in CITIES:
            if city == "CHANGSHA":
                continue
            for m in DEFAULT_MODELS:
                db.add(ForecastRecord(
                    dataset_id=1, city_code=city, model_code=m,
                    valid_at=day1, lead_hours=LEAD_HOURS, precipitation_mm=Decimal("15.0"), is_complete=True,
                ))
        db.commit()

        full_status = monitor_status(db=db, _=None)
        assert full_status["records"]["forecast"] == len(CITIES) * len(DEFAULT_MODELS)
        assert full_status["coverage"]["completeness"] == "COMPLETE"


def test_metrics_loads_pooled_json_regardless_of_cwd(monkeypatch, tmp_path):
    from backend.app.services import metrics

    monkeypatch.setattr(metrics, "_cache_data", None)
    monkeypatch.setattr(metrics, "_cache_mtime", None)
    monkeypatch.chdir(tmp_path)

    assert metrics.POOLED_PATH.is_absolute()
    versions = {item.version for item in metrics.list_experiments()}
    assert {"10mm", "25mm"}.issubset(versions)


def test_invalid_decision_code_is_registered_in_error_messages():
    from backend.app.errors import MESSAGES, code_for

    assert "INVALID_DECISION" in MESSAGES
    assert code_for(422, "INVALID_DECISION") == "INVALID_DECISION"


def test_unhandled_error_handler_adds_cors_headers_for_allowed_origin(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    from backend.app import main

    monkeypatch.setattr(main.settings, "cors_origins", "http://localhost:5173")

    allowed_req = SimpleNamespace(
        state=SimpleNamespace(request_id="req-12345678"),
        url=SimpleNamespace(path="/api/v1/warnings"),
        headers={"origin": "http://localhost:5173"},
    )
    res_allowed = asyncio.run(main.unhandled_error_handler(allowed_req, RuntimeError("boom")))
    assert res_allowed.status_code == 500
    assert res_allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert res_allowed.headers.get("access-control-allow-credentials") == "true"
    assert res_allowed.headers.get("vary") == "Origin"

    disallowed_req = SimpleNamespace(
        state=SimpleNamespace(request_id="req-12345678"),
        url=SimpleNamespace(path="/api/v1/warnings"),
        headers={"origin": "https://evil.example"},
    )
    res_disallowed = asyncio.run(main.unhandled_error_handler(disallowed_req, RuntimeError("boom")))
    assert res_disallowed.status_code == 500
    assert "access-control-allow-origin" not in res_disallowed.headers


def test_backfill_published_includes_recent_withdrawals(monkeypatch):
    from datetime import date, datetime, timedelta
    from decimal import Decimal

    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    from backend.app.models import Warning, WarningResult
    from backend.app.services import notifications as notif

    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE warnings (id INTEGER PRIMARY KEY AUTOINCREMENT, public_id TEXT, "
            "warning_result_id INTEGER, hazard_assessment_id INTEGER, hazard_type TEXT, created_by INTEGER, status TEXT, "
            "title TEXT, area_text TEXT, impact_text TEXT, reasoning_text TEXT, version_no INTEGER, "
            "submitted_at DATETIME, approved_at DATETIME, published_at DATETIME, withdrawn_at DATETIME, "
            "published_by INTEGER, withdrawn_by INTEGER, created_at DATETIME, updated_at DATETIME)"
        ))
        conn.execute(text(
            "CREATE TABLE warning_results (id INTEGER PRIMARY KEY AUTOINCREMENT, fusion_run_id INTEGER, "
            "threshold_id INTEGER, city_code TEXT, valid_date DATE, fused_mm NUMERIC, "
            "baseline_mm NUMERIC, proxy_label_mm NUMERIC, risk_level TEXT, data_status TEXT, created_at DATETIME)"
        ))

    now = datetime(2026, 4, 2, 12, 0, 0)
    with Session(engine) as db:
        db.add(WarningResult(
            id=1, fusion_run_id=1, threshold_id=1, city_code="CHANGSHA",
            valid_date=date(2026, 4, 1), fused_mm=Decimal("30.0"), data_status="COMPLETE",
        ))
        db.add(WarningResult(
            id=2, fusion_run_id=1, threshold_id=1, city_code="WUHAN",
            valid_date=date(2026, 4, 1), fused_mm=Decimal("30.0"), data_status="COMPLETE",
        ))
        # 发布于 48 小时前，但 1 小时前刚被撤回
        db.add(Warning(
            id=1, public_id="w-old-pub-recent-wd", warning_result_id=1, hazard_type="RAINSTORM",
            created_by=1, status="WITHDRAWN", title="t", area_text="a", reasoning_text="r",
            version_no=1, published_at=now - timedelta(hours=48), withdrawn_at=now - timedelta(hours=1),
        ))
        # 发布于 48 小时前且未撤回 -> 不应纳入最近 24 小时补投
        db.add(Warning(
            id=2, public_id="w-old-pub-only", warning_result_id=2, hazard_type="RAINSTORM",
            created_by=1, status="PUBLISHED", title="t2", area_text="a2", reasoning_text="r2",
            version_no=1, published_at=now - timedelta(hours=48), withdrawn_at=None,
        ))
        db.commit()

        events = []
        monkeypatch.setattr(notif, "active_subscriptions", lambda _db: [])
        monkeypatch.setattr(notif, "match_subscriptions", lambda _subs, _h, _c: [10])
        monkeypatch.setattr(
            notif,
            "notify_warning",
            lambda _db, w, kind, user_ids=None: events.append((w.public_id, kind)) or 1,
        )

        created = notif.backfill_published(db, hours=24, now=now)
        assert created == 2
        assert events == [
            ("w-old-pub-recent-wd", notif.NOTIFY_PUBLISHED),
            ("w-old-pub-recent-wd", notif.NOTIFY_WITHDRAWN),
        ]


def test_pr_auc_is_order_invariant_on_tied_scores(monkeypatch):
    import math
    import numpy as np
    import pytest

    monkeypatch.syspath_prepend(str(ROOT / "backend"))
    import evaluate

    auc_a = evaluate.pr_auc(np.array([0.0, 0.0, 0.0]), np.array([1.0, 0.0, 1.0]))
    auc_b = evaluate.pr_auc(np.array([0.0, 0.0, 0.0]), np.array([0.0, 1.0, 1.0]))
    assert auc_a == pytest.approx(2.0 / 3.0)
    assert auc_b == pytest.approx(2.0 / 3.0)

    auc_c = evaluate.pr_auc(np.array([10.0, 5.0, 5.0, 0.0]), np.array([1.0, 1.0, 0.0, 0.0]))
    auc_d = evaluate.pr_auc(np.array([10.0, 5.0, 5.0, 0.0]), np.array([1.0, 0.0, 1.0, 0.0]))
    assert auc_c == pytest.approx(5.0 / 6.0)
    assert auc_d == pytest.approx(5.0 / 6.0)

    assert math.isnan(evaluate.pr_auc(np.array([]), np.array([])))
    assert math.isnan(evaluate.pr_auc(np.array([0.5, 0.2]), np.array([0.0, 0.0])))


def test_make_sample_treats_zero_mm_as_valid_value(monkeypatch, tmp_path):
    from backend import make_sample

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    out_file = tmp_path / "out" / "replay_sample.json"
    times = [f"2026-04-01T{h:02}:00" for h in range(24)]

    fc_payload = {
        "latitude": 30.5928,
        "longitude": 114.3055,
        "hourly": {
            "time": times,
            "precipitation_previous_day1_ecmwf_ifs025": [0.0] * 24,
            "precipitation_previous_day1_gfs_global": [1.0] * 24,
            "precipitation_previous_day1_icon_global": [1.0] * 24,
            "precipitation_previous_day1_gem_global": [1.0] * 24,
        },
    }
    label_payload = {
        "latitude": 30.5928,
        "longitude": 114.3055,
        "hourly": {"time": times, "precipitation": [1.0] * 24},
    }
    (cache_dir / "fc_multi_1.json").write_text(json.dumps(fc_payload), encoding="utf-8")
    (cache_dir / "label_era5_1.json").write_text(json.dumps(label_payload), encoding="utf-8")

    monkeypatch.setattr(make_sample, "CACHE", cache_dir)
    monkeypatch.setattr(make_sample, "OUT", out_file)
    make_sample.main()

    result = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(result["days"]) == 1
    assert result["days"][0]["models"]["ecmwf_ifs025"] == 0.0
    assert result["days"][0]["models"]["gem_global"] is None


def test_ingest_fetch_precip_models_rejects_mismatched_length(monkeypatch):
    import pytest

    monkeypatch.syspath_prepend(str(ROOT / "backend"))
    import ingest

    monkeypatch.setattr(
        ingest,
        "_cached",
        lambda _url, _prefix: {
            "hourly": {
                "time": ["2026-04-01T00:00", "2026-04-01T01:00"],
                "precipitation_previous_day1_ecmwf_ifs025": [1.0],
            }
        },
    )
    with pytest.raises(ValueError, match="长度不一致"):
        ingest.fetch_precip_models(30.0, 114.0, "2026-04-01", "2026-04-01", ["ecmwf_ifs025"])


def test_pooled_collect_handles_empty_year_selection_and_degenerate_bootstrap(monkeypatch, capsys):
    import sys
    import numpy as np

    monkeypatch.syspath_prepend(str(ROOT / "backend"))
    import pooled

    monkeypatch.setattr(
        pooled,
        "build_fusion_table",
        lambda *_args, **_kwargs: {
            "days": ["2024-06-01"],
            "X": np.array([[1.0, 1.0, 1.0, 1.0]]),
            "label_mm_24h": np.array([5.0]),
        },
    )
    ys, base_s, fusion_s, tags = pooled.collect(
        [("武汉", 30.59, 114.30)], "2024-01-01", "2024-12-31", ["2026"], pooled.DEFAULT_MODELS
    )
    assert len(ys) == 0 and len(base_s) == 0 and len(fusion_s) == 0 and len(tags) == 0

    metric_stub = {
        "precision": 0.0,
        "recall": 0.0,
        "fpr": 0.0,
        "f1": 0.0,
        "auc": float("nan"),
        "pr_auc": float("nan"),
    }
    monkeypatch.setattr(
        pooled,
        "run",
        lambda *_args, **_kwargs: {
            "baseline_protocol": "single:ecmwf_ifs025",
            "fusion_protocol": "fusion:mean",
            "pooled": {"n": 0, "positives": 0, "baseline": metric_stub, "fusion": metric_stub},
            "delta_f1_points": 0.0,
            "bootstrap": {"valid_resamples": 12},
            "per_site": {},
        },
    )
    monkeypatch.setattr(sys, "argv", ["pooled.py", "--thresholds", "10"])
    pooled.main()
    captured = capsys.readouterr()
    assert "N/A" in captured.out


def test_ghcn_daily_skips_negative_prcp_and_bad_coordinates(monkeypatch, tmp_path):
    from backend import ghcn_daily

    csv_text = (
        "STATION,DATE,LATITUDE,LONGITUDE,NAME,PRCP,PRCP_ATTRIBUTES\n"
        "TEST001,2026-04-01,28.2,112.9,CHANGSHA,-9999,\n"
        "TEST001,2026-04-02,28.2,112.9,CHANGSHA,9999,\n"
        "TEST001,2026-04-03,,112.9,CHANGSHA,50,\n"
        "TEST001,2026-04-04,28.2,112.9,CHANGSHA,125,H\n"
    )
    (tmp_path / "TEST001.csv").write_text(csv_text, encoding="utf-8")
    monkeypatch.setattr(ghcn_daily, "CACHE", tmp_path)

    rows = ghcn_daily.fetch_station("TEST001")
    assert len(rows) == 1
    assert rows[0]["date"] == "2026-04-04"
    assert rows[0]["prcp_mm"] == 12.5


def _synthetic_ablation_arrays():
    import numpy as np

    rng = np.random.default_rng(12345)
    days = []
    site_tags = []
    x_rows = []
    labels = []
    for year in ("2024", "2025", "2026"):
        for i in range(60):
            month = (i % 9) + 1
            day = (i % 28) + 1
            days.append(f"{year}-{month:02d}-{day:02d}")
            site_tags.append("武汉" if i % 2 == 0 else "广州")
            is_pos = i % 5 == 0
            base = 18.0 if is_pos else 2.0
            forecasts = np.clip(base + rng.normal(0.0, 3.0, size=4), 0.0, None)
            label_val = 15.0 if is_pos else 1.5
            x_rows.append(forecasts)
            labels.append(label_val)
    return (
        days,
        np.asarray(x_rows, dtype=float),
        np.asarray(labels, dtype=float),
        np.asarray(site_tags, dtype=str),
    )


def test_ablation_no_test_year_leakage():
    import numpy as np

    from backend.ablation import evaluate_ablation_from_arrays

    days, x, label, site_tags = _synthetic_ablation_arrays()
    models = ["ecmwf_ifs025", "gfs_global", "icon_global", "gem_global"]

    res_clean = evaluate_ablation_from_arrays(
        days, x, label, site_tags, models=models, thresholds=(10.0,), n_boot=200, seed=42
    )
    corrupted = label.copy()
    is_test = np.array([d.startswith("2026") for d in days])
    corrupted[is_test] = np.where(corrupted[is_test] >= 10.0, 0.0, 30.0)

    res_corrupt = evaluate_ablation_from_arrays(
        days, x, corrupted, site_tags, models=models, thresholds=(10.0,), n_boot=200, seed=42
    )

    b_clean = res_clean["thresholds"][0]
    b_corrupt = res_corrupt["thresholds"][0]
    assert b_clean["val_selected_best_fusion"] == b_corrupt["val_selected_best_fusion"]
    assert b_clean["val_selected_best_single"] == b_corrupt["val_selected_best_single"]

    m_clean = {m["id"]: m for m in b_clean["methods"]}
    m_corrupt = {m["id"]: m for m in b_corrupt["methods"]}
    assert m_clean["fusion:skill_weighted"]["params"]["weights"] == m_corrupt["fusion:skill_weighted"]["params"]["weights"]
    assert m_clean["fusion:logistic_stacking"]["params"] == m_corrupt["fusion:logistic_stacking"]["params"]
    for mid in m_clean:
        assert m_clean[mid]["val_f1"] == m_corrupt[mid]["val_f1"]


def test_ablation_methods_deterministic():
    from backend.ablation import evaluate_ablation_from_arrays

    days, x, label, site_tags = _synthetic_ablation_arrays()
    models = ["ecmwf_ifs025", "gfs_global", "icon_global", "gem_global"]

    r1 = evaluate_ablation_from_arrays(
        days, x, label, site_tags, models=models, thresholds=(10.0,), n_boot=200, seed=42
    )
    r2 = evaluate_ablation_from_arrays(
        days, x, label, site_tags, models=models, thresholds=(10.0,), n_boot=200, seed=42
    )
    assert r1 == r2

    block = r1["thresholds"][0]
    expected_ids = [
        "single:ecmwf_ifs025",
        "single:gfs_global",
        "single:icon_global",
        "single:gem_global",
        "fusion:mean",
        "fusion:median",
        "fusion:trimmed_mean",
        "fusion:skill_weighted",
        "fusion:logistic_stacking",
    ]
    assert [m["id"] for m in block["methods"]] == expected_ids

    by_id = {m["id"]: m for m in block["methods"]}
    prob_thr = by_id["fusion:logistic_stacking"]["params"]["calibrated_prob_threshold"]
    assert 0.0 <= prob_thr <= 1.0
    for m in block["methods"]:
        for key in ("precision", "recall", "fpr", "f1", "auc", "pr_auc"):
            val = m["test"][key]
            assert 0.0 <= val <= 1.0


def test_ablation_service_reads_frozen_summary():
    from backend.app.services.metrics import get_ablation_summary

    summary = get_ablation_summary()
    assert summary is not None
    assert [t.threshold_mm_24h for t in summary.thresholds] == [10.0, 25.0, 50.0]

    b10 = summary.thresholds[0]
    assert b10.test_n == 2403
    assert b10.test_positives == 406
    by_id = {m.id: m for m in b10.methods}
    assert by_id["single:ecmwf_ifs025"].test.f1 == 0.7462
    assert by_id["fusion:mean"].test.f1 == 0.79
    assert by_id["fusion:mean"].delta_f1_vs_baseline == 4.38
    assert len(summary.negative_results) == 3


def test_model_ablation_leave_one_out_and_pairs():
    from backend.model_ablation import evaluate_model_ablation_from_arrays

    days, x, label, site_tags = _synthetic_ablation_arrays()
    models = ["ecmwf_ifs025", "gfs_global", "icon_global", "gem_global"]

    r1 = evaluate_model_ablation_from_arrays(
        days, x, label, site_tags, models=models, thresholds=(10.0,), n_boot=50, seed=42
    )
    r2 = evaluate_model_ablation_from_arrays(
        days, x, label, site_tags, models=models, thresholds=(10.0,), n_boot=50, seed=42
    )
    assert r1 == r2

    block = r1["thresholds"][0]
    kinds = [s["kind"] for s in block["subsets"]]
    assert kinds.count("pair") == 6
    assert kinds.count("drop_one") == 4
    assert kinds.count("full") == 1
    assert len(block["leave_one_out"]) == 4
    assert [row["size"] for row in block["val_selected"]["by_size"]] == [2, 3, 4]

    full_f1 = block["full"]["test"]["f1"]
    for row in block["leave_one_out"]:
        assert row["subset_models"] == [m for m in models if m != row["model"]]
        expected_contrib = round((full_f1 - row["test_f1"]) * 100.0, 2)
        assert abs(row["contribution_points"] - expected_contrib) <= 0.02
        assert row["verdict"] in {"contributor", "drags", "neutral"}

    for site in block["per_site"]:
        assert set(site["single_f1"]) == set(models)
        assert set(site["loo_contribution"]) == set(models)
        assert site["best_single_model"] in models
        assert site["most_harmful_model"] in models


def test_model_ablation_service_reads_frozen_summary():
    from backend.app.services.metrics import get_model_ablation_summary

    summary = get_model_ablation_summary()
    assert summary is not None
    assert [t["threshold_mm_24h"] for t in summary.thresholds] == [10.0, 25.0, 50.0]
    b10 = summary.thresholds[0]
    assert b10["test_n"] == 2403
    assert b10["test_positives"] == 406
    # 同一份 8,649 站日补采快照：与 2026-09 冻结主表（0.7900）的差异显式记录在 frozen_reference
    assert b10["full"]["test"]["f1"] == 0.7924
    assert b10["frozen_reference"]["fusion_mean_test_f1"] == 0.79
    assert b10["frozen_reference"]["f1_drift_points"] == 0.24
    assert "2026-12 补采快照" in summary.data_provenance_note
    assert len(b10["leave_one_out"]) == 4
    assert len([s for s in b10["subsets"] if s["kind"] == "pair"]) == 6
    assert len([s for s in b10["subsets"] if s["kind"] == "drop_one"]) == 4
    assert len(b10["per_site"]) == 9
    assert len(b10["per_season"]) == 4


def test_latest_predictions_service_reads_frozen_snapshot():
    from backend.app.services.metrics import get_latest_predictions

    latest = get_latest_predictions()
    assert latest is not None
    assert latest.latest_day is not None
    assert latest.latest_label_day is not None
    assert latest.latest_label_day <= latest.latest_day
    assert [t["threshold_mm_24h"] for t in latest.thresholds] == [10.0, 25.0, 50.0]
    assert len(latest.thresholds[0]["latest_day_cities"]) == 9
    assert len(latest.recent_days) >= 1
    for blk in latest.thresholds:
        ids = {m["id"] for m in blk["methods"]}
        assert {"baseline:ecmwf", "fusion:mean", "fusion:skill_weighted", "fusion:logistic_stacking"} <= ids


def test_hazard_registry_matches_teacher_mandate():
    from backend.app import hazards

    assert len(hazards.HAZARDS) == 8
    assert hazards.KEY_HAZARD_CODES == frozenset({"RAINSTORM", "TYPHOON", "SNOWSTORM", "THUNDERSTORM"})
    assert hazards.BASIC_HAZARD_CODES == frozenset({"DROUGHT", "HEATWAVE", "COLD_WAVE", "HAIL_WIND"})

    by_code = {h["code"]: h for h in hazards.HAZARDS}
    assert set(by_code) == hazards.KEY_HAZARD_CODES | hazards.BASIC_HAZARD_CODES
    for removed in ("FOG", "FLASH_FLOOD", "URBAN_WATERLOGGING"):
        assert removed not in by_code

    assert by_code["RAINSTORM"]["name"] == "暴雨"
    assert by_code["TYPHOON"]["name"] == "台风"
    assert by_code["SNOWSTORM"]["name"] == "雪灾"
    assert by_code["THUNDERSTORM"]["name"] == "雷电"
    assert by_code["DROUGHT"]["name"] == "干旱"
    assert by_code["HEATWAVE"]["name"] == "高温"
    assert by_code["COLD_WAVE"]["name"] == "低温"
    assert by_code["HAIL_WIND"]["name"] == "风雹"

    assert hazards.get_hazard_spec("TYPHOON")["tier"] == "KEY"
    assert hazards.get_hazard_spec("SNOWSTORM")["unit"] == "cm"
    assert hazards.get_hazard_spec("UNKNOWN") is None
    assert hazards.hazard_summary() == {
        "total": 8,
        "implemented": 4,
        "key": 4,
        "basic": 4,
        "framework": 4,
    }


def test_key_hazard_trial_validation_and_bounds():
    from decimal import Decimal
    import pytest

    from backend.app.services.hazard_engine import HazardTrialError, evaluate_key_trial

    # 边界恰在阈值上：TYPHOON 17.2 m/s, SNOWSTORM 10.0 cm, THUNDERSTORM 1000.0 J/kg
    typhoon_ok = evaluate_key_trial(
        "TYPHOON",
        {
            "schema_version": 1,
            "hazard_type": "TYPHOON",
            "rows": [
                {
                    "city": "海口",
                    "valid_date": "2024-09-06",
                    "indicator_value": Decimal("17.2"),
                    "auxiliary": {"gust_ms": 28.4},
                    "reference_value": Decimal("18.0"),
                    "reference_type": "ERA5_PROXY",
                }
            ],
        },
        "BLUE",
    )
    assert typhoon_ok["rows"][0]["threshold_hit"] is True
    assert typhoon_ok["rows"][0]["risk_level"] == "BLUE"
    assert typhoon_ok["rows"][0]["reference_hit"] is True

    snow_ok = evaluate_key_trial(
        "SNOWSTORM",
        {
            "schema_version": 1,
            "hazard_type": "SNOWSTORM",
            "rows": [{"city": "哈尔滨", "valid_date": "2023-11-06", "indicator_value": 10.0}],
        },
        "YELLOW",
    )
    assert snow_ok["rows"][0]["threshold_hit"] is True
    assert snow_ok["rows"][0]["risk_level"] == "YELLOW"

    cape_ok = evaluate_key_trial(
        "THUNDERSTORM",
        {
            "schema_version": 1,
            "hazard_type": "THUNDERSTORM",
            "rows": [{"city": "广州", "valid_date": "2024-04-20", "indicator_value": 1000.0}],
        },
        "BLUE",
    )
    assert cape_ok["rows"][0]["threshold_hit"] is True

    base_typhoon = {
        "schema_version": 1,
        "hazard_type": "TYPHOON",
        "rows": [{"city": "海口", "valid_date": "2024-09-06", "indicator_value": 20.0}],
    }
    bad_mutations = [
        ("TYPHOON", {**base_typhoon, "schema_version": True}),
        ("TYPHOON", {**base_typhoon, "hazard_type": "SNOWSTORM"}),
        ("TYPHOON", {**base_typhoon, "extra": 1}),
        ("TYPHOON", {"schema_version": 1, "hazard_type": "TYPHOON", "rows": []}),
        (
            "TYPHOON",
            {
                "schema_version": 1,
                "hazard_type": "TYPHOON",
                "rows": [
                    {"city": f"C{i}", "valid_date": "2024-09-06", "indicator_value": 20.0}
                    for i in range(201)
                ],
            },
        ),
        (
            "TYPHOON",
            {
                "schema_version": 1,
                "hazard_type": "TYPHOON",
                "rows": [
                    {"city": "海口", "valid_date": "2024-09-06", "indicator_value": 20.0},
                    {"city": "海口", "valid_date": "2024-09-06", "indicator_value": 22.0},
                ],
            },
        ),
        ("TYPHOON", {**base_typhoon, "rows": [{"city": "海口", "valid_date": "2024-09-06", "indicator_value": -0.1}]}),
        ("TYPHOON", {**base_typhoon, "rows": [{"city": "海口", "valid_date": "2024-09-06", "indicator_value": 120.1}]}),
        ("TYPHOON", {**base_typhoon, "rows": [{"city": "海口", "valid_date": "2024-09-06", "indicator_value": float("nan")}]}),
        ("TYPHOON", {**base_typhoon, "rows": [{"city": "海口", "valid_date": "2024-09-06", "indicator_value": float("inf")}]}),
        ("TYPHOON", {**base_typhoon, "rows": [{"city": "海口", "valid_date": "2024-09-06", "indicator_value": True}]}),
        ("TYPHOON", {**base_typhoon, "rows": [{"city": "海口", "valid_date": "2024-09-06", "indicator_value": Decimal("18.1234")}]}),
        ("TYPHOON", {**base_typhoon, "rows": [{"city": "海口", "valid_date": "2024-09-06"}]}),
        ("TYPHOON", {**base_typhoon, "rows": [{"city": "海口", "valid_date": "2024-09-06", "indicator_value": 20.0, "unknown": 1}]}),
        (
            "TYPHOON",
            {
                **base_typhoon,
                "rows": [{"city": "海口", "valid_date": "2024-09-06", "indicator_value": 20.0, "reference_value": 18.0}],
            },
        ),
        (
            "SNOWSTORM",
            {
                "schema_version": 1,
                "hazard_type": "SNOWSTORM",
                "rows": [{"city": "哈尔滨", "valid_date": "2023-11-06", "indicator_value": 300.1}],
            },
        ),
        (
            "THUNDERSTORM",
            {
                "schema_version": 1,
                "hazard_type": "THUNDERSTORM",
                "rows": [{"city": "广州", "valid_date": "2024-04-20", "indicator_value": 10000.1}],
            },
        ),
    ]
    for code, payload in bad_mutations:
        with pytest.raises(HazardTrialError):
            evaluate_key_trial(code, payload, "BLUE")


def test_migration_0007_and_models_multi_hazard():
    import importlib

    from backend.app.models import HazardAssessment, Warning

    assert HazardAssessment.__tablename__ == "hazard_assessments"
    assert Warning.__table__.c.warning_result_id.nullable is True
    assert Warning.__table__.c.hazard_assessment_id.nullable is True

    mig = importlib.import_module("backend.migrations.versions.0007_multi_hazard_support")
    assert mig.revision == "0007_multi_hazard_support"
    assert mig.down_revision == "0006_idx_users_active"


def test_rainstorm_warning_backward_compatible():
    from datetime import date, datetime
    from decimal import Decimal
    import pytest
    from pydantic import ValidationError
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    from backend.app.deps import CurrentUser
    from backend.app.models import DataSource, Dataset, ForecastRecord, ObservationRecord, WarningThreshold
    from backend.app.schemas import WarningCreate
    from backend.app.services import warnings as svc
    from backend.app.services.audit import AuditContext

    # 旧版 WarningCreate 不传 hazard_type 与 hazard_assessment_id 应继续通过
    req = WarningCreate(
        city_code="CHANGSHA",
        valid_date=date(2024, 3, 27),
        threshold_code="HEAVY",
        title="暴雨橙色测试",
        area_text="长沙市",
        reasoning_text="四模式融合达标",
    )
    assert req.hazard_type == "RAINSTORM"
    assert req.hazard_assessment_id is None

    # 非暴雨且未关联 hazard_assessment_id 必须被拒绝
    with pytest.raises(ValidationError):
        WarningCreate(
            hazard_type="TYPHOON",
            city_code="CHANGSHA",
            valid_date=date(2024, 9, 6),
            threshold_code="BLUE",
            title="缺少研判",
            area_text="海口",
            reasoning_text="缺少评估快照",
        )

    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        for ddl in (
            "CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, password_hash TEXT, display_name TEXT, is_active INTEGER, failed_login_count INTEGER, locked_until DATETIME, created_at DATETIME, updated_at DATETIME)",
            "CREATE TABLE data_sources (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT, name TEXT, data_type TEXT, endpoint TEXT, license_note TEXT, is_active INTEGER, created_at DATETIME)",
            "CREATE TABLE datasets (id INTEGER PRIMARY KEY AUTOINCREMENT, source_id INTEGER, dataset_type TEXT, version TEXT, period_start DATE, period_end DATE, row_count INTEGER, quality_status TEXT, imported_at DATETIME, checksum TEXT)",
            "CREATE TABLE forecast_records (id INTEGER PRIMARY KEY AUTOINCREMENT, dataset_id INTEGER, city_code TEXT, model_code TEXT, valid_at DATETIME, lead_hours INTEGER, precipitation_mm NUMERIC, is_complete INTEGER, created_at DATETIME)",
            "CREATE TABLE observation_records (id INTEGER PRIMARY KEY AUTOINCREMENT, dataset_id INTEGER, city_code TEXT, station_code TEXT, observation_type TEXT, observed_date DATE, precipitation_mm NUMERIC, quality_flag TEXT, created_at DATETIME)",
            "CREATE TABLE warning_thresholds (id INTEGER PRIMARY KEY AUTOINCREMENT, hazard_type TEXT, code TEXT, threshold_mm NUMERIC, level TEXT, is_active INTEGER)",
            "CREATE TABLE fusion_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, algorithm_version TEXT, method TEXT, lead_hours INTEGER, weights_json TEXT, input_count INTEGER, status TEXT, executed_at DATETIME, created_by INTEGER)",
            "CREATE TABLE fusion_inputs (fusion_run_id INTEGER, forecast_record_id INTEGER, model_code TEXT, value_mm NUMERIC, PRIMARY KEY (fusion_run_id, forecast_record_id))",
            "CREATE TABLE warning_results (id INTEGER PRIMARY KEY AUTOINCREMENT, fusion_run_id INTEGER, threshold_id INTEGER, city_code TEXT, valid_date DATE, fused_mm NUMERIC, baseline_mm NUMERIC, proxy_label_mm NUMERIC, risk_level TEXT, data_status TEXT, created_at DATETIME)",
            "CREATE TABLE hazard_assessments (id INTEGER PRIMARY KEY AUTOINCREMENT, hazard_type TEXT, city_code TEXT, city_name TEXT, valid_date DATE, indicator_name TEXT, indicator_unit TEXT, indicator_value NUMERIC, risk_level TEXT, threshold_code TEXT, source_mode TEXT, payload_json TEXT, created_by INTEGER, created_at DATETIME)",
            "CREATE TABLE warnings (id INTEGER PRIMARY KEY AUTOINCREMENT, public_id TEXT, warning_result_id INTEGER, hazard_assessment_id INTEGER, hazard_type TEXT, created_by INTEGER, status TEXT, title TEXT, area_text TEXT, impact_text TEXT, reasoning_text TEXT, version_no INTEGER, submitted_at DATETIME, approved_at DATETIME, published_at DATETIME, withdrawn_at DATETIME, published_by INTEGER, withdrawn_by INTEGER, created_at DATETIME, updated_at DATETIME)",
            "CREATE TABLE audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id INTEGER, actor_role TEXT, action TEXT, resource_type TEXT, resource_id TEXT, result TEXT, reason TEXT, request_id TEXT, ip_address TEXT, created_at DATETIME)",
        ):
            conn.execute(text(ddl))

    with Session(engine) as db:
        db.add(DataSource(id=1, code="OPEN_METEO_PREVIOUS_RUNS", name="OM", data_type="FORECAST", is_active=True))
        db.add(DataSource(id=2, code="OPEN_METEO_ERA5", name="ERA5", data_type="REANALYSIS", is_active=True))
        db.add(
            Dataset(
                id=1,
                source_id=1,
                dataset_type="FORECAST",
                version="v1",
                period_start=date(2024, 3, 27),
                period_end=date(2024, 3, 27),
                row_count=4,
                quality_status="VERIFIED",
            )
        )
        db.add(
            Dataset(
                id=2,
                source_id=2,
                dataset_type="ERA5_LABEL",
                version="v1",
                period_start=date(2024, 3, 27),
                period_end=date(2024, 3, 27),
                row_count=1,
                quality_status="VERIFIED",
            )
        )
        db.add(WarningThreshold(id=1, hazard_type="RAINSTORM", code="HEAVY", threshold_mm=Decimal("25"), level="YELLOW", is_active=True))
        for m in DEFAULT_MODELS:
            db.add(
                ForecastRecord(
                    dataset_id=1,
                    city_code="CHANGSHA",
                    model_code=m,
                    valid_at=datetime(2024, 3, 27),
                    lead_hours=24,
                    precipitation_mm=Decimal("30.0"),
                    is_complete=True,
                )
            )
        db.add(
            ObservationRecord(
                dataset_id=2,
                city_code="CHANGSHA",
                observation_type="ERA5_PROXY",
                observed_date=date(2024, 3, 27),
                precipitation_mm=Decimal("28.0"),
            )
        )
        db.commit()

        actor = CurrentUser(id=1, username="analyst", roles=["ANALYST"])
        audit = AuditContext(db=db, actor=actor, request_id="req-compat-01", ip_address="127.0.0.1")
        w = svc.create_warning(db, req, actor, audit)
        db.commit()

        out = svc.to_out(w, {1: "analyst"})
        detail = svc.to_detail_out(db, w, {1: "analyst"})
        assert out.hazard_type == "RAINSTORM"
        assert out.city_code == "CHANGSHA"
        assert out.fused_mm == 30.0
        assert out.risk_level == "YELLOW"
        assert out.hazard_assessment_id is None
        assert detail.baseline_mm == 30.0
        assert detail.proxy_label_mm == 28.0
        assert len(detail.models) == 4
        assert detail.assessment is None


def test_basic_predict_thresholds_and_validation():
    import pytest
    from fastapi import HTTPException

    from backend.app.services.hazard_engine import (
        HazardTrialError,
        list_basic_presets,
        predict_basic_hazard,
    )

    boundary_cases = [
        ("HEATWAVE", "max_temp_c", [(34.999, None), (35.0, "YELLOW"), (37.0, "ORANGE"), (40.0, "RED")]),
        ("DROUGHT", "consecutive_dry_days", [(9.9, None), (10, "YELLOW"), (20, "ORANGE"), (30, "RED")]),
        ("COLD_WAVE", "temp_drop_48h_c", [(7.9, None), (8.0, "BLUE"), (10.0, "YELLOW"), (12.0, "ORANGE")]),
        ("HAIL_WIND", "max_gust_ms", [(17.1, None), (17.2, "BLUE"), (20.8, "YELLOW"), (24.5, "ORANGE")]),
    ]
    for code, field, pairs in boundary_cases:
        for val, expected in pairs:
            res = predict_basic_hazard(code, {field: val})
            assert res["hazard_type"] == code
            assert res["risk_level"] == expected
            assert "不替代" in res["boundary_note"]

    bad_payloads = [
        ("HEATWAVE", {}),
        ("HEATWAVE", {"max_temp_c": None}),
        ("HEATWAVE", {"max_temp_c": True}),
        ("HEATWAVE", {"max_temp_c": float("nan")}),
        ("HEATWAVE", {"max_temp_c": float("inf")}),
        ("HAIL_WIND", {"max_gust_ms": -1.0}),
        ("HEATWAVE", {"max_temp_c": 99.0}),
        ("HEATWAVE", {"max_temp_c": 35.1234}),
        ("HEATWAVE", {"max_temp_c": 35.5, "unknown_key": 1}),
        ("HEATWAVE", ["not-a-dict"]),
    ]
    for code, payload in bad_payloads:
        with pytest.raises(HazardTrialError):
            predict_basic_hazard(code, payload)

    for code in ("DROUGHT", "HEATWAVE", "COLD_WAVE", "HAIL_WIND"):
        bundle = list_basic_presets(code)
        assert bundle["hazard_type"] == code
        presets = bundle["presets"]
        assert len(presets) == 3
        keys = [p["key"] for p in presets]
        assert keys == ["NORMAL", "BOUNDARY", "HIGH_RISK"]
        r0 = predict_basic_hazard(code, presets[0]["inputs"])
        r1 = predict_basic_hazard(code, presets[1]["inputs"])
        r2 = predict_basic_hazard(code, presets[2]["inputs"])
        assert r0["risk_level"] is None
        assert r1["risk_level"] is not None
        assert r2["risk_level"] is not None

    with pytest.raises(HTTPException) as exc_info:
        list_basic_presets("RAINSTORM")
    assert exc_info.value.status_code == 404
    with pytest.raises(HTTPException) as exc_info2:
        predict_basic_hazard("TYPHOON", {"max_temp_c": 30})
    assert exc_info2.value.status_code == 404


def test_audit_logs_sets_x_total_count_header():
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from fastapi import Response

    from backend.app.routers import audit as audit_router

    row = SimpleNamespace(
        id=1,
        actor_id=1,
        actor_role="ADMIN",
        action="LOGIN_SUCCESS",
        resource_type="auth",
        resource_id=None,
        result="SUCCESS",
        reason=None,
        ip_address="127.0.0.1",
        created_at=datetime(2026, 12, 23, 0, 0, 0, tzinfo=timezone.utc),
    )
    calls = {"scalar": 0, "scalars": 0}

    class FakeAuditDB:
        def scalar(self, _stmt):
            calls["scalar"] += 1
            return 95

        def scalars(self, _stmt):
            calls["scalars"] += 1
            return SimpleNamespace(all=lambda: [row])

    response = Response()
    out = audit_router.audit_logs(response=response, page=2, page_size=20, action=None, db=FakeAuditDB(), _=None)
    assert calls["scalar"] == 1
    assert calls["scalars"] == 1
    assert response.headers["X-Total-Count"] == "95"
    assert len(out) == 1
    assert out[0].action == "LOGIN_SUCCESS"
