"""Multi-table raw upload storage, in-memory SQL engine (DuckDB/SQLite), UNION ALL + JOIN inference, and monitoring replay.

Supports:
- Detecting multiple compatible event tables to stack via `UNION ALL` (e.g.
  `mutasi_transaksi` + `mutasi_transfer`), then `LEFT JOIN`ing dimension/reference
  tables (`master_rekening`) and separate label tables (`kasus_fraud`).
- Generating clean, transparent, read-only ANSI SQL (`join_sql` for training and
  `inference_sql` without label joins for monitoring).
- Executing SQL safely inside an in-memory `duckdb` engine (with automatic Python
  built-in `sqlite3` read-only fallback if `duckdb` is unavailable).
- Strict read-only guard (`SELECT`/`WITH` only; blocks DDL/DML, multiple statements,
  and external file/network functions).
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import sqlite3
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
UNION_CTE_NAME = "combined_events"

# Strict read-only SQL blocklist (matched as whole words outside comments & string literals).
_FORBIDDEN_SQL_TOKENS = re.compile(
    r"\b("
    r"INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|"
    r"PRAGMA|COPY|EXPORT|IMPORT|CALL|LOAD|INSTALL|SET|VACUUM|GRANT|REVOKE|"
    r"BEGIN|COMMIT|ROLLBACK|SAVEPOINT|RELEASE|EXPLAIN|ANALYZE|CHECKPOINT|"
    r"MERGE|UPSERT|EXEC|EXECUTE|PREPARE|DEALLOCATE|"
    r"READ_CSV|READ_CSV_AUTO|READ_PARQUET|READ_JSON|READ_JSON_AUTO|READ_TEXT|"
    r"READ_BLOB|GLOB|HTTPFS|LOAD_EXTENSION|SHELL|SYSTEM|WRITE_CSV"
    r")\b",
    re.IGNORECASE,
)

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

_TXN_TABLE_HINTS = ("mutasi", "transaksi", "transfer", "trx", "txn", "transaction", "payment", "ledger", "aktivitas")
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


def _q(ident: str) -> str:
    """Safely double-quote an SQL identifier."""
    escaped = str(ident).replace('"', '""')
    return f'"{escaped}"'


# --- Read-only SQL guard & in-memory execution engine (DuckDB primary, SQLite fallback) ----------


def _strip_sql_comments_and_strings(sql: str) -> str:
    """Replace SQL comments and single-quoted string literals with spaces for safe keyword scanning."""
    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        # Line comment -- ...
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            while i < n and sql[i] != "\n":
                i += 1
            out.append(" ")
            continue
        # Block comment /* ... */
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            i += 2
            while i + 1 < n and not (sql[i] == "*" and sql[i + 1] == "/"):
                i += 1
            i += 2
            out.append(" ")
            continue
        # Single-quoted literal '...' (supports '' escapes)
        if ch == "'":
            i += 1
            while i < n:
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(" '' ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def validate_readonly_sql(sql: str) -> str:
    """Enforce strict SELECT/WITH read-only SQL and reject DDL/DML, multi-statements, or file reads."""
    if not isinstance(sql, str) or not sql.strip():
        raise LabDataError("Query SQL tidak boleh kosong.")
    cleaned = sql.strip()
    if len(cleaned) > 32_000:
        raise LabDataError("Query SQL terlalu panjang (maksimal 32.000 karakter).")

    # Strip optional single trailing semicolon.
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if not cleaned:
        raise LabDataError("Query SQL tidak boleh kosong.")

    scrubbed = _strip_sql_comments_and_strings(cleaned)
    if ";" in scrubbed:
        raise LabDataError("Hanya satu pernyataan SQL (SELECT / WITH) yang diizinkan; multi-statement ditolak.")

    lead = scrubbed.lstrip()
    if not re.match(r"^(SELECT|WITH)\b", lead, flags=re.IGNORECASE):
        raise LabDataError("Hanya query baca (SELECT atau WITH ... SELECT) yang diizinkan.")

    forbidden = _FORBIDDEN_SQL_TOKENS.search(scrubbed)
    if forbidden:
        raise LabDataError(
            f"Perintah SQL berbahaya/non-baca '{forbidden.group(1).upper()}' diblokir demi keamanan (hanya SELECT yang diizinkan)."
        )
    return cleaned


def _normalize_sql_result(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty or len(df.columns) == 0:
        raise LabDataError("Hasil query SQL kosong (0 baris atau 0 kolom). Periksa klausa JOIN/WHERE atau nama key.")
    if len(df) > MAX_ROWS:
        raise LabDataError(
            f"Hasil query SQL mencapai {len(df):,} baris, melebihi batas maksimal {MAX_ROWS:,} baris."
        )
    cols = [str(c) for c in df.columns]
    norm_seen: dict[str, str] = {}
    dups: list[str] = []
    for c in cols:
        cn = _name(c)
        if cn in norm_seen:
            dups.append(f"{norm_seen[cn]} / {c}")
        else:
            norm_seen[cn] = c
    if dups:
        raise LabDataError(
            f"Hasil query SQL memiliki kolom ganda: {', '.join(dups[:5])}. "
            "Gunakan alias eksplisit (`AS nama_unik`) atau hilangkan kolom duplikat di SELECT."
        )
    out = df.copy().reset_index(drop=True)
    out.columns = cols
    for c in cols:
        out[c] = out[c].astype("string").fillna("").astype(object)
    return out


def execute_sql_query(tables: dict[str, pd.DataFrame], sql: str) -> tuple[pd.DataFrame, str]:
    """Execute validated read-only SQL in-memory via DuckDB (primary) or Python sqlite3 (fallback)."""
    safe_sql = validate_readonly_sql(sql)
    if not tables:
        raise LabDataError("Tidak ada tabel sumber yang tersedia untuk dijalankan.")

    prepared_tables: dict[str, pd.DataFrame] = {}
    for tname, df in tables.items():
        copy_df = pd.DataFrame({
            str(c): df[c].astype("string").fillna("").astype(str)
            for c in df.columns
        })
        prepared_tables[str(tname)] = copy_df

    try:
        import duckdb  # type: ignore[import-not-found]
    except ImportError:
        duckdb = None

    if duckdb is not None:
        con = duckdb.connect(database=":memory:")
        try:
            for tname, df in prepared_tables.items():
                con.register(tname, df)
            # Lock down DuckDB so user SQL can never read local filesystem or HTTP endpoints.
            con.execute("SET enable_external_access = false")
            result_df = con.execute(safe_sql).fetchdf()
        except Exception as exc:
            raise LabDataError(f"Eksekusi SQL (DuckDB) gagal: {exc}") from exc
        finally:
            con.close()
        return _normalize_sql_result(result_df), "duckdb"

    # Built-in SQLite in-memory fallback with engine-level read-only authorizer.
    con = sqlite3.connect(":memory:")
    try:
        for tname, df in prepared_tables.items():
            df.to_sql(tname, con, index=False, if_exists="replace")

        def _readonly_authorizer(action_code: int, _arg1: Any, _arg2: Any, _db_name: Any, _trigger: Any) -> int:
            if action_code in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION):
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        con.set_authorizer(_readonly_authorizer)
        result_df = pd.read_sql_query(safe_sql, con)
    except Exception as exc:
        raise LabDataError(f"Eksekusi SQL (SQLite) gagal: {exc}") from exc
    finally:
        con.close()
    return _normalize_sql_result(result_df), "sqlite3"


# --- Role, UNION ALL, and JOIN key detection -----------------------------------------------------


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


def detect_table_roles(tables: dict[str, pd.DataFrame]) -> tuple[str, dict[str, str]]:
    """Identify primary transaction table(s) (supporting UNION ALL) and classify reference vs label tables."""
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
    base_cols = {_name(c) for c in tables[base_table].columns}
    base_txn_col = next((str(c) for c in tables[base_table].columns if _key_family(str(c)) == "transaction"), None)
    base_txn_vals = _sample_key_set(tables[base_table][base_txn_col]) if base_txn_col else set()

    roles: dict[str, str] = {}
    for tname, df in tables.items():
        if tname == base_table:
            roles[tname] = "transaction"
            continue
        norm_t = _name(tname)
        is_label_name = any(h in norm_t for h in _LABEL_TABLE_HINTS)
        has_cat = any(_looks_like_category_col(str(c)) for c in df.columns)

        # Detect compatible sibling event/transaction tables that should be stacked via UNION ALL!
        if has_date[tname] and has_amount[tname] and not is_label_name and not has_label[tname]:
            t_cols = {_name(c) for c in df.columns}
            jaccard = len(base_cols & t_cols) / max(len(base_cols | t_cols), 1)
            sibling_txn_col = next((str(c) for c in df.columns if _key_family(str(c)) == "transaction"), None)
            id_overlap = 0.0
            if base_txn_vals and sibling_txn_col:
                sib_vals = _sample_key_set(df[sibling_txn_col])
                denom = min(len(base_txn_vals), len(sib_vals))
                id_overlap = (len(base_txn_vals & sib_vals) / denom) if denom else 0.0
            if jaccard >= 0.45 and id_overlap < 0.20:
                roles[tname] = "transaction"
                continue

        if (has_label[tname] or is_label_name) and not (has_date[tname] and has_amount[tname]):
            roles[tname] = "label"
        elif is_label_name and has_cat:
            roles[tname] = "label"
        else:
            roles[tname] = "reference"
    return base_table, roles


def _union_aligned_columns(tables: dict[str, pd.DataFrame], union_tables: list[str]) -> list[str]:
    """Ordered union of column names across all UNION ALL tables (case-insensitive dedup)."""
    ordered: list[str] = []
    seen_norm: set[str] = set()
    for tname in union_tables:
        for col in tables[tname].columns:
            cs = str(col)
            cn = _name(cs)
            if cn not in seen_norm:
                seen_norm.add(cn)
                ordered.append(cs)
    return ordered


def _union_preview_frame(tables: dict[str, pd.DataFrame], union_tables: list[str]) -> pd.DataFrame:
    """Fast in-memory concat used during join-key inference when multiple event tables are stacked."""
    if len(union_tables) == 1:
        return tables[union_tables[0]]
    all_cols = _union_aligned_columns(tables, union_tables)
    parts: list[pd.DataFrame] = []
    for tname in union_tables:
        df = tables[tname]
        by_norm = {_name(c): str(c) for c in df.columns}
        aligned = {}
        for col in all_cols:
            src = by_norm.get(_name(col))
            aligned[col] = df[src].astype("string").fillna("") if src else pd.Series("", index=df.index, dtype="string")
        parts.append(pd.DataFrame(aligned))
    return pd.concat(parts, ignore_index=True)


def generate_join_sql(
    tables: dict[str, pd.DataFrame],
    join_plan: dict[str, Any],
    *,
    exclude_label_tables: bool = False,
    dedup_right_steps: set[int] | None = None,
) -> str:
    """Generate clean, transparent, read-only ANSI SQL (DuckDB & SQLite compatible) for UNION ALL + JOINs."""
    base_table = str(join_plan.get("base_table") or "")
    union_tables = [str(t) for t in (join_plan.get("union_tables") or []) if str(t) in tables]
    if base_table and base_table in tables and base_table not in union_tables:
        union_tables = [base_table, *union_tables]
    if not union_tables:
        if base_table in tables:
            union_tables = [base_table]
        else:
            raise LabDataError(f"Tabel utama '{base_table}' tidak ditemukan.")

    steps_all = list(join_plan.get("steps") or [])
    steps = [
        (idx, st) for idx, st in enumerate(steps_all)
        if not (exclude_label_tables and bool(st.get("is_label_table", False)))
        and str(st.get("right_table") or "") in tables
    ]

    ctes: list[str] = []
    if len(union_tables) > 1:
        aligned_cols = _union_aligned_columns(tables, union_tables)
        branches: list[str] = []
        for tname in union_tables:
            by_norm = {_name(c): str(c) for c in tables[tname].columns}
            proj = []
            for col in aligned_cols:
                src = by_norm.get(_name(col))
                if src:
                    proj.append(_q(src) if src == col else f"{_q(src)} AS {_q(col)}")
                else:
                    proj.append(f"'' AS {_q(col)}")
            branches.append(f"  SELECT\n    {', '.join(proj)}\n  FROM {_q(tname)}")
        ctes.append(f"{UNION_CTE_NAME} AS (\n" + "\n  UNION ALL\n".join(branches) + "\n)")
        base_from = f"{UNION_CTE_NAME} AS b"
        base_cols = aligned_cols
    else:
        base_from = f"{_q(union_tables[0])} AS b"
        base_cols = [str(c) for c in tables[union_tables[0]].columns]

    existing_norm: set[str] = {_name(c) for c in base_cols}
    table_alias: dict[str, str] = {t: "b" for t in union_tables}
    table_alias[UNION_CTE_NAME] = "b"
    # Track renamed columns per table so chained joins reference exact column name.
    col_alias_map: dict[tuple[str, str], str] = {}

    select_parts: list[str] = ["  b.*"]
    join_clauses: list[str] = []
    dedup_set = dedup_right_steps or set()

    for step_num, (orig_idx, st) in enumerate(steps, start=1):
        lt = str(st.get("left_table") or base_table)
        rt = str(st.get("right_table") or "")
        lk = str(st.get("left_key") or "")
        rk = str(st.get("right_key") or "")
        jt = str(st.get("join_type") or "left").upper()
        if jt not in {"LEFT", "INNER"}:
            jt = "LEFT"

        l_alias = table_alias.get(lt, "b")
        r_alias = f"j{step_num}"
        resolved_lk = col_alias_map.get((lt, lk), lk)

        rdf = tables[rt]
        for col in rdf.columns:
            col_s = str(col)
            if col_s == rk:
                continue
            col_norm = _name(col_s)
            if col_norm in existing_norm:
                candidate = f"{rt}__{col_s}"
                suffix = 2
                while _name(candidate) in existing_norm:
                    candidate = f"{rt}__{col_s}_{suffix}"
                    suffix += 1
                select_parts.append(f"  {r_alias}.{_q(col_s)} AS {_q(candidate)}")
                col_alias_map[(rt, col_s)] = candidate
                existing_norm.add(_name(candidate))
            else:
                select_parts.append(f"  {r_alias}.{_q(col_s)}")
                existing_norm.add(col_norm)

        if orig_idx in dedup_set:
            dedup_cte = f"dedup_{r_alias}"
            ctes.append(
                f"{dedup_cte} AS (\n"
                f"  SELECT *, ROW_NUMBER() OVER (PARTITION BY TRIM(CAST({_q(rk)} AS VARCHAR)) ORDER BY 1) AS __fcip_rn\n"
                f"  FROM {_q(rt)}\n"
                f"  WHERE TRIM(CAST({_q(rk)} AS VARCHAR)) <> ''\n"
                f")"
            )
            join_clauses.append(
                f"{jt} JOIN {dedup_cte} AS {r_alias}\n"
                f"  ON TRIM(CAST({l_alias}.{_q(resolved_lk)} AS VARCHAR)) = TRIM(CAST({r_alias}.{_q(rk)} AS VARCHAR))\n"
                f"  AND TRIM(CAST({l_alias}.{_q(resolved_lk)} AS VARCHAR)) <> ''\n"
                f"  AND {r_alias}.__fcip_rn = 1"
            )
        else:
            join_clauses.append(
                f"{jt} JOIN {_q(rt)} AS {r_alias}\n"
                f"  ON TRIM(CAST({l_alias}.{_q(resolved_lk)} AS VARCHAR)) = TRIM(CAST({r_alias}.{_q(rk)} AS VARCHAR))\n"
                f"  AND TRIM(CAST({l_alias}.{_q(resolved_lk)} AS VARCHAR)) <> ''"
            )
        table_alias[rt] = r_alias

    prefix = f"WITH {', '.join(ctes)}\n" if ctes else ""
    joins_sql = ("\n" + "\n".join(join_clauses)) if join_clauses else ""
    return f"{prefix}SELECT\n" + ",\n".join(select_parts) + f"\nFROM {base_from}{joins_sql}"


def derive_inference_sql(
    join_sql: str,
    label_tables: list[str],
    *,
    fallback_sql: str | None = None,
) -> str:
    """Adapt custom training SQL for inference by stripping joins & projections from label tables."""
    clean = validate_readonly_sql(join_sql)
    if not label_tables:
        return clean

    adapted = clean
    removed_aliases: list[str] = []
    for ltable in label_tables:
        if not ltable:
            continue
        # Match LEFT/INNER JOIN "kasus_fraud" [AS] j2 ON ... (stopping before next JOIN/WHERE/GROUP/ORDER/LIMIT/end).
        pattern = re.compile(
            rf"(?:\n|\s)+(?:LEFT|INNER|RIGHT|FULL)?\s*(?:OUTER\s+)?JOIN\s+"
            rf"(?:dedup_\w+|\"?{re.escape(ltable)}\"?)\s+(?:AS\s+)?(\w+)\s+ON\b.*?"
            rf"(?=(?:\n|\s)+(?:LEFT|INNER|RIGHT|FULL|WHERE|GROUP\s+BY|ORDER\s+BY|LIMIT)\b|\Z)",
            re.IGNORECASE | re.DOTALL,
        )
        # Only strip when the table name literally appears in the JOIN target (avoid stripping non-label dedup CTEs).
        exact_pattern = re.compile(
            rf"(?:\n|\s)+(?:LEFT|INNER|RIGHT|FULL)?\s*(?:OUTER\s+)?JOIN\s+"
            rf"\"?{re.escape(ltable)}\"?\s+(?:AS\s+)?(\w+)\s+ON\b.*?"
            rf"(?=(?:\n|\s)+(?:LEFT|INNER|RIGHT|FULL|WHERE|GROUP\s+BY|ORDER\s+BY|LIMIT)\b|\Z)",
            re.IGNORECASE | re.DOTALL,
        )
        for match in exact_pattern.finditer(adapted):
            removed_aliases.append(match.group(1))
        adapted = exact_pattern.sub("", adapted)
        _ = pattern  # keep lint clean

    for alias in removed_aliases:
        # Remove `alias."col" [AS "alias_col"]` lines from SELECT clause.
        adapted = re.sub(
            rf",?\s*\b{re.escape(alias)}\.(?:\"[^\"]+\"|\w+)(?:\s+AS\s+(?:\"[^\"]+\"|\w+))?\s*,?",
            lambda m: "," if (m.group(0).lstrip().startswith(",") and m.group(0).rstrip().endswith(",")) else "",
            adapted,
            flags=re.IGNORECASE,
        )
        # Clean stray comma right before FROM or after SELECT.
        adapted = re.sub(r",\s*(\n\s*FROM\b)", r"\1", adapted, flags=re.IGNORECASE)
        adapted = re.sub(r"(SELECT\s*\n?\s*),", r"\1", adapted, flags=re.IGNORECASE)

    # Verify adapted SQL still references no label tables and is syntactically valid read-only SQL.
    lower_adapted = adapted.lower()
    still_has_label = any(re.search(rf"\b{re.escape(lt.lower())}\b", lower_adapted) for lt in label_tables)
    try:
        validated = validate_readonly_sql(adapted)
    except LabDataError:
        return fallback_sql or clean
    if still_has_label and fallback_sql:
        return fallback_sql
    return validated


def infer_join_plan(
    tables: dict[str, pd.DataFrame],
    *,
    preferred_base: str | None = None,
    preferred_union_tables: list[str] | None = None,
) -> dict[str, Any]:
    """Deterministically infer UNION ALL event tables + sequential JOIN steps + clean SQL."""
    if len(tables) < 2:
        only = next(iter(tables)) if tables else ""
        sql = f"SELECT * FROM {_q(only)}" if only else ""
        return {
            "base_table": only,
            "union_tables": [only] if only else [],
            "steps": [],
            "unjoined_tables": [],
            "source": "heuristic",
            "warnings": [],
            "join_sql": sql,
            "inference_sql": sql,
            "revision": 1,
        }

    detected_base, roles = detect_table_roles(tables)
    base_table = preferred_base if preferred_base in tables else detected_base

    if preferred_union_tables is not None:
        union_tables = [t for t in preferred_union_tables if t in tables]
        if base_table not in union_tables:
            union_tables = [base_table, *union_tables]
    else:
        union_tables = [base_table] + sorted(
            [t for t, r in roles.items() if r == "transaction" and t != base_table],
            key=lambda t: (-len(tables[t]), t),
        )

    union_set = set(union_tables)
    combined_base_df = _union_preview_frame(tables, union_tables)
    base_ref_name = UNION_CTE_NAME if len(union_tables) > 1 else base_table

    remaining = [t for t in tables if t not in union_set]
    remaining.sort(key=lambda t: (1 if roles.get(t) == "label" else 0, -len(tables[t]), t))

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

    _register_table_cols(base_ref_name, combined_base_df)

    steps: list[dict[str, Any]] = []
    unjoined: list[str] = []
    warnings: list[str] = []

    pending = list(remaining)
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
                    if nsim == 0.0 and (overlap_ratio < 0.50 or runiq < 0.85):
                        continue
                    score = overlap_ratio * 0.50 + nsim * 0.35 + min(runiq, 1.0) * 0.15
                    if score < 0.30:
                        continue
                    tie_bonus = 0.02 if ltname == base_ref_name else 0.0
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
                    "atur rencana join atau edit query SQL secara manual bila perlu."
                )
            break

        _, chosen_table, step = best_choice
        steps.append(step)
        pending.remove(chosen_table)
        _register_table_cols(chosen_table, tables[chosen_table])

    plan: dict[str, Any] = {
        "base_table": base_table,
        "union_tables": union_tables,
        "steps": steps,
        "unjoined_tables": unjoined,
        "source": "heuristic",
        "warnings": warnings,
        "revision": 1,
    }
    plan["join_sql"] = generate_join_sql(tables, plan, exclude_label_tables=False)
    plan["inference_sql"] = generate_join_sql(tables, plan, exclude_label_tables=True)
    return plan


@dataclass
class JoinExecutionResult:
    frame: pd.DataFrame
    plan: dict[str, Any]
    report: dict[str, Any] = field(default_factory=dict)
    join_sql: str = ""
    inference_sql: str = ""
    sql_engine: str = "duckdb"


def _match_monitoring_tables(
    uploaded_tables: dict[str, pd.DataFrame],
    join_plan: dict[str, Any],
    source_files_meta: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Map uploaded monitoring table names onto the training plan's canonical table names."""
    expected_tables: list[str] = []
    for t in (join_plan.get("union_tables") or []):
        ts = str(t)
        if ts and ts not in expected_tables:
            expected_tables.append(ts)
    if join_plan.get("base_table") and str(join_plan["base_table"]) not in expected_tables:
        expected_tables.insert(0, str(join_plan["base_table"]))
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
    alias_map: dict[str, str] = {}
    remaining_uploaded = dict(uploaded_tables)

    # Pass 1: exact normalized match.
    for exp in expected_tables:
        if exp in remaining_uploaded:
            matched[exp] = remaining_uploaded.pop(exp)
            alias_map[exp] = exp

    # Pass 2: stem/prefix containment (e.g. mutasi_transaksi_baru <-> mutasi_transaksi).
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

    # Preserve any extra unmatched uploaded tables under their own names (useful for custom SQL).
    for up_name, up_df in remaining_uploaded.items():
        if up_name not in matched:
            matched[up_name] = up_df
            alias_map[up_name] = up_name

    return matched, alias_map


