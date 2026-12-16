"""Column mapping for a labelled dataset: suggestions, then validation through the canonical normalizer.

The user decides which source column feeds which canonical field, which column
is the label and which of its values count as positive. Validation is the same
code the offline pipeline and the live upload use (`normalize_frame`), so a
row that would be quarantined at upload is quarantined here too, with the same
reason. Fields a dataset does not have are filled with an explicit, recorded
neutral value (never a guessed fact), and the notes say so.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from app.ml.behavioral.standardize import NormalizationError, normalize_frame
from app.services.tabular import FORMAT_PARQUET, TableFileError, detect_format, parquet_to_frame

# Canonical fields the lab can map, in display order. "required" fields must be
# mapped; the rest have a documented fallback or simply stay empty.
FIELDS: tuple[dict, ...] = (
    {"key": "transaction_ref", "label": "ID transaksi", "required": False,
     "help": "Unik per baris. Jika tidak ada, nomor baris dipakai sebagai ID.",
     "aliases": ("transactionref", "transactionid", "txnid", "txnref", "sourcetransactionreference", "transid",
                 "referenceid", "trxid")},
    {"key": "account_number", "label": "Rekening / ID akun", "required": True,
     "help": "Akun pemilik transaksi; riwayat dihitung per akun.",
     "aliases": ("accountnumber", "accountid", "account", "sourceaccountid", "nameorig", "accountno", "customerid",
                 "cardid", "walletid")},
    {"key": "transaction_date", "label": "Tanggal & waktu", "required": True,
     "help": "Dipakai untuk urutan waktu dan pembagian data latih/validasi/uji.",
     "aliases": ("transactiondate", "timestamp", "datetime", "valuedatetime", "txndate", "transactiontime",
                 "transactiondatetime", "date", "time", "createdat")},
    {"key": "amount", "label": "Nominal", "required": True, "help": "Nilai transaksi (positif).",
     "aliases": ("amount", "transactionamount", "amountoriginal", "amt", "value", "nominal")},
    {"key": "direction", "label": "Arah (masuk/keluar)", "required": False,
     "help": "IN/OUT, CREDIT/DEBIT. Jika tidak ada, semua baris dianggap keluar (DEBIT) dan dicatat.",
     "aliases": ("direction", "debitcredit", "drcr", "flow", "arah")},
    {"key": "channel", "label": "Kanal", "required": False,
     "help": "Jika tidak ada, diisi UNKNOWN dan dicatat.", "aliases": ("channel", "paymentchannel", "kanal")},
    {"key": "currency", "label": "Mata uang", "required": False,
     "help": "Kode 3 huruf. Jika tidak ada, mata uang default di bawah dipakai.",
     "aliases": ("currency", "currencyoriginal", "ccy", "currencycode")},
    {"key": "transaction_type", "label": "Jenis transaksi", "required": False, "help": "",
     "aliases": ("transactiontype", "type", "txntype")},
    {"key": "device_ref", "label": "ID perangkat", "required": False, "help": "",
     "aliases": ("deviceid", "device", "sourcedeviceid", "deviceref")},
    {"key": "merchant_ref", "label": "ID merchant", "required": False, "help": "",
     "aliases": ("merchantid", "merchant", "sourcemerchantid", "merchantref")},
    {"key": "counterparty_ref", "label": "ID lawan transaksi", "required": False,
     "help": "Identitas stabil rekening/tujuan pada transaksi masuk atau keluar. Bukan nama atau kategori merchant.",
     "aliases": ("counterpartyref", "counterpartyid", "recipientid", "destinationaccount", "destaccountid", "namedest")},
    {"key": "ip_address", "label": "Alamat IP", "required": False, "help": "", "aliases": ("ipaddress", "ip")},
    {"key": "location", "label": "Lokasi", "required": False, "help": "", "aliases": ("location", "city", "lokasi")},
    {"key": "counterparty_country", "label": "Negara lawan transaksi", "required": False,
     "help": "Kode negara 2 huruf.", "aliases": ("counterpartycountry", "country")},
    {"key": "source_status", "label": "Status dari sumber", "required": False, "help": "",
     "aliases": ("status", "statusfromsource", "sourcestatus")},
    {"key": "login_attempts", "label": "Jumlah percobaan login", "required": False, "help": "",
     "aliases": ("loginattempts",)},
    {"key": "transaction_duration", "label": "Durasi transaksi", "required": False, "help": "",
     "aliases": ("transactionduration", "duration")},
    {"key": "account_balance", "label": "Saldo tercatat", "required": False, "help": "",
     "aliases": ("accountbalance", "balance")},
)
FIELD_KEYS = tuple(f["key"] for f in FIELDS)
REQUIRED_FIELDS = tuple(f["key"] for f in FIELDS if f["required"])
LABEL_ALIASES = ("isfraud", "fraud", "label", "target", "class", "isfraudulent", "fraudflag", "issuspicious",
                 "suspicious", "issar", "sar", "islaundering", "laundering", "y")
CATEGORY_ALIASES = ("patterncode", "pattern", "category", "typology", "scenario", "fraudtype", "kategori")
POSITIVE_DEFAULTS = {"1", "true", "yes", "y", "t", "fraud", "ya"}
# Compatibility for established binary mappings only. Other vocabularies need
# an explicit negative set; an unrecognised answer is never evidence of normality.
BINARY_LABEL_PAIRS = {
    "1": "0", "0": "1", "true": "false", "false": "true", "yes": "no", "no": "yes",
    "y": "n", "n": "y", "t": "f", "f": "t", "ya": "tidak", "tidak": "ya",
}
MISSING_LABEL_VALUES = {"nan", "none", "null", "<na>", "na", "n/a"}
UNRESOLVED_LABEL_VALUES = {
    "review", "unresolved", "pending", "unknown", "uncertain", "inconclusive",
    "insufficient evidence", "insufficient_evidence", "belum ditinjau", "belum direview",
    "belum diputuskan", "belum pasti", "tidak diketahui", "menunggu review",
}
LOW_CARDINALITY = 20
MIN_PER_CLASS = 30
# Upper end of the capstone brief's synthetic dataset (300k–500k transactions).
# Training runs inside the request until a background job runner exists.
MAX_ROWS = 500_000
DIRECTION_SYNONYMS = {
    "DR": "DEBIT", "DB": "DEBIT", "D": "DEBIT", "WITHDRAWAL": "DEBIT", "OUTGOING": "DEBIT",
    "KELUAR": "DEBIT", "TARIK": "DEBIT", "DEBET": "DEBIT",
    "CR": "CREDIT", "C": "CREDIT", "DEPOSIT": "CREDIT", "INCOMING": "CREDIT",
    "MASUK": "CREDIT", "KREDIT": "CREDIT", "SETOR": "CREDIT",
}
CLEANSING_ACTIONS = ("none", "median", "mean", "mode", "UNKNOWN", "drop_rows")
_IDENTIFIER_FIELDS = {"transaction_ref", "account_number"}
_REQUIRED_CANONICAL_FIELDS = set(REQUIRED_FIELDS) | {"transaction_ref"}


class LabDataError(ValueError):
    """The file or the mapping cannot be used; the message is shown to the user."""


def normalize_label_cells(values: pd.Series) -> pd.Series:
    """Normalise spelling without turning native missing values into negatives."""
    return values.astype("string").fillna("").str.strip().str.casefold()


def label_values(mapping: dict) -> tuple[set[str], set[str]]:
    """Resolve an explicit binary target, retaining legacy exact binary pairs.

    This defines label spelling, not whether a case is confirmed fraud. Review
    status belongs in a separate column (PROJECT_CONTEXT §22). A deliberately
    chosen REVIEW positive may mean a review-worthy target; it must never be an
    implicit or explicit normal answer.
    """
    def checked(values: object, kind: str) -> set[str]:
        if not isinstance(values, (list, tuple, set)):
            raise LabDataError(f"Pilih nilai label {kind} sebagai daftar nilai.")
        result: set[str] = set()
        for value in values:
            if not pd.api.types.is_scalar(value):
                raise LabDataError(f"Setiap nilai label {kind} harus berupa satu nilai teks, bukan daftar/objek.")
            if value is None or (not isinstance(value, str) and pd.isna(value)):
                raise LabDataError(f"Nilai label {kind} tidak boleh berisi nilai kosong/null.")
            text = str(value).strip().casefold()
            if not text or text in MISSING_LABEL_VALUES:
                raise LabDataError(f"Nilai label {kind} tidak boleh berisi nilai kosong/null.")
            result.add(text)
        if not result:
            raise LabDataError(f"Pilih minimal satu nilai label yang dihitung sebagai {kind}.")
        return result

    positives = checked(mapping.get("positive_values") or [], "positif")
    supplied_negatives = mapping.get("negative_values")
    if supplied_negatives is None:
        if not positives <= BINARY_LABEL_PAIRS.keys():
            raise LabDataError("Pilih nilai label negatif secara eksplisit untuk label selain pasangan biner "
                               "(misalnya 1/0 atau yes/no); nilai lain tidak otomatis dianggap normal.")
        negatives = {BINARY_LABEL_PAIRS[value] for value in positives}
    else:
        negatives = checked(supplied_negatives, "negatif")
    if positives & negatives:
        raise LabDataError("Nilai label positif dan negatif harus berbeda (tidak boleh tumpang tindih).")
    if negatives & UNRESOLVED_LABEL_VALUES:
        raise LabDataError("Status belum diputuskan (REVIEW/PENDING/UNRESOLVED/UNKNOWN) tidak boleh menjadi label "
                           "negatif/normal. Kosongkan label sampai review selesai dan simpan status review "
                           "pada kolom terpisah.")
    return positives, negatives


def _name(value: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).lstrip("﻿").strip().lower())


def read_csv_bytes(raw_bytes: bytes) -> pd.DataFrame:
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise LabDataError("File harus berupa CSV dengan encoding UTF-8, atau file Parquet.") from exc
    if "\x00" in text:
        raise LabDataError("File berisi byte NUL dan bukan CSV yang valid.")
    try:
        frame = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, skipinitialspace=False)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise LabDataError(f"CSV tidak dapat dibaca: {exc}") from exc
    return _checked(frame)


def read_table_bytes(raw_bytes: bytes) -> tuple[pd.DataFrame, str]:
    """A CSV or Parquet upload as text cells, and which format it was (recognised from content)."""
    fmt = detect_format(raw_bytes)
    if fmt == FORMAT_PARQUET:
        try:
            return _checked(parquet_to_frame(raw_bytes)), fmt
        except TableFileError as exc:
            raise LabDataError(str(exc)) from exc
    return read_csv_bytes(raw_bytes), fmt


def _checked(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty or not len(frame.columns):
        raise LabDataError("File kosong atau tidak memiliki baris data.")
    if len(frame) > MAX_ROWS:
        raise LabDataError(f"File berisi {len(frame):,} baris; batas lab saat ini {MAX_ROWS:,} baris per file "
                           "(pelatihan berjalan langsung, belum sebagai job di latar belakang).")
    names = [_name(c) for c in frame.columns]
    if frame.columns.duplicated().any() or len(names) != len(set(names)):
        raise LabDataError("Nama kolom ganda membuat pemetaan ambigu.")
    return frame


def _sniff_direction(values: pd.Series) -> bool:
    sample = values[values.ne("")].head(500).str.upper()
    known = {"IN", "OUT", "CREDIT", "DEBIT", *DIRECTION_SYNONYMS}
    return len(sample) > 0 and sample.isin(known).mean() > 0.95


def _sniff_date_format(values: pd.Series) -> str:
    sample = values[values.ne("")].head(200)
    if len(sample) and sample.str.match(r"^\d{1,2}/\d{1,2}/\d{4}").mean() > 0.8:
        return "month_first"
    return "iso"


def suggest(frame: pd.DataFrame) -> dict:
    """Best-effort suggestions; the user confirms or changes every one of them."""
    by_name = {_name(c): c for c in frame.columns}
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for spec in FIELDS:
        for alias in (spec["key"].replace("_", ""), *spec["aliases"]):
            column = by_name.get(alias)
            if column and column not in used:
                if spec["key"] == "transaction_type" and _sniff_direction(frame[column]):
                    continue  # e.g. a "TransactionType" column holding Debit/Credit is a direction
                mapping[spec["key"]] = column
                used.add(column)
                break
    if "direction" not in mapping:
        for column in frame.columns:
            if column not in used and _sniff_direction(frame[column]):
                mapping["direction"] = column
                used.add(column)
                break
    label = next((by_name[a] for a in LABEL_ALIASES if a in by_name and by_name[a] not in used), None)
    category = next((by_name[a] for a in CATEGORY_ALIASES if a in by_name and by_name[a] not in used
                     and by_name[a] != label), None)
    low_cardinality: dict[str, list[str]] = {}
    for column in frame.columns:
        distinct = frame[column].unique()
        if len(distinct) <= LOW_CARDINALITY:
            low_cardinality[column] = sorted(str(v) for v in distinct)
    positives = [v for v in low_cardinality.get(label or "", []) if v.strip().lower() in POSITIVE_DEFAULTS]
    complements = {BINARY_LABEL_PAIRS[v.strip().casefold()] for v in positives
                   if v.strip().casefold() in BINARY_LABEL_PAIRS}
    negatives = [v for v in low_cardinality.get(label or "", []) if v.strip().casefold() in complements]
    return {
        "fields": mapping,
        "label_column": label,
        "positive_values": positives,
        "negative_values": negatives,
        "category_column": category,
        "date_format": _sniff_date_format(frame[mapping["transaction_date"]]) if "transaction_date" in mapping else "iso",
        "low_cardinality": low_cardinality,
    }


@dataclass
class MappedData:
    frame: pd.DataFrame          # accepted canonical observations, single currency, labelled rows only
    labels: np.ndarray           # 1.0 / 0.0, aligned with frame
    categories: pd.Series | None  # optional reporting column, aligned with frame; never a feature
    report: dict = field(default_factory=dict)


def _field_settings(raw: pd.DataFrame, mapping: dict) -> tuple[dict[str, str], str, str]:
    """The transaction-field part of a mapping, checked against this file."""
    fields: dict[str, str] = {k: v for k, v in (mapping.get("fields") or {}).items() if v}
    unknown = set(fields) - set(FIELD_KEYS)
    if unknown:
        raise LabDataError(f"Field tidak dikenal: {', '.join(sorted(unknown))}")
    missing_columns = sorted({c for c in fields.values() if c not in raw.columns})
    if missing_columns:
        raise LabDataError(f"Kolom tidak ada di file: {', '.join(missing_columns)}")
    missing_fields = [f["label"] for f in FIELDS if f["required"] and f["key"] not in fields]
    if missing_fields:
        raise LabDataError(f"Field wajib belum dipetakan: {', '.join(missing_fields)}")
    used = list(fields.values())
    if len(used) != len(set(used)):
        raise LabDataError("Satu kolom sumber tidak boleh dipetakan ke dua field.")
    date_format = mapping.get("date_format") or "iso"
    if date_format not in {"iso", "month_first"}:
        raise LabDataError("Format tanggal harus iso atau month_first.")
    default_currency = (mapping.get("default_currency") or "XXX").strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", default_currency):
        raise LabDataError("Mata uang default harus kode 3 huruf, misalnya IDR atau USD.")
    return fields, date_format, default_currency


def _normalize(raw: pd.DataFrame, fields: dict[str, str], date_format: str,
               default_currency: str) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Mapped columns through the canonical normalizer: (accepted, quarantine, notes)."""
    notes: list[str] = []
    work = pd.DataFrame(index=raw.index)
    for key, column in fields.items():
        work[key] = raw[column].astype("string").fillna("")
    if "transaction_ref" not in work:
        work["transaction_ref"] = [f"ROW-{i + 1:07d}" for i in range(len(raw))]
        notes.append("ID transaksi tidak dipetakan: nomor baris dipakai sebagai ID.")
    if "direction" not in work:
        work["direction"] = "DEBIT"
        notes.append("Arah transaksi tidak dipetakan: semua baris diperlakukan sebagai DEBIT (fitur arah menjadi konstan).")
    else:
        upper = work.direction.str.strip().str.upper()
        work["direction"] = upper.map(DIRECTION_SYNONYMS).fillna(upper)
    if "channel" not in work:
        work["channel"] = "UNKNOWN"
        notes.append("Kanal tidak dipetakan: diisi UNKNOWN (fitur kanal menjadi konstan).")
    if "currency" not in work:
        notes.append(f"Mata uang tidak dipetakan: semua nominal dianggap {default_currency}, tanpa konversi kurs.")

    profile = {
        "version": "lab_mapping_v1",
        "default_currency": default_currency,
        "source_timezone": None,
        "currency_provenance": "Mapped by the lab user; absent currency uses the stated default, no FX.",
        "date_format": date_format,
        "columns": {key: {"aliases": [], "required": key in {"transaction_ref", "account_number", "transaction_date",
                                                              "amount", "direction", "channel"}}
                    for key in work.columns},
    }
    try:
        result = normalize_frame(work.reset_index(drop=True), profile)
    except NormalizationError as exc:
        raise LabDataError(f"Validasi gagal: {exc}") from exc
    return result.frame, result.quarantine, notes


