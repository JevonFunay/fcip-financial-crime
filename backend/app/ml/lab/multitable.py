"""Multi-table raw upload storage, auto-join inference, safe join execution, and monitoring replay.

Supports uploading 1 or multiple raw CSV/Parquet tables (e.g., daily transactions,
customer/account master, and separate fraud label table), inferring the base table
and join keys deterministically from column aliases + value overlap, safely executing
left/inner joins with cardinality & row-explosion guards, and replaying the exact
feature joins during monitoring while automatically skipping label tables.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from app.config import get_settings
from app.ml.lab.mapping import (
    CATEGORY_ALIASES,
    LABEL_ALIASES,
    MAX_ROWS,
    LabDataError,
    _name,
    read_table_bytes,
)

JOIN_TYPES = ("left", "inner")
MAX_KEY_SAMPLE = 5_000
ROW_EXPLOSION_FACTOR = 1.5

_KEY_FAMILIES: dict[str, frozenset[str]] = {
    "transaction": frozenset({
        "transactionref", "transactionid", "txnid", "txnref", "trxid", "idtrx", "notrx",
        "kodetrx", "kodetransaksi", "idtransaksi", "idmutasi", "nomutasi", "refmutasi",
        "reftrx", "referenceid", "transid", "nomorreferensi", "mutasiid", "idtrans",
    }),
    "account": frozenset({
        "accountnumber", "accountid", "accountno", "account", "norekening", "norek",
        "rekening", "idrekening", "nomorrek", "nomorrekening", "idakun", "kodeakun",
        "akun", "cardid", "walletid", "sourceaccountid", "rekeningasal", "rekasal",
        "nameorig", "acctno", "acctid",
    }),
    "customer": frozenset({
        "customerid", "customerref", "idnasabah", "kodenasabah", "nasabah", "cif",
        "cifno", "nocif", "userid", "idpelanggan", "nik", "idcust",
    }),
    "device": frozenset({
        "deviceid", "deviceref", "idperangkat", "kodedevice", "kodeperangkat",
        "perangkat", "hpid", "devicehash", "sourcedeviceid",
    }),
    "merchant": frozenset({
        "merchantid", "merchantref", "idmerchant", "kodemerchant", "tokoid",
        "sourcemerchantid",
    }),
    "counterparty": frozenset({
        "counterpartyid", "counterpartyref", "rektujuan", "rekeningtujuan",
        "idpenerima", "destaccountid", "destinationaccount", "namedest", "lawantrx",
    }),
}

_TXN_TABLE_HINTS = ("mutasi", "transaksi", "trx", "txn", "transaction", "payment", "ledger", "aktivitas")
_LABEL_TABLE_HINTS = ("label", "fraud", "kasus", "penipuan", "target", "sar", "flag", "groundtruth", "investigasi", "alert")
_REF_TABLE_HINTS = ("master", "nasabah", "customer", "account", "rekening", "akun", "device", "perangkat", "merchant", "profile")

_DATE_COL_HINTS = (
    "transactiondate", "timestamp", "datetime", "valuedatetime", "txndate", "transactiontime",
    "transactiondatetime", "date", "time", "createdat", "tgltrx", "tglmutasi", "waktutrx",
    "waktutransaksi", "tanggaltransaksi", "tgltransaksi", "jamtrx", "waktukejadian", "tanggal",
)
_AMOUNT_COL_HINTS = (
    "amount", "transactionamount", "amountoriginal", "amt", "value", "nominal", "nominalidr",
    "jmltrx", "jumlahtransaksi", "nilaitrx", "nilaitransaksi", "besartransaksi", "mutasirp",
    "totalrp", "jumlah", "nilai",
)
_EXTRA_LABEL_HINTS = (
    *LABEL_ALIASES,
    "statusfraud", "indikasifraud", "flagpenipuan", "ispenipuan", "hasilinvestigasi",
    "statuskasus", "hasilreview", "labelkasus", "penipuan", "terindikasi", "fraudstatus",
)
_EXTRA_CATEGORY_HINTS = (
    *CATEGORY_ALIASES,
    "modus", "moduskasus", "jenispenipuan", "tipekasus", "tipologi", "kodepola", "polakasus",
)


def lab_storage_root() -> Path:
    """Resolve the persistent directory for multi-table raw files (env override supported for tests)."""
    configured = os.environ.get("LAB_STORAGE_DIR") or get_settings().lab_storage_dir
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[3] / "storage" / "lab_datasets"


def normalize_table_name(file_name: str, used: set[str]) -> str:
    stem = Path(file_name or "table").stem
    clean = re.sub(r"[^a-z0-9]+", "_", stem.strip().lower()).strip("_") or "table"
    candidate = clean[:48]
    suffix = 2
    while candidate in used:
        candidate = f"{clean[:42]}_{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def _key_family(col_name: str) -> str | None:
    norm = _name(col_name)
    for family, aliases in _KEY_FAMILIES.items():
        if norm in aliases:
            return family
    return None


def _looks_like_date_col(col_name: str, series: pd.Series) -> bool:
    norm = _name(col_name)
    if norm in _DATE_COL_HINTS or any(tok in norm for tok in ("tgl", "tanggal", "waktu", "timestamp", "datetime")):
        return True
    sample = series.astype("string").fillna("").str.strip()
    sample = sample[sample.ne("")].head(100)
    if sample.empty:
        return False
    # Avoid treating pure integers as timestamps.
    if sample.str.fullmatch(r"-?\d+(\.\d+)?").mean() > 0.8:
        return False
    parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
    return float(parsed.notna().mean()) >= 0.85


def _looks_like_amount_col(col_name: str, series: pd.Series) -> bool:
    norm = _name(col_name)
    if norm in _AMOUNT_COL_HINTS or any(tok in norm for tok in ("nominal", "amount", "nilai", "mutasirp", "jmltrx")):
        sample = series.astype("string").fillna("").str.strip()
        sample = sample[sample.ne("")].head(100)
        if sample.empty:
            return True
        cleaned = sample.str.replace(r"[RpIDR,\s]", "", regex=True)
        parsed = pd.to_numeric(cleaned, errors="coerce")
        return float(parsed.notna().mean()) >= 0.7
    return False


def _looks_like_label_col(col_name: str) -> bool:
    norm = _name(col_name)
    return norm in _EXTRA_LABEL_HINTS or any(
        tok in norm for tok in ("fraud", "penipuan", "launder", "suspicious", "statuskasus", "hasilreview", "label")
    )


def _looks_like_category_col(col_name: str) -> bool:
    norm = _name(col_name)
    return norm in _EXTRA_CATEGORY_HINTS


def detect_table_roles(tables: dict[str, pd.DataFrame]) -> tuple[str, dict[str, str]]:
    """Identify the primary transaction/base table and classify each table as transaction/reference/label."""
    if not tables:
        raise LabDataError("Minimal satu tabel harus diunggah.")
    if len(tables) == 1:
        only = next(iter(tables))
        return only, {only: "transaction"}

    max_rows = max(len(df) for df in tables.values()) or 1
    txn_scores: dict[str, float] = {}
    has_date: dict[str, bool] = {}
    has_amount: dict[str, bool] = {}
    has_label: dict[str, bool] = {}

    for tname, df in tables.items():
        cols = [str(c) for c in df.columns]
        d_flag = any(_looks_like_date_col(c, df[c]) for c in cols)
        a_flag = any(_looks_like_amount_col(c, df[c]) for c in cols)
        l_flag = any(_looks_like_label_col(c) for c in cols)
        has_date[tname] = d_flag
        has_amount[tname] = a_flag
        has_label[tname] = l_flag

        norm_t = _name(tname)
        score = 0.0
        if d_flag:
            score += 3.0
        if a_flag:
            score += 3.0
        score += 2.0 * (len(df) / max_rows)
        if any(h in norm_t for h in _TXN_TABLE_HINTS):
            score += 2.5
        if any(h in norm_t for h in _LABEL_TABLE_HINTS):
            score -= 3.5
        if any(h in norm_t for h in _REF_TABLE_HINTS):
            score -= 2.0
        txn_scores[tname] = score

    base_table = max(tables.keys(), key=lambda t: (txn_scores[t], len(tables[t]), t))
    roles: dict[str, str] = {}
    for tname, df in tables.items():
        if tname == base_table:
            roles[tname] = "transaction"
            continue
        norm_t = _name(tname)
        is_label_name = any(h in norm_t for h in _LABEL_TABLE_HINTS)
        has_cat = any(_looks_like_category_col(str(c)) for c in df.columns)
        # A non-base table with label columns or label table naming (and without full txn date+amount) is a label table.
        if (has_label[tname] or is_label_name) and not (has_date[tname] and has_amount[tname]):
            roles[tname] = "label"
        elif is_label_name and has_cat:
            roles[tname] = "label"
        else:
            roles[tname] = "reference"
    return base_table, roles


def _trimmed_non_empty(series: pd.Series) -> pd.Series:
    s = series.astype("string").fillna("").str.strip()
    return s[s.ne("")]


def _sample_key_set(series: pd.Series) -> set[str]:
    clean = _trimmed_non_empty(series)
    if clean.empty:
        return set()
    if len(clean) > MAX_KEY_SAMPLE:
        clean = clean.iloc[:MAX_KEY_SAMPLE]
    return set(clean.unique().tolist())


def _is_candidate_key_column(col_name: str, series: pd.Series, table_len: int) -> bool:
    if _looks_like_amount_col(col_name, series) and _key_family(col_name) is None:
        return False
    if _looks_like_date_col(col_name, series) and _key_family(col_name) is None:
        return False
    if _looks_like_label_col(col_name) and _key_family(col_name) is None:
        return False
    clean = _trimmed_non_empty(series)
    if clean.empty:
        return False
    nunique = int(clean.nunique())
    # Exclude low-cardinality flags/statuses/currencies unless the table itself is tiny.
    if table_len > 10 and nunique <= 4:
        return False
    return True


def _name_similarity(left_col: str, right_col: str) -> float:
    ln = _name(left_col)
    rn = _name(right_col)
    if not ln or not rn:
        return 0.0
    if ln == rn:
        return 1.0
    lf = _key_family(left_col)
    rf = _key_family(right_col)
    if lf and rf and lf == rf:
        return 0.85
    if len(ln) >= 4 and len(rn) >= 4 and (ln in rn or rn in ln):
        return 0.45
    return 0.0


def _cardinality_label(left_unique_ratio: float, right_unique_ratio: float) -> str:
    l_u = left_unique_ratio >= 0.99
    r_u = right_unique_ratio >= 0.99
    if l_u and r_u:
        return "one_to_one"
    if not l_u and r_u:
        return "many_to_one"
    if l_u and not r_u:
        return "one_to_many"
    return "many_to_many"


def infer_join_plan(
    tables: dict[str, pd.DataFrame],
    *,
    preferred_base: str | None = None,
) -> dict[str, Any]:
    """Deterministically infer a multi-table join plan using column aliases, value overlap, and cardinality."""
    if len(tables) < 2:
        only = next(iter(tables)) if tables else ""
        return {
            "base_table": only,
            "steps": [],
            "unjoined_tables": [],
            "source": "heuristic",
            "warnings": [],
            "revision": 1,
        }

    detected_base, roles = detect_table_roles(tables)
    base_table = preferred_base if preferred_base in tables else detected_base

    # Order reference tables first, label tables last so reference attributes are available early.
    remaining = [t for t in tables if t != base_table]
    remaining.sort(key=lambda t: (1 if roles.get(t) == "label" else 0, -len(tables[t]), t))

    # Track currently available columns and their source table/series for progressive chaining.
    available_cols: list[tuple[str, str, pd.Series, set[str], float]] = []

    def _register_table_cols(tname: str, df: pd.DataFrame) -> None:
        tlen = len(df)
        for col in df.columns:
            col_s = str(col)
            series = df[col]
            if not _is_candidate_key_column(col_s, series, tlen):
                continue
            vals = _sample_key_set(series)
            if not vals:
                continue
            clean = _trimmed_non_empty(series)
            uniq_ratio = float(clean.nunique() / len(clean)) if len(clean) else 0.0
            available_cols.append((tname, col_s, series, vals, uniq_ratio))

    _register_table_cols(base_table, tables[base_table])

    steps: list[dict[str, Any]] = []
    unjoined: list[str] = []
    warnings: list[str] = []

    pending = list(remaining)
    # Iteratively attach the highest-confidence joinable table (supports transitive joins A -> B -> C).
    while pending:
        best_choice: tuple[float, str, dict[str, Any]] | None = None
        for rname in pending:
            rdf = tables[rname]
            rlen = len(rdf)
            for rcol in rdf.columns:
                rcol_s = str(rcol)
                rseries = rdf[rcol]
                if not _is_candidate_key_column(rcol_s, rseries, rlen):
                    continue
                rvals = _sample_key_set(rseries)
                if not rvals:
                    continue
                rclean = _trimmed_non_empty(rseries)
                runiq = float(rclean.nunique() / len(rclean)) if len(rclean) else 0.0

                for ltname, lcol_s, _lseries, lvals, luniq in available_cols:
                    inter = len(lvals & rvals)
                    if inter == 0:
                        continue
                    denom = min(len(lvals), len(rvals))
                    overlap_ratio = inter / denom if denom else 0.0
                    if overlap_ratio < 0.05:
                        continue
                    left_cov = inter / len(lvals) if lvals else 0.0
                    nsim = _name_similarity(lcol_s, rcol_s)
                    # Require either meaningful name similarity OR strong key overlap with high right uniqueness.
                    if nsim == 0.0 and (overlap_ratio < 0.50 or runiq < 0.85):
                        continue
                    score = overlap_ratio * 0.50 + nsim * 0.35 + min(runiq, 1.0) * 0.15
                    if score < 0.30:
                        continue
                    # Prefer attaching directly to base_table when scores tie.
                    tie_bonus = 0.02 if ltname == base_table else 0.0
                    total_score = score + tie_bonus
                    card = _cardinality_label(luniq, runiq)
                    candidate_step = {
                        "left_table": ltname,
                        "right_table": rname,
                        "left_key": lcol_s,
                        "right_key": rcol_s,
                        "join_type": "left",
                        "is_label_table": roles.get(rname) == "label",
                        "estimated_cardinality": card,
                        "key_overlap": round(overlap_ratio, 4),
                        "left_coverage": round(left_cov, 4),
                        "reason": (
                            f"Cocok via key '{lcol_s}' ↔ '{rcol_s}' "
                            f"(irisan nilai {overlap_ratio * 100:.0f}%, kardinalitas {card.replace('_', '-')})."
                        ),
                    }
                    if best_choice is None or total_score > best_choice[0]:
                        best_choice = (total_score, rname, candidate_step)

        if best_choice is None:
            unjoined.extend(pending)
            for missed in pending:
                warnings.append(
                    f"Tabel '{missed}' belum menemukan kandidat join key otomatis dengan irisan nilai yang cukup; "
                    "atur rencana join secara manual bila perlu."
                )
            break

        _, chosen_table, step = best_choice
        steps.append(step)
        pending.remove(chosen_table)
        _register_table_cols(chosen_table, tables[chosen_table])

    return {
        "base_table": base_table,
        "steps": steps,
        "unjoined_tables": unjoined,
        "source": "heuristic",
        "warnings": warnings,
        "revision": 1,
    }


@dataclass
class JoinExecutionResult:
    frame: pd.DataFrame
    plan: dict[str, Any]
    report: dict[str, Any] = field(default_factory=dict)


def _match_monitoring_tables(
    uploaded_tables: dict[str, pd.DataFrame],
    join_plan: dict[str, Any],
    source_files_meta: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Map uploaded monitoring table names onto the training plan's canonical table names.

    Matches by: (1) exact normalized table name, (2) prefix/stem containment (e.g.
    `mutasi_harian_baru` -> `mutasi_harian`), (3) column-schema Jaccard similarity.
    """
    expected_tables: list[str] = []
    if join_plan.get("base_table"):
        expected_tables.append(str(join_plan["base_table"]))
    for step in join_plan.get("steps") or []:
        rt = str(step.get("right_table") or "")
        if rt and rt not in expected_tables:
            expected_tables.append(rt)

    expected_cols: dict[str, set[str]] = {}
    for meta in source_files_meta or []:
        tname = str(meta.get("table_name") or "")
        if tname:
            expected_cols[tname] = {_name(c) for c in (meta.get("columns") or [])}

    matched: dict[str, pd.DataFrame] = {}
    alias_map: dict[str, str] = {}  # expected_table -> uploaded_table
    remaining_uploaded = dict(uploaded_tables)

    # Pass 1: exact normalized match.
    for exp in expected_tables:
        if exp in remaining_uploaded:
            matched[exp] = remaining_uploaded.pop(exp)
            alias_map[exp] = exp

    # Pass 2: stem/prefix containment (e.g. mutasi_harian_baru <-> mutasi_harian).
    for exp in expected_tables:
        if exp in matched:
            continue
        exp_norm = _name(exp)
        for up_name in list(remaining_uploaded.keys()):
            up_norm = _name(up_name)
            if exp_norm and up_norm and (up_norm.startswith(exp_norm) or exp_norm.startswith(up_norm)):
                matched[exp] = remaining_uploaded.pop(up_name)
                alias_map[exp] = up_name
                break

    # Pass 3: column-schema Jaccard similarity (handles arbitrary renamed inference files).
    for exp in expected_tables:
        if exp in matched or exp not in expected_cols or not expected_cols[exp]:
            continue
        best_up: tuple[float, str] | None = None
        exp_set = expected_cols[exp]
        for up_name, up_df in remaining_uploaded.items():
            up_set = {_name(c) for c in up_df.columns}
            union = len(exp_set | up_set)
            if not union:
                continue
            jaccard = len(exp_set & up_set) / union
            if jaccard >= 0.45 and (best_up is None or jaccard > best_up[0]):
                best_up = (jaccard, up_name)
        if best_up is not None:
            matched[exp] = remaining_uploaded.pop(best_up[1])
            alias_map[exp] = best_up[1]

    return matched, alias_map


