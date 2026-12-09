import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.models.screening import ScreeningState

MIN_RATIONALE = 20
DiscriminatingAttribute = Literal["date_of_birth", "country", "name", "other"]


class WatchlistVersionOut(BaseModel):
    id: uuid.UUID
    version: int
    label: str | None
    is_active: bool
    record_count: int
    source_file_name: str
    loaded_at: datetime
    synthetic: bool = True


class ScreeningRunOut(BaseModel):
    id: uuid.UUID
    list_version: int
    algorithm_version: str
    threshold: Decimal
    created_at: datetime
    in_scope: int
    screened: int
    not_screenable: int
    new_potential_matches: int


class NotScreenableParty(BaseModel):
    customer_id: uuid.UUID
    customer_ref: str
    full_name: str
    reason: str


class CoverageOut(BaseModel):
    run: ScreeningRunOut | None
    # in_scope = screened + not_screenable, per FR-507 AC1.
    by_state: dict[ScreeningState, int]
    not_screenable_parties: list[NotScreenableParty]
    open_potential_matches: int
    notice: str
    list_label: str


class ListRecordOut(BaseModel):
    list_record_id: str
    list_type: str
    primary_name: str
    aliases: list[str]
    date_of_birth: date | None
    nationality: str | None
    country: str | None
    position_or_role: str | None
    note: str | None


class PartyOut(BaseModel):
    customer_id: uuid.UUID
    customer_ref: str
    full_name: str
    date_of_birth: date | None
    country: str | None


class ResultSummary(BaseModel):
    id: uuid.UUID
    state: ScreeningState
    party: PartyOut
    list_record_id: str
    list_type: str
    list_primary_name: str
    list_version: int
    combined_score: Decimal
    high_frequency_name_flag: bool
    created_at: datetime


class ResultListResponse(BaseModel):
    items: list[ResultSummary]
    total: int
    limit: int
    offset: int
    notice: str
    list_label: str


class PriorDecision(BaseModel):
    result_id: uuid.UUID
    state: ScreeningState
    list_version: int
    rationale: str | None
    discriminating_attribute: str | None
    decided_at: datetime | None


class EligibleEvidence(BaseModel):
    id: uuid.UUID
    case_number: str
    file_name: str
    description: str | None


class ResultDetail(BaseModel):
    id: uuid.UUID
    correlation_id: uuid.UUID
    state: ScreeningState
    party: PartyOut
    list_record: ListRecordOut
    list_version: int
    algorithm_version: str
    threshold_applied: Decimal
    combined_score: Decimal
    name_score: Decimal
    secondary_score: Decimal | None
    matched_attributes: list[str]
    differing_attributes: list[str]
    high_frequency_name_flag: bool
    reviewer_email: str | None
    escalated_by_email: str | None
    decided_by_email: str | None
    confirmed_by_email: str | None
    review_rationale: str | None
    discriminating_attribute: str | None
    confirmation_evidence_id: uuid.UUID | None
    decided_at: datetime | None
    created_at: datetime
    # A confirmed result with no case yet leaves a task for a human (FR-504), never a case.
    needs_case: bool
    prior_decisions: list[PriorDecision]
    eligible_evidence: list[EligibleEvidence]
    notice: str
    list_label: str


class DismissRequest(BaseModel):
    discriminating_attribute: DiscriminatingAttribute
    rationale: str = Field(min_length=MIN_RATIONALE, max_length=2000)


class EscalateRequest(BaseModel):
    rationale: str = Field(min_length=MIN_RATIONALE, max_length=2000)


class ConfirmRequest(BaseModel):
    rationale: str = Field(min_length=MIN_RATIONALE, max_length=2000)
    evidence_id: uuid.UUID
