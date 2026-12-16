#!/usr/bin/env python3
"""Generate small, realistic Indonesian multi-table raw CSV samples for Friday's Model Lab demo.

Outputs to `scripts/sample_raw_multitable/`:
  Training (3 files):
    - mutasi_harian.csv     (1,500 transactions + 2 exact duplicates + 20 missing cells)
    - master_nasabah.csv    (30 accounts with different key column name `nomor_rekening`)
    - kasus_penipuan.csv    (1,500 reviewed transaction labels `status_fraud` YA/TIDAK + `modus_kasus`)
  Inference / Monitoring (2 files, NO label table):
    - mutasi_harian_baru.csv
    - master_nasabah_baru.csv
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def _generate_split(
    *,
    rows: int,
    seed: int,
    start_iso: str,
    span_days: int,
    id_prefix: str,
    with_defects: bool,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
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
    offsets_minutes = np.sort(rng.integers(0, span_days * 24 * 60, size=rows))
    suspicious_accts = {"REK-0001", "REK-0002", "REK-0003", "REK-0004"}

    mutasi_rows = []
    kasus_rows = []
    for i in range(rows):
        acct = accounts[int(rng.integers(0, len(accounts)))]
        ts = start + pd.Timedelta(minutes=int(offsets_minutes[i]))
        # Roughly ~6-7% fraud rate so Imbalanced Data panel shows HIGH/MODERATE imbalance cleanly.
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
        # Inject realistic missing values & exact duplicates for EDA & Cleansing demo.
        mutasi_df.loc[mutasi_df.index[:10], "saluran"] = ""
        mutasi_df.loc[mutasi_df.index[10:20], "percobaan_login"] = ""
        mutasi_df = pd.concat([mutasi_df, mutasi_df.iloc[[25, 26]]], ignore_index=True)

    return mutasi_df, master_df, kasus_df


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "sample_raw_multitable"
    out_dir.mkdir(parents=True, exist_ok=True)

    tr_mutasi, tr_master, tr_kasus = _generate_split(
        rows=1500, seed=202612, start_iso="2026-01-05T08:00:00Z", span_days=70, id_prefix="MUT", with_defects=True
    )
    tr_mutasi.to_csv(out_dir / "mutasi_harian.csv", index=False)
    tr_master.to_csv(out_dir / "master_nasabah.csv", index=False)
    tr_kasus.to_csv(out_dir / "kasus_penipuan.csv", index=False)

    inf_mutasi, inf_master, _ = _generate_split(
        rows=250, seed=202699, start_iso="2026-04-01T08:00:00Z", span_days=14, id_prefix="LIVE", with_defects=True
    )
    inf_mutasi.to_csv(out_dir / "mutasi_harian_baru.csv", index=False)
    inf_master.to_csv(out_dir / "master_nasabah_baru.csv", index=False)

    print(f"Wrote 5 sample CSV files to {out_dir}")


if __name__ == "__main__":
    main()