def _reasons(quarantine: pd.DataFrame) -> list[dict]:
    if quarantine.empty:
        return []
    counts = quarantine.error_reason.str.split("; ").explode().value_counts()
    return [{"reason": str(r), "rows": int(n)} for r, n in counts.head(8).items()]


def _is_missing_series(series: pd.Series) -> pd.Series:
    cleaned = series.astype("string").fillna("").str.strip()
    return cleaned.eq("") | cleaned.str.casefold().isin(MISSING_LABEL_VALUES)


def _safe_float(value: object) -> float | None:
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return round(num, 6) if np.isfinite(num) else None


def profile_dataset(
    raw: pd.DataFrame,
    mapping: dict | None = None,
    *,
    train_share: float = 0.7,
) -> dict:
    """Compute column-level EDA profile, missingness, distributions, recommendations, and readiness/imbalance summary."""
    total_rows = int(len(raw))
    total_cols = int(len(raw.columns))
    fields_by_col: dict[str, str] = {}
    if isinstance(mapping, dict):
        for field_key, col_name in (mapping.get("fields") or {}).items():
            if col_name:
                fields_by_col[str(col_name)] = str(field_key)
        if mapping.get("label_column"):
            fields_by_col[str(mapping["label_column"])] = "label"
        if mapping.get("category_column"):
            fields_by_col[str(mapping["category_column"])] = "category"

    column_profiles: list[dict] = []
    total_missing_cells = 0
    columns_with_missing = 0

    for col in raw.columns:
        col_name = str(col)
        series = raw[col].astype("string").fillna("").str.strip()
        missing_mask = _is_missing_series(series)
        missing_count = int(missing_mask.sum())
        missing_pct = round((100.0 * missing_count / total_rows), 2) if total_rows else 0.0
        total_missing_cells += missing_count
        if missing_count > 0:
            columns_with_missing += 1

        non_missing = series[~missing_mask]
        non_missing_count = int(len(non_missing))
        unique_count = int(non_missing.nunique()) if non_missing_count else 0
        cardinality_ratio = round(unique_count / non_missing_count, 4) if non_missing_count else 0.0
        mapped_field = fields_by_col.get(col_name)

        numeric_stats = None
        top_values: list[dict] = []

        if non_missing_count == 0:
            inferred_dtype = "empty"
        else:
            parsed_num = pd.to_numeric(non_missing, errors="coerce")
            num_valid_ratio = float(parsed_num.notna().mean())
            if num_valid_ratio >= 0.90 and mapped_field not in _IDENTIFIER_FIELDS:
                inferred_dtype = "numeric"
                valid_nums = parsed_num.dropna()
                numeric_stats = {
                    "min": _safe_float(valid_nums.min()),
                    "q25": _safe_float(valid_nums.quantile(0.25)),
                    "median": _safe_float(valid_nums.median()),
                    "mean": _safe_float(valid_nums.mean()),
                    "q75": _safe_float(valid_nums.quantile(0.75)),
                    "max": _safe_float(valid_nums.max()),
                    "std": _safe_float(valid_nums.std(ddof=0)),
                }
            else:
                sample = non_missing.head(200)
                parsed_dt = pd.to_datetime(sample, errors="coerce", format="mixed")
                if mapped_field == "transaction_date" or (len(sample) > 0 and float(parsed_dt.notna().mean()) >= 0.90):
                    inferred_dtype = "datetime"
                elif mapped_field in _IDENTIFIER_FIELDS or (unique_count > 50 and cardinality_ratio >= 0.85):
                    inferred_dtype = "identifier"
                else:
                    inferred_dtype = "categorical"

            if inferred_dtype == "categorical" or (inferred_dtype == "numeric" and unique_count <= 10):
                vc = non_missing.value_counts().head(8)
                top_values = [
                    {
                        "value": str(val),
                        "count": int(cnt),
                        "pct": round(100.0 * int(cnt) / non_missing_count, 2),
                    }
                    for val, cnt in vc.items()
                ]

        if missing_count == 0:
            rec_action = "none"
            rec_reason = "Tidak ada nilai kosong."
        elif mapped_field in ("label",):
            rec_action = "drop_rows"
            rec_reason = f"{missing_count:,} baris ({missing_pct:.1f}%) tanpa label; disarankan hapus baris (otomatis dikecualikan saat pelatihan)."
        elif mapped_field in _REQUIRED_CANONICAL_FIELDS or inferred_dtype in ("datetime", "identifier"):
            rec_action = "drop_rows"
            rec_reason = f"Kolom kunci/waktu memiliki {missing_count:,} baris kosong ({missing_pct:.1f}%); disarankan hapus baris."
        elif inferred_dtype == "numeric":
            rec_action = "median"
            rec_reason = f"Kolom numerik memiliki {missing_count:,} nilai kosong ({missing_pct:.1f}%); disarankan imputasi median (tahan outlier)."
        elif inferred_dtype == "categorical":
            rec_action = "UNKNOWN" if missing_pct >= 5.0 else "mode"
            rec_reason = (
                f"Kolom kategori kosong {missing_pct:.1f}%; disarankan isi 'UNKNOWN' agar ketiadaan data tetap eksplisit."
                if missing_pct >= 5.0
                else f"Kolom kategori kosong {missing_pct:.1f}%; disarankan imputasi modus (nilai terbanyak) atau 'UNKNOWN'."
            )
        else:
            rec_action = "none"
            rec_reason = "Seluruh kolom kosong; akan diabaikan otomatis sebagai fitur tidak tersedia."

        column_profiles.append({
            "column": col_name,
            "mapped_field": mapped_field,
            "inferred_dtype": inferred_dtype,
            "total_rows": total_rows,
            "missing_count": missing_count,
            "missing_pct": missing_pct,
            "unique_count": unique_count,
            "cardinality_ratio": cardinality_ratio,
            "numeric_stats": numeric_stats,
            "top_values": top_values,
            "recommended_action": rec_action,
            "recommendation_reason": rec_reason,
        })

    duplicate_rows = int(raw.duplicated().sum()) if total_rows else 0
    ref_col = (mapping.get("fields") or {}).get("transaction_ref") if isinstance(mapping, dict) else None
    duplicate_ref_rows = 0
    if ref_col and ref_col in raw.columns:
        refs = raw[ref_col].astype("string").fillna("").str.strip()
        duplicate_ref_rows = int((refs.ne("") & refs.duplicated()).sum())

    total_cells = total_rows * total_cols
    missing_cells_pct = round(100.0 * total_missing_cells / total_cells, 2) if total_cells else 0.0

    readiness_summary = None
    imbalance_summary = None
    if isinstance(mapping, dict) and mapping.get("label_column"):
        try:
            from app.ml.lab.readiness import audit_readiness

            audit = audit_readiness(raw, mapping, train_share=train_share)
            imbalance_summary = audit.get("imbalance")
            readiness_summary = {
                "version": audit.get("version"),
                "review_items": audit.get("review_items", []),
                "chronology": audit.get("chronology"),
                "imbalance": imbalance_summary,
                "train_label_counts": (audit.get("train") or {}).get("label_counts"),
            }
        except LabDataError:
            readiness_summary = None

    return {
        "total_rows": total_rows,
        "total_columns": total_cols,
        "duplicate_rows": duplicate_rows,
        "duplicate_ref_rows": duplicate_ref_rows,
        "total_missing_cells": total_missing_cells,
        "missing_cells_pct": missing_cells_pct,
        "columns_with_missing": columns_with_missing,
        "columns": column_profiles,
        "readiness": readiness_summary,
        "imbalance": imbalance_summary,
    }


