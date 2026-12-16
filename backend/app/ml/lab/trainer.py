"""Train, score and compare the lab's candidate models on one mapped dataset.

Protocol (fixed in this prototype, recorded in every result):

- Chronological split: the earliest `train_share` of rows train, the next half
  of the remainder validates, the latest rows test. Later data never trains a
  model that is judged on earlier data.
- Supervised models see labels from the training rows only; LightGBM's early
  stopping and every model's default threshold use the validation rows.
- Isolation Forest never sees a label: labels are used only to pick its default
  threshold on validation and to measure it, like the others.
- Test rows are scored after fitting and threshold selection are fixed on train
  and validation, so both Validation (15%) and Testing (15%) metrics can be
  compared directly per candidate algorithm for stability/overfitting checks
  without leaking test labels into training or threshold selection.

Artefacts are text (JSON / LightGBM text), never pickle, like the rest of FCIP.
"""

from __future__ import annotations

import json
import math
import time
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.ml.behavioral.model import fit_model, predict_model
from app.ml.lab.features import (
    ContextType,
    build_matrix,
    definition,
    normalize_context_type,
    selected_features,
)
from app.ml.lab.preprocessing import (
    CATEGORICAL_ENCODING_KEYS,
    IMBALANCE_STRATEGY_KEYS,
    SCALER_KEYS,
    CategoricalEncoding,
    ImbalanceStrategy,
    ScalerKind,
    fit_preprocessing,
    resample_training,
    transform_numeric,
)

SEED = 20261026
MODELS: dict[str, dict] = {
    "logistic_regression": {
        "name": "Logistic Regression", "kind": "supervised", "artefact_type": "LAB_LOGISTIC_JSON",
        "description": "Model linier sederhana dan mudah dijelaskan: setiap fitur punya satu bobot.",
        "score_kind": "supervised_probability", "default": True,
    },
    "lightgbm": {
        "name": "LightGBM", "kind": "supervised", "artefact_type": "LAB_LIGHTGBM_TEXT",
        "description": "Gradient boosting pohon keputusan; biasanya paling akurat untuk data tabular.",
        "score_kind": "supervised_probability", "default": True,
    },
    "isolation_forest": {
        "name": "Isolation Forest", "kind": "unsupervised", "artefact_type": "LAB_ISOLATION_FOREST_JSON",
        "description": "Tanpa label: menandai transaksi yang paling tidak biasa (pendekatan model FCIP saat ini).",
        "score_kind": "anomaly_score", "default": True,
    },
}
LOGISTIC_FORMAT = "fcip_lab_logistic_json_v1"
LOGISTIC_FORMAT_V2 = "fcip_lab_logistic_json_v2"
LIGHTGBM_PARAMS = {
    "objective": "binary", "learning_rate": 0.05, "num_leaves": 31, "min_data_in_leaf": 40,
    "feature_fraction": 0.9, "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 1.0,
    "metric": "average_precision", "verbosity": -1, "deterministic": True, "force_col_wise": True,
    "num_threads": 4,
}
LIGHTGBM_MAX_ROUNDS = 400
LIGHTGBM_EARLY_STOPPING = 40


class LabTrainingError(ValueError):
    """The run cannot be trained as configured; the message is shown to the user."""


@dataclass
class TrainedModel:
    key: str
    artefact_type: str
    model_text: str
    features: list[str]
    thresholds: list[float]
    test_curve: list[dict]
    default_index: int
    preprocessing: dict | None = None


@dataclass
class TrainingOutcome:
    results: dict
    models: list[TrainedModel]


# --- splitting ---------------------------------------------------------------------------------

EVALUATION_PROTOCOL = "open_comparison_v1"


def availability_dates(frame: pd.DataFrame) -> pd.Series:
    """Use the feature library's conservative availability, not invented order."""
    dates = pd.to_datetime(frame.transaction_date, utc=True, errors="raise")
    precision = frame.timestamp_precision.fillna("day") if "timestamp_precision" in frame else pd.Series("day", index=frame.index)
    return dates.where(precision.ne("day"), dates.dt.floor("D") + pd.Timedelta(days=1) - pd.Timedelta(nanoseconds=1))


