"""Centralized train-only preprocessing and class-imbalance handling for Model Lab.

All transformers (categorical encoder, numeric imputation medians, and numeric
scaler) are fitted strictly on the Training partition (70%), serialized as pure
JSON (never pickle), hashed into the model definition_hash, and replayed
identically on Validation, Testing, and Monitoring/Inference.
"""

from __future__ import annotations

import math
import re
from typing import Any, Literal

import numpy as np
import pandas as pd

PREPROCESSING_VERSION = "lab_preprocess_v1"
CAT_ENCODER_VERSION = "lab_cat_v1"
MAX_ONE_HOT_CATEGORIES = 12

CategoricalEncoding = Literal["frequency", "one_hot"]
ScalerKind = Literal["standard", "robust", "minmax", "none"]
ImbalanceStrategy = Literal["none", "class_weight", "smote", "undersampling"]

CATEGORICAL_ENCODINGS: tuple[dict[str, Any], ...] = (
    {
        "key": "frequency",
        "label": "Frequency Encoding",
        "description": "Mengkodekan kategori (kanal/jenis transaksi/negara lawan) berdasarkan proporsi kemunculan pada data Training.",
        "default": True,
    },
    {
        "key": "one_hot",
        "label": "One-Hot Encoding",
        "description": "Mengubah tiap kategori utama (maks. 12 kategori dari Training) menjadi kolom biner 0/1 terpisah.",
        "default": False,
    },
)

SCALERS: tuple[dict[str, Any], ...] = (
    {
        "key": "standard",
        "label": "StandardScaler (Z-Score)",
        "description": "Menstandarisasi fitur numerik ke mean 0 dan standar deviasi 1 berdasarkan data Training. Disarankan untuk Logistic Regression & SMOTE.",
        "default": True,
    },
    {
        "key": "robust",
        "label": "RobustScaler (Median & IQR)",
        "description": "Menskalakan fitur menggunakan median dan IQR (Q75 − Q25) dari data Training; lebih tahan terhadap nominal outlier.",
        "default": False,
    },
    {
        "key": "minmax",
        "label": "MinMaxScaler (0–1)",
        "description": "Menskalakan fitur numerik ke rentang 0 hingga 1 berdasarkan nilai minimum dan maksimum Training.",
        "default": False,
    },
    {
        "key": "none",
        "label": "Tanpa Scaling (None)",
        "description": "Mempertahankan nilai numerik asli tanpa transformasi skala (umum digunakan untuk baseline model berbasis pohon).",
        "default": False,
    },
)

IMBALANCE_STRATEGIES: tuple[dict[str, Any], ...] = (
    {
        "key": "class_weight",
        "label": "Class Weight (Balanced)",
        "description": "Memberi bobot penalti lebih tinggi pada kelas minoritas saat training tanpa mengubah jumlah baris data.",
        "default": True,
    },
    {
        "key": "smote",
        "label": "SMOTE (Oversampling)",
        "description": "Mensintesis contoh minoritas baru berbasis k-NN hanya pada data Training agar rasio kelas seimbang 1:1.",
        "default": False,
    },
    {
        "key": "undersampling",
        "label": "Random Undersampling",
        "description": "Mengurangi sampel kelas mayoritas secara acak hanya pada data Training agar seimbang 1:1 dengan minoritas.",
        "default": False,
    },
    {
        "key": "none",
        "label": "Tanpa Penanganan (None)",
        "description": "Melatih model pada distribusi kelas asli tanpa pembobotan maupun resampling.",
        "default": False,
    },
)

CATEGORICAL_ENCODING_KEYS = frozenset(item["key"] for item in CATEGORICAL_ENCODINGS)
SCALER_KEYS = frozenset(item["key"] for item in SCALERS)
IMBALANCE_STRATEGY_KEYS = frozenset(item["key"] for item in IMBALANCE_STRATEGIES)

_CATEGORICAL_SOURCES: tuple[tuple[str, str, str], ...] = (
    ("channel", "CAT_CHANNEL", "Kanal"),
    ("transaction_type", "CAT_TXN_TYPE", "Jenis transaksi"),
    ("counterparty_country", "CAT_COUNTRY", "Negara lawan"),
)


