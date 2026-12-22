from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .cities import ALL_CITIES, CITIES
from .deps import ROLE_ADMIN, ROLE_ANALYST, ROLE_REVIEWER, ROLE_VIEWER
from .hazards import ALL_HAZARDS, HAZARDS, KEY_HAZARD_CODES


# ---- auth ----
class LoginRequest(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=128)


class AuthUser(BaseModel):
    id: int
    username: str
    display_name: str
    roles: list[str]


class AuthResponse(BaseModel):
    user: AuthUser
    csrf_token: str


class MeResponse(BaseModel):
    user: AuthUser


RoleCode = Literal["ADMIN", "ANALYST", "REVIEWER", "VIEWER"]


class UserRolesUpdate(BaseModel):
    roles: list[RoleCode] = Field(min_length=1, max_length=4)

    @field_validator("roles")
    @classmethod
    def unique_roles(cls, value: list[RoleCode]) -> list[RoleCode]:
        return sorted(set(value))


class UserPasswordReset(BaseModel):
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def nonblank_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("密码不能为空白")
        return value


class UserCreate(UserRolesUpdate, UserPasswordReset):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    display_name: str = Field(min_length=1, max_length=100)

    @field_validator("display_name", mode="before")
    @classmethod
    def strip_display_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class UserStatusUpdate(BaseModel):
    is_active: bool = Field(strict=True)


class UserOut(BaseModel):
    id: int
    username: str
    display_name: str
    is_active: bool
    roles: list[RoleCode]


class UserPage(BaseModel):
    items: list[UserOut]
    total: int
    page: int
    page_size: int


# ---- replay ----
class CityOut(BaseModel):
    code: str
    name: str


class ModelValue(BaseModel):
    model: str
    precipitation_mm: float | None


class ThresholdOut(BaseModel):
    code: str
    threshold_mm: float
    level: str


class ReplaySource(BaseModel):
    dataset_version: str
    cached_at: datetime | None = None


class ReplayOut(BaseModel):
    replay_id: str
    city: CityOut
    valid_date: date
    threshold: ThresholdOut
    models: list[ModelValue]
    fused_mm: float | None
    baseline_mm: float | None
    proxy_label_mm: float | None
    risk_level: str | None
    data_status: str
    source: ReplaySource


# ---- metrics ----
class ExperimentListItem(BaseModel):
    version: str
    threshold_mm: float
    test_years: list[str]
    n: int
    positives: int
    delta_f1: float | None = None


class MetricBundle(BaseModel):
    precision: float
    recall: float
    fpr: float
    f1: float
    auc: float
    tp: int
    fp: int
    fn: int
    tn: int


class ExperimentDetail(BaseModel):
    version: str
    threshold_mm: float
    test_years: list[str]
    sites: list[str]
    n: int
    positives: int
    baseline: MetricBundle
    fusion: MetricBundle
    delta_f1: float
    bootstrap_interval: list[float]
    p_improve: float
    label_note: str


class AblationConfusion(BaseModel):
    tp: int
    fp: int
    fn: int
    tn: int


class AblationMetricDetail(BaseModel):
    precision: float
    recall: float
    fpr: float
    f1: float
    auc: float
    pr_auc: float
    confusion: AblationConfusion


class AblationBootstrap(BaseModel):
    delta_f1_points_mean: float | None = None
    ci95_low: float | None = None
    ci95_high: float | None = None
    prob_improve: float | None = None
    n_effective: int = 0
    note: str | None = None


class AblationMethodItem(BaseModel):
    id: str
    name: str
    category: Literal["single", "fusion"]
    decision_rule: str
    val_f1: float
    test: AblationMetricDetail
    delta_f1_vs_baseline: float
    bootstrap_vs_baseline: AblationBootstrap | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class AblationSiteItem(BaseModel):
    city: str
    n: int
    positives: int
    baseline_f1: float
    fusion_mean_f1: float
    val_best_fusion_f1: float
    delta_f1_points: float


class AblationSeasonItem(BaseModel):
    season: str
    n: int
    positives: int
    baseline_f1: float
    fusion_mean_f1: float
    delta_f1_points: float


class AblationThresholdBlock(BaseModel):
    threshold_mm_24h: float
    label: str
    train_n: int
    train_positives: int
    val_n: int
    val_positives: int
    test_n: int
    test_positives: int
    val_selected_best_single: str
    val_selected_best_fusion: str
    methods: list[AblationMethodItem]
    per_site: list[AblationSiteItem]
    seasonal: list[AblationSeasonItem]