def chronological_split(frame: pd.DataFrame, train_share: float) -> np.ndarray:
    """Keep complete timestamp groups; identifiers never determine a partition.

    Boundaries follow cumulative row targets, retaining at least one complete
    availability group in each later period. Actual row shares are reported;
    fewer than three groups are refused instead of splitting any group.
    """
    if not 0.5 <= train_share <= 0.8:
        raise LabTrainingError("Porsi data latih harus antara 50% dan 80%.")
    dates = availability_dates(frame)
    if dates.isna().any() or dates.nunique() < 3:
        raise LabTrainingError("Diperlukan setidaknya tiga waktu transaksi berbeda untuk membagi periode.")
    n = len(frame)
    n_train = min(max(int(round(n * train_share)), 1), n - 2)
    n_val = max(int(round((n - n_train) / 2)), 1)
    groups = dates.value_counts(sort=False).sort_index()
    cumulative = groups.cumsum().to_numpy()
    train_group = min(int(np.searchsorted(cumulative, n_train, side="left")), len(groups) - 3)
    validation_group = max(train_group + 1, min(int(np.searchsorted(cumulative, n_train + n_val, side="left")),
                                               len(groups) - 2))
    train_end = groups.index[train_group]
    validation_end = groups.index[validation_group]
    part = np.where(dates <= train_end, "train", np.where(dates <= validation_end, "validation", "test"))
    if any(not np.any(part == name) for name in ("train", "validation", "test")):
        raise LabTrainingError("Timestamp yang sama tidak boleh dipisah; ubah porsi latih atau tambah rentang waktu.")
    return part


def _split_summary(frame: pd.DataFrame, y: np.ndarray, mask: np.ndarray, *, reveal_labels: bool = True,
                   date_col: str = "transaction_date") -> dict:
    dates = pd.to_datetime(frame[date_col][mask], utc=True)
    available = availability_dates(frame)[mask] if date_col == "transaction_date" else dates
    result = {"rows": int(mask.sum()), "date_from": dates.min().isoformat() if len(dates) else None,
              "date_to": dates.max().isoformat() if len(dates) else None,
              "availability_from": available.min().isoformat() if len(available) else None,
              "availability_to": available.max().isoformat() if len(available) else None}
    if reveal_labels:
        result["positives"] = int(y[mask].sum())
    return result


def aggregate_aml_units(
    frame: pd.DataFrame,
    y: np.ndarray,
    categories: pd.Series | None,
) -> tuple[pd.DataFrame, np.ndarray, pd.Series | None, pd.Series]:
    """Aggregate transaction-level observations/labels to (account_number, calendar week) units.

    Matches behavioral_v1's `_aml()` UTC W-SUN week boundaries so labels and features
    align 1:1 on `(account_number, as_of)`.
    """
    tx_dates = pd.to_datetime(frame["transaction_date"], utc=True, errors="raise")
    starts = tx_dates.dt.tz_localize(None).dt.to_period("W-SUN").dt.start_time.dt.tz_localize("UTC")
    week_end = starts + pd.Timedelta(days=7) - pd.Timedelta(seconds=1)
    work = pd.DataFrame({
        "account_number": frame["account_number"].to_numpy(),
        "as_of": week_end.to_numpy(),
        "y": np.asarray(y, dtype=float),
        "category": (categories.fillna("").astype(str).str.strip().to_numpy()
                     if categories is not None else np.full(len(frame), "", dtype=object)),
    })
    grouped = work.groupby(["account_number", "as_of"], sort=True)
    units = grouped.agg(y=("y", "max")).reset_index()
    units = units.sort_values(["account_number", "as_of"], kind="stable").reset_index(drop=True)
    y_week = units["y"].to_numpy(dtype=float)

    cats_week: pd.Series | None = None
    if categories is not None:
        pos_work = work[(work["y"] == 1) & (work["category"] != "")]
        if pos_work.empty:
            cats_week = pd.Series("", index=units.index, dtype="object")
        else:
            dominant = (
                pos_work.groupby(["account_number", "as_of"])["category"]
                .agg(lambda s: s.value_counts().index[0])
            )
            idx = pd.MultiIndex.from_frame(units[["account_number", "as_of"]])
            cats_week = pd.Series(dominant.reindex(idx).fillna("").to_numpy(), index=units.index, dtype="object")

    unit_frame = pd.DataFrame({
        "account_number": units["account_number"],
        "as_of": pd.to_datetime(units["as_of"], utc=True),
        "transaction_date": pd.to_datetime(units["as_of"], utc=True),
        "timestamp_precision": "second",
    })
    return unit_frame, y_week, cats_week, week_end


