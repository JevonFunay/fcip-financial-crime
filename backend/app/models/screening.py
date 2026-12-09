"""Screening tables (FR-501..FR-508). Migration 0015 holds the guarantees."""
import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, Enum as SAEnum, ForeignKey, Integer, Numeric, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database import Base


class ScreeningState(str, enum.Enum):
    """FRD §5.7 — the only words screening output may use."""
    POTENTIAL_MATCH = "POTENTIAL_MATCH"
    UNDER_REVIEW = "UNDER_REVIEW"
    POSSIBLE_MATCH = "POSSIBLE_MATCH"
    CONFIRMED_MATCH = "CONFIRMED_MATCH"
    DISMISSED_NO_MATCH = "DISMISSED_NO_MATCH"


class WatchlistVersion(Base):
    __tablename__ = "watchlist_version"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    version: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    label: Mapped[str | None] = mapped_column(String, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    source_file_name: Mapped[str] = mapped_column(String, nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    synthetic_declaration: Mapped[bool] = mapped_column(Boolean, nullable=False)
    loaded_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class WatchlistRecord(Base):
    __tablename__ = "watchlist_record"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    watchlist_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("watchlist_version.id"), nullable=False)
    list_record_id: Mapped[str] = mapped_column(String, nullable=False)
    list_type: Mapped[str] = mapped_column(String, nullable=False)
    primary_name: Mapped[str] = mapped_column(String, nullable=False)
    aliases: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    nationality: Mapped[str | None] = mapped_column(String(2), nullable=True)
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    position_or_role: Mapped[str | None] = mapped_column(String, nullable=True)
    note: Mapped[str | None] = mapped_column(String, nullable=True)


class ScreeningRun(Base):
    __tablename__ = "screening_run"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    watchlist_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("watchlist_version.id"), nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String, nullable=False)
    threshold: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    secondary_weight: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    started_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    in_scope: Mapped[int] = mapped_column(Integer, nullable=False)
    screened: Mapped[int] = mapped_column(Integer, nullable=False)
    not_screenable: Mapped[int] = mapped_column(Integer, nullable=False)
    new_potential_matches: Mapped[int] = mapped_column(Integer, nullable=False)


class ScreeningParty(Base):
    __tablename__ = "screening_party"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("screening_run.id"), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("customer.id"), nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    reason: Mapped[str | None] = mapped_column(String, nullable=True)
    potential_match_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ScreeningResult(Base):
    __tablename__ = "screening_result"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    correlation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("customer.id"), nullable=False)
    watchlist_record_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("watchlist_record.id"), nullable=False)
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("screening_run.id"), nullable=False)
    list_version: Mapped[int] = mapped_column(Integer, nullable=False)
    list_record_id: Mapped[str] = mapped_column(String, nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String, nullable=False)
    threshold_applied: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    combined_score: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    name_score: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    secondary_score: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)
    matched_attributes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    differing_attributes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    high_frequency_name_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    state: Mapped[ScreeningState] = mapped_column(
        SAEnum(ScreeningState, name="screening_state", create_type=False), nullable=False, default=ScreeningState.POTENTIAL_MATCH
    )
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    escalated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    review_rationale: Mapped[str | None] = mapped_column(String, nullable=True)
    discriminating_attribute: Mapped[str | None] = mapped_column(String, nullable=True)
    confirmation_evidence_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("evidence.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
