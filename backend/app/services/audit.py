import uuid

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.user import User

OBJECT_ALERT = "ALERT"
OBJECT_CASE = "CASE"
OBJECT_BATCH = "BATCH"
OBJECT_DETECTION_RUN = "DETECTION_RUN"
# FRD §4.1.10: an auditor's own export is itself an audited action.
OBJECT_AUDIT_EXPORT = "AUDIT_EXPORT"
# FR-301..FR-303: rule states belong to versions, so rule events point at one.
OBJECT_RULE_VERSION = "RULE_VERSION"
# FR-405: a model version's lifecycle, like a rule version's.
OBJECT_MODEL_VERSION = "MODEL_VERSION"
# Model lab prototype: a labelled training dataset and a training run.
OBJECT_LAB_DATASET = "LAB_DATASET"
OBJECT_LAB_RUN = "LAB_RUN"

# Screening (FR-501..FR-508).
OBJECT_WATCHLIST = "WATCHLIST_VERSION"
OBJECT_SCREENING_RUN = "SCREENING_RUN"
OBJECT_SCREENING_RESULT = "SCREENING_RESULT"
# Graph and AI narrative (FR-402, FR-703, FR-901..FR-905).
OBJECT_GRAPH = "GRAPH"
OBJECT_NARRATIVE = "NARRATIVE"

OBJECT_TYPES = (
    OBJECT_WATCHLIST,
    OBJECT_SCREENING_RUN,
    OBJECT_SCREENING_RESULT,
    OBJECT_GRAPH,
    OBJECT_NARRATIVE,
    OBJECT_ALERT,
    OBJECT_CASE,
    OBJECT_BATCH,
    OBJECT_DETECTION_RUN,
    OBJECT_AUDIT_EXPORT,
    OBJECT_RULE_VERSION,
    OBJECT_MODEL_VERSION,
    OBJECT_LAB_DATASET,
    OBJECT_LAB_RUN,
)


def record_transition(
    db: Session,
    *,
    correlation_id: uuid.UUID,
    actor: User | None,
    object_type: str,
    object_id: uuid.UUID,
    from_state: str | None,
    to_state: str,
    reason: str | None = None,
    action: str | None = None,
    details: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        correlation_id=correlation_id,
        actor_user_id=actor.id if actor is not None else None,
        actor_role=actor.role.value if actor is not None else None,
        object_type=object_type,
        object_id=object_id,
        from_state=from_state,
        to_state=to_state,
        reason=reason,
        action=action,
        details=details,
    )
    db.add(entry)
    return entry
