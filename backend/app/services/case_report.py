"""Regulator report draft for a case (template-based; no model writes any of it).

The draft only restates what is stored: the case decision, the flagged activity and the
reviewers' notes. Whether to file a report stays with the authorised officer.
"""
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.alert import Alert, AlertTransaction
from app.models.case import Case
from app.models.customer import Customer
from app.models.enums import CaseStatus, EvidenceType
from app.models.evidence import Evidence
from app.models.narrative import Narrative, NarrativeState
from app.models.rule import RuleVersion
from app.models.screening import ScreeningResult
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.report import CaseReportDraft

# The UI carries the decision outcome as a leading tag of the closure reason.
OUTCOME_TAGS = {"[TIDAK TERBUKTI]": "NOT_SUSPICIOUS", "[LAPOR REGULATOR]": "REPORT"}
OUTCOME_LABELS = {
    "NOT_SUSPICIOUS": "Tidak terbukti mencurigakan",
    "REPORT": "Layak dilaporkan ke regulator",
}
DISCLAIMER = (
    "DRAF untuk ditinjau pejabat berwenang. Dokumen ini ringkasan data yang tersimpan di FCIP dan bukan "
    "format laporan resmi. Skor dan temuan adalah alasan untuk memeriksa, bukan bukti pelanggaran. "
    "Keputusan untuk melapor tetap pada manusia."
)


def parse_outcome(reason: str | None) -> tuple[str | None, str]:
    if not reason:
        return None, ""
    for tag, outcome in OUTCOME_TAGS.items():
        if reason.startswith(tag):
            return outcome, reason[len(tag):].strip()
    return None, reason


def _money(amount: Decimal, currency: str) -> str:
    return f"{currency} {amount:,.2f}"


