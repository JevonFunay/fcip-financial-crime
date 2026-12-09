import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from app.models.audit_log import AuditLog
from app.models.enums import TransactionDirection, UserRole
from app.models.graph import GraphVersion
from app.models.transaction import Transaction
from tests.screening_helpers import make_account, make_customer

INV, TRIAGE, ANALYST, ADMIN = UserRole.ROLE_INVESTIGATOR, UserRole.ROLE_TRIAGE, UserRole.ROLE_ANALYST, UserRole.ROLE_ADMIN
BASE = datetime(2026, 3, 1, 10, 0, tzinfo=timezone.utc)


def _txn(db, account, n, *, device=None, counterparty=None, direction=TransactionDirection.DEBIT, amount="1000000", day=0):
    db.add(Transaction(
        transaction_ref=f"T-{uuid.uuid4().hex[:10]}-{n}", account_id=account.id, transaction_date=BASE + timedelta(days=day, minutes=n),
        amount=Decimal(amount), currency="IDR", direction=direction, channel="MOBILE", counterparty_ref=counterparty, device_ref=device,
    ))


@pytest.fixture()
def network(db):
    """A and B share one device; A pays C's account; D is unconnected; X is a hub of unrelated devices."""
    a, b, c, d = (make_customer(db, ref, name) for ref, name in [("CUST-A", "Ana Alpha"), ("CUST-B", "Bima Beta"), ("CUST-C", "Cici Gamma"), ("CUST-D", "Dedi Delta")])
    acc = {ref: make_account(db, cust, f"ACC-{ref[-1]}") for ref, cust in [("A", a), ("B", b), ("C", c), ("D", d)]}
    for n in range(3):
        _txn(db, acc["A"], n, device="DEV-SHARED", counterparty="ACC-C", day=n)
        _txn(db, acc["B"], n, device="DEV-SHARED", counterparty="EXT-9", day=n)
    _txn(db, acc["D"], 0, device="DEV-ALONE", counterparty="EXT-1")
    db.commit()
    return {"A": a, "B": b, "C": c, "D": d}


def _refresh(client, auth_headers):
    res = client.post("/graph/refresh", headers=auth_headers(ANALYST))
    assert res.status_code == 201, res.text
    return res.json()


def _graph(client, auth_headers, customer, role=INV, **params):
    return client.get(f"/entities/{customer.id}/graph", headers=auth_headers(role), params=params)


def test_graph_has_to_be_built_before_it_can_be_read(client, auth_headers, network):
    assert client.get("/graph/status", headers=auth_headers(ANALYST)).json()["built"] is False
    assert _graph(client, auth_headers, network["A"]).status_code == 503


def test_refresh_builds_versioned_graph_and_a_second_refresh_swaps_the_active_one(client, db, auth_headers, network):
    first = _refresh(client, auth_headers)
    assert first["built"] and first["graph_version"] == 1 and first["node_count"] > 0
    second = _refresh(client, auth_headers)
    assert second["graph_version"] == 2
    versions = db.scalars(select(GraphVersion).order_by(GraphVersion.version)).all()
    assert [(v.version, v.is_active) for v in versions] == [(1, False), (2, True)]


def test_shared_device_links_two_customers_and_signals_say_so_without_verdicts(client, auth_headers, network):
    _refresh(client, auth_headers)
    body = _graph(client, auth_headers, network["A"]).json()
    keys = {n["key"] for n in body["nodes"]}
    assert {"CUSTOMER:CUST-A", "CUSTOMER:CUST-B", "DEVICE:DEV-SHARED", "ACCOUNT:ACC-A"} <= keys
    assert "CUSTOMER:CUST-D" not in keys
    signals = {s["signal_code"]: s for s in body["signals"]}
    assert signals["SHARED_DEVICE_ENTITY_COUNT"]["value"] == 2
    assert "DEV-SHARED" in signals["SHARED_DEVICE_ENTITY_COUNT"]["parameters"]["devices"]
    assert body["interpretation_caption"] == "Relationships are investigation leads, not proof of wrongdoing."
    types = {e["edge_type"] for e in body["edges"]}
    assert types == {"OWNS_ACCOUNT", "USED_DEVICE", "TRANSACTED_WITH"}


def test_payment_to_another_customers_account_links_the_customers_in_the_direction_of_the_money(client, auth_headers, network):
    _refresh(client, auth_headers)
    edges = _graph(client, auth_headers, network["A"], depth=1).json()["edges"]
    flow = [e for e in edges if e["edge_type"] == "TRANSACTED_WITH"]
    assert [(e["from_key"], e["to_key"], e["occurrence_count"]) for e in flow] == [("CUSTOMER:CUST-A", "CUSTOMER:CUST-C", 3)]
    out = {s["signal_code"]: s["value"] for s in _graph(client, auth_headers, network["A"]).json()["signals"]}
    assert out["FUNNEL_OUT_DEGREE"] == 1 and out["FUNNEL_IN_DEGREE"] == 0