def execute_join_plan(
    tables: dict[str, pd.DataFrame],
    join_plan: dict[str, Any],
    *,
    for_monitoring: bool = False,
    mapping: dict[str, Any] | None = None,
    source_files_meta: list[dict[str, Any]] | None = None,
    custom_sql: str | None = None,
    custom_inference_sql: str | None = None,
) -> JoinExecutionResult:
    """Execute UNION ALL + JOIN plan (or validated custom SQL) via DuckDB/SQLite in-memory engine."""
    if not tables:
        raise LabDataError("Tidak ada tabel yang dapat digabungkan.")

    base_table = str(join_plan.get("base_table") or "")
    raw_union = [str(t) for t in (join_plan.get("union_tables") or []) if str(t)]
    if base_table and base_table not in raw_union:
        raw_union = [base_table, *raw_union]
    steps_in = list(join_plan.get("steps") or [])

    alias_map: dict[str, str] = {}
    effective_tables = tables
    if for_monitoring and (base_table not in tables or len(tables) > 1 or any(t not in tables for t in raw_union)):
        effective_tables, alias_map = _match_monitoring_tables(tables, join_plan, source_files_meta)

    # Custom SQL execution path (edited by analyst in SQL Query Builder, OR replaying inference_sql in monitoring).
    if custom_sql is not None:
        sql_to_run = validate_readonly_sql(custom_sql)
        result_df, engine_name = execute_sql_query(effective_tables, sql_to_run)
        label_tables = [str(s.get("right_table")) for s in steps_in if s.get("is_label_table") and s.get("right_table")]
        if not label_tables and source_files_meta:
            label_tables = [str(m["table_name"]) for m in source_files_meta if m.get("role_guess") == "label"]

        if for_monitoring:
            inf_sql = sql_to_run
            train_sql = str(join_plan.get("join_sql") or sql_to_run)
        else:
            train_sql = sql_to_run
            if custom_inference_sql and custom_inference_sql.strip():
                inf_sql = validate_readonly_sql(custom_inference_sql)
            else:
                fallback_inf = None
                if base_table in effective_tables:
                    try:
                        fallback_inf = generate_join_sql(effective_tables, join_plan, exclude_label_tables=True)
                    except LabDataError:
                        fallback_inf = None
                inf_sql = derive_inference_sql(train_sql, label_tables, fallback_sql=fallback_inf)

        warnings: list[str] = []
        base_rows = sum(len(effective_tables[t]) for t in raw_union if t in effective_tables) or max(
            (len(df) for df in effective_tables.values()), default=0
        )
        if base_rows > 0 and len(result_df) > max(int(base_rows * ROW_EXPLOSION_FACTOR), base_rows + 50):
            warnings.append(
                f"Hasil query SQL menghasilkan {len(result_df):,} baris dari {base_rows:,} baris tabel utama "
                "(>1,5×); periksa apakah ada join many-to-many yang menggandakan baris."
            )

        updated_plan = {
            **join_plan,
            "base_table": base_table or (next(iter(effective_tables)) if effective_tables else ""),
            "union_tables": raw_union,
            "source": join_plan.get("source") or "manual_sql",
            "warnings": warnings,
            "result_rows": int(len(result_df)),
            "result_columns": int(len(result_df.columns)),
            "sql_engine": engine_name,
            "custom_sql_mode": True,
            "join_sql": train_sql,
            "inference_sql": inf_sql,
            "revision": int(join_plan.get("revision") or 1),
        }
        skipped_steps = [
            {"right_table": lt, "reason": f"Tabel label '{lt}' dilewati otomatis oleh inference_sql saat monitoring."}
            for lt in label_tables
            if for_monitoring
        ]
        report = {
            "applied": True,
            "base_table": updated_plan["base_table"],
            "union_tables": raw_union,
            "tables_joined": list(effective_tables.keys()),
            "skipped_steps": skipped_steps,
            "table_matches": alias_map,
            "result_rows": int(len(result_df)),
            "result_columns": int(len(result_df.columns)),
            "warnings": warnings,
            "steps": join_plan.get("steps") or [],
            "sql_engine": engine_name,
            "join_sql": train_sql,
            "inference_sql": inf_sql,
        }
        return JoinExecutionResult(
            frame=result_df,
            plan=updated_plan,
            report=report,
            join_sql=train_sql,
            inference_sql=inf_sql,
            sql_engine=engine_name,
        )

    # Structured plan path: validate union tables + join steps + cardinality/explosion, generate ANSI SQL, execute in DuckDB/SQLite!
    present_union = [t for t in raw_union if t in effective_tables]
    if not present_union:
        if for_monitoring:
            raise LabDataError(
                f"Tabel utama '{base_table}' tidak ditemukan pada file monitoring yang diunggah. "
                "Unggah tabel fitur yang sesuai struktur pelatihan (tanpa tabel label)."
            )
        raise LabDataError(f"Tabel utama '{base_table}' tidak ditemukan pada file yang diunggah.")

    if for_monitoring and len(present_union) < len(raw_union):
        missing_union = [t for t in raw_union if t not in effective_tables]
        # Allow monitoring with a subset of UNION ALL event tables (e.g. only transactions this day)
        # while clearly noting which event table was absent!
        pass
    else:
        missing_union = []

    mapped_feature_cols: set[str] = set()
    if isinstance(mapping, dict):
        mapped_feature_cols = {str(v) for v in (mapping.get("fields") or {}).values() if v}

    base_preview = _union_preview_frame(effective_tables, present_union)
    rows_base = int(len(base_preview))
    existing_norm: set[str] = {_name(c) for c in base_preview.columns}

    step_reports: list[dict[str, Any]] = []
    skipped_steps: list[dict[str, Any]] = []
    warnings: list[str] = []
    if missing_union:
        warnings.append(
            f"Tabel event {', '.join(missing_union)} tidak diunggah pada batch monitoring ini; "
            f"melanjutkan dengan {', '.join(present_union)}."
        )

    joined_tables: list[str] = list(present_union)
    dedup_right_steps: set[int] = set()
    active_steps_for_sql: list[dict[str, Any]] = []
    # Track running preview frame for accurate per-step cardinality & match-rate diagnostics.
    running_cols_frame = base_preview.copy()

    for idx, raw_step in enumerate(steps_in):
        right_table = str(raw_step.get("right_table") or "")
        left_table = str(raw_step.get("left_table") or (UNION_CTE_NAME if len(present_union) > 1 else present_union[0]))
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

        if right_table in joined_tables:
            raise LabDataError(f"Tabel '{right_table}' tidak boleh digabungkan lebih dari sekali.")

        resolved_left_key = left_key
        if resolved_left_key not in running_cols_frame.columns:
            prefixed = f"{left_table}__{left_key}"
            if prefixed in running_cols_frame.columns:
                resolved_left_key = prefixed
            else:
                raise LabDataError(
                    f"Kolom join kiri '{left_key}' tidak ditemukan saat menggabungkan '{right_table}'."
                )

        rdf = effective_tables[right_table]
        if right_key not in rdf.columns:
            raise LabDataError(f"Kolom join kanan '{right_key}' tidak ditemukan pada tabel '{right_table}'.")

        rows_before = int(len(running_cols_frame))
        lkey_series = running_cols_frame[resolved_left_key].astype("string").fillna("").str.strip()
        rkey_series = rdf[right_key].astype("string").fillna("").str.strip()
        l_non_empty = lkey_series[lkey_series.ne("")]
        r_non_empty = rkey_series[rkey_series.ne("")]
        l_uniq_ratio = float(l_non_empty.nunique() / len(l_non_empty)) if len(l_non_empty) else 0.0
        r_uniq_ratio = float(r_non_empty.nunique() / len(r_non_empty)) if len(r_non_empty) else 0.0
        cardinality = _cardinality_label(l_uniq_ratio, r_uniq_ratio)

        r_counts = r_non_empty.value_counts()
        l_counts = l_non_empty.value_counts()
        right_dups = int(r_non_empty.duplicated().sum())
        if join_type == "left":
            matched_est = int((l_counts.reindex(r_counts.index, fill_value=0) * r_counts).sum())
            unmatched_left = int(rows_before - l_counts.reindex(r_counts.index, fill_value=0).sum())
            estimated_rows = matched_est + max(unmatched_left, 0)
        else:
            estimated_rows = int((l_counts.reindex(r_counts.index, fill_value=0) * r_counts).sum())

        step_warning: str | None = None
        explosion_prevented = False
        right_dups_removed = 0
        sql_step_idx = len(active_steps_for_sql)

        if right_dups > 0:
            explosion_limit = max(int(rows_before * ROW_EXPLOSION_FACTOR), rows_before + 50)
            if estimated_rows > explosion_limit or estimated_rows > MAX_ROWS:
                dedup_right_steps.add(sql_step_idx)
                explosion_prevented = True
                right_dups_removed = right_dups
                step_warning = (
                    f"Risiko ledakan baris ({cardinality.replace('_', '-')}, estimasi {estimated_rows:,} baris dari "
                    f"{rows_before:,}) pada '{right_table}.{right_key}': {right_dups_removed:,} kunci ganda sisi kanan "
                    "dideduplikasi otomatis lewat CTE SQL (ROW_NUMBER = 1) agar baris transaksi tidak meledak."
                )
            else:
                step_warning = (
                    f"Kunci kanan '{right_table}.{right_key}' memiliki {right_dups:,} nilai ganda "
                    f"(kardinalitas {cardinality.replace('_', '-')}); periksa hasil jumlah baris setelah join."
                )

        matched_keys = set(r_non_empty.unique().tolist())
        matched_rows = int(lkey_series.isin(matched_keys).sum())
        match_rate = round(matched_rows / rows_before, 4) if rows_before else 0.0
        rows_after_est = rows_before if (join_type == "left" and (right_dups == 0 or explosion_prevented)) else (
            matched_rows if (join_type == "inner" and (right_dups == 0 or explosion_prevented)) else estimated_rows
        )

        # Compute added/renamed columns mirror matching generate_join_sql.
        added_cols: list[str] = []
        renamed_cols: dict[str, str] = {}
        for col in rdf.columns:
            col_s = str(col)
            if col_s == right_key:
                continue
            col_norm = _name(col_s)
            if col_norm in existing_norm:
                candidate = f"{right_table}__{col_s}"
                suffix = 2
                while _name(candidate) in existing_norm:
                    candidate = f"{right_table}__{col_s}_{suffix}"
                    suffix += 1
                renamed_cols[col_s] = candidate
                added_cols.append(candidate)
                existing_norm.add(_name(candidate))
            else:
                added_cols.append(col_s)
                existing_norm.add(col_norm)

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

        step_dict = {
            "left_table": left_table,
            "right_table": right_table,
            "left_key": left_key,
            "right_key": right_key,
            "join_type": join_type,
            "is_label_table": is_label_table,
            "estimated_cardinality": cardinality,
            "rows_before": rows_before,
            "rows_after": rows_after_est,
            "matched_rows": matched_rows,
            "match_rate": match_rate,
            "added_columns": added_cols,
            "renamed_columns": renamed_cols,
            "explosion_prevented": explosion_prevented,
            "right_duplicates_removed": right_dups_removed,
            "warning": step_warning,
            "reason": raw_step.get("reason"),
        }
        step_reports.append(step_dict)
        active_steps_for_sql.append(step_dict)
        joined_tables.append(right_table)
        # Add stub columns to running_cols_frame so chained step left-key lookups succeed.
        for ac in added_cols:
            if ac not in running_cols_frame.columns:
                running_cols_frame[ac] = ""

    plan_for_sql = {
        "base_table": present_union[0],
        "union_tables": present_union,
        "steps": active_steps_for_sql,
    }
    sql_to_run = generate_join_sql(
        effective_tables,
        plan_for_sql,
        exclude_label_tables=for_monitoring,
        dedup_right_steps=dedup_right_steps,
    )
    merged_df, engine_name = execute_sql_query(effective_tables, sql_to_run)

    if for_monitoring:
        inference_sql = sql_to_run
        join_sql = str(join_plan.get("join_sql") or sql_to_run)
    else:
        join_sql = sql_to_run
        inference_sql = generate_join_sql(
            effective_tables,
            plan_for_sql,
            exclude_label_tables=True,
            dedup_right_steps=dedup_right_steps,
        )

    # Record actual final row count on last executed step.
    if step_reports:
        step_reports[-1]["rows_after"] = int(len(merged_df))

    unjoined_tables = [t for t in effective_tables if t not in joined_tables]
    updated_plan = {
        "base_table": present_union[0],
        "union_tables": present_union,
        "steps": step_reports,
        "unjoined_tables": unjoined_tables,
        "source": join_plan.get("source") or "heuristic",
        "warnings": warnings,
        "result_rows": int(len(merged_df)),
        "result_columns": int(len(merged_df.columns)),
        "sql_engine": engine_name,
        "custom_sql_mode": False,
        "join_sql": join_sql,
        "inference_sql": inference_sql,
        "revision": int(join_plan.get("revision") or 1),
    }
    report = {
        "applied": bool(step_reports or len(present_union) > 1),
        "base_table": present_union[0],
        "union_tables": present_union,
        "tables_joined": joined_tables,
        "skipped_steps": skipped_steps,
        "table_matches": alias_map,
        "result_rows": int(len(merged_df)),
        "result_columns": int(len(merged_df.columns)),
        "base_rows": rows_base,
        "warnings": warnings,
        "steps": step_reports,
        "sql_engine": engine_name,
        "join_sql": join_sql,
        "inference_sql": inference_sql,
    }
    return JoinExecutionResult(
        frame=merged_df,
        plan=updated_plan,
        report=report,
        join_sql=join_sql,
        inference_sql=inference_sql,
        sql_engine=engine_name,
    )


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
