"""Case-scoped input package for the narrative draft (FR-901, TRD §13.1).

The package is the only thing a provider ever sees. Every element carries a
source_ref so a claim in the text can be traced back to a stored object.
"""
import hashlib
import json
import uuid
from collections import Counter, defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.alert import Alert, AlertTransaction
from app.models.case import Case
from app.models.customer import Customer
from app.models.evidence import Evidence
from app.models.rule import RuleVersion
from app.models.transaction import Transaction
from app.services import graph as graph_service
from app.services.screening import OPEN_STATES
from app.models.screening import ScreeningResult, WatchlistRecord

PACKAGE_VERSION = 1
MAX_ALERTS = 20
MAX_COUNTERPARTIES = 5
SCREENING_VOCABULARY = ["POTENTIAL_MATCH", "POSSIBLE_MATCH", "CONFIRMED_MATCH", "DISMISSED_NO_MATCH"]
PROHIBITED_CONCLUSIONS = ["criminality", "guilt", "confirmed money laundering", "confirmed fraud"]
SECTION_NAMES = [
    "Subjek", "Apa yang diamati", "Mengapa alert muncul", "Apa yang diperiksa", "Evidence yang menjadi dasar",
    "Kesenjangan dan keterbatasan", "Rekomendasi langkah berikutnya untuk dipertimbangkan manusia",
]


def mask(value: str) -> str:
    """Keeps the last four characters only (AI-G11)."""
    return value if len(value) <= 4 else "*" * (len(value) - 4) + value[-4:]


def ref(kind: str, ident: str) -> dict:
    return {"type": kind, "id": ident}


