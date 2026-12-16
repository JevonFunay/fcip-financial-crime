"""Fase 3 (Fraud vs. AML context) and Fase 4 (EDA & interactive Data Cleansing) tests."""

from __future__ import annotations

import io
from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml.behavioral.features import AML_COUNTERPARTY_KEY, AML_COUNTERPARTY_VERSION, feature_names
from app.ml.lab.features import (
    AML_FEATURE_GROUPS,
    AML_GROUP_KEYS,
    FEATURE_GROUPS,
    recommend_feature_groups,
)
from app.ml.lab.mapping import apply_cleansing, apply_mapping, map_for_monitoring, profile_dataset, read_csv_bytes
from app.ml.lab.trainer import train_run
from app.models.alert import Alert
from app.models.audit_log import AuditLog
from app.models.enums import UserRole
from app.models.lab import LabDataset
from app.models.ml import UNIT_AML, MlScore, ModelVersion

from lab_helpers import make_dataset, mapping_for


def _make_multiweek_aml_dataset(rows: int = 2400, seed: int = 11, *, with_defects: bool = False) -> bytes:
    """Synthetic multi-week dataset spanning ~16 calendar weeks with counterparty_ref and planted AML pattern."""
    rng = np.random.default_rng(seed)
    start = pd.Timestamp("2026-01-05T08:00:00Z")
    # Spread across 112 days (~16 weeks) and 25 accounts so train/val/test all have multiple positive & negative weeks.
    offsets_hours = np.sort(rng.integers(0, 112 * 24, size=rows))
    timestamps = [start + pd.Timedelta(hours=int(h)) for h in offsets_hours]
    accounts = [f"ACC-{int(rng.integers(1, 26)):04d}" for _ in range(rows)]
    # Plant AML structuring + pass-through on specific accounts across all weeks.
    suspicious_accounts = {"ACC-0001", "ACC-0002", "ACC-0003", "ACC-0004"}
    records = []
    for i in range(rows):
        acct = accounts[i]
        is_sus = acct in suspicious_accounts and (i % 3 == 0)
        amount = float(rng.uniform(2_000_000, 9_500_000) if is_sus else rng.uniform(50_000, 800_000))
        direction = "CREDIT" if (is_sus and i % 2 == 0) else ("DEBIT" if i % 4 else "CREDIT")
        channel = rng.choice(["TRANSFER", "QRIS", "AGENT"])
        cp = f"CP-{int(rng.integers(1, 40 if is_sus else 6)):03d}"
        records.append({
            "TxnID": f"AML-{seed}-{i + 1:06d}",
            "AccountID": acct,
            "Timestamp": timestamps[i].isoformat(),
            "Amount": f"{amount:.2f}",
            "Currency": "IDR",
            "Direction": direction,
            "Channel": channel,
            "DeviceID": f"DEV-{int(rng.integers(1, 5 if is_sus else 2)):02d}",
            "CounterpartyID": cp,
            "LoginAttempts": str(int(rng.integers(1, 5))),
            "is_fraud": "yes" if is_sus else "no",
            "pattern": "P02" if is_sus else "",
        })
    frame = pd.DataFrame(records)
    if with_defects:
        # Inject missing values in numeric (LoginAttempts), categorical (Channel), and 2 exact duplicates.
        frame.loc[frame.index[:15], "LoginAttempts"] = ""
        frame.loc[frame.index[15:30], "Channel"] = ""
        frame = pd.concat([frame, frame.iloc[[0, 1]]], ignore_index=True)
    buf = io.StringIO()
    frame.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")


# --- Fase 3 tests: Fraud vs. AML context ----------------------------------------------------------


def test_every_aml_feature_belongs_to_exactly_one_group() -> None:
    grouped = [f for g in AML_FEATURE_GROUPS for f in g["features"]]
    expected = feature_names("AML", {AML_COUNTERPARTY_KEY: AML_COUNTERPARTY_VERSION})
    assert sorted(grouped) == sorted(expected)
    assert len(grouped) == len(set(grouped))


