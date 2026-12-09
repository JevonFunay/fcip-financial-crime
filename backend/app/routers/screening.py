"""Screening: watchlist versions, runs, coverage and the human review path (FR-501..FR-508).

The platform creates POTENTIAL_MATCH and nothing else. Moving on needs people:
one to escalate, a different one to confirm, with evidence attached.
"""
import hashlib
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.core.rbac import require_role
from app.database import get_db
from app.models.alert import Alert
from app.models.customer import Customer
from app.models.enums import UserRole
from app.models.screening import (
    ScreeningParty, ScreeningResult, ScreeningRun, ScreeningState, WatchlistRecord, WatchlistVersion,
)
from app.models.user import User
from app.schemas.screening import (
    ConfirmRequest, CoverageOut, DismissRequest, EligibleEvidence, EscalateRequest, ListRecordOut, NotScreenableParty,
    PartyOut, PriorDecision, ResultDetail, ResultListResponse, ResultSummary, ScreeningRunOut, WatchlistVersionOut,
)
from app.services import screening as svc
from app.services.audit import OBJECT_SCREENING_RESULT, record_transition

router = APIRouter()

# FRD §4.2: Management has no screening access.
READ_ROLES = tuple(r for r in UserRole if r is not UserRole.ROLE_MANAGEMENT)
REVIEW_ROLES = (UserRole.ROLE_TRIAGE, UserRole.ROLE_INVESTIGATOR, UserRole.ROLE_SENIOR_INVESTIGATOR, UserRole.ROLE_MLRO)
CONFIRM_ROLES = (UserRole.ROLE_SENIOR_INVESTIGATOR, UserRole.ROLE_MLRO)
RUN_ROLES = (UserRole.ROLE_ADMIN, UserRole.ROLE_DATA_OPS, UserRole.ROLE_ANALYST, UserRole.ROLE_MLRO)
COVERAGE_ROLES = (UserRole.ROLE_MLRO, UserRole.ROLE_AUDITOR, UserRole.ROLE_ANALYST, UserRole.ROLE_ADMIN, UserRole.ROLE_DATA_OPS)
SAMPLE_LIST = Path(__file__).resolve().parents[1] / "reference" / "watchlist_synthetic_v1.csv"

_reviewer = aliased(User, name="reviewer")
_escalator = aliased(User, name="escalator")
_decider = aliased(User, name="decider")
_confirmer = aliased(User, name="confirmer")


def _version_out(v: WatchlistVersion) -> WatchlistVersionOut:
    return WatchlistVersionOut(
        id=v.id, version=v.version, label=v.label, is_active=v.is_active, record_count=v.record_count,
        source_file_name=v.source_file_name, loaded_at=v.loaded_at,
    )


def _run_out(run: ScreeningRun, list_version: int) -> ScreeningRunOut:
    return ScreeningRunOut(
        id=run.id, list_version=list_version, algorithm_version=run.algorithm_version, threshold=run.threshold,
        created_at=run.created_at, in_scope=run.in_scope, screened=run.screened, not_screenable=run.not_screenable,
        new_potential_matches=run.new_potential_matches,
    )


def _party(c: Customer) -> PartyOut:
    return PartyOut(customer_id=c.id, customer_ref=c.customer_ref, full_name=c.full_name, date_of_birth=c.date_of_birth, country=c.country)


# ── watchlist versions ─────────────────────────────────────────────────────────

@router.get("/watchlists", response_model=list[WatchlistVersionOut], dependencies=[Depends(require_role(*READ_ROLES))])
def list_watchlists(db: Session = Depends(get_db)) -> list[WatchlistVersionOut]:
    return [_version_out(v) for v in db.scalars(select(WatchlistVersion).order_by(WatchlistVersion.version.desc()))]


