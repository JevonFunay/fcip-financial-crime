# Sampel Multi-Tabel Mentah untuk Demo ML Lab (Fase 1–5)

Folder ini berisi 5 file CSV sintetis dengan nama kolom non-standar Bahasa Indonesia untuk menguji alur lengkap **Multi-Table Auto-Join → Bantuan AI/Heuristik → EDA & Data Cleansing → Preprocessing/SMOTE → Fraud/AML → Monitoring Multi-File Tanpa Label**.

## 1. File untuk Training (Langkah 1 — unggah 3 file sekaligus)
- `mutasi_harian.csv` (1.502 baris: 1.500 transaksi 10 minggu + 2 duplikat + 20 sel kosong di `saluran` & `percobaan_login`)
- `master_nasabah.csv` (30 rekening dengan nama kolom key berbeda: `nomor_rekening` ↔ `no_rek`)
- `kasus_penipuan.csv` (1.500 baris label review `status_fraud` = `YA`/`TIDAK` dan `modus_kasus` = `ATO`/`P04`, key `ref_trx` ↔ `id_mutasi`)

## 2. File untuk Monitoring / Inference (Langkah 7 — unggah 2 file saja, TANPA tabel label)
- `mutasi_harian_baru.csv` (252 baris periode baru + duplikat & sel kosong untuk membuktikan replay cleansing)
- `master_nasabah_baru.csv` (30 rekening referensi)

## Regenerasi (opsional)
```bash
backend/.venv/bin/python scripts/generate_sample_raw_multitable.py
```
