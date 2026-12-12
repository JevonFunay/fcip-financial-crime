"""Fase 2 tests: centralized train-only preprocessing (encoding/scaling), imbalanced data (SMOTE/undersampling/class_weight), and inference replay."""

from __future__ import annotations

from decimal import Decimal
import copy
import json
import uuid
from collections.abc import Callable
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml.behavioral.features import FEATURE_SET_VERSION, build_features
from app.ml.lab.features import FEATURE_GROUPS
from app.ml.lab.mapping import apply_mapping, read_csv_bytes
from app.ml.lab.preprocessing import (
    PREPROCESSING_VERSION,
    diagnose_imbalance,
    fit_preprocessing,
    transform_numeric,
    validate_preprocessing,
)
from app.ml.lab.scoring import (
    ARTEFACT_LIGHTGBM,
    ARTEFACT_LOGISTIC,
    LAB_FEATURE_SET_VERSION,
    definition_hash,
    load_predictor,
    verify,
)
from app.ml.lab.trainer import LOGISTIC_FORMAT_V2, chronological_split, train_run
from app.models.enums import UserRole
from app.models.ml import MlScore, ModelVersion

from lab_helpers import make_dataset, mapping_for

ALL_GROUPS = [g["key"] for g in FEATURE_GROUPS]


@pytest.mark.parametrize("scaler", ["standard", "robust", "minmax", "none"])
def test_scalers_fit_on_train_only_and_replay_identically(scaler: str) -> None:
    raw = read_csv_bytes(make_dataset(1800, defects=False))
    mapped = apply_mapping(raw, mapping_for(raw))
    part = chronological_split(mapped.frame, 0.7)

    first = train_run(
        mapped.frame, mapped.labels, mapped.categories,
        feature_groups=ALL_GROUPS, model_keys=["logistic_regression", "lightgbm"],
        train_share=0.7, scaler=scaler, categorical_encoding="frequency",
        imbalance_strategy="class_weight",
    )
    # Perturb amounts in validation & test: scaler params fitted on train MUST NOT change!
    mutated = mapped.frame.copy()
    mutated.loc[part != "train", "amount"] = mutated.loc[part != "train", "amount"].map(lambda v: v * Decimal("50"))
    second = train_run(
        mutated, mapped.labels, mapped.categories,
        feature_groups=ALL_GROUPS, model_keys=["logistic_regression", "lightgbm"],
        train_share=0.7, scaler=scaler, categorical_encoding="frequency",
        imbalance_strategy="class_weight",
    )
    assert first.results["preprocessing"]["scaler"] == scaler
    assert first.results["preprocessing"]["center"] == second.results["preprocessing"]["center"]
    assert first.results["preprocessing"]["scale"] == second.results["preprocessing"]["scale"]
    assert first.results["preprocessing"]["medians"] == second.results["preprocessing"]["medians"]

    # Verify LabPredictor reproduces exact validation scores on raw behavioral features.
    vocab = first.results["features"]["vocabulary"]
    built = build_features(mapped.frame, "FRAUD", vocab).set_index("transaction_ref")
    aligned = built.loc[mapped.frame.transaction_ref].reset_index(drop=True)
    val_frame = aligned.loc[part == "validation"]
    for model, summary in zip(first.models, first.results["models"]):
        predictor = load_predictor(model.artefact_type, model.model_text, model.features, preprocessing=model.preprocessing)
        scores = predictor.scores(val_frame)
        assert np.isfinite(scores).all()
        default_t = model.thresholds[model.default_index]
        assert int((scores >= default_t).sum()) == summary["validation_at_default"]["flagged"]
        # Explanations preserve human-readable unscaled feature values (e.g. AMOUNT > 0).
        explanations = predictor.explain(val_frame.iloc[:4], top_n=len(model.features))
        amt_item = next(item for item in explanations[0] if item["feature"] == "AMOUNT")
        assert amt_item["value"] == pytest.approx(float(val_frame["AMOUNT"].iloc[0]))


def test_one_hot_encoding_creates_channel_columns_and_handles_unseen_at_inference() -> None:
    raw = read_csv_bytes(make_dataset(1800, defects=False))
    mapped = apply_mapping(raw, mapping_for(raw))
    outcome = train_run(
        mapped.frame, mapped.labels, mapped.categories,
        feature_groups=ALL_GROUPS, model_keys=["logistic_regression", "lightgbm"],
        train_share=0.7, categorical_encoding="one_hot", scaler="robust",
        imbalance_strategy="class_weight",
    )
    used = outcome.results["features"]["used"]
    assert "CHANNEL_TRAIN_FREQUENCY" not in used
    assert any(f.startswith("CAT_CHANNEL_") for f in used)
    assert all(outcome.results["features"]["definitions"][f] for f in used)

    # Simulate inference with a brand-new unseen channel value.
    vocab = outcome.results["features"]["vocabulary"]
    unseen_frame = mapped.frame.iloc[:20].copy()
    unseen_frame["channel"] = "CRYPTO_NEW"
    built = build_features(unseen_frame, "FRAUD", vocab)
    assert "CAT_CHANNEL_OTHER" in built.columns
    assert (built["CAT_CHANNEL_OTHER"] == 1.0).all()
    for model in outcome.models:
        predictor = load_predictor(model.artefact_type, model.model_text, model.features, preprocessing=model.preprocessing)
        scores = predictor.scores(built)
        assert scores.shape == (len(built),) and np.isfinite(scores).all()


