# Panduan demo FCIP — 1 Desember 2026

Paket ini memperagakan alur **menyiapkan contoh → menguji model → persetujuan →
memeriksa transaksi baru → meninjau temuan → melihat riwayat**. Seluruh data
adalah simulasi, dalam IDR. Label dan kunci berasal dari generator, bukan hasil
investigasi kriminal atau bukti akurasi perbankan.

Petunjuk USD/port lama disimpan di [arsip 15 Oktober](DEMO_FRESH_DATA_20261015.md).
Gunakan panduan ini untuk paket baru dan UI saat ini.

## 1. Arti menu “Pengelolaan”

“Pengelolaan” adalah **judul kelompok menu**, bukan halaman yang harus diklik.
Di dalamnya ada:

| Menu | Maksud sederhana | Kapan dibuka |
|---|---|---|
| Atur deteksi | Menyiapkan contoh berlabel, membandingkan model, menyimpan rancangan dan meminta persetujuan sebelum model digunakan | Saat persiapan atau perubahan model; halaman ini juga menyediakan pemeriksaan file baru dengan susunan kolom sumber |
| Riwayat aktivitas | Melihat siapa melakukan tindakan apa, kapan, dan alasan yang dicatat | Saat memeriksa jejak unggahan, pengujian, persetujuan dan peninjauan |

Penggunaan sehari-hari lebih banyak melalui **Beranda**, **Perlu ditinjau**, dan
**Hasil otomatis**. Kewenangan mengikuti peran: Analis menyiapkan/mengajukan,
MLRO menyetujui, Data Ops mengunggah data pemantauan, dan Triage meninjau temuan.
Label “Pengelolaan” tidak berarti semua tindakan dilakukan akun Administrator.

## 2. File yang disiapkan

Folder di komputer Jevon:

```text
backend/ml_data/demo_s20261201/paket_demo/
```

Arsip siap dibagikan: `backend/ml_data/demo_s20261201/FCIP_Demo_20261201.zip`.
File data/ZIP tetap lokal dan tidak dimasukkan ke Git; kode pengemasan, manifest,
hasil verifikasi dan panduan dicatat di repository.

| File | Isi | Dipakai di mana |
|---|---|---|
| `01_data_belajar.csv` | 20.000 transaksi dengan `is_fraud` dan `pattern_code` | Atur deteksi → Siapkan & uji |
| `02_transaksi_demo.csv` | 20.000 transaksi pada periode berikutnya, **tanpa kolom jawaban** | Atur deteksi → Setujui & gunakan → Periksa transaksi baru |
| `presenter/02_kunci_skenario.csv` | Kunci simulasi per transaksi, identitas akun, pola dan peran baris | Khusus presenter; bukan file unggahan |
| `presenter/02_skenario.json` | Rincian skenario dan pasangan contoh wajar yang mirip | Referensi presenter |
| `pemetaan_belajar.json` | Catatan pemetaan kolom yang diuji | Referensi, bukan transaksi |
| `LANGKAH_DEMO.md` | Salinan panduan ini | Dibaca presenter |

Data belajar memiliki 2.145 baris berlabel positif simulasi; data pemantauan
memiliki 2.200 positif dalam **kunci terpisah**. Baris lain meliputi riwayat,
aktivitas biasa dan contoh negatif yang mirip. Label 0 bukan sertifikat bahwa
transaksi dunia nyata aman.

Pola sumber adalah ATO (simulasi perubahan perangkat/aktivitas), P04 (transaksi
beruntun) dan P05 (aktivitas kembali setelah jeda panjang). Ini bukan paket
pelatihan seluruh pola pencucian uang atau graf multi-hop. Sumber tidak memiliki
ID lawan transaksi maupun saldo sebelum/sesudah; fakta itu tidak dibuat-buat.
Periode belajar sekitar Desember 2022–November 2024, pemantauan Desember
2024–November 2026. Semua waktu sumber menggunakan offset `+07:00`.

## 3. Jalankan aplikasi dan siapkan akun

Dari folder project, buka Docker Desktop lalu jalankan:

```bash
cd /Users/jevon/Documents/CAPSTONEPROJECT/fcip-financial-crime
docker compose up -d --build
```

Buka **http://localhost:5176**. Port ini mengikuti override lokal Jevon; API-nya
`http://localhost:8001`. Jika checkout lain belum memiliki override lokal,
gunakan contoh `docker-compose.override.example.yml` sebelum menjalankan Compose.

