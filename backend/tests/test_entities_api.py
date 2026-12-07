import uuid

from app.models.customer import Customer
from app.models.enums import UserRole


def _customer_id(db, ref):
    return db.query(Customer).filter(Customer.customer_ref == ref).one().id


def test_entity_endpoints_require_authentication(client):
    assert client.get("/entities").status_code == 401
    assert client.get(f"/entities/{uuid.uuid4()}").status_code == 401


def test_unknown_customer_is_404(client, auth_headers):
    response = client.get(f"/entities/{uuid.uuid4()}", headers=auth_headers(UserRole.ROLE_AUDITOR))
    assert response.status_code == 404


def test_search_finds_customers_and_ranks_those_with_alerts_first(client, db, auth_headers, sample_alerts):
    response = client.get("/entities", headers=auth_headers(UserRole.ROLE_ANALYST))

    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 2
    assert {item["customer_ref"] for item in body["items"][:2]} == {"CUST-001", "CUST-006"}
    assert all(item["alert_count"] == 1 for item in body["items"][:2])


def test_search_filters_by_reference(client, db, auth_headers, sample_alerts):
    response = client.get("/entities", params={"search": "cust-001"}, headers=auth_headers(UserRole.ROLE_ANALYST))

    assert [item["customer_ref"] for item in response.json()["items"]] == ["CUST-001"]


def test_entity_360_combines_profile_accounts_activity_alerts(client, db, auth_headers, sample_alerts):
    customer_id = _customer_id(db, "CUST-001")

    response = client.get(f"/entities/{customer_id}", headers=auth_headers(UserRole.ROLE_TRIAGE))

    assert response.status_code == 200
    body = response.json()
    assert body["profile"]["customer_ref"] == "CUST-001"
    id_number = body["profile"]["id_number_masked"]
    assert id_number is None or set(id_number[:-4]) <= {"*"}
    assert body["accounts"] and sum(a["transaction_count"] for a in body["accounts"]) == body["transactions"]["transaction_count"]
    assert body["transactions"]["transaction_count"] > 0
    assert body["transactions"]["flows"]
    assert body["transactions"]["first_transaction_at"] <= body["transactions"]["last_transaction_at"]
    assert 0 < len(body["recent_transactions"]) <= 20
    dates = [t["transaction_date"] for t in body["recent_transactions"]]
    assert dates == sorted(dates, reverse=True)
    assert [a["id"] for a in body["alerts"]] == [str(sample_alerts["CUST-001"].id)]
    assert body["alert_counts"] == {"total": 1, "by_status": {"OPEN": 1, "DISPOSED": 0, "ESCALATED": 0}}
    assert body["cases"] == []
    assert "bukan kesimpulan" in body["notice"]


def test_entity_360_lists_the_case_once_an_alert_is_escalated(client, db, auth_headers, sample_alerts):
    alert = sample_alerts["CUST-001"]
    client.post(
        f"/alerts/{alert.id}/disposition", headers=auth_headers(UserRole.ROLE_TRIAGE),
        json={"decision": "escalate", "reason": "Multiple sub-threshold cash deposits across two accounts."},
    )
    case = client.post("/cases", headers=auth_headers(UserRole.ROLE_INVESTIGATOR), json={"alert_id": str(alert.id)}).json()

    body = client.get(f"/entities/{alert.customer_id}", headers=auth_headers(UserRole.ROLE_ANALYST)).json()

    assert [c["case_number"] for c in body["cases"]] == [case["case_number"]]
    assert body["cases"][0]["alert_count"] == 1
    assert body["alert_counts"]["by_status"]["ESCALATED"] == 1
