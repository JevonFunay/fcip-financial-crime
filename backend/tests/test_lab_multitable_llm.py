"""Fase 5 tests: Multi-table Auto-Join, LLM Auto-Suggest + heuristic fallback, and multi-file monitoring."""

from __future__ import annotations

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
from app.ml.lab.mapping import map_for_monitoring
from app.ml.lab.multitable import (
    execute_join_plan,
    infer_join_plan,
    parse_uploaded_tables,
)
from app.models.audit_log import AuditLog
from app.models.enums import UserRole
from app.models.lab import LabDataset
from app.models.ml import MlScore, ModelVersion


def _make_multitable_raw_csvs(
    rows: int = 1500,
    seed: int = 2026,
    *,
    start_iso: str = "2026-01-05T08:00:00Z",
    id_prefix: str = "MUT",
    with_defects: bool = False,
) -> dict[str, bytes]:
    """Generate 3 non-standard Indonesian banking CSVs (mutasi_harian, master_nasabah, kasus_penipuan)."""
    rng = np.random.default_rng(seed)
    accounts = [f"REK-{i:04d}" for i in range(1, 31)]
    cities = ["Jakarta", "Surabaya", "Bandung", "Medan", "Semarang"]
    countries = ["ID", "SG", "MY"]

    master_rows = []
    for idx, acct in enumerate(accounts):
        master_rows.append({
            "nomor_rekening": acct,
            "kota_domisili": cities[idx % len(cities)],
            "negara_tujuan": countries[idx % len(countries)],
            "saldo_akhir": f"{float(rng.uniform(5_000_000, 120_000_000)):.2f}",
            "segmen_nasabah": "PRIORITAS" if idx < 6 else "REGULER",
            # Intentional column name collision with mutasi_harian to verify clean conflict resolution.
            "catatan": f"Nasabah {idx + 1}",
        })
    master_df = pd.DataFrame(master_rows)

    start = pd.Timestamp(start_iso)
    offsets_minutes = np.sort(rng.integers(0, 70 * 24 * 60, size=rows))
    suspicious_accts = {"REK-0001", "REK-0002", "REK-0003", "REK-0004"}

    mutasi_rows = []
    kasus_rows = []
    for i in range(rows):
        acct = accounts[int(rng.integers(0, len(accounts)))]
        ts = start + pd.Timedelta(minutes=int(offsets_minutes[i]))
        is_fraud = (acct in suspicious_accts) and (i % 2 == 0)
        amount = float(rng.uniform(12_000_000, 48_000_000) if is_fraud else rng.uniform(50_000, 1_800_000))
        trx_id = f"{id_prefix}-{i + 1:06d}"
        mutasi_rows.append({
            "id_mutasi": trx_id,
            "no_rek": acct,
            "tgl_trx": ts.isoformat(),
            "nominal_idr": f"{amount:.2f}",
            "tipe_mutasi": "DB" if (is_fraud or i % 3 != 0) else "CR",
            "saluran": str(rng.choice(["MOBILE", "IBANKING", "ATM", "QRIS"])),
            "rek_tujuan": f"TUJ-{int(rng.integers(1, 45 if is_fraud else 10)):03d}",
            "id_perangkat": f"HP-{int(rng.integers(1, 8 if is_fraud else 2)):02d}",
            "alamat_ip": f"198.51.100.{int(rng.integers(1, 250))}",
            "percobaan_login": str(int(rng.integers(3, 8) if is_fraud else rng.integers(1, 3))),
            "durasi_detik": str(int(rng.integers(5, 30) if is_fraud else rng.integers(30, 180))),
            "catatan": "transfer cepat" if is_fraud else "rutin",
        })
        modus = ("ATO" if i % 4 == 0 else "P04") if is_fraud else ""
        kasus_rows.append({
            "ref_trx": trx_id,
            "status_fraud": "YA" if is_fraud else "TIDAK",
            "modus_kasus": modus,
        })

    mutasi_df = pd.DataFrame(mutasi_rows)
    kasus_df = pd.DataFrame(kasus_rows)
    if with_defects:
        mutasi_df.loc[mutasi_df.index[:10], "saluran"] = ""
        mutasi_df.loc[mutasi_df.index[10:20], "percobaan_login"] = ""
        mutasi_df = pd.concat([mutasi_df, mutasi_df.iloc[[25, 26]]], ignore_index=True)

    def _to_csv_bytes(df: pd.DataFrame) -> bytes:
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        return buf.getvalue().encode("utf-8")

    return {
        "mutasi_harian.csv": _to_csv_bytes(mutasi_df),
        "master_nasabah.csv": _to_csv_bytes(master_df),
        "kasus_penipuan.csv": _to_csv_bytes(kasus_df),
    }