def split_for_context(frame: pd.DataFrame, train_share: float, context_type: str = "FRAUD") -> tuple[np.ndarray, pd.DataFrame]:
    """Chronological partition for FRAUD (transactions) or AML (account-weeks)."""
    ctx = normalize_context_type(context_type)
    if ctx == "FRAUD":
        return chronological_split(frame, train_share), frame
    unit_frame, _, _, _ = aggregate_aml_units(frame, np.zeros(len(frame), dtype=float), None)
    try:
        parts = chronological_split(unit_frame, train_share)
    except LabTrainingError as exc:
        raise LabTrainingError(
            f"Konteks AML (agregasi akun-minggu) memerlukan minimal 3 minggu kalender berbeda: {exc}"
        ) from exc
    return parts, unit_frame


# --- models ------------------------------------------------------------------------------------

def _signed_log(a: np.ndarray) -> np.ndarray:
    return np.sign(a) * np.log1p(np.abs(a))


def train_logistic(
    X: pd.DataFrame,
    y: np.ndarray,
    seed: int = SEED,
    *,
    class_weight: str | None = "balanced",
    pre_scaled: bool = False,
    medians: list[float] | None = None,
) -> str:
    from sklearn.linear_model import LogisticRegression

    array = X.to_numpy(dtype=float)
    if pre_scaled:
        med = (
            np.asarray(medians, dtype=float)
            if medians is not None
            else np.array([float(np.nanmedian(c)) if np.isfinite(c).any() else 0.0 for c in array.T])
        )
        design = np.where(np.isnan(array), med, array)
        means = np.zeros(array.shape[1], dtype=float)
        scales = np.ones(array.shape[1], dtype=float)
        fitted = LogisticRegression(C=1.0, class_weight=class_weight, max_iter=3000, random_state=seed)
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Unknown solver options")
            fitted.fit(design, y)
        payload = {
            "format": LOGISTIC_FORMAT_V2,
            "pre_scaled": True,
            "features": list(X.columns),
            "medians": med.tolist(),
            "means": means.tolist(),
            "scales": scales.tolist(),
            "coef": fitted.coef_[0].tolist(),
            "intercept": float(fitted.intercept_[0]),
            "preprocessing": "centralized lab preprocessing (train-only fit)",
            "class_weight": class_weight,
            "C": 1.0,
            "seed": seed,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)

    med = np.array([float(np.nanmedian(c)) if np.isfinite(c).any() else 0.0 for c in array.T])
    t = _signed_log(np.where(np.isnan(array), med, array))
    means, scales = t.mean(axis=0), t.std(axis=0)
    scales[scales == 0] = 1.0
    fitted = LogisticRegression(C=1.0, class_weight=class_weight, max_iter=3000, random_state=seed)
    with warnings.catch_warnings():
        # sklearn 1.5.2 passes an option newer SciPy no longer knows; harmless.
        warnings.filterwarnings("ignore", message="Unknown solver options")
        fitted.fit((t - means) / scales, y)
    payload = {"format": LOGISTIC_FORMAT, "features": list(X.columns), "medians": med.tolist(),
               "means": means.tolist(), "scales": scales.tolist(), "coef": fitted.coef_[0].tolist(),
               "intercept": float(fitted.intercept_[0]),
               "preprocessing": "train-only median imputation; signed log1p; train-only standardisation",
               "class_weight": class_weight, "C": 1.0, "seed": seed}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)