@router.post("/watchlists", response_model=WatchlistVersionOut, status_code=status.HTTP_201_CREATED)
async def upload_watchlist(
    file: UploadFile,
    synthetic_declaration: bool = Form(False),
    label: str | None = Form(None),
    user: User = Depends(require_role(UserRole.ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> WatchlistVersionOut:
    """FR-501: a list without the synthetic declaration is refused, never loaded."""
    if not synthetic_declaration:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Daftar harus dinyatakan sintetis (synthetic_declaration=true). Daftar nyata ditolak.")
    content = (await file.read()).decode("utf-8-sig", errors="replace")
    try:
        version = svc.load_watchlist(db, user, file_name=file.filename or "watchlist.csv", content=content, label=label)
    except svc.WatchlistError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    db.commit()
    return _version_out(version)


@router.post("/watchlists/sample", response_model=WatchlistVersionOut, status_code=status.HTTP_201_CREATED)
def load_sample_watchlist(user: User = Depends(require_role(UserRole.ROLE_ADMIN)), db: Session = Depends(get_db)) -> WatchlistVersionOut:
    """Loads the bundled synthetic list so the demo does not depend on an upload."""
    version = svc.load_watchlist(db, user, file_name=SAMPLE_LIST.name, content=SAMPLE_LIST.read_text(encoding="utf-8"), label="Daftar contoh sintetis")
    db.commit()
    return _version_out(version)


# ── runs and coverage ──────────────────────────────────────────────────────────

@router.post("/runs", response_model=ScreeningRunOut, status_code=status.HTTP_201_CREATED)
def start_run(user: User = Depends(require_role(*RUN_ROLES)), db: Session = Depends(get_db)) -> ScreeningRunOut:
    try:
        run = svc.run_screening(db, user)
    except svc.WatchlistError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    db.commit()
    version = db.get(WatchlistVersion, run.watchlist_version_id)
    return _run_out(run, version.version)


@router.get("/coverage", response_model=CoverageOut, dependencies=[Depends(require_role(*COVERAGE_ROLES))])
def coverage(db: Session = Depends(get_db)) -> CoverageOut:
    """FR-507: 'we screened everyone' has to be provable per list version."""
    run = db.scalar(select(ScreeningRun).order_by(ScreeningRun.created_at.desc(), ScreeningRun.id).limit(1))
    by_state = {s: 0 for s in ScreeningState}
    for state, count in db.execute(select(ScreeningResult.state, func.count()).group_by(ScreeningResult.state)):
        by_state[state] = count
    missing: list[NotScreenableParty] = []
    run_out = None
    if run is not None:
        run_out = _run_out(run, db.get(WatchlistVersion, run.watchlist_version_id).version)
        rows = db.execute(
            select(ScreeningParty, Customer).join(Customer, ScreeningParty.customer_id == Customer.id)
            .where(ScreeningParty.run_id == run.id, ScreeningParty.status == "NOT_SCREENABLE").order_by(Customer.customer_ref)
        ).all()
        missing = [NotScreenableParty(customer_id=c.id, customer_ref=c.customer_ref, full_name=c.full_name, reason=p.reason or "") for p, c in rows]
    return CoverageOut(
        run=run_out, by_state=by_state, not_screenable_parties=missing,
        open_potential_matches=sum(by_state[s] for s in svc.OPEN_STATES), notice=svc.SCREENING_NOTICE, list_label=svc.SYNTHETIC_LIST_LABEL,
    )


# ── results ────────────────────────────────────────────────────────────────────

@router.get("/results", response_model=ResultListResponse, dependencies=[Depends(require_role(*READ_ROLES))])
def list_results(
    state: ScreeningState | None = Query(None),
    customer_id: uuid.UUID | None = Query(None),
    open_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> ResultListResponse:
    conditions = []
    if state is not None:
        conditions.append(ScreeningResult.state == state)
    if customer_id is not None:
        conditions.append(ScreeningResult.customer_id == customer_id)
    if open_only:
        conditions.append(ScreeningResult.state.in_(svc.OPEN_STATES))
    total = db.scalar(select(func.count()).select_from(ScreeningResult).where(*conditions)) or 0
    rows = db.execute(
        select(ScreeningResult, Customer, WatchlistRecord)
        .join(Customer, ScreeningResult.customer_id == Customer.id)
        .join(WatchlistRecord, ScreeningResult.watchlist_record_id == WatchlistRecord.id)
        .where(*conditions)
        .order_by(ScreeningResult.combined_score.desc(), ScreeningResult.id).limit(limit).offset(offset)
    ).all()
    return ResultListResponse(
        items=[
            ResultSummary(
                id=r.id, state=r.state, party=_party(c), list_record_id=r.list_record_id, list_type=rec.list_type,
                list_primary_name=rec.primary_name, list_version=r.list_version, combined_score=r.combined_score,
                high_frequency_name_flag=r.high_frequency_name_flag, created_at=r.created_at,
            )
            for r, c, rec in rows
        ],
        total=total, limit=limit, offset=offset, notice=svc.SCREENING_NOTICE, list_label=svc.SYNTHETIC_LIST_LABEL,
    )


def _get_result(db: Session, result_id: uuid.UUID) -> ScreeningResult:
    result = db.get(ScreeningResult, result_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Screening result not found")
    return result


def _detail(db: Session, result_id: uuid.UUID) -> ResultDetail:
    row = db.execute(
        select(ScreeningResult, Customer, WatchlistRecord, _reviewer.email, _escalator.email, _decider.email, _confirmer.email)
        .join(Customer, ScreeningResult.customer_id == Customer.id)
        .join(WatchlistRecord, ScreeningResult.watchlist_record_id == WatchlistRecord.id)
        .outerjoin(_reviewer, ScreeningResult.reviewer_id == _reviewer.id)
        .outerjoin(_escalator, ScreeningResult.escalated_by == _escalator.id)
        .outerjoin(_decider, ScreeningResult.decided_by == _decider.id)
        .outerjoin(_confirmer, ScreeningResult.confirmed_by == _confirmer.id)
        .where(ScreeningResult.id == result_id)
    ).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Screening result not found")
    r, customer, record, reviewer, escalator, decider, confirmer = row
    prior = db.scalars(
        select(ScreeningResult).where(
            ScreeningResult.customer_id == r.customer_id, ScreeningResult.list_record_id == r.list_record_id,
            ScreeningResult.id != r.id, ScreeningResult.decided_at.is_not(None),
        ).order_by(ScreeningResult.decided_at.desc())
    ).all()
    has_case = db.scalar(select(func.count()).select_from(Alert).where(Alert.customer_id == r.customer_id, Alert.case_id.is_not(None))) or 0
    return ResultDetail(
        id=r.id, correlation_id=r.correlation_id, state=r.state, party=_party(customer),
        list_record=ListRecordOut(
            list_record_id=record.list_record_id, list_type=record.list_type, primary_name=record.primary_name, aliases=record.aliases,
            date_of_birth=record.date_of_birth, nationality=record.nationality, country=record.country,
            position_or_role=record.position_or_role, note=record.note,
        ),
        list_version=r.list_version, algorithm_version=r.algorithm_version, threshold_applied=r.threshold_applied,
        combined_score=r.combined_score, name_score=r.name_score, secondary_score=r.secondary_score,
        matched_attributes=r.matched_attributes, differing_attributes=r.differing_attributes,
        high_frequency_name_flag=r.high_frequency_name_flag, reviewer_email=reviewer, escalated_by_email=escalator,
        decided_by_email=decider, confirmed_by_email=confirmer, review_rationale=r.review_rationale,
        discriminating_attribute=r.discriminating_attribute, confirmation_evidence_id=r.confirmation_evidence_id,
        decided_at=r.decided_at, created_at=r.created_at,
        needs_case=r.state is ScreeningState.CONFIRMED_MATCH and has_case == 0,
        prior_decisions=[
            PriorDecision(result_id=p.id, state=p.state, list_version=p.list_version, rationale=p.review_rationale,
                          discriminating_attribute=p.discriminating_attribute, decided_at=p.decided_at)
            for p in prior
        ],
        eligible_evidence=[
            EligibleEvidence(id=e.id, case_number=number, file_name=e.file_name, description=e.description)
            for e, number in svc.eligible_evidence(db, r.customer_id)
        ],
        notice=svc.SCREENING_NOTICE, list_label=svc.SYNTHETIC_LIST_LABEL,
    )


@router.get("/results/{result_id}", response_model=ResultDetail, dependencies=[Depends(require_role(*READ_ROLES))])
def get_result(result_id: uuid.UUID, db: Session = Depends(get_db)) -> ResultDetail:
    return _detail(db, result_id)


def _transition(db: Session, result: ScreeningResult, user: User, to_state: ScreeningState, action: str, reason: str | None, details: dict | None = None) -> None:
    record_transition(
        db, correlation_id=result.correlation_id, actor=user, object_type=OBJECT_SCREENING_RESULT, object_id=result.id,
        from_state=result.state.value, to_state=to_state.value, action=action, reason=reason, details=details,
    )
    result.state = to_state


@router.post("/results/{result_id}/open", response_model=ResultDetail)
def open_result(result_id: uuid.UUID, user: User = Depends(require_role(*REVIEW_ROLES)), db: Session = Depends(get_db)) -> ResultDetail:
    result = _get_result(db, result_id)
    if result.state is not ScreeningState.POTENTIAL_MATCH:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Hasil berstatus {result.state.value}; hanya POTENTIAL_MATCH yang dapat dibuka untuk ditinjau")
    result.reviewer_id = user.id
    _transition(db, result, user, ScreeningState.UNDER_REVIEW, "SCREENING_REVIEW_OPENED", None)
    db.commit()
    return _detail(db, result_id)


def _check_reviewer(result: ScreeningResult, user: User) -> None:
    if result.reviewer_id != user.id and user.role not in CONFIRM_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Hasil ini sedang ditinjau petugas lain")


@router.post("/results/{result_id}/dismiss", response_model=ResultDetail)
def dismiss_result(
    result_id: uuid.UUID, payload: DismissRequest, user: User = Depends(require_role(*REVIEW_ROLES)), db: Session = Depends(get_db)
) -> ResultDetail:
    """FR-503: a dismissal names the attribute that tells the two parties apart."""
    result = _get_result(db, result_id)
    if result.state is ScreeningState.UNDER_REVIEW:
        _check_reviewer(result, user)
    elif result.state is ScreeningState.POSSIBLE_MATCH:
        if user.role not in CONFIRM_ROLES:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Hanya penanggung jawab pemeriksaan atau MLRO yang dapat menolak POSSIBLE_MATCH")
    else:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Hasil berstatus {result.state.value}; tidak dapat ditolak dari status ini")
    result.decided_by = user.id
    result.review_rationale = payload.rationale.strip()
    result.discriminating_attribute = payload.discriminating_attribute
    result.decided_at = datetime.now(timezone.utc)
    _transition(db, result, user, ScreeningState.DISMISSED_NO_MATCH, "SCREENING_STATE_CHANGED", payload.rationale.strip(),
                {"discriminating_attribute": payload.discriminating_attribute})
    db.commit()
    return _detail(db, result_id)


@router.post("/results/{result_id}/escalate", response_model=ResultDetail)
def escalate_result(
    result_id: uuid.UUID, payload: EscalateRequest, user: User = Depends(require_role(*REVIEW_ROLES)), db: Session = Depends(get_db)
) -> ResultDetail:
    result = _get_result(db, result_id)
    if result.state is not ScreeningState.UNDER_REVIEW:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Hasil berstatus {result.state.value}; harus UNDER_REVIEW untuk diteruskan")
    _check_reviewer(result, user)
    result.escalated_by = user.id
    result.review_rationale = payload.rationale.strip()
    _transition(db, result, user, ScreeningState.POSSIBLE_MATCH, "SCREENING_STATE_CHANGED", payload.rationale.strip())
    db.commit()
    return _detail(db, result_id)


@router.post("/results/{result_id}/confirm", response_model=ResultDetail)
def confirm_result(
    result_id: uuid.UUID, payload: ConfirmRequest, user: User = Depends(require_role(*CONFIRM_ROLES)), db: Session = Depends(get_db)
) -> ResultDetail:
    """FR-503: only a human, only a different one from who escalated, only with evidence attached."""
    result = _get_result(db, result_id)
    if result.state is not ScreeningState.POSSIBLE_MATCH:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Hasil berstatus {result.state.value}; harus POSSIBLE_MATCH untuk dikonfirmasi")
    if result.escalated_by == user.id:
        # Denied attempts are audited before the error is returned (TRD §14.2).
        record_transition(
            db, correlation_id=result.correlation_id, actor=user, object_type=OBJECT_SCREENING_RESULT, object_id=result.id,
            from_state=result.state.value, to_state=result.state.value, action="SEGREGATION_OF_DUTIES_VIOLATION_ATTEMPTED",
            reason="Pengonfirmasi sama dengan pihak yang meneruskan", details={"outcome": "DENIED"},
        )
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "SEGREGATION_OF_DUTIES_VIOLATION: pihak yang meneruskan tidak dapat mengonfirmasi hasilnya sendiri")
    allowed = {e.id for e, _ in svc.eligible_evidence(db, result.customer_id)}
    if payload.evidence_id not in allowed:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Konfirmasi memerlukan bukti yang terlampir pada pemeriksaan lanjutan milik pelanggan ini. Tambahkan catatan atau bukti di pemeriksaan tersebut terlebih dahulu.",
        )
    result.confirmed_by = user.id
    result.confirmation_evidence_id = payload.evidence_id
    result.decided_by = user.id
    result.decided_at = datetime.now(timezone.utc)
    result.review_rationale = payload.rationale.strip()
    _transition(db, result, user, ScreeningState.CONFIRMED_MATCH, "SCREENING_STATE_CHANGED", payload.rationale.strip(), {"evidence_id": str(payload.evidence_id)})
    has_case = db.scalar(select(func.count()).select_from(Alert).where(Alert.customer_id == result.customer_id, Alert.case_id.is_not(None))) or 0
    if has_case == 0:
        # FR-504 / NG-12: leave a task for a person. The platform never creates the case itself.
        record_transition(
            db, correlation_id=result.correlation_id, actor=user, object_type=OBJECT_SCREENING_RESULT, object_id=result.id,
            from_state=ScreeningState.CONFIRMED_MATCH.value, to_state=ScreeningState.CONFIRMED_MATCH.value,
            action="SCREENING_ESCALATION_TASK_CREATED", reason="Perlu pemeriksaan lanjutan oleh petugas; sistem tidak membuat berkas sendiri",
        )
    db.commit()
    return _detail(db, result_id)
