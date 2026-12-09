from datetime import date
from decimal import Decimal

import pytest

from app.services import narrative_grounding as g
from app.services.narrative_package import SECTION_NAMES

PACKAGE = {
    "case": {"source_ref": {"type": "CASE", "id": "CASE-000001"}, "case_number": "CASE-000001"},
    "subjects": [{"source_ref": {"type": "CUSTOMER", "id": "CUST-001"}, "full_name": "Budi Santoso", "customer_ref": "CUST-001"}],
    "alerts": [{"source_ref": {"type": "ALERT", "id": "11111111-1111-1111-1111-111111111111"}, "reason": "5 transaksi",
                "transaction_summary": {"count": 5, "totals": {"IDR": "2245000000.00"}, "date_range": ["2026-04-06", "2026-04-11"], "counterparty_refs": ["****0123"]}}],
}
SUBJECT = {"type": "CUSTOMER", "id": "CUST-001"}
ALERT = {"type": "ALERT", "id": "11111111-1111-1111-1111-111111111111"}


def _sections(text, citations=(ALERT,), index=1):
    sections = [{"name": n, "paragraphs": []} for n in SECTION_NAMES]
    sections[index]["paragraphs"] = [{"text": text, "citations": list(citations)}]
    return sections


def _flags(text, **kw):
    return {(f["flag_type"], f["extracted_value"]) for f in g.check(PACKAGE, _sections(text, **kw))}


@pytest.mark.parametrize("text,value", [
    ("IDR 2.245.000.000,00", Decimal("2245000000.00")), ("Rp2,245,000,000.00", Decimal("2245000000.00")),
    ("IDR 450000000.00", Decimal("450000000.00")), ("2.245.000.000", Decimal("2245000000")), ("USD 1,250.50", Decimal("1250.50")),
])
def test_money_is_read_in_indonesian_and_english_notation(text, value):
    assert [v for _, v, _ in g.extract_amounts(text)] == [value]


def test_plain_counts_are_not_mistaken_for_money():
    assert g.extract_amounts("terdapat 5 transaksi dan 12 counterparty") == []


def test_dates_are_read_in_three_formats():
    found = {d for _, d in g.extract_dates("2026-04-06, 06-04-2026 dan 6 April 2026")}
    assert found == {date(2026, 4, 6)}


def test_supported_facts_raise_no_flag():
    assert _flags("Tercatat 5 transaksi total IDR 2.245.000.000,00 antara 2026-04-06 dan 11 April 2026 untuk Budi Santoso (CUST-001).") == set()


def test_a_changed_amount_is_flagged():
    assert ("UNSUPPORTED_AMOUNT", "IDR 2.300.000.000") in _flags("Total IDR 2.300.000.000 pada alert ini.")


def test_a_spoken_magnitude_close_to_the_package_amount_is_accepted_but_a_far_one_is_not():
    assert not any(t == "UNSUPPORTED_AMOUNT" for t, _ in _flags("Totalnya sekitar IDR 2,2 miliar."))
    assert ("UNSUPPORTED_AMOUNT", "IDR 9 miliar") in _flags("Totalnya IDR 9 miliar.")


def test_a_date_outside_the_package_is_flagged():
    assert ("UNSUPPORTED_DATE", "2026-05-01") in _flags("Terjadi pada 2026-05-01.")


def test_an_entity_and_a_reference_outside_the_package_are_flagged():
    flags = _flags("Dana dikirim ke Rudi Hartono melalui ACC-9999.")
    assert ("UNSUPPORTED_ENTITY", "Rudi Hartono") in flags and ("UNSUPPORTED_REFERENCE", "ACC-9999") in flags


def test_a_citation_that_does_not_resolve_to_the_package_is_flagged():
    assert ("UNSUPPORTED_REFERENCE", "ALERT:ffffffff-ffff-ffff-ffff-ffffffffffff") in _flags("Alert tercatat.", citations=[{"type": "ALERT", "id": "ffffffff-ffff-ffff-ffff-ffffffffffff"}])


def test_a_factual_paragraph_without_citation_is_flagged():
    assert any(t == "MISSING_CITATION" for t, _ in _flags("Tercatat 5 transaksi.", citations=[]))


def test_conclusions_of_wrongdoing_are_flagged():
    assert ("PROHIBITED_CONCLUSION", "terbukti") in _flags("Subjek terbukti melakukan pelanggaran.")


def test_unqualified_match_wording_is_flagged_but_the_four_state_words_are_not():
    assert ("NON_APPROVED_VOCABULARY", "match") in _flags("Terjadi match dengan daftar.")
    assert _flags("Status POTENTIAL_MATCH dan DISMISSED_NO_MATCH tercatat.") == set()