def test_recommend_feature_groups_adapts_to_context_and_columns() -> None:
    rich_mapping = {
        "fields": {
            "account_number": "AccountID",
            "transaction_date": "Timestamp",
            "amount": "Amount",
            "direction": "Direction",
            "channel": "Channel",
            "device_ref": "DeviceID",
            "counterparty_ref": "CounterpartyID",
            "login_attempts": "LoginAttempts",
        }
    }
    fraud_rec = recommend_feature_groups("FRAUD", rich_mapping, {"timestamp_precision": {"second": 500}})
    assert fraud_rec["context_type"] == "FRAUD"
    assert {"nominal", "riwayat", "kecepatan", "kebaruan", "tujuan"} <= set(fraud_rec["recommended_groups"])

    aml_rec = recommend_feature_groups("AML", rich_mapping, {"timestamp_precision": {"day": 500}})
    assert aml_rec["context_type"] == "AML"
    assert {"aml_volume", "aml_structuring", "aml_flow", "aml_history", "aml_counterparty", "aml_network"} <= set(
        aml_rec["recommended_groups"]
    )

    minimal_mapping = {"fields": {"account_number": "A", "transaction_date": "T", "amount": "Amt"}}
    aml_min = recommend_feature_groups("AML", minimal_mapping, {"timestamp_precision": {"day": 100}})
    assert "aml_counterparty" in aml_min["unavailable_groups"]
    assert "aml_flow" in aml_min["unavailable_groups"]
    fraud_day = recommend_feature_groups("FRAUD", minimal_mapping, {"timestamp_precision": {"day": 100}})
    assert "kecepatan" in fraud_day["unavailable_groups"]
    assert "waktu" in fraud_day["unavailable_groups"]


def test_train_run_aml_context_aggregates_weeks_and_evaluates_val_vs_test() -> None:
    raw = read_csv_bytes(_make_multiweek_aml_dataset(2400, seed=11))
    mapped = apply_mapping(raw, mapping_for(raw))
    outcome = train_run(
        mapped.frame,
        mapped.labels,
        mapped.categories,
        feature_groups=list(AML_GROUP_KEYS),
        model_keys=["logistic_regression", "lightgbm", "isolation_forest"],
        train_share=0.7,
        scaler="robust",
        imbalance_strategy="smote",
        context_type="AML",
    )
    res = outcome.results
    assert res["context_type"] == "AML"
    assert res["protocol"]["context_type"] == "AML"
    # Aggregated account-weeks should be far fewer rows than 2400 transactions.
    total_units = sum(res["split"][p]["rows"] for p in ("train", "validation", "test"))
    assert 30 < total_units < 600
    assert "DISTINCT_COUNTERPARTIES_W" in res["features"]["used"]
    assert "SMALL_AMOUNT_SHARE_W" in res["features"]["used"]
    for m in res["models"]:
        assert m["validation_at_default"]["accuracy"] is not None
        assert m["test_at_default"]["accuracy"] is not None
        assert m["stability"]["status"] in {"STABLE", "MODERATE_DRIFT", "OVERFIT_RISK", "INSUFFICIENT_DATA"}


def test_api_end_to_end_aml_train_approve_and_monitor_scores_aml_unit(
    client: TestClient, db: Session, auth_headers: Callable[[UserRole], dict[str, str]]
) -> None:
    analyst = auth_headers(UserRole.ROLE_ANALYST)
    mlro = auth_headers(UserRole.ROLE_MLRO)
    data_ops = auth_headers(UserRole.ROLE_DATA_OPS)

    opts = client.get("/lab/options", headers=analyst).json()
    assert {c["key"] for c in opts["context_types"]} == {"FRAUD", "AML"}
    assert "FRAUD" in opts["feature_groups_by_context"] and "AML" in opts["feature_groups_by_context"]

    up = client.post("/lab/datasets", headers=analyst,
                     files={"file": ("aml_train.csv", _make_multiweek_aml_dataset(2400, seed=21), "text/csv")})
    assert up.status_code == 201, up.text
    ds = up.json()
    assert "FRAUD" in ds["feature_recommendations"] and "AML" in ds["feature_recommendations"]

    s = ds["suggestion"]
    mapped = client.post(f"/lab/datasets/{ds['id']}/mapping", headers=analyst, json={
        "fields": s["fields"], "label_column": s["label_column"], "positive_values": s["positive_values"],
        "category_column": s["category_column"], "date_format": s["date_format"],
    })
    assert mapped.status_code == 200, mapped.text

    trained = client.post(f"/lab/datasets/{ds['id']}/runs", headers=analyst, json={
        "context_type": "AML",
        "feature_groups": list(AML_GROUP_KEYS),
        "models": ["lightgbm", "logistic_regression"],
        "train_share": 0.7,
        "categorical_encoding": "one_hot",
        "scaler": "standard",
        "imbalance_strategy": "class_weight",
    })
    assert trained.status_code == 201, trained.text
    run = trained.json()
    assert run["results"]["context_type"] == "AML"

    lgb = next(m for m in run["results"]["models"] if m["key"] == "lightgbm")
    saved = client.post(f"/lab/runs/{run['id']}/save", headers=analyst, json={
        "model_key": "lightgbm", "threshold_index": lgb["default_index"],
    })
    assert saved.status_code == 200, saved.text
    vid = saved.json()["model_version_id"]

    mv = db.get(ModelVersion, vid)
    assert mv.unit == UNIT_AML
    assert mv.model_card["context_type"] == "AML"

    assert client.post(f"/lab/models/{vid}/submit", headers=analyst,
                       json={"justification": "Model AML mingguan siap diuji untuk monitoring."}).status_code == 200
    assert client.post(f"/lab/models/{vid}/approve", headers=mlro,
                       json={"note": "Disetujui untuk pemantauan AML akun-minggu.", "model_alerts": True}).status_code == 200

    mon = client.post(f"/lab/datasets/{ds['id']}/monitor", headers=data_ops,
                      files={"file": ("aml_fresh.csv", _make_multiweek_aml_dataset(800, seed=31), "text/csv")})
    assert mon.status_code == 200, mon.text
    body = mon.json()
    aml_run = next(m for m in body["models"] if m["unit"] == UNIT_AML)
    assert aml_run["model_version"] == saved.json()["version"]
    assert aml_run["units_scored"] > 0
    scores = db.scalars(select(MlScore).where(MlScore.model_version_id == vid)).all()
    assert scores and all(sc.unit == UNIT_AML and sc.transaction_id is None for sc in scores)