def test_multitable_auto_join_infers_roles_keys_resolves_collisions_and_skips_label_on_monitoring() -> None:
    raw_files = _make_multitable_raw_csvs(300, seed=101, with_defects=False)
    uploads = list(raw_files.items())
    tables, meta, _ = parse_uploaded_tables(uploads)
    roles = {m["table_name"]: m["role_guess"] for m in meta}
    assert roles["mutasi_harian"] == "transaction"
    assert roles["master_nasabah"] == "reference"
    assert roles["kasus_penipuan"] == "label"

    plan = infer_join_plan(tables)
    assert plan["base_table"] == "mutasi_harian"
    assert len(plan["steps"]) == 2
    by_right = {s["right_table"]: s for s in plan["steps"]}
    assert by_right["master_nasabah"]["left_key"] == "no_rek"
    assert by_right["master_nasabah"]["right_key"] == "nomor_rekening"
    assert by_right["master_nasabah"]["is_label_table"] is False
    assert by_right["kasus_penipuan"]["left_key"] == "id_mutasi"
    assert by_right["kasus_penipuan"]["right_key"] == "ref_trx"
    assert by_right["kasus_penipuan"]["is_label_table"] is True

    executed = execute_join_plan(tables, plan, for_monitoring=False)
    assert len(executed.frame) == 300
    assert "kota_domisili" in executed.frame.columns
    assert "status_fraud" in executed.frame.columns
    # Column conflict `catatan` from master_nasabah renamed cleanly.
    assert "catatan" in executed.frame.columns
    assert "master_nasabah__catatan" in executed.frame.columns

    # Heuristic Indonesian banking column mapper handles non-standard column names cleanly.
    suggested, reasons = heuristic_suggest_mapping(executed.frame)
    assert suggested["fields"]["transaction_ref"] == "id_mutasi"
    assert suggested["fields"]["account_number"] == "no_rek"
    assert suggested["fields"]["transaction_date"] == "tgl_trx"
    assert suggested["fields"]["amount"] == "nominal_idr"
    assert suggested["fields"]["direction"] == "tipe_mutasi"
    assert suggested["fields"]["channel"] == "saluran"
    assert suggested["fields"]["counterparty_ref"] == "rek_tujuan"
    assert suggested["fields"]["device_ref"] == "id_perangkat"
    assert suggested["fields"]["ip_address"] == "alamat_ip"
    assert suggested["fields"]["location"] == "kota_domisili"
    assert suggested["fields"]["account_balance"] == "saldo_akhir"
    assert suggested["label_column"] == "status_fraud"
    assert suggested["positive_values"] == ["YA"]
    assert suggested["negative_values"] == ["TIDAK"]
    assert suggested["category_column"] == "modus_kasus"
    assert suggested["default_currency"] == "IDR"
    assert reasons["account_number"]

    # Monitoring replay with renamed inference files & NO label table!
    fresh_files = _make_multitable_raw_csvs(120, seed=202, start_iso="2026-04-01T08:00:00Z", id_prefix="NEW")
    mon_tables, _, _ = parse_uploaded_tables([
        ("mutasi_harian_baru.csv", fresh_files["mutasi_harian.csv"]),
        ("master_nasabah_baru.csv", fresh_files["master_nasabah.csv"]),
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
        cleansing_config={"drop_duplicates": True, "column_actions": {"saluran": "UNKNOWN"}, "fitted_values": {"saluran": "UNKNOWN"}},
        join_plan=executed.plan,
        source_files_meta=meta,
    )
    assert monitored.report["accepted"] == 120
    assert monitored.report["quarantined"] == 0
    assert monitored.report["join"]["applied"] is True
    assert any(s["right_table"] == "kasus_penipuan" for s in monitored.report["join"]["skipped_steps"])
    assert "status_fraud" not in monitored.cleaned_raw.columns


def test_multitable_join_prevents_many_to_many_row_explosion() -> None:
    left_df = pd.DataFrame({
        "id_mutasi": [f"T-{i}" for i in range(100)],
        "no_rek": [f"REK-{i % 5}" for i in range(100)],
        "nominal_idr": ["100000"] * 100,
    })
    # Dirty dimension table with 10 duplicate rows per account -> would explode 100 -> 1,000 rows without guard!
    right_df = pd.DataFrame({
        "nomor_rekening": [f"REK-{i % 5}" for i in range(50)],
        "kota_domisili": [f"Kota-{i}" for i in range(50)],
    })
    plan = {
        "base_table": "mutasi",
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
    assert res.plan["steps"][0]["explosion_prevented"] is True
    assert res.plan["steps"][0]["right_duplicates_removed"] == 45
    assert res.plan["warnings"]


def test_llm_privacy_guardrail_and_valid_plus_fallback_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_files = _make_multitable_raw_csvs(200, seed=303)
    tables, meta, _ = parse_uploaded_tables(list(raw_files.items()))
    executed = execute_join_plan(tables, infer_join_plan(tables))

    # 1. Privacy guardrail: payload NEVER sends full CSV or > MAX_LLM_SAMPLE_ROWS rows.
    payload = build_llm_metadata_payload(tables=tables, joined_frame=executed.frame, source_files_meta=meta, max_samples=50)
    assert len(payload["joined_table"]["sample_rows"]) == MAX_LLM_SAMPLE_ROWS
    assert all(len(t["sample_rows"]) == MAX_LLM_SAMPLE_ROWS for t in payload["source_tables"])

    # 2. Offline / unconfigured LLM -> deterministic heuristic fallback (never crashes).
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
    assert offline["fallback_reason"]
    assert offline["mapping"]["fields"]["account_number"] == "no_rek"
    assert offline["sample_rows_sent"] == 0

    # 3. Mocked working LLM -> validated response tagged as "llm".
    class _FakeOkClient(LabLlmClient):
        def __init__(self) -> None:
            super().__init__("https://example.invalid", "k", "gpt-test", 5)

        def suggest(self, p: dict) -> dict:
            assert len(p["joined_table"]["sample_rows"]) <= 5
            return {
                "join_plan": {
                    "base_table": "mutasi_harian",
                    "steps": [
                        {"left_table": "mutasi_harian", "right_table": "master_nasabah", "left_key": "no_rek",
                         "right_key": "nomor_rekening", "join_type": "left", "is_label_table": False,
                         "reason": "Join rekening ke master nasabah"},
                        {"left_table": "mutasi_harian", "right_table": "kasus_penipuan", "left_key": "id_mutasi",
                         "right_key": "ref_trx", "join_type": "left", "is_label_table": True,
                         "reason": "Join label kasus per transaksi"},
                    ],
                },
                "mapping": {
                    "fields": {
                        "transaction_ref": "id_mutasi",
                        "account_number": "no_rek",
                        "transaction_date": "tgl_trx",
                        "amount": "nominal_idr",
                        "direction": "tipe_mutasi",
                        "channel": "saluran",
                        # Hallucinated column must be stripped silently!
                        "merchant_ref": "kolom_khayalan_llm",
                    },
                    "label_column": "status_fraud",
                    "positive_values": ["YA"],
                    "negative_values": ["TIDAK"],
                    "category_column": "modus_kasus",
                    "date_format": "iso",
                    "default_currency": "IDR",
                },
                "field_reasons": {"nominal_idr": "Nominal transaksi dalam IDR", "amount": "Kolom nominal IDR"},
                "summary": "AI berhasil memetakan 3 tabel bank.",
            }

    ai_out = suggest_pipeline_with_llm(
        joined_frame=executed.frame, tables=tables, source_files_meta=meta, llm_client=_FakeOkClient()
    )
    assert ai_out["source"] == "llm"
    assert ai_out["model_id"] == "gpt-test"
    assert ai_out["fallback_reason"] is None
    assert "merchant_ref" not in ai_out["mapping"]["fields"]
    assert ai_out["mapping"]["fields"]["amount"] == "nominal_idr"
    assert ai_out["sample_rows_sent"] == 5

    # 4. Failing LLM -> safe deterministic fallback (never raises).
    class _FakeBrokenClient(LabLlmClient):
        def __init__(self) -> None:
            super().__init__("https://example.invalid", "k", "gpt-broken", 5)

        def suggest(self, p: dict) -> dict:
            raise ValueError("simulated timeout / bad json")

    fb = suggest_pipeline_with_llm(
        joined_frame=executed.frame, tables=tables, source_files_meta=meta, llm_client=_FakeBrokenClient()
    )
    assert fb["source"] == "heuristic"
    assert "simulated timeout" in (fb["fallback_reason"] or "")
    assert fb["mapping"]["fields"]["account_number"] == "no_rek"


def test_api_end_to_end_multitable_upload_rejoin_llm_train_and_monitoring_without_label(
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

    raw_files = _make_multitable_raw_csvs(1500, seed=404, with_defects=True)

    # 1. Multi-file upload via `files` form field
    up = client.post(
        "/lab/datasets",
        headers=analyst,
        data={"name": "Demo Multi-Tabel Bank"},
        files=[
            ("files", ("mutasi_harian.csv", raw_files["mutasi_harian.csv"], "text/csv")),
            ("files", ("master_nasabah.csv", raw_files["master_nasabah.csv"], "text/csv")),
            ("files", ("kasus_penipuan.csv", raw_files["kasus_penipuan.csv"], "text/csv")),
        ],
    )
    assert up.status_code == 201, up.text
    ds = up.json()
    assert len(ds["source_files_meta"]) == 3
    assert ds["join_plan"]["base_table"] == "mutasi_harian"
    assert len(ds["join_plan"]["steps"]) == 2
    assert ds["row_count"] == 1502  # 1500 + 2 injected duplicates before cleansing

    # 2. Re-apply / edit join-plan BEFORE training (allowed & regenerates joined CSV cleanly!)
    rejoin = client.post(
        f"/lab/datasets/{ds['id']}/join-plan",
        headers=analyst,
        json={
            "base_table": "mutasi_harian",
            "source": "manual",
            "steps": [
                {
                    "left_table": "mutasi_harian",
                    "right_table": "master_nasabah",
                    "left_key": "no_rek",
                    "right_key": "nomor_rekening",
                    "join_type": "left",
                    "is_label_table": False,
                },
                {
                    "left_table": "mutasi_harian",
                    "right_table": "kasus_penipuan",
                    "left_key": "id_mutasi",
                    "right_key": "ref_trx",
                    "join_type": "left",
                    "is_label_table": True,
                },
            ],
        },
    )
    assert rejoin.status_code == 200, rejoin.text
    assert rejoin.json()["dataset"]["join_plan"]["revision"] == 2

    # 3. Ask LLM auto-suggest endpoint (offline fallback works cleanly)
    llm = client.post(f"/lab/datasets/{ds['id']}/suggest-llm", headers=analyst)
    assert llm.status_code == 200, llm.text
    llm_body = llm.json()
    assert llm_body["source"] in {"llm", "heuristic"}
    s = llm_body["mapping"]
    assert s["fields"]["account_number"] == "no_rek"
    assert s["label_column"] == "status_fraud"

    # 4. Save mapping + EDA + Cleansing (Fase 4)
    mapped = client.post(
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
    )
    assert mapped.status_code == 200, mapped.text
    assert mapped.json()["validation"]["ready"] is True

    cleanse = client.post(
        f"/lab/datasets/{ds['id']}/cleansing",
        headers=analyst,
        json={
            "drop_duplicates": True,
            "column_actions": {"saluran": "UNKNOWN", "percobaan_login": "median"},
        },
    )
    assert cleanse.status_code == 200, cleanse.text
    assert cleanse.json()["cleansing_report"]["duplicates_removed"] == 2
    assert cleanse.json()["cleansing_report"]["cells_imputed"] == 20

    # 5. Train (Fase 1-3) -> Verify join-plan is now LOCKED (409 + DB trigger)
    trained = client.post(
        f"/lab/datasets/{ds['id']}/runs",
        headers=analyst,
        json={
            "context_type": "FRAUD",
            "feature_groups": [g["key"] for g in FEATURE_GROUPS if g["default"]],
            "models": ["lightgbm", "logistic_regression"],
            "train_share": 0.7,
            "categorical_encoding": "one_hot",
            "scaler": "robust",
            "imbalance_strategy": "smote",
        },
    )
    assert trained.status_code == 201, trained.text
    run = trained.json()

    # Join-plan edit after training must be refused (409)
    locked_rejoin = client.post(
        f"/lab/datasets/{ds['id']}/join-plan",
        headers=analyst,
        json={"base_table": "mutasi_harian", "steps": []},
    )
    assert locked_rejoin.status_code == 409

    # Direct DB tampering after training still triggers LAB_SOURCE_IMMUTABLE
    with pytest.raises(DBAPIError, match="LAB_SOURCE_IMMUTABLE"):
        db.execute(text("UPDATE lab_dataset SET raw_file = 'tampered'::bytea WHERE id = :id"), {"id": ds["id"]})
    db.rollback()

    # 6. Save -> Submit -> Approve
    lgb = next(m for m in run["results"]["models"] if m["key"] == "lightgbm")
    saved = client.post(
        f"/lab/runs/{run['id']}/save",
        headers=analyst,
        json={"model_key": "lightgbm", "threshold_index": lgb["default_index"]},
    )
    assert saved.status_code == 200, saved.text
    vid = saved.json()["model_version_id"]
    mv = db.get(ModelVersion, vid)
    assert mv.model_card["training_data"]["join_plan_snapshot"]["base_table"] == "mutasi_harian"
    assert mv.model_card["training_data"]["cleansing_snapshot"]["drop_duplicates"] is True

    assert client.post(
        f"/lab/models/{vid}/submit",
        headers=analyst,
        json={"justification": "Model multi-tabel dengan cleansing dan preprocessing terverifikasi."},
    ).status_code == 200
    assert client.post(
        f"/lab/models/{vid}/approve",
        headers=mlro,
        json={"note": "Disetujui untuk pemantauan multi-file tanpa tabel label.", "model_alerts": True},
    ).status_code == 200

    # 7. Multi-file Monitoring WITHOUT label table (and with renamed inference files + defects!)
    fresh = _make_multitable_raw_csvs(
        250, seed=505, start_iso="2026-04-10T08:00:00Z", id_prefix="LIVE", with_defects=True
    )
    mon = client.post(
        f"/lab/datasets/{ds['id']}/monitor",
        headers=data_ops,
        files=[
            ("files", ("mutasi_harian_baru.csv", fresh["mutasi_harian.csv"], "text/csv")),
            ("files", ("master_nasabah_baru.csv", fresh["master_nasabah.csv"], "text/csv")),
        ],
    )
    assert mon.status_code == 200, mon.text
    mon_body = mon.json()
    assert mon_body["accepted"] == 250
    assert mon_body["quarantined"] == 0
    assert mon_body["mapping_report"]["join"]["applied"] is True
    assert mon_body["mapping_report"]["cleansing"]["duplicates_removed"] == 2
    assert mon_body["mapping_report"]["cleansing"]["cells_imputed"] == 20
    fraud_run = next(m for m in mon_body["models"] if m["model_version"] == saved.json()["version"])
    assert fraud_run["units_scored"] == 250
    scores = db.scalars(select(MlScore).where(MlScore.model_version_id == vid)).all()
    assert len(scores) == fraud_run["scores_stored"]
    assert len(scores) > 0
    assert db.scalar(select(AuditLog).where(AuditLog.action == "LAB_DATASET_JOIN_UPDATED")) is not None
    assert db.scalar(select(AuditLog).where(AuditLog.action == "LAB_LLM_SUGGESTED")) is not None


def test_demo_sample_raw_multitable_csvs_pass_end_to_end(
    client: TestClient,
    auth_headers: Callable[[UserRole], dict[str, str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify the checked-in demo files under scripts/sample_raw_multitable/ work out of the box."""
    sample_dir = Path(__file__).resolve().parents[2] / "scripts" / "sample_raw_multitable"
    assert sample_dir.is_dir(), f"Missing demo sample folder: {sample_dir}"
    monkeypatch.setenv("LAB_STORAGE_DIR", str(tmp_path / "demo_storage"))

    analyst = auth_headers(UserRole.ROLE_ANALYST)
    mlro = auth_headers(UserRole.ROLE_MLRO)
    data_ops = auth_headers(UserRole.ROLE_DATA_OPS)

    up = client.post(
        "/lab/datasets",
        headers=analyst,
        files=[
            ("files", ("mutasi_harian.csv", (sample_dir / "mutasi_harian.csv").read_bytes(), "text/csv")),
            ("files", ("master_nasabah.csv", (sample_dir / "master_nasabah.csv").read_bytes(), "text/csv")),
            ("files", ("kasus_penipuan.csv", (sample_dir / "kasus_penipuan.csv").read_bytes(), "text/csv")),
        ],
    )
    assert up.status_code == 201, up.text
    ds = up.json()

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

    run = client.post(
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
    assert run.status_code == 201, run.text
    run_body = run.json()
    lgb = next(m for m in run_body["results"]["models"] if m["key"] == "lightgbm")
    vid = client.post(
        f"/lab/runs/{run_body['id']}/save",
        headers=analyst,
        json={"model_key": "lightgbm", "threshold_index": lgb["default_index"]},
    ).json()["model_version_id"]
    assert client.post(
        f"/lab/models/{vid}/submit",
        headers=analyst,
        json={"justification": "Model demo multi-tabel siap diuji pada data monitoring baru."},
    ).status_code == 200
    assert client.post(
        f"/lab/models/{vid}/approve",
        headers=mlro,
        json={"note": "Disetujui untuk demo Jumat multi-tabel tanpa label.", "model_alerts": True},
    ).status_code == 200

    mon = client.post(
        f"/lab/datasets/{ds['id']}/monitor",
        headers=data_ops,
        files=[
            ("files", ("mutasi_harian_baru.csv", (sample_dir / "mutasi_harian_baru.csv").read_bytes(), "text/csv")),
            ("files", ("master_nasabah_baru.csv", (sample_dir / "master_nasabah_baru.csv").read_bytes(), "text/csv")),
        ],
    )
    assert mon.status_code == 200, mon.text
    assert mon.json()["accepted"] == 250
    assert mon.json()["quarantined"] == 0
