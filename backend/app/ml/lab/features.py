"""Context-aware feature groups for Fraud (per transaction) vs. Money Laundering / AML (per account-week).

All features come from the existing point-in-time `behavioral_v1` library
(`app/ml/behavioral/features.py`) plus optional `transaction_context_v1` (Fraud)
and `aml_cp_v1` weekly counterparty summary (AML). History comes strictly from
prior observations and every vocabulary/encoder reference is fitted on Training only.
"""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
import pandas as pd

from app.ml.behavioral.features import (
    AML_COUNTERPARTY_DEFINITIONS,
    AML_COUNTERPARTY_KEY,
    AML_COUNTERPARTY_VERSION,
    FEATURE_DEFINITIONS,
    FEATURE_SET_VERSION,
    build_features,
    feature_names,
    fit_vocabulary,
)
from app.ml.behavioral.transaction_context import DEFINITIONS as CONTEXT_DEFINITIONS, VERSION as CONTEXT_VERSION, VOCABULARY_KEY
from app.ml.lab.preprocessing import (
    CategoricalEncoding,
    categorical_feature_definition,
    fit_categorical_encoder,
)

ContextType = Literal["FRAUD", "AML"]
VALID_CONTEXT_TYPES: tuple[str, ...] = ("FRAUD", "AML")
UNIT = "FRAUD"  # Legacy default alias; new callers pass context_type explicitly.

CONTEXT_TYPES: tuple[dict[str, Any], ...] = (
    {
        "key": "FRAUD",
        "label": "Fraud (Per Transaksi)",
        "unit_label": "1 baris = 1 transaksi",
        "summary": "Mendeteksi anomali cepat seperti Account Takeover (ATO), burst velocity (1–24 jam), perangkat/IP/merchant baru, dan lonjakan nominal instan.",
        "focus_typologies": ["Account Takeover (ATO)", "High Velocity / Burst (P04)", "Dormant Reactivation (P05)", "Perangkat & IP Baru"],
        "default": True,
    },
    {
        "key": "AML",
        "label": "Money Laundering / AML (Per Akun-Minggu)",
        "unit_label": "1 baris = 1 rekening × 1 minggu kalender",
        "summary": "Mengagregasi transaksi mingguan per rekening untuk mendeteksi structuring (pecah nominal kecil), pass-through (arus masuk-keluar), lonjakan volume mingguan, dan jaringan lawan transaksi.",
        "focus_typologies": ["Structuring / Smurfing (P02)", "Rapid Pass-Through (P03)", "Lonjakan Volume Mingguan (P07)", "Jaringan Lawan & Perangkat (P09/P11)"],
        "default": False,
    },
)

# Fraud typology feature groups (per transaction).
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
     "description": "Seberapa umum kanal transaksi di data latih (atau one-hot kanal jika dipilih).",
     "features": ("CHANNEL_TRAIN_FREQUENCY", "CHANNEL_UNSEEN")},
    {"key": "kebaruan", "label": "Perangkat, IP & merchant baru", "default": True,
     "description": "Apakah perangkat, IP, lokasi atau merchant belum pernah dipakai akun ini sebelumnya (kunci deteksi ATO).",
     "features": ("DEVICE_PRESENT", "IP_PRESENT", "LOCATION_PRESENT", "DEVICE_FIRST_USE", "IP_FIRST_USE",
                  "LOCATION_FIRST_USE", "MERCHANT_FIRST_USE")},
    {"key": "sesi", "label": "Data sesi dari sumber", "default": True,
     "description": "Percobaan login, durasi, saldo tercatat (hanya jika dataset menyediakannya).",
     "features": ("LOGIN_ATTEMPTS", "TRANSACTION_DURATION", "ACCOUNT_BALANCE")},
    {"key": "urutan", "label": "Transaksi beruntun (5 menit & 1 jam)", "default": False,
     "description": "Jumlah transaksi dalam 5 menit, total nominal 1 jam dan keragaman kanal yang tercatat. Perlu waktu transaksi yang jelas.",
     "features": ("COUNT_R5M", "VALUE_R1H", "KNOWN_CHANNELS_R24H")},
    {"key": "tujuan", "label": "Hubungan lawan transaksi", "default": False,
     "description": "Jumlah lawan transaksi yang tercatat serta lonjakan nominal ke lawan transaksi yang sama. ID yang hilang tetap ditandai sebagai keterbatasan.",
     "features": ("KNOWN_COUNTERPARTIES_R24H", "COUNTERPARTY_COVERAGE_R24H", "OBSERVED_SAME_COUNTERPARTY_COUNT_R1H",
                  "AMOUNT_OVER_PRIOR_COUNTERPARTY_MIN_R1H")},
    {"key": "arus", "label": "Dana masuk dan keluar (4 jam)", "default": False,
     "description": "Perbandingan dana masuk/keluar selama 4 jam dan jeda sejak dana masuk sebelumnya. Perlu kolom arah dana yang dipetakan.",
     "features": ("CREDIT_VALUE_R4H", "DEBIT_VALUE_R4H", "OUT_IN_VALUE_RATIO_R4H", "SECONDS_SINCE_PRIOR_CREDIT")},
)

