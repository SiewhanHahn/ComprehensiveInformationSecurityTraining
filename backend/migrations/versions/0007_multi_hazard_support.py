"""add hazard_assessments table, warning multi-hazard columns, and 8-hazard thresholds

Revision ID: 0007_multi_hazard_support
"""

from decimal import Decimal
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

from backend.app.hazards import HAZARDS

revision: str = "0007_multi_hazard_support"
down_revision: Union[str, None] = "0006_idx_users_active"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BIGINT = mysql.BIGINT(unsigned=True)
DT = mysql.DATETIME(fsp=6)


def upgrade() -> None:
    op.create_table(
        "hazard_assessments",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column("hazard_type", sa.String(32), nullable=False),
        sa.Column("city_code", sa.String(32), nullable=False),
        sa.Column("city_name", sa.String(64), nullable=False),
        sa.Column("valid_date", sa.Date(), nullable=False),
        sa.Column("indicator_name", sa.String(64), nullable=False),
        sa.Column("indicator_unit", sa.String(16), nullable=False),
        sa.Column("indicator_value", sa.Numeric(10, 3), nullable=False),
        sa.Column("risk_level", sa.String(16), nullable=True),
        sa.Column("threshold_code", sa.String(32), nullable=False),
        sa.Column("source_mode", sa.String(32), nullable=False),
        sa.Column("payload_json", mysql.JSON(), nullable=False),
        sa.Column("created_by", BIGINT, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", DT, nullable=False, server_default=sa.text("CURRENT_TIMESTAMP(6)")),
    )
    op.create_index(
        "idx_hazard_assessments_type_date",
        "hazard_assessments",
        ["hazard_type", "valid_date"],
    )

    op.alter_column(
        "warnings",
        "warning_result_id",
        existing_type=BIGINT,
        nullable=True,
    )
    op.add_column("warnings", sa.Column("hazard_assessment_id", BIGINT, nullable=True))
    op.create_foreign_key(
        "fk_warnings_hazard_assessment",
        "warnings",
        "hazard_assessments",
        ["hazard_assessment_id"],
        ["id"],
    )
    op.create_index("idx_warnings_hazard_type", "warnings", ["hazard_type"])

    conn = op.get_bind()
    stmt = sa.text(
        "INSERT IGNORE INTO warning_thresholds (hazard_type, code, threshold_mm, level, is_active) "
        "VALUES (:hazard_type, :code, :threshold_mm, :level, 1)"
    )
    for spec in HAZARDS:
        for t in spec["thresholds"]:
            conn.execute(
                stmt,
                {
                    "hazard_type": spec["code"],
                    "code": t["code"],
                    "threshold_mm": Decimal(str(t["value"])),
                    "level": t.get("level") or t["code"],
                },
            )


def downgrade() -> None:
    op.get_bind().execute(sa.text("DELETE FROM warning_thresholds WHERE hazard_type != 'RAINSTORM'"))
    op.drop_index("idx_warnings_hazard_type", table_name="warnings")
    op.drop_constraint("fk_warnings_hazard_assessment", "warnings", type_="foreignkey")
    op.drop_column("warnings", "hazard_assessment_id")
    op.alter_column(
        "warnings",
        "warning_result_id",
        existing_type=BIGINT,
        nullable=False,
    )
    op.drop_index("idx_hazard_assessments_type_date", table_name="hazard_assessments")
    op.drop_table("hazard_assessments")
