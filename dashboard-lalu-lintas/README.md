# Intelligent Traffic Monitoring & Analytics Dashboard
**Masjid Al-Furqon, Bandar Lampung · CCTV 249 Lungsir (Taman Kota 2)**

Dashboard computer vision untuk memantau lalu lintas dari stream CCTV Seribu Wajah secara langsung. Dashboard ini memakai model YOLO26-seg hasil training sendiri:

| File di `models/` | Arsitektur | Box mAP50 | Mask mAP50 | Catatan |
|---|---|---|---|---|
| `model-train-traffic-line-yolo26s.pt` | YOLO26s-seg | 65,1% | 60,2% | Ringan; **bawaan** untuk live di laptop tanpa GPU NVIDIA |
| `traffic-masjid-al-fuqron-bandar-lampung.pt` | YOLO26x-seg | 68,7% | 62,9% | Lebih akurat, tetapi jauh lebih berat di CPU |

Model mengenali 6 kelas: **manusia, motor, sepeda, mobil, truck, bus**. Keduanya dilatih pada imgsz 1280 dengan dataset lalu lintas Bandar Lampung.

> **Catatan repo GitHub:** file YOLO26x (141,8 MB) tidak disimpan di repo karena GitHub menolak file di atas 100 MB. Unduh dari halaman **Releases** repo ini, lalu taruh di folder `models/`. Tanpa file itu dashboard tetap jalan dengan YOLO26s (bawaan).

---

## Cara menjalankan

**Di VS Code (disarankan)**
1. Buka **folder ini** (`File > Open Folder…`).
2. Tekan **F5**, lalu pilih **"Dashboard Lalu Lintas (CCTV live, YOLO26s)"**. Cara lain: buka `jalankan_dashboard.py` dan klik ▷ Run.
3. Browser akan terbuka otomatis di **http://127.0.0.1:8008**.

**Tanpa VS Code:** klik dua kali `jalankan_dashboard.bat`.

Saat pertama kali dijalankan, `pemasang.py` memasang paket yang belum ada (ultralytics, opencv-python, numpy, lap, psutil). Proses ini butuh internet.

Untuk **berhenti**, tekan `Ctrl+C` di terminal atau tombol Stop di VS Code. Menutup tab browser saja tidak menghentikan aplikasi.

### Opsi baris perintah
```
python jalankan_dashboard.py                      # CCTV live + YOLO26s
python jalankan_dashboard.py --model x            # pakai YOLO26x
python jalankan_dashboard.py --imgsz 640          # input lebih kecil = lebih cepat
python jalankan_dashboard.py --sumber video.mp4   # uji dengan file video (atau 0 = webcam)
python jalankan_dashboard.py --lan                # bisa dibuka dari HP di Wi-Fi yang sama
python uji_kecepatan.py                           # ukur FPS tiap model & imgsz di laptop ini
```

---

## Menu

| No | Menu | Isi |
|---|---|---|
| 01 | **Overview Dashboard** | Ringkasan hari ini, berisi enam KPI: total kendaraan, arus per menit, kendaraan di area, tingkat lalu lintas, jenis dominan, dan jam tersibuk. Juga ada video live, komposisi jenis, pembagian arah, volume dan status kepadatan 3 jam terakhir, aktivitas terbaru, serta peringatan. |
| 02 | **Live Traffic Monitoring** | Video beranotasi (kotak, mask segmentasi, ID, jejak, garis, dan area), dengan kendali jeda, snapshot, rekam video, dan layar penuh. Tersedia editor garis & area, hitungan per kelas dan per arah, gauge okupansi, grafik realtime 5 menit, serta galeri kendaraan yang baru terhitung. |
| 03 | **Traffic Analytics** | Volume per arah, okupansi dan indeks gerak, distribusi tingkat kepadatan, profil per jam, pola mingguan (hari × jam), peta lintasan kendaraan, dan temuan otomatis. |
| 04 | **Vehicle Statistics** | Kartu per jenis (jumlah, porsi, arah, confidence, lama di area, perbandingan dengan periode sebelumnya), donat komposisi, tabel jenis × arah, sebaran per jam, statistik pejalan kaki, dan galeri potongan. |
| 07 | **Historical Data & Reports** | Filter tanggal, interval, jenis, dan arah. Tersedia tabel ringkasan dan log kejadian per kendaraan, snapshot dan rekaman, ekspor **Excel (.xlsx) / CSV**, serta **Laporan PDF** (halaman siap cetak, lalu pilih "Save as PDF"). |
| 08 | **System & Model Settings** | Pemilihan model (metrik dan kurva training dibaca langsung dari file .pt), imgsz, confidence, FPS, kelas, dan tracker. Juga sumber video (uji koneksi), geometri, aturan kepadatan, identitas, retensi data, info sistem, dan log. |

---

## Cara kerja

