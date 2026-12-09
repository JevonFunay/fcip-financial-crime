"""Name and attribute similarity for watchlist screening (TRD §10.4, FR-502).

Pure functions, no database. The score is an observation of similarity, never a
finding: the caller stores it as POTENTIAL_MATCH and a human decides.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

ALGORITHM_VERSION = "screen_v1"
DEFAULT_THRESHOLD = 0.85
DEFAULT_SECONDARY_WEIGHT = 0.30
HIGH_FREQUENCY_PERCENTILE = 95
MIN_FREQUENCY_FOR_FLAG = 3
DOB_TOLERANCE_DAYS = 366

# Honorifics and titles are removed before comparison (TRD §10.4).
HONORIFICS = frozenset({"bapak", "ibu", "bpk", "hj", "haji", "hajjah", "drs", "dra", "ir", "st", "md", "dr", "prof", "h"})
# Indonesian orthographic variants; applied only to build the phonetic key.
_PHONETIC_RULES = (("oe", "u"), ("dj", "j"), ("tj", "c"), ("kh", "h"), ("sj", "s"), ("ph", "f"), ("y", "i"), ("w", "u"), ("v", "f"), ("q", "k"), ("x", "ks"))


def normalize_name(name: str) -> list[str]:
    """NFKD, strip diacritics, lower-case, drop punctuation and honorifics; returns tokens in order."""
    decomposed = unicodedata.normalize("NFKD", name)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()
    cleaned = re.sub(r"[^a-z0-9\s]", " ", stripped)
    return [token for token in cleaned.split() if token not in HONORIFICS]


def phonetic_key(token: str) -> str:
    key = token
    for source, target in _PHONETIC_RULES:
        key = key.replace(source, target)
    return re.sub(r"(.)\1+", r"\1", key)


def jaro_winkler(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    window = max(len(a), len(b)) // 2 - 1
    a_matched = [False] * len(a)
    b_matched = [False] * len(b)
    matches = 0
    for i, ch in enumerate(a):
        for j in range(max(0, i - window), min(len(b), i + window + 1)):
            if not b_matched[j] and b[j] == ch:
                a_matched[i] = b_matched[j] = True
                matches += 1
                break
    if matches == 0:
        return 0.0
    transpositions = 0
    j = 0
    for i, matched in enumerate(a_matched):
        if matched:
            while not b_matched[j]:
                j += 1
            if a[i] != b[j]:
                transpositions += 1
            j += 1
    jaro = (matches / len(a) + matches / len(b) + (matches - transpositions / 2) / matches) / 3
    prefix = 0
    for x, y in zip(a, b):
        if x != y or prefix == 4:
            break
        prefix += 1
    return jaro + prefix * 0.1 * (1 - jaro)


TOKEN_FLOOR = 0.88


def _token_similarity(a: str, b: str) -> float:
    """Two tokens count as the same name part only when they are clearly close; 'hartono' is not 'santoso'."""
    score = jaro_winkler(a, b)
    return score if score >= TOKEN_FLOOR else 0.0


def _token_set_score(a: list[str], b: list[str]) -> float:
    """Each token is paired with its best counterpart; averaged both ways so extra tokens cost something."""
    if not a or not b:
        return 0.0
    forward = sum(max(_token_similarity(x, y) for y in b) for x in a) / len(a)
    backward = sum(max(_token_similarity(y, x) for x in a) for y in b) / len(b)
    return (forward + backward) / 2


def name_score(customer_tokens: list[str], record_tokens: list[str]) -> float:
    """Token-set similarity, ordered Jaro-Winkler and a phonetic component, 0.40/0.35/0.25."""
    if not customer_tokens or not record_tokens:
        return 0.0
    token_set = _token_set_score(customer_tokens, record_tokens)
    # Name order varies (given name first or last), so the better of original and sorted order is used.
    ordered = max(
        jaro_winkler(" ".join(customer_tokens), " ".join(record_tokens)),
        jaro_winkler(" ".join(sorted(customer_tokens)), " ".join(sorted(record_tokens))),
    )
    phonetic = _token_set_score([phonetic_key(t) for t in customer_tokens], [phonetic_key(t) for t in record_tokens])
    return round(0.40 * token_set + 0.35 * ordered + 0.25 * phonetic, 3)


@dataclass
class SecondaryResult:
    score: float | None
    matched: list[str] = field(default_factory=list)
    differing: list[str] = field(default_factory=list)


def secondary_score(
    customer_dob: date | None, customer_country: str | None, record_dob: date | None, record_countries: set[str]
) -> SecondaryResult:
    """Date of birth and country, only where both sides have a value."""
    parts: list[float] = []
    matched: list[str] = []
    differing: list[str] = []
    if customer_dob and record_dob:
        gap = abs((customer_dob - record_dob).days)
        if gap == 0:
            parts.append(1.0); matched.append("date_of_birth")
        elif gap <= DOB_TOLERANCE_DAYS:
            parts.append(0.7); matched.append("date_of_birth")
        elif customer_dob.year == record_dob.year:
            parts.append(0.5); matched.append("date_of_birth")
        else:
            parts.append(0.0); differing.append("date_of_birth")
    if customer_country and record_countries:
        if customer_country.upper() in record_countries:
            parts.append(1.0); matched.append("country")
        else:
            parts.append(0.0); differing.append("country")
    return SecondaryResult(round(sum(parts) / len(parts), 3) if parts else None, matched, differing)


def combined_score(name: float, secondary: float | None, weight: float) -> float:
    """With no comparable secondary attribute the name score stands alone; it is not penalised."""
    return round((1 - weight) * name + weight * (name if secondary is None else secondary), 3)
