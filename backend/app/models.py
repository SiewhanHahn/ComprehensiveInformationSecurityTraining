from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.mysql import BIGINT, DATETIME, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .clock import utcnow as _utcnow
from .db import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6),
        nullable=False,
        default=_utcnow,
        server_default=text("CURRENT_TIMESTAMP(6)"),
        onupdate=_utcnow,
    )


class User(Base, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (Index("idx_users_active", "is_active"),)

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("1"))
    failed_login_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)

    roles: Mapped[list["Role"]] = relationship(
        secondary="user_roles",
        primaryjoin="User.id == UserRole.user_id",
        secondaryjoin="UserRole.role_id == Role.id",
        viewonly=True,
    )


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )


class UserRole(Base):
    __tablename__ = "user_roles"

    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), primary_key=True)
    role_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("roles.id"), primary_key=True)
    granted_by: Mapped[int | None] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=True)
    granted_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    data_type: Mapped[str] = mapped_column(String(32), nullable=False)
    endpoint: Mapped[str | None] = mapped_column(String(512), nullable=True)
    license_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("data_sources.id"), nullable=False)
    dataset_type: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[str] = mapped_column(String(100), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    quality_status: Mapped[str] = mapped_column(String(32), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )
    checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)

    __table_args__ = (UniqueConstraint("source_id", "dataset_type", "version"),)


class DatasetIssue(Base):
    __tablename__ = "dataset_issues"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("datasets.id"), nullable=False)
    issue_type: Mapped[str] = mapped_column(String(32), nullable=False)
    city_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    valid_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )

    __table_args__ = (Index("idx_dataset_issues_dataset", "dataset_id"),)


class ForecastRecord(Base):
    __tablename__ = "forecast_records"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("datasets.id"), nullable=False)
    city_code: Mapped[str] = mapped_column(String(32), nullable=False)
    model_code: Mapped[str] = mapped_column(String(32), nullable=False)
    valid_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)
    lead_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    precipitation_mm: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    is_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )

    __table_args__ = (
        UniqueConstraint("dataset_id", "city_code", "model_code", "valid_at", "lead_hours"),
        Index("idx_forecast_lookup", "city_code", "valid_at", "lead_hours"),
    )


class ObservationRecord(Base):
    __tablename__ = "observation_records"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("datasets.id"), nullable=False)
    city_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    station_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    observation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    observed_date: Mapped[date] = mapped_column(Date, nullable=False)
    precipitation_mm: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    quality_flag: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )

    __table_args__ = (
        UniqueConstraint(
            "dataset_id", "city_code", "observed_date", "observation_type",
            name="uq_obs_city_date_type",
        ),
    )


class FusionRun(Base):
    __tablename__ = "fusion_runs"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    algorithm_version: Mapped[str] = mapped_column(String(64), nullable=False)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    lead_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    weights_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    input_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    executed_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)
    created_by: Mapped[int | None] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=True)


class FusionInput(Base):
    __tablename__ = "fusion_inputs"

    fusion_run_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("fusion_runs.id"), primary_key=True
    )
    forecast_record_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("forecast_records.id"), primary_key=True
    )
    model_code: Mapped[str] = mapped_column(String(32), nullable=False)
    value_mm: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)


class WarningThreshold(Base):
    __tablename__ = "warning_thresholds"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    hazard_type: Mapped[str] = mapped_column(String(32), nullable=False, default="RAINSTORM", server_default=text("'RAINSTORM'"))
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    threshold_mm: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("1"))

    __table_args__ = (UniqueConstraint("hazard_type", "code"),)


class WarningResult(Base):
    __tablename__ = "warning_results"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    fusion_run_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("fusion_runs.id"), nullable=False)
    threshold_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("warning_thresholds.id"), nullable=False)
    city_code: Mapped[str] = mapped_column(String(32), nullable=False)
    valid_date: Mapped[date] = mapped_column(Date, nullable=False)
    fused_mm: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    baseline_mm: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    proxy_label_mm: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    risk_level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    data_status: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )


class HazardAssessment(Base):
    """非暴雨重点灾种研判评估快照，供台风/雪灾/雷电等生成正式预警并追溯。"""

    __tablename__ = "hazard_assessments"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    hazard_type: Mapped[str] = mapped_column(String(32), nullable=False)
    city_code: Mapped[str] = mapped_column(String(32), nullable=False)
    city_name: Mapped[str] = mapped_column(String(64), nullable=False)
    valid_date: Mapped[date] = mapped_column(Date, nullable=False)
    indicator_name: Mapped[str] = mapped_column(String(64), nullable=False)
    indicator_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    indicator_value: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    risk_level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    threshold_code: Mapped[str] = mapped_column(String(32), nullable=False)
    source_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_by: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )

    __table_args__ = (Index("idx_hazard_assessments_type_date", "hazard_type", "valid_date"),)


