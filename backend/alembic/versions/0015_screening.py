"""Screening: synthetic watchlist versions, runs, coverage and potential matches (FR-501..FR-508).

Revision ID: 0015_screening
Revises: 0014_lab_evaluation_lock

The guarantees live in the database (TRD §10.4, SM-06): a result can only be
created as POTENTIAL_MATCH, and CONFIRMED_MATCH needs a human confirmer, an
evidence item and a confirmer different from the person who escalated it.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0015_screening"
down_revision = "0014_lab_evaluation_lock"
branch_labels = None
depends_on = None

STATES = ("POTENTIAL_MATCH", "UNDER_REVIEW", "POSSIBLE_MATCH", "CONFIRMED_MATCH", "DISMISSED_NO_MATCH")


def _uuid_pk() -> sa.Column:
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def upgrade() -> None:
    screening_state = postgresql.ENUM(*STATES, name="screening_state", create_type=False)
    screening_state.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "watchlist_version",
        _uuid_pk(),
        sa.Column("version", sa.Integer(), nullable=False, unique=True),
        sa.Column("label", sa.String(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("record_count", sa.Integer(), nullable=False),
        sa.Column("source_file_name", sa.String(), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        # FR-501 / BR-501.1: only synthetic lists may exist in the platform.
        sa.Column("synthetic_declaration", sa.Boolean(), nullable=False),
        sa.Column("loaded_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("loaded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("synthetic_declaration IS TRUE", name="ck_watchlist_synthetic"),
    )
    op.create_index("uq_watchlist_one_active", "watchlist_version", ["is_active"], unique=True, postgresql_where=sa.text("is_active"))

    op.create_table(
        "watchlist_record",
        _uuid_pk(),
        sa.Column("watchlist_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("watchlist_version.id"), nullable=False, index=True),
        sa.Column("list_record_id", sa.String(), nullable=False),
        sa.Column("list_type", sa.String(), nullable=False),
        sa.Column("primary_name", sa.String(), nullable=False),
        sa.Column("aliases", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("nationality", sa.String(2), nullable=True),
        sa.Column("country", sa.String(2), nullable=True),
        sa.Column("position_or_role", sa.String(), nullable=True),
        sa.Column("note", sa.String(), nullable=True),
        sa.UniqueConstraint("watchlist_version_id", "list_record_id", name="uq_watchlist_record_in_version"),
        sa.CheckConstraint("list_type IN ('SANCTIONS_SYNTHETIC','PEP_SYNTHETIC','INTERNAL_WATCH')", name="ck_watchlist_list_type"),
    )

    op.create_table(
        "screening_run",
        _uuid_pk(),
        sa.Column("watchlist_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("watchlist_version.id"), nullable=False, index=True),
        sa.Column("algorithm_version", sa.String(), nullable=False),
        sa.Column("threshold", sa.Numeric(4, 3), nullable=False),
        sa.Column("secondary_weight", sa.Numeric(4, 3), nullable=False),
        sa.Column("started_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("in_scope", sa.Integer(), nullable=False),
        sa.Column("screened", sa.Integer(), nullable=False),
        sa.Column("not_screenable", sa.Integer(), nullable=False),
        sa.Column("new_potential_matches", sa.Integer(), nullable=False),
        # FR-507: coverage must reconcile exactly.
        sa.CheckConstraint("in_scope = screened + not_screenable", name="ck_screening_run_coverage"),
    )

    op.create_table(
        "screening_party",
        _uuid_pk(),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("screening_run.id"), nullable=False, index=True),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer.id"), nullable=False, index=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=True),
        sa.Column("potential_match_count", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("run_id", "customer_id", name="uq_screening_party_run_customer"),
        sa.CheckConstraint("status IN ('SCREENED','NOT_SCREENABLE')", name="ck_screening_party_status"),
        sa.CheckConstraint("status <> 'NOT_SCREENABLE' OR reason IS NOT NULL", name="ck_screening_party_reason"),
    )

    op.create_table(
        "screening_result",
        _uuid_pk(),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer.id"), nullable=False, index=True),
        sa.Column("watchlist_record_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("watchlist_record.id"), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("screening_run.id"), nullable=False),
        sa.Column("list_version", sa.Integer(), nullable=False),
        sa.Column("list_record_id", sa.String(), nullable=False),
        sa.Column("algorithm_version", sa.String(), nullable=False),
        sa.Column("threshold_applied", sa.Numeric(4, 3), nullable=False),
        sa.Column("combined_score", sa.Numeric(4, 3), nullable=False),
        sa.Column("name_score", sa.Numeric(4, 3), nullable=False),
        sa.Column("secondary_score", sa.Numeric(4, 3), nullable=True),
        sa.Column("matched_attributes", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("differing_attributes", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("high_frequency_name_flag", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("state", screening_state, nullable=False, server_default="POTENTIAL_MATCH", index=True),
        sa.Column("reviewer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("escalated_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decided_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("confirmed_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("review_rationale", sa.String(), nullable=True),
        sa.Column("discriminating_attribute", sa.String(), nullable=True),
        sa.Column("confirmation_evidence_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("evidence.id"), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("customer_id", "watchlist_record_id", name="uq_screening_result_pair"),
        # SM-06 and the two-person rule (FRD §5.7, §10.3), enforced by the database.
        sa.CheckConstraint(
            "state <> 'CONFIRMED_MATCH' OR (confirmed_by IS NOT NULL AND confirmation_evidence_id IS NOT NULL "
            "AND escalated_by IS NOT NULL AND confirmed_by <> escalated_by AND length(review_rationale) >= 20)",
            name="ck_screening_confirmed_needs_second_human",
        ),
        sa.CheckConstraint(
            "state <> 'POSSIBLE_MATCH' OR (escalated_by IS NOT NULL AND length(review_rationale) >= 20)",
            name="ck_screening_possible_needs_rationale",
        ),
        sa.CheckConstraint(
            "state <> 'DISMISSED_NO_MATCH' OR (decided_by IS NOT NULL AND discriminating_attribute IS NOT NULL "
            "AND length(review_rationale) >= 20)",
            name="ck_screening_dismissed_needs_attribute",
        ),
    )

    # SM-06: the platform itself may only ever create a POTENTIAL_MATCH.
    op.execute(
        """
        CREATE FUNCTION screening_create_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.state <> 'POTENTIAL_MATCH' THEN
                RAISE EXCEPTION 'SCREENING_CREATE_STATE: a screening result is created only as POTENTIAL_MATCH';
            END IF;
            RETURN NEW;
        END $$;
        """
    )
    op.execute(
        "CREATE TRIGGER screening_result_create_guard BEFORE INSERT ON screening_result "
        "FOR EACH ROW EXECUTE FUNCTION screening_create_guard()"
    )
    # Scores and the list/algorithm/threshold that produced them never change afterwards.
    op.execute(
        """
        CREATE FUNCTION screening_immutable_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.combined_score IS DISTINCT FROM OLD.combined_score
               OR NEW.name_score IS DISTINCT FROM OLD.name_score
               OR NEW.threshold_applied IS DISTINCT FROM OLD.threshold_applied
               OR NEW.algorithm_version IS DISTINCT FROM OLD.algorithm_version
               OR NEW.list_version IS DISTINCT FROM OLD.list_version
               OR NEW.customer_id IS DISTINCT FROM OLD.customer_id THEN
                RAISE EXCEPTION 'SCREENING_IMMUTABLE: score, threshold, algorithm and list version are fixed';
            END IF;
            RETURN NEW;
        END $$;
        """
    )
    op.execute(
        "CREATE TRIGGER screening_result_immutable_guard BEFORE UPDATE ON screening_result "
        "FOR EACH ROW EXECUTE FUNCTION screening_immutable_guard()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS screening_result_immutable_guard ON screening_result")
    op.execute("DROP TRIGGER IF EXISTS screening_result_create_guard ON screening_result")
    op.execute("DROP FUNCTION IF EXISTS screening_immutable_guard()")
    op.execute("DROP FUNCTION IF EXISTS screening_create_guard()")
    for table in ("screening_result", "screening_party", "screening_run", "watchlist_record", "watchlist_version"):
        op.drop_table(table)
    op.execute("DROP TYPE IF EXISTS screening_state")
