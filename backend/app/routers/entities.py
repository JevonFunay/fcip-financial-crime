"""Entity 360: one read-only view of a customer — profile, accounts, activity, alerts and cases.

An observation about an entity is a reason to look, not a finding about the person (FR-406).
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.rbac import require_role
from app.database import get_db
from app.models.account import Account
from app.models.alert import Alert
from app.models.case import Case
from app.models.customer import Customer
from app.models.enums import AlertStatus, UserRole
from app.models.transaction import Transaction
from app.routers.alerts import _summary as alert_summary
from app.schemas.entity import (
    Entity360,
    EntityAccount,
    EntityAlertCounts,
    EntityCase,
    EntityFlow,
    EntityProfile,
    EntitySearchItem,
    EntitySearchResponse,
    EntityTransactionSummary,
)
from app.schemas.transaction import TransactionOut

router = APIRouter()

ALL_ROLES = tuple(UserRole)
RECENT_TRANSACTIONS = 20
ENTITY_NOTICE = (
    "Informasi ini merangkum data yang tersimpan. Temuan dan skor adalah alasan untuk memeriksa, "
    "bukan kesimpulan tentang pelanggan."
)


def _mask(value: str | None) -> str | None:
    if not value:
        return None
    return "*" * max(len(value) - 4, 0) + value[-4:]


@router.get("", response_model=EntitySearchResponse, dependencies=[Depends(require_role(*ALL_ROLES))])
def search_entities(
    search: str = Query("", max_length=100),
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> EntitySearchResponse:
    """Find customers by reference or name; most alerts first."""
    conditions = []
    term = search.strip()
    if term:
        like = f"%{term}%"
        conditions.append(or_(Customer.customer_ref.ilike(like), Customer.full_name.ilike(like)))
    total = db.scalar(select(func.count()).select_from(Customer).where(*conditions)) or 0
    rows = db.execute(
        select(Customer, func.count(Alert.id).label("alert_count"))
        .outerjoin(Alert, Alert.customer_id == Customer.id)
        .where(*conditions)
        .group_by(Customer.id)
        .order_by(func.count(Alert.id).desc(), Customer.customer_ref)
        .limit(limit)
    ).all()
    return EntitySearchResponse(
        items=[
            EntitySearchItem(
                id=c.id, customer_ref=c.customer_ref, full_name=c.full_name,
                entity_type=c.entity_type, alert_count=count,
            )
            for c, count in rows
        ],
        total=total,
    )


@router.get("/{customer_id}", response_model=Entity360, dependencies=[Depends(require_role(*ALL_ROLES))])
def get_entity(customer_id: uuid.UUID, db: Session = Depends(get_db)) -> Entity360:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")

    account_rows = db.execute(
        select(Account, func.count(Transaction.id))
        .outerjoin(Transaction, Transaction.account_id == Account.id)
        .where(Account.customer_id == customer.id)
        .group_by(Account.id)
        .order_by(Account.account_number)
    ).all()
    accounts = [
        EntityAccount(
            account_number=a.account_number, account_type=a.account_type, currency=a.currency,
            status=a.status, transaction_count=count,
        )
        for a, count in account_rows
    ]

    owned = select(Account.id).where(Account.customer_id == customer.id)
    count, first_at, last_at = db.execute(
        select(func.count(Transaction.id), func.min(Transaction.transaction_date), func.max(Transaction.transaction_date))
        .where(Transaction.account_id.in_(owned))
    ).one()
    flow_rows = db.execute(
        select(Transaction.currency, Transaction.direction, func.count(Transaction.id), func.sum(Transaction.amount))
        .where(Transaction.account_id.in_(owned))
        .group_by(Transaction.currency, Transaction.direction)
        .order_by(Transaction.currency, Transaction.direction)
    ).all()
    channel_rows = db.execute(
        select(Transaction.channel)
        .where(Transaction.account_id.in_(owned))
        .group_by(Transaction.channel)
        .order_by(func.count(Transaction.id).desc(), Transaction.channel)
        .limit(3)
    ).all()
    summary = EntityTransactionSummary(
        transaction_count=count,
        first_transaction_at=first_at,
        last_transaction_at=last_at,
        flows=[
            EntityFlow(currency=cur, direction=direction.value, transaction_count=n, total_amount=total)
            for cur, direction, n, total in flow_rows
        ],
        top_channels=[row[0] for row in channel_rows],
    )

    recent = db.execute(
        select(Transaction, Account.account_number)
        .join(Account, Transaction.account_id == Account.id)
        .where(Account.customer_id == customer.id)
        .order_by(Transaction.transaction_date.desc(), Transaction.transaction_ref)
        .limit(RECENT_TRANSACTIONS)
    ).all()
    recent_transactions = [
        TransactionOut(
            id=t.id, transaction_ref=t.transaction_ref, account_number=number,
            transaction_date=t.transaction_date, timestamp_precision=t.timestamp_precision,
            source_timezone_known=t.source_timezone_known, amount=t.amount, currency=t.currency,
            direction=t.direction, channel=t.channel, counterparty_ref=t.counterparty_ref,
            description=t.description,
        )
        for t, number in recent
    ]

    alerts = db.scalars(
        select(Alert).where(Alert.customer_id == customer.id).order_by(Alert.created_at.desc(), Alert.id)
    ).all()
    by_status = {s: 0 for s in AlertStatus}
    for alert in alerts:
        by_status[alert.status] += 1

    case_rows = db.execute(
        select(Case, func.count(Alert.id))
        .join(Alert, Alert.case_id == Case.id)
        .where(Alert.customer_id == customer.id)
        .group_by(Case.id)
        .order_by(Case.created_at.desc())
    ).all()

    return Entity360(
        profile=EntityProfile(
            id=customer.id, customer_ref=customer.customer_ref, full_name=customer.full_name,
            entity_type=customer.entity_type, country=customer.country,
            date_of_birth=customer.date_of_birth, id_number_masked=_mask(customer.id_number),
        ),
        accounts=accounts,
        transactions=summary,
        recent_transactions=recent_transactions,
        alerts=[alert_summary(a, customer) for a in alerts],
        alert_counts=EntityAlertCounts(total=len(alerts), by_status=by_status),
        cases=[EntityCase(id=c.id, case_number=c.case_number, status=c.status, alert_count=n) for c, n in case_rows],
        notice=ENTITY_NOTICE,
    )