class Warning(Base, TimestampMixin):
    __tablename__ = "warnings"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(26), unique=True, nullable=False)
    warning_result_id: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("warning_results.id"), nullable=True
    )
    hazard_assessment_id: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("hazard_assessments.id"), nullable=True
    )
    hazard_type: Mapped[str] = mapped_column(String(32), nullable=False, default="RAINSTORM", server_default=text("'RAINSTORM'"))
    created_by: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    area_text: Mapped[str] = mapped_column(String(500), nullable=False)
    impact_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    reasoning_text: Mapped[str] = mapped_column(Text, nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    submitted_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    published_by: Mapped[int | None] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=True)
    withdrawn_by: Mapped[int | None] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=True)

    # 定时扫描按发布窗口取数（迁移 0005 补建），按灾种筛选索引（迁移 0007 补建）
    __table_args__ = (
        Index("idx_warnings_published_at", "published_at"),
        Index("idx_warnings_hazard_type", "hazard_type"),
    )

    warning_result: Mapped["WarningResult | None"] = relationship(
        primaryjoin="Warning.warning_result_id == WarningResult.id",
        viewonly=True,
        lazy="selectin",
    )
    hazard_assessment: Mapped["HazardAssessment | None"] = relationship(
        primaryjoin="Warning.hazard_assessment_id == HazardAssessment.id",
        viewonly=True,
        lazy="selectin",
    )


class WarningReview(Base):
    __tablename__ = "warning_reviews"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    warning_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("warnings.id"), nullable=False)
    reviewer_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    comment: Mapped[str] = mapped_column(String(1000), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )


class WarningFeedback(Base):
    __tablename__ = "warning_feedback"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    warning_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("warnings.id"), nullable=False)
    created_by: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=False)
    response_status: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )


class WarningSubscription(Base, TimestampMixin):
    """预警订阅：用哨兵值表达「全部」——``hazard_type='*'``、``city_code=''``。

    不用 NULL 是因为 MySQL 唯一索引把 NULL 视为互不相等，会让同一人重复插入同样的订阅。
    """

    __tablename__ = "warning_subscriptions"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=False)
    hazard_type: Mapped[str] = mapped_column(String(32), nullable=False, default="*", server_default=text("'*'"))
    city_code: Mapped[str] = mapped_column(String(32), nullable=False, default="", server_default=text("''"))

    __table_args__ = (UniqueConstraint("user_id", "hazard_type", "city_code", name="uq_subscription_scope"),)


class Notification(Base):
    """站内通知：只增不改，``dedupe_key`` 唯一索引保证定时扫描重复执行不产生重复通知。"""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(String(1000), nullable=False)
    resource_type: Mapped[str] = mapped_column(
        String(64), nullable=False, default="warning", server_default=text("'warning'")
    )
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False)
    dedupe_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )

    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_notifications_dedupe"),
        Index("idx_notifications_user_created", "user_id", "created_at"),
        Index("idx_notifications_user_read", "user_id", "read_at"),
    )


class ResponseTask(Base, TimestampMixin):
    """响应任务：发布时自动生成，负责人接单/完成；超时只写 escalated_at，不改 status。"""

    __tablename__ = "response_tasks"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    warning_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("warnings.id"), nullable=False)
    assignee_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=False)
    created_by: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", server_default=text("'PENDING'"))
    due_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)
    acked_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    escalation_level: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0, server_default=text("0"))
    note: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    __table_args__ = (
        Index("idx_response_tasks_due", "status", "due_at"),
        Index("idx_response_tasks_assignee", "assignee_id", "status"),
    )


class PredictionRun(Base):
    """实时多模式动态预测批次与实况回验台账。"""

    __tablename__ = "prediction_runs"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(26), unique=True, nullable=False)
    city_code: Mapped[str] = mapped_column(String(32), nullable=False)
    city_name: Mapped[str] = mapped_column(String(64), nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 4), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 4), nullable=False)
    forecast_days: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    fusion_strategy: Mapped[str] = mapped_column(String(32), nullable=False)
    weights_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PREDICTED", server_default=text("'PREDICTED'"))
    fetch_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    provenance_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    result_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    verification_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    created_by: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )

    __table_args__ = (
        Index("idx_prediction_runs_created", "created_at"),
        Index("idx_prediction_runs_city", "city_code", "created_at"),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    actor_id: Mapped[int | None] = mapped_column(BIGINT(unsigned=True), ForeignKey("users.id"), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP(6)")
    )

    __table_args__ = (
        Index("idx_audit_created_at", "created_at"),
        Index("idx_audit_actor_created", "actor_id", "created_at"),
        Index("idx_audit_resource", "resource_type", "resource_id"),
    )
