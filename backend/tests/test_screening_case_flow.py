"""Screening meets the case: confirmation rests on evidence, and unresolved results block closure (FR-503, FR-805)."""
import pytest

from app.models.enums import UserRole

ADMIN, TRIAGE, INV, SENIOR, MLRO = (
    UserRole.ROLE_ADMIN, UserRole.ROLE_TRIAGE, UserRole.ROLE_INVESTIGATOR, UserRole.ROLE_SENIOR_INVESTIGATOR, UserRole.ROLE_MLRO,
)


@pytest.fixture()
def case_with_screening(client, auth_headers, sample_alerts):
    alert = sample_alerts["CUST-001"]
    client.post(f"/alerts/{alert.id}/disposition", headers=auth_headers(TRIAGE),
                json={"decision": "escalate", "reason": "Setoran berulang di bawah ambang pada dua rekening."})
    case = client.post("/cases", headers=auth_headers(INV), json={"alert_id": str(alert.id)}).json()
    assert client.post("/screening/watchlists/sample", headers=auth_headers(ADMIN)).status_code == 201
    assert client.post("/screening/runs", headers=auth_headers(UserRole.ROLE_ANALYST)).status_code == 201
    items = client.get("/screening/results", headers=auth_headers(TRIAGE), params={"open_only": "true"}).json()["items"]
    mine = next(i for i in items if i["party"]["customer_ref"] == "CUST-001")
    return case, mine["id"]


def _evidence(client, auth_headers, case_id):
    res = client.post(
        f"/cases/{case_id}/evidence", headers=auth_headers(INV),
        params={"evidence_type": "NOTE", "description": "Perbandingan tanggal lahir dengan dokumen sintetis"},
        files={"file": ("catatan.txt", b"tanggal lahir sama dengan record daftar", "text/plain")},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_unresolved_screening_blocks_submitting_the_case_and_names_the_condition(client, auth_headers, case_with_screening):
    case, result_id = case_with_screening
    response = client.post(f"/cases/{case['id']}/submit-closure", headers=auth_headers(INV), json={"reason": "[TUTUP] Tidak ada tindakan lanjutan yang diperlukan."})
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "GUARD_NOT_MET"
    assert detail["unmet_conditions"][0]["condition"] == "SCREENING_RESOLVED"
    assert detail["unmet_conditions"][0]["unresolved"] == [result_id]


def test_confirmation_with_evidence_from_a_second_person_succeeds(client, auth_headers, case_with_screening):
    case, rid = case_with_screening
    triage = auth_headers(TRIAGE)
    client.post(f"/screening/results/{rid}/open", headers=triage)
    client.post(f"/screening/results/{rid}/escalate", headers=triage, json={"rationale": "Nama sama persis; tanggal lahir belum dapat dibandingkan."})
    evidence_id = _evidence(client, auth_headers, case["id"])

    detail = client.get(f"/screening/results/{rid}", headers=auth_headers(SENIOR)).json()
    assert [e["id"] for e in detail["eligible_evidence"]] == [evidence_id]

    done = client.post(f"/screening/results/{rid}/confirm", headers=auth_headers(SENIOR),
                       json={"rationale": "Setelah ditelaah, atribut utama cocok dengan record daftar.", "evidence_id": evidence_id})
    assert done.status_code == 200
    body = done.json()
    assert body["state"] == "CONFIRMED_MATCH" and body["confirmation_evidence_id"] == evidence_id
    assert body["escalated_by_email"] != body["confirmed_by_email"]
    # The subject already has a case, so no follow-up task is flagged.
    assert body["needs_case"] is False


def test_a_dismissed_result_no_longer_blocks_the_case(client, auth_headers, case_with_screening):
    case, rid = case_with_screening
    triage = auth_headers(TRIAGE)
    client.post(f"/screening/results/{rid}/open", headers=triage)
    ok = client.post(f"/screening/results/{rid}/dismiss", headers=triage,
                     json={"discriminating_attribute": "date_of_birth", "rationale": "Tanggal lahir berbeda empat belas tahun."})
    assert ok.status_code == 200 and ok.json()["state"] == "DISMISSED_NO_MATCH"
    submit = client.post(f"/cases/{case['id']}/submit-closure", headers=auth_headers(INV), json={"reason": "[TUTUP] Tidak ada tindakan lanjutan yang diperlukan."})
    assert submit.status_code == 200
    draft = client.get(f"/cases/{case['id']}/report-draft", headers=auth_headers(INV)).json()
    assert "DISMISSED_NO_MATCH" in draft["text"]


def test_screening_run_with_no_customers_does_not_crash(client, auth_headers):
    assert client.post("/screening/watchlists/sample", headers=auth_headers(ADMIN)).status_code == 201
    res = client.post("/screening/runs", headers=auth_headers(UserRole.ROLE_ANALYST))
    assert res.status_code == 201
    assert res.json()["in_scope"] == 0 and res.json()["screened"] == 0
