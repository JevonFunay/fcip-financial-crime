import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.narrative import NarrativeState


class Citation(BaseModel):
    type: str
    id: str


class ParagraphIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    citations: list[Citation] = []


class SectionIn(BaseModel):
    name: str
    paragraphs: list[ParagraphIn]


class EditRequest(BaseModel):
    sections: list[SectionIn]


class RejectRequest(BaseModel):
    rationale: str = Field(min_length=20, max_length=2000)


class ApproveRequest(BaseModel):
    rationale: str | None = Field(default=None, max_length=2000)


class FlagOut(BaseModel):
    id: uuid.UUID
    section_index: int
    paragraph_index: int
    flag_type: str
    extracted_value: str
    state: str
    resolved_by_email: str | None
    resolved_at: datetime | None


class NarrativeOut(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    state: NarrativeState
    provider: str
    model_id: str | None
    # Shown on every unapproved draft and every export of one (AI-G05).
    banner: str | None
    provider_label: str
    sections: list[dict[str, Any]]
    generated_sections: list[dict[str, Any]]
    edited: bool
    flags: list[FlagOut]
    open_flag_count: int
    source_labels: dict[str, str]
    package_hash: str
    package: dict[str, Any]
    requested_by_email: str
    decided_by_email: str | None
    decision_rationale: str | None
    created_at: datetime
    decided_at: datetime | None


class NarrativeSummary(BaseModel):
    id: uuid.UUID
    state: NarrativeState
    provider: str
    banner: str | None
    open_flag_count: int
    requested_by_email: str
    created_at: datetime


class UsageLogEntry(BaseModel):
    id: uuid.UUID
    correlation_id: uuid.UUID
    case_id: uuid.UUID
    narrative_id: uuid.UUID | None
    event_type: str
    actor_email: str
    provider: str | None
    model_id: str | None
    outcome: str
    fallback_used: bool
    fallback_reason: str | None
    flags_raised: int
    latency_ms: int | None
    package_hash: str | None
    detail: dict[str, Any]
    created_at: datetime


class UsageLogResponse(BaseModel):
    items: list[UsageLogEntry]
    total: int
