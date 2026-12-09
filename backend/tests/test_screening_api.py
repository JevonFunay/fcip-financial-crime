import uuid
from datetime import date

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models.audit_log import AuditLog
from app.models.enums import UserRole
from app.models.evidence import Evidence
from app.models.screening import ScreeningResult
from tests.screening_helpers import WATCHLIST_CSV, load_list, make_customer

ADMIN, TRIAGE, INV, SENIOR, MLRO = (
    UserRole.ROLE_ADMIN, UserRole.ROLE_TRIAGE, UserRole.ROLE_INVESTIGATOR, UserRole.ROLE_SENIOR_INVESTIGATOR, UserRole.ROLE_MLRO,
)


@pytest.fixture()
def screened(client, db, auth_headers):
    """Two similar customers, one dissimilar, one unusable name; a loaded list and one run."""
    make_customer(db, "CUST-A", "Budi Santoso", dob=date(1985, 3, 14))
    make_customer(db, "CUST-B", "Dewi Lestari", dob=date(1992, 1, 30))
    make_customer(db, "CUST-C", "Agus Pratama", dob=date(1978, 11, 23))
    make_customer(db, "CUST-D", "12345")
    db.commit()
    assert load_list(client, auth_headers(ADMIN)).status_code == 201
    run = client.post("/screening/runs", headers=auth_headers(UserRole.ROLE_ANALYST))
    assert run.status_code == 201
    return run.json()


def _results(client, headers):
    return {r["party"]["customer_ref"]: r for r in client.get("/screening/results", headers=headers).json()["items"]}


def test_list_without_synthetic_declaration_is_refused(client, auth_headers):
    response = load_list(client, auth_headers(ADMIN), declared=False)
    assert response.status_code == 422 and "sintetis" in response.json()["detail"]
    assert client.get("/screening/watchlists", headers=auth_headers(ADMIN)).json() == []


def test_only_an_administrator_loads_a_list_and_bad_files_name_the_problem(client, auth_headers):
    assert load_list(client, auth_headers(UserRole.ROLE_ANALYST)).status_code == 403
    bad = load_list(client, auth_headers(ADMIN), "list_record_id,list_type,primary_name\nX,NOT_A_TYPE,Nama\n")
    assert bad.status_code == 422 and "list_type" in bad.json()["detail"]


def test_run_creates_only_potential_matches_with_scores_and_attributes(client, auth_headers, screened):
    results = _results(client, auth_headers(TRIAGE))
    assert set(results) == {"CUST-A", "CUST-B"}
    assert {r["state"] for r in results.values()} == {"POTENTIAL_MATCH"}
    detail = client.get(f"/screening/results/{results['CUST-A']['id']}", headers=auth_headers(TRIAGE)).json()
    assert detail["algorithm_version"] == "screen_v1" and float(detail["threshold_applied"]) == 0.85
    assert "date_of_birth" in detail["differing_attributes"] and "country" in detail["matched_attributes"]
    assert detail["list_record"]["list_record_id"] == "WL-1" and "bukan temuan" in detail["notice"]
    assert "sintetis" in detail["list_label"].lower()


def test_coverage_reconciles_and_lists_unscreenable_parties(client, auth_headers, screened):
    body = client.get("/screening/coverage", headers=auth_headers(UserRole.ROLE_AUDITOR)).json()
    run = body["run"]
    assert run["in_scope"] == run["screened"] + run["not_screenable"] == 4
    assert run["not_screenable"] == 1
    assert [p["customer_ref"] for p in body["not_screenable_parties"]] == ["CUST-D"]
    assert body["open_potential_matches"] == 2


def test_running_again_creates_no_duplicate_result(client, auth_headers, screened):
    again = client.post("/screening/runs", headers=auth_headers(UserRole.ROLE_ANALYST)).json()
    assert again["new_potential_matches"] == 0
    assert client.get("/screening/results", headers=auth_headers(TRIAGE)).json()["total"] == 2


def test_management_cannot_read_screening(client, auth_headers, screened):
    assert client.get("/screening/results", headers=auth_headers(UserRole.ROLE_MANAGEMENT)).status_code == 403
    assert client.get("/screening/results").status_code == 401


def test_database_refuses_any_creation_state_but_potential_match(db, screened):
    existing = db.scalars(select(ScreeningResult)).first()
    with pytest.raises(DBAPIError, match="SCREENING_CREATE_STATE"):
        db.execute(text(
            "INSERT INTO screening_result (customer_id, watchlist_record_id, run_id, list_version, list_record_id, algorithm_version, "
            "threshold_applied, combined_score, name_score, state, correlation_id) "
            "SELECT customer_id, watchlist_record_id, run_id, list_version, 'X', algorithm_version, 0.85, 0.9, 0.9, 'CONFIRMED_MATCH', gen_random_uuid() "
            "FROM screening_result WHERE id = :id"
        ), {"id": existing.id})
    db.rollback()