# --- Fase 4 tests: EDA Profiler & Interactive Cleansing -------------------------------------------


def test_eda_profiler_and_cleansing_replay_without_label_column() -> None:
    raw = read_csv_bytes(_make_multiweek_aml_dataset(600, seed=55, with_defects=True))
    mapping = mapping_for(raw)
    eda = profile_dataset(raw, mapping)
    assert eda["total_rows"] == 602
    assert eda["duplicate_rows"] == 2
    assert eda["columns_with_missing"] >= 2
    assert eda["imbalance"] is not None
    assert eda["readiness"] is not None

    login_col = next(c for c in eda["columns"] if c["column"] == "LoginAttempts")
    # 15 original rows + 2 exact copies of rows 0..1 appended by with_defects=True -> 17 before dedup.
    assert login_col["missing_count"] == 17
    assert login_col["inferred_dtype"] == "numeric"
    assert login_col["numeric_stats"]["median"] is not None
    assert login_col["recommended_action"] == "median"

    channel_col = next(c for c in eda["columns"] if c["column"] == "Channel")
    assert channel_col["missing_count"] == 15
    assert channel_col["inferred_dtype"] == "categorical"
    assert channel_col["top_values"]

    config = {
        "drop_duplicates": True,
        "column_actions": {
            "LoginAttempts": "median",
            "Channel": "UNKNOWN",
        },
    }
    cleaned, report = apply_cleansing(raw, config, mapping=mapping, for_monitoring=False)
    assert report["duplicates_removed"] == 2
    assert report["cells_imputed"] == 30
    assert len(cleaned) == 600
    assert "LoginAttempts" in report["fitted_values"]
    assert report["fitted_values"]["Channel"] == "UNKNOWN"

    # Replay the EXACT same cleansing config during monitoring on a file WITHOUT label column!
    frozen_config = {**config, "fitted_values": report["fitted_values"]}
    mon_raw = raw.drop(columns=["is_fraud", "pattern"]).copy()
    monitored = map_for_monitoring(mon_raw, mapping, cleansing_config=frozen_config)
    assert monitored.report["cleansing"]["duplicates_removed"] == 2
    assert monitored.report["cleansing"]["cells_imputed"] == 30
    assert monitored.report["accepted"] == 600
    assert (monitored.frame["channel"] == "UNKNOWN").sum() == 15


