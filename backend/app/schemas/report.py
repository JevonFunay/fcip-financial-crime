import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import CaseStatus


class CaseReportDraft(BaseModel):
    case_id: uuid.UUID
    case_number: str
    status: CaseStatus
    generated_at: datetime
    # "NOT_SUSPICIOUS", "REPORT" or None when no decision has been submitted yet.
    outcome: str | None
    # True only once a reporting decision has been approved (case CLOSED, outcome REPORT).
    ready_for_review: bool
    disclaimer: str
    text: str