```
CCTV HLS (.m3u8, 1280x720, 25 fps)
  └─ pembaca + buffer tayang (frame dilepas sesuai waktunya, ±12 fps)
       └─ YOLO26-seg + ByteTrack  → kotak, mask, ID tiap objek
            ├─ garis hitung  : titik pijak (tengah-bawah kotak) memotong garis → +1, arah A/B
            ├─ area pantau   : luas gabungan mask kendaraan ÷ luas area = okupansi (%)
            ├─ indeks gerak  : perpindahan per detik ÷ tinggi kotak (≈ panjang badan/detik)
            └─ tingkat       : Lancar / Ramai lancar / Padat / Macet
                 └─ SQLite (data/lalulintas.db): kejadian per kendaraan + ringkasan per menit
                      └─ dashboard web (http://127.0.0.1:8008)
```

* **Jenis kendaraan** ditentukan oleh kelas yang paling sering diprediksi selama objek itu dilacak. Cara ini mengurangi salah hitung saat prediksi berganti-ganti antara mobil dan truck.
* **Pengendara** motor atau sepeda (orang yang menempel pada kotak kendaraan roda dua) tidak dihitung sebagai pejalan kaki.
* Kendaraan yang **diam lebih dari 2 menit** dianggap parkir, sehingga tidak ikut menaikkan kepadatan.
* **Tingkat kepadatan** ditentukan dari rata-rata okupansi 30 detik dengan ambang bawaan 12% / 25% / 40%. Tingkat naik satu bila kendaraan di area nyaris berhenti (antrean). Semua ambang bisa diubah di menu 08.
* Rata-rata per jam **dinormalkan dengan lama pemantauan**. Jam ketika aplikasi mati tampil sebagai celah, bukan nol.

### Mengatur garis hitung & area
Posisi bawaan sudah disesuaikan dengan tampilan kamera Lungsir (Taman Kota 2), tetapi sebaiknya dicek ulang. Caranya: menu **02 → Atur garis & area**.
* Tarik titik garis supaya **melintang** di jalur kendaraan. Panah **A** menunjukkan arah A, dan tombol **Tukar arah** membaliknya. Nama arah bisa diganti, misalnya "Ke Tanjung Karang".
* Bentuk **area pantau** (garis putus-putus) hanya di badan jalan. Jangan masukkan trotoar dan tempat parkir motor di sisi kanan. Klik "+" untuk menambah sudut, klik kanan sudut untuk menghapusnya.
* Garis hitung bisa sampai 4 buah, misalnya satu per ruas jalan di persimpangan.

---

## Data yang tersimpan (`data/`)
| Isi | Keterangan |
|---|---|
| `lalulintas.db` | Database SQLite: kejadian lintas garis, ringkasan per menit, peringatan |
| `potongan/` | Foto kecil tiap kendaraan yang terhitung (dihapus otomatis setelah 7 hari, bisa diubah di menu 08) |
| `snapshot/`, `rekaman/` | Hasil tombol Snapshot dan Rekam di menu 02 |
| `peta_lintasan.npy` | Akumulasi heatmap jalur kendaraan |

Pengaturan disimpan di `pengaturan.json`. Hapus file itu untuk kembali ke pengaturan bawaan.

---

## Masalah umum
* **Video tidak muncul / "Stream terputus".** Pastikan internet tersambung. Server CCTV kadang memulai ulang stream; aplikasi akan menyambung ulang sendiri. Di menu 08 ada tombol **Uji koneksi** yang memberi pesan jelas (berhasil, ditolak server, atau tidak terhubung).
  * Server Seribu Wajah memakai **proteksi hotlink**: permintaan tanpa header `Referer` dari situsnya ditolak (403). Karena itu aplikasi tidak menyerahkan URL langsung ke OpenCV, melainkan **mengunduh playlist dan segmen .ts sendiri sambil mengirim Referer**, lalu mengurainya jadi frame. Ini sudah otomatis untuk semua alamat `.m3u8`.
  * Jika "Uji koneksi" berkata **ditolak (403)** padahal internet normal, berarti server mengubah kebijakan atau membatasi akses ke jaringan tertentu — buka dulu link m3u8 lewat situs resminya untuk memastikan stream memang sedang aktif.
* **Video tertinggal 10–20 detik dari waktu nyata.** Ini normal untuk HLS: stream dikirim per potongan 4 detik.
* **FPS rendah (< 3).** Pakai YOLO26s dan turunkan imgsz ke 640–768 di menu 08. Jalankan `uji_kecepatan.py` untuk membandingkan. FPS rendah membuat kendaraan cepat bisa terlewat di garis hitung.
* **"Gagal memuat model".** Perbarui Ultralytics dengan `python -m pip install -U ultralytics`, karena model dilatih dengan Ultralytics 8.4.22x.
* **Angka hitungan tidak bertambah.** Garis mungkin tidak memotong jalur kendaraan. Atur ulang di editor.
* **Port 8008 dipakai aplikasi lain.** Dashboard otomatis mencoba port 8009, 8010, dan seterusnya (lihat alamat di terminal).

> Angka di dashboard adalah **estimasi computer vision**. Oklusi, malam hari, hujan, dan FPS rendah dapat membuat sebagian kendaraan tidak terdeteksi atau tidak terhitung.
