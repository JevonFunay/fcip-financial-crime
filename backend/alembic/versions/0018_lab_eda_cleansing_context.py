"""Add EDA report, cleansing configuration, and Fraud/AML context type to lab_dataset.

Revision ID: 0018_lab_eda_cleansing_context
Revises: 0017_narrative
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0018_lab_eda_cleansing_context"
down_revision = "0017_narrative"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lab_dataset", sa.Column("eda_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("lab_dataset", sa.Column("cleansing_config", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column(
        "lab_dataset",
        sa.Column("context_type", sa.String(), nullable=False, server_default="FRAUD"),
    )


def downgrade() -> None:
    op.drop_column("lab_dataset", "context_type")
    op.drop_column("lab_dataset", "cleansing_config")
    op.drop_column("lab_dataset", "eda_report")