def execute_join_plan(
    tables: dict[str, pd.DataFrame],
    join_plan: dict[str, Any],
    *,
    for_monitoring: bool = False,
    mapping: dict[str, Any] | None = None,
    source_files_meta: list[dict[str, Any]] | None = None,
) -> JoinExecutionResult:
    """Execute a validated join plan safely, guarding against row explosions and column collisions."""
    if not tables:
        raise LabDataError("Tidak ada tabel yang dapat digabungkan.")

    base_table = str(join_plan.get("base_table") or "")
    steps_in = list(join_plan.get("steps") or [])

    alias_map: dict[str, str] = {}
    effective_tables = tables
    if for_monitoring and (base_table not in tables or len(tables) > 1):
        effective_tables, alias_map = _match_monitoring_tables(tables, join_plan, source_files_meta)

    if base_table not in effective_tables:
        if for_monitoring:
            raise LabDataError(
                f"Tabel utama '{base_table}' tidak ditemukan pada file monitoring yang diunggah. "
                f"Unggah tabel fitur yang sesuai struktur pelatihan (tanpa tabel label)."
            )
        raise LabDataError(f"Tabel utama '{base_table}' tidak ditemukan pada file yang diunggah.")

    mapped_feature_cols: set[str] = set()
    if isinstance(mapping, dict):
        mapped_feature_cols = {str(v) for v in (mapping.get("fields") or {}).values() if v}

    current = effective_tables[base_table].copy().reset_index(drop=True)
    # Track column ownership so renamed keys remain findable for chained steps.
    col_owner: dict[str, str] = {str(c): base_table for c in current.columns}
    existing_norm: set[str] = {_name(c) for c in current.columns}

    step_reports: list[dict[str, Any]] = []
    skipped_steps: list[dict[str, Any]] = []
    warnings: list[str] = []
    joined_tables: list[str] = [base_table]

    for idx, raw_step in enumerate(steps_in):
        right_table = str(raw_step.get("right_table") or "")
        left_table = str(raw_step.get("left_table") or base_table)
        left_key = str(raw_step.get("left_key") or "")
        right_key = str(raw_step.get("right_key") or "")
        join_type = str(raw_step.get("join_type") or "left").lower()
        is_label_table = bool(raw_step.get("is_label_table", False))

        if join_type not in JOIN_TYPES:
            raise LabDataError(f"Tipe join tidak didukung pada langkah {idx + 1}: '{join_type}' (gunakan left atau inner).")

        if for_monitoring and is_label_table:
            skipped_steps.append({
                "right_table": right_table,
                "reason": f"Tabel label '{right_table}' dilewati otomatis saat monitoring.",
            })
            continue

        if right_table not in effective_tables:
            if for_monitoring:
                # Check if any mapped feature column came from this table.
                table_meta = next(
                    (m for m in (source_files_meta or []) if m.get("table_name") == right_table),
                    None,
                )
                meta_cols = set(table_meta.get("columns") or []) if table_meta else set()
                needed = [
                    c for c in mapped_feature_cols
                    if c in meta_cols or c.startswith(f"{right_table}__")
                ]
                if needed:
                    raise LabDataError(
                        f"Tabel fitur '{right_table}' belum diunggah untuk monitoring "
                        f"(dibutuhkan untuk kolom: {', '.join(sorted(needed))})."
                    )
                skipped_steps.append({
                    "right_table": right_table,
                    "reason": f"Tabel '{right_table}' tidak diunggah dan tidak dipakai sebagai kolom fitur monitoring.",
                })
                continue
            raise LabDataError(f"Tabel tujuan join '{right_table}' tidak ditemukan pada unggahan.")

        if right_table == base_table or right_table in joined_tables:
            raise LabDataError(f"Tabel '{right_table}' tidak boleh digabungkan lebih dari sekali.")

        # Resolve left_key against current columns (support prefixed name if earlier join renamed it).
        resolved_left_key = left_key
        if resolved_left_key not in current.columns:
            prefixed = f"{left_table}__{left_key}"
            if prefixed in current.columns:
                resolved_left_key = prefixed
            else:
                raise LabDataError(
                    f"Kolom join kiri '{left_key}' tidak ditemukan saat menggabungkan '{right_table}'."
                )

        rdf = effective_tables[right_table].copy().reset_index(drop=True)
        if right_key not in rdf.columns:
            raise LabDataError(f"Kolom join kanan '{right_key}' tidak ditemukan pada tabel '{right_table}'.")

        rows_before = int(len(current))
        lkey_series = current[resolved_left_key].astype("string").fillna("").str.strip()
        rkey_series = rdf[right_key].astype("string").fillna("").str.strip()

        l_non_empty = lkey_series[lkey_series.ne("")]
        r_non_empty = rkey_series[rkey_series.ne("")]
        l_uniq_ratio = float(l_non_empty.nunique() / len(l_non_empty)) if len(l_non_empty) else 0.0
        r_uniq_ratio = float(r_non_empty.nunique() / len(r_non_empty)) if len(r_non_empty) else 0.0
        cardinality = _cardinality_label(l_uniq_ratio, r_uniq_ratio)

        # Estimate output row count before merge to prevent uncontrolled many-to-many row explosion.
        r_counts = r_non_empty.value_counts()
        l_counts = l_non_empty.value_counts()
        right_dups = int((r_non_empty.duplicated()).sum())
        if join_type == "left":
            matched_est = int((l_counts.reindex(r_counts.index, fill_value=0) * r_counts).sum())
            unmatched_left = int(rows_before - l_counts.reindex(r_counts.index, fill_value=0).sum())
            estimated_rows = matched_est + max(unmatched_left, 0)
        else:
            estimated_rows = int((l_counts.reindex(r_counts.index, fill_value=0) * r_counts).sum())

        step_warning: str | None = None
        explosion_prevented = False
        right_dups_removed = 0

        # Guard against empty join key joining empty-to-empty across both tables.
        valid_r_mask = rkey_series.ne("")
        rdf_clean = rdf.loc[valid_r_mask].copy()
        rdf_clean["__fcip_join_key__"] = rkey_series.loc[valid_r_mask].to_numpy()

        if right_dups > 0:
            explosion_limit = max(int(rows_before * ROW_EXPLOSION_FACTOR), rows_before + 50)
            if estimated_rows > explosion_limit or estimated_rows > MAX_ROWS:
                before_r = len(rdf_clean)
                rdf_clean = rdf_clean.drop_duplicates(subset=["__fcip_join_key__"], keep="first")
                right_dups_removed = int(before_r - len(rdf_clean))
                explosion_prevented = True
                step_warning = (
                    f"Risiko ledakan baris ({cardinality.replace('_', '-')}, estimasi {estimated_rows:,} baris dari "
                    f"{rows_before:,}) pada '{right_table}.{right_key}': {right_dups_removed:,} kunci ganda sisi kanan "
                    "dideduplikasi otomatis (keep='first') agar baris transaksi tidak meledak."
                )
            else:
                step_warning = (
                    f"Kunci kanan '{right_table}.{right_key}' memiliki {right_dups:,} nilai ganda "
                    f"(kardinalitas {cardinality.replace('_', '-')}); periksa hasil jumlah baris setelah join."
                )

        # Resolve column name collisions cleanly before merging.
        rename_map: dict[str, str] = {}
        keep_r_cols: list[str] = ["__fcip_join_key__"]
        added_cols: list[str] = []
        renamed_cols: dict[str, str] = {}

        for col in rdf.columns:
            col_s = str(col)
            if col_s == right_key:
                continue  # Avoid duplicating the join key column.
            col_norm = _name(col_s)
            if col_norm in existing_norm:
                candidate = f"{right_table}__{col_s}"
                suffix = 2
                while _name(candidate) in existing_norm:
                    candidate = f"{right_table}__{col_s}_{suffix}"
                    suffix += 1
                rename_map[col_s] = candidate
                renamed_cols[col_s] = candidate
                added_cols.append(candidate)
                existing_norm.add(_name(candidate))
            else:
                added_cols.append(col_s)
                existing_norm.add(col_norm)
            keep_r_cols.append(col_s)

        rdf_ready = rdf_clean[keep_r_cols].rename(columns=rename_map)

        # Preserve empty left keys without accidentally matching them on right.
        sentinel_empty = "__FCIP_UNMATCHED_EMPTY_KEY__"
        current["__fcip_join_key__"] = lkey_series.where(lkey_series.ne(""), sentinel_empty).to_numpy()
        matched_keys = set(rdf_ready["__fcip_join_key__"].unique().tolist())
        matched_rows = int(current["__fcip_join_key__"].isin(matched_keys).sum())
        match_rate = round(matched_rows / rows_before, 4) if rows_before else 0.0

        merged = current.merge(rdf_ready, on="__fcip_join_key__", how=join_type, sort=False)
        merged = merged.drop(columns=["__fcip_join_key__"])
        for col_s in added_cols:
            merged[col_s] = merged[col_s].astype("string").fillna("").astype(object)
            col_owner[col_s] = right_table

        rows_after = int(len(merged))
        if rows_after > MAX_ROWS:
            raise LabDataError(
                f"Hasil penggabungan '{right_table}' mencapai {rows_after:,} baris, melebihi batas {MAX_ROWS:,} baris."
            )
        if rows_after == 0:
            raise LabDataError(
                f"Hasil penggabungan '{right_table}' menghasilkan 0 baris (tipe join '{join_type}', "
                f"key '{left_key}' ↔ '{right_key}'). Gunakan LEFT JOIN atau periksa kolom key."
            )

        if match_rate == 0.0:
            no_match_warn = (
                f"Join '{right_table}' ({left_key} ↔ {right_key}) tidak menemukan nilai yang cocok (0% match); "
                "periksa kembali pemilihan kolom key."
            )
            step_warning = f"{step_warning} {no_match_warn}".strip() if step_warning else no_match_warn
        elif is_label_table and not for_monitoring and match_rate < 1.0:
            unmatched_cnt = rows_before - matched_rows
            label_warn = (
                f"{unmatched_cnt:,} baris transaksi tidak ditemukan di tabel label '{right_table}'; "
                "baris tanpa nilai label eksplisit akan dikeluarkan saat validasi pemetaan."
            )
            step_warning = f"{step_warning} {label_warn}".strip() if step_warning else label_warn

        if step_warning:
            warnings.append(step_warning)

        step_reports.append({
            "left_table": left_table,
            "right_table": right_table,
            "left_key": left_key,
            "right_key": right_key,
            "join_type": join_type,
            "is_label_table": is_label_table,
            "estimated_cardinality": cardinality,
            "rows_before": rows_before,
            "rows_after": rows_after,
            "matched_rows": matched_rows,
            "match_rate": match_rate,
            "added_columns": added_cols,
            "renamed_columns": renamed_cols,
            "explosion_prevented": explosion_prevented,
            "right_duplicates_removed": right_dups_removed,
            "warning": step_warning,
            "reason": raw_step.get("reason"),
        })
        current = merged.reset_index(drop=True)
        joined_tables.append(right_table)

    unjoined_tables = [t for t in effective_tables if t not in joined_tables]
    updated_plan = {
        "base_table": base_table,
        "steps": step_reports,
        "unjoined_tables": unjoined_tables,
        "source": join_plan.get("source") or "heuristic",
        "warnings": warnings,
        "result_rows": int(len(current)),
        "result_columns": int(len(current.columns)),
        "revision": int(join_plan.get("revision") or 1),
    }
    report = {
        "applied": bool(step_reports),
        "base_table": base_table,
        "tables_joined": joined_tables,
        "skipped_steps": skipped_steps,
        "table_matches": alias_map,
        "result_rows": int(len(current)),
        "result_columns": int(len(current.columns)),
        "warnings": warnings,
        "steps": step_reports,
    }
    return JoinExecutionResult(frame=current, plan=updated_plan, report=report)