def _safe_token(raw: str, used: set[str]) -> str:
    token = re.sub(r"[^A-Za-z0-9]+", "_", raw.strip().upper()).strip("_")[:24] or "VAL"
    candidate = token
    suffix = 2
    while candidate in used:
        candidate = f"{token}_{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def _clean_series(frame: pd.DataFrame, column: str) -> pd.Series:
    if column not in frame.columns:
        return pd.Series("", index=frame.index, dtype="string")
    return frame[column].astype("string").fillna("").str.strip().str.upper()


def fit_categorical_encoder(
    train_frame: pd.DataFrame,
    method: CategoricalEncoding,
    *,
    include_channel: bool = True,
) -> dict[str, Any]:
    """Fit categorical encoder strictly on the Training partition."""
    if method not in CATEGORICAL_ENCODING_KEYS:
        raise ValueError(f"Unsupported categorical encoding: {method}")

    columns: list[dict[str, Any]] = []
    frequencies: list[dict[str, Any]] = []
    feature_names: list[str] = []
    definitions: dict[str, str] = {}
    replaced_features: list[str] = []

    if not include_channel or train_frame.empty:
        return {
            "version": CAT_ENCODER_VERSION,
            "method": method,
            "columns": columns,
            "frequencies": frequencies,
            "feature_names": feature_names,
            "definitions": definitions,
            "replaced_features": replaced_features,
        }

    for source_col, prefix, label in _CATEGORICAL_SOURCES:
        series = _clean_series(train_frame, source_col)
        non_empty = series[series.ne("")]
        if source_col != "channel" and non_empty.nunique() < 2:
            continue
        if source_col == "channel" and non_empty.empty:
            continue

        if method == "one_hot":
            if source_col == "channel":
                replaced_features.append("CHANNEL_TRAIN_FREQUENCY")
            counts = non_empty.value_counts()
            top_values = sorted(counts.head(MAX_ONE_HOT_CATEGORIES).index.tolist())
            used_tokens: set[str] = set()
            cat_map: dict[str, str] = {}
            for val in top_values:
                feat = f"{prefix}_{_safe_token(str(val), used_tokens)}"
                cat_map[str(val)] = feat
                feature_names.append(feat)
                definitions[feat] = f"One-hot indicator (1/0) untuk {label} = '{val}' (dipelajari dari Training)."
            other_feat = f"{prefix}_OTHER"
            feature_names.append(other_feat)
            definitions[other_feat] = f"One-hot indicator (1/0) untuk {label} di luar kategori utama Training."
            columns.append({
                "source": source_col,
                "prefix": prefix,
                "categories": cat_map,
                "other_feature": other_feat,
            })
        else:
            # Frequency encoding: `channel` is already computed as CHANNEL_TRAIN_FREQUENCY
            # by behavioral/features.py; encode extra populated categorical columns here.
            if source_col == "channel":
                continue
            counts = non_empty.value_counts()
            total = float(len(train_frame)) or 1.0
            freq_map = {str(k): float(v / total) for k, v in sorted(counts.items())}
            feat = f"{prefix}_FREQ"
            feature_names.append(feat)
            definitions[feat] = f"Frekuensi kemunculan {label} pada data Training (0 untuk kategori baru)."
            frequencies.append({
                "source": source_col,
                "feature": feat,
                "map": freq_map,
            })

    return {
        "version": CAT_ENCODER_VERSION,
        "method": method,
        "columns": columns,
        "frequencies": frequencies,
        "feature_names": feature_names,
        "definitions": definitions,
        "replaced_features": replaced_features,
    }


def encoded_feature_names(vocabulary: dict[str, Any] | None) -> list[str]:
    if not isinstance(vocabulary, dict):
        return []
    enc = vocabulary.get("categorical_encoder")
    if not isinstance(enc, dict):
        return []
    names = enc.get("feature_names")
    return list(names) if isinstance(names, list) else []


def categorical_feature_definition(code: str, vocabulary: dict[str, Any] | None = None) -> str:
    if isinstance(vocabulary, dict):
        enc = vocabulary.get("categorical_encoder")
        if isinstance(enc, dict):
            defs = enc.get("definitions") or {}
            if code in defs:
                return str(defs[code])
    if code.startswith("CAT_CHANNEL_"):
        suffix = code.removeprefix("CAT_CHANNEL_")
        return f"Indikator one-hot kanal transaksi ({suffix})."
    if code.startswith("CAT_TXN_TYPE_"):
        suffix = code.removeprefix("CAT_TXN_TYPE_")
        return (
            "Frekuensi jenis transaksi pada data Training."
            if suffix == "FREQ"
            else f"Indikator one-hot jenis transaksi ({suffix})."
        )
    if code.startswith("CAT_COUNTRY_"):
        suffix = code.removeprefix("CAT_COUNTRY_")
        return (
            "Frekuensi negara lawan transaksi pada data Training."
            if suffix == "FREQ"
            else f"Indikator one-hot negara lawan transaksi ({suffix})."
        )
    return ""