class NegativeResultItem(BaseModel):
    id: str
    title: str
    finding: str
    metric_evidence: str
    takeaway: str


class AblationSummaryOut(BaseModel):
    period: dict[str, str]
    split: dict[str, list[str]]
    sites: list[str]
    models: list[str]
    baseline_protocol: str
    cohort_note: str
    label_note: str
    thresholds: list[AblationThresholdBlock]
    negative_results: list[NegativeResultItem]


class ModelAblationOut(BaseModel):
    """模式级消融（4→3 留一法、4→2 两两组合、主导/拖后腿归因）。"""

    period: dict[str, str]
    split: dict[str, list[str]]
    sites: list[str]
    models: list[str]
    model_labels: dict[str, str]
    cohort_note: str
    label_note: str
    contribution_note: str
    data_provenance_note: str = ""
    thresholds: list[dict[str, Any]]


class LatestPredictionsOut(BaseModel):
    """训练好的模型对最新观察窗（2026-10 起）的冻结预测快照。"""

    window: dict[str, Any]
    latest_day: str | None
    latest_label_day: str | None
    n_labelled_city_days: int
    n_total_city_days: int
    models: list[str]
    model_labels: dict[str, str]
    thresholds: list[dict[str, Any]]
    recent_days: list[dict[str, Any]]
    notes: list[str]


# ---- multi-hazard assessments ----
class HazardAssessmentCreate(BaseModel):
    case_id: str | None = Field(default=None, max_length=64)
    city_code: str | None = Field(default=None, max_length=32)
    city_name: str | None = Field(default=None, max_length=64)
    valid_date: date | None = None
    threshold_code: str = Field(max_length=32)
    indicator_value: float | None = None
    source_mode: str | None = Field(default=None, max_length=32)
    auxiliary: dict[str, Any] | None = None
    note: str | None = Field(default=None, max_length=500)


class HazardAssessmentOut(BaseModel):
    id: int
    hazard_type: str
    city_code: str
    city_name: str
    valid_date: date
    indicator_name: str
    indicator_unit: str
    indicator_value: float
    risk_level: str | None
    threshold_code: str
    source_mode: str
    payload_json: dict[str, Any]
    created_at: datetime


