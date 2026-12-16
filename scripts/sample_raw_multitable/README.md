# Sampel 4-Tabel Mentah Realistis untuk Demo ML Lab (Fase 1–5 + SQL Engine)

Folder ini berisi **7 file CSV sintetis** (4 tabel training + 3 tabel inference tanpa label) dengan skema perbankan realistis yang membutuhkan **`UNION ALL` + `LEFT JOIN`** di mesin SQL in-memory (`DuckDB` / `SQLite`).

## 1. File untuk Training (Langkah 1 — unggah 4 file sekaligus)
- `mutasi_transaksi.csv` (902 baris: transaksi merchant/QRIS/EDC membawa kolom `id_merchant` + 2 duplikat + 10 sel `saluran` kosong)
- `mutasi_transfer.csv` (700 baris: transaksi transfer antar-rekening membawa kolom `rek_tujuan` + 10 sel `percobaan_login` kosong)
- `master_rekening.csv` (30 rekening: key `nomor_rekening` ↔ `no_rek`, membawa `kota_domisili`, `negara_tujuan`, `saldo_akhir`, `segmen_nasabah`)
- `kasus_fraud.csv` (1.600 baris label review mencakup `TRX-*` dan `TRF-*`: key `ref_trx` ↔ `id_mutasi`, label `status_fraud` = `YA`/`TIDAK`, modus `ATO`/`P04`)

Auto-Join otomatis menghasilkan SQL:
1. `WITH combined_events AS (SELECT ... FROM "mutasi_transaksi" UNION ALL SELECT ... FROM "mutasi_transfer")`
2. `LEFT JOIN "master_rekening"` pada `no_rek = nomor_rekening`
3. `LEFT JOIN "kasus_fraud"` pada `id_mutasi = ref_trx` (ditandai sebagai tabel label → otomatis dibuang pada `inference_sql`).

## 2. File untuk Monitoring / Inference (Langkah 7 — unggah 3 file saja, TANPA `kasus_fraud.csv`)
- `mutasi_transaksi_baru.csv` (152 baris periode baru + 2 duplikat + 10 sel kosong)
- `mutasi_transfer_baru.csv` (120 baris periode baru + 10 sel kosong)
- `master_rekening_baru.csv` (30 rekening referensi)

## Regenerasi (opsional)
```bash
backend/.venv/bin/python scripts/generate_sample_raw_multitable.py
```
