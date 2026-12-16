"""Fase 5 tests: DuckDB/SQLite in-memory SQL engine (UNION ALL + JOIN), read-only SQL guard,
LLM Auto-Suggest + heuristic fallback, SQL Query Builder edit, and 4-table label-free monitoring.
"""

from __future__ import annotations

import builtins
import io
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.ml.lab.features import FEATURE_GROUPS
from app.ml.lab.llm_assist import (
    MAX_LLM_SAMPLE_ROWS,
    LabLlmClient,
    build_llm_metadata_payload,
    heuristic_suggest_mapping,
    suggest_pipeline_with_llm,
)
from app.ml.lab.mapping import LabDataError, map_for_monitoring
from app.ml.lab.multitable import (
    execute_join_plan,
    execute_sql_query,
    infer_join_plan,
    parse_uploaded_tables,
    validate_readonly_sql,
)
from app.models.audit_log import AuditLog
from app.models.enums import UserRole
from app.models.lab import LabDataset
from app.models.ml import MlScore, ModelVersion


def _make_4table_banking_csvs(
    txn_rows: int = 800,
    trf_rows: int = 600,
    seed: int = 2026,
    *,
    start_iso: str = "2026-01-05T08:00:00Z",
    txn_prefix: str = "TRX",
    trf_prefix: str = "TRF",
    with_defects: bool = False,
) -> dict[str, bytes]:
    """Generate 4 realistic Indonesian banking CSVs (master_rekening, mutasi_transaksi, mutasi_transfer, kasus_fraud)."""
    rng = np.random.default_rng(seed)
    accounts = [f"REK-{i:04d}" for i in range(1, 31)]
    cities = ["Jakarta", "Surabaya", "Bandung", "Medan", "Semarang"]
    countries = ["ID", "SG", "MY"]

    master_df = pd.DataFrame([
        {
            "nomor_rekening": acct,
            "kota_domisili": cities[idx % len(cities)],
            "negara_tujuan": countries[idx % len(countries)],
            "saldo_akhir": f"{float(rng.uniform(5_000_000, 120_000_000)):.2f}",
            "segmen_nasabah": "PRIORITAS" if idx < 6 else "REGULER",
            "catatan": f"Nasabah {idx + 1}",  # Intentional collision with event tables
        }
        for idx, acct in enumerate(accounts)
    ])

    start = pd.Timestamp(start_iso)
    suspicious = {"REK-0001", "REK-0002", "REK-0003", "REK-0004"}
    kasus_rows = []

    txn_offsets = np.sort(rng.integers(0, 70 * 24 * 60, size=txn_rows))
    txn_rows_list = []
    for i in range(txn_rows):
        acct = accounts[int(rng.integers(0, len(accounts)))]
        is_fraud = (acct in suspicious) and (i % 2 == 0)
        trx_id = f"{txn_prefix}-{i + 1:06d}"
        txn_rows_list.append({
            "id_mutasi": trx_id,
            "no_rek": acct,
            "tgl_trx": (start + pd.Timedelta(minutes=int(txn_offsets[i]))).isoformat(),
            "nominal_idr": f"{float(rng.uniform(10_000_000, 35_000_000) if is_fraud else rng.uniform(50_000, 1_200_000)):.2f}",
            "tipe_mutasi": "DB",
            "saluran": str(rng.choice(["QRIS", "EDC", "MOBILE"])),
            "id_merchant": f"MRC-{int(rng.integers(1, 40 if is_fraud else 12)):03d}",
            "id_perangkat": f"HP-{int(rng.integers(1, 8 if is_fraud else 2)):02d}",
            "alamat_ip": f"198.51.100.{int(rng.integers(1, 250))}",
            "percobaan_login": str(int(rng.integers(3, 8) if is_fraud else rng.integers(1, 3))),
            "durasi_detik": str(int(rng.integers(5, 25) if is_fraud else rng.integers(25, 160))),
            "catatan": "belanja",
        })
        kasus_rows.append({
            "ref_trx": trx_id,
            "status_fraud": "YA" if is_fraud else "TIDAK",
            "modus_kasus": ("ATO" if i % 4 == 0 else "P04") if is_fraud else "",
        })

    trf_offsets = np.sort(rng.integers(0, 70 * 24 * 60, size=trf_rows))
    trf_rows_list = []
    for i in range(trf_rows):
        acct = accounts[int(rng.integers(0, len(accounts)))]
        is_fraud = (acct in suspicious) and (i % 2 == 0)
        trf_id = f"{trf_prefix}-{i + 1:06d}"
        trf_rows_list.append({
            "id_mutasi": trf_id,
            "no_rek": acct,
            "tgl_trx": (start + pd.Timedelta(minutes=int(trf_offsets[i]))).isoformat(),
            "nominal_idr": f"{float(rng.uniform(14_000_000, 48_000_000) if is_fraud else rng.uniform(100_000, 2_000_000)):.2f}",
            "tipe_mutasi": "DB" if (is_fraud or i % 3 != 0) else "CR",
            "saluran": str(rng.choice(["IBANKING", "MOBILE", "ATM"])),
            "rek_tujuan": f"TUJ-{int(rng.integers(1, 45 if is_fraud else 10)):03d}",
            "id_perangkat": f"HP-{int(rng.integers(1, 8 if is_fraud else 2)):02d}",
            "alamat_ip": f"198.51.100.{int(rng.integers(1, 250))}",
            "percobaan_login": str(int(rng.integers(3, 8) if is_fraud else rng.integers(1, 3))),
            "durasi_detik": str(int(rng.integers(5, 30) if is_fraud else rng.integers(30, 180))),
            "catatan": "transfer",
        })
        kasus_rows.append({
            "ref_trx": trf_id,
            "status_fraud": "YA" if is_fraud else "TIDAK",
            "modus_kasus": ("ATO" if i % 4 == 0 else "P04") if is_fraud else "",
        })

    txn_df = pd.DataFrame(txn_rows_list)
    trf_df = pd.DataFrame(trf_rows_list)
    kasus_df = pd.DataFrame(kasus_rows)

    if with_defects:
        txn_df.loc[txn_df.index[10:20], "saluran"] = ""
        trf_df.loc[trf_df.index[10:20], "percobaan_login"] = ""
        txn_df = pd.concat([txn_df, txn_df.iloc[[25, 26]]], ignore_index=True)

    def _to_csv_bytes(df: pd.DataFrame) -> bytes:
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        return buf.getvalue().encode("utf-8")

    return {
        "master_rekening.csv": _to_csv_bytes(master_df),
        "mutasi_transaksi.csv": _to_csv_bytes(txn_df),
        "mutasi_transfer.csv": _to_csv_bytes(trf_df),
        "kasus_fraud.csv": _to_csv_bytes(kasus_df),
    }