# Money Laundering / AML typology feature groups (per account-week).
AML_FEATURE_GROUPS: tuple[dict, ...] = (
    {"key": "aml_volume", "label": "Agregasi volume mingguan", "default": True,
     "description": "Jumlah transaksi, total nilai, rata-rata, dan nominal maksimum per rekening dalam 1 minggu kalender.",
     "features": ("TXN_COUNT_W", "TXN_VALUE_W", "AMOUNT_MEAN_W", "AMOUNT_MAX_W", "DAY_ONLY_SHARE_W")},
    {"key": "aml_structuring", "label": "Indikasi structuring / pecahan kecil", "default": True,
     "description": "Proporsi transaksi nominal kecil (di bawah persentil ke-25 Training) dalam 1 minggu dan 7 hari sebelumnya.",
     "features": ("SMALL_AMOUNT_SHARE_W", "PRIOR_SMALL_COUNT_R7D")},
    {"key": "aml_flow", "label": "Arus dana masuk-keluar & pass-through", "default": True,
     "description": "Total dana masuk (kredit), dana keluar (debit), net inflow, dan proporsi dana keluar mingguan.",
     "features": ("DEBIT_VALUE_W", "CREDIT_VALUE_W", "NET_INFLOW_W", "DEBIT_SHARE_W", "PRIOR_DEBIT_VALUE_R7D")},
    {"key": "aml_history", "label": "Riwayat & lonjakan mingguan", "default": True,
     "description": "Perbandingan frekuensi dan nilai minggu ini terhadap rata-rata historis 7 & 30 hari rekening tersebut.",
     "features": ("HISTORY_DAYS", "PRIOR_HISTORY_COUNT", "NO_BASELINE", "PRIOR_COUNT_R7D", "PRIOR_VALUE_R7D",
                  "PRIOR_COUNT_R30D", "PRIOR_VALUE_R30D", "COUNT_OVER_PRIOR_WEEKLY_MEAN", "VALUE_OVER_PRIOR_WEEKLY_MEAN")},
    {"key": "aml_counterparty", "label": "Keragaman lawan transaksi mingguan", "default": False,
     "description": "Jumlah ID lawan transaksi unik per minggu dan cakupan kelengkapan ID lawan transaksi (butuh kolom counterparty_ref).",
     "features": ("DISTINCT_COUNTERPARTIES_W", "COUNTERPARTY_COVERAGE_W")},
    {"key": "aml_network", "label": "Jaringan perangkat, IP & lokasi mingguan", "default": True,
     "description": "Jumlah perangkat, IP, dan lokasi unik serta proporsi identitas baru dalam satu minggu.",
     "features": ("DISTINCT_DEVICES_W", "DISTINCT_IPS_W", "DISTINCT_LOCATIONS_W",
                  "DEVICE_NEW_SHARE_W", "IP_NEW_SHARE_W", "LOCATION_NEW_SHARE_W")},
    {"key": "aml_session", "label": "Profil sesi & saldo mingguan", "default": False,
     "description": "Rata-rata & maksimum percobaan login, durasi transaksi, dan saldo tercatat dalam minggu tersebut.",
     "features": ("LOGIN_ATTEMPTS_MEAN_W", "LOGIN_ATTEMPTS_MAX_W", "DURATION_MEAN_W", "DURATION_MAX_W", "BALANCE_MEAN_W")},
)