| Login | Peran pada demo |
|---|---|
| `analyst@fcip.internal` | Menyiapkan contoh, menguji, menyimpan dan mengajukan rancangan |
| `mlro@fcip.internal` | Menyetujui penggunaan model dan penandaan dari skor |
| `dataops@fcip.internal` | Mengunggah transaksi baru untuk diperiksa |
| `triage@fcip.internal` | Meninjau temuan, mencatat keputusan dan membuka pemeriksaan lanjutan |

Password bawaan untuk akun development yang **baru dibuat**:
`DevPassword123!`. Akun lama tetap memakai password sebelumnya. Jika akun
bawaan belum ada, perintah berikut hanya menambahkan pengguna yang belum ada:

```bash
docker compose exec backend python -m app.scripts.seed --users-only
```

Jangan reset database untuk mengikuti panduan ini. Persiapan yang dilakukan
Codex diuji pada database sementara; aplikasi/database utama belum diisi atau
diaktifkan modelnya oleh pekerjaan ini.

## 4. Persiapan oleh Analis

Persiapan ini dapat diselesaikan sebelum presentasi agar sesi singkat bisa mulai
dari pemeriksaan transaksi baru. Semua langkah tetap bisa ditunjukkan saat demo.

1. Masuk sebagai **analyst@fcip.internal**.
2. Buka **Pengelolaan → Atur deteksi → Siapkan & uji**.
3. Pilih `01_data_belajar.csv`, beri nama misalnya “Demo FCIP 1 Desember 2026”,
   lalu klik **Unggah contoh transaksi**.
4. Pada pemetaan, periksa pasangan berikut. Saran otomatis seharusnya sudah sesuai:

   | Arti di aplikasi | Kolom CSV |
   |---|---|
   | ID transaksi | `source_transaction_reference` |
   | Rekening / ID akun | `source_account_id` |
   | Tanggal dan waktu | `value_datetime` |
   | Nominal | `amount_original` |
   | Mata uang | `currency_original` |
   | Arah | `direction` |
   | Kanal | `channel` |
   | ID perangkat | `source_device_id` |
   | Kolom jawaban | `is_fraud`: **1 positif, 0 negatif** menurut simulasi |
   | Kategori evaluasi | `pattern_code` |

5. Klik **Periksa kecocokan kolom**. Harapannya: 20.000 baris dapat digunakan
   dan 0 dikarantina. Kategori/jawaban tidak menjadi fitur prediksi.
6. Biarkan kelompok fitur bawaan, lalu centang **Transaksi beruntun** dan
   **Dana masuk dan keluar**. Biarkan **Hubungan lawan transaksi** tidak dicentang
   karena sumber ini tidak memiliki ID pihak lawan. Fitur kosong/konstan dapat
   dikeluarkan otomatis; itu bukan alasan mengisi nilai rekaan.
7. Biarkan ketiga pendekatan dibandingkan. Atur **Bagian contoh untuk belajar: 70%**
   sebelum pelatihan pertama, kemudian klik **Pelajari pola & bandingkan hasil**.
8. Lihat hasil validasi. **Precision** = dari yang ditandai, berapa cocok dengan
   acuan; **recall** = dari positif acuan, berapa tertangkap. AP membantu
   membandingkan urutan skor. Pilih rekomendasi dengan AP validasi tertinggi;
   pada rehearsal terpilih LightGBM. Biarkan batas skor pada pilihan bawaan
   validasi; jangan menyesuaikannya setelah melihat uji akhir/pemantauan.
9. Klik **Kunci pilihan & simpan rancangan**. Pilihan sumber dikunci dan uji akhir
   untuk pilihan itu dibuka. Pembagian nyata pada rehearsal: 14.000 belajar,
   3.001 validasi dan 2.999 uji akhir; kelompok waktu yang sama tidak dipisah.
10. Di **Setujui & gunakan**, isi alasan minimal 20 karakter, misalnya:

    > Simulasi untuk memperagakan alur; bukan persetujuan penggunaan perbankan.

    Klik **Ajukan untuk persetujuan**.

`01_data_belajar.csv` adalah sumber belajar di Lab. Mengunggahnya tidak langsung
menambahkan 20.000 transaksi ke Beranda; data operasional masuk pada langkah 6.

## 5. Persetujuan oleh MLRO

1. Keluar, lalu masuk sebagai **mlro@fcip.internal**.
2. Buka **Atur deteksi → Setujui & gunakan**, pilih rancangan demo yang baru diajukan.
3. Periksa hasil serta batasannya. Isi catatan, misalnya:

   > Disetujui hanya untuk latihan demo menggunakan data sintetis.

