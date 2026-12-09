"""Watchlist loading, screening runs and coverage (FR-501, FR-502, FR-505, FR-507).

Screening only ever creates POTENTIAL_MATCH rows. What a human then does with
them is in app/routers/screening.py.
"""
import csv
import hashlib
import io
import uuid
from collections import Counter
from datetime import date

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.alert import Alert
from app.models.case import Case
from app.models.customer import Customer
from app.models.evidence import Evidence
from app.models.screening import (
    ScreeningParty, ScreeningResult, ScreeningRun, ScreeningState, WatchlistRecord, WatchlistVersion,
)
from app.models.user import User
from app.services import screening_match as sm
from app.services.audit import OBJECT_SCREENING_RUN, OBJECT_SCREENING_RESULT, OBJECT_WATCHLIST, record_transition

LIST_TYPES = ("SANCTIONS_SYNTHETIC", "PEP_SYNTHETIC", "INTERNAL_WATCH")
REQUIRED_COLUMNS = ("list_record_id", "list_type", "primary_name")
OPEN_STATES = (ScreeningState.POTENTIAL_MATCH, ScreeningState.UNDER_REVIEW, ScreeningState.POSSIBLE_MATCH)
# FR-508: shown on every screening view and in every export.
SCREENING_NOTICE = (
    "Hasil ini adalah pengamatan kemiripan nama terhadap daftar sintetis. Ini bukan temuan, dan belum menjadi "
    "kecocokan sampai pejabat berwenang mencatat konfirmasi."
)
SYNTHETIC_LIST_LABEL = "Daftar sintetis — tidak berkaitan dengan daftar sanksi atau PEP yang sebenarnya."


class WatchlistError(ValueError):
    """The file cannot become a watchlist version; the message names why."""