# ---- warnings ----
class WarningCreate(BaseModel):
    hazard_type: str = "RAINSTORM"
    city_code: str | None = None
    valid_date: date | None = None
    threshold_code: str | None = None
    hazard_assessment_id: int | None = None
    title: str = Field(max_length=200)
    area_text: str = Field(max_length=500)
    impact_text: str | None = Field(default=None, max_length=2000)
    # 列是 TEXT（65,535 字节）。中文按 utf8mb4 占 3 字节，20,000 字符留有余量；
    # 不设上限时超长输入要到 flush 才触发 MySQL 1406，变成 500 而不是 422
    reasoning_text: str = Field(max_length=20000)

    @model_validator(mode="after")
    def _validate_source_binding(self) -> "WarningCreate":
        if self.hazard_type not in KEY_HAZARD_CODES:
            raise ValueError("仅支持重点灾种生成正式预警")
        if self.hazard_assessment_id is None:
            if self.hazard_type != "RAINSTORM":
                raise ValueError("非暴雨重点灾种必须提供 hazard_assessment_id")
            if not self.city_code or self.valid_date is None or not self.threshold_code:
                raise ValueError("暴雨预警必须提供 city_code、valid_date 与 threshold_code")
        return self

    @field_validator("title", "area_text", "reasoning_text")
    @classmethod
    def _strip_required(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("必填字段不能为空")
        return v

    @field_validator("impact_text")
    @classmethod
    def _strip_optional(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("reasoning_text")
    @classmethod
    def _reasoning_fits_text(cls, v: str) -> str:
        # max_length 按字符计，TEXT 列按 UTF-8 字节计：4 字节字符（emoji/扩展区）
        # 在 20,000 字符时仍可能超过 65,535 字节，到 flush 才变成 500。
        if len(v.encode("utf-8")) > 65535:
            raise ValueError("reasoning_text 超出 TEXT 列容量（65,535 字节）")
        return v


class WarningUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    area_text: str | None = Field(default=None, max_length=500)
    impact_text: str | None = Field(default=None, max_length=2000)
    reasoning_text: str | None = Field(default=None, max_length=20000)

    @field_validator("title", "area_text", "reasoning_text")
    @classmethod
    def _strip_required_if_provided(cls, v: str | None) -> str | None:
        # 字段被显式提供时必须非空；未提供时校验器不会执行，保持“不修改”
        if v is None:
            raise ValueError("必填字段不能为空")
        v = v.strip()
        if not v:
            raise ValueError("必填字段不能为空")
        return v

    @field_validator("impact_text")
    @classmethod
    def _strip_optional_update(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("reasoning_text")
    @classmethod
    def _reasoning_fits_text_update(cls, v: str | None) -> str | None:
        if v is not None and len(v.encode("utf-8")) > 65535:
            raise ValueError("reasoning_text 超出 TEXT 列容量（65,535 字节）")
        return v


class ReviewRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    # 批准可不填意见；驳回必须填写（在端点内校验）
    comment: str = Field(default="", max_length=1000)

    @field_validator("comment")
    @classmethod
    def _strip_comment(cls, v: str) -> str:
        return v.strip()


class FeedbackRequest(BaseModel):
    response_status: Literal["RECEIVED", "PROCESSING", "COMPLETED"]
    content: str = Field(max_length=2000)

    @field_validator("content")
    @classmethod
    def _strip_content(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("反馈内容不能为空")
        return v


class WarningOut(BaseModel):
    public_id: str
    hazard_type: str
    hazard_assessment_id: int | None = None
    status: str
    title: str
    area_text: str
    impact_text: str | None
    reasoning_text: str
    city_code: str
    city_name: str | None = None
    valid_date: date
    risk_level: str | None
    fused_mm: float
    indicator_name: str | None = None
    indicator_unit: str | None = None
    indicator_value: float | None = None
    version_no: int
    created_by: str
    submitted_at: datetime | None
    approved_at: datetime | None
    published_at: datetime | None
    withdrawn_at: datetime | None


class WarningDetailOut(WarningOut):
    # 融合追溯：四模式输入、基线、代理标签与数据集版本（旧预警无输入明细时 models 为空）
    baseline_mm: float | None
    proxy_label_mm: float | None
    dataset_version: str | None
    models: list[ModelValue]
    assessment: HazardAssessmentOut | None = None


class ReviewOut(BaseModel):
    decision: str
    comment: str
    reviewer: str
    created_at: datetime


class FeedbackOut(BaseModel):
    response_status: str
    content: str
    created_by: str
    created_at: datetime


class AuditOut(BaseModel):
    id: int
    actor_id: int | None
    actor_role: str | None
    action: str
    resource_type: str
    resource_id: str | None
    result: str
    reason: str | None
    ip_address: str | None
    created_at: datetime


# ---- 通知与订阅 ----
HAZARD_CODES = frozenset(h["code"] for h in HAZARDS)
CITY_CODES = frozenset(CITIES)


class NotificationOut(BaseModel):
    id: int
    kind: str
    title: str
    body: str
    resource_type: str
    resource_id: str
    read_at: datetime | None
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    total: int
    page: int
    page_size: int


class SubscriptionCreate(BaseModel):
    """``hazard_type='*'`` / ``city_code=''`` 表示该维度不限。"""

    hazard_type: str = ALL_HAZARDS
    city_code: str = ALL_CITIES

    @field_validator("hazard_type")
    @classmethod
    def known_hazard(cls, value: str) -> str:
        if value != ALL_HAZARDS and value not in HAZARD_CODES:
            raise ValueError("未知灾种")
        return value

    @field_validator("city_code")
    @classmethod
    def known_city(cls, value: str) -> str:
        if value != ALL_CITIES and value not in CITY_CODES:
            raise ValueError("未知城市")
        return value


class SubscriptionOut(BaseModel):
    id: int
    hazard_type: str
    city_code: str
    created_at: datetime


# ---- 响应任务 ----
class ResponseTaskOut(BaseModel):
    id: int
    warning_public_id: str
    warning_title: str
    assignee: str
    status: str
    due_at: datetime
    acked_at: datetime | None
    completed_at: datetime | None
    escalated_at: datetime | None
    escalation_level: int
    note: str | None
    # 由服务端按「未完成且已过时限」计算，前端不重复判断
    overdue: bool
    created_at: datetime


class TaskCompleteRequest(BaseModel):
    note: str = Field(default="", max_length=1000)

    @field_validator("note")
    @classmethod
    def _strip_note(cls, value: str) -> str:
        return value.strip()


# ---- live forecast runs ----
class LiveForecastRunCreate(BaseModel):
    city_code: str | None = Field(default=None, max_length=32)
    city_name: str | None = Field(default=None, max_length=64)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    days: int = Field(default=5, ge=1, le=7)
    fusion_strategy: Literal["equal_mean", "skill_weighted", "custom_weights"] = "equal_mean"
    weights: dict[str, float] | None = None
