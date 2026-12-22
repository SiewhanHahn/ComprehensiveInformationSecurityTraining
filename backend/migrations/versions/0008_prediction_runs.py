"""add prediction_runs table for dynamic live forecast closed loop

Revision ID: 0008_prediction_runs
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0008_prediction_runs"
down_revision: Union[str, None] = "0007_multi_hazard_support"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BIGINT = mysql.BIGINT(unsigned=True)
DT = mysql.DATETIME(fsp=6)


def upgrade() -> None:
    op.create_table(
        "prediction_runs",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(26), unique=True, nullable=False),
        sa.Column("city_code", sa.String(32), nullable=False),
        sa.Column("city_name", sa.String(64), nullable=False),
        sa.Column("latitude", sa.Numeric(9, 4), nullable=False),
        sa.Column("longitude", sa.Numeric(9, 4), nullable=False),
        sa.Column("forecast_days", sa.SmallInteger(), nullable=False),
        sa.Column("fusion_strategy", sa.String(32), nullable=False),
        sa.Column("weights_json", mysql.JSON(), nullable=False),
        sa.Column("data_source", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default=sa.text("'PREDICTED'")),
        sa.Column("fetch_latency_ms", sa.Integer(), nullable=True),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("provenance_json", mysql.JSON(), nullable=False),
        sa.Column("result_json", mysql.JSON(), nullable=False),
        sa.Column("verification_json", mysql.JSON(), nullable=True),
        sa.Column("verified_at", DT, nullable=True),
        sa.Column("created_by", BIGINT, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", DT, nullable=False, server_default=sa.text("CURRENT_TIMESTAMP(6)")),
    )
    op.create_index("idx_prediction_runs_created", "prediction_runs", ["created_at"])
    op.create_index("idx_prediction_runs_city", "prediction_runs", ["city_code", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_prediction_runs_city", table_name="prediction_runs")
    op.drop_index("idx_prediction_runs_created", table_name="prediction_runs")
    op.drop_table("prediction_runs")
