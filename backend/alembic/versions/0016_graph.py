"""Relationship graph projection: versioned nodes and edges with an atomic active pointer (FR-402..FR-404).

Revision ID: 0016_graph
Revises: 0015_screening

ADR-003: the graph is relational. A refresh builds a whole new version and flips
the active flag in the same transaction, so a reader never sees a half-built graph.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0016_graph"
down_revision = "0015_screening"
branch_labels = None
depends_on = None


def _uuid_pk() -> sa.Column:
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def upgrade() -> None:
    op.create_table(
        "graph_version",
        _uuid_pk(),
        sa.Column("version", sa.Integer(), nullable=False, unique=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("refreshed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("node_count", sa.Integer(), nullable=False),
        sa.Column("edge_count", sa.Integer(), nullable=False),
        sa.Column("parameters", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("built_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
    )
    op.create_index("uq_graph_one_active", "graph_version", ["is_active"], unique=True, postgresql_where=sa.text("is_active"))

    op.create_table(
        "graph_node",
        _uuid_pk(),
        sa.Column("graph_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("graph_version.id"), nullable=False),
        sa.Column("node_key", sa.String(), nullable=False),
        sa.Column("node_type", sa.String(), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer.id"), nullable=True),
        sa.Column("component_id", sa.Integer(), nullable=False),
        sa.Column("component_size", sa.Integer(), nullable=False),
        sa.Column("attrs", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.UniqueConstraint("graph_version_id", "node_key", name="uq_graph_node_key"),
        sa.CheckConstraint("node_type IN ('CUSTOMER','ACCOUNT','DEVICE','COUNTERPARTY')", name="ck_graph_node_type"),
    )
    op.create_index("ix_graph_node_customer", "graph_node", ["graph_version_id", "customer_id"])

    op.create_table(
        "graph_edge",
        _uuid_pk(),
        sa.Column("graph_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("graph_version.id"), nullable=False),
        sa.Column("from_key", sa.String(), nullable=False),
        sa.Column("to_key", sa.String(), nullable=False),
        sa.Column("edge_type", sa.String(), nullable=False),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=True),
        sa.Column("occurrence_count", sa.Integer(), nullable=False),
        sa.Column("weight", sa.Numeric(4, 3), nullable=False),
        sa.Column("specificity_flag", sa.String(), nullable=False, server_default="SPECIFIC"),
        sa.Column("attrs", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.CheckConstraint("edge_type IN ('OWNS_ACCOUNT','USED_DEVICE','TRANSACTED_WITH')", name="ck_graph_edge_type"),
        sa.CheckConstraint("specificity_flag IN ('SPECIFIC','LOW_SPECIFICITY')", name="ck_graph_edge_specificity"),
    )
    # Both directions are traversed, so both are indexed (TRD §7.3).
    op.create_index("ix_graph_edge_from", "graph_edge", ["graph_version_id", "from_key", "edge_type"])
    op.create_index("ix_graph_edge_to", "graph_edge", ["graph_version_id", "to_key", "edge_type"])


def downgrade() -> None:
    op.drop_table("graph_edge")
    op.drop_table("graph_node")
    op.drop_table("graph_version")
