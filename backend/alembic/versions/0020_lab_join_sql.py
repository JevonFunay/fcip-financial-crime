"""Add join_sql and inference_sql columns to lab_dataset for SQL-based multi-table merging.

Revision ID: 0020_lab_join_sql
Revises: 0019_lab_multitable_join
"""

from alembic import op
import sqlalchemy as sa

revision = "0020_lab_join_sql"
down_revision = "0019_lab_multitable_join"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lab_dataset", sa.Column("join_sql", sa.Text(), nullable=True))
    op.add_column("lab_dataset", sa.Column("inference_sql", sa.Text(), nullable=True))
    op.execute("""
        CREATE OR REPLACE FUNCTION guard_lab_dataset_contract() RETURNS trigger AS $$
        DECLARE
          is_multitable BOOLEAN := (
            OLD.source_files_meta IS NOT NULL
            AND jsonb_typeof(OLD.source_files_meta) = 'array'
            AND jsonb_array_length(OLD.source_files_meta) > 1
          );
          has_locked_history BOOLEAN := (
            EXISTS (SELECT 1 FROM lab_evaluation_protocol p WHERE p.source_file_sha256 = OLD.file_sha256)
            OR EXISTS (SELECT 1 FROM lab_run r WHERE r.dataset_id = OLD.id)
          );
          plan_or_sql_changed BOOLEAN := (
            NEW.join_plan IS DISTINCT FROM OLD.join_plan
            OR NEW.join_sql IS DISTINCT FROM OLD.join_sql
            OR NEW.inference_sql IS DISTINCT FROM OLD.inference_sql
          );
        BEGIN
          IF NEW.id IS DISTINCT FROM OLD.id
             OR NEW.source_files_meta IS DISTINCT FROM OLD.source_files_meta
          THEN RAISE EXCEPTION 'LAB_SOURCE_IMMUTABLE'; END IF;

          IF has_locked_history AND plan_or_sql_changed
          THEN RAISE EXCEPTION 'LAB_MAPPING_LOCKED'; END IF;

          IF ROW(NEW.file_sha256, NEW.raw_file, NEW.file_format, NEW.row_count,
                 NEW.file_size_bytes, NEW.columns, NEW.preview, NEW.suggestion)
             IS DISTINCT FROM
             ROW(OLD.file_sha256, OLD.raw_file, OLD.file_format, OLD.row_count,
                 OLD.file_size_bytes, OLD.columns, OLD.preview, OLD.suggestion)
          THEN
            IF NOT (is_multitable AND NOT has_locked_history AND plan_or_sql_changed)
            THEN RAISE EXCEPTION 'LAB_SOURCE_IMMUTABLE'; END IF;
          END IF;

          IF EXISTS (SELECT 1 FROM lab_evaluation_protocol p WHERE p.source_file_sha256 = OLD.file_sha256
             AND ((p.legacy_exposed AND ROW(NEW.mapping, NEW.validation) IS DISTINCT FROM ROW(OLD.mapping, OLD.validation))
               OR (NOT p.legacy_exposed AND (NEW.mapping IS DISTINCT FROM p.mapping_snapshot
                   OR (OLD.mapping IS NOT NULL AND ROW(NEW.mapping, NEW.validation) IS DISTINCT FROM ROW(OLD.mapping, OLD.validation))))))
          THEN RAISE EXCEPTION 'LAB_MAPPING_LOCKED'; END IF;
          RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)


def downgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION guard_lab_dataset_contract() RETURNS trigger AS $$
        DECLARE
          is_multitable BOOLEAN := (
            OLD.source_files_meta IS NOT NULL
            AND jsonb_typeof(OLD.source_files_meta) = 'array'
            AND jsonb_array_length(OLD.source_files_meta) > 1
          );
          has_locked_history BOOLEAN := (
            EXISTS (SELECT 1 FROM lab_evaluation_protocol p WHERE p.source_file_sha256 = OLD.file_sha256)
            OR EXISTS (SELECT 1 FROM lab_run r WHERE r.dataset_id = OLD.id)
          );
        BEGIN
          IF NEW.id IS DISTINCT FROM OLD.id
             OR NEW.source_files_meta IS DISTINCT FROM OLD.source_files_meta
          THEN RAISE EXCEPTION 'LAB_SOURCE_IMMUTABLE'; END IF;

          IF has_locked_history AND NEW.join_plan IS DISTINCT FROM OLD.join_plan
          THEN RAISE EXCEPTION 'LAB_MAPPING_LOCKED'; END IF;

          IF ROW(NEW.file_sha256, NEW.raw_file, NEW.file_format, NEW.row_count,
                 NEW.file_size_bytes, NEW.columns, NEW.preview, NEW.suggestion)
             IS DISTINCT FROM
             ROW(OLD.file_sha256, OLD.raw_file, OLD.file_format, OLD.row_count,
                 OLD.file_size_bytes, OLD.columns, OLD.preview, OLD.suggestion)
          THEN
            IF NOT (is_multitable AND NOT has_locked_history AND NEW.join_plan IS DISTINCT FROM OLD.join_plan)
            THEN RAISE EXCEPTION 'LAB_SOURCE_IMMUTABLE'; END IF;
          END IF;

          IF EXISTS (SELECT 1 FROM lab_evaluation_protocol p WHERE p.source_file_sha256 = OLD.file_sha256
             AND ((p.legacy_exposed AND ROW(NEW.mapping, NEW.validation) IS DISTINCT FROM ROW(OLD.mapping, OLD.validation))
               OR (NOT p.legacy_exposed AND (NEW.mapping IS DISTINCT FROM p.mapping_snapshot
                   OR (OLD.mapping IS NOT NULL AND ROW(NEW.mapping, NEW.validation) IS DISTINCT FROM ROW(OLD.mapping, OLD.validation))))))
          THEN RAISE EXCEPTION 'LAB_MAPPING_LOCKED'; END IF;
          RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.drop_column("lab_dataset", "inference_sql")
    op.drop_column("lab_dataset", "join_sql")
