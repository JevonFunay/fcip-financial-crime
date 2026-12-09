"""Narrative orchestration: refuse, generate, check, log (FR-901..FR-906).

Every outcome leaves a row in ai_usage_log in the same transaction as the change it
describes, so a narrative cannot be shown without its record (FR-905 E1).
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case import Case
from app.models.narrative import AiUsageLog, Narrative, NarrativeFlag, NarrativeState
from app.models.user import User
from app.services import narrative_grounding as grounding
from app.services import narrative_package as package_service
from app.services.audit import OBJECT_NARRATIVE, record_transition
from app.services.narrative_providers import LlmProvider, ProviderError, TemplateProvider, configured_llm


class NarrativeRefused(Exception):
    def __init__(self, gaps: list[dict]) -> None:
        self.gaps = gaps


def log_event(db: Session, *, case_id, actor: User, correlation_id, event_type: str, outcome: str, narrative_id=None, **fields) -> AiUsageLog:
    entry = AiUsageLog(case_id=case_id, actor_id=actor.id, correlation_id=correlation_id, event_type=event_type, outcome=outcome, narrative_id=narrative_id, **fields)
    db.add(entry)
    db.flush()
    return entry


def effective_sections(narrative: Narrative) -> list[dict]:
    return narrative.edited_sections if narrative.edited_sections is not None else narrative.generated_sections


def generate(db: Session, case: Case, user: User, *, correlation_id: uuid.UUID, llm: LlmProvider | None = None) -> Narrative:
    """llm may be injected (tests); otherwise the configured endpoint is used, or none."""
    package, gaps = package_service.assemble(db, case)
    if gaps:
        log_event(db, case_id=case.id, actor=user, correlation_id=correlation_id, event_type="REFUSED", outcome="REFUSED",
                  detail={"reason": "INSUFFICIENT_INPUTS", "gaps": gaps})
        record_transition(db, correlation_id=correlation_id, actor=user, object_type=OBJECT_NARRATIVE, object_id=case.id, from_state=None, to_state="REFUSED",
                          action="AI_REQUEST_REFUSED", reason="; ".join(g["message"] for g in gaps), details={"gaps": gaps})
        db.commit()  # the refusal itself is a record that must survive the error response
        raise NarrativeRefused(gaps)

    package_hash = package_service.canonical_hash(package)
    provider = llm if llm is not None else configured_llm()
    result, fallback_reason = None, None
    if provider is not None:
        try:
            result = provider.generate(package)
        except ProviderError as exc:
            fallback_reason = str(exc)[:300]
    if result is None:
        result = TemplateProvider().generate(package)

    flags = grounding.check(package, result.sections)
    narrative = Narrative(
        case_id=case.id, correlation_id=correlation_id, requested_by=user.id, provider=result.provider, model_id=result.model_id,
        package=package, package_hash=package_hash, generated_sections=result.sections, state=NarrativeState.UNDER_HUMAN_REVIEW,
    )
    db.add(narrative)
    db.flush()
    db.add_all(NarrativeFlag(narrative_id=narrative.id, **f) for f in flags)
    log_event(
        db, case_id=case.id, actor=user, correlation_id=correlation_id, narrative_id=narrative.id,
        event_type="FALLBACK_USED" if fallback_reason else "GENERATED", outcome="GENERATED", provider=result.provider, model_id=result.model_id,
        parameters=result.parameters, package_hash=package_hash, prompt_text=result.prompt_text, response_text=result.response_text,
        latency_ms=result.latency_ms, fallback_used=bool(fallback_reason), fallback_reason=fallback_reason, flags_raised=len(flags),
        detail={"package": "stored verbatim on the narrative", "provider_label": result.provider},
    )
    record_transition(
        db, correlation_id=correlation_id, actor=user, object_type=OBJECT_NARRATIVE, object_id=narrative.id, from_state=None,
        to_state=NarrativeState.UNDER_HUMAN_REVIEW.value, action="AI_NARRATIVE_GENERATED",
        reason=f"Draft {result.provider} dibuat; {len(flags)} tanda grounding", details={"provider": result.provider, "flags_raised": len(flags), "package_hash": package_hash},
    )
    return narrative


def recheck_after_edit(db: Session, narrative: Narrative, sections: list[dict], user: User) -> list[NarrativeFlag]:
    """Re-runs the check on edited text. A flag whose value is gone is resolved by the edit; new findings open new flags."""
    found = grounding.check(narrative.package, sections)
    keys = {(f["flag_type"], f["extracted_value"]) for f in found}
    existing = list(db.scalars(select(NarrativeFlag).where(NarrativeFlag.narrative_id == narrative.id)))
    now = datetime.now(timezone.utc)
    for flag in existing:
        if flag.state == "OPEN" and (flag.flag_type, flag.extracted_value) not in keys:
            flag.state, flag.resolved_by, flag.resolved_at = "RESOLVED_BY_EDIT", user.id, now
    known = {(f.flag_type, f.extracted_value) for f in existing}
    for f in found:
        if (f["flag_type"], f["extracted_value"]) not in known:
            db.add(NarrativeFlag(narrative_id=narrative.id, **f))
            known.add((f["flag_type"], f["extracted_value"]))
    db.flush()
    return list(db.scalars(select(NarrativeFlag).where(NarrativeFlag.narrative_id == narrative.id).order_by(NarrativeFlag.section_index, NarrativeFlag.paragraph_index, NarrativeFlag.created_at)))