def score_logistic(model_text: str, X: pd.DataFrame) -> np.ndarray:
    m = json.loads(model_text)
    fmt = m.get("format")
    if fmt not in (LOGISTIC_FORMAT, LOGISTIC_FORMAT_V2):
        raise ValueError("Unsupported logistic model format")
    array = X.loc[:, m["features"]].to_numpy(dtype=float)
    medians = np.asarray(m["medians"], dtype=float)
    coef = np.asarray(m["coef"], dtype=float)
    if fmt == LOGISTIC_FORMAT_V2:
        z = np.where(np.isnan(array), medians, array)
        linear = np.clip(z @ coef + float(m["intercept"]), -500.0, 500.0)
        return 1.0 / (1.0 + np.exp(-linear))
    means, scales = (np.asarray(m[k], dtype=float) for k in ("means", "scales"))
    z = (_signed_log(np.where(np.isnan(array), medians, array)) - means) / scales
    linear = np.clip(z @ coef + float(m["intercept"]), -500.0, 500.0)
    return 1.0 / (1.0 + np.exp(-linear))


def train_lightgbm(
    X: pd.DataFrame,
    y: np.ndarray,
    X_val: pd.DataFrame,
    y_val: np.ndarray,
    seed: int = SEED,
    *,
    use_class_weight: bool = True,
) -> str:
    import lightgbm as lgb

    positives = float(y.sum())
    scale_pos_weight = (len(y) - positives) / max(positives, 1.0) if use_class_weight else 1.0
    min_leaf = min(LIGHTGBM_PARAMS["min_data_in_leaf"], max(5, len(y) // 10))
    params = {**LIGHTGBM_PARAMS, "seed": seed, "scale_pos_weight": scale_pos_weight, "min_data_in_leaf": min_leaf}
    train_set = lgb.Dataset(X, label=y, free_raw_data=False)
    valid_set = lgb.Dataset(X_val, label=y_val, reference=train_set, free_raw_data=False)
    booster = lgb.train(params, train_set, num_boost_round=LIGHTGBM_MAX_ROUNDS, valid_sets=[valid_set],
                        callbacks=[lgb.early_stopping(LIGHTGBM_EARLY_STOPPING, verbose=False)])
    return booster.model_to_string(num_iteration=booster.best_iteration or None)


def score_lightgbm(model_text: str, X: pd.DataFrame) -> np.ndarray:
    import lightgbm as lgb

    booster = lgb.Booster(model_str=model_text)
    return booster.predict(X.loc[:, booster.feature_name()])


def score(model_key: str, model_text: str, X: pd.DataFrame, *, preprocessing: dict | None = None) -> np.ndarray:
    if preprocessing is not None:
        X = transform_numeric(X, preprocessing, impute_if_none=(model_key == "logistic_regression"))
    if model_key == "logistic_regression":
        return score_logistic(model_text, X)
    if model_key == "lightgbm":
        return score_lightgbm(model_text, X)
    if model_key == "isolation_forest":
        return predict_model(model_text, X)
    raise ValueError(f"Unknown model {model_key}")


def _importance(model_key: str, model_text: str, top: int = 8, vocabulary: dict | None = None,
                context_type: str = "FRAUD") -> list[dict]:
    if model_key == "logistic_regression":
        m = json.loads(model_text)
        weights = np.asarray(m["coef"], dtype=float)
        order = np.argsort(-np.abs(weights))[:top]
        total = float(np.abs(weights).sum()) or 1.0
        return [{"feature": m["features"][i], "share": float(abs(weights[i]) / total),
                 "direction": "naik" if weights[i] > 0 else "turun",
                 "definition": definition(m["features"][i], vocabulary, context_type=context_type)}
                for i in order]
    if model_key == "lightgbm":
        import lightgbm as lgb

        booster = lgb.Booster(model_str=model_text)
        gain = booster.feature_importance(importance_type="gain")
        names = booster.feature_name()
        total = float(gain.sum()) or 1.0
        order = np.argsort(-gain)[:top]
        return [{"feature": names[i], "share": float(gain[i] / total), "direction": None,
                 "definition": definition(names[i], vocabulary, context_type=context_type)} for i in order if gain[i] > 0]
    return []  # Isolation Forest: no label-based importance to report


# --- metrics -----------------------------------------------------------------------------------

def point(scores: np.ndarray, y: np.ndarray, threshold: float) -> dict:
    flagged = scores >= threshold
    tp = int((flagged & (y == 1)).sum())
    fp = int((flagged & (y == 0)).sum())
    fn = int((~flagged & (y == 1)).sum())
    tn = int((~flagged & (y == 0)).sum())
    total = tp + fp + fn + tn
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (2 * precision * recall / (precision + recall)) if precision and recall else 0.0
    accuracy = (tp + tn) / total if total else None
    return {"threshold": float(threshold), "tp": tp, "fp": fp, "fn": fn, "tn": tn, "flagged": tp + fp,
            "precision": precision, "recall": recall, "f1": f1, "accuracy": accuracy,
            "flagged_per_10k": float(10_000 * (tp + fp) / total) if total else 0.0}


def _stability(val_point: dict, test_point: dict, val_rank: dict, test_rank: dict, test_y: np.ndarray) -> dict:
    val_f1, test_f1 = val_point.get("f1"), test_point.get("f1")
    delta_f1 = round(float(val_f1 - test_f1), 4) if val_f1 is not None and test_f1 is not None else None
    val_ap, test_ap = val_rank.get("average_precision"), test_rank.get("average_precision")
    delta_pr_auc = round(float(val_ap - test_ap), 4) if val_ap is not None and test_ap is not None else None
    val_acc, test_acc = val_point.get("accuracy"), test_point.get("accuracy")
    delta_accuracy = round(float(val_acc - test_acc), 4) if val_acc is not None and test_acc is not None else None
    if not len(test_y) or test_y.min() == test_y.max():
        status, label = "INSUFFICIENT_DATA", "1 kelas pada Testing"
    else:
        deltas = [d for d in (delta_f1, delta_pr_auc) if d is not None]
        max_drop = max(deltas) if deltas else 0.0
        max_gap = max(abs(d) for d in deltas) if deltas else 0.0
        if max_drop >= 0.10:
            status, label = "OVERFIT_RISK", "Indikasi overfitting"
        elif max_gap >= 0.05:
            status, label = "MODERATE_DRIFT", "Selisih moderat"
        else:
            status, label = "STABLE", "Stabil"
    return {
        "delta_f1": delta_f1,
        "delta_pr_auc": delta_pr_auc,
        "delta_accuracy": delta_accuracy,
        "status": status,
        "label": label,
    }


def ranking(scores: np.ndarray, y: np.ndarray) -> dict:
    from sklearn.metrics import average_precision_score, roc_auc_score

    if not len(y) or y.min() == y.max():
        return {"average_precision": None, "roc_auc": None}
    return {"average_precision": float(average_precision_score(y, scores)), "roc_auc": float(roc_auc_score(y, scores))}


def best_f1_threshold(scores: np.ndarray, y: np.ndarray) -> float:
    from sklearn.metrics import precision_recall_curve

    precision, recall, thresholds = precision_recall_curve(y, scores)
    precision, recall = precision[:-1], recall[:-1]
    denominator = precision + recall
    f1 = np.divide(2 * precision * recall, denominator, out=np.zeros_like(denominator), where=denominator > 0)
    return float(thresholds[int(np.argmax(f1))])


def candidate_thresholds(val_scores: np.ndarray, default: float) -> np.ndarray:
    levels = np.unique(np.concatenate([np.linspace(0.0, 0.9, 19), np.linspace(0.9, 0.99, 19),
                                       1 - np.logspace(-2, -4, 21)]))
    return np.unique(np.concatenate([np.quantile(val_scores, levels), [default]]))


# --- the run -----------------------------------------------------------------------------------

def _category_breakdown(scores: np.ndarray, y: np.ndarray, part_categories: np.ndarray | None,
                        thresholds: np.ndarray, default: float) -> tuple[list[dict] | None, list[list[dict]] | None]:
    if part_categories is None:
        return None, None
    positive_categories = sorted({c for c in part_categories[y == 1]})
    category_masks = {value: (y == 1) & (part_categories == value) for value in positive_categories}
    flagged = scores >= default
    by_category = [{"category": value or "(kosong)", "positives": int(rows.sum()),
                    "caught": int((rows & flagged).sum())} for value, rows in category_masks.items()]
    category_curve = [[{"category": value or "(kosong)", "positives": int(rows.sum()),
                        "caught": int((rows & (scores >= threshold)).sum())}
                       for value, rows in category_masks.items()] for threshold in thresholds]
    return by_category, category_curve


def train_run(
    frame: pd.DataFrame,
    y: np.ndarray,
    categories: pd.Series | None,
    *,
    feature_groups: list[str],
    model_keys: list[str],
    train_share: float = 0.7,
    seed: int = SEED,
    evaluate_test: bool = True,
    categorical_encoding: CategoricalEncoding = "frequency",
    scaler: ScalerKind = "standard",
    imbalance_strategy: ImbalanceStrategy = "class_weight",
    context_type: ContextType = "FRAUD",
) -> TrainingOutcome:
    started = time.perf_counter()
    try:
        ctx = normalize_context_type(context_type)
    except ValueError as exc:
        raise LabTrainingError(str(exc)) from exc
    if not model_keys:
        raise LabTrainingError("Pilih minimal satu model.")
    unknown = set(model_keys) - set(MODELS)
    if unknown:
        raise LabTrainingError(f"Model tidak dikenal: {', '.join(sorted(unknown))}")
    if categorical_encoding not in CATEGORICAL_ENCODING_KEYS:
        raise LabTrainingError(f"Metode categorical encoding tidak dikenal: {categorical_encoding}")
    if scaler not in SCALER_KEYS:
        raise LabTrainingError(f"Metode scaler tidak dikenal: {scaler}")
    if imbalance_strategy not in IMBALANCE_STRATEGY_KEYS:
        raise LabTrainingError(f"Strategi imbalanced data tidak dikenal: {imbalance_strategy}")
    try:
        requested = selected_features(feature_groups, context_type=ctx)
    except ValueError as exc:
        raise LabTrainingError(str(exc)) from exc
    if not requested:
        raise LabTrainingError("Pilih minimal satu kelompok fitur.")

    if ctx == "FRAUD":
        part = chronological_split(frame, train_share)
        eval_frame = frame
        eval_y = y
        eval_categories = categories
        train_txn_mask = part == "train"
    else:
        unit_frame, eval_y, eval_categories, txn_week_end = aggregate_aml_units(frame, y, categories)
        try:
            part = chronological_split(unit_frame, train_share)
        except LabTrainingError as exc:
            raise LabTrainingError(
                f"Konteks AML (agregasi akun-minggu) memerlukan minimal 3 minggu kalender berbeda: {exc}"
            ) from exc
        eval_frame = unit_frame
        max_train_week = unit_frame.loc[part == "train", "as_of"].max()
        train_txn_mask = (txn_week_end <= max_train_week).to_numpy(dtype=bool)

    masks = {name: part == name for name in ("train", "validation", "test")}
    for name, label in (("train", "latih"), ("validation", "validasi")):
        positives = int(eval_y[masks[name]].sum())
        if positives == 0 or positives == int(masks[name].sum()):
            raise LabTrainingError(f"Data {label} harus berisi baris positif dan negatif; ubah porsi data latih "
                                   f"atau gunakan dataset dengan rentang waktu label yang lebih luas.")

    coverage = {}
    if eval_categories is not None:
        values = eval_categories.fillna("").astype(str).str.strip().to_numpy()
        coverage_parts = ("train", "validation", "test") if evaluate_test else ("train", "validation")
        for name in coverage_parts:
            present = values[masks[name] & (eval_y == 1)]
            coverage[name] = {value: int((present == value).sum()) for value in sorted(set(present)) if value}
        absent = sorted(set(coverage["validation"]) - set(coverage["train"]))
        if absent and any(MODELS[key]["kind"] == "supervised" for key in model_keys):
            raise LabTrainingError("Pola positif validasi belum ada di TRAIN: " + ", ".join(absent)
                                   + ". Tambahkan contoh pada periode latih tanpa mencampur urutan waktu.")
    feature_started = time.perf_counter()
    try:
        built, vocabulary = build_matrix(
            frame,
            train_txn_mask,
            feature_groups,
            categorical_encoding=categorical_encoding,
            context_type=ctx,
        )
    except ValueError as exc:
        raise LabTrainingError(str(exc)) from exc
    feature_seconds = time.perf_counter() - feature_started

    if ctx == "AML":
        # Align AML account-week features onto unit_frame order by (account_number, as_of).
        built_idx = built.set_index(["account_number", "as_of"])
        unit_idx = pd.MultiIndex.from_frame(eval_frame[["account_number", "as_of"]])
        matrix = built_idx.loc[unit_idx].reset_index(drop=True)
    else:
        matrix = built

    encoder = vocabulary.get("categorical_encoder")
    if isinstance(encoder, dict):
        replaced = set(encoder.get("replaced_features") or [])
        requested = [c for c in requested if c not in replaced]
        for encoded_col in encoder.get("feature_names") or []:
            if encoded_col not in requested:
                requested.append(encoded_col)

    train_matrix = matrix.loc[masks["train"], requested]
    unusable = [c for c in requested if train_matrix[c].isna().all()
                or (train_matrix[c].notna().all() and train_matrix[c].nunique() <= 1)]
    features = [c for c in requested if c not in unusable]
    if not features:
        raise LabTrainingError("Semua fitur yang dipilih kosong atau konstan di dataset ini; pilih kelompok fitur lain.")

    eval_parts = ("train", "validation", "test") if evaluate_test else ("train", "validation")
    X_raw = {name: matrix.loc[masks[name], features] for name in eval_parts}
    Y = {name: eval_y[masks[name]] for name in eval_parts}

    # Centralized preprocessing: fitted STRICTLY on Training (70%) and transformed onto Validation & Testing.
    preprocessing_spec = fit_preprocessing(
        X_raw["train"],
        features=features,
        categorical_encoding=categorical_encoding,
        scaler=scaler,
        categorical_encoder=encoder,
    )
    stored_preprocessing = {
        k: preprocessing_spec[k]
        for k in ("version", "categorical_encoding", "scaler", "features", "medians", "center", "scale")
    }
    vocabulary["preprocessing"] = stored_preprocessing
    X = {name: transform_numeric(X_raw[name], stored_preprocessing) for name in eval_parts}

    # Imbalanced-data resampling: applied STRICTLY to (X_train, Y_train) for supervised models only.
    try:
        X_sup_train, y_sup_train, imbalance_info = resample_training(
            X["train"],
            Y["train"],
            strategy=imbalance_strategy,
            medians=stored_preprocessing["medians"],
            seed=seed,
        )
    except ValueError as exc:
        raise LabTrainingError(str(exc)) from exc

    use_class_weight = imbalance_strategy == "class_weight"
    validation_categories = eval_categories[masks["validation"]].to_numpy() if eval_categories is not None else None
    test_categories = (eval_categories[masks["test"]].to_numpy()
                       if evaluate_test and eval_categories is not None else None)

    trained: list[TrainedModel] = []
    summaries: list[dict] = []
    for key in model_keys:
        spec = MODELS[key]
        model_started = time.perf_counter()
        if key == "logistic_regression":
            model_text = train_logistic(
                X_sup_train,
                y_sup_train,
                seed,
                class_weight="balanced" if use_class_weight else None,
                pre_scaled=True,
                medians=stored_preprocessing["medians"],
            )
        elif key == "lightgbm":
            model_text = train_lightgbm(
                X_sup_train,
                y_sup_train,
                X["validation"],
                Y["validation"],
                seed,
                use_class_weight=use_class_weight,
            )
        else:
            model_text, _ = fit_model(X["train"], features, seed=seed)
        # Fit, early stopping, default threshold and threshold grid strictly use train/validation only.
        val_scores = score(key, model_text, X["validation"])
        default = best_f1_threshold(val_scores, Y["validation"])
        thresholds = candidate_thresholds(val_scores, default)
        default_index = int(np.flatnonzero(thresholds == default)[0])
        val_rank = ranking(val_scores, Y["validation"])
        validation_curve = [point(val_scores, Y["validation"], t) for t in thresholds]
        validation_at_default = validation_curve[default_index]
        by_category, category_curve = _category_breakdown(
            val_scores, Y["validation"], validation_categories, thresholds, default,
        )
        summary: dict = {
            "key": key, "name": spec["name"], "kind": spec["kind"], "description": spec["description"],
            "seconds": round(time.perf_counter() - model_started, 2),
            "default_index": default_index,
            "validation_ranking": val_rank,
            "validation_at_default": validation_at_default,
            "validation_curve": validation_curve,
            "validation_by_category": by_category,
            "validation_category_curve": category_curve,
            "top_features": _importance(key, model_text, vocabulary=vocabulary, context_type=ctx),
        }
        test_curve: list[dict] = []
        if evaluate_test:
            test_scores = score(key, model_text, X["test"])
            test_rank = ranking(test_scores, Y["test"])
            test_curve = [point(test_scores, Y["test"], t) for t in thresholds]
            test_at_default = test_curve[default_index]
            test_by_category, test_category_curve = _category_breakdown(
                test_scores, Y["test"], test_categories, thresholds, default,
            )
            summary.update({
                "test_ranking": test_rank,
                "test_at_default": test_at_default,
                "test_at_threshold": test_at_default,
                "test_curve": test_curve,
                "test_by_category": test_by_category,
                "test_category_curve": test_category_curve,
                "stability": _stability(validation_at_default, test_at_default, val_rank, test_rank, Y["test"]),
            })
        summaries.append(summary)
        trained.append(TrainedModel(key, spec["artefact_type"], model_text, features,
                                    [float(t) for t in thresholds], test_curve, default_index,
                                    preprocessing=stored_preprocessing))

    best = max(summaries, key=lambda s: (s["validation_ranking"]["average_precision"] or -1.0))["key"]
    unit_desc = (
        "FRAUD: one row per transaction, features as of that transaction"
        if ctx == "FRAUD"
        else "AML: one row per (account, calendar week), aggregated point-in-time"
    )
    results = {
        "context_type": ctx,
        "protocol": {
            "split": "chronological_whole_availability_groups", "evaluation": EVALUATION_PROTOCOL, "train_share": train_share,
            "validation_share": round((1 - train_share) / 2, 4), "test_share": round((1 - train_share) / 2, 4),
            "default_threshold": "max F1 on validation", "best_model_rule": "highest validation PR-AUC",
            "categorical_encoding": categorical_encoding, "scaler": scaler, "imbalance_strategy": imbalance_strategy,
            "context_type": ctx, "seed": seed, "unit": unit_desc,
        },
        "split": {name: _split_summary(eval_frame, eval_y, mask, reveal_labels=(evaluate_test or name != "test"),
                                       date_col=("transaction_date" if ctx == "FRAUD" else "as_of"))
                  for name, mask in masks.items()},
        "features": {"requested_groups": feature_groups, "used": features, "unusable": unusable,
                     "definitions": {f: definition(f, vocabulary, context_type=ctx) for f in features},
                     "feature_seconds": round(feature_seconds, 2),
                     "vocabulary": vocabulary},
        "preprocessing": {
            **stored_preprocessing,
            "encoded_categorical_features": list((encoder or {}).get("feature_names") or []),
            "fit_scope": "train_only",
        },
        "imbalance": imbalance_info,
        "positive_category_coverage": coverage,
        "models": summaries,
        "best_model": best,
        "seconds": round(time.perf_counter() - started, 2),
    }
    for model in trained:
        model.thresholds = [t if math.isfinite(t) else 0.0 for t in model.thresholds]
    return TrainingOutcome(results=results, models=trained)
