"""Grounding check: every amount, date, reference and name in a narrative must be in the package (FR-903, TRD §13.3).

The check is mechanical and independent of the provider. It cannot judge whether a
sentence is true, only whether its facts exist in the package the model was given.
"""
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from app.services.narrative_package import source_refs

FLAG_TYPES = (
    "UNSUPPORTED_ENTITY", "UNSUPPORTED_AMOUNT", "UNSUPPORTED_DATE", "UNSUPPORTED_REFERENCE",
    "MISSING_CITATION", "PROHIBITED_CONCLUSION", "NON_APPROVED_VOCABULARY",
)
# Sections 0-4 describe facts and need a citation in every paragraph; sections 5-6 only when they state figures.
CITATION_REQUIRED_SECTIONS = range(0, 5)

_CURRENCY = r"(?:IDR|Rp\.?|USD|EUR|SGD|JPY|MYR|AUD|GBP|CNY)"
_NUM = r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
AMOUNT_RE = re.compile(
    rf"(?:{_CURRENCY}\s*(?P<n1>{_NUM})(?:\s*(?P<mag>juta|miliar|milyar|triliun|million|billion))?)|(?P<n2>\b\d{{1,3}}(?:[.,]\d{{3}})+(?:[.,]\d{{1,2}})?\b)",
    re.IGNORECASE,
)
_MAGNITUDE = {"juta": Decimal(10) ** 6, "million": Decimal(10) ** 6, "miliar": Decimal(10) ** 9, "milyar": Decimal(10) ** 9, "billion": Decimal(10) ** 9, "triliun": Decimal(10) ** 12}
_MONTHS = {
    "januari": 1, "january": 1, "februari": 2, "february": 2, "maret": 3, "march": 3, "april": 4, "mei": 5, "may": 5, "juni": 6, "june": 6,
    "juli": 7, "july": 7, "agustus": 8, "august": 8, "september": 9, "oktober": 10, "october": 10, "november": 11, "desember": 12, "december": 12,
}
ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DMY_DATE = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b")
WORD_DATE = re.compile(r"\b(\d{1,2})\s+(" + "|".join(_MONTHS) + r")\s+(\d{4})\b", re.IGNORECASE)
REFERENCE = re.compile(r"\b(?:CUST|ACC|TXN|CASE|CAS|EVD|ALR|SCR|NAR|CP|CPT|MER|DEV|WL|EXT)-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*\b")
UUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
ORG_NAME = re.compile(r"\b(?:PT|CV|UD)\s+(?:[A-Z][\w&]*(?:\s+|\b)){1,4}")
PERSON_NAME = re.compile(r"\b[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,}){1,3}\b")
# Sentence-opening words that are capitalised without being part of a name.
SENTENCE_STARTERS = {
    "Pada", "Untuk", "Tidak", "Terdapat", "Hasil", "Sinyal", "Alert", "Evidence", "Subjek", "Daftar", "Pemeriksaan", "Berdasarkan",
    "Aturan", "Transaksi", "Catatan", "Belum", "Sistem", "Perlu", "Keputusan", "Peninjau", "Pola", "Paket", "Graf", "Relasi", "Data",
    "Alasan", "Kode", "Dalam", "Dengan", "Semua", "Seluruh", "Rekomendasi", "Kesenjangan", "Apa", "Mengapa",
}
PROHIBITED = re.compile(
    r"terbukti|bersalah|pelaku|penipu|pencuci(?:an)? uang|pencucian uang|kriminal|tindak pidana|kejahatan|fraudster|launderer|guilty|criminal|"
    r"money laundering|laundering|melakukan penipuan",
    re.IGNORECASE,
)
BARE_MATCH = re.compile(r"(?<![A-Za-z_])(?<!potential )(?<!possible )(?<!confirmed )(?:match(?:es|ed)?|hits?)(?![A-Za-z_])", re.IGNORECASE)


def parse_number(text: str) -> Decimal | None:
    s = text.strip()
    has_dot, has_comma = "." in s, "," in s
    decimal_sep = None
    if has_dot and has_comma:
        decimal_sep = "." if s.rfind(".") > s.rfind(",") else ","
    elif has_dot or has_comma:
        sep = "." if has_dot else ","
        if s.count(sep) == 1 and len(s.split(sep)[1]) != 3:
            decimal_sep = sep
    try:
        if decimal_sep:
            whole, frac = s.rsplit(decimal_sep, 1)
            return Decimal(f"{re.sub(r'[.,]', '', whole)}.{frac}")
        return Decimal(re.sub(r"[.,]", "", s))
    except InvalidOperation:
        return None