def test_readonly_sql_guard_blocks_dangerous_ddl_dml_and_external_reads() -> None:
    for dangerous in (
        "DROP TABLE mutasi_transaksi",
        "DELETE FROM mutasi_transaksi",
        "INSERT INTO mutasi_transaksi VALUES ('1')",
        "UPDATE mutasi_transaksi SET nominal_idr = '0'",
        "CREATE TABLE hacked AS SELECT * FROM mutasi_transaksi",
        "ATTACH '/tmp/evil.db' AS evil",
        "COPY (SELECT * FROM mutasi_transaksi) TO '/tmp/leak.csv'",
        "SELECT * FROM read_csv_auto('/etc/passwd')",
        "PRAGMA table_info('mutasi_transaksi')",
        "SELECT * FROM mutasi_transaksi; DROP TABLE mutasi_transaksi",
    ):
        with pytest.raises(LabDataError):
            validate_readonly_sql(dangerous)

    # Valid read-only CTE with UNION ALL + LEFT JOIN + string literal containing 'UPDATE' passes cleanly!
    valid = validate_readonly_sql(
        "WITH u AS (SELECT 'UPDATE_TAG' AS tag, * FROM \"a\" UNION ALL SELECT 'OK' AS tag, * FROM \"b\") "
        "SELECT * FROM u;"
    )
    assert valid.startswith("WITH u AS")
    assert not valid.endswith(";")