def apply_categorical_encoder(
    raw_prepared: pd.DataFrame,
    out_frame: pd.DataFrame,
    encoder: dict[str, Any],
    *,
    unit: str = "FRAUD",
) -> pd.DataFrame:
    """Attach train-fitted categorical features onto `out_frame`."""
    if not encoder or not encoder.get("feature_names"):
        return out_frame

    if unit.upper() == "FRAUD":
        # Align by transaction_ref so row order never drifts.
        ref_index = raw_prepared["transaction_ref"]
        aligned_refs = out_frame["transaction_ref"]
        for spec in encoder.get("columns") or []:
            vals = _clean_series(raw_prepared, spec["source"])
            vals.index = ref_index
            mapped = aligned_refs.map(vals).fillna("")
            known = set((spec.get("categories") or {}).keys())
            for cat_val, feat_name in (spec.get("categories") or {}).items():
                out_frame[feat_name] = mapped.eq(cat_val).astype(float)
            other_feat = spec.get("other_feature")
            if other_feat:
                out_frame[other_feat] = (mapped.ne("") & ~mapped.isin(known)).astype(float)
        for spec in encoder.get("frequencies") or []:
            vals = _clean_series(raw_prepared, spec["source"])
            vals.index = ref_index
            mapped = aligned_refs.map(vals).fillna("")
            fmap = spec.get("map") or {}
            out_frame[spec["feature"]] = mapped.map(fmap).fillna(0.0).astype(float)
    else:
        # AML account-week unit: compute weekly share per category / mean frequency.
        starts = raw_prepared.transaction_date.dt.tz_localize(None).dt.to_period("W-SUN").dt.start_time.dt.tz_localize("UTC")
        week_end = starts + pd.Timedelta(days=7) - pd.Timedelta(seconds=1)
        work = pd.DataFrame({"account_number": raw_prepared["account_number"], "as_of": week_end})
        idx = pd.MultiIndex.from_frame(out_frame[["account_number", "as_of"]])
        for spec in encoder.get("columns") or []:
            vals = _clean_series(raw_prepared, spec["source"])
            known = set((spec.get("categories") or {}).keys())
            for cat_val, feat_name in (spec.get("categories") or {}).items():
                work["_ind"] = vals.eq(cat_val).astype(float)
                share = work.groupby(["account_number", "as_of"])["_ind"].mean()
                out_frame[feat_name] = share.reindex(idx).fillna(0.0).to_numpy(dtype=float)
            other_feat = spec.get("other_feature")
            if other_feat:
                work["_ind"] = (vals.ne("") & ~vals.isin(known)).astype(float)
                share = work.groupby(["account_number", "as_of"])["_ind"].mean()
                out_frame[other_feat] = share.reindex(idx).fillna(0.0).to_numpy(dtype=float)
        for spec in encoder.get("frequencies") or []:
            vals = _clean_series(raw_prepared, spec["source"])
            fmap = spec.get("map") or {}
            work["_freq"] = vals.map(fmap).fillna(0.0).astype(float)
            mean_freq = work.groupby(["account_number", "as_of"])["_freq"].mean()
            out_frame[spec["feature"]] = mean_freq.reindex(idx).fillna(0.0).to_numpy(dtype=float)
    return out_frame