def apply_cleansing(
    raw: pd.DataFrame,
    cleansing_config: dict | None,
    *,
    mapping: dict | None = None,
    for_monitoring: bool = False,
) -> tuple[pd.DataFrame, dict]:
    """Execute deterministic cleansing (deduplication + per-column imputation/drop) on raw tabular frame.

    When `for_monitoring=True`, label/category columns are ignored and frozen `fitted_values`
    from training are replayed identically.
    """
    rows_before = int(len(raw))
    if not cleansing_config:
        return raw, {
            "applied": False,
            "rows_before": rows_before,
            "rows_after": rows_before,
            "duplicates_removed": 0,
            "rows_dropped_missing": 0,
            "cells_imputed": 0,
            "fitted_values": {},
            "per_column": [],
        }

    drop_duplicates = bool(cleansing_config.get("drop_duplicates", False))
    raw_subset = cleansing_config.get("duplicate_subset") or None
    column_actions: dict = dict(cleansing_config.get("column_actions") or {})
    frozen_fitted: dict = dict(cleansing_config.get("fitted_values") or {})

    for col, action in column_actions.items():
        if action not in CLEANSING_ACTIONS:
            raise LabDataError(f"Aksi cleansing tidak dikenal untuk kolom '{col}': {action}")

    ignored_monitoring_cols: set[str] = set()
    if for_monitoring and isinstance(mapping, dict):
        for key in ("label_column", "category_column"):
            if mapping.get(key):
                ignored_monitoring_cols.add(str(mapping[key]))

    cleaned = raw.copy()
    duplicates_removed = 0
    if drop_duplicates:
        if raw_subset:
            subset = [str(c) for c in raw_subset if str(c) in cleaned.columns and str(c) not in ignored_monitoring_cols]
        else:
            subset = [str(c) for c in cleaned.columns if str(c) not in ignored_monitoring_cols]
        if subset:
            before_dedup = len(cleaned)
            cleaned = cleaned.drop_duplicates(subset=subset, keep="first").reset_index(drop=True)
            duplicates_removed = int(before_dedup - len(cleaned))

    rows_dropped_missing = 0
    cells_imputed = 0
    fitted_values: dict[str, str] = dict(frozen_fitted)
    per_column: list[dict] = []

    for col, action in column_actions.items():
        col_name = str(col)
        if action == "none":
            continue
        if for_monitoring and col_name in ignored_monitoring_cols:
            continue
        if col_name not in cleaned.columns:
            if for_monitoring:
                continue
            raise LabDataError(f"Kolom cleansing tidak ditemukan di file: {col_name}")

        missing_mask = _is_missing_series(cleaned[col_name])
        missing_count = int(missing_mask.sum())

        if action == "drop_rows":
            if missing_count > 0:
                cleaned = cleaned.loc[~missing_mask].reset_index(drop=True)
                rows_dropped_missing += missing_count
            per_column.append({
                "column": col_name,
                "action": "drop_rows",
                "affected_rows": missing_count,
                "fill_value": None,
            })
            continue

        # Imputation actions: median, mean, mode, UNKNOWN
        fill_value: str
        if for_monitoring and col_name in frozen_fitted:
            fill_value = str(frozen_fitted[col_name])
        elif action == "UNKNOWN":
            fill_value = "UNKNOWN"
        elif action in ("median", "mean"):
            nums = pd.to_numeric(cleaned.loc[~missing_mask, col_name], errors="coerce").dropna()
            if nums.empty:
                raise LabDataError(
                    f"Imputasi {action} gagal pada kolom '{col_name}': tidak ada nilai numerik valid."
                )
            stat_val = float(nums.median() if action == "median" else nums.mean())
            fill_value = f"{stat_val:.6g}" if abs(stat_val - round(stat_val)) > 1e-9 else str(int(round(stat_val)))
        else:  # "mode"
            non_empty = cleaned.loc[~missing_mask, col_name].astype("string").str.strip()
            fill_value = str(non_empty.value_counts().index[0]) if not non_empty.empty else "UNKNOWN"

        fitted_values[col_name] = fill_value
        if missing_count > 0:
            cleaned.loc[missing_mask, col_name] = fill_value
            cells_imputed += missing_count
        per_column.append({
            "column": col_name,
            "action": action,
            "affected_rows": missing_count,
            "fill_value": fill_value,
        })

    rows_after = int(len(cleaned))
    return cleaned.reset_index(drop=True), {
        "applied": bool(drop_duplicates or any(a != "none" for a in column_actions.values())),
        "rows_before": rows_before,
        "rows_after": rows_after,
        "duplicates_removed": duplicates_removed,
        "rows_dropped_missing": rows_dropped_missing,
        "cells_imputed": cells_imputed,
        "fitted_values": fitted_values,
        "per_column": per_column,
    }


