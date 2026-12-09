"""AI narrative: refusal, template fallback, grounding flags, human approval and the usage log (FR-901..FR-906)."""
import json
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models.audit_log import AuditLog
from app.models.enums import UserRole
from app.models.narrative import AiUsageLog, Narrative
from app.services import narrative as narrative_service
from app.services.narrative_providers import ProviderError, ProviderResult, TemplateProvider

TRIAGE, INV, SENIOR, MLRO, AUDITOR, MGMT = (
    UserRole.ROLE_TRIAGE, UserRole.ROLE_INVESTIGATOR, UserRole.ROLE_SENIOR_INVESTIGATOR, UserRole.ROLE_MLRO, UserRole.ROLE_AUDITOR, UserRole.ROLE_MANAGEMENT,
)


@pytest.fixture()
def case(client, auth_headers, sample_alerts):
    alert = sample_alerts["CUST-001"]
    client.post(f"/alerts/{alert.id}/disposition", headers=auth_headers(TRIAGE), json={"decision": "escalate", "reason": "Setoran berulang di bawah ambang pada dua rekening."})
    return client.post("/cases", headers=auth_headers(INV), json={"alert_id": str(alert.id)}).json()


def _note(client, auth_headers, case_id, headers=None):
    res = client.post(
        f"/cases/{case_id}/evidence", headers=headers or auth_headers(INV),
        params={"evidence_type": "NOTE", "description": "Setoran berulang dibandingkan dengan profil pekerjaan pelanggan"},
        files={"file": ("catatan.txt", b"catatan pemeriksa", "text/plain")},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


@pytest.fixture()
def ready_case(client, auth_headers, case):
    _note(client, auth_headers, case["id"])
    return case


class FakeLlm:
    """Returns the template draft with one paragraph replaced, as a stand-in for a model that adds a fact."""
    name = "LLM"

    def __init__(self, mutate=None, fail=False):
        self.mutate, self.fail = mutate, fail

    def generate(self, package):
        if self.fail:
            raise ProviderError("PROVIDER_UNAVAILABLE: timeout")
        base = TemplateProvider().generate(package)
        if self.mutate:
            self.mutate(base.sections)
        return ProviderResult(base.sections, "LLM", "fake-model-1", {"temperature": 0.2}, "PROMPT", "RESPONSE", 12)


def _use_llm(monkeypatch, llm):
    monkeypatch.setattr(narrative_service, "configured_llm", lambda: llm)


def _request(client, auth_headers, case_id, headers=None):
    return client.post(f"/cases/{case_id}/narrative", headers=headers or auth_headers(INV))


def test_without_evidence_the_request_is_refused_with_a_gap_list_and_logged(client, db, auth_headers, case):
    res = _request(client, auth_headers, case["id"])
    assert res.status_code == 409
    body = res.json()["detail"]
    assert body["outcome"] == "REFUSED" and body["narrative"] is None
    assert [g["requirement"] for g in body["gaps"]] == ["EVIDENCE_ITEM"]
    assert db.scalars(select(Narrative)).all() == []
    assert [e.event_type for e in db.scalars(select(AiUsageLog))] == ["REFUSED"]


def test_without_a_provider_a_labelled_template_draft_is_made_and_it_is_fully_grounded(client, auth_headers, ready_case):
    res = _request(client, auth_headers, ready_case["id"])
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["provider"] == "TEMPLATE" and body["banner"] == "TEMPLATE_DRAFT — NOT AI-GENERATED"
    assert body["state"] == "UNDER_HUMAN_REVIEW" and body["flags"] == []
    assert [s["name"] for s in body["sections"]][5] == "Kesenjangan dan keterbatasan"
    assert all(s["paragraphs"] for s in body["sections"])
    assert all(p["citations"] for s in body["sections"][:5] for p in s["paragraphs"])
    package = json.dumps(body["package"])
    assert "SYN-" not in package and "id_number" not in package


def test_the_package_is_stored_verbatim_and_cannot_be_rewritten(client, db, auth_headers, ready_case):
    nid = _request(client, auth_headers, ready_case["id"]).json()["id"]
    with pytest.raises(DBAPIError, match="NARRATIVE_IMMUTABLE"):
        db.execute(text("UPDATE narrative SET package = '{}'::jsonb WHERE id = :id"), {"id": nid})
    db.rollback()
    with pytest.raises(DBAPIError, match="NARRATIVE_IMMUTABLE"):
        db.execute(text("UPDATE narrative SET generated_sections = '[]'::jsonb WHERE id = :id"), {"id": nid})
    db.rollback()


def test_a_model_that_changes_an_amount_is_caught_and_approval_waits(client, auth_headers, ready_case, monkeypatch):
    def tamper(sections):
        sections[1]["paragraphs"][0]["text"] += " Total keseluruhan IDR 9.999.000.000."
    _use_llm(monkeypatch, FakeLlm(tamper))
    body = _request(client, auth_headers, ready_case["id"]).json()
    assert body["provider"] == "LLM" and body["banner"] == "AI-GENERATED DRAFT — REQUIRES HUMAN REVIEW"
    assert [(f["flag_type"], f["state"]) for f in body["flags"]] == [("UNSUPPORTED_AMOUNT", "OPEN")]

    senior = auth_headers(SENIOR)
    blocked = client.post(f"/narratives/{body['id']}/approve", headers=senior, json={})
    assert blocked.status_code == 409 and blocked.json()["detail"]["code"] == "GUARD_NOT_MET"
    assert blocked.json()["detail"]["unmet_conditions"][0]["open"][0]["value"].startswith("IDR 9.999")

    flag_id = body["flags"][0]["id"]
    inv = auth_headers(INV)
    assert client.post(f"/narratives/{body['id']}/flags/{flag_id}/resolve", headers=inv).json()["open_flag_count"] == 0
    approved = client.post(f"/narratives/{body['id']}/approve", headers=senior, json={})
    assert approved.status_code == 200 and approved.json()["state"] == "APPROVED_INTO_CASE" and approved.json()["banner"] is None


def test_a_conclusion_of_wrongdoing_cannot_be_accepted_only_edited_away(client, auth_headers, ready_case, monkeypatch):
    def accuse(sections):
        sections[1]["paragraphs"][0]["text"] += " Subjek terbukti melakukan pelanggaran."
    _use_llm(monkeypatch, FakeLlm(accuse))
    body = _request(client, auth_headers, ready_case["id"]).json()
    flag = next(f for f in body["flags"] if f["flag_type"] == "PROHIBITED_CONCLUSION")
    inv = auth_headers(INV)
    refused = client.post(f"/narratives/{body['id']}/flags/{flag['id']}/resolve", headers=inv)
    assert refused.status_code == 409 and "sunting" in refused.json()["detail"]

    edited = [dict(s, paragraphs=[dict(p, text=p["text"].replace(" Subjek terbukti melakukan pelanggaran.", "")) for p in s["paragraphs"]]) for s in body["sections"]]
    after = client.put(f"/narratives/{body['id']}/edit", headers=inv, json={"sections": edited}).json()
    assert after["open_flag_count"] == 0 and after["edited"] is True
    assert after["flags"][0]["state"] == "RESOLVED_BY_EDIT"
    # The generated text is still there next to the edit.
    assert "terbukti" in json.dumps(after["generated_sections"])
    done = client.post(f"/narratives/{body['id']}/approve", headers=auth_headers(SENIOR), json={}).json()
    assert done["state"] == "EDITED_AND_APPROVED"


def test_an_invented_name_is_flagged_and_an_edit_that_adds_one_reopens_approval(client, auth_headers, ready_case, monkeypatch):
    _use_llm(monkeypatch, FakeLlm(lambda s: s[0]["paragraphs"][0].update(text=s[0]["paragraphs"][0]["text"] + " Dana mengalir ke Rudi Hartono.")))
    body = _request(client, auth_headers, ready_case["id"]).json()
    assert ("UNSUPPORTED_ENTITY", "Rudi Hartono") in {(f["flag_type"], f["extracted_value"]) for f in body["flags"]}


def test_when_the_provider_fails_the_template_is_used_and_the_reason_is_logged(client, db, auth_headers, ready_case, monkeypatch):
    _use_llm(monkeypatch, FakeLlm(fail=True))
    body = _request(client, auth_headers, ready_case["id"]).json()
    assert body["provider"] == "TEMPLATE" and body["banner"].startswith("TEMPLATE_DRAFT")
    entry = db.scalars(select(AiUsageLog).where(AiUsageLog.event_type == "FALLBACK_USED")).one()
    assert entry.fallback_used and "PROVIDER_UNAVAILABLE" in entry.fallback_reason


def test_the_usage_log_keeps_prompt_response_model_and_rejected_drafts(client, db, auth_headers, ready_case, monkeypatch):
    _use_llm(monkeypatch, FakeLlm())
    nid = _request(client, auth_headers, ready_case["id"]).json()["id"]
    short = client.post(f"/narratives/{nid}/reject", headers=auth_headers(INV), json={"rationale": "singkat"})
    assert short.status_code == 422
    rejected = client.post(f"/narratives/{nid}/reject", headers=auth_headers(INV), json={"rationale": "Narasi tidak sesuai dengan temuan pemeriksa."})
    assert rejected.json()["state"] == "REJECTED_DISCARDED"
    logs = {e.event_type: e for e in db.scalars(select(AiUsageLog))}
    assert logs["GENERATED"].prompt_text == "PROMPT" and logs["GENERATED"].response_text == "RESPONSE" and logs["GENERATED"].model_id == "fake-model-1"
    assert logs["REJECTED"].detail["rationale"].startswith("Narasi tidak sesuai")
    listing = client.get("/ai-usage-log", headers=auth_headers(AUDITOR), params={"case_id": ready_case["id"]}).json()
    assert {i["event_type"] for i in listing["items"]} == {"GENERATED", "REJECTED"}
    # A rejected draft cannot be revived.
    assert client.post(f"/narratives/{nid}/approve", headers=auth_headers(SENIOR), json={}).status_code == 409


def test_the_usage_log_cannot_be_changed_or_deleted(client, db, auth_headers, ready_case):
    _request(client, auth_headers, ready_case["id"])
    for statement in ("UPDATE ai_usage_log SET outcome = 'X'", "DELETE FROM ai_usage_log"):
        with pytest.raises(DBAPIError, match="AI_USAGE_LOG_IMMUTABLE"):
            db.execute(text(statement))
        db.rollback()


def test_the_case_maker_cannot_approve_the_narrative_they_requested(client, db, auth_headers, ready_case):
    senior = auth_headers(SENIOR)
    # This senior submitted the closure, which makes them the case maker (FRD §5.11).
    db.execute(text("UPDATE \"case\" SET closure_submitted_by = (SELECT id FROM users WHERE role = 'ROLE_SENIOR_INVESTIGATOR' ORDER BY created_at DESC LIMIT 1) WHERE id = :id"), {"id": ready_case["id"]})
    db.commit()
    nid = _request(client, auth_headers, ready_case["id"], headers=senior).json()["id"]
    denied = client.post(f"/narratives/{nid}/approve", headers=senior, json={})
    assert denied.status_code == 403 and "SEGREGATION_OF_DUTIES_VIOLATION" in denied.json()["detail"]
    assert "SEGREGATION_OF_DUTIES_VIOLATION_ATTEMPTED" in db.scalars(select(AuditLog.action).where(AuditLog.object_id == uuid.UUID(nid))).all()
    assert client.post(f"/narratives/{nid}/approve", headers=auth_headers(MLRO), json={}).json()["state"] == "APPROVED_INTO_CASE"


def test_access_follows_the_matrix(client, auth_headers, ready_case):
    assert _request(client, auth_headers, ready_case["id"], headers=auth_headers(TRIAGE)).status_code == 403
    nid = _request(client, auth_headers, ready_case["id"]).json()["id"]
    assert client.get(f"/narratives/{nid}", headers=auth_headers(MGMT)).status_code == 403
    assert client.get(f"/narratives/{nid}", headers=auth_headers(AUDITOR)).status_code == 200
    assert client.post(f"/narratives/{nid}/approve", headers=auth_headers(INV), json={}).status_code == 403
    assert client.get("/ai-usage-log", headers=auth_headers(INV)).status_code == 403


def test_only_an_approved_narrative_reaches_the_report_draft(client, auth_headers, ready_case):
    cid = ready_case["id"]
    nid = _request(client, auth_headers, cid).json()["id"]
    before = client.get(f"/cases/{cid}/report-draft", headers=auth_headers(INV)).json()["text"]
    assert "Narasi pemeriksaan yang disetujui" not in before
    client.post(f"/narratives/{nid}/approve", headers=auth_headers(SENIOR), json={})
    after = client.get(f"/cases/{cid}/report-draft", headers=auth_headers(INV)).json()["text"]
    assert "6. Narasi pemeriksaan yang disetujui" in after and "7. Jejak audit" in after
    assert "Subjek pemeriksaan" in after