4. Pertahankan centang **Masukkan hasil yang mencapai batas skor ke antrean
   tinjauan, tanpa menunggu aturan pola lain**, lalu klik **Setujui & aktifkan**.
5. Pastikan status model aktif dan penandaan dari skor dinyalakan.

Tindakan ini memilih model untuk lingkungan demo yang sedang dipakai dan dapat
menggantikan model aktif sebelumnya pada unit yang sama. Persetujuan demo bukan
persetujuan penggunaan perbankan. Pengaju dan penyetuju adalah akun berbeda.

## 6. Pemeriksaan transaksi oleh Data Ops

1. Keluar, masuk sebagai **dataops@fcip.internal**.
2. Buka **Atur deteksi → Setujui & gunakan** dan pilih dataset/rancangan demo
   tadi, bukan dataset lain yang memakai pemetaan berbeda.
3. Di **Periksa transaksi baru**, pastikan model yang dipakai adalah model demo,
   penandaan skor dinyalakan, dan susunan kolom mengikuti contoh yang dipilih.
4. Pilih **`02_transaksi_demo.csv`**, klik **Unggah & periksa transaksi**.
5. Tunggu ringkasan selesai. Pada lingkungan kosong rehearsal: **20.000 diterima,
   0 karantina**, 194 temuan aturan dan 267 temuan model. Model menandai 3.255
   transaksi. Angka di aplikasi yang sudah berisi data/model lain dapat berbeda.
6. Buka **Beranda** untuk melihat transaksi yang tersimpan, **Hasil otomatis**
   untuk hasil model yang disimpan, dan **Perlu ditinjau** untuk antrean temuan.

Jangan mengunggah folder `presenter` atau kunci sebagai transaksi. Unggah CSV asli;
tidak perlu membuka/menyimpan ulang melalui Excel. File transaksi baru tidak
memerlukan kolom jawaban.

**Jumlah flag berbeda dari jumlah temuan:** beberapa transaksi satu rekening
pada hari yang sama dapat digabung menjadi satu temuan model. Hasil otomatis
menampilkan hasil yang disimpan; jumlah barisnya bukan jumlah seluruh transaksi
yang sempat dinilai model.

## 7. Peninjauan oleh Triage dan riwayat

1. Keluar, masuk sebagai **triage@fcip.internal**.
2. Buka **Perlu ditinjau**, pilih **Menunggu tinjauan**, buka satu **Tinjau temuan**.
   Temuan otomatis memakai pola internal `ML_SCORE`; tampilannya menerangkan
   indikator yang tersimpan dan batas skor.
3. Bacakan **Mengapa ditandai?**, lihat transaksi pendukung dan bagian yang masih
   belum diketahui. Skor bukan persentase kemungkinan kejahatan.
4. Pilih **Periksa lebih lanjut**, isi dasar keputusan minimal 20 karakter,
   misalnya:

   > Aktivitas simulasi perlu diperiksa lebih lanjut; transaksi belum membuktikan adanya pelanggaran.

5. Klik **Simpan hasil tinjauan**, lalu **Buat pemeriksaan lanjutan** untuk
   memperagakan pembuatan case. Pilihan **Tidak perlu dilanjutkan** dipakai bila
   ada alasan yang mendukung penutupan tinjauan; jangan menutup hanya karena
   ingin membuat angka demo tampak bagus.
6. Buka **Pengelolaan → Riwayat aktivitas**, tunjukkan pelaku, waktu, dan alasan
   tindakan. Satu model/run, unggahan dan temuan dapat memiliki rantai korelasi
   berbeda; jangan menjanjikan satu ID yang menyambungkan seluruh proses.

Kalimat presenter yang disarankan:

> Sistem membantu memprioritaskan aktivitas yang perlu diperiksa. Temuan belum
> membuktikan fraud. Petugas memeriksa konteks, mencatat alasan, lalu menentukan
> tindak lanjut.

## 8. Hasil yang sudah diukur dan batasnya

Rehearsal memakai FastAPI asli, migrasi/schema asli dan database PostgreSQL
sementara yang kosong, bukan respons tiruan. Ke-18 pemeriksaan API lolos,
termasuk pembatasan peran, persetujuan, monitoring, detail alasan, eskalasi,
pembuatan case, audit dan penolakan unggahan ganda. Tidak ada data/model aktif
aplikasi utama yang diubah. Ini verifikasi API; browser manual pengguna belum
menjadi UAT baru. Waktu yang terukur di mesin rehearsal sekitar 2,6 detik untuk
pelatihan dan 5,8 detik untuk monitoring; bukan janji waktu pada perangkat lain.