def build_case_report(db: Session, case: Case) -> CaseReportDraft:
    outcome, decision_text = parse_outcome(case.closed_reason)
    alerts = db.execute(
        select(Alert, Customer, RuleVersion)
        .join(Customer, Alert.customer_id == Customer.id)
        .join(RuleVersion, Alert.rule_version_id == RuleVersion.id)
        .where(Alert.case_id == case.id)
        .order_by(Alert.created_at, Alert.id)
    ).all()

    lines: list[str] = [f"DRAF LAPORAN PEMERIKSAAN {case.case_number}", "", DISCLAIMER, ""]
    lines += ["1. Status dan keputusan", f"- Status pemeriksaan: {case.status.value}"]
    if outcome:
        lines.append(f"- Keputusan yang diajukan: {OUTCOME_LABELS[outcome]}")
        lines.append(f"- Dasar keputusan: {decision_text}")
    elif case.closed_reason:
        lines.append(f"- Dasar keputusan: {decision_text}")
    else:
        lines.append("- Keputusan: belum diajukan")
    if case.closure_submitted_by:
        maker_email = db.scalar(select(User.email).where(User.id == case.closure_submitted_by))
        if maker_email:
            lines.append(f"- Diajukan oleh (maker): {maker_email}")
    if case.closure_approved_by:
        checker_email = db.scalar(select(User.email).where(User.id == case.closure_approved_by))
        if checker_email:
            lines.append(f"- Disetujui oleh (checker): {checker_email}")

    customers = {}
    for _, customer, _ in alerts:
        customers[customer.id] = customer
    screening_by_customer: dict[uuid.UUID, list[ScreeningResult]] = defaultdict(list)
    if customers:
        for res in db.scalars(
            select(ScreeningResult)
            .where(ScreeningResult.customer_id.in_(list(customers)))
            .order_by(ScreeningResult.created_at, ScreeningResult.id)
        ):
            screening_by_customer[res.customer_id].append(res)
    lines += ["", "2. Subjek"]
    if not customers:
        lines.append("- Belum ada temuan yang terkait.")
    for customer in customers.values():
        lines.append(
            f"- {customer.full_name} ({customer.customer_ref}), {customer.entity_type.value.lower()}"
            + (f", negara {customer.country}" if customer.country else "")
        )
        for sr in screening_by_customer.get(customer.id, ()):
            extra = f", pembeda: {sr.discriminating_attribute}" if sr.discriminating_attribute else ""
            lines.append(
                f"  · Screening daftar sintetis v{sr.list_version} ({sr.list_record_id}): "
                f"{sr.state.value} (skor {sr.combined_score:.3f}{extra})"
            )

    lines += ["", "3. Temuan yang diperiksa"]
    all_totals: dict[str, Decimal] = defaultdict(Decimal)
    first_at: datetime | None = None
    last_at: datetime | None = None
    transaction_count = 0
    for index, (alert, customer, rule_version) in enumerate(alerts, start=1):
        rows = db.execute(
            select(Transaction)
            .join(AlertTransaction, AlertTransaction.transaction_id == Transaction.id)
            .where(AlertTransaction.alert_id == alert.id)
        ).scalars().all()
        totals: dict[str, Decimal] = defaultdict(Decimal)
        for transaction in rows:
            totals[transaction.currency] += transaction.amount
            all_totals[transaction.currency] += transaction.amount
            first_at = transaction.transaction_date if first_at is None else min(first_at, transaction.transaction_date)
            last_at = transaction.transaction_date if last_at is None else max(last_at, transaction.transaction_date)
        transaction_count += len(rows)
        lines.append(f"{index}. Pola {alert.pattern_code} · kode alasan {rule_version.reason_code} · {customer.customer_ref}")
        lines.append(f"   Alasan penandaan: {alert.reason}")
        if rows:
            lines.append(
                f"   Transaksi terkait: {len(rows)}; total "
                + ", ".join(_money(total, currency) for currency, total in sorted(totals.items()))
            )
        if alert.disposition_reason:
            lines.append(f"   Alasan peninjau awal: {alert.disposition_reason}")

    lines += ["", "4. Ringkasan transaksi terkait"]
    if transaction_count:
        lines.append(f"- Jumlah transaksi: {transaction_count}")
        lines.append(f"- Periode: {first_at:%d-%m-%Y} sampai {last_at:%d-%m-%Y}")
        lines.append("- Total nominal: " + ", ".join(_money(t, c) for c, t in sorted(all_totals.items())))
    else:
        lines.append("- Tidak ada referensi transaksi tersimpan.")

    notes = db.execute(
        select(Evidence, User.email)
        .join(User, Evidence.uploaded_by == User.id)
        .where(Evidence.case_id == case.id)
        .order_by(Evidence.created_at)
    ).all()
    lines += ["", "5. Catatan dan bukti pemeriksa"]
    if not notes:
        lines.append("- Belum ada catatan.")
    for evidence, email in notes:
        label = "Catatan" if evidence.evidence_type is EvidenceType.NOTE else evidence.file_name
        detail = evidence.description or evidence.file_name
        lines.append(f"- {evidence.created_at:%d-%m-%Y} {email} · {label}: {detail}")

    # Only a narrative a person approved may enter the report (AI-G07); unapproved drafts never appear here.
    approved = db.scalar(
        select(Narrative).where(
            Narrative.case_id == case.id,
            Narrative.state.in_((NarrativeState.APPROVED_INTO_CASE, NarrativeState.EDITED_AND_APPROVED)),
        ).order_by(Narrative.decided_at.desc(), Narrative.id).limit(1)
    )
    next_section = 6
    if approved is not None:
        sections = approved.edited_sections if approved.edited_sections is not None else approved.generated_sections
        label = "disusun dari templat tetap" if approved.provider == "TEMPLATE" else "disusun dengan bantuan AI"
        lines += ["", f"{next_section}. Narasi pemeriksaan yang disetujui", f"- Narasi {label}, ditinjau dan disetujui pejabat berwenang."]
        for section in sections:
            lines.append(f"  {section['name']}")
            lines += [f"  - {paragraph['text']}" for paragraph in section["paragraphs"]]
        next_section += 1

    correlation = alerts[0][0].correlation_id if alerts else None
    lines += ["", f"{next_section}. Jejak audit"]
    lines.append(f"- ID rangkaian aktivitas: {correlation}" if correlation else "- Tidak tersedia.")

    return CaseReportDraft(
        case_id=case.id,
        case_number=case.case_number,
        status=case.status,
        generated_at=datetime.now(timezone.utc),
        outcome=outcome,
        ready_for_review=case.status is CaseStatus.CLOSED and outcome == "REPORT",
        disclaimer=DISCLAIMER,
        text="\n".join(lines),
    )