def extract_amounts(text: str) -> list[tuple[str, Decimal, bool]]:
    """(as written, value, approximate). Only money-like figures: currency-prefixed, or with thousand separators."""
    out = []
    for m in AMOUNT_RE.finditer(text):
        raw = m.group("n1") or m.group("n2")
        value = parse_number(raw)
        if value is None:
            continue
        magnitude = m.group("mag")
        if magnitude:
            out.append((m.group(0).strip(), value * _MAGNITUDE[magnitude.lower()], True))
        else:
            out.append((m.group(0).strip(), value, False))
    return out


def extract_dates(text: str) -> list[tuple[str, date]]:
    out = []
    for m in ISO_DATE.finditer(text):
        try:
            out.append((m.group(0), date(int(m.group(1)), int(m.group(2)), int(m.group(3)))))
        except ValueError:
            pass
    for m in DMY_DATE.finditer(text):
        try:
            out.append((m.group(0), date(int(m.group(3)), int(m.group(2)), int(m.group(1)))))
        except ValueError:
            pass
    for m in WORD_DATE.finditer(text):
        try:
            out.append((m.group(0), date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1)))))
        except ValueError:
            pass
    return out


def extract_names(text: str) -> list[str]:
    found: list[str] = [m.group(0).strip() for m in ORG_NAME.finditer(text)]
    for m in PERSON_NAME.finditer(text):
        words = m.group(0).split()
        while words and words[0] in SENTENCE_STARTERS:
            words.pop(0)
        if len(words) >= 2:
            found.append(" ".join(words))
    return found


class PackageIndex:
    """Everything the model was allowed to know, in comparable form."""

    def __init__(self, package: dict) -> None:
        self.text = json.dumps(package, ensure_ascii=False, default=str).lower()
        self.refs = source_refs(package)
        self.amounts = {v.quantize(Decimal("0.01")) for _, v in (
            (t, parse_number(t)) for t in re.findall(r"\d+(?:[.,]\d+)*", self.text)
        ) if v is not None}
        self.dates = {d for _, d in extract_dates(json.dumps(package, default=str))}

    def has_text(self, value: str) -> bool:
        return value.lower() in self.text

    def has_amount(self, value: Decimal, approximate: bool) -> bool:
        if value.quantize(Decimal("0.01")) in self.amounts:
            return True
        if approximate:
            return any(a > 0 and abs(a - value) / a <= Decimal("0.05") for a in self.amounts if a >= Decimal(10) ** 5)
        return False


def check(package: dict, sections: list[dict]) -> list[dict]:
    """Returns flags as dicts: section_index, paragraph_index, flag_type, extracted_value. Empty means nothing unsupported was found."""
    index = PackageIndex(package)
    flags: list[dict] = []
    seen: set[tuple] = set()

    def add(si: int, pi: int, flag_type: str, value: str) -> None:
        key = (si, pi, flag_type, value)
        if key not in seen:
            seen.add(key)
            flags.append({"section_index": si, "paragraph_index": pi, "flag_type": flag_type, "extracted_value": value})

    for si, section in enumerate(sections):
        for pi, paragraph in enumerate(section.get("paragraphs", [])):
            text = paragraph.get("text", "")
            citations = paragraph.get("citations") or []
            for citation in citations:
                if (citation.get("type"), citation.get("id")) not in index.refs:
                    add(si, pi, "UNSUPPORTED_REFERENCE", f"{citation.get('type')}:{citation.get('id')}")
            states_figures = bool(re.search(r"\d", text)) or bool(REFERENCE.search(text))
            if not citations and (si in CITATION_REQUIRED_SECTIONS or states_figures):
                add(si, pi, "MISSING_CITATION", text[:60])
            for raw, value, approx in extract_amounts(text):
                if not index.has_amount(value, approx):
                    add(si, pi, "UNSUPPORTED_AMOUNT", raw)
            for raw, value in extract_dates(text):
                if value not in index.dates:
                    add(si, pi, "UNSUPPORTED_DATE", raw)
            for raw in REFERENCE.findall(text) + UUID_RE.findall(text):
                if not index.has_text(raw):
                    add(si, pi, "UNSUPPORTED_REFERENCE", raw)
            for name in extract_names(text):
                if not index.has_text(name):
                    add(si, pi, "UNSUPPORTED_ENTITY", name)
            for m in PROHIBITED.finditer(text):
                add(si, pi, "PROHIBITED_CONCLUSION", m.group(0))
            for m in BARE_MATCH.finditer(text):
                add(si, pi, "NON_APPROVED_VOCABULARY", m.group(0))
    return flags