def canonical_hash(package: dict) -> str:
    return hashlib.sha256(json.dumps(package, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def source_refs(package: dict) -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            if "source_ref" in node and isinstance(node["source_ref"], dict):
                found.add((node["source_ref"]["type"], node["source_ref"]["id"]))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(package)
    return found


def _scalar_factors(details: dict) -> dict:
    """Detection factors that are plain values; lists of references and nested objects are left out."""
    skip = {"DETECTION_RUN_ID", "TRANSACTION_REFS"}
    return {k: v for k, v in details.items() if k not in skip and isinstance(v, (str, int, float)) and not isinstance(v, bool)}


def assemble(db: Session, case: Case) -> tuple[dict, list[dict]]:
    """Returns (package, gaps). A non-empty gaps list means generation is refused (FR-901 E1)."""
    rows = db.execute(
        select(Alert, Customer, RuleVersion).join(Customer, Alert.customer_id == Customer.id)
        .join(RuleVersion, Alert.rule_version_id == RuleVersion.id).where(Alert.case_id == case.id).order_by(Alert.created_at, Alert.id)
    ).all()
    evidence = db.scalars(select(Evidence).where(Evidence.case_id == case.id).order_by(Evidence.created_at, Evidence.id)).all()

    gaps: list[dict] = []
    if not rows:
        gaps.append({"requirement": "LINKED_ALERT", "message": "Belum ada alert yang tertaut ke pemeriksaan ini.", "observed": 0, "required": 1})
    if not evidence:
        gaps.append({"requirement": "EVIDENCE_ITEM", "message": "Belum ada evidence atau catatan yang dilampirkan pada pemeriksaan ini.", "observed": 0, "required": 1})
    if gaps:
        return {}, gaps

    omitted: list[str] = []
    selected = rows[:MAX_ALERTS]
    if len(rows) > MAX_ALERTS:
        omitted.append(f"{len(rows) - MAX_ALERTS} alert lain tidak disertakan karena batas ukuran paket")

    customers: dict[uuid.UUID, Customer] = {}
    alerts = []
    for alert, customer, rule_version in selected:
        customers[customer.id] = customer
        txns = db.execute(
            select(Transaction).join(AlertTransaction, AlertTransaction.transaction_id == Transaction.id).where(AlertTransaction.alert_id == alert.id)
        ).scalars().all()
        totals: dict[str, Decimal] = defaultdict(Decimal)
        for t in txns:
            totals[t.currency] += t.amount
        counterparties = Counter(t.counterparty_ref for t in txns if t.counterparty_ref)
        summary = None
        if txns:
            summary = {
                "count": len(txns),
                "totals": {c: f"{v:.2f}" for c, v in sorted(totals.items())},
                "date_range": [min(t.transaction_date for t in txns).date().isoformat(), max(t.transaction_date for t in txns).date().isoformat()],
                "distinct_counterparties": len(counterparties),
                "counterparty_refs": [mask(c) for c, _ in sorted(counterparties.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_COUNTERPARTIES]],
            }
        alerts.append({
            "source_ref": ref("ALERT", str(alert.id)), "pattern_code": alert.pattern_code, "reason_code": rule_version.reason_code,
            "rule_version": rule_version.version, "reason": alert.reason, "factors": _scalar_factors(alert.detection_details),
            "transaction_summary": summary, "initial_review_reason": alert.disposition_reason,
        })

    subject_ids = list(customers)
    screening = []
    for result, record in db.execute(
        select(ScreeningResult, WatchlistRecord).join(WatchlistRecord, ScreeningResult.watchlist_record_id == WatchlistRecord.id)
        .where(ScreeningResult.customer_id.in_(subject_ids)).order_by(ScreeningResult.created_at, ScreeningResult.id)
    ).all():
        screening.append({
            "source_ref": ref("SCREENING_RESULT", str(result.id)), "customer_ref": customers[result.customer_id].customer_ref,
            "state": result.state.value, "list_type": record.list_type, "list_version": result.list_version,
            "combined_score": f"{result.combined_score:.3f}", "discriminating_attribute": result.discriminating_attribute,
            "rationale": result.review_rationale, "resolved": result.state not in OPEN_STATES,
        })

    graph_signals = []
    version = graph_service.active_version(db)
    if version is not None:
        for customer in customers.values():
            key = graph_service.customer_key(customer.customer_ref)
            try:
                graph_service.traverse(db, version, key, 1, 2)
            except graph_service.GraphUnavailable:
                continue
            for s in graph_service.signals(db, version, key):
                graph_signals.append({
                    "source_ref": ref("GRAPH_SIGNAL", f"{customer.customer_ref}:{s['signal_code']}:v{version.version}"),
                    "customer_ref": customer.customer_ref, "code": s["signal_code"], "value": s["value"],
                })

    package = {
        "package_version": PACKAGE_VERSION,
        "case": {"source_ref": ref("CASE", case.case_number), "case_number": case.case_number, "status": case.status.value,
                 "created_at": case.created_at.date().isoformat()},
        "subjects": [
            {"source_ref": ref("CUSTOMER", c.customer_ref), "customer_ref": c.customer_ref, "full_name": c.full_name,
             "entity_type": c.entity_type.value.lower(), "country": c.country}
            for c in customers.values()
        ],
        "alerts": alerts,
        "screening": screening,
        "signals": {"graph": graph_signals, "caption": graph_service.CAPTION},
        "evidence": [
            {"source_ref": ref("EVIDENCE", str(e.id)), "evidence_type": e.evidence_type.value, "file_name": e.file_name, "description": e.description}
            for e in evidence
        ],
        "omitted": omitted,
        "constraints": {
            "no_facts_beyond_this_package": True, "screening_vocabulary": SCREENING_VOCABULARY,
            "prohibited_conclusions": PROHIBITED_CONCLUSIONS, "output_sections": SECTION_NAMES,
        },
    }
    return package, []


def source_labels(package: dict) -> dict[str, str]:
    """Short human labels for citation chips, keyed 'TYPE:id'."""
    labels: dict[str, str] = {}

    def walk(node) -> None:
        if isinstance(node, dict):
            src = node.get("source_ref")
            if isinstance(src, dict):
                key = f"{src['type']}:{src['id']}"
                label = node.get("case_number") or node.get("customer_ref") or node.get("file_name") or node.get("pattern_code") or node.get("code") or src["id"][:8]
                if src["type"] == "SCREENING_RESULT":
                    label = f"{node.get('state')} · daftar v{node.get('list_version')}"
                labels[key] = f"{src['type'].replace('_', ' ').title()} · {label}"
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(package)
    return labels
