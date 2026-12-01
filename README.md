# Website Monitoring Traffic Line — Lungsir Al-Fuqron, Bandar Lampung

**Intelligent Traffic Monitoring & Analytics Dashboard** untuk CCTV 249 Lungsir (Taman Kota 2) dekat Masjid Al-Fuqron, Bandar Lampung. Kendaraan dideteksi, dilacak, dan dihitung secara langsung dari stream CCTV Seribu Wajah memakai model YOLO26-seg hasil training sendiri (YOLO26s dan YOLO26x).

Menu: 01 Overview Dashboard · 02 Live Traffic Monitoring · 03 Traffic Analytics · 04 Vehicle Statistics · 07 Historical Data & Reports · 08 System & Model Settings.

## Menjalankan

Butuh Python 3.10+ dan koneksi internet.

```
git clone https://github.com/Joan3263/Website---Monitoring-Traffic-Line-Lungsir-Al-Fuqron-Bandar-Lampung.git
cd Website---Monitoring-Traffic-Line-Lungsir-Al-Fuqron-Bandar-Lampung/dashboard-lalu-lintas
python jalankan_dashboard.py
```

Paket yang dibutuhkan (ultralytics, opencv-python, numpy, lap, psutil) dipasang otomatis saat pertama kali dijalankan. Dashboard terbuka di http://127.0.0.1:8008.

Dashboard ini aplikasi Python (server + model AI), jadi harus dijalankan di komputer; tidak bisa di-host sebagai GitHub Pages.

## Jalankan di Google Colab (GPU gratis)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Joan3263/Website---Monitoring-Traffic-Line-Lungsir-Al-Fuqron-Bandar-Lampung/blob/main/Deteksi_Lalu_Lintas_Colab.ipynb)

Notebook [`Deteksi_Lalu_Lintas_Colab.ipynb`](Deteksi_Lalu_Lintas_Colab.ipynb) menjalankan deteksi yang sama di GPU Colab. Video beranotasi, hitungan, kepadatan, grafik, dan ekspor Excel/CSV tampil langsung di sel notebook, karena Colab gratis tidak mengizinkan dashboard web di tab terpisah. Data dicadangkan ke Google Drive tiap 10 menit.

Panduan lengkap (menu, cara kerja, pengaturan garis & area, masalah umum): [dashboard-lalu-lintas/README.md](dashboard-lalu-lintas/README.md).

## Model

| File di `dashboard-lalu-lintas/models/` | Arsitektur | Box mAP50 | Ada di repo |
|---|---|---|---|
| `model-train-traffic-line-yolo26s.pt` | YOLO26s-seg | 65,1% | Ya (bawaan) |
| `traffic-masjid-al-fuqron-bandar-lampung.pt` | YOLO26x-seg | 68,7% | Tidak (141,8 MB > batas 100 MB GitHub), unduh dari **Releases** |
