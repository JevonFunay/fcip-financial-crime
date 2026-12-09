from datetime import date

import pytest

from app.services import screening_match as sm


def test_honorifics_diacritics_and_punctuation_are_removed():
    assert sm.normalize_name("Bapak H. Budi  Santoso, Drs.") == ["budi", "santoso"]
    assert sm.normalize_name("Ñandi Pérez") == ["nandi", "perez"]


def test_indonesian_spelling_variants_share_a_phonetic_key():
    assert sm.phonetic_key("soeharto") == sm.phonetic_key("suharto")
    assert sm.phonetic_key("djoko") == sm.phonetic_key("joko")
    assert sm.phonetic_key("tjahya") == sm.phonetic_key("cahya")


def test_identical_names_score_one_and_unrelated_names_score_low():
    assert sm.name_score(["budi", "santoso"], ["budi", "santoso"]) == 1.0
    assert sm.name_score(["budi", "santoso"], ["agus", "pratama"]) < 0.6


def test_token_order_does_not_hide_a_similar_name():
    assert sm.name_score(["santoso", "budi"], ["budi", "santoso"]) > 0.9


def test_a_shared_first_name_alone_stays_below_the_default_threshold():
    assert sm.name_score(["budi", "hartono"], ["budi", "santoso"]) < sm.DEFAULT_THRESHOLD


def test_secondary_attributes_report_what_matches_and_what_differs():
    result = sm.secondary_score(date(1985, 3, 14), "ID", date(1971, 6, 2), {"ID"})
    assert result.matched == ["country"] and result.differing == ["date_of_birth"] and result.score == 0.5
    assert sm.secondary_score(None, None, date(1971, 6, 2), {"ID"}).score is None


def test_missing_secondary_data_does_not_penalise_the_name_score():
    assert sm.combined_score(0.9, None, 0.3) == 0.9
    assert sm.combined_score(1.0, 0.5, 0.3) == 0.85


@pytest.mark.parametrize("a,b,expected", [("martha", "marhta", 0.96), ("abc", "xyz", 0.0)])
def test_jaro_winkler_reference_values(a, b, expected):
    assert sm.jaro_winkler(a, b) == pytest.approx(expected, abs=0.01)