def apply_mapping(raw: pd.DataFrame, mapping: dict, cleansing_config: dict | None = None) -> MappedData:
    """Validate a training mapping against the file. Raises LabDataError for anything the user must fix."""
    cleaned, cleansing_report = apply_cleansing(raw, cleansing_config, mapping=mapping, for_monitoring=False)
    if cleaned.empty:
        raise LabDataError("Semua baris terhapus oleh konfigurasi cleansing; ubah aturan drop_rows/deduplikasi.")
    fields, date_format, default_currency = _field_settings(cleaned, mapping)
    label_column = mapping.get("label_column")
    category_column = mapping.get("category_column") or None
    missing_columns = [c for c in (label_column, category_column) if c and c not in cleaned.columns]
    if missing_columns:
        raise LabDataError(f"Kolom tidak ada di file: {', '.join(missing_columns)}")
    if not label_column:
        raise LabDataError("Pilih kolom label (kunci jawaban) terlebih dahulu.")
    used = list(fields.values())
    if label_column in used or (category_column and category_column in used):
        raise LabDataError("Kolom label dan kolom kategori tidak boleh dipakai sebagai field transaksi (mencegah kebocoran).")
    positive_values, negative_values = label_values(mapping)

    accepted, quarantine, notes = _normalize(cleaned, fields, date_format, default_currency)
    if cleansing_report["applied"]:
        notes.append(
            f"Cleansing diterapkan: {cleansing_report['duplicates_removed']:,} duplikat dihapus, "
            f"{cleansing_report['rows_dropped_missing']:,} baris kosong dihapus, "
            f"{cleansing_report['cells_imputed']:,} sel diimputasi."
        )
    positions = accepted.source_ordinal.to_numpy(dtype=np.int64) - 1
    label_raw = normalize_label_cells(cleaned[label_column]).to_numpy(dtype=str)[positions]
    label_present = label_raw != ""
    known_label = np.isin(label_raw, list(positive_values | negative_values))
    unknown = label_present & ~known_label
    if unknown.any():
        examples = ", ".join(repr(value[:80]) for value in sorted(set(label_raw[unknown]))[:8])
        raise LabDataError(f"{int(unknown.sum())} baris memiliki nilai label yang belum dipetakan: {examples}. "
                           "Pilih nilai positif dan negatif secara eksplisit; nilai lain tidak otomatis normal. "
                           "Untuk kasus belum diputuskan, kosongkan label dan simpan status review terpisah.")
    labels = np.where(np.isin(label_raw, list(positive_values)), 1.0, 0.0)
    missing_label = int((~label_present).sum())
    keep = label_present.copy()

    currency_counts = accepted.currency.value_counts()
    currency = str(currency_counts.index[0]) if len(currency_counts) else default_currency
    other_currency = accepted.currency.ne(currency).to_numpy()
    excluded_currency = int((other_currency & keep).sum())
    keep &= ~other_currency
    if excluded_currency:
        notes.append(f"{excluded_currency} baris bermata uang selain {currency} dikeluarkan: satu model hanya untuk satu mata uang (tanpa konversi kurs).")
    if missing_label:
        notes.append(f"{missing_label} baris tanpa nilai label dikeluarkan dari pelatihan dan evaluasi.")

    frame = accepted.loc[keep].reset_index(drop=True)
    frame.attrs["direction_observed"] = "direction" in fields
    y = labels[keep]
    categories = None
    if category_column:
        categories = pd.Series(cleaned[category_column].astype(str).str.strip().to_numpy()[positions][keep])
    positives = int(y.sum())
    negatives = int(len(y) - positives)
    report = {
        "total_rows": int(len(raw)),
        "accepted": int(len(accepted)),
        "quarantined": int(len(quarantine)),
        "quarantine_reasons": _reasons(quarantine),
        "usable_rows": int(len(frame)),
        "missing_label": missing_label,
        "excluded_other_currency": excluded_currency,
        "positives": positives,
        "negatives": negatives,
        "positive_rate": float(positives / len(y)) if len(y) else 0.0,
        "currency": currency,
        "date_from": frame.transaction_date.min().isoformat() if len(frame) else None,
        "date_to": frame.transaction_date.max().isoformat() if len(frame) else None,
        "accounts": int(frame.account_number.nunique()) if len(frame) else 0,
        "timestamp_precision": {str(k): int(v) for k, v in frame.timestamp_precision.value_counts().items()},
        "category_counts": ({str(k): int(v) for k, v in categories[y == 1].replace("", "(kosong)").value_counts().head(20).items()}
                            if categories is not None else None),
        "cleansing": cleansing_report if cleansing_report["applied"] else None,
        "notes": notes,
        "ready": positives >= MIN_PER_CLASS and negatives >= MIN_PER_CLASS,
    }
    if not report["ready"]:
        report["notes"].append(f"Perlu minimal {MIN_PER_CLASS} baris positif dan {MIN_PER_CLASS} negatif untuk melatih model.")
    return MappedData(frame=frame, labels=y, categories=categories, report=report)