FEATURE_GROUPS_BY_CONTEXT: dict[str, tuple[dict, ...]] = {
    "FRAUD": FEATURE_GROUPS,
    "AML": AML_FEATURE_GROUPS,
}
GROUP_KEYS = tuple(g["key"] for g in FEATURE_GROUPS)
AML_GROUP_KEYS = tuple(g["key"] for g in AML_FEATURE_GROUPS)
CONTEXT_GROUPS = {"urutan", "tujuan", "arus"}
AML_COUNTERPARTY_GROUPS = {"aml_counterparty"}

# Every feature of both units belongs to exactly one group (checked by tests).
assert sorted(f for g in FEATURE_GROUPS for f in g["features"]) == sorted(
    feature_names("FRAUD") + list(CONTEXT_DEFINITIONS)
)
assert sorted(f for g in AML_FEATURE_GROUPS for f in g["features"]) == sorted(
    feature_names("AML") + list(AML_COUNTERPARTY_DEFINITIONS)
)


def normalize_context_type(context_type: str | None) -> ContextType:
    value = (context_type or "FRAUD").strip().upper()
    if value not in VALID_CONTEXT_TYPES:
        raise ValueError(f"Konteks tidak dikenal: {context_type}. Gunakan FRAUD atau AML.")
    return value  # type: ignore[return-value]


def feature_groups_for(context_type: str = "FRAUD") -> tuple[dict, ...]:
    return FEATURE_GROUPS_BY_CONTEXT[normalize_context_type(context_type)]


def definition(code: str, vocabulary: dict | None = None, context_type: str = "FRAUD") -> str:
    ctx = normalize_context_type(context_type)
    return (
        CONTEXT_DEFINITIONS.get(code)
        or AML_COUNTERPARTY_DEFINITIONS.get(code)
        or FEATURE_DEFINITIONS.get((ctx, code))
        or FEATURE_DEFINITIONS.get(("FRAUD", code))
        or FEATURE_DEFINITIONS.get(("AML", code))
        or categorical_feature_definition(code, vocabulary)
        or ""
    )


def selected_features(groups: list[str], context_type: str = "FRAUD") -> list[str]:
    ctx_groups = feature_groups_for(context_type)
    valid_keys = {g["key"] for g in ctx_groups}
    chosen = set(groups)
    unknown = chosen - valid_keys
    if unknown:
        raise ValueError(f"Unknown feature group(s) for {normalize_context_type(context_type)}: {', '.join(sorted(unknown))}")
    return [f for g in ctx_groups if g["key"] in chosen for f in g["features"]]