def test_api_eda_cleansing_and_monitoring_consistency(
    client: TestClient, db: Session, auth_headers: Callable[[UserRole], dict[str, str]]
) -> None:
    analyst = auth_headers(UserRole.ROLE_ANALYST)
    mlro = auth_headers(UserRole.ROLE_MLRO)
    data_ops = auth_headers(UserRole.ROLE_DATA_OPS)

    raw_bytes = _make_multiweek_aml_dataset(1500, seed=71, with_defects=True)
    up = client.post("/lab/datasets", headers=analyst,
                     files={"file": ("eda_cleanse.csv", raw_bytes, "text/csv")})
    assert up.status_code == 201, up.text
    ds = up.json()
    assert ds["has_eda"] is True

    s = ds["suggestion"]
    mapped = client.post(f"/lab/datasets/{ds['id']}/mapping", headers=analyst, json={
        "fields": s["fields"], "label_column": s["label_column"], "positive_values": s["positive_values"],
        "category_column": s["category_column"], "date_format": s["date_format"],
    })
    assert mapped.status_code == 200, mapped.text

    # Fetch EDA endpoint
    eda_resp = client.get(f"/lab/datasets/{ds['id']}/eda", headers=analyst)
    assert eda_resp.status_code == 200, eda_resp.text
    eda_body = eda_resp.json()
    assert eda_body["eda"]["duplicate_rows"] == 2
    assert eda_body["eda"]["imbalance"]["severity"] in {"BALANCED", "MODERATE", "HIGH", "EXTREME"}
    assert eda_body["eda"]["readiness"]["version"] == "ml_data_readiness_v1"

    # Save cleansing configuration
    cleanse_resp = client.post(f"/lab/datasets/{ds['id']}/cleansing", headers=analyst, json={
        "drop_duplicates": True,
        "column_actions": {"LoginAttempts": "median", "Channel": "UNKNOWN"},
        "context_type": "FRAUD",
    })
    assert cleanse_resp.status_code == 200, cleanse_resp.text
    cleanse_body = cleanse_resp.json()
    assert cleanse_body["cleansing_report"]["duplicates_removed"] == 2
    assert cleanse_body["cleansing_report"]["cells_imputed"] == 30
    assert cleanse_body["dataset"]["cleansing_config"]["fitted_values"]["Channel"] == "UNKNOWN"
    assert cleanse_body["dataset"]["validation"]["quarantined"] == 0

    # Verify DB columns populated directly on LabDataset
    db_ds = db.get(LabDataset, ds["id"])
    assert db_ds.eda_report is not None
    assert db_ds.cleansing_config["drop_duplicates"] is True
    assert db_ds.context_type == "FRAUD"
    assert db.scalar(select(AuditLog).where(AuditLog.action == "LAB_DATASET_CLEANSED")) is not None

    # Train -> save -> approve -> monitor replays cleansing_snapshot automatically!
    trained = client.post(f"/lab/datasets/{ds['id']}/runs", headers=analyst, json={
        "context_type": "FRAUD",
        "feature_groups": [g["key"] for g in FEATURE_GROUPS if g["default"]],
        "models": ["lightgbm"],
        "train_share": 0.7,
    })
    assert trained.status_code == 201, trained.text
    run = trained.json()

    # Cleansing cannot be altered once training locked the protocol (409).
    refused = client.post(f"/lab/datasets/{ds['id']}/cleansing", headers=analyst, json={
        "drop_duplicates": False, "column_actions": {},
    })
    assert refused.status_code == 409

    lgb = run["results"]["models"][0]
    saved = client.post(f"/lab/runs/{run['id']}/save", headers=analyst, json={
        "model_key": "lightgbm", "threshold_index": lgb["default_index"],
    })
    assert saved.status_code == 200, saved.text
    vid = saved.json()["model_version_id"]
    mv = db.get(ModelVersion, vid)
    assert mv.model_card["training_data"]["cleansing_snapshot"]["drop_duplicates"] is True

    assert client.post(f"/lab/models/{vid}/submit", headers=analyst,
                       json={"justification": "Model dengan cleansing otomatis terverifikasi."}).status_code == 200
    assert client.post(f"/lab/models/{vid}/approve", headers=mlro,
                       json={"note": "Disetujui bersama snapshot cleansing untuk monitoring.", "model_alerts": True}).status_code == 200

    # Monitor a fresh file WITH missing values and exact duplicates (and NO label column)
    fresh_df = pd.read_csv(io.BytesIO(_make_multiweek_aml_dataset(400, seed=88, with_defects=True)), dtype=str, keep_default_na=False)
    fresh_df = fresh_df.drop(columns=["is_fraud", "pattern"])
    buf = io.StringIO()
    fresh_df.to_csv(buf, index=False)
    mon = client.post(f"/lab/datasets/{ds['id']}/monitor", headers=data_ops,
                      files={"file": ("fresh_dirty.csv", buf.getvalue().encode("utf-8"), "text/csv")})
    assert mon.status_code == 200, mon.text
    mon_body = mon.json()
    # Duplicates were cleanly dropped and missing Channel/LoginAttempts imputed before ingestion -> 0 quarantined!
    assert mon_body["quarantined"] == 0
    assert mon_body["accepted"] == 400
    assert mon_body["mapping_report"]["cleansing"]["duplicates_removed"] == 2
    assert mon_body["mapping_report"]["cleansing"]["cells_imputed"] == 30
