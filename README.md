# FCIP · Financial Crime Intelligence Platform

FCIP adalah aplikasi capstone untuk membantu tim meninjau transaksi. Aplikasi
menerima CSV atau Parquet, menampilkan alasan penandaan dari aturan dan model,
serta mencatat keputusan petugas, pemeriksaan lanjutan, dan riwayat aktivitas.
Menu **Atur deteksi** menyediakan alur uji model, persetujuan oleh MLRO, dan
pemeriksaan transaksi baru. Hasil penandaan menjadi bahan tinjauan petugas.

## Jalankan demo lokal

Dari direktori repository, dengan Docker dan Docker Compose v2.24.4 atau lebih
baru, jalankan perintah berikut pada instalasi baru.

```bash
cp .env.example .env
docker compose up -d --build --wait
docker compose exec backend python -m app.scripts.seed --users-only
```

Buka [aplikasi](http://localhost:5173) dan masuk dengan salah satu akun demo.
Status API tersedia di [endpoint health](http://localhost:8000/health). Backend
menjalankan migrasi database saat mulai. Data disimpan di volume PostgreSQL.
Untuk port lokal alternatif, gunakan `docker-compose.override.example.yml`.

## Akun demo

Password awal untuk semua akun demo baru adalah `DevPassword123!`.
Perintah seed bisa dijalankan ulang dan mempertahankan password akun yang sudah
ada. Gunakan akun bawaan ini di lingkungan demo privat dengan data sintetis.

| Peran | Email |
| --- | --- |
| Pengelola data | `dataops@fcip.internal` |
| Analis | `analyst@fcip.internal` |
| Peninjau transaksi | `triage@fcip.internal` |
| Petugas pemeriksaan | `investigator@fcip.internal` |
| Penanggung jawab pemeriksaan | `senior-investigator@fcip.internal` |
| Penanggung jawab kepatuhan (MLRO) | `mlro@fcip.internal` |
| Auditor internal | `auditor@fcip.internal` |
| Manajemen | `management@fcip.internal` |
| Administrator | `admin@fcip.internal` |

Untuk mencoba alur deteksi lengkap, ikuti [panduan demo](docs/DEMO_FRESH_DATA.md).
Panduan mencakup pembuatan dataset sintetis, unggahan, persetujuan model, dan
peninjauan temuan. Sesuaikan alamat localhost pada panduan dengan port instalasi.

## Pasang di server perusahaan

1. Salin `.env.example` menjadi `.env` pada instalasi baru. Buat nilai terpisah
   untuk `POSTGRES_PASSWORD` dan `JWT_SECRET_KEY` dengan `openssl rand -hex 32`.
   Siapkan nilai database sebelum volume PostgreSQL dibuat untuk pertama kali.
2. Isi `CORS_ORIGINS` dengan origin HTTPS frontend, misalnya
   `https://fcip.perusahaan.example`, dan `VITE_API_BASE_URL` dengan alamat HTTPS
   API, misalnya `https://api-fcip.perusahaan.example`. Gunakan domain perusahaan
   yang sama untuk keduanya dan pertahankan `COOKIE_SECURE=true`.
3. Jalankan database dan API, lalu buat build frontend.

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.deploy.yml up -d --build --wait backend
   docker compose -f docker-compose.yml -f docker-compose.deploy.yml run --rm --no-deps --build frontend npm run build
   ```

4. Sajikan `frontend/dist` dari web server HTTPS, dengan fallback ke `index.html`
   untuk rute aplikasi. Arahkan domain API lewat reverse proxy HTTPS ke
   `127.0.0.1:8000` pada host yang sama. Compose deploy hanya membuka port API
   pada loopback. Bangun ulang frontend jika alamat API berubah.

Untuk demo di server privat, buat akun bawaan dengan perintah berikut.

```bash
docker compose -f docker-compose.yml -f docker-compose.deploy.yml exec backend python -m app.scripts.seed --users-only
```

Untuk instalasi yang dapat diakses publik, siapkan akun perusahaan dengan
kredensial tersendiri.
Untuk tinjauan sebelum penggunaan pada transaksi nyata, lihat
[status kesiapan deteksi](docs/ML_READINESS.md).