def test_4table_union_all_and_left_join_runs_in_duckdb_and_sqlite_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_files = _make_4table_banking_csvs(180, 120, seed=101, with_defects=False)
    tables, meta, _ = parse_uploaded_tables(list(raw_files.items()))
    roles = {m["table_name"]: m["role_guess"] for m in meta}
    assert roles["mutasi_transaksi"] == "transaction"
    assert roles["mutasi_transfer"] == "transaction"
    assert roles["master_rekening"] == "reference"
    assert roles["kasus_fraud"] == "label"

    plan = infer_join_plan(tables)
    assert set(plan["union_tables"]) == {"mutasi_transaksi", "mutasi_transfer"}
    assert "UNION ALL" in plan["join_sql"]
    assert "LEFT JOIN" in plan["join_sql"]
    assert "kasus_fraud" in plan["join_sql"]
    assert "kasus_fraud" not in plan["inference_sql"]

    executed = execute_join_plan(tables, plan, for_monitoring=False)
    assert executed.sql_engine == "duckdb"
    assert len(executed.frame) == 300  # 180 + 120 stacked via UNION ALL!
    assert "id_merchant" in executed.frame.columns
    assert "rek_tujuan" in executed.frame.columns
    assert "kota_domisili" in executed.frame.columns
    assert "status_fraud" in executed.frame.columns
    assert "master_rekening__catatan" in executed.frame.columns

    # Verify the exact same generated SQL ALSO executes identically on Python built-in sqlite3 fallback!
    real_import = builtins.__import__

    def _no_duckdb(name, *args, **kwargs):
        if name == "duckdb":
            raise ImportError("simulated missing duckdb")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _no_duckdb)
    sqlite_df, fallback_engine = execute_sql_query(tables, executed.join_sql)
    assert fallback_engine == "sqlite3"
    assert len(sqlite_df) == 300
    assert list(sqlite_df.columns) == list(executed.frame.columns)
    monkeypatch.undo()

    # Heuristic Indonesian banking mapper recognizes all joined fields cleanly.
    suggested, _ = heuristic_suggest_mapping(executed.frame)
    assert suggested["fields"]["transaction_ref"] == "id_mutasi"
    assert suggested["fields"]["account_number"] == "no_rek"
    assert suggested["fields"]["transaction_date"] == "tgl_trx"
    assert suggested["fields"]["amount"] == "nominal_idr"
    assert suggested["fields"]["merchant_ref"] == "id_merchant"
    assert suggested["fields"]["counterparty_ref"] == "rek_tujuan"
    assert suggested["fields"]["location"] == "kota_domisili"
    assert suggested["label_column"] == "status_fraud"
    assert suggested["positive_values"] == ["YA"]
    assert suggested["negative_values"] == ["TIDAK"]

    # Monitoring replay with 3 renamed files (NO kasus_fraud) runs inference_sql cleanly!
    fresh = _make_4table_banking_csvs(80, 60, seed=202, start_iso="2026-04-01T08:00:00Z", txn_prefix="NT", trf_prefix="NF")
    mon_tables, _, _ = parse_uploaded_tables([
        ("mutasi_transaksi_baru.csv", fresh["mutasi_transaksi.csv"]),
        ("mutasi_transfer_baru.csv", fresh["mutasi_transfer.csv"]),
        ("master_rekening_baru.csv", fresh["master_rekening.csv"]),
    ])
    mapping = {
        "fields": suggested["fields"],
        "label_column": suggested["label_column"],
        "positive_values": suggested["positive_values"],
        "negative_values": suggested["negative_values"],
        "category_column": suggested["category_column"],
        "date_format": suggested["date_format"],
        "default_currency": "IDR",
    }
    monitored = map_for_monitoring(
        mon_tables,
        mapping,
        join_plan=executed.plan,
        source_files_meta=meta,
        inference_sql=executed.inference_sql,
    )
    assert monitored.report["accepted"] == 140
    assert monitored.report["quarantined"] == 0
    assert monitored.report["join"]["applied"] is True
    assert monitored.report["join"]["sql_engine"] == "duckdb"
    assert "status_fraud" not in monitored.cleaned_raw.columns


