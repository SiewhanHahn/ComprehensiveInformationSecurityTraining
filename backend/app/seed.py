"""幂等初始化：角色、数据源、教学阈值、演示账号，以及离线回放样本导入。

用法：python -m backend.app.seed [--sample data/sample/replay_sample.json]
演示账号密码从环境变量注入，不写死默认密码：
  DEMO_ADMIN_PASSWORD / DEMO_ANALYST_PASSWORD / DEMO_REVIEWER_PASSWORD / DEMO_VIEWER_PASSWORD
未设置对应密码时跳过该账号并打印提示。
"""

from __future__ import annotations

import argparse
import os
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .clock import utcnow as _now
from .db import SessionLocal
from .hazards import HAZARDS
from .models import DataSource, Role, User, UserRole, WarningThreshold
from .security import hash_password
from .services import ingest

ROLES = {
    "ADMIN": "系统管理员",
    "ANALYST": "气象分析员",
    "REVIEWER": "预警审核员",
    "VIEWER": "普通查看用户",
}

SOURCES = {
    "OPEN_METEO_PREVIOUS_RUNS": (
        "Open-Meteo Previous Runs",
        "FORECAST",
        "https://previous-runs-api.open-meteo.com/v1/forecast",
        "CC-BY 4.0",
    ),
    "OPEN_METEO_ERA5": (
        "Open-Meteo ERA5",
        "REANALYSIS",
        "https://archive-api.open-meteo.com/v1/archive",
        "CC-BY 4.0（再分析，代理标签）",
    ),
    "NOAA_GHCN_DAILY": (
        "NOAA GHCN-Daily",
        "OBSERVATION",
        "https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/",
        "公开数据，独立交叉验证",
    ),
}

THRESHOLDS = (
    ("MODERATE", Decimal("10"), "BLUE"),
    ("HEAVY", Decimal("25"), "YELLOW"),
    ("STORM", Decimal("50"), "ORANGE"),
)

DEMO_ACCOUNTS = (
    ("admin_demo", "系统管理员", "ADMIN", "DEMO_ADMIN_PASSWORD"),
    ("analyst_demo", "气象分析员", "ANALYST", "DEMO_ANALYST_PASSWORD"),
    ("reviewer_demo", "预警审核员", "REVIEWER", "DEMO_REVIEWER_PASSWORD"),
    ("viewer_demo", "普通查看用户", "VIEWER", "DEMO_VIEWER_PASSWORD"),
)


def seed_reference_data(session: Session) -> None:
    for code, name in ROLES.items():
        if session.scalar(select(Role).where(Role.code == code)) is None:
            session.add(Role(code=code, name=name, created_at=_now()))
    for code, (name, data_type, endpoint, license_note) in SOURCES.items():
        if session.scalar(select(DataSource).where(DataSource.code == code)) is None:
            session.add(
                DataSource(
                    code=code,
                    name=name,
                    data_type=data_type,
                    endpoint=endpoint,
                    license_note=license_note,
                    is_active=True,
                    created_at=_now(),
                )
            )
    for spec in HAZARDS:
        for t in spec["thresholds"]:
            code = t["code"]
            threshold_val = Decimal(str(t["value"]))
            level = t.get("level") or code
            exists = session.scalar(
                select(WarningThreshold).where(
                    WarningThreshold.hazard_type == spec["code"], WarningThreshold.code == code
                )
            )
            if exists is None:
                session.add(
                    WarningThreshold(
                        hazard_type=spec["code"],
                        code=code,
                        threshold_mm=threshold_val,
                        level=level,
                        is_active=True,
                    )
                )
    session.commit()


def seed_users(session: Session, *, sync_passwords: bool = False) -> None:
    for username, display_name, role_code, env_var in DEMO_ACCOUNTS:
        password = os.environ.get(env_var)
        if not password:
            print(f"[seed] 跳过账号 {username}（未设置 {env_var}）")
            continue
        role = session.scalar(select(Role).where(Role.code == role_code))
        if role is None:
            print(f"[seed] 跳过账号 {username}（角色 {role_code} 不存在）")
            continue
        user = session.scalar(select(User).where(User.username == username))
        if user is None:
            user = User(username=username, display_name=display_name, password_hash=hash_password(password), is_active=True)
            session.add(user)
            session.flush()
            session.add(UserRole(user_id=user.id, role_id=role.id, granted_at=_now()))
        else:
            # 默认只补齐角色关联：密码与启用状态归管理员管，
            # 每次 compose up 重跑 seed 时覆盖它们会悄悄撤销 UI 上的重置/停用。
            # 需要按 .env 重置演示账号时显式加 --sync-demo-passwords。
            if sync_passwords:
                user.password_hash = hash_password(password)
                user.is_active = True
                user.failed_login_count = 0
                user.locked_until = None
            session.execute(
                UserRole.__table__.insert().prefix_with("IGNORE").values(
                    user_id=user.id, role_id=role.id, granted_at=_now()
                )
            )
    session.commit()


def _source_id(session: Session, code: str) -> int:
    return session.scalar(select(DataSource.id).where(DataSource.code == code))


def import_sample(session: Session, path: Path) -> None:
    fc_source = _source_id(session, "OPEN_METEO_PREVIOUS_RUNS")
    obs_source = _source_id(session, "OPEN_METEO_ERA5")
    result = ingest.import_sample(session, path, fc_source, obs_source)
    if result.get("blocked") == "dataset_in_use":
        print("[seed] 同版本数据集已被预警引用，拒绝覆盖；请提升样本 version 后重导")
        return
    if result.get("unusable"):
        print("[seed] 样本没有可用的预报记录，已标记为 FAILED（不会遮蔽已有数据集）")
        return
    if not result["imported"]:
        print("[seed] 样本已导入或为空，跳过")
        return
    print(
        f"[seed] 导入 {result['forecast']} 条预报记录、{result['observation']} 条代理标签记录、"
        f"{result['issues']} 条质量问题"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", default="data/sample/replay_sample.json")
    parser.add_argument(
        "--sync-demo-passwords",
        action="store_true",
        help="按 .env 覆盖既有演示账号的密码与启用状态（默认只创建缺失账号）",
    )
    args = parser.parse_args()

    with SessionLocal() as session:
        seed_reference_data(session)
        seed_users(session, sync_passwords=args.sync_demo_passwords)
        import_sample(session, Path(args.sample))
    print("[seed] 完成")


if __name__ == "__main__":
    main()