@dataclass
class MonitoringData:
    frame: pd.DataFrame   # accepted canonical observations, as ingestion's canonical CSV expects
    report: dict
    cleaned_raw: pd.DataFrame | None = None


def map_for_monitoring(
    raw: pd.DataFrame | dict[str, pd.DataFrame],
    mapping: dict,
    cleansing_config: dict | None = None,
    *,
    join_plan: dict | None = None,
    source_files_meta: list[dict] | None = None,
    inference_sql: str | None = None,
) -> MonitoringData:
    """New file(s) in a training dataset's layout, mapped for monitoring.

    Supports both a single DataFrame (backward-compatible) and a dict of raw
    multi-table DataFrames. When `inference_sql` or a multi-table `join_plan`
    is present, label tables (`is_label_table=True`) are skipped automatically
    and feature tables (UNION ALL + JOINs) are merged via the in-memory SQL
    engine before cleansing & mapping.
    """
    join_report: dict | None = None
    has_multitable_plan = bool(
        (join_plan and (join_plan.get("steps") or len(join_plan.get("union_tables") or []) > 1 or join_plan.get("custom_sql_mode")))
        or inference_sql
    )
    eff_inf_sql = inference_sql or (join_plan.get("inference_sql") if isinstance(join_plan, dict) else None)

    if isinstance(raw, dict):
        if len(raw) == 1 and not has_multitable_plan:
            raw_df = next(iter(raw.values()))
        elif len(raw) == 1 and has_multitable_plan:
            only_df = next(iter(raw.values()))
            mapped_cols = {v for v in (mapping.get("fields") or {}).values() if v}
            if mapped_cols.issubset(set(only_df.columns)):
                raw_df = only_df
                join_report = {
                    "applied": False,
                    "note": "File monitoring tunggal sudah memuat semua kolom fitur terpetakan; langkah SQL join dilewati.",
                }
            else:
                from app.ml.lab.multitable import execute_join_plan

                joined = execute_join_plan(
                    raw,
                    join_plan or {},
                    for_monitoring=True,
                    mapping=mapping,
                    source_files_meta=source_files_meta,
                )
                raw_df = joined.frame
                join_report = joined.report
        elif has_multitable_plan:
            from app.ml.lab.multitable import _match_monitoring_tables, execute_join_plan

            plan_dict = join_plan or {}
            # Execute saved inference_sql directly whenever custom SQL was used OR all expected feature tables were supplied.
            use_direct_sql = False
            if eff_inf_sql:
                if plan_dict.get("custom_sql_mode"):
                    use_direct_sql = True
                else:
                    matched_tbls, _ = _match_monitoring_tables(raw, plan_dict, source_files_meta)
                    expected_feature = set(plan_dict.get("union_tables") or ([plan_dict["base_table"]] if plan_dict.get("base_table") else []))
                    for st in plan_dict.get("steps") or []:
                        if not st.get("is_label_table") and st.get("right_table"):
                            expected_feature.add(str(st["right_table"]))
                    if expected_feature and expected_feature.issubset(set(matched_tbls.keys())):
                        use_direct_sql = True

            joined = execute_join_plan(
                raw,
                plan_dict,
                for_monitoring=True,
                mapping=mapping,
                source_files_meta=source_files_meta,
                custom_sql=eff_inf_sql if use_direct_sql else None,
            )
            raw_df = joined.frame
            join_report = joined.report
        else:
            from app.ml.lab.multitable import execute_join_plan, infer_join_plan

            inferred = infer_join_plan(raw)
            joined = execute_join_plan(raw, inferred, for_monitoring=True, mapping=mapping)
            raw_df = joined.frame
            join_report = joined.report
    else:
        raw_df = raw

    cleaned, cleansing_report = apply_cleansing(raw_df, cleansing_config, mapping=mapping, for_monitoring=True)
    fields, date_format, default_currency = _field_settings(cleaned, mapping)
    accepted, quarantine, notes = _normalize(cleaned, fields, date_format, default_currency)
    if join_report and join_report.get("applied"):
        joined_names = ", ".join(join_report.get("tables_joined") or [])
        engine = join_report.get("sql_engine", "sql")
        skipped_names = [s.get("right_table") for s in (join_report.get("skipped_steps") or []) if s.get("right_table")]
        skip_suffix = f" (tabel label dilewati: {', '.join(skipped_names)})" if skipped_names else ""
        notes.append(
            f"Multi-tabel monitoring digabungkan via SQL ({engine}: {joined_names}){skip_suffix}: "
            f"{join_report['result_rows']:,} baris × {join_report['result_columns']} kolom."
        )
        for warn in join_report.get("warnings") or []:
            notes.append(f"Peringatan join: {warn}")
    if cleansing_report["applied"]:
        notes.append(
            f"Cleansing monitoring diterapkan identik dengan training: {cleansing_report['duplicates_removed']:,} duplikat dihapus, "
            f"{cleansing_report['rows_dropped_missing']:,} baris kosong dihapus, "
            f"{cleansing_report['cells_imputed']:,} sel diimputasi."
        )
    ignored = [c for c in (mapping.get("label_column"), mapping.get("category_column")) if c and c in cleaned.columns]
    if ignored:
        notes.append(f"Kolom {', '.join(ignored)} diabaikan: data yang dipantau tidak memakai kunci jawaban.")
    return MonitoringData(frame=accepted, cleaned_raw=cleaned, report={
        "total_rows": int(len(cleaned)),
        "raw_total_rows": int(len(raw_df)),
        "accepted": int(len(accepted)),
        "quarantined": int(len(quarantine)),
        "quarantine_reasons": _reasons(quarantine),
        "currencies": {str(k): int(v) for k, v in accepted.currency.value_counts().items()},
        "accounts": int(accepted.account_number.nunique()) if len(accepted) else 0,
        "join": join_report,
        "cleansing": cleansing_report if cleansing_report["applied"] else None,
        "notes": notes,
    })