def frame_to_csv_bytes(frame: pd.DataFrame) -> bytes:
    """Serialize a materialized joined DataFrame to deterministic UTF-8 CSV bytes."""
    buf = io.StringIO()
    frame.to_csv(buf, index=False, lineterminator="\n")
    return buf.getvalue().encode("utf-8")


def parse_uploaded_tables(
    uploads: list[tuple[str, bytes]],
) -> tuple[dict[str, pd.DataFrame], list[dict[str, Any]], dict[str, bytes]]:
    """Read 1 or more uploaded CSV/Parquet files and return parsed frames, metadata, and raw bytes."""
    if not uploads:
        raise LabDataError("Unggah minimal satu file CSV atau Parquet.")

    tables: dict[str, pd.DataFrame] = {}
    raw_by_table: dict[str, bytes] = {}
    meta_list: list[dict[str, Any]] = []
    used_names: set[str] = set()

    for file_name, raw_bytes in uploads:
        frame, file_format = read_table_bytes(raw_bytes)
        tname = normalize_table_name(file_name, used_names)
        tables[tname] = frame
        raw_by_table[tname] = raw_bytes
        meta_list.append({
            "table_name": tname,
            "file_name": file_name,
            "file_format": file_format,
            "file_sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "file_size_bytes": len(raw_bytes),
            "row_count": int(len(frame)),
            "columns": [str(c) for c in frame.columns],
            "role_guess": "transaction",
            "storage_relpath": None,
        })

    if len(tables) > 1:
        _, roles = detect_table_roles(tables)
        for item in meta_list:
            item["role_guess"] = roles.get(item["table_name"], "reference")

    return tables, meta_list, raw_by_table


