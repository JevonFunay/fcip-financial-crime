"""Schemas for the Entity 360 view: everything known about one customer in one response."""
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from app.models.enums import AccountStatus, AlertStatus, CaseStatus, EntityType
from app.schemas.alert import AlertSummary
from app.schemas.transaction import TransactionOut


class EntitySearchItem(BaseModel):
    id: uuid.UUID
    customer_ref: str
    full_name: str
    entity_type: EntityType
    alert_count: int


class EntitySearchResponse(BaseModel):
    items: list[EntitySearchItem]
    total: int


class EntityProfile(BaseModel):
    id: uuid.UUID
    customer_ref: str
    full_name: str
    entity_type: EntityType
    country: str | None
    date_of_birth: date | None
    # Only the last four characters of the identity number are ever returned.
    id_number_masked: str | None


class EntityAccount(BaseModel):
    account_number: str
    account_type: str
    currency: str
    status: AccountStatus
    transaction_count: int


class EntityFlow(BaseModel):
    currency: str
    direction: str
    transaction_count: int
    total_amount: Decimal


class EntityTransactionSummary(BaseModel):
    transaction_count: int
    first_transaction_at: datetime | None
    last_transaction_at: datetime | None
    flows: list[EntityFlow]
    top_channels: list[str]


class EntityCase(BaseModel):
    id: uuid.UUID
    case_number: str
    status: CaseStatus
    alert_count: int


class EntityAlertCounts(BaseModel):
    total: int
    by_status: dict[AlertStatus, int]


class Entity360(BaseModel):
    profile: EntityProfile
    accounts: list[EntityAccount]
    transactions: EntityTransactionSummary
    recent_transactions: list[TransactionOut]
    alerts: list[AlertSummary]
    alert_counts: EntityAlertCounts
    cases: list[EntityCase]
    notice: str
