"""AI narrative: request, review, edit, approve (FR-901..FR-905, FRD §5.11).

A draft is never usable until a person with approval rights has cleared every
grounding flag and approved it. Refusal and fallback are designed outcomes, not errors.
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.rbac import require_role
from app.database import get_db
from app.models.case import Case
from app.models.enums import UserRole
from app.models.narrative import AiUsageLog, Narrative, NarrativeFlag, NarrativeState
from app.models.user import User
from app.routers.cases import _first_alert_correlation
from app.schemas.narrative import (
    ApproveRequest, EditRequest, FlagOut, NarrativeOut, NarrativeSummary, RejectRequest, UsageLogEntry, UsageLogResponse,
)
from app.services import narrative as svc
from app.services import narrative_package as package_service
from app.services.audit import OBJECT_NARRATIVE, record_transition
from app.services.narrative_providers import banner_for, validate_sections

case_router = APIRouter()
router = APIRouter()
log_router = APIRouter()

REQUEST_ROLES = (UserRole.ROLE_INVESTIGATOR, UserRole.ROLE_SENIOR_INVESTIGATOR, UserRole.ROLE_MLRO)
READ_ROLES = (*REQUEST_ROLES, UserRole.ROLE_AUDITOR)
APPROVE_ROLES = (UserRole.ROLE_SENIOR_INVESTIGATOR, UserRole.ROLE_MLRO)
LOG_ROLES = (UserRole.ROLE_AUDITOR, UserRole.ROLE_MLRO)
APPROVED = (NarrativeState.APPROVED_INTO_CASE, NarrativeState.EDITED_AND_APPROVED)


def _get(db: Session, narrative_id: uuid.UUID) -> Narrative:
    narrative = db.get(Narrative, narrative_id)
    if narrative is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Narrative not found")
    return narrative


def _flags(db: Session, narrative_id: uuid.UUID) -> list[NarrativeFlag]:
    return list(db.scalars(select(NarrativeFlag).where(NarrativeFlag.narrative_id == narrative_id).order_by(NarrativeFlag.section_index, NarrativeFlag.paragraph_index, NarrativeFlag.created_at, NarrativeFlag.id)))


def _email(db: Session, user_id: uuid.UUID | None) -> str | None:
    return db.scalar(select(User.email).where(User.id == user_id)) if user_id else None


def _open_count(db: Session, narrative_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(NarrativeFlag).where(NarrativeFlag.narrative_id == narrative_id, NarrativeFlag.state == "OPEN")) or 0


def _out(db: Session, n: Narrative) -> NarrativeOut:
    flags = _flags(db, n.id)
    return NarrativeOut(
        id=n.id, case_id=n.case_id, state=n.state, provider=n.provider, model_id=n.model_id,
        banner=None if n.state in APPROVED else banner_for(n.provider), provider_label=banner_for(n.provider),
        sections=svc.effective_sections(n), generated_sections=n.generated_sections, edited=n.edited_sections is not None,
        flags=[
            FlagOut(id=f.id, section_index=f.section_index, paragraph_index=f.paragraph_index, flag_type=f.flag_type, extracted_value=f.extracted_value,
                    state=f.state, resolved_by_email=_email(db, f.resolved_by), resolved_at=f.resolved_at)
            for f in flags
        ],
        open_flag_count=sum(1 for f in flags if f.state == "OPEN"), source_labels=package_service.source_labels(n.package),
        package_hash=n.package_hash, package=n.package, requested_by_email=_email(db, n.requested_by) or "",
        decided_by_email=_email(db, n.decided_by), decision_rationale=n.decision_rationale, created_at=n.created_at, decided_at=n.decided_at,
    )


def _transition(db: Session, n: Narrative, user: User, to_state: str, action: str, reason: str | None, details: dict | None = None) -> None:
    record_transition(
        db, correlation_id=n.correlation_id, actor=user, object_type=OBJECT_NARRATIVE, object_id=n.id,
        from_state=n.state.value, to_state=to_state, action=action, reason=reason, details=details,
    )


@case_router.post("/{case_id}/narrative", response_model=NarrativeOut, status_code=status.HTTP_201_CREATED)
def request_narrative(case_id: uuid.UUID, user: User = Depends(require_role(*REQUEST_ROLES)), db: Session = Depends(get_db)) -> NarrativeOut:
    """Refuses, with a structured list of gaps, when the case lacks a linked alert or any evidence (FR-901 E1)."""
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    try:
        narrative = svc.generate(db, case, user, correlation_id=_first_alert_correlation(db, case_id))
    except svc.NarrativeRefused as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {"outcome": "REFUSED", "reason": "INSUFFICIENT_INPUTS", "message": "Narasi tidak dibuat karena masukan belum lengkap.", "gaps": exc.gaps, "narrative": None},
        ) from exc
    db.commit()
    return _out(db, narrative)


@case_router.get("/{case_id}/narratives", response_model=list[NarrativeSummary], dependencies=[Depends(require_role(*READ_ROLES))])
def list_narratives(case_id: uuid.UUID, db: Session = Depends(get_db)) -> list[NarrativeSummary]:
    rows = db.scalars(select(Narrative).where(Narrative.case_id == case_id).order_by(Narrative.created_at.desc(), Narrative.id)).all()
    return [
        NarrativeSummary(id=n.id, state=n.state, provider=n.provider, banner=None if n.state in APPROVED else banner_for(n.provider),
                         open_flag_count=_open_count(db, n.id), requested_by_email=_email(db, n.requested_by) or "", created_at=n.created_at)
        for n in rows
    ]


@router.get("/{narrative_id}", response_model=NarrativeOut, dependencies=[Depends(require_role(*READ_ROLES))])
def get_narrative(narrative_id: uuid.UUID, db: Session = Depends(get_db)) -> NarrativeOut:
    return _out(db, _get(db, narrative_id))


def _require_review(n: Narrative) -> None:
    if n.state is not NarrativeState.UNDER_HUMAN_REVIEW:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Narasi berstatus {n.state.value}; hanya narasi yang sedang ditinjau yang dapat diubah")


@router.put("/{narrative_id}/edit", response_model=NarrativeOut)
def edit_narrative(narrative_id: uuid.UUID, payload: EditRequest, user: User = Depends(require_role(*REQUEST_ROLES)), db: Session = Depends(get_db)) -> NarrativeOut:
    """Edits are stored beside the generated text, never over it (BR-904.1) and checked again."""
    n = _get(db, narrative_id)
    _require_review(n)
    try:
        sections = validate_sections([s.model_dump() for s in payload.sections])
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Struktur narasi tidak valid: {exc}") from exc
    n.edited_sections = sections
    db.flush()
    flags = svc.recheck_after_edit(db, n, sections, user)
    svc.log_event(db, case_id=n.case_id, actor=user, correlation_id=n.correlation_id, narrative_id=n.id, event_type="EDITED", outcome="EDITED",
                  provider=n.provider, package_hash=n.package_hash, flags_raised=sum(1 for f in flags if f.state == "OPEN"), detail={"edited_text": sections})
    _transition(db, n, user, n.state.value, "AI_NARRATIVE_EDITED", None, {"open_flags": sum(1 for f in flags if f.state == "OPEN")})
    db.commit()
    return _out(db, n)


@router.post("/{narrative_id}/flags/{flag_id}/resolve", response_model=NarrativeOut)
def resolve_flag(narrative_id: uuid.UUID, flag_id: uuid.UUID, user: User = Depends(require_role(*REQUEST_ROLES)), db: Session = Depends(get_db)) -> NarrativeOut:
    n = _get(db, narrative_id)
    _require_review(n)
    flag = db.get(NarrativeFlag, flag_id)
    if flag is None or flag.narrative_id != n.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Flag not found")
    if flag.state != "OPEN":
        raise HTTPException(status.HTTP_409_CONFLICT, "Tanda ini sudah diselesaikan")
    if flag.flag_type in ("PROHIBITED_CONCLUSION", "NON_APPROVED_VOCABULARY"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Kesimpulan terlarang dan kosakata tidak disetujui tidak dapat diterima sebagai parafrasa; sunting teksnya.")
    flag.state, flag.resolved_by, flag.resolved_at = "ACCEPTED_PARAPHRASE", user.id, datetime.now(timezone.utc)
    svc.log_event(db, case_id=n.case_id, actor=user, correlation_id=n.correlation_id, narrative_id=n.id, event_type="FLAG_RESOLVED", outcome="ACCEPTED_PARAPHRASE",
                  provider=n.provider, detail={"flag_type": flag.flag_type, "value": flag.extracted_value})
    _transition(db, n, user, n.state.value, "AI_FLAG_RESOLVED", f"{flag.flag_type}: {flag.extracted_value}")
    db.commit()
    return _out(db, n)


@router.post("/{narrative_id}/approve", response_model=NarrativeOut)
def approve_narrative(narrative_id: uuid.UUID, payload: ApproveRequest, user: User = Depends(require_role(*APPROVE_ROLES)), db: Session = Depends(get_db)) -> NarrativeOut:
    n = _get(db, narrative_id)
    _require_review(n)
    case = db.get(Case, n.case_id)
    # FRD §5.11: the requester may not approve when the requester is the case maker.
    if n.requested_by == user.id and user.id in (case.opened_by, case.closure_submitted_by):
        record_transition(
            db, correlation_id=n.correlation_id, actor=user, object_type=OBJECT_NARRATIVE, object_id=n.id, from_state=n.state.value, to_state=n.state.value,
            action="SEGREGATION_OF_DUTIES_VIOLATION_ATTEMPTED", reason="Penyetuju sama dengan pemohon yang juga pembuat pemeriksaan", details={"outcome": "DENIED"},
        )
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "SEGREGATION_OF_DUTIES_VIOLATION: pemohon yang juga pembuat pemeriksaan tidak dapat menyetujui narasinya sendiri")
    open_flags = [f for f in _flags(db, n.id) if f.state == "OPEN"]
    if open_flags:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {"code": "GUARD_NOT_MET", "message": "Narasi belum dapat disetujui: masih ada tanda grounding yang belum diselesaikan.",
             "unmet_conditions": [{"condition": "FLAGS_RESOLVED", "message": "Semua tanda harus diselesaikan.", "open": [{"id": str(f.id), "flag_type": f.flag_type, "value": f.extracted_value} for f in open_flags]}]},
        )
    to_state = NarrativeState.EDITED_AND_APPROVED if n.edited_sections is not None else NarrativeState.APPROVED_INTO_CASE
    _transition(db, n, user, to_state.value, "AI_NARRATIVE_APPROVED", payload.rationale)
    n.state, n.decided_by, n.decided_at, n.decision_rationale = to_state, user.id, datetime.now(timezone.utc), payload.rationale
    svc.log_event(db, case_id=n.case_id, actor=user, correlation_id=n.correlation_id, narrative_id=n.id, event_type="APPROVED", outcome=to_state.value, provider=n.provider)
    db.commit()
    return _out(db, n)


@router.post("/{narrative_id}/reject", response_model=NarrativeOut)
def reject_narrative(narrative_id: uuid.UUID, payload: RejectRequest, user: User = Depends(require_role(*REQUEST_ROLES)), db: Session = Depends(get_db)) -> NarrativeOut:
    """A rejected draft and its reason stay in the usage log; nothing is quietly discarded (FR-904 E2)."""
    n = _get(db, narrative_id)
    _require_review(n)
    _transition(db, n, user, NarrativeState.REJECTED_DISCARDED.value, "AI_NARRATIVE_REJECTED", payload.rationale)
    n.state, n.decided_by, n.decided_at, n.decision_rationale = NarrativeState.REJECTED_DISCARDED, user.id, datetime.now(timezone.utc), payload.rationale.strip()
    svc.log_event(db, case_id=n.case_id, actor=user, correlation_id=n.correlation_id, narrative_id=n.id, event_type="REJECTED", outcome="REJECTED_DISCARDED",
                  provider=n.provider, detail={"rationale": payload.rationale.strip()})
    db.commit()
    return _out(db, n)


@log_router.get("", response_model=UsageLogResponse, dependencies=[Depends(require_role(*LOG_ROLES))])
def usage_log(case_id: uuid.UUID | None = Query(None), limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0), db: Session = Depends(get_db)) -> UsageLogResponse:
    conditions = [AiUsageLog.case_id == case_id] if case_id else []
    total = db.scalar(select(func.count()).select_from(AiUsageLog).where(*conditions)) or 0
    rows = db.execute(
        select(AiUsageLog, User.email).join(User, AiUsageLog.actor_id == User.id).where(*conditions).order_by(AiUsageLog.created_at.desc(), AiUsageLog.id).limit(limit).offset(offset)
    ).all()
    return UsageLogResponse(
        total=total,
        items=[
            UsageLogEntry(id=e.id, correlation_id=e.correlation_id, case_id=e.case_id, narrative_id=e.narrative_id, event_type=e.event_type, actor_email=email,
                          provider=e.provider, model_id=e.model_id, outcome=e.outcome, fallback_used=e.fallback_used, fallback_reason=e.fallback_reason,
                          flags_raised=e.flags_raised, latency_ms=e.latency_ms, package_hash=e.package_hash, detail=e.detail, created_at=e.created_at)
            for e, email in rows
        ],
    )