def persist_source_files(
    dataset_id: uuid.UUID,
    meta_list: list[dict[str, Any]],
    raw_by_table: dict[str, bytes],
) -> list[dict[str, Any]]:
    """Persist multi-table raw files cleanly under the dataset storage folder for deterministic re-join."""
    root = lab_storage_root()
    ds_dir = root / str(dataset_id)
    ds_dir.mkdir(parents=True, exist_ok=True)
    updated: list[dict[str, Any]] = []
    for item in meta_list:
        tname = item["table_name"]
        ext = "parquet" if item["file_format"] == "parquet" else "csv"
        safe_file = f"{tname}.{ext}"
        target = ds_dir / safe_file
        target.write_bytes(raw_by_table[tname])
        updated.append({
            **item,
            "storage_relpath": f"{dataset_id}/{safe_file}",
        })
    return updated


def load_persisted_source_tables(
    dataset_id: uuid.UUID,
    source_files_meta: list[dict[str, Any]],
) -> dict[str, pd.DataFrame]:
    """Reload previously persisted multi-table raw files from dataset storage."""
    root = lab_storage_root().resolve()
    tables: dict[str, pd.DataFrame] = {}
    for item in source_files_meta:
        tname = str(item["table_name"])
        rel = item.get("storage_relpath")
        if not rel:
            raise LabDataError(f"File sumber '{tname}' tidak memiliki path penyimpanan untuk di-join ulang.")
        candidate = (root / rel).resolve()
        if not str(candidate).startswith(str(root)):
            raise LabDataError(f"Path penyimpanan tidak valid untuk tabel '{tname}'.")
        if not candidate.is_file():
            raise LabDataError(
                f"File sumber mentah '{item.get('file_name', tname)}' tidak ditemukan di storage ({dataset_id})."
            )
        frame, _ = read_table_bytes(candidate.read_bytes())
        tables[tname] = frame
    return tables