def test_multitable_sql_prevents_many_to_many_row_explosion() -> None:
    left_df = pd.DataFrame({
        "id_mutasi": [f"T-{i}" for i in range(100)],
        "no_rek": [f"REK-{i % 5}" for i in range(100)],
        "nominal_idr": ["100000"] * 100,
    })
    right_df = pd.DataFrame({
        "nomor_rekening": [f"REK-{i % 5}" for i in range(50)],
        "kota_domisili": [f"Kota-{i}" for i in range(50)],
    })
    plan = {
        "base_table": "mutasi",
        "union_tables": ["mutasi"],
        "steps": [{
            "left_table": "mutasi",
            "right_table": "master",
            "left_key": "no_rek",
            "right_key": "nomor_rekening",
            "join_type": "left",
            "is_label_table": False,
        }],
    }
    res = execute_join_plan({"mutasi": left_df, "master": right_df}, plan, for_monitoring=False)
    assert len(res.frame) == 100
    assert "ROW_NUMBER()" in res.join_sql
    assert res.plan["steps"][0]["explosion_prevented"] is True
    assert res.plan["steps"][0]["right_duplicates_removed"] == 45
    assert res.plan["warnings"]


def test_llm_privacy_guardrail_generates_sql_and_falls_back_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_files = _make_4table_banking_csvs(100, 80, seed=303)
    tables, meta, _ = parse_uploaded_tables(list(raw_files.items()))
    executed = execute_join_plan(tables, infer_join_plan(tables))

    payload = build_llm_metadata_payload(tables=tables, joined_frame=executed.frame, source_files_meta=meta, max_samples=50)
    assert len(payload["joined_table"]["sample_rows"]) == MAX_LLM_SAMPLE_ROWS
    assert all(len(t["sample_rows"]) == MAX_LLM_SAMPLE_ROWS for t in payload["source_tables"])

    monkeypatch.delenv("LAB_LLM_ENDPOINT", raising=False)
    monkeypatch.delenv("LAB_LLM_API_KEY", raising=False)
    monkeypatch.delenv("LAB_LLM_MODEL", raising=False)
    monkeypatch.delenv("NARRATIVE_LLM_ENDPOINT", raising=False)
    monkeypatch.delenv("NARRATIVE_LLM_API_KEY", raising=False)
    monkeypatch.delenv("NARRATIVE_LLM_MODEL", raising=False)

    offline = suggest_pipeline_with_llm(
        joined_frame=executed.frame, tables=tables, source_files_meta=meta, current_join_plan=executed.plan
    )
    assert offline["source"] == "heuristic"
    assert "UNION ALL" in offline["join_sql"]
    assert "kasus_fraud" not in offline["inference_sql"]

    class _FakeOkClient(LabLlmClient):
        def __init__(self) -> None:
            super().__init__("https://example.invalid", "k", "gpt-sql-test", 5)

        def suggest(self, p: dict) -> dict:
            assert len(p["joined_table"]["sample_rows"]) <= 5
            return {
                "join_plan": {
                    "base_table": "mutasi_transaksi",
                    "union_tables": ["mutasi_transaksi", "mutasi_transfer"],
                    "steps": [
                        {"left_table": "combined_events", "right_table": "master_rekening", "left_key": "no_rek",
                         "right_key": "nomor_rekening", "join_type": "left", "is_label_table": False,
                         "reason": "Join rekening"},
                        {"left_table": "combined_events", "right_table": "kasus_fraud", "left_key": "id_mutasi",
                         "right_key": "ref_trx", "join_type": "left", "is_label_table": True,
                         "reason": "Join label fraud"},
                    ],
                },
                # Even if LLM proposes dangerous SQL, our validator must reject it and fall back cleanly to safe SQL!
                "join_sql": "DROP TABLE mutasi_transaksi",
                "mapping": {
                    "fields": {
                        "transaction_ref": "id_mutasi",
                        "account_number": "no_rek",
                        "transaction_date": "tgl_trx",
                        "amount": "nominal_idr",
                        "direction": "tipe_mutasi",
                        "channel": "saluran",
                        "merchant_ref": "kolom_khayalan_llm",
                    },
                    "label_column": "status_fraud",
                    "positive_values": ["YA"],
                    "negative_values": ["TIDAK"],
                    "category_column": "modus_kasus",
                    "date_format": "iso",
                    "default_currency": "IDR",
                },
                "field_reasons": {"amount": "Nominal IDR"},
                "summary": "AI menyarankan UNION ALL + LEFT JOIN untuk 4 tabel.",
            }

    ai_out = suggest_pipeline_with_llm(
        joined_frame=executed.frame, tables=tables, source_files_meta=meta, llm_client=_FakeOkClient()
    )
    assert ai_out["source"] == "llm"
    assert ai_out["model_id"] == "gpt-sql-test"
    assert "DROP" not in ai_out["join_sql"]
    assert "UNION ALL" in ai_out["join_sql"]
    assert "kasus_fraud" not in ai_out["inference_sql"]
    assert "merchant_ref" not in ai_out["mapping"]["fields"]