def recommend_feature_groups(
    context_type: str,
    mapping: dict[str, Any] | None = None,
    validation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Recommend feature groups automatically based on Fraud vs. AML typology and available columns."""
    ctx = normalize_context_type(context_type)
    fields = {k: v for k, v in ((mapping or {}).get("fields") or {}).items() if v}
    precision_counts = (validation or {}).get("timestamp_precision") or {}
    has_intraday = any(k in ("second", "minute") and v > 0 for k, v in precision_counts.items()) or not precision_counts
    has_direction = "direction" in fields
    has_channel = "channel" in fields
    has_counterparty = "counterparty_ref" in fields
    has_network = any(k in fields for k in ("device_ref", "ip_address", "location", "merchant_ref"))
    has_session = any(k in fields for k in ("login_attempts", "transaction_duration", "account_balance"))

    recommended: list[str] = []
    unavailable: list[str] = []
    reasons: dict[str, str] = {}

    if ctx == "FRAUD":
        recommended.extend(["nominal", "riwayat", "penyimpangan"])
        reasons["nominal"] = "Inti deteksi anomali nominal dan arah pada setiap transaksi."
        reasons["riwayat"] = "Baseline perilaku akun 7 & 30 hari sebelumnya."
        reasons["penyimpangan"] = "Mendeteksi lonjakan nominal ekstrem relatif terhadap kebiasaan akun."
        if has_intraday:
            recommended.extend(["kecepatan", "waktu", "urutan"])
            reasons["kecepatan"] = "Timestamp jam/menit tersedia: efektif mendeteksi burst velocity 1–24 jam (P04)."
            reasons["waktu"] = "Timestamp intraday tersedia untuk mendeteksi jam transaksi tidak lazim."
            reasons["urutan"] = "Timestamp intraday tersedia untuk mendeteksi burst transaksi 5 menit."
        else:
            unavailable.extend(["kecepatan", "waktu", "urutan"])
            reasons["kecepatan"] = "Data hanya bertanggal (day-only); fitur kecepatan 1–24 jam tidak tersedia."
            reasons["waktu"] = "Data hanya bertanggal (day-only); fitur jam tidak tersedia."
            reasons["urutan"] = "Data hanya bertanggal (day-only); fitur beruntun 5 menit tidak tersedia."
        if has_channel:
            recommended.append("kanal")
            reasons["kanal"] = "Kolom kanal dipetakan: membantu menangkap perubahan kanal transaksi."
        else:
            unavailable.append("kanal")
            reasons["kanal"] = "Kolom kanal tidak dipetakan (diisi UNKNOWN konstan)."
        if has_network:
            recommended.append("kebaruan")
            reasons["kebaruan"] = "Kolom perangkat/IP/lokasi/merchant tersedia: sinyal utama Account Takeover (ATO)."
        else:
            unavailable.append("kebaruan")
            reasons["kebaruan"] = "Tidak ada kolom perangkat, IP, lokasi, atau merchant yang dipetakan."
        if has_session:
            recommended.append("sesi")
            reasons["sesi"] = "Kolom login/durasi/saldo tersedia untuk memperkuat deteksi ATO."
        else:
            unavailable.append("sesi")
            reasons["sesi"] = "Kolom sesi (login_attempts/durasi/saldo) tidak tersedia di file."
        if has_counterparty and has_intraday:
            recommended.append("tujuan")
            reasons["tujuan"] = "Kolom lawan transaksi & timestamp intraday tersedia: mendeteksi pola probe transfer."
        elif not has_counterparty:
            unavailable.append("tujuan")
            reasons["tujuan"] = "Kolom counterparty_ref belum dipetakan."
        if has_direction and has_intraday:
            reasons["arus"] = "Opsional: kolom arah dana tersedia untuk rasio keluar/masuk 4 jam."
        elif not has_direction:
            unavailable.append("arus")
            reasons["arus"] = "Memerlukan kolom arah dana (direction) yang dipetakan."
        summary = (
            "Mode Fraud menganalisis setiap transaksi secara individual untuk menangkap sinyal cepat "
            "(ATO, velocity 1–24 jam, perangkat/IP baru, dan lonjakan nominal instan)."
        )
    else:
        recommended.extend(["aml_volume", "aml_structuring", "aml_history"])
        reasons["aml_volume"] = "Inti agregasi volume & frekuensi mingguan per rekening."
        reasons["aml_structuring"] = "Mendeteksi proporsi transaksi pecahan kecil berulang (indikasi P02 Structuring)."
        reasons["aml_history"] = "Membandingkan aktivitas minggu berjalan terhadap baseline 30 hari (indikasi P07)."
        if has_direction:
            recommended.append("aml_flow")
            reasons["aml_flow"] = "Kolom arah dana tersedia: menangkap arus masuk-keluar & pass-through mingguan (P03)."
        else:
            reasons["aml_flow"] = "Arah dana belum dipetakan (semua dianggap DEBIT); nilai kredit mingguan akan 0."
            unavailable.append("aml_flow")
        if has_counterparty:
            recommended.append("aml_counterparty")
            reasons["aml_counterparty"] = "Kolom lawan transaksi tersedia: menangkap sebaran jaringan (fan-in/fan-out)."
        else:
            unavailable.append("aml_counterparty")
            reasons["aml_counterparty"] = "Kolom counterparty_ref belum dipetakan."
        if any(k in fields for k in ("device_ref", "ip_address", "location")):
            recommended.append("aml_network")
            reasons["aml_network"] = "Kolom perangkat/IP/lokasi tersedia: mendeteksi perubahan identitas mingguan."
        else:
            unavailable.append("aml_network")
            reasons["aml_network"] = "Tidak ada kolom perangkat, IP, atau lokasi yang dipetakan."
        if has_session:
            recommended.append("aml_session")
            reasons["aml_session"] = "Kolom sesi & saldo tersedia untuk agregasi mingguan."
        else:
            unavailable.append("aml_session")
            reasons["aml_session"] = "Kolom sesi (login/durasi/saldo) tidak dipetakan."
        summary = (
            "Mode AML mengagregasi transaksi ke level rekening × minggu kalender untuk mendeteksi "
            "structuring, arus masuk-keluar (pass-through), lonjakan volume mingguan, dan keragaman lawan transaksi."
        )

    return {
        "context_type": ctx,
        "recommended_groups": recommended,
        "unavailable_groups": unavailable,
        "reasons": reasons,
        "summary": summary,
    }


def build_matrix(
    frame: pd.DataFrame,
    train_mask: np.ndarray,
    feature_groups: list[str] | None = None,
    *,
    categorical_encoding: CategoricalEncoding = "frequency",
    context_type: str = "FRAUD",
) -> tuple[pd.DataFrame, dict]:
    """Build point-in-time FRAUD (transaction) or AML (account-week) feature matrix.

    Vocabulary and categorical encoders are fitted strictly on `frame.loc[train_mask]`.
    """
    ctx = normalize_context_type(context_type)
    train_frame = frame.loc[train_mask]
    vocabulary = fit_vocabulary(train_frame)
    if ctx == "FRAUD" and CONTEXT_GROUPS.intersection(feature_groups or []):
        if "arus" in (feature_groups or []) and frame.attrs.get("direction_observed") is False:
            raise ValueError("Fitur dana masuk/keluar memerlukan kolom arah transaksi yang dipetakan, bukan arah default.")
        vocabulary[VOCABULARY_KEY] = CONTEXT_VERSION
    if ctx == "AML" and AML_COUNTERPARTY_GROUPS.intersection(feature_groups or []):
        vocabulary[AML_COUNTERPARTY_KEY] = AML_COUNTERPARTY_VERSION

    if ctx == "FRAUD":
        include_channel = True if feature_groups is None else ("kanal" in feature_groups)
    else:
        # In AML mode, apply categorical encoding when one_hot is explicitly selected
        # (weekly share of channels/transaction types) or extra categoricals exist.
        include_channel = categorical_encoding == "one_hot"
    encoder = fit_categorical_encoder(train_frame, categorical_encoding, include_channel=include_channel)
    if (ctx == "FRAUD" and (categorical_encoding == "one_hot" or encoder["feature_names"])) or (
        ctx == "AML" and encoder["feature_names"]
    ):
        vocabulary["categorical_encoder"] = encoder

    features = build_features(frame, ctx, vocabulary)
    if ctx == "FRAUD":
        order = pd.Series(np.arange(len(frame)), index=frame.transaction_ref.to_numpy())
        features = features.set_index(order.loc[features.transaction_ref].to_numpy()).sort_index()
        return features[feature_names(ctx, vocabulary)], vocabulary
    # AML returns account-week rows together with (account_number, as_of) keys so caller can align labels.
    return features, vocabulary


__all__ = [
    "AML_FEATURE_GROUPS",
    "AML_GROUP_KEYS",
    "CONTEXT_TYPES",
    "ContextType",
    "FEATURE_GROUPS",
    "FEATURE_GROUPS_BY_CONTEXT",
    "FEATURE_SET_VERSION",
    "GROUP_KEYS",
    "UNIT",
    "VALID_CONTEXT_TYPES",
    "build_matrix",
    "definition",
    "feature_groups_for",
    "normalize_context_type",
    "recommend_feature_groups",
    "selected_features",
]