| Acuan monitoring sintetis | Hasil |
|---|---:|
| Positif acuan ditemukan | 2.170 |
| Negatif acuan ikut ditandai (false positive) | 1.085 |
| Positif acuan terlewat | 30 |
| Negatif acuan tidak ditandai | 16.715 |
| Precision / recall | 66,67% / 98,64% |

Model masih salah menandai sebagian negatif acuan. Sumber sengaja memiliki
contoh wajar yang mirip, termasuk pasangan dengan observasi yang sama; niat
tersembunyi tidak bisa dipastikan dari fitur itu saja. Angka ini bukan klaim
perbaikan atas studi 615 baris, benchmark lain, atau transaksi nyata. Kalender
skenario/label generator telah diketahui; uji akhir demo bukan bukti final
independen baru. Tidak ada seed, label atau threshold yang disetel untuk
mempercantik hasil rehearsal.

[Manifest dan pemeriksaan](demo_20261201_checks.json) mencatat provenance dan
lingkungan. Semua angka temuan di atas berasal dari database sementara; pada
database yang sudah berisi data, nilai awal, deduplikasi dan model lain perlu
diperhatikan.

## 9. Mengulang latihan atau mengatasi kendala

- **Belum muncul temuan model:** periksa model aktif, dataset yang dipilih dan
  penandaan dari skor. Rancangan yang masih draft belum dipakai untuk scoring.
- **Tombol tidak bisa dipakai:** periksa akun/peran dan panjang catatan; minimal
  20 karakter untuk tindakan yang memerlukan alasan.
- **Pemetaan/bagian belajar terkunci:** data sumber itu sudah pernah dilatih atau
  uji akhirnya sudah dibuka. Pakai hasil yang sudah disimpan, bukan mengubah
  file/ID agar tampak sebagai uji baru.
- **File sudah diunggah:** sistem menahan unggahan berulang. Gunakan hasil batch
  sebelumnya untuk meninjau; mengganti nama file tidak menjadikannya data baru.
- **Mengulang presentasi:** hasil/rancangan/temuan sebelumnya tetap bisa
  diperlihatkan. Gunakan filter **Semua temuan** bila sudah pernah memberi
  keputusan. Jangan hapus data atau menonaktifkan pengaman demi mengulang angka.
- **Baris di Beranda belum bertambah setelah upload belajar:** upload 01 berada
  di Lab; data transaksi berasal dari upload 02 pada langkah monitoring.

## 10. Reproduksi paket di checkout yang belum memiliki file

Generator yang dipakai sudah tersedia dan tidak diubah. Jangan jalankan pada
folder output yang sudah ada; perintah menolak menimpa sumber sebelumnya.

```bash
docker compose exec backend python -m app.scripts.generate_lab_dataset \
  --rows 20000 --seed 2026120101 --start-date 2022-12-01 \
  --out ml_data/demo_s20261201/source_training

docker compose exec backend python -m app.scripts.generate_lab_dataset \
  --rows 20000 --seed 2026120102 --start-date 2024-12-01 \
  --out ml_data/demo_s20261201/source_monitoring

docker compose exec backend python -m app.scripts.package_demo_dataset \
  --training-source ml_data/demo_s20261201/source_training \
  --monitoring-source ml_data/demo_s20261201/source_monitoring \
  --out ml_data/demo_s20261201/paket_demo
```

20.000 adalah ukuran demo yang dipilih pada batas minimum generator yang sudah
ada, bukan syarat jumlah transaksi bank. Seed, periode dan folder adalah pilihan
reproduksi demo. Paket tidak mengganti data/studi client yang sudah disimpan.
Generator enterprise 1.4.0 dan shared Tiny/Small tidak diubah.

**Keputusan yang diambil:** gunakan sumber terpisah untuk belajar/pemantauan,
kunci presenter terpisah, pembagian 70/15/15 dan threshold bawaan validasi;
persetujuan/aktivasi hanya diuji pada DB sementara. **Ringkasan capstone:** Paket
sintetis beserta langkah per peran siap untuk memperagakan alur FCIP secara
jujur, termasuk salah flag dan kebutuhan peninjauan manusia.