def test_api_end_to_end_4table_sql_builder_train_and_monitoring_without_label(
    client: TestClient,
    db: Session,
    auth_headers: Callable[[UserRole], dict[str, str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LAB_STORAGE_DIR", str(tmp_path / "lab_storage"))
    analyst = auth_headers(UserRole.ROLE_ANALYST)
    mlro = auth_headers(UserRole.ROLE_MLRO)
    data_ops = auth_headers(UserRole.ROLE_DATA_OPS)

    raw_files = _make_4table_banking_csvs(800, 600, seed=404, with_defects=True)

    # 1. Upload 4 raw tables -> automatic UNION ALL + LEFT JOIN via DuckDB!
    up = client.post(
        "/lab/datasets",
        headers=analyst,
        data={"name": "Demo 4-Tabel SQL"},
        files=[
            ("files", ("master_rekening.csv", raw_files["master_rekening.csv"], "text/csv")),
            ("files", ("mutasi_transaksi.csv", raw_files["mutasi_transaksi.csv"], "text/csv")),
            ("files", ("mutasi_transfer.csv", raw_files["mutasi_transfer.csv"], "text/csv")),
            ("files", ("kasus_fraud.csv", raw_files["kasus_fraud.csv"], "text/csv")),
        ],
    )
    assert up.status_code == 201, up.text
    ds = up.json()
    assert len(ds["source_files_meta"]) == 4
    assert set(ds["join_plan"]["union_tables"]) == {"mutasi_transaksi", "mutasi_transfer"}
    assert "UNION ALL" in ds["join_sql"]
    assert "kasus_fraud" not in ds["inference_sql"]
    assert ds["row_count"] == 1402  # 800 + 600 + 2 duplicates

    # 2. Dangerous custom SQL must be blocked with 422!
    blocked = client.post(
        f"/lab/datasets/{ds['id']}/join-plan",
        headers=analyst,
        json={"custom_sql": "DROP TABLE mutasi_transaksi", "source": "manual_sql"},
    )
    assert blocked.status_code == 422

    # 3. Valid custom edited SQL (adding a computed column / explicit SELECT) works via "Jalankan Query"!
    edited_sql = ds["join_sql"].replace("b.*,", "b.*, 'BANK_DEMO' AS \"kode_sumber\",", 1)
    ran_sql = client.post(
        f"/lab/datasets/{ds['id']}/join-plan",
        headers=analyst,
        json={"custom_sql": edited_sql, "source": "manual_sql"},
    )
    assert ran_sql.status_code == 200, ran_sql.text
    updated_ds = ran_sql.json()["dataset"]
    assert "kode_sumber" in updated_ds["columns"]
    assert "kode_sumber" in updated_ds["inference_sql"]
    assert "kasus_fraud" not in updated_ds["inference_sql"]

    # 4. LLM suggest -> Mapping -> Cleansing -> Train
    s = client.post(f"/lab/datasets/{ds['id']}/suggest-llm", headers=analyst).json()["mapping"]
    assert client.post(
        f"/lab/datasets/{ds['id']}/mapping",
        headers=analyst,
        json={
            "fields": s["fields"],
            "label_column": s["label_column"],
            "positive_values": s["positive_values"],
            "negative_values": s["negative_values"],
            "category_column": s["category_column"],
            "date_format": s["date_format"],
            "default_currency": s["default_currency"] or "IDR",
        },
    ).status_code == 200
    assert client.post(
        f"/lab/datasets/{ds['id']}/cleansing",
        headers=analyst,
        json={"drop_duplicates": True, "column_actions": {"saluran": "UNKNOWN", "percobaan_login": "median"}},
    ).status_code == 200

    trained = client.post(
        f"/lab/datasets/{ds['id']}/runs",
        headers=analyst,
        json={
            "context_type": "FRAUD",
            "feature_groups": [g["key"] for g in FEATURE_GROUPS if g["default"]],
            "models": ["lightgbm", "logistic_regression"],
            "train_share": 0.7,
            "imbalance_strategy": "smote",
        },
    )
    assert trained.status_code == 201, trained.text
    run = trained.json()

    # Post-training SQL edit must be refused (409) and DB trigger still guards join_sql!
    assert client.post(
        f"/lab/datasets/{ds['id']}/join-plan",
        headers=analyst,
        json={"custom_sql": edited_sql},
    ).status_code == 409
    with pytest.raises(DBAPIError, match="LAB_MAPPING_LOCKED"):
        db.execute(text("UPDATE lab_dataset SET join_sql = 'SELECT 1' WHERE id = :id"), {"id": ds["id"]})
    db.rollback()

    # 5. Save -> Submit -> Approve
    lgb = next(m for m in run["results"]["models"] if m["key"] == "lightgbm")
    saved = client.post(
        f"/lab/runs/{run['id']}/save",
        headers=analyst,
        json={"model_key": "lightgbm", "threshold_index": lgb["default_index"]},
    ).json()
    vid = saved["model_version_id"]
    mv = db.get(ModelVersion, vid)
    assert "kode_sumber" in mv.model_card["training_data"]["inference_sql_snapshot"]
    assert "kasus_fraud" not in mv.model_card["training_data"]["inference_sql_snapshot"]

    assert client.post(
        f"/lab/models/{vid}/submit",
        headers=analyst,
        json={"justification": "Model 4-tabel UNION ALL + LEFT JOIN terverifikasi via DuckDB."},
    ).status_code == 200
    assert client.post(
        f"/lab/models/{vid}/approve",
        headers=mlro,
        json={"note": "Disetujui untuk pemantauan 3-tabel tanpa kasus_fraud.", "model_alerts": True},
    ).status_code == 200

    # 6. Multi-file Monitoring with 3 renamed files (NO kasus_fraud) executes saved inference_sql!
    fresh = _make_4table_banking_csvs(
        130, 110, seed=505, start_iso="2026-04-10T08:00:00Z", txn_prefix="LT", trf_prefix="LF", with_defects=True
    )
    mon = client.post(
        f"/lab/datasets/{ds['id']}/monitor",
        headers=data_ops,
        files=[
            ("files", ("mutasi_transaksi_baru.csv", fresh["mutasi_transaksi.csv"], "text/csv")),
            ("files", ("mutasi_transfer_baru.csv", fresh["mutasi_transfer.csv"], "text/csv")),
            ("files", ("master_rekening_baru.csv", fresh["master_rekening.csv"], "text/csv")),
        ],
    )
    assert mon.status_code == 200, mon.text
    mon_body = mon.json()
    assert mon_body["accepted"] == 240
    assert mon_body["quarantined"] == 0
    assert mon_body["mapping_report"]["join"]["applied"] is True
    assert mon_body["mapping_report"]["join"]["sql_engine"] == "duckdb"
    assert mon_body["mapping_report"]["cleansing"]["duplicates_removed"] == 2
    assert mon_body["mapping_report"]["cleansing"]["cells_imputed"] == 20
    fraud_run = next(m for m in mon_body["models"] if m["model_version"] == saved["version"])
    assert fraud_run["units_scored"] == 240
    scores = db.scalars(select(MlScore).where(MlScore.model_version_id == vid)).all()
    assert len(scores) == fraud_run["scores_stored"]
    assert db.scalar(select(AuditLog).where(AuditLog.action == "LAB_DATASET_JOIN_UPDATED")) is not None
    assert db.scalar(select(AuditLog).where(AuditLog.action == "LAB_LLM_SUGGESTED")) is not None


def test_demo_4table_sample_raw_multitable_csvs_pass_end_to_end(
    client: TestClient,
    auth_headers: Callable[[UserRole], dict[str, str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify the checked-in 4-table demo CSVs under scripts/sample_raw_multitable/ work out of the box."""
    sample_dir = Path(__file__).resolve().parents[2] / "scripts" / "sample_raw_multitable"
    assert sample_dir.is_dir()
    monkeypatch.setenv("LAB_STORAGE_DIR", str(tmp_path / "demo_storage"))

    analyst = auth_headers(UserRole.ROLE_ANALYST)
    mlro = auth_headers(UserRole.ROLE_MLRO)
    data_ops = auth_headers(UserRole.ROLE_DATA_OPS)

    up = client.post(
        "/lab/datasets",
        headers=analyst,
        files=[
            ("files", ("master_rekening.csv", (sample_dir / "master_rekening.csv").read_bytes(), "text/csv")),
            ("files", ("mutasi_transaksi.csv", (sample_dir / "mutasi_transaksi.csv").read_bytes(), "text/csv")),
            ("files", ("mutasi_transfer.csv", (sample_dir / "mutasi_transfer.csv").read_bytes(), "text/csv")),
            ("files", ("kasus_fraud.csv", (sample_dir / "kasus_fraud.csv").read_bytes(), "text/csv")),
        ],
    )
    assert up.status_code == 201, up.text
    ds = up.json()
    assert set(ds["join_plan"]["union_tables"]) == {"mutasi_transaksi", "mutasi_transfer"}
    assert "UNION ALL" in ds["join_sql"]
    assert "kasus_fraud" not in ds["inference_sql"]

    s = client.post(f"/lab/datasets/{ds['id']}/suggest-llm", headers=analyst).json()["mapping"]
    assert client.post(
        f"/lab/datasets/{ds['id']}/mapping",
        headers=analyst,
        json={
            "fields": s["fields"],
            "label_column": s["label_column"],
            "positive_values": s["positive_values"],
            "negative_values": s["negative_values"],
            "category_column": s["category_column"],
            "date_format": s["date_format"],
            "default_currency": s["default_currency"] or "IDR",
        },
    ).status_code == 200
    assert client.post(
        f"/lab/datasets/{ds['id']}/cleansing",
        headers=analyst,
        json={"drop_duplicates": True, "column_actions": {"saluran": "UNKNOWN", "percobaan_login": "median"}},
    ).status_code == 200

    run_resp = client.post(
        f"/lab/datasets/{ds['id']}/runs",
        headers=analyst,
        json={
            "context_type": "FRAUD",
            "feature_groups": [g["key"] for g in FEATURE_GROUPS if g["default"]],
            "models": ["lightgbm", "logistic_regression"],
            "train_share": 0.7,
            "imbalance_strategy": "smote",
        },
    )
    assert run_resp.status_code == 201, run_resp.text
    run_body = run_resp.json()
    lgb = next(m for m in run_body["results"]["models"] if m["key"] == "lightgbm")
    vid = client.post(
        f"/lab/runs/{run_body['id']}/save",
        headers=analyst,
        json={"model_key": "lightgbm", "threshold_index": lgb["default_index"]},
    ).json()["model_version_id"]
    assert client.post(
        f"/lab/models/{vid}/submit",
        headers=analyst,
        json={"justification": "Model demo 4-tabel UNION ALL + LEFT JOIN siap dipantau."},
    ).status_code == 200
    assert client.post(
        f"/lab/models/{vid}/approve",
        headers=mlro,
        json={"note": "Disetujui untuk demo 3-tabel monitoring tanpa kasus_fraud.", "model_alerts": True},
    ).status_code == 200

    mon = client.post(
        f"/lab/datasets/{ds['id']}/monitor",
        headers=data_ops,
        files=[
            ("files", ("mutasi_transaksi_baru.csv", (sample_dir / "mutasi_transaksi_baru.csv").read_bytes(), "text/csv")),
            ("files", ("mutasi_transfer_baru.csv", (sample_dir / "mutasi_transfer_baru.csv").read_bytes(), "text/csv")),
            ("files", ("master_rekening_baru.csv", (sample_dir / "master_rekening_baru.csv").read_bytes(), "text/csv")),
        ],
    )
    assert mon.status_code == 200, mon.text
    assert mon.json()["accepted"] == 270
    assert mon.json()["quarantined"] == 0
