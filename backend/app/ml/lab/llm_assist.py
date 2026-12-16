"""Optional LLM-assisted join-plan & column-mapping recommender with deterministic heuristic fallback.

Safety guardrails:
1. NEVER sends full CSV contents to the LLM — only table metadata (names, columns,
   inferred types) and at most 5 truncated sample rows.
2. Uses the same OpenAI-compatible HTTP client pattern as `services/narrative_providers.py`.
3. Validates every LLM suggestion against actual uploaded columns/tables and falls back
   deterministically to Indonesian/English banking heuristics whenever the LLM is
   unconfigured, unreachable, or produces invalid JSON/hallucinated columns.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

import pandas as pd

from app.config import get_settings
from app.ml.lab.mapping import (
    BINARY_LABEL_PAIRS,
    CATEGORY_ALIASES,
    DIRECTION_SYNONYMS,
    FIELD_KEYS,
    FIELDS,
    LABEL_ALIASES,
    LOW_CARDINALITY,
    POSITIVE_DEFAULTS,
    _name,
    _sniff_date_format,
    _sniff_direction,
    suggest as base_suggest,
)
from app.ml.lab.multitable import JOIN_TYPES, infer_join_plan

MAX_LLM_SAMPLE_ROWS = 5
MAX_CELL_CHARS = 80
LLM_SUGGEST_PARAMETERS = {"temperature": 0.1, "max_tokens": 1400}

# Rich Indonesian + English banking/fintech aliases for deterministic fallback mapping.
EXTENDED_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "transaction_ref": (
        "idmutasi", "nomutasi", "mutasiid", "idtrx", "notrx", "kodetrx", "kodetransaksi",
        "idtransaksi", "refmutasi", "reftrx", "nomorreferensi", "noref", "idtrans",
    ),
    "account_number": (
        "norekening", "norek", "rekening", "idrekening", "nomorrek", "nomorrekening",
        "idakun", "kodeakun", "akun", "rekeningasal", "rekasal", "idnasabah", "cif",
        "kodenasabah", "acctno", "acctid",
    ),
    "transaction_date": (
        "tgltrx", "tglmutasi", "waktutrx", "waktutransaksi", "tanggaltransaksi",
        "tgltransaksi", "jamtrx", "waktukejadian", "tanggalmutasi", "tglwaktu", "tanggal",
    ),
    "amount": (
        "nominalidr", "nominalrp", "jmltrx", "jumlahtransaksi", "nilaitrx", "nilaitransaksi",
        "besartransaksi", "mutasirp", "totalrp", "jumlah", "nilai", "besarannominal",
    ),
    "direction": (
        "tipemutasi", "jenismutasi", "arus", "arusdana", "posisidc", "mutasidc", "dbcr",
        "dc", "arahdana", "debitkredit", "dk", "mutasidk", "debetkredit",
    ),
    "channel": (
        "saluran", "mediatrx", "kanaltrx", "sumberkanal", "channelbayar", "platform",
        "mediatransaksi", "salurantransaksi", "kanalbayar",
    ),
    "currency": (
        "matauang", "valuta", "kodeuang", "kursuang", "kodevaluta", "uang",
    ),
    "transaction_type": (
        "jenistrx", "kategoritrx", "tipetransaksi", "jenistransaksi", "kategoritransaksi",
        "kodetrxtype", "tipetrx",
    ),
    "device_ref": (
        "idperangkat", "kodedevice", "kodeperangkat", "perangkat", "hpid", "devicehash",
        "idhp", "perangkatnasabah",
    ),
    "merchant_ref": (
        "idmerchant", "kodemerchant", "tokoid", "idtoko", "merchcode",
    ),
    "counterparty_ref": (
        "rektujuan", "rekeningtujuan", "tujuantransfer", "lawantrx", "idpenerima",
        "penerima", "noreklawan", "rekeninglawan", "rekcounterparty", "tujuan",
    ),
    "ip_address": (
        "alamatip", "ipnasabah", "ippengguna", "iptrx", "ipaddr", "ipclient",
    ),
    "location": (
        "kota", "kotadomisili", "wilayah", "cabang", "provinsi", "domisili", "kotatrx",
        "lokasitrx", "lokasinasabah",
    ),
    "counterparty_country": (
        "negaratujuan", "negaralawan", "kodenegara", "negara", "negaraasal", "countrycode",
    ),
    "source_status": (
        "statustrx", "statusmutasi", "kodestatus", "statustransaksi",
    ),
    "login_attempts": (
        "percobaanlogin", "gagallogin", "jmllogin", "hitunglogin", "jumlahlogin", "loginfail",
    ),
    "transaction_duration": (
        "durasi", "durasidetik", "lamatrx", "lamatransaksi", "durasitrx",
    ),
    "account_balance": (
        "saldo", "saldoakhir", "saldorekening", "sisasaldo", "balanceidr", "saldonasabah",
        "saldotercatat", "saldorupiah",
    ),
}

EXTENDED_LABEL_ALIASES: tuple[str, ...] = (
    *LABEL_ALIASES,
    "statusfraud", "indikasifraud", "flagpenipuan", "ispenipuan", "hasilinvestigasi",
    "statuskasus", "hasilreview", "labelkasus", "penipuan", "terindikasi", "fraudstatus",
    "statuspenipuan", "indikasikasus",
)
EXTENDED_CATEGORY_ALIASES: tuple[str, ...] = (
    *CATEGORY_ALIASES,
    "modus", "moduskasus", "jenispenipuan", "tipekasus", "tipologi", "kodepola", "polakasus",
    "kategorikasus", "jeniskasus",
)
EXTENDED_POSITIVE_DEFAULTS = {
    *POSITIVE_DEFAULTS,
    "penipuan", "mencurigakan", "terindikasi", "positif", "positive", "suspicious", "sar", "aml", "kasus",
}
EXTENDED_BINARY_PAIRS = {
    **BINARY_LABEL_PAIRS,
    "fraud": "normal",
    "normal": "fraud",
    "penipuan": "normal",
    "mencurigakan": "normal",
    "terindikasi": "normal",
    "positif": "negatif",
    "negatif": "positif",
    "positive": "negative",
    "negative": "positive",
    "suspicious": "legit",
    "legit": "suspicious",
    "kasus": "normal",
}

_IPV4_RE = re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$")
_CURRENCY_CODES = frozenset({"IDR", "USD", "SGD", "EUR", "MYR", "AUD", "GBP", "JPY", "CNY", "HKD", "THB"})
_ISO2_RE = re.compile(r"^[A-Z]{2}$")


def _infer_col_dtype(series: pd.Series) -> str:
    clean = series.astype("string").fillna("").str.strip()
    clean = clean[clean.ne("")]
    if clean.empty:
        return "empty"
    sample = clean.head(150)
    num = pd.to_numeric(sample, errors="coerce")
    if float(num.notna().mean()) >= 0.90:
        return "numeric"
    dt = pd.to_datetime(sample, errors="coerce", format="mixed")
    if float(dt.notna().mean()) >= 0.85:
        return "datetime"
    return "string"


def build_llm_metadata_payload(
    *,
    tables: dict[str, pd.DataFrame] | None,
    joined_frame: pd.DataFrame,
    source_files_meta: list[dict[str, Any]] | None = None,
    max_samples: int = MAX_LLM_SAMPLE_ROWS,
) -> dict[str, Any]:
    """Build a strictly metadata-only payload (<= 5 truncated sample rows, NEVER full CSV)."""
    cap = min(max(int(max_samples), 1), MAX_LLM_SAMPLE_ROWS)

    def _summarize_df(df: pd.DataFrame, table_name: str, file_name: str | None = None) -> dict[str, Any]:
        cols_meta = [
            {"name": str(c), "dtype": _infer_col_dtype(df[c])}
            for c in df.columns
        ]
        sample_rows: list[dict[str, str]] = []
        for rec in df.head(cap).to_dict("records"):
            sample_rows.append({
                str(k): str(v)[:MAX_CELL_CHARS]
                for k, v in rec.items()
            })
        return {
            "table_name": table_name,
            "file_name": file_name or table_name,
            "row_count": int(len(df)),
            "columns": cols_meta,
            "sample_rows": sample_rows,
        }

    tables_payload: list[dict[str, Any]] = []
    if tables and len(tables) > 1:
        meta_by_name = {m.get("table_name"): m for m in (source_files_meta or [])}
        for tname, df in tables.items():
            fn = (meta_by_name.get(tname) or {}).get("file_name")
            tables_payload.append(_summarize_df(df, tname, fn))

    joined_summary = _summarize_df(joined_frame, "joined_table", "joined_table")

    return {
        "source_tables": tables_payload,
        "joined_table": joined_summary,
        "canonical_fields": [
            {"key": f["key"], "label": f["label"], "required": f["required"], "help": f["help"]}
            for f in FIELDS
        ],
    }


def heuristic_suggest_mapping(frame: pd.DataFrame) -> tuple[dict[str, Any], dict[str, str]]:
    """Deterministic Indonesian + English banking heuristic mapper with per-field explanations."""
    base = base_suggest(frame)
    fields: dict[str, str] = dict(base["fields"])
    used: set[str] = set(fields.values())
    reasons: dict[str, str] = {}
    for k, col in fields.items():
        reasons[k] = f"Cocok alias standar sistem pada kolom '{col}'."

    # Build lookup by stripped column name AND un-prefixed suffix after '__' (from multi-table conflict resolution).
    col_variants: list[tuple[str, str, str]] = []
    for col in frame.columns:
        col_s = str(col)
        full_norm = _name(col_s)
        tail = col_s.split("__", 1)[1] if "__" in col_s else col_s
        tail_norm = _name(tail)
        col_variants.append((col_s, full_norm, tail_norm))

    def _find_by_aliases(aliases: tuple[str, ...], *, exclude: set[str]) -> str | None:
        alias_set = set(aliases)
        for col_s, full_norm, tail_norm in col_variants:
            if col_s in exclude:
                continue
            if full_norm in alias_set or tail_norm in alias_set:
                return col_s
        # Secondary substring match for compound Indonesian bank names (e.g. "tgl_transaksi_wib", "nominal_mutasi_idr").
        for col_s, full_norm, tail_norm in col_variants:
            if col_s in exclude:
                continue
            for alias in aliases:
                if len(alias) >= 5 and (alias in full_norm or alias in tail_norm):
                    return col_s
        return None

    # First reserve label & category candidates so feature matching never steals the fraud label column.
    label_col = base["label_column"]
    if not label_col:
        label_col = _find_by_aliases(EXTENDED_LABEL_ALIASES, exclude=used)
        if label_col:
            reasons["label_column"] = f"Terdeteksi sebagai kolom label target ('{label_col}')."
    else:
        reasons["label_column"] = f"Cocok alias label standar ('{label_col}')."

    reserved_for_target = set(used)
    if label_col:
        reserved_for_target.add(label_col)

    category_col = base["category_column"]
    if not category_col:
        category_col = _find_by_aliases(EXTENDED_CATEGORY_ALIASES, exclude=reserved_for_target)
        if category_col:
            reasons["category_column"] = f"Terdeteksi sebagai kolom tipologi/modus kasus ('{category_col}')."
    else:
        reasons["category_column"] = f"Cocok alias kategori/tipologi standar ('{category_col}')."

    if category_col:
        reserved_for_target.add(category_col)

    # Match remaining canonical fields using extended Indonesian/English banking aliases.
    for spec in FIELDS:
        key = spec["key"]
        if key in fields:
            continue
        aliases = EXTENDED_FIELD_ALIASES.get(key, ())
        matched = _find_by_aliases(aliases, exclude=reserved_for_target)
        if matched:
            if key == "transaction_type" and _sniff_direction(frame[matched]):
                continue
            fields[key] = matched
            used.add(matched)
            reserved_for_target.add(matched)
            reasons[key] = f"Cocok alias perbankan ID/EN pada kolom '{matched}'."

    # Value-based sniffing fallback for cryptic column names.
    for col in frame.columns:
        col_s = str(col)
        if col_s in reserved_for_target:
            continue
        sample = frame[col].astype("string").fillna("").str.strip()
        non_empty = sample[sample.ne("")].head(200)
        if non_empty.empty:
            continue
        if "direction" not in fields and _sniff_direction(frame[col]):
            fields["direction"] = col_s
            reserved_for_target.add(col_s)
            reasons["direction"] = f"Isi kolom '{col_s}' terdeteksi sebagai arah debit/kredit."
            continue
        if "ip_address" not in fields and non_empty.str.match(_IPV4_RE).mean() > 0.85:
            fields["ip_address"] = col_s
            reserved_for_target.add(col_s)
            reasons["ip_address"] = f"Format nilai '{col_s}' terdeteksi sebagai alamat IPv4."
            continue
        if "currency" not in fields and non_empty.str.upper().isin(_CURRENCY_CODES).mean() > 0.90:
            fields["currency"] = col_s
            reserved_for_target.add(col_s)
            reasons["currency"] = f"Nilai '{col_s}' terdeteksi sebagai kode mata uang ISO 4217."
            continue
        if "transaction_date" not in fields and _infer_col_dtype(frame[col]) == "datetime":
            fields["transaction_date"] = col_s
            reserved_for_target.add(col_s)
            reasons["transaction_date"] = f"Nilai '{col_s}' terdeteksi berformat tanggal/waktu."
            continue
        if (
            "counterparty_country" not in fields
            and non_empty.str.upper().str.match(_ISO2_RE).mean() > 0.90
            and non_empty.nunique() >= 2
            and not _sniff_direction(frame[col])
        ):
            fields["counterparty_country"] = col_s
            reserved_for_target.add(col_s)
            reasons["counterparty_country"] = f"Nilai '{col_s}' terdeteksi sebagai kode negara 2 huruf."

    # Compute low_cardinality & positive/negative label guesses cleanly.
    low_cardinality: dict[str, list[str]] = dict(base["low_cardinality"])
    if label_col and label_col not in low_cardinality:
        distinct = frame[label_col].astype("string").fillna("").str.strip().unique()
        if len(distinct) <= LOW_CARDINALITY:
            low_cardinality[label_col] = sorted(str(v) for v in distinct if str(v))

    label_vals = [v for v in low_cardinality.get(label_col or "", []) if v.strip()]
    positives = [v for v in label_vals if v.strip().casefold() in EXTENDED_POSITIVE_DEFAULTS]
    complements = {
        EXTENDED_BINARY_PAIRS[v.strip().casefold()]
        for v in positives
        if v.strip().casefold() in EXTENDED_BINARY_PAIRS
    }
    negatives = [v for v in label_vals if v.strip().casefold() in complements]
    if positives and not negatives and len(label_vals) == 2:
        negatives = [v for v in label_vals if v not in positives]

    date_format = (
        _sniff_date_format(frame[fields["transaction_date"]])
        if "transaction_date" in fields
        else base["date_format"]
    )
    default_currency = None
    if "currency" not in fields:
        # Infer hint if amount column explicitly mentions IDR/RP (only as editable suggestion).
        amt_col = fields.get("amount", "")
        if any(tok in _name(amt_col) for tok in ("idr", "rp", "rupiah")):
            default_currency = "IDR"

    suggestion = {
        "fields": fields,
        "label_column": label_col,
        "positive_values": positives,
        "negative_values": negatives,
        "category_column": category_col,
        "date_format": date_format,
        "default_currency": default_currency,
        "low_cardinality": low_cardinality,
    }
    return suggestion, reasons


_SYSTEM_PROMPT = (
    "Anda adalah asisten data engineering untuk sistem deteksi kejahatan keuangan (Fraud & AML). "
    "Tugas Anda: berdasarkan metadata tabel dan maksimal 5 baris sampel (bukan seluruh data), "
    "usulkan (1) rencana penggabungan tabel (`join_plan`) jika `source_tables` berisi lebih dari 1 tabel, "
    "dan (2) pemetaan kolom (`mapping`) ke kolom kanonik FCIP. "
    "Aturan ketat: "
    "(a) HANYA gunakan nama tabel dan nama kolom yang PERSIS ada pada input metadata; jangan pernah mengarang kolom. "
    "(b) Satu kolom sumber tidak boleh dipetakan ke dua field sekaligus, dan kolom label/kategori tidak boleh masuk ke `fields`. "
    "(c) Untuk `join_plan`, pilih tabel transaksi utama sebagai `base_table`, gunakan `join_type: \"left\"` sebagai default, "
    "dan tandai `is_label_table: true` untuk tabel yang khusus berisi label fraud/kasus. "
    "(d) Balas HANYA JSON valid tanpa teks tambahan dengan skema: "
    "{\"join_plan\": {\"base_table\": str, \"steps\": [{\"left_table\": str, \"right_table\": str, "
    "\"left_key\": str, \"right_key\": str, \"join_type\": \"left\"|\"inner\", \"is_label_table\": bool, \"reason\": str}]} | null, "
    "\"mapping\": {\"fields\": {canonical_key: source_col}, \"label_column\": str|null, "
    "\"positive_values\": [str], \"negative_values\": [str], \"category_column\": str|null, "
    "\"date_format\": \"iso\"|\"month_first\", \"default_currency\": str|null}, "
    "\"field_reasons\": {key: short_indonesian_reason}, \"summary\": short_indonesian_summary}."
)


class LabLlmClient:
    """OpenAI-compatible chat-completions client for Lab schema & join-plan recommendations."""

    def __init__(self, endpoint: str, api_key: str, model: str, timeout: int = 20) -> None:
        self.endpoint = endpoint
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def suggest(self, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps({
            "model": self.model,
            **LLM_SUGGEST_PARAMETERS,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
        }).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                raw_text = response.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ValueError(f"LLM endpoint tidak dapat dihubungi: {exc}") from exc

        try:
            content = json.loads(raw_text)["choices"][0]["message"]["content"]
            cleaned = str(content).strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
                cleaned = re.sub(r"\s*```$", "", cleaned)
            parsed = json.loads(cleaned)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ValueError(f"Output JSON LLM tidak valid: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("Output JSON LLM harus berupa objek.")
        return parsed


def configured_lab_llm() -> LabLlmClient | None:
    """Resolve optional LLM client: prefer LAB_LLM_* env/settings, else reuse NARRATIVE_LLM_*."""
    settings = get_settings()
    endpoint = os.environ.get("LAB_LLM_ENDPOINT") or settings.lab_llm_endpoint or os.environ.get("NARRATIVE_LLM_ENDPOINT") or settings.narrative_llm_endpoint
    api_key = os.environ.get("LAB_LLM_API_KEY") or settings.lab_llm_api_key or os.environ.get("NARRATIVE_LLM_API_KEY") or settings.narrative_llm_api_key
    model = os.environ.get("LAB_LLM_MODEL") or settings.lab_llm_model or os.environ.get("NARRATIVE_LLM_MODEL") or settings.narrative_llm_model
    timeout = int(os.environ.get("LAB_LLM_TIMEOUT_SECONDS") or settings.lab_llm_timeout_seconds or 20)
    if not (endpoint and api_key and model):
        return None
    return LabLlmClient(endpoint=endpoint, api_key=api_key, model=model, timeout=timeout)


def _validate_llm_mapping(
    raw_mapping: Any,
    joined_frame: pd.DataFrame,
    baseline: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(raw_mapping, dict):
        raise ValueError("Bagian mapping tidak valid.")
    cols = set(str(c) for c in joined_frame.columns)
    valid_field_keys = set(FIELD_KEYS)

    fields_in = raw_mapping.get("fields")
    if not isinstance(fields_in, dict):
        raise ValueError("mapping.fields harus berupa objek.")

    clean_fields: dict[str, str] = {}
    used_cols: set[str] = set()
    for k, v in fields_in.items():
        if not v:
            continue
        ks, vs = str(k), str(v)
        if ks not in valid_field_keys or vs not in cols or vs in used_cols:
            continue
        clean_fields[ks] = vs
        used_cols.add(vs)

    # Require at least the 3 core required fields (either from LLM or baseline merge).
    for req_key in ("account_number", "transaction_date", "amount"):
        if req_key not in clean_fields and req_key in baseline["fields"]:
            cand = baseline["fields"][req_key]
            if cand not in used_cols:
                clean_fields[req_key] = cand
                used_cols.add(cand)

    label_col = raw_mapping.get("label_column")
    label_col = str(label_col) if label_col and str(label_col) in cols and str(label_col) not in used_cols else baseline["label_column"]
    category_col = raw_mapping.get("category_column")
    category_col = (
        str(category_col)
        if category_col and str(category_col) in cols and str(category_col) not in used_cols and str(category_col) != label_col
        else baseline["category_column"]
    )

    low_card = dict(baseline["low_cardinality"])
    if label_col and label_col not in low_card:
        distinct = joined_frame[label_col].astype("string").fillna("").str.strip().unique()
        if len(distinct) <= LOW_CARDINALITY:
            low_card[label_col] = sorted(str(v) for v in distinct if str(v))
    valid_label_vals = set(low_card.get(label_col or "", []))

    def _clean_vals(vals: Any, fallback: list[str]) -> list[str]:
        if not isinstance(vals, list):
            return fallback
        cleaned = [str(x).strip() for x in vals if str(x).strip()]
        if valid_label_vals:
            cleaned = [x for x in cleaned if x in valid_label_vals]
        return cleaned or fallback

    positives = _clean_vals(raw_mapping.get("positive_values"), baseline["positive_values"])
    negatives = [v for v in _clean_vals(raw_mapping.get("negative_values"), baseline["negative_values"]) if v not in positives]

    date_format = raw_mapping.get("date_format")
    if date_format not in {"iso", "month_first"}:
        date_format = baseline["date_format"]

    default_currency = raw_mapping.get("default_currency")
    if default_currency is not None:
        dc = str(default_currency).strip().upper()
        default_currency = dc if re.fullmatch(r"[A-Z]{3}", dc) else baseline.get("default_currency")
    else:
        default_currency = baseline.get("default_currency")

    return {
        "fields": clean_fields,
        "label_column": label_col,
        "positive_values": positives,
        "negative_values": negatives,
        "category_column": category_col,
        "date_format": date_format,
        "default_currency": default_currency,
        "low_cardinality": low_card,
    }


def _validate_llm_join_plan(
    raw_plan: Any,
    tables: dict[str, pd.DataFrame] | None,
    baseline_plan: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not tables or len(tables) < 2:
        return None
    if not isinstance(raw_plan, dict):
        return baseline_plan
    base = str(raw_plan.get("base_table") or "")
    if base not in tables:
        return baseline_plan
    raw_steps = raw_plan.get("steps")
    if not isinstance(raw_steps, list):
        return baseline_plan

    seen_tables = {base}
    available_cols = set(str(c) for c in tables[base].columns)
    clean_steps: list[dict[str, Any]] = []

    for st in raw_steps:
        if not isinstance(st, dict):
            continue
        lt = str(st.get("left_table") or base)
        rt = str(st.get("right_table") or "")
        lk = str(st.get("left_key") or "")
        rk = str(st.get("right_key") or "")
        jt = str(st.get("join_type") or "left").lower()
        if jt not in JOIN_TYPES:
            jt = "left"
        if rt not in tables or rt in seen_tables or lt not in seen_tables:
            continue
        if lk not in available_cols or rk not in set(str(c) for c in tables[rt].columns):
            continue
        clean_steps.append({
            "left_table": lt,
            "right_table": rt,
            "left_key": lk,
            "right_key": rk,
            "join_type": jt,
            "is_label_table": bool(st.get("is_label_table", False)),
            "reason": str(st.get("reason") or f"Disarankan LLM: '{lk}' ↔ '{rk}'."),
        })
        seen_tables.add(rt)
        available_cols.update(str(c) for c in tables[rt].columns)

    if not clean_steps and baseline_plan and baseline_plan.get("steps"):
        return baseline_plan
    return {
        "base_table": base,
        "steps": clean_steps,
        "unjoined_tables": [t for t in tables if t not in seen_tables],
        "source": "llm",
        "warnings": [],
    }


def suggest_pipeline_with_llm(
    *,
    joined_frame: pd.DataFrame,
    tables: dict[str, pd.DataFrame] | None = None,
    source_files_meta: list[dict[str, Any]] | None = None,
    current_join_plan: dict[str, Any] | None = None,
    llm_client: LabLlmClient | None = None,
) -> dict[str, Any]:
    """Recommend column mapping (and multi-table join plan when >1 file) via LLM with deterministic fallback."""
    heuristic_mapping, heuristic_reasons = heuristic_suggest_mapping(joined_frame)
    heuristic_join = (
        current_join_plan
        if current_join_plan and current_join_plan.get("steps")
        else (infer_join_plan(tables) if tables and len(tables) > 1 else None)
    )

    client = llm_client if llm_client is not None else configured_lab_llm()
    if client is None:
        return {
            "source": "heuristic",
            "model_id": None,
            "fallback_reason": "API key/endpoint LLM belum dikonfigurasi; menggunakan pencocokan heuristik deterministik (ID/EN).",
            "summary": (
                f"Heuristik memetakan {len(heuristic_mapping['fields'])} field transaksi"
                + (f" dan kolom label '{heuristic_mapping['label_column']}'." if heuristic_mapping["label_column"] else ".")
            ),
            "mapping": heuristic_mapping,
            "join_plan": heuristic_join,
            "field_reasons": heuristic_reasons,
            "sample_rows_sent": 0,
        }

    payload = build_llm_metadata_payload(
        tables=tables,
        joined_frame=joined_frame,
        source_files_meta=source_files_meta,
        max_samples=MAX_LLM_SAMPLE_ROWS,
    )
    try:
        raw_out = client.suggest(payload)
        validated_mapping = _validate_llm_mapping(raw_out.get("mapping"), joined_frame, heuristic_mapping)
        validated_join = _validate_llm_join_plan(raw_out.get("join_plan"), tables, heuristic_join)
        raw_reasons = raw_out.get("field_reasons")
        merged_reasons = dict(heuristic_reasons)
        if isinstance(raw_reasons, dict):
            for k, v in raw_reasons.items():
                if v:
                    merged_reasons[str(k)] = str(v)[:240]
        summary = str(raw_out.get("summary") or "").strip() or (
            f"AI ({client.model}) menyarankan pemetaan {len(validated_mapping['fields'])} field transaksi dari metadata & {MAX_LLM_SAMPLE_ROWS} baris sampel."
        )
        return {
            "source": "llm",
            "model_id": client.model,
            "fallback_reason": None,
            "summary": summary,
            "mapping": validated_mapping,
            "join_plan": validated_join,
            "field_reasons": merged_reasons,
            "sample_rows_sent": len(payload["joined_table"]["sample_rows"]),
        }
    except Exception as exc:  # noqa: BLE001 — fallback must never fail demo or upload flow
        return {
            "source": "heuristic",
            "model_id": client.model,
            "fallback_reason": f"LLM tidak tersedia/tidak valid ({exc}); dialihkan aman ke heuristik deterministik.",
            "summary": (
                f"Fallback heuristik memetakan {len(heuristic_mapping['fields'])} field transaksi"
                + (f" dan kolom label '{heuristic_mapping['label_column']}'." if heuristic_mapping["label_column"] else ".")
            ),
            "mapping": heuristic_mapping,
            "join_plan": heuristic_join,
            "field_reasons": heuristic_reasons,
            "sample_rows_sent": len(payload["joined_table"]["sample_rows"]),
        }
