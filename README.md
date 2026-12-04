# FCIP · Financial Crime Intelligence Platform

FCIP membantu tim meninjau transaksi. Aplikasi menerima CSV atau Parquet,
menampilkan alasan penandaan dari aturan dan model, serta mencatat keputusan
petugas, pemeriksaan lanjutan, dan riwayat aktivitas. Menu **Atur deteksi**
mencakup pengujian model, persetujuan oleh MLRO, dan pemeriksaan transaksi baru.

## Build dan jalankan di lokal

Jalankan Docker dan gunakan Docker Compose v2.24.4 atau lebih baru. Buka terminal
di folder hasil clone, tempat `docker-compose.yml` berada. Docker akan
menyiapkan PostgreSQL, Python, dan Node.js.

1. Pada instalasi baru, salin file `.env` demo yang disertakan di repository
   ke folder utama. File tersebut berisi pengaturan siap pakai untuk localhost.
   Jika `.env` sudah ada di folder utama, gunakan file tersebut.

   ```bash
   cp config/local/.env .env
   ```

2. Build dan jalankan database, backend, dan frontend. Backend menjalankan
   migrasi database saat mulai. Opsi `--wait` menunggu sampai layanan siap.

   ```bash
   docker compose up -d --build --wait
   docker compose ps
   ```

3. Buat akun demo, lalu buka [FCIP](http://localhost:5173) dan masuk memakai
   salah satu akun pada tabel. Anda dapat memeriksa [status API](http://localhost:8000/health).

   ```bash
   docker compose exec backend python -m app.scripts.seed --users-only
   ```

## Akun dan password demo

Tabel ini berisi password awal akun yang baru dibuat oleh perintah seed.
Menjalankan seed lagi mempertahankan password akun yang sudah ada.

| Peran | Email | Password awal |
| --- | --- | --- |
| Pengelola data | `dataops@fcip.internal` | `DevPassword123!` |
| Analis | `analyst@fcip.internal` | `DevPassword123!` |
| Peninjau transaksi | `triage@fcip.internal` | `DevPassword123!` |
| Petugas pemeriksaan | `investigator@fcip.internal` | `DevPassword123!` |
| Penanggung jawab pemeriksaan | `senior-investigator@fcip.internal` | `DevPassword123!` |
| Penanggung jawab kepatuhan (MLRO) | `mlro@fcip.internal` | `DevPassword123!` |
| Auditor internal | `auditor@fcip.internal` | `DevPassword123!` |
| Manajemen | `management@fcip.internal` | `DevPassword123!` |
| Administrator | `admin@fcip.internal` | `DevPassword123!` |

Gunakan akun bawaan untuk uji lokal dengan data sintetis. Untuk membuat dataset
contoh dan mencoba alur peninjauan, ikuti panduan demo. Gunakan port dari README
ini jika portnya berbeda dari yang tercantum di panduan. [Panduan demo](docs/DEMO_FRESH_DATA.md)

## Periksa hasil build frontend

Saat aplikasi lokal berjalan, jalankan perintah berikut. Vite menyimpan hasil
build di `frontend/dist` dan memakai alamat API dari konfigurasi aktif.

```bash
docker compose exec frontend npm run build
```

Untuk mencoba hasil build di alamat aplikasi yang sama, hentikan frontend
sementara dan jalankan preview. Database dan backend tetap berjalan.

```bash
docker compose stop frontend
docker compose run --rm --no-deps --service-ports frontend npm run preview -- --host 0.0.0.0 --port 5173 --strictPort
```

Buka kembali alamat aplikasi lokal. Akhiri preview dengan `Ctrl+C`, lalu jalankan
`docker compose start frontend` untuk kembali ke mode pengembangan. Tunggu sampai
Vite siap sebelum membuka ulang halaman.

## Port, log, dan penghentian

- Jika port `5173` atau `8000` terpakai, salin `docker-compose.override.example.yml`
  ke `docker-compose.override.yml` sebelum menjalankan Compose. Konfigurasi ini
  menyesuaikan URL API dan origin browser. Aplikasi tersedia di
  [port 5176](http://localhost:5176) dengan [API pada port 8001](http://localhost:8001/health).
- Jika port PostgreSQL `5432` terpakai, ubah port host pada pemetaan database di
  `docker-compose.yml`, misalnya dari `127.0.0.1:5432:5432` menjadi
  `127.0.0.1:5433:5432`. Pertahankan port internal dan URL database.
- Untuk memeriksa kendala startup, jalankan `docker compose logs --tail=100 backend db`.
- Untuk menghentikan aplikasi, jalankan `docker compose down`. Data PostgreSQL
  tetap tersimpan di volume untuk sesi berikutnya.