@pytest.mark.parametrize("strategy", ["none", "class_weight", "smote", "undersampling"])
def test_imbalance_strategies_apply_to_train_only(strategy: str) -> None:
    raw = read_csv_bytes(make_dataset(2000, defects=False))
    mapped = apply_mapping(raw, mapping_for(raw))
    outcome = train_run(
        mapped.frame, mapped.labels, mapped.categories,
        feature_groups=ALL_GROUPS, model_keys=["logistic_regression", "lightgbm", "isolation_forest"],
        train_share=0.7, scaler="standard", imbalance_strategy=strategy,
    )
    imb = outcome.results["imbalance"]
    assert imb["strategy"] == strategy
    before = imb["train_before"]
    after = imb["train_after"]
    # Validation & test splits stay untouched regardless of strategy.
    assert outcome.results["split"]["validation"]["rows"] > 0
    assert outcome.results["split"]["test"]["rows"] > 0
    if strategy == "smote":
        assert after["rows"] > before["rows"]
        assert after["positives"] == after["negatives"]
    elif strategy == "undersampling":
        assert after["rows"] < before["rows"]
        assert after["positives"] == after["negatives"]
    else:
        assert after == before
    # Logistic payload records class_weight accurately.
    lr_payload = json.loads(outcome.models[0].model_text)
    assert lr_payload["format"] == LOGISTIC_FORMAT_V2
    assert lr_payload["class_weight"] == ("balanced" if strategy == "class_weight" else None)


def test_diagnose_imbalance_tiers() -> None:
    assert diagnose_imbalance(300, 700)["severity"] == "BALANCED"
    assert diagnose_imbalance(300, 700)["recommended_strategy"] == "none"
    assert diagnose_imbalance(100, 900)["severity"] == "MODERATE"
    assert diagnose_imbalance(100, 900)["recommended_strategy"] == "class_weight"
    assert diagnose_imbalance(30, 970)["severity"] == "HIGH"
    assert diagnose_imbalance(30, 970)["recommended_strategy"] == "smote"
    assert diagnose_imbalance(5, 995)["severity"] == "EXTREME"
    assert diagnose_imbalance(5, 995)["recommended_strategy"] == "class_weight"
    assert diagnose_imbalance(10, 1990)["severity"] == "EXTREME"
    assert diagnose_imbalance(10, 1990)["recommended_strategy"] == "smote"


@pytest.mark.parametrize("bad_change", [
    {"version": "wrong_v0"},
    {"scaler": "magic"},
    {"categorical_encoding": "target"},
    {"scale": [0.0]},
    {"scale": [-1.0]},
    {"center": ["not_numeric"]},
    {"features": ["OTHER"]},
])
def test_verify_refuses_tampered_preprocessing_spec(bad_change: dict) -> None:
    features = ["AMOUNT"]
    payload = {
        "format": LOGISTIC_FORMAT_V2, "pre_scaled": True, "features": features,
        "medians": [10.0], "means": [0.0], "scales": [1.0], "coef": [0.5], "intercept": -0.5,
    }
    model_text = json.dumps(payload)
    prep = {
        "version": PREPROCESSING_VERSION, "categorical_encoding": "frequency", "scaler": "standard",
        "features": features, "medians": [10.0], "center": [10.0], "scale": [2.0],
    }
    prep.update(bad_change)
    vocab = {"feature_set_version": FEATURE_SET_VERSION, "currency": "IDR", "preprocessing": prep}
    digest = definition_hash(model_text, features, vocab, 0.5)
    version = SimpleNamespace(
        id=uuid.uuid4(), version="prep-guard", unit="FRAUD", artefact_type=ARTEFACT_LOGISTIC,
        feature_set_version=LAB_FEATURE_SET_VERSION, threshold=0.5, model_text=model_text,
        definition_hash=digest,
        model_card={
            "version": "prep-guard", "artefact_type": ARTEFACT_LOGISTIC, "definition_hash": digest,
            "feature_set": {"version": LAB_FEATURE_SET_VERSION, "features": features, "vocabulary": vocab},
            "preprocessing": copy.deepcopy(prep),
            "model": {"threshold": 0.5},
        },
    )
    with pytest.raises(ValueError):
        verify(version)


def test_validate_preprocessing_refuses_nan_center() -> None:
    prep = {
        "version": PREPROCESSING_VERSION, "categorical_encoding": "frequency", "scaler": "standard",
        "features": ["AMOUNT"], "medians": [10.0], "center": [float("nan")], "scale": [2.0],
    }
    with pytest.raises(ValueError, match="center"):
        validate_preprocessing(prep, ["AMOUNT"])