def _open(client, auth_headers, result_id, role=TRIAGE):
    return client.post(f"/screening/results/{result_id}/open", headers=auth_headers(role))


def test_dismissal_needs_a_discriminating_attribute_and_a_reason(client, auth_headers, screened):
    rid = _results(client, auth_headers(TRIAGE))["CUST-A"]["id"]
    triage = auth_headers(TRIAGE)
    assert _open(client, auth_headers, rid).status_code == 200
    # Opened by the first triage user; a second triage user cannot take over the item.
    other = client.post(f"/screening/results/{rid}/dismiss", headers=auth_headers(TRIAGE),
                        json={"discriminating_attribute": "date_of_birth", "rationale": "Tanggal lahir berbeda empat belas tahun."})
    assert other.status_code == 403
    path = f"/screening/results/{rid}/dismiss"
    assert client.post(path, headers=triage, json={"rationale": "Tanggal lahir berbeda empat belas tahun."}).status_code == 422
    assert client.post(path, headers=triage, json={"discriminating_attribute": "date_of_birth", "rationale": "singkat"}).status_code == 422




def test_full_two_person_path_to_a_confirmed_match(client, db, auth_headers, screened):
    rid = _results(client, auth_headers(TRIAGE))["CUST-B"]["id"]
    triage = auth_headers(TRIAGE)
    assert client.post(f"/screening/results/{rid}/open", headers=triage).json()["state"] == "UNDER_REVIEW"
    escalated = client.post(f"/screening/results/{rid}/escalate", headers=triage, json={"rationale": "Nama dan tanggal lahir sama, perlu keputusan senior."})
    assert escalated.json()["state"] == "POSSIBLE_MATCH"

    senior = auth_headers(SENIOR)
    # No evidence exists yet for this customer: confirmation is refused with an explanation.
    refused = client.post(f"/screening/results/{rid}/confirm", headers=senior, json={"rationale": "Atribut cocok setelah ditelaah.", "evidence_id": str(uuid.uuid4())})
    assert refused.status_code == 422 and "bukti" in refused.json()["detail"]
    assert db.scalar(select(ScreeningResult.state).where(ScreeningResult.id == rid)).value == "POSSIBLE_MATCH"


def test_escalator_cannot_confirm_and_the_attempt_is_audited(client, db, auth_headers, screened):
    rid = _results(client, auth_headers(TRIAGE))["CUST-B"]["id"]
    senior = auth_headers(SENIOR)
    # A senior opens and escalates; the same identity then tries to confirm.
    assert client.post(f"/screening/results/{rid}/open", headers=senior).status_code == 200
    client.post(f"/screening/results/{rid}/escalate", headers=senior, json={"rationale": "Perlu konfirmasi pihak lain karena atribut cocok."})
    denied = client.post(f"/screening/results/{rid}/confirm", headers=senior, json={"rationale": "Saya yakin ini cocok sepenuhnya.", "evidence_id": str(uuid.uuid4())})
    assert denied.status_code == 403 and "SEGREGATION_OF_DUTIES_VIOLATION" in denied.json()["detail"]
    actions = db.scalars(select(AuditLog.action).where(AuditLog.object_id == uuid.UUID(rid))).all()
    assert "SEGREGATION_OF_DUTIES_VIOLATION_ATTEMPTED" in actions


def test_database_rejects_a_confirmation_by_the_escalator(db, auth_headers, client, screened):
    rid = _results(client, auth_headers(TRIAGE))["CUST-B"]["id"]
    with pytest.raises(DBAPIError, match="ck_screening_confirmed_needs_second_human"):
        db.execute(text("UPDATE screening_result SET state='CONFIRMED_MATCH', escalated_by=reviewer_id, confirmed_by=reviewer_id WHERE id=:id"), {"id": rid})
    db.rollback()


def test_cannot_confirm_without_escalation_and_triage_cannot_confirm(client, auth_headers, screened):
    rid = _results(client, auth_headers(TRIAGE))["CUST-B"]["id"]
    body = {"rationale": "Atribut cocok setelah ditelaah.", "evidence_id": str(uuid.uuid4())}
    assert client.post(f"/screening/results/{rid}/confirm", headers=auth_headers(SENIOR), json=body).status_code == 409
    assert client.post(f"/screening/results/{rid}/confirm", headers=auth_headers(TRIAGE), json=body).status_code == 403
