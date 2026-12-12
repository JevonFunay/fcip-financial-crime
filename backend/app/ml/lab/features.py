"""Feature groups the lab user can switch on or off.

The features themselves are the existing point-in-time FRAUD observation set
(`behavioral_v1`, app/ml/behavioral/features.py): history comes only from rows
strictly before each transaction, and every reference value (medians, channel
frequencies, the small-amount cut) is fitted on the training period only.
The lab only lets the user choose which groups enter the model.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.ml.behavioral.features import FEATURE_DEFINITIONS, FEATURE_SET_VERSION, build_features, feature_names, fit_vocabulary
from app.ml.behavioral.transaction_context import DEFINITIONS as CONTEXT_DEFINITIONS, VERSION as CONTEXT_VERSION, VOCABULARY_KEY
from app.ml.lab.preprocessing import (
    CategoricalEncoding,
    categorical_feature_definition,
    fit_categorical_encoder,
)

UNIT = "FRAUD"

FEATURE_GROUPS: tuple[dict, ...] = (
    {"key": "nominal", "label": "Nominal & arah", "default": True,
     "description": "Besar nominal, nominal dibanding median data latih, dan arah dana.",
     "features": ("AMOUNT", "LOG_AMOUNT", "AMOUNT_OVER_TRAIN_MEDIAN", "IS_DEBIT")},
    {"key": "riwayat", "label": "Riwayat rekening (7 & 30 hari)", "default": True,
     "description": "Jumlah dan nilai transaksi sebelumnya di akun yang sama, serta jeda sejak transaksi terakhir.",
     "features": ("HISTORY_DAYS", "PRIOR_HISTORY_COUNT", "NO_BASELINE", "PRIOR_COUNT_R7D", "PRIOR_VALUE_R7D",
                  "PRIOR_COUNT_R30D", "PRIOR_VALUE_R30D", "PRIOR_DEBIT_VALUE_R7D", "PRIOR_SMALL_COUNT_R7D",
                  "DAYS_SINCE_PREV_OBSERVATION")},
    {"key": "penyimpangan", "label": "Penyimpangan dari kebiasaan", "default": True,
     "description": "Nominal dibanding rata-rata 90 hari akun itu sendiri (butuh riwayat cukup).",
     "features": ("AMOUNT_OVER_PRIOR_MEAN", "AMOUNT_Z_PRIOR", "BALANCE_OVER_PRIOR_MEAN")},
    {"key": "kecepatan", "label": "Kecepatan (1 jam & 24 jam)", "default": True,
     "description": "Berapa banyak transaksi dan dana keluar dalam 1 jam dan 24 jam terakhir.",
     "features": ("COUNT_R1H", "COUNT_R24H", "DEBIT_VALUE_R24H")},
    {"key": "waktu", "label": "Jam transaksi", "default": True,
     "description": "Jam dalam sehari (hanya jika data menyertakan jam dan zona waktu).",
     "features": ("UTC_HOUR_SIN", "UTC_HOUR_COS", "DAY_ONLY_TIMESTAMP")},
    {"key": "kanal", "label": "Kanal", "default": True,
     "description": "Seberapa umum kanal transaksi di data latih.",
     "features": ("CHANNEL_TRAIN_FREQUENCY", "CHANNEL_UNSEEN")},
    {"key": "kebaruan", "label": "Perangkat, IP & merchant baru", "default": True,
     "description": "Apakah perangkat, IP, lokasi atau merchant belum pernah dipakai akun ini sebelumnya.",
     "features": ("DEVICE_PRESENT", "IP_PRESENT", "LOCATION_PRESENT", "DEVICE_FIRST_USE", "IP_FIRST_USE",
                  "LOCATION_FIRST_USE", "MERCHANT_FIRST_USE")},
    {"key": "sesi", "label": "Data sesi dari sumber", "default": True,
     "description": "Percobaan login, durasi, saldo tercatat (hanya jika dataset menyediakannya).",
     "features": ("LOGIN_ATTEMPTS", "TRANSACTION_DURATION", "ACCOUNT_BALANCE")},
    {"key": "urutan", "label": "Transaksi beruntun", "default": False,
     "description": "Jumlah transaksi dalam 5 menit, total nominal 1 jam dan keragaman kanal yang tercatat. Perlu waktu transaksi yang jelas; aktivitas ramai belum tentu mencurigakan.",
     "features": ("COUNT_R5M", "VALUE_R1H", "KNOWN_CHANNELS_R24H")},
    {"key": "tujuan", "label": "Hubungan lawan transaksi", "default": False,
     "description": "Jumlah lawan transaksi yang tercatat serta lonjakan nominal ke lawan transaksi yang sama. ID yang hilang tetap ditandai sebagai keterbatasan; tidak menyimpulkan pemilik rekening.",
     "features": ("KNOWN_COUNTERPARTIES_R24H", "COUNTERPARTY_COVERAGE_R24H", "OBSERVED_SAME_COUNTERPARTY_COUNT_R1H",
                  "AMOUNT_OVER_PRIOR_COUNTERPARTY_MIN_R1H")},
    {"key": "arus", "label": "Dana masuk dan keluar", "default": False,
     "description": "Perbandingan dana masuk/keluar selama 4 jam dan jeda sejak dana masuk sebelumnya. Perlu arah dana yang dipetakan; belum membuktikan dana yang sama diteruskan.",
     "features": ("CREDIT_VALUE_R4H", "DEBIT_VALUE_R4H", "OUT_IN_VALUE_RATIO_R4H", "SECONDS_SINCE_PRIOR_CREDIT")},
)
GROUP_KEYS = tuple(g["key"] for g in FEATURE_GROUPS)
CONTEXT_GROUPS = {"urutan", "tujuan", "arus"}

# Every feature of the unit belongs to exactly one group (checked by a test).
assert sorted(f for g in FEATURE_GROUPS for f in g["features"]) == sorted(feature_names(UNIT) + list(CONTEXT_DEFINITIONS))


def definition(code: str, vocabulary: dict | None = None) -> str:
    return (
        CONTEXT_DEFINITIONS.get(code)
        or FEATURE_DEFINITIONS.get((UNIT, code))
        or categorical_feature_definition(code, vocabulary)
        or ""
    )


def selected_features(groups: list[str]) -> list[str]:
    chosen = set(groups)
    unknown = chosen - set(GROUP_KEYS)
    if unknown:
        raise ValueError(f"Unknown feature group(s): {', '.join(sorted(unknown))}")
    return [f for g in FEATURE_GROUPS if g["key"] in chosen for f in g["features"]]


def build_matrix(
    frame: pd.DataFrame,
    train_mask: np.ndarray,
    feature_groups: list[str] | None = None,
    *,
    categorical_encoding: CategoricalEncoding = "frequency",
) -> tuple[pd.DataFrame, dict]:
    """All FRAUD features for every row of `frame`, in `frame`'s order, with the
    vocabulary and optional categorical encoder fitted on the training rows only."""
    train_frame = frame.loc[train_mask]
    vocabulary = fit_vocabulary(train_frame)
    if CONTEXT_GROUPS.intersection(feature_groups or []):
        if "arus" in feature_groups and frame.attrs.get("direction_observed") is False:
            raise ValueError("Fitur dana masuk/keluar memerlukan kolom arah transaksi yang dipetakan, bukan arah default.")
        vocabulary[VOCABULARY_KEY] = CONTEXT_VERSION
    include_channel = True if feature_groups is None else ("kanal" in feature_groups)
    encoder = fit_categorical_encoder(train_frame, categorical_encoding, include_channel=include_channel)
    if categorical_encoding == "one_hot" or encoder["feature_names"]:
        vocabulary["categorical_encoder"] = encoder
    features = build_features(frame, UNIT, vocabulary)
    order = pd.Series(np.arange(len(frame)), index=frame.transaction_ref.to_numpy())
    features = features.set_index(order.loc[features.transaction_ref].to_numpy()).sort_index()
    return features[feature_names(UNIT, vocabulary)], vocabulary


__all__ = ["FEATURE_GROUPS", "FEATURE_SET_VERSION", "GROUP_KEYS", "UNIT", "build_matrix", "definition",
           "selected_features"]