@pytest.mark.parametrize("strategy", ["smote", "undersampling"])
def test_resampling_fallback_works_when_imblearn_is_unavailable(monkeypatch, strategy: str) -> None:
    import sys
    from app.ml.lab.preprocessing import resample_training

    monkeypatch.setitem(sys.modules, "imblearn", None)
    monkeypatch.setitem(sys.modules, "imblearn.over_sampling", None)
    monkeypatch.setitem(sys.modules, "imblearn.under_sampling", None)

    rng = np.random.default_rng(7)
    X = pd.DataFrame({"f1": rng.normal(size=100), "f2": rng.normal(size=100)})
    y = np.array([1.0] * 15 + [0.0] * 85)
    X_res, y_res, meta = resample_training(X, y, strategy=strategy, medians=[0.0, 0.0], seed=42)
    assert int((y_res == 1).sum()) == int((y_res == 0).sum())
    assert len(X_res) == len(y_res)
    assert meta["train_after"]["positives"] == meta["train_after"]["negatives"]
    assert "fallback" in meta["note"]


def test_api_end_to_end_one_hot_robust_smote_train_approve_and_monitor(
    client: TestClient, db: Session, auth_headers: Callable[[UserRole], dict[str, str]]
) -> None:
    analyst = auth_headers(UserRole.ROLE_ANALYST)
    mlro = auth_headers(UserRole.ROLE_MLRO)
    data_ops = auth_headers(UserRole.ROLE_DATA_OPS)

    opts = client.get("/lab/options", headers=analyst).json()
    assert {x["key"] for x in opts["categorical_encodings"]} == {"frequency", "one_hot"}
    assert {x["key"] for x in opts["scalers"]} == {"standard", "robust", "minmax", "none"}
    assert {x["key"] for x in opts["imbalance_strategies"]} == {"class_weight", "smote", "undersampling", "none"}

    up = client.post("/lab/datasets", headers=analyst,
                     files={"file": ("fase2.csv", make_dataset(2000, seed=42), "text/csv")})
    assert up.status_code == 201, up.text
    ds = up.json()
    s = ds["suggestion"]
    mapped = client.post(f"/lab/datasets/{ds['id']}/mapping", headers=analyst, json={
        "fields": s["fields"], "label_column": s["label_column"], "positive_values": s["positive_values"],
        "category_column": s["category_column"], "date_format": s["date_format"],
    })
    assert mapped.status_code == 200, mapped.text
    assert mapped.json()["imbalance"]["severity"] in {"BALANCED", "MODERATE", "HIGH", "EXTREME"}

    trained = client.post(f"/lab/datasets/{ds['id']}/runs", headers=analyst, json={
        "feature_groups": ALL_GROUPS,
        "models": ["logistic_regression", "lightgbm"],
        "train_share": 0.7,
        "categorical_encoding": "one_hot",
        "scaler": "robust",
        "imbalance_strategy": "smote",
    })
    assert trained.status_code == 201, trained.text
    run = trained.json()
    assert run["results"]["preprocessing"]["categorical_encoding"] == "one_hot"
    assert run["results"]["preprocessing"]["scaler"] == "robust"
    assert run["results"]["imbalance"]["strategy"] == "smote"
    assert run["results"]["imbalance"]["train_after"]["positives"] == run["results"]["imbalance"]["train_after"]["negatives"]

    lgb_summary = next(m for m in run["results"]["models"] if m["key"] == "lightgbm")
    saved = client.post(f"/lab/runs/{run['id']}/save", headers=analyst, json={
        "model_key": "lightgbm", "threshold_index": lgb_summary["default_index"],
    })
    assert saved.status_code == 200, saved.text
    vid = saved.json()["model_version_id"]

    # Check stored model card has preprocessing & imbalance metadata.
    mv = db.get(ModelVersion, vid)
    assert mv.model_card["preprocessing"]["scaler"] == "robust"
    assert mv.model_card["preprocessing"]["categorical_encoding"] == "one_hot"
    assert mv.model_card["imbalance"]["strategy"] == "smote"

    # Submit, approve, and run monitoring on fresh data -> verifies full inference replay!
    assert client.post(f"/lab/models/{vid}/submit", headers=analyst,
                       json={"justification": "Model SMOTE + RobustScaler + One-Hot stabil di Val & Test."}).status_code == 200
    assert client.post(f"/lab/models/{vid}/approve", headers=mlro,
                       json={"note": "Disetujui untuk pengujian monitoring Fase 2.", "model_alerts": True}).status_code == 200

    mon = client.post(f"/lab/datasets/{ds['id']}/monitor", headers=data_ops,
                      files={"file": ("fresh_fase2.csv", make_dataset(1200, seed=99), "text/csv")})
    assert mon.status_code == 200, mon.text
    body = mon.json()
    assert body["models"][0]["model_version"] == saved.json()["version"]
    assert body["models"][0]["units_scored"] == body["accepted"]
    scores = db.scalars(select(MlScore).where(MlScore.model_version_id == vid)).all()
    assert scores and all(sc.contributions for sc in scores)
    listed = client.get("/ml/scores", headers=data_ops, params={"unit": "FRAUD"}).json()
    assert all(c["definition"] for c in listed["items"][0]["contributions"])