def test_depth_limits_how_far_the_view_reaches(client, auth_headers, network):
    _refresh(client, auth_headers)
    near = {n["key"] for n in _graph(client, auth_headers, network["A"], depth=1).json()["nodes"]}
    far = {n["key"] for n in _graph(client, auth_headers, network["A"], depth=3).json()["nodes"]}
    assert "CUSTOMER:CUST-B" not in near and "CUSTOMER:CUST-B" in far


def test_depth_above_the_cap_is_refused_with_the_cap_named_not_reduced(client, auth_headers, network):
    _refresh(client, auth_headers)
    res = _graph(client, auth_headers, network["A"], depth=5)
    assert res.status_code == 413 and "3" in res.json()["detail"]
    assert _graph(client, auth_headers, network["A"], max_nodes=500).status_code == 413


def test_truncation_is_flagged_and_reproducible(client, auth_headers, network):
    _refresh(client, auth_headers)
    first = _graph(client, auth_headers, network["A"], max_nodes=4).json()
    second = _graph(client, auth_headers, network["A"], max_nodes=4).json()
    assert first["truncated"] is True and len(first["nodes"]) == 4
    assert [n["key"] for n in first["nodes"]] == [n["key"] for n in second["nodes"]]


def test_a_widely_shared_device_is_marked_low_specificity_and_weighs_less(client, db, auth_headers):
    hub = make_account(db, make_customer(db, "CUST-H", "Hub Owner"), "ACC-H")
    _txn(db, hub, 0, device="DEV-KIOSK")
    for i in range(20):
        _txn(db, make_account(db, make_customer(db, f"CUST-K{i}", f"Kios Pengguna {i}"), f"ACC-K{i}"), 0, device="DEV-KIOSK")
    db.commit()
    _refresh(client, auth_headers)
    customer = db.execute(text("select id from customer where customer_ref='CUST-H'")).scalar()
    edges = client.get(f"/entities/{customer}/graph", headers=auth_headers(INV), params={"depth": 1}).json()["edges"]
    device_edge = next(e for e in edges if e["edge_type"] == "USED_DEVICE")
    assert device_edge["specificity_flag"] == "LOW_SPECIFICITY" and float(device_edge["weight"]) < 0.3


def test_viewing_and_refreshing_are_audited(client, db, auth_headers, network):
    _refresh(client, auth_headers)
    _graph(client, auth_headers, network["A"])
    actions = set(db.scalars(select(AuditLog.action)).all())
    assert {"GRAPH_REFRESHED", "GRAPH_VIEWED"} <= actions


def test_staleness_is_reported_when_new_transactions_arrive_after_a_refresh(client, db, auth_headers, network):
    _refresh(client, auth_headers)
    assert _graph(client, auth_headers, network["A"]).json()["stale"] is False
    acc = db.execute(text("select id from account where account_number='ACC-A'")).scalar()
    db.execute(text("insert into transaction (transaction_ref, account_id, transaction_date, amount, currency, direction, channel) "
                    "values ('LATE-1', :a, now(), 5, 'IDR', 'DEBIT', 'MOBILE')"), {"a": acc})
    db.commit()
    body = _graph(client, auth_headers, network["A"]).json()
    assert body["stale"] is True and body["transactions_since_refresh"] == 1


@pytest.mark.parametrize("role,allowed", [(UserRole.ROLE_TRIAGE, True), (UserRole.ROLE_AUDITOR, True), (UserRole.ROLE_MANAGEMENT, False), (UserRole.ROLE_ADMIN, False), (UserRole.ROLE_DATA_OPS, False)])
def test_graph_access_follows_the_rbac_matrix(client, auth_headers, network, role, allowed):
    _refresh(client, auth_headers)
    assert (_graph(client, auth_headers, network["A"], role=role).status_code == 200) is allowed


def test_only_refresh_roles_can_refresh(client, auth_headers):
    assert client.post("/graph/refresh", headers=auth_headers(TRIAGE)).status_code == 403
    assert client.post("/graph/refresh", headers=auth_headers(UserRole.ROLE_ADMIN)).status_code == 201


def test_capture_records_parameters_and_digest_on_the_case(client, db, auth_headers, sample_alerts):
    alert = sample_alerts["CUST-001"]
    client.post(f"/alerts/{alert.id}/disposition", headers=auth_headers(TRIAGE), json={"decision": "escalate", "reason": "Setoran berulang di bawah ambang pada dua rekening."})
    case = client.post("/cases", headers=auth_headers(INV), json={"alert_id": str(alert.id)}).json()
    _refresh(client, auth_headers)
    body = {"case_id": case["id"], "customer_id": str(alert.customer_id), "depth": 2, "max_nodes": 50}
    first = client.post("/graph/capture", headers=auth_headers(INV), json=body)
    second = client.post("/graph/capture", headers=auth_headers(INV), json=body)
    assert first.status_code == 201
    assert first.json()["file_hash"] == second.json()["file_hash"]
    assert "kedalaman 2" in first.json()["description"] and "investigation leads" in first.json()["description"]
    assert client.post("/graph/capture", headers=auth_headers(TRIAGE), json=body).status_code == 403
