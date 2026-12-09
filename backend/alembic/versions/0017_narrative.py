"""AI narrative drafts, grounding flags and the append-only AI usage log (FR-901..FR-906).

Revision ID: 0017_narrative
Revises: 0016_graph

What the model saw (package) and what it produced (generated sections) can never
be rewritten after creation, and every request leaves a log row that cannot be
changed or deleted, including refusals, fallbacks and rejected drafts.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0017_narrative"
down_revision = "0016_graph"
branch_labels = None
depends_on = None

STATES = ("UNDER_HUMAN_REVIEW", "APPROVED_INTO_CASE", "EDITED_AND_APPROVED", "REJECTED_DISCARDED")


def _uuid_pk() -> sa.Column:
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def upgrade() -> None:
    state = postgresql.ENUM(*STATES, name="narrative_state", create_type=False)
    state.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "narrative",
        _uuid_pk(),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("case.id"), nullable=False, index=True),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("model_id", sa.String(), nullable=True),
        sa.Column("package", postgresql.JSONB(), nullable=False),
        sa.Column("package_hash", sa.String(64), nullable=False),
        sa.Column("generated_sections", postgresql.JSONB(), nullable=False),
        sa.Column("edited_sections", postgresql.JSONB(), nullable=True),
        sa.Column("state", state, nullable=False, server_default="UNDER_HUMAN_REVIEW", index=True),
        sa.Column("decided_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decision_rationale", sa.String(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("provider IN ('LLM','TEMPLATE')", name="ck_narrative_provider"),
        # Nothing leaves review without a named human (NG-03, AI-G13).
        sa.CheckConstraint("state = 'UNDER_HUMAN_REVIEW' OR decided_by IS NOT NULL", name="ck_narrative_decided_by_human"),
        sa.CheckConstraint("state <> 'EDITED_AND_APPROVED' OR edited_sections IS NOT NULL", name="ck_narrative_edit_present"),
        sa.CheckConstraint("state <> 'REJECTED_DISCARDED' OR length(decision_rationale) >= 20", name="ck_narrative_reject_reason"),
    )
    # AI-G14: the package and the generated text are fixed once stored; edits live in edited_sections.
    op.execute(
        """
        CREATE FUNCTION narrative_immutable_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.package IS DISTINCT FROM OLD.package
               OR NEW.package_hash IS DISTINCT FROM OLD.package_hash
               OR NEW.generated_sections IS DISTINCT FROM OLD.generated_sections
               OR NEW.case_id IS DISTINCT FROM OLD.case_id
               OR NEW.requested_by IS DISTINCT FROM OLD.requested_by
               OR NEW.provider IS DISTINCT FROM OLD.provider THEN
                RAISE EXCEPTION 'NARRATIVE_IMMUTABLE: package and generated text cannot be changed';
            END IF;
            IF OLD.state <> 'UNDER_HUMAN_REVIEW' THEN
                RAISE EXCEPTION 'NARRATIVE_IMMUTABLE: a decided narrative cannot be changed';
            END IF;
            RETURN NEW;
        END $$;
        """
    )
    op.execute("CREATE TRIGGER narrative_immutable BEFORE UPDATE ON narrative FOR EACH ROW EXECUTE FUNCTION narrative_immutable_guard()")

    op.create_table(
        "narrative_flag",
        _uuid_pk(),
        sa.Column("narrative_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("narrative.id"), nullable=False, index=True),
        sa.Column("section_index", sa.Integer(), nullable=False),
        sa.Column("paragraph_index", sa.Integer(), nullable=False),
        sa.Column("flag_type", sa.String(), nullable=False),
        sa.Column("extracted_value", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False, server_default="OPEN"),
        sa.Column("resolved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "flag_type IN ('UNSUPPORTED_ENTITY','UNSUPPORTED_AMOUNT','UNSUPPORTED_DATE','UNSUPPORTED_REFERENCE',"
            "'MISSING_CITATION','PROHIBITED_CONCLUSION','NON_APPROVED_VOCABULARY')",
            name="ck_narrative_flag_type",
        ),
        sa.CheckConstraint("state IN ('OPEN','ACCEPTED_PARAPHRASE','RESOLVED_BY_EDIT')", name="ck_narrative_flag_state"),
        sa.CheckConstraint("state = 'OPEN' OR resolved_by IS NOT NULL", name="ck_narrative_flag_resolver"),
    )

    op.create_table(
        "ai_usage_log",
        _uuid_pk(),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        # Plain ids, like audit_log: the usage log is a historical record and must outlive the rows it describes.
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("narrative_id", postgresql.UUID(as_uuid=True), nullable=True, index=True),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("provider", sa.String(), nullable=True),
        sa.Column("model_id", sa.String(), nullable=True),
        sa.Column("parameters", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("package_hash", sa.String(64), nullable=True),
        sa.Column("prompt_text", sa.Text(), nullable=True),
        sa.Column("response_text", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("outcome", sa.String(), nullable=False),
        sa.Column("fallback_used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("fallback_reason", sa.String(), nullable=True),
        sa.Column("flags_raised", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("detail", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "event_type IN ('REFUSED','GENERATED','FALLBACK_USED','EDITED','FLAG_RESOLVED','APPROVED','REJECTED')",
            name="ck_ai_usage_event_type",
        ),
    )
    op.execute(
        """
        CREATE FUNCTION ai_usage_log_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'AI_USAGE_LOG_IMMUTABLE: the AI usage log is append-only';
        END $$;
        """
    )
    op.execute("CREATE TRIGGER ai_usage_log_no_change BEFORE UPDATE OR DELETE ON ai_usage_log FOR EACH ROW EXECUTE FUNCTION ai_usage_log_append_only()")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS ai_usage_log_no_change ON ai_usage_log")
    op.execute("DROP FUNCTION IF EXISTS ai_usage_log_append_only()")
    op.drop_table("ai_usage_log")
    op.drop_table("narrative_flag")
    op.execute("DROP TRIGGER IF EXISTS narrative_immutable ON narrative")
    op.execute("DROP FUNCTION IF EXISTS narrative_immutable_guard()")
    op.drop_table("narrative")
    op.execute("DROP TYPE IF EXISTS narrative_state")