def fit_preprocessing(
    X_train: pd.DataFrame,
    *,
    features: list[str],
    categorical_encoding: CategoricalEncoding = "frequency",
    scaler: ScalerKind = "standard",
    categorical_encoder: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fit train-only medians and numeric scaler parameters as pure JSON."""
    if categorical_encoding not in CATEGORICAL_ENCODING_KEYS:
        raise ValueError(f"Unsupported categorical encoding: {categorical_encoding}")
    if scaler not in SCALER_KEYS:
        raise ValueError(f"Unsupported scaler: {scaler}")
    if not features:
        raise ValueError("Preprocessing requires at least one feature")

    arr = X_train.loc[:, features].to_numpy(dtype=float)
    if np.isinf(arr).any():
        raise ValueError("Infinite values encountered while fitting preprocessing")

    medians = np.array([float(np.nanmedian(col)) if np.isfinite(col).any() else 0.0 for col in arr.T], dtype=float)
    filled = np.where(np.isnan(arr), medians, arr)

    if scaler == "standard":
        center = filled.mean(axis=0)
        scale = filled.std(axis=0)
        scale = np.where(np.isfinite(scale) & (scale > 0), scale, 1.0)
    elif scaler == "robust":
        center = np.median(filled, axis=0)
        q75 = np.percentile(filled, 75, axis=0)
        q25 = np.percentile(filled, 25, axis=0)
        iqr = q75 - q25
        fallback_std = filled.std(axis=0)
        scale = np.where(np.isfinite(iqr) & (iqr > 0), iqr,
                         np.where(np.isfinite(fallback_std) & (fallback_std > 0), fallback_std, 1.0))
    elif scaler == "minmax":
        vmin = filled.min(axis=0)
        vmax = filled.max(axis=0)
        span = vmax - vmin
        center = vmin
        scale = np.where(np.isfinite(span) & (span > 0), span, 1.0)
    else:  # "none"
        center = np.zeros(len(features), dtype=float)
        scale = np.ones(len(features), dtype=float)

    return {
        "version": PREPROCESSING_VERSION,
        "categorical_encoding": categorical_encoding,
        "scaler": scaler,
        "features": list(features),
        "medians": [float(v) for v in medians],
        "center": [float(v) for v in center],
        "scale": [float(v) for v in scale],
        "categorical_encoder": categorical_encoder,
    }


def validate_preprocessing(spec: Any, expected_features: list[str]) -> None:
    """Validate serialized preprocessing parameters before inference."""
    if not isinstance(spec, dict) or spec.get("version") != PREPROCESSING_VERSION:
        raise ValueError("Invalid or unsupported lab preprocessing version")
    if spec.get("categorical_encoding") not in CATEGORICAL_ENCODING_KEYS:
        raise ValueError("Invalid lab categorical encoding")
    if spec.get("scaler") not in SCALER_KEYS:
        raise ValueError("Invalid lab scaler")
    if spec.get("features") != expected_features:
        raise ValueError("Preprocessing features do not match model features")
    n = len(expected_features)
    for key in ("medians", "center", "scale"):
        try:
            vals = np.asarray(spec.get(key), dtype=float)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Invalid lab preprocessing {key}") from exc
        if vals.shape != (n,) or not np.isfinite(vals).all():
            raise ValueError(f"Invalid lab preprocessing {key}")
        if key == "scale" and np.any(vals <= 0):
            raise ValueError("Lab preprocessing scales must be strictly positive")


def transform_numeric(
    frame: pd.DataFrame,
    spec: dict[str, Any] | None,
    *,
    impute_if_none: bool = False,
) -> pd.DataFrame:
    """Apply train-fitted imputation and scaling to a feature DataFrame."""
    if spec is None:
        return frame
    features = spec["features"]
    arr = frame.loc[:, features].to_numpy(dtype=float)
    if np.isinf(arr).any():
        raise ValueError("Infinite feature values are not valid model input")
    medians = np.asarray(spec["medians"], dtype=float)
    scaler = spec["scaler"]
    if scaler == "none":
        out = np.where(np.isnan(arr), medians, arr) if impute_if_none else arr
    else:
        center = np.asarray(spec["center"], dtype=float)
        scale = np.asarray(spec["scale"], dtype=float)
        filled = np.where(np.isnan(arr), medians, arr)
        out = (filled - center) / scale
    return pd.DataFrame(out, index=frame.index, columns=features)


def diagnose_imbalance(positives: int, negatives: int) -> dict[str, Any]:
    """Compute class imbalance ratio, severity tier, and recommended strategy."""
    pos = max(int(positives), 0)
    neg = max(int(negatives), 0)
    total = pos + neg
    rate = (pos / total) if total else 0.0
    ratio = round(neg / pos, 2) if pos > 0 else None
    ratio_label = f"1 : {ratio:,.1f}" if ratio is not None else "0 positif"

    if total == 0 or pos == 0 or neg == 0:
        severity = "EXTREME"
        severity_label = "Satu kelas saja"
        recommended = "none"
        reason = "Dataset tidak memiliki kedua kelas (positif & negatif)."
    elif rate >= 0.20:
        severity = "BALANCED"
        severity_label = "Seimbang"
        recommended = "none"
        reason = "Proporsi kelas positif ≥ 20%; distribusi relatif seimbang sehingga tidak memerlukan resampling."
    elif rate >= 0.05:
        severity = "MODERATE"
        severity_label = "Ketidakseimbangan sedang"
        recommended = "class_weight"
        reason = "Proporsi positif 5%–20%; Class Weight (balanced) efektif tanpa mengubah distribusi sampel asli."
    elif rate >= 0.01:
        severity = "HIGH"
        severity_label = "Ketidakseimbangan tinggi"
        recommended = "smote" if pos >= 6 else "class_weight"
        reason = (
            "Proporsi positif 1%–5%; SMOTE (atau Class Weight) disarankan untuk membantu model mengenali pola minoritas pada Training."
            if pos >= 6
            else "Sampel positif sangat sedikit (< 6); gunakan Class Weight alih-alih SMOTE."
        )
    else:
        severity = "EXTREME"
        severity_label = "Ketidakseimbangan ekstrem"
        recommended = "smote" if pos >= 6 else "class_weight"
        reason = (
            "Proporsi positif < 1%; SMOTE (dengan scaler aktif) atau Class Weight disarankan agar model tidak bias ke kelas mayoritas."
            if pos >= 6
            else "Sampel positif sangat sedikit (< 6); gunakan Class Weight alih-alih SMOTE."
        )

    return {
        "positives": pos,
        "negatives": neg,
        "total": total,
        "positive_rate": round(rate, 6),
        "imbalance_ratio": ratio,
        "ratio_label": ratio_label,
        "severity": severity,
        "severity_label": severity_label,
        "recommended_strategy": recommended,
        "recommendation_reason": reason,
    }


def _class_snapshot(y: np.ndarray) -> dict[str, Any]:
    pos = int((y == 1).sum())
    neg = int((y == 0).sum())
    total = pos + neg
    return {
        "rows": total,
        "positives": pos,
        "negatives": neg,
        "positive_rate": round(pos / total, 6) if total else 0.0,
        "imbalance_ratio": round(neg / pos, 2) if pos > 0 else None,
    }


def _fallback_smote(X: np.ndarray, y: np.ndarray, *, k_neighbors: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic scikit-learn/NumPy SMOTE fallback when imbalanced-learn is absent in runtime."""
    from sklearn.neighbors import NearestNeighbors

    rng = np.random.default_rng(seed)
    classes, counts = np.unique(y, return_counts=True)
    min_idx = int(np.argmin(counts))
    maj_idx = int(np.argmax(counts))
    min_class, min_count = classes[min_idx], int(counts[min_idx])
    n_to_generate = int(counts[maj_idx]) - min_count
    if n_to_generate <= 0:
        return X, y
    X_min = X[y == min_class]
    nn = NearestNeighbors(n_neighbors=k_neighbors + 1).fit(X_min)
    neighbors = nn.kneighbors(X_min, return_distance=False)[:, 1:]
    base_indices = rng.integers(0, min_count, size=n_to_generate)
    nn_choices = rng.integers(0, k_neighbors, size=n_to_generate)
    neighbor_indices = neighbors[base_indices, nn_choices]
    alphas = rng.random(size=(n_to_generate, 1))
    synthetic = X_min[base_indices] + alphas * (X_min[neighbor_indices] - X_min[base_indices])
    return np.vstack([X, synthetic]), np.concatenate([y, np.full(n_to_generate, min_class, dtype=y.dtype)])


def _fallback_undersample(X: pd.DataFrame, y: np.ndarray, *, seed: int) -> tuple[pd.DataFrame, np.ndarray]:
    """Deterministic random undersampling fallback when imbalanced-learn is absent in runtime."""
    rng = np.random.default_rng(seed)
    classes, counts = np.unique(y, return_counts=True)
    min_count = int(counts.min())
    keep_indices = []
    for cls in classes:
        cls_idx = np.flatnonzero(y == cls)
        chosen = np.sort(rng.choice(cls_idx, size=min_count, replace=False)) if len(cls_idx) > min_count else cls_idx
        keep_indices.append(chosen)
    selected = np.sort(np.concatenate(keep_indices))
    return X.iloc[selected].reset_index(drop=True), y[selected]


def resample_training(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    *,
    strategy: ImbalanceStrategy,
    medians: list[float],
    seed: int,
) -> tuple[pd.DataFrame, np.ndarray, dict[str, Any]]:
    """Apply imbalanced-data resampling strictly to (X_train, y_train)."""
    if strategy not in IMBALANCE_STRATEGY_KEYS:
        raise ValueError(f"Strategi imbalanced data tidak dikenal: {strategy}")

    before = _class_snapshot(y_train)
    diagnosis = diagnose_imbalance(before["positives"], before["negatives"])

    if strategy in ("none", "class_weight"):
        return X_train, y_train, {
            "strategy": strategy,
            "applied_to": "supervised_train_only",
            "train_before": before,
            "train_after": before,
            "severity": diagnosis["severity"],
            "severity_label": diagnosis["severity_label"],
            "recommended_strategy": diagnosis["recommended_strategy"],
            "recommendation_reason": diagnosis["recommendation_reason"],
            "note": (
                "Class weight diterapkan pada model supervised saat training (Validation & Testing tetap distribusi asli)."
                if strategy == "class_weight"
                else "Tidak ada resampling maupun pembobotan kelas."
            ),
        }

    minority_count = min(before["positives"], before["negatives"])
    if before["positives"] == before["negatives"]:
        return X_train, y_train, {
            "strategy": strategy,
            "applied_to": "supervised_train_only",
            "train_before": before,
            "train_after": before,
            "severity": diagnosis["severity"],
            "severity_label": diagnosis["severity_label"],
            "recommended_strategy": diagnosis["recommended_strategy"],
            "recommendation_reason": diagnosis["recommendation_reason"],
            "note": "Distribusi kelas Training sudah 1:1; resampling dilewati.",
        }

    if strategy == "smote":
        if minority_count < 2:
            raise ValueError(
                "SMOTE memerlukan minimal 2 sampel pada kelas minoritas di data Training."
            )
        arr = X_train.to_numpy(dtype=float)
        med = np.asarray(medians, dtype=float)
        filled = np.where(np.isnan(arr), med, arr)
        k_neighbors = min(5, minority_count - 1)
        try:
            from imblearn.over_sampling import SMOTE

            sampler = SMOTE(random_state=seed, k_neighbors=k_neighbors)
            X_res, y_res = sampler.fit_resample(filled, y_train.astype(int))
            engine = "imbalanced-learn"
        except ImportError:
            X_res, y_res = _fallback_smote(filled, y_train.astype(int), k_neighbors=k_neighbors, seed=seed)
            engine = "sklearn-fallback"
        X_out = pd.DataFrame(X_res, columns=X_train.columns)
        y_out = np.asarray(y_res, dtype=float)
        note = (
            f"SMOTE (k={k_neighbors}, {engine}) diterapkan hanya pada Training ({before['rows']:,} → {len(y_out):,} baris). "
            "Validation & Testing tetap distribusi asli; Isolation Forest tetap unsupervised."
        )
    else:  # "undersampling"
        if minority_count < 1:
            raise ValueError("Undersampling memerlukan minimal 1 sampel pada masing-masing kelas di Training.")
        try:
            from imblearn.under_sampling import RandomUnderSampler

            sampler = RandomUnderSampler(random_state=seed)
            X_res, y_res = sampler.fit_resample(X_train, y_train.astype(int))
            X_out = pd.DataFrame(X_res, columns=X_train.columns).reset_index(drop=True)
            y_out = np.asarray(y_res, dtype=float)
            engine = "imbalanced-learn"
        except ImportError:
            X_out, y_res = _fallback_undersample(X_train, y_train.astype(int), seed=seed)
            y_out = np.asarray(y_res, dtype=float)
            engine = "numpy-fallback"
        note = (
            f"Random Undersampling ({engine}) diterapkan hanya pada Training ({before['rows']:,} → {len(y_out):,} baris). "
            "Validation & Testing tetap distribusi asli; Isolation Forest tetap unsupervised."
        )

    after = _class_snapshot(y_out)
    return X_out, y_out, {
        "strategy": strategy,
        "applied_to": "supervised_train_only",
        "train_before": before,
        "train_after": after,
        "severity": diagnosis["severity"],
        "severity_label": diagnosis["severity_label"],
        "recommended_strategy": diagnosis["recommended_strategy"],
        "recommendation_reason": diagnosis["recommendation_reason"],
        "note": note,
    }