def _date(value: str, row: int, column: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise WatchlistError(f"Baris {row}: {column} harus berformat YYYY-MM-DD, ditemukan '{value}'.") from None


def parse_watchlist_csv(content: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(content))
    missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise WatchlistError(f"Kolom wajib tidak ada: {', '.join(missing)}.")
    rows, seen = [], set()
    for number, raw in enumerate(reader, start=2):
        row = {k: (v or "").strip() for k, v in raw.items() if k}
        if not any(row.values()):
            continue
        if not row["primary_name"] or not row["list_record_id"]:
            raise WatchlistError(f"Baris {number}: list_record_id dan primary_name wajib diisi.")
        if row["list_type"] not in LIST_TYPES:
            raise WatchlistError(f"Baris {number}: list_type harus salah satu dari {', '.join(LIST_TYPES)}.")
        if row["list_record_id"] in seen:
            raise WatchlistError(f"Baris {number}: list_record_id '{row['list_record_id']}' muncul dua kali.")
        seen.add(row["list_record_id"])
        rows.append({
            "list_record_id": row["list_record_id"], "list_type": row["list_type"], "primary_name": row["primary_name"],
            "aliases": [a.strip() for a in row.get("aliases", "").split("|") if a.strip()],
            "date_of_birth": _date(row.get("date_of_birth", ""), number, "date_of_birth"),
            "nationality": (row.get("nationality") or "").upper()[:2] or None,
            "country": (row.get("country") or "").upper()[:2] or None,
            "position_or_role": row.get("position_or_role") or None, "note": row.get("note") or None,
        })
    if not rows:
        raise WatchlistError("File tidak berisi record daftar.")
    return rows


def load_watchlist(db: Session, user: User, *, file_name: str, content: str, label: str | None) -> WatchlistVersion:
    rows = parse_watchlist_csv(content)
    number = (db.scalar(select(func.max(WatchlistVersion.version))) or 0) + 1
    db.execute(update(WatchlistVersion).where(WatchlistVersion.is_active.is_(True)).values(is_active=False))
    version = WatchlistVersion(
        version=number, label=label, is_active=True, record_count=len(rows), source_file_name=file_name,
        source_sha256=hashlib.sha256(content.encode()).hexdigest(), synthetic_declaration=True, loaded_by=user.id,
    )
    db.add(version)
    db.flush()
    db.add_all(WatchlistRecord(watchlist_version_id=version.id, **row) for row in rows)
    record_transition(
        db, correlation_id=uuid.uuid4(), actor=user, object_type=OBJECT_WATCHLIST, object_id=version.id,
        from_state=None, to_state="ACTIVE", action="WATCHLIST_VERSION_LOADED",
        reason=f"Daftar sintetis versi {number} dimuat: {len(rows)} record",
        details={"version": number, "record_count": len(rows), "sha256": version.source_sha256},
    )
    return version


def active_version(db: Session) -> WatchlistVersion | None:
    return db.scalar(select(WatchlistVersion).where(WatchlistVersion.is_active.is_(True)))


def _frequency_cutoff(counts: Counter) -> int:
    ordered = sorted(counts.values())
    if not ordered:
        return sm.MIN_FREQUENCY_FOR_FLAG
    index = min(len(ordered) - 1, int(len(ordered) * sm.HIGH_FREQUENCY_PERCENTILE / 100))
    return max(ordered[index], sm.MIN_FREQUENCY_FOR_FLAG)


def run_screening(
    db: Session, user: User, *, threshold: float = sm.DEFAULT_THRESHOLD, secondary_weight: float = sm.DEFAULT_SECONDARY_WEIGHT
) -> ScreeningRun:
    """Screen every customer against the active list. Re-running creates no duplicate result."""
    version = active_version(db)
    if version is None:
        raise WatchlistError("Belum ada daftar sintetis yang aktif. Muat daftar terlebih dahulu.")
    records = db.scalars(select(WatchlistRecord).where(WatchlistRecord.watchlist_version_id == version.id).order_by(WatchlistRecord.list_record_id)).all()
    record_names = [[sm.normalize_name(n) for n in [r.primary_name, *r.aliases]] for r in records]
    blocks: dict[str, set[int]] = {}
    for index, name_variants in enumerate(record_names):
        for tokens in name_variants:
            for token in tokens:
                blocks.setdefault(sm.phonetic_key(token)[:3], set()).add(index)

    customers = db.scalars(select(Customer).order_by(Customer.customer_ref)).all()
    tokens_by_customer = {c.id: sm.normalize_name(c.full_name or "") for c in customers}
    counts: Counter = Counter(t for tokens in tokens_by_customer.values() for t in set(tokens))
    cutoff = _frequency_cutoff(counts)

    parties: list[dict] = []
    candidates: list[dict] = []
    for customer in customers:
        tokens = tokens_by_customer[customer.id]
        if not any(t.isalpha() and len(t) >= 2 for t in tokens):
            parties.append({"customer_id": customer.id, "status": "NOT_SCREENABLE", "reason": "Nama tidak dapat digunakan untuk screening", "pairs": 0})
            continue
        parties.append({"customer_id": customer.id, "status": "SCREENED", "reason": None, "pairs": 0})
        indexes = set().union(*(blocks.get(sm.phonetic_key(t)[:3], set()) for t in tokens))
        frequent = min(counts[t] for t in tokens) >= cutoff
        for index in sorted(indexes):
            record = records[index]
            best = max(sm.name_score(tokens, variant) for variant in record_names[index])
            secondary = sm.secondary_score(
                customer.date_of_birth, customer.country, record.date_of_birth,
                {c for c in (record.nationality, record.country) if c},
            )
            combined = sm.combined_score(best, secondary.score, secondary_weight)
            if combined < threshold:
                continue
            candidates.append({
                "customer_id": customer.id, "record": record, "name": best, "secondary": secondary, "combined": combined, "frequent": frequent,
            })

    not_screenable = sum(1 for p in parties if p["status"] == "NOT_SCREENABLE")
    run = ScreeningRun(
        watchlist_version_id=version.id, algorithm_version=sm.ALGORITHM_VERSION, threshold=threshold, secondary_weight=secondary_weight,
        started_by=user.id, in_scope=len(parties), screened=len(parties) - not_screenable, not_screenable=not_screenable, new_potential_matches=0,
    )
    db.add(run)
    db.flush()

    created = 0
    pairs_by_customer: Counter = Counter()
    for item in candidates:
        pairs_by_customer[item["customer_id"]] += 1
        record = item["record"]
        secondary = item["secondary"]
        values = {
            "id": uuid.uuid4(), "correlation_id": uuid.uuid4(), "customer_id": item["customer_id"], "watchlist_record_id": record.id,
            "run_id": run.id, "list_version": version.version, "list_record_id": record.list_record_id,
            "algorithm_version": sm.ALGORITHM_VERSION, "threshold_applied": threshold, "combined_score": item["combined"],
            "name_score": item["name"], "secondary_score": secondary.score,
            "matched_attributes": ["name_tokens", *secondary.matched], "differing_attributes": secondary.differing,
            "high_frequency_name_flag": item["frequent"], "state": ScreeningState.POTENTIAL_MATCH.value,
        }
        inserted = db.execute(
            pg_insert(ScreeningResult).values(**values).on_conflict_do_nothing(constraint="uq_screening_result_pair").returning(ScreeningResult.id)
        ).scalar()
        if inserted is not None:
            created += 1
            record_transition(
                db, correlation_id=values["correlation_id"], actor=user, object_type=OBJECT_SCREENING_RESULT, object_id=inserted,
                from_state=None, to_state=ScreeningState.POTENTIAL_MATCH.value, action="POTENTIAL_MATCH_CREATED",
                reason=f"Skor {item['combined']:.3f} terhadap {record.list_record_id} (daftar v{version.version})",
                details={"combined_score": item["combined"], "list_record_id": record.list_record_id, "list_version": version.version},
            )
    run.new_potential_matches = created
    db.add_all(
        ScreeningParty(run_id=run.id, customer_id=p["customer_id"], status=p["status"], reason=p["reason"], potential_match_count=pairs_by_customer[p["customer_id"]])
        for p in parties
    )
    record_transition(
        db, correlation_id=uuid.uuid4(), actor=user, object_type=OBJECT_SCREENING_RUN, object_id=run.id, from_state=None, to_state="COMPLETED",
        action="SCREENING_RUN_COMPLETED", reason=f"{run.screened} dari {run.in_scope} pihak diperiksa; {created} potential match baru",
        details={"in_scope": run.in_scope, "screened": run.screened, "not_screenable": run.not_screenable, "new_potential_matches": created, "list_version": version.version},
    )
    return run


def customers_for_case(db: Session, case_id: uuid.UUID) -> list[uuid.UUID]:
    return list(db.scalars(select(Alert.customer_id).where(Alert.case_id == case_id).distinct()))


def unresolved_results(db: Session, customer_ids: list[uuid.UUID]) -> list[ScreeningResult]:
    if not customer_ids:
        return []
    return list(db.scalars(
        select(ScreeningResult).where(ScreeningResult.customer_id.in_(customer_ids), ScreeningResult.state.in_(OPEN_STATES)).order_by(ScreeningResult.created_at, ScreeningResult.id)
    ))


def eligible_evidence(db: Session, customer_id: uuid.UUID) -> list[tuple[Evidence, str]]:
    """Evidence on a case that involves this customer — what a confirmation may rest on (FR-503)."""
    return list(db.execute(
        select(Evidence, Case.case_number)
        .join(Case, Evidence.case_id == Case.id)
        .where(Case.id.in_(select(Alert.case_id).where(Alert.customer_id == customer_id, Alert.case_id.is_not(None))))
        .order_by(Evidence.created_at, Evidence.id)
    ).all())
