#!/usr/bin/env python3
"""Generate realistic 4-table Indonesian banking raw CSV samples for Model Lab demo (Phase 5).

Outputs to `scripts/sample_raw_multitable/`:
  Training (4 files — UNION ALL + LEFT JOIN):
    - master_rekening.csv    (30 accounts; key `nomor_rekening` <-> `no_rek`)
    - mutasi_transaksi.csv   (902 rows: 900 merchant/QRIS/card purchases with `id_merchant` + 2 duplicates + 10 missing cells)
    - mutasi_transfer.csv    (700 rows: bank transfers with `rek_tujuan` + 10 missing cells)
    - kasus_fraud.csv        (1,600 reviewed labels `status_fraud` YA/TIDAK + `modus_kasus` covering BOTH TRX-* and TRF-*)
  Inference / Monitoring (3 files — NO `kasus_fraud.csv`!):
    - master_rekening_baru.csv
    - mutasi_transaksi_baru.csv
    - mutasi_transfer_baru.csv
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def _generate_4table_split(
    *,
    txn_rows: int,
    trf_rows: int,
    seed: int,
    start_iso: str,
    span_days: int,
    txn_prefix: str,
    trf_prefix: str,
    with_defects: bool,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    accounts = [f"REK-{i:04d}" for i in range(1, 31)]
    cities = ["Jakarta", "Surabaya", "Bandung", "Medan", "Semarang", "Makassar"]
    countries = ["ID", "ID", "ID", "SG", "MY"]

    master_rows = []
    for idx, acct in enumerate(accounts):
        master_rows.append({
            "nomor_rekening": acct,
            "kota_domisili": cities[idx % len(cities)],
            "negara_tujuan": countries[idx % len(countries)],
            "saldo_akhir": f"{float(rng.uniform(4_000_000, 150_000_000)):.2f}",
            "segmen_nasabah": "PRIORITAS" if idx < 6 else "REGULER",
        })
    master_df = pd.DataFrame(master_rows)

    start = pd.Timestamp(start_iso)
    suspicious_accts = {"REK-0001", "REK-0002", "REK-0003", "REK-0004"}

    # 1) mutasi_transaksi (purchases/QRIS/merchant — carries `id_merchant`)
    txn_offsets = np.sort(rng.integers(0, span_days * 24 * 60, size=txn_rows))
    txn_records = []
    kasus_records = []
    for i in range(txn_rows):
        acct = accounts[int(rng.integers(0, len(accounts)))]
        ts = start + pd.Timedelta(minutes=int(txn_offsets[i]))
        is_fraud = (acct in suspicious_accts) and (i % 2 == 0)
        amount = float(rng.uniform(9_500_000, 35_000_000) if is_fraud else rng.uniform(35_000, 1_400_000))
        trx_id = f"{txn_prefix}-{i + 1:06d}"
        txn_records.append({
            "id_mutasi": trx_id,
            "no_rek": acct,
            "tgl_trx": ts.isoformat(),
            "nominal_idr": f"{amount:.2f}",
            "tipe_mutasi": "DB",
            "saluran": str(rng.choice(["QRIS", "EDC", "MOBILE"])),
            "id_merchant": f"MRC-{int(rng.integers(1, 50 if is_fraud else 15)):03d}",
            "id_perangkat": f"HP-{int(rng.integers(1, 8 if is_fraud else 2)):02d}",
            "alamat_ip": f"198.51.100.{int(rng.integers(1, 250))}",
            "percobaan_login": str(int(rng.integers(3, 8) if is_fraud else rng.integers(1, 3))),
            "durasi_detik": str(int(rng.integers(5, 25) if is_fraud else rng.integers(25, 160))),
        })
        kasus_records.append({
            "ref_trx": trx_id,
            "status_fraud": "YA" if is_fraud else "TIDAK",
            "modus_kasus": ("ATO" if i % 4 == 0 else "P04") if is_fraud else "",
        })

    # 2) mutasi_transfer (account transfers — carries `rek_tujuan` instead of `id_merchant`)
    trf_offsets = np.sort(rng.integers(0, span_days * 24 * 60, size=trf_rows))
    trf_records = []
    for i in range(trf_rows):
        acct = accounts[int(rng.integers(0, len(accounts)))]
        ts = start + pd.Timedelta(minutes=int(trf_offsets[i]))
        is_fraud = (acct in suspicious_accts) and (i % 2 == 0)
        amount = float(rng.uniform(14_000_000, 48_000_000) if is_fraud else rng.uniform(100_000, 2_200_000))
        trf_id = f"{trf_prefix}-{i + 1:06d}"
        trf_records.append({
            "id_mutasi": trf_id,
            "no_rek": acct,
            "tgl_trx": ts.isoformat(),
            "nominal_idr": f"{amount:.2f}",
            "tipe_mutasi": "DB" if (is_fraud or i % 3 != 0) else "CR",
            "saluran": str(rng.choice(["IBANKING", "MOBILE", "ATM"])),
            "rek_tujuan": f"TUJ-{int(rng.integers(1, 45 if is_fraud else 10)):03d}",
            "id_perangkat": f"HP-{int(rng.integers(1, 8 if is_fraud else 2)):02d}",
            "alamat_ip": f"198.51.100.{int(rng.integers(1, 250))}",
            "percobaan_login": str(int(rng.integers(3, 8) if is_fraud else rng.integers(1, 3))),
            "durasi_detik": str(int(rng.integers(5, 30) if is_fraud else rng.integers(30, 180))),
        })
        kasus_records.append({
            "ref_trx": trf_id,
            "status_fraud": "YA" if is_fraud else "TIDAK",
            "modus_kasus": ("ATO" if i % 4 == 0 else "P04") if is_fraud else "",
        })

    txn_df = pd.DataFrame(txn_records)
    trf_df = pd.DataFrame(trf_records)
    kasus_df = pd.DataFrame(kasus_records)

    if with_defects:
        # Leave rows 0..4 clean so LLM 5-row sample sees populated categories, inject defects on rows 10..19 + 2 dupes.
        txn_df.loc[txn_df.index[10:20], "saluran"] = ""
        trf_df.loc[trf_df.index[10:20], "percobaan_login"] = ""
        txn_df = pd.concat([txn_df, txn_df.iloc[[25, 26]]], ignore_index=True)

    return master_df, txn_df, trf_df, kasus_df


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "sample_raw_multitable"
    out_dir.mkdir(parents=True, exist_ok=True)
    # Remove any legacy 3-table CSVs so the demo directory stays clean.
    for old_csv in out_dir.glob("*.csv"):
        old_csv.unlink()

    tr_master, tr_txn, tr_trf, tr_kasus = _generate_4table_split(
        txn_rows=900, trf_rows=700, seed=202612, start_iso="2026-01-05T08:00:00Z",
        span_days=70, txn_prefix="TRX", trf_prefix="TRF", with_defects=True,
    )
    tr_master.to_csv(out_dir / "master_rekening.csv", index=False)
    tr_txn.to_csv(out_dir / "mutasi_transaksi.csv", index=False)
    tr_trf.to_csv(out_dir / "mutasi_transfer.csv", index=False)
    tr_kasus.to_csv(out_dir / "kasus_fraud.csv", index=False)

    inf_master, inf_txn, inf_trf, _ = _generate_4table_split(
        txn_rows=150, trf_rows=120, seed=202699, start_iso="2026-04-01T08:00:00Z",
        span_days=14, txn_prefix="LIVETRX", trf_prefix="LIVETRF", with_defects=True,
    )
    inf_master.to_csv(out_dir / "master_rekening_baru.csv", index=False)
    inf_txn.to_csv(out_dir / "mutasi_transaksi_baru.csv", index=False)
    inf_trf.to_csv(out_dir / "mutasi_transfer_baru.csv", index=False)

    print(f"Wrote 7 realistic 4-table sample CSV files to {out_dir}")


if __name__ == "__main__":
    main()
